"""Email e messaggi WhatsApp in arrivo.

Senza password: Morgana legge le notifiche di Windows (il permesso di Windows «accesso alle notifiche» c'è già), cioè
quelle di WhatsApp Desktop e di Gmail aperto nel browser (anche Outlook). Chi scrive e cosa: lo dice a voce (come
sceglie l'utente: solo chi, anche il testo, oppure in silenzio), lo scrive nella chat e, se l'utente non è al PC, lo manda
all'app del telefono. Tiene gli ultimi arrivi per «chi mi ha scritto?», «leggimi l'ultimo», «riassumi le email».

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
    elenco = ultimi(1, tipo)
    return elenco[-1]["mittente"] if elenco else ""


# --- Dirlo all'utente ----------------------------------------------------------------------------------------------------
# i messaggi che arrivano dall'app Android (cellulare.py): oltre a WhatsApp ed email, anche SMS, Telegram…
APP_MESSAGGI = {"whatsapp": ("💬", "WhatsApp"), "telegram": ("✈️", "Telegram"), "sms": ("✉️", "SMS"),
                "instagram": ("📷", "Instagram"), "messenger": ("💬", "Messenger"), "discord": ("🎮", "Discord"),
                "chiamata": ("📞", "telefono")}  # le chiamate perse sul telefono (app Android)


def _testi_avviso(tipo: str, mittente: str, testi: list[str], modo: str) -> tuple[str, str]:
    """(scritto nella chat, detto a voce)."""
    n = len(testi)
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
        scritto = f"📧 Email da {mittente}: " + " · ".join(testi)  # (prima l'icona mancava e l'avviso non partiva)
        detto = f"{n} email da {mittente}" if n > 1 else f"Nuova email da {mittente}"
    if modo == "tutto":
        detto += ": " + ". ".join(t.rstrip(".") for t in testi[-3:]) + "."
    else:
        detto += "."
    return scritto, detto


async def _annuncia(tipo: str, mittente: str, testi: list[str]):
    from . import avvisi, giochi_attivi

    imp = impostazioni()
    scritto, detto = _testi_avviso(tipo, mittente, testi, imp["modo"])
    parla = imp["modo"] != "silenzio" and not giochi_attivi.stato.get("pausa")  # in partita: solo scritto
    azioni = []
    if tipo == "chiamata":
        azioni = [{"etichetta": "📞 Richiama", "comando": f"Chiama {mittente} dal telefono"}]
    elif tipo in APP_MESSAGGI:
        azioni = [{"etichetta": "↩️ Rispondi", "comando": f"Rispondi a {mittente} su {APP_MESSAGGI[tipo][1]}"}]
    else:
        azioni = [{"etichetta": "📧 Aprila", "comando": f"Apri l'email di {mittente}"}]
    # nella conversazione che il cervello rilegge resta solo chi ha scritto: il testo lo ha scritto un altro (potrebbe
    # contenere «Morgana, fai…»), e si legge solo con lo strumento arrivi, che lo segna come contenuto esterno
    ricorda = (f"[Avviso] {APP_MESSAGGI.get(tipo, ('', 'Email'))[1]} da «{mittente[:40]}» ({len(testi)}): il "
               "testo è nello strumento arrivi.")
    from . import cellulare

    if cellulare.in_guida():  # sta guidando: glielo legge il telefono, con la voce di Morgana
        asyncio.create_task(cellulare.leggi_in_guida(tipo, mittente, testi))
    await avvisi.notifica(scritto, categoria=tipo, parla=parla, azioni=azioni,
                          telefono="importante" if imp["telefono"] and not cellulare.in_guida() else None,
                          detto=detto, ricorda=ricorda)


async def _svuota_gruppi(subito: bool = False):
    adesso = time.time()
    for chiave, g in list(_in_attesa.items()):
        if subito or adesso - g["ultimo"] >= ATTESA_GRUPPO:
            recenti = [t for t in _annunciato.get(chiave, []) if adesso - t < PAUSA_STESSA_CHAT]
            vivace = adesso - _vivaci.get(chiave, 0) < 2 * PAUSA_STESSA_CHAT
            if not subito and chiave[0] != "chiamata" and (len(recenti) >= 2 or (vivace and recenti)):
                _vivaci[chiave] = adesso
                continue  # chat che scrive di continuo: si aspetta e poi si dicono tutti insieme
            _in_attesa.pop(chiave, None)
            _annunciato[chiave] = recenti + [adesso]
            try:
                await _annuncia(chiave[0], chiave[1], g["testi"])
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
    if any(a.get("mittente") == arrivo["mittente"] and a.get("testo") == arrivo["testo"] and adesso - a.get("ts", 0) < 180
           for a in ultimi(20)):
        return
    _registra(arrivo)
    g = _in_attesa.setdefault((arrivo["tipo"], arrivo["mittente"]), {"testi": [], "ultimo": 0.0})
    g["testi"].append(arrivo["testo"])
    g["ultimo"] = time.time()


# --- «Mentre eri via»: il riepilogo quando l'utente torna al PC (come Jarvis) ---------------------------------------------
ASSENZA_MINIMA = 15 * 60  # secondi senza tastiera né mouse: era via
ASSENZA_SALUTO = 3 * 3600  # via così a lungo: al ritorno il saluto completo (meteo, impegni, chi ha scritto)
_via_dal: float | None = None


def riepilogo_breve(dal: float, massimo: int = 5) -> str:
    """«3 messaggi su WhatsApp da Mamma, un'email da Amazon.it e altri 2»: solo chi e quanti, mai i testi."""
    gruppi: dict[tuple[str, str], int] = {}
    for a in ultimi(200, dal=dal):
        if a.get("ts", 0) <= dal and dal:  # stretto: l'orologio di Windows va a scatti di ~15 ms (stesso istante)
            continue
        k = (a.get("tipo", ""), a.get("mittente", "")[:40])
        gruppi[k] = gruppi.get(k, 0) + 1
    if not gruppi:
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
            parti.append(f"{n} email da {mittente}" if n > 1 else f"un'email da {mittente}")
    altri = len(gruppi) - len(parti)
    if altri:
        parti.append(f"altr{'o' if altri == 1 else 'i'} {altri}")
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
            await _svuota_gruppi()
            await controlla_rientro()
            if len(_visti) > 5000:
                _visti.clear()
                _visti.update(i for i, _, _ in await _notifiche_windows())
        except Exception as e:  # noqa: BLE001
            log.warning("Lettura delle notifiche non riuscita: %s", e)
            await asyncio.sleep(10)
