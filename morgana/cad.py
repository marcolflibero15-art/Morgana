"""Il filo tra i programmi di disegno 3D (Fusion, Onshape, FreeCAD, Blender, Tinkercad…) e l'ologramma.

Si esporta come sempre (3MF, STL, GLB, OBJ): Morgana si accorge del file appena arriva in Download, sul Desktop, in
Documenti o tra gli ologrammi, e propone di vederlo. Se il file è già aperto nell'ologramma ed esportandolo di nuovo
cambia, la pagina si aggiorna da sola (chiede l'ora del file ogni due secondi e mezzo, vedi `stato`). I programmi che
lavorano nel browser non sovrascrivono: scaricano «Supporto (1).stl», «Supporto (2).stl»… per l'ologramma sono sempre lo
stesso progetto, e vale l'ultimo.

Non si apre e non si copia niente: del file si guardano solo nome, grandezza e ora. Alla pagina si danno soltanto i file
trovati così, con un indirizzo che non dice dove stanno nel PC.
"""
import asyncio
import hashlib
import json
import logging
import os
import re
import time
from pathlib import Path
from urllib.parse import quote

from . import config, memoria

log = logging.getLogger("morgana.cad")
TIPI = (".3mf", ".stl", ".glb", ".obj")
PASSO = 5                      # secondi tra uno sguardo alle cartelle e l'altro
MASSIMO = 150_000_000          # oltre, l'ologramma non lo regge
MASSIME_VOCI = 6000            # una cartella enorme si guarda solo in parte: niente lavoro pesante in sottofondo
RICORDATI = 40
PREFISSO = "/media/cad/"
_registro: dict[str, dict] = {}   # id -> {"cartella", "base", "tipo", "nome"}: un progetto, con tutte le sue versioni
_guardati: dict[str, float] = {}  # id -> fino a quando è aperto nell'ologramma (lì si aggiorna da solo: niente avviso)
_letto = False


def cartelle() -> list[tuple[Path, int]]:
    """Dove i programmi salvano di solito, e quanto in fondo guardare (0 = solo i file lì dentro)."""
    casa = Path.home()
    tutte = [(casa / "Downloads", 0), (casa / "Desktop", 1), (casa / "OneDrive" / "Desktop", 1), (casa / "Documents", 2),
             (casa / "OneDrive" / "Documents", 2), (casa / "OneDrive" / "Documenti", 2), (config.OLOGRAMMI, 3)]
    viste, buone = set(), []
    for c, fondo in tutte:
        try:
            vera = c.resolve()
            if vera not in viste and vera.is_dir():
                viste.add(vera)
                buone.append((vera, fondo))
        except OSError:
            continue
    return buone


def _escluse() -> set[Path]:  # quello che scrive Morgana, e il suo programma
    return {p.resolve() for p in (config.BASE, config.DATI, config.OLOGRAMMI / "Composizioni", config.OLOGRAMMI / "Da stampare")}


def guarda() -> dict[str, tuple[float, int]]:
    """I file 3D che ci sono adesso: percorso -> (ora, grandezza)."""
    trovati, fuori, resto = {}, _escluse(), [MASSIME_VOCI]
    progetti, ologrammi = config.PROGETTI.resolve(), config.OLOGRAMMI.resolve()

    def entra(cartella: Path, fondo: int):
        sotto = []
        try:
            with os.scandir(cartella) as voci:
                for v in voci:
                    resto[0] -= 1
                    if resto[0] < 0:
                        return
                    if v.name.startswith((".", "~", "$")):
                        continue
                    if v.is_dir(follow_symlinks=False):
                        if fondo > 0 and v.name.lower() not in ("node_modules", "appdata", "windowspowershell"):
                            sotto.append(Path(v.path))
                    elif v.name.lower().endswith(TIPI):
                        st = v.stat()
                        if 0 < st.st_size < MASSIMO:
                            trovati[v.path] = (st.st_mtime, st.st_size)
        except OSError:  # una cartella che non si può leggere, o sparita intanto
            return
        for c in sotto:
            if c not in fuori and c != progetti:
                entra(c, fondo - 1)

    for cartella, fondo in cartelle():
        resto[0] = MASSIME_VOCI
        if cartella not in fuori and (cartella == ologrammi or not cartella.is_relative_to(progetti)):
            entra(cartella, fondo)
    return trovati


# --- Un progetto e le sue versioni ----------------------------------------------------------------------------------
def _famiglia(percorso: Path) -> tuple[str, str]:
    """«Supporto (2).stl» è una versione di «Supporto.stl»."""
    return re.sub(r"\s*\((\d{1,3})\)$", "", percorso.stem) or percorso.stem, percorso.suffix.lower()


def _carica():
    global _letto
    if _letto:
        return
    _letto = True
    try:
        for ident, p in json.loads(memoria.leggi("cad_progetti") or "{}").items():
            if re.fullmatch(r"[0-9a-f]{12}", ident) and p.get("tipo") in TIPI:
                _registro.setdefault(ident, p)
    except (ValueError, AttributeError, TypeError):
        log.warning("Elenco dei progetti CAD illeggibile: ricomincio")


def registra(percorso: Path) -> str:
    """Il progetto di quel file: il suo codice (lo stesso per tutte le versioni)."""
    _carica()
    percorso = Path(percorso)
    base, tipo = _famiglia(percorso)
    cartella = str(percorso.parent)
    ident = hashlib.sha1(f"{cartella}|{base}|{tipo}".lower().encode()).hexdigest()[:12]
    _registro.pop(ident, None)
    _registro[ident] = {"cartella": cartella, "base": base, "tipo": tipo, "nome": base.replace("_", " ").strip()[:60]}
    for vecchio in list(_registro)[:-RICORDATI]:
        _registro.pop(vecchio)
    memoria.imposta("cad_progetti", json.dumps(_registro, ensure_ascii=False))
    return ident


def versione(ident: str) -> Path | None:
    """Il file più nuovo di quel progetto (None: non c'è più, o il codice non è di un progetto trovato)."""
    _carica()
    p = _registro.get(ident)
    if not p:
        return None
    meglio, ora = None, 0.0
    try:
        with os.scandir(p["cartella"]) as voci:
            for v in voci:
                if v.name.lower().endswith(p["tipo"]) and _famiglia(Path(v.name)) == (p["base"], p["tipo"]):
                    st = v.stat()
                    if st.st_mtime > ora and 0 < st.st_size < MASSIMO:
                        meglio, ora = Path(v.path), st.st_mtime
    except OSError:
        return None
    return meglio


def url(ident: str) -> str:
    p = _registro[ident]
    return f"{PREFISSO}{ident}/{quote(p['base'] + p['tipo'])}"


def da_url(indirizzo: str) -> Path | None:
    m = re.match(re.escape(PREFISSO) + r"([0-9a-f]{12})/", indirizzo or "")
    return versione(m[1]) if m else None


def elenco() -> list[dict]:
    """I progetti trovati, per l'elenco dell'ologramma: i più nuovi per primi."""
    _carica()
    fatti = [(f.stat().st_mtime, ident) for ident in list(_registro) if (f := versione(ident))]
    return [{"nome": "📁 " + _registro[i]["nome"], "url": url(i), "tipo": _registro[i]["tipo"][1:], "data": ora} for ora, i in sorted(fatti, reverse=True)]


def ultimo() -> str:
    """L'indirizzo dell'ultimo progetto esportato (vuoto: ancora nessuno). Se Morgana si è appena accesa, guarda adesso."""
    fatti = elenco()
    if not fatti:
        file = guarda()
        if file:
            registra(Path(max(file, key=lambda f: file[f][0])))
            fatti = elenco()
    return fatti[0]["url"] if fatti else ""


def stato(indirizzo: str, percorso: Path | None = None) -> float:
    """L'ora del file aperto nell'ologramma (0: non c'è). Chiederlo vuol dire che è aperto: niente avvisi su di lui."""
    file = percorso or da_url(indirizzo)
    if file is None:
        return 0.0
    if m := re.match(re.escape(PREFISSO) + r"([0-9a-f]{12})/", indirizzo):
        _guardati[m[1]] = time.time() + 15
    try:
        return file.stat().st_mtime
    except OSError:
        return 0.0


def trova(nome: str, grande: int, ora_ms: float) -> str:
    """Il file scelto dalla pagina con 📂 è uno di quelli delle cartelle guardate? Allora si apre da lì, e resta legato al
    programma che lo salva. Per riconoscerlo servono nome, grandezza e ora uguali."""
    if not nome.lower().endswith(TIPI) or "/" in nome or "\\" in nome:
        return ""
    for file, (ora, byte) in guarda().items():
        if byte == grande and abs(ora * 1000 - ora_ms) < 2100 and Path(file).name.lower() == nome.lower():
            return url(registra(Path(file)))
    return ""


# --- Lo sguardo alle cartelle ---------------------------------------------------------------------------------------
class Osservatore:
    """Riceve ogni volta i file che ci sono e dice quali sono nuovi o cambiati, quando hanno finito di essere scritti."""

    def __init__(self):
        self.prima: dict[str, tuple[float, int]] | None = None
        self.attesa: dict[str, tuple[float, int]] = {}

    def passo(self, adesso: dict[str, tuple[float, int]]) -> list[Path]:
        if self.prima is None:  # quello che c'era già all'accensione non è una novità
            self.prima = adesso
            return []
        pronti = []
        for file, com_e in adesso.items():
            if self.prima.get(file) == com_e:
                continue
            if self.attesa.get(file) == com_e:  # uguale a cinque secondi fa: ha finito
                self.attesa.pop(file)
                self.prima[file] = com_e
                pronti.append(Path(file))
            else:
                self.attesa[file] = com_e
        self.attesa = {f: c for f, c in self.attesa.items() if f in adesso}
        self.prima = {f: c for f, c in self.prima.items() if f in adesso}
        return pronti


def annuncio(nomi: list[str]) -> str:
    if len(nomi) == 1:
        return f"🔗 È arrivato il progetto 3D «{nomi[0]}». Te lo apro in ologramma? Se poi lo esporti di nuovo, si aggiorna da solo."
    return f"🔗 Sono arrivati {len(nomi)} progetti 3D: «{'», «'.join(nomi[:4])}»{'…' if len(nomi) > 4 else ''}. Li trovi nell'elenco dell'ologramma."


async def ciclo(notifica):
    from . import giochi_attivi

    occhio, da_dire = Osservatore(), {}
    await asyncio.sleep(20)  # all'accensione ha altro da fare
    while True:
        try:
            adesso, prima_volta = await asyncio.to_thread(guarda), occhio.prima is None
            nuovi = occhio.passo(adesso)
            if prima_volta:  # i progetti delle ultime settimane: subito nell'elenco dell'ologramma, senza dirlo
                recenti = sorted((ora, f) for f, (ora, _) in adesso.items() if ora > time.time() - 30 * 86400)[-12:]
                await asyncio.to_thread(lambda: [registra(Path(f)) for _, f in recenti])
            for file in nuovi:
                ident = registra(file)
                if _guardati.get(ident, 0) < time.time():  # se è aperto nell'ologramma si aggiorna lì
                    da_dire[ident] = _registro[ident]["nome"]
            if da_dire and not giochi_attivi.in_pausa():  # durante una partita si aspetta
                nomi, da_dire = list(da_dire.values()), {}
                log.info("Progetti 3D nuovi: %d", len(nomi))
                await notifica(annuncio(nomi), "suggerimento", parla=False, mostra=False,
                               azioni=[{"etichetta": "🛸 Aprilo in ologramma", "comando": "Apri in ologramma l'ultimo progetto che ho esportato"}])
        except Exception as e:  # noqa: BLE001 - uno sguardo andato male non ferma i prossimi
            log.warning("Sguardo ai progetti 3D non riuscito: %s", e)
        await asyncio.sleep(PASSO)
