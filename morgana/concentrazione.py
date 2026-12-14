"""Modalità concentrazione (come il metodo del pomodoro): blocchi di lavoro e pause, annunciati a voce.
Intanto suggerimenti e avvisi non urgenti restano scritti in chat senza parlare; promemoria e timer no, quelli
parlano sempre. Le sessioni finite restano salvate (servono al riepilogo della sera)."""
import asyncio
import logging
import time

from . import memoria

log = logging.getLogger("morgana.concentrazione")
SILENZIATE = {"suggerimento", "salute", "lol"}  # durante la concentrazione: solo scritti
_s: dict | None = None


def attiva() -> bool:
    return _s is not None


def silenzia(categoria: str) -> bool:
    return attiva() and categoria in SILENZIATE


def _minuti(x: float) -> str:
    n = max(1, round(x))
    return "un minuto" if n == 1 else f"{n} minuti"


def avvia(minuti: float | None = None, lavoro: float | None = None, pausa: float | None = None, compito: str = "") -> str:
    """minuti: quanto lavorare in tutto (vuoto = blocchi finché non dice basta); lavoro e pausa: un blocco."""
    global _s
    if _s:
        ferma(salva=True)
    minuti = float(minuti) if minuti else None
    lavoro = float(lavoro) if lavoro else (minuti if minuti and minuti <= 60 else 50 if minuti else 25)
    pausa = float(pausa) if pausa else (10 if lavoro >= 45 else 5)
    adesso = time.time()
    _s = {"inizio": adesso, "compito": (compito or "").strip(), "lavoro": lavoro, "pausa": pausa, "totale": minuti,
          "fase": "lavoro", "inizio_fase": adesso, "fine_fase": adesso + lavoro * 60, "lavorati": 0.0, "blocco": 1}
    log.info("Concentrazione: %s", _s)
    piano = (f"{_minuti(lavoro)}" + (f", poi pausa di {_minuti(pausa)}" if not minuti or minuti > lavoro else "")
             + (f", per {_minuti(minuti)} in tutto" if minuti and minuti > lavoro else ""))
    return (f"Concentrazione attiva{' su ' + _s['compito'] if _s['compito'] else ''}: {piano}. Tengo in silenzio "
            "suggerimenti e avvisi non urgenti; promemoria e timer restano. Buon lavoro.")


def _lavorati(adesso: float | None = None) -> float:
    """Secondi di lavoro fatti finora (compreso il blocco in corso)."""
    if not _s:
        return 0.0
    extra = (min(adesso or time.time(), _s["fine_fase"]) - _s["inizio_fase"]) if _s["fase"] == "lavoro" else 0
    return _s["lavorati"] + max(0.0, extra)


def ferma(salva: bool = True) -> str:
    global _s
    if not _s:
        return "La concentrazione non era attiva."
    fatti = _lavorati() / 60
    if salva and fatti >= 1:
        memoria.salva_concentrazione(_s["inizio"], time.time(), fatti, _s["compito"])
    _s = None
    return f"Concentrazione finita: {_minuti(fatti)} di lavoro. Bravo." if fatti >= 1 else "Concentrazione annullata."


def aggiungi_minuti(minuti: float = 5) -> str:
    if not _s:
        return "La concentrazione non è attiva."
    _s["fine_fase"] += minuti * 60
    return f"Aggiunti {_minuti(minuti)} {'di lavoro' if _s['fase'] == 'lavoro' else 'di pausa'}."


def salta() -> str:
    """Finisce subito la fase in corso (la pausa o il blocco di lavoro): ci pensa il ciclo a passare alla prossima."""
    if not _s:
        return "La concentrazione non è attiva."
    _s["fine_fase"] = time.time()
    return "Va bene, passo alla prossima fase."


def stato() -> dict:
    if not _s:
        return {"attiva": False, "oggi_minuti": round(minuti_oggi())}
    return {"attiva": True, "fase": _s["fase"], "fine_fase": _s["fine_fase"], "inizio_fase": _s["inizio_fase"],
            "restante": max(0, round(_s["fine_fase"] - time.time())), "lavorati": round(_lavorati() / 60, 1),
            "totale": _s["totale"], "lavoro": _s["lavoro"], "pausa": _s["pausa"], "compito": _s["compito"],
            "blocco": _s["blocco"], "oggi_minuti": round(minuti_oggi())}


def stato_testo() -> str:
    if not _s:
        oggi = minuti_oggi()
        return f"La concentrazione non è attiva. Oggi hai fatto {_minuti(oggi)} di concentrazione." if oggi >= 1 else \
            "La concentrazione non è attiva."
    restano = max(0, _s["fine_fase"] - time.time()) / 60
    if _s["fase"] == "lavoro":
        frase = f"Mancano {_minuti(restano)} alla {'fine' if _s['totale'] and _lavorati() / 60 + restano >= _s['totale'] - 0.5 else 'pausa'}"
    else:
        frase = f"Sei in pausa: si riparte tra {_minuti(restano)}"
    fatti = _lavorati() / 60
    return frase + (f". Finora {_minuti(fatti)} di lavoro." if fatti >= 1 else ".")


def minuti_oggi() -> float:
    from datetime import datetime

    mezzanotte = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    fatte = sum(s["minuti"] for s in memoria.concentrazione_tra(mezzanotte, time.time() + 1))
    return fatte + (_lavorati() / 60 if _s else 0)


async def ciclo(notifica):
    """Passa da lavoro a pausa e viceversa, e lo dice a voce."""
    while True:
        await asyncio.sleep(1)
        s = _s
        if not s or time.time() < s["fine_fase"]:
            continue
        adesso = time.time()
        if s["fase"] == "lavoro":
            s["lavorati"] += s["fine_fase"] - s["inizio_fase"]
            fatti = s["lavorati"] / 60
            if s["totale"] and fatti >= s["totale"] - 0.5:
                compito = s["compito"]
                ferma(salva=True)
                await notifica(f"Fatto! {_minuti(fatti)} di concentrazione{' su ' + compito if compito else ''}. "
                               "Ottimo lavoro: adesso riposati un po'.", "concentrazione")
                continue
            pausa = max(s["pausa"], 15) if s["blocco"] % 4 == 0 else s["pausa"]  # ogni 4 blocchi una pausa lunga
            s.update(fase="pausa", inizio_fase=adesso, fine_fase=adesso + pausa * 60)
            await notifica(f"Pausa! {_minuti(pausa).capitalize()}: alzati, sgranchisciti e bevi un po' d'acqua.",
                           "concentrazione")
        else:
            restano = s["totale"] * 60 - s["lavorati"] if s["totale"] else None
            durata = min(s["lavoro"] * 60, restano) if restano else s["lavoro"] * 60
            s["blocco"] += 1
            s.update(fase="lavoro", inizio_fase=adesso, fine_fase=adesso + durata)
            await notifica(f"Si riparte: {_minuti(durata / 60)} di concentrazione.", "concentrazione")
