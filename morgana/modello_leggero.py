"""I modelli 3D per gli apparecchi leggeri (il telefono, un PC senza scheda video a parte).

Un modello da stampare ha facilmente duecentomila triangoli e pesa anche quindici mega: su un telefono vuol dire secondi per
scaricarlo, altri secondi per leggerlo e poi un ologramma che va a scatti. Qui se ne fa una versione leggera: gli stessi
pezzi, con gli stessi nomi e nello stesso ordine di quelli che trova la pagina, ma con meno triangoli dove non si vede la
differenza (gli spigoli restano vivi). Pesa meno di un mega, si fa una volta sola e resta pronta.

I vertici vicini si uniscono in uno solo, messo dove si incontrano le facce attorno (non a metà strada: così un cubo resta
un cubo). La pagina la legge in un attimo: un'intestazione in JSON, poi le posizioni in numeri a 16 bit e, se il modello ha i
suoi colori (vedi colori_3d.py), un rosso, un verde e un blu per ogni punto.
"""
import hashlib
import json
import logging
import struct
import threading
from pathlib import Path

import numpy as np

from . import config

log = logging.getLogger("morgana")
VERSIONE = 2
MAX_PEZZI = 12              # come nella pagina (ologramma.js): i pezzi più grandi, gli altri insieme in «Altri pezzi»
MAX_DIVISIBILI = 200_000    # oltre, la pagina non cerca i pezzi: è un pezzo unico
MASSIMO_TRIANGOLI = 6_000_000
_lavoro = threading.Lock()  # uno alla volta: due modelli grandi insieme riempirebbero la memoria


class NonSiPuo(ValueError):
    """Questo file va letto intero (più oggetti, compresso, di un tipo che qui non si legge)."""


# --- Leggere i file ---------------------------------------------------------------------------------------------------
def _stl(dati: bytes) -> np.ndarray:
    n = struct.unpack_from("<I", dati, 80)[0] if len(dati) >= 84 else 0
    if n and len(dati) >= 84 + n * 50:
        if n > MASSIMO_TRIANGOLI:
            raise NonSiPuo("troppi triangoli")
        tipo = np.dtype([("normale", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
        return np.frombuffer(dati, tipo, count=n, offset=84)["v"].astype(np.float32)
    righe = [r.split()[1:4] for r in dati.decode("utf-8", "ignore").splitlines() if r.lstrip().startswith("vertex")]
    if len(righe) < 3 or len(righe) % 3:
        raise NonSiPuo("non è uno STL che si legge")
    return np.array(righe, np.float32).reshape(-1, 3, 3)


_TIPI_GLB = {5120: "<i1", 5121: "<u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}


def _matrice(nodo: dict) -> np.ndarray:
    if "matrix" in nodo:
        return np.array(nodo["matrix"], np.float64).reshape(4, 4).T
    m = np.eye(4)
    x, y, z, w = nodo.get("rotation", (0, 0, 0, 1))
    giro = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    m[:3, :3] = giro * np.array(nodo.get("scale", (1, 1, 1)))
    m[:3, 3] = nodo.get("translation", (0, 0, 0))
    return m


def _glb(dati: bytes) -> np.ndarray:
    """Solo i GLB con una forma sola (quelli creati da Morgana): con più oggetti contano i loro nomi, e si legge l'originale."""
    if dati[:4] != b"glTF":
        raise NonSiPuo("non è un GLB")
    lungo = struct.unpack_from("<I", dati, 12)[0]
    g = json.loads(dati[20:20 + lungo])
    if g.get("extensionsRequired") or g.get("animations") or g.get("skins"):
        raise NonSiPuo("GLB compresso o animato")
    inizio = 20 + lungo + 8
    forme = []

    def visita(i: int, sopra: np.ndarray):
        nodo = g["nodes"][i]
        qui = sopra @ _matrice(nodo)
        if "mesh" in nodo:
            forme.extend((p, qui) for p in g["meshes"][nodo["mesh"]]["primitives"])
        for figlio in nodo.get("children", []):
            visita(figlio, qui)

    for radice in g["scenes"][g.get("scene", 0)]["nodes"]:
        visita(radice, np.eye(4))
    if len(forme) != 1:
        raise NonSiPuo("più oggetti")
    forma, m = forme[0]

    def leggi(quale: int, colonne: int) -> np.ndarray:
        a = g["accessors"][quale]
        if "sparse" in a or "bufferView" not in a:
            raise NonSiPuo("dati sparsi")
        v = g["bufferViews"][a["bufferView"]]
        if v.get("buffer", 0) != 0 or "uri" in g["buffers"][0]:
            raise NonSiPuo("dati in un altro file")
        tipo = np.dtype(_TIPI_GLB[a["componentType"]])
        da = inizio + v.get("byteOffset", 0) + a.get("byteOffset", 0)
        passo = v.get("byteStride") or tipo.itemsize * colonne
        if passo == tipo.itemsize * colonne:
            return np.frombuffer(dati, tipo, count=a["count"] * colonne, offset=da).reshape(-1, colonne)
        return np.ndarray((a["count"], colonne), tipo, dati, da, (passo, tipo.itemsize))

    if forma.get("mode", 4) != 4 or g["accessors"][forma["attributes"]["POSITION"]]["componentType"] != 5126:
        raise NonSiPuo("non è fatto di triangoli")
    v = leggi(forma["attributes"]["POSITION"], 3).astype(np.float64)
    v = (v @ m[:3, :3].T + m[:3, 3]).astype(np.float32)
    if "indices" in forma:
        v = v[leggi(forma["indices"], 1).reshape(-1)]
    if len(v) // 3 > MASSIMO_TRIANGOLI:
        raise NonSiPuo("troppi triangoli")
    return v[:len(v) // 3 * 3].reshape(-1, 3, 3)


def leggi(percorso: Path) -> np.ndarray:
    """I triangoli del file (n, 3, 3), girati come li gira la pagina (l'alto lungo Y)."""
    tipo, dati = percorso.suffix.lower(), percorso.read_bytes()
    if tipo == ".stl":
        t, gira = _stl(dati), True
    elif tipo == ".glb":
        t = _glb(dati)
        lati = t.reshape(-1, 3).max(0) - t.reshape(-1, 3).min(0)
        gira = lati[2] > lati[1] * 1.25
    else:
        raise NonSiPuo("si legge l'originale")
    if gira:  # l'alto lungo Z: (x, y, z) → (x, z, -y)
        t = np.stack([t[..., 0], t[..., 2], -t[..., 1]], axis=-1)
    if not len(t) or not np.isfinite(t).all():
        raise NonSiPuo("file rovinato")
    return t


def _tinte(percorso: Path, quanti: int) -> np.ndarray | None:
    """I colori veri accanto allo STL, un punto alla volta (n, 3, 3); None se non ci sono o sono di un'altra versione."""
    file = percorso.with_name(percorso.stem + ".colori.png")
    if percorso.suffix.lower() != ".stl" or not file.is_file():
        return None
    try:
        from PIL import Image

        with Image.open(file) as i:
            c = np.asarray(i.convert("RGB")).reshape(-1, 3)
        punti = int(c[0, 0]) << 16 | int(c[0, 1]) << 8 | int(c[0, 2])
        return c[1:punti + 1].reshape(-1, 3, 3) if punti == quanti * 3 and len(c) > punti else None
    except Exception as e:  # noqa: BLE001 - senza colori l'ologramma si vede lo stesso
        log.info("Ologramma: colori di «%s» non letti (%s)", percorso.name, e)
        return None


# --- I pezzi: le parti che non si toccano tra loro (le stesse regole di dividiInPezzi e riordinaPezzi nella pagina) ----
def _salda(punti: np.ndarray) -> tuple[np.ndarray, int]:
    """Per ogni vertice il suo numero: quelli nello stesso posto (a un decimillesimo) hanno lo stesso."""
    q = np.trunc(punti.astype(np.float64) * 1e4 + 0.5).astype(np.int64)
    q -= q.min(0)
    lati = q.max(0) + 1
    if float(lati[0]) * float(lati[1]) * float(lati[2]) < 9e18:  # un numero solo per posto: molto più svelto
        _, numero = np.unique(q[:, 0] * lati[1] * lati[2] + q[:, 1] * lati[2] + q[:, 2], return_inverse=True)
    else:
        _, numero = np.unique(q, axis=0, return_inverse=True)
    numero = numero.reshape(-1)
    return numero, int(numero.max()) + 1


def _gruppi(tri: np.ndarray, n: int) -> np.ndarray:
    """Per ogni triangolo il gruppo di triangoli collegati a cui appartiene."""
    etichetta = np.arange(n)
    a, b = np.concatenate([tri[:, 0], tri[:, 0]]), np.concatenate([tri[:, 1], tri[:, 2]])
    while True:
        minore = np.minimum(etichetta[a], etichetta[b])
        nuova = etichetta.copy()
        np.minimum.at(nuova, a, minore)
        np.minimum.at(nuova, b, minore)
        np.minimum.at(nuova, etichetta[a], minore)  # si aggancia anche il capo del gruppo: bastano pochi giri
        np.minimum.at(nuova, etichetta[b], minore)
        while True:
            salto = nuova[nuova]
            if (salto == nuova).all():
                break
            nuova = salto
        if (nuova == etichetta).all():
            return etichetta[tri[:, 0]]
        etichetta = nuova


def dividi(t: np.ndarray) -> list[tuple[str, np.ndarray]]:
    """I pezzi: (nome, quali triangoli)."""
    n = len(t)
    if n > MAX_DIVISIBILI or n < 4:
        return [("Pezzo unico", np.arange(n))]
    numero, quanti = _salda(t.reshape(-1, 3))
    gruppo = _gruppi(numero.reshape(-1, 3), quanti)
    _, prima, di, conta = np.unique(gruppo, return_index=True, return_inverse=True, return_counts=True)
    if len(prima) < 2:
        return [("Pezzo unico", np.arange(n))]
    di = di.reshape(-1)
    grandi = [k for k in np.argsort(prima, kind="stable") if conta[k] >= n * 0.005]
    grandi.sort(key=lambda k: -conta[k])
    ordine = np.argsort(di, kind="stable")
    fette = np.split(ordine, np.cumsum(conta)[:-1])
    pezzi = [(f"Pezzo {i + 1}", fette[k]) for i, k in enumerate(grandi)]
    piccoli = conta < n * 0.005
    if piccoli.any():
        pezzi.append(("Minuterie", np.flatnonzero(piccoli[di])))
    pezzi.sort(key=lambda p: -len(p[1]))
    if len(pezzi) > MAX_PEZZI:
        resto = pezzi[MAX_PEZZI - 1:]
        pezzi = pezzi[:MAX_PEZZI - 1] + [("Altri pezzi", np.concatenate([q for _, q in resto]))]
    return pezzi


# --- Alleggerire --------------------------------------------------------------------------------------------------------
def _celle(t: np.ndarray, di: np.ndarray, lato: float) -> tuple[np.ndarray, np.ndarray, int]:
    """Ogni vertice nella sua cella (celle diverse per pezzi diversi): i triangoli che restano, e la cella dei vertici."""
    p = t.reshape(-1, 3)
    q = np.floor((p - p.min(0)) / lato).astype(np.int64)
    lati = q.max(0) + 1
    chiave = ((np.repeat(di, 3) * lati[0] + q[:, 0]) * lati[1] + q[:, 1]) * lati[2] + q[:, 2]
    _, cella = np.unique(chiave, return_inverse=True)
    cella = cella.reshape(-1)
    tri = cella.reshape(-1, 3)
    vivi = (tri[:, 0] != tri[:, 1]) & (tri[:, 1] != tri[:, 2]) & (tri[:, 0] != tri[:, 2])
    ordinati = np.sort(tri[vivi], axis=1)
    k = int(cella.max()) + 1
    if k < 2_000_000:
        _, uno = np.unique((ordinati[:, 0] * k + ordinati[:, 1]) * k + ordinati[:, 2], return_index=True)
    else:
        _, uno = np.unique(ordinati, axis=0, return_index=True)
    return np.flatnonzero(vivi)[np.sort(uno)], cella, k


def alleggerisci(t: np.ndarray, di: np.ndarray, facce: int, tinte: np.ndarray | None = None) -> tuple:
    """(triangoli, di quale pezzo, i loro colori) con al massimo circa `facce` triangoli."""
    if len(t) <= facce:
        return t, di, tinte
    lungo = float((t.reshape(-1, 3).max(0) - t.reshape(-1, 3).min(0)).max()) or 1.0
    piccolo, grande, buono = lungo / 2000, lungo / 12, None
    for _ in range(9):  # si cerca la misura della cella: la più fine che sta nel numero voluto
        lato = (piccolo * grande) ** 0.5
        restano, cella, k = _celle(t, di, lato)
        if len(restano) > facce:
            piccolo = lato
        else:
            grande, buono = lato, (restano, cella, k, lato)
            if len(restano) > facce * 0.93:
                break
    restano, cella, k, lato = buono or (*_celle(t, di, grande), grande)
    # il punto di ogni cella: dove si incontrano i piani delle facce che ci passano (così gli spigoli restano vivi)
    p = t.reshape(-1, 3).astype(np.float64)
    quanti = np.bincount(cella, minlength=k).astype(np.float64)
    medio = np.stack([np.bincount(cella, p[:, i], k) for i in range(3)], 1) / quanti[:, None]
    n = np.cross(t[:, 1].astype(np.float64) - t[:, 0], t[:, 2].astype(np.float64) - t[:, 0])
    area = np.linalg.norm(n, axis=1)
    n /= np.maximum(area, 1e-30)[:, None]
    nv, av, rel = np.repeat(n, 3, 0), np.repeat(area, 3), p - medio[cella]
    dist = (nv * rel).sum(1)
    a = np.zeros((k, 3, 3))
    b = np.zeros((k, 3))
    for i in range(3):
        b[:, i] = np.bincount(cella, av * nv[:, i] * dist, k)
        for j in range(i, 3):
            a[:, i, j] = a[:, j, i] = np.bincount(cella, av * nv[:, i] * nv[:, j], k)
    peso = np.maximum(np.trace(a, axis1=1, axis2=2), 1e-30)
    a[:, range(3), range(3)] += (peso * 0.02)[:, None]  # dove è piatto resta il punto medio
    spinta = np.linalg.solve(a, b[..., None])[..., 0]
    lungo_spinta = np.linalg.norm(spinta, axis=1)
    spinta *= np.minimum(1, lato * 0.9 / np.maximum(lungo_spinta, 1e-30))[:, None]
    fuori = (medio + spinta).astype(np.float32)[cella.reshape(-1, 3)[restano]]
    if tinte is not None:  # il colore di una cella è la media di quelli che c'erano
        c = tinte.reshape(-1, 3).astype(np.float64)
        media = np.stack([np.bincount(cella, c[:, i], k) for i in range(3)], 1) / quanti[:, None]
        tinte = np.clip(np.rint(media), 0, 255).astype(np.uint8)[cella.reshape(-1, 3)[restano]]
    return fuori, di[restano], tinte


# --- Il file leggero ----------------------------------------------------------------------------------------------------
def crea(percorso: Path, facce: int) -> bytes:
    t = leggi(percorso)
    pezzi = dividi(t)
    di = np.zeros(len(t), np.int64)
    for i, (_, quali) in enumerate(pezzi):
        di[quali] = i
    vere = _tinte(percorso, len(t))
    leggeri, suoi, tinte = alleggerisci(t, di, facce, vere)
    basso, alto = t.reshape(-1, 3).min(0), t.reshape(-1, 3).max(0)
    ordine = np.argsort(suoi, kind="stable")
    conta = np.bincount(suoi, minlength=len(pezzi))
    leggeri = leggeri[ordine]
    tinte = tinte[ordine] if tinte is not None else None
    vuoti = [i for i in range(len(pezzi)) if not conta[i]]  # un pezzo sparito del tutto (minuscolo): i suoi triangoli veri
    if vuoti:
        def riempi(quelli, interi):
            parti = np.split(quelli, np.cumsum(conta)[:-1])
            for i in vuoti:
                parti[i] = interi[pezzi[i][1]][:2000]
            return parti

        parti = riempi(leggeri, t)
        tinte = np.concatenate(riempi(tinte, vere)) if tinte is not None else None
        leggeri, conta = np.concatenate(parti), np.array([len(x) for x in parti])
    passo = np.maximum(alto - basso, 1e-9) / 65535
    q = np.clip(np.rint((leggeri.reshape(-1, 3) - basso) / passo), 0, 65535).astype("<u2")

    def lati(quali):
        v = t[quali].reshape(-1, 3)
        return [round(float(x), 5) for x in v.max(0) - v.min(0)]

    testa = json.dumps({"facce": int(len(t)), "tinte": tinte is not None, "min": [float(x) for x in basso], "max": [float(x) for x in alto],
                        "pezzi": [{"nome": nome, "n": int(c), "lati": lati(quali)}
                                  for (nome, quali), c in zip(pezzi, conta)]}, ensure_ascii=False).encode("utf-8")
    testa += b" " * (-len(testa) % 4)
    return b"MLEG" + struct.pack("<I", len(testa)) + testa + q.tobytes() + (tinte.astype(np.uint8).tobytes() if tinte is not None else b"")


def leggero(percorso: Path, facce: int) -> Path | None:
    """Il file leggero (fatto adesso o già pronto); None se il modello è già piccolo o va letto intero."""
    s = percorso.stat()
    try:  # i colori arrivano qualche secondo dopo il modello: con loro la versione leggera va rifatta
        colori = percorso.with_name(percorso.stem + ".colori.png").stat().st_mtime_ns if percorso.suffix.lower() == ".stl" else 0
    except OSError:
        colori = 0
    nome = hashlib.sha1(f"{VERSIONE}|{percorso}|{s.st_size}|{s.st_mtime_ns}|{colori}|{facce}".encode()).hexdigest()[:24]
    cartella = config.DATI / "modelli_leggeri"
    fatto, no = cartella / f"{nome}.mlg", cartella / f"{nome}.no"
    if fatto.is_file():
        return fatto
    if no.is_file():
        return None
    with _lavoro:
        if fatto.is_file():
            return fatto
        cartella.mkdir(parents=True, exist_ok=True)
        try:
            dati = crea(percorso, facce)
        except NonSiPuo as e:
            log.info("Ologramma: «%s» si legge intero (%s)", percorso.name, e)
            no.touch()
            return None
        temporaneo = fatto.with_suffix(".tmp")
        temporaneo.write_bytes(dati)
        temporaneo.replace(fatto)
        log.info("Ologramma: versione leggera di «%s» pronta (%.1f → %.1f MB)", percorso.name, s.st_size / 1e6, len(dati) / 1e6)
        _pulisci(cartella)
        return fatto


def _pulisci(cartella: Path, tieni: int = 60):
    """Restano le ultime usate: le altre si rifanno se servono."""
    file = sorted(cartella.glob("*.*"), key=lambda f: f.stat().st_mtime, reverse=True)
    for f in file[tieni:]:
        try:
            f.unlink()
        except OSError:
            pass
