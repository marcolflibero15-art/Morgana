"""Il laboratorio di Morgana: l'«analisi dati» degli assistenti più famosi, fatta in casa.

Per le cose che a parole un'IA sbaglia o non può consegnare, Morgana scrive un programma Python e lo esegue davvero:
conti esatti ed equazioni, statistiche, analisi di un file Excel/CSV con grafici, e documenti veri da aprire o
stampare (Word, PowerPoint, Excel, PDF). Se il programma va in errore, l'IA legge l'errore e lo corregge (fino a 3
volte). I file creati finiscono in «Progetti Morgana\\Documenti» sul Desktop.

Il programma gira con la guardia (laboratorio_guardia.py): legge solo i file che gli si danno, scrive solo nella sua
cartella, niente internet né altri programmi, e non vede le chiavi di Morgana.
"""
import asyncio
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import config, dispositivo, esperienza, llm

log = logging.getLogger("morgana.laboratorio")
DOCUMENTI = config.PROGETTI / "Documenti"
GRAFICI_CACHE = Path(os.environ.get("LOCALAPPDATA") or config.DATI) / "Morgana" / "laboratorio_grafici"
TEMPO_MASSIMO = 120
TENTATIVI = 3
IMMAGINI = {".png", ".jpg", ".jpeg", ".svg", ".gif"}
CONSEGNABILI = IMMAGINI | {".docx", ".pptx", ".xlsx", ".pdf", ".csv", ".txt", ".md", ".html", ".json"}
SENZA_FINESTRA = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0

SCRIVI = """Sei il laboratorio di Morgana, l'assistente di {nome}. Scrivi UN programma Python 3.11 completo che faccia
esattamente ciò che chiede l'utente.

REGOLE
- Librerie disponibili (solo queste e la libreria standard): numpy, pandas, matplotlib, sympy, openpyxl (Excel),
  docx (python-docx, Word), pptx (python-pptx, PowerPoint), fpdf (fpdf2, PDF), PIL (Pillow).
- Niente internet, niente pip, niente subprocess, niente input(): il programma gira da solo.
- I file dell'utente sono nella cartella "entrata" (elencati sotto): leggili solo da lì, senza cambiarli.
- Salva ogni file da consegnare nella cartella corrente, con un nome breve in italiano senza spazi
  (es. "spese_ottobre.png", "lettera_affitto.docx"). Niente file inutili.
- Grafici: matplotlib.use("Agg"), titoli ed etichette in italiano, numeri leggibili,
  plt.savefig("nome.png", dpi=150, bbox_inches="tight"), mai plt.show().
- Documenti: completi e curati come li farebbe una persona esperta (titolo, sezioni, testo vero e ben scritto in
  italiano, mai segnaposto tipo "[nome]" se il dato è noto). PowerPoint: diapositive con titolo e 3-6 punti brevi.
  PDF con fpdf2: usa il carattere di Windows, pdf.add_font("Arial", fname=r"C:\\Windows\\Fonts\\arial.ttf") e
  pdf.add_font("Arial", style="B", fname=r"C:\\Windows\\Fonts\\arialbd.ttf"), così accenti ed € funzionano.
- Conti: falli fare al codice (con sympy per algebra ed equazioni), mai a mente. Arrotonda in modo sensato.
- Alla fine stampa con print() i risultati principali in italiano: poche righe chiare con i numeri, che Morgana dirà a
  voce. Per un documento stampa cosa contiene in una riga.
- Se mancano dati indispensabili, non inventarli: stampa "MANCA: " e cosa serve sapere.

Rispondi SOLO con il codice, dentro un blocco ```python```.

RICHIESTA DELL'UTENTE
{richiesta}

FILE DELL'UTENTE (in "entrata")
{file}"""


def _anteprima(p: Path) -> str:
    """Due righe su un file, per far capire all'IA com'è fatto (colonne di una tabella, inizio di un testo)."""
    est = p.suffix.lower()
    try:
        if est in (".csv", ".xlsx", ".xls"):
            import pandas as pd

            if est == ".csv":
                import csv

                inizio = p.read_text(encoding="utf-8-sig", errors="replace")[:5000]
                try:
                    sep = csv.Sniffer().sniff(inizio, delimiters=";,\t|").delimiter
                except csv.Error:
                    sep = ","
                # in Italia spesso «12,50» con il punto e virgola come separatore
                decimale = "," if sep != "," and re.search(r"\d,\d", inizio) else "."
                lettura = f'pd.read_csv("entrata/{p.name}", sep={sep!r}, decimal={decimale!r}, encoding="utf-8-sig")'
                tabella = pd.read_csv(p, sep=sep, decimal=decimale, encoding="utf-8-sig", nrows=200)
                return (f"tabella CSV: leggila ESATTAMENTE così: {lettura}\ncolonne {list(tabella.columns)}, tipi "
                        f"{tabella.dtypes.astype(str).to_dict()}; prime righe:\n{tabella.head(5).to_string()}")
            fogli = pd.read_excel(p, sheet_name=None, nrows=200)
            return "\n".join(f"Excel, foglio «{nome}» (pd.read_excel(\"entrata/{p.name}\", sheet_name={nome!r})), "
                             f"colonne {list(t.columns)}; prime righe:\n{t.head(5).to_string()}"
                             for nome, t in list(fogli.items())[:4])
        if est in (".txt", ".md", ".json", ".py", ".html"):
            return "testo, inizio:\n" + p.read_text(encoding="utf-8", errors="replace")[:1500]
        if est in (".pdf", ".docx"):
            from . import computer

            testo, _ = computer.leggi_file(str(p))
            return f"{est[1:].upper()}, inizio del testo:\n{testo[:1500]}"
        if est in IMMAGINI:
            from PIL import Image

            with Image.open(p) as im:
                return f"immagine {im.width}×{im.height}"
    except Exception as e:  # noqa: BLE001
        return f"(non riesco a leggerne l'anteprima: {e})"
    return "file"


def _codice(testo: str) -> str:
    blocco = re.search(r"```(?:python|py)?\s*\n(.*?)```", testo or "", re.S)
    return (blocco.group(1) if blocco else testo or "").strip()


def _ambiente(lavoro: Path) -> dict:
    """Un ambiente pulito: niente chiavi dei servizi (Morgana le ha nelle sue variabili)."""
    sistema = os.environ.get("SystemRoot", r"C:\Windows")
    tmp = lavoro / "tmp"
    tmp.mkdir(exist_ok=True)
    return {"SystemRoot": sistema, "SYSTEMDRIVE": os.environ.get("SYSTEMDRIVE", "C:"), "WINDIR": sistema,
            "PATH": os.pathsep.join([str(Path(sys.executable).parent), str(Path(sys.base_prefix)),
                                     str(Path(sys.base_prefix) / "DLLs"), sistema + r"\System32", sistema]),
            "TEMP": str(tmp), "TMP": str(tmp), "MPLCONFIGDIR": str(GRAFICI_CACHE), "MPLBACKEND": "Agg",
            "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}


def _python() -> str:
    python = Path(sys.executable)
    console = python.with_name("python.exe")  # Morgana gira con pythonw: per leggere l'uscita serve python.exe
    return str(console if console.exists() else python)


def _esegui(lavoro: Path, programma: str, nome: str = "programma.py") -> tuple[int, str, str]:
    (lavoro / nome).write_text(programma, encoding="utf-8")
    GRAFICI_CACHE.mkdir(parents=True, exist_ok=True)
    guardia, tempo = Path(__file__).with_name("laboratorio_guardia.py"), dispositivo.attesa(TEMPO_MASSIMO)  # un PC lento ci mette di più
    try:
        r = subprocess.run([_python(), "-I", str(guardia), str(lavoro), str(lavoro / nome),
                            str(GRAFICI_CACHE)], cwd=str(lavoro), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=tempo, env=_ambiente(lavoro), creationflags=SENZA_FINESTRA)
        return r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired as e:
        uscita = e.stdout.decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        return -1, uscita, f"Il programma ci ha messo più di {tempo:.0f} secondi ed è stato fermato."


def _prodotti(lavoro: Path, prima: set) -> list[Path]:
    return sorted((p for p in lavoro.iterdir() if p.is_file() and p.name not in prima
                   and p.suffix.lower() in CONSEGNABILI and p.stat().st_size > 0), key=lambda p: p.name)


def _consegna(file: list[Path]) -> list[Path]:
    """Nella cartella Documenti, senza sovrascrivere quelli di prima."""
    DOCUMENTI.mkdir(parents=True, exist_ok=True)
    consegnati = []
    for f in file:
        destinazione = DOCUMENTI / f.name
        n = 2
        while destinazione.exists():
            destinazione = DOCUMENTI / f"{f.stem}_{n}{f.suffix}"
            n += 1
        shutil.copy2(f, destinazione)
        consegnati.append(destinazione)
    return consegnati


def _errore_utile(stderr: str) -> str:
    righe = [r for r in (stderr or "").strip().splitlines() if r.strip()]
    return "\n".join(righe[-12:])[-2500:]


_GUARDA = """Un programma ha lavorato per rispondere a questa richiesta. Controlla SOLO se quello che ha prodotto risponde davvero: manca un pezzo chiesto? un numero è impossibile
o in contrasto con i dati? un testo è rimasto a metà o con un segnaposto? Non chiedere abbellimenti.

RICHIESTA
{richiesta}

COSA HA STAMPATO
{uscita}

FILE CREATI
{file}

Rispondi solo con JSON: {{"va_bene": true}} oppure {{"va_bene": false, "manca": "cosa correggere, in una frase"}}"""
_SEGNAPOSTO = re.compile(r"\[(?:nome|cognome|data|indirizzo|inserir\w*|azienda|citt[aà]|importo|il tuo|la tua)[^\]\n]{0,40}\]|\blorem ipsum\b|\bX{4,}\b", re.I)


def _dentro(p: Path) -> str:
    """Il testo di un documento creato, per controllarlo."""
    if p.suffix.lower() in IMMAGINI:
        return _anteprima(p)
    try:
        if p.suffix.lower() == ".xlsx":
            return _anteprima(p)
        from . import computer

        testo, _ = computer.leggi_file(str(p))
        return testo or ""
    except Exception as e:  # noqa: BLE001 - un documento che non si apre è il problema più grave
        return f"(NON SI APRE: {e})"


async def _difetti(richiesta: str, uscita: str, prodotti: list[Path]) -> str:
    """Cosa manca nel risultato, "" se risponde alla richiesta. Il primo controllo non costa niente, il secondo è un cervello piccolo."""
    testi = {p.name: await asyncio.to_thread(_dentro, p) for p in prodotti[:4]}
    for nome, testo in testi.items():
        if testo.startswith("(NON SI APRE"):
            return f"{nome} non si apre: {testo[:200]}"
        segno = _SEGNAPOSTO.search(testo) if Path(nome).suffix.lower() in (".docx", ".pdf", ".pptx", ".txt", ".md") else None
        if segno and not re.search(r"modello|modulo|fac.?simile|da compilare|vuot|bianco", richiesta, re.I):
            return f"in {nome} è rimasto un segnaposto («{segno.group(0)[:40]}»): scrivi il dato vero, o una frase che sta in piedi senza"
    try:
        msg, _ = await llm.chat([{"role": "user", "content": _GUARDA.format(richiesta=richiesta[:1800], uscita=uscita.strip()[-1800:] or "(niente)", file="\n".join(
            f"- {n}: {t[:900]}" for n, t in testi.items()) or "(nessuno)")}], max_token=500, temperatura=0.1, preferisci="groq2,groq3,groq,gemini4", attesa=20, locale=False)
    except llm.NessunCervello:
        return ""
    from . import capacita

    d = capacita._json(re.sub(r"<think>.*?</think>", "", msg.content or "", flags=re.S)) or {}
    return " ".join(str(d.get("manca") or "").split())[:300] if d.get("va_bene") is False else ""


async def lavora(richiesta: str, file: list[Path] | None = None) -> dict:
    """Scrive ed esegue il programma. {"ok", "uscita" (cosa ha stampato), "file" (consegnati), "errore", "tentativi"}."""
    file = [Path(f) for f in (file or []) if Path(f).is_file()]
    lavoro = Path(tempfile.mkdtemp(prefix="morgana_lab_"))
    try:
        entrata = lavoro / "entrata"
        entrata.mkdir()
        descrizioni = []
        for f in file:
            copia = entrata / f.name
            shutil.copy2(f, copia)
            descrizioni.append(f"- entrata/{f.name}: {await asyncio.to_thread(_anteprima, copia)}")
        messaggi = [{"role": "user", "content": SCRIVI.format(nome=config.NOME_UTENTE, richiesta=richiesta.strip(),
                                                                 file="\n".join(descrizioni) or "(nessuno)") + esperienza.a_parole(richiesta, "laboratorio")}]
        buono, sbagliato = None, ("", "")  # il risultato che si può già consegnare; l'ultimo errore e il programma che l'aveva
        prima = {p.name for p in lavoro.iterdir()} | {"programma.py"}
        errore, uscita = "", ""
        for tentativo in range(1, TENTATIVI + 1):
            inizio = time.time()
            try:
                msg, cervello = await llm.chat(messaggi, max_token=5000, temperatura=0.2, preferisci="gemini", attesa=60, ragiona=True)
            except llm.NessunCervello:
                if buono:  # niente più domande per oggi: quello che funziona si consegna
                    break
                raise
            programma = _codice(msg.content)
            if not programma:
                errore = "il cervello non ha scritto il programma"
                continue
            from . import programmatore

            # prima lo si legge: un nome mai definito in una riga che non si raggiunge sempre salterebbe fuori solo più avanti
            guai = programmatore.controlla_python(programma)
            codice, uscita, stderr = (1, "", "; ".join(guai)) if guai else await asyncio.to_thread(_esegui, lavoro, programma)
            prodotti = _prodotti(lavoro, prima)
            log.info("Laboratorio, tentativo %d (%s): uscita %s, %d file, %.0fs", tentativo, cervello, codice,
                     len(prodotti), time.time() - inizio)
            if codice == 0 and "MANCA:" in uscita and file and tentativo < TENTATIVI:
                # spesso non manca niente: il file è stato letto male (separatore, nome di una colonna)
                log.info("Laboratorio: dice che manca qualcosa, ricontrollo come legge il file")
                for p in prodotti:
                    p.unlink(missing_ok=True)
                messaggi += [{"role": "assistant", "content": f"```python\n{programma}\n```"},
                             {"role": "user", "content": f"Ha stampato: {uscita.strip()[-600:]}\nControlla di aver letto "
                                                         "il file esattamente come indicato sopra (separatore, decimali, "
                                                         "nomi delle colonne) e riscrivi tutto il programma. Solo il codice."}]
                continue
            if codice == 0 and (uscita.strip() or prodotti):
                if sbagliato[0]:
                    esperienza.corretto(sbagliato[0], sbagliato[1], programma, "laboratorio")
                # risponde davvero? (una volta sola, e solo se resta il tempo di rifarlo)
                manca = await _difetti(richiesta, uscita, prodotti) if not buono and tentativo < TENTATIVI and "MANCA:" not in uscita else ""
                if manca:
                    log.info("Laboratorio: il risultato non risponde a tutto, lo rifaccio (%s)", manca[:120])
                    da_parte = lavoro / "_buono"
                    da_parte.mkdir(exist_ok=True)
                    buono = {"uscita": uscita, "programma": programma, "file": [Path(shutil.move(str(p), da_parte / p.name)) for p in prodotti]}
                    messaggi += [{"role": "assistant", "content": f"```python\n{programma}\n```"},
                                 {"role": "user", "content": f"Il programma funziona, ma il risultato va corretto: {manca}\nRiscrivi tutto il programma, con le stesse regole. Solo il codice."}]
                    continue
                (config.DATI / "laboratorio_ultimo.py").write_text(programma, encoding="utf-8")
                if "MANCA:" not in uscita:
                    esperienza.tieni(richiesta, "laboratorio", programma)
                return {"ok": True, "uscita": uscita.strip()[-4000:], "file": _consegna(prodotti),
                        "tentativi": tentativo}
            errore = _errore_utile(stderr) or "il programma non ha stampato niente e non ha creato file"
            log.info("Laboratorio, errore: %s", errore.splitlines()[-1] if errore else "")
            sbagliato = (errore, programma)
            for p in prodotti:  # i file a metà del tentativo sbagliato non si consegnano
                p.unlink(missing_ok=True)
            messaggi += [{"role": "assistant", "content": f"```python\n{programma}\n```"},
                         {"role": "user", "content": f"Il programma non ha funzionato:\n{errore}\n\nCorreggilo e "
                                                     "riscrivilo tutto, rispettando le stesse regole. Solo il codice."}]
        if buono:  # la correzione non è riuscita: vale il risultato di prima, che funzionava
            return {"ok": True, "uscita": buono["uscita"].strip()[-4000:], "file": _consegna(buono["file"]), "tentativi": TENTATIVI}
        return {"ok": False, "uscita": uscita.strip()[-2000:], "file": [], "errore": errore, "tentativi": TENTATIVI}
    finally:
        shutil.rmtree(lavoro, ignore_errors=True)
