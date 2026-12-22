"""Il telefono anche fuori casa, senza Tailscale: un collegamento diretto e cifrato tra l'app e il PC.

- Con l'app aperta il telefono e il PC si collegano direttamente, come in una videochiamata (WebRTC): niente account,
  niente programmi da installare, e quello che vi dite non passa da nessun altro. Per «presentarsi» (scambiarsi gli
  indirizzi di rete) usano ntfy.sh, un servizio gratuito senza account, con messaggi cifrati: chi lo gestisce vede solo
  lettere a caso.
- Se il collegamento diretto non passa (alcune reti mobili lo bloccano) le richieste viaggiano cifrate su ntfy stesso:
  più lento, e ntfy dà 250 messaggi al giorno per indirizzo; se finiscono, il telefono risponde da solo.
- Il servizio dell'app (anche ad app chiusa: chiamate, avvisi, i comandi del PC al telefono, i promemoria) usa ntfy allo
  stesso modo, con lo stesso linguaggio del collegamento /ws/app.

Ogni telefono ha la sua chiave (AES-256-GCM) e i suoi due canali ntfy, dai nomi impossibili da indovinare (vedi
telefono_app.abilita_ponte). Le richieste arrivate da qui passano dagli stessi controlli di quelle arrivate da internet:
il gettone del telefono, e mai trattate come se venissero dal PC.
"""
import asyncio
import base64
import json
import logging
import os
import secrets
import time
import zlib

import httpx
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from . import avvisi, cellulare, telefono_app

log = logging.getLogger("morgana.ponte")
for _nome in ("aioice", "aiortc"):  # (raccontano ogni passo del collegamento: troppo per il registro di Morgana)
    logging.getLogger(_nome).setLevel(logging.WARNING)
NTFY = os.environ.get("MORGANA_NTFY", "https://ntfy.sh")  # (le prove usano un ntfy finto, sul PC)
STUN = ["stun:stun.l.google.com:19302", "stun:stun.cloudflare.com:3478"]
VALIDITA = 600          # secondi: i messaggi più vecchi, o già visti, si scartano (nessuno li può «rigiocare»)
PEZZO = 15000           # caratteri per messaggio sul collegamento diretto (quelli più lunghi vanno a pezzi)
MASSIMO_DIRETTO = 12_000_000
MASSIMO_NTFY = 1_400_000   # ntfy accetta allegati fino a 2 MB (e il testo cifrato pesa un terzo in più)
APP_VIVA = 6 * 3600     # il servizio dell'app via ntfy conta come collegato per 6 ore dall'ultimo segno di vita
HOST = "ponte.morgana"
BISCOTTO = "morgana_app"

_app = None
_visti: dict[str, float] = {}
_diretti: dict[str, "CanalePagina"] = {}   # id del telefono -> collegamento diretto aperto
_servizi: dict[str, "ServizioApp"] = {}    # id del telefono -> il servizio dell'app, via ntfy
stato = {"in_ascolto": False, "errore": "", "ultimo": 0.0, "diretti": 0}


# --- La cifratura ------------------------------------------------------------------------------------------------------
def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _deb64(s: str) -> bytes:
    s = s.strip()
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def chiave_di(d: dict) -> bytes:
    return _deb64(d["ponte"]["chiave"])


def cifra(chiave: bytes, canale: str, dati: dict) -> str:
    """dati → testo cifrato (compresso, con l'ora e un numero a caso: un messaggio vale una volta sola)."""
    piano = json.dumps({**dati, "ts": int(time.time() * 1000), "n": secrets.token_hex(8)}, ensure_ascii=False).encode()
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    compresso = c.compress(piano) + c.flush()
    nonce = os.urandom(12)
    return _b64(nonce + AESGCM(chiave).encrypt(nonce, compresso, canale.encode()))


def decifra(chiave: bytes, canale: str, testo: str) -> dict | None:
    """Il messaggio, se è davvero di quel telefono, recente e mai visto; se no None."""
    try:
        grezzo = _deb64(testo)
        dati = json.loads(zlib.decompress(AESGCM(chiave).decrypt(grezzo[:12], grezzo[12:], canale.encode()), -15))
    except Exception:  # noqa: BLE001
        return None
    adesso = time.time()
    n = str(dati.get("n") or "")
    if not n or abs(adesso - float(dati.get("ts") or 0) / 1000) > VALIDITA or n in _visti:
        return None
    _visti[n] = adesso
    if len(_visti) > 5000:
        for k, quando in list(_visti.items()):
            if adesso - quando > VALIDITA * 2:
                _visti.pop(k, None)
    return dati


# --- ntfy: presentarsi, e la riserva ---------------------------------------------------------------------------------
async def pubblica(d: dict, dati: dict) -> bool:
    """Un messaggio cifrato al telefono (sul suo canale). Quelli lunghi ntfy li trasforma da solo in un allegato."""
    canale = d["ponte"]["tel"]
    corpo = cifra(chiave_di(d), canale, dati)
    try:
        async with httpx.AsyncClient(timeout=25) as c:
            r = await c.post(f"{NTFY}/{canale}", content=corpo.encode())
        if r.status_code == 429:
            stato["errore"] = "ntfy: finiti i messaggi di oggi"
            log.warning("Ponte: ntfy dice che i messaggi di oggi sono finiti")
        elif r.status_code >= 400:
            stato["errore"] = f"ntfy rifiuta i messaggi ({r.status_code})"
            log.warning("Ponte: ntfy ha rifiutato un messaggio (%d)", r.status_code)
        return r.status_code < 300
    except Exception as e:  # noqa: BLE001
        log.info("Ponte: messaggio al telefono non partito (%s)", e)
        return False


async def _testo_di(m: dict) -> str:
    """Il testo di un messaggio ntfy (i lunghi arrivano come allegato da scaricare)."""
    allegato = m.get("attachment") or {}
    if not allegato.get("url"):
        return str(m.get("message") or "")
    if int(allegato.get("size") or 0) > 3_000_000 or not str(allegato["url"]).startswith(NTFY):
        return ""
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get(allegato["url"])
    return r.text if r.status_code == 200 else ""


async def ascolta():
    """Sempre in ascolto dei canali dei telefoni (uno solo, in diretta). Ricomincia da solo se cade, e quando si collega
    un telefono nuovo."""
    da = "10m"
    attesa = 2
    while True:
        telefoni = {d["ponte"]["pc"]: d for d in telefono_app.con_ponte()}
        if not telefoni:
            stato["in_ascolto"] = False
            await asyncio.sleep(20)
            continue
        url = f"{NTFY}/{','.join(sorted(telefoni))}/json?since={da}"
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(None, connect=20)) as c:
                async with c.stream("GET", url) as r:
                    r.raise_for_status()
                    stato.update(in_ascolto=True, errore="")
                    attesa = 2
                    async for riga in r.aiter_lines():
                        if not riga.strip():
                            continue
                        try:
                            m = json.loads(riga)
                        except ValueError:
                            continue
                        if m.get("event") == "message" and m.get("topic") in telefoni:
                            da = m.get("id") or da
                            asyncio.create_task(_arrivato(telefoni[m["topic"]], m))
                        # un telefono collegato o scollegato nel frattempo: si riascolta con i canali giusti
                        if {d["ponte"]["pc"] for d in telefono_app.con_ponte()} != set(telefoni):
                            break
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001
            stato.update(in_ascolto=False, errore=str(e)[:200])
            log.info("Ponte: ascolto di ntfy interrotto (%s), riprovo tra %d s", str(e) or type(e).__name__, attesa)
            await asyncio.sleep(attesa)
            attesa = min(attesa * 2, 120)


async def _arrivato(d: dict, m: dict):
    try:
        dati = decifra(chiave_di(d), d["ponte"]["pc"], await _testo_di(m))
        if not dati:
            return
        stato["ultimo"] = time.time()
        tipo = dati.get("t")
        if tipo == "offerta":
            await _collega_diretto(d, dati)
        elif tipo == "req":  # la riserva: una richiesta intera dentro un messaggio
            risposta = await esegui(dati, MASSIMO_NTFY)
            await pubblica(d, {"t": "res", "id": dati.get("id"), **risposta})
        elif tipo == "app" and isinstance(dati.get("d"), dict):
            await _dal_servizio(d, dati["d"])
    except Exception:  # noqa: BLE001
        log.exception("Ponte: messaggio del telefono non gestito")


# --- Le richieste: come se arrivassero da internet, con il gettone del telefono ------------------------------------------
async def esegui(req: dict, massimo: int) -> dict:
    """{m, p, h, b, g} → {s, h, b}: una richiesta alla Morgana di questo PC, fatta qui dentro. Passa dagli stessi
    controlli di una richiesta da internet (il gettone del telefono; «x-forwarded-for» la fa contare come esterna)."""
    percorso = str(req.get("p") or "/")
    if not percorso.startswith("/") or percorso.startswith("//") or len(percorso) > 2000:
        return {"s": 400, "h": {"content-type": "text/plain"}, "b": _b64(b"percorso non valido")}
    metodo = str(req.get("m") or "GET").upper()
    if metodo not in ("GET", "POST", "PUT", "DELETE", "PATCH", "HEAD"):
        return {"s": 405, "h": {}, "b": ""}
    intestazioni = {"host": HOST, "origin": f"https://{HOST}", "x-forwarded-for": "ponte", "x-forwarded-proto": "https",
                    "user-agent": str(req.get("ua") or "MorganaApp")[:200], "cookie": f"{BISCOTTO}={req.get('g') or ''}"}
    for k, v in (req.get("h") or {}).items():
        if str(k).lower() in ("content-type", "accept", "range"):
            intestazioni[str(k).lower()] = str(v)[:200]
    corpo = _deb64(req["b"]) if req.get("b") else None
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=_app, client=("ponte", 1)),
                                     base_url=f"https://{HOST}", timeout=180) as c:
            r = await c.request(metodo, percorso, headers=intestazioni, content=corpo)
        dati = r.content
    except Exception as e:  # noqa: BLE001
        log.warning("Ponte: richiesta %s %s non riuscita: %s", metodo, percorso, e)
        return {"s": 502, "h": {"content-type": "text/plain"}, "b": _b64(b"errore sul PC")}
    if len(dati) > massimo:
        return {"s": 413, "h": {"content-type": "application/json"},
                "b": _b64(json.dumps({"errore": "Troppo grande per il collegamento di adesso."}).encode())}
    return {"s": r.status_code, "h": {"content-type": r.headers.get("content-type", "")}, "b": _b64(dati)}


# --- Il collegamento diretto (WebRTC) ----------------------------------------------------------------------------------
class CanalePagina:
    """Il collegamento diretto con la pagina dell'app: le richieste (come fetch) e gli avvisi in diretta (come /ws)."""

    def __init__(self, d: dict, pc):
        self.d, self.pc, self.ch, self.pezzi, self.chiuso = d, pc, None, {}, False

    def collega(self, ch):
        self.ch = ch

        @ch.on("message")
        def _messaggio(msg):
            asyncio.ensure_future(self._ricevuto(msg))

        @ch.on("close")
        def _chiuso():
            asyncio.ensure_future(self.chiudi())

        avvisi.clienti.add(self)
        avvisi.telefoni.add(self)  # le chiamate di Morgana squillano anche qui
        stato["diretti"] = len(_diretti)
        log.info("Ponte: telefono «%s» collegato in diretta", self.d.get("nome"))

    def manda(self, dati: dict):
        if self.chiuso or not self.ch or self.ch.readyState != "open":
            raise ConnectionError("collegamento chiuso")
        testo = json.dumps(dati, ensure_ascii=False)
        if len(testo) <= PEZZO:
            self.ch.send(testo)
            return
        ident, n = secrets.token_hex(4), (len(testo) + PEZZO - 1) // PEZZO
        for i in range(n):
            self.ch.send(json.dumps({"t": "pz", "id": ident, "i": i, "n": n, "d": testo[i * PEZZO:(i + 1) * PEZZO]}))

    # come un WebSocket per avvisi.py: gli avvisi in diretta arrivano alla pagina
    async def send_json(self, dati: dict):
        self.manda({"t": "ev", "d": dati})

    async def send_text(self, testo: str):
        try:
            self.manda({"t": "ev", "d": json.loads(testo)})
        except ValueError:
            pass

    async def _ricevuto(self, msg):
        if not isinstance(msg, str) or len(msg) > PEZZO * 2:
            return
        try:
            dati = json.loads(msg)
        except ValueError:
            return
        if dati.get("t") == "pz":
            parti = self.pezzi.setdefault(str(dati.get("id")), {})
            parti[int(dati.get("i", 0))] = str(dati.get("d") or "")
            n = int(dati.get("n") or 0)
            if len(self.pezzi) > 20 or n * PEZZO > MASSIMO_DIRETTO * 1.4:
                self.pezzi.clear()
                return
            if len(parti) < n:
                return
            self.pezzi.pop(str(dati.get("id")), None)
            try:
                dati = json.loads("".join(parti[i] for i in range(n)))
            except (ValueError, KeyError):
                return
        if dati.get("t") == "req":
            risposta = await esegui(dati, MASSIMO_DIRETTO)
            try:
                self.manda({"t": "res", "id": dati.get("id"), **risposta})
            except ConnectionError:
                pass
        elif dati.get("t") == "ping":
            try:
                self.manda({"t": "pong"})
            except ConnectionError:
                pass

    async def chiudi(self):
        if self.chiuso:
            return
        self.chiuso = True
        avvisi.clienti.discard(self)
        avvisi.telefoni.discard(self)
        if _diretti.get(self.d["id"]) is self:
            _diretti.pop(self.d["id"], None)
        stato["diretti"] = len(_diretti)
        try:
            await self.pc.close()
        except Exception:  # noqa: BLE001
            pass


def _solo_reti_vere():
    """La libreria chiedeva l'indirizzo «visto da fuori» da ogni scheda di rete del PC, anche quelle virtuali senza
    internet, e aspettava 5 secondi pieni la loro risposta. Ora lo chiede solo dalla scheda che va su internet (gli
    indirizzi IPv6 restano tutti: non serve chiedere niente)."""
    import socket

    from aioice import ice

    if getattr(ice, "_morgana", False):
        return
    originale = ice.get_host_addresses

    def scelti(use_ipv4: bool, use_ipv6: bool) -> list[str]:
        tutti = originale(use_ipv4, use_ipv6)
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))  # non manda niente: dice solo quale scheda va su internet
            mio = s.getsockname()[0]
            s.close()
        except OSError:
            return tutti
        return [a for a in tutti if ":" in a or a == mio] or tutti

    ice.get_host_addresses = scelti
    ice._morgana = True


async def _collega_diretto(d: dict, offerta: dict):
    try:
        from aiortc import RTCConfiguration, RTCIceServer, RTCPeerConnection, RTCSessionDescription
        _solo_reti_vere()
    except ImportError:
        log.info("Ponte: manca aiortc, il telefono userà la riserva (ntfy)")
        await pubblica(d, {"t": "risposta", "id": offerta.get("id"), "errore": "diretto non disponibile"})
        return
    vecchio = _diretti.pop(d["id"], None)
    if vecchio:
        await vecchio.chiudi()
    pc = RTCPeerConnection(RTCConfiguration([RTCIceServer(urls=STUN)]))
    canale = CanalePagina(d, pc)
    _diretti[d["id"]] = canale

    @pc.on("datachannel")
    def _datachannel(ch):
        canale.collega(ch)

    @pc.on("connectionstatechange")
    async def _stato():
        if pc.connectionState in ("failed", "closed"):
            await canale.chiudi()

    try:
        await pc.setRemoteDescription(RTCSessionDescription(sdp=str(offerta.get("sdp") or ""), type="offer"))
        await pc.setLocalDescription(await pc.createAnswer())
        await pubblica(d, {"t": "risposta", "id": offerta.get("id"), "sdp": pc.localDescription.sdp})
    except Exception as e:  # noqa: BLE001
        log.warning("Ponte: collegamento diretto non riuscito: %s", e)
        await canale.chiudi()
    # se in un minuto non si è aperto niente, si lascia perdere (il telefono usa la riserva)
    await asyncio.sleep(60)
    if canale.ch is None:
        await canale.chiudi()


# --- Il servizio dell'app (anche ad app chiusa), via ntfy ---------------------------------------------------------------
class ServizioApp:
    """Il servizio sempre acceso dell'app, raggiunto via ntfy: per cellulare.py e avvisi.py è come il WebSocket /ws/app."""

    def __init__(self, d: dict):
        self.d, self.visto = d, time.time()

    async def send_json(self, dati: dict):
        if not await pubblica(self.d, {"t": "app", "d": dati}):
            raise ConnectionError("ntfy non raggiungibile")


async def _dal_servizio(d: dict, messaggio: dict):
    s = _servizi.get(d["id"])
    if s is None:
        s = _servizi[d["id"]] = ServizioApp(d)
        cellulare.aggiungi(s)
        avvisi.telefoni.add(s)
        log.info("Ponte: il servizio dell'app di «%s» è collegato via ntfy", d.get("nome"))
    s.visto = time.time()
    cellulare.collegati.get(s, {})["da"] = time.time()
    await cellulare.ricevuto(s, messaggio)


def collegato_direttamente(gettone: str | None):
    """Il servizio dell'app si è ricollegato a /ws/app (in casa, o con Tailscale): via quello su ntfy (niente doppioni)."""
    d = telefono_app.dispositivo(gettone)
    s = _servizi.pop(d["id"], None) if d else None
    if s:
        cellulare.togli(s)
        avvisi.telefoni.discard(s)


async def pulizia():
    """Ogni tanto: i servizi via ntfy che non si fanno sentire da 6 ore non contano più come collegati."""
    while True:
        await asyncio.sleep(600)
        for ident, s in list(_servizi.items()):
            if time.time() - s.visto > APP_VIVA:
                _servizi.pop(ident, None)
                cellulare.togli(s)
                avvisi.telefoni.discard(s)


def avvia(app):
    """Da main.py all'accensione: l'ascolto dei telefoni e la pulizia."""
    global _app
    _app = app
    return [ascolta(), pulizia()]


def configurazione(d: dict) -> dict | None:
    """Per /api/ponte/abbina: le chiavi nuove del collegamento per questo telefono, più dove trovarsi."""
    dati = telefono_app.abilita_ponte(d["id"])
    return {**dati, "ntfy": NTFY, "stun": STUN} if dati else None
