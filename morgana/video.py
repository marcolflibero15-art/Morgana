"""Riassunto dei video di YouTube: Morgana legge i sottotitoli (anche quelli automatici, in qualsiasi lingua) e ne
fa il riassunto in italiano; poi si possono fare domande sul video («a che minuto parla di X?»).
Gratis e senza chiavi: i sottotitoli li dà YouTube stesso."""
import asyncio
import logging
import re

import httpx

from . import config, llm, memoria

log = logging.getLogger("morgana.video")
_ID = re.compile(r"(?:youtube\.com/(?:watch\?(?:.*&)?v=|shorts/|embed/|live/)|youtu\.be/)([\w-]{11})")
CARTELLA = config.DATI / "video"
LUNGO = 18000  # caratteri: oltre, il video si riassume a pezzi (i cervelli gratuiti hanno un limite al minuto)
_cache: dict[str, dict] = {}


def id_da(testo: str) -> str | None:
    trovato = _ID.search(testo or "")
    return trovato.group(1) if trovato else None


async def cerca(testo: str) -> str | None:
    """Il primo video di una ricerca su YouTube («il video di Geopop sui buchi neri»)."""
    try:
        async with httpx.AsyncClient(timeout=8, follow_redirects=True,
                                     headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "it-IT,it"}) as c:
            pagina = (await c.get("https://www.youtube.com/results", params={"search_query": testo})).text
        primo = (re.search(r'"videoRenderer":\{"videoId":"([\w-]{11})"', pagina)
                 or re.search(r'"videoId":"([\w-]{11})"', pagina))
        return primo.group(1) if primo else None
    except Exception as e:
        log.info("Ricerca su YouTube non riuscita: %s", e)
        return None


def _minuto(secondi: float) -> str:
    return f"{int(secondi) // 60}:{int(secondi) % 60:02d}"


def _sottotitoli(ident: str) -> tuple[str, str]:
    """(testo con il minuto ogni mezzo minuto circa, lingua). Prima italiano o inglese, poi qualsiasi."""
    from youtube_transcript_api import YouTubeTranscriptApi

    api = YouTubeTranscriptApi()
    try:
        trovati = api.fetch(ident, languages=["it", "en"])
    except Exception:
        elenco = api.list(ident)
        trovati = next(iter(elenco)).fetch()  # la prima lingua disponibile (anche automatica)
    righe, ultimo = [], -999.0
    for pezzo in trovati.snippets:
        testo = re.sub(r"\s+", " ", pezzo.text.replace("\n", " ")).strip()
        if not testo or testo.startswith("["):  # [Musica], [Applausi]
            continue
        if pezzo.start - ultimo >= 30:
            righe.append(f"[{_minuto(pezzo.start)}]")
            ultimo = pezzo.start
        righe.append(testo)
    return " ".join(righe), trovati.language_code


async def _titolo(ident: str) -> str:
    try:
        async with httpx.AsyncClient(timeout=6) as c:
            r = await c.get("https://www.youtube.com/oembed", params={"url": f"https://www.youtube.com/watch?v={ident}",
                                                                     "format": "json"})
        dati = r.json()
        return " — ".join(x for x in (dati.get("title", ""), dati.get("author_name", "")) if x)
    except Exception:
        return ""


async def carica(ident: str) -> dict:
    """Titolo e sottotitoli del video (salvati: la seconda volta non si scaricano di nuovo)."""
    if ident in _cache:
        return _cache[ident]
    CARTELLA.mkdir(parents=True, exist_ok=True)
    file = CARTELLA / f"{ident}.txt"
    if file.exists():
        titolo, _, testo = file.read_text(encoding="utf-8").partition("\n")
    else:
        titolo, (testo, lingua) = await asyncio.gather(_titolo(ident), asyncio.to_thread(_sottotitoli, ident))
        file.write_text(f"{titolo}\n{testo}", encoding="utf-8")
        log.info("Sottotitoli di %s (%s): %d caratteri", ident, lingua, len(testo))
    _cache[ident] = {"id": ident, "titolo": titolo, "testo": testo}
    memoria.imposta("ultimo_video", ident)
    return _cache[ident]


def _pezzi(testo: str, lunghezza: int = 14000) -> list[str]:
    pezzi = []
    while testo:
        taglio = testo.rfind(" [", 0, lunghezza) if len(testo) > lunghezza else len(testo)
        taglio = taglio if taglio > lunghezza // 2 else min(lunghezza, len(testo))
        pezzi.append(testo[:taglio])
        testo = testo[taglio:]
    return pezzi


async def _chiedi(sistema: str, utente: str, max_token: int = 700, preferisci: str = "groq,groq3,groq2") -> str:
    msg, _ = await llm.chat([{"role": "system", "content": sistema}, {"role": "user", "content": utente}],
                            max_token=max_token, temperatura=0.3, preferisci=preferisci, attesa=45)
    return re.sub(r"<think>.*?</think>", "", msg.content or "", flags=re.S).strip()


async def riassumi(ident: str) -> str:
    v = await carica(ident)
    testo = v["testo"]
    if not testo:
        return "Questo video non ha sottotitoli, nemmeno automatici: non riesco a sapere cosa dice."
    istruzioni = ("Riassumi in italiano il video di YouTube dai suoi sottotitoli (possono essere in un'altra lingua e "
                  "avere errori di trascrizione). Da leggere a voce: prima una frase su di cosa parla, poi i 3-6 punti "
                  "chiave in frasi scorrevoli (niente elenchi, niente emoji), poi la conclusione o il consiglio "
                  "principale se c'è. Al massimo 150 parole. Non inventare nulla che non sia nei sottotitoli.")
    if len(testo) <= LUNGO:
        return await _chiedi(istruzioni, f"Titolo: {v['titolo']}\nSottotitoli:\n{testo}")
    # video lungo: un riassunto per pezzo (cervelli diversi, ognuno con la sua quota), poi quello finale
    parziali = []
    cervelli = ["groq3", "groq2", "groq"]
    for i, pezzo in enumerate(_pezzi(testo)[:8]):
        parziali.append(await _chiedi("Riassumi in italiano questo pezzo di sottotitoli di un video, in 5-8 frasi con i "
                                      "fatti principali e i minuti [m:ss] in cui compaiono.", pezzo, 450,
                                      preferisci=cervelli[i % 3]))
    return await _chiedi(istruzioni, f"Titolo: {v['titolo']}\nRiassunti delle parti, in ordine:\n" + "\n\n".join(parziali))


async def domanda(ident: str, domanda_utente: str) -> str:
    """Risponde a una domanda sul video, dai sottotitoli (per i video lunghi, dai pezzi che c'entrano di più)."""
    v = await carica(ident)
    testo = v["testo"]
    if len(testo) > LUNGO:
        parole = {p for p in re.findall(r"\w{4,}", domanda_utente.lower())}
        pezzi = _pezzi(testo, 6000)
        pezzi.sort(key=lambda p: -sum(p.lower().count(w) for w in parole))
        testo = "\n...\n".join(pezzi[:3])
    return await _chiedi("Rispondi in italiano alla domanda sul video usando solo i suoi sottotitoli; se la risposta "
                         "non c'è, dillo. Se serve, indica il minuto [m:ss]. Breve, da dire a voce.",
                         f"Titolo: {v['titolo']}\nSottotitoli:\n{testo}\n\nDomanda: {domanda_utente}", 400)
