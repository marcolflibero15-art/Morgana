"""WhatsApp sul PC senza «guardare» lo schermo: Morgana usa l'interfaccia di accessibilità di Windows (quella dei
lettori di schermo) per cercare il contatto per nome tra quelli di WhatsApp, aprire la chat e controllare che sia
proprio lei prima di inviare: la casella del messaggio si chiama «Digita un messaggio per <nome>».
Allo stesso modo legge quali chat sono ancora da leggere, dalla lista e senza aprirne nessuna: chi ha scritto non vede le
spunte blu, e il mouse non si muove.
Veloce (un paio di secondi) e senza bisogno della vista, che con i cervelli gratuiti è lenta e a volte non risponde.
"""
import ctypes
import logging
import re
import threading
import time
import unicodedata

log = logging.getLogger("morgana.whatsapp")
CLASSE, TITOLO = "WinUIDesktopWin32WindowClass", "WhatsApp"
CERCA = ("cerca o avvia", "search or start", "cerca")
SCRIVI = ("digita un messaggio per ", "type a message to ", "scrivi un messaggio a ")
IO = {"me", "me stesso", "me stessa", "io", "a me", "tu", "te stesso", "messaggio a te stesso", "messaggi a te stesso"}


class ErroreWhatsApp(Exception):
    """Qualcosa non torna: non si invia niente (il messaggio spiega cosa)."""


class InCaricamento(ErroreWhatsApp):
    """WhatsApp sta ancora scaricando i messaggi arretrati (`quanto`: la percentuale, se la dice)."""

    def __init__(self, quanto: str = ""):
        super().__init__("WhatsApp sta ancora scaricando i messaggi")
        self.quanto = quanto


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


# --- Le chat da leggere ----------------------------------------------------------------------------------------------
_QUANDO = (r"(?:\d{1,2}[:.]\d{2}(?: ?[ap]m)?|ieri|oggi|yesterday|today|lunedì|martedì|mercoledì|giovedì|venerdì|sabato|domenica|"
           r"monday|tuesday|wednesday|thursday|friday|saturday|sunday|\d{1,2}/\d{1,2}/\d{2,4})")
_NON_LETTI = re.compile(r"^(?:(\d+) (?:messagg\w+ non lett\w+|unread messages?)|(?:messagg\w+ )?non lett\w+|da leggere|unread)\s+", re.I)
_SEGNI = re.compile(r"\s*\b(?:chat (?:silenziata|fissata)|(?:muted|pinned) chat)\b\s*", re.I)
_SILENZIATA = re.compile(r"chat silenziata|muted chat", re.I)
_FILTRO = re.compile(r"(?:da leggere|non lette|unread)(?: (\d+)\+?)?", re.I)
_TUTTE = re.compile(r"(?:tutte|tutti|all)(?: \d+\+?)?", re.I)
_lettura = threading.Lock()


def interpreta(righe: list[str]) -> list[dict]:
    """Le righe della lista come le dice l'accessibilità → [{"nome", "quanti", "quando", "testo", "gruppo", "silenziata",
    "da_leggere"}]. Ogni chat è una riga intera («2 messaggi non letti Mamma 20:08 Ci sei?») seguita dai suoi pezzi: la riga
    ripetuta, il titolo («2 messaggi non letti Mamma 20:08»), «Chat silenziata»."""
    chat, intera, pezzi = [], None, []

    def chiudi():
        if intera is None:
            return
        titolo = next((p for p in pezzi if p != intera and _SEGNI.sub("", p).strip()), "")
        segno = _NON_LETTI.match(titolo) or _NON_LETTI.match(intera)
        davanti = _NON_LETTI.match(intera)
        resto = intera[davanti.end():] if davanti else intera
        nome = _SEGNI.sub(" ", _NON_LETTI.sub("", titolo)).strip()
        con_ora = re.fullmatch(rf"(.+) ({_QUANDO})", nome, re.I | re.S)  # l'ultima: «Calcetto venerdì Ieri»
        if con_ora:
            nome, quando = con_ora.groups()
            testo = resto[len(nome) + 1 + len(quando):] if resto.startswith(nome) else ""
        else:  # un gruppo di una community: «Scuola Ieri Classe 5B testo», e il titolo è solo «Classe 5B»
            prima = re.match(rf"(.+?) ({_QUANDO}) (.*)", resto, re.I | re.S)
            quando = prima.group(2) if prima else ""
            dopo = _NON_LETTI.sub("", prima.group(3)) if prima else ""
            if not nome:
                nome, testo = (prima.group(1) if prima else resto[:40]), dopo
            else:
                testo = dopo[len(nome):] if dopo.startswith(nome) else dopo
        testo = _SEGNI.sub(" ", testo).strip()
        da_chi = re.match(r"~?\s*([^:\n]{1,60}?)\s*:\xa0\s*", testo)  # nei gruppi: «Luca: arrivo»
        chat.append({"nome": re.sub(r"\s+", " ", nome)[:60], "quanti": int(segno.group(1) or 0) if segno else 0, "quando": quando,
                     "testo": re.sub(r"\s+", " ", f"{da_chi.group(1)}: {testo[da_chi.end():]}" if da_chi else testo)[:600],
                     "gruppo": bool(da_chi) or not con_ora, "silenziata": any(_SILENZIATA.fullmatch(p.strip()) for p in pezzi)
                     or bool(_SILENZIATA.search(titolo)), "da_leggere": bool(segno)})

    for riga in righe:
        riga = (riga or "").strip()
        if not riga:
            continue
        if intera is not None and (riga == intera or riga in intera) and len(pezzi) < 6 and not (riga == intera and pezzi and pezzi[-1] != intera):
            pezzi.append(riga)
            continue
        chiudi()
        intera, pezzi = riga, []
    chiudi()
    return chat


class _Pagina:
    """La pagina di WhatsApp come la vede un lettore di schermo, anche con la finestra coperta o ridotta a icona."""

    def __init__(self, u: _Uia, hwnd: int):
        UIA = u.UIA
        self.u, self.elementi = u, []
        pagina = u.uia.ElementFromHandle(hwnd).FindFirst(UIA.TreeScope_Descendants, u.uia.CreatePropertyCondition(
            UIA.UIA_ControlTypePropertyId, UIA.UIA_DocumentControlTypeId))
        trovati = pagina.FindAllBuildCache(UIA.TreeScope_Descendants, u.uia.CreateTrueCondition(), u.cache) if pagina else None
        self.elementi = [trovati.GetElement(i) for i in range(trovati.Length)] if trovati else []

    def nomi(self, tipo: int) -> list[str]:
        return [e.CachedName or "" for e in self.elementi if e.CachedControlType == tipo]

    def bottone(self, espr: re.Pattern):
        """(elemento, trovato) del primo bottone (o scheda) con questo nome."""
        UIA = self.u.UIA
        for e in self.elementi:
            if e.CachedControlType in (UIA.UIA_ButtonControlTypeId, UIA.UIA_TabItemControlTypeId):
                m = espr.fullmatch(" ".join((e.CachedName or "").split()))
                if m:
                    return e, m
        return None, None

    def premi(self, el) -> bool:
        """Il bottone premuto senza mouse."""
        UIA = self.u.UIA
        for ident, interfaccia, metodo in ((UIA.UIA_TogglePatternId, UIA.IUIAutomationTogglePattern, "Toggle"),
                                           (UIA.UIA_InvokePatternId, UIA.IUIAutomationInvokePattern, "Invoke"),
                                           (UIA.UIA_SelectionItemPatternId, UIA.IUIAutomationSelectionItemPattern, "Select")):
            try:
                getattr(el.GetCurrentPattern(ident).QueryInterface(interfaccia), metodo)()
                return True
            except Exception:  # noqa: BLE001
                continue
        return False

    def acceso(self, el) -> bool:
        UIA = self.u.UIA
        try:
            return el.GetCurrentPattern(UIA.UIA_TogglePatternId).QueryInterface(UIA.IUIAutomationTogglePattern).CurrentToggleState == 1
        except Exception:  # noqa: BLE001
            return False

    def chat(self) -> list[dict]:
        return interpreta(self.nomi(self.u.UIA.UIA_DataItemControlTypeId))


def _aspetta_lista(u: _Uia, hwnd: int, fino: float) -> _Pagina:
    """La pagina con la lista delle chat. InCaricamento: ci mette ancora; ErroreWhatsApp: non è collegato."""
    UIA = u.UIA
    while True:
        p = _Pagina(u, hwnd)
        if p.nomi(UIA.UIA_DataItemControlTypeId) or p.bottone(_FILTRO)[0]:
            return p
        scritte = " ".join(p.nomi(UIA.UIA_TextControlTypeId))
        if re.search(r"codice qr|qr code|collega (un|con|il)|accedi|log ?in|link (a|with)", scritte, re.I):
            raise ErroreWhatsApp("WhatsApp sul PC non è collegato al telefono: va aperto e collegato con il codice QR.")
        if time.time() >= fino:
            quanto = re.search(r"(\d{1,3}) ?%", scritte)
            if quanto or UIA.UIA_ProgressBarControlTypeId in {e.CachedControlType for e in p.elementi}:
                raise InCaricamento(quanto.group(1) if quanto else "")
            raise ErroreWhatsApp("WhatsApp sul PC è aperto ma non mostra le chat.")
        time.sleep(0.5)


def _torna_a_tutte(u: _Uia, hwnd: int):
    """Il filtro della lista di nuovo su «Tutte», com'era. A volte la pagina lo sente in ritardo: si controlla."""
    for _ in range(4):
        pagina = _Pagina(u, hwnd)
        tutte, _m = pagina.bottone(_TUTTE)
        if tutte is None or pagina.acceso(tutte):
            return
        pagina.premi(tutte)
        time.sleep(0.5)
    log.warning("Il filtro delle chat di WhatsApp non è tornato su «Tutte»")


def da_leggere(apri: bool = True, attesa: float = 20, riduci: bool = True) -> list[dict]:
    """Le chat con messaggi non letti, dalla più recente (vedi interpreta). Se la finestra non c'è la apre, aspetta che abbia
    caricato, la riduce a icona e rimette davanti quella di prima. Con `apri` falso (sta giocando) non apre e non mostra
    niente: legge solo quello che si vede già."""
    from . import computer

    u32 = ctypes.windll.user32
    with _lettura:
        hwnd, prima, aperta, a_icona = u32.FindWindowW(CLASSE, TITOLO), u32.GetForegroundWindow(), False, False
        if not hwnd or not u32.IsWindowVisible(hwnd):
            if not apri:
                raise ErroreWhatsApp("WhatsApp sul PC è chiuso.")
            if not computer.trova_app("WhatsApp", preciso=True):
                raise ErroreWhatsApp("WhatsApp non è installato su questo PC.")
            esito = computer.apri_app("WhatsApp")
            fine = time.time() + 15
            while time.time() < fine and not (hwnd and u32.IsWindowVisible(hwnd)):
                time.sleep(0.3)
                hwnd = u32.FindWindowW(CLASSE, TITOLO)
            if not hwnd or not u32.IsWindowVisible(hwnd):
                log.info("WhatsApp non si è aperto: %s", esito)
                raise ErroreWhatsApp("Non riesco ad aprire WhatsApp sul PC.")
            aperta = True
        u = _Uia()
        try:
            pagina = _aspetta_lista(u, hwnd, time.time() + attesa)
        except InCaricamento:
            if u32.IsIconic(hwnd):  # ridotta a icona smette di scaricare
                u32.ShowWindow(hwnd, 4)  # visibile, senza portarla davanti
            raise
        chat = [c for c in pagina.chat() if c["da_leggere"]]
        filtro, quante = pagina.bottone(_FILTRO)
        totale = int(quante.group(1) or 0) if quante else 0
        if totale > len(chat) and not pagina.acceso(filtro) and (apri or not u32.IsIconic(hwnd)):
            # le altre sono più in basso: il filtro «Da leggere» le mostra tutte (a icona la pagina non si ridisegna)
            a_icona = bool(u32.IsIconic(hwnd))
            if a_icona:
                u32.ShowWindow(hwnd, 4)  # visibile, senza portarla davanti
                time.sleep(0.6)
                filtro = _Pagina(u, hwnd).bottone(_FILTRO)[0] or filtro
            nuove = []
            if pagina.premi(filtro):
                for _ in range(12):
                    time.sleep(0.25)
                    pagina = _Pagina(u, hwnd)
                    acceso = pagina.bottone(_FILTRO)[0]
                    nuove = [c for c in pagina.chat() if c["da_leggere"]] if acceso is not None and pagina.acceso(acceso) else []
                    if len(nuove) >= min(totale, 8):
                        break
                _torna_a_tutte(u, hwnd)
            chat = nuove if len(nuove) >= len(chat) else chat
        if a_icona or (riduci and aperta):
            u32.ShowWindow(hwnd, 7)  # a icona, senza cambiare la finestra che si sta usando
            if prima and prima != hwnd:
                u32.SetForegroundWindow(prima)
        log.info("Chat da leggere su WhatsApp: %d (il filtro ne dice %d)", len(chat), totale)
        return chat


def riduci():
    """La finestra di WhatsApp a icona (dopo averla lasciata aperta per scaricare)."""
    hwnd = ctypes.windll.user32.FindWindowW(CLASSE, TITOLO)
    if hwnd:
        ctypes.windll.user32.ShowWindow(hwnd, 6)
