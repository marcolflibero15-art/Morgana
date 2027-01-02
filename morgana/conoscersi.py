"""Il primo incontro: quattro domande a chi la installa, per partire con quello che gli serve e nient'altro.

Funziona anche senza nessun cervello collegato: le risposte sono scelte con un tocco, e il resto lo fa una tabella. Si può saltare, e
rifare quando si vuole («conosciamoci»). Quello che si risponde resta su questo computer.
"""
import json
import logging
import re
import time

from . import config, memoria, ricordi

log = logging.getLogger("morgana.conoscersi")
# di cosa si occupa: (icona, etichetta, come lo ricorda, le funzioni che di solito gli servono)
OCCUPAZIONI = {
    "studio": ("🎓", "Studio", "studia", ("studio", "documenti")),
    "ufficio": ("💼", "Lavoro in ufficio", "lavora in ufficio", ("documenti", "archivio", "da_sola")),
    "tecnico": ("🛠️", "Tecnico o artigiano", "fa un lavoro tecnico o artigiano", ("documenti", "modelli3d", "edifici")),
    "creativo": ("🎨", "Creo cose", "fa un lavoro creativo", ("immagini", "video", "documenti")),
    "programmo": ("👩‍💻", "Programmo", "programma", ("programmi", "documenti")),
    "negozio": ("🏪", "Ho un'attività", "ha un'attività sua", ("documenti", "spese", "da_sola")),
    "casa": ("🏡", "Casa e famiglia", "si occupa della casa e della famiglia", ("cucina", "spese", "casa")),
}
# per cosa la userà: (icona, etichetta, funzioni da svegliare)
USI = {
    "compiti": ("📋", "Ricordarmi le cose", ()),
    "documenti": ("🧪", "Documenti e conti", ("documenti",)),
    "studio": ("🎯", "Studiare", ("studio",)),
    "giochi": ("🎮", "Giocare", ("giochi",)),
    "immagini": ("🎨", "Immagini e video", ("immagini", "video")),
    "modelli3d": ("🧊", "Modelli 3D e ologrammi", ("modelli3d",)),
    "programmi": ("👩‍💻", "Programmare", ("programmi",)),
    "casa": ("💡", "Luci e casa", ("casa",)),
    "spese": ("💶", "Spese", ("spese",)),
    "cucina": ("🍳", "Cucinare", ("cucina",)),
    "da_sola": ("⚡", "Farle fare cose da sola", ("da_sola",)),
}
NOME = re.compile(r"[^\W\d_][\w '’-]{0,28}")
NON_NOMI = {"amico", "morgana", "utente", "nessuno", "io"}
CHIEDE = re.compile(r"(?:conosciamoci(?: meglio)?|(?:facciamo|rifacciamo|fai|rifai) le presentazioni|(?:rifacciamo|facciamo|rifai|apri) il primo incontro|"
                    r"(?:rifammi|fammi) le (?:prime )?domande(?: (?:di|dell) inizio| iniziali)?|ricominciamo a conoscerci)")


class Problema(Exception):
    """Una cosa da dire all'utente così com'è."""


def _stato() -> dict:
    try:
        d = json.loads(memoria.leggi("conoscersi") or "{}")
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def _segna(**cambi):
    memoria.imposta("conoscersi", json.dumps({**_stato(), **cambi}, ensure_ascii=False))


def serve() -> bool:
    """Una Morgana appena installata, con cui non si è ancora presentato."""
    from . import funzioni

    d = _stato()
    return bool(funzioni._stato().get("nuova")) and not d.get("fatto") and not d.get("saltato") and memoria.conta_messaggi_utente() < 6


def stato() -> dict:
    from . import capacita, funzioni

    d, ci_sono = _stato(), funzioni.ci_sono()
    dormono = funzioni.dormono()
    return {"serve": serve(), "nome": "" if config.NOME_UTENTE.lower() in NON_NOMI else config.NOME_UTENTE,
            "occupazioni": [{"id": k, "icona": i, "nome": n, "usi": [u for u, (_, _, g) in USI.items() if g and set(g) & set(gruppi)]} for k, (i, n, _, gruppi) in OCCUPAZIONI.items()],
            "usi": [{"id": k, "icona": i, "nome": n} for k, (i, n, gruppi) in USI.items() if not gruppi or set(gruppi) & set(ci_sono)],
            "occupazione": d.get("occupazione", ""), "altro": d.get("altro", ""), "da_sola": capacita.da_sola(),
            # chi la usa già trova segnato quello che adesso è sveglio
            "scelti": d.get("usi") or ([] if serve() else [k for k, (_, _, g) in USI.items() if g and not set(g) & dormono and set(g) & set(ci_sono)])}


def _buon_nome(nome: str) -> str:
    nome = " ".join((nome or "").split()).strip(" .,'’-")
    if not nome:
        return ""
    if not NOME.fullmatch(nome) or ricordi.semplice(nome) in NON_NOMI - {"amico"}:
        raise Problema("il nome scrivilo solo con le lettere")
    return nome[:1].upper() + nome[1:]


def cambia_nome(nome: str) -> bool:
    """Come lo chiama: subito, e per le prossime accensioni. La sua voce registrata cambia nome con lui."""
    from . import chiavi

    nome, prima = _buon_nome(nome), config.NOME_UTENTE
    if not nome or nome == prima:
        return False
    if any(v["nome"].lower() == nome.lower() for v in memoria.voci() if v["nome"] != prima):
        raise Problema(f"«{nome}» è già il nome di un'altra voce che conosco: aggiungi l'iniziale del cognome")
    chiavi.salva({"NOME_UTENTE": nome})
    config.NOME_UTENTE = nome
    memoria.rinomina_utente(prima, nome)
    log.info("L'utente ha detto come si chiama")
    return True


async def fatto(dati: dict) -> str:
    """Le risposte: sveglia quello che serve e lascia dormire il resto. Restituisce cosa dirgli."""
    import asyncio

    from . import capacita, funzioni

    await asyncio.to_thread(cambia_nome, str(dati.get("nome") or ""))
    chi, altro = str(dati.get("occupazione") or ""), " ".join(str(dati.get("altro") or "").split())[:120]
    usi = [u for u in dati.get("usi") or [] if u in USI] if isinstance(dati.get("usi"), list) else []
    prima = _stato()
    if chi in OCCUPAZIONI or altro:
        detto = altro or OCCUPAZIONI[chi][2]
        if detto != prima.get("detto"):
            if prima.get("detto"):
                memoria.dimentica_simili(f"Si occupa di: {prima['detto']}")
            memoria.ricorda(f"Si occupa di: {detto}", "lavoro")
    else:
        detto = ""
    if dati.get("da_sola") in ("si", "chiedi", "no"):
        capacita.imposta_da_sola(dati["da_sola"])
    svegliate, non_prese = [], []
    for u in usi:
        for g in USI[u][2]:
            if g in funzioni.ci_sono() and funzioni.a_riposo(g):  # l'ha scelta adesso: se è nel magazzino si prende
                await funzioni.riprendi("funzione", g)
                (non_prese if funzioni.a_riposo(g) else svegliate).append(funzioni.SERIE[g]["nome"])
    _segna(fatto=time.time(), occupazione=chi if chi in OCCUPAZIONI else "", altro=altro, detto=detto, usi=usi)
    funzioni.mostra()
    dorme = len(funzioni.dormono())
    ciao = "" if config.NOME_UTENTE.lower() in NON_NOMI else f"Piacere, {config.NOME_UTENTE}. " if not prima.get("fatto") else "Fatto. "
    sveglie = f"Ho preparato {', '.join(svegliate[:-1]) + ' e ' + svegliate[-1] if len(svegliate) > 1 else svegliate[0]}. " if svegliate else ""
    if non_prese:
        sveglie += f"{', '.join(non_prese)}: adesso non riesco a scaricare, richiedimelo più tardi. "
    return (f"{ciao}{sveglie}" + (f"Altre {dorme} cose le ho da parte: se me ne chiedi una arriva. " if dorme > 1 else "")
            + "Quello che non so fare lo imparo quando ti serve.")


def salta():
    _segna(saltato=time.time())


def capisci(testo: str) -> bool:
    q = ricordi.semplice(re.sub(r"['’]", " ", testo or "")).removeprefix("morgana ").removesuffix(" morgana").strip()
    return bool(CHIEDE.fullmatch(q))
