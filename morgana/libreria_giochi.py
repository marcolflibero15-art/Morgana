"""La libreria dei giochi: quelli installati, con la copertina, quanto ci hai giocato e quando, e il quaderno di ognuno
(la tua build, a che punto sei, cosa ti ha risposto Morgana).

Tutto si legge dal PC: le copertine e le ore sono quelle che Steam ha già scaricato, per i giochi di Epic e Riot si usa
l'icona del programma. Le partite le conta Morgana da quando c'è (giochi_attivi le dice quale gioco è aperto). Niente
esce dal computer.
"""
import json
import logging
import os
import re
import threading
import time
from pathlib import Path

from . import config

log = logging.getLogger("morgana.libreria")

QUADERNI = config.DATI / "giochi"       # lo stesso posto delle schede dei giochi (partita.py)
SESSIONI = QUADERNI / "partite.json"    # {gioco: {"volte", "secondi", "ultima"}}
PAUSA = 15 * 60                         # chiuso e riaperto entro un quarto d'ora: è la stessa volta
MASSIMO_RISPOSTE, MASSIMO_NOTE = 40, 12
_serratura = threading.RLock()
_adesso = {"gioco": "", "dal": 0.0, "visto": 0.0, "sparito": 0.0}
SPARITO = 20                            # secondi senza vederlo prima di dire che è chiuso (Alt+Tab, un caricamento)
_steam = {"quando": 0.0, "dati": {}, "cartella": None}


def chiave(gioco: str) -> str:
    return re.sub(r"[^\w]+", "_", (gioco or "").lower()).strip("_")[:60]


def _leggi(percorso: Path, vuoto):
    try:
        d = json.loads(percorso.read_text(encoding="utf-8"))
        return d if isinstance(d, type(vuoto)) else vuoto
    except (OSError, ValueError):
        return vuoto


def _scrivi(percorso: Path, dati):
    percorso.parent.mkdir(parents=True, exist_ok=True)
    provvisorio = percorso.with_suffix(".tmp")
    provvisorio.write_text(json.dumps(dati, ensure_ascii=False, indent=1), encoding="utf-8")
    provvisorio.replace(percorso)


# --- Le partite: quante volte, per quanto, quando ------------------------------------------------------------------------
def segna(gioco: str) -> str:
    """La chiama giochi_attivi ogni pochi secondi con il gioco aperto («» = nessuno). Restituisce «aperto», «chiuso» o
    «» quando non è cambiato niente."""
    adesso = time.time()
    with _serratura:
        prima = _adesso["gioco"]
        if gioco:
            _adesso["sparito"] = 0.0
            tutte = None
            if gioco != prima:
                tutte = _leggi(SESSIONI, {})
                s = tutte.setdefault(gioco, {"volte": 0, "secondi": 0, "ultima": 0})
                if adesso - s["ultima"] > PAUSA:
                    s["volte"] += 1
                _adesso.update(gioco=gioco, dal=adesso, visto=adesso)
                s["ultima"] = int(adesso)
            elif adesso - _adesso["visto"] >= 60:  # una volta al minuto si scrive quanto è passato
                tutte = _leggi(SESSIONI, {})
                s = tutte.setdefault(gioco, {"volte": 1, "secondi": 0, "ultima": 0})
                s["secondi"] += int(min(adesso - _adesso["visto"], 300))  # (il PC in sospensione non conta)
                s["ultima"] = int(adesso)
                _adesso["visto"] = adesso
            if tutte is not None:
                _scrivi(SESSIONI, tutte)
            return "aperto" if gioco != prima else ""
        if prima:
            _adesso["sparito"] = _adesso["sparito"] or adesso
            if adesso - _adesso["sparito"] < SPARITO:
                return ""
            _adesso.update(gioco="", dal=0.0, visto=0.0, sparito=0.0)
            return "chiuso"
        return ""


def in_corso() -> tuple[str, float]:
    """(il gioco aperto adesso, da quanti secondi)."""
    return _adesso["gioco"], time.time() - _adesso["dal"] if _adesso["gioco"] else 0.0


# --- Il quaderno di un gioco ------------------------------------------------------------------------------------------------
def _quaderno_file(gioco: str) -> Path:
    return QUADERNI / f"{chiave(gioco) or 'gioco'}.json"


def quaderno(gioco: str) -> dict:
    q = _leggi(_quaderno_file(gioco), {})
    return {"gioco": gioco, "note": [], "risposte": [], "anticipazioni": False, **q}


def _uguali(a: str, b: str) -> bool:
    import difflib

    a, b = a.lower().strip(" ."), b.lower().strip(" .")
    return a == b or a in b or b in a or difflib.SequenceMatcher(None, a, b).ratio() > 0.8


def annota(gioco: str, nota: str) -> bool:
    """Una cosa sua in quel gioco («build evocatore, atto 3»): la nuova prende il posto di quella che dice lo stesso."""
    nota = re.sub(r"\s+", " ", nota or "").strip(" .-")[:140]
    if len(nota) < 4:
        return False
    with _serratura:
        q = quaderno(gioco)
        q["note"] = [n for n in q["note"] if not _uguali(n["testo"], nota)][-(MASSIMO_NOTE - 1):]
        q["note"].append({"testo": nota, "quando": int(time.time())})
        _scrivi(_quaderno_file(gioco), q)
    return True


def togli_nota(gioco: str, testo: str) -> bool:
    with _serratura:
        q = quaderno(gioco)
        restano = [n for n in q["note"] if n["testo"] != testo]
        if len(restano) == len(q["note"]):
            return False
        q["note"] = restano
        _scrivi(_quaderno_file(gioco), q)
    return True


def anticipazioni(gioco: str, si: bool):
    """Se in quel gioco vuole sapere anche la storia (di serie no: niente anticipazioni)."""
    with _serratura:
        q = quaderno(gioco)
        q["anticipazioni"] = bool(si)
        _scrivi(_quaderno_file(gioco), q)


def ricorda_risposta(gioco: str, domanda: str, risposta: str, consiglio: str = "", fonti=()):
    with _serratura:
        q = quaderno(gioco)
        q["risposte"] = (q["risposte"] + [{"domanda": domanda[:160], "risposta": risposta[:400], "consiglio": consiglio[:90],
                                           "fonti": list(fonti)[:3], "quando": int(time.time())}])[-MASSIMO_RISPOSTE:]
        _scrivi(_quaderno_file(gioco), q)


def gia_risposto(gioco: str, domanda: str, giorni: int = 30) -> dict | None:
    """La stessa domanda, già cercata da poco: si risponde subito, senza rifare la ricerca."""
    parole = set(re.findall(r"\w{3,}", domanda.lower()))
    if len(parole) < 2:
        return None
    for r in reversed(quaderno(gioco)["risposte"]):
        sue = set(re.findall(r"\w{3,}", r["domanda"].lower()))
        if r.get("fonti") and time.time() - r["quando"] < giorni * 86400 and sue and len(parole & sue) / len(parole | sue) > 0.85:
            return r
    return None


# --- Cosa sa Steam (ore, ultima volta, copertine): file suoi, solo letti ------------------------------------------------------
def _cartella_steam() -> Path | None:
    if _steam["cartella"] is None:
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as c:
                _steam["cartella"] = Path(winreg.QueryValueEx(c, "SteamPath")[0])
        except (OSError, ImportError):
            _steam["cartella"] = Path()
    return _steam["cartella"] if str(_steam["cartella"]) not in ("", ".") else None


def leggi_ore(testo: str) -> dict:
    """Dal file di Steam (localconfig.vdf): {id del gioco: {"minuti", "ultima"}}."""
    fuori = {}
    for m in re.finditer(r'"(\d{2,8})"\s*\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}', testo):
        corpo = m.group(2)
        minuti, ultima = re.search(r'"Playtime"\s+"(\d+)"', corpo), re.search(r'"LastPlayed"\s+"(\d+)"', corpo)
        if minuti or ultima:
            fuori[m.group(1)] = {"minuti": int(minuti.group(1)) if minuti else 0, "ultima": int(ultima.group(1)) if ultima else 0}
    return fuori


def _ore_steam() -> dict:
    if time.time() - _steam["quando"] > 300:
        dati, radice = {}, _cartella_steam()
        for f in (radice / "userdata").glob("*/config/localconfig.vdf") if radice else ():
            try:
                for k, v in leggi_ore(f.read_text(encoding="utf-8", errors="replace")).items():
                    if v["ultima"] >= dati.get(k, {"ultima": -1})["ultima"]:
                        dati[k] = v
            except OSError:
                continue
        _steam.update(quando=time.time(), dati=dati)
    return _steam["dati"]


IMMAGINI = {"copertina": ("library_600x900.jpg", "library_capsule.jpg", "header.jpg", "library_header.jpg"),
            "sfondo": ("library_hero.jpg", "library_header.jpg", "header.jpg"), "scritta": ("logo.png",)}


def immagine_steam(ident: str, cosa: str) -> Path | None:
    """La copertina (o lo sfondo, o il titolo disegnato) di un gioco, dalla cartella di Steam."""
    radice = _cartella_steam()
    if not radice or not str(ident).isdigit() or cosa not in IMMAGINI:
        return None
    base = radice / "appcache" / "librarycache"
    cartella = base / str(ident)
    for nome in IMMAGINI[cosa]:
        for f in ([cartella / nome, *cartella.glob(f"*/{nome}")] if cartella.is_dir() else []) + [base / f"{ident}_{nome}"]:
            if f.is_file() and f.stat().st_size > 1500:
                return f
    return None


# --- Le icone dei giochi che non stanno su Steam -----------------------------------------------------------------------------
def _programma_di(cartella: str) -> Path | None:
    """Il programma del gioco: il più grande in cima alla sua cartella (non i programmi di servizio)."""
    base = Path(cartella)
    if not cartella or not base.is_dir():
        return None
    servizio = re.compile(r"unins|crash|setup|redist|launcher|helper|report|install|easyanticheat|battleye", re.I)
    trovati = []
    for f in list(base.glob("*.exe")) + list(base.glob("*/*.exe")) + list(base.glob("*/Binaries/Win64/*.exe")):
        try:
            if not servizio.search(f.name):
                trovati.append((f.stat().st_size, f))
        except OSError:
            continue
    return max(trovati)[1] if trovati else None


def icona_programma(percorso: Path, lato: int = 256):
    """L'icona di un programma come immagine (o None)."""
    import ctypes
    from ctypes import wintypes

    from PIL import Image

    from .mirino import BITMAPINFOHEADER, _gdi, _u32

    _u32.PrivateExtractIconsW.argtypes = [wintypes.LPCWSTR, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                          ctypes.POINTER(wintypes.HICON), ctypes.POINTER(wintypes.UINT), wintypes.UINT, wintypes.UINT]
    _u32.DrawIconEx.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.HICON, ctypes.c_int, ctypes.c_int, wintypes.UINT,
                                wintypes.HBRUSH, wintypes.UINT]
    _u32.DestroyIcon.argtypes = [wintypes.HICON]
    icona, ident = wintypes.HICON(), wintypes.UINT()
    if _u32.PrivateExtractIconsW(str(percorso), 0, lato, lato, ctypes.byref(icona), ctypes.byref(ident), 1, 0) < 1 or not icona:
        return None
    schermo = _u32.GetDC(None)
    dc = _gdi.CreateCompatibleDC(schermo)
    info = BITMAPINFOHEADER()
    info.biSize, info.biWidth, info.biHeight, info.biPlanes, info.biBitCount = ctypes.sizeof(BITMAPINFOHEADER), lato, -lato, 1, 32
    bit = ctypes.c_void_p()
    bmp = _gdi.CreateDIBSection(dc, ctypes.byref(info), 0, ctypes.byref(bit), None, 0)
    vecchia = _gdi.SelectObject(dc, bmp)
    try:
        _u32.DrawIconEx(dc, 0, 0, icona, lato, lato, 0, None, 3)
        im = Image.frombuffer("RGBA", (lato, lato), ctypes.string_at(bit, lato * lato * 4), "raw", "BGRA", 0, 1).copy()
        if not im.getchannel("A").getbbox():  # le icone vecchie non hanno la trasparenza
            im.putalpha(255)
        return im if im.getbbox() else None
    finally:
        _gdi.SelectObject(dc, vecchia)
        _gdi.DeleteObject(bmp)
        _gdi.DeleteDC(dc)
        _u32.ReleaseDC(None, schermo)
        _u32.DestroyIcon(icona)


def icona(gioco: str) -> Path | None:
    """L'icona di un gioco senza copertina, ritagliata una volta e tenuta da parte."""
    fatta = QUADERNI / "icone" / f"{chiave(gioco)}.png"
    if fatta.is_file():
        return fatta
    try:
        cartella = next((g["cartella"] for g in elenco() if g["nome"] == gioco), "")
        programma = _programma_di(cartella)
        im = icona_programma(programma) if programma else None
        if im is None:
            return None
        fatta.parent.mkdir(parents=True, exist_ok=True)
        im.save(fatta)
        return fatta
    except Exception as e:  # noqa: BLE001 - senza icona resta la copertina disegnata dalla pagina
        log.info("Icona di %s non trovata: %s", gioco, e)
        return None


# --- L'elenco -----------------------------------------------------------------------------------------------------------------
NON_GIOCHI = re.compile(r"obs studio|3dmark|wallpaper engine|blender|soundpad|benchmark|\bsdk\b|editor|\btool", re.I)


def elenco() -> list[dict]:
    """I giochi installati, dall'ultimo giocato: nome, da dove si avvia, ore, ultima volta, volte, note."""
    from . import computer

    ore, partite = _ore_steam(), _leggi(SESSIONI, {})
    aperto, da = in_corso()
    trovati, visti = [], set()
    installati = list(computer.giochi())
    lol = computer.trova_app("League of Legends", preciso=True)
    if lol:
        installati.append({"Name": lol["Name"], "AppID": lol["AppID"], "Cartella": _cartella_riot()})
    for g in installati:
        nome = g["Name"]
        if NON_GIOCHI.search(nome) or nome.lower() in visti:
            continue
        visti.add(nome.lower())
        ident = re.search(r"steam://rungameid/(\d+)", g["AppID"])
        ident = ident.group(1) if ident else ""
        s, p = ore.get(ident, {}), partite.get(nome, {})
        q = quaderno(nome)
        minuti = max(s.get("minuti", 0), p.get("secondi", 0) // 60)
        trovati.append({"nome": nome, "ident": ident, "cartella": g.get("Cartella") or "",
                        "da": "Steam" if ident else "Epic Games" if g["AppID"].startswith("com.epicgames") else "Riot",
                        "minuti": minuti, "ultima": max(s.get("ultima", 0), p.get("ultima", 0)), "volte": p.get("volte", 0),
                        "copertina": bool(ident and immagine_steam(ident, "copertina")),
                        "sfondo": bool(ident and immagine_steam(ident, "sfondo")),
                        "scritta": bool(ident and immagine_steam(ident, "scritta")),
                        "note": [n["testo"] for n in q["note"]][::-1], "domande": len(q["risposte"]),
                        "aperto": nome == aperto, "da_minuti": int(da // 60) if nome == aperto else 0})
    trovati.sort(key=lambda g: (not g["aperto"], -g["ultima"], g["nome"].lower()))
    return trovati


def _cartella_riot() -> str:
    for disco in "CDEF":
        c = Path(f"{disco}:\\Riot Games\\League of Legends")
        if c.is_dir():
            return str(c)
    return ""


def proposta() -> dict | None:
    """«A cosa gioco?»: uno che gli piace (ore) ma che non apre da un po'; se no il meno giocato."""
    import random

    tutti = [g for g in elenco() if not g["aperto"]]
    if not tutti:
        return None
    adesso = time.time()
    lasciati = [g for g in tutti if g["minuti"] > 60 and adesso - g["ultima"] > 7 * 86400]
    nuovi = [g for g in tutti if g["minuti"] <= 60]
    return random.choice(lasciati[:6] or nuovi or tutti)


def quanto_fa(ts: float) -> str:
    if not ts:
        return "mai giocato"
    giorni = int((time.time() - ts) // 86400)
    return ("oggi" if giorni < 1 else "ieri" if giorni == 1 else f"{giorni} giorni fa" if giorni < 31 else
            f"{giorni // 30} mes{'e' if giorni // 30 == 1 else 'i'} fa" if giorni < 365 else "più di un anno fa")


def riassunto() -> str:
    """Per il cervello: i giochi e quello che sa di ognuno, in poche righe."""
    righe = []
    for g in elenco()[:25]:
        note = f"; appunti: {'; '.join(g['note'][:3])}" if g["note"] else ""
        righe.append(f"- {g['nome']} ({g['da']}): {g['minuti'] // 60} ore, ultima volta {quanto_fa(g['ultima'])}"
                     + (", APERTO ADESSO" if g["aperto"] else "") + note)
    return "\n".join(righe) or "Nessun gioco installato trovato."


# --- Le registrazioni (clip) -----------------------------------------------------------------------------------------------------
VIDEO = {".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v"}


def _cartella_nota(codice: str) -> Path | None:
    """Dove sono davvero i Video di Windows (con OneDrive non sono in C:\\Users\\nome\\Videos)."""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as c:
            return Path(os.path.expandvars(winreg.QueryValueEx(c, codice)[0]))
    except (OSError, ImportError):
        return None


def cartelle_video() -> list[Path]:
    """Dove finiscono le registrazioni: Video, le catture di Windows, la cartella scelta in OBS, quelle di NVIDIA e Steam."""
    trovate = [_cartella_nota("My Video"), _cartella_nota("{EDC0FE71-98D8-4F4A-B920-C8DC133CB165}"), Path.home() / "Videos"]
    for ini in (Path(os.environ.get("APPDATA", "")) / "obs-studio" / "basic" / "profiles").glob("*/basic.ini"):
        try:
            for m in re.finditer(r"^(?:FilePath|RecFilePath)=(.+)$", ini.read_text(encoding="utf-8-sig", errors="replace"), re.M):
                trovate.append(Path(m.group(1).strip().replace("\\\\", "\\")))
        except OSError:
            continue
    uniche = []
    for c in trovate:
        if c and c.is_dir() and c.resolve() not in uniche:
            uniche.append(c.resolve())
    return [c for c in uniche if not any(c != a and a in c.parents for a in uniche)]


def clip(gioco: str = "", quante: int = 1) -> list[Path]:
    """Le ultime registrazioni (di quel gioco, se il nome del file o della cartella lo dice)."""
    trovate, visti = [], 0
    for base in cartelle_video():
        for cartella, sotto, file in os.walk(base):
            if len(Path(cartella).relative_to(base).parts) >= 3:
                sotto[:] = []
            for f in file:
                visti += 1
                p = Path(cartella) / f
                if p.suffix.lower() in VIDEO and "(montato)" not in p.stem:
                    try:
                        st = p.stat()
                        if st.st_size > 100_000:
                            trovate.append((st.st_mtime, p))
                    except OSError:
                        continue
            if visti > 6000:
                break
    if gioco:
        k = re.sub(r"\W+", "", gioco.lower())
        trovate = [t for t in trovate if k and k in re.sub(r"\W+", "", f"{t[1].parent.name}{t[1].stem}".lower())]
    return [p for _, p in sorted(trovate, reverse=True)[:quante]]
