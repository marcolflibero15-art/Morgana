"""La rifinitura dei modelli 3D (gira nel programma della scheda video).

Il generatore non fa una superficie ma un volume: una griglia di 512 cubetti per lato che dice, punto per punto, dentro o
fuori. Le correzioni si fanno lì, prima di tirarne fuori la superficie: così il modello esce sempre chiuso (stampabile),
anche dove toccava il bordo della griglia o dove si taglia e si aggiunge qualcosa.
- via la polvere: i pezzetti staccati;
- un busto finisce come una statua: un pezzo solo, le spalle tonde, il fondo tagliato piano e un piedistallo fuso sotto;
- via le bollicine: dove la foto è poco nitida restano dei puntini sporgenti (sui capelli, sulla schiena); si riconoscono
  perché sporgono da soli in una zona liscia, e si riportano alla superficie attorno. Il viso non si tocca: lì ogni piccola
  sporgenza conta."""
import numpy as np
import trimesh

PENDENZA = 4.0  # quanto cambia il valore della griglia da un cubetto al vicino, vicino alla superficie


def _vicinato(forma: trimesh.Trimesh):
    """La media dei vicini di ogni vertice, come matrice sparsa (moltiplicarla più volte = guardare più lontano)."""
    from scipy.sparse import coo_matrix, diags

    e = forma.edges_unique
    n = len(forma.vertices)
    i, j = np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]]
    m = coo_matrix((np.ones(len(i), np.float32), (i, j)), shape=(n, n)).tocsr()
    quanti = np.asarray(m.sum(axis=1)).ravel()
    return diags(1 / np.maximum(quanti, 1)).dot(m).tocsr().astype(np.float32)


def togli_bollicine(forma: trimesh.Trimesh, salva=None, giri: int = 2) -> int:
    """Riporta alla superficie le sporgenze piccole e isolate. salva: i vertici da non toccare (il viso)."""
    vicini = _vicinato(forma)
    tolte = 0
    for _ in range(giri):
        v = forma.vertices.astype(np.float32)
        liscia = v
        for _ in range(28):  # circa cinque «cubetti» attorno: più larga di una bollicina
            liscia = vicini.dot(liscia)
        fuori = ((v - liscia) * forma.vertex_normals.astype(np.float32)).sum(axis=1)
        attorno = np.abs(fuori)
        for _ in range(60):  # quanto è mossa la superficie in un giro più largo
            attorno = vicini.dot(attorno)
        lato = float(np.median(forma.edges_unique_length))
        spicca = (fuori > np.maximum(attorno * 1.7, lato * 0.22)).astype(np.float32)
        for _ in range(4):  # anche i fianchi della bollicina
            spicca = np.maximum(spicca, vicini.dot(spicca) * 1.6)
        peso = np.clip(spicca, 0, 1)
        if salva is not None:
            peso = np.where(salva, 0, peso)
        for _ in range(2):
            peso = vicini.dot(peso)
        tolte += int((peso > 0.5).sum())
        forma.vertices = v + (liscia - v) * peso[:, None]
    return tolte


# --- Il volume --------------------------------------------------------------------------------------------------------------
# La griglia ha gli assi (destra, su, verso chi guarda); il modello finito è come lo vuole la stampante: Z in alto.
def chiudi(griglia: np.ndarray, polvere: float = 0.01) -> np.ndarray:
    """Un cubetto di vuoto tutto attorno (la superficie non può finire aperta contro il bordo) e via i pezzetti."""
    from scipy.ndimage import find_objects, label

    g = np.asarray(griglia, np.float32)
    # il verso: attorno all'oggetto c'è il vuoto, quindi ai bordi il valore dev'essere negativo
    bordi = np.concatenate([g[[0, -1]].ravel(), g[:, [0, -1]].ravel(), g[:, :, [0, -1]].ravel()])
    if np.nanmedian(bordi) > 0:
        g = -g
    g = np.pad(np.nan_to_num(g, nan=-1.0), 1, constant_values=-PENDENZA)
    nomi, quanti = label(g > 0)
    if quanti > 1:
        grandi = np.bincount(nomi.ravel())
        grandi[0] = 0
        for n, zona in enumerate(find_objects(nomi), 1):
            if grandi[n] < grandi.max() * polvere:
                g[zona][nomi[zona] == n] = -PENDENZA
    return g


def _riduci(g: np.ndarray, lato: int = 384) -> np.ndarray:
    """Il volume con meno cubetti, mediando i vicini. Un modello finito ha circa 200 mila facce: con 512 cubetti per lato
    ne nascono milioni, che poi si buttano quasi tutte (e intanto passano i minuti)."""
    import torch

    if g.shape[0] <= lato:
        return g
    v = torch.nn.functional.interpolate(torch.from_numpy(g)[None, None], size=(lato,) * 3, mode="trilinear",
                                        align_corners=True)
    return v[0, 0].numpy()


def superficie(g: np.ndarray, passo: int = 1) -> trimesh.Trimesh:
    """La superficie del volume, in piedi (Z in alto), grande circa 2 come esce dal generatore."""
    from skimage import measure

    v, f, _, _ = measure.marching_cubes(g, 0, method="lewiner", step_size=passo)
    v = (v - g.shape[0] / 2) / (g.shape[0] / 2)
    return trimesh.Trimesh(np.stack([v[:, 0], -v[:, 2], v[:, 1]], 1).astype(np.float32), np.ascontiguousarray(f[:, ::-1]), process=False)


class Vista:
    """Da che parte la foto guarda il modello: per ogni punto, dove cade sulla foto (colonna e riga, da 0 a 1)."""

    def __init__(self, forma: trimesh.Trimesh, foto_png: str):
        from pathlib import Path

        import colori_3d

        self.c3d = colori_3d
        _, oggetto = colori_3d._immagine(Path(foto_png), lato=512)
        self.alto, self.largo = oggetto.shape
        punti = np.asarray(trimesh.sample.sample_surface(forma, 30000, seed=3)[0])
        self.giro, self.inclina, self.sagoma = colori_3d.trova_vista(punti, oggetto)
        ys, xs = np.nonzero(oggetto)
        self.x0, self.lx, self.y1, self.ly = xs.min(), np.ptp(xs), ys.max(), np.ptp(ys)
        px, py, _ = colori_3d._vista(punti, self.giro, self.inclina)
        self.px, self.lpx, self.py, self.lpy = px.min(), np.ptp(px) or 1, py.min(), np.ptp(py) or 1

    def dove(self, punti):
        x, y, d = self.c3d._vista(np.asarray(punti), self.giro, self.inclina)
        return ((self.x0 + (x - self.px) / self.lpx * self.lx) / self.largo,
                (self.y1 - (y - self.py) / self.lpy * self.ly) / self.alto, d)

    def visti(self, u, v, d):
        """I punti che la foto vede davvero (non coperti da altri)."""
        n = 170
        i, j = np.clip((v * n).astype(int), 0, n - 1), np.clip((u * n).astype(int), 0, n - 1)
        piu = np.full((n, n), -np.inf)
        np.maximum.at(piu, (i, j), d)
        return d >= piu[i, j] - 0.03 * float(np.ptp(d))


def _sagoma_busto(g: np.ndarray, taglio: int) -> np.ndarray:
    """Le spalle finiscono tonde, viste da davanti e da sopra, e non con il taglio dritto del bordo della foto."""
    n, alto = g.shape[0], int(np.nonzero((g > 0).any(axis=(0, 2)))[0][-1]) - taglio
    testa = np.argwhere((g[:, taglio + int(alto * 0.55):taglio + int(alto * 0.95), :] > 0).any(axis=1))
    lo, hi = np.percentile(testa, 3, axis=0), np.percentile(testa, 97, axis=0)
    petto = np.argwhere((g[:, taglio:taglio + max(2, alto // 12), :] > 0).any(axis=1)).mean(axis=0)
    cx, cz = (lo[0] + hi[0]) / 2, ((lo[1] + hi[1]) / 2 + petto[1]) / 2
    ax, az = (hi[0] - lo[0]) * 1.2, (hi[1] - lo[1]) * 1.05
    x, z = np.arange(n, dtype=np.float32)[:, None], np.arange(n, dtype=np.float32)[None, :]
    lontano = (np.abs((x - cx) / ax) ** 2.4 + np.abs((z - cz) / az) ** 2.4) ** (1 / 2.4)  # 1 = sul bordo
    curva = max(1.0, alto * 0.42)  # fin dove il busto si allarga, salendo
    for k in range(taglio, min(g.shape[1], taglio + int(alto * 0.6))):
        giu = max(0.0, 1 - (k - taglio) / curva)
        largo = 0.62 + 0.38 * (1 - giu ** 2.2) ** (1 / 2.2)
        g[:, k, :] = np.minimum(g[:, k, :], np.clip((largo - lontano) * ax, -1, 1) * PENDENZA)
    return g


def _piedistallo(g: np.ndarray, taglio: int) -> tuple[np.ndarray, float]:
    """Il volume tagliato piano a `taglio` cubetti da terra, con un piedistallo tondo fuso sotto. E quanto è alto."""
    from scipy.ndimage import label

    n = g.shape[0]
    pieno = np.nonzero((g > 0).any(axis=(0, 2)))[0]
    alto = int(pieno[-1] - pieno[0])
    a = int(alto * 0.17)
    spazio = max(0, a + 2 - taglio)  # sotto serve posto per il piedistallo: la griglia si allunga
    if spazio:
        g = np.pad(g, ((0, 0), (spazio, 0), (0, 0)), constant_values=-PENDENZA)
        taglio += spazio
    y = np.arange(g.shape[1], dtype=np.float32)
    g[:, :taglio, :] = -PENDENZA
    nomi, quanti = label(g > 0)
    if quanti > 1:  # il taglio può staccare un oggetto che stava davanti
        g[(nomi != np.bincount(nomi.ravel())[1:].argmax() + 1) & (nomi > 0)] = -PENDENZA
    fetta = np.argwhere((g[:, taglio + 1:taglio + 1 + max(2, alto // 40), :] > 0).any(axis=1))
    lo, hi = np.percentile(fetta, 4, axis=0), np.percentile(fetta, 96, axis=0)
    cx, cz = (lo + hi) / 2
    r = float(np.clip((hi - lo).min() * 0.36, alto * 0.13, alto * 0.25))
    # dal basso: base larga con lo spigolo smussato, gola stretta, e di nuovo largo dove entra nel busto
    quote = np.array([0, 0.05, 0.20, 0.27, 0.42, 0.62, 0.84, 1.0, 1.10]) * a + taglio - a
    raggi = np.array([1.14, 1.20, 1.20, 1.10, 0.80, 0.70, 0.76, 0.94, 0.94]) * r
    raggio = np.interp(y, quote, raggi)
    x = np.arange(n, dtype=np.float32)
    da_centro = np.sqrt((x[:, None] - cx) ** 2 + (x[None, :] - cz) ** 2)
    for k in range(int(quote[0]), int(quote[-1]) + 1):
        dentro = min(k - quote[0] + 0.5, quote[-1] - k + 0.5)  # quanto manca a uscire, sotto o sopra
        g[:, k, :] = np.maximum(g[:, k, :], np.clip(np.minimum(raggio[k] - da_centro, dentro), -1, 1) * PENDENZA)
    return g, float(a)


def rifinisci(griglia: np.ndarray, foto: dict | None = None, foto_png: str = "") -> trimesh.Trimesh:
    """Dal volume al modello finito. foto: quello che dice prepara_foto (una persona, un busto, dov'è il viso)."""
    if not foto:
        return superficie(chiudi(griglia))
    if not foto.get("persona"):  # una foto vera: i pezzi staccati e piatti sono sfondo rimasto attaccato al ritaglio
        return superficie(chiudi(griglia, 0.12))
    g = chiudi(_riduci(np.asarray(griglia, np.float32)))
    vista = Vista(superficie(g, 2), foto_png)
    foto["piedistallo"] = 0.0
    if foto.get("busto"):
        g = chiudi(g, 1.0)  # solo il pezzo più grande
        pieno = np.nonzero((g > 0).any(axis=(0, 2)))[0]
        # il taglio: abbastanza su da togliere il bordo frastagliato, ma sempre sotto le spalle
        taglio = int(pieno[0] + (pieno[-1] - pieno[0]) * 0.13)
        g = _sagoma_busto(g, taglio)
        prima = g.shape[1]
        g, a = _piedistallo(g, taglio)
        forma = superficie(g)
        forma.apply_translation([0, 0, -(g.shape[1] - prima) / (g.shape[0] / 2)])  # la griglia si è allungata sotto
        foto["piedistallo"] = a / (g.shape[0] / 2) / float(forma.extents[2])
    else:
        forma = superficie(g)
    u, v, d = vista.dove(forma.vertices)
    x, y, w, h = foto["viso"]
    viso = vista.visti(u, v, d) & (u > x) & (u < x + w) & (v > y) & (v < y + h)
    # dove sta sulla foto quello che è rimasto (senza il piedistallo): serve a riprendere i colori
    z0, alto = forma.bounds[0][2], forma.extents[2]
    corpo = forma.vertices[:, 2] > z0 + alto * foto["piedistallo"] + (0.002 * alto if foto["piedistallo"] else -1)
    foto["vista"] = {"giro": vista.giro, "inclina": vista.inclina, "sagoma": vista.sagoma,
                     "riquadro": [float(q) for q in (u[corpo].min(), u[corpo].max(), v[corpo].min(), v[corpo].max())]}
    print(f"3D: bollicine tolte {togli_bollicine(forma, viso)}, sagoma {vista.sagoma:.2f}", flush=True)
    return forma
