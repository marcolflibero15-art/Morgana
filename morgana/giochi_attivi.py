"""Modalità gioco: mentre l'utente gioca, Morgana lascia la scheda video al gioco.

- Durante una partita niente lavori pesanti sulla scheda video (immagini, modelli 3D, video); se uno è già in
  corso si interrompe subito (i modelli tornano nella RAM) e si rifà dopo.
- Con la partita di un gioco vero (Steam, Epic, League of Legends) anche la voce del PC si spegne: Morgana parla con la
  sua voce originale di Google e la riaccende a gioco chiuso (vedi _voce_e_partita).
- Tra una partita e l'altra Morgana riprende da sola e avvisa con il risultato.
  · League of Legends: la partita è in corso quando il gioco risponde sul PC (127.0.0.1:2999); nel client si riprende.
  · Gli altri giochi (Dead by Daylight...): la partita la si riconosce dalla scheda video. Se il gioco è davanti ma la
    scheda lavora poco da 45 secondi (menu, lobby, attesa) e Morgana non sta lavorando, si riprende. Alla partita
    dopo, se un lavoro di Morgana è ancora in corso, il gioco la riempie e si ferma di nuovo.
  · Un gioco non davanti (Alt+Tab, chiuso): si riprende.
- Le richieste fatte durante la partita non bloccano la chiacchierata: Morgana risponde «la preparo tra una partita e
  l'altra», la fa dopo e la mostra con un avviso.
"""
import asyncio
import ctypes
import logging
import os
import time
from ctypes import wintypes
from pathlib import Path

import httpx
import psutil

from . import config

log = logging.getLogger("morgana.giochi")
# % di uso della scheda video sotto cui il gioco è «in menu». Bassa apposta: Dead by Daylight (FPS limitati) sta al
# 35-40% anche in partita (misurato), quindi per lui valgono «sono in lobby» / «comincia la partita»
SCHEDA_TRANQUILLA = 20
SECONDI_TRANQUILLI = 60
STRUMENTI_PESANTI = {"crea_immagine": "l'immagine", "crea_video": "il video", "crea_modello_3d": "il modello 3D"}
stato = {"pausa": False, "gioco": "", "tranquilla_dal": 0.0, "da_fare": 0, "libera_fino": 0.0, "ferma": False}
lavori_in_corso = 0          # lavori di Morgana sulla scheda video adesso (li conta creativita)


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


def gioco_davanti() -> tuple[str, str]:
    """(nome del gioco, programma) se davanti c'è un gioco, ("", "") se no."""
    try:
        hwnd, _, percorso, titolo = _finestra_davanti()
        return nome_gioco(percorso, titolo, hwnd), Path(percorso).name.lower() if percorso else ""
    except Exception:  # noqa: BLE001
        return "", ""


def gioco_aperto() -> tuple[str, str]:
    """Un gioco aperto anche se non è davanti (Alt+Tab su Discord a metà partita): occupa la scheda video lo stesso.
    Un modello 3D è partito con Dead by Daylight aperto dietro Discord ed è andato lentissimo."""
    gioco = gioco_davanti()
    if gioco[0]:
        return gioco
    cartelle = _cartelle_giochi()
    for p in psutil.process_iter(["exe"]):
        percorso = (p.info.get("exe") or "").lower()
        if not percorso or Path(percorso).name in NON_GIOCHI:  # es. OBS, installato da Steam ma non è un gioco
            continue
        if "riot games" in percorso and percorso.endswith("league of legends.exe"):
            return "League of Legends", "league of legends.exe"
        for cartella, nome in cartelle:
            if percorso.startswith(cartella):
                return nome, Path(percorso).name
    return "", ""


_cartelle = {"quando": 0.0, "elenco": []}


def _cartelle_giochi() -> list[tuple[str, str]]:
    """Le cartelle dei giochi di Steam ed Epic, rilette ogni 5 minuti (leggerle per ogni programma costava 1 s)."""
    if time.time() - _cartelle["quando"] > 300:
        import os

        from . import computer

        try:
            _cartelle["elenco"] = [(g["Cartella"].lower().rstrip("\\/") + os.sep, g["Name"]) for g in computer.giochi()
                                   if g.get("Cartella")]
        except Exception:  # noqa: BLE001
            pass
        _cartelle["quando"] = time.time()
    return _cartelle["elenco"]


def _uso_scheda() -> float:
    from . import sistema

    try:
        return float(sistema.stato(completo=False)["gpu"][0]["uso"])
    except Exception:  # noqa: BLE001
        return 0.0


def sono_in_lobby(minuti: int = 10) -> str:
    """«Morgana, sono in lobby»: tra una partita e l'altra può lavorare (al massimo `minuti`, poi torna in pausa)."""
    stato["libera_fino"], stato["ferma"] = time.time() + minuti * 60, False
    da_fare = stato["da_fare"]
    return (f"Ok, approfitto della pausa: {'mi metto al lavoro su quello che mi avevi chiesto' if da_fare else 'la scheda video è mia per un po'}. "
            "Quando comincia la partita dimmi «comincia la partita» e mi fermo subito.")


def comincia_la_partita() -> str:
    """«Morgana, comincia la partita»: si ferma subito (anche a metà lavoro) finché il gioco è davanti."""
    stato["libera_fino"], stato["ferma"] = 0.0, True
    return "Ok, mi fermo e lascio la scheda video al gioco. Buona partita!"


async def _in_partita() -> tuple[bool, str]:
    gioco, programma = await asyncio.to_thread(gioco_aperto)  # in un filo a parte: Morgana non si ferma intanto
    if not gioco:
        stato["tranquilla_dal"], stato["ferma"], stato["lobby"] = 0.0, False, False  # gioco chiuso: regole normali
        return False, ""
    if stato["ferma"]:
        return True, gioco
    if time.time() < stato["libera_fino"]:
        return False, gioco
    if gioco == "League of Legends":
        if programma.startswith("leagueclient"):
            return False, gioco  # il client (lobby, scelta dei campioni): si può lavorare
        from . import lol

        return (await lol.leggi_partita()) is not None, gioco
    # gli altri giochi: dalla scheda video. Se è stata lei a capire che sei in menu (scheda tranquilla) e sta lavorando,
    # l'uso della scheda è il suo: continua. In tutti gli altri casi il gioco ha la precedenza (anche a lavoro iniziato)
    if lavori_in_corso and stato.get("lobby"):
        return False, gioco
    if not lavori_in_corso and _uso_scheda() < SCHEDA_TRANQUILLA:
        stato["tranquilla_dal"] = stato["tranquilla_dal"] or time.time()
        if time.time() - stato["tranquilla_dal"] >= SECONDI_TRANQUILLI:
            stato["lobby"] = True
            return False, gioco
        return True, gioco  # appena tranquilla: aspettiamo i 60 secondi (un caricamento dura poco)
    stato["tranquilla_dal"], stato["lobby"] = 0.0, False
    return True, gioco


def in_pausa() -> bool:
    return stato["pausa"]


class Lavoro:
    """«async with giochi_attivi.Lavoro():» intorno a un lavoro sulla scheda video: finché c'è, l'uso della scheda è
    di Morgana e non si scambia per una partita."""

    async def __aenter__(self):
        global lavori_in_corso
        lavori_in_corso += 1

    async def __aexit__(self, *_):
        global lavori_in_corso
        lavori_in_corso = max(0, lavori_in_corso - 1)


async def _avvisa_scheda(pausa: bool):
    """Il programma della scheda video interrompe il lavoro in corso (e non ne comincia altri) finché c'è la partita."""
    try:
        async with httpx.AsyncClient(timeout=5) as c:
            await c.post(f"http://127.0.0.1:{config.VOCE_LOCALE_PORTA}/pausa", json={"attiva": pausa})
    except Exception:  # noqa: BLE001
        pass  # spento: niente da interrompere


async def ciclo():
    """Ogni 5 secondi: c'è una partita? (Lo avvia main all'accensione.)"""
    giri = 0
    while True:
        giri += 1
        try:
            await aggiorna(ripeti=giri % 6 == 0)
        except Exception as e:  # noqa: BLE001
            log.warning("Modalità gioco: %s", e)
        await asyncio.sleep(5)


def gioco_installato(nome: str) -> bool:
    """Un gioco vero (di Steam, di Epic o League of Legends), non un programma qualsiasi a schermo intero."""
    return bool(nome) and (nome == "League of Legends" or any(n == nome for _, n in _cartelle_giochi()))


# La voce del PC si spegne con la partita e si riaccende solo a gioco chiuso da un po' (tra una partita e l'altra
# resta spenta: riaccenderla e rispegnerla ogni volta costerebbe di più), oppure dopo tanto tempo senza partite con il
# gioco lasciato aperto.
VOCE_DOPO_CHIUSO = 90          # secondi a gioco chiuso
VOCE_DOPO_SENZA_PARTITA = 600  # secondi senza partita, con il gioco ancora aperto


async def _voce_e_partita(pausa: bool, gioco: str):
    from . import voce

    adesso = time.time()
    if gioco:
        stato["chiuso_dal"] = 0.0
    else:
        stato["chiuso_dal"] = stato.get("chiuso_dal") or adesso
    if pausa:
        stato["fuori_partita_dal"] = 0.0
        if not voce.voce_al_gioco() and gioco_installato(gioco):
            await voce.lascia_la_voce_al_gioco(gioco)
        return
    stato["fuori_partita_dal"] = stato.get("fuori_partita_dal") or adesso
    if voce.voce_al_gioco() and (
            (stato["chiuso_dal"] and adesso - stato["chiuso_dal"] >= VOCE_DOPO_CHIUSO)
            or adesso - stato["fuori_partita_dal"] >= VOCE_DOPO_SENZA_PARTITA):
        await voce.riprendi_la_voce_dopo_il_gioco()


def _segna_partita(gioco: str):
    """Quante volte e per quanto ci hai giocato (libreria_giochi.py); quando un gioco si apre o si chiude partono anche
    le scene legate a lui (scene.py)."""
    from . import funzioni, libreria_giochi, pacchetti, scene

    if pacchetti.manca("giochi"):  # senza la libreria si tiene solo il nome: alle scene «quando apro un gioco» basta
        nome, prima = gioco, stato.get("in_corso", "")
        cosa = "" if nome == prima else "aperto" if nome else "chiuso"
        stato["in_corso"] = nome
    else:
        nome = gioco if gioco and not libreria_giochi.NON_GIOCHI.search(gioco) else ""
        prima = libreria_giochi.in_corso()[0]
        cosa = libreria_giochi.segna(nome)
    if cosa:
        if cosa == "aperto":  # gioca: se la parte dei giochi dormiva ancora, è il momento di svegliarla
            funzioni.segnale("giochi")
        asyncio.get_running_loop().create_task(scene.al_gioco(cosa, nome or prima))


async def aggiorna(ripeti: bool = False):
    """Un controllo: lo fa il ciclo ogni 5 secondi, e subito dopo «comincia la partita» / «sono in lobby»."""
    pausa, gioco = await _in_partita()
    try:
        _segna_partita(gioco)
    except Exception as e:  # noqa: BLE001
        log.warning("Modalità gioco, partite contate: %s", e)
    if pausa and stato["pausa"] and ripeti:
        await _avvisa_scheda(True)  # il programma della scheda video potrebbe essere ripartito nel frattempo
    if pausa != stato["pausa"]:
        stato["pausa"], stato["gioco"] = pausa, gioco
        log.info("Modalità gioco: %s", f"partita a {gioco}, la scheda video è tutta sua" if pausa else
                 "tra una partita e l'altra (o gioco chiuso): la scheda video torna a Morgana")
        await _avvisa_scheda(pausa)
    try:
        await _voce_e_partita(pausa, gioco)
    except Exception as e:  # noqa: BLE001
        log.warning("Modalità gioco, voce del PC: %s", e)


async def aspetta_turno():
    while stato["pausa"]:
        await asyncio.sleep(5)


# I lavori lunghi (3D, video: minuti) vanno in sottofondo: Morgana risponde subito e resta libera di
# ascoltare.
# Uno alla volta, così non si contendono la scheda video.
LUNGHI = {"crea_video": "qualche minuto", "crea_modello_3d": "2-3 minuti"}
_fila: asyncio.Lock | None = None
_messi_in_fila: dict[str, float] = {}  # strumento -> quando è stato messo in fila l'ultima volta
in_corso: dict[str, float] = {}  # «il modello 3D» -> quando è cominciato (la striscia «in diretta» sotto la sfera)
DOPPIONE_SECONDI = 180
# La voce di Morgana NON si toglie mai per questi lavori:
# il 3D e i video salgono sulla scheda video un pezzo alla volta e ci stanno accanto, la musica usa la modalità leggera.


def solo_testa(nome: str, argomenti: dict) -> bool:
    """Un modello a componenti si progetta e basta: la scheda video non serve, quindi va avanti anche durante una partita."""
    return nome == "crea_modello_3d" and argomenti.get("modo") == "pezzi"


async def _finito_di_parlare(massimo: float = 25):
    """Si comincia dopo che Morgana ha detto «ci metto qualche minuto», così la frase esce subito e fluida."""
    from .orecchio import orecchio

    await asyncio.sleep(2)
    fine = time.time() + massimo
    while time.time() < min(orecchio.parla_fino, fine):
        await asyncio.sleep(0.5)


def rimanda(nome: str, argomenti: dict, ctx, motivo: str = "gioco") -> str:
    """Il lavoro si fa in sottofondo (dopo la partita, se l'utente gioca) e il risultato arriva con un avviso."""
    from . import avvisi, strumenti

    global _fila
    cosa = STRUMENTI_PESANTI.get(nome, "il lavoro")
    # doppioni: «No Morgana, aspetto» detto subito dopo ha messo in fila un secondo video uguale
    if time.time() - _messi_in_fila.get(nome, 0) < DOPPIONE_SECONDI:
        log.info("%s già in fila da poco: niente doppione", cosa)
        return (f"GIÀ IN CORSO: stai già preparando {cosa} che ti ha chiesto poco fa, non ne cominci un altro uguale. "
                f"Diglielo in una frase breve (se ne voleva davvero un secondo, può chiederlo tra qualche minuto).")
    _messi_in_fila[nome] = time.time()
    stato["da_fare"] += 1
    _fila = _fila or asyncio.Lock()
    quando = "mentre giocavi" if motivo == "gioco" else ""

    async def dopo():
        try:
            if motivo != "gioco":
                await _finito_di_parlare()
            async with _fila:
                for _ in range(5):  # se una partita lo interrompe, si riprova tra una partita e l'altra
                    if not solo_testa(nome, argomenti):
                        await aspetta_turno()
                    nuovo = strumenti.Contesto(ctx.canale, ctx.parlante, ctx.livello)
                    nuovo.richiesta, nuovo.da_rimandato = ctx.richiesta, True  # se si ferma, ci pensa questo giro
                    in_corso[cosa] = time.time()
                    try:
                        esito = await strumenti.esegui(nome, argomenti, nuovo)
                    finally:
                        in_corso.pop(cosa, None)
                    if "PAUSA_GIOCO" in str(esito):
                        await asyncio.sleep(10)
                        continue
                    if nuovo.ui:  # se l'utente non è al PC lo sa anche dal telefono
                        # i pulsanti per continuare (es. «Aggiungi il piedistallo» dopo una statuina)
                        seguiti = [{"etichetta": s, "comando": s} for s in strumenti.SUGGERIMENTI.get(
                            f"{nome} a pezzi" if solo_testa(nome, argomenti) else nome, [])[:3]]
                        await avvisi.notifica(getattr(nuovo, "annuncio", "")
                                              or f"Ecco {cosa} che mi avevi chiesto{' ' + quando if quando else ''}.",
                                              categoria="suggerimento", ui=nuovo.ui, telefono="importante",
                                              azioni=seguiti or None)
                    else:
                        await avvisi.notifica(f"Non sono riuscita a fare {cosa}: {str(esito)[:200]}",
                                              categoria="suggerimento", telefono="importante")
                    return
        except Exception as e:  # noqa: BLE001
            log.exception("Lavoro in sottofondo non riuscito")
            await avvisi.notifica(f"Non sono riuscita a fare {cosa}: {e}", categoria="suggerimento")
        finally:
            stato["da_fare"] -= 1
            _messi_in_fila.pop(nome, None)

    asyncio.get_running_loop().create_task(dopo())
    if motivo == "gioco":
        log.info("Modalità gioco: %s rimandato a dopo la partita", cosa)
        return (f"RIMANDATO: L'utente sta giocando ({stato['gioco'] or 'una partita'}), quindi {cosa} lo prepari tra una "
                f"partita e l'altra e lo mostri con un avviso. Diglielo in una frase breve.")
    log.info("%s in sottofondo", cosa)
    in_fila = " (prima finisco quello che sto già facendo)" if _fila.locked() else ""
    return (f"IN CORSO: stai preparando {cosa} in sottofondo{in_fila}, ci vuole "
            f"{'2-5 minuti' if solo_testa(nome, argomenti) else LUNGHI.get(nome, 'qualche minuto')}. "
            f"Intanto l'utente può chiederti altro e tu gli rispondi a voce come sempre; quando è pronto glielo mostri "
            f"con un avviso. Diglielo in una frase breve e naturale.")
