"""Il magazzino delle funzioni: quelle che non servono a tutti stanno fuori da Morgana, ognuna in un pacchetto con i suoi file.

Nella base resta solo il punto dove si agganciano. Quando l'utente ne chiede una, il pacchetto torna al suo posto e la funzione lavora
subito, senza riavviare: dal ripiano di questo computer (la cartella «magazzino») se era già stata sua, se no dal deposito in rete, e
allora prima si chiede. Quello che arriva da fuori deve avere l'impronta scritta qui (magazzino.json) e può contenere solo i file che
quella funzione dichiara: qualsiasi altra cosa si rifiuta.

Finché una funzione non c'è, i suoi moduli rispondono «niente» (Niente) invece di rompere chi li nomina: una scena che guarda le luci
non trova luci, e va avanti. Le pagine fanno lo stesso con i loro file.

Qui si usa solo la libreria di Python e niente del resto di Morgana: si carica prima di tutto.
"""
import hashlib
import importlib
import importlib.abc
import importlib.machinery
import io
import json
import logging
import os
import shutil
import sys
import threading
import time
import types
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

log = logging.getLogger("morgana.pacchetti")
BASE = Path(__file__).resolve().parent.parent
INDICE = Path(__file__).with_name("magazzino.json")  # {"deposito", "ramo", "pacchetti": {id: {file, sha256, peso, contenuto}}}
RIPIANO = BASE / "magazzino"                         # quelle già sue, tolte da qui: magazzino/<id>/morgana/…, magazzino/<id>/web/…
MASSIMO = 20 * 2**20
PER_LE_MANI = ("voce_mani.js", "voce_mani.json", "orecchio_mani.js", "gesti_mani.js", "mani_lisce.js", "occhio_mani.js", "fotocamera_telefono.js")  # servono a chi si comanda con le mani

# id (gli stessi di funzioni.SERIE) → i suoi moduli e i file delle pagine. Un file può stare in due pacchetti, se serve a entrambi
PACCHETTI = {
    "trading": {"py": ("trading",)},
    "spese": {"py": ("spese", "mese")},
    "studio": {"py": ("quiz", "concentrazione")},
    "cucina": {"py": ("cucina",)},
    "riassunti": {"py": ("video",)},
    "sorveglianze": {"py": ("sorveglianze",)},
    "edifici": {"py": ("architettura", "prospetti")},
    "diario": {"py": ("diario", "settimana")},
    "social": {"py": ("social", "lato", "contenuti"), "web": ("social.js", "lato.js", "lato_tel.js", "loghi.js")},
    "video": {"py": ("montaggio", "regia", "suoni"), "web": ("regia.html", "regia.js")},
    "casa": {"py": ("domotica", "casa_marche", "casa_regole", "casa_voce"), "web": ("casa.js", "casa.css")},
    "offerte": {"py": ("offerte",), "web": ("offerte.js",)},
    "discord": {"py": ("discord_vocali",)},
    "giochi": {"py": ("partita", "lol", "gioco_aiuto", "sopra_gioco", "sopra_lei", "libreria_giochi", "avvia_gioco", "frasi_pronte"),
               "web": ("libreria.js", "giochi.css")},
    "mappe": {"py": ("telecamere", "voce_mani"), "web": ("mondo.js", "scrivania.html", "scrivania.js", "mani_scrivania.js", *PER_LE_MANI)},
    "modelli3d": {"py": ("colori_3d", "forme_3d", "modelli_online", "modello_a_pezzi", "modello_leggero", "movimenti", "prepara_foto",
                         "rifinisci_3d", "ritratto_3d", "cad", "voce_mani"),
                  "web": ("ologramma.html", "ologramma.js", "argilla.js", "componenti.js", "filmato.js", "fotocamera.html", "fotocamera.js",
                          "intenzioni_mani.js", "leggenda_mani.js", "maglia.js", "mani.js", "movimenti.js",
                          "parti.js", "peso.js", "righello.js", "scultura.js", "smontaggio.js", "tremf.js", "visore.js",
                          *PER_LE_MANI)},
}
# i file che la finestra carica appena si apre: quando arrivano, la pagina va riletta
SUBITO = {"social.js", "lato.js", "lato_tel.js", "loghi.js", "casa.js", "casa.css", "offerte.js", "libreria.js", "giochi.css"}
# cosa esportano i moduli delle pagine, per chi li importa quando non ci sono
ESPORTA = {"social.js": ("social",), "lato.js": ("lato",), "offerte.js": ("offerte",), "libreria.js": ("monta",),
           "mondo.js": ("mondo", "sole", "buio"), "mani.js": ("avvia", "telecamere", "impostaSpecchio", "mappatura", "ritaglioIndicato", "fotoIndicata",
                                                              "fotografaMano", "zonaSalvata", "comandaFinestre"),
           "argilla.js": ("modella3D", "ATTREZZI"), "componenti.js": ("volumeVero", "inVolume", "pesi", "inPeso", "sicuro", "nomeBase"),
           "fotocamera_telefono.js": ("dalTelefono",), "voce_mani.js": ("prepara", "capisci", "normale"), "orecchio_mani.js": ("orecchioMani",)}
MODULI = {m: k for k, p in reversed(PACCHETTI.items()) for m in p["py"]}
_VIE = {"trading": ("/api/trading",), "spese": ("/api/spese",), "cucina": ("/api/cucina",), "studio": ("/api/concentrazione",),
        "sorveglianze": ("/api/sorveglianze",), "diario": ("/api/diario",), "casa": ("/api/casa",), "offerte": ("/api/offerte",),
        "social": ("/api/social", "/api/lato"), "video": ("/api/regia",), "giochi": ("/api/lol", "/api/giochi"),
        "mappe": ("/api/telecamere",), "modelli3d": ("/api/cad", "/media/cad", "/api/ologramma", "/api/modelli3d", "/api/mani")}


SOLO_QUI = ("nova", "aether", "officina", "officina_guardia")  # servono solo a chi ha quei programmi: non vanno a nessun altro


class Problema(Exception):
    """Una cosa da dire all'utente così com'è."""


class NonCe(Exception):
    """Sta al posto degli errori di una funzione che non c'è: nessuno lo solleva mai."""


ERRORI = {"Problema": Problema, "NonSiVede": NonCe, "NonCapito": NonCe, "NonSiPuo": NonCe}


# --- Al posto di quello che non c'è ------------------------------------------------------------------------------------------------
class Niente(str):
    """La risposta di una funzione che non c'è: falsa, vuota, e si lascia chiamare, scorrere e aspettare senza rompere niente."""
    __slots__ = ()

    def __new__(cls, *_a, **_k):
        return super().__new__(cls, "")

    def __getattr__(self, nome):
        if nome.startswith("__"):
            raise AttributeError(nome)
        return self

    def __call__(self, *_a, **_k):
        return self

    def __getitem__(self, _):
        return self

    def __await__(self):
        return self
        yield  # noqa: B901  (così è una cosa che si può aspettare)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return False

    def __aiter__(self):
        return self

    async def __anext__(self):
        raise StopAsyncIteration

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def __bool__(self):
        return False

    def __int__(self):
        return 0

    __index__ = __int__

    def __float__(self):
        return 0.0

    def __format__(self, _):
        return ""

    def _no(self, _):
        return False

    __lt__ = __le__ = __gt__ = __ge__ = _no

    def __add__(self, altro):
        return altro

    __radd__ = __or__ = __ror__ = __add__

    def __sub__(self, _):
        return 0

    def __rsub__(self, altro):
        return altro


NIENTE = Niente()


class Assente(types.ModuleType):
    """Un modulo di una funzione che non c'è. Chi l'ha già importato non deve saperne niente: appena la funzione arriva, questo stesso
    oggetto passa tutto al modulo vero."""

    def __getattr__(self, nome):  # (solo quello che non si trova qui)
        d = self.__dict__
        if d.get("_vero") is not None:
            return getattr(d["_vero"], nome)
        if nome.startswith("__"):
            raise AttributeError(nome)
        messi = d.get("_messi") or {}
        return messi[nome] if nome in messi else ERRORI.get(nome, NIENTE)

    def __setattr__(self, nome, valore):
        d = self.__dict__
        if nome.startswith("__") or nome in ("_vero", "_messi"):
            super().__setattr__(nome, valore)
        elif d.get("_vero") is not None:
            setattr(d["_vero"], nome, valore)
        else:
            d.setdefault("_messi", {})[nome] = valore  # un collegamento messo all'accensione: vale anche per quello vero


class _Cercatore(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """Interrogato per ultimo, cioè solo se il file del modulo non c'è."""

    def find_spec(self, nome, _percorso=None, _bersaglio=None):
        testa, _, coda = nome.rpartition(".")
        return importlib.machinery.ModuleSpec(nome, self) if testa == __package__ and coda in MODULI else None

    def create_module(self, spec):
        nuovo = Assente(spec.name)
        _assenti.setdefault(spec.name.rpartition(".")[2], []).append(nuovo)
        return nuovo

    def exec_module(self, _):
        pass


_assenti: dict[str, list[Assente]] = {}
_serratura = threading.RLock()
_mancano: set[str] | None = None


def prepara():
    if not any(type(x).__name__ == "_Cercatore" for x in sys.meta_path):
        sys.meta_path.append(_Cercatore())


# --- Cosa c'è e cosa no --------------------------------------------------------------------------------------------------------------
def file_di(quale: str) -> list[str]:
    p = PACCHETTI[quale]
    return [f"morgana/{m}.py" for m in p["py"]] + [f"web/{f}" for f in p.get("web", ())]


def _di_altri(quale: str) -> set[str]:
    """I suoi file che servono anche a un'altra funzione che c'è."""
    return {f for k in PACCHETTI if k != quale and not manca(k) for f in file_di(k)}


def guarda() -> set[str]:
    """Riguarda i file: una funzione manca se le manca un modulo."""
    global _mancano
    _mancano = {k for k, p in PACCHETTI.items() if any(not (BASE / "morgana" / f"{m}.py").is_file() for m in p["py"])}
    return _mancano


def mancanti() -> set[str]:
    return set(guarda() if _mancano is None else _mancano)


def manca(quale: str) -> bool:
    return quale in (guarda() if _mancano is None else _mancano)


def in_casa(quale: str) -> bool:
    """È sul ripiano di questo computer: rimetterla è un attimo, e non serve internet."""
    return all((RIPIANO / quale / f).is_file() or (BASE / f).is_file() for f in file_di(quale)) if quale in PACCHETTI else False


def _indice() -> dict:
    try:
        d = json.loads(INDICE.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def scheda(quale: str) -> dict:
    return (_indice().get("pacchetti") or {}).get(quale) or {}


def si_puo_avere(quale: str) -> bool:
    return in_casa(quale) or bool(scheda(quale) and _indice().get("deposito"))


def peso(quale: str) -> str:
    kb = (scheda(quale).get("peso") or 0) / 1024
    return f"{kb:.0f} KB" if 0 < kb < 1000 else f"{kb / 1024:.1f} MB".replace(".", ",") if kb else ""


def di_via(percorso: str) -> str:
    """La funzione assente a cui apparteneva questo indirizzo, o ""."""
    return next((k for k in mancanti() for via in _VIE.get(k, ()) if percorso == via or percorso.startswith(via + "/")), "")


# --- Le pagine di quello che non c'è --------------------------------------------------------------------------------------------------
_NIENTE_JS = ("const niente = new Proxy(function () {}, { get: (_, k) => (k === 'then' ? undefined : k === Symbol.toPrimitive ? () => '' : "
              "k === Symbol.iterator ? function* () {} : k === 'length' ? 0 : niente), apply: () => niente, construct: () => niente, set: () => true });\n")
_PAGINA = """<!doctype html><html lang="it"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Morgana</title>
<style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#0b0714;color:#efe6ff;font:17px/1.5 system-ui,sans-serif;text-align:center}
main{padding:24px;max-width:26rem}button{font:inherit;color:#0b0714;background:#c084fc;border:0;border-radius:999px;padding:.7em 1.6em;cursor:pointer}</style>
<main><h1>Questa funzione non ce l'ho ancora</h1><p>Chiedimela in chat e la aggiungo in un attimo.</p>
<button onclick="const t=new URLSearchParams(location.search).get('torna');location.href=t&&t[0]==='/'&&t[1]!=='/'?t:'/'">Torna indietro</button></main></html>"""


def finta(percorso: str) -> tuple[str, str] | None:
    """Il file di una pagina che non c'è perché la sua funzione è nel magazzino: (contenuto, tipo) di quello vuoto, o None."""
    nome = percorso.replace("\\", "/").strip("/")
    if not any(nome in p.get("web", ()) for p in PACCHETTI.values()) or (BASE / "web" / nome).is_file():
        return None
    if nome.endswith(".js"):
        segna = f'(globalThis.NON_CE ??= new Set()).add("{nome}");\n'  # così la pagina sa di avere quello vuoto (app.js: dopoLaRilettura)
        return segna + (_NIENTE_JS + "".join(f"export const {n} = niente;\n" for n in ESPORTA[nome]) if nome in ESPORTA else ""), "text/javascript"
    return (_PAGINA, "text/html") if nome.endswith(".html") else ("{}", "application/json") if nome.endswith(".json") else ("", "text/css")


# --- Prenderla ---------------------------------------------------------------------------------------------------------------------------
def _scarica(quale: str) -> dict[str, bytes]:
    d, s = _indice(), scheda(quale)
    if not s or not d.get("deposito"):
        raise Problema("quella funzione non è nel mio magazzino")
    richiesta = urllib.request.Request(f"{d['deposito']}{s['file']}?ref={d.get('ramo', 'funzioni')}",
                                       headers={"User-Agent": "Morgana", "Accept": "application/vnd.github.raw+json"})
    try:
        with urllib.request.urlopen(richiesta, timeout=60) as r:
            dati = r.read(MASSIMO + 1)
    except urllib.error.HTTPError as e:
        raise Problema("il magazzino in rete non risponde come dovrebbe: riprova tra qualche minuto" if e.code in (403, 429) or e.code >= 500
                       else "nel magazzino in rete quella funzione non la trovo") from e
    except (OSError, ValueError) as e:
        raise Problema("per prenderla mi serve internet, e adesso non riesco a collegarmi") from e
    return apri(quale, dati, s["sha256"])


def apri(quale: str, dati: bytes, impronta: str) -> dict[str, bytes]:
    """I file del pacchetto, se è proprio quello: l'impronta giusta, e dentro solo i file che la funzione dichiara."""
    if len(dati) > MASSIMO or hashlib.sha256(dati).hexdigest() != impronta:
        log.warning("Pacchetto «%s» rifiutato: l'impronta non è quella giusta", quale)
        raise Problema("quello che è arrivato non è il pacchetto giusto, quindi non l'ho usato")
    suoi, fuori = set(file_di(quale)), {}
    try:
        with zipfile.ZipFile(io.BytesIO(dati)) as z:
            for voce in z.infolist():
                if voce.filename not in suoi or voce.file_size > MASSIMO:
                    raise ValueError(voce.filename)
                fuori[voce.filename] = z.read(voce)
    except (zipfile.BadZipFile, ValueError, OSError) as e:
        log.warning("Pacchetto «%s» rifiutato: %s", quale, e)
        raise Problema("quello che è arrivato non è il pacchetto giusto, quindi non l'ho usato") from e
    if set(fuori) != suoi:
        raise Problema("il pacchetto arrivato è incompleto, quindi non l'ho usato")
    return fuori


def _posa(quale: str, file: dict[str, bytes]):
    """I file al loro posto, tutti o nessuno."""
    for nome, dati in file.items():
        if nome.endswith(".py"):
            compile(dati, nome, "exec")  # un modulo che non si legge non entra
    messi = []
    try:
        for nome, dati in file.items():
            f = BASE / nome
            if f.is_file() and f.read_bytes() == dati:
                continue
            c_era = f.read_bytes() if f.is_file() else None
            nuovo = f.with_name(f.name + ".nuovo")
            nuovo.write_bytes(dati)
            os.replace(nuovo, f)
            messi.append((f, c_era))
    except OSError as e:
        _ritira(messi)
        raise Problema("non riesco a scrivere nella mia cartella") from e
    return messi


def _ritira(messi: list):
    for f, c_era in messi:
        try:
            f.unlink(missing_ok=True) if c_era is None else f.write_bytes(c_era)
        except OSError:
            pass


def _aggancia(quale: str):
    """Da adesso chi nominava i moduli assenti parla con quelli veri."""
    nomi = [m for m in PACCHETTI[quale]["py"] if isinstance(sys.modules.get(f"{__package__}.{m}"), Assente)]
    tolti = {m: sys.modules.pop(f"{__package__}.{m}") for m in nomi}
    importlib.invalidate_caches()
    try:
        veri = {m: importlib.import_module(f"{__package__}.{m}") for m in nomi}
    except Exception:
        pacchetto = sys.modules[__package__]
        for m, assente in tolti.items():  # si torna com'era
            sys.modules[f"{__package__}.{m}"] = assente
            setattr(pacchetto, m, assente)
        raise
    for m, vero in veri.items():
        for assente in _assenti.pop(m, []):
            for nome, valore in (assente.__dict__.get("_messi") or {}).items():
                setattr(vero, nome, valore)
            assente._vero = vero


def prendi(quale: str) -> str:
    """Porta qui la funzione e la aggancia (blocca per qualche secondo se va scaricata: fuori dal ciclo principale). Restituisce da dove
    l'ha presa: «ripiano», «rete», o "" se c'era già. Se non si può: Problema."""
    if quale not in PACCHETTI:
        raise Problema("quella funzione non la conosco")
    with _serratura:
        if not manca(quale):
            return ""
        da_qui = in_casa(quale)
        file = {f: ((RIPIANO / quale / f) if (RIPIANO / quale / f).is_file() else BASE / f).read_bytes() for f in file_di(quale)} if da_qui else _scarica(quale)
        messi = []
        try:
            messi = _posa(quale, file)
            _aggancia(quale)
        except Problema:
            raise
        except Exception as e:  # noqa: BLE001 - il pacchetto c'è ma qui non funziona: si torna com'era
            _ritira(messi)
            log.exception("Funzione «%s» non agganciata", quale)
            raise Problema("qui non riesce a partire, quindi l'ho rimessa via com'era") from e
        finally:
            guarda()
        if not da_qui:  # (dal ripiano torna com'era, e resta segnato quello che c'era scritto)
            _segna(quale, file)
        else:  # adesso è al suo posto: sul ripiano non serve più
            shutil.rmtree(RIPIANO / quale, ignore_errors=True)
        log.info("Funzione «%s» presa dal magazzino (%s, %s file)", quale, "ripiano" if da_qui else "rete", len(file))
        return "ripiano" if da_qui else "rete"


def va_riletta(quale: str) -> bool:
    """La finestra ha già caricato il vuoto al posto dei suoi file."""
    return bool(SUBITO & set(PACCHETTI.get(quale, {}).get("web", ())))


def togli(quale: str) -> bool:
    """Dalla cartella di Morgana al ripiano (a Morgana spenta: i moduli già caricati restano in memoria fino alla prossima apertura)."""
    if quale not in PACCHETTI or manca(quale):
        return False
    with _serratura:
        restano = _di_altri(quale)
        for f in file_di(quale):
            if (BASE / f).is_file():
                (RIPIANO / quale / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(BASE / f, RIPIANO / quale / f)
        for f in file_di(quale):
            if f not in restano:
                (BASE / f).unlink(missing_ok=True)
        guarda()
    return True


# --- Tenerle uguali alla base ---------------------------------------------------------------------------------------------------------------
def _registro() -> Path:
    from . import config

    return config.DATI / "pacchetti.json"  # {id: {"quando", "file": {nome: impronta}}}: come erano quando sono arrivate


def _impronte(file: dict[str, bytes]) -> dict[str, str]:
    return {n: hashlib.sha256(b).hexdigest() for n, b in file.items()}


def _letto() -> dict:
    try:
        d = json.loads(_registro().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _segna(quale: str, file: dict[str, bytes]):
    try:
        f = _registro()
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({**_letto(), quale: {"quando": time.time(), "file": _impronte(file)}}, indent=1), encoding="utf-8")
    except OSError as e:
        log.info("Pacchetto «%s» non segnato: %s", quale, e)


def da_rinnovare(tutte: bool = False) -> list[str]:
    """Quelle prese in rete e rimaste indietro: la base è stata aggiornata e il magazzino ne ha una versione nuova. Una toccata a mano da
    chi la usa non si sovrascrive. `tutte`: anche quelle che c'erano prima del magazzino (una Morgana che si aggiorna dal pacchetto)."""
    fuori, segnate = [], _letto()
    for k in PACCHETTI:
        nuovo, prima = scheda(k).get("contenuto") or {}, (segnate.get(k) or {}).get("file") or {}
        if manca(k) or not nuovo or not (prima or tutte):
            continue
        adesso = _impronte({f: (BASE / f).read_bytes() for f in file_di(k) if (BASE / f).is_file()})
        if adesso != nuovo and (tutte and not prima or adesso == prima):
            fuori.append(k)
    return fuori


def rinnova(quale: str):
    """I file nuovi al posto dei vecchi: valgono dalla prossima apertura."""
    with _serratura:
        file = _scarica(quale)
        _posa(quale, file)
        _segna(quale, file)
    log.info("Funzione «%s» rinnovata", quale)


def chiudi_pacchetto(file: dict[str, bytes]) -> bytes:
    """Lo stesso contenuto dà sempre lo stesso pacchetto: la sua impronta cambia solo se cambia qualcosa."""
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for nome in sorted(file):
            voce = zipfile.ZipInfo(nome, (2020, 1, 1, 0, 0, 0))
            voce.compress_type, voce.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            z.writestr(voce, file[nome])
    return b.getvalue()
