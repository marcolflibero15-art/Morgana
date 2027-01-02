"""Spegnere o riavviare il PC, anche da fuori casa e anche con Morgana chiusa.

Lo usano in due, con le stesse regole: Morgana (main.py, a voce e dalla chat) e la sentinella (sentinella.py, che
risponde al telefono quando Morgana è chiusa). Quello che è stato chiesto sta in un file solo, spegnimento.json, così
ognuna delle due può mostrarlo, fermarlo o portarlo a termine.

- Prima di spegnere passa sempre un minuto: sul PC compare una finestrella con «Annulla», per chi è seduto lì.
- I programmi non vengono forzati: se uno ha qualcosa di non salvato lo spegnimento si ferma, e il telefono dice quale.
  «Spegni lo stesso» esiste solo dopo, e solo se lo si sceglie.
- Una richiesta vecchia non spegne mai niente: se nessuno l'ha seguita per un po' (il PC era spento o in sospensione)
  si butta. Così il PC non si spegne da solo appena acceso.

Solo libreria standard: la sentinella deve restare piccola.
"""
from __future__ import annotations

import contextlib
import ctypes
import json
import logging
import os
import re
import secrets
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

from . import quando as parole_e_ore

log = logging.getLogger("morgana.spegnimento")
BASE = Path(__file__).resolve().parent.parent
DATI = BASE / "dati" if (BASE / "dati").is_dir() else Path(os.environ.get("LOCALAPPDATA") or BASE) / "Morgana" / "dati"
WIN = sys.platform == "win32"
# con questa variabile fa tutto tranne spegnere davvero (per provarlo senza rischi)
PROVA = bool(os.environ.get("MORGANA_PROVA_SPEGNIMENTO"))

ATTESA = 60            # secondi tra il sì e lo spegnimento: il tempo di fermarlo
MASSIMO = 24 * 3600    # non si programma più in là di un giorno
SENZA_BATTITO = 90     # nessuno ha seguito la richiesta per tutto questo tempo: è vecchia
BLOCCATO_DOPO = 75     # ancora accesi dopo tutto questo tempo: c'è un programma che non si chiude
TIENI_ESITO = 600      # l'esito resta leggibile dal telefono per dieci minuti
TITOLO = "Morgana: spegnimento del PC"

# ---------------------------------------------------------------------------------------------------------------
# Capire la frase
# ---------------------------------------------------------------------------------------------------------------
_NUMERI = {"un": 1, "uno": 1, "una": 1, "due": 2, "tre": 3, "quattro": 4, "cinque": 5, "sei": 6, "sette": 7, "otto": 8, "nove": 9,
           "dieci": 10, "undici": 11, "dodici": 12, "quindici": 15, "venti": 20, "venticinque": 25, "trenta": 30, "quaranta": 40,
           "quarantacinque": 45, "cinquanta": 50, "sessanta": 60, "novanta": 90}
_N = r"(\d{1,3}|" + "|".join(sorted(_NUMERI, key=len, reverse=True)) + ")"
_PRIMA = (r"(?:(?:ehi|hey|ok|okay|senti|ascolta|allora|morgana|per favore|per piacere|dai|e|poi|puoi|potresti|riesci a|mi|vorrei che tu|"
          r"vorrei|voglio che tu|voglio|devi|ora|adesso|subito) )*")
_PC = (r"(?:(?:il|lo|la|al|questo|quel) )?(?:mio )?(?:pc|computer|portatile|notebook)(?: (?:fisso|di casa|a casa|che ho a casa|in camera|"
       r"della camera|mio))*")
_CODA = r"(?: (?:per favore|per piacere|grazie|adesso|ora|subito|da (?:qui|fuori|remoto|lontano)|completamente|del tutto|dai))*"
_TEMPO = (r"(?:tra|fra) [\w ]{2,34}?|(?:(?:oggi|domani|stasera|stanotte|questa sera|questa notte|domattina|domani mattina|domani sera|verso) )*"
          r"(?:alle|all|a|per le|verso le) [\w: ]{1,24}?|(?:stasera|stanotte|domani|più tardi|dopo)")
_VERBI = {"spegni": r"spegni(?:mi)?|spegner(?:e|mi)|spegnessi|spenga|arresta(?:re)?|chiudi(?:mi)?|chiudere",
          "riavvia": r"riavvia(?:mi|re|rmi)?|fai ripartire|fa ripartire|far ripartire"}
_FRASI = [(cosa, re.compile(rf"{_PRIMA}(?:(?P<t1>{_TEMPO}) )?(?:{verbo}) {_PC}(?: (?P<t2>{_TEMPO}))?{_CODA}")) for cosa, verbo in _VERBI.items()] + [
    ("spegni", re.compile(rf"{_PRIMA}{_PC} (?:me lo |lo )?(?:puoi |potresti )?(?:spegni(?:lo|melo)?|spegnere|spegnerlo|spegnermelo)(?: (?P<t2>{_TEMPO}))?{_CODA}")),
    ("riavvia", re.compile(rf"{_PRIMA}{_PC} (?:me lo |lo )?(?:puoi |potresti )?(?:riavvia(?:lo|melo)?|riavviare|riavviarlo)(?: (?P<t2>{_TEMPO}))?{_CODA}"))]
_COSA = r"(?:spegnimento|riavvio|arresto)"
ANNULLA = re.compile(
    rf"{_PRIMA}(?:no )?(?:(?:annulla|ferma|blocca|interrompi|cancella|togli|stoppa|lascia perdere)(?: pure)? (?:lo |il |quello |l )?{_COSA}(?: programmato)?(?: (?:del|di) {_PC})?"
    rf"|(?:ho cambiato idea |ci ho ripensato )?non (?:me lo |lo )?(?:spegner(?:e|lo|melo)|spegni|riavviar(?:e|lo)|riavvia)(?: più)?(?: {_PC})?(?: più)?"
    rf"|(?:lascia(?:lo|melo)?|tieni(?:lo|melo)?)(?: {_PC})? acceso){_CODA}")
# dette da sole, mentre il minuto sta passando
FERMO = re.compile(rf"{_PRIMA}(?:no|no no|annulla(?:lo|la)?|ferma(?:ti|lo)?|fermo|stop|aspetta|blocca(?:lo)?|lascia stare|lascia perdere|ho cambiato idea|ci ho ripensato){_CODA}")
CHIEDE = re.compile(rf"{_PRIMA}(?:a che ora|quando|tra quanto|fra quanto) (?:si |lo |hai detto che si )?(?:spegne|spegni|riavvia|riavvii)(?: {_PC})?"
                    rf"|{_PRIMA}(?:è|hai|c è) (?:programmato |in programma )?(?:uno |lo |un |il )?{_COSA}(?: programmato| in programma)?")


def _pulita(frase: str) -> str:
    t = (frase or "").lower().replace("’", " ").replace("'", " ")
    t = re.sub(r"(\d)[.:](\d\d)\b", r"\1:\2", t)
    return " ".join(re.sub(r"[^\w\s:àèéìòù]|(?<!\d):|:(?!\d)", " ", t).split())


def _numero(p: str) -> int:
    return int(p) if p.isdigit() else _NUMERI.get(p, 0)


def _tra(t: str) -> int:
    """«mezz ora», «2 ore e 10 minuti», «un ora e mezza» → secondi (0 = non è una durata)."""
    if re.fullmatch(r"mezz ?ora", t):
        return 1800
    if t in ("un quarto d ora", "quarto d ora"):
        return 900
    if t == "tre quarti d ora":
        return 2700
    if t in ("un paio d ore", "un paio di ore"):
        return 7200
    if m := re.fullmatch(rf"{_N} (?:secondi|secondo|sec)", t):
        return _numero(m[1])
    if m := re.fullmatch(rf"{_N} (?:minuti|minuto|min)", t):
        return _numero(m[1]) * 60
    m = re.fullmatch(rf"{_N} (?:ore|ora|h)(?: e (?:(mezz[ao])|(un quarto)|{_N}(?: (?:minuti|minuto|min))?))?", t)
    if not m:
        return 0
    return _numero(m[1]) * 3600 + (1800 if m[2] else 900 if m[3] else _numero(m[4]) * 60 if m[4] else 0)


def _momento(detto: str, adesso: float) -> float | None:
    """L'ora detta a parole, in secondi; None se non si capisce."""
    if m := re.fullmatch(r"(?:tra|fra) (.+)", detto):
        s = _tra(m[1])
        return adesso + s if s else None
    qui = datetime.fromtimestamp(adesso)
    trovato, _ = parole_e_ore.dalle_parole(detto, qui)
    if trovato is None:  # «stanotte alle 2»: stanotte vuol dire anche dopo mezzanotte
        senza = re.sub(r"\b(oggi|stasera|stanotte|questa sera|questa notte|verso)\b", " ", detto)
        trovato, _ = parole_e_ore.dalle_parole(" ".join(senza.split()), qui)
    return trovato if trovato and trovato > adesso else None


def capisci(frase: str, adesso: float | None = None) -> dict | None:
    """{"cosa": spegni | riavvia | annulla | stato, "quando": secondi o None, "incerto": l'ora che non si è capita}; None se
    la frase parla d'altro (una domanda, le luci, Morgana stessa)."""
    adesso, t = adesso or time.time(), _pulita(frase)
    if not t or len(t) > 110:
        return None
    if ANNULLA.fullmatch(t):
        return {"cosa": "annulla", "quando": None, "incerto": ""}
    if CHIEDE.fullmatch(t):
        return {"cosa": "stato", "quando": None, "incerto": ""}
    for cosa, espressione in _FRASI:
        if m := espressione.fullmatch(t):
            gruppi = m.groupdict()
            # fino in fondo alla frase: in «tra mezz'ora» «ora» fa parte del tempo, in «alle 23 adesso» «adesso» no
            detto = gruppi.get("t1") or (t[m.start("t2"):] if gruppi.get("t2") else "")
            momento = (_momento(detto, adesso) or _momento(re.sub(rf"{_CODA}$", "", " " + detto).strip(), adesso)) if detto else None
            return {"cosa": cosa, "quando": momento, "incerto": detto if detto and not momento else ""}
    return None


def _durata(secondi: float) -> str:
    minuti = max(1, round(secondi / 60))
    if minuti < 60:
        return "un minuto" if minuti == 1 else f"{minuti} minuti"
    ore, m = divmod(minuti, 60)
    detta = "un'ora" if ore == 1 else f"{ore} ore"
    return detta + (f" e {'un minuto' if m == 1 else f'{m} minuti'}" if m else "")


def a_parole(momento: float, adesso: float | None = None) -> str:
    """«tra un minuto», «tra 30 minuti», «alle 23:00», «domani alle 8:00»."""
    adesso = adesso or time.time()
    manca = momento - adesso
    if manca < 3600:
        return "tra " + _durata(manca)
    d, oggi = datetime.fromtimestamp(momento), datetime.fromtimestamp(adesso).date()
    # le ore piccole sono ancora «stanotte», non «domani»
    giorno = "" if d.date() == oggi else "stanotte " if d.date() == oggi + timedelta(days=1) and d.hour < 6 else "domani "
    ora = "a mezzanotte" if (d.hour, d.minute) == (0, 0) else f"all'una{f' e {d.minute}' if d.minute else ''}" if d.hour == 1 else f"alle {d.hour}:{d.minute:02d}"
    return ("" if d.hour == 0 and d.minute == 0 else giorno) + ora


# ---------------------------------------------------------------------------------------------------------------
# Il file con la richiesta in corso (lo toccano due programmi: ogni cambio passa dal blocco)
# ---------------------------------------------------------------------------------------------------------------
_interno = threading.RLock()


def _file() -> Path:
    return Path(DATI) / "spegnimento.json"


@contextlib.contextmanager
def _blocco():
    with _interno:
        if not WIN:
            yield
            return
        import msvcrt

        with open(Path(DATI) / "spegnimento.blocco", "a+b") as f:
            preso = False
            for _ in range(150):
                try:
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                    preso = True
                    break
                except OSError:
                    time.sleep(0.02)
            if not preso:
                raise TimeoutError("lo spegnimento è già in mano a qualcun altro")
            try:
                yield
            finally:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


def _leggi() -> dict | None:
    try:
        d = json.loads(_file().read_text("utf-8"))
        float(d["quando"]), float(d["battito"]), str(d["id"]), str(d["fase"])
        return d if d.get("cosa") in _VERBI else None
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError):
        with contextlib.suppress(OSError):
            _file().unlink()
        return None


def _scrivi(d: dict | None):
    f = _file()
    if d is None:
        with contextlib.suppress(FileNotFoundError):
            f.unlink()
        return
    provvisorio = f.with_suffix(".tmp")
    provvisorio.write_text(json.dumps(d, ensure_ascii=False), "utf-8")
    os.replace(provvisorio, f)


def _vecchia(d: dict, adesso: float) -> bool:
    return adesso - d["battito"] > SENZA_BATTITO or d["battito"] - adesso > SENZA_BATTITO


def in_corso(adesso: float | None = None) -> dict | None:
    """La richiesta che aspetta la sua ora (None se non ce n'è)."""
    if not _file().exists():
        return None
    adesso = adesso or time.time()
    d = _leggi()
    return d if d and d["fase"] == "attesa" and not _vecchia(d, adesso) else None


def sta_per_farlo() -> bool:
    """Mancano pochi minuti: «annulla» e «fermati», detti da soli, parlano di questo."""
    d = in_corso()
    return bool(d and d["quando"] - time.time() < 180)


def stato(adesso: float | None = None) -> dict:
    """Per il telefono: a che punto siamo. fase = niente | attesa | lanciato | annullato | bloccato | errore."""
    adesso, d = adesso or time.time(), _leggi()
    if not d or (d["fase"] == "attesa" and _vecchia(d, adesso)):
        return {"ok": True, "fase": "niente"}
    return {"ok": True, "fase": d["fase"], "cosa": d["cosa"], "id": d["id"], "tra": max(0, round(d["quando"] - adesso)),
            "da": d.get("fermato_da", ""), "programmi": d.get("programmi", []), "errore": d.get("errore", "")}


# ---------------------------------------------------------------------------------------------------------------
# Chiedere, avviare, fermare
# ---------------------------------------------------------------------------------------------------------------
_FA = {"spegni": ("Spengo il PC", "si spegne", "Spegni"), "riavvia": ("Riavvio il PC", "si riavvia", "Riavvia")}
_POI = {"spegni": "Da qui poi non posso riaccenderlo: serve il tasto.",
        "riavvia": "Se Windows chiede la password, torno raggiungibile solo quando qualcuno entra."}


def guarda(cosa: str, momento: float | None = None, da: str = "telefono", adesso: float | None = None) -> dict:
    """La domanda da fare prima, con quello che conta sapere. Non cambia niente."""
    adesso = adesso or time.time()
    if momento and momento - adesso > MASSIMO:
        return {"ok": True, "capito": True, "cosa": "chiedi", "testo": "Posso programmarlo al massimo per le prossime 24 ore: dimmi un'ora più vicina."}
    lungo = bool(momento and momento - adesso > ATTESA * 2)
    quando = a_parole(momento, adesso) if lungo else "tra un minuto"
    avvisi = []
    if not lungo:  # tra due ore chi c'è e cosa è aperto saranno un'altra cosa
        try:
            avvisi = _avvisi(osserva(), da)
        except Exception as e:  # noqa: BLE001  (guardare le finestre è un di più: la domanda si fa lo stesso)
            log.info("Non ho potuto guardare cosa è aperto: %s", e)
    gia = in_corso(adesso)
    if gia:
        avvisi.append(f"Era già previsto {a_parole(gia['quando'], adesso)}: vale questa nuova.")
    domanda = f"{_FA[cosa][0]} {quando}?"
    return {"ok": True, "capito": True, "cosa": cosa, "quando": momento if lungo else None, "titolo": domanda, "avvisi": avvisi,
            "nota": _POI[cosa], "bottone": _FA[cosa][2], "voce": " ".join([domanda, *avvisi[:2], _POI[cosa]])}


def avvia(cosa: str, momento: float | None = None, da: str = "telefono", forza: bool = False, adesso: float | None = None) -> dict:
    """Il sì è arrivato: da qui parte il conto alla rovescia."""
    adesso = adesso or time.time()
    if cosa not in _VERBI:
        return {"ok": False, "testo": "Non ho capito cosa devo fare con il PC."}
    if momento and momento - adesso > MASSIMO:
        return {"ok": False, "testo": "Posso programmarlo al massimo per le prossime 24 ore."}
    with _blocco():
        prima = _leggi()
        if prima and prima["fase"] == "lanciato" and adesso - prima["battito"] < BLOCCATO_DOPO:
            return {"ok": True, "testo": "Lo sto già facendo.", "stato": stato(adesso)}
        # senza guardare in faccia a nessuno solo dopo che uno spegnimento normale si è fermato
        forza = bool(forza and prima and prima["fase"] == "bloccato" and prima["cosa"] == cosa)
        quando = adesso + 3 if forza else max(adesso + ATTESA, momento or 0)
        d = {"id": secrets.token_hex(4), "cosa": cosa, "quando": quando, "da": da, "forza": forza, "avvisato": forza, "fase": "attesa", "battito": adesso}
        _scrivi(d)
    log.info("%s (chiesto dal %s%s): %s", _FA[cosa][0], da, ", senza aspettare i programmi" if forza else "", a_parole(quando, adesso))
    if forza:
        testo = "Va bene, chiudo tutto e lo faccio."
    else:
        testo = f"Va bene: il PC {_FA[cosa][1]} {a_parole(quando, adesso)}. Se cambi idea dimmi «annulla{'' if quando - adesso < 180 else ' lo spegnimento' if cosa == 'spegni' else ' il riavvio'}»."
    return {"ok": True, "testo": testo, "stato": stato(adesso)}


def annulla(da: str = "telefono", solo: str = "", adesso: float | None = None) -> dict:
    """Ferma quello che aspetta. `solo`: vale solo per quella richiesta (il tasto di una finestrella rimasta aperta)."""
    adesso = adesso or time.time()
    with _blocco():
        d = _leggi()
        if not d or d["fase"] not in ("attesa", "lanciato") or (d["fase"] == "attesa" and _vecchia(d, adesso)) or (solo and d["id"] != solo):
            return {"ok": True, "fatto": False, "testo": "Non c'era niente da fermare: il PC resta acceso.", "stato": stato(adesso)}
        if d["fase"] == "lanciato":
            return {"ok": True, "fatto": False, "testo": "Troppo tardi: è già partito.", "stato": stato(adesso)}
        d.update(fase="annullato", fermato_da=da, battito=adesso)
        _scrivi(d)
    log.info("Spegnimento fermato (dal %s)", da)
    return {"ok": True, "fatto": True, "testo": "Fermato: il PC resta acceso.", "stato": stato(adesso)}


def racconta(adesso: float | None = None) -> str:
    adesso = adesso or time.time()
    d = in_corso(adesso)
    return f"Il PC {_FA[d['cosa']][1]} {a_parole(d['quando'], adesso)}." if d else "Non c'è nessuno spegnimento in programma."


def richiesta(dati, da: str = "telefono") -> dict:
    """Quello che chiede il telefono, uguale da Morgana e dalla sentinella."""
    dati = dati if isinstance(dati, dict) else {}
    fai = dati.get("fai")
    if fai == "stato":
        return stato()
    if fai == "annulla":
        return annulla(da)
    if fai == "guarda":
        letto = capisci(str(dati.get("frase") or "")[:200]) if dati.get("frase") else {"cosa": str(dati.get("cosa") or "spegni"), "quando": None, "incerto": ""}
        if not letto or letto["cosa"] not in (*_VERBI, "annulla", "stato"):
            return {"ok": True, "capito": False}
        if letto["cosa"] == "annulla":
            return {**annulla(da), "capito": True, "cosa": "annulla"}
        if letto["cosa"] == "stato":
            return {"ok": True, "capito": True, "cosa": "stato", "testo": racconta()}
        if letto["incerto"]:
            return {"ok": True, "capito": True, "cosa": "chiedi", "testo": QUANDO}
        return guarda(letto["cosa"], letto["quando"], da)
    if fai == "avvia":
        try:
            momento = float(dati.get("quando") or 0) or None
        except (TypeError, ValueError):
            momento = None
        return avvia(str(dati.get("cosa") or ""), momento, da, dati.get("forza") is True)
    return {"ok": False, "testo": "Richiesta non valida."}


QUANDO = "Quando? Dimmi un'ora, tipo «alle 23», o tra quanto, tipo «tra mezz'ora»."


# ---------------------------------------------------------------------------------------------------------------
# Seguire la richiesta (un passo al secondo, dentro Morgana e dentro la sentinella: ogni passo lo fa una sola delle due)
# ---------------------------------------------------------------------------------------------------------------
_nato = time.time()  # quando è partito questo programma
_avviso_aperto = ""  # la richiesta di cui questo programma sta mostrando la finestrella


def passo(adesso: float | None = None) -> str:
    """Un passo avanti. Dice cosa ha fatto (per il registro e per le prove)."""
    if not _file().exists():
        if _avviso_aperto:
            chiudi_avviso()
        return ""
    adesso = adesso or time.time()
    with _blocco():
        d = _leggi()
        if not d:
            return ""
        fatto = ""
        if d["fase"] == "attesa":
            if _vecchia(d, adesso):
                _scrivi(None)
                log.info("Una richiesta vecchia di spegnere il PC: buttata, resta acceso")
                return "buttata"
            if adesso >= d["quando"]:
                d.update(fase="lanciato", battito=adesso)
                fatto = "lancia"
            elif not d["avvisato"] and adesso >= d["quando"] - ATTESA:
                d["avvisato"], fatto = True, "avvisa"
            elif adesso - d["battito"] > 10:
                fatto = "segue"
            if fatto:
                d["battito"] = adesso
                _scrivi(d)
        elif d["fase"] == "lanciato":
            if _nato > d["battito"] or adesso - d["battito"] > TIENI_ESITO:  # il PC si è spento davvero, e adesso è di nuovo acceso
                _scrivi(None)
                return "finita"
            if adesso - d["battito"] > BLOCCATO_DOPO:
                fatto = "bloccato"
                d.update(fase="bloccato", battito=adesso, programmi=[])
                _scrivi(d)
        elif adesso - d["battito"] > TIENI_ESITO:
            _scrivi(None)
            return "finita"
    if _avviso_aperto and (d["fase"] != "attesa" or d["id"] != _avviso_aperto):
        chiudi_avviso()
    if fatto == "avvisa":
        threading.Thread(target=_avvisa, args=(dict(d), adesso), daemon=True).start()
    elif fatto == "lancia":
        _fallo(d)
    elif fatto == "bloccato":
        try:
            nomi = chi_blocca()
        except Exception:  # noqa: BLE001
            nomi = []
        log.info("Il PC è ancora acceso: qualcosa impedisce lo spegnimento (%d programmi)", len(nomi))
        if nomi:
            _segna(d["id"], programmi=nomi)
    return fatto


def _segna(quale: str, **cambi):
    with _blocco():
        d = _leggi()
        if d and d["id"] == quale:
            d.update(cambi)
            _scrivi(d)


def _fallo(d: dict):
    try:
        codice, detto = lancia(d["cosa"], bool(d.get("forza")))
    except Exception as e:  # noqa: BLE001
        codice, detto = -1, str(e)
    if codice:
        log.warning("Windows non ha accettato (%s): %s", codice, detto)
        _segna(d["id"], fase="errore", errore=(detto or f"codice {codice}")[:200])


def comando(cosa: str, forza: bool) -> list[str]:
    # /t 0: con un'attesa diversa da zero Windows forza la chiusura dei programmi, e quello che non è salvato si perde
    programma = Path(os.environ.get("SystemRoot") or r"C:\Windows") / "System32" / "shutdown.exe"
    return [str(programma), "/s" if cosa == "spegni" else "/r", "/t", "0", *(["/f"] if forza else [])]


def lancia(cosa: str, forza: bool = False) -> tuple[int, str]:
    """Il comando vero. (0, "") se Windows l'ha accettato."""
    if PROVA or not WIN:
        log.info("PROVA: qui il PC farebbe «%s»", " ".join(comando(cosa, forza)[1:]))
        return 0, ""
    r = subprocess.run(comando(cosa, forza), capture_output=True, text=True, errors="replace", timeout=30, creationflags=0x08000000)
    return r.returncode, " ".join((r.stderr or r.stdout or "").split())


def ciclo():
    """Da avviare in un thread, una volta per programma."""
    errori = 0
    while True:
        try:
            passo()
            errori = 0
        except Exception:  # noqa: BLE001
            errori += 1
            if errori in (1, 60):
                log.exception("Non riesco a seguire lo spegnimento")
        time.sleep(1)


def segui():
    threading.Thread(target=ciclo, name="spegnimento", daemon=True).start()


def chiudimi_per_ultima():
    """La sentinella resta in piedi finché gli altri programmi si chiudono: se uno si blocca, può dirlo al telefono."""
    if WIN:
        with contextlib.suppress(OSError, AttributeError):
            ctypes.WinDLL("kernel32").SetProcessShutdownParameters(0x100, 0)


# ---------------------------------------------------------------------------------------------------------------
# La finestrella sul PC
# ---------------------------------------------------------------------------------------------------------------
def _avvisa(d: dict, adesso: float):
    global _avviso_aperto
    _avviso_aperto = d["id"]
    chi = {"telefono": "L'ha chiesto il telefono collegato.", "pc": "L'hai chiesto tu."}.get(d.get("da"), "")
    verbo = "si spegne" if d["cosa"] == "spegni" else "si riavvia"
    try:
        if mostra_avviso(f"Il PC {verbo} tra un minuto. {chi}\n\nSalva quello che ti serve, oppure premi Annulla per fermarlo.",
                         max(1, d["quando"] - adesso)):
            annulla("PC", d["id"])
    except Exception as e:  # noqa: BLE001
        log.warning("La finestrella non è comparsa: %s", e)
    finally:
        if _avviso_aperto == d["id"]:
            _avviso_aperto = ""


def mostra_avviso(testo: str, secondi: float) -> bool:
    """True se è stato premuto «Annulla». Sparisce da sola quando il tempo finisce."""
    if not WIN or PROVA:
        return False
    # OK e Annulla, icona di avviso, Annulla già scelto (un Invio dato per sbaglio ferma, non conferma), sempre davanti
    tipo = 0x1 | 0x30 | 0x100 | 0x10000 | 0x40000
    f = ctypes.WinDLL("user32").MessageBoxTimeoutW
    f.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_ushort, ctypes.c_uint]
    return f(None, testo, TITOLO, tipo, 0, int(secondi * 1000)) == 2


def chiudi_avviso():
    """Fermato dal telefono: la finestrella (solo quella di questo programma) se ne va."""
    if not WIN or PROVA:
        return
    u = ctypes.WinDLL("user32")
    u.FindWindowW.restype = ctypes.c_void_p
    h = u.FindWindowW("#32770", TITOLO)
    pid = ctypes.c_ulong()
    if h and u.GetWindowThreadProcessId(ctypes.c_void_p(h), ctypes.byref(pid)) and pid.value == os.getpid():
        u.PostMessageW(ctypes.c_void_p(h), 0x10, None, None)


# ---------------------------------------------------------------------------------------------------------------
# Cosa c'è di aperto (solo guardare)
# ---------------------------------------------------------------------------------------------------------------
_NON_SALVATO = re.compile(r"^\s*[*●]|[*●]\s*$|[*●]\s+[-–—|(]")
_PAGINE_WEB = {"chrome", "msedge", "firefox", "opera", "brave", "vivaldi", "opera_gx"}  # lì asterischi e pallini li mettono i siti


def _programma(pid: int) -> tuple[str, str]:
    """(nome del file senza .exe, nome da dire) del programma."""
    k, percorso, n = ctypes.WinDLL("kernel32"), ctypes.create_unicode_buffer(1024), ctypes.c_ulong(1024)
    k.OpenProcess.restype = ctypes.c_void_p
    p = k.OpenProcess(0x1000, False, pid)
    if not p:
        return "", ""
    try:
        if not k.QueryFullProcessImageNameW(ctypes.c_void_p(p), 0, percorso, ctypes.byref(n)):
            return "", ""
    finally:
        k.CloseHandle(ctypes.c_void_p(p))
    file = Path(percorso.value)
    return file.stem.lower(), _descrizione(str(file)) or file.stem


def _descrizione(file: str) -> str:
    """Il nome che il programma dà a sé stesso («Blocco note», «Google Chrome»)."""
    try:
        v = ctypes.WinDLL("version")
        quanti = v.GetFileVersionInfoSizeW(file, None)
        if not quanti:
            return ""
        dati = ctypes.create_string_buffer(quanti)
        v.GetFileVersionInfoW(file, 0, quanti, dati)
        punta, lungo = ctypes.c_void_p(), ctypes.c_uint()
        if not v.VerQueryValueW(dati, "\\VarFileInfo\\Translation", ctypes.byref(punta), ctypes.byref(lungo)) or lungo.value < 4:
            return ""
        lingua, pagina = ctypes.cast(punta, ctypes.POINTER(ctypes.c_ushort * 2)).contents
        if not v.VerQueryValueW(dati, f"\\StringFileInfo\\{lingua:04x}{pagina:04x}\\FileDescription", ctypes.byref(punta), ctypes.byref(lungo)) or not lungo.value:
            return ""
        return ctypes.wstring_at(punta.value, lungo.value).split("\0")[0].strip()[:40]
    except (OSError, ValueError):
        return ""


def _finestre() -> list[tuple[int, str, int]]:
    """(finestra, titolo, programma) di quelle visibili."""
    u, trovate = ctypes.WinDLL("user32"), []
    tipo = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def una(h, _):
        if u.IsWindowVisible(ctypes.c_void_p(h)):
            titolo, pid = ctypes.create_unicode_buffer(300), ctypes.c_ulong()
            u.GetWindowTextW(ctypes.c_void_p(h), titolo, 300)
            u.GetWindowThreadProcessId(ctypes.c_void_p(h), ctypes.byref(pid))
            if titolo.value and pid.value != os.getpid():
                trovate.append((h, titolo.value, pid.value))
        return True

    u.EnumWindows(tipo(una), None)
    return trovate


def _fermo_da() -> float:
    """Da quanti secondi nessuno tocca mouse e tastiera."""
    class Ultimo(ctypes.Structure):
        _fields_ = [("quanto", ctypes.c_uint), ("tempo", ctypes.c_uint)]

    u = Ultimo(ctypes.sizeof(Ultimo), 0)
    if not ctypes.WinDLL("user32").GetLastInputInfo(ctypes.byref(u)):
        return 1e9
    return ((ctypes.WinDLL("kernel32").GetTickCount() - u.tempo) & 0xFFFFFFFF) / 1000


def osserva() -> dict:
    """Chi lo sta usando e cosa non è salvato: solo i nomi dei programmi, mai i titoli delle finestre."""
    if not WIN:
        return {"fermo_da": 1e9, "davanti": "", "non_salvati": []}
    u = ctypes.WinDLL("user32")
    u.GetForegroundWindow.restype = ctypes.c_void_p
    davanti, pid = "", ctypes.c_ulong()
    h = u.GetForegroundWindow()
    if h and u.GetWindowThreadProcessId(ctypes.c_void_p(h), ctypes.byref(pid)):
        file, nome = _programma(pid.value)
        davanti = "" if file in ("explorer", "python", "pythonw", "morgana", "lockapp", "searchhost", "") else nome
    non_salvati = []
    for _, titolo, p in _finestre():
        if _NON_SALVATO.search(titolo):
            file, nome = _programma(p)
            if nome and file not in _PAGINE_WEB and nome not in non_salvati:
                non_salvati.append(nome)
    return {"fermo_da": _fermo_da(), "davanti": davanti, "non_salvati": non_salvati[:4]}


def _elenco(nomi: list[str]) -> str:
    return nomi[0] if len(nomi) == 1 else ", ".join(nomi[:-1]) + " e " + nomi[-1]


def _avvisi(o: dict, da: str) -> list[str]:
    righe = []
    if o["non_salvati"]:
        n = o["non_salvati"]
        righe.append(f"{_elenco(n)} {'ha' if len(n) == 1 else 'hanno'} qualcosa di non salvato.")
    if da != "pc" and o["fermo_da"] < 120:
        righe.append("Qualcuno lo sta usando adesso" + (f" ({o['davanti']})" if o["davanti"] else "") + ".")
    return righe


def chi_blocca() -> list[str]:
    """I programmi che hanno detto a Windows di non spegnere, o che hanno qualcosa di non salvato."""
    if not WIN:
        return []
    u, nomi = ctypes.WinDLL("user32"), []
    for h, titolo, p in _finestre():
        motivo, n = ctypes.create_unicode_buffer(300), ctypes.c_ulong(300)
        if u.ShutdownBlockReasonQuery(ctypes.c_void_p(h), motivo, ctypes.byref(n)) or _NON_SALVATO.search(titolo):
            file, nome = _programma(p)
            if nome and file not in ("python", "pythonw", "explorer") and nome not in nomi and not (file in _PAGINE_WEB and not motivo.value):
                nomi.append(nome)
    return nomi[:4]
