"""Pubblicare su GitHub la Morgana per gli amici: il pacchetto per PC e l'app del telefono, sempre allo stesso
indirizzo (l'ultima versione pubblicata), così le loro Morgane si aggiornano da lì.

Solo sul PC di chi la pubblica (dove c'è la chiave di firma, vedi aggiornamenti_pc) e solo quando l'utente lo chiede
(«pubblica l'aggiornamento per gli amici», o il tasto in ⚙️ Impostazioni). Serve una chiave di GitHub limitata al
progetto «morgana» (permesso «Contents: Read and write»), salvata nella schermata 🔑 Chiavi come GITHUB_TOKEN: non si
mostra e non si scrive mai nei registri.

Ogni pubblicazione è un «rilascio» GitHub con quattro file:
  MorganaPC.zip + versione.json (firmato: gli altri PC lo controllano prima di installare)
  MorganaAmici.apk + app.json (l'app per gli amici: Android controlla che sia firmata come quella installata)
Prima si crea come bozza, si caricano i file e solo alla fine diventa «l'ultima»: chi si aggiorna in quel momento non
trova mai un rilascio a metà. Prima di pubblicare il codice nuovo si prova davvero a caricarlo, in una cartella a parte.

Chi pubblica con un suo programma (aggiornamenti_pc.PROGRAMMA) passa sempre da quello, anche con il tasto e a voce: una
strada sola, così in rete non finiscono due versioni diverse con lo stesso numero.
"""
import asyncio
import base64
import hashlib
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import httpx

from . import aggiornamenti_pc, config, memoria

log = logging.getLogger("morgana.github")

API = "https://api.github.com"
CARICA = "https://uploads.github.com"
FILE_REPO = config.PRIVATI / "github_repo.txt"  # «utente/morgana»: non è un segreto (lo legge anche crea_app.ps1)
CARTELLA_APP = config.PRIVATI / "app"
NOME_APK = "MorganaAmici.apk"
NOME_PROGETTO = "morgana"


def token() -> str:
    return config.env("GITHUB_TOKEN")


def repo() -> str:
    try:
        nome = FILE_REPO.read_text(encoding="utf-8").strip()
    except OSError:
        nome = ""
    return nome or config.env("GITHUB_REPO") or (str(pubblicata().get("repo") or "") if aggiornamenti_pc.programma() else "")


def indirizzo_download() -> str:
    """Dove le altre Morgane trovano l'ultima versione ("" se GitHub non è ancora collegato)."""
    nome = repo()
    return f"https://github.com/{nome}/releases/latest/download/" if nome else ""


def pagina() -> str:
    """La pagina da dare agli amici: lì ci sono i passi e i link per scaricarla."""
    nome = repo()
    return f"https://github.com/{nome}#readme" if nome else ""


def _intestazioni() -> dict:
    return {"Authorization": f"Bearer {token()}", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "Morgana"}


class ErroreGitHub(Exception):
    pass


def _spiega(r: httpx.Response, cosa: str) -> ErroreGitHub:
    if r.status_code == 401:
        return ErroreGitHub("la chiave di GitHub non vale più (scaduta o cancellata): fanne una nuova in 🔑 Chiavi")
    if r.status_code == 403:
        return ErroreGitHub("la chiave di GitHub non ha il permesso «Contents: Read and write» sul progetto morgana")
    if r.status_code == 404:
        return ErroreGitHub(f"GitHub non trova {cosa}")
    return ErroreGitHub(f"GitHub ha risposto {r.status_code} ({cosa})")


async def collega() -> dict:
    """Con la chiave salvata: trova il progetto «morgana» dell'utente, controlla che sia pubblico e che la chiave possa
    scriverci, e se lo ricorda."""
    if not token():
        return {"ok": False, "messaggio": "Manca la chiave di GitHub (🔑 Chiavi)."}
    try:
        async with httpx.AsyncClient(timeout=15, headers=_intestazioni()) as c:
            r = await c.get(f"{API}/user")
            if r.status_code != 200:
                raise _spiega(r, "il tuo account")
            utente = r.json().get("login", "")
            nome = config.env("GITHUB_REPO") or f"{utente}/{NOME_PROGETTO}"
            r = await c.get(f"{API}/repos/{nome}")
            if r.status_code == 404:
                return {"ok": False, "messaggio": f"Non trovo il progetto «{NOME_PROGETTO}» sul tuo GitHub ({utente}): "
                        "crealo (pubblico, con «Add a README file»), poi fai una chiave solo per lui."}
            if r.status_code != 200:
                raise _spiega(r, "il progetto")
            d = r.json()
    except httpx.HTTPError as e:
        return {"ok": False, "messaggio": f"GitHub non risponde ({type(e).__name__}): riprova tra poco."}
    except ErroreGitHub as e:
        return {"ok": False, "messaggio": str(e)}
    if d.get("private"):
        return {"ok": False, "messaggio": "Il progetto è privato: gli amici non potrebbero scaricare niente. Su GitHub: "
                "Settings → in fondo «Change visibility» → Public."}
    if not (d.get("permissions") or {}).get("push"):
        return {"ok": False, "messaggio": "La chiave non può scrivere nel progetto: rifalla con «Contents: Read and write»."}
    FILE_REPO.write_text(d["full_name"], encoding="utf-8")
    log.info("GitHub collegato: %s", d["full_name"])
    return {"ok": True, "repo": d["full_name"], "messaggio": f"GitHub collegato: pubblico nel progetto {d['full_name']}."}


def _versione_app() -> int:
    try:
        if (CARTELLA_APP / NOME_APK).is_file():
            sua = config.PRIVATI / "app_versione_altri.txt"  # (quando la versione per gli amici si crea da sola, senza la propria)
            return int((sua if sua.is_file() else config.PRIVATI / "app_versione.txt").read_text().strip())
    except (OSError, ValueError):
        pass
    return 0


def _versione_pc() -> int:
    try:
        return int(json.loads((aggiornamenti_pc.USCITA / "versione.json").read_text(encoding="utf-8"))["versione"])
    except (OSError, ValueError, KeyError):
        return 0


def pubblicata() -> dict:
    if aggiornamenti_pc.programma():
        try:
            return json.loads(aggiornamenti_pc.PUBBLICATA.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
    try:
        return json.loads(memoria.leggi("github_pubblicata") or "{}")
    except ValueError:
        return {}


def stato() -> dict:
    """Per le Impostazioni e per lo strumento a voce."""
    fatta = pubblicata()
    pc, app = _versione_pc(), _versione_app()
    return {"chi_pubblica": aggiornamenti_pc.pubblica_qui(), "chiave": bool(token()), "repo": repo(),
            "pagina": pagina(), "pc": pc, "app": app, "pubblicata": fatta,
            "da_sola": bool(aggiornamenti_pc.programma()),  # si pubblica a ogni aggiornamento: non c'è niente da ricordare
            "da_pubblicare": not aggiornamenti_pc.programma() and bool(repo()) and (pc > int(fatta.get("pc", 0)) or app > int(fatta.get("app", 0))),
            "in_corso": _in_corso["attivo"], "fase": _in_corso["fase"]}


# --- la prova del codice prima di pubblicarlo -------------------------------------------------------------------
def _prova_pacchetto(zip_percorso: Path) -> str:
    """Estrae il pacchetto in una cartella a parte e prova a caricare Morgana (senza avviarla), con una cartella dati
    vuota: così non tocca la memoria né le chiavi. "" se va bene, altrimenti l'ultima riga dell'errore."""
    cartella = Path(tempfile.mkdtemp(prefix="morgana_pubblica_"))
    try:
        with zipfile.ZipFile(zip_percorso) as z:
            z.extractall(cartella)
        radice = cartella / "Morgana"
        dati = cartella / "dati_vuoti"
        dati.mkdir()
        python = config.BASE / ".venv" / "Scripts" / "python.exe"
        ambiente = {**os.environ, "LOCALAPPDATA": str(dati), "PYTHONDONTWRITEBYTECODE": "1"}
        for chiave in [k for k in ambiente if k.endswith(("_API_KEY", "_TOKEN"))]:
            ambiente.pop(chiave)  # nessuna chiave nella prova
        esito = subprocess.run([str(python if python.is_file() else sys.executable), "-c", "import morgana.main"],
                               cwd=radice, env=ambiente, capture_output=True, text=True, timeout=240,
                               creationflags=0x08000000)
        if esito.returncode == 0:
            return ""
        righe = [r for r in (esito.stderr or "").strip().splitlines() if r.strip()]
        return righe[-1][:300] if righe else f"uscita {esito.returncode}"
    except subprocess.TimeoutExpired:
        return "il caricamento non finisce (più di 4 minuti)"
    finally:
        shutil.rmtree(cartella, ignore_errors=True)


# --- la pubblicazione -------------------------------------------------------------------------------------------
_in_corso = {"attivo": False, "fase": ""}


def _readme(nome: str) -> str:
    base = f"https://github.com/{nome}/releases/latest/download"
    return f"""# Morgana

L'assistente personale che parla, ascolta e fa le cose sul tuo PC e sul tuo telefono. Gratis.

## 💻 Sul PC (Windows 10 o 11)

1. Scarica **[MorganaPC.zip]({base}/MorganaPC.zip)**.
2. Tasto destro sullo zip → **Estrai tutto…** → **Estrai**.
3. Nella cartella estratta apri la cartella **Morgana** e fai doppio clic su **installa.bat** (la prima volta ci mette
   qualche minuto; se manca Python te lo propone e lo installa, gratis). Se Windows dice «PC protetto da Windows»,
   premi **Ulteriori informazioni** → **Esegui comunque**.
4. Apri **Morgana** dall'icona sul Desktop: ti chiede le chiavi gratuite per i suoi cervelli e ti spiega dove prenderle.

Quando esce una versione nuova Morgana te lo dice: si aggiorna da sola se le dai il permesso, oppure con un tasto.

## 📱 Sul telefono (Android)

1. Dal telefono apri **[MorganaAmici.apk]({base}/MorganaAmici.apk)** e scaricalo.
2. Aprilo: se Android chiede, permetti al browser di installare app, poi **Installa**. Se compare un avviso di Play
   Protect, tocca **Altri dettagli** → **Installa comunque** (l'app non viene dal Play Store, per questo avvisa).
3. Apri Morgana e segui i passi: funziona da sola, anche senza PC.

Anche l'app ti avvisa delle versioni nuove e si aggiorna da sola, se vuoi.

## 🔒 Privacy

Le chiavi, la memoria e i ricordi restano solo sul tuo PC o sul tuo telefono. Gli aggiornamenti sono firmati:
Morgana installa solo quelli fatti dal suo autore.
"""


async def _readme_aggiornato(c: httpx.AsyncClient, nome: str):
    """La pagina del progetto con i passi per gli amici (si riscrive solo se è cambiata)."""
    testo = _readme(nome)
    r = await c.get(f"{API}/repos/{nome}/contents/README.md")
    sha = r.json().get("sha") if r.status_code == 200 else None
    if r.status_code == 200 and base64.b64decode(r.json().get("content") or b"").decode("utf-8", "replace") == testo:
        return
    corpo = {"message": "Come installare Morgana", "content": base64.b64encode(testo.encode()).decode()}
    if sha:
        corpo["sha"] = sha
    r = await c.put(f"{API}/repos/{nome}/contents/README.md", json=corpo)
    if r.status_code not in (200, 201):
        log.info("Pagina del progetto non aggiornata (%s)", r.status_code)


async def pubblica(note: str = "") -> dict:
    """Pubblica su GitHub la versione di adesso (PC + app per gli amici). {"ok", "messaggio", ...}"""
    if not aggiornamenti_pc.pubblica_qui():
        return {"ok": False, "messaggio": "Da qui non si pubblica: solo il PC con la chiave di firma di Morgana può farlo."}
    if _in_corso["attivo"]:
        return {"ok": False, "messaggio": "Sto già pubblicando: ancora un momento."}
    suo = aggiornamenti_pc.programma()
    if not suo and not repo():
        esito = await collega()
        if not esito["ok"]:
            return esito
    _in_corso.update(attivo=True, fase="preparo il pacchetto")
    try:
        if suo:
            return await asyncio.to_thread(_con_il_programma, suo, note.strip()[:300])
        return await _pubblica(note.strip()[:1500])
    except ErroreGitHub as e:
        log.warning("Pubblicazione su GitHub non riuscita: %s", e)
        return {"ok": False, "messaggio": f"Non ho pubblicato: {e}."}
    except httpx.HTTPError as e:
        log.warning("Pubblicazione su GitHub non riuscita: %s", type(e).__name__)
        return {"ok": False, "messaggio": "GitHub non risponde (internet?): non ho pubblicato niente, riprova tra poco."}
    finally:
        _in_corso.update(attivo=False, fase="")


def _con_il_programma(quale: Path, note: str) -> dict:
    """La pubblicazione fatta dal programma di chi pubblica: l'ultima riga che scrive è il risultato."""
    python = config.BASE / ".venv" / "Scripts" / "python.exe"
    try:
        r = subprocess.run([str(python if python.is_file() else sys.executable), "-X", "utf8", str(quale), note or "Miglioramenti e correzioni"],
                           cwd=config.BASE, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1500, creationflags=0x08000000)
    except subprocess.TimeoutExpired:
        return {"ok": False, "messaggio": "Non ho finito di pubblicare: ci vuole troppo tempo. Riprova tra poco."}
    righe = [x.strip() for x in ((r.stderr or "") + "\n" + (r.stdout or "") if r.returncode == 0 else (r.stdout or "") + "\n" + (r.stderr or "")).splitlines() if x.strip()]
    ultima = righe[-1][:300] if righe else f"uscita {r.returncode}"
    if r.returncode:
        log.warning("Pubblicazione non riuscita: %s", ultima)
        return {"ok": False, "messaggio": f"Non ho pubblicato: {ultima}"}
    log.info("Pubblicazione: %s", ultima)
    return {"ok": True, "messaggio": f"Fatto: {ultima}. Le altre Morgane la prendono da sole.", "pagina": pagina()}


async def _pubblica(note: str) -> dict:
    nome = repo()
    info = await asyncio.to_thread(aggiornamenti_pc.prepara_pacchetto, indirizzo_download())
    if not info:
        return {"ok": False, "messaggio": "Non sono riuscita a preparare il pacchetto per PC (c'è un errore nel codice?)."}
    pc, app = int(info["versione"]), _versione_app()
    fatta = pubblicata()
    if pc <= int(fatta.get("pc", 0)) and app <= int(fatta.get("app", 0)):
        return {"ok": True, "gia": True, "messaggio": f"È già pubblicata: gli amici hanno la versione {pc} (app 1.{app})."}
    zip_percorso = aggiornamenti_pc.USCITA / aggiornamenti_pc.NOME_ZIP
    _in_corso["fase"] = "provo il codice nuovo"
    errore = await asyncio.to_thread(_prova_pacchetto, zip_percorso)
    if errore:
        log.warning("Pubblicazione fermata: il pacchetto non si carica: %s", errore)
        return {"ok": False, "messaggio": "Non ho pubblicato: il codice nuovo ha un errore e sui PC degli amici non "
                                          f"partirebbe ({errore}). Correggiamolo prima."}
    annuncio = dict(info)
    annuncio["note"] = note  # (fuori dalla firma: è solo il testo da mostrare)
    file = [(aggiornamenti_pc.NOME_ZIP, zip_percorso.read_bytes(), "application/zip"),
            ("versione.json", json.dumps(annuncio, indent=1, ensure_ascii=False).encode(), "application/json")]
    apk = CARTELLA_APP / NOME_APK
    if app and apk.is_file():
        dati_apk = apk.read_bytes()
        app_json = {"versione": app, "file": NOME_APK, "sha256": hashlib.sha256(dati_apk).hexdigest(),
                    "dimensione": len(dati_apk), "note": note, "data": time.strftime("%Y-%m-%d %H:%M")}
        file += [(NOME_APK, dati_apk, "application/vnd.android.package-archive"),
                 ("app.json", json.dumps(app_json, indent=1, ensure_ascii=False).encode(), "application/json")]
    corpo_rilascio = (note or "Miglioramenti e correzioni.") + "\n\nCome installarla: vedi la pagina del progetto."
    async with httpx.AsyncClient(timeout=httpx.Timeout(60, write=600), headers=_intestazioni()) as c:
        _in_corso["fase"] = "creo il rilascio"
        etichetta = f"v{pc}-app{app}"
        r = await c.post(f"{API}/repos/{nome}/releases",
                         json={"tag_name": etichetta, "name": f"Morgana {pc} · app 1.{app}", "body": corpo_rilascio,
                               "draft": True})
        if r.status_code == 422:  # quell'etichetta c'è già (una prova a metà): un'altra
            etichetta += time.strftime("-%Y%m%d%H%M")
            r = await c.post(f"{API}/repos/{nome}/releases",
                             json={"tag_name": etichetta, "name": f"Morgana {pc} · app 1.{app}",
                                   "body": corpo_rilascio, "draft": True})
        if r.status_code != 201:
            raise _spiega(r, "il progetto (serve almeno un file, per esempio il README)")
        rilascio = r.json()
        try:
            for nome_file, dati, tipo in file:
                _in_corso["fase"] = f"carico {nome_file}"
                r = await c.post(f"{CARICA}/repos/{nome}/releases/{rilascio['id']}/assets", params={"name": nome_file},
                                 content=dati, headers={"Content-Type": tipo})
                if r.status_code != 201:
                    raise _spiega(r, f"dove caricare {nome_file}")
            _in_corso["fase"] = "la rendo l'ultima versione"
            r = await c.patch(f"{API}/repos/{nome}/releases/{rilascio['id']}",
                              json={"draft": False, "make_latest": "true"})
            if r.status_code != 200:
                raise _spiega(r, "il rilascio")
        except Exception:
            await c.delete(f"{API}/repos/{nome}/releases/{rilascio['id']}")  # niente bozze a metà
            raise
        try:
            await _readme_aggiornato(c, nome)
        except httpx.HTTPError:
            pass
    fatta = {"pc": pc, "app": app if apk.is_file() else int(fatta.get("app", 0)), "data": time.strftime("%Y-%m-%d %H:%M"),
             "url": r.json().get("html_url", "")}
    memoria.imposta("github_pubblicata", json.dumps(fatta))
    memoria.imposta("link_amici", pagina())  # il link che l'app del telefono passa agli amici
    log.info("Pubblicata su GitHub: PC %s, app 1.%s", pc, app)
    return {"ok": True, "messaggio": f"Fatto! Gli amici ricevono la versione {pc} di Morgana" +
            (f" e l'app 1.{app}" if apk.is_file() else "") + f". La pagina da dare a chi non l'ha ancora: {pagina()}",
            "pagina": pagina()}


async def pubblica_approvata(dati: dict) -> str:
    return (await pubblica(""))["messaggio"]


async def ciclo_suggerimento(notifica):
    """Una volta al giorno al massimo: se c'è una versione nuova non ancora pubblicata, lo ricorda (per scritto)."""
    await asyncio.sleep(600)
    while True:
        try:
            s = stato()
            ultimo = float(memoria.leggi("github_suggerito", "0") or 0)
            if s["chi_pubblica"] and s["chiave"] and s["da_pubblicare"] and time.time() - ultimo > 86400:
                memoria.imposta("github_suggerito", str(time.time()))
                from . import approvazioni

                await approvazioni.chiedi("pubblica", f"Ho pronta la versione {s['pc']} di Morgana per gli amici, non ancora pubblicata. "
                                          "Vuoi che la pubblichi su GitHub?", "pubblicare la versione per gli amici", parla=False, si="📦 Sì, pubblica")
        except Exception as e:  # noqa: BLE001
            log.info("Controllo della versione da pubblicare non riuscito: %s", e)
        await asyncio.sleep(3600)
