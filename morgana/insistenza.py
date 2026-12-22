"""I promemoria che non si possono perdere: «ricordami la pastiglia alle 8 e insisti finché non l'ho presa».

Un promemoria normale si dice una volta. Con «insisti» Morgana lo ripete dopo 10, 20 e 40 minuti finché l'utente non dice
«fatto» (o tocca ✅ Fatto); la terza volta, se non è al PC, fa squillare il telefono. Poi si ferma e lo lascia scritto.
Vale anche per quelli che si ripetono ogni giorno.
"""
import json
import re
import time

from . import memoria

DOPO = (10 * 60, 20 * 60, 40 * 60)  # secondi dalla prima volta
FATTO = re.compile(r"(ok |okay |si |sì |va bene )?((l |le |li )?ho )?(gi[aà] |appena )?(fatto|fatta|fatte|presa|preso|prese|presi|finito|finita)"
                   r"( tutto| gi[aà]| adesso| ora)?( grazie)?( morgana)?")

# «…e insisti finché non l'ho fatto», «…e ripetimelo», «…finché non ti dico fatto»: è un modo di ricordarlo, non la cosa da
# ricordare. (Le stesse parole in web/telefono.js: INSISTI)
INSISTI = re.compile(r"[\s,;.]*\b((e |ma |però )*(insisti|insistendo|continua a (ricordarmelo|dirmelo|insistere)|ripetimelo|ricordamelo ancora|"
                     r"non (mollarmi|mollare|smettere|darmi tregua))\b.*|(e )?(fin ?ch[eéè]|fino a (quando|che)) non (te lo|ti|mi|lo|la|li|le|l['’]|ho|rispondo)\b.*)$",
                     re.I | re.S)


def senza_insisti(testo: str) -> tuple[str, bool]:
    """(la cosa da ricordare, se ha chiesto di insistere)."""
    pulito = INSISTI.sub("", testo or "").strip(" ,;.")
    return (pulito, True) if pulito and pulito != (testo or "").strip(" ,;.") else (testo, False)


def _leggi(chiave: str) -> list:
    try:
        d = json.loads(memoria.leggi(chiave) or "[]")
    except ValueError:
        d = []
    return d if isinstance(d, list) else []


def _chiave(testo: str) -> str:
    return " ".join(sorted(memoria._parole_impegno(testo)))


def segna(testo: str, si: bool = True):
    """Questo promemoria va ripetuto finché non è fatto (o non più)."""
    chiavi = [k for k in _leggi("insistenti") if k != _chiave(testo)]
    memoria.imposta("insistenti", json.dumps((chiavi + [_chiave(testo)] if si else chiavi)[-60:], ensure_ascii=False))


def richiesta(testo: str) -> bool:
    return _chiave(testo) in _leggi("insistenti")


def attive() -> list[dict]:
    return [x for x in _leggi("insistenze") if isinstance(x, dict) and x.get("testo")]


def _salva(lista: list[dict]):
    memoria.imposta("insistenze", json.dumps(lista[-20:], ensure_ascii=False))


def parte(testo: str, adesso: float | None = None):
    """Il promemoria è stato detto la prima volta."""
    adesso = adesso or time.time()
    _salva([x for x in attive() if _chiave(x["testo"]) != _chiave(testo)] + [{"testo": testo, "dal": adesso, "volte": 0}])


def da_ripetere(adesso: float | None = None) -> list[tuple[str, int]]:
    """(testo, quale volta: 1, 2, 3) di quelli da ridire adesso. Dopo l'ultima si toglie dall'elenco."""
    adesso, restano, ora = adesso or time.time(), [], []
    prima = attive()
    for x in prima:
        volte = x.get("volte", 0)
        if volte < len(DOPO) and adesso >= x["dal"] + DOPO[volte]:
            # Morgana spenta per ore: una volta sola, non tutte quelle saltate
            while volte < len(DOPO) and adesso >= x["dal"] + DOPO[volte]:
                volte += 1
            ora.append((x["testo"], volte))
            x = {**x, "volte": volte}
        if x.get("volte", 0) < len(DOPO):
            restano.append(x)
    if ora:
        _salva(restano)
    return ora


def fatto() -> str:
    """L'utente dice «fatto»: si smette di insistere sull'ultimo ("" se non c'era niente da smettere)."""
    lista = attive()
    if not lista:
        return ""
    _salva(lista[:-1])
    resto = lista[:-1]
    return "Bene, segnato." + (f" Resta da fare: {resto[-1]['testo']}." if resto else "")


def dimentica(testo: str):
    """Il promemoria è stato cancellato."""
    parole = memoria._parole_impegno(testo)
    if parole:
        memoria.imposta("insistenti", json.dumps([k for k in _leggi("insistenti") if not parole <= set(k.split())], ensure_ascii=False))
        _salva([x for x in attive() if not parole <= memoria._parole_impegno(x["testo"])])
