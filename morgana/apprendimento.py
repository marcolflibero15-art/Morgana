"""Morgana impara da sola e prende l'iniziativa.

1. Il profilo dell'utente. Una volta al giorno Morgana riordina tutto quello che sa di lui (i fatti imparati parlando, le
   lezioni, le routine misurate, il diario) in un profilo completo e senza doppioni: chi è, gusti, persone, routine,
   progetti, come vuole essere trattato. Se due cose si contraddicono vale la più recente. Nel cervello va sempre
   tutto il profilo più le cose imparate dopo (prima entravano solo gli ultimi 40 fatti: imparando cose nuove
   dimenticava le vecchie).
2. Le routine misurate. Dagli orari veri in cui l'utente usa Morgana (strumenti usati e messaggi): quando comincia e
   finisce la giornata al PC, cosa fa di solito la mattina, il pomeriggio, la sera, nei feriali e nel weekend.
   Sono numeri, non supposizioni del cervello.
3. L'iniziativa. Ogni ora, se l'utente è al PC e c'è qualcosa su cui ragionare (un impegno vicino, una routine che sta
   per cominciare, una cosa di cui parlavate), Morgana si chiede se c'è UNA cosa davvero utile da dirgli adesso. Se no
   sta zitta. Al massimo 3 volte al giorno, a distanza di almeno 2 ore, mai mentre gioca, mentre studia, con «non
   disturbare» o se ha detto «basta suggerimenti».
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import statistics
import time
from collections import defaultdict
from datetime import datetime, timedelta

from . import config, llm, memoria

log = logging.getLogger("morgana.apprendimento")
SEZIONI = {"chi_e": "Chi è", "gusti": "Gusti e preferenze", "persone": "Persone importanti",
           "routine": "Routine e abitudini", "progetti": "Progetti e obiettivi",
           "come_trattarlo": "Come vuole essere trattato"}
FASCE = (("la mattina", 5, 12), ("il pomeriggio", 12, 18), ("la sera", 18, 23), ("la notte", 23, 29))
NOMI_AZIONI = {"computer": "fa usare il PC a Morgana (app, siti, finestre)", "cerca_web": "fa cercare su internet",
               "meteo": "chiede il meteo", "musica": "mette o cambia musica", "comando": "dà comandi rapidi",
               "promemoria": "mette promemoria", "scadenze": "segna bollette e scadenze",
               "messaggio": "manda messaggi", "notizie": "chiede le notizie",
               "mappa": "guarda mappe e luoghi", "crea_immagine": "crea immagini", "crea_video": "crea video",
               "crea_modello_3d": "crea modelli 3D", "posta": "guarda la posta", "file": "lavora con i file",
               "approfondisci": "chiede spiegazioni e ricerche", "trading": "guarda il trading",
               "lol": "parla di League of Legends", "usa_pc": "fa fare lavori al PC", "sistema": "controlla il PC",
               "laboratorio": "fa fare conti, grafici, documenti e locandine", "telefono": "usa le app del telefono",
               "morgana": "apre, nasconde o spegne Morgana", "aspetto": "cambia l'aspetto di Morgana",
               "memoria": "le fa ricordare cose", "liste": "usa le liste", "video": "fa riassumere video",
               "guarda_schermo": "le fa guardare lo schermo", "schermo": "chiede la foto dello schermo",
               "diario": "usa il diario", "spese": "segna le spese", "concentrazione": "studia o lavora concentrato",
               "quiz": "fa i quiz", "cucina": "cucina con Morgana", "visore": "usa il visore",
               "leggi_ad_alta_voce": "si fa leggere articoli", "sorveglia": "le fa tenere d'occhio qualcosa"}
MAX_INIZIATIVE = 3
DISTANZA_INIZIATIVE = 2 * 3600


# --- Le routine misurate ---------------------------------------------------------------------------------------------
def _ora_giornata(d: datetime) -> float:
    """Ore dall'inizio della «giornata», che per chi sta sveglio fino a tardi va dalle 5 alle 5 (l'1 di notte = 25)."""
    ore = d.hour + d.minute / 60
    return ore + 24 if ore < 5 else ore


def _a_parole(ore: float) -> str:
    ore = round(ore * 2) / 2 % 24
    h, m = int(ore), int(round((ore % 1) * 60))
    notte = " di notte" if h < 5 else ""
    return f"{'l' if h == 1 else 'le'} {h}{':30' if m else ''}{notte}"


def routine(giorni: int = 30, adesso: float | None = None) -> list[str]:
    """Le routine dell'utente dagli orari veri dell'ultimo mese (servono almeno qualche giorno di dati)."""
    adesso = adesso or time.time()
    eventi = memoria.attivita_dal(adesso - giorni * 86400)
    per_giorno: dict = defaultdict(list)
    for ts, cosa in eventi:
        d = datetime.fromtimestamp(ts)
        per_giorno[(d - timedelta(hours=5)).date()].append((d, cosa))
    righe = []
    for etichetta, feriale in (("Nei giorni feriali", True), ("Nel fine settimana", False)):
        giornate = [g for g in per_giorno if (g.weekday() < 5) == feriale and len(per_giorno[g]) >= 3]
        if len(giornate) < 3:
            continue
        inizio = statistics.median(_ora_giornata(min(d for d, _ in per_giorno[g])) for g in giornate)
        fine = statistics.median(_ora_giornata(max(d for d, _ in per_giorno[g])) for g in giornate)
        righe.append(f"{etichetta} di solito comincia a usare Morgana verso {_a_parole(inizio)} e smette verso "
                     f"{_a_parole(fine)} (misurato su {len(giornate)} giorni).")
    for nome, da, a in FASCE:
        giorni_per_cosa: dict = defaultdict(set)
        for g, lista in per_giorno.items():
            for d, cosa in lista:
                if da <= _ora_giornata(d) < a:
                    giorni_per_cosa[cosa.split(":")[0]].add(g)
        frequenti = sorted(((len(gg), c) for c, gg in giorni_per_cosa.items() if len(gg) >= 3 and c != "messaggio"),
                           reverse=True)[:3]
        if frequenti:
            righe.append(f"{nome[0].upper()}{nome[1:]} spesso " + ", ".join(
                f"{NOMI_AZIONI.get(c, c)} ({n} giorni)" for n, c in frequenti) + ".")
    telefono = sum(1 for g in per_giorno.values() if any(c == "messaggio:telefono" for _, c in g))
    if telefono >= 3:
        righe.append(f"Usa Morgana anche dal telefono ({telefono} giorni nell'ultimo mese).")
    visti = set()
    for i in memoria.impegni_tra(adesso, adesso + 15 * 86400):
        testo = memoria.impegno_con_chiamata(i["testo"])[0]
        if i.get("ripeti") in memoria.RIPETIZIONI and not testo.startswith(memoria.SEGNO_COMPITO) and testo not in visti:
            visti.add(testo)
            d = datetime.fromtimestamp(i["quando"])
            giorno = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"][d.weekday()]
            righe.append(f"Impegno fisso ({memoria.RIPETIZIONI[i['ripeti']]}): {testo}, {giorno} alle {d:%H:%M}.")
    return righe


# --- Il profilo ------------------------------------------------------------------------------------------------------
def pulisci_ricordi() -> list[tuple[str, str]]:
    """All'accensione: i ricordi che non sono fatti sull'utente vanno da parte (memoria.riordina_fatti). Se se ne toglie
    qualcuno, anche il profilo fatto con quei ricordi si rifà (resta una copia di quello di prima)."""
    tolti = memoria.riordina_fatti()
    if tolti:
        log.info("Ricordi messi da parte: %s", "; ".join(f"{t} ({m})" for t, m in tolti))
        prima = memoria.leggi("profilo")
        if prima:
            memoria.imposta("profilo_prima_della_pulizia", prima)
            memoria.imposta("profilo", "")
            memoria.imposta("profilo_tentato", 0)  # così si rifà appena possibile (vedi ciclo_profilo)
    return tolti


def profilo() -> dict | None:
    try:
        dati = json.loads(memoria.leggi("profilo") or "null")
    except ValueError:
        return None
    return dati if isinstance(dati, dict) and isinstance(dati.get("sezioni"), dict) else None


def testo_profilo(compatto: bool = False, massimo: int = 2400, senza: tuple = ()) -> str:
    """Il profilo per il cervello: tutto (o, `compatto`, solo chi è, gusti e come trattarlo) più le cose imparate
    dopo l'ultimo riordino. Vuoto se il profilo non c'è ancora (allora il cervello usa i fatti come prima).
    `senza`: sezioni da lasciare fuori (in conversazione le routine misurate non servono: costano solo token)."""
    p = profilo()
    if not p:
        return ""
    righe = []
    for chiave, titolo in SEZIONI.items():
        if (compatto and chiave not in ("chi_e", "gusti", "come_trattarlo")) or chiave in senza:
            continue
        voci = [v for v in p["sezioni"].get(chiave) or []
                if isinstance(v, str) and v.strip() and not memoria.motivo_scarto(v, corte=False)]
        if voci:
            righe.append(f"{titolo}: " + "; ".join(voci))
    nuovi = memoria.fatti_dal(p.get("quando", 0), 15 if compatto else 30)
    # le cose imparate dopo il riordino entrano sempre (sono le più fresche): se serve si accorcia il profilo
    nuove = f"\n- Imparato da poco: {'; '.join(nuovi)}" if nuovi else ""
    testo = "\n".join(f"- {r}" for r in righe)
    spazio = max(400, massimo - len(nuove))
    if len(testo) > spazio:
        testo = testo[:spazio].rsplit(";", 1)[0] + "…"
    return (testo + nuove)[:massimo + 400]


def _estrai_json(testo: str) -> dict:
    trovato = re.search(r"\{.*\}", testo or "", re.S)
    try:
        return json.loads(trovato.group(0)) if trovato else {}
    except json.JSONDecodeError:
        return {}


async def consolida() -> dict | None:
    """Riordina tutto quello che Morgana sa dell'utente nel profilo. Restituisce il profilo nuovo (o None se non riesce)."""
    nome = config.NOME_UTENTE
    fatti = memoria.elenco_fatti(300)
    lezioni = memoria.lezioni(50)
    misurate = routine()
    diario = memoria.diario_recente(7)
    prima = profilo()
    if not (fatti or lezioni or misurate):
        return None
    istruzioni = (
        f"Sei la memoria di Morgana, l'assistente personale di {nome}. Riordina TUTTO quello che Morgana sa di lui in "
        "un profilo completo e pulito. Regole: usa SOLO i dati qui sotto, non inventare e non dedurre cose non dette; "
        "unisci i doppioni; se due cose si contraddicono vale la più recente (i fatti sono numerati dal più vecchio al "
        "più nuovo); togli scherzi, frasi ironiche, richieste del momento (cambiare la voce, aprire o installare "
        "qualcosa), cose fatte una volta (la spesa, un'installazione), impostazioni di Morgana e cose che non "
        "riguardano lui; non perdere "
        "niente di importante del profilo precedente se non è superato. Frasi brevi in terza persona, in italiano, al "
        "massimo 10 voci per sezione. «routine»: le ROUTINE MISURATE sono numeri veri: usale, insieme a quello che lui "
        "ha detto delle sue abitudini. «come_trattarlo»: dalle lezioni e da come preferisce essere trattato. "
        "«da_chiedere»: da 0 a 3 domande brevi e gentili che Morgana potrebbe fargli un giorno per conoscerlo meglio "
        "su cose utili che ancora non sa (gusti, persone importanti, obiettivi), mai su cose già note. Rispondi solo "
        'con JSON: {"chi_e": [], "gusti": [], "persone": [], "routine": [], "progetti": [], "come_trattarlo": [], '
        '"da_chiedere": []}')
    dati = "\n\n".join([
        "PROFILO PRECEDENTE:\n" + (json.dumps(prima["sezioni"], ensure_ascii=False) if prima else "(nessuno)"),
        "FATTI IMPARATI (dal più vecchio al più nuovo):\n" + ("\n".join(f"{i}. {f}" for i, f in enumerate(fatti, 1))
                                                             or "(nessuno)"),
        "LEZIONI (come vuole essere trattato):\n" + ("\n".join(f"- {l}" for l in lezioni) or "(nessuna)"),
        "ROUTINE MISURATE:\n" + ("\n".join(f"- {r}" for r in misurate) or "(ancora pochi dati)"),
        "DIARIO DEGLI ULTIMI GIORNI:\n" + ("\n".join(diario) or "(vuoto)"),
    ])
    msg, provider = await llm.chat([{"role": "system", "content": istruzioni}, {"role": "user", "content": dati}],
                                   max_token=1400, temperatura=0.2, locale=False)
    grezzo = _estrai_json(msg.content)
    sezioni = {}
    for chiave in list(SEZIONI) + ["da_chiedere"]:
        voci = grezzo.get(chiave) if isinstance(grezzo.get(chiave), list) else []
        sezioni[chiave] = [str(v).strip()[:200] for v in voci if str(v).strip()][:10]
    if not any(sezioni[k] for k in SEZIONI):
        log.warning("Riordino del profilo non riuscito (%s): risposta senza dati", provider)
        return None
    nuovo = {"quando": time.time(), "sezioni": sezioni}
    vecchie = set((profilo() or {}).get("sezioni", {}).get("routine", []))
    memoria.imposta("profilo", json.dumps(nuovo, ensure_ascii=False))
    for abitudine in sezioni.get("routine", []):  # le abitudini nuove, anche alla Morgana del telefono
        if abitudine not in vecchie:
            memoria.annota_morgane("pc", "abitudine", abitudine)
    log.info("Profilo di %s riordinato (%s): %d voci da %d fatti e %d lezioni", nome, provider,
             sum(len(v) for v in sezioni.values()), len(fatti), len(lezioni))
    return nuovo


async def ciclo_profilo():
    """Il riordino del profilo: un quarto d'ora dopo l'accensione se non c'è ancora, poi una volta al giorno
    (di notte se il PC è acceso, se no alla prima occasione dopo più di un giorno). Mai durante una partita."""
    from . import giochi_attivi

    await asyncio.sleep(900)
    while True:
        try:
            p = profilo()
            eta = time.time() - (p or {}).get("quando", 0)
            tentato = time.time() - float(memoria.leggi("profilo_tentato", 0) or 0)
            ora = datetime.now().hour
            if (not p or (eta > 20 * 3600 and (3 <= ora < 7 or eta > 30 * 3600))) and tentato > 3 * 3600 \
                    and not giochi_attivi.in_pausa():
                memoria.imposta("profilo_tentato", time.time())
                await consolida()
        except Exception:  # noqa: BLE001
            log.exception("Riordino del profilo non riuscito")
        await asyncio.sleep(3600)


# --- L'iniziativa ----------------------------------------------------------------------------------------------------
def iniziativa_attiva() -> bool:
    return memoria.leggi("iniziativa", "si") != "no"


def imposta_iniziativa(si: bool):
    memoria.imposta("iniziativa", "si" if si else "no")


def _diario_iniziative(oggi: str) -> dict:
    try:
        d = json.loads(memoria.leggi("iniziative") or "{}")
    except ValueError:
        d = {}
    return d if d.get("giorno") == oggi else {"giorno": oggi, "dette": [], "domande": 0}


def _materiale(adesso: float) -> dict:
    """Le cose su cui ha senso ragionare adesso (se non ce n'è nessuna, il cervello non si disturba neanche)."""
    vicini = memoria.impegni_suoi(adesso + 600, adesso + 6 * 3600)
    ultimi = [m for m in memoria.cronologia(24) if (m.get("ts") or 0) > adesso - 3 * 3600]
    return {"impegni": vicini, "recenti": [m for m in ultimi if m["ruolo"] == "user"],
            "risposte": [m for m in ultimi if m["ruolo"] == "assistant"]}


def _radici(testo: str) -> set[str]:
    return {p[:5] for p in re.findall(r"[a-zà-ù0-9]{4,}", (testo or "").lower())}


def gia_detta(frase: str, risposte: list[dict]) -> bool:
    """La frase ripete una cosa che Morgana ha già detto da poco (il meteo di domani chiesto 7 minuti prima)?"""
    parole = _radici(frase)
    return bool(parole) and any(len(parole & _radici(r.get("testo", ""))) / len(parole) >= 0.45 for r in risposte)


async def pensa(adesso: float | None = None) -> str | None:
    """UNA cosa utile da dire adesso, o None. Non la dice: la restituisce (la dice ciclo_iniziativa)."""
    from . import servizi

    adesso = adesso or time.time()
    nome = config.NOME_UTENTE
    d = datetime.fromtimestamp(adesso)
    diario = _diario_iniziative(d.strftime("%Y-%m-%d"))
    materiale = _materiale(adesso)
    p = profilo() or {}
    da_chiedere = [] if diario["domande"] else (p.get("sezioni", {}).get("da_chiedere") or [])
    if not (materiale["impegni"] or materiale["recenti"] or da_chiedere):
        return None
    try:
        meteo = servizi.meteo_testo(await servizi.meteo(memoria.leggi("citta_meteo", config.CITTA_METEO)))[:400]
    except Exception:  # noqa: BLE001
        meteo = "(non disponibile)"
    giorni = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
    dati = "\n".join([
        f"ADESSO: {giorni[d.weekday()]} {d:%d/%m}, ore {d:%H:%M}.",
        f"METEO: {meteo}",
        "IMPEGNI NELLE PROSSIME ORE: " + ("; ".join(
            f"{datetime.fromtimestamp(i['quando']):%H:%M} {memoria.impegno_con_chiamata(i['testo'])[0]}"
            for i in materiale["impegni"]) or "nessuno"),
        "COSA TI HA DETTO NELLE ULTIME ORE: " + (" | ".join(
            f"{datetime.fromtimestamp(m['ts']):%H:%M} «{m['testo'][:160]}»" for m in materiale["recenti"]) or "niente"),
        "COSA GLI HAI GIÀ RISPOSTO TU NELLE ULTIME ORE: " + (" | ".join(
            f"{datetime.fromtimestamp(m['ts']):%H:%M} «{m['testo'][:160]}»" for m in materiale["risposte"][-6:])
            or "niente"),
        f"PROFILO DI {nome.upper()}:\n" + (testo_profilo(massimo=1500) or "\n".join(f"- {f}" for f in memoria.elenco_fatti(20))),
        "ROUTINE MISURATE: " + (" ".join(routine()) or "ancora pochi dati"),
        "GIÀ DETTO OGGI DI TUA INIZIATIVA: " + (" | ".join(x["testo"] for x in diario["dette"]) or "niente"),
        "DA CHIEDERE (solo se non c'è niente di utile da dire): " + (" | ".join(da_chiedere) or "niente"),
    ])
    istruzioni = (
        f"Sei Morgana, l'assistente personale di {nome}, come J.A.R.V.I.S. Adesso è al PC e non ti ha chiesto niente: "
        "decidi TU se c'è UNA cosa davvero utile da dirgli ADESSO. Buone ragioni: un impegno vicino per cui serve "
        "prepararsi (meteo, cose da portare, partire per tempo); una sua routine che sta per cominciare e richiede "
        "qualcosa; una cosa di cui parlavate su cui puoi aiutarlo (proponi, non fare). Cattive ragioni, e allora "
        "rispondi SILENZIO: chiacchiere, consigli ovvi o generici (bere, pause), ripetere cose già dette oggi o già "
        "nelle tue risposte qui sopra, "
        "ricordare un impegno senza aggiungere niente (i promemoria e la chiamata 2 ore prima arrivano già da soli), "
        "cose non legate a lui. Se non c'è niente di utile ma c'è qualcosa in DA CHIEDERE, puoi fargli UNA di quelle "
        "domande, breve e gentile, iniziando con «Posso chiederti una cosa?». Massimo 30 parole, in italiano, tono "
        "da Jarvis, niente emoji. Se non c'è niente di davvero utile rispondi solo: SILENZIO")
    msg, _ = await llm.chat([{"role": "system", "content": istruzioni}, {"role": "user", "content": dati}],
                            max_token=200, temperatura=0.4, preferisci="groq2", locale=False)
    frase = re.sub(r"\s+", " ", (msg.content or "")).strip().strip('"«»')
    if not frase or "SILENZIO" in frase.upper() or len(frase) < 12:
        return None
    if gia_detta(frase, materiale["risposte"] + [{"testo": x["testo"]} for x in diario["dette"]]):
        log.info("Iniziativa scartata, l'avevo già detta: %s", frase[:120])
        return None
    return frase[:300]


async def ciclo_iniziativa():
    """Ogni ora, se è il momento giusto, Morgana pensa da sola (vedi pensa) e se ha qualcosa di utile lo dice."""
    from . import avvisi, giochi_attivi, salute, utilita

    await asyncio.sleep(1200)
    while True:
        try:
            adesso = time.time()
            d = datetime.fromtimestamp(adesso)
            diario = _diario_iniziative(d.strftime("%Y-%m-%d"))
            ultima = max((x["ts"] for x in diario["dette"]), default=0)
            ultimo_messaggio = max(((m.get("ts") or 0) for m in memoria.cronologia(6) if m["ruolo"] == "user"),
                                   default=0)
            momento_giusto = (iniziativa_attiva() and 8 <= d.hour < 23 and avvisi.clienti
                              and len(diario["dette"]) < MAX_INIZIATIVE and adesso - ultima > DISTANZA_INIZIATIVE
                              and adesso - ultimo_messaggio > 180  # non interrompe una conversazione
                              and salute.secondi_inattivo() < 300 and not giochi_attivi.in_pausa()
                              and not utilita.in_silenzio("suggerimento"))
            if momento_giusto:
                frase = await pensa(adesso)
                if frase:
                    diario["dette"].append({"ts": adesso, "testo": frase})
                    diario["domande"] += frase.lower().startswith("posso chiederti")
                    memoria.imposta("iniziative", json.dumps(diario, ensure_ascii=False))
                    log.info("Iniziativa: %s", frase)
                    await avvisi.notifica(frase, "suggerimento")
        except Exception:  # noqa: BLE001
            log.exception("Iniziativa non riuscita")
        await asyncio.sleep(3600)
