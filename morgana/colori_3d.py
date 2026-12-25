"""I colori veri dei modelli 3D nati da un'immagine.

Il modello 3D esce dalla scheda video tutto di un colore (la forma sì, i colori no). Qui si dipinge come una statuina:
1. si trova da che punto preciso l'immagine lo guardava: si gira il modello finché la sua sagoma e i suoi rilievi (il
   bordo di un cappello, un braccio davanti al corpo) combaciano con quelli dell'immagine, prospettiva compresa;
2. ogni punto della superficie che da lì si vede bene prende il colore dell'immagine;
3. i lati che l'immagine non mostra si dipingono uno alla volta (il retro, i fianchi): il modello com'è finora, visto da
   lì, lo ripassa il generatore di immagini, che aggiunge quello che manca con lo stesso stile; il risultato si riporta
   sulla superficie. Se qui non si può (scheda video occupata, una foto di una persona) si salta;
4. quello che resta prende i colori che ha attorno, sfumati lungo la superficie.

Il risultato è un'immagine PNG accanto allo STL («nome.colori.png»): il primo pixel dice quanti vertici sono, poi tre
numeri (rosso, verde, blu) per ogni vertice di ogni triangolo dello STL, nello stesso ordine. Lo STL resta quello da
stampare; il visore 3D (web/app.js) e l'ologramma leggono i colori e li mettono sul modello. Solo numpy e Pillow."""
import logging
import re
import time
from pathlib import Path

import numpy as np
from PIL import Image

log = logging.getLogger("morgana.colori_3d")
LARGHEZZA_PNG = 1024
MINIMO_SAGOMA = 0.6  # sotto questa somiglianza tra le sagome la vista non è sicura: niente colori (meglio che sbagliati)
SICURO = 0.24        # quanto bene si deve vedere un punto perché il suo colore valga (sul filo c'è il riflesso dello sfondo)
INVENTATO = 0.02    # oltre questo il disegno di un lato ha qualcosa che il modello non ha
LATO_VISTA = 1024    # la grandezza dell'immagine per dipingere un lato nascosto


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


def _pezzo_grande(m: np.ndarray) -> np.ndarray:
    """Solo la macchia più grande (e quelle non minuscole) di una maschera: via gli aloni e i puntini lontani."""
    h, w = m.shape
    n = np.where(m, np.arange(h * w).reshape(h, w), -1)
    for _ in range(h + w):
        p = np.pad(n, 1, constant_values=-1)
        nuovo = np.where(m, np.max(np.stack([p[1:-1, 1:-1], p[:-2, 1:-1], p[2:, 1:-1], p[1:-1, :-2], p[1:-1, 2:]]), axis=0), -1)
        # a passi lunghi: ognuno copia il numero di chi ha il suo numero
        vivi = nuovo >= 0
        nuovo[vivi] = np.maximum(nuovo[vivi], nuovo.ravel()[nuovo[vivi]])
        if (nuovo == n).all():
            break
        n = nuovo
    quali, quanti = np.unique(n[n >= 0], return_counts=True)
    return np.isin(n, quali[quanti >= quanti.max() * 0.03]) if len(quali) else m


def _immagine(percorso: Path, lato: int = 768) -> tuple[np.ndarray, np.ndarray]:
    """L'immagine (0..1) e la maschera dell'oggetto: quella già ritagliata, se c'è; se no quello che non è sfondo."""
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
    return a, _senza_sfondo(a)


def _senza_sfondo(a: np.ndarray) -> np.ndarray:
    """L'oggetto su un fondo chiaro: lo sfondo è quello che si raggiunge partendo dai bordi senza incontrare un salto di
    colore. Così il bianco del pelo o di una maglia resta dell'oggetto, e l'ombra leggera a terra no."""
    if max(a.shape[:2]) > 560:  # si lavora in piccolo (un quarto del tempo) e si riporta alla misura vera
        lato = tuple(round(x * 512 / max(a.shape[:2])) for x in (a.shape[1], a.shape[0]))
        piccola = np.asarray(Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).resize(lato, Image.BOX))
        m = Image.fromarray((_senza_sfondo(piccola.astype(np.float32) / 255) * 255).astype(np.uint8))
        return np.asarray(m.resize((a.shape[1], a.shape[0]), Image.BILINEAR)) > 127
    h, w = a.shape[:2]
    liscia = a.copy()
    for _ in range(2):
        p = np.pad(liscia, ((1, 1), (1, 1), (0, 0)), mode="edge")
        liscia = (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:] + p[1:-1, 1:-1] * 2) / 6
    p = np.pad(liscia, ((1, 1), (1, 1), (0, 0)), mode="edge")
    salto = np.abs(p[2:, 1:-1] - p[:-2, 1:-1]).max(axis=2) + np.abs(p[1:-1, 2:] - p[1:-1, :-2]).max(axis=2)
    colorato = liscia.max(axis=2) - liscia.min(axis=2)
    tutto = (salto < 0.045) & (liscia.min(axis=2) > 0.72) & (colorato < 0.07)
    # da una fessura stretta non si passa: dove una parte bianca dell'oggetto sfiora lo sfondo il salto di colore sparisce
    # per pochi pixel, e da lì lo sfondo si mangiava tutto il muso
    puo = tutto
    for _ in range(4):
        puo = _vicini(puo, np.min)
    fuori = np.zeros((h, w), bool)
    fuori[[0, -1]] = puo[[0, -1]]
    fuori[:, [0, -1]] |= puo[:, [0, -1]]
    prima = -1
    while fuori.sum() != prima:  # si allarga dai bordi, riga per riga e colonna per colonna (pochi giri)
        prima = fuori.sum()
        for asse in (0, 1):
            for verso in (1, -1):
                f = fuori if asse else fuori.T
                q = puo if asse else puo.T
                f, q = f[:, ::verso], q[:, ::verso]
                # in ogni riga: da un punto già fuori si va avanti finché si può
                muro = np.maximum.accumulate(np.where(~q, np.arange(q.shape[1]), -1), axis=1)
                ultimo = np.maximum.accumulate(np.where(f, np.arange(q.shape[1]), -1), axis=1)
                nuovo = q & (ultimo > muro)
                f |= nuovo
    for _ in range(4):
        fuori = _vicini(fuori, np.max) & tutto
    oggetto = ~fuori
    oggetto = _vicini(_vicini(_vicini(oggetto, np.min), np.min), np.max)  # il contorno sfumato e i puntini
    return _pezzo_grande(oggetto)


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


class Occhio:
    """Il punto da cui si guarda il modello, come una macchina fotografica: girata, inclinata, storta di un poco, vicina
    (`prospettiva` = quanto il davanti sembra più grande: 0 = da lontanissimo). Dice dove cade ogni punto sull'immagine."""

    def __init__(self, centro, giro, alto, storta=0.0, prospettiva=0.0, scala=1.0, cx=0.0, cy=0.0):
        self.centro, self.giro, self.alto, self.storta = np.asarray(centro, float), giro, alto, storta
        self.prospettiva, self.scala, self.cx, self.cy = prospettiva, scala, cx, cy  # prospettiva: 1 / distanza

    def spazio(self, p):
        x, y, z = _vista(np.asarray(p) - self.centro, self.giro, self.alto)
        if self.storta:
            c, s = np.cos(self.storta), np.sin(self.storta)
            x, y = x * c - y * s, x * s + y * c
        return x, y, z

    def __call__(self, p):
        """(colonna, riga, vicinanza) sull'immagine."""
        x, y, z = self.spazio(p)
        f = self.scala / np.maximum(1 - z * self.prospettiva, 0.15)
        return self.cx + x * f, self.cy - y * f, z

    def verso_chi_guarda(self, p, n):
        """Quanto la superficie è rivolta verso l'occhio (1 = di faccia, 0 = di taglio)."""
        x, y, z = self.spazio(p)
        nx, ny, nz = Occhio(np.zeros(3), self.giro, self.alto, self.storta).spazio(n)
        if self.prospettiva <= 1e-9:
            return nz
        d = 1 / self.prospettiva
        lungo = np.sqrt(x * x + y * y + (d - z) ** 2)
        return (-nx * x - ny * y + nz * (d - z)) / np.maximum(lungo, 1e-9)

    def ingrandito(self, k: float):
        return Occhio(self.centro, self.giro, self.alto, self.storta, self.prospettiva, self.scala * k, self.cx * k, self.cy * k)


def _schermo(u, v, d, forma, extra=None):
    """Il punto più vicino all'occhio in ogni pixel: (pieno, vicinanza, i valori di `extra` in quel punto)."""
    h, w = forma
    i, j = np.floor(v).astype(np.int64), np.floor(u).astype(np.int64)
    dentro = (i >= 0) & (i < h) & (j >= 0) & (j < w)
    dove = (i * w + j)[dentro]
    dd = d[dentro]
    ordine = np.argsort(dd, kind="stable")
    z = np.full(h * w, -np.inf)
    z[dove[ordine]] = dd[ordine]  # a parità di pixel vince l'ultimo: il più vicino
    fuori = None
    if extra is not None:
        fuori = np.zeros((h * w, extra.shape[1]), np.float32)
        fuori[dove[ordine]] = extra[dentro][ordine]
        fuori = fuori.reshape(h, w, -1)
    z = z.reshape(h, w)
    return np.isfinite(z), z, fuori


def _togli_puntini(pieno: np.ndarray, z: np.ndarray, *valori, giri: int = 2) -> None:
    """Dove davanti non è caduto nessun punto si intravede il dietro: un pixel molto più lontano di almeno tre dei suoi
    quattro vicini è un buco, e prende il posto del vicino."""
    soglia = 0.03 * float(np.ptp(z[pieno])) if pieno.any() else 0
    for _ in range(giri):
        zz = np.where(pieno, z, -1e9)
        lati = [np.roll(zz, p, (0, 1)) for p in ((0, 1), (1, 0), (0, -1), (-1, 0))]
        ordine = np.sort(np.stack(lati), axis=0)
        bucati = pieno & (z < ordine[1] - soglia)
        if not bucati.any():
            return
        chi = np.argmin(np.abs(np.stack(lati) - ordine[2]), axis=0)
        for k, p in enumerate(((0, 1), (1, 0), (0, -1), (-1, 0))):
            q = bucati & (chi == k)
            for x in (z, *valori):
                x[q] = np.roll(x, p, (0, 1))[q]


def _tappa(pieno: np.ndarray, *valori, giri: int = 2):
    """Chiude i forellini tra un punto e l'altro (copiando un vicino), senza allargare la sagoma."""
    prima = pieno
    for _ in range(giri):
        for dy, dx in ((0, 1), (1, 0), (0, -1), (-1, 0)):
            q = np.roll(pieno, (dy, dx), (0, 1))
            nuovi = ~pieno & q
            for x in valori:
                x[nuovi] = np.roll(x, (dy, dx), (0, 1))[nuovi]
            pieno = pieno | nuovi
    stretto = pieno
    for _ in range(giri * 2):
        stretto = stretto & np.roll(stretto, 1, 0) & np.roll(stretto, 1, 1)
        stretto = stretto & np.roll(stretto, -1, 0) & np.roll(stretto, -1, 1)
    return stretto | prima


def _sfuma(a: np.ndarray, giri: int = 1) -> np.ndarray:
    for _ in range(giri):
        a = (np.roll(a, 1, 0) + a * 2 + np.roll(a, -1, 0)) / 4
        a = (np.roll(a, 1, 1) + a * 2 + np.roll(a, -1, 1)) / 4
    return a


def _bordi(a: np.ndarray, dentro: np.ndarray, massimo: float) -> np.ndarray:
    """Dove il disegno cambia di colpo, dentro la figura (il contorno no: a quello pensa la sagoma)."""
    s = np.zeros(a.shape[:2], np.float32)
    for asse in (0, 1):
        s += np.minimum(np.abs(np.roll(a, -1, asse) - np.roll(a, 1, asse)).sum(axis=2), massimo)
    m = dentro
    for _ in range(2):
        m = m & np.roll(m, 1, 0) & np.roll(m, -1, 0) & np.roll(m, 1, 1) & np.roll(m, -1, 1)
    return _sfuma(np.where(m, s, 0), 2)


class _Confronto:
    """L'immagine ridotta a `lato` pixel, pronta per dire quanto le somiglia il modello visto da un certo punto."""

    def __init__(self, a, oggetto, punti, normali, lato):
        self.k = lato / max(oggetto.shape)
        h, w = (max(1, round(x * self.k)) for x in oggetto.shape)
        self.forma = (h, w)
        img = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).resize((w, h), Image.BOX)
        self.maschera = np.asarray(Image.fromarray((oggetto * 255).astype(np.uint8)).resize((w, h), Image.BOX)) > 127
        self.bordi = _bordi(np.asarray(img).astype(np.float32) / 255, self.maschera, 0.6)
        ys, xs = np.nonzero(self.maschera)
        self.riquadro = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        self.p, self.n = punti, normali
        self.raggio = float(np.linalg.norm(punti, axis=1).max())

    def inquadra(self, giro, alto, storta=0.0, prospettiva=0.0) -> Occhio:
        """L'occhio con la grandezza e il posto giusti per riempire lo stesso riquadro (senza stirare il modello)."""
        o = Occhio(np.zeros(3), giro, alto, storta, prospettiva)
        u, v, _ = o(self.p[::4])
        x0, x1, y0, y1 = self.riquadro
        o.scala = ((x1 - x0) * (y1 - y0) / max(np.ptp(u) * np.ptp(v), 1e-9)) ** 0.5
        o.cx = (x0 + x1) / 2 - (u.min() + u.max()) / 2 * o.scala
        o.cy = (y0 + y1) / 2 - (v.min() + v.max()) / 2 * o.scala
        return o

    def voto(self, o: Occhio, rilievi=True) -> tuple[float, float]:
        """(quanto combaciano le sagome, quanto combaciano i rilievi)."""
        u, v, d = o(self.p)
        pieno, z, n = _schermo(u, v, d, self.forma, self.n if rilievi else None)
        if rilievi:
            pieno = _tappa(pieno, z, n)
        else:
            pieno = _tappa(pieno)
        insieme = pieno & self.maschera
        sagoma = insieme.sum() / max(1, (pieno | self.maschera).sum())
        if not rilievi:
            return float(sagoma), 0.0
        z = np.where(pieno, z, 0) / self.raggio
        mossa = _bordi(np.concatenate([n * 0.5, np.minimum(np.abs(z), 9)[..., None] * 6], axis=2), pieno, 1.2)
        a, b = mossa[insieme], self.bordi[insieme]
        if len(a) < 50:
            return float(sagoma), 0.0
        a, b = a - a.mean(), b - b.mean()
        return float(sagoma), float((a * b).sum() / max(np.sqrt((a * a).sum() * (b * b).sum()), 1e-9))


def _cerca_meglio(voto, x0, passi, giri=130):
    """Il punto più alto di `voto` partendo da x0: un simplesso che si muove e si stringe (Nelder-Mead)."""
    n = len(x0)
    s = [np.array(x0, float)] + [np.array(x0, float) + np.eye(n)[i] * passi[i] for i in range(n)]
    f = [voto(x) for x in s]
    for _ in range(giri):
        ordine = np.argsort(f)[::-1]
        s, f = [s[i] for i in ordine], [f[i] for i in ordine]
        if f[0] - f[-1] < 1e-5:
            break
        c = np.mean(s[:-1], axis=0)
        r = c + (c - s[-1])
        fr = voto(r)
        if fr > f[0]:
            e = c + 2 * (c - s[-1])
            fe = voto(e)
            s[-1], f[-1] = (e, fe) if fe > fr else (r, fr)
        elif fr > f[-2]:
            s[-1], f[-1] = r, fr
        else:
            k = c + 0.5 * (s[-1] - c)
            fk = voto(k)
            if fk > f[-1]:
                s[-1], f[-1] = k, fk
            else:
                s = [s[0]] + [s[0] + 0.5 * (x - s[0]) for x in s[1:]]
                f = [f[0]] + [voto(x) for x in s[1:]]
    i = int(np.argmax(f))
    return s[i], f[i]


def trova_occhio(punti: np.ndarray, normali: np.ndarray, a: np.ndarray, oggetto: np.ndarray) -> tuple[Occhio, float, float]:
    """(l'occhio da cui l'immagine guarda il modello, quanto combaciano le sagome, quanto i rilievi)."""
    centro = (punti.min(axis=0) + punti.max(axis=0)) / 2
    p = punti - centro
    grezzo = _Confronto(a, oggetto, p[::6], normali[::6], 72)
    pr = 0.28 / grezzo.raggio  # la prospettiva di una foto normale
    voti = []
    for g in np.radians(np.arange(0, 360, 8)):
        for alto in np.radians((0, 12, 25, 40)):
            voti.append((grezzo.voto(grezzo.inquadra(g, alto, 0, pr), False)[0], g, alto))
    voti.sort(reverse=True)
    medio = _Confronto(a, oggetto, p[::3], normali[::3], 112)

    def davanti(g):  # nel dubbio il davanti: l'immagine è fatta apposta di tre quarti
        return 0.035 * np.cos(g)

    scelte = []
    for _, g, alto in voti[:26]:
        s, r = medio.voto(medio.inquadra(g, alto, 0, pr))
        scelte.append((s + 0.45 * r + davanti(g), g, alto))
    scelte.sort(reverse=True)
    partenze = []
    for x in scelte:  # le più promettenti, ma davvero diverse tra loro
        if all(abs(np.angle(np.exp(1j * (x[1] - y[1])))) > 0.2 or abs(x[2] - y[2]) > 0.3 for y in partenze):
            partenze.append(x)
        if len(partenze) == 4:
            break

    def rifinisci(conf, x0, passi, giri):
        def voto(x):
            if not (-0.25 < x[1] < 1.3 and abs(x[2]) < 0.3 and 0 <= x[3] < 0.62):
                return -1.0
            o = conf.inquadra(x[0], x[1], x[2], x[3] / conf.raggio)
            o.scala *= np.exp(x[4])
            o.cx += x[5] * conf.forma[1]
            o.cy += x[6] * conf.forma[0]
            s, r = conf.voto(o)
            return s + 0.45 * r + davanti(x[0])
        return _cerca_meglio(voto, x0, passi, giri)

    migliori = [rifinisci(medio, [g, alto, 0, 0.28, 0, 0, 0], [0.1, 0.1, 0.04, 0.1, 0.03, 0.012, 0.012], 55)
                for _, g, alto in partenze]
    x, _ = max(migliori, key=lambda m: m[1])
    fine = _Confronto(a, oggetto, p, normali, 200)
    x, _ = rifinisci(fine, x, [0.03, 0.03, 0.015, 0.05, 0.01, 0.004, 0.004], 70)
    o = fine.inquadra(x[0], x[1], x[2], x[3] / fine.raggio)
    o.scala *= np.exp(x[4])
    o.cx += x[5] * fine.forma[1]
    o.cy += x[6] * fine.forma[0]
    s, r = fine.voto(o)
    o = o.ingrandito(1 / fine.k)
    o.centro = centro
    return o, s, r


def trova_vista(punti: np.ndarray, oggetto: np.ndarray) -> tuple[float, float, float]:
    """(giro, alto, somiglianza): la vista (da lontano, senza prospettiva) da cui la sagoma del modello assomiglia di più
    a quella nell'immagine. Per le foto delle persone, che si guardano da davanti (rifinisci_3d)."""
    lato = 128
    s = lato / max(oggetto.shape)
    ys, xs = np.nonzero(oggetto)
    forma = (max(1, round(oggetto.shape[0] * s)), max(1, round(oggetto.shape[1] * s)))
    piccola = np.zeros(forma, bool)
    piccola[(ys * s).astype(int).clip(0, forma[0] - 1), (xs * s).astype(int).clip(0, forma[1] - 1)] = True
    x0, x1, y0, y1 = (xs.min() * s, xs.max() * s, ys.min() * s, ys.max() * s)

    def prova(giro, alto):
        sx, sy, _ = _vista(punti, giro, alto)
        u = x0 + (sx - sx.min()) / (np.ptp(sx) or 1) * (x1 - x0)
        v = y1 - (sy - sy.min()) / (np.ptp(sy) or 1) * (y1 - y0)
        t = np.zeros(forma, bool)
        t[np.clip(v.astype(int), 0, forma[0] - 1), np.clip(u.astype(int), 0, forma[1] - 1)] = True
        t = _vicini(t, np.max)
        return (t & piccola).sum() / max(1, (t | piccola).sum())

    migliore = max(((prova(g, a), g, a) for g in np.radians(np.arange(0, 360, 6))
                    for a in np.radians(np.arange(0, 66, 10))), key=lambda x: x[0])
    _, g0, a0 = migliore
    for g in g0 + np.radians(np.arange(-5, 6, 1.5)):  # poi più fine attorno alla migliore
        for a in a0 + np.radians(np.arange(-8, 9, 4)):
            if 0 <= a <= np.radians(75):
                migliore = max(migliore, (prova(g, a), g, a), key=lambda x: x[0])
    return float(migliore[1]), float(migliore[2]), float(migliore[0])


# --- La superficie --------------------------------------------------------------------------------------------------
class _Pelle:
    """Il modello come una rete: i punti (una volta sola), i triangoli, le normali, chi è vicino a chi."""

    def __init__(self, tri: np.ndarray):
        p = tri.reshape(-1, 3)
        q = np.round(p * 1e4).astype(np.int64)
        q -= q.min(axis=0)
        lati = q.max(axis=0) + 1
        _, prima, numero = np.unique((q[:, 0] * lati[1] + q[:, 1]) * lati[2] + q[:, 2], return_index=True, return_inverse=True)
        self.v, self.f = p[prima], numero.reshape(-1, 3)
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        self.aree = np.linalg.norm(n, axis=1) / 2
        k = len(self.v)
        self.n = np.stack([sum(np.bincount(self.f[:, a], n[:, i], k) for a in range(3)) for i in range(3)], axis=1)
        self.n /= np.maximum(np.linalg.norm(self.n, axis=1, keepdims=True), 1e-12)
        e = np.sort(np.concatenate([self.f[:, [0, 1]], self.f[:, [1, 2]], self.f[:, [2, 0]]]), axis=1)
        e = np.unique(e[:, 0] * k + e[:, 1])
        self.a, self.b = e // k, e % k
        # i colori passano bene dove la superficie è liscia, poco oltre una piega: lì di solito comincia un'altra parte
        piega = np.clip((self.n[self.a] * self.n[self.b]).sum(axis=1), -1, 1)
        lungo = np.linalg.norm(self.v[self.a] - self.v[self.b], axis=1)
        self.passa = np.exp(-((1 - piega) / 0.06)) * 0.97 + 0.03
        self.passa /= np.maximum(lungo, np.median(lungo) * 0.2)
        self.area_v = sum(np.bincount(self.f[:, a], self.aree, k) for a in range(3)) / 3

    def media(self, x: np.ndarray) -> np.ndarray:
        """Per ogni punto la media dei suoi vicini."""
        k = len(self.v)
        pesi = np.bincount(self.a, self.passa, k) + np.bincount(self.b, self.passa, k)
        colonne = []
        for i in range(x.shape[1]):
            s = np.bincount(self.a, self.passa * x[self.b, i], k) + np.bincount(self.b, self.passa * x[self.a, i], k)
            colonne.append(s / np.maximum(pesi, 1e-12))
        return np.stack(colonne, axis=1)

    def spargi(self, colori: np.ndarray, sicuri: np.ndarray) -> np.ndarray:
        """I punti non sicuri prendono i colori che hanno attorno: prima a macchia d'olio (dal più vicino lungo la
        superficie), poi si sfumano tra loro finché non ci sono più confini netti."""
        x, noto = np.where(sicuri[:, None], colori, 0.0), sicuri.astype(float)
        if not sicuri.any() or sicuri.all():
            return colori
        k = len(self.v)
        for _ in range(1500):  # l'onda che si allarga
            if noto.all():
                break
            wa, wb = self.passa * noto[self.b], self.passa * noto[self.a]
            peso = np.bincount(self.a, wa, k) + np.bincount(self.b, wb, k)
            nuovi = (noto == 0) & (peso > 0)
            if not nuovi.any():
                break
            for i in range(3):
                s = np.bincount(self.a, wa * x[self.b, i], k) + np.bincount(self.b, wb * x[self.a, i], k)
                x[nuovi, i] = s[nuovi] / peso[nuovi]
            noto[nuovi] = 1
        x[noto == 0] = np.median(colori[sicuri], axis=0)
        for _ in range(140):
            m = self.media(x)
            x[~sicuri] = m[~sicuri]
        return x

    def campioni(self, quanti: np.ndarray, caso: np.random.Generator):
        """`quanti` punti a caso su ogni triangolo: (triangolo, i tre pesi)."""
        t = np.repeat(np.arange(len(self.f)), quanti)
        r1, r2 = np.sqrt(caso.random(len(t))), caso.random(len(t))
        return t, np.stack([1 - r1, r1 * (1 - r2), r1 * r2], axis=1)

    def su(self, valori: np.ndarray, t: np.ndarray, w: np.ndarray) -> np.ndarray:
        f = self.f[t]
        return sum(valori[f[:, i]] * w[:, i:i + 1] for i in range(3))


def _togli_luce(pelle: _Pelle, colori: np.ndarray, fiducia: np.ndarray, occhio: Occhio, caso) -> np.ndarray:
    """La luce dell'immagine non deve restare dipinta sul modello (nel visore si aggiunge alla sua). Si guardano coppie di
    punti dello stesso materiale, cioè della stessa tinta, girati in direzioni diverse: la differenza media dice quanto
    schiarisce ogni direzione, colore per colore. Si toglie con prudenza (al massimo un terzo)."""
    chi = np.flatnonzero(fiducia > 0.35)
    if len(chi) < 800:
        return colori
    n = np.stack(Occhio(np.zeros(3), occhio.giro, occhio.alto, occhio.storta).spazio(pelle.n), axis=1)
    i, j = caso.choice(chi, 160000), caso.choice(chi, 160000)
    a, b = colori[i], colori[j]

    def tinta(c):  # (quanto è colorato, verso che colore)
        x, y = c[:, 0] - 0.5 * (c[:, 1] + c[:, 2]), 0.866 * (c[:, 1] - c[:, 2])
        return np.hypot(x, y) / np.maximum(c.max(axis=1), 0.05), np.arctan2(y, x)

    (sa, ta), (sb, tb) = tinta(a), tinta(b)
    giro = np.abs(np.angle(np.exp(1j * (ta - tb))))
    colorati = (np.minimum(sa, sb) > 0.22) & (giro < 0.16)
    grigi = (np.maximum(sa, sb) < 0.12) & (np.abs(a.mean(axis=1) - b.mean(axis=1)) < 0.25)
    chiari = np.minimum(a.max(axis=1), b.max(axis=1)) > 0.2
    uguali = (colorati | grigi) & chiari
    if uguali.sum() < 3000:
        return colori
    i, j = i[uguali], j[uguali]
    base = np.concatenate([n, n[:, 2:] ** 2], axis=1)  # verso destra, verso l'alto, verso chi guarda
    x = base[i] - base[j]
    fuori = colori.copy()
    for k in range(3):
        y = np.log(colori[i, k] + 0.06) - np.log(colori[j, k] + 0.06)
        w = np.ones(len(y))
        for _ in range(8):  # i materiali diversi scambiati per uguali pesano poco
            xw = x * w[:, None]
            c = np.linalg.solve(xw.T @ x + np.eye(4) * len(y) * 0.01, xw.T @ y)
            w = 1 / (1 + ((y - x @ c) / 0.12) ** 2)
        luce = base @ c
        luce = np.clip(luce - np.average(luce[chi], weights=fiducia[chi]), -0.34, 0.34)
        fuori[:, k] = (colori[:, k] + 0.06) * np.exp(-luce * 0.85) - 0.06
    return np.clip(fuori, 0, 1)


def _completa(pelle: _Pelle, colori: np.ndarray, fiducia: np.ndarray) -> np.ndarray:
    """I punti che non si vedono prendono i colori di quelli visti bene lì attorno. Quelli visti di sbieco tengono il loro,
    ma non lo danno agli altri: sul filo della figura la luce lo schiarisce, e metà modello veniva pallido."""
    bene = fiducia > 0.5
    if bene.sum() < max(200, 0.2 * (fiducia > SICURO).sum()):
        return pelle.spargi(colori, fiducia > SICURO)
    peso = np.clip((fiducia - SICURO) / (0.5 - SICURO), 0, 1)[:, None]
    return colori * peso + pelle.spargi(colori, bene) * (1 - peso)


def _disegna(pelle: _Pelle, occhio: Occhio, forma: tuple[int, int], valori: np.ndarray | None, caso) -> tuple:
    """Il modello visto dall'occhio: (dove c'è, la vicinanza, i valori dei punti in ogni pixel)."""
    u, v, d = occhio(pelle.v)
    f = pelle.f
    area = np.abs((u[f[:, 1]] - u[f[:, 0]]) * (v[f[:, 2]] - v[f[:, 0]]) - (u[f[:, 2]] - u[f[:, 0]]) * (v[f[:, 1]] - v[f[:, 0]])) / 2
    t, w = pelle.campioni(np.minimum(np.ceil(area * 4).astype(int) + 1, 600), caso)
    p = pelle.su(np.stack([u, v, d], axis=1), t, w)
    pieno, z, x = _schermo(p[:, 0], p[:, 1], p[:, 2], forma, None if valori is None else pelle.su(valori, t, w))
    altri = [] if x is None else [x]
    _togli_puntini(pieno, z, *altri)
    pieno = _tappa(pieno, z, *altri)
    return pieno, z, x


def _si_vede(pelle: _Pelle, occhio: Occhio, forma, caso) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Per ogni punto quanto bene lo vede quell'occhio (0 = coperto o di taglio, 1 = di faccia), e dove cade."""
    pieno, z, _ = _disegna(pelle, occhio, forma, None, caso)
    u, v, d = occhio(pelle.v)
    h, w = forma
    i, j = np.clip(v.astype(int), 0, h - 1), np.clip(u.astype(int), 0, w - 1)
    # la superficie davanti, guardando anche i pixel accanto: sul bordo di un braccio il punto dietro non va preso
    zz = np.where(pieno, z, -np.inf)
    vicino = _vicini(zz, np.max)
    spesso = 0.012 * float(np.ptp(d))
    pendenza = np.clip(occhio.verso_chi_guarda(pelle.v, pelle.n), 0, 1)
    libero = d >= vicino[i, j] - spesso * (1 + 3 * (1 - pendenza))
    dentro = (u >= 0) & (u < w) & (v >= 0) & (v < h)
    return np.where(libero & dentro, np.clip((pendenza - 0.12) / 0.5, 0, 1), 0.0), u, v


def _prendi(a: np.ndarray, u, v) -> np.ndarray:
    """Il colore dell'immagine in quel punto, sfumato tra i quattro pixel vicini."""
    h, w = a.shape[:2]
    u, v = np.clip(u - 0.5, 0, w - 1.001), np.clip(v - 0.5, 0, h - 1.001)
    i, j = v.astype(int), u.astype(int)
    fu, fv = (u - j)[:, None], (v - i)[:, None]
    return a[i, j] * (1 - fu) * (1 - fv) + a[i, j + 1] * fu * (1 - fv) + a[i + 1, j] * (1 - fu) * fv + a[i + 1, j + 1] * fu * fv


def _dentro_la_figura(maschera: np.ndarray, u, v, larghezza: int) -> np.ndarray:
    """1 ben dentro la figura, 0 sul contorno: sul filo il colore è mescolato con lo sfondo."""
    m, somma = maschera.copy(), np.zeros(maschera.shape, np.float32)
    for _ in range(larghezza):
        m = _vicini(m, np.min)
        somma += m
    h, w = maschera.shape
    ok = (u >= 0) & (u < w) & (v >= 0) & (v < h)
    return np.where(ok, (somma / larghezza)[np.clip(v.astype(int), 0, h - 1), np.clip(u.astype(int), 0, w - 1)], 0)


def soggetto_breve(descrizione: str) -> str:
    """Solo di chi o di cosa si tratta: «A chibi knight standing, holding a round shield…» → «A chibi knight standing».
    Gli accessori nominati il generatore li disegna anche dai lati da cui non si vedono; quelli veri si capiscono già
    dalla forma e dai colori del modello."""
    d = re.split(r"[,.;:]|\b(?:with|holding|wearing|carrying|featuring|and|that|which|who|its|in front of|on top of)\b",
                 " ".join((descrizione or "").split()), maxsplit=1)[0].strip()
    return d if len(d) > 3 else "A figurine"


def frase_lato(descrizione: str, da_dove: str) -> str:
    """Cosa chiedere al generatore di immagini per un lato nascosto (vedi _dipingi_lati)."""
    return (f"{soggetto_breve(descrizione)}, {da_dove}, a single painted figurine with exactly the shapes, parts and colors "
            "shown, nothing added, clean consistent colors, matte finish, even soft diffuse studio lighting, no cast shadows, "
            "plain pure white background, crisp clean silhouette, highly detailed")


def _inventato(prima: np.ndarray, dopo: np.ndarray, rilievi: np.ndarray, dentro: np.ndarray) -> float:
    """Quanto il disegno ha di suo: contorni forti dove il modello non ha né un rilievo né un cambio di colore (uno scudo
    dipinto sopra un braccio). Peli e graffi non contano: si guarda in piccolo, dove spariscono."""
    def piccolo(x, come=Image.BOX):
        return np.asarray(Image.fromarray((np.clip(x, 0, 1) * 255).astype(np.uint8)).resize((128, 128), come)).astype(np.float32) / 255

    m = piccolo(dentro.astype(np.float32)) > 0.9
    if m.sum() < 100:
        return 1.0
    a, b = _bordi(piccolo(prima), m, 1.0), _bordi(piccolo(dopo), m, 1.0)
    forma = piccolo(rilievi)
    noti = _vicini(_vicini(a + forma, np.max), np.max)
    return float(np.clip(b - 0.1 - noti * 1.2, 0, 1)[m].mean())


def _nome_del_lato(giro: float) -> str:
    """Da che parte si guarda, in parole (inglese, per il generatore di immagini)."""
    g = abs(np.degrees(np.angle(np.exp(1j * giro))))
    return ("front view" if g < 35 else "three-quarter front view" if g < 70 else "side view" if g < 115
            else "three-quarter back view, seen from behind" if g < 155 else "back view, seen from directly behind")


def _dipingi_lati(pelle: _Pelle, colori, fiducia, conta, pittore, caso, quanti: int = 3) -> tuple[np.ndarray, np.ndarray, int]:
    """I lati che l'immagine non mostra, uno alla volta, ogni volta quello con più superficie ancora da dipingere."""
    centro = (pelle.v.min(axis=0) + pelle.v.max(axis=0)) / 2
    raggio = float(np.linalg.norm(pelle.v - centro, axis=1).max())
    forma, fatti, usati = (LATO_VISTA, LATO_VISTA), 0, []
    area = pelle.area_v * conta
    for _ in range(quanti):
        manca = area * (1 - np.clip(fiducia / 0.35, 0, 1))
        if manca.sum() < area.sum() * 0.06:
            break
        scelta = None
        for g in np.radians(np.arange(0, 360, 30)):
            for alto in np.radians((12, 38)):
                if any(abs(np.angle(np.exp(1j * (g - q)))) < 0.6 for q in usati):
                    continue
                o = Occhio(centro, g, alto, 0, 0.25 / raggio)
                vale = (manca * np.clip(o.verso_chi_guarda(pelle.v, pelle.n), 0, 1) ** 1.5).sum() * (1 if alto < 0.4 else 0.93)
                if scelta is None or vale > scelta[0]:
                    scelta = (vale, o)
        if scelta is None:
            break
        o = scelta[1]
        usati.append(o.giro)
        u, v, _ = o(pelle.v)
        o.scala = LATO_VISTA * 0.84 / max(np.ptp(u), np.ptp(v), 1e-9)
        u, v, _ = o(pelle.v)
        o.cx, o.cy = LATO_VISTA / 2 - (u.min() + u.max()) / 2, LATO_VISTA / 2 - (v.min() + v.max()) / 2
        # il modello com'è adesso, con la luce che ne fa capire bene le forme, su fondo bianco
        luce = Occhio(np.zeros(3), o.giro, o.alto).spazio(pelle.n)
        ombra = 0.6 + 0.4 * np.clip(-0.3 * luce[0] + 0.55 * luce[1] + 0.75 * luce[2], 0, 1)
        pieno, z, x = _disegna(pelle, o, forma, np.concatenate([colori * ombra[:, None], np.stack(luce, axis=1)], axis=1)
                               .astype(np.float32), caso)
        prima = np.clip(np.where(pieno[..., None], x[..., :3], 1.0), 0, 1)
        rilievi = _bordi(np.concatenate([x[..., 3:] * 0.5, (np.where(pieno, z, 0) / raggio)[..., None] * 6], axis=2), pieno, 1.2)
        # quanto c'è da inventare in questo lato: se si sa già quasi tutto basta un ritocco (con più libertà il
        # generatore ci rimetterebbe anche quello che da qui non si vede, come uno zaino che sta dall'altra parte)
        in_vista = area * np.clip(o.verso_chi_guarda(pelle.v, pelle.n), 0, 1)
        ignoto = float((in_vista * (fiducia < 0.2)).sum() / max(in_vista.sum(), 1e-9))
        quanto = 0.56 if ignoto > 0.6 else 0.5 if ignoto > 0.4 else 0.42
        da_dove, nuova = _nome_del_lato(o.giro), None
        for prova in range(2):
            try:
                fatta = pittore(Image.fromarray((prima * 255).astype(np.uint8)), da_dove, quanto)
            except Exception as e:  # noqa: BLE001 - senza il pittore restano i colori sparsi
                log.info("Colori 3D: un lato non dipinto (%s)", e)
                return colori, fiducia, fatti
            if fatta is None:
                return colori, fiducia, fatti
            nuova = np.asarray(fatta.convert("RGB").resize((LATO_VISTA, LATO_VISTA), Image.LANCZOS)).astype(np.float32) / 255
            nuova_m = _senza_sfondo(nuova)
            somiglia = (nuova_m & pieno).sum() / max(1, (nuova_m | pieno).sum())
            inventato = _inventato(prima, nuova, rilievi, pieno & nuova_m)
            log.info("Colori 3D: %s, sagoma %.2f, inventato %.3f (%.2f)", da_dove, somiglia, inventato, quanto)
            if somiglia >= 0.86 and inventato <= INVENTATO:
                break
            nuova, quanto = None, quanto - 0.12  # ha cambiato la forma o aggiunto qualcosa: più fedele, una volta sola
        if nuova is None:
            continue
        vede, u, v = _si_vede(pelle, o, forma, caso)
        vede *= _dentro_la_figura(nuova_m & pieno, u, v, 6)
        preso = _prendi(_riempi_sfondo(nuova, nuova_m)[0], u, v)
        # la luce del disegno si toglie: quanta ne ha tenuta lo dicono i punti di cui si sapeva già il colore; e le tinte
        # restano quelle dell'immagine di partenza
        insieme = (vede > 0.3) & (fiducia > 0.35)
        forza = 0.6
        if insieme.sum() > 400:
            lo = np.log(ombra[insieme])
            diff = np.log((preso[insieme].mean(axis=1) + 0.03) / (colori[insieme].mean(axis=1) + 0.03))
            lo, diff = lo - lo.mean(), diff - np.median(diff)
            forza = float(np.clip((lo * np.clip(diff, -0.7, 0.7)).sum() / max((lo * lo).sum(), 1e-9), 0.25, 1))
        preso = preso / (ombra[:, None] / ombra.max()) ** forza
        if insieme.sum() > 400:
            preso = preso + np.clip(np.median(colori[insieme] - preso[insieme], axis=0), -0.1, 0.1)
        peso = vede * (1 - np.clip(fiducia / 0.35, 0, 1))
        colori = colori * (1 - peso[:, None]) + np.clip(preso, 0, 1) * peso[:, None]
        fiducia = np.maximum(fiducia, vede * 0.9)
        colori = _completa(pelle, colori, fiducia)
        fatti += 1
    return colori, fiducia, fatti


def colora(stl: Path, immagine: Path, base: bool | float = False, vista: dict | None = None, pittore=None) -> Path | None:
    """Scrive «nome.colori.png» accanto allo STL. None se la vista non si trova con sicurezza (i colori sarebbero
    sbagliati: il modello resta del suo colore unico). base: ha il piedistallo (o che parte dell'altezza è, da 0 a 1).
    vista: {"giro", "inclina", "riquadro", "sagoma"} se si sa già da che parte la foto guarda il modello (rifinisci_3d).
    pittore(immagine, da_che_parte, quanto) → immagine: chi dipinge i lati che la foto non mostra, cambiando poco (0.4) o
    di più (0.6). None: si sfumano i colori che ci sono attorno."""
    stl, immagine, inizio = Path(stl), Path(immagine), time.time()
    if not stl.exists() or not immagine.exists():
        return None
    tri = leggi_stl(stl)
    if not len(tri):
        return None
    caso = np.random.default_rng(7)
    a, oggetto = _immagine(immagine, 1024)
    if oggetto.sum() < 200:
        return None
    pelle = _Pelle(tri)
    # il piedistallo (se c'è) non è nell'immagine: non conta per la sagoma e diventa grigio scuro
    zmin, zmax = pelle.v[:, 2].min(), pelle.v[:, 2].max()
    if isinstance(base, float) and 0 < base < 1:
        soglia_base = zmin + (zmax - zmin) * base + 0.2
    else:
        soglia_base = zmin + max(3.0, (zmax - zmin) * 0.045) + 0.9 if base else -np.inf
    figura = pelle.v[:, 2] > soglia_base
    if figura.sum() < 200:
        return None
    if vista:
        occhio, sagoma = _occhio_da_vista(pelle.v[figura], vista, oggetto.shape), vista["sagoma"]
        rilievi = 0.0
    else:
        suoi = figura[pelle.f].all(axis=1)
        peso = np.where(suoi, pelle.aree, 0)
        t = caso.choice(len(tri), 90000, p=peso / peso.sum())
        r1, r2 = np.sqrt(caso.random(len(t))), caso.random(len(t))
        w = np.stack([1 - r1, r1 * (1 - r2), r1 * r2], axis=1)
        occhio, sagoma, rilievi = trova_occhio(pelle.su(pelle.v, t, w), pelle.su(pelle.n, t, w).astype(np.float32), a, oggetto)
    if sagoma < MINIMO_SAGOMA:
        log.info("Colori 3D: la sagoma non combacia abbastanza (%.2f): niente colori", sagoma)
        return None

    vede, u, v = _si_vede(pelle, occhio, oggetto.shape, caso)
    vede *= _dentro_la_figura(oggetto, u, v, 8)
    vede = np.where(figura, vede, 0)
    colori = _prendi(_riempi_sfondo(a, oggetto)[0], u, v)
    sicuri = vede > SICURO
    visti = float(pelle.area_v[sicuri].sum() / pelle.area_v.sum())
    if not sicuri.any():
        return None
    colori = _completa(pelle, _togli_luce(pelle, colori, vede, occhio, caso), vede)
    lati = 0
    if pittore is not None:
        colori, _, lati = _dipingi_lati(pelle, colori, vede, figura.astype(float), pittore, caso)
    colori = np.clip(colori, 0, 1)
    if base:
        colori[~figura] = (0.17, 0.17, 0.2)

    uscita = salva(stl, colori[pelle.f.reshape(-1)])
    log.info("Colori 3D: %s (vista %.0f°, dall'alto %.0f°, sagoma %.2f, rilievi %.2f, visti %.0f%%, lati dipinti %d, %.0f s)",
             uscita.name, np.degrees(occhio.giro) % 360, np.degrees(occhio.alto), sagoma, rilievi, 100 * visti, lati,
             time.time() - inizio)
    return uscita


def _occhio_da_vista(punti, vista: dict, forma) -> Occhio:
    """L'occhio dalla vista già trovata (senza prospettiva): il modello riempie il riquadro che occupa nella foto."""
    h, w = forma
    x0, x1, y0, y1 = (q * m for q, m in zip(vista["riquadro"], (w, w, h, h)))
    o = Occhio(np.zeros(3), vista["giro"], vista["inclina"])
    x, y, _ = o.spazio(punti)
    o.scala = ((x1 - x0) / (np.ptp(x) or 1) + (y1 - y0) / (np.ptp(y) or 1)) / 2
    o.cx = (x0 + x1) / 2 - (x.min() + x.max()) / 2 * o.scala
    o.cy = (y0 + y1) / 2 + (y.min() + y.max()) / 2 * o.scala
    return o


def salva(stl: Path, colori: np.ndarray) -> Path:
    """I colori (0..1) di ogni vertice dello STL nel loro file. Il primo pixel dice quanti vertici ci sono (così il visore
    capisce se lo STL è ancora quello di questi colori)."""
    n = len(colori)
    righe = -(-(n + 1) // LARGHEZZA_PNG)
    tela = np.zeros((righe * LARGHEZZA_PNG, 3), np.uint8)
    tela[0] = ((n >> 16) & 255, (n >> 8) & 255, n & 255)
    tela[1:n + 1] = np.clip(colori * 255 + 0.5, 0, 255).astype(np.uint8)
    uscita = Path(stl).with_name(Path(stl).stem + ".colori.png")
    Image.fromarray(tela.reshape(righe, LARGHEZZA_PNG, 3)).save(uscita)
    return uscita
