"""Morgana come app in sottofondo: finestra tutta sua, icona vicino all'orologio, ascolto sempre attivo.

- All'accensione del PC si apre con la sua animazione. Con «--nascosta» parte senza finestra (solo icona e
  ascolto): dicendo «Apriti Morgana...» la finestra si apre.
- La X della finestra la nasconde soltanto: Morgana resta in ascolto. Per chiuderla davvero: icona → Esci.
"""
import ctypes
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

_INIZIO = time.time()  # per misurare l'avvio (vedi _tempi_avvio)

# Avviata con pythonw.exe non c'è la console: evitiamo errori se qualcosa prova a scriverci
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

# Nella finestra di Morgana (che mostra solo la sua pagina locale) l'audio parte da solo; e anche quando è coperta
# da un'altra app (es. la musica appena aperta) non deve "rallentare per risparmiare": risponderebbe in ritardo
os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = (
    "--disable-features=ElasticOverscroll,CalculateNativeWinOcclusion --autoplay-policy=no-user-gesture-required "
    "--use-fake-ui-for-media-stream --disable-background-timer-throttling --disable-renderer-backgrounding "
    "--disable-backgrounding-occluded-windows")

# sui PC degli amici, prima di caricare tutto il resto: se la versione appena installata non riesce a partire, si
# rimettono i file di prima (vedi aggiornamenti_pc)
from . import aggiornamenti_pc  # noqa: E402

aggiornamenti_pc.ripristina_se_non_parte()

import httpx  # noqa: E402
import uvicorn  # noqa: E402
import webview  # noqa: E402

from . import config, dispositivo, finestra_pc, hud, lato, mini_chat  # noqa: E402

if dispositivo.finestra_sulla_potente():
    os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] += " --force_high_performance_gpu"
config.APRI_FINESTRA = False  # la finestra la apriamo noi, non il browser
config.ASCOLTO_PC = True      # il microfono lo ascolta il PC, anche con la finestra nascosta
from . import main  # noqa: E402
from .main import app, log  # noqa: E402
from .orecchio import orecchio  # noqa: E402

_CARICATA = time.time()

URL = f"http://127.0.0.1:{config.PORTA}"
TITOLO = "Morgana"
ICONA = config.BASE / "morgana" / "morgana.ico"
ICONA_PNG = config.BASE / "morgana" / "morgana.png"
CARTELLA_FINESTRA = config.MODELLI_LOCALI.parent / "finestra"
AVVIO_WINDOWS = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "Morgana.lnk"
NASCOSTA = "--nascosta" in sys.argv
SENZA_FINESTRA = subprocess.CREATE_NO_WINDOW

finestra = None
icona = None


def server_attivo() -> bool:
    try:
        return httpx.get(URL + "/api/stato", timeout=1).status_code == 200
    except Exception:
        return False


def avvia_server() -> uvicorn.Server:
    # con l'app del telefono attiva, Morgana si fa trovare anche dagli altri dispositivi di casa (protetta dalla chiave)
    host = "0.0.0.0" if config.TELEFONO else "127.0.0.1"
    server = uvicorn.Server(uvicorn.Config(app, host=host, port=config.PORTA, log_level="warning", log_config=None,
                                           ws_ping_interval=20, ws_ping_timeout=60))  # un telefono che dorme risponde tardi
    filo = threading.Thread(target=server.run, daemon=True)
    filo.start()
    # Con il PC appena acceso e carico (Steam, browser, giochi che partono insieme) il server ha messo più
    # di 30 secondi a dire «partito»: Morgana mostrava «la porta è occupata?» e, premuto OK, si chiudeva da sola anche
    # se stava funzionando. Ora si aspetta finché il server è vivo; l'errore solo se si ferma (porta davvero occupata).
    inizio = time.time()
    while filo.is_alive():
        if server.started:  # proprio questo server: se la porta è occupata, a rispondere sarebbe un altro
            if time.time() - inizio > 20:
                log.warning("Il server di Morgana è partito, ma lentamente (%.0f s): il PC era molto carico",
                            time.time() - inizio)
            return server
        if time.time() - inizio > 180:
            log.warning("Il server di Morgana non dice ancora «partito» dopo 3 minuti: vado avanti lo stesso")
            return server
        time.sleep(0.2)
    raise RuntimeError(f"Il server di Morgana non è partito (la porta {config.PORTA} è occupata?)")


def _tempi_avvio():
    """Una riga nel registro con i tempi dell'avvio (a PC appena acceso sono molto più lunghi che a un riavvio): da
    quando si è entrati in Windows, da quando il programma è partito, quanto è costato caricare il codice."""
    try:
        import psutil

        partito = psutil.Process().create_time()
        accesso = min((p.info["create_time"] for p in psutil.process_iter(["name", "create_time"])
                       if (p.info.get("name") or "").lower() == "explorer.exe"), default=0.0)
        adesso = time.time()
        dopo_accesso = (f"pronta {adesso - accesso:.0f} s dopo l'accesso a Windows (partita dopo {partito - accesso:.0f} s) | "
                        if accesso and partito - accesso < 600 else "")  # non un riavvio a PC acceso da ore
        log.info("Avvio: %savvio di Python %.1f s, codice %.1f s, server %.1f s", dopo_accesso, _INIZIO - partito,
                 _CARICATA - _INIZIO, adesso - _CARICATA)
    except Exception as e:  # noqa: BLE001
        log.info("Tempi dell'avvio non misurati: %s", e)


_nome_riservato = None


def solo_una_morgana() -> bool:
    """True se questa è l'unica Morgana. Windows tiene riservato il nome finché il programma è acceso,
    anche se si blocca: due avvii nello stesso istante non possono più creare due Morgana."""
    global _nome_riservato
    kernel32 = ctypes.windll.kernel32
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    _nome_riservato = kernel32.CreateMutexW(None, False, "Local\\Morgana.Assistente")
    # riavvio (o aggiornamento appena installato): la Morgana di prima sta finendo di chiudersi
    attesa = 20000 if "--attendi" in sys.argv or "--aggiornata" in sys.argv else 0
    return kernel32.WaitForSingleObject(_nome_riservato, attesa) in (0, 0x80)


def _lascia_il_nome():
    """Per l'aggiornamento: questa Morgana non partirà, il nome riservato passa a quella nuova."""
    global _nome_riservato
    if _nome_riservato:
        ctypes.windll.kernel32.ReleaseMutex(ctypes.c_void_p(_nome_riservato))
        ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(_nome_riservato))
        _nome_riservato = None


def mostra_quella_accesa():
    """C'è già una Morgana (magari sta ancora partendo): le chiediamo di mostrarsi."""
    if NASCOSTA:
        return
    for _ in range(60):
        try:
            httpx.post(URL + "/api/mostra", timeout=3)
            return
        except Exception:
            time.sleep(0.5)


def _hwnd() -> int:
    return ctypes.windll.user32.FindWindowW(None, TITOLO)


def imposta_icona_finestra():
    """Icona viola nella barra delle applicazioni al posto di quella di Python."""
    hwnd = _hwnd()
    if not hwnd or not ICONA.exists():
        return
    user32 = ctypes.windll.user32
    user32.LoadImageW.restype = ctypes.c_void_p
    user32.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
    user32.SendMessageW(hwnd, 0x80, 1, user32.LoadImageW(None, str(ICONA), 1, 256, 256, 0x10))
    user32.SendMessageW(hwnd, 0x80, 0, user32.LoadImageW(None, str(ICONA), 1, 32, 32, 0x10))


def mostra():
    global _visibile
    era_nascosta = not _visibile
    _visibile = True
    nascondi_hud()  # con la finestra intera aperta, l'HUD e il Visore non servono
    nascondi_visore()
    if chat_piccola:  # qui si scrive nella finestra intera
        chat_piccola.chiudi()
    finestra_pc.porta_su()  # davanti, grande com'è (chi la tiene ingrandita o a tutto schermo la ritrova così)
    if era_nascosta:  # dal sottofondo al desktop: l'animazione di accensione (non se era già aperta)
        try:  # la pagina la fa partire appena la finestra torna davvero a disegnare
            finestra.evaluate_js("window.animazioneAvvio && window.animazioneAvvio(); 0")
        except Exception:
            pass
    try:  # il briefing di benvenuto, se è la prima volta (o sono passate ore) che la finestra si vede
        finestra.evaluate_js("setTimeout(() => window.morganaVisibile && window.morganaVisibile(), 0); 0")
    except Exception:
        pass
    time.sleep(0.2)
    hwnd = _hwnd()
    if hwnd:
        user32 = ctypes.windll.user32
        user32.keybd_event(0x12, 0, 0, 0)  # un tocco di ALT permette a Windows di portarla davanti
        user32.keybd_event(0x12, 0, 2, 0)
        user32.SetForegroundWindow(hwnd)


def nascondi():
    global _visibile
    _visibile = False
    try:  # l'ultima immagine prima di sparire: lo sfondo scuro da cui riparte l'animazione di accensione
        finestra.evaluate_js("window.fermaMani && window.fermaMani(); window.preparaAvvio && window.preparaAvvio(); 0")
        lato.zitto()
    except Exception:
        pass
    finestra.hide()


# --- HUD: la piccola icona animata nell'angolo dello schermo quando Morgana lavora in sottofondo -------------
HUD_LATO = 92
icona_hud = None
_visibile = not NASCOSTA


def _posto_finestra(largo: int = 1440, alto: int = 900) -> tuple[int, int, int, int]:
    """Larghezza, altezza e posizione della finestra: al centro dello schermo e tutta sopra la barra delle
    applicazioni (prima Windows la metteva un po' più in basso e il nastro delle notizie finiva sotto la barra)."""
    from ctypes import wintypes

    area = wintypes.RECT()
    ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(area), 0)  # SPI_GETWORKAREA
    try:
        scala = ctypes.windll.user32.GetDpiForSystem() / 96 or 1.0
    except Exception:
        scala = 1.0
    w, h = (area.right - area.left) / scala, (area.bottom - area.top) / scala
    largo, alto = int(min(largo, w - 40)), int(min(alto, h - 30))
    return largo, alto, int(area.left / scala + (w - largo) / 2), int(area.top / scala + (h - alto) / 2)


def mostra_hud():
    """La piccola icona animata di Morgana nell'angolo scelto (vedi hud.py), senza rubare la tastiera."""
    if not _visibile and icona_hud:
        icona_hud.mostra()


def nascondi_hud():
    if icona_hud:
        icona_hud.nascondi()


def finestra_visibile() -> bool:
    return _visibile


def hud_visibile() -> bool:
    return bool(icona_hud and icona_hud.visibile)


def stato_hud(stato: str):
    if icona_hud:
        icona_hud.stato(stato)


# --- La figura sulla barra delle app: Morgana piccola, la stessa figura della finestra -----------------------------
# Dal vivo la disegna la finestra, anche da chiusa (hud_viva). I fotogrammi di riserva li disegna hud_figura (un browser
# invisibile, una volta per disegno); qui si controlla ogni tanto se il disegno o il modello è cambiato. Quando Morgana apre un'app, la finestra compare sopra di lei; quando cammina lungo la
# barra («spostati a destra»), la finestra la segue.
_figura_usata: str | None = None
_piccole_usate: dict[str, str] = {}  # lo stesso per lei piccola, «seduta» o in «piedi»
_rifai_figura = threading.Event()  # c'è qualcosa da disegnare adesso, senza aspettare il prossimo giro
_finestra_seguita = 0
CLASSI_DI_SISTEMA = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Progman", "WorkerW", "MorganaHUD", "NotifyIconOverflowWindow"}


def _figura_hud():
    """Prepara (o rifà) i fotogrammi quando c'è un disegno o un modello nuovo; senza niente resta la sfera."""
    global _figura_usata
    from . import giochi_attivi, hud_figura

    time.sleep(20)  # dopo l'avvio, con calma
    while True:
        try:
            firma = hud_figura.firma()
            if firma != _figura_usata and icona_hud and server_attivo():
                if not firma:
                    icona_hud.usa_figura(None)
                    _figura_usata = None
                elif not giochi_attivi.gioco_aperto()[0]:  # durante un gioco la scheda video è sua
                    cartella = hud_figura.prepara(URL)
                    if cartella:
                        icona_hud.usa_figura(cartella)
                        _figura_usata = firma
            # lei piccola, seduta o in piedi: solo se gliel'hanno chiesto, per quando non può essere disegnata dal vivo
            posa = icona_hud.posa_chiesta if icona_hud else "busto"
            firma = hud_figura.firma(posa) if posa != "busto" else None
            if firma and firma != _piccole_usate.get(posa) and server_attivo() and not giochi_attivi.gioco_aperto()[0]:
                cartella = hud_figura.prepara(URL, posa=posa)
                if cartella:
                    icona_hud.usa_piccola(posa, cartella)
                    _piccole_usate[posa] = firma
        except Exception as e:  # noqa: BLE001
            log.warning("Figura sulla barra: %s", e)
        _rifai_figura.wait(90)
        _rifai_figura.clear()


def _classe(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(128)
    ctypes.windll.user32.GetClassNameW(hwnd, buf, 128)
    return buf.value


def _finestra_di_un_app(hwnd: int) -> bool:
    """Una finestra vera di un'altra app (non di Morgana, non la barra o il desktop), visibile e con un titolo."""
    u = ctypes.windll.user32
    if not hwnd or not u.IsWindowVisible(hwnd) or _classe(hwnd) in CLASSI_DI_SISTEMA:
        return False
    pid = ctypes.c_ulong()
    u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value != os.getpid() and u.GetWindowTextLengthW(hwnd) > 0


def metti_sopra_hud(hwnd: int) -> bool:
    """La finestra con il bordo di sotto appena sopra la testa della figura (vedi hud.Hud.metti_sopra)."""
    return bool(icona_hud and icona_hud.metti_sopra(hwnd))


def dopo_apertura(attesa: float = 6.0):
    """Morgana ha appena aperto un'app o un sito: compare seduta sulla barra e la finestra nuova (quella che va
    davanti) si mette sopra di lei, e da lì la segue quando cammina."""
    global _finestra_seguita
    if not (icona_hud and icona_hud.figura):
        return
    for _ in range(20):  # la finestra intera si sta togliendo di mezzo (va in sottofondo)
        if not _visibile:
            break
        time.sleep(0.1)
    if _visibile:
        return
    icona_hud.mostra()
    fine = time.time() + attesa
    while time.time() < fine:
        h = ctypes.windll.user32.GetForegroundWindow()
        if _finestra_di_un_app(h):
            time.sleep(0.6)  # molte app si sistemano da sole appena aperte: dopo, la si mette sopra di lei
            if metti_sopra_hud(h):
                _finestra_seguita = h
            return
        time.sleep(0.15)


def _dopo_la_camminata():
    if icona_hud.su_finestra:  # sta passeggiando sul bordo di una finestra: non si sposta niente
        return
    if _finestra_seguita and _finestra_di_un_app(_finestra_seguita):
        metti_sopra_hud(_finestra_seguita)
    if _visore_visibile:
        _metti_visore()


def hud_sposta(direzione: str) -> bool:
    """«destra», «sinistra», «centro», «tutto_destra», «tutto_sinistra»: cammina lungo la barra (False senza
    figura 3D)."""
    if not (icona_hud and icona_hud.figura):
        return False
    return icona_hud.sposta(direzione, poi=_dopo_la_camminata)


chat_piccola: mini_chat.MiniChat | None = None  # il riquadro per scriverle, sopra la figura (doppio clic su di lei)


def _mini_chat(apri: bool) -> str:
    if not chat_piccola:
        return "senza_figura"
    if not apri:
        era = chat_piccola.visibile
        chat_piccola.chiudi()
        return "fatto" if era else "gia_qui"
    if _visibile:
        return "aperta"
    era = chat_piccola.visibile
    return "senza_figura" if not chat_piccola.apri() else "gia_qui" if era else "fatto"


def _dove_visore() -> tuple[int, int, int, int] | None:
    """Il riquadro del Visore sopra di lei, se c'è: la mini chat gli si mette accanto."""
    from ctypes import wintypes

    if not visore_visibile():
        return None
    r = wintypes.RECT()
    ctypes.windll.user32.GetWindowRect(_hwnd_visore(), ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def hud_azione(cosa: str, app: str = "") -> str:
    """«siediti» sulla finestra davanti (o di quell'app), «siediti_barra» = piccola e seduta sulla barra, «piedi_barra» = piccola e in
    piedi, «alzati» = in piedi se è già lì, «grande» = a mezzo busto come prima, «barra» per tornare giù, «saluta», «libera» / «non_libera» =
    può alzarsi da sola oppure no, «chat» = la mini chat. Risponde fatto / senza_figura / senza_finestra / senza_posto / gia_qui / aperta."""
    if cosa in ("chat", "chat_via"):
        return _mini_chat(cosa == "chat")
    if not (icona_hud and icona_hud.figura):
        return "senza_figura"
    if cosa == "saluta":
        if _visibile:
            return "gia_qui"  # nella finestra intera saluta l'ologramma grande
        return "fatto" if icona_hud.saluta() else "senza_figura"
    if cosa in ("resta", "non_restare"):  # «resta sulla barra»: chi la tiene lì è main (vedi _hud_resta)
        return "fatto"
    if cosa == "barra":
        return "fatto" if icona_hud.torna_sulla_barra() else "gia_qui"
    if cosa in ("libera", "non_libera"):
        icona_hud.imposta_libera(cosa == "libera")
        return "fatto"
    if cosa == "alzati" and _visibile:  # nella finestra intera si alza la figura grande
        return "aperta"
    if cosa in ("siediti_barra", "piedi_barra", "alzati"):
        if cosa != "siediti_barra" and not icona_hud.figura.viva:  # il modello 3D sta solo seduto
            return "senza_figura"
        era_aperta = _visibile
        if era_aperta:  # dalla finestra intera a piccolina
            nascondi()
        fatto = icona_hud.siediti() if cosa == "siediti_barra" else icona_hud.in_piedi()
        _rifai_figura.set()
        return "fatto" if fatto or era_aperta else "gia_qui"
    if cosa == "grande":
        return "fatto" if not _visibile and icona_hud.torna_grande() else "gia_qui"
    from . import finestre

    if app:
        candidate = [f.hwnd for f in finestre.di_app(app)]
    else:
        davanti = ctypes.windll.user32.GetForegroundWindow()
        prima = finestre.finestra_precedente()
        candidate = ([davanti] if _finestra_di_un_app(davanti) else []) + ([prima.hwnd] if prima else [])
    if not candidate:
        return "senza_finestra"
    buona = next((h for h in candidate if icona_hud.c_e_posto(h)), 0)
    if not buona:
        return "senza_posto"
    if _visibile:
        nascondi()
    if app:
        finestre.porta_davanti(buona)
    return "fatto" if icona_hud.siediti_su(buona) else "senza_posto"


def schermo_occupato() -> bool:
    """C'è un gioco davanti, o un programma che copre tutto lo schermo (un film, una presentazione)?"""
    from . import giochi_attivi

    if giochi_attivi.gioco_davanti()[0]:
        return True
    h = ctypes.windll.user32.GetForegroundWindow()
    if not h or _classe(h) in CLASSI_DI_SISTEMA or not icona_hud or h == _hwnd():  # (a tutto schermo c'è lei: è lì che la guardano)
        return False
    r = hud.cornice(h)
    schermo = hud.MONITORINFO(cbSize=ctypes.sizeof(hud.MONITORINFO))
    if not hud.user32.GetMonitorInfoW(hud.user32.MonitorFromWindow(h, 2), ctypes.byref(schermo)):
        return False
    m = schermo.rcMonitor
    return r.left <= m.left and r.top <= m.top and r.right >= m.right and r.bottom >= m.bottom


def hud_grandezza(fattore: float) -> bool:
    if not (icona_hud and icona_hud.figura):
        return False
    icona_hud.ridimensiona(fattore)
    icona_hud.mostra()
    return True


def finestra_misura(hwnd: int, fattore: float) -> bool:
    """«Ingrandisci / rimpicciolisci la finestra»: un po' più grande o più piccola (sopra la figura, se c'è)."""
    return bool(icona_hud and icona_hud.misura_finestra(hwnd, fattore))


def hud_figura_attiva() -> bool:
    return bool(icona_hud and icona_hud.figura)


# --- «Spostati sull'altro schermo»: una finestra (la sua o quella davanti) passa a un altro monitor ------------------
def _schermi() -> list[dict]:
    """I monitor, da sinistra a destra: l'area utile (senza la barra delle applicazioni) e se è il principale."""
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32")  # funzioni proprie: i tipi impostati qui non toccano quelle degli altri moduli

    class INFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                    ("dwFlags", wintypes.DWORD)]

    Chiamata = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT),
                                  wintypes.LPARAM)
    user32.EnumDisplayMonitors.argtypes = [wintypes.HDC, ctypes.c_void_p, Chiamata, wintypes.LPARAM]
    user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(INFO)]
    schermi = []

    def uno(monitor, _dc, _rett, _dato):
        info = INFO()
        info.cbSize = ctypes.sizeof(INFO)
        if user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            r = info.rcWork
            schermi.append({"area": (r.left, r.top, r.right, r.bottom), "principale": bool(info.dwFlags & 1)})
        return True

    user32.EnumDisplayMonitors(None, None, Chiamata(uno), 0)
    return sorted(schermi, key=lambda s: (s["area"][0], s["area"][1]))


def _schermo_scelto(schermi: list[dict], attuale: int, quale: str) -> int | None:
    """Quale monitor: «altro» (il prossimo), «principale», «secondo», «terzo», «secondario», «destra», «sinistra»."""
    principale = next((i for i, s in enumerate(schermi) if s["principale"]), 0)
    altri = [i for i in range(len(schermi)) if i != principale]
    if quale == "principale":
        return principale
    if quale in ("secondo", "secondario", "terzo"):
        n = 1 if quale == "terzo" else 0
        return altri[n] if len(altri) > n else None
    if quale == "destra":
        return attuale + 1 if attuale + 1 < len(schermi) else None
    if quale == "sinistra":
        return attuale - 1 if attuale > 0 else None
    return (attuale + 1) % len(schermi)


def sposta_su_schermo(hwnd: int | None, quale: str = "altro") -> dict:
    """Porta la finestra (None = quella di Morgana, che si mostra se era in sottofondo) su un altro monitor, nella
    stessa posizione e grandezza (ridotta se non ci sta); se era a tutto schermo resta a tutto schermo."""
    from ctypes import wintypes

    from . import mani

    user32 = ctypes.WinDLL("user32")
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                    ctypes.c_int, wintypes.UINT]
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.IsZoomed.argtypes = [wintypes.HWND]
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    schermi = _schermi()
    if len(schermi) < 2:
        return {"ok": False, "messaggio": "Vedo un solo schermo collegato: non ho un altro monitor dove spostarmi."}
    if hwnd is None:
        if not _visibile:
            mostra()
        hwnd = _hwnd()
        if not hwnd:
            return {"ok": False, "messaggio": "Non trovo la mia finestra."}
        if finestra_pc.e_intero():  # a tutto schermo: si sposta la finestra di prima, e di là torna a tutto schermo
            finestra_pc.intero(False)
            try:
                return sposta_su_schermo(None, quale)
            finally:
                finestra_pc.intero(True)
    else:
        si, perche = mani.toccabile(hwnd)
        if not si:
            return {"ok": False, "messaggio": f"Quella finestra non la sposto: {perche}."}
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    cx, cy = (r.left + r.right) // 2, (r.top + r.bottom) // 2  # il monitor dove sta adesso: quello del suo centro
    attuale = next((i for i, s in enumerate(schermi)
                    if s["area"][0] <= cx < s["area"][2] and s["area"][1] <= cy < s["area"][3]), 0)
    scelto = _schermo_scelto(schermi, attuale, quale)
    if scelto is None:
        return {"ok": False, "messaggio": f"Non c'è uno schermo {'a ' + quale if quale in ('destra', 'sinistra') else quale}."}
    if scelto == attuale:
        return {"ok": True, "gia": True}
    grande = bool(user32.IsZoomed(hwnd))
    if grande:
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE: si sposta normale e poi torna a tutto schermo
        user32.GetWindowRect(hwnd, ctypes.byref(r))
    da, a = schermi[attuale]["area"], schermi[scelto]["area"]
    largo, alto = min(r.right - r.left, a[2] - a[0]), min(r.bottom - r.top, a[3] - a[1])
    x = min(max(a[0] + (r.left - da[0]), a[0]), a[2] - largo)
    y = min(max(a[1] + (r.top - da[1]), a[1]), a[3] - alto)
    user32.SetWindowPos(hwnd, None, x, y, largo, alto, 0x4 | 0x10)  # SWP_NOZORDER | SWP_NOACTIVATE
    if grande:
        user32.ShowWindow(hwnd, 3)  # SW_MAXIMIZE
    dove = ("sullo schermo principale" if schermi[scelto]["principale"] else
            "sullo schermo di destra" if scelto > attuale else "sullo schermo di sinistra")
    log.info("Finestra spostata %s (schermo %d di %d)", dove, scelto + 1, len(schermi))
    return {"ok": True, "dove": dove}


# --- Visore: il riquadro laterale, alto quanto lo schermo, che mostra ciò che chiedi in sottofondo ----------
# (notizie, meteo, mappe, video, siti, posta...). Resta sempre davanti, leggermente trasparente, finché non
# dici «chiudi il visore» o premi ✕. Le pagine di Morgana si vedono con la loro grafica; i siti esterni si
# aprono direttamente dentro, con una piccola barra per tornare, aprirli nel browser o chiudere.
VISORE_TITOLO, VISORE_LARGO = "Morgana Visore", 480
URL_VISORE = URL + "/?visore=1"
visore = None
_visore_visibile = False
_visore_esterno = False  # sta mostrando un sito invece della pagina di Morgana

BARRA_SITI = """
(() => {
  if (document.getElementById('morgana-barra')) return;
  const ospite = document.createElement('div'); ospite.id = 'morgana-barra';
  ospite.style.cssText = 'position:fixed;right:12px;bottom:12px;z-index:2147483647;';
  const ombra = ospite.attachShadow({ mode: 'closed' });
  ombra.innerHTML = `<style>
    div{display:flex;gap:6px;padding:6px;border-radius:14px;background:rgba(18,4,40,.88);
        box-shadow:0 0 0 1px rgba(103,232,249,.45),0 6px 24px rgba(0,0,0,.45);font:600 12px system-ui}
    button{border:0;border-radius:9px;padding:7px 10px;color:#f5f3ff;background:rgba(124,58,237,.55);cursor:pointer}
    button:hover{background:rgba(168,85,247,.85)}</style>
    <div><button id=t title="Torna a Morgana">◀ Morgana</button><button id=b title="Apri nel tuo browser">↗</button>
    <button id=c title="Chiudi il Visore">✕</button></div>`;
  ombra.getElementById('t').onclick = () => window.pywebview.api.torna();
  ombra.getElementById('b').onclick = () => window.pywebview.api.browser();
  ombra.getElementById('c').onclick = () => window.pywebview.api.chiudi();
  document.documentElement.appendChild(ospite);
})();
"""

# YouTube nel Visore: scelto un video, resta solo il video (niente titolo, commenti e consigliati sotto) e il Visore
# si stringe attorno a lui; tornando alla home o alla ricerca torna la pagina intera. YouTube cambia pagina senza
# ricaricarla, quindi si controlla l'indirizzo di continuo.
SCRIPT_YOUTUBE = """
(() => {
  if (window.__morganaVideo) return;
  window.__morganaVideo = true;
  const stile = document.createElement('style');
  stile.textContent = `
    html.morgana-video, html.morgana-video body { overflow: hidden !important; background: #000 !important; }
    html.morgana-video #movie_player { position: fixed !important; inset: 0 !important; width: 100vw !important;
      height: 100vh !important; max-height: none !important; z-index: 2147483000 !important; background: #000 !important; }
    html.morgana-video #movie_player .html5-video-container, html.morgana-video #movie_player video {
      width: 100vw !important; height: 100vh !important; left: 0 !important; top: 0 !important; object-fit: contain !important; }
    html.morgana-video #masthead-container, html.morgana-video #secondary, html.morgana-video #below,
    html.morgana-video ytd-popup-container { visibility: hidden !important; }
    html.morgana-video #morgana-barra { top: 8px !important; bottom: auto !important; opacity: 0; transition: opacity .2s; }
    html.morgana-video #morgana-barra:hover { opacity: 1; }`;
  document.documentElement.appendChild(stile);
  let detto = '';
  const controlla = () => {
    const video = location.pathname === '/watch';
    const shorts = location.pathname.startsWith('/shorts/');  // video verticali: il riquadro si fa stretto e alto
    document.documentElement.classList.toggle('morgana-video', video);
    const stato = video || shorts ? location.href : 'pagina';
    const api = window.pywebview && window.pywebview.api;
    if (stato === detto || !api || !api.video) return;
    detto = stato;
    api.video(video || shorts, location.href);
    setTimeout(() => window.dispatchEvent(new Event('resize')), 400);  // il lettore ricalcola i comandi
  };
  document.addEventListener('yt-navigate-finish', controlla);
  setInterval(controlla, 600);
  controlla();
})();
"""

# Quanto è grande il Visore e quanto si vede sotto, secondo ciò che mostra (pixel della pagina, opacità 0-255).
# Le misure sono in proporzione allo schermo; «più grande» / «più piccola» le corregge, e Morgana si ricorda la
# correzione per quel tipo di contenuto. Con il mouse sopra diventa del tutto opaco: si legge bene e si clicca sicuri.
SITI_LARGHI = ("mail.google.", "outlook.", "calendar.google.", "docs.google.", "drive.google.", "web.whatsapp.",
               "mail.yahoo.", "mail.libero.", "webmail", "posta.", "mail.")
# film e dirette: il riquadro prende la forma del video (16:9), più grande di un video di YouTube
SITI_VIDEO = ("netflix.com", "primevideo.com", "disneyplus.com", "raiplay.it", "twitch.tv", "vimeo.com",
              "dailymotion.com", "mediasetinfinity.", "crunchyroll.com", "paramountplus.com", "kick.com")
SITI_MAPPE = ("google.com/maps", "google.it/maps", "maps.google.", "openstreetmap.org", "waze.com", "bing.com/maps")
# quanto si vede sotto (0-255): poco nelle pagine di Morgana; i siti da leggere (la posta, i documenti) quasi pieni,
# se no il testo si confonde con quello che c'è dietro; con il mouse sopra: 255
OPACITA = {"pagina": 222, "sito": 246, "posta": 252, "video": 230}

# Bordi e angoli del Visore da trascinare con il mouse, come una finestra normale (in tutte le pagine, anche nei
# siti). Il riquadro non ha la cornice di Windows, quindi lo ridimensiona la pagina: tiene il puntatore anche fuori
# dalla finestra e manda la nuova misura a Morgana, che alla fine se la ricorda per quel tipo di contenuto.
MANIGLIE = """
(() => {
  if (window.__morganaManiglie) return;
  window.__morganaManiglie = true;
  const ospite = document.createElement('div');
  ospite.style.cssText = 'position:fixed;inset:0;pointer-events:none;z-index:2147483646;';
  const ombra = ospite.attachShadow({ mode: 'closed' });
  // bordi larghi 10 pixel e angoli di 24, come quelli delle finestre di Windows; avvicinando il mouse al bordo
  // si accendono gli angoli, così si vede dove prenderlo
  const lati = { s: 'left:0;top:24px;bottom:24px;width:10px;cursor:ew-resize', d: 'right:0;top:24px;bottom:24px;width:10px;cursor:ew-resize',
    a: 'top:0;left:24px;right:24px;height:10px;cursor:ns-resize', b: 'bottom:0;left:24px;right:24px;height:10px;cursor:ns-resize',
    as: 'top:0;left:0;width:24px;height:24px;cursor:nwse-resize', bd: 'bottom:0;right:0;width:24px;height:24px;cursor:nwse-resize',
    ad: 'top:0;right:0;width:24px;height:24px;cursor:nesw-resize', bs: 'bottom:0;left:0;width:24px;height:24px;cursor:nesw-resize' };
  const bordi = { as: 'border-width:3px 0 0 3px', ad: 'border-width:3px 3px 0 0', bs: 'border-width:0 0 3px 3px', bd: 'border-width:0 3px 3px 0' };
  ombra.innerHTML = `<style>
      .m{position:fixed;pointer-events:auto;touch-action:none}
      .m:hover{background:rgba(103,232,249,.22)}
      .m[data-l$="s"]:not([data-l="s"])::after,.m[data-l$="d"]:not([data-l="d"])::after{content:"";position:absolute;inset:3px;
        border:0 solid rgba(103,232,249,.95);border-radius:3px;opacity:0;transition:opacity .15s}
      :host(.vicino) .m::after{opacity:1}
    </style>`
    + Object.entries(lati).map(([l, s]) => `<div class="m" data-l="${l}" title="Trascina per ingrandire o rimpicciolire" style="${s}"></div>`).join('');
  const stile = document.createElement('style');  // gli angoli: due lati accesi ciascuno, come una cornice
  stile.textContent = Object.entries(bordi).map(([l, b]) => `.m[data-l="${l}"]::after{${b}}`).join('');
  ombra.appendChild(stile);
  // il mouse vicino al bordo (a meno di 40 pixel): gli angoli si accendono
  document.addEventListener('mousemove', (e) => {
    const vicino = e.clientX < 40 || e.clientY < 40 || innerWidth - e.clientX < 40 || innerHeight - e.clientY < 40;
    ospite.classList.toggle('vicino', vicino);
  }, { passive: true });
  document.addEventListener('mouseleave', () => ospite.classList.remove('vicino'));
  ombra.addEventListener('pointerdown', async (e) => {
    const lato = e.target.dataset && e.target.dataset.l;
    if (e.button !== 0) return;
    const api = window.pywebview && window.pywebview.api;
    if (!lato || !api || !api.inizia_ridimensiona) return;
    e.preventDefault();
    const maniglia = e.target;
    try { maniglia.setPointerCapture(e.pointerId); } catch (_) { /* senza: va lo stesso finché il mouse è dentro */ }
    const k = window.devicePixelRatio || 1, x0 = e.screenX * k, y0 = e.screenY * k;
    const r = await api.inizia_ridimensiona();
    if (!r) return;
    let ultimo = null, libero = true;
    const muovi = (ev) => {
      const dx = ev.screenX * k - x0, dy = ev.screenY * k - y0;
      let w = r[2] + (lato.includes('d') ? dx : lato.includes('s') ? -dx : 0);
      let h = r[3] + (lato.includes('b') ? dy : lato.includes('a') ? -dy : 0);
      w = Math.max(320 * k, w); h = Math.max(200 * k, h);
      const x = lato.includes('s') ? r[0] + r[2] - w : r[0], y = lato.includes('a') ? r[1] + r[3] - h : r[1];
      ultimo = [x, y, w, h].map(Math.round);
      if (libero) { libero = false; requestAnimationFrame(() => api.ridimensiona(...ultimo).finally(() => { libero = true; })); }
    };
    const fine = () => {
      maniglia.removeEventListener('pointermove', muovi);
      maniglia.removeEventListener('pointerup', fine);
      maniglia.removeEventListener('pointercancel', fine);
      api.fine_ridimensiona(...(ultimo || r));
    };
    maniglia.addEventListener('pointermove', muovi);
    maniglia.addEventListener('pointerup', fine);
    maniglia.addEventListener('pointercancel', fine);
  });
  document.documentElement.appendChild(ospite);
  // in basso a sinistra: − e + per rimpicciolire o ingrandire con un clic (Morgana se lo ricorda per quel tipo
  // di contenuto: la posta, i video, le mappe...)
  const misura = document.createElement('div');
  misura.style.cssText = 'position:fixed;left:12px;bottom:12px;z-index:2147483647;';
  const om = misura.attachShadow({ mode: 'closed' });
  om.innerHTML = `<style>
      div{display:flex;gap:4px;padding:4px;border-radius:12px;background:rgba(18,4,40,.82);opacity:.55;transition:opacity .15s;
          box-shadow:0 0 0 1px rgba(103,232,249,.4),0 4px 16px rgba(0,0,0,.4);font:700 15px system-ui}
      div:hover{opacity:1}
      button{width:30px;height:28px;border:0;border-radius:8px;color:#f5f3ff;background:rgba(124,58,237,.55);cursor:pointer;line-height:1}
      button:hover{background:rgba(168,85,247,.9)}</style>
    <div><button id=meno title="Più piccola">−</button><button id=piu title="Più grande">+</button></div>`;
  const chiedi = (f) => { const api = window.pywebview && window.pywebview.api; if (api && api.misura) api.misura(f); };
  om.getElementById('meno').onclick = () => chiedi(0.85);
  om.getElementById('piu').onclick = () => chiedi(1.18);
  document.documentElement.appendChild(misura);
})();
"""
TIPI_VIDEO = {"youtube_video", "shorts", "video_sito", "youtube", "video"}  # qui la correzione tiene la forma


class ApiVisore:
    """Ciò che la barra dei siti (e la pagina del Visore) possono chiedere a Morgana."""

    def torna(self):
        global _visore_esterno
        _visore_esterno = False
        _misura_pagina()
        visore.load_url(URL_VISORE)
        if _visore_visibile:
            _metti_visore()

    def browser(self):
        import webbrowser

        indirizzo = visore.get_current_url()
        if indirizzo and not indirizzo.startswith(URL):
            webbrowser.open(indirizzo)
            nascondi_visore()

    def chiudi(self):
        nascondi_visore()

    def misura(self, fattore=1.0):
        """I tasti − e + del Visore: più piccolo o più grande, ricordato per quel tipo di contenuto."""
        try:
            cambia_misura_visore(float(fattore))
        except Exception as e:  # noqa: BLE001
            log.warning("Visore: misura non cambiata: %s", e)

    def adatta(self, alto=None, largo=None, modo="pagina", tipo="pagina", esatto=False):
        """La pagina dice quanto spazio le serve: un video la sua forma, una lista quanto è lunga, le notizie tutta
        l'altezza. `tipo`: cosa mostra (per ricordare le correzioni); `esatto`: l'altezza è quella del contenuto."""
        global _visore_alto, _visore_largo, _visore_opacita, _visore_tipo, _alto_esatto
        nuovo = (None if alto in (None, "pieno") else int(alto), int(largo) if largo else VISORE_LARGO,
                 OPACITA.get(modo, OPACITA["pagina"]), tipo or "pagina", bool(esatto))
        if nuovo == (_visore_alto, _visore_largo, _visore_opacita, _visore_tipo, _alto_esatto):
            return  # la pagina ripete la stessa misura (succede mentre si carica): niente da spostare
        _visore_alto, _visore_largo, _visore_opacita, _visore_tipo, _alto_esatto = nuovo
        if _visore_visibile:
            _metti_visore()

    def inizia_ridimensiona(self):
        """L'utente ha preso un bordo del Visore con il mouse: dove e quanto è grande adesso (pixel dello schermo)."""
        global _ridimensiono
        from ctypes import wintypes

        r = wintypes.RECT()
        hwnd = _hwnd_visore()
        if not hwnd or not ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(r)):
            return None
        _ridimensiono = time.time()  # intanto le pagine non lo rimettono della loro misura
        return [r.left, r.top, r.right - r.left, r.bottom - r.top]

    def ridimensiona(self, x, y, largo, alto):
        from ctypes import wintypes

        u = ctypes.WinDLL("user32")
        u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [ctypes.c_uint]
        u.SetWindowPos(_hwnd_visore(), -1, int(x), int(y), int(largo), int(alto), 0x10 | 0x4000)

    def fine_ridimensiona(self, x, y, largo, alto):
        """Lasciato il bordo: questa misura vale da ora per questo tipo di contenuto (i video di YouTube, la posta...)."""
        global _ridimensiono
        self.ridimensiona(x, y, largo, alto)
        _ridimensiono = 0.0
        scala = ctypes.windll.user32.GetDpiForSystem() / 96 or 1.0
        manuali = _manuali()
        manuali[_visore_tipo] = [round(largo / scala), round(alto / scala)]
        main.memoria.imposta("visore_manuale", json.dumps(manuali))
        log.info("Visore: misura scelta dall'utente per %s: %s", _visore_tipo, manuali[_visore_tipo])

    def video(self, attivo=True, indirizzo=""):
        """YouTube nel Visore: scelto un video, il riquadro prende la sua forma (16:9, o verticale per gli Shorts);
        tornando alla pagina, quella."""
        global _url_visore
        if indirizzo:
            _url_visore = indirizzo  # YouTube cambia pagina senza ricaricarla: l'indirizzo lo dice lo script
        _imposta_misura(*_misura_sito(indirizzo or "https://www.youtube.com/"))
        if _visore_visibile:
            _metti_visore()


def _hwnd_visore() -> int:
    return ctypes.windll.user32.FindWindowW(None, VISORE_TITOLO)


_visore_alto = None  # altezza chiesta dalla pagina (pixel della pagina); None = tutta l'altezza dello schermo
_visore_largo: int | str = VISORE_LARGO  # larghezza (pixel della pagina); "largo" = più di metà schermo (es. la posta)
_visore_opacita = OPACITA["pagina"]
_visore_tipo = "pagina"  # cosa mostra: «mappa», «scheda», «youtube_video», «posta», «sito»... (per le correzioni)
_alto_esatto = False  # l'altezza è quella del contenuto (una lista): «più grande» allora allarga soltanto
# quando l'utente ha preso un bordo con il mouse (0 = no): intanto nessuno lo rimette della misura automatica (al massimo
# per 20 secondi, se la fine del trascinamento andasse persa)
_ridimensiono = 0.0
_visore_alfa = 0  # l'opacità messa adesso (cambia con il mouse sopra)
_url_visore = ""  # cosa mostra (per capire «chiudi YouTube»): l'indirizzo del sito, o "" per le pagine di Morgana

VIDEO_IN_PAGINA = """
(() => {  // i video che si vedono nella pagina di YouTube, nell'ordine in cui compaiono (home, ricerca, consigliati)
  const per_id = new Map();
  for (const a of document.querySelectorAll('a[href*="/watch?v="]')) {
    const id = ((a.getAttribute('href') || '').match(/[?&]v=([\\w-]{11})/) || [])[1];
    const r = a.getBoundingClientRect();
    if (!id || (!r.width && !r.height)) continue;
    // il titolo sta sul link del titolo (la miniatura ha solo la durata)
    const titolo = (a.getAttribute('title') || (/video-title/.test(a.id) ? a.textContent : '')
      || a.querySelector('#video-title, [id^=video-title]')?.textContent || '').trim();
    if (!per_id.has(id)) per_id.set(id, { id, titolo });
    else if (!per_id.get(id).titolo && titolo) per_id.get(id).titolo = titolo;
  }
  return [...per_id.values()].slice(0, 40).map((v) => ({ id: v.id, titolo: v.titolo.slice(0, 120) }));
})()
"""


def indirizzo_visore() -> str:
    """Cosa mostra il Visore adesso: l'indirizzo del sito, "morgana" per le sue pagine, "" se è chiuso."""
    if not _visore_visibile:
        return ""
    return _url_visore if _visore_esterno else "morgana"


def video_numero(n: int) -> str:
    """Fa partire il video numero n (1 = il primo, -1 = l'ultimo) tra quelli della pagina di YouTube nel Visore.
    Restituisce il titolo, "" se non c'è."""
    if visore is None or not _visore_visibile or "youtube" not in _url_visore:
        return ""
    video = visore.evaluate_js(VIDEO_IN_PAGINA) or []
    if not video or abs(n) > len(video) or n == 0:
        return ""
    scelto = video[n - 1] if n > 0 else video[n]
    visore_web(f"https://www.youtube.com/watch?v={scelto['id']}")
    return scelto["titolo"] or "il video"


def _misura_pagina():
    """Le pagine di Morgana (notizie, meteo...): stretto; poi la pagina stessa chiede la misura che le serve."""
    _imposta_misura(VISORE_LARGO, None, OPACITA["pagina"], "pagina")


def _imposta_misura(largo, alto, opacita, tipo, esatto=False):
    global _visore_largo, _visore_alto, _visore_opacita, _visore_tipo, _alto_esatto
    _visore_largo, _visore_alto, _visore_opacita, _visore_tipo, _alto_esatto = largo, alto, opacita, tipo, esatto


def _schermo() -> tuple[int, int]:
    """Lo spazio utile dello schermo (senza la barra delle applicazioni), in pixel della pagina."""
    scala = ctypes.windll.user32.GetDpiForSystem() / 96 or 1.0
    try:
        area = icona_hud.area()
        return int((area.right - area.left) / scala), int((area.bottom - area.top) / scala)
    except Exception:
        return 1920, 1040


def _tra(valore: float, minimo: int, massimo: int) -> int:
    return int(max(minimo, min(massimo, valore)))


def _misura_sito(indirizzo: str) -> tuple[int, int | None, int, str]:
    """(larghezza, altezza o None = tutto lo schermo, opacità, tipo) per un sito, in proporzione allo schermo:
    un video di YouTube con la sua forma, gli Shorts stretti e alti, film e dirette più grandi, mappe larghe e alte,
    posta e documenti larghi come nel browser, il resto (articoli, pagine) di media misura."""
    pezzi = urlparse(indirizzo or "")
    host, percorso = (pezzi.hostname or "").lower(), pezzi.path or ""
    w, h = _schermo()
    if "youtube.com" in host and percorso == "/watch":
        largo = _tra(w * 0.42, 640, 1100)
        return largo, round(largo * 9 / 16), OPACITA["video"], "youtube_video"
    if "youtube.com" in host and percorso.startswith("/shorts/"):
        alto = _tra(h * 0.82, 560, 1000)
        return round(alto * 9 / 16), alto, OPACITA["video"], "shorts"
    # la pagina del film o del canale, non la home (su Netflix solo mentre guardi: il catalogo è una pagina normale)
    if any(s in host for s in SITI_VIDEO) and percorso.strip("/") and ("netflix" not in host
                                                                       or percorso.startswith("/watch")):
        largo = _tra(w * 0.55, 800, 1400)
        return largo, round(largo * 9 / 16) + 56, OPACITA["video"], "video_sito"  # + la barra del sito
    if any(s in host + percorso for s in SITI_MAPPE):
        return _tra(w * 0.6, 900, 1500), _tra(h * 0.82, 600, 1100), OPACITA["sito"], "mappe_sito"
    if any(host.startswith(s) or s in host for s in SITI_LARGHI):
        # la posta e i documenti: larghi come nel browser, alti quanto basta per una ventina di righe (non tutto
        # lo schermo, così sotto resta Morgana e intorno il resto)
        return _tra(w * 0.55, 900, 1180), _tra(h * 0.72, 560, 860), OPACITA["posta"], "posta"
    return _tra(w * 0.45, 760, 1000), _tra(h * 0.78, 560, 920), OPACITA["sito"], "sito"


def _correzioni() -> dict:
    """Le correzioni dell'utente per tipo di contenuto («più grande» sui video = 1.25...)."""
    try:
        return json.loads(main.memoria.leggi("visore_scala") or "{}")
    except Exception:
        return {}


def _manuali() -> dict:
    """Le misure scelte dall'utente trascinando i bordi, per tipo di contenuto: {tipo: [largo, alto]} (pixel della pagina)."""
    try:
        return json.loads(main.memoria.leggi("visore_manuale") or "{}")
    except Exception:
        return {}


def cambia_misura_visore(fattore: float) -> str:
    """«Più grande» (1.25), «più piccola» (0.8), «misura normale» (0): per quello che mostra adesso, e Morgana se lo
    ricorda per la prossima volta. Restituisce la frase da dire ("" se il Visore è chiuso)."""
    if not _visore_visibile:
        return ""
    manuali = _manuali()
    if _visore_tipo in manuali:  # una misura scelta con il mouse: si corregge quella (o si toglie con «normale»)
        if fattore:
            w, h = _schermo()
            largo, alto = manuali[_visore_tipo]
            manuali[_visore_tipo] = [min(w, round(largo * fattore)), min(h, round(alto * fattore))]
        else:
            manuali.pop(_visore_tipo)
        main.memoria.imposta("visore_manuale", json.dumps(manuali))
        if not fattore:
            correzioni = _correzioni()
            correzioni.pop(_visore_tipo, None)
            main.memoria.imposta("visore_scala", json.dumps(correzioni))
            _metti_visore()
            return "Ecco, misura normale."
        _metti_visore()
        return f"Ecco, {'più grande' if fattore > 1 else 'più piccola'}: me lo ricordo per {NOMI_TIPI.get(_visore_tipo, 'questo')}."
    correzioni = _correzioni()
    prima = correzioni.get(_visore_tipo, 1.0)
    dopo = 1.0 if not fattore else round(max(0.5, min(2.2, prima * fattore)), 2)
    if dopo == prima and fattore:
        return "È già " + ("al massimo." if fattore > 1 else "al minimo.")
    correzioni[_visore_tipo] = dopo
    main.memoria.imposta("visore_scala", json.dumps(correzioni))
    _metti_visore()
    if not fattore:
        return "Ecco, misura normale."
    return f"Ecco, {'più grande' if fattore > 1 else 'più piccola'}: me lo ricordo per {NOMI_TIPI.get(_visore_tipo, 'questo')}."


NOMI_TIPI = {"youtube_video": "i video di YouTube", "shorts": "gli Shorts", "video_sito": "film e dirette",
             "mappe_sito": "le mappe", "posta": "la posta", "sito": "i siti", "mappa": "le mappe",
             "scheda": "le spiegazioni", "lettura": "le letture", "youtube": "i video", "video": "i video",
             "immagine": "le immagini", "notizie": "le notizie", "meteo": "il meteo", "trading": "il trading",
             "cucina": "le ricette", "codice": "le app", "modello3d": "i modelli 3D", "lista": "le liste",
             "agenda": "l'agenda", "testo": "i messaggi"}


def _posto_visore() -> tuple[int, int, int, int]:
    """Sul lato dell'icona: sotto l'icona se è in alto, sopra se è in basso. Della misura giusta per ciò che mostra
    (con la correzione dell'utente per quel tipo), mai più grande dello schermo."""
    icona_hud.torna_sulla_barra(subito=True)  # il Visore si apre sopra di lei: sulla barra c'è posto
    x_icona, y_icona, lato, _, angolo = icona_hud.rettangolo()
    area = icona_hud.area()
    scala = ctypes.windll.user32.GetDpiForSystem() / 96 or 1.0
    margine, stacco = int(14 * scala), int(10 * scala)
    larghezza_schermo = area.right - area.left
    correzione = _correzioni().get(_visore_tipo, 1.0)
    manuale = _manuali().get(_visore_tipo)  # la misura che l'utente ha scelto trascinando i bordi
    voluto = _visore_largo if isinstance(_visore_largo, (int, float)) else VISORE_LARGO
    largo = int(manuale[0] * scala) if manuale else int(voluto * correzione * scala)
    largo = min(largo, larghezza_schermo - 2 * margine)
    figura = bool(icona_hud.figura)
    if figura:  # la figura sulla barra: il Visore si apre sopra di lei, centrato su di lei
        cx, y_icona = icona_hud.punto_sopra()
        lato = 0
    posto_x = (lambda w: int(min(area.right - w - margine, max(area.left + margine, cx - w / 2)))) if figura else (
        lambda w: area.left + margine if angolo.endswith("s") else area.right - w - margine)
    x = posto_x(largo)
    if angolo.startswith("a") and not figura:
        cima, fondo = y_icona + lato + stacco, area.bottom - margine
    else:
        cima, fondo = area.top + margine, y_icona - stacco
    disponibile = max(200, fondo - cima)
    if manuale:
        alto = max(160, min(disponibile, int(manuale[1] * scala)))
    elif _visore_alto is None:  # tutta l'altezza; «più piccola» la accorcia anche
        alto = disponibile if correzione >= 1 else max(240, int(disponibile * correzione))
    else:
        # un video tiene la sua forma; una lista resta alta quanto è lunga (si allarga soltanto)
        alto = int(_visore_alto * (1 if _alto_esatto else correzione) * scala)
        if _visore_tipo in TIPI_VIDEO and alto > disponibile:  # non ci sta in altezza: più stretto, stessa forma
            largo = int(largo * disponibile / alto)
            x = posto_x(largo)
        alto = max(160, min(disponibile, alto))
    y = cima if angolo.startswith("a") and not figura else fondo - alto  # vicino all'icona (sopra la figura)
    return x, y, largo, alto


def mostra_visore():
    """Mostra il Visore (sempre davanti, senza rubare la tastiera finché non ci clicchi)."""
    global _visore_esterno
    if visore is None:
        return
    if _visore_esterno:  # stava mostrando un sito: si torna alla pagina di Morgana per il contenuto nuovo
        _visore_esterno = False
        _misura_pagina()
        visore.load_url(URL_VISORE)
    _metti_visore()


def visore_web(indirizzo: str):
    """Un sito (posta, un articolo...) direttamente dentro il Visore, alto quanto lo schermo."""
    global _visore_esterno, _url_visore
    if visore is None:
        return
    _visore_esterno, _url_visore = True, indirizzo
    _imposta_misura(*_misura_sito(indirizzo))  # già della misura giusta (un video di YouTube: la sua forma)
    visore.load_url(indirizzo)
    _metti_visore()


def _metti_visore():
    global _visore_visibile, _visore_alfa
    from ctypes import wintypes

    u = ctypes.WinDLL("user32")
    u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [ctypes.c_uint]
    u.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_ubyte, wintypes.DWORD]
    hwnd = _hwnd_visore()
    if not hwnd or time.time() - _ridimensiono < 20:  # mentre l'utente trascina un bordo la misura la decide lui
        return
    x, y, largo, alto = _posto_visore()
    # leggermente trasparente (tutta la finestra: le pagine web non sanno essere trasparenti da sole)
    u.SetWindowLongW(hwnd, -20, u.GetWindowLongW(hwnd, -20) | 0x80000 | 0x80)  # WS_EX_LAYERED | WS_EX_TOOLWINDOW
    _visore_alfa = _visore_opacita
    u.SetLayeredWindowAttributes(hwnd, 0, _visore_alfa, 2)  # LWA_ALPHA
    u.SetWindowPos(hwnd, -1, x, y, largo, alto, 0x10 | 0x4000)  # sempre davanti, senza attivarlo
    u.ShowWindowAsync(hwnd, 4)  # SW_SHOWNOACTIVATE
    _visore_visibile = True
    mostra_hud()  # l'icona resta accanto finché il Visore è aperto


def nascondi_visore():
    global _visore_visibile, _visore_esterno, _url_visore
    if _visore_visibile:
        _visore_visibile = False
        try:  # la telecamera delle mani non resta accesa in una finestra nascosta
            visore.evaluate_js("window.fermaMani && window.fermaMani(); 0")
        except Exception:
            pass
        ctypes.windll.user32.ShowWindowAsync(_hwnd_visore(), 0)
        if _visore_esterno:  # un video o un sito: si torna alla pagina di Morgana, così il video si ferma davvero
            _visore_esterno, _url_visore = False, ""
            _misura_pagina()
            visore.load_url(URL_VISORE)


def visore_visibile() -> bool:
    # ridotto a icona (per esempio con «mostra il desktop»): per Morgana è chiuso, e chiedendolo di nuovo si riapre
    return _visore_visibile and not ctypes.windll.user32.IsIconic(_hwnd_visore())


def _visore_caricato():
    """Ogni pagina caricata nel Visore: sui siti esterni si aggiunge la barra di Morgana e il riquadro prende la
    misura adatta al sito (ci si può arrivare anche cliccando, ad esempio da una notizia alla posta)."""
    global _url_visore
    try:
        indirizzo = visore.get_current_url() or ""
        visore.evaluate_js(MANIGLIE)  # i bordi da trascinare, su ogni pagina (anche quelle di Morgana)
        if indirizzo and not indirizzo.startswith(URL):
            _url_visore = indirizzo  # anche quando ci si arriva cliccando (da una notizia alla posta...)
            visore.evaluate_js(BARRA_SITI)
            if "youtube.com" in (urlparse(indirizzo).hostname or ""):
                visore.evaluate_js(SCRIPT_YOUTUBE)
            misura = _misura_sito(indirizzo)
            if misura[3] not in ("youtube_video", "shorts"):  # sui video di YouTube decide il suo script
                if misura != (_visore_largo, _visore_alto, _visore_opacita, _visore_tipo):
                    _imposta_misura(*misura)
                    if _visore_visibile:
                        _metti_visore()
    except Exception as e:
        log.debug("Visore: barra non aggiunta: %s", e)


TESTO_PAGINA = """
(() => {
  const gmail = [...document.querySelectorAll('.a3s')].map((m) => m.innerText).join('\\n\\n');  // le email aperte
  const parte = document.querySelector('article') || document.querySelector('[role=main]') || document.querySelector('main')
    || document.body;
  return (gmail.trim() || parte.innerText || '').slice(0, 60000);
})()
"""


def pagina_visore() -> dict:
    """Cosa mostra il Visore adesso: indirizzo, titolo e testo (per «leggimi questa pagina», «riassumi questo video»)."""
    if visore is None or not _visore_visibile:
        return {}
    indirizzo = visore.get_current_url() or ""
    if indirizzo.startswith(URL):
        return {"indirizzo": "", "testo": visore.evaluate_js("document.getElementById('pannello-corpo').innerText") or ""}
    return {"indirizzo": indirizzo, "titolo": visore.evaluate_js("document.title") or "",
            "testo": visore.evaluate_js(TESTO_PAGINA) or "",
            "pronta": visore.evaluate_js("document.readyState") == "complete"}


CASELLA_GMAIL = """
(() => {
  const host = location.hostname;
  if (host === 'accounts.google.com') return { gmail: true, accesso: true, righe: [] };
  if (!/(^|\\.)mail\\.google\\.com$/.test(host)) return { gmail: false, righe: [] };
  const tab = document.querySelector('[role=tab][aria-selected=true]');
  const scheda = tab ? (tab.getAttribute('aria-label') || tab.innerText || '') : '';
  const righe = [...document.querySelectorAll('tr.zA')].slice(0, 50).map((r) => {
    const t = (sel) => ((r.querySelector(sel) || {}).innerText || '').trim();
    const chi = r.querySelector('[email]');
    const ora = r.querySelector('.xW span[title]') || r.querySelector('.xW span');
    return {
      mittente: ((chi && (chi.getAttribute('name') || chi.innerText)) || t('.yX') || '').trim().slice(0, 80),
      indirizzo: ((chi && chi.getAttribute('email')) || '').trim().toLowerCase().slice(0, 120),
      oggetto: (t('.bog') || t('.y6')).slice(0, 200),
      anteprima: t('.y2').replace(/^[\\s\\-\\u2013\\u2014]+/, '').slice(0, 200),
      ora: ora ? ora.innerText.trim() : '',
      non_letta: r.classList.contains('zE'),
      stella: !!r.querySelector('.T-KT-Jp'),
    };
  }).filter((x) => x.mittente || x.oggetto);
  return { gmail: true, accesso: false, scheda: scheda.trim().split('\\n')[0].slice(0, 40), righe };
})()
"""


def casella_visore() -> dict:
    """La casella di Gmail aperta nel Visore, letta dalla pagina (posta.py): le righe dell'elenco (chi, indirizzo,
    oggetto, anteprima, ora, da leggere, stella), la scheda (Principale, Promozioni…) e se chiede di accedere.
    {} se il Visore è chiuso o mostra altro."""
    if visore is None or not _visore_visibile or not _visore_esterno:
        return {}
    return visore.evaluate_js(CASELLA_GMAIL) or {}


def _sorveglia_visore():
    """Con il mouse sopra il Visore è del tutto opaco (si legge e si clicca bene); altrimenti lascia intravedere
    ciò che c'è sotto."""
    global _visore_alfa
    from ctypes import wintypes

    u = ctypes.WinDLL("user32")
    u.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_ubyte, wintypes.DWORD]
    punto, rettangolo = wintypes.POINT(), wintypes.RECT()
    while True:
        time.sleep(0.15)
        if not _visore_visibile:
            continue
        hwnd = _hwnd_visore()
        if not hwnd or not u.GetCursorPos(ctypes.byref(punto)) or not u.GetWindowRect(hwnd, ctypes.byref(rettangolo)):
            continue
        sopra = rettangolo.left <= punto.x < rettangolo.right and rettangolo.top <= punto.y < rettangolo.bottom
        voluto = 255 if sopra else _visore_opacita
        if voluto != _visore_alfa:
            _visore_alfa = voluto
            u.SetLayeredWindowAttributes(hwnd, 0, voluto, 2)


def _icona_spostata(angolo: str):
    if icona_hud and icona_hud.figura:  # la figura trascinata lungo la barra: Visore e finestra la seguono
        _dopo_la_camminata()
    elif _visore_visibile:
        _metti_visore()  # il Visore segue l'icona sul suo lato


def esci(motivo: str = "icona → Esci o richiesta vocale"):
    log.info("Morgana si spegne (%s)", motivo)
    if icona:
        icona.stop()
    os._exit(0)


def _chiudendo():
    """La X nasconde la finestra invece di chiudere Morgana."""
    global _visibile
    _visibile = False
    threading.Thread(target=lambda: (time.sleep(0.05), nascondi()), daemon=True).start()
    return False


# Avvio con Windows: un'attività di Windows «all'accesso» parte appena l'utente entra. Il collegamento nella cartella
# Esecuzione automatica invece aspetta in fila dietro agli altri programmi che partono da soli (uno alla volta, e
# alcuni ci mettono mezzo minuto): Morgana arrivava 1,5-3 minuti dopo l'accensione.
ATTIVITA_AVVIO = "Morgana"
_avvio_attivita: bool | None = None  # c'è l'attività? (letto una volta: il menu lo chiede spesso)


def _attivita_avvio_presente() -> bool:
    global _avvio_attivita
    if _avvio_attivita is None:
        try:
            _avvio_attivita = subprocess.run(["schtasks", "/query", "/tn", ATTIVITA_AVVIO], capture_output=True,
                                             creationflags=SENZA_FINESTRA, timeout=20).returncode == 0
        except (OSError, subprocess.SubprocessError):
            _avvio_attivita = False
    return _avvio_attivita


def avvio_windows_attivo() -> bool:
    return AVVIO_WINDOWS.exists() or _attivita_avvio_presente()


def _crea_attivita_avvio() -> bool:
    """L'attività «all'accesso» di questo utente (senza permessi da amministratore), a priorità normale e senza
    limite di durata (quelle predefinite girano più piano e si fermano dopo 3 giorni)."""
    def q(testo) -> str:
        return str(testo).replace("'", "''")

    pythonw = config.BASE / ".venv" / "Scripts" / "pythonw.exe"
    comando = (
        "$ErrorActionPreference='Stop';$u=\"$env:USERDOMAIN\\$env:USERNAME\";"
        f"$a=New-ScheduledTaskAction -Execute '{q(pythonw if pythonw.exists() else Path(sys.executable))}' "
        f"-Argument '-m morgana.app' -WorkingDirectory '{q(config.BASE)}';"
        "$t=New-ScheduledTaskTrigger -AtLogOn -User $u;"
        "$p=New-ScheduledTaskPrincipal -UserId $u -LogonType Interactive -RunLevel Limited;"
        "$s=New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries "
        "-ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -Priority 4;"
        f"Register-ScheduledTask -TaskName '{ATTIVITA_AVVIO}' -Action $a -Trigger $t -Principal $p -Settings $s "
        "-Description 'Morgana: parte appena accedi a Windows' -Force | Out-Null")
    try:
        esito = subprocess.run(["powershell", "-NoProfile", "-Command", comando], capture_output=True, text=True,
                               errors="replace", creationflags=SENZA_FINESTRA, timeout=60)
    except (OSError, subprocess.SubprocessError) as e:
        log.info("Attività di avvio non creata: %s", e)
        return False
    if esito.returncode != 0:
        log.info("Attività di avvio non creata: %s", (esito.stderr or esito.stdout).strip()[:200])
        return False
    return True


def imposta_avvio_windows(attivo: bool):
    global _avvio_attivita
    if not attivo:
        if _attivita_avvio_presente():
            subprocess.run(["schtasks", "/delete", "/tn", ATTIVITA_AVVIO, "/f"], capture_output=True,
                           creationflags=SENZA_FINESTRA, timeout=20)
            _avvio_attivita = None
        if AVVIO_WINDOWS.exists():
            AVVIO_WINDOWS.unlink()
        return
    if _crea_attivita_avvio():
        _avvio_attivita = None
        if _attivita_avvio_presente():
            log.info("Avvio con Windows: Morgana parte appena accedi (attività di Windows «all'accesso»)")
            if AVVIO_WINDOWS.exists():  # niente doppio avvio dal collegamento di prima
                AVVIO_WINDOWS.unlink()
            return
    # senza l'attività (un PC che non la permette): il collegamento, come prima
    destinazione = str(AVVIO_WINDOWS).replace("'", "''")
    bersaglio = str(config.BASE / ".venv" / "Scripts" / "pythonw.exe").replace("'", "''")
    cartella = str(config.BASE).replace("'", "''")
    icona_file = str(ICONA).replace("'", "''")
    comando = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{destinazione}');"
               f"$s.TargetPath='{bersaglio}';$s.Arguments='-m morgana.app';"
               f"$s.WorkingDirectory='{cartella}';$s.IconLocation='{icona_file},0';$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-Command", comando], creationflags=SENZA_FINESTRA, timeout=30)


# --- La sentinella (sentinella.py): il guardiano sempre acceso che tiene aperto il link del telefono e permette al
# telefono di accendere Morgana anche quando è chiusa. Parte con Windows; la prima volta la mette Morgana stessa.
SENTINELLA_AVVIO = AVVIO_WINDOWS.with_name("Morgana Sentinella.lnk")


def _sentinella_ping() -> dict | None:
    try:
        r = httpx.get("http://127.0.0.1:8099/sentinella/ping", timeout=1.5)
        return r.json() if r.status_code == 200 else None
    except Exception:
        return None


def sentinella_attiva() -> bool:
    return _sentinella_ping() is not None


def _pid_sentinella() -> list[int]:
    """I processi della sentinella (lei e il lanciatore del .venv), riconosciuti dalla riga di comando
    «-m morgana.sentinella»: così non si chiude mai un altro programma per sbaglio."""
    comando = ("Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | "
               "Where-Object { $_.CommandLine -match '-m\\s+morgana\\.sentinella(\\s|$)' } | "
               "ForEach-Object { $_.ProcessId }")
    try:
        uscita = subprocess.run(["powershell", "-NoProfile", "-Command", comando], capture_output=True, text=True,
                                errors="replace", creationflags=SENZA_FINESTRA, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return [int(x) for x in uscita.split() if x.isdigit() and int(x) != os.getpid()]


def _sostituisci_sentinella_vecchia():
    """Dopo un aggiornamento di Morgana la sentinella accesa ha ancora il codice di prima (parte con Windows e non si
    riavvia da sola): la si chiude, e imposta_sentinella la riaccende subito con quello nuovo. Si chiude il processo e
    basta, senza /spegni: il link del telefono (Tailscale) resta com'è e la sentinella nuova lo ritrova. Mai con i
    programmi aperti da lei (/T): quando Morgana la accende il telefono, è uno di quelli."""
    from . import sentinella

    dati = _sentinella_ping()
    try:
        vecchia = dati is not None and int(dati.get("versione") or 1) < sentinella.VERSIONE
    except (TypeError, ValueError):
        vecchia = True
    processi = _pid_sentinella() if vecchia else []
    if not processi:
        return
    log.info("Sentinella con il codice di prima (versione %s): la riavvio con quello nuovo", dati.get("versione") or 1)
    for pid in processi:
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, creationflags=SENZA_FINESTRA,
                       timeout=15)
    for _ in range(20):  # aspetta che lasci libera la porta
        if not sentinella_attiva():
            break
        time.sleep(0.5)


def _comando_sentinella() -> tuple[str, str]:
    pythonw = config.BASE / ".venv" / "Scripts" / "pythonw.exe"
    return str(pythonw if pythonw.exists() else Path(sys.executable)), "-m morgana.sentinella"


def imposta_sentinella(attiva: bool):
    """Accensione dal telefono: sì (collegamento all'avvio di Windows + sentinella accesa subito) o no."""
    main.memoria.imposta("sentinella", "si" if attiva else "no")
    if not attiva:
        if SENTINELLA_AVVIO.exists():
            SENTINELLA_AVVIO.unlink()
        try:
            httpx.post("http://127.0.0.1:8099/sentinella/spegni", timeout=3)
        except Exception:
            pass
        return
    eseguibile, argomenti = _comando_sentinella()
    if not SENTINELLA_AVVIO.exists():
        comando = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{str(SENTINELLA_AVVIO).replace(chr(39), chr(39) * 2)}');"
                   f"$s.TargetPath='{eseguibile.replace(chr(39), chr(39) * 2)}';$s.Arguments='{argomenti}';"
                   f"$s.WorkingDirectory='{str(config.BASE).replace(chr(39), chr(39) * 2)}';"
                   f"$s.IconLocation='{str(ICONA).replace(chr(39), chr(39) * 2)},0';"
                   "$s.Description='Morgana: accensione dal telefono';$s.Save()")
        subprocess.run(["powershell", "-NoProfile", "-Command", comando], creationflags=SENZA_FINESTRA, timeout=30)
    _sostituisci_sentinella_vecchia()
    if not sentinella_attiva():
        subprocess.Popen([eseguibile, *argomenti.split()], cwd=str(config.BASE), stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True,
                         creationflags=0x00000008 | 0x00000200)  # staccata da Morgana: resta accesa anche dopo «Esci»
        log.info("Sentinella accesa: il telefono può accendere Morgana anche quando è chiusa")


def avvia_icona_vicino_orologio():
    global icona
    import pystray
    from PIL import Image

    def cambia_ascolto():
        orecchio.attivo = not orecchio.attivo
        main.memoria.imposta("ascolto_attivo", "si" if orecchio.attivo else "no")

    menu = pystray.Menu(
        pystray.MenuItem("Apri Morgana", lambda: mostra(), default=True),
        pystray.MenuItem("Ascolto sempre attivo", lambda: cambia_ascolto(), checked=lambda _: orecchio.attivo),
        pystray.MenuItem("Avvia con Windows", lambda: imposta_avvio_windows(not avvio_windows_attivo()),
                         checked=lambda _: avvio_windows_attivo()),
        pystray.MenuItem("Accensione dal telefono",
                         lambda: threading.Thread(target=imposta_sentinella,
                                                  args=(main.memoria.leggi("sentinella", "si") != "si",),
                                                  daemon=True).start(),
                         checked=lambda _: main.memoria.leggi("sentinella", "si") == "si"),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Esci da Morgana", lambda: esci("menu dell'icona vicino all'orologio: Esci")),
    )
    icona = pystray.Icon("Morgana", Image.open(ICONA_PNG), "Morgana · di' «Apriti Morgana»", menu)
    icona.run_detached()


def principale():
    global finestra, icona_hud, visore, chat_piccola
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Morgana.Assistente")
    if not solo_una_morgana():  # Morgana è già accesa: le chiediamo di mostrare la sua finestra
        mostra_quella_accesa()
        return
    # sui PC degli amici: un aggiornamento scaricato si installa adesso (questa è l'unica Morgana accesa), poi
    # Morgana si riapre con il codice nuovo; se quella nuova non parte, si torna da soli alla versione di prima
    if aggiornamenti_pc.applica_se_pronto(unica=True):
        _lascia_il_nome()
        argomenti = [a for a in sys.argv[1:] if a not in ("--attendi", "--aggiornata")]
        aggiornamenti_pc.avvia_e_controlla([sys.executable, "-m", "morgana.app", *argomenti, "--aggiornata"],
                                           config.BASE)
        os._exit(0)
    if "--attendi" not in sys.argv:  # (in un riavvio la voce di prima è ancora accesa: ci pensa il resto)
        try:
            main.voce.avvia_subito()  # la parte più lenta parte per prima
        except Exception as e:  # noqa: BLE001
            log.info("Voce del PC non avviata subito: %s", e)
    try:
        avvia_server()
        aggiornamenti_pc.conferma_avvio()  # (dopo un aggiornamento: la versione nuova parte)
        from . import aspetto

        aspetto.togli_resti()
        _tempi_avvio()
    except RuntimeError as e:
        log.error("%s", e)
        ctypes.windll.user32.MessageBoxW(None, f"{e}\n\nChiudi l'altro programma che la usa, oppure cambia PORTA "
                                               "nel file impostazioni.txt.", TITOLO, 0x10)
        os._exit(1)
    if not main.memoria.leggi("avvio_windows_scelto"):  # la prima volta: Morgana parte con Windows
        main.memoria.imposta("avvio_windows_scelto", "si")
        threading.Thread(target=imposta_avvio_windows, args=(True,), daemon=True).start()
    elif AVVIO_WINDOWS.exists() and not main.memoria.leggi("avvio_rapido"):
        # collegamento di prima nella cartella Esecuzione automatica (partiva tardi, a volte nascosta): diventa
        # l'attività «all'accesso», con la finestra e l'animazione
        main.memoria.imposta("avvio_con_finestra", "si")
        main.memoria.imposta("avvio_rapido", "si")
        threading.Thread(target=imposta_avvio_windows, args=(True,), daemon=True).start()
    else:
        threading.Thread(target=_attivita_avvio_presente, daemon=True).start()  # pronto per il menu
    if config.TELEFONO and main.memoria.leggi("sentinella", "si") == "si":  # il telefono la può accendere
        threading.Thread(target=imposta_sentinella, args=(True,), daemon=True).start()
    # "?app=1": solo la finestra dell'app parla da sola (una scheda del browser no)
    largo, alto, x, y = _posto_finestra()
    finestra = webview.create_window(TITOLO, URL + "/?app=1" + ("&nascosta=1" if NASCOSTA else ""),
                                     width=largo, height=alto, x=x, y=y, min_size=(900, 600),
                                     background_color="#12041f", hidden=NASCOSTA,
                                     **finestra_pc.all_avvio(main.memoria.leggi(finestra_pc.RICORDO), nascosta=NASCOSTA,
                                                             riavvio="--attendi" in sys.argv or "--aggiornata" in sys.argv))
    finestra_pc.usa(finestra, _hwnd, main.memoria.leggi, main.memoria.imposta)
    finestra.events.shown += lambda: threading.Timer(0.8, imposta_icona_finestra).start()
    finestra.events.closing += _chiudendo
    lato.finestra, lato.mostra_finestra = finestra, mostra  # il riquadro dei social, accanto alla sua barra
    lato.schermo_intero = finestra_pc.chiedi_alla_pagina
    # l'HUD: l'icona animata, davvero trasparente, sempre davanti e senza rubare la tastiera (vedi hud.py)
    icona_hud = hud.Hud(HUD_LATO, leggi_angolo=lambda: main.memoria.leggi("hud_angolo", "bd"),
                        salva_angolo=lambda a: main.memoria.imposta("hud_angolo", a),
                        al_doppio_clic=lambda: chat_piccola.apri_o_chiudi() if chat_piccola else mostra(), allo_spostamento=_icona_spostata,
                        leggi_posto=lambda: json.loads(main.memoria.leggi("hud_figura") or "{}"),
                        salva_posto=lambda d: main.memoria.imposta("hud_figura", json.dumps(d)))
    chat_piccola = mini_chat.MiniChat(URL + "/static/mini_chat.html", icona_hud, mostra, ostacolo=_dove_visore, occupato=schermo_occupato)
    icona_hud.occupata = lambda: _visore_visibile or chat_piccola.visibile
    try:
        icona_hud.avvia()
        from . import giochi_attivi, hud_figura, hud_viva, umori

        umori.al_hud, umori.al_hud_gesto = icona_hud.prova, icona_hud.gesto
        # dal vivo: la figura viva, tranne durante una partita (la scheda video è del gioco)
        vivo = hud_viva.DalVivo(config.PORTA, permesso=lambda: hud_figura.e_viva() and not giochi_attivi.in_pausa())
        icona_hud.usa_vivo(vivo)
        if vivo.avvia():
            main.finestra["hud_viva"] = lambda: vivo.dove() if hud_figura.e_viva() else {}

        pronte = hud_figura.pronte()  # i fotogrammi del modello attuale, se ci sono già: subito la figura
        if pronte:
            icona_hud.usa_figura(pronte)
            globals()["_figura_usata"] = hud_figura.firma()
            for posa in hud_figura.PICCOLE:
                if gia := hud_figura.pronte(posa):
                    icona_hud.usa_piccola(posa, gia)
                    _piccole_usate[posa] = hud_figura.firma(posa)
        elif hud_figura.di_prima():  # intanto che si disegnano le pose nuove
            icona_hud.usa_figura(hud_figura.di_prima())
        threading.Thread(target=_figura_hud, name="figura_hud", daemon=True).start()
    except Exception as e:
        log.warning("HUD non disponibile: %s", e)
        icona_hud = chat_piccola = None
    # il Visore: parte nascosto, fuori dallo schermo; si apre accanto all'icona quando c'è qualcosa da mostrare
    visore = webview.create_window(VISORE_TITOLO, URL_VISORE, width=VISORE_LARGO, height=700, x=-4000, y=-4000,
                                   min_size=(300, 200), frameless=True, easy_drag=False, on_top=True, hidden=True,
                                   background_color="#0b0216", js_api=ApiVisore())
    visore.events.loaded += _visore_caricato
    threading.Thread(target=_sorveglia_visore, daemon=True).start()
    main.finestra.update({"mostra": mostra, "nascondi": nascondi, "esci": esci, "hud": mostra_hud,
                          "nascondi_hud": nascondi_hud, "visibile": finestra_visibile, "hud_visibile": hud_visibile,
                          "hud_stato": stato_hud, "visore": mostra_visore, "visore_web": visore_web,
                          "nascondi_visore": nascondi_visore, "visore_visibile": visore_visibile,
                          "pagina_visore": pagina_visore, "indirizzo_visore": indirizzo_visore,
                          "casella_visore": casella_visore,
                          "video_numero": video_numero, "misura_visore": cambia_misura_visore,
                          "dopo_apertura": dopo_apertura, "hud_sposta": hud_sposta, "hud_grandezza": hud_grandezza,
                          "hud_azione": hud_azione, "schermo_occupato": schermo_occupato,
                          "hud_figura": hud_figura_attiva, "mini_chat": lambda: bool(chat_piccola and chat_piccola.visibile), "finestra_misura": finestra_misura,
                          "sposta_su_schermo": sposta_su_schermo, "intero": finestra_pc.intero, "e_intero": finestra_pc.e_intero})
    avvia_icona_vicino_orologio()

    def avvisa_aggiornamento(testo: str):
        try:
            icona.notify(testo, "Morgana")
        except Exception:  # noqa: BLE001
            log.info("%s", testo)

    def momento_buono() -> bool:
        """Per installare un aggiornamento da sola: il PC non si usa da 10 minuti, niente partite, lei non parla."""
        try:
            return (main.salute.secondi_inattivo() > 600 and not main.giochi_attivi.gioco_aperto()[0]
                    and time.time() > orecchio.parla_fino)
        except Exception:  # noqa: BLE001
            return False

    def riavvia_per_aggiornare():
        main.strumenti.riavvia_morgana(nascosta=not finestra_visibile())

    aggiornamenti_pc.in_sottofondo(avvisa=avvisa_aggiornamento, momento_buono=momento_buono,
                                   riavvia=riavvia_per_aggiornare)
    log.info("Morgana avviata%s", " in sottofondo" if NASCOSTA else "")
    webview.start(private_mode=False, storage_path=str(CARTELLA_FINESTRA))
    esci("la finestra dell'app si è chiusa")


if __name__ == "__main__":
    principale()
