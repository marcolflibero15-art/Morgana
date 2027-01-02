"""La programmatrice: app, giochi, siti e script scritti da Morgana, e provati davvero prima di consegnarli.

Come lavora:
1. mette in chiaro cosa deve fare il programma (l'elenco delle cose che l'utente si aspetta) e lo scrive;
2. lo controlla riga per riga (errori di scrittura, nomi inesistenti, librerie che non ci sono, cose prese da internet);
3. lo prova: le pagine in un browser nascosto, grandi e piccole, toccando tutti i tasti e riaprendole per vedere se i dati ci
   sono ancora; gli script nel recinto del laboratorio, con delle prove scritte apposta;
4. un secondo cervello lo guarda (codice e foto) e dice cosa manca rispetto alla richiesta;
5. se qualcosa non va corregge solo quel pezzo e riprova tutto da capo, anche le prove vecchie: una modifica non deve rompere quello
   che andava.
Ogni versione si conserva: «torna com'era prima» vale sempre. I file stanno in «Progetti Morgana» sul Desktop, quello che serve a lei
(versioni, prove, dati salvati dai programmi) nella sua cartella."""
import ast
import asyncio
import builtins
import importlib.util
import json
import logging
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from urllib.parse import quote

from . import config, esperienza, limiti, llm, pagina_base

log = logging.getLogger("morgana.programmatore")
CARTELLA = config.DATI / "programmi"
FORTI = "gemini2,gemini,gemini3,gemini4,groq"
GIUDICI = "gemini3,gemini4,gemini2,gemini,groq"
GIRI = 4                 # quante volte lo corregge, al massimo
MASSIMO_FILE, MASSIMI_FILE = 90_000, 12
MASSIMI_DATI = 400_000   # quello che un programma può salvare
VERSIONI = 12
SENZA_FINESTRA = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
LIBRERIE_PYTHON = "numpy, pandas, matplotlib, sympy, openpyxl, docx (python-docx), pptx (python-pptx), fpdf (fpdf2), PIL (Pillow)"
# un controllo di scrittura con il compilatore del linguaggio, se su questo computer c'è (il programma non viene avviato)
COMPILATORI = {".c": ["gcc", "-fsyntax-only"], ".cpp": ["g++", "-std=c++17", "-fsyntax-only"], ".cc": ["g++", "-std=c++17", "-fsyntax-only"],
               ".js": ["node", "--check"], ".mjs": ["node", "--check"], ".cjs": ["node", "--check"], ".php": ["php", "-l"], ".java": ["javac", "-proc:none", "-d", "_classi"], ".rs": ["rustc", "--emit=metadata", "--crate-type=lib"], ".go": ["gofmt", "-e", "-l"], ".rb": ["ruby", "-c"], ".lua": ["luac", "-p"]}

lavoro: dict | None = None  # il programma che sta scrivendo adesso
_compiti: set = set()


class Problema(Exception):
    """Un motivo da dire all'utente così com'è."""


# --- Le schede dei programmi ---------------------------------------------------------------------------------------------------------
def _semplice(testo: str) -> str:
    from . import capire

    return capire.piana(testo)


def _scrivi_file(percorso: Path, testo: str):
    percorso.parent.mkdir(parents=True, exist_ok=True)
    nuovo = percorso.with_name(percorso.name + ".nuovo")
    nuovo.write_text(testo, encoding="utf-8", newline="")
    nuovo.replace(percorso)


def scheda(uno: str) -> dict | None:
    if not re.fullmatch(r"[a-z0-9-]{3,60}", uno or ""):
        return None
    try:
        s = json.loads((CARTELLA / uno / "scheda.json").read_text(encoding="utf-8"))
        return s if isinstance(s, dict) and s.get("id") == uno else None
    except (OSError, ValueError):
        return None


def _salva_scheda(s: dict):
    _scrivi_file(CARTELLA / s["id"] / "scheda.json", json.dumps(s, ensure_ascii=False, indent=1))


def tutti() -> list[dict]:
    """I programmi fatti, l'ultimo toccato per primo. Quelli di cui l'utente ha buttato la cartella non contano."""
    trovati = [s for c in (CARTELLA.iterdir() if CARTELLA.is_dir() else []) if c.is_dir() and (s := scheda(c.name))]
    return sorted((s for s in trovati if (config.PROGETTI / s["cartella"]).is_dir()), key=lambda s: s.get("toccato", 0), reverse=True)


def cartella_di(s: dict) -> Path:
    return config.PROGETTI / s["cartella"]


def trova(nome: str) -> dict | None:
    """Il programma con quel nome (detto anche a metà); senza nome, l'ultimo."""
    elenco = tutti()
    cercato = _semplice(re.sub(r"\b(il|lo|la|l|del|della|programma|app|applicazione|gioco|sito|script|ultim[oa]|quello|quella|di|prima)\b", " ", _semplice(nome)))
    if not cercato:
        return elenco[0] if elenco else None
    esatto = next((s for s in elenco if _semplice(s["nome"]) == cercato or s["id"] == nome), None)
    if esatto:
        return esatto
    parole = {p[:5] for p in cercato.split() if len(p) > 2}
    voti = [(len(parole & {p[:5] for p in _semplice(f"{s['nome']} {s.get('descrizione', '')}").split()}) / max(1, len(parole)), -i, s) for i, s in enumerate(elenco)]
    meglio = max(voti, key=lambda v: v[:2], default=None)
    return meglio[2] if meglio and meglio[0] >= 0.5 else None


def recente(entro: float = 1800) -> dict | None:
    """Il programma appena fatto o cambiato: «mettilo più grande» parla di quello."""
    s = next(iter(tutti()), None)
    return s if s and time.time() - s.get("toccato", 0) < entro else None


def leggi_file(s: dict) -> dict[str, str]:
    """I file come sono adesso sul Desktop (se l'utente li ha cambiati a mano, valgono i suoi)."""
    cartella, testi = cartella_di(s), {}
    for nome in s["file"]:
        try:
            testi[nome] = (cartella / nome).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
    return testi


def _versione_dir(s: dict, n: int) -> Path:
    return CARTELLA / s["id"] / f"v{n}"


def _conserva(s: dict, testi: dict[str, str], n: int):
    d = _versione_dir(s, n)
    for nome, testo in testi.items():
        _scrivi_file(d / nome, testo)
    vecchie = sorted((int(c.name[1:]) for c in (CARTELLA / s["id"]).glob("v*") if c.name[1:].isdigit()), reverse=True)
    for v in vecchie[VERSIONI:]:
        shutil.rmtree(_versione_dir(s, v), ignore_errors=True)


def _cartella_libera(nome: str) -> str:
    pulito = " ".join(re.sub(r'[<>:"/\\|?*\x00-\x1f.]+', " ", nome).split())[:50].strip() or "Programma"
    prova, n = pulito, 2
    while (config.PROGETTI / prova).exists():
        prova, n = f"{pulito} {n}", n + 1
    return prova


def _principale(s: dict, file: dict[str, str]) -> str:
    preferiti = ("index.html",) if s["tipo"] == "web" else ("programma.py", "main.py") if s["tipo"] == "python" else ()
    est = {"web": ".html", "python": ".py"}.get(s["tipo"], "")
    return next((p for p in preferiti if p in file), None) or next((f for f in file if est and f.endswith(est)), None) or next(iter(file))


def consegna(corpo: dict, esiti: list[dict], da: dict | None, richiesta: str, note: list[str]) -> dict:
    """Mette il programma nella sua cartella sul Desktop e tiene la versione."""
    s = dict(da) if da else {"id": (re.sub(r"[^a-z0-9]+", "-", _semplice(corpo["scheda"]["nome"])).strip("-")[:36] or "programma") + "-" + uuid.uuid4().hex[:4],
                             "cartella": _cartella_libera(corpo["scheda"]["nome"]), "versione": 0, "creato": round(time.time()), "storia": [], "prove": []}
    if da:  # le modifiche fatte a mano dall'utente non si perdono: diventano una versione anche loro
        adesso, tenuti = leggi_file(da), {n: _leggi(_versione_dir(da, da["versione"]) / n) for n in da["file"]}
        if adesso and adesso != tenuti:
            s["versione"] += 1
            _conserva(s, adesso, s["versione"])
    for campo in ("nome", "icona", "tipo", "descrizione", "requisiti", "internet"):
        if not (da and campo in ("nome", "icona", "tipo") and da.get(campo)):
            s[campo] = corpo["scheda"].get(campo)
    s["versione"] += 1
    cartella = cartella_di(s)
    cartella.mkdir(parents=True, exist_ok=True)
    for nome, testo in corpo["file"].items():
        _scrivi_file(cartella / nome, testo)
    s["file"] = list(corpo["file"])
    s["principale"] = _principale(s, corpo["file"])
    if s["tipo"] == "python":
        _scrivi_avvio(s)
    s["prove"], s["tolte"] = corpo["prove"][-6:], sorted(set(corpo.get("tolte") or []))[-20:]
    s["esiti"] = [{"cosa": e["cosa"], "ok": e["ok"]} for e in esiti][:40]
    s["note"] = [n[:240] for n in note][:4]
    s["toccato"] = round(time.time())
    s["storia"] = (s.get("storia") or [])[-19:] + [{"v": s["versione"], "cosa": " ".join(richiesta.split())[:160], "ts": s["toccato"]}]
    _conserva(s, corpo["file"], s["versione"])
    _salva_scheda(s)
    return s


def _leggi(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _scrivi_avvio(s: dict):
    """Un doppio clic e lo script parte, con il Python che Morgana ha già."""
    from . import laboratorio

    # il .bat si legge con la tabella dei caratteri di sistema: con chcp i percorsi accentati restano giusti
    testo = f'@echo off\r\nchcp 65001 >nul\r\ncd /d "%~dp0"\r\nset PYTHONUTF8=1\r\n"{laboratorio._python()}" "{s["principale"]}" %*\r\necho.\r\npause\r\n'
    (cartella_di(s) / "Avvia.bat").write_bytes(testo.encode("utf-8"))


def annulla(s: dict) -> dict:
    """Torna alla versione di prima (quella di adesso resta da parte)."""
    precedenti = [n for n in range(s["versione"] - 1, 0, -1) if _versione_dir(s, n).is_dir()]
    if s.get("tornata"):  # «annulla» due volte: ancora più indietro
        precedenti = [n for n in precedenti if n < s["tornata"]]
    if not precedenti:
        raise Problema(f"«{s['nome']}» ha una versione sola: non c'è un prima a cui tornare")
    n = precedenti[0]
    testi = {p.relative_to(_versione_dir(s, n)).as_posix(): _leggi(p) for p in _versione_dir(s, n).rglob("*") if p.is_file()}
    s["versione"] += 1
    for nome, testo in testi.items():
        _scrivi_file(cartella_di(s) / nome, testo)
    _conserva(s, testi, s["versione"])
    s.update(file=list(testi), tornata=n, toccato=round(time.time()))
    s["storia"] = (s.get("storia") or [])[-19:] + [{"v": s["versione"], "cosa": f"tornata alla versione {n}", "ts": s["toccato"]}]
    _salva_scheda(s)
    return s


def adotta(percorso: Path) -> dict:
    """Un file dell'utente, o un programma fatto prima che ci fosse questo registro: da adesso si può modificare e provare. Se sta fuori
    dai progetti se ne fa una copia: l'originale non si tocca mai."""
    est = percorso.suffix.lower()
    dentro = config.PROGETTI.resolve() in percorso.resolve().parents
    if percorso.stat().st_size > MASSIMO_FILE:
        raise Problema(f"«{percorso.name}» è troppo grande per lavorarci tutto insieme: dammi la parte che ti interessa")
    tipo = "web" if est in (".html", ".htm") else "python" if est == ".py" else "codice"
    vicini = [percorso]
    if dentro and percorso.parent != config.PROGETTI.resolve():
        vicini += [p for p in percorso.parent.iterdir() if p != percorso and p.suffix.lower() in (".html", ".css", ".js", ".py", ".json") and p.stat().st_size < MASSIMO_FILE][:6]
    file = {p.name: _leggi(p) for p in vicini}
    for s in tutti():
        if dentro and cartella_di(s).resolve() == percorso.parent.resolve():
            return s
    s = {"id": (re.sub(r"[^a-z0-9]+", "-", _semplice(percorso.stem)).strip("-")[:36] or "programma") + "-" + uuid.uuid4().hex[:4],
         "cartella": percorso.parent.resolve().relative_to(config.PROGETTI.resolve()).as_posix() if dentro and percorso.parent.resolve() != config.PROGETTI.resolve()
         else _cartella_libera(percorso.stem), "versione": 1, "creato": round(time.time()), "storia": [], "prove": [], "tolte": [], "esiti": [], "note": [],
         "nome": percorso.stem.replace("_", " ").strip().capitalize() or "Programma", "icona": "🧩", "tipo": tipo, "descrizione": "", "requisiti": [], "internet": False,
         "file": list(file), "principale": percorso.name, "toccato": round(time.time())}
    if not (cartella_di(s) / percorso.name).exists():
        for nome, testo in file.items():
            _scrivi_file(cartella_di(s) / nome, testo)
    _conserva(s, file, 1)
    _salva_scheda(s)
    return s


# --- I dati salvati dai programmi -----------------------------------------------------------------------------------------------------------
# I programmi girano isolati (per il browser sono un sito estraneo), quindi non hanno una memoria loro: quello che salvano con localStorage
# passa alla finestra che li ospita, che lo consegna qui. Alla riapertura lo ritrovano, sul PC e sul telefono.
def _in_pagina(valore) -> str:
    return json.dumps(valore, ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", "").replace("\u2029", "")


def memoria_pagina(dati: dict | None = None) -> str:
    return ("<script>(function(){var m=Object.assign(Object.create(null)," + _in_pagina(dati or {}) + "),t=0;"
            "function dillo(){clearTimeout(t);t=setTimeout(function(){try{parent.postMessage({morganaProgramma:1,dati:Object.assign({},m)},'*')}catch(e){}},150)}"
            "function fa(m,dillo){return{getItem:function(k){k=String(k);return k in m?m[k]:null},setItem:function(k,v){m[String(k)]=String(v);dillo()},"
            "removeItem:function(k){delete m[String(k)];dillo()},clear:function(){for(var k in m)delete m[k];dillo()},key:function(i){return Object.keys(m)[i]||null},"
            "get length(){return Object.keys(m).length}}}"
            # anche «localStorage.punti = 3» e «localStorage.punti», come nei browser
            "function vivo(o,m,dillo){return new Proxy(o,{get:function(o,k){return k in o?o[k]:(typeof k==='string'&&k in m?m[k]:undefined)},"
            "set:function(o,k,v){m[k]=String(v);dillo();return true},deleteProperty:function(o,k){delete m[k];dillo();return true},"
            "has:function(o,k){return k in o||k in m},ownKeys:function(){return Object.keys(m)},"
            "getOwnPropertyDescriptor:function(o,k){return k in m?{value:m[k],writable:true,enumerable:true,configurable:true}:undefined}})}"
            "try{Object.defineProperty(window,'localStorage',{value:vivo(fa(m,dillo),m,dillo),configurable:true});var s=Object.create(null),n=function(){};"
            "Object.defineProperty(window,'sessionStorage',{value:vivo(fa(s,n),s,n),configurable:true})}catch(e){}"
            "addEventListener('pagehide',function(){try{parent.postMessage({morganaProgramma:1,dati:Object.assign({},m)},'*')}catch(e){}})})();</script>")


def con_memoria(html: str, dati: dict | None = None) -> str:
    testa = re.search(r"<head[^>]*>", html[:6000], re.I)
    punto = testa.end() if testa else (m.end() if (m := re.match(r"\s*<!doctype[^>]*>", html, re.I)) else 0)
    return html[:punto] + memoria_pagina(dati) + html[punto:]


def _pagina(percorso: str) -> Path | None:
    """Una pagina dentro «Progetti Morgana» (mai fuori)."""
    try:
        p = (config.PROGETTI / (percorso or "")).resolve()
        p = p / "index.html" if p.is_dir() else p
        return p if config.PROGETTI.resolve() in p.parents and p.suffix.lower() in (".html", ".htm") and p.is_file() else None
    except (OSError, ValueError):
        return None


def _file_dati(p: Path) -> Path:
    import hashlib

    relativo = p.relative_to(config.PROGETTI.resolve()).as_posix().lower()
    return CARTELLA / "_salvati" / (hashlib.sha256(relativo.encode()).hexdigest()[:20] + ".json")


def dati_salvati(percorso: str) -> dict:
    p = _pagina(percorso)
    try:
        d = json.loads(_file_dati(p).read_text(encoding="utf-8")) if p else {}
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def salva_dati(percorso: str, dati) -> bool:
    p = _pagina(percorso)
    if not p or not isinstance(dati, dict) or len(dati) > 500:
        return False
    puliti = {str(k)[:200]: str(v) for k, v in dati.items()}
    testo = json.dumps(puliti, ensure_ascii=False)
    if len(testo) > MASSIMI_DATI:
        return False
    _scrivi_file(_file_dati(p), testo)
    return True


# la pagina che ospita un programma quando si apre nel browser: stessa isolazione della finestra, e i dati restano
OSPITE = """<!doctype html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>__NOME__</title>
<style>html,body{margin:0;height:100%;background:#0b0716}iframe{border:0;width:100%;height:100%;display:block}</style></head><body>
<iframe src="__URL__" title="__NOME__" allow="fullscreen; autoplay" sandbox="allow-scripts allow-forms allow-modals allow-popups allow-popups-to-escape-sandbox allow-downloads allow-pointer-lock"></iframe>
<script>const f=document.querySelector('iframe');let t=0;addEventListener('message',(e)=>{if(e.source!==f.contentWindow||!e.data||!e.data.morganaProgramma)return;clearTimeout(t);
t=setTimeout(()=>fetch('/api/programmi/memoria',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({percorso:__PERCORSO__,dati:e.data.dati})}).catch(()=>{}),200)});</script>
</body></html>"""


def pagina_ospite(percorso: str) -> str | None:
    import html

    p = _pagina(percorso)
    if not p:
        return None
    relativo = p.relative_to(config.PROGETTI.resolve()).as_posix()
    nome = next((s["nome"] for s in tutti() if relativo.startswith(s["cartella"] + "/")), p.stem)
    return (OSPITE.replace("__URL__", "/media/progetti/" + quote(relativo)).replace("__PERCORSO__", _in_pagina(relativo)).replace("__NOME__", html.escape(nome, quote=True)))


# --- Scriverlo ------------------------------------------------------------------------------------------------------------------------------------
_REGOLE_WEB = """REGOLE DELLE PAGINE (tipo web)
- Un file solo, index.html, con CSS e JavaScript dentro. Niente da internet: niente librerie, CDN, caratteri o immagini esterne. Disegna con emoji, SVG, canvas e CSS.
- Va bene in una finestra di 1100×720 e su un telefono di 390×780: niente scorrimento di lato, tasti alti almeno 40 px, testo che si legge bene sullo sfondo.
- Bella come un'app vera, con un'idea sua: il colore e i disegni dell'argomento, una cosa che domina in ogni schermata, spazi regolari, stati premuto e passaggio, uno stato iniziale che
  dice cosa fare quando è vuota. Niente schermate mezze vuote: nei 1100×720 la parte utile si vede subito.
- Pensa a come la userà davvero: le cose si aggiungono, si correggono, si cancellano (e si torna indietro), si cercano e si filtrano quando possono diventare tante, si esportano o si
  stampano se serve portarle via. Invio conferma, il fuoco va nel campo giusto. Se per cominciare serve prima un'altra cosa (le persone, le categorie), si parte da lì, o c'è il tasto che ci porta.
- Soldi: somme e divisioni in centesimi interi, e i centesimi che avanzano assegnati a qualcuno, così i conti tornano sempre.
- I dati dell'utente restano (M.leggi, M.salva) e si ritrovano alla riapertura. Niente indexedDB, cookie, service worker, window.open.
- Italiano, con numeri, soldi e date come si scrivono qui. Gli errori si dicono nella pagina, con parole semplici. I testi scritti dall'utente mai con innerHTML.
- Ogni tasto fa qualcosa. Giochi: difficoltà che cresce, punteggio e record, tastiera e dito, regole spiegate in una frase.
- Codice ordinato: lo stato in una variabile sola, una funzione disegna() che rifà la schermata dallo stato, funzioni corte con un nome chiaro.
- Dai un id ai campi, ai tasti e ai punti dove compare il risultato: servono alle prove.

{base}"""
_REGOLE_PYTHON = """REGOLE DEGLI SCRIPT (tipo python)
- Python 3.11, file principale programma.py, con la logica in funzioni e in fondo if __name__ == "__main__": main(). Librerie: la libreria standard e, se servono davvero,
  {librerie}. Altre non ci sono.
- Niente finestre (tkinter, pygame…): se serve una finestra il tipo è web.
- Parla con l'utente in italiano, con input() e print() chiari; controlla quello che scrive e, se è sbagliato, rispiega invece di fermarsi. Le cartelle e i file si chiedono,
  con un valore proposto. Non cancella e non sovrascrive mai niente senza chiederlo.
- Percorsi con pathlib, testi con encoding="utf-8", errori previsti gestiti con un messaggio semplice."""
_REGOLE_CODICE = """REGOLE DEL CODICE (tipo codice: un altro linguaggio, o un pezzo da incollare altrove)
- Completo e pronto da usare, con i nomi giusti dei file (es. Main.java), le istruzioni per compilarlo o caricarlo in un commento all'inizio, e i casi limite gestiti."""
_PROVE_WEB = """Le PROVE di una pagina sono JavaScript, eseguito nella pagina appena aperta (senza dati salvati):
prova("aggiunge una spesa", async () => {{ await scrivi("#importo", "10"); await tocca("#aggiungi"); return testo("#totale").includes("10"); }});
Fai come farebbe una persona: si può scrivere e toccare solo quello che in quel momento si vede (prima apri la scheda giusta). Hai: scrivi(selettore, valore), tocca(selettore o scritta del tasto), testo(selettore), quanti(selettore), c(selettore) = l'elemento, tasto("ArrowUp"), tieni("ArrowRight", 400) = premuto per 400 ms, aspetta(millisecondi).
Da 3 a 8 prove sulle cose importanti e sui casi difficili (campo vuoto, numeri con la virgola, valori enormi), ognuna indipendente dalle altre e che restituisce true o
false. In un gioco prova le regole (punteggio, urti, fine partita), non i disegni."""
_PROVE_PYTHON = """Le PROVE di uno script sono Python: funzioni def prova_qualcosa(): con assert, che fanno import programma e provano le funzioni; esegui_con(["risposta 1", "risposta 2"])
avvia il programma intero, risponde agli input() e restituisce tutto quello che ha stampato. I file di prova creali nella cartella corrente. Da 3 a 8 prove, anche sui casi
difficili (vuoto, testo al posto di un numero, accenti)."""
_FORMATO = """Rispondi SOLO con queste parti, con questi titoli esatti ognuno sulla sua riga, senza ``` e senza altro testo:
=== SCHEDA ===
{{"nome": "nome breve in italiano", "icona": "una emoji", "tipo": "web|python|codice", "descrizione": "una frase", "requisiti": ["da 3 a 10 cose che si possono verificare: tutto quello che ha
chiesto, più l'ovvio che non ha detto"], "progetto": "tre frasi prima di scrivere: le schermate e cosa domina in ognuna, com'è fatto lo stato, i due casi più facili da sbagliare", "internet": false}}
=== FILE index.html ===
(il file completo; una parte FILE per ogni file)
=== PROVE ===
(le prove; vuote per il tipo codice)
=== FINE ==="""

_CREA = """Sei la programmatrice di Morgana, l'assistente di {nome}. Scrivi un programma completo, curato e che funziona, per una persona che non sa programmare: niente pezzi da finire,
niente «qui andrebbe…», niente dati finti spacciati per veri.

RICHIESTA
{richiesta}

SCEGLI IL TIPO
- web: quasi sempre. App, giochi, strumenti, siti: tutto quello che si vede e si tocca.
- python: uno script che lavora su file o fa un lavoro ripetitivo, senza finestra.
- codice: solo se chiede un altro linguaggio o un pezzo di codice da portare altrove.
Se lo dice lui («uno script», «in Python», «una pagina», «un'app») vale quello che ha detto.

{regole}

{prove}

{legge}

{formato}{esperienza}"""

_MODIFICA = """Sei la programmatrice di Morgana, l'assistente di {nome}. Questo programma esiste già e l'utente lo usa: cambialo come chiede, senza togliere né rompere il resto.

RICHIESTA DELL'UTENTE
{richiesta}

IL PROGRAMMA: «{programma}» (tipo {tipo}). Cosa deve già fare: {requisiti}

{file}

PROVE CHE GIÀ PASSANO (devono passare anche dopo)
{vecchie}

{regole}

{prove}

Rispondi SOLO con queste parti, con questi titoli esatti ognuno sulla sua riga, senza ``` e senza altro testo:
=== SCHEDA ===
{{"spiegazione": "cosa hai cambiato e, se c'era un errore, qual era: due frasi semplici", "requisiti": ["l'elenco aggiornato"], "tolte": ["nome esatto di una prova vecchia che non vale più
perché il comportamento è cambiato apposta"]}}
=== CAMBIA {principale} ===
<<<<<<< VECCHIO
(righe copiate ESATTAMENTE dal file, spazi compresi: poche, ma abbastanza da essere uniche)
=======
(le righe nuove)
>>>>>>> NUOVO
(quanti blocchi servono; se cambia più di metà del file, o il file è corto, usa invece una parte === FILE nome === con il file intero)
=== PROVE ===
(solo le prove nuove, per quello che hai aggiunto o corretto)
=== FINE ==="""

_AGGIUSTA = """Sei la programmatrice di Morgana. Il programma «{programma}» è stato provato davvero e qualcosa non va. Correggi le cause, non i sintomi, senza togliere niente di quello che va.

COSA DEVE FARE
{richiesta}

COSA NON VA
{rotte}
{appunti}
{file}

LE PROVE
{vecchie}

{regole}

Se a essere sbagliata è una prova e non il programma, riscrivi le prove (tutte) nella parte PROVE: valgono al posto di queste. Rispondi SOLO con le parti che servono, con questi titoli esatti
ognuno sulla sua riga, senza ``` e senza altro testo:
=== CAMBIA {principale} ===
<<<<<<< VECCHIO
(righe copiate ESATTAMENTE dal file, spazi compresi: poche, ma abbastanza da essere uniche)
=======
(le righe nuove)
>>>>>>> NUOVO
=== FILE nome ===
(al posto di CAMBIA: il file intero, se cambia più di metà o il file è corto)
=== PROVE ===
(solo se vanno riscritte)
=== FINE ==="""

_CORREGGI = """Sei la programmatrice di Morgana, l'assistente di {nome}. L'utente ti dà del codice suo che non va, o da migliorare. Trova la causa vera, aggiustalo e spiegaglielo con parole semplici.
Resta nel suo stile e nella sua lingua: cambia solo quello che serve, non riscriverlo a modo tuo.

COSA DICE L'UTENTE
{richiesta}

IL SUO CODICE
{file}
{provato}
{prove}

Rispondi SOLO con queste parti, con questi titoli esatti ognuno sulla sua riga, senza ``` e senza altro testo:
=== SCHEDA ===
{{"nome": "nome breve", "icona": "una emoji", "tipo": "web|python|codice", "descrizione": "una frase", "requisiti": ["cosa deve fare quando è giusto"], "spiegazione": "cos'era sbagliato (riga e
motivo) e come l'hai corretto: tre o quattro frasi semplici; se ci sono altri rischi, dillo"}}
=== FILE {principale} ===
(il file intero, corretto)
=== PROVE ===
(da 2 a 5 prove che prima fallivano o che controllano la correzione; vuote per il tipo codice)
=== FINE ==="""

_PARTE = re.compile(r"^[ \t]*=== *((?:SCHEDA|PROVE|FINE)|(?:FILE|CAMBIA) +[^=\n]+?) *===[ \t]*$", re.M)
_BLOCCO = re.compile(r"^<{5,}[^\n]*\n(.*?)^={5,}[ \t]*\n(.*?)^>{5,}[^\n]*$", re.S | re.M)


def _sezioni(testo: str) -> dict[str, str]:
    pezzi, trovate = _PARTE.split((testo or "").replace("\r\n", "\n")), {}
    for nome, corpo in zip(pezzi[1::2], pezzi[2::2]):
        corpo = corpo.strip("\n")
        intero = re.fullmatch(r"\s*```[^\n`]*\n(.*?)\n?```\s*", corpo, re.S)
        tipo, _, resto = nome.strip().partition(" ")
        chiave = f"{tipo} {resto.strip().strip('`')}".strip()
        corpo = intero.group(1) if intero else corpo
        trovate[chiave] = trovate[chiave] + "\n" + corpo if chiave in trovate and tipo == "CAMBIA" else corpo
    return trovate


def _completo(testo: str) -> bool:
    if re.search(r"^[ \t]*=== *FINE *===", testo or "", re.M):
        return True
    parti = _sezioni(testo)  # il titolo finale dimenticato, ma l'ultima parte è chiusa bene
    return "PROVE" in parti and bool(re.search(r"(\}\);?|\S)\s*$", parti["PROVE"])) and testo.rstrip().endswith(("});", ")", "}")) and testo.count("=== PROVE") == 1


def _unisci(a: str, b: str) -> str:
    """Il seguito di un testo tagliato: senza ripetere le ultime righe, che di solito vengono riscritte."""
    b = re.sub(r"^\s*```[^\n]*\n", "", b)
    for n in range(min(600, len(a), len(b)), 11, -1):
        if a.endswith(b[:n]):
            return a + b[n:]
    ultima = a.rstrip("\n").rsplit("\n", 1)[-1]
    if len(ultima.strip()) > 5 and b.lstrip("\n").startswith(ultima.strip()):  # riparte dall'inizio dell'ultima riga
        return a[:len(a.rstrip("\n")) - len(ultima)] + ultima[:len(ultima) - len(ultima.lstrip())] + b.lstrip("\n")
    return a + b


def _nome_sicuro(nome: str) -> str:
    """Il nome di un file dentro la cartella del programma: niente percorsi che escono."""
    parti = [p for p in re.sub(r'[<>:"|?*\x00-\x1f]', "", nome.replace("\\", "/")).split("/") if p.strip(". ")]
    return "/".join(p.strip() for p in parti[-3:]) or "file.txt"


def _applica(vecchio: str, cambio: str) -> tuple[str, str]:
    """(il file cambiato, perché no). I pezzi da sostituire si cercano uguali e, se no, senza badare agli spazi."""
    blocchi = _BLOCCO.findall(cambio if cambio.endswith("\n") else cambio + "\n")
    if not blocchi:
        return vecchio, "non c'è nessun blocco VECCHIO/NUOVO"
    testo = vecchio
    for prima, dopo in blocchi:
        prima, dopo = prima.rstrip("\n"), dopo.rstrip("\n")
        if prima and testo.count(prima) == 1:
            testo = testo.replace(prima, dopo)
            continue
        righe, cercate = testo.split("\n"), [r.strip() for r in prima.split("\n")]
        while cercate and not cercate[0]:
            cercate.pop(0)
        while cercate and not cercate[-1]:
            cercate.pop()
        posti = [i for i in range(len(righe) - len(cercate) + 1) if cercate and [r.strip() for r in righe[i:i + len(cercate)]] == cercate]
        if len(posti) != 1:
            return vecchio, f"il pezzo che comincia con «{(cercate or [''])[0][:80]}» nel file {'non c’è' if not posti else 'c’è più volte'}"
        testo = "\n".join(righe[:posti[0]] + ([dopo] if dopo else []) + righe[posti[0] + len(cercate):])
    return testo, ""


def _json(testo: str) -> dict:
    from . import capacita

    d = capacita._json(testo or "")
    return d if isinstance(d, dict) else {}


def _frasi(v, quante: int = 12) -> list[str]:
    return [" ".join(str(x).split())[:240] for x in v if str(x).strip()][:quante] if isinstance(v, list) else []


def _corpo(testo: str, da: dict | None = None, tutte_le_prove: bool = False) -> tuple[dict | None, str]:
    """La risposta del cervello in un programma intero: {"scheda", "file", "prove", "tolte", "spiegazione"}; se no, il perché."""
    parti = _sezioni(testo)
    d = _json(parti.get("SCHEDA", ""))
    file = {n: pagina_base.smonta(t) for n, t in da["file"].items()} if da else {}  # la base si toglie e si rimette: chi scrive vede solo il suo
    toccati = 0
    for titolo, corpo in parti.items():
        tipo, _, nome = titolo.partition(" ")
        if tipo == "FILE" and corpo.strip():
            file[_nome_sicuro(nome)] = corpo.rstrip() + "\n"
            toccati += 1
        elif tipo == "CAMBIA":
            nome = _nome_sicuro(nome)
            if nome not in file:
                return None, f"il file «{nome}» da cambiare non esiste"
            file[nome], perche = _applica(file[nome], corpo)
            if perche:
                return None, f"in {nome} {perche}"
            toccati += 1
    nuove = parti.get("PROVE", "").strip()
    if not file or (da and not toccati and not nuove):
        return None, "non c'è nessun file"
    if len(file) > MASSIMI_FILE or any(len(t) > MASSIMO_FILE for t in file.values()):
        return None, f"è troppo grande: al massimo {MASSIMI_FILE} file da {MASSIMO_FILE // 1000} KB"
    file = {n: pagina_base.monta(t) if n.lower().endswith((".html", ".htm")) else t for n, t in file.items()}
    prima = (da or {}).get("scheda") or {}
    tipo = str(prima.get("tipo") or d.get("tipo") or "")
    if tipo not in ("web", "python", "codice"):
        tipo = "web" if any(n.endswith((".html", ".htm")) for n in file) else "python" if any(n.endswith(".py") for n in file) else "codice"
    s = {"nome": " ".join(str(d.get("nome") or prima.get("nome") or "Programma").split())[:50], "icona": str(d.get("icona") or prima.get("icona") or "🧩")[:4], "tipo": tipo,
         "descrizione": " ".join(str(d.get("descrizione") or prima.get("descrizione") or "").split())[:240], "requisiti": _frasi(d.get("requisiti")) or prima.get("requisiti") or [],
         "internet": bool(d.get("internet") if "internet" in d else prima.get("internet"))}
    vecchie = [] if tutte_le_prove and nuove else list((da or {}).get("prove") or [])
    return {"scheda": s, "file": file, "prove": vecchie + ([nuove] if nuove and tipo != "codice" else []),
            "tolte": list(dict.fromkeys([*((da or {}).get("tolte") or []), *_frasi(d.get("tolte"))])),
            "spiegazione": " ".join(str(d.get("spiegazione") or (da or {}).get("spiegazione") or "").split())[:900]}, ""


async def _chiedi(messaggi: list, massimo: int, **altro):
    """Il cervello più bravo libero adesso. Se sono tutti al limite aspetta: il lavoro è in sottofondo e riprende da solo."""
    from . import capacita

    inizio, detto = time.time(), False
    visione = altro.pop("visione", False)
    preferisci = altro.pop("preferisci", FORTI)
    while True:
        # prima con tutto lo spazio che serve; poi, con uno più corto, ci stanno anche i cervelli che accettano richieste piccole
        for spazio in (massimo, 5200) if massimo > 5200 else (massimo,):
            try:
                msg, chi = await llm.chat(messaggi, visione=visione, max_token=spazio, temperatura=altro.get("temperatura", 0.25), preferisci=preferisci,
                                          attesa=200, ragiona=True, locale=False)
                if (msg.content or "").strip() and (chi != "groq3" or massimo <= 3000):  # quello risponde corto: un programma verrebbe a metà
                    return re.sub(r"<think>.*?</think>", "", msg.content, flags=re.S), chi
            except llm.NessunCervello:
                continue
        sul_pc = None if visione else await capacita._cervello_del_pc(messaggi, inizio, {"max_token": massimo, "temperatura": 0.2})
        if sul_pc and (sul_pc[0].content or "").strip():
            return re.sub(r"<think>.*?</think>", "", sul_pc[0].content, flags=re.S), sul_pc[1]
        pazienza = altro.get("pazienza", 6 * 3600)
        if time.time() - inizio > pazienza:
            raise Problema("i cervelli online gratuiti sono tutti al limite: riprova tra un po'")
        if not detto and time.time() - inizio > 200:
            from . import avvisi

            detto = True
            await avvisi.notifica(f"👩‍💻 Per {(lavoro or {}).get('cosa', 'il programma')} ci metto di più: i cervelli online gratuiti sono al limite. Riprendo da sola appena si "
                                  "liberano.", categoria="suggerimento")
        libero = min((p.pausa_fino for n, p in llm.PROVIDERS.items() if n != "ollama" and not p.lento), default=0)
        await asyncio.sleep(min(max(libero - time.time() + 1, 20), 600, max(1, pazienza)))


async def _scritto(prompt: str, massimo: int = 32000, **altro) -> tuple[str, str]:
    """Il testo intero: se arriva tagliato si fa continuare da dove si era fermato."""
    messaggi = [{"role": "user", "content": prompt}]
    testo, chi = await _chiedi(messaggi, massimo, **altro)
    for _ in range(3):
        if _completo(testo) or not _PARTE.search(testo):
            break
        log.info("Programma tagliato a %d caratteri (%s): lo faccio continuare", len(testo), chi)
        coda = testo[-1800:]
        seguito, chi = await _chiedi(messaggi + [{"role": "assistant", "content": testo}, {"role": "user", "content": (
            "Si è interrotto a metà. Continua ESATTAMENTE dal carattere dopo l'ultimo, senza ripetere niente, senza saluti e senza ```, fino a === FINE ===. Le ultime "
            f"righe erano:\n{coda[-400:]}")}], massimo, **altro)
        testo = _unisci(testo, seguito)
    return testo, chi


def _file_a_parole(file: dict[str, str]) -> str:
    return "\n\n".join(f"--- FILE {n} ---\n{pagina_base.smonta(t).rstrip()}\n--- fine di {n} ---" for n, t in file.items())


def _regole(tipo: str = "") -> str:
    python = _REGOLE_PYTHON.format(librerie=LIBRERIE_PYTHON)
    web = _REGOLE_WEB.format(base=pagina_base.GUIDA.format())
    return {"web": web, "python": python, "codice": _REGOLE_CODICE}.get(tipo) or f"{web}\n\n{python}\n\n{_REGOLE_CODICE}"


def _come_si_prova(tipo: str = "") -> str:
    web, python = _PROVE_WEB.format(), _PROVE_PYTHON
    return {"web": web, "python": python, "codice": ""}.get(tipo, f"{web}\n\n{python}")


# --- Controllarlo a occhio ------------------------------------------------------------------------------------------------------------------------
def nomi_mancanti(albero: ast.AST) -> list[str]:
    """I nomi usati ma mai definiti da nessuna parte: l'errore che salta fuori solo quando si arriva a quella riga."""
    legati = set(dir(builtins)) | {"__name__", "__file__", "__doc__", "__builtins__", "__annotations__", "__spec__", "__package__", "__class__"}
    for n in ast.walk(albero):
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            for a in n.names:
                if a.name == "*" and getattr(n, "module", "") == "stile":  # i mattoni dei documenti: si sa cosa contengono
                    from . import stile_documenti

                    legati.update(x for x in dir(stile_documenti) if not x.startswith("_"))
                    continue
                if a.name == "*":
                    return []
                legati.add((a.asname or a.name).split(".")[0])
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            legati.add(n.name)
        elif isinstance(n, ast.arg):
            legati.add(n.arg)
        elif isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            legati.add(n.id)
        elif isinstance(n, ast.ExceptHandler) and n.name:
            legati.add(n.name)
        elif isinstance(n, (ast.Global, ast.Nonlocal)):
            legati.update(n.names)
        elif isinstance(n, (ast.MatchAs, ast.MatchStar)) and n.name:
            legati.add(n.name)
        elif isinstance(n, ast.MatchMapping) and n.rest:
            legati.add(n.rest)
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("exec", "globals", "locals"):
            return []
    return sorted({n.id for n in ast.walk(albero) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in legati})


def controlla_python(testo: str, vicini: set[str] = frozenset(), nome: str = "") -> list[str]:
    """Cosa non va in un programma Python senza eseguirlo: [] se è a posto."""
    dove = f"{nome}: " if nome else ""
    try:
        albero = ast.parse(testo)
    except SyntaxError as e:
        return [f"{dove}errore di scrittura alla riga {e.lineno}: {e.msg} («{(e.text or '').strip()[:80]}»)"]
    except ValueError as e:
        return [f"{dove}{e}"]
    guai = []
    for n in ast.walk(albero):
        nomi = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""] if isinstance(n, ast.ImportFrom) and not n.level else []
        for libreria in {x.split(".")[0] for x in nomi if x}:
            try:
                c_e = libreria in vicini or libreria in sys.stdlib_module_names or importlib.util.find_spec(libreria) is not None
            except (ImportError, ValueError):
                c_e = False
            if not c_e:
                guai.append(f"{dove}usa la libreria «{libreria}», che su questo computer non c'è")
    mancano = nomi_mancanti(albero)
    if mancano:
        righe = {n.id: n.lineno for n in ast.walk(albero) if isinstance(n, ast.Name) and n.id in mancano}
        guai.append(f"{dove}usa nomi mai definiti: " + ", ".join(f"«{m}» (riga {righe.get(m, '?')})" for m in mancano[:6]))
    return guai


_DA_FUORI = re.compile(r"""<(?:script|link|img|iframe|audio|video|source)\b[^>]*?(?:src|href)\s*=\s*["']?\s*((?:https?:)?//[^"'\s>]+)|@import\s+(?:url\()?["']?\s*((?:https?:)?//[^"')\s]+)|"""
                       r"""url\(\s*["']?\s*((?:https?:)?//[^"')\s]+)""", re.I)
_NON_VA_QUI = re.compile(r"\bindexedDB\b|document\.cookie|serviceWorker|\bshow(?:Save|Open)FilePicker\b|\bwindow\.open\s*\(|(?:top|parent)\s*\.\s*(?:location|document)|\beval\s*\(|new\s+Function\s*\(")
_DA_FINIRE = re.compile(r"(?://|/\*|#|<!--)\s*(?:TODO|FIXME|qui (?:andrebbe|va(?:nno)?)|da (?:completare|implementare|fare)|il resto (?:del codice|rimane|resta)|\.\.\. ?(?:resto|rest|existing))\b"
                        r"|(?://|#|<!--)\s*\.\.\.\s*(?:$|-->)|\blorem ipsum\b", re.I | re.M)


def controlla(corpo: dict) -> list[dict]:
    """I controlli che non hanno bisogno di avviarlo."""
    file, tipo, esiti = corpo["file"], corpo["scheda"]["tipo"], []

    def segna(cosa: str, guai: list[str]):
        esiti.append({"cosa": cosa, "ok": not guai, "perche": "; ".join(guai)[:700]})

    segna("È finito in ogni parte", [f"{n}: c'è un pezzo lasciato da fare («{m.group(0).strip()[:60]}»)" for n, t in file.items() if (m := _DA_FINIRE.search(t))][:4])
    vicini = {Path(n).stem for n in file if n.endswith(".py")}
    guai = []
    for n, t in file.items():
        if n.endswith(".py"):
            guai += controlla_python(t, vicini, n)
            if tipo == "python" and re.search(r"^\s*(?:import|from)\s+(tkinter|pygame|PyQt\d|PySide\d|kivy|wx)\b", t, re.M):
                guai.append(f"{n}: apre una finestra: un programma con la finestra va fatto di tipo web, in index.html")
        elif n.endswith(".json"):
            try:
                json.loads(t)
            except ValueError as e:
                guai.append(f"{n}: JSON scritto male ({e})")
    segna("È scritto bene", guai)
    if tipo == "web":
        pagine = {n: t for n, t in file.items() if n.endswith((".html", ".htm", ".css", ".js"))}
        fuori = [f"{n} prende «{next(g for g in m.groups() if g)[:70]}» da internet" for n, t in pagine.items() if (m := _DA_FUORI.search(t))]
        if not corpo["scheda"].get("internet"):
            fuori += [f"{n} chiede dati a internet: fallo senza, o scrivi \"internet\": true se è proprio quello che serve" for n, t in pagine.items()
                      if re.search(r"\bfetch\s*\(\s*[\"'`]https?:|XMLHttpRequest|new WebSocket", t)]
        segna("Funziona anche senza internet", fuori[:3])
        segna("Usa solo quello che nella finestra funziona", [f"{n} usa «{m.group(0).strip()}», che qui è bloccato" for n, t in pagine.items() if (m := _NON_VA_QUI.search(t))][:3])
        if not any(n.endswith((".html", ".htm")) for n in file):
            segna("C'è la pagina da aprire", ["manca index.html"])
    return esiti


# --- Provarlo davvero: le pagine ----------------------------------------------------------------------------------------------------------------------
# prima che la pagina parta: si raccolgono gli errori, e le domande a schermo si rispondono da sole
_SPIA = """(()=>{const p=window.__prova={errori:[],finestre:[],salvati:null,scaricati:0};
const dove=(x)=>{const m=/\.html?[^\s)]*?:(\d+):\d+/.exec(x&&x.stack||'');return m?' (riga '+m[1]+')':''};
const dillo=(t)=>{t=String(t).slice(0,300);if(/^ResizeObserver loop/.test(t))return;if(p.errori.length<12&&!p.errori.includes(t))p.errori.push(t)};
addEventListener('error',(e)=>{if(e.message)dillo(e.message+(e.lineno?' (riga '+e.lineno+')':''));else if(e.target&&e.target!==window)dillo('non trova '+(e.target.src||e.target.href||e.target.tagName))},true);
addEventListener('unhandledrejection',(e)=>dillo(e.reason&&e.reason.message?e.reason.message+dove(e.reason):e.reason));
const ce=console.error;console.error=function(){dillo([].map.call(arguments,(x)=>x&&x.message?x.message+dove(x):x).join(' '));return ce.apply(console,arguments)};
window.alert=(t)=>{p.finestre.push('alert: '+t)};window.confirm=(t)=>{p.finestre.push('confirm: '+t);return true};window.prompt=(t,v)=>{p.finestre.push('prompt: '+t);return v||'Prova'};
window.print=()=>{p.finestre.push('stampa')};window.open=()=>null;
addEventListener('message',(e)=>{if(e.data&&e.data.morganaProgramma)p.salvati=e.data.dati});
const ael=window.addEventListener;window.addEventListener=function(t){if(t==='beforeunload')return;return ael.apply(window,arguments)};
addEventListener('click',(e)=>{const a=e.target.closest&&e.target.closest('a[download]');if(a)p.scaricati++},true)})();"""

_ESAME = """(async()=>{const aspetta=(ms)=>new Promise((r)=>setTimeout(r,ms));
const vede=(e)=>{const r=e.getBoundingClientRect(),s=getComputedStyle(e);return r.width>0&&r.height>0&&s.visibility!=='hidden'&&s.display!=='none'&&+s.opacity>.05&&!e.disabled&&!e.closest('[inert],[hidden]')};
const TASTI='button,[role=button],input[type=button],input[type=submit],summary,a[href^="#"],[onclick],label[for]';
const nome=(e)=>((e.innerText||e.value||e.getAttribute('aria-label')||e.title||e.id||e.className||e.tagName)+'').trim().replace(/\\s+/g,' ').slice(0,40);
const firma=(e)=>[e.tagName,e.id,e.className,nome(e),JSON.stringify(e.dataset||{})].join('|');
const d=document.documentElement,x={testo:(document.body.innerText||'').trim().length,largo:Math.max(d.scrollWidth,document.body.scrollWidth)-LARGA,campi:0,canvas:document.querySelectorAll('canvas').length,
 tasti:0,provati:0,morti:[],piccoli:[],pallidi:[],tagliati:[],senzaNome:0};
for(const e of document.querySelectorAll('canvas,button,input,select')){const r=e.getBoundingClientRect(),tela=e.tagName==='CANVAS';if(!vede(e)||r.width<(tela?200:30)||r.height<(tela?150:18))continue;let a=r.left,b=r.top,c=r.right,g=r.bottom,chi='';
 for(let f=e.parentElement;f&&f!==document.body;f=f.parentElement){const s=getComputedStyle(f);if(/hidden|clip/.test(s.overflowX+s.overflowY)){const q=f.getBoundingClientRect(),n=[Math.max(a,q.left),Math.max(b,q.top),Math.min(c,q.right),Math.min(g,q.bottom)];if(n[0]>a+3||n[1]>b+3||n[2]<c-3||n[3]<g-3)chi=chi||'<'+f.tagName.toLowerCase()+(f.id?' id="'+f.id+'"':f.className?' class="'+f.className+'"':'')+'>';[a,b,c,g]=n}}
 const k=Math.max(0,c-a)*Math.max(0,g-b)/(r.width*r.height);if(k>.02&&k<.93&&x.tagliati.length<4)x.tagliati.push((tela?'il disegno (canvas)':'«'+nome(e)+'»')+' si vede solo per il '+Math.round(k*100)+'%, lo taglia '+chi+' (overflow: hidden e misure troppo piccole)');
 else if(e.closest('.m-campo')&&r.bottom+scrollY>innerHeight+8)x.tagliati.push('il campo di gioco non sta nella finestra: finisce '+Math.round(r.bottom+scrollY-innerHeight)+' px più in basso')}
const tela=()=>[...document.querySelectorAll('canvas')].map((c)=>{try{const m=document.createElement('canvas');m.width=m.height=24;m.getContext('2d').drawImage(c,0,0,24,24);return m.toDataURL()}catch{return ''}}).join();
const lum=(c)=>{const v=c.map((n)=>{n/=255;return n<=.03928?n/12.92:((n+.055)/1.055)**2.4});return .2126*v[0]+.7152*v[1]+.0722*v[2]};
const visti_c={},num=(s)=>{if(/^rgba?\\(/.test(s))return (s.match(/[\\d.]+/g)||[]).map(Number);if(!visti_c[s]){const k=document.createElement('canvas');k.width=k.height=1;const x=k.getContext('2d');x.fillStyle=s;x.fillRect(0,0,1,1);const v=x.getImageData(0,0,1,1).data;visti_c[s]=[v[0],v[1],v[2],v[3]/255]}return visti_c[s]};
for(const e of [...document.querySelectorAll('body *')].slice(0,900)){if(![...e.childNodes].some((n)=>n.nodeType===3&&n.textContent.trim().length>1)||!vede(e))continue;
 let f=e,sf=null;const veli=[];while(f){const s=getComputedStyle(f);if(s.backgroundImage!=='none')break;const b=num(s.backgroundColor);if(b.length>=3&&(b[3]===undefined||b[3]>.95)){sf=b;break}if(b[3]>.02)veli.push(b);
  if(/absolute|fixed/.test(s.position)&&f.parentElement&&f.parentElement.querySelector(':scope>canvas,:scope>img,:scope>video,:scope>svg'))break;f=f.parentElement}
 if(sf)for(const v of veli.reverse())sf=[0,1,2].map((i)=>v[i]*v[3]+sf[i]*(1-v[3]));
 if(!sf)continue;const t=num(getComputedStyle(e).color);if(t[3]!==undefined&&t[3]<.95)continue;const a=lum(t.slice(0,3)),b=lum(sf.slice(0,3)),k=(Math.max(a,b)+.05)/(Math.min(a,b)+.05);
 if(k<2.2&&x.pallidi.length<5)x.pallidi.push(nome(e))}
const tasti=[...document.querySelectorAll(TASTI)].filter(vede);x.tasti=tasti.length;
for(const e of tasti){const r=e.getBoundingClientRect();if((r.height<MINIMO||r.width<MINIMO)&&e.tagName!=='LABEL'&&e.tagName!=='A'&&x.piccoli.length<5)x.piccoli.push(nome(e)+' '+Math.round(r.width)+'×'+Math.round(r.height));
 if(!(e.innerText||e.value||e.getAttribute('aria-label')||e.title||'').trim())x.senzaNome++}
if(!TOCCA)return x;
const riempi=()=>{for(const e of document.querySelectorAll('input,textarea,select')){if(!vede(e))continue;x.campi++;const t=e.type;
 if(e.tagName==='SELECT'){if(e.options.length>1)e.selectedIndex=1}else if(['checkbox','radio','button','submit','file','range','color','hidden'].includes(t))continue;
 else if(!e.value)e.value=t==='number'?'12':t==='date'?'2026-05-20':t==='time'?'10:30':t==='email'?'prova@esempio.it':t==='month'?'2026-05':/^(decimal|numeric)$/.test(e.inputMode)||/import|prezz|quant|num|et[aà]|peso|alt/i.test(e.id+e.name+e.placeholder)?'12':'Prova';
 e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}))}};
riempi();const visti=new Set(),ULTIMI=/annull|cancell|elimin|svuot|azzer|reset|esci|chiudi|\\bx\\b|×|🗑|🧹|^no$|elimina|rimuov/i,ultimo=(e)=>ULTIMI.test(nome(e))||ULTIMI.test(e.title||'')||ULTIMI.test(e.getAttribute('aria-label')||''),scheda=(e)=>e.matches('[data-vista],[role=tab]')||!!e.closest('nav,[role=tablist],.linguette'),fine=performance.now()+9000;
while(performance.now()<fine&&x.provati<45){const finestra=document.querySelector('dialog[open],[role=dialog]:not([hidden])'),dentro=finestra&&vede(finestra)?[...finestra.querySelectorAll(TASTI)].filter((e)=>vede(e)&&!visti.has(firma(e))):[],liberi=dentro.length?dentro:[...document.querySelectorAll(TASTI)].filter((e)=>vede(e)&&!visti.has(firma(e)));
 const b=liberi.find((e)=>!ultimo(e)&&!scheda(e))||liberi.find((e)=>!ultimo(e))||liberi[0];if(!b)break;visti.add(firma(b));let mosso=0;const o=new MutationObserver(()=>{mosso=1});o.observe(d,{subtree:true,childList:true,attributes:true,characterData:true});
 const prima=[tela(),__prova.finestre.length,__prova.scaricati,scrollY,location.hash,document.activeElement&&document.activeElement!==b?1:0].join('~'),campi=[...document.querySelectorAll('input,textarea,select')].map((e)=>e.value+e.checked).join('|');
 try{b.click()}catch(e){__prova.errori.push(String(e))}await aspetta(90);x.provati++;
 const dopo=[tela(),__prova.finestre.length,__prova.scaricati,scrollY,location.hash,document.activeElement&&document.activeElement!==b?1:0].join('~');
 if(!mosso&&prima===dopo&&campi===[...document.querySelectorAll('input,textarea,select')].map((e)=>e.value+e.checked).join('|')&&b.tagName!=='LABEL')x.morti.push(nome(b));o.disconnect();
 if(x.provati%8===0||document.querySelector('dialog[open]')&&!finestra||[...document.querySelectorAll('input,textarea')].some((e)=>vede(e)&&!e.value&&!/checkbox|radio|button|submit|file|range|color|hidden/.test(e.type)))riempi()}
return x})()"""

# ogni linguetta deve mostrare la sua schermata, e la schermata deve avere dentro qualcosa
_LINGUETTE = """(async()=>{const guai=[],vede=(e)=>e.checkVisibility?e.checkVisibility({visibilityProperty:true}):e.getClientRects().length>0;
const l=[...document.querySelectorAll('[data-vista],[role=tab][aria-controls],[data-tab],[data-view],[data-page],[data-section]')].filter(vede).slice(0,8);
for(const b of l){const k=b.dataset.vista||b.getAttribute('aria-controls')||b.dataset.tab||b.dataset.view||b.dataset.page||b.dataset.section,s=document.getElementById(k);if(!s||s===b)continue;
 b.click();await new Promise((r)=>setTimeout(r,450));const n=(b.innerText||k).trim().slice(0,30);
 if(!vede(s))guai.push('toccando «'+n+'» la sua schermata resta nascosta');else if(!(s.innerText||'').trim()&&!s.querySelector('canvas,svg,img,input,button'))guai.push('la schermata «'+n+'» è vuota: scrivi almeno cosa ci comparirà e come cominciare')}
return {quante:l.length,guai}})()"""

_ATTREZZI_PROVE = """(async()=>{const __da=[],__esiti=[];
const aspetta=(ms)=>new Promise((r)=>setTimeout(r,ms));
const __vede=(e)=>e.checkVisibility?e.checkVisibility({visibilityProperty:true}):e.getClientRects().length>0;
const c=(s)=>{if(typeof s!=='string')return s;const l=[...document.querySelectorAll(s)];return l.find(__vede)||l[0]||null};
const __trova=(s)=>{if(typeof s!=='string')return s;try{const e=c(s);if(e)return e}catch{}const t=s.toLowerCase().trim();
 const l=[...document.querySelectorAll('button,a,[role=button],[role=tab],label,summary,[onclick],input[type=button],input[type=submit]')],tutti=[...l.filter(__vede),...l.filter((e)=>!__vede(e))],n=(e)=>(e.innerText||e.value||e.getAttribute('aria-label')||'').toLowerCase().trim();
 return tutti.find((e)=>n(e)===t)||tutti.find((e)=>n(e).includes(t))};
const __nasconde=(e)=>{const chi=(f)=>'<'+f.tagName.toLowerCase()+(f.id?' id="'+f.id+'"':f.className&&typeof f.className==='string'?' class="'+f.className+'"':'')+'>';
 for(let f=e;f&&f!==document.documentElement;f=f.parentElement){const s=getComputedStyle(f);
  if(f!==e&&/^(canvas|svg|img|video|select)$/i.test(f.tagName))return 'sta dentro '+chi(f)+', che non mostra quello che contiene: lì ci vuole un <div>';
  if(f.tagName==='DIALOG'&&!f.open)return 'sta in una finestra chiusa, '+chi(f);if(s.display==='none')return 'lo nasconde '+chi(f)+(f.hidden?' (ha hidden)':' (ha display: none)');
  if(s.visibility==='hidden'&&(!f.parentElement||getComputedStyle(f.parentElement).visibility!=='hidden'))return 'lo nasconde '+chi(f)+' (ha visibility: hidden)';
  if(f.parentElement&&f.parentElement.tagName==='DETAILS'&&!f.parentElement.open&&f.tagName!=='SUMMARY')return 'sta dentro '+chi(f.parentElement)+' chiuso'}return ''};
const __aspetta=async(come,s,cosa)=>{let e=null;for(let i=0;i<14;i++){e=come(s);if(e&&(__vede(e)||e.type==='hidden'||e.type==='file'||e.labels&&[...e.labels].some(__vede)))return e;await aspetta(50)}
 throw new Error(e?cosa+' «'+(typeof s==='string'?s:e.id||e.tagName)+'» esiste ma sullo schermo non si vede, quindi chi usa il programma non può toccarlo: '+(__nasconde(e)||'la sua parte resta nascosta, o prima va aperta'):'non trovo '+cosa+' «'+s+'»')};
const tocca=async(s)=>{const e=await __aspetta(__trova,s,'il tasto');for(const t of ['pointerdown','mousedown','pointerup','mouseup'])e.dispatchEvent(new (t[0]==='p'?PointerEvent:MouseEvent)(t,{bubbles:true,cancelable:true}));e.click();await aspetta(70);return e};
const scrivi=async(s,v)=>{const e=await __aspetta(c,s,'il campo');const k=e.type==='checkbox'||e.type==='radio'?'checked':'value';
 const g=Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e),k);e.focus&&e.focus();g&&g.set?g.set.call(e,v):e[k]=v;e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));await aspetta(40);return e};
const testo=(s='body')=>{const e=c(s);if(!e)throw new Error('non trovo «'+s+'»');return e.value!==undefined&&/^(INPUT|TEXTAREA|SELECT)$/.test(e.tagName)?String(e.value):(e.innerText||e.textContent||'').trim()};
const quanti=(s)=>document.querySelectorAll(s).length;
const tieni=async(k,ms=300,s)=>{const e=s?c(s):document.activeElement||document.body,ev=(t)=>e.dispatchEvent(new KeyboardEvent(t,{key:k,code:k===' '?'Space':k.length===1?'Key'+k.toUpperCase():k,bubbles:true,cancelable:true}));
 ev('keydown');await aspetta(Math.min(Math.max(+ms||0,40),3000));ev('keyup');await aspetta(40)};
const tasto=(k,s)=>tieni(k,110,s);
const prova=(n,f)=>__da.push([String(n),f]);
try{
__CODICE__
}catch(e){return [{nome:'le prove si leggono',ok:false,perche:String(e&&e.message||e)}]}
for(const [nome,f] of __da){let ok,perche='';const __gia=__prova.errori.length;try{ok=await Promise.race([(async()=>f())(),aspetta(7000).then(()=>{throw new Error('dopo 7 secondi non ha finito')})]);if(ok===undefined)continue;
 if(!ok){let s='';try{s=typeof g!=='undefined'&&g&&g.stato?'il gioco era «'+g.stato+'» con '+g.punti+' punti; ':''}catch{}
  perche='la prova ha dato falso. In quel momento '+s+'sullo schermo c\\'era: «'+(document.body.innerText||'').replace(/\\s+/g,' ').trim().slice(0,220)+'»'}}catch(e){ok=false;perche=String(e&&e.message||e)}
 if(__prova.errori.length>__gia){ok=false;perche=(perche?perche+'; ':'')+'errore nella pagina: '+__prova.errori.slice(__gia).join('; ')}
 __esiti.push({nome,ok:!!ok,perche:perche.slice(0,400)})}
return __esiti})()"""


def _tremola(codice: str) -> bool:
    """Un disegno su tela con dei numeri a caso dentro: cambierebbe forma a ogni fotogramma."""
    for m in re.finditer(r"\bdisegna\w*\s*(?:[:=]\s*(?:function\s*)?)?\([^()]*\)\s*(?:=>\s*)?\{", codice):
        aperte, i = 1, m.end()
        while i < len(codice) and aperte:
            aperte += {"{": 1, "}": -1}.get(codice[i], 0)
            i += 1
        dentro = codice[m.end():i]
        if re.search(r"Math\.random\(|\bM\.casuale\(", dentro) and re.search(r"\.(?:lineTo|arc|fillRect|ellipse|translate|rotate)\(", dentro):
            return True
    return False


def _con_riga(testo: str, codice: str) -> str:
    """«x is not defined (riga 57)» → con accanto cosa c'è scritto in quella riga: chi corregge va a colpo sicuro."""
    righe, viste = codice.split("\n"), set()

    def metti(m):
        n = int(m.group(1))
        riga = righe[n - 1].strip() if 0 < n <= len(righe) else ""
        if not riga or n in viste or "<!--BASE" in riga:
            return m.group(0)
        viste.add(n)
        return f"(riga {n}: «{riga[:160]}»)"
    return re.sub(r"\(riga (\d+)\)", metti, testo)


async def prova_web(corpo: dict, avanza=None) -> tuple[list[dict], bytes | None, list[str]]:
    """(le prove una per una, la foto, le cose da sapere ma non gravi)."""
    from . import migliorie

    s, file = corpo["scheda"], corpo["file"]
    principale = _principale(s, file)
    esiti: list[dict] = []
    appunti: list[str] = []

    async def segna(cosa: str, ok, perche: str = "") -> bool:
        esiti.append({"cosa": cosa, "ok": bool(ok), "perche": "" if ok else _con_riga(perche, file.get(principale, ""))[:900]})
        if avanza:
            await avanza(cosa)
        return bool(ok)

    async with migliorie._Browser() as b:
        cartella = b.profilo / "programma"
        for nome, testo in file.items():
            _scrivi_file(cartella / nome, testo)
        await b.manda("Page.addScriptToEvaluateOnNewDocument", source=_SPIA)

        async def apri(w: int, h: int, salvati: dict | None = None) -> dict:
            _scrivi_file(cartella / principale, con_memoria(file[principale], salvati))
            await b.misura(w, h)
            await b.manda("Page.navigate", url=(cartella / principale).as_uri() + f"?{time.time()}")
            fine = time.time() + 8
            while time.time() < fine and await b.js("document.readyState==='complete'&&!!window.__prova") is not True:
                await asyncio.sleep(0.1)
            await asyncio.sleep(0.5)
            return await b.js("window.__prova") or {"errori": ["la pagina non finisce di caricarsi"], "salvati": None}

        try:
            p = await apri(1100, 720)
            foto = await b.foto()
            corpo["foto"] = [foto]
            if not await segna("Si apre senza errori", not p["errori"], "; ".join(p["errori"][:4])):
                return esiti, foto, appunti
            x = await b.js(_ESAME.replace("LARGA", "1100").replace("MINIMO", "20").replace("TOCCA", "false")) or {}
            await segna("Si vede qualcosa", (x.get("testo", 0) > 8 or x.get("canvas") or x.get("tasti")) and migliorie._coperto(foto) > 0.02, "la pagina è vuota")
            await segna("Sta nella finestra", x.get("largo", 0) <= 3, f"a 1100 px di larghezza esce di lato di {x.get('largo')} px")
            if x.get("tagliati"):
                await segna("Niente è tagliato", False, "; ".join(x["tagliati"]))
            # le prove scritte con il programma, ognuna su una pagina appena aperta
            for codice in corpo["prove"]:
                await apri(1100, 720)
                for e in await b.js(_ATTREZZI_PROVE.replace("__CODICE__", codice)) or [{"nome": "le prove si leggono", "ok": False, "perche": "errore di scrittura nel codice delle prove"}]:
                    if e["nome"] not in (corpo.get("tolte") or []):
                        await segna(e["nome"][:120], e["ok"], e["perche"])
                if len(corpo["foto"]) < 2:  # com'è con dentro qualcosa
                    corpo["foto"].append(await b.foto())
            await apri(1100, 720)
            linguette = await b.js(_LINGUETTE) or {}
            if linguette.get("quante", 0) > 1:
                await segna("Ogni schermata si apre", not linguette["guai"], "; ".join(linguette["guai"][:4]))
            # si tocca tutto, come farebbe chi lo prova la prima volta
            await apri(1100, 720)
            x = await b.js(_ESAME.replace("LARGA", "1100").replace("MINIMO", "20").replace("TOCCA", "true")) or {}
            for t in ("ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", " ", "Enter", "Escape"):
                await b.manda("Input.dispatchKeyEvent", type="keyDown", key=t, code="Space" if t == " " else t)
                await b.manda("Input.dispatchKeyEvent", type="keyUp", key=t, code="Space" if t == " " else t)
            for fx, fy in ((0.5, 0.5), (0.3, 0.6), (0.7, 0.4)):
                await b.clic(1100 * fx, 720 * fy)
            await asyncio.sleep(0.4)
            p = await b.js("window.__prova") or {"errori": ["la pagina si è chiusa mentre la provavo"], "salvati": None}
            await segna("Toccando tutti i tasti non si rompe", not p["errori"], "; ".join(p["errori"][:4]))
            morti = x.get("morti") or []
            if morti:
                nomi = ", ".join(f"«{m}»" for m in morti[:6])
                if len(morti) >= 2 and len(morti) > x.get("provati", 0) / 2:
                    await segna("I tasti fanno qualcosa", False, f"premuti {x.get('provati')} tasti, {len(morti)} non fanno niente: {nomi}")
                else:
                    appunti.append(f"premendoli non è cambiato niente (forse è giusto così, controlla): {nomi}")
            if any(_tremola(pagina_base.smonta(t)) for t in file.values()):
                appunti.append("dentro disegna ci sono numeri a caso: le forme cambiano a ogni fotogramma e tremano; sceglili quando l'oggetto nasce e conservali")
            if x.get("senzaNome"):
                appunti.append(f"{x['senzaNome']} tasti senza una scritta né aria-label")
            # richiusa e riaperta: quello che aveva salvato c'è ancora, e non la manda in errore
            salvati = p.get("salvati")
            if salvati:
                p = await apri(1100, 720, salvati)
                await segna("Riaperta, ritrova i dati salvati", not p["errori"], "con i dati salvati va in errore: " + "; ".join(p["errori"][:3]))
                p = await apri(1100, 720, {k: "{rotto" for k in salvati})
                if p["errori"]:
                    appunti.append("se i dati salvati sono rovinati va in errore: leggili dentro try/catch e riparti da vuoto")
            elif re.search(r"localStorage|\bM\.salva\(", suo := "".join(pagina_base.smonta(t) for t in file.values())) and "M.gioco(" not in suo:
                appunti.append("salva dei dati ma toccando i tasti non ha salvato niente: controlla")
            # sul telefono
            p = await apri(390, 780)
            await b.manda("Emulation.setDeviceMetricsOverride", width=390, height=780, deviceScaleFactor=1, mobile=True)
            await asyncio.sleep(0.3)
            corpo["foto"].append(await b.foto())
            x = await b.js(_ESAME.replace("LARGA", "390").replace("MINIMO", "30").replace("TOCCA", "false")) or {}
            await segna("Va bene anche sul telefono", not p["errori"] and x.get("largo", 0) <= 3,
                        "; ".join(p["errori"][:2]) or f"su uno schermo di 390 px esce di lato di {x.get('largo')} px (manca il viewport o qualcosa ha una larghezza fissa)")
            if x.get("tagliati"):
                await segna("Sul telefono niente è tagliato", False, "a 390×780: " + "; ".join(x["tagliati"]))
            if x.get("piccoli"):
                appunti.append("tasti troppo piccoli per un dito: " + ", ".join(x["piccoli"]))
            if x.get("pallidi"):
                await segna("Le scritte si leggono", False, "testo quasi dello stesso colore dello sfondo: " + ", ".join(f"«{t}»" for t in x["pallidi"]))
            return esiti, foto, appunti
        except asyncio.TimeoutError:
            await segna("Non si blocca", False, "la pagina si è bloccata per più di 25 secondi: c'è un ciclo che non finisce mai")
            return esiti, None, appunti


# --- Provarlo davvero: gli script -------------------------------------------------------------------------------------------------------------------------
_AVVIO_PROVE = '''import builtins, contextlib, io, json, os, runpy, sys, traceback
sys.path.insert(0, os.getcwd())
_input_vero = builtins.input


def esegui_con(risposte=(), file="__PRINCIPALE__"):
    pronte, uscita = iter([str(r) for r in risposte]), io.StringIO()

    def finto(domanda=""):
        print(domanda, end="")
        try:
            r = next(pronte)
        except StopIteration:
            raise KeyboardInterrupt  # finite le risposte, il programma si ferma qui
        print(r)
        return r

    builtins.input = finto
    try:
        with contextlib.redirect_stdout(uscita):
            try:
                runpy.run_path(file, run_name="__main__")
            except (SystemExit, KeyboardInterrupt):
                pass
    finally:
        builtins.input = _input_vero
    return uscita.getvalue()


def _riga(e):
    pezzi = [f for f in traceback.extract_tb(e.__traceback__) if "_avvio_prove" not in f.filename and "runpy" not in f.filename]
    dove = f" ({os.path.basename(pezzi[-1].filename)}, riga {pezzi[-1].lineno}: {pezzi[-1].line})" if pezzi else ""
    return f"{type(e).__name__}: {e}{dove}"[:600]


esiti = []
for i, codice in enumerate(json.load(open("_prove.json", encoding="utf-8"))):
    spazio = {"__name__": "prove", "esegui_con": esegui_con}
    try:
        exec(compile(codice, f"prove_{i}.py", "exec"), spazio)
    except BaseException as e:
        esiti.append({"nome": "le prove si leggono", "ok": False, "perche": _riga(e)})
        continue
    for nome, f in list(spazio.items()):
        if nome.startswith("prova") and callable(f):
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    r = f()
                esiti.append({"nome": nome[6:].replace("_", " ") or nome, "ok": r is not False, "perche": "" if r is not False else "la prova ha dato falso"})
            except BaseException as e:
                esiti.append({"nome": nome[6:].replace("_", " ") or nome, "ok": False, "perche": _riga(e)})
if not any(e["ok"] for e in esiti):  # nessuna prova buona: almeno deve partire
    try:
        testo = esegui_con([])
        esiti.insert(0, {"nome": "Parte senza errori", "ok": True, "perche": "", "uscita": testo[:1500]})
    except BaseException as e:
        esiti.insert(0, {"nome": "Parte senza errori", "ok": False, "perche": _riga(e)})
json.dump(esiti, open("_esiti.json", "w", encoding="utf-8"), ensure_ascii=False)
'''


async def prova_python(corpo: dict, avanza=None) -> tuple[list[dict], None, list[str]]:
    from . import laboratorio

    file, principale = corpo["file"], _principale(corpo["scheda"], corpo["file"])
    cartella = Path(tempfile.mkdtemp(prefix="morgana_prog_"))
    try:
        for nome, testo in file.items():
            _scrivi_file(cartella / nome, testo)
        _scrivi_file(cartella / "_prove.json", json.dumps(corpo["prove"], ensure_ascii=False))
        if avanza:
            await avanza("Eseguo le prove")
        codice, _, stderr = await asyncio.to_thread(laboratorio._esegui, cartella, _AVVIO_PROVE.replace("__PRINCIPALE__", principale), "_avvio_prove.py")
        try:
            esiti = json.loads((cartella / "_esiti.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            esiti = [{"nome": "Parte senza errori", "ok": False, "perche": laboratorio._errore_utile(stderr) or f"si è fermato da solo (codice {codice})"}]
        return [{"cosa": e["nome"][:120], "ok": bool(e["ok"]), "perche": e.get("perche", "")} for e in esiti if e["nome"] not in (corpo.get("tolte") or [])], None, []
    finally:
        shutil.rmtree(cartella, ignore_errors=True)


# PowerShell legge lo script senza avviarlo e dice dove non torna
_LEGGI_PS = "$e=$null;$t=$null;[void][Management.Automation.Language.Parser]::ParseFile($env:SCRIPT_DA_LEGGERE,[ref]$t,[ref]$e);$e|%{\"riga $($_.Extent.StartLineNumber): $($_.Message)\"};exit [int]($e.Count -gt 0)"


def _controlla_scrittura(cartella: Path, nome: str) -> dict | None:
    """Il compilatore (o il lettore) di quel linguaggio, se su questo computer c'è. None se non si può controllare."""
    import os

    est = Path(nome).suffix.lower()
    if est == ".ps1" and sys.platform == "win32":
        comando, ambiente = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", _LEGGI_PS], {**os.environ, "SCRIPT_DA_LEGGERE": str(cartella / nome)}
    elif (c := COMPILATORI.get(est)) and (programma := shutil.which(c[0])):
        comando, ambiente = [programma, *c[1:], nome], None
    else:
        return None
    r = subprocess.run(comando, cwd=cartella, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, creationflags=SENZA_FINESTRA, env=ambiente)
    return {"cosa": f"{nome} si compila", "ok": r.returncode == 0, "perche": (r.stderr or r.stdout).replace(str(cartella), "")[-600:]}


async def prova_codice(corpo: dict) -> tuple[list[dict], None, list[str]]:
    """Gli altri linguaggi: se qui c'è il loro compilatore si controlla la scrittura, se no lo si dice chiaramente."""
    esiti, provati = [], set()
    cartella = Path(tempfile.mkdtemp(prefix="morgana_prog_"))
    try:
        for nome, testo in corpo["file"].items():
            _scrivi_file(cartella / nome, testo)
        for nome in corpo["file"]:
            esito = await asyncio.to_thread(_controlla_scrittura, cartella, nome)
            if esito:
                provati.add(nome)
                esiti.append(esito)
    except (OSError, subprocess.TimeoutExpired) as e:
        log.debug("Compilatore: %s", e)
    finally:
        shutil.rmtree(cartella, ignore_errors=True)
    return esiti, None, [f"NON PROVATO QUI: è scritto bene ({', '.join(sorted(provati))}), ma non l'ho eseguito" if provati else "NON PROVATO QUI: su questo computer non c'è di che eseguirlo, l'ho solo controllato leggendolo"]


async def prova(corpo: dict, avanza=None) -> tuple[list[dict], bytes | None, list[str]]:
    esiti = controlla(corpo)
    if any(not e["ok"] for e in esiti if e["cosa"] in ("È scritto bene", "C'è la pagina da aprire")):
        return esiti, None, []  # non partirebbe nemmeno
    tipo = corpo["scheda"]["tipo"]
    for volta in range(3):
        try:
            altri, foto, appunti = await (prova_web(corpo, avanza) if tipo == "web" else prova_python(corpo, avanza) if tipo == "python" else prova_codice(corpo))
            return esiti + altri, foto, appunti
        except Exception as e:  # noqa: BLE001 - il computer è molto occupato e il browser nascosto non è partito: si riprova, e se no lo si dice
            log.warning("Prova non riuscita (%d): %s %s", volta + 1, type(e).__name__, e)
            motivo = str(e) or "la finestra nascosta per le prove non ha risposto"
            await asyncio.sleep(2 + 4 * volta)
    return esiti, None, [f"NON PROVATO: {motivo}"]


# --- Il secondo paio d'occhi --------------------------------------------------------------------------------------------------------------------------------
_GIUDICE = """Controlli i programmi prima che arrivino all'utente. Sei severa sulle cose chieste e di buon senso sul resto.

L'UTENTE HA CHIESTO
{richiesta}

COSA DOVREBBE FARE
{requisiti}

PROVE FATTE: {prove}
{appunti}{foto}{base}
IL PROGRAMMA
{file}

Leggi il codice e cerca: cose chieste che mancano o sono finte; errori veri (conti sbagliati, casi limite, dati persi, un tasto che non fa quello che dice); testi in una lingua sbagliata. Nelle foto
cerca: scritte tagliate o una sull'altra, cose fuori posto, una schermata brutta, spoglia o confusa, il telefono che non ci sta. Non inventare problemi e non chiedere funzioni in più. Rispondi SOLO con JSON:
{{"mancano": [{{"cosa": "il problema, preciso, con il punto del codice", "grave": true}}]}}
grave = l'utente se ne accorgerebbe e resterebbe deluso. Lista vuota se va bene."""


def _schermate(foto: list[bytes]) -> bytes:
    """Le foto della prova in una sola: a sinistra appena aperta e dopo averla usata, a destra il telefono."""
    import io

    from PIL import Image

    grandi, stretta = [], None
    for f in foto:
        im = Image.open(io.BytesIO(f)).convert("RGB")
        if im.width > im.height:
            grandi.append(im.resize((880, round(im.height * 880 / im.width)), Image.LANCZOS))
        else:
            stretta = im
    alto = sum(im.height + 10 for im in grandi) - 10 if grandi else 780
    if stretta:
        k = min(1.0, alto / stretta.height)
        stretta = stretta.resize((round(stretta.width * k), round(stretta.height * k)), Image.LANCZOS)
    tela = Image.new("RGB", ((880 if grandi else 0) + (stretta.width + 10 if stretta else 0), alto), "#808590")
    y = 0
    for im in grandi:
        tela.paste(im, (0, y))
        y += im.height + 10
    if stretta:
        tela.paste(stretta, (tela.width - stretta.width, 0))
    b = io.BytesIO()
    tela.save(b, "JPEG", quality=88, subsampling=0)
    return b.getvalue()


async def giudica(corpo: dict, richiesta: str, esiti: list[dict], appunti: list[str], foto: bytes | None) -> list[dict]:
    import base64

    testo = _GIUDICE.format(richiesta=richiesta[:3000], requisiti="\n".join(f"- {r}" for r in corpo["scheda"]["requisiti"]) or "-", prove="; ".join(e["cosa"] for e in esiti if e["ok"])[:900],
                            appunti="DA GUARDARE: " + "; ".join(appunti)[:900] + "\n" if appunti else "", foto="Nelle foto: appena aperta, sotto dopo averla usata (i dati sono quelli delle prove), a destra sul telefono.\n" if foto else "",
                            base="<!--BASE--> porta uno stile e un oggetto M già provati (finestre, grafici, salvataggi, motore dei giochi): quelli funzionano.\n" if any(pagina_base.smonta(x) != x for x in corpo["file"].values()) else "",
                            file=_file_a_parole(corpo["file"])[:42000])
    if foto:
        try:
            foto = await asyncio.to_thread(_schermate, corpo.get("foto") or [foto])
        except Exception as e:  # noqa: BLE001 - una foto rovinata non ferma il controllo
            log.debug("Schermate: %s", e)
    for con_foto in ((True, False) if foto else (False,)):
        contenuto = [{"type": "text", "text": testo}, {"type": "image_url", "image_url": {"url": f"data:image/{'png' if foto[:4] == bytes([137, 80, 78, 71]) else 'jpeg'};base64," + base64.b64encode(foto).decode()}}] if con_foto else testo
        try:
            risposta, chi = await _chiedi([{"role": "user", "content": contenuto}], 3000, visione=con_foto, preferisci=GIUDICI, temperatura=0.1, pazienza=0)
        except Problema:
            continue
        d = _json(risposta)
        if isinstance(d.get("mancano"), list):
            trovati = [{"cosa": " ".join(str(m.get("cosa")).split())[:400], "grave": bool(m.get("grave"))} for m in d["mancano"] if isinstance(m, dict) and m.get("cosa")][:8]
            log.info("Programma guardato da %s: %d cose da sistemare (%d gravi)", chi, len(trovati), sum(m["grave"] for m in trovati))
            return trovati
    return []


# --- Il lavoro intero --------------------------------------------------------------------------------------------------------------------------------------------
async def _passo(testo: str):
    if lavoro:
        lavoro["passo"] = testo
    try:
        from . import avvisi

        await avvisi.invia_a_tutti({"tipo": "fase", "testo": f"👩‍💻 {testo}", "canale": (lavoro or {}).get("canale", "")})
    except Exception:  # noqa: BLE001 - senza finestre aperte non c'è niente da mostrare
        pass


def _valore(esiti: list[dict]) -> float:
    """Quanto è riuscita una versione: per tenere la migliore anche se l'ultima correzione l'ha peggiorata."""
    if not esiti:
        return 0
    gravi = {"Si apre senza errori", "È scritto bene", "Parte senza errori", "Non si blocca", "C'è la pagina da aprire"}
    return sum(e["ok"] for e in esiti) / len(esiti) - 2 * sum(not e["ok"] and e["cosa"] in gravi for e in esiti)


async def costruisci(richiesta: str, prompt: str, da: dict | None = None, giudizio: bool = True, giri: int = GIRI) -> tuple[dict, list[dict], list[str], bytes | None]:
    """Scrive, prova, corregge. (il programma, le prove, cosa resta da sapere, la foto)."""
    corpo, perche = None, ""
    await _passo("Scrivo il programma")
    for tentativo in range(2):
        testo, chi = await _scritto(prompt + (f"\n\nLa risposta di prima non andava bene: {perche}. Rispondi con le parti esatte." if perche else ""))
        corpo, perche = _corpo(testo, da)
        if corpo:
            log.info("Programma «%s» scritto da %s: %d file, %d caratteri, %d gruppi di prove", corpo["scheda"]["nome"], chi, len(corpo["file"]),
                     sum(map(len, corpo["file"].values())), len(corpo["prove"]))
            break
        log.info("Risposta non utilizzabile (%s): %s", chi, perche)
    if not corpo:
        raise Problema(f"non sono riuscita a scriverlo ({perche})")
    migliore, giudicato, guai_prima, prima = None, 0, [], None
    for giro in range(1, giri + 1):
        await _passo("Lo provo" if giro == 1 else f"Lo riprovo ({giro}ª volta)")
        esiti, foto, appunti = await prova(corpo)
        rotte = [e for e in esiti if not e["ok"]]
        if prima is not None:  # gli errori spariti: come li ha risolti serve anche alla prossima
            ancora = {e["cosa"] for e in rotte}
            for e in guai_prima:
                if e["cosa"] not in ancora:
                    esperienza.corretto(e["perche"], prima, _file_a_parole(corpo["file"]), corpo["scheda"]["tipo"])
        restano: list[dict] = []
        if not rotte and giudizio and giudicato < 2:
            giudicato += 1
            await _passo("Ricontrollo che ci sia tutto")
            restano = await giudica(corpo, richiesta, esiti, appunti, foto)
        gravi = [m for m in restano if m["grave"]]
        valore = _valore(esiti) + (0.5 if not rotte else 0) - 0.05 * len(gravi)
        if not migliore or valore >= migliore[0]:
            note = [e["perche"] and f"{e['cosa']}: {e['perche']}" or e["cosa"] for e in rotte] + [m["cosa"] for m in gravi] + [a for a in appunti if a.startswith("NON PROVATO")]
            migliore = (valore, corpo, esiti, note, foto, gravi, appunti)
        log.info("Programma «%s», giro %d: %d prove su %d, %d mancanze%s", corpo["scheda"]["nome"], giro, len(esiti) - len(rotte), len(esiti), len(gravi),
                 "".join(f"; non va «{e['cosa']}»: {str(e['perche'])[:140]}" for e in rotte[:3]))
        if (not rotte and not gravi) or giro == giri:
            break
        peggio = ""
        if valore < migliore[0]:  # la correzione ha peggiorato: si riparte dalla versione migliore, sapendo che quella strada non va
            peggio = "\nUna correzione già tentata su questa versione ha rotto altro (" + "; ".join(e["cosa"] for e in rotte)[:300] + "): scegli una strada diversa."
            _, corpo, esiti, _, _, gravi, appunti = migliore
            rotte = [e for e in esiti if not e["ok"]]
        await _passo("Correggo: " + (rotte[0]["cosa"] if rotte else gravi[0]["cosa"])[:60])
        elenco = ("\n".join(f"- {e['cosa']}: {e['perche']}" for e in rotte) or "\n".join(f"- {m['cosa']}" for m in gravi)) + peggio
        guai_prima, prima = rotte, _file_a_parole(corpo["file"])
        try:
            nuovo, perche = None, ""
            for _ in range(2):
                testo, chi = await _scritto(_AGGIUSTA.format(
                    programma=corpo["scheda"]["nome"], richiesta=richiesta[:2500], rotte=elenco[:3500], appunti="DA GUARDARE\n- " + "\n- ".join(appunti) + "\n" if appunti else "",
                    file=prima, vecchie="\n\n".join(corpo["prove"])[:9000] or "(nessuna)", regole=_regole(corpo["scheda"]["tipo"]),
                    principale=_principale(corpo["scheda"], corpo["file"])) + (f"\n\nLa correzione di prima non si poteva applicare: {perche}. Manda il FILE intero." if perche else ""), pazienza=1500)
                nuovo, perche = _corpo(testo, corpo, tutte_le_prove=True)
                if nuovo:
                    break
            if not nuovo:
                break
            corpo = nuovo
        except Problema:
            break  # senza cervelli per correggere si tiene la versione migliore
    _, corpo, esiti, note, foto, _, _ = migliore
    return corpo, esiti, note, foto


def _controlla_richiesta(richiesta: str):
    motivo = limiti.vietato(richiesta)
    if motivo:
        raise Problema(f"questo non lo faccio: {motivo}")


async def crea(richiesta: str) -> tuple[dict, list[str], bytes | None, str]:
    from . import riservato

    _controlla_richiesta(richiesta)
    richiesta = riservato.nascondi(richiesta.strip())
    prompt = _CREA.format(nome=config.NOME_UTENTE, richiesta=richiesta, regole=_regole(), prove=_come_si_prova(), formato=_FORMATO.format(), legge=limiti.LEGGE,
                          esperienza=esperienza.a_parole(richiesta, "web", codice=False) + esperienza.a_parole(richiesta, "python"))
    corpo, esiti, note, foto = await costruisci(richiesta, prompt)
    if _valore(esiti) < -0.9:
        raise Problema(f"ci ho provato {GIRI} volte ma non parte ancora: {note[0][:200] if note else 'ha un errore'}")
    s = consegna(corpo, esiti, None, richiesta, note)
    if not note and s["tipo"] == "python":
        esperienza.tieni(richiesta, "python", corpo["file"][s["principale"]], s["nome"])
    return s, note, foto, corpo["spiegazione"]


async def modifica(s: dict, richiesta: str) -> tuple[dict, list[str], bytes | None, str]:
    from . import riservato

    _controlla_richiesta(richiesta)
    richiesta = riservato.nascondi(richiesta.strip())
    file = leggi_file(s)
    if not file:
        raise Problema(f"i file di «{s['nome']}» non ci sono più")
    da = {"scheda": s, "file": file, "prove": s.get("prove") or [], "tolte": s.get("tolte") or [], "spiegazione": ""}
    prompt = _MODIFICA.format(nome=config.NOME_UTENTE, richiesta=richiesta, programma=s["nome"], tipo=s["tipo"], requisiti="; ".join(s.get("requisiti") or []) or s.get("descrizione", ""),
                              file=_file_a_parole(file), vecchie="\n\n".join(da["prove"])[:9000] or "(nessuna)", regole=_regole(s["tipo"]), prove=_come_si_prova(s["tipo"]),
                              principale=s["principale"]) + esperienza.a_parole(richiesta, s["tipo"], codice=False)
    corpo, esiti, note, foto = await costruisci(f"{richiesta}\n(È una modifica a «{s['nome']}»: {s.get('descrizione', '')})", prompt, da)
    if _valore(esiti) < -0.9:
        raise Problema(f"la modifica lo rompeva e non sono riuscita ad aggiustarla, quindi «{s['nome']}» è rimasto com'era")
    s.pop("tornata", None)
    return consegna(corpo, esiti, s, richiesta, note), note, foto, corpo["spiegazione"]


_ESTENSIONI = [(r"<!doctype html|<html\b|<body\b|<div\b", "index.html"), (r"^\s*#include\b|\bstd::|\bint main\s*\(", "main.cpp"), (r"\bpublic (?:static|class)\b|System\.out\.", "Main.java"),
               (r"\busing System\b|\bConsole\.Write", "Program.cs"), (r"\bvoid setup\s*\(\s*\)", "sketch.ino"), (r"<\?php", "index.php"), (r"^\s*(?:SELECT|CREATE TABLE|INSERT INTO|UPDATE)\b", "query.sql"),
               (r"^\s*(?:def|class|import|from)\s+\w+|\bprint\s*\(|\binput\s*\(|^\s*(?:for|if|while)\b.*:\s*$", "programma.py"), (r"\bfunction\b|=>|\b(?:const|let|var)\s+\w+\s*=|console\.log", "codice.js")]


def nome_del_codice(codice: str) -> str:
    """Di che linguaggio è un pezzo incollato nella chat."""
    return next((nome for regola, nome in _ESTENSIONI if re.search(regola, codice, re.M | re.I if "SELECT" in regola or "html" in regola else re.M)), "codice.txt")


async def correggi(codice: str, nome: str, richiesta: str) -> tuple[dict, list[str], bytes | None, str]:
    """Il codice dell'utente che non va: si prova com'è (l'errore vero vale più di mille ipotesi), si corregge, si riprova."""
    from . import riservato

    _controlla_richiesta(f"{richiesta}\n{codice[:3000]}")
    nome = _nome_sicuro(nome or nome_del_codice(codice))
    codice = riservato.nascondi(codice)
    tipo = "web" if nome.lower().endswith((".html", ".htm")) else "python" if nome.lower().endswith(".py") else "codice"
    com_era = {"scheda": {"nome": Path(nome).stem, "icona": "🧩", "tipo": tipo, "descrizione": "", "requisiti": [], "internet": True}, "file": {nome: codice}, "prove": [], "tolte": []}
    await _passo("Provo il tuo codice com'è")
    esiti, _, _ = await prova(com_era)
    rotte = [e for e in esiti if not e["ok"] and e["cosa"] in ("È scritto bene", "Si apre senza errori", "Parte senza errori", "Toccando tutti i tasti non si rompe", "Non si blocca")
             or not e["ok"] and e["cosa"].endswith("si compila")]
    provato = "\nPROVANDOLO QUI, SUCCEDE QUESTO\n" + "\n".join(f"- {e['cosa']}: no. {e['perche']}" for e in rotte) + "\n" if rotte else "\n(Provandolo qui, parte senza errori: il problema è in quello che fa.)\n" if tipo != "codice" else ""
    prompt = _CORREGGI.format(nome=config.NOME_UTENTE, richiesta=richiesta[:2500], file=_file_a_parole(com_era["file"]), provato=provato, prove=_come_si_prova(tipo), principale=nome) \
        + esperienza.a_parole(richiesta, tipo, codice=False)
    corpo, esiti, note, foto = await costruisci(f"{richiesta}\n(È il codice dell'utente da correggere, non da rifare.)", prompt, giudizio=False, giri=3)
    corpo["scheda"]["nome"] = corpo["scheda"]["nome"] if corpo["scheda"]["nome"] != "Programma" else Path(nome).stem + " corretto"
    s = consegna(corpo, esiti, None, richiesta or "corretto", note)
    return s, note, foto, corpo["spiegazione"]


# --- Raccontarlo ---------------------------------------------------------------------------------------------------------------------------------------------------
def per_la_finestra(s: dict) -> dict:
    relativo = f"{s['cartella']}/{s['principale']}"
    return {"tipo": "codice", "percorso": relativo, "nome": s["principale"], "url": "/media/progetti/" + quote(relativo),
            "programma": {"id": s["id"], "nome": s["nome"], "icona": s.get("icona") or "🧩", "tipo": s["tipo"], "versione": s["versione"], "passate": sum(e["ok"] for e in s.get("esiti") or []),
                          "prove": len(s.get("esiti") or []), "note": s.get("note") or [], "cartella": s["cartella"], "indietro": s["versione"] > 1}}


def a_parole(s: dict, note: list[str], spiegazione: str = "", cosa: str = "fatto") -> str:
    """Il resoconto per il cervello, che lo dice all'utente."""
    passate, prove = sum(e["ok"] for e in s.get("esiti") or []), len(s.get("esiti") or [])
    non_provato = next((n for n in note if n.startswith("NON PROVATO")), "")
    righe = [f"{cosa.upper()}: «{s['nome']}» ({s.get('descrizione') or s['tipo']}), versione {s['versione']}, aperto a schermo e salvato in Progetti Morgana\\{s['cartella']} sul Desktop."]
    if spiegazione:
        righe.append(f"Cosa hai cambiato: {spiegazione}")
    if non_provato:
        righe.append(f"{non_provato}. Dillo con onestà.")
    elif prove:
        righe.append(f"Provato davvero: {passate} controlli su {prove} passati.")
    altre = [n for n in note if not n.startswith("NON PROVATO")]
    if altre:
        righe.append("NON è ancora a posto (dillo chiaramente e proponi di continuare a sistemarlo): " + "; ".join(altre)[:500])
    if s["tipo"] == "python":
        righe.append("Si avvia con un doppio clic su Avvia.bat nella sua cartella.")
    return "\n".join(righe) + "\nRiferiscilo in due o tre frasi semplici, senza leggere codice né percorsi, e di' che puoi cambiarlo a voce."


async def _finito(lavora, cosa: str, ctx) -> None:
    """Il lavoro in sottofondo: quando è pronto arriva con un avviso, anche sul telefono."""
    from . import avvisi, giochi_attivi

    global lavoro
    try:
        s, note, _, spiegazione = await lavora
        altre = [n for n in note if not n.startswith("NON PROVATO")]
        testo = f"{s.get('icona') or '👩‍💻'} «{s['nome']}» è pronto" + (" da provare" if any(n.startswith("NON PROVATO") for n in note) else "") + "."
        prove = s.get("esiti") or []
        if prove and not note:
            testo += f" L'ho provato davvero: {len(prove)} controlli su {len(prove)}."
        if spiegazione:
            testo += f" {spiegazione[:260]}"
        if altre:
            testo += f" Una cosa non è ancora a posto: {altre[0][:200]}. Dimmi «sistemalo» e continuo."
        await avvisi.notifica(testo, categoria="suggerimento", ui=[per_la_finestra(s)], telefono="importante",
                              azioni=[{"etichetta": t, "comando": t} for t in (["Sistemalo"] if altre else []) + ["Torna alla versione di prima"] * (s["versione"] > 1)] or None)
    except Problema as e:
        await avvisi.notifica(f"👩‍💻 {cosa[:1].upper()}{cosa[1:]}: {e}.", categoria="suggerimento", telefono="importante")
    except asyncio.CancelledError:
        raise
    except Exception as e:  # noqa: BLE001
        log.exception("Programma non riuscito")
        await avvisi.notifica(f"👩‍💻 Non sono riuscita a finire {cosa}: {str(e)[:160]}", categoria="suggerimento")
    finally:
        giochi_attivi.in_corso.pop(cosa, None)
        lavoro = None


def _avvia(lavora, cosa: str, ctx):
    from . import giochi_attivi

    global lavoro
    lavoro = {"cosa": cosa, "passo": "Comincio", "dal": time.time(), "canale": getattr(ctx, "canale", "")}
    giochi_attivi.in_corso[cosa] = time.time()
    t = asyncio.get_running_loop().create_task(_finito(lavora, cosa, ctx))
    _compiti.add(t)
    t.add_done_callback(_compiti.discard)
    lavoro["compito"] = t
    return t


async def _con_calma(lavora, cosa: str, ctx, entro: float = 24) -> str:
    """Le cose brevi si aspettano (così la risposta arriva subito); se ci vuole di più continuano in sottofondo."""
    global lavoro
    lavoro = {"cosa": cosa, "passo": "Comincio", "dal": time.time(), "canale": getattr(ctx, "canale", "")}
    compito = asyncio.get_running_loop().create_task(lavora)
    try:
        s, note, _, spiegazione = await asyncio.wait_for(asyncio.shield(compito), entro)
    except asyncio.TimeoutError:
        _avvia(compito, cosa, ctx)
        return _IN_CORSO.format(cosa=cosa)
    except Problema as e:
        lavoro = None
        return f"NON FATTO: {e}. Dillo all'utente con parole semplici."
    lavoro = None
    ctx.ui.append(per_la_finestra(s))
    return a_parole(s, note, spiegazione, "corretto")


_IN_CORSO = ("IN CORSO: stai facendo {cosa} in sottofondo: lo scrivi, lo provi davvero e correggi quello che non va; ci vogliono da uno a cinque minuti e arriva da solo con un avviso. "
             "Dillo in una frase breve, senza descrivere un programma che non è ancora pronto.")


def _codice_incollato(testo: str) -> str:
    """Il codice dentro un messaggio: nei blocchi ``` o, se è quasi tutto codice, il messaggio stesso."""
    blocchi = re.findall(r"```[^\n`]*\n(.*?)```", testo or "", re.S)
    if blocchi:
        return max(blocchi, key=len).strip("\n")
    righe = (testo or "").split("\n")
    di_codice = [i for i, r in enumerate(righe) if re.search(r"[;{}]\s*$|^\s*(def|class|import|from|for|if|while|return|print|const|let|var|function|public|#include|<\w+)\b|\w+\s*=\s*\S|\w\(.*\)\s*:?$", r)]
    if len(righe) >= 3 and len(di_codice) >= max(2, 0.4 * len([r for r in righe if r.strip()])):
        return "\n".join(righe[di_codice[0]:di_codice[-1] + 1])
    return ""


async def esegui(a: dict, ctx) -> str:
    """Lo strumento «programma»."""
    from . import computer, memoria

    azione = str(a.get("azione") or "crea")
    richiesta = str(a.get("richiesta") or "").strip() or ctx.richiesta
    nome = str(a.get("nome") or "").strip()
    if azione == "elenca":
        elenco = tutti()
        if not elenco:
            return "Non c'è ancora nessun programma fatto da te. Proponi di farne uno: basta dire cosa deve fare."
        ctx.ui.append({"tipo": "programmi", "elenco": [per_la_finestra(s) | {"descrizione": s.get("descrizione", "")} for s in elenco[:24]]})
        return "I programmi che hai fatto (l'elenco è a schermo): " + "; ".join(f"«{s['nome']}» ({s.get('descrizione') or s['tipo']})" for s in elenco[:12])
    if azione in ("crea", "modifica", "correggi") and lavoro:
        return f"GIÀ IN CORSO: stai finendo {lavoro['cosa']} ({lavoro['passo'].lower()}). Uno alla volta: dillo in una frase e proponi di richiederlo appena arriva."
    if azione == "crea":
        if len(richiesta.split()) < 3:
            return "NON FATTO: non è chiaro cosa deve fare il programma. Chiedilo con una domanda sola."
        try:
            _controlla_richiesta(richiesta)
        except Problema as e:
            return f"NON FATTO: {e}. Dillo con parole semplici."
        cosa = f"il programma «{nome}»" if nome else "il programma"
        _avvia(crea(richiesta), cosa, ctx)
        return _IN_CORSO.format(cosa=cosa)
    if azione == "correggi" or (azione == "spiega" and (a.get("codice") or a.get("file") or _codice_incollato(ctx.richiesta))):
        codice, da = str(a.get("codice") or "").strip() or _codice_incollato(ctx.richiesta), ""
        if a.get("file") and not _codice_incollato(ctx.richiesta):
            p = await asyncio.to_thread(computer.risolvi_percorso, str(a["file"]))
            if not p or not p.is_file():
                return f"NON FATTO: non trovo il file «{a['file']}». Chiedi di mandarlo nella chat (📎) o di incollare il codice."
            if computer.segreto(p):
                return f"NON FATTO: «{p.name}» contiene segreti e per sicurezza non lo apro."
            if p.stat().st_size > MASSIMO_FILE:
                return f"NON FATTO: «{p.name}» è troppo grande: chiedi di mandare solo la parte che non va."
            codice, da = p.read_text(encoding="utf-8", errors="replace"), p.name
        if len(codice) >= 8:
            if azione == "spiega":
                return _da_spiegare(da or nome_del_codice(codice), codice)
            return await _con_calma(correggi(codice, da, richiesta), "la correzione del codice", ctx)
        if not trova(nome):
            return "NON FATTO: manca il codice. Chiedi di incollarlo nella chat o di mandare il file (📎)."
        azione = "modifica"
    s = trova(nome)
    if not s and nome and azione in ("modifica", "spiega", "apri"):  # un file dei progetti fatto prima, o messo lì dall'utente
        p = await asyncio.to_thread(computer.risolvi_percorso, nome)
        if p and p.is_file() and p.suffix.lower() in (".html", ".htm", ".py", ".js", ".css") and not computer.segreto(p):
            try:
                s = adotta(p)
            except Problema as e:
                return f"NON FATTO: {e}."
    if not s:
        ci_sono = ", ".join(f"«{x['nome']}»" for x in tutti()[:6])
        return f"NON FATTO: non trovo {f'«{nome}»' if nome else 'nessun programma'}. " + (f"Ci sono: {ci_sono}. Chiedi quale." if ci_sono else "Non ne hai ancora fatti: proponi di crearlo.")
    if azione == "modifica":
        note = s.get("note") or []
        if note and re.search(r"\bsistemal[oa]|\baggiustal[oa]|continua", richiesta.lower()):
            richiesta += ". Quello che non era a posto: " + "; ".join(note)
        cosa = f"la modifica a «{s['nome']}»"
        _avvia(modifica(s, richiesta), cosa, ctx)
        return _IN_CORSO.format(cosa=cosa)
    if azione == "annulla":
        try:
            s = annulla(s)
        except Problema as e:
            return f"NON FATTO: {e}."
        ctx.ui.append(per_la_finestra(s))
        return f"FATTO: «{s['nome']}» è tornato com'era alla versione {s['tornata']}. La versione di prima non è persa. Dillo in una frase."
    if azione == "spiega":
        return _da_spiegare(s["nome"], _file_a_parole(leggi_file(s)))
    if azione == "esegui" and s["tipo"] == "python":
        from . import strumenti

        async def parti() -> str:
            import os

            _scrivi_avvio(s)
            os.startfile(str(cartella_di(s) / "Avvia.bat"))
            return f"«{s['nome']}» è partito nella sua finestra."

        return strumenti._attesa(ctx, f"avviare il programma «{s['nome']}» sul computer", parti)
    s["toccato"] = round(time.time())
    _salva_scheda(s)
    memoria.imposta("ultimo_programma", s["id"])
    ctx.ui.append(per_la_finestra(s))
    return f"FATTO: «{s['nome']}» è aperto a schermo. Dillo in una frase breve."


def _da_spiegare(nome: str, codice: str) -> str:
    return (f"IL CODICE ({nome}):\n{codice[:14000]}{' …(continua)' if len(codice) > 14000 else ''}\n\nSpiegalo a voce a chi non programma: a cosa serve, come funziona in tre o quattro passi, e se c'è un "
            "errore o un rischio dillo per primo. Parole semplici, niente codice letto ad alta voce.")
