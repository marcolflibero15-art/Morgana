"""Accorgersi di quello che l'utente ripete, e offrirsi di farlo al posto suo.

Guarda quattro cose, tutte già su questo computer: una richiesta fatta quasi ogni giorno alla stessa ora, due o tre comandi detti sempre
insieme, lo stesso lavoro chiesto più volte su testi diversi, e i file scaricati che finiscono sempre nella stessa cartella. Il conto lo fa
il programma, senza cervelli online. Non cambia niente da sola: propone una cosa per volta, e con un no non la ripropone per mesi.
"""
import asyncio
import hashlib
import json
import logging
import os
import re
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from . import config, memoria, ricordi

log = logging.getLogger("morgana.abitudini")
GIORNO = 86400
FINESTRA = 30 * GIORNO
VOLTE, GIORNI_DIVERSI = 4, 3
DISTANZA = 2 * GIORNO       # tra una proposta e l'altra
RIFIUTATA = 150 * GIORNO    # dopo un no
GIRO = 15 * 60
STESSA_ORA = 40             # minuti di scarto, per dire «sempre a quell'ora»
INSIEME = 4 * 60            # secondi tra un comando e il successivo
_PAROLINE = set("""morgana per favore grazie puoi potresti mi ti ci si lo la le li gli un uno una il i di da a in con su del della dei delle dello al alla ai alle nel nella
oggi adesso ora subito un po che cosa e o ehi ciao ok allora dai poi pure anche dimmi fammi""".split())
# quello che non serve ricordare: conferme, saluti, comandi che dipendono dal momento, impegni
_DA_POCO = re.compile(r"\[|(?:si|no|ok|va bene|grazie|ciao|buon\w+|stop|basta|fermati|annulla|continua|ripeti|approva|rifiuta|esatto|perfetto|aspetta|zitta|chi sei|che ore sono)\b(?: \w+){0,2}$|"
                      r"(?:ricorda\w*|segna\w*|sveglia\w*|timer|metti un (?:timer|promemoria)|imposta|chiama\w*|scrivi (?:a|su)|manda|rispondi|riavvia\w*|spegniti)\b")
_QUESTO = re.compile(r"\b(?:quest[oaie]|quell[oaie]|qui|lì|sopra|prima|ultim[oa]|così)\b", re.I)


def _file():
    return config.DATI / "abitudini.json"


def _leggi() -> dict:
    try:
        d = json.loads(_file().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _cambia(**cambi):
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    nuovo = f.with_name(f.name + ".nuovo")
    nuovo.write_text(json.dumps({**_leggi(), **cambi}, ensure_ascii=False, indent=1), encoding="utf-8", newline="")
    nuovo.replace(f)


def _forma(testo: str) -> frozenset:
    """La richiesta ridotta all'osso: «Morgana, che tempo fa oggi?» e «che tempo fa» sono la stessa."""
    return frozenset(p[:6] for p in ricordi.semplice(re.sub(r"['’]", " ", testo)).split() if p not in _PAROLINE)


def _simili(a: frozenset, b: frozenset) -> bool:
    return a == b or (min(len(a), len(b)) >= 3 and len(a & b) / len(a | b) >= 0.75)


def _firma(tipo: str, chiave) -> str:
    return f"{tipo}:{hashlib.sha1(json.dumps(sorted(chiave) if isinstance(chiave, (set, frozenset)) else chiave, ensure_ascii=False).encode()).hexdigest()[:12]}"


def _richieste(adesso: float) -> list[dict]:
    """Quello che ha chiesto lui nell'ultimo mese, senza quello che già parte da solo."""
    da_sole = {_forma(i["testo"].removeprefix(memoria.SEGNO_COMPITO)) for i in memoria.impegni_tra(adesso - 40 * GIORNO, adesso + 60 * GIORNO) if i["testo"].startswith(memoria.SEGNO_COMPITO)}
    from . import automatismi

    da_sole |= {_forma(p["testo"]) for a in automatismi.elenco() + automatismi._leggi().get("tolti", []) for p in a["passi"] if p["tipo"] == "richiesta"}
    trovate = []
    for m in memoria.messaggi_tra(adesso - FINESTRA, adesso + 1):
        testo = " ".join((m["testo"] or "").split())
        if m["ruolo"] != "user" or (m.get("parlante") or config.NOME_UTENTE) != config.NOME_UTENTE or not testo:
            continue
        semplice = ricordi.semplice(testo)
        forma = _forma(testo)
        if not forma or _DA_POCO.match(semplice) or testo.startswith("[") or forma in da_sole:
            continue
        trovate.append({"testo": testo, "forma": forma, "ts": m["ts"], "giorno": datetime.fromtimestamp(m["ts"]).strftime("%Y-%m-%d"), "righe": (m["testo"] or "").count("\n")})
    return trovate


def _gruppi(richieste: list[dict]) -> list[list[dict]]:
    gruppi: list[list[dict]] = []
    per_forma: dict[frozenset, list] = {}
    for r in richieste:
        g = per_forma.get(r["forma"]) or next((g for g in gruppi if _simili(g[0]["forma"], r["forma"])), None)
        if g is None:
            g = []
            gruppi.append(g)
        g.append(r)
        per_forma[r["forma"]] = g
    return gruppi


def _come_lo_dice(gruppo: list[dict]) -> str:
    detto = Counter(re.sub(r"^(?:ehi |ciao )?morgana[, ]+", "", r["testo"], flags=re.I).strip(" .!?") for r in gruppo).most_common(1)[0][0]
    return detto[:1].upper() + detto[1:]


# --- Le quattro cose ------------------------------------------------------------------------------------------------------------------------
def _a_quell_ora(gruppi: list[list[dict]], adesso: float) -> list[dict]:
    trovate = []
    for g in gruppi:
        recenti = [r for r in g if adesso - r["ts"] < 21 * GIORNO]
        primi = {}  # la prima volta di ogni giorno
        for r in recenti:
            primi.setdefault(r["giorno"], r)
        if len(primi) < VOLTE or adesso - max(r["ts"] for r in recenti) > 5 * GIORNO:
            continue
        testo = _come_lo_dice(g)
        if len(testo) > 120 or _QUESTO.search(testo) or re.match(r"(?:apri|chiudi|metti|alza|abbassa|togli|accendi|spegni|pausa|play|avanti)\b", ricordi.semplice(testo)):
            continue  # i comandi a un'ora fissa farebbero cose mentre non c'è: si propone solo quello che dà una risposta
        minuti = sorted(datetime.fromtimestamp(r["ts"]).hour * 60 + datetime.fromtimestamp(r["ts"]).minute for r in primi.values())
        centro = minuti[len(minuti) // 2]
        vicini = [m for m in minuti if abs(m - centro) <= STESSA_ORA]
        if len(vicini) < VOLTE or len(vicini) / len(minuti) < 0.75:
            continue
        ora = max(0, (min(vicini) // 5) * 5)
        feriali = all(datetime.strptime(d, "%Y-%m-%d").weekday() < 5 for d in primi)
        quanto = f"{ora // 60:02d}:{ora % 60:02d}"
        trovate.append({"cosa": "ora", "firma": _firma("ora", g[0]["forma"]), "volte": len(vicini), "icona": "⏰", "dati": {"testo": testo, "ora": quanto, "giorni": "feriali" if feriali else "tutti"},
                        "notato": f"mi chiedi «{testo}» quasi sempre verso le {centro // 60:02d}:{centro % 60:02d}, {len(vicini)} volte in tre settimane",
                        "offerta": f"te lo dico io da sola {'dal lunedì al venerdì' if feriali else 'ogni giorno'} alle {quanto}"})
    return trovate


def _sempre_insieme(richieste: list[dict]) -> list[dict]:
    """Due o tre comandi detti in fila: diventano una parola sola."""
    from . import scene

    va = {}

    def si_puo(r) -> bool:
        if r["forma"] not in va:
            va[r["forma"]] = len(r["testo"]) < 80 and bool(scene.classifica_passo(r["testo"]))
        return va[r["forma"]]

    fila, giorni, esempi = [], defaultdict(set), {}
    for r in richieste:
        if not si_puo(r):
            fila = []
            continue
        if fila and (r["ts"] - fila[-1]["ts"] > INSIEME or any(_simili(r["forma"], x["forma"]) for x in fila)):
            fila = []
        fila = (fila + [r])[-3:]
        for n in (2, 3):
            if len(fila) >= n:
                k = tuple(sorted(tuple(sorted(x["forma"])) for x in fila[-n:]))
                giorni[k].add(r["giorno"])
                esempi[k] = [x["testo"].strip(" .!") for x in fila[-n:]]
    gia = [{_forma(p) for p in s.get("passi", [])} for s in scene.scene().values()]
    buone = [k for k, g in giorni.items() if len(g) >= GIORNI_DIVERSI and not any({frozenset(f) for f in k} <= s for s in gia)]
    buone = [k for k in buone if not any(set(k) < set(altra) for altra in buone)]  # tre insieme valgono più di due di quei tre
    trovate = []
    for k in buone:
        passi = [re.sub(r"^morgana[, ]+", "", p, flags=re.I) for p in esempi[k]]
        ore = [datetime.fromtimestamp(r["ts"]).hour for r in richieste if any(tuple(sorted(r["forma"])) == f for f in k)]
        media = sorted(ore)[len(ore) // 2]
        nome = "mattina" if 5 <= media < 12 else "pomeriggio" if media < 18 else "sera" if media < 23 else "notte fonda"
        n = 2
        while scene.trova(nome):
            nome, n = f"{nome.split(' ')[0]} {n}", n + 1
        trovate.append({"cosa": "insieme", "firma": _firma("insieme", [list(f) for f in k]), "volte": len(giorni[k]), "icona": "🧩", "dati": {"nome": nome, "passi": passi},
                        "notato": f"dici spesso in fila {' e '.join(f'«{p}»' for p in passi)}, in {len(giorni[k])} giorni diversi",
                        "offerta": f"ne faccio una cosa sola: dici «modalità {nome}» e faccio tutto"})
    return trovate


def _stesso_lavoro(richieste: list[dict]) -> list[dict]:
    """Lo stesso inizio su testi lunghi diversi («correggi questo verbale: …»): vale la pena impararlo bene una volta."""
    from . import capacita

    per_inizio = defaultdict(list)
    for r in richieste:
        parole = [p for p in ricordi.semplice(r["testo"][:90]).split() if p not in _PAROLINE][:3]
        if len(parole) == 3 and (len(r["testo"]) > 160 or r["righe"] > 2):
            per_inizio[" ".join(p[:6] for p in parole)].append(r)
    trovate = []
    for inizio, g in per_inizio.items():
        if len(g) < VOLTE or len({r["giorno"] for r in g}) < 2 or capacita.utili(g[-1]["testo"][:200]) or capacita.ricordata(g[-1]["testo"][:200]):
            continue
        detto = re.split(r"[:\n]", g[-1]["testo"])[0].strip()[:90]
        trovate.append({"cosa": "impara", "firma": _firma("impara", inizio), "volte": len(g), "icona": "🧬",
                        "dati": {"richiesta": f"L'utente chiede spesso «{detto}» incollando ogni volta un testo diverso. Impara a farlo bene e sempre allo stesso modo: riceve il testo, "
                                              "restituisce il risultato pronto da copiare e in fondo dice in due righe cosa ha cambiato o notato.", "titolo": detto[:40]},
                        "notato": f"mi hai chiesto {len(g)} volte «{detto}…» su testi diversi", "offerta": "lo imparo come una funzione mia, così viene sempre bene e allo stesso modo"})
    return trovate


def _stessa_cartella() -> list[dict]:
    from . import automatismi

    mossi, per_tipo = _leggi().get("mossi", []), defaultdict(list)
    for m in mossi:
        if time.time() - m["ts"] < 90 * GIORNO:
            per_tipo[m["est"]].append(m)
    trovate = []
    for est, tutti in per_tipo.items():
        for dove, quanti in Counter(m["a"] for m in tutti).items():
            questi = [m for m in tutti if m["a"] == dove]
            comuni = set.intersection(*(set(m["parole"]) for m in questi)) if questi else set()
            altri = [m for m in tutti if m["a"] != dove]
            parola = max((p for p in comuni if not any(p in m["parole"] for m in altri)), key=len, default="") if altri else ""
            if quanti < VOLTE or (altri and not parola and quanti / len(tutti) < 0.8) or not Path(dove).is_dir():
                continue
            q = {"tipo": "file", "cartella": "download", "tipi": est, "contiene": parola}
            if any(a["quando"]["tipo"] == "file" and est in (a["quando"]["tipi"] or [est]) and any(p.get("dove") == dove for p in a["passi"]) for a in automatismi.elenco()):
                continue
            nome = automatismi._come_si_chiama(dove)
            quali = f"i {est[1:].upper()} scaricati" + (f" con «{parola}» nel nome" if parola else "")
            trovate.append({"cosa": "cartella", "firma": _firma("cartella", [est, dove, parola]), "volte": quanti, "icona": "📁", "dati": {"quando": q, "dove": dove},
                            "notato": f"{quali} li hai spostati a mano {quanti} volte in {nome}", "offerta": f"ce li metto io appena arrivano in Download"})
    return trovate


# --- I file spostati a mano ---------------------------------------------------------------------------------------------------------------------
def _dov_e_finito(nome: str, peso: int) -> str:
    """La cartella dove si trova adesso quel file, tra quelle dell'utente. Guarda poco a fondo e per poco tempo."""
    from . import automatismi

    fine = time.time() + 4
    for base in ("documenti", "desktop", "immagini", "video", "musica"):
        radice = automatismi._nota(base)
        da_vedere = [(radice, 0)]
        while da_vedere and time.time() < fine:
            qui, livello = da_vedere.pop(0)
            try:
                with os.scandir(qui) as voci:
                    for v in voci:
                        if v.is_file() and v.name == nome and v.stat().st_size == peso:
                            return str(qui)
                        if livello < 3 and v.is_dir(follow_symlinks=False) and not v.name.startswith((".", "$", "_")) and v.name not in ("node_modules", "venv"):
                            da_vedere.append((Path(v.path), livello + 1))
            except OSError:
                continue
    return ""


def guarda_scaricati():
    """Confronta la cartella Download con com'era: quello che è sparito e si ritrova altrove l'ha spostato lui."""
    from . import automatismi

    dove = automatismi._nota("download")
    adesso = {}
    try:
        with os.scandir(dove) as voci:
            for v in voci:
                if v.is_file() and not v.name.lower().endswith(automatismi.A_META) and not v.name.startswith("~$"):
                    adesso[v.name] = v.stat().st_size
    except OSError:
        return
    d = _leggi()
    prima = d.get("scaricati")
    adesso = dict(sorted(adesso.items())[:3000])
    if prima is not None and prima != adesso:
        # quelli spostati da un automatismo non sono fatica sua
        miei = {Path(x["da"]).name for a in automatismi.elenco() for x in a.get("spostati") or []}
        mossi = d.get("mossi", [])
        for nome in [n for n in prima if n not in adesso and n not in miei and prima[n]][:12]:
            finito = _dov_e_finito(nome, prima[nome])
            if finito:
                parole = [p for p in ricordi.semplice(Path(nome).stem.replace("_", " ").replace("-", " ")).split() if len(p) > 3 and not p.isdigit()]
                mossi.append({"est": Path(nome).suffix.lower(), "a": finito, "parole": parole[:8], "ts": time.time()})  # non il nome intero: non serve
        _cambia(scaricati=adesso, mossi=mossi[-200:])
    elif prima is None:
        _cambia(scaricati=adesso)


# --- Cosa proporre ----------------------------------------------------------------------------------------------------------------------------------
def attive() -> bool:
    from . import capacita

    return capacita.da_sola() != "no" and memoria.leggi("abitudini", "si") != "no"


def imposta(si: bool):
    _viste["quando"] = 0
    memoria.imposta("abitudini", "si" if si else "no")


def notate(adesso: float | None = None, anche_rifiutate: bool = False) -> list[dict]:
    """Quello che ripete, dalla cosa che gli farebbe risparmiare di più."""
    adesso = adesso or time.time()
    richieste = _richieste(adesso)
    rifiutate = _leggi().get("rifiutate", {})
    trovate = _stessa_cartella() + _sempre_insieme(richieste) + _a_quell_ora(_gruppi(richieste), adesso) + _stesso_lavoro(richieste)
    if not anche_rifiutate:
        trovate = [x for x in trovate if adesso - rifiutate.get(x["firma"], 0) > RIFIUTATA]
    ordine = {"cartella": 0, "insieme": 1, "impara": 2, "ora": 3}
    return sorted(trovate, key=lambda x: (ordine[x["cosa"]], -x["volte"]))


async def fai(x: dict) -> str:
    """Il sì dell'utente: diventa un automatismo, una scena o una funzione."""
    from . import automatismi, capacita, crescita, scene

    d = x["dati"]
    if x["cosa"] == "ora":
        a = automatismi.crea({"tipo": "ora", "ora": d["ora"], "giorni": d["giorni"]}, [{"tipo": "richiesta", "testo": d["testo"]}], d["testo"][:40], "abitudine")
        detto = f"Fatto. {automatismi.a_parole(a)}."
    elif x["cosa"] == "cartella":
        a = automatismi.crea(d["quando"], [{"tipo": "sposta", "dove": d["dove"]}], "", "abitudine")
        detto = f"Fatto. {automatismi.a_parole(a)}. Vale dai prossimi file."
    elif x["cosa"] == "insieme":
        s = await asyncio.to_thread(scene.crea, d["nome"], d["passi"])
        if not s["passi"]:
            return "Non ci sono riuscita: di scene ne hai già tante, o quei comandi non si possono mettere insieme."
        detto = f"Fatto. Quando dici «modalità {d['nome']}» faccio: {', '.join(s['passi'])}."
    else:
        capacita.comincia(d["richiesta"], motivo=f"perché {x['notato']}", nata="da sola")
        return "La sto imparando: ci metto qualche minuto e ti avviso quando è pronta."
    await asyncio.to_thread(crescita.segna, "nuova", d.get("nome") or d.get("testo") or "Una cosa che ripetevi", detto.removeprefix("Fatto. "), x.get("icona", ""))
    await automatismi.avvisa_pagina()
    return detto


async def approvata(dati: dict) -> str:
    _viste["quando"] = 0
    try:
        return await fai(dati)
    except Exception as e:  # noqa: BLE001
        if type(e).__name__ != "Problema":
            log.exception("Abitudine non fatta")
        return f"Non ci sono riuscita: {e}."


def rifiutata(dati: dict) -> str:
    _viste["quando"] = 0
    _cambia(rifiutate={**_leggi().get("rifiutate", {}), str(dati.get("firma") or ""): time.time()})
    return "Va bene, continua tu. Non te lo ripropongo."


def _momento_giusto() -> bool:
    from . import approvazioni, giochi_attivi, utilita

    adesso = time.time()
    return (attive() and 9 <= datetime.now().hour < 22 and not giochi_attivi.in_pausa() and not utilita.in_silenzio("suggerimento")
            and adesso - _leggi().get("proposta", 0) > DISTANZA and adesso - memoria.ultimo_messaggio_utente() > 240
            and not any(x["tipo"] == "abitudine" for x in approvazioni.in_sospeso()))


async def proponi() -> dict | None:
    """La cosa più utile tra quelle che ripete, una sola."""
    from . import approvazioni

    trovate = await asyncio.to_thread(notate)
    if not trovate:
        return None
    x = trovate[0]
    _cambia(proposta=time.time())
    await approvazioni.chiedi("abitudine", f"{x['icona']} Ho notato una cosa: {x['notato']}. Vuoi che lo faccia io? Se dici sì {x['offerta']}.",
                              "fare io quello che ripeti", {k: x[k] for k in ("cosa", "firma", "dati", "notato", "icona")})
    return x


async def ciclo():
    await asyncio.sleep(420)
    giri = 0
    while True:
        try:
            if attive():
                await asyncio.to_thread(guarda_scaricati)
                if giri % 4 == 0 and _momento_giusto():
                    await proponi()
        except Exception:  # noqa: BLE001
            log.exception("Abitudini: sguardo non riuscito")
        giri += 1
        await asyncio.sleep(GIRO)


# --- Pagina e voce --------------------------------------------------------------------------------------------------------------------------------------
_viste = {"quando": 0.0, "elenco": []}  # la pagina si aggiorna spesso, quello che ripete no


def stato() -> dict:
    if not attive():
        return {"attive": False, "elenco": []}
    if time.time() - _viste["quando"] > 600:
        _viste.update(quando=time.time(), elenco=notate())
    return {"attive": True, "elenco": [{"firma": x["firma"], "icona": x["icona"], "notato": x["notato"][:1].upper() + x["notato"][1:], "offerta": x["offerta"]} for x in _viste["elenco"][:5]]}


async def dalla_pagina(firma: str, si: bool) -> str:
    from . import approvazioni

    x = next((x for x in await asyncio.to_thread(notate) if x["firma"] == firma), None)
    if not x:
        return "Questa non c'è più."
    for q in approvazioni.in_sospeso():  # se gliel'aveva già chiesta, la domanda si chiude
        if q["tipo"] == "abitudine" and q["dati"].get("firma") == firma:
            approvazioni.scorda(codice=q["codice"])
    return await approvata(x) if si else rifiutata(x)


CHIEDE = re.compile(r"(?:(?:che )?cos[ae]? (?:ripeto|faccio sempre|ti chiedo) (?:piu )?(?:spesso|sempre)?|cosa (?:hai notato|ripeto)(?: di me| delle mie abitudini)?|"
                    r"(?:quali sono|dimmi|mostrami) le mie abitudini|cosa potresti fare (?:tu )?al posto mio)")
SMETTI = re.compile(r"(?:non|smetti di|smettila di) (?:propormi|proporre|notare|guardare) (?:piu )?(?:le mie |le |gli |delle? |degli )?(?:abitudini|automatismi|cosa ripeto|quello che ripeto|cose da fare da sola)")


def capisci(testo: str) -> str:
    q = ricordi.semplice(re.sub(r"['’]", " ", testo or "")).removeprefix("morgana ").removesuffix(" morgana").strip()
    return "elenco" if CHIEDE.fullmatch(q) else "smetti" if SMETTI.fullmatch(q) else ""


async def a_voce(cosa: str) -> dict | str:
    if cosa == "smetti":
        imposta(False)
        return "Va bene, non ti propongo più niente. Puoi riaccenderlo dalla pagina «Da sola»."
    trovate = await asyncio.to_thread(notate)
    if not trovate:
        return "Per adesso non ho notato niente che ripeti abbastanza spesso da farlo io."
    return {"testo": "Ho notato che " + "; ".join(x["notato"] for x in trovate[:3]) + ". Se vuoi, lo faccio io: scegli nella pagina.", "ui": [{"tipo": "da_sola"}]}
