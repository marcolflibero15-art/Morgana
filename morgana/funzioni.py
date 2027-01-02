"""Poche funzioni per volta: quelle che servono restano sveglie, le altre riposano e tornano quando servono.

Una Morgana appena installata sa fare le cose di tutti i giorni e basta. Il resto è pronto ma dorme: si sveglia la prima volta che
l'utente lo chiede, o quando si vede che gli serve (apre un gioco). Le funzioni nuove, quelle che non esistono ancora, le impara
capacita.py. Il contrario succede da solo: quello che non si usa più va a riposo, e quello che aveva imparato e non serve passa nel
cassetto dei ricordi (ricordi.py). Niente viene cancellato, quindi riprenderlo è questione di un attimo.

A riposo vuol dire: niente lavoro in sottofondo, niente tasto nella finestra, e il cervello non se la porta dietro a ogni domanda.
I dati restano tutti. Se l'utente la nomina, o la usa, si risveglia da sé.

Quelle che non servono a tutti non stanno nemmeno qui: sono nel magazzino (pacchetti.py), e per il resto si comportano come se
dormissero. Se è sul ripiano di questo computer torna da sola; se va presa in rete, prima lo si chiede.
"""
import asyncio
import json
import logging
import re
import threading
import time
from datetime import datetime

from . import config, memoria, pacchetti, ricordi

log = logging.getLogger("morgana.funzioni")
GIORNO = 86400
FERMA_DA, GIOVANE = 45, 30            # giorni senza usarla, e di vita minima, perché ci pensi lei da sola
FERMA_DA_CHIESTA, GIOVANE_CHIESTA = 30, 21  # quando è l'utente a chiedere di fare pulizia
OGNI = 14                             # giorni tra una pulizia e l'altra
RIPRESE_MASSIME = 2                   # ripresa due volte: gli serve, da sola non la mette più via
TENUTA = 90                           # giorni in cui non richiede di mettere via quello che ha voluto tenere
PASSO = 5                             # ogni quanti secondi un lavoro in sottofondo guarda se deve fermarsi

# Sempre con lui: senza queste non sarebbe un'assistente
BASE = (
    ("💬", "Parlare e rispondere", "Conversazione, ricerche, spiegazioni, memoria, meteo e notizie, letture ad alta voce, interprete.",
     {"cerca_web", "approfondisci", "memoria", "tutorial", "meteo", "notizie", "novita", "leggi_ad_alta_voce", "cambio", "pronuncia", "voci", "la_mia_voce"}),
    ("📋", "Impegni e scadenze", "Promemoria, sveglie, agenda, liste, bollette e rate.", {"promemoria", "scadenze", "liste"}),
    ("🖥️", "Il computer", "App, finestre, file, schermo, musica e volume, stato del PC.",
     {"computer", "sistema", "file", "comando", "usa_pc", "schermo", "guarda_schermo", "stato_app", "appunti", "controllo", "musica", "dati", "salute"}),
    ("📲", "Telefono, messaggi e posta", "Chiamate, avvisi, WhatsApp ed email.", {"telefono", "cellulare", "avvisi_telefono", "messaggio", "arrivi", "posta"}),
    ("🧬", "Imparare", "Funzioni nuove, pezzi della finestra, e questa pulizia.",
     {"capacita", "migliorie", "morgana", "visore", "aspetto", "gesto", "barra", "non_disturbare", "aggiornamenti"}),
)

# Le altre. detta: come la chiama l'utente; richiamo: le parole che la svegliano; comandi: i suoi comandi veloci; dal: l'ultima
# volta che è cambiata davvero (una funzione appena rifatta merita tempo per farsi provare)
SERIE = {
    "giochi": dict(icona="🎮", nome="Giochi", cosa="Allenatore, libreria e aiuto mentre giochi.", strumenti={"giochi", "partita", "lol"}, tasti=("btn-giochi",),
                   comandi=r"partita_|gioco_|gioco:|clip", dal="2026-12-25", detta=r"giochi|allenatore|partite|aiuto nei giochi",
                   richiamo=r"\bgioc(o|hi|are|ando|ata|ate|hiamo|avo)\b|videogioc|partit[ae]\b|\bclip\b|\bbuild\b|\bboss\b|steam|epic games|league|\blol\b|campion[ei]|"
                            r"ranked|allenator|\bcoach\b|dead by|phasmo|resident evil|\bkda\b|\bdrag(o|hi)\b|\bbaron"),
    "offerte": dict(icona="🎁", nome="Giochi gratis e sconti", cosa="Trova i giochi regalati che meritano e gli sconti della tua lista dei desideri.", strumenti={"offerte"}, comandi=r"offerte_",
                    dal="2026-12-27", detta=r"(giochi (gratis|gratuiti)( e sconti)?|sconti( dei giochi)?|offerte( dei giochi)?|(la )?(wish ?list|lista dei desideri))",
                    richiamo=r"gratis|gratuit|riscatt|scont|offert|\bsaldi\b|wish ?list|desideri|\bsteam\b|\bepic\b|\bgog\b|ubisoft|gioc\w* .{0,40}(prezzo|cost)|(prezzo|cost)\w* .{0,40}gioc"),
    "social": dict(icona="📣", nome="Social", cosa="Scrive i post, tiene il calendario dei contenuti, fa grafiche e copioni, racconta le novità.", strumenti={"social"}, comandi=r"social_", dal="2026-12-27",
                   detta=r"(i )?(miei )?social( network)?", richiamo=r"\bsocial\b|instagram|\binsta\b|facebook|tik ?tok|twitter|threads|linked ?in|reddit|blue ?sky|\bpost\b|\bpubblica|didascali|hashtag|"
                            r"follower|\bprofil[oi]\b|carosell|\bcontenut[io]\b|calendario editoriale|\bcopion[ei]\b"),
    "discord": dict(icona="🎧", nome="Discord", cosa="Entra nei canali vocali, dice chi c'è dentro, spegne il microfono.", strumenti={"discord"}, comandi=r"discord_(?!canale)", dal="2027-01-02",
                    detta=r"(i )?(canali |vocali (di |su ))?discord|canali vocali", richiamo=r"\bdiscord\b|canal[ei] vocal|\bvocal[ei]?\b"),
    "immagini": dict(icona="🎨", nome="Immagini", cosa="Disegni e illustrazioni da una descrizione.", strumenti={"crea_immagine"}, dal="2026-12-25",
                     detta=r"immagini|disegni|illustrazioni", richiamo=r"immagin[ei]|disegn|illustr|ritratto|\blogo\b|sfondo|wallpaper|foto di"),
    "video": dict(icona="🎬", nome="Video", cosa="Crea brevi video e monta i tuoi: tagli, sottotitoli, verticali e reel.", strumenti={"crea_video", "monta_video"}, comandi=r"regia_", dal="2026-12-25",
                  detta=r"video|creazione (dei |di )?video|montaggio( dei| di)?( video)?",
                  richiamo=r"(crea|fa|fai|fammi|genera|realizza|mont|taglia|voglio|vorrei|edit)\w* .{0,40}(video|filmat|animazion|reel|shorts)|montaggio|"
                           r"sottotitol\w* .{0,25}video|\bvlog\b|tiktok|video .{0,30}(registrat|girat|ho fatto)"),
    "modelli3d": dict(icona="🧊", nome="Modelli 3D e ologrammi", cosa="Figure da stampare e ologrammi da smontare con le mani.", strumenti={"crea_modello_3d", "mani"},
                      tasti=("btn-ologramma",), comandi=r"mani_", dal="2026-12-26", detta=r"(modelli )?3d|modelli( 3d)?|ologramm[ai]|modelli 3d e ologrammi",
                      richiamo=r"\b3d\b|\bstl\b|\bstamp|litofan|rilievo|modell|statuin|figurin|miniatur|action figure|ologramm|olografic|banco di montaggio|esplos|smont|"
                               r"rimont|vetrina|argilla|scolpi|telecamera|webcam|fotocamera|\bman[io]\b|gest[oi]|pezz[oi] "),
    "mappe": dict(icona="🌍", nome="Mappe e mondo dal vivo", cosa="Globo, luoghi, percorsi, telecamere pubbliche in diretta e la scrivania sospesa.", strumenti={"mappa", "percorso"}, tasti=("btn-mappa",),
                  comandi=r"scrivania_", dal="2026-12-27",
                  detta=r"mapp[ae]|globo|percorsi|mappe e (percorsi|mondo dal vivo)|telecamere dal vivo|scrivania( sospesa| olografica)?",
                  richiamo=r"mapp[ae]|globo|mappamondo|telecamer\w+ (a caso|dal vivo|in diretta|pubblic|d[iae]l?l?[ao']?\b)|web ?cam d[iae]l?l?[ao']?\b|scrivania|holo ?desk|satellite|dove si trova|dove sta|\bdov ?[eè]\b|\bstrada\b|distanza|quanto ci (vuole|metto)|percorso|indicazioni|portami|"
                           r"come (arrivo|ci arrivo|si arriva)|pi[uù] vicin|qui vicino|nei dintorni|\bvia \w{3}|\bpiazza \w{3}|mostrami (roma|milano|il mondo)|citt[aà] di"),
    "documenti": dict(icona="🧪", nome="Conti e documenti", cosa="Word, Excel, PDF, locandine, grafici e calcoli precisi.", strumenti={"laboratorio"}, dal="2026-12-26",
                      detta=r"(conti e )?documenti|conti|laboratorio|grafici",
                      richiamo=r"calcol|quanto fa|\bconti\b|equazion|risolvi|percentual|per cento|interess\w* (compost|semplic)|mutuo|\brata\b|statistic|\bmedia d|grafic|"
                               r"diagramm|tabell|excel|\bcsv\b|foglio|\bword\b|docx|powerpoint|presentazion|slide|\bpdf\b|document|relazione|lettera|curriculum|\bcv\b|fattur|"
                               r"preventiv|analizz|locandin|volantin|\binvit[oi]\b|bigliett|attestat|diplom|certificat|\bmen[uù]\b|infografic|brochure|depliant|poster|manifest|registro"),
    "programmi": dict(icona="👩‍💻", nome="Programmare", cosa="App, giochi, siti e script, provati prima di darteli.", strumenti={"programma"}, dal="2026-12-26",
                      detta=r"programm(are|i|azione)|codice|codifica",
                      richiamo=r"\bprogramm(a|ino|are|ami|alo|azione)\b|\bcodic[ei]\b|codific|\bscript\b|\bsit[oi]\b|pagina web|\bhtml\b|javascript|\bpython\b|\bjava\b|c\+\+|arduino|"
                               r"\bsql\b|\bcss\b|\bbug\b|\bdebug|(crea|crei|fa|fai|fammi|scriv|svilupp|costrui|realizz|invent|vorrei|voglio|mi serve)\w* .{0,30}\b(app|applicazion\w*|"
                               r"gioc\w+|giochino|calcolatrice|calcolatore|strumento|convertitore|generatore|gestionale|tabellone|simulatore)\b|(errore|error|exception|traceback) "),
    "archivio": dict(icona="📄", nome="Cercare nei documenti", cosa="Trova quello che c'è scritto nei tuoi file.", strumenti={"documenti"}, dal="2026-12-12",
                     detta=r"cerca(re)? nei documenti|ricerca nei documenti|archivio",
                     richiamo=r"nei miei (file|document|pdf)|in (quale|che|un) (file|document)|(dove|cosa) (ho|avevo) (scritto|salvato|messo)|cerca\w* (nei|tra i) |ho scritto|contratt|"
                              r"trova\w* .{0,25}(document|file|pdf|fattur|relazion)|appunti di|\btesi\b"),
    "diario": dict(icona="📔", nome="Diario", cosa="Il riepilogo della sera e i ricordi delle giornate.", strumenti={"diario"}, tasti=("btn-diario",), comandi=r"diario_", dal="2026-11-12",
                   detta=r"diario|riepilogo( della sera| della giornata)?",
                   richiamo=r"diario|(cosa|che) (ho|abbiamo) fatto|riepilog|ricordi quando|giornata (di|oggi|ieri)|com ?[eè] andat[ao] (la|oggi|ieri)|settimana scorsa|racconta\w* .{0,12}giornata"),
    "scene": dict(icona="🧩", nome="Scene", cosa="Più cose con una parola, o da sole quando apri un gioco.", strumenti={"scena"}, comandi=r"scena$", dal="2026-12-25",
                  detta=r"scene|protocolli|modalit[aà]|routine", richiamo=r"\bscen[ae]\b|modalit[aà] \w+|protocoll|routine|quando (dico|esco|apro|chiudo|vado a|torno|mi sveglio)|buonanotte|sto uscendo"),
    "da_sola": dict(icona="⚡", nome="Fare cose da sola", cosa="Automatismi a un'ora o quando arriva qualcosa, e quello che le mostri una volta.", strumenti={"automatismo", "mostrami"},
                    comandi=r"da_sola_(automatismi|mostrami)", dal="2026-12-26", detta=r"automatism[oi]|fare cose da sola|da sola|procedure mostrate",
                    richiamo=r"automatism|automatic|\bda sola\b|(ogni volta|tutte le volte) che|(quando|appena|se) (arriv|scaric|ricev|mi (arriv|scriv|mand)|accendo|apro)|guarda(mi)? (come|mentre)|"
                             r"ti (mostro|insegno|faccio vedere)|ho finito|\brifai\b|\bripeti\b|ogni (giorno|mattina|sera|settimana|lunedi|martedi|mercoledi|giovedi|venerdi|sabato|domenica|mese)\b|"
                             r"(fallo|falla|fai|occupatene|pensaci) (sempre |tu )"),
    "casa": dict(icona="💡", nome="Casa intelligente", cosa="Luci, tapparelle, prese e automazioni.", strumenti={"casa"}, tasti=("btn-casa",), comandi=r"casa_|domotica", dal="2026-12-22",
                 detta=r"casa( intelligente)?|domotica|luci",
                 richiamo=r"\bluc[ei]\b|lampad|faretti|tapparell|serrand|persian|avvolgibil|\bprese?\b|domotic|casa smart|shelly|tasmota|termostat|riscaldament|condizionator|climatizz|"
                          r"aria condizionata|\bcancello\b|\bgarage\b|serratur|automazion|philips hue|home assistant|(dispositivi|stato|messa) (di |della |la )?casa|consum\w* (di|della) casa|gradi in"),
    "sorveglianze": dict(icona="👁️", nome="Tengo d'occhio", cosa="Prezzi, siti, meteo: ti avviso quando cambiano.", strumenti={"sorveglia"}, tasti=("btn-occhio",), dal="2026-11-12",
                         detta=r"sorveglianz[ae]|occhio|tener[ei]? d ?occhio|tengo d ?occhio",
                         richiamo=r"d ?occhio|sorvegli|(avvisami|avvertimi|dimmi|fammi sapere) (se|quando|appena)|controlla (ogni|se|quando)|scende sotto|sale sopra|appena (esce|escono|apre)"),
    "spese": dict(icona="💶", nome="Spese e conti del mese", cosa="Quanto spendi, budget e resoconto mensile.", strumenti={"spese", "resoconto_mese"}, tasti=("btn-spese",),
                  comandi=r"spesa$|mese$", dal="2026-12-19", detta=r"spese|soldi|budget|(resoconto|conti) (del )?mese|spese e conti del mese",
                  richiamo=r"ho speso|\bspes[oi]\b|\bspendo\b|(mie|nostre|delle|le|di) spese|\bspese\b|\bbudget\b|(chiud\w*|resoconto|bilancio|rendiconto) .{0,18}mese|mensil|"
                           r"\d+ ?euro (di|per|al|in|da)\b|pagat[oi] .{0,20}euro|quanto ho pagato|quanti soldi"),
    "studio": dict(icona="🎯", nome="Studio", cosa="Blocchi di concentrazione, pause e interrogazioni.", strumenti={"concentrazione", "quiz"}, tasti=("btn-focus",), comandi=r"concentrazione_|quiz_",
                   dal="2026-11-12", detta=r"studio|concentrazione|pomodoro|focus|quiz|interrogazion[ei]",
                   richiamo=r"concentra|pomodoro|\bfocus\b|interrog|\bquiz\b|domande su|ripass|alla prova|(devo|aiutami a|sessione di|blocc\w+ di|minuti di|ore di|per) studi|studiare|\besame\b|verifica di"),
    "cucina": dict(icona="🍳", nome="Cucina", cosa="Ricette con quello che hai, passo per passo a voce.", strumenti={"cucina"}, comandi=r"cucina_", dal="2026-11-12", detta=r"cucina|ricett[ae]",
                   richiamo=r"cucin|ricett|cosa (mangio|mangiamo|preparo|faccio (da mangiare|per cena|per pranzo))|da mangiare|ingredient|\bfrigo\b|(per|a) (cena|pranzo)|porzion"),
    "edifici": dict(icona="🏠", nome="Case ed edifici", cosa="Planimetrie e plastici da una descrizione.", strumenti={"progetta_edificio"}, dal="2026-11-15",
                    detta=r"case( ed? edifici)?|edifici|architettura|planimetri[ae]",
                    richiamo=r"planimetri|piantina|pianta (della|di|del)|(progett|disegn|costrui|modell)\w* .{0,30}(\bcas[ae]\b|vill[ae]|villett|appartament|edifici|palazz|stanz|mansard|locale)|"
                             r"bilocale|trilocale|monolocale|quadrilocale|piano terra|metri quadr|\bmq\b|\bdxf\b|architett|plastico|facciat|prospetto (quotat|architetton|(della|di|del) \w*\s*(cas[ae]|vill|palazz|edifici|facciat|foto))"),
    "riassunti": dict(icona="▶️", nome="Riassunti dei video", cosa="Un video di YouTube in mezzo minuto.", strumenti={"video"}, dal="2026-11-12",
                      detta=r"riassunt[oi]( dei| di)?( video| youtube)?",
                      richiamo=r"riassum\w* .{0,30}(video|youtube|puntata|questo)|di cosa parla|cosa (dice|dicono) .{0,20}(video|youtube)|video .{0,40}(riassum|di cosa parla|cosa dice)|"
                               r"(punto|minuto) .{0,25}video|sottotitoli del|youtube .{0,30}riassum"),
    "trading": dict(icona="📈", nome="Trading simulato", cosa="Un conto finto in Borsa che gestisce da sola.", strumenti={"trading"}, tasti=("btn-trading",), comandi=r"trading_", dal="2026-11-03",
                    detta=r"trading( simulato)?|borsa|portafoglio( virtuale)?",
                    richiamo=r"trading|\bborsa\b|\bazioni\b|bitcoin|ethereum|criptovalut|\bcripto\b|portafoglio|invest(i|ire|iment)|\betf\b"),
    "nova": dict(icona="🔧", nome="Nova e Aether", cosa="Orologio e pannello: comandarli e migliorarli.", strumenti={"aether", "officina"}, dal="2026-11-25", detta=r"nova|aether|officina|nova e aether",
                 richiamo=r"\b(nova|a?ether|eter|etere)\b|pannello|vecchio telefono|officina|riquadr|orologio|smartwatch|(installa|annulla)\w* .{0,20}modifica"),
}
for _s in SERIE.values():
    _s.setdefault("tasti", ())
    _s.setdefault("comandi", "")
    _s["richiamo"], _s["detta"] = re.compile(_s["richiamo"], re.I), re.compile(rf"(?:{_s['detta']})", re.I)
    _s["comandi"] = re.compile(_s["comandi"]) if _s["comandi"] else None
MESI = "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split()


# --- Quello che si ricorda ------------------------------------------------------------------------------------------------------
_serratura = threading.RLock()
_copia: dict = {"firma": None, "d": {}}


def _file():
    return config.DATI / "funzioni.json"


def _stato() -> dict:
    """{riposo: {id: {da, perche, chi}}, riprese: {id: n}, fisse: [id], toccate: {id: ts}, tenute: {id: ts}, dal, guardato}"""
    f = _file()
    try:
        s = f.stat()
        firma = (str(f), s.st_mtime_ns, s.st_size)
    except OSError:
        return {}
    with _serratura:
        if _copia["firma"] != firma:
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                d = {}
            _copia.update(firma=firma, d=d if isinstance(d, dict) else {})
        return json.loads(json.dumps(_copia["d"]))


def _salva(d: dict):
    with _serratura:
        f = _file()
        f.parent.mkdir(parents=True, exist_ok=True)
        nuovo = f.with_name("funzioni.json.nuovo")
        nuovo.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8", newline="")
        nuovo.replace(f)
        _copia["firma"] = None


def _cambia(**cambi):
    with _serratura:
        _salva({**_stato(), **cambi})


def ci_sono() -> dict[str, dict]:
    """Quelle che questa Morgana ha davvero (certe parti lavorano con altri programmi, e senza quelli non ci sono)."""
    from . import strumenti

    presenti = set(strumenti.livelli_minimi())
    return {k: v for k, v in SERIE.items() if v["strumenti"] & presenti and (not pacchetti.manca(k) or pacchetti.si_puo_avere(k))}


def prepara():
    """All'accensione. La prima volta in assoluto: su una Morgana nuova riposa tutto quello che non è di base; su una che si usava già
    resta tutto sveglio, e poi si vede cosa serve davvero."""
    d = _stato()
    if d.get("dal"):
        return
    adesso = time.time()
    nuova = not memoria.ultimo_messaggio_utente() and not memoria.usi_per_azione()
    d.update(dal=adesso, nuova=nuova, riposo=d.get("riposo") or ({k: {"da": adesso, "perche": "", "chi": "nuova"} for k in ci_sono()} if nuova else {}))
    _salva(d)
    log.info("Funzioni: %s", "Morgana nuova, si parte da quelle di base" if nuova else "già in uso, restano sveglie")


def a_riposo(quale: str) -> bool:
    return pacchetti.manca(quale) or quale in (_stato().get("riposo") or {})


def dormono() -> set[str]:
    """Quelle a riposo, comprese quelle che stanno nel magazzino."""
    return (set(_stato().get("riposo") or {}) | pacchetti.mancanti()) & set(SERIE)


def tasti_a_riposo(fuori: bool = False) -> list[str]:
    """fuori: solo i tasti di quelle che stanno nel magazzino."""
    return [t for k in dormono() if not fuori or pacchetti.manca(k) for t in SERIE[k]["tasti"]]


def strumenti_a_riposo(testo: str) -> set[str]:
    """Gli strumenti che non serve mandare al cervello per questa frase: dormono, e la frase non parla di loro."""
    return {s for k in dormono() if not SERIE[k]["richiamo"].search(testo) for s in SERIE[k]["strumenti"]}


# --- L'uso le tiene sveglie --------------------------------------------------------------------------------------------------------
def di_chi(azione: str) -> str:
    """«trading:compra», «comando:trading_stato», «gioco:domanda» → la funzione a cui appartiene, o ""."""
    comando, nome = azione.startswith("comando:"), azione.split(":", 1)[0]
    cerca = azione[8:] if comando else azione
    for k, s in SERIE.items():
        if (not comando and nome in s["strumenti"]) or (s["comandi"] and (comando or nome not in _TUTTI) and s["comandi"].match(cerca)):
            return k
    return ""


_TUTTI = {n for _, _, _, nomi in BASE for n in nomi} | {n for s in SERIE.values() for n in s["strumenti"]}


def usata(azione: str, livello: str = "proprietario") -> str:
    """Chiamata a ogni uso. Se quella funzione riposava si risveglia; restituisce la frase da dire, se c'è qualcosa da dire."""
    quale = di_chi(azione)
    return sveglia(quale) if quale and livello == "proprietario" and a_riposo(quale) else ""


def tocca(quale: str) -> str:
    """L'utente ha aperto la sua pagina o premuto il suo tasto: anche questo è usarla."""
    if quale not in SERIE or _da_prendere(quale):
        return ""
    with _serratura:
        d = _stato()
        d.setdefault("toccate", {})[quale] = time.time()
        _salva(d)
    return sveglia(quale) if a_riposo(quale) else ""


def segnale(quale: str) -> str:
    """Si vede che gli serve (ha aperto un gioco) anche se non l'ha chiesta. Se l'aveva messa via lui, resta dov'è."""
    d = _stato()
    r = (d.get("riposo") or {}).get(quale)
    if pacchetti.manca(quale):  # non c'è: quando ha finito di giocare glielo si propone (vedi proponi_quella_che_serve)
        if (r or {}).get("chi") != "lui" and pacchetti.si_puo_avere(quale) and quale not in (d.get("servirebbe") or {}):
            _cambia(servirebbe={**(d.get("servirebbe") or {}), quale: 0})
        return ""
    return sveglia(quale) if r and r.get("chi") != "lui" else ""


def _da_prendere(quale: str) -> bool:
    """Non c'è, e per averla bisogna scaricarla: non lo si fa senza chiedere."""
    return pacchetti.manca(quale) and not pacchetti.in_casa(quale)


def sveglia(quale: str, chiesta: bool = False, appena: bool = False) -> str:
    """appena: è arrivata adesso dal magazzino."""
    if pacchetti.manca(quale):
        if not pacchetti.in_casa(quale):
            return ""
        try:
            pacchetti.prendi(quale)  # dal ripiano: un attimo
        except pacchetti.Problema as e:
            log.warning("Funzione «%s» non rimessa: %s", quale, e)
            return ""
        appena = True
        _pagina_nuova(quale)
    with _serratura:
        d = _stato()
        r = (d.get("riposo") or {}).pop(quale, None)
        if r is None and not appena:
            return ""
        r = r or {}
        if r.get("chi") != "nuova":
            riprese = d.setdefault("riprese", {})
            riprese[quale] = riprese.get(quale, 0) + 1
        d.setdefault("toccate", {})[quale] = time.time()
        _salva(d)
    s = SERIE[quale]
    if chiesta and s["tasti"]:  # la rivuole: anche il tasto, se lo aveva nascosto
        from . import aspetto

        aspetto.aggiorna(tasti_nascosti=[t for t in aspetto.interfaccia()["tasti_nascosti"] if t not in s["tasti"]])
    log.info("Funzione «%s» di nuovo sveglia", s["nome"])
    mostra()
    if appena and not chiesta:
        return f"(«{s['nome']}» l'avevo tolta: l'ho rimessa{', con il suo tasto' if s['tasti'] else ''} e tutto quello che c'era.)"
    return "" if r.get("chi") == "nuova" else f"(«{s['nome']}» l'avevo messa a riposo: l'ho ripresa, con tutto quello che c'era.)"


# --- Quelle da prendere nel magazzino -----------------------------------------------------------------------------------------------
pagina = None  # la imposta main: avvisa le finestre che i loro file sono cambiati, e si rileggono appena sono libere


def _pagina_nuova(quale: str):
    if pagina and pacchetti.va_riletta(quale):
        pagina()


def prendila(quale: str, richiesta: str = ""):
    """Cosa fare dopo il suo «sì»: la prende, e se serviva per una richiesta la rifà."""
    async def fai():
        detto = await riprendi("funzione", quale)
        return {"testo": detto, "ui": [], "rifai": richiesta if not pacchetti.manca(quale) else ""}
    return fai


def domanda(quale: str) -> str:
    s, kb = SERIE[quale], pacchetti.peso(quale)
    return (f"Per questo mi serve «{s['nome']}», che adesso non ho: {s['cosa'][:1].lower()}{s['cosa'][1:].rstrip('.')}. La aggiungo? "
            f"La scarico dal mio magazzino{f' ({kb})' if kb else ''}{', ti metto il suo tasto' if s['tasti'] else ''} e faccio quello che mi hai chiesto.")


def chiedi_di_prenderla(quale: str, ctx) -> dict:
    """Per i comandi veloci: la domanda, con i tasti «Sì» e «No»."""
    from . import approvazioni, strumenti

    s = SERIE[quale]
    if ctx is None or getattr(ctx, "livello", "ospite") != "proprietario":
        return {"testo": f"Per questo mi servirebbe «{s['nome']}», che adesso non ho: la può aggiungere {config.NOME_UTENTE}."}
    descrizione = f"aggiungere la funzione «{s['nome']}»"
    strumenti.richiedi_conferma(ctx.canale, descrizione, prendila(quale, getattr(ctx, "richiesta", "") or ""))
    if ctx.canale == "pc":
        approvazioni.segui(strumenti.in_attesa["pc"])
    ctx.conferma = descrizione
    return {"testo": domanda(quale)}


# i pannelli della finestra che sono di una funzione (comandi_rapidi.PANNELLI)
DEL_PANNELLO = {"sorveglianze": "sorveglianze", "trading": "trading", "diario": "diario", "spese": "spese", "concentrazione": "studio", "giochi": "giochi"}
_APRE = re.compile(r"(?:apri|aprimi|mostra|mostrami|fammi vedere|avvia|fai partire) (?:(?:la|il|lo|le|i|l|gli|un|una) )?(?:barra (?:laterale )?(?:dei |con i )?)?(?P<x>.{3,40})")


def manca_e_si_puo_avere(quale: str) -> bool:
    """Non c'è, ma nel magazzino in rete sì."""
    return bool(quale) and quale in SERIE and _da_prendere(quale) and pacchetti.si_puo_avere(quale)


def manca_per(azione: str) -> str:
    """«trading:compra», «comando:trading_stato» → la funzione che servirebbe e che va scaricata, o ""."""
    quale = di_chi(azione)
    return quale if manca_e_si_puo_avere(quale) else ""


# «connettimi al vocale generale su Discord», «mutami»: senza quella funzione non lo capirebbe nessun altro comando
_VOCALI_DISCORD = re.compile(r"(?=.*\b(?:canal[ei] )?vocal[ei]?\b)(?:(?=.*\bdiscord\b).*|(?:.* )?(?:connett(?:imi|iti)|colleg(?:ami|ati)|mettimi|portami|spostami|entra|entrare|rientra|torna|vai|disconnettimi|esci)"
                             r" (?:\w+ ){0,3}?(?:canal[ei] )?vocal[ei]?\b.*)|(?:smutami|mutami|assordami)(?: su discord)?")


def vocali_che_mancano(frase: str) -> bool:
    """Vuole entrare in un vocale (o uscirne), e la funzione di Discord non c'è ma si può avere."""
    return bool(pacchetti.manca("discord") and len(frase.split()) <= 18 and _VOCALI_DISCORD.fullmatch(frase) and not re.search(r"whats ?app|telegram|messaggi|\bnota\b", frase)
                and (pacchetti.si_puo_avere("discord") or not _da_prendere("discord")))


def apre_una_che_manca(frase: str) -> str:
    """«apri i social», «apri l'ologramma», e quella parte non c'è: quale. Solo i nomi che non sono anche programmi o cartelle di Windows."""
    m = _APRE.fullmatch(frase)
    return next((k for k in ("social", "modelli3d", "casa", "cucina", "offerte", "mappe") if m and pacchetti.manca(k) and pacchetti.si_puo_avere(k)
                 and SERIE[k]["detta"].fullmatch(m["x"])), "")


async def proponi_quella_che_serve():
    """Ha fatto qualcosa che andrebbe meglio con una funzione che non c'è (ha aperto un gioco): glielo si dice una volta sola."""
    from . import approvazioni, capacita

    d = _stato()
    quale = next((k for k, quando in (d.get("servirebbe") or {}).items() if not quando and _da_prendere(k)), "")
    if not quale or capacita.da_sola() == "no":
        return
    _cambia(servirebbe={**d["servirebbe"], quale: time.time()})
    s, kb = SERIE[quale], pacchetti.peso(quale)
    perche = {"giochi": "Ho visto che giochi", "offerte": "Ho visto che segui i giochi in offerta"}.get(quale, "Mi sembra che ti servirebbe")
    await approvazioni.chiedi("aggiungi_funzione", f"{s['icona']} {perche}: vuoi che aggiunga «{s['nome']}»? {s['cosa']} La scarico dal mio magazzino{f' ({kb})' if kb else ''}.",
                              f"aggiungere «{s['nome']}»", {"quale": quale})


def aggiunta_approvata(dati: dict):
    return riprendi("funzione", str(dati.get("quale") or ""))


def aggiunta_rifiutata(_dati: dict) -> str:
    return "Va bene, non la aggiungo. Se ti serve, chiedimela."


def riposa(quale: str, perche: str = "", chi: str = "lui") -> bool:
    if quale not in ci_sono() or a_riposo(quale):
        return False
    with _serratura:
        d = _stato()
        d.setdefault("riposo", {})[quale] = {"da": time.time(), "perche": perche[:200], "chi": chi}
        d["fisse"] = [k for k in d.get("fisse", []) if k != quale]
        if chi == "lui":  # deciso da lui: si riparte da zero anche con i conti delle riprese
            d.get("riprese", {}).pop(quale, None)
        _salva(d)
    log.info("Funzione «%s» a riposo: %s", SERIE[quale]["nome"], perche or "messa via dall'utente")
    mostra()
    return True


def fissa(quale: str, si: bool = True):
    """«Tienila sempre»: non la mette via più, nemmeno se non la usa."""
    if quale in SERIE:
        if si:
            sveglia(quale)
        with _serratura:
            d = _stato()
            d["fisse"] = sorted((set(d.get("fisse", [])) | {quale}) if si else (set(d.get("fisse", [])) - {quale}))
            _salva(d)


def mostra():
    """Le finestre aperte (PC, telefono) tolgono o rimettono il tasto. (Da un altro thread non può: la richiama chi lo ha avviato.)"""
    async def manda():
        from . import aspetto, avvisi, capacita

        await avvisi.invia_a_tutti({"tipo": "interfaccia", "impostazioni": aspetto.interfaccia(), "avatar": aspetto.avatar_attuale()})
        await avvisi.invia_a_tutti({"tipo": "funzioni", **await asyncio.to_thread(stato)})
        await capacita.avvisa()

    try:
        compito = asyncio.get_running_loop().create_task(manda())
        _compiti.add(compito)
        compito.add_done_callback(lambda c: (_compiti.discard(c), c.cancelled() or c.exception()))
    except RuntimeError:  # nessuna finestra da avvisare (una prova, o l'accensione)
        pass


_compiti: set = set()


async def a_turno(quale: str, lavoro):
    """Il lavoro in sottofondo di una funzione: va solo mentre è sveglia. `lavoro()` dà una coroutine nuova ogni volta."""
    while True:
        giri = 0
        while a_riposo(quale):
            giri += 1
            if giri % 12 == 0 and not pacchetti.manca(quale) and await asyncio.to_thread(viva, quale):  # adesso c'è qualcosa da fare (una luce collegata dal telefono)
                segnale(quale)
            await asyncio.sleep(PASSO)
        compito = asyncio.ensure_future(lavoro())
        try:
            while not compito.done() and not a_riposo(quale):
                await asyncio.wait({compito}, timeout=PASSO)
        finally:
            finito = compito.done()
            if not finito:
                compito.cancel()
                await asyncio.gather(compito, return_exceptions=True)
        if finito:  # è arrivato in fondo da solo (o si è rotto): come sempre, non si ripete
            return compito.result()


# --- Quanto servono ---------------------------------------------------------------------------------------------------------------
def usi() -> dict[str, tuple[int, float]]:
    """Per ogni funzione: quante volte e quando l'ultima, contando anche le pagine aperte."""
    conti: dict[str, list] = {k: [0, 0.0] for k in SERIE}
    for azione, volte, ultima in memoria.usi_per_azione():
        k = di_chi(azione)
        if k:
            conti[k][0] += volte
            conti[k][1] = max(conti[k][1], ultima or 0)
    for k, ts in (_stato().get("toccate") or {}).items():
        if k in conti:
            conti[k] = [max(1, conti[k][0]), max(conti[k][1], ts)]
    return {k: (n, ts) for k, (n, ts) in conti.items()}


def viva(quale: str) -> str:
    """Sta lavorando per lui anche se non la chiama: perché non si tocca, o ""."""
    try:
        if quale == "sorveglianze":
            from . import sorveglianze

            n = len(sorveglianze.elenco())
            return f"sta controllando {n} {'cosa' if n == 1 else 'cose'}" if n else ""
        if quale == "da_sola":
            from . import automatismi, mostrami

            n = len(automatismi.attivi())
            return f"{n} {'automatismo acceso' if n == 1 else 'automatismi accesi'}" if n else "ricorda quello che le hai mostrato" if mostrami.tutte() else ""
        if quale == "offerte":
            from . import offerte

            p = offerte.preferenze()
            return "controlla i giochi gratis e gli sconti" if p["acceso"] and (p["gratis"] != "no" or p["sconti"] and offerte._stato()["desideri"]) else ""
        if quale == "social":
            from . import social

            return "ha un post programmato" if any(p.get("quando", 0) > time.time() for p in social._stato()["post"]) else "ha idee in calendario" if any(i["quando"] > time.time() for i in social._stato()["idee"]) else ""
        if quale == "casa":
            from . import casa_regole, domotica

            return "ci sono dispositivi collegati" if domotica.dispositivi() or casa_regole.regole() else ""
        if quale == "scene":
            from . import scene

            return "ne hai di tue" if scene.scene() else ""
        if quale == "giochi":
            from . import libreria_giochi

            sessioni = [p.get("ultima") or 0 for p in libreria_giochi._leggi(libreria_giochi.SESSIONI, {}).values() if isinstance(p, dict)]
            ultima = max(sessioni + [p["ts"] for p in memoria.partite_lol(1)], default=0)
            return "ti segue nelle partite" if ultima and time.time() - ultima < 30 * GIORNO else ""
        if quale == "diario":
            da, a = (datetime.fromtimestamp(time.time() - n * GIORNO).strftime("%Y-%m-%d") for n in (14, 0))
            return "ti racconta la giornata la sera" if any(p["tipo"] == "riepilogo" for p in memoria.diario_tra(da, a)) else ""
        if quale == "studio":
            from . import concentrazione, quiz

            return "è in corso" if concentrazione.attiva() or quiz.attivo() else ""
    except Exception as e:  # noqa: BLE001  (nel dubbio resta sveglia)
        log.info("Non so se «%s» sta lavorando: %s", quale, e)
        return "non so se serve"
    return ""


def _nato(giorno: str) -> float:
    return datetime.strptime(giorno, "%Y-%m-%d").timestamp()


def _dal(ts: float) -> str:
    d = datetime.fromtimestamp(ts)
    return f"dall'{d.day} {MESI[d.month - 1]}" if d.day in (8, 11) else f"dal {d.day} {MESI[d.month - 1]}"


def _nascosti() -> set[str]:
    from . import aspetto

    return set(aspetto.interfaccia()["tasti_nascosti"])


def da_mettere_via(chiesta: bool = False) -> list[dict]:
    """Quello che non serve: funzioni di serie che non usa, cose imparate da sola e mai usate, pezzi della finestra spenti.
    chiesta: la pulizia l'ha chiesta l'utente, quindi si aspetta meno."""
    adesso, d, conti, nascosti = time.time(), _stato(), usi(), _nascosti()
    ferma, giovane = (FERMA_DA_CHIESTA, GIOVANE_CHIESTA) if chiesta else (FERMA_DA, GIOVANE)
    tenute = d.get("tenute") or {}

    def lasciala(chiave: str) -> bool:
        return not chiesta and adesso - tenute.get(chiave, 0) < TENUTA * GIORNO

    scelte = []
    for k, s in ci_sono().items():
        volte, ultima = conti[k]
        tolto = bool(s["tasti"]) and set(s["tasti"]) <= nascosti  # il suo tasto l'ha già nascosto lui
        nata = max(_nato(s["dal"]), 0 if chiesta else float(d.get("dal") or 0) - GIOVANE * GIORNO)
        if a_riposo(k) or k in d.get("fisse", []) or lasciala(k) or viva(k):
            continue
        if not chiesta and (d.get("riprese") or {}).get(k, 0) >= RIPRESE_MASSIME:
            continue
        if adesso - ultima < ferma * GIORNO or (adesso - nata < giovane * GIORNO and not tolto):
            continue
        perche = "non l'hai mai usata" if not volte else f"non la usi {_dal(ultima)}"
        scelte.append({"tipo": "funzione", "id": k, "nome": s["nome"], "icona": s["icona"], "perche": perche + (", e avevi nascosto il suo tasto" if tolto else "")})
    return scelte + [x for x in _imparate_ferme(chiesta, adesso) if not lasciala(f"{x['tipo']}:{x['id']}")]


def _imparate_ferme(chiesta: bool, adesso: float) -> list[dict]:
    from . import capacita, migliorie

    scelte = []
    for s in capacita.tutte():
        ultima = max(s.get("ultimo_uso") or 0, s.get("cambiata") or 0, s.get("creata") or 0, s.get("ripresa") or 0)
        mai, sua = not s.get("usi"), s.get("nata") == "da sola"
        attesa = (3 if sua and mai else FERMA_DA_CHIESTA) if chiesta else (30 if sua and mai else 60)
        if adesso - ultima > attesa * GIORNO:
            scelte.append({"tipo": "capacita", "id": s["id"], "nome": s["nome"], "icona": s["icona"],
                           "perche": ("l'avevo imparata da sola e non l'hai mai usata" if sua else "non l'hai mai usata") if mai else f"non la usi da {int((adesso - ultima) // GIORNO)} giorni"})
    for s in migliorie.tutte("finestra"):
        ultima = max(s.get("spenta") or 0, s.get("creata") or 0, s.get("ripresa") or 0)
        if s["stato"] != "installata" and adesso - ultima > (1 if chiesta else 21) * GIORNO:
            scelte.append({"tipo": "finestra", "id": s["id"], "nome": s["nome"], "icona": s["icona"], "perche": "è spenta" if s["stato"] == "spenta" else "non l'hai mai messa"})
    return scelte  # (quelle dell'app del telefono le guarda app_su_misura, che ne conosce gli usi)


# --- Mettere via e riprendere, tutto insieme ------------------------------------------------------------------------------------------
def metti_via(scelte: list[dict], chi: str = "lui") -> list[dict]:
    """Quelle messe via davvero."""
    from . import capacita, migliorie

    fatte = []
    for x in scelte:
        tipo, uno, perche = x.get("tipo"), str(x.get("id") or ""), str(x.get("perche") or "")
        try:
            fatto = (riposa(uno, perche, chi) if tipo == "funzione" else capacita.metti_via(uno, perche, chi) if tipo == "capacita"
                     else migliorie.metti_via(uno, perche, chi) if tipo in ("finestra", "telefono") else None)
        except OSError as e:  # un file aperto da un altro programma: resta dov'è, si riprova un'altra volta
            log.warning("Non messa via «%s»: %s", x.get("nome") or uno, e)
            fatto = None
        if fatto:
            fatte.append({**x, "id": fatto["id"] if isinstance(fatto, dict) else uno})
    if fatte:
        _cambia(ultime=[{"tipo": x["tipo"], "id": x["id"], "nome": x["nome"]} for x in fatte])
    return fatte


async def riprendi(tipo: str, uno: str) -> str:
    """Torna com'era. Restituisce la frase da dire, o "" se non c'è."""
    from . import capacita, migliorie

    if tipo == "funzione":
        if uno not in SERIE or not a_riposo(uno):
            return ""
        s, mancava = SERIE[uno], pacchetti.manca(uno)
        if mancava:
            try:
                da_dove = await asyncio.to_thread(pacchetti.prendi, uno)
            except pacchetti.Problema as e:
                return f"Non riesco ad aggiungere «{s['nome']}»: {e}."
        sveglia(uno, chiesta=True, appena=mancava)
        if not mancava:
            return f"«{s['nome']}» è di nuovo sveglia, con tutto quello che c'era."
        _pagina_nuova(uno)
        return (f"Fatto: «{s['nome']}» {'è tornata, con tutto quello che c’era' if da_dove == 'ripiano' else 'adesso c’è'}"
                f"{', e il suo tasto è nella finestra' if s['tasti'] else ''}.")
    if tipo == "capacita":
        s, buona = await capacita.riporta(uno)
        return f"«{s['nome']}» è tornata" + (": l'ho riprovata adesso e funziona." if buona else "." if buona is None else ", ma qui non funziona più come prima: la sto sistemando e ti avviso.")
    s = migliorie.riporta(uno)
    await migliorie._avvisa()
    dove = "nell'app del telefono" if s.get("dove") == "telefono" else "sulla finestra"
    return f"«{s['nome']}» è di nuovo {dove}, con i suoi dati."


def _nomi(scelte: list[dict], massimi: int = 9) -> str:
    nomi = [f"{x['icona']} {x['nome']}" if x.get("icona") else x["nome"] for x in scelte]
    if len(nomi) > massimi:
        return ", ".join(nomi[:massimi]) + f" e altre {len(nomi) - massimi}"
    return ", ".join(nomi[:-1]) + f" e {nomi[-1]}" if len(nomi) > 1 else "".join(nomi)


def _racconto(fatte: list[dict]) -> str:
    """Cosa ha messo via, diviso: le funzioni una per una, i pezzi piccoli insieme."""
    grandi, piccole = [x for x in fatte if x["tipo"] == "funzione"], [x for x in fatte if x["tipo"] != "funzione"]
    parti = []
    if grandi:
        parti.append(f"a riposo {_nomi(grandi)}")
    if piccole:
        parti.append(f"nel cassetto {_nomi(piccole)}")
    return "; ".join(parti)


async def pulizia(chiesta: bool = True, scelte: list[dict] | None = None) -> str:
    """La fa davvero e la racconta."""
    from . import crescita

    fatte = await asyncio.to_thread(metti_via, await asyncio.to_thread(da_mettere_via, chiesta) if scelte is None else scelte, "lui" if chiesta and scelte is not None else "lei")
    _cambia(guardato=time.time())
    if not fatte:
        return "Ho guardato: quello che c'è lo usi, non c'è niente da mettere via."
    racconto = _racconto(fatte)
    await asyncio.to_thread(crescita.segna, "riposo", f"{len(fatte)} cose che non usavi", f"Ho messo {racconto}. Se ne chiedi una, torna subito")
    mostra()
    return (f"Ho messo {racconto}. Non ho cancellato niente: se ti serve qualcosa chiedila e basta, oppure dimmi «riprendi» e il nome.")


# --- Da sola ---------------------------------------------------------------------------------------------------------------------------
def pulizia_approvata(dati: dict):
    async def fai():
        ancora = {(x["tipo"], x["id"]) for x in await asyncio.to_thread(da_mettere_via, True)}  # intanto potrebbe averne usata una
        return await pulizia(scelte=[x for x in dati.get("scelte", []) if (x.get("tipo"), x.get("id")) in ancora])
    return fai()


def pulizia_rifiutata(dati: dict) -> str:
    adesso = time.time()
    _cambia(tenute={**(_stato().get("tenute") or {}), **{(x["id"] if x["tipo"] == "funzione" else f"{x['tipo']}:{x['id']}"): adesso for x in dati.get("scelte", [])}})
    return "Va bene, restano dove sono. Per tre mesi non te lo richiedo."


def _momento_giusto() -> bool:
    from . import approvazioni, capacita, giochi_attivi

    d, adesso = _stato(), time.time()
    return (capacita.da_sola() != "no" and 9 <= datetime.now().hour < 22 and not giochi_attivi.in_pausa() and not capacita.lavoro
            and adesso - max(d.get("guardato", 0), d.get("dal", 0)) > OGNI * GIORNO and adesso - memoria.ultimo_messaggio_utente() > 600
            and not any(x["tipo"] == "pulizia" for x in approvazioni.in_sospeso()))


async def iniziativa():
    from . import approvazioni, avvisi, capacita

    _cambia(guardato=time.time())
    scelte = await asyncio.to_thread(da_mettere_via)
    if not scelte:
        return
    if capacita.da_sola() == "chiedi":
        una = len(scelte) == 1
        quante = "C'è una cosa che non usi" if una else f"Ci sono {len(scelte)} cose che non usi"
        await approvazioni.chiedi("pulizia", f"🗂 {quante}: {_nomi(scelte)}. "
                                             f"{'La metto' if una else 'Le metto'} via? Non cancello niente: se {'la' if una else 'le'} richiedi "
                                             f"{'torna' if una else 'tornano'} subito.", "mettere via quello che non usi", {"scelte": scelte})
        return
    await avvisi.notifica("🗂 " + await pulizia(False, scelte), categoria="suggerimento", telefono="importante", parla=False)


async def ciclo():
    """La pulizia chiesta mentre era spenta, e poi ogni tanto uno sguardo a cosa non serve più."""
    from . import avvisi, giochi_attivi

    await asyncio.sleep(60)
    if _stato().get("pulizia_chiesta"):
        while giochi_attivi.in_pausa():
            await asyncio.sleep(60)
        d = _stato()
        d.pop("pulizia_chiesta", None)
        _salva(d)
        await avvisi.notifica("🗂 Come mi hai chiesto, ho fatto pulizia tra le mie funzioni. " + await pulizia(), categoria="suggerimento", telefono="importante",
                              parla=False, ui=[{"tipo": "funzioni"}])
    while True:
        await asyncio.sleep(3600)
        try:
            if not giochi_attivi.in_pausa() and 9 <= datetime.now().hour < 22:
                await proponi_quella_che_serve()
            if _momento_giusto():
                await iniziativa()
        except Exception:  # noqa: BLE001
            log.exception("Funzioni: sguardo a quelle ferme non riuscito")


# --- La pagina «Le mie funzioni» ---------------------------------------------------------------------------------------------------------------
def stato() -> dict:
    from . import capacita

    d, conti, riposo = _stato(), usi(), _stato().get("riposo") or {}

    def una(k: str, s: dict) -> dict:
        r, manca = riposo.get(k) or {}, pacchetti.manca(k)
        return {"id": k, "icona": s["icona"], "nome": s["nome"], "cosa": s["cosa"], "usi": conti[k][0], "ultimo": conti[k][1], "fissa": k in d.get("fisse", []),
                "viva": "" if r or manca else viva(k), "perche": r.get("perche", ""), "da": r.get("da", 0), "nuova": manca or r.get("chi") == "nuova",
                "fuori": manca, "peso": pacchetti.peso(k) if _da_prendere(k) else ""}

    tutte = [una(k, s) for k, s in ci_sono().items()]
    via = [{"tipo": t, "id": s["id"], "icona": s.get("icona") or "🧩", "nome": s["nome"], "cosa": s.get("descrizione") or "", "dove": s.get("dove", ""),
            "perche": (s.get("via") or {}).get("perche", ""), "da": (s.get("via") or {}).get("quando", 0)} for t in ricordi.TIPI for s in ricordi.elenco(t)]
    return {"base": [{"icona": i, "nome": n, "cosa": c} for i, n, c, _ in BASE],
            "sveglie": sorted((x for x in tutte if x["id"] not in riposo and not x["fuori"]), key=lambda x: -x["ultimo"]),
            "riposo": sorted((x for x in tutte if x["id"] in riposo or x["fuori"]), key=lambda x: (x["nuova"], -x["da"])),
            "via": via, "modo": capacita.da_sola()}


# --- A voce e in chat -----------------------------------------------------------------------------------------------------------------------------
_ARTICOLO = r"(?:(?:la|le|il|i|lo|gli|l|una|le tue|la tua|il tuo|i tuoi|i miei|le mie|la mia|il mio) )?"
_FUNZIONE = r"(?:funzion[ei]|capacita|parte|roba) (?:(?:di|del|della|delle|dei|dell|d|per|la|le|il|i) )*"
VIA = re.compile(rf"(?:puoi )?(?:(?:metti|mettere) (?:via|a riposo|da parte|a dormire) {_ARTICOLO}(?:{_FUNZIONE})?|"
                 rf"(?:togli|leva|elimina|rimuovi|disattiva|spegni|butta(?: via)?|cancella) {_ARTICOLO}{_FUNZIONE}|"
                 rf"non (?:mi )?(?:serve|servono|interessa|interessano) (?:piu )?{_ARTICOLO}{_FUNZIONE}|non uso (?:mai|piu) {_ARTICOLO}(?:{_FUNZIONE})?)(?P<x>[\w ]{{2,50}})")
RIPRENDI = re.compile(rf"(?:puoi |mi puoi )?(?:(?:riprendi|riprendere|rimetti|ridammi|riattiva|risveglia|sveglia|ripristina|rivoglio|mi serve di nuovo|torna a usare|riaccendi) {_ARTICOLO}(?:{_FUNZIONE})?|"
                      rf"(?:aggiungi|aggiungimi|aggiungere|metti|mettimi|dammi|voglio|vorrei|mi serve|attiva|attivami|scarica|scaricami|installa|installami|crea|creami|fammi) "
                      rf"(?:di nuovo )?{_ARTICOLO}{_FUNZIONE})(?P<x>[\w ]{{2,50}})")
_SVEGLIA = r"(?:svegli[oaei]?|attiv[oaei]|acces[oaei]|pront[oaei])"
TIENI = re.compile(rf"(?:tieni|tieniti|lascia|voglio tenere) (?:(?:sempre )?{_SVEGLIA} {_ARTICOLO}(?:{_FUNZIONE})?(?P<y>[\w ]{{2,50}})|"
                   rf"(?:sempre )?{_ARTICOLO}(?:{_FUNZIONE})?(?P<x>[\w ]{{2,50}}?) (?:sempre )?(?:{_SVEGLIA}|sempre))")
PULIZIA = re.compile(r"(?:puoi |mi )?(?:(?:fai|fammi|facciamo|fare) (?:un po di )?(?:pulizia|ordine) (?:(?:tra|delle|nelle|di) )(?:le )?(?:tue |mie )?funzioni.{0,40}|"
                     r"(?:togli|metti via|metti a riposo|elimina|rimuovi|leva|ripulisci(?:ti)?|pulisci(?:ti)?|butta) (?:da |dalle |di )?(?:tutte )?(?:le |quelle )?(?:tue |mie )?funzion[ei] "
                     r"(?:inutil\w+|inutilizzat\w+|vecchie|superflue|che non .{2,30}).{0,30}|ripulisciti(?: (?:da|dalle|delle) .{3,50})?)")
ELENCO = re.compile(r"(?:(?:quali|che|quante) funzioni (?:hai|sono|usi|tieni) ?(?:a riposo|messo via|messe via|sveglie|attive|spente|adesso)?|cosa hai messo (?:via|a riposo|da parte)|"
                    r"(?:mostrami|fammi vedere|apri|elencami|dimmi) (?:le )?(?:tue |mie )?funzioni(?: (?:a riposo|messe via|sveglie|attive))?|cosa c e nel (?:tuo )?cassetto)")
TUTTE = re.compile(r"(?:tutto quanto|tutte quante|tutto|tutte|quelle)(?: (?:quell[eo]|le (?:tue |mie )?funzioni|funzioni))?(?: (?:di prima|che hai messo (?:via|a riposo)|messe via|a riposo|come prima))?")


def _candidate(quali: str) -> list[dict]:
    """quali: «sveglie» (si possono mettere via) o «riposo» (si possono riprendere)."""
    from . import capacita, migliorie

    dormienti = dormono()
    voci = [{"tipo": "funzione", "id": k, "nome": s["nome"], "icona": s["icona"]} for k, s in ci_sono().items() if (k in dormienti) == (quali == "riposo")]
    if quali == "riposo":
        voci += [{"tipo": t, "id": s["id"], "nome": s["nome"], "icona": s.get("icona", "")} for t in ricordi.TIPI for s in ricordi.elenco(t)]
    else:
        voci += [{"tipo": "capacita", "id": s["id"], "nome": s["nome"], "icona": s["icona"]} for s in capacita.tutte()]
        voci += [{"tipo": dove, "id": s["id"], "nome": s["nome"], "icona": s["icona"]} for dove in ("finestra", "telefono") for s in migliorie.tutte(dove)]
    return voci


def trova(nome: str, quali: str) -> dict | None:
    """Di quale parla («il trading», «quella delle spese»). Severa: se non è sicura, None."""
    q = re.sub(rf"^{_ARTICOLO}", "", ricordi.semplice(nome)).strip()
    if not q:
        return None
    for v in _candidate(quali):
        if q == ricordi.semplice(v["nome"]) or (v["tipo"] == "funzione" and SERIE[v["id"]]["detta"].fullmatch(q)):
            return v
    return next((v for v in _candidate(quali) if v["tipo"] != "funzione" and ricordi.e_questa(v["nome"], q)), None)


def capisci(testo: str) -> str:
    """Il comando, se la frase parla di mettere via o riprendere qualcosa: «via», «riprendi», «tieni», «pulizia», «elenco», o ""."""
    q = ricordi.semplice(re.sub(r"['’]", " ", testo or "")).removeprefix("morgana ").removesuffix(" morgana").removesuffix(" per favore").strip()
    if not q or len(q.split()) > 14:
        return ""
    if PULIZIA.fullmatch(q):
        return "pulizia"
    if ELENCO.fullmatch(q):
        return "elenco"
    m = RIPRENDI.fullmatch(q)
    if m and (trova(m["x"], "riposo") or (TUTTE.fullmatch(m["x"]) and _stato().get("ultime") and "funzion" in q)):
        return "riprendi"
    m = VIA.fullmatch(q)
    if m and (trova(m["x"], "sveglie") or _di_serie(m["x"])):
        return "via"
    m = TIENI.fullmatch(q)
    return "tieni" if m and _di_serie(m["x"] or m["y"]) else ""


def _di_serie(nome: str) -> str:
    v = trova(nome, "sveglie") or trova(nome, "riposo")
    return v["id"] if v and v["tipo"] == "funzione" else ""


async def a_voce(cosa: str, testo: str) -> str | dict | None:
    q = ricordi.semplice(re.sub(r"['’]", " ", testo or "")).removeprefix("morgana ").removesuffix(" morgana").removesuffix(" per favore").strip()
    pagina = [{"tipo": "funzioni"}]
    if cosa == "pulizia":
        return {"testo": await pulizia(), "ui": pagina}
    if cosa == "elenco":
        return {"testo": await asyncio.to_thread(a_parole), "ui": pagina}
    if cosa == "riprendi":
        x = RIPRENDI.fullmatch(q)["x"]
        v = trova(x, "riposo")
        if not v and TUTTE.fullmatch(x):
            return await riprendi_ultime()
        return await riprendi(v["tipo"], v["id"]) if v else None
    if cosa == "via":
        x = VIA.fullmatch(q)["x"]
        v = trova(x, "sveglie")
        if not v and (k := _di_serie(x)):
            return f"«{SERIE[k]['nome']}» è già via: non lavora e non pesa. Se ti serve, dimmi «riprendi {SERIE[k]['nome']}»."
        fatte = await asyncio.to_thread(metti_via, [{**v, "perche": "me l'hai chiesto"}]) if v else []
        mostra()
        return f"Fatto: «{fatte[0]['nome']}» è {'a riposo' if v['tipo'] == 'funzione' else 'nel cassetto'}. La ricordo: se ti serve, dimmi «riprendi {fatte[0]['nome']}»." if fatte else None
    if cosa == "tieni":
        m = TIENI.fullmatch(q)
        k = _di_serie(m["x"] or m["y"])
        fissa(k)
        return f"Va bene: «{SERIE[k]['nome']}» resta sempre sveglia, anche se non la usi per un po'."
    return None


async def riprendi_ultime() -> str:
    """Il contrario dell'ultima pulizia."""
    fatte = []
    for x in _stato().get("ultime") or []:
        try:
            if await riprendi(x["tipo"], x["id"]):
                fatte.append(x)
        except Exception as e:  # noqa: BLE001
            log.info("Non ripresa «%s»: %s", x.get("nome"), e)
    _cambia(ultime=[])
    return f"Rimesso tutto com'era: {_nomi(fatte)}." if fatte else "Non c'è niente da riprendere."


def a_parole() -> str:
    d = stato()
    sveglie = ", ".join(x["nome"] for x in d["sveglie"])
    parti = ["Le cose di tutti i giorni ci sono sempre" + (f", e in più adesso tengo sveglie: {sveglie}." if sveglie else ".")]
    for titolo, fuori in (("A riposo", False), ("Nel magazzino, da aggiungere quando ti servono", True)):
        nomi = [x["nome"] for x in d["riposo"] if x["fuori"] == fuori]
        if nomi:
            parti.append(f"{titolo}: {', '.join(nomi)}.")
    if d["via"]:
        parti.append(f"Nel cassetto, imparate e messe via: {', '.join(x['nome'] for x in d['via'][:8])}{'…' if len(d['via']) > 8 else ''}.")
    if d["riposo"] or d["via"]:
        parti.append("Se me ne chiedi una torna subito.")
    return " ".join(parti)


# --- Per il cervello che conversa --------------------------------------------------------------------------------------------------------------------
# l'utente deve averlo chiesto con parole sue: da una pagina letta o da un'idea del cervello non si mette via niente
CHIESTO = re.compile(r"\bvia\b|ripos|da parte|non .{0,25}(serv|us[oai]|interess)|togl|elimin|rimuov|cancell|butt|pulizi|ripulis|inutil|disattiv|spegn|leva\b", re.I)


# …e per prenderne una dal magazzino senza richiederglielo: «aggiungi il trading», «rivoglio le spese», «mi serve la cucina»
CHIESTA = re.compile(r"\b(aggiung\w*|metti(mi)?|rimetti|ridammi|dammi|voglio|vorrei|rivoglio|riprend\w*|riattiv\w*|attiv\w*|svegli\w*|scarica\w*|install\w*|"
                     r"crea(mi)?|mi serv\w*|ripristin\w*)\b.{0,40}\b(funzion\w*|tasto|scorciatoia|parte|modalit\w*)\b|\b(rivoglio|ridammi|riprendi|rimetti|riattiva)\b", re.I)


def per_lo_strumento() -> str:
    """La parte della descrizione di «capacita» che parla di questo."""
    messe = [SERIE[k]["nome"] for k in SERIE if k in dormono()] + [s["nome"] for s in ricordi.elenco("capacita")[:12]]
    return (" metti_via, riprendi (nome), riordina: quando una funzione non gli serve, ne rivuole una, vuole fare pulizia (non si cancella niente)."
            + (f" MESSE VIA, riprendile invece di impararle: {', '.join(messe)}." if messe else ""))


async def esegui(azione: str, nome: str, ctx) -> str:
    """Le azioni «metti_via», «riprendi» e «riordina» dello strumento capacita."""
    ctx.ui.append({"tipo": "funzioni"})
    if azione == "riprendi":
        v = trova(nome, "riposo")
        if v and v["tipo"] == "funzione" and _da_prendere(v["id"]) and not CHIESTA.search(getattr(ctx, "richiesta", "") or ""):
            from . import strumenti  # non l'ha chiesta con parole sue: da scaricare, quindi lo decide lui

            return strumenti._attesa(ctx, f"aggiungere la funzione «{v['nome']}» (si scarica dal magazzino)", prendila(v["id"], getattr(ctx, "richiesta", "") or ""))
        return await riprendi(v["tipo"], v["id"]) if v else f"Non ho messo via niente che si chiami così. {a_parole()}"
    if not CHIESTO.search(getattr(ctx, "richiesta", "") or ""):
        return "NON FATTO: l'utente non ha chiesto di togliere niente. Se pensi che serva, proponiglielo a parole."
    if azione == "riordina":
        return await pulizia()
    v = trova(nome, "sveglie")
    if not v:
        return f"Non trovo quella funzione, oppure è una di quelle di base, che restano sempre. {a_parole()}"
    fatte = await asyncio.to_thread(metti_via, [{**v, "perche": "me l'hai chiesto"}])
    mostra()
    return f"Messa via «{v['nome']}»: non è cancellata, se la richiede torna subito." if fatte else "Non ci sono riuscita: è in uso, riprova tra poco."
