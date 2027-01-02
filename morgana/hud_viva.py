"""La figura piccola dal vivo: il collegamento con il lavoro che la disegna.

La disegna la finestra di Morgana (web/hud_viva_lavoro.js), anche da chiusa: la stessa figura viva, con la voce vera sulla
bocca, lo sguardo e i gesti. Le immagini arrivano qui già pronte da mostrare e hud.py le consegna a Windows. Il collegamento
sta tutto in questo PC (127.0.0.1), con una parola d'ordine che cambia a ogni avvio e solo per la pagina di Morgana. Finché
non arriva niente, o se la scheda video non ce la fa, restano i fotogrammi già pronti (hud_figura.py)."""
import json
import logging
import secrets
import struct
import threading
import time

log = logging.getLogger("morgana.hud_viva")

RESTANO = ("riposa", "misura", "posa", "gambe", "stato", "accesa", "fuori", "verso", "guarda")  # quello che si ridice se il collegamento riparte
MASSIMO = 40_000_000  # un'immagine più grande di così non è la figura


class DalVivo:
    def __init__(self, porta_pagina: int = 8000, permesso=lambda: True, ogni: float = 4.0):
        self.porta_pagina, self.permesso, self.ogni = porta_pagina, permesso, ogni
        self.porta, self.chiave = 0, secrets.token_urlsafe(24)
        self.pronta = False                # la figura è caricata e può cominciare
        self.gambe = True                  # e ha anche le gambe, per sedersi o stare in piedi
        self.immagine: tuple | None = None  # (dati, larghezza, altezza, numero)
        self.quando = 0.0                  # l'ultima arrivata
        self.al_disegno = self.alla_prontezza = None
        self._ws, self._chiusa, self._detto = None, False, {}
        self._server = None
        self._serratura = threading.Lock()
        self._guasti = 0
        self._misurata = False

    # --- dalla parte della HUD
    def avvia(self) -> bool:
        try:
            from websockets.sync.server import serve

            origini = [f"http://{nome}:{self.porta_pagina}" for nome in ("127.0.0.1", "localhost")]
            self._server = serve(self._collegato, "127.0.0.1", 0, origins=origini, process_request=self._chi_e, compression=None,
                                 max_size=MASSIMO, logger=logging.getLogger("morgana.hud_viva.rete"))
        except Exception as e:  # noqa: BLE001 - senza collegamento restano i fotogrammi già pronti
            log.warning("Figura dal vivo non disponibile: %s", e)
            return False
        logging.getLogger("morgana.hud_viva.rete").setLevel(logging.ERROR)
        self.porta = self._server.socket.getsockname()[1]
        threading.Thread(target=self._server.serve_forever, name="hud_viva", daemon=True).start()
        threading.Thread(target=self._sorveglia, name="hud_viva_permesso", daemon=True).start()
        return True

    def dove(self) -> dict:
        """Per la pagina: a che porta collegarsi e con che parola d'ordine."""
        return {"porta": self.porta, "chiave": self.chiave} if self.porta and not self._chiusa else {}

    def manda(self, **cose):
        """Un ordine per la figura; quelli che descrivono com'è adesso si ripetono se il collegamento riparte."""
        nuove = {k: v for k, v in cose.items() if k not in RESTANO or self._detto.get(k, "?") != v}
        self._detto.update({k: v for k, v in cose.items() if k in RESTANO})
        # se non risponde più non si insiste: la HUD non deve mai aspettare
        if nuove and self._ws and (self.pronta or "riposa" in nuove) and not (
                self._detto.get("accesa") and self.immagine and time.time() - self.quando > 3 and "accesa" not in nuove):
            self._spedisci(nuove)

    def _spedisci(self, d: dict):
        try:
            self._ws.send(json.dumps(d))
        except Exception:  # noqa: BLE001 - collegamento caduto: riparte da solo
            self.pronta = False

    def ferma(self):
        self._chiusa = True
        if self._server:
            self._server.shutdown()

    # --- il collegamento
    def _chi_e(self, collegamento, richiesta):
        if not secrets.compare_digest(richiesta.path.strip("/").encode(), self.chiave.encode()):
            return collegamento.respond(403, "no\n")
        return None

    def _collegato(self, ws):
        with self._serratura:  # uno alla volta: la pagina appena riaperta prende il posto di quella di prima
            vecchio, self._ws, self.pronta = self._ws, ws, False
        if vecchio:
            try:
                vecchio.close()
            except Exception:  # noqa: BLE001
                pass
        try:
            self._detto["riposa"] = not self._permesso()
            self._spedisci({"riposa": self._detto["riposa"]})
            for m in ws:
                if self._ws is not ws:
                    break
                if isinstance(m, (bytes, bytearray)):
                    self._arrivata(m)
                else:
                    self._detta(json.loads(m))
        except Exception as e:  # noqa: BLE001
            log.debug("Figura dal vivo: %s", e)
        finally:
            with self._serratura:
                if self._ws is ws:
                    self._ws, self.pronta = None, False

    def _arrivata(self, m: bytes):
        if len(m) < 16:
            return
        largo, alto, numero = struct.unpack_from("<III", m)
        if len(m) != 16 + largo * alto * 4:
            return
        self.immagine, self.quando = (memoryview(m)[16:], largo, alto, numero), time.time()
        if self.al_disegno:
            self.al_disegno()

    def _detta(self, d: dict):
        if "pronta" in d:
            self.pronta, self.gambe = bool(d["pronta"]), bool(d.get("gambe", True))
            if self.pronta:
                self._spedisci({k: v for k, v in self._detto.items() if k != "riposa"} or {"stato": "attesa"})
                if d.get("scheda"):
                    log.info("Figura piccola dal vivo: pronta (%s)", d["scheda"])
                if self.alla_prontezza:
                    self.alla_prontezza()
        if "ritmo" in d and not self._misurata:
            self._misurata = True
            log.info("Figura piccola dal vivo: %s disegni al secondo, %s ms l'uno", d["ritmo"], d.get("ms"))
        if d.get("lenta"):
            self.pronta, self._chiusa = False, True
            log.info("Figura piccola dal vivo: questa scheda video non tiene il passo, uso i fotogrammi già pronti")
        if d.get("errore"):
            self.pronta, self._guasti = False, self._guasti + 1
            log.warning("Figura piccola dal vivo: %s", str(d["errore"])[:200])
            if self._guasti >= 4:
                self._chiusa = True

    def _permesso(self) -> bool:
        try:
            return not self._chiusa and bool(self.permesso())
        except Exception:  # noqa: BLE001
            return False

    def _sorveglia(self):
        """Durante una partita la scheda video è del gioco: la figura dal vivo si toglie, e torna dopo."""
        while not self._chiusa:
            riposa = not self._permesso()
            if self._ws and riposa != self._detto.get("riposa", False):
                self._detto["riposa"] = riposa
                if riposa:
                    self.pronta = False
                self._spedisci({"riposa": riposa})
            time.sleep(self.ogni)
