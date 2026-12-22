"""Una foto vera (del telefono) preparata per diventare un modello 3D.

Il generatore 3D si aspetta un oggetto solo, dritto, ben illuminato e intero, su fondo pulito. Una foto fatta al volo è
spesso coricata, scura, con la stanza dietro e il soggetto tagliato dal bordo: la forma che ne esce è sdraiata, cava o
con delle lastre attaccate (i bordi della foto). Qui la foto si mette a posto prima:
1. dritta: secondo il viso, se c'è una persona; se no secondo come era tenuto il telefono;
2. ritagliata: resta solo il soggetto (sfondo tolto, pezzetti sparsi via);
3. una persona a mezza figura diventa un busto, con il taglio curvo sotto le spalle come nelle statue: braccia e oggetti
   tagliati dal bordo della foto confonderebbero la forma;
4. più chiara e pulita: grana tolta, ombre aperte, ingrandita se il soggetto è piccolo.
Il viso non si cambia: si toccano solo luce, grana e contorno. Gira nel programma della scheda video (OpenCV e RMBG)."""
import os

import cv2
import numpy as np

LATO = 1536          # il soggetto preparato: il lato più lungo, in pixel
VISO_MINIMO = 0.045  # un viso più piccolo di così (rispetto alla foto) è uno sfondo, non il soggetto
_visi = {}


def leggi(percorso: str) -> np.ndarray:
    """La foto a colori (RGB), girata come dice il telefono che l'ha scattata, al massimo 3000 pixel."""
    from PIL import Image, ImageOps

    with Image.open(percorso) as img:
        img = ImageOps.exif_transpose(img).convert("RGB")
        img.thumbnail((3000, 3000), Image.LANCZOS)
        return np.asarray(img).copy()


# --- Dritta -----------------------------------------------------------------------------------------------------------
def _cascata(nome: str):
    if nome not in _visi:
        # OpenCV non apre i percorsi con lettere accentate (il nome utente di Windows): il file si legge a parte
        archivio = cv2.FileStorage(open(os.path.join(cv2.data.haarcascades, nome), encoding="utf-8").read(),
                                   cv2.FILE_STORAGE_READ | cv2.FILE_STORAGE_MEMORY)
        c = cv2.CascadeClassifier()
        c.read(archivio.getFirstTopLevelNode())
        _visi[nome] = c
    return _visi[nome]


def _ha_occhi(viso: np.ndarray) -> bool:
    """Almeno un occhio nella metà alta del viso."""
    alto = viso[: max(1, int(viso.shape[0] * 0.62))]
    lato = max(8, int(viso.shape[1] * 0.12))
    for nome in ("haarcascade_eye.xml", "haarcascade_eye_tree_eyeglasses.xml"):
        if len(_cascata(nome).detectMultiScale(alto, 1.08, 3, minSize=(lato, lato))):
            return True
    return False


def _viso(grigia: np.ndarray):
    """(sicurezza, x, y, lato) del viso più convincente, o None. Misure in frazioni della foto."""
    s = 640 / max(grigia.shape)
    piccola = cv2.resize(grigia, None, fx=s, fy=s, interpolation=cv2.INTER_AREA) if s < 1 else grigia
    piccola = cv2.createCLAHE(2.0, (8, 8)).apply(piccola)
    minimo = max(24, int(VISO_MINIMO * max(piccola.shape)))
    migliore = None
    for nome in ("haarcascade_frontalface_alt2.xml", "haarcascade_frontalface_default.xml"):
        visi, _, pesi = _cascata(nome).detectMultiScale3(piccola, 1.08, 4, minSize=(minimo, minimo),
                                                         outputRejectLevels=True)
        for (x, y, w, h), peso in zip(visi, np.ravel(pesi)):
            if not _ha_occhi(piccola[y:y + h, x:x + w]):
                continue  # una macchia che somiglia a un viso (una ruota, un nodo del legno): senza occhi non lo è
            # un viso grande e sicuro vale più di una macchia che gli somiglia
            voto = float(peso) * (w / max(piccola.shape)) ** 0.5
            if migliore is None or voto > migliore[0]:
                alto, largo = piccola.shape
                migliore = (voto, x / largo, y / alto, w / largo, h / alto)
    return migliore


def raddrizza(foto: np.ndarray, gira: int | None = None, dritta: bool = False) -> tuple[np.ndarray, tuple | None, int]:
    """(foto dritta, viso, gradi). `gira`: di quanto va girata in senso orario secondo il telefono (0, 90, 180, 270).
    dritta: il telefono l'ha già raddrizzata (sapeva com'era tenuto): si cerca il viso solo così com'è."""
    grigia = cv2.cvtColor(foto, cv2.COLOR_RGB2GRAY)
    trovati = {}
    for quarti in range(1 if dritta else 4):
        v = _viso(np.ascontiguousarray(np.rot90(grigia, -quarti)))
        if v:
            trovati[quarti * 90] = v
    if trovati:
        # tra due versi quasi uguali vince quello detto dal telefono
        gradi = max(trovati, key=lambda g: trovati[g][0] * (1.25 if g == gira else 1.0))
        return np.ascontiguousarray(np.rot90(foto, -(gradi // 90))), trovati[gradi][1:], gradi
    gradi = int(gira or 0) % 360
    return np.ascontiguousarray(np.rot90(foto, -(gradi // 90))), None, gradi


# --- Solo il soggetto ---------------------------------------------------------------------------------------------------
def ritaglia(foto: np.ndarray, rmbg) -> np.ndarray:
    """La maschera del soggetto (0..1, bordi morbidi): il pezzo più grande e quelli che contano accanto."""
    import torch
    import torch.nn.functional as F

    alto, largo = foto.shape[:2]
    dispositivo = next(rmbg.parameters()).device
    x = torch.from_numpy(foto).to(dispositivo).float().permute(2, 0, 1)[None] / 255
    x = F.interpolate(x, (1024, 1024), mode="bilinear", antialias=True) - 0.5
    with torch.no_grad():
        m = rmbg(x)[0][0]
    m = F.interpolate(m, (alto, largo), mode="bilinear")[0, 0]
    m = ((m - m.min()) / (m.max() - m.min() + 1e-6)).float().cpu().numpy()
    piena = (m > 0.5).astype(np.uint8)
    n, nomi, dati, _ = cv2.connectedComponentsWithStats(piena)
    if n > 1:
        aree = dati[1:, cv2.CC_STAT_AREA]
        buoni = 1 + np.nonzero(aree >= aree.max() * 0.08)[0]
        tieni = cv2.dilate(np.isin(nomi, buoni).astype(np.uint8), np.ones((9, 9), np.uint8))
        m = m * tieni
    return m


def _tocca_il_bordo(maschera: np.ndarray) -> bool:
    """Il soggetto è tagliato dalla foto: arriva al bordo sotto o di lato per un bel tratto."""
    piena = maschera > 0.5
    lati = (piena[-3:].any(axis=0), piena[:, :3].any(axis=1), piena[:, -3:].any(axis=1), piena[:3].any(axis=0))
    return any(float(l.mean()) > 0.05 for l in lati)


def _busto(maschera: np.ndarray, viso: tuple) -> np.ndarray:
    """Il taglio da statua: sotto il mento la figura si stringe in una curva, all'altezza delle clavicole."""
    alto, largo = maschera.shape
    x, y, w, h = viso[0] * largo, viso[1] * alto, viso[2] * largo, viso[3] * alto
    cx, mento = x + w / 2, y + h * 1.02
    fondo = min(mento + h * 0.5, alto - 1)       # dove finisce il busto
    spalle = mento - h * 0.22                    # da qui in giù comincia a stringersi
    yy, xx = np.mgrid[0:alto, 0:largo].astype(np.float32)
    mezzo = w * 1.08                             # quanto è largo al massimo, da una parte
    t = np.clip((yy - spalle) / max(1, fondo - spalle), 0, 1)
    limite = mezzo * (1 - t ** 2.6) ** (1 / 2.6)  # sopra le spalle resta larga uguale: testa e capelli ci stanno
    dentro = np.clip((limite - np.abs(xx - cx)) / 2 + 0.5, 0, 1) * (yy <= fondo)
    return maschera * dentro


# --- Luce e grana ---------------------------------------------------------------------------------------------------------
def pulisci(foto: np.ndarray, maschera: np.ndarray) -> np.ndarray:
    """Meno grana, ombre più aperte: il generatore 3D legge la forma dalle ombre, e nel nero non legge niente."""
    grigia = cv2.cvtColor(foto, cv2.COLOR_RGB2GRAY)
    grana = float(np.median(np.abs(cv2.Laplacian(grigia, cv2.CV_32F))))
    if grana > 2:
        forza = float(np.clip(grana * 0.9, 2, 6))
        foto = cv2.fastNlMeansDenoisingColored(foto, None, forza, forza, 5, 15)
    lab = cv2.cvtColor(foto, cv2.COLOR_RGB2LAB)
    dentro = maschera > 0.5
    if dentro.any():
        meta = float(np.median(lab[..., 0][dentro])) / 255
        gamma = float(np.clip(np.log(0.55) / np.log(np.clip(meta, 0.05, 0.95)), 0.55, 1.15))
        curva = (np.linspace(0, 1, 256) ** gamma * 255).astype(np.uint8)
        lab[..., 0] = cv2.createCLAHE(1.4, (6, 6)).apply(cv2.LUT(lab[..., 0], curva))
    return cv2.cvtColor(lab, cv2.COLOR_LAB2RGB)


def prepara(percorso: str, uscita: str, rmbg, gira: int | None = None, busto: bool = True, dritta: bool = False) -> dict:
    """Scrive in `uscita` (PNG con lo sfondo trasparente) il soggetto pronto per il 3D. Dice cosa ha trovato."""
    from PIL import Image

    foto, viso, gradi = raddrizza(leggi(percorso), gira, dritta)
    maschera = ritaglia(foto, rmbg)
    if float((maschera > 0.5).mean()) < 0.005:
        raise RuntimeError("nella foto non trovo un oggetto chiaro: riprova più vicino, con più luce e uno sfondo semplice")
    alto, largo = maschera.shape
    tagliato, esce = False, _tocca_il_bordo(maschera)
    if viso:
        if maschera[int((viso[1] + viso[3] / 2) * alto), int((viso[0] + viso[2] / 2) * largo)] < 0.5:
            viso = None  # il viso è fuori dal soggetto: un quadro, un poster
        else:
            # una figura intera (una persona in piedi, una statuina) resta intera: il busto serve quando il corpo
            # esce dalla foto, perché la forma si inventerebbe una lastra lungo il taglio
            if busto and _tocca_il_bordo(maschera):
                maschera = _busto(maschera, viso)
                tagliato = True
    foto = pulisci(foto, maschera)
    ys, xs = np.nonzero(maschera > 0.02)
    y0, y1, x0, x1 = (int(v) for v in (ys.min(), ys.max() + 1, xs.min(), xs.max() + 1))
    if viso:  # dov'è il viso nella foto ritagliata
        viso = ((viso[0] * largo - x0) / (x1 - x0), (viso[1] * alto - y0) / (y1 - y0),
                viso[2] * largo / (x1 - x0), viso[3] * alto / (y1 - y0))
    foto, maschera = foto[y0:y1, x0:x1], maschera[y0:y1, x0:x1]
    s = LATO / max(foto.shape[:2])
    if abs(s - 1) > 0.02:
        come = cv2.INTER_LANCZOS4 if s > 1 else cv2.INTER_AREA
        nuova = (max(1, round(foto.shape[1] * s)), max(1, round(foto.shape[0] * s)))
        foto = cv2.resize(foto, nuova, interpolation=come)
        maschera = cv2.resize(maschera, nuova, interpolation=cv2.INTER_LINEAR)
    m = np.clip((maschera - 0.35) / 0.35, 0, 1)  # bordo netto: un alone attorno diventerebbe uno spessore
    rgba = np.dstack([foto, (m * 255 + 0.5).astype(np.uint8)])
    Image.fromarray(rgba, "RGBA").save(uscita)
    return {"persona": bool(viso), "busto": tagliato, "esce": esce and not tagliato, "girata": gradi, "ingrandita": round(float(s), 2),
            "viso": [round(float(v), 3) for v in viso] if viso else None}
