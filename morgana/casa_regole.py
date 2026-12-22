"""Le automazioni della casa: «quando si apre la porta accendi la luce dell'ingresso», «al tramonto chiudi le tapparelle»,
«se in camera scende sotto i 18 gradi accendi il riscaldamento», «quando c'è movimento di notte avvisami».

Ogni automazione: {"id", "nome" (la frase detta), "quando": {...}, "se": {...}, "fai": [passi], "attiva", "ultima"}.
I passi sono quelli delle scene (comandi immediati, senza cervello online), più «avvisami» e «chiamami». Le cose delicate
(aprire porte e cancelli, accendere una stufa) non ci entrano: vogliono sempre un «sì» dato sul momento.

Girano quando Morgana è aperta sul PC. A un orario passato mentre era spenta non si torna indietro. Le scene «quando esco»
e «quando torno» restano di scene.py; qui passano solo se hanno una condizione («quando torno, se è buio, accendi…»).

Fumo, gas, monossido e acqua non hanno bisogno di automazioni: se un sensore scatta Morgana lo dice subito e chiama.
"""
import asyncio
import json
import logging
import math
import re
import time
import uuid
from datetime import datetime, timedelta, timezone

from . import casa_marche, config, domotica, memoria

log = logging.getLogger("morgana.regole")

MASSIMO = 40
OGNI = 10  # secondi tra un'occhiata e l'altra ai sensori
RIPOSO = 60  # la stessa automazione non riparte prima di un minuto
GIORNI = ("lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica")
_viste: dict[str, object] = {}  # com'era l'ultima volta: si parte solo quando cambia
_da_quando: dict[str, float] = {}  # da quando una condizione che dura («aperta da 10 minuti») è vera
_allarmi: dict[str, float] = {}
_giro = {"prima": 0.0}


# --- L'elenco -----------------------------------------------------------------------------------------------------------
def regole() -> list[dict]:
    try:
        d = json.loads(memoria.leggi("casa_regole") or "[]")
        return d if isinstance(d, list) else []
    except ValueError:
        return []


def _salva(elenco: list[dict]):
    memoria.imposta("casa_regole", json.dumps(elenco, ensure_ascii=False))


def attiva(ident: str, si: bool) -> bool:
    elenco = regole()
    r = next((r for r in elenco if r["id"] == ident), None)
    if r:
        r["attiva"] = bool(si)
        _viste.pop(ident, None)
        _salva(elenco)
    return bool(r)


def togli(ident: str) -> dict | None:
    elenco = regole()
    r = next((r for r in elenco if r["id"] == ident), None)
    if r:
        _salva([x for x in elenco if x["id"] != ident])
        _viste.pop(ident, None)
    return r


def cerca(testo: str) -> dict | None:
    """L'automazione di cui parla («togli l'automazione della porta»): quella con più parole in comune."""
    chieste = domotica._parole(testo) - {"automazione", "automazioni", "regola", "quando", "se"}
    voti = [(len(chieste & domotica._parole(r["nome"])), r) for r in regole()]
    migliori = [r for v, r in voti if v and v == max(x for x, _ in voti)]
    return migliori[0] if len(migliori) == 1 else None


# --- Il sole: calcolato qui, funziona anche senza internet ------------------------------------------------------------------
def _luogo() -> tuple[float, float]:
    try:
        d = json.loads(memoria.leggi("casa_luogo") or "{}")
        if d.get("citta") == config.CITTA_METEO:
            return float(d["lat"]), float(d["lon"])
    except (ValueError, KeyError, TypeError):
        pass
    return 41.9, 12.5  # il centro dell'Italia, finché non si sa la città


async def _impara_luogo():
    try:
        if json.loads(memoria.leggi("casa_luogo") or "{}").get("citta") == config.CITTA_METEO:
            return
        r = await casa_marche._get("https://geocoding-api.open-meteo.com/v1/search?count=1&language=it&name="
                                   + casa_marche.quote(config.CITTA_METEO.split(",")[0].strip()), 10)
        x = r["results"][0]
        memoria.imposta("casa_luogo", json.dumps({"citta": config.CITTA_METEO, "lat": x["latitude"], "lon": x["longitude"]}))
    except Exception as e:  # noqa: BLE001
        log.info("Città non trovata per alba e tramonto: %s", type(e).__name__)


def sole(giorno: datetime, luogo: tuple[float, float] | None = None) -> tuple[datetime, datetime]:
    """(alba, tramonto) di quel giorno, nell'ora del PC: la formula classica, precisa a un paio di minuti."""
    lat, lon = luogo or _luogo()
    mezzogiorno = giorno.replace(hour=12, minute=0, second=0, microsecond=0)
    n = mezzogiorno.timetuple().tm_yday
    b = 2 * math.pi * (n - 81) / 364
    eq = 9.87 * math.sin(2 * b) - 7.53 * math.cos(b) - 1.5 * math.sin(b)
    decl = math.radians(23.45) * math.sin(2 * math.pi * (284 + n) / 365)
    cos_h = (math.sin(math.radians(-0.833)) - math.sin(math.radians(lat)) * math.sin(decl)) / (math.cos(math.radians(lat)) * math.cos(decl))
    mezza = timedelta(hours=math.degrees(math.acos(max(-1, min(1, cos_h)))) / 15)
    centro = datetime(giorno.year, giorno.month, giorno.day, 12, tzinfo=timezone.utc) - timedelta(minutes=4 * lon + eq)
    return tuple(t.astimezone().replace(tzinfo=None) for t in (centro - mezza, centro + mezza))


def buio(adesso: datetime | None = None) -> bool:
    adesso = adesso or datetime.now()
    alba, tramonto = sole(adesso)
    return not alba <= adesso <= tramonto


# --- Capire la frase --------------------------------------------------------------------------------------------------------
_X = r"[a-zàèéìòù ]{2,40}?"
_VERBI = (r"accendi|spegni|apri|chiudi|alza|abbassa|metti|ferma|avvia|attiva|riduci|imposta|tira su|tira giù|avvisami|avvertimi|dimmelo|"
          r"chiamami|mandami|scrivimi|fai partire|fai|blocca")
_SE_PAROLE = (r"(?:solo )?(?:se|quando) (?:è|e) (?:buio|notte|giorno)|(?:solo )?di (?:notte|giorno)|(?:solo )?se (?:non )?(?:sono|c è (?:qualcuno|nessuno)) "
              r"(?:a|in) casa|(?:solo )?se non c è nessuno(?: in casa)?|(?:solo )?tra le \d{1,2}(?:[: ]\d{2})? e le \d{1,2}(?:[: ]\d{2})?")
_INIZIO = r"(?:quando|se|appena|ogni volta che|nel caso)"
_DAL = r"(?: (?:da|per) (?:più di |almeno )?(?P<min>\d{1,3}|mezz|un) ?(?P<um>minut[oi]|or[ae]))"
_IN = r"(?: (?:in|nel|nella|nello|nell|del|della|dello|dell|di|al|alla) (?P<x>" + _X + r"))?"
_QUANDO = [(n, re.compile(r)) for n, r in (
    ("ora", r"(?P<g>ogni giorno|tutti i giorni|ogni sera|ogni mattina|ogni notte|tutte le sere|tutte le mattine|nei (?:giorni )?feriali|dal lunedì al venerdì|"
            r"nel (?:week ?end|fine settimana)|ogni (?:lunedì|martedì|mercoledì|giovedì|venerdì|sabato|domenica))(?:,)? (?:alle|all|a) "
            r"(?P<h>\d{1,2}|mezzanotte|mezzogiorno|una)(?:[: .](?P<m>\d{2})| e (?P<mp>mezza|un quarto|\d{1,2}))?"),
    ("sole", r"(?:ogni (?:giorno|sera|mattina) )?(?:(?P<q>\d{1,3} minuti|mezz ora|un ora) (?P<v>prima|dopo) (?:del|dell|il|l) )?(?:al |all |quando arriva il )?(?P<s>tramonto|alba)"),
    ("sole", rf"{_INIZIO} (?P<s2>fa buio|diventa buio|tramonta il sole|sorge il sole|fa giorno)"),
    ("arrivo", rf"{_INIZIO} (?:torno|rientro|arrivo)(?: a casa)?"),
    ("uscita", rf"{_INIZIO} (?:esco|vado via|me ne vado)(?: di casa| da casa)?"),
    ("aperto_da", rf"{_INIZIO} (?P<x>{_X}) (?:resta|rimane|è|sta) (?:ancora )?(?P<st>apert[aoe]|chius[aoe]|acces[aoe]){_DAL}"),
    ("apre", rf"{_INIZIO} (?:si (?P<v>apre|chiude|accende|spegne) (?P<x>{_X})|(?P<x2>{_X}) si (?P<v2>apre|chiude|accende|spegne))"),
    ("apre", rf"{_INIZIO} (?:qualcuno |uno )?(?P<v>apre|chiude|accende|spegne) (?P<x>{_X})"),
    ("movimento", rf"{_INIZIO} (?:c è|rilevi|senti|vedi)(?: del| un| qualche)? moviment[oi]{_IN}"),
    ("movimento", rf"{_INIZIO} (?:qualcuno (?:passa|entra|si muove)|passa qualcuno|c è qualcuno){_IN}"),
    ("valore", rf"{_INIZIO} (?:la |l |il |i |lo )?(?P<k>temperatura|gradi|umidità|umidita|consumo|co2){_IN} "
               r"(?P<verso>scend\w+|va|vanno|è|sono|sal\w+|super\w+|cala\w*)(?: (?P<v3>sotto|sopra|oltre|a più di|a meno di|più di|meno di))?(?: i| gli| il| a)? ?"
               r"(?P<n>\d{1,4})(?:[,.](?P<d>\d))?(?: ?(?:grad[oi]|%|per cento|watt|°))?"),
    ("valore", rf"{_INIZIO} (?:in|nel|nella) (?P<x>{_X}) (?:ci sono|fa|fanno|scende|sale|è) ?(?:a )?(?P<v3>più di|meno di|sotto|sopra)(?: i| gli)? "
               r"(?P<n>\d{1,2})(?:[,.](?P<d>\d))?(?P<k> grad[oi])"),
)]
_PASSO_AVVISA = re.compile(r"(?:avvisami|avvertimi|dimmelo|fammelo sapere|mandami (?:un messaggio|una notifica|un avviso)|scrivimi)(?: (?P<che>.{2,120}))?")
_PASSO_CHIAMA = re.compile(r"(?:chiamami|telefonami|fammi squillare il telefono)(?: (?P<che>.{2,120}))?")
_MISURE_X = {"temperatura": "temperatura", "gradi": "temperatura", "umidità": "umidita", "umidita": "umidita", "consumo": "potenza", "co2": "co2"}


def _norma(testo: str) -> str:
    t = re.sub(r"\bmorgana\b", " ", (testo or "").lower().replace("’", " ").replace("'", " "))
    t = re.sub(r"[^\w\sàèéìòù%,:.°]", " ", t)
    return re.sub(r"\s+", " ", re.sub(r"\s*,\s*", ", ", t)).strip(" ,.")


class NonCapito(ValueError):
    """Il testo è già la domanda da fare all'utente."""


def _uno(parole: str, vanno_bene, cosa: str) -> str:
    """L'id del dispositivo di cui parla. Senza nome va bene uno qualunque di quel genere («quando c'è movimento»)."""
    adatti = [d for d in domotica.dispositivi() if vanno_bene(d)]
    if not adatti:
        raise NonCapito(f"in casa non c'è ancora {cosa}")
    chiesto = domotica._parole(parole)
    if not chiesto:
        return ""
    punti = [(len(chiesto & (domotica._parole(d["nome"]) | domotica._parole(d["stanza"]))), d) for d in adatti]
    top = max(p for p, _ in punti)
    migliori = [d for p, d in punti if p == top and p]
    if not migliori:
        raise NonCapito(f"non trovo «{parole.strip()}» tra: {', '.join(domotica.nome_pieno(d) for d in adatti)}")
    if len(migliori) > 1:
        raise NonCapito(f"quale? {', '.join(domotica.nome_pieno(d) for d in migliori)}")
    return migliori[0]["id"]


def _minuti(n: str, unita: str) -> int:
    return (30 if n == "mezz" else 1 if n == "un" else int(n)) * (60 if unita.startswith("or") and n != "mezz" else 1)


def capisci_quando(testo: str) -> dict | None:
    """«quando si apre la porta» → {"tipo": "stato", "dispositivo", "attivo": True}. None = non è un «quando»."""
    t = _norma(testo).replace(",", "")
    for nome, espressione in _QUANDO:
        m = espressione.fullmatch(t)
        if not m:
            continue
        g = m.groupdict()
        if nome == "ora":
            h = {"mezzanotte": 0, "mezzogiorno": 12, "una": 1}.get(g["h"]) if not g["h"].isdigit() else int(g["h"])
            mi = int(g["m"]) if g.get("m") else {"mezza": 30, "un quarto": 15}.get(g.get("mp") or "") or int(g.get("mp") or 0)
            if "sera" in g["g"] and 5 <= h <= 11 or "notte" in g["g"] and 9 <= h <= 11:
                h += 12  # «ogni sera alle 8» = le 20
            if h > 23 or mi > 59:
                return None
            giorni = [0, 1, 2, 3, 4] if "feriali" in g["g"] or "venerdì" in g["g"] and "lunedì" in g["g"] else [5, 6] if re.search("week|fine", g["g"]) \
                else [i for i, x in enumerate(GIORNI) if x in g["g"]]
            return {"tipo": "ora", "ora": f"{h:02d}:{mi:02d}", "giorni": giorni}
        if nome == "sole":
            quale = "alba" if (g.get("s") or g.get("s2")) in ("alba", "sorge il sole", "fa giorno") else "tramonto"
            q = g.get("q") or ""
            minuti = 30 if q.startswith("mezz") else 60 if q.startswith("un") else int(re.sub(r"\D", "", q) or 0)
            return {"tipo": "sole", "quale": quale, "minuti": -minuti if g.get("v") == "prima" else minuti}
        if nome in ("arrivo", "uscita"):
            return {"tipo": nome}
        if nome == "movimento":
            return {"tipo": "stato", "attivo": True, "misura": "movimento",
                    "dispositivo": _uno(g.get("x") or "", lambda d: d.get("misura") in ("movimento", "presenza"), "un sensore di movimento")}
        if nome in ("apre", "aperto_da"):
            v, x = g.get("v") or g.get("v2") or g.get("st"), g.get("x") or g.get("x2")
            acceso = v[:3] in ("acc", "spe")
            ident = _uno(x, (lambda d: d["tipo"] in ("luce", "presa", "clima")) if acceso else
                         (lambda d: d.get("misura") in ("porta", "finestra") or d["tipo"] in ("varco", "serranda")),
                         "un dispositivo che possa dirmelo" if acceso else "un sensore su porte o finestre")
            esito = {"tipo": "stato", "dispositivo": ident, "attivo": v[:3] in ("acc", "apr", "ape")}
            return esito | ({"minuti": _minuti(g["min"], g["um"])} if g.get("min") else {})
        k = (g.get("k") or "").strip()
        misura = _MISURE_X.get("temperatura" if k.startswith("grad") else k, "temperatura")
        parole = f"{g.get('verso') or ''} {g.get('v3') or ''}"
        sotto = bool(re.search(r"sotto|meno|scend|cala", parole)) and "sopra" not in parole
        ident = _uno(g.get("x") or "", lambda d: d.get("misura") == misura or (misura == "temperatura" and d["tipo"] == "clima")
                     or (misura == "potenza" and d["tipo"] in ("luce", "presa")), f"qualcosa che misuri {'i consumi' if misura == 'potenza' else 'la ' + misura}")
        if not ident:  # più termometri e nessuna stanza detta: serve sapere quale
            adatti = [d for d in domotica.dispositivi() if d.get("misura") == misura or (misura == "temperatura" and d["tipo"] == "clima")]
            if len(adatti) != 1:
                raise NonCapito("in quale stanza? " + ", ".join(domotica.nome_pieno(d) for d in adatti))
            ident = adatti[0]["id"]
        return {"tipo": "valore", "dispositivo": ident, "misura": misura, "sotto" if sotto else "sopra": float(f"{g['n']}.{g.get('d') or 0}")}
    return None


def capisci_se(testo: str) -> dict:
    t = _norma(testo)
    se = {}
    if re.search(r"buio|notte", t):
        se["buio"] = True
    elif re.search(r"\bgiorno\b", t):
        se["buio"] = False
    if re.search(r"nessuno|non sono", t):
        se["in_casa"] = False
    elif re.search(r"(sono|qualcuno) (a|in) casa", t):
        se["in_casa"] = True
    m = re.search(r"tra le (\d{1,2})(?:[: ](\d{2}))? e le (\d{1,2})(?:[: ](\d{2}))?", t)
    if m and int(m[1]) < 24 and int(m[3]) < 25:
        se["dalle"], se["alle"] = f"{int(m[1]):02d}:{m[2] or '00'}", f"{int(m[3]) % 24:02d}:{m[4] or '00'}"
    return se


def _passo(p: str) -> str:
    """Perché questo passo non può stare in un'automazione (vuoto = va bene)."""
    from . import casa_voce, comandi_rapidi, scene

    t = _norma(p)
    if _PASSO_AVVISA.fullmatch(t) or _PASSO_CHIAMA.fullmatch(t):
        return ""
    if scene.trova(t):
        return ""
    frase = comandi_rapidi.pulisci(p)
    a = casa_voce.capisci(frase, senza_casa=True)
    m = comandi_rapidi.DOMOTICA.fullmatch(frase)
    if (a and a.get("tipo") == "varco" and a["azione"] == "apri") or (
            domotica.RISCHIOSE.search(domotica._semplice(frase)) and re.match(r"(ri)?accend|metti", frase)):
        return "per sicurezza vuole sempre un tuo «sì»"
    if not scene.classifica_passo(p):
        return "non è una cosa che posso fare da sola"
    if a and not domotica.trova(a.get("dispositivo", ""), a.get("stanza", ""), a.get("tipo", ""), a.get("tutti", False)):
        return "in casa non c'è"
    if m and not a:
        dove = re.sub(r"^(del|della|dello|dell|dei|delle|in|nel|nella|di|a|al|alla) ", "", (m["dove"] or "").strip())
        if not domotica.trova(m["cosa"], "" if "casa" in dove or "stanze" in dove else dove, "", bool(m["tutti"])):
            return "in casa non c'è"
    return ""


def dividi(testo: str) -> list[str]:
    pezzi = re.split(rf"\s*(?:,|;|\be poi\b|\bpoi\b|\be (?=(?:{_VERBI})\b))\s*", _norma(testo))
    return [p.strip(" .,") for p in pezzi if p and p.strip(" .,")]


def crea(quando: str, fai, se: str = "", nome: str = "") -> dict:
    """Crea l'automazione o alza NonCapito con la domanda da fare."""
    q = capisci_quando(quando)
    if not q:
        raise NonCapito("non ho capito quando deve partire: prova con «quando si apre la porta», «al tramonto», «ogni sera alle 23», "
                        "«quando c'è movimento in corridoio» o «se la temperatura scende sotto 18»")
    passi = [x for p in (fai if isinstance(fai, list) else [fai]) for x in dividi(str(p))][:8]
    if not passi:
        raise NonCapito("cosa devo fare quando succede?")
    for p in passi:
        motivo = _passo(p)
        if motivo:
            raise NonCapito(f"«{p}»: {motivo}")
    elenco = regole()
    if len(elenco) >= MASSIMO:
        raise NonCapito(f"ci sono già {MASSIMO} automazioni: prima togline una")
    titolo = re.sub(r"\s+", " ", nome or f"{quando}{' ' + se if se else ''}: {', '.join(passi)}").strip()[:140]
    r = {"id": uuid.uuid4().hex[:8], "nome": titolo[:1].upper() + titolo[1:], "quando": q, "se": capisci_se(se), "fai": passi,
         "attiva": True, "creata": time.time(), "ultima": 0}
    gemella = next((x for x in elenco if x["quando"] == q and x["se"] == r["se"] and x["fai"] == passi), None)
    if gemella:
        return gemella
    elenco.append(r)
    _salva(elenco)
    log.info("Automazione creata: %s", r["nome"])
    return r


def smonta(testo: str) -> tuple[str, str, str] | None:
    """«quando si apre la porta, se è buio, accendi la luce» → (quando, se, fai); anche con il comando davanti."""
    t = _norma(testo)
    forme = (rf"(?P<q>.+?),? (?:(?P<se>{_SE_PAROLE}),? )?(?P<fai>(?:{_VERBI})\b.+)",
             rf"(?:(?P<se>{_SE_PAROLE}),? )?(?P<q>(?:{_INIZIO}|al|all|ogni|mezz|un ora|\d+ minuti)\b.+?),? (?P<fai>(?:{_VERBI})\b.*)",
             rf"(?P<fai>(?:{_VERBI})\b.*?),? (?P<q>(?:{_INIZIO}|al tramonto|all alba|ogni)\b.*?)(?:,? (?P<se>{_SE_PAROLE}))?")
    for forma in forme:
        for m in [re.fullmatch(forma, t)]:
            if not m:
                continue
            try:
                q = capisci_quando(m["q"])
            except NonCapito:
                q = True  # il «quando» è chiaro, manca il dispositivo: la domanda la fa crea()
            if q:
                return m["q"], m["se"] or "", m["fai"]
    return None


def capisci(testo: str) -> tuple[str, str, str] | None:
    """La frase è un'automazione della casa da creare subito? Gli orari restano ai promemoria e «quando esco» alle scene."""
    if len((testo or "").split()) > 40 or not domotica.dispositivi():
        return None
    pezzi = smonta(testo)
    if not pezzi:
        return None
    try:
        q = capisci_quando(pezzi[0])
    except NonCapito:
        q = {"tipo": "?"}
    if not q or q["tipo"] == "ora" or (q["tipo"] in ("arrivo", "uscita") and not pezzi[1]):
        return None
    # deve c'entrare la casa: «quando c'è movimento avvisami» sì, «al tramonto metti la musica» lo decide il cervello
    if q["tipo"] in ("sole", "arrivo", "uscita") and not domotica.tipi_da_parole(pezzi[2]):
        return None
    if q["tipo"] == "?" and not domotica.tipi_da_parole(pezzi[2]) and not domotica.tipi_da_parole(pezzi[0]):
        return None
    return pezzi


def descrivi(r: dict) -> str:
    """«🚪 Quando si apre Porta ingresso (se è buio) → accendi la luce»."""
    q, per = r["quando"], {d["id"]: d for d in domotica.dispositivi()}
    d = per.get(q.get("dispositivo") or "")
    nome = domotica.nome_pieno(d) if d else ""
    if q["tipo"] == "ora":
        g = q.get("giorni") or []
        testo = f"Alle {q['ora']}" + ("" if not g else " nei giorni feriali" if g == [0, 1, 2, 3, 4] else " nel fine settimana" if g == [5, 6]
                                       else " di " + ", ".join(GIORNI[i] for i in g))
    elif q["tipo"] == "sole":
        testo = (f"{abs(q['minuti'])} minuti {'prima' if q['minuti'] < 0 else 'dopo'} " if q.get("minuti") else "") + (
            "dell'" if q.get("minuti", 0) < 0 and q["quale"] == "alba" else "del " if q.get("minuti", 0) < 0 else
            "l'" if q.get("minuti") and q["quale"] == "alba" else "il " if q.get("minuti") else "all'" if q["quale"] == "alba" else "al ") + q["quale"]
    elif q["tipo"] in ("arrivo", "uscita"):
        testo = "quando torni a casa" if q["tipo"] == "arrivo" else "quando esci di casa"
    elif q["tipo"] == "valore":
        testo = f"quando {nome or 'il sensore'} va {'sotto' if 'sotto' in q else 'sopra'} {domotica._num(q.get('sotto', q.get('sopra')))}"
    elif q.get("misura") == "movimento":
        testo = "quando c'è movimento" + (f" ({nome})" if nome else "")
    else:
        verbi = ("è aperto", "è chiuso") if not d or d["tipo"] in ("sensore", "varco", "serranda") else ("è acceso", "è spento")
        testo = (f"quando {nome or 'il dispositivo'} {verbi[0 if q['attivo'] else 1]} da {q['minuti']} minuti" if q.get("minuti") else
                 f"quando si {'apre' if q['attivo'] else 'chiude'} {nome}" if verbi[0] == "è aperto" else
                 f"quando si {'accende' if q['attivo'] else 'spegne'} {nome}")
    se, extra = r.get("se") or {}, []
    if "buio" in se:
        extra.append("se è buio" if se["buio"] else "se è giorno")
    if "in_casa" in se:
        extra.append("se sei a casa" if se["in_casa"] else "se non sei a casa")
    if se.get("dalle"):
        extra.append(f"tra le {se['dalle']} e le {se['alle']}")
    testo = testo[:1].upper() + testo[1:]
    return testo + (f" ({', '.join(extra)})" if extra else "") + " → " + ", ".join(r["fai"])


def elenco() -> list[dict]:
    ids = {d["id"] for d in domotica.dispositivi()}
    return [{"id": r["id"], "nome": r["nome"], "testo": descrivi(r), "attiva": r.get("attiva", True), "ultima": r.get("ultima") or 0,
             "orfana": bool(r["quando"].get("dispositivo")) and r["quando"]["dispositivo"] not in ids} for r in regole()]


def idee() -> list[str]:
    """Automazioni utili con quello che c'è in casa e che non ci sono ancora: un tocco e si creano."""
    d, gia = domotica.dispositivi(), " ".join(r["nome"].lower() + " " + json.dumps(r["quando"]) for r in regole())
    di = lambda tipo=None, misura=None: [x for x in d if (not tipo or x["tipo"] == tipo) and (not misura or x.get("misura") == misura)]  # noqa: E731
    proposte = []

    def nella(x, tipo):
        return next((y for y in di(tipo) if y["stanza"] and y["stanza"] == x["stanza"]), None)

    if di("serranda") and "tramonto" not in gia:
        proposte.append("Al tramonto chiudi le tapparelle")
    for m in di(misura="movimento"):
        if m["id"] not in gia:
            luce = nella(m, "luce")
            dove = f" in {m['stanza']}" if m["stanza"] else ""
            proposte.append(f"Quando c'è movimento{dove}, se è buio, accendi la luce{dove}" if luce else
                            f"Quando c'è movimento{dove}, se non sono a casa, avvisami")
    for p in di(misura="porta") + di(misura="finestra") + di("varco"):
        if p["id"] not in gia:
            nome = domotica.nome_pieno(p).lower()
            articolo = "l'" if nome[0] in "aeiou" else "la " if nome.split()[0].endswith("a") else "il "
            proposte.append(f"Quando {articolo}{nome} resta apert{'a' if p['tipo'] == 'sensore' else 'o'} da 10 minuti avvisami")
    for t in di(misura="temperatura"):
        if t["id"] not in gia and di("clima"):
            proposte.append(f"Se la temperatura{' in ' + t['stanza'] if t['stanza'] else ''} scende sotto 18 gradi accendi il riscaldamento")
    if di("luce") and "alba" not in gia:
        proposte.append("All'alba spegni tutte le luci")
    buone = []
    for p in proposte:
        pezzi = smonta(p)
        try:
            if pezzi and capisci_quando(pezzi[0]) and not any(_passo(x) for x in dividi(pezzi[2])):
                buone.append(p)
        except NonCapito:
            continue
    return buone[:3]


# --- Farle partire -----------------------------------------------------------------------------------------------------------
def _in_casa() -> bool | None:
    try:
        return bool(json.loads(memoria.leggi("dove_marco") or "{}").get("casa", None)) if memoria.leggi("dove_marco") else None
    except ValueError:
        return None


def _condizioni(se: dict, adesso: datetime) -> bool:
    if "buio" in se and buio(adesso) != se["buio"]:
        return False
    if "in_casa" in se:
        qui = _in_casa()
        if (qui if qui is not None else True) != se["in_casa"]:  # se il telefono non lo dice, si suppone in casa
            return False
    if se.get("dalle"):
        ora = adesso.strftime("%H:%M")
        dentro = se["dalle"] <= ora < se["alle"] if se["dalle"] <= se["alle"] else ora >= se["dalle"] or ora < se["alle"]
        if not dentro:
            return False
    return True


def _vero(d: dict, s: dict) -> bool | None:
    """Il «sì/no» di un dispositivo per le automazioni: aperto, acceso, movimento."""
    if not s.get("raggiungibile"):
        return None
    if d["tipo"] == "sensore":
        return s.get("attivo")
    if d["tipo"] == "varco":
        return s.get("aperto")
    if d["tipo"] == "serranda":
        return None if s.get("posizione") is None else s["posizione"] > 0
    return s.get("acceso")


def _scattata(r: dict, stati: dict, adesso: datetime, prima: datetime) -> bool:
    """È il momento? Solo quando qualcosa cambia: chi era già aperto quando Morgana si accende non fa partire niente."""
    q = r["quando"]
    if q["tipo"] in ("ora", "sole"):
        if q["tipo"] == "ora":
            if q.get("giorni") and adesso.weekday() not in q["giorni"]:
                return False
            h, m = (int(x) for x in q["ora"].split(":"))
            quando = adesso.replace(hour=h, minute=m, second=0, microsecond=0)
        else:
            quando = sole(adesso)[0 if q["quale"] == "alba" else 1] + timedelta(minutes=q.get("minuti") or 0)
        return prima < quando <= adesso and adesso - quando < timedelta(minutes=3)
    if q["tipo"] not in ("stato", "valore"):
        return False
    tutti = [(d, s) for d, s in stati.values() if d["id"] == q["dispositivo"] or (
        not q["dispositivo"] and d.get("misura") in ("movimento", "presenza"))]
    if q["tipo"] == "valore":
        d, s = tutti[0] if tutti else ({}, {})
        v = s.get("valore", s.get("temperatura") if q.get("misura") == "temperatura" else s.get("potenza"))
        if not s.get("raggiungibile") or v is None:
            return False
        soglia, sotto = q.get("sotto", q.get("sopra")), "sotto" in q
        era = _viste.get(r["id"])
        ora = v < soglia if sotto else v > soglia
        if era and not ora and abs(v - soglia) < max(0.3, soglia * 0.02):
            ora = True  # sul confine il termometro balla: si riarma solo quando se n'è allontanato
    else:
        letture = [x for x in (_vero(d, s) for d, s in tutti) if x is not None]
        if not letture:
            return False
        ora, era = any(letture) == q["attivo"], _viste.get(r["id"])
        if q.get("minuti"):  # deve durare
            if not ora:
                _da_quando.pop(r["id"], None)
            elif r["id"] not in _da_quando:
                _da_quando[r["id"]] = adesso.timestamp()
            ora = ora and adesso.timestamp() - _da_quando[r["id"]] >= q["minuti"] * 60
            _viste[r["id"]] = ora
            return ora and not era
    _viste[r["id"]] = ora
    return ora and era is False


async def esegui(r: dict) -> str:
    """Fa i passi e segna quando. Restituisce cosa ha fatto (per il pannello e il registro)."""
    from . import avvisi, comandi_rapidi, scene, strumenti

    ctx = strumenti.Contesto("pc", config.NOME_UTENTE, "proprietario")
    fatti, non_fatti = [], []
    per_cosa = descrivi(r).split(" → ")[0]
    for p in r["fai"]:
        t = _norma(p)
        try:
            avvisa, chiama = _PASSO_AVVISA.fullmatch(t), _PASSO_CHIAMA.fullmatch(t)
            if avvisa or chiama:
                che = re.sub(r"^(che|di|se|quando) ", "", ((avvisa or chiama)["che"] or "").strip())
                testo = f"🏠 {che[:1].upper() + che[1:] if che else per_cosa}."
                await avvisi.notifica(testo, "casa", telefono="chiamata" if chiama else "importante", detto=testo[2:].strip())
                fatti.append(p)
                continue
            if _passo(p):  # nel frattempo è diventata una cosa delicata, o il dispositivo non c'è più
                non_fatti.append(p)
                continue
            if scene.trova(t):
                esito = await scene.esegui(t, ctx)
            else:
                esito = await comandi_rapidi.esegui(*scene.classifica_passo(p), ctx=ctx)
            esito = esito.get("testo") if isinstance(esito, dict) else esito
            (non_fatti if not esito or str(esito).startswith("NON FATTO") else fatti).append(p)
        except Exception as e:  # noqa: BLE001
            log.warning("Automazione «%s», passo «%s»: %s", r["nome"], p, e)
            non_fatti.append(p)
    tutte = regole()
    for x in tutte:
        if x["id"] == r["id"]:
            x["ultima"] = time.time()
            _salva(tutte)
    log.info("Automazione «%s»: fatto %s, non riuscito %s", r["nome"], fatti, non_fatti)
    if non_fatti and time.time() - _allarmi.get("fallita" + r["id"], 0) > 6 * 3600:
        _allarmi["fallita" + r["id"]] = time.time()
        await avvisi.notifica(f"🏠 L'automazione «{r['nome']}» non è riuscita a: {', '.join(non_fatti)}.", "casa", parla=False)
    await avvisi.invia_a_tutti({"tipo": "casa"})
    return ("Fatto: " + ", ".join(fatti) + ". " if fatti else "") + ("Non riuscito: " + ", ".join(non_fatti) + "." if non_fatti else "")


async def evento(tipo: str):
    """Il telefono è arrivato a casa o è uscito (cellulare.casa_cambiata)."""
    for r in regole():
        if r.get("attiva", True) and r["quando"]["tipo"] == tipo and _condizioni(r.get("se") or {}, datetime.now()):
            await esegui(r)


async def _controlla_allarmi(stati: dict):
    """Fumo, gas, monossido, acqua: lo dice e fa squillare il telefono, anche di notte. Poi ogni 10 minuti finché dura."""
    from . import avvisi

    for d, s in stati.values():
        if d.get("misura") not in casa_marche.ALLARMI or not s.get("raggiungibile"):
            continue
        if not s.get("attivo"):
            if _allarmi.pop(d["id"], None):
                await avvisi.notifica(f"✅ {domotica.nome_pieno(d)}: allarme finito.", "casa", telefono="importante")
            continue
        if time.time() - _allarmi.get(d["id"], 0) < 600:
            continue
        _allarmi[d["id"]] = time.time()
        cosa = {"fumo": "C'è fumo", "gas": "C'è una fuga di gas", "monossido": "C'è monossido di carbonio", "acqua": "C'è una perdita d'acqua"}[d["misura"]]
        dove = f" in {d['stanza']}" if d["stanza"] else f" ({d['nome']})"
        consiglio = {"fumo": " Esci e chiama il 112.", "gas": " Apri le finestre, non accendere niente, esci e chiama il 112.",
                     "monossido": " Esci subito all'aria aperta e chiama il 112.", "acqua": " Chiudi il rubinetto generale."}[d["misura"]]
        prova = " (sensore di prova)" if d["driver"] == "prova" else ""
        await avvisi.notifica(f"🚨 {cosa}{dove}!{consiglio}{prova}", "allarme", telefono="chiamata" if not prova else None,
                              detto=f"Attenzione: {cosa.lower()}{dove}.{consiglio}")


async def giro(adesso: datetime | None = None):
    adesso = adesso or datetime.now()
    prima = datetime.fromtimestamp(_giro["prima"]) if _giro["prima"] else adesso
    _giro["prima"] = adesso.timestamp()
    attive = [r for r in regole() if r.get("attiva", True)]
    dispositivi = domotica.dispositivi()
    servono = {r["quando"].get("dispositivo") for r in attive if r["quando"]["tipo"] in ("stato", "valore")}
    da_leggere = [d for d in dispositivi if d["id"] in servono or d.get("misura") in casa_marche.ALLARMI
                  or ("" in servono and d.get("misura") in ("movimento", "presenza"))]
    letti = {}
    if da_leggere:
        letti = {d["id"]: (d, s) for d, s in zip(da_leggere, await casa_marche.stati(da_leggere))}
        await _controlla_allarmi(letti)
    for r in attive:
        try:
            if _scattata(r, letti, adesso, prima) and adesso.timestamp() - (r.get("ultima") or 0) > RIPOSO \
                    and _condizioni(r.get("se") or {}, adesso):
                await esegui(r)
        except Exception:  # noqa: BLE001
            log.exception("Automazione «%s»", r.get("nome"))


async def ciclo():
    """Senza automazioni e senza sensori di allarme non chiede niente a nessuno."""
    await asyncio.sleep(20)
    luogo = False
    while True:
        try:
            if regole() and not luogo:
                await _impara_luogo()
                luogo = True
            await giro()
        except Exception:  # noqa: BLE001
            log.exception("Automazioni della casa")
        await asyncio.sleep(OGNI)
