"""Le scadenze: bollette, rate, assicurazione, bollo, documenti, consegne di lavoro. Morgana le tiene a mente e avvisa in
tempo, finché l'utente non dice che è fatta.

Arrivano in due modi: le dice l'utente («la revisione scade il 20 marzo») oppure Morgana le trova da sola in un'email
importante («bolletta di 45,30 € da pagare entro il 15 gennaio»). Quanto prima avvisa dipende da quanto manca: un mese,
una settimana, qualche giorno, il giorno stesso; la sera dell'ultimo giorno, se non è ancora fatta, squilla il telefono.

Gli avvisi sono promemoria come gli altri (memoria.impegni, con ⏳ davanti): valgono dopo un riavvio, passano alla
sveglia dell'app del telefono e suonano anche a PC spento. Quando la scadenza è fatta o tolta, spariscono.
"""
import json
import logging
import re
import secrets
import time
from datetime import date, datetime, timedelta

from . import memoria

log = logging.getLogger("morgana.scadenze")
ORA_AVVISO = 9
ORA_ULTIMO = 18  # l'ultimo avviso, il giorno stesso: come una chiamata
RIPETI = {"mese": "ogni mese", "anno": "ogni anno"}
TENUTE_DOPO = 3  # giorni: passata e non segnata, resta nell'elenco ancora un po' e poi va via (o alla volta dopo)
MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre",
        "dicembre"]
GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]


def _tutte() -> list[dict]:
    try:
        return json.loads(memoria.leggi("scadenze") or "[]")
    except ValueError:
        return []


def _salva(lista: list[dict]):
    memoria.imposta("scadenze", json.dumps(lista[-300:], ensure_ascii=False))


def _giorno(s: dict) -> date:
    return date.fromisoformat(s["giorno"])


def _euro(importo) -> str:
    return f"{importo:,.2f}".replace(",", " ").replace(".", ",").replace(" ", ".").replace(",00", "") + " €" if importo else ""


def giorno_a_parole(g: date, oggi: date | None = None) -> str:
    """«oggi», «domani», «venerdì 15 gennaio», «venerdì 15 gennaio 2028»."""
    oggi = oggi or date.today()
    tra = (g - oggi).days
    if tra in (-1, 0, 1):
        return ("ieri", "oggi", "domani")[tra + 1]
    return f"{GIORNI[g.weekday()]} {g.day} {MESI[g.month - 1]}" + (f" {g.year}" if tra > 330 or tra < -30 else "")


def frase(s: dict, oggi: date | None = None) -> str:
    """«Bolletta Enel, 45,30 €: scade domani»."""
    oggi = oggi or date.today()
    verbo = "è scaduta" if _giorno(s) < oggi else "scade"
    return f"{s['cosa']}{', ' + _euro(s.get('importo')) if s.get('importo') else ''}: {verbo} {giorno_a_parole(_giorno(s), oggi)}"


# --- Gli avvisi (promemoria con ⏳) -------------------------------------------------------------------------------------
def _tappe(mancano: int, ripeti: str) -> list[int]:
    """Quanti giorni prima avvisare, secondo quanto manca."""
    if ripeti == "anno" or mancano > 60:
        return [30, 7, 1, 0]
    if ripeti == "mese" or mancano <= 14:
        return [3, 0] if mancano > 3 else [1, 0]
    return [7, 1, 0]


def _metti_avvisi(s: dict, adesso: datetime | None = None):
    """Toglie gli avvisi di prima e mette quelli giusti (solo nel futuro)."""
    from . import urgenze

    for ident in s.get("avvisi") or []:
        if memoria.stato_impegno(ident) in (0, 1):
            memoria.cancella_impegno(ident)
    s["avvisi"] = []
    if s.get("fatta"):
        return
    adesso, g = adesso or datetime.now(), _giorno(s)
    # il giorno è scritto per esteso: il telefono lo può suonare anche con ore di ritardo, e «domani» sarebbe sbagliato
    testo = (f"{s['cosa']}{', ' + _euro(s.get('importo')) if s.get('importo') else ''}: scade {GIORNI[g.weekday()]} {g.day} "
             f"{MESI[g.month - 1]}")
    for prima in s.get("prima") or _tappe((g - adesso.date()).days, s.get("ripeti") or ""):
        quando = datetime.combine(g - timedelta(days=prima), datetime.min.time()).replace(hour=ORA_AVVISO)
        if quando > adesso:
            s["avvisi"].append(memoria.aggiungi_impegno(memoria.SEGNO_SCADENZA + testo, quando.timestamp()))
    ultimo = datetime.combine(g, datetime.min.time()).replace(hour=ORA_ULTIMO)
    if ultimo > adesso:
        segno = "" if urgenze.spente() else memoria.SEGNO_CHIAMATA
        s["avvisi"].append(memoria.aggiungi_impegno(segno + memoria.SEGNO_SCADENZA + testo, ultimo.timestamp()))


def quando_avviso(s: dict) -> str:
    """«Te lo ricordo martedì 12 gennaio e il giorno stesso.»"""
    giorni = []
    for ident in s.get("avvisi") or []:
        riga = memoria.impegno(ident)
        g = datetime.fromtimestamp(riga["quando"]).date() if riga else None
        if g and g not in giorni:
            giorni.append(g)
    detti = ["il giorno stesso" if g == _giorno(s) else giorno_a_parole(g) for g in giorni]
    if not detti:
        return "È per oggi: non faccio in tempo a ricordartela."
    return "Te la ricordo " + (", ".join(detti[:-1]) + " e " if len(detti) > 1 else "") + detti[-1] + "."


def riallinea():
    """Dopo un cambio delle impostazioni (chiamate sì o no): gli avvisi di tutte le scadenze ancora aperte."""
    lista = _tutte()
    for s in lista:
        if not s.get("fatta"):
            _metti_avvisi(s)
    _salva(lista)


def di_avviso(ident: int) -> dict | None:
    """La scadenza a cui appartiene un promemoria con ⏳ (None se è già fatta o tolta)."""
    return next((s for s in _tutte() if ident in (s.get("avvisi") or []) and not s.get("fatta")), None)


# --- Aggiungere, fare, togliere ------------------------------------------------------------------------------------------
def _parole(testo: str) -> set[str]:
    return {p for p in re.findall(r"\w{4,}", (testo or "").lower())} - {"scade", "scadenza", "della", "delle", "dello", "entro", "pagare",
                                                                        "email", "importante"}


def aggiungi(cosa: str, giorno: str | date, importo: float | None = None, ripeti: str = "", fonte: str = "tu", chi: str = "",
             prima: list[int] | None = None) -> tuple[dict, bool]:
    """(la scadenza, se è nuova). La stessa cosa nello stesso giorno non si raddoppia (l'email arriva anche due volte, e
    un sollecito parla della stessa bolletta). ValueError se il giorno non va bene."""
    g = giorno if isinstance(giorno, date) else date.fromisoformat(str(giorno)[:10])
    cosa = re.sub(r"\s+", " ", cosa or "").strip(" .:;,-")[:90]
    if not cosa:
        raise ValueError("manca cosa scade")
    ripeti = ripeti if ripeti in RIPETI else ""
    oggi = date.today()
    if g < oggi and ripeti:  # «l'assicurazione scade il 3 marzo, ogni anno», detto a dicembre
        g = datetime.fromtimestamp(memoria.prossima_volta(datetime.combine(g, datetime.min.time()).timestamp(), ripeti)).date()
    if g < oggi:
        raise ValueError("quel giorno è già passato")
    lista = _tutte()
    for s in lista:
        if s["giorno"] == g.isoformat() and (_parole(s["cosa"]) & _parole(cosa) or (chi and chi.lower() == (s.get("chi") or "").lower())):
            if fonte == "tu" and not s.get("fatta"):  # quello che dice l'utente vale di più di quello letto nell'email
                s.update(cosa=cosa[0].upper() + cosa[1:], importo=importo or s.get("importo"), ripeti=ripeti or s.get("ripeti", ""))
                _metti_avvisi(s)
                _salva(lista)
            return s, False
    s = {"id": secrets.token_hex(3), "cosa": cosa[0].upper() + cosa[1:], "giorno": g.isoformat(), "importo": importo or None,
         "ripeti": ripeti, "fonte": fonte, "chi": (chi or "")[:60], "creata": time.time(), "fatta": 0, "avvisi": []}
    if prima:
        s["prima"] = sorted({int(p) for p in prima if 0 <= int(p) <= 90} | {0}, reverse=True)
    _metti_avvisi(s)
    lista.append(s)
    _salva(lista)
    log.info("Scadenza nuova (%s) per il %s", fonte, s["giorno"])
    return s, True


def aperte(giorni: int | None = None) -> list[dict]:
    """Quelle ancora da fare, dalla più vicina. Le passate da qualche giorno si mettono via (o vanno alla volta dopo)."""
    oggi, lista, cambiate = date.today(), _tutte(), False
    for s in lista:
        if not s.get("fatta") and (oggi - _giorno(s)).days > TENUTE_DOPO:
            cambiate = True
            _avanti(s) if s.get("ripeti") else s.update(fatta=-1)  # -1: passata senza che l'utente dicesse niente
    if cambiate:
        _salva(lista)
    resto = sorted((s for s in lista if not s.get("fatta")), key=lambda s: s["giorno"])
    return [s for s in resto if giorni is None or (_giorno(s) - oggi).days <= giorni]


def _avanti(s: dict):
    """Una scadenza che si ripete passa alla volta dopo."""
    inizio = datetime.combine(_giorno(s), datetime.min.time()).timestamp()
    s["giorno"] = datetime.fromtimestamp(memoria.prossima_volta(inizio, s["ripeti"], max(time.time(), inizio))).date().isoformat()
    s["importo"] = None  # la bolletta dopo ha un altro importo
    _metti_avvisi(s)


def trova(quale: str) -> list[dict]:
    """Per numero nell'elenco, per codice o per parole («la bolletta della luce», «il bollo»)."""
    quale, tutte = (quale or "").strip().lower(), aperte()
    esatte = [s for s in tutte if s["id"] == quale]  # prima i codici: anche uno di sole cifre è un codice
    if esatte:
        return esatte
    if quale.isdigit():
        return tutte[int(quale) - 1:int(quale)] if int(quale) else []
    parole = {p for p in re.findall(r"\w{3,}", quale)} - {"che", "del", "della", "dello", "delle", "dei", "per", "la", "il", "una", "scadenza"}
    if not parole:
        return tutte if len(tutte) == 1 and not quale else []
    punti = [(sum(p in f"{s['cosa']} {s.get('chi') or ''}".lower() for p in parole), s) for s in tutte]
    migliore = max((p for p, _ in punti), default=0)
    return [s for p, s in punti if p == migliore] if migliore else []


def _chiudi(quale: str, togliere: bool) -> str:
    trovate = trova(quale)
    if not trovate:
        return "Non trovo quella scadenza." if aperte() else "Non ci sono scadenze in attesa."
    if len(trovate) > 1:
        return "NON FATTO: ce n'è più di una, chiedigli quale: " + "; ".join(frase(s) for s in trovate[:5]) + "."
    lista = _tutte()
    s = next(x for x in lista if x["id"] == trovate[0]["id"])
    if s.get("ripeti") and not togliere:
        _avanti(s)
        esito = f"Segnata: {s['cosa']} è a posto. La prossima è {giorno_a_parole(_giorno(s))}."
    else:
        s["fatta"] = time.time()
        _metti_avvisi(s)
        if togliere:
            lista.remove(s)
        esito = f"Tolta: {s['cosa']}." if togliere else f"Segnata: {s['cosa']} è a posto, non te la ricordo più."
    _salva(lista)
    return esito


def fatta(quale: str) -> str:
    return _chiudi(quale, False)


def togli(quale: str) -> str:
    return _chiudi(quale, True)


def a_parole(giorni: int | None = None) -> str:
    lista = aperte(giorni)
    if not lista:
        return "Nessuna scadenza" + (f" nei prossimi {giorni} giorni." if giorni else " in attesa.")
    totale = sum(s.get("importo") or 0 for s in lista)
    righe = [f"{i}. {frase(s)}" + (f" ({RIPETI[s['ripeti']]})" if s.get("ripeti") else "") + (" [letta in un'email]" if s.get("fonte") == "email" else "")
             for i, s in enumerate(lista[:20], 1)]
    return f"Scadenze ({len(lista)}):\n" + "\n".join(righe) + (f"\nIn tutto {_euro(totale)}." if totale and len(lista) > 1 else "")


def a_voce(giorni: int | None = None) -> str:
    """Le stesse, come frase da dire (comando immediato, anche senza cervelli online)."""
    lista = aperte(giorni)
    if not lista:
        return "Nessuna scadenza" + (" in quei giorni." if giorni is not None else ": sei a posto.")
    totale = sum(s.get("importo") or 0 for s in lista)
    detto = "Una scadenza: " if len(lista) == 1 else f"{len(lista)} scadenze: "
    return detto + "; ".join(frase(s) for s in lista[:6]) + (f"; e altre {len(lista) - 6}" if len(lista) > 6 else "") + "." + (
        f" In tutto {_euro(totale)}." if totale and len(lista) > 1 else "")


def per_saluto() -> str:
    """Per il buongiorno: solo quelle di oggi e domani (e quelle appena passate senza un «fatto»)."""
    vicine = [s for s in aperte(1)]
    return "; ".join(frase(s) for s in vicine[:3])


# --- Trovarle in un'email ------------------------------------------------------------------------------------------------
_NOMI_MESI = "|".join(m[:3] + r"[a-z]*" for m in MESI)
_DATA = (r"(?:(?P<g>\d{1,2})[/.\-](?P<m>\d{1,2})(?:[/.\-](?P<a>\d{4}|\d{2}))?|(?P<g2>\d{1,2})°?\s+(?P<m2>" + _NOMI_MESI +
         r")\.?(?:\s+(?P<a2>\d{4}))?|(?P<vicino>oggi|domani))")
SCADENZA = re.compile(r"(?:\bscad(?:e|enza|rà|ono|ranno)\b|\bentro(?: e non oltre)?\b|\bda pagare\b|\btermine\b|\bultimo giorno\b|"
                      r"\bpagamento (?:previsto|dovuto)\b|\baddebit\w*\b|\bin scadenza\b)(?P<mezzo>[^.!?]{0,45}?)\b" + _DATA + r"(?![\d/])", re.I)
IMPORTO = re.compile(r"(?:€|\beur\b|\beuro\b)\s?(\d{1,3}(?:[.\s]\d{3})*(?:,\d{2})?|\d+(?:[.,]\d{2})?)|"
                     r"(\d{1,3}(?:\.\d{3})*(?:,\d{2})?|\d+(?:[.,]\d{2})?)\s?(?:€|\beuro\b|\beur\b)", re.I)


def leggi(testo: str, adesso: datetime | None = None) -> dict | None:
    """{"giorno": date, "importo": float | None} se nel testo c'è una scadenza con il suo giorno."""
    oggi = (adesso or datetime.now()).date()
    for m in SCADENZA.finditer(testo or ""):
        if m["vicino"]:
            g = oggi + timedelta(days=m["vicino"].lower() == "domani")
        else:
            giorno = int(m["g"] or m["g2"])
            mese = int(m["m"]) if m["m"] else next((i for i, n in enumerate(MESI, 1) if n.startswith(m["m2"].lower()[:3])), 0)
            anno = int(m["a"] or m["a2"] or 0)
            anno += 2000 if 0 < anno < 100 else 0
            try:
                g = date(anno or oggi.year, mese, giorno)
                if not anno and (oggi - g).days > 60:  # «entro il 15 gennaio», letto a dicembre
                    g = g.replace(year=g.year + 1)
            except ValueError:
                continue
        if 0 <= (g - oggi).days <= 400:
            soldi = IMPORTO.search(testo)
            importo = None
            if soldi:
                n = re.sub(r"\s", "", soldi[1] or soldi[2])
                n = n.replace(".", "").replace(",", ".") if "," in n or re.fullmatch(r"\d{1,3}(\.\d{3})+", n) else n
                importo = float(n) or None
            return {"giorno": g, "importo": importo}
    return None


# parole che nell'oggetto non dicono di cosa si tratta
_INUTILI = re.compile(r"^\s*((re|r|fwd?|i|rif)\s*:\s*)+|\b(gentile cliente|avviso( importante)?|promemoria|importante|urgente)\b[:!]?|[«»\"]|"
                      r"\b(n\.?|nr\.?|num(ero)?\.?|#)\s?[\w/-]*\d[\w/-]*", re.I)


# di cosa si tratta, quando l'oggetto è una frase («La tua bolletta è disponibile» → «Bolletta»)
_COSA = re.compile(r"\b(bollett[ae]|fattur[ae]|rata|canone|quota|affitto|mutuo|assicurazione|polizza|bollo|multa|tassa|tributo|abbonamento|"
                   r"iscrizion[ei]|contributo|parcella|sollecito|revisione|tagliando|domanda|bando|consegna)\b"
                   r"( (condominiale|universitari[ae]|annuale|mensile|dell[ao]? \w+|del \w+|dell.\w+|di \w+))?", re.I)


def da_email(arrivo: dict) -> tuple[dict, bool] | None:
    """Un'email importante con una scadenza dentro → (scadenza, se è nuova). L'oggetto dice di cosa si tratta."""
    oggetto, anteprima = arrivo.get("testo") or "", arrivo.get("anteprima") or ""
    letta = leggi(f"{oggetto}. {anteprima}")
    if not letta:
        return None
    # dalle notifiche oggetto e anteprima arrivano attaccati: si tiene la prima frase, corta
    cosa = re.split(r"[.!?\n]|\s[-–|]\s|\bscad|\bentro\b|\bda pagare\b", _INUTILI.sub(" ", oggetto), maxsplit=1)[0]
    cosa = re.sub(r"\s+", " ", cosa).strip(" ,:;-")
    cosa = " ".join(cosa.split()[:8])
    if re.search(r"\b(è|sono|tua|tuo|tue|tuoi|vostr[aeio]|nuov[ao])\b", cosa, re.I) and (m := _COSA.search(cosa)):
        cosa = m[0]
    chi = (arrivo.get("mittente") or "").strip()
    if len(cosa) < 4:
        cosa = f"Email di {chi}"
    elif chi and not (_parole(chi) & _parole(cosa)):
        cosa = f"{cosa} ({chi})"
    try:
        return aggiungi(cosa, letta["giorno"], letta["importo"], fonte="email", chi=chi)
    except ValueError:
        return None
