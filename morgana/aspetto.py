"""L'aspetto di Morgana e della sua finestra.

- tema: uno dei 10 temi di colore (i colori veri stanno nella pagina, web/temi.js): cambiano la finestra e la luce
  dell'ologramma, non i colori di Morgana;
- forma: «viva» (il suo disegno a strati che gira la testa, ride, si arrabbia: web/viva), «ologramma» (il disegno intero
  fatto di luce), «3d» (il modello .vrm dell'utente, se c'è) oppure «sfera» (il nucleo di particelle);
- il volto e il corpo sono FISSI: i disegni in web/volto (fronte.png, schiena.png e i punti del viso in punti.json) e il
  modello 3D dell'utente (un file .vrm, di solito morgana.vrm; barra.vrm per la figurina sulla barra delle app).
  Morgana non li può cambiare in nessun modo (non c'è uno strumento né una pagina per farlo): li cambia solo
  l'utente, a mano, sostituendo quei file fuori da Morgana;
- tasti_nascosti: i tasti in basso che l'utente non vuole vedere (si scelgono in ⚙️ Impostazioni). Quelli delle funzioni a
  riposo (funzioni.py) spariscono e tornano da soli.
"""
import json
import logging
import re
import unicodedata
import zlib
from urllib.parse import quote

from . import config, memoria

log = logging.getLogger("morgana.aspetto")

TEMI = {
    "ametista": "Ametista (viola)", "oceano": "Oceano (blu)", "smeraldo": "Smeraldo (verde)",
    "cremisi": "Cremisi (rosso)", "oro": "Oro (ambra)", "ghiaccio": "Ghiaccio (bianco e azzurro)",
    "tramonto": "Tramonto (arancio e rosa)", "notte": "Notte (argento)", "neon": "Neon (rosa e ciano)",
    "sakura": "Sakura (rosa)",
}
# i tasti in basso che si possono nascondere (Parla e ⚙️ Impostazioni restano sempre)
TASTI = {
    "btn-continuo": "👂 Ascolto continuo", "btn-voce": "🔊 Voce", "btn-mappa": "🌍 Globo", "btn-agenda": "📋 Agenda",
    "btn-casa": "🏠 Casa",
    "btn-trading": "📈 Trading", "btn-spese": "💶 Spese", "btn-focus": "🎯 Focus", "btn-diario": "📔 Diario",
    "btn-giochi": "🎮 Giochi", "btn-sistema": "🖥️ PC", "btn-occhio": "👁️ Occhio", "btn-telefono": "📲 Telefono",
    "btn-ologramma": "🛸 Ologramma", "btn-migliorie": "🧩 Migliorie",
}  # (la voce e il tutorial stanno in cima alle Impostazioni)
# chat: la colonna della conversazione a sinistra. Nascosta, resta la riga per scrivere e le risposte si leggono nei
# sottotitoli sotto di lei
FORME = ("viva", "ologramma", "3d", "sfera")
PREDEFINITE = {"tema": "ametista", "forma": "viva", "tasti_nascosti": [], "chat": True}
VOLTO = config.WEB / "volto"
VIVA = config.WEB / "viva"
# la frase per chi chiede di cambiarle faccia, capelli, vestiti o corpo
VOLTO_FISSO = ("Il mio volto e il mio corpo sono quelli dei disegni fatti apposta per me: non li posso cambiare io, "
               "né da sola né se me lo chiedono. Li può cambiare solo lui, a mano, fuori da me.")


def interfaccia() -> dict:
    try:
        salvate = json.loads(memoria.leggi("interfaccia") or "{}")
    except ValueError:
        salvate = {}
    dati = {**PREDEFINITE, **{k: v for k, v in salvate.items() if k in PREDEFINITE}}
    if dati["tema"] not in TEMI:
        dati["tema"] = PREDEFINITE["tema"]
    if dati["forma"] not in FORME:
        dati["forma"] = PREDEFINITE["forma"]
    if not isinstance(dati["chat"], bool):
        dati["chat"] = PREDEFINITE["chat"]
    dati["tasti_nascosti"] = [t for t in dati["tasti_nascosti"] if t in TASTI]
    from . import funzioni

    dati = _viva_nuova(_vrm_nuovo(dati))
    if dati["forma"] == "viva" and not viva_pronta():
        dati["forma"] = "ologramma"
    return {**dati, "a_riposo": funzioni.tasti_a_riposo(), "da_aggiungere": funzioni.tasti_a_riposo(fuori=True)}  # il tasto di una funzione che dorme non si vede


def aggiorna(**cambi) -> dict:
    dati = {k: v for k, v in interfaccia().items() if k in PREDEFINITE}
    for k, v in cambi.items():
        if k in PREDEFINITE and v is not None:
            dati[k] = v
    memoria.imposta("interfaccia", json.dumps(dati, ensure_ascii=False))
    return interfaccia()


def _semplice(testo: str) -> str:
    t = unicodedata.normalize("NFKD", testo or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def trova_tema(testo: str) -> str | None:
    """«metti il tema verde», «tema oceano», «rosso»: il nome del tema (o None)."""
    t = _semplice(testo)
    for nome, descrizione in TEMI.items():
        if nome in t or any(p in t.split() for p in _semplice(descrizione).replace(nome, "").split() if len(p) > 3):
            return nome
    sinonimi = {"viola": "ametista", "blu": "oceano", "azzurro": "ghiaccio", "verde": "smeraldo", "rosso": "cremisi",
                "giallo": "oro", "dorato": "oro", "bianco": "ghiaccio", "arancione": "tramonto", "grigio": "notte",
                "argento": "notte", "nero": "notte", "rosa": "sakura", "fucsia": "neon", "cyberpunk": "neon"}
    return next((v for k, v in sinonimi.items() if k in t.split()), None)


# --- Il volto (fisso) --------------------------------------------------------------------------------------------------
def avatar_attuale() -> dict | None:
    """Il corpo dell'ologramma: i disegni in web/volto. L'indirizzo cambia quando l'utente cambia i file (così la
    finestra non tiene in memoria quelli vecchi). None se mancano (allora si vede la sfera)."""
    fronte, punti = VOLTO / "fronte.png", VOLTO / "punti.json"
    if not fronte.is_file() or not punti.is_file():
        return None
    try:
        dati = json.loads(punti.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        log.warning("web/volto/punti.json non si legge: l'ologramma resta spento")
        return None
    versione = lambda f: int(f.stat().st_mtime) if f.is_file() else 0  # noqa: E731
    schiena = VOLTO / "schiena.png"
    info = {"id": "volto", "nome": "Morgana", "punti": dati,
            "fronte": f"/static/volto/fronte.png?v={versione(fronte)}",
            "schiena": f"/static/volto/{'schiena' if schiena.is_file() else 'fronte'}.png?v={versione(schiena)}"}
    if viva_pronta():
        info["viva"] = True
    vrm = modello_vrm()
    if vrm:
        info["vrm"] = {"url": f"/static/volto/{quote(vrm.name)}?v={versione(vrm)}", "nome": vrm.stem}
    return info


_viva: dict = {}


def togli_resti():
    """Dopo un aggiornamento: i file della figura intera stavano a parte, adesso sono insieme agli altri in web/viva."""
    import shutil

    if (VIVA / "intera.webp").is_file():
        (VIVA.parent / "avatar_corpo.js").unlink(missing_ok=True)
        shutil.rmtree(VIVA.parent / "corpo", ignore_errors=True)


def corpo_pronto() -> int:
    """La versione degli strati della figura, gambe comprese: serve a lei piccola sulla barra. 0 = non c'è, o l'utente ha messo un
    disegno suo."""
    try:
        return int(json.loads((VIVA / "viva.json").read_text(encoding="utf-8")).get("versione", 1)) if viva_pronta() else 0
    except (OSError, ValueError):
        return 0


def viva_pronta() -> int:
    """La versione degli strati di web/viva (0 = non ci sono). Valgono solo per il disegno da cui vengono: se l'utente
    mette un altro fronte.png, si torna al disegno intero finché non ci sono i suoi strati."""
    dati, fronte = VIVA / "viva.json", VOLTO / "fronte.png"
    try:
        a, b = dati.stat(), fronte.stat()
        chiave = (a.st_mtime_ns, a.st_size, b.st_mtime_ns, b.st_size)
        if _viva.get("chiave") != chiave:
            d = json.loads(dati.read_text(encoding="utf-8"))
            suo = d.get("disegno") == zlib.crc32(fronte.read_bytes())
            _viva.update(chiave=chiave, versione=int(d.get("versione") or 1) if suo else 0)
        return _viva["versione"]
    except (OSError, ValueError, TypeError):
        return 0


def _viva_nuova(dati: dict) -> dict:
    """La prima volta che ci sono gli strati, Morgana si mostra viva (una volta sola: poi vale la scelta dell'utente)."""
    if memoria.leggi("viva_vista") or not viva_pronta():
        return dati
    memoria.imposta("viva_vista", "1")
    if dati["forma"] in ("ologramma", "3d"):
        dati = {**dati, "forma": "viva"}
        memoria.imposta("interfaccia", json.dumps(dati, ensure_ascii=False))
    return dati


def modello_vrm():
    """Il modello 3D fatto dall'utente con VRoid Studio: un file .vrm in web/volto («morgana.vrm», oppure il più
    recente se ce ne sono altri). None se non c'è."""
    try:
        tutti = [f for f in VOLTO.glob("*.vrm") if f.is_file() and f.stat().st_size > 1000 and f.name != "barra.vrm"]
    except OSError:
        return None
    if not tutti:
        return None
    scelto = VOLTO / "morgana.vrm"
    return scelto if scelto in tutti else max(tutti, key=lambda f: f.stat().st_mtime)


def modello_barra():
    """Il modello della figurina sulla barra delle app, che si siede e cammina: «barra.vrm» (con lo scheletro), se no
    quello della finestra."""
    f = VOLTO / "barra.vrm"
    return f if f.is_file() else modello_vrm()


def modello_animato(f=None) -> bool:
    """Il modello 3D ha lo scheletro VRM (si muove, fa i gesti)? Un normale file glTF, anche chiamato .vrm, si mostra
    fermo con tutti i suoi dettagli (vedi web/avatar_vrm.js)."""
    import struct

    f = f or modello_vrm()
    if not f:
        return False
    try:
        with open(f, "rb") as h:
            testa = h.read(20)
            if testa[:4] != b"glTF":
                return False
            lungo = struct.unpack("<I", testa[12:16])[0]
            dati = json.loads(h.read(lungo))
    except (OSError, ValueError, struct.error):
        return False
    return bool(set(dati.get("extensionsUsed", [])) & {"VRMC_vrm", "VRM"})


def _vrm_nuovo(dati: dict) -> dict:
    """Quando l'utente mette (o cambia) il suo modello VRoid in web/volto, Morgana si mostra subito in 3D, una volta
    sola: se poi l'utente sceglie un altro aspetto, resta la sua scelta finché il file non cambia di nuovo."""
    vrm = modello_vrm()
    if not vrm:
        return dati
    firma = f"{vrm.name}|{int(vrm.stat().st_mtime)}|{vrm.stat().st_size}"
    if memoria.leggi("vrm_visto") == firma:
        return dati
    memoria.imposta("vrm_visto", firma)
    dati = {**dati, "forma": "3d"}
    memoria.imposta("interfaccia", json.dumps(dati, ensure_ascii=False))
    log.info("Nuovo modello VRoid in web/volto (%s): Morgana si mostra in 3D", vrm.name)
    return dati


# I gesti che l'ologramma sa fare (a voce: «girati», «annuisci», «fai un giro»…)
GESTI = {
    "girati": "si gira e ti dà le spalle", "voltati": "si rigira verso di te", "giro": "fa un giro su sé stessa",
    "annuisci": "fa sì con la testa", "no": "fa no con la testa", "inchino": "fa un inchino", "salta": "fa un salto",
    "balla": "balla un po'", "inclina": "inclina la testa", "destra": "si gira un poco a destra",
    "sinistra": "si gira un poco a sinistra", "occhiolino": "fa l'occhiolino", "saluta": "ti saluta",
    "avvicinati": "si avvicina", "allontanati": "si allontana", "sparisci": "sparisce", "riappari": "ricompare",
    "normale": "torna come prima", "esplodi": "si scompone in luce e si ricompone",
    "sgranchisciti": "si sgranchisce: si stira, ruota il busto e il collo, sbadiglia", "spalle": "alza le spalle",
    "indica": "alza l'indice", "vittoria": "fa il segno della vittoria", "esulta": "alza le braccia ed esulta",
    "mano_destra": "alza la mano destra", "mano_sinistra": "alza la mano sinistra", "felice": "ride", "affetto": "ti manda dei cuori",
    "arrabbiata": "fa la faccia arrabbiata", "assonnata": "si addormenta", "sorpresa": "resta a bocca aperta",
    "triste": "fa la faccia triste", "imbarazzata": "arrossisce", "confusa": "le gira la testa",
    "intera": "si mostra a figura intera", "viso": "mostra il viso da vicino", "mezzo": "si mostra a mezzo busto",
    "contenta": "sorride, serena",
    "risata": "scoppia a ridere",
    "entusiasta": "ha le stelle negli occhi",
    "festosa": "fa festa, con i coriandoli",
    "golosa": "ha l'acquolina in bocca",
    "orgogliosa": "gonfia il petto, fiera",
    "determinata": "è pronta alla sfida",
    "sollevata": "tira un sospiro di sollievo",
    "innamorata": "ha i cuori negli occhi",
    "bacio": "manda un bacio",
    "timida": "diventa rossa e guarda in basso",
    "commossa": "si commuove",
    "supplica": "fa gli occhioni da cucciolo",
    "sognante": "sogna a occhi aperti",
    "furba": "fa la faccia furba",
    "birichina": "fa la linguaccia",
    "gattina": "fa la gattina",
    "curiosa": "drizza le antenne",
    "idea": "ha un'idea",
    "scettica": "alza un sopracciglio",
    "concentrata": "si concentra",
    "musica": "segue il ritmo",
    "furiosa": "va su tutte le furie",
    "offesa": "gonfia le guance e si gira dall'altra parte",
    "annoiata": "si annoia",
    "disgustata": "fa una smorfia di disgusto",
    "delusa": "ci resta male",
    "preoccupata": "si preoccupa",
    "piange": "piange a dirotto",
    "spaventata": "si spaventa e trema",
    "scioccata": "resta di sasso",
    "stordita": "vede le stelle",
    "sbadiglio": "sbadiglia",
    "infreddolita": "trema dal freddo",
    "accaldata": "muore di caldo",
    "conserte": "incrocia le braccia",
    "pensosa": "si porta la mano al mento e ci pensa",
    "fianchi": "si mette le mani sui fianchi",
    "pollice": "ti fa il pollice in su",
    "cuore_mani": "fa un cuore con le mani",
    "guance": "si mette le mani sulle guance",
    "guancia": "appoggia il viso a una mano",
    "presenta": "apre la mano di lato, come chi ti presenta qualcosa",
    "zitta": "si mette un dito sulle labbra",
    "posa": "si mette in posa",
    "batte": "picchietta il piede, impaziente",
    "punte": "si alza in punta di piedi",
    "dondola": "si dondola",
}
# questi li sa fare solo la figura viva (web/avatar_vivo.js)
SOLO_VIVA = {"indica", "vittoria", "esulta", "mano_destra", "mano_sinistra", "felice", "affetto", "arrabbiata", "assonnata", "sorpresa", "triste", "imbarazzata", "confusa",
             "intera", "viso", "mezzo",
             "contenta", "risata", "entusiasta", "festosa", "golosa", "orgogliosa", "determinata", "sollevata", "innamorata",
             "bacio", "timida", "commossa", "supplica", "sognante", "furba", "birichina", "gattina", "curiosa", "idea",
             "scettica", "concentrata", "musica", "furiosa", "offesa", "annoiata", "disgustata", "delusa", "preoccupata",
             "piange", "spaventata", "scioccata", "stordita", "sbadiglio", "infreddolita", "accaldata", "conserte",
             "pensosa", "fianchi", "pollice", "cuore_mani", "guance", "guancia", "presenta", "zitta", "posa", "batte", "punte", "dondola"}
