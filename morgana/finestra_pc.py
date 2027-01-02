"""La finestra di Morgana sul PC: normale, ingrandita o a tutto schermo (F11).

Com'è la sceglie l'utente. Chi la richiama (un'immagine pronta, una chiamata, il telefono) la porta davanti e basta: se era
ingrandita o a tutto schermo resta così, e dalla barra di Windows torna com'era prima di ridurla a icona. Ingrandita si riapre
ingrandita anche alla prossima accensione."""

import ctypes
import logging
import threading
import time
from ctypes import wintypes

log = logging.getLogger("morgana.finestra")

finestra = None                 # la finestra (pywebview): la imposta app.py
trova_hwnd = lambda: 0          # noqa: E731
leggi = lambda chiave, altro="": altro      # noqa: E731  (le preferenze: memoria.leggi e memoria.imposta)
salva = lambda chiave, valore: None         # noqa: E731

RICORDO = "finestra_com_era"    # «normale», «grande», «intero»
_blocco = threading.Lock()      # due F11 di fila: uno alla volta
_cambia = False                 # a metà di un cambio la finestra passa da stati che non vanno ricordati
_appena_compare = False         # era ingrandita, e lo torna la prima volta che si vede
_prima: dict = {}               # com'era prima del tutto schermo: il posto, e se era ingrandita

_user32 = ctypes.WinDLL("user32")
_user32.IsIconic.argtypes = _user32.IsZoomed.argtypes = _user32.IsWindowVisible.argtypes = [wintypes.HWND]
_user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
INGRANDITA = 3                  # SW_MAXIMIZE
RIPRISTINA = 9                  # SW_RESTORE: una finestra ridotta a icona torna com'era, anche ingrandita


def usa(la_finestra, hwnd, leggi_ricordo, salva_ricordo) -> None:
    """La collega. Da qui in poi quello che ne fa l'utente si ricorda."""
    global finestra, trova_hwnd, leggi, salva
    finestra, trova_hwnd, leggi, salva = la_finestra, hwnd, leggi_ricordo, salva_ricordo
    finestra.events.shown += _comparsa
    finestra.events.maximized += _ricorda
    finestra.events.restored += _ricorda


def _comparsa() -> None:
    """Appena creata: ingrandita se lo era, e con F11 che vale ovunque stia scrivendo l'utente (anche dentro un riquadro)."""
    def fai(modulo):
        modulo.webview.KeyDown += _tasto
        if _appena_compare and _user32.IsWindowVisible(modulo.Handle.ToInt64()):  # (partita nascosta: ci pensa porta_su)
            _ingrandisci(modulo.Handle.ToInt64())
    _nel_filo(fai)


def _ingrandisci(h: int) -> None:
    global _appena_compare
    _appena_compare = False
    _user32.ShowWindow(h, INGRANDITA)


def _tasto(_mittente, dati) -> None:
    """F11 lo sente la finestra prima della pagina: la pagina cambia vestito e poi chiede lei il tutto schermo (web/grande.js)."""
    if str(dati.KeyCode) == "F11":
        dati.Handled = True
        threading.Thread(target=chiedi_alla_pagina, daemon=True).start()


def chiedi_alla_pagina() -> None:
    finestra.evaluate_js("window.laGrande && window.laGrande.cambia(); 0")


def all_avvio(com_era: str | None, riavvio: bool = False, nascosta: bool = False) -> dict:
    """Come aprirla: gli argomenti in più per create_window. A tutto schermo solo dopo un riavvio (un aggiornamento fatto mentre lo
    era); a PC appena acceso al massimo ingrandita, appena compare (pywebview su Windows non la sa aprire così)."""
    global _appena_compare
    if com_era == "intero" and riavvio and not nascosta:
        return {"fullscreen": True}
    _appena_compare = com_era in ("grande", "intero")
    return {}


def _nel_filo(fai):
    """La finestra si tocca solo dal suo filo."""
    from System import Action

    esito: dict = {}

    def dentro():
        try:
            esito["bene"] = fai(finestra.native)
        except Exception as e:  # noqa: BLE001  (un errore qui dentro fermerebbe la finestra)
            esito["male"] = e
    finestra.native.Invoke(Action(dentro))
    if "male" in esito:
        raise esito["male"]
    return esito.get("bene")


def e_intero() -> bool:
    return bool(finestra is not None and getattr(finestra.native, "is_fullscreen", False))


def com_e() -> str:
    """«intero», «grande», «icona» o «normale»."""
    h = trova_hwnd()
    return "icona" if h and _user32.IsIconic(h) else "intero" if e_intero() else "grande" if h and _user32.IsZoomed(h) else "normale"


def _ricorda(attesa: float = 0.25) -> None:
    """Ingrandita o rimessa normale con i suoi pulsanti: la prossima volta si apre così."""
    if _cambia:
        return
    time.sleep(attesa)  # riaperta dalla barra passa un attimo da «normale»
    ora = com_e()
    if not _cambia and ora in ("normale", "grande", "intero") and leggi(RICORDO, "") != ora:
        salva(RICORDO, ora)


def porta_su() -> None:
    """La fa vedere senza cambiarle grandezza; solo se era ridotta a icona la riapre (com'era)."""
    finestra.show()
    h = trova_hwnd()
    if h and _user32.IsIconic(h):
        _user32.ShowWindow(h, RIPRISTINA)
    elif h and _appena_compare:
        _ingrandisci(h)


def intero(si: bool | None = None) -> bool:
    """A tutto schermo sì o no (None: il contrario di adesso). Uscendo torna nel posto e nella grandezza di prima. Dice com'è ora."""
    global _cambia
    if finestra is None:
        return False
    with _blocco:
        adesso = e_intero()
        si = not adesso if si is None else bool(si)
        if si == adesso:
            return adesso
        _cambia = True
        try:
            _nel_filo(_entra if si else _esce)
        finally:
            _cambia = False
    salva(RICORDO, "intero" if si else "grande" if _prima.get("grande") else "normale")
    log.info("Finestra %s", "a tutto schermo" if si else "di nuovo com'era")
    return si


def _entra(modulo):
    from System.Windows.Forms import FormWindowState

    grande = modulo.WindowState == FormWindowState.Maximized
    _prima.update(grande=grande, posto=modulo.Bounds if modulo.WindowState == FormWindowState.Normal else modulo.RestoreBounds)
    modulo.toggle_fullscreen()


def _esce(modulo):
    from System.Windows.Forms import FormWindowState, Screen

    modulo.toggle_fullscreen()
    posto = _prima.get("posto")
    if posto is not None and any(s.WorkingArea.IntersectsWith(posto) for s in Screen.AllScreens):  # (quel monitor c'è ancora)
        modulo.Bounds = posto
    if _prima.get("grande"):
        modulo.WindowState = FormWindowState.Maximized
