"""Le forme con cui si progettano gli oggetti fatti di componenti (vedi modello_a_pezzi.py).

Ogni forma dà uno o più solidi: i triangoli (la pelle chiusa, girata in fuori) e la domanda «questo punto è dentro?», che serve
a controllare che i pezzi si tocchino senza entrare uno nell'altro. Gli spigoli escono smussati di poco da soli: gli oggetti
veri non hanno mai lo spigolo a lama, ed è quello che prende la luce. Solo numpy (le scritte usano i caratteri di matplotlib).
"""
import math
import re

import numpy as np

from . import capacita_attrezzi as attrezzi

LATI = {"sopra": (1, 1), "sotto": (1, -1), "destra": (0, 1), "sinistra": (0, -1), "davanti": (2, 1), "dietro": (2, -1)}
PIANI = {"xy": (0, 1, 2), "xz": (0, 2, 1), "zy": (2, 1, 0), "yz": (1, 2, 0)}


# --- Piccoli attrezzi --------------------------------------------------------------------------------------------------------
def _v(x, n=3, base=0.0):
    x = [float(k) for k in (x if isinstance(x, (list, tuple, np.ndarray)) else [x] * n)][:n]
    if not all(math.isfinite(k) and abs(k) < 1e6 for k in x):
        raise ValueError("numeri fuori misura")
    return np.array(x + [base] * (n - len(x)))


def _dentro_poligono(px, py, poli):
    si = np.zeros(px.shape, bool)
    for (x1, y1), (x2, y2) in zip(poli, np.roll(poli, -1, 0)):
        taglia = (y1 > py) != (y2 > py)
        if y1 != y2:
            si ^= taglia & (px < (x2 - x1) * (py - y1) / (y2 - y1) + x1)
    return si


def _area(p):
    x, y = p[:, 0], p[:, 1]
    return float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y) / 2)


def _antiorario(p):
    p = np.asarray(p, float)
    return p if _area(p) >= 0 else p[::-1]


def _in_fuori(v, f):  # le facce girate verso l'esterno (il volume col segno giusto)
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    return f if float(np.sum(np.einsum("ij,ij->i", a, np.cross(b, c)))) >= 0 else f[:, ::-1]


def _assi(asse, dominante=False):
    """Due direzioni attorno a un asse. dominante: larghezza e profondità come le direbbe una persona (x e z per un asse in piedi)."""
    if dominante:
        k = int(np.argmax(np.abs(asse)))
        u = np.eye(3)[{0: 2, 1: 0, 2: 0}[k]]
        u = u - asse * (u @ asse)
        u /= np.linalg.norm(u)
        w = np.cross(asse, u)
        return u, (w if w @ np.eye(3)[{0: 1, 1: 2, 2: 1}[k]] >= 0 else -w)
    u = np.cross(asse, [0, 1, 0] if abs(asse[1]) < 0.9 else [1, 0, 0])
    u /= np.linalg.norm(u)
    return u, np.cross(asse, u)


COLORI = {"nero": "#1b1c20", "bianc": "#f5f5f2", "gris": "#8b9099", "grigi": "#8b9099", "argent": "#c5cad1", "oro": "#d4a62a", "dorat": "#d4a62a", "ottone": "#c9a13b",
          "rame": "#b87345", "bronz": "#8c6a3f", "ross": "#c62828", "bordeaux": "#7a1f2b", "arancion": "#ee7a1c", "giall": "#f3c623", "verd": "#2e8b4a", "azzurr": "#5bb0e6",
          "blu": "#2456b8", "viola": "#7043b5", "rosa": "#ec8fb4", "marron": "#6f4a2d", "legno": "#a87443", "beige": "#d9c7a3", "crema": "#efe6cf", "trasparent": "#d6e6ee",
          "acciaio": "#b9bfc7", "allumini": "#c9ced4", "black": "#1b1c20", "white": "#f5f5f2", "red": "#c62828", "green": "#2e8b4a", "blue": "#2456b8", "yellow": "#f3c623",
          "gray": "#8b9099", "grey": "#8b9099", "silver": "#c5cad1", "gold": "#d4a62a", "brown": "#6f4a2d", "orange": "#ee7a1c"}


def tinta(c) -> str | None:
    """Un colore scritto in uno dei tanti modi (#abc, #aabbcc, rgb(…), «rosso scuro») come #rrggbb. None se non è un colore."""
    if isinstance(c, (list, tuple)) and len(c) >= 3:
        try:
            x = [float(k) for k in c[:3]]
        except (TypeError, ValueError):
            return None
        k = 255 if max(x) <= 1 else 1
        return "#" + "".join(f"{int(min(max(y * k, 0), 255)):02x}" for y in x)
    c = str(c or "").strip().lower()
    m = re.search(r"#?\b([0-9a-f]{6})(?:[0-9a-f]{2})?\b", c) or re.search(r"#([0-9a-f]{3})\b", c)
    if m:
        return "#" + (m[1] if len(m[1]) == 6 else "".join(x * 2 for x in m[1]))
    m = re.match(r"rgba?\(\s*(\d+)\D+(\d+)\D+(\d+)", c)
    if m:
        return "#" + "".join(f"{min(int(x), 255):02x}" for x in m.groups())
    trovato = next((v for k, v in COLORI.items() if re.search(r"\b" + k, c)), None)
    if trovato and re.search(r"scur|dark", c):
        trovato = "#" + "".join(f"{int(int(trovato[k:k + 2], 16) * 0.6):02x}" for k in (1, 3, 5))
    elif trovato and re.search(r"chiar|light", c):
        trovato = "#" + "".join(f"{int(255 - (255 - int(trovato[k:k + 2], 16)) * 0.55):02x}" for k in (1, 3, 5))
    return trovato


# --- Contorni: triangoli, buchi, smussi ------------------------------------------------------------------------------------------
def _taglia(a, b, p, q):
    """Il tratto a-b tocca uno dei tratti p-q? (quelli che partono da a o da b non contano)"""
    if not len(p):
        return False
    croce = lambda o, u, w: (u[..., 0] - o[..., 0]) * (w[..., 1] - o[..., 1]) - (u[..., 1] - o[..., 1]) * (w[..., 0] - o[..., 0])  # noqa: E731
    uguali = lambda x, y: np.all(np.abs(x - y) < 1e-9, axis=-1)  # noqa: E731
    suoi = uguali(p, a) | uguali(q, a) | uguali(p, b) | uguali(q, b)
    A, B = a[None], b[None]
    attraversa = (croce(A, B, p) * croce(A, B, q) <= 0) & (croce(p, q, A) * croce(p, q, B) <= 0)
    return bool(np.any(attraversa & ~suoi))


def _nell_angolo(a, b, c, x):
    """Da b, andando verso x, si resta dentro il contorno? (dove due tagli partono dallo stesso punto ne vale uno solo)"""
    s = lambda u, w, z: (w[0] - u[0]) * (z[1] - u[1]) - (w[1] - u[1]) * (z[0] - u[0])  # noqa: E731
    if s(a, b, c) > 0:
        return s(a, b, x) > 0 and s(b, c, x) > 0
    return not (s(c, b, x) >= 0 and s(b, a, x) >= 0)


def _triangoli(contorni):
    """I triangoli di un contorno con i suoi buchi. contorni: [fuori in senso antiorario, buco in senso orario, …]."""
    punti = np.vstack(contorni)
    inizi = np.cumsum([0] + [len(c) for c in contorni])
    giro = list(range(len(contorni[0])))
    p = punti.copy()
    q = np.vstack([np.roll(c, -1, 0) for c in contorni])
    for k in sorted(range(1, len(contorni)), key=lambda i: -contorni[i][:, 0].max()):  # ogni buco si apre con un taglio verso fuori
        h = np.arange(inizi[k], inizi[k + 1])
        d = np.linalg.norm(punti[giro][:, None] - punti[h][None], axis=2)
        for n in np.argsort(d, axis=None)[:600]:
            i, j = divmod(int(n), len(h))
            if _nell_angolo(punti[giro[i - 1]], punti[giro[i]], punti[giro[(i + 1) % len(giro)]], punti[h[j]]) and not _taglia(punti[giro[i]], punti[h[j]], p, q):
                break
        else:
            raise ValueError("un foro esce dal contorno")
        p, q = np.vstack([p, punti[giro[i]][None]]), np.vstack([q, punti[h[j]][None]])
        giro = giro[:i + 1] + h[j:].tolist() + h[:j + 1].tolist() + giro[i:]
    voluta, tri = sum(_area(c) for c in contorni), []
    while len(giro) > 3:
        x = punti[giro]
        prima, dopo = np.roll(x, 1, 0), np.roll(x, -1, 0)
        convesso = (x[:, 0] - prima[:, 0]) * (dopo[:, 1] - prima[:, 1]) - (x[:, 1] - prima[:, 1]) * (dopo[:, 0] - prima[:, 0])
        trovato = False
        for stretto in (False, True):
            for k in np.nonzero(convesso > (0 if stretto else 1e-12))[0]:
                A, B, C = prima[k], x[k], dopo[k]
                s = lambda U, V: (V[0] - U[0]) * (x[:, 1] - U[1]) - (V[1] - U[1]) * (x[:, 0] - U[0])  # noqa: E731
                e = 1e-9 if stretto else 0
                altri = (s(A, B) >= e) & (s(B, C) >= e) & (s(C, A) >= e)
                for P in (A, B, C):
                    altri &= np.abs(x - P).sum(axis=1) > 1e-9
                if altri.any():
                    continue
                tri.append((giro[k - 1], giro[k], giro[(k + 1) % len(giro)]))
                giro.pop(int(k))
                trovato = True
                break
            if trovato:
                break
        if not trovato:
            piatti = np.nonzero(np.abs(convesso) <= 1e-12)[0]  # punti in fila: non fanno triangolo, ma la pelle resta chiusa
            if not len(piatti):
                raise ValueError("un contorno che si incrocia da solo")
            k = int(piatti[0])
            tri.append((giro[k - 1], giro[k], giro[(k + 1) % len(giro)]))
            giro.pop(k)
    tri.append(tuple(giro))
    t = np.array(tri, int)
    a, b, c = punti[t[:, 0]], punti[t[:, 1]], punti[t[:, 2]]
    fatta = float(np.abs((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])).sum() / 2)
    if abs(fatta - voluta) > max(voluta * 0.004, 1e-9):
        raise ValueError("un contorno che si incrocia da solo")
    return t


def _rientra(p, d):
    """Il contorno spostato di d verso il materiale (in dentro per il bordo, in fuori per un foro)."""
    a, b = p - np.roll(p, 1, 0), np.roll(p, -1, 0) - p
    a, b = (x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12) for x in (a, b))
    n1, n2 = np.c_[-a[:, 1], a[:, 0]], np.c_[-b[:, 1], b[:, 0]]
    return p + (n1 + n2) / np.maximum(1 + (n1 * n2).sum(1), 0.35)[:, None] * d


def _pulito(p, minimo=1e-6):
    p = np.asarray(p, float)
    return p[np.linalg.norm(p - np.roll(p, 1, 0), axis=1) > minimo]


def _prisma(contorni, spessore, smusso=0.0, quali=(True, True)):
    """Un contorno (o [contorno, foro, …]) in (u, v) con uno spessore lungo w, centrato. smusso: quanto togliere agli spigoli
    (se non ci sta, meno); quali: gli spigoli sotto e sopra."""
    if isinstance(contorni, np.ndarray) or not isinstance(contorni[0], np.ndarray) and np.ndim(contorni[0][0]) == 0:
        contorni = [contorni]
    giusti = [_antiorario(_pulito(contorni[0]))] + [_antiorario(_pulito(c))[::-1] for c in contorni[1:]]
    if len(giusti[0]) < 3 or _area(giusti[0]) < 1e-9:
        raise ValueError("un contorno senza superficie")
    tri = None
    s = min(max(smusso, 0), spessore * 0.45)
    for _ in range(4):
        if s <= spessore * 1e-3:
            break
        try:
            dentro = [_rientra(c, s) for c in giusti]
            if _area(dentro[0]) < _area(giusti[0]) * 0.3 or any(_area(c) >= 0 for c in dentro[1:]):
                raise ValueError
            tri = _triangoli(dentro)
            _triangoli([_rientra(c, s * 0.5) for c in giusti])
            break
        except ValueError:
            tri, s = None, s / 2.5
    if tri is None:
        s, tri = 0.0, _triangoli(giusti)
    h, livelli = spessore / 2, []
    tondo = s > spessore * 0.12  # uno smusso grande si arrotonda, uno piccolo basta dritto
    passi = (0, 30, 60, 90) if tondo else (0, 90)
    if s and quali[0]:
        livelli += [(-h + s * (1 - math.cos(math.radians(a))), s * (1 - math.sin(math.radians(a)))) for a in passi]
    else:
        livelli.append((-h, 0.0))
    if s and quali[1]:
        livelli += [(h - s * (1 - math.cos(math.radians(a))), s * (1 - math.sin(math.radians(a)))) for a in reversed(passi)]
    else:
        livelli.append((h, 0.0))
    n = sum(len(c) for c in giusti)
    v = np.vstack([np.c_[np.vstack([_rientra(c, r) if r else c for c in giusti]), np.full(n, z)] for z, r in livelli])
    su = (len(livelli) - 1) * n
    f = [tri[:, ::-1], tri + su]
    base = 0
    for c in giusti:
        i = np.arange(len(c)) + base
        j = np.roll(i, -1)
        for k in range(len(livelli) - 1):
            a, b = k * n, (k + 1) * n
            f += [np.c_[i + a, j + a, j + b], np.c_[i + a, j + b, i + b]]
        base += len(c)

    def dentro_(q):
        si = _dentro_poligono(q[:, 0], q[:, 1], giusti[0]) & (np.abs(q[:, 2]) <= h)
        for c in giusti[1:]:
            si &= ~_dentro_poligono(q[:, 0], q[:, 1], c)
        return si
    return v, np.vstack(f).astype(int), dentro_


def _smussa_profilo(p, s):
    """Il profilo di un solido tondo con gli spigoli tolti di s (quelli sull'asse restano)."""
    p = np.asarray(p, float)
    if s <= 0 or len(p) < 3:
        return p
    fuori = []
    for i in range(len(p)):
        a, b, c = p[i - 1], p[i], p[(i + 1) % len(p)]
        u, w = a - b, c - b
        lu, lw = np.linalg.norm(u), np.linalg.norm(w)
        if b[0] < 1e-9 or lu < 1e-9 or lw < 1e-9 or (u @ w) / (lu * lw) < -0.77:  # sull'asse, o quasi dritto (una curva)
            fuori.append(b)
            continue
        d = min(s, lu * 0.3, lw * 0.3)
        fuori += [b + u / lu * d, b + w / lw * d]
    return np.array(fuori)


def _tornito(da, a, profilo, giri, smusso=0.0, gira=0.0):  # profilo: un contorno chiuso di (raggio, altezza lungo l'asse)
    da, a = _v(da), _v(a)
    asse = a - da
    lungo = float(np.linalg.norm(asse))
    if lungo < 1e-6:
        raise ValueError("un pezzo tondo senza lunghezza")
    asse /= lungo
    u, w = _assi(asse)
    p = np.asarray(profilo, float)
    if _area(p) < 0:
        p = p[::-1]
    netto = p
    p = _smussa_profilo(p, smusso)
    ang = np.linspace(0, 2 * np.pi, giri, endpoint=False) + math.radians(gira)
    giro = np.cos(ang)[:, None] * u + np.sin(ang)[:, None] * w
    v = np.concatenate([da + asse * h + giro * max(r, 0) for r, h in p])
    f, k = [], np.arange(giri)
    m = np.roll(k, -1)
    for i in range(len(p)):
        j = (i + 1) % len(p)
        if p[i][0] > 1e-9:
            f.append(np.c_[i * giri + k, i * giri + m, j * giri + (m if p[j][0] > 1e-9 else k)])
        if p[j][0] > 1e-9:
            f.append(np.c_[i * giri + k, j * giri + m, j * giri + k])
    faccette = giri <= 12

    def dentro(q):
        d = q - da
        h = d @ asse
        piano = d - h[:, None] * asse
        r = np.linalg.norm(piano, axis=1)
        if faccette:  # un esagono non arriva dappertutto al suo raggio
            t = (np.arctan2(piano @ w, piano @ u) - math.radians(gira)) % (2 * np.pi / giri) - np.pi / giri
            r = r * np.cos(t) / math.cos(np.pi / giri)
        return _dentro_poligono(r, h, netto)
    return v, np.vstack(f).astype(int), dentro


def _curva(punti, chiusa=False, passi=6):
    """Una curva morbida che passa per i punti."""
    p = np.asarray(punti, float)
    e = np.vstack([p[-1:], p, p[:2]]) if chiusa else np.vstack([2 * p[:1] - p[1:2], p, 2 * p[-1:] - p[-2:-1]])
    t = np.linspace(0, 1, passi, endpoint=False)[:, None]
    tratti = [0.5 * (2 * e[i] + (e[i + 1] - e[i - 1]) * t + (2 * e[i - 1] - 5 * e[i] + 4 * e[i + 1] - e[i + 2]) * t ** 2
                     + (3 * e[i] - e[i - 1] - 3 * e[i + 1] + e[i + 2]) * t ** 3) for i in range(1, len(e) - 2)]
    return np.vstack(tratti + ([] if chiusa else [p[-1:]]))


def _filo(punti, raggio, giri, piatto=None, dritto=False):
    p = np.array([_v(x) for x in punti])
    p = p[np.r_[True, np.linalg.norm(np.diff(p, axis=0), axis=1) > 1e-6]]
    if len(p) < 2:
        raise ValueError("un filo vuole almeno due punti")
    if 2 < len(p) < 40 and not dritto:  # le curve morbide, passando per gli stessi punti
        p = _curva(p)
    tang = np.gradient(p, axis=0)
    tang /= np.maximum(np.linalg.norm(tang, axis=1, keepdims=True), 1e-9)
    if piatto is None:
        ang = np.linspace(0, 2 * np.pi, giri, endpoint=False)
        sezione = np.c_[np.cos(ang), np.sin(ang)] * raggio
    else:
        sezione = np.array(_tondo(piatto[0], piatto[1], min(piatto) * 0.25, 12))
        giri = len(sezione)
        raggio = math.sqrt(piatto[0] * piatto[1]) / 2
    u = _assi(tang[0], True)[0] if piatto is not None else _assi(tang[0])[0]
    anelli = []
    for c, t in zip(p, tang):
        u = u - t * (u @ t)
        u /= max(np.linalg.norm(u), 1e-9)
        anelli.append(c + sezione[:, :1] * u + sezione[:, 1:] * np.cross(t, u))
    n, v = len(p), np.vstack([*anelli, p[:1], p[-1:]])
    k = np.arange(giri)
    m, f = np.roll(k, -1), []
    for i in range(n - 1):
        f += [np.c_[i * giri + k, i * giri + m, (i + 1) * giri + m], np.c_[i * giri + k, (i + 1) * giri + m, (i + 1) * giri + k]]
    f += [np.c_[np.full(giri, n * giri), m, k], np.c_[np.full(giri, n * giri + 1), (n - 1) * giri + k, (n - 1) * giri + m]]
    f = np.vstack(f).astype(int)

    def dentro(q):
        si = np.zeros(len(q), bool)
        for a, b in zip(p[:-1], p[1:]):
            t = np.clip((q - a) @ (b - a) / max((b - a) @ (b - a), 1e-12), 0, 1)
            si |= np.linalg.norm(q - a - t[:, None] * (b - a), axis=1) <= raggio
        return si
    return v, _in_fuori(v, f), dentro


def _gira(gradi):
    x, y, z = np.radians(_v(gradi))
    cx, sx, cy, sy, cz, sz = np.cos(x), np.sin(x), np.cos(y), np.sin(y), np.cos(z), np.sin(z)
    return (np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]) @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
            @ np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]]))


def _posa(pezzo, centro, gradi=None):  # girato attorno al suo centro e messo al suo posto
    v, f, dentro = pezzo
    R = _gira(gradi) if gradi else np.eye(3)
    return v @ R.T + centro, f, lambda q: dentro((q - centro) @ R)


def _nel_mondo(pezzo, origine, M):
    """Un solido disegnato in (u, v, w) portato nello spazio: le colonne di M sono le tre direzioni."""
    v, f, dentro = pezzo
    fuori = v @ M.T + origine
    return fuori, _in_fuori(fuori, f), lambda q: dentro((q - origine) @ M)


def _sugli_assi(pezzo, assi):  # dalle direzioni (u, v, w) agli assi x, y, z
    v, f, dentro = pezzo
    fuori = np.empty_like(v)
    fuori[:, list(assi)] = v
    return fuori, _in_fuori(fuori, f), lambda q: dentro(q[:, list(assi)])


def _tondo(largo, alto, r, giri):  # un rettangolo con gli angoli arrotondati
    r = min(max(r, 0), largo / 2 * 0.999, alto / 2 * 0.999)
    if r < 1e-6:
        return [(-largo / 2, -alto / 2), (largo / 2, -alto / 2), (largo / 2, alto / 2), (-largo / 2, alto / 2)]
    n, fuori = max(2, giri // 6), []
    for k, (sx, sy) in enumerate([(1, -1), (1, 1), (-1, 1), (-1, -1)]):
        for t in np.linspace(-90 + 90 * k, 90 * k, n + 1):
            fuori.append((sx * (largo / 2 - r) + r * math.cos(math.radians(t)), sy * (alto / 2 - r) + r * math.sin(math.radians(t))))
    return fuori


def _cerchio(r, giri, cx=0.0, cy=0.0):
    t = np.linspace(0, 2 * np.pi, giri, endpoint=False)
    return np.c_[cx + r * np.cos(t), cy + r * np.sin(t)]


def _fori(d, giri):
    """Un foro e le sue copie: in fila (passo), in cerchio (attorno) o nei posti detti."""
    primo, c = _contorno(d, giri), d.get("copie")
    if not isinstance(c, dict):
        return [primo]
    if isinstance(c.get("posti"), list):
        return [primo] + [primo + _v(x, 2) for x in c["posti"][:60]]
    quante = int(max(1, min(60, float(c.get("quante") or 1))))
    if c.get("passo"):
        return [primo + k * _v(c["passo"], 2) for k in range(quante)]
    mezzo, tutti = _v(c.get("attorno") or [0, 0], 2), []
    for t in np.linspace(0, 2 * np.pi, quante, endpoint=False):
        tutti.append((primo - mezzo) @ np.array([[math.cos(t), math.sin(t)], [-math.sin(t), math.cos(t)]]) + mezzo)
    return tutti


def _fori_buoni(bordo, buchi):
    presi = []
    for b in buchi:
        mezzo = b.mean(0)
        for quanto in (1, 0.8, 0.6, 0.4):
            prova = mezzo + (b - mezzo) * quanto
            dentro = _dentro_poligono(prova[:, 0], prova[:, 1], bordo).all() and not any(
                _dentro_poligono(prova[:, 0], prova[:, 1], x).any() or _dentro_poligono(x[:, 0], x[:, 1], prova).any() for x in presi)
            if dentro:
                try:
                    _triangoli([bordo] + [_antiorario(_pulito(x))[::-1] for x in presi + [prova]])
                except ValueError:
                    continue
                presi.append(prova)
                break
    return presi


def _contorno(d, giri):
    """Un contorno scritto in uno dei modi ammessi: punti (anche curvi), un cerchio, un rettangolo con gli angoli tondi."""
    c = _v(d.get("centro") or [0, 0], 2)
    if d.get("punti"):
        p = _pulito([_v(x, 2) for x in d["punti"]])
        if len(p) < 3:
            raise ValueError("un contorno vuole almeno tre punti")
        if d.get("curva"):
            p = _pulito(_curva(p, True, 5))
        return p + c
    if d.get("raggio") is not None:
        return _cerchio(max(abs(float(d["raggio"])), 0.02), giri) + c
    m = np.maximum(np.abs(_v(d["misure"], 2)), 0.02)
    return np.array(_tondo(m[0], m[1], float(d.get("arrotonda") or 0), giri)) + c


# --- Un corpo che cambia sezione (una bottiglia, un mouse, un manico, la carrozzeria di un giocattolo) ----------------------------------
def _morbide(x, y, nuove):
    """I valori y (per colonne) nei punti nuovi, con una curva che non va mai oltre quelli dati."""
    d = np.diff(y, axis=0) / np.maximum(np.diff(x), 1e-9)[:, None]
    m = np.zeros_like(y)
    m[0], m[-1] = d[0], d[-1]
    if len(x) > 2:
        stesso = d[:-1] * d[1:] > 0
        m[1:-1] = np.where(stesso, 2 * d[:-1] * d[1:] / np.where(stesso, d[:-1] + d[1:], 1), 0)
    i = np.clip(np.searchsorted(x, nuove, side="right") - 1, 0, len(x) - 2)
    h = np.maximum(x[i + 1] - x[i], 1e-9)[:, None]
    t = (nuove - x[i])[:, None] / h
    return ((2 * t ** 3 - 3 * t ** 2 + 1) * y[i] + (t ** 3 - 2 * t ** 2 + t) * h * m[i]
            + (-2 * t ** 3 + 3 * t ** 2) * y[i + 1] + (t ** 3 - t ** 2) * h * m[i + 1])


def _solido(p, giri):
    da, a = _v(p["da"]), _v(p["a"])
    asse = a - da
    lungo = float(np.linalg.norm(asse))
    if lungo < 1e-6:
        raise ValueError("un solido senza lunghezza")
    asse /= lungo
    U, V = _assi(asse, True)
    righe = []
    sezioni = p.get("sezioni")
    if not isinstance(sezioni, list) or len(sezioni) < 2:
        raise ValueError("un solido vuole almeno due sezioni")
    for i, s in enumerate(sezioni):
        m = np.maximum(np.abs(_v(s["misure"], 2)), 0.02)
        sp = _v(s.get("sposta") or [0, 0], 2)
        dove = float(s["dove"]) if s.get("dove") is not None else i / (len(sezioni) - 1)
        righe.append([min(max(dove, 0), 1), m[0], m[1], float(s.get("arrotonda") or 0), 1.0 if s.get("tondo") else 0.0, sp[0], sp[1], float(s.get("gira") or 0)])
    righe = np.array(sorted(righe, key=lambda r: r[0]))
    x, y = righe[:, 0], righe[:, 1:]
    if x[-1] - x[0] < 1e-6:
        raise ValueError("le sezioni di un solido stanno in posti diversi")
    passi = 1 if p.get("dritto") or len(x) == 2 else 6
    stazioni = np.unique(np.concatenate([np.linspace(b, c, passi + 1) for b, c in zip(x[:-1], x[1:]) if c > b]))
    nuovi = np.stack([np.interp(stazioni, x, c) for c in y.T], 1) if passi == 1 else _morbide(x, y, stazioni)
    n = max(2, giri // 5)
    tanti = 4 * (n + 1)
    even = np.radians(-90 + 360 * (np.arange(tanti) + 0.5) / tanti)
    spesso = min(max(float(p.get("spessore") or 0), 0), float(np.minimum(nuovi[:, 0], nuovi[:, 1]).max()) * 0.45, lungo * 0.45)
    aperta = str(p.get("aperta") if p.get("aperta") is not None else "fine").lower()

    def anello(h, s):  # la sezione all'altezza h, rientrata di s
        mu, mv, r, e, du, dv, g = (np.interp(h, stazioni, c) for c in nuovi.T)
        mu, mv, r = max(mu - 2 * s, 0.02), max(mv - 2 * s, 0.02), max(r - s, 0)
        c = np.array(_tondo(mu, mv, max(r, min(mu, mv) * 0.02), n * 6)) * (1 - e) + np.c_[np.cos(even) * mu / 2, np.sin(even) * mv / 2] * e
        t = math.radians(g)
        c = c @ np.array([[math.cos(t), math.sin(t)], [-math.sin(t), math.cos(t)]]) + [du, dv]
        return da + asse * h * lungo + c[:, :1] * U + c[:, 1:] * V

    def pieno(q, s, h0, h1):
        d = q - da
        h = d @ asse / lungo
        mu, mv, r, e, du, dv, g = (np.interp(h, stazioni, c) for c in nuovi.T)
        mu, mv, r = np.maximum(mu - 2 * s, 0.02), np.maximum(mv - 2 * s, 0.02), np.maximum(r - s, 0)
        a_, b_, t = d @ U - du, d @ V - dv, np.radians(g)
        a_, b_ = a_ * np.cos(t) + b_ * np.sin(t), -a_ * np.sin(t) + b_ * np.cos(t)
        r = np.minimum(r, np.minimum(mu, mv) / 2)
        angolo = np.hypot(np.maximum(np.abs(a_) - mu / 2 + r, 0), np.maximum(np.abs(b_) - mv / 2 + r, 0)) <= r + 1e-9
        ovale = (a_ / (mu / 2)) ** 2 + (b_ / (mv / 2)) ** 2 <= 1
        return (h >= h0) & (h <= h1) & np.where(e > 0.5, ovale, angolo & (np.abs(a_) <= mu / 2) & (np.abs(b_) <= mv / 2))

    fuori = [anello(h, 0) for h in stazioni]
    if spesso > 0.02:  # un guscio: il giro torna indietro dalla parte di dentro
        fondo = spesso / lungo
        h0 = stazioni[0] + (0 if aperta.startswith(("iniz", "entr")) else fondo)
        h1 = stazioni[-1] - (0 if aperta.startswith(("fin", "entr")) else fondo)
        dentro_h = np.r_[h0, stazioni[(stazioni > h0 + 1e-6) & (stazioni < h1 - 1e-6)], h1]
        interni = [anello(h, spesso) for h in dentro_h]
        if aperta.startswith("entr"):
            giri_ = [(fuori + interni[::-1], True)]
        elif aperta.startswith("fin"):
            giri_ = [(fuori + interni[::-1], False)]
        elif aperta.startswith("iniz"):
            giri_ = [(fuori[::-1] + interni, False)]
        else:
            giri_ = [(fuori, False), (interni[::-1], False)]
    else:
        giri_, h0, h1 = [(fuori, False)], 0, 0
    vv, ff, base, k = [], [], 0, np.arange(tanti)
    j = np.roll(k, -1)
    for anelli, chiuso in giri_:
        m = len(anelli)
        for i in range(m if chiuso else m - 1):
            z = (i + 1) % m
            ff += [np.c_[i * tanti + k, i * tanti + j, z * tanti + j] + base, np.c_[i * tanti + k, z * tanti + j, z * tanti + k] + base]
        vv += anelli
        if not chiuso:
            vv += [anelli[0].mean(0)[None], anelli[-1].mean(0)[None]]
            ff += [np.c_[np.full(tanti, m * tanti), j, k] + base, np.c_[np.full(tanti, m * tanti + 1), (m - 1) * tanti + k, (m - 1) * tanti + j] + base]
        base += m * tanti + (0 if chiuso else 2)
    v, f = np.vstack(vv), np.vstack(ff).astype(int)
    if spesso > 0.02:
        return v, _in_fuori(v, f), lambda q: pieno(q, 0, stazioni[0], stazioni[-1]) & ~pieno(q, spesso, h0, h1)
    return v, _in_fuori(v, f), lambda q: pieno(q, 0, stazioni[0], stazioni[-1])


def _guscio(profilo, spesso, aperta):
    """Il profilo di un solido tondo vuoto dentro, partendo dal solo contorno di fuori (raggio, altezza) dal basso in su."""
    p = np.asarray(profilo, float)
    if p[0][1] > p[-1][1]:
        p = p[::-1]
    sotto, sopra = aperta.startswith(("sotto", "iniz", "entr")), aperta.startswith(("sopra", "fin", "entr"))
    if not sotto and p[0][0] > 1e-9:
        p = np.vstack([[0, p[0][1]], p])
    if not sopra and p[-1][0] > 1e-9:
        p = np.vstack([p, [0, p[-1][1]]])
    p = p[np.r_[True, np.linalg.norm(np.diff(p, axis=0), axis=1) > 1e-6]]
    d = np.diff(p, axis=0)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    norm = np.c_[-d[:, 1], d[:, 0]]  # verso l'asse, salendo
    esterno = np.vstack([[0, p[0][1]], p, [0, p[-1][1]]])
    for _ in range(5):
        dentro = []
        for i, x in enumerate(p):
            if i in (0, len(p) - 1):
                w = norm[0] if i == 0 else norm[-1]
                q = x + w * spesso
                if x[0] < 1e-9:
                    q = np.array([0, x[1] + (spesso if i == 0 else -spesso)])
                else:  # il bordo aperto resta alla sua altezza
                    q = np.array([x[0] - min(spesso / max(abs(w[0]), 0.35), x[0] * 0.9), x[1]])
            else:
                w = norm[i - 1] + norm[i]
                q = x + w / max(1 + norm[i - 1] @ norm[i], 0.35) * spesso
            dentro.append(q)
        dentro = np.array(dentro)
        prova = dentro[1:-1]
        if (dentro[:, 0] >= 0).all() and (not len(prova) or _dentro_poligono(prova[:, 0] + 1e-7, prova[:, 1], esterno).all()) and _area(np.vstack([p, dentro[::-1]])) > 0:
            return np.vstack([p, dentro[::-1]])
        spesso /= 1.8
    raise ValueError("le pareti sono troppo spesse")


# --- Viti e scritte -----------------------------------------------------------------------------------------------------------
def _vite(p, giri):
    da, a, r = _v(p["da"]), _v(p["a"]), max(float(p.get("raggio") or 1.5), 0.05)
    testa = max(float(p.get("testa") or r * 1.9), r * 1.05)
    lungo = float(np.linalg.norm(a - da))
    if lungo < 1e-6:
        raise ValueError("una vite senza lunghezza")
    asse = (a - da) / lungo
    filetti = int(min(12, max(2, lungo * 0.85 // (r * 0.6))))
    passo = lungo * 0.85 / filetti
    profilo = [(0, 0), (r, 0)] + [x for k in range(filetti) for x in ((r, passo * (k + 0.25)), (r * 0.8, passo * (k + 0.75)))] + [(r * 0.35, lungo), (0, lungo)]
    solidi = [_tornito(da, a, profilo, giri)]
    alta = testa * 0.6
    u, w = _assi(-asse)
    M = np.column_stack([u, w, -asse])  # fuori dalla testa
    tondo = _cerchio(testa, max(giri, 20))
    taglio = str(p.get("taglio") or "croce").lower()
    if taglio.startswith("esa"):
        foro = _cerchio(testa * 0.52, 6)
    elif taglio.startswith("tag") or taglio.startswith("lin"):
        foro = np.array(_tondo(testa * 1.5, testa * 0.24, 0, 6))
    else:
        l, s = testa * 0.62, testa * 0.13
        foro = np.array([(-s, -l), (s, -l), (s, -s), (l, -s), (l, s), (s, s), (s, l), (-s, l), (-s, s), (-l, s), (-l, -s), (-s, -s)])
    if p.get("dado"):  # una testa a sei facce, da chiave
        tondo, foro = _cerchio(testa, 6), None
    if foro is None:
        solidi.append(_nel_mondo(_prisma(tondo, alta, alta * 0.12, (False, True)), da - asse * alta / 2, M))
    else:
        solidi += [_nel_mondo(_prisma(tondo, alta * 0.45), da - asse * alta * 0.225, M),
                   _nel_mondo(_prisma([tondo, foro], alta * 0.55, alta * 0.14, (False, True)), da - asse * alta * 0.725, M)]
    return solidi


GUARDA = {"davanti": ([1, 0, 0], [0, 1, 0]), "dietro": ([-1, 0, 0], [0, 1, 0]), "destra": ([0, 0, -1], [0, 1, 0]),
          "sinistra": ([0, 0, 1], [0, 1, 0]), "sopra": ([1, 0, 0], [0, 0, -1]), "sotto": ([1, 0, 0], [0, 0, 1])}


def _lettere(testo, altezza, grassetto=True):
    """I contorni di una scritta: [[fuori, foro, …], …], centrati, alti `altezza` (le maiuscole)."""
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath

    poligoni = [_pulito(np.asarray(x)[:-1], altezza * 0.004) for x in
                TextPath((0, 0), testo, size=altezza / 0.729, prop=FontProperties(family="DejaVu Sans", weight="bold" if grassetto else "normal")).to_polygons(closed_only=True)]
    poligoni = [x for x in poligoni if len(x) > 2 and abs(_area(x)) > altezza ** 2 * 1e-4]
    if not poligoni:
        raise ValueError("una scritta vuota")
    tutti = np.vstack(poligoni)
    poligoni = [x - (tutti.min(0) + tutti.max(0)) / 2 for x in poligoni]
    conta = [[j for j, b in enumerate(poligoni) if j != i and _dentro_poligono(a[:1, 0], a[:1, 1], b)[0]] for i, a in enumerate(poligoni)]
    gruppi = {i: [p] for i, p in enumerate(poligoni) if len(conta[i]) % 2 == 0}
    for i, p in enumerate(poligoni):
        if len(conta[i]) % 2:  # un foro: è del contorno più piccolo che lo contiene
            suo = min((j for j in conta[i] if j in gruppi), key=lambda j: abs(_area(poligoni[j])), default=None)
            if suo is not None:
                gruppi[suo].append(p)
    return list(gruppi.values())


def _scritta(p):
    testo = " ".join(str(p.get("testo") or "").split())[:40]
    if not testo:
        raise ValueError("una scritta vuota")
    alta = max(float(p.get("altezza") or 5), 0.1)
    spessa = max(float(p.get("spessore") or alta * 0.06), 0.02)
    u, w = (np.array(x, float) for x in GUARDA.get(str(p.get("guarda") or "davanti").lower(), GUARDA["davanti"]))
    if p.get("gira"):
        t = math.radians(float(p["gira"]))
        u, w = u * math.cos(t) + w * math.sin(t), w * math.cos(t) - u * math.sin(t)
    M, centro = np.column_stack([u, w, np.cross(u, w)]), _v(p.get("centro") or [0, 0, 0])
    return [_nel_mondo(_prisma(g, spessa), centro, M) for g in _lettere(testo, alta, not p.get("sottile"))]


# --- Tutte le forme --------------------------------------------------------------------------------------------------------------
def _spigolo(p, misure, lungo=None):
    """Quanto smussare: quello scritto, o un filo di luce adatto alla misura (niente sui fogli sottili)."""
    if p.get("smusso") is not None:
        return max(float(p["smusso"]), 0.0)
    piccolo, grande = float(min(misure)), float(lungo or max(misure))
    return 0.0 if piccolo < grande * 0.012 else min(piccolo * 0.07, grande * 0.011)


def forma(p: dict) -> list[tuple]:
    """I solidi di una forma del progetto: [(vertici, facce, dentro)]. Se i numeri non vanno, ValueError."""
    tipo, giri = str(p.get("forma") or "").lower().strip(), attrezzi._giri(32)
    grande = lambda k, base=None: max(float(p.get(k) if p.get(k) is not None else base), 0.05)  # noqa: E731
    lati = int(max(3, min(24, float(p["lati"])))) if p.get("lati") else 0  # tre o più: a facce (un dado, una moka)
    if tipo == "scatola":
        m, c = np.maximum(np.abs(_v(p["misure"])), 0.05), _v(p.get("centro") or [0, 0, 0])
        w = int(np.argmin(m))  # gli spigoli si arrotondano attorno al lato più sottile (una carta, un telefono)
        assi = [(1, 2, 0), (2, 0, 1), (0, 1, 2)][w]
        corpo = _prisma(np.array(_tondo(m[assi[0]], m[assi[1]], float(p.get("arrotonda") or 0), giri)), m[w], _spigolo(p, m))
        giro = p.get("ruota") or ([float(p["gira"]) * (k == w) for k in range(3)] if p.get("gira") else None)
        return [_posa(_sugli_assi(corpo, assi), c, giro)]
    if tipo == "scatola_vuota":
        m, c, R = np.maximum(np.abs(_v(p["misure"])), 0.3), _v(p.get("centro") or [0, 0, 0]), p.get("ruota")
        s, aperta, r = min(grande("spessore", 1.5), min(m) / 2.2), str(p.get("aperta") or "").lower(), float(p.get("arrotonda") or 0)
        if r > 0:  # un guscio con gli angoli tondi: un anello, il fondo e (se è chiusa) il coperchio
            asse, verso = LATI.get(aperta, (1, 1))
            assi = [(1, 2, 0), (2, 0, 1), (0, 1, 2)][asse]
            a, b, h = m[assi[0]], m[assi[1]], m[asse]
            fuori, dentro = np.array(_tondo(a, b, r, giri)), np.array(_tondo(a - 2 * s, b - 2 * s, max(r - s, 0), giri))
            chiusa = aperta not in LATI
            alto, sp, parti = h - s * (2 if chiusa else 1), min(s * 0.4, _spigolo(p, m, max(m)) or s * 0.3), []
            z = 0.0 if chiusa else verso * s / 2
            parti.append((_prisma([fuori, dentro], alto, sp, (not chiusa and verso < 0, not chiusa and verso > 0)), z))
            for v_ in ((-1, 1) if chiusa else (-verso,)):
                parti.append((_prisma(fuori, s, sp, (v_ < 0, v_ > 0)), v_ * (h - s) / 2))
            solidi = []
            for (v, f, d), z in parti:
                solidi.append(_posa(_sugli_assi((v + [0, 0, z], f, lambda q, d=d, z=z: d(q - [0, 0, z])), assi), c, R))
            return solidi
        pareti, basso, alto = [], -m / 2, m / 2
        for lato in ("sotto", "sopra", "davanti", "dietro", "destra", "sinistra"):
            a, verso = LATI[lato]
            if lato == aperta:
                continue
            q0, q1 = basso.copy(), alto.copy()  # le pareti si toccano senza sovrapporsi: ognuna riempie quello che resta
            if verso > 0:
                q0[a] = m[a] / 2 - s
                alto[a] -= s
            else:
                q1[a] = -m[a] / 2 + s
                basso[a] += s
            pareti += forma({"forma": "scatola", "centro": ((q0 + q1) / 2).tolist(), "misure": (q1 - q0).tolist(), "smusso": 0})
        return [_posa(x, c, R) for x in pareti]
    if tipo in ("cilindro", "cono", "tubo"):
        da, a, r = _v(p["da"]), _v(p["a"]), grande("raggio")
        h = float(np.linalg.norm(a - da))
        r2 = max(float(p["raggio2"]), 0.0) if p.get("raggio2") is not None else (0.0 if tipo == "cono" else r)
        foro = min(max(float(p.get("foro") or 0), 0), min(r, r2 or r) * 0.98)
        sp = _spigolo(p, [r - foro, h] if foro else [r, h], max(2 * r, h))
        return [_tornito(da, a, [(foro, 0), (r, 0), (max(r2, foro), h), (foro, h)], lati or giri, sp, float(p.get("gira") or 0))]
    if tipo == "tornito":
        profilo = [tuple(_v(x, 2)) for x in p["profilo"]]
        if len(profilo) < 2:
            raise ValueError("un tornito vuole un profilo")
        if float(p.get("spessore") or 0) > 0.02:  # vuoto dentro: basta il contorno di fuori
            q = np.array(profilo)
            if p.get("curva") and len(q) > 2:
                q = np.maximum(_curva(q), [0, -1e9])
            q = _guscio(q, float(p["spessore"]), str(p.get("aperta") if p.get("aperta") is not None else "sopra").lower())
            return [_tornito(p["da"], p["a"], q, lati or giri, float(p["smusso"]) if p.get("smusso") is not None else float(p["spessore"]) * 0.2, float(p.get("gira") or 0))]
        if abs(profilo[0][0] - profilo[-1][0]) + abs(profilo[0][1] - profilo[-1][1]) < 1e-9:
            profilo.pop()
        elif max(profilo[0][0], profilo[-1][0]) > 0:  # un profilo aperto si chiude sull'asse
            profilo = [(0, profilo[0][1])] + profilo + [(0, profilo[-1][1])]
        profilo = [x for i, x in enumerate(profilo) if i == 0 or x != profilo[i - 1]]
        q = np.array(profilo)
        if p.get("curva") and len(q) > 3:  # morbido tra i punti, dritto sull'asse
            su = [i for i in range(len(q)) if q[i][0] > 1e-9]
            if su and su == list(range(su[0], su[-1] + 1)) and len(su) > 2:
                q = np.vstack([q[:su[0]], np.maximum(_curva(q[su]), [0, -1e9]), q[su[-1] + 1:]])
        lato = float(np.ptp(q, axis=0).max())
        return [_tornito(p["da"], p["a"], q, lati or giri, float(p["smusso"]) if p.get("smusso") is not None else lato * 0.008, float(p.get("gira") or 0))]
    if tipo == "sfera":
        c = _v(p.get("centro") or [0, 0, 0])
        m = np.maximum(np.abs(_v(p["misure"])), 0.05) / 2 if p.get("misure") else np.full(3, grande("raggio"))
        v, f = attrezzi._sfera([0, 0, 0], 1, giri)
        return [_posa((v * m, f, lambda q: np.sum((q / m) ** 2, axis=1) <= 1), c, p.get("ruota"))]
    if tipo == "toro":
        c, R, r = _v(p.get("centro") or [0, 0, 0]), grande("raggio"), grande("sezione")
        asse = np.eye(3)[{"x": 0, "y": 1, "z": 2}.get(str(p.get("asse") or "y").lower()[:1], 1)]
        t = np.linspace(0, 2 * np.pi, max(8, giri // 2), endpoint=False)
        r = min(r, R * 0.98)
        return [_tornito(c - asse * r, c + asse * r, [(R + r * math.cos(x), r + r * math.sin(x)) for x in t], giri)]
    if tipo == "sagoma":
        bordo = _contorno({k: p.get(k) for k in ("punti", "raggio", "misure", "arrotonda", "curva")}, giri)
        buchi = [x for b in (p.get("buchi") if isinstance(p.get("buchi"), list) else [])[:60] if isinstance(b, dict) for x in _fori(b, max(12, giri // 2))][:120]
        if p.get("gira"):  # girata sul suo piano
            t = math.radians(float(p["gira"]))
            G = np.array([[math.cos(t), math.sin(t)], [-math.sin(t), math.cos(t)]])
            bordo, buchi = bordo @ G, [x @ G for x in buchi]
        assi, spessa = PIANI.get(str(p.get("piano") or "xy").lower(), PIANI["xy"]), grande("spessore", 1)
        misure = [*np.ptp(bordo, axis=0), spessa]
        try:
            corpo = _prisma([bordo, *buchi], spessa, _spigolo(p, misure))
        except ValueError:  # un foro che tocca il bordo o un altro foro: si rimpicciolisce, e se non basta si lascia perdere
            corpo = _prisma([bordo, *_fori_buoni(_antiorario(_pulito(bordo)), buchi)], spessa, _spigolo(p, misure))
        return [_posa(_sugli_assi(corpo, assi), _v(p.get("centro") or [0, 0, 0]), p.get("ruota"))]
    if tipo == "solido":
        return [_solido(p, giri)]
    if tipo == "ingranaggio":
        da, a, r = _v(p["da"]), _v(p["a"]), grande("raggio")
        denti, h = int(max(6, min(60, float(p.get("denti") or 16)))), float(np.linalg.norm(a - da))
        if h < 1e-6:
            raise ValueError("un ingranaggio senza spessore")
        fondo, foro = r * (1 - min(0.22, 4.5 / denti)), min(max(float(p.get("foro") or 0), 0), r * 0.7)
        asse, passo = (a - da) / h, 2 * np.pi / denti
        u, w = _assi(asse)
        bordo = [(q * math.cos(passo * (k + d)), q * math.sin(passo * (k + d))) for k in range(denti)
                 for q, d in ((fondo, -0.32), (r, -0.15), (r, 0.15), (fondo, 0.32))]
        contorni = [np.array(bordo)] + ([_cerchio(foro, 20)] if foro > 0.02 else [])
        if p.get("alleggerito") and fondo - foro > r * 0.35:  # i fori attorno al mozzo
            medio, raggio = (fondo + foro) / 2, (fondo - foro) * 0.24
            contorni += [_cerchio(raggio, 16, medio * math.cos(t), medio * math.sin(t)) for t in np.linspace(0, 2 * np.pi, 5, endpoint=False)]
        return [_nel_mondo(_prisma(contorni, h, _spigolo(p, [h, r])), (da + a) / 2, np.column_stack([u, w, asse]))]
    if tipo == "filo":
        piatto = np.maximum(np.abs(_v(p["piatto"], 2)), 0.05) if p.get("piatto") else None
        return [_filo(p["punti"], grande("raggio", 1), max(10, giri // 3), piatto, bool(p.get("dritto")))]
    if tipo == "molla":
        da, a, r = _v(p["da"]), _v(p["a"]), grande("raggio")
        asse = a - da
        u, w = _assi(asse / max(np.linalg.norm(asse), 1e-9))
        spire = max(1.0, min(30.0, float(p.get("spire") or 8)))
        filo = min(grande("filo", r * 0.15), r * 0.5)
        t = np.linspace(0, 1, int(spire * 16) + 1)
        g = 2 * np.pi * spire * t
        return [_filo(da + t[:, None] * asse + r * (np.cos(g)[:, None] * u + np.sin(g)[:, None] * w), filo, 8, dritto=True)]
    if tipo == "vite":
        return _vite(p, max(12, giri // 2))
    if tipo == "scritta":
        return _scritta(p)
    raise ValueError(f"forma non conosciuta: {tipo or '?'}")


def vivi(v, f, gradi=34.0):
    """La stessa pelle con gli spigoli vivi: dove due facce si piegano molto i punti si separano, così la luce non si sfuma da una
    faccia all'altra. Ridà (vertici, facce)."""
    v, f = np.asarray(v, float), np.asarray(f, int)
    n = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    area = np.linalg.norm(n, axis=1)
    tiene = area > 1e-12
    f, n, area = f[tiene], n[tiene], area[tiene]
    if not len(f):
        return v, f
    n1 = n / area[:, None]
    # ogni angolo di ogni triangolo: la media pesata delle facce attorno allo stesso punto che non piegano troppo rispetto alla sua
    vert, faccia = f.reshape(-1), np.repeat(np.arange(len(f)), 3)
    ordine = np.argsort(vert, kind="stable")
    vs, fs = vert[ordine], faccia[ordine]
    inizio = np.r_[0, np.nonzero(np.diff(vs))[0] + 1]
    quanti = np.diff(np.r_[inizio, len(vs)])
    somma, limite = np.zeros((len(vs), 3)), math.cos(math.radians(gradi))
    gruppo = np.repeat(np.arange(len(inizio)), quanti)
    massimo = int(quanti.max())
    dentro = np.arange(len(vs)) - inizio[gruppo]
    for k in range(min(massimo, 400)):
        c_e = k < quanti[gruppo]
        j = inizio[gruppo] + np.minimum(k, quanti[gruppo] - 1)
        amica = c_e & ((n1[fs] * n1[fs[j]]).sum(1) >= limite)
        somma += np.where(amica[:, None], n[fs[j]], 0)
    somma /= np.maximum(np.linalg.norm(somma, axis=1, keepdims=True), 1e-12)
    chiave = np.c_[vs, np.round(somma * 50).astype(int)]
    _, primo, inverso = np.unique(chiave, axis=0, return_index=True, return_inverse=True)
    nuove = np.empty(len(vs), int)
    nuove[ordine] = inverso.reshape(-1)
    return v[vs[primo]], nuove.reshape(-1, 3)
