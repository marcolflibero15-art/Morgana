"""Quando una cosa è importante, quanto lo è: scritta e basta, detta a voce, o una chiamata sul telefono.

La maggior parte di quello che arriva non deve disturbare. Morgana chiama solo se l'utente non è al PC e:
- gli scrive (o lo cerca) una persona che ha scelto lui: «chiamami se mi scrive mamma», «se mi cerca il capo, anche di
  notte»;
- un messaggio privato dice che è urgente («chiamami subito», «è successo un incidente»), o la stessa persona ha chiamato
  due volte in un quarto d'ora;
- un'email importante e sicura scade oggi o domani, o una persona ci ha scritto «urgente», o un appuntamento di oggi o
  domani è stato annullato o spostato.
Se non risponde entro due minuti, resta il messaggio. Al PC basta la voce; in partita, il messaggio sul telefono.

Non chiama mai per una possibile truffa, per i gruppi, per la pubblicità, né di notte o in «non disturbare» (solo le
persone per cui l'utente l'ha chiesto, e le emergenze di notte se «non disturbare» è spento). Al massimo una chiamata
ogni 10 minuti e 6 al giorno. L'utente decide: urgenze (di partenza), solo le persone scelte, mai.
"""
import asyncio
import json
import logging
import re
import time
from datetime import datetime

from . import config, memoria

log = logging.getLogger("morgana.urgenze")
MODI = {"urgenze": "per le urgenze e per le persone che scegli tu", "scelti": "solo per le persone che scegli tu",
        "mai": "mai: le cose importanti te le scrivo"}
NIENTE, AVVISO, CHIAMATA = 0, 2, 3
ATTESA_RISPOSTA = 120  # secondi per rispondere, prima del messaggio
PAUSA = 10 * 60  # tra una chiamata e l'altra
AL_GIORNO = 6

EMERGENZA = re.compile(
    r"\bemergenza\b|\bincidente\b|\bospedale\b|pronto soccorso|\bambulanza\b|\b118\b|\b112\b|carabinieri|"
    r"(è|e'|e) (successo|successa|accaduto|accaduta) (un|una|qualcosa|una cosa)|\bsto male\b|sta male|si (è|e'|e) (fatt[oa] male|sentit[oa] male)|"
    r"\baiuto\s*!|\bsos\b|allagat|\bincendio\b|\bladri\b|rubat[oa]", re.I)
URGENTE = re.compile(
    r"\burgent(e|i|issimo|issima)\b|\burgenza\b|(ri)?chiamami (subito|appena|ora|adesso|il prima|immediatamente|per favore|è|e')|"
    r"rispondi(mi)? (subito|appena|al telefono|per favore|ti prego)|appena (puoi|leggi|vedi).{0,20}(chiama|rispond|scriv)|"
    r"devo (parlarti|dirti).{0,20}(subito|urgent|importante|grave)|(è|e') (molto |davvero )?importante\b|importantissim|"
    r"dove sei\s*\?{2,}|perch[eé] non rispondi|vieni subito|corri (qui|a casa|subito)", re.I)
NON_URGENTE = re.compile(
    r"(non (è|e'|c'è|sono|ho)|niente( di)?|nulla di|nessun\w*|senza) (una |così |tanta |alcuna |particolare |nulla di |niente di )?"
    r"(urgent|urgenza|fretta|important|grave)|con calma|quando (vuoi|hai tempo|puoi)|\bscherz", re.I)
VARIAZIONE = re.compile(r"(annullat|cancellat|spostat|rinviat|anticipat|posticipat|ritardo|sospes|modificat|variazione)", re.I)
APPUNTAMENTO = re.compile(r"\bvolo\b|\btreno\b|appuntamento|visita|\besame\b|appello|lezion|riunion|udienza|colloquio|prenotazion|"
                          r"\bconcerto\b|partenza", re.I)
GRUPPO = re.compile(r"^\s*[A-ZÀ-Ý~][\w .'’~-]{1,30}:\s")  # in un gruppo il testo comincia con chi scrive: «Luca: arrivo»


# --- Le scelte dell'utente ------------------------------------------------------------------------------------------------
def impostazioni() -> dict:
    try:
        d = json.loads(memoria.leggi("urgenze") or "{}")
    except ValueError:
        d = {}
    persone = [{"nome": str(p["nome"])[:40], "notte": bool(p.get("notte"))} for p in d.get("persone") or [] if isinstance(p, dict) and p.get("nome")]
    return {"chiama": d.get("chiama") if d.get("chiama") in MODI else "urgenze", "persone": persone}


def _salva(d: dict):
    memoria.imposta("urgenze", json.dumps(d, ensure_ascii=False))


def spente() -> bool:
    return impostazioni()["chiama"] == "mai"


def imposta(chiama: str) -> dict:
    d = impostazioni()
    if chiama in MODI and chiama != d["chiama"]:
        d["chiama"] = chiama
        _salva(d)
        from . import scadenze

        scadenze.riallinea()  # l'ultimo avviso di una scadenza è una chiamata, se le vuole
    return impostazioni()


def _nome_pulito(chi: str) -> str:
    chi = re.sub(r"\s+", " ", re.sub(r"[«»\"!?.,]", "", chi or "")).strip()
    return re.sub(r"^(il |la |lo |l'|mio |mia |il mio |la mia |da |di )+", "", chi, flags=re.I).strip()[:40]


def scegli(chi: str, notte: bool | None = None) -> str:
    """«Chiamami se mi scrive mamma»."""
    nome = _nome_pulito(chi)
    if len(nome) < 2:
        return "NON FATTO: manca chi. Chiedigli il nome, come ce l'ha salvato in rubrica."
    d = impostazioni()
    gia = next((p for p in d["persone"] if p["nome"].lower() == nome.lower()), None)
    if gia:
        gia["notte"] = gia["notte"] if notte is None else bool(notte)
    else:
        d["persone"] = (d["persone"] + [{"nome": nome[0].upper() + nome[1:], "notte": bool(notte)}])[-30:]
    if d["chiama"] == "mai":
        d["chiama"] = "scelti"
    _salva(d)
    from . import telefono_push

    manca = "" if telefono_push.attivo() else (" Il telefono però non è ancora collegato: finché non lo è te lo dico a voce "
                                               "qui (si collega da 📲 Telefono).")
    return (f"D'accordo: se {nome} ti scrive o ti cerca e non sei al PC, ti chiamo"
            f"{', anche di notte' if (notte or (gia and gia['notte'])) else ''}. Il nome deve essere come in rubrica.{manca}")


def togli(chi: str) -> str:
    nome, d = _nome_pulito(chi).lower(), impostazioni()
    restano = [p for p in d["persone"] if not (nome and (nome in p["nome"].lower() or p["nome"].lower() in nome))]
    if len(restano) == len(d["persone"]):
        return "Quella persona non era tra quelle per cui ti chiamo."
    _salva({**d, "persone": restano})
    return "Va bene: per lei non ti chiamo più."


def a_parole() -> str:
    d = impostazioni()
    persone = ", ".join(p["nome"] + (" (anche di notte)" if p["notte"] else "") for p in d["persone"])
    return f"Ti chiamo {MODI[d['chiama']]}. " + (f"Persone scelte: {persone}." if persone else "Persone scelte: nessuna ancora.")


def persona_scelta(mittente: str) -> dict | None:
    m = (mittente or "").strip().lower()
    # la parola intera: «Anna» non è «Marianna»
    return next((p for p in impostazioni()["persone"] if re.search(rf"(?<!\w){re.escape(p['nome'].lower())}(?!\w)", m)), None) if m else None


# --- Quanto è importante ---------------------------------------------------------------------------------------------------
def urgente(testo: str) -> bool:
    return bool((EMERGENZA.search(testo or "") or URGENTE.search(testo or "")) and not NON_URGENTE.search(testo or ""))


def grado(tipo: str, mittente: str, testi: list[str], email: dict | None = None) -> tuple[int, str]:
    """(NIENTE, AVVISO o CHIAMATA, il perché da dire). `email`: il giudizio di posta.classifica, con «scadenza» se c'è."""
    from . import posta, truffe

    testo = " ".join(testi)
    if tipo == "email":
        e = email or {}
        if e.get("sospetta") or e.get("riservata") or e.get("livello") == "non_importante":
            return NIENTE, ""
        if persona_scelta(mittente):
            return CHIAMATA, "ti ha scritto un'email"
        if e.get("livello") != "importante":
            return NIENTE, ""
        s = e.get("scadenza")
        if s and (s["giorno"] - datetime.now().date()).days <= 1:
            return CHIAMATA, f"ti ha mandato un'email con una scadenza {'oggi' if s['giorno'] == datetime.now().date() else 'domani'}"
        if e.get("gruppo") in ("privata", "lavoro") and urgente(testo):
            return CHIAMATA, "ti ha scritto un'email urgente"
        if VARIAZIONE.search(testo) and APPUNTAMENTO.search(testo) and re.search(r"\b(oggi|domani|stasera|domattina)\b", testo, re.I):
            return CHIAMATA, "ti ha avvisato che è cambiato un appuntamento di oggi o domani"
        return AVVISO, ""
    if truffe.messaggio(mittente, testo):
        return AVVISO, ""
    if tipo == "chiamata":
        if persona_scelta(mittente):
            return CHIAMATA, "ti ha cercato al telefono"
        from . import arrivi

        volte = len(arrivi.ultimi(20, "chiamata", mittente, time.time() - 15 * 60))
        if volte >= 2 and not posta.PAROLE_AZIENDA.search(mittente):
            return CHIAMATA, f"ti ha chiamato {volte} volte"
        return AVVISO, ""
    if persona_scelta(mittente):
        return CHIAMATA, "ti ha scritto"
    # un gruppo o un'azienda che scrive «urgente» non vale una chiamata; un numero senza nome nemmeno
    if GRUPPO.match(testi[0] if testi else "") or posta.PAROLE_AZIENDA.search(mittente) or truffe.NUMERO_SCONOSCIUTO.fullmatch(mittente.strip()):
        return AVVISO, ""
    return (CHIAMATA, "ti ha scritto una cosa urgente") if urgente(testo) else (AVVISO, "")


# --- Farsi sentire -----------------------------------------------------------------------------------------------------------
def _fatte() -> list[dict]:
    try:
        return [f for f in json.loads(memoria.leggi("urgenze_fatte") or "[]") if time.time() - f.get("quando", 0) < 86400]
    except ValueError:
        return []


def puo_chiamare(persona: dict | None = None, emergenza: bool = False, chiave: str = "", adesso: datetime | None = None) -> bool:
    """Adesso il telefono può squillare per questa cosa?"""
    from . import cellulare, telefono_push, utilita

    modo, adesso = impostazioni()["chiama"], adesso or datetime.now()
    if modo == "mai" or (modo == "scelti" and not persona) or not telefono_push.attivo():
        return False
    if telefono_push.in_chiamata() or cellulare.in_guida():  # ci sta già parlando; o guida, e i messaggi glieli legge
        return False
    zitta = utilita.in_silenzio("", adesso)
    if (zitta or not 7 <= adesso.hour < 23) and not (persona and persona.get("notte")) and not (emergenza and not zitta):
        return False
    fatte = _fatte()
    if chiave and any(f.get("chiave") == chiave and time.time() - f["quando"] < 30 * 60 for f in fatte):
        return False
    return len(fatte) < AL_GIORNO and not any(time.time() - f["quando"] < PAUSA for f in fatte)


async def chiama_e_aspetta(frase: str, ricorda: str | None = None) -> bool | None:
    """Il telefono squilla. True se ha risposto, False se no, None se non è arrivata a nessun telefono."""
    from . import telefono_push

    ident = await telefono_push.chiama(frase, ricorda)
    if not ident:
        return None
    fine = time.time() + ATTESA_RISPOSTA
    while time.time() < fine:
        await asyncio.sleep(min(5, ATTESA_RISPOSTA))
        if telefono_push.risposto(ident):
            return True
    return False


async def raggiungi(frase: str, scritto: str, chiave: str = "", ricorda: str | None = None) -> str:
    """Una chiamata, e se non risponde il messaggio: "risposto", "messaggio" o "" (telefono non raggiungibile)."""
    from . import telefono_push

    memoria.imposta("urgenze_fatte", json.dumps((_fatte() + [{"chiave": chiave[:80], "quando": time.time()}])[-40:], ensure_ascii=False))
    esito = await chiama_e_aspetta(frase, ricorda)
    log.info("Chiamata per una cosa importante: %s", {True: "ha risposto", False: "non ha risposto", None: "telefono non raggiunto"}[esito])
    if esito:
        return "risposto"
    ok = await telefono_push.invia(("📞 Ti ho chiamato. " if esito is False else "❗ ") + scritto, "importante", forza=True)
    return "messaggio" if ok else ""


def frase_chiamata(mittente: str, perche: str, testi: list[str], dove: str = "") -> str:
    """Quello che dice appena rispondi: chi, perché e (se è un messaggio) cosa ha scritto."""
    cosa = " ".join(t.strip() for t in testi if t.strip())[:220]
    return (f"Ciao {config.NOME_UTENTE}, ti chiamo perché {mittente} {perche}{f' su {dove}' if dove else ''}"
            + (f": «{cosa}»." if cosa else "."))
