"""Giorno e ora detti a parole («domani alle 9», «venerdì alle 18», «ogni lunedì alle 20», «il 5 dicembre alle 10 e
mezza», «stasera alle 9») -> il momento preciso, e se si ripete. Calcolato qui, in modo sicuro: i cervelli piccoli sul
PC sbagliano spesso le date (un «venerdì» diventava il mercoledì già passato)."""
import re
from datetime import datetime, timedelta

GIORNI = {"lunedi": 0, "martedi": 1, "mercoledi": 2, "giovedi": 3, "venerdi": 4, "sabato": 5, "domenica": 6}
MESI = {"gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5, "giugno": 6, "luglio": 7, "agosto": 8,
        "settembre": 9, "ottobre": 10, "novembre": 11, "dicembre": 12}
NUMERI = {"una": 1, "uno": 1, "un": 1, "due": 2, "tre": 3, "quattro": 4, "cinque": 5, "sei": 6, "sette": 7, "otto": 8,
          "nove": 9, "dieci": 10, "undici": 11, "dodici": 12, "tredici": 13, "quattordici": 14, "quindici": 15,
          "sedici": 16, "diciassette": 17, "diciotto": 18, "diciannove": 19, "venti": 20, "ventuno": 21,
          "ventidue": 22, "ventitre": 23, "trenta": 30, "quaranta": 40, "quarantacinque": 45, "cinquanta": 50}
_NUM = r"(\d{1,2}|" + "|".join(sorted(NUMERI, key=len, reverse=True)) + ")"
_GIORNO = r"(lunedi|martedi|mercoledi|giovedi|venerdi|sabato|domenica)"


def _semplice(testo: str) -> str:
    t = (testo or "").lower().replace("'", " ").replace("’", " ")
    for a, b in (("ì", "i"), ("é", "e"), ("è", "e"), ("à", "a"), ("ò", "o"), ("ù", "u")):
        t = t.replace(a, b)
    t = re.sub(r"\s+", " ", t)
    return re.sub(rf"\b(\d{{1,2}}) di (?=(?:{'|'.join(MESI)})\b)", r"\1 ", t)  # «il 28 di dicembre»


def _numero(parola: str) -> int | None:
    return int(parola) if parola.isdigit() else NUMERI.get(parola)


def ripetizione(testo: str) -> str:
    """Una delle ripetizioni dei promemoria (memoria.RIPETIZIONI), o "" se non si ripete."""
    t = _semplice(testo)
    if re.search(r"\b(ogni|tutti i) giorn|\bogni (mattina|sera|notte|pomeriggio)\b|\btutte le (mattine|sere)\b", t):
        return "giorno"
    if re.search(r"dal lunedi al venerdi|giorni feriali|\bnei feriali\b|\bogni giorno feriale\b", t):
        return "feriali"
    if re.search(r"\bogni (due|2) settimane\b|\buna settimana si e una no\b", t):
        return "due_settimane"
    if re.search(rf"\b(ogni|tutti i|tutte le) {_GIORNO}|\bogni settimana\b|\b(il|di) {_GIORNO} (sempre|di solito)\b", t):
        return "settimana"
    if re.search(r"\b(ogni|tutti i) mes[ei]\b", t):
        return "mese"
    if re.search(r"\b(ogni|tutti gli) ann[oi]\b|\bcompleanno\b", t):
        return "anno"
    return ""


def _ora(t: str) -> tuple[int, int] | None:
    if re.search(r"\b(a|per|verso) mezzogiorno\b", t):
        return 12, 0
    if re.search(r"\b(a|per|verso) mezzanotte\b", t):
        return 0, 0
    m = re.search(rf"\b(?:alle|all|per le|verso le|dalle|ore)(?: ore)? {_NUM}"
                  rf"(?:(?:[:.,]| e )(\d{{1,2}}|mezza|mezzo|un quarto|tre quarti|{_NUM[1:-1]}))?\b", t) \
        or re.search(r"(?<![\d:.,/])(\d{1,2})[:.](\d{2})(?![\d:.,/%€]| ?(?:euro|gradi|km|kg|per cento))", t) \
        or re.search(rf"\bsveglia(?: per)?(?: domani| oggi)? {_NUM}(?: e (mezza|un quarto|tre quarti))?$", t.strip(" .!"))
    if not m:
        return None
    ora = _numero(m.group(1))
    if ora is None or ora > 24:
        return None
    resto, minuti = m.group(2), 0
    if resto:
        minuti = {"mezza": 30, "mezzo": 30, "un quarto": 15, "tre quarti": 45}.get(resto)
        if minuti is None:
            minuti = _numero(resto) or 0
    if minuti >= 60:
        return None
    dopo = t[m.end():m.end() + 25]
    sera = re.search(r"^\s*(di sera|della sera|stasera|di pomeriggio|del pomeriggio|di notte|pm)\b", dopo) or \
        re.search(r"\bstasera\b|\bquesta sera\b|\bdomani sera\b|\bpomeriggio\b", t)
    if sera and ora < 12 and not (re.search(r"notte", sera.group(0)) and ora < 5):
        ora += 12
    return ora % 24, minuti


def dalle_parole(testo: str, adesso: datetime | None = None) -> tuple[float | None, str]:
    """(momento in secondi, ripetizione). Il momento è None se nella frase non ci sono giorno/ora chiari."""
    adesso = adesso or datetime.now()
    t = _semplice(testo)
    ripeti = ripetizione(t)
    ora = _ora(t)
    giorno = None
    if re.search(r"\bdopodomani\b", t):
        giorno = adesso.date() + timedelta(days=2)
    elif re.search(r"\bdomani\b", t):
        giorno = adesso.date() + timedelta(days=1)
    elif re.search(r"\b(oggi|stasera|stamattina|stanotte|questa sera|questo pomeriggio|oggi pomeriggio)\b", t):
        giorno = adesso.date()
    else:
        m = re.search(rf"\b{_GIORNO}\b", t)
        data = re.search(r"\b(?:il |l )?(\d{1,2})(?: (" + "|".join(MESI) + r")|/(\d{1,2}))\b", t)
        if data:
            g = int(data.group(1))
            mese = MESI.get(data.group(2) or "") or int(data.group(3) or 0)
            try:
                giorno = adesso.replace(month=mese, day=g).date()
                if giorno < adesso.date():
                    giorno = giorno.replace(year=giorno.year + 1)
            except ValueError:
                giorno = None
        elif m:
            avanti = (GIORNI[m.group(1)] - adesso.weekday()) % 7
            giorno = adesso.date() + timedelta(days=avanti)
            if avanti == 0 and (ora is None or (ora[0], ora[1]) <= (adesso.hour, adesso.minute)):
                giorno += timedelta(days=7)  # «lunedì» detto di lunedì, a ora passata: il prossimo
    if ora is None:
        return None, ripeti
    if giorno is None:  # solo l'ora: la prima volta che arriva («alle 4» detto alle 5 del mattino = alle 16)
        candidati = [ora] + ([(ora[0] + 12, ora[1])] if ora[0] < 12 and not re.search(r"mattin|notte", t) else [])
        prossimi = []
        for h, mi in candidati:
            g = adesso.date() if (h, mi) > (adesso.hour, adesso.minute) else adesso.date() + timedelta(days=1)
            prossimi.append(datetime(g.year, g.month, g.day, h, mi))
        momento = min(prossimi)
        return momento.timestamp(), ripeti
    if 1 <= ora[0] <= 6 and not re.search(r"mattin|notte|\balba\b|svegli|presto|(?<!\d)0\d[:.]\d\d", t):
        ora = (ora[0] + 12, ora[1])  # «domani alle 3» è il pomeriggio: alle 3 di notte lo direbbe
    momento = datetime(giorno.year, giorno.month, giorno.day, ora[0], ora[1])
    if momento < adesso - timedelta(minutes=1):
        return None, ripeti  # già passato («oggi alle 9» detto alle 10): meglio chiedere
    return momento.timestamp(), ripeti
