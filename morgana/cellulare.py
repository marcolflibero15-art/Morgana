"""L'app Android di Morgana.

L'app (cartella app_telefono, file %LOCALAPPDATA%\\Morgana\\app\\Morgana.apk, scaricabile da /installa) è un'app vera:
icona sua, niente browser intorno, un servizio sempre acceso che resta collegato al PC anche ad app chiusa, e le cose
che una pagina web non può fare:
- non legge le notifiche delle altre app (è il permesso che fa bloccare l'installazione ad Android quando l'app non
  arriva dal Play Store): chi scrive lo sa Morgana sul PC, dalle notifiche di Windows;
- apre le app, chiama, manda SMS, mette sveglie e timer, torcia, volume, musica, batteria, «trova il telefono».

Si collega a /ws/app con lo stesso gettone del telefono collegato con il codice del PC (cookie morgana_app): niente
password, niente account. Le cose che contattano altre persone (chiamate, SMS, risposte) partono solo con il «sì».
"""
import asyncio
import logging
import secrets
import time

log = logging.getLogger("morgana.cellulare")

collegati: dict = {}  # websocket -> {"da", "info"}
_attese: dict[str, asyncio.Future] = {}
_arretrati: list[dict] = []  # gli avvisi che l'app non ha ricevuto: {"quando", "pacchetto"}
ARRETRATI_PER = 40 * 60  # secondi: più vecchi di così non servono più
RICEVUTA_ENTRO = 90  # secondi: oltre, un collegamento ancora in piedi vale come consegnato
NOMI_APP = {"whatsapp": "WhatsApp", "telegram": "Telegram", "sms": "SMS", "email": "email", "instagram": "Instagram",
            "messenger": "Messenger", "discord": "Discord", "chiamata": "chiamata persa"}
RIASSUNTI = ("whatsapp", "telegram", "messaggi", "gmail", "whatsapp business")


def collegato() -> bool:
    return bool(collegati)


def info() -> dict:
    """Il telefono collegato: modello, versione dell'app, permessi accesi (l'ultimo che si è collegato)."""
    if not collegati:
        return {}
    return max(collegati.values(), key=lambda v: v.get("da", 0)).get("info") or {}


async def comanda(azione: str, dati: dict | None = None, attesa: float = 15) -> dict:
    """Un comando all'app del telefono; {"ok", "testo"} come lo dice il telefono."""
    if not collegati:
        return {"ok": False, "testo": "L'app Morgana sul telefono non è collegata (va installata da /installa e aperta "
                                      "una volta, con il codice del PC)."}
    return await _comanda(max(collegati, key=lambda w: collegati[w].get("da", 0)), azione, dati, attesa)


async def _comanda(ws, azione: str, dati: dict | None, attesa: float) -> dict:
    ident = secrets.token_hex(4)
    futuro = asyncio.get_running_loop().create_future()
    _attese[ident] = futuro
    try:
        await ws.send_json({**(dati or {}), "tipo": "comando_telefono", "id": ident, "azione": azione})
        return await asyncio.wait_for(futuro, attesa)
    except (asyncio.TimeoutError, TimeoutError):
        return {"ok": False, "testo": "Il telefono non ha risposto (forse è spento o senza rete)."}
    except Exception as e:  # noqa: BLE001
        log.warning("Comando al telefono non partito: %s", e)
        return {"ok": False, "testo": "Non riesco a raggiungere il telefono."}
    finally:
        _attese.pop(ident, None)


async def avvisa(pacchetto: dict) -> int:
    """Gli avvisi «ad app chiusa» (telefono_push.invia): l'app li mostra come notifiche vere. Il telefono in tasca dorme e il
    collegamento cade anche per mezz'ora: quello che non riceve gli torna appena si ricollega (vedi _tornata)."""
    mandati, diretti = 0, []
    for ws in list(collegati):
        try:
            await ws.send_json(pacchetto)
        except Exception:  # noqa: BLE001
            collegati.pop(ws, None)
            continue
        mandati += 1
        if hasattr(ws, "client_state"):
            diretti.append(ws)
    if not mandati:
        _da_parte(pacchetto)
    elif len(diretti) < mandati:  # via ntfy: il messaggio resta lì finché l'app non lo legge
        _consegnato(pacchetto)
    else:  # un collegamento diretto può essere già morto senza che si veda: serve la ricevuta
        asyncio.create_task(_ricevute(diretti, pacchetto))
    return mandati


async def _ricevute(diretti: list, pacchetto: dict):
    """Dopo l'avviso si chiede all'app chi è: se risponde, ha ricevuto anche quello che c'era prima. Ne basta una."""
    if any(await asyncio.gather(*(_ricevuta(ws) for ws in diretti))):
        _consegnato(pacchetto)
        return
    _da_parte(pacchetto)
    if collegati:  # si è già ricollegata nel frattempo
        await _tornata()


async def _ricevuta(ws) -> bool:
    inizio = time.time()
    domanda = asyncio.create_task(_comanda(ws, "info", None, RICEVUTA_ENTRO))
    try:
        while not domanda.done() and ws in collegati:
            await asyncio.wait({domanda}, timeout=1)
        if domanda.done() and domanda.result().get("ok"):
            return True
        return ws in collegati and time.time() - inizio > RICEVUTA_ENTRO - 2  # muta ma in piedi: ci arriverà
    finally:
        domanda.cancel()


def _domanda_di(pacchetto: dict) -> str:
    """Il codice della domanda (approvazioni.py), se l'avviso ne è una."""
    from . import approvazioni

    m = next((m for a in pacchetto.get("azioni") or [] if (m := approvazioni.COMANDO.fullmatch(a.get("comando") or ""))), None)
    return m.group(2).lower() if m else ""


def _consegnato(pacchetto: dict):
    from . import approvazioni

    if codice := _domanda_di(pacchetto):
        approvazioni.arrivata(codice)


def riserva_arrivata(pacchetto: dict):
    """L'avviso è arrivato come notifica del browser: non serve ridarlo (le domande sì: lì i pulsanti possono non esserci)."""
    pacchetto["riserva"] = True
    _arretrati[:] = [a for a in _arretrati if a["pacchetto"] is not pacchetto]


def _da_parte(pacchetto: dict):
    """Le domande le ricorda approvazioni.py (restano finché non si risponde); gli altri avvisi qui, gli ultimi cinque."""
    from . import approvazioni

    if codice := _domanda_di(pacchetto):
        approvazioni.persa(codice)
        return
    if pacchetto.get("riserva") or any(a["pacchetto"] is pacchetto for a in _arretrati):
        return
    _arretrati.append({"quando": time.time(), "pacchetto": pacchetto})
    del _arretrati[:-5]
    log.info("L'app del telefono è scollegata: l'avviso glielo ridò quando torna")


async def _tornata():
    """L'app si è ricollegata: gli avvisi che si era persa (con l'ora, se sono di prima) e le domande ancora aperte."""
    from . import approvazioni

    adesso, persi = time.time(), _arretrati[:]
    _arretrati.clear()
    for a in persi:
        eta = adesso - a["quando"]
        if eta > ARRETRATI_PER:
            continue
        p = a["pacchetto"]
        if eta > 180 and "·" not in str(p.get("titolo") or ""):
            p = {**p, "titolo": f"{p.get('titolo') or 'Morgana'} · delle {time.strftime('%H:%M', time.localtime(a['quando']))}"}
        await avvisa(p)
    await approvazioni.app_tornata()


def classifica(genere: str, mittente: str, testo: str) -> dict | None:
    """Una notifica del telefono → un arrivo per arrivi.py (None: non è un messaggio di qualcuno)."""
    mittente, testo = (mittente or "").strip(), (testo or "").strip()
    if genere not in NOMI_APP or not mittente or mittente.lower() in RIASSUNTI:
        return None
    return {"tipo": genere, "mittente": mittente[:60], "testo": testo[:600] or "(messaggio)", "da_telefono": True}


async def ricevuto(ws, messaggio: dict):
    """Quello che manda l'app: l'esito di un comando, un messaggio arrivato sul telefono, chi è (modello, permessi)."""
    from . import arrivi

    tipo = messaggio.get("tipo")
    if tipo == "esito_telefono":
        futuro = _attese.get(str(messaggio.get("id")))
        if futuro and not futuro.done():
            futuro.set_result({"ok": bool(messaggio.get("ok")), "testo": str(messaggio.get("testo") or "")[:400],
                               **{k: messaggio[k] for k in ("notifiche", "livello", "in_carica", "permessi") if k in messaggio}})
    elif tipo == "arrivo_telefono":
        arrivo = classifica(str(messaggio.get("genere") or ""), str(messaggio.get("mittente") or ""),
                            str(messaggio.get("testo") or ""))
        if arrivo:
            await arrivi.ricevuto(arrivo)
    elif tipo == "auto":  # il telefono si è collegato (o staccato) dal Bluetooth dell'auto: modalità guida da sola
        guida(bool(messaggio.get("collegata")))
        log.info("Auto %s (%s): modalità guida %s", "collegata" if messaggio.get("collegata") else "staccata",
                 str(messaggio.get("nome") or "")[:40], "accesa" if messaggio.get("collegata") else "spenta")
    elif tipo == "errori_app" and str(messaggio.get("testo") or "").strip():
        salva_errori(str(messaggio["testo"])[-20000:])
    elif tipo == "comando_da_telefono" and str(messaggio.get("testo") or "").strip():
        asyncio.create_task(comando_da_notifica(str(messaggio["testo"])[:300]))
    elif tipo == "calendario" and isinstance(messaggio.get("eventi"), list):
        salva_calendario(messaggio["eventi"])
    elif tipo == "luogo" and messaggio.get("luogo") == "casa":
        await casa_cambiata(bool(messaggio.get("entrato")))
    elif tipo == "batteria_bassa":
        await batteria_bassa(int(messaggio.get("livello") or 0))
    elif tipo == "chiamata_telefono":
        await chiamata_in_arrivo(str(messaggio.get("chi") or "")[:60], str(messaggio.get("app") or ""))
    elif tipo == "promemoria_detto":  # il telefono l'ha già suonato da solo (PC spento): qui non si ripete
        detto_dal_telefono(str(messaggio.get("testo") or ""), float(messaggio.get("quando") or 0))
    elif tipo == "info" and ws in collegati:
        collegati[ws]["info"] = messaggio.get("info") or {}
        log.info("App del telefono collegata: %s", (messaggio.get("info") or {}).get("testo", "?"))
        nuova = versione_pronta()
        attuale = _numero(collegati[ws]["info"].get("versione"))
        if nuova and attuale < nuova:
            if attuale >= 18:  # dalla 1.18 l'app si aggiorna da sola (scarica, controlla la firma, installa sopra)
                await ws.send_json({"tipo": "aggiorna", "versione": nuova})
            else:  # le prime versioni: una notifica, toccandola si scarica
                await ws.send_json({"tipo": "avviso", "titolo": "Morgana", "url": "/installa",
                                    "testo": "C'è una versione nuova dell'app Morgana: tocca qui e premi «Scarica l'app»."})
        await manda_promemoria(forza=True)
        await _tornata()


# --- I promemoria sulla sveglia del telefono ------------------------------------------------------------------------
# Dalla 1.20 l'app mette i promemoria nella sveglia di Android: se all'ora giusta il PC non c'è (spento, o Morgana
# chiusa), suona il telefono da solo (anche «chiamami alle 8», come una telefonata). Il PC le manda la lista dei
# prossimi 30 giorni appena si collega e ogni volta che cambia; quando il PC è collegato li dice lui, come sempre.
PROMEMORIA_DA = 20  # la prima versione dell'app che li sa suonare da sola


def promemoria_per_app() -> list[dict]:
    from . import memoria

    adesso = time.time()
    lista = []
    for i in memoria.impegni_tra(adesso - 60, adesso + 30 * 86400, timer=True):
        if i["testo"].startswith(memoria.SEGNO_COMPITO):
            continue  # un compito programmato lo fa il PC, non è un promemoria da suonare
        testo, chiamata = memoria.impegno_con_chiamata(i["testo"])
        lista.append({"testo": testo[:200], "quando": i["quando"], "ripeti": i.get("ripeti") or "", "chiamata": chiamata})
    return lista[:100]


async def manda_promemoria(forza: bool = False):
    """La lista ai telefoni che sanno suonarla (solo se è cambiata, o `forza` appena si collegano)."""
    import json

    lista = promemoria_per_app()
    impronta = json.dumps(lista, sort_keys=True)
    for ws, dati in list(collegati.items()):
        if _numero((dati.get("info") or {}).get("versione")) < PROMEMORIA_DA:
            continue
        if not forza and dati.get("promemoria") == impronta:
            continue
        try:
            await ws.send_json({"tipo": "promemoria", "lista": lista})
            dati["promemoria"] = impronta
        except Exception:  # noqa: BLE001
            collegati.pop(ws, None)


async def ciclo_promemoria():
    """Ogni 20 secondi: se i promemoria sono cambiati (aggiunti, tolti, detti), la lista nuova va al telefono."""
    while True:
        await asyncio.sleep(20)
        try:
            if collegati:
                await manda_promemoria()
        except Exception:  # noqa: BLE001
            log.exception("Promemoria al telefono non mandati")


def detto_dal_telefono(testo: str, quando: float):
    """Il telefono ha suonato un promemoria da solo: il PC lo segna come detto (e prepara la volta dopo, se si ripete),
    così quando si riaccende non lo ripete («Non ho potuto dirtelo prima…»)."""
    from . import memoria

    if not testo.strip() or quando <= 0:
        return
    i = memoria.impegno_doppione(testo, quando)
    if i and memoria.stato_impegno(i["id"]) in (0, 1):
        memoria.segna_avvisato(i["id"], 2)
        log.info("Promemoria già suonato dal telefono: «%s»", testo[:60])


def salva_errori(testo: str):
    """La «scatola nera» dell'app Android: errori dell'app o della pagina dentro l'app, mandati al collegamento dopo.
    Finiscono in %LOCALAPPDATA%\\Morgana\\app\\errori_app.txt (gli ultimi 100 KB) e nel registro di Morgana."""
    import os
    from pathlib import Path

    cartella = Path(os.environ.get("LOCALAPPDATA", ".")) / "Morgana" / "app"
    try:
        cartella.mkdir(parents=True, exist_ok=True)
        f = cartella / "errori_app.txt"
        vecchio = f.read_text(encoding="utf-8")[-80000:] if f.exists() else ""
        f.write_text(vecchio + testo.rstrip() + "\n", encoding="utf-8")
    except OSError as e:
        log.warning("Errori dell'app non salvati: %s", e)
    righe = [r for r in testo.splitlines() if r.strip()]
    log.warning("L'app del telefono ha avuto %d errori; l'ultimo: %s", sum(1 for r in righe if " v1." in r),
                (righe[-1] if righe else "")[:200])


async def comando_da_notifica(testo: str):
    """Un pulsante di una notifica sul telefono («💡 Spegni tutto»): come se l'utente l'avesse scritto nell'app."""
    from . import approvazioni, cervello, config, telefono_push

    try:
        fatto = await approvazioni.da_comando(testo)  # «✅ Sì» o «❌ No» a una sua domanda
        r = {"testo": fatto} if fatto else await cervello.rispondi(testo, canale="telefono", parlante=config.NOME_UTENTE, livello="proprietario")
        await telefono_push.invia(r.get("testo") or "Fatto.", "importante", forza=True)
    except Exception as e:  # noqa: BLE001
        log.warning("Comando dal pulsante del telefono non riuscito: %s", e)


# --- Modalità guida: i messaggi letti dal telefono con la voce di Morgana ---------------------------------
GUIDA_ORE = 3  # si spegne da sola dopo 3 ore (o arrivando a casa)


def in_guida() -> bool:
    from . import memoria

    try:
        return float(memoria.leggi("guida_fino") or 0) > time.time()
    except ValueError:
        return False


def guida(accesa: bool):
    from . import memoria

    memoria.imposta("guida_fino", str(time.time() + GUIDA_ORE * 3600 if accesa else 0))


async def leggi_in_guida(tipo: str, mittente: str, testi: list[str]):
    """Un messaggio arrivato mentre guidi: la voce di Morgana (fatta sul PC) lo legge dal telefono, la musica si
    abbassa. È solo letto, non passa dal cervello: un testo con dentro «ordini» resta un testo."""
    from . import arrivi, voce

    if not collegato():
        return
    app = arrivi.APP_MESSAGGI.get(tipo, ("", "email"))[1]
    frasi = [t.strip() + ("" if t.strip()[-1:] in ".!?" else ".") for t in testi[-3:] if t.strip()]
    testo = (f"Chiamata persa da {mittente}." if tipo == "chiamata" else
             f"{'Email' if tipo == 'email' else 'Messaggio su ' + app} da {mittente}: " + " ".join(frasi))
    try:
        audio = await voce.sintetizza(testo[:600])
    except Exception as e:  # noqa: BLE001
        log.warning("Voce per la guida non pronta: %s", e)
        return
    if audio:
        await comanda("riproduci", {"url": voce.url_audio(audio)})


def salva_calendario(eventi: list):
    """Gli appuntamenti del calendario del telefono (Google Calendar…): li manda l'app quando si collega, quando
    cambiano e ogni 2 ore. Sono suoi: vanno nel buongiorno e nelle domande sull'agenda."""
    import json

    from . import memoria

    puliti = []
    for e in eventi[:80]:
        if not isinstance(e, dict) or not str(e.get("titolo") or "").strip():
            continue
        try:
            puliti.append({"titolo": str(e["titolo"]).strip()[:120], "inizio": float(e.get("inizio") or 0),
                           "fine": float(e.get("fine") or 0), "tutto_giorno": bool(e.get("tutto_giorno")),
                           "luogo": str(e.get("luogo") or "")[:80]})
        except (TypeError, ValueError):
            continue
    memoria.imposta("calendario_telefono", json.dumps({"quando": time.time(), "eventi": puliti}, ensure_ascii=False))
    log.info("Calendario del telefono: %d appuntamenti nei prossimi 7 giorni", len(puliti))


def eventi_telefono(da: float, a: float) -> list[dict]:
    """Gli appuntamenti del telefono tra due istanti, come gli impegni di Morgana: {"quando", "testo"}.
    Quelli di tutto il giorno valgono per tutto il loro giorno. Vecchi di più di 3 giorni: non si usano."""
    import json

    from . import memoria

    try:
        d = json.loads(memoria.leggi("calendario_telefono") or "{}")
    except ValueError:
        return []
    if time.time() - d.get("quando", 0) > 3 * 86400:
        return []
    fuori = []
    for e in d.get("eventi") or []:
        inizio, fine = e.get("inizio", 0), e.get("fine", 0) or e.get("inizio", 0)
        if e.get("tutto_giorno"):
            if inizio < a and fine > da:
                fuori.append({"quando": max(inizio, da), "testo": f"{e['titolo']} (tutto il giorno)", "telefono": True})
        elif da <= inizio < a:
            fuori.append({"quando": inizio, "testo": e["titolo"] + (f" ({e['luogo']})" if e.get("luogo") else ""),
                          "telefono": True})
    return fuori


def unisci_impegni(impegni: list[dict], da: float, a: float) -> list[dict]:
    """Gli impegni di Morgana + quelli del calendario del telefono, in ordine, senza doppioni (stessa ora e parole
    in comune: «Dentista» messo sia in Morgana sia in Google Calendar si dice una volta)."""
    import re

    tutti = list(impegni)
    for e in eventi_telefono(da, a):
        parole = set(re.findall(r"\w{4,}", e["testo"].lower()))
        doppione = any(abs(i.get("quando", 0) - e["quando"]) < 1800
                       and parole & set(re.findall(r"\w{4,}", str(i.get("testo", "")).lower())) for i in impegni)
        if not doppione:
            tutti.append(e)
    return sorted(tutti, key=lambda x: x.get("quando", 0))


async def casa_cambiata(entrato: bool):
    """Il telefono è entrato nel cerchio di casa o ne è uscito (app Android, Luoghi.kt): come Jarvis.
    Arrivo: la scena «rientro» (se c'è) e il bentornato dal PC, con chi ha scritto nel frattempo.
    Uscita: la scena «uscita» (se c'è); se no, se sono rimaste accese delle luci, un avviso sul telefono."""
    import json

    from . import avvisi, cervello, config, giochi_attivi, memoria, scene, strumenti, telefono_push

    memoria.imposta("dove_marco", json.dumps({"casa": entrato, "quando": time.time()}))
    log.info("L'utente %s casa (dal telefono)", "è arrivato a" if entrato else "è uscito di")
    ctx = strumenti.Contesto("pc", config.NOME_UTENTE, "proprietario")
    try:
        from . import casa_regole

        await casa_regole.evento("arrivo" if entrato else "uscita")  # «quando torno, se è buio, accendi la luce»
    except Exception as e:  # noqa: BLE001
        log.warning("Automazioni della casa: %s", e)
    if entrato:
        guida(False)  # a casa non si guida più
        fatto = await scene.esegui("rientro", ctx) if "rientro" in scene.scene() else ""
        try:
            testo = await cervello.protocollo("rientro")
        except Exception as e:  # noqa: BLE001
            log.warning("Bentornato non preparato: %s", e)
            testo = f"Bentornato, {config.NOME_UTENTE}."
        await avvisi.notifica("🏠 " + (f"{testo} {fatto}".strip()), "rientro",
                              parla=not giochi_attivi.stato.get("pausa"), detto=f"{testo} {fatto}".strip())
        return
    ombrello = await consiglio_ombrello()  # come Jarvis: se piove, l'ombrello prima di allontanarti
    if "uscita" in scene.scene():
        fatto = await scene.esegui("uscita", ctx)
        if fatto or ombrello:
            await telefono_push.invia(" ".join(x for x in (f"🚪 Sei uscito: {fatto}" if fatto else "", ombrello) if x),
                                      "importante", forza=True)
        return
    accesi, _ = await scene.rimasti_accesi("uscita")
    if accesi:
        nomi = ", ".join(scene._nome(d) for d in accesi)
        await telefono_push.invia(f"🚪 Sei uscito e sono rimasti accesi: {nomi}. Li spengo? {ombrello}".strip(),
                                  "importante", forza=True,
                                  azioni=[{"etichetta": "💡 Spegni tutto", "comando": "spegni tutte le luci e le prese"}])
    elif ombrello:
        await telefono_push.invia(ombrello, "importante", forza=True)


async def consiglio_ombrello() -> str:
    """«Prendi l'ombrello» se nelle prossime ore piove a casa (vuoto se non serve o se il meteo non risponde)."""
    from . import config, memoria, servizi

    try:
        p = servizi.pioggia_in_arrivo(await servizi.meteo(memoria.leggi("citta_meteo", config.CITTA_METEO)))
    except Exception:  # noqa: BLE001
        return ""
    if not p:
        return ""
    quando = "piove già" if p["tra_ore"] == 0 else f"verso le {p['ora']} arriva la pioggia"
    return f"☔ Prendi l'ombrello: {quando} ({p['pioggia']}%)."


_ultima_batteria = {"quando": 0.0}
BATTERIA_BASSA = 20


async def batteria_bassa(livello: int):
    """Il telefono è quasi scarico: se l'utente è al PC glielo dice (sul telefono lo vede già)."""
    from . import avvisi, telefono_push

    # certi telefoni dicono «batteria scarica» già al 75%: conta il livello vero
    if livello > BATTERIA_BASSA or telefono_push.lontano_dal_pc() or time.time() - _ultima_batteria["quando"] < 3600:
        return
    _ultima_batteria["quando"] = time.time()
    await avvisi.notifica(f"🔋 Il telefono è al {livello}%: mettilo in carica.", "telefono",
                          detto=f"Il telefono è al {livello} per cento: mettilo in carica.")


_ultima_chiamata: dict = {"chi": "", "quando": 0.0}


async def chiamata_in_arrivo(chi: str, app: str = ""):
    """Squilla il telefono e l'utente è al PC: Morgana lo dice («Ti sta chiamando Mamma sul telefono») e mette in pausa la
    musica del PC, come Jarvis. Se è via non serve (il telefono squilla già)."""
    from . import avvisi, giochi_attivi, musica, telefono_push

    adesso = time.time()
    if not chi or (chi == _ultima_chiamata["chi"] and adesso - _ultima_chiamata["quando"] < 60):
        return
    _ultima_chiamata.update(chi=chi, quando=adesso)
    if telefono_push.lontano_dal_pc():
        return
    dove = " su WhatsApp" if "whatsapp" in app else " su Telegram" if "telegram" in app else " sul telefono"
    testo = f"📞 Ti sta chiamando {chi}{dove}."
    try:
        if await musica._sessione(solo_attive=True):
            await musica.comando("pausa")
            testo += " Ho messo in pausa la musica."
    except Exception as e:  # noqa: BLE001
        log.info("Musica non messa in pausa per la chiamata: %s", e)
    await avvisi.notifica(testo, "chiamata_telefono", parla=not giochi_attivi.stato.get("pausa"),
                          detto=testo.replace("📞 ", ""))


def _numero(versione) -> int:
    """«1.3» → 3 (il numero che sale a ogni creazione dell'app)."""
    try:
        return int(str(versione or "").split(".")[-1])
    except ValueError:
        return 0


def versione_pronta() -> int:
    """La versione dell'app pronta da scaricare su questo PC (0 se non c'è)."""
    import os
    from pathlib import Path

    cartella = Path(os.environ.get("LOCALAPPDATA", "")) / "Morgana"
    try:
        return int((cartella / "app_versione.txt").read_text().strip()) if (cartella / "app" / "Morgana.apk").exists() else 0
    except (OSError, ValueError):
        return 0


def aggiungi(ws, gettone: str = "") -> list:
    """Un collegamento nuovo. Quelli di prima dello stesso telefono sono morti (è caduta la rete): si tolgono e si restituiscono."""
    vecchi = [w for w, d in collegati.items() if gettone and d.get("gettone") == gettone]
    for w in vecchi:
        collegati.pop(w, None)
    collegati[ws] = {"da": time.time(), "info": {}, "gettone": gettone}
    return vecchi


def togli(ws):
    collegati.pop(ws, None)
