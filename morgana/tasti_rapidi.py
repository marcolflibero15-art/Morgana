"""Le combinazioni di tasti che fanno partire una scena («quando premo Ctrl+Alt+S»), da qualunque programma.

Le tiene un filo solo, che dorme finché non se ne preme una: si registrano in Windows (RegisterHotKey), non si legge quello che si scrive.
Quelle che servono agli altri programmi (copia, incolla, le schede del browser…) non si possono prendere."""
import ctypes
import logging
import re
import threading
from ctypes import wintypes

log = logging.getLogger("morgana.tasti_rapidi")

MOD = {"alt": 1, "ctrl": 2, "shift": 4}
SENZA_RIPETERE = 0x4000
TASTI = {"spazio": 0x20, "\\": 0xDC, **{f"f{n}": 0x6F + n for n in range(1, 13)},
         **{c: ord(c.upper()) for c in "abcdefghijklmnopqrstuvwxyz0123456789"}}

_u32 = ctypes.WinDLL("user32", use_last_error=True)
_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_u32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
_u32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]

NOMI = {"ctrl": "ctrl", "control": "ctrl", "controllo": "ctrl", "alt": "alt", "shift": "shift", "maiusc": "shift", "maiuscolo": "shift"}
# con Ctrl+Alt la tastiera italiana scrive € e [ ]; le altre le usano i browser e quasi tutti i programmi
OCCUPATI = {"ctrl+alt+e", "alt+f4", "ctrl+f4", "alt+f8"} | {f"ctrl+shift+{t}" for t in "tncvwzspifbrj"}
_voluti: dict[str, object] = {}     # combinazione -> cosa fare
_presi: dict[str, int] = {}         # quelle che Windows ci ha dato
_filo = None
_ident = 0
_serratura = threading.Lock()
_pronto, _fatto = threading.Event(), threading.Event()


def leggi(testo: str) -> str:
    """«Ctrl + Alt + S», «control alt esse» → «ctrl+alt+s»; «» se non è una combinazione che si può usare."""
    parole = re.findall(r"[a-z0-9]+", re.sub(r"\bf (\d{1,2})\b", r"f\1", (testo or "").lower()))
    lettere = {"esse": "s", "elle": "l", "emme": "m", "enne": "n", "erre": "r", "effe": "f", "gi": "g", "pi": "p", "ti": "t", "vu": "v", "zeta": "z", "kappa": "k", "acca": "h", "cu": "q",
               "bi": "b", "di": "d", "ci": "c"}
    mod, tasto = [], ""
    for p in parole:
        if p in NOMI and not tasto:
            mod.append(NOMI[p])
        elif not tasto:
            tasto = lettere.get(p, p)
        else:
            return ""
    if tasto not in TASTI or tasto == "\\":
        return ""
    mod = [m for m in ("ctrl", "alt", "shift") if m in mod]
    combinazione = "+".join([*mod, tasto])
    funzione = bool(re.fullmatch(r"f\d+", tasto))
    if len(mod) < (1 if funzione else 2) or combinazione in OCCUPATI:
        return ""
    return combinazione


PERCHE_NO = "Servono due tasti tra Ctrl, Alt e Shift più una lettera o un numero, oppure uno di quei tasti più F1–F12; e non una combinazione che usano già tutti i programmi (come Ctrl+Shift+T)."


def a_parole(combinazione: str) -> str:
    return "+".join(p.capitalize() for p in combinazione.split("+"))


def imposta(voluti: dict) -> dict[str, bool]:
    """Da adesso valgono solo questi. Restituisce quali Windows ha dato (False = lo usa già un altro programma)."""
    global _filo
    with _serratura:
        if set(voluti) == set(_voluti) and (_filo is None or _filo.is_alive()):
            _voluti.update(voluti)
            return {c: c in _presi for c in voluti}
        _voluti.clear()
        _voluti.update(voluti)
        if not voluti and not (_filo and _filo.is_alive()):
            return {}
        _fatto.clear()
        if not (_filo and _filo.is_alive()):
            _pronto.clear()
            _filo = threading.Thread(target=_ciclo, name="tasti-delle-scene", daemon=True)
            _filo.start()
            _pronto.wait(3)
        _u32.PostThreadMessageW(_ident, 0x0400, 0, 0)
        _fatto.wait(3)
        return {c: c in _presi for c in voluti}


def _registra():
    for n in _presi.values():
        _u32.UnregisterHotKey(None, n)
    _presi.clear()
    for n, c in enumerate(list(_voluti), 1):
        *mod, tasto = c.split("+")
        if _u32.RegisterHotKey(None, n, sum(MOD[m] for m in mod) | SENZA_RIPETERE, TASTI[tasto]):
            _presi[c] = n
        else:
            log.info("La combinazione %s la usa già un altro programma", c)


def _ciclo():
    global _ident
    _ident = _k32.GetCurrentThreadId()
    m = wintypes.MSG()
    _u32.PeekMessageW(ctypes.byref(m), None, 0, 0, 0)  # crea la coda dei messaggi
    _pronto.set()
    while _u32.GetMessageW(ctypes.byref(m), None, 0, 0) > 0:
        if m.message == 0x0400:
            _registra()
            _fatto.set()
            if not _voluti:
                return
        elif m.message == 0x0312:
            c = next((c for c, n in _presi.items() if n == m.wParam), "")
            fai = _voluti.get(c)
            if fai:
                threading.Thread(target=_prova, args=(fai, c), name="tasto-scena", daemon=True).start()


def _prova(fai, c: str):
    try:
        fai()
    except Exception as e:  # noqa: BLE001
        log.warning("Tasto %s: %s", c, e)
