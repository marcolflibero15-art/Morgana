"""La casa a voce, subito e senza cervelli online: «luci al 30%», «luce rossa in salotto», «metti il riscaldamento a 21»,
«la porta è aperta?», «quanto sto consumando?».

`capisci(frase)` riceve la frase già pulita (comandi_rapidi.pulisci) e restituisce gli argomenti per lo strumento «casa»,
oppure None: allora decide il cervello. Quello che non è chiaro o non c'è in casa non lo indovina.
"""
import re

from . import domotica
from .casa_marche import BIANCHI, COLORI

_LUCE = r"(?:luc[ei]|lampad\w*|lampadari\w*|farett\w*|led|strisci\w*|strisce|plafonier\w*|abat ?jour|piantan\w*)"
_CLIMA = (r"(?:clima|termostat\w*|riscaldament\w*|condizionator\w*|climatizzator\w*|aria condizionata|caldaia|termosifon\w*|"
          r"calorifer\w*|temperatura)")
_VARCO = r"(?:cancell[oi]|garage|box|portone|serratura|porta d ingresso|porta di casa|porta blindata)"
_ART = r"(?: tutte| tutti)?(?: la| le| il| lo| i| gli| l| una| un| delle)?"
_DOVE = r"(?: (?:del|della|dello|dell|dei|delle|in|nel|nella|nello|nell|di|a|al|alla|sul|sulla) (?P<dove>(?!un grad|mezzo grad|\d)[a-zàèéìòù ]{2,30}?))?"
_PCT = r"(?:al|a|all|alla|fino al|su) (?P<n>\d{1,3}|metà|meta|massimo|minimo)(?: ?%| per ?cento)?"
_NOMI_COLORI = {k[:-1] + f: k for k in COLORI if k[-1] == "o" for f in "oaei"} | {k: k for k in COLORI} | {
    "bianche": "bianco", "bianca": "bianco", "bianco": "bianco", "gialle": "giallo", "turchesi": "turchese", "arancioni": "arancione",
    "arancio": "arancione", "verdi": "verde", "celesti": "celeste"}
_CALDI = {"calda": "caldo", "caldo": "caldo", "calde": "caldo", "fredda": "freddo", "freddo": "freddo", "fredde": "freddo",
          "neutra": "neutro", "neutro": "neutro", "neutre": "neutro", "naturale": "neutro"}
_COLORE = r"(?P<colore>" + "|".join(sorted(_NOMI_COLORI, key=len, reverse=True)) + r")(?: (?P<tono>" + "|".join(_CALDI) + r"))?"
_TONO = r"(?:luce |tonalità |tono )?(?P<solo_tono>" + "|".join(_CALDI) + r")"
_VERBI_LUCE = r"(?:metti|mettimi|imposta|porta|regola|abbassa|alza|accendi|accendimi|fai|cambia|colora|voglio)"
_GRADI = r"(?P<g>\d{1,2})(?: e (?P<mezzo>mezz[oa])| (?P<dec>\d))?(?: grad[oi])?"

_F = [(nome, re.compile(r)) for nome, r in (
    ("luminosita", rf"(?:{_VERBI_LUCE}(?P<tutti>{_ART}) )?(?P<cosa>{_LUCE}){_DOVE} {_PCT}"),
    ("piu_meno", rf"(?P<v>abbassa|abbassami|attenua|riduci|alza|alzami|aumenta)(?: un po| un pochino| un poco)?(?P<tutti>{_ART})"
                 rf" (?P<cosa>{_LUCE}){_DOVE}(?: un po| un pochino| un poco)?"),
    ("piu_meno", rf"(?:fai |metti |voglio )?(?P<v>più|piu|meno) (?P<cosa>luce){_DOVE}"),
    ("colore", rf"(?:{_VERBI_LUCE}(?P<tutti>{_ART}) )?(?P<cosa>{_LUCE}){_DOVE}(?: (?:di|in|sul|al|color|colore|di colore))? (?:{_COLORE}|{_TONO})"),
    ("colore", rf"(?:{_VERBI_LUCE}(?P<tutti>{_ART}) )?(?P<cosa>{_LUCE}) (?:{_COLORE}|{_TONO}){_DOVE}"),
    ("gradi", rf"(?:metti|mettimi|imposta|porta|regola|alza|abbassa)(?P<tutti>{_ART}) (?P<cosa>{_CLIMA}){_DOVE} (?:a|su|fino a) {_GRADI}"),
    ("gradi", rf"(?:metti|mettimi|imposta|voglio) {_GRADI}(?<=gradi){_DOVE}"),
    ("clima_piu_meno", rf"(?P<v>alza|abbassa|aumenta|riduci)(?: un po| di poco)?(?P<tutti>{_ART}) (?P<cosa>{_CLIMA}){_DOVE}"
                       rf"(?: un po| di poco| di (?P<q>un|mezzo|\d) grad[oi])?"),
    ("clima", rf"(?P<v>accendi|accendimi|spegni|spegnimi)(?P<tutti>{_ART}) (?P<cosa>{_CLIMA}){_DOVE}"),
    ("modo", rf"(?:metti|imposta)(?P<tutti>{_ART}) (?P<cosa>{_CLIMA}){_DOVE} (?:in|a|su|sul|in modalità) "
             r"(?P<modo>caldo|riscaldamento|freddo|raffreddamento|automatico|deumidificazione|ventilazione|ventola)"),
    ("varco", rf"(?P<v>apri|aprimi|sblocca|chiudi|chiudimi|blocca)(?P<tutti>{_ART}) (?P<cosa>{_VARCO})"),
    ("gradi_dove", r"(?:quanti gradi (?:ci sono|fanno|ho|abbiamo)|che temperatura (?:c è|c e|fa|abbiamo|ho)|quanto (?:fa caldo|fa freddo))"
                   r" (?:in |nel |nella |dentro|a )(?P<dove>[a-zàèéìòù ]{2,30})?"),
    ("umidita", r"(?:che|quanta) umidità (?:c è|c e|abbiamo|ho) (?:in |nel |nella |dentro|a )(?P<dove>[a-zàèéìòù ]{2,30})?"),
    ("stato", rf"(?:è|sono|e) (?:apert|chius|acces|spent)[aoie](?: ancora)?(?P<tutti>{_ART}) (?P<cosa>[a-zàèéìòù ]{{3,40}})"),
    ("stato", r"(?:la |il |le |i |l )(?P<cosa>[a-zàèéìòù ]{3,40}?) (?:è|sono) (?:ancora )?(?:apert|chius|acces|spent)[aoie]"),
    ("aperte", r"(?:ho lasciato|c è|ci sono|quali sono le)(?: qualche| delle)? (?P<cosa>port[ae]|finestr[ae])(?: o finestre| o porte| e finestre)? apert[ae]"),
    ("accese", r"(?:quali|che) luci (?:sono|ho lasciato) accese|(?:ho lasciato|ci sono) (?:delle )?luci accese"),
    ("consumi", r"(?:quanto|quanta corrente|quanta energia) (?:sto|stiamo) (?:consumando|usando)(?: in casa| adesso)?|"
                r"(?:dimmi |mostrami )?(?:i )?consumi (?:di|della|in) casa|quanto consuma (?:la )?casa"),
)]
_CASA = {"casa", "tutta la casa", "tutte le stanze", "dentro", "casa mia", ""}


def _numero(m) -> int:
    n = m["n"]
    return {"metà": 50, "meta": 50, "massimo": 100, "minimo": 5}.get(n) or min(100, int(n) if n.isdigit() else 50)


def _gradi(m) -> float:
    return int(m["g"]) + (0.5 if m["mezzo"] else int(m["dec"]) / 10 if m["dec"] else 0)


def capisci(frase: str, senza_casa: bool = False) -> dict | None:
    """`senza_casa`: la frase è fatta bene, anche se i dispositivi non ci sono ancora (per i passi di una scena)."""
    if len(frase.split()) > 14:
        return None
    for nome, espressione in _F:
        m = espressione.fullmatch(frase)
        if not m:
            continue
        g = m.groupdict()
        dove = (g.get("dove") or "").strip()
        a = {"dispositivo": (g.get("cosa") or "").strip(), "stanza": "" if dove in _CASA else dove,
             "tutti": "tutt" in (g.get("tutti") or "") or (dove in _CASA and bool(dove))}
        if nome == "luminosita":
            a |= {"azione": "luminosita", "valore": _numero(m)}
        elif nome == "piu_meno":
            a["azione"] = "piu" if g["v"][:2] in ("al", "au", "pi") else "meno"
        elif nome == "colore":
            tono = _CALDI.get(g.get("solo_tono") or g.get("tono") or "")
            colore = _NOMI_COLORI.get(g.get("colore") or "", "")
            a |= {"azione": "bianco", "colore": tono or "neutro"} if tono or colore == "bianco" else {"azione": "colore", "colore": colore}
        elif nome == "gradi":
            gradi = _gradi(m)
            if not 5 <= gradi <= 30:
                return None
            a |= {"azione": "temperatura", "valore": gradi, "tipo": "clima"}
        elif nome == "clima_piu_meno":
            q = g.get("q")
            a |= {"azione": "piu" if g["v"][:2] in ("al", "au") else "meno", "tipo": "clima",
                  "valore": 0.5 if q == "mezzo" else int(q) if q and q.isdigit() else 1}
        elif nome == "clima":
            a |= {"azione": "accendi" if g["v"].startswith("acc") else "spegni", "tipo": "clima"}
        elif nome == "modo":
            modo = {"riscaldamento": "caldo", "raffreddamento": "freddo", "deumidificazione": "deumidifica",
                    "ventilazione": "ventola"}.get(g["modo"], g["modo"])
            a |= {"azione": "modo", "valore": modo, "tipo": "clima"}
        elif nome == "varco":
            a["azione"] = "chiudi" if g["v"] in ("chiudi", "chiudimi", "blocca") else "apri"
            a["tipo"] = "varco"
        elif nome in ("gradi_dove", "umidita"):
            a |= {"azione": "stato", "misura": "temperatura" if nome == "gradi_dove" else "umidita"}
        elif nome == "stato":
            a["azione"] = "stato"
        elif nome == "aperte":
            a |= {"azione": "aperte", "dispositivo": ""}
        elif nome == "accese":
            a = {"azione": "accese"}
        else:
            a = {"azione": "consumi"}
        if a.get("tipo") == "clima" and a["dispositivo"] in ("temperatura", ""):
            a["dispositivo"] = ""
        if senza_casa:
            return a if a["azione"] not in ("stato", "consumi", "accese", "aperte") else None
        if a["azione"] in ("consumi", "accese", "aperte"):
            return a
        trovati = domotica.trova(a["dispositivo"], a["stanza"], a.get("tipo", ""), a["tutti"], a.get("misura", ""))
        if a.get("misura") == "temperatura" and not trovati:
            trovati = domotica.trova("", a["stanza"], "clima", True)
        # «accendi il condizionatore» quando è attaccato a una presa: lo fa la regola di sempre
        return a if trovati else None
    return None


async def esegui(a: dict, ctx) -> str | None:
    """La risposta da dire, o None se ci deve pensare il cervello (non è chiaro quale)."""
    from . import config, permessi, strumenti

    if a["azione"] in ("accese", "aperte"):
        if a["azione"] == "aperte" and not permessi.puo(ctx, "varchi"):
            return _rifiuto(ctx)
        elenco = await domotica.elenco_con_stato([d for d in domotica.dispositivi() if (
            d["tipo"] == "luce" if a["azione"] == "accese" else d.get("misura") in ("porta", "finestra") or d["tipo"] == "varco")])
        if not elenco:
            return None
        si = [d for d in elenco if d.get("raggiungibile") and (d.get("acceso") if a["azione"] == "accese" else d.get("attivo") or d.get("aperto"))]
        parola = "acces" if a["azione"] == "accese" else "apert"
        if not si:
            return "Nessuna luce accesa." if a["azione"] == "accese" else "È tutto chiuso."
        return f"{'È' if len(si) == 1 else 'Sono'} {parola}{'a' if len(si) == 1 else 'e'}: " + ", ".join(domotica.nome_pieno(d) for d in si) + "."
    esito = str(await strumenti.esegui("casa", {k: v for k, v in a.items() if v is not None and v is not False and v != ""}, ctx))
    if "non ha il permesso" in esito[:80]:
        return _rifiuto(ctx)
    if esito.startswith("AZIONE PREPARATA"):
        cosa = esito.split(":", 1)[1].split(". Riassumi", 1)[0].strip()
        return f"{cosa[:1].upper()}{cosa[1:]}: confermi?"
    if esito.startswith("NON FATTO: ") and " non è una luce a colori" in esito or " si accende e si spegne soltanto" in esito:
        return esito.removeprefix("NON FATTO: ")  # non c'è niente da ragionare: la luce è fatta così
    if esito.startswith("NON FATTO") or "codice" in esito.lower()[:80]:
        return None
    return esito


def _rifiuto(ctx) -> str:
    from . import config, voce

    nome = "" if not ctx.parlante or ctx.parlante == voce.SCONOSCIUTA else f", {ctx.parlante}"
    return f"Mi dispiace{nome}, questo non posso farlo per te: il permesso lo dà {config.NOME_UTENTE} dall'app del telefono."
