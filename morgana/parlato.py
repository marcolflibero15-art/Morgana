"""Il testo riscritto come si DICE, prima di darlo alla voce.

La chat resta com'è («alle 13:40, 18°C, 30%»); a voce Morgana dice «alle 13 e 40, 18 gradi, 30 per cento». Una voce
che legge «tredici due punti quaranta» o «diciotto gradi C» sembra un robot anche quando il timbro è bello: queste
regole tolgono gli inciampi più comuni (orari, gradi, euro, percentuali, sigle, date, parentesi, elenchi).
Solo per l'italiano: le altre lingue (interprete) passano così come sono.
"""
import re

MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
        "novembre", "dicembre"]
UNITA = [  # dopo un numero
    (r"km/h", "chilometri orari"), (r"km", "chilometri"), (r"kg", "chili"), (r"cm", "centimetri"), (r"mm", "millimetri"),
    (r"ml", "millilitri"), (r"kWh", "chilowattora"), (r"kW", "chilowatt"), (r"GB", "giga"), (r"MB", "mega"),
    (r"TB", "tera"), (r"GHz", "gigahertz"), (r"MHz", "megahertz"), (r"fps", "fotogrammi al secondo"),
    (r"min", "minuti"), (r"sec", "secondi"), (r"h", "ore"), (r"m", "metri"), (r"g", "grammi"), (r"l", "litri"),
]
ABBREVIAZIONI = [
    (r"\b(ecc|etc)\.(?=\s*$)", "eccetera."),  # in fondo alla frase il punto resta
    (r"\bes\.\s", "per esempio "), (r"\bp\.\s?es\.\s", "per esempio "), (r"\becc\.?(?=\s|$|[,;)])", "eccetera"),
    (r"\betc\.?(?=\s|$|[,;)])", "eccetera"), (r"\bn\.\s?(?=\d)", "numero "), (r"\btel\.\s", "telefono "),
    (r"\bvs\.?\s", "contro "), (r"\bdott\.\s", "dottor "), (r"\bdott\.ssa\s", "dottoressa "), (r"\bsig\.\s", "signor "),
    (r"\bsig\.ra\s", "signora "), (r"\bca\.\s", "circa "), (r"\bpag\.\s", "pagina "),
]


def _ora(m: re.Match) -> str:
    h, mi = int(m.group(1)), int(m.group(2))
    return str(h) if mi == 0 else f"{h} e mezza" if mi == 30 else f"{h} e un quarto" if mi == 15 else f"{h} e {mi}"


def _euro(intero: str, decimali: str | None) -> str:
    intero = intero.replace(".", "").replace(" ", "")
    if decimali and int(decimali):
        cent = decimali.ljust(2, "0")[:2]
        return f"{intero} euro e {int(cent)}"
    return f"{intero} euro"


def a_voce(testo: str) -> str:
    t = testo or ""
    # date 16/11/2026 e 16/11 → 16 novembre 2026 (prima degli orari e delle frazioni)
    t = re.sub(r"\b([0-3]?\d)/([01]?\d)/((?:19|20)\d\d)\b",
               lambda m: f"{int(m.group(1))} {MESI[int(m.group(2)) - 1]} {m.group(3)}" if 1 <= int(m.group(2)) <= 12
               else m.group(0), t)
    # 16/11 senza anno solo se è chiaramente una data («il 16/11», «venerdì 20/11»): «1/2 cucchiaio» resta mezzo
    t = re.sub(r"\b(il|dal|al|del|entro il|fino al|giorno|luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|"
               r"sabato|domenica)\s+([0-3]?\d)/([01]?\d)\b(?!/)",
               lambda m: f"{m.group(1)} {int(m.group(2))} {MESI[int(m.group(3)) - 1]}" if 1 <= int(m.group(3)) <= 12
               and 1 <= int(m.group(2)) <= 31 else m.group(0), t, flags=re.I)
    # orari 13:40 → 13 e 40, 9:00 → 9 (anche 13.40 dopo «alle/ore/dalle/fino alle»)
    t = re.sub(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", lambda m: _ora(m), t)
    t = re.sub(r"\b(alle|ore|dalle|fino alle|verso le|entro le)\s+([01]?\d|2[0-3])\.([0-5]\d)\b",
               lambda m: f"{m.group(1)} {int(m.group(2))}" + (f" e {int(m.group(3))}" if int(m.group(3)) else ""), t)
    # gradi: -3°C → meno 3 gradi
    t = re.sub(r"(?<![\w.])-\s?(\d+(?:[.,]\d+)?)\s?°\s?(?:C(?!\w))?", r"meno \1 gradi", t)
    t = re.sub(r"(\d+(?:[.,]\d+)?)\s?°\s?C\b", r"\1 gradi", t)
    t = re.sub(r"(\d+(?:[.,]\d+)?)\s?°", r"\1 gradi", t)
    t = re.sub(r"\b1 gradi\b", "1 grado", t)
    # soldi: € 12,50 / 12,50 € / 1.200€ → 12 euro e 50 / 1200 euro; $ → dollari
    t = re.sub(r"€\s?(\d{1,3}(?:[.\s]\d{3})*|\d+)(?:,(\d{1,2}))?", lambda m: _euro(m.group(1), m.group(2)), t)
    t = re.sub(r"(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?\s?€", lambda m: _euro(m.group(1), m.group(2)), t)
    t = re.sub(r"\$\s?(\d[\d.,]*)", r"\1 dollari", t)
    t = re.sub(r"(\d[\d.,]*)\s?\$", r"\1 dollari", t)
    # percentuali e misure
    t = re.sub(r"(\d+(?:[.,]\d+)?)\s?%", r"\1 per cento", t)
    t = re.sub(r"(\d+)\s?[x×]\s?(\d+)", r"\1 per \2", t)
    for sigla, parola in UNITA:
        t = re.sub(rf"(\d)\s?{sigla}(?![\w'’])", rf"\1 {parola}", t)
    for abbr, parola in ABBREVIAZIONI:
        t = re.sub(abbr, parola, t, flags=re.I)
    # simboli che a voce suonano male
    t = re.sub(r"\s&\s", " e ", t)
    t = re.sub(r"\be/o\b", "o", t)
    t = re.sub(r"\s?(→|->|=>)\s?", ": ", t)
    t = re.sub(r"(^|\n)\s*[-•·]\s+", r"\1", t)  # elenchi
    t = re.sub(r"\s[-–—]\s", ", ", t)           # incisi con il trattino
    # parentesi: diventano una pausa (virgole); quelle con dentro solo un'URL o niente si tolgono
    t = re.sub(r"\s?\(\s*\)", "", t)
    t = re.sub(r"\s?\(([^()]{1,120})\)", r", \1,", t)
    t = re.sub(r"\[[^\]]{0,40}\]", "", t)
    t = re.sub(r",\s*([.,;:!?])", r"\1", t)     # «, .» → «.»
    t = re.sub(r"\s+([,.;:!?])", r"\1", t)
    t = re.sub(r"[ \t]+", " ", t)
    return t.strip()
