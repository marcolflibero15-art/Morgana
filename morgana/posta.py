"""Le email: di che tipo sono, quali contano e quali no.

Ogni email (chi la manda, l'indirizzo se si vede, l'oggetto, l'anteprima) prende un punteggio dai segnali che ha:
- in su: una persona vera, una risposta a una tua conversazione, sicurezza dell'account e codici, soldi (pagamenti,
  addebiti, bollette, scadenze), studio, lavoro, enti pubblici, una consegna che arriva oggi o non riuscita;
- in giù: pubblicità, newsletter, social, la scheda Promozioni/Social di Gmail.
Da 2 in su è importante, da -2 in giù non importante, in mezzo normale (un ordine confermato, una spedizione partita,
la notifica di un servizio). Un segnale solo non decide da solo quando ce n'è uno contrario: una bolletta che dice
«scopri come pagare» resta importante.
Ogni email ha anche un gruppo: private, lavoro e studio, soldi e scadenze, account e codici, uffici e salute, ordini e
consegne, avvisi e prenotazioni, inutili (pubblicità e social). Quelle che sembrano una truffa (truffe.py) stanno a parte: mai tra le
importanti, sempre con il perché.
Le email di siti per adulti, incontri o scommesse sono anche «riservate»: chi le manda non si dice mai.

Le regole dell'utente vengono prima di tutto: «le email di Amazon non sono importanti», «quelle di Luca sì», «quelle
dello Studio Verdi sono di lavoro» (per indirizzo, per dominio o per nome). La casella si legge dalla pagina di Gmail aperta nel Visore di Morgana (vedi
app.casella_visore): niente password. Con Gmail aperto lì, le nuove importanti si annunciano da sole.
"""
import asyncio
import json
import logging
import re
import time
import unicodedata

from . import memoria, truffe

log = logging.getLogger("morgana.posta")

# --- I segnali --------------------------------------------------------------------------------------------------------
# caselle delle persone (non delle aziende): chi scrive da qui di solito è una persona vera
CASELLE_PERSONALI = re.compile(
    r"@(gmail|googlemail|libero|hotmail|outlook|live|msn|icloud|me|yahoo|ymail|virgilio|tiscali|alice|tim|"
    r"fastwebnet|email|inwind|iol|gmx|proton|protonmail|tutanota|katamail|teletu)\.[a-z.]+$", re.I)
# chi scrive in automatico (noreply, newsletter, notifiche…)
AUTOMATICO = re.compile(
    r"^(no[-_.]?reply|do[-_.]?not[-_.]?reply|donotreply|notifi\w*|notify|newsletter|news|info|marketing|promo\w*|"
    r"offer\w*|deals?|mailer(-daemon)?|bounce\w*|updates?|team|hello|ciao|store|shop|accounts?|alerts?|avvisi|"
    r"comunicazion\w*|service|servizio\w*|support|assistenza|helpdesk|help|security|sicurezza|billing|"
    r"fatturazione|orders?|ordini|shipping|spedizion\w*)[^@]*@", re.I)
RISERVATE = re.compile(
    r"porn|xxx|\bsex|onlyfans|fansly|chaturbate|stripchat|livejasmin|bongacams|cam4|myfreecams|escort|incontri|dating|"
    r"tinder|meetic|badoo|bumble|grindr|happn|lovoo|casin[oò]|scommess|\bslot\b|poker|bet365|betflag|snai|sisal|"
    r"eurobet|lottomatica|goldbet|starcasino|starvegas|leovegas|pokerstars|william ?hill", re.I)
SICUREZZA = re.compile(
    r"codice (di )?(verifica|accesso|sicurezza|conferma|autorizzazione|otp)|verification code|security code|"
    r"login code|\botp\b|one[- ]time (code|password|passcode)|il tuo codice (è|di accesso|steam|google|\d)|"
    r"your code is|avviso (critico )?di sicurezza|security alert|nuovo accesso|new sign[- ]?in|"
    r"accesso (sospetto|bloccato|da un nuovo|al tuo account|non (autorizzat|riconosciut)o)|tentativo di accesso|"
    r"attivit[aà] (insolita|sospetta)|(unusual|suspicious) (activity|sign)|"
    r"password (modificata|cambiata|reimpostata)|reimposta(re)? (la )?(tua )?password|reset (your )?password|"
    r"verifica (il tuo|la tua) (account|email|indirizzo|identit)|conferma (il tuo|la tua) (indirizzo|email|account)|"
    r"autenticazione a due|\b2fa\b|account (bloccato|sospeso|compromesso|disattivato)|steam guard", re.I)
PUBBLICITA_FORTE = re.compile(
    r"newsletter|unsubscribe|annulla(re)? (l'|l |la )?iscrizione|disiscriv|\d+ ?% ?(di )?(sconto|off)|"
    r"sconto (del|fino|extra|esclusivo)|\bsconti\b|codice (sconto|promo)|coupon|black friday|cyber monday|\bsaldi\b|"
    r"in saldo|(è|sono) in offerta|offerta (speciale|limitata|esclusiva|lampo|imperdibile|a tempo)|offerte (lampo|del|"
    r"di|speciali|esclusive)|\bpromo\b|promozion|spedizione gratuita|free shipping|nuova collezione|limited time|"
    r"\bdeal(s)?\b|prezz[oi] (speciale|speciali|ribassat|scontat)|(offerta|sconto|coupon|bonus) scad|"
    r"bonus (di )?benvenuto", re.I)
PUBBLICITA_DEBOLE = re.compile(
    r"scopri (le|i|la|il|tutte|tutti|di più|come|cosa|subito)|non perdere|imperdibil|in regalo|\bgratis\b|"
    r"solo per (te|oggi)|ultim[ei] (ore|giorni|pezzi)|nuovi arrivi|wishlist|lista dei desideri|ti aspettiamo|"
    r"torna a trovarci|approfitta|acquista ora|compra ora|ti consigliamo|potrebbe piacerti|novità della settimana|"
    r"webinar|evento online", re.I)
SOLDI = re.compile(
    r"bonifico|pagamento (non )?(è )?(stato )?(ricevuto|riuscito|andato a buon fine|rifiutato|in sospeso|scadut|"
    r"in attesa|da effettuare|fallito)|(aggiorna|cambia) (il )?metodo di pagamento|"
    r"payment (failed|declined|received)|addebit|bollett|scadenz|\bscad(e|ono|rà|ranno|uto|uta)\b|estratto conto|"
    r"rimborso|refund|"
    r"hai ricevuto (denaro|un pagamento|soldi|\d)|you'?ve received|abbonamento (scaduto|in scadenza|sospeso|rinnovato)|"
    r"carta (scaduta|in scadenza|bloccata|rifiutata)|saldo insufficiente|insufficient funds|credito (residuo|"
    r"insufficiente|esaurito)|\bmulta\b|sanzion|\bf24\b|\bimu\b|\btari\b|avviso di pagamento|pagopa|sollecito|"
    r"insolut|movimento (sul|in) conto|accredit", re.I)
STUDIO_LAVORO = re.compile(
    r"universit|\besam[ei]\b|appello|lezion[ei]|\btesi\b|laurea|immatricolaz|borsa di studio|tirocinio|\bstage\b|"
    r"colloquio|candidatur|offerta di lavoro|busta paga|cedolino|riunione|meeting|appuntamento|"
    r"prenotazione (confermata|effettuata|annullata|modificata)|promemoria (appuntamento|visita)|visita medica|"
    r"referto|ricetta medica|vaccin|convocazion|udienza|raccomandata|notifica (atto|di atto)|iscrizione (confermata|"
    r"all'esame|al corso)", re.I)
ENTI = re.compile(r"@([a-z0-9-]+\.)*(edu|gov|gov\.it|pec\.it|legalmail\.it|postacert\.[a-z.]+|inps\.it|"
                  r"agenziaentrate\.it|istruzione\.it|uni[a-z]*\.it|polimi\.it|sns\.it|comune\.[a-z.]+|"
                  r"regione\.[a-z.]+|asl[a-z0-9]*\.it|scuola[a-z.]*)$", re.I)
CONSEGNA = re.compile(r"in consegna|consegna (prevista|domani)|consegnat|spedit|il tuo (pacco|ordine)|"
                      r"your (package|order)|tracking|corriere|delivered|shipped|in arrivo", re.I)
CONSEGNA_URGENTE = re.compile(r"(in consegna|consegna) oggi|out for delivery|consegna (non riuscita|fallita|mancata)|"
                              r"mancata consegna|da ritirare|ritira (il|entro)|giacenza", re.I)
ACQUISTI = re.compile(r"ordine (confermato|ricevuto|n\.?|#)|conferma (d'|dell')ordine|order confirm|ricevuta|"
                      r"receipt|fattura", re.I)
SOCIAL = re.compile(r"youtube|instagram|facebook|facebookmail|\bmeta\b|tiktok|twitter|\bx\.com|linkedin|reddit|"
                    r"pinterest|twitch|discord|snapchat|threads|quora|medium\.com|tumblr|vinted|bereal|telegram", re.I)
RISPOSTA = re.compile(r"^\s*(re|r|fwd?|i|inoltro|rif)\s*:", re.I)
PAROLE_AZIENDA = re.compile(r"\b(team|store|shop|srl|s\.?p\.?a|spa|support|assistenza|servizio|clienti|info|news|"
                            r"notizie|offerte|official|ufficiale|app|group|gruppo|italia|italy|club|community|"
                            r"google|amazon|apple|microsoft|steam|paypal|ebay|netflix|spotify|mobile|digest|daily|"
                            r"weekly|energia|energy|bank|banca|games|comics|magazine|delivery|express|airlines?|"
                            r"travel|tickets?|music|academy|school|universit[yà]|edizioni|editore|media|tv|"
                            r"radio)\b|\.\w{2,3}\b|\d", re.I)
PERSONA = re.compile(r"[A-ZÀ-Ý][a-zà-ÿ'’]+( [A-ZÀ-Ý][a-zà-ÿ'’]+){1,2}")
SCHEDE_MINORI = re.compile(r"promozion|promotion|social|forum", re.I)
# una persona che scrive per lavoro: il titolo davanti al nome, o le parole di cui parla
TITOLI = re.compile(r"^(arch|ing|geom|dott|dott\.ssa|dr|avv|prof|prof\.ssa|rag|notaio|studio)\b\.?\s*", re.I)
NON_PERSONA = re.compile(r"\b(amministrazione|condominio|segreteria|ufficio|direzione|redazione|staff|comune|agenzia|studio|clinica|"
                         r"farmacia|centro|associazione|palestra|hotel|ristorante|negozio)\b", re.I)
UFFICI = re.compile(r"@([a-z0-9-]+\.)*(gov|gov\.it|inps\.it|agenziaentrate\.it|comune\.[a-z.]+|regione\.[a-z.]+|asl[a-z0-9]*\.it|ausl[a-z0-9.-]*\.it|"
                    r"[a-z-]*ospedal[a-z-]*\.it)$", re.I)
SALUTE_ATTI = re.compile(r"visita (medica|specialistica|di controllo)|refert[oi]|ricetta medica|vaccin|ambulatori|ospedale|clinica|dentist|esami del sangue|"
                         r"fascicolo sanitario|raccomandata|notifica (atto|di atto)|udienza|carta d.identit|passaporto|patente", re.I)
LAVORO = re.compile(r"riunion|appello|laurea|immatricolaz|borsa di studio|tirocinio|\bstage\b|offerta di lavoro|cedolino|\bcors[oi]\b|scuola|\bclient[ei]\b|fattur|preventiv|contratt|\bufficio\b|\bcolleg(a|hi|he)\b|\bturn[oi]\b|cantier|sopralluog|"
                    r"progett|capitolato|appalto|\bpratica\b|\besam[ei]\b|lezion|\btesi\b|professor|\bprof\b|universit|colloquio|candidatur|"
                    r"curriculum|busta paga|meeting|verbale|relazione|presentazione|scaletta", re.I)

LIVELLI = ("importante", "normale", "non_importante")
GENERI_DETTI = {"pubblicità": "pubblicità", "social": "social", "aggiornamento": "avvisi automatici",
                "acquisti": "acquisti", "consegna": "consegne", "riservata": "riservate", "sospetta": "sospette"}
# i gruppi, nell'ordine in cui si dicono: (nome, icona per la scheda)
GRUPPI = {"account": ("account e codici", "🔐"), "soldi": ("soldi e scadenze", "💶"), "lavoro": ("lavoro e studio", "💼"),
          "privata": ("private", "👤"), "uffici": ("uffici e salute", "🏛️"), "consegne": ("ordini e consegne", "📦"),
          "avvisi": ("avvisi e prenotazioni", "🔔"),
          "inutile": ("inutili", "🗑️"), "sospetta": ("sospette", "⚠️"), "riservata": ("riservate", "🔒")}
GRUPPI_SCELTI = ("privata", "lavoro", "soldi", "account", "uffici", "consegne", "avvisi")  # quelli che può insegnare l'utente


# --- Le regole dell'utente --------------------------------------------------------------------------------------------
def regole() -> dict[str, str]:
    """Indirizzo, «@dominio» o pezzo di nome → importante / non_importante."""
    try:
        r = json.loads(memoria.leggi("posta_regole") or "{}")
    except ValueError:
        r = {}
    return {k: v for k, v in r.items() if v in ("importante", "non_importante")}


def _regola_per(email: dict, r: dict[str, str]) -> str | None:
    indirizzo = (email.get("indirizzo") or "").lower()
    nome = (email.get("mittente") or "").lower()
    if indirizzo and indirizzo in r:
        return r[indirizzo]
    dominio = indirizzo.partition("@")[2]
    for k, v in r.items():
        if k.startswith("@") and dominio and (dominio == k[1:] or dominio.endswith("." + k[1:])):
            return v
    pezzi = sorted((k for k in r if "@" not in k and len(k) >= 3), key=len, reverse=True)  # il più preciso vince
    for k in pezzi:
        if k in nome or (dominio and k in dominio):
            return r[k]
    return None


def gruppi_tuoi() -> dict[str, str]:
    """Indirizzo, «@dominio» o pezzo di nome → gruppo («le email dello Studio Verdi sono di lavoro»)."""
    try:
        r = json.loads(memoria.leggi("posta_gruppi") or "{}")
    except ValueError:
        r = {}
    return {k: v for k, v in r.items() if v in GRUPPI_SCELTI} if isinstance(r, dict) else {}


def contatti_noti() -> set[str]:
    """Le persone con cui l'utente si scrive (chi gli manda messaggi): una loro email è importante."""
    try:
        elenco = json.loads(memoria.leggi("arrivi") or "[]")
    except ValueError:
        elenco = []
    return {a["mittente"].strip().lower() for a in elenco
            if a.get("tipo") != "email" and PERSONA.fullmatch((a.get("mittente") or "").strip())}


# --- Il giudizio ------------------------------------------------------------------------------------------------------
SCHEDE_GMAIL = {"promotions": "Promozioni", "social": "Social", "forums": "Forum", "updates": "Aggiornamenti"}


def separa(da: str) -> tuple[str, str]:
    """«Mario Rossi <mario@x.it>» → («Mario Rossi», «mario@x.it»); solo l'indirizzo → (indirizzo, indirizzo)."""
    m = re.match(r'\s*"?([^"<]*?)"?\s*<([^>]+)>', da or "")
    if m:
        return (m.group(1).strip() or m.group(2).strip()), m.group(2).strip().lower()
    da = (da or "").strip()
    return da, (da.lower() if "@" in da else "")


def _senza_accenti(testo: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", (testo or "").lower()) if not unicodedata.combining(c))


def persona_in_azienda(nome: str, indirizzo: str) -> bool:
    """Una persona che scrive dalla casella di un'azienda o di uno studio (giulia.verdi@studioverdi.it): il suo nome è
    anche nell'indirizzo. «Offerte Verdi <info@…>» no."""
    nome = TITOLI.sub("", (nome or "").strip())
    if not PERSONA.fullmatch(nome) or PAROLE_AZIENDA.search(nome) or NON_PERSONA.search(nome):
        return False
    locale = _senza_accenti(indirizzo.partition("@")[0])
    return any(len(p) >= 3 and p in locale for p in re.split(r"[ '’]", _senza_accenti(nome)))


def _gruppo(segnali: list[tuple[int, str]], livello: str, testo: str, nome: str, indirizzo: str) -> str:
    if livello == "non_importante":
        return "inutile"
    generi = {g for p, g in segnali if p > 0}
    in_azienda = bool(indirizzo) and not CASELLE_PERSONALI.search(indirizzo)
    uffici = in_azienda and (UFFICI.search(indirizzo) or SALUTE_ATTI.search(f"{nome} {testo}"))
    if generi & {"persona", "risposta"} and not uffici:
        return "lavoro" if in_azienda or TITOLI.match(nome) or LAVORO.search(testo) else "privata"
    if "sicurezza" in generi:
        return "account"
    if "soldi" in generi:
        return "soldi"
    if uffici or (not indirizzo and SALUTE_ATTI.search(testo)):
        return "uffici"
    if "studio e lavoro" in generi and (ENTI.search(indirizzo) or LAVORO.search(f"{nome} {testo}")):
        return "lavoro"
    if "consegna" in generi:
        return "consegne"
    return "consegne" if CONSEGNA.search(testo) or ACQUISTI.search(testo) else "avvisi"


def classifica(email: dict, r: dict[str, str] | None = None, noti: set[str] | None = None,
               tuoi: dict[str, str] | None = None) -> dict:
    """{"livello", "genere", "gruppo", "riservata", "punti"} (e "sospetta": il perché, se sembra una truffa) per un'email
    {"mittente", "indirizzo", "oggetto", "anteprima", "scheda"}. Accetta anche quello che dà la posta di Gmail
    (posta_gmail): «da» = «Nome <indirizzo>», «categoria», «stella», «importante» (il segno di Gmail), «newsletter» (si
    può disiscrivere). `r`, `noti` e `tuoi`: regole, contatti e gruppi già letti (per tante email di fila)."""
    r = regole() if r is None else r
    noti = contatti_noti() if noti is None else noti
    tuoi = gruppi_tuoi() if tuoi is None else tuoi
    nome = (email.get("mittente") or "").strip()
    indirizzo = (email.get("indirizzo") or "").strip().lower()
    if email.get("da") and not (nome or indirizzo):
        nome, indirizzo = separa(email["da"])
    if not email.get("scheda") and email.get("categoria") in SCHEDE_GMAIL:
        email = {**email, "scheda": SCHEDE_GMAIL[email["categoria"]]}
    oggetto = (email.get("oggetto") or "").strip()
    testo = f"{oggetto} {email.get('anteprima') or ''}"
    chi = f"{nome} {indirizzo}"
    automatico = bool(indirizzo and AUTOMATICO.search(indirizzo))
    riservata = bool(RISERVATE.search(chi) or re.search(r"porn|xxx|onlyfans|escort|incontri piccanti", testo, re.I))

    chi_e = {"mittente": nome, "indirizzo": indirizzo}
    mio_gruppo = _regola_per(chi_e, tuoi)
    # una truffa si può chiamare come vuole: della regola per nome non ci si fida, di quella per indirizzo sì
    fidato = nome.lower() in noti or bool(_regola_per({"indirizzo": indirizzo}, {k: v for k, v in {**tuoi, **r}.items() if "@" in k}))
    perche = "" if riservata else truffe.email(nome, indirizzo, testo, fidato)
    if perche:
        return {"livello": "non_importante", "genere": "sospetta", "gruppo": "sospetta", "riservata": False, "punti": -9,
                "sospetta": perche}

    segnali: list[tuple[int, str]] = []
    if email.get("stella"):
        segnali.append((3, "con la stella"))
    if email.get("importante") is True:  # il segno di Gmail: aiuta, ma lo mette anche a molte pubblicità
        segnali.append((1, "segnata da Gmail"))
    if email.get("newsletter") is True:  # si può disiscrivere: spesso pubblicità, ma lo hanno anche banche e bollette
        segnali.append((-1, "newsletter"))
    if SICUREZZA.search(testo):
        segnali.append((4, "sicurezza"))  # codici e accessi: prima di tutto (anche se arrivano da un social)
    if SOLDI.search(testo):
        segnali.append((3, "soldi"))
    if ENTI.search(indirizzo):
        segnali.append((3, "studio e lavoro"))
    if STUDIO_LAVORO.search(testo):
        segnali.append((2, "studio e lavoro"))
    if CONSEGNA_URGENTE.search(testo):
        segnali.append((2, "consegna"))
    if not automatico and not SOCIAL.search(chi):
        if nome.lower() in noti or (indirizzo and CASELLE_PERSONALI.search(indirizzo)):
            segnali.append((3, "persona"))
        elif indirizzo and persona_in_azienda(nome, indirizzo):
            segnali.append((2, "persona"))
        elif not indirizzo and PERSONA.fullmatch(nome) and not PAROLE_AZIENDA.search(nome):
            # dalle notifiche di Windows si vede solo il nome, e «Nome Cognome» può essere anche un marchio: conta
            # poco da solo (una risposta, un appuntamento… la fanno diventare importante)
            segnali.append((1, "persona"))
    if RISPOSTA.match(oggetto) and not automatico:
        segnali.append((2, "risposta"))
    if PUBBLICITA_FORTE.search(testo):
        segnali.append((-3, "pubblicità"))
    elif PUBBLICITA_DEBOLE.search(testo):
        segnali.append((-1, "pubblicità"))
    if SOCIAL.search(chi):
        segnali.append((-2, "social"))
    if SCHEDE_MINORI.search(email.get("scheda") or ""):
        segnali.append((-2, "pubblicità"))
    if automatico and re.match(r"(newsletter|news|marketing|promo|offer|deals?)", indirizzo):
        segnali.append((-2, "pubblicità"))
    elif re.search(r"@(.+\.)?(news|newsletter|marketing|promo|offerte|offers|mkt|mailing|mailer|eshop)\.", indirizzo):
        segnali.append((-1, "pubblicità"))  # spedita dal servizio che manda le pubblicità (news.negozio.it…)
    if mio_gruppo in ("privata", "lavoro"):  # l'ha detto lui di che tipo sono: contano
        segnali.append((3, "persona" if mio_gruppo == "privata" else "studio e lavoro"))

    scelta = _regola_per(chi_e, r)
    if scelta:
        gruppo = "riservata" if riservata else mio_gruppo or _gruppo(segnali, scelta, testo, nome, indirizzo)
        return {"livello": scelta, "genere": "regola tua", "gruppo": gruppo, "riservata": riservata, "punti": 0}
    if riservata:
        return {"livello": "non_importante", "genere": "riservata", "gruppo": "riservata", "riservata": True, "punti": -9}

    punti = sum(p for p, _ in segnali)
    if punti >= 2:
        livello = "importante"
        genere = max((s for s in segnali if s[0] > 0), key=lambda s: s[0])[1]
    elif punti <= -2:
        livello = "non_importante"
        genere = min((s for s in segnali if s[0] < 0), key=lambda s: s[0])[1]
    else:
        livello = "normale"
        genere = ("consegna" if CONSEGNA.search(testo) else "acquisti" if ACQUISTI.search(testo) else
                  next((g for p, g in sorted(segnali, key=lambda s: -abs(s[0]))), "aggiornamento"))
    gruppo = _gruppo(segnali, livello, testo, nome, indirizzo)
    return {"livello": livello, "genere": genere, "gruppo": mio_gruppo if mio_gruppo and gruppo != "inutile" else gruppo,
            "riservata": False, "punti": punti}


def giudica_arrivo(arrivo: dict) -> dict:
    """Un'email arrivata dalle notifiche (solo nome e oggetto) con il suo giudizio; già giudicata, resta com'è."""
    if arrivo.get("livello") in LIVELLI and arrivo.get("gruppo"):
        return arrivo
    giudizio = classifica({"mittente": arrivo.get("mittente"), "indirizzo": arrivo.get("indirizzo") or "",
                           "oggetto": arrivo.get("testo") or "", "anteprima": arrivo.get("anteprima") or ""})
    if arrivo.get("livello") in LIVELLI:  # giudicata prima che ci fossero i gruppi: resta importante o no com'era
        return {**giudizio, **arrivo}
    return {**arrivo, **giudizio}


# --- Le correzioni dell'utente ----------------------------------------------------------------------------------------
NUMERI = {"prima": 1, "seconda": 2, "terza": 3, "quarta": 4, "quinta": 5, "sesta": 6, "settima": 7, "ottava": 8,
          "nona": 9, "decima": 10}


def ultime() -> list[dict]:
    """Le email dell'ultimo resoconto, nell'ordine in cui sono state dette (per «la seconda non è importante»)."""
    try:
        return json.loads(memoria.leggi("posta_ultime") or "[]")
    except ValueError:
        return []


def _chiave_di(chi: str) -> tuple[str, str, str]:
    """(chiave della regola, nome da dire, errore): chi = numero nell'ultimo elenco, indirizzo, dominio o nome."""
    chi = re.sub(r"^(quell[aei]|le email|la email|l'email|email|mail) (di|da) ", "",
                 (chi or "").strip().strip("«»\"'.").lower()).strip()
    if not chi:
        return "", "", "Dimmi di chi sono le email (il nome, l'indirizzo o il numero nell'elenco che ti ho detto)."
    elenco = ultime()
    ultima = chi.split()[-1]
    n = int(chi) if chi.isdigit() else NUMERI.get(ultima) or (len(elenco) if ultima == "ultima" else 0)
    chiave, detto = chi, chi
    if n:
        if not 1 <= n <= len(elenco):
            return "", "", "Non trovo quell'email nell'ultimo elenco: dimmi chi la manda."
        e = elenco[n - 1]
        indirizzo = (e.get("indirizzo") or "").lower()
        # di un servizio automatico vale tutto il dominio (manda da tanti indirizzi), di una persona solo il suo
        if indirizzo and (AUTOMATICO.search(indirizzo) or not CASELLE_PERSONALI.search(indirizzo)):
            chiave = "@" + indirizzo.partition("@")[2]
        else:
            chiave = indirizzo or (e.get("mittente") or "").lower()
        detto = e.get("mittente") or chiave
    elif re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", chi):
        chiave = "@" + chi  # un dominio («amazon.it»)
    elif len(chi) < 3:
        return "", "", "Mi serve qualcosa di più: il nome di chi le manda o il suo indirizzo."
    return chiave, detto, ""


def imposta_regola(chi: str, importante: bool) -> str:
    """«Le email di X sono (non) importanti»."""
    chiave, detto, errore = _chiave_di(chi)
    if errore:
        return errore
    r = regole()
    r[chiave] = "importante" if importante else "non_importante"
    memoria.imposta("posta_regole", json.dumps(r, ensure_ascii=False))
    log.info("Regola delle email: %s → %s", chiave, r[chiave])
    return (f"D'accordo: da ora le email di {detto} sono " + ("importanti, te le dico sempre." if importante else
            "non importanti: non te le annuncio più e le conto insieme alle altre."))


def imposta_gruppo(chi: str, gruppo: str) -> str:
    """«Le email dello Studio Verdi sono di lavoro»; «inutile» vale come non importante."""
    gruppo = {"private": "privata", "privato": "privata", "studio": "lavoro", "inutili": "inutile", "pubblicità": "inutile"}.get(gruppo, gruppo)
    if gruppo == "inutile":
        return imposta_regola(chi, False)
    if gruppo not in GRUPPI_SCELTI:
        return "NON FATTO: i gruppi sono private, lavoro, soldi, account, uffici, consegne, avvisi, inutili."
    chiave, detto, errore = _chiave_di(chi)
    if errore:
        return errore
    memoria.imposta("posta_gruppi", json.dumps({**gruppi_tuoi(), chiave: gruppo}, ensure_ascii=False))
    r = regole()
    if r.get(chiave) == "non_importante":  # prima diceva che non contavano: adesso le ha rimesse tra le sue
        r.pop(chiave)
        memoria.imposta("posta_regole", json.dumps(r, ensure_ascii=False))
    log.info("Gruppo delle email: %s → %s", chiave, gruppo)
    return f"D'accordo: le email di {detto} le metto tra {GRUPPI[gruppo][0]}."


def togli_regola(chi: str) -> str:
    chi = (chi or "").strip().strip("«»\"'.").lower()
    tolte = 0
    for nome, r in (("posta_regole", regole()), ("posta_gruppi", gruppi_tuoi())):
        via = [k for k in r if chi and (k == chi or k == "@" + chi or (len(chi) >= 3 and chi in k))]
        if via:
            tolte += len(via)
            memoria.imposta(nome, json.dumps({k: v for k, v in r.items() if k not in via}, ensure_ascii=False))
    return "Regola tolta: quelle email le giudico di nuovo io." if tolte else "Non avevo regole per quelle email."


def elenco_regole() -> str:
    r, tuoi = regole(), gruppi_tuoi()
    if not r and not tuoi:
        return "Non ci sono regole tue: le email le giudico io (persone, soldi, sicurezza, studio e lavoro sopra a tutto)."
    imp = [k for k, v in r.items() if v == "importante"]
    non = [k for k, v in r.items() if v == "non_importante"]
    per_gruppo = "; ".join(f"{GRUPPI[g][0]}: {', '.join(k for k, v in tuoi.items() if v == g)}" for g in GRUPPI_SCELTI if g in tuoi.values())
    return ("Sempre importanti: " + (", ".join(imp) or "nessuna") + ". Mai importanti: " + (", ".join(non) or "nessuna")
            + "." + (f" Gruppi scelti da te: {per_gruppo}." if per_gruppo else ""))


# --- Il resoconto della casella ---------------------------------------------------------------------------------------
NOMI_GRUPPO = {"private": "privata", "privato": "privata", "personali": "privata", "personale": "privata", "studio": "lavoro", "lavorative": "lavoro",
               "scuola": "lavoro", "università": "lavoro", "scadenze": "soldi", "bollette": "soldi", "sicurezza": "account", "codici": "account",
               "ordini": "consegne", "pacchi": "consegne", "acquisti": "consegne", "inutili": "inutile", "pubblicità": "inutile", "spam": "inutile",
               "sospette": "sospetta", "truffe": "sospetta", "rispondere": "da_rispondere", "salute": "uffici", "comune": "uffici",
               "prenotazioni": "avvisi"}
# …e quello che si capisce dalle parole dell'utente, quando il cervello non lo dice allo strumento (telefono.js: POSTA_DETTO)
DETTO = [("da_rispondere", re.compile(r"\ba chi (devo|dovrei|non ho)\b.*\brispo(nd|st)", re.I)), ("lavoro", re.compile(r"\b(di|del|per il) lavoro\b|\blavorativ[ae]\b", re.I)),
         ("privata", re.compile(r"\b(e ?-?mail|mail|quelle) (private|personali)\b", re.I)), ("sospetta", re.compile(r"\b(sospette|truff[ae])\b", re.I))]


def gruppo_detto(frase: str) -> str:
    return next((g for g, espr in DETTO if espr.search(frase or "")), "")


CHIEDE = re.compile(r"\?|fammi sapere|mi (dici|confermi|mandi|fai sapere)|puoi |potresti|potrebbe |attendo|aspetto (una|la tua)|resto in attesa|"
                    r"in attesa di (un|una|tuo|tua|suo|sua)|let me know|could you|can you", re.I)
ultima_scheda: dict | None = None  # l'ultimo resoconto, da mostrare a gruppi (tipo «posta» nelle finestre)


def gruppo_chiesto(testo: str) -> str:
    """«private», «di lavoro», «inutili»… → il gruppo («da_rispondere»: chi aspetta una risposta), "" se non è un gruppo."""
    t = (testo or "").strip().lower().replace("di ", "").replace("da ", "")
    t = NOMI_GRUPPO.get(t, t)
    return t if t in GRUPPI or t == "da_rispondere" else ""


def aspetta_risposta(v: dict) -> bool:
    """Una persona ha chiesto qualcosa e l'ultima email della conversazione è la sua (lo sa solo lo script di Gmail)."""
    return (v.get("mia_ultima") is False and v.get("gruppo") in ("privata", "lavoro") and v.get("livello") == "importante"
            and bool(CHIEDE.search(f"{v.get('oggetto') or ''} {v.get('anteprima') or ''}")))


def _riga(i: int, v: dict) -> str:
    quando = f"{v['quando']} · " if v.get("quando") else ""
    if v.get("riservata"):  # (importante per una regola sua): chi la manda e di cosa parla non si dice mai
        return f"{i}. {quando}un'email riservata [regola tua]"
    riga = (f"{i}. {quando}{v.get('mittente') or v.get('indirizzo') or '?'} — {(v.get('oggetto') or '(senza oggetto)')[:90]}"
            f"{' · da leggere' if v.get('da_leggere') else ''}{' · aspetta una tua risposta' if aspetta_risposta(v) else ''}")
    if v["livello"] == "importante" and v.get("anteprima"):
        riga += f": {str(v['anteprima'])[:140]}"
    return riga


def dividi(voci: list[dict], gruppo: str = "") -> list[str]:
    """Le email giudicate (con «quando», «da_leggere», «id») → le righe per il cervello, a gruppi, numerate per «leggimi
    la 2» e «la 3 non è importante». `gruppo`: solo quelle di un tipo. Prepara anche la scheda da mostrare."""
    global ultima_scheda
    ordine = list(GRUPPI)
    imp = [v for v in voci if v["livello"] == "importante"]
    norm = [v for v in voci if v["livello"] == "normale"]
    sospette = [v for v in voci if v.get("sospetta")]
    resto = [v for v in voci if v["livello"] == "non_importante" and not v.get("sospetta")]
    if gruppo == "da_rispondere":
        imp, norm, sospette, resto = [v for v in imp if aspetta_risposta(v)], [], [], []
    elif gruppo:
        imp, norm = [v for v in imp if v["gruppo"] == gruppo], [v for v in norm if v["gruppo"] == gruppo]
        sospette, resto = sospette if gruppo == "sospetta" else [], resto if gruppo == "inutile" else []
    imp.sort(key=lambda v: ordine.index(v["gruppo"]) if v["gruppo"] in ordine else 99)  # stabile: dentro il gruppo restano in ordine
    altre_imp, altre_norm = len(imp) - 20, len(norm) - 10
    imp, norm = imp[:20], norm[:10]
    numerate = imp + norm
    memoria.imposta("posta_ultime", json.dumps([{"mittente": v.get("mittente"), "indirizzo": v.get("indirizzo"),
                                                 "oggetto": v.get("oggetto") or "", **({"id": v["id"]} if v.get("id") else {})}
                                                for v in numerate], ensure_ascii=False))
    righe, prima = [], ""
    for i, v in enumerate(numerate, 1):
        titolo = f"IMPORTANTI · {GRUPPI.get(v['gruppo'], ('altre',))[0].upper()}:" if i <= len(imp) else "NORMALI:"
        if i == len(imp) + 1 and altre_imp > 0:
            righe.append(f"(e altre {altre_imp} importanti più vecchie)")
        if titolo != prima:
            righe.append(titolo)
            prima = titolo
        righe.append(_riga(i, v))
    if altre_imp > 0 and not norm:
        righe.append(f"(e altre {altre_imp} importanti più vecchie)")
    if altre_norm > 0:
        righe.append(f"(e altre {altre_norm} normali più vecchie)")
    if sospette:
        righe.append("SOSPETTE (forse truffe: avvisalo di non cliccare e non pagare, e digli perché):")
        righe += [f"- {v.get('mittente') or v.get('indirizzo') or '?'} — {(v.get('oggetto') or '')[:80]}: {v['sospetta']}" for v in sospette[:5]]
        if len(sospette) > 5:
            righe.append(f"(e altre {len(sospette) - 5} sospette)")
    generi: dict[str, int] = {}
    for v in resto:
        nome = GENERI_DETTI.get(v["genere"]) or ("che non ti interessano" if v["genere"] == "regola tua" else v["genere"])
        generi[nome] = generi.get(nome, 0) + 1
    if resto:
        righe.append("INUTILI (non dire chi le manda: solo quante e di che tipo): " + ", ".join(f"{n} {k}" for k, n in generi.items()) + ".")
    ultima_scheda = {"tipo": "posta", "gruppi": [
        {"id": g, "nome": GRUPPI[g][0], "icona": GRUPPI[g][1],
         "email": [{"da": v.get("mittente") or v.get("indirizzo") or "?", "oggetto": (v.get("oggetto") or "(senza oggetto)")[:110],
                    "quando": v.get("quando") or "", "importante": v["livello"] == "importante", "da_leggere": bool(v.get("da_leggere")),
                    "aspetta": aspetta_risposta(v), "numero": i} for i, v in enumerate(numerate, 1)
                   if v["gruppo"] == g and not v.get("riservata")]} for g in ordine if g not in ("inutile", "sospetta", "riservata")],
        "sospette": [{"da": v.get("mittente") or v.get("indirizzo") or "?", "oggetto": (v.get("oggetto") or "")[:110], "perche": v["sospetta"]}
                     for v in sospette[:5]],
        "inutili": generi}
    ultima_scheda["gruppi"] = [g for g in ultima_scheda["gruppi"] if g["email"]]
    return righe


def resoconto(righe: list[dict], scheda: str = "", gruppo: str = "") -> str:
    """Per il cervello: le email della casella divise per tipo e importanza, con le istruzioni su come dirle."""
    r, noti, tuoi = regole(), contatti_noti(), gruppi_tuoi()
    non_lette = [x for x in righe if x.get("non_letta")]
    scelte = [{**x, **classifica({**x, "scheda": scheda}, r, noti, tuoi), "da_leggere": bool(x.get("non_letta"))} for x in non_lette or righe[:15]]
    conta = {n: sum(1 for x in scelte if x["livello"] == n) for n in LIVELLI}
    quali = "non lette" if non_lette else "più recenti (nessuna da leggere)"
    testo = [f"EMAIL {quali} nella casella{f' (scheda {scheda})' if scheda else ''}: {len(scelte)} in tutto, "
             f"{conta['importante']} importanti, {conta['normale']} normali, {conta['non_importante']} non importanti."]
    divise = dividi(scelte, gruppo)
    testo += divise or [f"Nessuna email di questo tipo ({GRUPPI.get(gruppo, ('',))[0] or 'da rispondere'})."]
    testo.append(
        "COME DIRLE: prima le importanti (chi e di cosa si tratta, in breve), poi le normali in una frase, poi solo "
        "quante sono le inutili e di che tipo, senza elencarle. Se ci sono sospette, dillo chiaro. Le riservate: mai dire chi le "
        "manda. Se dice che un'email non è importante (o che lo è, o che è di lavoro), usa posta con azione regola (chi = il numero "
        "o il nome).")
    return "\n".join(testo)


def pulizia(voci: list[dict]) -> str:
    """«Chi mi riempie la posta?»: chi manda più email inutili, dal più insistente (le riservate senza nome)."""
    conta: dict[str, list] = {}
    riservate = 0
    for v in voci:
        if v.get("riservata"):
            riservate += 1
        elif v["livello"] == "non_importante" and not v.get("sospetta"):
            chi = v.get("mittente") or v.get("indirizzo") or "?"
            x = conta.setdefault(chi, [0, ""])
            x[0] += 1
            x[1] = x[1] or (v.get("disiscrivi") if str(v.get("disiscrivi") or "").startswith("https://") else "")
    if not conta and not riservate:
        return "Nessuna email inutile da segnalare: la casella è già pulita."
    primi = sorted(conta.items(), key=lambda x: -x[1][0])[:8]
    memoria.imposta("posta_disiscrivi", json.dumps({chi.lower(): url for chi, (_, url) in primi if url}, ensure_ascii=False))
    righe = [f"{i}. {chi}: {n} email{' · ci si può disiscrivere' if url else ''}" for i, (chi, (n, url)) in enumerate(primi, 1)]
    if riservate:
        righe.append(f"Più {riservate} riservate (non dire di chi).")
    return ("Chi manda più email inutili:\n" + "\n".join(righe) + "\nPer smettere di riceverle: posta con azione disiscrivi e chi = il nome "
            "(si apre la pagina giusta, conferma lui).")


def pagina_disiscrizione(chi: str) -> tuple[str, str]:
    """(nome, indirizzo della pagina per non ricevere più le email di «chi»), dall'ultima «pulizia»."""
    try:
        elenco = json.loads(memoria.leggi("posta_disiscrivi") or "{}")
    except ValueError:
        elenco = {}
    chi = (chi or "").strip().lower()
    return next(((n, u) for n, u in elenco.items() if chi and len(chi) >= 2 and chi in n and str(u).startswith("https://")), ("", ""))


# --- Con Gmail aperto nel Visore: le nuove importanti si annunciano da sole -------------------------------------------
casella_visore = None  # la imposta main: legge la casella di Gmail aperta nel Visore (app.casella_visore)
indirizzo_visore = None  # la imposta main: l'indirizzo del Visore, senza toccare la pagina
_viste: set[str] = set()
_scheda_vista: str | None = None  # None: la casella non è ancora stata guardata
ORA_DI_OGGI = re.compile(r"^\d{1,2}[:.]\d{2}( ?[ap]\.? ?m\.?)?$", re.I)  # Gmail mostra l'ora solo per le email di oggi


def _chiave(x: dict) -> str:
    return f"{(x.get('indirizzo') or x.get('mittente') or '').lower()}|{(x.get('oggetto') or '').lower()}"


async def controlla_visore() -> int:
    """Le non lette nuove nella casella del Visore vanno agli avvisi (che dicono solo le importanti). Quante sono."""
    global _scheda_vista
    from . import arrivi

    if not casella_visore or not indirizzo_visore or "mail.google." not in (indirizzo_visore() or ""):
        return 0
    c = await casella_visore()
    if not c.get("gmail") or c.get("accesso") or not c.get("righe"):
        return 0
    righe = [x for x in c["righe"] if x.get("non_letta")]
    scheda = c.get("scheda") or ""
    nuove = [x for x in righe if _chiave(x) not in _viste and ORA_DI_OGGI.match((x.get("ora") or "").strip())]
    _viste.update(_chiave(x) for x in c["righe"])
    # la prima occhiata, o un'altra scheda (Promozioni…): quelle che si vedono non sono «appena arrivate»
    if _scheda_vista != scheda:
        _scheda_vista = scheda
        return 0
    r, noti = regole(), contatti_noti()
    for x in nuove[:5]:
        giudizio = classifica({**x, "scheda": scheda}, r, noti)
        await arrivi.ricevuto({"tipo": "email", "mittente": (x.get("mittente") or x.get("indirizzo") or "?")[:80],
                               "testo": (x.get("oggetto") or "(senza oggetto)")[:600],
                               "indirizzo": (x.get("indirizzo") or "")[:120], "anteprima": (x.get("anteprima") or "")[:240],
                               **giudizio})
    return len(nuove[:5])


# --- Con la posta di Gmail collegata (posta_gmail.py): le email nuove anche a Gmail chiuso ---------------------------
OGNI_QUANTO_SCRIPT = 5 * 60  # secondi tra una domanda allo script e l'altra (poche richieste al giorno all'account)
RECENTE = 2 * 3600  # un'email non letta più vecchia di così non è «appena arrivata»
NOTTE = 16 * 3600  # all'accensione: le importanti arrivate a PC spento da così poco si dicono (una volta sola)
_id_visti: set[str] = set()
_script_pronto = False


def _arrivo(e: dict, g: dict) -> dict:
    """Un'email letta dallo script, come la vogliono gli avvisi (arrivi.py)."""
    return {"tipo": "email", "mittente": (g["mittente"] or g["indirizzo"] or "?")[:80],
            "testo": (str(e.get("oggetto") or "") or "(senza oggetto)")[:600], "indirizzo": g["indirizzo"],
            "anteprima": str(e.get("anteprima") or "")[:240],
            **{k: g[k] for k in ("livello", "genere", "gruppo", "riservata", "punti", "sospetta") if k in g}}


async def _arrivate_a_pc_spento(email: list[dict]) -> int:
    """La prima lettura dopo l'accensione: le importanti ancora da leggere arrivate mentre Morgana era spenta si scrivono
    in chat tutte insieme, e il «mentre eri via» le conta."""
    from . import arrivi, avvisi, posta_gmail

    try:
        dette = set(json.loads(memoria.leggi("posta_viste") or "null") or [])
        prima_volta = memoria.leggi("posta_viste") is None
    except ValueError:
        dette, prima_volta = set(), True
    memoria.imposta("posta_viste", json.dumps([str(e["id"]) for e in email][:60] + sorted(dette)[:200]))
    if prima_volta:  # appena collegata: la casella c'era già tutta
        return 0
    r, noti, tuoi, adesso = regole(), contatti_noti(), gruppi_tuoi(), time.time()
    nuove = []
    for e in email:
        if str(e["id"]) not in dette and adesso - float(e.get("data") or 0) / 1000 < NOTTE:
            g = posta_gmail.giudica(e, r, noti, tuoi)
            if g["livello"] == "importante" and not g.get("riservata"):
                nuove.append(_arrivo(e, g))
    for a in reversed(nuove[:8]):
        arrivi.registra_in_silenzio(a)
    if nuove:
        righe = "\n".join(f"• {GRUPPI[a['gruppo']][1]} {a['mittente']}: {a['testo'][:90]}" for a in nuove[:8])
        await avvisi.notifica(f"📬 Mentre ero spenta {'è arrivata un’email importante' if len(nuove) == 1 else f'sono arrivate {len(nuove)} email importanti'}:\n{righe}",
                              "email", parla=False, mostra=False,
                              ricorda=f"[Avviso] {len(nuove)} email importanti arrivate a PC spento: i testi sono nello strumento posta.")
    return len(nuove)


async def controlla_script() -> int:
    """Le email non lette arrivate da poco, lette dallo script di Gmail, vanno agli avvisi. Quante sono."""
    global _script_pronto
    from . import arrivi, posta_gmail

    if not posta_gmail.collegata():
        return 0
    email = await posta_gmail.recenti(giorni=1, quanti=20, non_lette=True)
    if not email:
        return 0
    nuove = [e for e in email if str(e["id"]) not in _id_visti]
    _id_visti.update(str(e["id"]) for e in email)
    if not _script_pronto:  # la prima risposta: quelle già lì non sono «arrivate» adesso
        _script_pronto = True
        await _arrivate_a_pc_spento(email)
        return 0
    adesso = time.time()
    if nuove:
        memoria.imposta("posta_viste", json.dumps(sorted(_id_visti, reverse=True)[:260]))
    nuove = [e for e in nuove if adesso - float(e.get("data") or 0) / 1000 < RECENTE]
    r, noti, tuoi = regole(), contatti_noti(), gruppi_tuoi()
    for e in nuove[:5]:
        await arrivi.ricevuto(_arrivo(e, posta_gmail.giudica(e, r, noti, tuoi)))
    return len(nuove[:5])


async def sorveglia():
    """Parte con Morgana: ogni minuto guarda la casella di Gmail se è aperta nel Visore; ogni 5 minuti, con la posta
    di Gmail collegata, chiede allo script le email nuove (anche a Gmail chiuso)."""
    global _scheda_vista, _script_pronto
    giri = 0
    while True:
        await asyncio.sleep(60)
        try:
            await controlla_visore()
        except Exception as e:  # noqa: BLE001
            log.debug("Casella nel Visore non letta: %s", e)
        giri += 1
        if giri * 60 >= OGNI_QUANTO_SCRIPT:
            giri = 0
            try:
                await controlla_script()
            except Exception as e:  # noqa: BLE001
                log.info("Email nuove dalla posta di Gmail non lette: %s", e)
        if len(_viste) > 3000:
            _viste.clear()
            _scheda_vista = None
        if len(_id_visti) > 3000:
            _id_visti.clear()
            _script_pronto = False
