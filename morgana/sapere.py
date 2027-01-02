"""Le cose che Morgana sa dire subito, senza passare dal cervello: che giorno di festa è, che tempo fa, cosa sa fare davvero.

Un cervello gratuito per «che tempo fa?» ci mette tre secondi, consuma migliaia di parole della quota del giorno e a volte sbaglia
(«oggi è Natale» il 26). Qui la risposta è una frase fatta con i dati veri. L'elenco delle espressioni e delle risposte è uno solo,
web/sapere.json, e lo usa anche il telefono quando risponde da solo (web/sapere.js): cambiando le regole di qui vanno cambiate lì."""
import json
import re
import time
import unicodedata
from datetime import date, datetime, timedelta

from . import config

_letto: dict = {"quando": 0.0, "dati": {}}
GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"]
PARTI = {"mattina": (6, 12), "pomeriggio": (12, 18), "sera": (18, 24), "notte": (0, 6)}


def elenco() -> dict:
    f = config.WEB / "sapere.json"
    try:
        quando = f.stat().st_mtime
        if quando != _letto["quando"]:
            _letto.update(quando=quando, dati=json.loads(f.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return _letto["dati"]


def _liscia(parola: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", parola.lower()) if not unicodedata.combining(c))


def _parole(testo: str) -> tuple[list[str], list[str]]:
    """Le parole come le ha dette e le stesse spogliate, nello stesso ordine; via il nome e i convenevoli."""
    dette = re.findall(r"[^\W_]+", unicodedata.normalize("NFC", testo or ""))
    lisce = [_liscia(p) for p in dette]
    while lisce and lisce[0] in ("morgana", "ehi", "hey", "ok", "ciao", "senti", "scusa"):
        dette, lisce = dette[1:], lisce[1:]
    while lisce and lisce[-1] in ("morgana", "grazie", "favore", "cortesia"):
        if lisce[-1] in ("favore", "cortesia") and len(lisce) > 1 and lisce[-2] == "per":
            dette, lisce = dette[:-1], lisce[:-1]
        dette, lisce = dette[:-1], lisce[:-1]
    return dette, lisce


def spoglia(testo: str) -> str:
    return " ".join(_parole(testo)[1])


# --- Le feste ---------------------------------------------------------------------------------------------------------
def pasqua(anno: int) -> date:
    a, b, c = anno % 19, anno // 100, anno % 100
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    j = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * j) // 451
    mese, giorno = divmod(h + j - 7 * m + 114, 31)
    return date(anno, mese, giorno + 1)


def festa(giorno: date) -> tuple[str, bool]:
    """(nome, è festivo davvero?); ("", False) se è un giorno come gli altri."""
    d, chiave = elenco(), f"{giorno.month}-{giorno.day}"
    p = pasqua(giorno.year)
    if giorno == p:
        return "Pasqua", True
    if giorno == p + timedelta(days=1):
        return "Pasquetta", True
    if chiave in d.get("feste", {}):
        return d["feste"][chiave], True
    return d.get("quasi_feste", {}).get(chiave, ""), False


def detta_festa(giorno: date) -> str:
    """« È Santo Stefano, giorno festivo.» da mettere in fondo alla data (con quella di domani); "" se non c'è niente."""
    righe = []
    for quando, g in (("È", giorno), ("Domani è", giorno + timedelta(days=1))):
        nome, vero = festa(g)
        if nome:
            righe.append(f" {quando} {nome}{', giorno festivo: molti negozi sono chiusi o fanno orario ridotto' if vero else ''}.")
    return "".join(righe)


def oggi_a_parole(adesso: datetime | None = None) -> str:
    g = (adesso or datetime.now()).date()
    nome, _ = festa(g)
    return f"{GIORNI[g.weekday()]} {g.day} {MESI[g.month - 1]}{', ' + nome if nome else ''}"


# --- Il tempo ---------------------------------------------------------------------------------------------------------
_ultimo: dict = {"quando": 0.0, "chiesto": None}


def ricorda(chiesto: dict):
    _ultimo.update(quando=time.time(), chiesto=chiesto)


def recente() -> dict | None:
    """L'ultima domanda sul tempo, se è di poco fa: per «e domani?»."""
    return _ultimo["chiesto"] if time.time() - _ultimo["quando"] < 180 else None


def tempo_chiesto(testo: str, prima: dict | None = None) -> dict | None:
    """{"chiede": tempo|pioggia|gradi, "quando", "citta", "qui": bool} se la frase chiede solo del tempo; se no None.
    `prima`: l'ultima domanda sul tempo, per «e domani?», «e a Milano?»."""
    t = elenco().get("tempo") or {}
    dette, lisce = _parole(testo)
    if not t or not 1 <= len(lisce) <= 14:
        return None
    frase = " ".join(lisce)
    trovato = {"chiede": "", "quando": "", "citta": "", "qui": False, "casa": False}

    def pezzo(i: int) -> int:
        """Da questa parola comincia un quando o un dove? Quante parole occupa (0 = no)."""
        resto = " ".join(lisce[i:])
        for nome, espressione in t["quando"]:
            m = re.match(rf"(?:{espressione})(?= |$)", resto)
            if m:
                if trovato["quando"]:
                    return 0
                trovato["quando"] = nome
                return len(m.group().split())
        for chiave in ("qui", "casa"):
            m = re.match(rf"{t[chiave]}(?= |$)", resto)
            if m:
                trovato[chiave] = True
                return len(m.group().split())
        if lisce[i] in ("a", "ad", "di", "in", "per") and i + 1 < len(lisce) and not trovato["citta"]:
            fine = i + 1
            while fine < len(lisce) and fine - i <= 4:
                coda = " ".join(lisce[fine:])
                if fine > i + 1 and any(re.match(rf"(?:{e})(?= |$)", coda) for e in [*(q for _, q in t["quando"]), t["tempo"], t["pioggia"], t["gradi"]]):
                    break
                fine += 1
            citta = lisce[i + 1:fine]
            if any(re.fullmatch(t["non_citta"], p) or p.isdigit() for p in citta) or len(" ".join(citta)) < 2:
                return 0
            nome = " ".join(dette[i + 1:fine])
            trovato["citta"] = re.sub(r"(?i)\b(l|d|all|dell|nell|sant) (?=\w)", r"\1'", nome)
            return fine - i
        return 0

    def coda(i: int) -> bool:
        while i < len(lisce):
            n = pezzo(i)
            if not n:
                return False
            i += n
        return True

    if prima and lisce[0] == "e" and len(lisce) > 1:  # «e domani?», «e a Milano?», «e stasera?»
        if coda(1) and (trovato["quando"] or trovato["citta"] or trovato["qui"] or trovato["casa"]):
            return {**prima, "quando": trovato["quando"] or prima["quando"], "citta": trovato["citta"] or (
                "" if trovato["qui"] or trovato["casa"] else prima["citta"]), "qui": trovato["qui"], "casa": trovato["casa"]}
        trovato = {"chiede": "", "quando": "", "citta": "", "qui": False, "casa": False}
    i = 1 if lisce[0] == "e" else 0
    for _ in range(2):  # «domani piove?», «a Milano che tempo fa?»
        i += pezzo(i) if i < len(lisce) else 0
    resto = " ".join(lisce[i:])
    for chiede in ("tempo", "pioggia", "gradi"):
        m = re.match(rf"{t['inizio']}(?:{t[chiede]})(?= |$)", resto)
        if m:
            trovato["chiede"] = chiede
            return trovato if coda(i + len(m.group().split())) else None
    return None


def _a(citta: str) -> str:
    return ("ad " if citta[:1] in "aA" else "a ") + citta


def _gradi(n: int) -> str:
    if n < 0:
        return "c'è 1 grado sotto zero" if n == -1 else f"ci sono {-n} gradi sotto zero"
    return "c'è 1 grado" if n == 1 else "ci sono zero gradi" if n == 0 else f"ci sono {n} gradi"


def _pioggia(p: int) -> str:
    if p >= 55:
        return f"pioggia probabile, {p} per cento: prendi l'ombrello"
    return f"un po' di rischio di pioggia, {p} per cento" if p >= 25 else "niente pioggia"


def _cielo(codice: int, quando: str) -> str:
    tutti = elenco()["tempo"][quando]
    return tutti.get(str(codice)) or ("il tempo è variabile" if quando == "adesso" else "variabile")


def _pezzo_giorno(g: dict) -> str:
    return f"{_cielo(g['codice'], 'poi')}, tra {g['min']} e {g['max']} gradi, {_pioggia(g['pioggia'] or 0)}"


def _maiuscola(s: str) -> str:
    return s[:1].upper() + s[1:]


def tempo_detto(m: dict, chiede: str = "tempo", quando: str = "", adesso: datetime | None = None) -> str:
    """La frase da dire. `m`: {"citta", "codice", "temperatura", "percepita", "giorni": [{"data", "min", "max", "pioggia", "codice"}],
    "prossime_ore": [{"data", "ora", "pioggia", "temperatura", "codice"}]}. "" se per quel giorno non ci sono dati."""
    adesso = adesso or datetime.now()
    citta, giorni = _a(m["citta"]), m["giorni"]
    oggi = giorni[0]["data"] if giorni else adesso.strftime("%Y-%m-%d")
    base = date.fromisoformat(oggi)
    per_data = {g["data"]: g for g in giorni}
    quando, _, parte = quando.partition(":")

    def fra(n: int) -> dict | None:
        return per_data.get((base + timedelta(days=n)).isoformat())

    if quando in ("", "adesso", "oggi") and not parte:
        g, ora = giorni[0], adesso.hour
        dopo = [h for h in m.get("prossime_ore", []) if h["data"] == oggi and int(h["ora"][:2]) > ora]
        if chiede == "pioggia":
            if m["codice"] >= 51:
                smette = next((h for h in dopo if h["pioggia"] < 30), None)
                return f"Sì, {citta} {_cielo(m['codice'], 'adesso')}." + (f" Dovrebbe smettere verso le {int(smette['ora'][:2])}." if smette else "")
            bagnata = next((h for h in dopo if h["pioggia"] >= 50), None)
            if bagnata:
                return f"Adesso no, ma {citta} verso le {int(bagnata['ora'][:2])} è probabile: {bagnata['pioggia']} per cento. Prendi l'ombrello."
            resto = max([h["pioggia"] for h in dopo], default=g["pioggia"] or 0)
            return f"No, {citta} non piove" + (f", e oggi non dovrebbe." if resto < 25 else f". Più tardi c'è un po' di rischio, {resto} per cento.")
        sentita = "" if abs(m["percepita"] - m["temperatura"]) < 3 else f", ma se ne sentono {m['percepita']}"
        prima = f"{_maiuscola(citta)} {_gradi(m['temperatura'])}{sentita}"
        if chiede == "tempo":
            prima += f"{',' if sentita else ''} e {_cielo(m['codice'], 'adesso')}"
        if ora >= 20 and quando != "adesso" and fra(1):  # di sera quello che conta è domani
            return f"{prima}. Domani {_pezzo_giorno(fra(1))}."
        return f"{prima}. Oggi tra {g['min']} e {g['max']} gradi" + (f", {_pioggia(g['pioggia'] or 0)}." if m["codice"] < 51 else ".")
    if quando == "weekend":
        scelti = [fra(n) for n in range(7) if (base + timedelta(days=n)).weekday() >= 5][:1 if base.weekday() == 6 else 2]
        scelti = [g for g in scelti if g]
        if not scelti:
            return ""
        return f"{_maiuscola(citta)}: " + "; ".join(f"{GIORNI[date.fromisoformat(g['data']).weekday()]} {_pezzo_giorno(g)}" for g in scelti) + "."
    if quando == "giorni":
        nomi = ["oggi", "domani", "dopodomani"]
        return f"{_maiuscola(citta)}: " + "; ".join(f"{nomi[i]} {_pezzo_giorno(g)}" for i, g in enumerate(giorni[:3])) + "."
    if quando in ("oggi", "domani", "dopodomani"):
        n = ("oggi", "domani", "dopodomani").index(quando)
        nome = {"oggi": "", "domani": "domani", "dopodomani": "dopodomani"}[quando]
    else:  # g0…g6: un giorno della settimana (0 = domenica); se è oggi, quello della prossima
        voluto = (int(quando[1]) - 1) % 7
        n = (voluto - base.weekday()) % 7 or 7
        nome = GIORNI[voluto]
    g = fra(n)
    if parte:
        da, a = PARTI[parte]
        if parte == "notte":
            n += 1  # «stanotte» è già domani
        giorno = (base + timedelta(days=n)).isoformat()
        ore = [h for h in m.get("prossime_ore", []) if h["data"] == giorno and da <= int(h["ora"][:2]) < a]
        if not ore:
            return ""
        nome = {"mattina": "stamattina", "pomeriggio": "oggi pomeriggio", "sera": "stasera", "notte": "stanotte"}[parte] if quando == "oggi" else f"{nome} {parte}"
        gradi = [h["temperatura"] for h in ore]
        codici = [h["codice"] for h in ore]
        g = {"codice": max(codici) if max(codici) >= 45 else max(set(codici), key=codici.count), "min": min(gradi), "max": max(gradi),
             "pioggia": max(h["pioggia"] for h in ore)}
    if not g:
        return ""
    p = g["pioggia"] or 0
    if chiede == "pioggia":
        if p >= 55:
            return f"Sì, {nome} {citta} è probabile che piova: {p} per cento."
        if p >= 25:
            return f"Forse: {nome} {citta} c'è il {p} per cento di probabilità. Meglio portare l'ombrello."
        return f"No, {nome} {citta} non dovrebbe piovere."
    if g["max"] - g["min"] <= 1:
        return f"{_maiuscola(nome)} {citta}: {_cielo(g['codice'], 'poi')}, intorno ai {g['max']} gradi, {_pioggia(p)}."
    return f"{_maiuscola(nome)} {citta}: {_pezzo_giorno(g)}."


# --- Cosa sa fare davvero -----------------------------------------------------------------------------------------------
def so_fare(testo: str) -> dict | None:
    """«Saresti capace di fare un montaggio video?»: la risposta vera, presa dall'elenco. {"id", "testo", "pc", "si"}; None se la domanda
    non è in elenco, o se è già una richiesta («sapresti disegnarmi un drago»): allora ci pensa il cervello."""
    from . import funzioni, pacchetti

    d, frase = elenco(), spoglia(testo)
    if not d or not 2 <= len(frase.split()) <= 16:
        return None
    if re.fullmatch(d["cosa_sai"], frase):
        fuori = [s["nome"] for k, s in funzioni.SERIE.items() if pacchetti.manca(k)]
        testo = d["riassunto"]
        for k, parola in (("modelli3d", " modelli 3D,"), ("video", " video,")):
            testo = testo.replace(parola, "") if pacchetti.manca(k) else testo
        return {"id": "tutto", "testo": testo + (f" Altre cose le aggiungo quando ti servono: {', '.join(fuori[:4])}{' e altro ancora' if len(fuori) > 4 else ''}." if fuori else ""),
                "pc": False, "si": True}
    # «puoi disegnarmi un drago?» è una richiesta; «puoi collegarti a Steam?» è comunque una domanda su cosa sa fare
    m, chiede = re.match(d["abile"], frase), re.match(d["chiede"], frase)
    if not m and not chiede:
        return None
    for c in d["capacita"]:
        if re.fullmatch(c["cosa"], (m or chiede).group(1)) and (m or c.get("anche_puoi")):
            prova = f" Prova con «{c['prova']}»." if c.get("prova") and c.get("si", True) else ""
            if c.get("funzione") and pacchetti.manca(c["funzione"]):  # la saprebbe fare, ma adesso è nel magazzino
                prova = d["non_ce"].format(nome=funzioni.SERIE[c["funzione"]]["nome"])
            return {"id": c["id"], "testo": c["testo"] + prova, "pc": bool(c.get("pc")), "si": c.get("si", True)}
    return None


# --- Le domande generali --------------------------------------------------------------------------------------------------
# «Cosa succede se premo F11?», «perché il cielo è blu?»: non servono la sua memoria, l'agenda o le regole di quaranta strumenti.
# Con tutto quello dietro la domanda non entrava nei limiti del cervello più veloce e finiva su quelli lenti (28 secondi)
_GENERALE = re.compile(
    r"(?:e |ma |allora |quindi |invece )?(?:mi (?:sai|puoi) dire |sai (?:dirmi )?|dimmi )?(?:"
    r"(?:che )?cosa succede (?:se|quando) .+|che succede (?:se|quando) .+|"
    r"a (?:che )?(?:cosa )?serv(?:e|ono) .+|(?:che )?cos e .+|(?:che )?cosa (?:e|sono) .+|che cos e .+|"
    r"(?:che )?cosa (?:significa|vuol dire|vuole dire) .+|che (?:significa|vuol dire) .+|"
    r"(?:come mai|perche) (?:il|lo|la|l|i|gli|le|un|una|si|quando|se|in|a|nel|nella|non) .+|"
    r"quant[oaie] (?:e|sono|era|erano) (?:alt|lung|largh|larg|grand|pes|profond|vecchi|antic|veloc|cald|fredd)\w* .+|"
    r"quant[oaie] (?:pesa|pesano|misura|misurano|vive|vivono|dura|durano) .+|quant[ie] \w+ (?:ha|hanno|ci sono in|servono per|contiene) .+|"
    r"chi (?:era|erano|e stat[oa]|ha (?:scritto|inventato|dipinto|scoperto|fondato|costruito|composto)) .+|"
    r"(?:che|quale|qual e la|quali sono le) differenz[ae] .+|in che (?:anno|secolo|continente|paese|stato|regione) .+|"
    r"(?:qual|quale|quali) (?:e|sono) .+|dove si trova(?:no)? .+|"
    r"come (?:si (?:chiama|chiamano|dice|scrive|pronuncia)|funziona(?:no)?) .+|(?:e vero|davvero|ma e vero) che .+|"
    r"che (?:tasto|tasti|combinazione|scorciatoia) .+)")
# …ma non se parla di lui, di lei, di adesso o di qualcosa che va guardato
_NON_GENERALE = re.compile(
    r"\b(?:mi|mio|mia|miei|mie|io|ho|devo|dovrei|posso|potrei|noi|nostr\w|abbiamo|siamo|tu|tuo|tua|tuoi|tue|ti|te|sei|hai|puoi|sai|morgana|"
    r"quest[oaie]|quell[oaie]|qui|qua|li|oggi|domani|dopodomani|ieri|stasera|stamattina|stanotte|adesso|ora|attual\w*|recent\w*|"
    r"ultim[oaie]|nuov[oaie]|uscit[oaie]|uscira|esce|prossim[oaie]|settimana|lunedi|martedi|mercoledi|giovedi|venerdi|sabato|domenica|"
    r"prezz\w+|cost[aoi]|costano|quotazion\w+|vale|valgono|meteo|piove|pioggia|tempo fa|notizi\w+|mail|email|posta|whatsapp|messaggi\w*|"
    r"promemoria|impegn\w+|calendario|agenda|lezion\w+|esam[ei]|partit[ae]|classifica|campion\w*|presidente|premier|papa|sindaco|"
    r"apert[oaie]|chius[oaie]|orari\w*|(?:il|del|al|dal|nel) (?:mio )?(?:computer|pc|telefono|cellulare|portatile|wifi|router)|al cinema|in tv|desktop|(?:il|i|del|dei) file|l app|cartella|documenti|lol|league|buff|password|vicin[oaie]|successo|suona|canzone|programma (?:che|per)|crea\w*|scriv\w+|fammi|metti|apri|cerca|traduci|spieg\w+)\b")


def domanda_generale(testo: str) -> bool:
    """Una domanda di cultura generale o su come funziona una cosa, tutta nella frase: si risponde subito, in due frasi."""
    frase = spoglia(testo)
    return 4 <= len(frase.split()) <= 22 and bool(_GENERALE.fullmatch(frase)) and not _NON_GENERALE.search(frase)


# --- I fatti precisi e le cose pericolose --------------------------------------------------------------------------------
def da_verificare(testo: str) -> dict | None:
    """Una domanda a cui non si risponde a memoria: anni, persone, prezzi, codici postali («fatti»), oppure benzina, candeggina, medicine
    («pericoli»). {"controlla", "onesta"}, o None. A memoria i modelli gratuiti sbagliano gli anni e inventano gruppi e rimedi."""
    d, frase = elenco(), spoglia(testo)
    if not d.get("fatti") or not 3 <= len(frase.split()) <= 40:
        return None
    if re.search(d["pericoli"]["domanda"], frase) and re.search(d["pericoli"]["cosa"], frase):
        return d["pericoli"]
    return d["fatti"] if re.search(d["fatti"]["domanda"], frase) and not re.search(d["fatti"]["altro"], frase) else None


# --- «È aperto?» ---------------------------------------------------------------------------------------------------------
def chiede_se_aperto(testo: str, prima: str = "") -> bool:
    """La domanda è se un negozio o un locale è aperto (a memoria i modelli tirano a indovinare). `prima`: la domanda di prima, per
    «e la birreria Jessica?»."""
    d, frase = elenco().get("aperture") or {}, spoglia(testo)
    if not d or not frase or len(frase.split()) > 22:
        return False
    if re.search(d["domanda"], frase):
        return not re.search(d["altro"], frase)
    return bool(prima and re.search(d["seguito"], frase) and len(frase.split()) <= 7 and not re.search(d["altro"], frase)
                and chiede_se_aperto(prima))


def dice_se_aperto(risposta: str) -> bool:
    d = elenco().get("aperture") or {}
    return bool(d and re.search(d["detto"], spoglia(risposta)))


def controlla_apertura() -> str:
    return elenco()["aperture"]["controlla"].replace("{oggi}", oggi_a_parole())


def apertura_non_controllata() -> str:
    nome, vero = festa(date.today())
    oggi = f"oggi è {nome} e molti cambiano orario" if vero else "gli orari cambiano"
    return elenco()["aperture"]["onesta"].replace("{oggi}", oggi)
