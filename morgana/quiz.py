"""Interrogazione e quiz per studiare: domande su un argomento o su un file (appunti, PDF), a voce. Morgana controlla
le risposte con elasticità (conta il senso, non le parole esatte), tiene il punteggio e alla fine ripassa gli
errori. Durante il quiz si risponde senza dire «Morgana» (resta in ascolto più a lungo)."""
import json
import logging
import re
import time

from . import llm, memoria

log = logging.getLogger("morgana.quiz")
ORDINALI = ["Prima", "Seconda", "Terza", "Quarta", "Quinta", "Sesta", "Settima", "Ottava", "Nona", "Decima",
            "Undicesima", "Dodicesima", "Tredicesima", "Quattordicesima", "Quindicesima"]
_q: dict = {}


def attivo() -> bool:
    if _q and time.time() - _q.get("ts", 0) > 20 * 60:  # abbandonato: dopo 20 minuti si chiude da solo
        _q.clear()
    return bool(_q)


def _json(testo: str):
    trovato = re.search(r"[\[{].*[\]}]", testo or "", re.S)
    try:
        return json.loads(trovato.group(0)) if trovato else None
    except json.JSONDecodeError:
        return None


def _domanda_corrente(prefisso: str = "") -> str:
    i = _q["i"]
    n = ORDINALI[i] if i < len(ORDINALI) else f"Domanda {i + 1}:"
    return f"{prefisso}{n} domanda: {_q['domande'][i]['domanda']}".strip()


async def avvia(argomento: str = "", fonte: str = "", quante: int = 5, livello: str = "medio") -> str:
    """argomento: di cosa (es. «la seconda guerra mondiale»); fonte: il testo degli appunti o del file, se c'è."""
    quante = max(3, min(int(quante or 5), 15))
    materiale = f"\nMateriale da cui prendere le domande (solo da qui):\n{fonte[:12000]}" if fonte.strip() else ""
    msg, _ = await llm.chat([
        {"role": "system", "content": (
            f"Prepara un'interrogazione orale in italiano: {quante} domande di livello {livello}, chiare e brevi (da "
            "dire a voce), con risposta breve e verificabile; varia il tipo (fatti, perché, confronti), niente domande "
            "a scelta multipla. Rispondi SOLO con JSON: [{\"domanda\": \"...\", \"risposta\": \"la risposta giusta "
            "in una frase\", \"spiegazione\": \"una frase in più per capire\"}]")},
        {"role": "user", "content": f"Argomento: {argomento or 'il materiale qui sotto'}{materiale}"}],
        max_token=1800, temperatura=0.5, preferisci="groq,groq3,gemini", attesa=40)
    domande = _json(msg.content)
    domande = [d for d in (domande or []) if isinstance(d, dict) and d.get("domanda") and d.get("risposta")]
    if len(domande) < 2:
        return "Non sono riuscita a preparare le domande: riprova tra poco, magari con un argomento più preciso."
    _q.clear()
    _q.update(argomento=argomento or "i tuoi appunti", domande=domande[:quante], i=0, giuste=0.0, sbagliate=[],
              ts=time.time(), inizio=time.time())
    return (f"Iniziamo: {len(_q['domande'])} domande. Argomento: {_q['argomento']}. Rispondi a voce, senza dire Morgana; "
            "puoi dire «salta», «ripeti» o «basta». " + _domanda_corrente())


def _avanti(prefisso: str) -> str:
    _q["i"] += 1
    if _q["i"] < len(_q["domande"]):
        return _domanda_corrente(prefisso + " ")
    return prefisso + " " + fine()


def fine() -> str:
    if not _q:
        return "Non c'è nessun quiz in corso."
    fatte = _q["i"] if _q["i"] < len(_q["domande"]) else len(_q["domande"])
    giuste = _q["giuste"]
    voto = round(giuste / fatte * 10, 1) if fatte else 0
    frase = (f"Fine! {str(giuste).replace('.0', '').replace('.5', ' e mezza')} su {fatte}: "
             f"{'ottimo lavoro' if voto >= 8 else 'bene' if voto >= 6 else 'da ripassare un po’'}.")
    if _q["sbagliate"]:
        ripasso = "; ".join(f"{_q['domande'][j]['domanda']} → {_q['domande'][j]['risposta']}" for j in _q["sbagliate"][:4])
        frase += f" Da ripassare: {ripasso}."
    if fatte:
        memoria.salva_quiz(_q["argomento"], giuste, fatte)
    _q.clear()
    return frase


def comando(azione: str) -> str:
    """salta, ripeti, basta, punteggio (senza cervello online)."""
    if not attivo():
        return "Non c'è nessun quiz in corso."
    _q["ts"] = time.time()
    if azione == "ripeti":
        return _domanda_corrente()
    if azione == "punteggio":
        return f"Finora {str(_q['giuste']).replace('.0', '')} su {_q['i']}. " + _domanda_corrente()
    if azione == "basta":
        return fine()
    d = _q["domande"][_q["i"]]
    _q["sbagliate"].append(_q["i"])
    return _avanti(f"La risposta era: {d['risposta']}.")


async def rispondi(risposta: str) -> str:
    """Controlla la risposta dell'utente e passa alla domanda dopo."""
    _q["ts"] = time.time()
    d = _q["domande"][_q["i"]]
    try:
        msg, _ = await llm.chat([
            {"role": "system", "content": (
                "Sei un'insegnante gentile e giusta. Valuta la risposta orale dello studente (trascritta dalla voce, "
                "può avere errori di trascrizione): conta il senso, non le parole esatte. Rispondi SOLO con JSON: "
                "{\"esito\": \"giusta\" | \"parziale\" | \"sbagliata\", \"commento\": \"una frase breve: se giusta un "
                "complimento con un dettaglio in più, se parziale cosa manca, se sbagliata la risposta giusta\"}")},
            {"role": "user", "content": f"Domanda: {d['domanda']}\nRisposta giusta: {d['risposta']}\n"
                                        f"Spiegazione: {d.get('spiegazione', '')}\nRisposta dello studente: {risposta}"}],
            max_token=300, temperatura=0.2, preferisci="groq3,groq,groq2")
        giudizio = _json(msg.content) or {}
    except Exception as e:
        log.warning("Valutazione non riuscita: %s", e)
        giudizio = {}
    esito = giudizio.get("esito", "sbagliata")
    commento = (giudizio.get("commento") or f"La risposta giusta era: {d['risposta']}.").strip()
    if esito == "giusta":
        _q["giuste"] += 1
        inizio = "Giusto!"
    elif esito == "parziale":
        _q["giuste"] += 0.5
        _q["sbagliate"].append(_q["i"])
        inizio = "Quasi."
    else:
        _q["sbagliate"].append(_q["i"])
        inizio = "No."
    return _avanti(f"{inizio} {commento}")
