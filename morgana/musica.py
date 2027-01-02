"""Musica e volume, come J.A.R.V.I.S.: Morgana parla direttamente con i controlli multimediali di Windows
(quelli che compaiono premendo i tasti del volume), quindi sa cosa sta suonando e comanda l'app giusta.
Se un'app non li supporta, si usano i tasti multimediali della tastiera.

Funziona con qualsiasi app di musica: play, pausa, stop, avanti, indietro e «che canzone è» passano da Windows, non
dall'app. Un brano preciso («metti Vasco Rossi») si cerca nell'app che l'utente usa quando quella lo permette
(Spotify, i siti di musica), poi tra i file di musica del PC, altrimenti parte su YouTube Music.

Quando qualcuno la chiama, abbassa le altre app (musica, video, giochi): così sente meglio e si fa sentire.
"""
import asyncio
import logging
import os
import re
import time
import webbrowser
from pathlib import Path
from urllib.parse import quote

from . import config, memoria

log = logging.getLogger("morgana.musica")
IN_RIPRODUZIONE = 4  # GlobalSystemMediaTransportControlsSessionPlaybackStatus.PLAYING
NOMI_APP = {"spotify": "Spotify", "chrome": "Chrome", "msedge": "Edge", "opera": "Opera", "firefox": "Firefox",
            "brave": "Brave", "vivaldi": "Vivaldi", "vlc": "VLC", "zunemusic": "Lettore multimediale",
            "music.ui": "Lettore multimediale", "mediaplayer": "Lettore multimediale", "applemusic": "Apple Music",
            "itunes": "iTunes", "deezer": "Deezer", "amazonmusic": "Amazon Music", "tidal": "Tidal",
            "aimp": "AIMP", "foobar": "foobar2000", "musicbee": "MusicBee", "winamp": "Winamp",
            "308046b0af4a39cb": "Firefox"}  # (Firefox si presenta a Windows con questo codice)
BROWSER = ("chrome", "msedge", "firefox", "308046b0af4a39cb", "opera", "brave", "vivaldi", "browser")
# i servizi che si possono aprire già sulla ricerca (il brano poi lo sceglie l'utente); YouTube Music lo fa partire
CERCA_SERVIZIO = {
    "spotify": ("Spotify", "https://open.spotify.com/search/{q}"),
    "deezer": ("Deezer", "https://www.deezer.com/search/{q}"),
    "applemusic": ("Apple Music", "https://music.apple.com/it/search?term={q}"),
    "amazonmusic": ("Amazon Music", "https://music.amazon.it/search/{q}"),
    "soundcloud": ("SoundCloud", "https://soundcloud.com/search?q={q}"),
    "tidal": ("Tidal", "https://listen.tidal.com/search?q={q}"),
}
ESTENSIONI_AUDIO = {".mp3", ".m4a", ".flac", ".wav", ".ogg", ".opus", ".aac", ".wma"}


def _nome_app(ident: str) -> str:
    """Il nome da dire di un'app (dall'identificativo che dà Windows: «Spotify.exe», «Microsoft.ZuneMusic_…!App»…)."""
    basso = (ident or "").lower().replace(" ", "")
    noto = next((v for k, v in NOMI_APP.items() if k in basso), "")
    if noto:
        return noto
    nome = re.split(r"[\\/]", ident or "")[-1].split("!")[0].split("_")[0]
    nome = re.sub(r"\.exe$", "", nome, flags=re.I)
    nome = nome.rsplit(".", 1)[-1] if "." in nome else nome  # «Editore.NomeApp» → «NomeApp»
    return nome or "un'app"


def _compatto(nome: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (nome or "").lower())


def _e_browser(ident: str) -> bool:
    return any(b in (ident or "").lower() for b in BROWSER)


def app_preferita() -> str:
    """L'app con cui l'utente ascolta la musica: quella scelta (MUSICA_APP o detta a Morgana), se no l'ultima che
    Morgana ha sentito suonare."""
    nome = memoria.leggi("app_musica", "") or ""
    if not memoria.leggi("musica_qualsiasi_app", ""):
        if _compatto(nome) == "simpmusic":
            # SimpMusic non è più l'app di base: si ricomincia da quella che l'utente usa davvero
            memoria.imposta("app_musica", "")
            nome = ""
        memoria.imposta("musica_qualsiasi_app", "1")
    return nome or config.MUSICA_APP


def ricorda_app(nome: str):
    """«Per la musica uso Spotify»: da ora la musica parte lì."""
    memoria.imposta("app_musica", (nome or "").strip())
    memoria.imposta("musica_qualsiasi_app", "1")


def _impara(sessione):
    """L'app che sta suonando (non un sito nel browser) diventa quella con cui far partire la musica la prossima volta."""
    try:
        ident = sessione.source_app_user_model_id or ""
        if ident and not _e_browser(ident) and sessione.get_playback_info().playback_status == IN_RIPRODUZIONE:
            nome = _nome_app(ident)
            if nome != "un'app" and nome != (memoria.leggi("app_musica", "") or ""):
                ricorda_app(nome)
                log.info("App della musica imparata: %s", nome)
    except Exception as e:  # noqa: BLE001
        log.debug("App della musica non imparata: %s", e)


async def _sessione(solo_attive: bool = False):
    """La sessione che sta suonando; altrimenti quella che Windows considera attuale."""
    try:
        from winsdk.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Gestore

        gestore = await Gestore.request_async()
        sessioni = list(gestore.get_sessions())
    except Exception as e:
        log.warning("Controlli multimediali di Windows non disponibili: %s", e)
        return None
    suonano = [s for s in sessioni if s.get_playback_info().playback_status == IN_RIPRODUZIONE]
    if suonano or solo_attive:
        return suonano[0] if suonano else None
    return gestore.get_current_session() or (sessioni[0] if sessioni else None)


async def cosa_suona() -> dict | None:
    s = await _sessione()
    if not s:
        return None
    try:
        info = await s.try_get_media_properties_async()
        titolo, artista = info.title or "", info.artist or ""
    except Exception:
        titolo, artista = "", ""
    _impara(s)
    return {"app": _nome_app(s.source_app_user_model_id), "titolo": titolo, "artista": artista,
            "suona": s.get_playback_info().playback_status == IN_RIPRODUZIONE}


def descrivi(brano: dict | None) -> str:
    if not brano or not brano["titolo"]:
        return ""
    return f"«{brano['titolo']}»" + (f" di {brano['artista']}" if brano["artista"] else "")


def _tasto(azione: str):
    import pyautogui

    pyautogui.press({"play": "playpause", "pausa": "playpause", "play_pausa": "playpause", "avanti": "nexttrack",
                     "indietro": "prevtrack", "stop": "stop"}[azione])


async def comando(azione: str) -> str:
    """play, pausa, stop, avanti, indietro: sull'app che suona (o l'ultima usata), qualunque sia. Risponde in stile
    Jarvis."""
    s = await _sessione()
    prima = await cosa_suona() if azione in ("avanti", "indietro", "play") else None
    fatto = False
    if s:
        metodi = {"play": s.try_play_async, "pausa": s.try_pause_async, "avanti": s.try_skip_next_async,
                  "indietro": s.try_skip_previous_async, "play_pausa": s.try_toggle_play_pause_async,
                  "stop": s.try_stop_async}
        try:
            fatto = await metodi[azione]()
            if azione == "stop" and not fatto:  # tante app non hanno lo «stop»: la pausa ferma lo stesso
                fatto = await s.try_pause_async()
        except Exception as e:
            log.info("Comando %s non accettato dall'app: %s", azione, e)
    if not fatto:  # app che non parla con Windows: i tasti multimediali di solito funzionano lo stesso
        await asyncio.to_thread(_tasto, azione)
    if azione == "pausa":
        return "In pausa."
    if azione == "stop":
        return "Musica fermata."
    brano = prima
    for _ in range(12):  # appena l'app cambia brano (o parte) lo dice, senza aspettare più del necessario
        await asyncio.sleep(0.15)
        brano = await cosa_suona()
        if brano and (brano["titolo"] != (prima or {}).get("titolo") if azione != "play" else brano["suona"]):
            break
    from . import frasi

    nome = descrivi(brano)
    if nome:
        return frasi.frase("aperto", nome=nome)
    return frasi.frase({"avanti": "musica_avanti", "indietro": "musica_indietro"}.get(azione, "musica"))


def _installata(nome: str) -> bool:
    from . import computer

    try:
        return computer.trova_app(nome, preciso=True) is not None
    except Exception:  # noqa: BLE001
        return False


def _servizio(nome: str) -> tuple[str, str] | None:
    chiave = _compatto(nome)
    return next((v for k, v in CERCA_SERVIZIO.items() if k in chiave), None)


async def metti_musica(app: str = "") -> str:
    """«Metti un po' di musica»: riprende quella in pausa; se non c'è niente, apre l'app dell'utente e la fa partire.
    `app`: un'app detta adesso («metti la musica su Spotify»), che da ora diventa quella di base."""
    if app.strip():
        ricorda_app(app)
    elif await _sessione():
        return await comando("play")
    app = app.strip() or app_preferita()
    if not app:
        await asyncio.to_thread(_tasto, "play")  # magari un'app ferma che Windows non mostra
        await asyncio.sleep(1.5)
        if await _sessione(solo_attive=True):
            return await comando("play")
        if ultima := memoria.leggi("ultima_musica", ""):
            return await suona(ultima)
        return ("Cosa ti metto? Dimmi un cantante, una canzone o un genere (e se usi un'app per la musica, dimmi "
                "quale).")
    from . import computer

    esito = await asyncio.to_thread(computer.apri_app, app)
    if esito.startswith(("NON FATTO", "Non ho trovato")):
        servizio = _servizio(app)
        if servizio or "youtube" in _compatto(app):  # un servizio senza app sul PC: il suo sito
            nome = servizio[0] if servizio else "YouTube Music"
            if ultima := memoria.leggi("ultima_musica", ""):
                return await suona(ultima, app)
            webbrowser.open(servizio[1].split("search")[0] if servizio else "https://music.youtube.com/")
            return f"Ho aperto {nome}: scegli cosa ascoltare, poi pausa, avanti e volume li comando io."
        return esito
    for _ in range(16):  # l'app si apre e si presenta a Windows
        await asyncio.sleep(0.5)
        if await _sessione():
            break
    return await comando("play")


_VUOTE_BRANO = {"la", "il", "lo", "le", "gli", "i", "di", "dei", "delle", "del", "della", "un", "una", "uno", "po",
                "canzone", "canzoni", "brano", "brani", "musica", "album", "playlist", "pezzo", "pezzi", "qualcosa",
                "metti", "mettimi", "suona", "fammi", "sentire", "e", "the", "by", "feat", "ft", "mp3"}


def _parole_brano(testo: str) -> list[str]:
    return [p for p in re.findall(r"[a-z0-9àèéìòù]+", (testo or "").lower()) if p not in _VUOTE_BRANO and len(p) >= 2]


def _cartelle_musica() -> list[Path]:
    casa = Path.home()
    cartelle = [casa / "Music", casa / "Musica", casa / "OneDrive" / "Music", casa / "OneDrive" / "Musica"]
    altra = os.environ.get("MUSICA_CARTELLA") or config.env("MUSICA_CARTELLA")
    if altra:
        cartelle.insert(0, Path(altra))
    return [c for c in cartelle if c.is_dir()]


def _file_musica(cosa: str, limite: int = 20000, secondi: float = 3.0) -> Path | None:
    """Un file di musica del PC che ha nel nome (o nelle cartelle: artista, album) tutte le parole chieste."""
    parole = _parole_brano(cosa)
    if not parole:
        return None
    fine, visti, trovati = time.time() + secondi, 0, []
    for cartella in _cartelle_musica():
        for radice, _, file in os.walk(cartella):
            for f in file:
                visti += 1
                if visti > limite or time.time() > fine:
                    break
                p = Path(radice, f)
                if p.suffix.lower() not in ESTENSIONI_AUDIO:
                    continue
                dove = " ".join(_parole_brano(str(p.relative_to(cartella).with_suffix(""))))
                if all(re.search(rf"\b{re.escape(w)}", dove) for w in parole):
                    trovati.append(p)
            if visti > limite or time.time() > fine:
                break
    if not trovati:
        return None
    # prima quello che ha le parole nel nome del file (la canzone), poi il nome più corto (non le versioni "live")
    nel_nome = [p for p in trovati if all(w in " ".join(_parole_brano(p.stem)) for w in parole)]
    return min(nel_nome or trovati, key=lambda p: (len(p.stem), str(p)))


async def cerca_video(testo: str) -> str | None:
    """Il primo video di una ricerca su YouTube («il video di Geopop sui buchi neri»)."""
    try:
        async with httpx.AsyncClient(timeout=8, follow_redirects=True,
                                     headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "it-IT,it"}) as c:
            pagina = (await c.get("https://www.youtube.com/results", params={"search_query": testo})).text
        primo = (re.search(r'"videoRenderer":\{"videoId":"([\w-]{11})"', pagina)
                 or re.search(r'"videoId":"([\w-]{11})"', pagina))
        return primo.group(1) if primo else None
    except Exception as e:
        log.info("Ricerca su YouTube non riuscita: %s", e)
        return None


async def suona(cosa: str, app: str = "") -> str:
    """Un brano, un cantante, un album o un genere preciso («metti Vasco Rossi», «metti del jazz su Spotify»), con
    qualunque app: nel servizio che l'utente usa se lo permette, se no tra i file di musica del PC, se no su YouTube
    Music (che lo fa partire subito)."""
    cosa = re.sub(r"\s+", " ", cosa or "").strip(" .,!?«»\"'")
    if not cosa:
        return await metti_musica(app)
    memoria.imposta("ultima_musica", cosa)
    chiesta = (app or "").strip()
    if chiesta:
        ricorda_app(chiesta)
    scelta = chiesta
    if not scelta:
        s = await _sessione()
        ident = s.source_app_user_model_id if s else ""
        scelta = _nome_app(ident) if ident and not _e_browser(ident) else app_preferita()
    chiave = _compatto(scelta)
    if await _sessione(solo_attive=True):  # quella che suona adesso si ferma: non due musiche insieme
        await comando("pausa")
    servizio = _servizio(scelta)
    if servizio:
        nome, indirizzo = servizio
        if nome == "Spotify" and await asyncio.to_thread(_installata, "spotify"):
            os.startfile("spotify:search:" + quote(cosa))
        else:
            webbrowser.open(indirizzo.format(q=quote(cosa)))
        return (f"Ho cercato «{cosa}» su {nome}: tocca il risultato che vuoi e parte ({nome} non lascia far partire "
                "un brano chiesto da fuori). Poi pausa, avanti e volume li comando io.")
    perche = (f" ({chiesta} non lascia cercare un brano da fuori)" if chiesta and "youtube" not in chiave else "")
    if "youtube" not in chiave:
        file = await asyncio.to_thread(_file_musica, cosa)
        if file:
            os.startfile(str(file))  # con il programma che l'utente usa per aprire la musica
            log.info("Musica dal PC: %s", file.name)
            return f"Metto «{file.stem}», dalla tua musica sul PC{perche}."
    ident = await cerca_video(cosa)
    solo_youtube = chiave.startswith("youtube") and "music" not in chiave
    sito = "YouTube" if solo_youtube else "YouTube Music"
    if ident:
        webbrowser.open(f"https://www.youtube.com/watch?v={ident}" if solo_youtube
                        else f"https://music.youtube.com/watch?v={ident}")
    else:
        webbrowser.open(f"https://music.youtube.com/search?q={quote(cosa)}")
        return f"Ho cercato «{cosa}» su YouTube Music: scegli tu quale far partire."
    log.info("Musica su %s: %s", sito, cosa)
    return f"Metto «{cosa}» su {sito}{perche}."


# --- Volume ------------------------------------------------------------------------------
def _com():
    """Le funzioni audio di Windows vanno "preparate" in ogni thread che le usa."""
    try:
        import comtypes

        comtypes.CoInitialize()
    except OSError:
        pass  # già pronto


def _volume_generale():
    from pycaw.pycaw import AudioUtilities

    _com()
    altoparlanti = AudioUtilities.GetSpeakers()
    if hasattr(altoparlanti, "EndpointVolume"):
        return altoparlanti.EndpointVolume
    from ctypes import POINTER, cast

    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import IAudioEndpointVolume

    return cast(altoparlanti.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None), POINTER(IAudioEndpointVolume))


def volume(azione: str, percento: float | None = None) -> str:
    """su, giu (di 10 punti), imposta (a un valore), muto, voce (riattiva)."""
    v = _volume_generale()
    attuale = v.GetMasterVolumeLevelScalar()
    if azione == "muto":
        v.SetMute(1, None)
        return "Audio disattivato."
    if azione == "voce":
        v.SetMute(0, None)
        return f"Audio riattivato, al {round(attuale * 100)} per cento."
    nuovo = {"su": attuale + 0.10, "giu": attuale - 0.10}.get(azione, (percento or 50) / 100)
    nuovo = min(1.0, max(0.0, nuovo))
    v.SetMute(0, None)
    v.SetMasterVolumeLevelScalar(nuovo, None)
    return f"Volume al {round(nuovo * 100)} per cento."


# --- «Abbassa la musica quando mi parli» --------------------------------------------------------
ESCLUSI = {"msedgewebview2.exe"}  # la voce di Morgana (la sua finestra) non si abbassa
_abbassati: dict[int, float] = {}
_abbassato_da = 0.0


def abbassa_altri(quota: float = 0.25):
    """Abbassa le app che stanno suonando a un quarto del loro volume (si ricorda quello di prima)."""
    global _abbassato_da
    try:
        from pycaw.pycaw import AudioUtilities

        _com()
        for s in AudioUtilities.GetAllSessions():
            if not s.Process or s.Process.name().lower() in ESCLUSI or s.State != 1:  # 1 = sta suonando
                continue
            vol = s.SimpleAudioVolume
            if s.ProcessId not in _abbassati:
                _abbassati[s.ProcessId] = vol.GetMasterVolume()
            vol.SetMasterVolume(_abbassati[s.ProcessId] * quota, None)
        if _abbassati and not _abbassato_da:
            _abbassato_da = time.time()
            log.info("Musica abbassata mentre ti ascolto")
    except Exception as e:
        log.warning("Non riesco ad abbassare le altre app: %s", e)


def ripristina():
    global _abbassato_da
    if not _abbassati:
        return
    try:
        from pycaw.pycaw import AudioUtilities

        _com()
        for s in AudioUtilities.GetAllSessions():
            if s.ProcessId in _abbassati:
                s.SimpleAudioVolume.SetMasterVolume(_abbassati[s.ProcessId], None)
    except Exception as e:
        log.warning("Non riesco a rialzare le altre app: %s", e)
    _abbassati.clear()
    _abbassato_da = 0.0


def abbassata() -> bool:
    return bool(_abbassati)
