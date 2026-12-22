"""La casa: luci, serrande e tapparelle, prese, clima, porte e cancelli, sensori.

Chi non ha ancora dispositivi può cominciare con i moduli **Shelly** (si mettono dietro gli interruttori e i pulsanti
delle tapparelle che ci sono già): si comandano dentro casa, dal Wi-Fi, senza app, senza account e senza abbonamenti, e
funzionano anche se internet cade. Come si parla con ogni marca lo sa casa_marche.py. Per provare tutto da subito ci
sono i dispositivi **di prova** (finti: vivono solo qui, nel pannello 🏠 Casa).

Ogni dispositivo: {"id", "nome", "stanza", "tipo": luce|serranda|presa|clima|varco|sensore, "driver", "indirizzo",
"canale", "gen", e se servono "comp", "entita", "sa", "misura", "modi"}. Stanno nella memoria («domotica»).
Chi può comandarli lo decidono i permessi (vedi permessi.py). Le cose delicate (aprire una porta o un cancello,
accendere una stufa o un ferro da stiro) vogliono sempre un «sì» e non entrano mai nelle automazioni.
"""
import asyncio
import json
import logging
import re
import unicodedata
import uuid

from . import casa_marche, memoria
from .casa_marche import BIANCHI, COLORI, MISURE, NonSiPuo

log = logging.getLogger("morgana.domotica")

TIPI = {"luce": "💡", "serranda": "🪟", "presa": "🔌", "clima": "🌡️", "varco": "🚪", "sensore": "📟"}
CATEGORIA = {"luce": "luci", "serranda": "serrande", "presa": "prese", "clima": "clima", "varco": "varchi"}
NOMI_TIPI = {"luce": "Luce", "serranda": "Tapparella", "presa": "Presa", "clima": "Termostato", "varco": "Cancello",
             "sensore": "Sensore"}
# come si chiamano a voce (prima la parola giusta)
SINONIMI = {
    "luce": r"luc[ei]|lampad\w*|lampadari\w*|faretti|faretto|led|plafonier\w*|abat jour|piantan\w*|strisc[ei]\w*",
    "serranda": r"serrand\w*|tapparell\w*|persian\w*|avvolgibil\w*|tend\w* da sole|tend\w*|scur\w*|imposte?",
    "clima": r"clima|termostat\w*|riscaldament\w*|condizionator\w*|climatizzator\w*|aria condizionata|caldaia|termosifon\w*|"
             r"calorifer\w*|valvol\w*|pompa di calore",
    "varco": r"cancell[oi]|garage|box|porton[ei]|serratur[ae]|porta blindata|porta d ingresso|porta di casa",
    "presa": r"pres[ae]|ciabatt\w*|stufett\w*|stufa|ventilator\w*|condizionator\w*|deumidificator\w*|"
             r"macchin\w* del caff\w*|bollitor\w*|caricator\w*",
    "sensore": r"sensor[ei]|temperatura|gradi|umidita|consum\w*|corrente|port[ae]|finestr[ae]|movimento|fumo|gas|allagament\w*",
}
# accese senza nessuno davanti sono un pericolo: si accendono solo con un «sì», mai da sole
RISCHIOSE = re.compile(r"\b(stuf\w*|forn\w*|ferro da stiro|piastr\w*|fornell\w*|friggitric\w*|griglia|barbecue|camino|"
                       r"termocopert\w*|scaldin\w*)\b")
AZIONI_PER_TIPO = {
    "luce": ("accendi", "spegni", "alterna", "luminosita", "piu", "meno", "colore", "bianco"),
    "presa": ("accendi", "spegni", "alterna"), "serranda": ("apri", "chiudi", "ferma", "posizione"),
    "clima": ("accendi", "spegni", "temperatura", "piu", "meno", "modo"), "varco": ("apri", "chiudi", "ferma"),
    "sensore": ()}
MODI = ("caldo", "freddo", "automatico", "deumidifica", "ventola")


# --- L'elenco -------------------------------------------------------------------------------------------------------
def dispositivi() -> list[dict]:
    try:
        d = json.loads(memoria.leggi("domotica") or "[]")
        return d if isinstance(d, list) else []
    except ValueError:
        return []


def _salva(elenco: list[dict]):
    memoria.imposta("domotica", json.dumps(elenco, ensure_ascii=False))


def _pulito(testo, massimo: int) -> str:
    """I nomi arrivano anche dai dispositivi: una riga corta, senza simboli."""
    return re.sub(r"\s+", " ", re.sub(r"[^\w àèéìòùÀÈÉÌÒÙ'’.&/+-]", " ", str(testo or ""))).strip()[:massimo]


def aggiungi(nome: str, stanza: str, tipo: str, driver: str = "prova", indirizzo: str = "", canale: int = 0,
             gen: int = 2, **altro) -> dict:
    if tipo not in TIPI:
        raise ValueError("tipo sconosciuto: luce, serranda, presa, clima, varco o sensore")
    if driver not in casa_marche.NOMI:
        raise ValueError("marca sconosciuta")
    if driver != "prova":
        indirizzo = casa_marche.indirizzo_di_casa(indirizzo)  # mai un indirizzo su internet
    if driver in casa_marche.PONTI and not re.fullmatch(r"[\w.]{1,120}", str(altro.get("entita") or "")):
        raise ValueError("dispositivo del ponte non valido")
    if tipo == "sensore" and altro.get("misura") not in MISURE:
        raise ValueError("cosa misura questo sensore?")
    nuovo = {"id": uuid.uuid4().hex[:8], "nome": _pulito(nome, 40) or NOMI_TIPI[tipo], "stanza": _pulito(stanza, 30),
             "tipo": tipo, "driver": driver, "indirizzo": indirizzo.strip(), "canale": int(canale or 0), "gen": int(gen or 2)}
    if altro.get("comp") and re.fullmatch(r"[a-z]{2,12}", str(altro["comp"])):
        nuovo["comp"] = altro["comp"]
    if altro.get("entita"):
        nuovo["entita"] = str(altro["entita"])
    if tipo == "luce":
        nuovo["sa"] = [s for s in ("luminosita", "colore", "bianco") if s in (altro.get("sa") or [])]
    if tipo == "clima":
        nuovo["modi"] = [m for m in MODI if m in (altro.get("modi") or [])]
    if tipo == "sensore":
        nuovo["misura"] = altro["misura"]
    elenco = dispositivi()
    elenco.append(nuovo)
    _salva(elenco)
    return nuovo


def modifica(ident: str, **cambi) -> dict | None:
    elenco = dispositivi()
    for d in elenco:
        if d["id"] == ident:
            if cambi.get("nome") is not None:
                d["nome"] = _pulito(cambi["nome"], 40) or d["nome"]
            if cambi.get("stanza") is not None:
                d["stanza"] = _pulito(cambi["stanza"], 30)
            # una luce può essere in realtà una presa, o il relè dell'apricancello: lo sa chi l'ha montata
            if cambi.get("tipo") in ("luce", "presa", "varco") and d["tipo"] in ("luce", "presa", "varco"):
                d["tipo"] = cambi["tipo"]
            _salva(elenco)
            return d
    return None


def togli(ident: str) -> bool:
    elenco = dispositivi()
    nuovi = [d for d in elenco if d["id"] != ident]
    _salva(nuovi)
    casa_marche._prova.pop(ident, None)
    return len(nuovi) < len(elenco)


CASA_DI_PROVA = (
    ("Luce", "soggiorno", "luce", {"sa": ["luminosita", "colore", "bianco"]}), ("Luce", "cucina", "luce", {}),
    ("Luce", "camera", "luce", {"sa": ["luminosita", "bianco"]}), ("Tapparella", "soggiorno", "serranda", {}),
    ("Tapparella", "camera", "serranda", {}), ("Macchina del caffè", "cucina", "presa", {}),
    ("Termostato", "soggiorno", "clima", {"modi": ["caldo", "freddo", "automatico"]}),
    ("Porta", "ingresso", "sensore", {"misura": "porta"}), ("Movimento", "corridoio", "sensore", {"misura": "movimento"}),
    ("Temperatura", "camera", "sensore", {"misura": "temperatura"}), ("Cancello", "", "varco", {}))


def aggiungi_prova() -> list[dict]:
    """Una casa di prova, per provare a voce e dal pannello prima di comprare i dispositivi veri."""
    esistenti = {(d["nome"], d["stanza"]) for d in dispositivi()}
    return [aggiungi(nome, stanza, tipo, "prova", **altro) for nome, stanza, tipo, altro in CASA_DI_PROVA
            if (nome, stanza) not in esistenti]


def togli_prova() -> int:
    elenco = dispositivi()
    _salva([d for d in elenco if d["driver"] != "prova"])
    return sum(d["driver"] == "prova" for d in elenco)


# --- Parlare con i dispositivi ----------------------------------------------------------------------------------------
def icona(d: dict) -> str:
    return MISURE[d["misura"]][0] if d["tipo"] == "sensore" and d.get("misura") in MISURE else TIPI.get(d["tipo"], "🏠")


def riservato(d: dict) -> bool:
    """Dice se una porta è aperta o se in casa c'è qualcuno: non si racconta a una voce qualunque."""
    return d["tipo"] == "varco" or d.get("misura") in casa_marche.RISERVATE


async def stato(d: dict) -> dict:
    """{"raggiungibile", e quello che serve: acceso, luminosita, rgb, kelvin, posizione (100 = aperta), temperatura,
    obiettivo, modo, aperto, attivo, valore, potenza (watt)}."""
    return await casa_marche.stato(d)


def con_articolo(d: dict) -> str:
    """«il cancello», «la stufetta bagno», «l'applique»: per le domande."""
    nome = nome_pieno(d)
    nome = nome[:1].lower() + nome[1:]
    prima = _semplice(nome).split()[0] if _semplice(nome) else ""
    return ("l'" if prima[:1] in "aeiou" else "lo " if prima[:2] in ("st", "sp", "sc", "sb") and not prima.endswith("a") else
            "la " if prima.endswith("a") or prima in ("luce", "serrature") else "il ") + nome


def delicata(d: dict, azione: str) -> str:
    """Perché questa cosa vuole un «sì» (vuoto = si fa subito)."""
    if d["tipo"] == "varco" and azione == "apri":
        return f"apro {con_articolo(d)}"
    if d["tipo"] == "varco" and azione == "chiudi" and d["driver"] in ("shelly", "tasmota"):
        return f"do un impulso per {con_articolo(d)}"  # un pulsante solo: chiude, ma se è già chiuso apre
    if azione in ("accendi", "alterna") and RISCHIOSE.search(_semplice(d["nome"])):
        return f"accendo {con_articolo(d)}"
    return ""


async def comanda(d: dict, azione: str, valore=None, colore: str = "") -> bool:
    """Fa una cosa con un dispositivo. Le azioni sono in AZIONI_PER_TIPO; `valore`: percentuale o gradi; `colore`: il nome."""
    if azione not in AZIONI_PER_TIPO.get(d["tipo"], ()) and not (azione == "simula" and d["driver"] == "prova"):
        raise NonSiPuo("questo non lo sa fare")
    sa, rgb, kelvin = d.get("sa") or [], None, None
    if azione in ("piu", "meno"):
        s, segno = await stato(d), 1 if azione == "piu" else -1
        if d["tipo"] == "clima":
            azione, valore = "temperatura", float(s.get("obiettivo") or 20) + segno * float(valore or 1)
        else:
            ora = s.get("luminosita") if s.get("acceso") else 0
            azione, valore = "luminosita", max(5, (ora if ora is not None else 50) + segno * int(valore or 25))
    if azione == "luminosita":
        valore = max(0, min(100, int(valore if valore is not None else 50)))
        if "luminosita" not in sa:
            if 0 < valore < 100:
                raise NonSiPuo("si accende e si spegne soltanto: non si può regolare")
            azione = "accendi" if valore else "spegni"
        elif valore == 0:
            azione = "spegni"
    elif azione == "posizione":
        valore = max(0, min(100, int(valore if valore is not None else 50)))
    elif azione == "temperatura":
        s = await stato(d)
        minimo, massimo = max(5.0, float(s.get("minimo") or 5)), min(30.0, float(s.get("massimo") or 30))
        valore = round(max(minimo, min(massimo, float(valore if valore is not None else 20))) * 2) / 2
    elif azione == "modo":
        valore = str(valore or "").lower()
        if valore not in MODI or (d.get("modi") and valore not in d["modi"]):
            raise NonSiPuo("questo modo non ce l'ha" + (f": ha {', '.join(d['modi'])}" if d.get("modi") else ""))
    elif azione in ("colore", "bianco"):
        nome = str(colore or valore or "").lower().strip()
        if nome in BIANCHI or azione == "bianco":
            azione, kelvin = "bianco", BIANCHI.get(nome, 4000)
            if not {"colore", "bianco"} & set(sa):
                raise NonSiPuo("non può cambiare il bianco")
        elif re.fullmatch(r"#[0-9a-f]{6}", nome):
            rgb = tuple(int(nome[i:i + 2], 16) for i in (1, 3, 5))
        else:
            rgb = COLORI.get(nome)
        if not kelvin and "colore" not in sa:
            raise NonSiPuo("non è una luce a colori")
        if not kelvin and not rgb:
            raise NonSiPuo("questo colore non lo conosco: prova rosso, verde, blu, viola, rosa, giallo, arancione o azzurro")
    await casa_marche.comanda(d, azione, valore, rgb, kelvin)
    return True


async def elenco_con_stato(quali: list[dict] | None = None) -> list[dict]:
    elenco = dispositivi() if quali is None else quali
    stati = await casa_marche.stati(elenco)
    return [{**d, **s, "icona": icona(d), "detto": racconta(d, s), "marca": casa_marche.NOMI.get(d["driver"], d["driver"]),
             "delicato": bool(delicata(d, "apri" if d["tipo"] == "varco" else "accendi"))} for d, s in zip(elenco, stati)]


# --- Trovare i dispositivi nella rete di casa (solo quando l'utente lo chiede) -----------------------------------------
STANZE = ("soggiorno", "salotto", "sala da pranzo", "cucina", "camera da letto", "cameretta", "camera", "bagno", "corridoio",
          "ingresso", "studio", "ufficio", "garage", "cantina", "giardino", "balcone", "terrazzo", "veranda", "lavanderia",
          "taverna", "mansarda", "scale", "ripostiglio", "sala")


def stanza_dal_nome(nome: str) -> tuple[str, str]:
    """«Luce Soggiorno» → («Luce», «soggiorno»): come si dice a voce."""
    s = _semplice(nome)
    stanza = next((x for x in STANZE if re.search(rf"\b{x}\b", s)), "")
    if not stanza:
        return nome, ""
    resto = re.sub(rf"[\s_-]*(\b(del|della|dello|dell'|in|di|nel|nella)\s+)?\b{stanza}\b", "", nome, flags=re.I).strip(" -_")
    return resto, stanza


def _chiave(d: dict) -> tuple:
    return (d.get("driver"), d.get("indirizzo"), d.get("entita") or "", d.get("comp") or "", d.get("canale") or 0, d.get("misura") or "")


def _presenta(trovati: list[dict]) -> list[dict]:
    """Quelli nuovi, con un nome e una stanza già proposti."""
    gia, nuovi = {_chiave(d) for d in dispositivi()}, []
    vecchi = {(d.get("driver"), d.get("indirizzo"), d.get("canale") or 0) for d in dispositivi() if not d.get("comp") and not d.get("entita")}
    for t in trovati:
        if t.get("ponte") or t.get("protetto"):
            nuovi.append(t)
            continue
        if _chiave(t) in gia or (t.get("driver") in ("shelly", "tasmota") and t["tipo"] != "sensore"
                                 and (t["driver"], t["indirizzo"], t.get("canale") or 0) in vecchi):
            continue
        nome, stanza = stanza_dal_nome(_pulito(t.get("nome"), 40))
        generico = MISURE[t["misura"]] and t["misura"].replace("umidita", "umidità").replace("_", " ").capitalize() \
            if t["tipo"] == "sensore" else NOMI_TIPI[t["tipo"]]
        nuovi.append(t | {"nome": nome or generico, "stanza": stanza,
                          "icona": icona(t)})
    return nuovi


async def cerca_in_rete(indirizzi: list[str] | None = None) -> list[dict]:
    return _presenta(await casa_marche.cerca(indirizzi))


async def dispositivi_del_ponte(tipo: str) -> list[dict]:
    return _presenta(await casa_marche.dispositivi_del_ponte(tipo))


# --- Capire di quali dispositivi si parla ------------------------------------------------------------------------------
def _semplice(t: str) -> str:
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9%]+", " ", t).strip()


def _plurale(testo: str) -> bool:
    return bool(re.search(r"\b(luci|tapparelle|serrande|persiane|prese|lampade|tende|avvolgibili|faretti|ciabatte|"
                          r"termosifoni|caloriferi|finestre|porte|tutt[ei]|dappertutto|ovunque|casa)\b", _semplice(testo)))


def tipi_da_parole(testo: str) -> list[str]:
    t = _semplice(testo)
    return [tipo for tipo, parole in SINONIMI.items() if re.search(rf"\b({parole})\b", t)]


def tipo_da_parole(testo: str) -> str | None:
    return next(iter(tipi_da_parole(testo)), None)


_VUOTE = {"il", "lo", "la", "i", "gli", "le", "l", "un", "una", "di", "del", "della", "dello", "dell", "dei", "delle", "in", "nel",
          "nella", "a", "al", "alla", "da", "d", "e", "tutte", "tutti", "tutta", "tutto", "casa"}


def _parole(t: str) -> set[str]:
    return {p for p in _semplice(t).split() if p not in _VUOTE}


def trova(dispositivo: str = "", stanza: str = "", tipo: str = "", tutti: bool = False, misura: str = "") -> list[dict]:
    """I dispositivi di cui si parla: per nome, per stanza, per tipo («tutte le luci», «la tapparella della camera»)."""
    elenco = dispositivi()
    candidati = [tipo] if tipo in TIPI else tipi_da_parole(dispositivo) or tipi_da_parole(tipo)
    # la stessa parola può voler dire due cose («condizionatore» = clima, o una presa; «garage» = la porta, o la stanza)
    tipo = next((t for t in candidati if any(d["tipo"] == t for d in elenco)), candidati[0] if candidati else "")
    nome_s, stanza_s = _semplice(dispositivo), _semplice(stanza)
    chiesto = _parole(dispositivo)
    # prima il nome intero, di qualunque tipo: «porta d'ingresso» se un dispositivo si chiama così è quello
    if chiesto and not tutti and not misura:
        interi = [d for d in elenco if (_parole(d["nome"]) | _parole(d["stanza"])) >= chiesto and _parole(d["nome"]) & chiesto
                  and (not stanza_s or stanza_s in _semplice(d["stanza"] + " " + d["nome"]))]
        if interi and len({d["tipo"] for d in interi}) == 1:
            return interi
    scelti = elenco
    if misura:
        scelti = [d for d in scelti if d.get("misura") == misura]
    elif tipo:
        scelti = [d for d in scelti if d["tipo"] == tipo]
    if stanza_s:
        scelti = [d for d in scelti if stanza_s in _semplice(d["stanza"]) or (d["stanza"] and _semplice(d["stanza"]) in stanza_s)
                  or stanza_s in _semplice(d["nome"])]
    if nome_s and not tutti:
        # il nome preciso (es. «macchina del caffè», «lampada del divano»), altrimenti la stanza scritta nel nome
        esatti = [d for d in scelti if _semplice(d["nome"]) in nome_s or nome_s in _semplice(d["nome"])
                  or (d["stanza"] and _semplice(d["stanza"]) in nome_s)]
        nella_stanza = [d for d in esatti if d["stanza"] and re.search(rf"\b{re.escape(_semplice(d['stanza']))}\b", nome_s)]
        if nella_stanza or esatti:
            scelti = nella_stanza or esatti
        elif not tipo and not misura:
            return []  # un nome che non c'è: non vuol dire «tutto»
    return scelti


def categoria_per(a: dict) -> str | None:
    """Il permesso che serve per questa richiesta; None per guardare lo stato (le cose riservate si tolgono dopo)."""
    if (a.get("azione") or "") in ("stato", "elenca", "consumi", "regole", "regola", ""):
        return None
    scelti = trova(a.get("dispositivo") or "", a.get("stanza") or "", a.get("tipo") or "", bool(a.get("tutti")))
    tipi = {d["tipo"] for d in scelti} or ({a.get("tipo")} if a.get("tipo") in TIPI else set())
    if not tipi:
        tipo = tipo_da_parole(a.get("dispositivo") or "")
        tipi = {tipo} if tipo else {"presa"}
    # più tipi insieme: serve il permesso più «forte»
    return next((CATEGORIA[t] for t in ("varco", "serranda", "presa", "clima", "luce") if t in tipi), "prese")


# --- Dirlo in italiano ---------------------------------------------------------------------------------------------------
def nome_pieno(d: dict) -> str:
    return f"{d['nome']} {d['stanza']}".strip()


def _num(v) -> str:
    try:
        return f"{float(v):.1f}".rstrip("0").rstrip(".").replace(".", ",")
    except (TypeError, ValueError):
        return "?"


def racconta(d: dict, s: dict) -> str:
    """Lo stato in due parole: «accesa al 40%», «chiusa», «19,5 gradi, impostato a 21»."""
    if not s.get("raggiungibile"):
        return s.get("perche") or "non risponde"
    tipo = d["tipo"]
    femminile = bool(re.search(r"^\w*(a|ce|ione)\b", _semplice(d["nome"]))) or tipo == "luce"
    if tipo == "serranda":
        pos = s.get("posizione")
        return "posizione sconosciuta" if pos is None else "aperta" if pos >= 100 else "chiusa" if pos <= 0 else f"aperta al {pos}%"
    if tipo == "varco":
        return "stato sconosciuto" if s.get("aperto") is None else ("apert" if s["aperto"] else "chius") + ("a" if femminile else "o")
    if tipo == "clima":
        parti = [f"{_num(s['temperatura'])} gradi"] if s.get("temperatura") is not None else []
        parti.append(f"impostato a {_num(s['obiettivo'])}" if s.get("acceso") and s.get("obiettivo") is not None
                     else "acceso" if s.get("acceso") else "spento")
        return ", ".join(parti)
    if tipo == "sensore":
        icona_, unita, scatta, riposo = MISURE.get(d.get("misura"), ("", "", "attivo", "a riposo"))
        if not unita:
            return scatta if s.get("attivo") else riposo
        if s.get("valore") is None:
            return "nessuna lettura"
        return f"{_num(s['valore'])}" + {"°C": " gradi", "%": "%"}.get(unita, f" {s.get('unita') or unita}")
    testo = ("acces" if s.get("acceso") else "spent") + ("a" if femminile else "o")
    if s.get("acceso") and s.get("luminosita") is not None and s["luminosita"] < 100:
        testo += f" al {s['luminosita']}%"
    if s.get("potenza"):
        testo += f", {_num(s['potenza'])} watt"
    return testo


async def consumi() -> str:
    """«Quanto sto consumando?»: la somma di quello che i dispositivi sanno misurare."""
    elenco = await elenco_con_stato()
    misurati = [(d, float(d["potenza"] if d["tipo"] != "sensore" else d.get("valore") or 0)) for d in elenco
                if d.get("potenza") is not None or (d.get("misura") == "potenza" and d.get("valore") is not None)]
    if not misurati:
        return ("NON FATTO: nessuno dei dispositivi misura i consumi. Li misurano per esempio gli Shelly con «PM» nel nome e "
                "Shelly Plug S.")
    generale = next((x for x in misurati if x[0]["tipo"] == "sensore" and re.search(r"casa|total|general|contator", _semplice(
        nome_pieno(x[0])))), None)
    totale = generale[1] if generale else sum(w for _, w in misurati)
    primi = sorted((x for x in misurati if x[1] >= 1 and x is not generale), key=lambda x: -x[1])[:4]
    return (f"{'In casa' if generale else 'I dispositivi che misuro'} {'stai' if generale else 'stanno'} consumando "
            f"{_num(round(totale))} watt." + (" I più affamati: " + ", ".join(f"{nome_pieno(d)} {_num(round(w))} W" for d, w in primi)
                                             + "." if primi else ""))


_FATTO = {"accendi": "acceso", "spegni": "spento", "alterna": "cambiato", "apri": "aperto", "chiudi": "chiuso", "ferma": "fermato",
          "piu": "alzato", "meno": "abbassato"}


async def esegui(azione: str, dispositivo: str = "", stanza: str = "", tipo: str = "", tutti: bool = False, valore=None,
                 colore: str = "", misura: str = "", nascondi: bool = False, chiedi=None) -> str:
    """Per lo strumento «casa» e i comandi a voce: fa la cosa e lo dice in una frase.
    `nascondi`: chi parla non può sapere se porte e finestre sono aperte. `chiedi(descrizione, funzione)`: prepara il «sì»
    per le cose delicate (senza, non si fanno)."""
    if not dispositivi():
        return ("NON FATTO: in casa non ci sono ancora dispositivi collegati a Morgana. Spiegagli che può aggiungerli dal "
                "pannello 🏠 Casa (🔎 Cerca in casa trova Shelly, Tasmota, WLED, Yeelight, Philips Hue e Home Assistant; con "
                "🧪 Di prova prova subito, senza comprare niente).")
    if azione == "elenca":
        return "Dispositivi di casa: " + "; ".join(f"{icona(d)} {d['nome']}{' (' + d['stanza'] + ')' if d['stanza'] else ''}"
                                                   for d in dispositivi() if not (nascondi and riservato(d)))
    if azione == "consumi":
        return await consumi()
    if azione == "bianco" and not colore:
        colore = "neutro"
    if valore is None and azione in ("posizione", "luminosita", "temperatura"):
        valore = 20 if azione == "temperatura" else 50
    scelti = trova(dispositivo, stanza, tipo, tutti, misura)
    if misura == "temperatura" and azione == "stato":  # anche il termostato sa quanti gradi ci sono
        scelti += [d for d in trova("", stanza, "clima", True) if d not in scelti]
    if not scelti:
        nomi = ", ".join(nome_pieno(d) for d in dispositivi() if not (nascondi and riservato(d)))
        return f"NON FATTO: non trovo quel dispositivo. Quelli che ci sono: {nomi}. Chiedi quale intende."
    if azione == "stato":
        if nascondi:
            scelti = [d for d in scelti if not riservato(d)]
            if not scelti:
                return "NON FATTO: chi sta parlando non ha il permesso di sapere di porte, finestre e presenze in casa."
        return "; ".join(f"{nome_pieno(d)}: {d['detto']}" for d in await elenco_con_stato(scelti)) + "."
    if azione == "posizione" and all(d["tipo"] == "luce" for d in scelti):
        azione = "luminosita"
    # «alza/abbassa» detto con la parola sbagliata: per le luci è la luminosità, per il termostato i gradi
    if azione in ("apri", "chiudi") and scelti and all(d["tipo"] in ("luce", "clima") for d in scelti):
        azione = "piu" if azione == "apri" else "meno"
    validi = [d for d in scelti if azione in AZIONI_PER_TIPO[d["tipo"]]]
    if not validi:
        return f"NON FATTO: «{azione}» non si può fare con {', '.join(nome_pieno(d) for d in scelti)}."
    # «la luce» con tre luci in casa: quale? («le luci», «tutte», «la luce del soggiorno» invece sono chiare)
    if len(validi) > 1 and not tutti and not stanza and not _plurale(dispositivo) \
            and not any(d["stanza"] and _semplice(d["stanza"]) in _semplice(dispositivo) for d in validi):
        nomi = ", ".join(nome_pieno(d) for d in validi)
        return f"NON FATTO: ce n'è più di uno ({nomi}): chiedi quale, oppure se li vuole tutti."
    if len(validi) > 1 and azione in ("colore", "bianco", "luminosita", "piu", "meno"):  # «luci rosse»: quelle che possono
        serve = {"colore": {"colore"}, "bianco": {"colore", "bianco"}}.get(azione, {"luminosita"})
        capaci = [d for d in validi if d["tipo"] != "luce" or serve & set(d.get("sa") or [])]
        validi = capaci or validi
    delicati = [d for d in validi if delicata(d, azione)]
    if delicati:
        if not chiedi:
            return f"NON FATTO: per {', '.join(nome_pieno(d) for d in delicati)} serve un «sì», e da sola non lo faccio."

        async def procedi():
            return await _fai(validi, azione, valore, colore)

        return chiedi(", ".join(delicata(d, azione) for d in delicati), procedi)
    return await _fai(validi, azione, valore, colore)


async def _fai(validi: list[dict], azione: str, valore, colore: str) -> str:
    esiti = await asyncio.gather(*(comanda(d, azione, valore, colore) for d in validi), return_exceptions=True)
    fatti = [d for d, e in zip(validi, esiti) if e is True]
    motivi = [(d, e) for d, e in zip(validi, esiti) if isinstance(e, NonSiPuo)]
    muti = [d for d, e in zip(validi, esiti) if e is not True and not isinstance(e, NonSiPuo)]
    for d, e in zip(validi, esiti):
        if e is not True:
            log.warning("Comando %s a %s non riuscito: %s", azione, d["nome"], str(e)[:160] or type(e).__name__)
    testo = ""
    if fatti:
        verbo = _FATTO.get(azione) or {"posizione": f"messo al {valore}%", "luminosita": f"messo al {valore}%",
                                       "temperatura": f"impostato a {_num(valore)} gradi", "modo": f"messo su {valore}",
                                       "colore": f"messo {colore}", "bianco": f"messo bianco {colore}"}[azione]
        testo = f"Fatto: {verbo} {', '.join(nome_pieno(d) for d in fatti)}."
    if motivi:
        testo += " " + "; ".join(f"{nome_pieno(d)} {e}" for d, e in motivi) + "."
    if muti:
        testo += f" Non rispondono: {', '.join(nome_pieno(d) for d in muti)} (spenti o fuori dal Wi-Fi?)."
    testo = testo.strip()
    return testo if fatti else "NON FATTO: " + testo
