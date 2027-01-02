"""Benessere dell'utente: tempo al computer, pause, acqua, sonno, umore."""
import asyncio
import ctypes
import logging
import random
import sys
import time
from datetime import datetime

from . import config, memoria

log = logging.getLogger("morgana.salute")

FRASI_PAUSA = [
    "Ehi {nome}, sono {m} minuti che sei al computer. Che ne dici di cinque minuti di pausa? I tuoi occhi ti ringrazieranno.",
    "Sei incollato allo schermo da {m} minuti. Non sto diventando apprensiva... ok, forse un pochino. Ti alzi a sgranchirti le gambe?",
    "Regola del 20-20-20: guarda qualcosa a sei metri di distanza per 20 secondi. E già che ci sei, spalle giù e un bel respiro.",
    "{m} minuti di fila! Sei una macchina, ma io sono quella fatta di codice. Pausa, per favore?",
    "Piccolo controllo postura: schiena dritta, schermo all'altezza degli occhi, piedi a terra. Ora una pausetta e torni più carico di prima.",
]
FRASI_ACQUA = [
    "Hai bevuto un po' d'acqua di recente? Io non posso, ma tu sì!",
    "Promemoria idratazione: un bicchiere d'acqua adesso è il miglior investimento della giornata.",
    "Ti vedo concentrato, ma il cervello lavora meglio idratato. Un sorso d'acqua?",
]
FRASI_NOTTE = [
    "Sono le {ora}... Lo so, non sono tua madre, ma dormire un po' ti farebbe davvero bene. Domani mi ringrazierai.",
    "È tardissimo, {nome}. Qualunque cosa tu stia facendo, sarà ancora lì domani. Il letto ti chiama!",
]


def secondi_inattivo() -> float:
    """Da quanti secondi l'utente non tocca mouse o tastiera."""
    if sys.platform != "win32":
        return 0.0

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(info)
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info))
    return ((ctypes.windll.kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000


class _Stato:
    inizio_sessione: float | None = None
    ultima_pausa: float = time.time()
    ultimo_avviso_pausa: float = 0
    ultimo_acqua: float = time.time()
    detti: tuple[str, int] = ("", 0)  # il giorno, e quante volte gliel'ha ricordato: ogni volta aspetta di più
    notte_avvisata: str = ""


_s = _Stato()


def _chiave_oggi() -> str:
    return "schermo_" + datetime.now().strftime("%Y-%m-%d")


def minuti_continui() -> int:
    return int((time.time() - _s.inizio_sessione) / 60) if _s.inizio_sessione else 0


def minuti_oggi() -> int:
    return int(float(memoria.leggi(_chiave_oggi(), 0)) / 60)


def stato() -> dict:
    umori = memoria.umori_recenti(7)
    return {
        "minuti_continui": minuti_continui(),
        "minuti_oggi": minuti_oggi(),
        "minuti_da_ultima_pausa": int((time.time() - _s.ultima_pausa) / 60),
        "umori_settimana": [{"valore": u["valore"], "nota": u["nota"],
                             "quando": datetime.fromtimestamp(u["ts"]).strftime("%a %d %H:%M")} for u in umori],
    }


def riepilogo_breve() -> str:
    oggi = minuti_oggi()
    return f"al PC da {minuti_continui()} minuti di fila, {oggi // 60}h{oggi % 60:02d} oggi in totale"


def stato_testo() -> str:
    s = stato()
    oggi = s["minuti_oggi"]
    testo = (f"Tempo al computer senza pause: {s['minuti_continui']} minuti. Oggi in totale: {oggi // 60} ore e "
             f"{oggi % 60} minuti. Ultima pausa: {s['minuti_da_ultima_pausa']} minuti fa.")
    if s["umori_settimana"]:
        testo += " Umore registrato negli ultimi giorni: " + "; ".join(
            f"{u['quando']}: {u['valore']}/10 {u['nota']}" for u in s["umori_settimana"][-6:])
    return testo


MASSIMO_AL_GIORNO = 3  # pause e acqua insieme: di più diventa un rumore di fondo che non ascolta nessuno


def _si_puo_dire(adesso: float) -> bool:
    """Il primo consiglio arriva quando serve; il secondo dopo un'ora e mezza, il terzo dopo tre ore, poi per oggi basta."""
    giorno, volte = _s.detti
    if giorno != _chiave_oggi():
        return True
    return volte < MASSIMO_AL_GIORNO and adesso - max(_s.ultimo_avviso_pausa, _s.ultimo_acqua) > 5400 * volte


def _segna_detto():
    giorno, volte = _s.detti
    _s.detti = (_chiave_oggi(), volte + 1 if giorno == _chiave_oggi() else 1)


async def ciclo(notifica):
    """Ogni 30 secondi controlla se l'utente è al PC e lo aiuta a prendersi cura di sé."""
    passo = 30
    while True:
        await asyncio.sleep(passo)
        try:
            inattivo = secondi_inattivo()
            adesso = time.time()
            if inattivo >= 300:  # 5 minuti senza toccare nulla: pausa fatta
                if _s.inizio_sessione:
                    _s.ultima_pausa = adesso
                _s.inizio_sessione = None
                continue
            if _s.inizio_sessione is None:
                _s.inizio_sessione = adesso - inattivo
            memoria.imposta(_chiave_oggi(), float(memoria.leggi(_chiave_oggi(), 0)) + passo)

            m = minuti_continui()
            if m >= config.PAUSA_OGNI_MINUTI and adesso - _s.ultimo_avviso_pausa > 20 * 60 and _si_puo_dire(adesso):
                _s.ultimo_avviso_pausa = adesso
                _segna_detto()
                await notifica(random.choice(FRASI_PAUSA).format(nome=config.NOME_UTENTE, m=m), "salute")
            elif adesso - _s.ultimo_acqua > config.ACQUA_OGNI_MINUTI * 60 and _si_puo_dire(adesso):
                _s.ultimo_acqua = adesso
                _segna_detto()
                await notifica(random.choice(FRASI_ACQUA), "salute")

            ora = datetime.now()
            oggi = ora.strftime("%Y-%m-%d")
            if 1 <= ora.hour < 5 and _s.notte_avvisata != oggi:
                _s.notte_avvisata = oggi
                await notifica(random.choice(FRASI_NOTTE).format(nome=config.NOME_UTENTE, ora=ora.strftime("%H:%M")),
                               "salute")
        except Exception:
            log.exception("Errore nel controllo salute")
