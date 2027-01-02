"""Le app che servono a Morgana, una per funzione, con il link ufficiale per installarle (tutte gratuite).

Si vedono in due posti:
- nella finestra di Morgana (❓ Tutorial → 🧰 App per Morgana), con accanto quali ci sono già su questo PC;
- nella pagina «INSTALLA SU UN ALTRO PC.html» nella cartella di Morgana: si apre con un doppio clic anche su un
  computer nuovo, dove Morgana non c'è ancora. La pagina la riscrive Morgana all'avvio, così resta uguale a questa lista.
"""
import html
import logging
import os
import shutil
from pathlib import Path

from . import config

log = logging.getLogger("morgana.app_necessarie")
PAGINA = config.BASE / "INSTALLA SU UN ALTRO PC.html"
LIVELLI = {"necessaria": "Necessaria", "consigliata": "Consigliata", "facoltativa": "Facoltativa"}


def _uno(*percorsi) -> bool:
    return any(p and Path(os.path.expandvars(str(p))).exists() for p in percorsi)


def _nel_menu_start(nome: str) -> bool:
    from . import computer

    try:
        return bool(computer.trova_app(nome, preciso=True))
    except Exception:  # noqa: BLE001
        return False


def _blender() -> bool:
    from . import creativita

    return bool(creativita.trova_blender())


def _openscad() -> bool:
    from . import creativita

    return bool(creativita.trova_openscad())


def _tailscale() -> bool:
    from . import remoto

    return bool(remoto.eseguibile())


APP = [
    {"id": "python", "nome": "Python 3.11", "livello": "necessaria", "icona": "🐍",
     "serve": "È il «motore» di Morgana: senza, non parte. Durante l'installazione spunta «Add python.exe to PATH».",
     "link": "https://www.python.org/downloads/release/python-3119/", "c_e": lambda: True},
    {"id": "webview2", "nome": "Microsoft Edge WebView2", "livello": "necessaria", "icona": "🪟",
     "serve": "La finestra di Morgana e il Visore. Su Windows 11 c'è già: serve solo su Windows 10 vecchi.",
     "link": "https://developer.microsoft.com/microsoft-edge/webview2/", "c_e": lambda: True},
    {"id": "nvidia", "nome": "Driver della scheda video NVIDIA", "livello": "consigliata", "icona": "🎮",
     "serve": "La voce naturale di Morgana, le immagini, i video e i modelli 3D girano sulla scheda video.",
     "link": "https://www.nvidia.com/it-it/drivers/",
     "c_e": lambda: bool(shutil.which("nvidia-smi")) or _uno(r"%SystemRoot%\System32\nvidia-smi.exe")},
    {"id": "blender", "nome": "Blender", "livello": "consigliata", "icona": "🧊",
     "serve": "Rifinisce i modelli 3D creati da Morgana (li rende pronti da stampare) e li apre per modificarli.",
     "link": "https://www.blender.org/download/", "c_e": _blender},
    {"id": "whatsapp", "nome": "WhatsApp per Windows", "livello": "consigliata", "icona": "💬",
     "serve": "Mandare messaggi su WhatsApp dal PC, per nome del contatto («scrivi a papà che arrivo»).",
     "link": "https://www.whatsapp.com/download", "c_e": lambda: _nel_menu_start("WhatsApp")},
    {"id": "tailscale", "nome": "Tailscale", "livello": "consigliata", "icona": "📱",
     "serve": "Usare l'app di Morgana sul telefono anche fuori casa (va installata anche sul telefono).",
     "link": "https://tailscale.com/download", "c_e": _tailscale},
    {"id": "openscad", "nome": "OpenSCAD", "livello": "facoltativa", "icona": "📐",
     "serve": "I pezzi tecnici in 3D con le misure precise (supporti, scatole, ingranaggi).",
     "link": "https://openscad.org/downloads.html", "c_e": _openscad},
    {"id": "ollama", "nome": "Ollama", "livello": "facoltativa", "icona": "🧠",
     "serve": "Un cervello di riserva che gira sul PC, senza limiti e senza internet.",
     "link": "https://ollama.com/download",
     "c_e": lambda: bool(shutil.which("ollama")) or _uno(r"%LOCALAPPDATA%\Programs\Ollama\ollama.exe")},
]
# la musica non ha bisogno di un'app sua: Morgana comanda quella che l'utente usa già (Spotify, YouTube Music, VLC…)


def stato() -> list[dict]:
    """La lista per la finestra, con «installata» vera per questo PC (un controllo che si rompe vale «non so»)."""
    elenco = []
    for a in APP:
        try:
            c_e = bool(a["c_e"]())
        except Exception:  # noqa: BLE001
            c_e = None
        elenco.append({k: v for k, v in a.items() if k != "c_e"} | {"installata": c_e})
    return elenco


def _pagina() -> str:
    righe = []
    titoli = {"necessaria": "Necessarie", "consigliata": "Consigliate", "facoltativa": "Facoltative"}
    for livello, titolo in titoli.items():
        righe.append(f"<h2>{titolo}</h2>")
        for a in (x for x in APP if x["livello"] == livello):
            righe.append(
                f'<a class="app {livello}" href="{html.escape(a["link"])}" target="_blank" rel="noopener">'
                f'<span class="icona">{a["icona"]}</span><span class="testo"><b>{html.escape(a["nome"])}</b>'
                f'<small>{html.escape(a["serve"])}</small></span><span class="vai">Installa ↗</span></a>')
    return f"""<!doctype html>
<html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Morgana: le app da installare</title>
<style>
  :root {{ --fondo:#12041f; --carta:#1f0a38; --bordo:#3b1a66; --testo:#f3e8ff; --tenue:#c4b5fd; --lilla:#a855f7; --ciano:#67e8f9; }}
  body {{ margin:0; background:var(--fondo); color:var(--testo); font:16px/1.5 "Segoe UI", system-ui, sans-serif; }}
  main {{ max-width:760px; margin:0 auto; padding:24px 16px 48px; }}
  h1 {{ font-size:26px; margin:8px 0 4px; }} h2 {{ font-size:18px; margin:28px 0 10px; color:var(--tenue); }}
  p {{ color:var(--tenue); }}
  ol {{ background:var(--carta); border:1px solid var(--bordo); border-radius:14px; padding:14px 14px 14px 36px; }}
  .app {{ display:flex; gap:14px; align-items:center; padding:14px 16px; margin:10px 0; border-radius:14px;
          background:var(--carta); border:1px solid var(--bordo); color:inherit; text-decoration:none; }}
  .app:hover {{ border-color:var(--lilla); box-shadow:0 0 18px rgba(168,85,247,.35); }}
  .app.necessaria {{ border-left:4px solid #f87171; }} .app.consigliata {{ border-left:4px solid var(--ciano); }}
  .icona {{ font-size:30px; }} .testo {{ flex:1; min-width:0; }} .testo small {{ display:block; color:var(--tenue); }}
  .vai {{ white-space:nowrap; padding:8px 12px; border-radius:10px; background:rgba(124,58,237,.5); }}
</style></head><body><main>
<h1>🔮 Morgana su un altro computer</h1>
<p>Tocca un'app per aprire la sua pagina ufficiale di download. Sono tutte gratuite.</p>
<ol>
  <li>Installa le app <b>necessarie</b> (Python per primo).</li>
  <li>Copia la cartella di Morgana sul nuovo PC e fai doppio clic su <b>installa.bat</b>.</li>
  <li>Apri Morgana dall'icona sul Desktop: le chiavi gratuite te le chiede lei.</li>
  <li>Poi, se vuoi, installa le altre: ognuna accende una funzione.</li>
</ol>
{''.join(righe)}
<p>Questa pagina la aggiorna Morgana da sola. Dentro Morgana la trovi anche in ❓ Tutorial → 🧰 App per Morgana, con
accanto quali sono già installate.</p>
</main></body></html>
"""


def scrivi_pagina():
    """Riscrive la pagina solo se è cambiata (la cartella è su OneDrive: niente sincronizzazioni inutili)."""
    testo = _pagina()
    try:
        if not PAGINA.exists() or PAGINA.read_text(encoding="utf-8") != testo:
            PAGINA.write_text(testo, encoding="utf-8")
            log.info("Pagina delle app da installare aggiornata")
    except OSError as e:
        log.warning("Non riesco a scrivere %s: %s", PAGINA.name, e)
