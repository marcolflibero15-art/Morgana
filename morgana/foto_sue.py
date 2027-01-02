"""L'ultima foto mandata da lui: le domande dopo («riprova», «e la porta?») parlano di quella, non delle immagini fatte intanto da Morgana."""
import json
import time
from pathlib import Path

from . import memoria


def segna_foto(percorso, canale: str):
    memoria.imposta("ultima_foto_sua", json.dumps({"percorso": str(percorso), "canale": canale, "quando": time.time()}))


def foto_recente(entro: float = 86400, canale: str = "") -> Path | None:
    try:
        d = json.loads(memoria.leggi("ultima_foto_sua") or "null") or {}
    except ValueError:
        return None
    if time.time() - d.get("quando", 0) > entro or (canale and d.get("canale") != canale):
        return None
    f = Path(d.get("percorso") or "")
    return f if f.is_file() else None
