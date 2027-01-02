"""Interprete dal vivo: l'utente parla in italiano con una persona che parla un'altra lingua e Morgana traduce ogni frase
nei due sensi, ad alta voce e con la sua voce di sempre (la stessa voce, nell'altra lingua).

Si avvia con «Morgana, fai da interprete con l'inglese» (o spagnolo, francese, tedesco...). Da quel momento non serve
dire «Morgana»: ogni frase sentita si traduce (italiano -> l'altra lingua, l'altra lingua -> italiano) e nella chat
(o nel Visore, se Morgana è in sottofondo) si vedono le due frasi. Finisce con «basta interprete» o «stop» detto
dall'utente, oppure da solo dopo qualche minuto di silenzio. «Passa allo spagnolo» cambia lingua senza uscire.
"""
import asyncio
import difflib
import logging
import re
import time
from pathlib import Path

from . import comandi_rapidi, llm

log = logging.getLogger("morgana.interprete")

# Le lingue che la voce di Morgana sa parlare (Qwen3-TTS): codice -> nome, bandiera, come si riconosce nella frase
LINGUE = {
    "en": ("inglese", "🇬🇧", r"ingles\w*|english|american\w*"),
    "es": ("spagnolo", "🇪🇸", r"spagnol\w*|castiglian\w*|espa[nñ]ol"),
    "fr": ("francese", "🇫🇷", r"frances\w*|fran[cç]ais"),
    "de": ("tedesco", "🇩🇪", r"tedesc\w*|deutsch"),
    "pt": ("portoghese", "🇵🇹", r"portoghes\w*|brasilian\w*"),
    "ru": ("russo", "🇷🇺", r"russ[oaie]"),
    "ja": ("giapponese", "🇯🇵", r"giappones\w*"),
    "ko": ("coreano", "🇰🇷", r"corean\w*"),
    "zh": ("cinese", "🇨🇳", r"cines\w*|mandarin\w*"),
}
ITALIANO = "🇮🇹"
# lingue che la voce non sa dire bene: meglio dirlo subito che parlare in un modo che non si capisce
NON_SUPPORTATE = re.compile(r"\b(arab|rumen|romen|polacc|olandes|ucrain|albanes|turc|grec|hindi|indian|svedes|norveges|"
                            r"danes|finlandes|ungheres|cec[oa]\b|croat|serb[oa]\b|bulgar|ebraic|persian|indonesian|"
                            r"vietnamit|thailandes|filippin|catalan|bengales|urdu|swahili|sloven|slovacc|lituan|letton|"
                            r"eston|georgian|armen|maltes|islandes|irlandes|gallese)\w*")
# presentazione per l'altra persona, nella sua lingua (detta all'inizio, dopo il messaggio per l'utente)
PRESENTAZIONE = {
    "en": "Hi! I'm Morgana and I'll be your interpreter: I'll translate what you say into Italian, and the Italian "
          "into English.",
    "es": "¡Hola! Soy Morgana y seré tu intérprete: traduciré lo que digas al italiano, y el italiano al español.",
    "fr": "Bonjour ! Je suis Morgana, votre interprète : je traduirai ce que vous dites en italien, et l'italien en "
          "français.",
    "de": "Hallo! Ich bin Morgana und dolmetsche für Sie: Ich übersetze, was Sie sagen, ins Italienische und das "
          "Italienische ins Deutsche.",
    "pt": "Olá! Eu sou a Morgana e vou ser a sua intérprete: traduzo o que disser para italiano, e o italiano para "
          "português.",
    "ru": "Здравствуйте! Я Моргана, ваш переводчик: я переведу ваши слова на итальянский, а итальянскую речь на русский.",
    "ja": "こんにちは！通訳のモルガナです。あなたの言葉をイタリア語に、イタリア語を日本語に訳します。",
    "ko": "안녕하세요! 통역을 맡은 모르가나입니다. 말씀하신 내용은 이탈리아어로, 이탈리아어는 한국어로 통역해 드릴게요.",
    "zh": "你好！我是莫尔加纳，你的翻译。我会把你说的话翻译成意大利语，再把意大利语翻译成中文。",
}

SILENZIO_MASSIMO = 5 * 60  # dopo 5 minuti senza frasi l'interprete si chiude da solo
_LINGUA_NOMINATA = [(codice, re.compile(rf"\b({espr})\b")) for codice, (_, _, espr) in LINGUE.items()]

# «fai da interprete», «mi fai da traduttrice con il tedesco», «modalità interprete», «interprete inglese»...
# (sulla frase già pulita da comandi_rapidi.pulisci: minuscole, senza punteggiatura né «Morgana»)
AVVIO = re.compile(
    r"\b(fai|fa|fammi|farmi|facci|farci|faresti|faccia) (da |l |la |il |un po da |un po l )?"
    r"(interprete|traduttrice|traduttore)\b|\bfare da (interprete|traduttrice|traduttore)\b|"
    r"\b(attiva|avvia|accendi|apri|usa|metti|entra in|passa in|passa alla) (la |l |il )?(modalit[aà] )?"
    r"(interprete|traduttrice|traduttore|traduzione simultanea)\b|"
    r"\bmodalit[aà] (interprete|traduttrice|traduttore|traduzione)\b|"
    r"^interprete\b|\btraduzione simultanea\b|\btraduci (tutto quello che (diciamo|dico|dice|dicono)|in simultanea|"
    r"simultaneamente)\b")
FINE = re.compile(
    r"\b(basta|stop|fine|ferma|fermati|chiudi|esci|smetti|termina|spegni|disattiva)( di fare| di usare| dalla| dal| dall| "
    r"con la| con l| con il| la| l| il)?( modalit[aà])? (interprete|traduttrice|traduttore|traduzione|traduzioni|"
    r"tradurre)\b|\b(smetti|smettila|basta) di tradurre\b|\bnon (serve|c e bisogno di) (più )?(l )?interprete\b|"
    r"\bfine interprete\b")
# «basta», «stop» da soli: solo se li dice l'utente (la sua voce), così un «stop!» dell'altra persona si traduce
BASTA_SOLO = re.compile(r"(ok |va bene |grazie )?(basta|stop|basta così|fine|fermati|abbiamo finito|ho finito)( grazie)?")
# «passa allo spagnolo», «cambia lingua in tedesco», «(adesso) con l'inglese»: solo se c'è davvero una lingua
CAMBIO = re.compile(r"(ora |adesso )?(((cambia|cambiamo) lingua|passa(re|mo)?|traduci|interprete)"
                    r"( in| con| a| al| allo| alla| all| ad)?|in|con)( l| il| lo| la)? (?P<lingua>\w+)( per favore)?")
# frasi che Whisper "inventa" sul rumore, in varie lingue
INVENTATE = ("thanks for watching", "thank you for watching", "subtitles by", "please subscribe", "like and subscribe",
             "amara.org", "sottotitoli", "grazie per la visione", "untertitel", "sous-titres", "subtítulos",
             "legendas", "продолжение следует", "субтитр", "ご視聴", "字幕", "시청해")
_PAROLE_ITALIANE = {"il", "lo", "la", "gli", "le", "di", "che", "è", "e", "un", "una", "per", "non", "mi", "ti", "ci",
                    "con", "del", "della", "sono", "ma", "se", "come", "cosa", "questo", "questa", "anche", "ho", "hai",
                    "sei", "alle", "al", "allo", "alla", "dal", "nel", "nella", "sì", "grazie", "ciao", "buongiorno",
                    "dove", "quanto", "quando", "perché", "molto", "tu", "io", "lei", "lui", "noi", "voi", "siamo"}

_stato: dict = {}


def attivo(canale: str | None = None) -> bool:
    """L'interprete è acceso (su quel canale: «pc» o «telefono»)? Dopo qualche minuto di silenzio si spegne da solo."""
    if _stato and time.time() - _stato["ts"] > SILENZIO_MASSIMO:
        log.info("Interprete chiuso da solo: %d minuti senza frasi", SILENZIO_MASSIMO // 60)
        _stato.clear()
    return bool(_stato) and (canale is None or _stato["canale"] == canale)


def scadenza() -> float:
    """Quando si chiuderà da solo, se nessuno parla (per restare in ascolto fino ad allora)."""
    return _stato["ts"] + SILENZIO_MASSIMO if _stato else 0.0


def lingua() -> str:
    return _stato.get("lingua", "")


def _con(codice: str) -> str:
    """«con l'inglese», «con lo spagnolo», «con il tedesco»."""
    nome = LINGUE[codice][0]
    return f"con l'{nome}" if nome[0] in "aeiou" else f"con lo {nome}" if re.match(r"s[^aeiou]|z|gn|ps", nome) \
        else f"con il {nome}"


def _lingua_nella_frase(frase: str) -> str | None:
    trovate = [(m.start(), codice) for codice, espr in _LINGUA_NOMINATA for m in espr.finditer(frase)]
    return min(trovate)[1] if trovate else None


ALTRO_DISCORSO = re.compile(r"\b(messaggio|scrivi|scrivere|scrivigli|scrivile|manda|mandare|invia|digli|dille|"
                            r"ricorda|ricordami|promemoria|diario|domani|ieri)\b")


def chiede_avvio(frase_pulita: str) -> bool:
    """«fai da interprete...» (ma non «scrivi a Luca: mi fai da interprete domani?»)."""
    return (bool(AVVIO.search(frase_pulita)) and not FINE.search(frase_pulita)
            and not ALTRO_DISCORSO.search(frase_pulita))


def chiede_fine(frase_pulita: str) -> bool:
    return bool(FINE.search(frase_pulita))


def e_comando(testo: str) -> bool:
    """«basta interprete», «stop», «passa allo spagnolo»: un comando breve per l'interprete. Non va scartato come eco
    anche se Morgana ha appena detto quelle parole (le dice nelle istruzioni all'inizio)."""
    pulita = comandi_rapidi.pulisci(testo)
    return len(pulita.split()) <= 4 and bool(chiede_fine(pulita) or BASTA_SOLO.fullmatch(pulita)
                                             or (CAMBIO.fullmatch(pulita) and _lingua_nella_frase(pulita)))


async def avvia(frase: str, canale: str = "pc") -> dict:
    """«fai da interprete con lo spagnolo»: {"testo" per l'utente, "audio_extra": la presentazione per l'altra persona}."""
    from . import strumenti, voce

    pulita = comandi_rapidi.pulisci(frase)
    codice = _lingua_nella_frase(pulita)
    if not codice:
        altra = NON_SUPPORTATE.search(pulita)
        if altra:
            nomi = ", ".join(n for n, _, _ in LINGUE.values())
            return {"testo": f"Mi dispiace, con la mia voce non so parlare bene quella lingua: posso fare da interprete "
                             f"con {nomi}."}
        codice = "en"  # senza lingua: l'inglese, la più probabile
    nome = LINGUE[codice][0]
    strumenti.in_attesa.pop(canale, None)  # un «sí» dell'altra persona non deve confermare un'azione rimasta in sospeso
    _stato.clear()
    _stato.update(lingua=codice, canale=canale, ts=time.time(), inizio=time.time(), storia=[], dette=[])
    log.info("Interprete acceso: italiano <-> %s (%s)", nome, canale)
    testo = (f"Faccio da interprete {_con(codice)}. Parlate pure senza dire Morgana: traduco ogni frase nei due "
             "sensi. Aspettate che finisca di parlare prima di rispondere. Per finire dite «basta interprete», "
             "oppure smetto da sola dopo cinque minuti di silenzio.")
    if not _lingua_nella_frase(pulita) and codice == "en":
        testo += " Per un'altra lingua dimmi ad esempio «interprete con lo spagnolo»."
    presentazione = PRESENTAZIONE[codice]
    _ricorda_detta(presentazione)
    return {"testo": testo, "audio_extra": await voce.sintetizza_parti(presentazione, lingua=codice)}


def ferma() -> str:
    if not _stato:
        return "Non stavo facendo da interprete."
    log.info("Interprete spento (%d frasi tradotte di recente)", len(_stato.get("storia", [])))
    _stato.clear()
    return "Interprete spento: torno a parlare solo in italiano."


def _pulisci(testo: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", (testo or "").lower()).split())


def _ricorda_detta(frase: str):
    adesso = time.time()
    dette = _stato.setdefault("dette", [])
    dette.append((adesso, _pulisci(frase)))
    _stato["dette"] = [(t, f) for t, f in dette if adesso - t < 40][-8:]


def da_ignorare(testo: str) -> bool:
    """Rumore o eco: frasi che Whisper inventa, oppure Morgana stessa (una sua traduzione appena detta che torna
    dalle casse, anche corta come «Thank you»): ritradotta, rimbalzerebbe all'infinito."""
    pulito = _pulisci(testo)
    if len(pulito) < 2 or pulito in ("you", "thank you you", "ok ok") or any(f in pulito for f in INVENTATE):
        return True
    adesso = time.time()
    for quando, detta in _stato.get("dette", []):
        if adesso - quando < 40 and detta and (pulito == detta or (len(pulito) >= 4 and pulito in detta)
                                               or difflib.SequenceMatcher(None, pulito, detta).ratio() > 0.8):
            log.info("Interprete: «%s» è la mia voce dalle casse, non la traduco", testo)
            return True
    return False


async def trascrivi(percorso: Path, campioni) -> tuple[str, str | None]:
    """Trascrizione con la lingua riconosciuta da Whisper (online; se non c'è, quello del PC)."""
    try:
        esito = await llm.trascrivi_lingua(percorso)
        if esito is not None:
            return esito
    except Exception as e:
        log.warning("Trascrizione online non riuscita, uso quella del PC: %s", e)
    from . import ascolto

    if ascolto.disponibile():
        return await asyncio.to_thread(ascolto.trascrivi_lingua, campioni)
    return "", None


def _sembra_italiano(testo: str) -> bool:
    parole = re.findall(r"[a-zàèéìòù]+", (testo or "").lower())
    return sum(p in _PAROLE_ITALIANE for p in parole) >= max(1, len(parole) // 6)


async def traduci(testo: str, lingua_sentita: str | None = None) -> tuple[str, str]:
    """(traduzione, codice della sua lingua). Italiano -> l'altra lingua; l'altra (o un'altra ancora) -> italiano."""
    straniera = _stato["lingua"]
    nome = LINGUE[straniera][0]
    indizio = ""
    if lingua_sentita == "it":
        indizio = "\n(Il riconoscimento vocale dice che la frase è in italiano.)"
    elif lingua_sentita:
        indizio = f"\n(Il riconoscimento vocale dice che la frase NON è in italiano: codice «{lingua_sentita}».)"
    contesto = "\n".join(f"- {o} => {t}" for o, t, _ in _stato["storia"][-4:])
    sistema = (
        f"Sei un'interprete professionista tra l'italiano e il {nome} in una conversazione dal vivo. Se la frase è in "
        f"italiano, traducila in {nome}; se è in {nome} (o in un'altra lingua), traducila in italiano. Traduci fedelmente "
        "e in modo naturale, come si parla, con lo stesso tono e registro (tu o lei); nomi propri invariati; numeri e "
        "orari come si dicono a voce nella lingua di arrivo. La frase arriva da un microfono: se ci sono piccoli errori "
        "di trascrizione traduci il senso più probabile. Niente commenti, spiegazioni, note o virgolette: solo la "
        "traduzione. Rispondi SOLO così: il codice della lingua IN CUI HAI TRADOTTO (it se hai tradotto in italiano, "
        f"{straniera} se hai tradotto in {nome}), una barra verticale, la traduzione. Esempi: «{straniera}|...» per "
        "una frase italiana, «it|...» per una frase straniera.")
    if contesto:
        sistema += "\nFrasi precedenti di questa conversazione (solo per il contesto):\n" + contesto
    msg, cervello = await llm.chat([{"role": "system", "content": sistema},
                                    {"role": "user", "content": testo + indizio}],
                                   max_token=500, temperatura=0.2, preferisci="groq2,gemini,groq")
    risposta = (msg.content or "").strip()
    trovato = re.match(r"\s*\[?([a-zA-Z]{2})\]?\s*[|｜:]\s*(.+)", risposta, re.S)
    detto = trovato.group(1).lower() if trovato and trovato.group(1).lower() in ("it", straniera) else None
    traduzione = trovato.group(2).strip() if trovato else risposta
    traduzione = re.sub(r"^[\"«“'„]+|[\"»”'“]+$", "", traduzione.split("\n")[0].strip()).strip()
    # in che lingua è la traduzione: quella attesa dalla lingua sentita da Whisper; se il cervello dice altro (a
    # volte scrive il codice della frase di partenza), decide il testo stesso
    attesa = straniera if lingua_sentita == "it" else "it" if lingua_sentita else None
    if attesa and detto and detto != attesa or not (attesa or detto):
        codice = "it" if _sembra_italiano(traduzione) else straniera
    else:
        codice = attesa or detto
    log.info("Interprete (%s, %s -> %s): %s => %s", cervello, lingua_sentita or "?", codice, testo, traduzione)
    return traduzione, codice


def _trascrizione_visore() -> dict:
    """Le ultime frasi nel Visore (quando Morgana è in sottofondo): l'originale e sotto la traduzione."""
    straniera = _stato["lingua"]
    bandiera = {"it": ITALIANO, straniera: LINGUE[straniera][1]}
    righe = []
    for originale, traduzione, verso in _stato["storia"][-4:]:
        da = straniera if verso == "it" else "it"
        righe.append(f"{bandiera.get(da, '🌍')} {originale}\n➜ **{bandiera.get(verso, '🌍')} {traduzione}**")
    return {"tipo": "testo", "titolo": f"🌍 Interprete · {LINGUE[straniera][0]}", "testo": "\n\n".join(righe)}


async def gestisci(testo: str, livello: str = "proprietario", lingua_sentita: str | None = None) -> dict:
    """Una frase durante l'interprete: comando (fine, cambio lingua) o frase da tradurre.
    {"testo": da mostrare e dire, "lingua_voce": in che lingua dirlo, "ui": [...]}"""
    _stato["ts"] = time.time()
    pulita = comandi_rapidi.pulisci(testo)
    # L'utente (la sua voce, o una frase troppo corta per riconoscerla): «stop» e «basta» da soli valgono come fine
    di_marco = livello in ("proprietario", "fidato")
    if chiede_fine(pulita) or (di_marco and BASTA_SOLO.fullmatch(pulita)):
        return {"testo": ferma(), "lingua_voce": "it"}
    avvio = di_marco and chiede_avvio(pulita)
    if avvio or (di_marco and CAMBIO.fullmatch(pulita)):
        codice = _lingua_nella_frase(pulita)
        if codice:
            _stato.update(lingua=codice, storia=[])
            log.info("Interprete: adesso italiano <-> %s", LINGUE[codice][0])
            return {"testo": f"Va bene, adesso faccio da interprete {_con(codice)}.", "lingua_voce": "it"}
        if avvio:
            return {"testo": f"Sto già facendo da interprete {_con(_stato['lingua'])}: parlate pure.",
                    "lingua_voce": "it"}
    try:
        traduzione, codice = await traduci(testo, lingua_sentita)
    except llm.NessunCervello as e:
        log.warning("Interprete: nessun cervello per tradurre (%s)", e)
        return {"testo": "Non riesco a tradurre adesso: i cervelli online non rispondono. Riprova tra poco.",
                "lingua_voce": "it"}
    if not traduzione:
        return {"testo": "Non ho capito bene: ripeti, per favore.", "lingua_voce": "it"}
    _stato["storia"] = (_stato["storia"] + [(testo, traduzione, codice)])[-8:]
    _ricorda_detta(traduzione)
    bandiera = ITALIANO if codice == "it" else LINGUE.get(codice, ("", "🌍"))[1]
    return {"testo": f"{bandiera} {traduzione}", "lingua_voce": codice, "ui": [_trascrizione_visore()]}
