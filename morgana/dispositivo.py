"""Su che computer gira questa Morgana, e cosa c'è sopra.

Ogni Morgana sta su un computer diverso: chi ha una scheda video grande e chi nessuna, chi ha AutoCAD e chi solo il blocco
note, chi un portatile con poca memoria. Qui si guarda cosa c'è davvero, senza dare niente per scontato: processore, memoria,
scheda video di qualunque marca, programmi con cui aprire i risultati, stampanti, webcam, cervelli sul PC e telefono
collegato. Lo usano le funzioni che Morgana impara (capacita.py) per scegliere il formato giusto e il dettaglio giusto, e per
accorgersi quando il computer cambia e vale la pena di rifarle meglio.

Un controllo che si rompe vale «non lo so»: il resto va avanti. Tutto resta su questo PC: ai cervelli online va solo una
descrizione generica (quanta memoria, che genere di scheda video, con quali programmi si aprono i file), mai nomi, percorsi
o numeri di serie.
"""
import ctypes
import hashlib
import importlib.util
import json
import logging
import os
import re
import shutil
import sys
import threading
import time
from pathlib import Path

from . import config

log = logging.getLogger("morgana.dispositivo")
OGNI = 6 * 3600  # ogni quanto si riguarda (e quando lo si chiede)
FORZE = {"debole": "poco potente", "medio": "normale", "forte": "potente"}
# quanto spingersi: dove si può di più, il risultato è più bello; dove si può di meno, arriva lo stesso e non blocca il PC
QUALITA = {"debole": {"dpi": 110, "lato": 1500, "dettaglio": 0.65, "pezzi": 32, "attesa": 2.5},
           "medio": {"dpi": 150, "lato": 2200, "dettaglio": 1.0, "pezzi": 48, "attesa": 1.5},
           "forte": {"dpi": 220, "lato": 3600, "dettaglio": 1.5, "pezzi": 48, "attesa": 1.0}}  # il banco degli ologrammi ne tiene 48
# i programmi che dicono cosa farsene di un risultato: (nome, come si chiama tra quelli installati, a cosa serve, formati)
PROGRAMMI = (
    ("Excel", r"^excel(\.exe)?$|^microsoft excel", "tabelle", ".xlsx .csv"),
    ("Word", r"^word$|^winword\.exe$|^microsoft word", "documenti", ".docx"),
    ("PowerPoint", r"^powerpoint$|^powerpnt\.exe$|^microsoft powerpoint", "presentazioni", ".pptx"),
    ("LibreOffice", r"^libreoffice", "tabelle e documenti", ".xlsx .docx .pptx .csv"),
    ("OnlyOffice", r"^onlyoffice", "tabelle e documenti", ".xlsx .docx .pptx"),
    ("WPS Office", r"^wps office", "tabelle e documenti", ".xlsx .docx .pptx"),
    ("AutoCAD", r"^autocad\b", "disegno tecnico", ".dxf"),
    ("DraftSight", r"^draftsight", "disegno tecnico", ".dxf"),
    ("LibreCAD", r"^librecad", "disegno tecnico", ".dxf"),
    ("QCAD", r"^qcad", "disegno tecnico", ".dxf"),
    ("NanoCAD", r"^nanocad", "disegno tecnico", ".dxf"),
    ("BricsCAD", r"^bricscad", "disegno tecnico", ".dxf"),
    ("Revit", r"^(autodesk )?revit\b", "progetti di edifici", ".dxf"),
    ("Archicad", r"^archicad", "progetti di edifici", ".dxf .obj"),
    ("Edificius o PriMus", r"^(edificius|primus|edilus|termus)\b", "progetti e computi", ".dxf .xlsx"),
    ("SketchUp", r"^sketchup", "modelli 3D", ".dxf .stl"),
    ("Rhino", r"^rhino(ceros)?\b", "modelli 3D", ".dxf .stl .obj"),
    ("SolidWorks", r"^solidworks", "pezzi meccanici", ".dxf .stl"),
    ("Fusion", r"^(autodesk )?fusion( 360)?\b", "pezzi meccanici", ".dxf .stl .obj"),
    ("Inventor", r"^autodesk inventor", "pezzi meccanici", ".dxf .stl"),
    ("FreeCAD", r"^freecad", "pezzi meccanici", ".dxf .stl .obj"),
    ("OpenSCAD", r"^openscad", "pezzi con le misure esatte", ".stl"),
    ("Blender", r"^blender\b", "modelli 3D", ".stl .obj"),
    ("MeshLab", r"^meshlab", "modelli 3D", ".stl .obj"),
    ("Cura", r"^(ultimaker )?cura\b|^ultimaker cura", "stampa 3D", ".stl .obj"),
    ("PrusaSlicer", r"^prusaslicer|^prusa3d", "stampa 3D", ".stl .obj"),
    ("Bambu Studio", r"^bambu studio", "stampa 3D", ".stl .obj"),
    ("OrcaSlicer", r"^orca ?slicer", "stampa 3D", ".stl .obj"),
    ("Creality Print", r"^creality", "stampa 3D", ".stl .obj"),
    ("VS Code", r"^(microsoft )?visual studio code\b|^vscodium|^cursor\b", "programmare", ".py .js .html .css .json .md"),
    ("Visual Studio", r"^visual studio (community|professional|enterprise|20\d\d)", "programmare", ".cs .cpp .h"),
    ("PyCharm", r"^pycharm|^jetbrains pycharm", "programmare in Python", ".py"),
    ("IntelliJ", r"^intellij", "programmare in Java", ".java .kt"),
    ("Android Studio", r"^android studio", "app Android", ".kt .java .xml"),
    ("Eclipse", r"^eclipse\b", "programmare in Java", ".java"),
    ("Arduino", r"^arduino", "schede elettroniche", ".ino"),
    ("Notepad++", r"^notepad\+\+", "testi e codice", ".txt .csv .json .xml"),
    ("MATLAB", r"^matlab\b", "calcolo", ".m .csv"),
    ("Octave", r"^(gnu )?octave", "calcolo", ".m .csv"),
    ("R", r"^rstudio|^r for windows", "statistica", ".r .csv"),
    ("SPSS", r"^ibm spss", "statistica", ".csv .xlsx"),
    ("JASP", r"^jasp\b|^jamovi", "statistica", ".csv"),
    ("ChemDraw", r"^chemdraw|^chemoffice", "molecole", ".mol .sdf"),
    ("Avogadro", r"^avogadro", "molecole", ".mol .sdf .xyz"),
    ("PyMOL", r"^pymol", "molecole", ".mol .sdf"),
    ("QGIS", r"^qgis", "mappe", ".dxf .csv"),
    ("ArcGIS", r"^arcgis", "mappe", ".dxf .csv"),
    ("Photoshop", r"^adobe photoshop", "immagini", ".png .jpg"),
    ("Illustrator", r"^adobe illustrator", "disegni", ".svg .pdf"),
    ("GIMP", r"^gimp\b|^gnu image", "immagini", ".png .jpg"),
    ("Inkscape", r"^inkscape", "disegni", ".svg"),
    ("Affinity", r"^affinity", "disegni e immagini", ".svg .png .pdf"),
    ("Krita", r"^krita", "disegni", ".png"),
    ("LaTeX", r"^miktex|^texstudio|^texmaker|^tex live", "testi scientifici", ".tex"),
    ("Obsidian", r"^obsidian", "appunti", ".md"),
    ("Anki", r"^anki\b", "ripassare", ".csv .txt"),
    ("Acrobat", r"^adobe acrobat", "PDF", ".pdf"),
)
# librerie di calcolo in più: non servono per partire, ma se ci sono i programmi che Morgana scrive le possono usare
LIBRERIE_IN_PIU = {"scipy": "calcolo scientifico", "sklearn": "imparare dai dati", "cv2": "analisi delle immagini", "skimage": "analisi delle immagini",
                   "shapely": "geometria piana", "networkx": "reti e percorsi", "ezdxf": "disegni .dxf", "trimesh": "modelli 3D",
                   "rdkit": "chimica", "pypdf": "leggere i PDF", "lxml": "XML e SVG", "statsmodels": "statistica", "pint": "unità di misura"}
FORMATI = (".xlsx", ".docx", ".pptx", ".pdf", ".csv", ".dxf", ".stl", ".obj", ".mol", ".ino", ".tex")
_VIDEO_FINTI = re.compile(r"microsoft (basic|remote|hyper)|virtual|parsec|displaylink|mirror|\bidd\b|spacedesk|citrix|vmware|vbox|teamviewer|"
                          r"\brdp\b|^meta ", re.I)
_STAMPANTI_FINTE = re.compile(r"pdf|xps|onenote|fax|anydesk|teamviewer|send to|invia a", re.I)
_visto: dict = {}
_lucchetto = threading.Lock()


# --- Guardare (ogni pezzo da solo: se uno non risponde gli altri ci sono lo stesso) ----------------------------------------
def _prova(funzione, senza):
    try:
        return funzione()
    except Exception as e:  # noqa: BLE001
        log.debug("Non riesco a guardare %s: %s", getattr(funzione, "__name__", "?"), e)
        return senza


def _chiave(radice, percorso: str):
    import winreg

    return winreg.OpenKey(radice, percorso, 0, winreg.KEY_READ)


def _figlie(radice, percorso: str) -> list[str]:
    import winreg

    try:
        with _chiave(radice, percorso) as k:
            return [winreg.EnumKey(k, i) for i in range(winreg.QueryInfoKey(k)[0])]
    except OSError:
        return []


def _valore(radice, percorso: str, nome: str):
    import winreg

    try:
        with _chiave(radice, percorso) as k:
            return winreg.QueryValueEx(k, nome)[0]
    except OSError:
        return None


def _processore() -> dict:
    import psutil

    nome = ""
    if sys.platform == "win32":
        import winreg

        nome = str(_valore(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString") or "")
    return {"nome": " ".join(nome.split()), "core": psutil.cpu_count(logical=False) or 0, "fili": psutil.cpu_count() or os.cpu_count() or 0}


def _memoria() -> float:
    import psutil

    return round(psutil.virtual_memory().total / 1024 ** 3, 1)


def _integrata(nome: str, gb: float) -> bool:
    """Una scheda dentro il processore: usa la memoria del PC, non ha la sua."""
    n = re.sub(r"\((tm|r)\)", "", nome, flags=re.I)
    if re.search(r"\b(rtx|gtx|quadro|tesla|geforce|titan)\b|\bradeon (rx|pro)\b|\barc\b.*\b[ab]\d{3}", n, re.I):
        return False
    return bool(re.search(r"\bintel\b|adreno|radeon( vega \d+)? graphics|radeon \d{3}m\b", n, re.I)) or gb < 1.5


def _schede_video() -> list[dict]:
    """Quelle accese adesso, di qualunque marca, con la loro memoria."""
    if sys.platform != "win32":
        return []
    import winreg

    base, trovate = winreg.HKEY_LOCAL_MACHINE, {}
    try:
        with _chiave(base, r"HARDWARE\DEVICEMAP\VIDEO") as k:
            percorsi = [str(winreg.EnumValue(k, i)[1]) for i in range(winreg.QueryInfoKey(k)[1])]
    except OSError:
        percorsi = []
    percorsi = [p.split("\\Machine\\", 1)[-1] for p in percorsi if "\\Machine\\" in p]
    if not percorsi:
        classe = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        percorsi = [f"{classe}\\{f}" for f in _figlie(base, classe) if f.isdigit()]
    for p in percorsi:
        nome = _valore(base, p, "DriverDesc") or _valore(base, p, "HardwareInformation.AdapterString")
        if isinstance(nome, bytes):
            nome = nome.decode("utf-16-le", "ignore")
        nome = str(nome or "").strip("\0 ")
        if not nome or _VIDEO_FINTI.search(nome):
            continue
        memoria = _valore(base, p, "HardwareInformation.qwMemorySize") or _valore(base, p, "HardwareInformation.MemorySize") or 0
        if isinstance(memoria, bytes):
            memoria = int.from_bytes(memoria[:8], "little")
        gb = round(int(memoria) / 1024 ** 3, 1)
        trovate[nome] = max(gb, trovate.get(nome, 0))
    return sorted(({"nome": n, "gb": 0.0 if _integrata(n, gb) else gb, "integrata": _integrata(n, gb)} for n, gb in trovate.items()),
                  key=lambda s: -s["gb"])


def _schede_nvidia() -> list[dict]:
    """La riserva, se il registro non dice quanta memoria ha."""
    from . import sistema

    return [{"nome": g["nome"], "gb": round(g["memoria_totale_mb"] / 1024, 1), "integrata": False} for g in sistema._gpu()]


def _disco() -> float:
    cartella = config.DATI if config.DATI.exists() else Path.home()
    return round(shutil.disk_usage(cartella).free / 1024 ** 3)


def finestra_sulla_potente() -> bool:
    """La finestra di Morgana va disegnata dalla scheda video potente? Con lo schermo attaccato alla scheda madre Windows usa quella
    piccola del processore: gli ologrammi andavano a scatti con una scheda grande ferma lì accanto. Non sui portatili (batteria)
    e non se la scheda grande è già piena con la voce del PC."""
    try:
        schede = _schede_video()
        grandi = [s for s in schede if not s["integrata"]]
        if _portatile() or not grandi or len(grandi) == len(schede):
            return False
        from . import voce

        return grandi[0]["gb"] >= (6 if voce.qwen_installata() else 4)
    except Exception as e:  # noqa: BLE001 - non si sa: decide Windows, come prima
        log.info("Schede video non lette: %s", e)
        return False


def _portatile() -> bool:
    import psutil

    return psutil.sensors_battery() is not None


def _schermi() -> int:
    return int(ctypes.windll.user32.GetSystemMetrics(80)) if sys.platform == "win32" else 0


def _webcam() -> bool:
    """Una webcam collegata adesso (Windows segna «Linked» solo per quelle presenti)."""
    if sys.platform != "win32":
        return False
    import winreg

    for genere in ("{e5323777-f976-4f5b-9b55-b94699c46e44}", "{65e8773d-8f56-11d0-a3b9-00a0c9223196}"):
        classe = rf"SYSTEM\CurrentControlSet\Control\DeviceClasses\{genere}"
        for uno in _figlie(winreg.HKEY_LOCAL_MACHINE, classe):
            if "USB#" in uno.upper() or "PCI#" in uno.upper():
                for sotto in _figlie(winreg.HKEY_LOCAL_MACHINE, f"{classe}\\{uno}"):
                    if _valore(winreg.HKEY_LOCAL_MACHINE, f"{classe}\\{uno}\\{sotto}\\Control", "Linked"):
                        return True
    return False


def _stampanti() -> list[str]:
    if sys.platform != "win32":
        return []
    import winreg

    try:
        with _chiave(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows NT\CurrentVersion\Devices") as k:
            nomi = [winreg.EnumValue(k, i)[0] for i in range(winreg.QueryInfoKey(k)[1])]
    except OSError:
        return []
    return [n for n in nomi if not _STAMPANTI_FINTE.search(n)]


def _nomi_installati() -> set[str]:
    """I nomi dei programmi installati, minuscoli (dall'elenco di Windows e dal menu Start)."""
    nomi: set[str] = set()
    if sys.platform != "win32":
        return {Path(p).name.lower() for d in os.environ.get("PATH", "").split(os.pathsep) if d and Path(d).is_dir() for p in os.listdir(d)}
    import winreg

    for radice in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for base in (r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall", r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"):
            nomi.update(str(_valore(radice, f"{base}\\{f}", "DisplayName") or "").strip().lower() for f in _figlie(radice, base))
        nomi.update(f.lower() for f in _figlie(radice, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"))
    for cartella in (os.environ.get("ProgramData"), os.environ.get("APPDATA")):
        menu = Path(cartella or ".") / "Microsoft/Windows/Start Menu/Programs"
        if cartella and menu.is_dir():
            nomi.update(f.stem.lower() for f in menu.rglob("*.lnk"))
    nomi.discard("")
    return nomi


def _programmi() -> list[dict]:
    nomi = _nomi_installati()
    return [{"nome": nome, "per": per, "formati": formati.split()} for nome, regola, per, formati in PROGRAMMI
            if any(re.search(regola, n) for n in nomi)]


def _si_apre_con(estensione: str) -> str:
    """Il programma che si apre con un doppio clic su un file così ('' = nessuno: Windows chiederebbe cosa usare)."""
    if sys.platform != "win32":
        return ""
    chiedi, lunga = ctypes.windll.shlwapi.AssocQueryStringW, ctypes.c_ulong(1024)
    testo = ctypes.create_unicode_buffer(1024)
    if chiedi(0x40, 2, estensione, None, testo, ctypes.byref(lunga)) != 0 or testo.value.lower().endswith("openwith.exe"):  # 2 = l'eseguibile
        import winreg

        scelta = _valore(winreg.HKEY_CURRENT_USER, rf"Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\{estensione}\UserChoice", "ProgId")
        return "un'app di Windows" if str(scelta or "").startswith("AppX") else ""  # quelle dello Store non hanno un eseguibile
    lunga = ctypes.c_ulong(1024)
    return testo.value if chiedi(0x40, 4, estensione, None, testo, ctypes.byref(lunga)) == 0 and testo.value else "un programma"


def _formati() -> dict[str, str]:
    return {e: _prova(lambda e=e: _si_apre_con(e), "") for e in FORMATI}


def _librerie() -> list[str]:
    return [n for n in LIBRERIE_IN_PIU if _prova(lambda n=n: importlib.util.find_spec(n) is not None, False)]


def _cervelli_locali() -> list[dict]:
    """I modelli di Ollama già scaricati, letti dal disco (senza accenderlo): [{"nome", "gb"}] dal più grande."""
    base = Path(os.environ.get("OLLAMA_MODELS") or Path.home() / ".ollama" / "models") / "manifests" / "registry.ollama.ai" / "library"
    trovati = []
    for f in base.glob("*/*") if base.is_dir() else ():
        try:
            strati = json.loads(f.read_text(encoding="utf-8")).get("layers") or []
            trovati.append({"nome": f"{f.parent.name}:{f.name}", "gb": round(sum(int(x.get("size") or 0) for x in strati) / 1024 ** 3, 1)})
        except (OSError, ValueError, AttributeError):
            continue
    return sorted(trovati, key=lambda m: -m["gb"])


def _telefono() -> dict:
    """Il telefono collegato: che tipo è e quanto è potente (lo dice la sua pagina: vedi segna_telefono)."""
    from . import cellulare, memoria, telefono_app

    if not telefono_app.dispositivi():
        return {}
    try:
        detto = json.loads(memoria.leggi("telefono_componenti") or "{}")
    except ValueError:
        detto = {}
    genere = "iPhone" if re.search(r"iphone|ipad", str(detto.get("sistema", "")), re.I) else "Android" if cellulare.info() or detto else "telefono"
    memoria_gb, core = float(detto.get("memoria") or 0), int(detto.get("core") or 0)
    forza = "debole" if (memoria_gb and memoria_gb <= 3) or (core and core <= 4 and genere == "Android") else \
        "forte" if memoria_gb >= 8 and core >= 8 or genere == "iPhone" and core >= 6 else "medio"
    return {"genere": genere, "forza": forza, "app": bool(cellulare.info())}


def segna_telefono(dati: dict) -> bool:
    """Quello che la pagina del telefono dice di sé: memoria, core, scheda grafica, schermo. Niente che dica di chi è."""
    from . import memoria

    pulito = {"sistema": str(dati.get("sistema") or "")[:20], "grafica": str(dati.get("grafica") or "")[:60]}
    for k, massimo in (("memoria", 64), ("core", 64), ("larga", 8000), ("alta", 8000)):
        try:
            pulito[k] = min(massimo, max(0, float(dati.get(k) or 0)))
        except (TypeError, ValueError):
            pulito[k] = 0
    memoria.imposta("telefono_componenti", json.dumps(pulito, ensure_ascii=False))
    if _visto:
        _visto["d"]["telefono"] = _prova(_telefono, {})
    return True


# --- Tutto insieme ----------------------------------------------------------------------------------------------------------
def _calcola_forza(d: dict) -> str:
    """Quello che non si sa non conta contro: un computer sconosciuto vale «normale»."""
    ram, fili = d["ram_gb"], d["processore"].get("fili") or 0
    video = max((s["gb"] for s in d["video"]), default=0)
    if (ram and ram < 7.2) or (fili and fili <= 4 and video < 4):
        return "debole"
    if ram >= 15 and fili >= 8 and (video >= 6 or fili >= 16):
        return "forte"
    return "medio"


def guarda() -> dict:
    """Riguarda adesso tutto il computer (mezzo secondo: da chiamare in un filo a parte)."""
    video = _prova(_schede_video, [])
    if not any(s["gb"] for s in video):
        nvidia = _prova(_schede_nvidia, [])
        video = nvidia + [s for s in video if s["nome"] not in {n["nome"] for n in nvidia}]
    d = {"processore": _prova(_processore, {"nome": "", "core": 0, "fili": 0}), "ram_gb": _prova(_memoria, 0.0), "video": video,
         "disco_libero_gb": _prova(_disco, 0), "portatile": _prova(_portatile, False), "schermi": _prova(_schermi, 0),
         "webcam": _prova(_webcam, False), "stampanti": _prova(_stampanti, []), "programmi": _prova(_programmi, []),
         "formati": _prova(_formati, {}), "librerie": _prova(_librerie, []), "locali": _prova(_cervelli_locali, []),
         "telefono": _prova(_telefono, {})}
    d["forza"] = _calcola_forza(d)
    return d


def leggi(adesso: bool = False) -> dict:
    """Il computer com'è (l'ultima volta che è stato guardato, se è recente)."""
    with _lucchetto:
        if adesso or not _visto or time.time() - _visto["quando"] > OGNI:
            inizio = time.time()
            _visto.update(d=guarda(), quando=time.time())
            log.info("Questo computer: %s (%.1f s)", riassunto(_visto["d"]), time.time() - inizio)
        return _visto["d"]


def forza() -> str:
    return leggi()["forza"]


def qualita() -> dict:
    """Quanto dettaglio dare ai risultati su questo computer (lo ricevono i programmi delle capacità: vedi capacita_attrezzi)."""
    d = leggi()
    q = {k: v for k, v in QUALITA[d["forza"]].items() if k != "attesa"}
    if d.get("disco_libero_gb") and d["disco_libero_gb"] < 5:  # il disco è quasi pieno: file più leggeri
        q["dpi"], q["lato"] = min(q["dpi"], 130), min(q["lato"], 1800)
    return {**q, "forza": d["forza"]}


def attesa(secondi: float) -> float:
    """Un tempo massimo giusto per questo computer: uno lento ci mette di più a fare la stessa cosa."""
    return secondi * QUALITA[forza()]["attesa"]


def cervello_locale(senza_online: bool = False) -> str:
    """Il modello sul PC con cui scrivere una funzione nuova, se ce n'è uno abbastanza bravo e questo computer lo regge.
    `senza_online`: non c'è nessun cervello online configurato, quindi va bene anche uno più piccolo."""
    d = leggi()
    video, minimo = max((s["gb"] for s in d["video"]), default=0), 4.5 if senza_online else 8.0
    return next((m["nome"] for m in d["locali"] if m["gb"] >= minimo and (video >= m["gb"] * 1.1 or d["ram_gb"] >= m["gb"] * 2.5)), "")


def locale_migliore(tra: tuple) -> str:
    """Tra questi modelli (dal più bravo), il primo che c'è e che sta comodo sulla scheda video insieme alla voce; se nessuno ci sta,
    il più piccolo che c'è."""
    d = leggi()
    video, pronti = max((s["gb"] for s in d["video"]), default=0), {m["nome"]: m["gb"] for m in d["locali"]}
    presenti = [n for n in tra if n in pronti]
    return next((n for n in presenti if pronti[n] + 4 <= video), min(presenti, key=lambda n: pronti[n], default=""))


# --- Raccontarlo ---------------------------------------------------------------------------------------------------------------
def _video_a_parole(d: dict) -> str:
    propria = next((s for s in d["video"] if not s["integrata"]), None)
    return f"scheda video con {propria['gb']:.0f} GB di memoria sua" if propria and propria["gb"] else \
        "scheda video dedicata" if propria else "solo la grafica del processore"


def riassunto(d: dict | None = None) -> str:
    d = d or leggi()
    pezzi = [f"computer {FORZE[d['forza']]}", f"{d['processore'].get('fili') or '?'} fili di calcolo", f"{d['ram_gb']:.0f} GB di memoria",
             _video_a_parole(d)]
    return ", ".join(pezzi + (["portatile"] if d["portatile"] else []))


def a_parole() -> str:
    """Il computer dell'utente per il cervello che progetta e scrive: generico, con quello che cambia una scelta."""
    d = leggi()
    senza = [e for e, chi in d["formati"].items() if not chi and not any(e in p["formati"] for p in d["programmi"])]
    righe = [f"Computer: {riassunto(d)}."]
    if d["programmi"]:
        righe.append("Programmi che ha per aprire i risultati: " + "; ".join(
            f"{p['nome']} ({p['per']}: {' '.join(p['formati'][:4])})" for p in d["programmi"][:14]) + ".")
    if senza:
        righe.append(f"NON ha niente per aprire: {' '.join(senza)}.")
    if d["librerie"]:
        righe.append("Librerie Python in più, che qui ci sono: " + ", ".join(f"{n} ({LIBRERIE_IN_PIU[n]})" for n in d["librerie"]) + ".")
    altro = (["una stampante"] if d["stampanti"] else []) + (["una webcam"] if d["webcam"] else []) + (
        [f"un {d['telefono']['genere']} collegato (i risultati li guarda anche da lì: testi brevi, scritte grandi)"] if d["telefono"] else [])
    if altro:
        righe.append(f"Ha anche {', '.join(altro)}.")
    return "\n".join(righe)


USALO = """Fai il meglio possibile con QUESTO computer, non con uno immaginario:
- consegna un file solo in un formato che può aprire con i programmi che ha; se per un lavoro servirebbe un programma che non c'è, dai
  lo stesso contenuto in un formato che apre (PDF, immagine, testo) e non chiedere di installare niente;
- un documento da dare, stampare o firmare (preventivo, relazione, scheda) è un PDF fatto con documento(), mai un .txt; una tabella su
  cui l'utente continua a lavorare è un foglio() se ha Excel, se no un PDF e un .csv;
- se ha il programma giusto del suo mestiere, il risultato migliore è quello che ci lavora dentro (il disegno per il CAD, la tabella
  con le formule vere, il codice pronto);
- il dettaglio si adatta da solo a quanto è potente il computer: usa le misure di qualita() invece di numeri fissi."""


def per_la_pagina() -> dict:
    """«Cosa vedo su questo computer», in parole semplici."""
    d = leggi()
    righe = [["🖥", "Processore", d["processore"].get("nome") or "non lo so"], ["🧠", "Memoria", f"{d['ram_gb']:.0f} GB" if d["ram_gb"] else "non lo so"],
             ["🎮", "Scheda video", ", ".join(s["nome"] + (f" ({s['gb']:.0f} GB)" if s["gb"] else "") for s in d["video"]) or "nessuna"],
             ["🧰", "Programmi che so sfruttare", ", ".join(p["nome"] for p in d["programmi"]) or "nessuno di quelli che conosco"]]
    if d["locali"]:
        righe.append(["💡", "Cervelli sul PC", ", ".join(m["nome"] for m in d["locali"][:4])])
    if d["telefono"]:
        righe.append(["📱", "Telefono", f"{d['telefono']['genere']}, {FORZE[d['telefono']['forza']]}"])
    return {"forza": d["forza"], "frase": FORZE[d["forza"]], "righe": righe}


# --- Accorgersi che è cambiato ---------------------------------------------------------------------------------------------------
def essenza(d: dict | None = None) -> dict:
    """Le cose che, se cambiano, possono cambiare un risultato."""
    d = d or leggi()
    return {"forza": d["forza"], "ram": round(d["ram_gb"]), "video": [s["nome"] for s in d["video"]], "programmi": [p["nome"] for p in d["programmi"]],
            "librerie": list(d["librerie"]), "processore": d["processore"].get("nome", "")}


def impronta(d: dict | None = None) -> str:
    return hashlib.sha1(json.dumps(essenza(d), sort_keys=True).encode()).hexdigest()[:12]


def differenze(prima: dict, adesso: dict) -> dict:
    """{"computer": è proprio un altro (o gli hanno cambiato i pezzi), "nuovi": programmi arrivati, "tolti": programmi spariti,
    "librerie": librerie sparite}"""
    if not prima:
        return {"computer": False, "nuovi": [], "tolti": [], "librerie": []}
    return {"computer": any(prima.get(k) != adesso.get(k) for k in ("processore", "video", "ram")),
            "nuovi": [p for p in adesso["programmi"] if p not in (prima.get("programmi") or [])],
            "tolti": [p for p in prima.get("programmi") or [] if p not in adesso["programmi"]],
            "librerie": [p for p in prima.get("librerie") or [] if p not in adesso["librerie"]]}


def programma(nome: str) -> dict | None:
    return next(({"nome": n, "per": per, "formati": f.split()} for n, _, per, f in PROGRAMMI if n == nome), None)


def si_apre(estensione: str) -> bool:
    """Un file così si apre su questo computer? (Nel dubbio sì: i testi e le immagini si aprono ovunque.)"""
    e, d = estensione.lower(), leggi()
    return e not in FORMATI or not d["formati"] or bool(d["formati"].get(e)) or any(e in p["formati"] for p in d["programmi"])
