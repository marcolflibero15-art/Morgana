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
PEZZI_MASSIMI = 60   # i nomi dei pezzi del modello, per «togli il coperchio»
SOMIGLIANZA = 0.83   # quanto deve somigliare una parola capita male («gonfya») a quella vera

_stato = {"dove": "", "fino": 0.0, "pezzi": []}


def attiva(dove: str, pezzi=None) -> None:
    """La pagina con le mani è aperta (dove: «a» = argilla, «o» = ologramma). Si ripete finché resta aperta.
    pezzi: come si chiamano i pezzi del modello, così si possono chiamare per nome."""
    _stato.update(dove="o" if dove == "o" else "a", fino=time.time() + DURATA, pezzi=pezzi_puliti(pezzi))


def pezzi_puliti(pezzi) -> list[str]:
    """I nomi arrivano dalla pagina: solo testi brevi, e non troppi."""
    if not isinstance(pezzi, list):
        return []
    return [p.strip() for p in pezzi if isinstance(p, str) and 0 < len(p.strip()) <= 40][:PEZZI_MASSIMI]


def spegni() -> None:
    _stato.update(dove="", fino=0.0, pezzi=[])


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
        "questo": re.compile(r["pezzo"]["questo"]), "pezzo": re.compile(f"{r['pezzo']['articoli']}(.+?){r['pezzo']['coda']}"),
        "verbi": [(v["id"], re.compile(f"(?:{v['re']}) (.+)")) for v in r["pezzo"]["verbi"]],
        "detti": [(v["id"], d) for v in r["pezzo"]["verbi"] for d in v["detto"]],
    }


def normale(testo: str) -> str:
    testo = re.sub(r"['’`]", " ", (testo or "").lower())
    parole = re.sub(r"[^\w\s]|_", " ", testo).split()
    cambi = {"piu": "più", "pò": "po", "giu": "giù"}
    return " ".join(cambi.get(p, p) for p in parole if p not in ("morgana", "morgan"))


def _pezzo_di(detto: str, pezzi: list[str]) -> str:
    """Il pezzo del modello che si chiama così (o quasi): «Vite 3» vale anche come «vite»."""
    meglio, voto = "", 0.76
    for nome in [*pezzi, *dict.fromkeys(re.sub(r"\s+\d+(-\d+)?$", "", p) for p in pezzi)]:
        n = normale(nome)
        if not n:
            continue
        if n == detto:
            v = 1.0
        elif len(detto) < 4:
            v = 0.0
        elif detto[:-1] == n[:-1]:  # «viti» e «vite»
            v = 0.95
        elif set(detto.split()) <= set(n.split()):
            v = 0.9
        else:
            v = difflib.SequenceMatcher(None, detto, n).ratio()
        if v > voto:
            meglio, voto = nome, v
    return meglio


def capisci(testo: str, dove: str = "a", pezzi: list[str] | None = None) -> dict | None:
    """{"id", "quanto"} se la frase intera è un comando, se no None. quanto: 0.5 = «un po'», 2 = «molto».
    Con l'ologramma anche {"pezzo": nome} («togli il coperchio») e {"questo": True} («prendi questo»)."""
    comando = _senza_pezzo(testo, dove)
    if comando or dove != "o":
        return comando
    r, t = _regole(), normale(testo)
    if not t or len(t.split()) > PAROLE_MASSIME + 1:
        return None
    pezzi = _stato["pezzi"] if pezzi is None else pezzi
    m = r["prima"].match(t)
    for x in (t, r["dopo"].sub("", t[m.end():] if m else t)):
        lui = r["questo"].sub(r"\1lo", x)
        if lui != x and (comando := _senza_pezzo(lui, dove)):
            return {**comando, "questo": True}
        for comando_id, espressione in r["verbi"] if pezzi else ():
            if (m2 := espressione.fullmatch(x)) and (n := r["pezzo"].fullmatch(m2[1])) and (pezzo := _pezzo_di(n[1], pezzi)):
                return {"id": comando_id, "quanto": 1, "pezzo": pezzo}
    return None


def _senza_pezzo(testo: str, dove: str) -> dict | None:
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


def _pezzo_male(t: str, pezzi: list[str]) -> dict | None:
    """«Toglilo perchio» è «togli il coperchio»: la frase intera, senza spazi, somiglia a una sola di quelle possibili."""
    x = t.replace(" ", "")
    confronto, voti = difflib.SequenceMatcher(None, "", x, False), {}
    for nome in dict.fromkeys(re.sub(r"\s+\d+(-\d+)?$", "", p) for p in pezzi):
        n = normale(nome).replace(" ", "")
        for comando, detto in _regole()["detti"] if len(n) >= 4 else ():
            d = detto.replace(" ", "")
            for articolo in ("il", "lo", "la", "l", "i", "gli", "le") if d[:3] == x[:3] else ():
                confronto.set_seq1(d + articolo + n)
                if confronto.quick_ratio() > 0.8:
                    voti[comando, nome] = max(voti.get((comando, nome), 0), confronto.ratio())
    migliori = sorted(voti.items(), key=lambda v: -v[1])
    if not migliori or migliori[0][1] < 0.86 or (len(migliori) > 1 and migliori[0][1] - migliori[1][1] < 0.03):
        return None
    return {"id": migliori[0][0][0], "quanto": 1, "pezzo": migliori[0][0][1]}


def capisci_male(testo: str, dove: str = "a", pezzi: list[str] | None = None) -> dict | None:
    """Per le parole che il primo ascolto scrive un po' storte («gonfya», «più grandi»): il comando che somiglia di
    più, se ce n'è uno solo e somiglia davvero. Se somiglia solo un po' torna {"forse": la frase}: non si fa niente,
    ma sullo schermo si può dire «forse volevi…». Solo frasi cortissime, e mai «chiudi»."""
    t = normale(testo)
    pezzi = _stato["pezzi"] if pezzi is None else pezzi
    if dove == "o" and pezzi and 8 <= len(t) <= 60 and (trovato := _pezzo_male(t, pezzi)):
        return trovato
    if not 5 <= len(t) <= 26 or len(t.split()) > 4:
        return None
    voti = []
    for comando, d, _, esempi in _regole()["comandi"]:
        if dove in d and comando not in ("chiudi", "no", "lascia"):
            voti.append(max((difflib.SequenceMatcher(None, t, normale(e)).ratio(), e, comando) for e in esempi))
    voti.sort(reverse=True)
    if not voti or voti[0][0] < 0.7:
        return None
    if voti[0][0] >= SOMIGLIANZA and (len(voti) < 2 or voti[0][0] - voti[1][0] >= 0.05):
        return {"id": voti[0][2], "quanto": 1}
    return {"forse": voti[0][1]}


def suggerimento(dove: str = "a", pezzi: list[str] | None = None) -> str:
    """Le parole più usate (e i nomi dei pezzi), per aiutare il primo ascolto a scriverle giuste."""
    pezzi = _stato["pezzi"] if pezzi is None else pezzi
    nomi = list(dict.fromkeys(re.sub(r"\s+\d+(-\d+)?$", "", p).lower() for p in pezzi))[:14] if dove == "o" else []
    return _regole()["attese"]["o" if dove == "o" else "a"] + (f" Pezzi: {', '.join(nomi)}." if nomi else "")
