"""Memoria a lungo termine di Morgana (database SQLite nella cartella dati).

Qui vive l'auto-apprendimento: fatti sull'utente, lezioni dai feedback,
abitudini (per l'apprendimento predittivo), umore, profili vocali.
"""
import contextlib
import contextvars
import re
import sqlite3
import threading
import time
from datetime import datetime

from . import config, riservato

_DB = config.DATI / "morgana.db"
_lock = threading.Lock()
_conn = sqlite3.connect(_DB, check_same_thread=False)
_conn.row_factory = sqlite3.Row


def _parti_nuove():
    """Le tabelle e colonne aggiunte dopo (anche su un database che non è passato da inizializza(), come quello di
    un altro programma o di una copia)."""
    _conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS cancellati (tipo TEXT, chiave TEXT, quando REAL, PRIMARY KEY (tipo, chiave));
        CREATE TABLE IF NOT EXISTS cambi_telefono (id TEXT PRIMARY KEY, quando REAL);
        CREATE TABLE IF NOT EXISTS fatti_archiviati (id INTEGER PRIMARY KEY, testo TEXT, categoria TEXT, creato REAL,
                                                     motivo TEXT, archiviato REAL);
        """
    )
    colonne = {r["name"] for r in _conn.execute("PRAGMA table_info(voci_campioni)")}
    if colonne and "fonte" not in colonne:  # «pc» (il microfono del PC) o «telefono» (le frasi dal telefono collegato)
        _conn.execute("ALTER TABLE voci_campioni ADD COLUMN fonte TEXT DEFAULT 'pc'")
    _conn.commit()


def _esegui(sql, parametri=(), uno=False, tutti=False):
    with _lock:
        try:
            cur = _conn.execute(sql, parametri)
        except sqlite3.OperationalError as e:
            if not re.search(r"no such (table: (cancellati|cambi_telefono|fatti_archiviati)|column: fonte)", str(e)):
                raise
            _parti_nuove()
            cur = _conn.execute(sql, parametri)
        if uno:
            return cur.fetchone()
        if tutti:
            return cur.fetchall()
        _conn.commit()
        return cur.lastrowid


def inizializza():
    with _lock:
        _conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS fatti (id INTEGER PRIMARY KEY, testo TEXT UNIQUE, categoria TEXT, creato REAL);
            CREATE TABLE IF NOT EXISTS cronologia (id INTEGER PRIMARY KEY, canale TEXT, ruolo TEXT, testo TEXT, parlante TEXT, ts REAL);
            CREATE TABLE IF NOT EXISTS uso (id INTEGER PRIMARY KEY, azione TEXT, ts REAL, giorno TEXT, ora INTEGER);
            CREATE TABLE IF NOT EXISTS lezioni (id INTEGER PRIMARY KEY, testo TEXT UNIQUE, creato REAL);
            CREATE TABLE IF NOT EXISTS feedback (id INTEGER PRIMARY KEY, voto INTEGER, domanda TEXT, risposta TEXT, ts REAL);
            CREATE TABLE IF NOT EXISTS impostazioni (chiave TEXT PRIMARY KEY, valore TEXT);
            CREATE TABLE IF NOT EXISTS umore (id INTEGER PRIMARY KEY, valore INTEGER, nota TEXT, ts REAL);
            CREATE TABLE IF NOT EXISTS voci (nome TEXT PRIMARY KEY, livello TEXT, impronta BLOB, creato REAL);
            CREATE TABLE IF NOT EXISTS impegni (id INTEGER PRIMARY KEY, testo TEXT, quando REAL, avvisato INTEGER DEFAULT 0, creato REAL);
            CREATE TABLE IF NOT EXISTS liste (id INTEGER PRIMARY KEY, lista TEXT, voce TEXT, creato REAL);
            CREATE TABLE IF NOT EXISTS voci_campioni (id INTEGER PRIMARY KEY, nome TEXT, impronta BLOB, creato REAL);
            CREATE TABLE IF NOT EXISTS voci_nuove (id INTEGER PRIMARY KEY, impronta BLOB, volte INTEGER, ultimo REAL,
                                                   chiesto INTEGER DEFAULT 0, esempio TEXT);
            CREATE TABLE IF NOT EXISTS lol_partite (id INTEGER PRIMARY KEY, ts REAL, campione TEXT, risultato TEXT,
                                                    kills INTEGER, deaths INTEGER, assists INTEGER, cs INTEGER,
                                                    durata INTEGER, modo TEXT);
            CREATE TABLE IF NOT EXISTS spese (id INTEGER PRIMARY KEY, ts REAL, importo REAL, categoria TEXT,
                                              descrizione TEXT);
            CREATE TABLE IF NOT EXISTS concentrazione (id INTEGER PRIMARY KEY, inizio REAL, fine REAL, minuti REAL,
                                                       compito TEXT);
            CREATE TABLE IF NOT EXISTS diario (id INTEGER PRIMARY KEY, giorno TEXT, tipo TEXT, testo TEXT, ts REAL);
            CREATE TABLE IF NOT EXISTS diario_morgane (id TEXT PRIMARY KEY, da TEXT, tipo TEXT, testo TEXT, quando REAL);
            CREATE TABLE IF NOT EXISTS quiz (id INTEGER PRIMARY KEY, ts REAL, argomento TEXT, giuste REAL, totale INTEGER);
            """
        )
        colonne = {r["name"] for r in _conn.execute("PRAGMA table_info(impegni)")}
        if "ripeti" not in colonne:  # I promemoria che si ripetono («ogni lunedì alle 20 pallavolo»)
            _conn.execute("ALTER TABLE impegni ADD COLUMN ripeti TEXT DEFAULT ''")
        _conn.commit()
        _parti_nuove()
    _risposte_pulite()


# --- Le cancellazioni (per la memoria condivisa con il telefono) -------------------------------------------------------
# Quello che si cancella (un ricordo, una voce di una lista, un impegno) resta segnato qui per due mesi, con l'ora.
# Così una modifica fatta prima sul telefono senza PC («aggiungi il pane», arrivata dopo) non fa ricomparire una cosa
# che l'utente ha tolto più tardi sul PC: vale l'ultima decisione.
CANCELLATI_PER = 60 * 86400


def normalizza(testo: str) -> str:
    """Per confrontare due testi: minuscole, solo lettere e numeri, spazi singoli («Il pane!» = «il pane»)."""
    return " ".join(re.findall(r"\w+", (testo or "").lower()))


def segna_cancellato(tipo: str, chiave: str, quando: float | None = None):
    chiave = (chiave or "").strip()[:300]
    if not chiave:
        return
    _esegui("INSERT OR REPLACE INTO cancellati (tipo, chiave, quando) VALUES (?, ?, ?)",
            (tipo, chiave, quando or time.time()))


def cancellato_dopo(tipo: str, chiave: str, quando: float) -> bool:
    """La cosa è stata cancellata dopo `quando`? (l'ora in cui è stata fatta la modifica che vorrebbe rimetterla)"""
    riga = _esegui("SELECT quando FROM cancellati WHERE tipo = ? AND chiave = ?", (tipo, (chiave or "").strip()[:300]),
                   uno=True)
    return bool(riga and riga["quando"] > quando)


def pulisci_cancellati():
    _esegui("DELETE FROM cancellati WHERE quando < ?", (time.time() - CANCELLATI_PER,))
    _esegui("DELETE FROM cambi_telefono WHERE quando < ?", (time.time() - CANCELLATI_PER,))


def _chiave_lista(lista: str, voce: str) -> str:
    return f"{nome_lista(lista)}|{normalizza(voce)}"


# --- Le modifiche arrivate dal telefono: ognuna ha un suo nome, così se arriva due volte conta una volta sola --------
def cambio_applicato(ident: str) -> bool:
    return bool(ident) and _esegui("SELECT 1 FROM cambi_telefono WHERE id = ?", (ident[:64],), uno=True) is not None


def segna_cambi_applicati(idents: list[str]):
    adesso = time.time()
    for i in idents:
        if i:
            _esegui("INSERT OR IGNORE INTO cambi_telefono (id, quando) VALUES (?, ?)", (i[:64], adesso))


# --- Impostazioni -------------------------------------------------------------
def imposta(chiave: str, valore):
    _esegui("INSERT OR REPLACE INTO impostazioni (chiave, valore) VALUES (?, ?)", (chiave, str(valore)))


def leggi(chiave: str, predefinito=None):
    riga = _esegui("SELECT valore FROM impostazioni WHERE chiave = ?", (chiave,), uno=True)
    return riga["valore"] if riga else predefinito


# --- Impegni e promemoria (restano anche se Morgana si riavvia) ---------------------------
RIPETIZIONI = {"giorno": "ogni giorno", "feriali": "dal lunedì al venerdì", "settimana": "ogni settimana",
               "due_settimane": "ogni due settimane", "mese": "ogni mese", "anno": "ogni anno"}


def aggiungi_impegno(testo: str, quando: float, ripeti: str = "") -> int:
    """`ripeti`: una delle RIPETIZIONI («settimana»: ogni settimana lo stesso giorno alla stessa ora), o niente."""
    return _esegui("INSERT INTO impegni (testo, quando, avvisato, creato, ripeti) VALUES (?, ?, 0, ?, ?)",
                   (testo, quando, time.time(), ripeti if ripeti in RIPETIZIONI else ""))


def prossima_volta(quando: float, ripeti: str, dopo: float | None = None) -> float | None:
    """La volta successiva di un impegno che si ripete (dopo `dopo`, di solito adesso: se Morgana è rimasta spenta
    qualche giorno si salta alle volte future)."""
    from datetime import timedelta

    if ripeti not in RIPETIZIONI:
        return None
    d, dopo = datetime.fromtimestamp(quando), dopo or time.time()
    for _ in range(1000):
        if ripeti == "giorno":
            d += timedelta(days=1)
        elif ripeti == "feriali":
            d += timedelta(days=1)
            while d.weekday() >= 5:
                d += timedelta(days=1)
        elif ripeti in ("settimana", "due_settimane"):
            d += timedelta(weeks=1 if ripeti == "settimana" else 2)
        elif ripeti == "mese":
            m, a = (d.month % 12) + 1, d.year + (d.month == 12)
            g = d.day
            while True:  # il 31 di un mese che ne ha 30: l'ultimo giorno del mese
                try:
                    d = d.replace(year=a, month=m, day=g)
                    break
                except ValueError:
                    g -= 1
        else:
            try:
                d = d.replace(year=d.year + 1)
            except ValueError:  # 29 febbraio
                d = d.replace(year=d.year + 1, day=28)
        if d.timestamp() > dopo:
            return d.timestamp()
    return None


SEGNO_CHIAMATA = "📞 "  # un promemoria con questo davanti arriva sul telefono come una chiamata
SEGNO_SCADENZA = "⏳ "  # l'avviso di una scadenza (scadenze.py): non è un impegno a quell'ora, è un «ricordati»
SEGNO_COMPITO = "🤖 "  # un «compito programmato»: a quell'ora Morgana FA la richiesta (meteo e notizie, un controllo…)


def impegno_con_chiamata(testo: str) -> tuple[str, bool]:
    """(testo senza il segno, se va fatto come chiamata sul telefono)."""
    return (testo[len(SEGNO_CHIAMATA):], True) if testo.startswith(SEGNO_CHIAMATA) else (testo, False)


def e_scadenza(testo: str) -> bool:
    return impegno_con_chiamata(testo)[0].startswith(SEGNO_SCADENZA)


def e_timer(testo: str) -> bool:
    return testo.startswith("il timer di ")


def impegni_tra(da: float, a: float, timer: bool = False) -> list[dict]:
    """Gli impegni in un intervallo di tempo; i timer («il timer di 10 minuti è finito») solo se richiesti."""
    righe = _esegui("SELECT id, testo, quando, ripeti FROM impegni WHERE quando >= ? AND quando < ? ORDER BY quando",
                    (da, a), tutti=True)
    return [dict(r) for r in righe if timer or not e_timer(r["testo"])]


def impegni_suoi(da: float, a: float) -> list[dict]:
    """Come impegni_tra, senza i compiti programmati (li fa Morgana) e senza gli avvisi delle scadenze (scadenze.py)."""
    return [i for i in impegni_tra(da, a) if not i["testo"].startswith(SEGNO_COMPITO) and not e_scadenza(i["testo"])]


def _parole_impegno(testo: str) -> set[str]:
    """Le parole che contano di un impegno: «📞 Pallavolo (fino alle 23:00)» → {«pallavolo»}."""
    t = re.sub(r"\([^)]*\)", " ", impegno_con_chiamata(testo)[0].lower())
    return set(re.findall(r"\w+", t))


def impegno_doppione(testo: str, quando: float, margine: float = 61) -> dict | None:
    """C'è già lo stesso impegno alla stessa ora (entro un minuto)? Uguale, o con un testo che contiene l'altro:
    «Pallavolo» e «Pallavolo (fino alle 23:00)» sono lo stesso."""
    nuove = _parole_impegno(testo)
    if not nuove:
        return None
    for i in impegni_tra(quando - margine, quando + margine, timer=True):
        vecchie = _parole_impegno(i["testo"])
        if vecchie and (nuove <= vecchie or vecchie <= nuove):
            return i
    return None


# avvisato: 0 = ancora niente, 1 = preavviso fatto (un quarto d'ora prima), 2 = detto all'ora giusta
def impegni_da_avvisare(adesso: float) -> list[dict]:
    righe = _esegui("SELECT id, testo, quando, ripeti FROM impegni WHERE avvisato < 2 AND quando <= ? ORDER BY quando",
                    (adesso,), tutti=True)
    return [dict(r) for r in righe]


def impegni_da_chiamare(adesso: float, anticipo: float = 7200, ritardo: float = 600) -> list[dict]:
    """Gli impegni tra circa due ore (fissati almeno 5 minuti prima di quel momento: se l'utente lo dice adesso, non serve
    richiamarlo subito): Morgana chiama il telefono per ricordarli.
    `ritardo`: se Morgana era spenta proprio in quel momento, chiama lo stesso entro 10 minuti."""
    righe = _esegui("SELECT id, testo, quando FROM impegni WHERE avvisato = 0 AND quando > ? AND quando <= ? "
                    "AND creato <= quando - ? - 300 ORDER BY quando",
                    (adesso + anticipo - ritardo, adesso + anticipo + 5, anticipo), tutti=True)
    # niente timer, niente «svegliami alle 7 / chiamami alle 8» (squillano già all'ora giusta) e niente compiti
    # programmati (non sono impegni dell'utente: li fa Morgana)
    return [dict(r) for r in righe if not e_timer(r["testo"])
            and not r["testo"].startswith((SEGNO_CHIAMATA, SEGNO_COMPITO, SEGNO_SCADENZA))]


def impegni_da_preavvisare(adesso: float, anticipo: float = 900) -> list[dict]:
    """Impegni fissati con almeno un'ora di anticipo: un quarto d'ora prima arriva un preavviso."""
    righe = _esegui("SELECT id, testo, quando FROM impegni WHERE avvisato = 0 AND quando > ? AND quando <= ? "
                    "AND creato < quando - 3600 ORDER BY quando", (adesso, adesso + anticipo), tutti=True)
    # un compito e l'avviso di una scadenza non si preannunciano
    return [dict(r) for r in righe if not r["testo"].startswith(SEGNO_COMPITO) and not e_scadenza(r["testo"])]


def stato_impegno(ident: int) -> int | None:
    """0 = da dire, 1 = preavvisato, 2 = detto; None se non c'è."""
    riga = _esegui("SELECT avvisato FROM impegni WHERE id = ?", (ident,), uno=True)
    return riga["avvisato"] if riga else None


def segna_avvisato(ident: int, stato: int = 2):
    _esegui("UPDATE impegni SET avvisato = ? WHERE id = ?", (stato, ident))
    if stato == 2:  # detto all'ora giusta: se si ripete, si prepara la prossima volta
        riga = _esegui("SELECT testo, quando, ripeti FROM impegni WHERE id = ?", (ident,), uno=True)
        prossima = prossima_volta(riga["quando"], riga["ripeti"] or "") if riga else None
        if prossima and not impegno_doppione(riga["testo"], prossima):  # la volta dopo c'è già: non si raddoppia
            nuovo = aggiungi_impegno(riga["testo"], prossima, riga["ripeti"])
            # vale come fissato da tempo: anche la volta prossima chiama 2 ore prima e avvisa un quarto d'ora prima
            _esegui("UPDATE impegni SET creato = ? WHERE id = ?", (min(time.time(), prossima - 86400), nuovo))


def _chiave_impegno(testo: str, quando: float) -> str:
    return f"{int(quando // 60)}|{' '.join(sorted(_parole_impegno(testo)))}"


def _segna_impegni_cancellati(righe):
    for r in righe:
        segna_cancellato("impegno", _chiave_impegno(r["testo"], r["quando"]))


def impegno_cancellato_dopo(testo: str, quando: float, dopo: float) -> bool:
    """Lo stesso impegno (stessa ora, entro un minuto; testo uguale o contenuto nell'altro) è stato cancellato dopo
    `dopo`? Così un impegno messo dal telefono senza PC non torna se intanto l'utente l'ha tolto sul PC."""
    nuove = _parole_impegno(testo)
    if not nuove:
        return False
    minuto = int(quando // 60)
    for m in (minuto - 1, minuto, minuto + 1):
        for r in _esegui("SELECT chiave, quando FROM cancellati WHERE tipo = 'impegno' AND chiave LIKE ?",
                         (f"{m}|%",), tutti=True):
            vecchie = set(r["chiave"].split("|", 1)[1].split())
            if r["quando"] > dopo and vecchie and (nuove <= vecchie or vecchie <= nuove):
                return True
    return False


def cancella_impegni(testo: str) -> int:
    with _lock:
        righe = _conn.execute("SELECT id, testo, quando FROM impegni WHERE avvisato = 0 AND testo LIKE ?",
                              (f"%{testo.strip()}%",)).fetchall()
        righe = [r for r in righe if not e_scadenza(r["testo"])]  # quelli li toglie scadenze.py, con la loro scadenza
        _conn.executemany("DELETE FROM impegni WHERE id = ?", [(r["id"],) for r in righe])
        _conn.commit()
    _segna_impegni_cancellati(righe)
    return len(righe)


def togli_impegni_simili(testo: str, quando: float | None = None, prima_di: float | None = None) -> int:
    """«Cancella il promemoria del dentista» detto al telefono senza PC: toglie gli impegni ancora da dire con le
    stesse parole (testo uguale o contenuto nell'altro), alla stessa ora se si sa. Solo quelli che c'erano già quando
    l'utente l'ha chiesto (`prima_di`), e mai più di tre (una frase troppo vaga non svuota l'agenda)."""
    nuove = _parole_impegno(testo)
    if not nuove:
        return 0
    if quando:
        candidati = impegni_tra(quando - 61, quando + 61, timer=True)
    else:
        candidati = [dict(r) for r in _esegui("SELECT id, testo, quando, ripeti FROM impegni WHERE avvisato = 0 AND "
                                              "quando > ? ORDER BY quando", (time.time() - 600,), tutti=True)]
    limite = (prima_di or time.time()) + 5
    trovati = []
    for i in candidati:
        vecchie = _parole_impegno(i["testo"])
        creato = _esegui("SELECT creato, avvisato FROM impegni WHERE id = ?", (i["id"],), uno=True)
        if not vecchie or not creato or creato["avvisato"] or creato["creato"] > limite:
            continue
        if nuove <= vecchie or vecchie <= nuove:
            trovati.append(i)
    if not trovati or len(trovati) > 3:
        return 0
    for i in trovati:
        cancella_impegno(i["id"])
    return len(trovati)


def impegno(ident: int) -> dict | None:
    riga = _esegui("SELECT id, testo, quando FROM impegni WHERE id = ?", (ident,), uno=True)
    return dict(riga) if riga else None


def timer_attivi() -> list[dict]:
    """I timer in corso: {id, testo, fine, totale}, dal più vicino."""
    adesso = time.time()
    righe = _esegui("SELECT id, testo, quando, creato FROM impegni WHERE quando > ? AND quando < ? AND testo LIKE 'il timer di %' "
                            "ORDER BY quando", (adesso, adesso + 86400), tutti=True)
    return [{"id": r["id"], "testo": re.sub(r"^il timer di | è finito$", "", r["testo"]), "fine": r["quando"],
             "totale": max(1.0, r["quando"] - (r["creato"] or adesso))} for r in righe]


def cancella_impegno(ident: int):
    riga = _esegui("SELECT testo, quando FROM impegni WHERE id = ?", (ident,), uno=True)
    _esegui("DELETE FROM impegni WHERE id = ?", (ident,))
    if riga:
        _segna_impegni_cancellati([riga])


# --- Liste (spesa, cose da fare, regali...) -------------------------------------------
def nome_lista(nome: str) -> str:
    """«lista della spesa», «la spesa», «Spesa» -> «spesa»."""
    n = (nome or "spesa").strip(" «»\"'“”").lower()
    for prefisso in ("la lista delle ", "la lista della ", "la lista dei ", "lista delle ", "lista della ", "lista dei ",
                     "lista di ", "lista ", "la ", "le ", "i "):
        if n.startswith(prefisso) and len(n) > len(prefisso):
            n = n[len(prefisso):]
    return n.strip() or "spesa"


def aggiungi_a_lista(lista: str, voci: list[str]) -> list[str]:
    lista, presenti = nome_lista(lista), {v.lower() for v in voci_lista(lista)}
    nuove = []
    for v in voci:
        v = v.strip(" .,;")
        if v and v.lower() not in presenti:
            _esegui("INSERT INTO liste (lista, voce, creato) VALUES (?, ?, ?)", (lista, v, time.time()))
            presenti.add(v.lower())
            nuove.append(v)
    return nuove


def voci_lista(lista: str) -> list[str]:
    righe = _esegui("SELECT voce FROM liste WHERE lista = ? ORDER BY id", (nome_lista(lista),), tutti=True)
    return [r["voce"] for r in righe]


def voci_lista_con_id(lista: str) -> list[dict]:
    righe = _esegui("SELECT id, voce FROM liste WHERE lista = ? ORDER BY id", (nome_lista(lista),), tutti=True)
    return [dict(r) for r in righe]


def _togli_righe_lista(sql: str, parametri: tuple) -> int:
    """Toglie le voci scelte e ricorda che sono state tolte (vedi «cancellati»)."""
    with _lock:
        righe = _conn.execute("SELECT id, lista, voce FROM liste WHERE " + sql, parametri).fetchall()
        _conn.executemany("DELETE FROM liste WHERE id = ?", [(r["id"],) for r in righe])
        _conn.commit()
    for r in righe:
        segna_cancellato("lista", _chiave_lista(r["lista"], r["voce"]))
    return len(righe)


def togli_da_lista(lista: str, voce: str, prima_di: float | None = None) -> int:
    """`prima_di`: solo le voci che c'erano già a quell'ora (una modifica arrivata dopo dal telefono non toglie una
    cosa aggiunta intanto sul PC)."""
    if len(voce.strip()) < 2:
        return 0
    if prima_di is not None:
        return _togli_righe_lista("lista = ? AND voce LIKE ? AND creato <= ?",
                                  (nome_lista(lista), f"%{voce.strip()}%", prima_di + 5))
    return _togli_righe_lista("lista = ? AND voce LIKE ?", (nome_lista(lista), f"%{voce.strip()}%"))


def togli_voce(ident: int):
    _togli_righe_lista("id = ?", (ident,))


def svuota_lista(lista: str) -> int:
    return _togli_righe_lista("lista = ?", (nome_lista(lista),))


def tutte_le_liste() -> dict[str, list[dict]]:
    righe = _esegui("SELECT id, lista, voce FROM liste ORDER BY lista, id", tutti=True)
    liste: dict[str, list[dict]] = {}
    for r in righe:
        liste.setdefault(r["lista"], []).append({"id": r["id"], "voce": r["voce"]})
    return liste


# --- Conversazione ------------------------------------------------------------
_SCHERMO_ALLEGATO = re.compile(r"\s*⟦CONTENUTO ESTERNO.*", re.S)


def aggiungi_messaggio(canale: str, ruolo: str, testo: str, parlante: str = "", quando: float | None = None):
    """`quando`: l'ora vera, per quello che è stato detto al telefono a PC spento e arriva dopo."""
    if ruolo == "assistant":
        testo = riservato.senza_cornice(testo)
    else:  # la domanda sì, il testo dello schermo che aveva allegato no: migliaia di parole che non ha detto lui
        testo = _SCHERMO_ALLEGATO.sub("", testo or "").strip() or testo
    adesso = time.time()
    _esegui(
        "INSERT INTO cronologia (canale, ruolo, testo, parlante, ts) VALUES (?, ?, ?, ?, ?)",
        (canale, ruolo, testo, parlante, min(quando, adesso) if quando and quando > adesso - 90 * 86400 else adesso),
    )


def _risposte_pulite():
    """Le risposte salvate prima con dentro la nota per il cervello: resta la risposta, senza la nota."""
    for riga in _esegui("SELECT id, testo FROM cronologia WHERE ruolo = 'assistant' AND testo LIKE '%CONTENUTO ESTERNO%'", tutti=True):
        pulita = riservato.senza_cornice(riga["testo"])
        if pulita and pulita != riga["testo"]:
            _esegui("UPDATE cronologia SET testo = ? WHERE id = ?", (pulita, riga["id"]))


# Dal telefono si può riaprire una chat passata, o cominciarne una nuova: mentre si risponde lì dentro la conversazione è
# quella, non gli ultimi messaggi del canale. Il telefono manda i messaggi di prima e da quanti secondi la chat è aperta; quello che
# è arrivato dopo (anche gli avvisi) è già qui.
_chat_scelta: contextvars.ContextVar = contextvars.ContextVar("chat_scelta", default=None)


@contextlib.contextmanager
def nella_chat(scelta):
    """`scelta`: {"da": secondi, "prima": [{"ruolo", "testo", "fa": secondi}]}, o None per la conversazione di sempre."""
    valore = None
    try:
        if isinstance(scelta, dict) and "da" in scelta:
            adesso, prima = time.time(), []
            for m in (scelta.get("prima") or [])[-16:]:
                testo = str(m.get("testo") or "").strip()[:2000]
                testo = riservato.senza_cornice(testo) if m.get("ruolo") == "assistant" else _SCHERMO_ALLEGATO.sub("", testo).strip()
                if testo and m.get("ruolo") in ("user", "assistant"):
                    prima.append({"ruolo": m["ruolo"], "testo": testo, "parlante": "", "riaperta": True,
                                  "ts": adesso - min(max(float(m.get("fa") or 0), 0), 3650 * 86400)})
            valore = {"da": adesso - max(float(scelta["da"]), 0), "prima": prima}
    except (TypeError, ValueError, AttributeError):
        valore = None  # dati storti: vale la conversazione di sempre
    segno = _chat_scelta.set(valore)
    try:
        yield valore
    finally:
        _chat_scelta.reset(segno)


def chat_riaperta() -> float:
    """Di quando è l'ultimo messaggio di prima, se si sta rispondendo in una chat riaperta (0 = no)."""
    scelta = _chat_scelta.get()
    return scelta["prima"][-1]["ts"] if scelta and scelta["prima"] else 0.0


def chat_del_telefono(dopo: int = 0, quanti: int = 1500) -> tuple[list[dict], int]:
    """I messaggi scambiati dal telefono dopo il numero `dopo`, dal più vecchio, e il numero dell'ultimo."""
    righe = _esegui("SELECT id, ruolo, testo, ts FROM cronologia WHERE canale = 'telefono' AND id > ? ORDER BY id DESC LIMIT ?",
                    (dopo, quanti), tutti=True)
    ultimo = _esegui("SELECT MAX(id) AS id FROM cronologia WHERE canale = 'telefono'", uno=True)["id"]
    return sorted((dict(r) for r in righe), key=lambda r: (r["ts"] or 0, r["id"])), int(ultimo or 0)


def togli_dal_telefono(da: float, a: float) -> int:
    """Una chat eliminata sul telefono: via anche da qui i suoi messaggi (i fatti imparati e gli impegni restano)."""
    n = _esegui("SELECT COUNT(*) AS n FROM cronologia WHERE canale = 'telefono' AND ts >= ? AND ts <= ?", (da, a), uno=True)["n"]
    if n:
        _esegui("DELETE FROM cronologia WHERE canale = 'telefono' AND ts >= ? AND ts <= ?", (da, a))
    return int(n or 0)


def cronologia(quanti: int = 10, canale: str | None = None) -> list[dict]:
    """Gli ultimi messaggi. `canale` («pc» o «telefono»): solo quella chat."""
    scelta = _chat_scelta.get()
    if canale == "telefono" and scelta:
        righe = _esegui("SELECT ruolo, testo, parlante, ts FROM cronologia WHERE canale = 'telefono' AND ts >= ? ORDER BY ts DESC, id DESC LIMIT ?",
                        (scelta["da"], quanti), tutti=True)
        return (scelta["prima"] + [dict(r) for r in reversed(righe)])[-quanti:]
    if canale:
        righe = _esegui("SELECT ruolo, testo, parlante, ts FROM cronologia WHERE canale = ? ORDER BY ts DESC, id DESC LIMIT ?",
                        (canale, quanti), tutti=True)
    else:
        righe = _esegui("SELECT ruolo, testo, parlante, ts FROM cronologia ORDER BY ts DESC, id DESC LIMIT ?", (quanti,), tutti=True)
    return [dict(r) for r in reversed(righe)]


def cancella_cronologia(canale: str | None = None) -> int:
    """Cancella le conversazioni salvate (di una chat, o di tutte). I fatti imparati e gli impegni restano.
    Restituisce quanti messaggi ha tolto."""
    dove, parametri = (" WHERE canale = ?", (canale,)) if canale else ("", ())
    n = _esegui("SELECT COUNT(*) AS n FROM cronologia" + dove, parametri, uno=True)["n"]
    _esegui("DELETE FROM cronologia" + dove, parametri)
    if canale in (None, "telefono"):  # anche l'archivio delle chat sul telefono, alla prossima sincronizzazione
        imposta("chat_cancellata", time.time())
    return int(n or 0)


def ultimo_messaggio_utente(canale: str = "pc") -> float:
    """Quando l'utente ha parlato o scritto l'ultima volta su quel canale (0 = mai)."""
    riga = _esegui("SELECT MAX(ts) AS ts FROM cronologia WHERE ruolo = 'user' AND canale = ?", (canale,), uno=True)
    return float(riga["ts"] or 0) if riga else 0.0


def conta_messaggi_utente() -> int:
    return _esegui("SELECT COUNT(*) AS n FROM cronologia WHERE ruolo = 'user'", uno=True)["n"]


# --- Fatti (memoria a lungo termine) -----------------------------------------
def ricorda(testo: str, categoria: str = "generale") -> bool:
    """Solo i fatti duraturi sull'utente (vedi motivo_scarto). Un ricordo quasi uguale a uno vecchio lo sostituisce:
    il vecchio va tra i fatti archiviati."""
    testo = " ".join((testo or "").split())
    if not testo or motivo_scarto(testo):
        return False
    uguale = normalizza(testo)
    righe = _esegui("SELECT id, testo, categoria, creato FROM fatti", tutti=True)
    if any(normalizza(r["testo"]) == uguale for r in righe):
        return False  # già saputo, scritto solo in un altro modo («Il pane!» = «il pane»)
    parole = parole_fatto(testo)
    superati = [r for r in righe if fatti_simili(parole, parole_fatto(r["testo"]))]
    try:
        _esegui("INSERT INTO fatti (testo, categoria, creato) VALUES (?, ?, ?)", (testo, categoria, time.time()))
    except sqlite3.IntegrityError:
        return False
    if superati:
        _archivia_fatti([(r, "superato da un ricordo più nuovo") for r in superati])
    annota_morgane("pc", "ricordo", testo)  # la Morgana del telefono lo legge appena si ritrovano
    return True


# --- Il diario delle due Morgane ---------------------------------------------------------------------------------------
# La Morgana del PC e quella del telefono sono indipendenti, ma si raccontano quello che imparano sull'utente (ricordi,
# impegni, abitudini, cose importanti), come in una chat di gruppo tutta loro: ognuna scrive qui, e quando si ritrovano
# online si passano le righe nuove (vedi /api/memoria/condivisa). Privato: resta sul PC e sul telefono.
TIPI_DIARIO = ("ricordo", "impegno", "abitudine", "importante")


def annota_morgane(da: str, tipo: str, testo: str, ident: str | None = None, quando: float | None = None) -> bool:
    testo = " ".join((testo or "").split())[:300]
    if not testo or da not in ("pc", "telefono"):
        return False
    tipo = tipo if tipo in TIPI_DIARIO else "importante"
    if _esegui("SELECT 1 FROM diario_morgane WHERE testo = ? AND quando > ?", (testo, time.time() - 86400), uno=True):
        return False  # lo stesso già scritto oggi (anche dall'altra)
    import uuid

    try:
        _esegui("INSERT INTO diario_morgane (id, da, tipo, testo, quando) VALUES (?, ?, ?, ?, ?)",
                (str(ident or f"{da}-{uuid.uuid4().hex[:12]}")[:60], da, tipo, testo, float(quando or time.time())))
        return True
    except sqlite3.IntegrityError:
        return False


def diario_morgane(quanti: int = 60, da: str | None = None, dal: float = 0) -> list[dict]:
    if da:
        righe = _esegui("SELECT id, da, tipo, testo, quando FROM diario_morgane WHERE da = ? AND quando > ? "
                        "ORDER BY quando DESC LIMIT ?", (da, dal, quanti), tutti=True)
    else:
        righe = _esegui("SELECT id, da, tipo, testo, quando FROM diario_morgane WHERE quando > ? ORDER BY quando DESC "
                        "LIMIT ?", (dal, quanti), tutti=True)
    return [dict(r) for r in reversed(righe)]


def _togli_fatti(righe) -> int:
    with _lock:
        _conn.executemany("DELETE FROM fatti WHERE id = ?", [(r["id"],) for r in righe])
        _conn.commit()
    for r in righe:
        segna_cancellato("fatto", normalizza(r["testo"]))
    return len(righe)


def dimentica(testo: str) -> int:
    return _togli_fatti(_esegui("SELECT id, testo FROM fatti WHERE testo LIKE ?", (f"%{testo.strip()}%",), tutti=True))


# parole che non bastano a dire quale ricordo togliere
_VUOTE = {"che", "chi", "non", "per", "con", "del", "della", "dello", "dei", "degli", "delle", "nel", "nella", "sul",
          "sulla", "una", "uno", "gli", "le", "mi", "mio", "mia", "miei", "mie", "suo", "sua", "piu", "più", "anche",
          "utente", "utente", "sono", "sei", "era", "ha", "hai", "ho", "dimentica", "dimenticare", "ricorda",
          "cosa", "quella", "quello", "questa", "questo"}


def parole_fatto(testo: str) -> set[str]:
    return {p for p in normalizza(testo).split() if len(p) >= 3 and p not in _VUOTE}


# --- Cosa NON è un ricordo ---------------------------------------------------------------------------------------------
# Richieste del momento («cambiare la voce»), cose fatte una volta («ha fatto la spesa») e impostazioni di Morgana non
# sono fatti sull'utente: non si salvano, e quelli già salvati si mettono da parte. Le stesse regole valgono sul
# telefono (web/telefono.js, fattoInutile).
_VERBI_RICHIESTA = ("cambiare|avvisare|aprire|chiudere|mettere|impostare|ricordare|mandare|inviare|chiamare|cercare|"
                    "togliere|spegnere|accendere|controllare|installare|scaricare|attivare|disattivare|aggiungere|"
                    "cancellare|mostrare|prenotare")
_SCARTI = (
    ("è una richiesta del momento, non un fatto su di lui", re.compile(
        rf"^(?:l'utente |utente |lui )?(?:{_VERBI_RICHIESTA})\b"  # «Cambiare la voce», «avvisare l'utente degli impegni»
        r"|^(?:apri|chiudi|metti|manda|ricorda|fai|dimmi|scrivi|cerca|togli|spegni|accendi|imposta|avvisa|chiama)"
        r"(?:mi|melo|mela|meli|mele|gli|glielo|gliela|lo|la|li|le|ci|ne)?\b"  # «aprimela quando…»
        rf"|\b(?:vuole|vorrebbe|desidera|chiede|ha chiesto|chiedeva)\s+(?:di\s+)?(?:{_VERBI_RICHIESTA})"
        r"|\bha bisogno di\b"
        r"|\bsta (?:installando|scaricando|configurando|aggiornando|cercando|impostando|sistemando)\b"
        r"|\bda (?:mettere|fare|aggiungere|impostare|ricordare)\b")),
    ("è un'impostazione di Morgana, non un fatto su di lui", re.compile(
        r"\bvoce (?:dell'|della |di )?(?:assistente|morgana)\b|\bvoce\s*=")),
    ("è una cosa fatta una volta, non un fatto su di lui", re.compile(
        r"\bha (?:appena )?(?:fatto la spesa|adattato|espresso|chiesto|aperto|chiuso|cercato|installato|scaricato|"
        r"impostato|cambiato)\b")),
    ("è una frase tagliata a metà", re.compile(r"(?:\.\.\.|…)\s*$")),
)


def motivo_scarto(testo: str, corte: bool = True) -> str:
    """Perché `testo` non va tra i ricordi (vuoto = va bene). `corte=False`: una parola sola va bene (le voci del
    profilo: «Luca», «Pallavolo»)."""
    from . import riservato

    t = " ".join((testo or "").lower().replace("’", "'").split())
    if corte and len(normalizza(t).split()) < 2:
        return "è troppo corta per essere un ricordo"
    # i ricordi vanno nel prompt dei cervelli online: una password o una chiave lì non deve finire
    if riservato.contiene_segreti(testo or "") or _SEGRETO_DETTO.search(t):
        return "contiene una password, un codice o una chiave"
    return next((motivo for motivo, regola in _SCARTI if regola.search(t)), "")


# «la password del wifi è gatto123», «il pin del bancomat è 1234»
_SEGRETO_DETTO = re.compile(r"\b(password|passw|parola d'ordine|pin|puk|codice segreto|codice di accesso|chiave api|"
                            r"api key|token)\b[^.]{0,40}?\b(è|e'|sono|=|:)\s*\S{3,}")


def fatti_simili(a: set[str], b: set[str]) -> bool:
    """Lo stesso ricordo detto quasi con le stesse parole (servono almeno tre parole importanti per parte)."""
    if not a or not b:
        return False
    if min(len(a), len(b)) < 3:
        return a == b
    return len(a & b) / len(a | b) >= 0.7


def _archivia_fatti(coppie) -> int:
    """(riga, motivo): i ricordi tolti non si buttano, si mettono da parte (si possono sempre riprendere)."""
    if not coppie:
        return 0
    adesso = time.time()
    with _lock:
        _parti_nuove()  # (la tabella c'è anche su un database copiato da prima)
        _conn.executemany("INSERT INTO fatti_archiviati (testo, categoria, creato, motivo, archiviato) "
                          "VALUES (?, ?, ?, ?, ?)",
                          [(r["testo"], r["categoria"], r["creato"], motivo, adesso) for r, motivo in coppie])
        _conn.executemany("DELETE FROM fatti WHERE id = ?", [(r["id"],) for r, _ in coppie])
        _conn.commit()
    return len(coppie)


def riordina_fatti() -> list[tuple[str, str]]:
    """Mette da parte i ricordi che non sono fatti sull'utente (motivo_scarto) e i doppioni (del gruppo resta il più
    nuovo). → [(testo, motivo)] di quelli tolti."""
    righe = _esegui("SELECT id, testo, categoria, creato FROM fatti ORDER BY id", tutti=True)
    via, tenuti = [], []
    for r in righe:
        motivo = motivo_scarto(r["testo"])
        if motivo:
            via.append((r, motivo))
        else:
            tenuti.append(r)
    parole = [parole_fatto(r["testo"]) for r in tenuti]
    for i, r in enumerate(tenuti):
        if any(fatti_simili(parole[i], altre) for altre in parole[i + 1:]):
            via.append((r, "doppione di un ricordo più nuovo"))
    _archivia_fatti(via)
    return [(r["testo"], motivo) for r, motivo in via]


def fatti_archiviati(quanti: int = 100) -> list[dict]:
    return [dict(r) for r in _esegui("SELECT testo, motivo, archiviato FROM fatti_archiviati ORDER BY id DESC LIMIT ?",
                                     (quanti,), tutti=True)]


def dimentica_simili(testo: str, prima_di: float | None = None) -> int:
    """«Dimentica che mi piace la pizza» detto al telefono: come fa il telefono stesso, toglie i ricordi che
    contengono la frase, o tutte le sue parole importanti (almeno due, o una lunga). Solo ricordi che c'erano già
    quando l'utente l'ha chiesto, e mai più di tre: una frase vaga non cancella mezza memoria."""
    limite = (prima_di or time.time()) + 5
    righe = [r for r in _esegui("SELECT id, testo, creato FROM fatti", tutti=True) if (r["creato"] or 0) <= limite]
    frase = normalizza(testo)
    trovati = [r for r in righe if frase and frase in normalizza(r["testo"])]
    if not trovati:
        parole = parole_fatto(testo)
        if len(parole) >= 2 or any(len(p) >= 5 for p in parole):
            trovati = [r for r in righe if parole <= set(normalizza(r["testo"]).split())]
    if not trovati or len(trovati) > 3:
        return 0
    return _togli_fatti(trovati)


def elenco_fatti(quanti: int = 50) -> list[str]:
    righe = _esegui("SELECT testo FROM fatti ORDER BY id DESC LIMIT ?", (quanti,), tutti=True)
    return [r["testo"] for r in reversed(righe)]


def fatti_dal(quando: float, quanti: int = 40) -> list[str]:
    """I fatti imparati dopo `quando` (es. dopo l'ultimo riordino del profilo: vedi apprendimento).
    (>=: l'orologio di Windows va a scatti di ~15 ms, e un fatto nello stesso scatto del riordino andava perso)"""
    righe = _esegui("SELECT testo FROM fatti WHERE creato >= ? ORDER BY id DESC LIMIT ?", (quando, quanti), tutti=True)
    return [r["testo"] for r in reversed(righe)]


def attivita_dal(quando: float) -> list[tuple[float, str]]:
    """(momento, cosa) di tutto ciò che l'utente ha fatto con Morgana dopo `quando`: gli strumenti usati e i messaggi
    scritti o detti. Servono a misurare le sue routine (vedi apprendimento.routine)."""
    uso = _esegui("SELECT ts, azione FROM uso WHERE ts > ?", (quando,), tutti=True)
    parlato = _esegui("SELECT ts, canale FROM cronologia WHERE ruolo = 'user' AND ts > ?", (quando,), tutti=True)
    return sorted([(r["ts"], r["azione"]) for r in uso] + [(r["ts"], f"messaggio:{r['canale']}") for r in parlato])


def diario_recente(quanti: int = 7) -> list[str]:
    righe = _esegui("SELECT giorno, tipo, testo FROM diario ORDER BY ts DESC LIMIT ?", (quanti,), tutti=True)
    return [f"{r['giorno']} ({r['tipo']}): {r['testo'][:400]}" for r in reversed(righe)]


# --- Lezioni (dai feedback e dalle riflessioni) -------------------------------
def aggiungi_lezione(testo: str) -> bool:
    """Una regola nuova. Se ce n'è già una che dice quasi lo stesso (o il contrario, sullo stesso argomento), vale l'ultima: quella
    di prima si mette da parte. True se è stata tenuta."""
    from . import imparare, riservato

    testo = " ".join((testo or "").split())
    if len(testo) < 6 or riservato.contiene_segreti(testo):
        return False
    superate = {r["id"]: "superata da una più nuova" for r in righe_lezioni() if imparare.simili(r["testo"], testo)}
    if superate:
        archivia_lezioni(superate)
    try:
        _esegui("INSERT INTO lezioni (testo, creato) VALUES (?, ?)", (testo, time.time()))
    except sqlite3.IntegrityError:
        return False
    return True


def righe_lezioni() -> list[dict]:
    return [dict(r) for r in _esegui("SELECT id, testo, creato FROM lezioni ORDER BY id", tutti=True)]


def archivia_lezioni(quali: dict[int, str]) -> int:
    """{id: motivo}: le lezioni tolte finiscono tra i ricordi archiviati, non si buttano."""
    righe = [r for r in righe_lezioni() if r["id"] in quali]
    if not righe:
        return 0
    with _lock:
        _parti_nuove()
        _conn.executemany("INSERT INTO fatti_archiviati (testo, categoria, creato, motivo, archiviato) VALUES (?, 'lezione', ?, ?, ?)",
                          [(r["testo"], r["creato"], quali[r["id"]], time.time()) for r in righe])
        _conn.executemany("DELETE FROM lezioni WHERE id = ?", [(r["id"],) for r in righe])
        _conn.commit()
    return len(righe)


def dimentica_lezioni(testo: str, prima_di: float | None = None) -> int:
    """«Dimentica la regola dell'ombrello» detto al telefono: come `dimentica_simili`, ma per le regole (si mettono da parte)."""
    limite, frase, parole = (prima_di or time.time()) + 5, normalizza(testo), parole_fatto(testo)
    righe = [r for r in righe_lezioni() if (r["creato"] or 0) <= limite]
    trovate = [r for r in righe if frase and frase in normalizza(r["testo"])]
    if not trovate and (len(parole) >= 2 or any(len(p) >= 5 for p in parole)):
        trovate = [r for r in righe if parole <= set(normalizza(r["testo"]).split())]
    return archivia_lezioni({r["id"]: "tolta dal telefono, su richiesta" for r in trovate}) if 0 < len(trovate) <= 3 else 0


def tutto_quello_che_so() -> list[dict]:
    """I fatti e le lezioni, con la data: ci si pescano quelli che c'entrano con una richiesta (vedi imparare.ricordi_utili)."""
    return [dict(r) for r in _esegui("SELECT testo, creato FROM fatti UNION ALL SELECT testo, creato FROM lezioni", tutti=True)]


def detta_altrove(parola: str, tranne: str = "") -> bool:
    """L'utente usa questa parola anche in altre richieste (diverse da `tranne`)?"""
    righe = _esegui("SELECT testo FROM cronologia WHERE ruolo = 'user' AND LOWER(testo) LIKE ? ORDER BY id DESC LIMIT 60",
                    (f"%{(parola or '').lower()}%",), tutti=True)
    intera = re.compile(rf"(?<!\w){re.escape((parola or '').lower())}(?!\w)")
    return any(intera.search(r["testo"].lower()) and normalizza(r["testo"]) != normalizza(tranne) for r in righe)


def lezioni(quante: int = 12, dal: float = 0) -> list[str]:
    """`dal`: solo quelle imparate dopo (es. dopo l'ultimo riordino del profilo, che le altre le contiene già)."""
    righe = _esegui("SELECT testo FROM lezioni WHERE creato > ? ORDER BY id DESC LIMIT ?", (dal, quante), tutti=True)
    return [r["testo"] for r in reversed(righe)]


def salva_feedback(voto: int, domanda: str, risposta: str):
    _esegui(
        "INSERT INTO feedback (voto, domanda, risposta, ts) VALUES (?, ?, ?, ?)",
        (voto, domanda, risposta, time.time()),
    )


# --- Abitudini (apprendimento predittivo) -------------------------------------
def registra_uso(azione: str):
    adesso = datetime.now()
    _esegui(
        "INSERT INTO uso (azione, ts, giorno, ora) VALUES (?, ?, ?, ?)",
        (azione, time.time(), adesso.strftime("%Y-%m-%d"), adesso.hour),
    )


def usi_per_azione() -> list[tuple[str, int, float]]:
    """(azione, quante volte, quando l'ultima) di tutto quello che è stato usato: dice quali funzioni servono davvero."""
    return [(r["azione"], r["volte"], r["ultima"]) for r in _esegui(
        "SELECT azione, COUNT(*) AS volte, MAX(ts) AS ultima FROM uso GROUP BY azione", (), tutti=True)]


def previsioni(ora: int | None = None, minimo_giorni: int = 3) -> list[str]:
    """Azioni fatte in almeno `minimo_giorni` giorni diversi, nell'ultimo mese, attorno a quest'ora."""
    ora = datetime.now().hour if ora is None else ora
    ore = [(ora - 1) % 24, ora, (ora + 1) % 24]
    righe = _esegui(
        """SELECT azione, COUNT(DISTINCT giorno) AS giorni FROM uso
           WHERE ts > ? AND ora IN (?, ?, ?)
           GROUP BY azione HAVING giorni >= ? ORDER BY giorni DESC LIMIT 4""",
        (time.time() - 30 * 86400, *ore, minimo_giorni),
        tutti=True,
    )
    return [r["azione"] for r in righe]


def usato_di_recente(azione: str, secondi: int) -> bool:
    riga = _esegui("SELECT 1 FROM uso WHERE azione = ? AND ts > ? LIMIT 1", (azione, time.time() - secondi), uno=True)
    return riga is not None


# --- Umore -------------------------------------------------------------------
def registra_umore(valore: int, nota: str = ""):
    _esegui("INSERT INTO umore (valore, nota, ts) VALUES (?, ?, ?)", (valore, nota, time.time()))


def umori_recenti(giorni: int = 7) -> list[dict]:
    righe = _esegui(
        "SELECT valore, nota, ts FROM umore WHERE ts > ? ORDER BY ts", (time.time() - giorni * 86400,), tutti=True
    )
    return [dict(r) for r in righe]


# --- Profili vocali ------------------------------------------------------------
def salva_voce(nome: str, livello: str, impronta: bytes):
    _esegui(
        "INSERT OR REPLACE INTO voci (nome, livello, impronta, creato) VALUES (?, ?, ?, ?)",
        (nome, livello, impronta, time.time()),
    )


def voci() -> list[dict]:
    return [dict(r) for r in _esegui("SELECT nome, livello, impronta FROM voci", tutti=True)]


def elimina_voce(nome: str):
    _esegui("DELETE FROM voci WHERE nome = ?", (nome,))
    _esegui("DELETE FROM voci_campioni WHERE nome = ?", (nome,))


def rinomina_utente(prima: str, adesso: str):
    """L'utente ha detto come si chiama: la sua voce e quello che ha già detto restano suoi."""
    for tabella, colonna in (("voci", "nome"), ("voci_campioni", "nome"), ("cronologia", "parlante")):
        _esegui(f"UPDATE {tabella} SET {colonna} = ? WHERE {colonna} = ?", (adesso, prima))


def cambia_livello_voce(nome: str, livello: str) -> bool:
    """Il livello di una voce già registrata (dall'app del telefono: 🛡️ Permessi)."""
    with _lock:
        cur = _conn.execute("UPDATE voci SET livello = ? WHERE nome = ?", (livello, nome))
        _conn.commit()
        return cur.rowcount > 0


# --- Più campioni per ogni voce (la stessa persona da vicino, da lontano, stanca...) -----------------
# `fonte`: «pc» (il microfono del PC, quelli che contano per riconoscerlo al PC) o «telefono» (le frasi dette dal
# telefono collegato: un altro microfono, tenute a parte e usate solo come aiuto, vedi voce.py)
def campioni_voce(nome: str, fonte: str = "pc") -> list[dict]:
    return [dict(r) for r in _esegui("SELECT id, impronta, creato FROM voci_campioni WHERE nome = ? AND "
                                     "COALESCE(fonte, 'pc') = ? ORDER BY creato", (nome, fonte), tutti=True)]


def aggiungi_campione_voce(nome: str, impronta: bytes, fonte: str = "pc") -> int:
    return _esegui("INSERT INTO voci_campioni (nome, impronta, creato, fonte) VALUES (?, ?, ?, ?)",
                   (nome, impronta, time.time(), fonte))


def togli_campione_voce(ident: int):
    _esegui("DELETE FROM voci_campioni WHERE id = ?", (ident,))


def cambia_fonte_campione(ident: int, fonte: str):
    """Es. «scartato»: un campione messo da parte (non conta più, ma resta recuperabile)."""
    _esegui("UPDATE voci_campioni SET fonte = ? WHERE id = ?", (fonte, ident))


def svuota_campioni_voce(nome: str, fonte: str = "pc"):
    _esegui("DELETE FROM voci_campioni WHERE nome = ? AND COALESCE(fonte, 'pc') = ?", (nome, fonte))


# --- Voci nuove: persone che Morgana sente ma non conosce ancora (raggruppate per somiglianza) ----------
def voci_nuove() -> list[dict]:
    return [dict(r) for r in _esegui("SELECT * FROM voci_nuove ORDER BY ultimo DESC", tutti=True)]


def salva_voce_nuova(impronta: bytes, volte: int, esempio: str, ident: int | None = None) -> int:
    if ident is None:
        return _esegui("INSERT INTO voci_nuove (impronta, volte, ultimo, esempio) VALUES (?, ?, ?, ?)",
                       (impronta, volte, time.time(), esempio))
    _esegui("UPDATE voci_nuove SET impronta = ?, volte = ?, ultimo = ?, esempio = ? WHERE id = ?",
            (impronta, volte, time.time(), esempio, ident))
    return ident


def segna_voce_nuova_chiesta(ident: int):
    _esegui("UPDATE voci_nuove SET chiesto = 1 WHERE id = ?", (ident,))


def elimina_voce_nuova(ident: int):
    _esegui("DELETE FROM voci_nuove WHERE id = ?", (ident,))


def messaggi_tra(da: float, a: float) -> list[dict]:
    """La conversazione di un periodo (per il riepilogo della giornata)."""
    righe = _esegui("SELECT ruolo, testo, parlante, ts FROM cronologia WHERE ts >= ? AND ts < ? ORDER BY id",
                    (da, a), tutti=True)
    return [dict(r) for r in righe]


# parole che non distinguono una conversazione dall'altra («di cosa abbiamo parlato», «quella cosa che mi hai detto»)
_VUOTE_CHAT = set("""abbiamo parlato parlavamo parlare detto dicevi dicevo detta dette avevi avevo hai ho mi ti ci si
che chi cosa cose quella quello quelle quelli questa questo della dello delle degli del dei dal dalla dai una uno
per con tra fra sul sulla sui come quando dove anche ancora poi era erano stato stata sono siamo sei fatto fatta
fatti ieri oggi altro altra giorno settimana scorsa scorso prima volta ricordi ricordo ricordami morgana chat
conversazione conversazioni messaggio messaggi tua tuo mio mia nostro nostra non piu più già gia ecco cui quale
quali qualcosa qualche dimmi sai detto consigliato consigliata consigli suggerito parlavi""".split())


def parole_chat(testo: str) -> list[str]:
    """Le parole che contano per cercare nelle conversazioni passate (senza «abbiamo parlato di…»)."""
    viste: list[str] = []
    for p in re.findall(r"[a-zàèéìòù0-9]+", (testo or "").lower()):
        if len(p) >= 3 and p not in _VUOTE_CHAT and p not in viste:
            viste.append(p)
    return viste[:8]


def cerca_conversazioni(parole: str, da: float = 0, a: float | None = None, quante: int = 6,
                        escludi_dopo: float | None = None) -> list[dict]:
    """Le conversazioni passate (PC e telefono) in cui compaiono quelle parole, le più pertinenti e recenti per prime.
    Ogni risultato ha il messaggio trovato e quello accanto (la domanda e la risposta). `escludi_dopo`: non contare
    i messaggi appena scritti (la domanda stessa «di cosa abbiamo parlato…» li troverebbe)."""
    cercate = parole_chat(parole)
    if not cercate:
        return []
    a = a or time.time() + 1
    if escludi_dopo:
        a = min(a, escludi_dopo)
    dove = " OR ".join("LOWER(testo) LIKE ?" for _ in cercate)
    righe = _esegui(f"SELECT id, canale, ruolo, testo, parlante, ts FROM cronologia WHERE ts >= ? AND ts < ? AND ({dove}) "
                    "ORDER BY id DESC LIMIT 400", (da, a, *[f"%{p}%" for p in cercate]), tutti=True)
    punteggi = []
    for r in righe:
        basso = (r["testo"] or "").lower()
        quante_parole = sum(p in basso for p in cercate)
        punteggi.append((quante_parole, r["ts"], dict(r)))
    punteggi.sort(key=lambda x: (x[0], x[1]), reverse=True)
    risultati, usati = [], set()
    for _, _, r in punteggi:
        if r["id"] in usati:
            continue
        # la domanda e la risposta insieme: il messaggio prima (se è una risposta) o quello dopo (se è una domanda)
        vicino_id = r["id"] + (1 if r["ruolo"] == "user" else -1)
        vicino = _esegui("SELECT ruolo, testo, parlante FROM cronologia WHERE id = ? AND canale = ?",
                         (vicino_id, r["canale"]), uno=True)
        vicino = dict(vicino) if vicino else {"ruolo": "", "testo": "", "parlante": ""}
        usati |= {r["id"], vicino_id}
        risultati.append({"canale": r["canale"], "ts": r["ts"], "trovato": r["testo"], "ruolo": r["ruolo"],
                          "parlante": r["parlante"] or "", "accanto": vicino["testo"], "ruolo_accanto": vicino["ruolo"],
                          "parlante_accanto": vicino["parlante"] or ""})
        if len(risultati) >= quante:
            break
    return risultati


# --- League of Legends: le partite finite --------------------------------------------
def salva_partita_lol(p: dict):
    _esegui("INSERT INTO lol_partite (ts, campione, risultato, kills, deaths, assists, cs, durata, modo) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (time.time(), p["campione"], p["risultato"], p["kills"], p["deaths"], p["assists"], p["cs"], p["durata"],
             p.get("modo", "")))


def partite_lol(quante: int = 10, da: float = 0, a: float | None = None) -> list[dict]:
    righe = _esegui("SELECT * FROM lol_partite WHERE ts >= ? AND ts < ? ORDER BY ts DESC LIMIT ?",
                    (da, a or time.time() + 1, quante), tutti=True)
    return [dict(r) for r in righe]


# --- Spese -------------------------------------------------------------------------
def aggiungi_spesa(importo: float, categoria: str, descrizione: str, ts: float | None = None) -> int:
    return _esegui("INSERT INTO spese (ts, importo, categoria, descrizione) VALUES (?, ?, ?, ?)",
                   (ts or time.time(), round(float(importo), 2), categoria, descrizione))


def spese_tra(da: float, a: float) -> list[dict]:
    righe = _esegui("SELECT * FROM spese WHERE ts >= ? AND ts < ? ORDER BY ts DESC", (da, a), tutti=True)
    return [dict(r) for r in righe]


def ultima_spesa() -> dict | None:
    riga = _esegui("SELECT * FROM spese ORDER BY id DESC LIMIT 1", uno=True)
    return dict(riga) if riga else None


def elimina_spesa(ident: int) -> int:
    with _lock:
        n = _conn.execute("DELETE FROM spese WHERE id = ?", (ident,)).rowcount
        _conn.commit()
    return n


# --- Concentrazione (le sessioni finite) ----------------------------------------------------
def salva_concentrazione(inizio: float, fine: float, minuti: float, compito: str):
    _esegui("INSERT INTO concentrazione (inizio, fine, minuti, compito) VALUES (?, ?, ?, ?)",
            (inizio, fine, round(minuti, 1), compito))


def concentrazione_tra(da: float, a: float) -> list[dict]:
    righe = _esegui("SELECT * FROM concentrazione WHERE fine >= ? AND fine < ? ORDER BY fine", (da, a), tutti=True)
    return [dict(r) for r in righe]


# --- Diario (note dettate e riepiloghi della giornata) ------------------------------------
def scrivi_diario(giorno: str, testo: str, tipo: str = "nota") -> int:
    if tipo == "riepilogo":  # un riepilogo per giorno: quello nuovo sostituisce il vecchio
        _esegui("DELETE FROM diario WHERE giorno = ? AND tipo = 'riepilogo'", (giorno,))
    return _esegui("INSERT INTO diario (giorno, tipo, testo, ts) VALUES (?, ?, ?, ?)", (giorno, tipo, testo, time.time()))


def diario_tra(da_giorno: str, a_giorno: str) -> list[dict]:
    """Le pagine dal giorno al giorno (compresi), formato AAAA-MM-GG."""
    righe = _esegui("SELECT * FROM diario WHERE giorno >= ? AND giorno <= ? ORDER BY giorno, tipo DESC, ts",
                    (da_giorno, a_giorno), tutti=True)
    return [dict(r) for r in righe]


def cerca_diario(parole: str, quante: int = 20) -> list[dict]:
    righe = _esegui("SELECT * FROM diario WHERE testo LIKE ? ORDER BY giorno DESC LIMIT ?",
                    (f"%{parole.strip()}%", quante), tutti=True)
    return [dict(r) for r in righe]


def elimina_diario(ident: int):
    _esegui("DELETE FROM diario WHERE id = ?", (ident,))


# --- Quiz (le interrogazioni finite) ------------------------------------------------
def salva_quiz(argomento: str, giuste: float, totale: int):
    _esegui("INSERT INTO quiz (ts, argomento, giuste, totale) VALUES (?, ?, ?, ?)", (time.time(), argomento, giuste, totale))


def quiz_tra(da: float, a: float) -> list[dict]:
    return [dict(r) for r in _esegui("SELECT * FROM quiz WHERE ts >= ? AND ts < ? ORDER BY ts", (da, a), tutti=True)]
