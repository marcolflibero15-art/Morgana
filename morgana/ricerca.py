"""Ricerche, spiegazioni e analisi, come un buon insegnante: Morgana cerca su più motori, legge le pagine migliori
(solo i paragrafi che c'entrano) e scrive una scheda ordinata, mostrata nel pannello con le fonti, di cui dice a
voce il succo. Tutto con servizi gratuiti: la ricerca è DuckDuckGo, Yahoo e altri (libreria ddgs), la scrittura il cervello.
"""
import asyncio
import json
import logging
import re
import time
from datetime import datetime
from urllib.parse import urlparse

from . import lettura, llm, memoria

log = logging.getLogger("morgana.ricerca")
# motore e zona: se uno non risponde (capita, anche per giorni) si passa al successivo. Yahoo senza la zona italiana trova lo stesso
# le pagine italiane, e una ricerca andata a vuoto con una zona spesso riesce con l'altra; Brave a volte dà indirizzi interni che
# non si aprono (vedi _apribili)
MOTORI = (("yahoo", "us-en"), ("yahoo", "wt-wt"), ("duckduckgo", "it-it"), ("brave", "it-it"), ("mojeek", "it-it"), ("startpage", "it-it"))
_ultimo_buono = 0  # il motore che ha risposto l'ultima volta: si comincia da lui
# siti che non si lasciano leggere da un programma (Wikipedia chiede un indirizzo di contatto) o fatti solo di video
NON_LEGGIBILI = re.compile(r"wikipedia\.org|youtube\.com|youtu\.be|facebook\.com|instagram\.com|tiktok\.com|"
                           r"(^|\.)x\.com|twitter\.com|reddit\.com|amazon\.", re.I)
PER_FONTE = 2200  # caratteri presi da ogni pagina: tre pagine stanno nel limite al minuto dei cervelli gratuiti
VUOTE = {"come", "cosa", "che", "chi", "per", "con", "del", "della", "delle", "dei", "degli", "nel", "nella", "una",
         "uno", "gli", "le", "il", "lo", "la", "di", "da", "in", "su", "tra", "fra", "quale", "quali", "quanto", "sono",
         "fare", "spiegami", "spiega", "dimmi", "cerca", "ricerca", "mi", "si", "funziona", "funzionano", "differenza",
         "meglio", "oppure", "analizza", "tutto", "sulla", "sul", "sui", "alla", "allo", "agli", "dalla", "questo"}

GUIDE = {
    "spiega": "Spiega il concetto come un ottimo insegnante: prima cos'è in una frase, poi un paragone con la vita di "
              "tutti i giorni, i punti chiave (come funziona e perché conta), un esempio concreto e, se ci sono, i "
              "malintesi più comuni.",
    "procedimento": "Spiega come si fa, passo per passo: cosa serve prima di cominciare, poi i passi numerati (chiari "
                    "e pratici, con formule e numeri se servono), un esempio svolto per intero e gli errori da evitare.",
    "ricerca": "Fai una piccola ricerca: metti insieme ciò che dicono le fonti in sezioni chiare (i fatti principali, "
               "i dettagli importanti, numeri e date) e segnala dove le fonti non sono d'accordo o potrebbero non "
               "essere aggiornate.",
    "confronta": "Confronta le opzioni: le differenze principali, pro e contro di ciascuna e quale conviene in quale "
                 "situazione. Niente consigli personali su come investire soldi veri.",
    "analizza": "Analizza in modo ordinato: di cosa si tratta, i punti principali, cosa funziona e cosa no, errori o "
                "rischi, e una conclusione con i prossimi passi pratici.",
}
LIVELLI = {"semplice": "Usa parole semplicissime, come con un ragazzo di 12 anni, e frasi corte.",
           "normale": "Linguaggio chiaro, per un adulto che non è esperto dell'argomento.",
           "esperto": "Puoi usare i termini tecnici giusti, con precisione."}
SISTEMA = """Sei Morgana, assistente personale italiana. {guida} {livello}
Rispondi SOLO in questo formato:
DETTO: <2 o 3 frasi naturali da dire a voce: il succo della risposta, senza elenchi, simboli o link>
TITOLO: <titolo breve>
---
<la spiegazione completa in italiano: titoletti che iniziano con «## », elenchi con «- » o «1. », parole importanti
in **grassetto**; al massimo circa 350 parole>
Regole: se ci sono FONTI basati su quelle e non inventare dati, numeri, nomi o date; se le fonti non bastano o non
sono d'accordo, dillo. Non scrivere link (le fonti le mostra il sistema). Oggi è {oggi}."""


def _parole(testo: str) -> set[str]:
    """Le parole che contano, accorciate (fotosintesi/fotosintetico -> fotos): per capire se un paragrafo c'entra."""
    return {p[:5] for p in re.findall(r"[a-zà-ù0-9]{3,}", (testo or "").lower()) if p not in VUOTE}


def _apribili(risultati: list[dict] | None) -> list[dict]:
    """Solo i risultati con un indirizzo vero di un sito."""
    return [r for r in risultati or [] if re.match(r"https?://[^/\s]+\.[^/\s]+", str(r.get("href") or r.get("url") or ""))]


def _cerca_sync(domanda: str, quanti: int) -> list[dict]:
    global _ultimo_buono
    from ddgs import DDGS

    errore = None
    giro = sorted(range(len(MOTORI)), key=lambda n: (n != _ultimo_buono, n))
    for volta, n in enumerate(giro + giro[:2]):  # se nessuno risponde, i primi due ci riprovano: spesso era un momento
        if volta == len(giro):
            time.sleep(1.5)
        motore, zona = MOTORI[n]
        try:
            risultati = _apribili(DDGS(timeout=8).text(domanda, region=zona, max_results=quanti, backend=motore))
            if risultati:
                _ultimo_buono = n
                return risultati
            log.info("Ricerca con %s: nessun indirizzo apribile", motore)
        except Exception as e:  # «No results found», limite di richieste, motore che non risponde
            errore = e
            log.info("Ricerca con %s non riuscita: %s", motore, e)
    if errore:
        raise errore
    return []


async def cerca(domanda: str, quanti: int = 8) -> list[dict]:
    """I risultati di una ricerca: titolo, indirizzo, estratto, sito (uno per sito)."""
    risultati = await asyncio.to_thread(_cerca_sync, domanda, quanti)
    visti, puliti = set(), []
    for r in risultati:
        indirizzo = r.get("href") or r.get("url") or ""
        sito = urlparse(indirizzo).netloc.lower().removeprefix("www.")
        if indirizzo.startswith("http") and sito not in visti:
            visti.add(sito)
            puliti.append({"titolo": (r.get("title") or sito).strip(), "url": indirizzo, "sito": sito,
                           "estratto": (r.get("body") or "").strip()})
    return puliti


def utile(testo: str, domanda: str, limite: int = PER_FONTE) -> str:
    """Dalla pagina solo i paragrafi che parlano della domanda (nell'ordine in cui sono), fino a `limite`
    caratteri; "" se la pagina parla d'altro (es. la home di un sito)."""
    cercate = _parole(domanda)
    paragrafi = [p.strip() for p in re.split(r"\n\s*\n", testo or "") if len(p.strip()) > 40]
    punteggi = [(len(cercate & _parole(p)), i) for i, p in enumerate(paragrafi)]
    if not cercate or not any(n for n, _ in punteggi):
        return ""
    scelti, lunghezza = set(), 0
    for n, i in sorted(punteggi, key=lambda x: (-x[0], x[1])):
        if n == 0 or lunghezza >= limite:
            break
        scelti.add(i)
        lunghezza += len(paragrafi[i])
    return "\n".join(paragrafi[i] for i in sorted(scelti))[:limite]


async def _leggi(fonte: dict, domanda: str) -> dict | None:
    try:
        _, testo = await asyncio.wait_for(lettura.da_indirizzo(fonte["url"]), 7)
    except Exception as e:
        log.info("Fonte non letta (%s): %s", fonte["sito"], e)
        return None
    pezzo = utile(testo, domanda)
    return {**fonte, "testo": pezzo} if len(pezzo) >= 300 else None


async def fonti(domanda: str, quante: int = 3, pazienza: float = 0) -> list[dict]:
    """Le pagine migliori, lette in parallelo (quelle che non si aprono o parlano d'altro si saltano). Se nessuna si
    lascia leggere restano gli estratti dei risultati, che sono comunque informazioni fresche. `pazienza`: dopo tanti secondi
    si va avanti con quello che c'è (pagine già lette ed estratti), se chi ha chiesto non può aspettare le più lente."""
    risultati = await cerca(domanda)
    candidate = [r for r in risultati if not NON_LEGGIBILI.search(r["sito"])][:quante + 3]
    if pazienza:
        attese = [asyncio.create_task(_leggi(r, domanda)) for r in candidate]
        lette, fine, restano = [], time.time() + pazienza, set(attese)
        while restano and len(lette) < quante and time.time() < fine:
            finite, restano = await asyncio.wait(restano, timeout=max(0.05, fine - time.time()), return_when=asyncio.FIRST_COMPLETED)
            lette += [f for t in finite if not t.exception() and (f := t.result())]
        for t in restano:
            t.cancel()
        viste = {f["url"] for f in lette}
        return lette[:quante] + [{**r, "testo": r["estratto"]} for r in risultati if r["estratto"] and r["url"] not in viste][:5]
    lette = [f for f in await asyncio.gather(*(_leggi(r, domanda) for r in candidate)) if f][:quante]
    if lette:
        return lette
    return [{**r, "testo": r["estratto"]} for r in risultati[:6] if r["estratto"]]


def _testo_fonti(elenco: list[dict]) -> str:
    return "\n\n".join(f"[{i}] {f['titolo']} ({f['sito']})\n{f['testo']}" for i, f in enumerate(elenco, 1))


def dividi(risposta: str) -> tuple[str, str, str]:
    """(detto, titolo, testo della scheda) dalla risposta del cervello, anche se non ha seguito bene il formato."""
    risposta = re.sub(r"<think>.*?</think>", "", risposta or "", flags=re.S).strip()
    detto = re.search(r"^\W*DETTO\W*:?\s*(.+)$", risposta, re.M | re.I)
    titolo = re.search(r"^\W*TITOLO\W*:?\s*(.+)$", risposta, re.M | re.I)
    if re.search(r"^-{3,}\s*$", risposta, re.M):
        corpo = re.split(r"^-{3,}\s*$", risposta, maxsplit=1, flags=re.M)[1].strip()
    else:
        corpo = re.sub(r"^\W*(DETTO|TITOLO)\W*:?.*$", "", risposta, flags=re.M | re.I).strip()
    detto = detto.group(1).strip() if detto else ""
    if not detto:  # le prime frasi della scheda, senza simboli
        semplice = re.sub(r"[#*_>|`]|^\s*(\d+\.|-)\s*", " ", corpo, flags=re.M)
        detto = " ".join(re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", semplice).strip())[:2])
    return detto, (titolo.group(1).strip().strip("*") if titolo else ""), corpo


def ultima_scheda(minuti: float = 30) -> dict | None:
    """La scheda di poco fa (per «spiegamelo meglio», «leggimela»)."""
    try:
        scheda = json.loads(memoria.leggi("ultima_scheda") or "null")
    except ValueError:
        return None
    return scheda if scheda and time.time() - scheda.get("quando", 0) < minuti * 60 else None


async def approfondisci(azione: str, domanda: str, livello: str = "normale", web: bool = False,
                        testo: str = "", **chiamata) -> dict:
    """{detto, titolo, testo, fonti}: la spiegazione, la ricerca o l'analisi completa. `testo`: cosa analizzare. `chiamata`:
    altro per llm.chat (scorta=True se c'è qualcuno che aspetta)."""
    azione = azione if azione in GUIDE else "spiega"
    elenco = []
    if azione == "ricerca" or web:
        try:
            elenco = await fonti(domanda)
        except Exception as e:  # senza internet o con i motori che non rispondono: si spiega con ciò che si sa
            log.warning("Ricerca web non riuscita (%s): rispondo senza fonti", e)
    oggi = datetime.now().strftime("%d/%m/%Y")
    sistema = SISTEMA.format(guida=GUIDE[azione], livello=LIVELLI.get(livello, LIVELLI["normale"]), oggi=oggi)
    parti = [f"DOMANDA: {domanda}"]
    if testo:
        parti.append(f"TESTO DA ANALIZZARE:\n{testo[:6000]}")
    if elenco:
        parti.append("FONTI (lette adesso sul web):\n" + _testo_fonti(elenco))
    elif azione == "ricerca" or web:
        parti.append("FONTI: la ricerca sul web non ha funzionato. Rispondi con ciò che sai e dillo nel DETTO.")
    precedente = ultima_scheda(15)
    if precedente:  # «spiegamelo meglio», «e il punto 2?»: la scheda di prima, da usare solo se c'entra
        parti.append(f"SCHEDA DI PRIMA (usala solo se la domanda ne parla): {precedente['titolo']}\n"
                     f"{precedente['testo'][:1500]}")
    messaggi = [{"role": "system", "content": sistema}, {"role": "user", "content": "\n\n".join(parti)}]
    risposta, cervello = await llm.chat(messaggi, max_token=1600, temperatura=0.4, attesa=30, ragiona=True, **chiamata)
    detto, titolo, corpo = dividi(risposta.content or "")
    if not corpo:
        raise RuntimeError("il cervello ha risposto vuoto")
    usate = [{"titolo": f["titolo"], "url": f["url"], "sito": f["sito"]} for f in elenco]
    titolo = titolo or domanda[:60]
    memoria.imposta("ultima_scheda", json.dumps({"titolo": titolo, "testo": corpo, "quando": time.time()},
                                                ensure_ascii=False))
    log.info("Scheda «%s» (%s, %d fonti, %s)", titolo, azione, len(usate), cervello)
    return {"detto": detto, "titolo": titolo, "testo": corpo, "fonti": usate}
