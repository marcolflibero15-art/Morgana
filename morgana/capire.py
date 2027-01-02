"""Capire meglio: quello che si guarda in una frase prima di rispondere.

- Le richieste doppie («abbassa il volume e apri Spotify»): si dividono, quelle semplici si fanno subito e in ordine, il
  resto va al cervello, che sa quante cose gli sono state chieste (e se ne salta una si fa controllare).
- Le correzioni («intendevo Grok», «no, 18:30», «ho detto Roma, non Torino»): dicono come andava capita la richiesta di
  prima, quindi la si ricostruisce giusta e si rifà quella, invece di prendere la frase da sola.
- I modi di dire dell'utente («quando dico la solita intendo la mia playlist»): li insegna lui, valgono subito e per sempre.

Qui non c'è nessun cervello online: sono regole, quindi rispondono all'istante e funzionano anche senza internet.
Le stesse regole, per il telefono quando risponde da solo, stanno in web/capire.js: cambiandole qui vanno cambiate anche lì."""
import difflib
import json
import logging
import re
import time
import unicodedata

from . import config

log = logging.getLogger("morgana.capire")
MODI = config.DATI / "modi_di_dire.json"
MASSIMI_MODI = 120
CORREZIONE_ENTRO = 600  # secondi: oltre, «intendevo…» non parla più dell'ultima richiesta


def piana(testo: str) -> str:
    """Minuscole, senza accenti né punteggiatura (le ore «18:30» restano intere)."""
    t = unicodedata.normalize("NFKD", (testo or "").lower().replace("’", "'")).encode("ascii", "ignore").decode()
    t = re.sub(r"(?<=\d)[:.](?=\d\d\b)", "§", t)
    return " ".join(re.sub(r"[^\w§]+", " ", t).split()).replace("§", ":")


# --- Le richieste con più cose dentro ---------------------------------------------------------------------------------
_VERBI = (
    r"apr(?:i|imi|ilo|ila)|chiud(?:i|imi|ilo|ila)|mett(?:i|imi|ici|ilo|ila)|togl(?:i|imi|ilo|ila)|lev(?:a|ami|alo|ala)|abbass(?:a|ami|alo|ala)|"
    r"alz(?:a|ami|alo|ala)|spegn(?:i|imi|ilo|ila)|accend(?:i|imi|ilo|ila)|cerc(?:a|ami)|trov(?:a|ami)|dimmi|dammi|fammi|fai|mand(?:a|agli|ale|ami)|"
    r"scriv(?:i|imi|igli|ile)|avvi(?:a|ami|alo)|ferm(?:a|alo|ala)|riavvi(?:a|alo)|mostr(?:a|ami)|ricord(?:a|ami|ati)|segn(?:a|ami|alo|ati|atelo)|aggiung(?:i|ici|imi)|"
    r"impost(?:a|ami)|svegliami|chiam(?:a|ami|alo|ala)|legg(?:i|imi)|controll(?:a|ami)|cre(?:a|ami)|spieg(?:a|ami)|traduc(?:i|imi)|salt(?:a|alo)|"
    r"riduc(?:i|ilo|ila)|ingrandisc(?:i|ilo|ila)|minimizz(?:a|ala)|massimizz(?:a|ala)|spost(?:a|ati|alo|ala)|vai|portami|riproduci|attiv(?:a|ala|alo)|"
    r"disattiv(?:a|ala|alo)|scaric(?:a|ami)|guard(?:a|ami)|elimin(?:a|alo)|cancell(?:a|alo|ala)|rispond(?:i|igli|ile)|blocc(?:a|alo)|pulisc(?:i|imi)|"
    r"regol(?:a|ala)|disegn(?:a|ami)|gener(?:a|ami)|copi(?:a|alo)|salv(?:a|alo|ala)|stamp(?:a|ami)|invi(?:a|agli)|digli|dille|lanci(?:a|ami)|passa|"
    r"volume\s+(?:al?|su|gi[uù]|pi[uù]|di)|timer\s+(?:di|da|per)|pausa\s+(?:la\s+)?musica|silenzi(?:a|ami)|zittisci|muta|smuta|riattiv(?:a|ala|alo)|suona(?:mi)?|registra|"
    r"organizz(?:a|ami)|prepar(?:a|ami)|calcol(?:a|ami)|correggi(?:lo|la|mi)?|programm(?:a|ami)|riassum(?:i|imi)|smett(?:i|ila)|torna|prendi|installa")
_DOMANDE = r"che (?:tempo|ore?|giorno|cosa)|quant[oaie]\b|quando\b|cosa\b|com[e']|dov[e']|chi\b|quali?\b"
_STACCO = re.compile(
    rf"\s*(?:[,;.!]\s*(?:e\s+)?(?:anche\s+)?(?:poi\s+|dopo\s+|quindi\s+)?|\s(?:e\s+)?(?:poi|dopodich[eé]|infine)\s+|\se\s+(?:anche\s+|dopo\s+|adesso\s+)?)"
    rf"(?=(?:mi\s+)?(?:{_VERBI}|{_DOMANDE})\b)", re.I)
_VERBO = re.compile(rf"^(?:mi\s+|puoi\s+|per favore\s+)?(?:{_VERBI})\b", re.I)
# dopo questi comincia un contenuto a parole libere («scrivi a Luca che arrivo e porto il pane»): non si taglia
_DETTATURA = re.compile(
    r"^\W*(?:morgana\W+|ehi\W+|per favore\W+|mi\s+|puoi\s+)*(?:scriv\w*|mand\w*|invi\w*|rispond\w*|digli|dille|segna\w*|annot\w*|appunt\w*|ricord\w*|traduc\w*|cre[ai]\w*|"
    r"programm\w*|gener\w*|disegn\w*|raccont\w*|chied\w*|quando|se|appena|ogni|prima|dopo|fai (?:una?|il|la|un'|finta)|fammi (?:una?|il|la|un')|svegliami|"
    r"impar\w*|immagin\w*|spieg\w*|cerca\w*|calcol\w*|organizz\w*|prepar\w*|modific\w*|cambi\w*|aggiung\w*|corregg\w*|costru\w*|progett\w*)\b", re.I)
_CHIAMATA = re.compile(r"^\W*(?:ehi\W+|ok\W+|senti\W+|allora\W+)*morgana\b\W*", re.I)
# comandi che cambiano modo di fare, aspettano un sì o portano via la conversazione: mai in mezzo a una richiesta doppia
_DA_SOLI = re.compile(r"^(lettura|cucina|quiz|diario|interprete|tel|rispondi|domande|promemoria_fatto|presentazione|gioco|approfondisci|seguito|"
                      r"riattacca|scadenza_fatta|chiama|non_chiamare|casa_regola|crescita|creatore|chi_sei|guida|saluto|partita|trading|mani|cambia_voce|"
                      r"modo_)")


def parti(testo: str) -> list[str]:
    """Le cose chieste in una frase, una per una; la frase intera se è una sola (o se dentro c'è un testo dettato)."""
    intera = _CHIAMATA.sub("", " ".join((testo or "").split())).strip()
    if len(intera) < 9 or len(intera) > 260 or re.search(r"[«\"“].*\b(e|poi)\b.*[»\"”]", intera):
        return [intera]
    pezzi = [p.strip(" ,;.") for p in _STACCO.split(intera) if p and p.strip(" ,;.")]
    if len(pezzi) < 2 or len(pezzi) > 8:
        return [intera]
    # un testo dettato o una condizione può contenere altri verbi: si taglia solo se è l'ultima cosa detta
    if any(_DETTATURA.match(p) for p in pezzi[:-1]):
        return [intera]
    if not (_VERBO.match(pezzi[0]) or re.match(rf"(?:{_DOMANDE})", pezzi[0], re.I)):
        return [intera]
    return pezzi


def _stesso_verbo(pezzo: str, riconosci) -> list[tuple[str, str]] | None:
    """«apri Spotify e Discord» -> [«apri Spotify», «apri Discord»], se ognuno da solo è un comando che capisco."""
    m = re.fullmatch(r"(apri|avvia|chiudi|accendi|spegni|lancia)\s+(.+)", pezzo, re.I)
    cose = re.split(r"\s*,\s*|\s+e\s+(?:poi\s+)?", m.group(2)) if m else []
    if not 2 <= len(cose) <= 4 or any(not c or len(c.split()) > 4 for c in cose):
        return None
    comandi = [riconosci(f"{m.group(1)} {c}") for c in cose]
    return comandi if all(comandi) and len({c[0] for c in comandi}) == 1 else None


def subito(testo: str, riconosci) -> tuple[list[tuple[str, str]], str]:
    """(comandi da fare subito, in ordine; quello che resta per il cervello). Lista vuota: niente da dividere."""
    pezzi = parti(testo)
    if len(pezzi) == 1:
        stessi = _stesso_verbo(pezzi[0].rstrip(".!?"), riconosci)
        return (stessi, "") if stessi and not any(_DA_SOLI.match(c[0]) for c in stessi) else ([], testo)
    comandi: list[tuple[str, str]] = []
    for i, p in enumerate(pezzi):
        c = riconosci(p)
        altri = None if c else _stesso_verbo(p, riconosci)
        if (not c and not altri) or any(_DA_SOLI.match(x[0]) for x in (altri or [c])):
            return comandi, " e ".join(pezzi[i:]) if comandi else testo
        comandi += altri or [c]
    return comandi, ""


def in_una(comandi: list[tuple[str, str]], detti: list[str]) -> str:
    """La risposta a più comandi fatti uno dietro l'altro. Tre o più cose fatte (non risposte a domande) si dicono in due parole: quali sono si
    vede già, con la spunta."""
    from . import scene

    tutti = " ".join(detti)
    if len(detti) < 3 or any(c[0] not in scene.PASSI_AMMESSI - {"timer"} for c in comandi) or re.search(r"\?|\bnon\b|\bNON\b", tutti):
        return tutti
    return f"Fatto, tutte e {({3: 'tre', 4: 'quattro', 5: 'cinque', 6: 'sei', 7: 'sette', 8: 'otto'}).get(len(detti), str(len(detti)))}."


_CONTINUA = re.compile(r"^\W*(cerc|vai|scriv|clicc|premi|selezion|entra|riproduc|metti|mostra|gioca|incoll)\w*\b", re.I)


def quante_azioni(testo: str) -> int:
    """Quante cose da FARE (non domande) ci sono in una richiesta. «apri YouTube e cerca i Pinguini» è una sola."""
    quante, prima = 0, ""
    for p in parti(testo):
        if _VERBO.match(p) and not re.match(r"\s*(dimmi|spieg|racconta)", p, re.I) and not (_CONTINUA.match(p) and re.match(r"\W*(apri|vai|avvia|cerca)", prima, re.I)):
            quante += 1
        prima = p
    return quante


def nota_parti(testo: str) -> str:
    pezzi = parti(testo)
    if len(pezzi) < 2:
        return ""
    return ("\n\n[Nota automatica, l'utente non la vede: sono " + str(len(pezzi)) + " richieste in una: "
            + "; ".join(f"{i}) {p}" for i, p in enumerate(pezzi, 1)) + ". Falle tutte, in quest'ordine, e rispondi una volta sola.]")


# --- Le correzioni -------------------------------------------------------------------------------------------------------
_NIENTE = re.compile(r"^(?:no+ )*(niente|nulla|grazie|no+$|basta|lascia (stare|perdere)|annulla|fa niente|non importa|tranquilla|stop|aspetta|ferma|va bene|ok)\b")
_INTENDEVO = re.compile(r"^\W*(?:(?:no+|ma|scusa|aspetta|ehm|morgana)\W+)*(?:io\s+)?(?:intendevo|intendo|volevo dire|volevo|dicevo|(?:ti\s+)?(?:avevo|ho)\s+(?:detto|chiesto)|era|"
                        r"parlavo di|mi riferivo a)\s+(?:dire\s+|di\s+)?(?P<x>.+?)\W*$", re.I | re.S)
_NON_MA = re.compile(r"^\W*(?:no+\W+)?non\s+(?:ho detto\s+|intendevo\s+|volevo\s+|era\s+)?(?P<no>[^,;]{2,40}?)\s*[,;]?\s+(?:ma|bens[iì]|intendevo|ho detto|volevo|era)\s+(?P<si>.+?)\W*$", re.I)
_SI_NON = re.compile(r"^\W*(?:no+\W+)?(?:ho detto\s+|intendevo\s+|volevo\s+|era\s+)?(?P<si>[^,;]{2,60}?)\s*[,;]\s*(?:e\s+)?non\s+(?P<no>[^,;]{2,40}?)\W*$", re.I)
_NO_BREVE = re.compile(r"^\W*no+[\s,.!]+(?P<x>[^?]{2,160}?)\W*$", re.I)
_HAI_CAPITO = re.compile(r"\bhai capito\s+(?P<no>[^,;.]{2,40}?)[\s,;.]+(?:ma|invece)?\s*(?:io\s+)?(?:ho detto|intendevo|dicevo|era)\s+(?P<si>.+?)\W*$", re.I)
_ORA = r"(?:alle |all'|le |ore |dalle )?\d{1,2}(?:[:.]\d{2}| e (?:mezza|un quarto|\d{1,2}))?(?: (?:di|del) (?:mattina|pomeriggio|sera|notte))?"
_GIORNO = r"(?:oggi|domani|dopodomani|stasera|stamattina|stanotte|luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|sabato|domenica)"


def _suono(testo: str) -> str:
    from . import computer

    return computer._suono(testo)


def _somiglia(a: str, b: str) -> float:
    a, b = piana(a), piana(b)
    if not a or not b:
        return 0.0
    voto = difflib.SequenceMatcher(None, a, b).ratio()
    sa, sb = _suono(a), _suono(b)
    if len(sa) >= 2 and sa == sb:
        voto = max(voto, 0.9)
    elif min(len(sa), len(sb)) >= 3:
        voto = max(voto, 0.92 * difflib.SequenceMatcher(None, sa, sb).ratio())
    return voto


def _piu_simile(cosa: str, frase: str, minimo: float) -> str:
    """Il pezzo di `frase` (da una a tre parole) che somiglia di più a `cosa`."""
    parole = re.findall(r"[\w':]+", frase)
    quante, meglio = len(cosa.split()), ("", 0.0)
    for n in {max(1, quante - 1), quante, quante + 1}:
        for i in range(len(parole) - n + 1):
            pezzo = " ".join(parole[i:i + n])
            voto = _somiglia(cosa, pezzo)
            if voto > meglio[1] and piana(pezzo) != piana(cosa):
                meglio = (pezzo, voto)
    return meglio[0] if meglio[1] >= minimo else ""


def _metti_al_posto(frase: str, vecchio: str, nuovo: str) -> str:
    parole = r"\W+".join(re.escape(p) for p in re.findall(r"[\w']+", vecchio))
    return re.sub(rf"(?<!\w){parole}(?!\w)", lambda _: nuovo, frase, count=1, flags=re.I) if parole else frase


def correzione(testo: str, precedente: str, quando: float | None = None) -> dict | None:
    """La frase corregge la richiesta di prima? {"rifatta": la richiesta giusta ("" se non si può ricostruire), "sentito", "giusto",
    "detta": cosa ha precisato}. None se non è una correzione."""
    testo, precedente = " ".join((testo or "").split()), " ".join((precedente or "").split())
    if not testo or not precedente or len(testo) > 200 or testo.endswith("?") or (quando and time.time() - quando > CORREZIONE_ENTRO):
        return None
    if _NIENTE.match(piana(testo)) and len(testo.split()) > 1 and not re.search(r"\b(intend|detto|volevo|non)\w*", testo, re.I):
        return None
    for regola in (_HAI_CAPITO, _NON_MA, _SI_NON):
        m = regola.match(testo) if regola is not _HAI_CAPITO else regola.search(testo)
        if m:
            sbagliata = m["no"].strip() if piana(m["no"]) in piana(precedente) else _piu_simile(m["no"], precedente, 0.62)
            if sbagliata and piana(m["si"]) != piana(sbagliata) and len(m["si"].split()) <= 8:
                return {"rifatta": _metti_al_posto(precedente, sbagliata, m["si"].strip()), "sentito": sbagliata, "giusto": m["si"].strip(),
                        "detta": m["si"].strip()}
    m, chiara = _INTENDEVO.match(testo), True
    if not m:
        m, chiara = _NO_BREVE.match(testo), False
    if not m or _NIENTE.match(piana(m["x"])):
        return None
    cosa = m["x"].strip(" .,;")
    # l'ora o il giorno giusto: si cambia quello
    for tipo in (_ORA, _GIORNO):
        if re.fullmatch(tipo, cosa, re.I):
            vecchia = re.search(rf"(?<![\w:]){tipo}(?![\w:])", precedente, re.I)
            if vecchia:
                prima = vecchia.group(0)
                articolo = re.match(r"(alle |all'|le |ore |dalle )", prima, re.I)
                nuova = cosa if not articolo or re.match(r"(alle |all'|le |ore |dalle )", cosa, re.I) else articolo.group(1) + cosa
                return {"rifatta": (precedente[:vecchia.start()] + nuova + precedente[vecchia.end():]).strip(), "sentito": "", "giusto": "", "detta": cosa}
            return {"rifatta": f"{precedente.rstrip(' .!?')} {cosa}", "sentito": "", "giusto": "", "detta": cosa}
    # una parola capita male: quella che le somiglia nella richiesta di prima («glock» -> «Grok»)
    if len(cosa.split()) <= 3:
        sentito = _piu_simile(cosa, precedente, 0.56 if chiara else 0.66)
        if sentito:
            return {"rifatta": _metti_al_posto(precedente, sentito, cosa), "sentito": sentito, "giusto": cosa, "detta": cosa}
    if not chiara:  # «no, mettila più piano»: è una richiesta nuova, che parte da quella di prima
        return {"rifatta": "", "sentito": "", "giusto": "", "detta": cosa} if len(cosa.split()) >= 2 else None
    return {"rifatta": "", "sentito": "", "giusto": "", "detta": cosa}


def nota_correzione(c: dict, precedente: str) -> str:
    if c["rifatta"]:
        return (f"\n\n[Nota automatica, l'utente non la vede: sta correggendo la richiesta di prima. Quella giusta è: «{c['rifatta'][:300]}». Falla adesso così, "
                "senza scusarti a lungo e senza ripetere la risposta sbagliata.]")
    return (f"\n\n[Nota automatica, l'utente non la vede: la risposta di prima non era quella che voleva. Aveva chiesto «{precedente[:200]}» e ora precisa "
            f"«{c['detta'][:200]}»: metti insieme le due frasi e fai quello che voleva davvero, in un altro modo.]")


def ripetuta(testo: str, precedente: str, quando: float) -> bool:
    """La stessa richiesta detta di nuovo dopo poco: di solito la prima volta non era andata."""
    a, b = piana(testo), piana(precedente)
    return bool(a and b) and len(a.split()) >= 4 and 0 < time.time() - (quando or 0) < 180 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.82


NOTA_RIPETUTA = ("\n\n[Nota automatica, l'utente non la vede: ha appena ripetuto la stessa richiesta, quindi la risposta di prima non gli è bastata (o non è successo "
                 "niente). Non dire le stesse parole: controlla se è andata a buon fine e, se no, prova con un altro strumento o dimmi cosa manca.]")


# --- I modi di dire dell'utente -----------------------------------------------------------------------------------------------
_VIRG = r"[«\"“'‘]?"
_VIRG2 = r"[»\"”'’]?"
_INSEGNA = re.compile(
    rf"^\W*(?:morgana\W+)?(?:(?:ricordati|ricorda|impara|sappi|tieni a mente)\s+che\s+)?(?:(?:quando|se|ogni volta che)\s+(?:io\s+)?(?:ti\s+)?(?:dico|scrivo|chiedo|parlo di|nomino)|per|con)\s+"
    rf"{_VIRG}(?P<x>.{{2,60}}?){_VIRG2}\s*,?\s+(?:io\s+)?(?:intendo(?:\s+dire)?|voglio dire|vuol dire|significa|sto parlando di|mi riferisco a|devi (?:capire|intendere))\s+(?:di\s+)?"
    rf"{_VIRG}(?P<y>.{{2,200}}?){_VIRG2}\W*$", re.I | re.S)
_ELENCO = re.compile(r"(quali|che|dimmi i|elenca i|mostrami i) (miei )?modi di dire( miei)?( (conosci|sai|hai imparato|ti ho insegnato))?|(che|quali) (parole|espressioni) (mie )?ti ho insegnato")
_DIMENTICA = re.compile(rf"^\W*(?:morgana\W+)?(?:dimentica|togli|cancella)\s+(?:il modo di dire|l'espressione|la parola)\s+{_VIRG}(?P<x>.+?){_VIRG2}\W*$", re.I)


def modi() -> list[dict]:
    try:
        d = json.loads(MODI.read_text(encoding="utf-8"))
        return [m for m in d if isinstance(m, dict) and m.get("frase") and m.get("vuol_dire")] if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def _salva(elenco: list[dict]):
    MODI.parent.mkdir(parents=True, exist_ok=True)
    nuovo = MODI.with_suffix(".nuovo")
    nuovo.write_text(json.dumps(elenco[-MASSIMI_MODI:], ensure_ascii=False, indent=1), encoding="utf-8", newline="")
    nuovo.replace(MODI)


def insegna(frase: str, vuol_dire: str) -> str:
    """Un modo di dire nuovo. La frase da dire all'utente."""
    from . import pronuncia, riservato

    frase, vuol_dire = frase.strip(" «»\"'“”.,;:"), " ".join(vuol_dire.split()).strip(" «»\"“”.,;:")
    if riservato.contiene_segreti(vuol_dire) or riservato.contiene_segreti(frase):
        return "Questo non lo tengo: c'è dentro una password o una chiave."
    if len(frase.split()) == 1 and len(vuol_dire.split()) <= 2 and _somiglia(frase, vuol_dire) >= 0.6 and len(piana(frase)) >= 3:
        # una parola sentita male, non un modo di dire: si corregge già in ascolto
        esito = pronuncia.impara_ascolto(frase, vuol_dire)
        return f"D'accordo: quando sento «{frase}» capisco «{vuol_dire}»." if esito.startswith("Fatto") else esito.removeprefix("NON FATTO: ").capitalize()
    altri = [m for m in modi() if piana(m["frase"]) != piana(frase)]
    _salva(altri + [{"frase": frase, "vuol_dire": vuol_dire, "creato": round(time.time())}])
    log.info("Modo di dire imparato (%d in tutto)", len(altri) + 1)
    return f"Imparato: quando dici «{frase}» intendi «{vuol_dire}»."


def dimentica_modo(frase: str) -> bool:
    tutti = modi()
    restano = [x for x in tutti if piana(x["frase"]) != piana(frase)]
    if len(restano) == len(tutti):
        return False
    _salva(restano)
    return True


def comando(testo: str) -> str | None:
    """Le frasi con cui l'utente insegna, chiede o toglie i suoi modi di dire: la risposta, o None se la frase parla d'altro."""
    testo = " ".join((testo or "").split())
    m = _INSEGNA.match(testo) if len(testo) < 330 and "?" not in testo else None
    if m and not re.match(r"(?:quest|quell|favore|me\b|te\b)", m["x"], re.I):
        return insegna(m["x"], m["y"])
    m = _DIMENTICA.match(testo)
    if m:
        return (f"Dimenticato: «{m['x']}» torna una frase normale." if dimentica_modo(m["x"])
                else f"«{m['x']}» non è tra i modi di dire che mi hai insegnato.")
    if _ELENCO.fullmatch(piana(testo)):
        tutti = modi()
        if not tutti:
            return "Ancora nessuno. Insegnamene uno così: «quando dico la solita intendo la mia playlist preferita»."
        return "Quelli che mi hai insegnato: " + "; ".join(f"«{x['frase']}» = {x['vuol_dire']}" for x in tutti[-12:]) + "."
    return None


def espandi(testo: str) -> tuple[str, str]:
    """(la frase con i modi di dire tradotti, nota per il cervello). Se non ce ne sono, la frase com'è."""
    tutti, detta = modi(), piana(testo)
    if not tutti or not detta:
        return testo, ""
    senza_nome = re.sub(r"^(?:ehi |ok |senti )*(?:morgana )?|( morgana| per favore| grazie)+$", "", detta).strip()
    for m in sorted(tutti, key=lambda x: len(x["frase"]), reverse=True):
        frase = piana(m["frase"])
        if senza_nome == frase:
            return m["vuol_dire"], f"\n\n[Nota automatica, l'utente non la vede: ha detto «{m['frase']}», che per lui vuol dire «{m['vuol_dire']}».]"
        if re.search(rf"\b{re.escape(frase)}\b", detta):
            nota = f"\n\n[Nota automatica, l'utente non la vede: per lui «{m['frase']}» vuol dire «{m['vuol_dire']}».]"
            return (testo if _VERBO.match(m["vuol_dire"]) else _metti_al_posto(testo, m["frase"], m["vuol_dire"])), nota
    return testo, ""
