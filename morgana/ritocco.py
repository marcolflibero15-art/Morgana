"""Cambiare solo quello che è stato chiesto, in un'immagine che c'è già.

«Fai verde la bicicletta», «togli il lampione», «metti un gatto sulla sedia», «cambia lo sfondo», «toglile lo sfondo». Prima un
cervello che vede dice che cosa cambia e dove; poi si ritaglia quella cosa con precisione e si lavora solo lì: il resto
dell'immagine non cambia di un pixel. I colori si cambiano con un calcolo, tenendo ombre e riflessi: il generatore di immagini,
da solo, la bicicletta rossa la faceva marrone.
"""
import asyncio
import base64
import contextlib
import io
import json
import logging
import random
import re
import time
from pathlib import Path

import httpx
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import config, giochi_attivi, llm, voce

log = logging.getLogger("morgana.ritocco")
TIPI = ("colore", "cambia", "aggiungi", "togli", "sfondo", "tutto")
PIANO = """You plan a LOCAL edit of the attached image for an image editor. User request (often Italian): «@RICHIESTA@»
@PRIMA@
Choose "type":
- "color": only the color of something changes (make the bike green, the wall blue, blonde to red paint...)
- "replace": something is swapped or restyled in place (the chair becomes an armchair, the shirt gets stripes)
- "add": something new is put somewhere (a hat on the dog, a cat on the sofa, a sign on the door)
- "remove": something is taken away
- "background": everything behind the main subject changes
- "whole": the change concerns the entire picture (style, night instead of day, season, different framing or pose)
"box": tight box [ymin, xmin, ymax, xmax], integers 0-1000, around the thing that changes (for "add": where the new thing goes, big enough to contain ALL of it at a believable size; for "background": the main subject to KEEP; for "whole": the full image).
"after": English, 30-70 words: what is visible INSIDE and right around that box once the edit is done, as a plain photo description (for "add": ONLY the new thing, whole, with its look, pose and light and the ground or surface it is on, never naming the other things of the photo, or a second one gets drawn; if the ground there is out of the frame, name no ground; for "remove": only what remains behind, never naming the removed thing, not even with "no" or "without"; for "background": ONLY the new place, empty, as if the subject were not in the photo, never naming the subject nor anything similar to it, with the ground it will stand on, the same camera height and a light that suits the subject).
"full": English, 60-150 words: the complete description of the whole new image.
"from"/"to": only for "color": the real current color of the thing in this image and the new one, as "#rrggbb" (a natural, believable tone of the requested color, not a pure neon).
"person": true if the thing that changes is the face, hair, skin, body or worn clothes of a human.
"people": true if a human is recognizable anywhere in the image.
"landmark": true if the new background is a specific real place or a real event.
"behind": true if something in the foreground partly covers the thing that changes (a door behind a bicycle, a wall behind a sofa).
For "add", unless the request says exactly where, choose a free spot near it where nothing in the foreground hides the new thing.
"front": only for "add": true if the new thing rests on something already in the photo, is worn by it, hangs on it or stands before it (a hat on the dog, a cat on the sofa); false if it stands on the ground beside or beyond it.
Reply ONLY with JSON: {"type":"","what":"the thing, 1-4 English words","box":[0,0,0,0],"after":"","full":"","from":"","to":"","person":false,"people":false,"landmark":false,"behind":false,"front":false}"""
NOMI = {"color": "colore", "replace": "cambia", "add": "aggiungi", "remove": "togli", "background": "sfondo", "whole": "tutto"}
PERSONA = ("Nelle foto di persone vere non tocco viso, corpo e vestiti: posso cambiare lo sfondo, togliere qualcosa che disturba "
           "o cambiare il colore di un oggetto.")
POSTO = "In una foto di persone vere non metto un posto o un evento reale dove non sono state: posso mettere uno sfondo neutro, sfocato o un paesaggio inventato."


@contextlib.contextmanager
def dritta(immagine: Path):
    """La foto come si vede: quelle del telefono hanno spesso la rotazione scritta a parte, e i pixel coricati. Se serve se ne
    usa una copia girata (e non più grande di quanto serva), che poi sparisce."""
    copia = None
    with Image.open(immagine) as i:
        if (i.getexif().get(274) or 1) != 1 or max(i.size) > 4096:
            from PIL import ImageOps

            foto = ImageOps.exif_transpose(i).convert("RGB")
            foto.thumbnail((4096, 4096), Image.LANCZOS)
            copia = Path(config.GENERATI) / f"dritta_{time.time_ns()}.jpg"
            foto.save(copia, "JPEG", quality=95, subsampling=0)
    try:
        yield copia or Path(immagine)
    finally:
        if copia:
            copia.unlink(missing_ok=True)


# --- Che cosa cambia, e dove --------------------------------------------------------------------------------------------
def _riquadro(box) -> list[float] | None:
    """Da [sopra, sinistra, sotto, destra] in millesimi a [sinistra, sopra, destra, sotto] tra 0 e 1."""
    try:
        y0, x0, y1, x1 = (min(1.0, max(0.0, float(v) / 1000)) for v in box)
    except (TypeError, ValueError):
        return None
    x0, x1, y0, y1 = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
    return [x0, y0, x1, y1] if x1 - x0 > 0.008 and y1 - y0 > 0.008 else None


def _tinta(c) -> str:
    c = str(c or "").strip().lower()
    return c if re.fullmatch(r"#[0-9a-f]{6}", c) else ""


def leggi_piano(testo: str) -> dict | None:
    """Il piano scritto dal cervello, controllato. None se non si capisce."""
    trovato = re.search(r"\{.*\}", testo or "", re.S)
    try:
        d = json.loads(trovato.group(0)) if trovato else None
    except ValueError:
        return None
    if not isinstance(d, dict):
        return None
    tipo = NOMI.get(str(d.get("type") or "").strip().lower()) or str(d.get("type") or "").strip().lower()
    if tipo not in TIPI:
        return None
    piano = {"tipo": tipo, "cosa": str(d.get("what") or "")[:60], "riquadro": _riquadro(d.get("box")), "dopo": str(d.get("after") or "").strip()[:700],
             "intera": str(d.get("full") or "").strip()[:1500], "da": _tinta(d.get("from")), "a": _tinta(d.get("to")),
             **{k: d.get(v) is True for k, v in (("persona", "person"), ("persone", "people"), ("posto_vero", "landmark"), ("dietro", "behind"), ("davanti", "front"))}}
    if tipo == "colore" and not (piano["da"] and piano["a"]):
        piano["tipo"] = "cambia"
    if piano["tipo"] in ("colore", "cambia", "aggiungi", "togli") and not piano["riquadro"]:
        return None
    if piano["tipo"] in ("cambia", "aggiungi", "togli", "sfondo") and not (piano["dopo"] or piano["intera"]):
        return None
    return piano


async def pianifica(immagine: Path, richiesta: str, precedente: str = "") -> dict | None:
    """Che cosa cambia e dove; None se nessuno può guardare l'immagine."""
    with Image.open(immagine) as i:
        i = i.convert("RGB")
        i.thumbnail((1024, 1024))
        b = io.BytesIO()
        i.save(b, "JPEG", quality=88)
    testo = PIANO.replace("@RICHIESTA@", richiesta.strip()[:500]).replace(
        "@PRIMA@", f"The image was made from this description: {precedente.strip()[:900]}" if precedente else "")
    try:
        msg, chi = await asyncio.wait_for(llm.chat([{"role": "user", "content": [
            {"type": "text", "text": testo},
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()}}]}],
            visione=True, max_token=900, temperatura=0.1, attesa=30, locale=False), 60)
    except Exception as e:  # noqa: BLE001 - si cambia tutta l'immagine, come prima
        log.info("Ritocco: nessuno può guardare l'immagine (%s)", str(e)[:120] or type(e).__name__)
        return None
    piano = leggi_piano(msg.content)
    log.info("Ritocco (%s): %s", chi, {k: v for k, v in piano.items() if k not in ("intera", "dopo")} if piano else (msg.content or "")[:200])
    return piano


def vietato(piano: dict, nostra: bool) -> str:
    """Perché questa modifica non si fa, o vuoto. nostra: l'immagine l'ha disegnata Morgana (la persona non esiste)."""
    if nostra:
        return ""
    if piano["persona"] or piano["tipo"] == "tutto" and piano["persone"]:
        return PERSONA
    if piano["tipo"] == "sfondo" and piano["persone"] and piano["posto_vero"]:
        return POSTO
    return ""


# --- I colori -----------------------------------------------------------------------------------------------------------
def _lab(rgb: np.ndarray) -> np.ndarray:
    """Da colori 0..1 a luminosità (0..100) e due assi di tinta: lì «lo stesso colore più in ombra» ha un senso preciso."""
    c = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    xyz = c @ np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]], np.float32).T
    f = xyz / np.array([0.95047, 1.0, 1.08883], np.float32)
    f = np.where(f > 0.008856, np.cbrt(f), 7.787 * f + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1).astype(np.float32)


def _rgb(lab: np.ndarray) -> np.ndarray:
    fy = (lab[..., 0] + 16) / 116
    f = np.stack([fy + lab[..., 1] / 500, fy, fy - lab[..., 2] / 200], -1)
    xyz = np.where(f > 0.206897, f ** 3, (f - 16 / 116) / 7.787) * np.array([0.95047, 1.0, 1.08883])
    c = xyz @ np.array([[3.2404542, -1.5371385, -0.4985314], [-0.9692660, 1.8760108, 0.0415560], [0.0556434, -0.2040259, 1.0572252]]).T
    c = np.clip(c, 0, None)
    return np.clip(np.where(c <= 0.0031308, 12.92 * c, 1.055 * c ** (1 / 2.4) - 0.055), 0, 1).astype(np.float32)


def _liscio(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def _hex(c: str) -> np.ndarray:
    return _lab(np.array([[int(c[k:k + 2], 16) / 255 for k in (1, 3, 5)]], np.float32))[0]


def tingi(foto: np.ndarray, soggetto: np.ndarray, da: str, a: str) -> tuple[np.ndarray, np.ndarray]:
    """(la foto con il colore cambiato, dove è cambiata 0..1). foto: RGB 0..255; soggetto: 0..1, la cosa da cambiare. Cambia solo
    quello che ha il colore di partenza: di una bicicletta rossa il telaio, non le gomme e la sella."""
    lab, da_, a_ = _lab(foto.astype(np.float32) / 255), _hex(da), _hex(a)
    L, C, H = lab[..., 0], np.hypot(lab[..., 1], lab[..., 2]), np.arctan2(lab[..., 2], lab[..., 1])
    ca, ha, cd, hd = float(np.hypot(*a_[1:])), float(np.arctan2(a_[2], a_[1])), float(np.hypot(*da_[1:])), float(np.arctan2(da_[2], da_[1]))
    lontano = lambda h, centro: np.abs((h - centro + np.pi) % (2 * np.pi) - np.pi)  # noqa: E731 - differenza tra due tinte
    dentro = soggetto > 0.5
    if cd >= 14:  # parte da un colore vero: conta la tinta
        for apertura in (0.85, 0.6):  # il colore detto è a occhio: si cerca quello vero lì attorno
            simili = dentro & (lontano(H, hd) < apertura) & (C > 11)
            if simili.sum() < 60:
                return foto, np.zeros(foto.shape[:2], np.float32)
            pesi = C[simili]
            hd = float(np.arctan2((np.sin(H[simili]) * pesi).sum(), (np.cos(H[simili]) * pesi).sum()))
        viva = C / (L + 6)  # quanto è colorato rispetto alla luce che prende: distingue il rosso in ombra dal cuoio marrone
        viva_tipica, Ld = float(np.percentile(viva[simili], 65)), float(np.median(L[simili]))
        cd = max(float(np.percentile(C[simili], 70)), 14.0)
        sicuro = (1 - _liscio(lontano(H, hd), 0.3, 0.52)) * _liscio(viva, 0.5 * viva_tipica, 0.72 * viva_tipica) * _liscio(C, 6, 12) * (soggetto > 0.3)
        suoi = _per_isole(sicuro, (lontano(H, hd) < 0.95) & (C > 7) & (soggetto > 0.3))
        sicuro = sicuro * suoi
        # i riflessi sono quasi bianchi, con un'ombra del colore: contano solo accanto a quello che è di sicuro lui
        accanto = np.maximum(suoi, _allargata(sicuro > 0.6, max(3, max(foto.shape[:2]) // 150)))
        quanto = np.maximum(sicuro, accanto * (1 - _liscio(lontano(H, hd), 0.6, 0.95)) * _liscio(C, 1.5, 5))
        C2, H2 = np.clip(C / cd, 0, 1.35) * ca, ha + 0.45 * ((H - hd + np.pi) % (2 * np.pi) - np.pi)
    else:  # bianco, grigio o nero: conta la luce
        simili = dentro & (C < 16) & (np.abs(L - da_[0]) < 34)
        if simili.sum() < 60:
            return foto, np.zeros(foto.shape[:2], np.float32)
        Ld = float(np.median(L[simili]))
        quanto = (1 - _liscio(C, 14, 24)) * (1 - _liscio(np.abs(L - Ld), 34, 52))
        C2, H2 = ca * np.clip(1.15 - np.abs(L - Ld) / 90, 0.35, 1), np.full_like(H, ha)
    # chiaro e scuro restano dov'erano, attorno alla luminosità del colore nuovo
    La, Ld = float(np.clip(a_[0], 8, 96)), float(np.clip(Ld, 6, 95))
    L2 = np.where(L <= Ld, L * La / Ld, La + (L - Ld) * (100 - La) / (100 - Ld))
    quanto = (quanto * _liscio(soggetto, 0.15, 0.6)).astype(np.float32)
    k = np.asarray(Image.fromarray((quanto * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.7)), np.float32)[..., None] / 255
    nuovo = _rgb(np.stack([L2, C2 * np.cos(H2), C2 * np.sin(H2)], -1).astype(np.float32)) * 255
    return np.clip(foto * (1 - k) + nuovo * k + 0.5, 0, 255).astype(np.uint8), k[..., 0]


# --- Le maschere --------------------------------------------------------------------------------------------------------
def _dal_motore(percorso: str, dati: dict, attesa: int = 600):
    """Una domanda al programma della scheda video. RuntimeError se non risponde bene."""
    async def chiedi():
        async with httpx.AsyncClient(timeout=attesa) as c:
            r = await c.post(f"http://127.0.0.1:{config.VOCE_LOCALE_PORTA}{percorso}", json=dati)
        if r.status_code != 200:
            raise RuntimeError(f"{percorso} {r.status_code}: {r.text[:160]}")
        return r.content
    return chiedi()


async def motore_pronto() -> dict:
    """Che cosa sa fare la scheda video di questo computer adesso ({} se non c'è)."""
    if not voce.locale_installata():
        return {}
    await asyncio.to_thread(voce.avvia_locale)
    return (await voce.stato_locale() or {}) if await voce.server_locale_pronto(40) else {}


def _allargata(m: np.ndarray, quanto: int) -> np.ndarray:
    """La maschera un po' più grande, con il bordo morbido (in piccolo: su un'immagine grande ci metterebbe secondi)."""
    i = Image.fromarray((np.clip(m, 0, 1) * 255).astype(np.uint8))
    s = max(1, max(i.size) // 640)
    p = i.resize((i.width // s + 1, i.height // s + 1), Image.BILINEAR).filter(ImageFilter.MaxFilter(max(3, quanto // s * 2 | 1)))
    return np.asarray(p.filter(ImageFilter.GaussianBlur(1.2)).resize(i.size, Image.BILINEAR), np.float32) / 255


def _per_isole(sicuro: np.ndarray, parenti: np.ndarray, minimo: float = 0.22, grande: float = 0.0) -> np.ndarray:
    """Dove `sicuro` vale davvero: una sella di cuoio ha qualche macchia dello stesso rosso del telaio, ma guardata intera è di un
    altro materiale. Si ragiona per pezzi staccati (in piccolo): sotto `minimo` di parte sicura, quel pezzo non si tocca. grande: né
    quelli più piccoli di così, rispetto al maggiore."""
    alto, largo = sicuro.shape
    s = max(1, round(max(alto, largo) / 720))
    p = lambda m, come: np.asarray(Image.fromarray((np.clip(m, 0, 1) * 255).astype(np.uint8)).resize((largo // s + 1, alto // s + 1), come), np.float32) / 255  # noqa: E731
    pieni, certi = p(parenti, Image.BOX) > 0.45, p(sicuro, Image.BOX)
    w, piatti, tiene, visti = pieni.shape[1], pieni.ravel().tolist(), np.zeros(pieni.size, np.float32), bytearray(pieni.size)
    c, buone = certi.ravel(), []
    for via in np.flatnonzero(pieni.ravel()).tolist():
        if visti[via]:
            continue
        visti[via], coda, isola = 1, [via], [via]
        while coda:
            k = coda.pop()
            for n in (k - 1, k + 1, k - w, k + w):
                if 0 <= n < len(piatti) and piatti[n] and not visti[n]:
                    visti[n] = 1
                    coda.append(n)
                    isola.append(n)
        if float(c[isola].mean()) >= minimo:
            buone.append(isola)
    for isola in buone:
        if len(isola) >= grande * max(map(len, buone)):
            tiene[isola] = 1
    larga = Image.fromarray((tiene.reshape(pieni.shape) * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))
    return np.asarray(larga.resize((largo, alto), Image.BILINEAR), np.float32) / 255


def _chiusa(m: np.ndarray, quanto: float) -> np.ndarray:
    """La maschera con riempiti tutti i buchi, e le insenature più strette di `quanto` pixel."""
    i = Image.fromarray((np.clip(m, 0, 1) * 255).astype(np.uint8))
    s = max(1, max(i.size) / 360)
    p = i.resize((max(8, round(i.width / s)), max(8, round(i.height / s))), Image.BOX)
    r = max(3, min(41, round(quanto / s) | 1))
    bordo = Image.new("L", (p.width + 2 * r, p.height + 2 * r), 0)
    bordo.paste(p, (r, r))
    p = bordo.filter(ImageFilter.MaxFilter(r)).filter(ImageFilter.MinFilter(r)).crop((r, r, r + p.width, r + p.height))
    chiusa = Image.new("L", (p.width + 2, p.height + 2), 0)
    chiusa.paste(p.point(lambda v: 255 if v > 90 else 0), (1, 1))
    ImageDraw.floodfill(chiusa, (0, 0), 128)  # quello che si raggiunge da fuori; il resto è dentro
    dentro = chiusa.point(lambda v: 0 if v == 128 else 255).crop((1, 1, p.width + 1, p.height + 1))
    return np.asarray(dentro.filter(ImageFilter.GaussianBlur(0.8)).resize(i.size, Image.BILINEAR), np.float32) / 255


def _scatola(misura: tuple[int, int], riquadro: list[float], tondo: bool = False, aria: float = 0.0) -> np.ndarray:
    l, a = misura
    x0, y0, x1, y1 = riquadro
    dx, dy = (x1 - x0) * aria * l, (y1 - y0) * aria * a
    i = Image.new("L", misura, 0)
    lati = [x0 * l - dx, y0 * a - dy, x1 * l + dx, y1 * a + dy]
    ImageDraw.Draw(i).rounded_rectangle(lati, radius=min(lati[2] - lati[0], lati[3] - lati[1]) * (0.35 if tondo else 0.12), fill=255)
    return np.asarray(i, np.float32) / 255


async def soggetto_in(immagine: Path, riquadro: list[float] | None) -> np.ndarray | None:
    """Dov'è la cosa (0..1), ritagliata sul suo contorno. None se qui non si può."""
    try:
        png = await _dal_motore("/maschera", {"immagine": str(immagine), "riquadro": riquadro}, 180)
        return np.asarray(Image.open(io.BytesIO(png)).convert("L"), np.float32) / 255
    except Exception as e:  # noqa: BLE001
        log.info("Ritocco: contorno non trovato (%s)", str(e)[:160] or type(e).__name__)
        return None


def _attraversa(davanti: np.ndarray, riquadro: list[float]) -> bool:
    """Il soggetto della foto taglia il riquadro della cosa da cambiare e sta in gran parte fuori: allora le sta davanti, non è lei."""
    alto, largo = davanti.shape
    x0, y0, x1, y1 = (round(v * q) for v, q in zip(riquadro, (largo, alto, largo, alto)))
    pieno = davanti > 0.5
    dentro, tutto = float(pieno[y0:y1, x0:x1].sum()), float(pieno.sum())
    if tutto < 0.01 * pieno.size or dentro < 0.03 * (y1 - y0) * (x1 - x0) or dentro > 0.5 * tutto:
        return False
    g = max(2, round(0.02 * max(y1 - y0, x1 - x0)))  # un filo fuori dal riquadro, dove l'immagine continua
    lati = [pieno[max(0, y0 - g), x0:x1] if y0 > g else None, pieno[min(alto - 1, y1 + g), x0:x1] if y1 < alto - g else None,
            pieno[y0:y1, max(0, x0 - g)] if x0 > g else None, pieno[y0:y1, min(largo - 1, x1 + g)] if x1 < largo - g else None]
    return max((float(q.mean()) for q in lati if q is not None and q.size), default=0) > 0.2


def _dietro(davanti: np.ndarray | None, misura: tuple[int, int], piano: dict, aria: float = 0.02) -> np.ndarray:
    """La zona di una cosa che sta dietro a un'altra: il suo riquadro, senza quello che ha davanti (la porta, non la bicicletta)."""
    if davanti is None or float((davanti > 0.5).mean()) > 0.9:
        raise RuntimeError("non distinguo quello che c'è davanti")
    return _scatola(misura, piano["riquadro"], aria=aria) * np.clip((1 - davanti) * 1.7, 0, 1)


def _posto_per(riquadro: list[float]) -> list[float]:
    """Il riquadro di una cosa da aggiungere, con spazio attorno: disegnata a filo esce tagliata, e quello che avanza torna com'era."""
    x0, y0, x1, y1 = riquadro
    l, a = x1 - x0, y1 - y0
    return [max(0.0, x0 - l * 0.2), max(0.0, y0 - a * 0.14), min(1.0, x1 + l * 0.2), min(1.0, y1 + a * 0.08)]


LONTANO = 0.42  # fin dove si cerca un posto libero (parte della larghezza della foto)


def _piu_libero(riquadro: list[float], davanti: np.ndarray) -> list[float]:
    """Lo stesso posto spostato di lato quanto basta perché la cosa nuova si veda: dietro alla ruota di una bici il gatto non aveva il muso."""
    alto, largo = davanti.shape
    x0, y0, x1, y1 = riquadro
    l, pieno = x1 - x0, davanti > 0.5

    def coperto(s):  # con la sua aria: a filo di una ruota ne uscirebbe tagliata
        su, sx = round(y0 * alto), max(0, round((x0 + (s - 0.15) * l) * largo))
        return float(pieno[su:max(su + 1, round(y1 * alto)), sx:max(sx + 1, round((x1 + (s + 0.15) * l) * largo))].mean())

    qui, passo = coperto(0), 0.02 / l
    passi = [k * passo for k in range(-round(LONTANO / 0.02), round(LONTANO / 0.02) + 1) if x0 + k * 0.02 >= 0 and x1 + k * 0.02 <= 1]
    costo = lambda s: coperto(s) + 0.5 * abs(s) * l  # noqa: E731 - più vicino a dove l'ha chiesto, a parità di spazio
    s = min(passi, key=costo, default=0)
    return riquadro if qui < 0.2 or qui - costo(s) < 0.06 else [x0 + s * l, y0, x1 + s * l, y1]


def _senza_toccare(posto: list[float], davanti: np.ndarray, minimo: float) -> list[float]:
    """Il posto ristretto ai lati finché non tocca quello che c'è già in primo piano, se resta largo almeno `minimo`: a ridosso di
    una ruota la cosa nuova esce tagliata o schiacciata."""
    alto, largo = davanti.shape
    sx, dx = round(posto[0] * largo), round(posto[2] * largo)
    piene = (davanti[round(posto[1] * alto):round(posto[3] * alto), sx:dx] > 0.5).mean(0) > 0.02
    if not piene.any():
        return posto
    # il tratto libero più lungo
    bordi = np.flatnonzero(np.diff(np.concatenate([[1], piene.astype(np.int8), [1]])))
    da, a = max(zip(bordi[::2], bordi[1::2]), key=lambda t: t[1] - t[0], default=(0, 0))
    aria = 0.012 * largo
    nuovo = [posto[0] if da == 0 else (sx + da + aria) / largo, posto[1], posto[2] if a >= dx - sx else (sx + a - aria) / largo, posto[3]]
    return nuovo if nuovo[2] - nuovo[0] >= minimo else posto


def _tela_larga(foto: np.ndarray, zona: np.ndarray, posto: list[float]) -> tuple[np.ndarray, np.ndarray, int, int]:
    """La foto e la zona con della tela in più dove il posto è vicino al bordo. Il modello mette la cosa al centro di quello che
    guarda: a ridosso del bordo il centro cadeva altrove, e la cosa usciva tagliata. In basso la zona continua fuori: le zampe
    finiscono sotto l'inquadratura, come in una foto vera. Torna anche di quanto è spostata (da sinistra, dall'alto)."""
    alto, largo = zona.shape
    x0, y0, x1, y1 = posto[0] * largo, posto[1] * alto, posto[2] * largo, posto[3] * alto
    lato, minimo = max(x1 - x0, y1 - y0), max(448, 0.34 * max(alto, largo))
    ax, ay = max(0.5 * lato, (minimo - (x1 - x0)) / 2 + 8), max(0.5 * lato, (minimo - (y1 - y0)) / 2 + 8)
    sx, dx, su, giu = (int(max(0, round(v))) for v in (ax - x0, ax - (largo - x1), ay - y0, ay - (alto - y1)))
    if not (sx or dx or su or giu):
        return foto, zona, 0, 0
    tela = np.pad(foto, ((su, giu), (sx, dx), (0, 0)), "edge")
    larga = np.pad(zona, ((su, giu), (sx, dx)))
    if posto[3] >= 1 and giu:
        fuori = min(giu, round(0.12 * (y1 - y0)))
        larga[su + alto:su + alto + fuori, sx:sx + largo] = zona[-1]
    return tela, larga, sx, su


def _riempi(img: np.ndarray, tiene: np.ndarray) -> np.ndarray:
    """L'immagine con i buchi (tiene = 0) riempiti dai colori che hanno attorno, dal vicino al lontano."""
    if min(tiene.shape) < 4 or tiene.min() > 0.98:
        return img
    a, l = tiene.shape
    p, q = np.pad(img * tiene[..., None], ((0, a % 2), (0, l % 2), (0, 0)), "edge"), np.pad(tiene, ((0, a % 2), (0, l % 2)), "edge")
    somma = lambda x: x[::2, ::2] + x[1::2, ::2] + x[::2, 1::2] + x[1::2, 1::2]  # noqa: E731
    pesi = somma(q)
    piccola = _riempi(somma(p) / np.maximum(pesi, 1e-4)[..., None], np.minimum(pesi, 1))
    grande = np.asarray(Image.fromarray(np.clip(piccola, 0, 255).astype(np.uint8)).resize((q.shape[1], q.shape[0]), Image.BILINEAR), np.float32)[:a, :l]
    return img * tiene[..., None] + grande * (1 - tiene[..., None])


def _solo_il_nuovo(foto: np.ndarray, nuova: np.ndarray, oggetto: np.ndarray, zona: np.ndarray, davanti: np.ndarray | None) -> tuple[np.ndarray, np.ndarray] | None:
    """La foto di prima con sopra solo la cosa aggiunta e la sua ombra. Il modello ridisegna tutta la zona (la ruota lì accanto, il
    muro): quello che non è la cosa nuova torna com'era, pixel per pixel. Torna anche dov'è la cosa; None se non si distingue."""
    a, b = foto.astype(np.float32), nuova.astype(np.float32)
    lato = max(zona.shape)
    # in piccolo e sfumate: contano le macchie, non la grana né un filo spostato di un pixel
    def sfuma(x, quanto):
        i = Image.fromarray(np.clip(x, 0, 255).astype(np.uint8))
        s = max(1, round(quanto / 2))
        p = i.resize((max(1, i.width // s), max(1, i.height // s)), Image.BOX).filter(ImageFilter.GaussianBlur(quanto / s))
        return np.asarray(p.resize(i.size, Image.BILINEAR), np.float32)
    fine = max(1.0, lato / 640)
    diverso = np.abs(sfuma(b, fine) - sfuma(a, fine)).max(2)
    if davanti is not None:
        oggetto = oggetto * np.clip(1.6 - 1.6 * davanti, 0, 1)
    lei = (oggetto > 0.45) & (zona > 0.3)
    # quello che è cambiato davvero tanto è di sicuro la cosa nuova, anche se il ritaglio l'ha presa per sfondo
    largo = lato / 260
    tanto = (np.abs(sfuma(b, largo) - sfuma(a, largo)).max(2) > 42) & (zona > 0.6)
    if davanti is not None:
        tanto &= davanti < 0.3
    if 0.02 < tanto.sum() / max((zona > 0.3).sum(), 1) < 0.6 and (tanto & lei).sum() < 0.25 * tanto.sum():
        lei = _allargata(tanto, 2) > 0.4
        oggetto = np.maximum(oggetto * 0, lei)
    cambiata = lei & (diverso > 13)
    if cambiata.sum() < 0.02 * max((zona > 0.3).sum(), 1):
        return None
    ys, xs = np.nonzero(cambiata)
    grandezza = float(max(np.ptp(ys), np.ptp(xs), 8))
    piena = _chiusa(cambiata.astype(np.float32), 0.09 * grandezza) * lei  # il pelo bianco sul muro bianco: diverso no, ma è lei
    piena = _per_isole(cambiata.astype(np.float32), piena, 0.3, 0.12)
    m = np.minimum(_allargata((piena > 0.4) * np.clip(oggetto * 1.5, 0, 1), max(1, round(lato / 1000))), np.clip(zona * 2, 0, 1))
    if davanti is not None:
        m = m * np.clip(1.6 - 1.6 * davanti, 0, 1)
    if (m > 0.5).sum() < 0.015 * max((zona > 0.3).sum(), 1):
        return None
    # l'ombra: quanto si è scurito lì vicino, senza portarsi dietro il muro ridisegnato
    largo = max(2.0, grandezza * 0.025)
    luce = lambda x: sfuma(x @ np.array([0.299, 0.587, 0.114], np.float32), largo)  # noqa: E731
    libero = 1 - np.clip(sfuma(np.maximum(m, 0 if davanti is None else davanti) * 255, 1.0) / 255 * 1.2, 0, 1)  # sopra di lei non conta
    scuro = np.clip(1 - (luce(b) + 2) / (luce(a) + 2), 0, 0.75) * libero
    scuro = scuro * _liscio(scuro, 0.05, 0.14)
    vicino = sfuma(_allargata(m, max(3, round(grandezza * 0.16))) * 255, grandezza * 0.07) / 255
    ombra = sfuma(scuro * vicino * 255, largo * 0.5) / 255
    if davanti is not None:
        ombra = ombra * np.clip(1 - 1.6 * davanti, 0, 1)
    k = m[..., None]
    return np.clip(a * (1 - ombra[..., None]) * (1 - k) + b * k + 0.5, 0, 255).astype(np.uint8), m


def _terreno_cambiato(foto: np.ndarray, nuova: np.ndarray, m: np.ndarray, zona: np.ndarray, davanti: np.ndarray | None) -> float:
    """Quanta parte del terreno attorno alla base della cosa nuova è diventata un'altra (0..1): se il modello ha inventato un
    gradino, rimettendo il muro di prima la cosa resta per aria."""
    ys, xs = np.nonzero(m > 0.5)
    if not len(ys):
        return 0.0
    base, alta, sx, dx = ys.max(), max(int(np.ptp(ys)), 8), xs.min(), xs.max()
    l = dx - sx + 1
    qui = np.zeros(m.shape, bool)
    qui[max(0, int(base - 0.15 * alta)):, max(0, int(sx - 0.6 * l)):int(dx + 0.6 * l)] = True
    qui &= (zona > 0.6) & (_allargata(m, max(3, round(0.05 * alta))) < 0.1)
    if davanti is not None:
        qui &= davanti < 0.3
    if qui.sum() < 0.05 * max((zona > 0.3).sum(), 1):  # troppo poco per dirlo
        return 0.0
    sfuma = lambda x: np.asarray(Image.fromarray(x).filter(ImageFilter.GaussianBlur(max(1, max(m.shape) / 260))), np.float32)  # noqa: E731
    a, b = sfuma(foto), sfuma(nuova)
    altro = (np.abs(b - a).max(2) > 20) & qui
    if not altro.any():
        return 0.0
    quanto = (b + 4) / (a + 4)  # un'ombra scurisce tutti i colori allo stesso modo, e non aggiunge trama
    grana = lambda x, y: float(np.median(np.abs(x.astype(np.float32) - y).mean(2)[altro]))  # noqa: E731
    if grana(nuova, b) < 1.5 * grana(foto, a) + 1.2:
        altro &= np.ptp(quanto, axis=2) > 0.07
    return float(altro.sum() / qui.sum())


def _tagliata(m: np.ndarray, posto: list[float]) -> tuple[float, float, float]:
    """Quanto la cosa nuova è tagliata dritta a sinistra, a destra e in alto del suo posto (0..1 della sua misura)."""
    alto, largo = m.shape
    pieno = m > 0.5
    altezza, larghezza = max(int(pieno.any(1).sum()), 1), max(int(pieno.any(0).sum()), 1)
    f = max(3, largo // 160)
    x0, x1 = round(posto[0] * largo), round(posto[2] * largo)
    lato = lambda da, a: float(pieno[:, max(0, da):max(1, a)].all(1).sum()) / altezza  # noqa: E731
    y0 = round(posto[1] * alto)
    return ((lato(x0 + 1, x0 + f) if x0 > 2 else 0.0), (lato(x1 - f, x1 - 1) if x1 < largo - 2 else 0.0),
            float(pieno[y0 + 1:y0 + f].all(0).sum()) / larghezza if y0 > 2 else 0.0)


async def _aggiungi(immagine: Path, foto: np.ndarray, piano: dict, destinazione: Path, seme: int, appoggia) -> None:
    """Mette una cosa nuova lasciando identico tutto il resto."""
    misura, davanti = (foto.shape[1], foto.shape[0]), None
    if not piano.get("davanti"):  # sta di fianco o più in là: quello che c'è in primo piano le passa davanti
        davanti = await soggetto_in(immagine, None)
        if davanti is not None:
            if not piano.get("dietro"):
                piano = {**piano, "riquadro": _piu_libero(piano["riquadro"], davanti)}
            dentro = float((davanti > 0.5)[_scatola(misura, _posto_per(piano["riquadro"])) > 0.5].mean())
            if not 0.01 < dentro < (0.8 if piano.get("dietro") else 0.55):  # niente lì davanti; o non c'è un buco, e allora ci sta sopra
                davanti = None
    x0, y0, x1, y1 = piano["riquadro"]
    grande = max((x1 - x0) * misura[0] * (y1 - y0) * misura[1], 1)
    meglio, posto = None, _posto_per(piano["riquadro"])
    if davanti is not None and not piano.get("dietro"):
        posto = _senza_toccare(posto, davanti, 0.75 * (x1 - x0))
    testo = (piano["dopo"] or piano["intera"]).rstrip(". ") + f". Wide shot from a few meters away: the {piano['cosa'] or 'new thing'} is whole, not cropped and small in the picture, with a lot of empty space all around it."
    for giro in range(2):
        zona = _scatola(misura, [v - 0.2 if v <= 0 else v + 0.2 if v >= 1 else v for v in posto])  # niente angoli tondi sul bordo della foto
        if davanti is not None:
            zona = zona * np.clip((1 - davanti) * 1.7, 0, 1)
            if not piano.get("dietro"):  # solo lo spazio libero tutto intero: tra i raggi di una ruota ne spunterebbero dei pezzi
                libera = (zona > 0.5).astype(np.float32)
                zona = zona * _per_isole(libera, libera, 0.0, 0.35)
        tela, larga, sx, su = await asyncio.to_thread(_tela_larga, foto, zona, posto)
        jpeg = await _dal_motore("/ritocca", {
            "immagine": str(immagine) if tela is foto else appoggia("tela", Image.fromarray(tela)),
            "maschera": appoggia("zona", Image.fromarray((np.clip(larga, 0, 1) * 255).astype(np.uint8))),
            "descrizione": testo, "seme": seme + giro})
        with Image.open(io.BytesIO(jpeg)) as i:
            nuova = np.asarray(i.convert("RGB").crop((sx, su, sx + misura[0], su + misura[1])))
        Image.fromarray(nuova).save(destinazione, "JPEG", quality=95, subsampling=0)
        guarda = destinazione
        if davanti is not None:  # il ritaglio si guarda senza la cosa davanti, se no prende quella
            guarda = Path(appoggia("sola", Image.fromarray(np.clip(await asyncio.to_thread(_riempi, nuova.astype(np.float32), np.clip(1 - 1.8 * davanti, 0, 1)), 0, 255).astype(np.uint8))))
        oggetto = await soggetto_in(guarda, posto)
        esito = await asyncio.to_thread(_solo_il_nuovo, foto, nuova, oggetto, zona, davanti) if oggetto is not None else None
        if esito is None:
            log.info("Ritocco: non distinguo la cosa aggiunta, tengo tutta la zona")
            if meglio is None:
                return
            break
        taglio = _tagliata(esito[1], posto)
        vista = float((esito[1] > 0.5).sum()) / grande  # quanta se ne vede, rispetto al posto pensato
        terreno = await asyncio.to_thread(_terreno_cambiato, foto, nuova, esito[1], zona, davanti)
        voto = min(1.0, vista / 0.3) - max(taglio) - terreno
        if meglio is None or voto > meglio[0]:  # col terreno rifatto si tiene la zona com'è uscita: almeno poggia su qualcosa
            meglio = voto, nuova if terreno > 0.5 else esito[0]
        bene = vista > 0.12 and terreno < 0.5
        if bene and max(taglio) < 0.12:
            break
        log.info("Ritocco: «%s» da rifare: tagliata %.2f, se ne vede %.2f, terreno cambiato %.2f", piano["cosa"], max(taglio), vista, terreno)
        l = posto[2] - posto[0]
        posto = [max(0.0, posto[0] - 0.35 * l * (taglio[0] >= 0.12)), max(0.0, posto[1] - 0.25 * (posto[3] - posto[1]) * (taglio[2] >= 0.12)), min(1.0, posto[2] + 0.35 * l * (taglio[1] >= 0.12)), posto[3]]
    Image.fromarray(meglio[1]).save(destinazione, "JPEG", quality=95, subsampling=0)


async def _zona_da_cambiare(immagine: Path, misura: tuple[int, int], piano: dict) -> np.ndarray:
    """La maschera di quello che va ridisegnato."""
    tipo, lato = piano["tipo"], max(misura)
    if tipo == "sfondo":
        m = await soggetto_in(immagine, piano["riquadro"])
        if m is None or not 0.01 < float((m > 0.5).mean()) < 0.97:
            raise RuntimeError("non distinguo il soggetto dallo sfondo")
        return np.clip((1 - m) * 1.7, 0, 1)  # sul bordo c'è un filo del vecchio sfondo: va via con lui
    davanti = await soggetto_in(immagine, None)
    if piano.get("dietro") or davanti is not None and not piano.get("davanti") and _attraversa(davanti, piano["riquadro"]):
        return _dietro(davanti, misura, piano)
    scatola = _scatola(misura, piano["riquadro"], aria=0.06)
    x0, y0, x1, y1 = piano["riquadro"]
    m = await soggetto_in(immagine, piano["riquadro"])
    vicino = _scatola(misura, piano["riquadro"], aria=0.1)
    if m is not None:
        m = m * vicino
        pieno = float((m > 0.5).sum()) / max(float((scatola > 0.5).sum()), 1)
        if tipo == "togli" and pieno > 0.1:  # anche i vuoti in mezzo (i raggi di una ruota): restavano appesi al muro
            m = np.maximum(m, _chiusa(m, 0.14 * max((x1 - x0) * misura[0], (y1 - y0) * misura[1])))
        if pieno > 0.1:  # il contorno vero, un po' largo: la cosa nuova può avere un'altra forma, e quella tolta ha un'ombra
            larga = _allargata(m, int(lato * (0.022 if tipo == "togli" else 0.03)))
            return np.maximum(larga, _scatola(misura, piano["riquadro"], aria=-0.04) if tipo == "cambia" and pieno > 0.55 else 0)
    return scatola


# --- Il ritocco ---------------------------------------------------------------------------------------------------------
async def ritocca(immagine: Path, piano: dict, destinazione: Path, seme: int = 0) -> bool:
    """Scrive in `destinazione` l'immagine cambiata. False se qui non si può (si fa come prima, tutta l'immagine)."""
    if piano["tipo"] == "tutto":
        return False
    inizio, motore = time.time(), await motore_pronto()
    zone = bool(motore.get("zone")) and bool(motore.get("z_image"))
    if piano["tipo"] != "colore" and not zone:
        return False
    seme = seme or random.randint(1, 2**31 - 1)
    with Image.open(immagine) as i:
        foto = np.asarray(i.convert("RGB"))
    misura = (foto.shape[1], foto.shape[0])
    provvisori = []

    def appoggia(nome: str, img: Image.Image) -> str:
        f = destinazione.with_name(f"{destinazione.stem}_{nome}.png")
        provvisori.append(f)
        img.save(f, compress_level=1)  # serve un momento solo: conta fare in fretta
        return str(f)

    try:
        async with giochi_attivi.Lavoro():
            if piano["tipo"] == "colore":
                m = await soggetto_in(immagine, piano["riquadro"]) if motore.get("zone") else None
                scatola = _scatola(misura, piano["riquadro"], aria=0.03)
                contorno = _allargata(m, max(3, max(misura) // 160)) * scatola if m is not None else scatola
                nuova, dove = await asyncio.to_thread(tingi, foto, contorno, piano["da"], piano["a"])
                if m is not None:  # il ritaglio ha preso un'altra cosa? Quel colore è quasi tutto fuori, nel resto del riquadro
                    tutta, ovunque = await asyncio.to_thread(tingi, foto, scatola, piano["da"], piano["a"])
                    if float((dove > 0.4).sum()) < 0.5 * float((ovunque > 0.4).sum()):
                        nuova, dove = tutta, ovunque
                if float((dove > 0.4).sum()) < max(80, 0.002 * float((scatola > 0.5).sum())):
                    if not zone:
                        return False
                    piano = {**piano, "tipo": "cambia", "dopo": piano["dopo"] or piano["intera"]}
                else:
                    Image.fromarray(nuova).save(destinazione, "JPEG", quality=95, subsampling=0)
                    log.info("Ritocco: colore di «%s» da %s a %s in %.1f s", piano["cosa"], piano["da"], piano["a"], time.time() - inizio)
                    return True
            if piano["tipo"] == "aggiungi":
                await _aggiungi(immagine, foto, piano, destinazione, seme, appoggia)
                log.info("Ritocco: aggiunta «%s» in %.0f s", piano["cosa"], time.time() - inizio)
                return True
            zona = await _zona_da_cambiare(immagine, misura, piano)
            jpeg = await _dal_motore("/ritocca", {
                "immagine": str(immagine), "maschera": appoggia("zona", Image.fromarray((np.clip(zona, 0, 1) * 255).astype(np.uint8))),
                "descrizione": piano["dopo"] or piano["intera"],  # solo quello che va nella zona: nominando il soggetto ne nasce un altro
                "seme": seme, "svuota": piano["tipo"] == "togli", "sfondo": piano["tipo"] == "sfondo"})
        destinazione.write_bytes(jpeg)
        with Image.open(destinazione) as i:
            i.load()
        log.info("Ritocco: %s «%s» in %.0f s", piano["tipo"], piano["cosa"], time.time() - inizio)
        return True
    finally:
        for f in provvisori:
            f.unlink(missing_ok=True)


# --- Senza sfondo -------------------------------------------------------------------------------------------------------
def _bianco_attorno(foto: np.ndarray) -> np.ndarray | None:
    """Senza scheda video: se lo sfondo è una tinta unita si toglie partendo dai bordi. None se non lo è."""
    piccola = Image.fromarray(foto).resize((min(420, foto.shape[1]), max(8, round(min(420, foto.shape[1]) * foto.shape[0] / foto.shape[1]))), Image.BILINEAR)
    a = np.asarray(piccola, np.float32)
    bordo = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
    tinta = np.median(bordo, axis=0)
    if np.abs(bordo - tinta).max(1).mean() > 14:
        return None
    vicino = np.abs(a - tinta).max(2) < 26
    fuori = np.zeros_like(vicino)
    fuori[0], fuori[-1], fuori[:, 0], fuori[:, -1] = vicino[0], vicino[-1], vicino[:, 0], vicino[:, -1]
    while True:
        largo = fuori.copy()
        largo[1:] |= fuori[:-1]; largo[:-1] |= fuori[1:]; largo[:, 1:] |= fuori[:, :-1]; largo[:, :-1] |= fuori[:, 1:]  # noqa: E702
        largo &= vicino
        if (largo == fuori).all():
            break
        fuori = largo
    m = Image.fromarray(((~fuori) * 255).astype(np.uint8)).resize((foto.shape[1], foto.shape[0]), Image.BICUBIC).filter(ImageFilter.GaussianBlur(1))
    return np.asarray(m, np.float32) / 255


async def senza_sfondo(immagine: Path, destinazione: Path) -> Path:
    """Il soggetto da solo, su fondo trasparente (PNG), tagliato vicino ai suoi bordi: per un adesivo, un logo, un volantino."""
    with Image.open(immagine) as i:
        from PIL import ImageOps

        foto = np.asarray(ImageOps.exif_transpose(i).convert("RGB"))
    motore = await motore_pronto()
    m = None
    if motore.get("zone"):
        async with giochi_attivi.Lavoro():
            m = await soggetto_in(immagine, None)
    if m is not None and m.shape != foto.shape[:2]:
        m = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).resize((foto.shape[1], foto.shape[0]), Image.BICUBIC), np.float32) / 255
    if m is None:
        m = await asyncio.to_thread(_bianco_attorno, foto)
    if m is None:
        raise RuntimeError("su questo computer riesco a togliere solo gli sfondi di una tinta unita: per gli altri serve il programma della scheda video")
    m = np.clip((m - 0.25) / 0.6, 0, 1)
    if not 0.004 < float((m > 0.5).mean()) < 0.995:
        raise RuntimeError("non distinguo il soggetto dallo sfondo")

    def scrivi():
        # sul bordo resta un filo del vecchio sfondo: lì il colore si prende da appena dentro
        pieno = (m > 0.96)[..., None].astype(np.float32)
        sfuma = lambda x: np.stack([np.asarray(Image.fromarray(np.clip(x[..., k], 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(3)), np.float32) for k in range(x.shape[2])], -1)  # noqa: E731
        peso = sfuma(np.repeat(pieno * 255, 1, 2)) / 255
        dentro = np.where(peso > 0.03, sfuma(foto * pieno) / np.maximum(peso, 0.03), foto)
        k = np.clip((m[..., None] - 0.7) / 0.28, 0, 1)
        colore = foto * k + np.clip(dentro, 0, 255) * (1 - k)
        righe, colonne = np.flatnonzero((m > 0.1).any(1)), np.flatnonzero((m > 0.1).any(0))
        aria = max(4, int(max(foto.shape[:2]) * 0.02))
        y0, y1, x0, x1 = max(0, righe[0] - aria), righe[-1] + aria, max(0, colonne[0] - aria), colonne[-1] + aria
        Image.fromarray(np.dstack([colore, m * 255]).clip(0, 255).astype(np.uint8)[y0:y1, x0:x1], "RGBA").save(destinazione)
    await asyncio.to_thread(scrivi)
    return destinazione
