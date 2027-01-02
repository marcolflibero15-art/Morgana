"""La posta di Gmail letta davvero, senza password: un piccolo script nell'account Google dell'utente (Google Apps
Script, gratuito) legge la casella e la passa solo a chi conosce la sua parola segreta. Morgana sul PC e l'app del
telefono (anche a PC spento) chiedono le email recenti, le dividono tra importanti e no, e leggono il testo di una
sola quando serve. Lo script legge e basta: non manda, non cancella, non sposta e non segna come lette le email.

Si collega una volta dalla schermata 🔑 Chiavi: «📋 Copia il codice» (con la parola segreta di questo PC), lo si incolla
in script.new, lo si pubblica come «App web» e si incolla qui l'indirizzo che finisce con /exec. L'indirizzo e la
parola stanno in impostazioni.txt (GMAIL_SCRIPT, GMAIL_PAROLA) come le altre chiavi: mai nei registri.
"""
import json
import logging
import re
import secrets
import time
from datetime import datetime

import httpx

from . import config

log = logging.getLogger("morgana.posta_gmail")

SCRIPT = """// Morgana · posta Gmail
// Legge la tua posta Gmail e la passa soltanto a chi conosce la parola segreta qui sotto (Morgana).
// Legge e basta: non manda, non cancella, non sposta e non segna come lette le email.
var PAROLA = '__PAROLA__';
var CATEGORIE = ['promotions', 'social', 'updates', 'forums'];

function doGet(e) {
  var p = (e && e.parameter) || {};
  if (!p.t || p.t !== PAROLA) return risposta({ ok: false, errore: 'parola' });
  try {
    return risposta(p.id ? leggi(p.id) : elenco(p));
  } catch (err) {
    return risposta({ ok: false, errore: String((err && err.message) || err).slice(0, 300) });
  }
}

function risposta(dati) {
  return ContentService.createTextOutput(JSON.stringify(dati)).setMimeType(ContentService.MimeType.JSON);
}

function numero(valore, predefinito, minimo, massimo) {
  var n = parseInt(valore, 10);
  if (isNaN(n)) n = predefinito;
  return Math.min(Math.max(n, minimo), massimo);
}

function io() {
  try { return String(Session.getEffectiveUser().getEmail() || '').toLowerCase(); } catch (e) { return ''; }
}

function anteprima(testo) {
  return String(testo || '').replace(/\\s+/g, ' ').trim().slice(0, 240);
}

function elenco(p) {
  var giorni = numero(p.giorni, 2, 1, 30), quanti = numero(p.quanti, 30, 1, 60);
  var ricerca = 'in:inbox newer_than:' + giorni + 'd';
  if (p.cerca) ricerca += ' ' + String(p.cerca).slice(0, 200);
  if (p.non_lette === '1') ricerca += ' is:unread';
  var discussioni = GmailApp.search(ricerca, 0, quanti);
  var categoria = {};
  CATEGORIE.forEach(function (c) {
    GmailApp.search(ricerca + ' category:' + c, 0, quanti).forEach(function (t) { categoria[t.getId()] = c; });
  });
  var tutti = discussioni.length ? GmailApp.getMessagesForThreads(discussioni) : [];
  var mio = io();
  var email = discussioni.map(function (t, i) {
    var messaggi = tutti[i] || [];
    var m = messaggi[messaggi.length - 1];
    for (var k = messaggi.length - 1; k >= 0; k--) {
      if (!mio || String(messaggi[k].getFrom()).toLowerCase().indexOf(mio) < 0) { m = messaggi[k]; break; }
    }
    var lista = '', ultima = messaggi[messaggi.length - 1];
    try { lista = m.getHeader('List-Unsubscribe') || ''; } catch (e) { lista = ''; }
    return {
      id: m.getId(), da: m.getFrom(), oggetto: m.getSubject(), data: m.getDate().getTime(),
      anteprima: anteprima(m.getPlainBody()), non_letta: t.isUnread(), importante: t.isImportant(),
      stella: t.hasStarredMessages(), categoria: categoria[t.getId()] || 'principale', newsletter: !!lista,
      messaggi: messaggi.length, mia_ultima: !!mio && String(ultima.getFrom()).toLowerCase().indexOf(mio) >= 0,
      disiscrivi: (String(lista).match(/<(https:[^>]+)>/) || [])[1] || ''
    };
  });
  return { ok: true, versione: 2, giorni: giorni, email: email };
}

function leggi(id) {
  var m = GmailApp.getMessageById(String(id));
  if (!m) return { ok: false, errore: 'non trovata' };
  var allegati = [];
  try { allegati = m.getAttachments().slice(0, 10).map(function (a) { return a.getName(); }); } catch (e) { allegati = []; }
  return {
    ok: true, versione: 1, id: m.getId(), da: m.getFrom(), a: m.getTo(), oggetto: m.getSubject(),
    data: m.getDate().getTime(), testo: String(m.getPlainBody() || '').slice(0, 8000), allegati: allegati
  };
}
"""

INDIRIZZO = re.compile(r"https://script\.google\.com/(?:a/[\w.-]+/)?macros/s/[\w-]{20,}/exec")

# --- Importante o no: lo decide posta.classifica (le regole dell'utente prima di tutto), lo stesso giudizio delle email
# arrivate dalle notifiche; Gmail aggiunge la stella (sempre importante) e il segno «newsletter» (un avviso qualsiasi
# di una lista d'iscrizione non lo è). L'app del telefono ha la stessa cosa in telefono.js (postaClassifica).
def collegata() -> bool:
    return bool(INDIRIZZO.fullmatch(config.env("GMAIL_SCRIPT")) and config.env("GMAIL_PAROLA"))


def parola() -> str:
    """La parola segreta di questo PC (si crea la prima volta e si salva in impostazioni.txt)."""
    esistente = config.env("GMAIL_PAROLA")
    if esistente:
        return esistente
    from . import chiavi

    nuova = secrets.token_urlsafe(24)
    chiavi.salva({"GMAIL_PAROLA": nuova})
    return nuova


def codice() -> str:
    return SCRIPT.replace("__PAROLA__", parola())


def giudica(e: dict, regole: dict | None = None, noti: set | None = None, tuoi: dict | None = None) -> dict:
    """{"livello", "genere", "gruppo", "riservata", "punti", "mittente", "indirizzo"} per un'email dello script (posta.classifica
    legge da sé «da», «categoria», «stella», «importante» e «newsletter»; una stella messa da lui vince sempre)."""
    from . import posta

    nome, indirizzo = posta.separa(str(e.get("da") or ""))
    nome, indirizzo = nome[:80], indirizzo[:120]
    g = posta.classifica({**e, "mittente": nome, "indirizzo": indirizzo}, regole, noti, tuoi)
    if e.get("stella") and g.get("livello") != "importante" and g.get("genere") != "regola tua" \
            and not g.get("riservata") and not g.get("sospetta"):
        g = {**g, "livello": "importante", "genere": "con la stella", "gruppo": "avvisi" if g["gruppo"] == "inutile" else g["gruppo"]}
    return {**g, "mittente": nome, "indirizzo": indirizzo}


async def recenti(giorni: int = 1, quanti: int = 20, non_lette: bool = True) -> list[dict]:
    """Le email così come le dà lo script ({"id", "da", "oggetto", "data", "anteprima", "non_letta", "importante",
    "stella", "categoria", "newsletter"}), le più nuove prima; [] se non è collegata o non risponde."""
    if not collegata():
        return []
    dati = await _chiedi({"giorni": max(1, min(int(giorni or 1), 30)), "quanti": max(1, min(int(quanti or 20), 60)),
                          "non_lette": "1" if non_lette else ""})
    if not dati.get("ok"):
        log.info("Posta Gmail non letta: %s", dati.get("errore"))
        return []
    return [e for e in dati.get("email") or [] if isinstance(e, dict) and e.get("id")]


def _quando(ms) -> str:
    try:
        d = datetime.fromtimestamp(float(ms) / 1000)
    except (TypeError, ValueError, OSError):
        return ""
    oggi = datetime.now().date()
    if d.date() == oggi:
        return f"oggi {d:%H:%M}"
    if (oggi - d.date()).days == 1:
        return f"ieri {d:%H:%M}"
    giorni = ["lun", "mar", "mer", "gio", "ven", "sab", "dom"]
    return f"{giorni[d.weekday()]} {d:%d/%m %H:%M}"


def _giudicate(dati: dict) -> list[dict]:
    """Le email dello script, dalla più nuova, ognuna con il suo giudizio e il suo orario a parole."""
    from . import posta

    email = sorted((e for e in dati.get("email") or [] if isinstance(e, dict) and e.get("id")), key=lambda e: -(e.get("data") or 0))
    r, noti, tuoi = posta.regole(), posta.contatti_noti(), posta.gruppi_tuoi()
    return [{**{k: e.get(k) for k in ("id", "oggetto", "anteprima", "mia_ultima", "disiscrivi")}, "quando": _quando(e.get("data")),
             "da_leggere": bool(e.get("non_letta")), **giudica(e, r, noti, tuoi)} for e in email]


def a_parole(dati: dict, giorni: int, cerca: str = "", gruppo: str = "") -> str:
    """Per il cervello: le email divise per tipo e importanza (posta.dividi), numerate per «leggimi la 2» e per «la 2 non
    è importante». `gruppo`: solo le private, solo quelle di lavoro… o «da_rispondere»."""
    from . import memoria, posta

    voci = _giudicate(dati)
    filtro = f" su «{cerca}»" if cerca else ""
    if not voci:
        memoria.imposta("posta_ultime", "[]")
        posta.ultima_scheda = None
        return f"Nella posta di Gmail{filtro} non c'è nessuna email negli ultimi {giorni} giorni (casella principale)."
    conta = {n: sum(1 for v in voci if v["livello"] == n) for n in posta.LIVELLI}
    righe = [f"Posta Gmail{filtro}, ultimi {giorni} giorni: {len(voci)} email ({sum(v['da_leggere'] for v in voci)} da leggere): "
             f"{conta['importante']} importanti, {conta['normale']} normali, {conta['non_importante']} non importanti."]
    if gruppo == "da_rispondere" and all(v.get("mia_ultima") is None for v in voci):
        return ("NON FATTO: per sapere a chi non ha ancora risposto serve il codice nuovo dello script di Gmail: ⚙️ Impostazioni → ❓ Tutorial "
                "→ 🔑 Chiavi → Gmail → «📋 Copia il codice», incollarlo al posto di quello di prima, e pubblicare una nuova versione.")
    divise = posta.dividi(voci, gruppo)
    if gruppo and not divise:
        divise = ["Nessuna email che aspetta una sua risposta." if gruppo == "da_rispondere" else
                  f"Nessuna email di questo tipo ({posta.GRUPPI[gruppo][0]}) in questi giorni."]
    return "\n".join(righe + divise)[:3600]


async def _chiedi(parametri: dict, indirizzo: str = "", segreta: str = "", attesa: float = 30) -> dict:
    """Una domanda allo script: il JSON che risponde, oppure {"ok": False, "errore": …} (mai eccezioni)."""
    indirizzo = indirizzo or config.env("GMAIL_SCRIPT")
    segreta = segreta or config.env("GMAIL_PAROLA")
    if not INDIRIZZO.fullmatch(indirizzo or ""):
        return {"ok": False, "errore": "indirizzo"}
    try:
        async with httpx.AsyncClient(timeout=attesa, follow_redirects=True) as c:
            r = await c.get(indirizzo, params={"t": segreta, **{k: v for k, v in parametri.items() if v not in (None, "")}})
    except httpx.HTTPError as e:
        log.info("Script della posta non raggiunto: %s", type(e).__name__)
        return {"ok": False, "errore": "rete"}
    if r.status_code == 404:
        return {"ok": False, "errore": "non trovato"}
    try:
        dati = r.json()
    except ValueError:
        # una pagina invece del JSON: di solito quella di accesso di Google («Chi ha accesso» non è «Chiunque»)
        return {"ok": False, "errore": "accesso" if r.status_code in (200, 401, 403) else f"http {r.status_code}"}
    return dati if isinstance(dati, dict) else {"ok": False, "errore": "risposta strana"}


SPIEGAZIONI = {
    "indirizzo": "Deve essere l'indirizzo dell'app web: comincia con https://script.google.com/macros/s/ e finisce con /exec.",
    "parola": "Lo script risponde, ma con un'altra parola segreta: ricopia il codice con «📋 Copia il codice», incollalo "
              "al posto di quello di prima e salva; poi «Esegui il deployment» → «Gestisci deployment» → ✏️ → Versione "
              "«Nuova versione» → «Esegui il deployment».",
    "accesso": "Lo script chiede di accedere: nel deployment, a «Chi ha accesso» va scelto «Chiunque» (lo protegge la "
               "parola segreta).",
    "non trovato": "Indirizzo non trovato: copia l'URL dell'app web (finisce con /exec), non quello dell'editor.",
}


def spiega(errore: str) -> str:
    if errore in SPIEGAZIONI:
        return SPIEGAZIONI[errore]
    if errore == "rete":
        return "Non riesco a raggiungere Google adesso: manca internet?"
    return (f"Lo script ha risposto con un errore («{str(errore)[:150]}»). Di solito manca il permesso di leggere la "
            "posta: nell'editor premi ▶ «Esegui» una volta e consenti l'accesso, poi riprova.")


async def prova(indirizzo: str) -> tuple[str, str]:
    """Per la schermata delle chiavi: («valida» | «non valida» | «non verificata», spiegazione)."""
    if not INDIRIZZO.fullmatch(indirizzo or ""):
        return "non valida", SPIEGAZIONI["indirizzo"]
    if not config.env("GMAIL_PAROLA"):
        return "non valida", "Prima premi «📋 Copia il codice» qui sotto e incollalo nello script: dentro c'è la parola segreta."
    dati = await _chiedi({"giorni": 1, "quanti": 1}, indirizzo=indirizzo, attesa=40)
    if dati.get("ok"):
        return "valida", "✓ Gmail collegata: adesso leggo la tua posta, anche dal telefono."
    errore = str(dati.get("errore") or "")
    return ("non verificata" if errore == "rete" else "non valida"), spiega(errore)


async def elenco(giorni: int = 2, quanti: int = 30, cerca: str = "", non_lette: bool = False, gruppo: str = "") -> str:
    """Le email recenti, già divise per tipo e importanza (testo per il cervello). `gruppo` «pulizia»: chi manda più
    email inutili nell'ultimo mese."""
    giorni = max(1, min(int(giorni or 2), 30))
    quanti = max(1, min(int(quanti or 30), 60))
    inizio = time.monotonic()
    dati = await _chiedi({"giorni": giorni, "quanti": quanti, "cerca": (cerca or "").strip()[:200],
                          "non_lette": "1" if non_lette else ""})
    if not dati.get("ok"):
        log.info("Posta Gmail non letta: %s", dati.get("errore"))
        return f"NON FATTO: non riesco a leggere la posta di Gmail. {spiega(str(dati.get('errore') or ''))}"
    log.info("Posta Gmail: %d email in %.1f s", len(dati.get("email") or []), time.monotonic() - inizio)
    if gruppo == "pulizia":
        from . import posta

        return posta.pulizia(_giudicate(dati))
    return a_parole(dati, int(dati.get("giorni") or giorni), (cerca or "").strip(), gruppo)


def _trova(numero=None, cerca: str = "") -> dict | None:
    """Nell'ultimo elenco detto (solo quelle lette dallo script hanno l'id)."""
    from . import posta

    ultime = [e for e in posta.ultime() if isinstance(e, dict) and e.get("id")]
    if numero:
        try:
            i = int(numero) - 1
        except (TypeError, ValueError):
            i = -1
        if 0 <= i < len(ultime):
            return ultime[i]
    cerca = (cerca or "").strip().lower()
    if cerca:
        for e in ultime:
            if cerca in f"{e.get('mittente') or ''} {e.get('indirizzo') or ''} {e.get('oggetto') or ''}".lower():
                return e
    return None


async def testo(numero=None, cerca: str = "") -> str:
    """Il testo intero di UNA email: dall'ultimo elenco (numero, mittente o oggetto), se no la si cerca nella casella."""
    e = _trova(numero, cerca)
    if not e and (cerca or "").strip():
        chiave = (cerca or "").strip()
        dati = await _chiedi({"giorni": 30, "quanti": 1, "cerca": f"from:({chiave})" if len(chiave.split()) <= 3 else chiave})
        if not dati.get("ok"):
            return f"NON FATTO: non riesco a leggere la posta di Gmail. {spiega(str(dati.get('errore') or ''))}"
        trovate = dati.get("email") or []
        e = trovate[0] if trovate else None
    if not e:
        return ("NON FATTO: non so quale email: chiedi all'utente chi l'ha mandata o di cosa parla (oppure prima "
                "guarda l'elenco con azione controlla).")
    dati = await _chiedi({"id": e["id"]})
    if not dati.get("ok"):
        return f"NON FATTO: non riesco ad aprire quell'email. {spiega(str(dati.get('errore') or ''))}"
    corpo = re.sub(r"\n{3,}", "\n\n", str(dati.get("testo") or "")).strip()[:3000]
    allegati = ", ".join(dati.get("allegati") or [])
    return (f"Email da {dati.get('da')} · {_quando(dati.get('data'))} · oggetto «{dati.get('oggetto') or ''}»"
            f"{' · allegati: ' + allegati if allegati else ''}\n\n{corpo or '(senza testo)'}")
