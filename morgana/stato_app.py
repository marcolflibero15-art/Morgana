"""Lo stato dei programmi del PC: «a che punto è il download di Steam?», «cosa c'è aperto sul PC?».

Steam scrive lo stato di ogni gioco nei file steamapps/appmanifest_<id>.acf (quanto c'è da scaricare e quanto è già
arrivato), ma durante un download li aggiorna solo ogni tanto (all'inizio, in pausa, alla fine). Il suo registro
logs/content_log.txt invece annota ogni minuto la velocità («Current download rate: 21.0 Mbps») e quando un
aggiornamento parte o si ferma: dal punto di partenza più la velocità di ogni minuto si sa a che punto è adesso.
Solo lettura: niente viene cambiato in Steam.
"""
import logging
import os
import re
import time
from datetime import datetime
from pathlib import Path

log = logging.getLogger("morgana.stato_app")

# StateFlags di Steam (bit): 2 aggiornamento necessario, 4 installato, 256 in corso, 512 in pausa, 1024 avviato
IN_CORSO, IN_PAUSA, AVVIATO, DA_AGGIORNARE = 256, 512, 1024, 2


def cartella_steam() -> Path | None:
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            p = Path(winreg.QueryValueEx(k, "SteamPath")[0])
            if p.is_dir():
                return p
    except OSError:
        pass
    for p in (Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Steam", Path(r"C:\Steam")):
        if p.is_dir():
            return p
    return None


def _chiavi(testo: str) -> dict:
    """Le coppie "chiave" "valore" di primo livello di un file .acf/.vdf di Steam."""
    return {k: v for k, v in re.findall(r'^\s*"(\w+)"\s+"([^"]*)"', testo, re.M)}


def librerie(steam: Path) -> list[Path]:
    cartelle = [steam / "steamapps"]
    try:
        vdf = (steam / "steamapps" / "libraryfolders.vdf").read_text(encoding="utf-8", errors="replace")
        for p in re.findall(r'"path"\s+"([^"]+)"', vdf):
            c = Path(p.replace("\\\\", "\\")) / "steamapps"
            if c.is_dir() and c not in cartelle:
                cartelle.append(c)
    except OSError:
        pass
    return cartelle


def _nome_pulito(nome: str) -> str:
    return re.sub(r"[™®©]", "", nome).strip()


def giochi(steam: Path) -> list[dict]:
    elenco = []
    for lib in librerie(steam):
        for f in lib.glob("appmanifest_*.acf"):
            try:
                d = _chiavi(f.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
            num = lambda k: int(d.get(k) or 0)  # noqa: E731
            elenco.append({"id": d.get("appid") or f.stem.split("_")[-1], "nome": _nome_pulito(d.get("name", "?")),
                           "stato": num("StateFlags"), "da_scaricare": num("BytesToDownload"),
                           "scaricati": num("BytesDownloaded"), "da_preparare": num("BytesToStage"),
                           "preparati": num("BytesStaged"), "in_corso_cartella": (lib / "downloading" / (d.get("appid") or "x")).is_dir()})
    return elenco


def _registro(steam: Path, quanto: int = 600_000) -> list[tuple[float, str]]:
    """Le ultime righe del registro dei download di Steam, con l'ora."""
    f = steam / "logs" / "content_log.txt"
    try:
        with open(f, "rb") as h:
            h.seek(max(0, f.stat().st_size - quanto))
            righe = h.read().decode("utf-8", errors="replace").splitlines()
    except OSError:
        return []
    fuori = []
    for r in righe:
        m = re.match(r"\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\]\s*(.*)", r)
        if m:
            try:
                fuori.append((datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").timestamp(), m.group(2)))
            except ValueError:
                pass
    return fuori


def steam_aperto() -> bool:
    try:
        import psutil

        return any((p.info.get("name") or "").lower() == "steam.exe" for p in psutil.process_iter(["name"]))
    except Exception:  # noqa: BLE001
        return True


def _gb(n: float) -> str:
    return f"{n / 1e9:.1f}".replace(".", ",") + " GB"


def _durata(secondi: float) -> str:
    if secondi < 90:
        return "un paio di minuti"
    minuti = round(secondi / 60)
    if minuti < 60:
        return f"circa {minuti} minuti"
    ore, resto = divmod(minuti, 60)
    if ore >= 24:
        return f"circa {ore // 24} giorni e {ore % 24} ore" if ore % 24 else f"circa {ore // 24} giorni"
    return f"circa {ore} or{'a' if ore == 1 else 'e'}" + (f" e {resto} minuti" if resto >= 5 and ore < 5 else "")


def download_steam(adesso: float | None = None) -> dict:
    """{"aperto", "in_corso": [...], "in_coda": [...], "in_pausa": [...], "velocita": MB/s} oppure {"manca": True}."""
    steam = cartella_steam()
    if not steam:
        return {"manca": True}
    adesso = adesso or time.time()
    tutti = giochi(steam)
    registro = _registro(steam)
    # per ogni gioco: l'ultimo «update started : download X/Y» e l'ultimo cambio di stato
    partenze, stati, velocita = {}, {}, []
    for quando, testo in registro:
        m = re.match(r"AppID (\d+) update started : download (\d+)/(\d+)", testo)
        if m:
            partenze[m.group(1)] = (quando, int(m.group(2)), int(m.group(3)))
        m = re.match(r"AppID (\d+) state changed : (.*)", testo)
        if m:
            stati[m.group(1)] = (quando, m.group(2))
        m = re.match(r"Current download rate: ([\d.]+) Mbps", testo)
        if m:
            velocita.append((quando, float(m.group(1)) / 8 * 1e6))  # megabit al secondo -> byte al secondo
    in_corso, in_coda, in_pausa = [], [], []
    for g in tutti:
        da_fare = g["da_scaricare"] > g["scaricati"] or g["da_preparare"] > g["preparati"]
        ultimo_stato = stati.get(g["id"], (0, ""))[1]
        attivo = bool(g["stato"] & (IN_CORSO | AVVIATO | IN_PAUSA | DA_AGGIORNARE)) and (da_fare or g["in_corso_cartella"])
        if not attivo:
            continue
        sospeso = "Suspended" in ultimo_stato or bool(g["stato"] & IN_PAUSA)
        corre = "Update Running" in ultimo_stato and not sospeso
        voce = {"nome": g["nome"], "totale": g["da_scaricare"], "fatti": g["scaricati"]}
        if g["id"] in partenze:
            inizio, fatti0, totale = partenze[g["id"]]
            voce["totale"] = totale or voce["totale"]
            if corre:  # da quando è ripartito: i byte della velocità di ogni minuto
                passati, prima = fatti0, inizio
                for quando, bps in velocita:
                    if quando > inizio:
                        passati += bps * (quando - prima)
                        prima = quando
                voce["fatti"] = min(max(passati, g["scaricati"]), voce["totale"])
            else:
                voce["fatti"] = max(fatti0, g["scaricati"])
        (in_corso if corre else in_pausa if sospeso else in_coda).append(voce)
    recenti = [b for q, b in velocita if adesso - q < 300][-3:]
    return {"aperto": steam_aperto(), "in_corso": in_corso, "in_coda": in_coda, "in_pausa": in_pausa,
            "velocita": (sum(recenti) / len(recenti)) if recenti else 0.0}


def frase_steam(stato: dict, filtro: str = "") -> str:
    if stato.get("manca"):
        return "Su questo PC non trovo Steam."
    voci = stato["in_corso"] + stato["in_pausa"] + stato["in_coda"]
    if filtro and not re.search(r"steam", filtro, re.I):
        voci_f = [v for v in voci if filtro.lower() in v["nome"].lower()]
        if not voci_f:
            return f"«{filtro}» non si sta scaricando né aggiornando su Steam."
    parti = []
    for v in stato["in_corso"]:
        pct = int(v["fatti"] / v["totale"] * 100) if v["totale"] else 0
        frase = f"Steam sta scaricando «{v['nome']}»: circa {_gb(v['fatti'])} su {_gb(v['totale'])} ({pct}%)"
        if stato["velocita"] > 1000:
            mbs = f"{stato['velocita'] / 1e6:.1f}".replace(".", ",")
            frase += f", a {mbs} MB al secondo; finisce tra {_durata((v['totale'] - v['fatti']) / stato['velocita'])}"
        parti.append(frase + ".")
    if stato["in_pausa"]:
        parti.append("In pausa: " + ", ".join(f"«{v['nome']}» ({int(v['fatti'] / v['totale'] * 100) if v['totale'] else 0}%)"
                                                 for v in stato["in_pausa"]) + ".")
    if stato["in_coda"]:
        parti.append("In coda: " + ", ".join(f"«{v['nome']}»" for v in stato["in_coda"]) + ".")
    if not parti:
        parti.append("Su Steam non c'è nessun download in corso: i giochi sono aggiornati.")
    if not stato["aperto"] and (stato["in_corso"] or stato["in_pausa"] or stato["in_coda"]):
        parti.append("Però Steam adesso è chiuso, quindi il download è fermo finché non lo riapri.")
    return " ".join(parti)


def programmi_aperti() -> list[str]:
    try:
        from . import finestre

        visti, nomi = set(), []
        for f in finestre.tutte():
            if finestre._e_morgana(f) or not f.exe:
                continue
            chiave = f.exe.removesuffix(".exe")
            if chiave in visti or chiave in ("explorer", "textinputhost", "applicationframehost", "shellexperiencehost",
                                             "pickerhost", "searchhost", "startmenuexperiencehost", "lockapp"):
                continue
            visti.add(chiave)
            nomi.append(f"{f.titolo[:60]} ({chiave})")
        return nomi[:10]
    except Exception as e:  # noqa: BLE001
        log.info("Finestre non lette: %s", e)
        return []


def riassunto(app: str = "") -> str:
    """La risposta per lo strumento stato_app (in italiano, da dire a voce)."""
    app = (app or "").strip()
    steam_chiesto = not app or re.search(r"steam|download|scaric|aggiorn|gioc", app, re.I)
    parti = []
    try:
        stato = download_steam()
        if steam_chiesto or any(app.lower() in v["nome"].lower()
                                for v in stato.get("in_corso", []) + stato.get("in_pausa", []) + stato.get("in_coda", [])):
            parti.append(frase_steam(stato, "" if steam_chiesto else app))
    except Exception as e:  # noqa: BLE001
        log.warning("Stato di Steam non letto: %s", e)
        parti.append("Lo stato di Steam adesso non riesco a leggerlo.")
    aperti = programmi_aperti()
    if app and not parti:
        trovati = [a for a in aperti if app.lower() in a.lower()]
        parti.append(("Aperto sul PC: " + "; ".join(trovati) + ".") if trovati else f"«{app}» non è aperto sul PC.")
    elif not app and aperti:
        parti.append("Programmi aperti sul PC: " + "; ".join(aperti) + ".")
    return " ".join(parti)
