"""Il programma della scheda video di Morgana: immagini (Z-Image), video (LTX), modelli 3D (TripoSG), sfondi tolti.

Gira in un ambiente Python separato (in AppData\\Local\\Morgana\\voce_locale, fuori da OneDrive): Morgana lo avvia da
sola e gli chiede i lavori su http://127.0.0.1:<porta>. Si chiude quando si chiude Morgana.
La voce (Qwen3-TTS) sta nel suo programma, voce_qwen_server.py.
"""
import argparse
import ctypes
import gc
import io
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from voce_comune import (chiamata_di_morgana, codifica_utf8, niente_rallentamenti, precedenza_alla_voce,
                         server_unico, sorveglia_morgana)

codifica_utf8()
parser = argparse.ArgumentParser()
parser.add_argument("--porta", type=int, default=8766)
parser.add_argument("--genitore", type=int, default=0)
parser.add_argument("--modelli", default="")
args = parser.parse_args()
if args.modelli:
    os.environ["HF_HOME"] = args.modelli  # i modelli scaricati restano nella cartella della voce locale
os.environ["HF_HUB_DISABLE_XET"] = "1"  # il download «xet» su questo PC si fermava: quello classico riprende da solo

import numpy as np  # noqa: E402
import torch  # noqa: E402

_errore = ""  # l'ultimo errore grave (lo si vede in /stato)


# --- La RAM ------------------------------------------------------------------------------
# I modelli stanno nella RAM e salgono sulla scheda a pezzi. Dove ce n'è tanta restano tutti pronti; se per il prossimo non
# basta, quelli che adesso non servono si lasciano andare, e si ricaricano quando tornano utili. Prima, un'immagine
# chiesta subito dopo un video faceva finire la memoria e il programma si spegneva di colpo (prova: con 64 GB)
# Quanta ne serve nel momento peggiore, misurata: caricando le immagini si arriva a 39 (poi restano 18), con i video a 36.
# Quella di un modello lasciato andare resta al programma, che la riusa per il prossimo: i due picchi non si sommano
RAM_GB = {"immagini": 40, "video": 36, "3D": 10}


def ram_libera_gb() -> float:
    """GB che si possono prendere davvero: la RAM libera, o quanto Windows può ancora promettere se è meno."""
    if sys.platform != "win32":
        try:
            return os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 2**30
        except (ValueError, OSError, AttributeError):
            return 1e6

    class Stato(ctypes.Structure):
        _fields_ = [("lunghezza", ctypes.c_ulong), ("carico", ctypes.c_ulong)] + [
            (n, ctypes.c_ulonglong) for n in ("tutta", "libera", "promessa", "da_promettere", "v", "vl", "x")]

    stato = Stato(ctypes.sizeof(Stato))
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stato)):
        return 1e6
    return min(stato.libera, stato.da_promettere) / 2**30


def leggi_di_fila(*percorsi: str) -> None:
    """Porta i pesi dal disco alla memoria di Windows leggendoli di seguito. Il caricamento li prende a pezzetti sparsi, e
    su un disco normale 9 GB così ci mettevano minuti. Se ci sono già, è questione di un secondo o due."""
    file = []
    for p in percorsi:
        if os.path.isdir(p):
            file += [os.path.join(p, n) for n in sorted(os.listdir(p)) if n.endswith(".safetensors")]
        elif p and os.path.isfile(p):
            file.append(p)
    try:
        if ram_libera_gb() < sum(os.path.getsize(f) for f in file) / 2**30 + 4:
            return  # non resterebbero in memoria: sarebbe tempo perso
        pezzo, inizio, letti = bytearray(16 * 2**20), time.time(), 0
        for f in file:
            with open(f, "rb", buffering=0) as aperto:
                while n := aperto.readinto(pezzo):
                    letti += n
        if time.time() - inizio > 5:
            print(f"letti {letti / 2**30:.1f} GB dal disco in {time.time() - inizio:.0f}s", flush=True)
    except OSError as e:
        print(f"lettura di fila non riuscita ({e}): si carica come al solito", flush=True)


def fai_posto_in_ram(per: str) -> None:
    """Prima di caricare `per`: se la RAM non basta, via gli altri modelli."""
    global _immagini, _z_image, _modifica, _ultimo_uso_immagini, _triposg, _rmbg, _video
    libera = ram_libera_gb()
    if libera >= RAM_GB[per]:
        return
    via = []
    if per != "video" and _video is not None:
        _video = None
        via.append("video")
    if per != "immagini" and _immagini is not None:
        _immagini, _modifica, _ultimo_uso_immagini = None, None, 0.0
        via.append("immagini")
    if per != "3D" and _triposg is not None:
        _triposg = _rmbg = None
        via.append("3D")
    if via:
        gc.collect()
        torch.cuda.empty_cache()
        torch._C._host_emptyCache()  # anche la RAM «bloccata» per i trasferimenti verso la scheda
    print(f"RAM: per {per} ne servono {RAM_GB[per]} GB, liberi {libera:.0f}"
          + (f": lasciati andare {', '.join(via)}, ora {ram_libera_gb():.0f}" if via else ""), flush=True)


# --- Immagini (scheda video) -------------------------------------------------------------
# Z-Image-Turbo (Tongyi-MAI, licenza Apache 2.0): segue la descrizione come le IA online (capisce frasi lunghe e
# dettagliate, scrive anche le scritte), 1024 pixel in 8 passi. I pesi stanno in RAM "compressi" a 8 bit (fp8) e
# salgono sulla scheda video un blocco alla volta: così ci sta negli 8 GB insieme alla voce Qwen.
# Finché non è scaricato si usa il vecchio Stable Diffusion 1.5 (DreamShaper 8).
_immagini = None
_z_image = False  # True: _immagini è Z-Image-Turbo
_ultimo_uso_immagini = 0.0
# RLock e non Lock: il 3D e il video, con la scheda video già presa, chiamano immagini_nella_ram() che la riprende.
# Con un Lock normale restavano fermi per sempre ad aspettare sé stessi (le prove, ferme 20 minuti)
_lock_immagini = threading.RLock()
MODELLO_IMMAGINI = "Tongyi-MAI/Z-Image-Turbo"
MODELLO_IMMAGINI_VECCHIO = "Lykon/dreamshaper-8"
NEGATIVO = "blurry, lowres, deformed, bad anatomy, extra limbs, text, watermark, signature"
MISURE = {"quadrato": (1024, 1024), "orizzontale": (1280, 720), "verticale": (720, 1280),
          "foto": (1200, 800), "ritratto": (896, 1120), "panorama": (1536, 656)}


# il "disegnatore" a 16 bit in un file solo (12 GB) dal repository di ComfyUI: gli stessi pesi di quello ufficiale
# a 32 bit (25 GB), che tanto la scheda video usa a 16 bit; metà download
DISEGNATORE_16BIT = ("Comfy-Org/Z-Image-Turbo", "split_files/diffusion_models/z_image_turbo_bf16.safetensors")
FILE_Z_IMAGE = ["*.json", "tokenizer/*", "text_encoder/*.safetensors", "vae/*.safetensors"]  # quelli che servono
_z_trovato: tuple[str, str] = ("", "")


def _completo(radice: str, indice: str) -> bool:
    """Tutti i pezzi elencati nell'indice di un modello ci sono."""
    try:
        with open(os.path.join(radice, indice), encoding="utf-8") as f:
            pezzi = set(json.load(f)["weight_map"].values())
    except (OSError, ValueError, KeyError):
        return False
    return all(os.path.exists(os.path.join(radice, os.path.dirname(indice), p)) for p in pezzi)


def cartella_z_image() -> tuple[str, str]:
    """(cartella di Z-Image-Turbo, file del disegnatore a 16 bit o "") se il download è completo, ("", "") se no."""
    global _z_trovato
    from huggingface_hub import hf_hub_download, snapshot_download

    if _z_trovato[0]:
        return _z_trovato
    try:
        radice = os.path.abspath(snapshot_download(MODELLO_IMMAGINI, local_files_only=True, allow_patterns=FILE_Z_IMAGE))
    except Exception:  # noqa: BLE001
        return "", ""
    if not (_completo(radice, "text_encoder/model.safetensors.index.json")
            and os.path.exists(os.path.join(radice, "vae", "diffusion_pytorch_model.safetensors"))):
        return "", ""
    try:
        disegnatore = hf_hub_download(*DISEGNATORE_16BIT, local_files_only=True)
    except Exception:  # noqa: BLE001
        disegnatore = ""
    if disegnatore or _completo(radice, "transformer/diffusion_pytorch_model.safetensors.index.json"):
        _z_trovato = (radice, disegnatore)
    return _z_trovato


def _carica_z_image(cartella: str, disegnatore: str):
    fai_posto_in_ram("immagini")
    from diffusers import ZImagePipeline, ZImageTransformer2DModel
    from diffusers.hooks import apply_group_offloading, apply_layerwise_casting

    gpu, cpu = torch.device("cuda"), torch.device("cpu")

    def comprimi(parte):
        """Pesi a 8 bit (si calcola comunque a 16): metà memoria, qualità quasi identica. Poi un blocco alla volta sulla
        scheda video, e il successivo arriva mentre si calcola il precedente."""
        if hasattr(parte, "enable_layerwise_casting"):  # il disegnatore sa quali suoi pezzi delicati restano a 16 bit
            parte.enable_layerwise_casting(storage_dtype=torch.float8_e4m3fn, compute_dtype=torch.bfloat16)
        else:
            apply_layerwise_casting(parte, storage_dtype=torch.float8_e4m3fn, compute_dtype=torch.bfloat16)
        gc.collect()
        apply_group_offloading(parte, onload_device=gpu, offload_device=cpu, offload_type="block_level",
                               num_blocks_per_group=1, use_stream=True)
        gc.collect()

    # prima si comprime il disegnatore, poi si carica il lettore: insieme, a 16 bit, il picco era di 46 GB
    leggi_di_fila(disegnatore or os.path.join(cartella, "transformer"))
    if disegnatore:
        disegno = ZImageTransformer2DModel.from_single_file(
            disegnatore, config=cartella, subfolder="transformer", torch_dtype=torch.bfloat16, local_files_only=True)
    else:
        disegno = ZImageTransformer2DModel.from_pretrained(cartella, subfolder="transformer", torch_dtype=torch.bfloat16,
                                                           local_files_only=True)
    comprimi(disegno)
    leggi_di_fila(os.path.join(cartella, "text_encoder"))
    pipe = ZImagePipeline.from_pretrained(cartella, torch_dtype=torch.bfloat16, local_files_only=True, transformer=disegno)
    comprimi(pipe.text_encoder)
    pipe.vae.to(gpu)
    pipe.vae.enable_tiling()  # l'immagine finale si "sviluppa" a riquadri: meno memoria, accanto alla voce
    print(f"immagini: precedenza alla voce su {precedenza_alla_voce(pipe.transformer, pipe.text_encoder)} blocchi",
          flush=True)
    return pipe


def _carica_vecchio():
    from diffusers import DPMSolverMultistepScheduler, StableDiffusionPipeline

    try:
        pipe = StableDiffusionPipeline.from_pretrained(MODELLO_IMMAGINI_VECCHIO, torch_dtype=torch.float16, variant="fp16")
    except Exception:  # noqa: BLE001
        pipe = StableDiffusionPipeline.from_pretrained(MODELLO_IMMAGINI_VECCHIO, torch_dtype=torch.float16)
    pipe.scheduler = DPMSolverMultistepScheduler.from_config(
        pipe.scheduler.config, use_karras_sigmas=True, algorithm_type="dpmsolver++", final_sigmas_type="sigma_min")
    return pipe


def _misura(formato: str, larghezza: int, altezza: int) -> tuple[int, int]:
    if formato not in MISURE:
        formato = "orizzontale" if larghezza > altezza * 1.2 else "verticale" if altezza > larghezza * 1.2 else "quadrato"
    return MISURE[formato]


_modifica = None  # lo stesso Z-Image, per «modifica l'immagine di prima» (parte da quella invece che da zero)


def _misura_di(immagine) -> tuple[int, int]:
    """La misura più vicina a quella di un'immagine, multipla di 16 (come vuole il modello), circa 1 megapixel."""
    l, a = immagine.size
    scala = (1024 * 1024 / (l * a)) ** 0.5
    return max(512, int(l * scala) // 16 * 16), max(512, int(a * scala) // 16 * 16)


PAUSA_GIOCO = threading.Event()  # la accende Morgana quando l'utente è in partita (modalità gioco)


def niente_gioco():
    if PAUSA_GIOCO.is_set():
        raise RuntimeError("PAUSA_GIOCO: L'utente sta giocando, la scheda video è del gioco")


def _ferma_se_gioca(pipe, passo, t, argomenti):
    """Controllo a ogni passo del 3D e del video: se comincia una partita ci si ferma subito (si rifà dopo)."""
    niente_gioco()
    return argomenti


def genera_immagine(descrizione: str, larghezza: int, altezza: int, seme: int, formato: str = "",
                    riferimento: str = "", forza: float = 0.6) -> bytes:
    """`riferimento`: un'immagine da cui partire (la stessa scena o persona, cambiata come dice la descrizione);
    `forza`: quanto cambiarla (0.4 = poco, 0.8 = molto)."""
    global _immagini, _z_image, _ultimo_uso_immagini, _modifica
    niente_gioco()

    with _lock_immagini:
        if _immagini is None:
            cartella, disegnatore = cartella_z_image()
            if cartella:
                _immagini, _z_image = _carica_z_image(cartella, disegnatore), True
            else:
                _immagini, _z_image = _carica_vecchio(), False
        _ultimo_uso_immagini = time.time()
        inizio = time.time()
        if _z_image:
            _immagini.vae.to("cuda")  # dopo i 5 minuti di riposo era tornato nella RAM
        if _z_image and riferimento and os.path.exists(riferimento):
            from diffusers import ZImageImg2ImgPipeline
            from PIL import Image

            if _modifica is None:  # stessi pezzi già caricati: niente memoria in più
                _modifica = ZImageImg2ImgPipeline(**_immagini.components)
            partenza = Image.open(riferimento).convert("RGB")
            larghezza, altezza = _misura(formato, larghezza, altezza) if formato in MISURE else _misura_di(partenza)
            partenza = partenza.resize((larghezza, altezza), Image.LANCZOS)
            forza = max(0.2, min(0.9, float(forza)))
            # il modello fa solo una parte dei passi (quelli della «forza»): così ne fa comunque circa 9
            immagine = _modifica(prompt=descrizione, image=partenza, strength=forza, width=larghezza, height=altezza,
                                 num_inference_steps=max(9, round(9 / forza)), guidance_scale=0.0,
                                 generator=torch.Generator("cpu").manual_seed(seme)).images[0]
            torch.cuda.empty_cache()
        elif _z_image:
            larghezza, altezza = _misura(formato, larghezza, altezza)
            # Turbo: 9 passi (8 calcoli del modello) e niente "guidance", come indicano i suoi autori
            immagine = _immagini(prompt=descrizione, width=larghezza, height=altezza, num_inference_steps=9,
                                 guidance_scale=0.0, generator=torch.Generator("cpu").manual_seed(seme)).images[0]
            torch.cuda.empty_cache()
        else:
            _immagini.to("cuda")
            immagine = _immagini(descrizione, negative_prompt=NEGATIVO, num_inference_steps=22, guidance_scale=6.5,
                                 width=larghezza, height=altezza,
                                 generator=torch.Generator("cuda").manual_seed(seme)).images[0]
        print(f"immagine {larghezza}x{altezza} ({'Z-Image' if _z_image else 'SD 1.5'}) in {time.time() - inizio:.1f}s",
              flush=True)
    return _jpeg(immagine)


def _jpeg(immagine) -> bytes:
    """Quasi senza perdite, e con i colori interi (di solito il JPEG ne tiene un quarto: i bordi rossi si sfumano)."""
    buffer = io.BytesIO()
    immagine.save(buffer, "JPEG", quality=95, subsampling=0)
    return buffer.getvalue()


# Il secondo passaggio: il modello disegna bene a circa un megapixel, ma lì una faccia lontana, le foglie o le pietre di
# un muro sono pochi pixel. L'immagine già scelta si ingrandisce una volta e mezza e il modello la ripassa partendo da
# poco rumore: la scena resta quella, i dettagli piccoli li disegna davvero (un ingrandimento normale li sfuma soltanto).
DEFINIZIONE = {(1024, 1024): (1536, 1536), (1280, 720): (1920, 1080), (720, 1280): (1080, 1920)}
RUMORE = (0.35, 0.25, 0.14)  # quanto rumore all'inizio di ogni passo: con 0,46 a un ritratto spuntava un orecchino
DEFINIZIONE_GB = 1.4  # GB liberi veri per lavorare a due megapixel accanto alla voce


def _stessa_luce(nuova, vecchia, macchia: float = 0.04):
    """La nuova con la luce e le tinte della vecchia: ridisegnando i dettagli il modello scurisce un po' tutto. Si guarda
    solo in grande (macchie larghe il 4% dell'immagine): i dettagli nuovi non si toccano."""
    from PIL import Image, ImageFilter

    def larga(i):  # sfumata in piccolo: identica e molto più svelta
        p = i.resize((max(8, i.width // 8), max(8, i.height // 8)), Image.BOX)
        p = p.filter(ImageFilter.GaussianBlur(max(i.size) * macchia / 8))
        return np.asarray(p.resize(i.size, Image.BICUBIC)).astype(np.float32)

    differenza = np.clip(larga(vecchia) - larga(nuova), -40, 40)
    return Image.fromarray(np.clip(np.asarray(nuova).astype(np.float32) + differenza + 0.5, 0, 255).astype(np.uint8))


def _tieni_la_grana(nuova, vecchia):
    """In un primo piano i pori della pelle e la trama di un maglione c'erano già, e in pochi passi il modello li liscia:
    dove la vecchia aveva più grana della nuova, quella che manca si rimette. Dove i dettagli nuovi sono di più (case
    lontane, foglie) non cambia niente."""
    from PIL import Image, ImageFilter

    def grana(i):
        a = np.asarray(i.convert("L")).astype(np.float32)
        return a - np.asarray(i.convert("L").filter(ImageFilter.GaussianBlur(2.2))).astype(np.float32)

    def quanta(g):
        e = Image.fromarray(np.clip(np.abs(g) * 6, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(14))
        return np.asarray(e).astype(np.float32) / 6

    gv, gn = grana(vecchia), grana(nuova)
    ev, en = quanta(gv), quanta(gn)
    # solo grana fine: un bordo forte (un capello, il profilo di un occhio) può essersi spostato di un pixel, e raddoppierebbe
    fine = np.clip(1.6 - np.abs(gv) / np.maximum(ev * 3, 1.5), 0, 1)
    manca = np.clip((ev - en) / np.maximum(ev, 0.6), 0, 0.85) * fine
    return Image.fromarray(np.clip(np.asarray(nuova).astype(np.float32) + (gv * manca)[..., None] + 0.5, 0, 255).astype(np.uint8))


def definisci_immagine(immagine: str, descrizione: str, seme: int, rumore=RUMORE) -> bytes | None:
    """L'immagine a una volta e mezza la grandezza, con i dettagli ridisegnati. None se qui non si può (scheda troppo
    piena o modello vecchio): resta quella che c'è."""
    global _immagini, _z_image, _ultimo_uso_immagini, _modifica
    from PIL import Image, ImageOps

    niente_gioco()
    with _lock_immagini:
        cartella, disegnatore = cartella_z_image()
        if not cartella:
            return None
        partenza = Image.open(immagine).convert("RGB")
        larghezza, altezza = DEFINIZIONE.get(partenza.size) or tuple(round(x * 1.5) // 8 * 8 for x in partenza.size)
        if larghezza * altezza > 2_600_000:  # è già grande
            return None
        if _immagini is None:
            _immagini, _z_image = _carica_z_image(cartella, disegnatore), True
        _ultimo_uso_immagini = time.time()
        libera = libera_gb() + torch.cuda.memory_reserved() / 2**30
        if libera < DEFINIZIONE_GB:
            print(f"definizione: scheda video troppo piena ({libera:.1f} GB), resta com'è", flush=True)
            return None
        inizio = time.time()
        _immagini.vae.to("cuda")
        if _modifica is None:
            from diffusers import ZImageImg2ImgPipeline

            _modifica = ZImageImg2ImgPipeline(**_immagini.components)
        l, a = -(-larghezza // 16) * 16, -(-altezza // 16) * 16  # multipli di 16: il poco in più si toglie alla fine
        grande = ImageOps.fit(partenza, (l, a), Image.LANCZOS)
        spostamento = float(_immagini.scheduler.config.get("shift") or 1.0)
        passi = [r / (spostamento - (spostamento - 1) * r) for r in rumore]  # il regolatore li «sposta»: qui al contrario
        immagine = _modifica(prompt=descrizione, image=grande, strength=1.0, width=l, height=a, sigmas=passi,
                             num_inference_steps=len(passi), guidance_scale=0.0,
                             callback_on_step_end=_ferma_se_gioca,
                             generator=torch.Generator("cpu").manual_seed(seme)).images[0]
        torch.cuda.empty_cache()
        immagine = _tieni_la_grana(_stessa_luce(immagine, grande), grande)
        x, y = (l - larghezza) // 2, (a - altezza) // 2
        immagine = immagine.crop((x, y, x + larghezza, y + altezza))
        print(f"definizione {larghezza}x{altezza} in {time.time() - inizio:.1f}s", flush=True)
    return _jpeg(immagine)


# --- Ritocchi: si ridisegna solo la zona chiesta ------------------------------------------------------------------
# «Fai verde la bicicletta»: ridisegnando tutto da capo cambiavano anche il muro e la porta, e la bicicletta restava
# rossa. Qui si lavora sul pezzo di immagine attorno alla zona, alla misura giusta per il modello: fuori dalla maschera
# non cambia neanche un pixel.
_a_zone = None
BORDO_ZONA = 0.45  # quanto si vede attorno alla zona, per intonarsi (parte del suo lato)


def _solo_ritaglio():
    """Il modello che separa il soggetto dallo sfondo, da solo: è piccolo, non serve caricare tutto il 3D."""
    global _rmbg
    if _rmbg is None:
        from huggingface_hub import snapshot_download

        cartella = os.path.join(CARTELLA_TRIPOSG, "scripts")
        if cartella not in sys.path:
            sys.path.insert(0, cartella)
        from briarmbg import BriaRMBG

        _rmbg = BriaRMBG.from_pretrained(snapshot_download("briaai/RMBG-1.4", local_files_only=True))
        _rmbg.eval()
    return _rmbg


def maschera_soggetto(immagine: str, riquadro=None) -> bytes:
    """PNG in bianco e nero, grande come l'immagine: bianco dov'è il soggetto (di tutta l'immagine o del riquadro
    [sinistra, sopra, destra, sotto], da 0 a 1)."""
    from PIL import Image

    import prepara_foto

    niente_gioco()
    with _lock_immagini:
        inizio, foto = time.time(), prepara_foto.leggi(immagine)
        alto, largo = foto.shape[:2]
        x0, y0, x1, y1 = [min(1.0, max(0.0, float(v))) for v in (riquadro or (0, 0, 1, 1))]
        if x1 - x0 < 0.01 or y1 - y0 < 0.01:
            x0, y0, x1, y1 = 0.0, 0.0, 1.0, 1.0
        aria = 0.12 * max((x1 - x0) * largo, (y1 - y0) * alto)  # un po' di sfondo attorno: senza, non sa cosa togliere
        sx, su = int(max(0, x0 * largo - aria)), int(max(0, y0 * alto - aria))
        dx, giu = int(min(largo, x1 * largo + aria)), int(min(alto, y1 * alto + aria))
        rmbg = _solo_ritaglio()
        su_scheda = torch.cuda.is_available() and libera_gb() > 1.2
        try:
            rmbg.to("cuda" if su_scheda else "cpu")
            m = prepara_foto.ritaglia(np.ascontiguousarray(foto[su:giu, sx:dx]), rmbg)
        finally:
            rmbg.to("cpu")
            torch.cuda.empty_cache()
        intera = np.zeros((alto, largo), np.uint8)
        intera[su:giu, sx:dx] = (np.clip(m, 0, 1) * 255 + 0.5).astype(np.uint8)
        buffer = io.BytesIO()
        Image.fromarray(intera).save(buffer, "PNG")
        print(f"ritaglio del soggetto in {time.time() - inizio:.1f}s ({'scheda video' if su_scheda else 'processore'})", flush=True)
        return buffer.getvalue()


def _zona(maschera: np.ndarray, largo: int, alto: int) -> tuple[int, int, int, int]:
    """Il pezzo di immagine su cui lavorare: la maschera con un bel bordo attorno, mai un francobollo."""
    righe, colonne = np.flatnonzero(maschera.max(1) > 12), np.flatnonzero(maschera.max(0) > 12)
    if not len(righe):
        raise RuntimeError("la zona da cambiare è vuota")
    x0, x1, y0, y1 = int(colonne[0]), int(colonne[-1]) + 1, int(righe[0]), int(righe[-1]) + 1
    lato = max(x1 - x0, y1 - y0)
    minimo = min(max(448, 0.34 * max(largo, alto)), largo, alto)
    mezzi = [max((b - a) / 2 + lato * BORDO_ZONA, minimo / 2) for a, b in ((x0, x1), (y0, y1))]
    # né una striscia né una colonna: il modello disegna male le forme molto strette
    mezzi = [max(mezzi[0], mezzi[1] / 1.9), max(mezzi[1], mezzi[0] / 1.9)]
    esito = []
    for centro, mezzo, tutto in (((x0 + x1) / 2, mezzi[0], largo), ((y0 + y1) / 2, mezzi[1], alto)):
        a = int(max(0, min(centro - mezzo, tutto - 2 * mezzo)))
        esito.append((a, int(min(tutto, a + 2 * mezzo + 1))))
    return esito[0][0], esito[1][0], esito[0][1], esito[1][1]


def ritocca_immagine(immagine: str, maschera: str, descrizione: str, seme: int, leggero: bool = False, svuota: bool = False,
                     sfondo: bool = False) -> bytes:
    """L'immagine con ridisegnata solo la parte bianca della maschera. leggero: la zona è già giusta (un colore cambiato)
    e va solo intonata; svuota: prima si riempie con quello che c'è attorno (qualcosa da togliere, che se no rispunta);
    sfondo: è tutto quello che sta dietro al soggetto, con una luce sua."""
    global _immagini, _z_image, _ultimo_uso_immagini, _a_zone
    import cv2
    from PIL import Image, ImageFilter

    niente_gioco()
    with _lock_immagini:
        cartella, disegnatore = cartella_z_image()
        if not cartella:
            raise RuntimeError("qui non c'è il modello che ridisegna le zone")
        if _immagini is None:
            _immagini, _z_image = _carica_z_image(cartella, disegnatore), True
        _ultimo_uso_immagini = time.time()
        from diffusers import ZImageInpaintPipeline

        if _a_zone is None:  # gli stessi pezzi già caricati
            _a_zone = ZImageInpaintPipeline(**_immagini.components)
        _immagini.vae.to("cuda")
        inizio = time.time()
        intera = Image.open(immagine).convert("RGB")
        m = np.asarray(Image.open(maschera).convert("L").resize(intera.size, Image.BILINEAR))
        x0, y0, x1, y1 = _zona(m, *intera.size)
        vera, mv = intera.crop((x0, y0, x1, y1)), Image.fromarray(m[y0:y1, x0:x1])
        spostamento = float(_immagini.scheduler.config.get("shift") or 1.0)

        def misura(area):
            s = (area / (vera.width * vera.height)) ** 0.5
            return max(256, round(vera.width * s / 16) * 16), max(256, round(vera.height * s / 16) * 16)

        def disegna(base, misure, rumore):
            passi = [r / (spostamento - (spostamento - 1) * r) for r in rumore] if rumore else None
            zona = mv.resize(misure, Image.BILINEAR).point(lambda v: 255 if v > 40 else 0)
            zona = zona.filter(ImageFilter.MaxFilter(9))  # i quadretti su cui ragiona il modello sono grandi: niente bordo vecchio
            fatta = _a_zone(prompt=descrizione, image=base.resize(misure, Image.LANCZOS), mask_image=zona, strength=1.0,
                            width=misure[0], height=misure[1], sigmas=passi, num_inference_steps=len(passi) if passi else 9,
                            guidance_scale=0.0, callback_on_step_end=_ferma_se_gioca,
                            generator=torch.Generator("cpu").manual_seed(seme)).images[0]
            torch.cuda.empty_cache()
            return fatta.resize(vera.size, Image.LANCZOS)

        def posa(fatta):
            """La zona nuova sopra quella vecchia, con la stessa luce attorno e il bordo sfumato."""
            a, b = np.asarray(fatta).astype(np.float32), np.asarray(vera).astype(np.float32)
            # quanto è diversa la luce appena fuori dalla zona, portato piano piano anche dentro: se no si vede il riquadro
            s = max(1, max(vera.size) // 160)
            piccola = (vera.width // s + 1, vera.height // s + 1)
            fuori = (np.asarray(mv.filter(ImageFilter.MaxFilter(9))) < 10).astype(np.float32)
            rimpicciolisci = lambda x: np.asarray(Image.fromarray(x.astype(np.float32)).resize(piccola, Image.BOX))  # noqa: E731
            f_, d_ = rimpicciolisci(fuori), [rimpicciolisci(np.clip(b[..., k] - a[..., k], -30, 30) * fuori) for k in range(3)]
            if svuota:  # al posto di una cosa tolta c'è lo stesso muro: appena dentro il bordo dev'essere uguale ad appena fuori
                r = max(5, round(max(piccola) * 0.03) | 1)
                m_ = Image.fromarray((rimpicciolisci(np.asarray(mv).astype(np.float32)) > 100).astype(np.uint8) * 255)
                larga, stretta = (np.asarray(m_.filter(f(r))) > 0 for f in (ImageFilter.MaxFilter, ImageFilter.MinFilter))
                qui = np.asarray(m_) > 0
                media = lambda x, dove: cv2.GaussianBlur(x * dove, (0, 0), r / 2) / np.maximum(cv2.GaussianBlur(dove.astype(np.float32), (0, 0), r / 2), 1e-3)  # noqa: E731
                bordo = (larga & ~stretta).astype(np.float32)
                f_ = bordo
                d_ = [np.clip(media(rimpicciolisci(b[..., k]), (larga & ~qui).astype(np.float32)) - media(rimpicciolisci(a[..., k]), (qui & ~stretta).astype(np.float32)), -40, 40)
                      * bordo * qui for k in range(3)]
                f_ = bordo * qui
            if not sfondo and f_.mean() > (0.002 if svuota else 0.05):
                somma, peso = np.zeros((*f_.shape, 3), np.float32), np.zeros(f_.shape, np.float32)
                for sigma, forza in ((3, 1.0), (10, 0.05), (32, 0.002)):  # conta il più vicino; in mezzo alla zona, la media di tutto
                    sfuma = lambda x: cv2.GaussianBlur(x, (0, 0), sigma)  # noqa: B023, E731
                    somma += forza * np.stack([sfuma(d) for d in d_], -1)
                    peso += forza * sfuma(f_)
                luce = somma / np.maximum(peso, 1e-6)[..., None]
                a = a + np.stack([np.asarray(Image.fromarray(luce[..., k]).resize(vera.size, Image.BICUBIC)) for k in range(3)], -1)
            sfumata = mv.filter(ImageFilter.GaussianBlur(max(1.2, max(vera.size) / 700)))
            k = np.asarray(sfumata).astype(np.float32)[..., None] / 255
            return Image.fromarray(np.clip(b * (1 - k) + a * k + 0.5, 0, 255).astype(np.uint8))

        partenza = vera
        if svuota:
            piccola = vera.resize(misura(320_000), Image.LANCZOS)
            buco = np.asarray(mv.resize(piccola.size, Image.BILINEAR).filter(ImageFilter.MaxFilter(9)))
            piena = cv2.inpaint(np.asarray(piccola), (buco > 40).astype(np.uint8), 7, cv2.INPAINT_TELEA)
            partenza = posa(Image.fromarray(piena).filter(ImageFilter.GaussianBlur(3)).resize(vera.size, Image.LANCZOS))
        normale = misura(min(1_050_000, max(620_000, vera.width * vera.height)))
        rumore = (0.42, 0.3, 0.16) if leggero else (0.93, 0.87, 0.79, 0.69, 0.56, 0.4, 0.2) if svuota else None  # None: da zero, dentro la zona
        fatta = posa(disegna(partenza, normale, rumore))
        libera = libera_gb() + torch.cuda.memory_reserved() / 2**30
        if vera.width * vera.height > 1.25 * normale[0] * normale[1] and libera >= DEFINIZIONE_GB:
            fatta = posa(disegna(fatta, misura(min(2_100_000, vera.width * vera.height)), RUMORE))  # nitida come il resto
        intera.paste(fatta, (x0, y0))
        print(f"ritocco di una zona {vera.width}x{vera.height} in {time.time() - inizio:.1f}s", flush=True)
    return _jpeg(intera)


# --- Modelli 3D da un'immagine (TripoSG, VAST-AI, licenza MIT) ---------------------------------------------------
# Da una foto o da un'immagine creata (un oggetto, un personaggio, un animale) fa un modello 3D vero, con la sua forma
# dettagliata, invece dei solidi semplici del codice. Lo sfondo lo toglie RMBG-1.4 (Bria, uso personale).
# La voce di Morgana resta sulla scheda video: il «cervello» del 3D (2,7 GB) sta nella
# RAM e sale sulla scheda un blocco alla volta (group offload, come Z-Image e il video); il lettore d'immagini DINOv2
# sale solo per il momento in cui guarda la foto. Così bastano ~2 GB accanto alla voce, invece di 5.
CARTELLA_TRIPOSG = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Morgana", "voce_locale", "triposg")  # il codice
_triposg = None
_rmbg = None
_triposg_a_pezzi = False


def _carica_triposg():
    global _triposg, _rmbg, _triposg_a_pezzi
    from diffusers.hooks import apply_group_offloading
    from huggingface_hub import snapshot_download

    if _triposg is None:
        fai_posto_in_ram("3D")
    for cartella in (CARTELLA_TRIPOSG, os.path.join(CARTELLA_TRIPOSG, "scripts")):
        if cartella not in sys.path:
            sys.path.insert(0, cartella)
    from briarmbg import BriaRMBG
    from triposg.pipelines.pipeline_triposg import TripoSGPipeline
    # diffusers 0.42 carica i pezzi «di terzi» nominati in model_index.json solo se sono già importati (per sicurezza
    # non esegue da solo codice che il modello nomina): si importano qui, dal codice di TripoSG già installato
    import triposg.models.autoencoders.autoencoder_kl_triposg  # noqa: F401
    import triposg.models.transformers.triposg_transformer  # noqa: F401
    import triposg.schedulers.scheduling_rectified_flow  # noqa: F401

    if _triposg is None:
        cartella = cartella_diretta("VAST-AI/TripoSG") or snapshot_download("VAST-AI/TripoSG", local_files_only=True)
        _triposg = TripoSGPipeline.from_pretrained(cartella, torch_dtype=torch.float16)
        # tutto a 16 bit: alcuni pezzi arrivano a 32 e poi «mat1 and mat2 must have the same dtype» (prova)
        _triposg.to("cpu", torch.float16)
        if _rmbg is None:
            _rmbg = BriaRMBG.from_pretrained(snapshot_download("briaai/RMBG-1.4"))
            _rmbg.eval()
    if not _triposg_a_pezzi:
        gpu, cpu = torch.device("cuda"), torch.device("cpu")
        apply_group_offloading(_triposg.transformer, onload_device=gpu, offload_device=cpu, offload_type="block_level",
                               num_blocks_per_group=1, use_stream=True)
        # DINOv2 guarda la foto una volta sola: sale tutto insieme, poi torna giù (niente fretta, niente «stream»)
        apply_group_offloading(_triposg.image_encoder_dinov2, onload_device=gpu, offload_device=cpu,
                               offload_type="block_level", num_blocks_per_group=1)
        blocchi = precedenza_alla_voce(_triposg.transformer, _triposg.vae, sposta=(_triposg.vae,))
        print(f"3D: precedenza alla voce su {blocchi} blocchi", flush=True)
        _triposg_a_pezzi = True
    _triposg.vae.to("cuda")  # piccolo (0,5 GB): serve alla fine per tirare fuori la superficie


def _triposg_nella_ram():
    """Le parti del 3D che stanno intere sulla scheda video tornano nella RAM (il resto ci torna da solo)."""
    if _triposg is not None:
        _triposg.vae.to("cpu")
    if _rmbg is not None:
        _rmbg.to("cpu")
    torch.cuda.empty_cache()


# GB liberi VERI sulla scheda video (con il 3D già caricato a pezzi) per lavorare con 2048 o 1536 punti.
# con la voce caricata (1,0 GB liberi) 2048 punti andavano a 1,1 s per passo: va bene. Sotto, meno punti.
PUNTI_GB = {2048: 0.9, 1536: 0.6}
MINIMO_GB = 0.5  # sotto questo la scheda è davvero piena (un gioco, un programma pesante): meglio dirlo subito


def libera_gb() -> float:
    """GB liberi sulla scheda video contando TUTTI i programmi. Su Windows torch.cuda.mem_get_info vede solo questo
    programma: diceva 7 GB liberi con la voce Qwen caricata (un altro programma) e ne restava 1,5."""
    import subprocess

    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=5, creationflags=0x08000000)  # senza finestra
        return int(r.stdout.split()[0]) / 1024
    except Exception:  # noqa: BLE001
        return torch.cuda.mem_get_info()[0] / 1e9


def scheda_libera(serve_gb: float, cosa: str):
    """Su Windows, se la scheda video è piena, il driver NVIDIA non dà errore: sposta tutto nella memoria normale e
    diventa lentissimo (un modello 3D è rimasto fermo 20 minuti). Se proprio non c'è posto, lo si dice."""
    if not torch.cuda.is_available():
        return
    torch.cuda.empty_cache()
    libera = libera_gb()
    print(f"{cosa}: scheda video libera {libera:.1f} GB (ne servono almeno {serve_gb})", flush=True)
    if libera < serve_gb:
        raise RuntimeError(f"la scheda video è occupata (libera {libera:.1f} GB, per {cosa} ne servono almeno "
                           f"{serve_gb}): chiudi i giochi o i programmi pesanti e riprova")


PIATTO_MM = 220.0  # il lato più lungo che entra nelle stampanti più comuni


def _liscia(forma, passi: int = 12) -> None:
    """La superficie esce dai «cubetti» (marching cubes) con dei gradini piccoli: una lisciatura Taubin li toglie senza
    far dimagrire la forma (su una sfera di prova lo scarto dal tondo vero scende di circa il 40%, il volume resta
    quello). Nessun punto si sposta più di tre quarti di cubetto: dove la superficie è strana non nascono punte."""
    import trimesh

    try:
        prima = forma.vertices.copy()
        trimesh.smoothing.filter_taubin(forma, lamb=0.5, nu=0.52, iterations=passi)
        spostamento = forma.vertices - prima
        limite = max(forma.extents) / 512 * 0.75
        norma = np.linalg.norm(spostamento, axis=1)
        troppo = norma > limite
        spostamento[troppo] *= (limite / norma[troppo])[:, None]
        forma.vertices = prima + spostamento
    except Exception as e:  # la forma resta com'era
        print(f"3D: lisciatura non riuscita ({e})", flush=True)


def _alleggerisci(forma, facce: int):
    """Più leggero per lo slicer e per l'anteprima, senza perdere la forma."""
    import pymeshlab
    import trimesh

    if len(forma.faces) <= facce:
        return forma
    insieme = pymeshlab.MeshSet()
    insieme.add_mesh(pymeshlab.Mesh(vertex_matrix=forma.vertices, face_matrix=forma.faces))
    if not forma.is_watertight:  # se è già chiusa non si tocca: unire i punti vicini aprirebbe le parti sottili
        insieme.meshing_merge_close_vertices()
    # triangoli ben fatti (niente aghi), nessuno girato al contrario, la forma resta chiusa com'era
    # e le parti piatte restano piatte
    insieme.meshing_decimation_quadric_edge_collapse(targetfacenum=facce, qualitythr=0.5, preservenormal=True,
                                                     preservetopology=True, optimalplacement=True,
                                                     planarquadric=True, autoclean=True)
    m = insieme.current_mesh()
    return trimesh.Trimesh(m.vertex_matrix(), m.face_matrix())


class _Volume:
    """Sta al posto di chi, nel generatore, trasforma il volume in superficie: tiene il volume, che poi si rifinisce qui
    (vedi rifinisci_3d.py)."""
    griglia = None

    def marching_cubes(self, griglia, *_, **__):
        self.griglia = griglia
        vuoto = np.zeros((1, 3), np.float32)
        return vuoto, np.zeros((1, 3), np.int64), vuoto, vuoto[:, 0]


def _ritaglio(immagine: str, uscita: str) -> str | None:
    """L'immagine con lo sfondo trasparente: per colorare il modello serve sapere di preciso dov'è l'oggetto (un muso
    bianco su fondo bianco, a occhio, non si distingue). Va chiamata con _rmbg sulla scheda video."""
    from PIL import Image

    import prepara_foto

    try:
        foto = prepara_foto.leggi(immagine)
        m = np.clip((prepara_foto.ritaglia(foto, _rmbg) - 0.35) / 0.35, 0, 1)
        Image.fromarray(np.dstack([foto, (m * 255 + 0.5).astype(np.uint8)]), "RGBA").save(uscita)
        return uscita
    except Exception as e:  # noqa: BLE001 - i colori se la cavano anche senza
        print(f"3D: ritaglio non salvato ({e})", flush=True)
        return None


def genera_modello3d(immagine: str, uscita: str, altezza_mm: float = 100, facce: int = 150000, seme: int = 0,
                     foto_vera: bool = False, dritta: bool = False) -> dict:
    """Immagine -> modello 3D: un file .glb (per vederlo) e uno .stl alto `altezza_mm` (per stamparlo).
    foto_vera: una foto fatta con il telefono, da mettere a posto prima (vedi prepara_foto.py); dritta: il telefono
    l'ha già raddrizzata."""
    import trimesh

    niente_gioco()
    with _lock_immagini:
        inizio = time.time()
        immagini_nella_ram()  # le immagini lasciano libera la scheda video (la voce resta)
        scheda_libera(MINIMO_GB, "il modello 3D")
        print("3D: carico TripoSG...", flush=True)
        _carica_triposg()
        from image_process import prepare_image
        from triposg import inference_utils

        volume = inference_utils.measure = _Volume()
        try:
            print(f"3D: tolgo lo sfondo ({time.time() - inizio:.0f}s)", flush=True)
            _rmbg.to("cuda")
            preparata = None
            if foto_vera:
                import prepara_foto

                preparata = prepara_foto.prepara(immagine, uscita + ".foto.png", _rmbg, dritta=dritta)
                immagine = uscita + ".foto.png"
                print(f"3D: foto preparata {preparata}", flush=True)
            ritaglio = _ritaglio(immagine, uscita + ".ritaglio.png") if not foto_vera else None
            foto = prepare_image(immagine, bg_color=np.array([1.0, 1.0, 1.0]), rmbg_net=_rmbg)
            _rmbg.to("cpu")
            torch.cuda.empty_cache()
            # se la scheda è piena Windows non dà errore ma sposta tutto nella RAM e si va a 18-42 s per passo invece
            # di meno di un secondo: con poco posto meno dettagli (i «punti» sono la memoria di lavoro del modello)
            libera = libera_gb()
            punti = 2048 if libera >= PUNTI_GB[2048] else 1536 if libera >= PUNTI_GB[1536] else 1024
            print(f"3D: costruisco la forma, 50 passi, {punti} punti (libera {libera:.1f} GB, "
                  f"{time.time() - inizio:.0f}s)", flush=True)
            with torch.no_grad():
                _triposg(image=foto, generator=torch.Generator(device="cuda").manual_seed(seme),
                                          num_inference_steps=50, guidance_scale=7.0, num_tokens=punti,
                                          callback_on_step_end=_ferma_se_gioca,
                                          use_flash_decoder=False).samples[0]  # senza «diso»: va anche su Windows
            print(f"3D: volume pronto ({time.time() - inizio:.0f}s)", flush=True)
        finally:
            _triposg_nella_ram()  # la scheda video resta libera per la voce e per giocare
        if volume.griglia is None:
            raise RuntimeError("il modello è uscito vuoto: riprova con un'immagine più chiara, con un oggetto solo")
        import rifinisci_3d

        try:
            forma = rifinisci_3d.rifinisci(volume.griglia, preparata, immagine)
        except Exception as e:  # noqa: BLE001 - meglio il modello semplice che niente
            print(f"3D: rifinitura non riuscita ({e})", flush=True)
            if preparata:
                preparata["busto"], preparata["piedistallo"] = False, 0.0
            forma = rifinisci_3d.superficie(rifinisci_3d.chiudi(volume.griglia))
        volume.griglia = None  # mezzo GB di RAM
        if preparata and preparata["persona"]:
            facce = max(facce, 220000)  # un viso merita più dettaglio
        _liscia(forma)
        forma = _alleggerisci(forma, facce)
        # appoggiato sul piano e alto quanto chiesto
        minimo, massimo = forma.bounds
        forma.apply_translation([-(minimo[0] + massimo[0]) / 2, -(minimo[1] + massimo[1]) / 2, -minimo[2]])
        forma.apply_scale(float(altezza_mm) / max(forma.extents[2], 1e-6))
        # Un'auto «alta 10 cm» è uscita lunga 41 cm, più grande del piatto di quasi tutte le stampanti
        # (22-25 cm): se un lato supera i 22 cm, tutto si rimpicciolisce in proporzione
        if max(forma.extents) > PIATTO_MM:
            forma.apply_scale(PIATTO_MM / max(forma.extents))
        forma.export(uscita + ".stl")
        forma.export(uscita + ".glb")
        print(f"modello 3D: {len(forma.faces)} facce, {forma.extents.round(1)} mm, stagno={forma.is_watertight}, "
              f"in {time.time() - inizio:.1f}s", flush=True)
        return {"stl": uscita + ".stl", "glb": uscita + ".glb", "facce": int(len(forma.faces)),
                "misure_mm": [round(float(x), 1) for x in forma.extents], "stagno": bool(forma.is_watertight),
                "foto": {**preparata, "file": immagine} if preparata else None, "ritaglio": ritaglio}


# --- Video veri (LTX-Video 2B 0.9.8 distillato, Lightricks, licenza LTX Open Weights) ------------------------------
# Da un'immagine (fatta prima con Z-Image, così è bella e fedele) a una clip di circa 4 secondi che si muove davvero.
# Come per Z-Image: pesi a 8 bit nella RAM, un blocco alla volta sulla scheda video; il lettore di testo T5 (grande)
# lavora a pezzi anche lui. 8 passi distillati: circa un minuto per clip sulla RTX 3070.
FILE_LTX = ("Lightricks/LTX-Video", "ltxv-2b-0.9.8-distilled.safetensors")
LETTORE_T5 = "city96/t5-v1_1-xxl-encoder-bf16"
_video = None
PASSI_DISTILLATI = [1000, 993.7, 987.5, 981.2, 975, 909.4, 725]  # quelli indicati da Lightricks per i modelli distillati


def _carica_video():
    global _video
    from diffusers import AutoencoderKLLTXVideo, FlowMatchEulerDiscreteScheduler, LTXConditionPipeline, LTXVideoTransformer3DModel
    from diffusers.hooks import apply_group_offloading
    from transformers import T5EncoderModel, T5TokenizerFast

    if _video is not None:
        return _video
    fai_posto_in_ram("video")
    base, t5 = cartella_diretta(FILE_LTX[0]), cartella_diretta(LETTORE_T5)  # scaricati per intero (vedi scarica)
    pesi = os.path.join(base, FILE_LTX[1])
    leggi_di_fila(pesi, t5)
    trasformatore = LTXVideoTransformer3DModel.from_single_file(pesi, torch_dtype=torch.bfloat16)
    vae = AutoencoderKLLTXVideo.from_single_file(pesi, torch_dtype=torch.bfloat16)
    lettore = T5EncoderModel.from_pretrained(t5, torch_dtype=torch.bfloat16)
    # i passi «distillati» sono già fissati (PASSI_DISTILLATI): lo spostamento automatico va spento, se no diffusers
    # chiede «mu» e si ferma (prova). Via anche «shift_terminal»: stirava i livelli di rumore ma non i passi dichiarati al
    # modello, e nel video finito restava il 14% di rumore (misurato): immagine velata, peli e onde impastati
    regolatore = FlowMatchEulerDiscreteScheduler.from_pretrained(base, subfolder="scheduler", use_dynamic_shifting=False,
                                                                 shift_terminal=None)
    pipe = LTXConditionPipeline(scheduler=regolatore,
                                vae=vae, text_encoder=lettore, tokenizer=T5TokenizerFast.from_pretrained(base, subfolder="tokenizer"),
                                transformer=trasformatore)
    gpu, cpu = torch.device("cuda"), torch.device("cpu")
    pipe.transformer.enable_layerwise_casting(storage_dtype=torch.float8_e4m3fn, compute_dtype=torch.bfloat16)
    # il lettore T5 resta in bf16 (a pezzi, nella RAM): con i pesi in fp8 i suoi strati «tenuti in fp32» davano
    # «expected mat1 and mat2 to have the same dtype» (prova); a blocchi sulla scheda ci sta lo stesso
    apply_group_offloading(pipe.transformer, onload_device=gpu, offload_device=cpu, offload_type="block_level",
                           num_blocks_per_group=1, use_stream=True)
    # nel T5 i blocchi stanno un livello più sotto (encoder.block): senza dirlo, diffusers lo caricava TUTTO insieme
    # (9,5 GB su una scheda da 8) e la scheda restava piena per mezzo video (prova). Senza «stream»: con
    # lo stream diffusers si confonde sul pezzo condiviso (shared = encoder.embed_tokens); legge una frase sola, basta
    apply_group_offloading(pipe.text_encoder, onload_device=gpu, offload_device=cpu, offload_type="block_level",
                           num_blocks_per_group=1, block_modules=["encoder"])
    # lo «sviluppatore» (VAE) pesa 2,3 GB: intero sulla scheda per tutto il video riempiva la scheda e la voce andava a
    # metà velocità; a blocchi rallentava tutto (prove). Ora il codificatore (1,3 GB) sale solo per
    # leggere l'immagine di partenza, il decodificatore (1 GB) solo per sviluppare i fotogrammi alla fine
    vae = pipe.vae
    for nome, figlio in vae.named_children():
        if nome not in ("encoder", "decoder"):
            figlio.to(gpu)
    for nome, valore in list(vae.named_buffers(recurse=False)):
        vae._buffers[nome] = valore.to(gpu)

    def sali(modulo, *_):
        if next(modulo.parameters()).device.type != "cuda":
            modulo.to(gpu)

    def scendi(modulo, *_):
        modulo.to(cpu)
        torch.cuda.empty_cache()

    # il codificatore lavora a riquadri: sale una volta sola per lettura e poi torna giù (se scendeva a ogni riquadro, per
    # rileggere un video grande andava su e giù 300 volte: quasi tre minuti solo di trasporto)
    leggi = vae.encode

    def leggi_e_scendi(*a, **k):
        try:
            return leggi(*a, **k)
        finally:
            scendi(vae.encoder)

    vae.encode = leggi_e_scendi
    vae.encoder.register_forward_pre_hook(sali)
    vae.decoder.register_forward_pre_hook(sali)  # torna nella RAM a fine video (genera_video_ltx)
    # riquadri da 256 invece di 512: lo sviluppo finale occupa meno memoria accanto alla voce
    vae.enable_tiling(tile_sample_min_height=256, tile_sample_min_width=256, tile_sample_stride_height=192,
                      tile_sample_stride_width=192)
    # i fotogrammi si «sviluppano» a gruppi di 16 invece che tutti e 97 insieme: molta meno memoria
    vae.use_framewise_decoding = True
    # mentre la voce parla, anche il codificatore/decodificatore (se è sulla scheda in quel momento) va nella RAM
    blocchi = precedenza_alla_voce(pipe.transformer, pipe.text_encoder, pipe.vae, sposta=(vae.encoder, vae.decoder))
    print(f"video: precedenza alla voce su {blocchi} blocchi", flush=True)
    _video = pipe
    return pipe


# Le misure del video (multiple di 32, come vuole il modello, tutte di circa 400 mila punti: stesso tempo e stessa
# memoria): quella con la forma più vicina all'immagine di partenza. Accanto, la misura del secondo passaggio
MISURE_VIDEO = {(832, 480): (1248, 704), (768, 512): (1152, 768), (640, 640): (960, 960), (512, 768): (768, 1152),
                (480, 832): (704, 1248)}
# Il secondo passaggio: il video piccolo, ingrandito, torna nel modello con del rumore (909 su 1000) e in tre passi viene
# ridisegnato grande. Il movimento e la scena restano quelli, i dettagli (pelo, foglie, acqua) nascono a quella misura:
# prima si stirava il video piccolo e basta. Il primo numero non si usa: serve a far partire diffusers dal secondo
PASSI_GRANDE = [1000, 909.4, 725, 421.9]
GRANDE_GB = 2.0  # GB liberi veri per il secondo passaggio accanto alla voce; se no resta il video piccolo
CODA = 17        # i fotogrammi con cui una clip continua la precedente (multipli di 8 più 1): si vede dove si stava andando
NO_VIDEO = "worst quality, inconsistent motion, blurry, jittery, distorted, watermark"


def misura_video(larghezza: int, altezza: int) -> tuple[int, int]:
    forma = larghezza / max(1, altezza)
    return min(MISURE_VIDEO, key=lambda m: abs(m[0] / m[1] - forma))


def _ingrandisci(quadri, larghezza: int, altezza: int) -> list:
    """Fotogrammi più grandi, riempiendo la misura senza schiacciare."""
    from PIL import Image, ImageOps

    return [ImageOps.fit(q, (larghezza, altezza), Image.LANCZOS) for q in quadri]


def genera_video_ltx(immagine: str, descrizione: str, uscita: str, fotogrammi: int = 97, seme: int = 0,
                     continua: str = "") -> dict:
    """Una clip da un'immagine: `fotogrammi` (multipli di 8 più 1: 97 = 4 secondi a 24 al secondo).
    `continua`: la clip precedente; questa la prosegue dai suoi ultimi fotogrammi (che non si ripetono), con lo stesso
    movimento, invece di ripartire da ferma dall'ultima immagine."""
    from diffusers.pipelines.ltx.pipeline_ltx_condition import LTXVideoCondition
    from diffusers.utils import export_to_video
    from PIL import Image, ImageOps

    niente_gioco()
    with _lock_immagini:
        inizio = time.time()
        immagini_nella_ram()
        _triposg_nella_ram()  # la scheda video serve al video (la voce resta)
        scheda_libera(MINIMO_GB, "il video")  # a pezzi (group offload): sta accanto alla voce
        print("video: carico LTX...", flush=True)
        pipe = _carica_video()
        print(f"video: genero ({time.time() - inizio:.0f}s)", flush=True)

        partenza = Image.open(immagine).convert("RGB")
        larghezza, altezza = misura_video(partenza.width, partenza.height)
        fotogrammi = max(25, min(161, (int(fotogrammi) - 1) // 8 * 8 + 1))
        prima, prima_grande = _coda_di(continua)
        if prima:
            larghezza, altezza = prima[0].size
            fotogrammi += CODA - 1
            inizio_piccolo = LTXVideoCondition(video=prima, frame_index=0)
        else:
            # ritagliata giusta, non schiacciata: un'immagine 16:9 messa in 768x512 usciva con tutto più stretto
            inizio_piccolo = LTXVideoCondition(image=ImageOps.fit(partenza, (larghezza, altezza), Image.LANCZOS), frame_index=0)

        def passo_fatto(p, passo, t, argomenti):
            print(f"video: passo {passo + 1} ({time.time() - inizio:.0f}s, scheda: "
                  f"{torch.cuda.memory_allocated() / 2**30:.1f} GB usati, {torch.cuda.memory_reserved() / 2**30:.1f} "
                  f"tenuti)", flush=True)
            return _ferma_se_gioca(p, passo, t, argomenti)

        caso = torch.Generator("cpu").manual_seed(seme)
        grandi = None
        try:
            with torch.no_grad():  # la frase si legge una volta sola per tutti e due i passaggi
                frase, maschera, *_ = pipe.encode_prompt(prompt=descrizione, negative_prompt=NO_VIDEO,
                                                         do_classifier_free_guidance=False, device=torch.device("cuda"))
            comuni = dict(prompt_embeds=frase, prompt_attention_mask=maschera, num_frames=fotogrammi, frame_rate=24,
                          guidance_scale=1.0, decode_timestep=0.05, decode_noise_scale=0.025, image_cond_noise_scale=0.0,
                          callback_on_step_end=passo_fatto, generator=caso, output_type="pil")
            quadri = pipe(conditions=[inizio_piccolo], width=larghezza, height=altezza, timesteps=PASSI_DISTILLATI,
                          **comuni).frames[0]
            pipe.vae.decoder.to("cpu")
            torch.cuda.empty_cache()
            libera = libera_gb()
            if libera >= GRANDE_GB:
                try:
                    grandi = _video_grande(pipe, quadri, partenza, prima_grande, comuni)
                except (RuntimeError, ValueError) as e:  # memoria finita: c'è già il video piccolo
                    niente_gioco()
                    print(f"video: secondo passaggio non riuscito ({str(e)[:200]})", flush=True)
            else:
                print(f"video: niente secondo passaggio, scheda video libera {libera:.1f} GB", flush=True)
        finally:
            pipe.vae.encoder.to("cpu")  # finito il video la scheda torna libera per la voce
            pipe.vae.decoder.to("cpu")
            torch.cuda.empty_cache()
        nome = uscita.rsplit(".", 1)[0]
        np.savez(nome + "_coda.npz", piccoli=np.stack([np.asarray(q) for q in quadri[-CODA:]]),
                 grandi=np.stack([np.asarray(q) for q in grandi[-CODA:]]) if grandi else np.zeros(0, np.uint8))
        fatti = grandi or quadri
        if prima:
            fatti = fatti[CODA:]  # quelli della clip di prima ci sono già
        export_to_video(fatti, uscita, fps=24, quality=9)  # quasi senza perdite: la rifinitura viene dopo
        ultimo = nome + "_ultimo.jpg"
        fatti[-1].save(ultimo, quality=95)  # per continuare con la clip successiva
        print(f"video {fatti[0].width}x{fatti[0].height}, {len(fatti)} fotogrammi in {time.time() - inizio:.1f}s", flush=True)
        return {"video": uscita, "ultimo": ultimo, "secondi": round(len(fatti) / 24, 1), "coda": nome + "_coda.npz",
                "misura": list(fatti[0].size)}


def _coda_di(video: str) -> tuple[list, list]:
    """Gli ultimi fotogrammi di una clip fatta prima, piccoli e grandi (vuoti se non ci sono)."""
    from PIL import Image

    try:
        with np.load(video.rsplit(".", 1)[0] + "_coda.npz") as d:
            piccoli, grandi = d["piccoli"], d["grandi"]
        return [Image.fromarray(q) for q in piccoli], [Image.fromarray(q) for q in grandi] if grandi.ndim == 4 else []
    except (OSError, KeyError, ValueError, AttributeError):
        return [], []


def _video_grande(pipe, quadri, partenza, prima_grande, comuni) -> list:
    """Il secondo passaggio: gli stessi fotogrammi, ridisegnati una volta e mezza più grandi."""
    from diffusers.pipelines.ltx.pipeline_ltx_condition import LTXVideoCondition

    inizio = time.time()
    larghezza, altezza = MISURE_VIDEO[quadri[0].size]
    vae = pipe.vae
    with torch.no_grad():
        x = pipe.video_processor.preprocess_video(_ingrandisci(quadri, larghezza, altezza), altezza, larghezza)
        vae.use_framewise_encoding = True  # a gruppi di fotogrammi: molta meno memoria
        try:
            x = vae.encode(x.to("cuda", dtype=vae.dtype)).latent_dist.mode()
        finally:
            vae.use_framewise_encoding = False
        x = pipe._normalize_latents(x, vae.latents_mean, vae.latents_std)
    torch.cuda.empty_cache()
    print(f"video: riletto in grande in {time.time() - inizio:.0f}s", flush=True)
    if prima_grande and prima_grande[0].size == (larghezza, altezza):
        da = LTXVideoCondition(video=prima_grande, frame_index=0)
    else:
        da = LTXVideoCondition(image=_ingrandisci([partenza], larghezza, altezza)[0], frame_index=0)
    fatti = pipe(conditions=[da], width=larghezza, height=altezza, latents=x, timesteps=PASSI_GRANDE,
                 denoise_strength=1 - 0.9 / len(PASSI_GRANDE), **comuni).frames[0]
    print(f"video: {larghezza}x{altezza} in {time.time() - inizio:.0f}s", flush=True)
    return fatti


# --- I modelli nuovi si scaricano da soli, in sottofondo -------------------------
# Uno alla volta, finché non ci sono tutti: se il PC si spegne a metà, alla prossima accensione si continua.
# I modelli grandi in cartelle «dirette» (modelli\diretti\<nome>): lì un download interrotto riprende da dove era
# (nella cache normale ripartiva da zero a ogni riavvio, e con la linea lenta erano ore perse)
DIRETTI = os.path.join(args.modelli or ".", "diretti")
GRANDI = {"VAST-AI/TripoSG", "Lightricks/LTX-Video", "city96/t5-v1_1-xxl-encoder-bf16"}
DA_SCARICARE = [
    ("3D", "VAST-AI/TripoSG", None), ("3D", "briaai/RMBG-1.4", ["*.json", "*.py", "model.safetensors"]),
    ("video","Lightricks/LTX-Video", ["ltxv-2b-0.9.8-distilled.safetensors", "model_index.json", "scheduler/*",
                                      "tokenizer/*"]),
    ("video", LETTORE_T5, None),
]
_scaricati: dict[str, bool] = {}
_scaricando = ""


def cartella_diretta(repo: str) -> str:
    """La cartella di un modello grande se è scaricato per intero, "" se no."""
    cartella = os.path.join(DIRETTI, repo.replace("/", "--"))
    return cartella if os.path.exists(os.path.join(cartella, ".completo")) else ""


def _presente(repo: str, schemi) -> bool:
    from huggingface_hub import snapshot_download

    if repo in GRANDI:
        return bool(cartella_diretta(repo))
    try:
        cartella = snapshot_download(repo, local_files_only=True, allow_patterns=schemi)
        return any(f.endswith((".safetensors", ".pth", ".bin", ".pt")) for _, _, nomi in os.walk(cartella) for f in nomi)
    except Exception:  # noqa: BLE001
        return False


def scarica(repo: str, schemi):
    from huggingface_hub import snapshot_download

    if repo in GRANDI:  # nella cartella diretta: riprende dai pezzi già scaricati, anche dopo un riavvio
        from scaricatore import scarica_modello

        scarica_modello(repo, os.path.join(DIRETTI, repo.replace("/", "--")), schemi,
                        avvisa=lambda testo: print(testo, flush=True))
    else:
        snapshot_download(repo, allow_patterns=schemi)


def pronto(parte: str) -> bool:
    """Tutti i modelli di una funzione («3D», «video») sono sul disco."""
    if parte not in _scaricati:
        _scaricati[parte] = all(_presente(r, s) for p, r, s in DA_SCARICARE if p == parte)
    return _scaricati[parte]


def scarica_mancanti():
    global _scaricando

    time.sleep(60)  # prima la voce e le immagini: i download dopo, con calma
    for parte, repo, schemi in DA_SCARICARE:
        while not _presente(repo, schemi):
            _scaricando = repo
            try:
                scarica(repo, schemi)
                print(f"scaricato {repo}", flush=True)
            except RuntimeError as e:  # GiaInCorso: lo sta scaricando un altro programma, si aspetta che finisca
                if type(e).__name__ != "GiaInCorso":
                    print(f"download di {repo} interrotto ({e}): riprovo tra un minuto", flush=True)
                time.sleep(60)
            except Exception as e:  # noqa: BLE001
                print(f"download di {repo} interrotto ({e}): riprovo tra un minuto", flush=True)
                time.sleep(60)
        _scaricati.pop(parte, None)  # ricontrollato alla prossima domanda
    _scaricando = ""


def immagini_nella_ram():
    with _lock_immagini:
        if _immagini is not None and _ultimo_uso_immagini:
            if not _z_image:  # Z-Image è già in RAM: sulla scheda video sale solo mentre disegna
                _immagini.to("cpu")
            else:  # resta solo il suo «sviluppatore» (VAE): torna nella RAM anche lui, ogni MB serve alla voce
                _immagini.vae.to("cpu")
            torch.cuda.empty_cache()
            globals()["_ultimo_uso_immagini"] = 0.0


def libera_scheda_video():
    """Dopo 5 minuti senza immagini, il modello torna nella RAM: la scheda video resta libera (es. per giocare)."""
    while True:
        time.sleep(30)
        if _ultimo_uso_immagini and time.time() - _ultimo_uso_immagini > 300:
            immagini_nella_ram()


RIPOSO = 600  # secondi senza lavoro: poi il programma si chiude da solo
_attivita = {"ultima": time.time(), "in_corso": 0}
_lock_attivita = threading.Lock()


def segna_attivita(cambio: int = 0):
    with _lock_attivita:
        _attivita["in_corso"] = max(0, _attivita["in_corso"] + cambio)
        _attivita["ultima"] = time.time()


def chiudi_se_inutile():
    """Niente di superfluo acceso a consumare RAM, scheda video e memoria. Dopo 10
    minuti senza lavoro il programma si chiude: libera la RAM (Z-Image da solo ne tiene diversi GB anche dopo aver
    lasciato la scheda video) e la scheda video. Morgana lo riaccende alla prossima immagine, video o modello 3D
    (vedi voce.avvia_locale): la prima volta ci mette una ventina di secondi in più a caricare il modello."""
    while True:
        time.sleep(30)
        with _lock_attivita:
            libero = (_attivita["in_corso"] == 0 and not _scaricando
                      and time.time() - _attivita["ultima"] > RIPOSO)
        if libero:
            print(f"{RIPOSO // 60} minuti senza lavoro: mi chiudo (Morgana mi riaccende quando serve)", flush=True)
            os._exit(0)


class Gestore(BaseHTTPRequestHandler):
    def _rispondi(self, codice: int, corpo: bytes, tipo: str):
        self.send_response(codice)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        if not chiamata_di_morgana(self.headers):  # una pagina web aperta nel browser non può chiedere lavori
            self._rispondi(403, b"", "text/plain")
            return
        segna_attivita()  # «/stato» lo chiede Morgana subito prima di un lavoro: intanto non ci si chiude
        if self.path == "/stato":
            stato = {"pronta": True, "errore": _errore, "gpu": torch.cuda.is_available(),
                     "z_image": _z_image or bool(cartella_z_image()[0]), "zone": True, "video": _video is not None or pronto("video"),
                     "modello3d": _triposg is not None or pronto("3D"),
                     "scaricando": _scaricando}
            self._rispondi(200, json.dumps(stato).encode(), "application/json")
        else:
            self._rispondi(404, b"", "text/plain")

    def do_POST(self):
        if not chiamata_di_morgana(self.headers):  # es. un sito che prova a far scrivere file dove vuole lui
            self.close_connection = True
            self._rispondi(403, b"", "text/plain")
            return
        segna_attivita(+1)  # finché un lavoro è in corso il programma non si chiude, per quanto duri
        try:
            self._post()
        finally:
            segna_attivita(-1)

    def _post(self):
        try:
            richiesta = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            if self.path == "/immagine":
                jpeg = genera_immagine(richiesta.get("descrizione", ""), int(richiesta.get("larghezza", 768)),
                                       int(richiesta.get("altezza", 512)), int(richiesta.get("seme", 0)),
                                       richiesta.get("formato", ""), richiesta.get("riferimento", ""),
                                       float(richiesta.get("forza", 0.6)))
                self._rispondi(200, jpeg, "image/jpeg")
            elif self.path == "/definisci":
                jpeg = definisci_immagine(richiesta["immagine"], richiesta.get("descrizione", ""),
                                          int(richiesta.get("seme", 0)), tuple(richiesta.get("rumore") or RUMORE))
                self._rispondi(200 if jpeg else 204, jpeg or b"", "image/jpeg")
            elif self.path == "/maschera":
                self._rispondi(200, maschera_soggetto(richiesta["immagine"], richiesta.get("riquadro")), "image/png")
            elif self.path == "/ritocca":
                jpeg = ritocca_immagine(richiesta["immagine"], richiesta["maschera"], richiesta.get("descrizione", ""),
                                        int(richiesta.get("seme", 0)), bool(richiesta.get("leggero")), bool(richiesta.get("svuota")),
                                        bool(richiesta.get("sfondo")))
                self._rispondi(200, jpeg, "image/jpeg")
            elif self.path == "/video":
                esito = genera_video_ltx(richiesta["immagine"], richiesta.get("descrizione", ""), richiesta["uscita"],
                                         int(richiesta.get("fotogrammi", 97)), int(richiesta.get("seme", 0)),
                                         richiesta.get("continua") or "")
                self._rispondi(200, json.dumps(esito).encode(), "application/json")
            elif self.path == "/modello3d":
                esito = genera_modello3d(richiesta["immagine"], richiesta["uscita"], float(richiesta.get("altezza_mm", 100)),
                                         int(richiesta.get("facce", 150000)), int(richiesta.get("seme", 0)),
                                         bool(richiesta.get("foto_vera")), bool(richiesta.get("dritta")))
                self._rispondi(200, json.dumps(esito).encode(), "application/json")
            elif self.path == "/libera-immagini":  # subito, senza aspettare 5 minuti: torna la voce Qwen
                immagini_nella_ram()
                self._rispondi(200, b"{}", "application/json")
            elif self.path == "/pausa":  # modalità gioco: l'utente gioca, la scheda video è del gioco
                if richiesta.get("attiva"):
                    PAUSA_GIOCO.set()
                    print("modalità gioco: lavori fermi finché dura la partita", flush=True)
                else:
                    PAUSA_GIOCO.clear()
                self._rispondi(200, b"{}", "application/json")
            else:
                self._rispondi(404, b"", "text/plain")
        except Exception as e:  # noqa: BLE001
            print(f"errore in {self.path}: {type(e).__name__}: {str(e)[:500]}", flush=True)
            e.__traceback__ = None  # tiene in mano i pezzi caricati a metà
            gc.collect()
            torch.cuda.empty_cache()
            self._rispondi(500, str(e).encode("utf-8", "replace"), "text/plain; charset=utf-8")

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    niente_rallentamenti()
    if args.genitore:
        threading.Thread(target=sorveglia_morgana, args=(args.genitore,), daemon=True).start()
    server = server_unico(ThreadingHTTPServer, args.porta, Gestore)
    threading.Thread(target=libera_scheda_video, daemon=True).start()
    threading.Thread(target=chiudi_se_inutile, daemon=True).start()
    threading.Thread(target=scarica_mancanti, daemon=True).start()  # 3D e video, se mancano
    server.serve_forever()
