"""Il laboratorio di Morgana: l'«analisi dati» degli assistenti più famosi, fatta in casa.

Per le cose che a parole un'IA sbaglia o non può consegnare, Morgana scrive un programma Python e lo esegue davvero:
conti esatti ed equazioni, statistiche, analisi di un file Excel/CSV con grafici, e documenti veri da aprire o
stampare (Word, PowerPoint, Excel, PDF). Se il programma va in errore, l'IA legge l'errore e lo corregge (fino a 3
volte). I file creati finiscono in «Progetti Morgana\\Documenti» sul Desktop.

I documenti si fanno con i mattoni di stile_documenti.py (colori, tabelle, grafici, formule già curati); prima di consegnarli Morgana
li guarda (occhi_file.py): se qualcosa è tagliato, vuoto, illeggibile o manca, li corregge. Di ognuno si tiene il programma: «cambialo
così» riparte da lì.

Il programma gira con la guardia (laboratorio_guardia.py): legge solo i file che gli si danno, scrive solo nella sua
cartella, niente internet né altri programmi, e non vede le chiavi di Morgana.
"""
import ast
import asyncio
import base64
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

from . import config, dispositivo, esperienza, llm, occhi_file, stile_documenti

log = logging.getLogger("morgana.laboratorio")
DOCUMENTI = config.PROGETTI / "Documenti"
GRAFICI_CACHE = Path(os.environ.get("LOCALAPPDATA") or config.DATI) / "Morgana" / "laboratorio_grafici"
TEMPO_MASSIMO = 120
TENTATIVI = 4
PAZIENZA = 170  # secondi: dopo, i ritocchi estetici non valgono più l'attesa
CERVELLI = "gemini,gemini2,gemini3,groq,gemini4"
RICORDATI = 12  # di quanti documenti si tiene il programma, per poterli cambiare
IMMAGINI = {".png", ".jpg", ".jpeg", ".svg", ".gif"}
CONSEGNABILI = IMMAGINI | {".docx", ".pptx", ".xlsx", ".pdf", ".csv", ".txt", ".md", ".html", ".json"}
GUARDIA = Path(__file__).with_name("laboratorio_guardia.py")
SENZA_FINESTRA = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0

SCRIVI = """Sei il laboratorio di Morgana, l'assistente di {nome}. Scrivi UN programma Python 3.11 completo che faccia
esattamente ciò che chiede l'utente.

REGOLE
- Librerie: numpy, pandas, matplotlib, sympy, openpyxl, docx (python-docx), pptx (python-pptx), PIL, la libreria standard e i MATTONI qui sotto.
- Niente internet, niente pip, niente subprocess, niente input(): il programma gira da solo.
- I file dell'utente sono nella cartella "entrata" (elencati sotto): leggili solo da lì, senza cambiarli. Per modificarne uno, aprilo con la sua libreria e salva una copia.
- Salva nella cartella corrente SOLO i file da consegnare, con un nome breve in italiano senza spazi (es. "lettera_affitto.docx").
- Conti: falli fare al codice (con sympy per algebra ed equazioni), mai a mente. Arrotonda in modo sensato.
- Contenuti veri, completi e scritti bene in italiano, come li farebbe una persona esperta: niente segnaposto, niente frasi generiche. MAI inventare dati dell'utente (telefoni, email,
  indirizzi, prezzi, premi, spese, nomi): se non li ha detti non metterli, e dillo in fondo con print(). Un file da riempire ha le righe vuote pronte, non dati finti.
- Alla fine stampa con print() i risultati principali in italiano: poche righe chiare con i numeri, che Morgana dirà a voce. Per un documento, cosa contiene in una riga.
- Se mancano dati indispensabili, non inventarli: stampa "MANCA: " e cosa serve sapere. Se il documento sta in piedi anche senza, fallo, e stampa "PUOI AGGIUNGERE: " con quello che lo completerebbe.
- Python 3.11: dentro le graffe di una f-string niente barre rovesciate e niente virgolette uguali a quelle che la aprono.

{mattoni}

Rispondi SOLO con il codice, dentro un blocco ```python```.

RICHIESTA DELL'UTENTE
{richiesta}

FILE DELL'UTENTE (in "entrata")
{file}"""

_MATTONI = """MATTONI PRONTI: from stile import *
Pensano loro a colori, caratteri, spazi e impaginazione: tu ai contenuti. Usali SEMPRE per i file che coprono, senza rifare lo stile a mano.
tema = blu, verde, viola, rosso, arancio, rosa, grafite, acqua: scegli quello adatto all'argomento. Nei testi **grassetto** e *corsivo*.
euro(12.5) → 12,50 €   percento(0.1) → 10%   numero(1234.5) → 1.234,5   oggi() → 5 marzo 2026"""
_DISEGNO = """disegno("detailed description in English, no text in the picture", "orizzontale" | "verticale" | "quadrato") → il percorso di un'illustrazione fatta apposta, oppure None (può succedere: il
  file deve stare bene anche senza). Al massimo 2, solo dove un'immagine serve davvero, con la descrizione scritta direttamente tra le virgolette."""
_DOCUMENTO = """WORD E PDF (relazioni, lettere, guide, preventivi, verbali): stesso codice, .docx o .pdf secondo il nome
d = Documento("Titolo", "sottotitolo", tema="verde", autore="", copertina=False, indice=False)   # copertina e indice solo per quelli lunghi (5 pagine o più); lettera=True: niente titolo né piè di pagina
d.titolo("Capitolo")   d.titolo("Paragrafo", 2)   d.testo("…")   d.testo("…", "destra")   d.elenco(["…"])   d.elenco(["…"], numerato=True)   d.elenco(["…"], spunte=True)   # caselle da spuntare
d.tabella(["Voce", "Quantità", "Prezzo"], [["Stanza", 3, 180.0]], totale=True, formati=["testo", "numero", "euro"], didascalia="…")   # i numeri come numeri; totale anche ["Totale", "", 540.0]
d.numeri([("Costo annuo", "675 €", "a 0,25 € al kWh"), …])   # da 2 a 4 numeri grandi
d.riquadro("…", titolo="…", tipo="nota" | "consiglio" | "attenzione")   d.scheda([("Cliente", "Sig. Neri"), …])   d.citazione("…", "autore")   d.firma("Luogo e data", "Il cliente")
d.grafico("barre", "Titolo che dice la conclusione", ["A", "B"], [3, 5], unita="€")   d.immagine(percorso, "didascalia")   d.pagina()   d.salva("relazione.docx")
Varia i blocchi: testo che spiega, poi tabella, numeri, riquadro o grafico dove aiutano. Paragrafi veri, non solo elenchi."""
_PRESENTAZIONE = """POWERPOINT
p = Presentazione("Titolo", "sottotitolo", tema="viola", autore="", immagine=disegno("…", "verticale"))   # la copertina
p.sezione("Parte", "…")   p.punti("Titolo", ["…"], immagine=None)   # da 3 a 5 punti brevi
p.numeri("Titolo", [("Pianeti", "8", "attorno al Sole"), …])   # da 2 a 4      p.carte("Titolo", [("🌍", "Terra", "una frase"), …])   # da 2 a 6 riquadri con una emoji
p.passi("Titolo", [("1957", "Sputnik…"), …])   # fasi o linea del tempo, da 3 a 6      p.confronto("Titolo", ("Pro", ["…"]), ("Contro", ["…"]))
p.grafico("Titolo", "colonne" | "barre" | "linee" | "area" | "torta", ["A", "B"], [3, 5], unita="km", commento="cosa si vede, in una frase")   # vero, si modifica in PowerPoint
p.tabella("Titolo", ["Nome", "Valore"], [["A", 3]])   p.immagine("Titolo", percorso, "didascalia")   p.citazione("…", "autore")   p.fine("Grazie", "Domande?")   p.salva("nome.pptx")
Ogni metodo fa una diapositiva; tutti accettano note="cosa dire a voce" (mettile sempre: due o tre frasi). Alterna i tipi: mai due diapositive di soli punti di fila. Il titolo di ognuna dice
il messaggio, non l'argomento («I giganti hanno gli anelli», non «Anelli»). Se dice quante diapositive vuole, copertina e chiusura comprese."""
_EXCEL = """EXCEL
c = Cartella("Spese di casa", tema="acqua")
f = c.foglio("Spese", [("Data", "data"), ("Categoria", "scelta", ["Casa", "Spesa"]), ("Descrizione", "testo"), ("Quantità", "intero"), ("Prezzo", "euro"), ("Totale", "euro", "=[Quantità]*[Prezzo]")],
             righe=[], vuote=300, totali=True, nota="come si usa, in una riga")
  # tipi: testo numero intero euro percento data ora scelta (tendina). Formule con i nomi delle colonne tra quadre. righe = i dati veri (date come datetime.date); vuote = righe pronte da riempire
c.riepilogo(f, righe="Categoria", valore="Prezzo", mesi="Data", anno=2026)   # il cruscotto: totali per categoria e mese, media, voce più alta e due grafici, tutto con formule che si aggiornano da sole
c.riepilogo(f, righe="Categoria", valore="Prezzo", nome="Per categoria", grafico="torta", primo=False)   # senza mesi: totale e quota
f.grafico("colonne", "Titolo", "Categoria", ["Prezzo"])   # solo se il foglio ha già i dati
f.zona("Prezzo")   # le celle di una colonna, per una formula in un altro foglio; f.w è il foglio openpyxl per il resto (formule in inglese o in italiano)
c.salva("spese.xlsx")
I conti li fa Excel con le formule, non il programma: così il file resta vivo. Pensa a cosa serve davvero a chi lo usa ogni giorno."""
_PAGINA = """PAGINE GRAFICHE (locandine, volantini, inviti, biglietti, curriculum, attestati, menù, infografiche, etichette)
pagina("locandina.pdf", html, "A4")   # formati: A4, A4 orizzontale, A5, A6, biglietto, quadrato, post, storia, o "100x70" in mm. Il nome può finire in .pdf, .png, .jpg; anche_immagine=True dà anche il PNG
Tu scrivi HTML e CSS (stringa normale con tre virgolette, NON una f-string: le graffe del CSS; i valori mettili con .replace("@TITOLO@", titolo)); lo disegna il browser in una pagina sola, con i colori
fino al bordo. Niente script, niente da internet. Caratteri: 'Segoe UI', 'Segoe UI Black', 'Bahnschrift', 'Impact', 'Georgia', 'Constantia', 'Trebuchet MS', 'Segoe Script', 'Ink Free'.
Come la farebbe un grafico bravo:
- body con larghezza e altezza del formato in mm, overflow:hidden, margini di almeno 12 mm, contenuto distribuito su TUTTO il foglio con display:grid o flex. Misure in mm e pt.
- Una cosa sola domina (titolo enorme o illustrazione), una seconda la accompagna, il resto è piccolo e ordinato. Due colori e un accento, presi dall'argomento; sfondo pieno o sfumato, non bianco vuoto
  (curriculum e attestati invece chiari ed eleganti).
- Un'illustrazione vera: disegno() a tutto foglio o in mezza pagina (<img src> con object-fit:cover), con un velo sfumato sotto le scritte; e forme in SVG curate. Se disegno() è None la pagina ha
  comunque sfondo, forme ed emoji grandi.
- Le informazioni pratiche (quando, dove, quanto) in un blocco che si legge a colpo d'occhio. Corpo minimo 9 pt (locandine 15 pt). Forte contrasto tra scritte e sfondo.
- Curriculum: una pagina, colonna laterale colorata con contatti, lingue e competenze, a destra profilo ed esperienze dalla più recente. SOLO fatti detti dall'utente, perché ci mette la faccia: niente
  ruoli gonfiati («senior», «responsabile»), niente mansioni, risultati, competenze o lingue che non ha nominato (nemmeno «madrelingua»). Sotto un lavoro o un titolo di
  studio di cui sai solo il nome non scrivere descrizioni. Il profilo è una frase che ridice i fatti («Cuoca a Lecce, cinque anni al ristorante Il Faro»), senza aggettivi da pubblicità. Con pochi dati:
  caratteri più grandi e più aria, non più parole, e print("PUOI AGGIUNGERE: contatti, date, mansioni…"). Niente voci né icone vuote per i dati che mancano. Niente disegno(): al suo posto un cerchio con le iniziali."""
_GRAFICO = """GRAFICI COME IMMAGINE
grafico("colonne" | "barre" | "linee" | "area" | "torta" | "punti", "Titolo che dice la conclusione", ["gen", "feb"], [3, 5], nome="spese.png", unita="€", evidenzia="feb", sottotitolo="…", tema="blu")
Più serie: valori={"2025": [3, 5], "2026": [4, 6]}. Barre per confrontare, linee per il tempo, torta solo con poche fette. Per grafici particolari usa matplotlib."""

# che cosa chiede: decide quali mattoni spiegare (una guida corta la rispettano meglio)
_CHE = {
    "ppt": r"power ?point|\bpptx?\b|presentazion|\bslides?\b|diapositiv",
    "excel": r"excel|\bxlsx?\b|foglio (?:di calcolo|elettronico)|fogli\w* (?:per|dove|con cui) (?:tener|segn|calcol)|spreadsheet|gantt|\bregistro (?:delle|dei|di|per)|tabella (?:da|per) (?:compil|tener)|scadenzari",
    "pagina": r"locandin|volantin|manifest|\bposter\b|flyer|\binvit[oi]\b|partecipazion|bigliett|curricul|\bcv\b|attestat|diplom|certificat|\bmen[uù]\b|infografic|brochure|depliant|etichett|cartolin|segnalibr|"
              r"calendario|pergamen|targhett|tesserin|\bpost\b (?:per|di|da)|copertina|cartell[oi]n",
    "doc": r"\bword\b|\bdocx?\b|\bpdf\b|document|relazion|\bletter[ae]\b|preventiv|fattur|verbal|contratt|\bguida\b|manual|\breport\b|tesin|dispens|riassunt|modul[oi]\b|itinerari|ricett|scheda|da stampare",
    "grafico": r"\bgrafic[oi]\b|diagramm|istogramm|andamento",
}


def che_cosa(richiesta: str) -> set[str]:
    r = (richiesta or "").lower()
    trovati = {k for k, v in _CHE.items() if re.search(v, r)}
    if trovati & {"pagina", "ppt", "excel"} and not re.search(r"\bword\b|\bdocx?\b|relazion|\bletter[ae]\b", r):
        trovati.discard("doc")
    if trovati & {"doc", "ppt", "excel"}:
        trovati.discard("grafico")  # hanno già i loro
    return trovati


def _guida(cosa: set[str]) -> str:
    pezzi = [_MATTONI]
    if cosa & {"doc", "ppt", "pagina"}:
        pezzi.append(_DISEGNO)
    pezzi += [testo for k, testo in (("doc", _DOCUMENTO), ("ppt", _PRESENTAZIONE), ("excel", _EXCEL), ("pagina", _PAGINA), ("grafico", _GRAFICO)) if k in cosa]
    if not cosa:  # conti e analisi: se poi serve un grafico, eccolo
        pezzi.append(_GRAFICO)
    return "\n\n".join(pezzi)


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
    blocchi = re.findall(r"```(?:python|py)?[ \t]*\n(.*?)(?:\n```|\Z)", testo or "", re.S)
    return re.sub(r"\s*```\s*$", "", (max(blocchi, key=len) if blocchi else testo or "").strip())


def _tagliato(testo: str) -> bool:
    """Il blocco di codice è cominciato e non è finito: la risposta è arrivata a metà."""
    return (testo or "").count("```") % 2 == 1


async def _scrivi_programma(messaggi: list) -> tuple[str, str]:
    """(il programma, chi l'ha scritto). Se la risposta si interrompe la si fa continuare, invece di buttarla."""
    from . import programmatore

    async def chiedi(domande: list) -> tuple[str, str]:
        errore = None
        for spazio in (14000, 5000, 3600):  # con meno spazio ci stanno anche i cervelli che accettano richieste piccole
            try:
                msg, chi = await llm.chat(domande, max_token=spazio, temperatura=0.25, preferisci=CERVELLI, attesa=90, ragiona=True)
                return msg.content or "", chi
            except llm.NessunCervello as e:
                errore = e
        raise errore

    testo, chi = await chiedi(messaggi)
    for _ in range(2):
        if not _tagliato(testo):
            break
        log.info("Laboratorio: programma tagliato a %d caratteri (%s), lo faccio continuare", len(testo), chi)
        richiesta = messaggi + [{"role": "assistant", "content": testo}, {"role": "user", "content": (
            "Si è interrotto a metà. Continua ESATTAMENTE dal carattere dopo l'ultimo, senza ripetere niente e senza riaprire il blocco; chiudi con ``` alla fine. Le ultime righe erano:\n"
            + testo[-300:])}]
        try:
            seguito, chi = await chiedi(richiesta)
        except llm.NessunCervello:  # si prova con quello che c'è: a volte mancava solo la chiusura
            break
        testo = programmatore._unisci(testo, seguito)
        if "```" in seguito:  # l'ha finito
            testo = testo if not _tagliato(testo) else testo.rstrip("`") + "\n```"
    return _codice(testo), chi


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


def _esegui(lavoro: Path, programma: str, nome: str = "programma.py", stretto: int = 0) -> tuple[int, str, str]:
    (lavoro / nome).write_text(programma, encoding="utf-8")
    GRAFICI_CACHE.mkdir(parents=True, exist_ok=True)
    tempo = dispositivo.attesa(TEMPO_MASSIMO)  # un PC lento ci mette di più
    try:
        r = subprocess.run([_python(), "-I", str(GUARDIA), str(lavoro), str(lavoro / nome),
                            str(GRAFICI_CACHE)], cwd=str(lavoro), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=tempo, env=_ambiente(lavoro) | ({"STILE_STRETTO": str(stretto)} if stretto else {}), creationflags=SENZA_FINESTRA)
        return r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired as e:
        uscita = e.stdout.decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        return -1, uscita, f"Il programma ci ha messo più di {tempo:.0f} secondi ed è stato fermato."


def _prodotti(lavoro: Path, prima: set) -> list[Path]:
    tutti = sorted((p for p in lavoro.iterdir() if p.is_file() and p.name not in prima
                    and p.suffix.lower() in CONSEGNABILI and p.stat().st_size > 0), key=lambda p: p.name)
    buoni = [p for p in tutti if not p.name.startswith("_")]
    if not buoni:  # ha chiesto solo un grafico e il programma non gli ha dato un nome
        buoni = [p.replace(p.with_name(p.name.lstrip("_"))) for p in tutti if p.name.startswith("_grafico_")]
    return buoni


def _pulisci(lavoro: Path, prima: set):
    """Via quello che un tentativo ha lasciato, prima del prossimo."""
    for p in lavoro.iterdir():
        if p.is_file() and p.name not in prima:
            p.unlink(missing_ok=True)


# --- I disegni, la stampa delle pagine, gli occhi ------------------------------------------------------------------------------------------------------
def _disegni_chiesti(programma: str) -> list[tuple[str, str]]:
    """Le illustrazioni che il programma userà: disegno("…", "verticale")."""
    chiesti = []
    try:
        albero = ast.parse(programma)
    except (SyntaxError, ValueError):
        return []
    for n in ast.walk(albero):
        if isinstance(n, ast.Call) and getattr(n.func, "id", getattr(n.func, "attr", "")) == "disegno":
            valori = [a.value for a in [*n.args, *(k.value for k in n.keywords)] if isinstance(a, ast.Constant) and isinstance(a.value, str)]
            if valori and len(valori[0].strip()) > 5:
                chiesti.append((valori[0], valori[1] if len(valori) > 1 else "orizzontale"))
    return list(dict.fromkeys(chiesti))[:2]


async def _disegna(programma: str, lavoro: Path, tranquilla: bool):
    """Prepara le illustrazioni prima di avviare il programma. Se non si può (partita in corso, scheda occupata, niente internet) si va avanti senza."""
    from . import creativita

    dove = lavoro / "disegni"
    for descrizione, formato in _disegni_chiesti(programma):
        dove.mkdir(exist_ok=True)
        qui = dove / stile_documenti.nome_disegno(descrizione, formato)
        gia = sorted(dove.glob("*.jpg"))
        if qui.exists() or tranquilla:
            continue
        if len(gia) >= 2:  # nelle correzioni a volte cambia le parole: valgono i disegni già fatti
            shutil.copy2(gia[0], qui)
            continue
        inizio = time.time()
        try:
            fatta = await asyncio.wait_for(creativita.genera_immagine(descrizione.strip().rstrip(".") + ". No text, no letters, no watermark.", formato if formato in creativita.FORMATI else "orizzontale",
                                                                     controllo=False), 150)
            shutil.move(str(fatta), qui)
            log.info("Laboratorio, disegno in %.0f s: %s", time.time() - inizio, descrizione[:80])
        except Exception as e:  # noqa: BLE001 - è un di più: il documento si fa lo stesso
            log.info("Laboratorio, disegno non fatto: %s", str(e)[:200] or type(e).__name__)


async def _stampa(lavoro: Path) -> dict:
    """Le pagine e i PDF che il programma ha preparato li disegna il browser nascosto. {"foto": {nome: [png]}, "guai": [...]}"""
    esito = {"foto": {}, "guai": []}
    for foglio in sorted(lavoro.glob("_stampa_*.json"))[:6]:
        try:
            j = json.loads(foglio.read_text(encoding="utf-8"))
            uscite = [lavoro / Path(str(u)).name for u in j["uscite"] if Path(str(u)).suffix.lower() in (".pdf", ".png", ".jpg", ".jpeg")][:3]
            if not uscite:
                continue
            e = await occhi_file.impagina(str(j["html"]), uscite, str(j.get("formato") or "A4"), una=bool(j.get("una")), cartella=lavoro)
            if j.get("una"):
                esito["foto"][uscite[0].name] = e["foto"]
                esito["guai"] += [f"{uscite[0].name}: {g}" for g in e["guai"]]
        except Exception as e:  # noqa: BLE001 - senza browser resta la pagina, che si apre e si stampa da sé
            log.info("Pagina non stampata: %s", e)
            if foglio.exists():
                j = json.loads(foglio.read_text(encoding="utf-8"))
                (lavoro / Path(str(j["uscite"][0])).with_suffix(".html").name).write_text(str(j["html"]), encoding="utf-8")
        finally:
            foglio.unlink(missing_ok=True)
    return esito


def _bianca(png: bytes) -> bool:
    """Una pagina senza niente (a parte il numero in fondo)."""
    import io

    from PIL import Image

    with Image.open(io.BytesIO(png)) as im:
        g = im.convert("L").crop((0, 0, im.width, int(im.height * 0.9))).resize((120, 150))
        basso, alto = g.getextrema()
    return alto - basso < 14


def _avanza(png: bytes) -> bool:
    """L'ultima pagina ha solo poche righe in cima (il piè di pagina non conta)."""
    import io

    from PIL import Image, ImageChops

    with Image.open(io.BytesIO(png)) as im:
        g = im.convert("L")
        g = g.crop((0, 0, g.width, int(g.height * 0.91)))
        zona = ImageChops.difference(g, Image.new("L", g.size, g.getpixel((2, 2)))).point(lambda v: 255 if v > 12 else 0).getbbox()
    return bool(zona) and zona[3] < im.height * 0.27


_NUMERI = {n: i for i, n in enumerate("zero una due tre quattro cinque sei sette otto nove dieci undici dodici".split())}
_QUANTE = re.compile(r"\b(\d{1,2}|" + "|".join(list(_NUMERI)[1:]) + r")\s+(pagin[ae]|facciat[ae]|diapositiv[ae]|slides?)\b(?!\s+(?:o|al)\b)", re.I)


def _quante_chieste(richiesta: str) -> dict[str, tuple[int, int]]:
    """«di due pagine», «massimo 7 diapositive»: da quante a quante. {".docx": (2, 2), ".pdf": (2, 2)} o {".pptx": (1, 7)}; {} se non l'ha detto o non è un numero solo."""
    trovate = [m for m in _QUANTE.finditer(richiesta or "") if not re.search(r"(?:almeno|circa|minimo|più di|\d\s*[-/o]|\bo)\s*$", richiesta[:m.start()], re.I)]
    if len(trovate) != 1:
        return {}
    n = int(trovate[0][1]) if trovate[0][1].isdigit() else _NUMERI[trovate[0][1].lower()]
    if not n:
        return {}
    quante = (1 if re.search(r"(?:massimo|\bmax\.?|fino a|non più di|entro)\s*$", richiesta[:trovate[0].start()], re.I) else n, n)
    return {".pptx": quante} if trovate[0][2].lower()[0] in "ds" else {".docx": quante, ".pdf": quante}


async def _guarda(prodotti: list[Path], stampati: dict, tranquilla: bool, richiesta: str = "") -> dict:
    """Com'è venuto ogni file, visto davvero. {"foto": [png], "guai": [difetti misurati], "stringi": avanza per poco sull'ultima pagina}"""
    foto, guai, chieste, stringi = [], list(stampati["guai"]), _quante_chieste(richiesta), False
    for p in prodotti[:4]:
        est = p.suffix.lower()
        if est in (".docx", ".pptx", ".xlsx", ".pdf"):
            visto = await occhi_file.guarda(p, quante=9 if est == ".pptx" else 6, office=not tranquilla)
            guai += [f"{p.name}: {e}" for e in visto["errori"][:5]]
            pagine = visto["pagine"]
            if pagine and len(prodotti) == 1:
                poche, molte = chieste.get(est, (0, 999))
                if pagine > molte:
                    stringi = pagine - molte <= max(1, molte // 3)
                    guai.append(f"sono {pagine} diapositive invece di {molte}: uniscine o togline" if est == ".pptx" else f"sono {pagine} pagine invece di {molte}: accorcia i testi, togli un blocco o usa un grafico in meno")
                elif pagine < poche:
                    guai.append(f"sono {pagine} {'diapositive' if est == '.pptx' else 'pagine'} invece di {poche}: aggiungi contenuti utili")
                elif pagine > poche and est in (".docx", ".pdf") and 1 < pagine == len(visto["foto"]):
                    stringi = _avanza(visto["foto"][-1])
            vuote = [i for i, f in enumerate(visto["foto"], 1) if _bianca(f)] if est != ".xlsx" else []
            if vuote:
                guai.append(f"{p.name}: la pagina {', '.join(map(str, vuote))} è vuota")
            foto += [f for i, f in enumerate(visto["foto"], 1) if i not in vuote]
            if est == ".pdf" and not visto["foto"]:
                foto += stampati["foto"].get(p.name) or []
        elif est in (".png", ".jpg", ".jpeg") and p.stem not in {Path(n).stem for n in stampati["foto"]}:
            foto.append(p.read_bytes())
    return {"foto": foto[:9], "guai": guai, "stringi": stringi}


async def _stringi(lavoro: Path, programma: str, prima: set, prodotti: list[Path], visti: dict, tranquilla: bool, richiesta: str) -> tuple[list[Path], dict]:
    """Un documento che avanza sull'ultima pagina per poche righe: gli stessi contenuti con meno spazio intorno, senza disturbare i cervelli. Se non basta resta com'era."""
    largo = lavoro / "_largo"
    shutil.rmtree(largo, ignore_errors=True)
    largo.mkdir()
    tenuti = [Path(shutil.move(str(p), largo / p.name)) for p in prodotti]
    for quanto in (1, 2):
        _pulisci(lavoro, prima)
        codice, _, _ = await asyncio.to_thread(_esegui, lavoro, programma, "programma.py", quanto)
        if codice:
            break
        stampati = await _stampa(lavoro)
        nuovi = _prodotti(lavoro, prima)
        adesso = await _guarda(nuovi, stampati, tranquilla, richiesta)
        if [p.name for p in nuovi] == [p.name for p in tenuti] and not adesso["stringi"] and len(adesso["guai"]) <= len(visti["guai"]):
            log.info("Laboratorio: stretto un po', adesso ci sta")
            return nuovi, adesso
    _pulisci(lavoro, prima)
    return tenuti, visti


def _consegna(file: list[Path], al_posto: dict[str, str] | None = None) -> list[Path]:
    """Nella cartella Documenti, senza sovrascrivere quelli di prima. al_posto: {nome: impronta} dei file che si stanno cambiando: se l'utente
    non li ha toccati, quello nuovo prende il loro posto (il programma del vecchio resta, si può rifare)."""
    DOCUMENTI.mkdir(parents=True, exist_ok=True)
    consegnati = []
    for f in file:
        destinazione = DOCUMENTI / f.name
        if al_posto and f.name in al_posto and destinazione.exists() and _impronta(destinazione) == al_posto[f.name]:
            try:
                shutil.copy2(f, destinazione)
                consegnati.append(destinazione)
                continue
            except OSError:  # è aperto in Word o in Excel: gliene do una copia nuova
                pass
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
o in contrasto con i dati? un testo è rimasto a metà o con un segnaposto? Non chiedere abbellimenti. Un dato che nella richiesta non c'è (contatti, date, indirizzi, nomi) non è un difetto: non chiedere di aggiungerlo.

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


_COMUNI = set("della delle dello degli nella nelle nello negli dalla dalle dallo sulla sulle alla alle allo agli come anche sono stato stata presso oltre verso quale quali questo questa ogni tutti tutte dove "
              "quando molto molti molte loro sua suoi sue suo mia miei mie con per una uno del dei che".split())


def _radici(testo: str) -> list[str]:
    """L'inizio delle parole che contano, senza accenti: «grafica» e «grafico» valgono uguale."""
    piano = "".join(c for c in unicodedata.normalize("NFD", testo.lower()) if not unicodedata.combining(c))
    return [w[:5] for w in re.findall(r"[a-z]{4,}", piano) if w not in _COMUNI]


def _non_detto(detto: str, testo: str) -> list[str]:
    """In un curriculum contano solo i fatti della persona: le frasi intere fatte quasi tutte di parole che non ha mai detto."""
    sue, trovate = set(_radici(detto)), []
    for frase in re.split(r"(?<=[.!?;])\s+|\n(?=\s*[A-ZÀ-Ý•·–|-])", testo):
        frase = " ".join(frase.split())
        radici = _radici(frase)
        if len(frase.split()) < 6 or len(radici) < 4 or re.search(r"trattamento dei (?:miei )?dati|2016/679|GDPR", frase, re.I):
            continue
        if sum(r in sue for r in radici) / len(radici) < 0.34:
            trovate.append(frase)
    return trovate


_OCCHIO = """Sei un grafico esigente e guardi com'è venuto questo lavoro prima che arrivi a chi l'ha chiesto. Nell'immagine ci sono le sue pagine, in ordine.

RICHIESTA
{richiesta}

COSA HA STAMPATO IL PROGRAMMA
{uscita}

Controlla: risponde a TUTTO quello che è stato chiesto? c'è una scritta tagliata, sovrapposta, troppo piccola o illeggibile sullo sfondo? grandi zone vuote o elementi buttati lì? un'immagine o un grafico
sbagliato, storto o senza senso? numeri che si contraddicono tra loro (un risparmio più grande della spesa, percentuali che non tornano con le cifre)? errori di italiano, dati impossibili, dati personali inventati (telefoni, email, prezzi; in un curriculum anche ruoli, mansioni o competenze che non ha detto)? Una locandina, un invito o un curriculum deve sembrare fatto da un
professionista, non un foglio di testo. Le righe vuote e i grafici ancora senza dati di un file da compilare vanno bene. Un dato che nella richiesta non c'è (contatti, date, indirizzi, nomi) non è un difetto: non chiedere di aggiungerlo. Non fare il pignolo: segnala solo quello che una persona noterebbe.
Rispondi solo con JSON: {{"va_bene": true}} oppure {{"va_bene": false, "manca": "al massimo tre correzioni concrete, dalla più importante, separate da punto e virgola"}}"""


async def _difetti(richiesta: str, uscita: str, prodotti: list[Path], foto: list[bytes] = ()) -> str:
    """Cosa manca nel risultato, "" se risponde alla richiesta. Il primo controllo non costa niente; poi un cervello che vede guarda la foto, o
    uno piccolo legge il testo."""
    testi = {p.name: await asyncio.to_thread(_dentro, p) for p in prodotti[:4]}
    for nome, testo in testi.items():
        if testo.startswith("(NON SI APRE"):
            return f"{nome} non si apre: {testo[:200]}"
        segno = _SEGNAPOSTO.search(testo) if Path(nome).suffix.lower() in (".docx", ".pdf", ".pptx", ".txt", ".md") else None
        if segno and not re.search(r"modello|modulo|fac.?simile|da compilare|vuot|bianco", richiesta, re.I):
            return f"in {nome} è rimasto un segnaposto («{segno.group(0)[:40]}»): scrivi il dato vero, o una frase che sta in piedi senza"
    from . import capacita

    if foto:
        try:
            insieme = await asyncio.to_thread(occhi_file.insieme, list(foto), 1400)
            msg, _ = await llm.chat([{"role": "user", "content": [{"type": "text", "text": _OCCHIO.format(richiesta=richiesta[:1800], uscita=uscita.strip()[-900:] or "(niente)")},
                                                                  {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64.b64encode(insieme).decode()}"}}]}],
                                    visione=True, max_token=900, temperatura=0.1, attesa=40, locale=False)
            d = capacita._json(re.sub(r"<think>.*?</think>", "", msg.content or "", flags=re.S))
            if isinstance(d, dict) and "va_bene" in d:
                return " ".join(str(d.get("manca") or "").split())[:600] if d["va_bene"] is False else ""
        except Exception as e:  # noqa: BLE001 - nessuno che possa guardarla adesso: si legge il testo
            log.info("Laboratorio: nessuno può guardare il risultato (%s)", str(e)[:120])
    try:
        msg, _ = await llm.chat([{"role": "user", "content": _GUARDA.format(richiesta=richiesta[:1800], uscita=uscita.strip()[-1800:] or "(niente)", file="\n".join(
            f"- {n}: {t[:900]}" for n, t in testi.items()) or "(nessuno)")}], max_token=500, temperatura=0.1, preferisci="groq2,groq3,groq,gemini4", attesa=20, locale=False)
    except llm.NessunCervello:
        return ""
    d = capacita._json(re.sub(r"<think>.*?</think>", "", msg.content or "", flags=re.S)) or {}
    return " ".join(str(d.get("manca") or "").split())[:300] if d.get("va_bene") is False else ""


# --- I documenti già fatti: si tiene il programma, così si possono cambiare ----------------------------------------------------------------------------
def _registro() -> Path:
    return config.DATI / "documenti"


def fatti() -> list[dict]:
    """I documenti che si possono ancora cambiare, l'ultimo per primo."""
    trovati = []
    for f in _registro().glob("*/scheda.json"):
        try:
            s = json.loads(f.read_text(encoding="utf-8"))
            if isinstance(s, dict) and s.get("programma") and s.get("file"):
                trovati.append({**s, "id": f.parent.name})
        except (OSError, ValueError):
            continue
    return sorted(trovati, key=lambda s: s.get("ts", 0), reverse=True)


def trova(nome: str = "") -> dict | None:
    """Il documento con quel nome (anche detto a metà); senza nome, l'ultimo."""
    from . import capire

    elenco = fatti()
    cercato = {p[:5] for p in capire.piana(re.sub(r"\.\w{2,4}$", "", nome or "")).split() if len(p) > 2 and p not in ("ultimo", "documento", "file", "quello", "prima")}
    if not cercato:
        return elenco[0] if elenco else None
    voti = [(len(cercato & {p[:5] for p in capire.piana(" ".join([*s["file"], s.get("richiesta", "")]).replace("_", " ").replace(".", " ")).split()}) / len(cercato), -i) for i, s in enumerate(elenco)]
    meglio = max(voti, default=None)
    return elenco[-meglio[1]] if meglio and meglio[0] >= 0.5 else None


def _impronta(p: Path) -> str:
    try:
        return hashlib.sha256(p.read_bytes()).hexdigest()
    except OSError:
        return ""


def _ricorda(richiesta: str, programma: str, consegnati: list[Path], entrate: list[Path], lavoro: Path, da: dict | None):
    """Il programma di un documento, i suoi disegni e da quali file veniva."""
    if not any(p.suffix.lower() in (".docx", ".pptx", ".xlsx", ".pdf", ".png", ".jpg") for p in consegnati):
        return
    try:
        qui = _registro() / f"{time.strftime('%Y%m%d_%H%M%S')}_{hashlib.sha1(programma.encode()).hexdigest()[:6]}"
        qui.mkdir(parents=True, exist_ok=True)
        if (lavoro / "disegni").is_dir():
            shutil.copytree(lavoro / "disegni", qui / "disegni", dirs_exist_ok=True)
        (qui / "scheda.json").write_text(json.dumps({"richiesta": (f"{da['richiesta']}\n- poi: {richiesta}" if da else richiesta)[-3000:], "programma": programma, "file": [p.name for p in consegnati],
                                                     "impronte": [_impronta(p) for p in consegnati], "entrate": [str(p) for p in entrate], "ts": round(time.time())}, ensure_ascii=False), encoding="utf-8")
        for vecchio in fatti()[RICORDATI:]:
            shutil.rmtree(_registro() / vecchio["id"], ignore_errors=True)
    except OSError as e:
        log.debug("Documento non ricordato: %s", e)


_TOCCATO = """

ATTENZIONE: dopo, l'utente ha scritto o cambiato qualcosa A MANO in questo file, che è in entrata/{nome}. Non rifarlo da capo: perderebbe i suoi dati. Aprilo con la sua libreria (openpyxl, docx, pptx),
fai solo il cambiamento chiesto lasciando tutto il resto com'è, e salvalo nella cartella corrente con lo stesso nome."""
_CAMBIA = """Questo programma ha creato il documento che l'utente ha già ({file}). La richiesta era:
{prima}

```python
{programma}
```

ADESSO L'UTENTE VUOLE CAMBIARLO COSÌ
{richiesta}

Riscrivi tutto il programma con questo cambiamento, lasciando uguale tutto il resto (stessi contenuti, stesso nome del file, stesse righe disegno(…)). Solo il codice."""


async def lavora(richiesta: str, file: list[Path] | None = None, cambia: dict | None = None) -> dict:
    """Scrive ed esegue il programma. {"ok", "uscita" (cosa ha stampato), "file" (consegnati), "errore", "tentativi", "restano" (difetti rimasti)}.
    cambia: la scheda di un documento già fatto (vedi trova), da modificare."""
    from . import gioco_aiuto, programmatore

    partenza = time.time()
    toccati, vecchi = [], dict(zip(cambia["file"], cambia.get("impronte") or [])) if cambia else {}
    if cambia:
        toccati = [p for n, i in vecchi.items() if (p := DOCUMENTI / n).is_file() and p.suffix.lower() in (".xlsx", ".docx", ".pptx") and _impronta(p) != i]
        file = [*(file or []), *toccati, *(p for x in cambia.get("entrate") or [] if (p := Path(x)).is_file())]
    file = [Path(f) for f in (file or []) if Path(f).is_file()]
    lavoro = Path(tempfile.mkdtemp(prefix="morgana_lab_"))
    try:
        tranquilla = bool(await asyncio.to_thread(gioco_aiuto.gioco_adesso))  # durante una partita niente Office e niente scheda video
        entrata = lavoro / "entrata"
        entrata.mkdir()
        descrizioni = []
        for f in file:
            copia = entrata / f.name
            shutil.copy2(f, copia)
            descrizioni.append(f"- entrata/{f.name}: {await asyncio.to_thread(_anteprima, copia)}")
        cosa = che_cosa(f"{cambia['richiesta']} {' '.join(cambia['file'])} {richiesta}" if cambia else richiesta)
        tipo = "documento" if cosa else "laboratorio"
        chiesto = _CAMBIA.format(file=", ".join(cambia["file"]), prima=cambia["richiesta"], programma=cambia["programma"], richiesta=richiesta.strip()) if cambia else richiesta.strip()
        chiesto += "".join(_TOCCATO.format(nome=p.name) for p in toccati)
        if cambia and (_registro() / cambia["id"] / "disegni").is_dir():
            shutil.copytree(_registro() / cambia["id"] / "disegni", lavoro / "disegni")
        domanda = {"role": "user", "content": SCRIVI.format(nome=config.NOME_UTENTE, mattoni=_guida(cosa), richiesta=chiesto, file="\n".join(descrizioni) or "(nessuno)")
                   + esperienza.a_parole(richiesta, tipo, codice=not cambia)}
        messaggi = [domanda]
        ritocchi = 0  # quante volte è stato rifatto solo per come si presenta: due bastano
        buono, sbagliato = None, ("", "")  # il risultato che si può già consegnare; l'ultimo errore e il programma che l'aveva
        prima = {"programma.py"}
        errore, uscita = "", ""

        def finito(r: dict, tentativo: int) -> dict:
            (config.DATI / "laboratorio_ultimo.py").write_text(r["programma"], encoding="utf-8")
            if "MANCA:" not in r["uscita"] and not cosa:  # nei documenti ci sono i dati di chi li chiede: non si riusano per altri
                esperienza.tieni(richiesta, tipo, r["programma"])
            consegnati = _consegna(r["file"], vecchi)
            _ricorda(richiesta.strip(), r["programma"], consegnati, file, lavoro, cambia)
            return {"ok": True, "uscita": r["uscita"].strip()[-4000:], "file": consegnati, "tentativi": tentativo, "restano": r["guai"][:4]}

        for tentativo in range(1, TENTATIVI + 1):
            inizio = time.time()
            _pulisci(lavoro, prima)
            try:
                programma, cervello = await _scrivi_programma(messaggi)
            except llm.NessunCervello:
                if buono:  # niente più domande per oggi: quello che funziona si consegna
                    break
                raise
            if not programma:
                errore = "il cervello non ha scritto il programma"
                continue
            # prima lo si legge: un nome mai definito in una riga che non si raggiunge sempre salterebbe fuori solo più avanti
            guai = programmatore.controlla_python(programma, {"stile"})
            if not guai:
                adesso = time.time()
                await _disegna(programma, lavoro, tranquilla)
                partenza += time.time() - adesso  # il tempo dei disegni non toglie quello per correggere
            codice, uscita, stderr = (1, "", "; ".join(guai)) if guai else await asyncio.to_thread(_esegui, lavoro, programma)
            stampati = await _stampa(lavoro) if codice == 0 else {"foto": {}, "guai": []}
            prodotti = _prodotti(lavoro, prima)
            log.info("Laboratorio, tentativo %d (%s): uscita %s, %d file, %.0fs", tentativo, cervello, codice,
                     len(prodotti), time.time() - inizio)
            risposta = {"role": "assistant", "content": f"```python\n{programma}\n```"}
            if codice == 0 and "MANCA:" in uscita and file and tentativo < TENTATIVI and not buono:
                # spesso non manca niente: il file è stato letto male (separatore, nome di una colonna)
                log.info("Laboratorio: dice che manca qualcosa, ricontrollo come legge il file")
                messaggi = [domanda, risposta,
                            {"role": "user", "content": f"Ha stampato: {uscita.strip()[-600:]}\nControlla di aver letto "
                                                        "il file esattamente come indicato sopra (separatore, decimali, "
                                                        "nomi delle colonne) e riscrivi tutto il programma. Solo il codice."}]
                continue
            if codice == 0 and (uscita.strip() or prodotti):
                if sbagliato[0]:
                    esperienza.corretto(sbagliato[0], sbagliato[1], programma, tipo)
                    sbagliato = ("", "")
                if "guai" in stampati and stampati["guai"]:
                    log.info("Laboratorio, misurando la pagina: %s", "; ".join(stampati["guai"])[:300])
                visti = await _guarda(prodotti, stampati, tranquilla, richiesta)
                if visti["stringi"] and "Documento(" in programma:
                    prodotti, visti = await _stringi(lavoro, programma, prima, prodotti, visti, tranquilla, richiesta)
                if re.search(r"curricul|\bcv\b", f"{cambia['richiesta'] if cambia else ''} {richiesta}", re.I) and not re.search(r"invent|finto|di esempio|di prova|fac.?simile|modello vuoto", richiesta, re.I):
                    detto = " ".join([richiesta, f"{cambia['richiesta']} {cambia['programma']}" if cambia else "", *descrizioni, *[_dentro(f) for f in entrata.iterdir() if f.is_file()]])
                    scritti = [await asyncio.to_thread(_dentro, f) for f in prodotti if f.suffix.lower() in (".pdf", ".docx")]
                    in_piu = [x for s in scritti for x in _non_detto(detto, s)]
                    if any(re.search(r"_{5,}|\.{8,}", s) for s in scritti):
                        visti["guai"].append("ci sono righe vuote da riempire (____): in un curriculum le voci senza dato non si mettono proprio")
                    if in_piu:
                        visti["guai"].append("nel curriculum ci sono frasi che la persona non ha detto (" + ", ".join(f"«{x[:70]}»" for x in in_piu[:4]) + "): toglile e lascia i fatti (ruolo, ditta, durata, titolo); lo spazio riempilo "
                                             "con caratteri più grandi e aria, non con parole")
                ancora = tentativo < TENTATIVI and ritocchi < 2 and ("MANCA:" not in uscita or prodotti) and (not ritocchi or time.time() - partenza < PAZIENZA)
                # risponde davvero, e si presenta bene? (il giudizio una volta sola; i difetti misurati finché c'è tempo)
                giudizio = await _difetti(richiesta if not cambia else f"{cambia['richiesta']}\nCambiamento chiesto adesso: {richiesta}", uscita, prodotti, visti["foto"]) if ancora and not buono else ""
                qui = {"uscita": uscita, "programma": programma, "guai": visti["guai"], "punti": 3 * len(visti["guai"]) + (2 if giudizio else 0)}
                if buono and qui["punti"] > buono["punti"]:  # la correzione ha peggiorato: vale quello di prima
                    return finito(buono, tentativo)
                manca = "; ".join([*visti["guai"][:6], *([giudizio] if giudizio else [])]) if ancora else ""
                if not manca:
                    return finito({**qui, "file": prodotti}, tentativo)
                log.info("Laboratorio: il risultato va corretto (%s)", manca[:200])
                ritocchi += 1
                da_parte = lavoro / f"_buono{tentativo}"
                da_parte.mkdir(exist_ok=True)
                buono = {**qui, "file": [Path(shutil.move(str(p), da_parte / p.name)) for p in prodotti]}
                messaggi = [domanda, risposta, {"role": "user", "content": f"Il programma funziona, ma guardando il risultato va corretto: {manca}\nQuello che l'utente non ha detto non inventarlo e non lasciargli righe vuote. Riscrivi tutto il programma, con le stesse regole e le stesse "
                                                                           "righe disegno(…). Solo il codice."}]
                continue
            errore = _errore_utile(stderr) or "il programma non ha stampato niente e non ha creato file"
            log.info("Laboratorio, errore: %s", errore.splitlines()[-1] if errore else "")
            sbagliato = (errore, programma)
            messaggi = [domanda, risposta, {"role": "user", "content": f"Il programma non ha funzionato:\n{errore}\n\nCorreggilo e "
                                                                       "riscrivilo tutto, rispettando le stesse regole. Solo il codice."}]
        if buono:  # la correzione non è riuscita: vale il risultato di prima, che funzionava
            return finito(buono, TENTATIVI)
        return {"ok": False, "uscita": uscita.strip()[-2000:], "file": [], "errore": errore, "tentativi": TENTATIVI}
    finally:
        shutil.rmtree(lavoro, ignore_errors=True)
