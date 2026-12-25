"""Scene e protocolli della casa, come J.A.R.V.I.S.

Una scena è un nome e dei passi: «modalità cinema» = abbassa le tapparelle del soggiorno, spegni le luci, metti la
musica. L'utente la crea a voce («quando dico modalità cinema abbassa le tapparelle e spegni le luci») e la fa partire con
«modalità cinema», «attiva la scena cinema», «protocollo cinema».

I passi sono SOLO comandi immediati che Morgana sa fare da sola e subito (casa, musica, volume, app, siti, timer,
concentrazione) e, con l'app Android, alcune cose del telefono (silenzioso, sveglia, torcia, volume, musica):
niente messaggi, niente cervello online. Ogni passo rispetta i permessi di chi parla. In più, solo qui: una frase da dire,
un'attesa, un'app da zittire, la registrazione con OBS (la diretta aspetta sempre un «sì»).

Una scena può anche partire da sola: quando si apre o si chiude un gioco, o a un'ora. Si vedono, si montano a blocchi e si
provano nel pannello 🧩 Scene (web/blocchi.js).

Le scene con il nome di un protocollo partono insieme al protocollo: «quando esco spegni tutte le luci e chiudi le
tapparelle» → «sto uscendo» saluta E spegne. Senza una scena, uscendo o andando a dormire Morgana guarda cosa è
rimasto acceso e chiede se spegnerlo (aspetta il sì).
"""
import json
import logging
import re
import time

from . import memoria

log = logging.getLogger("morgana.scene")

# i protocolli di sempre (comandi_rapidi.INTENTI): una scena con uno di questi nomi parte con loro
PROTOCOLLI = {
    "uscita": ("uscita", "esco", "sto uscendo", "uscire", "esco di casa", "vado via", "quando esco", "me ne vado"),
    "rientro": ("rientro", "sono tornato", "sono tornata", "torno", "ritorno", "torno a casa", "rientro a casa",
                "bentornato", "quando torno"),
    "notte": ("notte", "buonanotte", "buona notte", "vado a dormire", "dormire", "vado a letto", "a letto",
              "quando vado a dormire"),
    "buongiorno": ("buongiorno", "mattina", "sveglia", "risveglio", "quando mi sveglio"),
}
NOMI_PROTOCOLLI = {"uscita": "quando esci", "rientro": "quando torni", "notte": "la buonanotte",
                   "buongiorno": "il buongiorno"}
# i comandi immediati che possono stare in una scena (tutti senza conferme e senza testo scritto da altri)
PASSI_AMMESSI = {"domotica", "casa_voce", "play", "pausa", "avanti", "indietro", "precedente", "volume", "volume_su",
                 "volume_giu", "muto", "apri_app", "apri_sito", "timer", "concentrazione_avvia", "chat_nascondi",
                 "chat_mostra"}
MAX_PASSI = 12
MAX_SCENE = 30
MAX_ATTESA = 120  # secondi, in tutto, per i passi «aspetta»
# --- I passi che esistono solo nelle scene ----------------------------------------------------------------------------
DICI = re.compile(r"\s*(?:di|di['’]|dì|dimmi|annuncia)\s*:?\s*[«\"“](?P<t>[^»\"”]{1,160})[»\"”]\s*\.?", re.I)
ASPETTA = re.compile(r"(aspetta|attendi|pausa di) (?P<n>\d{1,3}|un|mezzo) (?P<u>second[oi]|minut[oi])")
MUTA_APP = re.compile(r"(?P<v>silenzia|zittisci|muta|metti (in )?muto|togli l audio (a|di)|riattiva l audio di|ridai (l audio|la voce) a|smuta) (?P<app>[a-z0-9àèéìòù ]{2,30})")
VOLUME_APP = re.compile(r"(metti |abbassa |alza )?(il )?volume di (?P<app>[a-z0-9àèéìòù ]{2,30}?) (a|al|all) (?P<n>\d{1,3})( ?%| per ?cento)?")
OBS = re.compile(r"(?P<diretta>(vai|andiamo|entra) in (diretta|live|onda)|(avvia|fai partire|comincia|inizia) (la diretta|lo streaming|la live))( (con|su) obs)?|"
                 r"(registra|avvia la registrazione|fai partire la registrazione|comincia a registrare|apri obs e registra)( (lo schermo|la partita))?( con obs)?")
MUSICA = re.compile(r"(metti|suona|fai partire) (?P<cosa>(la playlist|il brano|la canzone|l album|musica|della musica|del|della|un po di) .{2,60})")
TEMA = re.compile(r"(metti |usa )?(il )?tema (?P<t>[a-z ]{3,20})")
ICONE = {"dici": "💬", "aspetta": "⏳", "muta_app": "🔇", "volume_app": "🔉", "obs": "🔴", "diretta": "📡", "musica": "🎵", "tema": "🎨",
         "telefono": "📱", "casa_voce": "🏠", "domotica": "🏠", "play": "🎵", "pausa": "⏸️", "avanti": "⏭️", "indietro": "⏮️",
         "precedente": "⏮️", "volume": "🔊", "volume_su": "🔊", "volume_giu": "🔉", "muto": "🔇", "apri_app": "🚀", "apri_sito": "🌐",
         "timer": "⏱️", "concentrazione_avvia": "🎯", "chat_nascondi": "🫥", "chat_mostra": "💬"}
# le scene già pronte del pannello: si aggiungono con un tocco e poi si cambiano
MODELLI = [
    {"nome": "Diretta", "icona": "📡", "quando": None,
     "passi": ["metti musica lofi", "volume di spotify al 20", "silenzia discord", "vai in diretta con obs", "di' «Sei in diretta. In bocca al lupo!»"]},
    {"nome": "Si gioca", "icona": "🎮", "quando": {"tipo": "gioco_aperto", "gioco": ""},
     "passi": ["pausa la musica", "volume al 60", "di' «Buona partita! Se ti serve una mano, chiamami.»"]},
    {"nome": "Fine partita", "icona": "🌿", "quando": {"tipo": "gioco_chiuso", "gioco": ""},
     "passi": ["riattiva l'audio di discord", "aspetta 3 secondi", "di' «Bella sessione. Due minuti lontano dallo schermo fanno bene agli occhi.»"]},
    {"nome": "Registra la partita", "icona": "🔴", "quando": None, "passi": ["registra con obs", "di' «Sto registrando.»"]},
    {"nome": "Cinema", "icona": "🍿", "quando": None, "passi": ["abbassa le tapparelle", "luci al 20%", "volume al 70"]},
    {"nome": "Sera", "icona": "🌙", "quando": {"tipo": "ora", "ora": "22:30", "giorni": "tutti"},
     "passi": ["metti il tema notte", "volume al 30", "di' «Si è fatta sera: abbasso un po' tutto.»"]},
]


# --- Quando parte da sola ----------------------------------------------------------------------------------------------
GIORNI_DETTI = {"tutti": "ogni giorno", "feriali": "nei giorni feriali", "weekend": "nel fine settimana"}


def leggi_quando(testo: str) -> dict | None:
    """«quando apro Dead by Daylight», «quando chiudo il gioco», «ogni sera alle 23» → il «quando» della scena, o None."""
    t = re.sub(r"\s+", " ", re.sub(r"[^\w\sàèéìòù:.]", " ", (testo or "").lower())).strip()
    m = re.search(r"\b(?:quando |appena |se )?(?P<v>apro|avvio|lancio|entro in|gioco a|comincio (?:un|a giocare a)|chiudo|esco da|finisco(?: di giocare a)?|smetto di giocare a) "
                  r"(?P<x>.+)", t)
    if m:
        chiuso = re.match(r"chiudo|esco|finisco|smetto", m["v"])
        x = re.sub(r"^(il|lo|la|l|un|uno|una|i) ", "", m["x"].strip())
        if re.match(r"(gioco|giochi|videogioco|partita|giocare)\b", x):
            gioco = ""
        else:
            gioco = _gioco_nominato(x)
            if not gioco:
                return None
        return {"tipo": "gioco_chiuso" if chiuso else "gioco_aperto", "gioco": gioco}
    if re.search(r"\bquando (gioco|inizio a giocare|comincio a giocare|mi metto a giocare)\b", t):
        return {"tipo": "gioco_aperto", "gioco": ""}
    if re.search(r"\bquando (smetto|finisco) di giocare\b", t):
        return {"tipo": "gioco_chiuso", "gioco": ""}
    m = re.search(r"\b(?P<g>ogni giorno|tutti i giorni|ogni sera|ogni mattina|tutte le sere|tutte le mattine|nei feriali|nei giorni feriali|"
                  r"nel (?:weekend|fine settimana))?\s*(?:alle|all|per le) (?P<h>\d{1,2})(?:[:. e]{1,3}(?P<m>\d{2}|mezza))?\b", t)
    if m and (m["g"] or re.fullmatch(r"(alle|all|per le) .+", t)):
        ora, minuti = int(m["h"]), 30 if m["m"] == "mezza" else int(m["m"] or 0)
        if ora < 12 and re.search(r"sera", m["g"] or "") and ora:
            ora += 12
        if ora < 24 and minuti < 60:
            giorni = "feriali" if "ferial" in (m["g"] or "") else "weekend" if re.search("weekend|fine", m["g"] or "") else "tutti"
            return {"tipo": "ora", "ora": f"{ora:02d}:{minuti:02d}", "giorni": giorni}
    return None


def _gioco_nominato(parole: str) -> str:
    """Il gioco installato che sta all'inizio di quelle parole («dead by daylight metti la playlist»)."""
    from . import comandi_rapidi, giochi_attivi

    nomi = ["League of Legends"] + [n for _, n in giochi_attivi._cartelle_giochi()]
    piano = comandi_rapidi.pulisci(parole)
    adatti = [n for n in nomi if piano.startswith(comandi_rapidi.pulisci(n))]
    if not adatti:  # anche solo le prime due parole del nome («resident evil» per «Resident Evil Village»)
        due = " ".join(piano.split()[:2])
        adatti = [n for n in nomi if len(due) > 6 and comandi_rapidi.pulisci(n).startswith(due)]
    return max(adatti, key=len, default="")


def _quando_buono(q) -> dict | None:
    if not isinstance(q, dict):
        return None
    if q.get("tipo") in ("gioco_aperto", "gioco_chiuso"):
        return {"tipo": q["tipo"], "gioco": str(q.get("gioco") or "")[:80]}
    if q.get("tipo") == "ora" and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(q.get("ora") or "")):
        return {"tipo": "ora", "ora": q["ora"], "giorni": q.get("giorni") if q.get("giorni") in GIORNI_DETTI else "tutti"}
    return None


def quando_a_parole(q: dict | None) -> str:
    if not q:
        return ""
    if q["tipo"] == "ora":
        return f"{GIORNI_DETTI[q['giorni']]} alle {q['ora']}"
    return f"quando {'apri' if q['tipo'] == 'gioco_aperto' else 'chiudi'} {q['gioco'] or 'un gioco'}"


_PAROLE_INUTILI = re.compile(r"^(la |il |lo |l |le |i |gli )?(scena|modalit[aà]|protocollo|programma|routine)"
                             r"( (di|del|della|per|chiamat[ao]))? ")


def _semplice(testo: str) -> str:
    t = re.sub(r"[^\wàèéìòù ]+", " ", (testo or "").lower())
    t = re.sub(r"\s+", " ", t).strip()
    return _PAROLE_INUTILI.sub("", t + " ").strip() or t


def chiave(nome: str) -> str:
    """Il nome con cui si salva: «Modalità Cinema» → «cinema»; «quando esco» → «uscita» (il protocollo)."""
    s = _semplice(nome)
    for proto, alias in PROTOCOLLI.items():
        if s in alias:
            return proto
    return s[:40]


def scene() -> dict:
    try:
        d = json.loads(memoria.leggi("scene") or "{}")
    except ValueError:
        d = {}
    return d if isinstance(d, dict) else {}


def _salva(d: dict):
    memoria.imposta("scene", json.dumps(d, ensure_ascii=False))


def trova(nome: str) -> dict | None:
    s = scene()
    return s.get(chiave(nome))


def dividi(testo: str) -> list[str]:
    """«abbassa le tapparelle, spegni le luci e metti la musica» → tre passi."""
    verbi = (r"accendi|spegni|apri|chiudi|alza|abbassa|metti|ferma|avvia|attiva|riduci|nascondi|mostra|fai partire|"
             r"tira su|tira giu|tira giù|volume|timer|muto")
    verbi += r"|aspetta|silenzia|zittisci|riattiva|registra|vai in|di['’]? «|suona"
    if re.search(r"\be registra", testo or "", re.I) and OBS.fullmatch((testo or "").strip().lower()):
        return [testo.strip()]
    frasi = []  # le frasi da dire restano intere, con le loro virgole

    def tieni(m):
        frasi.append(m.group(0))
        return f"«{len(frasi) - 1}»"

    piano = re.sub(r"[«\"“][^»\"”]*[»\"”]", tieni, testo or "")
    pezzi = re.split(rf"\s*(?:,|;|\be poi\b|\bpoi\b|\be (?=(?:{verbi})\b))\s*", piano, flags=re.I)
    pezzi = [re.sub(r"«(\d+)»", lambda m: frasi[int(m.group(1))] if int(m.group(1)) < len(frasi) else m.group(0), p) for p in pezzi if p]
    return [p.strip(" .") for p in pezzi if p.strip(" .")]


# passi per il telefono (app Android): «metti il telefono in silenzioso», «sveglia alle 7 sul telefono»
_TEL = r"(telefono|cellulare)"
PASSI_TELEFONO = [
    (re.compile(rf"(metti |mettimi )?(il )?{_TEL} (in )?(silenzioso|non disturbare|muto|vibrazione)|silenzia (il )?{_TEL}"),
     "silenzioso", lambda m: {"stato": "on"}),
    (re.compile(rf"(togli|leva|levami) (il )?(silenzioso|non disturbare)( (dal|al) {_TEL})?|(rimetti |metti )?(il )?{_TEL} "
                rf"(in )?(normale|suoneria|con la suoneria)"),
     "silenzioso", lambda m: {"stato": "off"}),
    (re.compile(rf"(metti |mettimi |imposta )?(la )?sveglia( sul {_TEL})? (alle|per le) (?P<ora>\d{{1,2}}((:| |\.)\d{{1,2}}| e "
                rf"\d{{1,2}}| e mezza| e un quarto)?)( sul {_TEL})?"),
     "sveglia", lambda m: {"ora": m.group("ora")}),
    (re.compile(rf"(?P<v>accendi|spegni) (la )?torcia( del {_TEL})?"),
     "torcia", lambda m: {"stato": "on" if m.group("v") == "accendi" else "off"}),
    (re.compile(rf"(metti |abbassa |alza )?(il )?volume del {_TEL} (a|al) (?P<n>\d{{1,3}})( ?%| per ?cento)?"),
     "volume", lambda m: {"stato": m.group("n")}),
    (re.compile(rf"(metti in )?pausa (la )?musica (sul|del) {_TEL}"), "musica", lambda m: {"stato": "pausa"}),
]


def passo_telefono(frase: str) -> tuple[str, dict] | None:
    """(azione, dati) per l'app del telefono, se il passo è una cosa del telefono."""
    for espressione, azione, dati in PASSI_TELEFONO:
        m = espressione.fullmatch(frase)
        if m:
            return azione, dati(m)
    return None


def classifica_passo(passo: str) -> tuple[str, str] | None:
    """(intento, frase) se il passo è un comando immediato ammesso in una scena, altrimenti None."""
    from . import comandi_rapidi

    m = DICI.fullmatch(passo or "")
    if m:
        return "dici", m["t"].strip()
    frase = comandi_rapidi.pulisci(passo)
    if not frase:
        return None
    if passo_telefono(frase):
        return "telefono", frase
    m = ASPETTA.fullmatch(frase)
    if m:
        n = {"un": 1, "mezzo": 0.5}.get(m["n"]) or int(m["n"])
        return "aspetta", str(int(min(MAX_ATTESA, max(1, n * (60 if m["u"].startswith("minut") else 1)))))
    m = VOLUME_APP.fullmatch(frase)
    if m and int(m["n"]) <= 100:
        return "volume_app", f"{m['app']}|{m['n']}"
    m = MUTA_APP.fullmatch(frase)
    if m and not re.search(r"^(il |la |le |lo )?(telefono|cellulare|tv|televisione|computer|pc|musica|tutto|volume|audio)$", m["app"]):
        return "muta_app", f"{m['app']}|{'no' if re.match('riattiva|ridai|smuta', m['v']) else 'si'}"
    m = OBS.fullmatch(frase)
    if m:
        return ("diretta" if m["diretta"] else "obs"), frase
    m = TEMA.fullmatch(frase)
    if m:
        from . import aspetto

        return ("tema", tema) if (tema := aspetto.trova_tema(m["t"])) else None
    # la casa prima di tutto: senza dispositivi riconosci() la lascia al cervello, ma la scena può nascere prima.
    # Aprire una porta o accendere una stufa vuole un «sì» dato sul momento: in una scena non ci sta
    from . import casa_voce, domotica

    if re.match(r"(ri)?accend|metti", frase) and domotica.RISCHIOSE.search(domotica._semplice(frase)):
        return None
    a = casa_voce.capisci(frase, senza_casa=True)
    if a:
        return None if a.get("tipo") == "varco" and a["azione"] == "apri" else ("casa_voce", frase)
    if comandi_rapidi.DOMOTICA.fullmatch(frase):
        return "domotica", frase
    r = comandi_rapidi.riconosci(passo)
    if r and r[0] in PASSI_AMMESSI:
        return r
    m = MUSICA.fullmatch(frase)
    return ("musica", re.sub(r"^(la playlist|il brano|la canzone|l album|della musica|un po di) ", "", m["cosa"])) if m else None


def crea(nome: str, passi: list[str] | str, quando: dict | None = None, al_posto_di: str = "") -> dict:
    """{"chiave", "nome", "passi" (quelli buoni), "scartati" (quelli che non si possono fare da soli), "quando"}. `quando`: se
    deve partire da sola. `al_posto_di`: la chiave di quella che si sta cambiando (se il nome è un altro, la vecchia va via)."""
    if isinstance(passi, str):
        passi = dividi(passi)
    elenco = []
    for p in passi or []:
        elenco.extend(dividi(str(p)))
    buoni, scartati = [], []
    for p in elenco[:MAX_PASSI]:
        (buoni if classifica_passo(p) else scartati).append(p)
    k = chiave(nome)
    esito = {"chiave": k, "nome": (nome or "").strip()[:40], "passi": buoni, "scartati": scartati, "quando": _quando_buono(quando)}
    if not k or not buoni:
        return esito
    tutte = scene()
    if al_posto_di and al_posto_di != k:
        tutte.pop(al_posto_di, None)
    if k not in tutte and len(tutte) >= MAX_SCENE:
        esito["scartati"] = elenco
        esito["passi"] = []
        esito["troppe"] = True
        return esito
    tutte[k] = {"nome": esito["nome"] or k, "passi": buoni, "creata": time.time(),
                **({"quando": esito["quando"], "attiva": True} if esito["quando"] else {})}
    _salva(tutte)
    log.info("Scena «%s» salvata: %s", k, buoni)
    return esito


def togli(nome: str) -> bool:
    tutte = scene()
    if tutte.pop(chiave(nome), None) is None:
        return False
    _salva(tutte)
    return True


def elenco() -> list[dict]:
    return [{"chiave": k, "nome": NOMI_PROTOCOLLI.get(k, v.get("nome") or k), "passi": v.get("passi", []),
             "protocollo": k in PROTOCOLLI, "quando": _quando_buono(v.get("quando")), "attiva": v.get("attiva", True),
             "quando_testo": quando_a_parole(_quando_buono(v.get("quando"))) or
             (f"insieme a {NOMI_PROTOCOLLI[k]}" if k in PROTOCOLLI else f"quando dici «modalità {k}»"),
             "blocchi": [blocco(p) for p in v.get("passi", [])]} for k, v in scene().items()]


def blocco(passo: str) -> dict:
    """Un passo come lo mostra il pannello: l'icona, il testo e se si può fare."""
    c = classifica_passo(passo)
    return {"passo": passo, "icona": ICONE.get(c[0], "▫️") if c else "⚠️", "va": bool(c), "tipo": c[0] if c else ""}


def accendi(nome: str, si: bool) -> bool:
    """Una scena che parte da sola si può mettere in pausa senza toglierla."""
    tutte = scene()
    k = chiave(nome)
    if k not in tutte:
        return False
    tutte[k]["attiva"] = bool(si)
    _salva(tutte)
    return True


# --- I passi in più -------------------------------------------------------------------------------------------------------
def _app_sonore(nome: str) -> list:
    """Il volume di quell'app nel mixer di Windows (Discord ne ha più di uno)."""
    from pycaw.pycaw import AudioUtilities

    from . import musica

    musica._com()
    cerca = re.sub(r"\W+", "", nome.lower())
    return [s.SimpleAudioVolume for s in AudioUtilities.GetAllSessions()
            if s.Process and cerca and cerca in re.sub(r"\W+", "", s.Process.name().lower().replace(".exe", ""))]


def zittisci_app(nome: str, si: bool) -> str:
    trovate = _app_sonore(nome)
    for v in trovate:
        v.SetMute(1 if si else 0, None)
    return "fatto" if trovate else ""


def volume_app(nome: str, percento: int) -> str:
    trovate = _app_sonore(nome)
    for v in trovate:
        v.SetMasterVolume(max(0, min(100, percento)) / 100, None)
    return "fatto" if trovate else ""


def avvia_obs(diretta: bool = False) -> str:
    """OBS che si apre già in registrazione (o in diretta). «» se non c'è o è già aperto: lì il pulsante lo preme l'utente."""
    import os
    import subprocess
    from pathlib import Path

    import psutil

    if any((p.info["name"] or "").lower() in ("obs64.exe", "obs32.exe") for p in psutil.process_iter(["name"])):
        return ""
    from . import computer

    cartelle = [Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "obs-studio"]
    cartelle += [Path(g["Cartella"]) for g in computer.giochi() if g.get("Cartella") and "obs studio" in g["Name"].lower()]
    programma = next((c / "bin" / "64bit" / "obs64.exe" for c in cartelle if (c / "bin" / "64bit" / "obs64.exe").is_file()), None)
    if not programma:
        return ""
    subprocess.Popen([str(programma), "--startstreaming" if diretta else "--startrecording", "--minimize-to-tray"], cwd=str(programma.parent))
    return "fatto"


async def _passo_in_piu(tipo: str, dato: str, ctx, scena: str) -> str | None:
    """Fa un passo di quelli che esistono solo nelle scene. «» o None = non riuscito; «permesso» = non può."""
    import asyncio

    from . import permessi

    if tipo == "dici":
        from . import avvisi

        await avvisi.notifica(dato, "scena", mostra=False)
        return "fatto"
    if tipo == "aspetta":
        await asyncio.sleep(int(dato))
        return "fatto"
    if tipo == "tema":
        from . import aspetto, avvisi

        aspetto.aggiorna(tema=dato)
        await avvisi.invia_a_tutti({"tipo": "interfaccia", "impostazioni": aspetto.interfaccia(), "avatar": aspetto.avatar_attuale()})
        return "fatto"
    if not permessi.puo(ctx, "pc"):
        return "permesso"
    if tipo == "musica":
        from . import musica

        return await musica.suona(dato)
    if tipo in ("muta_app", "volume_app"):
        app, _, valore = dato.rpartition("|")
        return await asyncio.to_thread(zittisci_app, app, valore == "si") if tipo == "muta_app" else await asyncio.to_thread(volume_app, app, int(valore))
    if tipo == "obs":
        return await asyncio.to_thread(avvia_obs)
    if tipo == "diretta":  # andare in onda è pubblico: lo decide lui, ogni volta
        from . import approvazioni

        async def via():
            return "Sei in diretta." if await asyncio.to_thread(avvia_obs, True) else "OBS è già aperto o non c'è: la diretta avviala da lì."

        await approvazioni.chiedi("subito", f"La scena «{scena}» sta per farti andare in diretta con OBS. Parto?", "andare in diretta con OBS",
                                  esegui=via, si="📡 Vai in diretta", no="Non adesso")
        return "fatto"
    return None


# --- Le scene che partono da sole ----------------------------------------------------------------------------------------------
_partite: dict[str, float] = {}


async def _da_sola(k: str):
    from . import config, strumenti

    if time.time() - _partite.get(k, 0) < 120:  # il gioco riaperto dopo un blocco: non si rifà tutto
        return
    _partite[k] = time.time()
    esito = await esegui(k, strumenti.Contesto("pc", config.NOME_UTENTE, "proprietario"))
    log.info("Scena «%s» partita da sola: %s", k, esito)


async def al_gioco(cosa: str, gioco: str):
    """Un gioco si è aperto o si è chiuso (lo dice giochi_attivi)."""
    tipo = "gioco_aperto" if cosa == "aperto" else "gioco_chiuso"
    for k, s in scene().items():
        q = _quando_buono(s.get("quando"))
        if q and s.get("attiva", True) and q["tipo"] == tipo and q["gioco"] in ("", gioco):
            try:
                await _da_sola(k)
            except Exception as e:  # noqa: BLE001
                log.warning("Scena «%s» non partita: %s", k, e)


def da_fare_alle(ora: str, giorno: int) -> list[str]:
    """Le scene di quell'ora (giorno: 0 = lunedì)."""
    vanno = {"tutti": range(7), "feriali": range(5), "weekend": (5, 6)}
    return [k for k, s in scene().items() if (q := _quando_buono(s.get("quando"))) and s.get("attiva", True) and q["tipo"] == "ora"
            and q["ora"] == ora and giorno in vanno[q["giorni"]]]


async def ciclo():
    """Le scene a un'ora precisa (lo avvia main)."""
    import asyncio

    ultima = time.strftime("%H:%M")
    while True:
        await asyncio.sleep(15)
        adesso = time.strftime("%H:%M")
        if adesso == ultima:
            continue
        ultima = adesso
        for k in da_fare_alle(adesso, time.localtime().tm_wday):
            try:
                await _da_sola(k)
            except Exception as e:  # noqa: BLE001
                log.warning("Scena «%s» non partita: %s", k, e)


async def esegui(nome: str, ctx) -> str:
    """Fa i passi uno dopo l'altro (con i permessi di chi parla) e lo dice in una frase."""
    from . import comandi_rapidi

    k = chiave(nome)
    scena = scene().get(k)
    if not scena:
        return f"NON FATTO: non c'è una scena «{nome}». Quelle che ci sono: " + (
            ", ".join(s["nome"] for s in elenco()) or "nessuna") + "."
    if any((c := classifica_passo(p)) and c[0] == "aspetta" for p in scena["passi"]):
        import asyncio  # con un'attesa in mezzo si va avanti in sottofondo: intanto Morgana risponde

        asyncio.get_running_loop().create_task(_in_sottofondo(k, scena, ctx))
        return f"Scena «{scena.get('nome') or k}» partita."
    return await _fai_i_passi(k, scena, ctx)


async def _in_sottofondo(k: str, scena: dict, ctx):
    from . import avvisi

    try:
        esito = await _fai_i_passi(k, scena, ctx)
        if "Non riuscito" in esito:
            await avvisi.notifica(esito[esito.index("Non riuscito"):], "scena", parla=False, mostra=False)
    except Exception as e:  # noqa: BLE001
        log.warning("Scena «%s»: %s", k, e)


async def _fai_i_passi(k: str, scena: dict, ctx) -> str:
    from . import comandi_rapidi

    fatti, non_fatti, detto, atteso = [], [], False, 0
    for passo in scena["passi"]:
        c = classifica_passo(passo)
        if not c:
            non_fatti.append(passo)
            continue
        if c[0] in ("dici", "aspetta", "tema", "musica", "muta_app", "volume_app", "obs", "diretta"):
            if c[0] == "aspetta":
                atteso += int(c[1])
                if atteso > MAX_ATTESA:
                    continue
            try:
                r = await _passo_in_piu(*c, ctx, scena.get("nome") or k)
            except Exception as e:  # noqa: BLE001
                log.warning("Passo «%s» della scena %s non riuscito: %s", passo, k, e)
                r = None
            if r == "permesso" or not r or str(r).startswith("NON FATTO"):
                perche = {"permesso": " (non hai il permesso)"}.get(r) or {"muta_app": " (non sta suonando)", "volume_app": " (non sta suonando)",
                                                                           "obs": " (OBS è già aperto o non c'è)"}.get(c[0], "")
                non_fatti.append(passo + perche)
            elif c[0] == "dici":
                detto = True
            elif c[0] == "diretta":
                fatti.append("la diretta aspetta il tuo sì")
            elif c[0] != "aspetta":
                fatti.append(passo)
            continue
        if c[0] == "telefono":  # una cosa del telefono: la fa l'app Android (solo per l'utente)
            from . import cellulare

            if getattr(ctx, "livello", "") != "proprietario":
                non_fatti.append(passo + " (il telefono lo comanda solo l'utente)")
            elif not cellulare.collegato():
                non_fatti.append(passo + " (l'app del telefono non è collegata)")
            else:
                azione, dati = passo_telefono(c[1])
                r = await cellulare.comanda(azione, dati)
                (fatti if r.get("ok") else non_fatti).append(passo)
            continue
        try:
            r = await comandi_rapidi.esegui(*c, ctx=ctx)
        except Exception as e:  # noqa: BLE001
            log.warning("Passo «%s» della scena %s non riuscito: %s", passo, k, e)
            r = None
        if isinstance(r, dict):
            r = r.get("testo")
        if r and not str(r).startswith("NON FATTO") and "permesso" not in str(r):
            fatti.append(passo)
        else:
            non_fatti.append(passo + (" (non hai il permesso)" if r and "permesso" in str(r) else ""))
    nome_detto = NOMI_PROTOCOLLI.get(k) or f"«{scena.get('nome') or k}»"
    testo = ""
    if fatti:
        testo = f"Scena {nome_detto}: " + ", ".join(fatti) + "."
    if non_fatti:
        testo += (" " if testo else "") + "Non riuscito: " + ", ".join(non_fatti) + "."
    return testo or ("Fatto." if detto else "")


# --- Uscendo o andando a dormire: cosa è rimasto acceso? --------------------------------------------------------------
def _nome(d: dict) -> str:
    """«luce in soggiorno», «macchina del caffè in cucina»: si dice bene a voce."""
    return (d["nome"] + (f" in {d['stanza']}" if d.get("stanza") else "")).strip().lower()


async def rimasti_accesi(protocollo: str) -> tuple[list[dict], list[dict]]:
    """(luci e prese accese, serrande aperte: solo per la notte)."""
    from . import domotica

    if protocollo not in ("uscita", "notte") or not domotica.dispositivi():
        return [], []
    tutti = await domotica.elenco_con_stato()
    accesi = [d for d in tutti if d["tipo"] in ("luce", "presa") and d.get("raggiungibile") and d.get("acceso")]
    aperte = [d for d in tutti if protocollo == "notte" and d["tipo"] == "serranda" and d.get("raggiungibile")
              and (d.get("posizione") or 0) > 0]
    return accesi, aperte


async def porte_aperte(protocollo: str) -> list[dict]:
    """Uscendo o andando a dormire: porte, finestre e cancelli che i sensori dicono ancora aperti."""
    from . import domotica

    quali = [d for d in domotica.dispositivi() if d.get("misura") in ("porta", "finestra") or d["tipo"] == "varco"]
    if protocollo not in ("uscita", "notte") or not quali:
        return []
    return [d for d in await domotica.elenco_con_stato(quali) if d.get("raggiungibile") and (d.get("attivo") or d.get("aperto"))]


async def dopo_protocollo(protocollo: str, ctx) -> str:
    """Dopo «sto uscendo», «buonanotte», «sono tornato», «buongiorno»: la scena dell'utente per quel momento, se c'è;
    altrimenti (uscendo o a letto) chi è rimasto acceso, con la domanda «li spengo?» che aspetta il sì."""
    from . import domotica, permessi, strumenti

    if ctx is None:
        return ""
    if protocollo in scene():
        esito = await esegui(protocollo, ctx)
        return esito
    accesi, aperte = await rimasti_accesi(protocollo)
    accesi = [d for d in accesi if permessi.puo(ctx, domotica.CATEGORIA[d["tipo"]])]
    aperte = [d for d in aperte if permessi.puo(ctx, "serrande")]
    porte = await porte_aperte(protocollo) if permessi.puo(ctx, "varchi") else []
    nota = f"Attenzione, risulta ancora apert{'o' if len(porte) == 1 else 'i'}: {', '.join(_nome(d) for d in porte)}." if porte else ""
    if not accesi and not aperte:
        return nota

    def _lista(ds):
        nomi = [_nome(d) for d in ds]
        return nomi[0] if len(nomi) == 1 else ", ".join(nomi[:-1]) + " e " + nomi[-1]

    parti = []
    if accesi:
        parti.append(f"ancora acces{'o' if len(accesi) == 1 else 'i'}: {_lista(accesi)}.")
    if aperte:
        parti.append(f"{'Ancora' if accesi else 'ancora'} apert{'a' if len(aperte) == 1 else 'e'}: {_lista(aperte)}.")
    verbi = " e ".join(v for v, c in (("spengo", accesi), ("chiudo", aperte)) if c)
    domanda = (nota + " " if nota else "") + "Ah, " + " ".join(parti) + f" {verbi.capitalize()} tutto?"

    async def sistema():
        esiti = []
        for d in accesi:
            esiti.append(await domotica.comanda(d, "spegni"))
        for d in aperte:
            esiti.append(await domotica.comanda(d, "chiudi"))
        riusciti = sum(1 for e in esiti if e is True)
        return (f"Fatto: {riusciti} su {len(esiti)}." if riusciti < len(esiti) else
                ("Spento" if accesi and not aperte else "Chiuso" if aperte and not accesi else "Fatto") + ", tutto a posto.")

    strumenti._attesa(ctx, f"{verbi}: {_lista(accesi + aperte)}", sistema)
    return domanda
