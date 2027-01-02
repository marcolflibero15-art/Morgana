"""Finestre delle app di Windows: trovarle, portarle davanti, chiuderle, scriverci dentro, fotografarle."""
import base64
import ctypes
import io
import logging
import time
from ctypes import wintypes
from dataclasses import dataclass

import psutil

from . import sistema

log = logging.getLogger("morgana.finestre")

try:  # coordinate in pixel reali anche con lo zoom di Windows al 125-150%
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
dwmapi = ctypes.windll.dwmapi
EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [EnumProc, wintypes.LPARAM]
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetForegroundWindow.restype = wintypes.HWND
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.BringWindowToTop.argtypes = [wintypes.HWND]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]

WM_CLOSE = 0x0010
# nomi italiani -> nome del programma
ALIAS = {"blocco note": "notepad", "esplora file": "explorer", "edge": "msedge", "word": "winword",
         "calc": "calculatorapp", "calcolatrice": "calculatorapp", "calcolatrice di windows": "calculatorapp",
         "powerpoint": "powerpnt", "visual studio code": "code", "vs code": "code"}
# app che chiudendo la finestra restano nascoste vicino all'orologio: per chiuderle davvero va fermato il programma
IN_BARRA = ("discord", "steam", "spotify", "telegram", "whatsapp", "teams", "slack", "skype", "epicgames",
            "battle.net", "signal")


@dataclass
class Finestra:
    hwnd: int
    titolo: str
    pid: int
    exe: str


def _nascosta(hwnd) -> bool:
    valore = ctypes.c_int(0)
    dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(valore), ctypes.sizeof(valore))  # DWMWA_CLOAKED
    return valore.value != 0


def _e_morgana(f: Finestra) -> bool:
    return f.titolo == "Morgana" or f.pid in sistema._MIEI_PID


def tutte() -> list[Finestra]:
    """Finestre visibili con un titolo, dalla più in primo piano alla più indietro."""
    elenco = []

    def raccogli(hwnd, _):
        if user32.IsWindowVisible(hwnd) and not user32.GetWindow(hwnd, 4) and not _nascosta(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            if n:
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                try:
                    exe = psutil.Process(pid.value).name().lower()
                except psutil.Error:
                    exe = ""
                if buf.value != "Program Manager":
                    elenco.append(Finestra(hwnd, buf.value, pid.value, exe))
        return True

    user32.EnumWindows(EnumProc(raccogli), 0)
    return elenco


def _nome(nome: str) -> str:
    n = nome.lower().strip().removesuffix(".exe")
    return ALIAS.get(n, n).replace(" ", "")


def di_app(nome: str) -> list[Finestra]:
    """Finestre di un'app: prima per nome del programma, poi (se non trovate) per titolo."""
    if len((nome or "").strip()) < 2:
        return []  # un nome vuoto "starebbe" in ogni titolo: sarebbero tutte le finestre del PC
    cercato = _nome(nome)
    finestre = [f for f in tutte() if not _e_morgana(f)]
    per_programma = [f for f in finestre if cercato and cercato in f.exe.removesuffix(".exe").replace(" ", "")]
    if per_programma:
        return per_programma
    return [f for f in finestre if nome.lower().strip() in f.titolo.lower()]


def finestra_precedente() -> Finestra | None:
    """La finestra che l'utente stava usando prima di parlare con Morgana."""
    return next((f for f in tutte() if not _e_morgana(f)), None)


def porta_davanti(hwnd) -> bool:
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    davanti = user32.GetForegroundWindow()
    if davanti == hwnd:
        return True
    mio = kernel32.GetCurrentThreadId()
    suo = user32.GetWindowThreadProcessId(davanti, None)
    user32.AttachThreadInput(mio, suo, True)
    user32.BringWindowToTop(hwnd)
    user32.SetForegroundWindow(hwnd)
    user32.AttachThreadInput(mio, suo, False)
    time.sleep(0.3)
    if user32.GetForegroundWindow() != hwnd:
        user32.keybd_event(0x12, 0, 0, 0)  # un tocco di ALT permette a Windows di cambiare finestra
        user32.keybd_event(0x12, 0, 2, 0)
        user32.SetForegroundWindow(hwnd)
        time.sleep(0.3)
    return user32.GetForegroundWindow() == hwnd


def _larghezza(hwnd) -> int:
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.right - r.left


def prepara_app(nome: str, apri, attesa: float = 25) -> Finestra | None:
    """Trova la finestra principale dell'app (aprendola se serve) e la porta davanti."""
    finestre = [f for f in di_app(nome) if _larghezza(f.hwnd) > 500]
    if not finestre:
        apri(nome)
        fine = time.time() + attesa
        while time.time() < fine and not finestre:
            time.sleep(1)
            finestre = [f for f in di_app(nome) if _larghezza(f.hwnd) > 500]
        time.sleep(2)  # lasciamo finire il caricamento
        finestre = [f for f in di_app(nome) if _larghezza(f.hwnd) > 500] or finestre
    if not finestre:
        return None
    porta_davanti(finestre[0].hwnd)
    return finestre[0]


def _termina(processi):
    for p in processi:
        try:
            p.terminate()
        except psutil.Error:
            pass
    psutil.wait_procs(processi, timeout=5)


def chiudi(nome: str) -> str:
    """Chiude un'app come se si cliccasse la X; se resta nascosta vicino all'orologio, la ferma del tutto."""
    if len((nome or "").strip()) < 2:
        return "NON FATTO: non so quale app chiudere. Chiedi all'utente il nome dell'app."
    cercato = _nome(nome)
    finestre = di_app(nome)
    if not finestre:
        nascosti = [p for p in psutil.process_iter(["name"])
                    if cercato and cercato in (p.info["name"] or "").lower().removesuffix(".exe")
                    and not sistema._protetto(p)]
        if not nascosti:
            return f"NON FATTO: {nome} non risulta aperto, quindi non c'era niente da chiudere."
        _termina(nascosti)
        return f"Ho chiuso {nome}."
    programmi = {f.exe for f in finestre if f.exe}
    if len(programmi) > 2:  # il nome è troppo generico: meglio chiedere che chiudere la cosa sbagliata
        titoli = "; ".join(sorted({f.titolo[:40] for f in finestre})[:5])
        return f"NON FATTO: «{nome}» corrisponde a finestre di più programmi ({titoli}). Chiedi all'utente quale chiudere."
    for f in finestre:
        user32.PostMessageW(f.hwnd, WM_CLOSE, 0, 0)
    time.sleep(2.5)
    rimaste = di_app(nome)
    vivi = [p for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() in programmi
            and not sistema._protetto(p)]
    if vivi and any(k in " ".join(programmi) for k in IN_BARRA):
        _termina(vivi)
        return f"Ho chiuso {nome} del tutto."
    if rimaste:
        return (f"Ho chiesto a {nome} di chiudersi, ma è ancora aperto: probabilmente ti chiede di salvare "
                "qualcosa. Dai un'occhiata.")
    return f"Ho chiuso {nome}."


def cartelle_aperte(nome: str) -> list[Finestra]:
    """Le finestre di Esplora file che mostrano la cartella `nome` (il titolo è il nome della cartella)."""
    cercato = (nome or "").lower().strip()
    if not cercato:
        return []
    return [f for f in tutte() if f.exe == "explorer.exe"
            and (f.titolo.lower() == cercato or f.titolo.lower().startswith(cercato + " - "))]


def chiudi_cartella(nome: str) -> str:
    """Chiude solo la finestra di quella cartella: «explorer» da solo chiuderebbe tutte le cartelle aperte."""
    finestre = cartelle_aperte(nome)
    if not finestre:
        return f"NON FATTO: la cartella {nome} non risulta aperta, quindi non c'era niente da chiudere."
    for f in finestre:
        user32.PostMessageW(f.hwnd, WM_CLOSE, 0, 0)
    return f"Ho chiuso la cartella {nome}."


# --- Tastiera, mouse e appunti -------------------------------------------------------
def incolla(testo: str):
    """Scrive incollando (funzionano accenti ed emoji) e poi rimette negli appunti quello che c'era."""
    import pyautogui
    import pyperclip

    try:
        prima = pyperclip.paste()
    except Exception:
        prima = None
    pyperclip.copy(testo)
    time.sleep(0.15)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.4)
    if prima is not None:
        try:
            pyperclip.copy(prima)
        except Exception:
            pass


def premi(*tasti: str):
    import pyautogui

    pyautogui.FAILSAFE = False  # non bloccarsi se il mouse dell'utente è in un angolo dello schermo
    pyautogui.hotkey(*tasti)


def clicca(x: int, y: int):
    user32.SetCursorPos(int(x), int(y))
    time.sleep(0.05)
    user32.mouse_event(2, 0, 0, 0, 0)
    user32.mouse_event(4, 0, 0, 0, 0)


def foto(hwnd) -> tuple[str, tuple[int, int, int, int]]:
    """Foto della sola finestra: (immagine jpeg base64, (x, y, larghezza, altezza))."""
    from PIL import ImageGrab

    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    img = ImageGrab.grab(bbox=(r.left, r.top, r.right, r.bottom), all_screens=True)
    buffer = io.BytesIO()
    img.convert("RGB").save(buffer, "JPEG", quality=85)
    return base64.b64encode(buffer.getvalue()).decode(), (r.left, r.top, r.right - r.left, r.bottom - r.top)


def apri_chat_discord(hwnd, destinatario: str):
    """Discord: Ctrl+K apre la ricerca rapida di persone, canali e server."""
    porta_davanti(hwnd)
    time.sleep(0.4)
    premi("ctrl", "k")
    time.sleep(0.9)
    incolla(destinatario)
    time.sleep(1.6)
    premi("enter")
    time.sleep(2.0)
