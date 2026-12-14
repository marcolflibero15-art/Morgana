"""Cercare DENTRO i documenti dell'utente: «trova il documento dove parlo del contratto d'affitto», «in quale file ho
scritto la ricetta del tiramisù?». La ricerca per nome c'era già (computer.cerca_file); questa guarda il testo.

Un indice sul PC (SQLite FTS5, nella cartella dati di Morgana) con il testo di PDF, Word, PowerPoint, Excel e file di
testo di Desktop, Documenti e Download. Si aggiorna da solo, poco alla volta e solo quando l'utente non usa il PC
(niente scatti né voce rallentata), mai durante una partita. Non entra nelle cartelle segrete (computer.segreto), non
scarica i file di OneDrive che sono solo online, e il testo resta sul PC: al cervello arrivano solo i pezzi trovati.
"""
import asyncio
import logging
import os
import re
import sqlite3
import threading
import time
from pathlib import Path

from . import config

log = logging.getLogger("morgana.documenti")

DB = config.DATI / "documenti.db"
ESTENSIONI = {".txt", ".md", ".csv", ".pdf", ".docx", ".pptx", ".xlsx", ".xlsm", ".rtf", ".html", ".htm", ".json"}
MASSIMO_MB = {".pdf": 40}
MASSIMO_MB_ALTRI = 8
TESTO_MASSIMO = 200_000          # caratteri tenuti per documento
PAGINE_PDF = 40
PROFONDITA = 7
SALTA = {"appdata", "node_modules", ".git", "__pycache__", "$recycle.bin", "windows", "program files", ".venv", "venv",
         "site-packages", "build", "dist", ".gradle", ".idea", "cache", "temp", "tmp"}
# FILE_ATTRIBUTE_OFFLINE, RECALL_ON_OPEN, RECALL_ON_DATA_ACCESS: file di OneDrive solo online (aprirli li scarica)
SOLO_ONLINE = 0x1000 | 0x40000 | 0x400000
INATTIVO_MINIMO = 180            # secondi senza mouse e tastiera prima di lavorare all'indice
PAROLE_VUOTE = set("il lo la i gli le un uno una di a da in con su per tra fra e o ma che chi cui non del della dei "
                   "degli delle al allo alla ai agli alle dal dalla nel nella sul sulla mio mia miei mie tuo tua suo "
                   "sua dove quale quali quel quella questo questa file documento documenti cerca trova trovami dentro "
                   "scritto parla parlo ho hai ha c è sono era".split())

_blocco = threading.Lock()
_stato = {"in_corso": False, "fatti": 0, "ultimo_giro": 0.0}


def _connessione() -> sqlite3.Connection:
    con = sqlite3.connect(DB, timeout=10)
    con.execute("CREATE VIRTUAL TABLE IF NOT EXISTS testi USING fts5(percorso UNINDEXED, titolo, testo, "
                "tokenize='unicode61 remove_diacritics 2')")
    con.execute("CREATE TABLE IF NOT EXISTS visti (percorso TEXT PRIMARY KEY, modificato REAL, dimensione INTEGER, "
                "esito TEXT)")
    return con


def cartelle() -> list[Path]:
    casa = Path.home()
    candidate = [casa / "Desktop", casa / "Documents", casa / "Downloads", casa / "OneDrive" / "Desktop",
                 casa / "OneDrive" / "Documenti", casa / "OneDrive" / "Documents"]
    viste, scelte = set(), []
    for c in candidate:
        try:
            vero = c.resolve()
        except OSError:
            continue
        if c.is_dir() and vero not in viste:
            viste.add(vero)
            scelte.append(c)
    return scelte


def _da_saltare_cartella(p: Path) -> bool:
    from . import computer

    nome = p.name.lower()
    if nome in SALTA or nome.startswith((".", "~")):
        return True
    if nome.startswith("morgana rt"):  # il codice di Morgana (e la copia senza chiavi): non sono documenti
        return True
    return computer.segreto(p)


def _solo_online(p: Path, info: os.stat_result) -> bool:
    return bool(getattr(info, "st_file_attributes", 0) & SOLO_ONLINE)


def _file_da_indicizzare():
    """(percorso, stat) dei documenti nelle cartelle dell'utente."""
    from . import computer

    for radice in cartelle():
        pila = [(radice, 0)]
        while pila:
            cartella, livello = pila.pop()
            try:
                voci = list(os.scandir(cartella))
            except OSError:
                continue
            for v in voci:
                p = Path(v.path)
                try:
                    if v.is_dir(follow_symlinks=False):
                        if livello < PROFONDITA and not _da_saltare_cartella(p):
                            pila.append((p, livello + 1))
                        continue
                    est = p.suffix.lower()
                    if est not in ESTENSIONI or p.name.startswith(("~$", ".")):
                        continue
                    info = v.stat(follow_symlinks=False)
                except OSError:
                    continue
                if info.st_size > MASSIMO_MB.get(est, MASSIMO_MB_ALTRI) * 1_000_000 or info.st_size < 20:
                    continue
                if _solo_online(p, info) or computer.segreto(p):
                    continue
                yield p, info


def estrai_testo(p: Path) -> str:
    est = p.suffix.lower()
    if est == ".pdf":
        from pypdf import PdfReader

        lettore = PdfReader(str(p))
        if lettore.is_encrypted:
            return ""
        return "\n".join((pg.extract_text() or "") for pg in lettore.pages[:PAGINE_PDF])
    if est == ".docx":
        import docx

        documento = docx.Document(str(p))
        righe = [par.text for par in documento.paragraphs]
        for tabella in documento.tables[:20]:
            for riga in tabella.rows[:100]:
                righe.append(" | ".join(cella.text for cella in riga.cells))
        return "\n".join(righe)
    if est == ".pptx":
        from pptx import Presentation

        righe = []
        for diapositiva in Presentation(str(p)).slides:
            for forma in diapositiva.shapes:
                if getattr(forma, "has_text_frame", False) and forma.has_text_frame:
                    righe.append(forma.text_frame.text)
        return "\n".join(righe)
    if est in (".xlsx", ".xlsm"):
        import openpyxl

        libro = openpyxl.load_workbook(str(p), read_only=True, data_only=True)
        righe = []
        try:
            for foglio in libro.worksheets[:5]:
                righe.append(foglio.title)
                for riga in foglio.iter_rows(max_row=500, values_only=True):
                    valori = [str(v) for v in riga if v is not None]
                    if valori:
                        righe.append(" | ".join(valori))
        finally:
            libro.close()
        return "\n".join(righe)
    dati = p.read_bytes()[:2_000_000]
    try:
        testo = dati.decode("utf-8")
    except UnicodeDecodeError:
        testo = dati.decode("latin-1")
    if est in (".html", ".htm"):
        testo = re.sub(r"(?is)<(script|style).*?</\1>|<[^>]+>", " ", testo)
    elif est == ".rtf":
        testo = re.sub(r"\\[a-z]+-?\d* ?|[{}]", " ", testo)
    return testo


def _occupato() -> str:
    """Perché adesso non si lavora all'indice ("" = si può)."""
    from . import salute

    try:
        from . import giochi_attivi

        if giochi_attivi.stato.get("pausa"):
            return "partita in corso"
    except Exception:  # noqa: BLE001
        pass
    if salute.secondi_inattivo() < INATTIVO_MINIMO:
        return "l'utente sta usando il PC"
    return ""


def aggiorna(limite_secondi: float = 120, forza: bool = False) -> dict:
    """Un giro di aggiornamento dell'indice (nuovi, cambiati, cancellati). Si ferma se l'utente torna al PC."""
    if not _blocco.acquire(blocking=False):
        return {"in_corso": True}
    nuovi = cambiati = tolti = errori = 0
    inizio = time.monotonic()
    interrotto = ""
    try:
        _stato["in_corso"] = True
        con = _connessione()
        visti = {r[0]: (r[1], r[2]) for r in con.execute("SELECT percorso, modificato, dimensione FROM visti")}
        trovati = set()
        for p, info in _file_da_indicizzare():
            chiave = str(p)
            trovati.add(chiave)
            if visti.get(chiave) == (info.st_mtime, info.st_size):
                continue
            if time.monotonic() - inizio > limite_secondi:
                interrotto = "tempo finito"
                break
            if not forza and (motivo := _occupato()):
                interrotto = motivo
                break
            try:
                testo = re.sub(r"[ \t]+", " ", estrai_testo(p))[:TESTO_MASSIMO].strip()
                esito = "ok" if testo else "vuoto"
            except Exception as e:  # noqa: BLE001
                testo, esito = "", f"errore {type(e).__name__}"
                errori += 1
            with con:
                con.execute("DELETE FROM testi WHERE percorso = ?", (chiave,))
                if testo:
                    con.execute("INSERT INTO testi (percorso, titolo, testo) VALUES (?, ?, ?)",
                                (chiave, p.stem.replace("_", " "), testo))
                con.execute("INSERT OR REPLACE INTO visti VALUES (?, ?, ?, ?)",
                            (chiave, info.st_mtime, info.st_size, esito))
            if chiave in visti:
                cambiati += 1
            else:
                nuovi += 1
            time.sleep(0.02)  # poco alla volta: il PC resta libero
        if not interrotto:  # giro completo: via i documenti che non ci sono più
            spariti = [k for k in visti if k not in trovati]
            with con:
                for k in spariti:
                    con.execute("DELETE FROM testi WHERE percorso = ?", (k,))
                    con.execute("DELETE FROM visti WHERE percorso = ?", (k,))
            tolti = len(spariti)
            _stato["ultimo_giro"] = time.time()
        totale = con.execute("SELECT COUNT(*) FROM testi").fetchone()[0]
        con.close()
    finally:
        _stato["in_corso"] = False
        _blocco.release()
    _stato["fatti"] = totale
    if nuovi or cambiati or tolti or errori:
        log.info("Indice dei documenti: %d nuovi, %d cambiati, %d tolti, %d non leggibili (%d in tutto)%s",
                 nuovi, cambiati, tolti, errori, totale, f"; fermato: {interrotto}" if interrotto else "")
    return {"nuovi": nuovi, "cambiati": cambiati, "tolti": tolti, "errori": errori, "totale": totale,
            "interrotto": interrotto}


def _domanda_fts(domanda: str) -> str:
    parole = [w for w in re.findall(r"\w+", domanda.lower()) if len(w) > 2 and w not in PAROLE_VUOTE]
    parole = list(dict.fromkeys(parole))[:10]
    # ogni parola anche con il finale diverso («contratto» trova «contratti»)
    return " OR ".join(f'"{w[:-1]}"*' if len(w) > 5 else f'"{w}"*' for w in parole)


def cerca(domanda: str, quanti: int = 5) -> list[dict]:
    """I documenti più pertinenti: [{"percorso", "titolo", "estratto", "modificato"}]."""
    query = _domanda_fts(domanda)
    if not query or not DB.exists():
        return []
    con = _connessione()
    try:
        righe = con.execute(
            "SELECT percorso, titolo, snippet(testi, 2, '«', '»', ' … ', 24), bm25(testi, 0.0, 4.0, 1.0) AS punti "
            "FROM testi WHERE testi MATCH ? ORDER BY punti LIMIT ?", (query, quanti * 3)).fetchall()
    except sqlite3.OperationalError as e:
        log.info("Ricerca nei documenti non riuscita: %s", e)
        return []
    finally:
        con.close()
    risultati = []
    for percorso, titolo, estratto, _ in righe:
        p = Path(percorso)
        if not p.exists():
            continue
        risultati.append({"percorso": percorso, "titolo": titolo, "estratto": " ".join(estratto.split()),
                          "modificato": time.strftime("%d/%m/%Y", time.localtime(p.stat().st_mtime))})
        if len(risultati) >= quanti:
            break
    return risultati


def stato() -> dict:
    if not DB.exists():
        return {"documenti": 0, "ultimo_giro": 0.0, "in_corso": _stato["in_corso"]}
    con = _connessione()
    try:
        n = con.execute("SELECT COUNT(*) FROM testi").fetchone()[0]
    finally:
        con.close()
    return {"documenti": n, "ultimo_giro": _stato["ultimo_giro"], "in_corso": _stato["in_corso"],
            "cartelle": [str(c) for c in cartelle()]}


async def ciclo():
    """In sottofondo: il primo giro dopo 10 minuti, poi ogni ora (solo con il PC libero; il lavoro vero lo salta se
    non è cambiato niente)."""
    await asyncio.sleep(600)
    while True:
        try:
            if not _occupato():
                await asyncio.to_thread(aggiorna, 240)
        except Exception:  # noqa: BLE001
            log.exception("Indice dei documenti non aggiornato")
        await asyncio.sleep(3600 if time.time() - _stato["ultimo_giro"] < 3600 else 300)
