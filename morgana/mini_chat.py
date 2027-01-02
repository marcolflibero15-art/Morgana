"""La mini chat: un riquadro piccolo sopra la testa di Morgana, per scriverle senza aprire la finestra intera.

Si apre con il doppio clic su di lei (sulla barra, seduta o in piedi, e anche quando è una sfera) o dicendo «apri la mini
chat». La tastiera va subito lì; Esc, ✕ o un altro doppio clic la chiudono. Se lei cammina o la si trascina, il riquadro la
segue. Quello che ci si scrive finisce nella stessa conversazione della finestra intera (vedi /api/mini_chat in main.py), che
intanto dice la risposta a voce. La finestra si crea la prima volta che serve, poi resta pronta."""
import ctypes
import logging
import threading
import time
from ctypes import wintypes

log = logging.getLogger("morgana.mini_chat")

TITOLO = "Morgana - mini chat"
LARGO, ALTO, MASSIMO = 348, 132, 480   # pixel della pagina: larghezza, altezza quando è vuota, altezza più grande
MARGINE, STACCO = 12, 8
SOPRA = 230                            # quanto posto serve sopra la sua testa: con meno, sta di fianco a lei
FERMA_DOPO = 15 * 60                   # aperta e dimenticata: si chiude da sola

u = ctypes.WinDLL("user32")            # funzioni proprie: i tipi impostati qui non toccano quelle degli altri moduli
u.FindWindowW.restype, u.FindWindowW.argtypes = wintypes.HWND, [wintypes.LPCWSTR, wintypes.LPCWSTR]
u.GetForegroundWindow.restype = wintypes.HWND
u.SetForegroundWindow.argtypes = [wintypes.HWND]
u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [ctypes.c_uint]
u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
u.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
u.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]


class Pagina:
    """Ciò che la pagina del riquadro può chiedere al programma."""

    def __init__(self, chat):
        self._chat = chat

    def misura(self, alto):
        self._chat.misura(alto)

    def usata(self):
        self._chat.toccata = time.time()

    def chiudi(self):
        threading.Thread(target=self._chat.chiudi, daemon=True).start()

    def grande(self):
        threading.Thread(target=self._chat.apri_grande, daemon=True).start()


class MiniChat:
    def __init__(self, indirizzo: str, hud, apri_grande, ostacolo=lambda: None, occupato=lambda: False):
        """hud: la figura (o la sfera) sopra cui sta; apri_grande: apre la finestra intera; ostacolo: il riquadro che c'è già
        sopra di lei (sinistra, alto, destra, basso) o None; occupato: c'è un gioco o un programma a tutto schermo davanti."""
        self.indirizzo, self.hud, self.apri_grande = indirizzo, hud, apri_grande
        self.ostacolo, self.occupato = ostacolo, occupato
        self.finestra, self.visibile, self.toccata = None, False, 0.0
        self.alto, self._dove = ALTO, None
        self._serratura = threading.Lock()

    # --- aprire e chiudere
    def apri(self) -> bool:
        """Compare sopra di lei, pronta per scrivere (False: non si riesce a crearla)."""
        with self._serratura:
            self.toccata = time.time()
            self.hud.mostra()
            if not self.visibile:
                if not self._pronta():
                    return False
                self.visibile, self._dove = True, None
                self._metti(subito=True)
                threading.Thread(target=self._segui, name="mini_chat", daemon=True).start()
            self._scrivi_qui()
            return True

    def chiudi(self):
        with self._serratura:
            if self.visibile:
                self.visibile = False
                self.finestra.hide()

    def apri_o_chiudi(self):
        """Il doppio clic su di lei."""
        if self.visibile:
            self.chiudi()
        elif not self.apri():
            self.apri_grande()

    def misura(self, alto):
        """La pagina dice quanto è alto quello che c'è scritto."""
        try:
            self.alto = max(90, min(MASSIMO, int(alto)))
        except (TypeError, ValueError):
            return
        if self.visibile:
            self._metti(subito=True)

    # --- la finestra
    def _pronta(self) -> bool:
        if self.finestra is not None and self._hwnd():
            return True
        import webview

        try:
            letta = threading.Event()
            self.finestra = webview.create_window(TITOLO, self.indirizzo, width=LARGO, height=ALTO, x=-20000, y=-20000, min_size=(120, 60),
                                                  frameless=True, easy_drag=False, on_top=True, hidden=True, text_select=True,
                                                  background_color="#140524", js_api=Pagina(self))
            self.finestra.events.loaded += lambda: letta.set()
            letta.wait(6)
        except Exception as e:  # noqa: BLE001 - senza il riquadro si apre la finestra intera
            log.warning("Mini chat non disponibile: %s", e)
            self.finestra = None
            return False
        h = self._hwnd()
        if h:  # niente pulsante nella barra delle app; su Windows 11 con gli angoli tondi
            u.SetWindowLongW(h, -20, (u.GetWindowLongW(h, -20) | 0x80) & ~0x40000)
            try:
                ctypes.WinDLL("dwmapi").DwmSetWindowAttribute(wintypes.HWND(h), 33, ctypes.byref(ctypes.c_int(2)), 4)
            except Exception:  # noqa: BLE001 - Windows 10: angoli dritti
                pass
            u.ShowWindow(h, 4)  # si dipinge fuori dallo schermo: se no, comparendo, per un attimo è un riquadro grigio
            time.sleep(0.25)
        return bool(h)

    def _hwnd(self) -> int:
        return u.FindWindowW(None, TITOLO) or 0

    def _scrivi_qui(self):
        """Davanti, con la tastiera nel campo dove si scrive."""
        try:
            from System import Func, Type

            forma = self.finestra.native

            def davanti():
                forma.Show()
                forma.Activate()
                forma.webview.Focus()
            forma.Invoke(Func[Type](davanti))
        except Exception as e:  # noqa: BLE001
            log.debug("Mini chat: %s", e)
            self.finestra.show()
        h = self._hwnd()
        if u.GetForegroundWindow() != h:  # aperta a voce: Windows vuole un tocco di tastiera per portarla davanti
            u.keybd_event(0x12, 0, 0, 0)
            u.keybd_event(0x12, 0, 2, 0)
            u.SetForegroundWindow(h)
        try:
            self.finestra.evaluate_js("window.aperta && window.aperta(); 0")
        except Exception as e:  # noqa: BLE001
            log.debug("Mini chat: %s", e)

    # --- dove sta
    def _posto(self) -> tuple[int, int, int, int]:
        s = ctypes.windll.user32.GetDpiForSystem() / 96 or 1.0
        area, margine, stacco = self.hud.area(), round(MARGINE * s), round(STACCO * s)
        w, h = round(LARGO * s), min(round(self.alto * s), area.bottom - area.top - 2 * margine)
        sinistra, su, largo, _, angolo = self.hud.rettangolo()
        if self.hud.figura:  # sopra la sua testa, centrata
            cx, cima = self.hud.punto_sopra()
            x, y = cx - w // 2, cima - stacco - h
        else:  # la sfera sta in un angolo
            x = sinistra if angolo.endswith("s") else sinistra + largo - w
            y = su + largo + stacco if angolo.startswith("a") else su - stacco - h
        spazio = cima - stacco - area.top - margine if self.hud.figura else max(su - area.top, area.bottom - su - largo)
        ostacolo = self.ostacolo()
        if ostacolo:  # sopra di lei c'è già il Visore: di fianco a quello
            a_sinistra, a_destra = ostacolo[0] - stacco - w, ostacolo[2] + stacco
            x = a_sinistra if a_sinistra >= area.left + margine else a_destra if a_destra + w <= area.right - margine else x
            y = min(ostacolo[3], area.bottom - margine) - h
        elif spazio >= round(SOPRA * s):  # sopra la testa: se lo schermo è basso si accorcia, e quello che c'è scritto scorre
            y, h = (cima - stacco - min(h, spazio), min(h, spazio)) if self.hud.figura else (y, h)
        else:  # sopra non ci sta: di fianco a lei
            x = sinistra - stacco - w if sinistra - stacco - w >= area.left + margine else sinistra + largo + stacco
            y = area.top + margine if self.hud.su_finestra else area.bottom - margine - h
        x = max(area.left + margine, min(area.right - margine - w, x))
        return int(x), int(max(area.top + margine, min(area.bottom - margine - h, y))), int(w), int(h)

    def _metti(self, subito: bool = False) -> bool:
        """La mette al suo posto (o un po' più vicino, se lei si sta spostando). Vero se si è mossa."""
        x, y, w, h = self._posto()
        if self._dove and not subito:
            px, py = self._dove[0] + (x - self._dove[0]) * 0.3, self._dove[1] + (y - self._dove[1]) * 0.3
            x, y = (x, y) if abs(x - px) + abs(y - py) < 1.5 else (px, py)
        if self._dove == (x, y, w, h):
            return False
        self._dove = (x, y, w, h)
        u.SetWindowPos(self._hwnd(), -1, round(x), round(y), w, h, 0x10 | 0x4000)
        return True

    def _segui(self):
        guarda = time.time() + 2
        while self.visibile:
            try:
                mossa = self._metti()
                adesso = time.time()
                if adesso > guarda:
                    guarda = adesso + 2
                    davanti = u.GetForegroundWindow() == self._hwnd()
                    if not davanti and (adesso - self.toccata > FERMA_DOPO or self.occupato()):
                        self.chiudi()
                time.sleep(0.016 if mossa else 0.05)
            except Exception as e:  # noqa: BLE001
                log.debug("Mini chat: %s", e)
                time.sleep(0.5)
