"""Prima di creare un modello 3D di una cosa che esiste già (un personaggio, un oggetto famoso, un prodotto).

Prima si cerca se esiste già online, gratis; se no si trovano immagini di riferimento della cosa vera (meglio di
una descrizione a parole).

1. Modelli gratuiti già fatti: Printables e MakerWorld si lasciano interrogare senza account (Thingiverse e
   Sketchfab bloccano i programmi). Solo quelli gratis (niente premium, prezzo o punti) e non per adulti. Per
   scaricarli si apre la pagina nel browser: lì basta un clic (MakerWorld chiede l'accesso con l'account Bambu).
2. Se non ce ne sono: immagini VERE della cosa (ricerca immagini DuckDuckGo/Bing, libreria ddgs). La «vista» di
   Morgana sceglie quella più adatta a diventare 3D: proprio quella cosa, intera, un soggetto solo, sfondo pulito
   (le foto di statuine e i render 3D ufficiali sono le migliori). Il modello 3D si fa da quella, non da un disegno
   inventato partendo da una descrizione.
"""
import asyncio
import base64
import io
import logging
import math
import re
import time
from pathlib import Path

import httpx

from . import config, llm

log = logging.getLogger("morgana.modelli_online")
INTESTAZIONI = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                              "Chrome/124.0 Safari/537.36", "Accept": "application/json"}
CARTELLA_RIFERIMENTI = config.GENERATI / "riferimenti"
VUOTE = {"the", "and", "for", "from", "with", "model", "models", "stl", "figure", "figurine", "statue", "print",
         "printable", "printing", "file", "files", "free", "version", "high", "detailed", "detail"}

PRINTABLES = ("query($q:String!,$n:Int){ result: searchPrints2(query:$q, limit:$n){ items { id name slug likesCount "
              "downloadCount makesCount price premium nsfw image { filePath } user { publicUsername } "
              "license { name } tags { name } } } }")


def _parole(testo: str) -> set[str]:
    return {p for p in re.findall(r"[a-z0-9]+", (testo or "").lower()) if len(p) >= 3 and p not in VUOTE}


def pertinente(cercato: str, titolo: str, etichette=()) -> bool:
    """Il modello è proprio la cosa cercata: il NOME (la prima parola che conta, es. «Morgana») nel titolo, e almeno
    due terzi delle altre parole nel titolo o nelle etichette. Così «Morgana League of Legends» non prende né la
    Morgana di Persona 5 né «Jinx - League of Legends»."""
    chiave = [p for p in re.findall(r"[a-z0-9]+", (cercato or "").lower()) if len(p) >= 3 and p not in VUOTE]
    if not chiave:
        return False

    def c_e(parola: str, parole: set[str]) -> bool:  # anche al plurale o con un'altra desinenza
        return any(t.startswith(parola[:5]) or parola.startswith(t[:5]) for t in parole)

    nel_titolo, ovunque = _parole(titolo), _parole(titolo + " " + " ".join(etichette))
    if not c_e(chiave[0], nel_titolo):
        return False
    return sum(c_e(p, ovunque) for p in chiave) >= max(1, math.ceil(len(chiave) * 2 / 3))


async def _printables(c: httpx.AsyncClient, cosa: str, quanti: int) -> list[dict]:
    r = await c.post("https://api.printables.com/graphql/", json={"query": PRINTABLES, "variables": {"q": cosa,
                                                                                                    "n": quanti}},
                     headers={**INTESTAZIONI, "Content-Type": "application/json"})
    r.raise_for_status()
    trovati = []
    for m in (((r.json().get("data") or {}).get("result") or {}).get("items") or []):
        if m.get("premium") or m.get("price") or m.get("nsfw"):
            continue  # a pagamento o per adulti
        etichette = [t.get("name", "") for t in (m.get("tags") or [])]
        if not pertinente(cosa, m.get("name", ""), etichette):
            continue
        immagine = (m.get("image") or {}).get("filePath")
        trovati.append({"sito": "Printables", "titolo": m.get("name", ""),
                        "url": f"https://www.printables.com/model/{m['id']}-{m.get('slug', '')}",
                        "immagine": f"https://media.printables.com/{immagine}" if immagine else "",
                        "mi_piace": int(m.get("likesCount") or 0), "scaricati": int(m.get("downloadCount") or 0),
                        "stampe": int(m.get("makesCount") or 0), "autore": (m.get("user") or {}).get("publicUsername", ""),
                        "licenza": (m.get("license") or {}).get("name", "")})
    return trovati


async def _makerworld(c: httpx.AsyncClient, cosa: str, quanti: int) -> list[dict]:
    r = await c.get("https://makerworld.com/api/v1/search-service/select/design2",
                    params={"keyword": cosa, "limit": quanti, "offset": 0}, headers=INTESTAZIONI)
    r.raise_for_status()
    trovati = []
    for m in r.json().get("hits") or []:
        if m.get("nsfw") or m.get("is_point_redeemable"):
            continue  # per adulti o «a punti»
        if not pertinente(cosa, m.get("title", ""), m.get("tags") or []):
            continue
        trovati.append({"sito": "MakerWorld", "titolo": m.get("title", ""),
                        "url": f"https://makerworld.com/it/models/{m['id']}-{m.get('slug', '')}",
                        "immagine": m.get("cover") or "", "mi_piace": int(m.get("likeCount") or 0),
                        "scaricati": int(m.get("downloadCount") or 0), "stampe": int(m.get("printCount") or 0),
                        "autore": (m.get("designCreator") or {}).get("name", ""), "licenza": m.get("license") or ""})
    return trovati


async def modelli_gratuiti(cosa: str, quanti: int = 6) -> list[dict]:
    """Modelli 3D gratuiti già fatti della cosa (nome in inglese), i più apprezzati per primi."""
    async with httpx.AsyncClient(timeout=12, follow_redirects=True) as c:
        esiti = await asyncio.gather(_printables(c, cosa, 20), _makerworld(c, cosa, 20), return_exceptions=True)
    def punti(m):
        return m["mi_piace"] + m["stampe"] * 0.5 + m["scaricati"] * 0.2

    tutti = []
    for sito, esito in zip(("Printables", "MakerWorld"), esiti):
        if isinstance(esito, Exception):
            log.info("Ricerca su %s non riuscita: %s", sito, esito)
        else:  # i migliori di ogni sito (MakerWorld ha numeri molto più alti e coprirebbe Printables)
            tutti += sorted(esito, key=punti, reverse=True)[:max(2, quanti // 2)]
    tutti.sort(key=punti, reverse=True)
    log.info("Modelli gratuiti per «%s»: %d", cosa, len(tutti))
    return tutti[:quanti]


# --- Immagini vere di riferimento ----------------------------------------------------------------------------------
SCEGLI = """Ogni riquadro numerato è un'immagine trovata su internet cercando «{cosa}». Ne devo trasformare UNA in un
modello 3D da stampare: un programma ricostruisce la forma da una sola immagine. Scegli le migliori per questo:
- mostrano proprio {cosa} (non un'altra cosa o un altro personaggio), riconoscibile;
- UN solo soggetto, intero (dalla testa ai piedi, niente pezzi tagliati fuori dall'immagine);
- di fronte o di tre quarti, sfondo CHIARO e uniforme (meglio bianco o grigio), che non tocca i bordi
  dell'immagine con nessuna parte (ali, armi, mantelli dentro l'immagine); niente scritte o loghi sopra;
- ottime le foto di statuine o modellini su sfondo bianco e i render 3D ufficiali; da evitare collage, scatole,
  sfondi scuri o pieni di cose, scene, primi piani di un pezzo solo.
Rispondi SOLO con i numeri dal migliore al peggiore, separati da virgole, al massimo 5 (es. «5, 2, 9»).
Se nessuna va bene rispondi 0."""


def bordo_pulito(immagine) -> float:
    """Quanto è uniforme la cornice dell'immagine (0-1): sfondo semplice e niente pezzi che escono dai bordi. Il
    una statua su sfondo scuro con un'ala tagliata dal bordo ha dato ali sfilacciate nel modello 3D."""
    pixel = list(immagine.convert("RGB").resize((96, 96)).getdata())
    cornice = [pixel[y * 96 + x] for y in range(96) for x in range(96) if min(x, y, 95 - x, 95 - y) < 4]
    mediana = [sorted(c[i] for c in cornice)[len(cornice) // 2] for i in range(3)]
    vicini = sum(1 for c in cornice if sum(abs(c[i] - mediana[i]) for i in range(3)) < 45)
    chiaro = sum(mediana) / 3 > 150  # sfondo chiaro: lo sfondo si toglie meglio (le ali scure non si confondono)
    return vicini / len(cornice) + (0.1 if chiaro else 0.0)


def cerca_immagini(domanda: str, quante: int = 10) -> list[dict]:
    """Le immagini trovate online (vuoto se non si riesce). I motori si provano uno alla volta: quello di prima ogni tanto rifiuta
    la domanda, e un modello senza foto vere viene molto peggio."""
    from ddgs import DDGS

    for motore in ("bing", "google", "brave", "duckduckgo"):
        try:
            trovate = DDGS(timeout=10).images(domanda, region="wt-wt", safesearch="moderate", max_results=quante, backend=motore)
        except Exception as e:  # noqa: BLE001
            log.info("Ricerca immagini «%s» su %s non riuscita: %s", domanda, motore, str(e)[:120])
            continue
        if trovate:
            return trovate
    return []


def _candidate_sync(cosa: str) -> list[dict]:
    visti, candidate = set(), []
    for domanda in (f"{cosa} statue figure", f"{cosa} full body 3d render", f"{cosa} full body"):
        for r in cerca_immagini(domanda, 10):
            larghezza, altezza = int(r.get("width") or 0), int(r.get("height") or 0)
            if not r.get("image") or r["image"] in visti or min(larghezza, altezza) < 400:
                continue
            if not 0.45 <= larghezza / max(altezza, 1) <= 1.5:  # gli sfondi panoramici non vanno bene
                continue
            visti.add(r["image"])
            candidate.append(r)
    return candidate[:12]


async def _scarica_immagine(c: httpx.AsyncClient, url: str, massimo: int = 15_000_000):
    from PIL import Image

    r = await c.get(url, headers={**INTESTAZIONI, "Accept": "image/*"})  # (c controlla l'indirizzo: rete_sicura)
    r.raise_for_status()
    if len(r.content) > massimo or not r.headers.get("content-type", "image").startswith("image"):
        raise ValueError("non è un'immagine")
    immagine = Image.open(io.BytesIO(r.content))
    immagine.load()
    return immagine


def _foglio(miniature: list) -> bytes:
    """Le miniature numerate in un foglio solo: una domanda sola alla «vista» invece di dodici."""
    from PIL import Image, ImageDraw

    lato, colonne = 256, 4
    righe = math.ceil(len(miniature) / colonne)
    foglio = Image.new("RGB", (colonne * lato, righe * lato), "white")
    disegno = ImageDraw.Draw(foglio)
    for i, m in enumerate(miniature):
        m = m.convert("RGB")
        m.thumbnail((lato - 8, lato - 8))
        x, y = (i % colonne) * lato, (i // colonne) * lato
        foglio.paste(m, (x + (lato - m.width) // 2, y + (lato - m.height) // 2))
        disegno.rectangle([x + 2, y + 2, x + 34, y + 30], fill="black")
        disegno.text((x + 9, y + 7), str(i + 1), fill="white", font_size=20)
    buffer = io.BytesIO()
    foglio.save(buffer, "JPEG", quality=85)
    return buffer.getvalue()


async def foglio_foto(cosa: str, quante: int = 8) -> bytes | None:
    """Foto vere dell'oggetto (com'è fuori, da più lati, e smontato) in un foglio solo, per chi lo deve ricostruire in 3D."""
    from PIL import Image

    from . import rete_sicura

    cosa = " ".join(re.sub(r"[_\n]+", " ", cosa or "").split())[:80]
    if not cosa:
        return None
    esiti = await asyncio.gather(*(asyncio.to_thread(cerca_immagini, d, 8) for d in
                                   (f"{cosa} product photo white background", f"{cosa} side view", f"{cosa} exploded view parts")), return_exceptions=True)
    liste = [e for e in esiti if isinstance(e, list)]
    scelte, viste = [], set()
    for giro in range(8):  # un po' di ognuna: prima le foto pulite
        for lista in liste:
            if giro < len(lista) and lista[giro].get("image") and lista[giro]["image"] not in viste:
                viste.add(lista[giro]["image"])
                scelte.append(lista[giro])
    if not scelte:
        return None
    async with rete_sicura.client(timeout=10, follow_redirects=True) as c:
        prese = await asyncio.gather(*(_scarica_immagine(c, x.get("thumbnail") or x["image"], 4_000_000) for x in scelte[:quante + 6]), return_exceptions=True)
    buone = [m.convert("RGB") for m in prese if not isinstance(m, BaseException) and min(m.size) >= 90][:quante]
    if len(buone) < 2:
        return None
    lato, colonne = 340, 4
    foglio = Image.new("RGB", (colonne * lato, math.ceil(len(buone) / colonne) * lato), "white")
    for i, m in enumerate(buone):
        k = (lato - 10) / max(m.size)
        m = m.resize((max(1, round(m.width * k)), max(1, round(m.height * k))))
        foglio.paste(m, ((i % colonne) * lato + (lato - m.width) // 2, (i // colonne) * lato + (lato - m.height) // 2))
    buffer = io.BytesIO()
    foglio.save(buffer, "JPEG", quality=84)
    log.info("Foto vere per «%s»: %d", cosa, len(buone))
    return buffer.getvalue()


async def riferimento(cosa: str) -> Path | None:
    """La miglior immagine vera della cosa per farne un modello 3D, salvata in generati/riferimenti; None se non
    se ne trova una adatta (allora il modello si fa disegnando la descrizione, come prima)."""
    candidate = await asyncio.to_thread(_candidate_sync, cosa)
    if not candidate:
        return None
    from . import rete_sicura

    async with rete_sicura.client(timeout=15, follow_redirects=True) as c:  # anche i reindirizzamenti: solo siti pubblici
        esiti = await asyncio.gather(*(_scarica_immagine(c, x.get("thumbnail") or x["image"], 3_000_000)
                                       for x in candidate), return_exceptions=True)
        buone = [(x, m) for x, m in zip(candidate, esiti) if not isinstance(m, Exception)]
        if not buone:
            return None
        foglio = base64.b64encode(_foglio([m for _, m in buone])).decode()
        messaggi = [{"role": "user", "content": [{"type": "text", "text": SCEGLI.format(cosa=cosa)},
                                                 {"type": "image_url",
                                                  "image_url": {"url": f"data:image/jpeg;base64,{foglio}"}}]}]
        try:
            # spazio abbondante: i Gemini che «ragionano» usano i token per pensare e con 30 rispondevano vuoto
            risposta, _ = await llm.chat(messaggi, visione=True, max_token=800, temperatura=0.1, attesa=30)
            testo = re.sub(r"<think>.*?</think>", "", risposta.content or "", flags=re.S)
            scelte = [int(n) for n in re.findall(r"\b\d{1,2}\b", testo)]
        except Exception as e:  # noqa: BLE001
            log.info("La vista non ha scelto il riferimento: %s", e)
            return None
        scelte = list(dict.fromkeys(n for n in scelte if 1 <= n <= len(buone)))[:5]
        # la vista dice quali sono proprio quella cosa, intere; tra queste vince la cornice più pulita (misurata),
        # a parità l'ordine della vista
        punti = {n: bordo_pulito(buone[n - 1][1]) - 0.04 * i for i, n in enumerate(scelte)}
        scelte.sort(key=lambda n: punti[n], reverse=True)
        log.info("Riferimenti per «%s»: %d candidate, scelte %s", cosa, len(buone),
                 ", ".join(f"{n} ({punti[n]:.2f})" for n in scelte) or "nessuna")
        for n in scelte:  # l'immagine intera (non la miniatura); se non si scarica, la seconda scelta
            try:
                immagine = await _scarica_immagine(c, buone[n - 1][0]["image"])
            except Exception as e:  # noqa: BLE001
                log.info("Riferimento %d non scaricato: %s", n, e)
                continue
            CARTELLA_RIFERIMENTI.mkdir(parents=True, exist_ok=True)
            nome = re.sub(r"[^a-z0-9]+", "_", cosa.lower()).strip("_")[:40] or "riferimento"
            percorso = CARTELLA_RIFERIMENTI / f"{nome}_{time.strftime('%Y%m%d_%H%M%S')}.png"
            immagine = immagine.convert("RGBA" if "A" in immagine.getbands() else "RGB")
            if max(immagine.size) > 2048:
                immagine.thumbnail((2048, 2048))
            immagine.save(percorso)
            return percorso
    return None
