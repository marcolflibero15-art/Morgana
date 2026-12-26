"""Regalare a un amico una funzione imparata: un file solo, senza niente di chi l'ha fatta.

Chi regala: nel file va la ricetta (cosa fa, le istruzioni, il programma, l'esempio) e basta. Non ci vanno le richieste fatte, i risultati,
le correzioni, il motivo per cui è nata. Nome, cartelle, email, telefoni, IBAN e chiavi trovati nei testi si tolgono, e prima di fare il
file si vede cosa c'è dentro.

Chi riceve: il programma l'ha scritto qualcun altro, quindi non ci si fida. Passa solo se usa un elenco stretto di cose innocue (più
stretto di quello per le funzioni che Morgana scrive da sé), poi gira nel recinto e deve superare le prove su questo computer. Se non è
così il suo programma non parte proprio: Morgana impara la stessa cosa da capo, partendo dalla descrizione. Niente si installa senza un sì.
"""
import ast
import asyncio
import hashlib
import json
import logging
import re
import time
from pathlib import Path

from . import config, limiti, memoria, ricordi

log = logging.getLogger("morgana.regalo")
FORMATO, ESTENSIONE = 1, ".morgana"
MASSIMO = 400_000
CAMPI = ("nome", "icona", "descrizione", "quando", "parole", "entrata", "pensa", "fonti", "mostra", "limiti", "progetto")
# quello che un programma di qualcun altro può usare: calcoli, testi, immagini, documenti. Niente che parli con il computer
INNOCUE = {"attrezzi", "stile", "json", "math", "re", "statistics", "datetime", "collections", "itertools", "functools", "random", "string", "textwrap", "csv", "io",
           "pathlib", "difflib", "typing", "dataclasses", "fractions", "decimal", "heapq", "bisect", "copy", "unicodedata", "html", "time", "operator", "enum",
           "calendar", "colorsys", "cmath", "numbers", "abc", "numpy", "pandas", "matplotlib", "openpyxl", "docx", "pptx", "fpdf", "PIL", "__future__", "os"}
OS_INNOCUE = {"path", "listdir", "makedirs", "sep", "linesep"}
NOMI_NO = {"eval", "exec", "compile", "__import__", "input", "globals", "locals", "vars", "setattr", "delattr", "breakpoint", "help", "memoryview", "__builtins__", "__loader__",
           "__spec__", "exit", "quit"}
# strade che da una libreria innocua portano fuori (matplotlib.os, numpy.ctypeslib, pandas.eval…)
PEZZI_NO = {"os", "sys", "subprocess", "importlib", "ctypes", "ctypeslib", "builtins", "shutil", "socket", "signal", "threading", "multiprocessing", "asyncio", "inspect", "gc",
            "marshal", "pickle", "cPickle", "read_pickle", "to_pickle", "shelve", "codecs", "runpy", "pkgutil", "webbrowser", "urllib", "http", "requests", "winreg", "nt", "posix",
            "system", "popen", "startfile", "spawn", "f2py", "distutils", "testing", "eval", "query", "exec", "unlink", "rmdir", "rename", "replace_file", "symlink_to", "hardlink_to",
            "chmod", "home", "expanduser", "read_html", "read_clipboard", "to_clipboard", "read_sql", "to_sql", "memmap", "fromfile", "load_library", "loadtxt_url", "lambdify",
            "sympify", "parse_expr", "modules", "environ", "getenv", "putenv", "types", "CodeType", "FunctionType", "attrgetter", "methodcaller", "Formatter", "get_field", "vformat", "allow_pickle", "read_hdf", "tb_frame", "f_globals", "f_locals", "f_back", "gi_frame", "cr_frame", "gi_code", "cr_code"}
SPECIALI_SI = {"__init__", "__post_init__", "__str__", "__repr__", "__len__", "__iter__", "__next__", "__getitem__", "__contains__", "__eq__", "__lt__", "__hash__", "__add__",
               "__enter__", "__exit__", "__call__"}
# dati personali: (cosa, regola, con cosa si sostituisce)
PERSONALI = (
    ("una cartella del computer", re.compile(r"(?i)\b[a-z]:(?:\\\\?|/)+users(?:\\\\?|/)+[^\\/\s\"'<>|]+"), "C:/Utente"),
    ("un'email", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "nome@esempio.it"),
    ("un IBAN", re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,4})?\b"), "[iban]"),
    ("un codice fiscale", re.compile(r"\b[A-Z]{6}\d{2}[A-EHLMPR-T]\d{2}[A-Z]\d{3}[A-Z]\b", re.I), "[codice fiscale]"),
    ("una chiave o un codice d'accesso", re.compile(r"\b(?:sk|gsk|ghp|gho|github_pat|hf|xox[bap]|AIza|AKIA|csk|nvapi)[-_]?[A-Za-z0-9_-]{16,}\b"), "[chiave]"),
    ("un numero di telefono", re.compile(r"(?<![\w.,/#-])(?:\+39[ .-]?)?3\d{2}[ .-]?\d{3}[ .-]?\d{3,4}(?![\w,.-]\d|\d)"), "[telefono]"),
    ("un indirizzo di casa", re.compile(r"\b(?:via|viale|piazza|corso|vicolo|largo) (?:[A-ZÀ-Ù][\w'’.]+ ){0,3}[A-ZÀ-Ù][\w'’.]+,? (?:n\.? ?)?\d{1,4}\b"), "via Roma 1"),
)
_aperto: dict | None = None   # il regalo letto, in attesa del sì
in_corso: dict = {}


class Problema(Exception):
    """Una cosa da dire all'utente così com'è."""


# --- Il controllo severo ----------------------------------------------------------------------------------------------------------------
def controllo(programma: str) -> str:
    """'' se usa solo cose innocue, se no il perché. Nel dubbio no: chi riceve la impara da capo."""
    if len(programma) > 40_000:
        return "è troppo lungo"
    try:
        albero = ast.parse(programma)
    except (SyntaxError, ValueError, RecursionError):
        return "non è scritto bene"
    # «os» si nomina solo come os.path o os.listdir: né copiato in una variabile, né passato a qualcuno
    os_buoni = {id(n.value) for n in ast.walk(albero) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)}
    for n in ast.walk(albero):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.name.startswith("__") and n.name not in SPECIALI_SI:
            return f"definisce «{n.name}»"
        if isinstance(n, ast.keyword) and n.arg in PEZZI_NO:
            return f"usa «{n.arg}»"
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            if any(a.asname and (a.name.split(".")[0] == "os" or a.asname == "os" or a.asname.startswith("__")) for a in n.names):
                return "cambia nome a una parte del sistema"
            if getattr(n, "level", 0):
                return "prende pezzi da fuori"
            for nome in [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""]:
                parti = nome.split(".")
                if parti[0] not in INNOCUE or set(parti[1:]) & PEZZI_NO:
                    return f"usa «{nome}»"
            if isinstance(n, ast.ImportFrom):
                presi = {a.name for a in n.names}
                if (n.module == "os" and presi - OS_INNOCUE) or presi & (PEZZI_NO | NOMI_NO) or any(x.startswith("_") for x in presi) or ("*" in presi and n.module not in ("attrezzi", "stile")):
                    return f"usa una parte non sicura di «{n.module}»"
        elif isinstance(n, ast.Name) and (n.id in NOMI_NO or (n.id.startswith("__") and n.id != "__name__")):
            return f"usa «{n.id}»"
        elif isinstance(n, ast.Name) and n.id == "os" and id(n) not in os_buoni:
            return "passa in giro una parte del sistema"
        elif isinstance(n, ast.Attribute):
            di_os = isinstance(n.value, ast.Name) and n.value.id == "os"
            if n.attr == "load" and not (isinstance(n.value, ast.Name) and n.value.id == "json"):
                return "carica dati in un modo non sicuro"
            if n.attr.startswith("_") or (n.attr in PEZZI_NO and not di_os) or (di_os and n.attr not in OS_INNOCUE):
                return f"usa «{n.attr}»"
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("getattr", "hasattr"):
            if not (len(n.args) > 1 and isinstance(n.args[1], ast.Constant) and isinstance(n.args[1].value, str) and not n.args[1].value.startswith("_") and n.args[1].value not in PEZZI_NO):
                return f"usa «{n.func.id}» in un modo che non posso controllare"
        elif isinstance(n, ast.Constant) and isinstance(n.value, str) and re.search(r"__\w+__|\bfile://|\\\\[\w.]+\\", n.value):
            return "ha dentro testi sospetti"
    return ""


# --- Fare un regalo ----------------------------------------------------------------------------------------------------------------------------
def _nomi_suoi() -> list[str]:
    import getpass

    try:
        account = getpass.getuser()
    except Exception:  # noqa: BLE001
        account = ""
    nomi = [config.NOME_UTENTE, account if account.lower() not in ("pc", "user", "utente", "admin", "administrator", "owner") else ""]
    return [n for n in dict.fromkeys(nomi) if len(n) > 2 and n.lower() != "amico"]


def pulisci(testo: str) -> tuple[str, list[str]]:
    """Il testo senza dati personali, e cosa è stato tolto."""
    tolti = []
    for cosa, regola, al_posto in PERSONALI:
        testo, n = regola.subn(lambda _, a=al_posto: a, testo)
        if n:
            tolti.append(cosa)
    for nome in _nomi_suoi():
        testo, n = re.subn(rf"(?<!\w){re.escape(nome)}(?!\w)", "utente", testo, flags=re.I)
        if n:
            tolti.append("il tuo nome")
    return testo, tolti


def _in_tutto(x, tolti: list):
    """La pulizia in ogni testo, a qualunque profondità."""
    if isinstance(x, str):
        t, tolte = pulisci(x)
        tolti += tolte
        return t
    if isinstance(x, list):
        return [_in_tutto(y, tolti) for y in x]
    if isinstance(x, dict):
        return {str(_in_tutto(str(k), tolti)): _in_tutto(v, tolti) for k, v in x.items()}
    return x


def _da_guardare(testo: str) -> list[str]:
    """Nomi propri che Morgana conosce dai ricordi e che compaiono nel regalo: li giudica l'utente."""
    presenti = set(re.findall(r"\b[A-ZÀ-Ù][a-zà-ù]{3,}\b", testo))
    if not presenti:
        return []
    miei = set()
    for fatto in memoria.elenco_fatti(400):
        miei |= set(re.findall(r"(?<=[a-zà-ù,;:] )[A-ZÀ-Ù][a-zà-ù]{3,}\b", fatto))  # non le maiuscole di inizio frase
    return sorted(presenti & miei - {"Word", "Excel", "Python", "Windows", "Italia", "Morgana"})[:6]


def prepara(uno: str) -> dict:
    """Quello che ci sarebbe dentro, prima di fare il file."""
    from . import capacita

    s = capacita.scheda(uno)
    if not s:
        raise Problema("quella funzione non la trovo")
    corpo, tolti = capacita._corpo(uno), []
    carta = _in_tutto({k: s.get(k) for k in CAMPI if s.get(k) not in (None, "")}, tolti)
    dentro = {"istruzioni": _in_tutto(corpo["istruzioni"], tolti), "programma": _in_tutto(corpo["programma"], tolti), "esempio": _in_tutto(corpo["esempio"], tolti)}
    perche = controllo(dentro["programma"]) or capacita._controlla_programma(dentro["programma"], {"entrata": carta.get("entrata") or {}})
    if perche:  # il programma da solo non passerebbe da chi lo riceve: meglio dirlo adesso, e mandare la ricetta
        dentro["programma"] = ""
    d = {"tipo": "morgana-regalo", "formato": FORMATO, "scheda": carta, **dentro}
    d["impronta"] = _impronta(d)
    return {"id": uno, "nome": carta["nome"], "icona": s["icona"], "descrizione": carta.get("descrizione", ""), "tolti": list(dict.fromkeys(tolti)), "solo_ricetta": perche,
            "guarda": _da_guardare(json.dumps(d, ensure_ascii=False)), "peso": len(json.dumps(d)), "esempio": str(dentro["esempio"].get("richiesta") or "")[:300], "contenuto": d}


def _impronta(d: dict) -> str:
    return hashlib.sha256(json.dumps({k: d.get(k) for k in ("scheda", "istruzioni", "programma", "esempio")}, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def fai(uno: str) -> Path:
    """Il file da mandare all'amico."""
    p = prepara(uno)
    dove = config.PROGETTI / "Regali"
    dove.mkdir(parents=True, exist_ok=True)
    nome = re.sub(r"[^\w -]+", "", p["nome"]).strip()[:40] or "regalo"
    f, n = dove / f"{nome}{ESTENSIONE}", 2
    while f.exists():
        f, n = dove / f"{nome} {n}{ESTENSIONE}", n + 1
    f.write_text(json.dumps(p["contenuto"], ensure_ascii=False, indent=1), encoding="utf-8", newline="")
    log.info("Regalo pronto: «%s»%s", p["nome"], ", solo la ricetta" if p["solo_ricetta"] else "")
    return f


# --- Riceverne uno -----------------------------------------------------------------------------------------------------------------------------------
def leggi(percorso: Path) -> dict:
    """Il regalo aperto e controllato, senza installare né far partire niente."""
    from . import capacita

    global _aperto
    percorso = Path(percorso)
    try:
        if percorso.stat().st_size > MASSIMO:
            raise Problema("questo file è troppo grande per essere un regalo")
        d = json.loads(percorso.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        raise Problema("questo file non è un regalo di Morgana, o si è rovinato") from None
    if not isinstance(d, dict) or d.get("tipo") != "morgana-regalo" or not isinstance(d.get("scheda"), dict):
        raise Problema("questo file non è un regalo di Morgana")
    if d.get("formato") != FORMATO:
        raise Problema("l'ha fatto una Morgana più nuova di me: aggiornami e riprova")
    if d.get("impronta") != _impronta(d):
        raise Problema("il file è cambiato dopo che è stato fatto: fattelo rimandare")
    p = d["scheda"]
    p = {**p, "foto": bool((p.get("entrata") or {}).get("foto")) if isinstance(p.get("entrata"), dict) else False,
         "file": (p.get("entrata") or {}).get("file") if isinstance(p.get("entrata"), dict) else []}
    descrizione = " ".join(str(p.get("descrizione") or "").split())[:220]
    if len(str(p.get("nome") or "").strip()) < 2 or len(descrizione) < 8:
        raise Problema("a questo regalo manca la descrizione")
    s = capacita._in_scheda(p, descrizione)
    s = {k: _una_riga(v) for k, v in s.items()}
    esempio = d.get("esempio") if isinstance(d.get("esempio"), dict) and len(json.dumps(d["esempio"])) < 20_000 else {}
    corpo = {"istruzioni": str(d.get("istruzioni") or "")[:20_000], "programma": str(d.get("programma") or "")[:40_001], "esempio": esempio}
    no = limiti.vietato(s["nome"], s["descrizione"], " ".join(s["quando"]), s["progetto"], str(esempio.get("richiesta") or ""), corpo["istruzioni"][:3000])
    if no:
        raise Problema(f"questa non la prendo: {no}")
    s["limiti"] = s["limiti"] or limiti.avvertenza(s["nome"], s["descrizione"])
    perche = "nel file c'è solo la ricetta" if not corpo["programma"].strip() else controllo(corpo["programma"]) or capacita._controlla_programma(corpo["programma"], s)
    gia = next((x for x in capacita.tutte() + ricordi.elenco("capacita") if ricordi.semplice(x["nome"]) == ricordi.semplice(s["nome"])), None)
    _aperto = {"s": s, "corpo": corpo, "da_capo": perche, "gia": gia["nome"] if gia else "", "quando": time.time(), "codice": d["impronta"][:12]}
    return per_la_pagina()


def _una_riga(v):
    return " ".join(v.split()) if isinstance(v, str) else [" ".join(x.split()) if isinstance(x, str) else x for x in v] if isinstance(v, list) else v


def per_la_pagina() -> dict | None:
    if not _aperto:
        return None
    s = _aperto["s"]
    riceve = "una foto o un disegno" if s["entrata"]["foto"] else f"un file {' '.join(s['entrata']['file'][:4])}" if s["entrata"]["file"] else "quello che le scrivi"
    return {**{k: s[k] for k in ("nome", "icona", "descrizione", "quando", "limiti")}, "riceve": riceve, "internet": bool(s["fonti"]), "da_capo": bool(_aperto["da_capo"]),
            "gia": _aperto["gia"], "codice": _aperto["codice"]}


def lascia():
    global _aperto
    _aperto = None


async def accetta(codice: str) -> str:
    """Il sì dell'utente a quello che ha appena visto. Prova e installa in sottofondo."""
    from . import capacita

    global _aperto
    if not _aperto or _aperto["codice"] != codice:
        raise Problema("aprilo di nuovo: quel regalo non ce l'ho più sotto mano")
    if in_corso:
        raise Problema("sto già provando un altro regalo")
    if len(capacita.attive()) >= capacita.MASSIME_ATTIVE:
        raise Problema("ne so già tante: metti via qualche funzione che non usi, poi la prendo")
    r, _aperto = _aperto, None
    if r["da_capo"]:
        return _da_capo(r["s"], r["da_capo"])
    in_corso.update(nome=r["s"]["nome"], icona=r["s"]["icona"], inizio=time.time())
    c = asyncio.get_running_loop().create_task(_installa(r))
    _compiti.add(c)
    c.add_done_callback(_compiti.discard)
    return f"La provo su questo computer: se supera le prove è tua, e te lo dico."


_compiti: set = set()


def _da_capo(s: dict, perche: str) -> str:
    """Il programma non si usa: si riparte dalla descrizione, e lo scrive questa Morgana."""
    from . import capacita

    try:
        capacita.comincia(f"{s['nome']}: {s['descrizione']}" + (f" Come: {s['progetto'][:300]}" if s["progetto"] else ""), motivo="perché te l'hanno regalata")
    except capacita.Problema as e:
        raise Problema(str(e)) from None
    log.info("Regalo «%s» imparato da capo: %s", s["nome"], perche)
    return f"Il suo programma preferisco non usarlo, quindi «{s['nome']}» la imparo da capo dalla ricetta: qualche minuto e ti avviso."


async def _installa(r: dict):
    from . import avvisi, capacita, crescita, llm

    s, corpo, frase, ui = r["s"], r["corpo"], "", []
    try:
        prove, foto = await capacita.prova(s, corpo, giudica=False)
        rotte = [p for p in prove if not p["ok"]]
        if rotte:
            log.info("Regalo «%s»: qui non passa «%s»: %s", s["nome"], rotte[0]["cosa"], rotte[0]["perche"][:200])
            frase = f"🎁 «{s['nome']}» qui non ha superato le prove. {_da_capo(s, rotte[0]['cosa'])}"
        else:
            s.update(id=capacita._nome_libero(s["nome"]), stato="attiva", creata=time.time(), versione=1, usi=0, errori=0, prove=prove, nata="regalo", motivo="")
            await asyncio.to_thread(capacita._salva_versione, s, corpo, "regalata")
            if foto:
                (capacita.CARTELLA / s["id"] / "foto.jpg").write_bytes(foto)
            await crescita.racconta("nuova", s["nome"], f"🎁 «{s['nome']}» è tua: qui ha superato tutte le prove.{capacita._frase(s)}", f"Un regalo: {s['descrizione']}", s["icona"], s["id"],
                                    ui=[{"tipo": "capacita_apri", "id": s["id"]}])
    except llm.NessunCervello:
        frase = f"🎁 «{s['nome']}» non l'ho potuta provare: adesso nessun cervello online è libero. Riapri il regalo più tardi."
    except (Problema, capacita.Problema) as e:
        frase = f"🎁 «{s['nome']}» non l'ho presa: {e}."
    except Exception as e:  # noqa: BLE001
        log.exception("Regalo non installato")
        frase = f"🎁 «{s['nome']}» non sono riuscita a prenderla ({str(e)[:100]}). Non ho cambiato niente."
    finally:
        in_corso.clear()
    if frase:
        await avvisi.notifica(frase, "suggerimento", ui=ui, parla=False)
    await capacita.avvisa()


# --- Voce e cervello -----------------------------------------------------------------------------------------------------------------------------------------
REGALA = re.compile(r"(?:puoi )?(?:regala|regalare|prepara il regalo di|esporta|condividi)(?: (?:a \w+|a un (?:mio )?amico|a una (?:mia )?amica))? (?:la (?:tua )?funzione |la capacita |la |il |le )?"
                    r"(?P<x>.{3,40}?)(?: (?:a|con) (?:un (?:mio )?amico|una (?:mia )?amica|\w+))?")
APRI = re.compile(r"(?:apri|installa|prendi|accetta|guarda) (?:il |questo |quel )?regalo(?: (?:che (?:ti|mi) ho (?:mandato|dato)|che mi hanno (?:mandato|fatto)|di \w+))?")


def capisci(testo: str) -> str:
    from . import capacita

    q = ricordi.semplice(re.sub(r"['’]", " ", testo or "")).removeprefix("morgana ").removesuffix(" morgana").strip()
    if APRI.fullmatch(q):
        return "apri"
    m = REGALA.fullmatch(q)
    return "regala" if m and any(ricordi.semplice(s["nome"]) == m["x"] or ricordi.e_questa(s["nome"], m["x"]) for s in capacita.tutte()) else ""


def ultimo() -> Path | None:
    """L'ultimo file mandato in chat, se è un regalo."""
    f = Path(memoria.leggi("ultimo_file") or "")
    return f if f.suffix.lower() == ESTENSIONE and f.is_file() else None


async def a_voce(cosa: str, testo: str) -> dict | str:
    from . import capacita

    try:
        if cosa == "apri":
            f = ultimo()
            if not f:
                return "Mandami il file con la graffetta (finisce con .morgana) e lo guardo."
            r = await asyncio.to_thread(leggi, f)
            return {"testo": f"È «{r['nome']}»: {r['descrizione']} Guarda la scheda: se ti va la prendo, prima però la provo.", "ui": [{"tipo": "regalo", "ricevuto": r}]}
        q = ricordi.semplice(re.sub(r"['’]", " ", testo or "")).removeprefix("morgana ").removesuffix(" morgana").strip()
        s = capacita.trova(REGALA.fullmatch(q)["x"])
        return {"testo": f"Ecco cosa ci sarebbe dentro «{s['nome']}»: guarda, e se va bene ti preparo il file.", "ui": [{"tipo": "regalo", "da_fare": s["id"]}]} if s else "Non trovo quella funzione."
    except Problema as e:
        return f"{str(e)[:1].upper()}{str(e)[1:]}."
