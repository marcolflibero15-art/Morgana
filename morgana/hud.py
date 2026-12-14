"""HUD di Morgana: la sua piccola figura animata, davvero trasparente.

Una finestra "a strati" di Windows (UpdateLayeredWindow) con un'immagine che ha la trasparenza pixel per pixel:
intorno a lei non c'è nessun riquadro (con una pagina web, pywebview lasciava un quadrato scuro). Si disegna da
sola circa 30 volte al secondo, non prende mai la tastiera e con il doppio clic apre la finestra intera.

Con il modello 3D (i fotogrammi di hud_figura) è Morgana in persona, piccola, seduta sul bordo della barra delle
app: si trascina lungo la barra, la rotellina del mouse la ingrandisce o la rimpicciolisce, a voce si alza e
cammina a destra o a sinistra e si risiede. Senza modello è la sfera di sempre, in un angolo (trascinata, scivola
nell'angolo più vicino).
"""
import ctypes
import json
import logging
import math
import threading
import time
from ctypes import wintypes
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

log = logging.getLogger("morgana.hud")

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32")
kernel32 = ctypes.WinDLL("kernel32")

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("style", wintypes.UINT), ("lpfnWndProc", WNDPROC),
                ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HICON), ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR), ("hIconSm", wintypes.HICON)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD)]


user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
user32.RegisterClassExW.restype = wintypes.ATOM
user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU,
                                   wintypes.HINSTANCE, wintypes.LPVOID]
user32.CreateWindowExW.restype = wintypes.HWND
user32.UpdateLayeredWindow.argtypes = [wintypes.HWND, wintypes.HDC, ctypes.POINTER(wintypes.POINT),
                                       ctypes.POINTER(wintypes.SIZE), wintypes.HDC, ctypes.POINTER(wintypes.POINT),
                                       wintypes.DWORD, ctypes.POINTER(BLENDFUNCTION), wintypes.DWORD]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.SetTimer.argtypes = [wintypes.HWND, ctypes.c_size_t, wintypes.UINT, ctypes.c_void_p]
user32.KillTimer.argtypes = [wintypes.HWND, ctypes.c_size_t]
user32.GetDC.argtypes = [wintypes.HWND]
user32.GetDC.restype = wintypes.HDC
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
user32.MonitorFromWindow.restype = wintypes.HMONITOR
user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MONITORINFO)]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.LoadCursorW.argtypes = [wintypes.HINSTANCE, wintypes.LPVOID]
user32.LoadCursorW.restype = wintypes.HANDLE
user32.SetCursor.argtypes = [wintypes.HANDLE]
user32.GetDpiForWindow.argtypes = [wintypes.HWND]
gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.POINTER(BITMAPINFOHEADER), wintypes.UINT,
                                   ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD]
gdi32.CreateDIBSection.restype = wintypes.HBITMAP
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wintypes.HDC]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE

WM_DESTROY, WM_TIMER, WM_NCHITTEST, WM_SETCURSOR, WM_MOUSEACTIVATE = 0x0002, 0x0113, 0x0084, 0x0020, 0x0021
WM_NCLBUTTONDBLCLK, WM_EXITSIZEMOVE, WM_APP = 0x00A3, 0x0232, 0x8000
WM_MOVING, WM_MOUSEWHEEL = 0x0216, 0x020A
MOSTRA, NASCONDI, RIPOSIZIONA = WM_APP + 1, WM_APP + 2, WM_APP + 3
user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsZoomed.argtypes = [wintypes.HWND]
user32.IsIconic.argtypes = [wintypes.HWND]
CIANO, ROSA, LILLA = (103, 232, 249), (232, 121, 249), (196, 181, 253)


# --- Il disegno: sfera con la sua luce, anelli che girano ---------------------------------------
def _sfera(lato: int, raggio: float) -> Image.Image:
    """La sfera viola con il riflesso in alto a sinistra (disegnata 4 volte più grande, poi rimpicciolita)."""
    s = 4
    n = lato * s
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) / s
    c, r = lato / 2, raggio
    luce = np.hypot(x - (c - r * 0.3), y - (c - r * 0.4)) / (r * 1.45)
    tappe = [(0.0, (253, 244, 255)), (0.22, (240, 171, 252)), (0.6, (147, 51, 234)), (1.0, (59, 7, 100))]
    colore = np.zeros((n, n, 3), np.float32)
    for (t0, c0), (t1, c1) in zip(tappe, tappe[1:]):
        k = np.clip((luce - t0) / (t1 - t0), 0, 1)[..., None]
        dentro = ((luce >= t0) & ((luce < t1) | (t1 == 1.0)))[..., None]
        colore = np.where(dentro, np.array(c0) * (1 - k) + np.array(c1) * k, colore)
    colore = np.where((luce >= 1.0)[..., None], np.array(tappe[-1][1], np.float32), colore)
    bordo = np.clip((r - np.hypot(x - c, y - c)) * s, 0, 1)  # bordo morbido, senza scalini
    immagine = np.dstack([colore, bordo * 255]).astype(np.uint8)
    return Image.fromarray(immagine, "RGBA").resize((lato, lato), Image.LANCZOS)


def _alone(lato: int, raggio: float, colore: tuple) -> Image.Image:
    img = Image.new("RGBA", (lato, lato), (*colore, 0))
    d = ImageDraw.Draw(img)
    c = lato / 2
    d.ellipse([c - raggio, c - raggio, c + raggio, c + raggio], fill=(*colore, 200))
    return img.filter(ImageFilter.GaussianBlur(raggio * 0.45))


def _anello(lato: int, raggio: float, colore: tuple, archi: list, spessore: float, punti: bool = False) -> Image.Image:
    s = 4
    img = Image.new("RGBA", (lato * s, lato * s), (*colore, 0))
    d = ImageDraw.Draw(img)
    c, r = lato * s / 2, raggio * s
    if punti:
        for gradi in range(0, 360, 9):
            a = math.radians(gradi)
            px, py, rr = c + r * math.cos(a), c + r * math.sin(a), spessore * s
            d.ellipse([px - rr, py - rr, px + rr, py + rr], fill=(*colore, 210))
    else:
        for inizio, fine in archi:
            d.arc([c - r, c - r, c + r, c + r], inizio, fine, fill=(*colore, 235), width=int(spessore * s))
    return img.resize((lato, lato), Image.LANCZOS)


class Disegno:
    """Prepara una volta i pezzi; a ogni fotogramma li gira, li ingrandisce e li compone."""

    def __init__(self, lato: int):
        self.lato = lato
        r_sfera = lato * 0.215
        self.sfere = {k: _sfera(lato, r_sfera * (0.9 + k * 0.02)) for k in range(16)}  # da 0,90 a 1,20
        self.aloni = {"rosa": _alone(lato, r_sfera * 1.15, (192, 38, 211)), "ciano": _alone(lato, r_sfera * 1.15, CIANO)}
        self.r1 = _anello(lato, lato * 0.44, CIANO, [], lato * 0.012, punti=True)
        segmenti = [(0, 48), (66, 80), (98, 150), (168, 182), (200, 245), (263, 277), (295, 342)]
        self.r2 = {"rosa": _anello(lato, lato * 0.37, ROSA, segmenti, lato * 0.026),
                   "ciano": _anello(lato, lato * 0.37, CIANO, segmenti, lato * 0.026)}
        self.r3 = _anello(lato, lato * 0.44, CIANO, [(0, 34)], lato * 0.024)
        self.angoli = [0.0, 0.0, 0.0]

    def fotogramma(self, stato: str, t: float, dt: float, comparsa: float) -> Image.Image:
        pensa = stato == "pensa"
        velocita = (120, -280, 330) if pensa else (22, -52, 0)
        self.angoli = [(a + v * dt) % 360 for a, v in zip(self.angoli, velocita)]
        if stato == "parla":
            scala, luce = 1.0 + 0.10 * abs(math.sin(t * 4.2)), 0.65 + 0.35 * abs(math.sin(t * 4.2))
        elif stato == "ascolto":
            scala, luce = 1.0 + 0.04 * math.sin(t * 5.7), 0.85 + 0.15 * math.sin(t * 5.7)
        else:
            scala, luce = 1.0 + 0.03 * math.sin(t * 2.0), 0.55 + 0.15 * math.sin(t * 2.0)
        colore = "ciano" if stato == "ascolto" else "rosa"
        img = Image.new("RGBA", (self.lato, self.lato), (0, 0, 0, 0))
        alone = self.aloni[colore].copy()
        alone.putalpha(alone.getchannel("A").point(lambda v: int(v * luce)))
        img.alpha_composite(alone)
        img.alpha_composite(self.r1.rotate(-self.angoli[0], resample=Image.BICUBIC))
        img.alpha_composite(self.r2[colore].rotate(-self.angoli[1], resample=Image.BICUBIC))
        if pensa:
            img.alpha_composite(self.r3.rotate(-self.angoli[2], resample=Image.BICUBIC))
        indice = int(round((scala * comparsa - 0.9) / 0.02))
        img.alpha_composite(self.sfere[max(0, min(15, indice))])
        if comparsa < 1:  # appena mostrata: cresce dal centro
            piccola = img.resize((max(1, int(self.lato * comparsa)),) * 2, Image.LANCZOS)
            img = Image.new("RGBA", img.size, (0, 0, 0, 0))
            img.alpha_composite(piccola, ((self.lato - piccola.width) // 2,) * 2)
        return img


# --- La figura: i fotogrammi del modello 3D (vedi hud_figura.py) -------------------------------------------------
class Figura:
    """I fotogrammi di Morgana piccola, alla grandezza scelta e girati verso destra o verso sinistra, già pronti da
    consegnare a Windows (i colori premoltiplicati, in ordine BGRA)."""

    def __init__(self, cartella: Path):
        info = json.loads((Path(cartella) / "info.json").read_text(encoding="utf-8"))
        self.largo, self.alto, self.linea = info["largo"], info["alto"], info["linea"]
        self.pose = {}
        for nome, d in info["pose"].items():
            self.pose[nome] = ([Image.open(Path(cartella) / f"{nome}_{i:03d}.png").convert("RGBA")
                                for i in range(d["fotogrammi"])], d["fps"])
        # dov'è la testa da seduta (per mettere le finestre appena sopra di lei)
        bbox = self.pose["seduta"][0][0].getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox()
        self.cima = bbox[1] if bbox else 0
        self._cache, self._scala = {}, None

    def misura(self, scala: float) -> tuple[int, int]:
        return max(8, int(self.largo * scala)), max(8, int(self.alto * scala))

    def fotogramma(self, nome: str, i: int, specchia: bool, scala: float):
        if scala != self._scala:
            self._cache, self._scala = {}, scala
        chiave = (nome, i, specchia)
        if chiave not in self._cache:
            img = self.pose[nome][0][i % len(self.pose[nome][0])]
            if specchia:
                img = img.transpose(Image.FLIP_LEFT_RIGHT)
            img = img.resize(self.misura(scala), Image.LANCZOS)
            a = np.asarray(img, dtype=np.uint16)
            alfa = a[..., 3:4]
            self._cache[chiave] = (np.concatenate([a[..., 2::-1] * alfa // 255, alfa], axis=2).astype(np.uint8).tobytes(),
                                   img.width, img.height)
        return self._cache[chiave]


# --- La finestra -----------------------------------------------------------------------------
class Hud:
    def __init__(self, lato_logico: int = 92, leggi_angolo=lambda: "bd", salva_angolo=lambda a: None,
                 al_doppio_clic=None, allo_spostamento=None, leggi_posto=lambda: {}, salva_posto=lambda d: None):
        self.lato_logico = lato_logico
        self.leggi_angolo, self.salva_angolo = leggi_angolo, salva_angolo
        self.leggi_posto, self.salva_posto = leggi_posto, salva_posto  # la figura: {"x": 0..1, "scala": ...}
        self.al_doppio_clic, self.allo_spostamento = al_doppio_clic, allo_spostamento
        self.hwnd = None
        self.stato_attuale = "attesa"
        self.visibile = False
        self._disegno = None
        self._lato = 0
        self._t0 = self._ultimo = time.time()
        self._comparsa = 1.0
        self._proc = WNDPROC(self._procedura)  # tenuta in vita: Windows la chiama finché esiste la finestra
        self._pronta = threading.Event()
        # la figura sulla barra
        self.figura: Figura | None = None
        posto = self.leggi_posto() or {}
        self.x_frazione = min(0.95, max(0.05, float(posto.get("x", 0.82))))
        self.scala = min(1.3, max(0.35, float(posto.get("scala", 0.62))))
        self._azione = None  # la camminata in corso
        self._specchia = False

    # chiamate da qualunque filo
    def avvia(self):
        threading.Thread(target=self._ciclo, name="hud", daemon=True).start()
        self._pronta.wait(5)

    def mostra(self):
        if self.hwnd and not self.visibile:
            user32.PostMessageW(self.hwnd, MOSTRA, 0, 0)

    def nascondi(self):
        if self.hwnd and self.visibile and not self._azione:
            user32.PostMessageW(self.hwnd, NASCONDI, 0, 0)

    def stato(self, stato: str):
        self.stato_attuale = stato

    def usa_figura(self, cartella):
        """Da qui in poi è la figura 3D seduta sulla barra (None: torna la sfera nell'angolo)."""
        try:
            self.figura = Figura(cartella) if cartella else None
        except Exception as e:  # noqa: BLE001 - fotogrammi rovinati: resta la sfera
            log.warning("HUD: figura non caricata: %s", e)
            self.figura = None
        if self.hwnd:
            user32.PostMessageW(self.hwnd, RIPOSIZIONA, 0, 0)

    def cammina_verso(self, frazione: float, poi=None) -> bool:
        """Si alza, cammina lungo la barra fino a quel punto (0 = tutto a sinistra, 1 = tutto a destra), si risiede;
        poi chiama «poi» (per esempio per rimettere la finestra sopra di lei). False senza figura."""
        if not self.figura:
            return False
        frazione = min(0.95, max(0.05, frazione))
        self._azione = {"fase": "alzati", "t0": time.time(), "a": frazione, "poi": poi}
        self.mostra()
        return True

    def sposta(self, direzione: str, poi=None) -> bool:
        """«destra» / «sinistra» (un quarto di schermo), «centro», o «tutto a destra / tutto a sinistra»."""
        x = self._azione["a"] if self._azione else self.x_frazione
        voluto = {"destra": x + 0.25, "sinistra": x - 0.25, "centro": 0.5, "tutto_destra": 0.95,
                  "tutto_sinistra": 0.05}.get(direzione, x)
        return self.cammina_verso(voluto, poi)

    def ridimensiona(self, fattore: float):
        self.scala = min(1.3, max(0.35, self.scala * fattore))
        self._salva()
        if self.hwnd:
            user32.PostMessageW(self.hwnd, RIPOSIZIONA, 0, 0)

    def metti_sopra(self, hwnd: int) -> bool:
        """Sposta una finestra (senza cambiarne la misura) con il bordo di sotto appena sopra la testa della figura,
        centrata su di lei e dentro lo schermo. Le finestre a tutto schermo o ridotte a icona non si toccano."""
        if not self.figura or not hwnd or not user32.IsWindow(hwnd) or user32.IsZoomed(hwnd) or user32.IsIconic(hwnd):
            return False
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        largo, alto = r.right - r.left, r.bottom - r.top
        cx, cima = self.punto_sopra()
        area = self.area()
        stacco = int(6 * ((user32.GetDpiForWindow(self.hwnd) if self.hwnd else 96) / 96 or 1.0))
        # più grande dello spazio sopra di lei: si stringe quanto basta (non sotto 360 × 260)
        spazio_alto, spazio_largo = cima - stacco - area.top, area.right - area.left
        nuovo_largo, nuovo_alto = max(360, min(largo, spazio_largo)), max(260, min(alto, spazio_alto))
        x = int(min(area.right - nuovo_largo, max(area.left, cx - nuovo_largo / 2)))
        y = int(max(area.top, cima - stacco - nuovo_alto))
        cambia = (nuovo_largo, nuovo_alto) != (largo, alto)
        return bool(user32.SetWindowPos(hwnd, 0, x, y, nuovo_largo, nuovo_alto,
                                        (0 if cambia else 0x0001) | 0x0004 | 0x0010))  # senza ordine né fuoco

    def misura_finestra(self, hwnd: int, fattore: float) -> bool:
        """Una finestra un po' più grande o più piccola (dentro lo schermo); con la figura, poi sopra di lei."""
        if not hwnd or not user32.IsWindow(hwnd) or user32.IsIconic(hwnd):
            return False
        if user32.IsZoomed(hwnd):
            user32.ShowWindow(hwnd, 9)  # a tutto schermo: prima torna normale (SW_RESTORE)
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        area = self.area()
        largo = int(max(360, min(area.right - area.left, (r.right - r.left) * fattore)))
        alto = int(max(260, min(area.bottom - area.top, (r.bottom - r.top) * fattore)))
        cx, fondo = (r.left + r.right) / 2, r.bottom
        x = int(min(area.right - largo, max(area.left, cx - largo / 2)))
        y = int(min(area.bottom - alto, max(area.top, fondo - alto)))
        fatto = bool(user32.SetWindowPos(hwnd, 0, x, y, largo, alto, 0x0004 | 0x0010))
        if fatto and self.figura and self.visibile:
            self.metti_sopra(hwnd)
        return fatto

    def punto_sopra(self) -> tuple[int, int]:
        """Il punto appena sopra la sua testa (x centrale, y): lì sotto va il bordo di una finestra aperta per lei."""
        x, y, w, h = self._rettangolo_figura()
        cima = int(self.figura.cima * self._px()) if self.figura else 0
        return x + w // 2, y + cima

    def rettangolo(self) -> tuple[int, int, int, int, str]:
        """x, y, larghezza, altezza (pixel veri) e angolo: il Visore si mette accanto (o sopra la figura)."""
        if self.figura:
            x, y, w, h = self._rettangolo_figura()
            area = self.area()
            return x, y, w, h, "b" + ("s" if x + w / 2 < (area.left + area.right) / 2 else "d")
        x, y, lato = self._posto(self.leggi_angolo())
        return x, y, lato, lato, self.leggi_angolo()

    def area(self) -> wintypes.RECT:
        """Lo schermo (senza la barra delle applicazioni) su cui sta l'icona."""
        info = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
        if self.hwnd and user32.GetMonitorInfoW(user32.MonitorFromWindow(self.hwnd, 2), ctypes.byref(info)):
            return info.rcWork
        area = wintypes.RECT()
        user32.SystemParametersInfoW(0x30, 0, ctypes.byref(area), 0)
        return area

    # dentro il filo dell'HUD
    def _px(self) -> float:
        """Fattore dai pixel dei fotogrammi ai pixel veri dello schermo (grandezza scelta × ingrandimento di Windows)."""
        return self.scala * ((user32.GetDpiForWindow(self.hwnd) if self.hwnd else 96) / 96 or 1.0)

    def _rettangolo_figura(self, frazione: float | None = None) -> tuple[int, int, int, int]:
        """Dove sta la finestra della figura: il bordo della barra (il basso dello spazio utile) passa per la riga
        dei fotogrammi dove si siede; le gambe pendono davanti alla barra."""
        area = self.area()
        w, h = self.figura.misura(self._px())
        cx = area.left + (area.right - area.left) * (self.x_frazione if frazione is None else frazione)
        x = int(min(area.right - w * 0.62, max(area.left - w * 0.38, cx - w / 2)))
        y = int(area.bottom - self.figura.linea * self._px())
        return x, y, w, h

    def _salva(self):
        try:
            self.salva_posto({"x": round(self.x_frazione, 4), "scala": round(self.scala, 3)})
        except Exception as e:  # noqa: BLE001
            log.warning("HUD: posto non salvato: %s", e)

    def _posto(self, angolo: str) -> tuple[int, int, int]:
        area = self.area()
        scala = (user32.GetDpiForWindow(self.hwnd) if self.hwnd else 96) / 96 or 1.0
        lato, margine = int(self.lato_logico * scala), int(14 * scala)
        x = area.left + margine if angolo.endswith("s") else area.right - lato - margine
        y = area.top + margine if angolo.startswith("a") else area.bottom - lato - margine
        return x, y, lato

    def _ciclo(self):
        istanza = kernel32.GetModuleHandleW(None)
        classe = WNDCLASSEXW(cbSize=ctypes.sizeof(WNDCLASSEXW), style=0x0008, lpfnWndProc=self._proc,
                             hInstance=istanza, lpszClassName="MorganaHUD")
        user32.RegisterClassExW(ctypes.byref(classe))
        # a strati, sempre davanti, senza pulsante nella barra, senza mai prendere la tastiera
        stile_ex = 0x00080000 | 0x00000008 | 0x00000080 | 0x08000000
        self.hwnd = user32.CreateWindowExW(stile_ex, "MorganaHUD", "Morgana HUD", 0x80000000, -4000, -4000,
                                           self.lato_logico, self.lato_logico, None, None, istanza, None)
        self._pronta.set()
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def _procedura(self, hwnd, messaggio, wparam, lparam):
        try:
            if messaggio == WM_TIMER:
                self._disegna()
                return 0
            if messaggio == WM_NCHITTEST:
                return 2  # HTCAPTION: si trascina come per la barra del titolo
            if messaggio == WM_MOUSEACTIVATE:
                return 3  # MA_NOACTIVATE
            if messaggio == WM_SETCURSOR:
                user32.SetCursor(user32.LoadCursorW(None, ctypes.c_void_p(32649)))  # la manina
                return 1
            if messaggio == WM_NCLBUTTONDBLCLK:
                if self.al_doppio_clic:
                    threading.Thread(target=self.al_doppio_clic, daemon=True).start()
                return 0
            if messaggio == WM_MOVING and self.figura:
                # trascinata: solo lungo la barra (resta seduta sul bordo)
                r = ctypes.cast(lparam, ctypes.POINTER(wintypes.RECT)).contents
                _, y, w, h = self._rettangolo_figura()
                r.top, r.bottom = y, y + h
                return 1
            if messaggio == WM_MOUSEWHEEL and self.figura:
                giri = ctypes.c_short((wparam >> 16) & 0xFFFF).value / 120
                self.ridimensiona(1.12 ** giri)
                return 0
            if messaggio == WM_EXITSIZEMOVE:
                if self.figura:
                    r = wintypes.RECT()
                    user32.GetWindowRect(self.hwnd, ctypes.byref(r))
                    area = self.area()
                    self.x_frazione = min(0.95, max(0.05, ((r.left + r.right) / 2 - area.left) / max(1, area.right - area.left)))
                    self._salva()
                    if self.allo_spostamento:  # il Visore e la finestra aperta la seguono
                        threading.Thread(target=self.allo_spostamento, args=("b",), daemon=True).start()
                else:
                    self._aggancia()
                return 0
            if messaggio == MOSTRA:
                self._mostra()
                return 0
            if messaggio == RIPOSIZIONA:
                if self.visibile:
                    self._mostra()
                return 0
            if messaggio == NASCONDI:
                user32.KillTimer(hwnd, 1)
                user32.ShowWindow(hwnd, 0)
                self.visibile = False
                return 0
            if messaggio == WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
        except Exception as e:  # un errore nel disegno non deve mai fermare Morgana
            log.warning("HUD: %s", e)
        return user32.DefWindowProcW(hwnd, messaggio, wparam, lparam)

    def _mostra(self):
        if self.figura:
            x, y, w, h = self._rettangolo_figura()
            user32.SetWindowPos(self.hwnd, -1, x, y, w, h, 0x0010)
            self._comparsa, self._ultimo = 0.0, time.time()
            self._disegna(posizione=(x, y))
        else:
            x, y, lato = self._posto(self.leggi_angolo())
            if lato != self._lato or self._disegno is None:
                self._lato, self._disegno = lato, Disegno(lato)
            user32.SetWindowPos(self.hwnd, -1, x, y, lato, lato, 0x0010)  # davanti a tutto, senza attivarla
            self._comparsa, self._ultimo = 0.4, time.time()
            self._disegna(posizione=(x, y))
        user32.ShowWindow(self.hwnd, 4)  # SW_SHOWNOACTIVATE
        self.visibile = True
        user32.SetTimer(self.hwnd, 1, 33, None)  # circa 30 fotogrammi al secondo

    def _disegna(self, posizione=None):
        adesso = time.time()
        dt, self._ultimo = min(0.1, adesso - self._ultimo), adesso
        if self.figura:
            self._disegna_figura(adesso, dt, posizione)
            return
        if not self._disegno:
            return
        self._comparsa = min(1.0, self._comparsa + dt * 2.5)
        img = self._disegno.fotogramma(self.stato_attuale, adesso - self._t0, dt, self._comparsa)
        # con il mouse sopra si vede piena; di solito leggermente trasparente
        r, p = wintypes.RECT(), wintypes.POINT()
        user32.GetWindowRect(self.hwnd, ctypes.byref(r))
        user32.GetCursorPos(ctypes.byref(p))
        sopra = r.left <= p.x < r.right and r.top <= p.y < r.bottom
        self._aggiorna(img, 255 if sopra else 205, posizione)

    def _disegna_figura(self, adesso: float, dt: float, posizione=None):
        """Sceglie la posa (seduta, parla, ascolta, pensa; oppure si alza, cammina, si risiede) e il fotogramma."""
        f = self.figura
        self._comparsa = min(1.0, self._comparsa + dt * 2.2)
        area = self.area()
        mezzo = (area.left + area.right) / 2
        azione = self._azione
        if azione:
            trascorso = adesso - azione["t0"]
            alzati, fps_a = f.pose["alzati"]
            durata_alzati = len(alzati) / fps_a
            if azione["fase"] == "alzati":
                self._specchia = azione["a"] < self.x_frazione
                i = min(len(alzati) - 1, int(trascorso * fps_a))
                nome = "alzati"
                if trascorso >= durata_alzati:
                    azione.update(fase="cammina", t0=adesso)
            elif azione["fase"] == "cammina":
                larghezza = max(1, area.right - area.left)
                passo = 150 * self._px() * dt / larghezza  # circa 150 pixel dei fotogrammi al secondo
                differenza = azione["a"] - self.x_frazione
                self.x_frazione += max(-passo, min(passo, differenza))
                self._specchia = differenza < 0
                fotogrammi, fps = f.pose["cammina"]
                nome, i = "cammina", int(trascorso * fps)
                if abs(azione["a"] - self.x_frazione) < 1e-4:
                    azione.update(fase="siediti", t0=adesso)
                x, y, _, _ = self._rettangolo_figura()
                posizione = (x, y)
            else:  # si risiede: «alzati» all'indietro
                i = max(0, len(alzati) - 1 - int(trascorso * fps_a))
                nome = "alzati"
                if trascorso >= durata_alzati:
                    self._azione = None
                    self._salva()
                    if azione.get("poi"):
                        threading.Thread(target=azione["poi"], daemon=True).start()
        else:
            nome = {"parla": "parla", "ascolto": "ascolta", "pensa": "pensa"}.get(self.stato_attuale, "seduta")
            fotogrammi, fps = f.pose[nome]
            i = int((adesso - self._t0) * fps)
            # seduta si gira verso il centro dello schermo
            r = wintypes.RECT()
            user32.GetWindowRect(self.hwnd, ctypes.byref(r))
            self._specchia = (r.left + r.right) / 2 > mezzo
        dati, w, h = f.fotogramma(nome, i, self._specchia, self._px())
        p = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(p))
        r = wintypes.RECT()
        user32.GetWindowRect(self.hwnd, ctypes.byref(r))
        sopra = r.left <= p.x < r.right and r.top <= p.y < r.bottom
        self._consegna(dati, w, h, int((255 if sopra else 235) * self._comparsa), posizione)

    def _aggiorna(self, img: Image.Image, opacita: int, posizione=None):
        """Consegna l'immagine a Windows: colori "premoltiplicati" per la trasparenza, in ordine BGRA."""
        a = np.asarray(img, dtype=np.uint16)
        alfa = a[..., 3:4]
        bgra = np.concatenate([a[..., 2::-1] * alfa // 255, alfa], axis=2).astype(np.uint8)
        self._consegna(bgra.tobytes(), img.width, img.height, opacita, posizione)

    def _consegna(self, dati: bytes, largo: int, alto: int, opacita: int, posizione=None):
        schermo = user32.GetDC(None)
        dc = gdi32.CreateCompatibleDC(schermo)
        info = BITMAPINFOHEADER(biSize=ctypes.sizeof(BITMAPINFOHEADER), biWidth=largo, biHeight=-alto, biPlanes=1,
                                biBitCount=32, biCompression=0)
        bit = ctypes.c_void_p()
        bitmap = gdi32.CreateDIBSection(schermo, ctypes.byref(info), 0, ctypes.byref(bit), None, 0)
        try:
            ctypes.memmove(bit, dati, largo * alto * 4)
            vecchio = gdi32.SelectObject(dc, bitmap)
            dimensione, origine = wintypes.SIZE(largo, alto), wintypes.POINT(0, 0)
            pos = wintypes.POINT(*posizione) if posizione else None
            miscela = BLENDFUNCTION(0, 0, max(0, min(255, opacita)), 1)  # AC_SRC_OVER, AC_SRC_ALPHA
            user32.UpdateLayeredWindow(self.hwnd, schermo, ctypes.byref(pos) if pos else None, ctypes.byref(dimensione),
                                       dc, ctypes.byref(origine), 0, ctypes.byref(miscela), 2)  # ULW_ALPHA
            gdi32.SelectObject(dc, vecchio)
        finally:
            gdi32.DeleteObject(bitmap)
            gdi32.DeleteDC(dc)
            user32.ReleaseDC(None, schermo)

    def _aggancia(self):
        """La sfera, lasciata dopo il trascinamento: scivola nell'angolo più vicino e lo ricorda."""
        r = wintypes.RECT()
        user32.GetWindowRect(self.hwnd, ctypes.byref(r))
        area = self.area()
        cx, cy = (r.left + r.right) / 2, (r.top + r.bottom) / 2
        angolo = ("a" if cy < (area.top + area.bottom) / 2 else "b") + ("s" if cx < (area.left + area.right) / 2 else "d")
        self.salva_angolo(angolo)
        x, y, lato = self._posto(angolo)
        for passo in range(1, 9):
            k = 1 - (1 - passo / 8) ** 3
            user32.SetWindowPos(self.hwnd, -1, int(r.left + (x - r.left) * k), int(r.top + (y - r.top) * k), lato, lato,
                                0x0010 | 0x0001)  # SWP_NOACTIVATE | SWP_NOSIZE
            time.sleep(0.014)
        if self.allo_spostamento:
            threading.Thread(target=self.allo_spostamento, args=(angolo,), daemon=True).start()
