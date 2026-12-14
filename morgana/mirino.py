"""Il mirino delle mani: un anello luminoso attorno al puntatore mentre comandi le finestre con le mani, per vedere da
lontano dove stai puntando. È una finestrella trasparente sempre davanti che i clic attraversano (non ruba niente
a nessuno), non compare nelle foto dello schermo e sparisce da sola appena le mani smettono di comandare.

Forme: «punta» (anello), «presa» (anello con quattro tacche, una finestra in mano), «clic» (lampo), «misura»
(anello doppio, due mani). Tutto con le funzioni di Windows e Pillow, senza altri programmi.
"""
import ctypes
import logging
import math
import threading
import time
from ctypes import wintypes

log = logging.getLogger("morgana.mirino")

_u32 = ctypes.WinDLL("user32")
_gdi = ctypes.WinDLL("gdi32")
_k32 = ctypes.WinDLL("kernel32")

WS_POPUP = 0x80000000
WS_EX_LAYERED, WS_EX_TRANSPARENT, WS_EX_TOPMOST = 0x80000, 0x20, 0x8
WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE = 0x80, 0x08000000
ULW_ALPHA, SW_HIDE, SW_SHOWNOACTIVATE = 2, 0, 4
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE = 0x1, 0x2, 0x10
WDA_EXCLUDEFROMCAPTURE = 0x11
PM_REMOVE = 1
SPARISCE = 1.5     # secondi senza comandi dalle mani prima di nascondersi
LAMPO = 0.22       # quanto dura il lampo del clic

WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("style", wintypes.UINT), ("lpfnWndProc", WNDPROC),
                ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HICON), ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR), ("hIconSm", wintypes.HICON)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte), ("SourceConstantAlpha", ctypes.c_ubyte),
                ("AlphaFormat", ctypes.c_ubyte)]


_u32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_u32.DefWindowProcW.restype = ctypes.c_ssize_t
_u32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
_u32.RegisterClassExW.restype = wintypes.ATOM
_u32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int,
                                 ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU,
                                 wintypes.HINSTANCE, wintypes.LPVOID]
_u32.CreateWindowExW.restype = wintypes.HWND
_u32.UpdateLayeredWindow.argtypes = [wintypes.HWND, wintypes.HDC, ctypes.POINTER(wintypes.POINT),
                                     ctypes.POINTER(wintypes.SIZE), wintypes.HDC, ctypes.POINTER(wintypes.POINT),
                                     wintypes.COLORREF, ctypes.POINTER(BLENDFUNCTION), wintypes.DWORD]
_u32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                              wintypes.UINT]
_u32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
_u32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
_u32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
_u32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
_u32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
_u32.DestroyWindow.argtypes = [wintypes.HWND]
_u32.GetDC.argtypes = [wintypes.HWND]
_u32.GetDC.restype = wintypes.HDC
_u32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
_gdi.CreateCompatibleDC.argtypes = [wintypes.HDC]
_gdi.CreateCompatibleDC.restype = wintypes.HDC
_gdi.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.POINTER(BITMAPINFOHEADER), wintypes.UINT,
                                  ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD]
_gdi.CreateDIBSection.restype = wintypes.HBITMAP
_gdi.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
_gdi.SelectObject.restype = wintypes.HGDIOBJ
_gdi.DeleteObject.argtypes = [wintypes.HGDIOBJ]
_gdi.DeleteDC.argtypes = [wintypes.HDC]
_k32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
_k32.GetModuleHandleW.restype = wintypes.HMODULE


def _lato() -> int:
    """Grandezza del mirino in pixel veri: 72 a 100%, di più sugli schermi ingranditi."""
    try:
        dpi = _u32.GetDpiForSystem()
    except (AttributeError, OSError):
        dpi = 96
    return int(72 * max(dpi, 96) / 96) // 2 * 2


def disegna(forma: str, lato: int, colore=(168, 85, 247), luce=(103, 232, 249)):
    """L'immagine RGBA del mirino (premoltiplicata dopo, al momento di metterla nella finestra)."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter

    s = 4  # disegnato più grande e poi ridotto: bordi morbidi
    L = lato * s
    c = L / 2
    im = Image.new("RGBA", (L, L), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    r = L * (0.30 if forma != "clic" else 0.40)
    spessore = int(L * 0.035)
    alone = Image.new("RGBA", (L, L), (0, 0, 0, 0))
    da = ImageDraw.Draw(alone)
    da.ellipse([c - r * 1.04, c - r * 1.04, c + r * 1.04, c + r * 1.04], outline=colore + (150,), width=spessore * 3)
    alone = alone.filter(ImageFilter.GaussianBlur(L * 0.03))
    # dentro l'anello l'alone si spegne: quello che c'è sotto la punta resta leggibile
    buco = Image.new("L", (L, L), 255)
    ImageDraw.Draw(buco).ellipse([c - r * 0.82, c - r * 0.82, c + r * 0.82, c + r * 0.82], fill=40)
    buco = buco.filter(ImageFilter.GaussianBlur(L * 0.03))
    alone.putalpha(ImageChops.multiply(alone.getchannel("A"), buco))
    im = Image.alpha_composite(im, alone)
    d = ImageDraw.Draw(im)
    d.ellipse([c - r, c - r, c + r, c + r], outline=luce + (240,), width=spessore)
    if forma == "misura":
        r2 = r * 0.72
        d.ellipse([c - r2, c - r2, c + r2, c + r2], outline=colore + (230,), width=spessore)
    if forma == "presa":  # quattro tacche, come il mirino dell'ologramma
        for k in range(4):
            a = math.pi / 4 + k * math.pi / 2
            p1 = (c + math.cos(a) * r * 1.12, c + math.sin(a) * r * 1.12)
            p2 = (c + math.cos(a) * r * 1.42, c + math.sin(a) * r * 1.42)
            d.line([p1, p2], fill=luce + (255,), width=spessore)
    if forma == "clic":
        d.ellipse([c - r * 0.5, c - r * 0.5, c + r * 0.5, c + r * 0.5], fill=(240, 171, 252, 110))
    # il centro resta vuoto: si vede quello che c'è sotto la punta
    return im.resize((lato, lato), Image.LANCZOS)


class Mirino:
    def __init__(self):
        self.hwnd = None
        self.forma = "punta"
        self.ultimo = 0.0
        self.lampo_fino = 0.0
        self.attivo = False
        self.vivo = False
        self._pronto = threading.Event()
        self._filo = None

    # --- dall'esterno -------------------------------------------------------------------------------------------
    def segnala(self, azione: str):
        """Un comando dalle mani è appena arrivato: il mirino si mostra (o resta) e prende la forma giusta."""
        forma = {"afferra": "presa", "sposta": "presa", "misura": "misura", "clic": "clic"}.get(azione, "punta")
        if azione in ("lascia", "lancia", "fine_misura"):
            forma = "punta" if azione != "fine_misura" else "presa"
        if forma == "clic":
            self.lampo_fino = time.time() + LAMPO
        else:
            self.forma = forma
        self.ultimo = time.time()
        self._avvia()

    def spegni(self):
        self.ultimo = 0.0

    def ferma(self):
        self.vivo = False

    # --- il filo che possiede la finestra ------------------------------------------------------------------------
    def _avvia(self):
        if self._filo and self._filo.is_alive():
            return
        self.vivo = True
        self._pronto.clear()
        self._filo = threading.Thread(target=self._ciclo, name="mirino-mani", daemon=True)
        self._filo.start()
        self._pronto.wait(2)

    def _crea(self):
        self._proc = WNDPROC(lambda h, m, w, l: _u32.DefWindowProcW(h, m, w, l))
        istanza = _k32.GetModuleHandleW(None)
        classe = WNDCLASSEXW()
        classe.cbSize = ctypes.sizeof(WNDCLASSEXW)
        classe.lpfnWndProc = self._proc
        classe.hInstance = istanza
        classe.lpszClassName = "MorganaMirino"
        _u32.RegisterClassExW(ctypes.byref(classe))  # la seconda volta fallisce perché c'è già: va bene
        self.lato = _lato()
        self.hwnd = _u32.CreateWindowExW(WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOPMOST | WS_EX_TOOLWINDOW
                                         | WS_EX_NOACTIVATE, "MorganaMirino", "", WS_POPUP, 0, 0, self.lato,
                                         self.lato, None, None, istanza, None)
        if not self.hwnd:
            raise OSError("finestra del mirino non creata")
        try:
            _u32.SetWindowDisplayAffinity(self.hwnd, WDA_EXCLUDEFROMCAPTURE)  # non finisce nelle foto dello schermo
        except (AttributeError, OSError):
            pass
        schermo = _u32.GetDC(None)
        self._dc = _gdi.CreateCompatibleDC(schermo)
        _u32.ReleaseDC(None, schermo)
        self._immagini = {f: self._bitmap(disegna(f, self.lato)) for f in ("punta", "presa", "clic", "misura")}

    def _bitmap(self, im):
        """Una bitmap di Windows a 32 bit con l'alfa premoltiplicato, come vuole UpdateLayeredWindow."""
        info = BITMAPINFOHEADER()
        info.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        info.biWidth, info.biHeight = im.width, -im.height  # dall'alto in basso
        info.biPlanes, info.biBitCount = 1, 32
        bits = ctypes.c_void_p()
        bmp = _gdi.CreateDIBSection(self._dc, ctypes.byref(info), 0, ctypes.byref(bits), None, 0)
        r, g, b, a = im.split()
        from PIL import Image, ImageChops

        pre = Image.merge("RGBA", [ImageChops.multiply(ch, a) for ch in (b, g, r)] + [a])  # BGRA premoltiplicato
        dati = pre.tobytes()
        ctypes.memmove(bits, dati, len(dati))
        return bmp

    def _mostra(self, forma: str, x: int, y: int):
        vecchia = _gdi.SelectObject(self._dc, self._immagini[forma])
        schermo = _u32.GetDC(None)
        dove = wintypes.POINT(x - self.lato // 2, y - self.lato // 2)
        misura = wintypes.SIZE(self.lato, self.lato)
        origine = wintypes.POINT(0, 0)
        miscela = BLENDFUNCTION(0, 0, 255, 1)  # AC_SRC_OVER, alfa per pixel
        _u32.UpdateLayeredWindow(self.hwnd, schermo, ctypes.byref(dove), ctypes.byref(misura), self._dc,
                                 ctypes.byref(origine), 0, ctypes.byref(miscela), ULW_ALPHA)
        _u32.ReleaseDC(None, schermo)
        _gdi.SelectObject(self._dc, vecchia)

    def _ciclo(self):
        try:
            self._crea()
        except Exception as e:  # senza mirino le mani funzionano lo stesso
            log.warning("Mirino non disponibile: %s", e)
            self.vivo = False
            self._pronto.set()
            return
        self._pronto.set()
        msg = wintypes.MSG()
        visibile, prima, davanti = False, None, 0.0
        try:
            while self.vivo:
                while _u32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_REMOVE):
                    _u32.TranslateMessage(ctypes.byref(msg))
                    _u32.DispatchMessageW(ctypes.byref(msg))
                adesso = time.time()
                deve = adesso - self.ultimo < SPARISCE
                if not deve:
                    if visibile:
                        _u32.ShowWindow(self.hwnd, SW_HIDE)
                        visibile, prima = False, None
                    time.sleep(0.1)
                    continue
                p = wintypes.POINT()
                _u32.GetCursorPos(ctypes.byref(p))
                forma = "clic" if adesso < self.lampo_fino else self.forma
                stato = (p.x, p.y, forma)
                if stato != prima:
                    self._mostra(forma, p.x, p.y)
                    prima = stato
                if not visibile:
                    _u32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)
                    visibile = True
                if adesso - davanti > 1.0:  # anche sopra il Visore e le altre finestre «sempre davanti»
                    _u32.SetWindowPos(self.hwnd, wintypes.HWND(-1), 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)
                    davanti = adesso
                time.sleep(1 / 60)
        finally:
            _u32.DestroyWindow(self.hwnd)
            for bmp in self._immagini.values():
                _gdi.DeleteObject(bmp)
            _gdi.DeleteDC(self._dc)
            self.hwnd = None


mirino = Mirino()
