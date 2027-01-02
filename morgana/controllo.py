"""Il controllo generale: «Morgana, controlla se funziona tutto». Guarda una per una le parti di Morgana (microfono,
ascolto, chiavi, cervelli, internet, voce, scheda video, modelli in download, disco, codice del PC, telefono) e dice
a parole cosa non va e come sistemarlo, così l'utente non resta con «non funziona e non so perché».
"""
import asyncio
import logging
import os
import time

import httpx

from . import chiavi, codice_pc, config, llm, memoria, sistema, voce

log = logging.getLogger("morgana.controllo")
OK, ATTENZIONE, PROBLEMA = "ok", "attenzione", "problema"
SIMBOLI = {OK: "✅", ATTENZIONE: "⚠️", PROBLEMA: "❌"}
DETTI = {"🎙️ Microfono": "il microfono", "🌐 Internet": "internet", "🔑 Chiavi": "le chiavi",
         "🧠 Cervelli": "i cervelli", "🗣️ Voce": "la mia voce", "🧊 Modelli 3D e video": "i modelli 3D e video ancora "
         "in download", "💾 Disco": "lo spazio sul disco", "👤 La tua voce": "il riconoscimento della tua voce",
         "🔒 Codice del PC": "il codice del PC da scegliere", "📱 Telefono": "l'app del telefono",
         "📄 Documenti": "la ricerca nei documenti"}
MODELLI_GRANDI = {"VAST-AI--TripoSG": ("3D", 7.9), "Lightricks--LTX-Video": ("video", 6.4),
                  "city96--t5-v1_1-xxl-encoder-bf16": ("video (lettore delle descrizioni)", 9.5)}


def _microfono() -> tuple[str, str]:
    from . import orecchio as o

    try:
        import sounddevice as sd

        predefinito = sd.query_devices(sd.default.device[0])["name"]
    except Exception as e:  # noqa: BLE001
        return PROBLEMA, f"Non trovo nessun microfono ({e}). Controlla che sia collegato."
    if not o.orecchio.attivo:
        return ATTENZIONE, "L'ascolto continuo è spento: riaccendilo con il pulsante «Ascolto continuo»."
    in_uso = o.orecchio.microfono or predefinito
    if o.orecchio.finto and not o.orecchio.sente():
        return PROBLEMA, (f"{o.SENZA_MICROFONO}: c'è solo «{in_uso}», che è di un programma e dà silenzio. Collega il tuo: "
                          "lo uso da sola in pochi secondi. Intanto puoi parlarmi dal telefono.")
    if o.virtuale(predefinito):
        return ATTENZIONE, (f"Il microfono predefinito di Windows è un cavo virtuale («{predefinito}»): io ascolto "
                            f"comunque «{in_uso}», ma gli altri programmi no. Rimetti il tuo in Impostazioni → "
                            "Sistema → Audio → Input.")
    return OK, f"Ti ascolto con «{in_uso}»."


async def _internet() -> tuple[str, str]:
    try:
        async with httpx.AsyncClient(timeout=6) as c:
            await c.get("https://www.gstatic.com/generate_204")
        return OK, "Internet funziona."
    except httpx.HTTPError:
        return PROBLEMA, "Internet non risponde: senza, non ho i cervelli online né la trascrizione precisa."


async def _chiavi() -> tuple[str, str]:
    mancano, sbagliate, buone = [], [], []
    for c in chiavi.CHIAVI:
        valore = config.env(c["nome"])
        if not valore:
            if c["livello"] != "facoltativa":
                mancano.append(c["servizio"])
            continue
        esito = await chiavi.prova(c["nome"], valore)
        (sbagliate if esito == "non valida" else buone).append(c["servizio"])
    if sbagliate or "Groq" in mancano:
        return PROBLEMA, (f"Chiavi da sistemare: {', '.join(sbagliate + mancano)}. Aprile da ❓ Tutorial → 🔑 Chiavi "
                          "(lì c'è anche il link per averne una nuova, gratis).")
    if mancano:
        return ATTENZIONE, f"Manca la chiave di {', '.join(mancano)}: con quella ho più cervelli. Tutorial → 🔑 Chiavi."
    return OK, f"Le chiavi funzionano ({', '.join(buone)})."


def _cervelli() -> tuple[str, str]:
    adesso = time.time()
    liberi = [p.nome for p in llm.PROVIDERS.values() if p.pausa_fino <= adesso]
    fermi = [(p.nome, p.pausa_fino - adesso) for p in llm.PROVIDERS.values() if p.pausa_fino > adesso]
    if not llm.PROVIDERS:
        return PROBLEMA, "Non ho nessun cervello: mancano le chiavi."
    testo = f"{len(liberi)} cervelli su {len(llm.PROVIDERS)} pronti."
    if fermi:
        attesa = min(s for _, s in fermi)
        testo += (f" {len(fermi)} hanno finito la quota gratuita per ora (il primo torna tra "
                  f"{'%d minuti' % (attesa // 60 + 1) if attesa < 3600 else '%d ore' % (attesa // 3600 + 1)}).")
    return (OK if len(liberi) >= 3 else ATTENZIONE if liberi else PROBLEMA), testo


async def _voce() -> tuple[str, str]:
    motore, nome = voce.scelta()
    if voce.eleven_accesa():
        conto = await voce.eleven_conto(forza=True)
        pausa = voce.eleven_in_pausa()
        rimasti = voce.eleven_crediti_rimasti()
        crediti = f" {int(rimasti)} crediti rimasti questo mese." if rimasti is not None else ""
        if pausa:
            perche = {"quota_exceeded": "crediti del mese finiti", "invalid_api_key": "la chiave non è valida",
                      "missing_permissions": "alla chiave manca il permesso «Text to Speech»",
                      "detected_unusual_activity": "ElevenLabs ha bloccato per qualche ora l'uso gratuito (VPN?)",
                      }.get(pausa, "ElevenLabs non risponde")
            return ATTENZIONE, f"ElevenLabs in pausa ({perche}): intanto parlo con la voce {nome}.{crediti}"
        if conto and conto["limite"] and rimasti is not None and rimasti < conto["limite"] * 0.1:
            return ATTENZIONE, f"Parlo con ElevenLabs, ma i crediti stanno finendo:{crediti}"
        return OK, f"Parlo con ElevenLabs (voce {voce.eleven_voce_nome() or 'scelta da me'}).{crediti}"
    if motore != "locale":
        return OK, f"Parlo con la voce {nome}."
    pc = voce.motore_pc(nome)
    if not pc:
        return PROBLEMA, "Il programma della mia voce non è installato: rifai installa.bat."
    stato = await voce.stato_pc(pc)
    if stato is None:
        return OK, f"La mia voce ({nome}) si accende da sola quando parlo."
    if stato.get("errore"):
        return PROBLEMA, f"La mia voce ha un problema: {str(stato['errore'])[:160]}"
    return OK, f"La mia voce ({nome}) è {'pronta' if stato.get('pronta') else 'in preparazione'}."


def _modelli() -> tuple[str, str]:
    diretti = voce.CARTELLA_LOCALE / "modelli" / "diretti"
    mancano = []
    for cartella, (uso, gb) in MODELLI_GRANDI.items():
        c = diretti / cartella
        if (c / ".completo").exists():
            continue
        fatti = 0
        for f in c.rglob("*") if c.exists() else []:
            if f.is_file():
                try:
                    with open(f, "rb") as aperto:  # la dimensione vera, anche dei file che si stanno scrivendo
                        aperto.seek(0, os.SEEK_END)
                        fatti += aperto.tell()
                except OSError:
                    pass
        mancano.append(f"{uso} {min(99, int(100 * fatti / (gb * 1e9)))}%")
    if not mancano:
        return OK, "I modelli per 3D e video sono scaricati."
    return ATTENZIONE, (f"Sto ancora scaricando i modelli: {', '.join(mancano)}. Finché non finiscono, 3D e video "
                        "non sono pronti (con me accesa il download va avanti da solo).")


def _disco() -> tuple[str, str]:
    dischi = sistema.stato(completo=False).get("dischi", [])
    pieni = [d for d in dischi if d["liberi_gb"] < 15]
    if pieni:
        return ATTENZIONE, "Disco quasi pieno: " + ", ".join(f"{d['disco']} ({d['liberi_gb']} GB liberi)" for d in pieni)
    return OK, "Spazio sul disco: " + ", ".join(f"{d['disco']} {d['liberi_gb']} GB liberi" for d in dischi[:3]) + "."


def _voci() -> tuple[str, str]:
    voci = memoria.voci()
    if not voci:
        return ATTENZIONE, "Non ho ancora nessuna voce registrata, quindi tratto tutti come te (pulsante «Voci»)."
    if not any(v["livello"] == "proprietario" for v in voci):
        return ATTENZIONE, "Non ho registrata la tua voce come proprietario (pulsante «Voci»)."
    return OK, "Riconosco la tua voce."


def _codice() -> tuple[str, str]:
    if codice_pc.impostato():
        return OK, "Il codice del PC è impostato: se non ti riconosco bene, te lo chiedo."
    return ATTENZIONE, ("Il codice del PC non è ancora scelto (Tutorial → 🔒 Codice del PC): quando non ti riconosco "
                        "bene, per le cose delicate non posso chiedertelo.")


def _telefono() -> tuple[str, str]:
    from . import remoto

    try:
        s = remoto.aggiorna()
    except Exception:  # noqa: BLE001
        s = dict(remoto.stato)
    if not s.get("installato"):
        return OK, "L'app del telefono funziona con lo stesso Wi-Fi (Tailscale non è installato)."
    if not s.get("acceso"):
        return ATTENZIONE, "Tailscale è spento: fuori casa l'app del telefono non mi raggiunge. Aprilo e accedi."
    return OK, "L'app del telefono mi raggiunge anche fuori casa (Tailscale acceso)."


def _app_android() -> tuple[str, str]:
    """L'app Android: collegata? aggiornata? i permessi che servono di più sono accesi?"""
    from . import cellulare

    pronta = cellulare.versione_pronta()
    if not cellulare.collegato():
        if not pronta:
            return OK, "L'app Android non è ancora stata creata su questo PC (si fa con app_telefono\\crea_app.ps1)."
        return ATTENZIONE, ("L'app Android non è collegata adesso: se l'hai installata, aprila una volta (e accendi "
                            "«🔋 Sempre collegata»); se no si scarica dal link per installare.")
    info = cellulare.info()
    versione = cellulare._numero(info.get("versione"))
    permessi = info.get("permessi") or {}
    mancano = [nome for chiave, nome in (("sopra_le_app", "aprire le app da sola"),) if permessi.get(chiave) is False]
    if pronta and versione < pronta:
        return ATTENZIONE, (f"L'app Android è collegata ma vecchia ({info.get('versione')}): c'è la 1.{pronta}, "
                            "riscaricala dal link per installare (si installa sopra).")
    if mancano:
        return ATTENZIONE, (f"L'app Android è collegata ({info.get('testo', 'telefono')}), ma va acceso: "
                            f"{', '.join(mancano)} (nell'app: ☰ → ⚙️ Impostazioni → 📱 Cosa può fare sul telefono).")
    return OK, f"L'app Android è collegata e aggiornata ({info.get('testo', 'telefono')}, {info.get('versione', '?')})."


def _documenti() -> tuple[str, str]:
    from . import documenti

    s = documenti.stato()
    if not s["documenti"]:
        return OK, ("Non ho ancora letto i tuoi documenti per cercarci dentro: lo faccio da sola quando non usi il PC "
                    "(o dimmi «aggiorna i documenti»).")
    return OK, f"Posso cercare dentro {s['documenti']} tuoi documenti."


async def controlla() -> dict:
    """{"righe": [(stato, parte, testo)], "da_sistemare": n}. Ogni controllo è separato: se uno si rompe, gli altri no."""
    controlli = [("🎙️ Microfono", _microfono), ("🌐 Internet", _internet), ("🔑 Chiavi", _chiavi),
                 ("🧠 Cervelli", _cervelli), ("🗣️ Voce", _voce), ("🧊 Modelli 3D e video", _modelli),
                 ("💾 Disco", _disco), ("👤 La tua voce", _voci), ("🔒 Codice del PC", _codice),
                 ("📱 Telefono", _telefono), ("📲 App Android", _app_android), ("📄 Documenti", _documenti)]

    async def uno(funzione):
        try:
            if asyncio.iscoroutinefunction(funzione):
                return await asyncio.wait_for(funzione(), 25)
            return await asyncio.wait_for(asyncio.to_thread(funzione), 25)
        except Exception as e:  # noqa: BLE001
            log.warning("Controllo %s non riuscito: %s", funzione.__name__, e)
            return ATTENZIONE, f"Non sono riuscita a controllarlo ({type(e).__name__})."

    esiti = await asyncio.gather(*(uno(f) for _, f in controlli))
    righe = [(stato, parte, testo) for (parte, _), (stato, testo) in zip(controlli, esiti)]
    log.info("Controllo generale: %s", ", ".join(f"{p} {s}" for s, p, _ in righe))
    return {"righe": righe, "da_sistemare": sum(s != OK for s, _, _ in righe)}


def scheda(esito: dict) -> str:
    righe = [f"{SIMBOLI[s]} **{p}** — {t}" for s, p, t in esito["righe"]]
    intro = ("Tutto a posto: funziona tutto." if not esito["da_sistemare"] else
             f"{esito['da_sistemare']} cose da guardare (in cima le più importanti).")
    ordine = {PROBLEMA: 0, ATTENZIONE: 1, OK: 2}
    righe = [r for _, r in sorted(zip([ordine[s] for s, _, _ in esito["righe"]], righe), key=lambda x: x[0])]
    return intro + "\n\n" + "\n\n".join(righe)


def a_voce(esito: dict) -> str:
    """Il riassunto da dire: solo ciò che non va (il resto è nel riquadro)."""
    totale = len(esito["righe"])
    if not esito["da_sistemare"]:
        return f"Ho controllato {totale} cose: funziona tutto."
    ordine = {PROBLEMA: 0, ATTENZIONE: 1}
    guai = sorted((r for r in esito["righe"] if r[0] != OK), key=lambda r: ordine[r[0]])
    nomi = [DETTI.get(p, p) for _, p, _ in guai]
    elenco = nomi[0] if len(nomi) == 1 else ", ".join(nomi[:-1]) + " e " + nomi[-1]
    frase = f"Ho controllato {totale} cose: {totale - len(guai)} vanno bene, da guardare {elenco}."
    if guai[0][0] == PROBLEMA:  # il guaio vero si dice per intero
        frase += " " + guai[0][2]
    return frase + " Ti ho scritto i dettagli nel riquadro."
