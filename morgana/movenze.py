"""I movimenti del suo corpo, uno alla volta: due gesti chiesti insieme non si pestano i piedi (il secondo aspetta che finisca il
primo) e «fammi vedere tutti i tuoi gesti» li fa vedere tutti di fila. I gesti si guardano: in chat non si scrivono."""
import asyncio
import re
import time

# quanto dura ognuno (secondi) prima che possa cominciare il prossimo
DURATE = {"saluta": 3.3, "mano_destra": 3.3, "mano_sinistra": 3.3, "esulta": 3.4, "indica": 3.3, "vittoria": 3.2, "annuisci": 1.9, "no": 1.9,
          "spalle": 2.0, "occhiolino": 2.2, "giro": 2.4, "salta": 1.8, "inchino": 2.7, "balla": 7.4, "sgranchisciti": 4.6, "inclina": 2.0,
          "intera": 1.2, "viso": 1.2, "mezzo": 1.0, "girati": 2.2, "voltati": 1.6, "felice": 2.8, "arrabbiata": 2.8,
          "assonnata": 3.0, "sorpresa": 2.4, "triste": 2.8, "confusa": 3.8,
          "entusiasta": 3.4, "festosa": 3.4, "orgogliosa": 3.4, "offesa": 3.4, "infreddolita": 3.4, "birichina": 3.0, "risata": 3.4, "piange": 3.4,
          "conserte": 3.6, "pensosa": 3.8, "fianchi": 3.8, "pollice": 3.5, "cuore_mani": 4.0, "guance": 4.2, "guancia": 4.2, "presenta": 3.8, "affetto": 4.0, "imbarazzata": 4.0, "innamorata": 4.0, "sognante": 4.2, "determinata": 3.8, "zitta": 3.0, "posa": 3.2, "batte": 2.6, "punte": 2.2, "dondola": 4.0, "esplodi": 3.8}
FACCE = ["contenta", "felice", "risata", "entusiasta", "orgogliosa", "furba", "birichina", "occhiolino", "gattina", "innamorata", "bacio", "timida", "commossa", "supplica",
         "curiosa", "scettica", "sorpresa", "scioccata", "spaventata", "stordita", "triste", "piange", "arrabbiata", "furiosa", "offesa", "annoiata", "disgustata", "assonnata"]
ALTRE_FACCE = ["festosa", "golosa", "determinata", "sollevata", "affetto", "imbarazzata", "sognante", "idea", "concentrata", "musica", "confusa", "preoccupata", "delusa",
               "sbadiglio", "infreddolita", "accaldata"]   # solo con «tutte»
SCELTE = ["risata", "entusiasta", "furba", "birichina", "gattina", "innamorata", "scettica", "scioccata", "stordita", "piange", "furiosa", "offesa"]   # insieme ai movimenti: un assaggio
CORPO = ["saluta", "annuisci", "no", "spalle", "indica", "posa", "zitta", "pensosa", "conserte", "fianchi", "pollice", "cuore_mani", "guance", "presenta", "esulta", "giro", "inchino", "sgranchisciti", "balla"]

_fila: list[str] = []
_lavoro: asyncio.Task | None = None
_libera = 0.0  # quando finisce il gesto in corso


def attiva() -> bool:
    return _lavoro is not None and not _lavoro.done()


def ferma():
    """Lascia perdere i gesti ancora da fare (quello in corso finisce)."""
    global _lavoro
    _fila.clear()
    if attiva():
        _lavoro.cancel()
    _lavoro = None


async def _manda(nome: str):
    global _libera
    from . import aspetto, avvisi, umori

    _libera = time.monotonic() + DURATE.get(nome, 2.4)
    if umori.al_hud_gesto and (nome in aspetto.GESTI or nome in aspetto.SOLO_VIVA):
        umori.al_hud_gesto(nome)
    await avvisi.invia_a_tutti({"tipo": "gesto", "nome": nome})


async def _di_fila():
    while _fila:
        await asyncio.sleep(max(0.0, _libera - time.monotonic()))
        if _fila:
            await _manda(_fila.pop(0))


def _accoda(nomi: list[str]):
    global _lavoro
    _fila.extend(nomi)
    if not attiva():
        _lavoro = asyncio.create_task(_di_fila())


async def fai(nome: str, ctx=None):
    """Un gesto: subito, oppure in coda se nella stessa richiesta ce n'è già uno."""
    insieme = getattr(ctx, "gesti_chiesti", 0)
    if ctx is not None:
        ctx.gesti_chiesti = insieme + 1
    if insieme:
        _accoda([nome])
        return
    ferma()
    await _manda(nome)


async def mostra(cosa: str = "tutto", ctx=None):
    """Quello che sa fare: «facce», «corpo» o «tutto»; «facce+tutte» sono proprio tutte. Alla fine torna com'era."""
    from . import aspetto

    cosa, *resta = cosa.split("+")
    facce = [*FACCE, *ALTRE_FACCE] if "tutte" in resta else FACCE if cosa == "facce" else SCELTE
    nomi = {"facce": ["viso", *facce], "corpo": ["normale", *CORPO]}.get(cosa) or ["normale", *CORPO, "viso", *facce]
    nomi = [*nomi, "intera" if "intera" in resta else "normale"]
    if not aspetto.viva_pronta():  # senza la figura viva: solo i movimenti che ci sono
        nomi = [n for n in nomi if n not in aspetto.SOLO_VIVA]
    await fai(nomi[0], ctx)
    _accoda(nomi[1:])


# --- «Fammi vedere le gesta che puoi eseguire», «fai tutte le espressioni che hai» -------------------------------------------------------
_FACCE = r"es\w{0,2}p\w{0,2}ress?ion[ei]|smorfie|facce|faccine|emozioni"
_CORPO = r"gest[ia]|movenze|mosse|animazioni|pose"
_COSE = re.compile(rf"\b({_FACCE}|{_CORPO}|moviment[oi])\b")
_FAI = re.compile(r"\b(fai|fammi|fare|farmi|fa|mostra|mostrami|mostrare|esegui|eseguire|eseguimi|prova|provare|vedere|testa|testare)\b")
_SUE = re.compile(r"\b(che|quali|quant[ei])( \w+)? (tu )?(sai|puoi|riesci|hai|conosci)\b|\b(tuoi|tue|tuo|tutt[ie]|altr[oie]|qualche|delle|dei|un po di)\b|\bnuov[oa] (modello|figura|corpo|aspetto)\b")
_SUE_CERTE = re.compile(r"\b(che|quali|quant[ei])( \w+)? (tu )?(sai|puoi|riesci|hai|conosci)\b|\b(tuoi|tue)\b|\bnuov[oa] (modello|figura|corpo|aspetto)\b|\besegui")
# parole che dicono che si parla d'altro: le mani davanti alla telecamera, i soldi, gli scacchi, la palestra, un'immagine da creare…
_ALTRO = re.compile(r"\b(man[io]|dita|telecamera|webcam|ologramm\w*|modellar\w*|comandi|finestr\w*|scaric\w*|crea\w*|disegn\w*|video|foto|immagin\w*|"
                    r"conto|cont[oi]|banca\w*|spes[ae]|euro|matematic\w*|algebric\w*|aritmetic\w*|scacch\w*|idiomatic\w*|dialett\w*|modi di dire|"
                    r"palestra|allenament\w*|esercizi\w*|stretching|schiena|collo|yoga|spiega\w*|elenca\w*|elenco|scriv\w*|traduc\w*|pokemon|campion\w*|personagg\w*)\b")
_DI_ALTRI = re.compile(rf"\b({_FACCE}|{_CORPO}|moviment[oi]) (di(?! te\b)|del|della|dello|dei|degli|delle|dell|sul|sulla|in|al|alla)\b")
_INTERA = re.compile(r"\b(in piedi|(tutta |figura |corpo )?inter[ao]|modello completo|corpo completo|tutta quanta)\b")
BASTA = re.compile(r"(basta|ferma|fermati|stop|smettila|puo bastare|può bastare|a posto|ok basta)( cosi| così| ora| adesso)?")


def capisci(frase: str) -> str | None:
    """La richiesta di far vedere i suoi gesti: «tutto», «facce», «corpo» (con «+intera» se la vuole in piedi); None se è altro.
    `frase` è già pulita (minuscole, senza punteggiatura)."""
    if len(frase.split()) > 26 or not _COSE.search(frase) or _ALTRO.search(frase) or _DI_ALTRI.search(frase):
        return None
    if re.fullmatch(rf"fai ({_FACCE}|{_CORPO})", frase):
        return "facce" if re.search(_FACCE, frase) else "corpo"
    facce, corpo, movimenti = re.search(rf"\b({_FACCE})\b", frase), re.search(rf"\b({_CORPO})\b", frase), re.search(r"\bmoviment[oi]\b", frase)
    if not _FAI.search(frase) or not (_SUE if facce or corpo else _SUE_CERTE).search(frase):
        return None
    if re.search(r"\bmosse\b", frase) and not _SUE_CERTE.search(frase):
        return None  # «mostrami tutte le mosse»: di un gioco, più facilmente che sue
    cosa = "facce" if facce and not (corpo or movimenti) else "corpo" if not facce else "tutto"
    if cosa == "facce" and re.search(r"\b(altro|saluta|muoviti|balla)\b", frase):
        cosa = "tutto"
    return cosa + ("+tutte" if facce and re.search(r"\btutte\b", frase) else "") + ("+intera" if _INTERA.search(frase) else "")
