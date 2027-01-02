"""Collegamento ai "cervelli" gratuiti, con passaggio automatico al successivo se uno non risponde."""
import asyncio
import json
import logging
import re
import time
from collections import deque
from pathlib import Path

from openai import AsyncOpenAI

from . import config

log = logging.getLogger("morgana.llm")


class Provider:
    def __init__(self, nome: str, url: str, chiave: str, modello: str, visione: str, usa_strumenti: bool = True):
        self.nome = nome
        self.modello = modello
        self.visione = visione
        self.usa_strumenti = usa_strumenti
        self.lento = bool(config.PROVIDER.get(nome, {}).get("lento"))  # bravo ma lento: solo per chi lo chiede per nome
        # online di solito rispondono in un paio di secondi: se uno ci mette di più, meglio passare al successivo
        # (Gemini gratuito a volte impiega 20 secondi: si aspetta poco e poi lo si lascia riposare)
        attesa = 90 if nome == "ollama" else 12 if nome.startswith("gemini") else 20 if nome == "openrouter" else 15
        self.client = AsyncOpenAI(base_url=url, api_key=chiave or "nessuna", timeout=attesa, max_retries=0)
        self.pausa_fino = 0.0  # dopo un errore di limite lo saltiamo per un po'
        # la richiesta più grande che accetta (token al minuto), imparata dal suo errore «Request too large»: le
        # richieste più grandi non gli si mandano nemmeno (fallirebbero sempre, ed era tempo perso a ogni domanda)
        self.massimo_ingresso = 0
        self.solo_ingresso = False  # il limite conta solo la domanda (qwen) o anche la risposta massima (gpt-oss)
        self.caratteri_per_token = 3.0
        # i token al minuto che accetta (Groq gratuito: 8000), imparati dal suo primo «Rate limit… Limit 8000», e
        # quelli usati nell'ultimo minuto: così una domanda che lo farebbe sforare non gli si manda nemmeno
        # (27 blocchi in una settimana, e ognuno finiva su un cervello più lento)
        self.limite_minuto = 0
        self.usati: deque[tuple[float, int]] = deque()

    def usati_ultimo_minuto(self, adesso: float) -> int:
        while self.usati and self.usati[0][0] < adesso - 60:
            self.usati.popleft()
        return sum(t for _, t in self.usati)

    def attesa_per(self, richiesti: float, adesso: float) -> float:
        """Secondi da aspettare perché una domanda di `richiesti` token ci stia nel suo limite al minuto (0 = subito)."""
        if not self.limite_minuto or richiesti <= 0:
            return 0.0
        usati = self.usati_ultimo_minuto(adesso)
        if usati + richiesti <= self.limite_minuto:
            return 0.0
        for ts, t in self.usati:  # si libera man mano che le domande vecchie escono dal minuto
            usati -= t
            if usati + richiesti <= self.limite_minuto:
                return max(0.0, ts + 60 - adesso)
        return 60.0


def _crea_provider() -> dict:
    elenco = {}
    for nome, p in config.PROVIDER.items():
        if nome == "ollama":
            if not config.OLLAMA_ATTIVO:
                continue
            chiave = "ollama"
        else:
            chiave = config.env(p["chiave"])
            if not chiave:
                continue
        modello = config.env(f"{nome.upper()}_MODELLO", p["modello"])
        visione = config.env(f"{nome.upper()}_MODELLO_VISIONE", p["visione"])
        elenco[nome] = Provider(nome, p["url"], chiave, modello, visione, p.get("strumenti", True))
    return elenco


PROVIDERS = _crea_provider()
_ollama_svegliato = {"quando": 0.0, "modelli_letti": False}

# modelli locali provati che usano bene gli strumenti: se uno è installato si usa lui (al posto di quello scritto nelle
# impostazioni, se l'utente non ne ha scelto uno), con gli strumenti del PC
# (dal più bravo: si prende il primo che sta sulla scheda video insieme alla voce, vedi dispositivo.locale_migliore)
MODELLI_LOCALI_MIGLIORI = ("qwen3:32b", "qwen3:30b", "qwen3:14b", "qwen3:8b")
# cosa può fare il cervello sul PC: solo cose del PC che vanno anche senza internet e non fanno danni (niente messaggi
# a persone, web, file, comandi di sistema, chiudere programmi, cancellare). strumento -> azioni permesse (None = tutte)
STRUMENTI_LOCALI = {
    "scadenze": ["aggiungi", "elenca", "fatta"],
    "promemoria": ["imposta", "elenca"], "liste": ["aggiungi", "togli", "leggi", "elenca"],
    "computer": ["apri_app", "media"], "musica": ["play", "pausa", "stop", "avanti", "indietro", "cosa_suona",
                                               "volume_su", "volume_giu", "volume", "muto", "riattiva"],
    "memoria": ["ricorda", "elenca"], "sistema": ["stato"], "salute": None, "gesto": None,
    "aspetto": ["tema", "ologramma", "3d", "sfera", "elenco"], "morgana": ["nascondi", "mostra"],
    "spese": ["aggiungi", "riepilogo", "budget"], "concentrazione": None, "diario": ["scrivi", "leggi", "riepilogo"],
    "non_disturbare": None, "stato_app": None,
}
# campi che il cervello sul PC non riceve: i compiti automatici e quelli delle azioni che non ha
PROPRIETA_TOLTE = {"promemoria": ["esegui"], "memoria": ["dove"]}


def strumenti_locali(strumenti: list) -> list:
    """Tra gli strumenti scelti per la domanda, quelli che il cervello sul PC può usare, con le sole azioni permesse."""
    scelti = []
    for s in strumenti or []:
        nome = s.get("function", {}).get("name")
        if nome not in STRUMENTI_LOCALI:
            continue
        s = json.loads(json.dumps(s))
        proprieta = s["function"].get("parameters", {}).get("properties", {})
        azione = proprieta.get("azione")
        permesse = STRUMENTI_LOCALI[nome]
        if permesse and azione and azione.get("enum"):
            azione["enum"] = [a for a in azione["enum"] if a in permesse]
        for campo in PROPRIETA_TOLTE.get(nome, []):
            proprieta.pop(campo, None)
        scelti.append(s)
    return scelti


def _ripulisci_locali(messaggio, messaggi: list, senza_rete: bool):
    """Le azioni chieste dal cervello sul PC, controllate prima di farle: via quelle che non può fare (a volte le chiede
    lo stesso, per esempio chiudere un'app), e il giorno e l'ora dei promemoria ricalcolati dalle parole dell'utente
    (le sue date erano spesso sbagliate)."""
    from . import quando

    # la frase dell'utente (non i «[Risultati degli strumenti…]» o i «[Controllo automatico…]» aggiunti dopo)
    domanda = next((m["content"] for m in reversed(messaggi) if m.get("role") == "user"
                    and isinstance(m.get("content"), str) and not m["content"].startswith("[")), "")
    domanda = domanda.split("\n\n[")[0]  # senza le note automatiche aggiunte alla frase
    tenute = []
    for c in messaggio.tool_calls or []:
        nome = c.function.name
        try:
            argomenti = json.loads(c.function.arguments or "{}")
        except json.JSONDecodeError:
            argomenti = {}
        permesse = STRUMENTI_LOCALI.get(nome, ())
        if nome not in STRUMENTI_LOCALI or (permesse and argomenti.get("azione") and argomenti["azione"] not in permesse):
            log.info("Cervello sul PC: azione non permessa scartata (%s %s)", nome, argomenti.get("azione", ""))
            continue
        if nome == "promemoria" and (argomenti.get("azione") or "imposta") == "imposta":
            for campo in PROPRIETA_TOLTE["promemoria"]:
                argomenti.pop(campo, None)
            # la chiamata sul telefono solo se l'ha chiesta (la metteva anche a «domani alle 9 ho il dentista»)
            argomenti["chiamata"] = bool(re.search(r"chiamami|svegliami|squill|telefonami|fammi chiamare", domanda, re.I))
            if re.search(r"\btra\b.{0,25}\b(minut|or[ae]\b|mezz|quarto)", domanda, re.I) and argomenti.get("minuti"):
                argomenti.pop("quando", None)  # «tra 10 minuti»: vale il conto dei minuti
            else:
                momento, ripeti = quando.dalle_parole(domanda)
                argomenti.pop("minuti", None)
                argomenti.pop("ripeti", None)
                if momento:
                    argomenti["quando"] = time.strftime("%Y-%m-%d %H:%M", time.localtime(momento))
                    if ripeti:
                        argomenti["ripeti"] = ripeti
                else:
                    argomenti.pop("quando", None)  # niente data chiara: lo strumento fa chiedere quando
            c.function.arguments = json.dumps(argomenti, ensure_ascii=False)
        tenute.append(c)
    if messaggio.tool_calls and not tenute:
        messaggio.content = ("Senza internet questo non posso farlo: adesso faccio solo le cose semplici del PC, come "
                             "promemoria, liste, aprire app e volume."
                             if senza_rete else "Questo adesso non posso farlo: riprova tra qualche minuto.")
    messaggio.tool_calls = tenute or None
    return messaggio


async def _scegli_modello_locale(p: Provider, radice: str):
    """Una volta: se sul PC c'è un modello locale migliore, si usa quello (e allora anche con gli strumenti del PC)."""
    import httpx

    if _ollama_svegliato["modelli_letti"]:
        return
    try:
        async with httpx.AsyncClient(timeout=3) as c:
            installati = {m.get("name", "") for m in (await c.get(f"{radice}/api/tags")).json().get("models", [])}
    except Exception:  # noqa: BLE001
        return
    _ollama_svegliato["modelli_letti"] = True
    scelto_dall_utente = bool(config.env("OLLAMA_MODELLO", ""))
    from . import dispositivo

    pronti = tuple(m for m in MODELLI_LOCALI_MIGLIORI if m in installati)
    migliore = (await asyncio.to_thread(dispositivo.locale_migliore, pronti) or pronti[-1]) if pronti else None
    if migliore and not scelto_dall_utente:
        p.modello = migliore
    p.usa_strumenti = "locali" if p.modello in MODELLI_LOCALI_MIGLIORI else False
    log.info("Cervello sul PC: %s%s", p.modello, " (con gli strumenti del PC)" if p.usa_strumenti else "")


async def _sveglia_ollama(p: Provider) -> bool:
    """Ollama (il cervello sul PC, l'ultima riserva) non parte più con Windows:
    lo si accende qui, nascosto, solo quando tutti i cervelli online sono esauriti. Poi resta
    acceso, leggero: il modello esce da solo dalla memoria dopo 5 minuti senza domande."""
    import os
    import shutil
    import subprocess

    import httpx

    radice = str(p.client.base_url).rstrip("/").removesuffix("/v1")

    async def risponde() -> bool:
        try:
            async with httpx.AsyncClient(timeout=1.5) as c:
                return (await c.get(f"{radice}/api/version")).status_code == 200
        except Exception:  # noqa: BLE001
            return False

    if await risponde():
        await _scegli_modello_locale(p, radice)
        return True
    if not radice.startswith(("http://localhost", "http://127.0.0.1")):
        return False  # un Ollama su un altro computer: da qui non lo si accende
    installato = Path(os.path.expandvars(r"%LOCALAPPDATA%\Programs\Ollama\ollama.exe"))
    exe = shutil.which("ollama") or (str(installato) if installato.exists() else None)
    if not exe:
        return False
    if time.time() - _ollama_svegliato["quando"] > 60:
        _ollama_svegliato["quando"] = time.time()
        log.info("Cervelli online esauriti: accendo Ollama sul PC")
        # le istruzioni di Morgana sono più lunghe dei 4096 «token» che Ollama tiene di solito: con meno, taglierebbe
        # proprio l'inizio (chi è e come deve rispondere)
        # e lascia sulla scheda video un margine per la voce di Morgana (che non deve mai restare muta): il resto del
        # modello, se non ci sta, va sul processore (più lento, ma la voce funziona)
        ambiente = {**os.environ, "OLLAMA_CONTEXT_LENGTH": os.environ.get("OLLAMA_CONTEXT_LENGTH", "8192"),
                    "OLLAMA_GPU_OVERHEAD": os.environ.get("OLLAMA_GPU_OVERHEAD", str(1536 * 1024 * 1024))}
        subprocess.Popen([exe, "serve"], env=ambiente, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    for _ in range(20):
        await asyncio.sleep(1)
        if await risponde():
            await _scegli_modello_locale(p, radice)
            return True
    return False


def disponibili(visione: bool = False, preferisci: str = "") -> list:
    """`preferisci`: cervelli da provare per primi (es. "groq2"), così le richieste si dividono tra le quote
    gratuite al minuto invece di esaurire sempre la stessa."""
    ordine = config.ORDINE_VISIONE if visione else config.ORDINE_PROVIDER
    if preferisci and not visione:
        ordine = preferisci + "," + ordine
    risultato = []
    for nome in [n.strip().lower() for n in ordine.split(",") if n.strip()]:
        p = PROVIDERS.get(nome)
        if p and p not in risultato and (not visione or p.visione):
            risultato.append(p)
    for p in PROVIDERS.values():  # quelli configurati ma non elencati vanno in fondo
        if p not in risultato and (not visione or p.visione):
            risultato.append(p)
    return risultato


# Per cliccare dove dice lui un cervello deve mirare giusto: groq3 legge bene le immagini, ma su quelle non quadrate sbaglia l'altezza
PRECISI = ",".join(n for n, p in config.PROVIDER.items() if n != "groq3" and not p.get("lento"))


class NessunCervello(Exception):
    pass


class StrumentoMancante(Exception):
    """Il modello ha provato a usare uno strumento che non gli era stato mandato: si riprova con tutti."""


RISERVA = ("[Modalità di riserva] I cervelli online sono momentaneamente esauriti e adesso puoi solo chiacchierare. "
           "Se l'utente chiede un'azione o dati in tempo reale (meteo, notizie, mappe, email, PC, immagini...), "
           "spiega con gentilezza che in questo momento non puoi farlo e di riprovare tra qualche minuto. "
           "Non inventare dati e non dire di aver fatto azioni.")
# il cervello sul PC con i suoi strumenti (solo cose del PC): senza internet, o con i cervelli online esauriti
LOCALE = ("{perche} Rispondi con il cervello sul PC. Puoi usare SOLO gli strumenti che hai qui, cioè cose del PC "
          "(promemoria, liste, aprire app, musica e volume, memoria, stato del PC…): per fare una di queste cose chiama "
          "SEMPRE lo strumento, e non dire mai «fatto» se non l'hai chiamato. Meteo, notizie, ricerche, mappe, email e "
          "messaggi ora non si possono: dillo in una frase. Non inventare dati o numeri.")
LOCALE_PERCHE = {True: "[Senza internet] Adesso manca la connessione.",
                 False: "[Modalità di riserva] I cervelli online sono esauriti per qualche minuto."}
# senza internet: le cose semplici le fa Morgana da sola (comandi immediati, senza cervello), se dette in modo semplice
RISERVA_OFFLINE = (
    "[Senza internet] Adesso manca la connessione e rispondi con il cervello sul PC: puoi solo chiacchierare, senza "
    "strumenti. Se l'utente chiede un promemoria, un timer, la lista della spesa, il volume, la musica o di aprire "
    "un'app, digli di chiederlo con parole semplici (per esempio «ricordami tra 10 minuti di…», «timer 5 minuti», "
    "«aggiungi il latte alla spesa», «apri Steam»): così lo fai anche senza internet. Meteo, notizie, ricerche, mappe "
    "e messaggi: spiega in una frase che manca internet. Non inventare dati o numeri e non dire mai di aver fatto "
    "un'azione.")
_rete = {"assente_dal": 0.0, "controllata": 0.0}  # l'ultima volta che internet mancava; l'ultimo controllo veloce


async def _internet_c_e() -> bool:
    """Un controllo di un attimo (il primo cervello online risponde alla porta?), al posto di provarli tutti."""
    try:
        _, scrittura = await asyncio.wait_for(asyncio.open_connection("api.groq.com", 443), timeout=2.5)
        scrittura.close()
        return True
    except Exception:  # noqa: BLE001
        return False


async def _senza_internet() -> bool:
    """Internet mancava da poco e manca ancora? Allora i cervelli online si saltano tutti e si va dritti a quello sul
    PC. Si ricontrolla al massimo ogni 20 secondi."""
    if not _rete["assente_dal"]:
        return False
    if time.time() - _rete["controllata"] > 20:
        _rete["controllata"] = time.time()
        if await _internet_c_e():
            _rete["assente_dal"] = 0.0
            log.info("Internet è tornato: di nuovo i cervelli online")
            return False
        _rete["assente_dal"] = time.time()
    return True


def _ammetti_null(strumenti: list) -> list:
    """Gli stessi strumenti, con i parametri facoltativi che accettano anche null (per Groq)."""
    nuovi = json.loads(json.dumps(strumenti))
    for s in nuovi:
        par = s.get("function", {}).get("parameters", {})
        richiesti = set(par.get("required", []))
        for nome, prop in par.get("properties", {}).items():
            if nome not in richiesti and isinstance(prop.get("type"), str):
                prop["type"] = [prop["type"], "null"]
                if "enum" in prop:
                    prop["enum"] = [*prop["enum"], None]
    return nuovi


# max_token: Groq conta anche la lunghezza massima della risposta nei limiti al minuto (1500 bastano anche per
# scrivere una piccola app)
# dopo quanti secondi senza risposta si chiede anche al successivo: i Groq rispondono quasi sempre entro due, gli altri entro sei
ATTESA_SCORTA = {"groq": 3.5, "groq2": 3.5, "groq3": 3.5}
SCORTA_DOPO = 6.0


async def _con_scorta(lavoro: asyncio.Task, p: Provider, chiama, dopo: float):
    """Se `lavoro` (la domanda a `p`) tarda, la stessa domanda va anche al cervello dopo e vale la prima risposta che arriva:
    aspettarli uno alla volta voleva dire 12 secondi per ognuno che non risponde. Restituisce la risposta dell'altro, oppure
    None se è arrivata prima quella di `p` (o se l'altro non ce l'ha fatta: allora si continua ad aspettare lui)."""
    altro = None
    try:
        await asyncio.wait({lavoro}, timeout=dopo)
        if lavoro.done():
            return None
        log.info("Cervello %s lento: chiedo anche al successivo", p.nome)
        altro = asyncio.ensure_future(chiama())
        await asyncio.wait({lavoro, altro}, return_when=asyncio.FIRST_COMPLETED)
        if lavoro.done() and not altro.done():
            if lavoro.exception() is None:
                return None
            await asyncio.wait({altro})  # il primo si è arreso: l'altro sta già lavorando
        if altro.exception() is not None:
            return None
        if lavoro.done() and lavoro.exception() is None:
            return None
        lavoro.cancel()
        p.pausa_fino = max(p.pausa_fino, time.time() + 120)  # la prossima domanda parte subito da un altro
        return altro.result()
    except asyncio.CancelledError:  # l'utente ha cambiato discorso: si fermano tutti e due
        lavoro.cancel()
        raise
    finally:
        if altro is not None and not altro.done():
            altro.cancel()


def _alleggerita(messaggi: list, di_troppo: float) -> list | None:
    """La stessa domanda con la conversazione vecchia accorciata, se basta a togliere `di_troppo` caratteri: 78 token in più del limite
    mandavano la domanda su un cervello lento (15 secondi invece di 2). Istruzioni, ultima domanda e risultati restano interi."""
    vecchi = [i for i, m in enumerate(messaggi[:-1]) if m.get("role") != "system" and isinstance(m.get("content"), str)
              and not m.get("tool_calls") and not m["content"].startswith(("[Risultati", "[Controllo", "(uso:"))]
    fatti, tolti = list(messaggi), 0
    for tetto in (260, 90):
        for i in vecchi:
            testo = fatti[i]["content"]
            if len(testo) > tetto + 20:
                fatti[i] = {**fatti[i], "content": testo[:tetto] + "…"}
                tolti += len(testo) - tetto - 1
            if tolti >= di_troppo:
                return fatti
    return None


async def chat(messaggi, strumenti=None, visione=False, max_token=1500, temperatura=0.7, preferisci="", attesa=None,
               ragiona=False, locale=True, solo="", scorta=False):
    """Manda la conversazione al primo cervello disponibile. Restituisce (messaggio, nome_provider).
    `attesa`: secondi massimi per cervello, se servono più del solito (es. riassumere un video lungo).
    `ragiona`: domanda difficile (spiegare, risolvere, pianificare, codice): il cervello ragiona di più prima di
    rispondere (qualche secondo in più, risposte più giuste). Di solito no: per parlare conta la velocità.
    `locale=False`: non il cervello sul PC (per imparare cose sull'utente: con lui finivano in memoria fatti sbagliati,
    come «l'utente ha un problema con la RAM»).
    `solo`: soltanto questi cervelli (per scrivere un programma quelli piccoli sbagliano troppo: meglio aspettare).
    `scorta=True`: c'è qualcuno che aspetta la risposta, se un cervello tarda si chiede anche al successivo (vedi _con_scorta)."""
    errori = []
    coda = [p for p in disponibili(visione, preferisci) if (p.nome in solo.split(",") if solo else not p.lento)]

    def prima_i_veloci():
        """Dopo un limite al minuto di Groq: gli altri modelli Groq (ognuno ha il suo limite e rispondono in un attimo)
        prima di Gemini, che spesso va in tempo scaduto dopo 12 secondi (una risposta ci ha messo 28 s
        perché dopo groq sono venuti gemini e gemini2, entrambi scaduti, e solo poi groq3)."""
        coda.sort(key=lambda q: 0 if q.nome.startswith("groq") else 1)

    while coda:
        p = coda.pop(0)
        if p.pausa_fino > time.time():
            errori.append(f"{p.nome}: in pausa")
            continue
        if p.nome == "ollama" and not locale:
            errori.append("ollama: non per questo lavoro")
            continue
        if p.nome != "ollama" and await _senza_internet():
            errori.append(f"{p.nome}: senza internet")
            continue
        # prima di preparare la domanda: svegliandosi sceglie il modello locale (e se può usare gli strumenti)
        if p.nome == "ollama" and not await _sveglia_ollama(p):
            errori.append("ollama: non si accende")
            continue
        args = {
            "model": p.visione if visione else p.modello,
            "messages": messaggi,
            # groq3 (qwen) accetta al massimo 1000 parole di risposta al minuto: oltre rifiuta tutta la richiesta
            "max_tokens": min(max_token, 900) if p.nome == "groq3" else max_token,
            "temperature": temperatura,
        }
        if "gpt-oss" in args["model"] or args["model"].startswith(("gemini-3", "gemini-4")):
            # ragiona meno a lungo: risposte molto più rapide (i Gemini 3 senza questo a volte «pensano» per tutta
            # la lunghezza della risposta e non scrivono niente)
            args["extra_body"] = {"reasoning_effort": "medium" if ragiona and not p.lento else "low"}
        elif "qwen3" in args["model"] and "groq.com" in str(p.client.base_url) and (visione or not ragiona):
            args["extra_body"] = {"reasoning_effort": "none"}  # risponde subito, senza "pensare ad alta voce"
        elif "qwen3" in args["model"] and p.nome == "ollama":
            # sul PC «pensare» costa decine di secondi sulla scheda video: si risponde sempre subito
            args["extra_body"] = {"reasoning_effort": "none"}
        locali = strumenti_locali(strumenti) if strumenti and p.usa_strumenti == "locali" else []
        senza_rete = time.time() - _rete["assente_dal"] < 120
        if strumenti and p.usa_strumenti is True:
            # Groq controlla i parametri e rifiuta tutta la risposta se il modello scrive «minuti: null» per un campo
            # facoltativo (i promemoria finivano sempre a Gemini): lì i campi facoltativi possono essere null
            args["tools"] = _ammetti_null(strumenti) if "groq.com" in str(p.client.base_url) else strumenti
            args["tool_choice"] = "auto"
        elif locali:
            args["tools"], args["tool_choice"] = locali, "auto"
            # il cervello sul PC: preciso (temperatura bassa) e con poca conversazione vecchia, perché copiava le sue
            # risposte di prima (anche quelle in cui diceva «fatto» senza aver fatto niente)
            args["temperature"] = min(temperatura, 0.2)
            altri = [m for m in messaggi if m.get("role") != "system"]
            recenti = altri[-3:] if not any(str(m.get("content", "")).startswith("[") for m in altri[-2:]) else altri[-4:]
            args["messages"] = [m for m in messaggi if m.get("role") == "system"][:1] + recenti + [
                {"role": "system", "content": LOCALE.format(perche=LOCALE_PERCHE[senza_rete])}]
        elif strumenti:
            args["messages"] = messaggi + [{"role": "system", "content": RISERVA_OFFLINE if senza_rete else RISERVA}]
        caratteri = 0 if visione else len(json.dumps(args["messages"], ensure_ascii=False, default=str)) + (
            len(json.dumps(args["tools"], ensure_ascii=False)) if "tools" in args else 0)
        # i lavori lunghi in sottofondo (solo): conta la domanda, la risposta entra nel minuto dopo
        stimati = caratteri / p.caratteri_per_token + (0 if p.solo_ingresso else min(args["max_tokens"], 1500) if solo else args["max_tokens"])
        if caratteri and p.massimo_ingresso and stimati > p.massimo_ingresso * 0.95:
            corta = _alleggerita(args["messages"], (stimati - p.massimo_ingresso * 0.94) * p.caratteri_per_token)
            if corta:
                log.info("Cervello %s: accorcio la conversazione vecchia per starci (%.0f token)", p.nome, stimati)
                args["messages"], stimati = corta, p.massimo_ingresso * 0.94
        if caratteri and p.massimo_ingresso and stimati > p.massimo_ingresso * 0.95:
            errori.append(f"{p.nome}: richiesta troppo grande per lui")
            continue
        # il suo limite al minuto: se la domanda non ci sta, o si aspetta pochissimo o si passa subito al successivo
        # (senza mandargliela per farsi dire di no: era tempo perso)
        pieno = p.attesa_per(stimati, time.time()) if caratteri else 0.0
        if pieno:
            altri = any(q.pausa_fino <= time.time() and not q.attesa_per(stimati, time.time()) for q in coda)
            if pieno <= 3 or (not altri and pieno <= 20):
                log.info("Cervello %s: aspetto %.1f s il suo limite al minuto", p.nome, pieno)
                await asyncio.sleep(pieno + 0.3)
            else:
                errori.append(f"{p.nome}: limite al minuto (libero tra {pieno:.0f} s)")
                if p.nome.startswith("groq"):
                    prima_i_veloci()
                continue
        for tentativo in range(2):
            try:
                cliente = p.client.with_options(timeout=attesa) if attesa else p.client
                lavoro = asyncio.ensure_future(cliente.chat.completions.create(**args))
                dopo_di_lui = [q.nome for q in coda if q.nome != "ollama" and q.pausa_fino <= time.time()]
                if scorta and p.nome != "ollama" and dopo_di_lui:
                    altra = await _con_scorta(lavoro, p, lambda: chat(
                        messaggi, strumenti, visione, max_token, temperatura, preferisci, attesa, ragiona, locale=False,
                        solo=",".join(dopo_di_lui), scorta=True), ATTESA_SCORTA.get(p.nome, SCORTA_DOPO) + (3 if ragiona else 0) + (4 if visione else 0))
                    if altra:
                        return altra
                risposta = await lavoro
                messaggio = risposta.choices[0].message
                if locali and messaggio.tool_calls:
                    messaggio = _ripulisci_locali(messaggio, messaggi, senza_rete)
                uso = getattr(risposta, "usage", None)
                if uso:  # per capire dai registri dove finiscono le quote gratuite
                    log.info("Cervello %s: %d token (domanda %d)%s", p.nome, uso.total_tokens or 0, uso.prompt_tokens or 0,
                             f" dopo {'; '.join(errori)[:160]}" if errori else "")
                    p.usati.append((time.time(), int(uso.total_tokens or 0)))
                    if caratteri and uso.prompt_tokens:  # quanti caratteri fanno un token, per stimare la prossima
                        p.caratteri_per_token = 0.7 * p.caratteri_per_token + 0.3 * caratteri / uso.prompt_tokens
                if p.nome != "ollama":
                    _rete["assente_dal"] = 0.0  # un cervello online ha risposto: internet c'è
                if messaggio.content:  # alcuni modelli scrivono i loro ragionamenti tra <think> o <thought>
                    messaggio.content = re.sub(r"<(think|thought)>.*?(</\1>|$)", "", messaggio.content,
                                               flags=re.S).strip()
                    # la chiusura senza l'apertura: prima c'erano i ragionamenti, la risposta comincia dopo
                    messaggio.content = re.sub(r"^.*</(think|thought)>", "", messaggio.content, flags=re.S).strip()
                return messaggio, p.nome
            except Exception as e:
                codice = getattr(e, "status_code", None)
                # Google manda i dettagli (quale limite, tra quanto riprovare) nel corpo della risposta, non nel
                # messaggio dell'errore: li si aggiunge, così le regole qui sotto valgono per tutti
                risposta_http = getattr(e, "response", None)
                if risposta_http is not None and str(e).strip().startswith("Error code") and len(str(e)) < 40:
                    try:
                        e = type(e)(f"{e} - {risposta_http.text[:2500]}", response=risposta_http,
                                    body=getattr(e, "body", None))
                    except Exception:
                        pass
                if codice == 400 and strumenti and "not in request.tools" in str(e):
                    raise StrumentoMancante(str(e)[:200]) from e
                # «Tool choice is none, but model called a tool»: senza strumenti ha provato a usarne uno lo stesso
                if codice == 400 and "tool choice is none" in str(e).lower() and tentativo == 0:
                    args["messages"] = args["messages"] + [{"role": "system", "content": (
                        "Adesso non puoi usare strumenti: rispondi solo a parole, con i risultati che hai già.")}]
                    continue
                # «Request too large ... Limit 7000, Requested 8545»: troppo grande per lui, anche ad aspettare
                troppo = re.search(r"Limit (\d+), (?:Used \d+, )?Requested (\d+)", str(e))
                if troppo and ("too large" in str(e).lower() or int(troppo.group(2)) > int(troppo.group(1))):
                    limite, chiesti = int(troppo.group(1)), int(troppo.group(2))
                    if "output tokens" not in str(e).lower() and caratteri:
                        p.massimo_ingresso, p.solo_ingresso = limite, "input tokens" in str(e).lower()
                        risposta_massima = 0 if p.solo_ingresso else args["max_tokens"]
                        p.caratteri_per_token = max(1.5, caratteri / max(chiesti - risposta_massima, 1))
                    log.info("Cervello %s: richiesta troppo grande (%d token, limite %d), passo al successivo",
                             p.nome, chiesti, limite)
                    errori.append(f"{p.nome}: richiesta troppo grande")
                    break
                # limite al minuto (es. Groq: "try again in 6.1s"): se c'è un altro cervello libero si passa subito
                # a lui; se no, e l'attesa è breve, si aspetta e si riprova
                # (non «attesa»: è il nome del tempo massimo per cervello, che serve ancora ai successivi)
                # Groq: «try again in 6.1s», «in 13m29s»; Google: «Please retry in 21h8m53s» (quota del giorno finita)
                # anche «try again in 975ms» (prima non si capiva e si saltava a un cervello più lento)
                riprova = re.search(r"(?:try again|retry) in (?:(\d+)h)?(?:(\d+)m(?!s))?([\d.]+)(ms|s)", str(e))
                secondi = (int(riprova.group(1) or 0) * 3600 + int(riprova.group(2) or 0) * 60
                           + float(riprova.group(3)) / (1000 if riprova.group(4) == "ms" else 1)) if riprova else None
                altri_liberi = any(q.pausa_fino <= time.time() for q in coda)
                # «Limit 8000, Used 5737, Requested 3600»: il suo limite al minuto e quanto ha già usato (vedi attesa_per)
                minuto = re.search(r"Limit (\d+), Used (\d+)", str(e))
                if codice == 429 and minuto and re.search(r"per minute|TPM", str(e)):
                    p.limite_minuto = int(minuto.group(1))
                    p.usati = deque([(time.time(), int(minuto.group(2)))])
                # pochi secondi (Groq li dice precisi): conviene aspettare lui, più veloce di un cervello di riserva
                # che a volte ci mette 12 secondi e poi non risponde
                if codice == 429 and secondi is not None and tentativo == 0 and (
                        secondi <= 3 or (secondi <= 5 and not altri_liberi)):
                    log.info("Cervello %s: limite al minuto, aspetto %.1f secondi", p.nome, secondi)
                    await asyncio.sleep(secondi + 0.3)
                    continue
                log.warning("Cervello %s non disponibile (%s): %s", p.nome, codice, str(e)[:300])
                errori.append(f"{p.nome}: {codice or type(e).__name__}")
                if codice == 429:
                    # finita la quota del giorno: lo si lascia stare (fino a 3 ore) invece di riprovarlo ogni minuto
                    giorno = secondi and secondi > 600 or re.search(r"per ?day|tokens per day|TPD|PerDay", str(e))
                    p.pausa_fino = time.time() + (min(secondi or 1800, 3 * 3600) if giorno else min(secondi or 60, 600))
                    if p.nome.startswith("groq"):
                        prima_i_veloci()
                elif codice in (401, 403):
                    p.pausa_fino = time.time() + 3600
                elif codice == 404:  # modello tolto o rinominato: per oggi si usano gli altri
                    p.pausa_fino = time.time() + 6 * 3600
                elif type(e).__name__ == "APITimeoutError":  # troppo lento: per 5 minuti si salta
                    p.pausa_fino = time.time() + 300
                elif codice and codice >= 500:  # sovraccarico
                    p.pausa_fino = time.time() + 120
                elif codice is None:  # internet che non risponde: si riprova presto
                    p.pausa_fino = time.time() + 20
                    if type(e).__name__ == "APIConnectionError" and p.nome != "ollama":
                        _rete["assente_dal"] = time.time()
                        _rete["controllata"] = 0.0  # al prossimo cervello online: controllo veloce subito
                break
    raise NessunCervello("; ".join(errori) or "nessun cervello configurato nel file impostazioni.txt")


def _compatto(wav: bytes) -> bytes | None:
    """WAV -> Opus, circa 12 volte più leggero: arriva a Groq in un attimo (0,2 s invece di 0,8) e il testo è lo stesso."""
    try:
        import subprocess

        import imageio_ffmpeg

        uscita = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-i", "pipe:0", "-ac", "1",
                                 "-c:a", "libopus", "-b:a", "32k", "-f", "ogg", "pipe:1"],
                                input=wav, capture_output=True, timeout=5, creationflags=subprocess.CREATE_NO_WINDOW)
        return uscita.stdout if uscita.returncode == 0 and len(uscita.stdout) > 200 else None
    except Exception as e:  # senza ffmpeg si manda il WAV com'è
        log.debug("Compressione audio non riuscita: %s", e)
        return None


# come Whisper chiama le lingue nella risposta (verbose_json) -> codice di due lettere
LINGUE_WHISPER = {"italian": "it", "english": "en", "spanish": "es", "french": "fr", "german": "de",
                  "portuguese": "pt", "russian": "ru", "japanese": "ja", "korean": "ko", "chinese": "zh",
                  "dutch": "nl", "polish": "pl", "romanian": "ro", "arabic": "ar", "turkish": "tr", "ukrainian": "uk",
                  "greek": "el", "albanian": "sq", "catalan": "ca", "galician": "gl", "latin": "la", "hindi": "hi"}


async def trascrivi(percorso_audio: Path, contesto: str = "") -> str | None:
    """Trasforma un audio in testo con Whisper su Groq (gratuito). None se non disponibile.
    `contesto` (es. l'ultima frase di Morgana) aiuta a capire nomi e parole appena usati."""
    esito = await _whisper(percorso_audio, contesto, config.LINGUA)
    return None if esito is None else esito[0]


async def trascrivi_lingua(percorso_audio: Path) -> tuple[str, str] | None:
    """Per l'interprete: senza dire a Whisper la lingua, la riconosce lui. (testo, codice della lingua, es. "en");
    None se Groq non è disponibile."""
    return await _whisper(percorso_audio, "", None)


async def _whisper(percorso_audio: Path, contesto: str, lingua: str | None) -> tuple[str, str] | None:
    p = PROVIDERS.get("groq")
    if not p:
        return None
    dati = Path(percorso_audio).read_bytes()
    nome = Path(percorso_audio).name
    if nome.endswith(".wav"):
        compatto = await asyncio.to_thread(_compatto, dati)
        if compatto:
            dati, nome = compatto, nome[:-4] + ".ogg"
    # whisper-large-v3 (non «turbo»): più preciso con l'italiano e con i nomi, sempre gratis su Groq e quasi altrettanto
    # veloce sulle frasi brevi (il «turbo» è un modello più piccolo)
    argomenti = {"model": config.env("GROQ_MODELLO_TRASCRIZIONE", "whisper-large-v3"),
                 "file": (nome, dati), "temperature": 0,
                 "response_format": "verbose_json"}  # con la probabilità che sia solo rumore
    if lingua:
        argomenti["language"] = lingua
    if contesto:
        argomenti["prompt"] = contesto[:400]
    # di solito risponde in meno di un secondo: se Groq è lento, meglio la trascrizione fatta sul PC
    # con l'audio compresso di solito bastano 0,5 s: dopo 4 meglio la trascrizione fatta sul PC
    risposta = await p.client.with_options(timeout=4.0).audio.transcriptions.create(**argomenti)
    segmenti = getattr(risposta, "segments", None) or []

    def rumore(s) -> float:
        return float((s.get("no_speech_prob") if isinstance(s, dict) else getattr(s, "no_speech_prob", 0)) or 0)

    sentita = lingua or LINGUE_WHISPER.get(str(getattr(risposta, "language", "") or "").strip().lower(),
                                           str(getattr(risposta, "language", "") or "").strip().lower()[:2])
    if segmenti and all(rumore(s) > 0.6 for s in segmenti):
        log.info("Solo rumore (Whisper avrebbe scritto: %s)", (risposta.text or "").strip())
        return "", sentita  # sul rumore Whisper "inventa" frasi come «Grazie!»
    return (risposta.text or "").strip(), sentita
