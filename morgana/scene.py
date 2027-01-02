"""Scene e protocolli della casa, come J.A.R.V.I.S.

Una scena è un nome e dei passi: «modalità cinema» = abbassa le tapparelle del soggiorno, spegni le luci, metti la
musica. L'utente la crea a voce («quando dico modalità cinema abbassa le tapparelle e spegni le luci») e la fa partire con
«modalità cinema», «attiva la scena cinema», «protocollo cinema».

I passi sono SOLO comandi immediati che Morgana sa fare da sola e subito (casa, musica, volume, app, siti, timer,
concentrazione) e, con l'app Android, alcune cose del telefono (silenzioso, sveglia, torcia, volume, musica):
niente messaggi, niente cervello online. Ogni passo rispetta i permessi di chi parla. In più, solo qui: una frase da dire,
un'attesa, un'app da zittire, la registrazione con OBS (la diretta aspetta sempre un «sì»).

I passi vanno uno dopo l'altro; quelli scritti con «insieme: » davanti partono con il passo prima. «aspetta che si apra il gioco» ferma la
fila finché non c'è; «… fino alla fine del gioco» (o della diretta) rimette tutto com'era quando finisce.

Una scena può anche partire da sola: quando si apre o si chiude un gioco, a un'ora o con una combinazione di tasti. Si vedono, si montano a
blocchi e si provano nel pannello 🧩 Scene (web/blocchi.js).

Le scene con il nome di un protocollo partono insieme al protocollo: «quando esco spegni tutte le luci e chiudi le
tapparelle» → «sto uscendo» saluta E spegne. Senza una scena, uscendo o andando a dormire Morgana guarda cosa è
rimasto acceso e chiede se spegnerlo (aspetta il sì).
"""
import json
import logging
import re
import time

from . import memoria

log = logging.getLogger("morgana.scene")

# i protocolli di sempre (comandi_rapidi.INTENTI): una scena con uno di questi nomi parte con loro
PROTOCOLLI = {
    "uscita": ("uscita", "esco", "sto uscendo", "uscire", "esco di casa", "vado via", "quando esco", "me ne vado"),
    "rientro": ("rientro", "sono tornato", "sono tornata", "torno", "ritorno", "torno a casa", "rientro a casa",
                "bentornato", "quando torno"),
    "notte": ("notte", "buonanotte", "buona notte", "vado a dormire", "dormire", "vado a letto", "a letto",
              "quando vado a dormire"),
    "buongiorno": ("buongiorno", "mattina", "sveglia", "risveglio", "quando mi sveglio"),
}
NOMI_PROTOCOLLI = {"uscita": "quando esci", "rientro": "quando torni", "notte": "la buonanotte",
                   "buongiorno": "il buongiorno"}
# i comandi immediati che possono stare in una scena (tutti senza conferme e senza testo scritto da altri)
PASSI_AMMESSI = {"domotica", "casa_voce", "play", "pausa", "avanti", "indietro", "precedente", "volume", "volume_su",
                 "volume_giu", "muto", "apri_app", "apri_sito", "timer", "concentrazione_avvia", "chat_nascondi",
                 "chat_mostra"}
MAX_PASSI = 12
MAX_SCENE = 30
MAX_ATTESA = 120  # secondi, in tutto, per i passi «aspetta»
# --- I passi che esistono solo nelle scene ----------------------------------------------------------------------------
DICI = re.compile(r"\s*(?:di|di['’]|dì|dimmi|annuncia)\s*:?\s*[«\"“](?P<t>[^»\"”]{1,160})[»\"”]\s*\.?", re.I)
ASPETTA = re.compile(r"(aspetta|attendi|pausa di) (?P<n>\d{1,3}|un|mezzo) (?P<u>second[oi]|minut[oi])")
MUTA_APP = re.compile(r"(?P<v>silenzia|zittisci|muta|metti (in )?muto|togli l audio (a|di)|riattiva l audio di|ridai (l audio|la voce) a|smuta) (?P<app>[a-z0-9àèéìòù ]{2,30})")
VOLUME_APP = re.compile(r"(metti |abbassa |alza )?(il )?volume di (?P<app>[a-z0-9àèéìòù ]{2,30}?) (a|al|all) (?P<n>\d{1,3})( ?%| per ?cento)?")
OBS = re.compile(r"(?P<diretta>(vai|andiamo|entra) in (diretta|live|onda)|(avvia|fai partire|comincia|inizia) (la diretta|lo streaming|la live))( (con|su) obs)?|"
                 r"(registra|avvia la registrazione|fai partire la registrazione|comincia a registrare|apri obs e registra)( (lo schermo|la partita))?( con obs)?")
MUSICA = re.compile(r"(metti|suona|fai partire) (?P<cosa>(la playlist|il brano|la canzone|l album|musica|della musica|del|della|un po di) .{2,60})")
TEMA = re.compile(r"(metti |usa )?(il )?tema (?P<t>[a-z ]{3,20})")
# il passo parte insieme a quello prima («insieme: metti la musica»), detto anche «e intanto», «nel frattempo»
INSIEME = re.compile(r"^\s*(?:insieme|intanto|nel frattempo|contemporaneamente)\s*(?::\s*|\s+)", re.I)
_INTANTO = re.compile(r"\s*[,;]?\s*(?:\be\s+)?\b(?:intanto|nel frattempo|contemporaneamente|allo stesso tempo|insieme\s*:)\s*,?\s*(?=\w|«)", re.I)
ASPETTA_APP = re.compile(r"(aspetta|attendi) (che|finch[eé]( non)?|fino a quando( non)?) (?:(?:si (?:apra|apre|avvii|avvia)|parta|parte|sia (?:aperto|aperta|partito|partita|pronto|pronta)|[eè] (?:aperto|aperta|partito|pronto))"
                         r"(?: (?:il |la |lo |l )?(?P<app>.{2,40}))?|(?:il |la |lo |l )?(?P<app2>.{2,40}?) (?:si (?:apra|apre|avvii|avvia)|parta|parte|sia (?:aperto|aperta|partito|partita|pronto|pronta)|[eè] (?:aperto|aperta|partito|pronto)))")
NOTIFICHE = re.compile(r"(?P<no>riattiva|riaccendi|ridai|togli il silenzio a) (le |alle )?notifiche|(silenzia|zittisci|muta|blocca|spegni|ferma|metti in silenzio|niente|togli) (tutte )?(le )?(mie )?notifiche")
# «… fino alla fine del gioco»: finito quello, si rimette com'era
FINO = re.compile(r"^(?P<passo>.+?),? (?:fino alla (?:fine|chiusura) (?:del |della |dello )?|finch[eé] (?:non )?(?:gioco|chiudo|finisco|sono|c [eè]|dura|finisce)( in| di)?( il| la)? ?|fino a (?:quando|che) (?:non )?(?:gioco|chiudo|finisco|sono|finisce)( in| di)?( il| la)? ?)"
                  r"(?P<cosa>gioco|giocare|partita|sessione|diretta|streaming|live|stream|)$")
CON_FINE = {"muta_app", "volume_app", "volume", "tema", "notifiche"}   # i passi che si sanno rimettere com'erano
SILENZIO_ORE = 3          # «silenzia le notifiche» senza dire fino a quando
ATTESA_APERTURA = 120     # quanto si aspetta che un gioco si apra
ICONE = {"notifiche": "🔕", "aspetta_app": "⏳", "dici": "💬", "aspetta": "⏳", "muta_app": "🔇", "volume_app": "🔉", "obs": "🔴", "diretta": "📡", "musica": "🎵", "tema": "🎨",
         "telefono": "📱", "casa_voce": "🏠", "domotica": "🏠", "play": "🎵", "pausa": "⏸️", "avanti": "⏭️", "indietro": "⏮️",
         "precedente": "⏮️", "volume": "🔊", "volume_su": "🔊", "volume_giu": "🔉", "muto": "🔇", "apri_app": "🚀", "apri_sito": "🌐",
         "timer": "⏱️", "concentrazione_avvia": "🎯", "chat_nascondi": "🫥", "chat_mostra": "💬"}
# le scene già pronte del pannello: si aggiungono con un tocco e poi si cambiano
MODELLI = [
    {"nome": "Diretta", "icona": "📡", "quando": None,
     "passi": ["metti musica lofi", "insieme: silenzia le notifiche fino alla fine della diretta", "volume di spotify al 20 fino alla fine della diretta", "vai in diretta con obs",
               "di' «Sei in diretta. In bocca al lupo!»"]},
    {"nome": "Senza distrazioni", "icona": "🔕", "quando": {"tipo": "gioco_aperto", "gioco": ""},
     "passi": ["silenzia le notifiche fino alla fine del gioco", "insieme: volume al 60 fino alla fine del gioco", "di' «Buona partita! Le notifiche le tengo io.»"]},
    {"nome": "Si gioca", "icona": "🎮", "quando": {"tipo": "gioco_aperto", "gioco": ""},
     "passi": ["pausa la musica", "insieme: volume al 60", "di' «Buona partita! Se ti serve una mano, chiamami.»"]},
    {"nome": "Fine partita", "icona": "🌿", "quando": {"tipo": "gioco_chiuso", "gioco": ""},
     "passi": ["riattiva l'audio di discord", "aspetta 3 secondi", "di' «Bella sessione. Due minuti lontano dallo schermo fanno bene agli occhi.»"]},
    {"nome": "Registra la partita", "icona": "🔴", "quando": None, "passi": ["registra con obs", "di' «Sto registrando.»"]},
    {"nome": "Cinema", "icona": "🍿", "quando": None, "passi": ["abbassa le tapparelle", "luci al 20%", "volume al 70"]},
    {"nome": "Sera", "icona": "🌙", "quando": {"tipo": "ora", "ora": "22:30", "giorni": "tutti"},
     "passi": ["metti il tema notte", "volume al 30", "di' «Si è fatta sera: abbasso un po' tutto.»"]},
]


# --- Quando parte da sola ----------------------------------------------------------------------------------------------
GIORNI_DETTI = {"tutti": "ogni giorno", "feriali": "nei giorni feriali", "weekend": "nel fine settimana"}


def leggi_quando(testo: str) -> dict | None:
    """«quando apro Dead by Daylight», «quando chiudo il gioco», «ogni sera alle 23» → il «quando» della scena, o None."""
    t = re.sub(r"\s+", " ", re.sub(r"[^\w\sàèéìòù:.]", " ", (testo or "").lower())).strip()
    m = re.search(r"\b(?:quando |appena |se )?(?P<v>apro|avvio|lancio|entro in|gioco a|comincio (?:un|a giocare a)|chiudo|esco da|finisco(?: di giocare a)?|smetto di giocare a) "
                  r"(?P<x>.+)", t)
    if m:
        chiuso = re.match(r"chiudo|esco|finisco|smetto", m["v"])
        x = re.sub(r"^(il|lo|la|l|un|uno|una|i) ", "", m["x"].strip())
        if re.match(r"(gioco|giochi|videogioco|partita|giocare)\b", x):
            gioco = ""
        else:
            gioco = _gioco_nominato(x)
            if not gioco:
                return None
        return {"tipo": "gioco_chiuso" if chiuso else "gioco_aperto", "gioco": gioco}
    m = re.search(r"\b(?:quando |se |appena )?(?:premo|schiaccio|clicco|pigio|faccio|con i tasti|con il tasto|con)( su| i tasti| il tasto)? (?P<t>(?:ctrl|control|alt|shift|maiusc|f\d{1,2})\b.*)", t)
    if m:
        from . import tasti_rapidi

        parole = m["t"].split()
        for n in range(min(4, len(parole)), 0, -1):  # dopo i tasti può venire il resto della frase
            if tasto := tasti_rapidi.leggi(" ".join(parole[:n])):
                return {"tipo": "tasto", "tasto": tasto}
        return None
    if re.search(r"\bquando (gioco|inizio a giocare|comincio a giocare|mi metto a giocare)\b", t):
        return {"tipo": "gioco_aperto", "gioco": ""}
    if re.search(r"\bquando (smetto|finisco) di giocare\b", t):
        return {"tipo": "gioco_chiuso", "gioco": ""}
    m = re.search(r"\b(?P<g>ogni giorno|tutti i giorni|ogni sera|ogni mattina|tutte le sere|tutte le mattine|nei feriali|nei giorni feriali|"
                  r"nel (?:weekend|fine settimana))?\s*(?:alle|all|per le) (?P<h>\d{1,2})(?:[:. e]{1,3}(?P<m>\d{2}|mezza))?\b", t)
    if m and (m["g"] or re.fullmatch(r"(alle|all|per le) .+", t)):
        ora, minuti = int(m["h"]), 30 if m["m"] == "mezza" else int(m["m"] or 0)
        if ora < 12 and re.search(r"sera", m["g"] or "") and ora:
            ora += 12
        if ora < 24 and minuti < 60:
            giorni = "feriali" if "ferial" in (m["g"] or "") else "weekend" if re.search("weekend|fine", m["g"] or "") else "tutti"
            return {"tipo": "ora", "ora": f"{ora:02d}:{minuti:02d}", "giorni": giorni}
    return None


def _gioco_nominato(parole: str) -> str:
    """Il gioco installato che sta all'inizio di quelle parole («dead by daylight metti la playlist»)."""
    from . import comandi_rapidi, giochi_attivi

    nomi = ["League of Legends"] + [n for _, n in giochi_attivi._cartelle_giochi()]
    piano = comandi_rapidi.pulisci(parole)
    adatti = [n for n in nomi if piano.startswith(comandi_rapidi.pulisci(n))]
    if not adatti:  # anche solo le prime due parole del nome («resident evil» per «Resident Evil Village»)
        due = " ".join(piano.split()[:2])
        adatti = [n for n in nomi if len(due) > 6 and comandi_rapidi.pulisci(n).startswith(due)]
    return max(adatti, key=len, default="")


def _quando_buono(q) -> dict | None:
    if not isinstance(q, dict):
        return None
    if q.get("tipo") in ("gioco_aperto", "gioco_chiuso"):
        return {"tipo": q["tipo"], "gioco": str(q.get("gioco") or "")[:80]}
    if q.get("tipo") == "ora" and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(q.get("ora") or "")):
        return {"tipo": "ora", "ora": q["ora"], "giorni": q.get("giorni") if q.get("giorni") in GIORNI_DETTI else "tutti"}
    if q.get("tipo") == "tasto":
        from . import tasti_rapidi

        tasto = tasti_rapidi.leggi(str(q.get("tasto") or ""))
        return {"tipo": "tasto", "tasto": tasto} if tasto else None
    return None


def quando_a_parole(q: dict | None) -> str:
    if not q:
        return ""
    if q["tipo"] == "ora":
        return f"{GIORNI_DETTI[q['giorni']]} alle {q['ora']}"
    if q["tipo"] == "tasto":
        from . import tasti_rapidi

        return f"quando premi {tasti_rapidi.a_parole(q['tasto'])}"
    return f"quando {'apri' if q['tipo'] == 'gioco_aperto' else 'chiudi'} {q['gioco'] or 'un gioco'}"


_PAROLE_INUTILI = re.compile(r"^(la |il |lo |l |le |i |gli )?(scena|modalit[aà]|protocollo|programma|routine)"
                             r"( (di|del|della|per|chiamat[ao]))? ")


def _semplice(testo: str) -> str:
    t = re.sub(r"[^\wàèéìòù ]+", " ", (testo or "").lower())
    t = re.sub(r"\s+", " ", t).strip()
    return _PAROLE_INUTILI.sub("", t + " ").strip() or t


def chiave(nome: str) -> str:
    """Il nome con cui si salva: «Modalità Cinema» → «cinema»; «quando esco» → «uscita» (il protocollo)."""
    s = _semplice(nome)
    for proto, alias in PROTOCOLLI.items():
        if s in alias:
            return proto
    return s[:40]


def scene() -> dict:
    try:
        d = json.loads(memoria.leggi("scene") or "{}")
    except ValueError:
        d = {}
    return d if isinstance(d, dict) else {}


def _salva(d: dict) -> dict[str, bool]:
    """Restituisce le combinazioni di tasti delle scene: Windows ce le ha date?"""
    memoria.imposta("scene", json.dumps(d, ensure_ascii=False))
    try:
        return aggiorna_tasti()
    except Exception as e:  # noqa: BLE001 - la scena è salvata, al massimo si fa partire a voce
        log.warning("Tasti delle scene: %s", e)
        return {}


def trova(nome: str) -> dict | None:
    s = scene()
    return s.get(chiave(nome)) or (s.get("diretta") if chiave(nome) in STREAMING else None)


STREAMING = ("streaming", "stream", "streamer", "live", "diretta")


def pronta(nome: str) -> dict | None:
    """«modalità streaming» la prima volta: la scena si prepara da sola, da quella già pronta. Andare in onda chiede sempre."""
    return next(m for m in MODELLI if m["nome"] == "Diretta") if chiave(nome) in STREAMING and not trova(nome) else None


def dividi(testo: str) -> list[str]:
    """«abbassa le tapparelle, spegni le luci e metti la musica» → tre passi."""
    verbi = (r"accendi|spegni|apri|chiudi|alza|abbassa|metti|ferma|avvia|attiva|riduci|nascondi|mostra|fai partire|"
             r"tira su|tira giu|tira giù|volume|timer|muto")
    verbi += r"|aspetta|silenzia|zittisci|riattiva|registra|vai in|di['’]? «|suona"
    if re.search(r"\be registra", testo or "", re.I) and OBS.fullmatch((testo or "").strip().lower()):
        return [testo.strip()]
    frasi = []  # le frasi da dire restano intere, con le loro virgole

    def tieni(m):
        frasi.append(m.group(0))
        return f"«{len(frasi) - 1}»"

    piano = re.sub(r"[«\"“][^»\"”]*[»\"”]", tieni, testo or "")
    piano = _INTANTO.sub(" , ¦", piano) if not INSIEME.match(piano) else "¦" + _INTANTO.sub(" , ¦", INSIEME.sub("", piano, count=1))
    pezzi = re.split(rf"\s*(?:,|;|\be poi\b|\bpoi\b|\be (?=(?:{verbi})\b))\s*", piano, flags=re.I)
    pezzi = [re.sub(r"«(\d+)»", lambda m: frasi[int(m.group(1))] if int(m.group(1)) < len(frasi) else m.group(0), p) for p in pezzi if p]
    pezzi = [p.strip(" .,") for p in pezzi if p.strip(" .,¦")]
    return [("insieme: " + p.strip("¦ ") if p.startswith("¦") and (i or len(pezzi) == 1) else p.strip("¦ ")) for i, p in enumerate(pezzi)]


# passi per il telefono (app Android): «metti il telefono in silenzioso», «sveglia alle 7 sul telefono»
_TEL = r"(telefono|cellulare)"
PASSI_TELEFONO = [
    (re.compile(rf"(metti |mettimi )?(il )?{_TEL} (in )?(silenzioso|non disturbare|muto|vibrazione)|silenzia (il )?{_TEL}"),
     "silenzioso", lambda m: {"stato": "on"}),
    (re.compile(rf"(togli|leva|levami) (il )?(silenzioso|non disturbare)( (dal|al) {_TEL})?|(rimetti |metti )?(il )?{_TEL} "
                rf"(in )?(normale|suoneria|con la suoneria)"),
     "silenzioso", lambda m: {"stato": "off"}),
    (re.compile(rf"(metti |mettimi |imposta )?(la )?sveglia( sul {_TEL})? (alle|per le) (?P<ora>\d{{1,2}}((:| |\.)\d{{1,2}}| e "
                rf"\d{{1,2}}| e mezza| e un quarto)?)( sul {_TEL})?"),
     "sveglia", lambda m: {"ora": m.group("ora")}),
    (re.compile(rf"(?P<v>accendi|spegni) (la )?torcia( del {_TEL})?"),
     "torcia", lambda m: {"stato": "on" if m.group("v") == "accendi" else "off"}),
    (re.compile(rf"(metti |abbassa |alza )?(il )?volume del {_TEL} (a|al) (?P<n>\d{{1,3}})( ?%| per ?cento)?"),
     "volume", lambda m: {"stato": m.group("n")}),
    (re.compile(rf"(metti in )?pausa (la )?musica (sul|del) {_TEL}"), "musica", lambda m: {"stato": "pausa"}),
]


def passo_telefono(frase: str) -> tuple[str, dict] | None:
    """(azione, dati) per l'app del telefono, se il passo è una cosa del telefono."""
    for espressione, azione, dati in PASSI_TELEFONO:
        m = espressione.fullmatch(frase)
        if m:
            return azione, dati(m)
    return None


def classifica_passo(passo: str) -> tuple[str, str] | None:
    """(intento, frase) se il passo è un comando immediato ammesso in una scena, altrimenti None."""
    from . import comandi_rapidi

    passo = INSIEME.sub("", passo or "", count=1)
    m = DICI.fullmatch(passo)
    if m:
        return "dici", m["t"].strip()
    frase = comandi_rapidi.pulisci(passo)
    if not frase:
        return None
    m = FINO.fullmatch(frase)
    if m:
        dentro = classifica_passo(m["passo"])
        if not dentro or dentro[0] not in CON_FINE or dentro[1] == "no" or dentro[1].endswith("|no"):
            return None
        quale = "diretta" if m["cosa"] in ("diretta", "streaming", "live", "stream") else "gioco"
        return "fino", json.dumps([quale, *dentro], ensure_ascii=False)
    m = NOTIFICHE.fullmatch(frase)
    if m:
        return "notifiche", "no" if m["no"] else "si"
    m = ASPETTA_APP.fullmatch(frase)
    if m:
        app = (m["app"] or m["app2"] or "").strip()
        return "aspetta_app", "" if re.fullmatch(r"(il |un )?(gioco|videogioco|partita)|", app) else app
    if passo_telefono(frase):
        return "telefono", frase
    m = ASPETTA.fullmatch(frase)
    if m:
        n = {"un": 1, "mezzo": 0.5}.get(m["n"]) or int(m["n"])
        return "aspetta", str(int(min(MAX_ATTESA, max(1, n * (60 if m["u"].startswith("minut") else 1)))))
    m = VOLUME_APP.fullmatch(frase)
    if m and int(m["n"]) <= 100:
        return "volume_app", f"{m['app']}|{m['n']}"
    m = MUTA_APP.fullmatch(frase)
    if m and not re.search(r"^(il |la |le |lo )?(telefono|cellulare|tv|televisione|computer|pc|musica|tutto|volume|audio)$", m["app"]):
        return "muta_app", f"{m['app']}|{'no' if re.match('riattiva|ridai|smuta', m['v']) else 'si'}"
    m = OBS.fullmatch(frase)
    if m:
        return ("diretta" if m["diretta"] else "obs"), frase
    m = TEMA.fullmatch(frase)
    if m:
        from . import aspetto

        return ("tema", tema) if (tema := aspetto.trova_tema(m["t"])) else None
    # la casa prima di tutto: senza dispositivi riconosci() la lascia al cervello, ma la scena può nascere prima.
    # Aprire una porta o accendere una stufa vuole un «sì» dato sul momento: in una scena non ci sta
    from . import casa_voce, domotica

    if re.match(r"(ri)?accend|metti", frase) and domotica.RISCHIOSE.search(domotica._semplice(frase)):
        return None
    a = casa_voce.capisci(frase, senza_casa=True)
    if a:
        return None if a.get("tipo") == "varco" and a["azione"] == "apri" else ("casa_voce", frase)
    if comandi_rapidi.DOMOTICA.fullmatch(frase):
        return "domotica", frase
    r = comandi_rapidi.riconosci(passo)
    if r and r[0] in PASSI_AMMESSI:
        return r
    m = MUSICA.fullmatch(frase)
    return ("musica", re.sub(r"^(la playlist|il brano|la canzone|l album|della musica|un po di) ", "", m["cosa"])) if m else None


def crea(nome: str, passi: list[str] | str, quando: dict | None = None, al_posto_di: str = "") -> dict:
    """{"chiave", "nome", "passi" (quelli buoni), "scartati" (quelli che non si possono fare da soli), "quando"}. `quando`: se
    deve partire da sola. `al_posto_di`: la chiave di quella che si sta cambiando (se il nome è un altro, la vecchia va via)."""
    if isinstance(passi, str):
        passi = dividi(passi)
    elenco = []
    for p in passi or []:
        elenco.extend(dividi(str(p)))
    buoni, scartati = [], []
    for p in elenco[:MAX_PASSI]:
        (buoni if classifica_passo(p) else scartati).append(p)
    k = chiave(nome)
    esito = {"chiave": k, "nome": (nome or "").strip()[:40], "passi": buoni, "scartati": scartati, "quando": _quando_buono(quando)}
    if not k or not buoni:
        return esito
    tutte = scene()
    if al_posto_di and al_posto_di != k:
        tutte.pop(al_posto_di, None)
    if k not in tutte and len(tutte) >= MAX_SCENE:
        esito["scartati"] = elenco
        esito["passi"] = []
        esito["troppe"] = True
        return esito
    tutte[k] = {"nome": esito["nome"] or k, "passi": buoni, "creata": time.time(),
                **({"quando": esito["quando"], "attiva": True} if esito["quando"] else {})}
    tasti = _salva(tutte)
    if (esito["quando"] or {}).get("tipo") == "tasto":
        esito["tasto_occupato"] = tasti.get(esito["quando"]["tasto"], True) is False
    log.info("Scena «%s» salvata: %s", k, buoni)
    return esito


def togli(nome: str) -> bool:
    tutte = scene()
    if tutte.pop(chiave(nome), None) is None:
        return False
    _salva(tutte)
    return True


def elenco() -> list[dict]:
    return [{"chiave": k, "nome": NOMI_PROTOCOLLI.get(k, v.get("nome") or k), "passi": v.get("passi", []),
             "protocollo": k in PROTOCOLLI, "quando": _quando_buono(v.get("quando")), "attiva": v.get("attiva", True),
             "quando_testo": quando_a_parole(_quando_buono(v.get("quando"))) or
             (f"insieme a {NOMI_PROTOCOLLI[k]}" if k in PROTOCOLLI else f"quando dici «modalità {k}»"),
             "blocchi": [blocco(p) for p in v.get("passi", [])]} for k, v in scene().items()]


def a_parole(passi: list[str]) -> str:
    """«metti musica lofi e insieme silenzia le notifiche, vai in diretta con obs»."""
    testo = ""
    for i, p in enumerate(passi):
        insieme = i and INSIEME.match(p)
        testo += (" e insieme " if insieme else ", " if i else "") + INSIEME.sub("", p, count=1)
    return testo


def blocco(passo: str) -> dict:
    """Un passo come lo mostra il pannello: l'icona, che cosa fa, con che dettaglio, se parte insieme a quello prima e se si può fare."""
    c = classifica_passo(passo)
    nudo = INSIEME.sub("", passo, count=1)
    fino, tipo, dato = "", c[0] if c else "", c[1] if c else ""
    if tipo == "fino":
        fino, tipo, dato = json.loads(dato)
        nudo = re.split(r",? (?:fino |finch)", nudo, maxsplit=1, flags=re.I)[0]
    icona = {"muta_app": "🔈" if dato.endswith("|no") else "🔇", "notifiche": "🔔" if dato == "no" else "🔕"}.get(tipo) or ICONE.get(tipo, "▫️")
    fa, titolo, dettaglio = _a_blocco(tipo, dato, nudo)
    return {"passo": nudo + (f" fino alla fine {'della diretta' if fino == 'diretta' else 'del gioco'}" if fino else ""), "icona": icona if c else "⚠️", "va": bool(c), "tipo": tipo,
            "insieme": bool(INSIEME.match(passo)), "fino": fino, "con_fine": tipo in CON_FINE and not dato.endswith("no"), "base": nudo, "fa": fa, "titolo": titolo,
            "senza_fine": dettaglio, "dettaglio": (f"fino alla fine {'della diretta' if fino == 'diretta' else 'del gioco'}" if fino else dettaglio) if c else "non lo posso fare da sola"}


def _a_blocco(tipo: str, dato: str, nudo: str) -> tuple[str, str, str]:
    """(che cosa fa, su cosa, un dettaglio), per il disegno a blocchi: «APRE», «Dead by Daylight», «»."""
    su = lambda t: t[:1].upper() + t[1:]  # noqa: E731
    senza_verbo = su(re.sub(r"^(apri|avvia|lancia|metti|suona|accendi|fai partire|usa|timer( di)?|gioca a)( (il|lo|la|l'|i|gli|le|un|una)\b)? ?", "", nudo, flags=re.I).strip()) or su(nudo)
    app, _, valore = dato.rpartition("|")
    if tipo == "dici":
        return "Dico", f"«{dato}»", ""
    if tipo == "aspetta":
        n = int(dato)
        return "Aspetto", f"{n // 60} minut{'o' if n == 60 else 'i'}" if n >= 60 and not n % 60 else f"{n} second{'o' if n == 1 else 'i'}", ""
    if tipo == "aspetta_app":
        return "Aspetto", f"Che si apra {dato or 'il gioco'}", "al massimo 2 minuti"
    if tipo == "muta_app":
        return ("Zittisco" if valore == "si" else "Ridò l'audio a"), su(app), ""
    if tipo == "volume_app":
        return "Volume di", su(app), f"{valore}%"
    if tipo == "notifiche":
        return "Notifiche", "Zitte" if dato == "si" else "Di nuovo attive", f"per {SILENZIO_ORE} ore" if dato == "si" else ""
    if tipo == "volume":
        n = re.search(r"\d+", nudo)
        return "Volume del PC", f"{n.group(0)}%" if n else su(nudo), ""
    if tipo == "diretta":
        return "Vado in diretta", "Con OBS", "aspetto il tuo sì"
    if tipo == "obs":
        return "Registro", "Con OBS", ""
    fa = {"apri_app": "Apro", "apri_sito": "Apro il sito", "musica": "Metto", "play": "Metto", "tema": "Colori", "timer": "Timer", "casa_voce": "Casa", "domotica": "Casa", "telefono": "Telefono",
          "concentrazione_avvia": "Concentrazione", "pausa": "Musica", "avanti": "Musica", "indietro": "Musica", "precedente": "Musica", "volume_su": "Volume del PC", "volume_giu": "Volume del PC",
          "muto": "Volume del PC", "chat_nascondi": "Finestra", "chat_mostra": "Finestra"}.get(tipo, "Faccio")
    if tipo == "apri_app" and (gioco := _gioco_nominato(senza_verbo.lower())):
        return "Avvio il gioco", gioco, ""
    return fa, senza_verbo if tipo in ("apri_app", "apri_sito", "musica", "play", "tema", "timer") else su(nudo), ""


def accendi(nome: str, si: bool) -> bool:
    """Una scena che parte da sola si può mettere in pausa senza toglierla."""
    tutte = scene()
    k = chiave(nome)
    if k not in tutte:
        return False
    tutte[k]["attiva"] = bool(si)
    _salva(tutte)
    return True


# --- I passi in più -------------------------------------------------------------------------------------------------------
def _app_sonore(nome: str) -> list:
    """Il volume di quell'app nel mixer di Windows (Discord ne ha più di uno)."""
    from pycaw.pycaw import AudioUtilities

    from . import musica

    musica._com()
    cerca = re.sub(r"\W+", "", nome.lower())
    return [s.SimpleAudioVolume for s in AudioUtilities.GetAllSessions()
            if s.Process and cerca and cerca in re.sub(r"\W+", "", s.Process.name().lower().replace(".exe", ""))]


def zittisci_app(nome: str, si: bool) -> str:
    trovate = _app_sonore(nome)
    for v in trovate:
        v.SetMute(1 if si else 0, None)
    return "fatto" if trovate else ""


def volume_app(nome: str, percento: int) -> str:
    trovate = _app_sonore(nome)
    for v in trovate:
        v.SetMasterVolume(max(0, min(100, percento)) / 100, None)
    return "fatto" if trovate else ""


def avvia_obs(diretta: bool = False) -> str:
    """OBS che si apre già in registrazione (o in diretta). «» se non c'è o è già aperto: lì il pulsante lo preme l'utente."""
    import os
    import subprocess
    from pathlib import Path

    import psutil

    if any((p.info["name"] or "").lower() in ("obs64.exe", "obs32.exe") for p in psutil.process_iter(["name"])):
        return ""
    from . import computer

    cartelle = [Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "obs-studio"]
    cartelle += [Path(g["Cartella"]) for g in computer.giochi() if g.get("Cartella") and "obs studio" in g["Name"].lower()]
    programma = next((c / "bin" / "64bit" / "obs64.exe" for c in cartelle if (c / "bin" / "64bit" / "obs64.exe").is_file()), None)
    if not programma:
        return ""
    subprocess.Popen([str(programma), "--startstreaming" if diretta else "--startrecording", "--minimize-to-tray"], cwd=str(programma.parent))
    return "fatto"


async def _passo_in_piu(tipo: str, dato: str, ctx, scena: str, dopo=None, frase: str = "") -> str | None:
    """Fa un passo di quelli che esistono solo nelle scene. «» o None = non riuscito; «permesso» = non può. `dopo(stato)`: per un
    passo che aspetta il suo sì, com'è andata a finire; `frase`: cosa dirgli allora."""
    import asyncio

    from . import permessi

    if tipo == "dici":
        from . import avvisi

        await avvisi.notifica(dato, "scena", mostra=False)
        return "fatto"
    if tipo == "aspetta":
        await asyncio.sleep(int(dato))
        return "fatto"
    if tipo == "tema":
        from . import aspetto, avvisi

        aspetto.aggiorna(tema=dato)
        await avvisi.invia_a_tutti({"tipo": "interfaccia", "impostazioni": aspetto.interfaccia(), "avatar": aspetto.avatar_attuale()})
        return "fatto"
    if not permessi.puo(ctx, "pc"):
        return "permesso"
    if tipo == "fino":  # si fa, e ci si segna com'era prima: lo rimette ciclo() quando il gioco o la diretta finiscono
        quale, t, d = json.loads(dato)
        try:
            com_era = await asyncio.to_thread(_com_e_adesso, t, d)
        except Exception as e:  # noqa: BLE001 - si fa lo stesso, ma non si saprà com'era
            log.warning("Com'era prima (%s): %s", t, e)
            com_era = None
        gia = next((x for x in _da_rimettere() if com_era and (x["tipo"], x["chi"]) == (t, com_era["chi"])), None)
        if gia:  # l'aveva già cambiato un'altra scena: vale com'era prima di quella
            com_era = {**com_era, "era": gia["era"], "visto": gia["visto"]}
        r = await _passo_in_piu(t, d, ctx, scena) if t in PASSI_DI_SCENA else await _comando(t, d, ctx)
        if r and r != "permesso" and not str(r).startswith("NON FATTO") and com_era is not None:
            _da_rimettere([x for x in _da_rimettere() if (x["tipo"], x["chi"]) != (t, com_era["chi"])] + [{"fine": quale, "tipo": t, "da": time.time(), "visto": False, **com_era}])
        return r
    if tipo == "notifiche":
        return await asyncio.to_thread(notifiche, dato == "si")
    if tipo == "aspetta_app":
        return await _aspetta_apertura(dato)
    if tipo == "musica":
        from . import musica

        return await musica.suona(dato)
    if tipo in ("muta_app", "volume_app"):
        app, _, valore = dato.rpartition("|")
        if tipo == "muta_app":
            return await asyncio.to_thread(zittisci_app, app, valore == "si")
        for _ in range(4):  # appena partita la musica, l'app ci mette un attimo a comparire tra quelle che suonano
            if await asyncio.to_thread(volume_app, app, int(valore)):
                return "fatto"
            await asyncio.sleep(0.8)
        return ""
    if tipo == "obs":
        return await asyncio.to_thread(avvia_obs)
    if tipo == "diretta":  # andare in onda è pubblico: lo decide lui, ogni volta
        from . import approvazioni

        async def via():
            va = await asyncio.to_thread(avvia_obs, True)
            if dopo:
                await dopo("fatto" if va else "no")
            return (frase or "Sei in diretta. In bocca al lupo!") if va else "OBS è già aperto o non c'è: la diretta avviala da lì."

        async def lascia():
            if dopo:
                await dopo("no")
            return "Va bene, niente diretta."

        await approvazioni.chiedi("subito", f"La scena «{scena}» sta per farti andare in diretta con OBS. Parto?", "andare in diretta con OBS",
                                  esegui=via, rifiuta=lascia, si="📡 Vai in diretta", no="Non adesso")
        return "fatto"
    return None


PASSI_DI_SCENA = ("dici", "aspetta", "aspetta_app", "tema", "musica", "muta_app", "volume_app", "notifiche", "obs", "diretta", "fino")


async def _comando(tipo: str, dato: str, ctx) -> str | None:
    """Un comando immediato di sempre, in parole («» o None = non riuscito)."""
    from . import comandi_rapidi

    r = await comandi_rapidi.esegui(tipo, dato, ctx=ctx)
    r = r.get("testo") if isinstance(r, dict) else r
    return "permesso" if r and "permesso" in str(r) else r


# --- Aspettare che si apra, zittire le notifiche, rimettere com'era -----------------------------------------------------------
async def _aspetta_apertura(nome: str) -> str:
    """Finché il gioco (o quell'app) non è aperto davvero, al massimo due minuti. «» = non si è aperto."""
    import asyncio

    from . import finestre, giochi_attivi

    def c_e() -> bool:
        gioco = giochi_attivi.gioco_aperto()[0]
        if not nome:
            return bool(gioco)
        return (bool(gioco) and _semplice(nome) in _semplice(gioco)) or bool(finestre.di_app(nome))
    fine = time.time() + ATTESA_APERTURA
    while time.time() < fine:
        if await asyncio.to_thread(c_e):
            return "fatto"
        await asyncio.sleep(2)
    return ""


# le app che suonano a ogni messaggio. Discord no: zittirlo toglierebbe la voce degli amici a metà partita
SUONANO = ("whatsapp", "telegram", "slack", "teams", "outlook", "thunderbird", "messenger")


def _suoni_di_windows() -> list:
    from pycaw.pycaw import AudioUtilities

    from . import musica

    musica._com()
    return [s.SimpleAudioVolume for s in AudioUtilities.GetAllSessions() if not s.Process]


def notifiche(zitte: bool, ore: float = SILENZIO_ORE) -> str:
    """Morgana non parla da sola (i promemoria sì) e i suoni degli avvisi, di Windows e delle chat, tacciono. I riquadri di Windows si vedono
    lo stesso: quelli non si possono togliere da fuori."""
    memoria.imposta("silenzio_fino", str(time.time() + ore * 3600) if zitte else "0")
    try:
        for v in _suoni_di_windows() + [v for app in SUONANO for v in _app_sonore(app)]:
            v.SetMute(1 if zitte else 0, None)
    except Exception as e:  # noqa: BLE001 - senza scheda audio tace almeno lei
        log.info("Suoni degli avvisi: %s", e)
    return "fatto"


def _da_rimettere(nuovi: list | None = None) -> list[dict]:
    if nuovi is not None:
        memoria.imposta("scene_da_rimettere", json.dumps(nuovi, ensure_ascii=False))
        return nuovi
    try:
        d = json.loads(memoria.leggi("scene_da_rimettere") or "[]")
        return [x for x in d if isinstance(x, dict) and x.get("tipo") in CON_FINE]
    except ValueError:
        return []


def _com_e_adesso(tipo: str, dato: str) -> dict | None:
    """Com'è adesso quello che si sta per cambiare: {"chi", "era"}; None se non c'è niente da rimettere."""
    app = dato.rpartition("|")[0]
    if tipo == "notifiche":
        return {"chi": "", "era": 0}
    if tipo == "tema":
        from . import aspetto

        return {"chi": "", "era": aspetto.interfaccia().get("tema")}
    if tipo == "volume":
        from . import musica

        return {"chi": "", "era": round(musica._volume_generale().GetMasterVolumeLevelScalar() * 100)}
    trovate = _app_sonore(app)
    if tipo == "muta_app":
        return {"chi": app, "era": 0} if trovate and not trovate[0].GetMute() else None  # era già zitta: ci resta
    # l'app appena aperta può non esserci ancora tra quelle che suonano: allora torna al massimo, com'è di solito
    return {"chi": app, "era": round(trovate[0].GetMasterVolume() * 100) if trovate else 100}


async def _rimetti(x: dict):
    import asyncio

    if x["tipo"] == "notifiche":
        await asyncio.to_thread(notifiche, False)
    elif x["tipo"] == "muta_app":
        await asyncio.to_thread(zittisci_app, x["chi"], False)
    elif x["tipo"] == "volume_app":
        await asyncio.to_thread(volume_app, x["chi"], int(x["era"]))
    elif x["tipo"] == "volume":
        from . import musica

        await asyncio.to_thread(musica.volume, "imposta", max(1, int(x["era"])))
    elif x["tipo"] == "tema" and x.get("era"):
        await _passo_in_piu("tema", x["era"], None, "")


def _obs_aperto() -> bool:
    import psutil

    return any((p.info["name"] or "").lower() in ("obs64.exe", "obs32.exe") for p in psutil.process_iter(["name"]))


async def controlla_fine(adesso: float | None = None):
    """Il gioco (o la diretta) è finito? Allora si rimette com'era. Se non è mai cominciato, dopo dieci minuti si rimette lo stesso."""
    import asyncio

    from . import giochi_attivi, libreria_giochi

    tutti = _da_rimettere()
    if not tutti:
        return
    adesso = adesso or time.time()
    aperto = {"gioco": bool(libreria_giochi.in_corso()[0] or giochi_attivi.stato.get("in_corso")), "diretta": any(x["fine"] == "diretta" for x in tutti) and await asyncio.to_thread(_obs_aperto)}
    finiti = [x for x in tutti if not aperto.get(x["fine"]) and (x["visto"] or adesso - x["da"] > 600)]
    restano = [{**x, "visto": x["visto"] or aperto.get(x["fine"], False)} for x in tutti if x not in finiti]
    if restano != tutti:
        _da_rimettere(restano)
    for x in reversed(finiti):
        try:
            await _rimetti(x)
        except Exception as e:  # noqa: BLE001
            log.warning("Non rimesso com'era (%s): %s", x["tipo"], e)
    if finiti:
        log.info("Finito %s: rimesso com'era %s", finiti[0]["fine"], ", ".join(x["tipo"] for x in finiti))


# --- Le scene che partono da sole ----------------------------------------------------------------------------------------------
_partite: dict[str, float] = {}


_loop = None


async def _da_sola(k: str, pausa: float = 120):
    from . import config, strumenti

    if time.time() - _partite.get(k, 0) < pausa:  # il gioco riaperto dopo un blocco: non si rifà tutto
        return
    _partite[k] = time.time()
    esito = await esegui(k, strumenti.Contesto("pc", config.NOME_UTENTE, "proprietario"))
    log.info("Scena «%s» partita da sola: %s", k, esito)


async def al_gioco(cosa: str, gioco: str):
    """Un gioco si è aperto o si è chiuso (lo dice giochi_attivi)."""
    tipo = "gioco_aperto" if cosa == "aperto" else "gioco_chiuso"
    for k, s in scene().items():
        q = _quando_buono(s.get("quando"))
        if q and s.get("attiva", True) and q["tipo"] == tipo and q["gioco"] in ("", gioco):
            try:
                await _da_sola(k)
            except Exception as e:  # noqa: BLE001
                log.warning("Scena «%s» non partita: %s", k, e)


def da_fare_alle(ora: str, giorno: int) -> list[str]:
    """Le scene di quell'ora (giorno: 0 = lunedì)."""
    vanno = {"tutti": range(7), "feriali": range(5), "weekend": (5, 6)}
    return [k for k, s in scene().items() if (q := _quando_buono(s.get("quando"))) and s.get("attiva", True) and q["tipo"] == "ora"
            and q["ora"] == ora and giorno in vanno[q["giorni"]]]


def aggiorna_tasti() -> dict[str, bool]:
    """Le combinazioni di tasti delle scene accese: {combinazione: Windows ce l'ha data?}. Senza Morgana accesa del tutto non se ne prendono."""
    import asyncio

    from . import tasti_rapidi

    if _loop is None:
        return {}
    voluti = {}
    for k, s in scene().items():
        q = _quando_buono(s.get("quando"))
        if q and q["tipo"] == "tasto" and s.get("attiva", True):
            voluti.setdefault(q["tasto"], lambda k=k: asyncio.run_coroutine_threadsafe(_da_sola(k, 3), _loop))
    return tasti_rapidi.imposta(voluti)


async def ciclo():
    """Le scene a un'ora precisa e quelle con un tasto; e quello che va rimesso com'era a gioco finito (lo avvia main)."""
    import asyncio

    global _loop
    _loop = asyncio.get_running_loop()
    try:
        await asyncio.to_thread(aggiorna_tasti)
    except Exception as e:  # noqa: BLE001
        log.warning("Tasti delle scene: %s", e)
    ultima = time.strftime("%H:%M")
    while True:
        await asyncio.sleep(15)
        try:
            await controlla_fine()
        except Exception as e:  # noqa: BLE001
            log.warning("Rimettere com'era: %s", e)
        adesso = time.strftime("%H:%M")
        if adesso == ultima:
            continue
        ultima = adesso
        for k in da_fare_alle(adesso, time.localtime().tm_wday):
            try:
                await _da_sola(k)
            except Exception as e:  # noqa: BLE001
                log.warning("Scena «%s» non partita: %s", k, e)


async def esegui(nome: str, ctx) -> str:
    """Fa i passi uno dopo l'altro (con i permessi di chi parla) e lo dice in una frase."""
    from . import comandi_rapidi

    k = chiave(nome)
    prima_volta = ""
    if modello := pronta(nome):
        crea(modello["nome"], modello["passi"], modello["quando"])
        prima_volta = " L'ho preparata adesso: si cambia in 🧩 Scene."
    scena = trova(nome)
    if scena:
        k = next(x for x, s in scene().items() if s == scena)
    if not scena:
        return f"NON FATTO: non c'è una scena «{nome}». Quelle che ci sono: " + (
            ", ".join(s["nome"] for s in elenco()) or "nessuna") + "."
    if any((c := classifica_passo(p)) and c[0] in ("aspetta", "aspetta_app") for p in scena["passi"]):
        import asyncio  # con un'attesa in mezzo si va avanti in sottofondo: intanto Morgana risponde

        asyncio.get_running_loop().create_task(_in_sottofondo(k, scena, ctx))
        return f"Scena «{scena.get('nome') or k}» partita."
    return await _fai_i_passi(k, scena, ctx) + prima_volta


async def _in_sottofondo(k: str, scena: dict, ctx):
    from . import avvisi

    try:
        esito = await _fai_i_passi(k, scena, ctx)
        if "Non riuscito" in esito:
            await avvisi.notifica(esito[esito.index("Non riuscito"):], "scena", parla=False, mostra=False)
    except Exception as e:  # noqa: BLE001
        log.warning("Scena «%s»: %s", k, e)


def lista_viva(frase: str, voci: list[str]):
    """Più cose chieste in una frase sola: si vedono in fila, con la spunta quando sono fatte (nella finestra, o sopra il gioco).
    Restituisce la funzione da chiamare quando una cambia: (numero, stato); «passa» = da qui in poi ci pensa il cervello."""
    from . import avvisi, gioco_aiuto
    from .sopra_gioco import sopra

    stati, codice = ["aspetta"] * len(voci), f"lista-{time.time():.2f}"
    voci = [v[:1].upper() + v[1:] for v in voci]

    async def segna(i: int, stato: str):
        if stato == "passa":
            del stati[i:]
        else:
            stati[i] = stato
        finita = not any(s in ("aspetta", "fa") for s in stati)
        passi = [{"testo": t, "stato": s} for t, s in zip(voci, stati)]
        try:
            await avvisi.invia_al_pc({"tipo": "comandi_vivi", "codice": codice, "frase": frase[:140], "finita": finita, "passi": passi})
            if gioco_aiuto.gioco_davanti() and gioco_aiuto.preferenze()["attivo"]:
                sopra.comandi("Ci penso io", passi, 5 if finita else 30)
        except Exception as e:  # noqa: BLE001 - si fanno anche se non si vedono
            log.debug("Lista a vista: %s", e)
    return segna


def _vista(k: str, scena: dict, passi: list[str]):
    """La scena che si vede andare avanti, un passo alla volta: nella finestra e, con un gioco davanti, sopra il gioco. Restituisce
    la funzione da chiamare quando un passo cambia: (numero del passo, stato)."""
    from . import avvisi, gioco_aiuto
    from .sopra_gioco import sopra

    nome = NOMI_PROTOCOLLI.get(k) or scena.get("nome") or k
    titolo = nome[:1].upper() + nome[1:]
    stati = ["aspetta"] * len(passi)
    q, codice = _quando_buono(scena.get("quando")), f"{k}-{time.time():.0f}"
    testi = [re.sub(r"^di['’]? ", "", INSIEME.sub("", p, count=1)).strip("«»\"") for p in passi]
    disegno = [{x: b[x] for x in ("icona", "insieme", "fa", "titolo", "dettaglio")} for b in map(blocco, passi)]

    async def segna(i: int, stato: str):
        stati[i] = stato
        if len(passi) < 2:
            return
        finita = not any(s in ("aspetta", "fa", "chiede") for s in stati)
        try:
            await avvisi.invia_al_pc({"tipo": "scena_viva", "codice": codice, "nome": titolo, "finita": finita,
                                      "parte": quando_a_parole(q) or f"modalità {k}", "icona": {"gioco_aperto": "🎮", "gioco_chiuso": "🏁", "ora": "🕘", "tasto": "⌨️"}.get((q or {}).get("tipo"), "🗣️"),
                                      "chiave": k, "passi": [{"testo": t, **b, "stato": s} for t, b, s in zip(testi, disegno, stati)]})
            if gioco_aiuto.gioco_davanti() and gioco_aiuto.preferenze()["attivo"]:
                sopra.comandi(titolo, [{"testo": t[:1].upper() + t[1:], "stato": s} for t, s in zip(testi, stati)], 5 if finita else 40)
        except Exception as e:  # noqa: BLE001 - i passi si fanno anche se non si vedono
            log.debug("Scena a vista: %s", e)
    return segna


async def _fai_i_passi(k: str, scena: dict, ctx) -> str:
    import asyncio

    passi, nome = scena["passi"], scena.get("nome") or k
    tipi = [classifica_passo(p) for p in passi]
    segna = _vista(k, scena, passi)
    fatti, non_fatti, detto, atteso = [], [], False, 0
    # «Sei in diretta» si dice quando ci si è davvero: dopo il suo sì
    diretta = next((i for i, c in enumerate(tipi) if c and c[0] == "diretta"), None)
    dopo = None if diretta is None else next((i for i, c in enumerate(tipi) if i > diretta and c and c[0] == "dici"
                                              and re.search(r"dirett|\bonda\b|\blive\b", c[1], re.I)), None)

    async def in_onda(stato: str):
        for i in (diretta, dopo):
            if i is not None:
                await segna(i, stato)

    async def uno(i: int) -> tuple[int, bool, str] | None:
        nonlocal atteso
        passo, c = passi[i], tipi[i]
        if i == dopo:
            return None
        if c and c[0] == "aspetta":
            atteso += int(c[1])
            if atteso > MAX_ATTESA:
                await segna(i, "fatto")
                return None
        if c == ("aspetta_app", ""):  # «aspetta che si apra»: quello che ha appena aperto, se non è un gioco
            prima = next((t[1] for t in reversed(tipi[:i]) if t and t[0] == "apri_app"), "")
            cosa = re.sub(r"^\S+ (il |lo |la |l |un )?(gioco |app )?", "", prima)
            c = ("aspetta_app", "" if not cosa or _gioco_nominato(cosa) else cosa)
        await segna(i, "fa")
        va, perche = await _un_passo(k, nome, passo, c, ctx, in_onda, tipi[dopo][1] if dopo is not None else "")
        if i == diretta:
            await in_onda("chiede" if va else "no")
        else:
            await segna(i, "fatto" if va else "no")
        return i, va, perche

    gruppi: list[list[int]] = []
    for i, p in enumerate(passi):  # quelli «insieme» partono con il passo prima, gli altri quando il gruppo prima ha finito
        if gruppi and INSIEME.match(p) and i != dopo:
            gruppi[-1].append(i)
        else:
            gruppi.append([i])
    esiti, fermata = [], False
    for n, g in enumerate(gruppi):
        esiti += [e for e in (await asyncio.gather(*(uno(i) for i in g)) if len(g) > 1 else [await uno(g[0])]) if e]
        if any(not va and tipi[i] and tipi[i][0] == "aspetta_app" for i, va, _ in esiti):  # il gioco non c'è: il resto non avrebbe senso
            fermata = n + 1 < len(gruppi)
            for i in (i for g2 in gruppi[n + 1:] for i in g2):
                await segna(i, "no")
            break
    for i, va, perche in esiti:
        c, passo = tipi[i], INSIEME.sub("", passi[i], count=1)
        if not va:
            non_fatti.append(passo + perche)
        elif c[0] == "dici":
            detto = True
        elif c[0] == "diretta":
            fatti.append("la diretta aspetta il tuo sì")
        elif c[0] not in ("aspetta", "aspetta_app"):
            fatti.append(passo)
    nome_detto = NOMI_PROTOCOLLI.get(k) or f"«{nome}»"
    testo = ""
    if fatti:
        testo = f"Scena {nome_detto}: " + ", ".join(fatti) + "."
    if non_fatti:
        testo += (" " if testo else "") + "Non riuscito: " + ", ".join(non_fatti) + "." + (" Il resto non l'ho fatto." if fermata else "")
    return testo or ("Fatto." if detto else "")


async def _un_passo(k: str, nome: str, passo: str, c: tuple[str, str] | None, ctx, in_onda, frase: str) -> tuple[bool, str]:
    """(riuscito, perché no). `in_onda`, `frase`: per la diretta, che va avanti solo dopo il suo sì."""
    from . import comandi_rapidi

    if not c:
        return False, ""
    if c[0] in PASSI_DI_SCENA:
        try:
            r = await _passo_in_piu(*c, ctx, nome, in_onda, frase)
        except Exception as e:  # noqa: BLE001
            log.warning("Passo «%s» della scena %s non riuscito: %s", passo, k, e)
            r = None
        if r and r != "permesso" and not str(r).startswith("NON FATTO"):
            return True, ""
        return False, " (non hai il permesso)" if r == "permesso" else {
            "muta_app": " (non sta suonando)", "volume_app": " (non sta suonando)", "obs": " (OBS è già aperto o non c'è)", "aspetta_app": " (non si è aperto entro due minuti)"}.get(c[0], "")
    if c[0] == "telefono":  # una cosa del telefono: la fa l'app Android (solo per l'utente)
        from . import cellulare

        if getattr(ctx, "livello", "") != "proprietario":
            return False, " (il telefono lo comanda solo l'utente)"
        if not cellulare.collegato():
            return False, " (l'app del telefono non è collegata)"
        r = await cellulare.comanda(*passo_telefono(c[1]))
        return bool(r.get("ok")), ""
    try:
        r = await comandi_rapidi.esegui(*c, ctx=ctx)
    except Exception as e:  # noqa: BLE001
        log.warning("Passo «%s» della scena %s non riuscito: %s", passo, k, e)
        r = None
    if isinstance(r, dict):
        r = r.get("testo")
    if r and not str(r).startswith("NON FATTO") and "permesso" not in str(r):
        return True, ""
    return False, " (non hai il permesso)" if r and "permesso" in str(r) else ""


# --- Uscendo o andando a dormire: cosa è rimasto acceso? --------------------------------------------------------------
def _nome(d: dict) -> str:
    """«luce in soggiorno», «macchina del caffè in cucina»: si dice bene a voce."""
    return (d["nome"] + (f" in {d['stanza']}" if d.get("stanza") else "")).strip().lower()


async def rimasti_accesi(protocollo: str) -> tuple[list[dict], list[dict]]:
    """(luci e prese accese, serrande aperte: solo per la notte)."""
    from . import domotica

    if protocollo not in ("uscita", "notte") or not domotica.dispositivi():
        return [], []
    tutti = await domotica.elenco_con_stato()
    accesi = [d for d in tutti if d["tipo"] in ("luce", "presa") and d.get("raggiungibile") and d.get("acceso")]
    aperte = [d for d in tutti if protocollo == "notte" and d["tipo"] == "serranda" and d.get("raggiungibile")
              and (d.get("posizione") or 0) > 0]
    return accesi, aperte


async def porte_aperte(protocollo: str) -> list[dict]:
    """Uscendo o andando a dormire: porte, finestre e cancelli che i sensori dicono ancora aperti."""
    from . import domotica

    quali = [d for d in domotica.dispositivi() if d.get("misura") in ("porta", "finestra") or d["tipo"] == "varco"]
    if protocollo not in ("uscita", "notte") or not quali:
        return []
    return [d for d in await domotica.elenco_con_stato(quali) if d.get("raggiungibile") and (d.get("attivo") or d.get("aperto"))]


async def dopo_protocollo(protocollo: str, ctx) -> str:
    """Dopo «sto uscendo», «buonanotte», «sono tornato», «buongiorno»: la scena dell'utente per quel momento, se c'è;
    altrimenti (uscendo o a letto) chi è rimasto acceso, con la domanda «li spengo?» che aspetta il sì."""
    from . import domotica, permessi, strumenti

    if ctx is None:
        return ""
    if protocollo in scene():
        esito = await esegui(protocollo, ctx)
        return esito
    accesi, aperte = await rimasti_accesi(protocollo)
    accesi = [d for d in accesi if permessi.puo(ctx, domotica.CATEGORIA[d["tipo"]])]
    aperte = [d for d in aperte if permessi.puo(ctx, "serrande")]
    porte = await porte_aperte(protocollo) if permessi.puo(ctx, "varchi") else []
    nota = f"Attenzione, risulta ancora apert{'o' if len(porte) == 1 else 'i'}: {', '.join(_nome(d) for d in porte)}." if porte else ""
    if not accesi and not aperte:
        return nota

    def _lista(ds):
        nomi = [_nome(d) for d in ds]
        return nomi[0] if len(nomi) == 1 else ", ".join(nomi[:-1]) + " e " + nomi[-1]

    parti = []
    if accesi:
        parti.append(f"ancora acces{'o' if len(accesi) == 1 else 'i'}: {_lista(accesi)}.")
    if aperte:
        parti.append(f"{'Ancora' if accesi else 'ancora'} apert{'a' if len(aperte) == 1 else 'e'}: {_lista(aperte)}.")
    verbi = " e ".join(v for v, c in (("spengo", accesi), ("chiudo", aperte)) if c)
    domanda = (nota + " " if nota else "") + "Ah, " + " ".join(parti) + f" {verbi.capitalize()} tutto?"

    async def sistema():
        esiti = []
        for d in accesi:
            esiti.append(await domotica.comanda(d, "spegni"))
        for d in aperte:
            esiti.append(await domotica.comanda(d, "chiudi"))
        riusciti = sum(1 for e in esiti if e is True)
        return (f"Fatto: {riusciti} su {len(esiti)}." if riusciti < len(esiti) else
                ("Spento" if accesi and not aperte else "Chiuso" if aperte and not accesi else "Fatto") + ", tutto a posto.")

    strumenti._attesa(ctx, f"{verbi}: {_lista(accesi + aperte)}", sistema)
    return domanda
