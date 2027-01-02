"""Il cassetto delle cose messe via: funzioni imparate, pezzi della finestra e piccole funzioni dell'app che non servono più.

Mettere via non è cancellare. La cartella intera (la ricetta, il programma, le prove, i dati) passa qui, fuori dall'elenco di quello
che Morgana sa fare: non pesa, non compare, non gira. Se un giorno serve di nuovo torna com'era in un attimo, invece di essere
riscritta da capo. Per sempre la cancella solo l'utente.
"""
import json
import logging
import re
import shutil
import time
import unicodedata
from pathlib import Path

from . import config

log = logging.getLogger("morgana.ricordi")
TIPI = ("capacita", "migliorie")
# parole che dicono poco: «un programma per i conti» non è la «Calcolatrice conti» solo perché c'è «conti»
_COMUNI = {"funzio", "nuova", "nuovo", "aiuto", "progra", "strume", "vorrei", "voglio", "impara", "fammi", "quando", "della", "delle", "degli",
           "dello", "questa", "questo", "quella", "quello", "sulla", "sulle", "nella", "finest", "telefo", "morgan"}


def _cassetto(tipo: str) -> Path:
    return config.DATI / "ricordi" / tipo


def _leggi(file: Path) -> dict | None:
    try:
        d = json.loads(file.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and d.get("nome") else None
    except (OSError, ValueError):
        return None


def _scrivi(cartella: Path, scheda: dict):
    nuovo = cartella / "scheda.json.nuovo"
    nuovo.write_text(json.dumps(scheda, ensure_ascii=False, indent=1), encoding="utf-8", newline="")
    nuovo.replace(cartella / "scheda.json")


def _posto(dove: Path, uno: str) -> str:
    """Un nome di cartella libero, uguale o quasi a quello di prima."""
    nome, n = uno, 2
    while (dove / nome).exists():
        nome, n = f"{uno[:44]}_{n}", n + 1
    return nome


def _sposta(da: Path, a: Path):
    a.parent.mkdir(parents=True, exist_ok=True)
    try:
        da.rename(a)
    except OSError:  # un file aperto, o un altro disco: si copia tutto e solo dopo si toglie l'originale
        shutil.copytree(da, a, dirs_exist_ok=True)
        shutil.rmtree(da, ignore_errors=True)


def scheda(tipo: str, uno: str) -> dict | None:
    if tipo not in TIPI or not re.fullmatch(r"[a-z0-9_]{1,48}", uno or ""):
        return None
    return _leggi(_cassetto(tipo) / uno / "scheda.json")


def elenco(tipo: str) -> list[dict]:
    """Quelle messe via, dall'ultima. Ognuna ha in «via» quando, perché e chi l'ha deciso."""
    base = _cassetto(tipo)
    schede = [s for f in (base.glob("*/scheda.json") if base.is_dir() else ()) if (s := _leggi(f))]
    return sorted(schede, key=lambda s: (s.get("via") or {}).get("quando", 0), reverse=True)


def metti_via(tipo: str, cartella: Path, perche: str = "", chi: str = "lui") -> dict | None:
    """Sposta una cartella nel cassetto. chi: «lui» se l'ha deciso l'utente, «lei» se è stata un'idea di Morgana."""
    s = _leggi(cartella / "scheda.json")
    if not s:
        return None
    uno = _posto(_cassetto(tipo), cartella.name)
    s.update(id=uno, via={"quando": time.time(), "perche": " ".join(perche.split())[:200], "chi": chi})
    _scrivi(cartella, s)
    _sposta(cartella, _cassetto(tipo) / uno)
    log.info("Messa via «%s» (%s): %s", s["nome"], tipo, perche or "non serve")
    return s


def riporta(tipo: str, uno: str, dove: Path) -> dict | None:
    """La rimette al suo posto, con tutto quello che aveva. «dove» è la cartella delle cose in uso."""
    s = scheda(tipo, uno)
    if not s:
        return None
    nuovo = _posto(dove, uno)
    s.pop("via", None)
    s.update(id=nuovo, ripresa=time.time())
    origine = _cassetto(tipo) / uno
    _scrivi(origine, s)
    _sposta(origine, dove / nuovo)
    log.info("Ripresa «%s» (%s)", s["nome"], tipo)
    return s


def dimentica(tipo: str, uno: str) -> bool:
    """Per sempre: lo può chiedere solo l'utente."""
    if not scheda(tipo, uno):
        return False
    shutil.rmtree(_cassetto(tipo) / uno, ignore_errors=True)
    return not (_cassetto(tipo) / uno).exists()


# --- Riconoscerle -------------------------------------------------------------------------------------------------------------
def semplice(testo: str) -> str:
    testo = unicodedata.normalize("NFKD", (testo or "").lower()).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r"[^\w ]+", " ", testo)).strip()


def _radici(testo: str) -> set[str]:
    return {p[:6] for p in semplice(testo).split() if len(p) > 3} - _COMUNI


def e_questa(nome: str, richiesta: str) -> bool:
    """La richiesta parla proprio di quella? Severa: nel dubbio no, e si impara da capo."""
    n, q = semplice(nome), semplice(richiesta)
    if not n or not q:
        return False
    if f" {n} " in f" {q} " and (len(n) > 5 or n == q):
        return True
    del_nome = _radici(n)
    in_comune = del_nome & _radici(q)
    return len(in_comune) >= 2 and len(in_comune) >= 0.65 * len(del_nome)


def trova(tipo: str, richiesta: str, tra: list[dict] | None = None) -> dict | None:
    return next((s for s in (elenco(tipo) if tra is None else tra) if e_questa(s["nome"], richiesta)), None)
