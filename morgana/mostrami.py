"""Imparare guardando: l'utente fa una cosa una volta sul computer, Morgana la guarda e poi la rifà.

Mentre guarda annota i passi per quello che sono («clicca Salva in Excel»), non dove stava il mouse: così funziona anche se la finestra si
è spostata o è più piccola. Quando la rifà preme i pulsanti direttamente, senza rubare il mouse se può farne a meno.

Riservatezza: guarda solo tra «guarda come faccio» e «ho finito». Non registra i tasti: di quello che si scrive legge il campo a scrittura
finita, e mai i campi delle password, dei codici o delle carte (lì si ferma e li scrive l'utente). Tutto resta su questo computer: nessun
passo va ai cervelli online. Pagare e comprare non lo rifà mai; per inviare o eliminare qualcosa avvisa prima di cominciare. Esc la ferma.
"""
import asyncio
import ctypes
import json
import logging
import os
import queue
import re
import sys
import threading
import time
from pathlib import Path

from . import config, ricordi

log = logging.getLogger("morgana.mostrami")
WINDOWS = sys.platform == "win32"
MASSIMI_PASSI = 60
TEMPO_MASSIMO = 10 * 60
SENZA_FARE = 4 * 60       # secondi senza niente: probabilmente ha finito e si è scordato di dirlo
ATTESA_ELEMENTO = 10      # quanto si aspetta che compaia un pulsante
LUNGO = 20000             # caratteri: oltre, un documento non si confronta
PRIVATO = re.compile(r"passw|\bpwd\b|\bpin\b|codice (?:di sicurezza|segreto|otp|utente)|\botp\b|\bcvv\b|\bcvc\b|carta di credito|numero (?:della )?carta|card number|\biban\b|"
                     r"security code|one.time|verification code|codice di verifica|chiave (?:api|segreta)|\btoken\b|secret", re.I)
MAI = re.compile(r"^(?:.{0,12}\b)?(?:paga|acquista|compra|pay|buy|checkout|bonifico|ordina ora|invia ordine|conferma (?:e paga|ordine|pagamento|acquisto)|place order|"
                 r"trasferisci|preleva|deposita|scommetti)\b", re.I)
DELICATO = re.compile(r"\b(?:invia|manda|spedisci|send|pubblica|publish|post|elimina|cancella|delete|rimuovi|remove|svuota|disinstalla|uninstall|formatta|format|accetta|accept|"
                      r"firma|condividi|share|sovrascrivi|ripristina|reset|arresta|spegni)\b", re.I)
WEB = {"Chrome", "Gecko"}   # pagine dentro un programma: lì un «documento» si scrive solo se la pagina lo permette
BANCA = re.compile(r"\b(?:home banking|internet banking|banca|banking|paypal|poste ?pay|bancoposta|satispay|revolut|unicredit|intesa sanpaolo|fineco|binance|coinbase|"
                   r"keepass|bitwarden|1password|lastpass)\b", re.I)
BROWSER = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe"}
SISTEMA = {"searchhost.exe", "startmenuexperiencehost.exe", "shellexperiencehost.exe", "textinputhost.exe", "lockapp.exe", "consent.exe", "credentialuibroker.exe"}
_TIPI = {50000: "pulsante", 50001: "calendario", 50002: "casella", 50003: "menu a tendina", 50004: "campo", 50005: "link", 50006: "immagine", 50007: "voce",
         50008: "elenco", 50009: "menu", 50010: "barra dei menu", 50011: "voce di menu", 50013: "opzione", 50016: "cursore", 50019: "scheda", 50020: "testo",
         50024: "voce", 50025: "elemento", 50026: "gruppo", 50029: "riga", 50030: "documento", 50031: "pulsante", 50032: "finestra", 50033: "riquadro", 50035: "colonna"}
SI_PREMONO = {50000, 50002, 50003, 50004, 50005, 50007, 50011, 50013, 50016, 50019, 50024, 50029, 50030, 50031, 50035}
SI_SCRIVE = {50004, 50030, 50003}

ascolto: "Registratore | None" = None
al_lavoro: dict = {}
sospesa: dict = {}         # ferma a una password o a un pagamento: da dove riprendere
_fermati = threading.Event()


class Problema(Exception):
    """Una cosa da dire all'utente così com'è."""


def disponibile() -> str:
    """'' se su questo computer si può, se no il perché."""
    if not WINDOWS:
        return "su questo computer non posso guardare le finestre: mi serve Windows"
    try:
        import comtypes  # noqa: F401
    except ImportError:
        return "mi manca un pezzo per leggere le finestre (comtypes): rifai l'installazione di Morgana"
    return ""


# --- Dove stanno ------------------------------------------------------------------------------------------------------------------------
def _cartella() -> Path:
    return config.DATI / "mostrati"


def scheda(uno: str) -> dict | None:
    if not re.fullmatch(r"[a-z0-9_]{1,48}", uno or ""):
        return None
    try:
        d = json.loads((_cartella() / f"{uno}.json").read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and d.get("passi") else None
    except (OSError, ValueError):
        return None


def tutte() -> list[dict]:
    schede = [s for f in (_cartella().glob("*.json") if _cartella().is_dir() else ()) if (s := scheda(f.stem))]
    return sorted((s for s in schede if not s.get("tolta")), key=lambda s: -s.get("creata", 0))


def tolte() -> list[dict]:
    schede = [s for f in (_cartella().glob("*.json") if _cartella().is_dir() else ()) if (s := scheda(f.stem))]
    return sorted((s for s in schede if s.get("tolta")), key=lambda s: -s["tolta"])[:8]


def _scrivi(s: dict):
    f = _cartella() / f"{s['id']}.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    nuovo = f.with_name(f.name + ".nuovo")
    nuovo.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8", newline="")
    nuovo.replace(f)


def trova(nome: str) -> dict | None:
    q = ricordi.semplice(re.sub(r"^(?:come (?:si fa|faccio|fare) |a )", "", (nome or "").strip(), flags=re.I))
    if len(q) < 3:
        return None
    tra = tutte()
    return next((s for s in tra if ricordi.semplice(s["nome"]) == q or s["id"] == nome), None) or \
        next((s for s in tra if ricordi.e_questa(s["nome"], q)), None)


def salva(nome: str, passi: list[dict]) -> dict:
    nome = " ".join((nome or "").split())[:50] or "Quello che mi hai mostrato"
    base = re.sub(r"[^a-z0-9]+", "_", ricordi.semplice(nome))[:28].strip("_") or "mostrata"
    uno, n = base, 2
    while (_cartella() / f"{uno}.json").exists():
        uno, n = f"{base}_{n}", n + 1
    s = {"id": uno, "nome": nome, "icona": "🎬", "creata": time.time(), "passi": passi, "usi": 0, "ultimo": 0, "sempre": False}
    _scrivi(s)
    log.info("Imparata guardando: «%s», %d passi", nome, len(passi))
    return s


def togli(uno: str) -> dict | None:
    """Messa da parte: non compare più, ma se la richiede torna («rimetti»)."""
    s = scheda(uno)
    if s:
        _scrivi({**s, "tolta": time.time()})
    return s


def rimetti(uno: str) -> dict | None:
    s = scheda(uno)
    if s:
        s.pop("tolta", None)
        _scrivi(s)
    return s


def cambia(uno: str, **cambi) -> dict:
    """Dal pannello: il nome, togliere un passo, un testo che cambia ogni volta, non chiedere più."""
    s = scheda(uno)
    if not s:
        raise Problema("quella non la trovo")
    n = cambi.get("passo")
    if isinstance(n, int) and 0 <= n < len(s["passi"]):
        if cambi.get("via"):
            if len(s["passi"]) == 1:
                raise Problema("è l'unico passo: se non serve, togli tutta la procedura")
            s["passi"].pop(n)
        elif "chiedi" in cambi and s["passi"][n]["tipo"] == "scrivi":
            s["passi"][n]["chiedi"] = bool(cambi["chiedi"])
    if str(cambi.get("nome") or "").strip():
        s["nome"] = " ".join(str(cambi["nome"]).split())[:50]
    if "sempre" in cambi:
        if cambi["sempre"] and delicati(s):
            raise Problema("questa invia o elimina qualcosa: ogni volta te lo chiedo")
        s["sempre"] = bool(cambi["sempre"])
    _scrivi(s)
    return s


# --- A parole ------------------------------------------------------------------------------------------------------------------------------
def _app(p: dict) -> str:
    titolo = re.split(r" [-–—|] ", p.get("titolo") or "")[-1].strip()
    exe = Path(p.get("programma") or "").stem
    return (titolo if 1 < len(titolo) <= 30 else "") or exe.capitalize() or "una finestra"


def passo_a_parole(p: dict) -> str:
    dove = p.get("dove") or {}
    nome = f"«{dove['nome'][:50]}»" if dove.get("nome") else f"un {dove.get('cosa') or 'punto'}"
    if p["tipo"] == "programma":
        return f"Apro {_app(p)}" + (f" su {p['indirizzo'].split('//')[-1].split('/')[0]}" if p.get("indirizzo") else "")
    if p["tipo"] == "clic":
        return f"{'Doppio clic' if p.get('doppio') else 'Clic destro' if p.get('destro') else 'Premo'} {'su ' if p.get('doppio') or p.get('destro') else ''}{nome}"
    if p["tipo"] == "scrivi":
        in_ = f" in {nome}" if dove.get("nome") else ""
        return f"Scrivo{in_} quello che mi dici" if p.get("chiedi") else f"Scrivo{in_} «{p['testo'][:60]}{'…' if len(p['testo']) > 60 else ''}»"
    if p["tipo"] == "privato":
        return f"Mi fermo: {nome} lo scrivi tu"
    if p["tipo"] == "continua_tu":
        return f"Mi fermo prima di {nome}: da lì continui tu"
    return f"Premo {p.get('tasti', '')}"


def delicati(s: dict) -> list[str]:
    return [passo_a_parole(p) for p in s["passi"] if p["tipo"] == "clic" and DELICATO.search((p.get("dove") or {}).get("nome", ""))]


# --- Leggere le finestre -----------------------------------------------------------------------------------------------------------------------
class Occhi:
    """L'accessibilità di Windows: che cosa c'è sotto il mouse, e ritrovarlo dopo. Va creata nel filo che la usa."""

    def __init__(self):
        import comtypes
        import comtypes.client

        comtypes.CoInitialize()
        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen import UIAutomationClient as UIA

        self.UIA = UIA
        try:  # un pulsante che apre una finestra può non rispondere finché non la si chiude: si aspetta poco
            self.uia = comtypes.client.CreateObject(UIA.CUIAutomation8, interface=UIA.IUIAutomation2)
            self.uia.TransactionTimeout = 4000
        except Exception:  # noqa: BLE001  (un Windows più vecchio)
            self.uia = comtypes.client.CreateObject(UIA.CUIAutomation, interface=UIA.IUIAutomation)
        self.sopra = self.uia.ControlViewWalker

    def sotto(self, x: int, y: int):
        """L'elemento che si preme in quel punto: il pulsante, non la scritta che ci sta dentro."""
        punto = self.UIA.tagPOINT() if hasattr(self.UIA, "tagPOINT") else ctypes.wintypes.POINT()
        punto.x, punto.y = int(x), int(y)
        return self.da_premere(self.uia.ElementFromPoint(punto))

    def da_premere(self, el):
        su = el
        for _ in range(4):
            if su is None:
                break
            if su.CurrentControlType in SI_PREMONO:
                return su
            su = self.sopra.GetParentElement(su)
        return el

    def con_il_fuoco(self):
        return self.uia.GetFocusedElement()

    def descrivi(self, el) -> dict:
        tipo = el.CurrentControlType
        nome = " ".join((el.CurrentName or "").split())
        # in un campo il nome è l'etichetta; in un documento può essere il titolo del file
        return {"nome": nome[:120], "tipo": tipo, "cosa": _TIPI.get(tipo, "punto"), "id": (el.CurrentAutomationId or "")[:120], "classe": (el.CurrentClassName or "")[:80],
                "privato": bool(el.CurrentIsPassword)}

    def scrivibile(self, el, dove: dict) -> bool:
        """Ci si può scrivere? Una pagina web intera è un «documento» anche lei, ma si legge soltanto."""
        if dove["tipo"] not in SI_SCRIVE:
            return False
        p = self._pezzo(el, "Value")
        if p is not None:
            return not p.CurrentIsReadOnly
        return dove["tipo"] != 50030 or el.CurrentFrameworkId not in WEB

    def stesso(self, a, b) -> bool:
        try:
            return bool(self.uia.CompareElements(a, b))
        except Exception:  # noqa: BLE001
            return False

    def _pezzo(self, el, quale: str):
        try:
            grezzo = el.GetCurrentPattern(getattr(self.UIA, f"UIA_{quale}PatternId"))
            return grezzo.QueryInterface(getattr(self.UIA, f"IUIAutomation{quale}Pattern")) if grezzo else None
        except Exception:  # noqa: BLE001  (quell'elemento non lo sa fare)
            return None

    def testo(self, el) -> str | None:
        p = self._pezzo(el, "Value")
        if p is not None:
            return p.CurrentValue or ""
        p = self._pezzo(el, "Text")
        try:
            return p.DocumentRange.GetText(LUNGO) if p is not None else None
        except Exception:  # noqa: BLE001
            return None

    def cerca(self, hwnd: int, dove: dict):
        """Lo stesso elemento di allora in questa finestra, o None. Prima il codice interno, poi il nome con lo stesso tipo, poi il nome."""
        U, radice = self.UIA, self.uia.ElementFromHandle(hwnd)
        vale = self.uia.CreatePropertyCondition
        prove = []
        if dove.get("id"):
            prove.append([(U.UIA_AutomationIdPropertyId, dove["id"]), (U.UIA_ControlTypePropertyId, dove["tipo"])])
        if dove.get("nome"):
            prove += [[(U.UIA_NamePropertyId, dove["nome"]), (U.UIA_ControlTypePropertyId, dove["tipo"])], [(U.UIA_NamePropertyId, dove["nome"])]]
        elif not dove.get("id"):
            prove.append([(U.UIA_ControlTypePropertyId, dove["tipo"]), (U.UIA_ClassNamePropertyId, dove.get("classe", ""))])
        for condizioni in prove:
            c = vale(*condizioni[0])
            for altra in condizioni[1:]:
                c = self.uia.CreateAndCondition(c, vale(*altra))
            el = radice.FindFirst(U.TreeScope_Descendants, c)
            # il codice interno a volte è un numero che cambia: se il nome non è lo stesso non ci si fida
            if el and not (dove.get("nome") and dove["tipo"] not in SI_SCRIVE and el.CurrentName and " ".join(el.CurrentName.split())[:120] != dove["nome"]):
                return el
        return None

    def premi(self, el) -> bool:
        """Lo preme senza mouse. False: questo elemento vuole un clic vero."""
        for quale, fai in (("Invoke", "Invoke"), ("Toggle", "Toggle"), ("SelectionItem", "Select")):
            p = self._pezzo(el, quale)
            if p is not None:
                getattr(p, fai)()
                return True
        p = self._pezzo(el, "ExpandCollapse")
        if p is not None:
            (p.Expand if p.CurrentExpandCollapseState == 0 else p.Collapse)()
            return True
        return False

    def scrivi(self, el, testo: str) -> bool:
        p = self._pezzo(el, "Value")
        if p is None or p.CurrentIsReadOnly:
            return False
        p.SetValue(testo)
        return True

    def centro(self, el) -> tuple[int, int] | None:
        r = el.CurrentBoundingRectangle
        return ((r.left + r.right) // 2, (r.top + r.bottom) // 2) if r.right > r.left and r.bottom > r.top else None

    def indirizzo(self, hwnd: int) -> str:
        """Il sito aperto nel browser, senza quello che viene dopo il «?» (può contenere dati personali)."""
        U = self.UIA
        el = self.uia.ElementFromHandle(hwnd).FindFirst(U.TreeScope_Descendants, self.uia.CreatePropertyCondition(U.UIA_ControlTypePropertyId, U.UIA_EditControlTypeId))
        t = (self.testo(el) or "").strip() if el else ""
        t = re.split(r"[?#]", t)[0]
        return (t if t.startswith("http") else f"https://{t}") if re.match(r"^(?:https?://)?[\w-]+(?:\.[\w-]+)+(?::\d+)?(?:/\S*)?$", t) else ""


def finestra_di(hwnd: int) -> dict:
    import psutil

    u = ctypes.windll.user32
    u.GetAncestor.restype = ctypes.c_void_p
    u.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    cima = u.GetAncestor(hwnd, 2) or hwnd
    buf, pid = ctypes.create_unicode_buffer(300), ctypes.c_ulong()
    u.GetWindowTextW(ctypes.c_void_p(cima), buf, 300)
    u.GetWindowThreadProcessId(ctypes.c_void_p(cima), ctypes.byref(pid))
    try:
        p = psutil.Process(pid.value)
        exe, nome = p.exe(), p.name().lower()
    except psutil.Error:
        exe, nome = "", ""
    return {"hwnd": cima, "titolo": buf.value, "pid": pid.value, "exe": exe, "programma": nome}


# --- Guardare ------------------------------------------------------------------------------------------------------------------------------------
class Registratore:
    """Dagli eventi (un clic, una scrittura, un tasto speciale) ai passi. Gli eventi arrivano da Ganci, o da una prova."""

    def __init__(self, nome: str = "", occhi=None, finestra=None):
        self.nome, self.passi, self.avvisi = nome, [], []
        self.inizio = self.ultimo = time.time()
        self._occhi, self._finestra = occhi, finestra or finestra_di
        self._campo, self._ultimo_clic, self._dentro, self._visto = None, (0, 0, 0.0), None, None
        self.fila: queue.Queue = queue.Queue()
        self._ganci, self._filo = None, None
        self.chiuso = False

    # il filo che legge le finestre: i ganci di Windows devono rispondere subito, quindi mettono in fila e basta
    def parti(self):
        self._ganci = Ganci(self.fila)
        self._filo = threading.Thread(target=self._gira, daemon=True, name="mostrami")
        self._filo.start()
        self._ganci.parti()

    def _gira(self):
        try:
            self._occhi = self._occhi or Occhi()
        except Exception:  # noqa: BLE001
            log.exception("Non riesco a leggere le finestre")
            self.avvisi.append("non riesco a leggere le finestre di questo computer")
            return
        fermo = False
        while True:
            try:
                e = self.fila.get(timeout=None if fermo else 0.35)
            except queue.Empty:  # si è fermato un attimo: com'è il campo in cui potrebbe scrivere?
                fermo = True
                try:
                    self.guarda_campo()
                except Exception:  # noqa: BLE001
                    self._visto = None
                continue
            fermo = False
            if e is None:
                self._chiudi_campo()
                return
            try:
                self.evento(e)
            except Exception as x:  # noqa: BLE001  (una finestra appena chiusa, un programma che non si lascia leggere)
                log.info("Passo non letto: %s", type(x).__name__)

    def ferma(self) -> list[dict]:
        self.chiuso = True
        if self._ganci:
            self._ganci.ferma()
        self.fila.put(None)
        if self._filo:
            self._filo.join(6)
        return pulisci(self.passi)

    def _in(self, f: dict) -> bool:
        """Il passo «apro il programma», se è cambiato. False: qui non si guarda (Morgana, Windows, banche e password)."""
        if f["programma"] in SISTEMA or (f["programma"] == "explorer.exe" and f["titolo"] in ("", "Program Manager")):
            return False
        if f["titolo"] == "Morgana" or f["pid"] in _miei_programmi():
            return False
        if BANCA.search(f["titolo"]):
            if "soldi" not in self.avvisi:
                self.avvisi.append("soldi")
            return False
        chi = (f["programma"], f["pid"])
        if chi != self._dentro:
            self._dentro = chi
            p = {"tipo": "programma", "programma": f["programma"], "exe": f["exe"], "titolo": f["titolo"][:120]}
            if f["programma"] in BROWSER and self._occhi:
                try:
                    p["indirizzo"] = self._occhi.indirizzo(f["hwnd"])
                except Exception:  # noqa: BLE001
                    pass
            self._aggiungi(p)
        return True

    def _aggiungi(self, p: dict):
        if len(self.passi) < MASSIMI_PASSI:
            self.passi.append(p)

    def evento(self, e: dict):
        self.ultimo = time.time()
        if e["cosa"] == "clic":
            self._chiudi_campo()
            f = self._finestra(e["hwnd"])
            if not self._in(f):
                return
            el = self._occhi.sotto(e["x"], e["y"])
            dove = self._occhi.descrivi(el)
            x, y, quando = self._ultimo_clic
            doppio = not e.get("destro") and abs(e["x"] - x) < 5 and abs(e["y"] - y) < 5 and e["quando"] - quando < 0.5
            self._ultimo_clic = (e["x"], e["y"], e["quando"])
            if doppio and self.passi and self.passi[-1]["tipo"] == "clic" and self.passi[-1]["dove"] == dove:
                self.passi[-1]["doppio"] = True
                return
            if MAI.search(dove["nome"]) and dove["tipo"] not in SI_SCRIVE:
                self._aggiungi({"tipo": "continua_tu", "dove": dove, "programma": f["programma"]})
                return
            if self._occhi.scrivibile(el, dove):  # potrebbe scriverci: si ricorda com'era prima
                self._campo = {"el": el, "dove": dove, "prima": self._leggi(el, dove), "scritto": False, "programma": f["programma"]}
            self._aggiungi({"tipo": "clic", "dove": dove, "destro": bool(e.get("destro")), "programma": f["programma"]})
        elif e["cosa"] == "scrive":
            if not self._campo:
                f = self._finestra(e["hwnd"])
                if not self._in(f):
                    return
                el = self._occhi.con_il_fuoco()
                dove = self._occhi.descrivi(el)
                if not (dove["privato"] or self._occhi.scrivibile(el, dove)):
                    return
                v = self._visto
                prima = v["testo"] if v and self._occhi.stesso(v["el"], el) else self._leggi(el, dove)
                self._campo = {"el": el, "dove": dove, "prima": prima if prima and len(prima) > 2 else "", "scritto": False, "programma": f["programma"]}
            self._campo["scritto"] = True
        elif e["cosa"] == "tasti":
            c = self._campo
            if c and c["dove"]["tipo"] == 50030 and e["tasti"] in ("enter", "shift+enter", "tab", "delete"):
                c["scritto"] = True  # in un documento andare a capo è scrivere
                return
            self._chiudi_campo()
            f = self._finestra(e["hwnd"])
            if self._in(f):
                self._aggiungi({"tipo": "tasti", "tasti": e["tasti"], "programma": f["programma"]})

    def guarda_campo(self):
        """Il campo con il cursore, prima che ci scriva: dopo si saprà cosa ha aggiunto."""
        self._visto = None
        if self._campo or not self._dentro:
            return
        el = self._occhi.con_il_fuoco()
        dove = self._occhi.descrivi(el)
        if self._occhi.scrivibile(el, dove):
            self._visto = {"el": el, "testo": self._leggi(el, dove)}

    def _leggi(self, el, dove: dict) -> str | None:
        if dove["privato"] or PRIVATO.search(f"{dove['nome']} {dove['id']}"):
            return None
        return self._occhi.testo(el)

    def _chiudi_campo(self):
        """Ha finito di scrivere lì: si legge com'è il campo adesso (mai se è privato)."""
        c, self._campo = self._campo, None
        if not c or not c["scritto"]:
            return
        dove, base = c["dove"], {"dove": c["dove"], "programma": c["programma"]}
        if dove["privato"] or PRIVATO.search(f"{dove['nome']} {dove['id']}"):
            self._aggiungi({"tipo": "privato", **base})
            return
        try:
            dopo = self._occhi.testo(c["el"])
        except Exception:  # noqa: BLE001
            dopo = None
        if dopo is None or len(dopo) >= LUNGO:  # un programma che non si lascia leggere, o un testo troppo lungo: glielo si chiederà
            self._aggiungi({"tipo": "scrivi", "testo": "", "chiedi": True, "modo": "incolla", **base})
            return
        testo, modo = _aggiunto(c["prima"], dopo, dove["tipo"])
        self._visto = {"el": c["el"], "testo": dopo}
        if _sembra_privato(testo):  # un numero di carta o un IBAN in un campo che non lo dice
            self._aggiungi({"tipo": "privato", **base})
        elif testo:
            self._aggiungi({"tipo": "scrivi", "testo": testo[:4000], "chiedi": False, "modo": modo, **base})


def _sembra_privato(testo: str) -> bool:
    """Un numero di carta (con il suo controllo) o un IBAN."""
    if re.search(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,4})?\b", testo or ""):
        return True
    for n in re.findall(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)", testo or ""):
        cifre = [int(c) for c in n if c.isdigit()]
        somma = sum(c if i % 2 == 0 else (c * 2 - 9 if c > 4 else c * 2) for i, c in enumerate(reversed(cifre)))
        if somma % 10 == 0 and len(set(cifre)) > 1:
            return True
    return False


def _miei_programmi() -> set[int]:
    from . import sistema

    return {os.getpid(), *getattr(sistema, "_MIEI_PID", ())}


def _aggiunto(prima: str | None, dopo: str, tipo: int) -> tuple[str, str]:
    """Quello che ha scritto e come rimetterlo: un campo si riempie intero, in un documento si aggiunge soltanto."""
    dopo = dopo.replace("\r\n", "\n").replace("\r", "\n")
    if tipo != 50030:
        return (dopo.strip("\n"), "tutto") if dopo != (prima or "") else ("", "tutto")
    prima = (prima or "").replace("\r\n", "\n").replace("\r", "\n")
    i = 0
    while i < min(len(prima), len(dopo)) and prima[i] == dopo[i]:
        i += 1
    j = 0
    while j < min(len(prima), len(dopo)) - i and prima[-1 - j] == dopo[-1 - j]:
        j += 1
    return dopo[i:len(dopo) - j].strip("\n"), "incolla"


def pulisci(passi: list[dict]) -> list[dict]:
    """Toglie quello che non serve: il clic sul campo in cui poi scrive, i programmi aperti e basta, i passi doppi."""
    puliti = []
    for p in passi:
        prima = puliti[-1] if puliti else None
        if prima and p["tipo"] in ("scrivi", "privato") and prima["tipo"] == "clic" and prima["dove"] == p["dove"]:
            puliti.pop()
        elif prima and prima["tipo"] == p["tipo"] == "programma":
            puliti.pop()
        elif prima and p["tipo"] == "tasti" and prima == p and p["tasti"] in ("ctrl+c", "esc"):
            continue
        puliti.append(p)
    while puliti and puliti[-1]["tipo"] == "programma" and len(puliti) > 1:  # l'ultimo è tornare da Morgana
        puliti.pop()
    return puliti


class Ganci:
    """Clic e tasti di tutto il computer, ma dei tasti normali si sa solo che «sta scrivendo»: quali siano non si guarda."""
    SPECIALI = {0x0D: "enter", 0x09: "tab", 0x1B: "esc", 0x2E: "delete", 0x21: "pageup", 0x22: "pagedown", **{0x6F + n: f"f{n}" for n in range(1, 13)}}
    SEMPLICI = {0x10, 0x11, 0x12, 0x14, 0x5B, 0x5C, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0x25, 0x26, 0x27, 0x28, 0x24, 0x23, 0x90, 0x91, 0xAD, 0xAE, 0xAF, 0xB0, 0xB1, 0xB2, 0xB3}

    def __init__(self, fila):
        self.fila, self._id = fila, 0
        self._pronto = threading.Event()

    def parti(self):
        threading.Thread(target=self._gira, daemon=True, name="mostrami-ganci").start()
        self._pronto.wait(3)

    def ferma(self):
        if self._id:
            ctypes.windll.user32.PostThreadMessageW(self._id, 0x0012, 0, 0)  # WM_QUIT

    def _gira(self):
        from ctypes import wintypes as w

        class Mouse(ctypes.Structure):
            _fields_ = [("pt", w.POINT), ("dati", w.DWORD), ("flags", w.DWORD), ("time", w.DWORD), ("extra", ctypes.c_size_t)]

        class Tasto(ctypes.Structure):
            _fields_ = [("vk", w.DWORD), ("scan", w.DWORD), ("flags", w.DWORD), ("time", w.DWORD), ("extra", ctypes.c_size_t)]

        u, k = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
        tipo = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, w.WPARAM, w.LPARAM)
        u.CallNextHookEx.argtypes, u.CallNextHookEx.restype = [w.HHOOK, ctypes.c_int, w.WPARAM, w.LPARAM], ctypes.c_ssize_t
        u.SetWindowsHookExW.argtypes, u.SetWindowsHookExW.restype = [ctypes.c_int, tipo, w.HINSTANCE, w.DWORD], w.HHOOK
        u.WindowFromPoint.argtypes, u.WindowFromPoint.restype = [w.POINT], w.HWND
        u.GetForegroundWindow.restype, k.GetModuleHandleW.restype, k.GetModuleHandleW.argtypes = w.HWND, w.HMODULE, [w.LPCWSTR]
        giu = lambda vk: bool(u.GetAsyncKeyState(vk) & 0x8000)  # noqa: E731

        def mouse(n, che, dati):
            if n >= 0 and che in (0x201, 0x204):
                m = ctypes.cast(dati, ctypes.POINTER(Mouse)).contents
                if not m.flags & 1:  # non quelli fatti da un programma
                    self.fila.put({"cosa": "clic", "x": m.pt.x, "y": m.pt.y, "destro": che == 0x204, "quando": time.time(), "hwnd": u.WindowFromPoint(m.pt)})
            return u.CallNextHookEx(None, n, che, dati)

        def tasto(n, che, dati):
            if n >= 0 and che in (0x100, 0x104):
                t = ctypes.cast(dati, ctypes.POINTER(Tasto)).contents
                if not t.flags & 0x10 and t.vk not in self.SEMPLICI:
                    evento = {"quando": time.time(), "hwnd": u.GetForegroundWindow()}
                    ctrl, alt, win = giu(0x11), giu(0x12), giu(0x5B) or giu(0x5C)
                    lettera = chr(t.vk).lower() if 0x30 <= t.vk <= 0x5A else ""
                    if win or (alt and not ctrl) and t.vk == 0x09:
                        pass  # cambia finestra: si vedrà dal prossimo passo
                    elif ctrl and not alt and (lettera or t.vk in self.SPECIALI) and lettera != "v":
                        self.fila.put({**evento, "cosa": "tasti", "tasti": "ctrl+" + ("shift+" if giu(0x10) else "") + (lettera or self.SPECIALI[t.vk])})
                    elif t.vk in self.SPECIALI and not (alt and not ctrl):
                        self.fila.put({**evento, "cosa": "tasti", "tasti": ("shift+" if giu(0x10) else "") + self.SPECIALI[t.vk]})
                    elif not (alt and not ctrl):
                        self.fila.put({**evento, "cosa": "scrive"})
            return u.CallNextHookEx(None, n, che, dati)

        tieni = (tipo(mouse), tipo(tasto))
        qui = k.GetModuleHandleW(None)
        ganci = [u.SetWindowsHookExW(14, tieni[0], qui, 0), u.SetWindowsHookExW(13, tieni[1], qui, 0)]
        self._id = k.GetCurrentThreadId()
        self._pronto.set()
        try:
            m = w.MSG()
            while u.GetMessageW(ctypes.byref(m), None, 0, 0) > 0:
                pass
        finally:
            for g in ganci:
                if g:
                    u.UnhookWindowsHookEx(ctypes.c_void_p(g))


# --- Cominciare e finire ----------------------------------------------------------------------------------------------------------------------------
async def comincia(nome: str = "") -> str:
    global ascolto
    from . import giochi_attivi

    no = disponibile()
    if no:
        raise Problema(no)
    if ascolto:
        raise Problema("sto già guardando: quando hai finito dimmi «ho finito»")
    if al_lavoro:
        raise Problema("sto usando il computer proprio adesso: aspetta che finisca")
    if giochi_attivi.in_pausa():
        raise Problema("stai giocando: guardo quando hai finito la partita")
    ascolto = Registratore(" ".join((nome or "").split())[:50])
    await asyncio.to_thread(ascolto.parti)
    _tieni(_veglia(ascolto))
    await avvisa_pagina()
    return ("Ti guardo. Fai pure, una volta sola e con calma; quando hai finito dimmi «ho finito». Le password non le leggo, e quello che vedo resta su questo computer.")


async def _veglia(r: "Registratore"):
    """Se si dimentica di dire «ho finito»."""
    from . import avvisi

    while ascolto is r:
        await asyncio.sleep(5)
        if ascolto is r and (time.time() - r.inizio > TEMPO_MASSIMO or time.time() - r.ultimo > SENZA_FARE):
            esito = await finito()
            await avvisi.notifica(f"🎬 Ho smesso di guardare. {esito}", "suggerimento", parla=False, ui=[{"tipo": "da_sola"}])


async def finito(nome: str = "") -> str:
    global ascolto
    if not ascolto:
        raise Problema("non stavo guardando")
    r, ascolto = ascolto, None
    passi = await asyncio.to_thread(r.ferma)
    if not [p for p in passi if p["tipo"] != "programma"]:
        await avvisa_pagina()
        soldi = " Le finestre di banche e password non le guardo mai." if "soldi" in r.avvisi else ""
        return "Non ho visto niente da imparare: alcuni programmi (i giochi, per esempio) non si lasciano leggere." + soldi
    s = await asyncio.to_thread(salva, nome or r.nome or _nome_dai(passi), passi)
    from . import crescita

    await asyncio.to_thread(crescita.segna, "nuova", s["nome"], f"L'ho imparata guardando te: {len(passi)} passi", s["icona"], s["id"])
    await avvisa_pagina()
    da_dire = f"Imparata: «{s['nome']}», {len(passi)} passi. "
    if any(p["tipo"] == "privato" for p in passi):
        da_dire += "Dove c'è una password mi fermo e la scrivi tu. "
    if any(p["tipo"] == "continua_tu" for p in passi):
        da_dire += "Prima di pagare mi fermo: quello lo fai tu. "
    if "soldi" in r.avvisi:
        da_dire += "Quello che hai fatto nel sito della banca non l'ho guardato. "
    return da_dire + f"Controlla i passi nella pagina, poi dimmi «rifai {s['nome']}»."


async def lascia_stare() -> str:
    global ascolto
    if not ascolto:
        raise Problema("non stavo guardando")
    r, ascolto = ascolto, None
    await asyncio.to_thread(r.ferma)
    await avvisa_pagina()
    return "Va bene, ho smesso di guardare e non ho tenuto niente."


def _nome_dai(passi: list[dict]) -> str:
    app = next((_app(p) for p in passi if p["tipo"] == "programma"), "")
    fatto = next(((p.get("dove") or {}).get("nome", "") for p in reversed(passi) if p["tipo"] == "clic" and (p.get("dove") or {}).get("nome")), "")
    return f"{fatto[:26]} in {app}" if fatto and app else app or "Quello che mi hai mostrato"


# --- Rifarla -----------------------------------------------------------------------------------------------------------------------------------------------
class Mani:
    """Fa i passi davvero. Preferisce premere i pulsanti dall'interno; il mouse e la tastiera solo quando non c'è altro modo."""

    def __init__(self):
        self.occhi = Occhi()

    def fermata(self) -> bool:
        return _fermati.is_set() or bool(ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000)

    def _finestre(self, programma: str, titolo: str = "") -> list:
        from . import finestre

        tra = [f for f in finestre.tutte() if f.exe == programma and not finestre._e_morgana(f)]
        return [f for f in tra if titolo.lower() in f.titolo.lower()] if titolo and programma == "applicationframehost.exe" else tra

    def apri(self, p: dict) -> int:
        """La finestra del programma: quella già aperta, o una nuova."""
        import webbrowser

        from . import computer

        if p.get("indirizzo"):  # un sito: sempre in una scheda sua
            prima = {f.hwnd: f.titolo for f in self._finestre(p["programma"])}
            webbrowser.open(p["indirizzo"])
            for _ in range(24):
                time.sleep(0.5)
                adesso = self._finestre(p["programma"])
                if adesso and (adesso[0].hwnd not in prima or prima[adesso[0].hwnd] != adesso[0].titolo):
                    time.sleep(1)
                    return adesso[0].hwnd
        aperte = self._finestre(p["programma"], _app(p))
        if not aperte:
            exe = Path(p.get("exe") or "")
            if exe.is_file() and exe.name.lower() not in ("applicationframehost.exe", "explorer.exe") and "windowsapps" not in str(exe).lower():
                os.startfile(str(exe))
            else:
                computer.apri_app(_app(p))
            for _ in range(40):
                time.sleep(0.5)
                aperte = self._finestre(p["programma"], _app(p))
                if aperte:
                    time.sleep(1)
                    break
        if not aperte:
            raise Problema(f"non riesco ad aprire {_app(p)}")
        uguale = next((f for f in aperte if f.titolo == p.get("titolo")), None)
        return (uguale or aperte[0]).hwnd

    def trova(self, hwnd: int, programma: str, dove: dict):
        """Aspetta che compaia. Un pulsante può stare in un'altra finestra dello stesso programma («Salva con nome»)."""
        fine = time.time() + ATTESA_ELEMENTO
        while time.time() < fine and not self.fermata():
            for h in dict.fromkeys([hwnd] + [f.hwnd for f in self._finestre(programma)]):
                try:
                    el = self.occhi.cerca(h, dove)
                except Exception:  # noqa: BLE001  (la finestra si è appena chiusa)
                    el = None
                if el is not None:
                    return el, h
            time.sleep(0.4)
        return None, hwnd

    def _quando_non_tocca(self):
        """Mouse e tastiera sono suoi: si usano solo se non li sta usando lui."""
        from . import telefono_push

        for _ in range(40):
            if telefono_push.secondi_senza_toccare() > 0.8 or self.fermata():
                return
            time.sleep(0.25)
        raise Problema("stavi usando il mouse o la tastiera, quindi mi sono fermata")

    def clicca(self, hwnd: int, el, p: dict):
        from . import finestre

        if not p.get("doppio") and not p.get("destro") and p["dove"]["tipo"] not in SI_SCRIVE:
            try:
                if self.occhi.premi(el):
                    return
            except Exception as e:  # noqa: BLE001
                if (getattr(e, "hresult", 0) or 0) & 0xFFFFFFFF == 0x80131505:  # premuto, ma ha aperto una finestra che aspetta: è andato
                    return
                log.info("Non si preme dall'interno: %s", type(e).__name__)
        self._quando_non_tocca()
        finestre.porta_davanti(hwnd)
        c = self.occhi.centro(el)
        if not c:
            raise Problema(f"{passo_a_parole(p)}: non si vede sullo schermo")
        if p.get("destro"):
            u = ctypes.windll.user32
            u.SetCursorPos(*c)
            u.mouse_event(8, 0, 0, 0, 0)
            u.mouse_event(16, 0, 0, 0, 0)
            return
        for _ in range(2 if p.get("doppio") else 1):
            finestre.clicca(*c)
            time.sleep(0.06)

    def scrivi(self, hwnd: int, el, testo: str, modo: str):
        from . import finestre

        if modo == "tutto" and el is not None:
            try:
                if self.occhi.scrivi(el, testo):
                    return
            except Exception as e:  # noqa: BLE001
                log.info("Non si scrive dall'interno: %s", type(e).__name__)
        self._quando_non_tocca()
        finestre.porta_davanti(hwnd)
        if el is not None:
            el.SetFocus()
            time.sleep(0.15)
            if modo == "tutto":
                finestre.premi("ctrl", "a")
        finestre.incolla(testo)

    def tasti(self, hwnd: int, tasti: str):
        from . import finestre

        self._quando_non_tocca()
        finestre.porta_davanti(hwnd)
        finestre.premi(*tasti.split("+"))


def _rifai(s: dict, testi: list[str], mani, avanza, da: int = 0) -> tuple[str, int]:
    """(com'è finita, quanti passi fatti). Si ferma al primo passo che non riesce: andare avanti alla cieca può fare danni."""
    hwnd = 0
    for n, p in enumerate(s["passi"]):
        if n < da:  # riprende dopo la password: serve solo sapere in che finestra si era
            if p["tipo"] == "programma" and not any(x["tipo"] == "programma" for x in s["passi"][n + 1:da]):
                hwnd = mani.apri({**p, "indirizzo": ""})
            continue
        avanza(n)
        if mani.fermata():
            return "Mi sono fermata, come volevi", n
        try:
            if p["tipo"] == "programma":
                hwnd = mani.apri(p)
            elif p["tipo"] in ("privato", "continua_tu"):
                resto = len(s["passi"]) - n - 1
                return (f"Da qui continui tu: {(p.get('dove') or {}).get('nome') or 'questo campo'} "
                        f"{'lo scrivi tu' if p['tipo'] == 'privato' else 'lo premi tu'}" + (". Quando hai fatto dimmi «continua»" if resto else "")), n + 1
            elif p["tipo"] == "tasti":
                mani.tasti(hwnd, p["tasti"])
            else:
                el, dove = mani.trova(hwnd, p["programma"], p["dove"])
                if el is None:
                    if mani.fermata():
                        return "Mi sono fermata, come volevi", n
                    if p["tipo"] == "clic" or p.get("modo") == "tutto":
                        return f"Mi sono fermata al passo {n + 1}: non trovo più {passo_a_parole(p).split(' ', 1)[-1]}. Se il programma è cambiato, mostramelo di nuovo", n
                hwnd = dove
                if p["tipo"] == "clic":
                    mani.clicca(hwnd, el, p)
                else:
                    mani.scrivi(hwnd, el, testi.pop(0) if p.get("chiedi") and testi else p["testo"], p.get("modo", "tutto"))
        except Problema as e:
            return f"Mi sono fermata al passo {n + 1}: {e}", n
        except Exception as e:  # noqa: BLE001
            log.warning("«%s», passo %d: %s", s["nome"], n + 1, e)
            return f"Mi sono fermata al passo {n + 1}: {passo_a_parole(p)} non è riuscito", n
        time.sleep(0.35)
    return "", len(s["passi"])


async def rifai(uno: str, testi: list[str] | None = None, mani=None, da: int = 0) -> str:
    from . import giochi_attivi

    s = scheda(uno)
    if not s:
        raise Problema("quella non la trovo più")
    if mani is None and disponibile():
        raise Problema(disponibile())
    if al_lavoro or ascolto:
        raise Problema("sto già facendo un'altra cosa sul computer")
    if giochi_attivi.in_pausa():
        raise Problema("stai giocando: la rifaccio quando hai finito")
    testi = list(testi or [])
    mancano = sum(1 for p in s["passi"][da:] if p["tipo"] == "scrivi" and p.get("chiedi")) - len(testi)
    if mancano > 0:
        raise Problema("mi serve cosa scrivere" + (f": dimmi «rifai {s['nome']} con …»" if mancano == 1 else f" in {mancano} campi: mettilo nella pagina e premi Rifai"))
    _fermati.clear()
    sospesa.clear()
    al_lavoro.update(id=uno, nome=s["nome"], passo=0, passi=len(s["passi"]))
    await avvisa_pagina()

    def lavora():
        try:
            return _rifai(s, testi, mani or Mani(), lambda n: al_lavoro.update(passo=n + 1), da)
        finally:
            al_lavoro.clear()
    try:
        esito, fatti = await asyncio.to_thread(lavora)
    finally:
        al_lavoro.clear()
    if fatti < len(s["passi"]) and esito.startswith("Da qui"):
        sospesa.update(id=uno, nome=s["nome"], da=fatti, testi=testi, quando=time.time())
    s = scheda(uno) or s
    s.update(usi=s.get("usi", 0) + (not da), ultimo=time.time(), esito=esito)
    _scrivi(s)
    await avvisa_pagina()
    log.info("Rifatta «%s»: %d passi su %d. %s", s["nome"], fatti, len(s["passi"]), esito)
    return f"{esito}." if esito else f"Fatto: «{s['nome']}», {fatti} passi."


def domanda(s: dict) -> str:
    d = delicati(s)
    fermate = [passo_a_parole(p) for p in s["passi"] if p["tipo"] in ("privato", "continua_tu")]
    return (f"Rifaccio «{s['nome']}» sul computer: {len(s['passi'])} passi." + (f" Attenzione, tra questi c'è: {'; '.join(d[:3])}." if d else "")
            + (f" {fermate[0]}." if fermate else "") + " Se vuoi fermarmi premi Esc.")


async def proponi(uno: str, perche: str = "") -> str:
    """Da un automatismo: prima chiede, anche sul telefono."""
    from . import approvazioni, avvisi

    s = scheda(uno)
    if not s:
        raise Problema("quella che mi avevi mostrato non c'è più")

    async def fai():
        return await _senza_problemi(rifai(uno))
    if s.get("sempre") and not delicati(s):
        _tieni(_e_dillo(fai(), avvisi))
        return f"rifaccio «{s['nome']}»"
    await approvazioni.chiedi("subito", f"🎬 {perche + ': ' if perche else ''}{domanda(s)} Vado?", f"rifare «{s['nome']}»", esegui=fai)
    return f"aspetto il tuo sì per rifare «{s['nome']}»"


async def _e_dillo(lavoro, avvisi):
    await avvisi.notifica(f"🎬 {await lavoro}", "suggerimento", parla=False)


async def _senza_problemi(lavoro) -> str:
    try:
        return await lavoro
    except Problema as e:
        return f"Non l'ho fatta: {e}."


_compiti: set = set()


def _tieni(coro):
    c = asyncio.get_running_loop().create_task(coro)
    _compiti.add(c)
    c.add_done_callback(_compiti.discard)


def ferma():
    _fermati.set()


def in_attesa() -> dict | None:
    """Quella ferma a una password: dopo un quarto d'ora non vale più."""
    if sospesa and time.time() - sospesa["quando"] > 900:
        sospesa.clear()
    return dict(sospesa) or None


async def continua() -> str:
    s = in_attesa()
    if not s:
        raise Problema("non c'è niente da continuare")
    return await rifai(s["id"], s["testi"], da=s["da"])


# --- Pagina, voce, cervello --------------------------------------------------------------------------------------------------------------------------------------
def stato() -> dict:
    return {"guardo": {"nome": ascolto.nome, "da": ascolto.inizio, "passi": len([p for p in ascolto.passi if p["tipo"] != "programma"])} if ascolto else None,
            "lavoro": dict(al_lavoro) or None, "sospesa": {k: s[k] for k in ("id", "nome")} if (s := in_attesa()) else None, "perche_no": disponibile(),
            "tolte": [{"id": s["id"], "nome": s["nome"]} for s in tolte()],
            "elenco": [{"id": s["id"], "nome": s["nome"], "icona": s["icona"], "usi": s["usi"], "ultimo": s["ultimo"], "esito": s.get("esito", ""), "sempre": s["sempre"],
                        "delicati": len(delicati(s)), "passi": [{"testo": passo_a_parole(p), "scrivi": p["tipo"] == "scrivi" and p.get("testo") != "", "chiedi": bool(p.get("chiedi")),
                                                                 "privato": p["tipo"] in ("privato", "continua_tu")} for p in s["passi"]]} for s in tutte()]}


async def avvisa_pagina():
    from . import automatismi

    await automatismi.avvisa_pagina()


GUARDA = re.compile(r"(?:adesso |ora )?(?:guarda|guardami|osserva|osservami|ti (?:mostro|faccio vedere|insegno)|impara guardando(?:mi)?)(?: (?:come (?:si fa|faccio|fare)|mentre (?:lo )?faccio|bene|cosa faccio))?(?: (?:a |ad |per )?(?P<x>.{3,50}))?")
FINITO = re.compile(r"(?:ok |ecco |bene )?(?:ho finito|finito|fatto|basta cosi|ho fatto|tutto qui|smetti di guardare)(?: (?:chiamal[ao]|si chiama|salval[ao] come) (?P<x>.{3,50}))?")
LASCIA = re.compile(r"(?:lascia (?:stare|perdere)|annulla|non (?:guardare|importa)|butta(?:lo|la)?|ricomincio)")
RIFAI = re.compile(r"(?:puoi )?(?:rifai|ripeti|rifammi|esegui|fai) (?:(?:quello|quella) (?:che ti ho (?:mostrato|insegnato|fatto vedere) (?:per |di |a )?)?)?(?P<x>.{3,50}?)(?: con (?P<t>.{1,300}))?")


def _pulita(testo: str) -> str:
    return ricordi.semplice(re.sub(r"['’]", " ", testo or "")).removeprefix("morgana ").removesuffix(" morgana").removesuffix(" per favore").strip()


def capisci(testo: str) -> str:
    q = _pulita(testo)
    if not q or len(q.split()) > 40:
        return ""
    if ascolto:
        return "finito" if FINITO.fullmatch(q) else "lascia" if LASCIA.fullmatch(q) else ""
    if al_lavoro and re.fullmatch(r"ferma(?:ti)?|basta|stop|smetti", q):
        return "ferma"
    if in_attesa() and re.fullmatch(r"(?:ok |fatto |ecco )?(?:continua|vai avanti|prosegui|ho fatto|fatto)(?: (?:pure|tu))?", q):
        return "continua"
    m = GUARDA.fullmatch(q)
    if m and (re.search(r"come (?:si fa|faccio|fare)|mentre|cosa faccio|guardando|insegno", q)):
        return "guarda"
    m = RIFAI.fullmatch(q)
    return "rifai" if m and trova(m["x"]) else ""


async def a_voce(cosa: str, testo: str, ctx=None) -> str | dict | None:
    q, pagina = _pulita(testo), [{"tipo": "da_sola"}]
    try:
        if cosa == "guarda":
            return {"testo": await comincia(GUARDA.fullmatch(q)["x"] or ""), "ui": pagina}
        if cosa == "finito":
            return {"testo": await finito(FINITO.fullmatch(q)["x"] or ""), "ui": pagina}
        if cosa == "lascia":
            return await lascia_stare()
        if cosa == "ferma":
            ferma()
            return "Mi fermo."
        if cosa == "continua":
            from . import avvisi

            _tieni(_e_dillo(_senza_problemi(continua()), avvisi))
            return "Continuo."
        m = RIFAI.fullmatch(q)
        # il testo da scrivere con le sue maiuscole e i suoi accenti, non quello semplificato
        detto = re.search(r"\bcon (.{1,300})$", (testo or "").strip().rstrip("."), re.I) if m["t"] else None
        return await _con_il_si(trova(m["x"]), [detto[1]] if detto else [], ctx)
    except Problema as e:
        return f"{str(e)[:1].upper()}{str(e)[1:]}."


async def _con_il_si(s: dict, testi: list[str], ctx) -> str:
    from . import avvisi, strumenti

    servono = sum(1 for p in s["passi"] if p["tipo"] == "scrivi" and p.get("chiedi"))
    if servono > len(testi):
        raise Problema(f"cosa devo scrivere? Dimmi «rifai {s['nome']} con …»" if servono == 1 else "qui ci sono più cose da scrivere: mettile nella pagina e premi Rifai")

    async def fai():  # in sottofondo: intanto si può dire «fermati»
        _tieni(_e_dillo(_senza_problemi(rifai(s["id"], testi)), avvisi))
        return f"Comincio: «{s['nome']}». Per fermarmi premi Esc."
    if s.get("sempre") and not delicati(s):
        return await fai()
    canale = getattr(ctx, "canale", "pc")
    strumenti.richiedi_conferma(canale, f"rifare «{s['nome']}»", fai)
    strumenti.in_attesa[canale]["solo_lui"] = True
    if ctx is not None:
        ctx.conferma = f"rifare «{s['nome']}»"
    return f"{domanda(s)} Vado?"


async def esegui(a: dict, ctx) -> str:
    """Lo strumento «mostrami»."""
    azione, nome = a.get("azione") or "elenca", str(a.get("nome") or "")
    ctx.ui.append({"tipo": "da_sola"})
    try:
        if azione == "guarda":
            return await comincia(nome)
        if azione == "finito":
            return await finito(nome)
        if azione == "elenca":
            tra = tutte()
            return ("Imparate guardando: " + "; ".join(f"{s['nome']} ({len(s['passi'])} passi)" for s in tra[:10]) + "." if tra else
                    "Ancora niente. L'utente può dire «guarda come faccio», fare la cosa una volta sul computer, e poi «ho finito».")
        s = trova(nome)
        if not s:
            return f"NON FATTO: non mi ha mostrato una cosa con quel nome. Ci sono: {', '.join(x['nome'] for x in tutte()) or 'nessuna'}."
        if azione == "togli":
            togli(s["id"])
            await avvisa_pagina()
            return f"«{s['nome']}» messa da parte. Non è cancellata: dalla pagina si riprende."
        return await _con_il_si(s, [str(a["testo"])] if a.get("testo") else [], ctx)
    except Problema as e:
        return f"NON FATTO: {e}."
