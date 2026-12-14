"""Ascolto locale: trascrizione sul PC (faster-whisper, gratis e offline).

Serve a riconoscere la parola di attivazione ("Morgana") senza mandare online quello che si dice
nella stanza: solo le frasi rivolte a Morgana vengono inviate al servizio di trascrizione più preciso.
"""
import difflib
import logging
import re
import threading

import numpy as np

from . import config

log = logging.getLogger("morgana.ascolto")
_modello = None
_lock = threading.Lock()
PAROLA = config.PAROLA_ATTIVAZIONE.lower()


def disponibile() -> bool:
    try:
        import faster_whisper  # noqa: F401
        return True
    except Exception:
        return False


def prepara():
    """Carica il modello (al primo avvio lo scarica, circa 150 MB)."""
    global _modello
    with _lock:
        if _modello is None:
            from faster_whisper import WhisperModel

            log.info("Preparo l'ascolto locale (modello %s)...", config.MODELLO_ASCOLTO)
            _modello = WhisperModel(config.MODELLO_ASCOLTO, device="cpu", compute_type="int8", cpu_threads=4,
                                    download_root=str(config.MODELLI_LOCALI / "whisper"))
            log.info("Ascolto locale pronto")
    return _modello


def trascrivi(campioni: np.ndarray) -> str:
    """Audio mono a 16 kHz -> testo."""
    modello = prepara()
    with _lock:
        segmenti, _ = modello.transcribe(campioni, language=config.LINGUA, beam_size=1, without_timestamps=True,
                                         condition_on_previous_text=False, vad_filter=False)
        return " ".join(s.text for s in segmenti if s.no_speech_prob < 0.7).strip()


def trascrivi_lingua(campioni: np.ndarray) -> tuple[str, str]:
    """Per l'interprete, se la trascrizione online non c'è: la lingua la riconosce Whisper. (testo, codice)."""
    modello = prepara()
    with _lock:
        segmenti, info = modello.transcribe(campioni, language=None, beam_size=1, without_timestamps=True,
                                            condition_on_previous_text=False, vad_filter=False)
        return " ".join(s.text for s in segmenti if s.no_speech_prob < 0.7).strip(), info.language


def _parole(testo: str) -> list[str]:
    return re.findall(r"[a-zàèéìòù]+", testo.lower())


def _somiglia(parola: str) -> bool:
    return parola.startswith(PAROLA[:6]) or difflib.SequenceMatcher(None, parola, PAROLA).ratio() >= 0.75


def contiene_parola(testo: str) -> bool:
    return any(_somiglia(p) for p in _parole(testo))


def nome_in_chiamata(testo: str) -> bool:
    """Il nome all'inizio («Morgana, ...», «Apriti Morgana») o alla fine («..., Morgana?»): la sta chiamando.
    In mezzo alla frase («ho visto il film Morgan con...») è probabile che ne stia solo parlando."""
    parole = _parole(testo)
    return any(_somiglia(p) for p in parole[:3] + parole[-2:])


def contiene_nome_preciso(testo: str) -> bool:
    """Controllo severo (sulla trascrizione precisa): «Morgana», «Morgan», «Morgano»... ma non «organo»."""
    return any(p.startswith(PAROLA[:6]) or difflib.SequenceMatcher(None, p, PAROLA).ratio() >= 0.85
               for p in _parole(testo))


def solo_parola(testo: str) -> bool:
    """True se l'utente ha detto solo "Morgana" (o "ehi Morgana"), senza una richiesta."""
    # "ehi" a volte viene sentito come "e", "ai", "hei": le parole brevissime non contano come richiesta
    riempitivi = {"ehi", "hey", "hei", "eh", "ehm", "okay", "ciao", "allora", "senti", "scusa", "apriti", "aprirti",
                  "apri", "svegliati"}
    resto = [p for p in _parole(testo) if not _somiglia(p) and len(p) > 2 and p not in riempitivi]
    return not resto
