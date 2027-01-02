"""Le migliorie: Morgana aggiunge da sola pezzi nuovi alla sua finestra, quando l'utente glieli chiede.

Due tipi: le decorazioni (le luci di Natale, la neve, un bagliore: stanno sopra la finestra senza coprire niente e senza
prendere i clic) e i riquadri (un contatore, un calendario, un conto alla rovescia: una scheda che si sposta).
Come nasce una miglioria:
1. guarda se c'è già (tra quelle installate e quelle pronte di serie);
2. se no la progetta e la scrive il cervello online, in un file HTML solo;
3. la prova davvero, in un browser invisibile: si apre senza errori? si vede? è fluida? salva? va anche stretta?
4. la mostra (con la foto e l'esito delle prove) e la installa solo con il sì dell'utente.
Il codice di Morgana non viene mai toccato, e una miglioria non può fare danni: gira in un riquadro isolato (per il
browser è un sito estraneo), senza internet, senza i dati e i comandi di Morgana. L'unica cosa che le è permessa è
salvare i suoi dati (es. a quanto è arrivato il contatore)."""
import asyncio
import base64
import io
import json
import logging
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

from . import config, crescita, limiti, llm, ricordi

log = logging.getLogger("morgana.migliorie")
CARTELLA = config.DATI / "migliorie"
DI_SERIE = config.WEB / "migliorie"
MASSIMO_HTML, MASSIMO_DATI, MASSIME = 60_000, 60_000, 24
TENTATIVI = 3
SENZA_FINESTRA = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
# il recinto: niente rete, niente altri siti, niente dati di Morgana. Vale come intestazione della pagina
RECINTO = ("sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
           "img-src data: blob:; media-src data: blob:; font-src data:; form-action 'none'; base-uri 'none'")
PASSI = ("Guardo se c'è già", "La progetto", "Scrivo il codice", "La provo in una finestra nascosta")
CERVELLI = "gemini2,gemini,gemini3"


class Problema(Exception):
    """Un motivo da dire all'utente così com'è."""


# Quelle di serie: già scritte e provate, si accendono in un attimo. parole: come le chiede; fino: per quanto restano
PRONTE = {
    "luci": {"nome": "Luci di Natale", "icona": "🎄", "tipo": "decorazione", "fino": "epifania",
             "descrizione": "Un filo di lucine colorate attorno alla finestra.",
             "parole": r"luc(i|ine) (di|per) natale|luminarie|lucine|addobb\w*|decorazion\w* (di|per) natale|(atmosfera|tema) natalizi"},
    "neve": {"nome": "Neve", "icona": "❄️", "tipo": "decorazione", "fino": "epifania",
             "descrizione": "Fiocchi di neve che scendono piano.",
             "parole": r"\bneve\b|nevic\w*|fiocchi"},
    "bagliore": {"nome": "Bagliore", "icona": "🌟", "tipo": "decorazione", "fino": "",
                 "descrizione": "Un bagliore colorato lungo i bordi, che respira piano.",
                 "parole": r"bagliore|alone|luce (rossa|verde|blu|viola|rosa|gialla|arancione|bianca|azzurra)|bordo luminoso"},
    "calendario": {"nome": "Calendario", "icona": "📅", "tipo": "riquadro", "fino": "", "larga": 300, "alta": 316,
                   "descrizione": "Il mese, con i giorni che si possono segnare.",
                   "parole": r"calendario"},
    "contatore": {"nome": "Contatore", "icona": "💧", "tipo": "riquadro", "fino": "", "larga": 260, "alta": 230,
                  "descrizione": "Conta quello che vuoi ogni giorno (bicchieri d'acqua, pagine, flessioni) e tiene la settimana.",
                  "parole": r"contatore|conta (i|le|gli|quant)|bicchieri d.acqua|quanta acqua"},
    "abitudini": {"nome": "Abitudini", "icona": "✅", "tipo": "riquadro", "fino": "", "larga": 320, "alta": 300,
                  "descrizione": "Le abitudini di ogni giorno da spuntare, con i giorni di fila.",
                  "parole": r"abitudin\w*|habit"},
    "attesa": {"nome": "Conto alla rovescia", "icona": "⏳", "tipo": "riquadro", "fino": "", "larga": 300, "alta": 200,
               "descrizione": "Quanto manca a un giorno che aspetti.",
               "parole": r"conto alla rovescia|quant\w* (giorni )?manca\w* (a|al|alla|per)\b"},
}
COLORI = {"ross": "#ff2d3f", "verd": "#22e07a", "blu": "#3b7bff", "azzurr": "#4cc9ff", "viol": "#a855f7", "ros": "#ff5cc8",
          "giall": "#ffd23f", "arancion": "#ff8a1f", "bianc": "#ffffff", "dorat": "#ffc145", "oro": "#ffc145"}

lavoro: dict | None = None  # quella che sta costruendo adesso: {"id", "nome", "passo", "righe", ...}
_compito: asyncio.Task | None = None


# --- Sul disco -------------------------------------------------------------------------------------------------------
def _scheda(uno: str) -> dict | None:
    if not re.fullmatch(r"[a-z0-9_]{1,48}", uno or ""):
        return None
    try:
        dati = json.loads((CARTELLA / uno / "scheda.json").read_text(encoding="utf-8"))
        return dati if isinstance(dati, dict) else None
    except (OSError, ValueError):
        return None


def _scrivi(scheda: dict):
    cartella = CARTELLA / scheda["id"]
    cartella.mkdir(parents=True, exist_ok=True)
    (cartella / "scheda.json").write_text(json.dumps(scheda, ensure_ascii=False, indent=1), encoding="utf-8", newline="")


def tutte(dove: str = "finestra") -> list[dict]:
    """Le migliorie sul PC (o quelle dell'app del telefono), dalla più nuova. Quelle arrivate alla loro scadenza si spengono da sole."""
    schede = []
    for d in CARTELLA.glob("*/scheda.json") if CARTELLA.exists() else ():
        s = _scheda(d.parent.name)
        if not s or s.get("dove", "finestra") != dove:
            continue
        if s["stato"] == "installata" and s.get("fino") and s["fino"] < date.today().isoformat():
            s["stato"] = "spenta"
            _scrivi(s)
        schede.append(s)
    return sorted(schede, key=lambda s: s.get("creata", 0), reverse=True)


def installate(dove: str = "finestra") -> list[dict]:
    return [s for s in tutte(dove) if s["stato"] == "installata"]


def pagina(uno: str) -> str | None:
    s = _scheda(uno)
    if not s:
        return None
    try:
        return componi((CARTELLA / uno / "modulo.html").read_text(encoding="utf-8"), s.get("opzioni") or {}, dati(uno))
    except OSError:
        return None


def dati(uno: str) -> dict:
    try:
        d = json.loads((CARTELLA / uno / "dati.json").read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def salva_dati(uno: str, valori) -> bool:
    if not _scheda(uno) or not isinstance(valori, dict):
        return False
    testo = json.dumps(valori, ensure_ascii=False)
    if len(testo) > MASSIMO_DATI:
        return False
    file = CARTELLA / uno / "dati.json"
    nuovo = file.with_suffix(".nuovo")
    nuovo.write_text(testo, encoding="utf-8", newline="")
    nuovo.replace(file)
    return True


# --- La pagina di una miglioria -----------------------------------------------------------------------------------------
# Quello che trova già pronto chi la scrive (web/su_misura_testa.html, la stessa per la finestra e per l'app del telefono): i colori
# di Morgana (variabili CSS) e l'oggetto `morgana` per ritrovare e salvare i suoi dati. Il resto del mondo non esiste: la pagina è
# chiusa nel recinto.
def _testa() -> str:
    return (config.WEB / "su_misura_testa.html").read_text(encoding="utf-8")



def _in_pagina(valore) -> str:
    """Un oggetto dentro uno <script>: niente che lo possa chiudere prima del tempo."""
    return json.dumps(valore, ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", "").replace("\u2029", "")


def componi(html: str, opzioni: dict | None = None, valori: dict | None = None) -> str:
    return (_testa().replace("__RECINTO__", RECINTO.split("; ", 1)[1]).replace("__DATI__", _in_pagina(valori or {})).replace("__OPZIONI__", _in_pagina(opzioni or {}))
            + html + "\n</body></html>")


# --- Le prove ----------------------------------------------------------------------------------------------------------
_FUORI = re.compile(r"""(?:src|href|action)\s*=\s*["']?\s*(?:https?:)?//|url\(\s*["']?\s*(?:https?:)?//|@import|"""
                    r"""\bfetch\s*\(|XMLHttpRequest|WebSocket|EventSource|sendBeacon|importScripts|\bimport\s*\(|"""
                    r"""window\.open|(?:top|parent)\s*\.\s*(?:location|document)|document\.cookie|localStorage|"""
                    r"""sessionStorage|indexedDB|\beval\s*\(|new\s+Function""", re.I)
# nell'app del telefono in più: non si sposta in un'altra pagina e non cerca il ponte con il telefono
_FUORI_APP = re.compile(r"""\blocation\s*(?:=|\.|\[)|MorganaApp|__morganaChiave|<\s*(?:iframe|object|embed|base|link|form\s[^>]*action)""", re.I)
# la pagina che ospita la miglioria durante le prove: raccoglie quello che racconta
_BANCO = """<!doctype html><meta charset=utf-8><style>html,body{margin:0;height:100%;background:#0b0716;overflow:hidden}
iframe{border:0;display:block;background:transparent}</style><body><script>
window.esito={errori:[],vietati:[],salvati:null,pronta:0,esame:null,toccata:0};
addEventListener('message',(e)=>{const d=e.data;if(!d||!d.morgana)return;const s=window.esito;
if(d.fai==='errore')s.errori.push(d.testo);else if(d.fai==='vietato')s.vietati.push(d.testo);
else if(d.fai==='salva')s.salvati=d.dati;else if(d.fai==='pronta')s.pronta++;else if(d.fai==='esame')s.esame=d;else if(d.fai==='toccata')s.toccata++});
window.apri=(html,w,h)=>{document.querySelectorAll('iframe').forEach((f)=>f.remove());window.esito={errori:[],vietati:[],salvati:null,pronta:0,esame:null,toccata:0};
const f=document.createElement('iframe');f.setAttribute('sandbox','allow-scripts');f.style.width=w+'px';f.style.height=h+'px';f.srcdoc=html;document.body.append(f)};
window.esamina=(tocco)=>document.querySelector('iframe').contentWindow.postMessage({esame:1,tocco},'*');
window.tocca=()=>document.querySelector('iframe').contentWindow.postMessage({tocca:1},'*');
</script>"""


class _Browser:
    """Un browser senza finestra, comandato riga per riga (serve solo alle prove)."""

    def __init__(self):
        self.proc = self.ws = None
        self.numero = 0
        self.profilo = CARTELLA / f"_prove_{uuid.uuid4().hex[:12]}"

    async def __aenter__(self):
        import websockets

        from . import hud_figura

        browser = hud_figura._browser()
        if not browser:
            raise Problema("per provarla mi serve il browser di Windows, che non trovo")
        porta = hud_figura._porta_libera()
        self.profilo.mkdir(parents=True, exist_ok=True)
        banco = self.profilo / "banco.html"
        banco.write_text(_BANCO, encoding="utf-8", newline="")
        self.proc = subprocess.Popen(
            [browser, "--headless=new", f"--remote-debugging-port={porta}", "--no-first-run", "--mute-audio",
             "--window-size=1280,800", "--disable-extensions", "--host-resolver-rules=MAP * ~NOTFOUND",  # nemmeno la rete
             f"--user-data-dir={self.profilo}", banco.as_uri()],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=SENZA_FINESTRA)
        try:
            indirizzo = None
            for _ in range(80):
                try:
                    pagine = json.loads(await asyncio.to_thread(
                        lambda: urllib.request.urlopen(f"http://127.0.0.1:{porta}/json", timeout=2).read()))
                    indirizzo = next(p["webSocketDebuggerUrl"] for p in pagine if p.get("type") == "page")
                    break
                except Exception:  # noqa: BLE001 - si sta ancora avviando
                    await asyncio.sleep(0.2)
            if not indirizzo:
                raise Problema("la finestra nascosta per le prove non si è aperta")
            self.ws = await websockets.connect(indirizzo, max_size=60_000_000, compression=None)
            await self.manda("Page.enable")
            for _ in range(40):
                if await self.js("typeof apri") == "function":
                    break
                await asyncio.sleep(0.1)
        except BaseException:
            await self.__aexit__()
            raise
        return self

    async def __aexit__(self, *_):
        if self.ws:
            await self.ws.close()
        if self.proc:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.proc.pid)], capture_output=True, creationflags=SENZA_FINESTRA)
            await asyncio.to_thread(self.proc.wait)
        for _ in range(6):  # il browser lascia i suoi file un attimo dopo
            shutil.rmtree(self.profilo, ignore_errors=True)
            if not self.profilo.exists():
                break
            await asyncio.sleep(0.4)

    async def manda(self, metodo: str, **par) -> dict:
        self.numero += 1
        mio = self.numero
        await self.ws.send(json.dumps({"id": mio, "method": metodo, "params": par}))
        while True:
            m = json.loads(await asyncio.wait_for(self.ws.recv(), 25))
            if m.get("id") == mio:
                if "error" in m:
                    raise RuntimeError(m["error"].get("message"))
                return m.get("result") or {}

    async def js(self, codice: str):
        r = await self.manda("Runtime.evaluate", expression=codice, returnByValue=True, awaitPromise=True)
        return (r.get("result") or {}).get("value")

    async def misura(self, w: int, h: int):
        await self.manda("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=False)

    async def foto(self) -> bytes:
        return base64.b64decode((await self.manda("Page.captureScreenshot", format="png"))["data"])

    async def clic(self, x: float, y: float):
        for tipo in ("mousePressed", "mouseReleased"):
            await self.manda("Input.dispatchMouseEvent", type=tipo, x=x, y=y, button="left", clickCount=1)

    async def apri(self, html: str, w: int, h: int, esame: bool = True, tocco: int = 24) -> dict:
        await self.js(f"apri({_in_pagina(html)}, {w}, {h})")
        fine = time.time() + 6
        while time.time() < fine and not await self.js("esito.pronta"):
            await asyncio.sleep(0.1)
        await asyncio.sleep(0.6)  # il tempo di disegnarsi
        if esame:
            await self.js(f"esamina({tocco})")
            fine = time.time() + 5
            while time.time() < fine and not await self.js("!!esito.esame"):
                await asyncio.sleep(0.15)
        return await self.js("esito")


def _coperto(foto: bytes, riquadro=None) -> float:
    """Quanta parte della foto (o del riquadro: sinistra, sopra, destra, sotto, da 0 a 1) non è il fondo vuoto."""
    import numpy as np
    from PIL import Image

    a = np.asarray(Image.open(io.BytesIO(foto)).convert("RGB")).astype(int)
    if riquadro:
        h, w = a.shape[:2]
        x0, y0, x1, y1 = riquadro
        a = a[int(h * y0):int(h * y1), int(w * x0):int(w * x1)]
    return float((np.abs(a - np.array([11, 7, 22])).max(axis=2) > 14).mean())


async def prova(html: str, tipo: str, larga: int, alta: int, opzioni: dict | None = None,
                avanza=None) -> tuple[list[dict], bytes | None]:
    """Le prove, una per una: [{"cosa", "ok", "perche"}] e la foto. Si ferma presto se nemmeno si apre."""
    esiti: list[dict] = []

    async def segna(cosa: str, ok: bool, perche: str = ""):
        esiti.append({"cosa": cosa, "ok": bool(ok), "perche": "" if ok else perche[:300]})
        if avanza:
            await avanza(esiti)
        return ok

    decorazione, app = tipo == "decorazione", tipo == "scheda"
    tocco = 38 if app else 24  # col dito servono tasti più grandi
    await segna("È leggera", len(html.encode("utf-8")) <= MASSIMO_HTML, f"il file supera {MASSIMO_HTML // 1000} KB")
    fuori = _FUORI.search(html) or (_FUORI_APP.search(html) if app else None)
    if not await segna("Non prova a uscire dal suo recinto", not fuori,
                       f"usa «{fuori.group(0).strip()[:60]}», che qui è vietato: niente rete, niente altri file, per salvare "
                       "c'è solo morgana.salva()" if fuori else ""):
        return esiti, None
    w, h = (1280, 800) if decorazione else (larga, alta)
    intera = componi(html, opzioni)
    async with _Browser() as b:
        await b.misura(w, h)
        vuota = await b.foto()
        e = await b.apri(intera, w, h, tocco=tocco)
        if not await segna("Si apre senza errori", e["pronta"] and not e["errori"],
                           "; ".join(e["errori"][:3]) or "la pagina non finisce di caricarsi"):
            return esiti, None
        await segna("Non chiede niente a internet", not e["vietati"], "; ".join(e["vietati"][:3]))
        foto = await b.foto()
        x = e.get("esame") or {}
        piena = _coperto(foto)
        await segna("Si vede davvero", foto != vuota and piena > (0.0015 if decorazione else 0.03),
                    "sullo schermo non compare quasi niente (testo chiaro, il fondo della finestra è scuro)")
        await segna("È fluida", x.get("fps", 0) >= 24 and x.get("buco", 999) < 350,
                    f"{x.get('fps', 0)} fotogrammi al secondo, blocco più lungo {x.get('buco', '?')} ms: alleggerisci")
        if decorazione:
            centro = _coperto(foto, (0.25, 0.25, 0.75, 0.75))
            await segna("Lascia libero il centro", centro < 0.3, f"copre il {centro:.0%} del centro: tienila sui bordi")
            await segna("Non ha tasti", not x.get("tasti"), "una decorazione non prende i clic: niente tasti né campi")
        else:
            await segna("Il contenuto sta tutto nel riquadro", x.get("largo", 9) <= 2 and x.get("alto", 9) <= 4,
                        f"esce di {max(0, x.get('largo', 0))} px di lato e {max(0, x.get('alto', 0))} px sotto (è {larga}×{alta})")
            await segna("I tasti si leggono e si toccano", not x.get("muti") and not x.get("piccoli"),
                        f"{x.get('muti', 0)} senza nome (serve aria-label), {x.get('piccoli', 0)} più piccoli di {tocco} px")
        # si usa: un clic su quello che c'è, senza rompere niente; se salva, alla riapertura ritrova tutto
        if x.get("tasti"):
            for fx, fy in ((0.5, 0.5), (0.5, 0.85), (0.85, 0.5), (0.15, 0.5), (0.85, 0.15)):
                await b.clic(w * fx, h * fy)
            await asyncio.sleep(0.5)
        if app:  # e poi si tocca tutto quello che c'è, con dei valori di prova nei campi
            await b.js("tocca()")
            fine = time.time() + 4
            while time.time() < fine and not await b.js("esito.toccata"):
                await asyncio.sleep(0.15)
            await asyncio.sleep(0.4)
        usata = await b.js("esito")
        await segna("Si usa senza errori", not usata["errori"], "; ".join(usata["errori"][:3]))
        ritrova = componi(html, opzioni, usata.get("salvati") or {})
        e2 = await b.apri(ritrova, w, h, esame=False)
        await segna("Riaperta, ritrova i suoi dati", e2["pronta"] and not e2["errori"], "; ".join(e2["errori"][:3]))
        sw, sh = (390, 760) if decorazione else (320 if app else max(220, int(larga * 0.85)), alta)
        await b.misura(sw, sh)
        e3 = await b.apri(intera, sw, sh)
        x3 = e3.get("esame") or {}
        await segna("Va bene anche stretta", not e3["errori"] and (decorazione or x3.get("largo", 9) <= 2),
                    "; ".join(e3["errori"][:2]) or f"in {sw} px esce di lato di {x3.get('largo')} px")
    return esiti, foto


# --- La scrittura --------------------------------------------------------------------------------------------------------
_REGOLE = """Scrivi una piccola aggiunta per la finestra di Morgana, un'assistente dal look scuro, viola e azzurro, elegante e
luminoso. È UN frammento HTML (niente <html>, <head>, <body>): <style>, i tag e uno <script>. Regole, tutte obbligatorie:
- tipo "decorazione": sta sopra tutta la finestra, che resta usabile. Disegna solo lungo i bordi (il centro libero), sfondo
  trasparente, nessun tasto, nessun testo, si adatta se la finestra cambia misura. Animazioni con CSS o un <canvas> leggero
  (al massimo 60 elementi in movimento, 30 fotogrammi al secondo);
- tipo "riquadro": una scheda larga {larga} e alta {alta} pixel, che deve contenere tutto senza scorrere; usa larghezze in
  percentuale (può diventare più stretta). Riempi bene lo spazio: niente schede quasi vuote. Titolo piccolo in alto;
- testi in italiano semplice, corti. Date in italiano, la settimana comincia di lunedì. Usa la data vera (new Date());
- colori: usa le variabili CSS già pronte --accento, --accento2, --testo, --tenue, --sfondo, --riga. Il fondo della pagina è
  trasparente e sotto è scuro: il testo è chiaro;
- tasti alti almeno 30 px, ognuno con il testo o con aria-label;
- per ricordare qualcosa: leggi `morgana.dati` (oggetto, {{}} la prima volta) e chiama `morgana.salva(oggetto)` a ogni cambio.
  Mai localStorage. Con dati vuoti deve funzionare lo stesso e mostrare subito qualcosa di utile;
- vietati: internet, immagini o librerie esterne, fetch, import, eval, finestre nuove, alert. Le icone sono emoji o SVG scritto
  nel codice;
- niente dati inventati: se serve un'informazione che non hai, falla scrivere all'utente dentro il riquadro;
- codice corto e pulito, meno di 250 righe, senza commenti."""
_PROGETTO = """L'utente ha chiesto a Morgana: «{richiesta}»
Decidi come farla. Rispondi SOLO con questo JSON:
{{"si_puo": true, "nome": "2-3 parole", "icona": "un'emoji", "tipo": "decorazione" oppure "riquadro", "larga": 240-420,
"alta": 160-420, "descrizione": "una frase: cosa fa, per l'utente", "progetto": "4-6 righe: cosa si vede, cosa si tocca, cosa ricorda"}}
Un'aggiunta non può: usare internet, leggere email, agenda o file, comandare il PC o la casa, parlare. Se quello che chiede
non si può fare senza una di queste cose, rispondi {{"si_puo": false, "perche": "una frase semplice", "per_il_pc": true se invece può farla una funzione che legge pagine pubbliche di
internet o lavora su un file, anche ogni giorno, altrimenti false}}. Lo stesso (con per_il_pc false) se è fuori dalla legge o a danno di
qualcuno (spiare, ingannare, documenti falsi, opere o marchi altrui copiati)."""


async def _cervello(messaggi: list, massimo: int) -> str:
    msg, chi = await llm.chat(messaggi, max_token=massimo, temperatura=0.3, preferisci=CERVELLI, attesa=180, ragiona=True,
                              locale=False)
    log.info("Migliorie: ha risposto %s", chi)
    return msg.content or ""


def _json(testo: str) -> dict:
    m = re.search(r"\{.*\}", testo, re.S)
    try:
        d = json.loads(m.group(0)) if m else {}
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def _solo_html(testo: str) -> str:
    m = re.search(r"```(?:html)?\s*\n(.*?)```", testo, re.S)
    html = (m.group(1) if m else testo).strip()
    html = re.sub(r"(?is)<!doctype[^>]*>|</?(html|head|body)\b[^>]*>|<meta\b[^>]*>|<title>.*?</title>", "", html)
    return html.strip()


def _nome_libero(nome: str) -> str:
    import unicodedata

    base = unicodedata.normalize("NFKD", nome.lower()).encode("ascii", "ignore").decode()
    base = re.sub(r"[^a-z0-9]+", "_", base).strip("_")[:28] or "miglioria"
    uno, n = base, 2
    while (CARTELLA / uno).exists() or ricordi.scheda("migliorie", uno):
        uno, n = f"{base}_{n}", n + 1
    return uno


# --- Trovarle ------------------------------------------------------------------------------------------------------------
def _semplice(testo: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w' ]+", " ", (testo or "").lower())).strip()


def trova(nome: str, tra: list[dict] | None = None) -> dict | None:
    """Quella di cui parla («le luci», «il contatore dell'acqua», «quella nuova»)."""
    schede, q = tra if tra is not None else tutte(), _semplice(nome)
    if not schede:
        return None
    if not q or re.search(r"\b(ultima|nuova|quella|questa|la|lo)$", q):
        return schede[0]
    for s in schede:
        if q in (_semplice(s["nome"]), s["id"]):
            return s
    for s in schede:
        serie = PRONTE.get(s.get("serie") or "")
        if serie and re.search(serie["parole"], q):
            return s
    parole = {p[:5] for p in q.split() if len(p) > 3}
    voti = [(len(parole & {p[:5] for p in _semplice(f"{s['nome']} {s['descrizione']} {s.get('richiesta', '')}").split()
                           if len(p) > 3}), s) for s in schede]
    voto, s = max(voti, key=lambda v: v[0])
    return s if voto else None


def _di_serie(richiesta: str) -> str | None:
    q = _semplice(richiesta)
    trovate = [k for k, v in PRONTE.items() if re.search(v["parole"], q)]
    # una richiesta con dettagli suoi («un calendario con i turni di lavoro») non è quella di serie
    return trovate[0] if trovate and len(q.split()) <= 14 else None


def _fino(regola: str, detta: str = "") -> str:
    """La data (AAAA-MM-GG) fino a cui resta accesa; vuota: sempre."""
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", detta or ""):
        return detta
    oggi = date.today()
    if regola == "epifania":
        return date(oggi.year + (1 if oggi.month > 1 or oggi.day > 6 else 0), 1, 6).isoformat() if oggi.month in (11, 12) \
            or (oggi.month == 1 and oggi.day <= 6) else (oggi + timedelta(days=7)).isoformat()
    return ""


# --- Il lavoro -------------------------------------------------------------------------------------------------------------
async def _avvisa():
    from . import avvisi

    await avvisi.invia_a_tutti({"tipo": "migliorie", **stato()})
    await avvisi.invia_a_tutti({"tipo": "app_su_misura", "lavoro": lavoro if (lavoro or {}).get("dove") == "telefono" else None})


def _per_la_pagina(s: dict) -> dict:
    return {k: s.get(k) for k in ("id", "nome", "icona", "tipo", "descrizione", "stato", "larga", "alta", "fino", "prove",
                                  "creata", "versione")} | {"foto": (CARTELLA / s["id"] / "foto.png").exists()}


def stato() -> dict:
    return {"elenco": [_per_la_pagina(s) for s in tutte()], "lavoro": lavoro if (lavoro or {}).get("dove") != "telefono" else None, "passi": PASSI,
            "serie": [{"id": k, **{c: v[c] for c in ("nome", "icona", "tipo", "descrizione")}} for k, v in PRONTE.items()]}


async def _passo(n: int, sotto: str = "", **altro):
    if lavoro is not None:
        lavoro.update(passo=n, sotto=sotto, **altro)
        await _avvisa()


def accendi_di_serie(chiave: str, richiesta: str = "", fino: str = "") -> dict:
    """Una di quelle già pronte: si installa subito (l'utente l'ha appena chiesta ed è già provata)."""
    p = PRONTE[chiave]
    opzioni = {}
    colore = next((v for k, v in COLORI.items() if re.search(rf"\b{k}", _semplice(richiesta))), None)
    if colore:
        opzioni["colore"] = colore
    gia = next((s for s in tutte() if s.get("serie") == chiave), None)
    via = None if gia else next((s for s in ricordi.elenco("migliorie") if s.get("serie") == chiave), None)
    if via:  # l'aveva messa via: torna quella, con quello che ci aveva scritto
        gia = ricordi.riporta("migliorie", via["id"], CARTELLA)
    s = gia or {"id": _nome_libero(p["nome"]), "serie": chiave, "creata": time.time(), "versione": 1}
    s.update({k: p.get(k) for k in ("nome", "icona", "tipo", "descrizione", "larga", "alta")})
    s.update(stato="installata", richiesta=richiesta[:300], fino=_fino(p["fino"], fino), prove=[],
             opzioni=opzioni or s.get("opzioni") or {}, versione=int(time.time()))
    _scrivi(s)
    (CARTELLA / s["id"] / "modulo.html").write_text((DI_SERIE / f"{chiave}.html").read_text(encoding="utf-8"),
                                                    encoding="utf-8", newline="")
    return s


async def costruisci(richiesta: str, da: dict | None = None, dove: str = "finestra", motivo: str = "") -> dict:
    """Progetta, scrive e prova. La lascia «pronta» (non installata). da: la miglioria da cambiare."""
    from . import app_su_misura

    app = dove == "telefono"
    await _passo(1)
    if da:
        progetto = {k: da.get(k) for k in ("nome", "icona", "tipo", "larga", "alta", "descrizione")}
        prima = (CARTELLA / da["id"] / "modulo.html").read_text(encoding="utf-8")
        consegna = (f"Questa è l'aggiunta «{da['nome']}» che c'è già:\n```html\n{prima}\n```\nCambiala così: «{richiesta}». "
                    "Il resto lascialo com'è e continua a leggere i dati già salvati. Riscrivila intera.")
    else:
        progetto = _json(await _cervello([{"role": "user", "content": app_su_misura.consegna("progetto", richiesta=richiesta) if app
                                          else _PROGETTO.format(richiesta=richiesta)}], 1500))
        if progetto.get("si_puo") is False and progetto.get("per_il_pc") is True:  # pagine di internet, controlli ripetuti: è una cosa da imparare
            from . import capacita

            detto = await capacita.impara(richiesta)
            raise Problema((detto or "qui sopra non ci sta, ma la imparo come funzione: ti avviso quando è pronta").rstrip("."))
        if progetto.get("si_puo") is False:
            raise Problema(str(progetto.get("perche") or "questa cosa non la posso costruire da sola")[:200])
        if app:
            progetto["tipo"], progetto["larga"] = "scheda", 390
        if progetto.get("tipo") not in ("scheda", "decorazione", "riquadro") or not progetto.get("nome"):
            raise Problema("non sono riuscita a progettarla: riprova spiegandomi meglio cosa vuoi vedere")
        consegna = (f"L'utente ha chiesto: «{richiesta}»\nTipo: {progetto['tipo']}. Nome: {progetto.get('nome')}.\n"
                    f"Progetto:\n{progetto.get('progetto', '')}")
    tipo = progetto["tipo"]
    larga, alta = (min(massimo, max(160 if app else 220, int(progetto.get(k) or v))) for k, v, massimo in (("larga", 300, 420), ("alta", 260, 560 if app else 420)))
    nome = str(progetto.get("nome") or "Novità")[:32]
    await _passo(2, str(progetto.get("descrizione") or ""), nome=nome, icona=str(progetto.get("icona") or "🧩")[:4])
    messaggi = [{"role": "system", "content": app_su_misura.consegna("regole", alta=alta) if app else _REGOLE.format(larga=larga, alta=alta)},
                {"role": "user", "content": consegna + "\nRispondi solo con il frammento, in un blocco ```html."}]
    html, prove, foto = "", [], None
    for giro in range(TENTATIVI):
        html = _solo_html(await _cervello(messaggi, 9000))
        if len(html) < 60:
            raise Problema("il cervello online non mi ha dato niente di buono: riprova tra poco")

        async def avanza(esiti):
            await _passo(3, f"{sum(e['ok'] for e in esiti)} prove superate", prove=list(esiti))

        await _passo(3, "la apro in una finestra nascosta", prove=[])
        prove, foto = await prova(html, tipo, larga, alta, None, avanza)
        rotte = [e for e in prove if not e["ok"]]
        if not rotte:
            break
        log.info("Migliorie: «%s», giro %d, da sistemare: %s", nome, giro + 1, [e["cosa"] for e in rotte])
        if giro < TENTATIVI - 1:
            await _passo(2, "sistemo quello che non andava", prove=prove)
            messaggi += [{"role": "assistant", "content": f"```html\n{html}\n```"},
                         {"role": "user", "content": "Provata: queste cose non vanno.\n" + "\n".join(
                             f"- {e['cosa']}: {e['perche']}" for e in rotte) + "\nRiscrivi il frammento intero corretto."}]
            del messaggi[2:-2]  # resta solo l'ultimo giro
    else:
        raise Problema(f"l'ho scritta ma non supera le prove («{next(e['cosa'] for e in prove if not e['ok'])}»): non te la "
                       "installo. Se me la spieghi in un altro modo ci riprovo")
    if app:  # le prove dicono che si apre e si usa; che i conti e i dati siano giusti lo dice una rilettura
        html, prove, foto = await _riletta(richiesta, html, prove, foto, tipo, larga, alta, messaggi[0])
    # quella cambiata resta accesa com'era finché l'utente non dice sì a quella nuova
    s = {"id": _nome_libero(nome), "nome": nome, "icona": str(progetto.get("icona") or "🧩")[:4], "tipo": tipo, "larga": larga,
         "alta": alta, "descrizione": str(progetto.get("descrizione") or "")[:200], "richiesta": richiesta[:300],
         "stato": "pronta", "creata": time.time(), "versione": int(time.time()), "fino": "", "prove": prove,
         "sostituisce": da["id"] if da else "", "dove": dove, "motivo": motivo[:240]}
    _scrivi(s)
    (CARTELLA / s["id"] / "modulo.html").write_text(html, encoding="utf-8", newline="")
    if foto:
        (CARTELLA / s["id"] / "foto.png").write_bytes(foto)
    return s


async def _riletta(richiesta: str, html: str, prove: list, foto, tipo: str, larga: int, alta: int, regole: dict) -> tuple:
    """Uno sguardo fresco al codice già provato: se trova difetti veri lo si riscrive una volta, e la versione nuova vale solo se passa le
    stesse prove. Senza un cervello libero resta quella provata."""
    from . import app_su_misura

    try:
        await _passo(3, "la rileggo per trovare errori nei conti e nei dati")
        r = _json(await _cervello([{"role": "user", "content": app_su_misura.consegna("rilettura", richiesta=richiesta, codice=html)}], 2500))
        difetti = [str(d)[:240] for d in (r.get("difetti") or []) if d][:6] if r.get("a_posto") is False else []
        if not difetti:
            return html, prove, foto
        log.info("Migliorie, riletta: %s", difetti)
        await _passo(2, "correggo quello che ho trovato rileggendola", prove=prove)
        nuovo = _solo_html(await _cervello([regole, {"role": "user", "content": f"L'utente ha chiesto: «{richiesta}»\n```html\n{html}\n```\nRileggendola ho trovato "
                                            "questi difetti:\n" + "\n".join(f"- {d}" for d in difetti) + "\nCorreggili e riscrivi il frammento intero, in un blocco ```html."}], 9000))
        await _passo(3, "la riprovo", prove=[])
        prove2, foto2 = await prova(nuovo, tipo, larga, alta)
        if len(nuovo) > 60 and all(e["ok"] for e in prove2):
            return nuovo, prove2, foto2
        log.info("Migliorie: la versione corretta non passa le prove, tengo quella di prima")
    except llm.NessunCervello:
        pass
    return html, prove, foto


def _pota(dove: str = "finestra"):
    """Non se ne accumulano: oltre un tot spariscono le più vecchie mai installate."""
    for s in [s for s in tutte(dove) if s["stato"] == "pronta"][6:]:
        metti_via(s["id"], "non l'hai mai messa", "lei")


async def installa_approvata(dati: dict) -> str:
    """Il «sì», dal PC o dal telefono."""
    try:
        s = installa(str(dati.get("id") or ""))
    except Problema as e:
        return f"Non l'ho messa: {e}."
    await _avvisa()
    return f"Fatto: «{s['nome']}» è nell'app del telefono." if s.get("dove") == "telefono" else f"Fatto: «{s['nome']}» è nella finestra."


def installa(uno: str) -> dict:
    from . import approvazioni

    s = _scheda(uno)
    if not s:
        raise Problema("non trovo più quella miglioria")
    app = s.get("dove") == "telefono"
    if s["stato"] != "installata" and len(installate(s.get("dove", "finestra"))) >= MASSIME:
        raise Problema("ne hai già tante installate: togline qualcuna prima")
    if s["stato"] == "pronta":  # costruita da lei: nel quaderno, e la domanda «la metto?» si chiude
        crescita.segna("telefono" if app else "finestra", s["nome"], s["descrizione"], s["icona"], s["id"])
        approvazioni.scorda("miglioria", id=uno)
    vecchia = _scheda(s.get("sostituisce") or "")
    if vecchia and s["stato"] == "pronta":  # la versione nuova eredita i dati e prende il posto della vecchia
        salva_dati(uno, dati(vecchia["id"]))
        _elimina(vecchia["id"])
        s["nome"] = vecchia["nome"]
        s.update({k: vecchia[k] for k in ("fissa", "usi", "ultimo", "dati_quando") if k in vecchia})
    s.update(stato="installata", sostituisce="", versione=int(time.time()))
    if s.get("fino") and s["fino"] < date.today().isoformat():
        s["fino"] = _fino(PRONTE.get(s.get("serie") or "", {}).get("fino", ""))
    _scrivi(s)
    return s


def spegni(uno: str) -> dict:
    s = _scheda(uno)
    if not s:
        raise Problema("non trovo quella miglioria")
    s.update(stato="spenta", spenta=time.time())
    _scrivi(s)
    return s


def _elimina(uno: str):
    """Solo per quella vecchia, quando la versione nuova ha già preso il suo posto e i suoi dati."""
    if _scheda(uno):
        shutil.rmtree(CARTELLA / uno, ignore_errors=True)


def metti_via(uno: str, perche: str = "", chi: str = "lui") -> dict | None:
    """Fuori dall'elenco ma non persa: il pezzo e quello che ci è stato scritto dentro restano nel cassetto (ricordi.py)."""
    s = _scheda(uno)
    if not s:
        return None
    approvazioni_da_chiudere(uno)
    return ricordi.metti_via("migliorie", CARTELLA / uno, perche, chi)


def approvazioni_da_chiudere(uno: str):
    from . import approvazioni

    approvazioni.scorda("miglioria", id=uno)


def ricordata(testo: str, dove: str = "finestra") -> dict | None:
    return ricordi.trova("migliorie", testo, [s for s in ricordi.elenco("migliorie") if s.get("dove", "finestra") == dove])


def riporta(uno: str) -> dict:
    """Una messa via torna dov'era, accesa, con i suoi dati."""
    s = ricordi.scheda("migliorie", uno)
    if not s:
        raise Problema("quella non la trovo più")
    if len(installate(s.get("dove", "finestra"))) >= MASSIME:
        raise Problema("ne hai già tante installate: togline qualcuna prima")
    s = ricordi.riporta("migliorie", uno, CARTELLA)
    s.update(stato="spenta", sostituisce="")
    _scrivi(s)
    return installa(s["id"])


def comincia(richiesta: str, da: dict | None = None, dove: str = "finestra", subito: bool = False, motivo: str = ""):
    """Il lavoro va in sottofondo: Morgana intanto ascolta e risponde, e alla fine avvisa. dove: «finestra» o «telefono» (l'app).
    subito: l'utente ha già detto sì prima, quindi se passa le prove la mette senza richiederlo."""
    global lavoro, _compito
    perche_no = limiti.vietato(richiesta)
    if perche_no:
        raise Problema(f"questa non la faccio: {perche_no}")
    if lavoro:
        raise Problema(f"sto già costruendo «{lavoro['nome']}»: finisco quella e poi faccio questa")
    lavoro = {"nome": da["nome"] if da else "Una novità", "icona": da["icona"] if da else "🧩", "richiesta": richiesta[:200],
              "passo": 0, "sotto": "", "prove": [], "inizio": time.time(), "dove": dove}

    async def fai():
        global lavoro
        from . import app_su_misura, approvazioni, avvisi

        try:
            await _passo(0)
            s = await costruisci(richiesta, da, dove, motivo)
            _pota(dove)
            lavoro = None
            if dove == "telefono" and subito:
                installa(s["id"])
                await _avvisa()
                await avvisi.notifica(f"📱 «{s['nome']}» è nell'app del telefono: {s['descrizione']} Se non ti serve, si toglie da ☰ → Aggiorna Morgana.",
                                      categoria="suggerimento", telefono="importante")
                return
            await _avvisa()
            await approvazioni.chiedi(
                "miglioria", f"{s['icona']} «{s['nome']}» è pronta per l'app: {s['descrizione']} L'ho provata e funziona. La metto?",
                f"mettere «{s['nome']}» nell'app", {"id": s["id"]}) if dove == "telefono" else await approvazioni.chiedi(
                "miglioria", f"{s['icona']} «{s['nome']}» è pronta: {s['descrizione']} Ha superato {len(s['prove'])} prove su {len(s['prove'])}. "
                "Non è ancora installata: la metto?", f"mettere «{s['nome']}» nella finestra", {"id": s["id"]}, ui=[{"tipo": "migliorie", "id": s["id"]}])
        except asyncio.CancelledError:
            pass
        except Problema as e:
            await avvisi.notifica(f"🧩 {str(e)[:1].upper()}{str(e)[1:]}.", categoria="suggerimento")
        except llm.NessunCervello:
            await avvisi.notifica("🧩 Per costruire una cosa nuova mi serve un cervello online e adesso sono tutti occupati: "
                                  "riprova più tardi.", categoria="suggerimento")
        except Exception as e:  # noqa: BLE001
            log.exception("Miglioria non riuscita")
            await avvisi.notifica(f"🧩 Non sono riuscita a costruirla ({str(e)[:120]}). Non ho cambiato niente.",
                                  categoria="suggerimento")
        finally:
            lavoro = None
            await _avvisa()
            app_su_misura.prossima()

    _compito = asyncio.get_running_loop().create_task(fai())


async def ferma() -> bool:
    if _compito and not _compito.done():
        _compito.cancel()
        return True
    return False


# --- A voce ------------------------------------------------------------------------------------------------------------------
def _data(iso: str) -> str:
    mesi = "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split()
    d = datetime.fromisoformat(iso)
    return f"{d.day} {mesi[d.month - 1]}"


async def esegui(a: dict, ctx) -> str:
    """Lo strumento «migliorie»."""
    from . import app_su_misura

    if app_su_misura.e_per_l_app(a, ctx):
        return await app_su_misura.esegui(a, ctx)
    azione, nome = a.get("azione") or "crea", str(a.get("nome") or "")
    richiesta = str(a.get("richiesta") or "").strip()
    apri = {"tipo": "migliorie"}
    try:
        if azione == "elenca":
            ctx.ui.append(apri)
            accese = installate()
            altre = [s for s in tutte() if s["stato"] != "installata"]
            return ((f"Accese: {', '.join(s['nome'] for s in accese)}." if accese else "Nessuna miglioria accesa.")
                    + (f" Pronte o spente: {', '.join(s['nome'] for s in altre)}." if altre else "")
                    + " Di serie: " + ", ".join(v["nome"] for v in PRONTE.values()) + ". Oppure ne costruisco una nuova.")
        if azione == "crea":
            richiesta = richiesta or nome or ctx.richiesta
            serie = _di_serie(richiesta)
            if serie:
                s = accendi_di_serie(serie, richiesta, str(a.get("fino") or ""))
                await _avvisa()
                quando = f" Si spegne da sola dopo il {_data(s['fino'])}." if s.get("fino") else ""
                return f"Fatto: «{s['nome']}» c'era già pronta ed è accesa sulla finestra.{quando}"
            via = ricordata(richiesta)
            if via:
                s = riporta(via["id"])
                await _avvisa()
                return f"Fatto: «{s['nome']}» l'avevo messa via, ed è di nuovo sulla finestra con i suoi dati."
            from . import capacita

            c_e = await capacita.di_serie(richiesta)
            if c_e:
                ctx.ui += c_e["ui"]
                return c_e["testo"]
            gia = trova(richiesta, installate()) if len(_semplice(richiesta).split()) <= 5 else None
            comincia(richiesta)
            ctx.ui.append(apri)
            return ("Ho cominciato a costruirla (un paio di minuti): la scrivo, la provo in una finestra nascosta e poi chiedo "
                    "all'utente se installarla. NON dire che è già pronta."
                    + (f" Tra quelle accese c'è già «{gia['nome']}», che gli somiglia: diglielo." if gia else ""))
        if azione == "ferma":
            return "Ho smesso di costruirla." if await ferma() else "Non sto costruendo niente."
        tra = {"installa": [s for s in tutte() if s["stato"] != "installata"], "togli": installate()}.get(azione)
        s = trova(nome or richiesta, tra)
        via = ricordata(nome or richiesta) if azione == "installa" and (not s or not ricordi.e_questa(s["nome"], nome or richiesta)) else None
        if via:
            s = riporta(via["id"])
            await _avvisa()
            return f"Fatto: «{s['nome']}» l'avevo messa via, ed è di nuovo sulla finestra con i suoi dati."
        if not s:
            return {"installa": "Non c'è nessuna miglioria pronta da installare.", "togli": "Non c'è nessuna miglioria accesa "
                    "con quel nome."}.get(azione, "Non trovo quella miglioria: chiedi all'utente quale.")
        if azione == "installa":
            s = installa(s["id"])
            await _avvisa()
            return f"Installata: «{s['nome']}» è sulla finestra. Per toglierla basta dirlo."
        if azione == "togli":
            spegni(s["id"])
            await _avvisa()
            return f"Tolta «{s['nome']}». Resta tra le migliorie, se la rivuole."
        if azione == "butta":
            metti_via(s["id"], "me l'hai chiesto")
            await _avvisa()
            return f"Messa via «{s['nome']}», con i suoi dati: se la rivuole torna subito."
        if azione == "cambia":
            comincia(richiesta or ctx.richiesta, s)
            ctx.ui.append(apri)
            return (f"Sto preparando la versione nuova di «{s['nome']}» (un paio di minuti); quella di adesso resta com'è finché "
                    "l'utente non dice sì. NON dire che è già cambiata.")
    except Problema as e:
        return f"Non si può: {e}."
    return "Azione non valida."
