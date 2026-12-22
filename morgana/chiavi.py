"""Le chiavi gratuite dei servizi (Groq, Google Gemini, OpenRouter, ElevenLabs, GitHub per chi pubblica) e il collegamento
alla posta di Gmail (posta_gmail.py): quali mancano, la schermata dell'app che le
chiede (con il link dove ottenerle) e il salvataggio in impostazioni.txt, senza dover riavviare Morgana.
Le chiavi non escono dal PC se non verso il loro servizio, per provarle, e non si scrivono mai nei registri.
"""
import logging
import os
import re
import tempfile

import httpx

from . import config, llm

log = logging.getLogger("morgana.chiavi")

CHIAVI = [
    {"nome": "GROQ_API_KEY", "servizio": "Groq", "livello": "obbligatoria",
     "serve": "Il cervello principale: per parlare con te e capire la tua voce.",
     "link": "https://console.groq.com/keys",
     "passi": "Accedi con il tuo account Google, premi «Create API Key», scrivi «Morgana» e copia la chiave "
              "(inizia con gsk_ e si vede una volta sola).",
     "prova": ("https://api.groq.com/openai/v1/models", "bearer")},
    {"nome": "GEMINI_API_KEY", "servizio": "Google Gemini", "livello": "consigliata",
     "serve": "Altri quattro cervelli gratuiti, e per vedere foto e schermo e analizzare le partite.",
     "link": "https://aistudio.google.com/apikey",
     "passi": "Accedi con il tuo account Google, premi «Create API key» (o «Crea chiave API») e copiala.",
     "prova": ("https://generativelanguage.googleapis.com/v1beta/models", "google")},
    {"nome": "OPENROUTER_API_KEY", "servizio": "OpenRouter", "livello": "facoltativa",
     "serve": "Un cervello di riserva in più (circa 50 domande al giorno).",
     "link": "https://openrouter.ai/keys",
     "passi": "Accedi (anche con Google), premi «Create Key» e copia la chiave (inizia con sk-or-).",
     "prova": ("https://openrouter.ai/api/v1/auth/key", "bearer")},
    {"nome": "ELEVENLABS_API_KEY", "servizio": "ElevenLabs", "livello": "facoltativa",
     "serve": "La mia voce più bella e naturale (con il piano gratuito circa 20.000 lettere al mese; finite quelle, "
              "parlo con la voce di prima fino al mese dopo).",
     "link": "https://elevenlabs.io/app/settings/api-keys",
     "passi": "Accedi (anche con Google), premi «Create API Key», scrivi «Morgana», lascia acceso almeno il permesso "
              "«Text to Speech» (meglio anche «Voices» e «User» in sola lettura) e copia la chiave (inizia con sk_).",
     "prova": ("https://api.elevenlabs.io/v1/user", "xi")},
    # la posta di Gmail (posta_gmail.py): non una chiave ma l'indirizzo di un piccolo script nell'account Google
    # dell'utente; la schermata mostra i passi in fila e il pulsante «📋 Copia il codice»
    {"nome": "GMAIL_SCRIPT", "servizio": "Gmail (leggere la posta)", "livello": "facoltativa", "codice": True,
     "serve": "Per leggerti la posta e dividerla tra importanti e no, anche dall'app del telefono a PC spento. "
              "Senza password: è un piccolo script tuo, nel tuo account Google, che legge e basta (non manda, non "
              "cancella e non sposta email). Cinque minuti, una volta sola.",
     "link": "https://script.new",
     "passi": "Premi «📋 Copia il codice» qui sotto.|"
              "Apri script.new (il link qui sotto) con il tuo account Google: si apre un progetto nuovo. Cancella le "
              "righe che ci sono, incolla il codice (Ctrl+V) e salva (Ctrl+S).|"
              "In alto a destra premi «Esegui il deployment» (Deploy) → «Nuovo deployment» → ⚙️ vicino a «Seleziona "
              "tipo» → «App web». Lascia «Esegui come: Me» e a «Chi ha accesso» scegli «Chiunque» (lo protegge la "
              "parola segreta che c'è nel codice). Premi «Esegui il deployment».|"
              "«Autorizza accesso» → scegli il tuo account. Google avvisa «Google non ha verificato questa app»: è "
              "normale, lo script è tuo. Premi «Avanzate» → «Vai a … (non sicuro)» → «Consenti».|"
              "Copia l'URL dell'app web (finisce con /exec), incollalo qui sopra e premi «💾 Salva le chiavi».",
     "prova": ("gmail", "gmail")},
    # solo dove si pubblica Morgana per gli amici (c'è la chiave di firma): gli altri non la vedono
    {"nome": "GITHUB_TOKEN", "servizio": "GitHub", "livello": "facoltativa", "solo_chi_pubblica": True,
     "serve": "Per pubblicare su GitHub gli aggiornamenti di Morgana per gli amici (PC e telefono). Solo per il progetto "
              "«morgana»: non può toccare nient'altro del tuo account.",
     "link": "https://github.com/settings/personal-access-tokens/new",
     "passi": "Nome «Morgana», scadenza «No expiration» (o un anno), «Repository access» → «Only select repositories» → "
              "scegli «morgana»; in «Permissions» → «Repository permissions» → «Contents» metti «Read and write». "
              "Premi «Generate token» e copiala (inizia con github_pat_).",
     "prova": ("https://api.github.com/user", "bearer")},
]
PER_NOME = {c["nome"]: c for c in CHIAVI}
DETTAGLI: dict[str, str] = {}  # l'ultima prova, spiegata (per ora solo Gmail): la schermata la mostra sotto il campo


def _visibile(c: dict) -> bool:
    if not c.get("solo_chi_pubblica"):
        return True
    from . import aggiornamenti_pc

    return aggiornamenti_pc.pubblica_qui()


def stato() -> list[dict]:
    """Per la schermata: i servizi, se la chiave c'è già (il valore non lo si manda mai alla pagina) e dove ottenerla."""
    return [{k: v for k, v in c.items() if k not in ("prova", "solo_chi_pubblica")}
            | {"impostata": bool(config.env(c["nome"]))} for c in CHIAVI if _visibile(c)]


def mancanti() -> list[str]:
    """Le chiavi importanti che mancano (obbligatoria e consigliata): se ce n'è una, la schermata si apre da sola."""
    return [c["nome"] for c in CHIAVI if c["livello"] != "facoltativa" and not config.env(c["nome"])]


def pulisci(valore: str) -> str:
    return (valore or "").strip().strip("\"'").strip()


def sembra_una_chiave(valore: str) -> bool:
    return 20 <= len(valore) <= 300 and not re.search(r"\s", valore)


async def prova(nome: str, valore: str) -> str:
    """«valida», «non valida» o «non verificata» (il servizio non risponde: manca internet?)."""
    indirizzo, modo = PER_NOME[nome]["prova"]
    if modo == "gmail":
        from . import posta_gmail

        esito, DETTAGLI[nome] = await posta_gmail.prova(valore)
        return esito
    intestazioni = ({"x-goog-api-key": valore} if modo == "google" else {"xi-api-key": valore} if modo == "xi"
                    else {"Authorization": f"Bearer {valore}"})
    try:
        async with httpx.AsyncClient(timeout=10) as c:
            r = await c.get(indirizzo, headers=intestazioni)
    except httpx.HTTPError as e:
        log.info("Chiave %s non provata: %s", nome, type(e).__name__)
        return "non verificata"
    if r.status_code == 200:
        return "valida"
    if modo == "xi" and "missing_permissions" in r.text:
        return "valida"  # la chiave c'è, solo senza il permesso di leggere l'account: per parlare basta
    if r.status_code in (400, 401, 403):
        return "non valida"
    return "non verificata"  # 429, 5xx...: il servizio c'è ma adesso non dice se la chiave va


def salva(nuove: dict[str, str]):
    """Scrive le chiavi in impostazioni.txt (al posto della riga che c'era, o in fondo), le rende subito attive e
    ricollega i cervelli: niente riavvio."""
    percorso = config.FILE_IMPOSTAZIONI
    grezzo = percorso.read_bytes() if percorso.exists() else b""
    bom = grezzo.startswith(b"\xef\xbb\xbf")
    testo = grezzo.decode("utf-8-sig", errors="replace")
    for nome, valore in nuove.items():
        riga = f"{nome}={valore}"
        testo, n = re.subn(rf"^[ \t]*{re.escape(nome)}[ \t]*=.*$", lambda _: riga, testo, count=1, flags=re.M)
        if not n:
            testo = testo.rstrip("\r\n") + ("\n" if testo else "") + riga + "\n"
        os.environ[nome] = valore
    # prima in un file accanto, poi al suo posto: se qualcosa va storto a metà, impostazioni.txt resta com'era
    fd, temporaneo = tempfile.mkstemp(dir=percorso.parent, prefix=".impostazioni-", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8-sig" if bom else "utf-8", newline="") as f:
        f.write(testo)
    os.replace(temporaneo, percorso)
    llm.PROVIDERS = llm._crea_provider()
    log.info("Chiavi salvate: %s | cervelli: %s", ", ".join(nuove), [p.nome for p in llm.disponibili()])
