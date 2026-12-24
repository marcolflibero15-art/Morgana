"""La foto di un modello 3D fatta senza scheda video: serve a chi lo progetta per vedere com'è venuto e correggerlo.

Un progetto scritto a numeri può essere giusto sulla carta e brutto da vedere. Qui i pezzi si disegnano da più lati (e smontati,
per vedere dentro) in una sola immagine, che si confronta con le foto dell'oggetto vero. Solo numpy e pillow: va su ogni PC.
"""
import io
import math

import numpy as np

LUCE = np.array([0.25, 0.45, 0.86])  # viene da dietro le spalle di chi guarda, un po' dall'alto
VISTE = {"davanti": (0, 8), "di tre quarti": (35, 22), "da dietro": (215, 25), "di lato": (90, 8), "dall'alto": (0, 78)}


def _rgb(c, base=(0.6, 0.66, 0.74)):
    c = str(c or "").lstrip("#")
    try:
        return tuple(int(c[k:k + 2], 16) / 255 for k in (0, 2, 4)) if len(c) == 6 else base
    except ValueError:
        return base


def _guarda(giro, alto):
    """Le tre direzioni dell'immagine (destra, su, verso chi guarda) per una vista."""
    a, b = math.radians(giro), math.radians(alto)
    verso = np.array([math.sin(a) * math.cos(b), math.sin(b), math.cos(a) * math.cos(b)])
    destra = np.array([math.cos(a), 0, -math.sin(a)])
    return np.stack([destra, np.cross(verso, destra), verso])


def _riempi(xy, z, n, pr, ch):
    """Scrive i triangoli (in punti dell'immagine) nella mappa delle distanze pr e in quella di chi si vede ch, riga per riga."""
    if not len(xy):
        return
    ordine = np.argsort(z.mean(1), kind="stable")  # i più vicini per ultimi: chi scrive dopo di solito ha ragione
    xy, z = xy[ordine], z[ordine]
    d1, d2 = xy[:, 1] - xy[:, 0], xy[:, 2] - xy[:, 0]
    area = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
    area = np.where(np.abs(area) < 1e-9, 1e-9, area)
    zx = ((z[:, 1] - z[:, 0]) * d2[:, 1] - (z[:, 2] - z[:, 0]) * d1[:, 1]) / area
    zy = ((z[:, 2] - z[:, 0]) * d1[:, 0] - (z[:, 1] - z[:, 0]) * d2[:, 0]) / area
    y0 = np.clip(np.ceil(xy[:, :, 1].min(1) - 0.5), 0, n).astype(int)
    y1 = np.clip(np.floor(xy[:, :, 1].max(1) - 0.5) + 1, 0, n).astype(int)
    righe = np.maximum(y1 - y0, 0)
    t = np.repeat(np.arange(len(xy)), righe)
    y = y0[t] + np.arange(len(t)) - np.repeat(np.cumsum(righe) - righe, righe)
    Y = y + 0.5
    sx, dx = np.full(len(t), np.inf), np.full(len(t), -np.inf)
    for i, j in ((0, 1), (1, 2), (2, 0)):
        p, q = xy[t, i], xy[t, j]
        alto = q[:, 1] - p[:, 1]
        tocca = (np.minimum(p[:, 1], q[:, 1]) <= Y) & (np.maximum(p[:, 1], q[:, 1]) >= Y) & (np.abs(alto) > 1e-12)
        x = p[:, 0] + (Y - p[:, 1]) * (q[:, 0] - p[:, 0]) / np.where(tocca, alto, 1)
        sx, dx = np.where(tocca, np.minimum(sx, x), sx), np.where(tocca, np.maximum(dx, x), dx)
    buone = np.isfinite(sx) & np.isfinite(dx)
    t, y, sx, dx = t[buone], y[buone], sx[buone], dx[buone]
    a, b = np.clip(np.ceil(sx - 0.5), 0, n).astype(int), np.clip(np.floor(dx - 0.5) + 1, 0, n).astype(int)
    quanti = np.maximum(b - a, 0)
    somma, inizio = np.cumsum(quanti), 0
    if not len(somma):
        return
    for fine in np.unique(np.r_[np.searchsorted(somma, np.arange(1, int(somma[-1]) // 4_000_000 + 1) * 4_000_000) + 1, len(t)]):
        q = quanti[inizio:fine]
        r = np.repeat(np.arange(inizio, fine), q)
        x = a[r] + np.arange(len(r)) - np.repeat(np.cumsum(q) - q, q)
        k = t[r]
        zz = z[k, 0] + zx[k] * (x + 0.5 - xy[k, 0, 0]) + zy[k] * (y[r] + 0.5 - xy[k, 0, 1])
        chiave, chi = y[r] * n + x, ordine[k]
        while len(chiave):  # si riscrive finché ogni punto ha la faccia più vicina
            meglio = zz > pr[chiave] + 1e-9
            chiave, zz, chi = chiave[meglio], zz[meglio], chi[meglio]
            pr[chiave] = zz
            ch[chiave] = chi
        inizio = fine


def disegna(maglie, giro=35, alto=22, lato=460, sfondo=(1.0, 1.0, 1.0)) -> np.ndarray:
    """Un'immagine lato x lato (0-1) dei pezzi. maglie: [(vertici, facce in fuori, colore, trasparenza)]."""
    n, R = lato * 2, _guarda(giro, alto)  # disegnata al doppio e poi ridotta: i bordi escono lisci
    tutti = np.vstack([m[0] for m in maglie]) @ R.T
    lo, hi = tutti.min(0), tutti.max(0)
    scala, centro = n * 0.9 / max(hi[0] - lo[0], hi[1] - lo[1], 1e-9), (lo + hi) / 2
    fuori = np.empty((n, n, 3))
    fuori[:] = sfondo
    piatta = fuori.reshape(-1, 3)
    solidi, vetri = [m for m in maglie if m[3] >= 1], [m for m in maglie if m[3] < 1]
    profondo, chi = np.full(n * n, -np.inf), np.full(n * n, -1)
    for gruppo in ([solidi] if solidi else []) + [[v] for v in vetri]:
        vetro = gruppo[0][3] < 1
        tri, tinta, numero = [], [], []
        for k, (v, f, colore, _) in enumerate(gruppo):
            t = (np.asarray(v, float) @ R.T)[f]
            nr = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
            davanti = nr[:, 2] > 0  # le facce girate dall'altra parte non si vedono mai: la pelle è chiusa
            t, nr = t[davanti], nr[davanti]
            nr /= np.maximum(np.linalg.norm(nr, axis=1), 1e-12)[:, None]
            c = np.array(_rgb(colore))
            lucida = np.clip((nr @ LUCE + 0.45) / 1.45, 0, 1)  # morbida: un lato bianco resta bianco anche di sbieco
            riflesso = np.clip(nr @ LUCE, 0, 1) ** 24
            tinta.append(np.clip(c * (0.36 + 0.68 * lucida[:, None]) + riflesso[:, None] * 0.22, 0, 1))
            tri.append(t)
            numero.append(np.full(len(t), k))
        t, tinta, numero = np.vstack(tri), np.vstack(tinta), np.concatenate(numero)
        if not len(t):
            continue
        pr, ch = (np.full(n * n, -np.inf), np.full(n * n, -1)) if vetro else (profondo, chi)
        _riempi((t[:, :, :2] - centro[:2]) * scala * [1, -1] + n / 2, t[:, :, 2], n, pr, ch)
        dove = np.nonzero(ch >= 0)[0]
        if vetro:
            dove = dove[pr[dove] > profondo[dove]]
            piatta[dove] = piatta[dove] * 0.55 + tinta[ch[dove]] * 0.45
            continue
        piatta[dove] = tinta[ch[dove]]
        mappa = np.where(ch >= 0, numero[np.maximum(ch, 0)], -1).reshape(n, n)
        prof = np.where(ch >= 0, pr, lo[2] - (hi[2] - lo[2] + 1)).reshape(n, n)
        salto, bordo = (hi - lo).max() * 0.02, np.zeros((n, n), bool)  # una linea dove finisce un pezzo e ne comincia un altro
        bordo[1:] |= (np.diff(mappa, axis=0) != 0) | (np.abs(np.diff(prof, axis=0)) > salto)
        bordo[:, 1:] |= (np.diff(mappa, axis=1) != 0) | (np.abs(np.diff(prof, axis=1)) > salto)
        fuori[bordo] *= 0.45
    return fuori.reshape(lato, 2, lato, 2, 3).mean((1, 3))


def apri(pezzi) -> list:
    """Quanto spostare ogni pezzo perché si vedano tutti, sfilandoli dalla parte da cui escono: un vettore per pezzo."""
    from .forme_3d import LATI

    punti = [np.vstack([v for v, _, _ in p["solidi"]]) for p in pezzi]
    tutto = np.vstack(punti)
    grande = float(np.ptp(tutto, axis=0).max())
    file: dict = {}
    for i, p in enumerate(pezzi):
        lato = str(p["dati"].get("esce") or "").lower().strip()
        file.setdefault(lato if lato in LATI else "davanti", []).append(i)
    via = [np.zeros(3) for _ in pezzi]
    for lato, chi in file.items():
        asse, verso = LATI[lato]
        # il più esterno va più lontano, e nessuno copre quello prima
        chi.sort(key=lambda i: verso * punti[i][:, asse].mean())
        fine = None
        for i in chi:
            a, b = (verso * punti[i][:, asse]).min(), (verso * punti[i][:, asse]).max()
            via[i][asse] = verso * max(0.0, grande * 0.22 if fine is None else fine + grande * 0.05 - a)
            fine = b + abs(via[i][asse])
    return via


def _maglie(pezzi, via=None):
    fuori = []
    for i, p in enumerate(pezzi):
        vetro = "vetro" in str(p["dati"].get("finitura") or "").lower() or "traspar" in str(p["dati"].get("finitura") or "").lower()
        for (v, f, _), tinta in zip(p["solidi"], p.get("tinte") or [None] * len(p["solidi"])):
            fuori.append((v + (via[i] if via else 0), f, tinta or p["dati"].get("colore"), 0.45 if vetro and not tinta else 1.0))
    return fuori


def _scrivi(tela, x, y, testo, misura=17, colore=(20, 24, 32)):
    from PIL import ImageDraw, ImageFont

    try:
        carattere = ImageFont.load_default(misura)
    except TypeError:
        carattere = ImageFont.load_default()
    ImageDraw.Draw(tela).text((x, y), testo, fill=colore, font=carattere)


def foglio(pezzi, lato=390):
    """Il modello visto da davanti, di tre quarti, da dietro, di lato, dall'alto e smontato, e sotto i pezzi uno per uno col loro
    nome: una sola immagine (PIL)."""
    from PIL import Image

    maglie, viste = _maglie(pezzi), list(VISTE.items())
    diversi = {id(p["dati"]): p for p in reversed(pezzi)}  # le copie sono tutte uguali: ne basta una
    singoli, piccolo = [p for p in pezzi if diversi.get(id(p["dati"])) is p][:18], lato // 2
    righe = math.ceil(len(singoli) / 6)
    tela = Image.new("RGB", (lato * 3, (lato + 24) * 2 + righe * (piccolo + 20)), "white")
    quadri = [(nome, disegna(maglie, *v, lato)) for nome, v in viste]
    quadri.append(("smontato", disegna(_maglie(pezzi, apri(pezzi)), 35, 18, lato)))
    for k, (nome, q) in enumerate(quadri):
        x, y = (k % 3) * lato, (k // 3) * (lato + 24)
        tela.paste(Image.fromarray((np.clip(q, 0, 1) * 255).astype(np.uint8)), (x, y + 24))
        _scrivi(tela, x + 8, y + 3, nome)
    for k, p in enumerate(singoli):
        x, y = (k % 6) * piccolo, (lato + 24) * 2 + (k // 6) * (piccolo + 20)
        q = disegna(_maglie([p]), 35, 22, piccolo - 6, (0.94, 0.95, 0.97))
        tela.paste(Image.fromarray((np.clip(q, 0, 1) * 255).astype(np.uint8)), (x + 3, y + 20))
        _scrivi(tela, x + 6, y + 3, p["nome"][:26], 12)
    return tela


def confronto(versioni, lato=300):
    """Più versioni dello stesso modello, una riga ciascuna con lo stesso nome della scelta («VERSIONE 1», …)."""
    from PIL import Image

    viste = list(VISTE.items())
    tela = Image.new("RGB", (lato * len(viste), (lato + 26) * len(versioni)), "white")
    for r, pezzi in enumerate(versioni):
        maglie, y = _maglie(pezzi), r * (lato + 26)
        for k, (nome, v) in enumerate(viste):
            q = disegna(maglie, *v, lato)
            tela.paste(Image.fromarray((np.clip(q, 0, 1) * 255).astype(np.uint8)), (k * lato, y + 26))
            _scrivi(tela, k * lato + 8, y + 4, f"VERSIONE {r + 1}, {nome}" if k == 0 else nome)
    return tela


def jpeg(tela, qualita=86) -> bytes:
    b = io.BytesIO()
    tela.convert("RGB").save(b, "JPEG", quality=qualita)
    return b.getvalue()
