"""Modelli 3D già fatti di componenti veri, da smontare e studiare: un mazzo di carte nella sua scatola, una lampada, un motore.

Un modello nato da un'immagine è un blocco unico: bello da vedere, ma dentro non c'è niente da separare. Qui l'oggetto si
progetta pezzo per pezzo, in millimetri: ogni componente ha la sua forma, il suo posto, a cosa serve, di che materiale è, come
è fissato e come si toglie. Il progetto si controlla (pezzi staccati nel vuoto, pezzi uno dentro l'altro) e, se serve, si
corregge una volta; poi diventa un file che l'ologramma apre con tutti i nomi e le informazioni già dentro.
"""
import asyncio
import json
import logging
import math
import re

import numpy as np

from . import capacita_attrezzi as attrezzi
from . import llm

log = logging.getLogger("morgana.modello_a_pezzi")
CERVELLI = "gemini2,gemini,gemini3"
MASSIMO_PEZZI = 44
LATI = {"sopra": (1, 1), "sotto": (1, -1), "destra": (0, 1), "sinistra": (0, -1), "davanti": (2, 1), "dietro": (2, -1)}

PROGETTO = """Sei un progettista: ricostruisci in 3D questo oggetto pezzo per pezzo, così che una persona possa smontarlo e capire com'è fatto.
Oggetto: {oggetto}{dettagli}

MISURE in millimetri, vere (quelle dell'oggetto reale). Assi: x = larghezza (destra +), y = altezza (in su +), z = profondità (davanti +).
L'oggetto poggia su y = 0 ed è centrato in x e z. Ogni pezzo sta GIÀ al suo posto, montato.

REGOLE
- Da 4 a 20 componenti veri, quelli che una persona troverebbe smontandolo davvero, anche quelli DENTRO (batteria, molla, scheda, viti).
- Ogni pezzo TOCCA almeno un altro pezzo e NON occupa lo stesso spazio di un altro: quello che contiene qualcosa è vuoto dentro
  (scatola_vuota, tubo). Solo viti e perni possono entrare nel pezzo che tengono.
- Lascia una via per smontarli: un contenitore chiuso ha un coperchio che è un altro pezzo.
- Le forme devono somigliare: unisci più forme nello stesso pezzo (manopola, bordo, piedini), arrotonda gli spigoli, usa sagome.
- I pezzi uguali si scrivono UNA volta, con "copie".
- Nomi italiani, semplici e precisi, al singolare, al massimo 4 parole ("Vite del coperchio"). Testi brevi, in italiano semplice, solo cose vere.
- Per ogni pezzo "esce" (da che parte si sfila: sopra, sotto, destra, sinistra, davanti, dietro) e "dopo" (i nomi dei pezzi da togliere
  prima di lui, anche se non lo coprono: il cavo, la manopola che lo stringe).

FORME (dentro "forme", una o più per pezzo; angoli in gradi)
{{"forma":"scatola","centro":[x,y,z],"misure":[lx,ly,lz],"arrotonda":2,"ruota":[0,0,0]}}
{{"forma":"scatola_vuota","centro":[x,y,z],"misure":[lx,ly,lz],"spessore":1.5,"aperta":"sopra"}}   aperta: sopra, sotto, destra, sinistra, davanti, dietro o ""
{{"forma":"cilindro","da":[x,y,z],"a":[x,y,z],"raggio":5,"raggio2":3}}   raggio2 solo se finisce più stretto (0 = punta)
{{"forma":"tubo","da":[x,y,z],"a":[x,y,z],"raggio":5,"foro":4}}   un cilindro vuoto dentro (anche un anello o una rondella)
{{"forma":"tornito","da":[x,y,z],"a":[x,y,z],"profilo":[[r,h],[r,h]]}}   un solido tondo dal profilo: r = raggio, h = distanza da "da"
{{"forma":"sfera","centro":[x,y,z],"raggio":5,"misure":[lx,ly,lz]}}   misure solo se è schiacciata
{{"forma":"toro","centro":[x,y,z],"asse":"y","raggio":10,"sezione":2}}
{{"forma":"sagoma","centro":[x,y,z],"piano":"xy","punti":[[0,0],[10,0],[5,8]],"spessore":3}}   un contorno qualsiasi con uno spessore; i punti sono rispetto al centro; piano xy (vista da davanti), xz (da sopra), zy (di lato)
{{"forma":"ingranaggio","da":[x,y,z],"a":[x,y,z],"raggio":12,"denti":16,"foro":2}}
{{"forma":"filo","punti":[[x,y,z],[x,y,z],[x,y,z]],"raggio":1}}   cavi, molle, manici curvi

COPIE (facoltativo): {{"quante":4,"passo":[dx,dy,dz]}} in fila, {{"quante":4,"attorno":[x,y,z],"asse":"y"}} in cerchio, oppure {{"posti":[[dx,dy,dz],[dx,dy,dz]]}} spostamenti dal primo.

Rispondi SOLO con questo JSON:
{{"nome":"nome breve","funzione":"che cos'è, in una frase","funzionamento":"come funziona nell'insieme","attrezzi":"quelli per smontarlo","consiglio":"uno, per smontarlo bene","attenzione":"solo se c'è un rischio vero, se no vuoto",
 "pezzi":[{{"nome":"","funzione":"a cosa serve","materiale":"1-4 parole","densita":1.2,"colore":"#rrggbb","fissaggio":"con che cosa sta attaccato","smontaggio":"come si toglie","funzionamento":"come lavora","attenzione":"","curiosita":"","esce":"sopra","dopo":[],"forme":[],"copie":null}}]}}"""
CORREGGI = """Ho costruito il progetto e ho trovato questi problemi:
{problemi}
Correggili (sposta, allunga, svuota) senza cambiare il resto, e ridammi TUTTO il JSON."""


# --- Le forme: di ognuna i triangoli (la pelle chiusa, girata in fuori) e la domanda «questo punto è dentro?» ------------------------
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


def _orecchie(p):
    """I triangoli di un poligono qualsiasi (senza buchi), girati in senso antiorario."""
    idx, tri = list(range(len(p))), []
    if _area(p) < 0:
        idx.reverse()
    giri = 0
    while len(idx) > 3 and giri < 4 * len(p):
        giri += 1
        for k in range(len(idx)):
            a, b, c = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            A, B, C = p[a], p[b], p[c]
            if (B[0] - A[0]) * (C[1] - A[1]) - (B[1] - A[1]) * (C[0] - A[0]) <= 1e-12:
                continue
            altri = p[[i for i in idx if i not in (a, b, c)]]
            q = lambda U, V: (V[0] - U[0]) * (altri[:, 1] - U[1]) - (V[1] - U[1]) * (altri[:, 0] - U[0])  # noqa: E731
            if len(altri) and np.any((q(A, B) >= 0) & (q(B, C) >= 0) & (q(C, A) >= 0)):
                continue
            tri.append((a, b, c))
            idx.pop(k)
            break
        else:
            break
    if len(idx) == 3:
        tri.append(tuple(idx))
    return tri


def _prisma(punti, spessore):  # il contorno in (u, v), lo spessore lungo w, centrato
    p = np.asarray(punti, float)
    if _area(p) < 0:
        p = p[::-1]
    n, tri = len(p), _orecchie(p)
    v = np.vstack([np.c_[p, np.full(n, -spessore / 2)], np.c_[p, np.full(n, spessore / 2)]])
    f = [(c, b, a) for a, b, c in tri] + [(a + n, b + n, c + n) for a, b, c in tri]
    for i in range(n):
        j = (i + 1) % n
        f += [(i, j, j + n), (i, j + n, i + n)]
    return v, np.array(f, int), lambda q: _dentro_poligono(q[:, 0], q[:, 1], p) & (np.abs(q[:, 2]) <= spessore / 2)


def _tornito(da, a, profilo, giri):  # profilo: un contorno chiuso di (raggio, altezza lungo l'asse)
    da, a = _v(da), _v(a)
    asse = a - da
    lungo = float(np.linalg.norm(asse))
    if lungo < 1e-6:
        raise ValueError("un pezzo tondo senza lunghezza")
    asse /= lungo
    u = np.cross(asse, [0, 1, 0] if abs(asse[1]) < 0.9 else [1, 0, 0])
    u /= np.linalg.norm(u)
    w = np.cross(asse, u)
    p = np.asarray(profilo, float)
    if _area(p) < 0:
        p = p[::-1]
    ang = np.linspace(0, 2 * np.pi, giri, endpoint=False)
    giro = np.cos(ang)[:, None] * u + np.sin(ang)[:, None] * w
    v = np.concatenate([da + asse * h + giro * max(r, 0) for r, h in p])
    f = []
    for i in range(len(p)):
        j = (i + 1) % len(p)
        for k in range(giri):
            m = (k + 1) % giri
            if p[i][0] > 1e-9:
                f.append((i * giri + k, i * giri + m, j * giri + (m if p[j][0] > 1e-9 else k)))
            if p[j][0] > 1e-9:
                f.append((i * giri + k, j * giri + m, j * giri + k))

    def dentro(q):
        d = q - da
        h = d @ asse
        return _dentro_poligono(np.linalg.norm(d - h[:, None] * asse, axis=1), h, p)
    return v, np.array(f, int), dentro


def _filo(punti, raggio, giri):
    p = np.array([_v(x) for x in punti])
    p = p[np.r_[True, np.linalg.norm(np.diff(p, axis=0), axis=1) > 1e-6]]
    if len(p) < 2:
        raise ValueError("un filo vuole almeno due punti")
    if 2 < len(p) < 40:  # le curve morbide, passando per gli stessi punti
        e, passi = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]]), 6
        t = np.linspace(0, 1, passi, endpoint=False)[:, None]
        p = np.vstack([0.5 * (2 * e[i] + (e[i + 1] - e[i - 1]) * t + (2 * e[i - 1] - 5 * e[i] + 4 * e[i + 1] - e[i + 2]) * t ** 2
                              + (3 * e[i] - e[i - 1] - 3 * e[i + 1] + e[i + 2]) * t ** 3) for i in range(1, len(e) - 2)] + [p[-1:]])
    tang = np.gradient(p, axis=0)
    tang /= np.maximum(np.linalg.norm(tang, axis=1, keepdims=True), 1e-9)
    u = np.cross(tang[0], [0, 1, 0] if abs(tang[0][1]) < 0.9 else [1, 0, 0])
    ang, anelli = np.linspace(0, 2 * np.pi, giri, endpoint=False), []
    for c, t in zip(p, tang):
        u = u - t * (u @ t)
        u /= max(np.linalg.norm(u), 1e-9)
        anelli.append(c + raggio * (np.cos(ang)[:, None] * u + np.sin(ang)[:, None] * np.cross(t, u)))
    n, v, f = len(p), np.vstack([*anelli, p[:1], p[-1:]]), []
    for i in range(n - 1):
        for k in range(giri):
            m = (k + 1) % giri
            f += [(i * giri + k, i * giri + m, (i + 1) * giri + m), (i * giri + k, (i + 1) * giri + m, (i + 1) * giri + k)]
    for k in range(giri):
        m = (k + 1) % giri
        f += [(n * giri, m, k), (n * giri + 1, (n - 1) * giri + k, (n - 1) * giri + m)]

    def dentro(q):
        si = np.zeros(len(q), bool)
        for a, b in zip(p[:-1], p[1:]):
            t = np.clip((q - a) @ (b - a) / max((b - a) @ (b - a), 1e-12), 0, 1)
            si |= np.linalg.norm(q - a - t[:, None] * (b - a), axis=1) <= raggio
        return si
    return v, np.array(f, int), dentro


def _gira(gradi):
    x, y, z = np.radians(_v(gradi))
    cx, sx, cy, sy, cz, sz = np.cos(x), np.sin(x), np.cos(y), np.sin(y), np.cos(z), np.sin(z)
    return (np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]) @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
            @ np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]]))


def _posa(pezzo, centro, gradi=None):  # girato attorno al suo centro e messo al suo posto
    v, f, dentro = pezzo
    R = _gira(gradi) if gradi else np.eye(3)
    return v @ R.T + centro, f, lambda q: dentro((q - centro) @ R)


def _tondo(largo, alto, r, giri):  # un rettangolo con gli angoli arrotondati
    r = min(max(r, 0), largo / 2 * 0.999, alto / 2 * 0.999)
    if r < 1e-6:
        return [(-largo / 2, -alto / 2), (largo / 2, -alto / 2), (largo / 2, alto / 2), (-largo / 2, alto / 2)]
    n, fuori = max(2, giri // 6), []
    for k, (sx, sy) in enumerate([(1, -1), (1, 1), (-1, 1), (-1, -1)]):
        for t in np.linspace(-90 + 90 * k, 90 * k, n + 1):
            fuori.append((sx * (largo / 2 - r) + r * math.cos(math.radians(t)), sy * (alto / 2 - r) + r * math.sin(math.radians(t))))
    return fuori


def forma(p: dict) -> list[tuple]:
    """I solidi di una forma del progetto: [(vertici, facce, dentro)]. Se i numeri non vanno, ValueError."""
    tipo, giri = str(p.get("forma") or "").lower().strip(), attrezzi._giri(28)
    grande = lambda k, base=None: max(float(p.get(k) if p.get(k) is not None else base), 0.05)  # noqa: E731
    if tipo == "scatola":
        m, c = np.maximum(np.abs(_v(p["misure"])), 0.05), _v(p.get("centro") or [0, 0, 0])
        w = int(np.argmin(m))  # gli spigoli si arrotondano attorno al lato più sottile (una carta, un telefono)
        assi = [(1, 2, 0), (2, 0, 1), (0, 1, 2)][w]
        v, f, dentro = _prisma(_tondo(m[assi[0]], m[assi[1]], float(p.get("arrotonda") or 0), giri), m[w])
        fuori = np.empty_like(v)
        fuori[:, list(assi)] = v
        return [_posa((fuori, f, lambda q: dentro(q[:, list(assi)])), c, p.get("ruota"))]
    if tipo == "scatola_vuota":
        m, c, R = np.maximum(np.abs(_v(p["misure"])), 0.3), _v(p.get("centro") or [0, 0, 0]), p.get("ruota")
        s, pareti, basso, alto = min(grande("spessore", 1.5), min(m) / 2.2), [], -m / 2, m / 2
        for lato in ("sotto", "sopra", "davanti", "dietro", "destra", "sinistra"):
            a, verso = LATI[lato]
            if lato == str(p.get("aperta") or "").lower():
                continue
            q0, q1 = basso.copy(), alto.copy()  # le pareti si toccano senza sovrapporsi: ognuna riempie quello che resta
            if verso > 0:
                q0[a] = m[a] / 2 - s
                alto[a] -= s
            else:
                q1[a] = -m[a] / 2 + s
                basso[a] += s
            pareti += forma({"forma": "scatola", "centro": ((q0 + q1) / 2).tolist(), "misure": (q1 - q0).tolist()})
        return [_posa(x, c, R) for x in pareti]
    if tipo in ("cilindro", "cono", "tubo"):
        da, a, r = _v(p["da"]), _v(p["a"]), grande("raggio")
        h = float(np.linalg.norm(a - da))
        r2 = max(float(p["raggio2"]), 0.0) if p.get("raggio2") is not None else (0.0 if tipo == "cono" else r)
        foro = min(max(float(p.get("foro") or 0), 0), min(r, r2 or r) * 0.98)
        return [_tornito(da, a, [(foro, 0), (r, 0), (max(r2, foro), h), (foro, h)], giri)]
    if tipo == "tornito":
        profilo = [tuple(_v(x, 2)) for x in p["profilo"]]
        if len(profilo) < 2:
            raise ValueError("un tornito vuole un profilo")
        if abs(profilo[0][0] - profilo[-1][0]) + abs(profilo[0][1] - profilo[-1][1]) < 1e-9:
            profilo.pop()
        elif max(profilo[0][0], profilo[-1][0]) > 0:  # un profilo aperto si chiude sull'asse
            profilo = [(0, profilo[0][1])] + profilo + [(0, profilo[-1][1])]
        profilo = [x for i, x in enumerate(profilo) if i == 0 or x != profilo[i - 1]]
        return [_tornito(p["da"], p["a"], profilo, giri)]
    if tipo == "sfera":
        c = _v(p.get("centro") or [0, 0, 0])
        m = np.maximum(np.abs(_v(p["misure"])), 0.05) / 2 if p.get("misure") else np.full(3, grande("raggio"))
        v, f = attrezzi._sfera([0, 0, 0], 1, giri)
        return [_posa((v * m, f, lambda q: np.sum((q / m) ** 2, axis=1) <= 1), c, p.get("ruota"))]
    if tipo == "toro":
        c, R, r = _v(p.get("centro") or [0, 0, 0]), grande("raggio"), grande("sezione")
        k = {"x": 0, "y": 1, "z": 2}.get(str(p.get("asse") or "y").lower()[:1], 1)
        asse = np.eye(3)[k]
        t = np.linspace(0, 2 * np.pi, max(8, giri // 2), endpoint=False)
        r = min(r, R * 0.98)
        return [_tornito(c - asse * r, c + asse * r, [(R + r * math.cos(x), r + r * math.sin(x)) for x in t], giri)]
    if tipo == "sagoma":
        punti = np.array([_v(x, 2) for x in p["punti"]])
        punti = punti[np.linalg.norm(punti - np.roll(punti, 1, 0), axis=1) > 1e-6]
        if len(punti) < 3 or abs(_area(punti)) < 1e-6:
            raise ValueError("una sagoma vuole almeno tre punti")
        assi = {"xy": (0, 1, 2), "xz": (0, 2, 1), "zy": (2, 1, 0), "yz": (1, 2, 0)}.get(str(p.get("piano") or "xy").lower(), (0, 1, 2))
        v, f, dentro = _prisma(punti, grande("spessore", 1))
        fuori = np.empty_like(v)
        fuori[:, list(assi)] = v
        return [_posa((fuori, f, lambda q: dentro(q[:, list(assi)])), _v(p.get("centro") or [0, 0, 0]), p.get("ruota"))]
    if tipo == "ingranaggio":
        da, a, r = _v(p["da"]), _v(p["a"]), grande("raggio")
        denti, h = int(max(6, min(60, float(p.get("denti") or 16)))), float(np.linalg.norm(a - da))
        fondo, foro = r * (1 - min(0.22, 4.5 / denti)), min(max(float(p.get("foro") or 0), 0), r * 0.7)
        solidi = [_tornito(da, a, [(foro, 0), (fondo, 0), (fondo, h), (foro, h)], max(giri, denti))]
        asse = (a - da) / max(h, 1e-9)
        u = np.cross(asse, [0, 1, 0] if abs(asse[1]) < 0.9 else [1, 0, 0])
        u /= np.linalg.norm(u)
        base = np.column_stack([u, np.cross(asse, u), asse])
        for k in range(denti):
            t, w = 2 * np.pi * k / denti, np.pi / denti
            punti = [(q * math.cos(t + d), q * math.sin(t + d)) for q, d in ((fondo * 0.97, -w * 0.62), (r, -w * 0.3), (r, w * 0.3), (fondo * 0.97, w * 0.62))]
            v, f, dentro = _prisma(punti, h)
            solidi.append((v @ base.T + (da + a) / 2, f, lambda q, dentro=dentro: dentro((q - (da + a) / 2) @ base)))
        return solidi
    if tipo == "filo":
        return [_filo(p["punti"], grande("raggio", 1), max(8, giri // 3))]
    raise ValueError(f"forma non conosciuta: {tipo or '?'}")


def _in_fuori(v, f):  # le facce girate verso l'esterno (il volume col segno giusto)
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    return f if float(np.sum(np.einsum("ij,ij->i", a, np.cross(b, c)))) >= 0 else f[:, ::-1]


# --- Dal progetto ai pezzi -------------------------------------------------------------------------------------------------------------
def _spostamenti(copie) -> list:
    """Dove stanno le copie: [(giro, attorno a, spostamento)], la prima è l'originale."""
    if not isinstance(copie, dict):
        return [None]
    if isinstance(copie.get("posti"), list) and copie["posti"]:
        posti = [_v(x) for x in copie["posti"][:60]]
        return [None] + [(None, None, x) for x in posti if np.linalg.norm(x) > 1e-6]
    quante = int(max(1, min(60, float(copie.get("quante") or 1))))
    if copie.get("attorno") is not None:
        k = {"x": 0, "y": 1, "z": 2}.get(str(copie.get("asse") or "y").lower()[:1], 1)
        return [None] + [(_gira([360 * i / quante if j == k else 0 for j in range(3)]), _v(copie["attorno"]), np.zeros(3)) for i in range(1, quante)]
    passo = _v(copie.get("passo") or [0, 0, 0])
    return [None] + [(None, None, passo * i) for i in range(1, quante)] if np.linalg.norm(passo) > 1e-6 else [None]


def costruisci(progetto: dict) -> tuple[list[dict], list[str]]:
    """(i pezzi pronti: nome, scheda, solidi; quello che non va detto al progettista)."""
    pezzi, problemi, nomi = [], [], {}
    for p in progetto.get("pezzi") if isinstance(progetto.get("pezzi"), list) else []:
        if not isinstance(p, dict):
            continue
        nome = str(p.get("nome") or "Pezzo").strip()[:34]
        solidi = []
        for x in p.get("forme") if isinstance(p.get("forme"), list) else []:
            try:
                solidi += forma(x)
            except (ValueError, TypeError, KeyError, IndexError, AttributeError) as e:
                problemi.append(f"«{nome}»: una forma non è scritta bene ({x.get('forma') if isinstance(x, dict) else x}: {e})")
        if not solidi:
            problemi.append(f"«{nome}» non ha nessuna forma valida")
            continue
        solidi = [(v, _in_fuori(v, f), d) for v, f, d in solidi]
        try:
            dove = _spostamenti(p.get("copie"))
        except (ValueError, TypeError):
            dove = [None]
        tutte = []
        for s in dove:
            if s is None:
                tutte.append(solidi)
                continue
            R, attorno, via = s
            tutte.append([((v - attorno) @ R.T + attorno if R is not None else v + via, f,
                           (lambda q, d=d, R=R, a=attorno: d((q - a) @ R + a)) if R is not None else (lambda q, d=d, via=via: d(q - via)))
                          for v, f, d in solidi])
        if len(tutte) > 12:  # cinquantadue carte: quattro mazzetti, non cinquantadue pezzi da spostare
            a_gruppo = math.ceil(len(tutte) / 4)
            gruppi = [(f"{nome} {i + 1}-{min(i + a_gruppo, len(tutte))}", [x for t in tutte[i:i + a_gruppo] for x in t], min(a_gruppo, len(tutte) - i))
                      for i in range(0, len(tutte), a_gruppo)]
        else:
            gruppi = []
            for t in tutte:
                nomi[nome] = nomi.get(nome, 0) + 1
                gruppi.append((nome if nomi[nome] == 1 else f"{nome} {nomi[nome]}", t, 1))
        pezzi += [{"nome": n, "dati": p, "solidi": t, "quanti": q} for n, t, q in gruppi]
    if len(pezzi) > MASSIMO_PEZZI:
        problemi.append(f"i pezzi sono {len(pezzi)}: al massimo {MASSIMO_PEZZI}, raggruppa i più piccoli")
        pezzi = pezzi[:MASSIMO_PEZZI]
    return pezzi, problemi


def controlla(pezzi: list[dict], celle: int = 56) -> list[str]:
    """Pezzi che stanno nel vuoto, staccati da tutti, e pezzi che occupano lo stesso posto di un altro."""
    if len(pezzi) < 2:
        return ["c'è un pezzo solo: servono i componenti veri"]
    punti = np.vstack([v for p in pezzi for v, _, _ in p["solidi"]])
    minimo, lati = punti.min(0), np.ptp(punti, axis=0)
    h = float(lati.max()) / celle
    n = np.ceil(lati / h).astype(int) + 5
    origine, pieni = minimo - 2 * h, []
    for p in pezzi:
        g = np.zeros(n, bool)
        for v, _, dentro in p["solidi"]:
            a = np.maximum(np.floor((v.min(0) - origine) / h).astype(int) - 1, 0)
            b = np.minimum(np.ceil((v.max(0) - origine) / h).astype(int) + 2, n)
            assi = [origine[k] + (np.arange(a[k], b[k]) + 0.5) * h for k in range(3)]
            q = np.stack(np.meshgrid(*assi, indexing="ij"), -1).reshape(-1, 3)
            g[a[0]:b[0], a[1]:b[1], a[2]:b[2]] |= dentro(q).reshape(b - a)
            for x in v[:: max(1, len(v) // 400)]:  # un foglio più sottile di una casella non sparisce
                g[tuple(np.minimum(((x - origine) / h).astype(int), n - 1))] = True
        pieni.append(g)
    problemi, vicini = [], {i: set() for i in range(len(pezzi))}
    grossi = []
    for g in pieni:
        d = g.copy()
        for asse in range(3):
            d = d | np.roll(d, 1, asse) | np.roll(d, -1, asse)
        grossi.append(d)
    for i in range(len(pezzi)):
        for j in range(i):
            if (grossi[i] & pieni[j]).any():
                vicini[i].add(j)
                vicini[j].add(i)
            insieme, piccolo = int((pieni[i] & pieni[j]).sum()), min(int(pieni[i].sum()), int(pieni[j].sum()))
            a, b = (pezzi[i], pezzi[j]) if pieni[i].sum() <= pieni[j].sum() else (pezzi[j], pezzi[i])
            if piccolo >= 12 and insieme > piccolo * 0.45 and not re.search(r"\b(vit[ei]|bullon|pern[oi]|chiod|spin[ae]|rivett|filo|cav[oi])", a["nome"], re.I):
                problemi.append(f"«{a['nome']}» sta dentro il materiale di «{b['nome']}» ({100 * insieme // piccolo}%): svuota «{b['nome']}» o sposta «{a['nome']}»")
    gruppo, visti = [], set()
    for i in range(len(pezzi)):
        if i in visti:
            continue
        coda, insieme = [i], []
        visti.add(i)
        while coda:
            k = coda.pop()
            insieme.append(k)
            for j in vicini[k] - visti:
                visti.add(j)
                coda.append(j)
        gruppo.append(insieme)
    gruppo.sort(key=len, reverse=True)
    for g in gruppo[1:]:
        problemi.append(f"{', '.join('«' + pezzi[k]['nome'] + '»' for k in g[:4])}: nel vuoto, non tocca il resto")
    return problemi[:12]


def _leggi(testo: str) -> dict | None:
    trovato = re.search(r"\{.*\}", testo or "", re.S)
    if not trovato:
        log.info("Progetto senza JSON (%d caratteri)", len(testo or ""))
        return None
    grezzo, perche = trovato.group(0), ""
    # i soliti inciampi: una virgola di troppo, un commento, un conto lasciato da fare (360/7)
    pulito = re.sub(r"(?<=[\[,:\s])(-?\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)(?=\s*[,\]}])",
                    lambda m: f"{float(m[1]) / float(m[2]):.4f}" if float(m[2]) else m[1], re.sub(r"(?m)(^|[,\[{])\s*//.*$", r"\1", grezzo))
    for prova in (grezzo, re.sub(r",\s*([}\]])", r"\1", pulito)):
        try:
            d = json.loads(prova)
            return d if isinstance(d, dict) and isinstance(d.get("pezzi"), list) else None
        except ValueError as e:
            perche = f"{e}: …{prova[max(getattr(e, 'pos', 0) - 40, 0):getattr(e, 'pos', 0) + 40]!r}"
    log.info("Progetto non leggibile: %s", perche)
    return None


async def progetta(oggetto: str, dettagli: str = "") -> tuple[dict, list[dict]]:
    """Il progetto e i suoi pezzi costruiti. RuntimeError con parole semplici se non viene."""
    messaggi = [{"role": "user", "content": PROGETTO.format(oggetto=oggetto.strip()[:300], dettagli=f"\nRichiesta: {dettagli.strip()[:600]}" if dettagli else "")}]
    migliore, corretto = None, False
    for _ in range(3):
        msg, chi = await llm.chat(messaggi, max_token=14000, temperatura=0.3, preferisci=CERVELLI, attesa=150, ragiona=True, locale=False)
        progetto = _leggi(msg.content or "")
        if progetto is None:
            messaggi = messaggi[:1] + [{"role": "user", "content": "La risposta di prima non era un JSON completo: riscrivilo più corto (meno pezzi, testi più brevi), solo il JSON."}]
            log.info("Modello a pezzi «%s» (%s): risposta non leggibile", oggetto[:50], chi)
            continue
        pezzi, problemi = await asyncio.to_thread(costruisci, progetto)
        problemi += await asyncio.to_thread(controlla, pezzi)
        log.info("Modello a pezzi «%s» (%s): %d pezzi, %d cose da sistemare%s", oggetto[:50], chi, len(pezzi), len(problemi), ": " + "; ".join(problemi)[:300] if problemi else "")
        if len(pezzi) > 1 and (migliore is None or len(problemi) < migliore[0]):
            migliore = (len(problemi), progetto, pezzi)
        if not problemi or corretto and migliore:
            break
        corretto = True
        messaggi = messaggi[:1] + [{"role": "assistant", "content": json.dumps(progetto, ensure_ascii=False)},
                                   {"role": "user", "content": CORREGGI.format(problemi="\n".join("- " + x for x in problemi))}]
    if migliore is None:
        raise RuntimeError("non sono riuscita a progettare i componenti di questo oggetto")
    return migliore[1], migliore[2]


async def crea(oggetto: str, dettagli: str = "") -> dict:
    """{"glb": il file, "nome", "funzione", "pezzi": [nomi], "misure_mm"}. Il file porta dentro le schede di tutti i componenti."""
    from . import creativita

    progetto, pezzi = await progetta(oggetto, dettagli)
    pulito = creativita._pulisci_testo
    nome = pulito(progetto.get("nome"), 50) or oggetto.strip()[:50]
    tutto = {"nome": nome, "funzione": pulito(progetto.get("funzione"), 200),
             **{k: creativita._campo(progetto, k, m) for k, m in (("funzionamento", 220), ("attrezzi", 110), ("consiglio", 170), ("attenzione", 140))}}
    pronti = []
    for p in pezzi:
        d = p["dati"]
        scheda = {k: creativita._campo(d, k, m) for k, m in creativita.CAMPI_SCHEDA.items()}
        try:
            densita = float(str(d.get("densita") or 0).replace(",", "."))
        except ValueError:
            densita = 0.0
        scheda["densita"] = round(densita, 2) if 0.02 <= densita <= 22.6 and scheda["materiale"] else 0
        # come esce davvero, per chi lo smonta nell'ologramma: da che parte, e dopo quali altri pezzi
        copie = d.get("copie") if isinstance(d.get("copie"), dict) else {}
        esce = str(d.get("esce") or "").lower().strip()
        in_cerchio = copie.get("attorno") is not None and LATI.get(esce, (3,))[0] != "xyz".find(str(copie.get("asse") or "y").lower()[:1])
        if esce in LATI and not in_cerchio:
            scheda["esce"] = esce
        nomi_tutti = {re.sub(r"\s+\d+(-\d+)?$", "", x["nome"]).lower() for x in pezzi}
        dopo = [str(x).strip().lower()[:34] for x in (d.get("dopo") if isinstance(d.get("dopo"), list) else [])[:12]]
        scheda["dopo"] = [x for x in dopo if x in nomi_tutti and x != str(d.get("nome") or "").strip().lower()[:34]]
        if p["quanti"] > 1:
            scheda["curiosita"] = scheda["curiosita"] or f"Qui sono {p['quanti']} insieme."
        pronti.append({"nome": p["nome"], "funzione": pulito(d.get("funzione"), 200), "colore": d.get("colore"), "scheda": scheda,
                       "parti": [{"vertici": v, "facce": f} for v, f, _ in p["solidi"]]})
    dati = await asyncio.to_thread(attrezzi.glb, pronti, tutto)
    destinazione = creativita._nome_file(creativita._slug(nome), "glb")
    await asyncio.to_thread(destinazione.write_bytes, dati)
    punti = np.vstack([v for p in pezzi for v, _, _ in p["solidi"]])
    lati = np.ptp(punti, axis=0)
    log.info("Modello a pezzi pronto: %s, %d pezzi, %.0f x %.0f x %.0f mm", destinazione.name, len(pronti), lati[0], lati[2], lati[1])
    return {"glb": destinazione, "nome": nome, "funzione": tutto["funzione"], "pezzi": [p["nome"] for p in pronti],
            "misure_mm": [round(float(x), 1) for x in (lati[0], lati[2], lati[1])]}
