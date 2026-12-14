"""Compagna per League of Legends: legge la partita in corso dall'interfaccia locale ufficiale di Riot
(https://127.0.0.1:2999/liveclientdata, aperta dal gioco stesso sul PC: gratuita, senza chiavi, permessa da Riot)
e avvisa a voce dei tempi di drago e Barone. A fine partita fa il riassunto e lo ricorda.

Solo lettura: Morgana non tocca il gioco né il client."""
import asyncio
import logging
import time

import httpx

from . import memoria

log = logging.getLogger("morgana.lol")
INDIRIZZO = "https://127.0.0.1:2999/liveclientdata/allgamedata"
DRAGHI = {"Fire": "infernale", "Water": "oceanico", "Earth": "montano", "Air": "delle nubi", "Chemtech": "chemtech",
          "Hextech": "hextech", "Elder": "anziano"}
RINASCITA_DRAGO, RINASCITA_ANZIANO, RINASCITA_BARONE = 300, 360, 360  # secondi di gioco dopo l'uccisione
PRIMO_DRAGO = 300  # il primo drago compare a 5:00
POSIZIONI = {"TOP": "top", "JUNGLE": "jungla", "MIDDLE": "mid", "BOTTOM": "adc", "UTILITY": "support"}

ultima: dict | None = None  # l'ultima fotografia della partita (per lo strumento e il pannello)
_stato: dict = {}           # eventi già visti, timer, conteggio draghi della partita in corso


def avvisi_attivi() -> bool:
    return memoria.leggi("lol_avvisi", "si") == "si"


def imposta_avvisi(attivi: bool):
    memoria.imposta("lol_avvisi", "si" if attivi else "no")


async def leggi_partita() -> dict | None:
    """I dati della partita in corso, None se non si sta giocando (il gioco risponde solo durante una partita)."""
    try:
        async with httpx.AsyncClient(verify=False, timeout=1.5) as c:  # certificato locale di Riot, non pubblico
            r = await c.get(INDIRIZZO)
        return r.json() if r.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        return None


def _nomi(giocatore: dict) -> set[str]:
    nomi = {giocatore.get("summonerName"), giocatore.get("riotIdGameName"), giocatore.get("riotId")}
    if giocatore.get("riotId"):
        nomi.add(giocatore["riotId"].split("#")[0])
    return {n for n in nomi if n}


def io_e_squadre(dati: dict) -> tuple[dict | None, str]:
    """Il giocatore dell'utente tra tutti, e la sua squadra (ORDER o CHAOS)."""
    attivo = _nomi(dati.get("activePlayer") or {})
    for g in dati.get("allPlayers", []):
        if _nomi(g) & attivo:
            return g, g.get("team", "")
    return None, ""


def _squadra_di(dati: dict, nome: str) -> str:
    for g in dati.get("allPlayers", []):
        if nome in _nomi(g):
            return g.get("team", "")
    return ""  # un minion o una torre: non è di nessuno dei due


def _tempo(secondi: float) -> str:
    return f"{int(secondi) // 60}:{int(secondi) % 60:02d}"


def _kda(g: dict) -> str:
    s = g.get("scores", {})
    return f"{s.get('kills', 0)}/{s.get('deaths', 0)}/{s.get('assists', 0)}"


def _nuova_partita(dati: dict):
    """Morgana può accorgersi della partita a metà: gli eventi passati non si annunciano, ma i timer valgono."""
    _stato.clear()
    _stato.update(visti=set(), annunci=set(), draghi={"ORDER": 0, "CHAOS": 0}, prossimo_drago=PRIMO_DRAGO,
                  prossimo_barone=None, inizio=time.time())
    for e in (dati.get("events") or {}).get("Events", []):
        _stato["visti"].add(e.get("EventID"))
        _conta_obiettivo(dati, e)
    adesso = (dati.get("gameData") or {}).get("gameTime", 0)
    if adesso > PRIMO_DRAGO - 60:
        _stato["annunci"].add(("drago", PRIMO_DRAGO))


def _conta_obiettivo(dati: dict, evento: dict) -> str:
    """Aggiorna timer e conteggi per un evento; restituisce la frase da dire ("" se nessuna)."""
    nome, quando = evento.get("EventName"), float(evento.get("EventTime", 0))
    _, mia = io_e_squadre(dati)
    if nome == "DragonKill":
        tipo = evento.get("DragonType", "")
        squadra = _squadra_di(dati, evento.get("KillerName", ""))
        if squadra in _stato["draghi"]:
            _stato["draghi"][squadra] += 1
        _stato["prossimo_drago"] = quando + (RINASCITA_ANZIANO if tipo == "Elder" or max(_stato["draghi"].values()) >= 4
                                             else RINASCITA_DRAGO)
        chi = "per noi" if squadra == mia else "per loro" if squadra else ""
        rubato = " Rubato!" if str(evento.get("Stolen")).lower() == "true" else ""
        anima = ""
        if tipo != "Elder" and squadra and _stato["draghi"].get(squadra) == 4:
            anima = " Anima del drago " + ("nostra!" if squadra == mia else "loro: attenti.")
        minuti = "sei" if _stato["prossimo_drago"] - quando > RINASCITA_DRAGO else "cinque"
        return f"Drago {DRAGHI.get(tipo, '')} {chi}.{rubato}{anima} Il prossimo tra {minuti} minuti.".replace(" .", ".")
    if nome == "BaronKill":
        squadra = _squadra_di(dati, evento.get("KillerName", ""))
        _stato["prossimo_barone"] = quando + RINASCITA_BARONE
        if squadra == mia:
            return "Barone per noi: tre minuti di potenziamento, spingete!"
        return "Barone per loro: difendete per tre minuti." if squadra else "Barone preso."
    if nome == "GameEnd":
        _stato["risultato"] = evento.get("Result", "")
    return ""


def _annunci_a_tempo(adesso: float) -> list[str]:
    """«Drago tra un minuto», «Drago disponibile»: con il tempo di gioco (le pause non contano)."""
    frasi = []
    for chiave, momento, nome in (("drago", _stato.get("prossimo_drago"), "Drago"),
                                  ("barone", _stato.get("prossimo_barone"), "Barone")):
        if momento is None:
            continue
        if momento - 60 <= adesso < momento and (chiave, momento) not in _stato["annunci"]:
            _stato["annunci"].add((chiave, momento))
            frasi.append(f"{nome} tra un minuto.")
        elif momento <= adesso < momento + 20 and (chiave, momento, "pronto") not in _stato["annunci"]:
            _stato["annunci"].add((chiave, momento, "pronto"))
            frasi.append(f"{nome} disponibile.")
    return frasi


def riassunto_fine(dati: dict) -> dict | None:
    io, _ = io_e_squadre(dati)
    if not io:
        return None
    s = io.get("scores", {})
    return {"campione": io.get("championName", "?"), "risultato": _stato.get("risultato", ""),
            "kills": s.get("kills", 0), "deaths": s.get("deaths", 0), "assists": s.get("assists", 0),
            "cs": s.get("creepScore", 0), "durata": int((dati.get("gameData") or {}).get("gameTime", 0)),
            "modo": (dati.get("gameData") or {}).get("gameMode", "")}


def frase_fine(p: dict) -> str:
    esito = {"Win": "Vittoria!", "Lose": "Sconfitta, capita."}.get(p["risultato"], "Partita finita.")
    return (f"{esito} Con {p['campione']} {p['kills']}, {p['deaths']}, {p['assists']}, "
            f"{p['cs']} minion in {p['durata'] // 60} minuti.")


async def ciclo(notifica):
    """Ogni 2 secondi durante una partita (ogni 10 fuori): avvisi a tempo e riassunto finale."""
    global ultima
    in_partita = False
    while True:
        dati = await leggi_partita()
        if dati and (dati.get("gameData") or {}).get("gameTime") is not None:
            if not in_partita:
                in_partita = True
                _nuova_partita(dati)
                log.info("Partita di League of Legends in corso (%s)", (dati.get("gameData") or {}).get("gameMode"))
            ultima = dati
            frasi = []
            for e in (dati.get("events") or {}).get("Events", []):
                if e.get("EventID") in _stato["visti"]:
                    continue
                _stato["visti"].add(e.get("EventID"))
                frase = _conta_obiettivo(dati, e)
                if frase:
                    frasi.append(frase)
            if (dati.get("gameData") or {}).get("gameMode") == "CLASSIC":  # draghi e Barone solo nella Landa
                frasi += _annunci_a_tempo(float((dati.get("gameData") or {}).get("gameTime", 0)))
            else:
                frasi = [f for f in frasi if not f.startswith(("Drago", "Barone"))]
            if frasi and avvisi_attivi():
                await notifica(" ".join(frasi), "lol", mostra=False)
            await asyncio.sleep(2)
            continue
        if in_partita:  # il gioco ha smesso di rispondere: partita finita
            in_partita = False
            fine = riassunto_fine(ultima) if ultima else None
            if fine and fine["durata"] >= 300:  # i "remake" dei primi minuti non contano
                memoria.salva_partita_lol(fine)
                log.info("Partita finita: %s", fine)
                if avvisi_attivi():
                    await notifica(frase_fine(fine), "lol", mostra=False)
        await asyncio.sleep(10)


def descrivi(dati: dict) -> str:
    """La partita in corso a parole, per rispondere a domande come «quanto oro ho?» o «cosa ha il loro mid?»."""
    gioco = dati.get("gameData") or {}
    io, mia = io_e_squadre(dati)
    attivo = dati.get("activePlayer") or {}
    righe = [f"Partita in corso ({gioco.get('gameMode', '')}), minuto {_tempo(gioco.get('gameTime', 0))}."]
    if io:
        oggetti = ", ".join(o.get("displayName", "") for o in io.get("items", []) if o.get("displayName")) or "nessuno"
        righe.append(f"L'utente gioca {io.get('championName')} ({POSIZIONI.get(io.get('position', ''), io.get('position', '') or '?')}), "
                     f"livello {attivo.get('level', io.get('level'))}, KDA {_kda(io)}, {io.get('scores', {}).get('creepScore', 0)} "
                     f"minion, {int(attivo.get('currentGold', 0))} oro, oggetti: {oggetti}.")
    for squadra, titolo in ((mia, "Alleati"), (None, "Nemici")):
        giocatori = [g for g in dati.get("allPlayers", []) if (g.get("team") == mia) == (squadra is not None) and g is not io]
        uccisioni = sum(g.get("scores", {}).get("kills", 0) for g in dati.get("allPlayers", [])
                        if (g.get("team") == mia) == (squadra is not None))
        righe.append(f"{titolo} ({uccisioni} uccisioni): " + "; ".join(
            f"{g.get('championName')} {POSIZIONI.get(g.get('position', ''), '')} liv {g.get('level')} {_kda(g)}"
            f"{' (morto, rinasce tra ' + str(int(g.get('respawnTimer', 0))) + 's)' if g.get('isDead') else ''}"
            f" oggetti: {', '.join(o.get('displayName', '') for o in g.get('items', [])) or 'nessuno'}" for g in giocatori))
    if _stato:
        righe.append(f"Draghi: noi {_stato['draghi'].get(mia, 0)}, loro "
                     f"{sum(v for k, v in _stato['draghi'].items() if k != mia)}. "
                     f"Prossimo drago: {_tempo(_stato['prossimo_drago'])}"
                     + (f", prossimo Barone: {_tempo(_stato['prossimo_barone'])}." if _stato.get("prossimo_barone") else "."))
    return "\n".join(righe)


def tabellone(dati: dict | None) -> dict:
    """Per il pannello: le due squadre, i timer e le ultime partite."""
    risultato = {"in_partita": bool(dati), "ultime": memoria.partite_lol(10), "avvisi": avvisi_attivi()}
    if not dati:
        return risultato
    io, mia = io_e_squadre(dati)
    gioco = dati.get("gameData") or {}

    def scheda(g):
        s = g.get("scores", {})
        return {"campione": g.get("championName"), "nome": g.get("riotIdGameName") or g.get("summonerName"),
                "ruolo": POSIZIONI.get(g.get("position", ""), ""), "livello": g.get("level"), "kda": _kda(g),
                "cs": s.get("creepScore", 0), "morto": g.get("isDead"), "rinascita": int(g.get("respawnTimer", 0)),
                "oggetti": [o.get("displayName") for o in g.get("items", [])], "io": g is io}

    risultato.update(
        tempo=gioco.get("gameTime", 0), modo=gioco.get("gameMode"),
        oro=int((dati.get("activePlayer") or {}).get("currentGold", 0)),
        alleati=[scheda(g) for g in dati.get("allPlayers", []) if g.get("team") == mia],
        nemici=[scheda(g) for g in dati.get("allPlayers", []) if g.get("team") != mia],
        draghi_noi=_stato.get("draghi", {}).get(mia, 0) if _stato else 0,
        draghi_loro=sum(v for k, v in _stato.get("draghi", {}).items() if k != mia) if _stato else 0,
        prossimo_drago=_stato.get("prossimo_drago") if _stato else None,
        prossimo_barone=_stato.get("prossimo_barone") if _stato else None)
    return risultato
