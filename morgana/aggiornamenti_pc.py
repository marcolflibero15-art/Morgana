"""La Morgana per PC data agli amici: il pacchetto da scaricare e gli aggiornamenti automatici.

Sul PC di chi la pubblica (dove c'è la chiave segreta %LOCALAPPDATA%\\Morgana\\pc_firma.key, che non va mai copiata
né data a nessuno) Morgana, all'avvio, prepara il pacchetto MorganaPC.zip con il codice di adesso (senza chiavi,
memoria, voci registrate né l'app del telefono) e un file versione.json FIRMATO con quella chiave. Lo pubblica su
GitHub quando l'utente lo chiede (github_rilasci.py); la sentinella lo mette anche in rete su /app/pc/. Chi pubblica con
un suo programma (PROGRAMMA) lascia fare a quello anche il pacchetto.

Sugli altri PC (c'è il file pacchetto.json nella cartella di Morgana: ce l'hanno sia le Morgane installate dal pacchetto
sia quelle scaricate dalla pagina del progetto) Morgana controlla
ogni tanto se c'è una versione nuova: la scarica, controlla la firma (solo chi ha la chiave segreta può fare un
aggiornamento valido) e l'impronta del file, e la prepara. Poi:
- se l'utente ha detto sì agli aggiornamenti automatici, si installa da sola quando il PC non si usa (Morgana si
  riapre un attimo, nascosta se era nascosta) e lo scrive in chat;
- se no, lo dice e aspetta il tasto «Aggiorna adesso» (in ⚙️ Impostazioni) o «aggiornati» a voce.
Si installa sempre prima che Morgana parta: i dati, le chiavi e le impostazioni di chi la usa (in
%LOCALAPPDATA%\\Morgana) non si toccano mai. Se la versione nuova non riesce a partire, si rimettono da soli i file
di prima e quella versione non si riprova più.
"""
import hashlib
import io
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

from . import config, pacchetti

log = logging.getLogger("morgana.aggiornamenti_pc")

CHIAVE_PUBBLICA = "1039cf2453ca9634c44ee0b8e9af8f1879b02428e24d7688a4f7f73cfaf733b6"
CHIAVE_SEGRETA = config.PRIVATI / "pc_firma.key"
INFO = config.BASE / "pacchetto.json"  # c'è solo nelle Morgane installate dal pacchetto: {"url", "versione"}
USCITA = config.PRIVATI / "app" / "pc"
CONTATORE = config.PRIVATI / "pc_versione.txt"
IMPRONTA = config.PRIVATI / "pc_impronta.txt"
LAVORO = config.PRIVATI / "aggiornamento"
SCELTE = config.PRIVATI / "aggiornamenti.json"  # {"consenso": "si"/"no", "annuncio": {...}, "rifiutate": [...]}
NOME_ZIP = "MorganaPC.zip"
MASSIMO = 300 * 2**20  # un pacchetto più grande di così non è il nostro
OGNI = 3 * 3600  # ogni quanto si controlla (secondi)
PROGRAMMA = config.PRIVATI / "pubblica_con.txt"  # il percorso del programma con cui si pubblica, se ce n'è uno
PUBBLICATA = USCITA / "pubblicata.json"  # quello che ha pubblicato: {"pc", "app", "data", "repo", "url"}
# la pagina per i programmi dell'ultima versione su GitHub: con il numero del progetto vale anche se il progetto cambia nome
RILASCIO = re.compile(r"https://api\.github\.com/repositories/\d+/releases/latest")

# cosa non va mai nel pacchetto (né si sovrascrive con un aggiornamento): dati personali, chiavi, ambienti, e tutte le
# cartelle nascoste (quelle che iniziano con un punto: ambienti Python, programmi di sviluppo, cache)
CARTELLE_ESCLUSE = {"dati", "__pycache__", "build", "app_telefono", "campioni_voce", "magazzino",
                    "originali"}  # web/volto/originali: i file di partenza dei disegni e del 3D, non servono per usarla


def _cartella_esclusa(nome: str) -> bool:
    return nome.startswith(".") or nome.lower() in CARTELLE_ESCLUSE
FILE_ESCLUSI = {"impostazioni.txt", "codice_pc.json", "app_firma.txt", "app_firma_altri.txt", "local.properties", "pacchetto.json",
                "installa app sul telefono (cavo).bat", "prova_voce_elevenlabs.mp3", "github_repo.txt",
                "aggiornamenti.json"}
ESTENSIONI_ESCLUSE = {".pyc", ".log", ".lnk", ".jks", ".key", ".tmp", ".pem", ".vrm"}  # .vrm: i modelli 3D restano qui


def _escluso(relativo: PurePosixPath) -> bool:
    if any(_cartella_esclusa(p) for p in relativo.parts[:-1]):
        return True
    nome = relativo.name.lower()
    return nome in FILE_ESCLUSI or Path(nome).suffix in ESTENSIONI_ESCLUSE or nome.startswith("impostazioni.txt")


def _messaggio(versione: int, impronta: str, dimensione: int) -> bytes:
    return f"MorganaPC\n{versione}\n{impronta}\n{dimensione}".encode()


def firma_valida(dati: dict) -> bool:
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

        chiave = Ed25519PublicKey.from_public_bytes(bytes.fromhex(CHIAVE_PUBBLICA))
        chiave.verify(bytes.fromhex(dati["firma"]),
                      _messaggio(int(dati["versione"]), str(dati["sha256"]), int(dati["dimensione"])))
        return True
    except Exception:  # noqa: BLE001 - firma assente, sbagliata o libreria mancante: non ci si fida
        return False


# --- Chi pubblica ------------------------------------------------------------------------
def pubblica_qui() -> bool:
    return CHIAVE_SEGRETA.is_file()


def programma() -> Path | None:
    """Il programma con cui questo PC pubblica (None: pubblica Morgana, vedi github_rilasci)."""
    try:
        p = Path(PROGRAMMA.read_text(encoding="utf-8-sig").strip())
    except OSError:
        return None
    return p if p.is_file() else None


def _indirizzo_pubblico() -> str | None:
    """Dove gli altri PC trovano gli aggiornamenti: su GitHub, se è collegato (github_rilasci.py); se no l'indirizzo
    del PC in rete (lo stesso del link per installare l'app del telefono)."""
    try:
        nome = (config.PRIVATI / "github_repo.txt").read_text(encoding="utf-8").strip()
        if nome:
            return f"https://github.com/{nome}/releases/latest/download/"
    except OSError:
        pass
    try:
        uscita = subprocess.run(["tailscale", "status", "--json"], capture_output=True, text=True, timeout=15,
                                creationflags=0x08000000)
        nome = (json.loads(uscita.stdout or "{}").get("Self") or {}).get("DNSName", "").rstrip(".")
        return f"https://{nome}/app/pc/" if nome else None
    except Exception:  # noqa: BLE001
        return None


def _file_del_pacchetto() -> list[tuple[Path, str]]:
    # le funzioni che non servono a tutti restano fuori: chi le vuole le chiede, e arrivano dal magazzino (pacchetti.py). Senza un
    # magazzino in rete da cui prenderle, invece, ci vanno tutte
    fuori = {f for k in pacchetti.PACCHETTI if pacchetti.scheda(k) for f in pacchetti.file_di(k)} | {f"morgana/{m}.py" for m in pacchetti.SOLO_QUI}
    elenco = []
    for cartella, sottocartelle, file in os.walk(config.BASE):
        sottocartelle[:] = sorted(d for d in sottocartelle if not _cartella_esclusa(d))
        for nome in sorted(file):
            percorso = Path(cartella) / nome
            relativo = PurePosixPath(percorso.relative_to(config.BASE).as_posix())
            if not _escluso(relativo) and str(relativo) not in fuori:
                elenco.append((percorso, str(relativo)))
    return elenco


def prepara_pacchetto(indirizzo: str | None = None, forza: bool = False) -> dict | None:
    """Fa (se il codice è cambiato) il pacchetto firmato in %LOCALAPPDATA%\\Morgana\\app\\pc. Restituisce le
    informazioni della versione, o None se qui non si pubblica o qualcosa non va."""
    if not pubblica_qui():
        return None
    if programma():  # il pacchetto è quello che ha pubblicato lui: uno diverso con un altro numero confonderebbe gli altri PC
        try:
            return json.loads((USCITA / "versione.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
    indirizzo = indirizzo or _indirizzo_pubblico()
    if not indirizzo:
        log.info("Pacchetto per PC: nessun indirizzo pubblico (Tailscale spento?), lo preparo un'altra volta")
        return None
    elenco = _file_del_pacchetto()
    impronta_codice = hashlib.sha256()
    for percorso, relativo in elenco:
        impronta_codice.update(relativo.encode() + b"\0" + percorso.read_bytes() + b"\0")
    impronta_codice.update(indirizzo.encode())
    impronta_codice = impronta_codice.hexdigest()
    esistente = USCITA / "versione.json"
    if not forza and esistente.is_file() and (USCITA / NOME_ZIP).is_file() and IMPRONTA.is_file() \
            and IMPRONTA.read_text().strip() == impronta_codice:
        return json.loads(esistente.read_text(encoding="utf-8"))
    for percorso, relativo in elenco:  # mai pubblicare codice che non parte
        if percorso.suffix == ".py":
            try:
                compile(percorso.read_bytes(), relativo, "exec")
            except SyntaxError as e:
                log.warning("Pacchetto per PC non pubblicato: errore in %s (%s)", relativo, e)
                return None
    try:
        versione = int(CONTATORE.read_text().strip()) + 1
    except (OSError, ValueError):
        versione = 1
    info = componi(elenco, indirizzo, versione)
    CONTATORE.write_text(str(versione))
    IMPRONTA.write_text(impronta_codice)
    log.info("Pacchetto per PC pronto: versione %s, %.1f MB, %s file", versione, info["dimensione"] / 2**20, len(elenco))
    return info


def componi(elenco: list[tuple[Path, str]], indirizzo: str, versione: int, uscita: Path = USCITA) -> dict:
    """Il pacchetto con questi file e il suo annuncio firmato, nella cartella `uscita`."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    uscita.mkdir(parents=True, exist_ok=True)
    provvisorio = uscita / f"{NOME_ZIP}.tmp"
    with zipfile.ZipFile(provvisorio, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for percorso, relativo in elenco:
            z.write(percorso, "Morgana/" + relativo)
        z.writestr("Morgana/pacchetto.json", json.dumps({"url": indirizzo, "versione": versione}, indent=1))
    dati = provvisorio.read_bytes()
    impronta, dimensione = hashlib.sha256(dati).hexdigest(), len(dati)
    chiave = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(CHIAVE_SEGRETA.read_text().strip()))
    info = {"versione": versione, "sha256": impronta, "dimensione": dimensione, "file": NOME_ZIP,
            "firma": chiave.sign(_messaggio(versione, impronta, dimensione)).hex(),
            "data": time.strftime("%Y-%m-%d %H:%M")}
    os.replace(provvisorio, uscita / NOME_ZIP)
    (uscita / "versione.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    return info


# --- Chi la riceve ------------------------------------------------------------------------
def info_installazione() -> dict | None:
    try:
        return json.loads(INFO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _scelte() -> dict:
    try:
        return json.loads(SCELTE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _salva_scelte(**valori):
    d = _scelte() | valori
    SCELTE.parent.mkdir(parents=True, exist_ok=True)
    SCELTE.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def consenso() -> str:
    """«si» (si aggiorna da sola), «no» (chiede prima) o "" (non l'ha ancora detto)."""
    return str(_scelte().get("consenso", ""))


def imposta_consenso(si: bool):
    _salva_scelte(consenso="si" if si else "no")


def ricevuta() -> bool:
    """Questa Morgana è una di quelle date agli amici (si aggiorna dal pacchetto)?"""
    return bool(info_installazione()) and not pubblica_qui()


def stato() -> dict:
    """Per le Impostazioni, l'avviso in alto e lo strumento a voce."""
    attuale = int((info_installazione() or {}).get("versione", 0))
    annuncio = _scelte().get("annuncio") or {}
    nuova = None
    if int(annuncio.get("versione", 0)) > attuale and int(annuncio.get("versione", 0)) not in _scelte().get("rifiutate", []):
        try:
            pronta = json.loads((LAVORO / "pronto.json").read_text(encoding="utf-8")).get("versione") == annuncio["versione"]
        except (OSError, ValueError):
            pronta = False
        nuova = {"versione": int(annuncio["versione"]), "note": str(annuncio.get("note") or "")[:1500],
                 "data": str(annuncio.get("data") or ""), "pronta": pronta}
    return {"ricevuta": ricevuta(), "versione": attuale, "consenso": consenso(), "nuova": nuova,
            "controllato": _scelte().get("controllato", 0)}


def _rifiutata(versione: int) -> bool:
    return versione in _scelte().get("rifiutate", [])


def _leggi(url: str, limite: int, timeout: int = 30, **intestazioni) -> bytes:
    richiesta = urllib.request.Request(url, headers={"User-Agent": "Morgana-PC", **intestazioni})
    with urllib.request.urlopen(richiesta, timeout=timeout) as r:
        dati = r.read(limite + 1)
    if len(dati) > limite:
        raise ValueError("risposta troppo grande")
    return dati


def _prendi(base: str, nome: str, limite: int, timeout: int = 30) -> bytes:
    """Un file dell'ultima versione pubblicata: da una cartella in rete, o dalla pagina per i programmi di GitHub."""
    if not RILASCIO.fullmatch(base.rstrip("/")):
        return _leggi(base + nome, limite, timeout)
    for f in json.loads(_leggi(base.rstrip("/"), 2**20)).get("assets", []):
        if f.get("name") == nome and str(f.get("url", "")).startswith("https://api.github.com/"):
            return _leggi(f["url"], limite, timeout, Accept="application/octet-stream")
    raise ValueError(f"nell'ultima versione pubblicata non c'è {nome}")


def _estrai_sicuro(zip_dati: bytes, destinazione: Path) -> int:
    """Solo i file dentro «Morgana/», con percorsi normali (niente «..», niente percorsi assoluti) e mai i file
    esclusi: un pacchetto non può scrivere fuori dalla cartella di Morgana né toccare chiavi o dati."""
    shutil.rmtree(destinazione, ignore_errors=True)
    destinazione.mkdir(parents=True)
    quanti = 0
    with zipfile.ZipFile(io.BytesIO(zip_dati)) as z:
        for voce in z.infolist():
            if voce.is_dir():
                continue
            nome = PurePosixPath(voce.filename.replace("\\", "/"))
            if nome.is_absolute() or ".." in nome.parts or ":" in voce.filename or len(nome.parts) < 2 \
                    or nome.parts[0] != "Morgana":
                raise ValueError(f"percorso non valido nel pacchetto: {voce.filename}")
            relativo = PurePosixPath(*nome.parts[1:])
            if relativo.name != "pacchetto.json" and _escluso(relativo):
                continue
            uscita = destinazione / Path(*relativo.parts)
            uscita.parent.mkdir(parents=True, exist_ok=True)
            with z.open(voce) as dentro, open(uscita, "wb") as fuori:
                shutil.copyfileobj(dentro, fuori)
            quanti += 1
    return quanti


def controlla() -> int | None:
    """Se c'è una versione nuova, la scarica e la prepara (si installa alla prossima apertura). Restituisce il numero
    della versione pronta, oppure None."""
    info = info_installazione()
    if not info or pubblica_qui() or not str(info.get("url", "")).startswith("https://"):
        return None
    annuncio = json.loads(_prendi(info["url"], "versione.json", 32 * 1024))
    versione = int(annuncio.get("versione", 0))
    _salva_scelte(controllato=time.time())
    if versione <= int(info.get("versione", 0)) or _rifiutata(versione):
        return None
    if not firma_valida(annuncio) or int(annuncio["dimensione"]) > MASSIMO:
        log.warning("Aggiornamento %s rifiutato: la firma non è quella di Morgana", versione)
        return None
    _salva_scelte(annuncio={"versione": versione, "note": str(annuncio.get("note") or "")[:1500],
                            "data": str(annuncio.get("data") or "")})
    pronto = LAVORO / "pronto.json"
    try:
        if json.loads(pronto.read_text(encoding="utf-8")).get("versione") == versione:
            return versione
    except (OSError, ValueError):
        pass
    dati = _prendi(info["url"], NOME_ZIP, int(annuncio["dimensione"]), timeout=600)
    if len(dati) != int(annuncio["dimensione"]) or hashlib.sha256(dati).hexdigest() != annuncio["sha256"]:
        log.warning("Aggiornamento %s rifiutato: il file scaricato non corrisponde", versione)
        return None
    pronto.unlink(missing_ok=True)
    quanti = _estrai_sicuro(dati, LAVORO / "nuova")
    nuova = json.loads((LAVORO / "nuova" / "pacchetto.json").read_text(encoding="utf-8"))
    if int(nuova.get("versione", 0)) != versione:
        log.warning("Aggiornamento %s rifiutato: il pacchetto dice un'altra versione", versione)
        return None
    pronto.write_text(json.dumps({"versione": versione, "file": quanti}), encoding="utf-8")
    log.info("Aggiornamento %s pronto (%s file): si installa alla prossima apertura", versione, quanti)
    return versione


def _morgana_accesa() -> bool:
    """Un'altra Morgana è già aperta (tiene riservato il suo nome): allora non si cambia niente sotto i suoi piedi."""
    if sys.platform != "win32":
        return False
    import ctypes

    maniglia = ctypes.windll.kernel32.OpenMutexW(0x00100000, False, "Local\\Morgana.Assistente")
    if maniglia:
        ctypes.windll.kernel32.CloseHandle(maniglia)
        return True
    return False


PRECEDENTE = LAVORO / "precedente"          # i file che l'ultimo aggiornamento ha sostituito
DA_CONFERMARE = LAVORO / "da_confermare.json"  # c'è finché la versione nuova non è partita davvero
APPENA = LAVORO / "appena_aggiornata.json"     # per dirlo all'utente (in chat) appena è partita
RIPRISTINATA = LAVORO / "ripristinata.json"    # per dirgli che si è tornati alla versione di prima


def applica_se_pronto(unica: bool = False) -> int | None:
    """All'apertura, prima di tutto il resto: se un aggiornamento è pronto, copia i file nuovi nella cartella di
    Morgana (tenendo da parte quelli che sostituisce). Restituisce la versione installata (allora Morgana va riaperta
    per usarla), altrimenti None. `unica`: chi chiama è già l'unica Morgana accesa."""
    pronto = LAVORO / "pronto.json"
    nuova = LAVORO / "nuova"
    if not pronto.is_file() or not nuova.is_dir() or pubblica_qui() or (not unica and _morgana_accesa()):
        return None
    try:
        versione = int(json.loads(pronto.read_text(encoding="utf-8"))["versione"])
        attuale = int((info_installazione() or {}).get("versione", 0))
        if versione <= attuale or _rifiutata(versione):
            return None
        requisiti = config.BASE / "requirements.txt"
        requisiti_prima = requisiti.read_bytes() if requisiti.is_file() else b""
        shutil.rmtree(PRECEDENTE, ignore_errors=True)
        nuovi = []
        for percorso in sorted(nuova.rglob("*")):
            if not percorso.is_file():
                continue
            relativo = percorso.relative_to(nuova)
            destinazione = config.BASE / relativo
            if destinazione.is_file():
                copia = PRECEDENTE / relativo
                copia.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(destinazione, copia)
            else:
                nuovi.append(relativo.as_posix())
        DA_CONFERMARE.write_text(json.dumps({"versione": versione, "da": attuale, "avvii": 0, "nuovi": nuovi}),
                                 encoding="utf-8")
        for percorso in sorted(nuova.rglob("*")):
            if percorso.is_file():
                destinazione = config.BASE / percorso.relative_to(nuova)
                destinazione.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(percorso, destinazione)
        if requisiti.is_file() and requisiti.read_bytes() != requisiti_prima:
            _installa_requisiti()  # prima di ripartire: il codice nuovo può averne bisogno già all'avvio
        annuncio = _scelte().get("annuncio") or {}
        APPENA.write_text(json.dumps({"versione": versione, "da": attuale,
                                      "note": annuncio.get("note", "") if annuncio.get("versione") == versione else ""},
                                     ensure_ascii=False), encoding="utf-8")
        log.info("Morgana aggiornata alla versione %s", versione)
        return versione
    except Exception as e:  # noqa: BLE001 - meglio partire con la versione di prima che non partire
        log.warning("Aggiornamento non installato: %s", e)
        if DA_CONFERMARE.is_file():
            ripristina(f"installazione interrotta ({type(e).__name__})")
        return None
    finally:
        pronto.unlink(missing_ok=True)
        shutil.rmtree(nuova, ignore_errors=True)


def _installa_requisiti():
    python = config.BASE / ".venv" / "Scripts" / "python.exe"
    if python.is_file():
        esito = subprocess.run([str(python), "-m", "pip", "install", "-q", "-r", str(config.BASE / "requirements.txt")],
                               capture_output=True, text=True, timeout=1800, creationflags=0x08000000)
        log.info("Componenti dell'aggiornamento installati (esito %s)", esito.returncode)


def ripristina(motivo: str):
    """La versione nuova non parte: si rimettono i file di prima, si tolgono quelli aggiunti, e quella versione non
    si scarica più."""
    try:
        dati = json.loads(DA_CONFERMARE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    for percorso in sorted(PRECEDENTE.rglob("*")) if PRECEDENTE.is_dir() else []:
        if percorso.is_file():
            destinazione = config.BASE / percorso.relative_to(PRECEDENTE)
            destinazione.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(percorso, destinazione)
    for relativo in dati.get("nuovi", []):
        destinazione = (config.BASE / relativo).resolve()
        if config.BASE.resolve() in destinazione.parents and not _escluso(PurePosixPath(relativo)):
            destinazione.unlink(missing_ok=True)
    versione = int(dati.get("versione", 0))
    _salva_scelte(rifiutate=sorted(set(_scelte().get("rifiutate", [])) | {versione}))
    RIPRISTINATA.write_text(json.dumps({"versione": versione, "motivo": motivo}, ensure_ascii=False), encoding="utf-8")
    DA_CONFERMARE.unlink(missing_ok=True)
    APPENA.unlink(missing_ok=True)
    log.warning("Aggiornamento %s tolto (%s): torno alla versione %s", versione, motivo, dati.get("da"))


def ripristina_se_non_parte():
    """Prima di caricare il resto del codice: ogni avvio dopo un aggiornamento si conta; se la versione nuova non è
    arrivata a «pronta» per tre avvii di fila, si torna a quella di prima. (Se si chiude subito, ci pensa già
    avvia_e_controlla; questo serve se il PC si spegne o la Morgana di prima viene chiusa a metà.)"""
    try:
        dati = json.loads(DA_CONFERMARE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if _morgana_accesa():
        return  # una Morgana è già accesa: questo avvio si limita a mostrarla, non conta
    dati["avvii"] = int(dati.get("avvii", 0)) + 1
    if dati["avvii"] >= 3:
        ripristina("non partiva")
    else:
        DA_CONFERMARE.write_text(json.dumps(dati), encoding="utf-8")


def conferma_avvio():
    """Morgana è partita con la versione nuova: va bene così."""
    DA_CONFERMARE.unlink(missing_ok=True)


def avvia_e_controlla(comando: list[str], cartella: Path, attesa: float = 150) -> None:
    """Riapre Morgana con il codice appena installato e la guarda partire: se si chiude prima di essere pronta,
    rimette i file di prima e la riapre com'era."""
    processo = subprocess.Popen(comando, cwd=str(cartella))
    fine = time.time() + attesa
    while time.time() < fine:
        if not DA_CONFERMARE.is_file():
            return  # partita
        if processo.poll() is not None:
            time.sleep(1)
            if DA_CONFERMARE.is_file():
                ripristina(f"si chiudeva subito (uscita {processo.returncode})")
                subprocess.Popen([c for c in comando if c != "--aggiornata"], cwd=str(cartella))
            return
        time.sleep(0.5)


def messaggi_dopo_avvio() -> list[str]:
    """Cosa dire all'utente (per scritto) dopo un aggiornamento appena installato o tolto."""
    frasi = []
    for file, fa in ((APPENA, "fatto"), (RIPRISTINATA, "tolto")):
        try:
            d = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        file.unlink(missing_ok=True)
        if fa == "fatto":
            note = str(d.get("note") or "").strip()
            frasi.append(f"Mi sono aggiornata alla versione {d.get('versione')}." + (f" Novità: {note}" if note else ""))
        else:
            frasi.append(f"La versione {d.get('versione')} di Morgana non partiva bene sul tuo PC: sono tornata da sola "
                         "a quella di prima. Quando ne esce un'altra la provo.")
    return frasi


def prepara_ora() -> int | None:
    """Per il tasto «Aggiorna adesso»: controlla e scarica subito. La versione pronta da installare, o None."""
    if not ricevuta():
        return None
    try:
        controlla()
    except Exception as e:  # noqa: BLE001
        log.info("Controllo aggiornamenti non riuscito: %s", e)
    try:
        return int(json.loads((LAVORO / "pronto.json").read_text(encoding="utf-8"))["versione"])
    except (OSError, ValueError, KeyError):
        return None


def in_sottofondo(avvisa=None, momento_buono=None, riavvia=None):
    """Il lavoro di tutti i giorni: chi pubblica prepara il pacchetto; chi lo riceve controlla gli aggiornamenti.
    `avvisa(testo)`: per dirlo all'utente. `momento_buono()`: True se adesso il PC non si usa (per installare da
    sola). `riavvia()`: riapre Morgana (l'aggiornamento si installa mentre riparte)."""
    def giro():
        time.sleep(120)  # prima si lascia partire Morgana
        if pubblica_qui():
            try:
                prepara_pacchetto()
            except Exception as e:  # noqa: BLE001
                log.warning("Pacchetto per PC non preparato: %s", e)
            return
        avvisata, prossimo = None, 0.0
        while True:
            pronta = None
            if time.time() >= prossimo:
                prossimo = time.time() + OGNI
                try:
                    pronta = controlla()
                except Exception as e:  # noqa: BLE001 - senza internet si riprova più tardi
                    log.info("Controllo aggiornamenti non riuscito: %s", e)
            else:
                pronta = (stato().get("nuova") or {}).get("versione") if (LAVORO / "pronto.json").is_file() else None
            if pronta:
                if consenso() == "si" and riavvia and momento_buono and momento_buono():
                    log.info("Installo l'aggiornamento %s adesso che il PC non si usa", pronta)
                    riavvia()
                    return
                if pronta != avvisata and avvisa:
                    avvisa(f"C'è la versione {pronta} di Morgana: " + (
                        "mi aggiorno da sola appena non usi il PC." if consenso() == "si" else
                        "premi «Aggiorna adesso» in ⚙️ Impostazioni (o dimmi «aggiornati»)."))
                    avvisata = pronta
            time.sleep(300)

    if info_installazione() or pubblica_qui():
        threading.Thread(target=giro, name="aggiornamenti_pc", daemon=True).start()
