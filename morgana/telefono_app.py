"""L'app di Morgana sul telefono: si collega una volta con un codice che compare sul PC, poi resta collegata.

La chat dal telefono passa dall'app di Morgana stessa: basta scrivere una volta il codice che compare sul computer.

1. Sul telefono si apre l'indirizzo di Morgana (Wi-Fi di casa, o Tailscale per fuori casa): la pagina chiede il codice.
2. Sul PC (pulsante «📲 Telefono») c'è un codice di 6 cifre, valido 10 minuti: collega tutti i dispositivi che lo
   scrivono in quel tempo (fino a 5). Dopo 5 codici sbagliati non vale più (niente tentativi a raffica): un codice
   esiste solo mentre il PC lo mostra. Il link per installare è https://<pc>.ts.net/installa (pubblico con Funnel).
3. Codice giusto: il telefono riceve un «gettone» segreto e da lì entra sempre senza codice. Sul PC se ne conserva
   solo l'impronta (sha256), non il gettone. Aggiunta alla schermata Home, la pagina è l'app di Morgana.

Chiamate («Jarvis mi chiama»): con l'app aperta (anche in sottofondo) squilla subito; ad app chiusa arriva una notifica
di chiamata con Web Push, che i telefoni però permettono solo con l'indirizzo HTTPS (Tailscale, un clic una volta).
"""
import base64
import hashlib
import json
import logging
import secrets
import time

from . import memoria

log = logging.getLogger("morgana.telefono_app")
VALIDITA = 600        # secondi di validità del codice
TENTATIVI = 5          # codici sbagliati prima che il codice non valga più
DISPOSITIVI_PER_CODICE = 5  # «con un codice collega tutti i dispositivi»: finché vale, fino a 5 (telefono, tablet…)
INATTIVO = 90 * 86400  # un telefono non usato da 90 giorni si scollega da solo (perso, venduto, dimenticato)
_codice = {"valore": "", "scade": 0.0, "errori": 0, "usi": 0}


# --- Il codice del PC ----------------------------------------------------------------------------------------------
def codice(nuovo: bool = False) -> dict:
    """Il codice da mostrare sul PC (se non c'è o è scaduto se ne crea uno). {"codice", "scade_tra"}"""
    if nuovo or not _codice["valore"] or time.time() > _codice["scade"]:
        _codice.update(valore=f"{secrets.randbelow(1_000_000):06d}", scade=time.time() + VALIDITA, errori=0, usi=0)
    return {"codice": _codice["valore"], "scade_tra": max(0, round(_codice["scade"] - time.time()))}


def _impronta(gettone: str) -> str:
    return hashlib.sha256(gettone.encode()).hexdigest()


def abbina(codice_scritto: str, nome: str = "") -> str | None:
    """Il dispositivo scrive il codice: se è giusto restituisce il suo gettone. Lo stesso codice collega più
    dispositivi finché vale (10 minuti, al massimo DISPOSITIVI_PER_CODICE)."""
    scritto = "".join(c for c in str(codice_scritto or "") if c.isdigit())
    if not _codice["valore"] or time.time() > _codice["scade"]:
        return None
    if not secrets.compare_digest(scritto, _codice["valore"]):
        _codice["errori"] += 1
        if _codice["errori"] >= TENTATIVI:
            _codice.update(valore="", scade=0.0)  # troppi tentativi: serve un codice nuovo dal PC
            log.warning("Telefono: %d codici sbagliati, il codice non vale più", TENTATIVI)
        return None
    _codice["usi"] += 1
    if _codice["usi"] >= DISPOSITIVI_PER_CODICE:
        _codice.update(valore="", scade=0.0)  # abbastanza dispositivi: per altri serve un codice nuovo
    gettone = secrets.token_urlsafe(32)
    lista = dispositivi()
    lista.append({"id": secrets.token_hex(3), "nome": (nome or "Telefono").strip()[:40], "impronta": _impronta(gettone),
                  "creato": time.time(), "ultimo": time.time(), "push": None})
    _salva(lista)
    log.info("Telefono collegato: %s", lista[-1]["nome"])
    return gettone


# --- I telefoni collegati ------------------------------------------------------------------------------------------
def dispositivi() -> list[dict]:
    try:
        return json.loads(memoria.leggi("telefoni_app") or "[]")
    except ValueError:
        return []


def _salva(lista: list[dict]):
    memoria.imposta("telefoni_app", json.dumps(lista, ensure_ascii=False))


def dispositivo(gettone: str | None) -> dict | None:
    """Il telefono di questo gettone, se è collegato."""
    if not gettone:
        return None
    impronta = _impronta(gettone)
    lista = dispositivi()
    for d in lista:
        # il gettone del telefono, o quello del collegamento senza Tailscale (vedi ponte.py)
        if secrets.compare_digest(d["impronta"], impronta) or \
                secrets.compare_digest((d.get("ponte") or {}).get("impronta", "-"), impronta):
            visto = d.get("ultimo") or d.get("creato")  # senza date (formato vecchio): non scade
            if visto and time.time() - float(visto) > INATTIVO:
                # Un telefono perso o venduto restava collegato per sempre. Dopo 90 giorni senza usarlo si
                # scollega da solo (basta ricollegarlo con il codice del PC)
                scollega(d["id"])
                log.warning("Telefono «%s» scollegato: non lo usavi da più di %d giorni", d["nome"], INATTIVO // 86400)
                return None
            if time.time() - d.get("ultimo", 0) > 3600:  # «visto l'ultima volta»: una volta l'ora basta
                d["ultimo"] = time.time()
                _salva(lista)
            return d
    return None


def abilita_ponte(id_dispositivo: str) -> dict | None:
    """Le chiavi del collegamento senza Tailscale per questo telefono (vedi ponte.py): una chiave segreta, i due canali
    ntfy dai nomi impossibili da indovinare e un gettone suo. Ogni volta che si chiede si rifanno (le vecchie non valgono
    più). Sul PC del gettone resta solo l'impronta."""
    lista = dispositivi()
    for d in lista:
        if d["id"] == id_dispositivo:
            gettone = secrets.token_urlsafe(32)
            d["ponte"] = {"chiave": base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode(),
                          "pc": "mrg" + secrets.token_hex(16), "tel": "mrg" + secrets.token_hex(16),
                          "impronta": _impronta(gettone), "creato": time.time()}
            _salva(lista)
            log.info("Telefono «%s»: collegamento senza Tailscale pronto", d["nome"])
            return {**{k: d["ponte"][k] for k in ("chiave", "pc", "tel")}, "gettone": gettone, "nome": d["nome"]}
    return None


def con_ponte() -> list[dict]:
    """I telefoni che hanno il collegamento senza Tailscale."""
    return [d for d in dispositivi() if (d.get("ponte") or {}).get("chiave")]


def scollega(id_dispositivo: str) -> bool:
    lista = dispositivi()
    rimasti = [d for d in lista if d["id"] != id_dispositivo]
    _salva(rimasti)
    return len(rimasti) < len(lista)


def pubblici() -> list[dict]:
    """Per il pannello del PC: senza impronte né sottoscrizioni."""
    return [{"id": d["id"], "nome": d["nome"], "creato": d["creato"], "ultimo": d.get("ultimo", 0),
             "notifiche": bool(d.get("push"))} for d in dispositivi()]


# --- Notifiche ad app chiusa (Web Push) ----------------------------------------------------------------------------
def _vapid():
    """Le chiavi per firmare le notifiche: create una volta sul PC (la privata resta nella memoria di Morgana)."""
    from py_vapid import Vapid

    pem = memoria.leggi("telefono_vapid")
    if not pem:
        v = Vapid()
        v.generate_keys()
        pem = v.private_pem().decode()
        memoria.imposta("telefono_vapid", pem)
    return Vapid.from_pem(pem.encode())


def chiave_pubblica() -> str:
    """Quella che il telefono usa per iscriversi alle notifiche (base64url, punto non compresso)."""
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    grezza = _vapid().public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(grezza).rstrip(b"=").decode()


def registra_push(gettone: str, sottoscrizione: dict) -> bool:
    impronta = _impronta(gettone)
    lista = dispositivi()
    for d in lista:
        if d["impronta"] == impronta:
            d["push"] = {"endpoint": sottoscrizione.get("endpoint"), "keys": sottoscrizione.get("keys") or {}}
            _salva(lista)
            return bool(d["push"]["endpoint"])
    return False


def manda_push(dati: dict) -> int:
    """Manda la notifica a tutti i telefoni iscritti (in un filo a parte: è lenta). Restituisce quanti l'hanno avuta.
    Quelli che non esistono più (app disinstallata, permesso tolto) si dimenticano."""
    from pywebpush import WebPushException, webpush

    lista, arrivate, cambiata = dispositivi(), 0, False
    vapid = None
    for d in lista:
        if not d.get("push"):
            continue
        vapid = vapid or _vapid()
        try:
            webpush(d["push"], json.dumps(dati, ensure_ascii=False), vapid_private_key=vapid,
                    vapid_claims={"sub": "mailto:morgana@morgana.invalid"}, timeout=10,
                    # «high» sveglia il telefono che dorme; una chiamata vale due minuti, un avviso anche più tardi
                    headers={"Urgency": "high"}, ttl=120 if dati.get("tipo") == "chiamata" else 2400)
            arrivate += 1
        except WebPushException as e:
            stato = getattr(e.response, "status_code", 0)
            log.info("Notifica al telefono %s non arrivata (%s)", d["nome"], stato or e)
            if stato in (404, 410):
                d["push"], cambiata = None, True
        except Exception as e:  # noqa: BLE001
            log.info("Notifica al telefono %s non arrivata: %s", d["nome"], e)
    if cambiata:
        _salva(lista)
    return arrivate
