"""Creatività: immagini (scheda video del PC con Z-Image-Turbo, poi Pollinations / Cloudflare), video animati e
modelli 3D (STL)."""
import os
import asyncio
import base64
import io
import logging
import random
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import quote

import httpx
import numpy as np
from PIL import Image

from . import giochi_attivi, config, llm, voce

log = logging.getLogger("morgana.creativita")
FORMATI = {"quadrato": (1024, 1024), "orizzontale": (1280, 720), "verticale": (720, 1280),
           "foto": (1200, 800), "ritratto": (896, 1120), "panorama": (1536, 656)}
FORMATI_PC = {"quadrato": (640, 640), "orizzontale": (768, 512), "verticale": (512, 768),  # misure adatte al modello locale
              "foto": (768, 512), "ritratto": (512, 640), "panorama": (896, 384)}
SENZA_FINESTRA = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


_nomi_dati: set = set()


def _nome_file(prefisso: str, estensione: str) -> Path:
    while True:  # due cose fatte nello stesso secondo non prendono lo stesso nome
        f = config.GENERATI / f"{prefisso}_{time.strftime('%Y%m%d_%H%M%S')}_{random.randint(100, 999)}.{estensione}"
        if f.name not in _nomi_dati and not f.exists():
            _nomi_dati.add(f.name)
            return f


def _slug(testo: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "_", testo).strip("_")[:40] or "modello"


# --- Immagini -----------------------------------------------------------------
# Prima di disegnare, la richiesta diventa una descrizione completa e fedele.
# Il modello di immagini non sa chi sia «Hinata di Haikyuu»: se la descrizione dice «ragazzo, capelli arancioni
# spettinati, divisa nera numero 10», lo disegna giusto.
PROMPT_FEDELE = (
    "You write prompts for an AI image generator that understands long, natural descriptions. From the user's request "
    "(often in Italian) and a draft prompt, write ONE English prompt of 80 to 200 words, in plain descriptive "
    "sentences (not a list of tags). Rules:\n"
    "1. Keep EVERY element the user asked for: subjects, how many, colors, actions, places, style, mood, framing. "
    "Nothing missing, nothing swapped.\n"
    "2. Add nothing that changes the request: no extra characters or animals, no accessories, clothes or objects "
    "the user did not mention (no glasses, hats, pets...), no different style. You may only add background, "
    "lighting, camera and detail words.\n"
    "3. Named characters, real people, places, brands or artworks: describe what they look like (gender, age, hair, "
    "eyes, clothes and their colors, distinctive marks, typical style; landmarks for places), because the generator "
    "may not know the names. Keep the name too.\n"
    "4. If no style is requested, choose the one that fits (photo, anime, illustration...).\n"
    "5. Order: first the main subject and what it is doing, then its details (faces, clothes, materials, textures), "
    "then the setting, then light, colors and atmosphere, then the shot. For photos describe it like a photographer "
    "(e.g. 85mm portrait lens, shallow depth of field, soft window light, golden hour, natural skin texture); for "
    "illustrations the medium and technique (e.g. clean cel shading, watercolor wash, detailed digital painting); for "
    "3D renders the render look (e.g. soft studio lighting, physically based materials).\n"
    "6. Unless the request says otherwise: natural proportions, a clear well-lit face, simple natural hand poses; if "
    "a whole person, animal or object is requested, all of it in frame (head and feet included) with space around.\n"
    "7. Text to be written in the image goes in double quotes, exactly as the user wants it; no other writing, "
    "letters, logos or watermarks anywhere.\n"
    "Output only the prompt, no comments.")


MODIFICA = ("\nThis is an EDIT of the previous image, whose prompt was:\n{precedente}\nWrite the complete prompt of the NEW "
            "image: keep everything of the previous one that the user did not ask to change (the same person: same face, "
            "age, hair, skin, clothes; the same place, light and style) and apply only the requested change.")


async def prompt_fedele(richiesta: str, bozza: str, precedente: str = "") -> str:
    """La descrizione per il disegno, fedele alla richiesta dell'utente (la bozza l'ha scritta il cervello).
    `precedente`: la descrizione dell'immagine di prima, se questa è una sua modifica."""
    if not richiesta:
        return bozza
    try:
        sistema = PROMPT_FEDELE + (MODIFICA.format(precedente=precedente) if precedente else "")
        msg, provider = await asyncio.wait_for(llm.chat(  # al massimo qualche secondo: se no va bene la bozza
            [{"role": "system", "content": sistema},
             {"role": "user", "content": f"User request: {richiesta}\nDraft prompt: {bozza}"}],
            max_token=700, temperatura=0.3, preferisci="groq,groq3", locale=False), 12)
        prompt = re.sub(r"^(prompt:\s*)", "", (msg.content or "").strip().strip('"'), flags=re.I).strip()
        if len(prompt) >= 20:
            log.info("Descrizione dell'immagine (%s): %s", provider, prompt[:400])
            return prompt
    except Exception as e:
        log.warning("Descrizione dell'immagine non riscritta: %s", e)
    return bozza


# Il controllo di qualità, come un grafico prima di consegnare: un altro cervello guarda l'immagine e la confronta
# con la richiesta. Se manca qualcosa o c'è un errore (mani con sei dita, due gatti invece di tre, scritte sbagliate)
# la si rifà con le correzioni, al massimo due volte, e si tiene la migliore.
CONTROLLO = (
    "You are a strict art director checking an AI-generated image before it is shown to the client.\n"
    "Client request (may be Italian): {richiesta}\nPrompt used: {descrizione}\n"
    "Check: every requested subject/object is present with the right count, colors, action, place and style; "
    "nothing important was swapped or invented instead; anatomy is correct (hands with five fingers, arms, legs, "
    "eyes, faces, animals' limbs); no melted or deformed objects; requested text is spelled exactly; the framing does "
    "not cut off what the request needs (a head, the feet of a full figure, the object's edges); no smudged areas, "
    "garbled faces in the background or random letters that nobody asked for.\n"
    'Reply ONLY with JSON: {{"score": 1-10, "serious": true/false, "problems": ["short problem", ...], "fix": '
    '"English words to add to the prompt to fix the problems, as positive descriptions (e.g. \\"both hands with five '
    'fingers, exactly three cats\\")"}}.\n'
    '"serious" is true ONLY if a person would notice at first glance: something requested is missing or wrong (subject, '
    'count, color, action, style), extra or missing fingers/limbs, a deformed face, misspelled requested text, the '
    'main subject cut off by the frame, garbled writing over the subject. Small '
    'details (a guitar string, a slightly odd paw, lighting taste) are NOT serious.')
VOTO_BUONO = 7


async def controlla_immagine(percorso: Path, richiesta: str, descrizione: str) -> dict | None:
    """{"voto", "problemi", "correzioni"} oppure None se nessun cervello che vede è disponibile."""
    import json as _json

    try:
        with Image.open(percorso) as img:
            img = img.convert("RGB")
            img.thumbnail((896, 896))
            buffer = io.BytesIO()
            img.save(buffer, "JPEG", quality=88)
        b64 = base64.b64encode(buffer.getvalue()).decode()
        msg, provider = await asyncio.wait_for(llm.chat([{"role": "user", "content": [
            {"type": "text", "text": CONTROLLO.format(richiesta=richiesta or descrizione, descrizione=descrizione)},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}]}],
            visione=True, max_token=400, temperatura=0.1, attesa=30, locale=False), 60)
        trovato = re.search(r"\{.*\}", msg.content or "", re.S)
        dati = _json.loads(trovato.group(0)) if trovato else {}
        try:
            voto = int(float(dati.get("score")))
        except (TypeError, ValueError):
            voto = 0
        if not 1 <= voto <= 10:
            # Un cervello di riserva ha risposto senza voto: letto come «0», l'immagine veniva rifatta tre
            # volte per niente. Una risposta senza voto vale «non controllata»: si consegna
            log.info("Controllo dell'immagine (%s) senza un voto valido: la consegno così", provider)
            return None
        esito = {"voto": voto, "grave": bool(dati.get("serious", False)),
                 "problemi": [str(p) for p in dati.get("problems", [])][:5], "correzioni": str(dati.get("fix", ""))[:300]}
        log.info("Controllo dell'immagine (%s): voto %d%s %s", provider, esito["voto"],
                 " GRAVE" if esito["grave"] else "", esito["problemi"])
        return esito
    except Exception as e:
        log.info("Controllo dell'immagine non fatto: %s", e)
        return None


async def genera_immagine(descrizione: str, formato: str = "quadrato", seme: int | None = None,
                          richiesta: str = "", riferimento: str | Path | None = None, forza: float = 0.6,
                          precedente: str = "", controllo: bool = True, suffisso: str = "", definita: bool = True,
                          scritta: bool = False) -> Path:
    """`richiesta`: le parole dell'utente, per una descrizione fedele (vedi prompt_fedele). `riferimento`: l'immagine
    da modificare (si parte da lei), `forza` quanto cambiarla, `precedente` la sua descrizione. Con `controllo` un
    cervello che vede la controlla e, se serve, la si rifà (al massimo tre tentativi in tutto). `suffisso`: parole
    da aggiungere sempre in fondo (es. lo sfondo bianco per i modelli 3D). `definita`: quella scelta passa una seconda
    volta sulla scheda video, più grande e con i dettagli ridisegnati (vedi _definisci). `scritta`: la descrizione è già
    quella completa, non va riscritta."""
    descrizione = (descrizione if scritta else await prompt_fedele(richiesta, descrizione, precedente)) + suffisso
    seme = seme or random.randint(1, 999_999_999)
    migliore, voto_migliore, seme_migliore, tentativi = None, -1, seme, 3 if controllo else 1
    for tentativo in range(tentativi):
        qui = seme + tentativo * 7919
        percorso = await _disegna(descrizione, formato, qui, riferimento, forza)
        usata = descrizione
        esito = await controlla_immagine(percorso, richiesta, descrizione) if controllo else None
        if esito is None and migliore is None:  # niente controllo, o nessuno che possa guardarla: si consegna così
            migliore, seme_migliore, scelta = percorso, qui, usata
            break
        voto = esito["voto"] if esito else -1  # quella di prima almeno era stata guardata
        if voto > voto_migliore:
            if migliore:
                migliore.unlink(missing_ok=True)
            migliore, voto_migliore, seme_migliore, scelta = percorso, voto, qui, usata
        else:
            percorso.unlink(missing_ok=True)
        if esito is None or (voto >= VOTO_BUONO and not esito["grave"]):  # piccoli difetti: si consegna
            break
        if esito["correzioni"] and esito["correzioni"].lower() not in descrizione.lower():
            descrizione = f"{descrizione} {esito['correzioni'].strip().rstrip('.')}."
        log.info("Immagine da rifare (tentativo %d, voto %d): %s", tentativo + 1, voto, esito["problemi"])
    if definita and migliore.name in _dal_pc["file"]:
        await _definisci(migliore, scelta, seme_migliore)
    globals()["ultima_descrizione"] = scelta
    return migliore


_dal_pc: dict = {"file": []}  # le ultime immagini disegnate dalla scheda video di questo PC (le altre arrivano dal web)


async def _definisci(percorso: Path, descrizione: str, seme: int) -> bool:
    """L'immagine già scelta, una volta e mezza più grande: la scheda video la ripassa partendo da poco rumore, così la
    scena resta quella e i particolari piccoli (visi lontani, foglie, pietre, scritte sottili) si definiscono davvero.
    Se la scheda è occupata, è un modello vecchio o si sta giocando, resta com'è."""
    inizio = time.time()
    try:
        async with giochi_attivi.Lavoro(), httpx.AsyncClient(timeout=300) as c:
            r = await c.post(f"http://127.0.0.1:{config.VOCE_LOCALE_PORTA}/definisci",
                             json={"immagine": str(percorso), "descrizione": descrizione, "seme": seme % 2**31})
        if r.status_code != 200 or len(r.content) < 10_000:
            log.info("Immagine non ripassata (%s)", r.status_code if r.status_code == 204 else f"{r.status_code} {r.text[:120]}")
            return False
        provvisoria = percorso.with_name(percorso.stem + "_def.jpg")
        provvisoria.write_bytes(r.content)
        with Image.open(provvisoria) as i:  # intera e leggibile, prima di prendere il posto dell'altra
            i.load()
            misura = i.size
        provvisoria.replace(percorso)
        log.info("Immagine definita: %dx%d in %.0f s", *misura, time.time() - inizio)
        return True
    except Exception as e:  # noqa: BLE001 - quella di prima va già bene
        log.info("Immagine non ripassata: %s", e)
        percorso.with_name(percorso.stem + "_def.jpg").unlink(missing_ok=True)
        return False


ultima_descrizione = ""  # la descrizione davvero usata per l'ultima immagine (per modificarla dopo)


class NonSiFa(Exception):
    """Una richiesta a cui si risponde di no, con il perché (da dire così com'è)."""


def fatta_da_noi(percorso: str | Path) -> bool:
    """L'ha disegnata Morgana (chi c'è dentro non esiste), o è una foto vera dell'utente?"""
    p = Path(percorso)
    return p.parent == Path(config.GENERATI) and p.name.startswith(("immagine_", "ritaglio_"))


async def modifica_immagine(immagine: str | Path, richiesta: str, bozza: str = "", forza: float = 0.62, precedente: str = "") -> tuple[Path, str]:
    """(la nuova immagine, che cosa è cambiato). Cambia solo la parte chiesta (vedi ritocco.py); se la richiesta riguarda tutta
    l'immagine (di notte, in acquerello) o qui le zone non si possono fare, la ridisegna partendo da lei."""
    from . import ritocco

    with ritocco.dritta(Path(immagine)) as foto:
        return await _modifica(foto, fatta_da_noi(immagine), richiesta, bozza, forza, precedente)


async def _modifica(immagine: Path, nostra: bool, richiesta: str, bozza: str, forza: float, precedente: str) -> tuple[Path, str]:
    from . import ritocco

    piano = await ritocco.pianifica(immagine, richiesta or bozza, precedente)
    if piano is None and not nostra:  # non sapendo chi c'è nella foto, non si tocca
        raise NonSiFa("Adesso non riesco a guardare la foto, e senza vederla non la modifico: riprova tra qualche minuto.")
    if piano and (perche := ritocco.vietato(piano, nostra)):
        raise NonSiFa(perche)
    migliore, voto_migliore = None, -1
    for tentativo in range(2 if piano else 0):
        nuova = _nome_file("immagine" if nostra else "ritocco", "jpg")
        try:
            if not await ritocco.ritocca(immagine, piano, nuova):
                break
        except Exception as e:  # noqa: BLE001 - giochi in corso compresi: resta la strada di prima
            log.info("Ritocco non riuscito: %s", str(e)[:200] or type(e).__name__)
            nuova.unlink(missing_ok=True)
            break
        if piano["tipo"] == "colore":  # è un calcolo: non c'è niente da ricontrollare
            migliore = nuova
            break
        esito = await controlla_immagine(nuova, richiesta, piano["intera"] or piano["dopo"])
        voto = esito["voto"] if esito else VOTO_BUONO
        if voto > voto_migliore:
            if migliore:
                migliore.unlink(missing_ok=True)
            migliore, voto_migliore = nuova, voto
        else:
            nuova.unlink(missing_ok=True)
        if not esito or voto >= VOTO_BUONO and not esito["grave"]:
            break
        log.info("Ritocco da rifare (voto %d): %s", voto, esito["problemi"])
        if piano["tipo"] in ("cambia", "togli") and esito["grave"]:  # forse la cosa stava dietro a un'altra, o il contrario
            piano = {**piano, "dietro": not piano.get("dietro"), "davanti": bool(piano.get("dietro"))}
        elif piano["tipo"] == "aggiungi" and esito["grave"]:  # doveva starci sopra, o di fianco
            piano = {**piano, "davanti": not piano.get("davanti")}
    if migliore:
        globals()["ultima_descrizione"] = piano["intera"] or precedente
        return migliore, {"colore": "il colore", "cambia": "quella parte", "aggiungi": "l'aggiunta", "togli": "quello che c'era da togliere", "sfondo": "lo sfondo"}[piano["tipo"]]
    if not nostra and piano and piano["persone"]:
        raise NonSiFa("Non sono riuscita a cambiare solo quella parte, e una foto di persone vere non la ridisegno tutta.")
    if piano and piano["intera"]:
        return await genera_immagine(piano["intera"], "", richiesta=richiesta, riferimento=immagine, forza=forza if piano["tipo"] == "tutto" else max(forza, 0.7), scritta=True), "tutta l'immagine"
    return await genera_immagine(bozza or richiesta, "", richiesta=richiesta, riferimento=immagine, forza=forza, precedente=precedente), "tutta l'immagine"


VARIANTI = ("From this image prompt write {n} alternative English prompts of the SAME request, as a JSON list of {n} strings, 60 to 130 words each. "
            "Every requested element stays (subjects, how many, colors, action, style); what changes is the picture: framing and camera angle, pose, "
            "light and time, background details. Make them clearly different from each other. Prompt: {prompt}\nOutput only the JSON list.")


async def genera_varianti(descrizione: str, formato: str = "quadrato", quante: int = 3, richiesta: str = "") -> list[Path]:
    """Più proposte diverse della stessa richiesta, tra cui scegliere (senza il secondo passaggio, che si fa su quella scelta)."""
    quante = max(2, min(4, int(quante)))
    prompt, parti = await prompt_fedele(richiesta, descrizione), []
    try:
        msg, _ = await asyncio.wait_for(llm.chat([{"role": "user", "content": VARIANTI.format(n=quante, prompt=prompt)}],
                                                 max_token=300 + 260 * quante, temperatura=0.8, preferisci="groq,groq3", locale=False), 20)
        parti = _paragrafi(msg.content, quante)
    except Exception as e:  # noqa: BLE001 - la stessa descrizione con semi diversi va bene lo stesso
        log.info("Varianti non scritte: %s", e)
    parti = parti if len(set(parti)) == quante else [prompt] * quante
    fatte, seme = [], random.randint(1, 999_999_999)
    for i, p in enumerate(parti):
        try:
            fatte.append((await _disegna(p, formato, seme + 7919 * i), p, seme + 7919 * i))
        except RuntimeError:
            if not fatte:
                raise
            break
    _varianti[:] = fatte
    globals()["ultima_descrizione"] = fatte[0][1]
    return [f for f, _, _ in fatte]


_varianti: list = []  # le ultime proposte: (file, descrizione, seme)


async def scegli_variante(numero: int) -> Path | None:
    """Quella che ha scelto: diventa l'ultima immagine, e adesso si definisce. None se non c'è."""
    if not 1 <= numero <= len(_varianti) or not _varianti[numero - 1][0].exists():
        return None
    percorso, descrizione, seme = _varianti[numero - 1]
    if percorso.name in _dal_pc["file"]:
        await _definisci(percorso, descrizione, seme)
        _dal_pc["file"].remove(percorso.name)  # una volta basta
    globals()["ultima_descrizione"] = descrizione
    return percorso


async def senza_sfondo(immagine: str | Path) -> Path:
    from . import ritocco

    with ritocco.dritta(Path(immagine)) as foto:
        return await ritocco.senza_sfondo(foto, _nome_file("ritaglio" if fatta_da_noi(immagine) else "soggetto", "png"))


async def _disegna(descrizione: str, formato: str, seme: int, riferimento=None, forza: float = 0.6) -> Path:
    """Un'immagine: sulla scheda video del PC (anche partendo da un'immagine di riferimento), se no online."""
    larghezza, altezza = FORMATI.get(formato, FORMATI["quadrato"])
    destinazione = _nome_file("immagine", "jpg")
    errori = []

    # 1) Sulla scheda video del PC: gratis, senza limiti, senza internet
    if voce.locale_installata():
        finita = None
        try:
            await asyncio.to_thread(voce.avvia_locale)
            stato = await voce.stato_locale() if await voce.server_locale_pronto(40) else None
            # Z-Image sale sulla scheda video un pezzo alla volta e ci sta insieme alla voce; il vecchio modello
            # no: per lui la voce Qwen si fa da parte per qualche secondo
            if not (stato or {}).get("z_image"):
                finita = await voce.fai_posto_alle_immagini()
            if stato is not None:
                l, a = FORMATI_PC.get(formato, FORMATI_PC["quadrato"])
                async with giochi_attivi.Lavoro(), httpx.AsyncClient(timeout=600) as c:  # la prima volta il modello si carica (~20 s)
                    r = await c.post(f"http://127.0.0.1:{config.VOCE_LOCALE_PORTA}/immagine",
                                     json={"descrizione": descrizione, "larghezza": l, "altezza": a, "seme": seme % 2**31,
                                           "formato": formato, "riferimento": str(riferimento or ""), "forza": forza})
                if r.status_code == 200:
                    destinazione.write_bytes(r.content)
                    if (stato or {}).get("z_image"):
                        _dal_pc["file"] = [*_dal_pc["file"][-9:], destinazione.name]
                    return destinazione
                errori.append(f"PC {r.status_code}: {r.text[:120]}")
        except Exception as e:
            errori.append(f"PC: {e}")
        finally:
            if finita:
                finita()

    # 2) Pollinations (online; ormai spesso chiede di pagare)
    try:
        if config.POLLINATIONS_KEY:
            url = f"https://gen.pollinations.ai/image/{quote(descrizione, safe='')}"
            parametri = {"width": larghezza, "height": altezza, "seed": seme, "key": config.POLLINATIONS_KEY}
        else:
            url = f"https://image.pollinations.ai/prompt/{quote(descrizione, safe='')}"
            parametri = {"width": larghezza, "height": altezza, "seed": seme, "nologo": "true", "model": "flux"}
        async with httpx.AsyncClient(timeout=180, follow_redirects=True) as c:
            r = await c.get(url, params=parametri)
        if r.status_code == 200 and r.headers.get("content-type", "").startswith("image"):
            destinazione.write_bytes(r.content)
            return destinazione
        errori.append(f"Pollinations {r.status_code}")
    except Exception as e:
        errori.append(f"Pollinations: {e}")

    # 2) Cloudflare Workers AI (gratis fino a ~200 immagini al giorno, serve account)
    if config.CLOUDFLARE_ACCOUNT_ID and config.CLOUDFLARE_API_TOKEN:
        try:
            async with httpx.AsyncClient(timeout=120) as c:
                r = await c.post(
                    f"https://api.cloudflare.com/client/v4/accounts/{config.CLOUDFLARE_ACCOUNT_ID}"
                    "/ai/run/@cf/black-forest-labs/flux-1-schnell",
                    headers={"Authorization": f"Bearer {config.CLOUDFLARE_API_TOKEN}"},
                    json={"prompt": descrizione, "steps": 8, "seed": seme % 2_000_000_000},  # 8: il massimo del modello
                )
            dati = r.json()
            if dati.get("success"):
                destinazione.write_bytes(base64.b64decode(dati["result"]["image"]))
                return destinazione
            errori.append(f"Cloudflare: {dati.get('errors')}")
        except Exception as e:
            errori.append(f"Cloudflare: {e}")

    raise RuntimeError("Nessun servizio di immagini disponibile: " + "; ".join(errori))


# --- Video ----------------------------------------------------------------------
INQUADRATURE = [
    "wide establishing shot, cinematic lighting",
    "medium shot, cinematic, detailed",
    "close-up detail shot, shallow depth of field",
    "dramatic low angle, epic atmosphere",
]


# Il video è fatto di clip da 4 secondi, ognuna riparte dall'ultimo fotogramma della precedente: ogni clip ha la sua
# parte della scena (inizio, svolgimento, fine), così il video racconta l'azione invece di ripetere lo stesso gesto.
# Il modello del video segue meglio descrizioni complete: l'azione, poi com'è fatto chi si muove (ripetuto in ogni
# parte, così resta uguale), l'ambiente, la telecamera, la luce.
PROMPT_VIDEO = (
    "You write prompts for an AI image-to-video model (LTX-Video). The video is made of {n} consecutive clip(s) of 4 "
    "seconds; each clip starts from the last frame of the previous one. The first frame is already drawn from this "
    "prompt: {immagine}\nFrom the user's request (often in Italian) write {n} English paragraph(s), one per clip, each "
    "of 80 to 150 words, as a JSON list of strings. Each paragraph starts directly with the main action in one "
    "sentence, then: the specific movements, gestures and expressions; how the subjects look (the same appearance as "
    "in the first frame, described again in every paragraph); the background and how it moves (wind, water, lights, "
    "smoke); the camera (static, slow push-in, pan, tracking shot...); light and colors. Together the paragraphs tell "
    "the requested action from beginning to end, with smooth, natural, physically plausible motion and no cuts or "
    "scene changes. Keep every element of the request; never mention objects or people that are not in the first frame, add nothing different.\nThe video also gets natural background "
    "sound: pick 1 to 3 sounds a person standing there would really hear, the main one first, ONLY from this list: "
    "{suoni} (empty list if none fits; footsteps only if somebody is walking in view).\nOutput only JSON: "
    '{{"clips": ["...", ...], "sounds": [{{"sound": "...", "volume": 0.2-1.0}}, ...]}}')


def _paragrafi(testo: str, n: int) -> list[str]:
    """Le parti della scena scritte dal cervello: una lista JSON (o, se ha scritto solo testo, quel testo)."""
    import json as _json

    testo = (testo or "").strip()
    trovato = re.search(r"\[.*\]", testo, re.S)
    parti = []
    if trovato:
        try:
            parti = [str(p).strip() for p in _json.loads(trovato.group(0)) if len(str(p).strip()) > 40]
        except ValueError:
            parti = []
    if not parti and len(testo) > 40 and not testo.startswith(("[", "{")):
        parti = [testo.strip('"')]
    return (parti + parti[-1:] * n)[:n] if parti else []


def _piano_video(testo: str, n: int) -> tuple[list[str], list[dict]]:
    """(le parti della scena, i suoni) dalla risposta del cervello, anche se ha scritto solo le parti."""
    import json as _json

    from . import suoni

    trovato = re.search(r"\{.*\}", testo or "", re.S)
    try:
        d = _json.loads(trovato.group(0)) if trovato else None
    except ValueError:
        d = None
    if isinstance(d, dict) and isinstance(d.get("clips"), list):
        parti = [str(p).strip() for p in d["clips"] if len(str(p).strip()) > 40]
        return (parti + parti[-1:] * n)[:n] if parti else [], suoni.scelti(d.get("sounds"))
    return _paragrafi(re.sub(r'"sounds"\s*:.*', "", testo or "", flags=re.S) if d is None else "", n), []


async def _prompt_video(richiesta: str, descrizione: str, n: int = 1) -> tuple[list[str], list[dict]]:
    """Le descrizioni del movimento, una per clip, e i suoni della scena."""
    from . import suoni

    try:
        msg, _ = await asyncio.wait_for(llm.chat(
            [{"role": "system", "content": PROMPT_VIDEO.format(immagine=descrizione, n=n, suoni=", ".join(suoni.SUONI))},
             {"role": "user", "content": f"User request: {richiesta or descrizione}"}],
            max_token=800 + 300 * n, temperatura=0.4, preferisci="groq,groq3", locale=False), 20)
        parti, sentiti = _piano_video(msg.content, n)
        if parti:
            return parti, sentiti
    except Exception as e:
        log.info("Descrizione del movimento non scritta: %s", e)
    return ([f"{descrizione}. The subjects move naturally, gentle camera push-in, smooth cinematic motion."] * n,
            suoni.dalle_parole(f"{richiesta} {descrizione}"))


async def _video_vero(descrizione: str, secondi: int, richiesta: str, immagine: Path | None = None, formato: str = "orizzontale",
                      muto: bool = False) -> Path:
    """Clip vere (LTX-Video): la prima immagine con Z-Image (controllata) o quella data, poi ogni clip continua il movimento
    della precedente (ne rivede gli ultimi fotogrammi) con la sua parte della scena, e alla fine si uniscono, si rifiniscono e
    si mettono i suoni."""
    prima = immagine or await genera_immagine(descrizione, formato, richiesta=richiesta, definita=False)
    quante = max(1, min(3, round(secondi / 4)))  # da 4 a 12 secondi
    movimenti, sentiti = await _prompt_video(richiesta, descrizione if immagine else ultima_descrizione or descrizione, quante)
    for i, m in enumerate(movimenti):
        log.info("Movimento del video (parte %d): %s", i + 1, m[:300])
    clip, partenza = [], prima
    # la voce resta sulla scheda video: il video lavora a pezzi e le sta accanto
    for i in range(quante):
        uscita = _nome_file(f"clip{i + 1}", "mp4")
        async with giochi_attivi.Lavoro(), httpx.AsyncClient(timeout=1800) as c:
            r = await c.post(f"http://127.0.0.1:{config.VOCE_LOCALE_PORTA}/video",
                             json={"immagine": str(partenza), "descrizione": movimenti[i], "uscita": str(uscita),
                                   "fotogrammi": 97, "seme": random.randint(1, 2**31 - 1),
                                   "continua": str(clip[-1]) if clip else ""})
        if r.status_code != 200:
            if clip:
                break  # le clip già fatte bastano
            raise RuntimeError(f"il video non è riuscito: {r.text[:300]}")
        esito = r.json()
        clip.append(Path(esito["video"]))
        partenza = Path(esito["ultimo"])
    destinazione = _nome_file("video", "mp4")
    try:
        # con la «coda» ogni clip comincia già dopo la precedente: niente fotogramma doppio da togliere
        await asyncio.to_thread(_rifinisci_video, clip, destinazione, 24, not esito.get("coda"))
    except Exception as e:  # noqa: BLE001  la rifinitura è un di più: se non riesce, le clip unite come sono
        log.warning("Rifinitura del video non riuscita (%s %s): unisco le clip come sono", e,
                    str(getattr(e, "stderr", "") or "")[-300:])
        _unisci_clip(clip, destinazione)
    for p in clip:
        p.unlink(missing_ok=True)
        p.with_name(p.stem + "_ultimo.jpg").unlink(missing_ok=True)
        p.with_name(p.stem + "_coda.npz").unlink(missing_ok=True)
    if not muto:
        await _con_i_suoni(destinazione, sentiti)
    return destinazione


ultimi_suoni: list[str] = []  # quelli messi nell'ultimo video


async def _con_i_suoni(video: Path, sentiti: list[dict]) -> None:
    """Il sottofondo naturale della scena (vedi suoni.py). Se non riesce, il video resta muto e va bene lo stesso."""
    from . import suoni

    ultimi_suoni.clear()
    try:
        secondi = (await asyncio.to_thread(_misura_video, video))[2]
        if sentiti and await asyncio.to_thread(suoni.aggiungi, video, sentiti, secondi, random.randint(1, 10**6)):
            ultimi_suoni.extend(s["suono"] for s in sentiti)
    except Exception as e:  # noqa: BLE001
        log.info("Suoni del video non messi: %s", e)


GUARDA_PER_VIDEO = ("Describe this image for an image-to-video model, in English, 60 to 110 words: subjects and how they look, place, light, style. "
                    'Reply ONLY with JSON: {"description": "...", "people": true/false}  ("people": true if any human is recognizable in it).')


async def _guarda_per_video(immagine: Path) -> dict | None:
    """{"descrizione", "persone"} di un'immagine da animare, o None se nessuno può guardarla."""
    import json as _json

    try:
        with Image.open(immagine) as i:
            i = i.convert("RGB")
            i.thumbnail((896, 896))
            b = io.BytesIO()
            i.save(b, "JPEG", quality=86)
        msg, _ = await asyncio.wait_for(llm.chat([{"role": "user", "content": [
            {"type": "text", "text": GUARDA_PER_VIDEO},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64.b64encode(b.getvalue()).decode()}"}}]}],
            visione=True, max_token=400, temperatura=0.1, attesa=30, locale=False), 60)
        d = _json.loads(re.search(r"\{.*\}", msg.content or "", re.S).group(0))
        return {"descrizione": str(d.get("description") or "")[:900], "persone": d.get("people") is not False}
    except Exception as e:  # noqa: BLE001
        log.info("Immagine da animare non guardata: %s", str(e)[:120] or type(e).__name__)
        return None


def nome_libero(cartella: Path, base: str, est: str) -> Path:
    """Un file nuovo e vuoto, tenuto da parte: due che salvano nello stesso secondo non si scrivono addosso."""
    k = 1
    while True:
        f = cartella / f"{base}{f' ({k})' if k > 1 else ''}{est}"
        try:
            f.touch(exist_ok=False)
            return f
        except FileExistsError:
            k += 1


def salva_filmato(dati: bytes, destinazione: Path) -> bool:
    """Un video registrato dal browser (a pezzetti, a volte WebM) come MP4 normale. False se non si legge."""
    import imageio_ffmpeg

    origine = destinazione.with_suffix(".parte")
    origine.write_bytes(dati)
    try:
        fatto = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-y", "-i", str(origine), "-an", "-vf", "fps=30,scale=trunc(iw/2)*2:trunc(ih/2)*2",
                                "-c:v", "libx264", "-crf", "19", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(destinazione)],
                               capture_output=True, timeout=180, creationflags=0x08000000 if os.name == "nt" else 0)
        bene = fatto.returncode == 0 and destinazione.exists() and destinazione.stat().st_size > 5000
    except (OSError, subprocess.SubprocessError):
        bene = False
    finally:
        origine.unlink(missing_ok=True)
    if not bene:
        destinazione.unlink(missing_ok=True)
    return bene


def _unisci_clip(clip: list[Path], destinazione: Path) -> None:
    """Le clip una dopo l'altra, senza toccarle."""
    import imageio_ffmpeg

    if len(clip) == 1:
        shutil.copyfile(clip[0], destinazione)
        return
    elenco = destinazione.with_suffix(".txt")
    elenco.write_text("".join(f"file '{p.as_posix()}'\n" for p in clip), encoding="utf-8")
    try:
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i",
                        str(elenco), "-c", "copy", str(destinazione)], check=True, timeout=120, creationflags=SENZA_FINESTRA)
    finally:
        elenco.unlink(missing_ok=True)


def _misura_video(percorso: Path) -> tuple[int, int, float]:
    """(larghezza, altezza, secondi) di un video, letti da ffmpeg."""
    import imageio_ffmpeg

    r = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-i", str(percorso)], capture_output=True,
                       text=True, timeout=30, creationflags=SENZA_FINESTRA)
    misura = re.search(r"Video:.*?, (\d{2,5})x(\d{2,5})\b", r.stderr or "")
    durata = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr or "")
    if not misura:
        raise RuntimeError("video illeggibile")
    secondi = int(durata.group(1)) * 3600 + int(durata.group(2)) * 60 + float(durata.group(3)) if durata else 0.0
    return int(misura.group(1)), int(misura.group(2)), secondi


def _rifinisci_video(clip: list[Path], destinazione: Path, fps: int = 24, doppione: bool = True) -> None:
    """Le clip unite in un video solo e rifinito: se dalla seconda clip in poi il primo fotogramma è uguale all'ultimo
    della clip prima (`doppione`: a ogni giunta il video «inciampava») si toglie, poi si porta a 720 righe (1280x720 se
    la forma è quella, senza bande), si toglie il leggero tremolio dei granelli, un velo di nitidezza (di meno se il
    video è già nato grande), una breve dissolvenza in chiusura e una compressione di qualità che parte subito anche
    sul telefono."""
    import imageio_ffmpeg

    misure = [_misura_video(p) for p in clip]
    larghezza, altezza, _ = misure[0]
    totale = sum(s for _, _, s in misure) - ((len(clip) - 1) / fps if doppione else 0)
    lato = "-2:720" if larghezza >= altezza else "720:-2"
    ritaglio = ""
    for w, h in ((1280, 720), (720, 1280)):  # quasi 16:9: la misura esatta, togliendo un filo ai bordi
        if abs(larghezza / altezza / (w / h) - 1) < 0.04:
            lato, ritaglio = f"{w}:{h}:force_original_aspect_ratio=increase", f"crop={w}:{h},"
    grande = larghezza * altezza > 700_000  # ridisegnato in grande (vedi voce_locale_server): è già nitido
    pulizia = "hqdn3d=0.6:0.6:2:2,unsharp=3:3:0.3:3:3:0" if grande else "hqdn3d=1.2:1.2:3:3,unsharp=5:5:0.55:5:5:0"
    ingressi, filtri = [], []
    for i, p in enumerate(clip):
        ingressi += ["-i", str(p)]
        filtri.append(f"[{i}:v]{'trim=start_frame=1,' if i and doppione else ''}setpts=PTS-STARTPTS,fps={fps},"
                      f"scale={larghezza}:{altezza},setsar=1[c{i}]")
    unite = "".join(f"[c{i}]" for i in range(len(clip))) + f"concat=n={len(clip)}:v=1:a=0[u]"
    finale = (f"[u]scale={lato}:flags=lanczos,{ritaglio}{pulizia},"
              f"fade=t=out:st={max(0.0, totale - 0.45):.2f}:d=0.45,format=yuv420p[v]")
    provvisorio = destinazione.with_name(destinazione.stem + "_rifinito.mp4")
    try:
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-y", *ingressi, "-filter_complex",
                        ";".join(filtri + [unite, finale]), "-map", "[v]", "-c:v", "libx264", "-preset", "slow",
                        "-crf", "17", "-movflags", "+faststart", str(provvisorio)],
                       check=True, timeout=600, capture_output=True, creationflags=SENZA_FINESTRA)
        if provvisorio.stat().st_size < 10_000:
            raise RuntimeError("video rifinito vuoto")
        provvisorio.replace(destinazione)
    finally:
        provvisorio.unlink(missing_ok=True)
    log.info("Video rifinito: %d clip, %.1f s, da %dx%d a 720 righe", len(clip), totale, larghezza, altezza)


solo_telecamera = False  # l'ultimo video è una foto su cui si muove solo la telecamera


async def genera_video(descrizione: str, scene: list[str] | None = None, secondi: int = 10, richiesta: str = "", immagine: str | Path | None = None,
                       formato: str = "orizzontale", muto: bool = False) -> Path:
    """Video vero (clip animate dall'IA sulla scheda video) se il modello è scaricato; se no il video di prima:
    alcune immagini coerenti animate con zoom lento e dissolvenze. immagine: si parte da quella («fanne un video»); se è una foto
    vera con delle persone, si muove solo la telecamera: quello che fanno le persone non si inventa."""
    global solo_telecamera
    solo_telecamera, formato = False, formato if formato in ("orizzontale", "verticale", "quadrato") else "orizzontale"
    if immagine:
        from . import ritocco

        with ritocco.dritta(Path(immagine)) as foto:
            return await _anima(foto, fatta_da_noi(immagine), descrizione, secondi, richiesta, muto)
    if voce.locale_installata():
        await asyncio.to_thread(voce.avvia_locale)
        stato = await voce.stato_locale() if await voce.server_locale_pronto(40) else None
        if (stato or {}).get("video"):
            return await _video_vero(descrizione, secondi, richiesta, None, formato, muto)
    scene = (scene or [f"{descrizione}, {inq}" for inq in INQUADRATURE])[:6]
    seme = random.randint(1, 999_999)
    immagini = []
    for i, s in enumerate(scene):  # una alla volta: il servizio gratuito non ama le richieste in parallelo
        immagini.append(await genera_immagine(s, formato, seme + i, controllo=False))
    video = await asyncio.to_thread(_monta_video, immagini, max(4, min(int(secondi or 10), 40)), 24, formato)
    if not muto:
        from . import suoni

        await _con_i_suoni(video, suoni.dalle_parole(f"{richiesta} {descrizione}"))
    return video


async def _anima(immagine: Path, nostra: bool, descrizione: str, secondi: int, richiesta: str, muto: bool) -> Path:
    """Un'immagine che prende vita, nella sua forma (larga, alta o quadrata)."""
    global solo_telecamera
    with Image.open(immagine) as i:
        forma = i.width / i.height
    formato = "orizzontale" if forma > 1.15 else "verticale" if forma < 0.87 else "quadrato"
    if not nostra or not descrizione:
        visto = await _guarda_per_video(immagine)
        descrizione = (visto or {}).get("descrizione") or descrizione or richiesta
        solo_telecamera = not nostra and (visto is None or visto["persone"])
    if not solo_telecamera and voce.locale_installata():
        await asyncio.to_thread(voce.avvia_locale)
        stato = await voce.stato_locale() if await voce.server_locale_pronto(40) else None
        if (stato or {}).get("video"):
            return await _video_vero(descrizione, secondi, richiesta, immagine, formato, muto)
    video = await asyncio.to_thread(_monta_video, [immagine], max(4, min(int(secondi or 6), 12)), 30, formato)
    if not muto:
        from . import suoni

        await _con_i_suoni(video, suoni.dalle_parole(f"{richiesta} {descrizione}"))
    return video


def _monta_video(immagini: list[Path], secondi: int, fps: int = 24, formato: str = "orizzontale") -> Path:
    import imageio.v2 as imageio

    dimensione = {"verticale": (720, 1280), "quadrato": (960, 960)}.get(formato, (1280, 720))
    grande = (int(dimensione[0] * 1.15), int(dimensione[1] * 1.15))
    from PIL import ImageOps

    # ritaglio al formato del video (16:9) invece di deformare le immagini
    quadri = [ImageOps.fit(Image.open(p).convert("RGB"), grande, Image.LANCZOS) for p in immagini]
    per_scena = max(2, int(secondi * fps / len(quadri)))
    dissolvenza = min(int(0.7 * fps), per_scena // 3)

    def ken_burns(img: Image.Image, t: float, verso: int) -> Image.Image:
        # zoom lento dall'immagine intera al 87% centrale, con una leggera panoramica. Il ritaglio si fa con le
        # frazioni di pixel (non arrotondato al pixel intero): niente tremolio, il movimento scorre liscio.
        # Parte e arriva piano (ease in-out), come una telecamera vera
        t = t * t * (3 - 2 * t)
        z = 1 + 0.15 * t
        w, h = grande[0] / z, grande[1] / z
        x = (grande[0] - w) / 2 + verso * (grande[0] - w) * 0.3 * (t - 0.5)
        y = (grande[1] - h) / 2
        return img.transform(dimensione, Image.EXTENT, (x, y, x + w, y + h), Image.BICUBIC)

    destinazione = _nome_file("video", "mp4")
    scrittore = imageio.get_writer(str(destinazione), fps=fps, codec="libx264", quality=7, pixelformat="yuv420p",
                                   ffmpeg_params=["-preset", "slow", "-movflags", "+faststart"])
    try:
        for i, img in enumerate(quadri):
            verso = 1 if i % 2 == 0 else -1
            for k in range(per_scena):
                quadro = ken_burns(img, k / (per_scena - 1), verso)
                if i < len(quadri) - 1 and k >= per_scena - dissolvenza:
                    alfa = (k - (per_scena - dissolvenza) + 1) / (dissolvenza + 1)
                    quadro = Image.blend(quadro, ken_burns(quadri[i + 1], 0, -verso), alfa)
                scrittore.append_data(np.asarray(quadro))
    finally:
        scrittore.close()
    return destinazione


# --- Modelli 3D con l'IA: immagine -> forma vera (TripoSG), rifinita da Blender ---------------------------------
# Per personaggi, animali, statuine e oggetti dalla forma complessa: prima un'immagine fatta apposta (un solo oggetto,
# intero, su sfondo bianco, di tre quarti), poi la scheda video la trasforma in un modello 3D dettagliato. Il codice
# OpenSCAD resta per i pezzi tecnici con le misure (scatole, supporti, staffe).
# Il modello 3D nasce dalla sagoma e dalle ombre dell'immagine: un oggetto solo, tutto dentro con un po' di spazio
# attorno (se è tagliato, nel 3D manca quel pezzo), visto di tre quarti e un po' dall'alto (si capiscono davanti, lato
# e sopra), luce morbida senza ombre portate (un'ombra diventerebbe un pezzo), materiali opachi (riflessi e
# trasparenze confondono la forma), parti robuste (quelle sottilissime si rompono in stampa)
PER_IL_3D = (", a single isolated object, the whole object fully visible and centered with empty space around it, "
             "three-quarter front view from slightly above, plain pure white background, soft diffuse studio lighting, "
             "no cast shadows, no floor or ground, no text, crisp clean silhouette, solid opaque matte materials, "
             "sturdy well-defined parts, highly detailed figurine")
# I modelli uscivano a volte «non stagni» (stagno=False nel registro: buchi o spigoli aperti che lo slicer
# rifiuta o stampa male). Se dopo la pulizia non è chiuso, o se si vuole il piedistallo, il modello si «rifonde» in
# un solido unico (rimesh a voxel, un decimo di millimetro circa: i dettagli restano), si tolgono i frammenti volanti
# e si alleggerisce. Stampa STAGNO=1/0 e FACCE=n: li legge rifinisci_con_blender.
RIFINITURA_BLENDER = r'''
import sys, bpy, bmesh
argomenti = sys.argv[sys.argv.index("--") + 1:]
ingresso, uscita = argomenti[:2]
altezza = float(argomenti[2]) if len(argomenti) > 2 else 100.0
con_base = len(argomenti) > 3 and argomenti[3] == "1"
massimo = int(argomenti[4]) if len(argomenti) > 4 else 170000  # quante facce tenere
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.stl_import(filepath=ingresso)
oggetto = bpy.context.selected_objects[0]
bpy.context.view_layer.objects.active = oggetto

def pulisci():
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=0.02)        # punti doppi: un pezzo solo, senza crepe
    bpy.ops.mesh.delete_loose()                         # frammenti sparsi che lo slicer non saprebbe stampare
    bpy.ops.mesh.fill_holes(sides=0)                    # chiuso, «stagno»: si stampa senza buchi
    bpy.ops.mesh.normals_make_consistent(inside=False)  # tutte le facce verso fuori
    bpy.ops.object.mode_set(mode="OBJECT")

def stagno(o):
    bm = bmesh.new(); bm.from_mesh(o.data)
    chiuso = len(bm.edges) > 0 and all(e.is_manifold for e in bm.edges)
    bm.free()
    return chiuso

def limiti(o):
    vs = [o.matrix_world @ v.co for v in o.data.vertices]
    return [min(v[i] for v in vs) for i in range(3)], [max(v[i] for v in vs) for i in range(3)]

pulisci()
if con_base:  # un piedistallo rotondo che entra un po' nei piedi: rifuso insieme diventa un pezzo solo
    lo, hi = limiti(oggetto)
    raggio = max(hi[0] - lo[0], hi[1] - lo[1]) / 2 * 0.85 + 3
    spessore = max(3.0, (hi[2] - lo[2]) * 0.04)  # sull'altezza vera: quella chiesta può non stare sul piatto
    bpy.ops.mesh.primitive_cylinder_add(vertices=128, radius=raggio, depth=spessore,
                                        location=((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2] - spessore / 2 + 0.8))
    base = bpy.context.active_object
    bpy.ops.object.select_all(action="DESELECT")
    base.select_set(True); oggetto.select_set(True)
    bpy.context.view_layer.objects.active = oggetto
    bpy.ops.object.join()
if con_base or not stagno(oggetto):
    # la grana della rifusione viene dalla superficie: al massimo circa 1,2 milioni di facce (una griglia fissa
    # finissima su un oggetto grande ne faceva decine di milioni e 30 GB di RAM)
    bm = bmesh.new(); bm.from_mesh(oggetto.data)
    superficie = sum(f.calc_area() for f in bm.faces)
    bm.free()
    rifusione = oggetto.modifiers.new("chiudi", "REMESH")
    rifusione.mode = "VOXEL"
    rifusione.voxel_size = max(0.12, (2.0 * superficie / 1200000) ** 0.5)
    rifusione.adaptivity = 0.0
    bpy.ops.object.modifier_apply(modifier=rifusione.name)
    facce = len(oggetto.data.polygons)
    if facce > massimo:  # più leggero per lo slicer (e per separare i pezzi qui sotto), la forma resta
        alleggerisci = oggetto.modifiers.new("alleggerisci", "DECIMATE")
        alleggerisci.ratio = massimo / facce
        bpy.ops.object.modifier_apply(modifier=alleggerisci.name)
    # i frammenti volanti (polvere dell'IA): restano solo i pezzi grandi
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.separate(type="LOOSE")
    bpy.ops.object.mode_set(mode="OBJECT")
    pezzi = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    grande = max(len(o.data.vertices) for o in pezzi)
    for o in pezzi:
        if len(o.data.vertices) < grande * 0.02:
            bpy.data.objects.remove(o, do_unlink=True)
    pezzi = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    bpy.ops.object.select_all(action="DESELECT")
    for o in pezzi:
        o.select_set(True)
    oggetto = max(pezzi, key=lambda o: len(o.data.vertices))
    bpy.context.view_layer.objects.active = oggetto
    if len(pezzi) > 1:
        bpy.ops.object.join()
    pulisci()
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
lo, hi = limiti(oggetto)
oggetto.location = (-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2])  # appoggiato sul piano, al centro
bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
bpy.ops.object.select_all(action="DESELECT")
oggetto.select_set(True)
print("STAGNO=" + ("1" if stagno(oggetto) else "0"))
print("FACCE=%d" % len(oggetto.data.polygons))
bpy.ops.wm.stl_export(filepath=uscita, export_selected_objects=True)
'''


def trova_blender() -> str | None:
    """Blender installato (il più recente), anche quello di Steam."""
    candidati = sorted(Path(r"C:\Program Files\Blender Foundation").glob("Blender */blender.exe"), reverse=True)
    candidati += [Path(r"C:\Program Files (x86)\Steam\steamapps\common\Blender\blender.exe")]
    return next((str(c) for c in candidati if c.exists()), shutil.which("blender"))


ultimo_stagno = None  # l'ultima rifinitura: il modello è chiuso (stampabile)? None = non si sa


def rifinisci_con_blender(stl: Path, altezza_mm: float = 100, base: bool = False, facce: int = 170000) -> bool:
    """Blender in sottofondo (senza finestre): toglie i difetti che rovinano una stampa, lo chiude se serve e
    (base=True) gli mette il piedistallo. facce: quante tenerne al massimo. False se Blender non c'è o non ce l'ha
    fatta."""
    global ultimo_stagno
    ultimo_stagno = None
    blender = trova_blender()
    if not blender:
        return False
    script = stl.with_suffix(".rifinitura.py")
    script.write_text(RIFINITURA_BLENDER, encoding="utf-8")
    rifinito = stl.with_name(stl.stem + "_rifinito.stl")
    try:
        # priorità bassa: se intanto l'utente usa il PC (o gioca), Blender gli lascia il passo
        r = subprocess.run([blender, "--background", "--factory-startup", "--python", str(script), "--", str(stl),
                            str(rifinito), f"{float(altezza_mm):.1f}", "1" if base else "0", str(int(facce))],
                           capture_output=True, text=True, timeout=600,
                           creationflags=SENZA_FINESTRA | subprocess.BELOW_NORMAL_PRIORITY_CLASS)
        if r.returncode == 0 and rifinito.exists() and rifinito.stat().st_size > 1000:
            rifinito.replace(stl)
            esito = re.search(r"STAGNO=(\d)", r.stdout or "")
            ultimo_stagno = bool(int(esito.group(1))) if esito else None
            facce = re.search(r"FACCE=(\d+)", r.stdout or "")
            log.info("Blender: modello %s, %s facce", "chiuso" if ultimo_stagno else "NON chiuso",
                     facce.group(1) if facce else "?")
            return True
        log.warning("Blender non ha rifinito il modello: %s", (r.stderr or r.stdout)[-600:])
        return False
    except subprocess.TimeoutExpired:  # (subprocess.run chiude Blender da solo): resta il modello com'era
        log.warning("Blender ci mette troppo a rifinire il modello: lo lascio com'è")
        return False
    finally:
        script.unlink(missing_ok=True)
        rifinito.unlink(missing_ok=True)


def apri_in_blender(percorso: str | Path) -> bool:
    """Apre il modello in Blender per modificarlo a mano (solo quando l'utente lo chiede)."""
    blender = trova_blender()
    if not blender or not Path(percorso).exists():
        return False
    p = str(Path(percorso)).replace("\\", "/")
    importa = "bpy.ops.wm.stl_import" if p.lower().endswith(".stl") else "bpy.ops.import_scene.gltf"
    subprocess.Popen([blender, "--python-expr",
                      f"import bpy; bpy.ops.wm.read_factory_settings(use_empty=True); {importa}(filepath=r'{p}')"])
    return True


def _pittore(cosa: str):
    """Chi dipinge un lato nascosto di un modello 3D (vedi colori_3d.colora): il generatore di immagini, partendo dal
    modello com'è colorato finora. Restituisce None quando non può (scheda video occupata, una partita)."""
    from . import colori_3d

    def dipingi(vista: Image.Image, da_dove: str, quanto: float):
        file = _nome_file("lato", "png")
        vista.save(file)
        try:
            r = httpx.post(f"http://127.0.0.1:{config.VOCE_LOCALE_PORTA}/immagine", timeout=600, json={
                "descrizione": colori_3d.frase_lato(cosa, da_dove), "formato": "quadrato", "seme": 5,
                "riferimento": str(file), "forza": quanto})
            if r.status_code != 200:
                log.info("Lato del modello non dipinto (%s): %s", r.status_code, r.text[:120])
                return None
            return Image.open(io.BytesIO(r.content)).convert("RGB")
        finally:
            file.unlink(missing_ok=True)

    return dipingi


async def modello_3d_ia(descrizione: str, richiesta: str = "", altezza_mm: float = 100,
                        immagine: str | Path | None = None, base: bool = False, foto_vera: bool = False,
                        dritta: bool = False) -> dict:
    """{"stl", "glb", "immagine", "misure_mm", "blender", "stagno", "base"}: il modello 3D dalla descrizione (o da
    un'immagine). base=True: con il piedistallo. foto_vera: è una foto dell'utente (si raddrizza e si ritaglia prima);
    dritta: il telefono l'ha già raddrizzata."""
    if not voce.locale_installata():
        raise RuntimeError("serve il programma della scheda video di Morgana (installalo dal pannello Voci)")
    await asyncio.to_thread(voce.avvia_locale)
    stato = await voce.stato_locale() if await voce.server_locale_pronto(40) else None
    if not (stato or {}).get("modello3d"):
        raise RuntimeError("sto ancora scaricando il modello per il 3D (circa 8 GB, si scarica da solo in "
                           "sottofondo): riprova più tardi, oppure per un pezzo tecnico uso OpenSCAD")
    cosa = "" if foto_vera else descrizione
    if immagine is None:
        immagine = await genera_immagine(descrizione, "quadrato", richiesta=(
            f"{richiesta} (è l'immagine da cui fare un modello 3D: un solo oggetto intero su sfondo bianco)"
            if richiesta else ""), suffisso=PER_IL_3D, definita=False)
        cosa = ultima_descrizione or descrizione
    # il nome dei file (a parte da «base», che dice solo se mettere il piedistallo)
    file_base = _nome_file(_slug(descrizione.split(",")[0]), "3d").with_suffix("")
    # la voce resta sulla scheda video: il 3D lavora a pezzi e le sta accanto
    async with giochi_attivi.Lavoro(), httpx.AsyncClient(timeout=1800) as c:  # di solito 1-3 minuti; la prima volta carica il modello
        r = await c.post(f"http://127.0.0.1:{config.VOCE_LOCALE_PORTA}/modello3d",
                         json={"immagine": str(immagine), "uscita": str(file_base), "altezza_mm": altezza_mm,
                               "foto_vera": foto_vera, "dritta": dritta})
    if r.status_code != 200:
        raise RuntimeError(f"il modello 3D non è riuscito: {r.text[:300]}")
    esito = r.json()
    stl, foto = Path(esito["stl"]), esito.get("foto") or {}
    base = base and not foto.get("busto")  # un busto ha già il suo piedistallo
    blender = await asyncio.to_thread(rifinisci_con_blender, stl, altezza_mm, base,
                                      220000 if foto.get("persona") else 170000)  # un viso merita più dettaglio
    stagno = ultimo_stagno if blender else esito.get("stagno")
    misure = esito["misure_mm"]
    if blender:
        misure = _misure_stl(stl) or misure  # con il piedistallo è un po' più largo e più alto
    colori = None
    try:  # i colori veri, ripresi dall'immagine da cui è nato (vedi colori_3d): li mostra il visore 3D
        from . import colori_3d

        # i lati che l'immagine non mostra li dipinge il generatore di immagini (di una persona vera no: il suo aspetto
        # non si inventa, si sfumano solo i colori che ci sono)
        pittore = None if foto.get("persona") else _pittore(cosa)
        async with giochi_attivi.Lavoro():
            colori = await asyncio.to_thread(colori_3d.colora, stl, Path(foto.get("file") or esito.get("ritaglio") or immagine),
                                             foto.get("piedistallo") or bool(base and blender), foto.get("vista"), pittore)
    except Exception as e:  # noqa: BLE001
        log.info("Colori del modello 3D non riusciti: %s", e)
    for ritaglio in (foto.get("file"), esito.get("ritaglio")):  # serviva solo a questo
        if ritaglio:
            Path(ritaglio).unlink(missing_ok=True)
    log.info("Modello 3D (IA%s): %s, %s mm, stagno=%s, colori=%s", " + Blender" if blender else "", stl.name, misure,
             stagno, "sì" if colori else "no")
    return {"stl": stl, "glb": Path(esito["glb"]), "immagine": Path(immagine), "misure_mm": misure,
            "blender": blender, "stagno": stagno, "base": bool(base and blender), "colori": colori, "foto": foto}


def dai_nome(fatto: dict, nome: str) -> dict:
    """Il nome dei file di un modello appena fatto, quando cosa sia si scopre dopo (una foto del telefono)."""
    vecchio, nuovo = fatto["stl"].stem, _nome_file(_slug(nome), "3d").stem
    fatto = dict(fatto)
    for chiave in ("stl", "glb", "colori"):
        file = fatto.get(chiave)
        if not file or not Path(file).name.startswith(vecchio + "."):
            continue
        try:
            fatto[chiave] = Path(file).replace(Path(file).with_name(nuovo + Path(file).name[len(vecchio):]))
        except OSError as e:
            log.info("Nome del modello non cambiato: %s", e)
    return fatto


def stima_stampa(stl: Path) -> dict | None:
    """Quanto filamento (PLA) e quanto tempo, circa, con le impostazioni più comuni (pareti 2-3, riempimento 15%,
    strato 0,2 mm). Solo un'idea: il numero giusto lo dà lo slicer. None se il modello non è un solido chiuso."""
    try:
        dati = stl.read_bytes()
        n = int(np.frombuffer(dati[80:84], dtype="<u4")[0])
        t = np.frombuffer(dati[84:84 + n * 50], dtype=[("n", "<f4", (3,)), ("v", "<f4", (9,)), ("a", "<u2")])["v"]
        t = t.reshape(-1, 3, 3).astype(np.float64)
        volume = abs(np.einsum("ij,ij->i", t[:, 0], np.cross(t[:, 1], t[:, 2])).sum()) / 6000.0  # cm³
        superficie = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1).sum() / 200.0  # cm²
    except Exception:  # noqa: BLE001
        return None
    if volume <= 0.05:
        return None
    # pareti (circa 1,2 mm su tutta la superficie, non più del pezzo intero) + 15% del resto
    pareti = min(volume, superficie * 0.12)
    grammi = (pareti + (volume - pareti) * 0.15) * 1.24
    ore = max(0.3, grammi / 11.0)  # una stampante comune fa circa 10-12 g all'ora
    return {"grammi": int(round(float(grammi))), "ore": round(float(ore), 1), "volume_cm3": round(float(volume), 1)}


def stima_a_parole(stl: Path) -> str:
    s = stima_stampa(stl)
    if not s:
        return ""
    ore = s["ore"]
    tempo = f"{round(ore * 60)} minuti" if ore < 1 else f"{ore:.1f} ore".replace(".0 ", " ").replace(".", ",")
    return f" Per stamparlo servono circa {s['grammi']} g di PLA e {tempo} (stima: il numero giusto lo dà lo slicer)."


def _misure_stl(stl: Path) -> list[float] | None:
    """Larghezza, profondità e altezza (mm) di un STL binario."""
    try:
        dati = stl.read_bytes()
        n = int(np.frombuffer(dati[80:84], dtype="<u4")[0])
        tri = np.frombuffer(dati[84:84 + n * 50], dtype=[("n", "<f4", (3,)), ("v", "<f4", (9,)), ("a", "<u2")])
        v = tri["v"].reshape(-1, 3)
        return [round(float(x), 1) for x in (v.max(axis=0) - v.min(axis=0))]
    except Exception:  # noqa: BLE001
        return None


# --- Modelli 3D da codice (OpenSCAD) ------------------------------------------------
CARTELLA_OPENSCAD = config.MODELLI_LOCALI.parent / "openscad"  # versione portatile, senza installazione


def trova_openscad() -> str | None:
    portatili = sorted(CARTELLA_OPENSCAD.glob("*/openscad.exe"), reverse=True)  # la più recente per prima
    candidati = [
        config.OPENSCAD_PERCORSO,
        *map(str, portatili),
        shutil.which("openscad"),
        r"C:\Program Files\OpenSCAD\openscad.exe",
        r"C:\Program Files (x86)\OpenSCAD\openscad.exe",
        r"C:\Program Files\OpenSCAD (Nightly)\openscad.exe",
    ]
    for c in candidati:
        if c and Path(c).exists():
            return c
    return None


def _openscad(nome: str, codice: str) -> tuple[Path | None, Path, str | None]:
    base = _nome_file(_slug(nome), "scad")
    base.write_text(codice, encoding="utf-8")
    eseguibile = trova_openscad()
    if not eseguibile:
        return None, base, "OPENSCAD_NON_INSTALLATO"
    stl = base.with_suffix(".stl")
    r = subprocess.run(
        [eseguibile, "-o", str(stl), str(base)],
        capture_output=True, text=True, timeout=300, creationflags=SENZA_FINESTRA,
    )
    if r.returncode != 0 or not stl.exists():
        return None, base, (r.stderr or r.stdout or "errore sconosciuto")[-1500:]
    return stl, base, None


async def modello_da_codice(nome: str, codice: str):
    return await asyncio.to_thread(_openscad, nome, codice)


# --- Modelli 3D da immagine (rilievo o litofania) -------------------------------------
def immagine_a_stl(percorso_immagine: str | Path, tipo: str = "litofania", larghezza_mm: float = 100) -> Path:
    """Trasforma una foto in un modello stampabile.
    - litofania: lastra sottile che, illuminata da dietro, mostra la foto (scuro = più spesso)
    - rilievo: bassorilievo, le parti chiare sono più alte
    """
    larghezza_mm = max(20.0, min(float(larghezza_mm or 100), 250.0))
    img = Image.open(percorso_immagine).convert("L")
    passo = 0.4 if larghezza_mm <= 120 else larghezza_mm / 300  # millimetri per pixel
    px_w = int(larghezza_mm / passo)
    px_h = max(2, int(px_w * img.height / img.width))
    a = np.asarray(img.resize((px_w, px_h), Image.LANCZOS), dtype=np.float32) / 255.0
    if tipo == "rilievo":
        z = 2.0 + a * 3.0
    else:
        z = 0.8 + (1.0 - a) * 2.4
    z = np.flipud(z)  # la parte alta dell'immagine va verso +Y
    destinazione = _nome_file(f"{tipo}", "stl")
    _scrivi_stl(_triangoli_da_altezze(z, passo), destinazione)
    return destinazione


def _triangoli_da_altezze(z: np.ndarray, passo: float) -> np.ndarray:
    """Superficie chiusa (stampabile): sopra la mappa di altezze, sotto un piano, ai lati le pareti."""
    righe, colonne = z.shape
    X, Y = np.meshgrid(np.arange(colonne) * passo, np.arange(righe) * passo)
    sopra = np.stack([X, Y, z], axis=-1)
    sotto = np.stack([X, Y, np.zeros_like(z)], axis=-1)
    blocchi = []

    def griglia(v, su: bool):
        a, b, c, d = v[:-1, :-1], v[:-1, 1:], v[1:, :-1], v[1:, 1:]
        if su:
            blocchi.extend([np.stack([a, b, d], -2), np.stack([a, d, c], -2)])
        else:
            blocchi.extend([np.stack([a, d, b], -2), np.stack([a, c, d], -2)])

    def parete(pT, qT, p0, q0, verso: bool):
        if verso:
            blocchi.extend([np.stack([p0, q0, qT], -2), np.stack([p0, qT, pT], -2)])
        else:
            blocchi.extend([np.stack([q0, p0, pT], -2), np.stack([q0, pT, qT], -2)])

    griglia(sopra, True)
    griglia(sotto, False)
    parete(sopra[0, :-1], sopra[0, 1:], sotto[0, :-1], sotto[0, 1:], True)        # davanti
    parete(sopra[-1, :-1], sopra[-1, 1:], sotto[-1, :-1], sotto[-1, 1:], False)   # dietro
    parete(sopra[:-1, 0], sopra[1:, 0], sotto[:-1, 0], sotto[1:, 0], False)       # sinistra
    parete(sopra[:-1, -1], sopra[1:, -1], sotto[:-1, -1], sotto[1:, -1], True)    # destra
    return np.concatenate([b.reshape(-1, 3, 3) for b in blocchi])


def _scrivi_stl(triangoli: np.ndarray, percorso: Path):
    t = triangoli.astype(np.float32)
    normali = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    lunghezze = np.linalg.norm(normali, axis=1, keepdims=True)
    normali = normali / np.where(lunghezze == 0, 1, lunghezze)
    dati = np.zeros(len(t), dtype=[("n", "<f4", (3,)), ("v", "<f4", (9,)), ("a", "<u2")])
    dati["n"] = normali
    dati["v"] = t.reshape(-1, 9)
    with open(percorso, "wb") as f:
        f.write(b"STL creato da Morgana".ljust(80, b" "))
        f.write(np.uint32(len(t)).tobytes())
        f.write(dati.tobytes())


# --- I pezzi di un modello 3D: il nome vero e a cosa serve ognuno (per l'ologramma) --------------------------------
# I file STL non hanno nomi («Pezzo 1, 2…»). La pagina dell'ologramma prepara un'immagine sola: nel riquadro 0 il
# modello intero, negli altri lo stesso modello con un pezzo alla volta in arancione. Un cervello che vede dice cos'è
# l'oggetto e, per ogni riquadro, il nome del pezzo e a cosa serve. La risposta resta salvata: la volta dopo è subito
# pronta, senza consumare altro.
PEZZI_3D = (
    "This picture is a contact sheet of renders of ONE 3D model, with a number in the corner of each tile. Tile 0 "
    "shows the whole model in grey.{altri}\nModel file name: «{modello}». Part names found in the file (often generic "
    "or missing): {nomi}.\n"
    "Identify the object{cosa}. Reply ONLY with JSON: "
    '{{"oggetto": {{"nome": "...", "funzione": "..."}}, "pezzi": [{{"n": 1, "nome": "...", "funzione": "..."}}]}}\n'
    'Write in Italian. "nome": 1 to 3 words, the usual name of that object or part (e.g. «Ruota anteriore», '
    '«Coperchio», «Staffa di fissaggio», «Braccio sinistro»); a meaningful file name may be used, translated. '
    '"funzione": what it does or what it is for, at most 12 plain words. If unsure, give the most likely answer and '
    'start the function with «Probabilmente». No brands.')
PEZZI_FILE = config.DATI / "pezzi_ologrammi.json"
MAX_PEZZI_SALVATI = 600


def _pulisci_testo(testo, massimo: int) -> str:
    t = re.sub(r"\s+", " ", str(testo or "")).strip().strip("\"'«»").strip()
    return (t[:1].upper() + t[1:])[:massimo] if t else ""


async def riconosci_pezzi(immagine_b64: str, nome_modello: str, nomi: list[str]) -> dict | None:
    """{"oggetto": {"nome", "funzione"}, "pezzi": [{"n", "nome", "funzione"}]} oppure None (nessun cervello che vede,
    o una risposta senza senso)."""
    import json as _json

    n = len(nomi)
    testo = PEZZI_3D.format(
        altri=(f" Tiles 1 to {n} show the same model with ONE part highlighted in orange (the rest faint)." if n > 1
               else ""),
        modello=_pulisci_testo(nome_modello, 80) or "?",
        nomi=", ".join(f"{i + 1}: {_pulisci_testo(x, 40)}" for i, x in enumerate(nomi)) if n > 1 else "-",
        cosa=" and every highlighted part (one entry per tile, n = tile number)" if n > 1
        else ' and say what it is for ("pezzi" can be empty)')
    try:
        msg, provider = await asyncio.wait_for(llm.chat([{"role": "user", "content": [
            {"type": "text", "text": testo},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{immagine_b64}"}}]}],
            visione=True, max_token=1200, temperatura=0.2, attesa=40, locale=False), 90)
        trovato = re.search(r"\{.*\}", msg.content or "", re.S)
        dati = _json.loads(trovato.group(0)) if trovato else {}
    except Exception as e:  # noqa: BLE001
        log.info("Pezzi del modello non riconosciuti: %s", e)
        return None
    oggetto = dati.get("oggetto") if isinstance(dati.get("oggetto"), dict) else {}
    esito = {"oggetto": {"nome": _pulisci_testo(oggetto.get("nome"), 50),
                         "funzione": _pulisci_testo(oggetto.get("funzione"), 160)}, "pezzi": []}
    visti = set()
    for p in dati.get("pezzi") or []:
        try:
            k = int(p.get("n"))
        except (AttributeError, TypeError, ValueError):
            continue
        nome = _pulisci_testo(p.get("nome"), 40)
        if 1 <= k <= n and nome and k not in visti:
            visti.add(k)
            esito["pezzi"].append({"n": k, "nome": nome, "funzione": _pulisci_testo(p.get("funzione"), 140)})
    if not esito["oggetto"]["nome"] and not esito["pezzi"]:
        return None
    log.info("Pezzi del modello «%s» riconosciuti (%s): %s; %d pezzi", nome_modello[:60], provider,
             esito["oggetto"]["nome"], len(esito["pezzi"]))
    return esito


# La scheda di ogni componente: di che cosa è fatto di solito, come è fissato, come si toglie, come funziona, a che cosa stare
# attenti. Si scrive dai nomi e dalle funzioni (riconosci_pezzi li ha già trovati), una volta sola per modello
SCHEDE_3D = """Sei un tecnico che spiega a una persona curiosa, in italiano semplice, i componenti di un oggetto che sta guardando in 3D.
Oggetto: {oggetto}{funzione}
Componenti (numero: nome, a cosa serve, quanti, misure in mm nel modello):
{elenco}

Per OGNI numero scrivi quello che vale di solito per quel componente in un oggetto così. Frasi brevi (al massimo 15 parole), concrete,
senza ripetere il nome né a cosa serve. Se una cosa non ha senso per quel componente (un atomo, una parte di statua) o non la sai, lascia "".
Non inventare sigle, coppie di serraggio, codici o quantità precise.
- materiale: il materiale più probabile, 1-4 parole (es. "Alluminio", "Plastica ABS")
- densita: la sua densità in g/cm3 (numero; 0 se non ha senso)
- fissaggio: con che cosa sta attaccato agli altri
- smontaggio: come si toglie, con quale attrezzo
- funzionamento: come fa il suo lavoro
- attenzione: un rischio vero nel toccarlo o smontarlo (corrente, molle, spigoli, calore), solo se c'è
- curiosita: un fatto vero e interessante, solo se ne sei sicuro
E per l'oggetto intero: funzionamento (come funziona nell'insieme), materiale (il principale), attrezzi (quelli che servono per
smontarlo, es. "Cacciavite a croce, pinza"), consiglio (uno, per smontarlo e rimontarlo bene), attenzione (solo se c'è un rischio vero),
parti (di che cosa è fatto quello vero: da 2 a 8 componenti, i più importanti, con quanti ce ne sono e a cosa servono in 3-6 parole;
lista vuota se è davvero di un pezzo solo o se è una persona, un animale, un personaggio).

Rispondi SOLO con JSON:
{{"oggetto": {{"funzionamento": "", "materiale": "", "attrezzi": "", "consiglio": "", "attenzione": "", "parti": [{{"nome": "", "quanti": 1, "serve": ""}}]}},
 "schede": [{{"n": 1, "materiale": "", "densita": 0, "fissaggio": "", "smontaggio": "", "funzionamento": "", "attenzione": "", "curiosita": ""}}]}}"""
CAMPI_SCHEDA = {"materiale": 45, "fissaggio": 130, "smontaggio": 150, "funzionamento": 170, "attenzione": 140, "curiosita": 170}
_NIENTE = re.compile(r"^(?:n/?a|nessun[oa]?|non (?:applicabile|noto|specificato|pertinente)|sconosciut[oa]|-+|null|none)?[.!]?$", re.I)


def _campo(d: dict, chiave: str, massimo: int) -> str:
    t = _pulisci_testo(d.get(chiave), 400)
    if _NIENTE.match(t):
        return ""
    if len(t) > massimo:  # tagliato alla fine di una parola
        t = t[:massimo].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"
    return t


async def schede_pezzi(oggetto: str, funzione: str, pezzi: list[dict]) -> dict | None:
    """{"oggetto": {...}, "schede": [{"n", "materiale", "densita", ...}]} oppure None. `pezzi`: [{nome, funzione, quanti, misure}]."""
    import json as _json

    righe = []
    for i, p in enumerate(pezzi, 1):
        misure = " x ".join(f"{m:g}" for m in p.get("misure") or [])
        righe.append(f"{i}: {_pulisci_testo(p.get('nome'), 40)}" + (f", {_pulisci_testo(p.get('funzione'), 140)}" if p.get("funzione") else "")
                     + (f", ce ne sono {p['quanti']}" if p.get("quanti", 1) > 1 else "") + (f", {misure}" if misure else ""))
    testo = SCHEDE_3D.format(oggetto=_pulisci_testo(oggetto, 80) or "?", funzione=f" ({_pulisci_testo(funzione, 160)})" if funzione else "",
                             elenco="\n".join(righe))
    try:
        msg, provider = await asyncio.wait_for(llm.chat([{"role": "user", "content": testo}], max_token=min(6000, 900 + 260 * len(pezzi)),
                                                        temperatura=0.3, attesa=40, locale=False), 100)
        trovato = re.search(r"\{.*\}", msg.content or "", re.S)
        dati = _json.loads(trovato.group(0)) if trovato else {}
    except Exception as e:  # noqa: BLE001
        log.info("Schede dei componenti non riuscite: %s", e)
        return None
    if not isinstance(dati, dict):
        return None
    tutto = dati.get("oggetto") if isinstance(dati.get("oggetto"), dict) else {}
    esito = {"oggetto": {"funzionamento": _campo(tutto, "funzionamento", 220), "materiale": _campo(tutto, "materiale", 45),
                         "attrezzi": _campo(tutto, "attrezzi", 110), "consiglio": _campo(tutto, "consiglio", 170),
                         "attenzione": _campo(tutto, "attenzione", 140), "parti": []}, "schede": []}
    for x in (tutto.get("parti") if isinstance(tutto.get("parti"), list) else [])[:8]:
        if isinstance(x, dict) and _campo(x, "nome", 40):
            quanti = int(x["quanti"]) if str(x.get("quanti") or "").isdigit() else 1
            esito["oggetto"]["parti"].append({"nome": _campo(x, "nome", 40), "quanti": max(1, min(quanti, 9999)), "serve": _campo(x, "serve", 60)})
    if len(esito["oggetto"]["parti"]) < 2:
        esito["oggetto"]["parti"] = []
    visti = set()
    for s in dati.get("schede") if isinstance(dati.get("schede"), list) else []:
        try:
            n = int(s.get("n"))
        except (AttributeError, TypeError, ValueError):
            continue
        if not 1 <= n <= len(pezzi) or n in visti:
            continue
        scheda = {k: _campo(s, k, massimo) for k, massimo in CAMPI_SCHEDA.items()}
        try:
            densita = float(str(s.get("densita") or 0).replace(",", "."))
        except ValueError:
            densita = 0.0
        scheda["densita"] = round(densita, 2) if 0.02 <= densita <= 22.6 and scheda["materiale"] else 0
        if any(scheda[k] for k in CAMPI_SCHEDA):
            visti.add(n)
            esito["schede"].append({"n": n, **scheda})
    if not esito["schede"]:
        return None
    log.info("Schede dei componenti di «%s» (%s): %d di %d", str(oggetto)[:60], provider, len(esito["schede"]), len(pezzi))
    return esito


def pezzi_salvati(chiave: str) -> dict | None:
    import json as _json

    try:
        return _json.loads(PEZZI_FILE.read_text(encoding="utf-8")).get(chiave)
    except (OSError, ValueError, AttributeError):
        return None


def salva_pezzi(chiave: str, esito: dict) -> None:
    """Le risposte più recenti restano (al massimo MAX_PEZZI_SALVATI modelli)."""
    import json as _json

    try:
        tutti = _json.loads(PEZZI_FILE.read_text(encoding="utf-8"))
        if not isinstance(tutti, dict):
            tutti = {}
    except (OSError, ValueError):
        tutti = {}
    tutti.pop(chiave, None)
    tutti[chiave] = esito
    tutti = dict(list(tutti.items())[-MAX_PEZZI_SALVATI:])
    temporaneo = PEZZI_FILE.with_suffix(".tmp")
    temporaneo.write_text(_json.dumps(tutti, ensure_ascii=False), encoding="utf-8")
    temporaneo.replace(PEZZI_FILE)
