"""Le domande che aspettano un sì: arrivano anche sul telefono, con i pulsanti, e restano finché l'utente non risponde.

Quando a Morgana serve il permesso di fare qualcosa (imparare una funzione, installare una miglioria, chiudere un programma
bloccato, una modifica a un'altra app) la domanda va sul PC e sul telefono, con «✅ Sì» e «❌ No». Si risponde da dove si vuole,
una volta sola: dall'altra parte la domanda si chiude da sé. Quelle importanti sopravvivono a un riavvio, e alla prossima
accensione vengono ricordate una volta. Senza un sì non succede niente.

Anche le domande nate in una conversazione sul PC («mando l'email?») passano sul telefono, se dopo un minuto nessuno ha risposto.
"""
import asyncio
import importlib
import json
import logging
import re
import secrets
import time

from . import memoria

log = logging.getLogger("morgana.approvazioni")
COMANDO = re.compile(r"\s*(approva|rifiuta) ([0-9a-f]{8})\s*", re.I)
GIORNO = 86400
# tipo: (quanto vale la domanda, chi la esegue con i suoi dati, chi annota il no). Quelle senza nome vivono finché Morgana è accesa.
TIPI = {
    "impara": (7 * GIORNO, "capacita:impara_approvata", "capacita:rifiutata"),
    "migliora": (7 * GIORNO, "capacita:migliora_approvata", ""),
    "miglioria": (14 * GIORNO, "migliorie:installa_approvata", ""),
    "app": (14 * GIORNO, "app_su_misura:fai_approvata", "app_su_misura:rifiutata"),
    "pulizia": (10 * GIORNO, "funzioni:pulizia_approvata", "funzioni:pulizia_rifiutata"),
    "aggiungi_funzione": (10 * GIORNO, "funzioni:aggiunta_approvata", "funzioni:aggiunta_rifiutata"),
    "abitudine": (5 * GIORNO, "abitudini:approvata", "abitudini:rifiutata"),
    "officina": (3 * GIORNO, "officina:metti_approvata", ""),
    "pubblica": (GIORNO, "github_rilasci:pubblica_approvata", ""),
    "subito": (15 * 60, "", ""),
    "conversazione": (30 * 60, "", ""),
}
SOLO_COL_TOCCO = {"pubblica"}  # quello che esce da questo computer: un «sì» detto per altro non deve bastare
DOPO_UN_PO = 60  # secondi senza risposta sul PC: la domanda della conversazione va anche sul telefono
_vive: dict[str, dict] = {}  # codice -> {"si", "no"}: le funzioni delle domande che non si possono salvare
_in_corso: set[str] = set()
_mandate: dict[str, float] = {}  # codice -> quando è partita l'ultima volta per il telefono


def _leggi() -> list[dict]:
    try:
        d = json.loads(memoria.leggi("approvazioni") or "[]")
        return [x for x in d if isinstance(x, dict) and x.get("codice")] if isinstance(d, list) else []
    except ValueError:
        return []


def _scrivi(d: list[dict]):
    memoria.imposta("approvazioni", json.dumps(d[-30:], ensure_ascii=False))


def in_sospeso() -> list[dict]:
    """Le domande ancora senza risposta, dalla più vecchia."""
    adesso, tutte = time.time(), _leggi()
    valide = [x for x in tutte if x["scade"] > adesso and (TIPI[x["tipo"]][1] or x["codice"] in _vive)]
    if len(valide) != len(tutte):
        _scrivi(valide)
    return valide


def sul_telefono() -> bool:
    """Le domande vanno anche sul telefono? (di solito sì; si cambia nel pannello 🧩 o a voce)"""
    return memoria.leggi("approvazioni_telefono", "si") != "no"


def imposta_telefono(si: bool):
    memoria.imposta("approvazioni_telefono", "si" if si else "no")


def per_la_pagina() -> list[dict]:
    return [{k: x.get(k) for k in ("codice", "domanda", "titolo", "quando", "si", "no")} for x in in_sospeso()]


def _pulsanti(x: dict) -> list[dict]:
    return [{"etichetta": x["si"], "comando": f"approva {x['codice']}"}, {"etichetta": x["no"], "comando": f"rifiuta {x['codice']}", "no": True}]


def arrivata(codice: str):
    """L'app del telefono ha ricevuto questa domanda: non serve rimandargliela."""
    if any(x["codice"] == codice and not x.get("app") for x in _leggi()):
        _aggiorna(codice, app=True, telefono=True)


def persa(codice: str):
    """La domanda è partita ma l'app non l'ha ricevuta: al prossimo collegamento si rimanda subito."""
    _mandate.pop(codice, None)


async def app_tornata():
    """L'app si è ricollegata: le domande ancora aperte che non aveva ricevuto (il telefono dormiva, o era senza rete)."""
    from . import cellulare, utilita

    if not sul_telefono() or not cellulare.collegato() or utilita.in_silenzio("suggerimento"):
        return
    for x in in_sospeso():
        # appena mandata: si aspetta la ricevuta, senza farla suonare due volte
        if not x.get("app") and time.time() - _mandate.get(x["codice"], 0) > cellulare.RICEVUTA_ENTRO + 10:
            _mandate[x["codice"]] = time.time()
            log.info("Domanda «%s»: la rimando all'app, che non l'aveva ricevuta", x["titolo"])
            await cellulare.avvisa({"tipo": "avviso", "testo": x["domanda"][:400], "titolo": "Morgana ti chiede", "azioni": _pulsanti(x),
                                    "url": f"/telefono?domanda={x['codice']}"})


async def _al_telefono(x: dict) -> bool:
    """La domanda sul telefono, con i pulsanti. False se nessun telefono l'ha ricevuta (o non è il momento)."""
    from . import telefono_push

    if not sul_telefono() or not telefono_push.attivo():
        return False
    _mandate[x["codice"]] = time.time()
    try:
        return await telefono_push.invia(x["domanda"], "importante", titolo="Morgana ti chiede", forza=True, azioni=_pulsanti(x),
                                         indirizzo=f"/telefono?domanda={x['codice']}")
    except Exception as e:  # noqa: BLE001
        log.warning("Domanda non arrivata al telefono: %s", e)
        return False


def _aggiorna(codice: str, **cambi):
    _scrivi([{**x, **cambi} if x["codice"] == codice else x for x in _leggi()])


async def chiedi(tipo: str, domanda: str, titolo: str, dati: dict | None = None, *, esegui=None, rifiuta=None, si: str = "✅ Sì", no: str = "❌ No",
                 categoria: str = "suggerimento", ui: list | None = None, parla: bool = True) -> str:
    """Fa una domanda all'utente, sul PC e sul telefono. `titolo`: cosa succede con il sì, in poche parole («imparare «X»»).
    `esegui`/`rifiuta`: funzioni senza argomenti (awaitable), per i tipi che non si salvano. Restituisce il codice della domanda."""
    from . import avvisi, strumenti, utilita

    dati = dati or {}
    altre = in_sospeso()
    for x in [x for x in altre if x["tipo"] == tipo and x["titolo"] == titolo]:  # la stessa domanda di prima: vale quella nuova
        altre.remove(x)
        _vive.pop(x["codice"], None)
    for vecchia in [k for k, quando in _mandate.items() if time.time() - quando > GIORNO]:
        _mandate.pop(vecchia, None)
    x = {"codice": secrets.token_hex(4), "tipo": tipo, "domanda": " ".join(domanda.split())[:600], "titolo": titolo[:160], "dati": dati,
         "quando": time.time(), "scade": time.time() + TIPI[tipo][0], "si": si, "no": no, "telefono": False}
    if esegui:
        _vive[x["codice"]] = {"si": esegui, "no": rifiuta}
    _scrivi(altre + [x])
    # chi è al PC può rispondere anche a voce («sì», «no»), se non sta già rispondendo a un'altra domanda
    for canale in () if tipo in SOLO_COL_TOCCO else ("pc", "telefono"):
        occupato = strumenti.in_attesa.get(canale)
        if not (occupato and occupato["scadenza"] > time.time()):
            strumenti.richiedi_conferma(canale, x["titolo"], lambda c=x["codice"]: rispondi(c, True), lambda c=x["codice"]: rispondi(c, False))
            strumenti.in_attesa[canale].update(scadenza=min(x["scade"], time.time() + 300), solo_lui=True)
    zitta = utilita.in_silenzio(categoria)
    await avvisi.notifica(x["domanda"], categoria, parla=parla, azioni=_pulsanti(x), ui=ui)
    if not zitta and await _al_telefono(x):  # nel «non disturbare» il telefono aspetta: la manda poi il ciclo
        _aggiorna(x["codice"], telefono=True)
    return x["codice"]


def scorda(tipo: str = "", codice: str = "", **dati):
    """Una domanda che non serve più (l'ha già fatto dal pannello, o ha cambiato richiesta): si chiude dappertutto."""
    from . import avvisi

    for x in in_sospeso():
        if x["codice"] == codice or (tipo and x["tipo"] == tipo and all(x["dati"].get(k) == v for k, v in dati.items())):
            _vive.pop(x["codice"], None)
            _scrivi([y for y in _leggi() if y["codice"] != x["codice"]])
            try:
                asyncio.get_running_loop().create_task(avvisi.invia_a_tutti({"tipo": "domanda_chiusa", "codice": x["codice"]}))
            except RuntimeError:
                pass


def _funzione(nome: str):
    modulo, funzione = nome.split(":")
    return getattr(importlib.import_module(f".{modulo}", __package__), funzione)


async def rispondi(codice: str, si: bool) -> str:
    """La risposta dell'utente, da qualunque parte arrivi. Restituisce cosa dirgli."""
    from . import avvisi, strumenti

    x = next((x for x in in_sospeso() if x["codice"] == codice), None)
    if not x or codice in _in_corso:
        return "A questa domanda hai già risposto, oppure non vale più."
    _in_corso.add(codice)
    try:
        vive = _vive.pop(codice, {})
        _scrivi([y for y in _leggi() if y["codice"] != codice])
        for canale, attesa in list(strumenti.in_attesa.items()):  # la stessa domanda aperta a voce: è chiusa anche lì
            if attesa.get("descrizione") == x["titolo"]:
                strumenti.in_attesa.pop(canale, None)
        await avvisi.invia_a_tutti({"tipo": "domanda_chiusa", "codice": codice, "si": si})
        _, chi_si, chi_no = TIPI[x["tipo"]]
        log.info("Domanda «%s»: %s", x["titolo"], "sì" if si else "no")
        if not si:
            fai = vive.get("no") or (chi_no and (lambda: _funzione(chi_no)(x["dati"])))
            esito = fai() if fai else None
            esito = await esito if asyncio.iscoroutine(esito) else esito
            return esito or f"Va bene, lascio stare («{x['titolo']}»)."
        esito = (vive["si"] if vive.get("si") else lambda: _funzione(chi_si)(x["dati"]))()
        return str((await esito if asyncio.iscoroutine(esito) or asyncio.isfuture(esito) else esito) or "Fatto.")
    except Exception as e:  # noqa: BLE001
        log.exception("Non riesco a fare «%s»", x["titolo"])
        return f"Ho provato a {x['titolo']}, ma qualcosa è andato storto: {str(e)[:160]}"
    finally:
        _in_corso.discard(codice)


async def da_comando(testo: str, da: str = "telefono") -> str | None:
    """«approva 1a2b3c4d» o «rifiuta …»: il tocco su un pulsante. None se la frase non è una risposta a una domanda."""
    m = COMANDO.fullmatch(testo or "")
    if not m:
        return None
    risposta = await rispondi(m.group(2).lower(), m.group(1).lower() == "approva")
    memoria.aggiungi_messaggio(da, "assistant", risposta)
    return risposta


def segui(attesa: dict):
    """Una domanda nata in una conversazione sul PC: se dopo un minuto nessuno ha risposto, va anche sul telefono e lì vale mezz'ora."""
    from . import strumenti

    async def guarda():
        await asyncio.sleep(DOPO_UN_PO)
        if strumenti.in_attesa.get("pc") is not attesa or not sul_telefono():
            return
        x = {"codice": secrets.token_hex(4), "tipo": "conversazione", "domanda": f"Sul PC aspetto il tuo sì per {attesa['descrizione']}. Procedo?"[:600],
             "titolo": attesa["descrizione"][:160], "dati": {}, "quando": time.time(), "scade": time.time() + TIPI["conversazione"][0],
             "si": "✅ Sì, procedi", "no": "❌ No", "telefono": True}
        attesa["descrizione"] = x["titolo"]
        _vive[x["codice"]] = {"si": attesa["esegui"], "no": None}
        _scrivi(in_sospeso() + [x])
        if not await _al_telefono(x):  # nessun telefono: resta com'era, solo sul PC
            _vive.pop(x["codice"], None)
            _scrivi([y for y in _leggi() if y["codice"] != x["codice"]])
        elif strumenti.in_attesa.get("pc") is attesa:  # la stessa domanda in due posti: si risponde una volta sola
            attesa.update(esegui=lambda c=x["codice"]: rispondi(c, True), rifiuta=lambda c=x["codice"]: rispondi(c, False),
                          lascia=lambda c=x["codice"]: scorda(codice=c), scadenza=x["scade"])

    try:
        asyncio.get_running_loop().create_task(guarda())
    except RuntimeError:  # nessun programma in corso (una prova): resta solo sul PC
        pass


async def ricorda_all_avvio():
    """Alla prossima accensione: le domande rimaste senza risposta, una volta sola ciascuna."""
    from . import avvisi

    aspettano = [x for x in in_sospeso() if not x.get("ricordata") and time.time() - x["quando"] > 1800]
    for x in aspettano[:3]:
        _aggiorna(x["codice"], ricordata=True)
        await avvisi.notifica(f"Aspetto ancora la tua risposta. {x['domanda']}", "suggerimento", parla=False, mostra=False, azioni=_pulsanti(x), ricorda="")


async def ciclo():
    """Le domande che non sono arrivate al telefono (era spento, o «non disturbare») ci vanno appena si può."""
    from . import utilita

    while True:
        await asyncio.sleep(300)
        try:
            for x in in_sospeso():
                if not x.get("telefono") and not utilita.in_silenzio("suggerimento") and await _al_telefono(x):
                    _aggiorna(x["codice"], telefono=True)
            await app_tornata()  # quelle passate solo dalla notifica di riserva, o rimaste indietro per il «non disturbare»
        except Exception:  # noqa: BLE001
            log.exception("Domande al telefono")


# --- A voce ------------------------------------------------------------------------------------------------------------------------
CHIEDE = re.compile(r"(?:(?:dimmi |quali sono |ci sono |ho )?(?:le |delle )?(?:cose|domande|richieste|approvazioni|conferme) (?:da (?:approvare|confermare)|in sospeso|in attesa)|"
                    r"(?:che )?(?:cosa|cos) (?:devo|c e da) (?:approvare|confermare)|(?:cosa )?aspetti (?:la |una )?(?:mia )?(?:risposta|conferma|approvazione)|cosa aspetti da me)")


def a_voce() -> dict:
    """«Cosa devo approvare?»: le domande in sospeso, con i pulsanti."""
    aspettano = in_sospeso()
    if not aspettano:
        return {"testo": "Niente: non aspetto nessuna risposta da te."}
    quante = "Aspetto una risposta" if len(aspettano) == 1 else f"Aspetto {len(aspettano)} risposte"
    return {"testo": f"{quante}: " + "; ".join(x["titolo"] for x in aspettano) + ".", "ui": [{"tipo": "domande", "elenco": per_la_pagina()}]}
