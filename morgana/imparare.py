"""Imparare subito: quello che Morgana si tiene nel momento in cui l'utente glielo fa capire, senza aspettare la riflessione.

- Una regola detta in chiaro («d'ora in poi…», «la prossima volta…», «non farlo più») vale dalla frase dopo.
- Una correzione («intendevo Grok») insegna due cose: la parola sentita male (corretta già in ascolto la volta dopo) e, se
  c'è, una regola generale scritta da un cervello piccolo in sottofondo.
- A ogni domanda si ripescano i ricordi e le lezioni che c'entrano, anche quelli vecchi che nel profilo non ci stanno più.
- Ogni tanto le lezioni si ripassano: i doppioni si uniscono, quelle superate si mettono da parte (si possono riprendere)."""
import asyncio
import difflib
import json
import logging
import re
import time

from . import capire, config, llm, memoria

log = logging.getLogger("morgana.imparare")
AL_GIORNO = 12           # regole ricavate dalle correzioni, al massimo: ognuna costa una domanda a un cervello
RIPASSO_OGNI = 6 * 86400
_compiti: set = set()

# --- Le regole dette in chiaro -------------------------------------------------------------------------------------------------
_REGOLA = re.compile(
    r"\b(d['’ ]?ora in (poi|avanti)|da (ora|adesso|oggi) in (poi|avanti)|la prossima volta|le prossime volte|(ogni|tutte le) volt[ae] che|"
    r"non (lo |la |mi |ti |ci )*(\w+ ){1,5}(mai )?pi[uù]\b|non .{2,40} mai pi[uù]|(ricordati|impara|tieni a mente|tieni presente|sappi) (sempre )?(che|di)\b|"
    r"(devi|dovresti) sempre|non devi mai|preferisco (sempre |di solito )?(che|se|quando)|di solito (voglio|preferisco|mi piace))", re.I)
# non sono regole: promemoria, automazioni, permessi e impostazioni hanno già il loro posto
_NON_REGOLA = re.compile(
    r"\?\s*$|\b(ricordati|ricordami) di (?!non\b)|\b(alle|tra) \d|\bnon (ce la faccio|posso|riesco|so|ne posso|voglio|c'[eè]|ho|sono|sto|mi (va|ricordo|serve)) .{0,20}pi[uù]\b|"
    r"\b(luc[ei]|tapparell|serrand|termostat|riscaldament|cancello|password|pin|codice)\b|quando (arrivo|esco|torno|apro|chiudo|si (apre|chiude))|"
    r"\b(la voce|non disturb|chiamarmi|chiamami)\b", re.I)


def regola_detta(testo: str) -> str:
    """La regola che l'utente ha appena dato, pronta da tenere; "" se la frase non ne contiene una."""
    from . import riservato

    t = " ".join((testo or "").split())
    if not 4 <= len(t.split()) <= 45 or not _REGOLA.search(t) or _NON_REGOLA.search(t) or riservato.contiene_segreti(t):
        return ""
    t = re.sub(r"^\W*(?:(?:no|ok|ehi|senti|allora|morgana|per favore)\W+)+", "", t, flags=re.I).strip(" .!")
    return f"{config.NOME_UTENTE} ha detto: «{t[:240]}»"


def dalla_frase(testo: str) -> bool:
    """Se la frase dà una regola la tiene subito. True se l'ha imparata adesso."""
    regola = regola_detta(testo)
    if not regola or not memoria.aggiungi_lezione(regola):
        return False
    log.info("Regola detta in chiaro: me la tengo")
    return True


# --- Le correzioni ------------------------------------------------------------------------------------------------------------
_DA_CORREZIONE = """Morgana, un'assistente, ha capito male una richiesta e l'utente l'ha corretta. Se da questo si ricava una regola che servirà anche altre volte
(come interpretare un modo di chiedere, cosa preferisce, quale programma o strumento usare), scrivila: una frase sola, massimo 25 parole, in italiano,
all'imperativo, senza citare questa volta in particolare. Se è un caso isolato, una parola sentita male, o non sei sicuro, rispondi solo NIENTE."""


def _conto() -> dict:
    try:
        d = json.loads(memoria.leggi("correzioni_imparate") or "{}")
    except ValueError:
        d = {}
    oggi = time.strftime("%Y-%m-%d")
    return d if isinstance(d, dict) and d.get("giorno") == oggi else {"giorno": oggi, "quante": 0}


def _parola_di_tutti(parola: str, corretta_da: str) -> bool:
    """La parola «sbagliata» l'utente la usa davvero (l'ha detta anche in altre richieste)? Allora non si può cambiare sempre."""
    p = capire.piana(parola)
    return len(p) < 4 or p.isdigit() or memoria.detta_altrove(parola, corretta_da)


async def da_correzione(c: dict, precedente: str, risposta: str, testo: str):
    """In sottofondo, dopo che la richiesta è stata rifatta giusta."""
    try:
        if c.get("sentito") and c.get("giusto") and len(c["sentito"].split()) == 1 and len(c["giusto"].split()) <= 2:
            if capire._somiglia(c["sentito"], c["giusto"]) >= 0.56 and not await asyncio.to_thread(_parola_di_tutti, c["sentito"], precedente):
                from . import pronuncia

                esito = pronuncia.impara_ascolto(c["sentito"], c["giusto"])
                log.info("Parola sentita male: %s", "imparata" if esito.startswith("Fatto") else "non tenuta")
            return  # era solo una parola: nessuna regola generale da cavarne
        if re.fullmatch(rf"{capire._ORA}|{capire._GIORNO}", c.get("detta") or "", re.I):
            return
        conto = _conto()
        if conto["quante"] >= AL_GIORNO:
            return
        conto["quante"] += 1
        memoria.imposta("correzioni_imparate", json.dumps(conto))
        from . import riservato

        msg, _ = await llm.chat([{"role": "system", "content": _DA_CORREZIONE}, {"role": "user", "content": riservato.nascondi(
            f"Richiesta: {precedente[:400]}\nCosa aveva fatto o risposto: {risposta[:400]}\nCorrezione dell'utente: {testo[:300]}")}],
            max_token=300, temperatura=0.2, preferisci="groq2,groq3,gemini4", locale=False)
        regola = re.sub(r"<think>.*?</think>", "", msg.content or "", flags=re.S).strip().strip('"«»').split("\n")[0].strip()
        if _buona(regola) and memoria.aggiungi_lezione(regola[:220]):
            log.info("Regola imparata da una correzione: %s", regola[:160])
    except llm.NessunCervello:
        pass
    except Exception as e:  # noqa: BLE001 - imparare è un di più: la risposta è già partita
        log.warning("Correzione non elaborata: %s", e)


def _buona(regola: str) -> bool:
    from . import riservato

    return (4 <= len(regola.split()) <= 34 and not re.match(r"\W*niente\b", regola, re.I) and not riservato.contiene_segreti(regola)
            and not re.search(r"\b(oggi|ieri|domani|stasera|questa volta|in questo caso)\b", regola, re.I))


def in_sottofondo(compito):
    t = asyncio.get_running_loop().create_task(compito)
    _compiti.add(t)
    t.add_done_callback(_compiti.discard)


# --- I ricordi che c'entrano ----------------------------------------------------------------------------------------------------
_VUOTE = set("""alla alle allo agli anche ancora adesso avere bene cosa come dalla dalle della delle dello degli dopo dove essere fare farlo fatto favore
grazie hanno mettere metti molto morgana nella nelle nello negli oggi ogni ora perche piu poco prima puoi quale quali quando quanto quella quelle quelli quello questa
queste questi questo sempre senza sono sono stai state stato sulla sulle tutto tutta tutti utente vuole vorrei voglio dimmi fammi utente assistente preferisce apprezza
deve devono mentre invece chiede quindi tipo solo""".split())


def _radici(testo: str) -> set[str]:
    return {p[:5] for p in capire.piana(testo).split() if len(p) > 3 and p not in _VUOTE and not p.isdigit()}


def ricordi_utili(testo: str, gia_detti: str = "", quanti: int = 5) -> list[str]:
    """I fatti e le lezioni (anche vecchi) che parlano della richiesta e che nel prompt non ci sono già."""
    cercate = _radici(testo)
    if not cercate:
        return []
    presenti, gia = [_radici(r) for r in gia_detti.splitlines() if r.strip()], capire.piana(gia_detti)
    trovati = []
    for riga in memoria.tutto_quello_che_so():
        radici = _radici(riga["testo"])
        comuni = cercate & radici
        if not comuni or capire.piana(riga["testo"]) in gia or any(p and len(radici & p) / max(1, len(radici)) >= 0.75 for p in presenti):
            continue
        trovati.append((len(comuni) / (len(cercate) ** 0.5 * len(radici) ** 0.3), riga["creato"] or 0, riga["testo"]))
    trovati.sort(reverse=True)
    return [t for voto, _, t in trovati if voto >= 0.3][:quanti]


# --- Il ripasso -------------------------------------------------------------------------------------------------------------------
_RIPASSO = """Queste sono le regole che un'assistente ha imparato sul suo utente, dalla più vecchia alla più nuova. Alcune possono essere doppie, contraddette da una più
nuova, o legate a una prova del momento (una voce, un programma che non c'è più). Trova SOLO quelle da mettere da parte. Una regola ancora utile resta, anche se vecchia:
nel dubbio lasciala. Rispondi solo con JSON: {"via": [{"n": numero, "perche": "doppione di 3 | superata da 7 | non vale più"}]} (lista vuota se vanno tutte bene)."""


def _programma_sparito(lezione: str) -> str:
    """La lezione dice di usare un programma che su questo computer non c'è più? Il suo nome, "" se no."""
    m = re.search(r"\b(?:apr(?:ire|a|i)|usa(?:re)?|avvia(?:re)?)\s+((?:[A-Z][\w+.-]*\s?){1,3})", lezione)
    if not m:
        return ""
    from . import computer

    nome = m.group(1).strip()
    if re.fullmatch(r"(YouTube|Google|Gmail|WhatsApp|Netflix|Instagram|Facebook|Twitch|Morgana|Internet|Windows|Spotify Web).*", nome):
        return ""
    try:
        elenco = computer.elenco_app()
        return nome if elenco and not computer.trova_app(nome) else ""
    except Exception:  # noqa: BLE001
        return ""


async def ripassa(forza: bool = False) -> int:
    """Quante lezioni ha messo da parte."""
    if not forza and time.time() - float(memoria.leggi("lezioni_ripassate") or 0) < RIPASSO_OGNI:
        return 0
    righe = memoria.righe_lezioni()
    via: dict[int, str] = {}
    for r in righe:
        sparito = await asyncio.to_thread(_programma_sparito, r["testo"])
        if sparito:
            via[r["id"]] = f"parla di {sparito}, che su questo computer non c'è più"
    restano = [r for r in righe if r["id"] not in via]
    if len(restano) >= 6:
        try:
            msg, _ = await llm.chat([{"role": "system", "content": _RIPASSO}, {"role": "user", "content": "\n".join(
                f"{i}. {r['testo'][:240]}" for i, r in enumerate(restano, 1))}], max_token=900, temperatura=0.1, preferisci="gemini4,openrouter,groq", locale=False)
            trovato = re.search(r"\{.*\}", re.sub(r"<think>.*?</think>", "", msg.content or "", flags=re.S), re.S)
            dette = json.loads(trovato.group(0)).get("via", []) if trovato else []
            for d in dette[:max(1, len(restano) // 3)]:  # mai più di un terzo per volta
                n = d.get("n") if isinstance(d, dict) else None
                if isinstance(n, int) and 1 <= n <= len(restano):
                    via[restano[n - 1]["id"]] = str(d.get("perche") or "superata")[:120]
        except (llm.NessunCervello, ValueError, AttributeError):
            if not via:
                return 0  # si riprova più tardi, senza segnare il ripasso
    memoria.imposta("lezioni_ripassate", str(time.time()))
    if via:
        memoria.archivia_lezioni(via)
        log.info("Lezioni ripassate: %d messe da parte su %d", len(via), len(righe))
    return len(via)


def simili(a: str, b: str) -> bool:
    """Due regole che dicono la stessa cosa, anche con altre parole."""
    ra, rb = _radici(a), _radici(b)
    if not ra or not rb:
        return capire.piana(a) == capire.piana(b)
    if len(ra & rb) / len(ra | rb) >= 0.62 and min(len(ra), len(rb)) >= 3:
        return True
    return difflib.SequenceMatcher(None, capire.piana(a), capire.piana(b)).ratio() >= 0.86
