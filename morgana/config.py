"""Configurazione di Morgana: legge il file impostazioni.txt e prepara le cartelle di lavoro."""
import os
import shutil
from pathlib import Path

from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent.parent
# Le chiavi (impostazioni.txt) e la memoria (la cartella «dati»: database, registri, codici) stanno FUORI da OneDrive,
# in AppData\Local\Morgana.
# Nella cartella di Morgana restano due collegamenti con gli stessi nomi, per
# aprirli con un doppio clic. Le installazioni di prima (e le copie usate nelle prove) hanno ancora «dati» e
# impostazioni.txt nella cartella di Morgana: finché ci sono, si usano quelli.
PRIVATI = Path(os.environ.get("LOCALAPPDATA") or BASE) / "Morgana"
FILE_IMPOSTAZIONI = BASE / "impostazioni.txt" if (BASE / "impostazioni.txt").is_file() else PRIVATI / "impostazioni.txt"
if not FILE_IMPOSTAZIONI.exists():  # alla prima accensione crea il file con le impostazioni di base
    FILE_IMPOSTAZIONI.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(Path(__file__).with_name("impostazioni_modello.txt"), FILE_IMPOSTAZIONI)
load_dotenv(FILE_IMPOSTAZIONI, override=True)


def env(nome: str, predefinito: str = "") -> str:
    return (os.getenv(nome) or predefinito).strip()


def env_si(nome: str, predefinito: bool = False) -> bool:
    valore = env(nome, "si" if predefinito else "no").lower()
    return valore in ("si", "sì", "yes", "true", "1", "on")


# --- Cartelle ---------------------------------------------------------------
DATI = BASE / "dati" if (BASE / "dati").is_dir() else PRIVATI / "dati"  # vedi sopra: fuori da OneDrive
GENERATI = DATI / "generati"      # immagini, video, modelli 3D, audio creati da Morgana
CARICATI = DATI / "caricati"      # file che l'utente manda a Morgana
MODELLI = DATI / "modelli"        # modelli scaricati (es. riconoscimento voce)
WEB = BASE / "web"                # interfaccia grafica


def _desktop() -> Path:
    try:
        import ctypes

        percorso = ctypes.create_unicode_buffer(260)
        ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, percorso)  # cartella Desktop (anche su OneDrive)
        return Path(percorso.value)
    except Exception:
        return Path.home() / "Desktop"


# codice e app scritti da Morgana: per scelta dell'utente in una cartella sul Desktop
PROGETTI = Path(env("CARTELLA_PROGETTI") or _desktop() / "Progetti Morgana")
OLOGRAMMI = PROGETTI / "ologrammi"  # i progetti 3D dell'utente (.glb, .stl, .obj): l'ologramma li mostra insieme ai creati
# I modelli grandi stanno fuori da OneDrive, così non vengono sincronizzati nel cloud
MODELLI_LOCALI = Path(os.environ.get("LOCALAPPDATA") or DATI) / "Morgana" / "modelli"
for _cartella in (DATI, GENERATI, GENERATI / "audio", CARICATI, MODELLI, PROGETTI, OLOGRAMMI, MODELLI_LOCALI):
    _cartella.mkdir(parents=True, exist_ok=True)


def _collegamenti():
    """Nella cartella di Morgana, i collegamenti «impostazioni.txt» e «dati» verso dove stanno davvero (fuori da
    OneDrive): la GUIDA dice «apri impostazioni.txt» e così funziona ancora con un doppio clic."""
    if DATI.parent == BASE or os.name != "nt":
        return
    import subprocess

    for nome, bersaglio in (("impostazioni.txt.lnk", FILE_IMPOSTAZIONI), ("dati.lnk", DATI)):
        collegamento = BASE / nome
        if collegamento.exists():
            continue
        comando = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:MORGANA_LNK);"
                   "$s.TargetPath=$env:MORGANA_BERSAGLIO;$s.Description='Morgana: fuori da OneDrive';$s.Save()")
        try:
            subprocess.run(["powershell", "-NoProfile", "-Command", comando], timeout=30, capture_output=True,
                           env={**os.environ, "MORGANA_LNK": str(collegamento), "MORGANA_BERSAGLIO": str(bersaglio)},
                           creationflags=0x08000000)  # senza finestra
        except (OSError, subprocess.SubprocessError):
            pass


_collegamenti()

# --- Personalizzazione ------------------------------------------------------
NOME_UTENTE = env("NOME_UTENTE", "amico")
# chi l'ha creata
CREATORE = env("CREATORE", "un ragazzo italiano")
CITTA_METEO = env("CITTA_METEO", "Roma")
MUSICA_APP = env("MUSICA_APP", "")  # l'app con cui far partire la musica (Morgana la impara anche da sola)
PAESE_NOTIZIE = env("PAESE_NOTIZIE", "mondo")
LINGUA = env("LINGUA", "it")
PORTA = int(env("PORTA", "8000"))
APRI_FINESTRA = env_si("APRI_FINESTRA", True)

# Voce di Morgana: "edge" (Microsoft, gratis senza limiti) oppure "gemini" (Google, molto naturale ma solo
# una ventina di frasi al giorno gratis, poi passa da sola a Microsoft). Si sceglie dall'app, pannello Voci.
VOCE_MOTORE = env("VOCE_MOTORE", "edge")
VOCE_GEMINI = env("VOCE_GEMINI", "Achernar")
VOCE_GEMINI_MODELLI = env("VOCE_GEMINI_MODELLI", "gemini-3.1-flash-tts-preview,gemini-2.5-flash-preview-tts")
VOCE_STILE = env("VOCE_STILE", "Leggi in italiano con voce femminile dolce, calma e premurosa, come un'amica affettuosa:")
VOCE_TTS = env("VOCE_TTS", "fr-FR-VivienneMultilingualNeural")  # voce Microsoft (multilingue: parla anche italiano)
# Voce locale "locale": generata dalla scheda video (Qwen3-TTS), naturale e senza limiti. Imita la voce di un
# file .wav di esempio (con la sua trascrizione .txt) messo nella cartella AppData\Local\Morgana\voce_locale\voci
VOCE_LOCALE = env("VOCE_LOCALE", "Achernar")
VOCE_LOCALE_PORTA = int(env("VOCE_LOCALE_PORTA", "8766"))  # il programma della scheda video: immagini, video, 3D
VOCE_QWEN_PORTA = int(env("VOCE_QWEN_PORTA", "8767"))  # la voce Qwen3-TTS
# voce "calda" (un po' più di toni bassi, meno acuti taglienti) per la voce Qwen: VOCE_CALDA=no per toglierla
VOCE_CALDA = env("VOCE_CALDA", "si").strip().lower() not in ("no", "0", "false", "off")
VOCE_VELOCITA = env("VOCE_VELOCITA", "+0%")
VOCE_TONO = env("VOCE_TONO", "+0Hz")
SOGLIA_VOCE = float(env("SOGLIA_VOCE", "0.62"))

# Ascolto sempre attivo: Morgana risponde quando sente il suo nome
PAROLA_ATTIVAZIONE = env("PAROLA_ATTIVAZIONE", "Morgana")
MODELLO_ASCOLTO = env("MODELLO_ASCOLTO", "base")       # tiny, base, small: più grande = più preciso e lento
CONVERSAZIONE_SECONDI = int(env("CONVERSAZIONE_SECONDI", "20"))  # dopo una risposta puoi parlare senza dire il nome

# --- Salute e sistema ---------------------------------------------------------
PAUSA_OGNI_MINUTI = int(env("PAUSA_OGNI_MINUTI", "50"))
ACQUA_OGNI_MINUTI = int(env("ACQUA_OGNI_MINUTI", "90"))
OTTIMIZZAZIONE_AUTOMATICA = env_si("OTTIMIZZAZIONE_AUTOMATICA", True)

# --- App sul telefono (si collega con il codice di 6 cifre del pannello 📲 Telefono) ----
TELEFONO = env_si("TELEFONO", True)

# --- In sottofondo ------------------------------------------------------------
# True quando Morgana gira come app (app.py): il microfono lo ascolta il PC, anche con la finestra nascosta
ASCOLTO_PC = False

# --- Creatività ----------------------------------------------------------------
POLLINATIONS_KEY = env("POLLINATIONS_KEY")
CLOUDFLARE_ACCOUNT_ID = env("CLOUDFLARE_ACCOUNT_ID")
CLOUDFLARE_API_TOKEN = env("CLOUDFLARE_API_TOKEN")
OPENSCAD_PERCORSO = env("OPENSCAD_PERCORSO")

# --- Cervelli (modelli di intelligenza artificiale gratuiti) -----------------
# Tutti parlano lo stesso "linguaggio" (compatibile OpenAI). Morgana prova il primo
# della lista e, se è occupato o ha finito i crediti gratuiti del giorno, passa al successivo.
PROVIDER = {
    "groq": {
        "url": "https://api.groq.com/openai/v1",
        "chiave": "GROQ_API_KEY",
        "modello": "openai/gpt-oss-120b",
        "visione": "",
    },
    # stesso account Groq, modello più piccolo e veloce con una quota al minuto tutta sua
    "groq2": {
        "url": "https://api.groq.com/openai/v1",
        "chiave": "GROQ_API_KEY",
        "modello": "openai/gpt-oss-20b",
        "visione": "",
    },
    # e un terzo, anche lui con i suoi limiti al minuto
    "groq3": {
        "url": "https://api.groq.com/openai/v1",
        "chiave": "GROQ_API_KEY",
        "modello": env("GROQ_MODELLO_3", "qwen/qwen3.8-27b"),
        "visione": "qwen/qwen3.8-27b",  # sa anche guardare le immagini: una riserva in più quando quelli di Google sono finiti
    },
    # Google: con la stessa chiave gratuita ogni modello ha la sua quota (come i tre di Groq). I Flash 3.x
    # rispondono in 1-2 secondi e usano bene gli strumenti (il vecchio flash-lite ci metteva 20)
    "gemini": {
        "url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "chiave": "GEMINI_API_KEY",
        "modello": env("GEMINI_MODELLO_1", "gemini-3.5-flash"),
        "visione": env("GEMINI_MODELLO_1", "gemini-3.5-flash"),
    },
    "gemini2": {
        "url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "chiave": "GEMINI_API_KEY",
        "modello": env("GEMINI_MODELLO_2", "gemini-3.6-flash"),
        "visione": env("GEMINI_MODELLO_2", "gemini-3.6-flash"),
    },
    "gemini3": {
        "url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "chiave": "GEMINI_API_KEY",
        "modello": env("GEMINI_MODELLO_3", "gemini-3-flash-preview"),
        "visione": env("GEMINI_MODELLO_3", "gemini-3-flash-preview"),
    },
    "gemini4": {  # il più leggero: ultima riserva di Google
        "url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "chiave": "GEMINI_API_KEY",
        "modello": env("GEMINI_MODELLO_4", "gemini-3.5-flash-lite"),
        "visione": env("GEMINI_MODELLO_4", "gemini-3.5-flash-lite"),
    },
    "gemini5": {  # bravi ma lenti (un minuto o due), ognuno coi suoi crediti del giorno: solo per i lavori lunghi che li chiedono per nome
        "url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "chiave": "GEMINI_API_KEY",
        "modello": env("GEMINI_MODELLO_5", "gemini-4-hydrogen"),
        "visione": env("GEMINI_MODELLO_5", "gemini-4-hydrogen"),
        "lento": True,
    },
    "gemini6": {
        "url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "chiave": "GEMINI_API_KEY",
        "modello": env("GEMINI_MODELLO_6", "gemini-3.8-flash"),
        "visione": env("GEMINI_MODELLO_6", "gemini-3.8-flash"),
        "lento": True,
    },
    "gemini7": {
        "url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "chiave": "GEMINI_API_KEY",
        "modello": env("GEMINI_MODELLO_7", "gemini-3.7-flash"),
        "visione": env("GEMINI_MODELLO_7", "gemini-3.7-flash"),
        "lento": True,
    },
    "openrouter": {
        "url": "https://openrouter.ai/api/v1",
        "chiave": "OPENROUTER_API_KEY",
        "modello": "nvidia/nemotron-3.5-super-vl:free",
        "visione": "nvidia/nemotron-3.5-super-vl:free",
    },
    "ollama": {
        # alcune installazioni impostano OLLAMA_URL senza "/v1": lo aggiungiamo noi
        "url": env("OLLAMA_URL", "http://localhost:11434").rstrip("/").removesuffix("/v1") + "/v1",
        "chiave": "",
        "modello": "qwen2.5:7b",
        "visione": "gemma3:4b",
        # i modelli piccoli locali non usano bene gli strumenti: fanno solo da riserva per chiacchierare. Se sul PC
        # c'è un modello che li usa bene (llm.MODELLI_LOCALI_MIGLIORI), lo si usa con gli strumenti del PC
        "strumenti": False,
    },
}
# Groq e Google alternati: i migliori per primi, e quando uno finisce la sua quota il successivo è ancora fresco
ORDINE_BASE = "groq,gemini,gemini2,groq3,gemini3,groq2,gemini4,openrouter,ollama"
ORDINE_PROVIDER = env("ORDINE_PROVIDER", ORDINE_BASE)
# impostazioni.txt di prima («groq,groq2,gemini,openrouter,ollama» e simili, scritti quando c'erano meno cervelli):
# si usa l'ordine nuovo, con tutti i modelli gratuiti
if "gemini2" not in ORDINE_PROVIDER.replace(" ", "") and set(ORDINE_PROVIDER.replace(" ", "").split(",")) <= set(
        ORDINE_BASE.split(",")):
    ORDINE_PROVIDER = ORDINE_BASE
VISIONE_BASE = "gemini,gemini2,gemini3,gemini4,groq3,openrouter,ollama"
ORDINE_VISIONE = env("ORDINE_VISIONE", VISIONE_BASE)
if ORDINE_VISIONE.replace(" ", "") in ("gemini,openrouter,ollama", "gemini,gemini2,gemini3,openrouter,ollama"):  # gli ordini di prima
    ORDINE_VISIONE = VISIONE_BASE
OLLAMA_ATTIVO = env_si("OLLAMA_ATTIVO", False)
