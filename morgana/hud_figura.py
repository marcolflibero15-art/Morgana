"""I fotogrammi già pronti della figura piccola di Morgana per la barra delle app (l'HUD). Di solito la figura viva è disegnata
dal vivo (hud_viva.py): questi servono durante una partita (anche sopra al gioco, sopra_lei.py), nei primi secondi e sui PC
che dal vivo non ce la fanno. È sempre la figura viva (web/avatar_vivo.js): a mezzo busto, spunta da dietro la barra o da
dietro il bordo di una finestra, parla, ascolta, pensa, e si vede quello che prova.
Chi ha scelto il 3D vede il suo modello (il file .vrm in web/volto) in alcune pose: seduta, mentre parla, mentre ascolta, mentre pensa guardando in su, mentre saluta,
mentre dondola le gambe, mentre si alza e mentre cammina. Li disegna una volta sola un browser invisibile (la pagina web/hud_figura.html, con lo stesso
aspetto della finestra) e si tengono in %LOCALAPPDATA%\\Morgana\\hud_figura: l'HUD poi li mostra come una
piccola animazione, leggera per il PC. Si rifanno da soli quando cambia il disegno o il modello."""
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
# la figura viva: quelle con «_s» sono già girate dall'altra parte (hanno lettere o note, che allo specchio si leggono male);
# UNA_VOLTA: si fanno una volta e poi torna com'era
POSE_VIVA = {"riposo": (48, 12), "parla": (24, 12), "ascolta": (30, 10), "pensa": (30, 10), "saluta": (32, 12), "guarda": (36, 12),
             "occhiolino": (22, 12), "felice": (24, 12), "affetto": (30, 12), "arrabbiata": (24, 12), "assonnata": (40, 10),
             "assonnata_s": (40, 10), "sorpresa": (22, 12), "confusa": (30, 12), "triste": (30, 10), "imbarazzata": (24, 12),
             "musica": (24, 12), "musica_s": (24, 12), "curiosa": (24, 12), "curiosa_s": (24, 12), "idea": (26, 12),
             "vittoria": (30, 12), "risata": (24, 12), "innamorata": (30, 12), "entusiasta": (24, 12), "furba": (26, 12), "orgogliosa": (24, 10),
              "offesa": (24, 10), "furiosa": (20, 12), "piange": (24, 12), "spaventata": (20, 12), "stordita": (30, 12)}
UNA_VOLTA = {"saluta", "guarda", "occhiolino", "sorpresa", "idea", "vittoria"}
LARGO_VIVA, ALTO_VIVA = 400, 420
VERSIONE_VIVA = 3
# piccola sul bordo, seduta (con le gambe che pendono sotto la linea) o in piedi: le stesse pose. Larghezza, altezza, dove passa il
# bordo, versione; la scala è quella di hud.VistaSeduta
PICCOLE = {"seduta": (310, 514, 333, 3), "piedi": (310, 576, 571, 2)}


def pronta():
    """La cartella dei fotogrammi di adesso, se ci sono già."""
    f = firma()
    c = CARTELLA / f if f else None
    return c if c and (c / "info.json").exists() else None


def e_viva() -> bool:
    return bool(aspetto.viva_pronta()) and aspetto.interfaccia()["forma"] == "viva"


def firma(posa: str = "") -> str | None:
    if posa:
        return f"{posa[0]}{PICCOLE[posa][3]}-{posa}-{aspetto.corpo_pronto()}" if e_viva() and aspetto.corpo_pronto() else None
    if e_viva():
        return f"v{VERSIONE_VIVA}-viva-{aspetto.viva_pronta()}"
    vrm = aspetto.modello_barra()
    if not vrm:
        return None
    st = vrm.stat()
    return f"v{VERSIONE}-{vrm.stem}-{int(st.st_mtime)}-{st.st_size}".replace(" ", "_")


def pronte(posa: str = "") -> Path | None:
    """La cartella con i fotogrammi del modello attuale (o di lei piccola, «seduta» o in «piedi»), se ci sono già."""
    f = firma(posa)
    cartella = CARTELLA / f if f else None
    return cartella if cartella and (cartella / "info.json").is_file() else None


def di_prima() -> Path | None:
    """I fotogrammi già fatti dello stesso modello con le pose di una versione passata: vanno bene finché si disegnano
    quelli nuovi."""
    f = firma()
    if not f:
        return None
    # della figura viva va bene anche il disegno di prima: è sempre lei, e non si torna alla sfera mentre si rifanno
    modello, viva = f.split("-", 1)[1], e_viva()
    vecchie = [c for c in CARTELLA.glob("v*-*") if (c / "info.json").is_file()
               and (("-viva-" in c.name) if viva else c.name.split("-", 1)[1] == modello)]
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


async def _disegna(url: str, uscita: Path, porta: int, viva: bool = False, posa: str = ""):
    import base64

    import websockets

    LARGO, ALTO, POSE = (LARGO_VIVA, ALTO_VIVA, POSE_VIVA) if viva else _MISURE_3D  # noqa: N806
    if posa:
        LARGO, ALTO = PICCOLE[posa][:2]  # noqa: N806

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
        info = {"largo": LARGO, "alto": ALTO, "pose": {}}
        if viva:
            info.update(tipo="viva", estensione="webp")
        if posa:
            info[posa] = True
        for nome, (quanti, fps) in POSE.items():
            for i in range(quanti):
                f = i / quanti if nome != "alzati" else i / (quanti - 1)
                dati = json.loads(await valuta(f"JSON.stringify(window.fai('{nome}', {f:.5f}, {quanti / fps:.4f}))") or "null")
                if not dati:
                    raise RuntimeError("fotogramma vuoto")
                info["linea"] = PICCOLE[posa][2] if posa else dati["linea"]
                if viva:  # la pagina dà già l'immagine, con la sua trasparenza
                    (uscita / f"{nome}_{i:03d}.webp").write_bytes(base64.b64decode(dati["foto"].split(",", 1)[1]))
                    continue
                foto = await manda("Page.captureScreenshot", format="png",
                                   clip={"x": 0, "y": 0, "width": LARGO, "height": ALTO, "scale": 1})
                (uscita / f"{nome}_{i:03d}.png").write_bytes(base64.b64decode(foto["data"]))
            info["pose"][nome] = {"fotogrammi": quanti, "fps": fps, **({"una": True} if viva and nome in UNA_VOLTA else {})}
        (uscita / "info.json").write_text(json.dumps(info), encoding="utf-8")


_MISURE_3D = (LARGO, ALTO, POSE)


def prepara(indirizzo: str = "http://127.0.0.1:8000", forza: bool = False, posa: str = "") -> Path | None:
    """Disegna i fotogrammi del modello attuale, o di lei piccola, «seduta» o in «piedi» (se mancano o se forza). Ci vogliono circa 20-40
    secondi."""
    f = firma(posa)
    if not f:
        return None
    pronta = pronte(posa)
    if pronta and not forza:
        return pronta
    browser = _browser()
    if not browser:
        log.warning("Figura sulla barra: nessun browser per disegnarla")
        return None
    viva = e_viva()
    url_vrm = "" if viva else f"/static/volto/{urllib.parse.quote(aspetto.modello_barra().name)}"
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
        url = (f"{indirizzo}/static/hud_figura.html?w={PICCOLE[posa][0]}&h={PICCOLE[posa][1]}&tipo=viva&posa={posa}" if posa else
               f"{indirizzo}/static/hud_figura.html?w={LARGO_VIVA}&h={ALTO_VIVA}&tipo=viva" if viva else
               f"{indirizzo}/static/hud_figura.html?w={LARGO}&h={ALTO}&m={urllib.parse.quote(url_vrm, safe='')}")
        asyncio.run(_disegna(url, temporanea, porta, viva, posa))
        destinazione = CARTELLA / f
        shutil.rmtree(destinazione, ignore_errors=True)
        temporanea.rename(destinazione)
        for vecchia in CARTELLA.iterdir():  # i fotogrammi di prima non servono più (quelli dell'altro aspetto restano)
            if (vecchia.is_dir() and vecchia.name.startswith(posa[0] if posa else "v") and vecchia != destinazione
                    and (posa or ("-viva-" in vecchia.name) == viva)):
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

