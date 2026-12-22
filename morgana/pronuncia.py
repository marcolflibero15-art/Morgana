"""Come si dicono e come si capiscono le parole: un piccolo dizionario che l'utente insegna a Morgana.

- «voce»: come scrivere una parola perché la voce la pronunci bene. Di solito basta l'accento scritto sulla sillaba
  giusta («telèfono»); per un nome straniero si può scrivere come si legge («tèilschèil»). Lo usa la voce (in
  voce_comune.normalizza, che legge lo stesso file) prima di parlare.
- «ascolto»: le parole che la trascrizione capisce male sempre allo stesso modo («oraison» -> «Horizon»): si
  correggono subito dopo la trascrizione, prima che Morgana risponda.

Il file sta in %LOCALAPPDATA%\\Morgana\\pronuncia.json (fuori da OneDrive, come gli altri dati personali).
"""
import json
import os
import re
import threading
import unicodedata

from . import config

FILE = config.PRIVATI / "pronuncia.json"
_lock = threading.Lock()
_cache: dict = {"quando": -1.0, "dati": {"voce": {}, "ascolto": {}}, "regola": None}

VOCALI = "aeiou"
GRAVE = {"a": "à", "e": "è", "i": "ì", "o": "ò", "u": "ù"}
ACUTO = {"e": "é", "o": "ó"}
ORDINALI = {"prima": 0, "seconda": 1, "terza": 2, "quarta": 3, "quinta": 4, "sesta": 5, "ultima": -1,
            "penultima": -2, "terzultima": -3, "terz'ultima": -3, "quartultima": -4}


def _senza_accenti(testo: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", testo) if unicodedata.category(c) != "Mn")


def leggi() -> dict:
    """Il dizionario com'è sul disco (riletto solo quando il file cambia)."""
    try:
        quando = FILE.stat().st_mtime
    except OSError:
        return {"voce": {}, "ascolto": {}}
    if quando != _cache["quando"]:
        try:
            dati = json.loads(FILE.read_text(encoding="utf-8"))
            dati = {"voce": dict(dati.get("voce") or {}), "ascolto": dict(dati.get("ascolto") or {})}
        except (OSError, ValueError):
            dati = {"voce": {}, "ascolto": {}}
        _cache.update(quando=quando, dati=dati, regola=None)
    return _cache["dati"]


def _salva(dati: dict):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    provvisorio = FILE.with_suffix(".tmp")
    provvisorio.write_text(json.dumps(dati, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(provvisorio, FILE)
    _cache["quando"] = -1.0  # al prossimo uso si rilegge


# --- Dove va l'accento ------------------------------------------------------------------
def _nuclei(parola: str) -> list[tuple[int, int]]:
    """Le «vocali» di ogni sillaba: gruppi di vocali vicine (in «chiudere»: «iu», «e», «e»)."""
    base = _senza_accenti(parola).lower()
    return [(m.start(), m.end()) for m in re.finditer(f"[{VOCALI}]+", base)]


def _vocale_accentata(parola: str, inizio: int, fine: int) -> int:
    """In un gruppo come «iu» o «uo» l'accento va sulla seconda vocale (chiùdere, buòno); negli altri sulla prima
    (àutluc, pàuerpoint)."""
    gruppo = _senza_accenti(parola[inizio:fine]).lower()
    if len(gruppo) >= 2 and gruppo[0] in "iu" and gruppo[1] in VOCALI:
        return inizio + 1
    return inizio


def con_accento(parola: str, dove: str, chiusa: bool = False) -> str | None:
    """`parola` con l'accento scritto sulla sillaba `dove`: un ordinale («seconda», «penultima», «2») oppure il pezzo
    di parola («le» in telefono, «fo»). None se non si capisce dove. `chiusa`: é/ó invece di è/ò."""
    parola = _senza_accenti(parola.strip())
    nuclei = _nuclei(parola)
    if not parola or not nuclei:
        return None
    dove = _senza_accenti((dove or "").strip().lower()).strip(" «»\"'.")
    dove = re.sub(r"^(sulla|alla|la|il|sul)\s+", "", dove)
    dove = re.sub(r"\s*sillaba$", "", dove)
    indice = None
    if dove in ORDINALI:
        indice = ORDINALI[dove]
    elif dove.isdigit() and int(dove) >= 1:
        indice = int(dove) - 1
    if indice is not None:
        if not -len(nuclei) <= indice < len(nuclei):
            return None
        inizio, fine = nuclei[indice]
    else:
        pezzo = re.sub(r"[^a-z]", "", dove)
        posizione = parola.lower().find(pezzo) if pezzo else -1
        if posizione < 0:
            return None
        # il gruppo di vocali dentro il pezzo indicato («le» -> la «e» di te-LE-fono)
        dentro = [n for n in nuclei if n[0] < posizione + len(pezzo) and n[1] > posizione]
        if not dentro:
            return None
        inizio, fine = dentro[-1]
    i = _vocale_accentata(parola, inizio, fine)
    lettera = parola[i].lower()
    segno = (ACUTO if chiusa and lettera in ACUTO else GRAVE)[lettera]
    return parola[:i] + (segno.upper() if parola[i].isupper() else segno) + parola[i + 1:]


# --- Imparare -----------------------------------------------------------------------------
def _chiave(parola: str) -> str:
    return re.sub(r"\s+", " ", _senza_accenti(parola).strip(" «»\"'.,;:!?")).lower()


def impara_voce(parola: str, scritta: str = "", accento: str = "", chiusa: bool = False) -> str:
    """Come dire `parola`: o già scritta come va letta (`scritta`, es. «telèfono», «teil skeil»), o con l'accento
    su una sillaba (`accento`, es. «le», «penultima»)."""
    parola = (parola or "").strip(" «»\"'.,;:!?")
    if not parola:
        return "NON FATTO: manca la parola."
    scritta = (scritta or "").strip(" «»\"'.,;:!?")
    if accento and (not scritta or _chiave(scritta) == _chiave(parola)):
        scritta = con_accento(parola, accento, chiusa) or ""
        if not scritta:
            return (f"NON FATTO: non ho capito su quale sillaba di «{parola}» va l'accento. Chiedigli di dirti la "
                    f"sillaba (es. «la le di telefono») oppure «prima / seconda / penultima».")
    if not scritta:
        return "NON FATTO: dimmi come si pronuncia (la sillaba con l'accento, o come si legge)."
    if len(scritta) > 60 or len(parola) > 60:
        return "NON FATTO: troppo lunga, una parola o un nome alla volta."
    with _lock:
        dati = leggi()
        dati = {"voce": {**dati["voce"], _chiave(parola): scritta}, "ascolto": dict(dati["ascolto"])}
        _salva(dati)
    return (f"Fatto: d'ora in poi dico «{parola}» così: {scritta}. Nella risposta ripeti la parola (scritta normale), "
            f"così lui sente subito come la dici adesso.")


def impara_ascolto(sentito: str, giusto: str) -> str:
    """Quando la trascrizione scrive `sentito`, l'utente aveva detto `giusto`."""
    sentito, giusto = (sentito or "").strip(" «»\"'.,;:!?"), (giusto or "").strip(" «»\"'.,;:!?")
    if not sentito or not giusto:
        return "NON FATTO: servono la parola capita male e quella giusta."
    if _chiave(sentito) == _chiave(giusto):
        return "NON FATTO: sono la stessa parola."
    if len(_chiave(sentito)) < 3 or len(sentito) > 60 or len(giusto) > 60:
        return "NON FATTO: la parola capita male deve essere di almeno 3 lettere (e non una frase intera)."
    with _lock:
        dati = leggi()
        dati = {"voce": dict(dati["voce"]), "ascolto": {**dati["ascolto"], _chiave(sentito): giusto}}
        _salva(dati)
    return f"Fatto: quando sento «{sentito}» capisco «{giusto}»."


def dimentica(parola: str) -> str:
    chiave = _chiave(parola or "")
    with _lock:
        dati = leggi()
        voce = {k: v for k, v in dati["voce"].items() if k != chiave}
        ascolto = {k: v for k, v in dati["ascolto"].items() if k != chiave and _chiave(v) != chiave}
        if len(voce) == len(dati["voce"]) and len(ascolto) == len(dati["ascolto"]):
            return f"Non avevo niente di salvato per «{parola}»."
        _salva({"voce": voce, "ascolto": ascolto})
    return f"Fatto: per «{parola}» torno come prima."


def elenco() -> str:
    dati = leggi()
    righe = [f"«{k}» si dice {v}" for k, v in sorted(dati["voce"].items())]
    righe += [f"se sento «{k}» capisco «{v}»" for k, v in sorted(dati["ascolto"].items())]
    return "; ".join(righe) if righe else "Non mi ha ancora insegnato nessuna pronuncia."


# --- Usare ----------------------------------------------------------------------------------
# parole che le voci sbagliano da sole: l'accento scritto lo mette al posto giusto (quelle insegnate valgono di più)
DI_BASE = {"medico": "mèdico", "medici": "mèdici", "tailscale": "tèilschèil"}


def applica_voce(testo: str) -> str:
    """Le parole come si devono dire, per qualunque voce."""
    voci = {**DI_BASE, **leggi()["voce"]}
    if _cache.get("voci") != voci:
        chiavi = sorted(voci, key=len, reverse=True)
        _cache.update(voci=voci, regola_voce=re.compile(
            r"(?<!\w)(" + "|".join(re.escape(k).replace(r"\ ", r"\s+") for k in chiavi) + r")(?!\w)", re.I))
    return _cache["regola_voce"].sub(lambda m: voci.get(_chiave(m.group(0)), m.group(0)), testo)


def correggi_ascolto(testo: str) -> str:
    """Le parole che la trascrizione sbaglia sempre allo stesso modo, sostituite con quelle giuste."""
    if not testo:
        return testo
    dati = leggi()
    if not dati["ascolto"]:
        return testo
    if _cache["regola"] is None:
        chiavi = sorted(dati["ascolto"], key=len, reverse=True)
        _cache["regola"] = re.compile(r"(?<!\w)(" + "|".join(re.escape(k).replace(r"\ ", r"\s+") for k in chiavi)
                                      + r")(?!\w)", re.I)
    voci = dati["ascolto"]
    return _cache["regola"].sub(lambda m: voci.get(_chiave(m.group(0)), m.group(0)), testo)
