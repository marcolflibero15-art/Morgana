"""«Chiudi il mese»: il resoconto del mese, come un socio che fa i conti mentre tu fai altro.

Morgana mette insieme quello che sa già del mese (le spese giorno per giorno e per categoria, il confronto con il mese
prima e il budget, le ore al PC, lo studio con il timer, gli impegni fatti e quelli del mese che viene) e lo presenta a
voce, una scheda alla volta: sullo schermo le schede si accendono mentre ne parla (numeri che salgono, calendari con i
giorni che si illuminano, barre per categoria). Il cervello scrive le frasi; senza cervello le dice semplici.
"""
import asyncio
import calendar
import json
import logging
import re
import time
from datetime import datetime, timedelta

from . import config, memoria

log = logging.getLogger("morgana.mese")
MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
        "novembre", "dicembre"]


def _ore(minuti: float) -> str:
    h, m = divmod(int(round(minuti)), 60)
    ore = "un'ora" if h == 1 else f"{h} ore"
    return (f"{ore} e {m} minuti" if m else ore) if h else f"{m} minuti"


def dati(scorso: bool = False, adesso: datetime | None = None) -> dict:
    """I numeri del mese (questo, fino a oggi, o quello scorso) e gli impegni del mese dopo."""
    from . import cellulare, diario, spese

    adesso = adesso or datetime.now()
    primo = adesso.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if scorso:
        primo = (primo - timedelta(days=1)).replace(day=1)
    giorni_mese = calendar.monthrange(primo.year, primo.month)[1]
    dopo = primo + timedelta(days=giorni_mese)
    da, a = primo.timestamp(), dopo.timestamp()
    fino = min(a, time.time() + 1)
    giorni = [primo + timedelta(days=i) for i in range(giorni_mese)]
    try:
        soldi = spese.pannello(primo.strftime("%Y-%m"))
    except Exception:  # noqa: BLE001
        soldi = {"totale": 0, "precedente": 0, "budget": 0, "categorie": [], "giorni": [0] * giorni_mese, "voci": []}
    pc = [round(float(memoria.leggi("schermo_" + g.strftime("%Y-%m-%d"), 0) or 0) / 3600, 2) for g in giorni]
    sessioni = memoria.concentrazione_tra(da, fino)
    impegni = memoria.impegni_suoi(da, a)
    try:
        impegni = cellulare.unisci_impegni(impegni, da, a)
        prossimi = cellulare.unisci_impegni(memoria.impegni_suoi(a, a + 31 * 86400), a, a + 31 * 86400)
    except Exception:  # noqa: BLE001
        prossimi = memoria.impegni_suoi(a, a + 31 * 86400)
    try:
        racconto = diario.leggi(giorni[0].strftime("%Y-%m-%d"), giorni[-1].strftime("%Y-%m-%d"))[-2500:]
    except Exception:  # noqa: BLE001
        racconto = ""
    return {
        "nome": f"{MESI[primo.month - 1]} {primo.year}", "mese": MESI[primo.month - 1], "scorso": scorso,
        "giorni_mese": giorni_mese, "primo_giorno": primo.weekday(),  # 0 = lunedì
        "oggi": adesso.day if not scorso else giorni_mese,
        "spese": {"totale": soldi.get("totale", 0), "precedente": soldi.get("precedente", 0), "budget": soldi.get("budget", 0),
                  "voci": len(soldi.get("voci", [])), "categorie": soldi.get("categorie", [])[:6],
                  "giorni": soldi.get("giorni", [])},
        "pc": pc, "pc_totale": round(sum(pc), 1),
        "studio_minuti": round(sum(s.get("minuti", 0) for s in sessioni)), "studio_sessioni": len(sessioni),
        "impegni": [{"quando": datetime.fromtimestamp(i["quando"]).strftime("%d/%m"), "testo": i["testo"]}
                    for i in impegni[:40]],
        "prossimi": [{"quando": datetime.fromtimestamp(i["quando"]).strftime("%d/%m"), "testo": i["testo"]}
                     for i in prossimi[:8]],
        "diario": racconto,
    }


def _euro(x: float) -> str:
    from . import spese

    return spese.euro(x)


def schede(d: dict) -> list[dict]:
    """Le schede da mostrare, nell'ordine in cui se ne parla (solo quelle con qualcosa dentro)."""
    s = d["spese"]
    l = [{"id": "apertura", "tipo": "apertura", "titolo": d["nome"].capitalize(),
          "sotto": "il mese scorso" if d["scorso"] else f"fino a oggi, {d['oggi']} {d['mese']}"}]
    if s["totale"]:
        l.append({"id": "soldi", "tipo": "soldi", "titolo": "Spese del mese", "totale": s["totale"],
                  "precedente": s["precedente"], "budget": s["budget"], "voci": s["voci"]})
        if s["categorie"]:
            l.append({"id": "categorie", "tipo": "categorie", "titolo": "Dove sono andati",
                      "categorie": s["categorie"]})
        l.append({"id": "giorni_spese", "tipo": "calendario", "titolo": "I giorni delle spese", "valori": s["giorni"],
                  "unita": "€", "primo": d["primo_giorno"], "oggi": d["oggi"]})
    if d["pc_totale"] >= 1:
        l.append({"id": "pc", "tipo": "calendario", "titolo": "Ore al PC", "valori": d["pc"], "unita": "h",
                  "primo": d["primo_giorno"], "oggi": d["oggi"], "totale": d["pc_totale"]})
    if d["studio_sessioni"]:
        l.append({"id": "studio", "tipo": "numero", "titolo": "Concentrazione", "valore": round(d["studio_minuti"] / 60, 1),
                  "unita": "ore", "sotto": f"{d['studio_sessioni']} sessioni con il timer"})
    if d["impegni"]:
        l.append({"id": "agenda", "tipo": "elenco", "titolo": "Impegni del mese", "numero": len(d["impegni"]),
                  "voci": [f"{i['quando']} · {i['testo']}" for i in d["impegni"][:6]]})
    if not d["scorso"]:
        l.append({"id": "prossimo", "tipo": "elenco", "titolo": "Il mese che viene", "numero": len(d["prossimi"]),
                  "voci": [f"{i['quando']} · {i['testo']}" for i in d["prossimi"][:6]] or ["Niente in agenda, per ora"]})
    l.append({"id": "chiusura", "tipo": "chiusura", "titolo": "In breve"})
    return l


def _frasi_semplici(d: dict, ids: list[str]) -> dict:
    """Le frasi senza cervello: gli stessi numeri, detti semplici."""
    s, f = d["spese"], {}
    f["apertura"] = f"Ecco come è andato {d['mese']}." if d["scorso"] else f"Chiudiamo {d['mese']}: ecco il mese fino a oggi."
    if "soldi" in ids:
        confronto = ""
        if s["precedente"]:
            diff = s["totale"] - s["precedente"]
            confronto = (f", {_euro(abs(diff))} {'più' if diff > 0 else 'meno'} del mese prima" if abs(diff) >= 1
                         else ", come il mese prima")
        f["soldi"] = f"Hai speso {_euro(s['totale'])} in {s['voci']} voci{confronto}."
        if s["budget"]:
            f["soldi"] += (f" Il budget era {_euro(s['budget'])}: " + ("l'hai superato." if s["totale"] > s["budget"]
                           else f"ne restano {_euro(s['budget'] - s['totale'])}."))
    if "categorie" in ids:
        c = s["categorie"]
        f["categorie"] = f"La voce più grande è {c[0]['nome']}, con {_euro(c[0]['totale'])}" + (
            f", poi {c[1]['nome']}." if len(c) > 1 else ".")
    if "giorni_spese" in ids:
        giorno = max(range(len(s["giorni"])), key=lambda i: s["giorni"][i]) + 1 if s["giorni"] else 0
        f["giorni_spese"] = f"Il giorno più caro è stato il {giorno}." if giorno else ""
    if "pc" in ids:
        f["pc"] = f"Al PC sei stato {_ore(d['pc_totale'] * 60)} in tutto."
    if "studio" in ids:
        f["studio"] = f"Con il timer ti sei concentrato {_ore(d['studio_minuti'])}, in {d['studio_sessioni']} sessioni."
    if "agenda" in ids:
        f["agenda"] = f"In agenda c'erano {len(d['impegni'])} impegni."
    if "prossimo" in ids:
        f["prossimo"] = (f"Il mese che viene ne ha già {len(d['prossimi'])}, il primo: {d['prossimi'][0]['testo']}."
                         if d["prossimi"] else "Il mese che viene, per ora, è libero.")
    f["chiusura"] = "Il mese è chiuso. Se vuoi, guardiamo insieme le spese voce per voce."
    return f


def _numeri(d: dict, ids: list[str]) -> str:
    s = d["spese"]
    righe = [f"Mese: {d['nome']} ({'chiuso' if d['scorso'] else 'fino a oggi, giorno ' + str(d['oggi'])})."]
    if "soldi" in ids:
        righe.append(f"Spese: {_euro(s['totale'])} in {s['voci']} voci; mese prima {_euro(s['precedente'])}; "
                     f"budget {_euro(s['budget']) if s['budget'] else 'nessuno'}.")
    if "categorie" in ids:
        righe.append("Per categoria: " + ", ".join(f"{c['nome']} {_euro(c['totale'])}" for c in s["categorie"]) + ".")
    if "giorni_spese" in ids:
        piu = sorted(range(len(s["giorni"])), key=lambda i: -s["giorni"][i])[:3]
        righe.append("Giorni più cari: " + ", ".join(f"il {i + 1} ({_euro(s['giorni'][i])})" for i in piu if s["giorni"][i]) + ".")
    if "pc" in ids:
        righe.append(f"Ore al PC: {_ore(d['pc_totale'] * 60)} in tutto.")
    if "studio" in ids:
        righe.append(f"Concentrazione con il timer: {_ore(d['studio_minuti'])} in {d['studio_sessioni']} sessioni.")
    if "agenda" in ids:
        righe.append(f"Impegni del mese ({len(d['impegni'])}): " + "; ".join(f"{i['quando']} {i['testo']}" for i in d["impegni"][:12]))
    if "prossimo" in ids:
        righe.append("Mese che viene: " + ("; ".join(f"{i['quando']} {i['testo']}" for i in d["prossimi"]) or "niente in agenda") + ".")
    return "\n".join(righe)


async def resoconto(scorso: bool = False) -> dict:
    """{"testo": da dire, "ui": [la presentazione a schede]}"""
    from . import llm

    d = await asyncio.to_thread(dati, scorso)
    l = schede(d)
    ids = [x["id"] for x in l]
    frasi = _frasi_semplici(d, ids)
    try:
        msg, _ = await llm.chat([
            {"role": "system", "content": (
                f"Sei Morgana, l'assistente personale di {config.NOME_UTENTE}, con lo stile di J.A.R.V.I.S.: calma, "
                "precisa, un filo ironica, come un socio che ha appena chiuso i conti del mese. Scrivi una frase da dire "
                "a voce per ogni scheda della presentazione, nell'ordine: " + ", ".join(ids) + ". Ogni frase breve "
                "(massimo 22 parole), con i numeri tondi detti bene, niente elenchi né emoji, niente numeri inventati: "
                "usa SOLO i dati. In «chiusura» un consiglio gentile e concreto, solo se i dati lo giustificano. "
                "Rispondi SOLO con un oggetto JSON {\"id\": \"frase\", ...}.")},
            {"role": "user", "content": _numeri(d, ids) + (f"\nDiario del mese:\n{d['diario']}" if d["diario"] else "")}],
            max_token=900, temperatura=0.6)
        testo = (msg.content or "").strip()
        trovato = re.search(r"\{.*\}", testo, re.S)
        scritte = json.loads(trovato.group(0)) if trovato else {}
        for k, v in scritte.items():
            if k in ids and isinstance(v, str) and 8 <= len(v.strip()) <= 260:
                frasi[k] = v.strip()
    except Exception as e:  # noqa: BLE001
        log.info("Resoconto del mese con il cervello non riuscito, uso quello semplice: %s", e)
    for x in l:
        x["frase"] = frasi.get(x["id"], "")
    detto = " ".join(x["frase"] for x in l if x["frase"])
    return {"testo": detto, "ui": [{"tipo": "resoconto", "titolo": f"Il mese: {d['nome']}", "schede": l}]}
