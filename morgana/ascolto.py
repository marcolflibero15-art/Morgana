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


def trascrivi_comando(campioni: np.ndarray, attese: str) -> str:
    """Una frase breve che forse è un comando di un elenco (`attese`): si guarda una finestra di 10 secondi invece di 30
    (la risposta arriva in un terzo del tempo) e si suggeriscono le parole possibili, che così escono scritte giuste. Con
    il suggerimento il modello può inventare anche dal rumore: se non è abbastanza sicuro torna una frase vuota."""
    modello = prepara()
    try:
        from faster_whisper.audio import pad_or_trim
        from faster_whisper.tokenizer import Tokenizer

        with _lock:
            parole = Tokenizer(modello.hf_tokenizer, modello.model.is_multilingual, task="transcribe",
                               language=config.LINGUA)
            inizio = modello.get_prompt(parole, parole.encode(" " + attese), without_timestamps=True)
            suono = modello.encode(pad_or_trim(modello.feature_extractor(campioni), 1000))
            esito = modello.model.generate(suono, [inizio], beam_size=1, max_length=len(inizio) + 18,
                                           return_scores=True, return_no_speech_prob=True)[0]
        testo = parole.decode([t for t in esito.sequences_ids[0] if t < parole.eot]).strip()
        if esito.scores[0] < -1.25 or esito.no_speech_prob > 0.45:
            # «no» è così corto che resta sempre un po' incerto: basta che sia di sicuro una voce
            if not (re.fullmatch(r"(?:\W*no)+\W*", testo, re.I) and esito.scores[0] > -1.7 and esito.no_speech_prob < 0.1):
                return ""
    except Exception as e:  # una versione diversa della libreria: come sempre
        log.debug("Ascolto dei comandi: %s", e)
        return trascrivi(campioni)
    # a volte ripete la stessa frase fino in fondo («ancora, ancora, anco»): vale una volta
    doppia = re.match(r"^(.{3,}?)[,.!?\s]+(?:\1[,.!?\s]*)+", testo, re.I)
    return doppia.group(1) if doppia and testo[doppia.end():].strip(" ,.!?").lower() in ("", doppia.group(1)[:len(testo[doppia.end():].strip(" ,.!?"))].lower()) else testo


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
