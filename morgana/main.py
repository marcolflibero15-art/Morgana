"""Avvio di Morgana: server locale (solo su questo PC), interfaccia, attività in sottofondo."""
import asyncio
import hashlib
import json
import logging
import os
import random
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
import uuid
import wave
import webbrowser
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import httpx
import uvicorn
from fastapi import FastAPI, File, Form, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from . import (abitudini, aggiornamenti_pc, avvia_gioco, movimenti, automatismi, conoscersi, da_sola, lato, mostrami, offerte, regalo, regia, social, spegnimento, umori, app_necessarie, app_su_misura, apprendimento, approvazioni, crescita, dispositivo, arrivi, ascolto, aspetto, avvisi, cad, capacita, capire, carattere, cellulare, cervello,
               chiavi, codice_pc, conoscenze, github_rilasci,
               casa_marche, casa_regole, casa_voce, documenti, domotica,
               frasi, frasi_pronte, funzioni, gioco_aiuto, giochi_attivi, imparare, libreria_giochi, permessi,
               comandi_rapidi,
               computer, concentrazione, config, creativita, cucina, diario, lettura, interprete, llm, lol, memoria, migliorie,
               modello_leggero, pacchetti, programmatore,
               insistenza, musica, ponte, posta, quiz, remoto, ricordi, riservato, salute, scadenze, scene, servizi, settimana, sistema,
               sorveglianze, spese, strumenti,
               telefono_app,
               tasti_rapidi, telecamere, telefono_push, trading, urgenze, utilita, voce, voce_mani)
from . import partita as partita_modulo  # «partita» è anche il nome di variabili qui (le partite di LoL)

try:  # l'orologio Nova è facoltativo (vedi cervello)
    from . import nova
except ImportError:
    nova = None
from .orecchio import SOPRA_MASSIMO, orecchio

# Collegamenti alla finestra dell'app (li imposta app.py): mostrarla quando la si chiama, nasconderla
finestra = {"mostra": None, "nascondi": None}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    handlers=[logging.StreamHandler(), logging.FileHandler(config.DATI / "morgana.log", encoding="utf-8")],
)
log = logging.getLogger("morgana")
for _rumoroso in ("httpx", "httpx2", "httpcore", "primp", "faster_whisper"):
    logging.getLogger(_rumoroso).setLevel(logging.WARNING)
logging.getLogger("pypdf").setLevel(logging.ERROR)  # un PDF un po' rovinato si legge lo stesso
riservato.proteggi_registri()  # nei registri niente chiavi, password, carte o IBAN

# Frasi che Whisper "inventa" quando sente solo rumore
ALLUCINAZIONI = ("amara.org", "sottotitoli", "grazie per la visione", "iscriviti", "grazie a tutti per la visione")
# ...e queste le "sente" nel rumore o nella coda della voce di Morgana: da sole e senza il suo nome si ignorano
INGLESE = {"the", "it's", "you", "and", "is", "to", "of", "this", "that", "for", "my", "get", "right", "let's",
           "what", "with", "your", "are", "was", "time", "off", "like", "just", "don't", "i'm", "we", "they", "yeah"}


ITALIANO = {"il", "lo", "la", "le", "gli", "di", "che", "e", "è", "un", "una", "per", "non", "mi", "ti", "ci", "a",
            "con", "del", "della", "sono", "ma", "se", "come", "cosa", "mettimi", "apri", "metti", "fai", "dimmi"}


def _sembra_inglese(testo: str) -> bool:
    """Audio di un video o di un gioco in inglese: in conversazione non è rivolto a Morgana
    (un titolo inglese dentro una frase italiana, es. «metti Shape of You», invece sì)."""
    parole = re.findall(r"[a-zàèéìòù']+", testo.lower())
    inglesi = sum(p in INGLESE for p in parole)
    return inglesi >= 3 and inglesi / max(len(parole), 1) >= 0.3 and sum(p in ITALIANO for p in parole) <= 1


def contesto_whisper() -> str:
    return f"{config.NOME_UTENTE} parla con Morgana".lower()


FANTASMI = re.compile(r"(grazie( mille| a tutti| a voi| per l'attenzione| per l'ascolto)?|ciao( a tutti)?|"
                      r"buona(sera|notte| giornata| visione)|amen|eh|ah|mh+|ehm)")  # «sì», «no», «ok» no: sono conferme
FRASI_PREVISIONE = {
    "notizie": ("Di solito a quest'ora dai un'occhiata alle notizie. Vuoi che te le legga?", "Leggimi le notizie principali"),
    "meteo": ("A quest'ora di solito controlli il meteo. Vuoi sapere che tempo fa?", "Che tempo fa oggi?"),
    "posta:leggi": ("Di solito a quest'ora controlli la posta. Vuoi che apra la casella e ti dica chi ha scritto?", "Chi mi ha scritto oggi?"),
    "sistema:stato": ("A quest'ora mi chiedi spesso come sta il PC. Vuoi un controllo veloce?", "Come sta il computer?"),
    "salute:stato": ("Vuoi sapere quanto tempo hai passato al computer oggi?", "Quanto tempo ho passato al PC oggi?"),
}
RISPOSTE_CHIAMATA = ["Dimmi!", "Sì?", "Eccomi!", "Ti ascolto."]
_audio_chiamata: dict[str, str] = {}  # preparate all'avvio, così risponde subito quando la chiami
_voce_chiamata: tuple[str, str] = ("", "")  # con quale voce sono state preparate


def url_audio(percorso: Path | None) -> str | None:
    return voce.url_audio(percorso)


async def _prepara_chiamate():
    global _voce_chiamata
    _audio_chiamata.clear()  # anche quando cambia la voce: le vecchie non devono più sentirsi
    if voce.eleven_attiva():
        await voce.prepara_eleven()  # la voce da usare, scelta prima di preparare le frasi
    _voce_chiamata = voce.firma_voce()
    motore, nome = voce.scelta()
    if motore in ("locale", "gemini") and not voce.eleven_attiva():
        await voce.prepara_testi_campioni()  # a Qwen serve il testo di ogni campione di voce
        # aspettiamo che la voce del PC sia pronta sulla scheda video (per Google è la copia della stessa voce)
        await voce.attendi_voce_pc(nome if nome in voce.voci_locali() else config.VOCE_LOCALE, 150)
    for frase in RISPOSTE_CHIAMATA:
        percorso = await voce.sintetizza(frase)
        if percorso:
            _audio_chiamata[frase] = url_audio(percorso)


async def _parti_chiamata(frase: str) -> list[dict]:
    """«Dimmi!»: già pronta dall'avvio, altrimenti detta adesso in diretta. Sempre con la voce di Morgana
    (se nel frattempo la voce è cambiata, ad esempio a voce, quella pronta non vale più)."""
    pronta = _audio_chiamata.get(frase) if _voce_chiamata == voce.firma_voce() else None
    return [{"url": pronta, "testo": frase}] if pronta else await voce.sintetizza_parti(frase)


async def ciclo_previsioni():
    """Apprendimento predittivo: propone le cose che l'utente fa di solito a quest'ora."""
    while True:
        await asyncio.sleep(600)
        try:
            oggi = datetime.now().strftime("%Y-%m-%d")
            for azione in memoria.previsioni():
                chiave = f"suggerito_{azione}_{oggi}_{datetime.now().hour}"
                if azione in FRASI_PREVISIONE and not memoria.leggi(chiave) and not memoria.usato_di_recente(azione, 5400):
                    memoria.imposta(chiave, 1)
                    frase, comando = FRASI_PREVISIONE[azione]
                    await avvisi.notifica(frase, "suggerimento", azioni=[{"etichetta": "Sì, grazie", "comando": comando}])
                    break
        except Exception:
            log.exception("Errore nelle previsioni")


async def esegui_compito(imp: dict):
    """Un compito programmato («ogni mattina alle 8 dimmi meteo e notizie»): a quell'ora Morgana fa davvero la
    richiesta, come se gliela dicesse l'utente, e gli porta il risultato (a voce sul PC, o sul telefono se non c'è).
    Le azioni che vogliono il suo «sì» restano in attesa: da sola non le fa."""
    richiesta = imp["testo"][len(memoria.SEGNO_COMPITO):].strip()
    ritardo = time.time() - imp["quando"]
    if ritardo > 3 * 3600:  # Morgana era spenta a quell'ora: un compito vecchio non serve più
        log.info("Compito programmato saltato (%.0f ore di ritardo): %s", ritardo / 3600, richiesta)
        return
    # la casa a orario («alle 21 chiudi le tapparelle», «alle 7 accendi la macchina del caffè»): in ritardo di più di
    # 20 minuti non si fa (il caffè acceso a mezzogiorno non serve), ma glielo dice
    if ritardo > 1200 and (comandi_rapidi.DOMOTICA.search(comandi_rapidi.pulisci(richiesta))
                           or casa_voce.capisci(comandi_rapidi.pulisci(richiesta), senza_casa=True)
                           or comandi_rapidi.SCENA.search(comandi_rapidi.pulisci(richiesta))):
        log.info("Compito della casa saltato (%.0f minuti di ritardo): %s", ritardo / 60, richiesta)
        await avvisi.notifica(f"Non ho fatto «{richiesta}» alle {datetime.fromtimestamp(imp['quando']):%H:%M}: "
                              "ero spenta. Se serve ancora, dimmelo.", "promemoria", parla=False)
        return
    log.info("Compito programmato: %s", richiesta)
    esito = await cervello.rispondi(richiesta, canale="pc", parlante=config.NOME_UTENTE, livello="proprietario")
    if esito.get("testo"):
        await avvisi.notifica(esito["testo"], "promemoria", telefono="importante", ui=esito.get("ui") or [], ricorda="")


_AVVIATA = time.time()
SALUTO_OGNI = 3 * 3600  # un saluto completo al massimo ogni 3 ore


def saluto_da_fare() -> bool:
    """Il saluto completo (meteo, impegni, chi ha scritto) non è stato fatto nelle ultime ore? Se no lo segna come fatto."""
    try:
        ultimo = float(memoria.leggi("ultimo_saluto") or 0)
    except ValueError:
        ultimo = 0.0
    if time.time() - ultimo < SALUTO_OGNI:
        return False
    memoria.imposta("ultimo_saluto", str(time.time()))
    return True


def modo_saluto() -> str:
    """Come salutare all'accensione: «scritto» (di solito: nella chat, senza parlare né aprire niente), «voce» oppure
    «niente». Si cambia a voce («salutami a voce», «non salutarmi più»: vedi comandi_rapidi)."""
    modo = memoria.leggi("saluto_modo") or "scritto"
    return modo if modo in ("voce", "scritto", "niente") else "scritto"


def ha_appena_parlato(minuti: float = 10) -> bool:
    """L'utente le ha chiesto qualcosa da poco (a voce o scritto, sul PC)?"""
    return any(m["ruolo"] == "user" and time.time() - (m.get("ts") or 0) < minuti * 60
               for m in memoria.cronologia(4, "pc"))


async def saluto_ancora_utile(con_voce: bool) -> bool:
    """Il saluto non fa aspettare niente: appena acceso il PC la sua voce si sta ancora preparando, e il saluto
    aspetta lei (invece di uscire con la voce di riserva) mentre Morgana ascolta già. Se intanto l'utente le ha
    chiesto qualcosa, il saluto non serve più."""
    if con_voce:
        motore, nome_voce = voce.scelta()
        if motore == "locale" and not voce.voce_al_gioco() and not voce.eleven_attiva():
            await voce.attendi_voce_pc(nome_voce, 90)
    if ha_appena_parlato():
        log.info("Saluto saltato: l'utente mi ha già chiesto qualcosa")
        return False
    return True


async def saluto_automatico():
    """Come Jarvis: appena accendi il PC (o quando torni dopo ore lontano), Morgana ti lascia il punto della giornata,
    anche con la finestra chiusa: scritto nella chat, oppure a voce se l'utente l'ha chiesto (modo_saluto). Non durante
    un gioco né con «non disturbare»."""
    from . import arrivi, utilita

    await asyncio.sleep(25)  # intanto si preparano la voce e il resto
    in_arrivo = True  # appena accesa conta come «sei appena arrivato»
    while True:
        try:
            fermo = telefono_push.secondi_senza_toccare()
            if fermo > arrivi.ASSENZA_SALUTO:
                in_arrivo = True
            elif in_arrivo and fermo < 60:
                in_arrivo = False
                modo = modo_saluto()
                if modo != "niente" and not giochi_attivi.in_pausa() and not utilita.in_silenzio("saluto") \
                        and saluto_da_fare() and await saluto_ancora_utile(modo == "voce"):
                    testo = await cervello.benvenuto()
                    log.info("Saluto (%s): %s", modo, testo)
                    await avvisi.notifica(testo, "saluto", parla=modo == "voce", mostra=modo == "voce")
        except Exception:  # noqa: BLE001
            log.exception("Saluto all'accensione non riuscito")
        await asyncio.sleep(15)


def promemoria_scaduto(imp: dict, adesso: float) -> bool:
    """Un promemoria che non vale più la pena dire in ritardo (Morgana era spenta a quell'ora): un timer, un impegno
    che si ripete (l'allenamento di lunedì scorso, detto mercoledì, non serve: c'è già la prossima volta) o uno
    qualsiasi di giorni fa. I compiti programmati hanno la loro regola (esegui_compito)."""
    ritardo = adesso - imp["quando"]
    if ritardo <= 600 or imp["testo"].startswith(memoria.SEGNO_COMPITO):
        return False
    if memoria.e_timer(imp["testo"]):
        return True
    if imp.get("ripeti"):
        return ritardo > 3 * 3600
    return ritardo > 3 * 86400


async def ciclo_promemoria():
    """Gli impegni salvati si annunciano a voce: un quarto d'ora prima (se fissati per tempo) e all'ora giusta.
    Restano nel database, quindi valgono anche dopo un riavvio. Ogni 5 secondi: anche i timer sono puntuali."""
    while True:
        await asyncio.sleep(5)
        try:
            adesso = time.time()
            # «quando ho un evento/impegno mi chiama 2 ore prima e me lo ricorda, se non rispondo
            # mi manda un messaggio su WhatsApp»
            chiamati = set(json.loads(memoria.leggi("impegni_chiamati") or "[]"))
            for imp in memoria.impegni_da_chiamare(adesso):
                if imp["id"] in chiamati:
                    continue
                chiamati.add(imp["id"])
                memoria.imposta("impegni_chiamati", json.dumps(sorted(chiamati)[-300:]))
                asyncio.create_task(_sicuro(chiama_per_impegno(imp), "chiamata per un impegno"))
            if not avvisi.clienti and not telefono_push.attivo():
                continue  # nessuna finestra collegata e niente telefono: li dico appena se ne apre una
            for imp in memoria.impegni_da_preavvisare(adesso):
                memoria.segna_avvisato(imp["id"], 1)
                minuti = max(1, round((imp["quando"] - adesso) / 60))
                testo_imp, _ = memoria.impegno_con_chiamata(imp["testo"])
                await avvisi.notifica(f"Tra {minuti} minuti: {testo_imp}.", "promemoria", telefono="importante")
            for testo_imp, volta in insistenza.da_ripetere(adesso):  # «insisti finché non l'ho fatto»
                await ripeti_promemoria(testo_imp, volta)
            for imp in memoria.impegni_da_avvisare(adesso):
                if promemoria_scaduto(imp, adesso):
                    memoria.segna_avvisato(imp["id"], 2)  # (se si ripete, si prepara comunque la volta dopo)
                    log.info("Promemoria passato da troppo, non lo dico più: «%s» (%s)", imp["testo"][:60],
                             datetime.fromtimestamp(imp["quando"]).strftime("%d/%m %H:%M"))
                    continue
                # in ritardo perché il PC era spento: un paio di minuti di attesa, così l'app del telefono fa in tempo
                # a dire che l'ha già suonato lei (e non si ripete «Non ho potuto dirtelo prima…»)
                if adesso - imp["quando"] > 600 and time.time() - _AVVIATA < 150:
                    continue
                memoria.segna_avvisato(imp["id"], 2)
                if imp["testo"].startswith(memoria.SEGNO_COMPITO):  # un compito programmato: lo fa, non lo ricorda
                    asyncio.create_task(_sicuro(esegui_compito(imp), "compito programmato"))
                    continue
                testo_imp, chiamata = memoria.impegno_con_chiamata(imp["testo"])
                if memoria.e_scadenza(imp["testo"]):
                    await avvisa_scadenza(imp, chiamata)
                    continue
                insiste = insistenza.richiesta(testo_imp)
                if insiste:
                    insistenza.parte(testo_imp, adesso)
                if adesso - imp["quando"] > 600:  # Morgana era spenta: meglio tardi che mai
                    testo = f"Non ho potuto dirtelo prima: {testo_imp}, {strumenti.quando_a_parole(imp['quando'])}."
                else:
                    testo = f"Promemoria: {testo_imp}."
                # fuori casa arriva sul telefono; «chiamami alle 8 per…» suona come una chiamata anche se è al PC
                fatto = [{"etichetta": "✅ Fatto", "comando": "fatto"}] if insiste else None
                await avvisi.notifica(testo + (" Quando l'hai fatto dimmi «fatto»." if insiste else ""), "promemoria",
                                      telefono="chiamata" if chiamata else "importante", azioni=fatto, azioni_telefono=fatto)
        except Exception:
            log.exception("Errore nei promemoria")


async def avvisa_scadenza(imp: dict, chiamata: bool):
    """L'avviso di una scadenza (⏳): la frase si fa adesso («scade domani»), anche se arriva in ritardo. L'ultimo, la
    sera del giorno stesso, è una chiamata se non è al PC; al PC basta dirlo."""
    s = scadenze.di_avviso(imp["id"])
    if not s:  # nel frattempo l'ha fatta o tolta
        return
    testo = f"{scadenze.frase(s)}."
    if chiamata:
        testo += " Se l'hai già fatta dimmelo, così non te lo ricordo più."
    squilla = chiamata and telefono_push.lontano_dal_pc() and time.time() - imp["quando"] < 7200
    fatto = [{"etichetta": "✅ Fatta", "comando": f"Segna come fatta la scadenza {s['cosa']}"}]
    await avvisi.notifica(f"⏳ {testo}", "promemoria", telefono="chiamata" if squilla else "importante", detto=testo, azioni=fatto,
                          azioni_telefono=fatto)


async def ripeti_promemoria(testo: str, volta: int):
    """«Insisti finché non l'ho fatto»: di nuovo, dopo 10, 20 e 40 minuti. L'ultima volta, se non è al PC, squilla."""
    ultima = volta >= len(insistenza.DOPO)
    fatto = [{"etichetta": "✅ Fatto", "comando": "fatto"}]
    squilla = ultima and telefono_push.lontano_dal_pc() and 7 <= datetime.now().hour < 23 and not urgenze.spente()
    await avvisi.notifica(f"{'Ultima volta che te lo dico' if ultima else 'Te lo ricordo ancora'}: {testo}. "
                          "Quando l'hai fatto dimmi «fatto».", "promemoria", telefono="chiamata" if squilla else "sempre",
                          azioni=fatto, azioni_telefono=fatto)


async def chiama_per_impegno(imp: dict):
    """Due ore prima di un impegno: lo dice a voce sul PC e fa squillare l'app del telefono. Se l'utente non risponde
    entro 2 minuti (o il telefono non è collegato) gli scrive su WhatsApp, nella chat con sé stesso. Se invece è al
    PC (tastiera e mouse usati da poco) l'ha già sentito a voce: WhatsApp non serve, e si evita di muovergli il
    mouse mentre lavora (il messaggio si scrive usando l'app WhatsApp del PC)."""
    testo, _ = memoria.impegno_con_chiamata(imp["testo"])
    ora = datetime.fromtimestamp(imp["quando"]).strftime("%H:%M")
    frase = f"Ciao {config.NOME_UTENTE}, ti ricordo che tra due ore, alle {ora}, hai: {testo}."
    # di notte, o se ha detto di non chiamarlo mai, il telefono non squilla: solo il messaggio, che è muto
    zitta = not 7 <= datetime.now().hour < 23 or urgenze.spente()
    log.info("Impegno tra due ore (%s %s): %s", ora, testo[:60], "solo WhatsApp" if zitta else "chiamo il telefono")
    await avvisi.notifica(frase, "promemoria")
    if not zitta and await urgenze.chiama_e_aspetta(frase):
        return
    if not telefono_push.lontano_dal_pc():
        log.info("Chiamata senza risposta, ma l'utente è al PC: niente WhatsApp")
        return
    from . import whatsapp

    try:
        await asyncio.to_thread(whatsapp.invia, "me stesso", f"⏰ Morgana: alle {ora} hai {testo} (tra 2 ore).")
        log.info("Promemoria mandato su WhatsApp (chiamata senza risposta)")
    except Exception as e:  # noqa: BLE001  WhatsApp chiuso, PC bloccato...: resta l'avviso a voce e in chat
        log.warning("Promemoria su WhatsApp non mandato: %s", e)


async def ciclo_pioggia():
    """Come J.A.R.V.I.S.: se nelle prossime ore a casa arriva la pioggia, lo dice prima
    (dalle 7 alle 23, con la finestra collegata, al massimo una volta ogni 4 ore)."""
    await asyncio.sleep(120)
    while True:
        try:
            adesso = datetime.now()
            ultimo = float(memoria.leggi("pioggia_avvisata", 0) or 0)
            if 7 <= adesso.hour <= 22 and avvisi.clienti and time.time() - ultimo > 4 * 3600:
                m = await servizi.meteo(memoria.leggi("citta_meteo", config.CITTA_METEO))
                p = servizi.pioggia_in_arrivo(m, ore=3, soglia=60)
                if p and p["tra_ore"] >= 1:
                    memoria.imposta("pioggia_avvisata", time.time())
                    quando = "tra circa un'ora" if p["tra_ore"] == 1 else f"verso le {p['ora']}"
                    await avvisi.notifica(f"A {m['citta']} {quando} potrebbe piovere ({p['pioggia']} per cento): "
                                          "se esci, prendi l'ombrello.", "meteo")
        except httpx.HTTPError as e:
            log.info("Avviso pioggia: niente meteo adesso (%s), riprovo tra mezz'ora", type(e).__name__)
        except Exception:
            log.exception("Errore nell'avviso pioggia")
        await asyncio.sleep(1800)


async def _sicuro(coroutine, nome: str):
    try:
        await coroutine
    except Exception:
        log.exception("L'attività %s si è fermata", nome)


def apri_finestra():
    """Apre Morgana come finestra-app di Edge (o Chrome), con l'audio sbloccato."""
    url = f"http://127.0.0.1:{config.PORTA}"
    candidati = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    ]
    for exe in candidati:
        if Path(exe).exists():
            subprocess.Popen([exe, f"--app={url}", "--autoplay-policy=no-user-gesture-required",
                              "--window-size=1500,900"])
            return
    webbrowser.open(url)


def _ignora_disconnessioni(loop, contesto):
    """Su Windows, quando il browser chiude una connessione, asyncio stampa errori innocui: li nascondiamo."""
    if isinstance(contesto.get("exception"), (ConnectionResetError, ConnectionAbortedError)):
        return
    loop.default_exception_handler(contesto)


@asynccontextmanager
async def ciclo_vita(app: FastAPI):
    asyncio.get_running_loop().set_exception_handler(_ignora_disconnessioni)
    qui = asyncio.get_running_loop()
    # il riquadro dei social parla dal filo della finestra: i suoi avvisi arrivano alla pagina da questo
    lato.avvisa = lambda d: asyncio.run_coroutine_threadsafe(avvisi.invia_al_pc(d), qui)
    inizio = time.time()
    memoria.inizializza()
    funzioni.prepara()
    funzioni.pagina = lambda: qui.call_soon_threadsafe(lambda: asyncio.create_task(_pagine_nuove()))
    database = time.time() - inizio
    voce.pulisci_audio_vecchi()
    if time.time() - inizio > 2:  # a PC appena acceso il disco è lento: si vede quale dei due ha fatto aspettare
        log.info("Avvio lento: database %.1f s, pulizia dei vecchi audio %.1f s", database,
                 time.time() - inizio - database)
    # in sottofondo: l'impronta della voce di Morgana (per non impararla come se fosse dell'utente) e il riordino
    # dei campioni della voce
    asyncio.get_running_loop().run_in_executor(None, voce.prepara_riconoscimento)
    # e i ricordi che non sono fatti su di lui (richieste del momento, doppioni) vanno da parte
    asyncio.get_running_loop().run_in_executor(None, apprendimento.pulisci_ricordi)
    # ElevenLabs: se la voce passa a quella di riserva (crediti finiti, chiave da sistemare) l'utente lo legge in chat
    spegnimento.segui()  # il conto alla rovescia, se il PC va spento (lo segue anche la sentinella: chi arriva prima)
    voce.avviso_voce = lambda frase: asyncio.create_task(avvisi.notifica(frase, "suggerimento", parla=False))
    attivita = [
        asyncio.create_task(_sicuro(voce.prepara_eleven(), "voce ElevenLabs")),
        # gli aggiornamenti: chi la riceve legge se si è appena aggiornata; chi la pubblica si sente ricordare la
        # versione nuova non ancora pubblicata (al massimo una volta al giorno)
        asyncio.create_task(_sicuro(_messaggi_aggiornamento(), "messaggi dell'aggiornamento")),
        asyncio.create_task(_sicuro(github_rilasci.ciclo_suggerimento(avvisi.notifica), "versione da pubblicare")),
        # il testo dei documenti dell'utente, per cercarci dentro (solo con il PC libero: documenti.py)
        asyncio.create_task(_sicuro(funzioni.a_turno("archivio", documenti.ciclo), "indice dei documenti")),
        asyncio.create_task(_sicuro(salute.ciclo(avvisi.notifica), "salute")),
        asyncio.create_task(_sicuro(sistema.ciclo(avvisi.notifica), "sistema")),
        asyncio.create_task(_sicuro(funzioni.a_turno("giochi", lambda: frasi_pronte.ciclo()), "frasi della partita")),  # gli annunci già detti, per quando gioca
        asyncio.create_task(_sicuro(ciclo_previsioni(), "previsioni")),
        asyncio.create_task(_sicuro(ciclo_promemoria(), "promemoria")),
        asyncio.create_task(_sicuro(funzioni.a_turno("sorveglianze", lambda: sorveglianze.ciclo(avvisi.notifica)), "sorveglianze")),
        asyncio.create_task(_sicuro(ciclo_pioggia(), "avviso pioggia")),
        asyncio.create_task(_sicuro(conoscenze.ciclo(), "novità su misura")),
        asyncio.create_task(_sicuro(funzioni.a_turno("diario", lambda: settimana.ciclo()), "resoconto della settimana")),
        asyncio.create_task(_sicuro(cellulare.ciclo_promemoria(), "promemoria sulla sveglia del telefono")),
        asyncio.create_task(_sicuro(funzioni.a_turno("casa", lambda: casa_regole.ciclo()), "automazioni della casa")),
        asyncio.create_task(_sicuro(saluto_automatico(), "saluto all'accensione")),
        asyncio.create_task(_sicuro(utilita.ciclo_backup(), "backup settimanale")),
        asyncio.create_task(_sicuro(_prepara_chiamate(), "risposte alla chiamata")),
        asyncio.create_task(_sicuro(ciclo_copia_voce(), "copia della voce")),
        asyncio.create_task(_sicuro(funzioni.a_turno("trading", lambda: trading.ciclo(avvisi.notifica)), "trading simulato")),
        asyncio.create_task(_sicuro(funzioni.a_turno("giochi", lambda: lol.ciclo(avvisi.notifica)), "League of Legends")),
        asyncio.create_task(_sicuro(funzioni.a_turno("studio", lambda: concentrazione.ciclo(avvisi.notifica)), "concentrazione")),
        asyncio.create_task(_sicuro(funzioni.a_turno("diario", lambda: diario.ciclo(avvisi.notifica)), "riepilogo della sera")),
        # impara da sola (il profilo dell'utente, riordinato ogni giorno) e prende l'iniziativa (apprendimento.py)
        asyncio.create_task(_sicuro(apprendimento.ciclo_profilo(), "profilo dell'utente")),
        asyncio.create_task(_sicuro(apprendimento.ciclo_iniziativa(), "iniziativa")),
        # le funzioni nuove che impara da sola, secondo quello che serve all'utente (capacita.py)
        asyncio.create_task(_sicuro(capacita.ciclo(), "capacità su misura")),
        # i tasti e le piccole funzioni che aggiunge all'app del telefono (app_su_misura.py)
        asyncio.create_task(_sicuro(app_su_misura.ciclo(), "app su misura")),
        # cosa è cambiato in lei dall'ultima accensione, e le domande che aspettano un sì (crescita.py, approvazioni.py)
        asyncio.create_task(_sicuro(crescita.all_avvio(), "novità dall'ultima accensione")),
        asyncio.create_task(_sicuro(approvazioni.ciclo(), "domande al telefono")),
        # quello che fa da sola a un'ora o quando arriva qualcosa, e quello che nota che l'utente ripete (automatismi.py, abitudini.py)
        asyncio.create_task(_sicuro(funzioni.a_turno("da_sola", automatismi.ciclo), "automatismi")),
        asyncio.create_task(_sicuro(abitudini.ciclo(), "abitudini")),
        # i giochi gratis e gli sconti, e i post programmati (offerte.py, social.py)
        asyncio.create_task(_sicuro(funzioni.a_turno("offerte", lambda: offerte.ciclo()), "giochi gratis e sconti")),
        asyncio.create_task(_sicuro(funzioni.a_turno("social", lambda: social.ciclo()), "post programmati")),
        asyncio.create_task(_sicuro(_funzioni_da_rinnovare(), "funzioni del magazzino")),
        # quello che non serve più va a riposo, e torna quando serve (funzioni.py)
        asyncio.create_task(_sicuro(funzioni.ciclo(), "funzioni a riposo")),
        # email e WhatsApp in arrivo, dalle notifiche di Windows (arrivi.py)
        asyncio.create_task(_sicuro(arrivi.ciclo(), "email e WhatsApp in arrivo")),
        # le email nuove dalla casella di Gmail nel Visore e dalla posta di Gmail collegata (si dicono le importanti)
        asyncio.create_task(_sicuro(posta.sorveglia(), "email nuove")),
        # il programma della scheda video (immagini, video, 3D) non parte più da solo: lo accende chi lo usa, e si
        # chiude da solo dopo 10 minuti senza lavoro
        # modalità gioco: durante le partite la scheda video è del gioco (morgana/giochi_attivi.py)
        asyncio.create_task(_sicuro(giochi_attivi.ciclo(), "modalità gioco")),
        # accanto all'utente mentre gioca: il tasto rapido e le risposte sopra il gioco (morgana/gioco_aiuto.py)
        asyncio.create_task(_sicuro(funzioni.a_turno("giochi", lambda: gioco_aiuto.ciclo()), "aiuto nei giochi")),
        asyncio.create_task(_sicuro(funzioni.a_turno("scene", scene.ciclo), "scene a un'ora precisa")),
        # un progetto appena esportato da un programma di disegno 3D: si può vedere subito in ologramma (cad.py)
        asyncio.create_task(_sicuro(funzioni.a_turno("modelli3d", lambda: cad.ciclo(avvisi.notifica)), "progetti 3D esportati")),
        # la pagina «INSTALLA SU UN ALTRO PC.html» resta uguale alla lista delle app (morgana/app_necessarie.py)
        asyncio.create_task(_sicuro(asyncio.to_thread(app_necessarie.scrivi_pagina), "pagina delle app")),
    ]
    if ascolto.disponibile():
        attivita.append(asyncio.create_task(_sicuro(asyncio.to_thread(ascolto.prepara), "ascolto locale")))
    if config.ASCOLTO_PC:  # nell'app: il microfono lo ascolta il PC, anche a finestra nascosta
        # qualcuno le parla sopra: la sua voce si abbassa subito, mentre si capisce se è una richiesta
        orecchio.quando_sopra = lambda: asyncio.create_task(avvisi.invia_al_pc({"tipo": "abbassa"}))
        coda = orecchio.avvia(asyncio.get_running_loop())
        attivita.append(asyncio.create_task(_sicuro(ciclo_orecchio(coda), "orecchio")))
        attivita.append(asyncio.create_task(_sicuro(ciclo_volume(), "volume")))
    if config.TELEFONO:  # con Tailscale il telefono la trova anche fuori casa
        attivita.append(asyncio.create_task(_sicuro(remoto.ciclo(), "telefono fuori casa")))
    # e anche senza Tailscale: il collegamento diretto e cifrato con l'app (vedi ponte.py)
    attivita += [asyncio.create_task(_sicuro(c, "ponte con il telefono")) for c in ponte.avvia(app)]
    cervelli = [p.nome for p in llm.disponibili()]
    log.info("Morgana è pronta su http://127.0.0.1:%s  |  cervelli: %s", config.PORTA, cervelli or "NESSUNO (vedi impostazioni.txt)")
    if config.APRI_FINESTRA:
        threading.Timer(1.0, apri_finestra).start()
    yield
    for a in attivita:
        a.cancel()


app = FastAPI(title="Morgana", lifespan=ciclo_vita)


class Pagine(StaticFiles):
    async def get_response(self, path: str, scope):
        if path == "assenti.json":  # per il telefono: di cosa non mostrare i tasti
            return JSONResponse({"assenti": sorted(pacchetti.mancanti())}, headers={"Cache-Control": "no-store"})
        vuota = pacchetti.finta(path)  # il file di una funzione che è nel magazzino: vuoto, così la pagina va avanti lo stesso
        return Response(vuota[0], media_type=vuota[1], headers={"Cache-Control": "no-store"}) if vuota else await super().get_response(path, scope)


app.mount("/static", Pagine(directory=config.WEB), name="static")
app.mount("/solo", StaticFiles(directory=config.WEB / "solo", html=True), name="solo")  # Morgana indipendente

# --- I file creati da Morgana o arrivati da fuori: si aprono «isolati» (test di sicurezza) -------------
# Una pagina in /media/ (un'app scritta da Morgana, un file HTML caricato, un'immagine SVG) aperta con «Apri nel
# browser» girava come se fosse Morgana stessa: poteva leggere il codice per collegare un telefono e darle ordini. Ora
# il server dice al browser di aprirla in una sandbox: i programmi funzionano (giochi, calcolatrici, grafici), ma per
# il browser sono un sito estraneo, che non può leggere niente di Morgana né chiederle niente.
ISOLATA = ("sandbox allow-scripts allow-forms allow-modals allow-popups allow-popups-to-escape-sandbox "
           "allow-downloads allow-pointer-lock")
# isolati, i programmi non possono salvare dati nel browser (localStorage): una memoria temporanea al suo posto, così
# non si bloccano (i salvataggi durano finché la pagina è aperta)
_MEMORIA_FINTA = (b"<script>(function(){try{window.localStorage.getItem('_')}catch(e){var f=function(){var m={};return{"
                  b"getItem:function(k){return Object.prototype.hasOwnProperty.call(m,k)?m[k]:null},setItem:function(k,v)"
                  b"{m[k]=String(v)},removeItem:function(k){delete m[k]},clear:function(){m={}},key:function(i){return "
                  b"Object.keys(m)[i]||null},get length(){return Object.keys(m).length}}};try{Object.defineProperty(window,"
                  b"'localStorage',{value:f(),configurable:true});Object.defineProperty(window,'sessionStorage',{value:f(),"
                  b"configurable:true})}catch(_){}}})();</script>")
_TIPI_ATTIVI = ("text/html", "image/svg+xml", "application/xhtml+xml", "application/xml", "text/xml")


class FileIsolati(StaticFiles):
    async def get_response(self, path: str, scope):
        risposta = await super().get_response(path, scope)
        tipo = risposta.headers.get("content-type", "").lower()
        if not tipo.startswith(_TIPI_ATTIVI):
            return risposta
        risposta.headers["Content-Security-Policy"] = ISOLATA
        if tipo.startswith("text/html") and risposta.status_code == 200 and isinstance(risposta, FileResponse):
            if self is PROGETTI_ISOLATI:  # i programmi fatti da Morgana ritrovano quello che avevano salvato
                return Response(programmatore.con_memoria(Path(risposta.path).read_text(encoding="utf-8", errors="replace"), programmatore.dati_salvati(path)),
                                media_type="text/html", headers={"Content-Security-Policy": ISOLATA, "Cache-Control": "no-cache"})
            corpo = Path(risposta.path).read_bytes()
            testa = re.search(rb"<head[^>]*>", corpo[:4096], re.I)
            punto = testa.end() if testa else 0
            return Response(corpo[:punto] + _MEMORIA_FINTA + corpo[punto:], media_type=risposta.media_type or "text/html",
                            headers={"Content-Security-Policy": ISOLATA, "Cache-Control": "no-cache"})
        return risposta


app.mount("/media/generati", FileIsolati(directory=config.GENERATI), name="generati")
app.mount("/media/caricati", FileIsolati(directory=config.CARICATI), name="caricati")
# le app e i programmi che Morgana crea: si vedono funzionare dentro la sua finestra (isolati, vedi sopra)
PROGETTI_ISOLATI = FileIsolati(directory=config.PROGETTI, html=True)
app.mount("/media/progetti", PROGETTI_ISOLATI, name="progetti")

# --- Chi può usare Morgana: questo PC, e i dispositivi collegati con il codice di 6 cifre (vedi telefono_app) -------
LOCALI = {"127.0.0.1", "::1", "localhost", "testclient"}
NOMI_LOCALI = {"127.0.0.1", "localhost", "[::1]", "testserver"}
# intestazioni che mette chi inoltra le richieste (Tailscale e simili): quelle richieste arrivano da fuori
INOLTRI = ("x-forwarded-for", "forwarded", "x-real-ip", "tailscale-user-login", "tailscale-funnel-request",
           "x-forwarded-host", "x-forwarded-proto", "cf-connecting-ip")


def dal_pc(richiesta: Request | WebSocket) -> bool:
    """Solo le richieste fatte da questo PC. Quelle che passano da Tailscale sembrano venire dal PC stesso,
    ma hanno un altro nome e le intestazioni dell'inoltro: per quelle serve il dispositivo collegato col codice."""
    if (richiesta.client.host if richiesta.client else "") not in LOCALI:
        return False
    if any(h in richiesta.headers for h in INOLTRI):
        return False
    return richiesta.headers.get("host", "").rsplit(":", 1)[0].lower() in NOMI_LOCALI


def origine_ok(richiesta: Request | WebSocket) -> bool:
    """Contro i siti malevoli aperti nel browser del PC (test di sicurezza): una pagina qualsiasi su
    internet può far mandare al browser richieste a http://127.0.0.1:8000, che sembrerebbero venire dal PC (e quindi
    dal proprietario): un vocale con un ordine, o il collegamento in diretta per leggere la chat. Il browser però dice
    sempre da quale sito parte la richiesta («Origin»): si accettano solo le pagine di Morgana stessa."""
    origine = richiesta.headers.get("origin")
    metodo = getattr(richiesta, "method", "GET")
    percorso = richiesta.url.path
    if richiesta.headers.get("sec-fetch-site") == "cross-site" and (metodo != "GET" or percorso.startswith(("/api/", "/ws", "/media/"))):
        return False  # aprire il link di Morgana da un altro sito va bene; usarne i comandi no
    if origine is None:
        return True  # non viene da una pagina di un altro sito (stessa pagina, app, programma)
    if origine == "null":
        return False
    from urllib.parse import urlparse

    return urlparse(origine).netloc.lower() == richiesta.headers.get("host", "").lower()


BISCOTTO_APP = "morgana_app"  # il gettone del telefono collegato con il codice del PC (vedi telefono_app)
# senza essere collegati si può solo aprire la pagina che chiede il codice (e mandare il codice)
LIBERI = {"/telefono", "/installa", "/manifest.webmanifest", "/sw.js", "/static/icona.png", "/api/telefono/abbina",
          "/api/versione", "/static/telefono.js", "/static/plancia.js", "/static/leggera.js", "/static/chat_passate.js", "/static/temi.js", "/static/ponte.js",  # il programma della pagina, niente di personale
          "/static/app_su_misura.js", "/static/loghi.js", "/static/lato_tel.js", "/static/su_misura.json", "/static/su_misura_testa.html", "/static/capire.js", "/static/sapere.js", "/static/sapere.json",
          "/static/avatar_vivo.js", "/static/avatar_seduta.js", "/static/viva_facce.js", "/static/viva_scintille.js", "/static/viva_segni.js", "/static/umori.js",
          "/app/Morgana.apk",  # l'app Android: per collegarla serve comunque il codice del PC
          "/app/MorganaAmici.apk",  # la versione per gli amici (da sola, senza PC: niente di personale)
          "/static/come_installare.html", "/static/come_installare.pdf",  # la guida per installarla
          "/guida", "/guida/come_installare.pdf", "/iphone",
          "/app/versione", "/.well-known/assetlinks.json", "/collega"}  # aggiornarsi da sola e il QR (niente di personale)
# la Morgana indipendente («Sono nuovo»): solo file della pagina, senza dati né chiavi dell'utente (le chiavi del nuovo
# utente restano nel suo dispositivo e vanno dritte ai servizi, mai da qui)
LIBERI_CARTELLE = ("/solo/", "/salva/", "/static/viva/")  # /salva: link che valgono dieci minuti per un file solo (vedi api_salva)


def _autorizzato(locale: bool, biscotti) -> bool:
    return locale or telefono_app.dispositivo(biscotti.get(BISCOTTO_APP)) is not None


PAGINE = ("/", "/telefono", "/installa", "/sw.js", "/manifest.webmanifest")


@app.middleware("http")
async def non_c_e(request: Request, call_next):
    """Un indirizzo di una funzione che è nel magazzino: lo dice, invece di rispondere a metà."""
    if quale := pacchetti.di_via(request.url.path):
        return JSONResponse({"assente": quale, "errore": f"«{funzioni.SERIE[quale]['nome']}» adesso non c'è: chiedimela e la aggiungo."}, status_code=404)
    return await call_next(request)


@app.middleware("http")
async def sempre_aggiornata(request: Request, call_next):
    """Le finestre (e l'app sul telefono, anche installata) conservano i file dell'interfaccia: «no-cache» vuol dire
    che a ogni apertura chiedono al PC se sono cambiati (se no il PC risponde «uguali», in un attimo). Così dopo un
    aggiornamento usano sempre quelli nuovi, senza reinstallare niente. Più qualche protezione standard."""
    risposta = await call_next(request)
    percorso = request.url.path
    if percorso.startswith(("/static/", "/solo/")) or percorso in PAGINE:
        risposta.headers["Cache-Control"] = "no-cache"
    elif percorso.startswith("/api/"):
        risposta.headers["Cache-Control"] = "no-store"  # risposte personali: mai salvate da nessuna parte
    if percorso.startswith("/media/") and risposta.headers.get("content-type", "").lower().startswith(_TIPI_ATTIVI):
        risposta.headers["Content-Security-Policy"] = ISOLATA  # anche le risposte che non passano da FileIsolati
    risposta.headers["X-Content-Type-Options"] = "nosniff"
    risposta.headers["Referrer-Policy"] = "no-referrer"
    risposta.headers["X-Frame-Options"] = "SAMEORIGIN"  # nessun altro sito può mettere Morgana dentro una sua pagina
    if request.headers.get("x-forwarded-proto") == "https" or request.url.scheme == "https":
        risposta.headers["Strict-Transport-Security"] = "max-age=31536000"
    return risposta


_versione = {"valore": "", "quando": 0.0}


def versione_web() -> str:
    """Un'impronta dei file dell'interfaccia: cambia quando Morgana viene aggiornata (le finestre si ricaricano)."""
    if time.time() - _versione["quando"] > 10:
        h = hashlib.sha1()
        for f in sorted(config.WEB.rglob("*")):
            # anche il modello VRoid (.vrm): quando l'utente lo mette in web/volto le finestre lo mostrano da sole
            if f.is_file() and f.suffix in (".js", ".html", ".css", ".json", ".webmanifest", ".vrm"):
                st = f.stat()
                h.update(f"{f.relative_to(config.WEB)}|{st.st_mtime_ns}|{st.st_size}".encode())
        _versione.update(valore=h.hexdigest()[:12], quando=time.time())
    return _versione["valore"]


@app.middleware("http")
async def solo_autorizzati(request: Request, call_next):
    if not origine_ok(request):
        log.warning("Richiesta rifiutata: arriva da un altro sito (%s %s, origine %s)", request.method,
                    request.url.path, request.headers.get("origin") or request.headers.get("sec-fetch-site"))
        return PlainTextResponse("Morgana: richiesta rifiutata (arriva da un altro sito).", status_code=403)
    if dal_pc(request):
        return await call_next(request)
    if _autorizzato(False, request.cookies) or request.url.path in LIBERI or \
            request.url.path.startswith(LIBERI_CARTELLE):
        return await call_next(request)
    return PlainTextResponse("Morgana: questo telefono non è collegato. Apri l'app di Morgana e scrivi il codice che "
                             "vedi sul PC (pulsante «📲 Telefono»).", status_code=403)


def ip_rete() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))  # non invia niente: serve solo a sapere l'indirizzo del PC nella rete di casa
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


def indirizzo_telefono() -> str:
    """Con Tailscale acceso: un indirizzo che funziona ovunque (HTTPS se attivo). Altrimenti quello del Wi-Fi di casa."""
    if remoto.stato["https"]:
        return remoto.stato["https"]
    if remoto.stato["acceso"] and remoto.stato["ip"]:
        return f"http://{remoto.stato['ip']}:{config.PORTA}"
    return f"http://{ip_rete()}:{config.PORTA}"


@app.get("/")
async def pagina():
    # app.js e style.css con la "versione" (data dell'ultima modifica): la finestra dell'app non può usare copie
    # vecchie conservate in memoria dopo un aggiornamento
    html = (config.WEB / "index.html").read_text(encoding="utf-8")
    for nome in ("app.js", "style.css"):
        versione = int((config.WEB / nome).stat().st_mtime)
        html = html.replace(f"/static/{nome}\"", f"/static/{nome}?v={versione}\"")
    return Response(html, media_type="text/html; charset=utf-8", headers={"Cache-Control": "no-store"})


@app.get("/telefono")
async def pagina_telefono():
    return FileResponse(config.WEB / "telefono.html", headers={"Cache-Control": "no-store"})


@app.get("/installa")
async def pagina_installa():
    """Il link da dare per installare Morgana: «Ho un codice» (si collega a questo PC) o «Sono nuovo» (Morgana
    indipendente sul dispositivo, con le sue chiavi). Con Morgana chiusa la stessa pagina la dà la sentinella."""
    return FileResponse(config.WEB / "installa.html", headers={"Cache-Control": "no-store"})


@app.get("/iphone")
async def pagina_iphone():
    """Il link corto per l'iPhone: la Morgana indipendente a tutto schermo, come Siri."""
    return RedirectResponse("/solo/?siri=1", status_code=302)


@app.get("/guida")
async def pagina_guida():
    """La guida passo passo per installare l'app (pubblica, come /installa)."""
    return FileResponse(config.WEB / "come_installare.html", headers={"Cache-Control": "no-cache"})


@app.get("/guida/come_installare.pdf")
async def pdf_guida():
    return FileResponse(config.WEB / "come_installare.pdf", media_type="application/pdf")


@app.get("/manifest.webmanifest")
async def manifesto():
    # le icone delle misure che Android vuole per installarla come app dal browser (senza file da scaricare né avvisi);
    # stanno in /solo/, che si apre senza essere collegati (le icone si scaricano senza i biscotti del telefono)
    icone = [{"src": "/solo/icona-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
             {"src": "/static/icona.png", "sizes": "256x256", "type": "image/png", "purpose": "any"},
             {"src": "/solo/icona-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
             {"src": "/solo/icona-maskable.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}]
    return JSONResponse({"id": "/telefono", "name": "Morgana", "short_name": "Morgana", "lang": "it", "start_url": "/telefono",
                         "scope": "/", "display": "standalone", "background_color": "#12041f", "theme_color": "#3b0764",
                         "icons": icone}, media_type="application/manifest+json")


@app.get("/api/telefono")
async def api_info_telefono(request: Request):
    if not dal_pc(request):
        return {"attivo": config.TELEFONO}
    return {"attivo": config.TELEFONO, "indirizzo": f"{indirizzo_telefono()}/telefono",
            "ovunque": remoto.stato["acceso"], "https": bool(remoto.stato["https"]),
            "pubblico": bool(remoto.stato.get("pubblico")), "installa": f"{remoto.stato['https']}/installa"
            if remoto.stato["https"] else "", "tailscale_installato": remoto.stato["installato"],
            "link_https": remoto.stato["link_https"]}


# --- Finestra e ascolto in sottofondo -------------------------------------------------
def _in_disparte(funzione, cosa: str):
    """Le operazioni sulle finestre in un filo a parte: se la finestra è lenta a rispondere, il resto di Morgana
    (ascolto, voce, risposte) non si blocca. Prima un «mostrati» lento fermava tutto anche per 7 secondi."""
    def esegui():
        try:
            funzione()
        except Exception as e:
            log.warning("Non riesco a %s: %s", cosa, e)
    threading.Thread(target=esegui, daemon=True).start()


def _mostra_finestra():
    if finestra["mostra"]:
        _in_disparte(finestra["mostra"], "mostrare la finestra")


# cose che si guardano: se Morgana è in sottofondo, per queste si apre la finestra intera (non basta l'HUD)
VISIVI = {"mappa", "immagine", "video", "modello3d", "codice", "lista", "agenda", "sistema", "tutorial", "trading",
          "spese", "concentrazione", "diario", "lol", "cucina", "lettura", "scheda", "partita", "canzone", "documento",
          "modelli_online", "sorveglianze", "telefono_push", "voci", "chiavi", "app_necessarie", "impostazioni",
          "giochi", "scrivania"}
APRI_FINESTRA = re.compile(r"\b(apriti|aprirti|mostrati|fatti vedere|apri (la tua )?finestra|apri l ?interfaccia)\b", re.I)
_hud_minimo_fino = 0.0


def _mostra_hud_o_finestra(intera: bool = False):
    """Chiamata con il suo nome: in sottofondo compare la piccola icona di Morgana nell'angolo (l'HUD); la finestra
    intera solo se la chiedi («Apriti Morgana») o se c'è qualcosa da guardare. Se la finestra è già aperta non si
    tocca: rimetterla davanti a ogni frase rubava la tastiera al programma che stavi usando."""
    global _hud_minimo_fino
    if intera or not finestra.get("hud"):
        _mostra_finestra()
        return
    if finestra.get("visibile") and finestra["visibile"]():
        return
    _hud_minimo_fino = time.time() + 6  # resta visibile almeno qualche secondo
    try:
        _stato_hud("pensa")
        finestra["hud"]()
    except Exception as e:
        log.warning("Non riesco a mostrare l'HUD: %s", e)


def _vai_in_sottofondo():
    """Ha aperto un'app o un sito: la finestra si toglie di mezzo e l'app resta davanti. Finché Morgana finisce
    di parlare resta la piccola icona nell'angolo."""
    global _hud_minimo_fino
    if not (finestra.get("visibile") and finestra["visibile"]()):
        return
    _hud_minimo_fino = time.time() + 6

    def nascondi_e_hud():
        finestra["nascondi"]()
        if finestra.get("hud"):
            finestra["hud"]()
    _in_disparte(nascondi_e_hud, "andare in sottofondo")


def _dopo_apertura_app():
    """Aperta un'app o un sito: la finestra va in sottofondo e, con la sua figura sulla barra, la finestra nuova
    compare sopra di lei."""
    _vai_in_sottofondo()
    if finestra.get("dopo_apertura"):
        threading.Thread(target=finestra["dopo_apertura"], name="sopra_la_figura", daemon=True).start()


strumenti.al_aprire_app = _dopo_apertura_app
# l'HUD compare solo quando la chiami per nome: promemoria e avvisi si sentono a voce e restano nella chat


_resta = {"si": None, "guarda": 0.0, "libero": True}


def _hud_resta() -> bool:
    """L'utente vuole la sua compagnia sulla barra («resta sulla barra») e adesso non dà fastidio: niente giochi né
    programmi a tutto schermo davanti."""
    if _resta["si"] is None:
        _resta["si"] = memoria.leggi("hud_fissa") == "1"
    if not _resta["si"]:
        return False
    if time.time() > _resta["guarda"]:
        _resta["guarda"] = time.time() + 2.5
        _resta["libero"] = not (finestra.get("schermo_occupato") and finestra["schermo_occupato"]())
    return _resta["libero"]


def _hud_azione(cosa: str, app: str = "") -> str:
    if not finestra.get("hud_azione"):
        return "senza_figura"
    if cosa in ("resta", "non_restare"):
        esito = finestra["hud_azione"](cosa, app)
        if esito == "fatto":
            _hud_fissa(cosa == "resta")
            memoria.imposta("hud_fissa_seduta", "0")
        return esito
    esito = finestra["hud_azione"](cosa, app)
    if cosa in ("siediti_barra", "piedi_barra", "alzati") and esito in ("fatto", "gia_qui") and memoria.leggi("hud_fissa") != "1":
        memoria.imposta("hud_fissa_seduta", "1")  # piccola ci resta; quando torna grande ricompare solo se serve
        _hud_fissa(True)
    elif cosa == "grande" and esito == "fatto" and memoria.leggi("hud_fissa_seduta") == "1":
        memoria.imposta("hud_fissa_seduta", "0")
        _hud_fissa(False)
    return esito


def _hud_fissa(si: bool):
    memoria.imposta("hud_fissa", "1" if si else "0")
    _resta.update(si=si, guarda=0.0)


def _nascondi_hud_se_finito():
    if not finestra.get("hud_visibile"):
        return
    if not finestra["hud_visibile"]():
        if _resta["si"] is not False and not finestra["visibile"]() and _hud_resta():
            _stato_hud("attesa")
            finestra["hud"]()
        return
    if _visore_aperto():
        return  # l'icona resta accanto al Visore finché è aperto
    if _hud_resta() or (finestra.get("mini_chat") and finestra["mini_chat"]()):  # le stanno scrivendo: resta lì
        if time.time() > max(orecchio.parla_fino + 1.5, orecchio.conversazione_fino, orecchio.occupata_fino):
            _stato_hud("attesa")
        return
    adesso = time.time()
    if (adesso > _hud_minimo_fino and adesso > orecchio.parla_fino + 1.5 and adesso > orecchio.conversazione_fino
            and adesso > orecchio.occupata_fino):
        _stato_hud("attesa")
        finestra["nascondi_hud"]()


def _stato_hud(stato: str):
    """L'icona dell'HUD: «ascolto» (azzurra), «pensa» (anelli veloci), «parla» (pulsa), «attesa»."""
    if finestra.get("hud_stato"):
        finestra["hud_stato"](stato)


# --- Visore: in sottofondo, ciò che chiedi (notizie, meteo, mappe, video, siti, posta...) si vede nel riquadro
# laterale invece di aprire tutta la finestra. Resta aperto finché non dici «chiudi il visore».
NEL_VISORE = VISIVI | {"notizie", "meteo", "web", "testo", "youtube"}
_ultimo_visore: list = []


def _visore_aperto() -> bool:
    return bool(finestra.get("visore_visibile") and finestra["visore_visibile"]())


def _in_sottofondo() -> bool:
    return bool(finestra.get("visore")) and not (finestra.get("visibile") and finestra["visibile"]())


async def _mostra_nel_visore(ui: list):
    global _ultimo_visore
    _ultimo_visore = ui
    _in_disparte(finestra["visore"], "aprire il Visore")
    await avvisi.invia_al_pc({"tipo": "visore", "ui": ui})


async def _smista_ui(risposta: dict):
    """Dove si vede ciò che ha chiesto: nella finestra intera se è aperta, nel Visore se Morgana è in sottofondo.
    Toglie dalla risposta ciò che va al Visore (la finestra nascosta non deve aprire anche lei video o mappe)."""
    ui = risposta.get("ui") or []
    if any(u.get("tipo") == "chiudi_visore" for u in ui) and finestra.get("nascondi_visore"):
        _in_disparte(finestra["nascondi_visore"], "chiudere il Visore")
    # mani: le finestre si comandano dal Visore (piccolo, mentre davanti ci sono le altre app); il 3D nella finestra
    # grande; «basta mani» spegne la telecamera ovunque sia accesa
    if any(u.get("tipo") == "mani_stop" for u in ui):
        await avvisi.invia_al_pc({"tipo": "visore", "ui": [{"tipo": "mani_stop"}]})
    finestre_mani = [u for u in ui if u.get("tipo") == "mani" and u.get("modo") == "finestre"]
    if finestre_mani and finestra.get("visore"):
        if finestra.get("visibile") and finestra["visibile"]() and finestra.get("nascondi"):
            _in_disparte(finestra["nascondi"], "lasciare lo schermo alle finestre da comandare")
        await _mostra_nel_visore(finestre_mani)
        risposta["ui"] = ui = [u for u in ui if u not in finestre_mani]
    if any(u.get("tipo") == "mani" for u in ui):  # il 3D tra le mani: serve la finestra grande
        _mostra_finestra()
        return
    if _in_sottofondo():
        visibili = [u for u in ui if u.get("tipo") in NEL_VISORE]
        if visibili:
            await _mostra_nel_visore(visibili)
            risposta["ui"] = [u for u in ui if u.get("tipo") not in NEL_VISORE]
    elif any(u.get("tipo") in VISIVI for u in ui):
        _mostra_finestra()  # una mappa, un'immagine, un programma...: con la finestra aperta, si vedono lì


_YOUTUBE_ID = re.compile(r"(?:youtube\.com/(?:watch\?(?:.*&)?v=|shorts/|embed/|live/)|youtu\.be/)([\w-]{11})")


async def _video_youtube(indirizzo: str) -> str | None:
    """Il video da far partire: quello del link, oppure il primo risultato di una ricerca su YouTube."""
    if trovato := _YOUTUBE_ID.search(indirizzo):
        return trovato.group(1)
    if "youtube.com/results" not in indirizzo or re.search(r"search_query=(&|$)", indirizzo):
        return None  # una ricerca vuota è la home di YouTube: si apre quella
    try:
        async with httpx.AsyncClient(timeout=8, follow_redirects=True,
                                     headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "it-IT,it"}) as c:
            pagina = (await c.get(indirizzo)).text
        primo = re.search(r'"videoRenderer":\{"videoId":"([\w-]{11})"', pagina) or re.search(r'"videoId":"([\w-]{11})"', pagina)
        return primo.group(1) if primo else None
    except Exception as e:
        log.info("Ricerca su YouTube non riuscita: %s", e)
        return None


async def _apri_nel_visore(indirizzo: str, titolo: str = "") -> bool:
    """Per gli strumenti: un sito o la posta, chiesti con Morgana in sottofondo, si aprono nel Visore.
    Un video di YouTube (anche «cerca X su YouTube») parte subito sulla pagina di YouTube, ridotta al solo video
    (il lettore "incorporato" alcuni video non li fa vedere)."""
    if not _in_sottofondo() or not finestra.get("visore_web"):
        return False
    if "youtu" in indirizzo and (video := await _video_youtube(indirizzo)):
        indirizzo = f"https://www.youtube.com/watch?v={video}"
        memoria.imposta("ultimo_video", video)  # «riassumimi questo video»
    _in_disparte(lambda: finestra["visore_web"](indirizzo), "aprire il sito nel Visore")
    return True


async def _pagina_visore() -> dict:
    """Cosa mostra il Visore (per «leggimi questa pagina», «riassumi questo video»); {} se è chiuso."""
    funzione = finestra.get("pagina_visore")
    if not funzione:
        return {}
    try:
        return await asyncio.wait_for(asyncio.to_thread(funzione), 8) or {}
    except Exception as e:
        log.info("Pagina del Visore non letta: %s", e)
        return {}


async def _casella_visore() -> dict:
    """La casella di Gmail aperta nel Visore, letta dalla pagina (posta.py); {} se è chiuso o mostra altro."""
    funzione = finestra.get("casella_visore")
    if not funzione:
        return {}
    try:
        return await asyncio.wait_for(asyncio.to_thread(funzione), 8) or {}
    except Exception as e:
        log.debug("Casella del Visore non letta: %s", e)
        return {}


async def _testo_dal_visore(indirizzo: str) -> dict:
    """Pagine che non si lasciano leggere da sole (Wikipedia, siti fatti di JavaScript): si aprono nel Visore, che è
    un browser vero, e il testo si prende da lì."""
    apri = finestra.get("visore_web")
    if not apri:
        return {}
    _in_disparte(lambda: apri(indirizzo), "aprire la pagina da leggere")
    for _ in range(15):
        await asyncio.sleep(1)
        pagina = await _pagina_visore()
        if pagina.get("pronta") and pagina.get("indirizzo") and len(pagina.get("testo", "")) > 200:
            return pagina
    return {}


def _cosa_nel_visore() -> str:
    """L'indirizzo che mostra il Visore ("morgana" per le sue pagine), "" se è chiuso. Veloce: niente finestre."""
    funzione = finestra.get("indirizzo_visore")
    try:
        return funzione() if funzione else ""
    except Exception:
        return ""


def _e_quello(nome: str, indirizzo: str) -> bool:
    """«YouTube», «la posta», «gmail», «la mappa»... è ciò che mostra il Visore?"""
    nome = re.sub(r"[^a-z]", "", nome.lower())
    if not nome:
        return True
    alias = {"posta": "mail", "email": "mail", "gmail": "mail", "mappa": "maps", "mappe": "maps", "video": "youtube"}
    return alias.get(nome, nome) in indirizzo.lower() or nome in indirizzo.lower()


async def _chiudi_nel_visore(nome: str = "") -> bool:
    """«Chiudi YouTube», «chiudi la posta»: se è quello che c'è nel Visore, si chiude il Visore (e il video si ferma)."""
    cosa = _cosa_nel_visore()
    if not cosa or not finestra.get("nascondi_visore"):
        return False
    pulito = re.sub(r"[^a-z]", "", nome.lower())
    if cosa == "morgana":  # le sue pagine (notizie, meteo...): solo se si nominano loro, non «chiudi Steam»
        if pulito not in {"", "visore", "hud", "hood", "ud", "riquadro", "notizie", "meteo", "mappa", "ricetta",
                          "lettura", "pannello", "spese", "diario", "trading"}:
            return False
    elif not _e_quello(nome, cosa):
        return False
    _in_disparte(finestra["nascondi_visore"], "chiudere il Visore")
    return True


async def _video_numero(n: int) -> str:
    funzione = finestra.get("video_numero")
    if not funzione:
        return ""
    try:
        return await asyncio.wait_for(asyncio.to_thread(funzione, n), 8) or ""
    except Exception as e:
        log.info("Video %d del Visore non trovato: %s", n, e)
        return ""


async def _misura_visore(fattore: float) -> str:
    """«Più grande» / «più piccola» / «misura normale» per ciò che mostra il Visore ("" se è chiuso)."""
    funzione = finestra.get("misura_visore")
    if not funzione:
        return ""
    try:
        return await asyncio.wait_for(asyncio.to_thread(funzione, fattore), 5) or ""
    except Exception as e:
        log.info("Misura del Visore non cambiata: %s", e)
        return ""


async def _partita_finita(avviso: str | None, dati: dict | None):
    """L'allenatore di partite: un avviso («le foto vengono nere»), oppure la partita da analizzare in sottofondo;
    quando il resoconto è pronto Morgana dice com'è andata e mette il pulsante per vederlo."""
    from . import partita

    if avviso:
        await avvisi.notifica(avviso, "partita")
        return
    try:
        resoconto = await partita.analizza(dati)
    except Exception as e:
        log.warning("Analisi della partita non riuscita: %s", e)
        await avvisi.notifica(f"Non sono riuscita ad analizzare la partita: {e}.", "partita")
        return
    await avvisi.notifica(f"{resoconto['detto']} Ti ho preparato l'analisi con i momenti migliori e gli errori.",
                          "partita", azioni=[{"etichetta": "🎮 Vedi l'analisi",
                                              "comando": "Mostrami l'analisi della partita"}])


strumenti.misura_visore = _misura_visore
comandi_rapidi.misura_visore = _misura_visore
partita_modulo.al_termine = _partita_finita
strumenti.apri_nel_visore = _apri_nel_visore
strumenti.mostra_finestra = lambda: _mostra_hud_o_finestra(intera=True)
strumenti.pagina_visore = _pagina_visore
posta.casella_visore = _casella_visore
posta.indirizzo_visore = _cosa_nel_visore
strumenti.testo_dal_visore = _testo_dal_visore
strumenti.chiudi_nel_visore = _chiudi_nel_visore
strumenti.video_numero = _video_numero
comandi_rapidi.cosa_nel_visore = _cosa_nel_visore
comandi_rapidi.video_numero = _video_numero
# la figura 3D seduta sulla barra delle app (vedi app.py): cammina e cambia grandezza; False se non c'è
comandi_rapidi.hud_sposta = lambda dove: bool(finestra.get("hud_sposta") and finestra["hud_sposta"](dove))
comandi_rapidi.hud_grandezza = lambda f: bool(finestra.get("hud_grandezza") and finestra["hud_grandezza"](f))
comandi_rapidi.hud_azione = _hud_azione
comandi_rapidi.finestra_misura = lambda h, f: bool(finestra.get("finestra_misura") and finestra["finestra_misura"](h, f))
# «spostati sull'altro schermo»: senza la finestra dell'app (Morgana nel browser) non c'è niente da spostare
comandi_rapidi.sposta_su_schermo = lambda h, q: (finestra["sposta_su_schermo"](h, q) if finestra.get("sposta_su_schermo")
                                                 else {"ok": False})
def _figura_barra(azione: str):
    if azione.startswith("piu_"):
        return comandi_rapidi.hud_grandezza(1.25 if azione == "piu_grande" else 0.8)
    if azione in strumenti.AZIONI_FIGURA:
        return comandi_rapidi.hud_azione(azione)
    return comandi_rapidi.hud_sposta(azione)


strumenti.figura_barra = _figura_barra
voce.diretta_iniziata = lettura.iniziato  # la lettura ad alta voce sa a che paragrafo è arrivata


@app.get("/api/hud_viva")
async def api_hud_viva(request: Request):
    """La finestra del PC chiede dove mandare la figura piccola disegnata dal vivo (hud_viva.py). Solo da questo PC."""
    return finestra["hud_viva"]() if dal_pc(request) and finestra.get("hud_viva") else {}


@app.get("/api/visore/ultimo")
async def api_visore_ultimo():
    """La pagina del Visore, appena caricata, chiede cosa mostrare."""
    return {"ui": _ultimo_visore}


@app.post("/api/visore/sito")
async def api_visore_sito(dati: dict):
    """Un articolo (o un altro link) toccato nel Visore: si apre lì dentro."""
    indirizzo = str(dati.get("url") or "")
    if indirizzo.startswith(("http://", "https://")) and finestra.get("visore_web"):
        _in_disparte(lambda: finestra["visore_web"](indirizzo), "aprire il sito nel Visore")
    return {"ok": True}


@app.post("/api/visore/chiudi")
async def api_visore_chiudi():
    if finestra.get("nascondi_visore"):
        _in_disparte(finestra["nascondi_visore"], "chiudere il Visore")
    return {"ok": True}


@app.get("/api/schermo_intero")
async def api_come_finestra(request: Request):
    """La pagina appena aperta chiede com'è la sua finestra (dopo un riavvio può essere ancora a tutto schermo)."""
    return {"finestra": bool(finestra.get("intero")) and dal_pc(request), "intero": bool(finestra.get("e_intero") and finestra["e_intero"]())}


@app.post("/api/schermo_intero")
async def api_schermo_intero(request: Request):
    """F11: la finestra di Morgana a tutto schermo e ritorno. Nel browser ci pensa la pagina da sola."""
    if not dal_pc(request):
        return JSONResponse({"errore": "solo dal PC"}, status_code=403)
    if not finestra.get("intero"):
        return {"finestra": False, "intero": False}
    si = (await request.json()).get("si")
    return {"finestra": True, "intero": await asyncio.to_thread(finestra["intero"], si if isinstance(si, bool) else None)}


async def _schermo_intero(si: bool) -> bool:
    """A voce, o dal telefono: la finestra viene davanti e la pagina cambia vestito insieme a lei (web/grande.js)."""
    if not finestra.get("intero"):
        return False
    if si:
        _mostra_finestra()
    await avvisi.invia_al_pc({"tipo": "schermo_intero", "si": si})
    return True


comandi_rapidi.schermo_intero = _schermo_intero
comandi_rapidi.finestra_visibile = lambda: bool(finestra.get("visibile") and finestra["visibile"]())
comandi_rapidi.e_intero = lambda: bool(finestra.get("e_intero") and finestra["e_intero"]())


@app.post("/api/mostra")
async def api_mostra(request: Request):
    # nel registro, per capire se «apriti sul computer» dal telefono è arrivato
    log.info("Finestra mostrata (chiesta %s)", "dal PC" if dal_pc(request) else "dal telefono")
    _mostra_finestra()
    return {"ok": True}


@app.post("/api/pc")
async def api_pc(request: Request, dati: dict):
    """Spegnere o riavviare il PC dal telefono (le stesse richieste le capisce la sentinella, quando Morgana è chiusa)."""
    return await asyncio.to_thread(spegnimento.richiesta, dati, "pc" if dal_pc(request) else "telefono")


@app.post("/api/nascondi")
async def api_nascondi():
    if finestra["nascondi"]:
        finestra["nascondi"]()
    return {"ok": True}


@app.get("/api/ascolto")
async def api_stato_ascolto():
    return {"attivo": orecchio.attivo, "microfono": orecchio.microfono, "pc": config.ASCOLTO_PC}


@app.post("/api/ascolto")
async def api_imposta_ascolto(dati: dict):
    orecchio.attivo = bool(dati.get("attivo", True))
    memoria.imposta("ascolto_attivo", "si" if orecchio.attivo else "no")
    return {"attivo": orecchio.attivo}


@app.post("/api/ascolta_ora")
async def api_ascolta_ora():
    """Pulsante «Parla»: per qualche secondo ascolta senza bisogno di dire «Morgana»."""
    orecchio.conversazione_fino = time.time() + 10
    return {"ok": True}


def _togli_parola_attivazione(testo: str) -> str:
    parola = re.escape(config.PAROLA_ATTIVAZIONE[:6])
    return re.sub(rf"^\W*(ehi|hey|ok|ciao|apriti|aprirti|apri|svegliati)?\W*{parola}\w*\W*(apriti\W*)?", "",
                  testo, flags=re.I).strip() or testo


async def _invia_chiamata():
    frase = random.choice(RISPOSTE_CHIAMATA)
    log.info("Mi hanno chiamata: rispondo «%s» e ascolto", frase)
    _stato_hud("ascolto")
    orecchio.parla_fino = time.time() + 3
    orecchio.conversazione_fino = time.time() + config.CONVERSAZIONE_SECONDI
    await avvisi.invia_al_pc({"tipo": "risposta_vocale", "attivata": True, "testo": frase,
                                "audio_parti": await _parti_chiamata(frase)})


async def gestisci_frase(audio, per_me: bool = False):
    """Una frase sentita dal microfono del PC. `per_me`: si sa già che è per lei (l'ha interrotta per dirgliela)."""
    if telefono_push.in_chiamata():
        # L'utente sta parlando con Morgana nella chiamata sul telefono: se è vicino al PC, il microfono del PC lo sente
        # anche lui, a pezzi, e risponderebbe due volte. Le sue frasi arrivano già dal telefono.
        return
    interpretando = interprete.attivo("pc")  # interprete: ogni frase si traduce, senza bisogno di «Morgana»
    conversazione = orecchio.in_conversazione() or interpretando
    lingua_sentita = None
    inizio = time.time()
    locale = None
    if not conversazione:
        # prima si controlla sul PC se c'è il nome di Morgana: se no, niente esce dal computer
        locale = await asyncio.to_thread(ascolto.trascrivi, audio)
        if not ascolto.contiene_parola(locale):
            return
        log.info("Parola di attivazione sentita: %s", codice_pc.maschera(locale))
        orecchio.occupata_fino = time.time() + 20
        await asyncio.to_thread(musica.abbassa_altri)  # come Jarvis: la musica si abbassa mentre la chiami
        # comandi immediati («Morgana, prossima canzone»): se il primo ascolto è già chiaro, niente attese online
        rapido = comandi_rapidi.riconosci(locale) if ascolto.contiene_nome_preciso(locale) else None
        if rapido and await _esegui_rapido(rapido, inizio):
            return
    # risposta immediata «Sì?» solo se il nome è chiaro già al primo ascolto; altrimenti decide la trascrizione precisa
    if locale is not None and ascolto.solo_parola(locale) and ascolto.contiene_nome_preciso(locale):
        _mostra_hud_o_finestra(intera=bool(APRI_FINESTRA.search(locale)))  # «Apriti Morgana»: la finestra intera
        await _invia_chiamata()
        return
    temporaneo = config.CARICATI / f"voce_{uuid.uuid4().hex[:8]}.wav"
    with wave.open(str(temporaneo), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes((audio * 32767).astype("int16").tobytes())
    t_nome = time.time()
    # chi sta parlando si scopre mentre si trascrive (in parallelo: qualche decimo di secondo in meno)
    chi_lavoro = asyncio.create_task(asyncio.to_thread(voce.identifica, temporaneo))
    try:
        if interpretando:  # la lingua la riconosce Whisper: italiano o quella dell'altra persona
            testo, lingua_sentita = await interprete.trascrivi(temporaneo, audio)
        else:
            testo = await _trascrivi_bene(temporaneo, audio, locale)
        testo = _togli_eco_iniziale(testo or "")
        t_trascritto = time.time()
        pulito = (testo or "").strip().lower()
        # con l'interprete «grazie», «ciao» e le frasi in inglese sono vere: si tolgono solo rumore ed eco
        fantasma = interprete.da_ignorare(testo) if interpretando else conversazione and (
            FANTASMI.fullmatch(" ".join(re.sub(r"[^\w\s']", " ", pulito).split()))
            or _sembra_inglese(pulito) or pulito.rstrip(".").strip() == contesto_whisper())
        # («basta interprete» detto dall'utente non è un'eco, anche se Morgana l'ha appena detto nelle istruzioni)
        eco = _e_eco(testo) and not (interpretando and interprete.e_comando(testo))
        if len(pulito) < 2 or any(a in pulito for a in ALLUCINAZIONI) or fantasma or eco:
            log.info("Ignorata: %s", codice_pc.maschera(testo))
            orecchio.occupata_fino = 0.0  # se aveva abbassato la musica, torna su
            return
        if not conversazione and not ascolto.contiene_nome_preciso(testo):
            # il primo ascolto (veloce, sul PC) aveva creduto di sentire il nome, quello preciso no: falso allarme
            log.info("Falso allarme, il nome non c'era: %s", codice_pc.maschera(testo))
            orecchio.occupata_fino = 0.0
            return
        # solo ora che è una frase vera (e, senza conversazione, con il nome): si mostra e "pensa"
        _mostra_hud_o_finestra(intera=bool(APRI_FINESTRA.search(testo)))
        await avvisi.invia_al_pc({"tipo": "ascolto", "stato": "pensa"})
        if not conversazione and ascolto.solo_parola(testo):
            await _invia_chiamata()
            return
        chi = await chi_lavoro
    finally:
        if not chi_lavoro.done():  # il file serve finché il riconoscimento non ha finito
            try:
                await chi_lavoro
            except Exception:
                pass
        temporaneo.unlink(missing_ok=True)
    visibile = codice_pc.maschera(testo)  # il codice del PC detto a voce non si scrive da nessuna parte
    log.info("Ho capito%s: %s", f" ({chi['nome']}, voce {chi['punteggio']})" if chi else "", visibile)
    # (con l'interprete no: la voce dell'altra persona non somiglia a nessuna di quelle registrate)
    if (conversazione and not interpretando and chi and chi["punteggio"] < 0.25 and not chi.get("corta")
            and not ascolto.contiene_nome_preciso(testo)):
        # non somiglia a nessuna voce umana registrata (né a una persona vicina): rumore, musica, Whisper che inventa
        log.info("Non sembra una persona che le parla (somiglianza %.2f): ignoro", chi["punteggio"])
        await avvisi.invia_al_pc({"tipo": "ascolto", "stato": "riposo"})
        return
    if len(testo.split()) >= 2:  # una frase vera (non un «grazie» che Whisper sente nel fruscio): la voce si impara
        await asyncio.to_thread(voce.impara_frase, chi)
    # senza il suo nome in conversazione, o con il nome solo in mezzo alla frase, potrebbe non essere per lei:
    # decide il cervello. Non quando l'ha appena interrotta per dirglielo, o quando risponde a una sua domanda o
    # continua il discorso («no, te lo sto chiedendo», «sì, quello»)
    forse_non_per_me = not ascolto.nome_in_chiamata(testo) if not conversazione else not ascolto.contiene_parola(testo)
    if forse_non_per_me and (per_me or (conversazione and not interpretando and _continua_il_discorso(testo, chi))):
        forse_non_per_me = False
    if gioco_aiuto.arrivata_una_frase():  # ha premuto il tasto sopra il gioco: è per lei
        forse_non_per_me = False
    testo = _togli_parola_attivazione(testo)
    # una voce che non conosce, in una frase vera: se la ricorda, e dopo qualche volta chiede come si chiama
    voce_nuova = None
    if (not interpretando and chi and chi.get("impronta") is not None and chi.get("durata", 0) >= 1.2
            and visibile == testo):
        voce_nuova = await asyncio.to_thread(voce.ricorda_voce_nuova, chi.pop("impronta"), testo)
    gioco_aiuto.comando(testo)  # con un gioco davanti: nella lista dei comandi, in corso
    t_pensa = time.time()
    risposta = await cervello.rispondi(testo, canale="pc", parlante=chi["nome"] if chi else config.NOME_UTENTE,
                                       livello=chi["livello"] if chi else "proprietario",
                                       forse_non_per_me=forse_non_per_me, voce_nuova=voce_nuova,
                                       lingua_sentita=lingua_sentita,
                                       sentito_anche=None if interpretando else _primo_ascolto_diverso(locale, testo))
    t_risposta = time.time()
    if not risposta.get("solo_gesto"):  # la faccia del gesto chiesto resta quella
        umori.reagisci(testo, risposta.get("testo"))
    if risposta.get("silenzio"):
        log.info("Non era rivolta a me: resto zitta (%.1fs)", t_risposta - t_pensa)
        gioco_aiuto.lascia_stare()
        orecchio.occupata_fino = 0.0
        await avvisi.invia_al_pc({"tipo": "ascolto", "stato": "riposo"})
        return
    if not risposta.get("aiuto_gioco"):  # con un gioco davanti la risposta si legge anche sopra il gioco
        gioco_aiuto.dice("" if risposta.get("solo_gesto") else risposta.get("testo") or "", testo, risposta.get("rapido"))
    if risposta.get("rapido") in comandi_rapidi.MUSICALI:  # musica/volume: la musica torna su appena ha risposto
        orecchio.conversazione_breve = True
    await _smista_ui(risposta)  # finestra intera se è aperta, Visore se Morgana è in sottofondo
    pacchetto = {"tipo": "risposta_vocale", "trascrizione": visibile, **await _completa(risposta, True),
                 "chi": chi["nome"] if chi else None}  # nella chat: chi ha parlato
    log.info("Tempi: controllo nome %.1fs | trascrizione %.1fs | chi parla %.1fs | cervello %.1fs | voce pronta %.1fs | "
             "totale %.1fs", t_nome - inizio, t_trascritto - t_nome, t_pensa - t_trascritto, t_risposta - t_pensa,
             time.time() - t_risposta, time.time() - inizio)
    orecchio.parla_fino = time.time() + 3  # la finestra dirà quando ha finito di parlare
    orecchio.conversazione_fino = time.time() + (3 if orecchio.conversazione_breve else config.CONVERSAZIONE_SECONDI + 20)
    orecchio.occupata_fino = 0.0
    await avvisi.invia_al_pc(pacchetto)


# --- Registrare una voce dal microfono del PC -------------------------------------------
# Lo stesso microfono, senza i filtri del browser, con cui Morgana ascolta di solito: così il confronto
# tra la voce registrata e quella che sente dopo è giusto (dal browser il riconoscimento sbagliava spesso).
FRASI_PER_REGISTRARE = 3
_registrazione: dict | None = None


@app.get("/api/voci_pc")
async def api_stato_registrazione():
    return {"sentite": len(_registrazione["campioni"]) if _registrazione else 0, "attiva": bool(_registrazione)}


@app.post("/api/voci_pc")
async def api_registra_voce_pc(dati: dict):
    global _registrazione
    nome, livello = (dati.get("nome") or "").strip(), dati.get("livello", "ospite")
    if not nome:
        return {"errore": "Scrivi prima il nome."}
    if not voce.riconoscimento_disponibile():
        return {"errore": "Il riconoscimento delle voci non è installato (vedi GUIDA)."}
    if not (config.ASCOLTO_PC and orecchio.attivo):
        return {"errore": "L'ascolto dal microfono del PC è spento: accendilo con 👂 e riprova."}
    _registrazione = {"campioni": [], "pronto": asyncio.Event()}
    try:
        await asyncio.wait_for(_registrazione["pronto"].wait(), 90)
    except asyncio.TimeoutError:
        return {"errore": "Non ti ho sentito abbastanza: riprova leggendo le frasi ad alta voce, vicino al microfono."}
    finally:
        campioni, _registrazione = (_registrazione or {}).get("campioni", []), None
    try:
        messaggio = await asyncio.to_thread(voce.registra_audio, nome, livello, [(a, 16000) for a in campioni])
    except Exception as e:
        return {"errore": f"Registrazione non riuscita: {e}"}
    log.info("Voce registrata dal microfono del PC: %s (%s)", nome, livello)
    return {"ok": True, "messaggio": messaggio + " (dal microfono del PC)"}


async def _esegui_rapido(rapido: tuple[str, str], inizio: float) -> bool:
    """Comando immediato dal primo ascolto: eseguito e detto a voce, senza trascrizione online né cervello."""
    testo, ui, extra = await comandi_rapidi.esegui(*rapido), [], []
    if isinstance(testo, dict):  # con qualcosa da mostrare (es. la lista della spesa) o da leggere
        testo, ui, extra = testo.get("testo"), testo.get("ui", []), testo.get("audio_extra", [])
    if not testo:
        return False
    memoria.registra_uso(f"comando:{rapido[0]}")
    testo = " ".join(x for x in (testo, funzioni.usata(f"comando:{rapido[0]}")) if x)
    memoria.aggiungi_messaggio("pc", "user", rapido[1], config.NOME_UTENTE)
    memoria.aggiungi_messaggio("pc", "assistant", testo)
    _mostra_hud_o_finestra()
    risposta = {"testo": testo, "ui": ui, "allegati": [], "conferma": None, "parlante": config.NOME_UTENTE,
                "livello": "proprietario", "audio_extra": extra, "solo_gesto": frasi.e_una_mossa(testo)}
    await _smista_ui(risposta)
    pacchetto = {"tipo": "risposta_vocale", "trascrizione": rapido[1], **await _completa(risposta, True)}
    log.info("Comando immediato %s: %s | totale %.1fs", rapido[0], testo, time.time() - inizio)
    orecchio.parla_fino = time.time() + 3
    if rapido[0] in comandi_rapidi.MUSICALI:  # la musica torna su appena ha finito di rispondere
        orecchio.conversazione_breve = True
        orecchio.conversazione_fino = time.time() + 3
    else:
        orecchio.conversazione_fino = time.time() + config.CONVERSAZIONE_SECONDI + 20
    orecchio.occupata_fino = 0.0
    await avvisi.invia_al_pc(pacchetto)
    return True


async def ciclo_volume():
    """Rialza le app abbassate quando la conversazione con Morgana è finita."""
    while True:
        await asyncio.sleep(0.4)
        adesso = time.time()
        if (musica.abbassata() and adesso > orecchio.parla_fino and adesso > orecchio.conversazione_fino
                and adesso > orecchio.occupata_fino):
            await asyncio.to_thread(musica.ripristina)
        try:
            _nascondi_hud_se_finito()  # finita la conversazione, l'HUD nell'angolo sparisce
        except Exception as e:
            log.warning("HUD: %s", e)


# «Stop», «basta», «fermati», «zitta»...: mentre parla o lavora, Morgana si ferma subito e ascolta il comando nuovo
STOP = re.compile(r"(stop|basta|fermati|ferma|fermo|ferma tutto|zitta|zitto|stai zitta|silenzio|smettila|smetti|taci|"
                  r"aspetta|alt|interrompi|basta così|ok basta|no basta|no stop)( (stop|basta|così|ora|subito|un attimo))*")
_lavoro: asyncio.Task | None = None  # la richiesta che Morgana sta elaborando (si può interrompere)
_in_coda: list = []  # frasi arrivate mentre lavorava (non erano uno «stop»): dopo, una alla volta


def _occupata() -> bool:
    return _lavoro is not None and not _lavoro.done()


def _parole_dette_di_recente(secondi: float = 40) -> str:
    adesso = time.time()
    return " ".join(f for t, f in voce.frasi_dette if adesso - t < secondi) + " " + (_ultima_frase_morgana() or "").lower()


# Una richiesta detta mentre Morgana parla, anche senza il suo nome (come con gli assistenti che si interrompono
# parlando): comincia con un comando, una domanda o una correzione. «Che bello», «ah ok», le risate no.
RICHIESTA = re.compile(
    r"(apri|aprimi|chiudi|chiudimi|metti|mettimi|rimetti|togli|toglimi|cerca|cercami|dimmi|dammi|fammi|fai|manda|"
    r"mandami|scrivi|scrivimi|chiama|chiamami|leggi|leggimi|accendi|spegni|alza|abbassa|ricordami|avvisami|svegliami|"
    r"mostrami|portami|vai|torna|passa|cambia|spostati|sposta|riprendi|aggiungi|segna|cancella|controlla|guarda|trova|"
    r"trovami|ripeti|continua|salta|traduci|calcola|spiegami|raccontami|parlami|aiutami|ingrandisci|riduci|"
    r"rimpicciolisci|scarica|installa|avvia|lancia|prepara|organizza|imposta|"
    r"che cosa|cosa|come|quando|dove|quanto|quanti|quante|quale|quali|qual|perche|perché|chi (e|è|ha|sono)|"
    r"no|anzi|invece|scusa|intendevo|volevo|voglio|vorrei|puoi|potresti|riesci|sai dirmi|ti (ho detto|chiedo)|"
    r"mi (dici|metti|apri|fai|mandi|cerchi|ricordi|leggi|spieghi|trovi|mostri|porti|accendi|spegni|chiudi|aiuti|passi|"
    r"togli|cambi|scrivi|chiami|serve|servirebbe)|ce l hai|c e|c è|hai (visto|sentito|capito|trovato))\b")
# mentre lavora a una richiesta: queste la sostituiscono («no, intendevo...»), le altre aspettano il loro turno
CORREZIONE = re.compile(r"(no|anzi|scusa|aspetta|intendevo|volevo dire|non quello|non quella|cambio idea|lascia stare|"
                        r"invece)\b")
_INTERCALARI = {"ehi", "hey", "ok", "okay", "dai", "allora", "senti", "e", "ma", "oh", "eh", "ehm", "beh", "morgana",
                "morgan"}


def _inizio_frase(testo: str) -> str:
    """La frase in minuscolo, senza punteggiatura, senza il nome e senza gli intercalari all'inizio (ok, allora, ma)."""
    parole = re.sub(r"[^\w\sàèéìòù]", " ", (testo or "").lower().replace("'", " ")).split()
    while parole and parole[0] in _INTERCALARI:
        parole.pop(0)
    return " ".join(p for p in parole if p not in ("morgana", "morgan"))


# il seguito di quello che si stava dicendo con lei: una risposta, una correzione, una conferma
SEGUITO = re.compile(r"(no|sì|si|esatto|giusto|certo|appunto|intendevo|volevo dire|anzi|te l ho chiesto|"
                     r"te lo sto chiedendo|ti ho chiesto|ti sto chiedendo|dicevo|parlavo di|il primo|la prima|"
                     r"il secondo|la seconda|l ultimo|l ultima|fallo)\b")


def _continua_il_discorso(testo: str, chi: dict | None) -> bool:
    """In conversazione, senza il nome: è il seguito del discorso con lei? Solo con la voce dell'utente (anche
    riconosciuta «quasi»): risponde a una sua domanda o comincia come un seguito («no, intendevo...»)."""
    if chi is not None and chi.get("nome") != config.NOME_UTENTE:
        return False
    if SEGUITO.match(_inizio_frase(testo)):
        return True
    return _ultima_frase_morgana().rstrip().rstrip("»\"'").endswith("?")


def _primo_ascolto_diverso(locale: str | None, testo: str) -> str | None:
    """Il primo ascolto (sul PC) se ha capito parole molto diverse da quello preciso: per il cervello, nel caso una
    parola sia stata sentita male da uno dei due. Il codice del PC detto a voce non passa."""
    import difflib

    if not locale:
        return None
    primo, preciso = _inizio_frase(locale), _inizio_frase(testo)
    # basta una parola diversa: «quando ho pallavolo» / «quando ho la parla volo»
    diverse = set(re.findall(r"[a-zà-ù]{4,}", primo)) - set(re.findall(r"[a-zà-ù]{4,}", preciso))
    if len(primo.split()) < 2 or not diverse or difflib.SequenceMatcher(None, primo, preciso).ratio() >= 0.95:
        return None
    return codice_pc.maschera(_togli_parola_attivazione(locale))


def _parole_nuove(pulito: str, detto: str) -> int:
    """Quante parole della frase lei non le ha appena dette (la sua voce dalle casse ha solo parole sue)."""
    return sum(1 for p in pulito.split() if len(p) > 2 and not re.search(rf"\b{re.escape(p)}\b", detto))


async def _interruzione(audio, durante) -> str | None:
    """Mentre Morgana parla o lavora: la frase è uno «stop» («stop»), un comando nuovo («nuovo»: con il suo nome, o
    una richiesta dell'utente detta sopra di lei, o una correzione mentre lavora) o niente (la sua voce dalle casse,
    rumore, chi parla d'altro). Si capisce sul PC, in un attimo, senza mandare niente online."""
    testo = await asyncio.to_thread(ascolto.trascrivi, audio)
    pulito = comandi_rapidi.pulisci(testo)
    detto = _parole_dette_di_recente()
    if STOP.fullmatch(pulito):
        # se anche lei ha appena detto quella parola potrebbe essere la sua voce: allora deve essere la voce dell'utente
        if re.search(rf"\b{re.escape(pulito.split()[0])}\b", detto) and not await _e_marco(audio):
            log.info("«%s» durante il parlato, ma sembra la mia voce: ignoro", testo)
            return None
        log.info("Stop sentito: «%s»", testo)
        return "stop"
    if lettura.in_corso():
        return None  # mentre legge, «Morgana, pausa / salta / continua» sono comandi della lettura: come prima
    if (ascolto.contiene_nome_preciso(testo) and len(pulito.split()) >= 1 and "morgan" not in detto
            and not _e_eco(testo)):
        log.info("Comando nuovo mentre parlavo o lavoravo: «%s»", testo)
        return "nuovo"
    # senza il nome: deve sembrare una richiesta, non essere la sua voce (parole sue, frase già detta) ed essere la
    # voce dell'utente (la sua voce dalle casse, quella degli amici o di un video non la interrompono)
    inizio = _inizio_frase(_togli_eco_iniziale(testo))
    if durante:
        richiesta = bool(RICHIESTA.match(inizio) or comandi_rapidi.riconosci(inizio))
    else:  # sta solo lavorando (non parla, quindi niente eco): la sostituisce solo una correzione
        richiesta = bool(CORREZIONE.match(inizio))
    if (not richiesta or len(inizio.split()) < 2 or _parole_nuove(inizio, detto) < 1
            or _e_eco(inizio)):
        if durante == "sopra":
            log.info("Mi parlavano sopra, ma non era una richiesta per me: «%s»", codice_pc.maschera(testo))
        return None
    chi = await _chi_parla(audio)
    if chi is not None and not (chi.get("livello") == "proprietario"
                                or (chi.get("nome") == config.NOME_UTENTE and not chi.get("corta"))):
        log.info("Richiesta detta sopra di me, ma non dalla voce dell'utente (%s, %s): continuo",
                 chi.get("nome"), chi.get("punteggio"))
        return None
    log.info("Richiesta nuova %s: «%s»", "mentre parlavo" if durante else "mentre lavoravo",
             codice_pc.maschera(testo))
    return "nuovo"


async def _chi_parla(audio) -> dict | None:
    """Di chi è la voce (voce.identifica). None se non ci sono voci registrate."""
    percorso = config.CARICATI / f"stop_{uuid.uuid4().hex[:8]}.wav"
    try:
        with wave.open(str(percorso), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes((audio * 32767).astype("int16").tobytes())
        return await asyncio.to_thread(voce.identifica, percorso)
    finally:
        percorso.unlink(missing_ok=True)


async def _e_marco(audio) -> bool:
    """La voce è quella dell'utente (o di una persona fidata)? Senza voci registrate si dà per buono."""
    chi = await _chi_parla(audio)
    return chi is None or chi.get("livello") in ("proprietario", "fidato")


async def _rialza():
    """Nessuna richiesta sopra di lei: la sua voce torna al volume di prima."""
    orecchio.abbassata_fino = time.time() + 0.5  # il tempo che la voce torni su, prima di rimisurare la sua eco
    await avvisi.invia_al_pc({"tipo": "rialza"})


async def _ferma_tutto(motivo: str):
    """Smette di parlare, di leggere e di elaborare la richiesta di prima; poi ascolta senza bisogno del nome."""
    if _occupata():
        _lavoro.cancel()
    _in_coda.clear()
    if lettura.in_corso():
        lettura.comando("pausa")  # una lettura si ferma in pausa: «continua» la riprende da quel paragrafo
    await avvisi.invia_al_pc({"tipo": "zittisci"})  # la finestra smette subito di parlare
    orecchio.parla_fino = 0.0
    orecchio.occupata_fino = 0.0
    orecchio.abbassata_fino = 0.0  # la prossima risposta si può di nuovo interrompere parlandole sopra
    orecchio.conversazione_fino = time.time() + config.CONVERSAZIONE_SECONDI  # il comando nuovo, senza «Morgana»
    _stato_hud("ascolto")
    log.info("Mi fermo (%s) e ascolto", motivo)


async def _comando_mani(audio, durante=False) -> bool:
    """Le mani lavorano su un modello: se la frase intera è un comando per lui («più grande», «annulla») lo manda alla
    pagina, senza bisogno del nome e senza rispondere a voce. False: non era un comando, segue la strada di sempre."""
    dove = voce_mani.dove()
    if (not dove or len(audio) > 16000 * 5.5 or lettura.in_corso() or interprete.attivo("pc")
            or telefono_push.in_chiamata()):
        return False
    testo = await asyncio.to_thread(ascolto.trascrivi_comando, audio, voce_mani.suggerimento(dove))
    comando = voce_mani.capisci(testo, dove) or voce_mani.capisci_male(testo, dove)
    return bool(comando) and await _comanda_modello(testo, comando, dove, durante)


_ultimo_comando_mani = {"id": "", "pezzo": "", "quando": 0.0, "da": ""}
_orecchio_telefono = {"fino": 0.0}  # il telefono che fa da fotocamera sta ascoltando i comandi


async def _comanda_modello(testo: str, comando: dict, dove: str, durante=False, da: str = "pc") -> bool:
    """La frase capita va alla pagina del modello. False: non era per lui."""
    ultimo = _ultimo_comando_mani
    stesso = comando.get("id") == ultimo["id"] and comando.get("pezzo", "") == ultimo["pezzo"]
    if comando.get("id") and stesso and da != ultimo["da"] and time.time() - ultimo["quando"] < 3:
        return True  # la stessa frase sentita da tutti e due i microfoni: vale una volta
    parla = durante not in (False, "mani") or time.time() < orecchio.parla_fino + 1
    if parla and voce_mani.normale(testo) in voce_mani.normale(_parole_dette_di_recente(20)):
        return False  # l'ha appena detto lei: è la sua voce dalle casse
    if comando.get("id") == "fermo" and (parla or _occupata()):
        return False  # «fermo» mentre parla o lavora è per lei
    if comando.get("id") == "no" and (parla or time.time() < orecchio.conversazione_fino):
        return False  # le sta rispondendo: «no» è per lei
    await avvisi.invia_al_pc({"tipo": "mani_voce", "dove": dove, "frase": voce_mani.normale(testo), **comando})
    if "id" not in comando:
        return False  # solo «forse volevi dire»: la frase continua per la sua strada
    ultimo.update(id=comando["id"], pezzo=comando.get("pezzo", ""), quando=time.time(), da=da)
    log.info("Comando per il modello%s: «%s» (%s)", " dal telefono" if da != "pc" else "", testo, comando["id"])
    return True


def _voce_per_mani() -> dict:
    """Se qualcuno sente i comandi a voce per il modello e, se no, perché."""
    from .orecchio import SENZA_MICROFONO

    if not ascolto.disponibile():
        return {"voce": False, "perche": "Il riconoscimento della voce non è pronto"}
    if (config.ASCOLTO_PC and orecchio.sente()) or time.time() < _orecchio_telefono["fino"]:
        return {"voce": True}
    return {"voce": False, "perche": SENZA_MICROFONO if config.ASCOLTO_PC else ""}


async def _lavora(audio, per_me: bool = False):
    interrotta = False
    try:
        await gestisci_frase(audio, per_me)
    except asyncio.CancelledError:
        interrotta = True
        log.info("Richiesta interrotta")
        raise
    except Exception:
        log.exception("Errore nell'ascolto di una frase")
        await avvisi.invia_al_pc({"tipo": "ascolto", "stato": "riposo"})
    finally:
        if _in_coda and not interrotta:
            asyncio.get_running_loop().call_soon(_avvia_lavoro, _in_coda.pop(0))


def _avvia_lavoro(audio, per_me: bool = False):
    global _lavoro
    _lavoro = asyncio.create_task(_lavora(audio, per_me))


async def ciclo_orecchio(coda: asyncio.Queue):
    orecchio.attivo = memoria.leggi("ascolto_attivo", "si") != "no"
    orecchio.mani = lambda: voce_mani.dove()  # (la funzione può arrivare dopo)
    ubbidita = None  # la frase già eseguita all'anticipo: quando arriva intera non si ripete
    while True:
        audio, durante, *numero = await coda.get()
        if _registrazione is not None:  # l'utente sta leggendo le frasi per registrare la sua voce
            if not durante and len(audio) >= 16000 * 1.5 and not _registrazione["pronto"].is_set():
                _registrazione["campioni"].append(audio)
                if len(_registrazione["campioni"]) >= FRASI_PER_REGISTRARE:
                    _registrazione["pronto"].set()
            continue
        if durante == "mani" or voce_mani.dove():
            try:
                if durante == "mani":  # una prima occhiata, mentre la frase forse continua
                    if await _comando_mani(audio, durante):
                        ubbidita = numero
                    continue
                if (numero and numero == ubbidita) or (durante == "sopra" and await _comando_mani(audio, durante)):
                    if durante == "sopra":
                        await _rialza()
                    continue
            except Exception:
                log.exception("Errore in un comando per il modello")
        if not orecchio.attivo:
            continue  # l'ascolto è spento: con le mani al lavoro valgono solo i loro comandi
        try:
            # mentre parla, legge ad alta voce o sta ancora lavorando a una richiesta: si ascolta lo «stop» o un
            # comando nuovo (con il suo nome, o una richiesta dell'utente detta sopra di lei), che prende il posto di
            # quello di prima
            if durante or _occupata() or lettura.in_corso():
                corta = len(audio) <= 16000 * (SOPRA_MASSIMO + 0.5 if durante == "sopra" else 4.5)
                esito = await _interruzione(audio, durante) if corta else None
                if esito:
                    await _ferma_tutto(esito)
                    if esito == "nuovo":
                        _avvia_lavoro(audio, per_me=True)
                    continue
                if durante == "sopra":
                    await _rialza()  # non era una richiesta: la sua voce torna su e lei continua
                if durante:
                    continue  # la sua voce che torna dalle casse
                if _occupata():
                    _in_coda.append(audio)  # come prima: si elabora appena ha finito
                    continue
            _avvia_lavoro(audio)
        except Exception:
            log.exception("Errore nell'ascolto di una frase")


@app.get("/api/stato")
async def stato():
    return {
        "nome_utente": config.NOME_UTENTE,
        "citta": memoria.leggi("citta_meteo", config.CITTA_METEO),
        "paese_notizie": memoria.leggi("paese_notizie", config.PAESE_NOTIZIE),
        "argomento_notizie": memoria.leggi("argomento_notizie", ""),
        "cervelli": [p.nome for p in llm.disponibili()],
        "visione": [p.nome for p in llm.disponibili(visione=True)],
        "ascolto_server": "groq" in llm.PROVIDERS or ascolto.disponibile(),
        "ascolto_locale": ascolto.disponibile(),
        "parola": config.PAROLA_ATTIVAZIONE,
        "conversazione_secondi": config.CONVERSAZIONE_SECONDI,
        "riconoscimento_voce": voce.riconoscimento_disponibile(),
        "voci_registrate": [{"nome": v["nome"], "livello": v["livello"]} for v in memoria.voci()],
        "openscad": bool(creativita.trova_openscad()),
        "ascolto_pc": config.ASCOLTO_PC,
        "orecchio_attivo": orecchio.attivo,
        "telefono": config.TELEFONO,
        "chiavi_mancanti": chiavi.mancanti(),  # solo i nomi: se ce n'è una, l'app apre la schermata delle chiavi
    }


@app.post("/api/blender")
async def api_apri_in_blender(request: Request, dati: dict):
    """Il pulsante «Apri in Blender» dell'anteprima 3D: solo i modelli creati da Morgana, solo dal PC."""
    if not dal_pc(request):
        return Response(status_code=403)
    nome = (dati.get("url") or "").removeprefix("/media/generati/")
    percorso = (config.GENERATI / nome).resolve()
    if not nome or config.GENERATI.resolve() not in percorso.parents or not percorso.exists():
        return {"ok": False, "messaggio": "Non trovo il modello da aprire."}
    if not await asyncio.to_thread(creativita.apri_in_blender, percorso):
        return {"ok": False, "messaggio": "Blender non è installato: lo trovi gratis su blender.org."}
    return {"ok": True, "messaggio": "Apro il modello in Blender: ci mette qualche secondo."}


# --- Mani: le finestre comandate con i gesti della telecamera (la telecamera resta nella pagina, sul PC) ---------
@app.post("/api/mani")
async def api_mani(request: Request, dati: dict):
    if not dal_pc(request):
        return Response(status_code=403)
    from . import mani

    try:
        x, y = float(dati.get("x", 0.5)), float(dati.get("y", 0.5))
    except (TypeError, ValueError):
        x, y = 0.5, 0.5
    try:
        valore = float(dati.get("valore") or 0)
    except (TypeError, ValueError):
        valore = 0.0
    if valore != valore or abs(valore) == float("inf"):  # NaN o infinito: come se non ci fosse
        valore = 0.0
    azione, dove = str(dati.get("azione") or ""), str(dati.get("dove") or "")
    if azione == "aperta":
        voce_mani.aperta(dati.get("si", True) is not False)
        return {"ok": True}
    if azione == "spegni":
        voce_mani.spegni()
    elif azione in ("attiva", "viva") and dove:  # le mani lavorano su un modello: la voce lo comanda senza «Morgana»
        voce_mani.attiva(dove, dati.get("pezzi"))
        if azione == "attiva":
            await asyncio.to_thread(mani.esegui, azione)
        return {"ok": True, **_voce_per_mani()}
    return await asyncio.to_thread(mani.esegui, azione, x, y, bool(dati.get("prova")), valore)


@app.get("/api/mani/frase")
async def api_mani_frase_pronta(sento: int = -1):
    """Il telefono chiede se i comandi si possono dire. Quando fa da fotocamera al PC lo ripete ogni pochi secondi: `dove`
    dice se c'è un modello tra le mani, `sento` se il suo microfono è acceso."""
    if sento >= 0:
        prima = time.time() < _orecchio_telefono["fino"]
        _orecchio_telefono["fino"] = time.time() + 12 if sento else 0.0
        if prima != bool(sento):
            await avvisi.invia_al_pc({"tipo": "mani_sente"})
    return {"ok": ascolto.disponibile(), "dove": voce_mani.dove()}


@app.post("/api/mani/frase")
async def api_mani_frase(request: Request, dove: str = "o", pezzi: str = ""):
    """Una frase breve sentita dal telefono mentre le mani comandano l'ologramma davanti alla sua fotocamera: si capisce
    qui sul PC, senza mandare niente online, e torna il comando (o niente). `dove` = "pc": il telefono fa da fotocamera e
    il modello è sullo schermo del PC, quindi il comando va lì. `pezzi`: i nomi dei pezzi del modello, divisi da |."""
    import io

    import numpy as np

    dati = await request.body()
    if not 1000 < len(dati) < 1_200_000:
        return {}
    try:
        with wave.open(io.BytesIO(dati)) as w:
            if w.getsampwidth() != 2 or w.getnchannels() != 1:
                return {}
            frequenza = w.getframerate()
            campioni = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    except (wave.Error, EOFError, ValueError):
        return {}
    if not 8000 <= frequenza <= 96000 or not 0.3 < len(campioni) / frequenza < 9:
        return {}
    if frequenza != 16000:
        campioni = np.interp(np.arange(0, len(campioni), frequenza / 16000), np.arange(len(campioni)), campioni)
        campioni = campioni.astype(np.float32)
    sul_pc = dove == "pc"
    dove = voce_mani.dove() if sul_pc else dove if dove in voce_mani.POSTI else "o"
    if not dove:
        return {}
    nomi = None if sul_pc else voce_mani.pezzi_puliti(pezzi.split("|"))  # sul PC li ha già detti la pagina
    testo = await asyncio.to_thread(ascolto.trascrivi_comando, campioni, voce_mani.suggerimento(dove, nomi))
    comando = voce_mani.capisci(testo, dove, nomi) or voce_mani.capisci_male(testo, dove, nomi)
    if comando and sul_pc and not await _comanda_modello(testo, comando, dove, da="telefono"):
        if comando.get("id") == "fermo":
            await _ferma_tutto("stop dal telefono")  # stava parlando: «fermo» è per lei
        elif "id" in comando:
            return {}  # la sua voce, sentita dal telefono
    return {"frase": voce_mani.normale(testo), **comando} if comando else {}


@app.post("/api/mani/salva")
async def api_mani_salva(request: Request):
    """Il modello modellato con le mani (STL dalla pagina): va con gli altri modelli 3D, apribile in Blender."""
    if not dal_pc(request):
        return Response(status_code=403)
    dati = await request.body()
    if len(dati) < 84 or len(dati) > 200_000_000:  # un STL ha almeno l'intestazione (84 byte)
        return {"ok": False, "messaggio": "Il modello non è arrivato bene."}
    cartella = config.GENERATI / "modellati"
    cartella.mkdir(parents=True, exist_ok=True)
    percorso = cartella / f"modellato_{time.strftime('%Y%m%d_%H%M%S')}.stl"
    percorso.write_bytes(dati)
    memoria.imposta("ultimo_modello3d", str(percorso))
    log.info("Modello fatto con le mani salvato: %s (%d KB)", percorso.name, len(dati) // 1024)
    return {"ok": True, "url": "/media/generati/modellati/" + percorso.name, "nome": percorso.name}


# --- Chiavi dei servizi: la schermata dell'app che le chiede e le salva (solo dal PC, mai dal telefono) ----------
@app.get("/api/chiavi")
async def api_chiavi(request: Request):
    if not dal_pc(request):
        return Response(status_code=403)
    return {"chiavi": chiavi.stato(), "mancanti": chiavi.mancanti()}


@app.get("/api/posta/codice")
async def api_posta_codice(request: Request):
    """Il codice dello script della posta di Gmail, con dentro la parola segreta di questo PC: solo per la finestra
    del PC (la schermata delle chiavi lo copia negli appunti)."""
    if not dal_pc(request):
        return Response(status_code=403)
    from . import posta_gmail

    return {"codice": await asyncio.to_thread(posta_gmail.codice)}


@app.get("/api/app_necessarie")
async def api_app_necessarie():
    """Le app che servono alle funzioni di Morgana, con il link ufficiale e se su questo PC ci sono già."""
    return {"app": await asyncio.to_thread(app_necessarie.stato)}


@app.post("/api/apri_documento")
async def api_apri_documento(request: Request, dati: dict):
    """Apre un documento creato dal laboratorio con il suo programma (Word, PowerPoint...), o la sua cartella."""
    if not dal_pc(request):
        return Response(status_code=403)
    try:
        percorso = computer.dentro_progetti(str(dati.get("percorso") or ""))
    except ValueError:
        return {"errore": "Posso aprire solo i file della cartella Progetti Morgana."}
    if not percorso.exists():
        return {"errore": "Il file non c'è più: forse è stato spostato o cancellato."}
    await asyncio.to_thread(os.startfile, str(percorso.parent if dati.get("cartella") else percorso))
    return {"ok": True}


@app.get("/api/codice_pc")
async def api_codice_pc(request: Request):
    if not dal_pc(request):
        return Response(status_code=403)
    return {"impostato": codice_pc.impostato(), "bloccato": codice_pc.bloccato()}


@app.post("/api/codice_pc")
async def api_imposta_codice_pc(request: Request, dati: dict):
    """Sceglie o cambia il codice del PC (per cambiarlo serve quello attuale). Il codice non va mai nel registro."""
    if not dal_pc(request):
        return Response(status_code=403)
    errore = await asyncio.to_thread(codice_pc.imposta, str(dati.get("nuovo") or ""), str(dati.get("vecchio") or ""))
    return {"errore": errore} if errore else {"ok": True}


def _indirizzi_telefono() -> dict:
    """Dove aprire Morgana sul telefono: con il Wi-Fi di casa, ovunque (Tailscale) e con l'HTTPS se è attivo."""
    return {"casa": f"http://{ip_rete()}:{config.PORTA}/telefono",
            "ovunque": f"http://{remoto.stato['ip']}:{config.PORTA}/telefono" if remoto.stato["acceso"] and remoto.stato["ip"] else "",
            "https": f"{remoto.stato['https']}/telefono" if remoto.stato["https"] else "",
            # il link da dare per installare Morgana: pubblico (si apre da qualsiasi telefono) o solo con Tailscale
            "installa": f"{remoto.stato['https']}/installa" if remoto.stato["https"] else "",
            "pubblico": bool(remoto.stato.get("pubblico"))}


@app.get("/api/telefono/codice")
async def api_codice_telefono(request: Request, nuovo: bool = False):
    """Il pannello «📲 Telefono» del PC: il codice da scrivere sul telefono, dove aprire l'app, i telefoni collegati."""
    if not dal_pc(request):
        return Response(status_code=403)
    await asyncio.to_thread(remoto.aggiorna)
    return {**telefono_app.codice(nuovo), "indirizzi": _indirizzi_telefono(), "dispositivi": telefono_app.pubblici(),
            "tailscale": remoto.stato["acceso"], "link_https": remoto.stato["link_https"],
            # l'app Android (cellulare.py): collegata? quale telefono, che versione, quali permessi
            "app": {"collegata": cellulare.collegato(), "info": cellulare.info(),
                    "versione_pronta": cellulare.versione_pronta()}}


@app.post("/api/telefono/scollega")
async def api_scollega_telefono(request: Request, dati: dict):
    if not dal_pc(request):
        return Response(status_code=403)
    return {"ok": telefono_app.scollega(str(dati.get("id") or ""))}


@app.post("/api/telefono/prova_chiamata")
async def api_prova_chiamata(request: Request):
    if not dal_pc(request):
        return Response(status_code=403)
    ok = bool(await telefono_push.chiama("Ciao, sono Morgana: ti sto chiamando per una prova. Mi senti?"))
    return {"ok": ok} if ok else {"ok": False, "errore": "Nessun telefono risponde: apri l'app di Morgana sul telefono "
                                                       "(con l'HTTPS di Tailscale squilla anche ad app chiusa)."}


@app.post("/api/ponte/abbina")
async def api_ponte_abbina(request: Request):
    """Il telefono collegato chiede le chiavi del collegamento senza Tailscale (vedi ponte.py). Solo un telefono già
    collegato con il codice del PC (il suo gettone): le chiavi gli arrivano sul collegamento che sta già usando."""
    d = telefono_app.dispositivo(request.cookies.get(BISCOTTO_APP))
    if not d:
        return JSONResponse({"ok": False, "errore": "Solo dal telefono collegato."}, status_code=403)
    return {"ok": True, **ponte.configurazione(d)}


@app.post("/api/telefono/abbina")
async def api_abbina_telefono(dati: dict, request: Request):
    """Il telefono scrive il codice che vede sul PC: se è giusto riceve il suo gettone (per 10 anni, come biscotto)."""
    gettone = telefono_app.abbina(str(dati.get("codice") or ""), str(dati.get("nome") or ""))
    if not gettone:
        await asyncio.sleep(1.5)  # un codice sbagliato costa un po' di attesa: niente tentativi a raffica
        return JSONResponse({"ok": False, "errore": "Codice sbagliato o scaduto: guarda quello che c'è adesso sul PC "
                                                    "(pulsante «📲 Telefono»)."}, status_code=403)
    risposta = JSONResponse({"ok": True})
    # «secure» con l'indirizzo HTTPS: il gettone non viaggia mai in chiaro su internet
    sicuro = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    risposta.set_cookie(BISCOTTO_APP, gettone, max_age=10 * 365 * 86400, httponly=True, samesite="lax", secure=sicuro)
    asyncio.create_task(avvisi.notifica("Il telefono è collegato: da adesso puoi scrivermi e chiamarmi da lì.",
                                        "suggerimento", parla=False))
    return risposta


@app.get("/api/telefono/io")
async def api_telefono_io(request: Request):
    """L'app del telefono controlla se è collegata (se no mostra la richiesta del codice)."""
    d = telefono_app.dispositivo(request.cookies.get(BISCOTTO_APP))
    if not d and not _autorizzato(dal_pc(request), request.cookies):
        return JSONResponse({"collegato": False}, status_code=403)
    return {"collegato": True, "nome": d["nome"] if d else "", "push_chiave": telefono_app.chiave_pubblica(),
            "notifiche": bool(d and d.get("push"))}


@app.post("/api/telefono/push")
async def api_push_telefono(request: Request, dati: dict):
    """L'app si iscrive alle notifiche ad app chiusa (solo con l'HTTPS: il telefono lo permette solo lì)."""
    gettone = request.cookies.get(BISCOTTO_APP)
    if not gettone or not telefono_app.registra_push(gettone, dati.get("sottoscrizione") or {}):
        return JSONResponse({"ok": False}, status_code=400)
    return {"ok": True}


@app.get("/api/telefono/chiamata/{ident}")
async def api_chiamata(ident: str):
    """Si risponde alla chiamata: cosa dice Morgana, con la sua voce."""
    c = telefono_push.chiamate.get(ident)
    if not c:
        return JSONResponse({"errore": "Questa chiamata è finita."}, status_code=404)
    telefono_push.segna_risposta(ident)  # ha risposto: niente messaggio WhatsApp di riserva
    # nella conversazione: così se dice «cosa mi hai detto?» o «sì, fallo», Morgana sa a cosa si riferisce
    # (se dentro ci sono parole scritte da un altro, resta solo di chi si tratta: vedi arrivi)
    memoria.aggiungi_messaggio("telefono", "assistant", c.get("ricorda") or c["testo"])
    return {"testo": c["testo"], "audio_parti": await voce.sintetizza_parti(c["testo"])}


@app.post("/api/telefono/chiamata/{ident}/fine")
async def api_fine_chiamata(ident: str):
    """L'utente ha riattaccato: il microfono del PC torna ad ascoltare."""
    telefono_push.chiudi_chiamata(ident)
    return {"ok": True}


@app.get("/api/modelli3d")
async def api_modelli3d(facce: int = 0):
    """I modelli 3D che l'ologramma può mostrare: prima i progetti messi dall'utente in «Progetti Morgana\\ologrammi»,
    poi quelli creati o modellati da Morgana, i più nuovi per primi. Se chi chiede vuole le versioni leggere (`facce`), le
    prime della lista si preparano intanto: quando le apre sono pronte."""
    def elenco():
        def cerca(cartella):
            if not cartella.is_dir():
                return []
            trovati = [f for est in ("*.3mf", "*.stl", "*.glb", "*.obj") for f in cartella.rglob(est)
                       if f.is_file() and f.stat().st_size < 150_000_000]
            return sorted(trovati, key=lambda f: f.stat().st_mtime, reverse=True)
        def nome(f):  # nome_annomesegiorno_ora si legge «nome · giorno/mese ora:minuti»
            return re.sub(r"_(20\d\d)(\d\d)(\d\d)_(\d\d)(\d\d)\d\d(_\d+)?$", r" · \3/\2 \4:\5", f.stem).replace("_", " ")[:60]

        miei = cerca(config.OLOGRAMMI)
        lista = [{"nome": ("📁 " if f in miei else "") + nome(f), "url": strumenti.url_media(f),
                  "tipo": f.suffix[1:].lower(), "data": f.stat().st_mtime}
                 for f in (miei[:30] + cerca(config.GENERATI))[:60]]
        dagli_altri = [c for c in cad.elenco() if not cad.da_url(c["url"]).is_relative_to(config.OLOGRAMMI.resolve())]
        return sorted(dagli_altri[:12] + lista[:len(miei[:30])], key=lambda x: -x["data"]) + lista[len(miei[:30]):]
    modelli = await asyncio.to_thread(elenco)
    if facce > 0:
        async def prepara():
            await asyncio.sleep(4)  # prima quello che sta aprendo adesso
            for m in modelli[:8]:
                percorso = _modello_da_url(m["url"])
                if percorso and percorso.suffix.lower() != ".3mf":
                    try:
                        await asyncio.to_thread(modello_leggero.leggero, percorso, _facce_leggere(facce))
                    except Exception as e:  # noqa: BLE001 - un file strano: si leggerà l'originale
                        log.debug("Versione leggera non preparata: %s", e)
        asyncio.create_task(_sicuro(prepara(), "versioni leggere dei modelli"))
    return {"modelli": modelli}


def _facce_leggere(facce: int) -> int:  # poche misure: così si tengono pronte
    return min((35_000, 60_000, 90_000, 120_000), key=lambda n: abs(n - facce))


def _modello_da_url(url: str) -> Path | None:
    for base, prefisso in ((config.GENERATI, "/media/generati/"), (config.PROGETTI, "/media/progetti/")):
        if url.startswith(prefisso):
            percorso = (base / url[len(prefisso):]).resolve()
            if percorso.is_relative_to(base.resolve()) and percorso.suffix.lower() in cad.TIPI and percorso.is_file():
                return percorso
    return cad.da_url(url)


# --- 🔗 I progetti esportati dai programmi di disegno 3D (vedi cad.py) ---
@app.get("/media/cad/{ident}/{nome}")
async def media_cad(ident: str, nome: str):
    """Il file di un progetto trovato nelle cartelle guardate: solo quelli, mai un percorso scelto da chi chiede."""
    file = await asyncio.to_thread(cad.versione, ident)
    if file is None:
        return Response(status_code=404)
    return FileResponse(file, media_type="application/octet-stream", headers={"Cache-Control": "no-cache"})


@app.get("/api/cad/stato")
async def api_cad_stato(url: str = ""):
    """Quando è stato salvato l'ultima volta il modello aperto nell'ologramma: se cambia, la pagina lo rilegge."""
    ora = await asyncio.to_thread(lambda: cad.stato(url, _modello_da_url(url)))
    if not ora:
        return Response(status_code=404, headers={"X-Cad": "1"})
    return {"data": ora}


@app.get("/api/cad/trova")
async def api_cad_trova(nome: str = "", grande: int = 0, ora: float = 0):
    """Il file scelto con 📂 nella pagina, se è in una delle cartelle guardate: da lì l'ologramma si aggiorna da solo."""
    return {"url": await asyncio.to_thread(cad.trova, nome[:200], grande, ora)}


@app.get("/api/modelli3d/leggero")
async def api_modelli3d_leggero(url: str = "", facce: int = 60_000):
    """La versione leggera di un modello per il telefono (vedi modello_leggero.py). 204: qui conviene l'originale."""
    percorso = _modello_da_url(url)
    if percorso is None:
        return Response(status_code=404)
    if percorso.suffix.lower() == ".3mf":  # nomi, colori e misure sono nel file: lo legge la pagina
        return Response(status_code=204)
    try:
        pronto = await asyncio.to_thread(modello_leggero.leggero, percorso, _facce_leggere(facce))
    except Exception as e:  # noqa: BLE001 - un file strano: la pagina legge l'originale
        log.warning("Versione leggera di «%s» non riuscita: %s", percorso.name, e)
        pronto = None
    if pronto is None:
        return Response(status_code=204)
    return FileResponse(pronto, media_type="application/octet-stream",  # l'indirizzo cambia quando cambia il modello
                        headers={"Cache-Control": "private, max-age=2592000"})


MASSIMO_COMPOSIZIONE = 120_000_000


@app.post("/api/modelli3d/salva")
async def api_modelli3d_salva(file: UploadFile = File(...), nome: str = Form("")):
    """Una composizione fatta nel banco di montaggio dell'ologramma, salvata come file 3D vero (STL binario) in
    «ologrammi\\Composizioni»: così l'utente la ritrova nell'elenco dei modelli, sul telefono e per stamparla.
    Lo stesso nome sovrascrive la versione di prima (è la stessa composizione salvata di nuovo)."""
    dati = await file.read(MASSIMO_COMPOSIZIONE + 1)
    triangoli = int.from_bytes(dati[80:84], "little") if len(dati) >= 84 else 0
    if not 0 < triangoli or len(dati) > MASSIMO_COMPOSIZIONE or len(dati) != 84 + triangoli * 50:
        return JSONResponse({"ok": False, "errore": "Non è un file 3D STL valido."}, status_code=400)
    pulito = re.sub(r"\s+", " ", re.sub(r"[^\w\- ]+", "", nome)).strip(" .-")[:60] or "Composizione"
    cartella = config.OLOGRAMMI / "Composizioni"

    def scrivi() -> Path:
        cartella.mkdir(parents=True, exist_ok=True)
        destinazione = cartella / f"{pulito}.stl"
        temporaneo = destinazione.with_suffix(".tmp")
        temporaneo.write_bytes(dati)
        temporaneo.replace(destinazione)
        return destinazione

    destinazione = await asyncio.to_thread(scrivi)
    log.info("Ologramma: composizione «%s» salvata (%d triangoli)", destinazione.name, triangoli)
    return {"ok": True, "nome": destinazione.stem, "url": strumenti.url_media(destinazione)}


@app.post("/api/ologramma/stampa")
async def api_ologramma_stampa(request: Request, file: UploadFile = File(...), nome: str = Form("")):
    """Un pezzo dell'ologramma pronto per la stampante 3D: lo STL va in «ologrammi\\Da stampare» e, se la richiesta
    viene dal PC, si apre con il programma che Windows usa per gli STL (lo slicer, se c'è; se no la cartella).
    Dal telefono il file resta nel PC, pronto. Lo stesso nome sostituisce la versione di prima."""
    dati = await file.read(MASSIMO_COMPOSIZIONE + 1)
    triangoli = int.from_bytes(dati[80:84], "little") if len(dati) >= 84 else 0
    if not 0 < triangoli or len(dati) > MASSIMO_COMPOSIZIONE or len(dati) != 84 + triangoli * 50:
        return JSONResponse({"ok": False, "errore": "Non è un file 3D STL valido."}, status_code=400)
    pulito = re.sub(r"\s+", " ", re.sub(r"[^\w\- ]+", "", nome)).strip(" .-")[:60] or "Pezzo"
    cartella = config.OLOGRAMMI / "Da stampare"

    def scrivi() -> Path:
        cartella.mkdir(parents=True, exist_ok=True)
        destinazione = cartella / f"{pulito}.stl"
        temporaneo = destinazione.with_suffix(".tmp")
        temporaneo.write_bytes(dati)
        temporaneo.replace(destinazione)
        return destinazione

    destinazione = await asyncio.to_thread(scrivi)
    stima = await asyncio.to_thread(creativita.stima_a_parole, destinazione)
    aperto = False
    if dal_pc(request):
        def apri() -> bool:
            try:
                os.startfile(str(destinazione))
                return True
            except OSError:  # nessun programma per gli STL: almeno la cartella
                try:
                    os.startfile(str(cartella))
                except OSError:
                    pass
                return False
        aperto = await asyncio.to_thread(apri)
    log.info("Ologramma: pezzo «%s» pronto per la stampa (%d triangoli, aperto=%s)", destinazione.name, triangoli, aperto)
    return {"ok": True, "nome": destinazione.stem, "aperto": aperto, "stima": stima}


# I pezzi di un modello dell'ologramma: il nome vero e a cosa serve ognuno (vedi creativita.riconosci_pezzi).
# La chiave la fa la pagina (indirizzo del modello, quanti pezzi, data del file): cambia il file, si riconosce di nuovo
MASSIMO_FOGLIO_PEZZI = 4_000_000
_pezzi_in_corso: dict[str, asyncio.Task] = {}


@app.get("/api/ologramma/pezzi")
async def api_ologramma_pezzi(chiave: str = ""):
    salvato = await asyncio.to_thread(creativita.pezzi_salvati, chiave[:500]) if chiave else None
    return {"ok": True, **salvato} if salvato else {"ok": False}


@app.post("/api/ologramma/pezzi")
async def api_ologramma_pezzi_riconosci(request: Request):
    corpo = await request.body()
    if len(corpo) > MASSIMO_FOGLIO_PEZZI:
        return JSONResponse({"ok": False, "errore": "Immagine troppo grande."}, status_code=413)
    try:
        dati = json.loads(corpo)
        chiave = str(dati.get("chiave") or "")[:500]
        nomi = [str(n)[:60] for n in (dati.get("nomi") or [])][:16]
        immagine = str(dati.get("immagine") or "")
    except (ValueError, AttributeError, TypeError):
        return JSONResponse({"ok": False, "errore": "Richiesta non valida."}, status_code=400)
    prefisso = "data:image/jpeg;base64,"
    if not chiave or not immagine.startswith(prefisso) or not re.fullmatch(r"[A-Za-z0-9+/=]+", immagine[len(prefisso):]):
        return JSONResponse({"ok": False, "errore": "Richiesta non valida."}, status_code=400)
    salvato = await asyncio.to_thread(creativita.pezzi_salvati, chiave)
    if salvato:
        return {"ok": True, **salvato}
    # la stessa pagina aperta due volte (PC e telefono): un riconoscimento solo. Finisce e si salva anche se intanto
    # la pagina si chiude
    lavoro = _pezzi_in_corso.get(chiave)
    if lavoro is None:
        lavoro = asyncio.create_task(_riconosci_e_salva(chiave, immagine[len(prefisso):], str(dati.get("nome") or "")[:80],
                                                        nomi))
        _pezzi_in_corso[chiave] = lavoro
    esito = await asyncio.shield(lavoro)
    if not esito:
        return {"ok": False, "errore": "Non sono riuscita a riconoscere i pezzi."}
    return {"ok": True, **esito}


async def _riconosci_e_salva(chiave: str, immagine_b64: str, nome: str, nomi: list[str]) -> dict | None:
    try:
        esito = await creativita.riconosci_pezzi(immagine_b64, nome, nomi)
        if esito:
            await asyncio.to_thread(creativita.salva_pezzi, chiave, esito)
        return esito
    finally:
        _pezzi_in_corso.pop(chiave, None)


@app.post("/api/ologramma/schede")
async def api_ologramma_schede(request: Request):
    """Materiale, fissaggio, come si toglie, come funziona ogni componente: dai nomi dei pezzi, una volta sola per modello
    (la chiave è quella dei pezzi più i nomi: cambiano i nomi, si riscrivono)."""
    corpo = await request.body()
    if len(corpo) > 60_000:
        return JSONResponse({"ok": False, "errore": "Richiesta troppo grande."}, status_code=413)
    try:
        dati = json.loads(corpo)
        pezzi = [{"nome": str(p["nome"])[:60], "funzione": str(p.get("funzione") or "")[:160], "quanti": max(1, min(99, int(p.get("quanti") or 1))),
                  "misure": [round(float(m), 1) for m in (p.get("misure") or [])[:3]]} for p in (dati.get("pezzi") or [])[:24]]
        oggetto, funzione, chiave = str(dati.get("oggetto") or "")[:80], str(dati.get("funzione") or "")[:160], str(dati.get("chiave") or "")[:500]
    except (ValueError, AttributeError, TypeError, KeyError):
        return JSONResponse({"ok": False, "errore": "Richiesta non valida."}, status_code=400)
    if not pezzi:
        return JSONResponse({"ok": False, "errore": "Richiesta non valida."}, status_code=400)
    nomi = hashlib.sha1("|".join([oggetto, *(p["nome"].lower() for p in pezzi)]).encode()).hexdigest()[:12]
    chiave = f"schede|{chiave}|{nomi}"
    salvato = await asyncio.to_thread(creativita.pezzi_salvati, chiave)
    if salvato:
        return {"ok": True, **salvato}
    lavoro = _pezzi_in_corso.get(chiave)
    if lavoro is None:
        lavoro = _pezzi_in_corso[chiave] = asyncio.create_task(_schede_e_salva(chiave, oggetto, funzione, pezzi))
    esito = await asyncio.shield(lavoro)
    return {"ok": True, **esito} if esito else {"ok": False, "errore": "Non sono riuscita a scrivere le schede dei componenti."}


async def _schede_e_salva(chiave: str, oggetto: str, funzione: str, pezzi: list[dict]) -> dict | None:
    try:
        esito = await creativita.schede_pezzi(oggetto, funzione, pezzi)
        if esito:
            await asyncio.to_thread(creativita.salva_pezzi, chiave, esito)
        return esito
    finally:
        _pezzi_in_corso.pop(chiave, None)


@app.post("/api/ologramma/movimenti")
async def api_ologramma_movimenti(request: Request):
    """«Fallo funzionare»: che movimento fa ogni pezzo, dai nomi, dai posti e dalle misure (vedi movimenti.py). Una volta sola per
    modello, come le schede: cambiano i pezzi, si pensa di nuovo."""
    corpo = await request.body()
    if len(corpo) > 60_000:
        return JSONResponse({"ok": False, "errore": "Richiesta troppo grande."}, status_code=413)
    try:
        dati = json.loads(corpo)
        tre = lambda v: [round(max(-300.0, min(300.0, float(x))), 2) for x in (v[0], v[1], v[2])]  # noqa: E731
        pezzi = [{"nome": str(p["nome"])[:60], "funzione": str(p.get("funzione") or "")[:160], "centro": tre(p["centro"]), "misure": tre(p["misure"])}
                 for p in (dati.get("pezzi") or [])[:movimenti.MASSIMO_PEZZI]]
        oggetto, funzione, chiave = str(dati.get("oggetto") or "")[:80], str(dati.get("funzione") or "")[:160], str(dati.get("chiave") or "")[:500]
    except (ValueError, AttributeError, TypeError, KeyError, IndexError):
        return JSONResponse({"ok": False, "errore": "Richiesta non valida."}, status_code=400)
    if len(pezzi) < 2:
        return JSONResponse({"ok": False, "errore": "Richiesta non valida."}, status_code=400)
    impronta = hashlib.sha1(json.dumps([oggetto, [[p["nome"].lower(), p["centro"], p["misure"]] for p in pezzi]]).encode()).hexdigest()[:12]
    chiave = f"movimenti|{chiave}|{impronta}"
    salvato = await asyncio.to_thread(creativita.pezzi_salvati, chiave)
    if salvato:
        return {"ok": True, **salvato}
    lavoro = _pezzi_in_corso.get(chiave)
    if lavoro is None:
        lavoro = _pezzi_in_corso[chiave] = asyncio.create_task(_movimenti_e_salva(chiave, oggetto, funzione, pezzi))
    esito = await asyncio.shield(lavoro)
    return {"ok": True, **esito} if esito else {"ok": False, "errore": "Non sono riuscita a capire come si muove."}


async def _movimenti_e_salva(chiave: str, oggetto: str, funzione: str, pezzi: list[dict]) -> dict | None:
    try:
        esito = await movimenti.trova(oggetto, funzione, pezzi)
        if esito:
            await asyncio.to_thread(creativita.salva_pezzi, chiave, esito)
        return esito
    finally:
        _pezzi_in_corso.pop(chiave, None)


MASSIMO_FILMATO = 90_000_000


@app.post("/api/ologramma/filmato")
async def api_ologramma_filmato(file: UploadFile = File(...), nome: str = Form("")):
    """Il video dell'ologramma registrato dalla pagina («🎥 filma»): diventa un MP4 che si apre e si manda ovunque, in
    «ologrammi\\Filmati»."""
    dati = await file.read(MASSIMO_FILMATO + 1)
    if len(dati) > MASSIMO_FILMATO:
        return JSONResponse({"ok": False, "errore": "Video troppo grande."}, status_code=413)
    if not (dati[4:8] == b"ftyp" or dati[:4] == b"\x1a\x45\xdf\xa3"):
        return JSONResponse({"ok": False, "errore": "Non è un video valido."}, status_code=400)
    pulito = re.sub(r"\s+", " ", re.sub(r"[^\w\- ]+", "", nome)).strip(" .-")[:50] or "Ologramma"
    cartella = config.OLOGRAMMI / "Filmati"
    cartella.mkdir(parents=True, exist_ok=True)
    destinazione = await asyncio.to_thread(creativita.nome_libero, cartella, f"{pulito} {time.strftime('%Y-%m-%d %H.%M.%S')}", ".mp4")
    if not await asyncio.to_thread(creativita.salva_filmato, dati, destinazione):
        return JSONResponse({"ok": False, "errore": "Il video non si legge."}, status_code=400)
    log.info("Ologramma: filmato «%s» salvato", destinazione.name)
    return {"ok": True, "nome": destinazione.stem, "url": strumenti.url_media(destinazione)}


# --- La fotocamera del telefono per il PC ----------------------------------------------------------------------------
# Il PC (l'ologramma, «Modella con le mani») usa la fotocamera del telefono come una webcam. Il video va dritto dal
# telefono alla finestra del PC (WebRTC, come una videochiamata: nella rete di casa o con Tailscale); da qui passano i due
# messaggi per presentarsi, l'offerta del telefono e la risposta del PC. Se il collegamento diretto non riesce (reti che lo
# bloccano, telefono fuori casa) le immagini passano da qui, da un telefono collegato alla finestra del PC, una alla volta
# (vedi ws_fotocamera): si inoltrano e basta, nessuna viene salvata.
# Lo chiede il PC (tocca 📱 o «usa la fotocamera del telefono»: al telefono arriva l'avviso) oppure il telefono
# («📡 Presta al PC»: sul PC si apre l'ologramma con la sua fotocamera).
APRI_FOTOCAMERA = ("ologramma", "modella", "finestre", "scrivania")  # cosa si apre sul PC con la fotocamera del telefono
STUN_FOTOCAMERA = ["stun:stun.l.google.com:19302", "stun:stun.cloudflare.com:3478"]
MASSIMO_SDP = 20_000
_fotocamera: dict = {"giro": 0, "offerta": None, "risposta": None, "chiesta": 0.0, "avvisato": 0.0,
                     "aspettano": 0, "pronto": 0.0}
_fotocamera_novita = asyncio.Condition()


async def _novita_fotocamera():
    async with _fotocamera_novita:
        _fotocamera_novita.notify_all()


async def _aspetta_fotocamera(condizione, secondi: float = 25):
    async with _fotocamera_novita:
        try:
            await asyncio.wait_for(_fotocamera_novita.wait_for(condizione), secondi)
        except asyncio.TimeoutError:
            pass


def _sdp(dati: dict) -> str | None:
    sdp = str(dati.get("sdp") or "")
    return sdp if sdp.startswith("v=0") and len(sdp) <= MASSIMO_SDP else None


def _offerta_fresca(dopo: int = 0) -> dict | None:
    o = _fotocamera["offerta"]
    return o if o and o["id"] > dopo and time.time() - o["quando"] < 90 and not o.get("presa") else None


def _con_indirizzi_veri(sdp: str) -> str:
    """Una pagina senza permesso per la webcam si presenta con indirizzi nascosti («….local»), che molti telefoni non
    sanno trovare: accanto a ognuno si aggiungono quelli veri del PC (rete di casa e Tailscale), stessa porta."""
    veri = [ip for ip in dict.fromkeys([ip_rete(), remoto.stato.get("ip") or ""])
            if re.fullmatch(r"\d+(\.\d+){3}", ip) and not ip.startswith("127.")]
    righe = []
    for riga in sdp.split("\r\n"):
        righe.append(riga)
        m = re.fullmatch(r"a=candidate:(\S+) (\d+) udp (\d+) \S+\.local (\d+) typ host(.*)", riga, re.I)
        if m:
            righe += [f"a=candidate:{m[1]}{n} {m[2]} udp {max(int(m[3]) - n, 1)} {ip} {m[4]} typ host{m[5]}"
                      for n, ip in enumerate(veri, 1)]
    return "\r\n".join(righe)


@app.get("/api/fotocamera/stato")
async def api_fotocamera_stato():
    return {"stun": STUN_FOTOCAMERA, "aspettano": _fotocamera["aspettano"] > 0}


@app.get("/api/fotocamera/richiesta")
async def api_fotocamera_richiesta():
    """La pagina del telefono, finché resta aperta, aspetta che una finestra del PC voglia la fotocamera: come una webcam
    già collegata, non serve toccare niente (fino a 25 secondi per volta)."""
    _fotocamera["pronto"] = time.time()
    await _aspetta_fotocamera(lambda: _fotocamera["aspettano"] > 0)
    _fotocamera["pronto"] = time.time()
    return {"ok": _fotocamera["aspettano"] > 0}


@app.post("/api/fotocamera/chiedi")
async def api_fotocamera_chiedi(request: Request):
    """Una pagina del PC vuole la fotocamera del telefono: l'avviso arriva al telefono (non più di uno ogni 20 s)."""
    if not dal_pc(request):
        return Response(status_code=403)
    adesso = time.time()
    _fotocamera["chiesta"] = adesso
    avvisato, pronto = False, adesso - _fotocamera["pronto"] < 30 or _offerta_fresca() is not None
    if adesso - _fotocamera["avvisato"] > 20 and not pronto:
        _fotocamera["avvisato"] = adesso
        try:
            avvisato = await telefono_push.invia(
                "Il PC vuole usare la fotocamera del telefono: tocca qui e appoggia il telefono davanti a te.",
                "importante", titolo="📷 Fotocamera per il PC", forza=True, indirizzo="/static/fotocamera.html")
        except Exception as e:  # noqa: BLE001
            log.warning("Avviso della fotocamera al telefono non partito: %s", e)
    log.info("Fotocamera del telefono chiesta dal PC (%s)", "la pagina sul telefono è già aperta" if pronto
             else "avviso mandato al telefono" if avvisato else "nessun avviso")
    return {"ok": True, "avvisato": avvisato, "pronto": pronto, "telefono": telefono_push.attivo(), "stun": STUN_FOTOCAMERA}


@app.post("/api/fotocamera/offerta")
async def api_fotocamera_offerta(dati: dict):
    """Il telefono offre la sua fotocamera. Se sul PC nessuna pagina la sta aspettando, si apre l'ologramma o «Modella con
    le mani» (`per`: quello scelto sul telefono); vuoto = non aprire niente."""
    sdp = _sdp(dati)
    if not sdp:
        return JSONResponse({"ok": False, "errore": "Offerta non valida."}, status_code=400)
    _fotocamera["giro"] += 1
    _fotocamera["offerta"] = {"id": _fotocamera["giro"], "sdp": sdp, "quando": time.time(),
                              "lato": "environment" if dati.get("lato") == "environment" else "user"}
    _fotocamera["risposta"] = None
    await _novita_fotocamera()
    per = str(dati.get("per", "ologramma"))
    if per in APRI_FOTOCAMERA and (dati.get("subito") or (
            not _fotocamera["aspettano"] and time.time() - _fotocamera["chiesta"] > 3)):
        _mostra_finestra()
        await avvisi.invia_al_pc({"tipo": "fotocamera_telefono", "per": per})
    # quanti modi il telefono propone per arrivare dritto (mai quali): se sono tutti nascosti si capisce perché il video fa il giro lungo
    candidati = re.findall(r"^a=candidate:\S+ \d+ \S+ \d+ (\S+) \d+ typ (\w+)", sdp, re.M)
    log.info("Fotocamera del telefono offerta al PC (giro %d; strade: %d di casa, %d nascoste, %d da fuori)", _fotocamera["giro"],
             sum(t == "host" and not a.endswith(".local") for a, t in candidati), sum(a.endswith(".local") for a, _ in candidati),
             sum(t != "host" for _, t in candidati))
    return {"ok": True, "id": _fotocamera["giro"]}


@app.get("/api/fotocamera/offerta")
async def api_fotocamera_offerta_attesa(request: Request, dopo: int = 0):
    """La pagina del PC aspetta l'offerta del telefono (fino a 25 secondi per volta)."""
    if not dal_pc(request):
        return Response(status_code=403)
    _fotocamera["aspettano"] += 1  # la sta aspettando: niente ologramma in più, e il telefono già pronto si offre da solo
    try:
        await _novita_fotocamera()
        fine = time.time() + 25
        while _offerta_fresca(dopo) is None and time.time() < fine and not await request.is_disconnected():
            await _aspetta_fotocamera(lambda: _offerta_fresca(dopo) is not None, 2)
    finally:
        _fotocamera["aspettano"] -= 1
    o = _offerta_fresca(dopo)
    if not o:
        return {"ok": False}
    o["presa"] = True  # una pagina sola risponde
    return {"ok": True, "id": o["id"], "sdp": o["sdp"], "lato": o["lato"], "stun": STUN_FOTOCAMERA}


@app.post("/api/fotocamera/risposta")
async def api_fotocamera_risposta(dati: dict, request: Request):
    if not dal_pc(request):
        return Response(status_code=403)
    sdp = _sdp(dati)
    o = _fotocamera["offerta"]
    if not sdp or not o or dati.get("id") != o["id"]:
        return JSONResponse({"ok": False, "errore": "Risposta non valida."}, status_code=400)
    _fotocamera["risposta"] = {"id": o["id"], "sdp": _con_indirizzi_veri(sdp)}
    await _novita_fotocamera()
    return {"ok": True}


@app.post("/api/fotocamera/via")
async def api_fotocamera_via(dati: dict, request: Request):
    """La pagina del PC dice per quale strada arriva il video (solo per il diario: se non arriva si capisce perché)."""
    if not dal_pc(request):
        return Response(status_code=403)
    strada = {"diretta": "dritto dal telefono", "pc": "passando dal PC"}.get(str(dati.get("via")), "non arrivato")
    log.info("Fotocamera del telefono: video %s (giro %s, dopo %.1f s)", strada, int(dati.get("id") or 0),
             min(float(dati.get("secondi") or 0), 999))
    if dati.get("alsecondo"):  # dopo un po' di video: quanto corre davvero
        log.info("Fotocamera del telefono: %.0f immagini al secondo, vecchie di %.0f ms (%s)", min(float(dati["alsecondo"]), 999),
                 min(float(dati.get("ritardo") or 0), 9999), re.sub(r"[^\w .-]", "", str(dati.get("modo") or "?"))[:20])
    return {"ok": True}


MASSIMO_FOTOGRAMMA = 1_500_000
_canali_fotocamera: dict = {"telefono": None, "pc": None}


@app.websocket("/ws/fotocamera")
async def ws_fotocamera(collegamento: WebSocket, parte: str = "", id: int = 0):
    """La seconda strada del video: il telefono manda i fotogrammi (JPEG) e la pagina del PC li riceve. Qui non si
    accumula niente: il telefono manda il prossimo solo quando la pagina ha confermato quello di prima, così il ritardo non
    cresce mai. Vale solo per l'offerta in corso (`id`), e a riceverli può essere soltanto il PC."""
    locale = dal_pc(collegamento)
    if not origine_ok(collegamento) or not _autorizzato(locale, collegamento.cookies) or parte not in _canali_fotocamera \
            or (parte == "pc" and not locale) or id != _fotocamera["giro"] or not id:
        await collegamento.close(code=4403)
        return
    await collegamento.accept()
    prima, _canali_fotocamera[parte] = _canali_fotocamera[parte], collegamento
    if prima is not None:
        await _chiudi_canale(prima)
    altra = "pc" if parte == "telefono" else "telefono"

    async def passa(testo: str | None = None, dati: bytes | None = None):
        verso = _canali_fotocamera[altra]
        if verso is None:
            return
        try:
            await (verso.send_bytes(dati) if dati is not None else verso.send_text(testo))
        except (RuntimeError, WebSocketDisconnect):
            pass  # se n'è appena andata: ci pensa il suo ciclo

    if _canali_fotocamera[altra] is not None:  # ci sono tutti e due: si può cominciare
        for c in (collegamento, _canali_fotocamera[altra]):
            try:
                await c.send_text('{"insieme":1}')
            except (RuntimeError, WebSocketDisconnect):
                pass
    try:
        while True:
            m = await collegamento.receive()
            if m["type"] == "websocket.disconnect":
                break
            if m.get("bytes") is not None:
                if parte == "telefono" and len(m["bytes"]) <= MASSIMO_FOTOGRAMMA:
                    await passa(dati=m["bytes"])
            elif m.get("text") and len(m["text"]) <= 500:
                await passa(testo=m["text"])
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        if _canali_fotocamera[parte] is collegamento:
            _canali_fotocamera[parte] = None
            await passa(testo='{"solo":1}')


async def _chiudi_canale(collegamento: WebSocket):
    try:
        await collegamento.close(code=4000)
    except (RuntimeError, WebSocketDisconnect):
        pass


@app.get("/api/fotocamera/risposta")
async def api_fotocamera_risposta_attesa(id: int = 0):
    """Il telefono aspetta la risposta del PC alla sua offerta."""
    pronta = lambda: (_fotocamera["risposta"] or {}).get("id") == id  # noqa: E731
    await _aspetta_fotocamera(pronta)
    return {"ok": True, "sdp": _fotocamera["risposta"]["sdp"]} if pronta() else {"ok": False}


@app.post("/api/fotocamera/fine")
async def api_fotocamera_fine(dati: dict):
    o = _fotocamera["offerta"]
    if o and dati.get("id") in (None, o["id"]):
        _fotocamera["offerta"] = _fotocamera["risposta"] = None
        await _novita_fotocamera()
    return {"ok": True}


MASSIMO_FOTO_3D = 12_000_000
_foto_3d_in_corso: set = set()


@app.post("/api/fotocamera/foto3d")
async def api_fotocamera_foto3d(request: Request):
    """📸 «Fanne un 3D»: la foto scattata dal telefono diventa un modello 3D sul PC (qualche minuto, in sottofondo).
    Quando è pronto si apre nell'ologramma e arriva l'avviso."""
    corpo = await request.body()
    if len(corpo) > MASSIMO_FOTO_3D:
        return JSONResponse({"ok": False, "errore": "Foto troppo grande."}, status_code=413)
    try:
        dati = json.loads(corpo)
        immagine, dritta = str(dati.get("immagine") or ""), dati.get("dritta") is True
    except (ValueError, AttributeError):
        return JSONResponse({"ok": False, "errore": "Richiesta non valida."}, status_code=400)
    prefisso = "data:image/jpeg;base64,"
    if not immagine.startswith(prefisso) or not re.fullmatch(r"[A-Za-z0-9+/=]+", immagine[len(prefisso):]):
        return JSONResponse({"ok": False, "errore": "Richiesta non valida."}, status_code=400)
    if _foto_3d_in_corso:
        return {"ok": False, "errore": "Sto già facendo un modello da una foto: aspetta che finisca."}
    import base64

    config.CARICATI.mkdir(parents=True, exist_ok=True)
    percorso = config.CARICATI / f"foto_telefono_{time.strftime('%Y%m%d_%H%M%S')}.jpg"
    try:
        percorso.write_bytes(base64.b64decode(immagine[len(prefisso):]))
    except (ValueError, OSError):
        return JSONResponse({"ok": False, "errore": "La foto non è arrivata bene."}, status_code=400)
    memoria.imposta("ultima_immagine", str(percorso))
    lavoro = asyncio.create_task(_foto_in_3d(percorso, dritta))
    _foto_3d_in_corso.add(lavoro)
    lavoro.add_done_callback(_foto_3d_in_corso.discard)
    return {"ok": True}


async def _nome_della_foto(percorso: Path) -> str:
    """Due o tre parole su cosa c'è nella foto (per il nome del file e del modello)."""
    import base64

    try:
        msg, _ = await asyncio.wait_for(llm.chat([{"role": "user", "content": [
            {"type": "text", "text": "Che oggetto principale c'è in questa foto? Rispondi solo con il nome, da 1 a 3 "
                                     "parole in italiano, senza articolo e senza punto."},
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,"
                                                + base64.b64encode(percorso.read_bytes()).decode()}}]}],
            visione=True, max_token=20, temperatura=0.1, locale=False), 25)
        nome = re.sub(r"[^\w' \-]+", "", (msg.content or "").strip()).strip()[:40]
        return nome or "oggetto fotografato"
    except Exception as e:  # noqa: BLE001
        log.info("Nome della foto non trovato: %s", e)
        return "oggetto fotografato"


async def _foto_in_3d(percorso: Path, dritta: bool = False):
    await avvisi.notifica("🧊 Faccio il modello 3D dalla foto del telefono: ci vuole qualche minuto.",
                          categoria="suggerimento", parla=False, mostra=False)
    try:
        fatto = await creativita.modello_3d_ia("dalla foto", "modello 3D dalla foto", 100, immagine=percorso, foto_vera=True,
                                               dritta=dritta)
    except Exception as e:  # noqa: BLE001
        log.warning("Modello 3D dalla foto non riuscito: %s", e)
        await avvisi.notifica(f"Il modello 3D dalla foto non è riuscito: {e}", categoria="avviso", parla=False,
                              telefono="sempre")
        return
    foto = fatto["foto"]
    if foto.get("persona"):  # la foto di una persona resta sul PC: per il nome non serve chiedere a nessuno
        nome = "busto" if foto.get("busto") else "figura"
    else:
        nome = await _nome_della_foto(percorso)
    fatto = await asyncio.to_thread(creativita.dai_nome, fatto, nome)
    stl = fatto["stl"]
    memoria.imposta("ultimo_modello3d", str(stl))
    l, p, h = fatto["misure_mm"]
    url = strumenti.url_media(stl)
    manca = (" Nella foto l'oggetto era tagliato dal bordo, quindi quella parte me la sono inventata: rifalla con tutto "
             "dentro e viene meglio." if foto.get("esce") and not foto.get("busto") else "")
    # con l'ologramma aperto (la fotocamera del telefono collegata) si apre lì; se no compare nel visore 3D
    await avvisi.notifica(f"🧊 Ecco «{nome}» in 3D dalla foto del telefono: {l:.0f} × {p:.0f} × {h:.0f} mm. Lo trovi "
                          f"anche nell'elenco dell'ologramma.{manca}", categoria="suggerimento", parla=True, telefono="sempre",
                          ui=[{"tipo": "modello3d", "url": url, "nome": nome, "percorso": str(stl)}])


# --- La memoria condivisa con l'app del telefono (che funziona anche a PC spento, con la sua copia della memoria) ------
def _correzioni_ascolto() -> dict:
    from . import pronuncia

    return dict(list(pronuncia.leggi()["ascolto"].items())[:200])


def _pronunce() -> dict:
    from . import pronuncia

    return dict(list(pronuncia.leggi()["voce"].items())[:200])


def _regole_posta() -> dict:
    from . import posta

    return posta.regole()


def _istantanea_memoria() -> dict:
    adesso = time.time()
    return {
        "fatti": memoria.elenco_fatti(80),
        # quello che sa di lui già riordinato (senza le routine misurate): al telefono costa meno dei fatti uno per uno
        "profilo": apprendimento.testo_profilo(massimo=1600, senza=("routine",)),
        # le parole che il riconoscimento sbaglia sempre e che l'utente ha insegnato a correggere: anche a PC spento
        "correzioni": _correzioni_ascolto(),
        # le regole dette dall'utente dopo l'ultimo riordino del profilo (le altre sono già lì dentro) e i suoi modi di dire
        "lezioni": memoria.lezioni(12, dal=(apprendimento.profilo() or {}).get("quando", 0)),
        "modi": [{"frase": m["frase"], "vuol_dire": m["vuol_dire"]} for m in capire.modi()],
        # e quelle che ha insegnato a dire bene (per quando il telefono parla da solo)
        "pronunce": _pronunce(),
        "impegni": [{"id": i["id"], "testo": memoria.impegno_con_chiamata(i["testo"])[0], "quando": i["quando"],
                     "ripeti": i.get("ripeti") or ""}
                    for i in memoria.impegni_tra(adesso - 3600, adesso + 60 * 86400)],
        "liste": {n: [v["voce"] for v in voci] for n, voci in memoria.tutte_le_liste().items()},
        # solo la chat del telefono: quella del PC resta sul PC (le due chat sono separate)
        "cronologia": [{"ruolo": m["ruolo"], "testo": m["testo"][:600]} for m in memoria.cronologia(30, "telefono")],
        # le conversazioni cancellate su richiesta: il telefono toglie anche il suo archivio fino a quel momento
        "chat_cancellata": memoria.leggi("chat_cancellata", 0) or 0,
        # quali email sono importanti per lui (le sue regole): la posta di Gmail il telefono la divide anche a PC spento
        "posta_regole": _regole_posta(),
        # bollette, rate, documenti: per sentirle e segnarle anche a PC spento
        "scadenze": [{k: s.get(k) for k in ("id", "cosa", "giorno", "importo", "ripeti")} for s in scadenze.aperte()[:40]],
        "posta_gruppi": posta.gruppi_tuoi(),  # e di che tipo sono («quelle dello Studio Verdi sono di lavoro»)
        "utente": {"nome": config.NOME_UTENTE, "citta": memoria.leggi("citta_meteo", config.CITTA_METEO)},
        # il diario delle due Morgane: quello che ognuna ha imparato su di lui, per l'altra
        "diario": memoria.diario_morgane(60),
        # la voce: quella del PC (Qwen) imita una voce di Google Gemini; a PC spento il telefono usa quella originale
        "voce": {"nome": voce.scelta()[1] or config.VOCE_GEMINI,
                 "modelli": [m.strip() for m in config.VOCE_GEMINI_MODELLI.split(",") if m.strip()],
                 "stile": config.VOCE_STILE},
        "ora": adesso,
    }


@app.get("/api/memoria/condivisa")
async def api_memoria_condivisa():
    """La copia della memoria per il telefono: ricordi, impegni, liste, ultimi messaggi."""
    return _istantanea_memoria()


_da_imparare: list[str] = []  # funzioni chieste al telefono mentre il PC era spento
_imparando: set = set()


def _applica_cambio(c: dict, adesso: float, dal_telefono: list) -> int:
    """Una modifica fatta sul telefono senza PC. `ts` è quando l'utente l'ha fatta (le pagine vecchie non lo
    mandano: allora vale adesso). Vale l'ultima decisione: una cosa tolta sul PC dopo non torna, una cosa aggiunta
    sul PC dopo non viene tolta."""
    tipo = c.get("tipo")
    try:
        ts = min(float(c.get("ts") or adesso), adesso + 300)  # (orologi del telefono un po' avanti)
    except (TypeError, ValueError):
        ts = adesso
    if tipo == "diario":
        if memoria.annota_morgane("telefono", str(c.get("genere") or "importante"), str(c.get("testo") or ""),
                                  ident=str(c.get("id") or "") or None, quando=float(c.get("quando") or adesso)):
            dal_telefono.append(str(c.get("testo") or "")[:300])
            return 1
        return 0
    if tipo == "ricorda":
        testo = str(c["testo"]).strip()[:300]
        if memoria.cancellato_dopo("fatto", memoria.normalizza(testo), ts):
            return 0  # dimenticato sul PC dopo che il telefono l'aveva imparato
        return int(memoria.ricorda(testo))
    if tipo == "dimentica" and len(str(c.get("testo", "")).strip()) >= 3:
        return memoria.dimentica_simili(str(c["testo"])[:100], prima_di=ts) or memoria.dimentica_lezioni(str(c["testo"])[:100], prima_di=ts)
    if tipo == "lezione":  # «d'ora in poi…» detto al telefono a PC spento: ripassa dagli stessi controlli di qui
        regola = imparare.regola_detta(str(c.get("testo") or "")[:400])
        return int(bool(regola) and memoria.aggiungi_lezione(regola))
    if tipo in ("modo", "togli_modo") and str(c.get("frase") or "").strip():  # «quando dico X intendo Y»
        frase, vuol_dire = str(c["frase"])[:60], str(c.get("vuol_dire") or "")[:200]
        if tipo == "togli_modo":
            return int(capire.dimentica_modo(frase))
        return int(len(vuol_dire.strip()) >= 2 and capire.insegna(frase, vuol_dire).startswith(("Imparato", "D'accordo")))
    if tipo == "correzione":  # una parola che il telefono aveva sentito male, corretta dall'utente
        from . import pronuncia
        sentito, giusto = c.get("sentito"), c.get("giusto")
        return int(isinstance(sentito, str) and isinstance(giusto, str) and pronuncia.impara_ascolto(sentito, giusto).startswith("Fatto"))
    if tipo == "impegno":
        quando, testo = float(c["quando"]), str(c["testo"]).strip()[:200]
        ripeti = str(c.get("ripeti") or "")
        if not testo or memoria.impegno_doppione(testo, quando):  # anche «Pallavolo» = «Pallavolo (fino alle 23:00)»
            return 0
        if memoria.impegno_cancellato_dopo(testo, quando, ts):
            return 0  # c'era anche sul PC, e lì è stato cancellato dopo
        if quando > adesso or ripeti in memoria.RIPETIZIONI:
            nuovo = memoria.aggiungi_impegno(testo, quando, ripeti)
            if c.get("insisti"):
                insistenza.segna(memoria.impegno_con_chiamata(testo)[0])
            if quando <= adesso:  # già detto dal telefono: qui si prepara solo la volta successiva
                memoria.segna_avvisato(nuovo, 2)
            return 1
        return 0
    if tipo == "togli_impegno" and len(str(c.get("testo", "")).strip()) >= 3:
        quando = float(c["quando"]) if c.get("quando") else None
        return memoria.togli_impegni_simili(str(c["testo"])[:200], quando, prima_di=ts)
    if tipo == "avvisato":  # il telefono l'ha già detto a PC spento: il PC non lo ripete (e prepara la volta dopo)
        ident = int(c["id"]) if str(c.get("id", "")).isdigit() else None
        riga = memoria.impegno(ident) if ident else None
        if riga and c.get("quando") and abs(riga["quando"] - float(c["quando"])) > 61:
            riga = None  # quell'id adesso è un'altra volta (si ripete): si cerca quella giusta
        if not riga and c.get("testo") and c.get("quando"):
            riga = memoria.impegno_doppione(str(c["testo"]), float(c["quando"]))
        if riga and memoria.stato_impegno(riga["id"]) in (0, 1):
            memoria.segna_avvisato(riga["id"], 2)
            return 1
        return 0
    if tipo == "lista":
        lista, voce_lista = str(c["lista"]), str(c["voce"]).strip()[:120]
        if memoria.cancellato_dopo("lista", memoria._chiave_lista(lista, voce_lista), ts):
            return 0  # tolta sul PC dopo che il telefono l'aveva aggiunta
        return len(memoria.aggiungi_a_lista(lista, [voce_lista]))
    if tipo == "togli_lista":
        return memoria.togli_da_lista(str(c["lista"]), str(c["voce"]), prima_di=ts)
    if tipo == "scadenza":  # segnata sul telefono a PC spento
        importo = c.get("importo")
        scadenze.aggiungi(str(c.get("cosa") or "")[:120], str(c.get("giorno") or ""), float(importo) if importo else None, str(c.get("ripeti") or ""))
        return 1
    if tipo in ("scadenza_fatta", "scadenza_togli"):
        quale = next((q for q in (str(c.get("id") or ""), str(c.get("cosa") or "")) if q and len(scadenze.trova(q)) == 1), "")
        # quella di gennaio segnata fatta sia sul PC sia sul telefono: una volta sola, non anche febbraio
        if quale and tipo == "scadenza_fatta" and c.get("giorno") and scadenze.trova(quale)[0]["giorno"] > str(c["giorno"]):
            return 0
        if quale:
            (scadenze.fatta if tipo == "scadenza_fatta" else scadenze.togli)(quale)
        return int(bool(quale))
    if tipo == "posta_gruppo":  # «le email di X sono di lavoro» detto a PC spento
        chi, gruppo = str(c.get("chi") or "").strip().lower()[:120], str(c.get("gruppo") or "")
        if len(chi) < 3 or (gruppo and gruppo not in posta.GRUPPI_SCELTI):
            return 0
        tuoi = {**posta.gruppi_tuoi(), chi: gruppo}
        memoria.imposta("posta_gruppi", json.dumps({k: v for k, v in tuoi.items() if v}, ensure_ascii=False))
        return 1
    if tipo == "posta_regola":  # «le email di X (non) sono importanti» detto a PC spento (chi = indirizzo, @dominio o nome)
        chi, livello = str(c.get("chi") or "").strip().lower()[:120], c.get("livello")
        regole_posta = posta.regole()
        if len(chi) < 3 or (livello not in ("importante", "non_importante") and chi not in regole_posta):
            return 0
        if livello in ("importante", "non_importante"):
            regole_posta[chi] = livello
        else:
            regole_posta.pop(chi)
        memoria.imposta("posta_regole", json.dumps(regole_posta, ensure_ascii=False))
        return 1
    if tipo == "impara" and len(str(c.get("richiesta") or "").strip()) > 5:  # «impara a…» detto a PC spento: comincia adesso
        _da_imparare.append(" ".join(str(c["richiesta"]).split())[:600])
        return 1
    if tipo == "messaggio" and c.get("ruolo") in ("user", "assistant") and str(c.get("testo", "")).strip():
        memoria.aggiungi_messaggio("telefono", c["ruolo"], str(c["testo"])[:2000], config.NOME_UTENTE if c["ruolo"] == "user" else "",
                                   quando=float(c.get("ts") or 0) or None)
        return 1
    return 0


@app.post("/api/memoria/condivisa")
async def api_unisci_memoria(dati: dict):
    """Quello che è successo sul telefono mentre il PC era spento entra nella memoria del PC (senza doppioni).
    Ogni modifica ha un suo nome («cid»): se arriva due volte (la risposta di prima si era persa per strada) conta
    una volta sola. In «ricevuti» tornano i nomi arrivati: il telefono toglie dalla sua coda solo quelli."""
    applicati, adesso = 0, time.time()
    dal_telefono = []  # le righe nuove del diario scritte dalla Morgana del telefono
    ricevuti, elaborati = [], 0
    for c in (dati.get("cambi") or [])[:300]:
        elaborati += 1
        if not isinstance(c, dict):
            continue
        ident = str(c.get("cid") or "")[:64]
        if ident and memoria.cambio_applicato(ident):
            ricevuti.append(ident)
            continue
        try:
            applicati += _applica_cambio(c, adesso, dal_telefono)
        except (KeyError, ValueError, TypeError):
            pass
        if ident:
            ricevuti.append(ident)
            memoria.segna_cambi_applicati([ident])
    if applicati:
        log.info("Memoria condivisa: %d cambi arrivati dal telefono (fatti a PC spento)", applicati)
    while _da_imparare:
        compito = asyncio.create_task(_sicuro(capacita.dal_telefono(_da_imparare.pop(0)), "funzione chiesta dal telefono"))
        _imparando.add(compito)
        compito.add_done_callback(_imparando.discard)
    if elaborati:
        memoria.pulisci_cancellati()
    if dal_telefono:  # come in un gruppo: nella chat del PC, in silenzio, quello che ha imparato l'altra Morgana
        await avvisi.notifica("📱 Dal diario della Morgana del telefono: " + " · ".join(dal_telefono[:5]), "diario",
                              parla=False, mostra=False,
                              ricorda="[Diario] La Morgana del telefono ha annotato: " + " | ".join(dal_telefono[:5]))
    return {"applicati": applicati, "ricevuti": ricevuti, "elaborati": elaborati, **_istantanea_memoria()}


@app.post("/api/telefono/chat")
async def api_chat_passate(dati: dict, request: Request):
    """Le chat passate sul telefono: gli manda i messaggi che non ha ancora (`dopo`: il numero dell'ultimo avuto) e toglie da qui
    quelli delle chat eliminate lì (`tolte`: da che momento a che momento, con l'ora del telefono)."""
    if not (_telefono_collegato(request) or dal_pc(request)):
        return JSONResponse({"errore": "Solo per i telefoni collegati con il codice."}, status_code=403)
    adesso, via = time.time(), 0
    try:
        scarto = adesso - float(dati.get("ora") or adesso)
        tolte = [(float(da) + scarto, float(a) + scarto) for da, a in (dati.get("tolte") or [])[:300]]
        dopo, quanti = max(int(dati.get("dopo") or 0), 0), min(max(int(dati.get("quanti") or 1500), 1), 3000)
    except (TypeError, ValueError):
        return JSONResponse({"errore": "Richiesta non valida."}, status_code=400)
    for da, a in tolte:
        if 0 < a - da < 86400:  # uno scambio dura minuti: un periodo lungo è un errore, e non cancella niente
            via += await asyncio.to_thread(memoria.togli_dal_telefono, da, a)
    if via:
        log.info("Chat eliminate sul telefono: tolti %d messaggi anche da qui", via)
    righe, ultimo = await asyncio.to_thread(memoria.chat_del_telefono, dopo, quanti)
    return {"ora": adesso, "ultimo": ultimo, "tolti": via,
            "messaggi": [[r["ruolo"], (r["testo"] or "")[:8000], round(r["ts"] or 0, 1)] for r in righe]}


@app.post("/api/telefono/chiavi")
async def api_chiavi_telefono(request: Request):
    """«Morgana anche a PC spento»: le chiavi gratuite dei cervelli vanno sul telefono collegato con il codice (da
    sole appena si collega, rinnovate una volta al giorno; se l'utente le toglie dal telefono tornano solo con «Attiva»),
    così a PC spento o con Morgana chiusa il telefono pensa da solo. Mai a chi non è collegato, mai scritte nel registro."""
    if not telefono_app.dispositivo(request.cookies.get(BISCOTTO_APP)):
        return JSONResponse({"errore": "Solo per i telefoni collegati con il codice."}, status_code=403)
    log.info("Chiavi dei cervelli copiate sul telefono collegato (per usarlo anche a PC spento)")
    # con la posta di Gmail collegata, anche l'indirizzo del suo script e la parola: il telefono la legge da solo
    return {k: config.env(n) or "" for k, n in (("groq", "GROQ_API_KEY"), ("gemini", "GEMINI_API_KEY"),
                                                 ("openrouter", "OPENROUTER_API_KEY"), ("gmail", "GMAIL_SCRIPT"),
                                                 ("gmail_parola", "GMAIL_PAROLA"))}


async def _pagine_nuove():
    """Una funzione appena arrivata ha portato i suoi file: le finestre si rileggono appena sono libere."""
    _versione["quando"] = 0.0
    await avvisi.invia_a_tutti({"tipo": "aggiornata", "versione": await asyncio.to_thread(versione_web)})


async def _funzioni_da_rinnovare():
    """La base si è aggiornata: anche le funzioni prese dal magazzino passano alla versione nuova (vale dalla prossima apertura)."""
    await asyncio.sleep(90)
    fatte = []
    for quale in await asyncio.to_thread(pacchetti.da_rinnovare, aggiornamenti_pc.ricevuta()):
        try:
            await asyncio.to_thread(pacchetti.rinnova, quale)
            fatte.append(funzioni.SERIE[quale]["nome"])
        except pacchetti.Problema as e:
            log.info("Funzione «%s» non rinnovata: %s", quale, e)
    if fatte:
        await avvisi.notifica(f"Ho aggiornato anche {', '.join(fatte)}: valgono dalla prossima volta che mi apri.", "suggerimento", parla=False)


@app.get("/api/versione")
async def api_versione():
    """Per l'aggiornamento automatico delle finestre e dell'app sul telefono (libero: non dice niente di personale)."""
    return {"versione": await asyncio.to_thread(versione_web)}


@app.get("/api/non_disturbare")
async def api_non_disturbare():
    return utilita.non_disturbare()


@app.post("/api/non_disturbare")
async def api_imposta_non_disturbare(dati: dict):
    return utilita.imposta_non_disturbare(dati.get("attivo"), dati.get("da"), dati.get("a"))


@app.get("/api/backup")
async def api_elenco_backup():
    return {"backup": utilita.elenco_backup(), "cartella": str(utilita.CARTELLA_BACKUP)}


@app.post("/api/backup")
async def api_fai_backup():
    f = await asyncio.to_thread(utilita.fai_backup)
    return {"ok": True, "nome": f.name, "mb": round(f.stat().st_size / 1e6, 1)}


@app.post("/api/impostazioni/citta")
async def api_citta(dati: dict):
    """⚙️ Impostazioni: la città del meteo (del riquadro in alto e del saluto)."""
    m = await servizi.meteo(str(dati.get("citta") or "")[:60]) if dati.get("citta") else None
    if not m:
        return JSONResponse({"errore": "Città non trovata."}, status_code=404)
    memoria.imposta("citta_meteo", m["citta"])
    return {"citta": m["citta"], "meteo": m}


# --- L'aspetto: tema, sfera o ologramma, quali tasti si vedono (il volto è fisso: i disegni in web/volto) ------------
@app.get("/api/interfaccia")
async def api_interfaccia():
    return {"impostazioni": aspetto.interfaccia(), "temi": aspetto.TEMI, "tasti": aspetto.TASTI,
            "avatar": aspetto.avatar_attuale(),
            "utente": {"nome": config.NOME_UTENTE, "citta": memoria.leggi("citta_meteo", config.CITTA_METEO)}}


async def _avvisa_interfaccia():
    """Tutte le finestre aperte (PC, Visore, telefono) cambiano subito tema o aspetto."""
    await avvisi.invia_a_tutti({"tipo": "interfaccia", "impostazioni": aspetto.interfaccia(),
                                "avatar": aspetto.avatar_attuale()})


@app.post("/api/interfaccia")
async def api_cambia_interfaccia(dati: dict):
    tasti = dati.get("tasti_nascosti")
    aspetto.aggiorna(tema=dati.get("tema"), forma=dati.get("forma"),
                     tasti_nascosti=[t for t in tasti if isinstance(t, str)] if isinstance(tasti, list) else None,
                     chat=dati["chat"] if isinstance(dati.get("chat"), bool) else None)
    await _avvisa_interfaccia()
    return await api_interfaccia()


@app.get("/api/carattere")
async def api_carattere():
    return carattere.tutto()


@app.post("/api/carattere")
async def api_cambia_carattere(dati: dict):
    """Come parla (modo, lunghezza, due righe scritte da lui) oppure uno stile pronto: tema e carattere insieme."""
    stile = carattere.STILI.get(dati.get("stile"))
    if stile:
        carattere.imposta(modo=stile[1]["modo"], lunghezza=stile[1]["lunghezza"])
        aspetto.aggiorna(tema=stile[1]["tema"])
        await _avvisa_interfaccia()
    else:
        carattere.imposta(**{k: dati[k] for k in ("modo", "lunghezza", "regole") if isinstance(dati.get(k), str)}, reazioni=dati.get("reazioni"))
    return carattere.tutto()


@app.get("/api/timer")
async def api_timer():
    """I timer in corso, per gli anelli nella pagina."""
    return {"adesso": time.time(), "timer": memoria.timer_attivi()}


@app.delete("/api/timer/{ident}")
async def api_ferma_timer(ident: int):
    if any(t["id"] == ident for t in memoria.timer_attivi()):
        memoria.cancella_impegno(ident)
    return await api_timer()


# --- Le migliorie: i pezzi che Morgana aggiunge alla sua finestra quando glieli chiedi (vedi migliorie.py) ----------------
@app.get("/api/migliorie")
async def api_migliorie():
    return migliorie.stato()


@app.post("/api/migliorie")
async def api_migliorie_azione(dati: dict):
    azione, uno = str(dati.get("azione") or ""), str(dati.get("id") or "")
    richiesta = str(dati.get("richiesta") or "").strip()[:300]
    try:
        if azione == "crea" and richiesta:
            serie = migliorie._di_serie(richiesta)
            if serie:
                migliorie.accendi_di_serie(serie, richiesta)
            else:
                migliorie.comincia(richiesta)
        elif azione == "serie" and uno in migliorie.PRONTE:
            migliorie.accendi_di_serie(uno)
        elif azione == "cambia" and richiesta and migliorie._scheda(uno):
            migliorie.comincia(richiesta, migliorie._scheda(uno))
        elif azione == "installa":
            migliorie.installa(uno)
        elif azione == "togli":
            migliorie.spegni(uno)
        elif azione in ("metti_via", "butta"):
            migliorie.metti_via(uno, "me l'hai chiesto")
        elif azione == "ferma":
            await migliorie.ferma()
        else:
            return JSONResponse({"errore": "Richiesta non valida."}, status_code=400)
    except migliorie.Problema as e:
        testo = str(e)
        return {"errore": testo[:1].upper() + testo[1:] + "."}
    await migliorie._avvisa()
    return migliorie.stato()


@app.get("/api/migliorie/{uno}/pagina")
async def api_miglioria_pagina(uno: str):
    html = migliorie.pagina(uno)
    if html is None:
        return PlainTextResponse("Non c'è.", status_code=404)
    return Response(html, media_type="text/html; charset=utf-8", headers={"Content-Security-Policy": migliorie.RECINTO})


# un programma fatto da Morgana, aperto nel browser: la pagina che lo ospita gli conserva i dati (vedi programmatore.py)
@app.get("/programma/{percorso:path}")
async def pagina_programma(percorso: str):
    html = await asyncio.to_thread(programmatore.pagina_ospite, percorso)
    return Response(html, media_type="text/html; charset=utf-8", headers={"Cache-Control": "no-cache"}) if html else PlainTextResponse("Non c'è.", status_code=404)


@app.post("/api/programmi/memoria")
async def api_programmi_memoria(request: Request):
    d = await request.json()
    fatto = isinstance(d, dict) and await asyncio.to_thread(programmatore.salva_dati, str(d.get("percorso") or ""), d.get("dati"))
    return {"ok": bool(fatto)}


@app.post("/api/programmi/cartella")
async def api_programmi_cartella(request: Request):
    """Apre sul PC la cartella di un programma (solo dal PC)."""
    s = programmatore.scheda(str((await request.json()).get("id") or ""))
    if not s or not dal_pc(request):
        return {"ok": False}
    os.startfile(str(programmatore.cartella_di(s)))
    return {"ok": True}


@app.get("/api/migliorie/{uno}/foto")
async def api_miglioria_foto(uno: str):
    foto = migliorie.CARTELLA / uno / "foto.png"
    if not migliorie._scheda(uno) or not foto.is_file():
        return PlainTextResponse("Non c'è.", status_code=404)
    return FileResponse(foto, media_type="image/png")


@app.post("/api/migliorie/{uno}/dati")
async def api_miglioria_dati(uno: str, dati: dict):
    return {"ok": migliorie.salva_dati(uno, dati.get("dati"))}


# --- L'app del telefono su misura: aggiornarla, e le funzioni che ci aggiunge Morgana (vedi app_su_misura.py) ----------------
@app.post("/api/telefono/app/sincronizza")
async def api_app_sincronizza(dati: dict):
    cambiato = any(dati.get(k) for k in ("coda", "nuove"))
    d = app_su_misura.sincronizza(dati)
    if cambiato:
        await migliorie._avvisa()
    return d


@app.post("/api/telefono/app")
async def api_app_azione(dati: dict):
    d = await app_su_misura.azione(dati)
    return JSONResponse(d, status_code=400) if d.get("errore") == "Richiesta non valida." else d


@app.post("/api/telefono/app/aggiorna")
async def api_app_aggiorna():
    return await app_su_misura.aggiorna_app()


# --- Le capacità su misura: le funzioni che Morgana impara da sola per chi la usa (vedi capacita.py) ----------------------
@app.get("/api/capacita")
async def api_capacita():
    return await asyncio.to_thread(capacita.stato)


@app.post("/api/capacita")
async def api_capacita_azione(dati: dict):
    azione, uno = str(dati.get("azione") or ""), str(dati.get("id") or "")
    richiesta, scheda = str(dati.get("richiesta") or "").strip()[:900], capacita.scheda(uno)
    try:
        if azione == "impara" and richiesta:
            tornata = await capacita.impara(richiesta)
            if tornata:  # la sapeva già fare: era tra quelle messe via
                return {**capacita.stato(), "detto": tornata}
        elif azione == "migliora" and richiesta and scheda:
            capacita.comincia(richiesta, scheda)
        elif azione in ("accendi", "spegni"):
            capacita.accendi(uno, azione == "accendi")
        elif azione == "annulla":
            capacita.torna_indietro(uno)
        elif azione in ("metti_via", "butta"):
            capacita.metti_via(uno, "me l'hai chiesto")
        elif azione == "da_sola":
            capacita.imposta_da_sola(str(dati.get("stato") or ""))
        elif azione == "idee" and richiesta:
            await capacita.idee(richiesta)
        elif azione == "ferma":
            await capacita.ferma()
        else:
            return JSONResponse({"errore": "Richiesta non valida."}, status_code=400)
    except capacita.Problema as e:
        testo = str(e)
        return {"errore": testo[:1].upper() + testo[1:] + "."}
    except llm.NessunCervello:
        return {"errore": "Adesso i cervelli online sono occupati: riprova tra qualche minuto."}
    await capacita.avvisa()
    return capacita.stato()


# --- Le funzioni sveglie e quelle a riposo, e il cassetto di quelle messe via (vedi funzioni.py e ricordi.py) ---------------
@app.get("/api/funzioni")
async def api_funzioni():
    return await asyncio.to_thread(funzioni.stato)


@app.post("/api/funzioni")
async def api_funzioni_azione(request: Request, dati: dict):
    azione, tipo, uno = str(dati.get("azione") or ""), str(dati.get("tipo") or "funzione"), str(dati.get("id") or "")
    detto = ""
    try:
        if azione == "usata":  # ha aperto la sua pagina: se dormiva si risveglia
            return {"detto": funzioni.tocca(uno)}
        if azione == "guarda":  # cosa metterebbe via, prima di farlo
            return {"scelte": await asyncio.to_thread(funzioni.da_mettere_via, True)}
        if azione == "riordina" and isinstance(dati.get("scelte"), list):
            scelte = [x for x in dati["scelte"] if isinstance(x, dict)]
            detto = await funzioni.pulizia(scelte=[x for x in await asyncio.to_thread(funzioni.da_mettere_via, True)
                                                   if any(x["tipo"] == y.get("tipo") and x["id"] == y.get("id") for y in scelte)])
        elif azione == "metti_via":
            fatte = await asyncio.to_thread(funzioni.metti_via, [{"tipo": tipo, "id": uno, "nome": uno, "perche": "me l'hai chiesto"}])
            if not fatte:
                return {"errore": "Quella non la trovo."}
        elif azione == "riprendi":
            detto = await funzioni.riprendi(tipo, uno)
        elif azione == "fissa":
            funzioni.fissa(uno, bool(dati.get("si")))
        elif azione == "dimentica" and dal_pc(request):  # per sempre, con i suoi dati: solo dal PC, con due tocchi
            if not await asyncio.to_thread(ricordi.dimentica, tipo, uno):
                return {"errore": "Quella non la trovo."}
        else:
            return JSONResponse({"errore": "Richiesta non valida."}, status_code=400)
    except (capacita.Problema, migliorie.Problema) as e:
        testo = str(e)
        return {"errore": testo[:1].upper() + testo[1:] + "."}
    await migliorie._avvisa()
    funzioni.mostra()
    return {**await asyncio.to_thread(funzioni.stato), "detto": detto}


# --- Da sola: automatismi, abitudini e cose mostrate (da_sola.py); il primo incontro (conoscersi.py); i regali (regalo.py) ------
def _a_voce_alta(e: Exception) -> dict:
    testo = str(e)
    return {"errore": testo[:1].upper() + testo[1:] + "."}


@app.get("/api/da_sola")
async def api_da_sola():
    return await asyncio.to_thread(da_sola.stato)


@app.post("/api/da_sola")
async def api_da_sola_azione(request: Request, dati: dict):
    if not dal_pc(request) and dati.get("cosa") == "mostrato" and dati.get("azione") in ("guarda", "rifai", "continua"):
        return {"errore": "Questo si fa davanti al PC: mentre lavora devi poterla fermare."}
    try:
        detto = await da_sola.azione(dati)
    except (automatismi.Problema, mostrami.Problema, capacita.Problema) as e:
        return _a_voce_alta(e)
    return {**await asyncio.to_thread(da_sola.stato), "detto": detto}


# --- Giochi gratis e sconti (offerte.py), i social (social.py) ----------------------------------------------------------------
SUL_PC = {"riscatta", "apri", "negozio", "pubblica", "cartella"}  # aprono una pagina o un programma: si fa davanti al PC


@app.get("/api/offerte")
async def api_offerte():
    return await asyncio.to_thread(offerte.stato)


@app.post("/api/offerte")
async def api_offerte_azione(request: Request, dati: dict):
    """guarda, riscatta, preso, no, rimetti (id); segui (nome, soglia), smetti, apri (id); negozio (id, cosa); preferenze."""
    if not dal_pc(request) and dati.get("azione") in SUL_PC:
        return {"errore": "Questa pagina si apre sul PC: dal telefono chiedimelo in chat."}
    try:
        detto = await offerte.azione(dati)
    except offerte.Problema as e:
        return _a_voce_alta(e)
    except Exception as e:  # noqa: BLE001
        log.warning("Offerte: %s", e)
        return {"errore": "Il negozio adesso non risponde: riprova tra poco."}
    return {**await asyncio.to_thread(offerte.stato), "detto": detto}


@app.get("/api/offerte/immagine/{ident}")
async def api_offerte_immagine(ident: str):
    """La copertina di un gioco dell'elenco (solo di quelli: l'indirizzo non lo sceglie chi chiede)."""
    try:
        r = await offerte.immagine(ident[:160])
    except Exception as e:  # noqa: BLE001
        log.info("Copertina non arrivata: %s", e)
        r = None
    if not r:
        return JSONResponse({"errore": "nessuna immagine"}, status_code=404)
    return Response(r[0], media_type=r[1], headers={"Cache-Control": "max-age=86400", "X-Content-Type-Options": "nosniff"})


@app.get("/api/social")
async def api_social():
    return await asyncio.to_thread(social.stato)


@app.post("/api/social")
async def api_social_azione(request: Request, dati: dict):
    """scrivi (richiesta o testo, reti, foto), testo, pubblica, fatto, programma, butta, profilo, apri."""
    if not dal_pc(request) and dati.get("azione") in SUL_PC:
        return {"errore": "Questa pagina si apre sul PC: dal telefono chiedimelo in chat."}
    try:
        detto = await social.azione(dati)
    except social.Problema as e:
        return _a_voce_alta(e)
    except llm.NessunCervello:
        return {"errore": "Adesso i cervelli online sono occupati: riprova tra qualche minuto."}
    except Exception:  # noqa: BLE001
        log.exception("Social")
        return {"errore": "Qualcosa non ha funzionato: riprova tra un attimo."}
    return {**await asyncio.to_thread(social.stato), "detto": detto}


# --- La sala di montaggio (regia.py, regia.html) -----------------------------------------------------------------------------------
@app.get("/api/regia")
async def api_regia(id: str = ""):
    return await asyncio.to_thread(regia.stato, id[:20])


@app.post("/api/regia")
async def api_regia_azione(request: Request, dati: dict):
    """elenco, apri (file o caricato), salva, momenti, crea, clip, copertina, post, ferma, cartella."""
    if not dal_pc(request) and dati.get("azione") == "cartella":
        return {"errore": "La cartella si apre sul PC."}
    try:
        return await regia.azione(dati)
    except social.Problema as e:
        return _a_voce_alta(e)
    except llm.NessunCervello:
        return {"errore": "Adesso i cervelli online sono occupati: riprova tra qualche minuto."}
    except Exception:  # noqa: BLE001
        log.exception("Sala di montaggio")
        return {"errore": "Qualcosa non ha funzionato: riprova tra un attimo."}


@app.get("/api/regia/video/{uno}")
async def api_regia_video(uno: str):
    """Il video aperto nella sala di montaggio (solo quelli: chi chiede non sceglie il percorso)."""
    f = await asyncio.to_thread(regia.da_guardare, uno[:20])
    return FileResponse(f, headers={"Content-Security-Policy": ISOLATA}) if f else JSONResponse({"errore": "non c'è"}, status_code=404)


# un file fatto da Morgana da salvare sul telefono: l'app lo passa al browser, che non ha il suo permesso. Il link è un
# numero impossibile da indovinare, vale per quel file solo e per dieci minuti
_da_salvare: dict[str, tuple[Path, float]] = {}


@app.post("/api/salva")
async def api_salva(dati: dict):
    f = strumenti.file_media(str(dati.get("url") or ""))
    if not f:
        return JSONResponse({"errore": "quel file non c'è più"}, status_code=404)
    adesso = time.time()
    for k in [k for k, (_, fine) in _da_salvare.items() if fine < adesso]:
        del _da_salvare[k]
    chiave = secrets.token_urlsafe(32)
    _da_salvare[chiave] = (f, adesso + 600)
    return {"link": f"/salva/{chiave}/{quote(f.name)}"}


@app.get("/salva/{chiave}/{nome}")
async def salva_file(chiave: str, nome: str):
    f, fine = _da_salvare.get(chiave, (None, 0))
    if not f or fine < time.time() or not f.is_file():
        return PlainTextResponse("Questo link non vale più: torna da Morgana e premi di nuovo «Salva».", status_code=404)
    return FileResponse(f, filename=f.name, media_type="application/octet-stream")


@app.get("/api/lato")
async def api_lato():
    """La barra dei social: quali icone, cosa c'è di nuovo, cosa è aperto."""
    return await asyncio.to_thread(lato.stato)


@app.post("/api/lato")
async def api_lato_azione(request: Request, dati: dict):
    """apri (id, pagina, posto), posto, chiudi, indietro, ricarica, casa, browser, lista; siti, aggiungi, togli, mostra, nascondi."""
    if not dal_pc(request):
        return {"errore": "La barra dei social è sulla finestra del PC."}
    try:
        detto = await lato.azione(dati)
    except lato.Problema as e:
        return _a_voce_alta(e)
    except Exception as e:  # noqa: BLE001
        log.warning("Riquadro dei social: %s", e)
        return {"errore": "Il riquadro non risponde: riprova tra un attimo."}
    if dati.get("azione") == "posto":  # arriva di continuo mentre si ridimensiona la finestra
        return {"ok": True}
    return {**await asyncio.to_thread(lato.stato), "detto": detto}


@app.get("/api/conoscersi")
async def api_conoscersi():
    return await asyncio.to_thread(conoscersi.stato)


@app.post("/api/conoscersi")
async def api_conoscersi_risposte(request: Request, dati: dict):
    if not dal_pc(request):
        return {"errore": "Le presentazioni si fanno sul PC."}
    if dati.get("salta"):
        conoscersi.salta()
        return {"detto": ""}
    try:
        return {"detto": await conoscersi.fatto(dati), "nome": config.NOME_UTENTE}
    except conoscersi.Problema as e:
        return _a_voce_alta(e)


@app.post("/api/regalo")
async def api_regalo(request: Request, dati: dict):
    """prepara (cosa ci sarebbe dentro), fai (il file), apri (uno ricevuto), accetta, lascia."""
    azione, uno = str(dati.get("azione") or ""), str(dati.get("id") or "")
    try:
        if azione == "prepara":
            return {k: v for k, v in (await asyncio.to_thread(regalo.prepara, uno)).items() if k != "contenuto"}
        if azione == "fai":
            f = await asyncio.to_thread(regalo.fai, uno)
            return {"nome": f.name, "percorso": str(f), "url": strumenti.url_media(f)}
        if azione == "apri":  # solo tra i file mandati in chat: il nome, non un percorso
            f = config.CARICATI / Path(str(dati.get("file") or "")).name
            return {"ricevuto": await asyncio.to_thread(regalo.leggi, f)}
        if azione == "accetta" and dal_pc(request):
            return {"detto": await regalo.accetta(str(dati.get("codice") or ""))}
        if azione == "lascia":
            regalo.lascia()
            return {"detto": ""}
    except (regalo.Problema, capacita.Problema) as e:
        return _a_voce_alta(e)
    return JSONResponse({"errore": "Richiesta non valida."}, status_code=400)


@app.get("/api/crescita")
async def api_crescita():
    """🧩 → Novità: cosa ha cambiato di sé, le domande che aspettano un sì e cosa vede su questo computer."""
    return {"novita": crescita.per_la_pagina(), "domande": approvazioni.per_la_pagina(), "telefono": approvazioni.sul_telefono(),
            "computer": await asyncio.to_thread(dispositivo.per_la_pagina)}


@app.get("/api/approvazioni")
async def api_approvazioni():
    return {"elenco": approvazioni.per_la_pagina(), "telefono": approvazioni.sul_telefono()}


@app.post("/api/approvazioni")
async def api_approvazioni_risposta(request: Request, dati: dict):
    """Il tocco su «Sì» o «No» (dalla finestra, dalla pagina o da una notifica del telefono), o dove mandare le domande."""
    if "telefono" in dati:
        approvazioni.imposta_telefono(bool(dati["telefono"]))
        return {"telefono": approvazioni.sul_telefono()}
    codice = str(dati.get("codice") or "").lower()
    if not re.fullmatch(r"[0-9a-f]{8}", codice):
        return JSONResponse({"errore": "Domanda non valida."}, status_code=400)
    testo = await approvazioni.da_comando(f"{'approva' if dati.get('si') is True else 'rifiuta'} {codice}", "pc" if dal_pc(request) else "telefono")
    return {"testo": testo}


@app.post("/api/telefono/componenti")
async def api_telefono_componenti(request: Request, dati: dict):
    """La pagina del telefono dice com'è fatto (memoria, core, grafica): le funzioni si adattano anche a lui."""
    if dal_pc(request):
        return {"ok": False}
    return {"ok": await asyncio.to_thread(dispositivo.segna_telefono, dati)}


@app.get("/api/capacita/{uno}/foto")
async def api_capacita_foto(uno: str):
    if not capacita.scheda(uno) or not (capacita.CARTELLA / uno / "foto.jpg").is_file():
        return PlainTextResponse("Non c'è.", status_code=404)
    return FileResponse(capacita.CARTELLA / uno / "foto.jpg", media_type="image/jpeg")


# --- La casa (domotica), i permessi voce per voce, gli avvisi di email e WhatsApp ----------------------
async def _casa_cambiata():
    await avvisi.invia_a_tutti({"tipo": "casa"})  # i pannelli 🏠 aperti (PC e telefono) si aggiornano


@app.get("/api/casa")
async def api_casa():
    ponti = {t: {"indirizzo": p.get("indirizzo"), "nome": casa_marche.NOMI[t]} for t, p in casa_marche.ponti().items()}
    return {"dispositivi": await domotica.elenco_con_stato(), "tipi": domotica.TIPI, "scene": scene.elenco(),
            "regole": casa_regole.elenco(), "idee": casa_regole.idee(), "ponti": ponti, "marche": casa_marche.NOMI,
            "misure": {k: v[0] for k, v in casa_marche.MISURE.items()}, "stanze": list(domotica.STANZE)}


@app.post("/api/casa/regola")
async def api_casa_regola(dati: dict):
    """Le automazioni dal pannello: crearne una scrivendola, accenderla, spegnerla, provarla, toglierla."""
    ident = str(dati.get("id") or "")
    if dati.get("testo"):
        pezzi = casa_regole.smonta(str(dati["testo"])[:300])
        if not pezzi:
            return {"errore": "Scrivila così: «quando si apre la porta accendi la luce», «al tramonto chiudi le tapparelle», "
                              "«se la temperatura in camera scende sotto 18 accendi il riscaldamento»."}
        try:
            r = casa_regole.crea(pezzi[0], pezzi[2], pezzi[1])
        except casa_regole.NonCapito as e:
            return {"errore": f"Non posso crearla: {e}."}
        await _casa_cambiata()
        return {"ok": True, "testo": casa_regole.descrivi(r)}
    regola = next((r for r in casa_regole.regole() if r["id"] == ident), None)
    if not regola:
        return JSONResponse({"errore": "Automazione sconosciuta."}, status_code=404)
    if dati.get("prova"):
        return {"ok": True, "testo": await casa_regole.esegui(regola)}
    if dati.get("togli"):
        casa_regole.togli(ident)
    else:
        casa_regole.attiva(ident, bool(dati.get("attiva")))
    await _casa_cambiata()
    return {"ok": True}


@app.post("/api/casa/ponte")
async def api_casa_ponte(dati: dict):
    """Philips Hue (si preme il bottone del ponte) e Home Assistant (indirizzo e token): poi si sceglie cosa aggiungere."""
    tipo = str(dati.get("tipo") or "")
    if tipo not in casa_marche.PONTI:
        return JSONResponse({"errore": "Ponte sconosciuto."}, status_code=400)
    if dati.get("togli"):
        for d in [x for x in domotica.dispositivi() if x["driver"] == tipo]:
            domotica.togli(d["id"])
        casa_marche.togli_ponte(tipo)
        await _casa_cambiata()
        return {"ok": True}
    try:
        if dati.get("indirizzo"):
            r = (await casa_marche.collega_hue(str(dati["indirizzo"])) if tipo == "hue" else
                 await casa_marche.collega_home_assistant(str(dati["indirizzo"]), str(dati.get("token") or "")))
            if not r.get("ok"):
                return r
        return {"ok": True, "trovati": await domotica.dispositivi_del_ponte(tipo)}
    except (ValueError, casa_marche.NonSiPuo) as e:
        return {"errore": str(e)[:1].upper() + str(e)[1:] + "."}
    except Exception as e:  # noqa: BLE001
        log.info("Ponte %s non collegato: %s", tipo, type(e).__name__)
        return {"errore": f"{casa_marche.NOMI[tipo]} non risponde: è acceso e collegato alla stessa rete del PC?"}


@app.get("/api/scene")
async def api_scene():
    """Il pannello 🧩 Scene: quelle salvate a blocchi, quelle pronte, i giochi che le possono far partire."""
    giochi = await asyncio.to_thread(_giochi_installati)
    return {"scene": scene.elenco(), "giochi": giochi, "giorni": scene.GIORNI_DETTI, "massimo": scene.MAX_PASSI, "tasti": True,
            "modelli": [{**m, "blocchi": [scene.blocco(p) for p in m["passi"]], "quando_testo": scene.quando_a_parole(m["quando"])} for m in scene.MODELLI]}


@app.post("/api/scene")
async def api_cambia_scene(dati: dict):
    """Dal pannello: capisci (che blocco è questo passo?), salva, accendi/spegni, togli, prova."""
    azione, nome = dati.get("azione"), str(dati.get("nome") or "").strip()[:40]
    if azione == "capisci":
        return {"blocchi": [scene.blocco(p) for p in scene.dividi(str(dati.get("testo") or "")[:400])]}
    if azione == "salva":
        passi = [str(p)[:200] for p in dati.get("passi") or [] if str(p).strip()]
        if not nome or not passi:
            return {"errore": "Servono un nome e almeno un blocco."}
        quando = dati.get("quando") or {}
        if quando.get("tipo") == "tasto" and not tasti_rapidi.leggi(str(quando.get("tasto") or "")):
            return {"errore": tasti_rapidi.PERCHE_NO if quando.get("tasto") else "Premi la combinazione di tasti che la fa partire."}
        esito = scene.crea(nome, passi, dati.get("quando"), al_posto_di=str(dati.get("chiave") or ""))
        if esito.get("troppe"):
            return {"errore": f"Ci sono già {scene.MAX_SCENE} scene: togline una."}
        if not esito["passi"]:
            return {"errore": "Nessuno di questi blocchi si può fare da solo."}
        await _casa_cambiata()
        return {**await api_scene(), "scartati": esito["scartati"], "chiave": esito["chiave"],
                "avviso": "Salvata, ma quei tasti li usa già un altro programma: per ora parte dicendone il nome." if esito.get("tasto_occupato") else ""}
    if azione == "accendi":
        scene.accendi(nome, bool(dati.get("si")))
    elif azione == "togli":
        scene.togli(nome)
    elif azione == "prova":
        testo = await scene.esegui(nome, strumenti.Contesto("pc", config.NOME_UTENTE, "proprietario"))
        return {"testo": testo}
    await _casa_cambiata()
    return await api_scene()


@app.post("/api/casa/scena")
async def api_casa_scena(dati: dict):
    """▶ di una scena nel pannello 🏠 Casa (PC o telefono collegato: è l'utente), oppure 🗑️ per toglierla."""
    nome = str(dati.get("nome") or "")
    if dati.get("togli"):
        ok = scene.togli(nome)
        await _casa_cambiata()
        return {"ok": ok}
    testo = await scene.esegui(nome, strumenti.Contesto("pc", config.NOME_UTENTE, "proprietario"))
    await _casa_cambiata()
    return {"ok": not testo.startswith("NON FATTO"), "testo": testo}


@app.post("/api/casa/comando")
async def api_casa_comando(dati: dict):
    d = next((x for x in domotica.dispositivi() if x["id"] == dati.get("id")), None)
    azione = str(dati.get("azione") or "")
    simula = bool(d) and azione == "simula" and d["driver"] == "prova"
    if not d or (azione not in domotica.AZIONI_PER_TIPO.get(d["tipo"], ()) and not simula):
        return JSONResponse({"errore": "Dispositivo o comando sconosciuto."}, status_code=400)
    cosa = domotica.delicata(d, azione)
    if cosa and not dati.get("confermato"):
        return {"conferma": f"{cosa[:1].upper()}{cosa[1:]}?"}
    try:
        await domotica.comanda(d, azione, dati.get("valore"), str(dati.get("colore") or ""))
    except casa_marche.NonSiPuo as e:
        return {"errore": f"{domotica.nome_pieno(d)} {e}."}
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"errore": f"{d['nome']} non risponde: {e}"}, status_code=502)
    await _casa_cambiata()
    return {"ok": True, "stato": await domotica.stato(d)}


@app.post("/api/casa/aggiungi")
async def api_casa_aggiungi(dati: dict):
    try:
        d = domotica.aggiungi(str(dati.get("nome") or ""), str(dati.get("stanza") or ""), str(dati.get("tipo") or ""),
                              str(dati.get("driver") or "prova"), str(dati.get("indirizzo") or ""),
                              int(dati.get("canale") or 0), int(dati.get("gen") or 2),
                              **{k: dati[k] for k in ("comp", "sa", "misura", "entita", "modi") if dati.get(k)})
    except (ValueError, TypeError) as e:
        return JSONResponse({"errore": str(e)}, status_code=400)
    await _casa_cambiata()
    return {"ok": True, "dispositivo": d}


@app.post("/api/casa/modifica")
async def api_casa_modifica(dati: dict):
    d = domotica.modifica(str(dati.get("id") or ""), nome=dati.get("nome"), stanza=dati.get("stanza"),
                          tipo=dati.get("tipo"))
    await _casa_cambiata()
    return {"ok": bool(d), "dispositivo": d}


@app.post("/api/casa/togli")
async def api_casa_togli(dati: dict):
    ok = domotica.togli(str(dati.get("id") or ""))
    await _casa_cambiata()
    return {"ok": ok}


@app.post("/api/casa/prova")
async def api_casa_prova(dati: dict | None = None):
    if (dati or {}).get("togli"):
        domotica.togli_prova()
        await _casa_cambiata()
        return {"ok": True}
    fatti = domotica.aggiungi_prova()
    await _casa_cambiata()
    return {"ok": True, "aggiunti": len(fatti)}


@app.post("/api/casa/cerca")
async def api_casa_cerca(dati: dict | None = None):
    """Tutta la rete di casa, oppure un indirizzo solo (quello scritto a mano)."""
    solo = str((dati or {}).get("indirizzo") or "").strip()
    try:
        return {"trovati": await domotica.cerca_in_rete([casa_marche.indirizzo_di_casa(solo)] if solo else None)}
    except ValueError as e:
        return {"errore": str(e)[:1].upper() + str(e)[1:] + "."}


@app.get("/api/permessi")
async def api_permessi(request: Request):
    return {"categorie": permessi.CATEGORIE, "livelli": list(permessi.LIVELLI), "persone": permessi.elenco(),
            "si_cambiano_qui": telefono_app.dispositivo(request.cookies.get(BISCOTTO_APP)) is not None}


@app.post("/api/permessi")
async def api_cambia_permessi(dati: dict, request: Request):
    """Solo dall'app del telefono collegato: chi è davanti al PC non può
    darsi permessi da solo."""
    if telefono_app.dispositivo(request.cookies.get(BISCOTTO_APP)) is None:
        return JSONResponse({"errore": "I permessi si cambiano dall'app di Morgana sul telefono."}, status_code=403)
    nome = str(dati.get("nome") or "").strip()
    if not nome:
        return JSONResponse({"errore": "Manca la persona."}, status_code=400)
    if dati.get("azzera"):
        permessi.azzera(nome)
    elif dati.get("livello"):
        if dati["livello"] not in permessi.LIVELLI or nome == permessi.SCONOSCIUTA:
            return JSONResponse({"errore": "Livello non valido."}, status_code=400)
        if not memoria.cambia_livello_voce(nome, dati["livello"]):
            return JSONResponse({"errore": "Questa voce non è registrata."}, status_code=404)
    elif dati.get("categoria"):
        try:
            permessi.imposta(nome, str(dati["categoria"]), bool(dati.get("consentito")))
        except ValueError as e:
            return JSONResponse({"errore": str(e)}, status_code=400)
    log.info("Permessi cambiati dal telefono per %s: %s", nome, {k: v for k, v in dati.items() if k != "nome"})
    return {"ok": True, "persone": permessi.elenco()}


@app.get("/api/arrivi")
async def api_arrivi():
    return {"impostazioni": arrivi.impostazioni(), "modi": arrivi.MODI, "accesso": arrivi.accesso_consentito(),
            "ultimi": list(reversed(arrivi.ultimi(15, dal=time.time() - 86400)))}


@app.post("/api/arrivi")
async def api_cambia_arrivi(dati: dict):
    return {"impostazioni": arrivi.imposta(**{k: dati.get(k) for k in ("attivi", "modo", "telefono", "whatsapp",
                                                                       "email")})}


@app.get("/api/urgenze")
async def api_urgenze():
    return {**urgenze.impostazioni(), "modi": urgenze.MODI, "telefono": telefono_push.attivo()}


@app.post("/api/urgenze")
async def api_cambia_urgenze(dati: dict):
    """Quando Morgana può chiamare: {"chiama": urgenze | scelti | mai}, {"aggiungi": nome, "notte": si}, {"togli": nome}."""
    if dati.get("chiama"):
        urgenze.imposta(str(dati["chiama"]))
    if str(dati.get("aggiungi") or "").strip():
        urgenze.scegli(str(dati["aggiungi"])[:60], bool(dati.get("notte")))
    if str(dati.get("togli") or "").strip():
        urgenze.togli(str(dati["togli"])[:60])
    return await api_urgenze()


@app.post("/api/scadenze/{ident}/{azione}")
async def api_scadenza(ident: str, azione: str):
    if azione not in ("fatta", "togli"):
        return JSONResponse({"ok": False}, status_code=404)
    return {"ok": True, "testo": (scadenze.fatta if azione == "fatta" else scadenze.togli)(ident)}


@app.get("/sw.js")
async def service_worker():
    """Le notifiche di chiamata ad app chiusa: il «lavoratore» dell'app, alla radice perché valga per tutta l'app."""
    return FileResponse(config.WEB / "sw.js", media_type="application/javascript",
                        headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"})


@app.get("/api/sorveglianze")
async def api_sorveglianze():
    return {"sorveglianze": [{**s, "descrizione": sorveglianze.descrivi(s)} for s in sorveglianze.elenco()],
            "telefono": telefono_push.attivo()}


@app.post("/api/sorveglianze/togli")
async def api_togli_sorveglianza(dati: dict):
    via = sorveglianze.togli(str(dati.get("id") or ""))
    return {"ok": bool(via)}


@app.get("/api/stato_vivo")
async def api_stato_vivo():
    """La striscia «in diretta» sotto la sfera: cosa sta facendo Morgana in sottofondo e cosa tiene d'occhio."""
    adesso = time.time()
    prossimo = memoria.impegni_suoi(adesso, adesso + 86400)
    if prossimo:
        testo, chiamata = memoria.impegno_con_chiamata(prossimo[0]["testo"])
        prossimo = {"ora": datetime.fromtimestamp(prossimo[0]["quando"]).strftime("%H:%M"), "testo": testo[:40],
                    "chiamata": chiamata}
    return {"lavori": [{"cosa": c, "da": round(adesso - t)} for c, t in giochi_attivi.in_corso.items()],
            "in_fila": max(0, giochi_attivi.stato["da_fare"] - len(giochi_attivi.in_corso)),
            "sorveglianze": len(sorveglianze.elenco()), "prossimo": prossimo or None,
            "telefono": telefono_push.attivo(), "gioco": giochi_attivi.stato.get("gioco") or ""}


@app.post("/api/chiavi")
async def api_salva_chiavi(request: Request, dati: dict):
    """Prova ogni chiave con il suo servizio e salva quelle buone (anche quelle che non si sono potute provare, se
    manca internet); quelle sbagliate no. Le chiavi non si scrivono mai nel registro."""
    if not dal_pc(request):
        return Response(status_code=403)
    risultati, da_salvare = {}, {}
    for nome, valore in (dati.get("chiavi") or {}).items():
        valore = chiavi.pulisci(valore)
        if nome not in chiavi.PER_NOME or not valore:
            continue
        if not chiavi.sembra_una_chiave(valore):
            risultati[nome] = "non valida"
            continue
        risultati[nome] = await chiavi.prova(nome, valore)
        if risultati[nome] != "non valida":
            da_salvare[nome] = valore
    if da_salvare:
        await asyncio.to_thread(chiavi.salva, da_salvare)
        if "ELEVENLABS_API_KEY" in da_salvare:
            # la chiave di ElevenLabs serve per parlare con quella voce: da adesso si usa lei
            voce.accendi_eleven(True)
            asyncio.create_task(_prepara_chiamate())
    github = None
    if "GITHUB_TOKEN" in da_salvare:  # con la chiave di GitHub: si cerca subito il progetto «morgana» dove pubblicare
        github = await github_rilasci.collega()
    return {"risultati": risultati, "mancanti": chiavi.mancanti(), "cervelli": [p.nome for p in llm.disponibili()],
            "github": github, "dettagli": {n: chiavi.DETTAGLI.pop(n) for n in list(risultati) if n in chiavi.DETTAGLI}}


async def _messaggi_aggiornamento():
    """Dopo un aggiornamento (o il ritorno alla versione di prima) lo scrive nel quaderno, che un attimo dopo lo dice insieme
    alle altre novità. (La domanda «vuoi che mi aggiorni da sola?» la fa l'avviso in alto nella finestra, vedi app.js.)"""
    for frase in aggiornamenti_pc.messaggi_dopo_avvio():
        crescita.segna("versione", *(frase.split(". ", 1) if ". " in frase else (frase.rstrip("."), "")))


@app.get("/api/aggiornamenti")
async def api_aggiornamenti(request: Request):
    if not dal_pc(request):
        return Response(status_code=403)
    return {"ricevi": aggiornamenti_pc.stato(),
            "pubblica": github_rilasci.stato() if aggiornamenti_pc.pubblica_qui() else None}


@app.post("/api/aggiornamenti")
async def api_azione_aggiornamenti(request: Request, dati: dict):
    """consenso (sì/no agli aggiornamenti automatici), controlla, installa (adesso: Morgana si riapre), e per chi
    pubblica: collega (GitHub) e pubblica."""
    if not dal_pc(request):
        return Response(status_code=403)
    azione = dati.get("azione")
    if azione == "consenso":
        aggiornamenti_pc.imposta_consenso(bool(dati.get("valore")))
    elif azione == "controlla":
        await asyncio.to_thread(aggiornamenti_pc.prepara_ora)
    elif azione == "installa":
        if not await asyncio.to_thread(aggiornamenti_pc.prepara_ora):
            return {"ok": False, "messaggio": "Non c'è niente da installare: hai già l'ultima versione."}
        log.info("Aggiornamento chiesto dall'utente: Morgana si riapre")
        threading.Timer(1.5, strumenti.riavvia_morgana).start()
        return {"ok": True, "messaggio": "Mi aggiorno: torno tra pochi secondi."}
    elif azione == "collega":
        return await github_rilasci.collega()
    elif azione == "pubblica":
        return await github_rilasci.pubblica(str(dati.get("note") or ""))
    return {"ok": True, **(await api_aggiornamenti(request))}


@app.get("/api/meteo")
async def api_meteo(citta: str = ""):
    try:
        return await servizi.meteo(citta or memoria.leggi("citta_meteo", config.CITTA_METEO)) or {}
    except (httpx.HTTPError, ValueError, KeyError) as e:  # senza internet, o il servizio non risponde bene
        log.info("Meteo non disponibile adesso (%s)", type(e).__name__)
        return JSONResponse({"errore": "Il meteo adesso non è disponibile."}, status_code=503)


@app.get("/api/notizie")
async def api_notizie(paese: str = "", argomento: str = ""):
    try:
        return await servizi.notizie(paese or memoria.leggi("paese_notizie", config.PAESE_NOTIZIE),
                                     argomento or memoria.leggi("argomento_notizie", ""))
    except httpx.HTTPError as e:
        log.info("Notizie non disponibili adesso (%s)", type(e).__name__)
        return JSONResponse({"errore": "Le notizie adesso non sono disponibili."}, status_code=503)


@app.get("/api/telecamere")
async def api_telecamere(luogo: str = "", quante: int = 1, viste: str = "", uno: bool = False):
    """Le telecamere pubbliche dal vivo di un posto (o di posti a caso), per la scrivania. quante=0: solo dov'è;
    uno: è un indirizzo intero, con le sue virgole."""
    if telecamere.VIETATE.search(luogo):
        return {"telecamere": [], "posti": [], "mancano": [], "frase": telecamere.NO}
    esito = await telecamere.cerca([luogo[:200]] if uno else telecamere.posti_da(luogo[:160]), max(0, min(telecamere.MASSIME, quante)), [v for v in viste.split(",") if v][:200])
    return {**esito, "frase": telecamere.frase(esito) if quante else ""}


@app.get("/api/sistema")
async def api_sistema(completo: bool = False):
    s = await asyncio.to_thread(sistema.stato, completo)
    return {**s, "salute": salute.stato()}


async def _completa(risposta: dict, con_voce: bool) -> dict:
    risposta = dict(risposta)
    risposta.pop("allegati", None)
    extra = risposta.pop("audio_extra", None) or []  # es. la lettura ad alta voce, dopo la risposta
    lingua = risposta.pop("lingua_voce", None) or "it"  # l'interprete: la traduzione si dice nella sua lingua
    da_dire = risposta.pop("testo_voce", None) or risposta["testo"]  # con i segni del tono (toni.py), se ci sono
    risposta["audio_parti"] = (await voce.sintetizza_parti(da_dire, lingua=lingua) + extra) if con_voce else []
    return risposta


@app.get("/api/audio/{ident}")
async def api_audio(ident: str):
    """Le parti successive della risposta, preparate mentre Morgana dice la prima."""
    try:
        percorso = await voce.attendi_parte(ident)
    except Exception:
        percorso = None
    if not percorso:
        return Response(status_code=404)
    return FileResponse(percorso)


@app.get("/api/voce_diretta/{ident}")
async def api_voce_diretta(ident: str, pcm: int = 0):
    from fastapi.responses import StreamingResponse

    if not voce.esiste_diretta(ident):
        return Response(status_code=404)
    return StreamingResponse(voce.diretta(ident, bool(pcm)), media_type=voce.formato_diretta(ident, bool(pcm)),
                             headers={"Cache-Control": "no-store"})


@app.get("/api/voce_morgana")
async def api_voce_morgana():
    motore, nome = voce.scelta()
    eleven = None
    if voce.eleven_chiave():
        conto = await voce.eleven_conto()
        eleven = {"accesa": voce.eleven_accesa(), "pausa": voce.eleven_in_pausa(), "voce": voce.eleven_voce(),
                  "voci": [{"id": v["id"], "nome": v["nome"], "italiano": v["italiano"], "genere": v["genere"],
                            "descrizione": v.get("descrizione", ""), "accento": v.get("accento", ""),
                            "legge_italiano": v.get("legge_italiano", False)}
                           for v in await voce.eleven_voci()],
                  "crediti": voce.eleven_crediti_rimasti(), "limite": conto["limite"] if conto else None}
        # le voci italiane madrelingua della libreria di ElevenLabs (si ascoltano e si aggiungono con un tocco)
        eleven["italiane"] = [{k: v[k] for k in ("id", "nome", "descrizione", "accento", "eta", "uso")}
                              for v in await voce.eleven_voci_italiane()
                              if v["id"] not in {x["id"] for x in eleven["voci"]}][:8]
    return {"motore": "eleven" if voce.eleven_accesa() else motore, "voce": voce.eleven_voce() if voce.eleven_accesa()
            else nome, "gemini": bool(config.env("GEMINI_API_KEY")),
            "voci_gemini": voce.VOCI_GEMINI, "voci_edge": voce.VOCI_EDGE, "eleven": eleven,
            "locale": voce.locale_installata() or voce.qwen_installata(), "voci_locali": list(voce.voci_locali())}


@app.post("/api/voce_morgana")
async def api_scegli_voce(dati: dict):
    if dati.get("motore") == "eleven":
        if not voce.eleven_chiave():
            return {"ok": False, "messaggio": "Prima metti la chiave di ElevenLabs nella schermata delle chiavi."}
        nomi = {v["id"]: v["nome"] for v in await voce.eleven_voci()}
        if dati.get("voce") in nomi:
            voce.imposta_voce_eleven(dati["voce"], nomi[dati["voce"]])
        voce.accendi_eleven(True)
    else:
        voce.accendi_eleven(False)  # un'altra voce scelta a mano: ElevenLabs resta da parte finché non la si riprende
        voce.imposta(dati.get("motore", "edge"), dati.get("voce", config.VOCE_TTS))
    asyncio.create_task(_prepara_chiamate())
    return {"ok": True}


@app.post("/api/voce_libreria")
async def api_voce_libreria(dati: dict):
    """✔ su una voce italiana della libreria di ElevenLabs: la aggiunge all'account dell'utente e parla con quella."""
    if not voce.eleven_chiave():
        return {"ok": False, "messaggio": "Prima metti la chiave di ElevenLabs nella schermata delle chiavi."}
    ok, testo = await voce.eleven_aggiungi_italiana(str(dati.get("voce") or ""))
    if not ok:
        return {"ok": False, "messaggio": testo}
    asyncio.create_task(_prepara_chiamate())
    return {"ok": True, "messaggio": f"Fatto: da ora parlo con {testo}, una voce italiana madrelingua."}


async def _copia_e_usa(nome: str) -> bool:
    if not await voce.copia_voce_google(nome):
        return False
    voce.imposta("locale", nome)
    memoria.imposta("voce_da_copiare", "")
    asyncio.create_task(_prepara_chiamate())
    return True


@app.post("/api/copia_voce")
async def api_copia_voce(dati: dict):
    nome = dati.get("voce", "")
    if not (voce.locale_installata() or voce.qwen_installata()):
        return {"ok": False, "messaggio": "La voce sul PC non è installata."}
    if await _copia_e_usa(nome):
        return {"ok": True, "messaggio": f"Fatto! La voce {nome} ora è sul tuo PC e parlo così, senza limiti."}
    memoria.imposta("voce_da_copiare", nome)  # ci riprovo da sola quando Google torna disponibile
    return {"ok": False, "messaggio": f"La quota Google di oggi è finita: copio la voce {nome} da sola appena "
                                      "torna disponibile (di solito la mattina dopo) e ti avviso."}


async def ciclo_copia_voce():
    """Se l'utente ha chiesto di copiare una voce Google ma la quota era finita, ci riprova ogni mezz'ora."""
    await asyncio.sleep(60)
    while True:
        nome = memoria.leggi("voce_da_copiare", "")
        if nome and (voce.locale_installata() or voce.qwen_installata()):
            if await _copia_e_usa(nome):
                await avvisi.notifica(f"Ho preparato la voce {nome} sul tuo PC: da adesso parlo così!", "suggerimento")
        await asyncio.sleep(1800)


@app.post("/api/prova_voce")
async def api_prova_voce(dati: dict):
    motore = dati.get("motore")
    if motore == "libreria":  # una voce italiana della libreria: il suo audio di prova, senza consumare crediti
        percorso = await voce.eleven_anteprima(str(dati.get("voce") or ""))
        return {"audio": url_audio(percorso), "google": False, "scelta_rispettata": bool(percorso)}
    if motore == "locale":
        await voce.prepara_testi_campioni()
        await voce.attendi_voce_pc(dati.get("voce", ""), 150)  # la prima volta il modello si carica sulla scheda video
    elif motore == "eleven" and not dati.get("voce"):
        dati["voce"] = await voce.eleven_scegli_voce()
    frase = f"Ciao {config.NOME_UTENTE}, sono Morgana. Ti piace questa voce? Dimmi pure se preferisci un'altra."
    percorso = await voce.sintetizza(frase, motore, dati.get("voce"))
    return {"audio": url_audio(percorso), "google": voce.ultimo_motore == "gemini",
            "scelta_rispettata": bool(percorso) and voce.ultimo_motore == motore}


@app.post("/api/spegni")
async def api_spegni():
    log.info("Morgana si spegne su richiesta")
    threading.Timer(0.5, (lambda: finestra["esci"]("richiesta a voce o dall'app")) if finestra.get("esci")
                    else (lambda: os._exit(0))).start()
    return {"ok": True}


@app.post("/api/riavvia")
async def api_riavvia():
    log.info("Morgana si riavvia su richiesta")
    threading.Timer(0.5, strumenti.riavvia_morgana).start()
    return {"ok": True}


def _dispositivo(request: Request, detto: str | None) -> str | None:
    """"nova" se la richiesta arriva dall'orologio Nova: lo dice lui, o lo dice il nome con cui si è collegato con il
    codice («Orologio Nova»). Così Morgana risponde da polso (vedi nova.py)."""
    if nova is None:
        return None
    collegato = telefono_app.dispositivo(request.cookies.get(BISCOTTO_APP))
    return "nova" if nova.e_nova(detto, (collegato or {}).get("nome")) else None


@app.post("/api/chat")
async def api_chat(dati: dict, request: Request):
    allegato = dati.get("allegato")
    immagine = None
    if allegato:
        percorso = (config.CARICATI / Path(allegato).name)
        if percorso.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif") and percorso.exists():
            immagine = percorso
    canale = "telefono" if dati.get("canale") == "telefono" else "pc"
    in_chiamata = canale == "telefono" and telefono_push.tieni_viva(str(dati.get("chiamata") or ""))
    if in_chiamata and comandi_rapidi.chiude_la_chiamata(str(dati.get("testo") or ""), True):
        return await _fine_chiamata(str(dati.get("chiamata")), str(dati.get("testo") or ""), dati.get("voce", True))
    inizio = time.time()
    posizione = dati.get("posizione") if canale == "telefono" and isinstance(dati.get("posizione"), dict) else None
    # dettata al telefono: le parole che il riconoscimento sbaglia sempre si correggono come per la voce sul PC
    testo = str(dati.get("testo") or "")
    if dati.get("dettato"):
        from . import pronuncia

        testo = pronuncia.correggi_ascolto(testo)
    with memoria.nella_chat(dati.get("chat") if canale == "telefono" and not in_chiamata else None):
        risposta = await cervello.rispondi(testo, canale=canale, parlante=config.NOME_UTENTE,
                                           livello="proprietario", immagine=immagine, in_chiamata=in_chiamata,
                                           posizione=posizione,
                                           dispositivo=_dispositivo(request, dati.get("dispositivo")) if canale == "telefono" else None)
    t_risposta = time.time()
    if not risposta.get("solo_gesto"):  # la faccia del gesto chiesto resta quella
        umori.reagisci(testo, risposta.get("testo"), canale)
    if any(u.get("tipo") == "chiudi_visore" for u in risposta.get("ui", [])) and finestra.get("nascondi_visore"):
        _in_disparte(finestra["nascondi_visore"], "chiudere il Visore")
    completa = await _completa(risposta, dati.get("voce", True))
    log.info("Tempi (scritto): cervello %.1fs | voce pronta %.1fs", t_risposta - inizio, time.time() - t_risposta)
    return completa


# --- La mini chat sopra la figura sulla barra (mini_chat.py): si scrive lì, la conversazione è la stessa della finestra intera
@app.get("/api/mini_chat")
async def api_mini_chat_prima(request: Request):
    """Gli ultimi messaggi, se sono di poco fa: aprendola si vede di cosa si parlava."""
    if not dal_pc(request):
        return Response(status_code=404)
    recenti = [m for m in memoria.cronologia(6, "pc") if time.time() - (m["ts"] or 0) < 3 * 3600]
    return {"messaggi": [{"ruolo": m["ruolo"], "testo": m["testo"][:1200]} for m in recenti if not frasi.e_una_mossa(m["testo"])]}


@app.post("/api/mini_chat")
async def api_mini_chat(dati: dict, request: Request):
    """Una frase scritta nella mini chat: la risposta scritta torna lì appena è pronta; intanto la finestra intera, da dietro, la
    mette nella conversazione e la dice."""
    if not dal_pc(request):
        return Response(status_code=404)
    testo = str(dati.get("testo") or "").strip()[:4000]
    if not testo:
        return {"testo": ""}
    visibile = codice_pc.maschera(testo)
    if time.time() < orecchio.parla_fino:  # stava dicendo la risposta di prima
        await avvisi.invia_al_pc({"tipo": "zittisci"})
    orecchio.occupata_fino = time.time() + 120
    _stato_hud("pensa")
    try:
        risposta = await cervello.rispondi(testo, canale="pc", parlante=config.NOME_UTENTE, livello="proprietario")
    finally:
        orecchio.occupata_fino = 0.0
    if not risposta.get("solo_gesto"):
        umori.reagisci(testo, risposta.get("testo"))
    asyncio.create_task(_dalla_mini_chat(dict(risposta), visibile, bool(dati.get("voce", True))))
    return {"testo": risposta.get("testo") or "", "conferma": risposta.get("conferma"), "suggerimenti": risposta.get("suggerimenti") or [],
            "solo_gesto": bool(risposta.get("solo_gesto")), "codice": any(u.get("tipo") == "codice_pc" for u in risposta.get("ui") or [])}


async def _dalla_mini_chat(risposta: dict, visibile: str, con_voce: bool):
    """Il resto della risposta: ciò che si guarda va nel Visore, la voce e la conversazione alla finestra intera."""
    try:
        risposta["ui"] = [u for u in risposta.get("ui") or [] if u.get("tipo") != "codice_pc"]  # si scrive nella mini chat
        await _smista_ui(risposta)
        completa = await _completa(risposta, con_voce)
        if completa.get("audio_parti"):
            orecchio.parla_fino = time.time() + 3  # la finestra dirà quando ha finito di parlare
        else:
            _stato_hud("attesa")
        await avvisi.invia_al_pc({"tipo": "risposta_vocale", "scritta": True, "trascrizione": visibile, **completa})
    except Exception as e:  # noqa: BLE001 - scritta è già arrivata
        log.warning("Mini chat: la risposta non è arrivata alla finestra (%s)", e)
        _stato_hud("attesa")


def _converti_wav(origine: Path, destinazione: Path):
    """Audio registrato dal telefono (m4a, ogg, 3gp...) -> wav 16 kHz per la trascrizione."""
    import imageio_ffmpeg

    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(origine), "-ar", "16000",
                    "-ac", "1", "-sample_fmt", "s16", str(destinazione)], check=True, timeout=60,
                   creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)


SALUTI_FINE_CHIAMATA = ("Va bene, ciao!", "Ok, a dopo!", "Ciao, a dopo.", "Va bene, ti lascio. Ciao!")


async def _fine_chiamata(ident: str, detto: str, con_voce=True) -> dict:
    """«Chiudi la chiamata» (o un saluto) dentro una chiamata di Morgana: un saluto breve e l'app riattacca."""
    import random

    telefono_push.chiudi_chiamata(ident)
    saluto = random.choice(SALUTI_FINE_CHIAMATA)
    memoria.aggiungi_messaggio("telefono", "user", detto[:2000], config.NOME_UTENTE)
    memoria.aggiungi_messaggio("telefono", "assistant", saluto)
    log.info("Chiamata di Morgana chiusa a voce dal telefono («%s»)", detto[:60])
    return {**await _completa({"testo": saluto, "ui": []}, bool(con_voce)), "riattacca": True}


def _telefono_collegato(request: Request) -> bool:
    """La richiesta viene dal telefono collegato con il codice (quindi dall'utente), non dal PC né da altri."""
    return not dal_pc(request) and telefono_app.dispositivo(request.cookies.get(BISCOTTO_APP)) is not None


def _impara_voce_poi(wav: Path):
    """La voce dell'utente sentita dal telefono, imparata a parte dopo la risposta (vedi voce.impara_dal_telefono)."""
    async def impara():
        try:
            esito = await asyncio.to_thread(voce.impara_dal_telefono, wav)
            log.info("Voce dal telefono: %s", esito)
        except Exception as e:  # noqa: BLE001
            log.warning("Voce dal telefono non imparata: %s", e)
        finally:
            wav.unlink(missing_ok=True)
    asyncio.get_running_loop().create_task(impara())


@app.post("/api/voce_telefono")
async def api_voce_telefono(request: Request, audio: UploadFile = File(...), chiamata: str = Form(""),
                            dal_vivo: str = Form(""), dispositivo: str = Form(""), chat: str = Form("")):
    """Un vocale dal telefono, o una frase detta dentro la chiamata di Morgana (`chiamata` = il suo id).
    `dal_vivo` = «1»: registrata adesso con il microfono del telefono (non un file scelto): se arriva dal telefono
    collegato con il codice serve anche a riconoscere meglio la voce dell'utente. `dispositivo` = «nova»: dall'orologio."""
    in_chiamata = telefono_push.tieni_viva(chiamata)
    grezzo = config.CARICATI / f"tel_{uuid.uuid4().hex[:8]}{Path(audio.filename or 'audio.m4a').suffix or '.m4a'}"
    grezzo.write_bytes(await audio.read())
    wav = grezzo.with_name(grezzo.stem + "_16k.wav")
    lingua_sentita = None
    impara = dal_vivo == "1" and _telefono_collegato(request) and not interprete.attivo("telefono")
    try:
        await asyncio.to_thread(_converti_wav, grezzo, wav)
        campioni, _ = voce.leggi_wav(wav)
        if interprete.attivo("telefono"):  # interprete dal telefono: la lingua la riconosce Whisper
            testo, lingua_sentita = await interprete.trascrivi(wav, campioni)
        else:
            testo = await _trascrivi_bene(wav, campioni, None)
    except Exception as e:
        log.warning("Audio dal telefono non elaborato: %s", e)
        testo = None
    finally:
        grezzo.unlink(missing_ok=True)
        if impara and wav.exists() and testo:
            _impara_voce_poi(wav)  # (il file lo cancella lei, dopo)
        else:
            wav.unlink(missing_ok=True)
    if not testo or len(testo.strip()) < 2:
        return {"errore": "Non ho capito l'audio: riprova parlando vicino al telefono."}
    log.info("Dal telefono%s: %s", " (in chiamata)" if in_chiamata else "", testo)
    if in_chiamata and comandi_rapidi.chiude_la_chiamata(testo, True):
        return {"trascrizione": testo, **await _fine_chiamata(chiamata, testo)}
    try:
        aperta = json.loads(chat) if chat and not in_chiamata else None
    except ValueError:
        aperta = None
    with memoria.nella_chat(aperta):  # una chat riaperta sul telefono
        risposta = await cervello.rispondi(testo, canale="telefono", parlante=config.NOME_UTENTE, livello="proprietario",
                                           lingua_sentita=lingua_sentita, in_chiamata=in_chiamata,
                                           dispositivo=_dispositivo(request, dispositivo))
    return {"trascrizione": testo, **await _completa(risposta, True)}


_campioni_telefono: list[float] = []  # quando sono arrivati gli ultimi (al massimo 60 l'ora)


@app.post("/api/voce_telefono/campione")
async def api_campione_voce_telefono(request: Request, audio: UploadFile = File(...)):
    """L'app Android ascolta con il riconoscimento del telefono e, se può, tiene una copia della frase: arriva qui
    solo per imparare la voce dell'utente (niente risposta, niente cervello). Solo dal telefono collegato."""
    if not _telefono_collegato(request):
        return JSONResponse({"ok": False}, status_code=403)
    adesso = time.time()
    _campioni_telefono[:] = [t for t in _campioni_telefono if adesso - t < 3600]
    if len(_campioni_telefono) >= 60:
        return {"ok": False, "esito": "troppi per adesso"}
    _campioni_telefono.append(adesso)
    dati = await audio.read(2_000_001)
    if len(dati) > 2_000_000 or len(dati) < 1000:
        return JSONResponse({"ok": False, "esito": "dimensione non valida"}, status_code=400)
    grezzo = config.CARICATI / f"telc_{uuid.uuid4().hex[:8]}.wav"
    wav = grezzo.with_name(grezzo.stem + "_16k.wav")
    grezzo.write_bytes(dati)
    try:
        await asyncio.to_thread(_converti_wav, grezzo, wav)  # (anche così si scartano i file che non sono audio)
        esito = await asyncio.to_thread(voce.impara_dal_telefono, wav)
    except Exception as e:  # noqa: BLE001
        esito = f"audio non valido ({e.__class__.__name__})"
    finally:
        grezzo.unlink(missing_ok=True)
        wav.unlink(missing_ok=True)
    log.info("Voce dal telefono (app): %s", esito)
    return {"ok": esito.startswith(("imparata", "già nota")), "esito": esito}


def _ultima_frase_morgana() -> str:
    return next((m["testo"] for m in reversed(memoria.cronologia(4)) if m["ruolo"] == "assistant"), "")


def _e_eco(testo: str) -> bool:
    """True se la "frase sentita" è in realtà Morgana stessa (dalle casse) o il contesto ripetuto."""
    import difflib

    def solo_parole(s: str) -> str:  # senza punteggiatura né virgolette, per confrontare il parlato
        return " ".join(re.sub(r"[^\w\s]", " ", s.lower()).split())

    pulito = solo_parole(testo)
    if len(pulito) < 12:
        return False
    # ultima risposta + tutto ciò che è stato detto ad alta voce negli ultimi minuti (da qualsiasi finestra)
    recenti = [solo_parole(f) for _, f in voce.frasi_dette]
    candidate = [solo_parole(_ultima_frase_morgana()), " ".join(recenti[-6:])] + recenti
    for detto in candidate:
        if detto and (pulito in detto or difflib.SequenceMatcher(None, pulito, detto).ratio() > 0.7):
            return True
    return False


def _togli_eco_iniziale(testo: str) -> str:
    """Toglie l'inizio della frase se sono parole appena dette da Morgana (la coda della sua voce dalle casse)."""
    parole = testo.split()
    pulite = [re.sub(r"[^\w]", "", p.lower()) for p in parole]
    migliore = 0
    for detto in [_ultima_frase_morgana()] + [f for _, f in voce.frasi_dette][-6:]:
        frase = " " + " ".join(re.sub(r"[^\w\s]", " ", (detto or "").lower()).split()) + " "
        n = 0
        while n < len(pulite) and f" {' '.join(pulite[:n + 1])} " in frase:
            n += 1
        migliore = max(migliore, n)
    if 4 <= migliore < len(parole):
        log.info("Tolto l'inizio, era la sua voce: %s", " ".join(parole[:migliore]))
        return " ".join(parole[migliore:]).lstrip(" ,.;:!?")
    return testo


async def _trascrivi_bene(percorso: Path, campioni, locale: str | None) -> str | None:
    """Trascrizione precisa online (Groq); se non è disponibile, quella fatta sul PC. Poi le parole che l'utente le
    ha insegnato («quando senti oraison intendo Horizon») si correggono subito."""
    from . import pronuncia

    testo = await _trascrivi_grezza(percorso, campioni, locale)
    corretto = pronuncia.correggi_ascolto(testo) if testo else testo
    if corretto != testo:
        log.info("Parole corrette con il dizionario dell'ascolto")
    return corretto


async def _trascrivi_grezza(percorso: Path, campioni, locale: str | None) -> str | None:
    # nessun suggerimento: sul rumore Whisper "ripeteva" qualsiasi suggerimento come se l'avesse detto l'utente
    # (le ultime frasi di Morgana, «Spotify, Gmail.com», e infine «Morgana.», che la svegliava da sola)
    contesto = ""
    try:
        testo = await llm.trascrivi(percorso, contesto)
        if testo is not None:
            return testo
    except Exception as e:
        log.warning("Trascrizione online non riuscita, uso quella locale: %s", e)
    if locale is not None:
        return locale
    if ascolto.disponibile():
        return await asyncio.to_thread(ascolto.trascrivi, campioni)
    return None


async def _risposta_chiamata(voce_attiva: str) -> dict:
    """L'utente ha detto solo "Morgana": risponde subito e resta in ascolto."""
    frase = random.choice(RISPOSTE_CHIAMATA)
    return {"attivata": True, "testo": frase, "ui": [], "conferma": None,
            "audio_parti": await _parti_chiamata(frase) if voce_attiva == "si" else []}


@app.post("/api/voce")
async def api_voce(audio: UploadFile = File(...), modalita: str = Form("manuale"), voce_attiva: str = Form("si"),
                   solo_controllo: str = Form("no")):
    """modalita: "continua" = aspetta il nome di Morgana; "conversazione" o "manuale" = ascolta tutto.
    solo_controllo="si": dice solo se Morgana è stata chiamata, così l'interfaccia mostra subito che sta pensando."""
    temporaneo = config.CARICATI / f"voce_{uuid.uuid4().hex[:8]}.wav"
    temporaneo.write_bytes(await audio.read())
    try:
        campioni, _ = voce.leggi_wav(temporaneo)
        locale = None
        if voce_mani.dove() and ascolto.disponibile() and await _comando_mani(campioni):
            return {"ignorato": True}  # un comando per il modello: l'ha già ricevuto la pagina
        if modalita == "continua" and ascolto.disponibile():
            # prima si ascolta sul PC: se non c'è il nome di Morgana, niente esce dal computer
            locale = await asyncio.to_thread(ascolto.trascrivi, campioni)
            if not ascolto.contiene_parola(locale):
                return {"ignorato": True}
            log.info("Parola di attivazione sentita: %s", codice_pc.maschera(locale))
            if ascolto.solo_parola(locale):
                return await _risposta_chiamata(voce_attiva)
            if solo_controllo == "si":
                return {"sveglia": True}
        testo = await _trascrivi_bene(temporaneo, campioni, locale)
        if testo is None:
            return {"errore": "Non riesco ad ascoltarti: serve la chiave GROQ_API_KEY nel file impostazioni.txt."}
        pulito = testo.strip().lower()
        if len(pulito) < 2 or any(a in pulito for a in ALLUCINAZIONI):
            return {"ignorato": True}
        if _e_eco(testo):
            log.info("Ignorata (sembra la mia stessa voce): %s", codice_pc.maschera(testo))
            return {"ignorato": True}
        log.info("Ho capito: %s", codice_pc.maschera(testo))
        if modalita == "continua" and not ascolto.contiene_parola(testo) and locale is None:
            return {"ignorato": True}
        if modalita == "continua" and ascolto.solo_parola(testo):
            return await _risposta_chiamata(voce_attiva)
        chi = await asyncio.to_thread(voce.identifica, temporaneo)
        if len(testo.split()) >= 2:
            await asyncio.to_thread(voce.impara_frase, chi)
    finally:
        temporaneo.unlink(missing_ok=True)
    parlante = chi["nome"] if chi else config.NOME_UTENTE
    livello = chi["livello"] if chi else "proprietario"
    parola = re.escape(config.PAROLA_ATTIVAZIONE[:6])
    testo = re.sub(rf"^\W*(ehi|hey|ok|ciao)?\W*{parola}\w*\W*", "", testo, flags=re.I).strip() or testo
    visibile = codice_pc.maschera(testo)
    risposta = await cervello.rispondi(testo, canale="pc", parlante=parlante, livello=livello)
    if not risposta.get("solo_gesto"):  # la faccia del gesto chiesto resta quella
        umori.reagisci(testo, risposta.get("testo"))
    return {"trascrizione": visibile, **await _completa(risposta, voce_attiva == "si")}


@app.post("/api/log")
async def api_log(dati: dict):
    """L'interfaccia scrive qui i suoi problemi, così finiscono nel registro dati/morgana.log."""
    log.info("Interfaccia: %s", str(dati.get("messaggio", ""))[:500])
    return {"ok": True}


@app.post("/api/carica")
async def api_carica(file: UploadFile = File(...)):
    nome = re.sub(r"[^\w.\-]+", "_", Path(file.filename or "file").name)
    destinazione = config.CARICATI / f"{int(time.time())}_{nome}"
    with open(destinazione, "wb") as f:  # a pezzi: un video può essere di qualche giga
        while pezzo := await file.read(4_000_000):
            await asyncio.to_thread(f.write, pezzo)
    memoria.imposta("ultimo_file", str(destinazione))
    immagine = destinazione.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif")
    if immagine:
        memoria.imposta("ultima_immagine", str(destinazione))
    return {"nome": destinazione.name, "url": strumenti.url_media(destinazione), "immagine": immagine}


@app.post("/api/feedback")
async def api_feedback(dati: dict):
    asyncio.create_task(cervello.feedback(int(dati.get("voto", 0)), dati.get("domanda", ""), dati.get("risposta", "")))
    return {"ok": True}


# --- Agenda: impegni e liste, da vedere e modificare nella finestra (e dal telefono) ----------------
@app.get("/api/agenda")
async def api_agenda():
    adesso = time.time()
    impegni = [{**i, "testo": memoria.impegno_con_chiamata(i["testo"])[0]
                + (f" 🔁 {memoria.RIPETIZIONI[i['ripeti']]}" if i.get("ripeti") in memoria.RIPETIZIONI else ""),
                "quando_testo": strumenti.quando_a_parole(i["quando"]), "timer": memoria.e_timer(i["testo"])}
               for i in memoria.impegni_tra(adesso, adesso + 60 * 86400, timer=True) if not memoria.e_scadenza(i["testo"])]
    return {"impegni": impegni, "liste": memoria.tutte_le_liste(),
            "scadenze": [{"id": s["id"], "testo": scadenze.frase(s), "ripeti": scadenze.RIPETI.get(s.get("ripeti") or "", ""),
                          "vicina": (scadenze._giorno(s) - datetime.now().date()).days <= 1, "da_email": s.get("fonte") == "email"}
                         for s in scadenze.aperte()[:30]]}


@app.get("/api/trading")
async def api_trading():
    return trading.stato()


@app.post("/api/trading")
async def api_trading_comando(dati: dict):
    """Dai pulsanti del pannello: pausa, riprendi, azzera (soldi virtuali), aggiorna adesso."""
    azione = dati.get("azione")
    if azione in ("avvia", "ferma"):
        trading.imposta_attivo(azione == "avvia")
    elif azione == "azzera":
        trading.azzera()
    elif azione == "aggiorna":
        await trading.controlla()
    return trading.stato()


# --- Pannelli delle funzioni nuove: League of Legends, spese, concentrazione, diario -------------------
@app.get("/api/lol")
async def api_lol():
    return lol.tabellone(await lol.leggi_partita())


@app.post("/api/lol")
async def api_lol_avvisi(dati: dict):
    lol.imposta_avvisi(bool(dati.get("avvisi")))
    return {"ok": True, "avvisi": lol.avvisi_attivi()}


# --- Pannello Giochi: l'allenatore di partite (tutti i giochi), i giochi installati e League of Legends -------------
SOFTWARE_STEAM = re.compile(r"obs studio|3dmark|wallpaper engine|blender|soundpad|benchmark|\bsdk\b|editor|tool",
                            re.I)  # su Steam ci sono anche programmi che non sono giochi


def _giochi_installati() -> list[str]:
    nomi = sorted({g["Name"] for g in computer.giochi() if not SOFTWARE_STEAM.search(g["Name"])}, key=str.lower)
    lol = computer.trova_app("League of Legends", preciso=True)  # Riot: non sta su Steam né su Epic
    if lol and lol["Name"] not in nomi:
        nomi.insert(0, lol["Name"])
    return nomi


def _analisi_salvate(quante: int = 10) -> list[dict]:
    elenco = []
    for file in sorted(partita_modulo.RESOCONTI.glob("*/resoconto.json"), reverse=True)[:quante]:
        try:
            r = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        elenco.append({"ident": file.parent.name, "titolo": r.get("titolo"), "gioco": r.get("gioco"),
                       "quando": r.get("quando"), "detto": r.get("detto"), "durata": r.get("durata"),
                       "migliori": len(r.get("migliori", [])), "peggiori": len(r.get("peggiori", []))})
    return elenco


@app.get("/api/giochi")
async def api_giochi():
    s = partita_modulo._s
    allenatore = {"attiva": partita_modulo.attiva(), "gioco": s.get("gioco", ""), "foto": len(s.get("foto", [])),
                  "aspetta": partita_modulo.attiva() and not s.get("pid"),
                  "minuti": int((time.time() - s["inizio"]) // 60) if s.get("inizio") and partita_modulo.attiva() else 0}
    return {"allenatore": allenatore, "giochi": await asyncio.to_thread(_giochi_installati),
            "libreria": await asyncio.to_thread(libreria_giochi.elenco), "aiuto": gioco_aiuto.stato(),
            "analisi": _analisi_salvate(), "lol": lol.tabellone(await lol.leggi_partita())}


@app.get("/api/giochi/immagine/{cosa}/{ident}")
async def api_immagine_gioco(cosa: str, ident: str):
    """La copertina, lo sfondo o il titolo disegnato di un gioco di Steam (dai file che Steam ha già sul PC)."""
    f = await asyncio.to_thread(libreria_giochi.immagine_steam, ident, cosa)
    if not f:
        return JSONResponse({"errore": "nessuna immagine"}, status_code=404)
    return FileResponse(f, headers={"Cache-Control": "max-age=86400"})


@app.get("/api/giochi/copertina/{chiave}")
async def api_copertina_trovata(chiave: str):
    """La copertina di un gioco che non sta su Steam, appena cercata (avvia_gioco.py)."""
    dati = avvia_gioco.copertina(chiave)
    if not dati:
        return JSONResponse({"errore": "nessuna immagine"}, status_code=404)
    return Response(dati, media_type="image/jpeg", headers={"Cache-Control": "max-age=3600", "X-Content-Type-Options": "nosniff"})


@app.get("/api/giochi/icona")
async def api_icona_gioco(gioco: str):
    f = await asyncio.to_thread(libreria_giochi.icona, gioco)
    if not f:
        return JSONResponse({"errore": "nessuna icona"}, status_code=404)
    return FileResponse(f, headers={"Cache-Control": "max-age=86400"})


@app.get("/api/giochi/quaderno")
async def api_quaderno_gioco(gioco: str):
    return await asyncio.to_thread(libreria_giochi.quaderno, gioco)


@app.post("/api/giochi/quaderno")
async def api_cambia_quaderno(dati: dict):
    """Gli appunti su un gioco: aggiungi o togli una riga; le anticipazioni della storia sì o no."""
    gioco = str(dati.get("gioco") or "").strip()[:80]
    if not gioco:
        return {"errore": "Quale gioco?"}
    if dati.get("aggiungi"):
        libreria_giochi.annota(gioco, str(dati["aggiungi"]))
    if dati.get("togli"):
        libreria_giochi.togli_nota(gioco, str(dati["togli"]))
    if isinstance(dati.get("anticipazioni"), bool):
        libreria_giochi.anticipazioni(gioco, dati["anticipazioni"])
    return libreria_giochi.quaderno(gioco)


@app.post("/api/giochi/aiuto")
async def api_aiuto_giochi(dati: dict):
    """Le preferenze del riquadro sopra il gioco (tasto, voce, lato, consigli da sola) e «fammi vedere com'è»."""
    if dati.get("prova"):
        gioco_aiuto.esempio()
        return gioco_aiuto.stato()
    gioco_aiuto.imposta(**{k: v for k, v in dati.items() if k in gioco_aiuto.PREDEFINITE})
    return gioco_aiuto.stato()


@app.get("/api/giochi/analisi/{ident}")
async def api_analisi_partita(ident: str):
    file = partita_modulo.RESOCONTI / re.sub(r"[^\w-]", "", ident) / "resoconto.json"
    try:
        return json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"errore": "Analisi non trovata."}


@app.post("/api/giochi")
async def api_azione_giochi(dati: dict):
    """I pulsanti del pannello: gioca (anche con l'allenatore), guarda la partita, analizza, annulla."""
    azione, gioco = dati.get("azione"), (dati.get("gioco") or "").strip()
    ctx = strumenti.Contesto("pc", config.NOME_UTENTE, "proprietario")  # i pulsanti li preme chi usa il PC
    messaggio = ""
    if azione in ("guarda", "gioca_allenatore"):
        messaggio = await strumenti.esegui("partita", {"azione": "avvia", "gioco": gioco}, ctx)
    elif azione in ("analizza", "annulla"):
        messaggio = await strumenti.esegui("partita", {"azione": azione}, ctx)
    if azione in ("gioca", "gioca_allenatore") and gioco:
        esito = await strumenti.esegui("computer", {"azione": "apri_app", "valore": gioco}, ctx)
        messaggio = (esito if azione == "gioca" else f"{esito} {messaggio}").strip()
    return {"ok": True, "messaggio": messaggio}


@app.get("/api/spese")
async def api_spese(mese: str = ""):
    return spese.pannello(mese)


@app.post("/api/spese")
async def api_aggiungi_spesa(dati: dict):
    try:
        importo = round(float(str(dati.get("importo", "0")).replace(",", ".")), 2)
    except ValueError:
        importo = 0
    if importo <= 0:
        return {"ok": False, "messaggio": "Importo non valido."}
    return {"ok": True, "messaggio": spese.aggiungi(importo, (dati.get("descrizione") or "spesa").strip(),
                                                    dati.get("categoria") or "")}


@app.delete("/api/spese/{ident}")
async def api_togli_spesa(ident: int):
    memoria.elimina_spesa(ident)
    return {"ok": True}


@app.post("/api/spese/budget")
async def api_budget(dati: dict):
    try:
        memoria.imposta("budget_mensile", max(0.0, float(str(dati.get("importo", "0")).replace(",", "."))))
    except ValueError:
        return {"ok": False}
    return {"ok": True}


@app.get("/api/concentrazione")
async def api_concentrazione():
    return concentrazione.stato()


@app.post("/api/concentrazione")
async def api_concentrazione_comando(dati: dict):
    """Dai pulsanti del pannello: avvia, ferma, aggiungi 5 minuti, salta la fase."""
    azione = dati.get("azione")
    if azione == "avvia":
        messaggio = concentrazione.avvia(dati.get("minuti"), dati.get("lavoro"), dati.get("pausa"), dati.get("compito") or "")
    elif azione == "ferma":
        messaggio = concentrazione.ferma()
    elif azione == "aggiungi":
        messaggio = concentrazione.aggiungi_minuti(float(dati.get("minuti") or 5))
    elif azione == "salta":
        messaggio = concentrazione.salta()
    else:
        messaggio = ""
    return {**concentrazione.stato(), "messaggio": messaggio}


@app.get("/api/diario")
async def api_diario(giorni: int = 30):
    """Le pagine degli ultimi giorni (le più recenti prima)."""
    from datetime import datetime, timedelta

    a = datetime.now().strftime("%Y-%m-%d")
    da = (datetime.now() - timedelta(days=max(1, min(giorni, 366)))).strftime("%Y-%m-%d")
    pagine = memoria.diario_tra(da, a)
    per_giorno: dict[str, list] = {}
    for p in pagine:
        per_giorno.setdefault(p["giorno"], []).append(p)
    return {"giorni": [{"giorno": g, "titolo": diario._giorno_a_parole(g), "pagine": per_giorno[g]}
                       for g in sorted(per_giorno, reverse=True)]}


@app.post("/api/diario")
async def api_scrivi_diario(dati: dict):
    return {"ok": True, "messaggio": diario.scrivi(dati.get("testo") or "")}


@app.post("/api/diario/riepilogo")
async def api_riepilogo_ora():
    return {"testo": await diario.riepilogo() or "Oggi non è successo ancora niente da raccontare."}


@app.delete("/api/diario/{ident}")
async def api_togli_diario(ident: int):
    memoria.elimina_diario(ident)
    return {"ok": True}


@app.post("/api/lettura")
async def api_lettura(dati: dict):
    """Pulsanti del pannello di lettura: pausa, continua, salta, indietro, basta."""
    frase, parti = lettura.comando(dati.get("azione") or "pausa")
    # la voce la dà sempre la finestra di Morgana (anche se il pulsante è nel Visore): una voce sola, mai due
    await avvisi.invia_al_pc({"tipo": "dici", "ferma": True, "audio_parti": parti})
    return {"testo": frase}


@app.get("/api/cucina")
async def api_cucina():
    return cucina.stato()


@app.post("/api/cucina")
async def api_cucina_comando(dati: dict):
    """Pulsanti del pannello della ricetta: avanti, indietro, ripeti, ingredienti, basta (detto anche a voce)."""
    testo = cucina.comando(dati.get("azione") or "avanti")
    await avvisi.invia_al_pc({"tipo": "dici", "ferma": True, "audio_parti": await voce.sintetizza_parti(testo)})
    return {**cucina.stato(), "testo": testo}


@app.delete("/api/impegni/{ident}")
async def api_cancella_impegno(ident: int):
    memoria.cancella_impegno(ident)
    return {"ok": True}


@app.post("/api/liste/{nome}")
async def api_aggiungi_a_lista(nome: str, dati: dict):
    nuove = memoria.aggiungi_a_lista(nome, [v for v in re.split(r",|\n", dati.get("voce") or "") if v.strip()])
    return {"ok": True, "aggiunte": nuove}


@app.delete("/api/liste/voce/{ident}")
async def api_togli_voce(ident: int):
    memoria.togli_voce(ident)
    return {"ok": True}


@app.get("/api/benvenuto")
async def api_benvenuto(voce_attiva: int = 1):
    """Il briefing all'accensione (ora, meteo, impegni), già pronto da dire a voce. Vuoto se l'ha già fatto da poco
    (per esempio a voce appena acceso il PC, con la finestra ancora chiusa). A voce solo se l'utente lo vuole
    (modo_saluto): di solito resta scritto nella chat («silenzioso»)."""
    modo = modo_saluto()
    if modo == "niente" or not saluto_da_fare():
        return {"testo": "", "audio_parti": []}
    a_voce = bool(voce_attiva) and modo == "voce"
    if not await saluto_ancora_utile(a_voce):
        return {"testo": "", "audio_parti": []}
    testo = await cervello.benvenuto()
    log.info("Benvenuto (%s): %s", modo, testo)
    memoria.aggiungi_messaggio("pc", "assistant", testo)
    return {"testo": testo, "audio_parti": await voce.sintetizza_parti(testo) if a_voce else [],
            "silenzioso": not a_voce}


@app.post("/api/parla")
async def api_parla(dati: dict):
    return {"audio_parti": await voce.sintetizza_parti(dati.get("testo", ""))}


@app.post("/api/voci")
async def api_registra_voce(nome: str = Form(...), livello: str = Form("ospite"), campioni: list[UploadFile] = File(...)):
    if not voce.riconoscimento_disponibile():
        return {"errore": "Il riconoscimento delle voci non è installato (vedi GUIDA)."}
    file = []
    try:
        for i, c in enumerate(campioni):
            f = config.CARICATI / f"registra_{uuid.uuid4().hex[:6]}_{i}.wav"
            f.write_bytes(await c.read())
            file.append(f)
        esito = await asyncio.to_thread(voce.registra, nome, livello, file)
        return {"ok": True, "messaggio": esito}
    except Exception as e:
        log.exception("Registrazione voce non riuscita")
        return {"errore": f"Registrazione non riuscita: {e}"}
    finally:
        for f in file:
            f.unlink(missing_ok=True)


@app.delete("/api/voci/{nome}")
async def api_elimina_voce(nome: str):
    memoria.elimina_voce(nome)
    return {"ok": True}


@app.websocket("/ws")
async def ws(collegamento: WebSocket):
    dal_computer = dal_pc(collegamento)
    if not origine_ok(collegamento) or not _autorizzato(dal_computer, collegamento.cookies):
        if not origine_ok(collegamento):
            log.warning("Collegamento in diretta rifiutato: arriva da un altro sito (%s)", collegamento.headers.get("origin"))
        await collegamento.close(code=4403)
        return
    await collegamento.accept()
    avvisi.clienti.add(collegamento)
    if not dal_computer:
        avvisi.telefoni.add(collegamento)  # le «chiamate» squillano qui
    try:
        while True:
            messaggio = await collegamento.receive_text()
            if not messaggio.startswith("{"):
                continue  # "ping" per tenere viva la connessione
            tipo = json.loads(messaggio).get("tipo")
            if tipo == "parlo" and lettura.in_corso():
                # mentre legge ad alta voce si resta in ascolto, ma solo del nome: «Morgana, pausa» la ferma
                # (la sua voce risentita dal microfono non conta: non dice «Morgana» e l'eco si riconosce)
                orecchio.parla_fino = 0.0
                orecchio.conversazione_fino = 0.0
                asyncio.create_task(asyncio.to_thread(musica.abbassa_altri))
                _stato_hud("parla")
            elif tipo == "parlo":  # Morgana sta parlando dalle casse: l'orecchio non deve sentirla
                orecchio.parla_fino = time.time() + 120
                asyncio.create_task(asyncio.to_thread(musica.abbassa_altri))  # e la musica si abbassa
                _stato_hud("parla")  # l'icona dell'HUD pulsa mentre parla
            elif tipo == "zitta":  # ha finito: per un po' si può rispondere senza dire «Morgana»
                _stato_hud("ascolto")
                orecchio.parla_fino = time.time() + 0.7  # la coda della sua voce (e l'eco della stanza) non conta
                # dopo un comando di musica la conversazione finisce subito, così la musica torna su
                # durante un quiz o una ricetta si risponde senza fretta (e senza dire «Morgana»)
                orecchio.conversazione_fino = time.time() + (1.5 if orecchio.conversazione_breve
                                                             else config.CONVERSAZIONE_SECONDI + 40 if quiz.attivo()
                                                             else config.CONVERSAZIONE_SECONDI + 15 if cucina.attiva()
                                                             else config.CONVERSAZIONE_SECONDI)
                orecchio.conversazione_breve = False
                if interprete.attivo():  # interprete: si ascolta senza «Morgana» finché è acceso
                    orecchio.conversazione_fino = max(orecchio.conversazione_fino, interprete.scadenza())
    except (WebSocketDisconnect, ValueError):
        pass
    finally:
        avvisi.clienti.discard(collegamento)
        avvisi.telefoni.discard(collegamento)


@app.websocket("/ws/app")
async def ws_app(collegamento: WebSocket):
    """Il servizio dell'app Android (cellulare.py): sempre collegato, anche ad app chiusa. Stesso gettone del telefono
    collegato con il codice; manda i messaggi arrivati sul telefono e riceve comandi, chiamate e avvisi."""
    if not origine_ok(collegamento) or not _autorizzato(dal_pc(collegamento), collegamento.cookies):
        await collegamento.close(code=4403)
        return
    await collegamento.accept()
    ponte.collegato_direttamente(collegamento.cookies.get(BISCOTTO_APP))  # (quello via ntfy non serve più: niente doppioni)
    for vecchio in cellulare.aggiungi(collegamento, collegamento.cookies.get(BISCOTTO_APP) or ""):
        avvisi.telefoni.discard(vecchio)  # lo stesso telefono, sul collegamento di prima: non risponde più
    avvisi.telefoni.add(collegamento)  # le «chiamate» di Morgana squillano anche qui (a schermo intero)
    inizio, chiuso = time.time(), "?"
    try:
        while True:
            messaggio = await collegamento.receive_text()
            if len(messaggio) > 300_000:  # niente messaggi giganti (anche da un telefono rubato): si ignorano
                log.warning("Messaggio troppo grande dall'app del telefono: ignorato (%d byte)", len(messaggio))
                continue
            if messaggio.startswith("{"):
                try:
                    await cellulare.ricevuto(collegamento, json.loads(messaggio))
                except Exception as e:  # noqa: BLE001
                    log.warning("Messaggio dell'app del telefono non gestito: %s", e)
    except (WebSocketDisconnect, ValueError) as e:
        chiuso = getattr(e, "code", type(e).__name__)
    finally:
        log.info("App del telefono scollegata dopo %d min (codice %s)", (time.time() - inizio) / 60, chiuso)
        cellulare.togli(collegamento)
        avvisi.telefoni.discard(collegamento)


@app.post("/api/cellulare")
async def api_cellulare(request: Request, dati: dict):
    """I pulsanti del pannello 📲 Telefono sul PC: comandi semplici al telefono (solo dal PC, solo queste azioni)."""
    if not dal_pc(request):
        return Response(status_code=403)
    azione = str(dati.get("azione") or "")
    if azione not in ("trova", "batteria", "posizione", "parcheggio", "notifiche"):
        return JSONResponse({"errore": "Azione sconosciuta."}, status_code=400)
    r = await cellulare.comanda(azione, {"stato": "leggi"} if azione == "parcheggio" else {})
    testo = r.get("testo", "")
    if azione == "notifiche" and r.get("notifiche"):
        testo = "Sul telefono: " + "; ".join(f"{n.get('mittente')}: {n.get('testo')}" for n in r["notifiche"][:8])
    return {"ok": bool(r.get("ok")), "testo": testo}


@app.get("/app/versione")
async def versione_app():
    """L'app Android chiede se c'è una versione nuova (si aggiorna da sola): il numero e il link per gli amici (quello
    della cartella condivisa che l'utente ha scelto di dare), niente di personale."""
    return {"versione": cellulare.versione_pronta(), "versione_amici": github_rilasci._versione_app(), "link_amici": memoria.leggi("link_amici") or ""}


@app.get("/api/link_amici")
async def api_link_amici():
    cartella = Path.home() / "Desktop" / "Morgana per gli amici"
    try:
        import ctypes.wintypes

        buf = ctypes.create_unicode_buffer(260)
        ctypes.windll.shell32.SHGetFolderPathW(None, 0x0010, None, 0, buf)  # il Desktop vero (anche dentro OneDrive)
        cartella = Path(buf.value) / "Morgana per gli amici"
    except Exception:  # noqa: BLE001
        pass
    return {"link": memoria.leggi("link_amici") or "", "cartella": str(cartella), "pronta": (cartella / "MorganaAmici.apk").exists()}


@app.post("/api/link_amici")
async def api_imposta_link_amici(dati: dict):
    """Il link della cartella «Morgana per gli amici» condivisa dall'utente (OneDrive, Google Drive…): così gli amici
    scaricano l'app anche a PC spento. Solo indirizzi https; vuoto = toglierlo."""
    link = str(dati.get("link") or "").strip()
    if link and (not re.fullmatch(r"https://[^\s<>\"']{8,400}", link)):
        return JSONResponse({"errore": "Il link deve cominciare con https:// (copialo da «Condividi» → «Copia link»)."},
                            status_code=400)
    memoria.imposta("link_amici", link)
    return await api_link_amici()


@app.get("/.well-known/assetlinks.json")
async def collegamenti_android():
    """Android verifica che il link del QR (/collega) sia davvero di Morgana: l'impronta della firma dell'app (pubblica
    per natura: serve proprio a dimostrare chi è). Così il QR apre l'app e non il browser."""
    impronta = Path(os.environ.get("LOCALAPPDATA", "")) / "Morgana" / "app" / "impronta.txt"
    if not impronta.exists():
        return JSONResponse([])
    return JSONResponse([{"relation": ["delegate_permission/common.handle_all_urls"],
                          "target": {"namespace": "android_app", "package_name": "it.morgana.app",
                                     "sha256_cert_fingerprints": [impronta.read_text().strip()]}}])


@app.get("/collega")
async def collega_qr(codice: str = ""):
    """Il QR del pannello 📲 Telefono: con l'app installata si apre l'app (che si collega da sola); senza, la pagina
    di installazione con il codice già scritto. Il codice resta quello di sempre (10 minuti, tentativi limitati)."""
    from fastapi.responses import RedirectResponse

    cifre = "".join(c for c in codice if c.isdigit())[:6]
    return RedirectResponse(f"/installa?codice={cifre}" if len(cifre) == 6 else "/installa", status_code=302)


@app.get("/app/Morgana.apk")
async def scarica_app():
    """L'app Android (pagina /installa): pubblica come la pagina, non contiene niente di personale (né chiavi né dati;
    per collegarsi serve comunque il codice del PC)."""
    apk = Path(os.environ.get("LOCALAPPDATA", "")) / "Morgana" / "app" / "Morgana.apk"
    if not apk.exists():
        return JSONResponse({"errore": "L'app non è ancora pronta su questo PC."}, status_code=404)
    return FileResponse(apk, media_type="application/vnd.android.package-archive", filename="Morgana.apk",
                        headers={"Cache-Control": "no-store"})


@app.get("/app/MorganaAmici.apk")
async def scarica_app_amici():
    """La versione per gli amici: funziona da sola sul loro telefono, con le loro chiavi gratuite; ha meno permessi
    (niente SMS, telefonate dirette, lettura delle notifiche…), così Android la installa senza storie."""
    apk = Path(os.environ.get("LOCALAPPDATA", "")) / "Morgana" / "app" / "MorganaAmici.apk"
    if not apk.exists():
        return JSONResponse({"errore": "L'app per gli amici non è ancora pronta su questo PC."}, status_code=404)
    return FileResponse(apk, media_type="application/vnd.android.package-archive", filename="MorganaAmici.apk",
                        headers={"Cache-Control": "no-store"})


if __name__ == "__main__":
    if sys.platform == "win32":
        os.system("")  # colori nella console di Windows
    uvicorn.run(app, host="127.0.0.1", port=config.PORTA, log_level="warning")
