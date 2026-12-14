"""Sorveglianze: «Morgana, tienimi d'occhio…» — lei controlla da sola e ti avvisa (anche sul telefono) quando succede.

Come il Jarvis dei video che di notte si accorge dei pagamenti falliti e avvisa il padrone. Tipi:
- prezzo: un titolo o una criptovaluta sopra o sotto una soglia in euro (gli stessi prezzi del trading simulato).
  Ogni 5 minuti.
- meteo: pioggia, neve, freddo o caldo oggi o domani in una città. Ogni ora, al massimo un avviso al giorno.
- web: qualcosa che deve ancora succedere («sono usciti i biglietti del concerto?», «è uscito il trailer?»): cerca sul
  web e il cervello giudica se è successo davvero. Ogni N ore (di solito 6).
- pc: CPU, RAM, disco pieno o temperatura della scheda video sopra una soglia. Ogni minuto.
- ogni_giorno: a un'ora fissa, il riassunto della giornata (meteo, impegni…), a voce e sul telefono.
- schermo: qualcosa che deve succedere sullo schermo del PC («avvisami quando finisce l'installazione di Marvel Rivals»):
  ogni minuto una foto dello schermo, la vista giudica; quando succede, avviso con la foto anche sul telefono.
Scattata, una sorveglianza di solito si toglie; «ripeti» e «ogni_giorno» restano. Tutto resta salvato nella memoria
(valgono anche dopo un riavvio).
"""
import asyncio
import json
import logging
import re
import secrets
import time
from datetime import datetime

from . import config, memoria

log = logging.getLogger("morgana.sorveglianze")
TIPI = ("prezzo", "meteo", "web", "pc", "ogni_giorno", "schermo")
OGNI = {"prezzo": 300, "meteo": 3600, "pc": 60, "ogni_giorno": 30, "schermo": 60}  # secondi tra un controllo e l'altro
MISURE_PC = {"cpu": "la CPU", "ram": "la RAM", "disco": "un disco", "temperatura_gpu": "la temperatura della scheda video"}
EVENTI_METEO = {"pioggia": "pioggia", "neve": "neve", "freddo": "freddo", "caldo": "caldo"}
RIPOSO_RIPETUTE = 1800  # una sorveglianza che resta (ripeti) non riavvisa prima di mezz'ora


def elenco() -> list[dict]:
    try:
        return json.loads(memoria.leggi("sorveglianze") or "[]")
    except ValueError:
        return []


def _salva(lista: list[dict]):
    memoria.imposta("sorveglianze", json.dumps(lista, ensure_ascii=False))


def _numero(x) -> float | None:
    """50000, «50.000», «50.000,5», «1,5», «1.5», «48 €» -> numero (il punto delle migliaia all'italiana)."""
    if x is None or isinstance(x, bool):
        return None
    if not isinstance(x, str):
        try:
            return float(x)
        except (TypeError, ValueError):
            return None
    t = re.sub(r"[^\d.,-]", "", x)
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", t):
        t = t.replace(".", "")
    try:
        return float(t)
    except ValueError:
        return None


def descrivi(s: dict) -> str:
    """La sorveglianza a parole, per gli elenchi e per il cervello."""
    t = s["tipo"]
    if t == "prezzo":
        return f"{s['titolo']} {'sotto' if s['condizione'] == 'sotto' else 'sopra'} {s['soglia']:g} €"
    if t == "meteo":
        extra = f" ({s['soglia']:g}°)" if s.get("soglia") is not None and s["evento"] in ("freddo", "caldo") else ""
        return f"{EVENTI_METEO[s['evento']]}{extra} a {s['citta']}"
    if t == "web":
        return f"«{s['domanda']}» (ogni {s['ogni_ore']:g} ore)"
    if t == "pc":
        return f"{MISURE_PC[s['misura']]} oltre {s['soglia']:g}{'°' if s['misura'] == 'temperatura_gpu' else '%'}"
    if t == "schermo":
        return f"sullo schermo: «{s['condizione']}»"
    return f"riassunto della giornata ogni giorno alle {s['ora']}"


def aggiungi(d: dict) -> dict:
    """Controlla i dati e salva la sorveglianza. Solleva ValueError con il motivo, da dire all'utente."""
    tipo = d.get("tipo")
    if tipo not in TIPI:
        raise ValueError("non ho capito cosa devo tenere d'occhio")
    s = {"id": secrets.token_hex(2), "tipo": tipo, "cosa": (d.get("cosa") or "").strip()[:120],
         "chiamata": bool(d.get("chiamata")), "ripeti": bool(d.get("ripeti")) or tipo == "ogni_giorno",
         "creata": time.time(), "controllata": 0.0, "avvisata": 0.0, "errori": 0}
    if tipo == "prezzo":
        soglia = _numero(d.get("soglia"))
        if not d.get("titolo") or soglia is None:
            raise ValueError("mi servono il nome del titolo o della criptovaluta e il prezzo in euro")
        s.update(titolo=d["titolo"].strip(), soglia=soglia,
                 condizione="sotto" if str(d.get("condizione", "")).startswith("sott") else "sopra")
    elif tipo == "meteo":
        evento = d.get("evento") if d.get("evento") in EVENTI_METEO else "pioggia"
        s.update(evento=evento, citta=(d.get("citta") or memoria.leggi("citta_meteo", config.CITTA_METEO)).strip(),
                 soglia=_numero(d.get("soglia")) if evento in ("freddo", "caldo") else None)
        if evento in ("freddo", "caldo") and s["soglia"] is None:
            s["soglia"] = 2.0 if evento == "freddo" else 32.0
    elif tipo == "web":
        domanda = (d.get("domanda") or d.get("cosa") or "").strip()
        if len(domanda) < 8:
            raise ValueError("dimmi cosa devo controllare sul web")
        s.update(domanda=domanda[:200], ogni_ore=max(1.0, min(48.0, _numero(d.get("ogni_ore")) or 6.0)))
    elif tipo == "schermo":
        condizione = (d.get("condizione") or d.get("domanda") or d.get("cosa") or "").strip()
        if len(condizione) < 6:
            raise ValueError("dimmi cosa deve succedere sullo schermo (es. «l'installazione è finita»)")
        s.update(condizione=condizione[:200])
    elif tipo == "pc":
        misura = d.get("misura") if d.get("misura") in MISURE_PC else "temperatura_gpu"
        predefinita = {"cpu": 90, "ram": 90, "disco": 90, "temperatura_gpu": 85}[misura]
        soglia = _numero(d.get("soglia"))
        s.update(misura=misura, soglia=predefinita if soglia is None else soglia)
    else:
        ora = re.match(r"^\s*(\d{1,2})(?:[:.](\d{2}))?\s*$", str(d.get("ora") or "8:00"))
        if not ora or int(ora.group(1)) > 23:
            raise ValueError("dimmi a che ora (es. 8:00)")
        s.update(ora=f"{int(ora.group(1)):02d}:{ora.group(2) or '00'}", fatto_il="")
    s["cosa"] = s["cosa"] or descrivi(s)
    lista = elenco()
    lista.append(s)
    _salva(lista)
    log.info("Nuova sorveglianza %s: %s", s["id"], descrivi(s))
    return s


def togli(quale: str) -> list[dict]:
    """Toglie per numero (id), per parole («il bitcoin», «il meteo») o tutte («tutte»)."""
    quale = (quale or "").strip().lower()
    lista = elenco()
    if quale in ("tutte", "tutto", "tutti"):
        _salva([])
        return lista
    parole = [p for p in re.findall(r"\w+", quale) if len(p) >= 3]
    via = [s for s in lista if s["id"] == quale or
           (parole and all(p in (s["cosa"] + " " + descrivi(s)).lower() for p in parole))]
    _salva([s for s in lista if s not in via])
    return via


# --- I controlli ---------------------------------------------------------------------------------------------------
async def _prezzo(s: dict) -> str | None:
    import httpx

    from . import trading

    simbolo = s.get("simbolo") or await trading.trova_titolo(s["titolo"])
    if not simbolo:
        raise RuntimeError(f"non trovo il titolo «{s['titolo']}»")
    s["simbolo"] = simbolo
    async with httpx.AsyncClient(timeout=15) as c:
        _, mercato = await trading.candele(c, simbolo)
    prezzo = float(mercato["prezzo"])
    s["valore"] = round(prezzo, 4)
    sotto = s["condizione"] == "sotto"
    if (prezzo <= s["soglia"]) if sotto else (prezzo >= s["soglia"]):
        return (f"{trading.nome(simbolo)} è {'sceso sotto' if sotto else 'salito sopra'} {trading.euro(s['soglia'])}: "
                f"adesso vale {trading.euro(prezzo)}.")
    return None


async def _meteo(s: dict) -> str | None:
    from . import servizi

    oggi = datetime.now().strftime("%Y-%m-%d")
    if s.get("avvisata_il") == oggi:
        return None  # al massimo un avviso al giorno
    m = await servizi.meteo(s["citta"])
    if not m:
        raise RuntimeError(f"non trovo la città «{s['citta']}»")
    for i, g in enumerate(m["giorni"][:2]):
        quando = "oggi" if i == 0 else "domani"
        e = s["evento"]
        if e == "pioggia" and (g["pioggia"] or 0) >= 60:
            testo = f"{quando} a {m['citta']} è probabile la pioggia ({g['pioggia']} per cento): {g['descrizione'].lower()}."
        elif e == "neve" and "neve" in g["descrizione"].lower():
            testo = f"{quando} a {m['citta']} è prevista la neve, minime di {g['min']} gradi."
        elif e == "freddo" and g["min"] <= s["soglia"]:
            testo = f"{quando} a {m['citta']} fa freddo: minime di {g['min']} gradi."
        elif e == "caldo" and g["max"] >= s["soglia"]:
            testo = f"{quando} a {m['citta']} fa caldo: massime di {g['max']} gradi."
        else:
            continue
        s["avvisata_il"] = oggi
        return testo[0].upper() + testo[1:]
    return None


GIUDICE = """Devi capire se una cosa è GIÀ successa, leggendo i risultati di una ricerca sul web fatta adesso
({oggi}). La cosa da controllare: «{domanda}».
Rispondi SOLO con un JSON: {{"successo": true/false, "frase": "..."}}
- successo: true SOLO se le fonti dicono chiaramente che è già successo (non voci, non «presto», non previsioni);
- frase: in italiano, una frase breve da dire a voce all'utente, con il dettaglio che conta (data, dove, prezzo...).
FONTI:
{fonti}"""


async def _web(s: dict) -> str | None:
    from . import llm, ricerca

    fonti = await ricerca.fonti(s["domanda"])
    if not fonti:
        raise RuntimeError("la ricerca sul web non ha risposto")
    testo = "\n\n".join(f"[{i}] {f['titolo']} ({f['sito']})\n{f['testo'][:1200]}" for i, f in enumerate(fonti, 1))
    msg, _ = await llm.chat([{"role": "user", "content": GIUDICE.format(oggi=datetime.now().strftime("%d/%m/%Y"),
                                                                        domanda=s["domanda"], fonti=testo)}],
                            max_token=700, temperatura=0.1, attesa=30)
    blocco = re.search(r"\{.*\}", re.sub(r"<think>.*?</think>", "", msg.content or "", flags=re.S), re.S)
    try:
        esito = json.loads(blocco.group(0)) if blocco else {}
    except ValueError:
        esito = {}
    s["ultimo_esito"] = (esito.get("frase") or "")[:200]
    if esito.get("successo") is True and esito.get("frase"):
        return f"Novità su quello che mi avevi chiesto di tenere d'occhio: {esito['frase']}"
    return None


def _pc(s: dict) -> str | None:
    from . import sistema

    stato = sistema.stato(completo=False)
    if s["misura"] == "cpu":
        valore = stato.get("cpu", 0)
    elif s["misura"] == "ram":
        valore = stato.get("ram", 0)
    elif s["misura"] == "disco":
        dischi = stato.get("dischi") or []
        pieno = max(dischi, key=lambda d: d["uso"]) if dischi else None
        valore = pieno["uso"] if pieno else 0
    else:
        valore = max((g.get("temperatura") or 0 for g in stato.get("gpu") or []), default=0)
    s["valore"] = round(float(valore), 1)
    if valore >= s["soglia"]:
        if s["misura"] == "temperatura_gpu":
            return f"Attenzione: la scheda video è a {valore:.0f} gradi (avevi detto di avvisarti sopra {s['soglia']:g})."
        return f"Attenzione: {MISURE_PC[s['misura']]} è al {valore:.0f} per cento (soglia {s['soglia']:g})."
    return None


async def _ogni_giorno(s: dict) -> str | None:
    adesso = datetime.now()
    oggi = adesso.strftime("%Y-%m-%d")
    if s.get("fatto_il") == oggi or adesso.strftime("%H:%M") < s["ora"]:
        return None
    s["fatto_il"] = oggi
    if (adesso - adesso.replace(hour=int(s["ora"][:2]), minute=int(s["ora"][3:]))).total_seconds() > 3 * 3600:
        return None  # Morgana era spenta all'ora giusta: un riassunto del mattino detto al pomeriggio non serve
    from . import cervello

    return await cervello.protocollo("buongiorno")


async def _schermo(s: dict) -> str | None:
    from . import agente, strumenti

    successo, frase, foto = await agente.schermo_dice(s["condizione"])
    s["ultimo_esito"] = frase
    if not successo:
        return None
    if foto:
        s["_foto"] = strumenti.url_media(foto)
    return f"Fatto: {frase or s['condizione']}. Ti mando la foto dello schermo."


CONTROLLI = {"prezzo": _prezzo, "meteo": _meteo, "web": _web, "ogni_giorno": _ogni_giorno, "schermo": _schermo}


async def controlla(s: dict) -> str | None:
    if s["tipo"] == "pc":
        return await asyncio.to_thread(_pc, s)
    return await CONTROLLI[s["tipo"]](s)


def _da_controllare(s: dict, adesso: float) -> bool:
    ogni = s.get("ogni_ore", 6) * 3600 if s["tipo"] == "web" else OGNI[s["tipo"]]
    if s.get("errori", 0) >= 3:
        ogni *= 4  # un sito che non risponde: si riprova più di rado
    return adesso - s.get("controllata", 0) >= ogni and (
        not s.get("ripeti") or s["tipo"] == "ogni_giorno" or adesso - s.get("avvisata", 0) >= RIPOSO_RIPETUTE)


async def giro(notifica) -> int:
    """Un controllo di tutte quelle che tocca controllare. Restituisce quante sono scattate."""
    adesso, scattate = time.time(), 0
    for s in elenco():
        if not _da_controllare(s, adesso):
            continue
        try:
            testo = await asyncio.wait_for(controlla(s), 120)
            s["errori"] = 0
        except Exception as e:  # noqa: BLE001  internet assente, sito che non risponde: si riprova al giro dopo
            log.info("Sorveglianza %s non controllata: %s", s["id"], e)
            testo, s["errori"] = None, s.get("errori", 0) + 1
        s["controllata"] = time.time()
        aggiornata = [x for x in elenco() if x["id"] != s["id"]]  # nel frattempo l'utente può averne tolte o aggiunte
        if testo:
            scattate += 1
            s["avvisata"] = time.time()
            log.info("Sorveglianza %s scattata: %s", s["id"], testo[:120])
            foto = s.pop("_foto", None)  # la sorveglianza dello schermo manda anche la foto, sempre anche al telefono
            ui = [{"tipo": "immagine", "url": foto, "descrizione": "lo schermo del PC"}] if foto else None
            await notifica(testo, "sorveglianza", ui=ui, telefono="chiamata" if s.get("chiamata") else
                           "sempre" if s["tipo"] == "schermo" else "importante")
        if any(x["id"] == s["id"] for x in elenco()) and (not testo or s.get("ripeti")):
            aggiornata.append(s)
        _salva(aggiornata)
    return scattate


async def ciclo(notifica):
    await asyncio.sleep(45)
    while True:
        try:
            await giro(notifica)
        except Exception:
            log.exception("Errore nelle sorveglianze")
        await asyncio.sleep(30)
