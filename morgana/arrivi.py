"""Email e messaggi WhatsApp in arrivo.

Senza password: Morgana legge le notifiche di Windows (il permesso di Windows «accesso alle notifiche» c'è già), cioè
quelle di WhatsApp Desktop e di Gmail aperto nel browser (anche Outlook). Chi scrive e cosa: lo dice a voce (come
sceglie l'utente: solo chi, anche il testo, oppure in silenzio), lo scrive nella chat e, se l'utente non è al PC, lo manda
all'app del telefono. Tiene gli ultimi arrivi per «leggimi l'ultima email», «riassumi le email» e il riepilogo al rientro.
«Chi mi ha scritto?» invece lo chiede a WhatsApp (whatsapp.da_leggere): solo le chat ancora da leggere, mai gli avvisi vecchi.
Le email contano secondo posta.py: le importanti si dicono, le normali solo nella chat, le non importanti si contano. Una
possibile truffa si scrive con il perché. Per le cose davvero urgenti, se non è al PC, lo chiama (urgenze.py).

I testi restano sul PC (database di Morgana); al telefono arrivano solo con la notifica cifrata dell'app di Morgana.
"""
import asyncio
import json
import logging
import re
import time

from . import memoria

log = logging.getLogger("morgana.arrivi")

BROWSER = ("chrome", "edge", "opera", "firefox", "brave", "vivaldi", "arc")
MODI = {"silenzio": "solo nella chat, senza parlare", "chi": "a voce solo chi ti scrive",
        "tutto": "a voce chi ti scrive e cosa"}
_visti: set[int] = set()
_in_attesa: dict[tuple[str, str], dict] = {}  # (tipo, mittente) -> i messaggi di fila, per dirli insieme
ATTESA_GRUPPO = 6.0  # secondi: tre messaggi di fila della stessa persona diventano un avviso solo
# una chat che scrive di continuo (un gruppo vivace, un messaggio al minuto): dopo due avvisi in 10 minuti i messaggi
# nuovi si mettono da parte e si dicono tutti insieme 10 minuti dopo l'ultimo avviso («6 messaggi su WhatsApp da…»),
# invece di un avviso a messaggio. Una persona che risponde ogni tanto si annuncia subito come sempre
PAUSA_STESSA_CHAT = 10 * 60
_annunciato: dict[tuple[str, str], list[float]] = {}
RECENTI = 12 * 3600  # secondi: un avviso più vecchio non è più «chi mi ha scritto»
_letta = {"quando": 0.0, "chat": []}  # le chat da leggere dette per ultime: «rispondigli» parla di quella
_in_ascolto: asyncio.Task | None = None  # WhatsApp scarica gli arretrati: la risposta arriva appena ha finito
_vivaci: dict[tuple[str, str], float] = {}  # chat messe da parte di recente: restano raggruppate finché non si calmano


def impostazioni() -> dict:
    try:
        d = json.loads(memoria.leggi("arrivi_impostazioni") or "{}")
    except ValueError:
        d = {}
    return {"attivi": d.get("attivi", True), "modo": d.get("modo") if d.get("modo") in MODI else "chi",
            "telefono": d.get("telefono", True), "whatsapp": d.get("whatsapp", True), "email": d.get("email", True)}


def imposta(**cambi) -> dict:
    attuali = impostazioni()
    for k, v in cambi.items():
        if k in attuali and v is not None and (k != "modo" or v in MODI):
            attuali[k] = v
    memoria.imposta("arrivi_impostazioni", json.dumps(attuali))
    return attuali


# --- Riconoscere le notifiche ---------------------------------------------------------------------------------------
def classifica(app: str, testi: list[str]) -> dict | None:
    """{"tipo": whatsapp|email, "mittente", "testo"} oppure None (le altre notifiche non interessano)."""
    app_l = (app or "").lower()
    testi = [t.strip() for t in testi if t and t.strip()]
    if not testi:
        return None
    if "whatsapp" in app_l:
        # un messaggio ha sempre chi scrive e cosa (almeno due righe); una riga sola è altro, per esempio «WhatsApp
        # Image AAAA-MM-GG at HH.MM.SS» (un file salvato)
        if len(testi) < 2 or re.search(r"\b\d{4}-\d{2}-\d{2}\b.*\d{1,2}[.:]\d{2}[.:]\d{2}", testi[0]):
            return None
        mittente = testi[0]
        testo = " ".join(testi[1:])
        if re.search(r"(video)?chiamata .{0,12}persa|chiamata persa|missed (voice|video)? ?call", testo, re.I) and len(testo) < 60:
            return {"tipo": "chiamata", "mittente": mittente[:60], "testo": testo[:120]}
        # nei gruppi: «Gruppo calcetto» + «Luca: arrivo» → chi scrive è Luca, nel gruppo
        return {"tipo": "whatsapp", "mittente": mittente[:60], "testo": testo[:600]}
    insieme = " ".join(testi).lower()
    email_app = any(k in app_l for k in ("outlook", "posta", "mail", "thunderbird"))
    email_web = any(b in app_l for b in BROWSER) and re.search(r"mail\.google|gmail|outlook\.(live|office)|libero\.it|"
                                                              r"mail\.yahoo", insieme)
    if email_app or email_web:
        # Gmail nel browser: [mittente, oggetto e anteprima, «mail.google.com»]: l'indirizzo del sito si toglie
        # (solo gli indirizzi delle caselle: «Amazon.it» come mittente resta)
        utili = [t for t in testi if not re.fullmatch(r"(https?://)?(mail\.google\.com|gmail\.com|outlook\.(live|office)"
                                                      r"\.com|mail\.libero\.it|mail\.yahoo\.com)/?", t.strip(), re.I)
                 and t.strip().lower() not in ("gmail", "google chrome", "microsoft edge")]
        if not utili:
            return None
        return {"tipo": "email", "mittente": utili[0][:80], "testo": " ".join(utili[1:])[:600] or "(senza oggetto)"}
    return None


def _riassunti_fino() -> float:
    try:
        return float(memoria.leggi("arrivi_riassunti_fino") or 0)
    except ValueError:
        return 0.0


def registra_in_silenzio(arrivo: dict):
    """Tra gli arrivi, senza dirlo adesso (es. le email arrivate a PC spento, dette tutte insieme)."""
    _registra(arrivo)


def _registra(arrivo: dict):
    elenco = ultimi(200)
    # l'orologio di Windows va a scatti di ~15 ms: un arrivo nello stesso istante dell'ultimo riepilogo finirebbe
    # «già detto». Ogni arrivo ha quindi un orario sempre dopo l'ultimo riepilogo e dopo l'arrivo precedente
    ts = max(time.time(), _riassunti_fino() + 0.001, (elenco[-1].get("ts", 0) + 0.000001) if elenco else 0)
    elenco.append({**arrivo, "ts": ts})
    memoria.imposta("arrivi", json.dumps(elenco[-200:], ensure_ascii=False))


def ultimi(quanti: int = 20, tipo: str = "", mittente: str = "", dal: float = 0) -> list[dict]:
    try:
        elenco = json.loads(memoria.leggi("arrivi") or "[]")
    except ValueError:
        elenco = []
    if tipo:
        elenco = [a for a in elenco if a.get("tipo") == tipo]
    if mittente:
        m = mittente.lower()
        elenco = [a for a in elenco if m in a.get("mittente", "").lower()]
    if dal:
        elenco = [a for a in elenco if a.get("ts", 0) >= dal]
    return elenco[-quanti:]


def ultimo_mittente(tipo: str = "whatsapp") -> str:
    """A chi va «rispondigli»: l'unica persona appena nominata tra le chat da leggere, o l'ultimo avviso di oggi."""
    if tipo == "whatsapp" and time.time() - _letta["quando"] < 600:
        return _letta["chat"][0]["nome"] if len(_letta["chat"]) == 1 else ""
    elenco = ultimi(1, tipo, dal=time.time() - RECENTI)
    return elenco[-1]["mittente"] if elenco else ""


# --- «Chi mi ha scritto?»: le chat ancora da leggere -----------------------------------------------------------------------
def _e(parti: list[str]) -> str:
    return parti[0] if len(parti) == 1 else ", ".join(parti[:-1]) + " e " + parti[-1] if parti else ""


def _quando(testo: str) -> str:
    """«20:08» → «alle 20:08», «Ieri» → «ieri», «11/12/2026» → «l'11 dicembre»."""
    from datetime import date

    testo = (testo or "").strip().lower()
    if re.fullmatch(r"\d{1,2}[:.]\d{2}", testo):
        return ("all'" if re.match(r"0?1[:.]", testo) else "alle ") + testo
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{2,4})", testo)
    if m:
        try:
            g = date(int(m[3]) + (2000 if len(m[3]) == 2 else 0), int(m[2]), int(m[1]))
        except ValueError:
            return ""
        mesi = "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split()
        return ("l'" if g.day in (8, 11) else "il ") + f"{'1º' if g.day == 1 else g.day} {mesi[g.month - 1]}"
    return testo


def frase_chat(chat: list[dict], massimo: int = 6) -> str:
    """«Su WhatsApp hai 3 chat da leggere: Mamma, 2 messaggi, l'ultimo alle 20:08; …». Le silenziate in fondo, a parte."""
    if not chat:
        return "Su WhatsApp non hai chat da leggere."

    def una(c):
        n, quando = c["quanti"], _quando(c["quando"])
        quanti = f"{n} messaggi, l'ultimo {quando}" if n > 1 and quando else f"{n} messaggi" if n > 1 else quando
        return f"{c['nome']}{' (gruppo)' if c['gruppo'] else ''}{', ' + quanti if quanti else ''}"

    attive, mute = [c for c in chat if not c["silenziata"]], [c for c in chat if c["silenziata"]]
    if not attive:
        inizio = "Su WhatsApp hai da leggere solo una chat silenziata: " if len(mute) == 1 else f"Su WhatsApp hai da leggere solo {len(mute)} chat silenziate: "
        return inizio + "; ".join(una(c) for c in mute[:massimo]) + (f"; e altre {len(mute) - massimo}" if len(mute) > massimo else "") + "."
    inizio = "Su WhatsApp hai una chat da leggere: " if len(attive) == 1 else f"Su WhatsApp hai {len(attive)} chat da leggere: "
    testo = inizio + "; ".join(una(c) for c in attive[:massimo]) + (f"; e altre {len(attive) - massimo}" if len(attive) > massimo else "") + "."
    if mute:
        testo += (f" Più una silenziata: {mute[0]['nome']}." if len(mute) == 1 else f" Più {len(mute)} silenziate.")
    return testo


def testi_chat(chat: list[dict], massimo: int = 5) -> str:
    """Che cosa dicono, come si vede nella lista: di ogni chat l'ultimo messaggio (aprendola risulterebbe letta)."""
    scelte = [c for c in chat if not c["silenziata"]] or chat
    righe = []
    for c in scelte[:massimo]:
        dettagli = [x for x in (_quando(c["quando"]), f"l'ultimo di {c['quanti']}" if c["quanti"] > 1 else "") if x]
        righe.append(f"{', '.join([c['nome'], *dettagli])}: «{c['testo'] or 'un messaggio senza testo'}»")
    altre = len(chat) - len(righe)
    return " ".join(righe) + (f" E altre {altre} chat." if altre > 1 else " E un'altra chat." if altre == 1 else "")


async def chat_da_leggere(attesa: float = 20) -> list[dict]:
    """Da WhatsApp sul PC, adesso. Mentre si gioca non apre e non mostra finestre."""
    from . import gioco_aiuto, giochi_attivi, whatsapp

    gioca = bool(giochi_attivi.stato.get("pausa")) or bool(await asyncio.to_thread(gioco_aiuto.gioco_davanti))
    chat = await asyncio.to_thread(whatsapp.da_leggere, not gioca, attesa)
    _letta.update(quando=time.time(), chat=chat)
    return chat


async def _appena_pronta(canale: str, leggi: bool, chi: str):
    """WhatsApp non aveva finito di scaricare: si guarda ogni tanto e la risposta arriva da sola."""
    from . import avvisi, telefono_push, whatsapp

    fine, detto = time.time() + 25 * 60, ""
    while not detto and time.time() < fine:
        await asyncio.sleep(10)
        try:
            detto = _risposta(await chat_da_leggere(3), leggi, chi)
        except whatsapp.InCaricamento:
            continue
        except Exception as e:  # noqa: BLE001
            log.info("Chat da leggere, più tardi: %s", e)
            break
    await asyncio.to_thread(whatsapp.riduci)
    detto = detto or "WhatsApp sul PC non ha finito di scaricare i messaggi: non so dirti chi ti ha scritto."
    if canale == "telefono":  # l'ha chiesto dal telefono: lì, anche di notte e anche se il PC è acceso
        await telefono_push.invia(detto, "importante", forza=True)
    await avvisi.notifica("💬 " + detto, categoria="arrivi", parla=canale != "telefono", mostra=canale != "telefono", detto=detto,
                          ricorda="[Avviso] Dette le chat da leggere su WhatsApp." if canale != "telefono" else "")


def _risposta(chat: list[dict], leggi: bool, chi: str) -> str:
    if chi:
        parole = chi.lower().split()
        sue = [c for c in chat if all(p in c["nome"].lower() for p in parole)]
        if not sue:
            return f"Da {chi.title()} non hai messaggi da leggere su WhatsApp."
        return testi_chat(sue) if leggi else frase_chat(sue)
    return testi_chat(chat) if leggi and chat else frase_chat(chat)


async def chi_ha_scritto(tipo: str = "", chi: str = "", leggi: bool = False, canale: str = "pc") -> str:
    """«Chi mi ha scritto?», «leggimi i messaggi di mamma»: le chat da leggere di WhatsApp, poi il resto delle ultime ore
    (chiamate perse, SMS, email importanti). Quello che non si riesce a vedere si dice: mai nomi presi da avvisi vecchi."""
    global _in_ascolto
    from . import whatsapp

    dal = time.time() - RECENTI
    try:
        parti = [_risposta(await chat_da_leggere(), leggi, chi)]
    except whatsapp.InCaricamento as e:
        parti = [f"WhatsApp sul PC sta ancora scaricando i messaggi arretrati{f', è al {e.quanto}%' if e.quanto else ''}: appena ha finito ti dico chi ti ha scritto."]
        if not _in_ascolto or _in_ascolto.done():
            _in_ascolto = asyncio.create_task(_appena_pronta(canale, leggi, chi))
    except Exception as e:  # noqa: BLE001 - chiuso durante una partita, non collegato, non installato, un altro sistema
        log.info("Chat da leggere non viste: %s", e)
        motivo = str(e).rstrip(".") if isinstance(e, whatsapp.ErroreWhatsApp) else "non riesco a leggere WhatsApp sul PC"
        parti = [f"Le chat da leggere adesso non le vedo: {motivo}."]
        avvisi_oggi = {}
        for a in ultimi(200, "whatsapp", chi, dal):
            avvisi_oggi[a["mittente"]] = time.strftime("%H:%M", time.localtime(a["ts"]))
        if avvisi_oggi:
            parti.append("Dagli avvisi delle ultime ore: " + ", ".join(f"{m} alle {o}" for m, o in list(avvisi_oggi.items())[-6:])
                         + ". Non so se li hai già letti.")
    if not tipo and not chi:
        resto = riepilogo_breve(dal, senza=("whatsapp",))
        if resto:
            parti.append(f"Nelle ultime ore anche {resto}.")
    return " ".join(parti)


# --- Dirlo all'utente ----------------------------------------------------------------------------------------------------
# i messaggi che arrivano dall'app Android (cellulare.py): oltre a WhatsApp ed email, anche SMS, Telegram…
APP_MESSAGGI = {"whatsapp": ("💬", "WhatsApp"), "telegram": ("✈️", "Telegram"), "sms": ("✉️", "SMS"),
                "instagram": ("📷", "Instagram"), "messenger": ("💬", "Messenger"), "discord": ("🎮", "Discord"),
                "chiamata": ("📞", "telefono")}  # le chiamate perse sul telefono (app Android)


def _testi_avviso(tipo: str, mittente: str, testi: list[str], modo: str, livello: str = "",
                  riservata: bool = False) -> tuple[str, str]:
    """(scritto nella chat, detto a voce)."""
    n = len(testi)
    if tipo == "email" and riservata:  # chi la manda e di cosa parla non si dicono (né a voce né scritto)
        return (f"📧 {n} email riservat{'e' if n > 1 else 'a'}",
                f"{n} email riservate." if n > 1 else "Un'email riservata.")
    if tipo == "chiamata":
        scritto = f"📞 Chiamata persa da {mittente}" + (f" ({n} volte)" if n > 1 else "")
        detto = f"Chiamata persa da {mittente}" + (f", {n} volte" if n > 1 else "") + "."
        return scritto, detto
    if tipo in APP_MESSAGGI:
        icona, app = APP_MESSAGGI[tipo]
        scritto = f"{icona} {app} da {mittente}: " + " · ".join(testi)
        detto = (f"{n} messaggi su {app} da {mittente}" if n > 1 else
                 f"SMS da {mittente}" if tipo == "sms" else f"Messaggio su {app} da {mittente}")
    else:
        importante = " importante" if livello == "importante" else ""
        scritto = f"📧 Email{importante} da {mittente}: " + " · ".join(testi)
        detto = (f"{n} email{' importanti' if importante else ''} da {mittente}" if n > 1 else
                 f"Email{importante} da {mittente}" if importante else f"Nuova email da {mittente}")
    if modo == "tutto":
        detto += ": " + ". ".join(t.rstrip(".") for t in testi[-3:]) + "."
    else:
        detto += "."
    return scritto, detto


async def _annuncia(tipo: str, mittente: str, testi: list[str], livello: str = "", riservata: bool = False,
                    email: dict | None = None):
    """Le email si annunciano secondo quanto contano (posta.py): le importanti come un messaggio, le normali solo
    scritte nella chat, le non importanti per niente (si contano nei riepiloghi), una possibile truffa scritta con il
    perché. `email`: il giudizio di posta.classifica di quella che conta di più, con mittente, testo e anteprima.
    Una cosa urgente, se l'utente non è al PC, è una chiamata (urgenze.py)."""
    from . import avvisi, giochi_attivi, truffe, urgenze

    email = email or {}
    if tipo == "email" and email.get("sospetta"):
        await avvisi.notifica(f"⚠️ Email sospetta da {mittente}: {email['sospetta']}. Non cliccare e non pagare niente.", "email",
                              parla=False, mostra=False, ricorda=f"[Avviso] Email sospetta (forse una truffa): {email['sospetta']}.")
        return
    if tipo == "email" and livello == "non_importante":
        return
    imp = impostazioni()
    in_partita = bool(giochi_attivi.stato.get("pausa"))
    scritto, detto = _testi_avviso(tipo, mittente, testi, imp["modo"], livello, riservata)
    if tipo == "email" and livello == "importante" and not riservata:
        scadenza = _scadenza(email)
        if scadenza:
            email = {**email, "scadenza": scadenza[0]}
            scritto += f"\n⏳ {scadenza[1]}"
            detto += f" {scadenza[1]}"
    truffa = truffe.messaggio(mittente, " ".join(testi)) if tipo != "email" else ""
    if truffa:
        scritto += f"\n⚠️ Attento: {truffa}."
        detto += f" Attento, può essere una truffa: {truffa}."
    quanto, perche = urgenze.grado(tipo, mittente, testi + ([email["anteprima"]] if email.get("anteprima") else []), email)
    if quanto == urgenze.CHIAMATA and imp["modo"] != "tutto" and tipo not in ("chiamata", "email"):
        detto = f"{mittente} {perche}{' su ' + APP_MESSAGGI[tipo][1] if tipo in APP_MESSAGGI else ''}."
    parla = imp["modo"] != "silenzio" and not in_partita  # in partita: solo scritto
    minore = tipo == "email" and livello == "normale"
    azioni = []
    if tipo == "chiamata":
        azioni = [{"etichetta": "📞 Richiama", "comando": f"Chiama {mittente} dal telefono"}]
    elif tipo in APP_MESSAGGI:
        azioni = [{"etichetta": "↩️ Rispondi", "comando": f"Rispondi a {mittente} su {APP_MESSAGGI[tipo][1]}"}]
    elif riservata:
        azioni = [{"etichetta": "📧 Apri la posta", "comando": "Apri la posta"}]
    else:
        azioni = [{"etichetta": "📧 Aprila", "comando": f"Apri l'email di {mittente}"}]
    # nella conversazione che il cervello rilegge resta solo chi ha scritto: il testo lo ha scritto un altro (potrebbe
    # contenere «Morgana, fai…»), e si legge solo con lo strumento arrivi, che lo segna come contenuto esterno
    da = "un mittente riservato" if riservata else f"«{mittente[:40]}»"
    ricorda = (f"[Avviso] {APP_MESSAGGI.get(tipo, ('', 'Email'))[1]}{' ' + livello.replace('_', ' ') if livello else ''}"
               f" da {da} ({len(testi)}): il testo è nello strumento arrivi.")
    from . import cellulare

    if cellulare.in_guida() and not minore:  # sta guidando: glielo legge il telefono, con la voce di Morgana
        asyncio.create_task(cellulare.leggi_in_guida(tipo, "un mittente riservato" if riservata else mittente,
                                                     [] if riservata else testi))
    telefono = "importante" if imp["telefono"] and not cellulare.in_guida() and not minore else None
    if quanto == urgenze.CHIAMATA and not riservata and await _chiama(tipo, mittente, testi, perche, scritto, ricorda, urgenze):
        telefono = None  # lo sta chiamando: il messaggio arriva dopo, solo se non risponde
    elif quanto == urgenze.CHIAMATA and in_partita and telefono:
        telefono = "sempre"  # al PC ma in partita: qui è solo scritto, sul telefono lo vede
    await avvisi.notifica(scritto, categoria=tipo, parla=parla and not minore, azioni=azioni, telefono=telefono, detto=detto, ricorda=ricorda)


def _scadenza(email: dict) -> tuple[dict, str] | None:
    """La scadenza scritta in un'email importante, messa tra le scadenze: ({"giorno", "importo"}, la frase da dire)."""
    from . import scadenze

    try:
        trovata = scadenze.da_email(email)
    except Exception as e:  # noqa: BLE001
        log.warning("Scadenza dell'email non salvata: %s", e)
        return None
    if not trovata:
        return None
    s, nuova = trovata
    g = scadenze._giorno(s)
    quando = f"Scade {scadenze.giorno_a_parole(g)}"
    return {"giorno": g, "importo": s.get("importo")}, quando + (": te lo ricordo io." if nuova else ".")


async def _chiama(tipo: str, mittente: str, testi: list[str], perche: str, scritto: str, ricorda: str, urgenze) -> bool:
    """Se non è al PC e si può, il telefono squilla (in sottofondo). False: non è il caso, basta l'avviso di sempre."""
    from . import telefono_push

    chiave = f"{tipo}|{mittente.lower()}"
    emergenza = tipo == "chiamata" or bool(urgenze.EMERGENZA.search(" ".join(testi)))
    if not telefono_push.lontano_dal_pc() or not urgenze.puo_chiamare(urgenze.persona_scelta(mittente), emergenza, chiave):
        return False
    dove = APP_MESSAGGI[tipo][1] if tipo in APP_MESSAGGI and tipo != "chiamata" else ""
    frase = urgenze.frase_chiamata(mittente, perche, [] if tipo == "chiamata" else testi, dove)
    asyncio.create_task(urgenze.raggiungi(frase, scritto, chiave, ricorda))
    return True


async def _svuota_gruppi(subito: bool = False):
    from . import urgenze

    adesso = time.time()
    for chiave, g in list(_in_attesa.items()):
        if subito or adesso - g["ultimo"] >= ATTESA_GRUPPO:
            recenti = [t for t in _annunciato.get(chiave, []) if adesso - t < PAUSA_STESSA_CHAT]
            vivace = adesso - _vivaci.get(chiave, 0) < 2 * PAUSA_STESSA_CHAT
            if not subito and chiave[0] != "chiamata" and (len(recenti) >= 2 or (vivace and recenti)) \
                    and not urgenze.urgente(" ".join(g["testi"])):  # una cosa urgente non aspetta
                _vivaci[chiave] = adesso
                continue  # chat che scrive di continuo: si aspetta e poi si dicono tutti insieme
            _in_attesa.pop(chiave, None)
            _annunciato[chiave] = recenti + [adesso]
            try:
                await _annuncia(chiave[0], chiave[1], g["testi"], g.get("livello", ""), g.get("riservata", False), g.get("email"))
            except Exception as e:  # noqa: BLE001
                log.warning("Avviso di arrivo non partito: %s", e)


async def ricevuto(arrivo: dict):
    """Una notifica utile appena arrivata: si registra e si raggruppa con le altre della stessa persona."""
    imp = impostazioni()
    tipo_impostazione = "email" if arrivo["tipo"] == "email" else "whatsapp"  # SMS, Telegram… come i messaggi
    if not imp["attivi"] or not imp.get(tipo_impostazione, True):
        return
    # lo stesso WhatsApp arriva due volte se è aperto sul PC e c'è l'app sul telefono: si dice una volta sola
    adesso = time.time()
    # (due chiamate perse di fila hanno lo stesso testo e sono due davvero)
    doppio = 20 if arrivo["tipo"] == "chiamata" else 180
    if any(a.get("mittente") == arrivo["mittente"] and a.get("testo") == arrivo["testo"] and adesso - a.get("ts", 0) < doppio
           for a in ultimi(20)):
        return
    if arrivo["tipo"] == "email":
        from . import posta

        arrivo = posta.giudica_arrivo(arrivo)
        # la stessa email vista dalla notifica (oggetto e anteprima) e dalla casella nel Visore (solo l'oggetto)
        oggetto = arrivo["testo"].lower()[:40]
        if any(a.get("tipo") == "email" and a.get("mittente", "").lower() == arrivo["mittente"].lower()
               and adesso - a.get("ts", 0) < 900 and (a.get("testo", "").lower().startswith(oggetto)
                                                     or oggetto.startswith(a.get("testo", "").lower()[:40]))
               for a in ultimi(30)):
            return
    _registra(arrivo)
    if arrivo["tipo"] == "email":  # «quando arriva un'email da…»: solo gli automatismi dell'utente (automatismi.py)
        from . import automatismi

        await asyncio.to_thread(automatismi.email_arrivata, arrivo)
        from . import offerte, social  # un gioco della lista dei desideri in offerta, un commento su un social

        await asyncio.to_thread(offerte.email_arrivata, arrivo)
        await asyncio.to_thread(social.email_arrivata, arrivo)
    g = _in_attesa.setdefault((arrivo["tipo"], arrivo["mittente"]), {"testi": [], "ultimo": 0.0})
    g["testi"].append(arrivo["testo"])
    g["ultimo"] = time.time()
    if arrivo["tipo"] == "email":  # un gruppo di email della stessa persona conta quanto la più importante
        livelli = ("non_importante", "normale", "importante")
        if livelli.index(arrivo.get("livello", "normale")) >= livelli.index(g.get("livello", "non_importante")):
            g["livello"] = arrivo.get("livello", "normale")
            g["email"] = arrivo
        g["riservata"] = g.get("riservata", False) or bool(arrivo.get("riservata"))


# --- «Mentre eri via»: il riepilogo quando l'utente torna al PC (come Jarvis) ---------------------------------------------
ASSENZA_MINIMA = 15 * 60  # secondi senza tastiera né mouse: era via
ASSENZA_SALUTO = 3 * 3600  # via così a lungo: al ritorno il saluto completo (meteo, impegni, chi ha scritto)
_via_dal: float | None = None


def riepilogo_breve(dal: float, massimo: int = 5, senza: tuple = ()) -> str:
    """«3 messaggi su WhatsApp da Mamma, un'email importante da Luca e 6 email di avvisi e pubblicità»: solo chi e
    quanti, mai i testi. Le email non importanti (e le riservate) si contano senza dire chi le manda."""
    from . import posta

    gruppi: dict[tuple[str, str], int] = {}
    minori = sospette = 0
    for a in ultimi(200, dal=dal):
        if a.get("ts", 0) <= dal and dal:  # stretto: l'orologio di Windows va a scatti di ~15 ms (stesso istante)
            continue
        if a.get("tipo") in senza:
            continue
        if a.get("tipo") == "email":
            a = posta.giudica_arrivo(a)
            if a.get("sospetta"):
                sospette += 1
                continue
            if a.get("livello") != "importante" or a.get("riservata"):
                minori += 1
                continue
        k = (a.get("tipo", ""), a.get("mittente", "")[:40])
        gruppi[k] = gruppi.get(k, 0) + 1
    truffe = f"{sospette} email sospette, forse truffe" if sospette > 1 else "un'email sospetta, forse una truffa" if sospette else ""
    if not gruppi and truffe:
        return truffe + (f", e {minori} di avvisi e pubblicità" if minori else "")
    if not gruppi:
        if minori:
            return (f"{minori} email di avvisi e pubblicità, niente di importante" if minori > 1 else
                    "un'email di avvisi o pubblicità, niente di importante")
        return ""
    parti = []
    for (tipo, mittente), n in sorted(gruppi.items(), key=lambda x: -x[1])[:massimo]:
        if tipo == "chiamata":
            parti.append(f"{n} chiamate perse da {mittente}" if n > 1 else f"una chiamata persa da {mittente}")
        elif tipo in APP_MESSAGGI:
            app = APP_MESSAGGI[tipo][1]
            parti.append(f"{n} messaggi su {app} da {mittente}" if n > 1 else f"un SMS da {mittente}" if tipo == "sms"
                         else f"un messaggio su {app} da {mittente}")
        else:
            parti.append(f"{n} email importanti da {mittente}" if n > 1 else f"un'email importante da {mittente}")
    altri = len(gruppi) - len(parti)
    if altri:
        parti.append(f"altr{'o' if altri == 1 else 'i'} {altri}")
    if truffe:
        parti.append(truffe)
    if minori:
        parti.append(f"{minori} email di avvisi e pubblicità" if minori > 1 else "un'email di avvisi o pubblicità")
    return parti[0] if len(parti) == 1 else ", ".join(parti[:-1]) + " e " + parti[-1]


def da_riassumere_dal(ore: float = 12) -> float:
    """Da quando contare gli arrivi «nuovi» per un riepilogo: dall'ultimo riepilogo, al massimo `ore` fa."""
    return max(_riassunti_fino(), time.time() - ore * 3600)


def segna_riassunti():
    """Tutto quello arrivato fin qui è stato detto (anche un arrivo con l'orario spostato di un millesimo)."""
    elenco = ultimi(1)
    memoria.imposta("arrivi_riassunti_fino", str(max(time.time(), elenco[-1].get("ts", 0) if elenco else 0)))


async def controlla_rientro(fermo: float | None = None):
    """Ogni giro del ciclo: se l'utente era via da 15 minuti e torna a usare il PC, gli dice chi ha scritto nel frattempo."""
    global _via_dal
    from . import telefono_push

    fermo = telefono_push.secondi_senza_toccare() if fermo is None else fermo
    adesso = time.time()
    # anche parlarle è «esserci»: chi le parla senza toccare tastiera e mouse non è via
    parlato = memoria.ultimo_messaggio_utente("pc")  # dal telefono no: lì è davvero via
    if parlato:
        fermo = min(fermo, max(0.0, adesso - parlato))
    if fermo >= ASSENZA_MINIMA:
        if _via_dal is None:
            _via_dal = adesso - fermo
        return
    if _via_dal is None or fermo > 30:
        return
    if adesso - _via_dal >= ASSENZA_SALUTO:  # via per ore: ci pensa il saluto completo (main.saluto_automatico)
        _via_dal = None
        return
    dal, _via_dal = max(_via_dal, da_riassumere_dal()), None
    imp = impostazioni()
    riepilogo = riepilogo_breve(dal)
    if not imp["attivi"] or not riepilogo:
        return
    from . import avvisi, giochi_attivi

    segna_riassunti()
    detto = f"Bentornato. Mentre eri via: {riepilogo}."
    await avvisi.notifica("📨 " + detto, categoria="arrivi", parla=imp["modo"] != "silenzio"
                          and not giochi_attivi.stato.get("pausa"), detto=detto,
                          azioni=[{"etichetta": "📨 Leggimeli", "comando": "Leggimi i messaggi"}],
                          ricorda="[Avviso] Riepilogo di chi ha scritto mentre l'utente era via: i testi sono nello "
                                  "strumento arrivi.")


# --- Il ciclo: le notifiche di Windows ogni 3 secondi ------------------------------------------------------------------
async def _notifiche_windows() -> list[tuple[int, str, list[str]]]:
    from winsdk.windows.ui.notifications import KnownNotificationBindings, NotificationKinds
    from winsdk.windows.ui.notifications.management import UserNotificationListener

    ascoltatore = UserNotificationListener.current
    fuori = []
    for n in await ascoltatore.get_notifications_async(NotificationKinds.TOAST):
        try:
            app = n.app_info.display_info.display_name
        except Exception:  # noqa: BLE001
            app = ""
        try:
            legame = n.notification.visual.get_binding(KnownNotificationBindings.toast_generic)
            testi = [t.text for t in legame.get_text_elements()] if legame else []
        except Exception:  # noqa: BLE001
            testi = []
        fuori.append((n.id, app, testi))
    return fuori


def accesso_consentito() -> bool:
    try:
        from winsdk.windows.ui.notifications.management import UserNotificationListener

        return int(UserNotificationListener.current.get_access_status()) == 1  # 1 = consentito
    except Exception:  # noqa: BLE001
        return False


async def ciclo():
    """Parte con Morgana. Le notifiche già presenti all'avvio non si annunciano (sono vecchie)."""
    if not accesso_consentito():
        log.info("Avvisi di email e WhatsApp: Windows non dà l'accesso alle notifiche (Impostazioni → Privacy → "
                 "Notifiche): resto in attesa")
        return
    try:
        _visti.update(i for i, _, _ in await _notifiche_windows())
    except Exception as e:  # noqa: BLE001
        log.warning("Notifiche di Windows non leggibili: %s", e)
        return
    log.info("Avvisi di email e WhatsApp attivi (%d notifiche già presenti, ignorate)", len(_visti))
    while True:
        await asyncio.sleep(3)
        try:
            for ident, app, testi in await _notifiche_windows():
                if ident in _visti:
                    continue
                _visti.add(ident)
                arrivo = classifica(app, testi)
                if arrivo:
                    await ricevuto(arrivo)
                else:  # le notifiche dei social si tengono da parte, senza dirle (social.py)
                    from . import social

                    await asyncio.to_thread(social.da_notifica, app, testi)
            await _svuota_gruppi()
            await controlla_rientro()
            if len(_visti) > 5000:
                _visti.clear()
                _visti.update(i for i, _, _ in await _notifiche_windows())
        except Exception as e:  # noqa: BLE001
            log.warning("Lettura delle notifiche non riuscita: %s", e)
            await asyncio.sleep(10)
