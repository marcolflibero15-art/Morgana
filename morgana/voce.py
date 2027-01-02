"""Voce di Morgana e riconoscimento di chi sta parlando.

Una voce sola, sempre la stessa (quella scelta nel pannello Voci): se non è pronta si aspetta lei, e se proprio non
risponde Morgana resta in silenzio (la risposta è scritta in chat) invece di parlare con una voce di riserva diversa.
L'eccezione è ElevenLabs (voce online a crediti): quando non risponde parla la voce di prima, mai muta, e l'utente
lo legge in chat una volta."""
import asyncio
import base64
import hashlib
import json
import logging
import os
import re
import threading
import time
import uuid
import wave
from pathlib import Path

import httpx
import numpy as np

from . import config, frasi_pronte, memoria, sistema, toni

log = logging.getLogger("morgana.voce")
CARTELLA_AUDIO = config.GENERATI / "audio"
CARTELLA_FRASI = CARTELLA_AUDIO / "frasi"  # frasi brevi già pronte (saluti, "Dimmi!"...): niente attesa né quota
CARTELLA_FRASI.mkdir(parents=True, exist_ok=True)

VOCI_GEMINI = {"Achernar": "morbida", "Sulafat": "calda", "Vindemiatrix": "gentile", "Despina": "dolce",
               "Aoede": "ariosa", "Leda": "giovane", "Callirrhoe": "tranquilla", "Kore": "decisa"}
VOCI_EDGE = {"it-IT-ElsaNeural": "Elsa", "it-IT-IsabellaNeural": "Isabella",
             "fr-FR-VivienneMultilingualNeural": "Vivienne", "de-DE-SeraphinaMultilingualNeural": "Seraphina",
             "en-US-AvaMultilingualNeural": "Ava", "en-US-EmmaMultilingualNeural": "Emma"}
# Ogni modello vocale di Google ha la sua quota gratuita giornaliera: finita una si passa all'altro, poi a Microsoft
MODELLI_GEMINI = [m.strip() for m in config.VOCE_GEMINI_MODELLI.split(",") if m.strip()]
_pausa_modello: dict[str, float] = {}
_in_preparazione: dict[str, tuple[asyncio.Task, float]] = {}
ultimo_motore = ""  # con quale motore è uscito l'ultimo audio (per capire se è servita una voce di riserva)
# cambia quando cambia il modo di generare la voce: le frasi brevi già pronte si rifanno, così suonano come le altre
VERSIONE_VOCE = "2"
frasi_dette: list[tuple[float, str]] = []  # ciò che Morgana ha detto da poco: se il microfono lo risente, è un'eco


def ricorda_detto(testo: str):
    adesso = time.time()
    frasi_dette.append((adesso, testo.lower()))
    del frasi_dette[:-20]
    frasi_dette[:] = [(t, f) for t, f in frasi_dette if adesso - t < 180]

# Modello gratuito per le "impronte vocali" (circa 25 MB, scaricato al primo uso)
MODELLO_VOCE_URL = ("https://github.com/k2-fsa/sherpa-onnx/releases/download/"
                    "speaker-recongition-models/wespeaker_en_voxceleb_resnet34.onnx")
MODELLO_VOCE = config.MODELLI / "wespeaker_en_voxceleb_resnet34.onnx"
LIVELLI = ("proprietario", "fidato", "ospite")

_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍]+")


def pulisci_per_voce(testo: str, lingua: str = "it") -> str:
    from . import parlato

    testo = toni.togli(testo)  # i segni del tono ([ironica], [canta]…) non si leggono mai
    testo = re.sub(r"```.*?```", " Il codice te l'ho scritto nella chat. ", testo, flags=re.S)
    testo = re.sub(r"https?://\S+", "il link in chat", testo)
    testo = re.sub(r"[*_#`>|]+", "", testo)
    testo = _EMOJI.sub("", testo)
    if not lingua or lingua == "it":  # orari, gradi, euro, sigle: come si dicono (vedi parlato.py)
        try:
            testo = parlato.a_voce(testo)
        except Exception:  # noqa: BLE001  (mai senza voce per una regola sbagliata)
            pass
    testo = re.sub(r"\s+", " ", testo).strip()
    if len(testo) > 900:
        taglio = testo[:900].rsplit(". ", 1)[0]
        testo = taglio + ". Il resto te l'ho scritto nella chat."
    return testo


def come_si_pronuncia(testo: str, lingua: str = "it") -> str:
    """Il testo come lo riceve la voce, qualunque sia: numeri in parole, sigle lettera per lettera, le parole insegnate
    dall'utente (parlato.pronuncia). Nei sottotitoli e nella chat resta scritto normale."""
    if lingua and lingua != "it":
        return testo
    from . import parlato

    try:
        return parlato.pronuncia(testo) or testo
    except Exception:  # noqa: BLE001  (mai senza voce per una regola sbagliata)
        log.exception("Pronuncia non applicata")
        return testo


def url_audio(percorso: Path | None) -> str | None:
    return "/media/generati/" + Path(percorso).relative_to(config.GENERATI).as_posix() if percorso else None


def scelta() -> tuple[str, str]:
    """(motore, voce) scelti nel pannello Voci dell'app, altrimenti quelli del file impostazioni."""
    motore = memoria.leggi("voce_motore", config.VOCE_MOTORE)
    predefinita = {"gemini": config.VOCE_GEMINI, "locale": config.VOCE_LOCALE}.get(motore, config.VOCE_TTS)
    return motore, memoria.leggi("voce_nome", predefinita)


# --- Voce locale (scheda video) ------------------------------------------------------
CARTELLA_LOCALE = config.MODELLI_LOCALI.parent / "voce_locale"
CARTELLA_VOCI_LOCALI = CARTELLA_LOCALE / "voci"
_processo_locale = None
_registro_locale = None
_coda_locale: asyncio.Lock | None = None


def locale_installata() -> bool:
    return (CARTELLA_LOCALE / "venv" / "Scripts" / "pythonw.exe").exists() and (CARTELLA_LOCALE / "pronta.txt").exists()


def voci_locali() -> dict[str, str]:
    """Voci da imitare: ogni file .wav nella cartella voci (circa 10 secondi di parlato chiaro)."""
    voci = {f.stem: str(f) for f in sorted(CARTELLA_VOCI_LOCALI.glob("*.wav"))}
    voci["predefinita"] = ""
    return voci


def _url_locale(percorso: str) -> str:
    return f"http://127.0.0.1:{config.VOCE_LOCALE_PORTA}{percorso}"


def avvia_locale() -> bool:
    """Accende il programma della scheda video (immagini, video, 3D): i modelli si caricano al primo utilizzo."""
    import subprocess

    global _processo_locale
    if not locale_installata():
        return False
    acceso = _processo_locale is not None and _processo_locale.poll() is None
    if not acceso:
        try:
            httpx.get(_url_locale("/stato"), timeout=1)
            acceso = True
        except Exception:
            pass
    if acceso:
        return True
    # si chiude da solo dopo 10 minuti senza lavoro (voce_locale_server.chiudi_se_inutile) e qui si riaccende: il
    # registro della volta prima si chiude, per non lasciare file aperti a ogni riaccensione
    global _registro_locale
    if _registro_locale:
        _registro_locale.close()
    registro = _registro_locale = open(CARTELLA_LOCALE / "voce.log", "a", encoding="utf-8")  # messaggi del programma
    comando = [str(CARTELLA_LOCALE / "venv" / "Scripts" / "pythonw.exe"), str(Path(__file__).with_name("voce_locale_server.py")),
               "--porta", str(config.VOCE_LOCALE_PORTA), "--genitore", str(os.getpid()),
               "--modelli", str(CARTELLA_LOCALE / "modelli")]
    _processo_locale = subprocess.Popen(comando, stdout=registro, stderr=registro,
                                        env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
                                        creationflags=subprocess.CREATE_NO_WINDOW)
    log.info("Avvio il programma della scheda video...")
    return True


async def server_locale_pronto(secondi: float = 20) -> bool:
    fine = time.time() + secondi
    while time.time() < fine:
        if await stato_locale() is not None:
            return True
        await asyncio.sleep(1)
    return False


async def stato_locale() -> dict | None:
    try:
        async with httpx.AsyncClient(timeout=2) as c:
            return (await c.get(_url_locale("/stato"))).json()
    except Exception:
        return None


# --- Voce Qwen3-TTS (scheda video, programma a parte: la più naturale) -------------------
CARTELLA_QWEN = config.MODELLI_LOCALI.parent / "voce_qwen"
_processo_qwen = None
_immagini_fino = 0.0  # Qwen e le immagini insieme non ci stanno negli 8 GB della scheda video
_ripresa: asyncio.Task | None = None
_qwen_preparata = ""  # l'ultima voce fatta "scaldare": non serve chiederlo a ogni frase
_qwen_c_e = False


def qwen_installata() -> bool:
    global _qwen_c_e
    if not _qwen_c_e:  # si controlla sul disco finché non c'è; poi basta
        modello = CARTELLA_QWEN / "modelli" / "hub" / "models--Qwen--Qwen3-TTS-12Hz-1.7B-Base" / "snapshots"
        _qwen_c_e = (CARTELLA_QWEN / "venv" / "Scripts" / "pythonw.exe").exists() and any(modello.glob("*/model.safetensors"))
    return _qwen_c_e


def motore_pc(nome_voce: str = "") -> str:
    """La voce del PC è Qwen3-TTS (le serve un campione da imitare): "qwen", oppure "" se non è installata."""
    return "qwen" if qwen_installata() and voci_locali().get(nome_voce) else ""


def _url_pc(motore: str, percorso: str) -> str:
    return f"http://127.0.0.1:{config.VOCE_QWEN_PORTA}{percorso}" if motore == "qwen" else _url_locale(percorso)


_accendo_qwen = threading.Lock()


def avvia_qwen(riferimento: str = "") -> bool:
    """Accende la voce del PC (o le dice quale voce preparare). Lo chiedono in tanti insieme all'avvio: uno solo l'accende."""
    if not _accendo_qwen.acquire(blocking=False):
        return True  # la sta già accendendo qualcun altro
    try:
        return _avvia_qwen(riferimento)
    finally:
        _accendo_qwen.release()


def _avvia_qwen(riferimento: str) -> bool:
    import subprocess

    global _processo_qwen, _qwen_preparata
    if not qwen_installata() or time.time() < _immagini_fino or _al_gioco:
        return False  # durante le immagini (o una partita) la scheda video serve a loro: la voce aspetta
    acceso = _processo_qwen is not None and _processo_qwen.poll() is None
    if not acceso:
        try:
            httpx.get(_url_pc("qwen", "/stato"), timeout=1)
            acceso = True
        except Exception:
            pass
    if acceso:
        if riferimento and riferimento != _qwen_preparata:  # voce nuova: la si fa "scaldare" una volta
            try:
                httpx.post(_url_pc("qwen", "/prepara-voce"), json={"riferimento": riferimento}, timeout=2)
                _qwen_preparata = riferimento
            except Exception:
                pass
        return True
    _qwen_preparata = riferimento
    registro = open(CARTELLA_QWEN / "voce.log", "a", encoding="utf-8")
    comando = [str(CARTELLA_QWEN / "venv" / "Scripts" / "pythonw.exe"), str(Path(__file__).with_name("voce_qwen_server.py")),
               "--porta", str(config.VOCE_QWEN_PORTA), "--genitore", str(os.getpid()),
               "--modelli", str(CARTELLA_QWEN / "modelli")] + (["--riferimento", riferimento] if riferimento else [])
    _processo_qwen = subprocess.Popen(comando, stdout=registro, stderr=registro,
                                      env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
                                      creationflags=subprocess.CREATE_NO_WINDOW)
    log.info("Avvio la voce Qwen sulla scheda video...")
    return True


async def fai_posto_alle_immagini(secondi: float = 20):
    """Prima di creare un'immagine sulla scheda video: Qwen si toglie (se c'è) e torna `secondi` dopo l'ultima."""
    global _immagini_fino, _qwen_preparata
    _immagini_fino = time.time() + 600  # finché l'immagine non è finita
    if _ripresa:
        _ripresa.cancel()
    if qwen_installata():
        try:
            async with httpx.AsyncClient(timeout=60) as c:
                await c.post(_url_pc("qwen", "/libera"), json={})
        except Exception:
            pass  # Qwen non era acceso
    _pronta_fino.pop("qwen", None)
    _qwen_preparata = ""

    async def piu_tardi():
        global _immagini_fino
        await asyncio.sleep(secondi)
        try:
            async with httpx.AsyncClient(timeout=30) as c:  # l'immagine lascia la scheda video subito
                await c.post(_url_locale("/libera-immagini"), json={})
        except Exception:
            pass
        _immagini_fino = 0.0
        motore, nome = scelta()
        nome = nome if nome in voci_locali() else config.VOCE_LOCALE
        if motore in ("locale", "gemini") and motore_pc(nome) == "qwen" and not eleven_attiva():
            avvia_qwen(voci_locali()[nome])

    def immagine_finita():
        global _ripresa, _immagini_fino
        _immagini_fino = time.time() + secondi + 5
        _ripresa = asyncio.create_task(piu_tardi())

    return immagine_finita


# --- Partite: la voce del PC lascia tutta la scheda video al gioco ---------------------------------------------------
# Accesa, la voce del PC tiene circa 4 GB degli 8 della scheda video (e un paio di GB di memoria): con un gioco aperto
# non bastano per tutti e due (il gioco scatta, la voce arriva in ritardo) e l'utente chiudeva Morgana per giocare.
# Durante una partita il programma della voce si spegne del tutto e Morgana parla con la sua voce originale di Google
# (la stessa che Qwen imita); finito di giocare si riaccende da sola (vedi giochi_attivi.aggiorna).
_al_gioco = False


def voce_al_gioco() -> bool:
    return _al_gioco


async def lascia_la_voce_al_gioco(gioco: str = ""):
    global _al_gioco, _qwen_preparata, _voluta_fino, _video_guardata
    if _al_gioco:
        return
    if time.time() < _voluta_fino:  # riaccesa apposta: resta finché serve, se al gioco non manca il posto
        if time.time() - _video_guardata < 20:
            return
        _video_guardata = time.time()
        libera = await asyncio.to_thread(sistema.memoria_video_libera)
        if libera is None or libera >= VIDEO_STRETTA:
            return
        _rinuncia("al gioco manca memoria video")
    _al_gioco, _voluta_fino = True, 0.0
    _pronta_fino.pop("qwen", None)
    _qwen_preparata = ""
    log.info("Partita%s: spengo la voce del PC e lascio la scheda video al gioco (parlo con la mia voce originale di "
             "Google)", f" a {gioco}" if gioco else "")
    if qwen_installata():
        try:
            async with httpx.AsyncClient(timeout=30) as c:  # finisce la frase che sta dicendo, poi si spegne
                await c.post(_url_pc("qwen", "/esci"), json={})
        except Exception:
            pass  # non era accesa


def _riaccendi_qwen():
    if eleven_attiva():
        return  # parla ElevenLabs: la voce del PC resta spenta finché non serve
    motore, nome = scelta()
    nome = nome if nome in voci_locali() else config.VOCE_LOCALE
    if motore in ("locale", "gemini") and motore_pc(nome) == "qwen":
        avvia_qwen(voci_locali()[nome])


async def riprendi_la_voce_dopo_il_gioco():
    global _al_gioco, _voluta_fino, _rinuncia_fino
    _voluta_fino = _rinuncia_fino = 0.0
    if not _al_gioco:
        return
    _al_gioco = False
    log.info("Finito di giocare: riaccendo la voce del PC")
    await asyncio.to_thread(_riaccendi_qwen)


# In partita, quando anche la voce di Google non risponde (quota finita, niente internet), la voce del PC si riaccende apposta e
# resta accesa finché serve: spegnerla subito perché c'è il gioco, e riaccenderla alla frase dopo, vuol dire restare muta e intanto
# disturbare la partita. Si riaccende solo se sulla scheda video c'è posto per tutti e due; se no le risposte restano scritte per un
# po', e l'utente lo sa. Gli annunci sempre uguali escono comunque: sono già pronti (frasi_pronte.py).
VIDEO_PER_LA_VOCE = 4600   # MB liberi che servono per riaccenderla con un gioco aperto
VIDEO_STRETTA = 350        # con meno di così il gioco sta soffrendo: la scheda torna tutta sua
VOLUTA = 900               # secondi dall'ultima frase in cui resta accesa
RINUNCIA = 1200            # secondi in cui non ci si riprova
_voluta_fino, _voluta_dal, _rinuncia_fino, _video_guardata = 0.0, 0.0, 0.0, 0.0


async def _senza_google_in_partita() -> bool:
    """La voce di Google non risponde: si può parlare con quella del PC? (fuori dalle partite sempre)"""
    global _al_gioco, _voluta_fino, _voluta_dal
    if not _al_gioco:
        if _voluta_fino:
            _voluta_fino = time.time() + VOLUTA
        return True
    if time.time() < _rinuncia_fino or not qwen_installata():
        return False
    libera = await asyncio.to_thread(sistema.memoria_video_libera)
    if libera is not None and libera < VIDEO_PER_LA_VOCE:
        _rinuncia(f"sulla scheda video restano {libera:.0f} MB")
        return False
    _al_gioco, _voluta_dal, _voluta_fino = False, time.time(), time.time() + VOLUTA
    log.info("Partita in corso ma la voce di Google non risponde: riaccendo la voce del PC e la tengo finché serve")
    return True


def _rinuncia(perche: str):
    global _rinuncia_fino, _voluta_fino
    _rinuncia_fino, _voluta_fino = time.time() + RINUNCIA, 0.0
    log.info("In partita non riesco a parlare (%s): per %d minuti rispondo per iscritto", perche, RINUNCIA // 60)
    oggi = time.strftime("%Y-%m-%d")
    if avviso_voce and memoria.leggi("voce_partita_detto", "") != oggi:
        memoria.imposta("voce_partita_detto", oggi)
        try:
            avviso_voce("La mia voce online ha finito la quota di oggi e la scheda video serve al gioco: finché giochi ti rispondo per iscritto. "
                        "Gli annunci di draghi e Barone te li dico lo stesso.")
        except Exception:  # noqa: BLE001
            log.exception("Avviso della voce non mandato")


def avvia_subito() -> bool:
    """All'apertura di Morgana, prima del resto: la voce del PC è la parte più lenta a prepararsi (a PC appena acceso
    più di due minuti), quindi parte per prima e si carica mentre si prepara tutto il resto. Solo se il campione da
    imitare ha già il suo testo (la prima volta lo scrive Whisper, più avanti: vedi prepara_testi_campioni)."""
    if eleven_attiva():
        return False  # parla ElevenLabs: la voce del PC si accende solo se serve come riserva (scheda video libera)
    motore, nome = scelta()
    nome = nome if nome in voci_locali() else config.VOCE_LOCALE
    riferimento = voci_locali().get(nome, "")
    if motore not in ("locale", "gemini") or motore_pc(nome) != "qwen" or not riferimento \
            or not Path(riferimento).with_suffix(".txt").exists():
        return False
    return avvia_qwen(riferimento)


def avvia_voce_pc(nome_voce: str) -> str:
    """Accende il programma della voce del PC (Qwen) e restituisce il motore ("" se non c'è)."""
    motore = motore_pc(nome_voce)
    if motore == "qwen":
        avvia_qwen(voci_locali().get(nome_voce, ""))
    return motore


_pronta_fino: dict[str, float] = {}  # voce del PC già vista pronta: per un minuto non serve richiederlo


async def stato_pc(motore: str) -> dict | None:
    if _pronta_fino.get(motore, 0) > time.time():
        return {"pronta": True}
    try:
        async with httpx.AsyncClient(timeout=2) as c:
            stato = (await c.get(_url_pc(motore, "/stato"))).json()
    except Exception:
        return None
    if stato.get("pronta"):
        _pronta_fino[motore] = time.time() + 60
    return stato


async def voce_pc_pronta(nome_voce: str, secondi: float = 150) -> str:
    """Accende la voce del PC se serve e aspetta che sia pronta (all'accensione del PC o dopo un'immagine ci vuole
    un po'): restituisce il motore, "" se non c'è o non arriva in tempo."""
    motore = await asyncio.to_thread(avvia_voce_pc, nome_voce)  # può chiedere al programma della voce: fuori dal ciclo
    if not motore:
        return ""
    fine, giri = time.time() + secondi, 0
    while True:
        stato = await stato_pc(motore)
        if stato and stato.get("pronta"):
            return motore
        if stato and stato.get("errore"):
            log.warning("Voce del PC (%s) non disponibile: %s", motore, stato["errore"])
            return ""
        if time.time() > fine:
            log.warning("La voce del PC (%s) non è pronta dopo %d secondi", motore, secondi)
            return ""
        giri += 1
        if not stato and giri % 10 == 0:  # spenta (es. finita un'immagine): si riaccende
            await asyncio.to_thread(avvia_voce_pc, nome_voce)
        await asyncio.sleep(0.5)


async def attendi_voce_pc(nome_voce: str, secondi: float = 150) -> bool:
    return bool(await voce_pc_pronta(nome_voce, secondi))


async def prepara_testi_campioni():
    """Qwen imita bene una voce solo se sa cosa dice il campione: per i .wav senza il loro .txt
    lo scrive Whisper (una volta sola)."""
    from . import llm

    for campione in sorted(CARTELLA_VOCI_LOCALI.glob("*.wav")):
        testo = campione.with_suffix(".txt")
        if testo.exists():
            continue
        try:
            trascritto = await llm.trascrivi(campione)
        except Exception as e:
            log.warning("Testo del campione %s non trascritto: %s", campione.name, e)
            continue
        if trascritto:
            testo.write_text(trascritto, encoding="utf-8")
            log.info("Testo del campione %s: %s", campione.stem, trascritto[:80])


CAMPIONE_DA_COPIARE = ("Ciao, sono Morgana. Ho dato un'occhiata alla tua giornata: alle cinque hai la palestra "
                       "e stasera il cielo sarà sereno. Ricordati di bere un po' d'acqua, va bene?")


async def copia_voce_google(nome: str) -> Path | None:
    """Crea con Google (1 sola frase della quota) un campione di una sua voce, da far imitare alla voce locale:
    da quel momento quella voce si può usare senza limiti."""
    if nome not in VOCI_GEMINI:
        return None
    percorso = await _gemini(CAMPIONE_DA_COPIARE, nome)
    if not percorso:
        return None
    CARTELLA_VOCI_LOCALI.mkdir(parents=True, exist_ok=True)
    destinazione = CARTELLA_VOCI_LOCALI / f"{nome}.wav"
    percorso.replace(destinazione)
    destinazione.with_suffix(".txt").write_text(CAMPIONE_DA_COPIARE, encoding="utf-8")  # per Qwen
    log.info("Voce Google %s copiata sul PC", nome)
    return destinazione


def voce_del_pc() -> str:
    """La voce che parla quando parla il PC ("" se il programma della voce non c'è, o se l'utente ne ha scelta una solo online)."""
    motore, nome = scelta()
    nome = nome if nome in voci_locali() else config.VOCE_LOCALE
    return nome if motore in ("locale", "gemini") and motore_pc(nome) == "qwen" else ""


def firma_pronte(nome_voce: str) -> str:
    """Di chi sono le frasi pronte: la voce originale e la sua copia sul PC sono la stessa voce."""
    return f"{VERSIONE_VOCE}|{nome_voce}|{config.VOCE_CALDA}"


async def pcm_del_pc(testo: str, nome_voce: str) -> bytes | None:
    """Una frase detta dalla voce del PC, se è già accesa (PCM 16 bit, 24 kHz)."""
    try:
        async with httpx.AsyncClient(timeout=60) as c:
            r = await c.post(_url_pc("qwen", "/parla"), json=_richiesta_pc(testo, nome_voce))
    except Exception:  # noqa: BLE001
        return None
    return r.content[44:] if r.status_code == 200 else None


def _richiesta_pc(testo: str, nome_voce: str, lingua: str = "it") -> dict:
    """Cosa si chiede al programma della voce del PC. La lingua solo se non è l'italiano (l'interprete): in italiano
    la richiesta resta quella di sempre."""
    richiesta = {"testo": come_si_pronuncia(testo, lingua), "riferimento": voci_locali().get(nome_voce, ""), "calda": config.VOCE_CALDA}
    if lingua and lingua != "it":
        richiesta["lingua"] = lingua
    return richiesta


async def _locale(testo: str, voce: str, lingua: str = "it") -> Path | None:
    global _coda_locale
    if _al_gioco:  # partita: la voce del PC è spenta, parla la sua voce originale
        originale = await _gemini(testo, voce, lingua)
        if originale:
            return originale
        if not await _senza_google_in_partita():
            return None
    motore = await voce_pc_pronta(voce, 60)  # si sta ancora preparando: si aspetta lei, non un'altra voce
    if not motore:
        return None
    _coda_locale = _coda_locale or asyncio.Lock()
    try:
        async with _coda_locale:  # una frase alla volta, nell'ordine giusto
            async with httpx.AsyncClient(timeout=120) as c:
                r = await c.post(_url_pc(motore, "/parla"), json=_richiesta_pc(testo, voce, lingua))
    except Exception as e:
        log.warning("Voce locale non riuscita: %s", e)
        return None
    if r.status_code != 200:
        log.warning("Voce locale: errore %s %s", r.status_code, r.text[:200])
        return None
    destinazione = CARTELLA_AUDIO / f"l_{uuid.uuid4().hex[:10]}.wav"
    destinazione.write_bytes(r.content)
    return destinazione


def imposta(motore: str, voce: str):
    memoria.imposta("voce_motore", motore)
    memoria.imposta("voce_nome", voce)


async def _gemini(testo: str, voce: str, lingua: str = "it", tono: str = "") -> Path | None:
    """`tono`: ironica, ride, canta… (toni.py): la stessa voce, detta in quel modo."""
    chiave = config.env("GEMINI_API_KEY")
    if not chiave:
        return None
    testo = come_si_pronuncia(testo, lingua)
    stile = config.VOCE_STILE  # «Leggi in italiano con voce...»: per l'interprete, nella lingua della traduzione
    if lingua and lingua != "it":
        stile = stile.replace("in italiano", "nella lingua del testo")
    if tono in toni.TONI:
        stile = toni.stile_google(tono, lingua)
    for modello in MODELLI_GEMINI:
        if _pausa_modello.get(modello, 0) > time.time():
            continue
        try:
            async with httpx.AsyncClient(timeout=60) as c:
                r = await c.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{modello}:generateContent",
                    headers={"x-goog-api-key": chiave},
                    json={"contents": [{"parts": [{"text": f"{stile} {testo}"}]}],
                          "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {
                              "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voce}}}}})
            if r.status_code == 400 and tono:
                # il modello non ha accettato il modo di dire: la frase si dice senza tono, e il modello resta
                # buono per le altre (è anche la riserva della voce del PC)
                log.info("Voce Google %s: tono «%s» non accettato (400)", modello, tono)
                return None
            if r.status_code != 200:
                # quota del giorno finita: inutile riprovare per ore; limite al minuto: basta un minuto
                attesa = 6 * 3600 if "PerDay" in r.text else 60 if r.status_code == 429 else 300
                _pausa_modello[modello] = time.time() + attesa
                log.warning("Voce Google %s non disponibile (%s): la salto per %d minuti", modello, r.status_code,
                            attesa // 60)
                continue
            pcm = base64.b64decode(r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
        except Exception as e:
            log.warning("Voce Google %s non riuscita: %s", modello, e)
            _pausa_modello[modello] = time.time() + 60
            continue
        destinazione = CARTELLA_AUDIO / f"g_{uuid.uuid4().hex[:10]}.wav"
        with wave.open(str(destinazione), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(24000)
            w.writeframes(pcm)
        return destinazione
    return None


async def _edge(testo: str, voce: str) -> Path | None:
    import edge_tts

    testo = come_si_pronuncia(testo)
    destinazione = CARTELLA_AUDIO / f"m_{uuid.uuid4().hex[:10]}.mp3"
    for tentativo in range(3):  # il servizio ogni tanto non risponde al primo colpo
        try:
            await edge_tts.Communicate(testo, voce, rate=config.VOCE_VELOCITA, pitch=config.VOCE_TONO).save(str(destinazione))
            return destinazione
        except Exception as e:
            if tentativo == 2:
                log.warning("Voce Microsoft non riuscita: %s", e)
            await asyncio.sleep(0.5)
    return None


# --- ElevenLabs: la voce online scelta dall'utente ---------------------------------------------------------------------
# Con la chiave di ElevenLabs (schermata delle chiavi, o ELEVENLABS_API_KEY in impostazioni.txt) Morgana parla con quella
# voce, in diretta. Se ElevenLabs non risponde (crediti del mese finiti, chiave sbagliata, niente internet) parla con la
# voce di prima (quella del PC, o l'originale di Google) e lo dice all'utente una volta: mai muta.
ELEVEN_URL = "https://api.elevenlabs.io"
ELEVEN_MODELLO = "eleven_flash_v2_5"  # il più veloce (circa 0,1 secondi) e consuma metà crediti; parla italiano
ELEVEN_PRIMA_VOCE = 6.0   # secondi entro cui deve arrivare il primo suono, poi parla la voce di riserva
ELEVEN_SILENZIO = 15.0    # a metà frase: più di così senza suono, la frase si ferma
ELEVEN_VOCE_RISERVA = "EXAVITQu4vr4xnSDxMaL"  # una voce femminile di base, se l'elenco delle voci non si può leggere
ELEVEN_LETTURE_MAX = 1500  # oltre, una lettura ad alta voce usa la voce del PC (con i crediti gratuiti finirebbe tutto)
_eleven_pausa = {"fino": 0.0, "motivo": "", "chiave": ""}
_eleven_cache: dict = {"voci": [], "voci_ts": 0.0, "conto": None, "conto_ts": 0.0}
avviso_voce = None  # la imposta main: una frase scritta all'utente (es. «crediti finiti: parlo con la voce di prima»)


class ElevenErrore(Exception):
    def __init__(self, motivo: str, dettaglio: str = ""):
        super().__init__(motivo)
        self.motivo, self.dettaglio = motivo, dettaglio


_eleven_pausa_letta = False


def _pausa_ricordata():
    """I crediti finiti restano finiti anche dopo un riavvio: senza saperlo, a ogni accensione la prima frase ci riprovava a vuoto e
    la voce del PC partiva tardi."""
    global _eleven_pausa_letta
    if _eleven_pausa_letta:
        return
    _eleven_pausa_letta = True
    try:
        d = json.loads(memoria.leggi("eleven_pausa", "") or "{}")
        if float(d.get("fino") or 0) > time.time():
            _eleven_pausa.update(fino=float(d["fino"]), motivo=str(d.get("motivo") or ""), chiave=str(d.get("chiave") or ""))
    except (ValueError, TypeError, KeyError):
        pass


def _togli_pausa():
    _eleven_pausa.update(fino=0.0, motivo="", chiave="")
    memoria.imposta("eleven_pausa", "")


def _impronta_chiave(chiave: str) -> str:
    return hashlib.sha1(chiave.encode()).hexdigest()[:10] if chiave else ""


def eleven_chiave() -> str:
    return config.env("ELEVENLABS_API_KEY")


def eleven_modello() -> str:
    return config.env("ELEVENLABS_MODELLO") or memoria.leggi("eleven_modello", "") or ELEVEN_MODELLO


def eleven_voce() -> str:
    """L'id della voce ElevenLabs scelta ("" = da scegliere: vedi eleven_scegli_voce)."""
    return memoria.leggi("eleven_voce", "") or config.env("ELEVENLABS_VOCE")


def eleven_voce_nome() -> str:
    return (memoria.leggi("eleven_voce_nome", "") or "").partition(" - ")[0].strip()


def eleven_accesa() -> bool:
    """La chiave c'è e l'utente non ha chiesto di tornare alla voce di prima (anche se adesso è in pausa)."""
    return bool(eleven_chiave()) and memoria.leggi("voce_eleven", "si") != "no"


def eleven_attiva() -> bool:
    """Si parla con ElevenLabs adesso? (accesa e non in pausa per crediti finiti o chiave da sistemare)"""
    if not eleven_accesa():
        return False
    _pausa_ricordata()
    if _eleven_pausa["chiave"] and _eleven_pausa["chiave"] != _impronta_chiave(eleven_chiave()):
        _togli_pausa()  # chiave nuova: si riprova subito
    return time.time() >= _eleven_pausa["fino"]


def eleven_in_pausa() -> str:
    """Perché ElevenLabs è in pausa ("" se non lo è)."""
    return _eleven_pausa["motivo"] if eleven_accesa() and time.time() < _eleven_pausa["fino"] else ""


def accendi_eleven(acceso: bool = True):
    memoria.imposta("voce_eleven", "si" if acceso else "no")
    if acceso:
        _togli_pausa()
        memoria.imposta("eleven_avvisato", "")


def _costo(testo: str, modello: str | None = None) -> float:
    """Crediti che consuma una frase (Flash e Turbo: mezzo credito a lettera, gli altri modelli uno)."""
    modello = modello or eleven_modello()
    return len(testo) * (0.5 if "flash" in modello or "turbo" in modello else 1.0)


def _intestazioni() -> dict:
    return {"xi-api-key": eleven_chiave()}


def _motivo_errore(stato: int, corpo: str) -> str:
    """Il tipo di errore, dal codice e dal campo «status» della risposta (il testo dell'errore non si mostra mai)."""
    corpo = corpo.lower()
    for motivo in ("quota_exceeded", "invalid_api_key", "missing_permissions", "detected_unusual_activity",
                   "voice_not_found", "too_many_concurrent_requests", "system_busy", "payment_required"):
        if motivo in corpo:
            return motivo
    if stato == 401:
        return "invalid_api_key"
    if stato == 429:
        return "too_many_concurrent_requests"
    if stato in (400, 404, 422) and "voice" in corpo:
        return "voice_not_found"
    return f"http_{stato}"


async def eleven_conto(forza: bool = False) -> dict | None:
    """Crediti del mese: {"usati", "limite", "rinnovo" (timestamp), "piano"}; None se la chiave non può leggerli."""
    if not eleven_chiave():
        return None
    if not forza and _eleven_cache["conto_ts"] > time.time() - 900:
        return _eleven_cache["conto"]
    _eleven_cache["conto_ts"] = time.time()
    try:
        async with httpx.AsyncClient(timeout=8) as c:
            r = await c.get(f"{ELEVEN_URL}/v1/user/subscription", headers=_intestazioni())
        if r.status_code != 200:
            log.info("Crediti di ElevenLabs non letti (%s)", _motivo_errore(r.status_code, r.text[:300]))
            _eleven_cache["conto"] = None
            return None
        d = r.json()
        _eleven_cache["conto"] = {"usati": int(d.get("character_count") or 0), "limite": int(d.get("character_limit") or 0),
                                  "rinnovo": float(d.get("next_character_count_reset_unix") or 0),
                                  "piano": str(d.get("tier") or "")}
    except Exception as e:  # noqa: BLE001
        log.info("Crediti di ElevenLabs non letti: %s", type(e).__name__)
        _eleven_cache["conto"] = None
    return _eleven_cache["conto"]


def eleven_crediti_rimasti() -> float | None:
    conto = _eleven_cache["conto"]
    return None if not conto or not conto["limite"] else max(0.0, conto["limite"] - conto["usati"])


def eleven_per_letture() -> bool:
    """Le letture lunghe con ElevenLabs solo con un piano grande (con i crediti gratuiti finirebbero in un giorno)."""
    conto = _eleven_cache["conto"]
    return bool(conto and conto["limite"] >= 100_000)


async def eleven_voci(forza: bool = False) -> list[dict]:
    """Le voci dell'account ElevenLabs: [{"id", "nome", "genere", "italiano", "categoria"}] (tenute un'ora)."""
    if not eleven_chiave():
        return []
    if not forza and _eleven_cache["voci"] and _eleven_cache["voci_ts"] > time.time() - 3600:
        return _eleven_cache["voci"]
    try:
        async with httpx.AsyncClient(timeout=10) as c:
            r = await c.get(f"{ELEVEN_URL}/v2/voices", headers=_intestazioni(), params={"page_size": 100})
        if r.status_code != 200:
            log.info("Voci di ElevenLabs non lette (%s)", _motivo_errore(r.status_code, r.text[:300]))
            return _eleven_cache["voci"]
        voci = []
        for v in r.json().get("voices") or []:
            if not isinstance(v, dict) or not isinstance(v.get("voice_id"), str):
                continue
            etichette = v.get("labels") or {}
            genere = str(etichette.get("gender") or "").lower()
            fatta_da_lui = str(v.get("category") or "") in ("cloned", "generated", "professional")
            if genere != "female" and not (fatta_da_lui and not genere):
                continue  # Morgana è una donna: solo voci femminili (e quelle create dall'utente senza genere indicato)
            lingue = [str(x.get("language") or "").lower() for x in (v.get("verified_languages") or []) if isinstance(x, dict)]
            # «Alice - Clear, Engaging Educator»: il nome è la prima parte (quella che si dice a voce)
            nome, _, descrizione = str(v.get("name") or "").partition(" - ")
            # madrelingua: la sua lingua è l'italiano. Le voci inglesi di base dicono di «parlare» anche italiano, ma
            # con il loro accento, che ogni tanto si sente
            madrelingua = (str(etichette.get("language") or "").lower() == "it"
                           or "ital" in str(etichette.get("accent") or "").lower()
                           or (bool(lingue) and lingue[0] == "it"))
            voci.append({"id": v["voice_id"], "nome": nome.strip(), "descrizione": descrizione.strip(),
                         "genere": genere, "italiano": madrelingua, "legge_italiano": "it" in lingue,
                         "accento": str(etichette.get("accent") or ""), "categoria": str(v.get("category") or "")})
        _eleven_cache.update(voci=voci, voci_ts=time.time())
    except Exception as e:  # noqa: BLE001
        log.info("Voci di ElevenLabs non lette: %s", type(e).__name__)
    return _eleven_cache["voci"]


def eleven_voci_note() -> list[dict]:
    """Le voci già lette (senza chiedere a ElevenLabs): per i comandi veloci."""
    return list(_eleven_cache["voci"])


def _punteggio_voce(v: dict) -> int:
    # una voce fatta dall'utente (clonata o disegnata) prima di tutte; poi le italiane madrelingua; poi femminili
    return (4 if v["categoria"] in ("cloned", "generated", "professional") else 0) + (3 if v["italiano"] else 0) \
        + (2 if v["genere"] == "female" else 0)


def eleven_voce_italiana(voce_id: str | None = None) -> bool | None:
    """La voce (quella scelta, se non si dice) è italiana madrelingua? None se non si sa ancora."""
    voce_id = voce_id or eleven_voce()
    trovata = next((v for v in _eleven_cache["voci"] if v["id"] == voce_id), None)
    return trovata["italiano"] if trovata else None


# --- Le voci italiane della libreria di ElevenLabs (gratis anche con l'account gratuito: 3 posti) -----------------------
_NON_ADATTE = re.compile(r"whisper|seduc|sultry|sensual|asmr|fairy|princess|child|bambin|old|anzian|cartoon|character",
                         re.I)
_libreria_cache: dict = {"voci": [], "ts": 0.0}


async def eleven_voci_italiane(forza: bool = False) -> list[dict]:
    """Voci femminili italiane madrelingua della libreria pubblica di ElevenLabs, che anche gli account gratuiti possono
    usare: [{"id", "proprietario", "nome", "descrizione", "accento", "eta", "uso", "anteprima", "aggiunta"}]."""
    if not eleven_chiave():
        return []
    if not forza and _libreria_cache["voci"] and _libreria_cache["ts"] > time.time() - 3600:
        return _libreria_cache["voci"]
    try:
        async with httpx.AsyncClient(timeout=12) as c:
            r = await c.get(f"{ELEVEN_URL}/v1/shared-voices", headers=_intestazioni(),
                            params={"language": "it", "gender": "female", "page_size": 40,
                                    "sort": "usage_character_count_1y"})
        if r.status_code != 200:
            log.info("Voci italiane di ElevenLabs non lette (%s)", _motivo_errore(r.status_code, r.text[:300]))
            return _libreria_cache["voci"]
        voci = []
        for v in r.json().get("voices") or []:
            if not isinstance(v, dict) or not v.get("free_users_allowed") or not v.get("voice_id") \
                    or not v.get("public_owner_id"):
                continue
            nome, _, descrizione = str(v.get("name") or "").partition(" - ")
            testo = f"{v.get('name')} {v.get('descriptive') or ''} {v.get('use_case') or ''} {v.get('age') or ''}"
            if _NON_ADATTE.search(testo):
                continue  # Morgana parla tutto il giorno: niente sussurri, personaggi o voci da fiaba
            voci.append({"id": str(v["voice_id"]), "proprietario": str(v["public_owner_id"]), "nome": nome.strip(),
                         "descrizione": descrizione.strip(), "accento": str(v.get("accent") or ""),
                         "eta": str(v.get("age") or ""), "uso": str(v.get("use_case") or ""),
                         "anteprima": str(v.get("preview_url") or ""), "aggiunta": bool(v.get("is_added_by_user"))})
        # prima l'italiano «standard» (senza accento regionale) e le voci per parlare, poi le altre
        voci.sort(key=lambda v: (v["accento"] not in ("standard", ""),
                                 v["uso"] not in ("conversational", "informative_educational")))
        _libreria_cache.update(voci=voci[:12], ts=time.time())
    except Exception as e:  # noqa: BLE001
        log.info("Voci italiane di ElevenLabs non lette: %s", type(e).__name__)
    return _libreria_cache["voci"]


async def eleven_anteprima(voce_id: str) -> Path | None:
    """Il breve audio di prova di una voce della libreria (lo dà ElevenLabs, non consuma crediti)."""
    voce = next((v for v in await eleven_voci_italiane() if v["id"] == voce_id), None)
    indirizzo = voce["anteprima"] if voce else ""
    if not indirizzo.startswith(("https://storage.googleapis.com/", "https://api.elevenlabs.io/")):
        return None
    percorso = CARTELLA_AUDIO / f"anteprima_{''.join(ch for ch in voce_id if ch.isalnum())[:24]}.mp3"
    if percorso.exists() and percorso.stat().st_size > 1000:
        return percorso
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=False) as c:
            r = await c.get(indirizzo)
        if r.status_code != 200 or len(r.content) > 3_000_000:
            return None
        percorso.write_bytes(r.content)
        return percorso
    except Exception as e:  # noqa: BLE001
        log.info("Anteprima della voce non scaricata: %s", type(e).__name__)
        return None


async def eleven_aggiungi_italiana(voce_id: str = "", nome: str = "") -> tuple[bool, str]:
    """Aggiunge all'account dell'utente una voce italiana della libreria e la usa. Senza `voce_id`: quella col nome
    detto, se no la prima adatta. (Solo quando lo chiede l'utente: occupa uno dei suoi posti voce.)"""
    voci = await eleven_voci_italiane()
    if not voci:
        return False, ("Non riesco a leggere le voci italiane di ElevenLabs (niente internet, o la chiave non ha il "
                       "permesso «Voices»).")
    scelta = next((v for v in voci if v["id"] == voce_id), None) if voce_id else None
    if not scelta and nome:
        import difflib

        nomi = [v["nome"].lower() for v in voci]
        simile = difflib.get_close_matches(nome.lower().strip(), nomi, n=1, cutoff=0.6)
        scelta = voci[nomi.index(simile[0])] if simile else None
        if not scelta:
            return False, f"Non trovo la voce italiana «{nome}». Ci sono: {', '.join(v['nome'] for v in voci[:8])}."
    scelta = scelta or voci[0]
    # già nell'account (aggiunta prima): si usa e basta
    gia = next((v for v in await eleven_voci(forza=True) if v["id"] == scelta["id"]), None)
    if not gia:
        try:
            async with httpx.AsyncClient(timeout=15) as c:
                r = await c.post(f"{ELEVEN_URL}/v1/voices/add/{scelta['proprietario']}/{scelta['id']}",
                                 headers=_intestazioni(), json={"new_name": f"{scelta['nome']} - Morgana"})
        except Exception as e:  # noqa: BLE001
            return False, f"ElevenLabs non risponde ({type(e).__name__}): riprova tra poco."
        if r.status_code != 200:
            motivo = _motivo_errore(r.status_code, r.text[:400])
            corpo = r.text[:400].lower()
            if "voice_limit" in corpo or ("limit" in corpo and "voice" in corpo):
                return False, ("Sul tuo account ElevenLabs i posti per le voci sono pieni: togline una dal sito di "
                               "ElevenLabs (My Voices) e riprova.")
            if motivo == "missing_permissions":
                return False, ("La chiave di ElevenLabs non ha il permesso di aggiungere voci («Voices: Write»): "
                               "accendilo nella pagina delle chiavi di ElevenLabs, oppure aggiungi la voce "
                               f"«{scelta['nome']}» dal sito (Voice Library) e poi sceglila qui.")
            log.info("Voce italiana non aggiunta: %s", motivo)
            return False, f"ElevenLabs non ha aggiunto la voce ({motivo})."
        ident = str(r.json().get("voice_id") or scelta["id"])
        await eleven_voci(forza=True)
        _libreria_cache["ts"] = 0.0
    else:
        ident = gia["id"]
    imposta_voce_eleven(ident, scelta["nome"])
    accendi_eleven(True)
    log.info("Voce italiana ElevenLabs scelta: %s", scelta["nome"])
    return True, scelta["nome"]


async def eleven_scegli_voce() -> str:
    """L'id della voce da usare: quella scelta, altrimenti la migliore dell'account (ricordata)."""
    scelta_fatta = eleven_voce()
    note = _eleven_cache["voci"]
    # una voce scelta prima che restassero solo le femminili (o tolta dall'account) si rifà; quella in impostazioni.txt resta
    if scelta_fatta and (not note or any(v["id"] == scelta_fatta for v in note)
                         or scelta_fatta == config.env("ELEVENLABS_VOCE")):
        return scelta_fatta
    memoria.imposta("eleven_voce", "")
    voci = await eleven_voci()
    if not voci:
        return ELEVEN_VOCE_RISERVA
    migliore = max(voci, key=_punteggio_voce)
    imposta_voce_eleven(migliore["id"], migliore["nome"])
    log.info("Voce ElevenLabs scelta da sola: %s", migliore["nome"])
    return migliore["id"]


def _prefisso_eleven(voce_id: str) -> str:
    """Inizio del nome dei file pronti di una voce ElevenLabs («e_» + i primi caratteri del suo id)."""
    return f"e_{''.join(c for c in voce_id if c.isalnum())[:8]}_"


def imposta_voce_eleven(ident: str, nome: str = ""):
    memoria.imposta("eleven_voce", ident)
    memoria.imposta("eleven_voce_nome", nome)


def _corpo_eleven(testo: str, lingua: str, modello: str | None = None) -> dict:
    modello = modello or eleven_modello()
    corpo = {"text": testo, "model_id": modello}
    # Flash e Turbo 2.5 e i modelli v4 accettano la lingua imposta; con v3 la riconosce da sola dal testo
    if lingua and ("v2_5" in modello or modello.startswith("eleven_v4")):
        corpo["language_code"] = lingua
    try:
        velocita = float(config.env("ELEVENLABS_VELOCITA") or memoria.leggi("eleven_velocita", "") or 1.0)
    except ValueError:
        velocita = 1.0
    if abs(velocita - 1.0) > 0.01:  # senza, valgono le impostazioni della voce salvate su ElevenLabs
        corpo["voice_settings"] = {"speed": max(0.7, min(1.2, velocita))}
    # una voce inglese che legge l'italiano (Flash, Turbo, Multilingual v2): con la stabilità bassa ogni tanto le torna
    # l'accento d'origine. I modelli v3 e v4 hanno valori di stabilità loro: lì non si tocca
    if lingua == "it" and "_v2" in modello and eleven_voce_italiana() is not True:  # anche se non si sa ancora
        try:
            stabilita = float(config.env("ELEVENLABS_STABILITA") or ELEVEN_STABILITA_STRANIERA)
        except ValueError:
            stabilita = ELEVEN_STABILITA_STRANIERA
        corpo["voice_settings"] = {**corpo.get("voice_settings", {}), "stability": max(0.0, min(1.0, stabilita)),
                                   "similarity_boost": 0.75}
    return corpo


ELEVEN_STABILITA_STRANIERA = 0.7  # voci non italiane: più stabili, così l'accento d'origine non scappa a metà frase


def _metti_in_pausa(motivo: str):
    """ElevenLabs non va: per quanto tempo non riprovarci (le risposte intanto partono subito con la voce di riserva)."""
    adesso = time.time()
    if motivo in ("quota_exceeded", "payment_required"):
        conto = _eleven_cache["conto"]
        rinnovo = conto["rinnovo"] if conto and conto["rinnovo"] > adesso else 0
        fino = rinnovo or adesso + 6 * 3600
    elif motivo in ("invalid_api_key", "missing_permissions"):
        fino = adesso + 7 * 86400  # finché non cambia la chiave (eleven_attiva se ne accorge)
    elif motivo == "detected_unusual_activity":
        fino = adesso + 6 * 3600
    elif motivo == "voice_not_found":
        imposta_voce_eleven("", "")  # la voce non c'è più: alla prossima frase se ne sceglie un'altra
        fino = adesso
    else:  # internet, servizio occupato: un minuto
        fino = adesso + 60
    _eleven_pausa.update(fino=fino, motivo=motivo, chiave=_impronta_chiave(eleven_chiave()))
    if motivo in ("quota_exceeded", "payment_required"):
        memoria.imposta("eleven_pausa", json.dumps(_eleven_pausa))
    if fino - adesso > 300:
        # una pausa lunga: la voce del PC si prepara adesso, così le prossime risposte non aspettano
        _, nome = scelta()
        try:
            asyncio.get_running_loop().run_in_executor(None, avvia_voce_pc, nome if nome in voci_locali()
                                                       else config.VOCE_LOCALE)
        except RuntimeError:
            pass


def _frase_riserva(motivo: str) -> str:
    quando = ""
    conto = _eleven_cache["conto"]
    if motivo == "quota_exceeded" and conto and conto["rinnovo"] > time.time():
        from datetime import datetime

        quando = f" (tornano il {datetime.fromtimestamp(conto['rinnovo']):%d/%m})"
    return {
        "quota_exceeded": f"Ho finito i crediti di ElevenLabs di questo mese{quando}: intanto parlo con la mia voce di "
                          "prima.",
        "payment_required": "ElevenLabs chiede un pagamento per continuare: intanto parlo con la mia voce di prima.",
        "invalid_api_key": "La chiave di ElevenLabs non funziona (sbagliata o cancellata): parlo con la mia voce di "
                           "prima. Rimettila dalla schermata delle chiavi.",
        "missing_permissions": "La chiave di ElevenLabs non ha il permesso «Text to Speech»: accendilo nella pagina "
                               "delle chiavi di ElevenLabs. Intanto parlo con la mia voce di prima.",
        "detected_unusual_activity": "ElevenLabs ha bloccato per qualche ora l'uso gratuito da questo PC (succede con "
                                     "VPN o più account): intanto parlo con la mia voce di prima.",
    }.get(motivo, "")


def _avvisa_riserva(motivo: str):
    """Una volta sola per motivo (i crediti finiti: una volta al mese, anche se nel frattempo si riavvia): l'utente sa perché la voce è
    cambiata."""
    frase = _frase_riserva(motivo)
    if not frase or not avviso_voce:
        return
    try:
        detto = json.loads(memoria.leggi("eleven_avvisato", "") or "{}")
    except ValueError:
        detto = {}
    if detto.get("motivo") == motivo and time.time() < float(detto.get("fino") or 0):
        return
    memoria.imposta("eleven_avvisato", json.dumps({"motivo": motivo, "fino": max(_eleven_pausa["fino"], time.time() + 86400)}))
    try:
        avviso_voce(frase)
    except Exception:  # noqa: BLE001
        log.exception("Avviso della voce non mandato")


async def _eleven_grezzo(testo: str, lingua: str = "it", voce_id: str | None = None, modello: str | None = None):
    """Il suono di ElevenLabs (PCM 16 bit, 24 kHz) mentre viene generato. Solleva ElevenErrore se non parte.
    `voce_id`: una voce da provare; senza, quella scelta. `modello`: senza, quello scelto (di solito Flash)."""
    testo = come_si_pronuncia(testo, lingua)
    rimasti = eleven_crediti_rimasti()
    if rimasti is not None and rimasti < _costo(testo, modello):
        raise ElevenErrore("quota_exceeded", "crediti rimasti non bastano per questa frase")
    voce_id = voce_id or await eleven_scegli_voce()
    async with httpx.AsyncClient(timeout=httpx.Timeout(30, connect=4)) as c:
        async with c.stream("POST", f"{ELEVEN_URL}/v1/text-to-speech/{voce_id}/stream",
                            params={"output_format": "pcm_24000"}, headers=_intestazioni(),
                            json=_corpo_eleven(testo, lingua, modello)) as r:
            if r.status_code != 200:
                corpo = (await r.aread())[:600].decode("utf-8", "replace")
                raise ElevenErrore(_motivo_errore(r.status_code, corpo), f"HTTP {r.status_code}")
            conto = _eleven_cache["conto"]
            if conto:
                conto["usati"] += int(_costo(testo, modello))  # così si sa quanto resta senza richiederlo ogni volta
            avanzo = b""
            async for pezzo in r.aiter_bytes():
                pezzo = avanzo + pezzo
                pari = len(pezzo) - len(pezzo) % 2  # campioni da 2 byte: mai mezzo campione
                pezzo, avanzo = pezzo[:pari], pezzo[pari:]
                if pezzo:
                    yield pezzo


def _registra_errore(e: Exception) -> str:
    motivo = e.motivo if isinstance(e, ElevenErrore) else ("timeout" if isinstance(e, asyncio.TimeoutError)
                                                            else type(e).__name__)
    dettaglio = f" ({e.dettaglio})" if isinstance(e, ElevenErrore) and e.dettaglio else ""
    log.warning("Voce ElevenLabs non disponibile: %s%s: parlo con la voce di riserva", motivo, dettaglio)
    _metti_in_pausa(motivo)
    _avvisa_riserva(motivo)
    return motivo


async def _pcm_eleven(testo: str, nome_voce: str, lingua: str = "it"):
    """La risposta in diretta con ElevenLabs; se non parte entro pochi secondi, con la voce di prima.
    La lettura da ElevenLabs sta tutta in un compito suo (come per la voce del PC): qui si aspetta solo la coda."""
    fissa = lingua == "it" and await asyncio.to_thread(frasi_pronte.solo_fisse, testo)  # un annuncio della partita: si paga una volta sola
    firma, tenuto = f"eleven|{eleven_voce()}|{eleven_modello()}", []
    pronta = await asyncio.to_thread(frasi_pronte.cerca, testo, firma) if fissa else None
    if pronta:
        for i in range(0, len(pronta), 16384):
            yield pronta[i:i + 16384]
        return
    coda: asyncio.Queue = asyncio.Queue()

    async def leggi():
        try:
            async for pezzo in _eleven_grezzo(testo, lingua):
                await coda.put(pezzo)
            await coda.put(None)
        except Exception as e:  # noqa: BLE001
            await coda.put(e)

    lettore = asyncio.create_task(leggi())
    try:
        try:
            pezzo = await asyncio.wait_for(coda.get(), ELEVEN_PRIMA_VOCE)
        except asyncio.TimeoutError as e:
            pezzo = e
        if pezzo is None or isinstance(pezzo, BaseException):
            if pezzo is None:
                log.warning("Voce ElevenLabs: nessun suono per «%s»: parlo con la voce di riserva", testo[:40])
            else:
                _registra_errore(pezzo)
            lettore.cancel()
            async for parte in _pcm_morgana(testo, nome_voce, motore_pc(nome_voce) or "qwen", lingua):
                yield parte
            return
        while pezzo is not None:
            if fissa:
                tenuto.append(pezzo)
            yield pezzo
            try:
                pezzo = await asyncio.wait_for(coda.get(), ELEVEN_SILENZIO)
            except asyncio.TimeoutError:
                log.warning("Voce ElevenLabs bloccata a metà frase (%.0f secondi senza suono)", ELEVEN_SILENZIO)
                return
            if isinstance(pezzo, BaseException):
                log.warning("Voce ElevenLabs interrotta a metà frase: %s", type(pezzo).__name__)
                return
        if tenuto:
            await asyncio.to_thread(frasi_pronte.tieni, testo, firma, b"".join(tenuto))
    finally:
        lettore.cancel()


# I modelli di ElevenLabs che capiscono i segni del tono ([sarcastic], [laughs], [sings]…): il Turbo è veloce come
# Flash; v3 è il più espressivo (anche per cantare) ma ci mette un po' di più. Uno che non va (non incluso nel piano,
# nome cambiato) si lascia stare per un giorno: intanto la frase la dice Flash, senza tono.
ELEVEN_ESPRESSIVI = ("eleven_v4_turbo", "eleven_v3")
ELEVEN_CANTO = ("eleven_v3", "eleven_v4", "eleven_v4_turbo")
# errori del conto o della chiave: valgono per tutti i modelli, ci pensa la strada normale (pausa e avviso)
_ERRORI_DEL_CONTO = {"quota_exceeded", "invalid_api_key", "detected_unusual_activity", "payment_required",
                     "voice_not_found", "too_many_concurrent_requests", "system_busy"}
_espressivo_no: dict[str, float] = {}


def _modelli_espressivi(canta: bool) -> list[str]:
    scelto = eleven_modello()
    ordine = ([scelto] if scelto in ELEVEN_CANTO else []) + list(ELEVEN_CANTO if canta else ELEVEN_ESPRESSIVI)
    adesso = time.time()
    return [m for i, m in enumerate(ordine) if m not in ordine[:i] and _espressivo_no.get(m, 0) < adesso]


async def _pcm_eleven_toni(parti: list[tuple[str, str]], nome_voce: str, lingua: str = "it"):
    """Una risposta con dei toni, in diretta con ElevenLabs: un modello espressivo con i segni inglesi; se nessuno
    parte, la stessa voce con Flash (senza tono), e se neanche quella la voce di prima: mai muta."""
    testo_segni = toni.per_eleven(parti)
    semplice = " ".join(p for _, p in parti)
    for modello in _modelli_espressivi(any(t == "canta" for t, _ in parti)):
        coda: asyncio.Queue = asyncio.Queue()

        async def leggi(m=modello):
            try:
                async for pezzo in _eleven_grezzo(testo_segni, lingua, modello=m):
                    await coda.put(pezzo)
                await coda.put(None)
            except Exception as e:  # noqa: BLE001
                await coda.put(e)

        lettore = asyncio.create_task(leggi())
        try:
            try:
                pezzo = await asyncio.wait_for(coda.get(), ELEVEN_PRIMA_VOCE)
            except asyncio.TimeoutError as e:
                pezzo = e
            if isinstance(pezzo, ElevenErrore) and pezzo.motivo in _ERRORI_DEL_CONTO:
                break
            if pezzo is None or isinstance(pezzo, BaseException):
                lento = isinstance(pezzo, asyncio.TimeoutError)
                _espressivo_no[modello] = time.time() + (600 if lento or pezzo is None else 86400)
                motivo = "troppo lento" if lento else "nessun suono" if pezzo is None else (
                    pezzo.motivo if isinstance(pezzo, ElevenErrore) else type(pezzo).__name__)
                log.info("Voce ElevenLabs con tono: %s non disponibile (%s), provo il prossimo", modello, motivo)
                continue
            log.info("Voce ElevenLabs con tono (%s): %s", modello, ", ".join(sorted({t for t, _ in parti if t})))
            while pezzo is not None:
                yield pezzo
                try:
                    pezzo = await asyncio.wait_for(coda.get(), ELEVEN_SILENZIO)
                except asyncio.TimeoutError:
                    log.warning("Voce ElevenLabs bloccata a metà frase (%.0f secondi senza suono)", ELEVEN_SILENZIO)
                    return
                if isinstance(pezzo, BaseException):
                    log.warning("Voce ElevenLabs interrotta a metà frase: %s", type(pezzo).__name__)
                    return
            return
        finally:
            lettore.cancel()
    async for parte in _pcm_eleven(semplice, nome_voce, lingua):
        yield parte


async def _eleven_wav(testo: str, lingua: str = "it", voce_id: str | None = None) -> Path | None:
    """Una frase intera con ElevenLabs, in un file WAV (per le frasi brevi da tenere pronte). None se non riesce."""
    dati = bytearray()
    flusso = _eleven_grezzo(testo, lingua, voce_id)
    try:
        async def tutto():
            async for pezzo in flusso:
                dati.extend(pezzo)
        await asyncio.wait_for(tutto(), 30)
    except Exception as e:  # noqa: BLE001
        _registra_errore(e)
        return None
    finally:
        await flusso.aclose()
    if not dati:
        return None
    destinazione = CARTELLA_AUDIO / f"e_{uuid.uuid4().hex[:10]}.wav"
    with wave.open(str(destinazione), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(bytes(dati))
    return destinazione


_eleven_preparata = 0.0


async def prepara_eleven():
    """All'accensione (e quando arriva la chiave): legge crediti e voci, così la prima frase non aspetta."""
    global _eleven_preparata
    if not eleven_accesa() or time.time() - _eleven_preparata < 30:  # (all'avvio la chiedono in due)
        return
    _eleven_preparata = time.time()
    await eleven_conto(forza=True)
    await eleven_voci(forza=True)
    await eleven_scegli_voce()
    rimasti = eleven_crediti_rimasti()
    if rimasti is not None:
        log.info("ElevenLabs pronta: voce %s, %d crediti rimasti questo mese", eleven_voce_nome() or eleven_voce(),
                 rimasti)
        if rimasti < 50:
            _metti_in_pausa("quota_exceeded")
        elif rimasti >= 500 and _eleven_pausa["motivo"] in ("quota_exceeded", "payment_required"):
            _togli_pausa()  # i crediti sono tornati (mese nuovo, o piano cambiato)


def firma_voce() -> tuple:
    """Cosa identifica la voce che si sente adesso (se cambia, le frasi pronte vanno rifatte)."""
    return scelta() + ((eleven_voce(), eleven_modello()) if eleven_attiva() else ())


async def sintetizza(testo: str, motore: str | None = None, voce: str | None = None, lingua: str = "it") -> Path | None:
    """Crea l'audio con la voce di Morgana. None se la sua voce non risponde: niente voci di riserva diverse.
    `lingua`: per l'interprete (stessa voce, un'altra lingua); senza, italiano."""
    global ultimo_motore
    testo = pulisci_per_voce(testo, lingua)
    if not testo:
        return None
    ricorda_detto(testo)
    if motore is None and eleven_attiva():
        motore, voce = "eleven", await eleven_scegli_voce()
    if motore == "eleven":
        voce = voce or await eleven_scegli_voce()
        breve = len(testo) <= 120
        # con il prefisso della voce: le frasi pronte di ogni voce ElevenLabs si riconoscono (anche per l'impronta)
        chiave = _prefisso_eleven(voce) + hashlib.sha1(
            f"{VERSIONE_VOCE}|eleven|{voce}|{eleven_modello()}|{come_si_pronuncia(testo, lingua)}|{lingua}".encode()).hexdigest()[:12]
        pronta = next(CARTELLA_FRASI.glob(chiave + ".*"), None) if breve else None
        if pronta:
            ultimo_motore = "eleven"
            return pronta
        percorso = await _eleven_wav(testo, lingua, voce)  # proprio questa voce (anche quando si prova con ▶)
        if percorso:
            ultimo_motore = "eleven"
            if breve:
                definitivo = CARTELLA_FRASI / f"{chiave}{percorso.suffix}"
                percorso.replace(definitivo)
                percorso = definitivo
                _impronta_nuova_voce()
            return percorso
        motore, voce = scelta()  # ElevenLabs non risponde: la voce di prima (l'utente lo sa: _avvisa_riserva)
    elif motore is None:
        motore, voce = scelta()
    breve = len(testo) <= 120
    variante = (config.VOCE_STILE if motore == "gemini"
                else f"{motore_pc(voce)}|{config.VOCE_CALDA}" if motore == "locale" else "")
    straniera = f"|{lingua}" if lingua and lingua != "it" else ""  # le frasi italiane già pronte restano valide
    chiave = hashlib.sha1(f"{VERSIONE_VOCE}|{motore}|{voce}|{variante}|{come_si_pronuncia(testo, lingua)}{straniera}".encode()).hexdigest()[:16]
    if breve:
        pronta = next(CARTELLA_FRASI.glob(chiave + ".*"), None)
        if pronta:
            ultimo_motore = motore
            return pronta
    percorso = None
    if motore == "gemini":
        percorso = await _gemini(testo, voce, lingua)
        if percorso is None and voce in voci_locali():
            percorso = await _locale(testo, voce, lingua)  # Google finito per oggi: la stessa voce, copiata sul PC
    elif motore == "locale":
        percorso = await _locale(testo, voce, lingua)
    else:  # Microsoft: le voci «Multilingual» capiscono da sole la lingua del testo
        percorso = await _edge(testo, voce)
    ultimo_motore = {"g": "gemini", "l": "locale", "m": "edge"}.get(percorso.name[0], "") if percorso else ""
    # le frasi brevi si conservano (ma non quelle uscite con una voce di riserva al posto di quella scelta)
    if percorso and breve and ultimo_motore == motore:
        definitivo = CARTELLA_FRASI / f"{chiave}{percorso.suffix}"
        percorso.replace(definitivo)
        percorso = definitivo
    return percorso


def _parti_con_toni(testo: str, lingua: str = "it") -> list[tuple[str, str]] | None:
    """[(tono, frase già pulita per la voce)] se la risposta ha dei toni; None se è tutta nella voce di sempre."""
    if (lingua and lingua != "it") or not toni.ha_toni(testo):
        return None
    parti = [(t, pulisci_per_voce(p, lingua)) for t, p in toni.segmenti(testo)]
    parti = [(t, p) for t, p in parti if p]
    return parti if any(t for t, _ in parti) else None


def _dividi(testo: str) -> list[str]:
    """Prima frase da sola (così Morgana inizia presto a parlare), il resto a blocchi."""
    frasi = [f for f in re.split(r"(?<=[.!?…])\s+", testo) if f.strip()]
    if not frasi:
        return []
    primo = frasi.pop(0)
    while frasi and len(primo) < 12:  # "Ok!", "Certo!": meglio unirle alla frase dopo
        primo += " " + frasi.pop(0)
    if len(primo) > 90:  # frase lunga: la prima parte si ferma alla prima virgola, così si sente subito
        virgola = primo.find(", ", 25, 90)
        if virgola > 0:
            frasi.insert(0, primo[virgola + 2:])
            primo = primo[:virgola + 1]
    # blocchi corti (circa una frase): mentre Morgana ne dice uno, il successivo è già pronto
    parti, corrente = [primo], ""
    for f in frasi:
        if corrente and len(corrente) + len(f) > 100:
            parti.append(corrente)
            corrente = f
        else:
            corrente = f"{corrente} {f}".strip()
    if corrente:
        parti.append(corrente)
    return parti


async def sintetizza_parti(testo: str, lingua: str = "it") -> list[dict]:
    """La prima parte subito; le altre si preparano mentre Morgana parla (indirizzo /api/audio/<id>).
    `lingua`: per l'interprete (stessa voce, un'altra lingua); senza, italiano.
    Con i segni del tono ([ironica], [canta]…, vedi toni.py) le frasi si dicono in quel modo."""
    parti = _parti_con_toni(testo, lingua)
    pulito = " ".join(p for _, p in parti) if parti else pulisci_per_voce(testo, lingua)
    motore, nome_voce = scelta()
    if pulito and eleven_attiva():
        # ElevenLabs in diretta: comincia a parlare mentre la genera (se non parte, la voce di prima: _pcm_eleven)
        ricorda_detto(pulito)
        url = prepara_diretta(pulito, nome_voce, pc="eleven", lingua=lingua, parti=parti)
        return [{"url": url, "pcm": url + "?pcm=1", "testo": pulito}]
    pc_toni = motore_pc(nome_voce) if motore == "locale" else "gemini" if motore == "gemini" else ""
    if parti and pc_toni and nome_voce in VOCI_GEMINI:
        # i toni li sa fare la voce originale di Google: tutta la risposta in un solo suono (vedi _pcm_con_toni)
        ricorda_detto(pulito)
        url = prepara_diretta(pulito, nome_voce, pc=pc_toni, lingua=lingua, parti=parti)
        return [{"url": url, "pcm": url + "?pcm=1", "testo": pulito}]
    pc = motore_pc(nome_voce) if motore == "locale" and pulito else ""
    if pc:
        # voce del PC "in diretta": inizia a parlare mentre la genera (se si sta ancora preparando, la diretta
        # la aspetta). "pcm": il suono grezzo, che la finestra dell'app suona appena arriva; "url" (MP3) per gli altri
        ricorda_detto(pulito)
        url = prepara_diretta(pulito, nome_voce, pc=pc, lingua=lingua)
        return [{"url": url, "pcm": url + "?pcm=1", "testo": pulito}]
    if motore == "edge" and pulito:
        # voce Microsoft "in diretta": l'audio inizia a suonare mentre arriva (meno di un secondo), tutto in un pezzo
        ricorda_detto(pulito)
        return [{"url": prepara_diretta(pulito, nome_voce), "testo": pulito}]
    parti = _dividi(pulito)
    if not parti:
        return []
    adesso = time.time()
    for k, (_, quando) in list(_in_preparazione.items()):
        if adesso - quando > 600:
            _in_preparazione.pop(k, None)
    # tutte le parti si preparano insieme; si aspetta solo la prima
    lavori = [asyncio.create_task(sintetizza(parte, lingua=lingua)) for parte in parti]
    primo = await lavori[0]
    if not primo:
        for lavoro in lavori[1:]:
            lavoro.cancel()
        return []
    risultato = [{"url": url_audio(primo), "testo": parti[0]}]
    for parte, lavoro in zip(parti[1:], lavori[1:]):
        ident = uuid.uuid4().hex[:12]
        _in_preparazione[ident] = (lavoro, adesso)
        risultato.append({"url": f"/api/audio/{ident}", "testo": parte})
    return risultato


# testo, voce, scadenza, motore del PC, lingua, pezzi con il loro tono (None se è tutto nella voce di sempre)
_dirette: dict[str, tuple[str, str, float, str, str, tuple | None]] = {}
ultima_detta = 0.0  # quando ha parlato l'ultima volta (i lavori con calma sulla voce aspettano che stia zitta)
diretta_iniziata = None  # la imposta main: chi vuole sapere quando la finestra comincia a dire una parte (la lettura)


def prepara_diretta(testo: str, nome_voce: str, pc: str = "", durata: float = 600, lingua: str = "it",
                    parti: list[tuple[str, str]] | None = None) -> str:
    """pc: "qwen" per la voce della scheda video, "eleven", "gemini" (solo con i toni), "" per la voce online.
    `durata`: per quanti secondi l'indirizzo resta valido (una lettura lunga ne ha bisogno di più). `lingua`: per
    l'interprete. `parti`: [(tono, frase)] se la risposta ha dei toni (toni.py)."""
    adesso = time.time()
    for k, valore in list(_dirette.items()):
        if valore[2] < adesso:
            _dirette.pop(k, None)
    ident = uuid.uuid4().hex[:12]
    _dirette[ident] = (testo, nome_voce, adesso + durata, pc, lingua, tuple(parti) if parti else None)
    return f"/api/voce_diretta/{ident}"


def esiste_diretta(ident: str) -> bool:
    return ident in _dirette


def formato_diretta(ident: str, pcm: bool = False) -> str:
    if pcm and _dirette[ident][3]:
        return "audio/L16;rate=24000;channels=1"
    return "audio/mpeg"  # l'MP3 lo suonano tutti i browser, anche quelli dei telefoni


# Entro quanti secondi la voce del PC deve cominciare a parlare (di solito meno di uno). Durante una partita la scheda
# video è del gioco: la voce è arrivata a metterci minuti per la prima parola, intanto Morgana restava muta.
PRIMA_VOCE, PRIMA_VOCE_GIOCO = 6.0, 3.0
ATTESA_MASSIMA = 50.0  # poi la finestra lascia perdere (LIMITE_PRIMA_VOCE in app.js: 55 secondi)
SILENZIO_MASSIMO = 20.0  # a metà risposta: più di così senza suono, la voce del PC si è bloccata
_pc_lenta_fino = 0.0  # la voce del PC poco fa non ha risposto in tempo: fino ad allora parla subito l'originale
_compiti_voce: set = set()


async def _pc_grezzo(testo: str, nome_voce: str, motore: str, lingua: str = "it", richiesta: str = ""):
    """Il suono così come esce dalla scheda video (PCM 16 bit, 24 kHz), senza l'intestazione WAV.
    `richiesta`: il suo nome, per poterla annullare (_ferma_pc) se non serve più."""
    corpo = {**_richiesta_pc(testo, nome_voce, lingua), **({"id": richiesta} if richiesta else {})}
    async with httpx.AsyncClient(timeout=httpx.Timeout(ATTESA_MASSIMA + 10, connect=3)) as c:
        async with c.stream("POST", _url_pc(motore, "/parla-diretta"), json=corpo) as r:
            if r.status_code != 200:
                raise RuntimeError(f"{motore}: {r.status_code} {(await r.aread())[:200]!r}")
            da_saltare = 44
            async for pezzo in r.aiter_raw():
                if da_saltare:
                    tolti = min(da_saltare, len(pezzo))
                    pezzo, da_saltare = pezzo[tolti:], da_saltare - tolti
                if pezzo:
                    yield pezzo


SCORTA_MP3 = 6000  # mezzo secondo di MP3 a 96 kbit/s


async def _ferma_pc(motore: str, richiesta: str):
    """Il programma della voce lascia perdere una frase che nessuno aspetta più: se aspettava il suo turno non comincia
    nemmeno, se è a metà si ferma al pezzo dopo (e la scheda video si libera per la risposta successiva)."""
    try:
        async with httpx.AsyncClient(timeout=2) as c:
            await c.post(_url_pc(motore, "/ferma"), json={"id": richiesta})
    except Exception:
        pass


async def _pezzi_wav(wav: Path):
    dati = wav.read_bytes()[44:]
    for i in range(0, len(dati), 16384):
        yield dati[i:i + 16384]


async def _pcm_morgana(testo: str, nome_voce: str, motore: str, lingua: str = "it"):
    """Il suono della risposta (PCM 16 bit, 24 kHz) con la voce del PC, mentre viene generato.

    Qwen imita una voce di Google Gemini («Achernar»): se la voce del PC non è pronta (all'accensione ci mette quasi
    un minuto) o non comincia a parlare in pochi secondi (scheda video occupata da una partita), parla quella
    originale, cioè la STESSA voce, invece di restare muta. Se anche Google non risponde (quota finita, niente
    internet), si aspetta la voce del PC: meglio tardi che muta."""
    global _pc_lenta_fino
    from . import giochi_attivi

    firma = firma_pronte(nome_voce)
    pronta = await asyncio.to_thread(frasi_pronte.cerca, testo, firma) if lingua == "it" else None
    if pronta:  # «Drago tra un minuto.»: è già sul disco, con questa stessa voce
        for i in range(0, len(pronta), 16384):
            yield pronta[i:i + 16384]
        return
    in_gioco = bool(giochi_attivi.stato.get("pausa"))
    google_provata = False
    if _al_gioco:
        google_provata = True  # spenta per la partita: niente attesa, parla subito l'originale
    elif not await voce_pc_pronta(nome_voce, 3 if in_gioco else 4):
        log.info("Voce del PC non pronta: parlo con la sua voce originale di Google (%s)", nome_voce)
        google_provata = True
    elif time.time() < _pc_lenta_fino:
        log.info("La voce del PC poco fa era bloccata: parlo con la sua voce originale di Google (%s)", nome_voce)
        google_provata = True
    if google_provata:
        wav = await _gemini(testo, nome_voce, lingua)
        if wav:
            if lingua == "it":  # un annuncio che si ripete: la prossima volta non costa niente
                await asyncio.to_thread(frasi_pronte.tieni, testo, firma, wav.read_bytes()[44:])
            async for pezzo in _pezzi_wav(wav):
                yield pezzo
            return
        if not await _senza_google_in_partita():
            log.info("In partita e senza voce: la risposta resta scritta")
            return
        log.info("Anche la voce di Google non risponde: aspetto la voce del PC (meglio tardi che muta)")
        if not await voce_pc_pronta(nome_voce, 40):
            log.warning("Nessuna voce disponibile: la risposta resta scritta")
            if _voluta_fino and time.time() - _voluta_dal > 100:  # con il gioco aperto non ce la fa neanche con calma
                _rinuncia("la voce del PC non si accende")
            return

    richiesta = uuid.uuid4().hex[:12]
    coda: asyncio.Queue = asyncio.Queue()

    async def leggi():
        try:
            async for pezzo in _pc_grezzo(testo, nome_voce, motore, lingua, richiesta):
                await coda.put(pezzo)
            await coda.put(None)
        except Exception as e:  # noqa: BLE001
            await coda.put(e)

    lettore = asyncio.create_task(leggi())
    lasciata = False

    def lascia_la_scheda():
        """Non si aspetta più la voce del PC: si smette di ascoltarla e le si dice di fermarsi."""
        nonlocal lasciata
        if lasciata or lettore.done():
            return
        lasciata = True
        lettore.cancel()
        compito = asyncio.get_running_loop().create_task(_ferma_pc(motore, richiesta))
        _compiti_voce.add(compito)
        compito.add_done_callback(_compiti_voce.discard)

    prossimo = asyncio.ensure_future(coda.get())
    google: asyncio.Future | None = None
    inizio = time.monotonic()
    limite = PRIMA_VOCE_GIOCO if in_gioco else PRIMA_VOCE
    try:
        while not prossimo.done():
            passati = time.monotonic() - inizio
            if google is None and not google_provata and passati >= limite:
                log.info("La voce del PC non comincia dopo %.0f secondi (scheda video occupata%s): parlo con la sua "
                         "voce originale di Google (%s)", limite, ", partita in corso" if in_gioco else "", nome_voce)
                google = asyncio.ensure_future(_gemini(testo, nome_voce, lingua))
            if passati >= ATTESA_MASSIMA:
                log.warning("Nessuna voce dopo %.0f secondi: la risposta resta scritta", ATTESA_MASSIMA)
                return
            attese = {prossimo} | ({google} if google is not None else set())
            fino = ATTESA_MASSIMA if google is not None or google_provata else limite
            await asyncio.wait(attese, timeout=max(0.05, fino - passati), return_when=asyncio.FIRST_COMPLETED)
            if google is not None and google.done() and not prossimo.done():
                wav = google.result() if not google.cancelled() and not google.exception() else None
                if wav:
                    # per un po' le risposte partono subito con la voce originale, senza aspettare di nuovo
                    _pc_lenta_fino = time.time() + (180 if in_gioco else 60)
                    lascia_la_scheda()
                    async for pezzo in _pezzi_wav(wav):
                        yield pezzo
                    return
                log.info("Anche la voce di Google non risponde: aspetto la voce del PC (meglio tardi che muta)")
                google, google_provata = None, True
        pezzo = prossimo.result()
        if (pezzo is None or isinstance(pezzo, Exception)) and not google_provata:
            # la voce del PC non ha detto niente (errore del programma): la voce originale, se c'è
            log.info("La voce del PC non ha parlato (%s): parlo con la sua voce originale di Google",
                     pezzo or "nessun suono")
            wav = await (google if google is not None else _gemini(testo, nome_voce, lingua))
            if wav:
                async for parte in _pezzi_wav(wav):
                    yield parte
                return
        while pezzo is not None:
            if isinstance(pezzo, Exception):
                log.warning("Voce del PC in diretta interrotta: %s", pezzo)
                return
            yield pezzo
            try:
                pezzo = await asyncio.wait_for(coda.get(), SILENZIO_MASSIMO)
            except asyncio.TimeoutError:
                log.warning("La voce del PC si è bloccata a metà risposta (%.0f secondi senza suono)", SILENZIO_MASSIMO)
                return
    finally:
        prossimo.cancel()
        if google is not None:
            google.cancel()
        lascia_la_scheda()  # finita a metà (l'utente l'ha interrotta, o si è bloccata): la scheda video si libera


async def _pcm_con_toni(parti: list[tuple[str, str]], nome_voce: str, pc: str, lingua: str = "it"):
    """Una risposta con dei toni, con la voce di prima. Le frasi con un tono le dice la voce originale di Google (la
    stessa che la voce del PC imita: lei copia il timbro, non il modo di dire), le altre come sempre; tutto in un
    solo suono. Le frasi con il tono si preparano subito, tutte insieme: quando tocca a loro sono già pronte.
    Se Google non risponde (quota finita, niente internet) la frase si dice lo stesso, senza tono.
    `pc`: il motore della voce del PC ("qwen"), oppure "gemini" se la voce scelta è quella di Google."""
    pronte = {i: asyncio.ensure_future(_gemini(p, nome_voce, lingua, tono=t)) for i, (t, p) in enumerate(parti) if t}
    try:
        for i, (t, p) in enumerate(parti):
            wav = None
            if t:
                try:
                    wav = await pronte[i]
                except Exception:  # noqa: BLE001
                    wav = None
                if wav:
                    log.info("Voce con tono «%s» (Google, %s)", t, nome_voce)
                else:
                    log.info("Voce con tono «%s» non disponibile adesso: la frase la dico con la voce di sempre", t)
            if not wav and pc == "gemini":
                wav = await _gemini(p, nome_voce, lingua)
            if wav:
                async for pezzo in _pezzi_wav(wav):
                    yield pezzo
                continue
            motore = pc if pc != "gemini" else motore_pc(nome_voce)
            if not motore:
                continue
            sorgente = _pcm_morgana(p, nome_voce, motore, lingua)
            try:
                async for pezzo in sorgente:
                    yield pezzo
            finally:
                await sorgente.aclose()
    finally:
        for lavoro in pronte.values():
            lavoro.cancel()


def _ffmpeg_mp3():
    import subprocess

    import imageio_ffmpeg

    return subprocess.Popen(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error",
         "-probesize", "32", "-analyzeduration", "0", "-fflags", "+nobuffer",  # niente secondi persi ad "analizzare"
         "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", "pipe:0", "-f", "mp3", "-b:a", "96k", "-write_xing", "0", "-flush_packets", "1", "pipe:1"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)


async def _in_mp3(sorgente):
    """Il suono (PCM a pezzetti) trasformato in MP3 mentre arriva: con un WAV "senza fine" il browser aspetterebbe un
    paio di secondi prima di iniziare, con l'MP3 parte subito."""
    ffmpeg = _ffmpeg_mp3()

    def scrivi(pezzo: bytes):
        ffmpeg.stdin.write(pezzo)
        ffmpeg.stdin.flush()

    async def alimenta():
        try:
            async for pezzo in sorgente:
                await asyncio.to_thread(scrivi, pezzo)
        except (OSError, ValueError):
            pass  # ffmpeg chiuso: il browser ha smesso di ascoltare
        except Exception as e:  # noqa: BLE001
            log.warning("Voce del PC in diretta interrotta: %s", e)
        finally:
            await sorgente.aclose()
            try:
                ffmpeg.stdin.close()
            except OSError:
                pass

    lavoro = asyncio.create_task(alimenta())
    try:
        # il primo mezzo secondo parte tutto insieme: il telefono comincia con un po' di scorta, e se un pezzo arriva
        # in ritardo (rete, scheda video occupata) la voce non si ferma a metà parola
        scorta, entro = b"", 0.0
        while pezzo := await asyncio.to_thread(ffmpeg.stdout.read1, 8192):
            if scorta is not None:
                entro = entro or time.monotonic() + 1.5
                scorta += pezzo
                if len(scorta) < SCORTA_MP3 and time.monotonic() < entro:
                    continue
                pezzo, scorta = scorta, None
            yield pezzo
        if scorta:
            yield scorta
    finally:
        lavoro.cancel()
        if ffmpeg.poll() is None:
            ffmpeg.kill()


async def diretta(ident: str, pcm: bool = False):
    """Produce l'audio a pezzetti mentre viene generato (Microsoft o scheda video): il browser lo suona da subito."""
    global ultima_detta
    ultima_detta = time.time()
    testo, nome_voce, _, pc, lingua, parti = _dirette[ident]
    if diretta_iniziata:
        diretta_iniziata(ident)
    if pc:
        # "pcm": il suono grezzo per la finestra dell'app; altrimenti MP3 (telefono, browser)
        if parti:
            sorgente = (_pcm_eleven_toni(list(parti), nome_voce, lingua) if pc == "eleven"
                        else _pcm_con_toni(list(parti), nome_voce, pc, lingua))
        else:
            sorgente = (_pcm_eleven(testo, nome_voce, lingua) if pc == "eleven"
                        else _pcm_morgana(testo, nome_voce, pc, lingua))
        if not pcm:
            sorgente = _in_mp3(sorgente)
        try:
            async for pezzo in sorgente:
                yield pezzo
        except Exception as e:
            log.warning("Voce del PC in diretta interrotta: %s", e)
        finally:
            await sorgente.aclose()  # chi ascoltava ha smesso: la scheda video smette di parlare
        return
    import edge_tts

    try:
        async for pezzo in edge_tts.Communicate(come_si_pronuncia(testo, lingua), nome_voce, rate=config.VOCE_VELOCITA,
                                                pitch=config.VOCE_TONO).stream():
            if pezzo["type"] == "audio":
                yield pezzo["data"]
    except Exception as e:
        log.warning("Voce in diretta interrotta: %s", e)


async def attendi_parte(ident: str) -> Path | None:
    lavoro = _in_preparazione.get(ident)
    if not lavoro:
        return None
    return await asyncio.wait_for(asyncio.shield(lavoro[0]), 90)


def pulisci_audio_vecchi():
    limite = time.time() - 86400
    for f in CARTELLA_AUDIO.glob("*.*"):
        try:
            if f.stat().st_mtime < limite:
                f.unlink()
        except OSError:
            pass


# --- Riconoscimento di chi parla -------------------------------------------------
_estrattore = None


def riconoscimento_disponibile() -> bool:
    try:
        import sherpa_onnx  # noqa: F401
        return True
    except Exception:
        return False


def _prepara():
    global _estrattore
    if _estrattore is not None:
        return _estrattore
    import httpx
    import sherpa_onnx

    if not MODELLO_VOCE.exists():
        log.info("Scarico il modello per riconoscere le voci...")
        temporaneo = MODELLO_VOCE.with_suffix(".parziale")
        with httpx.stream("GET", MODELLO_VOCE_URL, follow_redirects=True, timeout=120) as r:
            r.raise_for_status()
            with open(temporaneo, "wb") as f:
                for blocco in r.iter_bytes():
                    f.write(blocco)
        temporaneo.replace(MODELLO_VOCE)
    impostazioni = sherpa_onnx.SpeakerEmbeddingExtractorConfig(
        model=str(MODELLO_VOCE), num_threads=2, debug=False, provider="cpu")
    _estrattore = sherpa_onnx.SpeakerEmbeddingExtractor(impostazioni)
    return _estrattore


def leggi_wav(percorso: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(percorso), "rb") as w:
        frequenza = w.getframerate()
        canali = w.getnchannels()
        dati = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    if canali > 1:
        dati = dati.reshape(-1, canali).mean(axis=1)
    return dati, frequenza


def impronta(campioni: np.ndarray, frequenza: int) -> np.ndarray:
    estrattore = _prepara()
    flusso = estrattore.create_stream()
    flusso.accept_waveform(sample_rate=frequenza, waveform=campioni)
    flusso.input_finished()
    if not estrattore.is_ready(flusso):
        raise ValueError("audio troppo corto")
    vettore = np.array(estrattore.compute(flusso), dtype=np.float32)
    return vettore / (np.linalg.norm(vettore) or 1)


SCONOSCIUTA = "una persona che non conosco"
CAMPIONI_MAX = 12      # campioni tenuti per ogni persona: voce di tutti i giorni, da lontano, stanca...
STESSA_VOCE_NUOVA = 0.65  # somiglianza oltre la quale due frasi di una voce sconosciuta sono della stessa persona
# La voce «diversa dal solito» (raffreddore, naso chiuso, voce roca, stanchezza): campioni a parte (fonte «variante»),
# imparati SOLO da frasi confermate con il codice del PC o riconosciute dalla voce di pochi minuti prima. Non spostano
# mai il profilo di sempre e scadono da soli (un raffreddore passa). Contano solo se la frase somiglia molto ad almeno
# due di loro: la voce di un'altra persona resta lontana anche da questi.
VARIANTI_MAX = 10
VARIANTI_GIORNI = 30
VARIANTE_SIMILE = 0.70     # media delle 2 varianti più vicine, come minimo
SCARTO_LONTANO = 0.35      # un campione così lontano dal profilo non è la sua voce (rumore, musica, un'altra persona)
ECO_MORGANA = 0.50         # una frase che somiglia così alla voce di Morgana non si impara (è lei, dalle casse)


def _media_vicini(e: np.ndarray, campioni: list[dict], quanti: int) -> float:
    vicini = sorted((float(np.dot(e, np.frombuffer(c["impronta"], dtype=np.float32))) for c in campioni),
                    reverse=True)[:quanti]
    return sum(vicini) / len(vicini) if vicini else 0.0


def _varianti(nome: str) -> list[dict]:
    limite = time.time() - VARIANTI_GIORNI * 86400
    return [c for c in memoria.campioni_voce(nome, "variante") if (c.get("creato") or 0) >= limite]


def _da_varianti(e: np.ndarray, profilo: dict) -> float:
    """La somiglianza con la sua voce «diversa dal solito» (0 se non basta: servono almeno due varianti vicine)."""
    var = _varianti(profilo["nome"])
    if len(var) < 2:
        return 0.0
    s = _media_vicini(e, var, 2)
    return s if s >= VARIANTE_SIMILE else 0.0


def _somiglianza_base(e: np.ndarray, profilo: dict) -> float:
    """Il profilo di sempre: il meglio tra l'impronta media e i 3 campioni più vicini."""
    centro = float(np.dot(e, np.frombuffer(profilo["impronta"], dtype=np.float32)))
    campioni = memoria.campioni_voce(profilo["nome"])
    return max(centro, _media_vicini(e, campioni, 3)) if campioni else centro


VARIANTE_BASE_MINIMA = 0.16  # sotto la soglia di quanto può stare il profilo di sempre perché valgano le varianti


def _somiglianza(e: np.ndarray, profilo: dict) -> float:
    """Quanto la voce somiglia a quella persona: il profilo di sempre, o la sua voce «diversa dal solito» di questi
    giorni (così la riconosce anche raffreddata o con il naso chiuso). Le varianti valgono solo se la voce somiglia
    ancora un po' a quella di sempre: due condizioni insieme, che una voce estranea non ha."""
    base = _somiglianza_base(e, profilo)
    if base < config.SOGLIA_VOCE - VARIANTE_BASE_MINIMA:
        return base
    return max(base, _da_varianti(e, profilo))


# --- La voce di Morgana stessa (per non impararla come se fosse dell'utente) ---------------------------------------
_morgana: np.ndarray | None = None
_morgana_di = ""  # di quale voce è l'impronta ("" la voce di sempre, "eleven_…" quella di ElevenLabs)


def _quale_impronta() -> str:
    # «eleven2»: ogni voce dalle sue sole frasi (le impronte di prima mescolavano voci diverse)
    return f"eleven2_{eleven_voce()[:12]}" if eleven_attiva() else ""


def impronta_morgana() -> np.ndarray | None:
    """L'impronta della voce di Morgana, dalle sue frasi già dette (calcolata una volta e tenuta in memoria).
    Con ElevenLabs la voce è un'altra: ha la sua impronta, dalle sue frasi pronte (quelle che iniziano con «e_»)."""
    global _morgana, _morgana_di
    quale = _quale_impronta()
    if _morgana is not None and _morgana_di == quale:
        return _morgana
    import base64

    chiave = "impronta_morgana" + (f"_{quale}" if quale else "")
    salvata = memoria.leggi(chiave)
    if salvata:
        try:
            _morgana, _morgana_di = np.frombuffer(base64.b64decode(salvata), dtype=np.float32).copy(), quale
            return _morgana
        except Exception:  # noqa: BLE001
            pass
    cartella = config.GENERATI / "audio" / "frasi"
    prefisso = _prefisso_eleven(eleven_voce()) if quale else None
    file = [f for f in cartella.glob("*.wav")
            if (f.name.startswith(prefisso) if prefisso else not f.name.startswith("e_"))] if cartella.is_dir() else []
    file = sorted(file, key=lambda f: f.stat().st_mtime, reverse=True)[:30]
    impronte = []
    for f in file:
        try:
            audio, frequenza = leggi_wav(f)
            if len(audio) >= frequenza * 1.2:
                impronte.append(impronta(audio, frequenza))
        except Exception:  # noqa: BLE001
            continue
        if len(impronte) >= 12:
            break
    if len(impronte) < 3:
        return None
    media = np.mean(impronte, axis=0)
    _morgana, _morgana_di = (media / (np.linalg.norm(media) or 1)).astype(np.float32), quale
    memoria.imposta(chiave, base64.b64encode(_morgana.tobytes()).decode())
    return _morgana


def _impronta_nuova_voce():
    """Dopo qualche frase pronta con una voce nuova (ElevenLabs), la sua impronta si calcola in sottofondo."""
    if _morgana_di == _quale_impronta() and _morgana is not None:
        return
    try:
        if riconoscimento_disponibile() and memoria.voci():
            asyncio.get_running_loop().run_in_executor(None, impronta_morgana)
    except Exception:  # noqa: BLE001
        pass


def _eco_di_morgana(e: np.ndarray) -> bool:
    m = _morgana  # (solo se già pronta: calcolarla adesso rallenterebbe la risposta)
    return m is not None and float(np.dot(e, m)) >= ECO_MORGANA


# --- Il rumore della stanza (ventole, fruscio, microfono vuoto) non è la voce di nessuno --------------------------------
# Anche un fruscio ha la sua «impronta», sempre la stessa: imparata una volta per sbaglio, il profilo scivola verso il
# rumore finché il rumore passa per l'utente e l'utente no.
RUMORE = 0.55              # quanto deve somigliare al rumore, e più che a una persona, per essere solo rumore
RUMORE_CAMPIONE = 0.45     # un campione così simile al rumore non si tiene nel profilo
_prototipi_rumore: list[np.ndarray] | None = None


def _rumori() -> list[np.ndarray]:
    """Le impronte di quattro rumori tipici (fruscio piano e forte, ventole, ronzio), calcolate una volta."""
    global _prototipi_rumore
    if _prototipi_rumore is None:
        caso, n = np.random.default_rng(7), 32000
        ventole = np.cumsum(caso.normal(0, 1, n))
        ventole = (ventole - np.linspace(ventole[0], ventole[-1], n)) * 1e-4
        ronzio = 0.01 * np.sin(2 * np.pi * 50 * np.arange(n) / 16000) + caso.normal(0, 0.001, n)
        _prototipi_rumore = [impronta(np.asarray(x, dtype=np.float32), 16000)
                             for x in (caso.normal(0, 0.002, n), caso.normal(0, 0.02, n), ventole, ronzio)]
    return _prototipi_rumore


def somiglia_al_rumore(e: np.ndarray) -> float:
    return max(float(np.dot(e, r)) for r in _rumori())


def riordina_campioni():
    """I campioni che sono solo rumore escono dal profilo, quelli di voce vera messi da parte per sbaglio rientrano. Se
    il profilo stesso è scivolato verso il rumore, si ricalcola dai campioni di voce vera."""
    for p in memoria.voci():
        nome = p["nome"]
        tutti = [(c, np.frombuffer(c["impronta"], dtype=np.float32), fonte)
                 for fonte in ("pc", "scartato") for c in memoria.campioni_voce(nome, fonte)]
        buoni = [x for x in tutti if somiglia_al_rumore(x[1]) < RUMORE_CAMPIONE and not _eco_di_morgana(x[1])]
        rumore = [x for x in tutti if x[2] == "pc" and somiglia_al_rumore(x[1]) >= RUMORE_CAMPIONE]
        if not rumore or len(buoni) < 3:
            continue
        for c, _, _ in rumore:
            memoria.cambia_fonte_campione(c["id"], "rumore")
        for c, _, fonte in buoni[-CAMPIONI_MAX:]:
            if fonte == "scartato":
                memoria.cambia_fonte_campione(c["id"], "pc")
        if somiglia_al_rumore(np.frombuffer(p["impronta"], dtype=np.float32)) >= RUMORE_CAMPIONE:
            centro = np.mean([e for _, e, _ in buoni], axis=0)
            memoria.salva_voce(nome, p["livello"], (centro / np.linalg.norm(centro)).astype(np.float32).tobytes())
        log.info("Voce di %s: tolti %d campioni che erano solo rumore, %d di voce vera", nome, len(rumore), len(buoni))


def prepara_riconoscimento():
    """All'avvio, in sottofondo: le impronte del rumore e della voce di Morgana, e il riordino dei campioni."""
    try:
        if not riconoscimento_disponibile() or not memoria.voci():
            return
        impronta_morgana()
        riordina_campioni()
    except Exception as ex:  # noqa: BLE001
        log.warning("Riconoscimento della voce: preparazione non riuscita: %s", ex)


# La voce di poco fa: le frasi dell'utente riconosciute con sicurezza (o confermate con il codice del PC) negli
# ultimi minuti. Con lo stesso microfono, la stessa stanza e lo stesso tono di oggi, una frase nuova dell'utente
# somiglia molto di più a queste che al suo profilo di sempre; la voce di un'altra persona resta lontana anche da
# queste. Così, quando la voce è appena sotto la soglia (musica, stanchezza, frase corta), non serve il codice.
_SESSIONE: list[tuple[float, np.ndarray]] = []
SESSIONE_DURATA = 20 * 60   # secondi
SESSIONE_SIMILE = 0.78      # quanto deve somigliare a una frase sua di poco fa (sotto la soglia del profilo)
# Le cose che può fare solo il proprietario (posta, messaggi, PC, chiudere Morgana) vogliono una voce riconosciuta con
# sicurezza: simile ai suoi campioni più vicini (non solo all'impronta media, che è una «media» di tante voci maschili
# e somiglia un po' a tutte: le voci sconosciute sentite finora arrivano a 0,63) e coerente con come ha parlato pochi
# minuti fa. Altrimenti vale come «fidato»: le cose di tutti i giorni sì, quelle delicate con il codice del PC.
SOGLIA_SICURA = 0.70        # media dei 3 campioni più vicini (le voci sconosciute sentite finora: al massimo 0,61)
SOGLIA_SICURA_CORTA = 0.74  # frasi sotto il secondo e mezzo: l'impronta è meno precisa
SESSIONE_COERENTE = 0.58    # somiglianza minima con la sua voce di poco fa (stesso microfono: lui sta sopra 0,8)
IMPARA_DA = 0.78            # solo da frasi così sicure si impara (se no il profilo scivola verso chi gli sta accanto)
DURATA_MINIMA = 0.8         # secondi: sotto, l'impronta non si calcola
_ultima_incerta: tuple[float, np.ndarray, dict] | None = None  # l'ultima frase «quasi sicura»: se poi dice il codice
# Detto il codice del PC, la sua voce di quel momento vale come «sbloccata» per un quarto d'ora (come un telefono
# appena sbloccato): una richiesta delicata detta con la STESSA voce non chiede il codice un'altra volta. Era la
# richiesta più frequente: la sua voce di sera o in cuffia sta tra 0,63 e 0,70, e il codice tornava a ogni frase.
# Un'altra persona resta lontana: dalla voce confermata (lui sta sopra 0,8) e dai suoi campioni.
SBLOCCO_DURATA = 15 * 60    # secondi dall'ultima frase sbloccata
SBLOCCO_SIMILE = 0.80       # quanto deve somigliare alla voce confermata con il codice
SBLOCCO_CAMPIONI = 0.62     # e ai suoi campioni almeno più di qualsiasi voce sconosciuta sentita (0,61)
_SBLOCCO: list[tuple[float, np.ndarray]] = []
# Lo stesso vale, per meno tempo, dopo una frase sua riconosciuta con grande sicurezza (campioni sopra 0,74, frase
# lunga, nessun'altra voce vicina): la frase dopo, detta con la stessa voce ma più piano o più in fretta, scendeva a
# 0,64 e chiedeva il codice. La somiglianza richiesta è la stessa (0,80) e le altre prove restano tutte.
SBLOCCO_VOCE_DURATA = 5 * 60
SBLOCCO_DA_VOCE = 0.74
_SBLOCCO_VOCE: list[tuple[float, np.ndarray]] = []


def _da_sblocco(e: np.ndarray) -> float:
    """Quanto somiglia alla voce confermata (con il codice, o riconosciuta con grande sicurezza) negli ultimi minuti
    (0 se non c'è o è scaduta)."""
    adesso = time.time()
    _SBLOCCO[:] = [(t, v) for t, v in _SBLOCCO if adesso - t < SBLOCCO_DURATA]
    _SBLOCCO_VOCE[:] = [(t, v) for t, v in _SBLOCCO_VOCE if adesso - t < SBLOCCO_VOCE_DURATA]
    return max((float(np.dot(e, v)) for _, v in _SBLOCCO + _SBLOCCO_VOCE), default=0.0)


def _ricorda_voce_sicura(e: np.ndarray):
    _SBLOCCO_VOCE[:] = (_SBLOCCO_VOCE + [(time.time(), e)])[-3:]


def _ricorda_sessione(e: np.ndarray):
    adesso = time.time()
    _SESSIONE[:] = [(t, v) for t, v in _SESSIONE if adesso - t < SESSIONE_DURATA][-24:] + [(adesso, e)]


def _simile_alla_sessione(e: np.ndarray) -> float:
    adesso = time.time()
    return max((float(np.dot(e, v)) for t, v in _SESSIONE if adesso - t < SESSIONE_DURATA), default=0.0)


def conferma_ultima_voce():
    """Il codice del PC è giusto: la frase «quasi sicura» di poco fa era proprio dell'utente. Si ricorda per i
    prossimi minuti e diventa una sua voce «diversa dal solito» (così nei prossimi giorni, con lo stesso raffreddore,
    la riconosce da sola). Il profilo di sempre non si sposta."""
    global _ultima_incerta
    if not _ultima_incerta or time.time() - _ultima_incerta[0] > 180:
        return
    _, e, profilo = _ultima_incerta
    _ultima_incerta = None
    _ricorda_sessione(e)
    _SBLOCCO[:] = (_SBLOCCO + [(time.time(), e)])[-3:]
    try:
        _impara_variante(profilo, e, "codice del PC")
        # le «voci sconosciute» uguali a questa erano lui, raffreddato: via (se no le prenderebbe per un'altra persona)
        for v in memoria.voci_nuove():
            if float(np.dot(e, np.frombuffer(v["impronta"], dtype=np.float32))) >= 0.70:
                memoria.elimina_voce_nuova(v["id"])
    except Exception as ex:  # noqa: BLE001
        log.warning("Voce: non ho imparato dalla conferma: %s", ex)


def _impara_variante(profilo: dict, e: np.ndarray, perche: str):
    """Una voce dell'utente diversa dal solito, confermata: si tiene a parte (le più nuove, al massimo 10, per 30
    giorni)."""
    if _eco_di_morgana(e):
        return
    nome = profilo["nome"]
    tutte = memoria.campioni_voce(nome, "variante")
    limite = time.time() - VARIANTI_GIORNI * 86400
    for c in tutte:
        if (c.get("creato") or 0) < limite:
            memoria.togli_campione_voce(c["id"])  # scadute: quel raffreddore è passato
    valide = [c for c in tutte if (c.get("creato") or 0) >= limite]
    if valide and max(float(np.dot(e, np.frombuffer(c["impronta"], dtype=np.float32))) for c in valide) >= 0.95:
        return  # una quasi uguale c'è già
    memoria.aggiungi_campione_voce(nome, e.astype(np.float32).tobytes(), "variante")
    for c in valide[: max(0, len(valide) + 1 - VARIANTI_MAX)]:
        memoria.togli_campione_voce(c["id"])  # troppe: via le più vecchie
    log.info("Voce di %s: imparata una sua voce diversa dal solito (%s; %d in tutto)", nome, perche,
             min(len(valide) + 1, VARIANTI_MAX))


def identifica(percorso_wav: Path) -> dict | None:
    """Chi sta parlando? None se non ci sono voci registrate o il riconoscimento non è installato.
    Per le voci che non conosce restituisce anche l'impronta, per riconoscerle le volte dopo (voci nuove)."""
    profili = memoria.voci()
    if not profili or not riconoscimento_disponibile():
        return None
    campioni, frequenza = leggi_wav(percorso_wav)
    # frase troppo corta per riconoscere la voce: non si sa chi è, quindi niente cose da proprietario
    # (prima valeva come «è lui»: bastava un «apri la posta» detto in fretta)
    non_so = {"nome": config.NOME_UTENTE, "livello": "fidato", "punteggio": 0.0, "incerto": True, "corta": True}
    if len(campioni) < frequenza * DURATA_MINIMA:
        return non_so
    try:
        e = impronta(campioni, frequenza)
    except Exception as ex:
        log.warning("Impronta vocale non calcolata: %s", ex)
        return non_so
    rumore = somiglia_al_rumore(e)
    if rumore >= RUMORE and rumore > max(_somiglianza_base(e, p) for p in profili):
        return {"nome": SCONOSCIUTA, "livello": "ospite", "punteggio": 0.0}  # solo rumore: nessuno, e non si impara
    return decidi(e, len(campioni) / frequenza, profili)


def impara_frase(chi: dict | None):
    """La frase è stata capita ed era vera: adesso si impara la voce con cui è stata detta (vedi decidi).
    Dai rumori e dalle frasi ignorate non si impara niente."""
    for lavoro in (chi or {}).pop("da_imparare", []):
        try:
            lavoro()
        except Exception as ex:  # noqa: BLE001
            log.warning("Voce: non ho imparato dalla frase: %s", ex)


def decidi(e: np.ndarray, durata: float, profili: list[dict] | None = None) -> dict | None:
    """Chi è, data l'impronta della voce di una frase lunga `durata` secondi (vedi identifica). Quello che c'è da
    imparare resta in «da_imparare»: lo fa impara_frase, se la frase era vera."""
    global _ultima_incerta
    profili = profili if profili is not None else memoria.voci()
    if not profili:
        return None
    classifica = sorted(((_somiglianza(e, p), p) for p in profili), key=lambda x: x[0], reverse=True)
    punteggio, migliore = classifica[0]
    secondo = classifica[1][0] if len(classifica) > 1 else -1.0
    if secondo >= config.SOGLIA_VOCE and punteggio - secondo < 0.05:
        # in bilico tra due persone: per sicurezza vale quella con meno permessi (nessuno "passa" per l'utente)
        dubbio = min(classifica[:2], key=lambda x: LIVELLI.index(x[1]["livello"]) * -1 if x[1]["livello"] in LIVELLI else 0)
        log.info("Voce in bilico tra %s e %s: uso i permessi più bassi", migliore["nome"], classifica[1][1]["nome"])
        return {"nome": dubbio[1]["nome"], "livello": dubbio[1]["livello"], "punteggio": round(dubbio[0], 2)}
    base = _somiglianza_base(e, migliore)
    if punteggio >= config.SOGLIA_VOCE and base < config.SOGLIA_VOCE and _vicina_a_sconosciuta(e, punteggio):
        punteggio = base  # somiglia di più a una voce sconosciuta già sentita: le varianti non bastano
    if punteggio >= config.SOGLIA_VOCE:
        da_imparare = []
        if migliore["livello"] == "proprietario":
            sicuro, vicini, perche = _proprietario_sicuro(e, migliore, durata, punteggio - secondo)
            if not sicuro:
                _ultima_incerta = (time.time(), e, migliore)
                log.info("Voce simile a %s ma non abbastanza sicura (%s): le cose delicate vogliono il codice",
                         migliore["nome"], perche)
                return {"nome": migliore["nome"], "livello": "fidato", "punteggio": round(punteggio, 2), "incerto": True}
            da_imparare.append(lambda: _ricorda_sessione(e))
            if vicini >= SBLOCCO_DA_VOCE and durata >= 2.0 and punteggio - secondo >= 0.1:
                da_imparare.append(lambda: _ricorda_voce_sicura(e))  # vedi _SBLOCCO_VOCE
            # impara da come lo sente adesso solo se è sicurissimo (solo il profilo di sempre: la voce «diversa dal
            # solito» non lo sposta)
            if vicini >= IMPARA_DA and base - secondo >= 0.1 and durata >= 2.0:
                da_imparare.append(lambda: _impara(migliore, e))
        elif base >= config.SOGLIA_VOCE + 0.08 and base - secondo >= 0.1 and durata >= 1.5:
            da_imparare.append(lambda: _impara(migliore, e))
        risposta = {"nome": migliore["nome"], "livello": migliore["livello"], "punteggio": round(punteggio, 2),
                    "da_imparare": da_imparare}
        if base < config.SOGLIA_VOCE:
            risposta["variante"] = True
            log.info("Voce di %s riconosciuta dalla sua voce diversa dal solito (%.2f; profilo di sempre %.2f)",
                     migliore["nome"], punteggio, base)
        return risposta
    if (migliore["livello"] == "proprietario" and punteggio >= config.SOGLIA_VOCE - 0.16
            and secondo < config.SOGLIA_VOCE - 0.1):
        # appena sotto la soglia, ma uguale alla sua voce di pochi minuti fa: è lui (vedi _SESSIONE)
        vicina = _simile_alla_sessione(e)
        if vicina >= SESSIONE_SIMILE and durata >= 1.5 and not _vicina_a_sconosciuta(e, vicina):
            log.info("Voce di %s riconosciuta dalla sua voce di poco fa (%.2f; profilo %.2f)", migliore["nome"],
                     vicina, punteggio)
            da_imparare = [lambda: _ricorda_sessione(e)]
            if durata >= 1.5:
                da_imparare.append(lambda: _impara_variante(migliore, e, "voce di poco fa"))
            return {"nome": migliore["nome"], "livello": migliore["livello"], "punteggio": round(punteggio, 2),
                    "sessione": round(vicina, 2), "da_imparare": da_imparare}
    if migliore["livello"] == "proprietario" and secondo < config.SOGLIA_VOCE - 0.1:
        # appena sotto la soglia, ma molto simile a come l'utente parla al telefono (oggi è raffreddato, stanco...)
        aiuto = aiuto_telefono(e, migliore, punteggio)
        if aiuto:
            # il microfono del telefono è un altro: basta per le cose di tutti i giorni, non per quelle delicate
            _ultima_incerta = (time.time(), e, migliore)
            log.info("Voce di %s riconosciuta con l'aiuto delle frasi dette al telefono (profilo %.2f, telefono %.2f)",
                     migliore["nome"], punteggio, aiuto)
            return {"nome": migliore["nome"], "livello": "fidato", "punteggio": round(punteggio, 2),
                    "telefono": round(aiuto, 2), "incerto": True}
    if (punteggio >= config.SOGLIA_VOCE - 0.08 and migliore["livello"] == "proprietario"
            and secondo < config.SOGLIA_VOCE - 0.1):
        _ultima_incerta = (time.time(), e, migliore)
        # quasi sicuro che sia l'utente (con la musica alta la voce si sente peggio): le cose di tutti i giorni sì,
        # quelle delicate (posta, chiudere programmi, messaggi) solo quando la voce è riconosciuta bene
        return {"nome": migliore["nome"], "livello": "fidato", "punteggio": round(punteggio, 2), "incerto": True}
    return {"nome": SCONOSCIUTA, "livello": "ospite", "punteggio": round(punteggio, 2), "impronta": e,
            "durata": durata}


def _vicinanza_campioni(e: np.ndarray, profilo: dict) -> float:
    """La media dei 3 campioni più vicini (l'impronta media se i campioni sono meno di 3)."""
    campioni = memoria.campioni_voce(profilo["nome"])
    if len(campioni) >= 3:
        return _media_vicini(e, campioni, 3)
    return float(np.dot(e, np.frombuffer(profilo["impronta"], dtype=np.float32)))


def _proprietario_sicuro(e: np.ndarray, profilo: dict, durata: float, distacco: float) -> tuple[bool, float, str]:
    """È proprio il proprietario, abbastanza per le cose delicate? (sì o no, vicinanza ai suoi campioni, perché no)"""
    vicini = _vicinanza_campioni(e, profilo)
    varianti = _da_varianti(e, profilo)  # la sua voce raffreddata, confermata con il codice
    soglia = SOGLIA_SICURA if durata >= 1.5 else SOGLIA_SICURA_CORTA
    sbloccata = 0.0
    if max(vicini, varianti if varianti >= 0.75 else 0.0) < soglia:
        sbloccata = _da_sblocco(e) if durata >= 1.5 and vicini >= SBLOCCO_CAMPIONI else 0.0
        if sbloccata < SBLOCCO_SIMILE:
            return False, vicini, f"campioni {vicini:.2f}, ne servono {soglia:.2f}"
    if distacco < 0.08:
        return False, vicini, "troppo simile a un'altra voce registrata"
    if _vicina_a_sconosciuta(e, max(vicini, varianti)):
        return False, vicini, "somiglia a una voce sconosciuta già sentita"
    adesso = time.time()
    recenti = [v for t, v in _SESSIONE if adesso - t < SESSIONE_DURATA]
    if recenti and durata >= 1.0:
        coerenza = max(float(np.dot(e, v)) for v in recenti)
        minima = SESSIONE_COERENTE if durata >= 1.5 else SESSIONE_COERENTE - 0.08
        if coerenza < minima:
            # pochi minuti fa ha parlato lui, con lo stesso microfono: questa voce è un'altra (una persona accanto)
            return False, vicini, f"diversa dalla sua voce di poco fa ({coerenza:.2f})"
    if sbloccata:
        # la usa adesso: lo sblocco dura altri 15 minuti (5 se veniva da una frase riconosciuta con sicurezza)
        _SBLOCCO[:] = [(adesso, v) for _, v in _SBLOCCO]
        _SBLOCCO_VOCE[:] = [(adesso, v) for _, v in _SBLOCCO_VOCE]
        log.info("Voce di %s: la stessa confermata poco fa (%.2f; campioni %.2f): niente codice",
                 profilo["nome"], sbloccata, vicini)
    return True, vicini, ""


def _vicina_a_sconosciuta(e: np.ndarray, rispetto: float) -> bool:
    """La frase somiglia a una voce sconosciuta già sentita più volte (la TV, un ospite) almeno quanto all'utente?
    Allora le strade «di riserva» (varianti, voce di poco fa) non valgono: ci vuole il profilo di sempre o il codice."""
    for v in memoria.voci_nuove():
        if v["volte"] >= 2 and float(np.dot(e, np.frombuffer(v["impronta"], dtype=np.float32))) >= max(0.6, rispetto - 0.05):
            return True
    return False


def da_togliere(vettori: list[np.ndarray], centro: np.ndarray, nuovi_protetti: int = 3) -> int:
    """Quale campione togliere quando sono troppi. Prima quelli che non sono la sua voce (lontanissimi dal profilo:
    rumore, musica, un'altra persona); se no il più «doppione» degli altri, ma mai uno dei più nuovi."""
    vicinanza = [float(np.dot(v, centro)) for v in vettori]
    lontani = [i for i, s in enumerate(vicinanza) if s < SCARTO_LONTANO]
    if lontani:
        return min(lontani, key=lambda i: vicinanza[i])
    matrice = np.stack(vettori) @ np.stack(vettori).T
    np.fill_diagonal(matrice, 0)
    candidati = list(range(max(1, len(vettori) - nuovi_protetti)))
    return max(candidati, key=lambda i: float(matrice[i].mean()))


def _impara(profilo: dict, e: np.ndarray):
    """Auto-miglioramento: l'impronta media si sposta un poco verso come la sente oggi, e se la voce è diversa
    da tutti i campioni che ha già (lontano dal microfono, stanca...) ne tiene uno nuovo."""
    if _eco_di_morgana(e):
        return  # è la voce di Morgana dalle casse, non quella dell'utente
    nome = profilo["nome"]
    centro = 0.92 * np.frombuffer(profilo["impronta"], dtype=np.float32) + 0.08 * e
    centro = (centro / np.linalg.norm(centro)).astype(np.float32)
    memoria.salva_voce(nome, profilo["livello"], centro.tobytes())
    esistenti = memoria.campioni_voce(nome)
    vettori = [np.frombuffer(c["impronta"], dtype=np.float32) for c in esistenti]
    if vettori and max(float(np.dot(e, v)) for v in vettori) >= 0.93:
        return  # un campione quasi uguale c'è già: niente di nuovo da imparare
    memoria.aggiungi_campione_voce(nome, e.astype(np.float32).tobytes())
    if len(esistenti) + 1 > CAMPIONI_MAX and len(vettori) > 1:
        memoria.togli_campione_voce(esistenti[da_togliere(vettori, centro)]["id"])
    log.info("Voce di %s: ho imparato una sfumatura nuova (%d campioni)", nome, min(len(esistenti) + 1, CAMPIONI_MAX))


# --- La voce dell'utente sentita dal telefono --------------------------------------------------------------------------
# Le frasi dette a Morgana dal telefono collegato con il codice (quindi dall'utente) aiutano a riconoscerlo anche al PC.
# Il microfono del telefono però è un altro: queste impronte stanno in un gruppo a parte (fonte «telefono») e non
# toccano mai il profilo del PC né i suoi campioni. Servono solo quando una frase al PC è appena sotto la soglia: allora
# contano per un terzo e il PC per due terzi, e solo se la frase somiglia davvero a come parla al telefono. Non possono
# mai abbassare un punteggio, né far passare un'altra persona (che resta lontana sia dal PC sia dal telefono).
TELEFONO_MAX = 16          # impronte dal telefono tenute (le più diverse tra loro: in casa, in auto, fuori...)
TELEFONO_PESO = 0.35       # quanto contano nel punteggio misto (il microfono del PC conta di più)
TELEFONO_SIMILE = 0.62     # quanto deve somigliare alle frasi del telefono, come minimo
TELEFONO_DA_IMPARARE = 0.52  # una frase dal telefono si impara solo se somiglia già al profilo dell'utente
TELEFONO_DURATA_MINIMA = 1.5  # secondi


def _vicinanza_telefono(e: np.ndarray, nome: str) -> float:
    """La media delle 3 frasi del telefono più simili (0 se ce ne sono meno di 2: troppo poche per fidarsi)."""
    vicini = sorted((float(np.dot(e, np.frombuffer(c["impronta"], dtype=np.float32)))
                     for c in memoria.campioni_voce(nome, "telefono")), reverse=True)[:3]
    return sum(vicini) / len(vicini) if len(vicini) >= 2 else 0.0


def aiuto_telefono(e: np.ndarray, profilo: dict, punteggio: float) -> float:
    """La somiglianza con le frasi del telefono, se basta a riconoscere l'utente al PC (0 se no)."""
    if punteggio >= config.SOGLIA_VOCE or punteggio < config.SOGLIA_VOCE - 0.12:
        return 0.0
    tel = _vicinanza_telefono(e, profilo["nome"])
    misto = (1 - TELEFONO_PESO) * punteggio + TELEFONO_PESO * tel
    return tel if tel >= TELEFONO_SIMILE and misto >= config.SOGLIA_VOCE else 0.0


def impara_dal_telefono(percorso_wav: Path) -> str:
    """Una frase detta dal telefono collegato (dal vivo, non un file mandato): se è proprio la voce dell'utente la
    tiene tra le impronte «telefono». Restituisce com'è andata (per il registro)."""
    if not riconoscimento_disponibile():
        return "riconoscimento non installato"
    profili = memoria.voci()
    utente = [p for p in profili if p["livello"] == "proprietario"]
    if not utente:
        return "nessuna voce dell'utente registrata"
    campioni, frequenza = leggi_wav(percorso_wav)
    if len(campioni) < frequenza * TELEFONO_DURATA_MINIMA:
        return "frase troppo corta"
    if float(np.sqrt(np.mean(campioni ** 2))) < 0.00002:
        return "solo silenzio"  # (zeri: il microfono era occupato da un'altra app; la voce vera, anche bassa, è sopra)
    try:
        e = impronta(campioni[: frequenza * 30], frequenza)
    except Exception as ex:  # noqa: BLE001
        return f"impronta non calcolata ({ex})"
    p_utente, profilo = max(((_somiglianza(e, p), p) for p in utente), key=lambda x: x[0])
    altri = [_somiglianza(e, p) for p in profili if p["livello"] != "proprietario"]
    if altri and max(altri) >= config.SOGLIA_VOCE - 0.1 and max(altri) >= p_utente - 0.05:
        return f"somiglia a un'altra persona registrata ({max(altri):.2f})"
    nome = profilo["nome"]
    esistenti = memoria.campioni_voce(nome, "telefono")
    tel = _vicinanza_telefono(e, nome)
    if not (p_utente >= TELEFONO_DA_IMPARARE or (len(esistenti) >= 3 and tel >= 0.72 and p_utente >= 0.45)):
        return f"non sembra la sua voce (profilo {p_utente:.2f}, telefono {tel:.2f})"
    vettori = [np.frombuffer(c["impronta"], dtype=np.float32) for c in esistenti]
    if vettori and max(float(np.dot(e, v)) for v in vettori) >= 0.95:
        return f"già nota (profilo {p_utente:.2f})"
    memoria.aggiungi_campione_voce(nome, e.astype(np.float32).tobytes(), "telefono")
    if len(esistenti) + 1 > TELEFONO_MAX and len(vettori) > 1:
        matrice = np.stack(vettori) @ np.stack(vettori).T
        np.fill_diagonal(matrice, 0)
        memoria.togli_campione_voce(esistenti[int(np.argmax(matrice.mean(axis=1)))]["id"])
    totale = min(len(esistenti) + 1, TELEFONO_MAX)
    log.info("Voce di %s dal telefono: imparata (profilo %.2f, telefono %.2f, %d frasi dal telefono)", nome,
             p_utente, tel, totale)
    return f"imparata ({totale} frasi dal telefono)"


def ricorda_voce_nuova(e: np.ndarray, testo: str) -> dict:
    """Una voce che non conosco, in una frase vera: la raggruppa con le volte in cui l'ho già sentita.
    Dopo qualche volta Morgana chiede come si chiama (vedi cervello) e con un nome diventa una persona conosciuta."""
    adesso = time.time()
    migliore, somiglianza = None, 0.0
    for v in memoria.voci_nuove():
        if adesso - v["ultimo"] > 30 * 86400:  # non più sentita da un mese: si dimentica
            memoria.elimina_voce_nuova(v["id"])
            continue
        s = float(np.dot(e, np.frombuffer(v["impronta"], dtype=np.float32)))
        if s > somiglianza:
            migliore, somiglianza = v, s
    if migliore and somiglianza >= STESSA_VOCE_NUOVA:
        volte = migliore["volte"] + 1
        centro = np.frombuffer(migliore["impronta"], dtype=np.float32) * min(volte - 1, 10) + e
        centro = (centro / np.linalg.norm(centro)).astype(np.float32)
        memoria.salva_voce_nuova(centro.tobytes(), volte, testo[:160], migliore["id"])
        return {"id": migliore["id"], "volte": volte, "chiesto": bool(migliore["chiesto"])}
    nuove = memoria.voci_nuove()
    if len(nuove) >= 20:  # al massimo 20 voci sconosciute: si dimentica quella sentita meno di recente
        memoria.elimina_voce_nuova(nuove[-1]["id"])
    ident = memoria.salva_voce_nuova(e.astype(np.float32).tobytes(), 1, testo[:160])
    return {"id": ident, "volte": 1, "chiesto": False}


def dai_nome(nome: str, ident: int | None = None) -> str:
    """La voce nuova (quella che sta parlando, o l'ultima sentita) diventa una persona conosciuta, livello ospite.
    Un nome già registrato non si può prendere: nessuno può farsi riconoscere come l'utente solo dicendolo."""
    nome = (nome or "").strip().title()
    if len(nome) < 2:
        return "Mi serve il nome."
    if any(p["nome"].lower() == nome.lower() for p in memoria.voci()):
        return (f"C'è già una voce registrata come {nome}: per cambiarla serve il pannello Voci sul PC. "
                "Se è un'altra persona, chiedile un altro nome (es. con il cognome).")
    nuove = memoria.voci_nuove()
    voce_nuova = next((v for v in nuove if v["id"] == ident), None) if ident else None
    if voce_nuova is None:
        voce_nuova = next((v for v in nuove if time.time() - v["ultimo"] < 900), None)  # l'ultima sentita (15 min)
    if voce_nuova is None:
        return "Non ho sentito di recente nessuna voce nuova a cui dare questo nome."
    memoria.salva_voce(nome, "ospite", voce_nuova["impronta"])
    memoria.aggiungi_campione_voce(nome, voce_nuova["impronta"])
    memoria.elimina_voce_nuova(voce_nuova["id"])
    log.info("Voce nuova riconosciuta come %s (sentita %d volte)", nome, voce_nuova["volte"])
    return (f"Fatto: da ora riconosco la voce di {nome} (livello ospite). Più parla, più la riconosco bene. "
            "L'utente può darle più permessi dal pannello Voci.")


def registra(nome: str, livello: str, file_wav: list[Path]) -> str:
    return registra_audio(nome, livello, [leggi_wav(f) for f in file_wav])


def registra_audio(nome: str, livello: str, campioni: list[tuple[np.ndarray, int]]) -> str:
    if livello not in LIVELLI:
        livello = "ospite"
    impronte = [impronta(audio, frequenza) for audio, frequenza in campioni]
    media = np.mean(impronte, axis=0)
    media = (media / (np.linalg.norm(media) or 1)).astype(np.float32)
    memoria.salva_voce(nome.strip(), livello, media.tobytes())
    memoria.svuota_campioni_voce(nome.strip())  # registrata di nuovo: si riparte dalle frasi appena lette
    for e in impronte:
        memoria.aggiungi_campione_voce(nome.strip(), e.astype(np.float32).tobytes())
    return f"Voce di {nome} registrata con livello {livello}."
