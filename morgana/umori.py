"""Che faccia fa Morgana: da quello che le si dice (e da quello che risponde) capisce se è contenta, offesa, assonnata…
e lo mostra la sua figura, nella finestra e sulla barra delle app (web/avatar_vivo.js).

Le regole stanno in web/viva/umori.json: le stesse le usa la pagina (web/umori.js), che nella finestra e sul telefono fa da
sola. Da qui passano la figura sulla barra e le cose che succedono fuori dalla chat (una partita vinta, un avviso)."""
import json
import logging
import re
import unicodedata
from functools import lru_cache

from . import config

log = logging.getLogger("morgana.umori")

al_hud = None  # lo imposta app.py: fa provare qualcosa alla figura sulla barra (nome, secondi)
al_hud_gesto = None  # lo imposta app.py: un movimento della figura sulla barra (nome)
MASSIMO_PAROLE = 16  # le frasi lunghe sono richieste vere: lì conta solo come risponde


@lru_cache(maxsize=1)
def _regole() -> dict:
    try:
        d = json.loads((config.WEB / "viva" / "umori.json").read_text(encoding="utf-8"))
        prepara = lambda righe: [(n, re.compile(rf"(?:^| )(?:{e})(?= |$)"), s) for n, e, s in righe]  # noqa: E731
        return {"tu": prepara(d["tu"]), "lei": prepara(d["lei"]), "domanda": d["domanda"]}
    except (OSError, ValueError, KeyError, re.error) as e:
        log.warning("Regole degli umori: %s", e)
        return {"tu": [], "lei": [], "domanda": None}


def piano(testo: str) -> str:
    t = unicodedata.normalize("NFKD", testo or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def capisci(tu: str, lei: str = "") -> tuple[str, float] | None:
    """(sentimento, secondi) oppure None se non c'è niente da mostrare."""
    r = _regole()
    detto = piano(tu)
    if detto and len(detto.split()) <= MASSIMO_PAROLE:
        for nome, espressione, secondi in r["tu"]:
            if espressione.search(detto):
                return nome, secondi
    risposta = piano((lei or "")[:170])
    for nome, espressione, secondi in r["lei"]:
        if espressione.search(risposta):
            return nome, secondi
    if r["domanda"] and (lei or "").rstrip().endswith("?"):
        return tuple(r["domanda"])
    return None


def reagisci(tu: str, lei: str | None, canale: str = "pc"):
    """Dopo una risposta data al PC: la figura sulla barra fa la faccia giusta (nella finestra ci pensa la pagina)."""
    if canale != "pc" or al_hud is None:
        return
    try:
        u = capisci(tu, lei or "")
        if u:
            al_hud(*u)
    except Exception as e:  # noqa: BLE001 - una faccia non deve mai fermare una risposta
        log.debug("Umore: %s", e)


async def mostra(nome: str, secondi: float = 6):
    """Una cosa successa fuori dalla chat («hai vinto!»): la faccia la fanno la finestra e la figura sulla barra."""
    from . import avvisi

    if al_hud is not None:
        al_hud(nome, secondi)
    await avvisi.invia_al_pc({"tipo": "sentimento", "nome": nome, "secondi": secondi})
