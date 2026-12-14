"""Case ed edifici in 3D, per aiutare gli architetti.

Dalla descrizione («villetta su due piani con tre camere, due bagni e il tetto a falde») a un progetto di massima:
- il cervello decide SOLO il programma: piani, stanze con i metri quadri, forma, tetto (un JSON piccolo e sicuro);
- qui si calcola la distribuzione: un rettangolo per piano diviso in stanze (mai sovrapposte, mai strette come
  corridoi impossibili), la scala sempre nello stesso punto a tutti i piani, le porte che collegano tutte le stanze
  (il bagno non si apre sulla cucina), le finestre sui muri esterni, il portone sul fronte;
- e si scrivono i file: la pianta quotata (PNG), il modello 3D a colori (GLB, con i piani e il tetto separati per
  guardarci dentro), il disegno CAD (DXF, si apre con AutoCAD, LibreCAD, ArchiCAD...) e il plastico da stampare in
  scala 1:100 (STL, il tetto a parte così si solleva).

Niente librerie in più: geometria, GLB e DXF sono scritti a mano (numpy e Pillow ci sono già).
Le misure sono indicative: è uno schema per ragionare, non un progetto esecutivo (lo dice anche la pianta).
"""
import json
import logging
import math
import re
import struct
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import config, llm, memoria

log = logging.getLogger("morgana.architettura")

# --- Il programma (deciso dal cervello) ------------------------------------------------------------------------------
TIPI = {  # tipo: (metri quadri minimi, lato minimo in metri, colore in pianta)
    "soggiorno": (14, 3.0, "#fde7c8"), "cucina": (7, 2.0, "#fde2e2"), "sala_da_pranzo": (9, 2.6, "#fbe3d3"),
    "camera": (9, 2.5, "#dbeafe"), "bagno": (4, 1.4, "#cffafe"), "studio": (7, 2.2, "#e0e7ff"),
    "ingresso": (4, 1.5, "#f5f5f4"), "corridoio": (3, 1.1, "#f5f5f4"), "disimpegno": (2.5, 1.1, "#f5f5f4"),
    "ripostiglio": (2, 1.1, "#e7e5e4"), "lavanderia": (3, 1.5, "#e0f2fe"), "cabina_armadio": (3, 1.4, "#ede9fe"),
    "garage": (15, 3.0, "#e5e7eb"), "scala": (8, 2.2, "#e7e5e4"), "taverna": (14, 3.0, "#fef3c7"),
    "ufficio": (8, 2.4, "#e0e7ff"), "negozio": (20, 3.5, "#fce7f3"), "sala_riunioni": (14, 3.0, "#dcfce7"),
    "altro": (6, 2.0, "#f3f4f6"),
}
HUB = {"corridoio", "disimpegno", "ingresso", "soggiorno", "scala"}  # le stanze da cui si passa
SENZA_FINESTRE = {"corridoio", "disimpegno", "ripostiglio", "scala", "cabina_armadio", "garage"}
TETTI = ("falde", "padiglione", "piano")
STRISCIA = 2.4   # larghezza della fascia della scala (metri)
PROF_SCALA = 4.4  # lunghezza della scala (metri)
SOLAIO = 0.3

PROMPT = """Sei un architetto. Dalla richiesta (in italiano) scrivi SOLO un JSON con il programma di un edificio:
{{"nome": "nome breve", "piani": [{{"nome": "Piano terra", "stanze": [{{"nome": "Soggiorno", "tipo": "soggiorno", "mq": 28}}]}}],
 "larghezza_m": null, "profondita_m": null, "altezza_piano_m": 2.7, "tetto": "falde", "note": "una frase"}}
Regole:
- tipo è uno di: {tipi}.
- mq realistici (camera matrimoniale 14, singola 10, bagno 5-7, cucina 10-14, soggiorno 25-35, corridoio 5-8).
- Una casa ha sempre ingresso o soggiorno al piano terra; con più piani NON scrivere la scala: la aggiungo io.
- larghezza_m e profondita_m solo se la richiesta dà le misure del lotto o dell'edificio, altrimenti null.
- tetto: "falde" (a capanna), "padiglione" (quattro falde) o "piano" (terrazzo).
- Al massimo 4 piani e 12 stanze per piano. Niente testo fuori dal JSON.
{modifica}Richiesta: {richiesta}"""


def _numero(x, predefinito, minimo, massimo):
    try:
        return max(minimo, min(float(x), massimo))
    except (TypeError, ValueError):
        return predefinito


def normalizza(spec: dict) -> dict:
    """Un programma sempre valido, qualunque cosa abbia scritto il cervello."""
    piani = []
    for i, p in enumerate((spec.get("piani") or [])[:4]):
        stanze = []
        for s in (p.get("stanze") or [])[:12]:
            tipo = re.sub(r"[^a-z_]", "", str(s.get("tipo") or "altro").lower().replace(" ", "_"))
            tipo = tipo if tipo in TIPI else "altro"
            if tipo == "scala":
                continue  # la scala la mette il programma, sempre nello stesso punto
            nome = str(s.get("nome") or tipo.replace("_", " ").capitalize())[:28]
            stanze.append({"nome": nome, "tipo": tipo, "mq": _numero(s.get("mq"), TIPI[tipo][0] * 1.4, TIPI[tipo][0], 150)})
        if stanze:
            piani.append({"nome": str(p.get("nome") or ("Piano terra" if i == 0 else f"Piano {i}"))[:24], "stanze": stanze})
    if not piani:
        piani = [{"nome": "Piano terra", "stanze": [{"nome": "Soggiorno", "tipo": "soggiorno", "mq": 28},
                                                    {"nome": "Cucina", "tipo": "cucina", "mq": 12},
                                                    {"nome": "Camera", "tipo": "camera", "mq": 14},
                                                    {"nome": "Bagno", "tipo": "bagno", "mq": 6}]}]
    tetto = str(spec.get("tetto") or "falde").lower()
    tetto = next((t for t in TETTI if t in tetto), "piano" if "terrazz" in tetto else "falde")
    larghezza = spec.get("larghezza_m")
    profondita = spec.get("profondita_m")
    return {"nome": str(spec.get("nome") or "Casa")[:40], "piani": piani, "tetto": tetto,
            "altezza_piano_m": _numero(spec.get("altezza_piano_m"), 2.7, 2.4, 4.5),
            "larghezza_m": _numero(larghezza, None, 4, 60) if larghezza else None,
            "profondita_m": _numero(profondita, None, 4, 60) if profondita else None,
            "note": str(spec.get("note") or "")[:200]}


def programma_di_riserva(richiesta: str) -> dict:
    """Se nessun cervello risponde: un programma dalle parole della richiesta (camere, bagni, piani)."""
    t = richiesta.lower()
    numeri = {"una": 1, "un": 1, "due": 2, "tre": 3, "quattro": 4, "cinque": 5}

    def quanti(parola, predefinito):
        m = re.search(rf"(\d+|una|un|due|tre|quattro|cinque)\s+{parola}", t)
        return int(m.group(1)) if m and m.group(1).isdigit() else numeri.get(m.group(1), predefinito) if m else predefinito

    camere, bagni, piani = quanti("camer", 2), quanti("bagn", 1), quanti("pian", 1)
    terra = [{"nome": "Soggiorno", "tipo": "soggiorno", "mq": 30}, {"nome": "Cucina", "tipo": "cucina", "mq": 12},
             {"nome": "Ingresso", "tipo": "ingresso", "mq": 5}]
    notte = [{"nome": f"Camera {i + 1}", "tipo": "camera", "mq": 14 if i == 0 else 11} for i in range(camere)]
    notte += [{"nome": f"Bagno {i + 1}" if bagni > 1 else "Bagno", "tipo": "bagno", "mq": 6} for i in range(bagni)]
    if piani > 1:
        return {"nome": "Casa", "piani": [{"nome": "Piano terra", "stanze": terra + notte[-1:]},
                                          {"nome": "Primo piano", "stanze": notte[:-1] + notte[-1:]}]}
    return {"nome": "Casa", "piani": [{"nome": "Piano terra", "stanze": terra + notte}]}


async def programma(richiesta: str, precedente: dict | None = None) -> dict:
    modifica = ""
    if precedente:
        modifica = ("Questo è il progetto di prima: cambialo SOLO come chiede la richiesta e tieni tutto il resto.\n"
                    f"{json.dumps(precedente, ensure_ascii=False)}\n")
    testo = PROMPT.format(tipi=", ".join(TIPI), modifica=modifica, richiesta=richiesta)
    try:
        msg, _ = await llm.chat([{"role": "user", "content": testo}], max_token=1500, temperatura=0.2, attesa=40)
        pulito = re.sub(r"<think>.*?</think>", "", msg.content or "", flags=re.S)
        trovato = re.search(r"\{.*\}", pulito, re.S)
        return normalizza(json.loads(trovato.group(0)))
    except Exception as e:  # noqa: BLE001
        log.warning("Programma dell'edificio dal cervello non riuscito (%s): uso quello di riserva", e)
        return normalizza(precedente or programma_di_riserva(richiesta))


# --- La distribuzione: rettangoli di stanze ---------------------------------------------------------------------------
def _treemap(aree: list[float], x: float, y: float, w: float, h: float) -> list[tuple]:
    """Squarified treemap: rettangoli il più possibile quadrati, nell'ordine delle aree (che sommano w*h)."""
    fuori = []

    def peggiore(riga, lato):
        s = sum(riga)
        return max(max(lato * lato * r / (s * s), (s * s) / (lato * lato * r)) for r in riga)

    def disponi(riga, x, y, w, h):
        s = sum(riga)
        if w >= h:
            cw = s / h
            yy = y
            for a in riga:
                fuori.append((x, yy, x + cw, yy + a / cw))
                yy += a / cw
            return x + cw, y, w - cw, h
        rh = s / w
        xx = x
        for a in riga:
            fuori.append((xx, y, xx + a / rh, y + rh))
            xx += a / rh
        return x, y + rh, w, h - rh

    riga, resto = [], list(aree)
    while resto:
        lato = min(w, h)
        if not riga or peggiore(riga + [resto[0]], lato) <= peggiore(riga, lato):
            riga.append(resto.pop(0))
        else:
            x, y, w, h = disponi(riga, x, y, w, h)
            riga = []
    if riga:
        disponi(riga, x, y, w, h)
    return fuori


def _riempi(stanze: list[dict], rett: tuple) -> list[dict]:
    """Le stanze dentro un rettangolo (x0, y0, x1, y1): aree scalate per riempirlo, le più grandi davanti."""
    x0, y0, x1, y1 = rett
    totale = (x1 - x0) * (y1 - y0)
    # il primo rettangolo va davanti a sinistra: il garage per primo (deve dare sulla strada), poi dal più grande
    ordinate = sorted(stanze, key=lambda s: (s["tipo"] != "garage", -s["mq"]))
    somma = sum(s["mq"] for s in ordinate) or 1
    aree = [s["mq"] * totale / somma for s in ordinate]
    return [{**s, "r": r} for s, r in zip(ordinate, _treemap(aree, x0, y0, x1 - x0, y1 - y0))]


GIORNO = ("soggiorno", "cucina", "sala_da_pranzo", "negozio", "ingresso", "taverna")


def _spina(stanze: list[dict], rett: tuple) -> list[dict] | None:
    """La distribuzione «a corridoio centrale»: un corridoio da un capo all'altro e le stanze in due file, davanti e
    dietro, tutte con la porta sul corridoio (così nessuna camera si attraversa per arrivare a un'altra)."""
    x0, y0, x1, y1 = rett
    L, P, lc = x1 - x0, y1 - y0, 1.2
    altre = [s for s in stanze if s["tipo"] not in ("corridoio", "disimpegno")]
    if len(altre) < 3 or P < 6.0 or L < 5:
        return None
    ordinate = sorted(altre, key=lambda s: (s["tipo"] not in GIORNO, -s["mq"]))  # la zona giorno davanti
    fronte, retro, af, ab = [], [], 0.0, 0.0
    for s in ordinate:
        if af <= ab:
            fronte.append(s)
            af += s["mq"]
        else:
            retro.append(s)
            ab += s["mq"]
    pf = (P - lc) * af / (af + ab)
    if min(pf, P - lc - pf) < 2.4:
        return None

    def fila(gruppo, ya, yb):
        tot, x, fuori = sum(s["mq"] for s in gruppo), x0, []
        for i, s in enumerate(gruppo):
            xb = x1 if i == len(gruppo) - 1 else x + L * s["mq"] / tot
            fuori.append({**s, "r": (x, ya, xb, yb)})
            x = xb
        return fuori

    corridoio = {"nome": "Corridoio", "tipo": "corridoio", "mq": L * lc, "r": (x0, y0 + pf, x1, y0 + pf + lc)}
    return fila(fronte, y0, y0 + pf) + [corridoio] + fila(retro, y0 + pf + lc, y1)


def _passaggi(stanze: list[dict], collegamenti: list[tuple]) -> float:
    """Quanto è scomodo girare per casa: camere che si attraversano, bagni che si aprono sulla cucina."""
    privato = {"camera", "studio", "ufficio"}
    multa = 0.0
    for i, j in collegamenti:
        ti, tj = stanze[i]["tipo"], stanze[j]["tipo"]
        if ti in privato and tj in privato:
            multa += 1.0
        elif "bagno" in (ti, tj) and ({ti, tj} & {"cucina", "soggiorno", "sala_da_pranzo"}):
            multa += 1.0
        elif "bagno" in (ti, tj) and "camera" in (ti, tj):
            multa += 0.3  # bagno in camera: va bene, ma meglio se c'è anche quello comune
    multa += 3.0 * (len(stanze) - 1 - len(collegamenti))  # stanze irraggiungibili
    return multa


def _valuta(stanze: list[dict], W: float, D: float, terra: bool) -> float:
    for s in stanze:
        s["r"] = tuple(round(v, 3) for v in s["r"])
        s["area"] = round((s["r"][2] - s["r"][0]) * (s["r"][3] - s["r"][1]), 1)
    _, _, collegamenti = _aperture(stanze, W, D, terra)
    return _punteggio(stanze) - 0.6 * _passaggi(stanze, collegamenti)


def _punteggio(stanze: list[dict]) -> float:
    """Quanto è vivibile: la stanza peggiore (lato corto rispetto al minimo del suo tipo, e quanto è allungata)."""
    peggio = 9.0
    for s in stanze:
        x0, y0, x1, y1 = s["r"]
        corto, lungo = sorted((x1 - x0, y1 - y0))
        allungata = lungo / max(corto, 0.01)
        # i corridoi sono lunghi per natura: per loro conta solo la larghezza
        lungo_ok = 99 if s["tipo"] in ("corridoio", "disimpegno") else 2.4
        voto = corto / TIPI[s["tipo"]][1] - max(0, allungata - lungo_ok) * 0.25
        peggio = min(peggio, voto)
    return peggio


def distribuisci(spec: dict) -> dict:
    """Il progetto con le misure: impronta W x D, per ogni piano le stanze con il loro rettangolo."""
    piani = spec["piani"]
    con_scala = len(piani) > 1
    extra = STRISCIA * PROF_SCALA if con_scala else 0
    area = max(sum(s["mq"] for s in p["stanze"]) for p in piani) * 1.06 + extra
    if spec.get("larghezza_m") and spec.get("profondita_m"):
        forme = [(spec["larghezza_m"], spec["profondita_m"])]
    elif spec.get("larghezza_m"):
        forme = [(spec["larghezza_m"], area / spec["larghezza_m"])]
    elif spec.get("profondita_m"):
        forme = [(area / spec["profondita_m"], spec["profondita_m"])]
    else:
        forme = [(math.sqrt(area * r), area / math.sqrt(area * r)) for r in (1.35, 1.2, 1.55, 1.0, 1.75, 2.0)]
    def varianti_base(stanze, rett):  # a riquadri o a corridoio centrale: poi si sceglie la più vivibile
        fuori = [_riempi(stanze, rett)]
        spina = _spina(stanze, rett)
        return fuori + ([spina] if spina else [])

    def varianti(stanze, rett):
        """Con il garage: una colonna a destra, il garage sul fronte (dà sulla strada) e dietro una stanza di
        servizio; il resto della casa nel rettangolo accanto, con soggiorno e ingresso davanti."""
        garage = next((s for s in stanze if s["tipo"] == "garage"), None)
        x0, y0, x1, y1 = rett
        if not garage or x1 - x0 < 7.5:
            return varianti_base(stanze, rett)
        resto = [s for s in stanze if s is not garage]
        prof = y1 - y0
        gw = max(3.0, math.sqrt(garage["mq"] / 2))
        gd = garage["mq"] / gw
        if gd > prof - 2.0:
            gd, gw = prof, max(3.0, garage["mq"] / prof)
        pezzi = [{**garage, "r": (x1 - gw, y0, x1, y0 + gd)}]
        if gd < prof:
            dietro_area, dietro, somma = gw * (prof - gd), [], 0.0
            for s in sorted(resto, key=lambda s: s["mq"]):  # (un bagno o una camera dal garage, no)
                if s["tipo"] in ("lavanderia", "ripostiglio", "studio", "taverna", "altro") \
                        and somma + s["mq"] <= dietro_area * 1.25 and len(dietro) < len(resto) - 1:
                    dietro.append(s)
                    somma += s["mq"]
            if somma < dietro_area * 0.6:
                avanzo = dietro_area - somma
                dietro.append({"nome": "Lavanderia" if avanzo > 6 else "Ripostiglio",
                               "tipo": "lavanderia" if avanzo > 6 else "ripostiglio", "mq": avanzo})
            presi = {id(s) for s in dietro}
            resto = [s for s in resto if id(s) not in presi]
            pezzi += _riempi(dietro, (x1 - gw, y0 + gd, x1, y1))
        return [pezzi + v for v in varianti_base(resto, (x0, y0, x1 - gw, y1))]

    migliore = None
    for W, D in forme:
        W, D = max(W, STRISCIA + 3 if con_scala else 3.5), max(D, 4.5)
        risultato, voti = [], []

        def scegli(possibili, terra):
            valutati = [(_valuta([dict(s) for s in v], W, D, terra), v) for v in possibili]
            voto, scelta = max(valutati, key=lambda x: x[0])
            voti.append(voto)
            risultato.append(scelta)

        for k, p in enumerate(piani):
            stanze = [dict(s) for s in p["stanze"]]
            # un piano con meno stanze degli altri: lo spazio in più resta «libero» (invece di gonfiare le camere)
            avanzo = W * D - extra - sum(s["mq"] for s in stanze) * 1.06
            if avanzo > 0.15 * W * D:
                stanze.append({"nome": "Spazio libero", "tipo": "altro", "mq": avanzo})
            if not con_scala:
                scegli(varianti(stanze, (0, 0, W, D)), k == 0)
                continue
            scala = {"nome": "Scala", "tipo": "scala", "mq": STRISCIA * PROF_SCALA,
                     "r": (0, 0, STRISCIA, min(PROF_SCALA, D))}
            if D - PROF_SCALA < 2.0:  # edificio poco profondo: la scala occupa tutta la fascia
                scala["r"] = (0, 0, STRISCIA, D)
                scegli([[scala] + v for v in varianti(stanze, (STRISCIA, 0, W, D))], k == 0)
                continue
            # dietro la scala, nella fascia stretta: le stanze piccole (bagno, ripostiglio, disimpegno...)
            fascia = STRISCIA * (D - PROF_SCALA)
            piccole, grandi, somma = [], [], 0.0
            preferite = ("disimpegno", "corridoio", "ingresso", "ripostiglio", "bagno", "lavanderia", "cabina_armadio")
            for s in sorted(stanze, key=lambda s: (s["tipo"] not in preferite, preferite.index(s["tipo"])
                                                   if s["tipo"] in preferite else 0, s["mq"])):
                # (almeno una stanza resta nel rettangolo grande)
                if s["tipo"] in preferite and somma + s["mq"] <= fascia * 1.2 and len(piccole) < len(stanze) - 1:
                    piccole.append(s)
                    somma += s["mq"]
                else:
                    grandi.append(s)
            if somma < fascia * 0.75:
                piccole.append({"nome": "Disimpegno", "tipo": "disimpegno", "mq": fascia - somma})
            striscia = _riempi(piccole, (0, PROF_SCALA, STRISCIA, D))
            scegli([[scala] + striscia + v for v in varianti(grandi, (STRISCIA, 0, W, D))], k == 0)
        voto = min(voti)
        if migliore is None or voto > migliore[0]:
            migliore = (voto, W, D, risultato)
    _, W, D, risultato = migliore
    progetto = {**spec, "W": round(W, 2), "D": round(D, 2), "livelli": []}
    for k, (p, stanze) in enumerate(zip(piani, risultato)):
        for s in stanze:
            s["r"] = tuple(round(v, 3) for v in s["r"])
            s["area"] = round((s["r"][2] - s["r"][0]) * (s["r"][3] - s["r"][1]), 1)
        porte, finestre, _ = _aperture(stanze, W, D, terra=k == 0)
        mobili = [m for s in stanze for m in arredi(s, porte, finestre, W, D)]
        progetto["livelli"].append({"nome": p["nome"], "stanze": stanze, "porte": porte, "finestre": finestre,
                                    "arredi": mobili})
    return progetto


# --- L'arredamento (si capisce subito che stanza è: il letto, il divano, la cucina, i sanitari, l'auto) ---------------
def arredi(s: dict, porte: list[dict], finestre: list[dict], W: float, D: float) -> list[dict]:
    """I mobili di una stanza: contro i muri senza porte, mai davanti a una porta, mai uno sopra l'altro.
    Ogni mobile: {"nome", "r": (x0, y0, x1, y1), "h": altezza, "mat": materiale}."""
    x0, y0, x1, y1 = s["r"]

    def filo(lato):  # dove finisce il muro (esterno 30 cm, interno 12): i mobili partono da lì
        _, asse, c, _, _, _ = lato
        esterno = c < E or (asse == "x" and c > D - E) or (asse == "y" and c > W - E)
        return (0.15 if esterno else 0.06) + 0.02
    tipo, area = s["tipo"], s.get("area") or (x1 - x0) * (y1 - y0)
    lati = [("sotto", "x", y0, x0, x1, 1), ("sopra", "x", y1, x0, x1, -1),
            ("sinistra", "y", x0, y0, y1, 1), ("destra", "y", x1, y0, y1, -1)]

    def sul_lato(lato, aperture):
        _, asse, c, a, b, _ = lato
        return [o for o in aperture if o["asse"] == asse and abs(o["c"] - c) < E and a - E <= o["p"] <= b + E]

    # davanti a ogni porta resta libero un quadrato (si deve poter entrare e aprire l'anta)
    vietati = []
    for lato in lati:
        _, asse, c, _, _, verso = lato
        for o in sul_lato(lato, porte):
            a, b = o["p"] - o["w"] / 2 - 0.1, o["p"] + o["w"] / 2 + 0.1
            # (il basculante del garage si alza: basta una fascia, l'auto ci sta subito dietro)
            d = c + verso * (0.3 if o["tipo"] == "basculante" else o["w"] + 0.25)
            vietati.append((a, min(c, d), b, max(c, d)) if asse == "x" else (min(c, d), a, max(c, d), b))
    pezzi = []

    def libero(r):
        if r[0] < x0 - E or r[1] < y0 - E or r[2] > x1 + E or r[3] > y1 + E:
            return False
        return not any(r[0] < q[2] - 0.01 and q[0] < r[2] - 0.01 and r[1] < q[3] - 0.01 and q[1] < r[3] - 0.01
                       for q in vietati + [p["r"] for p in pezzi])

    def contro(lato, lungo, prof, alto, mat, nome, centro=None, extra=0.0):
        """Un mobile appoggiato al muro `lato` (extra = quanto staccato); al centro se c'è posto, sennò scivola."""
        _, asse, c, a, b, verso = lato
        lungo = min(lungo, b - a - 0.4)
        if lungo <= 0.2:
            return None
        meta = (a + b) / 2 if centro is None else centro
        passo = (b - a - lungo) / 2 - 0.2
        distacco = filo(lato) + extra
        for spost in ([0.0] if centro is not None else [0.0, passo * 0.5, -passo * 0.5, passo, -passo]):
            m = meta + spost
            p0, p1 = c + verso * distacco, c + verso * (distacco + prof)
            r = (m - lungo / 2, min(p0, p1), m + lungo / 2, max(p0, p1)) if asse == "x" else \
                (min(p0, p1), m - lungo / 2, max(p0, p1), m + lungo / 2)
            if libero(r):
                pezzi.append({"nome": nome, "r": tuple(round(v, 3) for v in r), "h": alto, "mat": mat})
                return r
        return None

    def in_mezzo(lungo, largo, alto, mat, nome):
        """Un tavolo in mezzo alla stanza (lungo il lato lungo), dove c'è posto."""
        lw, lh = (lungo, largo) if x1 - x0 >= y1 - y0 else (largo, lungo)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        for dx, dy in ((0, 0), (0.25, 0), (-0.25, 0), (0, 0.25), (0, -0.25), (0.5, 0.5), (-0.5, -0.5), (0.5, -0.5), (-0.5, 0.5)):
            fx, fy = dx * (x1 - x0 - lw), dy * (y1 - y0 - lh)
            r = (cx + fx - lw / 2, cy + fy - lh / 2, cx + fx + lw / 2, cy + fy + lh / 2)
            if libero(r):
                pezzi.append({"nome": nome, "r": tuple(round(v, 3) for v in r), "h": alto, "mat": mat})
                return r
        return None

    def muri_adatti(minimo, evita_finestre=False, esclusi=()):
        """I muri per un mobile, dal migliore: senza porte, senza finestre se serve, il più lungo."""
        possibili = [lt for lt in lati if lt[4] - lt[3] >= minimo and lt[0] not in esclusi]
        possibili.sort(key=lambda lt: (bool(sul_lato(lt, porte)), evita_finestre and bool(sul_lato(lt, finestre)),
                                       -(lt[4] - lt[3])))
        return possibili

    def muro(minimo, evita_finestre=False, esclusi=()):
        possibili = muri_adatti(minimo, evita_finestre, esclusi)
        return possibili[0] if possibili else None

    def profondita(lato):  # quanto è profonda la stanza guardando dal muro
        return (y1 - y0) if lato[1] == "x" else (x1 - x0)

    def opposto(lato):
        return next(lt for lt in lati if lt[1] == lato[1] and lt[0] != lato[0])

    if tipo == "camera":
        letto_su = None
        for largo in ((1.6, 0.9) if min(x1 - x0, y1 - y0) >= 2.9 and area >= 11 else (0.9,)):
            for lato in muri_adatti(largo + 0.6):  # il letto prova tutti i muri, dal migliore
                if profondita(lato) < 2.7:
                    continue
                n = len(pezzi)
                testiera = contro(lato, largo, 0.07, 1.0, "legno", "Testiera")
                if not testiera:
                    continue
                meta = (testiera[0] + testiera[2]) / 2 if lato[1] == "x" else (testiera[1] + testiera[3]) / 2
                if contro(lato, largo, 1.95, 0.5, "letto", "Letto matrimoniale" if largo > 1 else "Letto", centro=meta,
                          extra=0.07):
                    letto_su = lato
                    for verso in (-1, 1):
                        contro(lato, 0.45, 0.4, 0.5, "legno", "Comodino", centro=meta + verso * (largo / 2 + 0.3))
                    break
                del pezzi[n:]  # la testiera da sola non serve
            if letto_su:
                break
        for armadio in muri_adatti(1.4, evita_finestre=True, esclusi=(letto_su[0],) if letto_su else ()):
            if contro(armadio, 2.4, 0.6, 2.2, "legno_chiaro", "Armadio"):
                break
    elif tipo in ("soggiorno", "taverna"):
        for lato in muri_adatti(2.3):
            if profondita(lato) < 2.8:
                continue
            divano = contro(lato, 2.2, 0.9, 0.8, "tessuto", "Divano")
            if divano:
                contro(lato, 1.0, 0.55, 0.4, "legno", "Tavolino", extra=0.9 + 0.45,
                       centro=(divano[0] + divano[2]) / 2 if lato[1] == "x" else (divano[1] + divano[3]) / 2)
                contro(opposto(lato), 1.6, 0.4, 0.5, "legno", "Mobile TV")
                break
        if area >= 24:
            in_mezzo(1.6, 0.9, 0.75, "legno", "Tavolo da pranzo")
    elif tipo == "cucina":
        # il piano cucina: il più lungo possibile, su un muro libero (se tocca la zona di una porta, si accorcia)
        fatta = False
        for lato in muri_adatti(1.8):
            lungo_muro = lato[4] - lato[3]
            for lungo in (lungo_muro - 0.3, lungo_muro * 0.75, lungo_muro * 0.55, 1.8):
                if lungo >= 1.5 and contro(lato, lungo, 0.62, 0.9, "bianco", "Cucina"):
                    fatta = True
                    break
            if fatta:
                break
        if area >= 9:
            in_mezzo(1.2, 0.8, 0.75, "legno", "Tavolo")
    elif tipo == "sala_da_pranzo":
        in_mezzo(min(2.2, max(x1 - x0, y1 - y0) * 0.5), 0.95, 0.75, "legno", "Tavolo da pranzo")
    elif tipo == "bagno":
        # ogni sanitario prova tutti i muri liberi (anche verso l'angolo), così ci stanno tutti e tre
        for lungo, prof, alto, mat, nome in ((0.85, 0.85, 2.0, "vetro", "Doccia"), (0.55, 0.45, 0.85, "ceramica", "Lavabo"),
                                             (0.4, 0.6, 0.4, "ceramica", "WC")):
            for lato in muri_adatti(lungo + 0.45):
                if contro(lato, lungo, prof, alto, mat, nome):
                    break
    elif tipo in ("studio", "ufficio"):
        lato = muro(1.5)
        if lato:
            contro(lato, 1.4, 0.7, 0.75, "legno_chiaro", "Scrivania")
            libreria = muro(1.2, evita_finestre=True, esclusi=(lato[0],))
            if libreria:
                contro(libreria, 1.8, 0.35, 1.9, "legno", "Libreria")
    elif tipo == "sala_riunioni":
        in_mezzo(max(1.6, max(x1 - x0, y1 - y0) * 0.55), 1.1, 0.75, "legno", "Tavolo riunioni")
    elif tipo == "garage":
        if max(x1 - x0, y1 - y0) >= 4.8 and min(x1 - x0, y1 - y0) >= 2.5:
            in_mezzo(4.3, 1.8, 1.4, "auto", "Auto")
    elif tipo == "lavanderia":
        lato = muro(1.3)
        if lato:
            for i in range(2):
                contro(lato, 0.6, 0.6, 0.85, "bianco", "Lavatrice" if i == 0 else "Asciugatrice",
                       centro=lato[3] + 0.4 + i * 0.7)
    elif tipo == "negozio":
        lato = muro(2.5)
        if lato:
            contro(lato, 2.4, 0.6, 1.0, "legno", "Bancone")
        for lt in lati:
            if lt is not lato and not sul_lato(lt, porte):
                contro(lt, lt[4] - lt[3] - 1.0, 0.4, 1.8, "legno_chiaro", "Scaffale")
    return pezzi


# --- Porte e finestre --------------------------------------------------------------------------------------------------
E = 0.02  # tolleranza (metri)


def _confini(a, b):
    """Il tratto di muro in comune tra due stanze: ("x"|"y", coordinata del muro, da, a) oppure None.
    "x" = muro lungo l'asse x (orizzontale in pianta, y costante); "y" = muro verticale (x costante)."""
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    for c in ((ax1, bx0), (ax0, bx1)):
        if abs(c[0] - c[1]) < E:
            da, fino = max(ay0, by0), min(ay1, by1)
            if fino - da > 0.95:
                return ("y", c[0], da, fino)
    for c in ((ay1, by0), (ay0, by1)):
        if abs(c[0] - c[1]) < E:
            da, fino = max(ax0, bx0), min(ax1, bx1)
            if fino - da > 0.95:
                return ("x", c[0], da, fino)
    return None


def _lati_esterni(r, W, D):
    x0, y0, x1, y1 = r
    lati = []
    if y0 < E:
        lati.append(("x", 0.0, x0, x1, "fronte"))
    if y1 > D - E:
        lati.append(("x", D, x0, x1, "retro"))
    if x0 < E:
        lati.append(("y", 0.0, y0, y1, "sinistra"))
    if x1 > W - E:
        lati.append(("y", W, y0, y1, "destra"))
    return lati


def _aperture(stanze: list[dict], W: float, D: float, terra: bool):
    n = len(stanze)
    # da dove si entra: al piano terra la stanza «di passaggio» sul fronte, ai piani sopra la scala
    def sul_fronte(s):
        return s["r"][1] < E
    ordine = ["ingresso", "soggiorno", "corridoio", "disimpegno", "cucina", "sala_da_pranzo", "negozio", "ufficio"]
    if terra:
        candidati = ([i for i, s in enumerate(stanze) if sul_fronte(s) and s["tipo"] not in ("scala", "garage", "bagno")]
                     or [i for i, s in enumerate(stanze) if sul_fronte(s) and s["tipo"] != "scala"] or list(range(n)))
        radice = min(candidati, key=lambda i: (ordine.index(stanze[i]["tipo"]) if stanze[i]["tipo"] in ordine else 99,
                                               -stanze[i]["area"]))
    else:
        radice = next((i for i, s in enumerate(stanze) if s["tipo"] == "scala"), 0)
    # le porte: un albero che tocca tutte le stanze, preferendo passare dai corridoi e dal soggiorno
    archi = []
    for i in range(n):
        for j in range(i + 1, n):
            c = _confini(stanze[i]["r"], stanze[j]["r"])
            if not c:
                continue
            ti, tj = stanze[i]["tipo"], stanze[j]["tipo"]
            peso = 1.0 + (0 if ti in HUB or tj in HUB else 2.5)
            if "bagno" in (ti, tj) and ({ti, tj} & {"cucina", "soggiorno", "sala_da_pranzo"}):
                peso += 6  # il bagno non si apre sulla cucina né sul soggiorno
            if ti == tj == "camera":
                peso += 3
            if "garage" in (ti, tj):
                peso += 1.5
            archi.append((peso, i, j, c))
    collegate, porte, collegamenti = {radice}, [], []
    while len(collegate) < n:
        possibili = [a for a in archi if (a[1] in collegate) != (a[2] in collegate)]
        if not possibili:
            break  # una stanza senza muri in comune abbastanza lunghi (raro): resta senza porta interna
        peso, i, j, (asse, c, da, fino) = min(possibili, key=lambda a: a[0])
        largo = 0.9 if {stanze[i]["tipo"], stanze[j]["tipo"]} & {"soggiorno", "ingresso", "corridoio"} else 0.8
        # vicino a un angolo (come si fa davvero: il resto del muro resta libero per i mobili), se il muro è lungo
        centro = da + 0.3 + largo / 2 if fino - da > 2.4 else (da + fino) / 2
        porte.append({"asse": asse, "c": c, "p": round(centro, 3), "w": largo, "z0": 0.0, "z1": 2.1, "tipo": "interna"})
        collegamenti.append((i, j))
        collegate |= {i, j}
    # il portone, sul fronte della stanza da cui si entra; il garage ha il suo portone
    entrata = None
    if terra:
        lati = _lati_esterni(stanze[radice]["r"], W, D)
        lato = next((l for l in lati if l[4] == "fronte"), lati[0] if lati else None)
        if lato:
            entrata = {"asse": lato[0], "c": lato[1], "p": round((lato[2] + lato[3]) / 2, 3), "w": 1.0, "z0": 0.0,
                       "z1": 2.2, "tipo": "portone"}
            porte.append(entrata)
        for s in stanze:
            if s["tipo"] == "garage":
                lati = _lati_esterni(s["r"], W, D)
                lato = next((l for l in lati if l[4] == "fronte"), lati[0] if lati else None)
                if lato and lato[3] - lato[2] > 2.9:
                    porte.append({"asse": lato[0], "c": lato[1], "p": round((lato[2] + lato[3]) / 2, 3), "w": 2.5,
                                  "z0": 0.0, "z1": 2.4, "tipo": "basculante"})
    # le finestre: sui muri esterni, una ogni 3 metri circa (il bagno una piccola, alta)
    finestre = []
    for s in stanze:
        if s["tipo"] in SENZA_FINESTRE:
            continue
        for asse, c, da, fino, _ in _lati_esterni(s["r"], W, D):
            lungo = fino - da
            if lungo < 1.3:
                continue
            quante = 1 if s["tipo"] == "bagno" else max(1, int(lungo // 3.2))
            for q in range(quante):
                centro = da + lungo * (q + 0.5) / quante
                largo = 0.6 if s["tipo"] == "bagno" else min(1.4, lungo / quante * 0.55)
                if any(p["asse"] == asse and abs(p["c"] - c) < E and abs(p["p"] - centro) < (p["w"] + largo) / 2 + 0.3
                       for p in porte):
                    continue  # lì c'è già il portone
                finestre.append({"asse": asse, "c": c, "p": round(centro, 3), "w": round(largo, 2),
                                 "z0": 1.45 if s["tipo"] == "bagno" else 0.9, "z1": 2.15, "tipo": "finestra"})
    return porte, finestre, collegamenti


# --- I muri ------------------------------------------------------------------------------------------------------------
def muri(stanze: list[dict], W: float, D: float) -> list[dict]:
    """Ogni lato di stanza è un muro; i lati sulla stessa linea si uniscono. Esterni 30 cm, interni 12 cm."""
    linee = defaultdict(list)
    for s in stanze:
        x0, y0, x1, y1 = s["r"]
        linee[("x", round(y0, 2))].append((x0, x1))
        linee[("x", round(y1, 2))].append((x0, x1))
        linee[("y", round(x0, 2))].append((y0, y1))
        linee[("y", round(x1, 2))].append((y0, y1))
    fuori = []
    for (asse, c), tratti in linee.items():
        tratti.sort()
        uniti = [list(tratti[0])]
        for a, b in tratti[1:]:
            if a <= uniti[-1][1] + E:
                uniti[-1][1] = max(uniti[-1][1], b)
            else:
                uniti.append([a, b])
        esterno = (asse == "x" and (c < E or c > D - E)) or (asse == "y" and (c < E or c > W - E))
        for a, b in uniti:
            fuori.append({"asse": asse, "c": c, "a": a, "b": b, "esterno": esterno, "t": 0.30 if esterno else 0.12})
    return fuori


def _pezzi_muro(m: dict, aperture: list[dict], h: float):
    """I blocchi di un muro con i buchi di porte e finestre: [(da, a, z0, z1)] lungo il suo asse."""
    estendi = m["t"] / 2 if m["esterno"] else 0.0
    a, b = m["a"] - estendi, m["b"] + estendi
    buchi = sorted((max(a, o["p"] - o["w"] / 2), min(b, o["p"] + o["w"] / 2), o) for o in aperture
                   if o["asse"] == m["asse"] and abs(o["c"] - m["c"]) < E and m["a"] - E <= o["p"] <= m["b"] + E)
    pezzi, cursore = [], a
    for o0, o1, o in buchi:
        if o0 > cursore:
            pezzi.append((cursore, o0, 0.0, h))
        if o["z0"] > 0:
            pezzi.append((o0, o1, 0.0, o["z0"]))
        if o["z1"] < h:
            pezzi.append((o0, o1, o["z1"], h))
        cursore = max(cursore, o1)
    if b > cursore:
        pezzi.append((cursore, b, 0.0, h))
    return pezzi


# --- Geometria ---------------------------------------------------------------------------------------------------------
def _scatola(x0, y0, z0, x1, y1, z1) -> np.ndarray:
    """12 triangoli con le facce verso fuori (coordinate di pianta: x larghezza, y profondità, z in alto)."""
    p = lambda x, y, z: (x, y, z)  # noqa: E731
    quad = lambda a, b, c, d: [(a, b, c), (a, c, d)]  # noqa: E731
    t = []
    t += quad(p(x0, y0, z0), p(x0, y1, z0), p(x1, y1, z0), p(x1, y0, z0))  # sotto
    t += quad(p(x0, y0, z1), p(x1, y0, z1), p(x1, y1, z1), p(x0, y1, z1))  # sopra
    t += quad(p(x0, y0, z0), p(x1, y0, z0), p(x1, y0, z1), p(x0, y0, z1))  # davanti
    t += quad(p(x0, y1, z0), p(x0, y1, z1), p(x1, y1, z1), p(x1, y1, z0))  # dietro
    t += quad(p(x0, y0, z0), p(x0, y0, z1), p(x0, y1, z1), p(x0, y1, z0))  # sinistra
    t += quad(p(x1, y0, z0), p(x1, y1, z0), p(x1, y1, z1), p(x1, y0, z1))  # destra
    return np.array(t, dtype=np.float64)


def _lungo_muro(asse, c, da, a, z0, z1, spessore):
    if asse == "x":
        return _scatola(da, c - spessore / 2, z0, a, c + spessore / 2, z1)
    return _scatola(c - spessore / 2, da, z0, c + spessore / 2, a, z1)


def _tetto(tipo: str, W: float, D: float, zt: float):
    """(triangoli della copertura, triangoli dei timpani nel colore dei muri)."""
    if tipo == "piano":
        tri = [_scatola(-0.1, -0.1, zt, W + 0.1, D + 0.1, zt + 0.3)]
        for x0, y0, x1, y1 in ((-0.1, -0.1, W + 0.1, 0.1), (-0.1, D - 0.1, W + 0.1, D + 0.1),
                               (-0.1, -0.1, 0.1, D + 0.1), (W - 0.1, -0.1, W + 0.1, D + 0.1)):
            tri.append(_scatola(x0, y0, zt + 0.3, x1, y1, zt + 1.1))  # il parapetto del terrazzo
        return np.concatenate(tri), np.zeros((0, 3, 3))
    gira = D > W  # il colmo va lungo il lato lungo
    L, P = (D, W) if gira else (W, D)
    o = 0.45  # la gronda sporge (a capanna solo sui lati lunghi: i timpani restano a filo dei muri)
    X0, X1 = (-0.15, L + 0.15) if tipo == "falde" else (-o, L + o)
    Y0, Y1 = -o, P + o
    Ym, zr = P / 2, zt + (P / 2 + o) * 0.36
    h = (Y1 - Y0) / 2 if tipo == "padiglione" else 0.0
    falde = [((X0, Y0, zt), (X1, Y0, zt), (X1 - h, Ym, zr), (X0 + h, Ym, zr)),
             ((X1, Y1, zt), (X0, Y1, zt), (X0 + h, Ym, zr), (X1 - h, Ym, zr))]
    tri = []
    for a, b, c, d in falde:
        tri += [(a, b, c), (a, c, d)]
    lati = [((X0, Y0, zt), (X0 + h, Ym, zr), (X0, Y1, zt)), ((X1, Y0, zt), (X1, Y1, zt), (X1 - h, Ym, zr))]
    sotto = [((X0, Y0, zt), (X0, Y1, zt), (X1, Y1, zt)), ((X0, Y0, zt), (X1, Y1, zt), (X1, Y0, zt))]
    timpani = lati if tipo == "falde" else []
    copertura = tri + sotto + (lati if tipo == "padiglione" else [])
    cop, tim = np.array(copertura, dtype=np.float64), np.array(timpani, dtype=np.float64).reshape(-1, 3, 3)
    if gira:  # scambiare x e y specchia: si rigira anche il verso dei triangoli
        cop, tim = cop[:, ::-1][:, :, [1, 0, 2]], tim[:, ::-1][:, :, [1, 0, 2]]
    return cop, tim


def geometria(progetto: dict) -> dict:
    """{gruppo: {materiale: triangoli}}: un gruppo per piano più il tetto (nel 3D si nascondono per guardare dentro)."""
    W, D, h = progetto["W"], progetto["D"], progetto["altezza_piano_m"]
    gruppi = {}
    for k, liv in enumerate(progetto["livelli"]):
        z = k * (h + SOLAIO)
        g = defaultdict(list)
        # il pavimento (ai piani sopra con il buco della scala)
        scala = next((s["r"] for s in liv["stanze"] if s["tipo"] == "scala"), None)
        if k > 0 and scala:
            for x0, y0, x1, y1 in ((scala[2], 0, W, D), (0, scala[3], scala[2], D)):
                if x1 - x0 > E and y1 - y0 > E:
                    g["solaio"].append(_scatola(x0, y0, z - SOLAIO, x1, y1, z))
        else:
            g["solaio"].append(_scatola(-0.15, -0.15, z - SOLAIO, W + 0.15, D + 0.15, z))
        for s in liv["stanze"]:  # il pavimento di ogni stanza, appena sopra il solaio, nel suo colore
            x0, y0, x1, y1 = s["r"]
            if s["tipo"] != "scala":
                g["pav_" + s["tipo"]].append(_scatola(x0, y0, z, x1, y1, z + 0.02))
        aperture = liv["porte"] + liv["finestre"]
        for m in muri(liv["stanze"], W, D):
            for da, a, z0, z1 in _pezzi_muro(m, aperture, h):
                g["muro_esterno" if m["esterno"] else "muro"].append(_lungo_muro(m["asse"], m["c"], da, a, z + z0, z + z1, m["t"]))
        for f in liv["finestre"]:
            g["vetro"].append(_lungo_muro(f["asse"], f["c"], f["p"] - f["w"] / 2, f["p"] + f["w"] / 2, z + f["z0"], z + f["z1"], 0.03))
        for p in liv["porte"]:
            if p["tipo"] in ("portone", "basculante"):
                g["porta"].append(_lungo_muro(p["asse"], p["c"], p["p"] - p["w"] / 2, p["p"] + p["w"] / 2, z, z + p["z1"], 0.06))
        for m in liv.get("arredi", []):
            x0, y0, x1, y1 = m["r"]
            g["arredo_" + m["mat"]].append(_scatola(x0, y0, z + 0.02, x1, y1, z + 0.02 + m["h"]))
        if scala and k < len(progetto["livelli"]) - 1:  # i gradini fino al piano di sopra
            x0, y0, x1, y1 = scala
            alzata_tot = h + SOLAIO
            n = max(8, math.ceil(alzata_tot / 0.18))
            pedata = (y1 - y0 - 0.3) / n
            largo = min(1.1, x1 - x0 - 0.4)
            cx = (x0 + x1) / 2
            for i in range(n):
                g["scala"].append(_scatola(cx - largo / 2, y0 + 0.15 + i * pedata, z, cx + largo / 2,
                                           y0 + 0.15 + (i + 1) * pedata, z + (i + 1) * alzata_tot / n))
        gruppi[f"piano_{k}"] = {m: np.concatenate(v) for m, v in g.items() if v}
    zt = len(progetto["livelli"]) * (h + SOLAIO) - SOLAIO
    cop, tim = _tetto(progetto["tetto"], W, D, zt)
    gruppi["tetto"] = {("terrazzo" if progetto["tetto"] == "piano" else "tetto"): cop,
                       **({"muro_esterno": tim} if len(tim) else {})}
    return gruppi


# --- I file: GLB (3D a colori), STL (plastico 1:100), PNG (pianta quotata), DXF (CAD) --------------------------------
MATERIALI = {"muro": (0.96, 0.95, 0.92, 1), "muro_esterno": (0.93, 0.89, 0.80, 1), "solaio": (0.62, 0.62, 0.64, 1),
             "vetro": (0.55, 0.78, 0.95, 0.35), "porta": (0.45, 0.30, 0.18, 1), "tetto": (0.72, 0.33, 0.22, 1),
             "terrazzo": (0.80, 0.78, 0.74, 1),
             "arredo_letto": (0.93, 0.91, 0.86, 1), "arredo_legno": (0.47, 0.32, 0.20, 1),
             "arredo_legno_chiaro": (0.78, 0.66, 0.50, 1), "arredo_tessuto": (0.30, 0.40, 0.58, 1),
             "arredo_bianco": (0.95, 0.95, 0.94, 1), "arredo_ceramica": (0.98, 0.98, 0.99, 1),
             "arredo_vetro": (0.70, 0.88, 0.95, 0.4), "arredo_auto": (0.72, 0.10, 0.12, 1),
             "scala": (0.80, 0.78, 0.74, 1)}


# i pavimenti nel 3D: si capisce subito che stanza è (parquet, piastrelle, cemento...)
PARQUET, PARQUET_CHIARO, PIASTRELLE, CERAMICA, PIETRA = (0.66, 0.45, 0.27), (0.80, 0.62, 0.42), (0.86, 0.78, 0.66), \
    (0.62, 0.80, 0.86), (0.70, 0.70, 0.72)
PAVIMENTI = {"soggiorno": PARQUET, "sala_da_pranzo": PARQUET, "camera": PARQUET_CHIARO, "studio": PARQUET_CHIARO,
             "ufficio": PARQUET_CHIARO, "cabina_armadio": PARQUET_CHIARO, "cucina": PIASTRELLE, "bagno": CERAMICA,
             "lavanderia": CERAMICA, "garage": (0.55, 0.55, 0.56), "taverna": (0.62, 0.42, 0.32),
             "negozio": (0.85, 0.83, 0.80), "sala_riunioni": PARQUET_CHIARO}


def _colore_pavimento(tipo):
    return PAVIMENTI.get(tipo, PIETRA) + (1,)


def scrivi_glb(gruppi: dict, percorso: Path, W: float, D: float):
    """glTF binario: un nodo per gruppo (piano_0, piano_1, ..., tetto), un materiale per tipo. Y in alto, il fronte
    della casa verso chi guarda."""
    nomi_mat = []
    binario, viste, accessori, mesh, nodi = bytearray(), [], [], [], []
    for gruppo, per_mat in gruppi.items():
        primitive = []
        for mat, tri in per_mat.items():
            if mat not in nomi_mat:
                nomi_mat.append(mat)
            v = tri.reshape(-1, 3)
            pos = np.stack([v[:, 0] - W / 2, v[:, 2], D / 2 - v[:, 1]], axis=1).astype(np.float32)
            t3 = pos.reshape(-1, 3, 3)
            n = np.cross(t3[:, 1] - t3[:, 0], t3[:, 2] - t3[:, 0])
            n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
            nor = np.repeat(n, 3, axis=0).astype(np.float32)
            indici = {}
            for nome, dati in (("POSITION", pos), ("NORMAL", nor)):
                while len(binario) % 4:
                    binario.append(0)
                viste.append({"buffer": 0, "byteOffset": len(binario), "byteLength": dati.nbytes, "target": 34962})
                binario += dati.tobytes()
                acc = {"bufferView": len(viste) - 1, "componentType": 5126, "count": len(dati), "type": "VEC3"}
                if nome == "POSITION":
                    acc["min"], acc["max"] = dati.min(axis=0).tolist(), dati.max(axis=0).tolist()
                accessori.append(acc)
                indici[nome] = len(accessori) - 1
            primitive.append({"attributes": indici, "material": nomi_mat.index(mat)})
        mesh.append({"name": gruppo, "primitives": primitive})
        nodi.append({"name": gruppo, "mesh": len(mesh) - 1})
    def lineare(c):  # glTF vuole i colori «lineari»: senza la conversione sembrano slavati
        return tuple((x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4) for x in c[:3]) + (c[3],)

    materiali = []
    for m in nomi_mat:
        colore = lineare(MATERIALI.get(m) or (_colore_pavimento(m[4:]) if m.startswith("pav_") else (0.8, 0.8, 0.8, 1)))
        mat = {"name": m, "doubleSided": True,
               "pbrMetallicRoughness": {"baseColorFactor": list(colore), "metallicFactor": 0.0,
                                        "roughnessFactor": 0.15 if m == "vetro" else 0.85}}
        if colore[3] < 1:
            mat["alphaMode"] = "BLEND"
        materiali.append(mat)
    gltf = {"asset": {"version": "2.0", "generator": "Morgana"}, "scene": 0,
            "scenes": [{"nodes": list(range(len(nodi)))}], "nodes": nodi, "meshes": mesh, "materials": materiali,
            "buffers": [{"byteLength": len(binario)}], "bufferViews": viste, "accessors": accessori}
    js = json.dumps(gltf, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    binario += b"\0" * (-len(binario) % 4)
    with open(percorso, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(binario)))
        f.write(struct.pack("<II", len(js), 0x4E4F534A) + js)
        f.write(struct.pack("<II", len(binario), 0x004E4942) + bytes(binario))


def scrivi_plastico(gruppi: dict, cartella: Path, base: str) -> tuple[Path, Path]:
    """Il plastico da stampare in scala 1:100 (1 metro = 10 mm): la casa senza vetri, e il tetto a parte."""
    from .creativita import _scrivi_stl

    corpo = [t for g, per in gruppi.items() if g != "tetto" for m, t in per.items()
             if m != "vetro" and not m.startswith("arredo")]  # il plastico è solo l'edificio
    tetto = list(gruppi["tetto"].values())
    stl, stl_tetto = cartella / f"{base}_plastico.stl", cartella / f"{base}_tetto.stl"
    _scrivi_stl(np.concatenate(corpo) * 10.0, stl)
    _scrivi_stl(np.concatenate(tetto) * 10.0, stl_tetto)
    return stl, stl_tetto


def _font(dimensione, grassetto=False):
    for nome in (("segoeuib.ttf", "arialbd.ttf") if grassetto else ("segoeui.ttf", "arial.ttf")):
        try:
            return ImageFont.truetype(str(Path(r"C:\Windows\Fonts") / nome), dimensione)
        except OSError:
            continue
    return ImageFont.load_default(dimensione)


def disegna_pianta(progetto: dict, percorso: Path, scala_px: int = 64):
    """La pianta di ogni piano, uno accanto all'altro: stanze colorate con nome, metri quadri e misure, muri, porte con
    l'apertura, finestre, le quote totali e la scala grafica."""
    W, D = progetto["W"], progetto["D"]
    margine, testa = 110, 70
    larghezza_piano = int(W * scala_px) + 2 * margine
    img = Image.new("RGB", (larghezza_piano * len(progetto["livelli"]), int(D * scala_px) + 2 * margine + testa + 40), "white")
    dr = ImageDraw.Draw(img)
    f_tit, f_nome, f_info, f_quota = _font(26, True), _font(17, True), _font(14), _font(15)
    for k, liv in enumerate(progetto["livelli"]):
        ox, oy = k * larghezza_piano + margine, testa + margine

        def P(x, y):  # pianta: il fronte in basso
            return ox + x * scala_px, oy + (D - y) * scala_px

        dr.text((ox, 18), f"{liv['nome']}", font=f_tit, fill="#1f2937")
        for s in liv["stanze"]:
            x0, y0, x1, y1 = s["r"]
            a, b = P(x0, y1), P(x1, y0)
            dr.rectangle([a, b], fill=TIPI[s["tipo"]][2])
            if s["tipo"] == "scala":
                for i in range(1, 12):  # i gradini disegnati
                    yy = y0 + (y1 - y0) * i / 12
                    dr.line([P(x0 + 0.3, yy), P(x1 - 0.3, yy)], fill="#a8a29e", width=1)
                dr.line([P((x0 + x1) / 2, y0 + 0.3), P((x0 + x1) / 2, y1 - 0.4)], fill="#57534e", width=2)
                cx, cy = P((x0 + x1) / 2, y1 - 0.4)
                dr.polygon([(cx - 7, cy + 12), (cx + 7, cy + 12), (cx, cy)], fill="#57534e")
        # i mobili, visti dall'alto
        COLORI_MOBILI = {"letto": "#ffffff", "legno": "#d6bfa3", "legno_chiaro": "#eadcc8", "tessuto": "#c7d2fe",
                         "bianco": "#ffffff", "ceramica": "#ffffff", "vetro": "#e0f2fe", "auto": "#fecaca"}
        mobili_px = []
        for m in liv.get("arredi", []):
            x0, y0, x1, y1 = m["r"]
            q0, q1 = P(x0, y1), P(x1, y0)
            mobili_px.append((q0[0], q0[1], q1[0], q1[1]))
            raggio = max(0, min(4 if m["mat"] != "auto" else 14, int((q1[0] - q0[0]) / 2) - 1, int((q1[1] - q0[1]) / 2) - 1))
            dr.rounded_rectangle([q0, q1], radius=raggio, fill=COLORI_MOBILI.get(m["mat"], "#fff"),
                                 outline="#78716c", width=1)
        aperture = liv["porte"] + liv["finestre"]
        for m in muri(liv["stanze"], W, D):
            # in pianta il muro si taglia a 1 metro d'altezza: porte e finestre sono buchi
            for da, a, z0, z1 in _pezzi_muro(m, aperture, 3.0):
                if z0 > 1.0 or z1 < 1.0:
                    continue
                t = m["t"] / 2
                if m["asse"] == "x":
                    q0, q1 = P(da, m["c"] + t), P(a, m["c"] - t)
                else:
                    q0, q1 = P(m["c"] - t, a), P(m["c"] + t, da)
                dr.rectangle([q0, q1], fill="#1f2937")
        for f in liv["finestre"]:
            t = 0.15 if abs(f["c"]) < E or abs(f["c"] - (D if f["asse"] == "x" else W)) < E else 0.06
            for off in (-t * 0.45, t * 0.45):
                if f["asse"] == "x":
                    dr.line([P(f["p"] - f["w"] / 2, f["c"] + off), P(f["p"] + f["w"] / 2, f["c"] + off)], fill="#0284c7", width=2)
                else:
                    dr.line([P(f["c"] + off, f["p"] - f["w"] / 2), P(f["c"] + off, f["p"] + f["w"] / 2)], fill="#0284c7", width=2)
        for p in liv["porte"]:
            r = p["w"] * scala_px
            if p["tipo"] == "basculante":  # il portone del garage: una linea tratteggiata, non un'anta che gira
                for i in range(10):
                    a, b = p["p"] - p["w"] / 2 + p["w"] * i / 10, p["p"] - p["w"] / 2 + p["w"] * (i + 0.5) / 10
                    seg = [P(a, p["c"]), P(b, p["c"])] if p["asse"] == "x" else [P(p["c"], a), P(p["c"], b)]
                    dr.line(seg, fill="#9a3412", width=3)
                continue
            if p["asse"] == "x":
                cerniera = P(p["p"] - p["w"] / 2, p["c"])
                dr.arc([cerniera[0] - r, cerniera[1] - r, cerniera[0] + r, cerniera[1] + r], 270, 360, fill="#9a3412", width=2)
                dr.line([cerniera, (cerniera[0], cerniera[1] - r)], fill="#9a3412", width=3)
            else:
                cerniera = P(p["c"], p["p"] - p["w"] / 2)
                dr.arc([cerniera[0] - r, cerniera[1] - r, cerniera[0] + r, cerniera[1] + r], 270, 360, fill="#9a3412", width=2)
                dr.line([cerniera, (cerniera[0] + r, cerniera[1])], fill="#9a3412", width=3)
            if p["tipo"] == "portone":
                bx, by = P(p["p"], p["c"] - 0.6)
                bb = dr.textbbox((0, 0), "INGRESSO", font=f_info)
                dr.text((bx - (bb[2] - bb[0]) / 2, by), "INGRESSO", font=f_info, fill="#9a3412")
        # i nomi delle stanze per ultimi, su un fondino del colore della stanza (sempre leggibili, anche sopra i
        # gradini o le porte), dove non coprono i mobili
        for s in liv["stanze"]:
            x0, y0, x1, y1 = s["r"]
            a, b = P(x0, y1), P(x1, y0)
            righe = [(s["nome"], f_nome, "#111827"), (f"{s['area']:.1f} m²", f_info, "#374151"),
                     (f"{x1 - x0:.2f} × {y1 - y0:.2f}", f_info, "#6b7280")]
            if (b[0] - a[0]) < 95 or (b[1] - a[1]) < 70:
                righe = righe[:2]
            misure = [dr.textbbox((0, 0), t, font=f) for t, f, _ in righe]
            larg = max(m[2] - m[0] for m in misure) + 12
            alt = sum(m[3] + 3 for m in misure) + 6
            cx0, cy0 = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            dx, dy = max(0, (b[0] - a[0] - larg) / 2 - 6), max(0, (b[1] - a[1] - alt) / 2 - 6)
            posto = (cx0, cy0)
            for fx, fy in ((0, 0), (0, -0.6), (0, 0.6), (-0.6, 0), (0.6, 0), (-0.6, -0.6), (0.6, 0.6), (0.6, -0.6), (-0.6, 0.6)):
                cx, cy = cx0 + fx * dx, cy0 + fy * dy
                riq = (cx - larg / 2, cy - alt / 2, cx + larg / 2, cy + alt / 2)
                if not any(riq[0] < q[2] and q[0] < riq[2] and riq[1] < q[3] and q[1] < riq[3] for q in mobili_px):
                    posto = (cx, cy)
                    break
            cx, cy = posto
            dr.rounded_rectangle([cx - larg / 2, cy - alt / 2, cx + larg / 2, cy + alt / 2], radius=6,
                                 fill=TIPI[s["tipo"]][2])
            y = cy - alt / 2 + 3
            for (t, f, col), m in zip(righe, misure):
                dr.text((cx - (m[2] - m[0]) / 2, y), t, font=f, fill=col)
                y += m[3] + 3
        # quote totali
        (x_a, y_a), (x_b, _) = P(0, D), P(W, D)
        yq = y_a - 38
        dr.line([(x_a, yq), (x_b, yq)], fill="#374151", width=1)
        for x in (x_a, x_b):
            dr.line([(x, yq - 7), (x, yq + 7)], fill="#374151", width=2)
        t = f"{W:.2f} m"
        bb = dr.textbbox((0, 0), t, font=f_quota)
        dr.text(((x_a + x_b) / 2 - (bb[2] - bb[0]) / 2, yq - 22), t, font=f_quota, fill="#111827")
        (xs, ys0), (_, ys1) = P(0, D), P(0, 0)
        xq = xs - 38
        dr.line([(xq, ys0), (xq, ys1)], fill="#374151", width=1)
        for y in (ys0, ys1):
            dr.line([(xq - 7, y), (xq + 7, y)], fill="#374151", width=2)
        etichetta = Image.new("RGBA", (120, 24), (255, 255, 255, 0))
        ImageDraw.Draw(etichetta).text((0, 0), f"{D:.2f} m", font=f_quota, fill="#111827")
        etichetta = etichetta.rotate(90, expand=True)
        img.paste(etichetta, (int(xq - 26), int((ys0 + ys1) / 2 - 60)), etichetta)
        # scala grafica 0-5 m
        bx, by = P(0, 0)
        by += 46
        for i in range(5):
            dr.rectangle([bx + i * scala_px, by, bx + (i + 1) * scala_px, by + 8], fill="#1f2937" if i % 2 == 0 else "white",
                         outline="#1f2937")
        dr.text((bx, by + 12), "0", font=f_info, fill="#374151")
        dr.text((bx + 5 * scala_px - 22, by + 12), "5 m", font=f_info, fill="#374151")
    nota = (f"{progetto['nome']} — superficie per piano {progetto['W'] * progetto['D']:.0f} m² lordi. Schema di massima "
            "fatto da Morgana: misure indicative, da verificare con un tecnico.")
    dr.text((margine, img.height - 34), nota, font=f_info, fill="#6b7280")
    img.save(percorso)


def scrivi_dxf(progetto: dict, percorso: Path):
    """DXF R12 (lo leggono tutti i CAD): muri, porte con l'arco, finestre, nomi e superfici. In metri; i piani uno
    accanto all'altro."""
    W, D = progetto["W"], progetto["D"]
    righe = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009", "9", "$INSUNITS", "70", "6", "0", "ENDSEC",
             "0", "SECTION", "2", "TABLES", "0", "TABLE", "2", "LAYER", "70", "6"]
    for nome, colore in (("MURI", 7), ("PORTE", 30), ("FINESTRE", 5), ("TESTI", 3), ("STANZE", 8), ("ARREDI", 9)):
        righe += ["0", "LAYER", "2", nome, "70", "0", "62", str(colore), "6", "CONTINUOUS"]
    righe += ["0", "ENDTAB", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"]

    def linea(strato, a, b):
        righe.extend(["0", "LINE", "8", strato, "10", f"{a[0]:.4f}", "20", f"{a[1]:.4f}", "30", "0",
                      "11", f"{b[0]:.4f}", "21", f"{b[1]:.4f}", "31", "0"])

    def rett(strato, x0, y0, x1, y1):
        for a, b in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
            linea(strato, a, b)

    def testo(x, y, alto, t):
        righe.extend(["0", "TEXT", "8", "TESTI", "10", f"{x:.4f}", "20", f"{y:.4f}", "30", "0", "40", f"{alto:.3f}",
                      "1", t, "72", "1", "11", f"{x:.4f}", "21", f"{y:.4f}", "31", "0"])

    for k, liv in enumerate(progetto["livelli"]):
        ox = k * (W + 6)
        testo(ox + W / 2, D + 1.2, 0.45, liv["nome"])
        for s in liv["stanze"]:
            x0, y0, x1, y1 = s["r"]
            rett("STANZE", ox + x0, y0, ox + x1, y1)
            testo(ox + (x0 + x1) / 2, (y0 + y1) / 2 + 0.15, 0.25, s["nome"])
            testo(ox + (x0 + x1) / 2, (y0 + y1) / 2 - 0.25, 0.18, f"{s['area']:.1f} m²")
        for m in liv.get("arredi", []):
            x0, y0, x1, y1 = m["r"]
            rett("ARREDI", ox + x0, y0, ox + x1, y1)
        aperture = liv["porte"] + liv["finestre"]
        for m in muri(liv["stanze"], W, D):
            for da, a, z0, z1 in _pezzi_muro(m, aperture, 3.0):
                if z0 > 1.0 or z1 < 1.0:
                    continue
                t = m["t"] / 2
                if m["asse"] == "x":
                    rett("MURI", ox + da, m["c"] - t, ox + a, m["c"] + t)
                else:
                    rett("MURI", ox + m["c"] - t, da, ox + m["c"] + t, a)
        for f in liv["finestre"]:
            a, b = f["p"] - f["w"] / 2, f["p"] + f["w"] / 2
            if f["asse"] == "x":
                linea("FINESTRE", (ox + a, f["c"]), (ox + b, f["c"]))
            else:
                linea("FINESTRE", (ox + f["c"], a), (ox + f["c"], b))
        for p in liv["porte"]:
            if p["asse"] == "x":
                cx, cy, ang = ox + p["p"] - p["w"] / 2, p["c"], (0, 90)
                linea("PORTE", (cx, cy), (cx, cy + p["w"]))
            else:
                cx, cy, ang = ox + p["c"], p["p"] - p["w"] / 2, (0, 90)
                linea("PORTE", (cx, cy), (cx + p["w"], cy))
            righe.extend(["0", "ARC", "8", "PORTE", "10", f"{cx:.4f}", "20", f"{cy:.4f}", "30", "0", "40", f"{p['w']:.3f}",
                          "50", str(ang[0]), "51", str(ang[1])])
    righe += ["0", "ENDSEC", "0", "EOF"]
    percorso.write_text("\n".join(righe) + "\n", encoding="cp1252", errors="replace")


# --- Tutto insieme -----------------------------------------------------------------------------------------------------
def _slug(testo: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "_", testo).strip("_")[:30] or "casa"


def costruisci(spec: dict, cartella: Path | None = None) -> dict:
    """Dal programma ai file. {"progetto", "glb", "pianta", "dxf", "stl", "stl_tetto", "riassunto"}."""
    import time

    cartella = Path(cartella or config.GENERATI)
    cartella.mkdir(parents=True, exist_ok=True)
    progetto = distribuisci(normalizza(spec))
    base = f"edificio_{_slug(progetto['nome'])}_{time.strftime('%Y%m%d_%H%M%S')}"
    gruppi = geometria(progetto)
    glb, pianta, dxf = cartella / f"{base}.glb", cartella / f"{base}_pianta.png", cartella / f"{base}.dxf"
    scrivi_glb(gruppi, glb, progetto["W"], progetto["D"])
    disegna_pianta(progetto, pianta)
    scrivi_dxf(progetto, dxf)
    stl, stl_tetto = scrivi_plastico(gruppi, cartella, base)
    (cartella / f"{base}.json").write_text(json.dumps(progetto, ensure_ascii=False, indent=1), encoding="utf-8")
    righe = []
    for liv in progetto["livelli"]:
        stanze = ", ".join(f"{s['nome']} {s['area']:.0f} m²" for s in liv["stanze"])
        righe.append(f"{liv['nome']}: {stanze}")
    riassunto = (f"{progetto['nome']}: {len(progetto['livelli'])} piano/i, impronta {progetto['W']:.1f} x "
                 f"{progetto['D']:.1f} m ({progetto['W'] * progetto['D']:.0f} m² lordi per piano), altezza interna "
                 f"{progetto['altezza_piano_m']:.2f} m, tetto {progetto['tetto']}. " + " | ".join(righe))
    return {"progetto": progetto, "glb": glb, "pianta": pianta, "dxf": dxf, "stl": stl, "stl_tetto": stl_tetto,
            "riassunto": riassunto}


async def progetta(richiesta: str, modifica: bool = False) -> dict:
    """La richiesta -> il progetto e i file. modifica=True parte dall'ultimo progetto fatto."""
    import asyncio

    precedente = None
    if modifica:
        try:
            precedente = json.loads(memoria.leggi("ultimo_edificio") or "null")
        except ValueError:
            precedente = None
    spec = await programma(richiesta, precedente)
    fatto = await asyncio.to_thread(costruisci, spec)
    memoria.imposta("ultimo_edificio", json.dumps(spec, ensure_ascii=False))
    return fatto
