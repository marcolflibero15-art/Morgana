"""Scene e protocolli della casa, come J.A.R.V.I.S.

Una scena è un nome e dei passi: «modalità cinema» = abbassa le tapparelle del soggiorno, spegni le luci, metti la
musica. L'utente la crea a voce («quando dico modalità cinema abbassa le tapparelle e spegni le luci») e la fa partire con
«modalità cinema», «attiva la scena cinema», «protocollo cinema».

I passi sono SOLO comandi immediati che Morgana sa fare da sola e subito (casa, musica, volume, app, siti, timer,
concentrazione) e, con l'app Android, alcune cose del telefono (silenzioso, sveglia, torcia, volume, musica):
niente messaggi, niente cervello online. Ogni passo rispetta i permessi di chi parla.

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


def _salva(d: dict):
    memoria.imposta("scene", json.dumps(d, ensure_ascii=False))


def trova(nome: str) -> dict | None:
    s = scene()
    return s.get(chiave(nome))


def dividi(testo: str) -> list[str]:
    """«abbassa le tapparelle, spegni le luci e metti la musica» → tre passi."""
    verbi = (r"accendi|spegni|apri|chiudi|alza|abbassa|metti|ferma|avvia|attiva|riduci|nascondi|mostra|fai partire|"
             r"tira su|tira giu|tira giù|volume|timer|muto")
    pezzi = re.split(rf"\s*(?:,|;|\be poi\b|\bpoi\b|\be (?=(?:{verbi})\b))\s*", testo or "", flags=re.I)
    return [p.strip(" .") for p in pezzi if p and p.strip(" .")]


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

    frase = comandi_rapidi.pulisci(passo)
    if not frase:
        return None
    if passo_telefono(frase):
        return "telefono", frase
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
    return r if r and r[0] in PASSI_AMMESSI else None


def crea(nome: str, passi: list[str] | str) -> dict:
    """{"chiave", "nome", "passi" (quelli buoni), "scartati" (quelli che non si possono fare da soli)}."""
    if isinstance(passi, str):
        passi = dividi(passi)
    elenco = []
    for p in passi or []:
        elenco.extend(dividi(str(p)))
    buoni, scartati = [], []
    for p in elenco[:MAX_PASSI]:
        (buoni if classifica_passo(p) else scartati).append(p)
    k = chiave(nome)
    esito = {"chiave": k, "nome": (nome or "").strip()[:40], "passi": buoni, "scartati": scartati}
    if not k or not buoni:
        return esito
    tutte = scene()
    if k not in tutte and len(tutte) >= MAX_SCENE:
        esito["scartati"] = elenco
        esito["passi"] = []
        esito["troppe"] = True
        return esito
    tutte[k] = {"nome": esito["nome"] or k, "passi": buoni, "creata": time.time()}
    _salva(tutte)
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
             "protocollo": k in PROTOCOLLI} for k, v in scene().items()]


async def esegui(nome: str, ctx) -> str:
    """Fa i passi uno dopo l'altro (con i permessi di chi parla) e lo dice in una frase."""
    from . import comandi_rapidi

    k = chiave(nome)
    scena = scene().get(k)
    if not scena:
        return f"NON FATTO: non c'è una scena «{nome}». Quelle che ci sono: " + (
            ", ".join(s["nome"] for s in elenco()) or "nessuna") + "."
    fatti, non_fatti = [], []
    for passo in scena["passi"]:
        c = classifica_passo(passo)
        if not c:
            non_fatti.append(passo)
            continue
        if c[0] == "telefono":  # una cosa del telefono: la fa l'app Android (solo per l'utente)
            from . import cellulare

            if getattr(ctx, "livello", "") != "proprietario":
                non_fatti.append(passo + " (il telefono lo comanda solo l'utente)")
            elif not cellulare.collegato():
                non_fatti.append(passo + " (l'app del telefono non è collegata)")
            else:
                azione, dati = passo_telefono(c[1])
                r = await cellulare.comanda(azione, dati)
                (fatti if r.get("ok") else non_fatti).append(passo)
            continue
        try:
            r = await comandi_rapidi.esegui(*c, ctx=ctx)
        except Exception as e:  # noqa: BLE001
            log.warning("Passo «%s» della scena %s non riuscito: %s", passo, k, e)
            r = None
        if isinstance(r, dict):
            r = r.get("testo")
        if r and not str(r).startswith("NON FATTO") and "permesso" not in str(r):
            fatti.append(passo)
        else:
            non_fatti.append(passo + (" (non hai il permesso)" if r and "permesso" in str(r) else ""))
    nome_detto = NOMI_PROTOCOLLI.get(k) or f"«{scena.get('nome') or k}»"
    testo = ""
    if fatti:
        testo = f"Scena {nome_detto}: " + ", ".join(fatti) + "."
    if non_fatti:
        testo += (" " if testo else "") + "Non riuscito: " + ", ".join(non_fatti) + "."
    return testo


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
