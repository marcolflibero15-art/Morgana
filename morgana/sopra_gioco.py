"""Quello che Morgana mostra SOPRA il gioco: la risposta in un riquadro, il consiglio da ricordare fermato in alto, la
pillola «Ti ascolto…» / «Guardo lo schermo…», l'anello del timer e la riga per scriverle.

Sono finestrelle trasparenti di Windows sempre davanti, fuori dal gioco: i clic le attraversano, non prendono la
tastiera (tranne la riga per scrivere, finché è aperta), non entrano nel programma del gioco e non compaiono nelle
foto dello schermo. Le immagini si disegnano una volta sola, con il processore: alla scheda video non si chiede
niente, quindi il gioco non perde fotogrammi. Quando non c'è niente da mostrare il filo dorme.

Con un gioco a schermo intero «esclusivo» Windows non lascia vedere niente sopra: in quel caso resta la voce (e il
telefono); con «finestra senza bordi» si vede tutto.
"""
import ctypes
import logging
import math
import re
import threading
import time
from ctypes import wintypes

from .mirino import (BITMAPINFOHEADER, BLENDFUNCTION, SW_HIDE, SW_SHOWNOACTIVATE, ULW_ALPHA, WDA_EXCLUDEFROMCAPTURE,
                     WNDCLASSEXW, WNDPROC, WS_EX_LAYERED, WS_EX_NOACTIVATE, WS_EX_TOOLWINDOW, WS_EX_TOPMOST,
                     WS_EX_TRANSPARENT, WS_POPUP, _gdi, _k32, _u32)

log = logging.getLogger("morgana.sopra_gioco")

VIOLA, CIANO, LILLA, ROSA, ORO = (168, 85, 247), (103, 232, 249), (226, 214, 255), (240, 171, 252), (253, 224, 71)
VERDE, ROSSO, AMBRA = (110, 231, 183), (253, 164, 175), (252, 211, 77)
FONDO = (20, 8, 38)
# cosa fare di un oggetto riconosciuto: la scritta e il suo colore
VERDETTI = {"tieni": ("TIENILO", VERDE), "usa": ("USALO", CIANO), "vendi": ("VENDILO", AMBRA),
            "attento": ("ATTENTO", ROSSO), "ignora": ("LASCIA STARE", LILLA)}
FUORI = -32000          # dove sta una finestrella nascosta
MOD = {"alt": 1, "ctrl": 2, "shift": 4}
SENZA_RIPETERE = 0x4000
TASTI = {"spazio": 0x20, "\\": 0xDC, **{f"f{n}": 0x6F + n for n in range(1, 13)},
         **{c: ord(c.upper()) for c in "abcdefghijklmnopqrstuvwxyz0123456789"}}
_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D\u2B00-\u2BFF]+")

_u32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
_u32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
_u32.MsgWaitForMultipleObjects.argtypes = [wintypes.DWORD, ctypes.c_void_p, wintypes.BOOL, wintypes.DWORD, wintypes.DWORD]
_u32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_u32.GetForegroundWindow.restype = wintypes.HWND
_u32.SetForegroundWindow.argtypes = [wintypes.HWND]
_u32.SetFocus.argtypes = [wintypes.HWND]
_u32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
_u32.MonitorFromWindow.restype = wintypes.HMONITOR
_u32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_u32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_u32.SendMessageW.restype = ctypes.c_ssize_t
_u32.MoveWindow.argtypes = [wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.BOOL]
_u32.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.COLORREF, ctypes.c_ubyte, wintypes.DWORD]
_u32.SetWindowRgn.argtypes = [wintypes.HWND, wintypes.HANDLE, wintypes.BOOL]
_gdi.CreateSolidBrush.argtypes = [wintypes.COLORREF]
_gdi.CreateSolidBrush.restype = wintypes.HBRUSH
_gdi.SetTextColor.argtypes = [wintypes.HDC, wintypes.COLORREF]
_gdi.SetBkColor.argtypes = [wintypes.HDC, wintypes.COLORREF]
_gdi.CreateRoundRectRgn.restype = wintypes.HANDLE
_gdi.CreateFontW.restype = wintypes.HFONT


class _Schermo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


_u32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_Schermo)]


# --- Il disegno -------------------------------------------------------------------------------------------------------
_caratteri: dict = {}


def _font(misura: float, grasso: int = 0):
    """Il carattere di Windows (0 normale, 1 mezzo grasso, 2 grasso); su un altro sistema quello che c'è."""
    from PIL import ImageFont

    chiave = (int(misura), grasso)
    if chiave not in _caratteri:
        for nome in (("segoeui.ttf", "arial.ttf"), ("seguisb.ttf", "arialbd.ttf"), ("segoeuib.ttf", "arialbd.ttf"))[grasso]:
            try:
                _caratteri[chiave] = ImageFont.truetype(nome, chiave[0])
                break
            except OSError:
                continue
        else:
            _caratteri[chiave] = ImageFont.load_default(chiave[0])
    return _caratteri[chiave]


def pulito(testo: str) -> str:
    """Il testo da disegnare: senza faccine (il carattere non le ha) e con gli spazi in ordine."""
    return re.sub(r"\s+", " ", _EMOJI.sub("", str(testo or ""))).strip()


def parole(testo: str) -> list[tuple[str, bool]]:
    """«Rotola **quando smette** di parlare.» → le parole, ognuna con «è di quelle che contano»."""
    fuori, forte = [], False
    for pezzo in re.split(r"(\*\*)", pulito(testo)):
        if pezzo == "**":
            forte = not forte
            continue
        attaccata = bool(fuori) and pezzo[:1] not in (" ", "") and not pezzo[:1].isalnum()
        for i, p in enumerate(pezzo.split()):
            if i == 0 and attaccata:  # il punto dopo una parola evidenziata resta attaccato a lei
                fuori[-1] = (fuori[-1][0] + p, fuori[-1][1])
            else:
                fuori.append((p.replace("*", ""), forte))
    return [(p, f) for p, f in fuori if p]


def _righe(d, testo: str, largo: float, misura: float, massimo: int) -> list[list[tuple[str, bool, float]]]:
    normale, grasso = _font(misura), _font(misura, 2)
    spazio = d.textlength(" ", font=normale)
    righe, riga, x = [], [], 0.0
    for p, f in parole(testo):
        w = d.textlength(p, font=grasso if f else normale)
        if riga and x + w > largo:
            righe.append(riga)
            riga, x = [], 0.0
        riga.append((p, f, w))
        x += w + spazio
    if riga:
        righe.append(riga)
    if len(righe) > massimo:
        righe = righe[:massimo]
        p, f, _ = righe[-1][-1]
        p = p.rstrip(",.;:") + "…"
        righe[-1][-1] = (p, f, d.textlength(p, font=grasso if f else normale))
    return righe


def _velo(im, box, raggio: float, fondo=None, bordo=None, spesso: float = 1):
    """Un rettangolo tondo che si vede in trasparenza sopra la lastra (disegnarlo direttamente la bucherebbe)."""
    from PIL import Image, ImageDraw

    sopra_ = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sopra_).rounded_rectangle(box, radius=raggio, fill=fondo, outline=bordo, width=max(1, int(spesso)))
    im.alpha_composite(sopra_)


def _scrivi_righe(im, d, righe, x0: float, y: float, misura: float, passo: float, colore, forte):
    normale, grasso = _font(misura), _font(misura, 2)
    spazio = d.textlength(" ", font=normale)
    for riga in righe:
        x, da = x0, None
        for i, (_, f, w) in enumerate(riga):  # prima un fondo leggero dietro alle parole che contano, unito se vicine
            da = x if f and da is None else da
            if da is not None and (i + 1 == len(riga) or not riga[i + 1][1]):
                _velo(im, [da - misura * 0.16, y + misura * 0.06, x + w + misura * 0.16, y + passo * 0.97], misura * 0.24,
                      forte + (34,))
                da = None
            x += w + spazio
        x = x0
        for p, f, w in riga:
            d.text((x, y), p, font=grasso if f else normale, fill=(forte if f else colore) + (255,))
            x += w + spazio
        y += passo
    return y


def _lastra(largo: int, alto: int, raggio: float, s: float, alfa: int = 232, bordo=(VIOLA, CIANO)):
    """Il fondo di vetro scuro con il filo di luce sul bordo (dal viola al ciano) e l'ombra intorno."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter

    m = int(18 * s)  # l'aria intorno, per l'ombra
    L, H = largo + m * 2, alto + m * 2
    forma = Image.new("L", (L, H), 0)
    ImageDraw.Draw(forma).rounded_rectangle([m, m, L - m - 1, H - m - 1], radius=raggio, fill=255)
    alone = forma.filter(ImageFilter.GaussianBlur(8 * s)).point(lambda v: int(v * 0.42))
    im = Image.new("RGBA", (L, H), (6, 0, 18, 0))
    im.putalpha(alone)
    # dentro: più chiaro in alto, come una lastra illuminata da sopra
    sfuma = Image.linear_gradient("L").resize((L, H))
    dentro = Image.composite(Image.new("RGB", (L, H), FONDO), Image.new("RGB", (L, H), (44, 20, 78)), sfuma).convert("RGBA")
    dentro.putalpha(forma.point(lambda v: v * alfa // 255))
    im = Image.composite(dentro, im, forma)
    # il filo di luce
    dentro_filo = Image.new("L", (L, H), 0)
    f = max(1.5, 1.4 * s)
    ImageDraw.Draw(dentro_filo).rounded_rectangle([m + f, m + f, L - m - 1 - f, H - m - 1 - f], radius=raggio - f, fill=255)
    filo = ImageChops.subtract(forma, dentro_filo)
    traverso = Image.linear_gradient("L").rotate(90).resize((L, H))
    luce = Image.composite(Image.new("RGB", (L, H), bordo[1]), Image.new("RGB", (L, H), bordo[0]), traverso).convert("RGBA")
    luce.putalpha(filo.point(lambda v: v * 225 // 255))
    return Image.alpha_composite(im, luce), m


_volto: dict = {}


def _ritratto(lato: int):
    """Il suo volto in tondo, dal disegno (web/volto); senza il disegno, la sfera di sempre."""
    if lato in _volto:
        return _volto[lato]
    from PIL import Image, ImageDraw

    from . import config

    try:
        import json

        punti = json.loads((config.WEB / "volto" / "punti.json").read_text(encoding="utf-8"))
        with Image.open(config.WEB / "volto" / "fronte.png") as im:
            L, H = im.size
            cx = (punti["occhio_a"][0] + punti["occhio_b"][0]) / 2 * L
            occhi, mento = (punti["occhio_a"][1] + punti["occhio_b"][1]) / 2 * H, punti["mento"][1] * H
            q = (mento - occhi) * 1.28  # mezza finestra: dai capelli al collo
            cy = occhi + (mento - occhi) * 0.12
            volto = im.crop((int(cx - q), int(cy - q), int(cx + q), int(cy + q))).convert("RGBA")
        volto = volto.resize((lato * 4, lato * 4), Image.LANCZOS)
        fondo = Image.new("RGBA", volto.size, (64, 32, 108, 255))
        fondo.alpha_composite(volto)
        tondo = Image.new("L", volto.size, 0)
        ImageDraw.Draw(tondo).ellipse([0, 0, lato * 4 - 1, lato * 4 - 1], fill=255)
        fondo.putalpha(tondo)
        _volto[lato] = fondo.resize((lato, lato), Image.LANCZOS)
    except Exception as e:  # noqa: BLE001 - senza il disegno va bene la sfera
        log.debug("Ritratto: %s", e)
        from .hud import _sfera

        _volto[lato] = _sfera(lato, lato * 0.46)
    return _volto[lato]


def disegna_scheda(dati: dict, s: float = 1.0):
    """La risposta: {"gioco", "testo" (con **le parole che contano**), "consiglio", "fonti", "oggetto": {"nome",
    "verdetto", "immagine" (PIL)}}. Il doppio della misura, poi ridotta: lettere e bordi morbidi."""
    from PIL import Image, ImageDraw

    k = 2 * s
    largo, margine = int(372 * k), int(18 * k)
    prova = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    dentro = largo - margine * 2
    misura, passo = 15.5 * k, 22.5 * k
    righe = _righe(prova, dati.get("testo") or "", dentro, misura, 7)
    oggetto = dati.get("oggetto") or {}
    consiglio = pulito(dati.get("consiglio") or "").replace("**", "")
    c_righe = _righe(prova, consiglio, dentro - 20 * k, 14 * k, 2) if consiglio else []
    fonti = ", ".join(f for f in (dati.get("fonti") or [])[:3] if f)
    alto = margine + 30 * k + 12 * k
    foto = oggetto.get("immagine")
    if oggetto.get("nome"):
        alto += (74 * k if foto else 34 * k) + 10 * k
    alto += len(righe) * passo
    if c_righe:
        alto += 14 * k + len(c_righe) * 20 * k + 6 * k
    if fonti:
        alto += 20 * k
    im, m = _lastra(largo, int(alto + margine * 0.8), 18 * k, k)
    d = ImageDraw.Draw(im)
    x, y = m + margine, m + margine
    # chi parla e di che gioco
    lato = int(30 * k)
    im.alpha_composite(_ritratto(lato), (int(x), int(y)))
    d.ellipse([x, y, x + lato, y + lato], outline=ROSA + (230,), width=max(1, int(1.2 * k)))
    d.text((x + lato + 9 * k, y + 5 * k), "Morgana", font=_font(14.5 * k, 2), fill=(255, 255, 255, 255))
    gioco = pulito(dati.get("gioco") or "")
    if gioco:
        f = _font(11 * k, 1)
        posto = dentro - lato - 9 * k - d.textlength("Morgana", font=_font(14.5 * k, 2)) - 34 * k
        while gioco and d.textlength(gioco, font=f) > posto:
            gioco = gioco[:-2].rstrip() + "…" if len(gioco) > 4 else ""
        if gioco:
            w = d.textlength(gioco, font=f)
            x1 = m + largo - margine
            _velo(im, [x1 - w - 18 * k, y + 5 * k, x1, y + 25 * k], 10 * k, CIANO + (30,), CIANO + (120,), 0.9 * k)
            d.text((x1 - w - 9 * k, y + 7.5 * k), gioco, font=f, fill=CIANO + (255,))
    y += lato + 12 * k
    if oggetto.get("nome"):  # l'oggetto riconosciuto: ritagliato dallo schermo, il nome e cosa farne
        scritta, colore = VERDETTI.get(oggetto.get("verdetto") or "", ("", CIANO))
        ox = x
        if foto:
            q = int(74 * k)
            rit = foto.convert("RGB")
            p = max(rit.width, rit.height)
            quadro = Image.new("RGB", (p, p), (12, 4, 24))
            quadro.paste(rit, ((p - rit.width) // 2, (p - rit.height) // 2))
            quadro = quadro.resize((q, q), Image.LANCZOS).convert("RGBA")
            tondo = Image.new("L", (q, q), 0)
            ImageDraw.Draw(tondo).rounded_rectangle([0, 0, q - 1, q - 1], radius=12 * k, fill=255)
            quadro.putalpha(tondo)
            im.alpha_composite(quadro, (int(x), int(y)))
            d.rounded_rectangle([x, y, x + q, y + q], radius=12 * k, outline=colore + (235,), width=max(2, int(1.6 * k)))
            ox = x + q + 14 * k
        n_righe = _righe(prova, oggetto["nome"], m + largo - margine - ox, 16.5 * k, 2 if foto else 1)
        ny = y + (4 * k if foto else 0)
        for r in n_righe:
            d.text((ox, ny), " ".join(p for p, _, _ in r), font=_font(16.5 * k, 2), fill=(255, 255, 255, 255))
            ny += 21 * k
        if scritta:
            f = _font(11 * k, 2)
            w = d.textlength(scritta, font=f)
            bx, by = (ox, ny + 4 * k) if foto else (m + largo - margine - w - 18 * k, y + 2 * k)
            _velo(im, [bx, by, bx + w + 18 * k, by + 20 * k], 10 * k, colore + (46,), colore + (210,), k)
            d.text((bx + 9 * k, by + 2.4 * k), scritta, font=f, fill=colore + (255,))
        y += (74 * k if foto else 34 * k) + 10 * k
    y = _scrivi_righe(im, d, righe, x, y, misura, passo, (243, 238, 255), CIANO)
    if c_righe:
        y += 9 * k
        _velo(im, [x, y, m + largo - margine, y + 0.8 * k], 0, LILLA + (56,))
        y += 5 * k
        c = y + 10.5 * k
        d.polygon([(x + 1 * k, c - 5 * k), (x + 10 * k, c), (x + 1 * k, c + 5 * k)], fill=ORO + (255,))
        for r in c_righe:
            d.text((x + 18 * k, y), " ".join(p for p, _, _ in r), font=_font(14 * k, 1), fill=ORO + (255,))
            y += 20 * k
        y += 6 * k
    if fonti:
        d.text((x, y + 2 * k), "da " + fonti, font=_font(10.5 * k), fill=LILLA + (165,))
    return im.resize((im.width // 2, im.height // 2), Image.LANCZOS)


def disegna_consiglio(testo: str, s: float = 1.0):
    """Il consiglio da ricordare, fermato in alto al centro: «Rotola quando smette di parlare»."""
    from PIL import Image, ImageDraw

    k = 2 * s
    testo = pulito(testo).replace("**", "")[:80]
    f = _font(16.5 * k, 2)
    w = ImageDraw.Draw(Image.new("RGBA", (8, 8))).textlength(testo, font=f)
    lato = int(24 * k)
    largo, alto = int(w + lato + 40 * k), int(42 * k)
    im, m = _lastra(largo, alto, alto / 2, k, alfa=214)
    im.alpha_composite(_ritratto(lato), (int(m + 10 * k), int(m + (alto - lato) / 2)))
    ImageDraw.Draw(im).text((m + lato + 20 * k, m + 8.5 * k), testo, font=f, fill=(255, 255, 255, 255))
    return im.resize((im.width // 2, im.height // 2), Image.LANCZOS)


ONDE = 14  # i fotogrammi delle ondine, disegnati una volta sola


def disegna_pillola(testo: str, stile: str = "ascolto", s: float = 1.0, sotto: str = "") -> list:
    """La pillola di stato. «ascolto»: le ondine della voce; «pensa» e «guarda»: i tre punti che si accendono."""
    from PIL import Image, ImageDraw

    k = 2 * s
    colore = {"ascolto": CIANO, "guarda": ORO}.get(stile, ROSA)
    f, f2 = _font(15 * k, 1), _font(11 * k)
    prova = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    testo, sotto = pulito(testo), pulito(sotto)
    w = max(prova.textlength(testo, font=f), prova.textlength(sotto, font=f2) if sotto else 0)
    largo, alto = int(w + 78 * k), int((56 if sotto else 40) * k)
    base, m = _lastra(largo, alto, min(alto / 2, 22 * k), k, alfa=222, bordo=(colore, VIOLA))
    d = ImageDraw.Draw(base)
    d.text((m + 58 * k, m + 8 * k), testo, font=f, fill=(255, 255, 255, 255))
    if sotto:
        d.text((m + 58 * k, m + 30 * k), sotto, font=f2, fill=LILLA + (200,))
    fotogrammi = []
    for n in range(ONDE):
        im = base.copy()
        d = ImageDraw.Draw(im)
        t = n / ONDE * 2 * math.pi
        cy = m + alto / 2
        if stile == "ascolto":
            for j in range(5):
                h = (4 + 9 * (0.5 + 0.5 * math.sin(t * (1 + (j % 2)) + j * 1.3))) * k
                x = m + (18 + j * 7) * k
                d.rounded_rectangle([x, cy - h, x + 3.4 * k, cy + h], radius=1.7 * k, fill=colore + (255,))
        else:
            for j in range(3):
                a = 0.5 + 0.5 * math.sin(t - j * 0.9)
                r = (2.6 + 1.6 * a) * k
                x = m + (22 + j * 12) * k
                d.ellipse([x - r, cy - r, x + r, cy + r], fill=colore + (int(110 + 145 * a),))
        fotogrammi.append(im.resize((im.width // 2, im.height // 2), Image.LANCZOS))
    return fotogrammi


def tempo(secondi: float) -> str:
    s = max(0, int(math.ceil(secondi)))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def disegna_anello(rimasti: float, totale: float, s: float = 1.0):
    """Il timer come un anello che si consuma; negli ultimi dieci secondi diventa rosa."""
    from PIL import Image, ImageDraw, ImageFilter

    k = 2 * s
    lato = int(92 * k)
    parte = min(1.0, max(0.0, rimasti / max(1.0, totale)))
    colore = ROSSO if rimasti <= 10 else CIANO
    im = Image.new("RGBA", (lato, lato), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    a = 8 * k
    d.ellipse([a, a, lato - a, lato - a], fill=FONDO + (206,))
    b = 12 * k
    d.arc([b, b, lato - b, lato - b], 0, 360, fill=(72, 54, 104, 235), width=int(5 * k))
    if parte > 0:
        luce = Image.new("RGBA", (lato, lato), (0, 0, 0, 0))
        ImageDraw.Draw(luce).arc([b, b, lato - b, lato - b], -90, -90 + 360 * parte, fill=colore + (255,), width=int(5 * k))
        im = Image.alpha_composite(im, luce.filter(ImageFilter.GaussianBlur(4 * k)))
        im = Image.alpha_composite(im, luce)
        d = ImageDraw.Draw(im)
    t = tempo(rimasti)
    f = _font((19 if len(t) <= 5 else 14) * k, 2)
    w = d.textlength(t, font=f)
    d.text(((lato - w) / 2, lato / 2 - (13.5 if len(t) <= 5 else 10) * k), t, font=f, fill=(255, 255, 255, 255))
    return im.resize((lato // 2, lato // 2), Image.LANCZOS)


# --- Le finestrelle -----------------------------------------------------------------------------------------------------
class _Pezzo:
    """Una finestrella: le sue immagini già pronte, dove sta e fino a quando si vede."""

    def __init__(self):
        self.hwnd = None
        self.bitmap, self.misura = [], (0, 0)
        self.dove = (0, 0)
        self.fino = 0.0          # quando comincia a sparire (0 = nascosta)
        self.nata = 0.0
        self.alfa = 0
        self.mostrato = None     # l'ultima cosa consegnata a Windows: se è uguale non si rifà


class Sopra:
    """Tutto quello che sta sopra il gioco. Si comanda da qualunque filo; le finestre le tiene un filo solo."""

    def __init__(self, fuori_schermo: bool = False):
        self.fuori_schermo = fuori_schermo  # per le prove: tutto vero, ma fuori dallo schermo
        self.lato = "destra"
        self.al_tasto = None          # chiamata quando si preme il tasto rapido
        self.pezzi: dict[str, _Pezzo] = {}
        self._fatti: list = []        # cosa fare, dal filo delle finestre
        self._serratura = threading.Lock()
        self._filo = None
        self._ident = 0
        self._pronto = threading.Event()
        self._anello = None           # (fine, totale)
        self._tasto_voluto, self.tasto = "", ""
        self._riga = None             # la riga per scrivere: {"hwnd", "casella", "prima", "al_testo"}
        self._area = (0, 0, 1920, 1080)
        self._scala = 1.0

    # --- da fuori -------------------------------------------------------------------------------------------------------
    def pillola(self, testo: str, stile: str = "ascolto", secondi: float = 12, sotto: str = ""):
        self._fai(lambda: self._metti("pillola", disegna_pillola(testo, stile, self._scala, sotto), secondi))

    def togli_pillola(self):
        self._fai(lambda: self._via("pillola"))

    def scheda(self, dati: dict, secondi: float = 14):
        self._fai(lambda: (self._via("pillola"), self._metti("scheda", [disegna_scheda(dati, self._scala)], secondi)))

    def consiglio(self, testo: str, secondi: float = 45):
        self._fai(lambda: self._metti("consiglio", [disegna_consiglio(testo, self._scala)], secondi) if pulito(testo) else None)

    def anello(self, fine: float, totale: float):
        """Il conto alla rovescia sopra il gioco (0 = via)."""
        def metti():
            self._anello = (fine, max(1.0, totale)) if fine > time.time() else None
            if not self._anello:
                self._via("anello")
        self._fai(metti)

    def togli(self, cosa: str = ""):
        """«togli il consiglio», «togli tutto»."""
        self._fai(lambda: [self._via(n) for n in list(self.pezzi) if not cosa or n == cosa])

    def scrivi(self, al_testo, suggerimento: str = ""):
        """La riga per scriverle sopra il gioco. `al_testo(testo o None)`: None se ha cambiato idea (Esc)."""
        self._fai(lambda: self._apri_riga(al_testo, suggerimento))

    def usa_tasto(self, combinazione: str):
        """Il tasto rapido («alt+m»); "" = nessuno. Si tiene solo mentre c'è un gioco davanti: altrove resta libero."""
        if combinazione != self._tasto_voluto:
            self._tasto_voluto = combinazione
            self._fai(self._registra_tasto)

    def visibili(self) -> set:
        adesso = time.time()
        return {n for n, p in self.pezzi.items() if p.fino > adesso}

    def ferma(self):
        self._fai(self._finisci)
        if self._filo and self._filo is not threading.current_thread():
            self._filo.join(3)

    # --- il filo delle finestre -------------------------------------------------------------------------------------------
    def _fai(self, cosa):
        with self._serratura:
            self._fatti.append(cosa)
            if not (self._filo and self._filo.is_alive()):
                self._pronto.clear()
                self._filo = threading.Thread(target=self._ciclo, name="sopra-il-gioco", daemon=True)
                self._filo.start()
        self._pronto.wait(3)
        _u32.PostThreadMessageW(self._ident, 0x0400, 0, 0)  # sveglia

    def _ciclo(self):
        self._ident = _k32.GetCurrentThreadId()
        self._vivo = True
        msg = wintypes.MSG()
        _u32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)  # crea la coda dei messaggi di questo filo
        self._proc = WNDPROC(self._procedura)
        self._istanza = _k32.GetModuleHandleW(None)
        classe = WNDCLASSEXW()
        classe.cbSize = ctypes.sizeof(WNDCLASSEXW)
        classe.lpfnWndProc, classe.hInstance, classe.lpszClassName = self._proc, self._istanza, f"MorganaSopra{id(self)}"
        self._classe = classe.lpszClassName
        _u32.RegisterClassExW(ctypes.byref(classe))
        schermo = _u32.GetDC(None)
        self._dc = _gdi.CreateCompatibleDC(schermo)
        _u32.ReleaseDC(None, schermo)
        self._pronto.set()
        fermo_dal = time.time()
        while self._vivo:
            with self._serratura:
                fatti, self._fatti = self._fatti, []
            for f in fatti:
                try:
                    f()
                except Exception:  # noqa: BLE001 - un disegno sbagliato non ferma gli altri
                    log.exception("Sopra il gioco")
            attesa = self._disegna()
            if attesa < 1000 or self._riga or self._tasto_voluto:
                fermo_dal = time.time()
            elif time.time() - fermo_dal > 20:  # niente da mostrare e nessun tasto da ascoltare: il filo finisce
                with self._serratura:
                    if not self._fatti:
                        self._vivo = False
                        break
            _u32.MsgWaitForMultipleObjects(0, None, False, int(attesa), 0x04FF)
            while _u32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                if msg.message == 0x0312:  # WM_HOTKEY
                    self._premuto()
                    continue
                if self._riga and msg.message == 0x0100 and msg.hWnd == self._riga["casella"]:
                    if msg.wParam in (0x0D, 0x1B):  # Invio o Esc
                        self._chiudi_riga(msg.wParam == 0x0D)
                        continue
                _u32.TranslateMessage(ctypes.byref(msg))
                _u32.DispatchMessageW(ctypes.byref(msg))
        self._pulisci()

    def _finisci(self):
        self._vivo = False

    def _pulisci(self):
        if self.tasto:
            _u32.UnregisterHotKey(None, 1)
            self.tasto = ""
        if self._riga:
            self._chiudi_riga(False)
        for p in self.pezzi.values():
            for b in p.bitmap:
                _gdi.DeleteObject(b)
            if p.hwnd:
                _u32.DestroyWindow(p.hwnd)
        self.pezzi = {}
        _gdi.DeleteDC(self._dc)

    def _procedura(self, hwnd, m, w, l):
        if m == 0x0133 and self._riga:  # WM_CTLCOLOREDIT: la riga per scrivere, chiara su viola scuro
            _gdi.SetTextColor(w, 0xFFFFFF)
            _gdi.SetBkColor(w, 0x3A1226)
            return self._riga["pennello"]
        if m == 0x0006 and (w & 0xFFFF) == 0 and self._riga and hwnd == self._riga["hwnd"] and self._riga.get("viva"):
            self._fai_dopo_perdita()  # ha cliccato altrove: la riga si chiude
        return _u32.DefWindowProcW(hwnd, m, w, l)

    def _fai_dopo_perdita(self):
        with self._serratura:
            self._fatti.append(lambda: self._chiudi_riga(False))

    def _registra_tasto(self):
        if self.tasto:
            _u32.UnregisterHotKey(None, 1)
            self.tasto = ""
        voluto = self._tasto_voluto
        if not voluto:
            return
        pezzi = voluto.lower().split("+")
        codice = TASTI.get(pezzi[-1])
        if not codice:
            log.warning("Tasto rapido «%s» non valido", voluto)
            return
        mod = sum(MOD.get(p, 0) for p in pezzi[:-1])
        if _u32.RegisterHotKey(None, 1, mod | SENZA_RIPETERE, codice):
            self.tasto = voluto
        else:
            log.info("Il tasto %s lo usa già un altro programma", voluto)

    def _premuto(self):
        if self.al_tasto:
            threading.Thread(target=self.al_tasto, name="tasto-rapido", daemon=True).start()

    def _dove_giochi(self):
        """Lo schermo della finestra che si sta usando, e quanto Windows ingrandisce lì."""
        info = _Schermo(cbSize=ctypes.sizeof(_Schermo))
        davanti = _u32.GetForegroundWindow()
        if _u32.GetMonitorInfoW(_u32.MonitorFromWindow(davanti, 1), ctypes.byref(info)):
            r = info.rcMonitor
            self._area = (r.left, r.top, r.right, r.bottom)
        try:
            dpi = _u32.GetDpiForWindow(davanti) or _u32.GetDpiForSystem()
        except (AttributeError, OSError):
            dpi = 96
        alto = self._area[3] - self._area[1]
        # su uno schermo grande senza ingrandimento (1440p, 4K) le scritte crescono da sole: si leggono da lontano
        self._scala = max(0.9, dpi / 96, alto / 1080 * 0.95)

    def _finestra(self, nome: str) -> _Pezzo:
        p = self.pezzi.get(nome)
        if p is None:
            p = self.pezzi[nome] = _Pezzo()
            p.hwnd = _u32.CreateWindowExW(WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
                                          self._classe, "", WS_POPUP, 0, 0, 10, 10, None, None, self._istanza, None)
            if not p.hwnd:
                raise OSError("finestrella non creata")
            try:
                _u32.SetWindowDisplayAffinity(p.hwnd, WDA_EXCLUDEFROMCAPTURE)
            except (AttributeError, OSError):
                pass
        return p

    def _bitmap(self, im):
        from PIL import Image, ImageChops

        info = BITMAPINFOHEADER()
        info.biSize, info.biWidth, info.biHeight = ctypes.sizeof(BITMAPINFOHEADER), im.width, -im.height
        info.biPlanes, info.biBitCount = 1, 32
        bits = ctypes.c_void_p()
        bmp = _gdi.CreateDIBSection(self._dc, ctypes.byref(info), 0, ctypes.byref(bits), None, 0)
        r, g, b, a = im.split()
        dati = Image.merge("RGBA", [ImageChops.multiply(c, a) for c in (b, g, r)] + [a]).tobytes()
        ctypes.memmove(bits, dati, len(dati))
        return bmp

    def _metti(self, nome: str, immagini: list, secondi: float, ferma: bool = False):
        if not ferma:
            self._dove_giochi()
        p = self._finestra(nome)
        for b in p.bitmap:
            _gdi.DeleteObject(b)
        p.bitmap = [self._bitmap(i) for i in immagini]
        p.misura = immagini[0].size
        adesso = time.time()
        if p.fino <= adesso:
            p.nata = adesso
        p.fino = adesso + secondi
        p.mostrato = None

    def _via(self, nome: str):
        p = self.pezzi.get(nome)
        if p and p.fino > time.time():
            p.fino = time.time()

    def _posti(self):
        """Il consiglio in alto al centro, la pillola sotto di lui, il riquadro di lato e l'anello sopra il riquadro."""
        x0, y0, x1, y1 = self._area
        s = self._scala
        y = y0 + int(16 * s)
        adesso = time.time()
        for nome in ("consiglio", "pillola"):
            p = self.pezzi.get(nome)
            if p and p.alfa + (p.fino > adesso) > 0:
                p.dove = ((x0 + x1 - p.misura[0]) // 2, y)
                y += p.misura[1] - int(20 * s)
        lato = lambda w: x1 - w - int(10 * s) if self.lato != "sinistra" else x0 + int(10 * s)  # noqa: E731
        a, p = self.pezzi.get("anello"), self.pezzi.get("scheda")
        y = y0 + int((y1 - y0) * 0.16)
        if a:
            a.dove = (lato(a.misura[0]), y)
            if a.fino > adesso:
                y += a.misura[1] + int(4 * s)
        if p:
            p.dove = (lato(p.misura[0]), min(y, y1 - p.misura[1] - int(20 * s)))

    def _disegna(self) -> int:
        """Porta avanti le comparse e le sparizioni. Restituisce tra quanti millesimi rifarlo."""
        adesso = time.time()
        attesa = 1000
        if self._anello:
            fine, totale = self._anello
            rimasti = fine - adesso
            if rimasti <= -2:
                self._anello = None
                self._via("anello")
            else:
                p = self.pezzi.get("anello")
                scritto = (int(math.ceil(max(0, rimasti))), totale, self._scala)
                if p is None or getattr(p, "scritto", None) != scritto:
                    if p is None or p.fino <= adesso:
                        self._dove_giochi()
                    self._metti("anello", [disegna_anello(max(0, rimasti), totale, self._scala)], 3, ferma=True)
                    self.pezzi["anello"].scritto = scritto
                self.pezzi["anello"].fino = adesso + 3
                attesa = 200
        self._posti()
        for nome, p in self.pezzi.items():
            if not p.bitmap:
                continue
            entra = min(1.0, (adesso - p.nata) / 0.22) if p.fino > adesso else 1.0
            esce = 1.0 if p.fino > adesso else max(0.0, 1 - (adesso - p.fino) / 0.35)
            forza = (1 - (1 - entra) ** 3) * esce
            if forza <= 0:
                if p.alfa:
                    _u32.ShowWindow(p.hwnd, SW_HIDE)
                    p.alfa, p.mostrato = 0, None
                    for b in p.bitmap:
                        _gdi.DeleteObject(b)
                    p.bitmap = []
                continue
            quale = int(adesso * 16) % len(p.bitmap)
            scivola = int((1 - forza) * 14 * self._scala)
            x, y = p.dove
            if nome in ("consiglio", "pillola"):
                y -= scivola
            else:
                x += scivola if self.lato != "sinistra" else -scivola
            alfa = max(1, int(255 * forza))
            stato = (quale, x, y, alfa)
            if stato != p.mostrato:
                self._consegna(p, p.bitmap[quale], x, y, alfa)
                if not p.alfa:
                    _u32.SetWindowPos(p.hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)  # davanti a tutto, senza fuoco
                    _u32.ShowWindow(p.hwnd, SW_SHOWNOACTIVATE)
                p.alfa, p.mostrato = alfa, stato
            attesa = min(attesa, 16 if forza < 1 else 62 if len(p.bitmap) > 1 else max(20, min(1000, int((p.fino - adesso) * 1000) + 5)))
        return attesa

    def _consegna(self, p: _Pezzo, bitmap, x: int, y: int, alfa: int):
        vecchia = _gdi.SelectObject(self._dc, bitmap)
        schermo = _u32.GetDC(None)
        dove = wintypes.POINT(FUORI, FUORI) if self.fuori_schermo else wintypes.POINT(x, y)
        misura, origine = wintypes.SIZE(*p.misura), wintypes.POINT(0, 0)
        miscela = BLENDFUNCTION(0, 0, alfa, 1)
        _u32.UpdateLayeredWindow(p.hwnd, schermo, ctypes.byref(dove), ctypes.byref(misura), self._dc, ctypes.byref(origine),
                                 0, ctypes.byref(miscela), ULW_ALPHA)
        _u32.ReleaseDC(None, schermo)
        _gdi.SelectObject(self._dc, vecchia)

    # --- la riga per scriverle ----------------------------------------------------------------------------------------------
    def _apri_riga(self, al_testo, suggerimento: str):
        if self._riga:
            return
        self._dove_giochi()
        prima = _u32.GetForegroundWindow()
        s = self._scala
        x0, y0, x1, _ = self._area
        largo, alto = int(520 * s), int(48 * s)
        x, y = (x0 + x1 - largo) // 2, y0 + int(26 * s)
        if self.fuori_schermo:
            x = y = FUORI
        hwnd = _u32.CreateWindowExW(WS_EX_LAYERED | WS_EX_TOPMOST | WS_EX_TOOLWINDOW, self._classe, "Scrivi a Morgana", WS_POPUP,
                                    x, y, largo, alto, None, None, self._istanza, None)
        _u32.SetLayeredWindowAttributes(hwnd, 0, 244, 2)
        _u32.SetWindowRgn(hwnd, _gdi.CreateRoundRectRgn(0, 0, largo + 1, alto + 1, alto, alto), True)
        pennello = _gdi.CreateSolidBrush(0x3A1226)
        _u32.SetClassLongPtrW(hwnd, -10, ctypes.c_void_p(pennello))  # il fondo della finestrella
        carattere = _gdi.CreateFontW(-int(18 * s), 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")
        casella = _u32.CreateWindowExW(0, "EDIT", "", 0x40000000 | 0x10000000 | 0x0080, int(26 * s), int(11 * s),
                                       largo - int(52 * s), int(27 * s), hwnd, None, self._istanza, None)
        _u32.SendMessageW(casella, 0x0030, carattere, 1)  # WM_SETFONT
        _u32.SendMessageW(casella, 0x00C5, 300, 0)        # al massimo 300 lettere
        testo = ctypes.create_unicode_buffer(suggerimento or "Chiedimi qualcosa sul gioco e premi Invio")
        _u32.SendMessageW(casella, 0x1501, 1, ctypes.cast(testo, ctypes.c_void_p).value)  # il suggerimento in grigio
        self._riga = {"hwnd": hwnd, "casella": casella, "prima": prima, "al_testo": al_testo, "pennello": pennello,
                      "carattere": carattere, "viva": False}
        _u32.ShowWindow(hwnd, 5 if not self.fuori_schermo else SW_SHOWNOACTIVATE)
        if not self.fuori_schermo:
            _u32.SetForegroundWindow(hwnd)
            _u32.SetFocus(casella)
        self._riga["viva"] = True

    def _chiudi_riga(self, invio: bool):
        riga, self._riga = self._riga, None
        if not riga:
            return
        testo = ctypes.create_unicode_buffer(400)
        _u32.GetWindowTextW(riga["casella"], testo, 400)
        if riga["prima"] and not self.fuori_schermo and _u32.GetForegroundWindow() == riga["hwnd"]:
            _u32.SetForegroundWindow(riga["prima"])  # la tastiera torna al gioco
        _u32.DestroyWindow(riga["hwnd"])
        _gdi.DeleteObject(riga["carattere"])
        _gdi.DeleteObject(riga["pennello"])
        detto = testo.value.strip() if invio else None
        threading.Thread(target=riga["al_testo"], args=(detto,), daemon=True).start()


sopra = Sopra()
