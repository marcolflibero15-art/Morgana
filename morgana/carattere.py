"""Il carattere di Morgana come lo vuole l'utente: come parla (amica, ironica, professionale, carica, calma), quanto sono
lunghe le risposte, e due righe scritte da lui («chiamami capo», «esempi sempre pratici»).

Sono preferenze su COME parla: le regole di sicurezza, i permessi e chi l'ha creata non cambiano. Si scelgono in
⚙️ Impostazioni → Carattere o a voce («sii più ironica», «risposte più brevi»), solo dall'utente. Valgono sul PC, sopra
i giochi e sul telefono.
"""
import json
import logging
import re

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


def attuale() -> dict:
    try:
        d = json.loads(memoria.leggi("carattere") or "{}")
    except ValueError:
        d = {}
    d = d if isinstance(d, dict) else {}
    return {"modo": d.get("modo") if d.get("modo") in MODI else "",
            "lunghezza": d.get("lunghezza") if d.get("lunghezza") in LUNGHEZZE else "",
            "regole": str(d.get("regole") or "")[:MASSIMO_REGOLE]}


def imposta(**cambi) -> dict:
    d = attuale()
    if cambi.get("modo") in MODI:
        d["modo"] = cambi["modo"]
    if cambi.get("lunghezza") in LUNGHEZZE:
        d["lunghezza"] = cambi["lunghezza"]
    if isinstance(cambi.get("regole"), str):
        d["regole"] = re.sub(r"\s+", " ", cambi["regole"]).strip()[:MASSIMO_REGOLE]
    memoria.imposta("carattere", json.dumps(d, ensure_ascii=False))
    return d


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
            "lunghezze": {k: n for k, (n, _) in LUNGHEZZE.items()}, "stili": {k: n for k, (n, _) in STILI.items()}}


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


def capisci(frase: str) -> dict | None:
    """«sii più ironica» → {"modo": "ironica"}; «risposte più brevi» → {"lunghezza": "brevi"}."""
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
    if "modo" in cambio:
        return {"amica": "Volentieri! Da adesso ti parlo come a un amico.",
                "ironica": "Più ironica? Pensavo che non me l'avresti mai chiesto.",
                "professionale": "D'accordo. Da adesso sarò precisa ed essenziale.",
                "carica": "Sì! Adesso si fa sul serio: andiamo!",
                "calma": "Va bene. Da adesso, con calma."}.get(cambio["modo"], "Fatto.")
    return {"brevi": "Fatto: sarò breve.", "dettagliate": "Va bene: da adesso ti spiego anche il perché delle cose.",
            "": "Fatto: risposte normali."}[cambio["lunghezza"]]
