"""Il codice del PC: quando Morgana non riconosce bene la voce dell'utente e la richiesta è una di quelle che può fare solo
lui (posta, messaggi, chiudere programmi...), invece di rifiutare chiede il codice. Detto a voce o scritto nella chat,
se è giusto la richiesta si rifà come proprietario.

Il codice lo sceglie l'utente nella schermata «🔒 Codice del PC» (da 4 a 8 cifre). Non viene mai salvato in chiaro: nel
file c'è solo la sua "impronta" (PBKDF2), e non finisce nella cronologia, nel registro né al cervello online.
Dopo 3 tentativi sbagliati si blocca per 5 minuti.
"""
import hashlib
import hmac
import json
import logging
import os
import re
import time

from . import config

log = logging.getLogger("morgana.codice")
FILE = config.DATI / "codice_pc.json"
GIRI = 200_000
TENTATIVI, BLOCCO_SECONDI, ATTESA_SECONDI = 3, 300, 180
DOMANDA = "Non ho riconosciuto bene la tua voce: per sicurezza dimmi il codice del PC, oppure scrivilo."
CIFRE = {"zero": "0", "uno": "1", "un": "1", "una": "1", "due": "2", "tre": "3", "quattro": "4", "cinque": "5",
         "sei": "6", "sette": "7", "otto": "8", "nove": "9"}
# parole che si dicono insieme al codice («il codice è 1 2 3 4», «allora, eccolo: 1234»)
RIEMPITIVI = {"il", "codice", "del", "pc", "è", "e", "ok", "okay", "allora", "eccolo", "ecco", "morgana", "si", "sì",
              "sarebbe", "dunque", "va", "bene", "mio", "computer"}

_attese: dict[str, dict] = {}   # canale -> {"richiesta", "scadenza"}
_sbagliati, _bloccato_fino = 0, 0.0


def impostato() -> bool:
    return FILE.exists()


def _impronta(codice: str, sale: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", codice.encode(), sale, GIRI)


def _giusto(codice: str) -> bool:
    try:
        dati = json.loads(FILE.read_text(encoding="utf-8"))
        return hmac.compare_digest(_impronta(codice, bytes.fromhex(dati["sale"])), bytes.fromhex(dati["impronta"]))
    except (OSError, ValueError, KeyError):
        return False


def bloccato() -> int:
    """Secondi di blocco rimasti dopo troppi tentativi sbagliati (0 = si può provare)."""
    return max(0, int(_bloccato_fino - time.time()))


def _conta_sbagliato():
    global _sbagliati, _bloccato_fino
    _sbagliati += 1
    if _sbagliati >= TENTATIVI:
        _sbagliati, _bloccato_fino = 0, time.time() + BLOCCO_SECONDI
        log.warning("Codice del PC sbagliato %d volte: bloccato per %d minuti", TENTATIVI, BLOCCO_SECONDI // 60)


def imposta(nuovo: str, vecchio: str = "") -> str | None:
    """Sceglie o cambia il codice. Restituisce un errore da mostrare, o None se è andato bene."""
    global _sbagliati
    nuovo = (nuovo or "").strip()
    if not re.fullmatch(r"\d{4,8}", nuovo):
        return "Il codice deve avere da 4 a 8 cifre (solo numeri)."
    if impostato():
        if bloccato():
            return f"Troppi tentativi sbagliati: riprova tra {bloccato() // 60 + 1} minuti."
        if not _giusto((vecchio or "").strip()):
            _conta_sbagliato()
            return "Il codice attuale non è giusto."
    sale = os.urandom(16)
    FILE.parent.mkdir(parents=True, exist_ok=True)
    temporaneo = FILE.with_suffix(".tmp")
    temporaneo.write_text(json.dumps({"sale": sale.hex(), "impronta": _impronta(nuovo, sale).hex(), "giri": GIRI}),
                          encoding="utf-8")
    os.replace(temporaneo, FILE)
    _sbagliati = 0
    log.info("Codice del PC %s", "cambiato" if vecchio else "scelto")
    return None


# --- Chiedere il codice ------------------------------------------------------------------
def chiedi(canale: str, richiesta: str):
    """La richiesta (da proprietario) aspetta il codice: la prossima frase con le cifre la sblocca."""
    _attese[canale] = {"richiesta": richiesta, "scadenza": time.time() + ATTESA_SECONDI}


def attende(canale: str) -> bool:
    attesa = _attese.get(canale)
    if attesa and attesa["scadenza"] < time.time():
        _attese.pop(canale, None)
        return False
    return bool(attesa)


def cifre_dette(testo: str) -> str | None:
    """Le cifre se la frase è (solo) un codice: «1234», «1, 2, 3, 4», «uno due tre quattro», «il codice è 12 34».
    None se dice anche altro (allora non è un codice ma una frase nuova)."""
    parole = re.findall(r"[a-zàèéìòù]+|\d+", (testo or "").lower())
    cifre = ""
    for p in parole:
        if p.isdigit():
            cifre += p
        elif p in CIFRE:
            cifre += CIFRE[p]
        elif p not in RIEMPITIVI:
            return None
    return cifre if 4 <= len(cifre) <= 8 else None


def maschera(testo: str, canale: str = "pc") -> str:
    """Per il registro e la chat: se la frase è il codice atteso, al suo posto si scrive «[codice del PC]»."""
    return "[codice del PC]" if attende(canale) and cifre_dette(testo) else testo


def prova(canale: str, testo: str) -> tuple[str, str]:
    """La frase che arriva mentre si aspetta il codice. Restituisce (esito, testo):
    ("giusto", richiesta da rifare), ("sbagliato"|"bloccato", messaggio), ("altro", "") se non è un codice."""
    global _sbagliati
    cifre = cifre_dette(testo)
    if cifre is None:
        _attese.pop(canale, None)  # ha cambiato discorso: la richiesta di prima resta non fatta
        return "altro", ""
    if bloccato():
        _attese.pop(canale, None)
        return "bloccato", f"Troppi tentativi sbagliati: per sicurezza riprova tra {bloccato() // 60 + 1} minuti."
    if _giusto(cifre):
        _sbagliati = 0
        log.info("Codice del PC giusto: rifaccio la richiesta come proprietario")
        try:  # la voce «quasi sicura» di prima era sua: la ricorda e la impara (la prossima volta niente codice)
            from . import voce

            voce.conferma_ultima_voce()
        except Exception as e:  # noqa: BLE001
            log.warning("Voce non confermata: %s", e)
        return "giusto", _attese.pop(canale)["richiesta"]
    _conta_sbagliato()
    if bloccato():
        _attese.pop(canale, None)
        return "bloccato", "Codice sbagliato per tre volte: per sicurezza niente codice per 5 minuti."
    log.info("Codice del PC sbagliato")
    return "sbagliato", "Codice sbagliato. Riprova: dimmelo o scrivilo nella chat."
