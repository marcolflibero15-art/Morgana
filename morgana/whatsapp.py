"""WhatsApp sul PC senza «guardare» lo schermo: Morgana usa l'interfaccia di accessibilità di Windows (quella dei
lettori di schermo) per cercare il contatto per nome tra quelli di WhatsApp, aprire la chat e controllare che sia
proprio lei prima di inviare: la casella del messaggio si chiama «Digita un messaggio per <nome>».
Veloce (un paio di secondi) e senza bisogno della vista, che con i cervelli gratuiti è lenta e a volte non risponde.
"""
import ctypes
import logging
import re
import time
import unicodedata

log = logging.getLogger("morgana.whatsapp")
CLASSE, TITOLO = "WinUIDesktopWin32WindowClass", "WhatsApp"
CERCA = ("cerca o avvia", "search or start", "cerca")
SCRIVI = ("digita un messaggio per ", "type a message to ", "scrivi un messaggio a ")
IO = {"me", "me stesso", "me stessa", "io", "a me", "tu", "te stesso", "messaggio a te stesso", "messaggi a te stesso"}


class ErroreWhatsApp(Exception):
    """Qualcosa non torna: non si invia niente (il messaggio spiega cosa)."""


def norm(testo: str) -> str:
    testo = unicodedata.normalize("NFKD", (testo or "").lower())
    testo = "".join(c for c in testo if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[^\w()\s]", " ", testo)).strip()


class _Uia:
    """L'interfaccia di accessibilità, pronta nel filo che la usa (COM vuole essere inizializzato lì)."""

    def __init__(self):
        import comtypes
        import comtypes.client

        comtypes.CoInitialize()
        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen import UIAutomationClient as UIA

        self.UIA = UIA
        self.uia = comtypes.client.CreateObject(UIA.CUIAutomation, interface=UIA.IUIAutomation)
        self.cache = self.uia.CreateCacheRequest()
        for p in (UIA.UIA_NamePropertyId, UIA.UIA_ControlTypePropertyId, UIA.UIA_BoundingRectanglePropertyId):
            self.cache.AddProperty(p)

    def trova(self, hwnd: int, tipo: int) -> list:
        """Gli elementi visibili di un tipo, cercati solo dentro la pagina di WhatsApp (0,02 secondi invece di 2:
        la finestra intera contiene la pagina due volte), senza doppioni."""
        UIA = self.UIA
        radice = self.uia.ElementFromHandle(hwnd)
        pagina = radice.FindFirst(UIA.TreeScope_Descendants,
                                  self.uia.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId,
                                                                   UIA.UIA_DocumentControlTypeId)) or radice
        condizione = self.uia.CreateAndCondition(self.uia.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId, tipo),
                                                 self.uia.CreatePropertyCondition(UIA.UIA_IsOffscreenPropertyId, False))
        trovati = pagina.FindAllBuildCache(UIA.TreeScope_Descendants, condizione, self.cache)
        visti, elementi = set(), []
        for i in range(trovati.Length if trovati else 0):
            el = trovati.GetElement(i)
            r = el.CachedBoundingRectangle
            chiave = (el.CachedName, r.left, r.top, r.right, r.bottom)
            if chiave not in visti and r.right > r.left:
                visti.add(chiave)
                elementi.append(el)
        return elementi

    def testo_di(self, el) -> str:
        for pattern, interfaccia in ((self.UIA.UIA_ValuePatternId, self.UIA.IUIAutomationValuePattern),
                                     (self.UIA.UIA_TextPatternId, self.UIA.IUIAutomationTextPattern)):
            try:
                p = el.GetCurrentPattern(pattern).QueryInterface(interfaccia)
                testo = p.CurrentValue if pattern == self.UIA.UIA_ValuePatternId else p.DocumentRange.GetText(-1)
                if testo is not None:
                    return testo
            except Exception:
                continue
        return ""


def finestra(apri: bool = True) -> int:
    """La finestra di WhatsApp, visibile e davanti (se era chiusa nell'area di notifica la si riapre)."""
    from . import computer, finestre

    u = ctypes.windll.user32
    hwnd = u.FindWindowW(CLASSE, TITOLO)
    if (not hwnd or not u.IsWindowVisible(hwnd)) and apri:
        computer.apri_app("WhatsApp")
        for _ in range(30):
            time.sleep(0.5)
            hwnd = u.FindWindowW(CLASSE, TITOLO)
            if hwnd and u.IsWindowVisible(hwnd):
                break
    if not hwnd or not u.IsWindowVisible(hwnd):
        raise ErroreWhatsApp("Non riesco ad aprire WhatsApp sul PC.")
    finestre.porta_davanti(hwnd)
    time.sleep(0.6)  # la pagina dentro si sveglia
    return hwnd


def _centro(el) -> tuple[int, int]:
    r = el.CachedBoundingRectangle
    return (r.left + r.right) // 2, (r.top + r.bottom) // 2


def _casella_messaggio(u: _Uia, hwnd: int):
    """(casella, nome della chat aperta) oppure (None, "") se nessuna chat è aperta."""
    for el in u.trova(hwnd, u.UIA.UIA_EditControlTypeId):
        nome = el.CachedName or ""
        for prefisso in SCRIVI:
            if nome.lower().startswith(prefisso):
                return el, nome[len(prefisso):].strip()
    return None, ""


def _senza_tu(nome: str) -> str:
    return re.sub(r"\((tu|you)\)$", "", nome).strip()


# dopo il nome, nelle righe della lista, viene l'ora o il giorno dell'ultimo messaggio («Papà 20:08 ...»)
DOPO_IL_NOME = re.compile(r"^(\d{1,2} \d{2}( \d{2,4})?|ieri|oggi|lunedi|martedi|mercoledi|giovedi|venerdi|sabato|"
                          r"domenica|yesterday|today)\b")
_titolo_io = ""  # come si chiama la chat con sé stessi (la casella del messaggio non dice «(tu)»)


def titolo_riga(riga: str, voluto: str) -> str:
    """Se la riga della lista è la chat voluta, il suo nome (normalizzato); "" se è un'altra.
    «Luca» non è «Luca Rossi»: dopo il nome deve venire l'ora, il giorno o niente."""
    riga, voluto = norm(riga), norm(voluto)
    if voluto in IO:
        trovato = re.match(r"(.*?)\((tu|you)\)", riga)
        return trovato.group(1).strip() if trovato else ""
    for nome in (voluto, voluto + " (tu)"):
        if riga == nome or (riga.startswith(nome + " ") and DOPO_IL_NOME.match(riga[len(nome) + 1:])):
            return voluto
    return ""


def _stessa(aperta: str, titolo: str) -> bool:
    """La chat aperta (la casella «Digita un messaggio per ...») è quella con questo nome?"""
    if norm(titolo) in IO:
        return bool(_titolo_io) and _senza_tu(norm(aperta)) == _titolo_io
    return _senza_tu(norm(aperta)) == _senza_tu(norm(titolo))


def apri_chat(nome: str) -> tuple[_Uia, int, object, str]:
    """Apre la chat di `nome` (un contatto o gruppo di WhatsApp; «me stesso» = la chat con sé stessi).
    Restituisce (uia, finestra, casella del messaggio, nome esatto della chat)."""
    from . import config, finestre

    u, hwnd = _Uia(), finestra()
    casella, aperta = _casella_messaggio(u, hwnd)
    if casella is not None and _stessa(aperta, nome):
        return u, hwnd, casella, aperta  # è già quella aperta
    # la casella di ricerca: quando la si tocca perde il nome («Cerca o avvia...» diventa vuoto), quindi la si tiene
    # da parte come elemento invece di ricercarla; se l'ha già perso, è la casella più in alto (non quella del messaggio)
    caselle = u.trova(hwnd, u.UIA.UIA_EditControlTypeId)
    cerca = next((e for e in caselle if (e.CachedName or "").lower().startswith(CERCA)), None) or min(
        (e for e in caselle if not (e.CachedName or "").lower().startswith(SCRIVI)),
        key=lambda e: e.CachedBoundingRectangle.top, default=None)
    if cerca is None:
        raise ErroreWhatsApp("Non trovo la casella di ricerca di WhatsApp.")
    da_cercare = config.NOME_UTENTE if norm(nome) in IO else nome
    for _ in range(2):
        finestre.clicca(*_centro(cerca))
        time.sleep(0.3)
        finestre.premi("ctrl", "a")
        finestre.incolla(da_cercare)
        time.sleep(0.3)
        if norm(da_cercare) in norm(u.testo_di(cerca)):
            break
    else:
        raise ErroreWhatsApp("Non riesco a scrivere nella ricerca di WhatsApp.")
    global _titolo_io
    r_cerca = cerca.CachedBoundingRectangle
    candidati, esatti = [], []
    for attesa in (0.8, 1.2, 2.0):  # i risultati arrivano in meno di un secondo
        time.sleep(attesa)
        candidati = [e for e in u.trova(hwnd, u.UIA.UIA_DataItemControlTypeId)
                     if e.CachedBoundingRectangle.top > r_cerca.bottom and e.CachedBoundingRectangle.left < r_cerca.right
                     and (e.CachedName or "").strip()]
        esatti = [(e, titolo_riga(e.CachedName, nome)) for e in candidati]
        esatti = [(e, t) for e, t in esatti if t]
        if esatti:
            break
    if not esatti:
        simili = sorted({re.split(r"\s\d{1,2}:\d{2}", e.CachedName.strip())[0] for e in candidati
                         if norm(nome) in norm(e.CachedName)})[:3]
        finestre.premi("escape")
        if simili:
            raise ErroreWhatsApp(f"Su WhatsApp non trovo esattamente «{nome}»; ci sono: {', '.join(simili)}. Quale?")
        raise ErroreWhatsApp(f"Su WhatsApp non trovo nessuna chat che si chiami «{nome}».")
    # il più in alto (il primo risultato) e il più piccolo (il titolo, non tutta la riga)
    scelto, titolo = min(esatti, key=lambda x: (x[0].CachedBoundingRectangle.top, x[0].CachedBoundingRectangle.bottom
                                                - x[0].CachedBoundingRectangle.top))
    if norm(nome) in IO:
        _titolo_io = titolo
    finestre.clicca(*_centro(scelto))
    for _ in range(5):
        time.sleep(0.4)
        casella, aperta = _casella_messaggio(u, hwnd)
        if casella is not None and _senza_tu(norm(aperta)) == titolo:
            return u, hwnd, casella, aperta
    raise ErroreWhatsApp(f"Ho cercato «{nome}» ma la chat aperta non è la sua: non ho scritto niente.")


def invia(nome: str, testo: str) -> str:
    """Scrive e invia `testo` nella chat di `nome`. Solleva ErroreWhatsApp se qualcosa non torna (e non invia)."""
    from . import finestre

    u, hwnd, casella, chat = apri_chat(nome)
    finestre.clicca(*_centro(casella))
    finestre.premi("ctrl", "a")  # se c'era una bozza la si sostituisce
    finestre.incolla(testo)
    time.sleep(0.4)
    _, aperta = _casella_messaggio(u, hwnd)
    scritto = norm(u.testo_di(casella))
    if not _stessa(aperta, chat) or (scritto and norm(testo)[:40] not in scritto):
        finestre.premi("ctrl", "a")
        finestre.premi("backspace")
        raise ErroreWhatsApp("Qualcosa non tornava nella chat, quindi non ho inviato niente e ho tolto il testo.")
    finestre.premi("enter")
    time.sleep(0.8)
    log.info("Messaggio WhatsApp inviato a %s (%d caratteri)", chat, len(testo))
    return chat
