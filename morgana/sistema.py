"""Controllo del computer: CPU, GPU, RAM, disco, programmi pesanti o bloccati, ottimizzazione anti-crash."""
import asyncio
import csv
import ctypes
import io
import logging
import os
import subprocess
import sys
import time

import psutil

from . import config

log = logging.getLogger("morgana.sistema")
SENZA_FINESTRA = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0

# Processi di Windows che Morgana non tocca mai
PROTETTI = {
    "system", "system idle process", "registry", "smss.exe", "csrss.exe", "wininit.exe", "winlogon.exe",
    "services.exe", "lsass.exe", "lsaiso.exe", "svchost.exe", "explorer.exe", "dwm.exe", "fontdrvhost.exe",
    "sihost.exe", "msmpeng.exe", "memory compression", "secure system", "audiodg.exe", "conhost.exe",
    "ctfmon.exe", "runtimebroker.exe", "taskhostw.exe", "searchhost.exe", "startmenuexperiencehost.exe",
    "shellexperiencehost.exe", "textinputhost.exe", "spoolsv.exe", "wudfhost.exe", "dllhost.exe",
}
_MIEI_PID = {os.getpid(), os.getppid()}
_stato = {}


_CARTELLE_MORGANA = (str(config.BASE).lower(), os.path.join(os.environ.get("LOCALAPPDATA", ""), "Morgana").lower())


def _protetto(proc: psutil.Process) -> bool:
    try:
        if proc.pid in _MIEI_PID or proc.pid <= 4 or proc.name().lower() in PROTETTI:
            return True
        # i programmi di Morgana stessa (voce, scheda video...): «chiudi python.exe» la spegnerebbe a metà. Si guarda
        # la riga di comando, la cartella di lavoro e chi l'ha avviato: il Python di un venv avvia l'interprete di
        # sistema, che da solo non dice di essere di Morgana
        if proc.name().lower() in ("python.exe", "pythonw.exe"):
            try:
                pezzi = [proc.exe(), proc.cwd()] + proc.cmdline()
                genitore = proc.parent()
                if genitore and genitore.name().lower() in ("python.exe", "pythonw.exe"):
                    pezzi += [genitore.exe()] + genitore.cmdline()
            except psutil.Error:
                return True  # un Python che non si lascia guardare: meglio non toccarlo
            comando = " ".join(pezzi).lower()
            return any(c in comando for c in _CARTELLE_MORGANA)
        return False
    except psutil.Error:
        return True


def pid_in_primo_piano() -> int | None:
    """Il programma che l'utente sta usando adesso (es. un gioco): non va mai rallentato."""
    if sys.platform != "win32":
        return None
    hwnd = ctypes.windll.user32.GetForegroundWindow()
    pid = ctypes.c_ulong()
    ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value or None


def _gpu() -> list[dict]:
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5, creationflags=SENZA_FINESTRA,
        )
        schede = []
        for riga in r.stdout.strip().splitlines():
            nome, uso, mem_usata, mem_tot, temp = [x.strip() for x in riga.split(",")]
            schede.append({
                "nome": nome, "uso": float(uso), "memoria_usata_mb": float(mem_usata),
                "memoria_totale_mb": float(mem_tot), "temperatura": float(temp),
            })
        return schede
    except Exception:
        return []  # GPU non NVIDIA o driver senza nvidia-smi


def memoria_video_libera() -> float | None:
    """MB liberi sulla scheda video (la più libera, se sono due); None se non si può sapere."""
    schede = _gpu()
    return max(g["memoria_totale_mb"] - g["memoria_usata_mb"] for g in schede) if schede else None


def in_due_parole(s: dict) -> str:
    """Come sta il PC, detto come lo direbbe una persona: prima se va bene, poi i numeri, poi solo quello che merita attenzione."""
    fermi = [p["nome"].removesuffix(".exe") for p in s.get("non_rispondono") or []]
    schede = s.get("gpu") or []
    fatica = []
    if s["cpu"] >= 88:
        fatica.append("il processore è quasi al massimo")
    if s["ram"] >= 90:
        fatica.append("la memoria è quasi piena")
    if any(g["temperatura"] >= 85 for g in schede):
        fatica.append("la scheda video scotta")
    numeri = f"processore al {s['cpu']:.0f}%, memoria al {s['ram']:.0f}%"
    if schede:
        numeri += f", scheda video al {schede[0]['uso']:.0f}% e {schede[0]['temperatura']:.0f} gradi"
    testo = f"Il PC fa un po' fatica, {' e '.join(fatica)}: {numeri}." if fatica else f"Il PC sta bene: {numeri}."
    if fatica and s.get("top_cpu" if s["cpu"] >= 88 else "top_ram"):
        testo += f" Il programma che pesa di più è {s['top_cpu' if s['cpu'] >= 88 else 'top_ram'][0]['nome'].removesuffix('.exe')}."
    if fermi:
        testo += f" {' e '.join(fermi[:2])} non risponde{'' if len(fermi) == 1 else ' (tutti e due)'}: se vuoi lo chiudo."
    for d in s.get("dischi") or []:
        if d["uso"] >= 90:
            testo += f" Il disco {str(d['disco'])[:1]} è pieno al {d['uso']:.0f}%, restano {d['liberi_gb']:.0f} giga: conviene fare spazio."
    batteria = s.get("batteria")
    if batteria:
        testo += f" Batteria al {batteria['percentuale']:.0f}%."
    giorni = int(float(s.get("acceso_da_ore") or 0) // 24)
    if giorni >= 4:
        testo += f" È acceso da {giorni} giorni: un riavvio gli farebbe bene."
    return testo


def _non_rispondono() -> list[dict]:
    if sys.platform != "win32":
        return []
    try:
        r = subprocess.run(
            ["tasklist", "/FI", "STATUS eq NOT RESPONDING", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, timeout=10, creationflags=SENZA_FINESTRA,
        )
        # le finestre di Morgana stessa (i suoi msedgewebview2.exe) non contano: a volte Windows le segna
        # "non risponde" per un attimo, e Morgana si offriva di chiudere se stessa
        try:
            propri = {os.getpid()} | {p.pid for p in psutil.Process().children(recursive=True)}
        except psutil.Error:
            propri = {os.getpid()}
        bloccati = []
        visibili = _finestre_visibili_bloccate()
        for riga in csv.reader(io.StringIO(r.stdout)):
            # solo chi ha una finestra VISIBILE ferma: le finestre nascoste (programmi nell'area di notifica che
            # all'avvio caricano) per Windows «non rispondono», ma l'utente non vede niente di bloccato
            if len(riga) >= 2 and riga[1].isdigit() and int(riga[1]) not in propri and int(riga[1]) in visibili:
                bloccati.append({"nome": riga[0], "pid": int(riga[1])})
        return bloccati
    except Exception:
        return []


def _finestre_visibili_bloccate() -> set[int]:
    """I processi con una finestra visibile sullo schermo (non nascosta, non ridotta a nulla) che non risponde."""
    from ctypes import wintypes

    u = ctypes.windll.user32
    trovati: set[int] = set()

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def ogni(hwnd, _):
        try:
            if u.IsWindowVisible(hwnd) and u.IsHungAppWindow(hwnd):
                nascosta = ctypes.c_int(0)  # le finestre «velate» delle app di Windows sono visibili solo per finta
                ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(nascosta), ctypes.sizeof(nascosta))
                r = wintypes.RECT()
                if not nascosta.value and u.GetWindowRect(hwnd, ctypes.byref(r)) and \
                        r.right - r.left > 60 and r.bottom - r.top > 60:
                    pid = wintypes.DWORD()
                    u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                    trovati.add(pid.value)
        except Exception:  # noqa: BLE001
            pass
        return True

    u.EnumWindows(ogni, 0)
    return trovati


def _avvisi_ricordati() -> dict:
    """Quando è stato dato l'ultimo avviso di ogni tipo, anche nelle accensioni prima (nel database)."""
    import json

    from . import memoria

    try:
        return json.loads(memoria.leggi("avvisi_sistema") or "{}")
    except (ValueError, TypeError):
        return {}


def _ricorda_avviso(chiave: str):
    import json

    from . import memoria

    dati = _avvisi_ricordati()
    dati[chiave] = time.time()
    adesso = time.time()  # quelli vecchi di un mese non servono più
    memoria.imposta("avvisi_sistema", json.dumps({k: v for k, v in dati.items() if adesso - v < 30 * 86400}))


def campiona() -> dict:
    """Legge lo stato completo del PC (chiamata in background ogni pochi secondi)."""
    core = psutil.cpu_count() or 1
    processi = []
    for p in psutil.process_iter(["name"]):
        if p.pid == 0:  # "System Idle Process" è il tempo libero della CPU, non un programma
            continue
        try:
            nome = p.info.get("name") or p.name() or "?"  # (un altro controllo in corso può svuotare «info»)
            cpu = p.cpu_percent(None) / core
            processi.append({"pid": p.pid, "nome": nome, "cpu": round(cpu, 1),
                             "ram_mb": round(p.memory_info().rss / 1048576),
                             "protetto": p.pid in _MIEI_PID or p.pid <= 4 or nome.lower() in PROTETTI})
        except psutil.Error:
            pass
    ram = psutil.virtual_memory()
    dischi = []
    for parte in psutil.disk_partitions(all=False):
        try:
            uso = psutil.disk_usage(parte.mountpoint)
            dischi.append({"disco": parte.mountpoint, "uso": uso.percent, "liberi_gb": round(uso.free / 1e9, 1)})
        except Exception:
            pass
    batteria = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
    _stato.update({
        "cpu": psutil.cpu_percent(None),
        "core": core,
        "ram": ram.percent,
        "ram_usata_gb": round(ram.used / 1e9, 1),
        "ram_totale_gb": round(ram.total / 1e9, 1),
        "dischi": dischi,
        "gpu": _gpu(),
        "top_cpu": sorted(processi, key=lambda x: x["cpu"], reverse=True)[:6],
        "top_ram": sorted(processi, key=lambda x: x["ram_mb"], reverse=True)[:6],
        "acceso_da_ore": round((time.time() - psutil.boot_time()) / 3600, 1),
        "batteria": {"percentuale": batteria.percent, "in_carica": batteria.power_plugged} if batteria else None,
        "aggiornato": time.time(),
    })
    return _stato


def stato(completo: bool = True) -> dict:
    if not _stato or time.time() - _stato.get("aggiornato", 0) > 15:
        campiona()
    return {**_stato, "non_rispondono": _non_rispondono() if completo else []}


def riepilogo_breve() -> str:
    if not _stato:
        return "dati non ancora disponibili"
    testo = f"CPU {_stato['cpu']:.0f}%, RAM {_stato['ram']:.0f}%"
    for g in _stato.get("gpu", []):
        testo += f", GPU {g['uso']:.0f}% a {g['temperatura']:.0f}°C"
    return testo


def stato_testo(s: dict) -> str:
    righe = [f"CPU {s['cpu']:.0f}% ({s['core']} core) · RAM {s['ram']:.0f}% ({s['ram_usata_gb']}/{s['ram_totale_gb']} GB)"]
    for g in s["gpu"]:
        righe.append(f"GPU {g['nome']}: {g['uso']:.0f}%, memoria {g['memoria_usata_mb']:.0f}/{g['memoria_totale_mb']:.0f} MB, "
                     f"{g['temperatura']:.0f}°C")
    for d in s["dischi"]:
        righe.append(f"Disco {d['disco']} pieno al {d['uso']:.0f}% ({d['liberi_gb']} GB liberi)")
    righe.append("Programmi che usano più CPU: " + ", ".join(f"{p['nome']} {p['cpu']}%" for p in s["top_cpu"][:5]))
    righe.append("Programmi che usano più RAM: " + ", ".join(f"{p['nome']} {p['ram_mb']} MB" for p in s["top_ram"][:5]))
    if s.get("non_rispondono"):
        righe.append("NON RISPONDONO: " + ", ".join(p["nome"] for p in s["non_rispondono"]))
    if s.get("batteria"):
        righe.append(f"Batteria {s['batteria']['percentuale']:.0f}%")
    righe.append(f"Acceso da {s['acceso_da_ore']} ore")
    return "\n".join(righe)


# --- Azioni sui programmi -----------------------------------------------------------
def trova_processi(nome_o_pid: str) -> list[psutil.Process]:
    nome_o_pid = str(nome_o_pid).strip()
    if nome_o_pid.isdigit():
        try:
            return [psutil.Process(int(nome_o_pid))]
        except psutil.Error:
            return []
    cercato = nome_o_pid.lower().removesuffix(".exe")
    if len(cercato) < 2:
        return []  # un nome vuoto "starebbe" in ogni programma: sarebbero tutti
    trovati = []
    for p in psutil.process_iter(["name"]):
        nome = (p.info["name"] or "").lower().removesuffix(".exe")
        if nome == cercato:
            trovati.append(p)
    if not trovati and len(cercato) >= 3:  # corrispondenza parziale (es. "chrome" -> "chrome.exe")
        trovati = [p for p in psutil.process_iter(["name"]) if cercato in (p.info["name"] or "").lower()]
    return trovati


def cambia_priorita(nome_o_pid: str, bassa: bool = True) -> str:
    processi = [p for p in trova_processi(nome_o_pid) if not _protetto(p)]
    if not processi:
        return f"Non ho trovato programmi modificabili chiamati '{nome_o_pid}'."
    classe = psutil.BELOW_NORMAL_PRIORITY_CLASS if bassa else psutil.NORMAL_PRIORITY_CLASS
    fatti = 0
    for p in processi:
        try:
            p.nice(classe)
            fatti += 1
        except psutil.Error:
            pass
    verso = "abbassato" if bassa else "riportato alla normalità"
    return f"Ho {verso} la priorità di {processi[0].name()} ({fatti} processi)."


def chiudi(nome_o_pid: str) -> str:
    processi = [p for p in trova_processi(nome_o_pid) if not _protetto(p)]
    if not processi:
        return f"Non ho trovato programmi chiudibili chiamati '{nome_o_pid}' (quelli di sistema non li tocco)."
    nome = processi[0].name()
    for p in processi:
        try:
            p.terminate()
        except psutil.Error:
            pass
    _, vivi = psutil.wait_procs(processi, timeout=5)
    for p in vivi:
        try:
            p.kill()
        except psutil.Error:
            pass
    return f"Ho chiuso {nome}."


# --- Sorveglianza continua --------------------------------------------------------------
async def ciclo(notifica):
    """Ogni 5 secondi controlla il PC e avvisa in caso di sovraccarico o programmi bloccati."""
    from . import approvazioni

    await asyncio.to_thread(campiona)
    cpu_alta_da = None
    ultimo_avviso: dict[str, float] = {}
    bloccati_da: dict[int, int] = {}  # pid -> quanti controlli di fila (ogni 30 secondi) non risponde
    giro = 0

    def puo_avvisare(chiave: str, minuti: float, ricorda: bool = False) -> bool:
        """`ricorda`: l'ultima volta vale anche dopo un riavvio (il disco pieno e lo stesso programma bloccato
        si annunciavano a ogni accensione, anche tre volte al giorno)."""
        quando = ultimo_avviso.get(chiave) or (_avvisi_ricordati().get(chiave, 0) if ricorda else 0)
        if time.time() - quando > minuti * 60:
            ultimo_avviso[chiave] = time.time()
            if ricorda:
                _ricorda_avviso(chiave)
            return True
        return False

    while True:
        await asyncio.sleep(5)
        giro += 1
        try:
            s = await asyncio.to_thread(campiona)
            # CPU al massimo per più di un minuto
            if s["cpu"] > 92:
                cpu_alta_da = cpu_alta_da or time.time()
            else:
                cpu_alta_da = None
            if cpu_alta_da and time.time() - cpu_alta_da > 60 and puo_avvisare("cpu", 15):
                primo_piano = pid_in_primo_piano()
                colpevole = next((p for p in s["top_cpu"] if p["pid"] != primo_piano
                                  and p["nome"].lower() not in PROTETTI and p["pid"] not in _MIEI_PID), None)
                if colpevole and config.OTTIMIZZAZIONE_AUTOMATICA:
                    esito = await asyncio.to_thread(cambia_priorita, str(colpevole["pid"]), True)
                    await notifica(f"Il processore è al massimo da più di un minuto. {esito} "
                                   "Così il resto del sistema resta reattivo.", "sistema")
                elif colpevole:
                    await approvazioni.chiedi("subito", f"Il processore è al {s['cpu']:.0f}% da più di un minuto, soprattutto per "
                                              f"{colpevole['nome']}. Vuoi che ne abbassi la priorità?", f"rallentare {colpevole['nome']}",
                                              esegui=lambda n=str(colpevole["pid"]): asyncio.to_thread(cambia_priorita, n, True), categoria="sistema")
            # RAM quasi piena
            if s["ram"] > 92 and puo_avvisare("ram", 15):
                pesante = next((p for p in s["top_ram"] if p["nome"].lower() not in PROTETTI
                                and p["pid"] not in _MIEI_PID), None)
                if pesante:
                    await approvazioni.chiedi("subito", f"Attenzione: la memoria RAM è piena al {s['ram']:.0f}% e il sistema rischia "
                                              f"di bloccarsi. Il programma più pesante è {pesante['nome']} "
                                              f"({pesante['ram_mb']} MB). Vuoi che lo chiuda?", f"chiudere {pesante['nome']} per liberare memoria",
                                              esegui=lambda n=pesante["nome"]: asyncio.to_thread(chiudi, n), categoria="sistema")
            # Disco quasi pieno
            # (ogni 3 giorni; ogni giorno se restano meno di 15 GB, quando Windows rischia davvero di bloccarsi)
            for d in s["dischi"]:
                urgente = d["liberi_gb"] < 15
                if d["uso"] > 92 and puo_avvisare(f"disco{d['disco']}{'!' if urgente else ''}",
                                                  24 * 60 if urgente else 3 * 24 * 60, ricorda=True):
                    await notifica(f"Il disco {d['disco']} è quasi pieno: restano {d['liberi_gb']} GB. "
                                   "Ti consiglio di liberare spazio (Impostazioni > Sistema > Archiviazione).",
                                   "sistema")
            # GPU troppo calda
            for g in s["gpu"]:
                if g["temperatura"] >= 85 and puo_avvisare("gpu_temp", 10):
                    await notifica(f"La scheda video è a {g['temperatura']:.0f}°C, è parecchio calda. "
                                   "Controlla che le ventole siano libere o abbassa un po' la grafica.", "sistema",
                                   telefono="importante")
            # Programmi bloccati (controllo ogni 30 secondi)
            if giro % 6 == 0:
                bloccati = await asyncio.to_thread(_non_rispondono)
                bloccati_da = {p["pid"]: bloccati_da.get(p["pid"], 0) + 1 for p in bloccati}
                for p in bloccati:
                    # fermo da più di un minuto (3 controlli di fila); lo stesso programma al massimo ogni 3 giorni:
                    # se l'utente non ha risposto, non gli interessa (era la stessa domanda a ogni accensione)
                    if bloccati_da[p["pid"]] >= 3 and puo_avvisare(f"blocco:{p['nome'].lower()}", 3 * 24 * 60,
                                                                   ricorda=True):
                        await approvazioni.chiedi("subito", f"{p['nome']} non risponde da un po'. Vuoi che lo chiuda io? "
                                                  "Eventuali dati non salvati in quel programma andrebbero persi.",
                                                  f"chiudere {p['nome']} che non risponde",
                                                  esegui=lambda pid=p["pid"]: asyncio.to_thread(chiudi, str(pid)), categoria="sistema")
        except Exception:
            log.exception("Errore nel controllo del sistema")
