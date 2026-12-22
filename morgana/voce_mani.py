"""La voce mentre le mani sono occupate.

Con «Modella con le mani» (o l'ologramma comandato con i gesti) aperto, tutte e due le mani lavorano davanti alla
telecamera: qui si riconoscono le frasi brevi che lo comandano («più grande», «gira a destra», «annulla»), senza dover
dire «Morgana» prima. Valgono solo mentre quel riquadro è aperto e solo se la frase intera è un comando: tutto il resto
segue la strada di sempre. Si capisce sul PC, dal primo ascolto: niente esce dal computer.

Le frasi stanno in web/voce_mani.json, lo stesso elenco che usano le pagine (web/voce_mani.js).
"""
import difflib
import functools
import json
import re
import time

from . import config

ELENCO = config.WEB / "voce_mani.json"
DURATA = 50          # secondi: la pagina dice «ci sono» ogni 20; se sparisce senza dirlo, si torna all'ascolto normale
PAROLE_MASSIME = 8
SOMIGLIANZA = 0.83   # quanto deve somigliare una parola capita male («gonfya») a quella vera

_stato = {"dove": "", "fino": 0.0}


def attiva(dove: str) -> None:
    """La pagina con le mani è aperta (dove: «a» = argilla, «o» = ologramma). Si ripete finché resta aperta."""
    _stato.update(dove="o" if dove == "o" else "a", fino=time.time() + DURATA)


def spegni() -> None:
    _stato.update(dove="", fino=0.0)


def dove() -> str:
    """«a», «o», o niente se le mani non stanno comandando nulla."""
    return _stato["dove"] if time.time() < _stato["fino"] else ""


@functools.lru_cache(maxsize=1)
def _regole() -> dict:
    r = json.loads(ELENCO.read_text(encoding="utf-8"))
    return {
        "attese": r["attese"],
        "prima": re.compile(r["prima"]), "dopo": re.compile(f"(?:{r['dopo']})$"),
        "quanto": [(re.compile(r["poco"]), "", 0.5), (re.compile(f"(?:{r['poco_dopo']})$"), "", 0.5),
                   (re.compile(r["poco_dentro"]), " ", 0.5), (re.compile(r["molto"]), "", 2),
                   (re.compile(f"(?:{r['molto_dopo']})$"), "", 2), (re.compile(r["molto_dentro"]), " ", 2)],
        "comandi": [(c["id"], c["dove"], re.compile(c["re"]), c["esempi"]) for c in r["comandi"]],
    }


def normale(testo: str) -> str:
    testo = re.sub(r"['’`]", " ", (testo or "").lower())
    parole = re.sub(r"[^\w\s]|_", " ", testo).split()
    cambi = {"piu": "più", "pò": "po", "giu": "giù"}
    return " ".join(cambi.get(p, p) for p in parole if p not in ("morgana", "morgan"))


def capisci(testo: str, dove: str = "a") -> dict | None:
    """{"id", "quanto"} se la frase intera è un comando, se no None. quanto: 0.5 = «un po'», 2 = «molto»."""
    r = _regole()
    t = normale(testo)
    if not t or len(t.split()) > PAROLE_MASSIME:
        return None

    def cerca(x: str) -> str:
        return next((c for c, d, e, _ in r["comandi"] if dove in d and e.fullmatch(x)), "")

    def nudo(x: str) -> str:
        m = r["prima"].match(x)
        return r["dopo"].sub("", x[m.end():] if m else x)

    for x in (t, nudo(t)):
        if trovato := cerca(x):
            return {"id": trovato, "quanto": 1}
        for espressione, al_posto, quanto in r["quanto"]:
            m = espressione.match(x) if not espressione.pattern.endswith("$") and not al_posto else espressione.search(x)
            if m and (trovato := cerca(nudo(x[:m.start()] + al_posto + x[m.end():]))):
                return {"id": trovato, "quanto": quanto}
        ancora = re.sub(r"^(?:ancora|di nuovo) | (?:ancora|di nuovo)$", "", x)  # «ancora più grande», «gira ancora»
        if ancora != x and (trovato := cerca(nudo(ancora))):
            return {"id": trovato, "quanto": 1}
    return None


def capisci_male(testo: str, dove: str = "a") -> dict | None:
    """Per le parole che il primo ascolto scrive un po' storte («gonfya», «più grandi»): il comando che somiglia di
    più, se ce n'è uno solo e somiglia davvero. Se somiglia solo un po' torna {"forse": la frase}: non si fa niente,
    ma sullo schermo si può dire «forse volevi…». Solo frasi cortissime, e mai «chiudi»."""
    t = normale(testo)
    if not 5 <= len(t) <= 26 or len(t.split()) > 4:
        return None
    voti = []
    for comando, d, _, esempi in _regole()["comandi"]:
        if dove in d and comando != "chiudi":
            voti.append(max((difflib.SequenceMatcher(None, t, normale(e)).ratio(), e, comando) for e in esempi))
    voti.sort(reverse=True)
    if not voti or voti[0][0] < 0.7:
        return None
    if voti[0][0] >= SOMIGLIANZA and (len(voti) < 2 or voti[0][0] - voti[1][0] >= 0.05):
        return {"id": voti[0][2], "quanto": 1}
    return {"forse": voti[0][1]}


def suggerimento(dove: str = "a") -> str:
    """Le parole più usate, per aiutare il primo ascolto a scriverle giuste."""
    return _regole()["attese"]["o" if dove == "o" else "a"]
