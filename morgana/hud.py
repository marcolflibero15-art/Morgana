"""HUD di Morgana: la sua piccola figura animata, davvero trasparente.

Una finestra "a strati" di Windows (UpdateLayeredWindow) con un'immagine che ha la trasparenza pixel per pixel:
intorno a lei non c'è nessun riquadro (con una pagina web, pywebview lasciava un quadrato scuro). Si disegna da
sola circa 30 volte al secondo, non prende mai la tastiera e con il doppio clic apre la mini chat (vedi mini_chat.py).

Con la figura viva è Morgana in persona, in piedi sul bordo della barra; a mezzo busto spunta da dietro la barra o da dietro il bordo di una
finestra, parla, ascolta, e fa la faccia di quello che prova (vedi umori.py). La disegna dal vivo la sua finestra, anche da
chiusa (hud_viva.py): muove la bocca con la voce vera, segue il mouse con gli occhi, si sposta lungo la barra, i capelli
restano indietro quando la si trascina. Durante una partita, o se la scheda video non ce la fa, ci sono i fotogrammi già
pronti di hud_figura. Se glielo chiedi diventa piccola e sta sul bordo della barra, seduta a gambe accavallate o in piedi: da
seduta, se ne ha voglia, ogni tanto si alza, si stiracchia, fa due passi e si risiede. Con il modello 3D è
seduta sul bordo della barra: si trascina lungo la barra, la rotellina del mouse la ingrandisce o la rimpicciolisce, a voce si alza e
cammina a destra o a sinistra e si risiede. Compare e sparisce componendosi in particelle, ogni tanto saluta o
dondola le gambe, e può sedersi sul bordo di una finestra e seguirla. Senza modello è la sfera di sempre, in un
angolo (trascinata, scivola nell'angolo più vicino).
"""
import ctypes
import json
import logging
import math
import random
import threading
import time
from collections import OrderedDict
from ctypes import wintypes
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

log = logging.getLogger("morgana.hud")

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32")
kernel32 = ctypes.WinDLL("kernel32")
dwmapi = ctypes.WinDLL("dwmapi")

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
for _f in (user32.IsWindow, user32.IsWindowVisible, user32.IsIconic, user32.IsZoomed):
    _f.argtypes = [wintypes.HWND]
user32.WindowFromPoint.argtypes = [wintypes.POINT]
user32.WindowFromPoint.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND
dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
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
MOSTRA, NASCONDI, RIPOSIZIONA, DISEGNATO = WM_APP + 1, WM_APP + 2, WM_APP + 3, WM_APP + 4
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


# --- La figura: i fotogrammi già pronti (vedi hud_figura.py) o il disegno dal vivo (hud_viva.py) ------------------
WM_ENTERSIZEMOVE = 0x0231
MASSIMO_IN_MEMORIA = 110  # fotogrammi già pronti tenuti da parte (una trentina di megabyte)


class Figura:
    """I fotogrammi di Morgana piccola, alla grandezza scelta e girati verso destra o verso sinistra, già pronti da
    consegnare a Windows (i colori premoltiplicati, in ordine BGRA)."""

    def __init__(self, cartella: Path):
        info = json.loads((Path(cartella) / "info.json").read_text(encoding="utf-8"))
        self.largo, self.alto, self.linea = info["largo"], info["alto"], info["linea"]
        self.viva = info.get("tipo") == "viva"           # a mezzo busto, dietro il bordo; se no seduta sul bordo
        self.piccola = bool(info.get("seduta") or info.get("piedi"))  # la figura viva piccola sul bordo, seduta o in piedi
        self.quota = self.linea / self.alto             # dove passa il bordo, dall'alto
        self.ingombro = self.largo                       # quanto posto occupa davvero, da un lato all'altro
        self.base = "riposo" if self.viva else "seduta"
        self.una = {n for n, d in info["pose"].items() if d.get("una")}
        self.pose = {}
        for nome, d in info["pose"].items():
            # i file si aprono solo quando servono: tenerli tutti aperti occupava decine di megabyte
            self.pose[nome] = ([Path(cartella) / f"{nome}_{i:03d}.{info.get('estensione', 'png')}" for i in range(d["fotogrammi"])], d["fps"])
        # dov'è la testa da seduta (per mettere le finestre appena sopra di lei)
        bbox = Image.open(self.pose[self.base][0][0]).convert("RGBA").getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox()
        self.cima = bbox[1] if bbox else 0
        self._cache, self._scala = OrderedDict(), None

    def misura(self, scala: float) -> tuple[int, int]:
        return max(8, int(self.largo * scala)), max(8, int(self.alto * scala))

    def fotogramma(self, nome: str, i: int, specchia: bool, scala: float):
        if scala != self._scala:
            self._cache, self._scala = OrderedDict(), scala
        if specchia and f"{nome}_s" in self.pose:  # già disegnata girata
            nome, specchia = f"{nome}_s", False
        i %= len(self.pose[nome][0])
        chiave = (nome, i, specchia)
        if chiave in self._cache:
            self._cache.move_to_end(chiave)
        else:
            while len(self._cache) >= MASSIMO_IN_MEMORIA:
                self._cache.popitem(last=False)
            img = Image.open(self.pose[nome][0][i]).convert("RGBA")
            if specchia:
                img = img.transpose(Image.FLIP_LEFT_RIGHT)
            img = img.resize(self.misura(scala), Image.LANCZOS)
            a = np.asarray(img, dtype=np.uint16)
            alfa = a[..., 3:4]
            self._cache[chiave] = (np.concatenate([a[..., 2::-1] * alfa // 255, alfa], axis=2).astype(np.uint8).tobytes(),
                                   img.width, img.height)
        return self._cache[chiave]


class Vista:
    """La figura disegnata dal vivo: le sue misure, nella stessa scala dei fotogrammi. L'immagine è più larga e più alta di
    lei, perché ci stiano le mani alzate e un salto; dove non c'è niente il mouse passa attraverso."""
    PUNTI = 420 / 1186                     # pixel dei fotogrammi per ogni punto del disegno
    largo, alto, linea, cima = 626, 471, 471, 91
    ingombro, testa = 400, 190             # quanto è larga lei; a che altezza ha gli occhi
    viva, piccola, base, pose, una = True, False, "riposo", {}, frozenset()
    quota = 1.0                            # dove passa il bordo, dall'alto

    def misura(self, scala: float) -> tuple[int, int]:
        return max(8, int(self.largo * scala)), max(8, int(self.alto * scala))


VISTA = Vista()


class VistaSeduta(Vista):
    """Piccola, seduta sul bordo a gambe accavallate: sotto la linea pendono le gambe, davanti alla barra o alla finestra. L'immagine
    è quella che serve anche in piedi, con sopra la testa il posto per i salti: così si alza e si risiede senza cambiare finestra."""
    PUNTI = 0.16
    largo, alto, linea, cima = 310, 783, 602, 343
    ingombro, testa = 271, 391
    piccola = True
    quota = 3760 / 4891.5


class VistaPiedi(VistaSeduta):
    """Piccola, in piedi sul bordo."""
    cima, testa, ingombro = 63, 112, 224


SEDUTA, PIEDI = VistaSeduta(), VistaPiedi()


class Particelle:
    """La figura che si compone (o si scompone) in granelli di luce: k = 0 non c'è ancora, k = 1 è tutta lì. Si forma
    dai piedi alla testa; i granelli di un pezzo che si sta formando arrivano da sopra e di lato."""
    FASCIA = 0.3  # quanto dura il volo di un granello, rispetto a tutta la comparsa

    def __init__(self):
        self._misura = None

    def _prepara(self, w: int, h: int):
        caso = np.random.default_rng(11)
        grana = max(2, round(w / 60))

        def rumore():
            piccolo = caso.random((h // grana + 1, w // grana + 1), dtype=np.float32)
            return np.repeat(np.repeat(piccolo, grana, 0), grana, 1)[:h, :w]

        # tutto a quadretti (anche la salita): così un granello vola intero, senza sfilacciarsi
        salita = 1 - (np.arange(h, dtype=np.float32) // grana * grana / h)[:, None]
        self._soglia = 0.62 * salita + 0.38 * rumore()
        self._dx, self._dy = (rumore() - 0.5) * w * 0.7, -rumore() * h * 0.3 - h * 0.03
        self._misura = (w, h)

    def __call__(self, dati: bytes, w: int, h: int, k: float) -> bytes:
        if k >= 1:
            return dati
        if self._misura != (w, h):
            self._prepara(w, h)
        a = np.frombuffer(dati, np.uint8).reshape(h, w, 4)
        fatto = max(0.0, k) * (1 + self.FASCIA) - self._soglia
        esito = a * (fatto >= self.FASCIA)[..., None]
        ys, xs = np.nonzero((fatto > 0) & (fatto < self.FASCIA) & (a[..., 3] > 30))
        if len(ys):
            lontano = 1 - fatto[ys, xs] / self.FASCIA
            x = (xs + self._dx[ys, xs] * lontano ** 1.5).astype(np.int32)
            y = (ys + self._dy[ys, xs] * lontano ** 1.5).astype(np.int32)
            dentro = (x >= 0) & (x < w) & (y >= 0) & (y < h)
            forza = (1 - 0.35 * lontano)[:, None]
            luce = np.array([255, 235, 150, 255], dtype=np.float32)  # azzurro chiaro (BGRA)
            colore = (a[ys, xs] * (1 - 0.65 * lontano[:, None]) + luce * 0.65 * lontano[:, None]) * forza
            colore[:, :3] = np.minimum(colore[:, :3], colore[:, 3:4])  # colori premoltiplicati: mai oltre l'alfa
            y, x, colore = y[dentro], x[dentro], colore[dentro].astype(np.uint8)
            esito[y, x] = np.maximum(esito[y, x], colore)
        return esito.tobytes()


def affiora(dati: bytes, w: int, h: int, k: float) -> bytes:
    """La figura viva che spunta da dietro il bordo: k = 0 è tutta nascosta sotto, k = 1 è tutta fuori."""
    giu = min(h, int(h * (1 - max(0.0, k)) ** 3)) if k < 1 else 0
    return dati if not giu else bytes(giu * w * 4) + dati[:(h - giu) * w * 4]


# --- La finestra -----------------------------------------------------------------------------
COMPARSA, SPARIZIONE = 0.95, 0.6  # secondi per comporsi e per dissolversi
SALUTO_OGNI = 2 * 3600            # da sola saluta quando ricompare dopo tanto
SONNO_DOPO = 240                  # ferma da così tanto, la figura viva si appisola (si sveglia appena serve)
SPARIZIONE_VIVA = 0.38            # dal vivo: quanto ci mette ad abbassarsi dietro il bordo
SPARIZIONE_PICCOLA = {"seduta": 0.8, "piedi": 0.95}  # piccola: si dà la spinta, scavalca il bordo e sparisce lì dietro
ALZARSI = 0.95                    # quanto ci mette ad alzarsi, o a risedersi, con un saltello
# i gesti che da seduta non si possono fare, o in piedi vengono meglio: si alza, li fa e si risiede
IN_PIEDI = {"giro": 2.2, "girati": 4.5, "balla": 7.4, "inchino": 2.6, "salta": 1.5, "cammina": 5.2}
VOGLIA = (300, 780)               # seduta sulla barra: ogni quanti secondi, più o meno, le viene voglia di alzarsi un momento
ATTESA_VIVA = 0.9                 # dal vivo: senza disegni nuovi da così tanto, tornano i fotogrammi
GESTI_VIVA = {"indica": "idea", "esulta": "felice", "mano_destra": "saluta", "mano_sinistra": "saluta", "posa": "vittoria", "pensosa": "pensa", "conserte": "orgogliosa",
              "fianchi": "orgogliosa", "pollice": "vittoria", "cuore_mani": "affetto", "guance": "imbarazzata", "guancia": "innamorata", "presenta": "parla"}  # con i fotogrammi: il più simile
# le facce che nei fotogrammi non ci sono: la più simile (dal vivo le fa tutte)
FACCE = {"contenta": "felice", "neutra": "riposo", "festosa": "entusiasta", "golosa": "entusiasta", "determinata": "furba", "sollevata": "felice", "bacio": "affetto",
         "timida": "imbarazzata", "commossa": "affetto", "supplica": "triste", "sognante": "innamorata", "birichina": "occhiolino", "gattina": "affetto", "scettica": "furba",
         "concentrata": "pensa", "annoiata": "assonnata", "disgustata": "offesa", "delusa": "triste", "preoccupata": "triste", "scioccata": "spaventata", "sbadiglio": "assonnata",
         "infreddolita": "spaventata", "accaldata": "imbarazzata"}
BARRE = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd"}


def cornice(hwnd: int) -> wintypes.RECT:
    """I bordi che si vedono di una finestra (senza l'ombra invisibile che Windows le mette intorno)."""
    r = wintypes.RECT()
    if dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r)) != 0:
        user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r


def ci_si_siede(hwnd: int) -> bool:
    """Una finestra su cui sedersi: aperta, non a tutto schermo né ridotta a icona, su questo desktop."""
    if not hwnd or not user32.IsWindow(hwnd) or not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd) \
            or user32.IsZoomed(hwnd):
        return False
    velata = wintypes.DWORD()
    dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(velata), 4)
    return not velata.value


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
        # sulla barra può stare piccola sul bordo, in «piedi» o «seduta», oppure a mezzo busto («busto»): come le ha chiesto l'ultima volta
        # di suo è in piedi, tutta intera; chi aveva il mezzo busto di prima lo ritrova in piedi, e può richiederlo («torna grande»)
        self.posa_barra = posto.get("posa") if posto.get("posa") in ("busto", "seduta", "piedi") else "seduta" if posto.get("seduta") else "piedi"
        if self.posa_barra == "busto" and not posto.get("scelta"):
            self.posa_barra = "piedi"
        self.libera = posto.get("libera", True) is not False  # può alzarsi da sola, quando ne ha voglia?
        self.scala_seduta = min(1.6, max(0.7, float(posto.get("scala_seduta", 1))))
        self.figure_piccole: dict[str, Figura] = {}  # i fotogrammi già pronti di lei piccola: «seduta», «piedi»
        # per un po' sta in un'altra posa: si alza per un gesto o perché ne ha voglia, si siede per dormire
        self._intanto, self._intanto_fino, self._voglia, self._guarda_barra = None, 0.0, time.time() + random.uniform(*VOGLIA), 0.0
        self._fara: list = []        # cosa farà mentre è in piedi per conto suo: [(quando, gesto o passi)]
        self.occupata = lambda: False  # la mette app: ha una finestra sopra, o le stanno scrivendo: non è il momento di sgranchirsi
        self._azione = None  # la camminata in corso
        self._specchia = False
        self._particelle = Particelle()
        self._sparisce = None  # si sta dissolvendo (da quando)
        self._saluto, self._ultimo_saluto = 0.0, 0.0
        self._dondolo = time.time() + 20
        self._umore: tuple | None = None   # quello che prova: (posa, da quando, fino a quando)
        self._ferma_da = time.time()
        self._passatempo = "guarda"
        # la finestra su cui è seduta ({"hwnd", "x": 0..1}); None = sulla barra delle app
        self._posatoio: dict | None = None
        self._salto = None      # il passaggio in corso da un posto all'altro, in particelle
        self._coperta = 0.0     # da quando un'altra finestra copre quella su cui sta
        self._trascina = False
        # dal vivo (hud_viva.DalVivo): chi la disegna, se adesso è lui, e quando si può riprovare dopo un intoppo
        self.vivo = None
        self._dal_vivo, self._vivo_da, self._vivo_dopo, self._intoppi = False, 0.0, 0.0, 0
        self._in_coda, self._ultima_vista, self._messo = False, 0, None
        self._gesto_dopo: tuple | None = None  # un gesto da fare appena è fuori: (quando, quale)
        self._dorme, self._mouse, self._mouse_da, self._carezze, self._coccole_dopo, self._preso = False, (0, 0), 0.0, 0.0, 0.0, None
        self._tela = None       # l'immagine di Windows su cui si copia ogni disegno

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
        if stato != self.stato_attuale:
            self._ferma_da = time.time()
        self.stato_attuale = stato
        if self.vivo:
            self._sveglia()
            self.vivo.manda(stato=stato)

    def prova(self, nome: str, secondi: float = 6) -> bool:
        """Fa vedere quello che prova, per un po' (solo la figura viva). Appena comincia a parlare la faccia resta un attimo,
        poi muove la bocca; finito di parlare, se c'è ancora tempo, torna."""
        vero, nome, adesso = nome, FACCE.get(nome, nome), time.time()
        if not self.figura or not self.figura.viva:
            return False
        if self._dal_vivo and self.visibile:
            self._umore, self._ferma_da, self._dorme = (nome, adesso, adesso + secondi), adesso, False
            self.vivo.manda(prova=[vero, secondi])
            return True
        if self.figura.pose and nome not in self.figura.pose:
            return False
        self._umore, self._ferma_da = (nome, adesso, adesso + secondi), adesso
        return True

    def gesto(self, nome: str) -> bool:
        """Un movimento del corpo («fai un inchino», «balla»): dal vivo li fa tutti, con i fotogrammi quello che c'è di più simile."""
        if self._dal_vivo or self._puo_dal_vivo():
            self._ferma_da, self._dorme = time.time(), False
            if nome in IN_PIEDI and (self.posa == "seduta" or self._intanto == "piedi") and self._dal_vivo and self.visibile and not self._salto:
                pronta = time.time() + (ALZARSI if self.posa == "seduta" else 0.05)
                self._intanto, self._intanto_fino, self._gesto_dopo, self._azione, self._fara = "piedi", pronta + IN_PIEDI[nome], (pronta, nome), None, []
            elif self._dal_vivo and self.visibile:
                self.vivo.manda(gesto=nome)
            else:
                self._gesto_dopo = (time.time() + 0.7, nome)
            return True
        return self.prova(GESTI_VIVA.get(nome, nome), 7)

    # --- la figura dal vivo
    def usa_vivo(self, vivo):
        """Chi la disegna dal vivo (hud_viva.DalVivo): da quando è pronto, è lui."""
        self.vivo = vivo
        vivo.al_disegno, vivo.alla_prontezza = self._disegnata, self._vivo_pronto

    def _disegnata(self):
        if self.hwnd and not self._in_coda:
            self._in_coda = True
            user32.PostMessageW(self.hwnd, DISEGNATO, 0, 0)

    def _vivo_pronto(self):
        self._vivo_dopo = 0.0
        if not self.figura:  # i fotogrammi non ci sono ancora: intanto c'è già lei
            self.usa_figura(VISTA)

    def _puo_dal_vivo(self) -> bool:
        return bool(self.vivo and self.vivo.pronta and self.figura and self.figura.viva and time.time() >= self._vivo_dopo)

    @property
    def corpo(self):
        """Quella che si vede adesso: il disegno dal vivo o i fotogrammi."""
        if self._dal_vivo:
            return {"seduta": SEDUTA, "piedi": PIEDI}.get(self.posa, VISTA)
        return self.figure_piccole.get(self.posa) or self.figura

    @property
    def posa(self) -> str:
        """Come sta (o sta per stare) la figura viva: «busto», oppure piccola su un bordo, «seduta» o in «piedi». Sulle finestre è
        sempre piccola, sulla barra se gliel'hanno chiesto."""
        if not (self.figura and self.figura.viva) or (self._dal_vivo and not self.vivo.gambe):
            return "busto"
        posa = self._posatoio.get("posa", "seduta") if self._posatoio else self.posa_barra
        return self._intanto or posa if posa != "busto" else posa

    @property
    def posa_chiesta(self) -> str:
        """Come le hanno chiesto di stare, anche se in questo momento si è alzata un attimo."""
        return self._posatoio.get("posa", "seduta") if self._posatoio else self.posa_barra

    @property
    def piccola(self) -> bool:
        return self.posa != "busto"

    def _sveglia(self):
        if self._dorme:
            self._dorme = False
            self.vivo.manda(prova=["neutra", 0])

    def _entra_dal_vivo(self, adesso: float, subito: bool = False):
        """Da qui la disegna la finestra. «subito»: era già a vista con i fotogrammi, quindi non rispunta da capo."""
        self._dal_vivo, self._vivo_da, self._dorme, self._specchia = True, adesso, False, False
        x, y, w, h = self._rettangolo_figura()
        if not subito:
            self._consegna(bytes(w * h * 4), w, h, 255, (x, y))
        self._messo = (x, y)
        self.vivo.manda(**self._come(w, h), stato=self.stato_attuale, accesa=True, fuori=True, **({"subito": True} if subito else {}))
        if self._umore and adesso < self._umore[2]:
            self.vivo.manda(prova=[self._umore[0], round(self._umore[2] - adesso, 1)])

    def _come(self, w: int, h: int) -> dict:
        """Per chi la disegna: quanto è grande, in che posa sta e quanto posto hanno le gambe sotto il bordo."""
        return {"misura": [w, h], "posa": self.posa, "gambe": self._gambe()}

    def _quanto_via(self) -> float:
        return SPARIZIONE_PICCOLA.get(self.posa, SPARIZIONE_VIVA)

    def _arriva(self):
        """Finito il passaggio: è nel posto nuovo."""
        s, self._salto, self._coperta = self._salto, None, 0.0
        self._posatoio = s["verso"] if s["verso"] and ci_si_siede(s["verso"]["hwnd"]) else None
        self.posa_barra, self._messo = s.get("posa", self.posa_barra), None
        self._come_prima()

    def _lascia_dal_vivo(self):
        if self._dal_vivo:
            self._dal_vivo = False
            self.vivo.manda(accesa=False, fuori=False, cammina=0)

    def usa_figura(self, cartella):
        """Da qui in poi è la figura con questi fotogrammi (None: torna la sfera nell'angolo)."""
        try:
            self.figura = cartella if isinstance(cartella, Vista) else Figura(cartella) if cartella else None
        except Exception as e:  # noqa: BLE001 - fotogrammi rovinati: resta la sfera
            log.warning("HUD: figura non caricata: %s", e)
            self.figura = None
        if not self.figura and self._puo_vista():
            self.figura = VISTA
        if self._dal_vivo and not (self.figura and self.figura.viva):  # è passata al 3D, o alla sfera
            self._lascia_dal_vivo()
        if not self.figura:
            self._posatoio = self._salto = None
        if self.hwnd:
            user32.PostMessageW(self.hwnd, RIPOSIZIONA, 0, 0)

    def usa_piccola(self, posa: str, cartella):
        """I fotogrammi di lei «seduta» o in «piedi» sul bordo, per quando non può essere disegnata dal vivo (senza: resta a mezzo busto,
        ma piccola)."""
        try:
            self.figure_piccole[posa] = Figura(cartella)
        except Exception as e:  # noqa: BLE001
            log.warning("HUD: figura piccola non caricata: %s", e)
            self.figure_piccole.pop(posa, None)
        if self.hwnd and not self._dal_vivo:
            user32.PostMessageW(self.hwnd, RIPOSIZIONA, 0, 0)

    def siediti(self) -> bool:
        """Diventa piccola e si siede sul bordo della barra delle app, con le gambe a penzoloni (False se c'era già)."""
        if self.figura and not self.figura.viva:  # il modello 3D ci sta già seduto
            return self.torna_sulla_barra() or not self.mostra()
        if self._posatoio and self._posatoio.get("posa") == "piedi":  # in piedi su una finestra: si siede lì
            return self._posa_qui("seduta")
        return self._cambia("seduta")

    def in_piedi(self) -> bool:
        """Piccola, in piedi: sul bordo della finestra su cui sta, se c'è posto, se no sulla barra delle app (False se c'era già)."""
        if not self.figura or not self.figura.viva:
            return False
        if self._posatoio and not self._salto and self.c_e_posto(self._posatoio["hwnd"], "piedi"):
            return self._posa_qui("piedi")
        return self._cambia("piedi")

    def imposta_libera(self, si: bool):
        """Può alzarsi da sola, ogni tanto, quando è seduta sulla barra?"""
        self.libera, self._voglia = si, time.time() + random.uniform(*VOGLIA)
        self._salva()

    def torna_grande(self) -> bool:
        """Torna a mezzo busto dietro la barra, grande come prima (False se lo era già)."""
        return self._cambia("busto")

    def _posa_qui(self, posa: str) -> bool:
        """Cambia posa senza spostarsi: dal vivo con un saltello, con i fotogrammi in particelle."""
        prima, self._azione = self.posa, None
        self._come_prima()
        if self._posatoio:
            self._posatoio["posa"] = posa
        else:
            self.posa_barra = posa
        if self.hwnd and self.visibile and not self._dal_vivo:
            user32.PostMessageW(self.hwnd, RIPOSIZIONA, 0, 0)
        self._salva()
        self._dillo_a_chi_segue()
        return prima != posa

    def _cambia(self, posa: str) -> bool:
        if not self.figura:
            return False
        futura = self._salto.get("posa", self.posa_barra) if self._salto else self.posa_barra
        if futura == posa and not self.su_finestra and not (self._salto and self._salto["verso"]):
            era, self._intanto_fino = self._intanto, 0.0
            self._come_prima()
            self.mostra()
            return bool(era and era != posa)
        self._azione, self._ferma_da = None, time.time()
        if self.visibile and self._dal_vivo and not self._salto and not self._posatoio and "busto" not in (posa, self.posa_barra):
            return self._posa_qui(posa)
        if self.visibile:
            self._salto = {"t0": time.time(), "verso": None, "posa": posa}
            self._dillo_a_chi_segue()
        else:
            self._posatoio, self._salto, self.posa_barra = None, None, posa
            self._come_prima()
            self.mostra()
        self._salva()
        return True

    def _come_prima(self):
        """Finito quello per cui si era alzata (o seduta): da qui in poi sta come le hanno chiesto."""
        self._intanto, self._fara, self._voglia = None, [], time.time() + random.uniform(*VOGLIA)

    def _dillo_a_chi_segue(self):
        """Ha cambiato posa: il Visore e la mini chat sopra la sua testa si rimettono a posto quando ha finito."""
        if self.allo_spostamento:
            threading.Timer(1.1, self.allo_spostamento, args=("b",)).start()

    def _puo_vista(self) -> bool:
        return bool(self.vivo and self.vivo.pronta)

    def cammina_verso(self, frazione: float, poi=None) -> bool:
        """Si alza, cammina lungo la barra fino a quel punto (0 = tutto a sinistra, 1 = tutto a destra), si risiede;
        poi chiama «poi» (per esempio per rimettere la finestra sopra di lei). False senza figura."""
        if not self.figura:
            return False
        frazione = min(0.95, max(0.05, frazione))
        self._azione = {"fase": "giu" if self.figura.viva else "alzati", "t0": time.time(), "a": frazione, "poi": poi}
        self.mostra()
        return True

    @property
    def su_finestra(self) -> int:
        """La finestra su cui è seduta (0 = sulla barra delle app)."""
        return self._posatoio["hwnd"] if self._posatoio else 0

    def c_e_posto(self, hwnd: int, posa: str = "seduta") -> bool:
        """Sopra quella finestra ci sta, seduta o in piedi, senza uscire dallo schermo?"""
        if not self.figura or not ci_si_siede(hwnd):
            return False
        r, area = cornice(hwnd), self.area(hwnd)
        c, px = (PIEDI if posa == "piedi" else SEDUTA, self._punto(hwnd) / SEDUTA.PUNTI) if self.figura.viva else (self.corpo, self._px(hwnd))
        return r.top - (c.linea - c.cima) * px >= area.top - 6 and r.right - r.left > c.ingombro * px * 0.6

    def siediti_su(self, hwnd: int, x: float = 0.8) -> bool:
        """Si siede sul bordo di sopra di una finestra (che non si muove) e la segue. False se lì non c'è posto."""
        if not self.c_e_posto(hwnd):
            return False
        verso = {"hwnd": hwnd, "x": min(0.95, max(0.05, x))}
        self._azione = None
        if self.visibile:
            self._salto = {"t0": time.time(), "verso": verso}
        else:
            self._posatoio = verso
            self.mostra()
        return True

    def torna_sulla_barra(self, subito: bool = False) -> bool:
        """Lascia la finestra e torna sulla barra delle app (False se c'era già)."""
        if not self._posatoio and not (self._salto and self._salto["verso"]):
            return False
        self._azione = None
        if self.visibile and not subito:
            self._salto = {"t0": time.time(), "verso": None}
            return True
        self._posatoio = self._salto = None
        if self.hwnd and self.visibile:
            user32.PostMessageW(self.hwnd, RIPOSIZIONA, 0, 0)
        return True

    def saluta(self) -> bool:
        """Fa ciao con la mano (False senza figura o con i fotogrammi vecchi)."""
        if self._puo_dal_vivo() or self._dal_vivo:
            self._ultimo_saluto = time.time()
            self.gesto("saluta")
            self.mostra()
            return True
        if not self.figura or "saluta" not in self.figura.pose:
            return False
        self._saluto = time.time() + (0 if self.visibile else COMPARSA)
        self._ultimo_saluto = self._saluto
        self.mostra()
        return True

    @property
    def _frazione(self) -> float:
        return self._posatoio["x"] if self._posatoio else self.x_frazione

    @_frazione.setter
    def _frazione(self, valore: float):
        if self._posatoio:
            self._posatoio["x"] = valore
        else:
            self.x_frazione = valore

    def _corsia(self) -> tuple[int, int]:
        """Da dove a dove può camminare: tutta la barra, o il bordo della finestra su cui sta."""
        if self._posatoio:
            r = cornice(self._posatoio["hwnd"])
            return r.left, r.right
        area = self.area()
        return area.left, area.right

    def sposta(self, direzione: str, poi=None) -> bool:
        """«destra» / «sinistra» (un quarto di schermo), «centro», o «tutto a destra / tutto a sinistra»."""
        x = self._azione["a"] if self._azione else self._frazione
        voluto = {"destra": x + 0.25, "sinistra": x - 0.25, "centro": 0.5, "tutto_destra": 0.95,
                  "tutto_sinistra": 0.05}.get(direzione, x)
        return self.cammina_verso(voluto, poi)

    def ridimensiona(self, fattore: float):
        if self.piccola:
            self.scala_seduta = min(1.6, max(0.7, self.scala_seduta * fattore))
        else:
            self.scala = min(1.3, max(0.35, self.scala * fattore))
        self._salva()
        if self.hwnd:
            user32.PostMessageW(self.hwnd, RIPOSIZIONA, 0, 0)

    def metti_sopra(self, hwnd: int) -> bool:
        """Sposta una finestra (senza cambiarne la misura) con il bordo di sotto appena sopra la testa della figura,
        centrata su di lei e dentro lo schermo. Le finestre a tutto schermo o ridotte a icona non si toccano."""
        if not self.figura or not hwnd or not user32.IsWindow(hwnd) or user32.IsZoomed(hwnd) or user32.IsIconic(hwnd):
            return False
        self.torna_sulla_barra(subito=True)  # la finestra va sopra di lei: prima scende da dov'è seduta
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
        if fatto and self.figura and self.visibile and not self.su_finestra:
            self.metti_sopra(hwnd)
        return fatto

    def punto_sopra(self) -> tuple[int, int]:
        """Il punto appena sopra la sua testa (x centrale, y): lì sotto va il bordo di una finestra aperta per lei."""
        x, y, w, h = self._rettangolo_figura()
        cima = int(self.corpo.cima * self._px()) if self.figura else 0
        return x + w // 2, y + cima

    def rettangolo(self) -> tuple[int, int, int, int, str]:
        """x, y, larghezza, altezza (pixel veri) e angolo: il Visore si mette accanto (o sopra la figura)."""
        if self.figura:
            x, y, w, h = self._rettangolo_figura()
            area, largo = self.area(), int(self.corpo.ingombro * self._px())
            return x + (w - largo) // 2, y, largo, h, "b" + ("s" if x + w / 2 < (area.left + area.right) / 2 else "d")
        x, y, lato = self._posto(self.leggi_angolo())
        return x, y, lato, lato, self.leggi_angolo()

    def area(self, hwnd: int = 0) -> wintypes.RECT:
        """Lo schermo (senza la barra delle applicazioni) su cui sta l'icona, o quella finestra."""
        info = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
        hwnd = hwnd or self.hwnd
        if hwnd and user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), ctypes.byref(info)):
            return info.rcWork
        area = wintypes.RECT()
        user32.SystemParametersInfoW(0x30, 0, ctypes.byref(area), 0)
        return area

    # dentro il filo dell'HUD
    def _px(self, hwnd: int = 0) -> float:
        """Fattore dai pixel dei fotogrammi ai pixel veri dello schermo (grandezza scelta × ingrandimento di Windows)."""
        c = self.corpo
        if c and c.piccola:
            return self._punto(hwnd) / SEDUTA.PUNTI
        return (min(self.scala, 0.45) if self.piccola else self.scala) * self._dpi(hwnd)   # piccola, ma senza il suo disegno: almeno così

    def _dpi(self, hwnd: int = 0) -> float:
        hwnd = hwnd or self.hwnd
        return (user32.GetDpiForWindow(hwnd) if hwnd else 96) / 96 or 1.0

    def _alta_barra(self) -> int:
        """Quanto è alta la barra delle app qui sotto (0: è nascosta, o sta da un altro lato)."""
        info = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
        if self.hwnd and user32.GetMonitorInfoW(user32.MonitorFromWindow(self.hwnd, 2), ctypes.byref(info)):
            return max(0, info.rcMonitor.bottom - info.rcWork.bottom)
        return 0

    def _punto(self, hwnd: int = 0) -> float:
        """Da seduta: quanti pixel è un punto del disegno. Le gambe devono stare nella barra, quindi conta quanto è alta."""
        dpi, barra = self._dpi(hwnd), self._alta_barra()
        return (min(barra, 72 * dpi) if barra >= 24 * dpi else 48 * dpi) / 600 * self.scala_seduta

    def _gambe(self) -> int:
        """Quanti punti del disegno hanno le gambe sotto il bordo: sulla barra finisce lo schermo, su una finestra no."""
        if self._posatoio:
            return 1100
        barra, dpi = self._alta_barra(), self._dpi()
        return round((barra if barra >= 24 * dpi else 48 * dpi) / self._punto())

    def _rettangolo_figura(self, frazione: float | None = None) -> tuple[int, int, int, int]:
        """Dove sta la finestra della figura: il bordo della barra (il basso dello spazio utile) passa per la riga
        dei fotogrammi dove si siede; le gambe pendono davanti alla barra. Su una finestra, il suo bordo di sopra."""
        posatoio = self._posatoio
        area = self.area(posatoio["hwnd"] if posatoio else 0)
        w, h = self.corpo.misura(self._px())
        sinistra, destra = self._corsia()
        cx = sinistra + (destra - sinistra) * (self._frazione if frazione is None else frazione)
        orlo = w / 2 + self.corpo.ingombro * self._px() * 0.12  # in fondo alla barra può sporgere un po', non sparire
        x = int(min(area.right - orlo, max(area.left - w + orlo, cx - w / 2)))
        bordo = cornice(posatoio["hwnd"]).top if posatoio else area.bottom
        if self.corpo.piccola:
            if not posatoio and self._alta_barra() < 24 * self._dpi():
                bordo -= int(48 * self._dpi())  # la barra è nascosta: si siede dove spunta
            y = int(bordo - round(h * self.corpo.quota))
        else:
            y = int(bordo - self.corpo.linea * self._px()) if not self._dal_vivo else int(bordo - h)
        return x, y, w, h

    def _salva(self):
        try:
            posa = self._salto.get("posa", self.posa_barra) if self._salto else self.posa_barra
            self.salva_posto({"x": round(self.x_frazione, 4), "scala": round(self.scala, 3), "posa": posa, "scala_seduta": round(self.scala_seduta, 3), "libera": self.libera, "scelta": True})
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
            if messaggio == WM_ENTERSIZEMOVE:
                self._trascina = True
                if self._dal_vivo:
                    r = wintypes.RECT()
                    user32.GetWindowRect(self.hwnd, ctypes.byref(r))
                    self._preso, self._azione, self._fara = [r.left, r.left], None, []  # da dove, e dov'era un attimo fa
                    self.vivo.manda(cammina=0)
                return 0
            if messaggio == WM_MOVING and self.figura:
                # trascinata: solo lungo la barra (resta seduta sul bordo)
                r = ctypes.cast(lparam, ctypes.POINTER(wintypes.RECT)).contents
                _, y, w, h = self._rettangolo_figura()
                r.top, r.bottom = y, y + h
                if self._dal_vivo and self._preso:
                    if self._preso[0] == self._preso[1] and r.left != self._preso[1]:
                        self.prova("sorpresa", 1.2)
                        self.vivo.manda(presa=True)
                    self.vivo.manda(scuoti=[round((r.left - self._preso[1]) / (self._px() * self.corpo.PUNTI), 1), 0])
                    self._preso[1] = r.left
                return 1
            if messaggio == WM_MOUSEWHEEL and self.figura:
                giri = ctypes.c_short((wparam >> 16) & 0xFFFF).value / 120
                self.ridimensiona(1.12 ** giri)
                return 0
            if messaggio == WM_EXITSIZEMOVE:
                self._trascina = False
                if self.figura:
                    r = wintypes.RECT()
                    user32.GetWindowRect(self.hwnd, ctypes.byref(r))
                    if self._dal_vivo and self._preso:
                        toccata, self._preso = abs(r.left - self._preso[0]) < 5, None
                        self.vivo.manda(presa=False)
                        if toccata:  # solo toccata: reagisce, e resta dov'è
                            self._ferma_da = time.time()
                            self.vivo.manda(gesto=random.choice(("occhiolino", "occhiolino", "inclina", "annuisci")))
                            return 0
                        self.prova("contenta", 1.8)
                    sinistra, destra = self._corsia()
                    self._frazione = min(0.95, max(0.05, ((r.left + r.right) / 2 - sinistra) / max(1, destra - sinistra)))
                    self._salva()
                    if self.allo_spostamento:  # il Visore e la finestra aperta la seguono
                        threading.Thread(target=self.allo_spostamento, args=("b",), daemon=True).start()
                else:
                    self._aggancia()
                return 0
            if messaggio == MOSTRA:
                self._mostra()
                return 0
            if messaggio == DISEGNATO:  # è arrivato un disegno dal vivo
                self._in_coda = False
                if self._dal_vivo:
                    self._disegna()
                return 0
            if messaggio == RIPOSIZIONA:
                if self.visibile:
                    self._mostra(da_capo=False)
                return 0
            if messaggio == NASCONDI:
                if self.figura and self.visibile:  # si dissolve; il disegno poi la nasconde
                    self._sparisce = time.time()
                    if self._dal_vivo:
                        self.vivo.manda(fuori=False)
                else:
                    self._via()
                self.visibile = False
                return 0
            if messaggio == WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
        except Exception as e:  # un errore nel disegno non deve mai fermare Morgana
            log.warning("HUD: %s", e)
        return user32.DefWindowProcW(hwnd, messaggio, wparam, lparam)

    def _via(self):
        user32.KillTimer(self.hwnd, 1)
        user32.ShowWindow(self.hwnd, 0)
        self._sparisce = self._gesto_dopo = None
        self._come_prima()
        self._lascia_dal_vivo()

    def _mostra(self, da_capo: bool = True):
        self._sparisce = None
        if self.figura:
            if self._posatoio and not ci_si_siede(self._posatoio["hwnd"]):
                self._posatoio = None
            adesso = time.time()
            if self._dal_vivo or self._puo_dal_vivo():
                if not self._dal_vivo:
                    self._entra_dal_vivo(adesso, subito=self.visibile and not da_capo)
                else:
                    self.vivo.manda(fuori=True)
                if da_capo and adesso - self._ultimo_saluto > SALUTO_OGNI and not self._gesto_dopo:
                    self._ultimo_saluto, self._gesto_dopo = adesso, (adesso + 0.6, "saluta")
                self._ultimo = adesso
                self._disegna()
                user32.SetWindowPos(self.hwnd, -1, 0, 0, 0, 0, 0x0010 | 0x0001 | 0x0002)  # davanti a tutto, senza spostarla
                user32.ShowWindow(self.hwnd, 4)
                self.visibile = True
                user32.SetTimer(self.hwnd, 1, 33, None)
                return
            x, y, w, h = self._rettangolo_figura()
            user32.SetWindowPos(self.hwnd, -1, x, y, w, h, 0x0010)
            if da_capo:
                self._comparsa = 0.0
                if adesso - self._ultimo_saluto > SALUTO_OGNI and "saluta" in self.figura.pose:
                    self._saluto = self._ultimo_saluto = adesso + COMPARSA
            self._ultimo = adesso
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
        if self.visibile and adesso > self._guarda_barra and self.piccola:
            self._guarda_barra = adesso + 0.35
            self._davanti_alla_barra()
        if self._dal_vivo:
            self._disegna_dal_vivo(adesso)
            return
        if self.figura:
            if self.visibile and not (self._azione or self._salto or self._sparisce or self._trascina) and self._comparsa >= 1 and self._puo_dal_vivo():
                self._entra_dal_vivo(adesso, subito=True)  # adesso si può: prende il posto dei fotogrammi
                return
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

    def _davanti_alla_barra(self):
        """Quando si usa la barra delle app Windows la rimette davanti a tutto: le gambe ci devono pendere sopra, ma menu e
        riquadri della barra restano sopra di lei."""
        nome, h = ctypes.create_unicode_buffer(64), self.hwnd
        for _ in range(80):
            sotto, h = h, user32.GetWindow(h, 3)  # GW_HWNDPREV: quella subito sopra
            if not h:
                return
            user32.GetClassNameW(h, nome, 64)
            if nome.value in BARRE:
                sopra = user32.GetWindow(h, 3)
                if not user32.SetWindowPos(self.hwnd, sopra or -1, 0, 0, 0, 0, 0x0010 | 0x0001 | 0x0002):
                    user32.SetWindowPos(self.hwnd, -1, 0, 0, 0, 0, 0x0010 | 0x0001 | 0x0002)
                return

    def _disegna_dal_vivo(self, adesso: float):
        """Un giro con la figura dal vivo: dove sta, cosa fa, e il disegno appena arrivato."""
        v = self.vivo
        if not v.pronta or adesso - max(v.quando, self._vivo_da) > ATTESA_VIVA:
            fermo = v.pronta  # si è piantata; se invece riposa (una partita, la finestra che si ricarica) non è un intoppo
            self._lascia_dal_vivo()
            if fermo:
                self._intoppi += 1
                self._vivo_dopo = adesso + min(120, 6 * self._intoppi)
            if self._sparisce:
                self._via()
                return
            if isinstance(self.figura, Vista):  # senza fotogrammi: la sfera
                self.figura = self._posatoio = self._salto = None
            self._comparsa = 1.0
            self._mostra(da_capo=False)
            return
        if self._sparisce:
            if adesso - self._sparisce > self._quanto_via():
                self._via()
                return
        elif self._salto:  # da un posto all'altro: si abbassa qui e rispunta là
            if adesso - self._salto["t0"] > self._quanto_via():
                self._arriva()
                v.manda(**self._come(*self._rettangolo_figura()[2:]), fuori=True)
            else:
                v.manda(fuori=False)
        elif self._posatoio:
            self._segui_finestra(adesso)
        if not self._salto and not self._sparisce:
            self._per_conto_suo(adesso)
        if self._azione:
            self._cammina_dal_vivo(adesso)
        x, y, w, h = self._rettangolo_figura()
        if not self._salto:
            v.manda(**self._come(w, h))
        if not self._sparisce:
            self._vita(adesso, x, y, w)
        immagine, posto = v.immagine, None if self._trascina else (x, y)
        if posto and self._messo and posto != self._messo:  # si muove: i capelli restano indietro
            dx, dy = x - self._messo[0], y - self._messo[1]
            if abs(dx) + abs(dy) < 260:
                k = self._px() * self.corpo.PUNTI
                v.manda(scuoti=[round(dx / k, 1), round(dy / k, 1)])
        if immagine and immagine[3] != self._ultima_vista and immagine[1:3] == (w, h) and v.quando >= self._vivo_da:
            self._ultima_vista = immagine[3]
            self._consegna(immagine[0], w, h, 255, posto)
        elif posto and self._messo and posto != self._messo:
            user32.SetWindowPos(self.hwnd, 0, x, y, 0, 0, 0x0001 | 0x0004 | 0x0010)
        self._messo = posto or self._messo

    def _per_conto_suo(self, adesso: float):
        """Seduta sulla barra, se ne ha voglia si alza, si stiracchia, fa due passi e si risiede; in piedi, se le viene sonno si siede.
        Qui anche il ritorno a com'era quando ha finito."""
        ferma = self.stato_attuale in ("attesa", "riposo") and not self._umore and not self._trascina and not self._azione
        if self._intanto:
            finito = not self._dorme if self._intanto == "seduta" else adesso > self._intanto_fino
            if finito and self._gesto_dopo is None and (ferma or self._intanto == "seduta"):
                self._come_prima()
            elif self._fara and adesso >= self._fara[0][0] and ferma:
                _, cosa = self._fara.pop(0)
                if isinstance(cosa, str):
                    self.vivo.manda(gesto=cosa)
                else:
                    self._azione = {"fase": "su", "t0": adesso, "a": cosa, "poi": None}
        elif self._dorme:
            if self.posa == "piedi":
                self._intanto = "seduta"
        elif (self.libera and self.posa == "seduta" and not self._posatoio and adesso > self._voglia and ferma):
            if adesso - self._mouse_da > 180 or self.occupata():  # non c'è nessuno a guardarla, o non è il momento: più tardi
                self._voglia = adesso + 60
                return
            qui = self.x_frazione
            passi = random.uniform(0.05, 0.11) * (1 if qui < 0.5 else -1)
            self._intanto, self._intanto_fino, self._ferma_da = "piedi", adesso + random.uniform(24, 40), adesso
            self._fara = [(adesso + 1.5, random.choice(("sgranchisciti", "sgranchisciti", "salta"))), (adesso + 7.5, qui + passi),
                          (adesso + 12, random.choice(("spalle", "inclina", "destra", "sinistra"))), (adesso + 16, qui)]

    def _cammina_dal_vivo(self, adesso: float):
        """Va a piedi, dietro il bordo: parte e si ferma piano, a passetti, con i capelli che la seguono."""
        a = self._azione
        if a["fase"] != "vivo":
            sinistra, destra = self._corsia()
            strada = abs(a["a"] - self._frazione) * (destra - sinistra)
            a.update(fase="vivo", t0=adesso, da=self._frazione, dura=max(0.5, min(5.5 if self.posa == "piedi" else 3.6, strada / ((1700 if self.posa == "seduta" else 1130) * self._px() * self.corpo.PUNTI))) if strada > 2 else 0.01)
            self._sveglia()
            if strada > 2:
                self.vivo.manda(cammina=1 if a["a"] > self._frazione else -1)
        t = min(1.0, (adesso - a["t0"]) / a["dura"])
        self._frazione = a["da"] + (a["a"] - a["da"]) * t * t * (3 - 2 * t)
        if t > 0.86 and not a.get("arriva"):
            a["arriva"] = True
            self.vivo.manda(cammina=0)
        if t >= 1:
            self._azione, self._ferma_da = None, adesso
            self._salva()
            if a.get("poi"):
                threading.Thread(target=a["poi"], daemon=True).start()

    def _sopra_di_lei(self, p) -> bool:
        """Il mouse è proprio su di lei (non sul vuoto intorno)?"""
        immagine = self.vivo.immagine
        if not immagine or not self._messo:
            return False
        dati, w, h, _ = immagine
        x, y = p[0] - self._messo[0], p[1] - self._messo[1]
        return 0 <= x < w and 0 <= y < h and dati[(y * w + x) * 4 + 3] > 120

    def _vita(self, adesso: float, x: int, y: int, w: int):
        """Le cose piccole che la fanno viva: segue il mouse con gli occhi, se la accarezzi le piace, da sola si appisola."""
        v, px, c = self.vivo, self._px(), self.corpo
        if self._gesto_dopo and adesso >= self._gesto_dopo[0]:
            v.manda(gesto=self._gesto_dopo[1])
            self._gesto_dopo = None
        punto = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(punto))
        p, prima = (punto.x, punto.y), self._mouse
        if p != prima:
            self._mouse, self._mouse_da = p, adesso
        grande, area = self._dpi(), self.area()
        dx, dy = p[0] - (x + w / 2), p[1] - (y + c.testa * px)
        if adesso - self._mouse_da < 1.6 and math.hypot(dx, dy) < 1000 * grande:
            passo = lambda n: round(max(-1.0, min(1.0, n)) * 16) / 16  # noqa: E731 - a scatti piccoli: meno ordini
            v.manda(guarda=[passo(dx / (480 * grande)), passo(dy / (360 * grande))])
        else:
            v.manda(guarda=None, verso=1 if x + w / 2 < (area.left + area.right) / 2 else -1)
        sopra = not self._trascina and self._sopra_di_lei(p)
        self._carezze = self._carezze * 0.96 + (min(80, math.hypot(p[0] - prima[0], p[1] - prima[1])) if sopra else 0)
        if self._carezze > 1750 * px * c.PUNTI and adesso > self._coccole_dopo and self.stato_attuale != "parla":
            self._carezze, self._coccole_dopo = 0.0, adesso + 14
            self.prova("affetto", 3.6)
        if self._umore and adesso >= self._umore[2]:
            self._umore = None
        if self._dorme and sopra:  # svegliata
            self._dorme, self._ferma_da = False, adesso
            v.manda(prova=["sorpresa", 1.6])
        elif not self._dorme and not self._umore and self.stato_attuale in ("attesa", "riposo") and adesso - self._ferma_da > SONNO_DOPO:
            self._dorme = True
            v.manda(prova=["assonnata", 36000])

    def _disegna_figura(self, adesso: float, dt: float, posizione=None):
        """Sceglie la posa (seduta, parla, ascolta, pensa; oppure si alza, cammina, si risiede) e il fotogramma."""
        f = self.corpo
        busto = f.viva and not f.piccola
        self._comparsa = min(1.0, self._comparsa + dt / COMPARSA)
        k = self._comparsa
        if self._sparisce:
            k = min(k, 1 - (adesso - self._sparisce) / SPARIZIONE)
            if k <= 0:
                self._via()
                return
        elif self._salto:  # da un posto all'altro: si dissolve qui e si ricompone là
            k = min(k, 1 - (adesso - self._salto["t0"]) / SPARIZIONE)
            if k <= 0:
                self._arriva()
                self._comparsa, k, f = 0.0, 0.0, self.corpo
                busto = f.viva and not f.piccola
                x, y, w, h = self._rettangolo_figura()
                posizione = (x, y)
        elif self._posatoio:
            posizione = self._segui_finestra(adesso) or posizione
        area = self.area()
        mezzo = (area.left + area.right) / 2
        azione = self._azione
        if azione and f.viva:  # si abbassa dietro il bordo e rispunta dall'altra parte
            t = (adesso - azione["t0"]) / (0.32 if azione["fase"] == "giu" else 0.5)
            nome, i = "guarda", int((adesso - self._t0) * f.pose["guarda"][1])
            if azione["fase"] == "giu":
                k = min(k, 1 - t)
                if t >= 1:
                    self._specchia = azione["a"] > 0.5
                    self._frazione = azione["a"]
                    azione.update(fase="su", t0=adesso)
                    x, y, _, _ = self._rettangolo_figura()
                    posizione, k = (x, y), 0.0
            else:
                k = min(k, t)
                if t >= 1:
                    self._azione = None
                    self._salva()
                    if azione.get("poi"):
                        threading.Thread(target=azione["poi"], daemon=True).start()
        elif azione:
            trascorso = adesso - azione["t0"]
            alzati, fps_a = f.pose["alzati"]
            durata_alzati = len(alzati) / fps_a
            if azione["fase"] == "alzati":
                self._specchia = azione["a"] < self._frazione
                i = min(len(alzati) - 1, int(trascorso * fps_a))
                nome = "alzati"
                if trascorso >= durata_alzati:
                    azione.update(fase="cammina", t0=adesso)
            elif azione["fase"] == "cammina":
                sinistra, destra = self._corsia()
                larghezza = max(1, destra - sinistra)
                passo = 150 * self._px() * dt / larghezza  # circa 150 pixel dei fotogrammi al secondo
                differenza = azione["a"] - self._frazione
                self._frazione += max(-passo, min(passo, differenza))
                self._specchia = differenza < 0
                fotogrammi, fps = f.pose["cammina"]
                nome, i = "cammina", int(trascorso * fps)
                if abs(azione["a"] - self._frazione) < 1e-4:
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
            nome = {"parla": "parla", "ascolto": "ascolta", "pensa": "pensa"}.get(self.stato_attuale, f.base)
            inizio = self._t0
            if f.viva:
                nome, inizio = self._cosa_fa(adesso, nome)
            if nome not in ("parla", "affetto") and 0 <= adesso - self._saluto < 30 and self._dura("saluta", adesso - self._saluto):
                nome, inizio = "saluta", self._saluto
            elif nome == "seduta" and adesso > self._dondolo:  # ogni tanto dondola le gambe e si guarda intorno
                if self._dura("dondola", adesso - self._dondolo):
                    nome, inizio = "dondola", self._dondolo
                else:
                    self._dondolo = adesso + random.uniform(18, 45)
            fotogrammi, fps = f.pose[nome]
            i = int((adesso - inizio) * fps)
            # seduta si gira verso il centro dello schermo
            r = wintypes.RECT()
            user32.GetWindowRect(self.hwnd, ctypes.byref(r))
            self._specchia = (r.left + r.right) / 2 > mezzo
        dati, w, h = f.fotogramma(nome, i, self._specchia, self._px())
        dati = affiora(dati, w, h, k) if busto else self._particelle(dati, w, h, k)
        p = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(p))
        r = wintypes.RECT()
        user32.GetWindowRect(self.hwnd, ctypes.byref(r))
        sopra = r.left <= p.x < r.right and r.top <= p.y < r.bottom
        if sopra and f.viva and adesso - self._ferma_da > SONNO_DOPO:  # svegliata
            self.prova("sorpresa", 1.8)
        self._consegna(dati, w, h, 255 if sopra or f.viva else 235, posizione)

    def _cosa_fa(self, adesso: float, nome: str) -> tuple[str, float]:
        """La figura viva: quello che prova, poi quello che sta facendo; ferma da un po' si guarda intorno, poi si appisola."""
        u = self._umore
        if u and adesso >= u[2]:
            u = self._umore = None
        if u and (nome != "parla" or adesso - u[1] < 2.2) and (u[0] not in self.figura.una or self._dura(u[0], adesso - u[1])):
            return u[0], u[1]
        if nome != "riposo":
            return nome, self._t0
        if adesso - self._ferma_da > SONNO_DOPO:
            return "assonnata", self._ferma_da + SONNO_DOPO
        if adesso > self._dondolo:
            if self._dura(self._passatempo, adesso - self._dondolo):
                return self._passatempo, self._dondolo
            self._dondolo, self._passatempo = adesso + random.uniform(9, 26), random.choice(("guarda", "guarda", "occhiolino"))
        return nome, self._t0

    def _dura(self, posa: str, trascorso: float) -> bool:
        """Quella posa c'è e, cominciata da tanto così, non è ancora finita?"""
        fotogrammi, fps = self.figura.pose.get(posa, ([], 1))
        return bool(fotogrammi) and 0 <= trascorso < len(fotogrammi) / fps

    def _segui_finestra(self, adesso: float) -> tuple[int, int] | None:
        """Seduta su una finestra: la segue quando si muove; se si chiude, va a tutto schermo o resta coperta, torna
        sulla barra."""
        hwnd = self._posatoio["hwnd"]
        if not ci_si_siede(hwnd):
            self._salto = {"t0": adesso, "verso": None}
            return None
        x, y, w, _ = self._rettangolo_figura()
        r = cornice(hwnd)
        # appena di lato a lei (le sue gambe stanno davanti alla finestra)
        di_lato = x - 8 if x - 8 > r.left else x + w + 8
        davanti = user32.WindowFromPoint(wintypes.POINT(int(min(r.right - 4, di_lato)), r.top + 10))
        if davanti and user32.GetAncestor(davanti, 2) == hwnd:
            self._coperta = 0.0
        elif not self._coperta:
            self._coperta = adesso
        elif adesso - self._coperta > 1.5:
            self._salto = {"t0": adesso, "verso": None}
        if self._trascina:
            return None
        q = wintypes.RECT()
        user32.GetWindowRect(self.hwnd, ctypes.byref(q))
        return (x, y) if (q.left, q.top) != (x, y) else None

    def _aggiorna(self, img: Image.Image, opacita: int, posizione=None):
        """Consegna l'immagine a Windows: colori "premoltiplicati" per la trasparenza, in ordine BGRA."""
        a = np.asarray(img, dtype=np.uint16)
        alfa = a[..., 3:4]
        bgra = np.concatenate([a[..., 2::-1] * alfa // 255, alfa], axis=2).astype(np.uint8)
        self._consegna(bgra.tobytes(), img.width, img.height, opacita, posizione)

    def _consegna(self, dati: bytes, largo: int, alto: int, opacita: int, posizione=None):
        schermo = user32.GetDC(None)
        try:
            if not self._tela or self._tela[:2] != (largo, alto):  # la stessa finché non cambia misura
                self._butta_tela()
                info = BITMAPINFOHEADER(biSize=ctypes.sizeof(BITMAPINFOHEADER), biWidth=largo, biHeight=-alto, biPlanes=1,
                                        biBitCount=32, biCompression=0)
                bit = ctypes.c_void_p()
                bitmap = gdi32.CreateDIBSection(schermo, ctypes.byref(info), 0, ctypes.byref(bit), None, 0)
                nuovo = gdi32.CreateCompatibleDC(schermo)
                self._tela = (largo, alto, nuovo, bitmap, bit, gdi32.SelectObject(nuovo, bitmap))
            _, _, dc, _, bit, _ = self._tela
            sorgente = dati if isinstance(dati, bytes) else np.frombuffer(dati, np.uint8).ctypes.data
            ctypes.memmove(bit, sorgente, largo * alto * 4)
            dimensione, origine = wintypes.SIZE(largo, alto), wintypes.POINT(0, 0)
            pos = wintypes.POINT(*posizione) if posizione else None
            miscela = BLENDFUNCTION(0, 0, max(0, min(255, opacita)), 1)  # AC_SRC_OVER, AC_SRC_ALPHA
            user32.UpdateLayeredWindow(self.hwnd, schermo, ctypes.byref(pos) if pos else None, ctypes.byref(dimensione),
                                       dc, ctypes.byref(origine), 0, ctypes.byref(miscela), 2)  # ULW_ALPHA
        finally:
            user32.ReleaseDC(None, schermo)

    def _butta_tela(self):
        if self._tela:
            _, _, dc, bitmap, _, vecchio = self._tela
            gdi32.SelectObject(dc, vecchio)
            gdi32.DeleteObject(bitmap)
            gdi32.DeleteDC(dc)
            self._tela = None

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
