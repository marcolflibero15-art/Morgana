"""Le finestre comandate con le mani (la pagina riconosce i gesti dalla telecamera e chiede qui cosa fare).

La telecamera resta nella pagina di Morgana, sul PC: nessuna immagine va online. Qui arrivano solo i comandi:
- cursore: il puntatore del mouse segue l'indice, su tutti gli schermi;
- afferra / sposta / lascia: con la «pinza» (pollice e indice uniti) si prende la finestra sotto il puntatore e la
  si porta dove si vuole; misura: con la pinza anche dell'altra mano, allargando o stringendo le mani la finestra
  cresce o si rimpicciolisce; lancia: la finestra presa, tirata di scatto di lato, passa all'altro schermo;
- clic (una pinza veloce), scorri (due dita in su o in giù);
- riduci (pugno), riapri (mano aperta: l'ultima ridotta), ingrandisci (vittoria), chiudi (pollice verso), fissa
  (pollice su: sempre davanti, o non più), affianca (mano aperta passata di lato: metà schermo).

Sicurezza: mai Morgana, la barra delle applicazioni o il desktop; «chiudi» è come cliccare la X (se c'è da salvare,
l'app lo chiede) e non ferma mai i programmi. Ogni comando accetta `prova`: dice cosa farebbe senza farlo.
"""
import ctypes
import logging
import time
from ctypes import wintypes

from . import finestre, sistema

log = logging.getLogger("morgana.mani")
user32 = ctypes.windll.user32
user32.WindowFromPoint.argtypes = [wintypes.POINT]
user32.WindowFromPoint.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                wintypes.UINT]
user32.IsZoomed.argtypes = [wintypes.HWND]
user32.IsWindow.argtypes = [wintypes.HWND]
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.mouse_event.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t]

# il desktop, la barra delle applicazioni, il menu Start e simili: non si spostano né si chiudono con le mani
INTOCCABILI = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Progman", "WorkerW", "Windows.UI.Core.CoreWindow",
               "NotifyIconOverflowWindow", "TaskListThumbnailWnd", "MultitaskingViewFrame", "XamlExplorerHostIslandWindow"}
TITOLI_MORGANA = {"Morgana", "Morgana Visore"}
SWP_NOSIZE, SWP_NOMOVE, SWP_NOZORDER, SWP_NOACTIVATE = 0x1, 0x2, 0x4, 0x10
SW_MAXIMIZE, SW_SHOWNOACTIVATE, SW_MINIMIZE, SW_RESTORE = 3, 4, 6, 9
HWND_TOPMOST, HWND_NOTOPMOST, GWL_EXSTYLE, WS_EX_TOPMOST = -1, -2, -20, 0x8
MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP, MOUSEEVENTF_WHEEL = 0x2, 0x4, 0x800
MINIMO = (360, 240)           # più piccola di così una finestra non si fa con le mani (resta usabile)

_presa: dict = {}             # la finestra che si sta spostando
_ridotte: list[int] = []      # quelle ridotte a icona con le mani, per «riaprirle» con la mano aperta
_ultimo_cursore = 0.0


def schermo() -> tuple[int, int, int, int]:
    """Il rettangolo che contiene tutti gli schermi (sinistra, alto, larghezza, altezza), in pixel veri (Morgana è
    «DPI aware»): con due monitor il puntatore va dall'uno all'altro."""
    w, h = user32.GetSystemMetrics(78), user32.GetSystemMetrics(79)  # SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN
    if w <= 0 or h <= 0:
        return 0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    return user32.GetSystemMetrics(76), user32.GetSystemMetrics(77), w, h  # SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN


def _pixel(x: float, y: float) -> tuple[int, int]:
    x0, y0, w, h = schermo()
    return x0 + int(min(max(x, 0.0), 1.0) * (w - 1)), y0 + int(min(max(y, 0.0), 1.0) * (h - 1))


class _INFO_MONITOR(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD)]


_u32 = ctypes.WinDLL("user32")  # funzioni proprie: i tipi impostati qui non toccano quelle degli altri moduli
_PerMonitor = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT),
                                 wintypes.LPARAM)
_u32.EnumDisplayMonitors.argtypes = [wintypes.HDC, ctypes.c_void_p, _PerMonitor, wintypes.LPARAM]
_u32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_INFO_MONITOR)]


def _schermi() -> list[tuple[int, int, int, int]]:
    """L'area utile di ogni monitor (senza la barra delle applicazioni), da sinistra a destra."""
    aree = []

    def uno(monitor, _dc, _rett, _dato):
        info = _INFO_MONITOR()
        info.cbSize = ctypes.sizeof(_INFO_MONITOR)
        if _u32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            r = info.rcWork
            aree.append((r.left, r.top, r.right, r.bottom))
        return True

    _u32.EnumDisplayMonitors(None, None, _PerMonitor(uno), 0)
    return sorted(aree) or [(0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1))]


def _monitor_di(px: int, py: int) -> tuple[list[tuple[int, int, int, int]], int]:
    """Gli schermi e quello che contiene il punto (o il più vicino: sulla barra, o tra due schermi diversi)."""
    aree = _schermi()
    dentro = [i for i, (l, t, r, b) in enumerate(aree) if l <= px < r and t <= py < b]
    if dentro:
        return aree, dentro[0]
    return aree, min(range(len(aree)), key=lambda i: abs((aree[i][0] + aree[i][2]) / 2 - px)
                     + abs((aree[i][1] + aree[i][3]) / 2 - py))


def _bordi(hwnd) -> tuple[int, int, int, int]:
    """I bordi invisibili attorno alla finestra (su Windows 10 e 11 circa 7 pixel a sinistra, destra e in basso): senza
    contarli, una finestra «a metà schermo» lascerebbe uno spiraglio."""
    vero = wintypes.RECT()
    try:
        if ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(hwnd), 9, ctypes.byref(vero), ctypes.sizeof(vero)):
            return 0, 0, 0, 0  # DWMWA_EXTENDED_FRAME_BOUNDS non disponibile
    except (OSError, AttributeError):
        return 0, 0, 0, 0
    s, a, d, b = _rettangolo(hwnd)
    margini = (vero.left - s, vero.top - a, d - vero.right, b - vero.bottom)
    return margini if all(0 <= m <= 20 for m in margini) else (0, 0, 0, 0)


def _meta(area: tuple[int, int, int, int], destra: bool) -> tuple[int, int, int, int]:
    l, t, r, b = area
    m = l + (r - l) // 2
    return (m, t, r, b) if destra else (l, t, m, b)


def _metti(hwnd, rett: tuple[int, int, int, int], prova: bool, grande: bool = False, bordi: bool = True):
    """La finestra esattamente in `rett` (area visibile), poi a tutto schermo se `grande`."""
    if prova:
        return
    if user32.IsZoomed(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
        time.sleep(0.05)
    bs, ba, bd, bb = _bordi(hwnd) if bordi else (0, 0, 0, 0)
    l, t, r, b = rett
    user32.SetWindowPos(hwnd, None, l - bs, t - ba, r - l + bs + bd, b - t + ba + bb, SWP_NOZORDER | SWP_NOACTIVATE)
    if grande:
        user32.ShowWindow(hwnd, SW_MAXIMIZE)


def _titolo(hwnd) -> str:
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def _classe(hwnd) -> str:
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def _pid(hwnd) -> int:
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def toccabile(hwnd) -> tuple[bool, str]:
    """(si può comandare, perché no)."""
    if not hwnd or not user32.IsWindow(hwnd):
        return False, "lì non c'è nessuna finestra"
    if _classe(hwnd) in INTOCCABILI:
        return False, "il desktop e la barra delle applicazioni non si toccano"
    titolo = _titolo(hwnd)
    if titolo in TITOLI_MORGANA or _pid(hwnd) in sistema._MIEI_PID:
        return False, "sono io: le mie finestre non si comandano con le mani"
    if not titolo.strip():
        return False, "lì non c'è una finestra di un'app"
    return True, ""


def finestra_in(x: float, y: float):
    """La finestra principale (non un suo pezzo) sotto il punto, in coordinate da 0 a 1."""
    px, py = _pixel(x, y)
    hwnd = user32.WindowFromPoint(wintypes.POINT(px, py))
    radice = user32.GetAncestor(hwnd, 2) if hwnd else None  # GA_ROOT
    if radice and _classe(radice) == "MorganaMirino":  # il mirino non conta: quella che c'è sotto di lui
        for f in finestre.tutte():
            s, a, d, b = _rettangolo(f.hwnd)
            if s <= px < d and a <= py < b and not user32.IsIconic(f.hwnd):
                return f.hwnd
        return None
    return radice


def _rettangolo(hwnd) -> tuple[int, int, int, int]:
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def cursore(x: float, y: float, prova: bool = False) -> dict:
    global _ultimo_cursore
    px, py = _pixel(x, y)
    if not prova:
        user32.SetCursorPos(px, py)
    _ultimo_cursore = time.time()
    return {"ok": True, "x": px, "y": py}


def afferra(x: float, y: float, prova: bool = False, hwnd=None) -> dict:
    """Prende la finestra sotto il punto. Una finestra a tutto schermo resta com'è finché non si sposta davvero (una
    pinza veloce è un clic, non deve rimpicciolirla)."""
    hwnd = hwnd or finestra_in(x, y)
    si, perche = toccabile(hwnd)
    if not si:
        return {"ok": False, "messaggio": perche}
    sinistra, alto, destra, basso = _rettangolo(hwnd)
    px, py = _pixel(x, y)
    grande = bool(user32.IsZoomed(hwnd))
    _presa.clear()
    _presa.update(hwnd=hwnd, sinistra=sinistra, alto=alto, px=px, py=py, prova=prova, grande=grande,
                  quota=(px - sinistra) / max(destra - sinistra, 1),
                  rett0=(sinistra, alto, destra, basso), grande0=grande)  # com'era: per «lanciarla»
    return {"ok": True, "titolo": _titolo(hwnd)}


def _sciogli_se_grande(px: int, py: int):
    """La finestra presa era a tutto schermo e la si sta spostando: torna normale sotto la mano (come col mouse)."""
    if not _presa.get("grande"):
        return
    _presa["grande"] = False
    if abs(px - _presa["px"]) + abs(py - _presa["py"]) < 12 or _presa["prova"]:
        return
    user32.ShowWindow(_presa["hwnd"], SW_RESTORE)
    time.sleep(0.05)
    s, a, d, _ = _rettangolo(_presa["hwnd"])
    _presa.update(sinistra=int(_presa["px"] - _presa["quota"] * (d - s)), alto=_presa["py"] - 12)


def sposta(x: float, y: float) -> dict:
    if not _presa:
        return {"ok": False, "messaggio": "non sto tenendo nessuna finestra"}
    px, py = _pixel(x, y)
    _sciogli_se_grande(px, py)
    nx, ny = _presa["sinistra"] + px - _presa["px"], _presa["alto"] + py - _presa["py"]
    if not _presa["prova"]:
        user32.SetWindowPos(_presa["hwnd"], None, nx, ny, 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)
        user32.SetCursorPos(px, py)
    return {"ok": True, "x": nx, "y": ny}


def misura(x: float, y: float, fattore: float, prova: bool = False) -> dict:
    """Con tutte e due le mani a pinza: la finestra presa cresce o si rimpicciolisce di `fattore` rispetto a com'era
    quando la seconda mano ha stretto, e il suo centro segue il punto in mezzo alle mani (x, y)."""
    if not _presa:
        return {"ok": False, "messaggio": "non sto tenendo nessuna finestra"}
    hwnd, px, py = _presa["hwnd"], *_pixel(x, y)
    prova = prova or _presa["prova"]
    if "misura0" not in _presa:
        if _presa.get("grande") and not prova:
            user32.ShowWindow(hwnd, SW_RESTORE)
            time.sleep(0.05)
        _presa["grande"] = False
        _presa["misura0"] = (*_rettangolo(hwnd), px, py)
    s, a, d, b, mx, my = _presa["misura0"]
    _, _, w, h = schermo()
    f = min(max(float(fattore), 0.2), 4.0)
    largo = int(min(max((d - s) * f, MINIMO[0]), w))
    alto = int(min(max((b - a) * f, MINIMO[1]), h))
    cx, cy = (s + d) / 2 + px - mx, (a + b) / 2 + py - my
    nx, ny = int(cx - largo / 2), int(cy - alto / 2)
    if not prova:
        user32.SetWindowPos(hwnd, None, nx, ny, largo, alto, SWP_NOZORDER | SWP_NOACTIVATE)
    # lo spostamento con una mano sola, dopo, riparte da qui
    _presa.update(sinistra=nx, alto=ny, px=px, py=py)
    return {"ok": True, "titolo": _titolo(hwnd), "largo": largo, "alto": alto}


def fine_misura(x: float = 0.5, y: float = 0.5) -> dict:
    """La seconda mano ha lasciato: la prossima misura riparte dalla grandezza di adesso, e lo spostamento con la
    mano rimasta parte da dove sta adesso (se no la finestra salterebbe verso di lei)."""
    if not _presa:
        return {"ok": True}
    _presa.pop("misura0", None)
    sinistra, alto, _, _ = _rettangolo(_presa["hwnd"])
    px, py = _pixel(x, y)
    if not _presa["prova"]:
        _presa.update(sinistra=sinistra, alto=alto)
    _presa.update(px=px, py=py)
    return {"ok": True}


def lancia(verso: float, prova: bool = False) -> dict:
    """La finestra presa, tirata di scatto di lato: passa allo schermo da quella parte, nella stessa posizione e
    grandezza di quando è stata presa (a tutto schermo se lo era). Se da quella parte non ci sono altri schermi,
    occupa la metà di questo schermo, come con Win+freccia."""
    if not _presa:
        return {"ok": False, "messaggio": "non sto tenendo nessuna finestra"}
    hwnd, prova, destra = _presa["hwnd"], prova or _presa["prova"], verso > 0
    s, a, d, b = _presa["rett0"]
    grande = _presa["grande0"]
    _presa.clear()
    aree, i = _monitor_di((s + d) // 2, (a + b) // 2)
    accanto = i + (1 if destra else -1)
    if 0 <= accanto < len(aree):
        da, ad = aree[i], aree[accanto]
        largo, alto = min(d - s, ad[2] - ad[0]), min(b - a, ad[3] - ad[1])
        x = min(max(ad[0] + (s - da[0]), ad[0]), ad[2] - largo)
        y = min(max(ad[1] + (a - da[1]), ad[1]), ad[3] - alto)
        rett, dove = (x, y, x + largo, y + alto), "sullo schermo di " + ("destra" if destra else "sinistra")
        _metti(hwnd, rett, prova, grande, bordi=False)  # il rettangolo di prima ha già i suoi bordi
    else:
        rett, dove = _meta(aree[i], destra), "a metà schermo, " + ("a destra" if destra else "a sinistra")
        _metti(hwnd, rett, prova)
    log.info("Mani: lanciata «%s» %s%s", _titolo(hwnd), dove, " (prova)" if prova else "")
    return {"ok": True, "titolo": _titolo(hwnd), "dove": dove, "area": rett}


def lascia() -> dict:
    titolo = _titolo(_presa["hwnd"]) if _presa else ""
    _presa.clear()
    return {"ok": True, "titolo": titolo}


def affianca(x: float, y: float, verso: float, prova: bool = False, hwnd=None) -> dict:
    """La mano aperta passata di lato: la finestra sotto il puntatore occupa la metà dello schermo da quella parte.
    Se ci sta già, passa allo schermo accanto (sulla metà più vicina), come con Win+freccia."""
    hwnd = hwnd or finestra_in(x, y)
    si, perche = toccabile(hwnd)
    if not si:
        return {"ok": False, "messaggio": perche}
    s, a, d, b = _rettangolo(hwnd)
    aree, i = _monitor_di((s + d) // 2, (a + b) // 2)
    destra = verso > 0
    meta, dove = _meta(aree[i], destra), "a destra" if destra else "a sinistra"
    bs, ba, bd, bb = _bordi(hwnd)
    gia = not user32.IsZoomed(hwnd) and all(abs(p - q) < 24 for p, q in zip((s + bs, a + ba, d - bd, b - bb), meta))
    accanto = i + (1 if destra else -1)
    if gia and 0 <= accanto < len(aree):  # già lì: allo schermo accanto, sulla metà verso cui si arriva
        meta, dove = _meta(aree[accanto], not destra), "sullo schermo di " + ("destra" if destra else "sinistra")
    _metti(hwnd, meta, prova)
    log.info("Mani: affiancata «%s» %s%s", _titolo(hwnd), dove, " (prova)" if prova else "")
    return {"ok": True, "titolo": _titolo(hwnd), "dove": dove, "area": meta}


def fissa(x: float, y: float, prova: bool = False, hwnd=None) -> dict:
    """Pollice su: la finestra resta sempre davanti alle altre (un video, una ricetta, il navigatore); ancora una volta
    e torna normale."""
    hwnd = hwnd or finestra_in(x, y)
    si, perche = toccabile(hwnd)
    if not si:
        return {"ok": False, "messaggio": perche}
    davanti = bool(user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOPMOST)
    if not prova:
        user32.SetWindowPos(hwnd, HWND_NOTOPMOST if davanti else HWND_TOPMOST, 0, 0, 0, 0,
                            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
    log.info("Mani: «%s» %s%s", _titolo(hwnd), "non più sempre davanti" if davanti else "sempre davanti",
             " (prova)" if prova else "")
    return {"ok": True, "titolo": _titolo(hwnd), "fissata": not davanti}


def clic(x: float, y: float, prova: bool = False) -> dict:
    """Una pinza veloce, senza muovere la mano: un clic dove sta il puntatore (come col mouse)."""
    px, py = _pixel(x, y)
    if not prova:
        user32.SetCursorPos(px, py)
        time.sleep(0.02)
        user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
    return {"ok": True, "x": px, "y": py}


def scorri(x: float, y: float, passi: float, prova: bool = False) -> dict:
    """Due dita alzate che salgono o scendono: la rotella del mouse dove sta il puntatore (positivo = in su)."""
    px, py = _pixel(x, y)
    delta = int(min(max(float(passi), -5.0), 5.0) * 120)
    if delta and not prova:
        user32.SetCursorPos(px, py)
        user32.mouse_event(MOUSEEVENTF_WHEEL, 0, 0, delta & 0xFFFFFFFF, 0)
    return {"ok": True, "delta": delta}


def riduci(x: float, y: float, prova: bool = False, hwnd=None) -> dict:
    hwnd = hwnd or finestra_in(x, y)
    si, perche = toccabile(hwnd)
    if not si:
        return {"ok": False, "messaggio": perche}
    titolo = _titolo(hwnd)
    if not prova:
        user32.ShowWindow(hwnd, SW_MINIMIZE)
        _ridotte.append(hwnd)
        del _ridotte[:-20]
    log.info("Mani: ridotta a icona «%s»%s", titolo, " (prova)" if prova else "")
    return {"ok": True, "titolo": titolo}


def riapri(x: float = 0.5, y: float = 0.5, prova: bool = False) -> dict:
    while _ridotte:
        hwnd = _ridotte[-1]
        if user32.IsWindow(hwnd) and user32.IsIconic(hwnd):
            titolo = _titolo(hwnd)
            if not prova:
                _ridotte.pop()
                finestre.porta_davanti(hwnd)
            return {"ok": True, "titolo": titolo}
        _ridotte.pop()  # chiusa o già riaperta in un altro modo
    hwnd = finestra_in(x, y)  # niente da riaprire: porta davanti quella sotto la mano
    si, perche = toccabile(hwnd)
    if not si:
        return {"ok": False, "messaggio": "non ho finestre ridotte da riaprire"}
    if not prova:
        finestre.porta_davanti(hwnd)
    return {"ok": True, "titolo": _titolo(hwnd), "davanti": True}


def ingrandisci(x: float, y: float, prova: bool = False, hwnd=None) -> dict:
    hwnd = hwnd or finestra_in(x, y)
    si, perche = toccabile(hwnd)
    if not si:
        return {"ok": False, "messaggio": perche}
    grande = bool(user32.IsZoomed(hwnd))
    if not prova:
        user32.ShowWindow(hwnd, SW_RESTORE if grande else SW_MAXIMIZE)
    return {"ok": True, "titolo": _titolo(hwnd), "ingrandita": not grande}


def chiudi(x: float, y: float, prova: bool = False, hwnd=None) -> dict:
    hwnd = hwnd or finestra_in(x, y)
    si, perche = toccabile(hwnd)
    if not si:
        return {"ok": False, "messaggio": perche}
    titolo = _titolo(hwnd)
    if not prova:
        user32.PostMessageW(hwnd, finestre.WM_CLOSE, 0, 0)  # come la X: se c'è da salvare, l'app lo chiede
    log.info("Mani: chiusa «%s»%s", titolo, " (prova)" if prova else "")
    return {"ok": True, "titolo": titolo}


_telecamera = {"da": 0.0}       # quando la pagina ha acceso la telecamera delle mani (0 = spenta)


def telecamera_accesa() -> bool:
    """La telecamera delle mani è accesa nella pagina (con un limite: se la pagina si è ricaricata senza dirlo, dopo
    tre ore non conta più)."""
    return bool(_telecamera["da"]) and time.time() - _telecamera["da"] < 3 * 3600


_sul_desktop: list[int] = []    # le finestre abbassate tutte insieme, dalla più davanti: per rimetterle com'erano
_angolini: dict[int, dict] = {}  # le finestre messe nell'angolino: com'erano prima


def _da_abbassare(solo=None) -> list[int]:
    """Le finestre delle app che si vedono adesso (non Morgana, non ridotte), dalla più davanti alla più indietro.
    `solo`: un elenco di finestre a cui limitarsi (per le prove)."""
    elenco = []
    for f in finestre.tutte():
        if solo is not None and f.hwnd not in solo:
            continue
        if user32.IsIconic(f.hwnd) or user32.GetWindowLongW(f.hwnd, GWL_EXSTYLE) & 0x80:  # WS_EX_TOOLWINDOW
            continue
        if toccabile(f.hwnd)[0]:
            elenco.append(f.hwnd)
    return elenco


def riduci_tutte(prova: bool = False, solo=None) -> dict:
    """Due mani aperte, o «fammi vedere il desktop»: tutte le finestre giù, Morgana resta."""
    elenco = _da_abbassare(solo)
    if not elenco:
        return {"ok": False, "messaggio": "non ci sono finestre da abbassare"}
    if not prova:
        for hwnd in elenco:
            user32.ShowWindow(hwnd, SW_MINIMIZE)
        _sul_desktop[:] = elenco
    log.info("Mani: abbassate %d finestre%s", len(elenco), " (prova)" if prova else "")
    return {"ok": True, "quante": len(elenco), "desktop": True}


def riapri_tutte(prova: bool = False) -> dict:
    """Rimette le finestre abbassate tutte insieme, nello stesso ordine (quella che era davanti torna davanti)."""
    vive = [h for h in _sul_desktop if user32.IsWindow(h) and user32.IsIconic(h)]
    if not vive:
        _sul_desktop.clear()
        return {"ok": False, "messaggio": "non ho finestre da rimettere"}
    if not prova:
        for hwnd in reversed(vive):  # dalla più indietro: l'ultima rimessa resta davanti
            user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
        _sul_desktop.clear()
    log.info("Mani: rimesse %d finestre%s", len(vive), " (prova)" if prova else "")
    return {"ok": True, "quante": len(vive), "desktop": False}


def desktop(x: float = 0.5, y: float = 0.5, prova: bool = False, solo=None) -> dict:
    """Lo stesso gesto fa le due cose: se ci sono finestre abbassate le rimette, se no abbassa tutto."""
    if any(user32.IsWindow(h) and user32.IsIconic(h) for h in _sul_desktop):
        return riapri_tutte(prova)
    return riduci_tutte(prova, solo)


ANGOLI = ("basso_destra", "basso_sinistra", "alto_destra", "alto_sinistra")


def angolino(x: float = 0.5, y: float = 0.5, prova: bool = False, hwnd=None, angolo: str = "basso_destra") -> dict:
    """Una finestra piccola in un angolo e sempre davanti, come un video «in sovrimpressione» (la ricetta mentre
    cucini, una partita mentre lavori). Ancora una volta e torna com'era."""
    hwnd = hwnd or finestra_in(x, y)
    si, perche = toccabile(hwnd)
    if not si:
        return {"ok": False, "messaggio": perche}
    titolo = _titolo(hwnd)
    prima = _angolini.get(hwnd)
    if prima:  # già nell'angolino: torna com'era
        if not prova:
            _angolini.pop(hwnd, None)
            _metti(hwnd, prima["rett"], False, prima["grande"], bordi=False)
            if not prima["davanti"]:
                user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
        log.info("Mani: «%s» tornata com'era%s", titolo, " (prova)" if prova else "")
        return {"ok": True, "titolo": titolo, "angolino": False}
    s, a, d, b = _rettangolo(hwnd)
    grande = bool(user32.IsZoomed(hwnd))
    aree, i = _monitor_di((s + d) // 2, (a + b) // 2)
    l, t, r, btm = aree[i]
    bs, ba, bd, bb = _bordi(hwnd)
    vis_l, vis_a = max(d - s - bs - bd, 1), max(b - a - ba - bb, 1)
    largo = max(MINIMO[0], int((r - l) * 0.32))
    alto = int(min(max(largo * vis_a / vis_l, MINIMO[1]), (btm - t) * 0.5))
    margine = 16
    angolo = angolo if angolo in ANGOLI else "basso_destra"
    x0 = r - margine - largo if angolo.endswith("destra") else l + margine
    y0 = btm - margine - alto if angolo.startswith("basso") else t + margine
    rett = (x0, y0, x0 + largo, y0 + alto)
    if not prova:
        davanti = bool(user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOPMOST)
        if grande:  # la grandezza «normale» di una finestra a tutto schermo: quella che ritrova dopo
            user32.ShowWindow(hwnd, SW_RESTORE)
            time.sleep(0.05)
            s, a, d, b = _rettangolo(hwnd)
        _angolini[hwnd] = {"rett": (s, a, d, b), "grande": grande, "davanti": davanti}
        _metti(hwnd, rett, False)
        user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
    log.info("Mani: «%s» nell'angolino%s", titolo, " (prova)" if prova else "")
    return {"ok": True, "titolo": titolo, "angolino": True, "area": rett}


AZIONI = {"cursore": cursore, "afferra": afferra, "sposta": sposta, "lascia": lascia, "riduci": riduci,
          "riapri": riapri, "ingrandisci": ingrandisci, "chiudi": chiudi, "misura": misura, "fine_misura": fine_misura,
          "lancia": lancia, "affianca": affianca, "fissa": fissa, "clic": clic, "scorri": scorri, "desktop": desktop,
          "angolino": angolino}


def esegui(azione: str, x: float = 0.5, y: float = 0.5, prova: bool = False, valore: float = 0.0) -> dict:
    """`valore`: il numero che serve ad alcuni comandi (misura: di quanto; lancia, affianca: il verso, + a destra;
    scorri: quanti scatti di rotella, + in su). Arrivano dalla pagina delle mani: il mirino attorno al puntatore
    mostra cosa succede."""
    if azione == "attiva":  # il riquadro delle mani si è aperto (la telecamera è accesa)
        _telecamera["da"] = time.time()
        return {"ok": True}
    if azione == "spegni":  # il riquadro delle mani si è chiuso: via il mirino e la finestra presa
        _telecamera["da"] = 0.0
        _segnala("spegni")
        return lascia()
    funzione = AZIONI.get(azione)
    if not funzione:
        return {"ok": False, "messaggio": f"azione sconosciuta: {azione}"}
    if not prova:
        _segnala(azione)
    if azione == "lascia":
        return funzione()
    if azione in ("sposta", "fine_misura"):
        return funzione(x, y)
    if azione == "misura":
        return funzione(x, y, valore or 1.0, prova=prova)
    if azione == "lancia":
        return funzione(valore, prova=prova)
    if azione in ("affianca", "scorri"):
        return funzione(x, y, valore, prova=prova)
    return funzione(x, y, prova=prova)


def _segnala(azione: str):
    try:
        from .mirino import mirino

        if azione == "spegni":
            mirino.spegni()
        else:
            mirino.segnala(azione)
    except Exception as e:  # il mirino è solo un aiuto: le mani funzionano anche senza
        log.debug("Mirino: %s", e)
