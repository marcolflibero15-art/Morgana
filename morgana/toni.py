"""Toni della voce: segni come [ironica], [ride] o [canta] nelle risposte, che cambiano solo COME Morgana dice una frase.

In chat non si vedono (al posto di [canta] resta una nota 🎵); a voce:
- con ElevenLabs diventano i segni inglesi dei modelli espressivi ([sarcastic], [laughs], [sings]…);
- con la voce di prima (quella del PC, copia della voce Google «Achernar») le frasi con un tono le dice l'originale
  di Google, che sa seguire uno stile; se Google non risponde, la voce di sempre senza tono (mai muta).
Il tono scelto da ora in poi («parla in modo ironico», «torna normale») resta in memoria: voce_tono.
Le stesse parole e gli stessi stili sono in web/telefono.js (il telefono quando risponde da solo)."""
import re

from . import memoria

# segno → (segno inglese dei modelli espressivi di ElevenLabs, come leggere la frase per la voce di Google)
TONI = {
    "ironica": ("sarcastic", "con tono ironico e un po' sarcastico, divertita e complice"),
    "ride": ("laughs", "ridendo di gusto, con una risata naturale all'inizio, divertita"),
    "sussurra": ("whispers", "sussurrando piano, vicina, come se dicesse un segreto"),
    "canta": ("sings", ""),  # per Google uno stile a parte: si canta, non si legge
    "entusiasta": ("excited", "entusiasta, piena di energia e di gioia"),
    "triste": ("sad", "triste e malinconica, lenta e morbida"),
    "sospira": ("sighs", "con un sospiro all'inizio, un po' stanca e rassegnata"),
    "sorpresa": ("surprised", "sorpresa e meravigliata"),
    "maliziosa": ("mischievously", "maliziosa e giocosa, con un sorrisetto nella voce"),
    "seccata": ("annoyed", "seccata e spazientita, ma senza urlare"),
}
SINONIMI = {"ironico": "ironica", "ironia": "ironica", "sarcastica": "ironica", "sarcastico": "ironica",
            "ridendo": "ride", "risata": "ride", "ridi": "ride", "sussurrando": "sussurra", "sottovoce": "sussurra",
            "cantando": "canta", "canto": "canta", "sospiro": "sospira", "felice": "entusiasta",
            "allegra": "entusiasta", "sorpreso": "sorpresa", "malizioso": "maliziosa", "seccato": "seccata",
            "arrabbiata": "seccata",
            # a volte i cervelli scrivono direttamente i segni inglesi
            "sarcastic": "ironica", "laughs": "ride", "laughing": "ride", "whispers": "sussurra",
            "whispering": "sussurra", "sings": "canta", "singing": "canta", "excited": "entusiasta", "sad": "triste",
            "sighs": "sospira", "surprised": "sorpresa", "mischievously": "maliziosa", "annoyed": "seccata"}
NORMALE = {"normale", "seria", "neutra", "serio", "neutro", "calma", "normal", "neutral", "serious", "calm"}
# un sospiro o una risata riguardano la frase in cui stanno; gli altri valgono fino al segno dopo
MOMENTANEI = {"ride", "sospira", "sorpresa"}
_PAROLE = sorted(set(TONI) | set(SINONIMI) | NORMALE, key=len, reverse=True)
SEGNO = re.compile(r"\[\s*(" + "|".join(_PAROLE) + r")\s*\]", re.I)
_FINE_FRASE = re.compile(r"[.!?…](?:\s|$)")


def tono_di(parola: str) -> str:
    """Il tono di un segno ("" = la voce di sempre)."""
    p = (parola or "").strip().lower()
    p = SINONIMI.get(p, p)
    return p if p in TONI else ""


def ha_toni(testo: str) -> bool:
    return bool(SEGNO.search(testo or ""))


def togli(testo: str) -> str:
    """Il testo senza i segni (per la voce di sempre, i messaggi, i sottotitoli)."""
    if not testo or "[" not in testo:
        return testo or ""
    return _spazi(SEGNO.sub(" ", testo))


def per_chat(testo: str) -> str:
    """Come si legge in chat: i segni spariscono, al posto di [canta] una nota."""
    if not testo or "[" not in testo:
        return testo or ""
    return _spazi(SEGNO.sub(lambda m: " 🎵 " if tono_di(m.group(1)) == "canta" else " ", testo))


def _spazi(testo: str) -> str:
    testo = re.sub(r"[ \t]{2,}", " ", testo)
    testo = re.sub(r" +([,.;:!?…])", r"\1", testo)
    return re.sub(r"(^|\n) +", r"\1", testo).strip()


def segmenti(testo: str) -> list[tuple[str, str]]:
    """[(tono, pezzo)]: il testo diviso dove cambia tono. I pezzi senza tono hanno ""."""
    parti: list[tuple[str, str]] = []
    tono, prima, inizio = "", "", 0
    for m in SEGNO.finditer(testo or ""):
        _aggiungi(parti, tono, prima, testo[inizio:m.start()])
        nuovo = tono_di(m.group(1))
        if nuovo not in MOMENTANEI:
            prima = nuovo  # il tono a cui si torna dopo una risata o un sospiro
        tono, inizio = nuovo, m.end()
    _aggiungi(parti, tono, prima, (testo or "")[inizio:])
    unite: list[tuple[str, str]] = []
    for t, p in parti:
        if unite and unite[-1][0] == t:
            unite[-1] = (t, f"{unite[-1][1]} {p}")
        else:
            unite.append((t, p))
    return unite


def _aggiungi(parti: list, tono: str, prima: str, pezzo: str):
    pezzo = (pezzo or "").strip()
    if not pezzo:
        return
    if tono in MOMENTANEI:
        fine = _FINE_FRASE.search(pezzo)
        if fine and pezzo[fine.end():].strip():
            parti.append((tono, pezzo[:fine.end()].strip()))
            parti.append((prima, pezzo[fine.end():].strip()))
            return
    parti.append((tono, pezzo))


def per_eleven(parti: list[tuple[str, str]]) -> str:
    """Il testo per i modelli espressivi di ElevenLabs: ogni pezzo con il suo segno inglese davanti."""
    return " ".join(f"[{TONI[t][0]}] {p}" if t in TONI else p for t, p in parti).strip()


def stile_google(tono: str, lingua: str = "it") -> str:
    """Come chiedere alla voce di Google di dire una frase con quel tono."""
    lingua_detta = "in italiano" if not lingua or lingua == "it" else "nella lingua del testo"
    if tono == "canta":
        return (f"Canta {lingua_detta} questi versi, con una melodia semplice e orecchiabile, con voce femminile "
                "intonata e dolce:")
    return f"Leggi {lingua_detta} con voce femminile {TONI[tono][1]}:"


# --- il tono scelto da ora in poi -------------------------------------------------------------------------------------
def tono_scelto() -> str:
    return tono_di(memoria.leggi("voce_tono", "") or "")


def imposta_tono(tono: str):
    memoria.imposta("voce_tono", tono_di(tono))


def con_predefinito(testo: str) -> str:
    """La risposta da dire: con il tono scelto davanti, se c'è e la risposta non comincia già con un segno."""
    tono = tono_scelto()
    if not tono or not testo or SEGNO.match(testo.lstrip()):
        return testo
    return f"[{tono}] {testo}"


def per_cervello() -> str:
    """La riga per il cervello quando c'è un tono scelto ("" se non c'è)."""
    tono = tono_scelto()
    if not tono:
        return ""
    if tono == "canta":
        return ("- TONO SCELTO: ti ha chiesto di rispondere cantando: risposte brevi in rima, come strofe tue, "
                "finché non ti dice di tornare normale.")
    return (f"- TONO SCELTO: ti ha chiesto di parlare {TONI[tono][1]}: rispondi sempre così (anche nelle parole), "
            "finché non ti dice di tornare normale.")


def senza_segni(valore):
    """Gli argomenti di uno strumento senza i segni (un messaggio, un'email o un file non devono contenerli)."""
    if isinstance(valore, str):
        return togli(valore) if "[" in valore else valore
    if isinstance(valore, dict):
        return {k: senza_segni(v) for k, v in valore.items()}
    if isinstance(valore, list):
        return [senza_segni(v) for v in valore]
    return valore
