"""La figura piccola di Morgana per la barra delle app (l'HUD): i fotogrammi del suo modello 3D (il file .vrm in
web/volto) in alcune pose: seduta, mentre parla, mentre ascolta, mentre pensa guardando in su, mentre saluta,
mentre dondola le gambe, mentre si alza e mentre cammina. Li disegna una volta sola un browser invisibile (la pagina web/hud_figura.html, con lo stesso
ologramma della finestra) e si tengono in %LOCALAPPDATA%\\Morgana\\hud_figura: l'HUD poi li mostra come una
piccola animazione, leggera per il PC. Si rifanno da soli quando cambia il modello."""
import asyncio
import json
import logging
import os
import shutil
import socket
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

from . import aspetto

log = logging.getLogger("morgana.hud_figura")

CARTELLA = Path(os.environ.get("LOCALAPPDATA", "")) / "Morgana" / "hud_figura"
# posa: (fotogrammi, fotogrammi al secondo). Ogni posa ricomincia da capo, tranne «alzati» (si alza una volta;
# all'indietro si siede)
POSE = {"seduta": (36, 12), "parla": (24, 12), "ascolta": (30, 10), "pensa": (30, 10), "alzati": (14, 14),
        "cammina": (18, 18), "saluta": (30, 14), "dondola": (36, 12)}
LARGO, ALTO = 240, 400
VERSIONE = 4  # sale quando cambiano le pose o le luci: i fotogrammi vecchi si rifanno


def firma() -> str | None:
    vrm = aspetto.modello_barra()
    if not vrm:
        return None
    st = vrm.stat()
    return f"v{VERSIONE}-{vrm.stem}-{int(st.st_mtime)}-{st.st_size}".replace(" ", "_")


def pronte() -> Path | None:
    """La cartella con i fotogrammi del modello attuale, se ci sono già."""
    f = firma()
    cartella = CARTELLA / f if f else None
    return cartella if cartella and (cartella / "info.json").is_file() else None


def di_prima() -> Path | None:
    """I fotogrammi già fatti dello stesso modello con le pose di una versione passata: vanno bene finché si disegnano
    quelli nuovi."""
    f = firma()
    if not f:
        return None
    modello = f.split("-", 1)[1]
    vecchie = [c for c in CARTELLA.glob("v*-*") if c.name.split("-", 1)[1] == modello and (c / "info.json").is_file()]
    return max(vecchie, key=lambda c: c.stat().st_mtime, default=None)


def _browser() -> str | None:
    """Un browser con cui disegnare senza finestra: quello di Windows (lo stesso motore della finestra di Morgana)."""
    candidati = sorted(Path(r"C:\Program Files (x86)\Microsoft\EdgeCore").glob("*/msedge.exe"), reverse=True)
    candidati += [Path(p) for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                                    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                                    r"C:\Program Files\Google\Chrome\Application\chrome.exe")]
    return next((str(p) for p in candidati if p.is_file()), None)


def _porta_libera() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def _disegna(url: str, uscita: Path, porta: int):
    import websockets

    ws_url = None
    for _ in range(100):
        try:
            pagine = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{porta}/json", timeout=2).read())
            ws_url = next(p["webSocketDebuggerUrl"] for p in pagine if p.get("type") == "page")
            break
        except Exception:  # noqa: BLE001 - il browser si sta ancora avviando
            await asyncio.sleep(0.2)
    if not ws_url:
        raise RuntimeError("il browser invisibile non risponde")
    async with websockets.connect(ws_url, max_size=50_000_000) as ws:
        n = 0

        async def manda(metodo, **par):
            nonlocal n
            n += 1
            mio = n
            await ws.send(json.dumps({"id": mio, "method": metodo, "params": par}))
            while True:
                r = json.loads(await ws.recv())
                if r.get("id") == mio:
                    if "error" in r:
                        raise RuntimeError(f"{metodo}: {r['error']}")
                    return r.get("result", {})

        async def valuta(espressione):
            r = await manda("Runtime.evaluate", expression=espressione, returnByValue=True)
            return r.get("result", {}).get("value")

        await manda("Emulation.setDeviceMetricsOverride", width=LARGO, height=ALTO, deviceScaleFactor=1, mobile=False)
        await manda("Emulation.setDefaultBackgroundColorOverride", color={"r": 0, "g": 0, "b": 0, "a": 0})
        await manda("Page.navigate", url=url)
        fine = time.time() + 90
        while time.time() < fine:
            stato = await valuta("JSON.stringify({p: !!window.pronto, e: window.errore || ''})")
            if stato:
                d = json.loads(stato)
                if d["e"]:
                    raise RuntimeError("la pagina dei fotogrammi: " + d["e"][:300])
                if d["p"]:
                    break
            await asyncio.sleep(0.3)
        else:
            raise RuntimeError("il modello non si carica")
        import base64

        info = {"largo": LARGO, "alto": ALTO, "pose": {}}
        for nome, (quanti, fps) in POSE.items():
            for i in range(quanti):
                f = i / quanti if nome != "alzati" else i / (quanti - 1)
                dati = json.loads(await valuta(f"JSON.stringify(window.fai('{nome}', {f:.5f}))") or "null")
                if not dati:
                    raise RuntimeError("fotogramma vuoto")
                info["linea"] = dati["linea"]
                foto = await manda("Page.captureScreenshot", format="png",
                                   clip={"x": 0, "y": 0, "width": LARGO, "height": ALTO, "scale": 1})
                (uscita / f"{nome}_{i:03d}.png").write_bytes(base64.b64decode(foto["data"]))
            info["pose"][nome] = {"fotogrammi": quanti, "fps": fps}
        (uscita / "info.json").write_text(json.dumps(info), encoding="utf-8")


def prepara(indirizzo: str = "http://127.0.0.1:8000", forza: bool = False) -> Path | None:
    """Disegna i fotogrammi del modello attuale (se mancano o se forza). Ci vogliono circa 20-40 secondi."""
    f = firma()
    if not f:
        return None
    pronta = pronte()
    if pronta and not forza:
        return pronta
    browser = _browser()
    if not browser:
        log.warning("Figura sulla barra: nessun browser per disegnarla")
        return None
    url_vrm = f"/static/volto/{urllib.parse.quote(aspetto.modello_barra().name)}"
    CARTELLA.mkdir(parents=True, exist_ok=True)
    temporanea = CARTELLA / f"_in_corso_{os.getpid()}"
    shutil.rmtree(temporanea, ignore_errors=True)
    temporanea.mkdir()
    porta = _porta_libera()
    profilo = CARTELLA / "_browser"
    proc = subprocess.Popen([browser, "--headless=new", f"--remote-debugging-port={porta}", f"--user-data-dir={profilo}",
                             f"--window-size={LARGO},{ALTO}", "--no-first-run", "--mute-audio", "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000)
    inizio = time.time()
    try:
        url = f"{indirizzo}/static/hud_figura.html?w={LARGO}&h={ALTO}&m={urllib.parse.quote(url_vrm, safe='')}"
        asyncio.run(_disegna(url, temporanea, porta))
        destinazione = CARTELLA / f
        shutil.rmtree(destinazione, ignore_errors=True)
        temporanea.rename(destinazione)
        for vecchia in CARTELLA.iterdir():  # i fotogrammi dei modelli di prima non servono più
            if vecchia.is_dir() and vecchia.name.startswith("v") and vecchia != destinazione:
                shutil.rmtree(vecchia, ignore_errors=True)
        log.info("Figura sulla barra: fotogrammi pronti in %.0f s", time.time() - inizio)
        return destinazione
    except Exception as e:  # noqa: BLE001 - senza fotogrammi resta la sfera di sempre
        log.warning("Figura sulla barra non disegnata: %s", e)
        shutil.rmtree(temporanea, ignore_errors=True)
        return None
    finally:  # il browser invisibile e i suoi processi figli
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, creationflags=0x08000000)
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            proc.kill()

