"""L'esperienza di chi programma: quello che Morgana si ricorda dei programmi che ha già scritto.

- Le soluzioni riuscite: quando arriva una richiesta simile parte da lì, invece che da zero.
- Gli errori già fatti e come li ha corretti: li rilegge prima di scrivere, così su questo computer non li rifà.
Sta tutto in un file sul PC, senza dati personali: del codice si tiene il codice, delle richieste solo le parole utili."""
import difflib
import json
import logging
import re
import time

from . import config

log = logging.getLogger("morgana.esperienza")
FILE = config.DATI / "esperienza.json"
SOLUZIONI, ERRORI, LUNGA = 60, 60, 7000
_COMUNI = set("""fammi fare crea creami scrivi scrivimi programma programmino script codice python usando usare vorrei voglio serve della delle dello degli dalla dalle nella
nelle sulla sulle alla alle agli come cosa quando ogni tutto tutti tutte questo questa questi queste quello quella devi deve dove anche senza sono essere file cartella utente
risultato italiano semplice completa completo""".split())


def _leggi() -> dict:
    try:
        d = json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    d = d if isinstance(d, dict) else {}
    return {"soluzioni": [s for s in d.get("soluzioni") or [] if isinstance(s, dict) and s.get("codice")],
            "errori": [e for e in d.get("errori") or [] if isinstance(e, dict) and e.get("errore")]}


def _scrivi(d: dict):
    try:
        FILE.parent.mkdir(parents=True, exist_ok=True)
        nuovo = FILE.with_suffix(".nuovo")
        nuovo.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8", newline="")
        nuovo.replace(FILE)
    except OSError as e:
        log.debug("Esperienza non salvata: %s", e)


def _radici(testo: str) -> set[str]:
    from . import capire

    return {p[:5] for p in capire.piana(testo).split() if len(p) > 3 and not p.isdigit() and p not in _COMUNI}


def simile(richiesta: str, tipo: str) -> dict | None:
    """La soluzione riuscita più vicina a questa richiesta (dello stesso tipo), se ce n'è una davvero vicina."""
    r = _radici(richiesta)
    if len(r) < 2:
        return None
    voti = [(len(r & set(s["parole"])) / max(3, min(len(r), len(s["parole"]))), s.get("ts", 0), i, s)
            for i, s in enumerate(_leggi()["soluzioni"]) if s.get("tipo") == tipo]
    meglio = max(voti, default=None)
    return meglio[3] if meglio and meglio[0] >= 0.55 else None


def tieni(richiesta: str, tipo: str, codice: str, nome: str = ""):
    """Una soluzione che ha funzionato. Se ce n'era una quasi uguale la sostituisce."""
    from . import riservato

    parole = sorted(_radici(f"{nome} {richiesta}"))[:24]
    if len(parole) < 2 or not codice.strip() or len(codice) > 60_000 or riservato.contiene_segreti(codice):
        return
    d = _leggi()
    d["soluzioni"] = [s for s in d["soluzioni"] if not (s.get("tipo") == tipo and len(set(s["parole"]) & set(parole)) / max(len(s["parole"]), len(parole)) >= 0.75)]
    d["soluzioni"] = (d["soluzioni"] + [{"parole": parole, "tipo": tipo, "nome": nome[:60], "codice": codice[:LUNGA], "intera": len(codice) <= LUNGA,
                                         "ts": round(time.time())}])[-SOLUZIONI:]
    _scrivi(d)


def _pulito(errore: str) -> str:
    """Solo l'errore, senza percorsi, numeri di riga e pezzi che cambiano ogni volta."""
    righe = [r.strip() for r in (errore or "").splitlines() if r.strip()]
    riga = next((r for r in reversed(righe) if re.match(r"\w*(Error|Exception|Warning)\b", r)), righe[0] if righe else "")
    riga = re.sub(r"[A-Za-z]:\\\S+|/[\w./-]{8,}", "…", riga)
    return " ".join(re.sub(r"\b(riga|line) \d+", "", riga).split())[:180]


def corretto(errore: str, prima: str, dopo: str, tipo: str):
    """Un errore risolto: si tiene cos'era e le righe che lo hanno aggiustato (poche: se ha riscritto tutto non insegna niente)."""
    breve = _pulito(errore)
    if len(breve) < 10:
        return
    aggiunte = [r[1:].strip() for r in difflib.unified_diff(prima.splitlines(), dopo.splitlines(), lineterm="", n=0) if r.startswith("+") and not r.startswith("+++")]
    aggiunte = [r for r in aggiunte if len(r) > 3]
    rimedio = " ⏎ ".join(aggiunte)[:220] if 1 <= len(aggiunte) <= 5 else ""
    d = _leggi()
    vecchio = next((e for e in d["errori"] if e["errore"] == breve and e.get("tipo") == tipo), None)
    if vecchio:
        vecchio.update(volte=vecchio.get("volte", 1) + 1, ts=round(time.time()), rimedio=rimedio or vecchio.get("rimedio", ""))
    else:
        d["errori"].append({"errore": breve, "tipo": tipo, "rimedio": rimedio, "volte": 1, "ts": round(time.time())})
    d["errori"] = sorted(d["errori"], key=lambda e: (e.get("volte", 1), e.get("ts", 0)), reverse=True)[:ERRORI]
    _scrivi(d)


def a_parole(richiesta: str, tipo: str, codice: bool = True) -> str:
    """Quello che serve sapere prima di scrivere: gli errori da non rifare e, se c'è, un programma simile già riuscito."""
    righe = ""
    errori = sorted((e for e in _leggi()["errori"] if e.get("tipo") == tipo), key=lambda e: (e.get("volte", 1) > 1, e.get("ts", 0)), reverse=True)[:6]
    if errori:
        righe += "\n\nERRORI GIÀ FATTI SU QUESTO COMPUTER (non rifarli)\n" + "\n".join(
            f"- {e['errore']}" + (f" → risolto con: {e['rimedio']}" if e.get("rimedio") else "") for e in errori)
    s = simile(richiesta, tipo) if codice else None
    if s:
        righe += (f"\n\nUN PROGRAMMA GIÀ RIUSCITO PER UNA RICHIESTA SIMILE («{s['nome'] or 'senza nome'}»): prendi quello che serve, ma fai esattamente quello che è stato "
                  f"chiesto adesso{'' if s.get('intera', True) else ' (è solo la prima parte)'}\n{s['codice']}")
    return righe
