"""Telefono anche fuori casa, con Tailscale (gratis, senza carta).

Se l'account lo permette, Morgana apre un link pubblico https://nome-del-pc.xxxx.ts.net (Tailscale «Funnel»): si apre
da qualsiasi telefono senza installare niente, ma da fuori si vedono solo la pagina per installarla e quella che chiede
il codice; tutto il resto (chat, memoria, PC) solo per i dispositivi collegati con il codice di 6 cifre del PC.
Se il link pubblico non c'è, resta l'indirizzo privato (solo dispositivi del tuo account Tailscale, sempre col codice).
"""
import asyncio
import ctypes
import json
import logging
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

from . import config

log = logging.getLogger("morgana.remoto")
_SENZA_FINESTRA = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
_PERCORSI = [Path(r"C:\Program Files\Tailscale\tailscale.exe"), Path(r"C:\Program Files (x86)\Tailscale\tailscale.exe")]

stato = {"installato": False, "acceso": False, "ip": "", "nome": "", "https": "", "link_https": "", "pubblico": False,
         "link_pubblico": ""}
_servizio: subprocess.Popen | None = None
_ultimo_tentativo = 0.0
# Il link dell'app deve aprirsi da qualsiasi telefono, anche senza l'app Tailscale → «Funnel»
# (gratis): lo stesso indirizzo HTTPS diventa raggiungibile da internet. Entra solo chi ha il codice del PC (vedi
# main.solo_autorizzati): senza, si apre solo la pagina per installare Morgana. Se Funnel non è ancora attivo
# nell'account si usa il ponte privato e si mostra il link per attivarlo.
_funnel_negato = 0.0  # quando Funnel non è partito: intanto il ponte privato, si riprova tra 10 minuti
_modo = ""  # «funnel» (pubblico) o «serve» (privato): quello del ponte acceso adesso
_partito = 0.0


def vuole_pubblico() -> bool:
    from . import memoria

    return memoria.leggi("telefono_pubblico", "si") == "si"
_lavoro = None  # "job" di Windows: quando Morgana si chiude (anche se si blocca), si chiude anche il ponte HTTPS


class _LimitiBase(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", ctypes.c_uint32), ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", ctypes.c_uint32),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", ctypes.c_uint32), ("SchedulingClass", ctypes.c_uint32)]


class _Limiti(ctypes.Structure):
    _fields_ = [("BasicLimitInformation", _LimitiBase), ("IoInfo", ctypes.c_uint64 * 6),
                ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]


def eseguibile() -> str | None:
    for percorso in _PERCORSI:
        if percorso.exists():
            return str(percorso)
    return shutil.which("tailscale")


def aggiorna() -> dict:
    """Legge da Tailscale se è acceso e come si chiama il PC nella rete privata."""
    exe = eseguibile()
    stato["installato"] = bool(exe)
    dati = {}
    if exe:
        r = subprocess.run([exe, "status", "--json"], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=15, creationflags=_SENZA_FINESTRA)
        try:
            dati = json.loads(r.stdout or "{}")
        except ValueError:
            dati = {}
    io = dati.get("Self") or {}
    stato["acceso"] = dati.get("BackendState") == "Running"
    # l'account permette il link pubblico (Funnel) sulla porta 443? Lo dice Tailscale nelle «capacità» del PC
    capacita = list((io.get("CapMap") or {}).keys())
    stato["funnel_permesso"] = any(k == "funnel" or k.endswith("/cap/funnel") for k in capacita) and \
        any("funnel-ports" in k and "443" in k for k in capacita)
    stato["ip"] = next((ip for ip in io.get("TailscaleIPs") or [] if "." in ip), "")
    stato["nome"] = (io.get("DNSName") or "").rstrip(".")
    if not stato["acceso"]:
        stato["https"] = ""
    elif _servizio and _servizio.poll() is None and stato["nome"] in (dati.get("CertDomains") or []):
        stato["https"] = f"https://{stato['nome']}"
    return stato


def _lega_a_morgana(processo: subprocess.Popen):
    global _lavoro
    if sys.platform != "win32":
        return
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateJobObjectW.restype = ctypes.c_void_p
    k32.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
    k32.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    if _lavoro is None:
        _lavoro = k32.CreateJobObjectW(None, None)
        limiti = _Limiti()
        limiti.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        k32.SetInformationJobObject(_lavoro, 9, ctypes.byref(limiti), ctypes.sizeof(limiti))
    if not k32.AssignProcessToJobObject(_lavoro, int(processo._handle)):
        log.warning("Tailscale: non riesco a legare il ponte HTTPS a Morgana (errore %s)", ctypes.get_last_error())


def _leggi_uscita(processo: subprocess.Popen, pubblico: bool):
    global _funnel_negato
    for riga in processo.stdout:
        riga = riga.strip()
        if not riga:
            continue
        log.info("Tailscale: %s", riga)
        if attiva := re.search(r"https://login\.tailscale\.com/\S+", riga):
            # va attivato una volta nell'account con un clic: l'HTTPS («serve») o il link pubblico («funnel»)
            stato["link_pubblico" if pubblico and "funnel" in attiva.group(0) else "link_https"] = attiva.group(0)
        elif indirizzo := re.search(r"https://[\w.-]+\.ts\.net", riga):
            stato["https"], stato["link_https"] = indirizzo.group(0), ""
            if pubblico:  # «Available on the internet»: il link si apre da qualsiasi telefono
                stato["pubblico"], stato["link_pubblico"] = True, ""
    codice = processo.wait()
    if pubblico and time.time() - _partito < 30 and not getattr(processo, "fermato_apposta", False):
        _funnel_negato = time.time()  # il pubblico non è partito: subito quello privato, si riprova tra 10 minuti
    stato["https"], stato["pubblico"] = "", False
    log.info("Tailscale: il ponte HTTPS si è fermato (codice %s)", codice)


def _avvia_https():
    """Ponte HTTPS verso Morgana; vive finché vive Morgana, non resta configurato. Pubblico (funnel) se l'utente lo vuole
    e l'account lo permette, se no privato (serve: solo i dispositivi della rete Tailscale)."""
    global _servizio, _ultimo_tentativo, _modo, _partito
    _ultimo_tentativo = _partito = time.time()
    pubblico = vuole_pubblico() and stato.get("funnel_permesso") and time.time() - _funnel_negato > 600
    _modo = "funnel" if pubblico else "serve"
    _servizio = subprocess.Popen([eseguibile(), _modo, "--https=443", f"http://127.0.0.1:{config.PORTA}"],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                 encoding="utf-8", errors="replace", creationflags=_SENZA_FINESTRA)
    _lega_a_morgana(_servizio)
    threading.Thread(target=_leggi_uscita, args=(_servizio, bool(pubblico)), daemon=True).start()


SENTINELLA = "http://127.0.0.1:8099/sentinella"
_sentinella_rifiuta = 0.0  # quando la sentinella non è riuscita a prendere il link: per un'ora lo tiene Morgana


def _sentinella() -> dict | None:
    """La risposta della sentinella (sempre accesa, vedi sentinella.py), o None se non c'è."""
    try:
        with urllib.request.urlopen(f"{SENTINELLA}/ping", timeout=1.5) as r:
            return json.load(r)
    except Exception:
        return None


def _ferma_servizio():
    if _servizio and _servizio.poll() is None:
        _servizio.fermato_apposta = True  # non è un «link pubblico rifiutato» (vedi _leggi_uscita)
        _servizio.terminate()
        try:
            _servizio.wait(timeout=10)
        except subprocess.TimeoutExpired:
            _servizio.kill()


def _passa_alla_sentinella() -> dict | None:
    """La sentinella c'è ma aspetta, perché il link lo tiene Morgana con il suo ponte «a tempo» (succede quando
    Morgana parte prima di lei): Morgana chiude il suo e le passa il link, così resta acceso anche a Morgana chiusa e
    il telefono la può riaccendere. Se la sentinella non ci riesce, Morgana riapre subito il suo."""
    global _sentinella_rifiuta, _ultimo_tentativo
    if _servizio and _servizio.poll() is None:
        log.info("Tailscale: passo il link alla sentinella (così resta acceso anche a Morgana chiusa)")
        _ferma_servizio()
    try:
        richiesta = urllib.request.Request(f"{SENTINELLA}/ponte", data=b"", method="POST")
        with urllib.request.urlopen(richiesta, timeout=60) as r:
            dati = json.load(r)
    except Exception as e:  # anche una sentinella vecchia, che /ponte non lo conosce ancora
        dati = {"errore": str(e)}
    if dati.get("ponte"):
        return dati
    _sentinella_rifiuta = time.time()
    _ultimo_tentativo = 0.0  # il ponte di Morgana riparte subito, qui sotto
    log.warning("Tailscale: la sentinella non ha preso il link (%s): lo tengo io",
                str(dati.get("errore") or "nessun motivo")[:200])
    return None


def _controlla():
    era_acceso = stato["acceso"]
    aggiorna()
    if stato["acceso"] != era_acceso:
        log.info("Tailscale %s", f"acceso: il telefono mi trova anche fuori casa ({stato['ip']})" if stato["acceso"]
                 else "spento: il telefono mi trova solo con lo stesso Wi-Fi")
    sentinella = _sentinella()
    if sentinella and not sentinella.get("ponte") and stato["acceso"] and time.time() - _sentinella_rifiuta > 3600:
        sentinella = _passa_alla_sentinella()
    if sentinella and sentinella.get("ponte"):
        if _servizio and _servizio.poll() is None:  # il ponte «a tempo» di Morgana lascia il posto a quello fisso
            log.info("Tailscale: il link lo tiene la sentinella (resta acceso anche a Morgana chiusa)")
            _ferma_servizio()
        stato["https"] = sentinella.get("indirizzo") or (f"https://{stato['nome']}" if stato["nome"] else "")
        stato["pubblico"], stato["link_https"], stato["link_pubblico"] = bool(sentinella.get("pubblico")), "", ""
        return
    fermo = _servizio is None or _servizio.poll() is not None
    # acceso quello privato ma ora si può (e si vuole) quello pubblico, o viceversa: si cambia
    voluto = "funnel" if vuole_pubblico() and stato.get("funnel_permesso") and time.time() - _funnel_negato > 600 \
        else "serve"
    if not fermo and stato["acceso"] and _modo != voluto:
        log.info("Tailscale: passo al link %s", "pubblico" if voluto == "funnel" else "privato")
        _ferma_servizio()
        fermo = True
    # se non riesce riprova ogni 10 minuti; se aspetta solo che l'HTTPS venga attivato nell'account, ogni minuto
    # (così parte da solo subito dopo il clic); se il pubblico è appena fallito, subito quello privato
    pausa = 0 if time.time() - _funnel_negato < 60 else 60 if stato["link_https"] else 600
    if stato["acceso"] and fermo and time.time() - _ultimo_tentativo > pausa:
        _avvia_https()


async def ciclo():
    while True:
        try:
            await asyncio.to_thread(_controlla)
        except subprocess.TimeoutExpired:  # PC molto carico (es. appena acceso): si riprova tra 30 secondi
            log.warning("Tailscale lento a rispondere: riprovo tra poco")
        except Exception:
            log.exception("Controllo di Tailscale non riuscito")
        await asyncio.sleep(30)
