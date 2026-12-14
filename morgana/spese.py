"""Spese a voce: «ho speso 12 euro di pizza» → segnata, con la categoria giusta. Riepilogo del mese, grafico e
avviso quando ci si avvicina al budget mensile (se l'utente ne ha fissato uno)."""
import re
import time
from datetime import datetime

from . import memoria

# la categoria si capisce dalle parole della spesa (la prima che corrisponde vince)
CATEGORIE = [
    ("cibo", r"pizz|ristorant|pranz|cena|colazion|\bbar\b|caff|cappuccin|panin|sushi|kebab|gelat|aperitiv|mcdonald|"
             r"burger|pasticc|cornett|brioche|birr|drink|cocktail|glovo|deliveroo|just ?eat|piadin|trattoria|osteria|"
             r"pub|merend|focacci|tramezzin|spritz"),
    ("spesa", r"spesa|supermercat|conad|coop|esselunga|lidl|eurospin|carrefour|penny|aldi|pam|alimentar|frutt|verdur|"
              r"macellai|panific|forno"),
    ("trasporti", r"benzin|carburant|diesel|gasolio|metano|treno|trenitalia|italo|autobus|\bbus\b|metro|taxi|uber|"
                  r"parchegg|autostrad|pedagg|biglietto del|aereo|volo|ryanair|monopattin|noleggio|meccanic|gomm|"
                  r"tagliando|bollo|assicurazione auto"),
    ("casa", r"bollett|luce|\bgas\b|acqua|affitt|internet|wi ?fi|fibra|condomin|mobil|ikea|lavanderia|elettrodomestic|"
             r"pulizi|detersiv"),
    ("telefono", r"ricarica|telefon|cellular|smartphone|iliad|tim|vodafone|windtre|ho mobile|very mobile"),
    ("svago", r"cinema|film|netflix|spotify|disney|prime video|abbonament|videogioc|gioco|giochi|steam|riot|skin|"
              r"\brp\b|valorant|league|concert|discotec|libr|fumett|manga|playstation|xbox|nintendo|uscita|serata|"
              r"biglietto per|teatro|museo|parco"),
    ("salute", r"farmaci|medicin|dottor|medic|dentist|visita|analisi|ottic|occhiali|lenti|integrator"),
    ("sport", r"palestr|pallavol|volley|calcio|tennis|piscin|sport|scarpe da|ginocchier|attrezzatur|iscrizione"),
    ("vestiti", r"vestit|scarp|magli|pantalon|giacc|felp|camici|jeans|zara|nike|adidas|h ?& ?m|abbigliament|"
                r"cappell|borsa|zaino"),
    ("regali", r"regal|compleann|anniversari|natale"),
    ("tecnologia", r"amazon|computer|\bpc\b|cuffi|mouse|tastier|monitor|scheda|cavo|caricator|elettronic|mediaworld|"
                   r"unieuro"),
]
_CATEGORIE = [(nome, re.compile(espr)) for nome, espr in CATEGORIE]
NOMI_CATEGORIE = [nome for nome, _ in CATEGORIE] + ["altro"]
NUMERI = {"un": 1, "uno": 1, "una": 1, "due": 2, "tre": 3, "quattro": 4, "cinque": 5, "sei": 6, "sette": 7, "otto": 8,
          "nove": 9, "dieci": 10, "undici": 11, "dodici": 12, "tredici": 13, "quattordici": 14, "quindici": 15,
          "sedici": 16, "diciassette": 17, "diciotto": 18, "diciannove": 19, "venti": 20, "trenta": 30, "quaranta": 40,
          "cinquanta": 50, "sessanta": 60, "settanta": 70, "ottanta": 80, "novanta": 90, "cento": 100, "mille": 1000}
# sulla frase già "pulita" (minuscole, senza punteggiatura: «12,50 €» diventa «12 50 euro» o «12 50»)
INIZIO = re.compile(r"^(ho (appena |gi[aà] )?(speso|pagato)|segna(mi)?( una spesa( di)?)?|registra( una spesa( di)?)?|"
                    r"aggiungi una spesa( di)?|spesa di|ho fatto una spesa di) ")
IMPORTO = re.compile(r"(?P<euro>\d+|" + "|".join(NUMERI) + r")( (?P<cent>\d{1,2}))? (euro|eur|€)"
                     r"( e (?P<cent2>\d{1,2}|" + "|".join(NUMERI) + r")( centesimi)?)?")
RIEMPITIVI = re.compile(r"^((di|per|in|a|al|alla|allo|ai|alle|agli|dal|dalla|dallo|da|la|il|lo|le|i|gli|l|un|una|uno|del|"
                        r"della|dello|dei|delle|degli|nel|nella|nello|oggi|ieri|stamattina|stasera|appena)\s+)+")


def categoria_di(testo: str) -> str:
    testo = (testo or "").lower()
    return next((nome for nome, espr in _CATEGORIE if espr.search(testo)), "altro")


def _numero(parola: str | None) -> int:
    if not parola:
        return 0
    return int(parola) if parola.isdigit() else NUMERI.get(parola, 0)


def leggi_frase(frase: str) -> tuple[float, str] | None:
    """«ho speso 12 50 euro di pizza» -> (12.5, "pizza"); None se non è una spesa detta così."""
    if not INIZIO.match(frase):
        return None
    m = IMPORTO.search(frase)
    if not m:
        return None
    euro = _numero(m.group("euro"))
    cent = _numero(m.group("cent") or m.group("cent2"))
    importo = euro + cent / 100
    if importo <= 0:
        return None
    descrizione = RIEMPITIVI.sub("", frase[m.end():].strip()).strip()
    if not descrizione:  # «ho speso 30 euro» e basta, oppure «ho pagato la bolletta 40 euro»
        descrizione = RIEMPITIVI.sub("", INIZIO.sub("", frase[:m.start()]).strip()).strip()
    return round(importo, 2), descrizione or "spesa"


def _mese(quando: datetime | None = None) -> tuple[float, float, str]:
    quando = quando or datetime.now()
    inizio = quando.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    fine = inizio.replace(year=inizio.year + 1, month=1) if inizio.month == 12 else inizio.replace(month=inizio.month + 1)
    return inizio.timestamp(), fine.timestamp(), inizio.strftime("%Y-%m")


def budget() -> float:
    try:
        return float(memoria.leggi("budget_mensile", "0") or 0)
    except ValueError:
        return 0.0


def euro(x: float) -> str:
    return (f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".").removesuffix(",00")) + " €"


def aggiungi(importo: float, descrizione: str, categoria: str = "", ts: float | None = None) -> str:
    categoria = categoria if categoria in NOMI_CATEGORIE else categoria_di(descrizione)
    memoria.aggiungi_spesa(importo, categoria, descrizione.strip() or "spesa", ts)
    da, a, _ = _mese(datetime.fromtimestamp(ts) if ts else None)
    totale = sum(s["importo"] for s in memoria.spese_tra(da, a))
    frase = f"Segnato: {euro(importo)} per {descrizione} ({categoria}). Questo mese sei a {euro(totale)}"
    limite = budget()
    if limite:
        prima = totale - importo
        if totale > limite >= prima:
            frase += f": hai superato il budget di {euro(limite)}"
        elif totale > limite:
            frase += f", oltre il budget di {euro(limite)}"
        elif totale >= limite * 0.8 > prima:
            frase += f": attenzione, è l'80% del budget di {euro(limite)}"
        else:
            frase += f" su {euro(limite)} di budget"
    return frase + "."


def togli_ultima() -> str:
    ultima = memoria.ultima_spesa()
    if not ultima:
        return "Non c'è nessuna spesa da togliere."
    memoria.elimina_spesa(ultima["id"])
    return f"Tolta l'ultima spesa: {euro(ultima['importo'])} per {ultima['descrizione']}."


def periodo(nome: str) -> tuple[float, float, str]:
    """oggi, ieri, settimana, mese (questo), mese_scorso, anno, oppure AAAA-MM."""
    adesso = datetime.now()
    oggi = adesso.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    if nome == "oggi":
        return oggi, oggi + 86400, "oggi"
    if nome == "ieri":
        return oggi - 86400, oggi, "ieri"
    if nome == "settimana":
        return oggi - adesso.weekday() * 86400, oggi + 86400, "questa settimana"
    if nome == "anno":
        return adesso.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0).timestamp(), time.time() + 1, \
            f"nel {adesso.year}"
    if nome == "mese_scorso":
        primo = adesso.replace(day=1)
        precedente = primo.replace(year=primo.year - 1, month=12) if primo.month == 1 else primo.replace(month=primo.month - 1)
        da, a, _ = _mese(precedente)
        return da, a, "il mese scorso"
    if re.fullmatch(r"\d{4}-\d{2}", nome or ""):
        da, a, _ = _mese(datetime.strptime(nome, "%Y-%m"))
        return da, a, f"a {nome}"
    da, a, _ = _mese()
    return da, a, "questo mese"


def riepilogo(nome_periodo: str = "mese") -> str:
    da, a, detto = periodo(nome_periodo)
    voci = memoria.spese_tra(da, a)
    if not voci:
        return f"Nessuna spesa segnata {detto}."
    totale = sum(s["importo"] for s in voci)
    per_categoria: dict[str, float] = {}
    for s in voci:
        per_categoria[s["categoria"]] = per_categoria.get(s["categoria"], 0) + s["importo"]
    ordine = sorted(per_categoria.items(), key=lambda x: -x[1])
    frase = f"Spese {detto}: {euro(totale)} in {len(voci)} voci. Per categoria: " + ", ".join(
        f"{c} {euro(v)}" for c, v in ordine) + "."
    if nome_periodo in ("mese", "") and budget():
        frase += f" Budget del mese: {euro(budget())}, ne restano {euro(max(0, budget() - totale))}."
    frase += " Ultime: " + "; ".join(f"{euro(s['importo'])} {s['descrizione']}" for s in voci[:5]) + "."
    return frase


def pannello(mese: str = "") -> dict:
    """Per il pannello 💶: il mese scelto, le categorie, i giorni e le voci."""
    da, a, chiave = _mese(datetime.strptime(mese, "%Y-%m") if re.fullmatch(r"\d{4}-\d{2}", mese or "") else None)
    voci = memoria.spese_tra(da, a)
    per_categoria: dict[str, float] = {}
    per_giorno: dict[int, float] = {}
    for s in voci:
        per_categoria[s["categoria"]] = per_categoria.get(s["categoria"], 0) + s["importo"]
        giorno = datetime.fromtimestamp(s["ts"]).day
        per_giorno[giorno] = per_giorno.get(giorno, 0) + s["importo"]
    precedente = datetime.fromtimestamp(da - 86400).strftime("%Y-%m")
    p_da, p_a, _ = _mese(datetime.strptime(precedente, "%Y-%m"))
    giorni_mese = round((a - da) / 86400)
    return {"mese": chiave, "totale": round(sum(per_categoria.values()), 2), "budget": budget(),
            "precedente": round(sum(s["importo"] for s in memoria.spese_tra(p_da, p_a)), 2),
            "categorie": sorted(({"nome": c, "totale": round(v, 2)} for c, v in per_categoria.items()),
                                key=lambda x: -x["totale"]),
            "giorni": [round(per_giorno.get(g, 0), 2) for g in range(1, giorni_mese + 1)],
            "voci": voci, "nomi_categorie": NOMI_CATEGORIE}
