"""Voce Qwen3-TTS di Morgana sulla scheda video (gratuita, licenza Apache 2.0, accelerata con faster-qwen3-tts).

Imita una voce da un campione di una decina di secondi: serve anche il testo esatto del campione, che sta in un
file .txt accanto al .wav (senza, si usa solo "l'impronta" della voce: meno fedele, ma niente parole inventate).
Parla mentre genera, una frase alla volta, ognuna con una lunghezza massima: così se il modello "si perde"
l'errore resta breve. Gira nel suo ambiente Python (AppData\\Local\\Morgana\\voce_qwen) e si chiude con Morgana.
"""
import argparse
import io
import json
import os
import queue
import re
import threading
import time
import wave
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from voce_comune import (INTESTAZIONE_WAV_INFINITA, chiamata_di_morgana, codifica_utf8, niente_rallentamenti,
                         normalizza, server_unico, sorveglia_morgana, voce_attiva)

codifica_utf8()
parser = argparse.ArgumentParser()
parser.add_argument("--porta", type=int, default=8767)
parser.add_argument("--genitore", type=int, default=0)
parser.add_argument("--modelli", default="")
parser.add_argument("--riferimento", default="", help="voce da preparare subito")
args = parser.parse_args()
if args.modelli:
    os.environ["HF_HOME"] = args.modelli
os.environ["HF_HUB_OFFLINE"] = "1"  # il modello è già sul PC: niente attese per chiedere a internet

import numpy as np  # noqa: E402
import torch  # noqa: E402

MODELLO = "Qwen/Qwen3-TTS-12Hz-1.7B-Base"


# --- Voce "calda": un tocco di toni bassi in più e di acuti taglienti in meno (come i toni di un buon impianto) ---
def _shelf(tipo: str, f0: float, guadagno_db: float, fs: int = 24000, pendenza: float = 0.8) -> list[float]:
    """Filtro "a scaffale" (ricetta classica RBJ): alza o abbassa tutto sotto (basso) o sopra (alto) una frequenza."""
    import math

    a = 10 ** (guadagno_db / 40)
    w0 = 2 * math.pi * f0 / fs
    c, s = math.cos(w0), math.sin(w0)
    alfa = s / 2 * math.sqrt((a + 1 / a) * (1 / pendenza - 1) + 2)
    r = 2 * math.sqrt(a) * alfa
    if tipo == "basso":
        b = [a * ((a + 1) - (a - 1) * c + r), 2 * a * ((a - 1) - (a + 1) * c), a * ((a + 1) - (a - 1) * c - r)]
        d = [(a + 1) + (a - 1) * c + r, -2 * ((a - 1) + (a + 1) * c), (a + 1) + (a - 1) * c - r]
    else:
        b = [a * ((a + 1) + (a - 1) * c + r), -2 * a * ((a - 1) + (a + 1) * c), a * ((a + 1) + (a - 1) * c - r)]
        d = [(a + 1) - (a - 1) * c + r, 2 * ((a - 1) - (a + 1) * c), (a + 1) - (a - 1) * c - r]
    return [b[0] / d[0], b[1] / d[0], b[2] / d[0], 1.0, d[1] / d[0], d[2] / d[0]]


CALDO = [_shelf("basso", 250, 2.5), _shelf("alto", 5500, -3.0)]


class Calore:
    """Applica il filtro pezzo dopo pezzo, senza "scatti" tra un pezzo e l'altro (ricorda lo stato)."""

    def __init__(self):
        from scipy.signal import sosfilt

        self._filtra = sosfilt
        self._sos = np.array(CALDO)
        self._stato = np.zeros((len(CALDO), 2))

    def __call__(self, onda: np.ndarray) -> np.ndarray:
        uscita, self._stato = self._filtra(self._sos, onda * 0.85, zi=self._stato)
        return np.tanh(uscita * 1.05)  # i picchi si arrotondano invece di "graffiare"


# 12 passi = 1 secondo di audio. I primi pezzi piccoli (la voce parte subito), poi più grandi: ogni pezzo si
# decodifica insieme a quelli già detti, quindi con pezzi grandi la scheda video rifà meno lavoro e resta più margine.
PEZZI_INIZIALI, PASSI_INIZIALI, PASSI_PER_PEZZO = 3, 4, 8
# quanti passi già detti il decodificatore "riascolta" prima di ogni pezzo: con 25 il suono cambiava un po' a ogni
# pezzo (più lontano dalla decodifica tutta intera), con 50 molto meno
CONTESTO = 50
DISSOLVENZA = 480  # 20 millesimi: la fine di un pezzo si fonde con l'inizio del successivo invece di "scattare"
# Lo stesso timbro a ogni frase: un "seme" fisso per la parte casuale della generazione e un po' meno casualità
# del normale (0,9 e 50): con troppa, ogni frase poteva uscire con una voce leggermente diversa
SEME, TEMPERATURA, TOP_K = 1234, 0.8, 40
_modello = None
_pronta = False
_errore = ""
_lock = threading.Lock()  # il modello si carica (o si toglie) una volta sola
_turno = 0  # ogni nuova frase "in diretta" ferma quella prima: conta solo l'ultima risposta di Morgana
_annullate: deque = deque(maxlen=64)  # frasi che Morgana non aspetta più (ha parlato con la voce originale, o è stata zittita)


def scrivi(*parti):
    """Una riga in voce.log, con l'ora: così si ritrova cosa succedeva nel registro di Morgana in quel momento."""
    print(time.strftime("%H:%M:%S"), *parti, flush=True)


def memoria_libera() -> str:
    """Quanta memoria della scheda video resta (con un gioco aperto può finire: la voce allora rallenta molto)."""
    try:
        libera, totale = torch.cuda.mem_get_info()
        return f"{libera / 2**30:.1f} GB liberi su {totale / 2**30:.0f}"
    except Exception:  # noqa: BLE001
        return "memoria non leggibile"


class Precedenza:
    """Un solo lavoro alla volta sulla scheda video. Le risposte "in diretta" (Morgana sta per parlare) passano davanti
    alle frasi intere (/parla, es. le frasi pronte), che si fermano tra una frase e l'altra per lasciar loro il posto."""

    def __init__(self):
        self._condizione = threading.Condition()
        self._occupata = False
        self.dirette_in_attesa = 0

    def prendi(self, diretta: bool) -> float:
        """Aspetta il proprio turno; restituisce quanti secondi ha aspettato."""
        inizio = time.time()
        with self._condizione:
            self.dirette_in_attesa += diretta
            try:
                while self._occupata or (not diretta and self.dirette_in_attesa):
                    self._condizione.wait()
            finally:
                self.dirette_in_attesa -= diretta
            self._occupata = True
        return time.time() - inizio

    def lascia(self):
        with self._condizione:
            self._occupata = False
            self._condizione.notify_all()


_scheda = Precedenza()


def carica():
    global _modello, _errore
    with _lock:
        if _modello is None:
            try:
                from faster_qwen3_tts import FasterQwen3TTS
                from huggingface_hub import snapshot_download

                # la cartella sul PC, non il nome online (transformers altrimenti interroga il sito)
                cartella = snapshot_download(MODELLO, local_files_only=True)
                _modello = FasterQwen3TTS.from_pretrained(cartella, local_files_only=True)
                _modello.warmup()
            except Exception as e:  # noqa: BLE001
                _errore = f"{type(e).__name__}: {e}"
                raise
    return _modello


def testo_del_campione(riferimento: str) -> str:
    file = Path(riferimento).with_suffix(".txt")
    return normalizza(file.read_text(encoding="utf-8").strip()) if file.exists() else ""


# lingue che Qwen3-TTS sa parlare (codice -> nome per il modello): l'italiano è quella di sempre, le altre servono
# all'interprete. La voce resta la stessa (il campione da imitare è lo stesso).
LINGUE = {"it": "Italian", "en": "English", "es": "Spanish", "fr": "French", "de": "German", "pt": "Portuguese",
          "ru": "Russian", "ja": "Japanese", "ko": "Korean", "zh": "Chinese"}


def frasi(testo: str, lingua: str = "it") -> list[str]:
    """La prima frase da sola (così la voce parte subito), le altre a gruppi di circa 160 caratteri:
    generate insieme hanno un'intonazione più sciolta, invece di "ripartire" a ogni punto."""
    pezzi = [f.strip() for f in re.split(r"(?<=[.!?])\s+", normalizza(testo, lingua)) if f.strip()]
    uniti: list[str] = []
    for f in pezzi:
        if uniti and (len(uniti[-1]) < 12  # «Ok!», «Certo!»: troppo corte da sole
                      or (len(uniti) > 1 and len(uniti[-1]) + len(f) < 160)):
            uniti[-1] += " " + f
        else:
            uniti.append(f)
    return uniti


def massimo_passi(frase: str, lingua: str = "it") -> int:
    """In italiano si dicono circa 12-15 caratteri al secondo: oltre il doppio vuol dire che si è persa.
    In cinese, giapponese e coreano ogni carattere è una sillaba o più: ne servono meno al secondo."""
    return int(12 * (len(frase) / (3 if lingua in ("zh", "ja", "ko") else 8) + 1.5))


def pezzi(testo: str, riferimento: str, calda: bool = True, diretta: bool = False, lingua: str = "it",
          ident: str = ""):
    """Audio a pezzetti (PCM 16 bit, 24 kHz) mentre viene generato, una frase dopo l'altra.
    `diretta`: una risposta da dire subito; se ne arriva una più nuova, questa si ferma e le lascia il posto.
    `lingua`: codice della lingua (vedi LINGUE); senza, italiano.
    `ident`: il nome della richiesta, per poterla annullare (/ferma) se Morgana non la aspetta più."""
    global _turno
    if not riferimento:
        raise ValueError("Qwen ha bisogno di un campione della voce da imitare")
    if diretta:  # prima di tutto (anche di aspettare la scheda video): la frase vecchia deve saperlo subito
        _turno += 1
    mio = _turno
    voce_attiva(True)  # 3D, video e musica si fermano tra un blocco e l'altro finché la voce non ha finito
    try:
        yield from _genera(testo, riferimento, calda, diretta, lingua, mio, ident)
    finally:
        # NB: la memoria «di scorta» (1,4 GB) la voce se la tiene apposta: restituita, la prendeva il video e la frase
        # dopo andava a 0,2x invece di 0,5x (prova)
        voce_attiva(False)


def decodifica_morbida(blocchi, decodifica, rif=None, contesto: int = CONTESTO, sfuma: int = DISSOLVENZA,
                       iniziali: int = PEZZI_INIZIALI, passi_iniziali: int = PASSI_INIZIALI, passi: int = PASSI_PER_PEZZO):
    """Dai codici della voce (blocchi di pochi passi, mentre vengono generati) al suono, a pezzi.

    Ogni pezzo si decodifica insieme agli ultimi `contesto` passi già detti: all'inizio sono la fine del campione della
    voce (`rif`), come se la frase lo continuasse; il campione intero rifatto a ogni pezzo costava il doppio del lavoro.
    Gli ultimi `sfuma` campioni di ogni pezzo restano da parte e si fondono con la versione che ne dà il pezzo
    successivo: niente gradini tra un pezzo e l'altro.
    `decodifica(codici)` riceve un tensore (passi, 16) e rende l'onda (numpy)."""
    codici, fatti, pezzi_fatti = None, 0, 0
    coda = np.zeros(0, np.float32)

    def suono(fino: int):
        nonlocal fatti, coda, pezzi_fatti
        inizio_finestra = max(0, fatti - contesto)
        finestra, prima = codici[inizio_finestra:fino], fatti - inizio_finestra
        onda = np.asarray(decodifica(finestra), dtype=np.float32).reshape(-1)
        taglio = int(round(prima * len(onda) / finestra.shape[0]))
        nuovo = onda[taglio:]
        uscita = []
        if len(coda):
            k = min(len(coda), taglio)  # gli stessi campioni, rifatti da questa decodifica con più "futuro"
            if k:
                peso = np.linspace(0, 1, k + 2, dtype=np.float32)[1:-1]
                uscita += [coda[:len(coda) - k], coda[len(coda) - k:] * (1 - peso) + onda[taglio - k:taglio] * peso]
            else:
                uscita.append(coda)
        tieni = min(sfuma, len(nuovo))
        uscita.append(nuovo[:len(nuovo) - tieni])
        coda = nuovo[len(nuovo) - tieni:]
        fatti, pezzi_fatti = fino, pezzi_fatti + 1
        return np.concatenate(uscita)

    for blocco in blocchi:
        if codici is None:
            codici = blocco if rif is None else torch.cat([rif[-contesto:].to(blocco.device), blocco])
            fatti = codici.shape[0] - blocco.shape[0]
        else:
            codici = torch.cat([codici, blocco])
        voluti = passi_iniziali if pezzi_fatti < iniziali else passi
        if codici.shape[0] - fatti >= voluti:
            yield suono(codici.shape[0])
    if codici is not None and codici.shape[0] > fatti:
        yield suono(codici.shape[0])
    if len(coda):
        yield coda


_morbida = True  # se la libreria cambia e la decodifica a pezzi non si può fare, si usa la sua


@torch.inference_mode()
def _flusso(modello, frase: str, lingua: str, riferimento: str, testo_rif: str, tempi: dict | None = None,
            fermata=None):
    """Il suono di una frase a pezzi (onde a 24 kHz) mentre viene generata. In `tempi` (se c'è) i secondi passati a
    generare i codici della voce ("modello") e a trasformarli in suono ("suono"). `fermata()`: vero se nessuno la
    aspetta più (si smette subito, anche a metà frase, e la scheda video si libera)."""
    global _morbida
    tempi = tempi if tempi is not None else {}
    # altre lingue (interprete): solo l'impronta della voce. Con il campione italiano intero la voce "continua"
    # il campione e parla inglese o spagnolo con l'accento italiano; così è la stessa voce (somiglianza
    # 0,80-0,86 contro 0,79-0,90) con una pronuncia molto più naturale
    straniera = lingua != "it"
    comuni = dict(text=frase, language=LINGUE.get(lingua, "Italian"), ref_audio=riferimento,
                  ref_text="" if straniera else testo_rif, xvec_only=straniera or not testo_rif)
    scelte = dict(max_new_tokens=massimo_passi(frase, lingua), min_new_tokens=2, temperature=TEMPERATURA, top_k=TOP_K,
                  top_p=1.0, do_sample=True, repetition_penalty=1.05)
    if _morbida:
        try:
            from faster_qwen3_tts.streaming import fast_generate_streaming

            m, talker, config, tie, tam, tth, tpe, rif = modello._prepare_generation(**comuni, non_streaming_mode=False)
            blocchi = fast_generate_streaming(
                talker=talker, talker_input_embeds=tie, attention_mask=tam, trailing_text_hiddens=tth, tts_pad_embed=tpe,
                config=config, predictor_graph=modello.predictor_graph, talker_graph=modello.talker_graph,
                chunk_size=PASSI_INIZIALI, **scelte)
        except (AttributeError, ImportError, TypeError, ValueError) as e:
            scrivi("decodifica a pezzi non disponibile, uso quella della libreria:", e)
            _morbida = False
        else:
            tokenizzatore = m.speech_tokenizer

            def decodifica(codici):
                inizio = time.time()
                lista, _ = tokenizzatore.decode({"audio_codes": codici.unsqueeze(0)})
                onda = lista[0]
                onda = onda.flatten().float().cpu().numpy() if hasattr(onda, "cpu") else np.asarray(onda).reshape(-1)
                tempi["suono"] = tempi.get("suono", 0.0) + time.time() - inizio
                return onda

            def codici_con_tempi():
                for blocco, t in blocchi:
                    tempi["modello"] = tempi.get("modello", 0.0) + (t.get("prefill_ms", 0) + t.get("decode_ms", 0)) / 1000
                    if fermata and fermata():
                        return
                    yield blocco

            try:
                yield from decodifica_morbida(codici_con_tempi(), decodifica, rif)
            finally:
                blocchi.close()  # la scheda video si libera subito anche se ci si ferma a metà
            return
    generazione = modello.generate_voice_clone_streaming(**comuni, chunk_size=PASSI_INIZIALI, **scelte)
    try:
        for audio, sr, _ in generazione:
            onda = np.asarray(audio, dtype=np.float32).reshape(-1)
            if sr != 24000:  # non dovrebbe succedere: il modello lavora a 24 kHz
                onda = np.interp(np.arange(0, len(onda), sr / 24000), np.arange(len(onda)), onda)
            yield onda
    finally:
        generazione.close()


def _genera(testo: str, riferimento: str, calda: bool, diretta: bool, lingua: str, mio: int, ident: str = ""):
    modello = _modello or carica()
    testo_rif = testo_del_campione(riferimento)
    calore = Calore() if calda else None

    def superata() -> bool:  # è arrivata una risposta più nuova
        return diretta and mio != _turno

    def fermata() -> bool:
        return superata() or (bool(ident) and ident in _annullate)

    # chi ascolta suona ogni pezzo appena arriva: se il pezzo dopo arriva quando il precedente è già finito, la voce
    # resta muta per un attimo. Qui si conta quante volte e per quanto (finisce in voce.log)
    partenza, suono_fino, buchi, muto = None, 0.0, 0, 0.0
    attesa = _scheda.prendi(diretta)
    presa = True
    if attesa > 0.5:
        scrivi(f"aspettato {attesa:.1f}s prima di cominciare: la scheda video stava già parlando")
    try:
        for frase in frasi(testo, lingua):
            if fermata():
                scrivi("frase interrotta: ne è arrivata una più nuova" if superata()
                       else "frase lasciata perdere: Morgana non la aspetta più")
                break
            if not diretta and _scheda.dirette_in_attesa:  # una risposta in diretta passa davanti
                _scheda.lascia()
                presa = False
                attesa = _scheda.prendi(False)
                presa = True
                scrivi(f"frase intera ferma {attesa:.1f}s per lasciar parlare una risposta in diretta")
            inizio, secondi, attesa_max, ultimo, tempi = time.time(), 0.0, 0.0, None, {}
            torch.manual_seed(SEME)
            flusso = _flusso(modello, frase, lingua, riferimento, testo_rif, tempi, fermata)
            try:
                for onda in flusso:
                    if fermata():
                        break  # la frase dopo controlla e si ferma
                    if not len(onda):
                        continue
                    if calore:
                        onda = calore(onda)
                    adesso = time.time()
                    if ultimo is None:
                        lenta = adesso - inizio > 2  # di solito meno di un secondo
                        scrivi(f"primo pezzo dopo {adesso - inizio:.2f}s: {frase[:60]}"
                               + (f" (scheda video: {memoria_libera()})" if lenta else ""))
                    else:
                        attesa_max = max(attesa_max, adesso - ultimo)
                    ultimo = adesso
                    if partenza is None:
                        partenza = adesso
                    elif adesso - partenza > suono_fino + 0.05:  # il pezzo prima era già finito di suonare
                        buchi, muto = buchi + 1, muto + adesso - partenza - suono_fino
                        partenza = adesso - suono_fino
                    durata = len(onda) / 24000
                    secondi += durata
                    suono_fino += durata
                    yield (onda.clip(-1, 1) * 32767).astype(np.int16).tobytes()
            finally:
                flusso.close()
            lavoro = time.time() - inizio
            if secondi:
                dettaglio = (f" (codici {tempi['modello']:.1f}s, suono {tempi['suono']:.1f}s)"
                             if "modello" in tempi and "suono" in tempi else "")
                piano = f", scheda video: {memoria_libera()}" if lavoro > secondi else ""  # più lenta della voce
                scrivi(f"  {secondi:.1f}s di voce in {lavoro:.1f}s ({secondi / max(lavoro, 0.01):.1f}x){dettaglio}, "
                       f"attesa massima tra due pezzi {attesa_max:.2f}s{piano}")
    finally:
        if presa:
            _scheda.lascia()
    if buchi:
        scrivi(f"  ATTENZIONE: la voce sarebbe rimasta muta {buchi} volte ({muto:.1f}s in tutto): la scheda video "
               "non stava al passo")


def wav(testo: str, riferimento: str, calda: bool = True, lingua: str = "it") -> bytes:
    dati = b"".join(pezzi(testo, riferimento, calda, lingua=lingua))
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(dati)
    return buffer.getvalue()


_preparate: set[str] = set()


def libera():
    """Toglie il modello dalla scheda video (dopo si ricarica con /prepara-voce, circa 10 secondi)."""
    global _modello, _pronta
    import gc

    _scheda.prendi(True)  # se sta parlando, finisce prima la frase
    try:
        with _lock:
            _modello, _pronta = None, False
            _preparate.clear()
            gc.collect()
            torch.cuda.empty_cache()
    finally:
        _scheda.lascia()
    scrivi("voce Qwen messa da parte per le immagini")


def esci():
    """Si spegne del tutto (una partita: la scheda video e la memoria tornano al gioco). Morgana la riaccende dopo."""
    _scheda.prendi(True)  # se sta parlando, finisce prima la frase
    scrivi("voce Qwen spenta: la scheda video è del gioco")
    os._exit(0)


def prepara(riferimento: str = ""):
    """Carica il modello e "scalda" la voce scelta: dopo, ogni frase parte in pochi decimi di secondo."""
    global _pronta, _errore
    if _pronta and (not riferimento or riferimento in _preparate):
        return  # già fatto: rifarlo terrebbe occupata la scheda video per niente
    try:
        carica()
        if riferimento:
            _preparate.add(riferimento)
            wav("Eccomi, sono pronta.", riferimento)
        _pronta = True
        scrivi("voce Qwen pronta")
    except Exception as e:  # noqa: BLE001
        _errore = _errore or f"{type(e).__name__}: {e}"
        scrivi("voce Qwen non disponibile:", _errore)


class Gestore(BaseHTTPRequestHandler):
    # se chi ascoltava smette di leggere senza chiudere, dopo 15 secondi si lascia perdere: la scheda video
    # non deve restare occupata da una frase che nessuno sentirà
    timeout = 15

    def _rispondi(self, codice: int, corpo: bytes, tipo: str):
        self.send_response(codice)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        if not chiamata_di_morgana(self.headers):
            self._rispondi(403, b"", "text/plain")
            return
        try:
            if self.path == "/stato":
                stato = {"pronta": _pronta, "errore": _errore, "gpu": torch.cuda.is_available(), "motore": "qwen"}
                self._rispondi(200, json.dumps(stato).encode(), "application/json")
            else:
                self._rispondi(404, b"", "text/plain")
        except (BrokenPipeError, ConnectionError):
            pass  # Morgana ha smesso di aspettare la risposta (es. mentre il modello si caricava)

    def do_POST(self):
        if not chiamata_di_morgana(self.headers):
            self.close_connection = True
            self._rispondi(403, b"", "text/plain")
            return
        try:
            richiesta = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            testo, riferimento = richiesta.get("testo", ""), richiesta.get("riferimento", "")
            calda = bool(richiesta.get("calda", True))
            lingua = richiesta.get("lingua") or "it"  # solo l'interprete la manda: di solito italiano
            if self.path == "/parla":
                self._rispondi(200, wav(testo, riferimento, calda, lingua), "audio/wav")
            elif self.path == "/parla-diretta":
                ident = str(richiesta.get("id") or "")[:40]
                generatore = pezzi(testo, riferimento, calda, diretta=True, lingua=lingua, ident=ident)
                primo = next(generatore, b"")  # se qualcosa va storto, meglio un errore prima di iniziare
                # la scheda video genera in un filo suo, l'invio avviene qui: se chi ascolta smette di leggere,
                # l'invio resta fermo ma la generazione no, e una risposta più nuova può partire subito
                coda: queue.Queue = queue.Queue()
                fermo = threading.Event()

                def produci():
                    try:
                        for pezzo in generatore:
                            if fermo.is_set():
                                break
                            coda.put(pezzo)
                    except Exception as e:  # noqa: BLE001
                        scrivi("voce interrotta:", e)
                    finally:
                        generatore.close()
                        coda.put(None)

                threading.Thread(target=produci, daemon=True).start()
                try:
                    self.send_response(200)
                    self.send_header("Content-Type", "audio/wav")
                    self.end_headers()
                    self.wfile.write(INTESTAZIONE_WAV_INFINITA + primo)
                    self.wfile.flush()
                    while (pezzo := coda.get()) is not None:
                        self.wfile.write(pezzo)
                        self.wfile.flush()
                finally:
                    fermo.set()  # anche se Morgana smette di ascoltare: la scheda video si libera subito
            elif self.path == "/ferma":
                # Morgana non aspetta più quella frase (ha già parlato con la voce originale, o l'hanno zittita): se
                # aspetta il suo turno non comincia nemmeno, se è a metà si ferma al prossimo pezzo
                if richiesta.get("id"):
                    _annullate.append(str(richiesta["id"])[:40])
                self._rispondi(200, b"{}", "application/json")
            elif self.path == "/libera":  # le immagini hanno bisogno della scheda video: Qwen si fa da parte
                libera()
                self._rispondi(200, b"{}", "application/json")
            elif self.path == "/esci":
                self._rispondi(200, b"{}", "application/json")
                threading.Thread(target=esci, daemon=True).start()
            elif self.path == "/prepara-voce":
                threading.Thread(target=prepara, args=(riferimento,), daemon=True).start()
                self._rispondi(200, b"{}", "application/json")
            else:
                self._rispondi(404, b"", "text/plain")
        except (BrokenPipeError, ConnectionError):
            pass  # Morgana ha smesso di ascoltare (es. l'utente l'ha interrotta)
        except Exception as e:  # noqa: BLE001
            try:
                self._rispondi(500, str(e).encode("utf-8", "replace"), "text/plain; charset=utf-8")
            except Exception:  # noqa: BLE001
                pass

    def log_message(self, *_):
        pass


class Server(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        import sys

        if isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionError)):
            return  # chi chiedeva ha chiuso prima della risposta: niente da segnalare
        super().handle_error(request, client_address)


if __name__ == "__main__":
    niente_rallentamenti()
    if args.genitore:
        threading.Thread(target=sorveglia_morgana, args=(args.genitore,), daemon=True).start()
    server = server_unico(Server, args.porta, Gestore)
    threading.Thread(target=prepara, args=(args.riferimento,), daemon=True).start()
    server.serve_forever()
