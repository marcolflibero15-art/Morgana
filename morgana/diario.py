"""Diario dell'utente: note dettate («scrivi nel diario che...») e, ogni sera, il riepilogo della giornata detto a voce
(cosa ha fatto con Morgana, spese, concentrazione, partite, domani). Restano salvati: «cosa ho fatto martedì?»."""
import asyncio
import logging
import time
from datetime import datetime, timedelta

from . import config, llm, memoria

log = logging.getLogger("morgana.diario")
ORA_RIEPILOGO = "21:30"  # si può cambiare a voce (strumento diario, azione orario)


def oggi() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _limiti(giorno: str) -> tuple[float, float]:
    inizio = datetime.strptime(giorno, "%Y-%m-%d")
    return inizio.timestamp(), (inizio + timedelta(days=1)).timestamp()


def _giorno_a_parole(giorno: str) -> str:
    from .cervello import GIORNI
    from .strumenti import MESI

    d = datetime.strptime(giorno, "%Y-%m-%d")
    differenza = (datetime.now().date() - d.date()).days
    prefisso = {0: "oggi, ", 1: "ieri, "}.get(differenza, "")
    return f"{prefisso}{GIORNI[d.weekday()]} {d.day} {MESI[d.month - 1]}"


def scrivi(testo: str, giorno: str = "") -> str:
    testo = (testo or "").strip()
    if not testo:
        return "Cosa vuoi che scriva nel diario?"
    giorno = giorno or oggi()
    memoria.scrivi_diario(giorno, testo[:4000])
    return "Scritto nel diario di " + ("oggi." if giorno == oggi() else _giorno_a_parole(giorno) + ".")


def fatti_del_giorno(giorno: str) -> list[str]:
    """Quello che risulta dai dati di Morgana per quel giorno (senza cervello): richieste, spese, studio, partite."""
    from . import comandi_rapidi, spese

    da, a = _limiti(giorno)
    righe = []
    # i comandi (spese, studio, diario, musica, aprire siti...) hanno già le loro righe qui sotto, con i dati veri:
    # tra le richieste confonderebbero («devo studiare un'ora» non vuol dire che l'abbia fatto)
    # (le domande di studio e le ricerche invece restano: «ha chiesto della fotosintesi» racconta la giornata)
    def comando(testo: str) -> bool:
        r = comandi_rapidi.riconosci(testo)
        return bool(r) and not r[0].startswith(("approfondisci_", "seguito_"))

    richieste = [m["testo"] for m in memoria.messaggi_tra(da, a)
                 if m["ruolo"] == "user" and (m.get("parlante") or config.NOME_UTENTE) == config.NOME_UTENTE
                 and not comando(m["testo"])]
    if richieste:
        righe.append(f"Richieste a Morgana ({len(richieste)}): " + " | ".join(r[:110] for r in richieste[-40:]))
    lista_spese = memoria.spese_tra(da, a)
    if lista_spese:
        righe.append(f"Spese del giorno: {spese.euro(sum(s['importo'] for s in lista_spese))} in tutto (" +
                     ", ".join(f"{spese.euro(s['importo'])} {s['descrizione']}" for s in lista_spese[:10]) + ")")
        if spese.budget():  # detto chiaro, se no il cervello tira a indovinare
            m_da, m_a, _ = spese.periodo(datetime.strptime(giorno, "%Y-%m-%d").strftime("%Y-%m"))
            nel_mese = sum(s["importo"] for s in memoria.spese_tra(m_da, min(m_a, a)))
            stato = "superato" if nel_mese > spese.budget() else "non ancora superato"
            righe.append(f"Budget del mese {spese.euro(spese.budget())}: spesi finora nel mese {spese.euro(nel_mese)} "
                         f"({stato}).")
    sessioni = memoria.concentrazione_tra(da, a)
    if sessioni:
        righe.append(f"Concentrazione: {round(sum(s['minuti'] for s in sessioni))} minuti" +
                     "".join(f" ({s['compito']})" for s in sessioni if s["compito"])[:200])
    interrogazioni = memoria.quiz_tra(da, a)
    if interrogazioni:
        righe.append("Quiz di studio: " + ", ".join(f"{q['argomento']} {q['giuste']:g} su {q['totale']}"
                                                    for q in interrogazioni))
    partite = memoria.partite_lol(30, da, a)
    if partite:
        vinte = sum(p["risultato"] == "Win" for p in partite)
        righe.append(f"League of Legends: {len(partite)} partite, {vinte} vinte (" +
                     ", ".join(f"{p['campione']} {p['kills']}/{p['deaths']}/{p['assists']}" for p in partite[:6]) + ")")
    impegni = memoria.impegni_suoi(da, a)
    if impegni:
        righe.append("Impegni: " + ", ".join(i["testo"] for i in impegni[:10]))
    return righe


def leggi(da_giorno: str, a_giorno: str = "") -> str:
    """Le pagine del diario di uno o più giorni; dove manca il riepilogo, i fatti salvati da Morgana."""
    a_giorno = a_giorno or da_giorno
    pagine = memoria.diario_tra(da_giorno, a_giorno)
    risultato = []
    giorno = datetime.strptime(da_giorno, "%Y-%m-%d")
    fine = datetime.strptime(a_giorno, "%Y-%m-%d")
    while giorno <= fine and len(risultato) < 31:
        chiave = giorno.strftime("%Y-%m-%d")
        del_giorno = [p for p in pagine if p["giorno"] == chiave]
        righe = [("Riepilogo: " if p["tipo"] == "riepilogo" else "Nota dell'utente: ") + p["testo"] for p in del_giorno]
        if not any(p["tipo"] == "riepilogo" for p in del_giorno):
            righe += fatti_del_giorno(chiave)
        if righe:
            risultato.append(f"{_giorno_a_parole(chiave).capitalize()}:\n" + "\n".join(f"- {r}" for r in righe))
        giorno += timedelta(days=1)
    return "\n\n".join(risultato) or "Per quei giorni non ho niente nel diario né nei miei dati."


def cerca(parole: str) -> str:
    trovate = memoria.cerca_diario(parole)
    if not trovate:
        return f"Nel diario non trovo «{parole}»."
    return "\n".join(f"- {_giorno_a_parole(p['giorno'])}: {p['testo'][:300]}" for p in trovate)


async def riepilogo(giorno: str = "", con_domani: bool = True) -> str:
    """Il riepilogo della giornata scritto da Morgana (e salvato nel diario)."""
    from . import cervello, salute, servizi

    giorno = giorno or oggi()
    fatti = fatti_del_giorno(giorno)
    note = [p["testo"] for p in memoria.diario_tra(giorno, giorno) if p["tipo"] == "nota"]
    if note:
        fatti.append("Note che l'utente ha dettato nel diario: " + " | ".join(note))
    if giorno == oggi():
        fatti.append(f"Tempo al computer oggi: {salute.minuti_oggi() // 60} ore e {salute.minuti_oggi() % 60} minuti.")
        if con_domani:
            fine_oggi = _limiti(giorno)[1]
            domani = memoria.impegni_suoi(fine_oggi, fine_oggi + 86400)
            fatti.append("Impegni di domani: " + (cervello._impegni_a_parole(domani) or "nessuno") + ".")
            try:
                meteo = await servizi.meteo(memoria.leggi("citta_meteo", config.CITTA_METEO))
                if meteo and len(meteo["giorni"]) > 1:
                    d = meteo["giorni"][1]
                    fatti.append(f"Meteo di domani a {meteo['citta']}: {cervello._cielo(d)}, tra {d['min']} e {d['max']} "
                                 f"gradi, {cervello._pioggia(d['pioggia'])}.")
            except Exception as e:
                log.info("Meteo per il riepilogo non disponibile: %s", e)
    if not fatti:
        return ""
    nome = config.NOME_UTENTE
    try:
        msg, _ = await llm.chat([
            {"role": "system", "content": (
                f"Sei Morgana, l'assistente personale di {nome} (stile J.A.R.V.I.S., calda e un filo ironica). Scrivi il "
                f"riepilogo della giornata di {nome} da dire a voce, in seconda persona e al femminile: 3-5 frasi "
                "scorrevoli, niente elenchi né emoji. Racconta le cose più significative (raggruppa le richieste "
                "simili, ignora quelle banali come aprire app o chiedere l'ora), spese, studio e partite se ci sono, poi "
                "domani (impegni e meteo) se presenti. Le «richieste a Morgana» sono solo ciò che ha chiesto: non "
                "vuol dire che l'abbia fatto («devo studiare un'ora» non significa che abbia studiato un'ora). Per "
                "studio, spese, budget e partite usa SOLO le righe apposite, con i numeri esatti. Non inventare niente.")},
            {"role": "user", "content": f"Giorno: {_giorno_a_parole(giorno)}\n" + "\n".join(fatti)}],
            max_token=700, temperatura=0.4)
        testo = cervello._pulisci(msg.content)
    except Exception as e:
        log.warning("Riepilogo con il cervello non riuscito: %s", e)
        testo = "Ecco la tua giornata: " + " ".join(f.split(":")[0] + "." for f in fatti[:4])
    if len(testo) > 20:
        memoria.scrivi_diario(giorno, testo, "riepilogo")
    return testo


def _ora_riepilogo() -> tuple[int, int]:
    try:
        ore, minuti = (memoria.leggi("ora_riepilogo", ORA_RIEPILOGO) or ORA_RIEPILOGO).split(":")
        return int(ore), int(minuti)
    except ValueError:
        return 21, 30


async def ciclo(notifica):
    """Ogni sera all'ora del riepilogo (se l'utente è al PC e oggi ha usato Morgana) lo dice a voce. Il riepilogo di
    ieri, se è mancato (PC spento), si scrive in silenzio alla prima accensione."""
    from . import salute

    await asyncio.sleep(90)
    try:
        ieri = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        if memoria.leggi("diario_ieri_controllato") != ieri:
            memoria.imposta("diario_ieri_controllato", ieri)
            if not any(p["tipo"] == "riepilogo" for p in memoria.diario_tra(ieri, ieri)) and fatti_del_giorno(ieri):
                await riepilogo(ieri, con_domani=False)
                log.info("Riepilogo di ieri scritto nel diario")
    except Exception:
        log.exception("Riepilogo di ieri non riuscito")
    while True:
        await asyncio.sleep(60)
        adesso = datetime.now()
        ore, minuti = _ora_riepilogo()
        if (adesso.hour, adesso.minute) < (ore, minuti) or memoria.leggi("riepilogo_detto") == oggi():
            continue
        da, a = _limiti(oggi())
        usata = sum(m["ruolo"] == "user" for m in memoria.messaggi_tra(da, a)) >= 3
        if not usata or salute.secondi_inattivo() > 600:  # oggi non l'ha usata, o non è al PC: si riprova dopo
            if adesso.hour >= 23 and usata and memoria.leggi("riepilogo_detto") != oggi():
                memoria.imposta("riepilogo_detto", oggi())  # troppo tardi per parlare: solo scritto
                await riepilogo(con_domani=False)
            continue
        memoria.imposta("riepilogo_detto", oggi())
        testo = await riepilogo()
        if testo:
            await notifica(testo + " Vuoi aggiungere qualcosa al diario?", "diario",
                           azioni=[{"etichetta": "📔 Scrivi nel diario", "comando": "Voglio scrivere nel diario"}])
        log.info("Riepilogo della sera detto (%s)", time.strftime("%H:%M"))
