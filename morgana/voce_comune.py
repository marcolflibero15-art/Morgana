"""Pezzi in comune ai programmi della scheda video (la voce Qwen3-TTS e quello di immagini, video e 3D).

Girano nei loro ambienti Python separati: qui solo librerie standard (più num2words, caricato quando serve).
"""
import ctypes
import os
import re
import sys
import threading
import time


def codifica_utf8():
    """Le librerie a volte scrivono messaggi con emoji: con la codifica di Windows andrebbero in errore."""
    for nome in ("stdout", "stderr"):
        flusso = getattr(sys, nome)
        if flusso is None:
            setattr(sys, nome, open(os.devnull, "w", encoding="utf-8"))
        else:
            try:
                flusso.reconfigure(encoding="utf-8", errors="replace")
            except Exception:  # noqa: BLE001
                pass


# --- Testo "pronunciabile" in italiano -------------------------------------------------
# Numeri, simboli e sigle i modelli tendono a leggerli all'inglese: li scriviamo in parole italiane.
SIGLE = {"km/h": "chilometri orari", "km": "chilometri", "PC": "pi ci", "CPU": "ci pi u", "GPU": "gi pi u",
         "RAM": "ram", "USB": "u esse bi", "GB": "giga", "MB": "mega", "AI": "intelligenza artificiale",
         "IA": "intelligenza artificiale", "OK": "okay", "Ok": "okay", "ok": "okay", "TV": "tivù", "WiFi": "uaifai",
         "Wi-Fi": "uaifai", "PDF": "pi di effe", "SMS": "esse emme esse", "WhatsApp": "uotsap", "YouTube": "iutùb", "kg": "chili", "cm": "centimetri",
         "mm": "millimetri",
         # gli altri nomi stranieri la voce li dice già bene scritti come sono (prova con la trascrizione: riscritti
         # «all'italiana» Excel, Microsoft o download venivano peggio); questi due invece no
         "Tailscale": "tèilschèil", "Word": "Uord"}
# parole italiane con l'accento spesso sbagliato (sdrucciole): l'accento scritto lo mette al posto giusto
SDRUCCIOLE = {"medico": "mèdico", "medici": "mèdici", "domenica": "doménica"}


# --- Il dizionario della pronuncia insegnato dall'utente (morgana/pronuncia.py lo scrive) ---------------
FILE_PRONUNCIA = os.path.join(os.environ.get("LOCALAPPDATA", "."), "Morgana", "pronuncia.json")
_lessico: dict = {"quando": -1.0, "voce": {}, "regola": None}


def _lessico_voce():
    """(parole, regola) del dizionario, riletto solo quando il file cambia. Le parole insegnate valgono più di quelle
    scritte qui sopra."""
    try:
        quando = os.path.getmtime(FILE_PRONUNCIA)
    except OSError:
        quando = 0.0
    if quando != _lessico["quando"]:
        voce = dict(SDRUCCIOLE)
        if quando:
            try:
                import json

                with open(FILE_PRONUNCIA, encoding="utf-8") as f:
                    voce.update({str(k).lower(): str(v) for k, v in (json.load(f).get("voce") or {}).items()})
            except (OSError, ValueError, AttributeError):
                pass
        chiavi = sorted(voce, key=len, reverse=True)
        regola = re.compile(r"(?<!\w)(" + "|".join(re.escape(k).replace(r"\ ", r"\s+") for k in chiavi) + r")(?!\w)",
                            re.I) if chiavi else None
        _lessico.update(quando=quando, voce=voce, regola=regola)
    return _lessico["voce"], _lessico["regola"]


def _senza_accenti(parola: str) -> str:
    import unicodedata

    return "".join(c for c in unicodedata.normalize("NFD", parola) if unicodedata.category(c) != "Mn")


def applica_lessico(testo: str) -> str:
    voce, regola = _lessico_voce()
    if not regola:
        return testo
    return regola.sub(lambda m: voce.get(" ".join(_senza_accenti(m.group(0)).lower().split()), m.group(0)), testo)


def _in_parole(n: int) -> str:
    from num2words import num2words

    return num2words(n, lang="it")


def _numero(m) -> str:
    testo = m.group(0)
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", testo):  # 3.000 = tremila
        return _in_parole(int(testo.replace(".", "")))
    parti = re.split(r"[.,]", testo, maxsplit=1)
    if len(parti) == 1:
        return _in_parole(int(testo))
    intero, decimali = parti
    if decimali.startswith("0") or len(decimali) > 2:
        dopo = " ".join(_in_parole(int(c)) for c in decimali)
    else:
        dopo = _in_parole(int(decimali))
    return f"{_in_parole(int(intero))} virgola {dopo}"


def _normalizza_estera(testo: str, lingua: str) -> str:
    """Altre lingue (interprete): niente sigle né parole italiane; i numeri interi in parole nella loro lingua, se
    num2words la conosce (altrimenti restano cifre e il modello le legge da sé)."""
    def intero(m) -> str:
        try:
            from num2words import num2words

            return num2words(int(m.group(0)), lang=lingua)
        except Exception:  # noqa: BLE001
            return m.group(0)

    testo = testo.replace("…", ".")
    testo = re.sub(r"[«»\"“”*_#]", "", testo)
    testo = re.sub(r"(?<![\d.,:])\d{1,9}(?![\d.,:])", intero, testo)
    testo = re.sub(r"\s+", " ", testo).strip()
    if testo and testo[-1] not in ".!?。！？":
        testo += "."
    return testo


def normalizza(testo: str, lingua: str = "it") -> str:
    """`lingua`: codice della lingua in cui va detto (es. "en" per l'interprete); senza, l'italiano di sempre."""
    if lingua and lingua != "it":
        return _normalizza_estera(testo, lingua)
    testo = re.sub(r"\b(\d{1,2}):(\d{2})\b", lambda m: _in_parole(int(m.group(1))) + (
        "" if m.group(2) == "00" else " e " + _in_parole(int(m.group(2)))), testo)
    testo = re.sub(r"\s*°\s*C\b", " gradi", testo).replace("°", " gradi")
    testo = testo.replace("%", " per cento").replace("€", " euro").replace("&", " e ").replace("…", ".")
    testo = re.sub(r"[«»\"“”*_#]", "", testo)
    testo = applica_lessico(testo)
    for sigla, parola in SIGLE.items():
        testo = re.sub(rf"(?<!\w){re.escape(sigla)}(?!\w)", parola, testo)
    testo = re.sub(r"\d+(?:[.,]\d+)*", _numero, testo)
    testo = re.sub(r"\s+", " ", testo).strip()
    if testo and testo[-1] not in ".!?":
        testo += "."  # senza punto finale il modello tende a "continuare a parlare" a vuoto
    return testo


# Audio "in diretta": l'intestazione WAV va mandata subito, prima di sapere quanto sarà lungo (24 kHz, mono, 16 bit)
INTESTAZIONE_WAV_INFINITA = (b"RIFF\xff\xff\xff\xffWAVEfmt " + (16).to_bytes(4, "little") + (1).to_bytes(2, "little")
                             + (1).to_bytes(2, "little") + (24000).to_bytes(4, "little") + (48000).to_bytes(4, "little")
                             + (2).to_bytes(2, "little") + (16).to_bytes(2, "little") + b"data\xff\xff\xff\xff")


# --- Precedenza alla voce ------------------------------------------------------------------
# La voce Qwen e i lavori pesanti (3D, video, immagini, musica) stanno sulla stessa scheda video, in programmi diversi.
# Con un video in corso una risposta è partita dopo 9 secondi (prova). Ora la voce scrive in un file
# quando sta generando, e i lavori pesanti, tra un blocco del modello e l'altro, si fermano finché ha finito.
SEGNALE_VOCE = os.path.join(os.environ.get("LOCALAPPDATA", "."), "Morgana", "voce_attiva")
_voci_attive = 0
_lock_voci = threading.Lock()


def voce_attiva(si: bool) -> int:
    """La voce comincia (True) o finisce (False) di generare. Al massimo 30 secondi: se il programma della voce si
    chiudesse a metà, il segnale scade da solo. Restituisce quante frasi si stanno ancora generando."""
    global _voci_attive
    with _lock_voci:
        _voci_attive = max(0, _voci_attive + (1 if si else -1))
        try:
            with open(SEGNALE_VOCE, "w", encoding="ascii") as f:
                f.write(f"{time.time() + 30:.2f}" if _voci_attive else "0")
        except OSError:
            pass
        return _voci_attive


SCORTA_MASSIMA = 512 * 2**20  # byte «di scorta» che PyTorch può tenersi sulla scheda prima di restituirli


def aspetta_la_voce(massimo: float = 20.0, sposta=()):
    """Se la voce sta generando, aspetta che finisca (al massimo `massimo` secondi, poi si va avanti comunque).
    Intanto restituisce alla scheda la memoria «di scorta»: caricando i modelli un blocco alla volta PyTorch se ne
    teneva fino a 7 GB (il video, prova) e la voce, accanto, rallentava a metà velocità.
    `sposta`: pezzi di modello che, se sono sulla scheda, vanno nella RAM finché la voce parla (poi tornano)."""
    torch = sys.modules.get("torch")
    if torch is not None and torch.cuda.is_available() and \
            torch.cuda.memory_reserved() - torch.cuda.memory_allocated() > SCORTA_MASSIMA:
        torch.cuda.empty_cache()
    fine = 0.0
    spostati = []
    try:
        while True:
            try:
                with open(SEGNALE_VOCE, encoding="ascii") as f:
                    fino = float(f.read() or 0)
            except (OSError, ValueError):
                return
            adesso = time.time()
            if fino <= adesso:
                return
            if not fine:
                fine = adesso + massimo
                # mentre parla, la scheda le lascia più posto possibile: con la scheda quasi piena Windows sposta pezzi
                # della voce nella RAM e la voce rallenta (sopra ~1,2 GB occupati da altri, prova)
                for parte in sposta:
                    if next(parte.parameters()).device.type == "cuda":
                        parte.to("cpu")
                        spostati.append(parte)
                if torch is not None and torch.cuda.is_available():
                    torch.cuda.empty_cache()
            if adesso > fine:
                return
            time.sleep(0.05)
    finally:
        for parte in spostati:
            parte.to("cuda")


def precedenza_alla_voce(*modelli, sposta=()) -> int:
    """Aggancia aspetta_la_voce() all'inizio di ogni blocco dei modelli (gli elementi delle ModuleList più esterne):
    il lavoro si ferma solo tra un blocco e l'altro, mai a metà di un calcolo. `sposta`: vedi aspetta_la_voce.
    Restituisce quanti blocchi."""
    import torch

    agganciati: list[str] = []
    for i, modello in enumerate(m for m in modelli if isinstance(m, torch.nn.Module)):
        for nome, parte in modello.named_modules():
            nome = f"{i}.{nome}"
            if not isinstance(parte, torch.nn.ModuleList) or any(nome.startswith(a + ".") for a in agganciati):
                continue
            for j, blocco in enumerate(parte):
                blocco.register_forward_pre_hook(lambda *_: aspetta_la_voce(sposta=sposta))
                agganciati.append(f"{nome}.{j}")
    return len(agganciati)


# --- Rapporti con Windows e con Morgana --------------------------------------------------
def chiamata_di_morgana(intestazioni) -> bool:
    """Solo Morgana può chiedere lavori a questi programmi (test di sicurezza). Una pagina web aperta
    nel browser può mandare richieste a 127.0.0.1, ma il browser ci aggiunge sempre Origin o Sec-Fetch-*; con il
    «DNS rebinding» invece il nome del server (Host) sarebbe quello del sito. Morgana chiama da Python: niente di tutto
    questo, e Host 127.0.0.1."""
    if intestazioni.get("Origin") or intestazioni.get("Sec-Fetch-Site") or intestazioni.get("Sec-Fetch-Mode"):
        return False
    ospite = (intestazioni.get("Host") or "").strip().lower()
    ospite = ospite[1:].split("]", 1)[0] if ospite.startswith("[") else ospite.rsplit(":", 1)[0]
    return ospite in ("127.0.0.1", "localhost", "::1")


def server_unico(tipo, porta: int, gestore, attesa: float = 30):
    """Il server sulla sua porta, uno solo per volta. Su Windows due programmi uguali possono prendersi la stessa porta senza
    errori: la voce partiva due volte e riempiva la scheda video, e rallentava tutto. Se la porta è occupata si aspetta un poco
    (quello di prima si sta chiudendo), poi questo si toglie di mezzo. Va chiamato prima di caricare i modelli."""
    import time

    tipo.allow_reuse_address = False
    fine = time.time() + attesa
    while True:
        try:
            return tipo(("127.0.0.1", porta), gestore)
        except OSError:
            if time.time() > fine:
                print(f"la porta {porta} è già di un altro programma uguale: questo si chiude", flush=True)
                os._exit(0)
            time.sleep(0.5)


def sorveglia_morgana(pid: int):
    """Quando Morgana si chiude, si chiude anche la voce (e libera la scheda video)."""
    kernel32 = ctypes.windll.kernel32
    processo = kernel32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    if processo:
        kernel32.WaitForSingleObject(processo, 0xFFFFFFFF)
    os._exit(0)


class _Risparmio(ctypes.Structure):
    _fields_ = [("Version", ctypes.c_ulong), ("ControlMask", ctypes.c_ulong), ("StateMask", ctypes.c_ulong)]


def niente_rallentamenti():
    """Windows 11 rallenta i programmi senza finestra per risparmiare energia: la voce ne soffre (frasi lente
    a uscire). Qui chiediamo di non farlo e una priorità un po' più alta (non "alta": i giochi restano fluidi)."""
    if sys.platform != "win32":
        return
    kernel32 = ctypes.windll.kernel32
    kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    kernel32.SetProcessInformation.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong]
    kernel32.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    io = kernel32.GetCurrentProcess()
    stato = _Risparmio(1, 0x1 | 0x4, 0)  # velocità di esecuzione e precisione dei timer: nessun risparmio
    kernel32.SetProcessInformation(io, 4, ctypes.byref(stato), ctypes.sizeof(stato))  # ProcessPowerThrottling
    kernel32.SetPriorityClass(io, 0x8000)  # ABOVE_NORMAL_PRIORITY_CLASS
