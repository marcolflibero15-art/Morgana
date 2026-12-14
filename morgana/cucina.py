"""Modalità cucina, a mani libere: idee da quello che c'è in casa, poi la ricetta un passo alla volta a voce
(«prossimo passo», «ripeti», «indietro», «ingredienti», «basta cucinare»). Quando un passo ha un tempo (la pasta
10 minuti, il forno 25) il timer parte da solo e Morgana avvisa quando suona."""
import json
import logging
import re
import time

from . import llm, memoria

log = logging.getLogger("morgana.cucina")
_r: dict = {}  # la ricetta in corso: {"titolo", "porzioni", "ingredienti", "passi": [{"testo", "minuti"}], "i", "ts"}


def attiva() -> bool:
    return bool(_r) and time.time() - _r.get("ts", 0) < 3 * 3600


def _json(testo: str):
    trovato = re.search(r"[\[{].*[\]}]", testo or "", re.S)
    try:
        return json.loads(trovato.group(0)) if trovato else None
    except json.JSONDecodeError:
        return None


async def proponi(ingredienti: str, richiesta: str = "") -> str:
    """Tre idee con quello che c'è (detto a voce, l'utente ne sceglie una)."""
    msg, _ = await llm.chat([
        {"role": "system", "content": (
            "Sei Morgana e aiuti in cucina. Proponi 3 piatti semplici e buoni da fare con gli ingredienti indicati "
            "(puoi aggiungere solo cose da dispensa: sale, olio, pepe, aglio, farina, latte, burro...). Per ognuno: "
            "nome, tempo totale e una frase su com'è. Da dire a voce: niente elenchi, grassetti, simboli o emoji; "
            "chiudi chiedendo quale preferisce.")},
        {"role": "user", "content": f"Ingredienti: {ingredienti}\n{richiesta}"}], max_token=500, temperatura=0.7)
    return re.sub(r"<think>.*?</think>|\*+", "", msg.content or "", flags=re.S).strip()


async def inizia(piatto: str, porzioni: int | None = None, ingredienti: str = "") -> str:
    """Prepara la ricetta e la mette pronta: dice gli ingredienti, i passi vanno con «primo passo»."""
    msg, _ = await llm.chat([
        {"role": "system", "content": (
            "Scrivi una ricetta italiana affidabile per cucinare a voce, passo dopo passo. Rispondi SOLO con JSON: "
            "{\"titolo\": \"...\", \"porzioni\": 2, \"ingredienti\": [\"200 g di spaghetti\", ...], \"passi\": "
            "[{\"testo\": \"un'azione per passo, chiara e breve, con quantità e fuoco\", \"minuti\": 10}]}. "
            "\"minuti\" solo se il conto alla rovescia parte appena si comincia quel passo (cottura, riposo, forno già "
            "caldo), altrimenti 0: separa le attese, ad esempio «porta l'acqua a bollore» è un passo (0) e «butta la "
            "pasta e cuocila 9 minuti» il passo dopo (9). Da 4 a 12 passi.")},
        {"role": "user", "content": f"Piatto: {piatto}\nPorzioni: {porzioni or 2}\n"
                                    + (f"Ingredienti che ho: {ingredienti}" if ingredienti else "")}],
        max_token=1500, temperatura=0.4, preferisci="groq,groq3,gemini", attesa=40)
    ricetta = _json(msg.content)
    if not isinstance(ricetta, dict) or not ricetta.get("passi"):
        return "Non sono riuscita a preparare la ricetta: riprova tra un attimo."
    passi = [{"testo": str(p.get("testo", "")).strip(), "minuti": float(p.get("minuti") or 0)}
             for p in ricetta["passi"] if isinstance(p, dict) and p.get("testo")]
    _r.clear()
    _r.update(titolo=ricetta.get("titolo") or piatto, porzioni=ricetta.get("porzioni") or porzioni or 2,
              ingredienti=[str(x) for x in ricetta.get("ingredienti", [])], passi=passi, i=-1, ts=time.time(),
              timer=set())
    return (f"{_r['titolo']} per {_r['porzioni']}. Ti servono: {', '.join(_r['ingredienti'])}. "
            f"Sono {len(passi)} passi: quando sei pronto dimmi «primo passo».")


def _durata(minuti: float) -> str:
    if minuti >= 60 and minuti % 60 == 0:
        return "un'ora" if minuti == 60 else f"{int(minuti // 60)} ore"
    return "un minuto" if minuti == 1 else f"{minuti:g} minuti".replace(".", ",")


def _di(i: int) -> str:
    """Il passo i a voce; se ha un tempo, il timer parte da solo."""
    _r["i"], _r["ts"] = i, time.time()
    p = _r["passi"][i]
    ultimo = i == len(_r["passi"]) - 1
    testo = p["testo"].rstrip()
    frase = f"Passo {i + 1} di {len(_r['passi'])}: {testo}{'' if testo[-1:] in '.!?' else '.'}"
    if p["minuti"] >= 1 and i not in _r["timer"]:  # tornando indietro il timer non si rimette
        _r["timer"].add(i)
        parole = _durata(p["minuti"])
        # il nome del timer: la parte del passo con il tempo («butta gli spaghetti e cuocili al dente»)
        parti = [c for c in re.split(r"[.,;:(]", testo) if c.strip()]
        breve = next((c for c in parti if re.search(r"\d\s*minut", c)), parti[0] if parti else testo)
        breve = re.sub(r"\s*(per\s+)?(circa\s+)?\d+([,.]\d+)?(\s*[-‑–]\s*\d+)?\s*minut\w*", "", breve).strip().lower()
        if len(breve) > 45:
            breve = breve[:45].rsplit(" ", 1)[0]
        memoria.aggiungi_impegno(f"il timer di {parole} è finito ({breve})", time.time() + p["minuti"] * 60)
        frase += f" Ho messo un timer di {parole}."
    return frase + (" È l'ultimo passo: buon appetito!" if ultimo else "")


def comando(azione: str) -> str:
    """avanti, indietro, ripeti, ingredienti, basta (senza cervello online)."""
    if not attiva():
        return "Non stiamo cucinando niente: dimmi cosa vuoi preparare."
    _r["ts"] = time.time()
    if azione == "ingredienti":
        return f"Per {_r['titolo']} ti servono: {', '.join(_r['ingredienti'])}."
    if azione == "basta":
        titolo = _r["titolo"]
        _r.clear()
        return f"Va bene, chiudo la ricetta di {titolo}."
    if azione == "ripeti":
        if _r["i"] < 0:
            return comando("ingredienti")
        p = _r["passi"][_r["i"]]
        return f"Passo {_r['i'] + 1}: {p['testo']}"
    if azione == "indietro":
        return _di(max(0, _r["i"] - 1)) if _r["i"] > 0 else "Sei al primo passo. " + comando("ripeti")
    if _r["i"] >= len(_r["passi"]) - 1:
        return "Abbiamo finito: era l'ultimo passo. Buon appetito!"
    return _di(_r["i"] + 1)


def stato() -> dict:
    if not attiva():
        return {"attiva": False}
    return {"attiva": True, "titolo": _r["titolo"], "porzioni": _r["porzioni"], "ingredienti": _r["ingredienti"],
            "passi": _r["passi"], "i": _r["i"]}
