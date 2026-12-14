"""La casa: luci, serrande e tapparelle, prese.

L'utente non ha ancora dispositivi: la scelta consigliata sono i moduli **Shelly** (si mettono dietro gli interruttori e
i pulsanti delle tapparelle che ci sono già): si comandano dentro casa, dal Wi-Fi, senza app, senza account e senza
abbonamenti, e funzionano anche se internet cade. Vanno bene anche quelli con **Tasmota**. Per provare tutto da subito
ci sono i dispositivi **di prova** (finti: si accendono e si spengono solo qui, nel pannello 🏠 Casa).

Ogni dispositivo: {"id", "nome", "stanza", "tipo": luce|serranda|presa, "driver": shelly|tasmota|prova,
"indirizzo": IP (non per «prova»), "canale": 0, "gen": 1|2 (Shelly)}. Stanno nella memoria («domotica»).
Chi può comandarli lo decidono i permessi (luci, serrande, prese: vedi permessi.py).
"""
import asyncio
import ipaddress
import json
import logging
import re
import socket
import time
import unicodedata
import uuid

import httpx

from . import memoria

log = logging.getLogger("morgana.domotica")

TIPI = {"luce": "💡", "serranda": "🪟", "presa": "🔌"}
CATEGORIA = {"luce": "luci", "serranda": "serrande", "presa": "prese"}
# come si chiamano a voce (prima la parola giusta)
SINONIMI = {
    "luce": r"luc[ei]|lampad\w*|lampadari\w*|faretti|faretto|led|plafonier\w*|abat jour|piantan\w*",
    "serranda": r"serrand\w*|tapparell\w*|persian\w*|avvolgibil\w*|tend\w* da sole|tend\w*|scur\w*|imposte?",
    "presa": r"pres[ae]|ciabatt\w*|stufett\w*|stufa|ventilator\w*|condizionator\w*|deumidificator\w*|"
             r"macchin\w* del caff\w*|bollitor\w*|caricator\w*",
}
_prova: dict[str, dict] = {}  # lo stato dei dispositivi di prova (acceso, posizione)


# --- L'elenco -------------------------------------------------------------------------------------------------------
def dispositivi() -> list[dict]:
    try:
        d = json.loads(memoria.leggi("domotica") or "[]")
        return d if isinstance(d, list) else []
    except ValueError:
        return []


def _salva(elenco: list[dict]):
    memoria.imposta("domotica", json.dumps(elenco, ensure_ascii=False))


def aggiungi(nome: str, stanza: str, tipo: str, driver: str = "prova", indirizzo: str = "", canale: int = 0,
             gen: int = 2) -> dict:
    if tipo not in TIPI:
        raise ValueError("tipo sconosciuto: luce, serranda o presa")
    if driver not in ("shelly", "tasmota", "prova"):
        raise ValueError("driver sconosciuto")
    if driver != "prova":
        try:  # solo indirizzi della rete di casa: mai un indirizzo su internet
            ip = ipaddress.ip_address(indirizzo.strip())
        except ValueError as e:
            raise ValueError("indirizzo non valido (es. 192.168.1.50)") from e
        if not ip.is_private:
            raise ValueError("l'indirizzo deve essere della rete di casa (es. 192.168.1.50)")
    nuovo = {"id": uuid.uuid4().hex[:8], "nome": (nome or "").strip()[:40] or f"{tipo.capitalize()}",
             "stanza": (stanza or "").strip()[:30], "tipo": tipo, "driver": driver, "indirizzo": indirizzo.strip(),
             "canale": int(canale or 0), "gen": int(gen or 2)}
    elenco = dispositivi()
    elenco.append(nuovo)
    _salva(elenco)
    return nuovo


def modifica(ident: str, **cambi) -> dict | None:
    elenco = dispositivi()
    for d in elenco:
        if d["id"] == ident:
            for k in ("nome", "stanza", "tipo"):
                if cambi.get(k) is not None and (k != "tipo" or cambi[k] in TIPI):
                    d[k] = str(cambi[k]).strip()[:40]
            _salva(elenco)
            return d
    return None


def togli(ident: str) -> bool:
    elenco = dispositivi()
    nuovi = [d for d in elenco if d["id"] != ident]
    _salva(nuovi)
    _prova.pop(ident, None)
    return len(nuovi) < len(elenco)


def aggiungi_prova() -> list[dict]:
    """Una casa di prova, per provare a voce e dal pannello prima di comprare i dispositivi veri."""
    esistenti = {(d["nome"], d["stanza"]) for d in dispositivi()}
    fatti = []
    for nome, stanza, tipo in (("Luce", "soggiorno", "luce"), ("Luce", "cucina", "luce"), ("Luce", "camera", "luce"),
                               ("Tapparella", "soggiorno", "serranda"), ("Tapparella", "camera", "serranda"),
                               ("Macchina del caffè", "cucina", "presa")):
        if (nome, stanza) not in esistenti:
            fatti.append(aggiungi(nome, stanza, tipo, "prova"))
    return fatti


# --- Parlare con i dispositivi ----------------------------------------------------------------------------------------
async def _get(url: str, timeout: float = 2.5) -> dict:
    async with httpx.AsyncClient(timeout=timeout) as c:
        r = await c.get(url)
        r.raise_for_status()
        return r.json()


async def stato(d: dict) -> dict:
    """{"raggiungibile", "acceso" (luci e prese), "posizione" 0-100 (serrande; 100 = aperta), "movimento"}."""
    try:
        if d["driver"] == "prova":
            s = _prova.setdefault(d["id"], {"acceso": False, "posizione": 100})
            return {"raggiungibile": True, "acceso": s["acceso"], "posizione": s["posizione"], "movimento": ""}
        base, c = f"http://{d['indirizzo']}", d.get("canale", 0)
        if d["driver"] == "shelly" and d.get("gen", 2) >= 2:
            if d["tipo"] == "serranda":
                s = await _get(f"{base}/rpc/Cover.GetStatus?id={c}")
                return {"raggiungibile": True, "posizione": s.get("current_pos"), "movimento": s.get("state", "")}
            s = await _get(f"{base}/rpc/Switch.GetStatus?id={c}")
            return {"raggiungibile": True, "acceso": bool(s.get("output"))}
        if d["driver"] == "shelly":
            if d["tipo"] == "serranda":
                s = await _get(f"{base}/roller/{c}")
                return {"raggiungibile": True, "posizione": s.get("current_pos"), "movimento": s.get("state", "")}
            s = await _get(f"{base}/relay/{c}")
            return {"raggiungibile": True, "acceso": bool(s.get("ison"))}
        # tasmota
        if d["tipo"] == "serranda":
            s = await _get(f"{base}/cm?cmnd=ShutterPosition{c + 1}")
            pos = next((v.get("Position") for k, v in s.items() if k.startswith("Shutter") and isinstance(v, dict)), None)
            return {"raggiungibile": True, "posizione": pos}
        s = await _get(f"{base}/cm?cmnd=Power{c + 1 if c else ''}")
        return {"raggiungibile": True, "acceso": str(next(iter(s.values()), "")).upper() == "ON"}
    except Exception as e:  # noqa: BLE001
        log.info("Dispositivo %s non raggiungibile: %s", d.get("nome"), e)
        return {"raggiungibile": False}


async def comanda(d: dict, azione: str, valore: int | None = None) -> bool:
    """azione: accendi, spegni, alterna (luci e prese); apri, chiudi, ferma, posizione (serrande, valore 0-100)."""
    c = d.get("canale", 0)
    if d["driver"] == "prova":
        s = _prova.setdefault(d["id"], {"acceso": False, "posizione": 100})
        if azione in ("accendi", "spegni", "alterna"):
            s["acceso"] = (not s["acceso"]) if azione == "alterna" else azione == "accendi"
        elif azione in ("apri", "chiudi", "posizione"):
            s["posizione"] = 100 if azione == "apri" else 0 if azione == "chiudi" else max(0, min(100, int(valore or 0)))
        return True
    base = f"http://{d['indirizzo']}"
    if d["driver"] == "shelly" and d.get("gen", 2) >= 2:
        if d["tipo"] == "serranda":
            url = {"apri": f"Cover.Open?id={c}", "chiudi": f"Cover.Close?id={c}", "ferma": f"Cover.Stop?id={c}",
                   "posizione": f"Cover.GoToPosition?id={c}&pos={max(0, min(100, int(valore or 0)))}"}[azione]
        else:
            url = {"accendi": f"Switch.Set?id={c}&on=true", "spegni": f"Switch.Set?id={c}&on=false",
                   "alterna": f"Switch.Toggle?id={c}"}[azione]
        await _get(f"{base}/rpc/{url}")
        return True
    if d["driver"] == "shelly":
        if d["tipo"] == "serranda":
            url = {"apri": f"roller/{c}?go=open", "chiudi": f"roller/{c}?go=close", "ferma": f"roller/{c}?go=stop",
                   "posizione": f"roller/{c}?go=to_pos&roller_pos={max(0, min(100, int(valore or 0)))}"}[azione]
        else:
            url = {"accendi": f"relay/{c}?turn=on", "spegni": f"relay/{c}?turn=off",
                   "alterna": f"relay/{c}?turn=toggle"}[azione]
        await _get(f"{base}/{url}")
        return True
    n = c + 1
    if d["tipo"] == "serranda":
        cmd = {"apri": f"ShutterOpen{n}", "chiudi": f"ShutterClose{n}", "ferma": f"ShutterStop{n}",
               "posizione": f"ShutterPosition{n}%20{max(0, min(100, int(valore or 0)))}"}[azione]
    else:
        cmd = {"accendi": f"Power{n}%20On", "spegni": f"Power{n}%20Off", "alterna": f"Power{n}%20Toggle"}[azione]
    await _get(f"{base}/cm?cmnd={cmd}")
    return True


async def elenco_con_stato() -> list[dict]:
    elenco = dispositivi()
    stati = await asyncio.gather(*(stato(d) for d in elenco))
    return [{**d, **s, "icona": TIPI.get(d["tipo"], "🏠")} for d, s in zip(elenco, stati)]


# --- Trovare i dispositivi nella rete di casa (solo quando l'utente lo chiede) -----------------------------------------
def _rete_di_casa() -> ipaddress.IPv4Network | None:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))  # nessun pacchetto parte: serve solo a sapere l'indirizzo del PC
            ip = s.getsockname()[0]
        rete = ipaddress.ip_network(f"{ip}/24", strict=False)
        return rete if rete.is_private else None
    except OSError:
        return None


async def cerca_in_rete() -> list[dict]:
    """Shelly e Tasmota nella rete di casa (gli indirizzi da .1 a .254 del PC): quelli già aggiunti si saltano."""
    rete = _rete_di_casa()
    if not rete:
        return []
    gia = {d.get("indirizzo") for d in dispositivi()}
    limite = asyncio.Semaphore(48)
    trovati = []

    async def prova(ip: str):
        if ip in gia:
            return
        async with limite, httpx.AsyncClient(timeout=0.9) as c:
            try:
                r = await c.get(f"http://{ip}/shelly")
                info = r.json() if r.status_code == 200 else None
            except Exception:  # noqa: BLE001
                return  # nessuno risponde a questo indirizzo
            if info and ("gen" in info or "type" in info or "mac" in info):
                gen = int(info.get("gen") or 1)
                modello = info.get("model") or info.get("type") or "Shelly"
                tipo, canali = "luce", 1
                try:
                    if gen >= 2:
                        s = (await c.get(f"http://{ip}/rpc/Shelly.GetStatus", timeout=2)).json()
                        coperture = [k for k in s if k.startswith("cover:")]
                        interruttori = [k for k in s if k.startswith("switch:")]
                        tipo, canali = ("serranda", len(coperture)) if coperture else ("luce", max(1, len(interruttori)))
                    else:
                        s = (await c.get(f"http://{ip}/settings", timeout=2)).json()
                        tipo = "serranda" if s.get("mode") == "roller" else "luce"
                        canali = max(1, len(s.get("rollers" if tipo == "serranda" else "relays") or [1]))
                except Exception:  # noqa: BLE001
                    pass
                for k in range(canali):
                    trovati.append({"driver": "shelly", "indirizzo": ip, "gen": gen, "canale": k, "tipo": tipo,
                                    "modello": f"{modello}" + (f" (canale {k + 1})" if canali > 1 else "")})
                return
            try:
                s = (await c.get(f"http://{ip}/cm?cmnd=Status%200")).json()
            except Exception:  # noqa: BLE001
                return
            if isinstance(s, dict) and "Status" in s:
                trovati.append({"driver": "tasmota", "indirizzo": ip, "canale": 0, "tipo": "presa",
                                "modello": s["Status"].get("DeviceName") or "Tasmota"})

    inizio = time.time()
    await asyncio.gather(*(prova(str(h)) for h in rete.hosts()))
    log.info("Ricerca dei dispositivi di casa in %s: %d trovati in %.1f s", rete, len(trovati), time.time() - inizio)
    return trovati


# --- Capire di quali dispositivi si parla ------------------------------------------------------------------------------
def _semplice(t: str) -> str:
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9%]+", " ", t).strip()


def _plurale(testo: str) -> bool:
    return bool(re.search(r"\b(luci|tapparelle|serrande|persiane|prese|lampade|tende|avvolgibili|faretti|ciabatte|"
                          r"tutt[ei]|dappertutto|ovunque|casa)\b", _semplice(testo)))


def tipo_da_parole(testo: str) -> str | None:
    t = _semplice(testo)
    for tipo, parole in SINONIMI.items():
        if re.search(rf"\b({parole})\b", t):
            return tipo
    return None


def trova(dispositivo: str = "", stanza: str = "", tipo: str = "", tutti: bool = False) -> list[dict]:
    """I dispositivi di cui si parla: per nome, per stanza, per tipo («tutte le luci», «la tapparella della camera»)."""
    elenco = dispositivi()
    tipo = tipo if tipo in TIPI else (tipo_da_parole(dispositivo) or tipo_da_parole(tipo) or "")
    nome_s, stanza_s = _semplice(dispositivo), _semplice(stanza)
    scelti = elenco
    if tipo:
        scelti = [d for d in scelti if d["tipo"] == tipo]
    if stanza_s:
        scelti = [d for d in scelti if stanza_s in _semplice(d["stanza"]) or _semplice(d["stanza"]) in stanza_s
                  or stanza_s in _semplice(d["nome"])]
    if nome_s and not tutti:
        # il nome preciso (es. «macchina del caffè», «lampada del divano»), altrimenti la stanza scritta nel nome
        esatti = [d for d in scelti if _semplice(d["nome"]) in nome_s or nome_s in _semplice(d["nome"])
                  or (d["stanza"] and _semplice(d["stanza"]) in nome_s)]
        if esatti:
            scelti = esatti
    return scelti


def categoria_per(a: dict) -> str | None:
    """Il permesso che serve (luci, serrande, prese) per questa richiesta; None per guardare lo stato."""
    if (a.get("azione") or "") in ("stato", "elenca", ""):
        return None
    scelti = trova(a.get("dispositivo") or "", a.get("stanza") or "", a.get("tipo") or "", bool(a.get("tutti")))
    tipi = {d["tipo"] for d in scelti} or ({a.get("tipo")} if a.get("tipo") in TIPI else set())
    if not tipi:
        tipo = tipo_da_parole(a.get("dispositivo") or "")
        tipi = {tipo} if tipo else {"presa"}
    # più tipi insieme: serve il permesso più «forte» (le serrande prima delle prese, le prese prima delle luci)
    for t in ("serranda", "presa", "luce"):
        if t in tipi:
            return CATEGORIA[t]
    return "prese"


AZIONI_PER_TIPO = {"luce": ("accendi", "spegni", "alterna"), "presa": ("accendi", "spegni", "alterna"),
                   "serranda": ("apri", "chiudi", "ferma", "posizione")}


async def esegui(azione: str, dispositivo: str = "", stanza: str = "", tipo: str = "", tutti: bool = False,
                 valore: int | None = None) -> str:
    """Per lo strumento «casa» e i comandi a voce: fa la cosa e lo dice in una frase."""
    if not dispositivi():
        return ("NON FATTO: in casa non ci sono ancora dispositivi collegati a Morgana. Spiegagli che può aggiungerli dal "
                "pannello 🏠 Casa (anche quelli di prova, per provare subito) e che consiglio i moduli Shelly.")
    if azione == "elenca":
        righe = [f"{TIPI[d['tipo']]} {d['nome']}{' (' + d['stanza'] + ')' if d['stanza'] else ''}" for d in dispositivi()]
        return "Dispositivi di casa: " + "; ".join(righe)
    scelti = trova(dispositivo, stanza, tipo, tutti)
    if not scelti:
        nomi = ", ".join(f"{d['nome']} {d['stanza']}".strip() for d in dispositivi())
        return f"NON FATTO: non trovo quel dispositivo. Quelli che ci sono: {nomi}. Chiedi quale intende."
    if azione == "stato":
        stati = await asyncio.gather(*(stato(d) for d in scelti))
        parti = []
        for d, s in zip(scelti, stati):
            nome = f"{d['nome']} {d['stanza']}".strip()
            if not s.get("raggiungibile"):
                parti.append(f"{nome}: non risponde")
            elif d["tipo"] == "serranda":
                pos = s.get("posizione")
                parti.append(f"{nome}: " + ("aperta" if pos == 100 else "chiusa" if pos == 0 else f"aperta al {pos}%"
                                             if pos is not None else "posizione sconosciuta"))
            else:
                parti.append(f"{nome}: {'accesa' if s.get('acceso') else 'spenta'}")
        return "; ".join(parti) + "."
    # «alza/abbassa» la luce non ha senso: le azioni valgono solo per i dispositivi del tipo giusto
    validi = [d for d in scelti if azione in AZIONI_PER_TIPO[d["tipo"]]]
    if not validi:
        return f"NON FATTO: «{azione}» non si può fare con {', '.join(d['nome'] for d in scelti)}."
    # «la luce» con tre luci in casa: quale? («le luci», «tutte», «la luce del soggiorno» invece sono chiare)
    if len(validi) > 1 and not tutti and not stanza and not _plurale(dispositivo) \
            and not any(d["stanza"] and _semplice(d["stanza"]) in _semplice(dispositivo) for d in validi):
        nomi = ", ".join(f"{d['nome']} {d['stanza']}".strip() for d in validi)
        return f"NON FATTO: ce n'è più di uno ({nomi}): chiedi quale, oppure se li vuole tutti."
    esiti = await asyncio.gather(*(comanda(d, azione, valore) for d in validi), return_exceptions=True)
    fatti = [d for d, e in zip(validi, esiti) if e is True]
    falliti = [d for d, e in zip(validi, esiti) if e is not True]
    for d, e in zip(validi, esiti):
        if e is not True:
            log.warning("Comando %s a %s non riuscito: %s", azione, d["nome"], e)
    verbo = {"accendi": "acceso", "spegni": "spento", "alterna": "cambiato", "apri": "aperto", "chiudi": "chiuso",
             "ferma": "fermato", "posizione": f"messo al {valore}%"}[azione]
    testo = ""
    if fatti:
        nomi = ", ".join(f"{d['nome']} {d['stanza']}".strip() for d in fatti)
        testo = f"Fatto: {verbo} {nomi}."
    if falliti:
        testo += f" Non rispondono: {', '.join(d['nome'] for d in falliti)} (spenti o fuori dal Wi-Fi?)."
    return testo.strip()
