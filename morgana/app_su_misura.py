"""L'app del telefono su misura: Morgana ci aggiunge da sola quello che serve davvero a chi la usa.

Due cose, che arrivano nell'app senza reinstallarla:
- i tasti: un tocco che le manda una domanda o una richiesta che l'utente le fa spesso («che turno ho domani?»);
- le schede: piccole funzioni da usare con le dita, anche senza internet (un calcolo, un conteggio, un elenco suo).
Le schede nascono come le migliorie della finestra (vedi migliorie.py): scritte, provate davvero in un browser nascosto grande
come un telefono, rilette, e chiuse in un recinto senza internet e senza i dati di Morgana.

Cosa aggiungere lo decide guardando cosa le si chiede dal telefono, il lavoro e le passioni dell'utente. Prima di farlo chiede
(anche sul telefono, con i pulsanti), a meno che l'utente non le abbia detto di fare da sola. Quello che resta inutilizzato
propone di toglierlo. Il telefono tiene una copia di tutto, così funziona anche a PC spento, e quello che cambia lì torna qui.
"""
import asyncio
import hashlib
import json
import logging
import re
import time
from datetime import datetime

from . import config, crescita, limiti, llm, memoria, migliorie, ricordi
from .migliorie import Problema

log = logging.getLogger("morgana.app_su_misura")
GIORNO = 86400
VOLTE, GIORNI_DIVERSI = 4, 3  # quante volte (e in quanti giorni) deve chiedere una cosa perché valga un tasto
PROPOSTE_OGNI, FORZA_MINIMA = 2 * GIORNO, 7
INUTILIZZATA_DOPO = 45 * GIORNO
MODI = ("chiedi", "si", "no")
# risposte, saluti e cose da non mettere mai su un tasto (mandano, comprano o cancellano: lì si parla)
_NIENTE_TASTO = re.compile(
    r"^(?:s[iì]|no|ok(?:ay)?|va bene|grazie|ciao|basta|stop|annulla|riprova|procedi|aspetta|perfetto|bene|buon\w+|approva|rifiuta)\b.{0,16}$|"
    r"\b(?:cancell|elimin|scrivi a|scrivigli|manda|invia|rispondi a|paga|compra|ordina|bonific|password|codice|pin)\w*", re.I)
# quello che nell'app è già a un tocco
_GIA_NELL_APP = re.compile(
    r"\b(?:meteo|che tempo fa|notizie|torcia|parchegg\w*|che ore sono|che giorno e|cosa sai di me|chi mi ha scritto|ricordami|promemoria|timer|sveglia|buongiorno|"
    r"(?:cosa|cos) ho (?:in programma|da fare|domani|oggi)|(?:i miei )?impegni|aggiorna\w*)\b", re.I)
_VUOTE = set("che chi cosa cose come quando dove quale quali per con una uno gli del della dei delle dal dalla nel nella sul sulla mio mia miei mie sono hai mi ti ci "
             "dimmi dirmi dici dice fammi puoi potresti vorrei voglio morgana favore adesso ora poi anche".split())
_ICONE = ((r"luc[ei]|lampad", "💡"), (r"treno|metro|autobus|bus|pullman", "🚆"), (r"turn[oi]|lavoro|cantiere|ufficio", "🧰"), (r"partit[ae]|calcio|serie a|squadra", "⚽"),
          (r"music|canzon|playlist", "🎵"), (r"email|mail|posta", "📧"), (r"spesa|supermercato", "🛒"), (r"palestra|allenament", "🏋️"), (r"lezion|esam|universit|scuola|studi", "🎓"),
          (r"ricett|cucin|cena|pranzo", "🍳"), (r"scadenz|bollett|soldi|spes[eo]", "💶"), (r"traffico|strada|auto|benzina", "🚗"), (r"cinema|film|serie", "🎬"),
          (r"traduc|ingles", "🌍"), (r"casa|tapparell|riscaldament", "🏠"), (r"pc|computer|schermo", "🖥️"))


# --- Le regole, le stesse per il PC e per il telefono (web/su_misura.json) ---------------------------------------------------
def regole() -> dict:
    return json.loads((config.WEB / "su_misura.json").read_text(encoding="utf-8"))


def consegna(quale: str, **valori) -> str:
    """Il testo per il cervello, con i valori al loro posto ([[nome]])."""
    r = regole()
    testo = "\n".join(r[quale])
    for nome, valore in {"legge": r["legge"], "nell_app": r["nell_app"], **valori}.items():
        testo = testo.replace(f"[[{nome}]]", str(valore))
    return testo


# --- Quello che ricorda ----------------------------------------------------------------------------------------------------------
def _stato() -> dict:
    try:
        d = json.loads((migliorie.CARTELLA / "app.json").read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _segna(**cambi):
    migliorie.CARTELLA.mkdir(parents=True, exist_ok=True)
    file = migliorie.CARTELLA / "app.json"
    nuovo = file.with_suffix(".nuovo")
    nuovo.write_text(json.dumps({**_stato(), **cambi}, ensure_ascii=False, indent=1), encoding="utf-8", newline="")
    nuovo.replace(file)


def modo() -> str:
    """«chiedi»: ha un'idea e chiede; «si»: la aggiunge e poi lo dice; «no»: solo quello che le si chiede."""
    v = memoria.leggi("app_da_sola", "chiedi")
    return v if v in MODI else "chiedi"


def imposta_modo(v: str):
    if v in MODI:
        memoria.imposta("app_da_sola", v)


def tutte() -> list[dict]:
    return migliorie.tutte("telefono")


def _semplice(testo: str) -> str:
    return migliorie._semplice(limiti.semplice(testo))


def _sua(uno: str) -> dict | None:
    s = migliorie._scheda(uno)
    return s if s and s.get("dove") == "telefono" else None


# --- I tasti -----------------------------------------------------------------------------------------------------------------------
def etichetta(frase: str) -> str:
    """Il nome corto di un tasto, dalla frase che manda («mi dici che turno ho domani?» → «Turno domani»)."""
    parole = [p for p in re.findall(r"[\w'’]+", frase) if len(p) > 2 and _semplice(p) not in _VUOTE]
    corta = ""
    for p in parole:
        if len(f"{corta} {p}") > 18:
            break
        corta = f"{corta} {p}".strip()
    return (corta or frase.strip()[:18]).strip("?!., ").capitalize()


def icona(frase: str) -> str:
    semplice = _semplice(frase)
    return next((i for regola, i in _ICONE if re.search(rf"\b(?:{regola})", semplice)), "⚡")


def metti_tasto(frase: str, nome: str = "", simbolo: str = "", motivo: str = "") -> dict:
    frase = " ".join(str(frase or "").split())[:200]
    if len(frase) < 2:
        raise Problema("non so cosa mi deve chiedere quel tasto: dimmi la frase")
    perche_no = limiti.vietato(frase)
    if perche_no:
        raise Problema(f"questo non lo metto: {perche_no}")
    gia = next((s for s in tutte() if s["tipo"] == "tasto" and _semplice(s["frase"]) == _semplice(frase)), None)
    if not gia and len(migliorie.installate("telefono")) >= migliorie.MASSIME:
        raise Problema("nell'app ce ne sono già tante: togline qualcuna prima")
    nome = (nome or "").strip()[:24] or (gia or {}).get("nome") or etichetta(frase)
    s = gia or {"id": migliorie._nome_libero(f"tasto {nome}"), "creata": time.time(), "dove": "telefono", "tipo": "tasto"}
    s.update(nome=nome, icona=(simbolo or s.get("icona") or icona(frase))[:4], frase=frase, descrizione=f"Mi chiede: «{frase}»", stato="installata",
             versione=int(time.time()), motivo=motivo[:240] or s.get("motivo", ""), prove=[], larga=0, alta=0, fino="", opzioni={})
    migliorie._scrivi(s)
    if not gia:
        crescita.segna("telefono", nome, f"un tasto che mi chiede «{frase}»", s["icona"], s["id"])
    return s


# --- Cosa le servirebbe ---------------------------------------------------------------------------------------------------------------
def _chieste(giorni: int = 30) -> list[dict]:
    """Quello che l'utente chiede dal telefono, raggruppato: la stessa domanda detta con altre parole piccole conta come una."""
    from . import riservato

    da, gruppi = time.time() - giorni * GIORNO, {}
    for m in memoria._esegui("SELECT testo, ts FROM cronologia WHERE canale = 'telefono' AND ruolo = 'user' AND ts > ? ORDER BY id DESC LIMIT 1500", (da,), tutti=True):
        testo = " ".join(str(m["testo"] or "").split("⟦")[0].split())
        if not 6 <= len(testo) <= 120 or len(testo.split()) > 14 or riservato.nascondi(testo) != testo:
            continue
        semplice = _semplice(testo)
        chiave = frozenset(p for p in semplice.split() if len(p) > 2 and p not in _VUOTE)
        if not chiave:
            continue
        g = gruppi.setdefault(chiave, {"frasi": {}, "volte": 0, "giorni": set(), "ultima": 0.0})
        g["frasi"][testo] = g["frasi"].get(testo, 0) + 1
        g["volte"] += 1
        g["giorni"].add(datetime.fromtimestamp(m["ts"]).date())
        g["ultima"] = max(g["ultima"], m["ts"])
    uscite = [{"frase": max(g["frasi"], key=lambda f: (g["frasi"][f], -len(f))), "volte": g["volte"], "giorni": len(g["giorni"]), "ultima": g["ultima"]} for g in gruppi.values()]
    return sorted(uscite, key=lambda g: (-g["volte"], -g["ultima"]))


def _rifiutata(testo: str) -> bool:
    parole = {p for p in _semplice(testo).split() if len(p) > 3}
    for r in _stato().get("rifiutate", []):
        sue = {p for p in _semplice(r).split() if len(p) > 3}
        if parole and sue and len(parole & sue) >= max(1, min(len(parole), len(sue)) * 0.7):
            return True
    return False


def _da_ripetute() -> dict | None:
    """Una frase detta tante volte, in giorni diversi: quella merita un tasto."""
    messi = {_semplice(s.get("frase", "")) for s in tutte()}
    for g in _chieste():
        frase = g["frase"]
        if g["volte"] < VOLTE:
            return None
        if g["giorni"] < GIORNI_DIVERSI or time.time() - g["ultima"] > 12 * GIORNO or _semplice(frase) in messi or _NIENTE_TASTO.search(frase) \
                or _GIA_NELL_APP.search(_semplice(frase)) or limiti.vietato(frase) or _rifiutata(frase):
            continue
        frase = frase[:1].upper() + frase[1:]
        return {"tipo": "tasto", "titolo": etichetta(frase), "icona": icona(frase), "frase": frase, "perche": f"perché in un mese me l'hai chiesto {g['volte']} volte"}
    return None


def _inutilizzata() -> dict | None:
    adesso = time.time()
    for s in migliorie.installate("telefono"):
        ferma = adesso - max(s.get("ultimo") or 0, s.get("creata") or 0, s.get("tenuta") or 0)
        if ferma > INUTILIZZATA_DOPO:
            return {"tipo": "togli", "titolo": s["nome"], "icona": s["icona"], "id": s["id"], "perche": f"perché non la usi da {int(ferma // GIORNO)} giorni"}
    return None


async def _dal_cervello(forza_minima: float) -> dict | None:
    from . import capacita

    m = await asyncio.to_thread(capacita._materiale)
    chieste = await asyncio.to_thread(_chieste)
    if not (m["chi_e"] or m["progetti"] or len(chieste) > 5):
        return None
    suoi = tutte()
    p = migliorie._json(await migliorie._cervello([{"role": "user", "content": consegna(
        "pensa", chi_e="; ".join(m["chi_e"]) or "non lo so ancora", progetti="; ".join(m["progetti"]) or "non lo so ancora", gusti="; ".join(m["gusti"]) or "-",
        chieste="; ".join(f"«{g['frase']}» ({g['volte']})" for g in chieste[:25]) or "ancora niente",
        aggiunte="; ".join(f"{s['nome']} ({s['descrizione'][:80]})" for s in suoi) or "nessuna",
        capacita="; ".join(f"{s['nome']}: «{(s.get('quando') or [''])[0]}»" for s in capacita.attive()[:12]) or "nessuna",
        rifiutate="; ".join(_stato().get("rifiutate", [])[-14:]) or "nessuna")}], 3000))
    idea = pulita(p)
    try:
        forza = float(p.get("forza") or 0)
    except (TypeError, ValueError):
        forza = 0
    log.info("App, idea mia: %s (forza %s)", p.get("titolo"), forza)
    if not idea or forza < forza_minima or _rifiutata(f"{idea['titolo']} {idea.get('richiesta') or idea.get('frase')}"):
        return None
    return idea


def pulita(p: dict) -> dict | None:
    """Un'idea con solo i campi buoni (arriva da un cervello, o torna dal telefono con il «sì»)."""
    if not isinstance(p, dict) or p.get("idea") is False or p.get("tipo") not in ("tasto", "scheda", "togli"):
        return None
    x = {"tipo": p["tipo"], "titolo": " ".join(str(p.get("titolo") or "").split())[:40], "icona": str(p.get("icona") or "")[:4],
         "perche": " ".join(str(p.get("perche") or "").split()).rstrip(".")[:240]}
    campo, lungo = {"tasto": ("frase", 200), "scheda": ("richiesta", 900), "togli": ("id", 48)}[p["tipo"]]
    x[campo] = " ".join(str(p.get(campo) or "").split())[:lungo]
    if not x[campo] or limiti.vietato(x["titolo"], x[campo]):
        return None
    if x["tipo"] == "tasto" and _NIENTE_TASTO.search(x["frase"]):
        return None
    x["titolo"] = x["titolo"] or (etichetta(x["frase"]) if x["tipo"] == "tasto" else "Una funzione nuova")
    return x


async def trova_idea(chiesta: bool = False) -> dict | None:
    """Quello che più le conviene cambiare nell'app adesso: un tasto per una cosa ripetuta, una funzione che gli serve, una da togliere.
    chiesta: l'ha domandato l'utente («cosa mi consigli?»), quindi basta anche un'idea un po' meno forte."""
    idea = await asyncio.to_thread(_da_ripetute)
    if idea:
        return idea
    firma = hashlib.sha1(json.dumps([[g["frase"] for g in _chieste()[:25]], [s["nome"] for s in tutte()], _stato().get("rifiutate", [])], ensure_ascii=False).encode()).hexdigest()
    if chiesta or _stato().get("firma") != firma:  # se non è cambiato niente non ci ripensa ogni giorno
        idea = await _dal_cervello(6 if chiesta else FORZA_MINIMA)
        _segna(firma=firma)
        if idea:
            return idea
    return await asyncio.to_thread(_inutilizzata)


def domanda(idea: dict) -> tuple[str, str]:
    """Come lo si chiede all'utente, e cosa succede con il sì."""
    t, perche = idea["titolo"], idea.get("perche") or "perché credo ti serva"
    if idea["tipo"] == "tasto":
        return f"📱 Ti metto un tasto nell'app per «{idea['frase'].rstrip('?.! ')}», {perche}? Così basta un tocco.", f"mettere il tasto «{t}» nell'app"
    if idea["tipo"] == "togli":
        return f"📱 Tolgo «{t}» dall'app, {perche}? Puoi rimetterla quando vuoi.", f"togliere «{t}» dall'app"
    return f"📱 Potrei aggiungere all'app «{t}», {perche}. La preparo?", f"aggiungere «{t}» all'app"


# --- Il sì e il no (dal PC, dal telefono, a voce: vedi approvazioni.py) ---------------------------------------------------------------------
async def fai_approvata(dati: dict) -> str:
    idea = pulita(dati)
    if not idea:
        return "Quell'idea non vale più."
    try:
        if idea["tipo"] == "tasto":
            s = metti_tasto(idea["frase"], idea["titolo"], idea["icona"], idea["perche"])
            await migliorie._avvisa()
            return f"Fatto: nell'app c'è il tasto «{s['nome']}»."
        if idea["tipo"] == "togli":
            s = _sua(idea["id"])
            if s:
                migliorie.spegni(s["id"])
                await migliorie._avvisa()
            return f"Tolta: «{idea['titolo']}» non è più nell'app. La ritrovi spenta in ☰ → Aggiorna Morgana."
        subito = prepara(idea)
        return f"Va bene, preparo «{idea['titolo']}»: un paio di minuti e la trovi nell'app." if subito else f"Va bene: preparo «{idea['titolo']}» appena finisco quello che sto facendo."
    except Problema as e:
        return f"Non si può: {e}."


def rifiutata(dati: dict) -> str:
    if dati.get("tipo") == "togli":  # se la tiene, non glielo si richiede per un altro mese e mezzo
        s = _sua(str(dati.get("id") or ""))
        if s:
            s["tenuta"] = time.time()
            migliorie._scrivi(s)
        return "Va bene, resta dov'è."
    _segna(rifiutate=(_stato().get("rifiutate", []) + [f"{dati.get('titolo', '')}: {dati.get('frase') or dati.get('richiesta') or ''}"[:200]])[-40:])
    return "Va bene, lascio l'app com'è e non te la ripropongo."


def prepara(idea: dict) -> bool:
    """Una scheda già approvata: si costruisce e si mette. False: ne sta facendo un'altra, questa è la prossima."""
    if migliorie.lavoro:
        coda = [x for x in _stato().get("coda", []) if x.get("richiesta") != idea["richiesta"]]
        _segna(coda=(coda + [idea])[-5:])
        return False
    migliorie.comincia(idea["richiesta"], dove="telefono", subito=True, motivo=idea.get("perche", ""))
    return True


def prossima():
    """Finito un lavoro: c'è un'altra scheda approvata che aspetta?"""
    coda = _stato().get("coda", [])
    if coda and not migliorie.lavoro:
        _segna(coda=coda[1:])
        try:
            prepara(coda[0])
        except (Problema, KeyError) as e:
            log.info("App, quella in coda non si può fare: %s", e)


# --- Di sua iniziativa --------------------------------------------------------------------------------------------------------------------------
def _momento_giusto() -> bool:
    from . import approvazioni, giochi_attivi, telefono_app

    d, adesso = _stato(), time.time()
    return (modo() != "no" and not migliorie.lavoro and bool(telefono_app.dispositivi()) and 9 <= datetime.now().hour < 22 and not giochi_attivi.in_pausa()
            and adesso - d.get("pensato", 0) > 20 * 3600 and adesso - d.get("proposto", 0) > PROPOSTE_OGNI
            and adesso - max(memoria.ultimo_messaggio_utente(), memoria.ultimo_messaggio_utente("telefono")) > 600
            and not any(x["tipo"] == "app" for x in approvazioni.in_sospeso()))


async def iniziativa():
    from . import approvazioni, avvisi

    _segna(pensato=time.time())
    idea = await trova_idea()
    if not idea:
        return
    _segna(proposto=time.time())
    testo, titolo = domanda(idea)
    if modo() == "si" and idea["tipo"] != "togli":
        esito = await fai_approvata(idea)
        if idea["tipo"] == "tasto":  # la scheda lo dice da sé, quando è pronta
            await avvisi.notifica(f"📱 {esito} L'ho messo {idea['perche']}. Se non ti serve, si toglie da ☰ → Aggiorna Morgana.", categoria="suggerimento", telefono="importante")
        return
    await approvazioni.chiedi("app", testo, titolo, idea)


async def ciclo():
    await asyncio.sleep(900)
    prossima()
    while True:
        try:
            if _momento_giusto():
                await iniziativa()
        except llm.NessunCervello:
            log.info("App su misura: nessun cervello online libero, ci ripenso domani")
        except Exception:  # noqa: BLE001
            log.exception("App su misura: iniziativa non riuscita")
        await asyncio.sleep(1800)


# --- Il telefono: prende quello che c'è e riporta quello che è cambiato di là ------------------------------------------------------------------
def _per_l_app(s: dict, versioni: dict, quando_dati: dict) -> dict:
    x = {k: s.get(k) for k in ("id", "nome", "icona", "tipo", "descrizione", "frase", "alta", "versione", "stato", "fissa", "creata", "motivo", "ultimo", "sostituisce")}
    x.update(prove=[{"cosa": p["cosa"], "ok": p["ok"]} for p in s.get("prove") or []], usi=int(s.get("usi") or 0), dati_quando=float(s.get("dati_quando") or 0),
             foto=(migliorie.CARTELLA / s["id"] / "foto.png").exists())
    if s["tipo"] == "scheda":
        if versioni.get(s["id"]) != s["versione"]:
            try:
                x["html"] = (migliorie.CARTELLA / s["id"] / "modulo.html").read_text(encoding="utf-8")
            except OSError:
                x["html"] = ""
        if x["dati_quando"] > float(quando_dati.get(s["id"]) or 0):
            x["dati"] = migliorie.dati(s["id"])
    return x


def stato(versioni: dict | None = None, quando_dati: dict | None = None) -> dict:
    from . import cellulare

    lavoro = migliorie.lavoro if (migliorie.lavoro or {}).get("dove") == "telefono" else None
    return {"elenco": [_per_l_app(s, versioni or {}, quando_dati or {}) for s in tutte()], "lavoro": lavoro, "passi": migliorie.PASSI, "modo": modo(),
            "in_coda": [x["titolo"] for x in _stato().get("coda", [])], "app": cellulare.versione_pronta()}


def _applica(op: dict):
    """Una cosa fatta sull'app (anche a PC spento): vale una volta sola, ripeterla non cambia niente."""
    azione, s = op.get("azione"), _sua(str(op.get("id") or ""))
    if azione == "modo":
        imposta_modo(str(op.get("valore") or ""))
    elif azione == "rifiutata" and isinstance(op.get("idea"), dict):
        rifiutata(op["idea"])
    elif not s:
        return
    elif azione == "installa" and s["stato"] != "installata":
        migliorie.installa(s["id"])
    elif azione == "togli":
        migliorie.spegni(s["id"])
    elif azione in ("metti_via", "butta"):
        migliorie.metti_via(s["id"], "me l'hai chiesto dal telefono")
    elif azione == "fissa":
        s["fissa"] = bool(op.get("si"))
        migliorie._scrivi(s)


def _nata_sul_telefono(n: dict):
    """Una fatta dal telefono a PC spento: si controlla da capo prima di tenerla."""
    uno = str(n.get("id") or "")
    if not re.fullmatch(r"t_[a-z0-9]{6,24}", uno) or migliorie._scheda(uno) or ricordi.scheda("migliorie", uno) or len(tutte()) >= migliorie.MASSIME + 6:
        return
    nome, tipo, html = " ".join(str(n.get("nome") or "").split())[:32], n.get("tipo"), str(n.get("html") or "")
    s = {"id": uno, "nome": nome or "Dal telefono", "icona": str(n.get("icona") or "🧩")[:4], "tipo": tipo, "dove": "telefono", "descrizione": str(n.get("descrizione") or "")[:200],
         "stato": n.get("stato") if n.get("stato") in ("installata", "spenta") else "installata", "creata": min(time.time(), float(n.get("creata") or time.time())),
         "versione": int(n.get("versione") or time.time()), "motivo": str(n.get("motivo") or "")[:240], "richiesta": str(n.get("richiesta") or "")[:300], "fissa": bool(n.get("fissa")),
         "fino": "", "opzioni": {}, "prove": [{"cosa": str(p.get("cosa"))[:80], "ok": bool(p.get("ok")), "perche": ""} for p in (n.get("prove") or [])[:14] if isinstance(p, dict)]}
    if tipo == "tasto":
        s["frase"] = " ".join(str(n.get("frase") or "").split())[:200]
        if not s["frase"] or limiti.vietato(s["frase"]):
            return
        s["descrizione"] = f"Mi chiede: «{s['frase']}»"
    elif tipo == "scheda":
        if not 60 < len(html.encode("utf-8")) <= migliorie.MASSIMO_HTML or migliorie._FUORI.search(html) or migliorie._FUORI_APP.search(html):
            log.warning("App: una scheda arrivata dal telefono non è a posto, non la tengo (%s)", nome)
            return
        s.update(larga=390, alta=min(560, max(160, int(n.get("alta") or 320))))
    else:
        return
    migliorie._scrivi(s)
    if tipo == "scheda":
        (migliorie.CARTELLA / uno / "modulo.html").write_text(html, encoding="utf-8", newline="")
    crescita.segna("telefono", s["nome"], s["descrizione"], s["icona"], uno)


def sincronizza(d: dict) -> dict:
    """Il telefono manda quello che è cambiato lì e riceve l'elenco di adesso (il codice delle schede solo se è nuovo)."""
    def lista(nome):
        return [x for x in (d.get(nome) or [])[:80] if isinstance(x, dict)] if isinstance(d.get(nome), list) else []

    def mappa(nome):
        return d[nome] if isinstance(d.get(nome), dict) else {}

    for n in lista("nuove"):
        try:
            _nata_sul_telefono(n)
        except (TypeError, ValueError) as e:
            log.info("App, una nata sul telefono non è leggibile: %s", e)
    for op in lista("coda"):
        try:
            _applica(op)
        except Problema as e:
            log.info("App, dal telefono: %s", e)
    for uno, x in list(mappa("usi").items())[:80]:
        s = _sua(str(uno))
        if s and isinstance(x, list) and len(x) == 2:
            s["usi"], s["ultimo"] = int(s.get("usi") or 0) + max(0, min(500, int(x[0] or 0))), max(float(s.get("ultimo") or 0), min(time.time(), float(x[1] or 0)))
            migliorie._scrivi(s)
    for uno, x in list(mappa("dati").items())[:80]:
        s = _sua(str(uno))
        if s and isinstance(x, dict) and float(x.get("quando") or 0) > float(s.get("dati_quando") or 0) and migliorie.salva_dati(s["id"], x.get("dati")):
            s["dati_quando"] = min(time.time(), float(x["quando"]))
            migliorie._scrivi(s)
    return stato(mappa("versioni"), mappa("dati_quando"))


async def azione(d: dict) -> dict:
    """I tasti del foglio «Aggiorna Morgana» che hanno bisogno del PC."""
    from . import approvazioni

    cosa, richiesta = d.get("azione"), " ".join(str(d.get("richiesta") or "").split())[:400]
    risposta: dict = {}
    try:
        if cosa == "crea" and richiesta:
            from . import capacita

            serie = await capacita.di_serie(richiesta)  # un account, un avviso: non si fa con una scheda dell'app, e c'è già
            if serie:
                risposta["testo"] = serie["testo"]
            else:
                migliorie.comincia(richiesta, dove="telefono")
        elif cosa == "cambia" and richiesta and _sua(str(d.get("id") or "")):
            migliorie.comincia(richiesta, _sua(str(d["id"])), dove="telefono")
        elif cosa == "ferma":
            await migliorie.ferma()
        elif cosa == "tasto":
            metti_tasto(str(d.get("frase") or ""), str(d.get("nome") or ""))
        elif cosa == "consiglia":
            _segna(pensato=time.time())
            idea = await trova_idea(chiesta=True)
            if idea:
                _segna(proposto=time.time())
                risposta["idea"] = {**idea, "domanda": domanda(idea)[0]}
            else:
                risposta["testo"] = "Per adesso l'app ti va bene così: quando noto qualcosa di utile te lo propongo."
        elif cosa == "idea" and isinstance(d.get("idea"), dict):
            idea = pulita(d["idea"])
            if idea:
                approvazioni.scorda("app", titolo=idea["titolo"])
                risposta["testo"] = await fai_approvata(idea) if d.get("si") else rifiutata(idea)
        else:
            return {"errore": "Richiesta non valida."}
    except Problema as e:
        return {"errore": f"{str(e)[:1].upper()}{str(e)[1:]}."}
    except llm.NessunCervello:
        return {"errore": "Per questo mi serve un cervello online e adesso sono tutti occupati: riprova tra qualche minuto."}
    if cosa in ("tasto", "idea"):
        await migliorie._avvisa()
    return {**risposta, **stato(d.get("versioni") if isinstance(d.get("versioni"), dict) else None, d.get("dati_quando") if isinstance(d.get("dati_quando"), dict) else None)}


async def aggiorna_app() -> dict:
    """Il tasto «Aggiorna» delle app che non sanno ancora controllare da sole: glielo dice il PC, e l'app scarica e si installa."""
    from . import cellulare

    pronta, dette = cellulare.versione_pronta(), 0
    for ws in list(cellulare.collegati) if pronta else ():
        try:
            await ws.send_json({"tipo": "aggiorna", "versione": pronta})
            dette += 1
        except Exception:  # noqa: BLE001 - quel telefono si è scollegato
            log.debug("App non raggiunta per l'aggiornamento")
    return {"versione": pronta, "avvisate": dette}


# --- A voce -------------------------------------------------------------------------------------------------------------------------------------
def e_per_l_app(a: dict, ctx) -> bool:
    """«Aggiungi un contatore»: alla finestra del PC o all'app del telefono? Se lo dice, vale quello; se no, dove sta parlando."""
    if a.get("azione") in ("tasto", "consiglia"):
        return True
    if a.get("dove") in ("telefono", "finestra"):
        return a["dove"] == "telefono"
    testo = f"{getattr(ctx, 'richiesta', '')} {a.get('richiesta') or ''}".lower()
    if re.search(r"\b(finestra|sul pc|computer|desktop)\b", testo):
        return False
    if re.search(r"\b(app|telefono|cellulare|telefonino|smartphone)\b", testo):
        return True
    return getattr(ctx, "canale", "pc") == "telefono" and not migliorie._di_serie(str(a.get("richiesta") or a.get("nome") or ""))


async def esegui(a: dict, ctx) -> str:
    """Lo strumento «migliorie» quando si parla dell'app del telefono."""
    cosa, nome, richiesta = a.get("azione") or "crea", str(a.get("nome") or ""), " ".join(str(a.get("richiesta") or "").split())
    if getattr(ctx, "canale", "pc") == "telefono":
        ctx.ui.append({"tipo": "app_su_misura"})  # si apre il foglio, lì si vede e si decide
    try:
        if cosa == "elenca":
            accese, altre = migliorie.installate("telefono"), [s for s in tutte() if s["stato"] != "installata"]
            return ((f"Nell'app ho aggiunto: {', '.join(s['nome'] for s in accese)}." if accese else "Nell'app non ho ancora aggiunto niente di suo.")
                    + (f" Pronte o spente: {', '.join(s['nome'] for s in altre)}." if altre else ""))
        if cosa == "tasto":
            s = metti_tasto(richiesta or nome, nome if richiesta else "")
            await migliorie._avvisa()
            return f"Fatto: nell'app c'è il tasto «{s['nome']}», che mi chiede «{s['frase']}»."
        if cosa == "consiglia":
            idea = await trova_idea(chiesta=True)
            if not idea:
                return "Non ho un'idea abbastanza buona: diglielo con sincerità, e che può chiederti lui cosa aggiungere."
            from . import approvazioni

            testo, titolo = domanda(idea)
            await approvazioni.chiedi("app", testo, titolo, idea, parla=False)
            return f"Gliel'ho proposto, con i pulsanti per rispondere: {testo} Diglielo in una frase, NON dire che è già fatto."
        if cosa == "crea":
            richiesta = richiesta or nome or ctx.richiesta
            via = migliorie.ricordata(richiesta, "telefono")
            if via:
                s = migliorie.riporta(via["id"])
                await migliorie._avvisa()
                return f"Fatto: «{s['nome']}» l'avevo messa via, ed è di nuovo nell'app con i suoi dati."
            from . import capacita

            serie = await capacita.di_serie(richiesta)
            if serie:
                return serie["testo"]
            migliorie.comincia(richiesta, dove="telefono")
            return ("Ho cominciato a preparare questa funzione per l'app del telefono (un paio di minuti): la scrivo, la provo e poi gli chiedo se metterla. "
                    "NON dire che è già pronta.")
        if cosa == "ferma":
            return "Ho smesso di prepararla." if await migliorie.ferma() else "Non sto preparando niente."
        tra = {"installa": [s for s in tutte() if s["stato"] != "installata"], "togli": migliorie.installate("telefono")}.get(cosa)
        s = migliorie.trova(nome or richiesta, tra if tra is not None else tutte())
        if not s:
            return {"installa": "Nell'app non c'è niente di pronto da mettere.", "togli": "Nell'app non c'è niente di suo con quel nome."}.get(cosa, "Non trovo quella funzione nell'app: chiedigli quale.")
        if cosa == "installa":
            s = migliorie.installa(s["id"])
            await migliorie._avvisa()
            return f"Fatto: «{s['nome']}» è nell'app del telefono."
        if cosa == "togli":
            migliorie.spegni(s["id"])
            await migliorie._avvisa()
            return f"Tolta «{s['nome']}» dall'app. Resta tra quelle spente, se la rivuole."
        if cosa == "butta":
            migliorie.metti_via(s["id"], "me l'hai chiesto")
            await migliorie._avvisa()
            return f"Messa via «{s['nome']}», con i suoi dati: se la rivuole torna subito."
        if cosa == "cambia":
            if s["tipo"] == "tasto":
                n = metti_tasto(richiesta or s["frase"], s["nome"])
                if n["id"] != s["id"]:
                    migliorie._elimina(s["id"])
                await migliorie._avvisa()
                return f"Fatto: il tasto «{n['nome']}» adesso chiede «{n['frase']}»."
            migliorie.comincia(richiesta or ctx.richiesta, s, dove="telefono")
            return f"Sto preparando la versione nuova di «{s['nome']}» (un paio di minuti); quella di adesso resta finché non dice sì. NON dire che è già cambiata."
    except Problema as e:
        return f"Non si può: {e}."
    return "Azione non valida."
