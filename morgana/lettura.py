"""Lettura ad alta voce: articoli, pagine web, la pagina nel Visore (anche un'email aperta), PDF e documenti, il testo
copiato. Con la voce di Morgana, un paragrafo alla volta; «pausa», «continua», «salta», «torna indietro» e «basta»
la comandano. Morgana sa a che punto è perché la finestra chiede la voce di un paragrafo solo quando lo comincia."""
import logging
import re
import time

import httpx

from . import voce

log = logging.getLogger("morgana.lettura")
PEZZO = 650  # caratteri per paragrafo letto (circa 40 secondi di voce)
_s: dict = {}  # {"titolo", "pezzi", "id": {ident della voce: indice}, "iniziato", "ts", "finita"}


def attiva() -> bool:
    """C'è una lettura in corso o messa in pausa da poco (i comandi «continua», «salta»... valgono per lei)."""
    return bool(_s) and not _s.get("finita") and time.time() - _s.get("ts", 0) < 600


def in_corso() -> bool:
    """Sta leggendo proprio adesso (non in pausa): un paragrafo è cominciato da poco."""
    return attiva() and not _s.get("in_pausa") and time.time() - _s.get("ultima_parte", 0) < 90


def dividi(testo: str) -> list[str]:
    """Paragrafi di circa PEZZO caratteri, tagliati alla fine di una frase."""
    testo = re.sub(r"[ \t]+", " ", testo or "").strip()
    pezzi, corrente = [], ""
    for paragrafo in [p.strip() for p in re.split(r"\n\s*\n|\n", testo) if p.strip()]:
        frasi = re.split(r"(?<=[.!?…:;])\s+", paragrafo)
        for frase in frasi:
            while len(frase) > PEZZO:  # una frase lunghissima (o senza punti): si taglia a una virgola o uno spazio
                if corrente:
                    pezzi.append(corrente)
                    corrente = ""
                taglio = max(frase.rfind(", ", 0, PEZZO), frase.rfind(" ", 0, PEZZO))
                taglio = taglio if taglio > PEZZO // 3 else PEZZO
                pezzi.append(frase[:taglio].strip())
                frase = frase[taglio:].lstrip(", ")
            if corrente and len(corrente) + len(frase) > PEZZO:
                pezzi.append(corrente)
                corrente = ""
            corrente = f"{corrente} {frase}".strip()
        if len(corrente) > PEZZO * 0.6:  # i paragrafi brevi si uniscono al successivo
            pezzi.append(corrente)
            corrente = ""
    if corrente:
        pezzi.append(corrente)
    return [p for p in pezzi if re.search(r"\w", p)]


def _parti(da: int) -> list[dict]:
    """La voce dei paragrafi da `da` in poi, in diretta (ognuno parte quando la finestra ci arriva).
    Sempre la voce di Morgana: quella del PC (anche per le voci Google, che ne hanno una copia), o Microsoft se è
    quella scelta."""
    motore, nome_voce = voce.scelta()
    pc = voce.motore_pc(nome_voce) if motore in ("locale", "gemini") else ""
    # ElevenLabs: per i testi brevi (o con un piano grande); un testo lungo con i crediti gratuiti li finirebbe tutti,
    # quindi lo legge la voce del PC, che non ha limiti
    if voce.eleven_attiva() and (voce.eleven_per_letture() or not pc
                                 or sum(len(p) for p in _s["pezzi"][da:]) <= voce.ELEVEN_LETTURE_MAX):
        pc = "eleven"
    if not pc and motore != "edge":
        return []
    parti = []
    for i in range(da, len(_s["pezzi"])):
        testo = voce.pulisci_per_voce(_s["pezzi"][i])
        url = voce.prepara_diretta(testo, nome_voce, pc=pc, durata=4 * 3600)  # una lettura lunga resta valida
        _s["id"][url.rsplit("/", 1)[1]] = i
        parti.append({"url": url, "pcm": url + "?pcm=1" if pc else None, "testo": testo})
    return parti


def inizia(testo: str, titolo: str = "") -> tuple[str, list[dict]]:
    """(frase da dire prima, voce dei paragrafi). Il testo resta da leggere finché non si dice «basta»."""
    pezzi = dividi(testo)
    if not pezzi:
        return "Non trovo testo da leggere.", []
    _s.clear()
    _s.update(titolo=titolo.strip(), pezzi=pezzi, id={}, iniziato=0, ts=time.time(), finita=False, in_pausa=False,
              ultima_parte=time.time())
    minuti = max(1, round(sum(len(p) for p in pezzi) / 900))  # circa 15 caratteri al secondo
    nome = f"«{_s['titolo']}»" if _s["titolo"] else "il testo"
    return (f"Ti leggo {nome}: circa {minuti} minut{'o' if minuti == 1 else 'i'}. Dimmi «pausa» o «basta» quando vuoi.",
            _parti(0))


def iniziato(ident: str):
    """La finestra ha cominciato a dire un paragrafo (lo chiama voce.diretta): è lì che si riprende."""
    if _s and ident in _s.get("id", {}):
        _s["iniziato"], _s["ts"], _s["ultima_parte"] = _s["id"][ident], time.time(), time.time()
        voce.ricorda_detto(_s["pezzi"][_s["iniziato"]])  # se il microfono la risente, si sa che è la sua voce
        if _s["iniziato"] >= len(_s["pezzi"]) - 1:
            _s["finita"] = True  # l'ultimo paragrafo: dopo, i comandi tornano normali


def comando(azione: str) -> tuple[str, list[dict]]:
    """pausa, basta, continua, salta, indietro: (frase, voce dei paragrafi da dire)."""
    if not _s:
        return "Non stavo leggendo niente.", []
    _s["ts"] = time.time()
    if azione == "basta":
        _s["finita"] = True
        return "Va bene, smetto di leggere.", []
    if azione == "pausa":
        _s["in_pausa"] = True
        return "In pausa: dimmi «continua» quando vuoi.", []
    da = {"continua": _s["iniziato"], "salta": _s["iniziato"] + 1, "indietro": max(0, _s["iniziato"] - 1)}.get(azione, 0)
    if da >= len(_s["pezzi"]):
        _s["finita"] = True
        return "Ero già alla fine.", []
    _s.update(finita=False, in_pausa=False, ultima_parte=time.time())
    return {"continua": "Riprendo.", "salta": "Vado avanti.", "indietro": "Torno indietro."}.get(azione, "Ok."), _parti(da)


def testo_da_html(html: str) -> tuple[str, str]:
    """(titolo, testo dell'articolo) da una pagina web: i paragrafi del corpo, senza menu, pubblicità e piè di pagina."""
    from lxml import html as lxml_html

    albero = lxml_html.fromstring(html)
    titolo = (albero.findtext(".//title") or "").strip()
    for inutile in albero.xpath("//script|//style|//nav|//header|//footer|//aside|//form|//noscript|//figure"):
        inutile.drop_tree()
    def paragrafi(nodo) -> list[str]:
        righe = [re.sub(r"\s+", " ", p.text_content()).strip() for p in nodo.xpath(".//h1|.//h2|.//h3|.//p|.//li")]
        return [r for r in righe if len(r) > 40 or (r and r[-1] not in ".!?" and len(r) > 15)]

    # l'articolo vero è il blocco con più testo (in una home page ce ne sono tanti piccoli: allora tutta la pagina)
    articoli = sorted((paragrafi(a) for a in albero.xpath("//article")), key=lambda p: -sum(map(len, p)))
    if articoli and sum(map(len, articoli[0])) >= 800:
        return titolo, "\n\n".join(articoli[0])
    return titolo, "\n\n".join(paragrafi((albero.xpath("//main") or [albero])[0]))


BROWSER = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 "
           "Safari/537.36 Edg/140.0.0.0")  # come il browser del PC: alcuni siti rifiutano le richieste anonime


async def da_indirizzo(indirizzo: str) -> tuple[str, str]:
    from . import rete_sicura

    # gli indirizzi arrivano anche da ricerche e pagine: solo siti pubblici, mai il PC o la rete di casa
    async with rete_sicura.client(timeout=15, follow_redirects=True, max_redirects=8,
                                  headers={"User-Agent": BROWSER, "Accept-Language": "it-IT,it;q=0.9"}) as c:
        r = await c.get(indirizzo)
    if r.status_code >= 400:
        raise RuntimeError(f"il sito ha risposto {r.status_code}")
    if "pdf" in r.headers.get("content-type", ""):
        import io

        from pypdf import PdfReader

        return indirizzo.rsplit("/", 1)[-1], "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(r.content)).pages[:60])
    return testo_da_html(r.text)
