"""Il resoconto della settimana, come Jarvis: «Com'è andata la settimana?», e da solo la domenica sera.

Mette insieme quello che Morgana sa già: le ore al PC giorno per giorno, lo studio/lavoro concentrato, le spese, il
diario, e gli impegni della settimana che viene (anche dal calendario del telefono). Il cervello ne fa un racconto
breve, con un consiglio gentile. Senza cervello: gli stessi numeri, detti semplici.
"""
import asyncio
import logging
import time
from datetime import datetime, timedelta

from . import config, memoria

log = logging.getLogger("morgana.settimana")
GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]


def _ore(minuti: float) -> str:
    h, m = divmod(int(minuti), 60)
    ore = "un'ora" if h == 1 else f"{h} ore"
    return (f"{ore} e {m} minuti" if m else ore) if h else f"{m} minuti"


def dati(adesso: datetime | None = None) -> dict:
    """I numeri degli ultimi 7 giorni (oggi compreso) e gli impegni dei prossimi 7."""
    from . import cellulare, diario, scadenze, spese

    adesso = adesso or datetime.now()
    giorni = [(adesso - timedelta(days=i)).date() for i in range(6, -1, -1)]
    pc = {g: float(memoria.leggi("schermo_" + g.strftime("%Y-%m-%d"), 0) or 0) / 60 for g in giorni}
    inizio = datetime.combine(giorni[0], datetime.min.time()).timestamp()
    sessioni = memoria.concentrazione_tra(inizio, time.time() + 1)
    try:
        soldi = spese.riepilogo("settimana")
    except Exception:  # noqa: BLE001
        soldi = ""
    try:
        racconto = diario.leggi(giorni[0].strftime("%Y-%m-%d"), giorni[-1].strftime("%Y-%m-%d"))[-2500:]
    except Exception:  # noqa: BLE001
        racconto = ""
    fine_oggi = adesso.replace(hour=23, minute=59, second=59).timestamp()
    prossimi = cellulare.unisci_impegni(memoria.impegni_suoi(fine_oggi, fine_oggi + 7 * 86400), fine_oggi,
                                        fine_oggi + 7 * 86400)
    piu = max(pc, key=pc.get) if any(pc.values()) else None
    return {
        "pc_totale": sum(pc.values()), "pc_media": sum(pc.values()) / 7,
        "pc_giorno_max": (GIORNI[piu.weekday()], pc[piu]) if piu else None,
        "concentrazione": sum(s.get("minuti", 0) for s in sessioni), "sessioni": len(sessioni),
        "spese": soldi, "diario": racconto,
        "scadenze": [scadenze.frase(s) for s in scadenze.aperte(7)[:6]],
        "prossimi": [(datetime.fromtimestamp(i["quando"]), i["testo"]) for i in prossimi[:10]],
    }


def a_parole(d: dict) -> str:
    """I dati come testo (per il cervello, e come riserva senza cervello)."""
    righe = [f"Al PC: {_ore(d['pc_totale'])} in tutto, in media {_ore(d['pc_media'])} al giorno"
             + (f"; il giorno più pieno {d['pc_giorno_max'][0]} ({_ore(d['pc_giorno_max'][1])})." if d["pc_giorno_max"] else ".")]
    if d["sessioni"]:
        righe.append(f"Concentrazione (studio/lavoro col timer): {_ore(d['concentrazione'])} in {d['sessioni']} sessioni.")
    if d["spese"]:
        righe.append(f"Spese: {d['spese']}")
    if d["prossimi"]:
        righe.append("Settimana che viene: " + "; ".join(
            f"{GIORNI[q.weekday()]} {q:%d/%m %H:%M} {t}" for q, t in d["prossimi"]) + ".")
    else:
        righe.append("Settimana che viene: nessun impegno in agenda.")
    if d.get("scadenze"):
        righe.append("Scadenze: " + "; ".join(d["scadenze"]) + ".")
    return "\n".join(righe)


async def resoconto() -> str:
    from . import llm

    d = await asyncio.to_thread(dati)
    numeri = a_parole(d)
    try:
        msg, _ = await llm.chat([
            {"role": "system", "content": (
                f"Sei Morgana, l'assistente personale di {config.NOME_UTENTE}, con lo stile di J.A.R.V.I.S.: calma, "
                "calorosa, un filo ironica. Fai il resoconto della sua settimana da dire a voce: 4-6 frasi scorrevoli, "
                "niente elenchi né emoji. Usa SOLO i dati qui sotto (numeri tondi, detti bene), cita un momento del "
                "diario se c'è, gli impegni importanti della settimana che viene, e chiudi con un consiglio gentile e "
                "concreto (riposo, pause, studio, spese) solo se i dati lo giustificano.")},
            {"role": "user", "content": numeri + (f"\nDiario della settimana:\n{d['diario']}" if d["diario"] else "")}],
            max_token=900, temperatura=0.7)
        testo = (msg.content or "").strip()
        if len(testo) > 40:
            return testo
    except Exception as e:  # noqa: BLE001
        log.info("Resoconto con il cervello non riuscito, uso quello semplice: %s", e)
    return "Ecco la tua settimana. " + numeri.replace("\n", " ")


async def ciclo():
    """La domenica sera (dalle 20:30), una volta: se è al PC lo dice a voce, se no gli arriva sul telefono."""
    from . import avvisi, giochi_attivi, telefono_push

    while True:
        await asyncio.sleep(600)
        try:
            adesso = datetime.now()
            settimana = adesso.strftime("%G-%V")
            if adesso.weekday() != 6 or (adesso.hour, adesso.minute) < (20, 30) or adesso.hour >= 23:
                continue
            if memoria.leggi("settimana_fatta") == settimana or giochi_attivi.stato.get("pausa"):
                continue
            memoria.imposta("settimana_fatta", settimana)
            testo = await resoconto()
            if telefono_push.lontano_dal_pc():
                await telefono_push.invia("📅 La tua settimana: " + testo[:350], "importante")
            await avvisi.notifica("📅 " + testo, "suggerimento", detto=testo)
        except Exception as e:  # noqa: BLE001
            log.warning("Resoconto della settimana non fatto: %s", e)
