"""Piccole funzioni utili per chiunque usi Morgana.

- backup: una copia di sicurezza di memoria, impegni, liste, voci riconosciute e aspetti creati, in un file .zip in
  «Progetti Morgana\\Backup» (le chiavi dei servizi NON ci vanno: restano solo in impostazioni.txt). Ogni settimana
  ne fa uno da sola; si tengono gli ultimi 5.
- cambio: soldi da una valuta all'altra con il cambio di oggi della Banca Centrale Europea (frankfurter.dev: gratis,
  senza chiave né account).
- non disturbare: negli orari scelti Morgana non parla da sola (gli avvisi restano scritti in chat); i promemoria e le
  chiamate continuano a funzionare.
"""
import json
import logging
import sqlite3
import time
import zipfile
from datetime import datetime
from pathlib import Path

import httpx

from . import config, memoria

log = logging.getLogger("morgana.utilita")

# accanto ai dati, fuori da OneDrive (dentro c'è la memoria di Morgana); le installazioni di prima
# (dati nella cartella di Morgana) li tengono nei Progetti come sempre
CARTELLA_BACKUP = config.PROGETTI / "Backup" if config.DATI.parent == config.BASE else config.DATI.parent / "Backup"
BACKUP_TENUTI = 5
OGNI_QUANTO = 7 * 86400


# --- Backup -------------------------------------------------------------------------------------------------------------
def fai_backup() -> Path:
    CARTELLA_BACKUP.mkdir(parents=True, exist_ok=True)
    destinazione = CARTELLA_BACKUP / f"Morgana_backup_{datetime.now():%Y-%m-%d_%H%M%S}.zip"
    copia_db = config.DATI / "backup_in_corso.db"
    copia_db.unlink(missing_ok=True)
    with memoria._lock:  # una copia coerente del database anche mentre Morgana lavora
        nuovo = sqlite3.connect(copia_db)
        memoria._conn.backup(nuovo)
        nuovo.close()
    try:
        with zipfile.ZipFile(destinazione, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(copia_db, "dati/morgana.db")
            for sotto in ("campioni_voce", "capacita", "migliorie", "ricordi", "mostrati"):  # le voci e quello che ha imparato o costruito
                base = config.DATI / sotto
                for f in base.rglob("*") if base.is_dir() else []:
                    if f.is_file():
                        z.write(f, f"dati/{f.relative_to(config.DATI).as_posix()}")
            volto = config.WEB / "volto"  # il volto di Morgana (i disegni): una copia, per sicurezza
            for f in volto.rglob("*") if volto.is_dir() else []:
                if f.is_file():
                    z.write(f, f"volto/{f.relative_to(volto).as_posix()}")
            for nome in ("funzioni.json", "automatismi.json", "abitudini.json", "offerte.json", "social.json", "lato.json"):  # cosa è sveglio, cosa fa da sola, cosa ha notato, i giochi che segue, i post
                if (config.DATI / nome).exists():
                    z.write(config.DATI / nome, f"dati/{nome}")
            if (config.DATI / "codice_pc.json").exists():  # solo l'impronta del codice, non il codice
                z.write(config.DATI / "codice_pc.json", "dati/codice_pc.json")
            z.writestr("LEGGIMI.txt", "Backup di Morgana: memoria, impegni, liste, voci, capacità imparate e il suo volto.\n"
                                      "Per ripristinarlo, a Morgana spenta, copia la cartella «dati» di questo file al "
                                      f"posto di quella in {config.DATI.parent} (il collegamento «dati» nella cartella "
                                      "di Morgana la apre).\nLe chiavi dei servizi non sono qui dentro (stanno solo "
                                      "in impostazioni.txt).\n")
    finally:
        copia_db.unlink(missing_ok=True)
    memoria.imposta("ultimo_backup", time.time())
    vecchi = sorted(CARTELLA_BACKUP.glob("Morgana_backup_*.zip"))[:-BACKUP_TENUTI]
    for f in vecchi:
        f.unlink(missing_ok=True)
    log.info("Backup fatto: %s (%.1f MB)", destinazione.name, destinazione.stat().st_size / 1e6)
    return destinazione


def elenco_backup() -> list[dict]:
    return [{"nome": f.name, "mb": round(f.stat().st_size / 1e6, 1), "quando": f.stat().st_mtime}
            for f in sorted(CARTELLA_BACKUP.glob("Morgana_backup_*.zip"), reverse=True)] if CARTELLA_BACKUP.is_dir() else []


async def ciclo_backup():
    """Una volta alla settimana, da sola (controlla ogni 6 ore; la prima volta qualche minuto dopo l'avvio)."""
    import asyncio

    await asyncio.sleep(600)
    while True:
        try:
            if time.time() - float(memoria.leggi("ultimo_backup", 0) or 0) > OGNI_QUANTO:
                await asyncio.to_thread(fai_backup)
        except Exception:  # noqa: BLE001
            log.exception("Backup automatico non riuscito")
        await asyncio.sleep(6 * 3600)


# --- Cambio delle valute ------------------------------------------------------------------------------------------------
async def cambio(importo: float, da: str, a: str) -> dict:
    da, a = (da or "").strip().upper()[:3], (a or "EUR").strip().upper()[:3]
    async with httpx.AsyncClient(timeout=10, follow_redirects=True) as c:
        r = await c.get("https://api.frankfurter.dev/v1/latest", params={"amount": importo, "from": da, "to": a})
    if r.status_code != 200:
        raise RuntimeError(f"valuta non riconosciuta ({da} o {a})")
    d = r.json()
    return {"importo": importo, "da": da, "a": a, "risultato": d["rates"][a], "data": d.get("date", "")}


# --- Non disturbare ------------------------------------------------------------------------------------------------------
def non_disturbare() -> dict:
    try:
        nd = json.loads(memoria.leggi("non_disturbare") or "{}")
    except ValueError:
        nd = {}
    return {"attivo": bool(nd.get("attivo")), "da": nd.get("da") or "23:00", "a": nd.get("a") or "07:00"}


def imposta_non_disturbare(attivo: bool | None = None, da: str | None = None, a: str | None = None) -> dict:
    nd = non_disturbare()
    if attivo is not None:
        nd["attivo"] = bool(attivo)
    for chiave, valore in (("da", da), ("a", a)):
        if valore:
            try:
                nd[chiave] = datetime.strptime(valore.strip().replace(".", ":")[:5], "%H:%M").strftime("%H:%M")
            except ValueError:
                pass
    memoria.imposta("non_disturbare", json.dumps(nd))
    return nd


def in_silenzio(categoria: str = "", adesso: datetime | None = None) -> bool:
    """True se adesso Morgana non deve parlare da sola (promemoria e chiamate esclusi)."""
    nd = non_disturbare()
    if categoria == "promemoria":
        return False
    try:  # «silenzia le notifiche» in una scena: per un po', a qualunque ora (vedi scene.notifiche)
        if adesso is None and time.time() < float(memoria.leggi("silenzio_fino") or 0):
            return True
    except ValueError:
        pass
    if not nd["attivo"]:
        return False
    ora = (adesso or datetime.now()).strftime("%H:%M")
    return (nd["da"] <= ora < nd["a"]) if nd["da"] < nd["a"] else (ora >= nd["da"] or ora < nd["a"])
