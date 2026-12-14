"""Trading di Morgana in autonomia, con soldi VIRTUALI («paper trading») e prezzi veri di mercato.

Come J.A.R.V.I.S. che gestisce un portafoglio: ogni 5 minuti guarda i titoli della lista, decide da sola quando
comprare e vendere e spiega ogni operazione a parole. Con soldi veri NON opera: servirebbe un conto presso un broker
(documento d'identità e deposito) e le perdite sarebbero reali; la simulazione mostra come andrebbe la strategia.

- Prezzi gratis e senza chiavi: criptovalute da Binance (in euro), azioni ed ETF da Yahoo Finance (convertiti in euro).
- Strategia "segui la tendenza", semplice e spiegabile: compra quando la media delle ultime 20 ore è sopra quella
  delle ultime 50 e la forza del movimento (RSI) è buona ma non esagerata; vende allo stop loss (che sale insieme al
  prezzo), alla presa di profitto o quando la tendenza si gira. Le distanze dipendono dalla volatilità (ATR).
- Prudenza: al massimo l'1% del conto a rischio per operazione, il 20% su un solo titolo, 5 posizioni insieme;
  commissione simulata dello 0,1%; dopo una vendita, 6 ore di pausa su quel titolo.
"""
import asyncio
import json
import logging
import time

import httpx

from . import memoria

log = logging.getLogger("morgana.trading")

CAPITALE = 10_000.0
COMMISSIONE = 0.001
RISCHIO = 0.01
MASSIMO_TITOLO = 0.20
MASSIME_POSIZIONI = 5
PAUSA_DOPO_VENDITA = 6 * 3600
MINIMO_ORDINE = 50.0
OGNI = 300  # secondi tra un controllo e l'altro
UA = {"User-Agent": "Mozilla/5.0"}

# simbolo -> (nome a parole, fonte, codice presso la fonte)
TITOLI = {
    "BTC": ("Bitcoin", "binance", "BTCEUR"),
    "ETH": ("Ethereum", "binance", "ETHEUR"),
    "SOL": ("Solana", "binance", "SOLEUR"),
    "ENI.MI": ("Eni", "yahoo", "ENI.MI"),
    "ENEL.MI": ("Enel", "yahoo", "ENEL.MI"),
    "ISP.MI": ("Intesa Sanpaolo", "yahoo", "ISP.MI"),
    "UCG.MI": ("UniCredit", "yahoo", "UCG.MI"),
    "RACE.MI": ("Ferrari", "yahoo", "RACE.MI"),
    "VWCE.DE": ("ETF azionario mondiale", "yahoo", "VWCE.DE"),
}

_ultimi: dict[str, dict] = {}   # simbolo -> ultimo prezzo, tendenza, RSI, Borsa aperta...
_cambi: dict[str, tuple[float, float]] = {}  # valuta -> (euro per una unità, quando)
_lock = asyncio.Lock()
_pronto = False


# --- Conto virtuale (nel database di Morgana) ---------------------------------------------
def prepara():
    global _pronto
    if _pronto:
        return
    with memoria._lock:
        memoria._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS trading_posizioni (simbolo TEXT PRIMARY KEY, quantita REAL, prezzo_medio REAL,
                                                          stop REAL, obiettivo REAL, aperta REAL);
            CREATE TABLE IF NOT EXISTS trading_operazioni (id INTEGER PRIMARY KEY, ts REAL, simbolo TEXT, azione TEXT,
                                                           quantita REAL, prezzo REAL, commissione REAL, guadagno REAL,
                                                           motivo TEXT);
            CREATE TABLE IF NOT EXISTS trading_storico (ts REAL, valore REAL);
            """
        )
        memoria._conn.commit()
    _pronto = True
    if memoria.leggi("trading_liquidita") is None:
        azzera()


def azzera():
    """Ricomincia da capo: 10.000 € virtuali, nessuna posizione, storico vuoto."""
    for tabella in ("trading_posizioni", "trading_operazioni", "trading_storico"):
        memoria._esegui(f"DELETE FROM {tabella}")
    memoria.imposta("trading_liquidita", CAPITALE)
    memoria.imposta("trading_capitale", CAPITALE)
    memoria.imposta("trading_inizio", time.time())
    memoria.imposta("trading_attivo", "si")
    memoria._esegui("INSERT INTO trading_storico (ts, valore) VALUES (?, ?)", (time.time(), CAPITALE))


def attivo() -> bool:
    return memoria.leggi("trading_attivo", "si") == "si"


def imposta_attivo(si: bool):
    memoria.imposta("trading_attivo", "si" if si else "no")


def liquidita() -> float:
    return float(memoria.leggi("trading_liquidita", CAPITALE))


def posizioni() -> list[dict]:
    return [dict(r) for r in memoria._esegui("SELECT * FROM trading_posizioni ORDER BY aperta", tutti=True)]


def titoli() -> dict[str, tuple]:
    aggiunti = json.loads(memoria.leggi("trading_titoli", "{}"))
    return {**TITOLI, **{s: tuple(v) for s, v in aggiunti.items()}}


def lista() -> list[str]:
    salvata = memoria.leggi("trading_lista")
    return json.loads(salvata) if salvata else list(TITOLI)


def nome(simbolo: str) -> str:
    return titoli().get(simbolo, (simbolo,))[0]


def _prezzo(simbolo: str, riserva: float = 0.0) -> float:
    return _ultimi.get(simbolo, {}).get("prezzo") or riserva


def valore_totale() -> float:
    return liquidita() + sum(p["quantita"] * _prezzo(p["simbolo"], p["prezzo_medio"]) for p in posizioni())


# --- Parole e numeri all'italiana ---------------------------------------------------------
def euro(x: float) -> str:
    cifre = 2 if abs(x) < 1000 else 0
    testo = f"{x:,.{cifre}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{testo} €"


def _quantita(q: float) -> str:
    testo = f"{q:.6f}".rstrip("0").rstrip(".") if q < 100 else f"{q:.0f}"
    return testo.replace(".", ",")


def _percento(x: float) -> str:
    return f"{round(x, 1) or 0.0:+.1f}%".replace(".", ",")  # niente «-0,0%»


# --- Prezzi ---------------------------------------------------------------------------------
async def _cambio(c: httpx.AsyncClient, valuta: str) -> float:
    """Quanti euro vale una unità di `valuta` (es. 1 dollaro = 0,92 €)."""
    if valuta == "EUR":
        return 1.0
    if valuta in _cambi and time.time() - _cambi[valuta][1] < 3600:
        return _cambi[valuta][0]
    r = await c.get(f"https://query1.finance.yahoo.com/v8/finance/chart/EUR{valuta}=X",
                    params={"interval": "1d", "range": "5d"}, headers=UA)
    r.raise_for_status()
    per_un_euro = r.json()["chart"]["result"][0]["meta"]["regularMarketPrice"]
    _cambi[valuta] = (1 / per_un_euro, time.time())
    return _cambi[valuta][0]


async def candele(c: httpx.AsyncClient, simbolo: str) -> tuple[list[dict], dict]:
    """Candele di un'ora già concluse (le più recenti per ultime), in euro, e com'è il mercato adesso."""
    _, fonte, codice = titoli()[simbolo]
    adesso = time.time()
    if fonte == "binance":
        r = await c.get("https://api.binance.com/api/v3/klines", params={"symbol": codice, "interval": "1h", "limit": 120})
        r.raise_for_status()
        tutte = [{"t": k[0] / 1000, "o": float(k[1]), "h": float(k[2]), "l": float(k[3]), "c": float(k[4])}
                 for k in r.json()]
        mercato = {"aperto": True, "prezzo": tutte[-1]["c"]}
    else:
        r = await c.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{codice}",
                        params={"interval": "1h", "range": "1mo"}, headers=UA)
        r.raise_for_status()
        dati = r.json()["chart"]["result"][0]
        q, meta = dati["indicators"]["quote"][0], dati["meta"]
        tutte = [{"t": t, "o": o, "h": h, "l": l, "c": ch}
                 for t, o, h, l, ch in zip(dati.get("timestamp") or [], q["open"], q["high"], q["low"], q["close"])
                 if None not in (o, h, l, ch)]
        valuta, fattore = meta.get("currency") or "EUR", 1.0
        if valuta == "GBp":  # Londra: prezzi in pence
            valuta, fattore = "GBP", 0.01
        fattore *= await _cambio(c, valuta)
        tutte = [{k: (v * fattore if k != "t" else v) for k, v in x.items()} for x in tutte]
        periodo = (meta.get("currentTradingPeriod") or {}).get("regular") or {}
        mercato = {"aperto": periodo.get("start", 0) <= adesso <= periodo.get("end", 0),
                   "prezzo": (meta.get("regularMarketPrice") or tutte[-1]["c"]) * fattore}
    concluse = [x for x in tutte if x["t"] + 3600 <= adesso]  # l'ultima candela, ancora in corso, non conta
    return concluse, mercato


def _media(valori: list[float], n: int) -> float:
    return sum(valori[-n:]) / n


def _rsi(chiusure: list[float], n: int = 14) -> float:
    salite = sum(max(b - a, 0) for a, b in zip(chiusure[-n - 1:-1], chiusure[-n:]))
    scese = sum(max(a - b, 0) for a, b in zip(chiusure[-n - 1:-1], chiusure[-n:]))
    return 100.0 if scese == 0 else 100 - 100 / (1 + salite / scese)


def _atr(c: list[dict], n: int = 14) -> float:
    return sum(max(x["h"] - x["l"], abs(x["h"] - p["c"]), abs(x["l"] - p["c"])) for p, x in zip(c[-n - 1:-1], c[-n:])) / n


def analizza(c: list[dict]) -> dict | None:
    chiuse = [x["c"] for x in c]
    if len(chiuse) < 55:
        return None
    m20, m50 = _media(chiuse, 20), _media(chiuse, 50)
    tendenza = "rialzo" if m20 > m50 * 1.001 else "ribasso" if m20 < m50 * 0.999 else "laterale"
    return {"m20": m20, "m50": m50, "rsi": _rsi(chiuse), "atr": _atr(c), "chiusura": chiuse[-1], "tendenza": tendenza}


# --- Operazioni -------------------------------------------------------------------------------
def _registra(simbolo, azione, quantita, prezzo, commissione, guadagno, motivo) -> dict:
    op = {"ts": time.time(), "simbolo": simbolo, "azione": azione, "quantita": quantita, "prezzo": prezzo,
          "commissione": commissione, "guadagno": guadagno, "motivo": motivo}
    memoria._esegui("INSERT INTO trading_operazioni (ts, simbolo, azione, quantita, prezzo, commissione, guadagno, "
                    "motivo) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", tuple(op.values()))
    log.info("Trading simulato: %s %s %s a %s (%s)", azione, _quantita(quantita), simbolo, euro(prezzo), motivo)
    return op


def _compra(simbolo: str, prezzo: float, importo: float, stop: float, obiettivo: float, motivo: str) -> dict | None:
    crypto = titoli()[simbolo][1] == "binance"
    quantita = importo / prezzo if crypto else float(int(importo / prezzo))  # le azioni si comprano intere
    spesa = quantita * prezzo
    commissione = spesa * COMMISSIONE
    if quantita <= 0 or spesa < MINIMO_ORDINE or spesa + commissione > liquidita():
        return None
    gia = next((p for p in posizioni() if p["simbolo"] == simbolo), None)
    if gia:
        totale = gia["quantita"] + quantita
        medio = (gia["quantita"] * gia["prezzo_medio"] + spesa) / totale
        memoria._esegui("UPDATE trading_posizioni SET quantita = ?, prezzo_medio = ?, stop = ?, obiettivo = ? "
                        "WHERE simbolo = ?", (totale, medio, stop, obiettivo, simbolo))
    else:
        memoria._esegui("INSERT INTO trading_posizioni VALUES (?, ?, ?, ?, ?, ?)",
                        (simbolo, quantita, prezzo, stop, obiettivo, time.time()))
    memoria.imposta("trading_liquidita", liquidita() - spesa - commissione)
    return _registra(simbolo, "compra", quantita, prezzo, commissione, 0.0, motivo)


def _vendi(simbolo: str, prezzo: float, motivo: str) -> dict | None:
    p = next((p for p in posizioni() if p["simbolo"] == simbolo), None)
    if not p:
        return None
    incasso = p["quantita"] * prezzo
    commissione = incasso * COMMISSIONE
    guadagno = incasso - commissione - p["quantita"] * p["prezzo_medio"] * (1 + COMMISSIONE)
    memoria._esegui("DELETE FROM trading_posizioni WHERE simbolo = ?", (simbolo,))
    memoria.imposta("trading_liquidita", liquidita() + incasso - commissione)
    return _registra(simbolo, "vendi", p["quantita"], prezzo, commissione, guadagno, motivo)


def _venduto_da_poco(simbolo: str) -> bool:
    riga = memoria._esegui("SELECT MAX(ts) AS ts FROM trading_operazioni WHERE simbolo = ? AND azione = 'vendi'",
                           (simbolo,), uno=True)
    return bool(riga and riga["ts"] and time.time() - riga["ts"] < PAUSA_DOPO_VENDITA)


def descrivi(op: dict) -> str:
    chi, q = nome(op["simbolo"]), _quantita(op["quantita"])
    if op["azione"] == "compra":
        return f"Ho comprato {q} {chi} a {euro(op['prezzo'])} ({euro(op['quantita'] * op['prezzo'])}): {op['motivo']}."
    base = op["quantita"] * op["prezzo"] - op["guadagno"]
    return (f"Ho venduto {q} {chi} a {euro(op['prezzo'])}: {op['motivo']}, "
            f"{'+' if op['guadagno'] >= 0 else ''}{euro(op['guadagno'])} ({_percento(op['guadagno'] / base * 100)}).")


async def _decidi(simbolo: str, c: list[dict], mercato: dict) -> dict | None:
    """La strategia: una sola decisione per titolo a ogni controllo."""
    a = analizza(c)
    prezzo = mercato["prezzo"]
    _ultimi[simbolo] = {"prezzo": prezzo, "aperto": mercato["aperto"], "aggiornato": time.time(),
                        **({"tendenza": a["tendenza"], "rsi": round(a["rsi"])} if a else {})}
    if not a or not mercato["aperto"] or not attivo():
        return None
    p = next((p for p in posizioni() if p["simbolo"] == simbolo), None)
    if p:
        if prezzo <= p["stop"]:
            return _vendi(simbolo, prezzo, "è scattato lo stop loss")
        if prezzo >= p["obiettivo"]:
            return _vendi(simbolo, prezzo, "obiettivo raggiunto, presa di profitto")
        if a["tendenza"] == "ribasso":
            return _vendi(simbolo, prezzo, "la tendenza si è girata al ribasso")
        nuovo_stop = prezzo - 2 * a["atr"]
        if nuovo_stop > p["stop"]:  # lo stop sale con il prezzo: il guadagno fatto resta protetto
            memoria._esegui("UPDATE trading_posizioni SET stop = ? WHERE simbolo = ?", (nuovo_stop, simbolo))
        return None
    if (a["tendenza"] != "rialzo" or not 50 <= a["rsi"] <= 70 or prezzo <= a["m20"]
            or len(posizioni()) >= MASSIME_POSIZIONI or _venduto_da_poco(simbolo)):
        return None
    totale = valore_totale()
    distanza = 2 * a["atr"]
    importo = min(totale * RISCHIO / distanza * prezzo, totale * MASSIMO_TITOLO, liquidita() / (1 + COMMISSIONE))
    motivo = f"tendenza al rialzo, RSI {a['rsi']:.0f}; stop a {euro(prezzo - distanza)}"
    return _compra(simbolo, prezzo, importo, prezzo - distanza, prezzo + 4 * a["atr"], motivo)


async def controlla() -> list[dict]:
    """Un giro: prezzi di tutti i titoli seguiti (insieme), decisioni, valore del conto nello storico."""
    prepara()
    simboli = [s for s in lista() if s in titoli()]
    simboli += [p["simbolo"] for p in posizioni() if p["simbolo"] not in simboli]  # anche quelli tolti dalla lista
    async with httpx.AsyncClient(timeout=15) as c:
        risultati = await asyncio.gather(*(candele(c, s) for s in simboli), return_exceptions=True)
    operazioni = []
    async with _lock:
        for simbolo, esito in zip(simboli, risultati):
            if isinstance(esito, Exception):
                log.debug("Prezzi di %s non disponibili: %s", simbolo, esito)
                continue
            op = await _decidi(simbolo, *esito)
            if op:
                operazioni.append(op)
        adesso = time.time()
        memoria._esegui("INSERT INTO trading_storico (ts, valore) VALUES (?, ?)", (adesso, valore_totale()))
        memoria._esegui("DELETE FROM trading_storico WHERE ts < ?", (adesso - 90 * 86400,))
    return operazioni


async def ciclo(notifica):
    """In sottofondo: ogni 5 minuti un controllo; ogni operazione compare nella chat (senza parlare)."""
    await asyncio.sleep(20)  # prima lascia partire tutto il resto
    prepara()
    while True:
        try:
            for op in await controlla():
                await notifica("📈 Trading simulato: " + descrivi(op), "trading", parla=False, mostra=False)
        except Exception as e:
            log.warning("Trading: controllo non riuscito: %s", e)
        await asyncio.sleep(OGNI)


# --- Comandi (dallo strumento del cervello, dai comandi rapidi e dal pannello) ------------------
async def trova_titolo(testo: str) -> str | None:
    """«Bitcoin», «btc», «Ferrari», «ENI.MI», «Apple», «Dogecoin»... -> simbolo (aggiungendolo se nuovo)."""
    cerca = (testo or "").strip()
    if not cerca:
        return None
    for simbolo, (chi, _, codice) in titoli().items():
        if cerca.lower() in (simbolo.lower(), chi.lower(), codice.lower(), simbolo.split(".")[0].lower()):
            return simbolo
    async with httpx.AsyncClient(timeout=10) as c:
        corta = cerca.upper().replace(" ", "")
        if len(corta) <= 6:  # criptovaluta? (DOGE, XRP, ADA...)
            r = await c.get("https://api.binance.com/api/v3/ticker/price", params={"symbol": corta + "EUR"})
            if r.status_code == 200:
                return _aggiungi_titolo(corta, corta, "binance", corta + "EUR")
        r = await c.get("https://query2.finance.yahoo.com/v1/finance/search",
                        params={"q": cerca, "quotesCount": 6, "newsCount": 0}, headers=UA)
        quote = [q for q in (r.json().get("quotes") or []) if q.get("quoteType") in ("EQUITY", "ETF", "CRYPTOCURRENCY")]
        if not quote:
            return None
        if quote[0].get("quoteType") == "CRYPTOCURRENCY":
            base = quote[0]["symbol"].split("-")[0]
            r = await c.get("https://api.binance.com/api/v3/ticker/price", params={"symbol": base + "EUR"})
            if r.status_code == 200:
                return _aggiungi_titolo(base, quote[0].get("shortname") or base, "binance", base + "EUR")
            return None
        # meglio la Borsa di Milano o un listino in euro, se c'è
        q = next((q for q in quote if q["symbol"].endswith(".MI")), quote[0])
        chi = (q.get("shortname") or q.get("longname") or q["symbol"]).title()
        return _aggiungi_titolo(q["symbol"], chi, "yahoo", q["symbol"])


def _aggiungi_titolo(simbolo: str, chi: str, fonte: str, codice: str) -> str:
    aggiunti = json.loads(memoria.leggi("trading_titoli", "{}"))
    if simbolo not in TITOLI:
        aggiunti[simbolo] = [chi, fonte, codice]
        memoria.imposta("trading_titoli", json.dumps(aggiunti))
    return simbolo


def segui(simbolo: str):
    attuale = lista()
    if simbolo not in attuale:
        memoria.imposta("trading_lista", json.dumps(attuale + [simbolo]))


async def smetti_di_seguire(simbolo: str) -> dict | None:
    memoria.imposta("trading_lista", json.dumps([s for s in lista() if s != simbolo]))
    async with _lock:
        if any(p["simbolo"] == simbolo for p in posizioni()) and _prezzo(simbolo):
            return _vendi(simbolo, _prezzo(simbolo), "l'hai tolto dalla lista")
    return None


async def compra_a_mano(simbolo: str, importo: float) -> str:
    async with httpx.AsyncClient(timeout=15) as c:
        c_ore, mercato = await candele(c, simbolo)
    if not mercato["aperto"]:
        return f"La Borsa di {nome(simbolo)} adesso è chiusa: riprova quando riapre."
    a, prezzo = analizza(c_ore), mercato["prezzo"]
    distanza = 2 * a["atr"] if a else prezzo * 0.05
    async with _lock:
        op = _compra(simbolo, prezzo, min(importo, liquidita() / (1 + COMMISSIONE)), prezzo - distanza,
                     prezzo + (4 * a["atr"] if a else prezzo * 0.1), "su tua richiesta")
    segui(simbolo)
    return descrivi(op) if op else f"Non riesco: servono almeno {euro(MINIMO_ORDINE)} e liquidità sufficiente."


async def vendi_a_mano(simbolo: str) -> str:
    if not any(p["simbolo"] == simbolo for p in posizioni()):
        return f"Non ho {nome(simbolo)} nel conto."
    async with httpx.AsyncClient(timeout=15) as c:
        _, mercato = await candele(c, simbolo)
    if not mercato["aperto"]:
        return f"La Borsa di {nome(simbolo)} adesso è chiusa: riprova quando riapre."
    async with _lock:
        return descrivi(_vendi(simbolo, mercato["prezzo"], "su tua richiesta"))


def riepilogo() -> str:
    prepara()
    capitale = float(memoria.leggi("trading_capitale", CAPITALE))
    valore = valore_totale()
    parti = [f"Conto virtuale: {euro(valore)}, {_percento((valore / capitale - 1) * 100)} da quando ho iniziato"
             f"{'' if attivo() else ' (trading in pausa)'}."]
    pos = posizioni()
    if pos:
        dettagli = [f"{nome(p['simbolo'])} {_percento((_prezzo(p['simbolo'], p['prezzo_medio']) / p['prezzo_medio'] - 1) * 100)}"
                    for p in pos]
        parti.append("Posizioni aperte: " + ", ".join(dettagli) + f". Liquidità {euro(liquidita())}.")
    else:
        parti.append("Nessuna posizione aperta: aspetto un buon segnale.")
    oggi = memoria._esegui("SELECT COUNT(*) AS n, SUM(azione = 'vendi') AS vendite, COALESCE(SUM(guadagno), 0) AS g "
                           "FROM trading_operazioni WHERE ts > ?", (time.time() - 86400,), uno=True)
    if oggi and oggi["n"]:
        frase = f"Nelle ultime 24 ore {'una operazione' if oggi['n'] == 1 else str(oggi['n']) + ' operazioni'}"
        if oggi["vendite"]:
            frase += f", vendite chiuse a {'+' if oggi['g'] >= 0 else ''}{euro(oggi['g'])}"
        parti.append(frase + ".")
    return " ".join(parti)


def stato() -> dict:
    """Tutto per il pannello Trading dell'interfaccia."""
    prepara()
    capitale = float(memoria.leggi("trading_capitale", CAPITALE))
    righe = []
    for p in posizioni():
        prezzo = _prezzo(p["simbolo"], p["prezzo_medio"])
        righe.append({**p, "nome": nome(p["simbolo"]), "prezzo": prezzo, "valore": p["quantita"] * prezzo,
                      "guadagno": (prezzo / p["prezzo_medio"] - 1) * 100})
    valore = liquidita() + sum(r["valore"] for r in righe)
    operazioni = [{**dict(r), "nome": nome(r["simbolo"])} for r in
                  memoria._esegui("SELECT * FROM trading_operazioni ORDER BY ts DESC LIMIT 30", tutti=True)]
    storico = [tuple(r) for r in memoria._esegui("SELECT ts, valore FROM trading_storico ORDER BY ts", tutti=True)]
    passo = max(1, len(storico) // 300)
    storico = storico[::passo] + ([storico[-1]] if storico and (len(storico) - 1) % passo else [])
    seguiti = [{"simbolo": s, "nome": nome(s), **_ultimi.get(s, {})} for s in lista() if s in titoli()]
    return {"attivo": attivo(), "capitale": capitale, "valore": valore, "liquidita": liquidita(),
            "rendimento": (valore / capitale - 1) * 100, "posizioni": righe, "operazioni": operazioni,
            "storico": storico, "lista": seguiti, "inizio": float(memoria.leggi("trading_inizio", time.time()))}
