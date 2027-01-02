"""Il quaderno di quello che Morgana cambia di sé: niente di nuovo senza che l'utente lo sappia.

Ogni volta che impara una funzione, ne migliora o ne ripara una, aggiunge un pezzo alla finestra o passa a una versione nuova,
lo scrive qui e lo dice: subito, se l'utente c'è (sul PC o sul telefono), e di nuovo in una riga sola, scritta, alla prossima
accensione. Così anche quello che è successo mentre non c'era, o durante una partita, non passa in silenzio. Il quaderno si
rilegge quando si vuole («cosa hai imparato di nuovo?» o 🧩 Migliorie → Novità).
"""
import asyncio
import json
import logging
import re
import threading
import time

from . import config, memoria

log = logging.getLogger("morgana.crescita")
MASSIME = 200
# tipo: (icona, come si dice)
TIPI = {"nuova": ("🌱", "Ho imparato"), "migliorata": ("⬆️", "Ho migliorato"), "riparata": ("🔧", "Ho riparato"), "finestra": ("🧩", "Ho aggiunto alla finestra"),
        "telefono": ("📱", "Ho aggiunto all'app del telefono"),
        "versione": ("✨", "Sono aggiornata"), "indietro": ("↶", "Sono tornata indietro con"), "computer": ("🖥", "Ho notato"),
        "app": ("🛠", "Ho aggiornato"), "ripresa": ("🌅", "Ho ripreso"), "riposo": ("🗂", "Ho messo via")}
_lucchetto = threading.Lock()


def _file():
    return config.DATI / "crescita.json"


def tutte() -> list[dict]:
    """Le novità, dalla più recente."""
    try:
        d = json.loads(_file().read_text(encoding="utf-8"))
        return [x for x in d if isinstance(x, dict) and x.get("titolo")] if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def segna(tipo: str, titolo: str, testo: str = "", icona: str = "", id: str = "") -> dict:  # noqa: A002
    """Scrive una novità nel quaderno."""
    nuova = {"ts": time.time(), "tipo": tipo if tipo in TIPI else "nuova", "titolo": str(titolo)[:80], "testo": " ".join(str(testo or "").split())[:400],
             "icona": icona or TIPI.get(tipo, TIPI["nuova"])[0], "id": id}
    with _lucchetto:
        try:
            _file().parent.mkdir(parents=True, exist_ok=True)
            provvisorio = _file().with_name("crescita.json.nuovo")
            provvisorio.write_text(json.dumps(([nuova] + tutte())[:MASSIME], ensure_ascii=False, indent=1), encoding="utf-8", newline="")
            provvisorio.replace(_file())
        except OSError as e:
            log.warning("Novità non scritta nel quaderno: %s", e)
    log.info("Quaderno: %s «%s» %s", nuova["tipo"], nuova["titolo"], nuova["testo"][:120])
    return nuova


async def racconta(tipo: str, titolo: str, frase: str, testo: str = "", icona: str = "", id: str = "", **avviso):  # noqa: A002
    """La scrive e la dice subito. `frase`: quella intera da dire; `testo`: quello che resta nel quaderno (se no la frase)."""
    from . import avvisi

    segna(tipo, titolo, testo or frase, icona, id)
    await avvisi.notifica(frase, **{"categoria": "suggerimento", "telefono": "importante", **avviso})


# --- La versione di Morgana -------------------------------------------------------------------------------------------------
def novita_versione() -> list[dict]:
    """Quello che sa fare in più questa versione del programma rispetto all'ultima che l'utente ha visto. Alla prima
    installazione niente: è tutto nuovo, e c'è il tutorial."""
    from . import novita_versione as n, pacchetti

    ultima = max((x[0] for x in n.NOVITA), default=0)
    try:
        vista = int(memoria.leggi("novita_viste") or -1)
    except ValueError:
        vista = -1
    if vista < 0:  # mai segnato: una Morgana appena installata, o una che c'era già prima di questo quaderno
        vista = 0 if memoria.ultimo_messaggio_utente() else ultima
    memoria.imposta("novita_viste", str(ultima))
    return [segna("versione", titolo, testo, icona) for numero, icona, titolo, testo in n.NOVITA
            if numero > vista and not pacchetti.manca(n.DI.get(numero, ""))]


# --- Alla prossima accensione -------------------------------------------------------------------------------------------------
def _riga(x: dict) -> str:
    """«Ho imparato «Controllo pianta»: segna i punti da cambiare.»"""
    testo = x["testo"].rstrip(".")
    if x["tipo"] == "versione":
        return f"{x['titolo']}: {testo}." if testo else f"{x['titolo']}."
    if x["tipo"] in ("computer", "riposo"):
        return f"{testo or x['titolo']}."
    return f"{TIPI[x['tipo']][1]} «{x['titolo']}»" + (f": {testo}." if testo else ".")


def _senza_doppioni(voci: list[dict]) -> list[dict]:
    """Di una funzione imparata e poi migliorata nello stesso periodo basta una riga: la più importante."""
    viste, scelte = {}, []
    for x in sorted(voci, key=lambda v: v["ts"]):
        chiave = x["id"] or f"{x['tipo']}:{x['titolo']}"
        if chiave in viste:
            prima = viste[chiave]
            if prima["tipo"] != "nuova":
                prima.update(x)
            continue
        viste[chiave] = dict(x)
        scelte.append(viste[chiave])
    return scelte


def riassunto(voci: list[dict], massime: int = 6) -> str:
    """Le novità in un messaggio solo, scritto."""
    scelte = _senza_doppioni(voci)
    if len(scelte) == 1:
        return f"{scelte[0]['icona']} Dall'ultima accensione: {_riga(scelte[0])}"
    ordine = {t: n for n, t in enumerate(("nuova", "ripresa", "finestra", "versione", "riposo", "app", "migliorata", "computer", "riparata", "indietro"))}
    scelte.sort(key=lambda x: (ordine.get(x["tipo"], 9), -x["ts"]))
    righe = [f"{x['icona']} {_riga(x)}" for x in scelte[:massime]]
    resto = len(scelte) - massime
    if resto > 0:
        righe.append("…e un'altra: chiedimi «cosa hai imparato di nuovo?»." if resto == 1 else f"…e altre {resto}: chiedimi «cosa hai imparato di nuovo?».")
    return "Le mie novità dall'ultima accensione:\n" + "\n".join(righe)


def da_dire_all_avvio() -> list[dict]:
    """Quello che è cambiato dopo l'ultima accensione (e segna che questa volta è stato detto)."""
    try:
        prima = float(memoria.leggi("crescita_detta") or 0)
    except ValueError:
        prima = 0.0
    voci = [x for x in tutte() if x["ts"] > prima and time.time() - x["ts"] < 60 * 86400]
    memoria.imposta("crescita_detta", str(time.time()))
    return voci


async def all_avvio(dopo: float = 20):
    """All'accensione: una riga scritta con le novità dall'ultima volta, e le domande che aspettano ancora una risposta. Durante
    una partita aspetta che finisca. A voce niente: chi accende il PC non ha chiesto di ascoltarla."""
    from . import approvazioni, avvisi, giochi_attivi

    await asyncio.sleep(dopo)
    await asyncio.to_thread(novita_versione)
    while giochi_attivi.in_pausa():
        await asyncio.sleep(60)
    voci = await asyncio.to_thread(da_dire_all_avvio)
    if voci:
        await avvisi.notifica(riassunto(voci), "suggerimento", parla=False, mostra=False, telefono="importante",
                              azioni=[{"etichetta": "🌱 Fammele vedere", "comando": "Cosa hai imparato di nuovo?"}])
    await approvazioni.ricorda_all_avvio()


# --- A richiesta ----------------------------------------------------------------------------------------------------------------
CHIEDE = re.compile(
    r"(?:(?:mi )?(?:dici|dimmi|raccontami|fammi vedere|mostrami|leggimi) )?(?:"
    r"(?:che )?(?:cos[ae]|cosa) hai (?:imparato|migliorato|cambiato|aggiunto)(?: (?:di nuovo|da sola|ultimamente|in questi giorni|oggi|questa settimana))*|"
    r"(?:che )?(?:cos[ae]|cosa) (?:sai fare|c e) di nuovo (?:in te|tu)|(?:che )?(?:cos[ae]|cosa) sai fare di nuovo|(?:le tue|quali sono le tue|che) novita (?:tue|hai)?|"
    r"le tue novita|come (?:sei|ti sei) (?:cambiata|migliorata)|(?:in )?cosa (?:sei|ti sei) (?:cambiata|migliorata|aggiornata)|ti sei (?:aggiornata|migliorata)|"
    r"(?:i )?tuoi (?:ultimi )?aggiornamenti)")


def _quando(ts: float) -> str:
    giorni = int((time.time() - ts) // 86400)
    return "oggi" if giorni == 0 else "ieri" if giorni == 1 else f"{giorni} giorni fa"


def a_voce() -> dict:
    """La risposta a «cosa hai imparato di nuovo?», con il pannello delle novità."""
    recenti = _senza_doppioni([x for x in tutte() if time.time() - x["ts"] < 30 * 86400])
    recenti.sort(key=lambda x: -x["ts"])
    ui = [{"tipo": "capacita_apri", "novita": True}]
    if not recenti:
        from . import capacita

        sue = [s["nome"] for s in capacita.attive()]
        gia = f" Quello che ho già imparato per te: {', '.join(sue[:4])}{' e altro' if len(sue) > 4 else ''}." if sue else ""
        return {"testo": f"Nell'ultimo mese non ho cambiato niente.{gia} Dimmi «impara a…» e una cosa nuova la imparo subito.", "ui": ui}
    parti = [f"{_quando(x['ts']).capitalize()}: {_riga(x)[:1].lower() + _riga(x)[1:]}" for x in recenti[:3]]
    altre = len(recenti) - 3
    return {"testo": " ".join(parti) + (f" E altre {altre}, nel pannello." if altre > 0 else ""), "ui": ui}


def per_la_pagina() -> list[dict]:
    return [{**{k: x.get(k) for k in ("ts", "tipo", "titolo", "testo", "icona", "id")}, "riga": _riga(x)} for x in tutte()[:60]]
