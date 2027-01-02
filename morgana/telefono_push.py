"""Morgana ti chiama: avvisi e «chiamate» sul telefono, attraverso l'app di Morgana (non più ntfy, che all'utente non
funzionava).

Come i Jarvis dei video («Jarvis mi chiama»): promemoria, sorveglianze che scattano e lavori pronti arrivano
sull'app del telefono; quelli urgenti come una chiamata (schermata «Morgana · chiamata in arrivo», suoneria e
vibrazione; rispondi e ti parla, con i sottotitoli).
- App aperta, anche in sottofondo: arriva subito dal collegamento diretto (websocket).
- App chiusa: notifica Web Push, che il telefono permette solo con l'indirizzo HTTPS di Tailscale.
Quando: le chiamate sempre; gli altri avvisi importanti solo se l'utente non è al computer (niente tastiera e mouse da
10 minuti, o nessuna finestra di Morgana aperta sul PC). Sul telefono vanno solo frasi brevi, mai chiavi o codici.
"""
import asyncio
import ctypes
import logging
import re
import secrets
import sys
import time

from . import telefono_app

log = logging.getLogger("morgana.telefono_push")
ASSENTE_DOPO = 600  # secondi senza toccare tastiera e mouse: l'utente non è al PC
_NON_DA_MANDARE = re.compile(r"(gsk_|AIza|sk-|hf_)[\w-]{10,}|\b\d{6,}\b")  # chiavi o codici: mai fuori dal PC
chiamate: dict[str, dict] = {}  # id -> {"testo", "quando", "risposta"}: l'app le chiede quando si risponde
_ultima = ""  # l'id dell'ultima chiamata partita (per sapere poi se l'utente ha risposto)


IN_CHIAMATA_PER = 90  # secondi: senza più frasi dal telefono, la chiamata si considera finita
_in_chiamata_fino = 0.0


def risposto(ident: str) -> bool:
    """L'utente ha risposto a questa chiamata (l'app ha chiesto cosa dice Morgana)?"""
    return bool(chiamate.get(ident, {}).get("risposta"))


def segna_risposta(ident: str):
    if ident in chiamate:
        chiamate[ident]["risposta"] = True
        tieni_viva(ident)


def tieni_viva(ident: str) -> bool:
    """Una frase detta dentro la chiamata: la chiamata è in corso. False se quella chiamata non esiste."""
    global _in_chiamata_fino
    if ident not in chiamate:
        return False
    _in_chiamata_fino = time.time() + IN_CHIAMATA_PER
    return True


def chiudi_chiamata(ident: str):
    global _in_chiamata_fino
    if ident in chiamate:
        _in_chiamata_fino = 0.0


def in_chiamata() -> bool:
    """L'utente è in chiamata con Morgana sull'app del telefono (il microfono del PC non deve rispondere)."""
    return time.time() < _in_chiamata_fino


def attivo() -> bool:
    """C'è almeno un telefono collegato con il codice del PC."""
    return bool(telefono_app.dispositivi())


def secondi_senza_toccare() -> float:
    """Da quanto nessuno usa tastiera o mouse (Windows)."""
    if sys.platform != "win32":
        return 0.0

    class Ultimo(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

    ultimo = Ultimo(ctypes.sizeof(Ultimo), 0)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(ultimo)):
        return 0.0
    return max(0.0, (ctypes.windll.kernel32.GetTickCount() - ultimo.dwTime) / 1000)


def lontano_dal_pc() -> bool:
    from . import avvisi

    return not (avvisi.clienti - avvisi.telefoni) or secondi_senza_toccare() > ASSENTE_DOPO


def _pulito(testo: str) -> str:
    return _NON_DA_MANDARE.sub("•••", re.sub(r"\s+", " ", testo or "")).strip()[:400]


async def invia(testo: str, urgenza: str = "importante", titolo: str = "Morgana", forza: bool = False,
                immagine: str | None = None, azioni: list[dict] | None = None, indirizzo: str | None = None) -> bool:
    """L'avviso sul telefono. «chiamata» fa squillare l'app. `forza`: anche se l'utente è al PC. `immagine`: l'indirizzo
    di una foto (es. lo schermo del PC): toccando la notifica l'app la mostra. `indirizzo`: la pagina di Morgana che si
    apre toccando la notifica (es. quella che presta la fotocamera al PC). False se nessun telefono l'ha ricevuto."""
    from . import avvisi

    global _ultima
    if not attivo() or not testo:
        return False
    if not forza and urgenza != "chiamata" and not lontano_dal_pc():
        return False  # è davanti al PC: lo sente già a voce, il telefono non deve suonare per niente
    testo = _pulito(testo)
    if urgenza == "chiamata":
        ident = secrets.token_hex(4)
        adesso = time.time()
        for k in [k for k, c in chiamate.items() if adesso - c["quando"] > 1800]:
            chiamate.pop(k, None)
        chiamate[ident] = {"testo": testo, "quando": adesso, "risposta": False}
        _ultima = ident
        pacchetto = {"tipo": "chiamata", "id": ident, "testo": testo, "titolo": titolo,
                     "url": f"/telefono?chiamata={ident}"}
    else:
        # la notifica ad app chiusa (e, più sotto, nella chat del telefono se è aperta)
        from urllib.parse import quote

        if not (indirizzo and re.fullmatch(r"/(static/[\w\-]+\.html|telefono)(\?[\w=&%\-]*)?", indirizzo)):
            indirizzo = f"/telefono?immagine={quote(immagine)}" if immagine and immagine.startswith("/media/") else "/telefono"
        pacchetto = {"tipo": "avviso", "testo": ("📸 " if immagine else "") + testo, "titolo": titolo, "url": indirizzo,
                     # i pulsanti della notifica nell'app Android («💡 Spegni tutto»): al tocco la richiesta va a Morgana
                     "azioni": [{"etichetta": str(a.get("etichetta"))[:30], "comando": str(a.get("comando"))[:200]}
                                for a in (azioni or [])[:2] if a.get("etichetta") and a.get("comando")]}
    aperti = 0
    if urgenza == "chiamata":
        for ws in list(avvisi.telefoni):
            try:
                await ws.send_json(pacchetto)
                aperti += 1
            except Exception:  # noqa: BLE001
                avvisi.telefoni.discard(ws)
    else:
        from . import cellulare

        aperti += await cellulare.avvisa(pacchetto)  # l'app Android: una notifica vera, anche ad app chiusa
        # e nella chat del telefono, se è aperta (la chat del telefono non riceve più gli avvisi del PC: solo questi)
        nella_chat = {"tipo": "notifica", "testo": pacchetto["testo"], "parla": False, "azioni": pacchetto["azioni"],
                      "ui": [{"tipo": "immagine", "url": immagine}] if immagine and immagine.startswith("/media/") else []}
        for ws in list(avvisi.telefoni - set(cellulare.collegati)):
            try:
                await ws.send_json(nella_chat)
                aperti += 1
            except Exception:  # noqa: BLE001
                avvisi.telefoni.discard(ws)
    chiusi = await asyncio.to_thread(telefono_app.manda_push, pacchetto)
    if chiusi and urgenza != "chiamata":
        from . import cellulare

        cellulare.riserva_arrivata(pacchetto)
    log.info("Avviso al telefono (%s): %d app aperte, %d notifiche: %s", urgenza, aperti, chiusi, testo[:80])
    return bool(aperti or chiusi or (urgenza != "chiamata" and avvisi.telefoni))


async def chiama(testo: str, ricorda: str | None = None) -> str:
    """«Morgana, chiamami»: l'app del telefono squilla (non è una telefonata vera: quelle costano). Restituisce l'id
    della chiamata se è arrivata a un telefono ("" se no), per sapere poi se l'utente ha risposto.
    `ricorda`: cosa resta nella conversazione al posto di `testo`, se dentro ci sono parole scritte da altri."""
    if not await invia(testo, "chiamata", forza=True):
        return ""
    if ricorda is not None:
        chiamate[_ultima]["ricorda"] = ricorda
    return _ultima
