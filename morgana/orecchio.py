"""L'orecchio di Morgana: ascolta il microfono direttamente dal PC, anche con la finestra chiusa.

Le frasi vengono riconosciute dal rilevatore di voce (webrtcvad, ignora i rumori). Sul PC si controlla se c'è
il nome «Morgana» (es. «Apriti Morgana, che tempo fa?»): solo allora la frase viene trascritta online e Morgana
risponde, aprendo la finestra se era nascosta. Mentre Morgana parla ascolta solo le frasi brevi, segnate come
«durante il parlato»: servono per «stop», per «Morgana» con un comando nuovo o per una richiesta dell'utente detta
sopra di lei (vedi main._interruzione), che la interrompono; il resto è la sua voce che torna dalle casse e si butta.

Con il microfono nella stanza la sua voce rientra dalle casse, a un volume più o meno costante: se mentre parla arriva
una voce molto più forte della sua eco (qualcuno vicino al microfono che le parla sopra), la frase ricomincia da lì,
la sua voce si abbassa subito (quando_sopra) e la frase finisce quando quella voce tace.
"""
import asyncio
import collections
import logging
import queue
import threading
import time

import numpy as np

log = logging.getLogger("morgana.orecchio")
FREQUENZA = 16000
BLOCCO = 480  # 30 millisecondi
DURANTE_MASSIMO = 4.5  # secondi: mentre Morgana parla, le frasi più lunghe sono la sua voce che torna dalle casse
SOPRA_RAPPORTO = 3.0   # una voce tante volte più forte della sua eco: qualcuno le sta parlando sopra
SOPRA_MASSIMO = 8.0    # secondi: quanto può durare una richiesta detta sopra di lei
ANTICIPO = 12          # blocchi di silenzio (0,36 s): con le mani occupate i comandi brevi si guardano già qui
ECO_PRONTA = 30        # blocchi di voce (circa un secondo) per sapere quanto forte rientra la sua voce


def livello(dati: bytes) -> float:
    """Il volume di un blocco (RMS, da 0 a 1)."""
    campioni = np.frombuffer(dati, dtype=np.int16).astype(np.float32)
    return float(np.sqrt(np.mean(campioni * campioni))) / 32768 if len(campioni) else 0.0


class Eco:
    """Quanto forte rientra la voce di Morgana nel microfono mentre parla, per riconoscere chi le parla sopra."""

    def __init__(self):
        self.livello, self.blocchi = 0.0, 0
        self.recenti: collections.deque = collections.deque(maxlen=8)  # gli ultimi 240 ms
        self.picco = 0.0  # il rapporto più alto sentito in questa risposta (per il registro)

    def azzera(self):
        self.livello, self.blocchi, self.picco = 0.0, 0, 0.0
        self.recenti.clear()

    def pronta(self) -> bool:
        return self.blocchi >= ECO_PRONTA and self.livello > 0.002

    def ascolta(self, volume: float, parlato: bool, impara: bool) -> bool:
        """True se gli ultimi 240 ms sono una voce molto più forte della sua eco (vedi SOPRA_RAPPORTO)."""
        self.recenti.append((volume, parlato))
        if not parlato:
            return False
        if self.pronta():
            media = sum(v for v, _ in self.recenti) / len(self.recenti)
            rapporto = media / self.livello
            self.picco = max(self.picco, rapporto)
            if (len(self.recenti) == self.recenti.maxlen and sum(p for _, p in self.recenti) >= 6
                    and rapporto >= SOPRA_RAPPORTO):
                return True
        # la media della sua voce dalle casse (circa l'ultimo secondo); una voce già molto più forte non conta, se no
        # chi le parla sopra alzerebbe la misura proprio mentre comincia a parlare
        if impara and (not self.pronta() or volume < self.livello * SOPRA_RAPPORTO * 0.6):
            self.livello = volume if not self.blocchi else self.livello * 0.97 + volume * 0.03
            self.blocchi += 1
        return False


VIRTUALI = ("vb-audio", "cable output", "cable input", "voicemeeter", "virtual", "steam streaming")  # non microfoni
SENZA_MICROFONO = "Al PC non è collegato nessun microfono"


def virtuale(nome: str, tutti=()) -> bool:
    """Un cavo audio o un microfono di programma. Certi elenchi di Windows tagliano i nomi a 31 lettere: si guarda anche
    il nome intero, se c'è tra `tutti`."""
    interi = [nome] + [t for t in tutti if len(nome) >= 30 and t.startswith(nome)]
    return any(v in n.lower() for v in VIRTUALI for n in interi)


def ingressi() -> tuple[str, ...]:
    """I microfoni che Windows vede in questo momento (la libreria audio conserva l'elenco di quando è partita)."""
    import ctypes
    from ctypes import wintypes as w

    class Dati(ctypes.Structure):
        _fields_ = [("mid", w.WORD), ("pid", w.WORD), ("versione", w.UINT), ("nome", w.WCHAR * 32),
                    ("formati", w.DWORD), ("canali", w.WORD), ("riservato", w.WORD)]

    try:
        mm, nomi = ctypes.WinDLL("winmm"), []
        mm.waveInGetDevCapsW.argtypes = [ctypes.c_size_t, ctypes.POINTER(Dati), w.UINT]
        for i in range(mm.waveInGetNumDevs()):
            d = Dati()
            if mm.waveInGetDevCapsW(i, ctypes.byref(d), ctypes.sizeof(d)) == 0:
                nomi.append(d.nome)
        return tuple(nomi)
    except (OSError, AttributeError, ValueError):
        return ()


def microfono_vero() -> int | None:
    """Il microfono vero: quello predefinito di Windows, a meno che sia un cavo audio virtuale (installando VB-CABLE
    Windows mette «CABLE Output» come predefinito: Morgana ascolterebbe il silenzio). None = il predefinito va bene."""
    import sounddevice as sd

    predefinito = sd.query_devices(sd.default.device[0])
    nomi = [d["name"] for d in sd.query_devices()]
    if not virtuale(predefinito["name"], nomi):
        return None
    mme = sd.query_hostapis(predefinito["hostapi"])
    for i, d in enumerate(sd.query_devices()):  # lo stesso tipo di driver del predefinito, il primo microfono vero
        if (d["max_input_channels"] > 0 and d["hostapi"] == predefinito["hostapi"]
                and not virtuale(d["name"], nomi) and "mapper" not in d["name"].lower()
                and "mappatore" not in d["name"].lower()):
            log.info("Il microfono predefinito è un cavo virtuale (%s): uso %s (%s)", predefinito["name"], d["name"],
                     mme["name"])
            return i
    return None


class Orecchio:
    def __init__(self):
        self.attivo = True              # si spegne col pulsante «Ascolto continuo» o dall'icona vicino all'orologio
        self.parla_fino = 0.0           # Morgana sta parlando: niente ascolto
        self.conversazione_fino = 0.0   # dopo una risposta si può parlare senza ripetere il nome
        self.conversazione_breve = False  # dopo un comando di musica: la conversazione (e la musica bassa) finisce subito
        self.occupata_fino = 0.0        # sta elaborando una richiesta: la musica resta bassa
        self.abbassata_fino = 0.0       # qualcuno le parla sopra: la sua voce è bassa (la sua eco non si misura)
        self.quando_sopra = None        # lo imposta main: abbassa subito la sua voce (si chiama nel ciclo asyncio)
        self.mani = lambda: ""          # lo imposta main: le mani comandano un modello (voce_mani.dove)
        self._numero = 0                # la frase in corso: chi la riceve sa se è la stessa già ubbidita in anticipo
        self.microfono = ""
        self.finto = False              # l'unico microfono è di un programma (Steam, un cavo virtuale)…
        self.suono_da = 0.0             # …e l'ultima volta che da lì è arrivato un suono vero
        self._coda: asyncio.Queue | None = None
        self._loop = None

    def sente(self) -> bool:
        """C'è un microfono da cui arriva davvero qualcosa."""
        return bool(self.microfono) and (not self.finto or time.time() - self.suono_da < 60)

    def in_conversazione(self) -> bool:
        return time.time() < self.conversazione_fino

    def abbassata(self) -> bool:
        return time.time() < self.abbassata_fino

    def avvia(self, loop: asyncio.AbstractEventLoop) -> asyncio.Queue:
        self._loop = loop
        self._coda = asyncio.Queue()
        threading.Thread(target=self._cattura, daemon=True, name="orecchio").start()
        return self._coda

    def _cattura(self):
        import sounddevice as sd
        import webrtcvad

        vad = webrtcvad.Vad(2)
        arrivi: queue.Queue = queue.Queue()
        prima, detto = None, ""
        while True:
            try:
                visti = ingressi()
                if prima is not None and visti != prima:  # collegato o staccato qualcosa: la libreria audio rifà l'elenco
                    sd._terminate()
                    sd._initialize()
                prima = visti
                dispositivo = microfono_vero()
                with sd.RawInputStream(samplerate=FREQUENZA, channels=1, dtype="int16", blocksize=BLOCCO,
                                       device=dispositivo, callback=lambda dati, *_: arrivi.put(bytes(dati))):
                    self.microfono = sd.query_devices(dispositivo if dispositivo is not None else sd.default.device[0])["name"]
                    self.finto = virtuale(self.microfono, [d["name"] for d in sd.query_devices()])
                    log.info("Microfono del PC in ascolto: %s%s", self.microfono,
                             " (non è un microfono vero: appena ne colleghi uno lo uso)" if self.finto else "")
                    detto = ""
                    self._ascolta(arrivi, vad, visti)
            except Exception as e:
                if str(e) != detto:  # una riga sola, finché il motivo resta quello
                    log.warning("Microfono non disponibile (%s): riprovo ogni 5 secondi", e)
                detto, self.microfono, self.finto = str(e), "", False
                if ingressi() == prima:
                    prima = ()  # lo stesso elenco, ma non va: la prossima volta si ricomincia da capo
                time.sleep(5)

    def _manda(self, frase: list[bytes], durante):
        audio = np.frombuffer(b"".join(frase), dtype=np.int16).astype(np.float32) / 32768
        self._loop.call_soon_threadsafe(self._coda.put_nowait, (audio, durante, self._numero))

    def _ascolta(self, arrivi: queue.Queue, vad, visti: tuple = ()):
        """Finché il microfono dà suono. Torna quando conviene riaprirlo: collegato uno nuovo, o staccato questo."""
        prima = collections.deque(maxlen=12)  # 0,36 s prima dell'inizio: la prima sillaba non si perde
        ultimi = collections.deque(maxlen=10)  # 0,3 s: l'inizio di chi le parla sopra
        frase: list[bytes] = []
        registrando, parlato_di_fila, silenzio, durante = False, 0, 0, False
        sopra, sotto = False, 0  # una richiesta detta sopra di lei; blocchi di fila più bassi della sua eco
        eco, parlava = Eco(), False
        blocchi = 0
        while True:
            try:
                dati = arrivi.get(timeout=4)
            except queue.Empty:
                raise OSError("il microfono non manda più niente, forse è stato staccato") from None
            blocchi += 1
            if self.finto:
                if livello(dati) > 0.0004:  # il microfono finto dà silenzio puro, finché nessun programma ci parla
                    self.suono_da = time.time()
                if blocchi % 130 == 0 and ingressi() != visti:  # circa ogni 4 secondi: ne è arrivato uno vero?
                    return
            if not self.attivo and not self.mani():  # spento: solo i comandi del modello, finché le mani lavorano
                registrando, frase, parlato_di_fila, sopra = False, [], 0, False
                prima.clear()
                continue
            try:
                parlato = vad.is_speech(dati, FREQUENZA)
            except Exception:
                continue
            ultimi.append(dati)
            volume = livello(dati)
            parla = time.time() < self.parla_fino
            if parla and not parlava:
                eco.azzera()  # una risposta nuova: la sua eco si rimisura (il volume può essere cambiato)
            elif parlava and not parla and eco.picco >= 2:
                log.info("Mentre parlavo: la mia voce rientrava a %.3f, un'altra voce fino a %.1f volte più forte",
                         eco.livello, eco.picco)
            parlava = parla
            if parla and not sopra and self.abbassata():
                eco.recenti.clear()  # con la sua voce bassa non si misura niente (e poi si riparte da zero)
            elif parla and not sopra and eco.ascolta(volume, parlato, impara=True):
                # qualcuno le parla sopra: la frase ricomincia da qui e la sua voce si abbassa subito
                log.info("Una voce più forte della mia mentre parlo (%.1f volte la mia eco): abbasso e ascolto",
                         eco.picco)
                sopra, sotto, silenzio, registrando, durante, frase = True, 0, 0, True, True, list(ultimi)
                self._numero += 1
                self.abbassata_fino = time.time() + 10
                if self.quando_sopra:
                    self._loop.call_soon_threadsafe(self.quando_sopra)
                continue
            if sopra:
                frase.append(dati)
                silenzio = 0 if parlato else silenzio + 1
                sotto = sotto + 1 if volume < eco.livello else 0  # sotto la sua eco (ormai abbassata): ha finito
                durata = len(frase) * 0.03
                if silenzio >= 22 or sotto >= 20 or durata > SOPRA_MASSIMO:
                    if durata - max(silenzio, sotto) * 0.03 > 0.45:
                        self._manda(frase, "sopra")
                    sopra, registrando, parlato_di_fila, frase = False, False, 0, []
                    prima.clear()
                continue
            if not registrando:
                prima.append(dati)
                parlato_di_fila = parlato_di_fila + 1 if parlato else 0
                if parlato_di_fila >= 3:  # 90 ms di voce: inizia una frase
                    registrando, frase, silenzio = True, list(prima), 0
                    self._numero += 1
                    durante = time.time() < self.parla_fino  # Morgana sta parlando: vale solo se la interrompe
                continue
            frase.append(dati)
            silenzio = 0 if parlato else silenzio + 1
            durata = len(frase) * 0.03
            if durante and durata > DURANTE_MASSIMO:  # lunga: è la sua voce dalle casse, non una richiesta
                registrando, parlato_di_fila, frase = False, 0, []
                prima.clear()
                continue
            if silenzio == ANTICIPO and 0.72 < durata < 5 and self.mani():
                self._manda(frase, "mani")  # una prima occhiata: se è un comando si ubbidisce subito, se no si continua
            if silenzio >= 22 or durata > 15:  # 0,66 s di silenzio = fine della frase
                registrando, parlato_di_fila = False, 0
                if durata - silenzio * 0.03 > (0.25 if durante else 0.45):  # «stop» è una parola sola
                    self._manda(frase, durante)
                frase = []
                prima.clear()


orecchio = Orecchio()
