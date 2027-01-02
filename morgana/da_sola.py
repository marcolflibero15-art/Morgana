"""La pagina «Da sola»: gli automatismi, quello che l'utente ripete e quello che le ha mostrato. Qui si mettono insieme per la finestra,
e si capisce a quale dei tre parla una frase."""
import asyncio

from . import abitudini, automatismi, conoscersi, funzioni, mostrami, regalo

MODULI = {"mostrami": mostrami, "automatismi": automatismi}


def stato() -> dict:
    from . import capacita

    return {"automatismi": automatismi.stato(), "abitudini": abitudini.stato(), "mostrati": mostrami.stato(), "in_corso": dict(automatismi.in_corso) or None,
            "funzioni": [{"id": s["id"], "nome": s["nome"], "icona": s["icona"]} for s in capacita.attive()]}


async def azione(dati: dict) -> str:
    """Dalla pagina. Restituisce cosa dire; i Problema li gestisce chi chiama."""
    cosa, fai, uno = str(dati.get("cosa") or ""), str(dati.get("azione") or ""), str(dati.get("id") or "")
    detto = ""
    if cosa == "automatismo":
        if fai == "crea":
            a = automatismi.crea(dati.get("quando") if isinstance(dati.get("quando"), dict) else {}, dati.get("passi") if isinstance(dati.get("passi"), list) else [],
                                 str(dati.get("nome") or ""))
            funzioni.tocca("da_sola")
            detto = f"Fatto. {automatismi.a_parole(a)}."
        elif fai in ("accendi", "spegni"):
            if not automatismi.accendi(uno, fai == "accendi"):
                raise automatismi.Problema("quello non lo trovo")
        elif fai == "togli":
            automatismi.togli(uno)
        elif fai == "rimetti":
            automatismi.rimetti(uno)
        elif fai == "annulla":
            detto = await asyncio.to_thread(automatismi.annulla, uno)
        elif fai == "prova":
            detto = await automatismi.provalo(uno)
        else:
            raise automatismi.Problema("non ho capito cosa fare")
    elif cosa == "abitudine":
        if fai in ("si", "no"):
            detto = await abitudini.dalla_pagina(str(dati.get("firma") or ""), fai == "si")
        else:
            abitudini.imposta(fai == "guarda")
    elif cosa == "mostrato":
        if fai == "guarda":
            funzioni.tocca("da_sola")
            detto = await mostrami.comincia(str(dati.get("nome") or ""))
        elif fai == "finito":
            detto = await mostrami.finito()
        elif fai == "lascia":
            detto = await mostrami.lascia_stare()
        elif fai == "rifai":  # premere «Rifai» è già il sì: cosa farà è scritto lì sopra
            testi = [str(t)[:4000] for t in dati.get("testi") or []] if isinstance(dati.get("testi"), list) else []
            detto = await mostrami.rifai(uno, testi)
        elif fai == "continua":
            detto = await mostrami.continua()
        elif fai == "ferma":
            mostrami.ferma()
        elif fai == "togli":
            mostrami.togli(uno)
        elif fai == "rimetti":
            mostrami.rimetti(uno)
        elif fai == "cambia":
            await asyncio.to_thread(lambda: mostrami.cambia(uno, **{k: dati[k] for k in ("passo", "via", "chiedi", "nome", "sempre") if k in dati}))
        else:
            raise mostrami.Problema("non ho capito cosa fare")
    else:
        raise automatismi.Problema("non ho capito cosa fare")
    await automatismi.avvisa_pagina()
    return detto


# --- A voce e in chat, senza cervello ------------------------------------------------------------------------------------------------------
def capisci(testo: str) -> str:
    """«mostrami:finito», «automatismi:crea»… oppure ""."""
    for nome, modulo in MODULI.items():  # prima mostrami: mentre guarda, «ho finito» è per lui
        cosa = modulo.capisci(testo)
        if cosa:
            return f"{nome}:{cosa}"
    if len((testo or "").split()) <= 14:
        cosa = abitudini.capisci(testo)
        if cosa:
            return f"abitudini:{cosa}"
        cosa = regalo.capisci(testo)
        if cosa:
            return f"regalo:{cosa}"
        if conoscersi.capisci(testo):
            return "conoscersi:apri"
    return ""


async def a_voce(quale: str, testo: str, ctx) -> str | dict | None:
    nome, cosa = quale.split(":", 1)
    if nome == "conoscersi":
        return {"testo": "Volentieri: quattro domande, ci mettiamo un attimo.", "ui": [{"tipo": "conoscersi"}]}
    if nome == "regalo":
        return await regalo.a_voce(cosa, testo)
    if nome == "abitudini":
        return await abitudini.a_voce(cosa)
    funzioni.tocca("da_sola")
    if nome == "mostrami":
        return await mostrami.a_voce(cosa, testo, ctx)
    return await automatismi.a_voce(cosa, testo)
