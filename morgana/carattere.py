"""Il carattere di Morgana come lo vuole l'utente: come parla (amica, ironica, professionale, carica, calma), quanto sono
lunghe le risposte, e due righe scritte da lui («chiamami capo», «esempi sempre pratici»).

Sono preferenze su COME parla: le regole di sicurezza, i permessi e chi l'ha creata non cambiano. Si scelgono in
⚙️ Impostazioni → Carattere o a voce («sii più ironica», «risposte più brevi»), solo dall'utente. Valgono sul PC, sopra
i giochi e sul telefono.
"""
import json
import logging
import random
import re
import time

from . import memoria

log = logging.getLogger("morgana.carattere")

MODI = {
    "": ("🩵 La mia", "calma, sicura, con un filo di ironia", ""),
    "amica": ("🤗 Amica", "come un'amica che ti conosce da sempre",
              "parla come un'amica stretta: calda, diretta, un po' complice, entusiasta delle sue cose; niente formalità"),
    "ironica": ("😏 Ironica", "battute secche, ti prende un po' in giro",
                "sii ironica e brillante: battute secche e affettuose, lo prendi un po' in giro (mai cattiva, mai su cose che lo "
                "fanno stare male); prima la risposta giusta, poi la battuta"),
    "professionale": ("💼 Professionale", "precisa, ordinata, niente scherzi",
                      "sii professionale: precisa, ordinata, tono cortese, niente battute né confidenze"),
    "carica": ("🔥 Carica", "ti incoraggia come una tifosa",
               "sii energica e incoraggiante, come chi tifa per lui: esulta dei risultati, sprona quando si blocca; frasi vive"),
    "calma": ("🌙 Calma", "lenta, rassicurante, per la sera",
              "sii calma e rassicurante: frasi tranquille, niente urgenza, un passo alla volta"),
}
LUNGHEZZE = {
    "": ("Normali", ""),
    "brevi": ("Brevi", "risposte BREVI: una frase, al massimo due; i dettagli solo se li chiede"),
    "dettagliate": ("Dettagliate", "risposte più COMPLETE: spiega anche il perché e aggiungi un esempio utile, senza divagare"),
}
# aspetto e carattere insieme, con un tocco: il tema è uno dei suoi (aspetto.TEMI)
STILI = {
    "gioco": ("🎮 Compagna di gioco", {"tema": "neon", "modo": "carica", "lunghezza": "brevi"}),
    "lavoro": ("💼 Studio e lavoro", {"tema": "oceano", "modo": "professionale", "lunghezza": "dettagliate"}),
    "sera": ("🌙 Sera tranquilla", {"tema": "notte", "modo": "calma", "lunghezza": ""}),
    "amici": ("😏 Tra amici", {"tema": "tramonto", "modo": "ironica", "lunghezza": ""}),
    "sua": ("🩵 Come sono di solito", {"tema": "ametista", "modo": "", "lunghezza": ""}),
}
MASSIMO_REGOLE = 300
# come reagisce a quello che succede in partita: cosa, poi come (le frasi sono corte e sempre quelle, così sono già pronte con la
# sua voce anche quando la scheda video è tutta del gioco: vedi frasi_pronte.py)
REAZIONI = {
    "muoio": ("Quando muoio", {
        "prendi_in_giro": ("😏 Prendimi in giro", "birichina", [
            "Che eleganza. Il terreno ringrazia.", "Ottimo tempismo. Per loro.", "Dimmi che l'hai fatto apposta.",
            "Schermo grigio, che bel panorama.", "Mossa coraggiosa. Furba, un po' meno.", "Ho visto minion resistere di più.",
            "Questa mossa ha un nome: regalo.", "Approfittane per bere un po' d'acqua.", "La prossima volta prova a restare in piedi."]),
        "incoraggia": ("💪 Incoraggiami", "affetto", [
            "Succede. La prossima la giochi meglio.", "Respira. La partita è ancora lunga.", "Aspetta la squadra e riprovaci.",
            "Niente fretta: guarda la mappa mentre torni.", "Una morte non fa una partita."])}),
    "uccido": ("Quando faccio un'uccisione", {
        "esulta": ("🎉 Esulta", "entusiasta", ["Preso!", "Bel colpo!", "E questo è andato!", "Così si fa!"])}),
    "vinco": ("Quando vinco", {
        "esulta": ("🎉 Esulta", "festosa", ["Lo sapevo! Grandissima partita.", "Vittoria meritata, me la godo anch'io.", "Che partita! Un'altra?"])}),
    "perdo": ("Quando perdo", {
        "consola": ("🤗 Consolami", "affetto", ["Capita. Due minuti di pausa e si riparte.", "Non è andata, ma ci hai provato fino in fondo.",
                                              "Una storta. La prossima gira."]),
        "prendi_in_giro": ("😏 Prendimi in giro", "birichina", ["Sconfitta con stile, almeno quello.", "La colpa era del mouse, vero?",
                                                          "Facciamo finta che non l'ho vista."])}),
}
OGNI = {"muoio": 75, "uccido": 150}   # secondi tra una battuta e l'altra: una compagna, non una telecronaca
_ultime: dict[str, tuple[float, str]] = {}


def attuale() -> dict:
    try:
        d = json.loads(memoria.leggi("carattere") or "{}")
    except ValueError:
        d = {}
    d = d if isinstance(d, dict) else {}
    return {"modo": d.get("modo") if d.get("modo") in MODI else "",
            "lunghezza": d.get("lunghezza") if d.get("lunghezza") in LUNGHEZZE else "",
            "regole": str(d.get("regole") or "")[:MASSIMO_REGOLE],
            "reazioni": {k: v for k, v in (d.get("reazioni") if isinstance(d.get("reazioni"), dict) else {}).items()
                         if k in REAZIONI and v in REAZIONI[k][1]}}


def imposta(**cambi) -> dict:
    d = attuale()
    if cambi.get("modo") in MODI:
        d["modo"] = cambi["modo"]
    if cambi.get("lunghezza") in LUNGHEZZE:
        d["lunghezza"] = cambi["lunghezza"]
    if isinstance(cambi.get("regole"), str):
        d["regole"] = re.sub(r"\s+", " ", cambi["regole"]).strip()[:MASSIMO_REGOLE]
    if isinstance(cambi.get("reazioni"), dict):
        d["reazioni"] = {k: v for k, v in {**d["reazioni"], **cambi["reazioni"]}.items() if k in REAZIONI and v in REAZIONI[k][1]}
        from . import frasi_pronte

        frasi_pronte.rifai()  # le frasi nuove si preparano con la sua voce appena il computer è libero
    memoria.imposta("carattere", json.dumps(d, ensure_ascii=False))
    return d


def frasi_reazioni() -> list[str]:
    """Le frasi delle reazioni scelte: vanno preparate prima, con la sua voce."""
    return [f for k, come in attuale()["reazioni"].items() for f in REAZIONI[k][1][come][2]]


def reazione(cosa: str) -> tuple[str, str] | None:
    """(frase, faccia) per quello che è appena successo, o None se non l'ha chiesto o se ha appena parlato. Mai due volte la stessa."""
    come = attuale()["reazioni"].get(cosa)
    if not come:
        return None
    quando, detta = _ultime.get(cosa, (0.0, ""))
    if time.time() - quando < OGNI.get(cosa, 0):
        return None
    _, faccia, frasi = REAZIONI[cosa][1][come]
    frase = random.choice([f for f in frasi if f != detta])
    _ultime[cosa] = (time.time(), frase)
    return frase, faccia


def per_cervello(breve: bool = False) -> str:
    """La riga per il cervello («» se non ha scelto niente)."""
    d = attuale()
    pezzi = [MODI[d["modo"]][2], "" if breve else LUNGHEZZE[d["lunghezza"]][1]]
    if d["regole"]:
        pezzi.append(f"in più ti ha chiesto (solo sul modo di parlare): «{d['regole']}»")
    pezzi = [p for p in pezzi if p]
    return "- CARATTERE SCELTO DA LUI: " + "; ".join(pezzi) + "." if pezzi else ""


def tutto() -> dict:
    """Per il pannello delle impostazioni."""
    return {"scelto": attuale(), "modi": {k: {"nome": n, "descrizione": d} for k, (n, d, _) in MODI.items()},
            "lunghezze": {k: n for k, (n, _) in LUNGHEZZE.items()}, "stili": {k: n for k, (n, _) in STILI.items()},
            "eventi": {k: {"nome": n, "scelte": {c: v[0] for c, v in come.items()}} for k, (n, come) in REAZIONI.items()}}


# --- a voce -------------------------------------------------------------------------------------------------------------
_VERBI = r"(sii|diventa|fai|parla(mi)?|rispondi(mi)?|comportati)( in modo| in maniera| da| come| come un| come una| con me)?( un po)?( piu| più)?( un| una| l)?"
_CARATTERI = {
    "amica": r"amic(a|hevole|hevolmente)|affettuos[ao]|confidenziale",
    "ironica": r"ironic[ao]|sarcastic[ao]|spiritos[ao]|simpatic[ao]|divertente",
    "professionale": r"professional[ei]|professionalmente|seri[ao]|formale",
    "carica": r"caric[ao]|energic[ao]|entusiasta|motivante|tifosa",
    "calma": r"calm[ao]|tranquill[ao]|rilassat[ao]|rilassante",
}
COMANDI = [(modo, re.compile(rf"{_VERBI} ({parole})( con me)?( da adesso| da ora( in poi)?| sempre| d ora in poi)?"))
           for modo, parole in _CARATTERI.items()]
NORMALE = re.compile(r"(torna (al|con il|col)|rimetti|riprendi|voglio) (il )?(tuo )?carattere (normale|di prima|di sempre)|"
                     r"torna (come|quella) (eri|di) (prima|sempre) (di|nel) carattere")
QUANTO = [
    ("brevi", re.compile(r"(voglio |fai |dammi |fammi )?(le )?rispost[ea] (piu |più )?(brev[ei]|cort[ae]|sintetic(a|he))( da ora in poi| sempre)?|"
                         r"(rispondi|parla)(mi)? (piu |più )?(brevemente|in breve|sinteticamente)( da ora in poi| sempre)?|sii (piu |più )(breve|sintetica|concisa)")),
    ("dettagliate", re.compile(r"(voglio |fai |dammi |fammi )?(le )?rispost[ea] (piu |più )?(dettagliat[ae]|lungh?[ae]|complet[ae]|approfondit[ae])"
                               r"( da ora in poi| sempre)?|(rispondi|parla)(mi)? (piu |più )?(nel dettaglio|in dettaglio)( da ora in poi| sempre)|"
                               r"sii (piu |più )(dettagliata|precisa|completa)")),
    ("", re.compile(r"(voglio |fai |dammi )?(le )?risposte normali|rispondi (con la )?lunghezza normale")),
]


# «prendimi in giro quando muoio», «esulta quando vinco», «consolami se perdo»
_COSA = [("muoio", r"muoio|crepo|mi uccidono|mi ammazzano|mi fanno fuori|vado giu"), ("perdo", r"perdo|perdiamo"), ("vinco", r"vinco|vinciamo"),
         ("uccido", r"(uccido|ammazzo|elimino|faccio fuori)( qualcuno)?|faccio (un )?(kill|uccisione)")]
_COME = [("prendi_in_giro", r"(prendimi|prendermi|mi prendi|puoi prendermi) (un po |piu )?in giro|sfottimi|sfottermi|prendimi per il naso"), ("incoraggia", r"incoraggiami|incoraggiarmi|tirami su|dammi la carica|motivami"),
         ("consola", r"consolami|consolarmi"), ("esulta", r"esulta(re)?|festeggia(re)?|fammi (i )?complimenti")]
_QUANDO = r"( (?:quando|se|ogni volta che|tutte le volte che|appena) (?P<q>.+))"
REAGISCI = re.compile(rf"(voglio che (tu )?|puoi )?(?P<c>{'|'.join(e for _, e in _COME)}){_QUANDO}")
SMETTI = re.compile(rf"(non (?=prendermi|esultare|consolarmi|incoraggiarmi|festeggiare|sfottermi)|smett(i|ila|ere) di |basta )(?P<c>{'|'.join(e for _, e in _COME)})( piu)?{_QUANDO}?")


def _reazioni_dette(frase: str) -> dict | None:
    m = REAGISCI.fullmatch(frase)
    basta = None if m else SMETTI.fullmatch(frase)
    if not (m or basta):
        return None
    q = (m or basta)["q"] or ""
    come = next(c for c, e in _COME if re.fullmatch(e, (m or basta)["c"]))
    cose = [k for k, e in _COSA if re.search(rf"\b(?:{e})\b", q)]
    if basta:  # senza dire quando: tutte quelle così
        adesso = attuale()["reazioni"]
        return {k: "" for k in (cose or [k for k, v in adesso.items() if v == come])} or None
    if "perdo" in cose and come == "incoraggia":
        return {k: "consola" if k == "perdo" else come for k in cose}
    if "muoio" in cose and come == "consola":
        come = "incoraggia"
    return {k: come if come in REAZIONI[k][1] else "consola" for k in cose if come in REAZIONI[k][1] or k == "perdo"} or None


def capisci(frase: str) -> dict | None:
    """«sii più ironica» → {"modo": "ironica"}; «risposte più brevi» → {"lunghezza": "brevi"}; «prendimi in giro quando muoio» →
    {"reazioni": {"muoio": "prendi_in_giro"}}."""
    if reazioni := _reazioni_dette(re.sub(r"[ùú]", "u", frase)):
        return {"reazioni": reazioni}
    if NORMALE.fullmatch(frase):
        return {"modo": "", "lunghezza": "", "regole": ""}
    for modo, espressione in COMANDI:
        if espressione.fullmatch(frase):
            return {"modo": modo}
    for quanto, espressione in QUANTO:
        if espressione.fullmatch(frase):
            return {"lunghezza": quanto}
    return None


def detto(cambio: dict) -> str:
    """Cosa dice quando lo cambia: già con il carattere nuovo."""
    if cambio.get("modo") == "" and "regole" in cambio:
        return "Fatto: torno quella di sempre."
    if "reazioni" in cambio:
        scelte = {k: v for k, v in cambio["reazioni"].items() if v}
        if not scelte:
            return "Va bene, smetto."
        inizio = ("Con piacere: alla prossima morte preparati." if scelte.get("muoio") == "prendi_in_giro" else
                  "Va bene, ci penso io a tirarti su." if set(scelte.values()) & {"incoraggia", "consola"} else "Fatto: ci sarò.")
        return inizio + " Me ne accorgo da sola in League of Legends; negli altri giochi basta che me lo dici."
    if "modo" in cambio:
        return {"amica": "Volentieri! Da adesso ti parlo come a un amico.",
                "ironica": "Più ironica? Pensavo che non me l'avresti mai chiesto.",
                "professionale": "D'accordo. Da adesso sarò precisa ed essenziale.",
                "carica": "Sì! Adesso si fa sul serio: andiamo!",
                "calma": "Va bene. Da adesso, con calma."}.get(cambio["modo"], "Fatto.")
    return {"brevi": "Fatto: sarò breve.", "dettagliate": "Va bene: da adesso ti spiego anche il perché delle cose.",
            "": "Fatto: risposte normali."}[cambio["lunghezza"]]
