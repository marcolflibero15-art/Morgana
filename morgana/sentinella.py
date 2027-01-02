"""La sentinella: un guardiano piccolissimo, sempre acceso con Windows, che tiene aperto il link del telefono e
permette al telefono di accendere Morgana sul PC anche quando è chiusa.

- Non usa la scheda video né il microfono: solo un piccolo server su 127.0.0.1:8099 (pochi MB di memoria).
- Tiene acceso il «ponte» di Tailscale: https://nome-del-pc.ts.net/ → Morgana (porta 8000), e
  https://nome-del-pc.ts.net/sentinella/ → qui. Così, con Morgana chiusa, il telefono trova lo stesso il PC.
- Dal telefono (solo i telefoni collegati con il codice del PC, gli stessi di Morgana) si può:
    GET  /sentinella/stato    → Morgana è accesa, si sta avviando o è spenta
    POST /sentinella/accendi  → la accende (in sottofondo, o con la finestra se {"mostra": true});
                                se è già accesa e serve la finestra, la fa comparire
    POST /sentinella/pc       → spegne o riavvia il PC, lo ferma, dice a che punto è (spegnimento.py): così si può
                                fare da fuori casa senza dover prima accendere Morgana
- Da questo PC soltanto: GET /sentinella/ping (Morgana chiede se il ponte lo tiene già la sentinella),
  POST /sentinella/ponte (Morgana ha chiuso il suo ponte «a tempo» e passa il link alla sentinella, subito) e
  POST /sentinella/spegni (dal menu dell'icona di Morgana: «Accensione dal telefono» tolta).
- Se l'app di Tailscale (l'icona vicino all'orologio) si è chiusa, la riapre: su Windows senza di lei Tailscale resta
  fermo e il telefono non trova più il PC.

Si avvia con Windows (collegamento «Morgana Sentinella» nella cartella Esecuzione automatica, messo da Morgana) ed
è una sola: una seconda si chiude subito. Il registro è in dati/sentinella.log (AppData\Local\Morgana\dati).
"""
from __future__ import annotations

import ctypes
import hashlib
import hmac
import json
import logging
import logging.handlers
import os
import re
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import spegnimento

BASE = Path(__file__).resolve().parent.parent
# come config.py: memoria e chiavi fuori da OneDrive, in AppData\Local\Morgana; le installazioni di prima
# le hanno ancora nella cartella di Morgana
PRIVATI = Path(os.environ.get("LOCALAPPDATA") or BASE) / "Morgana"
DATI = BASE / "dati" if (BASE / "dati").is_dir() else PRIVATI / "dati"
IMPOSTAZIONI = BASE / "impostazioni.txt" if (BASE / "impostazioni.txt").is_file() else PRIVATI / "impostazioni.txt"
DB = DATI / "morgana.db"
spegnimento.DATI = DATI
PORTA = 8099
PREFISSO = "/sentinella"
# le pagine pubbliche (niente di personale): le dà la sentinella, così il link per installare Morgana funziona
# anche quando Morgana è chiusa (prima rispondeva «502»), anche per gli amici con l'iPhone (la Morgana indipendente)
PUBBLICI = ("/installa", "/guida", "/solo", "/app", "/iphone")
WEB = BASE / "web"
APP = PRIVATI / "app"
FILE_PUBBLICI = {
    "/installa": (WEB / "installa.html", "text/html; charset=utf-8"),
    "/guida": (WEB / "come_installare.html", "text/html; charset=utf-8"),
    "/guida/come_installare.pdf": (WEB / "come_installare.pdf", "application/pdf"),
    "/solo/": (WEB / "solo" / "index.html", "text/html; charset=utf-8"),
    "/solo/index.html": (WEB / "solo" / "index.html", "text/html; charset=utf-8"),
    "/solo/solo.js": (WEB / "solo" / "solo.js", "text/javascript; charset=utf-8"),
    "/solo/sw.js": (WEB / "solo" / "sw.js", "text/javascript; charset=utf-8"),
    "/solo/manifest.webmanifest": (WEB / "solo" / "manifest.webmanifest", "application/manifest+json"),
    "/solo/icona.png": (WEB / "solo" / "icona.png", "image/png"),
    # le icone per installarla dal browser come app (Android le vuole di queste misure)
    "/solo/icona-192.png": (WEB / "solo" / "icona-192.png", "image/png"),
    "/solo/icona-512.png": (WEB / "solo" / "icona-512.png", "image/png"),
    "/solo/icona-maskable.png": (WEB / "solo" / "icona-maskable.png", "image/png"),
    "/app/Morgana.apk": (APP / "Morgana.apk", "application/vnd.android.package-archive"),
    "/app/MorganaAmici.apk": (APP / "MorganaAmici.apk", "application/vnd.android.package-archive"),
    # la Morgana per PC degli amici e il suo annuncio firmato (vedi aggiornamenti_pc.py)
    "/app/pc/MorganaPC.zip": (APP / "pc" / "MorganaPC.zip", "application/zip"),
    "/app/pc/versione.json": (APP / "pc" / "versione.json", "application/json"),
}
# Aether (il pannello del PC sul telefono, nella cartella accanto a Morgana): anche lui passa dal link del PC,
# https://nome-del-pc.ts.net/aether → Aether. Così il telefono la trova anche da un'altra rete. Senza la chiave del
# pannello Aether non mostra niente (le richieste che arrivano da qui per lei non sono «del PC»).
PORTA_AETHER = int(os.environ.get("AETHER_PORTA", "8770"))
CON_AETHER = (BASE.parent / "Aether" / "pc" / "aether_pc.py").exists()
BISCOTTO = "morgana_app"  # lo stesso gettone del telefono che usa Morgana (vedi telefono_app e main.BISCOTTO_APP)
NOME_UNICO = "Local\\Morgana.Sentinella"
NOME_MORGANA = "Local\\Morgana.Assistente"  # il nome che Morgana tiene riservato finché è accesa (vedi app.py)
LOCALI = {"127.0.0.1", "::1"}
INOLTRI = ("x-forwarded-for", "forwarded", "x-real-ip", "tailscale-user-login", "tailscale-funnel-request",
           "x-forwarded-host", "x-forwarded-proto", "cf-connecting-ip")
_SENZA_FINESTRA = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW
_STACCATO = 0x00000008 | 0x00000200 if sys.platform == "win32" else 0  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP

log = logging.getLogger("morgana.sentinella")


def porta_morgana() -> int:
    """La porta di Morgana (PORTA in impostazioni.txt, di solito 8000), letta senza caricare tutta Morgana."""
    try:
        for riga in IMPOSTAZIONI.read_text(encoding="utf-8", errors="replace").splitlines():
            if m := re.match(r"\s*PORTA\s*=\s*[\"']?(\d+)", riga):
                return int(m.group(1))
    except OSError:
        pass
    return 8000


PORTA_MORGANA = porta_morgana()
URL_MORGANA = f"http://127.0.0.1:{PORTA_MORGANA}"

# ---------------------------------------------------------------------------------------------------------------
# I telefoni collegati: gli stessi di Morgana (impronte dei gettoni nel suo database, che qui si legge soltanto)
# ---------------------------------------------------------------------------------------------------------------


def _impostazione(chiave: str, predefinito: str | None = None) -> str | None:
    try:
        with sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True, timeout=5) as c:
            riga = c.execute("SELECT valore FROM impostazioni WHERE chiave = ?", (chiave,)).fetchone()
        return riga[0] if riga else predefinito
    except sqlite3.Error as e:
        log.warning("Non riesco a leggere il database di Morgana: %s", e)
        return predefinito


def _versione_amici() -> int:
    """La versione dell'app per gli amici, quando ha un numero suo (0: lo stesso dell'app completa)."""
    try:
        return int((PRIVATI / "app_versione_altri.txt").read_text().strip())
    except (OSError, ValueError):
        return 0


def _gettone(intestazione_biscotti: str) -> str:
    """Il gettone del telefono tra i biscotti (a mano: un biscotto strano di un altro sito non deve far perdere il nostro)."""
    for pezzo in (intestazione_biscotti or "").split(";"):
        nome, _, valore = pezzo.strip().partition("=")
        if nome == BISCOTTO:
            return valore.strip().strip('"')
    return ""


def telefono_collegato(intestazione_biscotti: str) -> bool:
    gettone = _gettone(intestazione_biscotti)
    if not gettone or len(gettone) > 200:
        return False
    impronta = hashlib.sha256(gettone.encode()).hexdigest()
    try:
        lista = json.loads(_impostazione("telefoni_app") or "[]")
    except ValueError:
        return False
    # come Morgana (telefono_app.INATTIVO): un telefono non usato da 90 giorni non vale più
    return any(hmac.compare_digest(str(d.get("impronta", "")), impronta) and not _scaduto(d)
               for d in lista if isinstance(d, dict))


def _scaduto(d: dict) -> bool:
    """Come Morgana (telefono_app.INATTIVO): un telefono non usato da 90 giorni non vale più (senza date: vale)."""
    visto = d.get("ultimo") or d.get("creato")
    try:
        return bool(visto) and time.time() - float(visto) > 90 * 86400
    except (TypeError, ValueError):
        return False


# ---------------------------------------------------------------------------------------------------------------
# Morgana: è accesa? accenderla, mostrarla
# ---------------------------------------------------------------------------------------------------------------


def _chiedi(percorso: str, metodo: str = "GET", secondi: float = 2.0) -> bool:
    try:
        richiesta = urllib.request.Request(URL_MORGANA + percorso, method=metodo, data=b"" if metodo == "POST" else None)
        with urllib.request.urlopen(richiesta, timeout=secondi) as r:
            return r.status == 200
    except Exception:
        return False


def morgana_risponde() -> bool:
    return _chiedi("/api/stato")


def morgana_in_avvio() -> bool:
    """Il programma di Morgana c'è (magari sta ancora partendo, o si sta chiudendo): tiene riservato il suo nome."""
    if sys.platform != "win32":
        return False
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenMutexW.restype = ctypes.c_void_p
    k32.OpenMutexW.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_wchar_p]
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    maniglia = k32.OpenMutexW(0x00100000, False, NOME_MORGANA)  # SYNCHRONIZE
    if maniglia:
        k32.CloseHandle(maniglia)
        return True
    return False


def stato_morgana() -> str:
    if morgana_risponde():
        return "accesa"
    if morgana_in_avvio() or time.time() - _ultimo_avvio["quando"] < 90:
        return "si_avvia"
    return "spenta"


def _python_finestra() -> str:
    """pythonw.exe dell'ambiente di Morgana (senza la finestra nera della console)."""
    for candidato in (BASE / ".venv" / "Scripts" / "pythonw.exe", Path(sys.executable).with_name("pythonw.exe")):
        if candidato.exists():
            return str(candidato)
    return sys.executable


_ultimo_avvio = {"quando": 0.0, "mostra": False}
_avvio_lock = threading.Lock()
comando_avvio = None  # nelle prove si sostituisce: nessuna Morgana vera parte durante i test


def _mostra_quando_pronta(fino: float):
    """Morgana sta partendo e il telefono vuole vederla: appena risponde, si fa comparire la finestra."""
    while time.time() < fino:
        if morgana_risponde():
            _chiedi("/api/mostra", "POST", 5)
            return
        time.sleep(2)


def accendi(mostra: bool = False) -> str:
    """Accende Morgana sul PC. In sottofondo (icona vicino all'orologio, risponde al telefono) se serve solo
    lavorare; con la finestra se il telefono l'ha chiesto («apriti sul computer»)."""
    with _avvio_lock:
        if morgana_risponde():
            if mostra:
                _chiedi("/api/mostra", "POST", 5)
            return "accesa"
        if morgana_in_avvio() or time.time() - _ultimo_avvio["quando"] < 90:
            if mostra and not _ultimo_avvio["mostra"]:
                _ultimo_avvio["mostra"] = True
                threading.Thread(target=_mostra_quando_pronta, args=(time.time() + 180,), daemon=True).start()
            return "si_avvia"
        argomenti = [_python_finestra(), "-m", "morgana.app"] + ([] if mostra else ["--nascosta"])
        if comando_avvio:
            argomenti = comando_avvio(mostra)
        _ultimo_avvio.update(quando=time.time(), mostra=mostra)
        log.info("Il telefono accende Morgana%s", " con la finestra" if mostra else " in sottofondo")
        subprocess.Popen(argomenti, cwd=str(BASE), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, close_fds=True, creationflags=_STACCATO)
        return "avviata"


# ---------------------------------------------------------------------------------------------------------------
# Il ponte di Tailscale: resta acceso anche a Morgana chiusa
# ---------------------------------------------------------------------------------------------------------------
_TAILSCALE = [Path(r"C:\Program Files\Tailscale\tailscale.exe"), Path(r"C:\Program Files (x86)\Tailscale\tailscale.exe")]
ponte = {"attivo": False, "pubblico": False, "indirizzo": "", "errore": ""}
gestisci_ponte = True  # nelle prove: False (non si tocca Tailscale)
riapri_app_tailscale = True  # nelle prove: False
VERSIONE = 6  # la dice /ping: Morgana sostituisce una sentinella più vecchia (5: la Morgana per PC degli amici)
_ponte_lock = threading.Lock()
_app_tailscale = {"riaperta": 0.0}


def _tailscale(*argomenti: str, secondi: int = 40) -> subprocess.CompletedProcess | None:
    exe = next((str(p) for p in _TAILSCALE if p.exists()), None)
    if not exe:
        return None
    return subprocess.run([exe, *argomenti], capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=secondi, creationflags=_SENZA_FINESTRA)


def _json(r: subprocess.CompletedProcess | None) -> dict:
    try:
        return json.loads(r.stdout or "{}") if r and r.returncode == 0 else {}
    except ValueError:
        return {}


def ponte_giusto(config_serve: dict, nome: str, pubblico: bool) -> bool:
    """Il ponte acceso è già quello voluto? / → Morgana, /sentinella e le pagine pubbliche → qui, pubblico o privato
    come vuole l'utente."""
    chiave = f"{nome}:443"
    gestori = ((config_serve.get("Web") or {}).get(chiave) or {}).get("Handlers") or {}
    return ((gestori.get("/") or {}).get("Proxy") == URL_MORGANA
            and (gestori.get(PREFISSO) or {}).get("Proxy") == f"http://127.0.0.1:{PORTA}"
            and all((gestori.get(p) or {}).get("Proxy") == f"http://127.0.0.1:{PORTA}{p}" for p in PUBBLICI)
            and (not CON_AETHER or (gestori.get("/aether") or {}).get("Proxy") == f"http://127.0.0.1:{PORTA_AETHER}")
            and bool((config_serve.get("AllowFunnel") or {}).get(chiave)) == pubblico)


def _app_tailscale_aperta(app: Path) -> bool:
    try:
        elenco = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {app.name}", "/NH"], capture_output=True, text=True,
                                errors="replace", timeout=15, creationflags=_SENZA_FINESTRA)
    except (OSError, subprocess.SubprocessError):
        return True  # nel dubbio non si apre una seconda copia
    return app.name.lower() in (elenco.stdout or "").lower()


def _riapri_app_tailscale():
    """Su Windows Tailscale lavora solo con la sua app aperta (l'icona vicino all'orologio): se l'app si chiude, resta
    «in avvio» per sempre e il telefono non trova più il PC, né Morgana né la sentinella.
    La si riapre: è la stessa app che parte con Windows. Se l'utente ha scelto «Disconnect» nel menu di Tailscale,
    riaprirla non lo ricollega (Tailscale si ricorda la scelta). Al massimo una volta ogni 10 minuti."""
    if not riapri_app_tailscale or sys.platform != "win32" or time.time() - _app_tailscale["riaperta"] < 600:
        return
    app = next((p.with_name("tailscale-ipn.exe") for p in _TAILSCALE if p.with_name("tailscale-ipn.exe").exists()), None)
    if not app or _app_tailscale_aperta(app):
        return
    _app_tailscale["riaperta"] = time.time()
    log.info("L'app di Tailscale era chiusa (Tailscale fermo, il telefono non trova il PC): la riapro")
    try:
        subprocess.Popen([str(app)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=_STACCATO, close_fds=True)
    except OSError as e:
        log.warning("Non riesco a riaprire l'app di Tailscale: %s", e)


def sistema_ponte(aspetta: float = 0) -> dict:
    """Controlla (ogni minuto) che il link del telefono porti a Morgana e alla sentinella, e se serve lo rimette.
    È la configurazione «in sottofondo» di Tailscale: resta anche se la sentinella si chiude (togliendo
    l'accensione dal telefono dal menu di Morgana si toglie anche questa). «aspetta»: secondi da concedere al ponte
    «a tempo» di Morgana per sparire (quando lei lo ha appena chiuso per passarci il link)."""
    with _ponte_lock:
        _sistema_ponte(aspetta)
        return dict(ponte)


def _sistema_ponte(aspetta: float):
    stato = _json(_tailscale("status", "--json", secondi=15))
    io = stato.get("Self") or {}
    nome = (io.get("DNSName") or "").rstrip(".")
    if stato.get("BackendState") != "Running" or not nome:
        if stato.get("BackendState") == "NoState":  # il servizio c'è ma l'app è chiusa: Tailscale non parte
            _riapri_app_tailscale()
        ponte.update(attivo=False, errore=f"Tailscale non acceso ({stato.get('BackendState') or 'non risponde'})")
        return
    capacita = list((io.get("CapMap") or {}).keys())
    permesso = any(k == "funnel" or k.endswith("/cap/funnel") for k in capacita) and \
        any("funnel-ports" in k and "443" in k for k in capacita)
    pubblico = permesso and (_impostazione("telefono_pubblico", "si") == "si")
    attuale = _json(_tailscale("serve", "status", "--json", secondi=15))
    if ponte_giusto(attuale, nome, pubblico):
        ponte.update(attivo=True, pubblico=pubblico, indirizzo=f"https://{nome}", errore="")
        return
    fine = time.time() + aspetta
    while _primo_piano_443(attuale) and time.time() < fine:  # Tailscale toglie il ponte di Morgana in un attimo
        time.sleep(1)
        attuale = _json(_tailscale("serve", "status", "--json", secondi=15))
    nostro = _e_nostro(attuale)
    if _primo_piano_443(attuale) or ((attuale.get("Web") or attuale.get("TCP")) and not nostro):
        # il link lo tiene ancora Morgana (il suo ponte «a tempo», che si chiude con lei) o c'è un'altra
        # configurazione che non è nostra: non si tocca niente, si riprova tra un minuto (chiusa Morgana, tocca a noi)
        ponte.update(attivo=False, errore="il link lo tiene Morgana: aspetto")
        return
    if nostro:
        _tailscale("serve", "reset", secondi=20)  # il nostro ponte, ma diverso da quello voluto (es. privato → pubblico)
    modo = "funnel" if pubblico else "serve"
    percorsi = [([], URL_MORGANA), ([f"--set-path={PREFISSO}"], f"http://127.0.0.1:{PORTA}")]
    percorsi += [([f"--set-path={p}"], f"http://127.0.0.1:{PORTA}{p}") for p in PUBBLICI]
    if CON_AETHER:
        percorsi.append((["--set-path=/aether"], f"http://127.0.0.1:{PORTA_AETHER}"))
    for extra, destinazione in percorsi:
        r = _tailscale(modo, "--bg", "--yes", "--https=443", *extra, destinazione)
        if not r or r.returncode != 0:
            uscita = ((r.stdout or "") + (r.stderr or "")).strip() if r else "Tailscale non installato"
            ponte.update(attivo=False, errore=uscita[-300:])
            log.warning("Ponte di Tailscale non acceso: %s", uscita[-300:])
            return
    ponte.update(attivo=True, pubblico=pubblico, indirizzo=f"https://{nome}", errore="")
    log.info("Ponte acceso (%s): %s → Morgana e la sentinella", "pubblico" if pubblico else "privato", nome)


def _primo_piano_443(config_serve: dict) -> bool:
    """C'è un ponte «a tempo» (in primo piano) sulla porta 443, quella del link? Quello di Morgana sì; quelli su altre
    porte (il ponte «Ovunque» di Aether sulla 8443) non c'entrano e non devono fermare la sentinella."""
    return any("443" in ((s or {}).get("TCP") or {}) for s in (config_serve.get("Foreground") or {}).values())


def _e_nostro(config_serve: dict) -> bool:
    """La configurazione «in sottofondo» di Tailscale è la nostra? (c'è il percorso /sentinella)"""
    return any(PREFISSO in (gestori or {}) for gestori in
               ((w or {}).get("Handlers") for w in (config_serve.get("Web") or {}).values()))


def togli_ponte():
    """Via il ponte fisso, ma solo se è il nostro: un ponte di Morgana accesa o di altri non si tocca."""
    if gestisci_ponte:
        with _ponte_lock:
            attuale = _json(_tailscale("serve", "status", "--json", secondi=15))
            if _e_nostro(attuale) and not _primo_piano_443(attuale):
                _tailscale("serve", "reset", secondi=20)
    ponte.update(attivo=False, pubblico=False)


def _ciclo_ponte():
    while True:
        try:
            if gestisci_ponte:
                sistema_ponte()
        except Exception:
            log.exception("Controllo del ponte non riuscito")
        time.sleep(60)


# ---------------------------------------------------------------------------------------------------------------
# Il piccolo server
# ---------------------------------------------------------------------------------------------------------------
_errori = {"conta": 0, "da": 0.0, "bloccato_fino": 0.0}
_errori_lock = threading.Lock()


def _troppi_errori() -> bool:
    return time.time() < _errori["bloccato_fino"]


def _segna_errore():
    with _errori_lock:
        adesso = time.time()
        if adesso - _errori["da"] > 600:
            _errori.update(conta=0, da=adesso)
        _errori["conta"] += 1
        if _errori["conta"] >= 30:  # qualcuno prova gettoni a caso: per 10 minuti non si risponde a nessuno da fuori
            _errori["bloccato_fino"] = adesso + 600
            log.warning("Troppi tentativi senza il telefono collegato: blocco di 10 minuti")


class Gestore(BaseHTTPRequestHandler):
    server_version = "Morgana"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    def log_message(self, formato, *argomenti):  # niente righe per ogni richiesta (solo errori e accensioni)
        pass

    # --- chi chiede ---
    def _locale(self) -> bool:
        if self.client_address[0] not in LOCALI or any(h in self.headers for h in INOLTRI):
            return False
        return (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower() in ("127.0.0.1", "localhost", "::1")

    def _origine_ok(self) -> bool:
        """Contro i siti malevoli: un'altra pagina non può far accendere Morgana dal browser di qualcuno."""
        if self.headers.get("Sec-Fetch-Site") == "cross-site":
            return False
        origine = self.headers.get("Origin")
        if origine is None:
            return True
        ospite = (self.headers.get("X-Forwarded-Host") or self.headers.get("Host") or "").lower()
        return origine.lower() in (f"https://{ospite}", f"http://{ospite}")

    def _percorso(self) -> str:
        p = self.path.split("?", 1)[0]
        if p == PREFISSO or p.startswith(PREFISSO + "/"):
            p = p[len(PREFISSO):] or "/"
        return p

    def _rispondi(self, codice: int, dati: dict):
        corpo = json.dumps(dati).encode()
        self.send_response(codice)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(corpo)

    def _permesso(self) -> bool:
        if self._locale():
            return True
        if _troppi_errori():
            self._rispondi(429, {"errore": "riprova tra qualche minuto"})
            return False
        if telefono_collegato(self.headers.get("Cookie", "")):
            return True
        _segna_errore()
        self._rispondi(403, {"collegato": False})
        return False

    def _pubblico(self) -> bool:
        """Le pagine pubbliche (installare Morgana, la guida, la Morgana indipendente, le app). True se l'ha data."""
        p = self.path.split("?", 1)[0]
        for m in PUBBLICI:  # Tailscale può passare il percorso con il prefisso ripetuto (/app/app/…): si toglie
            while p == m + m or p.startswith(m + m + "/"):
                p = p[len(m):]
        if not any(p == m or p.startswith(m + "/") for m in PUBBLICI):
            return False
        if p in ("/solo", "/iphone", "/iphone/"):  # /iphone: la Morgana indipendente a tutto schermo, come Siri
            self.send_response(301 if p == "/solo" else 302)
            self.send_header("Location", "/solo/" if p == "/solo" else "/solo/?siri=1")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return True
        if p.rstrip("/") in ("/installa", "/guida"):
            p = p.rstrip("/")
        if p == "/app/versione":  # come Morgana: la versione dell'app pronta e il link per gli amici
            try:
                versione = int((PRIVATI / "app_versione.txt").read_text().strip()) if (APP / "Morgana.apk").exists() else 0
            except (OSError, ValueError):
                versione = 0
            self._rispondi(200, {"versione": versione, "versione_amici": _versione_amici() or versione, "link_amici": _impostazione("link_amici", "") or ""})
            return True
        voce = FILE_PUBBLICI.get(p)
        if not voce or not voce[0].is_file():
            self._rispondi(404, {"errore": "non c'è"})
            return True
        f, tipo = voce
        dimensione = f.stat().st_size
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(dimensione))
        self.send_header("Cache-Control", "no-store" if f.suffix in (".apk", ".zip", ".json") else "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if f.suffix in (".apk", ".zip"):
            self.send_header("Content-Disposition", f'attachment; filename="{f.name}"')
        self.end_headers()
        with open(f, "rb") as dentro:
            while pezzo := dentro.read(256 * 1024):
                self.wfile.write(pezzo)
        return True

    def do_GET(self):
        if self._pubblico():
            return
        p = self._percorso()
        if p == "/ping":
            if not self._locale():
                self._rispondi(404, {})
                return
            self._rispondi(200, {"ok": True, "versione": VERSIONE, "ponte": ponte["attivo"],
                                 "pubblico": ponte["pubblico"], "indirizzo": ponte["indirizzo"],
                                 "errore": ponte["errore"]})
        elif p == "/stato":
            if not self._origine_ok():
                self._rispondi(403, {"errore": "origine"})
            elif self._permesso():
                self._rispondi(200, {"sentinella": True, "morgana": stato_morgana()})
        else:
            self._rispondi(404, {})

    def do_POST(self):
        p = self._percorso()
        try:
            dichiarata = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            dichiarata = -1
        if not 0 <= dichiarata <= 2048:  # qui arrivano solo richieste minuscole
            self.close_connection = True
            self._rispondi(413, {"errore": "troppo grande"})
            return
        grezzo = self.rfile.read(dichiarata) if dichiarata else b""
        if not self._origine_ok():
            self._rispondi(403, {"errore": "origine"})
            return
        if p == "/accendi":
            if not self._permesso():
                return
            try:
                dati = json.loads(grezzo or b"{}")
            except ValueError:
                dati = {}
            try:
                esito = accendi(bool(dati.get("mostra")) if isinstance(dati, dict) else False)
            except Exception as e:
                log.exception("Accensione non riuscita")
                self._rispondi(500, {"ok": False, "errore": str(e)[:200]})
                return
            self._rispondi(200, {"ok": True, "morgana": esito})
        elif p == "/pc":
            if not self._permesso():
                return
            try:
                self._rispondi(200, spegnimento.richiesta(json.loads(grezzo or b"{}"), "pc" if self._locale() else "telefono"))
            except ValueError:
                self._rispondi(400, {"ok": False, "testo": "Richiesta non valida."})
            except Exception as e:
                log.exception("Spegnimento del PC non riuscito")
                self._rispondi(500, {"ok": False, "testo": f"Non ci riesco: {str(e)[:200]}"})
        elif p == "/ponte" and self._locale():
            # Morgana ha appena chiuso il suo ponte «a tempo» e ci passa il link: subito, senza aspettare il minuto
            try:
                esito = sistema_ponte(aspetta=15) if gestisci_ponte else dict(ponte)
            except Exception as e:
                log.exception("Passaggio del link non riuscito")
                esito = {**ponte, "attivo": False, "errore": str(e)[:200]}
            self._rispondi(200, {"ok": True, "ponte": esito["attivo"], "pubblico": esito["pubblico"],
                                 "indirizzo": esito["indirizzo"], "errore": esito["errore"]})
        elif p == "/spegni" and self._locale():
            self._rispondi(200, {"ok": True})
            threading.Thread(target=_chiudi, daemon=True).start()
        else:
            self._rispondi(404, {})


_server: ThreadingHTTPServer | None = None


def _chiudi():
    """Tolta l'accensione dal telefono: via il ponte fisso (Morgana, quando è accesa, rimette il suo) e via la
    sentinella."""
    time.sleep(0.3)
    log.info("La sentinella si spegne (accensione dal telefono tolta)")
    togli_ponte()
    os._exit(0)


def _solo_una() -> bool:
    if sys.platform != "win32":
        return True
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p
    globals()["_nome_riservato"] = k32.CreateMutexW(None, False, NOME_UNICO)
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


def crea_server(porta: int = PORTA) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(("127.0.0.1", porta), Gestore)
    server.daemon_threads = True
    return server


def principale():
    global _server
    DATI.mkdir(parents=True, exist_ok=True)
    gestore = logging.handlers.RotatingFileHandler(DATI / "sentinella.log", maxBytes=300_000, backupCount=1,
                                                   encoding="utf-8")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        handlers=[gestore])
    if not _solo_una():
        return  # c'è già
    try:
        _server = crea_server()
    except OSError as e:
        log.error("La porta %s è occupata: la sentinella non parte (%s)", PORTA, e)
        return
    log.info("Sentinella accesa: il telefono può accendere Morgana (porta %s → Morgana su %s)", PORTA, PORTA_MORGANA)
    threading.Thread(target=_ciclo_ponte, daemon=True).start()
    spegnimento.chiudimi_per_ultima()
    spegnimento.segui()
    _server.serve_forever()


if __name__ == "__main__":
    principale()
