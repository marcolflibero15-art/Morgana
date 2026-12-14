"""Allenatore per ogni videogioco (come quello di League of Legends, ma per tutti i giochi, anche quelli che non
danno dati a nessun programma). Quando l'utente dice «Morgana, guarda la partita», Morgana scatta una foto del gioco
ogni 15 secondi, solo mentre il gioco è davanti: mai il desktop, una chat o un'altra finestra (scelta dell'utente).
A fine partita (gioco chiuso, oppure «analizza la partita») le foto vanno a Gemini a gruppi di sei: cosa succede in
ognuna, poi un allenatore mette insieme i momenti migliori, gli errori e come sarebbe potuta andare meglio.
Le foto restano sul PC: dopo l'analisi si tengono solo quelle dei momenti scelti, per mostrarli nel resoconto.
"""
import asyncio
import base64
import ctypes
import io
import json
import logging
import os
import re
import shutil
import threading
import time
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

import psutil

from . import config, llm, memoria

log = logging.getLogger("morgana.partita")
OGNI = 15                  # secondi tra una foto e l'altra
MASSIMO_FOTO = 720         # 3 ore di gioco
DA_ANALIZZARE = 40         # al massimo 10 gruppi da 4: pochi minuti di quota gratuita di Gemini
PER_GRUPPO = 4             # foto grandi: i numeri e i simboli sullo schermo si leggono
ATTESA_GIOCO = 15 * 60     # se l'utente lo dice prima di aprire il gioco, lo si aspetta fino a 15 minuti
PRIVATE = Path(os.environ.get("LOCALAPPDATA") or config.DATI) / "Morgana" / "partite"  # fuori da OneDrive
RESOCONTI = config.GENERATI / "partite"  # i momenti scelti e il resoconto (si vedono nell'app)
# programmi che non sono giochi anche se a schermo intero (un video, il browser, Morgana...)
NON_GIOCHI = {"explorer.exe", "chrome.exe", "msedge.exe", "firefox.exe", "opera.exe", "brave.exe", "vlc.exe",
              "discord.exe", "steam.exe", "steamwebhelper.exe", "epicgameslauncher.exe", "whatsapp.exe",
              "python.exe", "pythonw.exe", "obs64.exe", "spotify.exe", "simpmusic.exe", "applicationframehost.exe",
              "deezer.exe", "amazon music.exe", "tidal.exe", "itunes.exe", "applemusic.exe", "aimp.exe",
              "foobar2000.exe", "musicbee.exe", "winamp.exe", "youtube music.exe", "wmplayer.exe",
              "searchhost.exe", "shellexperiencehost.exe", "lockapp.exe", "taskmgr.exe", "code.exe",
              "wallpaper32.exe", "wallpaper64.exe", "ui32.exe", "ui64.exe"}  # gli sfondi animati (da Steam)

user32 = ctypes.windll.user32
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.IsZoomed.argtypes = [wintypes.HWND]

_s: dict = {"attiva": False}
_lock = threading.Lock()
_loop = None  # il ciclo di Morgana: il filo delle foto gli passa la fine della partita
# la imposta main: coroutine (avviso, dati). Con un avviso lo dice all'utente; con i dati fa l'analisi e lo avvisa
al_termine = None


def _avvisa(testo: str | None, dati: dict | None):
    """Dal filo delle foto: un avviso, o la partita finita da analizzare (nel ciclo di Morgana)."""
    if al_termine and _loop:
        asyncio.run_coroutine_threadsafe(al_termine(testo, dati), _loop)


def attiva() -> bool:
    return bool(_s.get("attiva"))


def _finestra_davanti() -> tuple[int, int, str, str]:
    """(finestra, pid, percorso del programma, titolo) di ciò che l'utente sta usando adesso."""
    hwnd = user32.GetForegroundWindow()
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    try:
        percorso = psutil.Process(pid.value).exe()
    except psutil.Error:
        percorso = ""
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return hwnd, pid.value, percorso, buf.value


def _schermo_intero(hwnd) -> bool:
    if user32.IsZoomed(hwnd):
        return False  # una finestra ingrandita copre lo schermo, ma non è un gioco
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.right - r.left >= user32.GetSystemMetrics(0) - 2 and r.bottom - r.top >= user32.GetSystemMetrics(1) - 2


def nome_gioco(percorso: str, titolo: str = "", hwnd: int = 0) -> str:
    """Il nome del gioco se il programma è un gioco di Steam o Epic (dalla cartella in cui è installato) oppure un
    programma a schermo intero che non è un browser o un'app nota; "" altrimenti."""
    from . import computer

    if not percorso or Path(percorso).name.lower() in NON_GIOCHI:
        return ""
    basso = percorso.lower()
    for g in computer.giochi():
        if g.get("Cartella") and basso.startswith(g["Cartella"].lower().rstrip("\\/") + os.sep):
            return g["Name"]
    if "riot games" in basso and "league" in basso:
        return "League of Legends"
    if hwnd and _schermo_intero(hwnd):
        return (titolo or Path(percorso).stem).strip()
    return ""


def avvia(gioco_chiesto: str = "") -> str:
    """Comincia a guardare: il gioco davanti adesso, oppure il primo che l'utente apre (entro 15 minuti).
    Va chiamata dal ciclo di Morgana (serve per avvisare a fine partita)."""
    global _loop
    try:
        _loop = asyncio.get_running_loop()
    except RuntimeError:
        pass
    with _lock:
        if _s.get("attiva"):
            return f"Sto già guardando {_s.get('gioco') or 'la partita'}: quando hai finito dimmi «analizza la partita»."
        ident = datetime.now().strftime("%Y%m%d-%H%M%S")
        cartella = PRIVATE / ident
        cartella.mkdir(parents=True, exist_ok=True)
        _s.clear()
        _s.update(attiva=True, ident=ident, cartella=cartella, foto=[], gioco="", pid=0, inizio=0.0, nere=0,
                  avviata=time.time(), chiesto=gioco_chiesto, avvisato_nero=False)
    hwnd, pid, percorso, titolo = _finestra_davanti()
    nome = nome_gioco(percorso, titolo, hwnd)
    if nome:
        _aggancia(nome, pid)
    threading.Thread(target=_guarda, daemon=True, name="partita").start()
    if nome:
        return f"Ok, guardo la tua partita a {nome}. Quando hai finito dimmi «analizza la partita», o chiudi il gioco."
    return ("Ok: appena apri il gioco comincio a guardare (solo il gioco, niente altre finestre). A fine partita "
            "dimmi «analizza la partita», o chiudi il gioco.")


def _aggancia(nome: str, pid: int):
    _s.update(gioco=nome, pid=pid, inizio=time.time())
    log.info("Partita: guardo %s (processo %d)", nome, pid)


def _guarda():
    """Il filo che scatta le foto. Finisce da solo quando il gioco si chiude (e allora parte l'analisi)."""
    from PIL import ImageGrab, ImageStat

    prossima = 0.0
    while _s.get("attiva"):
        time.sleep(1)
        adesso = time.time()
        if not _s["pid"]:  # il gioco non c'è ancora: lo si aspetta
            hwnd, pid, percorso, titolo = _finestra_davanti()
            nome = nome_gioco(percorso, titolo, hwnd)
            if nome:
                _aggancia(nome, pid)
            elif adesso - _s["avviata"] > ATTESA_GIOCO:
                log.info("Partita: nessun gioco aperto in 15 minuti, smetto di aspettare")
                _chiudi(analizza=False)
            continue
        if not psutil.pid_exists(_s["pid"]):  # gioco chiuso: la partita è finita
            log.info("Partita: %s chiuso, %d foto", _s["gioco"], len(_s["foto"]))
            _chiudi(analizza=True)
            return
        if adesso < prossima:
            continue
        prossima = adesso + OGNI
        hwnd, pid, _, _ = _finestra_davanti()
        if pid != _s["pid"]:
            continue  # davanti c'è altro (desktop, chat, browser): niente foto
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        try:
            foto = ImageGrab.grab(bbox=(r.left, r.top, r.right, r.bottom), all_screens=True).convert("RGB")
        except Exception as e:
            log.info("Partita: foto non riuscita: %s", e)
            continue
        if max(ImageStat.Stat(foto.resize((64, 36))).mean) < 6:  # nera: gioco a schermo intero «esclusivo»
            _s["nere"] += 1
            if _s["nere"] == 4 and not _s["foto"] and not _s["avvisato_nero"]:
                _s["avvisato_nero"] = True
                _avvisa("Le foto del gioco mi vengono nere: nelle impostazioni video del gioco scegli la modalità "
                        "«finestra senza bordi» (borderless), così riesco a vedere la partita.", None)
            continue
        foto.thumbnail((960, 540))
        percorso_foto = _s["cartella"] / f"{len(_s['foto']) + 1:04d}.jpg"
        foto.save(percorso_foto, "JPEG", quality=72)
        _s["foto"].append((adesso - _s["inizio"], percorso_foto))
        if len(_s["foto"]) >= MASSIMO_FOTO:
            log.info("Partita: 3 ore di foto, mi fermo e analizzo")
            _chiudi(analizza=True)
            return


def _chiudi(analizza: bool):
    with _lock:
        if not _s.get("attiva"):
            return
        _s["attiva"] = False
        dati = dict(_s)
    if analizza and dati["foto"]:
        _avvisa(None, dati)  # main fa partire l'analisi e avvisa l'utente
    else:
        shutil.rmtree(dati["cartella"], ignore_errors=True)


def ferma(analizza: bool = True) -> dict | None:
    """«Analizza la partita» / «basta guardare»: smette di guardare. Restituisce i dati da analizzare (o None)."""
    with _lock:
        if not _s.get("attiva"):
            return None
        _s["attiva"] = False
        dati = dict(_s)
    if not analizza or not dati["foto"]:
        shutil.rmtree(dati["cartella"], ignore_errors=True)
        return None
    return dati


def stato() -> str:
    if not _s.get("attiva"):
        return "Adesso non sto guardando nessuna partita."
    if not _s["pid"]:
        return "Sto aspettando che apri il gioco."
    minuti = int((time.time() - _s["inizio"]) // 60)
    return f"Sto guardando {_s['gioco']} da {minuti} minuti: ho {len(_s['foto'])} foto della partita."


# --- Analisi ------------------------------------------------------------------------------------
def _tempo(secondi: float) -> str:
    m, s = divmod(int(secondi), 60)
    return f"{m // 60}:{m % 60:02d}:{s:02d}" if m >= 60 else f"{m}:{s:02d}"


def scegli(foto: list, quante: int = DA_ANALIZZARE) -> list:
    """Al massimo `quante` foto, distribuite su tutta la partita (l'inizio, la fine e tutto quello che c'è in mezzo)."""
    if len(foto) <= quante:
        return list(foto)
    passo = (len(foto) - 1) / (quante - 1)
    return [foto[round(i * passo)] for i in range(quante)]


# --- Come funziona il gioco: una scheda presa dal web, prima di guardare le foto -----------------------------------
# Senza, il cervello che guarda le foto indovina (in Dead by Daylight vedeva «torrette» che non esistono): con la
# scheda sa cosa sono i numeri e i simboli sullo schermo, i ruoli, come si vince e gli errori tipici.
SCHEDE = config.DATI / "giochi"
SCHEDA_VALIDA = 30 * 86400  # un mese: i giochi cambiano con gli aggiornamenti
SCRIVI_SCHEDA = """Sei un giocatore esperto di {gioco}. Dalle FONTI qui sotto (guide e wiki lette adesso) scrivi in
italiano una SCHEDA DEL GIOCO per un allenatore che guarderà le foto di una partita. Al massimo 450 parole, con questi
titoletti:
GENERE E OBIETTIVO: com'è fatta una partita, come si vince e come si perde.
RUOLI E MODALITÀ: chi può essere il giocatore (es. squadre, classi, sopravvissuto/killer) e come si riconosce dallo schermo.
L'INTERFACCIA: cosa mostrano i numeri, le barre e i simboli sullo schermo (vita, obiettivi rimasti, risorse, mappa...).
MECCANICHE IMPORTANTI: le azioni e gli oggetti principali, con i loro nomi veri nel gioco.
ERRORI TIPICI E BUONE ABITUDINI: quelli che un allenatore correggerebbe.
Regole: scrivi SOLO ciò che dicono le fonti (o che è sicuro al 100% per questo gioco); se una cosa non la sai, non
scriverla (meglio una scheda più corta che una sbagliata). Niente meccaniche di altri giochi, niente tabelle: righe
brevi che iniziano con «- »."""


def _nome_scheda(gioco: str) -> Path:
    return SCHEDE / (re.sub(r"[^\w]+", "_", gioco.lower()).strip("_")[:60] + ".txt")


async def conosci_gioco(gioco: str) -> str:
    """La scheda di come funziona il gioco: dal disco se è recente, se no dal web (guide in italiano e in inglese)."""
    from . import ricerca

    percorso = _nome_scheda(gioco)
    if percorso.exists() and time.time() - percorso.stat().st_mtime < SCHEDA_VALIDA:
        return percorso.read_text(encoding="utf-8")
    fonti, siti = [], set()
    for domanda in (f"{gioco} beginner guide how to play objectives HUD",
                    f"{gioco} wiki gameplay mechanics",
                    f"{gioco} guida per principianti consigli errori da evitare"):
        try:
            for f in await ricerca.fonti(domanda, quante=2):
                if f["sito"] not in siti:  # ogni sito una volta sola
                    siti.add(f["sito"])
                    fonti.append(f)
        except Exception as e:
            log.info("Partita: ricerca su %s non riuscita: %s", gioco, e)
    if not fonti:
        return ""
    testo = "\n\n".join(f"[{f['sito']}]\n{f['testo']}" for f in fonti)[:16000]
    try:  # Gemini: conosce meglio i giochi e legge testi lunghi
        risposta, _ = await llm.chat([{"role": "system", "content": SCRIVI_SCHEDA.format(gioco=gioco)},
                                      {"role": "user", "content": f"FONTI:\n{testo}"}],
                                     max_token=3500, temperatura=0.1, attesa=60, preferisci="gemini,gemini2,gemini3")
    except llm.NessunCervello:
        return ""
    scheda = re.sub(r"<(think|thought)>.*?</\1>", "", risposta.content or "", flags=re.S).strip()
    if len(scheda) > 300:
        SCHEDE.mkdir(parents=True, exist_ok=True)
        percorso.write_text(scheda, encoding="utf-8")
        log.info("Partita: scheda di %s pronta (%d caratteri, %d fonti)", gioco, len(scheda), len(fonti))
    return scheda


TERMINI = """Gioco: {gioco}. Ecco cosa si vede nelle foto di una partita:
{righe}
Elenca fino a 3 cose SPECIFICHE di questo gioco che compaiono nelle foto e che un allenatore dovrebbe conoscere bene
per dare consigli giusti: nomi di personaggi, avversari, oggetti, abilità o modalità particolari (es. un killer, un
oggetto, una scritta sullo schermo). Una per riga, solo il nome, senza spiegazioni. Se non ce ne sono scrivi «nessuno»."""


async def approfondisci_termini(gioco: str, righe: list[str]) -> str:
    """Le cose particolari viste nelle foto (un avversario, un oggetto, un'abilità): una ricerca veloce per ognuna,
    così i consigli tengono conto di come funzionano davvero (es. le torrette contro lo Xenomorfo in Dead by Daylight)."""
    from . import ricerca

    try:
        risposta, _ = await llm.chat([{"role": "user", "content": TERMINI.format(gioco=gioco, righe="\n".join(righe)[:6000])}],
                                     max_token=1500, temperatura=0.1, preferisci="gemini,gemini2")
    except llm.NessunCervello:
        return ""
    termini = [t.strip(" -•*\t«»\"") for t in (risposta.content or "").splitlines()]
    termini = [t for t in termini if 2 < len(t) < 60 and "nessun" not in t.lower()][:3]
    note = []
    for termine in termini:
        try:
            fonti = await ricerca.fonti(f"{gioco} {termine} how it works", quante=1)
        except Exception:
            continue
        if fonti:
            note.append(f"[{termine}] ({fonti[0]['sito']}): {fonti[0]['testo'][:1300]}")
    if note:
        log.info("Partita: approfonditi %s", ", ".join(termini))
    return "\n".join(note)


def mosaico(gruppo: list, primo: int) -> str:
    """Quattro foto in una sola immagine (2 x 2, abbastanza grandi da leggere i numeri sullo schermo), ognuna con la sua
    etichetta «F7 · 5:30»: una sola domanda a Gemini invece di quattro. In base64, JPEG."""
    from PIL import Image, ImageDraw, ImageFont

    l, a = 960, 540
    colonne = 2
    righe = (len(gruppo) + colonne - 1) // colonne
    tela = Image.new("RGB", (l * colonne, a * righe), (0, 0, 0))
    try:
        carattere = ImageFont.truetype("arialbd.ttf", 30)
    except OSError:
        carattere = ImageFont.load_default()
    for i, (secondi, percorso) in enumerate(gruppo):
        with Image.open(percorso) as foto:
            foto = foto.convert("RGB").resize((l, a))
        x, y = (i % colonne) * l, (i // colonne) * a
        tela.paste(foto, (x, y))
        disegno = ImageDraw.Draw(tela)
        etichetta = f"F{primo + i} · {_tempo(secondi)}"
        disegno.rectangle((x, y, x + 200, y + 42), fill=(0, 0, 0))
        disegno.text((x + 8, y + 4), etichetta, fill=(255, 230, 80), font=carattere)
    buffer = io.BytesIO()
    tela.save(buffer, "JPEG", quality=80)
    return base64.b64encode(buffer.getvalue()).decode()


VISTA = ("Sei un allenatore esperto di videogiochi e guardi le foto della partita di {nome}, a {gioco}.\n{scheda}"
         "L'immagine contiene {n} foto in ordine di tempo, ognuna con un'etichetta gialla in alto a sinistra (es. "
         "«F7 · 5:30»). Per OGNI foto scrivi una riga, così:\n"
         "F<numero> | <cosa succede: la situazione, cosa sta facendo il giocatore, cosa dice l'interfaccia (vita, "
         "punteggio, obiettivi rimasti, nemici), con i nomi veri del gioco> | <BUONO, ERRORE o NORMALE> | <perché, in "
         "poche parole>\n"
         "Solo ciò che si vede davvero, senza inventare: se non sai cos'è una cosa, descrivila com'è invece di dargli un "
         "nome. Se una foto è un menu, un caricamento o una pausa scrivi «menu» al posto della descrizione. Niente altro "
         "testo.")

ALLENATORE = """Sei un allenatore esperto di {gioco}, sincero ma incoraggiante, e parli in italiano a {nome}.
{scheda}Ecco cosa si vede nella sua partita, foto per foto (una ogni {passo} secondi circa; durata {durata}):
{righe}
{extra}
I consigli devono valere davvero in {gioco}, con le sue meccaniche e i suoi nomi (quelli della scheda): niente cose
di altri giochi. Se dalle foto non si capisce un momento, non giudicarlo.
Rispondi SOLO in questo formato:
DETTO: <2 o 3 frasi naturali da dire a voce: com'è andata, il momento migliore e la cosa più importante da migliorare>
TITOLO: <titolo breve>
MIGLIORI:
F<numero> | <cosa ha fatto bene e perché è stato utile>
(fino a 3 righe)
PEGGIORI:
F<numero> | <cosa è andato storto> | <come sarebbe potuta andare meglio: cosa fare invece, in modo concreto per questo gioco>
(fino a 3 righe; esempio: «F8 | Ti sei nascosto nell'armadietto con il killer a due passi | Meglio scappare verso un
bancale e farlo girare intorno, l'armadietto funziona solo se non ti ha visto»: tre parti separate da |)
CONSIGLI:
- <un consiglio pratico per la prossima partita>
(fino a 3 righe)
Usa solo i momenti descritti (con il loro numero F); se le foto non bastano per capire qualcosa, dillo."""


def _righe(testo: str, etichetta: str) -> list[str]:
    parte = re.search(rf"^\W*{etichetta}\W*:?\s*$(.*?)(?=^\W*(DETTO|TITOLO|MIGLIORI|PEGGIORI|CONSIGLI)\W*:|\Z)", testo,
                      re.S | re.M | re.I)
    if not parte:
        return []
    return [r.strip(" -•*\t") for r in parte.group(1).splitlines() if r.strip(" -•*\t") and not r.strip().startswith("(")]


def leggi_resoconto(testo: str) -> dict:
    """Dalla risposta dell'allenatore: {detto, titolo, migliori:[(F, testo)], peggiori:[(F, testo, meglio)], consigli}."""
    testo = re.sub(r"<(think|thought)>.*?</\1>", "", testo or "", flags=re.S)
    detto = re.search(r"^\W*DETTO\W*:?\s*(.+)$", testo, re.M | re.I)
    titolo = re.search(r"^\W*TITOLO\W*:?\s*(.+)$", testo, re.M | re.I)

    def momenti(etichetta: str, campi: int) -> list[tuple]:
        uscita = []
        for riga in _righe(testo, etichetta):
            pezzi = [p.strip() for p in riga.split("|")]
            numero = re.match(r"F?\s*(\d+)", pezzi[0], re.I)
            if numero and len(pezzi) >= 2:
                uscita.append((int(numero.group(1)), *pezzi[1:campi], *[""] * (campi - len(pezzi))))
        return uscita[:3]

    peggiori = []
    for numero, storto, meglio in momenti("PEGGIORI", 3):
        if not meglio:  # tutto in una frase: «...esplosione. Avresti dovuto aspettare...» -> le due parti
            pezzi = re.split(r"(?<=[.!;])\s+(?=(?:Avresti|Sarebbe stato|Meglio|Era meglio|È meglio|Potevi|Invece|"
                             r"La prossima volta|Conveniva|Bisognava|Dovevi)\b)", storto, maxsplit=1)
            storto, meglio = (pezzi[0], pezzi[1]) if len(pezzi) == 2 else (storto, "")
        peggiori.append((numero, storto.strip(), meglio.strip()))
    return {"detto": detto.group(1).strip() if detto else "", "titolo": (titolo.group(1).strip() if titolo else ""),
            "migliori": momenti("MIGLIORI", 2), "peggiori": peggiori, "consigli": _righe(testo, "CONSIGLI")[:3]}


async def analizza(dati: dict) -> dict:
    """Le foto della partita -> il resoconto (salvato, con le foto dei momenti scelti). Ci mette circa mezzo minuto."""
    gioco = dati.get("gioco") or dati.get("chiesto") or "un videogioco"
    scelte = scegli(dati["foto"])
    scheda = await conosci_gioco(gioco) if gioco != "un videogioco" else ""
    intro = f"COME FUNZIONA {gioco.upper()} (scheda presa da guide e wiki):\n{scheda[:3500]}\n\n" if scheda else ""
    descrizioni = []
    for i in range(0, len(scelte), PER_GRUPPO):
        gruppo = scelte[i:i + PER_GRUPPO]
        immagine = await asyncio.to_thread(mosaico, gruppo, i + 1)
        messaggi = [{"role": "user", "content": [
            {"type": "text", "text": VISTA.format(nome=config.NOME_UTENTE, gioco=gioco, n=len(gruppo), scheda=intro)},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{immagine}"}}]}]
        try:
            risposta, cervello = await llm.chat(messaggi, visione=True, max_token=900, temperatura=0.2, attesa=40)
            descrizioni += [r.strip() for r in (risposta.content or "").splitlines() if re.match(r"\W*F\d+", r.strip())]
            log.info("Partita: foto %d-%d descritte (%s)", i + 1, i + len(gruppo), cervello)
        except llm.NessunCervello as e:
            log.warning("Partita: foto %d-%d non descritte: %s", i + 1, i + len(gruppo), e)
    # menu, caricamenti e pause non dicono niente della partita
    giocate = [d for d in descrizioni if len(d.split("|")) < 2 or d.split("|")[1].strip().strip("«»\"'").lower() != "menu"]
    if not giocate:
        raise RuntimeError("non sono riuscita a capire le foto della partita (forse erano solo menu o caricamenti)")
    durata = _tempo(dati["foto"][-1][0]) if dati["foto"] else "?"
    extra = ""
    if "league of legends" in gioco.lower():  # qui ci sono anche i dati ufficiali della partita
        ultima = (memoria.partite_lol(1) or [None])[0]
        if ultima and time.time() - ultima["ts"] < 3 * 3600:
            extra = (f"Dati ufficiali: {ultima['campione']}, {ultima['risultato']}, KDA {ultima['kills']}/"
                     f"{ultima['deaths']}/{ultima['assists']}, {ultima['cs']} minion.")
    passo = round(dati["foto"][-1][0] / max(len(scelte), 1)) if dati["foto"] else OGNI
    approfondimenti = await approfondisci_termini(gioco, giocate) if gioco != "un videogioco" else ""
    if approfondimenti:
        extra = (extra + "\n" if extra else "") + f"APPROFONDIMENTI su ciò che si vede nelle foto (dal web):\n{approfondimenti}"
    sistema = ALLENATORE.format(gioco=gioco, nome=config.NOME_UTENTE, passo=max(OGNI, passo), durata=durata,
                                righe="\n".join(giocate), extra=extra, scheda=intro)
    # Gemini per i consigli: conosce meglio i giochi (gli altri a volte inventavano oggetti e regole)
    risposta, _ = await llm.chat([{"role": "user", "content": sistema}], max_token=3500, temperatura=0.3, attesa=60,
                                 preferisci="gemini,gemini2,gemini3")
    resoconto = leggi_resoconto(risposta.content or "")
    # i momenti scelti restano (nella cartella dell'app, per mostrarli); tutte le altre foto si cancellano
    cartella = RESOCONTI / dati["ident"]
    cartella.mkdir(parents=True, exist_ok=True)
    per_numero = {i + 1: f for i, f in enumerate(scelte)}

    def momento(numero: int, *testi) -> dict | None:
        if numero not in per_numero:
            return None
        secondi, origine = per_numero[numero]
        destinazione = cartella / f"F{numero}.jpg"
        shutil.copyfile(origine, destinazione)
        return {"numero": numero, "tempo": _tempo(secondi), "url": f"/media/generati/partite/{dati['ident']}/F{numero}.jpg",
                "testo": testi[0], **({"meglio": testi[1]} if len(testi) > 1 else {})}

    migliori = [m for m in (momento(*x) for x in resoconto["migliori"]) if m]
    peggiori = [m for m in (momento(*x) for x in resoconto["peggiori"]) if m]
    shutil.rmtree(dati["cartella"], ignore_errors=True)
    finale = {"tipo": "partita", "gioco": gioco, "titolo": resoconto["titolo"] or f"La tua partita a {gioco}",
              "durata": durata, "quando": time.time(), "detto": resoconto["detto"], "migliori": migliori,
              "peggiori": peggiori, "consigli": resoconto["consigli"]}
    (cartella / "resoconto.json").write_text(json.dumps(finale, ensure_ascii=False, indent=1), encoding="utf-8")
    memoria.imposta("ultima_partita_analizzata", str(cartella / "resoconto.json"))
    _come_scheda(finale)
    log.info("Partita: resoconto pronto (%s, %d migliori, %d errori)", gioco, len(migliori), len(peggiori))
    return finale


def _come_scheda(r: dict):
    """Anche come «scheda»: così «leggimela» la legge ad alta voce."""
    righe = [f"## Com'è andata\n{r['detto']}", "## I momenti migliori"]
    righe += [f"- Al minuto {m['tempo']}: {m['testo']}" for m in r["migliori"]]
    righe.append("## Da migliorare")
    righe += [f"- Al minuto {m['tempo']}: {m['testo']}. Meglio così: {m.get('meglio', '')}" for m in r["peggiori"]]
    righe.append("## Per la prossima partita")
    righe += [f"- {c}" for c in r["consigli"]]
    memoria.imposta("ultima_scheda", json.dumps({"titolo": r["titolo"], "testo": "\n".join(righe),
                                                 "quando": time.time()}, ensure_ascii=False))


def ultimo_resoconto() -> dict | None:
    percorso = memoria.leggi("ultima_partita_analizzata")
    try:
        return json.loads(Path(percorso).read_text(encoding="utf-8")) if percorso else None
    except (OSError, ValueError):
        return None
