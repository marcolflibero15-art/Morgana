"""Chi può fare cosa, voce per voce.

Ogni voce riconosciuta ha un livello (proprietario, fidato, ospite) e, in più, un permesso per ogni categoria: le luci,
le serrande, le prese, sentire chi scrive, mandare messaggi, usare il PC. Il livello dà i permessi di partenza; dal
telefono (🛡️ Permessi) l'utente li cambia uno per uno, per ogni persona. Chi non è riconosciuto è un ospite.

Il telefono collegato è dell'utente: lì comanda sempre lui (come il PC quando nessuna voce è registrata).
"""
import json

from . import memoria

CATEGORIE = {
    "luci": "💡 Luci",
    "serrande": "🪟 Serrande e tapparelle",
    "clima": "🌡️ Riscaldamento e clima",
    "varchi": "🚪 Porte, cancelli e sapere se è aperto",
    "prese": "🔌 Prese e altri dispositivi",
    "messaggi_leggere": "📨 Sentire email e messaggi",
    "messaggi_mandare": "📤 Mandare messaggi ed email",
    "pc": "🖥️ Usare il PC (app, file, schermo)",
}
# i permessi di partenza di ogni livello (poi si cambiano persona per persona)
PREDEFINITI = {
    "proprietario": {c: True for c in CATEGORIE},
    "fidato": {"luci": True, "serrande": True, "prese": True, "clima": True, "varchi": False, "messaggi_leggere": False, "messaggi_mandare": False,
               "pc": False},
    "ospite": {"luci": True, "serrande": False, "prese": False, "clima": False, "varchi": False, "messaggi_leggere": False, "messaggi_mandare": False,
               "pc": False},
}
LIVELLI = ("proprietario", "fidato", "ospite")
# quale categoria serve per ogni strumento (gli altri seguono solo il livello, come prima)
STRUMENTI = {"messaggio": "messaggi_mandare", "posta": "messaggi_leggere", "arrivi": "messaggi_leggere",
             "computer": "pc", "discord": "pc", "usa_pc": "pc", "file": "pc", "guarda_schermo": "pc", "schermo": "pc", "comando": "pc",
             "documenti": "pc", "aggiornamenti": "pc", "giochi": "pc"}


def _personali() -> dict:
    try:
        dati = json.loads(memoria.leggi("permessi") or "{}")
        return dati if isinstance(dati, dict) else {}
    except ValueError:
        return {}


SCONOSCIUTA = "Voce sconosciuta"


def _chiave(nome: str) -> str:
    from . import voce

    return SCONOSCIUTA if not nome or nome == voce.SCONOSCIUTA else nome


def di(nome: str, livello: str) -> dict:
    """I permessi di una persona: quelli del suo livello, con sopra le scelte fatte per lei."""
    nome = _chiave(nome)
    base = dict(PREDEFINITI.get(livello, PREDEFINITI["ospite"]))
    personali = _personali().get(nome) or {}
    registrata = next((v["livello"] for v in memoria.voci() if v["nome"] == nome), None)
    for c, v in personali.items():
        if c in CATEGORIE and isinstance(v, bool):
            # voce riconosciuta male (il suo livello è sceso, es. l'utente «incerto» con la musica alta): le scelte fatte
            # per lei possono solo togliere, mai dare di più
            base[c] = v if registrata in (None, livello) else (base[c] and v)
    return base


def imposta(nome: str, categoria: str, consentito: bool) -> dict:
    if categoria not in CATEGORIE:
        raise ValueError("categoria sconosciuta")
    nome = _chiave(nome)
    tutti = _personali()
    tutti.setdefault(nome, {})[categoria] = bool(consentito)
    memoria.imposta("permessi", json.dumps(tutti, ensure_ascii=False))
    return tutti[nome]


def azzera(nome: str):
    """Torna ai permessi di partenza del suo livello."""
    tutti = _personali()
    tutti.pop(_chiave(nome), None)
    memoria.imposta("permessi", json.dumps(tutti, ensure_ascii=False))


def puo(ctx, categoria: str) -> bool:
    """La persona che sta parlando può farlo? Sul telefono collegato e al PC senza voci registrate: sì (è l'utente)."""
    if getattr(ctx, "canale", "") == "telefono":
        return True
    return di(getattr(ctx, "parlante", ""), getattr(ctx, "livello", "ospite")).get(categoria, False)


def potrebbe_essere_marco(ctx) -> bool:
    """Una voce sconosciuta, o una persona riconosciuta con un livello più basso del suo (es. l'utente con la musica alta):
    allora vale la pena chiedere il codice del PC. Una persona riconosciuta bene al suo livello: niente codice, solo
    il «non hai il permesso»."""
    nome = _chiave(getattr(ctx, "parlante", ""))
    if nome == SCONOSCIUTA:
        return True
    registrata = next((v["livello"] for v in memoria.voci() if v["nome"] == nome), None)
    attuale = getattr(ctx, "livello", "ospite")
    return registrata in LIVELLI and attuale in LIVELLI and LIVELLI.index(registrata) < LIVELLI.index(attuale)


def categoria_strumento(nome: str, a: dict) -> str | None:
    if nome == "casa":
        from . import domotica

        return domotica.categoria_per(a)
    if nome == "posta" and a.get("azione") in ("scrivi", "rispondi"):
        return "messaggi_mandare"
    return STRUMENTI.get(nome)


def rifiuto(categoria: str) -> str:
    return (f"NON FATTO: chi sta parlando non ha il permesso «{CATEGORIE[categoria]}». Diglielo con gentilezza: lo può "
            "concedere l'utente dall'app del telefono (🛡️ Permessi).")


def elenco() -> list[dict]:
    """Per il pannello 🛡️ Permessi: ogni voce registrata con il suo livello e i suoi permessi, più gli ospiti."""
    persone = [{"nome": v["nome"], "livello": v["livello"] if v["livello"] in LIVELLI else "ospite"}
               for v in memoria.voci()]
    for p in persone:
        p["permessi"] = di(p["nome"], p["livello"])
        p["personalizzati"] = p["nome"] in _personali()
    ospite = {"nome": "Voce sconosciuta", "livello": "ospite", "fisso": True,
              "permessi": di("Voce sconosciuta", "ospite"), "personalizzati": "Voce sconosciuta" in _personali()}
    return persone + [ospite]
