"""I colori veri dei modelli 3D nati da un'immagine.

Il modello 3D esce dalla scheda video tutto di un colore (la forma sì, i colori no). Qui si riprendono dall'immagine da
cui è nato: si cerca da che parte la guardava l'immagine (si gira il modello finché la sua sagoma combacia con quella
dell'oggetto nella foto), poi ogni punto della superficie che si vede da lì prende il colore della foto in quel punto.
Le parti nascoste (il retro, sotto) prendono il colore della parte gemella dall'altro lato, se il modello è simmetrico
(quasi tutti: persone, animali, auto), se no quello delle parti vicine.

Il risultato è un'immagine PNG accanto allo STL («nome.colori.png»): il primo pixel dice quanti vertici sono, poi tre
numeri (rosso, verde, blu) per ogni vertice di ogni triangolo dello STL, nello stesso ordine. Lo STL resta quello da stampare; il visore 3D (web/app.js) legge i
colori e li mette sul modello. Solo numpy e Pillow: niente scheda video."""
import logging
from pathlib import Path

import numpy as np
from PIL import Image

log = logging.getLogger("morgana.colori_3d")
LARGHEZZA_PNG = 1024
MINIMO_SAGOMA = 0.55  # sotto questa somiglianza tra le sagome la vista non è sicura: niente colori (meglio che sbagliati)


def leggi_stl(percorso: Path) -> np.ndarray:
    """I triangoli di uno STL binario: (n, 3, 3) in millimetri."""
    dati = Path(percorso).read_bytes()
    n = int(np.frombuffer(dati[80:84], dtype="<u4")[0])
    tri = np.frombuffer(dati[84:84 + n * 50], dtype=[("n", "<f4", (3,)), ("v", "<f4", (9,)), ("a", "<u2")])
    return tri["v"].reshape(-1, 3, 3).astype(np.float64)


# --- L'immagine --------------------------------------------------------------------------------------------------
def _vicini(a: np.ndarray, quale) -> np.ndarray:
    """Il massimo (o il minimo) di ogni pixel con gli 8 vicini: allarga (o restringe) una maschera di un pixel."""
    p = np.pad(a, 1, mode="edge")
    h, w = a.shape
    pezzi = [p[dy:dy + h, dx:dx + w] for dy in range(3) for dx in range(3)]
    return quale(np.stack(pezzi), axis=0)


def _immagine(percorso: Path, lato: int = 768) -> tuple[np.ndarray, np.ndarray]:
    """L'immagine (0..1) e la maschera dell'oggetto: quella già ritagliata, se c'è; se no quello che non è bianco."""
    img = Image.open(percorso)
    img = img.convert("RGBA" if "A" in img.getbands() else "RGB")
    s = lato / max(img.size)
    if s < 1:
        img = img.resize((round(img.width * s), round(img.height * s)), Image.LANCZOS)
    a = np.asarray(img).astype(np.float32) / 255
    if a.shape[2] == 4 and (a[..., 3] < 0.5).mean() > 0.02:
        oggetto = _vicini(a[..., 3] > 0.6, np.min)  # un pixel più dentro: il bordo ha ancora un po' di sfondo
        return a[..., :3] * a[..., 3:] + (1 - a[..., 3:]), oggetto
    a = a[..., :3]
    oggetto = (a.min(axis=2) < 0.9) | (a.max(axis=2) - a.min(axis=2) > 0.1)
    oggetto = _vicini(_vicini(oggetto, np.min), np.max)  # via i puntini sparsi
    return a, oggetto


def _riempi_sfondo(a: np.ndarray, oggetto: np.ndarray, passi: int = 14) -> tuple[np.ndarray, np.ndarray]:
    """Lo sfondo prende il colore dell'oggetto più vicino: un punto del modello che cade appena fuori dalla sagoma
    (capita sui bordi) prende il colore del bordo, non il bianco dello sfondo. Restituisce anche fin dove il colore si sa."""
    col, noto = a.copy(), oggetto.copy()
    h, w = noto.shape
    for _ in range(passi):
        if noto.all():
            break
        somma, quanti = np.zeros_like(col), np.zeros((h, w), np.float32)
        pc, pn = np.pad(col, ((1, 1), (1, 1), (0, 0))), np.pad(noto, 1)
        for dy in range(3):
            for dx in range(3):
                n = pn[dy:dy + h, dx:dx + w]
                somma += pc[dy:dy + h, dx:dx + w] * n[..., None]
                quanti += n
        nuovi = ~noto & (quanti > 0)
        col[nuovi] = somma[nuovi] / quanti[nuovi, None]
        noto |= nuovi
    return col, noto


# --- La vista -------------------------------------------------------------------------------------------------------
# Lo STL è come lo vuole la stampante: Z in alto, il davanti dell'oggetto verso -Y. L'immagine lo guarda da davanti
# (da -Y verso +Y), girato di `giro` attorno all'asse verticale e un po' dall'alto (`alto`).
def _vista(p: np.ndarray, giro: float, alto: float):
    c, s = np.cos(giro), np.sin(giro)
    x, y, z = p[:, 0] * c - p[:, 1] * s, p[:, 0] * s + p[:, 1] * c, p[:, 2]
    ca, sa = np.cos(alto), np.sin(alto)
    return x, y * sa + z * ca, z * sa - y * ca  # destra sullo schermo, su sullo schermo, vicinanza all'occhio


def _sagoma(sx, sy, riquadro, forma) -> np.ndarray:
    x0, x1, y0, y1 = riquadro
    u = x0 + (sx - sx.min()) / (np.ptp(sx) or 1) * (x1 - x0)
    v = y1 - (sy - sy.min()) / (np.ptp(sy) or 1) * (y1 - y0)
    t = np.zeros(forma, bool)
    t[np.clip(v.astype(int), 0, forma[0] - 1), np.clip(u.astype(int), 0, forma[1] - 1)] = True
    return _vicini(t, np.max)


def trova_vista(punti: np.ndarray, oggetto: np.ndarray) -> tuple[float, float, float]:
    """(giro, alto, somiglianza): la vista da cui la sagoma del modello assomiglia di più a quella nell'immagine."""
    lato = 128
    s = lato / max(oggetto.shape)
    ys, xs = np.nonzero(oggetto)
    forma = (max(1, round(oggetto.shape[0] * s)), max(1, round(oggetto.shape[1] * s)))
    piccola = np.zeros(forma, bool)
    piccola[(ys * s).astype(int).clip(0, forma[0] - 1), (xs * s).astype(int).clip(0, forma[1] - 1)] = True
    riquadro = (xs.min() * s, xs.max() * s, ys.min() * s, ys.max() * s)

    def prova(giro, alto):
        sx, sy, _ = _vista(punti, giro, alto)
        t = _sagoma(sx, sy, riquadro, forma)
        return (t & piccola).sum() / max(1, (t | piccola).sum())

    migliore = max(((prova(g, a), g, a) for g in np.radians(np.arange(0, 360, 6))
                    for a in np.radians(np.arange(0, 66, 10))), key=lambda x: x[0])
    _, g0, a0 = migliore
    for g in g0 + np.radians(np.arange(-5, 6, 1.5)):  # poi più fine attorno alla migliore
        for a in a0 + np.radians(np.arange(-8, 9, 4)):
            if 0 <= a <= np.radians(75):
                migliore = max(migliore, (prova(g, a), g, a), key=lambda x: x[0])
    return float(migliore[1]), float(migliore[2]), float(migliore[0])


# --- I colori -------------------------------------------------------------------------------------------------------
def _campioni(tri: np.ndarray, quanti: int, caso: np.random.Generator) -> np.ndarray:
    """Punti sparsi sulla superficie (più punti sui triangoli più grandi)."""
    aree = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    quali = caso.choice(len(tri), size=quanti, p=aree / aree.sum()) if aree.sum() > 0 else caso.integers(0, len(tri), quanti)
    r1, r2 = np.sqrt(caso.random(quanti)), caso.random(quanti)
    t = tri[quali]
    return t[:, 0] * (1 - r1)[:, None] + t[:, 1] * (r1 * (1 - r2))[:, None] + t[:, 2] * (r1 * r2)[:, None]


def _simmetria(punti: np.ndarray) -> int | None:
    """L'asse (0 = X, 1 = Y) rispetto a cui il modello è simmetrico come uno specchio, se lo è."""
    lo, hi = punti.min(axis=0), punti.max(axis=0)
    n = 40
    cella = lambda q: np.clip(((q - lo) / np.maximum(hi - lo, 1e-9) * (n - 1)).round().astype(int), 0, n - 1)  # noqa: E731
    pieno = np.zeros((n, n, n), bool)
    c = cella(punti)
    pieno[c[:, 0], c[:, 1], c[:, 2]] = True
    p = np.pad(pieno, 1)
    largo = np.zeros_like(pieno)
    for dx in range(3):
        for dy in range(3):
            for dz in range(3):
                largo |= p[dx:dx + n, dy:dy + n, dz:dz + n]
    voti = []
    for asse in (0, 1):
        q = punti.copy()
        q[:, asse] = lo[asse] + hi[asse] - q[:, asse]
        c = cella(q)
        voti.append(largo[c[:, 0], c[:, 1], c[:, 2]].mean())
    migliore = int(np.argmax(voti))
    return migliore if voti[migliore] > 0.85 else None


def colora(stl: Path, immagine: Path, base: bool | float = False, vista: dict | None = None) -> Path | None:
    """Scrive «nome.colori.png» accanto allo STL. None se la vista non si trova con sicurezza (i colori sarebbero
    sbagliati: il modello resta del suo colore unico). base: ha il piedistallo (o che parte dell'altezza è, da 0 a 1).
    vista: {"giro", "inclina", "riquadro", "sagoma"} se si sa già da che parte la foto guarda il modello (rifinisci_3d)."""
    stl, immagine = Path(stl), Path(immagine)
    if not stl.exists() or not immagine.exists():
        return None
    tri = leggi_stl(stl)
    if not len(tri):
        return None
    caso = np.random.default_rng(7)
    a, oggetto = _immagine(immagine)
    if oggetto.sum() < 200:
        return None
    angoli = tri.reshape(-1, 3)
    # il piedistallo (se c'è) non è nell'immagine: non conta per la sagoma e diventa grigio scuro
    zmin, zmax = angoli[:, 2].min(), angoli[:, 2].max()
    if isinstance(base, float) and 0 < base < 1:
        soglia_base = zmin + (zmax - zmin) * base + 0.2
    else:
        soglia_base = zmin + max(3.0, (zmax - zmin) * 0.045) + 0.9 if base else -np.inf
    campioni = _campioni(tri, 40000, caso)
    figura = campioni[campioni[:, 2] > soglia_base]
    if len(figura) < 500:
        return None
    if vista:
        giro, alto, somiglianza = vista["giro"], vista["inclina"], vista["sagoma"]
        figura = angoli[angoli[:, 2] > soglia_base]  # tutti i punti: gli estremi devono essere quelli veri
    else:
        giro, alto, somiglianza = trova_vista(figura, oggetto)
    if somiglianza < MINIMO_SAGOMA:
        log.info("Colori 3D: la sagoma non combacia abbastanza (%.2f): niente colori", somiglianza)
        return None

    h, w = oggetto.shape
    ys, xs = np.nonzero(oggetto)
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    if vista:  # che pezzo della foto occupa il modello (che può essere stato tagliato)
        x0, x1, y0, y1 = (q * m for q, m in zip(vista["riquadro"], (w, w, h, h)))
    fx, fy, _ = _vista(figura, giro, alto)
    sx0, sxd, sy0, syd = fx.min(), np.ptp(fx) or 1, fy.min(), np.ptp(fy) or 1

    def sullo_schermo(p):
        sx, sy, d = _vista(p, giro, alto)
        return x0 + (sx - sx0) / sxd * (x1 - x0), y1 - (sy - sy0) / syd * (y1 - y0), d

    # quanto è vicina all'occhio la superficie davanti, punto per punto (le parti dietro non si vedono)
    gz = 3
    zh, zw = h // gz + 1, w // gz + 1
    fitti = np.concatenate([_campioni(tri, min(2_000_000, len(tri) * 8), caso), angoli])
    u, v, d = sullo_schermo(fitti)
    iu, iv = np.clip((u / gz).astype(int), 0, zw - 1), np.clip((v / gz).astype(int), 0, zh - 1)
    ordine = np.argsort(d)
    davanti = np.full((zh, zw), -np.inf)
    davanti[iv[ordine], iu[ordine]] = d[ordine]  # a parità di cella vince l'ultimo: il più vicino
    davanti = _vicini(davanti, np.max)
    margine = 0.02 * (d.max() - d.min())

    normali = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    normali /= np.maximum(np.linalg.norm(normali, axis=1, keepdims=True), 1e-12)
    normali = np.repeat(normali, 3, axis=0)
    verso_occhio = np.array([0.0, -np.cos(alto), np.sin(alto)])
    sfondo_pieno, noto = _riempi_sfondo(a, oggetto)

    def visibili(p, n):
        u, v, d = sullo_schermo(p)
        c, s = np.cos(giro), np.sin(giro)
        nr = np.stack([n[:, 0] * c - n[:, 1] * s, n[:, 0] * s + n[:, 1] * c, n[:, 2]], 1)
        cu, cv = np.clip((u / gz).astype(int), 0, zw - 1), np.clip((v / gz).astype(int), 0, zh - 1)
        si = (d >= davanti[cv, cu] - margine) & (nr @ verso_occhio > 0.08) & (u >= 0) & (u < w) & (v >= 0) & (v < h)
        si &= noto[np.clip(v.astype(int), 0, h - 1), np.clip(u.astype(int), 0, w - 1)]  # lì la foto l'oggetto non ce l'ha
        return si, u, v

    def colore(u, v):  # il colore della foto in quel punto, sfumato tra i quattro pixel vicini
        u, v = np.clip(u, 0, w - 1.001), np.clip(v, 0, h - 1.001)
        i, j = v.astype(int), u.astype(int)
        fu, fv = (u - j)[:, None], (v - i)[:, None]
        return (sfondo_pieno[i, j] * (1 - fu) * (1 - fv) + sfondo_pieno[i, j + 1] * fu * (1 - fv)
                + sfondo_pieno[i + 1, j] * (1 - fu) * fv + sfondo_pieno[i + 1, j + 1] * fu * fv)

    colori = np.zeros((len(angoli), 3), np.float32)
    fatto = np.zeros(len(angoli), bool)
    si, u, v = visibili(angoli, normali)
    colori[si], fatto[si] = colore(u[si], v[si]), True
    # il retro: il colore della parte gemella dall'altro lato (se il modello è simmetrico)
    asse = _simmetria(figura)
    if asse is not None:
        resto = np.nonzero(~fatto)[0]
        p, n = angoli[resto].copy(), normali[resto].copy()
        lo, hi = figura[:, asse].min(), figura[:, asse].max()
        p[:, asse] = lo + hi - p[:, asse]
        n[:, asse] = -n[:, asse]
        si2, u2, v2 = visibili(p, n)
        colori[resto[si2]] = colore(u2[si2], v2[si2])
        fatto[resto[si2]] = True
    # quello che resta (sotto, dentro le pieghe): il colore delle parti vicine, che si allarga a macchia d'olio
    if (~fatto).any() and fatto.any():
        n = 36
        lo, hi = angoli.min(axis=0), angoli.max(axis=0)
        cella = np.clip(((angoli - lo) / np.maximum(hi - lo, 1e-9) * (n - 1)).round().astype(int), 0, n - 1)
        chiave = (cella[:, 0] * n + cella[:, 1]) * n + cella[:, 2]
        somma = np.zeros((n ** 3, 3)); quanti = np.zeros(n ** 3)
        np.add.at(somma, chiave[fatto], colori[fatto]); np.add.at(quanti, chiave[fatto], 1)
        somma, quanti = somma.reshape(n, n, n, 3), quanti.reshape(n, n, n)
        for _ in range(12):
            vuoti = quanti == 0
            if not vuoti.any():
                break
            ps, pq = np.pad(somma, ((1, 1), (1, 1), (1, 1), (0, 0))), np.pad(quanti, 1)
            s2, q2 = np.zeros_like(somma), np.zeros_like(quanti)
            for dx, dy, dz in ((0, 1, 1), (2, 1, 1), (1, 0, 1), (1, 2, 1), (1, 1, 0), (1, 1, 2)):
                s2 += ps[dx:dx + n, dy:dy + n, dz:dz + n] / np.maximum(pq[dx:dx + n, dy:dy + n, dz:dz + n], 1)[..., None] \
                    * (pq[dx:dx + n, dy:dy + n, dz:dz + n] > 0)[..., None]
                q2 += pq[dx:dx + n, dy:dy + n, dz:dz + n] > 0
            nuovi = vuoti & (q2 > 0)
            somma[nuovi] = s2[nuovi] / q2[nuovi, None]
            quanti[nuovi] = 1
        medie = (somma / np.maximum(quanti, 1)[..., None]).reshape(-1, 3)
        resto = ~fatto
        colori[resto] = medie[chiave[resto]]
        senza = resto & (quanti.reshape(-1)[chiave] == 0)
        colori[senza] = np.median(colori[fatto], axis=0)
    if base:
        colori[angoli[:, 2] <= soglia_base] = (0.17, 0.17, 0.2)

    # il primo pixel dice quanti vertici ci sono (così il visore capisce se lo STL è ancora quello di questi colori)
    n = len(colori)
    righe = -(-(n + 1) // LARGHEZZA_PNG)
    tela = np.zeros((righe * LARGHEZZA_PNG, 3), np.uint8)
    tela[0] = ((n >> 16) & 255, (n >> 8) & 255, n & 255)
    tela[1:n + 1] = np.clip(colori * 255 + 0.5, 0, 255).astype(np.uint8)
    uscita = stl.with_name(stl.stem + ".colori.png")
    Image.fromarray(tela.reshape(righe, LARGHEZZA_PNG, 3)).save(uscita)
    log.info("Colori 3D: %s (vista %.0f°, dall'alto %.0f°, sagoma %.2f, visti %.0f%%, simmetria %s)", uscita.name,
             np.degrees(giro), np.degrees(alto), somiglianza, 100 * si.mean(), "XY"[asse] if asse is not None else "no")
    return uscita
