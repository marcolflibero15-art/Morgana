"""Il testo riscritto come si DICE, prima di darlo alla voce.

La chat resta com'è («alle 13:40, 18°C, 30%»); a voce Morgana dice «alle 13 e 40, 18 gradi, 30 per cento». Una voce
che legge «tredici due punti quaranta» o «diciotto gradi C» sembra un robot anche quando il timbro è bello.
Due passaggi:
- a_voce(): orari, date, gradi, soldi, misure, intervalli, risultati, elenchi. Resta leggibile: è anche nei sottotitoli.
- pronuncia(): un attimo prima di mandarlo alla voce, qualunque sia: numeri in parole, sigle lettera per lettera, numeri
  di telefono, indirizzi, e le parole insegnate dall'utente. Così ogni voce le dice allo stesso modo.
Solo per l'italiano: le altre lingue (interprete) passano così come sono.
Le stesse regole, per il telefono quando parla da solo, stanno in web/parlato.js: cambiandole qui vanno cambiate anche lì.
"""
import re

MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
        "novembre", "dicembre"]
_MESE = "(?:" + "|".join(MESI) + ")"
UNITA = [  # dopo un numero
    (r"[Kk][Mm]/h", "chilometri orari"), (r"[Kk][Mm]", "chilometri"), (r"[Kk][Gg]", "chili"), (r"cm", "centimetri"),
    (r"mm", "millimetri"), (r"(?:m²|m2|mq)", "metri quadrati"), (r"(?:m³|m3|mc)", "metri cubi"), (r"ml", "millilitri"),
    (r"k[Ww]h", "chilowattora"), (r"k[Ww]", "chilowatt"), (r"mAh", "milliampere ora"), (r"W", "watt"), (r"V", "volt"),
    (r"(?:Mbps|Mb/s|Mbit/s)", "megabit al secondo"), (r"(?:Gbps|Gb/s)", "gigabit al secondo"),
    (r"MB/s", "mega al secondo"), (r"GB/s", "giga al secondo"), (r"GB", "giga"), (r"MB", "mega"), (r"[Kk]B", "kilobyte"),
    (r"TB", "tera"), (r"GHz", "gigahertz"), (r"MHz", "megahertz"), (r"kHz", "chilohertz"), (r"Hz", "hertz"),
    (r"(?:fps|FPS)", "fotogrammi al secondo"), (r"kcal", "chilocalorie"), (r"ms", "millisecondi"), (r"min", "minuti"),
    (r"sec", "secondi"), (r"gg", "giorni"), (r"h", "ore"), (r"m", "metri"), (r"g", "grammi"), (r"l", "litri"),
    (r"s", "secondi"),
]
ABBREVIAZIONI = [
    (r"\b(ecc|etc)\.(?=\s*$)", "eccetera."),  # in fondo alla frase il punto resta
    (r"\bp\.\s?es\.\s", "per esempio "), (r"\bes\.\s", "per esempio "), (r"\becc\.?(?=\s|$|[,;)])", "eccetera"),
    (r"\betc\.?(?=\s|$|[,;)])", "eccetera"), (r"\b(?:n|nr|num)\.\s?(?=\d)", "numero "), (r"\bn[°º]\s?(?=\d)", "numero "),
    (r"\btel\.\s", "telefono "), (r"\bvs\.?\s", "contro "), (r"\bdott\.ssa\s", "dottoressa "), (r"\bdott\.\s", "dottor "),
    (r"\bdr\.\s", "dottor "), (r"\bsig\.ra\s", "signora "), (r"\bsig\.\s", "signor "), (r"\bprof\.ssa\s", "professoressa "),
    (r"\bprof\.\s", "professor "), (r"\bavv\.\s", "avvocato "), (r"\bing\.\s", "ingegner "), (r"\bca\.\s", "circa "),
    (r"\bpag\.\s", "pagina "), (r"\bart\.\s(?=\d)", "articolo "), (r"\bcap\.\s(?=\d)", "capitolo "),
    (r"\bfig\.\s(?=\d)", "figura "), (r"\bs\.p\.a\.?(?!\w)", "S.P.A."), (r"\bs\.r\.l\.?(?!\w)", "S.R.L."),
    (r"\ba\.\s?c\.(?!\w)", "avanti Cristo"), (r"\bd\.\s?c\.(?!\w)", "dopo Cristo"), (r"\bh\s?24\b", "24 ore su 24"),
    (r"\bmax\.?\s(?=\d)", "massimo "), (r"\bmin\.?\s(?=\d)", "minimo "), (r"\bc/o\s", "presso "),
]
# cosa si conta: «1 minuto» si dice «un minuto», «1 ora» «un'ora»; e «1 minuti» (uscito dalle misure) torna singolare
SINGOLARI = {
    "minuti": "minuto", "secondi": "secondo", "ore": "ora", "giorni": "giorno", "metri": "metro", "chili": "chilo",
    "chilometri": "chilometro", "centimetri": "centimetro", "millimetri": "millimetro", "grammi": "grammo",
    "litri": "litro", "gradi": "grado", "dollari": "dollaro", "settimane": "settimana", "mesi": "mese", "anni": "anno",
    "millisecondi": "millisecondo", "millilitri": "millilitro",
}
CONTABILI = set(SINGOLARI.values()) | set(
    "euro giga mega tera watt volt chilowatt chilowattora milione miliardo persona volta notifica cosa partita domanda "
    "chiamata foto canzone pagina riga parola lista email mail idea fetta tazza messaggio promemoria impegno appuntamento "
    "evento file video gol punto posto passo esempio compito libro film episodio capitolo cucchiaio cucchiaino bicchiere "
    "pezzo modello problema errore tentativo quarto terzo turno round articolo pacchetto ordine biglietto tavolo caffè "
    "aggiornamento programma documento amico amica".split())
FEMMINILI = set("ora settimana persona volta notifica cosa partita domanda chiamata foto canzone pagina riga parola lista "
                "email mail idea fetta tazza amica".split())
ORDINALI = ["", "primo", "secondo", "terzo", "quarto", "quinto", "sesto", "settimo", "ottavo", "nono", "decimo",
            "undicesimo", "dodicesimo", "tredicesimo", "quattordicesimo", "quindicesimo", "sedicesimo", "diciassettesimo",
            "diciottesimo", "diciannovesimo", "ventesimo", "ventunesimo", "ventiduesimo", "ventitreesimo"]
_ORDINATI = (r"(?:posto|giorno|piano|tempo|turno|set|anno|mese|capitolo|livello|classificato|round|gol|articolo|secolo|"
             r"premio|tentativo|incontro|episodio|passo|punto)")
_RE = (r"(?:Enrico|Luigi|Carlo|Francesco|Giovanni|Paolo|Pio|Benedetto|Leone|Elisabetta|Emanuele|Umberto|Federico|Filippo|"
       r"Ferdinando|Guglielmo|Giorgio|Riccardo|Edoardo|Gregorio|Innocenzo|Clemente|Sisto|Alessandro|Napoleone|Caterina|"
       r"Giacomo|Nicola|Pietro|Cosimo|Amedeo|Alfonso|Ludovico|Martino|Urbano|Giulio|Bonifacio)")
_VERSIONI = (r"(?:versione|versioni|version|release|aggiornamento|APK|app|Python|iOS|Android|Windows|Gemini|GPT|Bluetooth|USB|"
             r"DirectX|HDMI|driver|patch|v\.?)")
_CONTESTO_GARA = re.compile(r"\b(partit|gol|vint|vinc|pers[oi]\b|pareggi|batt|sconfi|risultat|set\b|finit|vittori|punteggio|"
                            r"campionat|serie a|girone|rigori|derby|squadr|segnat)", re.I)
_CONTATI = (r"(?:minut|second|ore\b|ora\b|giorn|settiman|mes[ei]|ann[io]|volt[ae]|person|eur|metr|chil|gramm|litr|gigab|giga|"
            r"mega|punt|pezz|cucchia|bicchier|fett|tazz|fotogramm|per cento|centimetr|millimetr|km|kg|cm|mm|%|€|min|h\b|"
            r"pagin|rig|parol|fras|episod|paragraf|ripetizion|seri[ei] da)")


def _ora(h: int, mi: int) -> str:
    return str(h) if mi == 0 else f"{h} e mezza" if mi == 30 else f"{h} e un quarto" if mi == 15 else f"{h} e {mi}"


def _romano(testo: str) -> int:
    """Il valore di un numero romano scritto bene (0 se non lo è)."""
    if not re.fullmatch(r"(?:X{0,3})(?:IX|IV|V?I{0,3})", testo):
        return 0
    valori, n = {"I": 1, "V": 5, "X": 10}, 0
    for a, b in zip(testo, testo[1:] + " "):
        n += -valori[a] if valori.get(b, 0) > valori[a] else valori[a]
    return n


def _euro(intero: str, decimali: str | None) -> str:
    intero = re.sub(r"[.\s]", "", intero)
    nome = "un euro" if intero == "1" else f"{intero} euro"
    if decimali and int(decimali):
        cent = int(decimali.ljust(2, "0")[:2])
        return f"{cent} centesimi" if intero == "0" else f"{nome} e {cent}"
    return nome


def _corto(m: re.Match) -> str:
    """Un numero con troppi decimali: due bastano (di più se comincia con degli zeri: 0,0012)."""
    intero, dec = m.group(1), m.group(2)
    if len(dec) <= 2:
        return f"{intero},{dec}"
    zeri = len(dec) - len(dec.lstrip("0"))
    tieni = max(2, zeri + 2) if intero == "0" else 2
    v = f"{float(f'{intero}.{dec}'):.{tieni}f}".rstrip("0").rstrip(".")
    return v.replace(".", ",")


def _intervallo(testo: str):
    gara = bool(_CONTESTO_GARA.search(testo))

    def dici(m: re.Match) -> str:
        prima, a, b, dopo = m.group(1) or "", m.group(2), m.group(3), m.string[m.end():m.end() + 24].lstrip()
        x, y = int(a), int(b)
        if re.match(_CONTATI, dopo, re.I) and y > x:
            return f"{prima}{a} o {b}" if not prima.lower().startswith(("da ", "tra ", "fra ")) else (
                f"{prima}{a} {'a' if prima.lower().startswith('da') else 'e'} {b}")
        if len(a) == 4 and 1000 <= x <= 2100 and len(b) in (2, 4):  # anni e stagioni: 2025-26, 1890-1945
            return f"{prima}{a} {b}"
        if prima.lower().startswith("da "):
            return f"{prima}{a} a {b}"
        if prima.lower().startswith(("tra ", "fra ")):
            return f"{prima}{a} e {b}"
        if y <= x or gara:
            return f"{prima}{a} a {b}"
        return f"{prima}da {a} a {b}"
    return dici


# sviste d'italiano che i modelli fanno spesso: si correggono anche nella chat (un accento sbagliato si sente a voce)
_SVISTE = [(re.compile(a), b) for a, b in [
    (r"\b([Qq])ual['’]è\b", r"\1ual è"), (r"\b([Uu])n['’](?=(?:altro|amico|uomo|esempio|errore|attimo|evento|impegno|orario|avviso|"
                                         r"aggiornamento|appuntamento|account|elenco|ordine)\b)", r"\1n "),
    # date con i trattini o gli spazi «speciali» che scrivono i modelli: 15‑01‑2027, 15 01 2027 → 15/01/2027
    (r"(?<![\d.,/-])\b([0-3]\d)[\u2010\u2011\u2212\u00a0\u2009\u202f\u2007 ](0[1-9]|1[0-2])[\u2010\u2011\u2212\u00a0\u2009\u202f\u2007 ]((?:19|20)\d\d)\b", r"\1/\2/\3"),
    (r"\b(il|dal|al|del|entro|scade|scadono|giorno)\s([0-3]?\d)[\u2010\u2011\u2212\u00a0\u2009\u202f\u2007 -](0[1-9])\b(?![\d/:-]|\.\d)", r"\1 \2/\3"),
    (r"\b([Uu]n) pò\b", r"\1 po'"), (r"\b([Pp]er|[Pp]oi|[Aa]ffin|[Bb]en|[Ff]in|[Ss]ic|[Gg]iac)chè\b", r"\1ché"), (r"\b([Nn])è(?=\s)", r"\1é"),
    (r"(?<![\w'’])E['’](?=\s)", "È"), (r"\b([Pp])iu['’](?!\w)", r"\1iù"), (r"\b([Cc])['’]é\b", r"\1'è"),
    (r"\b([Ss])ò\b", r"\1o"), (r"\b([Ss])tà\b", r"\1ta"), (r"\b([Ff])à\b", r"\1a"), (r"\b([Dd])accordo\b", r"\1'accordo"),
    (r"\b([Pp])ropio\b", r"\1roprio"), (r"\b([Aa])vvolte\b(?=\s+(?:capita|succede|è))", r"\1 volte"),
    (r"\b([01]?\d|2[0-3])\s:\s?([0-5]\d)\b", r"\1:\2"), (r"\bÈ le (?=\d)", "Sono le "), (r"\bè le (?=\d+(?:\s+e\b|\s+in punto|[.,]))", "sono le "),
    (r"\b([Ll])['’]ombrello è d['’]obbligo\b", r"porta l'ombrello"),
    (r"\bSono le 1\b(?=\s+e\s+\d|[.,]|\s+di\s)", "È l'una"), (r"\bsono le 1\b(?=\s+e\s+\d|[.,]|\s+di\s)", "è l'una"),
    (r"\b([Aa])lle 1\b(?=\s+e\s+\d|[.,](?!\d)|\s+di\s)", r"\1ll'una"), (r"\b([Pp])rima che parti\b", r"\1rima che tu parta"),
    (r"\b([Pp])rima che esci\b", r"\1rima che tu esca"), (r"\b([Pp])rima che vai\b", r"\1rima che tu vada"),
    (r"\b([Nn])on (?:ce ne|non ce n['’]|ce) è bisogno\b", r"\1on ce n'è bisogno"), (r"\b([Nn])on non\b", r"\1on"),
    (r"\b(che|del|per|con|una|nel|sono|della|alla|anche|come) \1\b(?=\s+[a-zà-ù])", r"\1"),
]]


def italiano(testo: str) -> str:
    """Le sviste più comuni corrette (non nel codice)."""
    if not testo or "```" in testo:
        return testo
    for regola, giusto in _SVISTE:
        testo = regola.sub(giusto, testo)
    return testo


def ora_a_parole(ora: int, minuti: int, con_verbo: bool = False) -> str:
    """«le 9 e un quarto», «l'una e 47», «mezzanotte in punto»; con il verbo: «Sono le 9», «È l'una»."""
    nome = "mezzanotte" if ora == 0 else "l'una" if ora == 1 else "mezzogiorno" if ora == 12 else f"le {ora}"
    resto = " in punto" if minuti == 0 else " e mezza" if minuti == 30 else " e un quarto" if minuti == 15 else f" e {minuti}"
    return (("Sono " if nome.startswith("le ") else "È ") if con_verbo else "") + nome + resto


def a_voce(testo: str) -> str:
    t = testo or ""
    t = re.sub("[\u2010\u2011\u2212]", "-", t)          # i trattini «speciali» che scrivono i modelli
    t = re.sub("[\u00a0\u2009\u202f\u2007]", " ", t)    # e gli spazi
    t = re.sub(r"(?<![\d.,/-])\b([0-3]\d) (0[1-9]|1[0-2]) ((?:19|20)\d\d)\b", r"\1/\2/\3", t)
    t = re.sub(r"\b(il|dal|al|del|entro|scade|scadono|giorno)\s([0-3]?\d)[ -](0[1-9])\b(?![\d/:-]|\.\d)", r"\1 \2/\3", t, flags=re.I)
    # date 16/11/2026, 2026-11-16 e 16/11 → 16 novembre 2026 (prima degli orari e delle frazioni)
    t = re.sub(r"\b((?:19|20)\d\d)-([01]\d)-([0-3]\d)\b", lambda m: f"{int(m.group(3))} {MESI[int(m.group(2)) - 1]} {m.group(1)}"
               if 1 <= int(m.group(2)) <= 12 else m.group(0), t)
    t = re.sub(r"\b([0-3]?\d)([/-])([01]?\d)\2((?:19|20)\d\d)\b",
               lambda m: f"{int(m.group(1))} {MESI[int(m.group(3)) - 1]} {m.group(4)}" if 1 <= int(m.group(3)) <= 12
               else m.group(0), t)
    # 16/11 senza anno solo se è chiaramente una data («il 16/11», «venerdì 20/11»): «1/2 cucchiaio» resta mezzo
    t = re.sub(r"\b(il|dal|al|del|entro il|entro|scade|scadono|fino al|giorno|luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|"
               r"sabato|domenica)\s+([0-3]?\d)/([01]?\d)\b(?!/)",
               lambda m: f"{m.group(1)} {int(m.group(2))} {MESI[int(m.group(3)) - 1]}" if 1 <= int(m.group(3)) <= 12
               and 1 <= int(m.group(2)) <= 31 else m.group(0), t, flags=re.I)
    # il primo del mese («1 gennaio», «l'1/1», «1° maggio»), e «il 8 dicembre» → «l'8 dicembre»
    t = re.sub(rf"\b(dall|all|dell|nell|sull|l)['’]\s?1\s?[°º]?\s+(?={_MESE}\b)", lambda m: {
        "l": "il", "dall": "dal", "all": "al", "dell": "del", "nell": "nel", "sull": "sul"}[m.group(1).lower()] + " primo ",
        t, flags=re.I)
    t = re.sub(rf"(?<![\d/.,:])\b1\s?[°º]?\s+(?={_MESE}\b)", "primo ", t, flags=re.I)
    t = re.sub(rf"\b(il|dal|al|del)\s+(8|11)\s+(?={_MESE}\b)", lambda m: {
        "il": "l'", "dal": "dall'", "al": "all'", "del": "dell'"}[m.group(1).lower()] + m.group(2) + " ", t, flags=re.I)
    # intervalli di orari: 9:00-18:00 → dalle 9 alle 18
    t = re.sub(r"(\bdalle\s+|\bore\s+)?\b([01]?\d|2[0-3]):([0-5]\d)\s?[-–—]\s?([01]?\d|2[0-3]):([0-5]\d)\b",
               lambda m: f"dalle {m.group(2)}:{m.group(3)} alle {m.group(4)}:{m.group(5)}", t, flags=re.I)
    # orari 13:40 → 13 e 40, 9:00 → 9 (anche 13.40 dopo «alle/ore/dalle/fino alle»; i secondi non si dicono)
    t = re.sub(r"\b([01]?\d|2[0-3]):([0-5]\d)(?::[0-5]\d)?\b", lambda m: _ora(int(m.group(1)), int(m.group(2))), t)
    t = re.sub(r"\b(alle|ore|dalle|fino alle|verso le|entro le)\s+([01]?\d|2[0-3])\.([0-5]\d)\b(?![.,]?\d)",
               lambda m: f"{m.group(1)} {_ora(int(m.group(2)), int(m.group(3)))}", t, flags=re.I)
    # l'una e mezzanotte: «sono le 1 e 47» → «è l'una e 47», «alle 0 e 20» → «a mezzanotte e 20»
    una = r"(?=\s+e\s+(?:\d|mezz|un\s)|\s*[.,;:!?)]?(?:\s|$))(?![.,:]?\d)(?!\s+\d)"
    for ore, nome in (("1", "l'una"), ("0?0", "mezzanotte")):
        art = "ll'una" if ore == "1" else " mezzanotte"
        t = re.sub(rf"\b(S|s)ono\s+le\s+{ore}\b{una}", lambda m, n=nome: ("È " if m.group(1) == "S" else "è ") + n, t)
        t = re.sub(rf"\b(a|da|de)lle\s+{ore}\b{una}", lambda m, a=art: ("di" if m.group(1) == "de" and a[0] == " "
                                                                        else m.group(1)) + a, t)
        t = re.sub(rf"\b(A|Da|De)lle\s+{ore}\b{una}", lambda m, a=art: ("Di" if m.group(1) == "De" and a[0] == " "
                                                                        else m.group(1)) + a, t)
        t = re.sub(rf"\b(verso|entro|per|fino|prima|dopo|circa|quasi|tra|fra)\s+le\s+{ore}\b{una}",
                   lambda m, n=nome: f"{m.group(1)} {n}", t, flags=re.I)
        t = re.sub(rf"\ble\s+{ore}\b(?=\s+e\s+(?:\d|mezz|un\s))", nome, t)
        t = re.sub(rf"\bLe\s+{ore}\b(?=\s+e\s+(?:\d|mezz|un\s))", nome[0].upper() + nome[1:], t)
    # durate: 1h30, 2h 05m → un'ora e 30 minuti
    t = re.sub(r"\b(\d{1,2})\s?h\s?(\d{1,2})\s?(?:m|min)?\b", lambda m: f"{int(m.group(1))} ore e {int(m.group(2))} minuti", t)
    # ordinali: 2ª volta, 3º, 1° posto (ma 18° resta una temperatura)
    t = re.sub(r"\b([1-9]|1\d|2[0-3])\s?ª", lambda m: ORDINALI[int(m.group(1))][:-1] + "a", t)
    t = re.sub(rf"\b([1-9]|1\d|2[0-3])\s?(?:º|°(?=\s+{_ORDINATI}\b))(?!\s?C\b)", lambda m: ORDINALI[int(m.group(1))], t)
    # numeri romani: XX secolo, Enrico VIII, II guerra mondiale, Final Fantasy VII
    t = re.sub(r"\b([XVI]{1,5})\s+(secolo|sec\.)", lambda m: f"{ORDINALI[_romano(m.group(1))]} secolo"
               if 0 < _romano(m.group(1)) < len(ORDINALI) else m.group(0), t)
    def regnante(m: re.Match) -> str:
        n = _romano(m.group(2))
        if not 0 < n < len(ORDINALI):
            return m.group(0)
        return f"{m.group(1)} {ORDINALI[n][:-1] + 'a' if m.group(1) in ('Elisabetta', 'Caterina') else ORDINALI[n]}"
    t = re.sub(rf"\b({_RE}|[Ss]ecolo|[Cc]apitolo|[Aa]tto|[Pp]apa)\s+([XVI]{{1,5}})(?![\w'’])", regnante, t)
    t = re.sub(r"\b(I{1,3}|IV)\s+(?=([Gg]uerr|[Rr]epubblic|[Pp]arte\b|[Ee]dizione|[Cc]lasse\b|[Ff]ase\b))",
               lambda m: ORDINALI[_romano(m.group(1))][:-1] + "a ", t)
    t = re.sub(r"\b(?:II|III|IV|VII|VIII|IX|XI|XII|XIII|XIV|XV|XVI|XVII|XVIII|XIX|XX|XXI)\b(?!['’])",
               lambda m: str(_romano(m.group(0))), t)
    # gradi: -3°C → meno 3 gradi, 12-18° → da 12 a 18 gradi
    t = re.sub(r"\b(tra\s+|fra\s+|dai?\s+)?(?<![\w.,/-])(-?\d+)\s?°?\s?[/–-]\s?(-?\d+)\s?°\s?(?:C(?!\w))?",
               lambda m: (f"{m.group(1)}{m.group(2)} e {m.group(3)} gradi" if (m.group(1) or "").lower().startswith(("tra", "fra"))
                          else f"{m.group(1) or 'da '}{m.group(2)} a {m.group(3)} gradi").replace(" -", " meno "), t, flags=re.I)
    t = re.sub(r"(?<![\w.])-\s?(\d+(?:[.,]\d+)?)\s?°\s?(?:C(?!\w))?", r"meno \1 gradi", t)
    t = re.sub(r"(\d+(?:[.,]\d+)?)\s?°\s?C\b", r"\1 gradi", t)
    t = re.sub(r"(\d+(?:[.,]\d+)?)\s?°\s?F\b", r"\1 gradi Fahrenheit", t)
    t = re.sub(r"(\d+(?:[.,]\d+)?)\s?°", r"\1 gradi", t)
    # intervalli e risultati: 2-3 minuti → 2 o 3 minuti, 3-0 → 3 a 0, pagine 10-20 → da 10 a 20
    t = re.sub(r"(\b(?:da|tra|fra)\s+)?(?<![\w.,/:+-])(0|[1-9]\d{0,3})\s?[-–]\s?(0|[1-9]\d{0,3})(?![\w/]|[.,:-]\d|-)",
               _intervallo(t), t, flags=re.I)
    # soldi: € 12,50 / 12,50 € / 1.200€ → 12 euro e 50 / 1200 euro; $ → dollari
    t = re.sub(r"€\s?/\s?", "€ ", t)
    t = re.sub(r"€\s?(\d{1,3}(?:[.\s]\d{3})+|\d+)(?:,(\d{1,2}))?(?!\d)", lambda m: _euro(m.group(1), m.group(2)), t)
    t = re.sub(r"(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?\s?€", lambda m: _euro(m.group(1), m.group(2)), t)
    t = re.sub(r"\b(milion[ei]|miliard[oi])\s?€", r"\1 di euro", t).replace("€", " euro")
    t = re.sub(r"\b(euro(?: e \d+)?|centesimi)\s+(mese|anno|giorno|ora|kWh|kg|litro)\b(?=\s*(?:[.,;:!?)]|$))",
               lambda m: m.group(1) + " " + {
        "mese": "al mese", "anno": "all'anno", "giorno": "al giorno", "ora": "all'ora", "kWh": "al chilowattora", "kg": "al chilo",
        "litro": "al litro"}[m.group(2)], t)
    t = re.sub(r"\$\s?(\d(?:[\d.,]*\d)?)", r"\1 dollari", t)
    t = re.sub(r"(\d(?:[\d.,]*\d)?)\s?\$", r"\1 dollari", t)
    # versioni (1.36 → 1 punto 36), poi i decimali: con la virgola e non più di due
    t = re.sub(rf"\b({_VERSIONI})\s?(\d+)\.(\d+)(?:\.(\d+))?\b(?!\.\d)", lambda m: ("versione" if re.fullmatch(r"v\.?", m.group(1), re.I)
               else m.group(1)) + " " + " punto ".join(x for x in m.groups()[1:] if x), t, flags=re.I)
    t = re.sub(r"(?<![\d.,])(\d+),(\d+)(?![.,]?\d)", _corto, t)
    t = re.sub(r"(?<![\w.,-])(0|\d+)\.(\d{1,2}|\d{4,}|(?<=\b0\.)\d{3})(?![.,]?\d|\w)", _corto, t)
    # percentuali e misure
    t = re.sub(r"(?<![\w.,-])-\s?(\d+(?:,\d+)?)\s?(?=%)", r"meno \1", t)
    t = re.sub(r"(?<![\w.,])\+\s?(?=\d+(?:,\d+)?(?!\d))(?!\d{2}\s?\d{6})", "più ", t)
    t = re.sub(r"(\d+(?:[.,]\d+)?)\s?%", r"\1 per cento", t)
    t = re.sub(r"(\d+)\s?[x×]\s?(\d+)", r"\1 per \2", t)
    for sigla, parola in UNITA:
        t = re.sub(rf"(\d)\s?{sigla}(?![\w'’/²³])", rf"\1 {parola}", t)
    for abbr, parola in ABBREVIAZIONI:
        t = re.sub(abbr, parola, t, flags=re.I)
    # frazioni e «su»: 1/2 → mezzo, 9/10 → 9 su 10, 24/7
    t = re.sub(r"(?<![\w/.,])24/7(?![\w/])", "24 ore su 24", t)
    t = re.sub(r"(?<![\w/.,])(1/2|1/3|2/3|1/4|3/4)(?![\w/]|[.,]\d)", lambda m: {
        "1/2": "mezzo", "1/3": "un terzo", "2/3": "due terzi", "1/4": "un quarto", "3/4": "tre quarti"}[m.group(1)], t)
    t = re.sub(r"(?<![\w/.,])(\d{1,4})/(\d{1,4})(?![\w/]|[.,]\d)", r"\1 su \2", t)
    # una cosa sola: 1 minuto → un minuto, 1 ora → un'ora
    def uno(m: re.Match) -> str:
        nome = SINGOLARI.get(m.group(1), m.group(1))
        if nome not in CONTABILI:
            return m.group(0)
        if nome in FEMMINILI:
            return f"un'{nome}" if nome[0] in "aeiou" else f"una {nome}"
        return f"un {nome}"
    t = re.sub(r"(?<![\d.,:/+-])\b1 ([a-zè]+)(?!\w)(?!\s\d)", uno, t)
    # simboli che a voce suonano male
    t = re.sub(r"\s&\s", " e ", t)
    t = re.sub(r"\be/o\b", "o", t)
    t = re.sub(r"\b([a-zà-ù]{3,})/([a-zà-ù]{3,})\b(?!/)", r"\1 o \2", t)
    t = re.sub(r"[~≈]\s?(?=\d)", "circa ", t)
    t = re.sub(r"(?<=\d)\s\+\s(?=\d)", " più ", t)
    t = re.sub(r"(?<=\w)\s=\s(?=\w)", " uguale ", t)
    t = re.sub(r"\s?(→|->|=>)\s?", ": ", t)
    t = re.sub(r"(^|\n)\s*[-•·]\s+", r"\1", t)  # elenchi
    if len(re.findall(r"(?:^|\n)\s*\d{1,2}[.)]\s+\S", t)) > 1:  # e passaggi numerati: «1. Apri» → «Primo: apri.»
        t = re.sub(r"(^|\n)\s*(\d{1,2})[.)]\s+([^\n]*)", lambda m: m.group(1) + (
            ORDINALI[int(m.group(2))].capitalize() if 0 < int(m.group(2)) < 24 else m.group(2)) + ": " + m.group(3)
            + ("" if re.search(r"[.!?:;,…]\s*$", m.group(3)) else "."), t)
    # le righe senza punteggiatura in fondo si dicevano tutte attaccate: corte (un elenco) con la virgola, le altre col punto
    t = re.sub(r"([^\n]*[^\s.!?:;,…])[ \t]*\n+(?=\s*\S)", lambda m: m.group(1) + (", " if len(m.group(1)) < 45 else ". "), t)
    t = re.sub(r"\s[-–—]\s", ", ", t)           # incisi con il trattino
    # parentesi: diventano una pausa (virgole); quelle con dentro solo un'URL o niente si tolgono
    t = re.sub(r"\s?\(\s*\)", "", t)
    t = re.sub(r"\s?\(([^()]{1,120})\)", r", \1,", t)
    t = re.sub(r"\[[^\]]{0,40}\]", "", t)
    t = re.sub(r"([!?])[!?]+", r"\1", t)
    t = re.sub(r",\s*([.,;:!?])", r"\1", t)     # «, .» → «.»
    t = re.sub(r"\s+([,.;:!?])", r"\1", t)
    t = re.sub(r"[ \t]+", " ", t)
    return t.strip()


# --- Un attimo prima della voce: numeri in parole, sigle, telefoni, indirizzi ---------------------------------------------
_CIFRE = ["zero", "uno", "due", "tre", "quattro", "cinque", "sei", "sette", "otto", "nove", "dieci", "undici", "dodici",
          "tredici", "quattordici", "quindici", "sedici", "diciassette", "diciotto", "diciannove"]
_DECINE = ["", "", "venti", "trenta", "quaranta", "cinquanta", "sessanta", "settanta", "ottanta", "novanta"]


def _sotto_mille(n: int) -> str:
    if n < 20:
        return _CIFRE[n] if n else ""
    if n < 100:
        d, u = _DECINE[n // 10], n % 10
        return (d[:-1] if u in (1, 8) else d) + (_CIFRE[u] if u else "")
    c = "cento" if n < 200 else _CIFRE[n // 100] + "cento"
    resto = _sotto_mille(n % 100)
    return (c[:-1] if resto.startswith("ott") else c) + resto


def in_parole(n: int) -> str:
    """Un numero intero in lettere: 2026 → duemilaventisei."""
    if n == 0:
        return "zero"
    if n >= 10 ** 12:
        return " ".join(_CIFRE[int(c)] for c in str(n))
    pezzi = []
    for grande, uno, molti in ((10 ** 9, "un miliardo", "miliardi"), (10 ** 6, "un milione", "milioni")):
        if n >= grande:
            k = n // grande
            pezzi.append(uno if k == 1 else f"{_sotto_mille(k)} {molti}")
            n %= grande
    if n:
        m = n // 1000
        coda = ("" if not m else "mille" if m == 1 else _sotto_mille(m) + "mila") + _sotto_mille(n % 1000)
        if n > 20 and coda.endswith("tre"):
            coda = coda[:-1] + "é"
        pezzi.append(coda)
    return " ".join(pezzi)


LETTERE = {"A": "a", "B": "bi", "C": "ci", "D": "di", "E": "e", "F": "effe", "G": "gi", "H": "acca", "I": "i", "J": "gei",
           "K": "cappa", "L": "elle", "M": "emme", "N": "enne", "O": "o", "P": "pi", "Q": "cu", "R": "erre", "S": "esse",
           "T": "ti", "U": "u", "V": "vu", "W": "vu doppia", "X": "ics", "Y": "ipsilon", "Z": "zeta"}
# le sigle che non si dicono né lettera per lettera né come sono scritte
DETTE = {"AI": "intelligenza artificiale", "IA": "intelligenza artificiale", "TV": "tivù", "OK": "okay", "USA": "Stati Uniti",
         "UE": "Unione Europea", "DJ": "digèi", "ID": "ai di", "IP": "ai pi", "IT": "ai ti", "UK": "iu chei", "VS": "contro",
         "BMW": "bi emme vu", "WC": "vu ci", "WWW": "vu vu vu", "FAQ": "fàc", "JSON": "gèison", "JPEG": "gèi peg",
         "JPG": "gèi peg", "PNG": "pi enne gi", "README": "rìd mi", "HUD": "ad", "CEO": "si i o", "LOL": "lol", "SPA": "esse pi a",
         "WIFI": "uaifai", "KO": "cappa o", "OLED": "oled", "GIF": "gif", "USB-C": "u esse bi ci"}
# sigle che si leggono come parole anche se non sembrerebbe, e parole intere scritte in maiuscolo per farle notare
PAROLE_MAIUSCOLE = set("ISTAT INPS INAIL COVID CISL CONI ANSA ENEL ISEE SPID UNESCO UNICEF INTERPOL NASDAQ LINUX "
                       "NO SI SÌ VI DI DA IL LA LE LO IN SU IO TU UN MA SE CI NE AL TI MI E O A È NON PER CON CHE UNA GLI DEL PIÙ "
                       "ORA OGGI MAI POI QUI THE AND OF MY FOR YOU NEW BIG ALL RED OLD ONE ON UP PRO MAX PLUS MINI ULTRA".split())
_PARLABILE = re.compile(r"(?:[^AEIOUÀÈÉÌÒÙ]?[AEIOUÀÈÉÌÒÙ])+[^AEIOUÀÈÉÌÒÙ]?")
_VOCALE = re.compile("[AEIOUÀÈÉÌÒÙ]")


def _lettere(sigla: str) -> str:
    return " ".join(LETTERE.get(c, c) for c in sigla)


def _sigla(s: str, prima: str = "", in_fila: bool = False) -> str:
    """Come si dice una parola tutta maiuscola (o con numeri dentro: MP3, 4K, F14)."""
    if s in ("AI", "IA") and re.search(r"\b(le|delle|alle|dalle|nelle|sulle|altre|molte|tante|queste|varie|più)\s+$", prima, re.I):
        return "intelligenze artificiali"
    if s in DETTE and not (in_fila and s in ("IT", "ID", "SPA")):
        return DETTE[s]
    if any(c.isdigit() for c in s):
        return " ".join(_sigla(p) if p.isalpha() and len(p) > 1 else _lettere(p) if p.isalpha() else p
                        for p in re.findall(r"\d+|[^\W\d_]+", s))
    if s in PAROLE_MAIUSCOLE:
        return s.lower()
    if len(s) == 2 or not _VOCALE.search(s):
        return _lettere(s)
    if len(s) >= 5:
        return s.capitalize()  # un nome o una parola gridata: MARIO → Mario
    if _PARLABILE.fullmatch(s):
        return s.lower()      # RAM, SUV, CAP, NATO
    return _lettere(s)        # RSI, CPU, USB, ATM


def _sigle(t: str) -> str:
    maiuscola = r"[A-ZÀÈÉÌÒÙ]"
    gridato = bool(re.search(rf"\b{maiuscola}{{5,}}\s+{maiuscola}{{2,}}|\b{maiuscola}{{2,}}\s+{maiuscola}{{5,}}", t))
    t = re.sub(r"\b((?:[A-Z]\.){2,})(?!\w)", lambda m: _lettere(m.group(1).replace(".", "")), t)  # S.P.A., U.S.
    t = re.sub(r"\bWi-?Fi\b", "uaifai", t)
    t = re.sub(r"\bUSB-C\b", DETTE["USB-C"], t)
    return re.sub(rf"(?<!\w)(?:{maiuscola}{{2,}}\d*|{maiuscola}{{1,4}}-?\d{{1,4}}{maiuscola}{{0,2}}|\d{{1,4}}{maiuscola}{{1,3}})(?!\w)",
                  lambda m: _sigla(m.group(0).replace("-", ""), m.string[:m.start()], gridato), t)


def _cifra_per_cifra(testo: str) -> str:
    return " ".join(_CIFRE[int(c)] for c in testo if c.isdigit())


def _telefono(m: re.Match) -> str:
    """333 1234567 → tre tre tre, uno due tre, quattro cinque sei sette: a gruppi, così si fa in tempo a scriverlo."""
    prefisso = "più trentanove, " if m.group(1) else ""
    primo, resto = m.group(2), re.sub(r"\D", "", m.group(3))
    gruppi, i = [primo], 0
    while i < len(resto):
        passo = 3 if len(resto) - i not in (2, 4) else (4 if len(resto) - i == 4 else 2)
        gruppi.append(resto[i:i + passo])
        i += passo
    return prefisso + ", ".join(_cifra_per_cifra(g) for g in gruppi)


def _numero(m: re.Match) -> str:
    s = m.group(0)
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?", s):
        s = s.replace(".", "")
    intero, _, dec = s.partition(",")
    dopo = m.string[m.end():m.end() + 14]
    if not dec:
        if len(intero) > 1 and intero[0] == "0":
            return _cifra_per_cifra(intero)  # 007
        n = int(intero)
        parole = in_parole(n)
        return parole + " di" if n >= 10 ** 6 and n % 10 ** 6 == 0 and re.match(r"\s+(?!di\b|e\b|o\b)[a-zà-ù]", dopo) else parole
    zeri = len(dec) - len(dec.lstrip("0"))
    fine = " ".join(["zero"] * zeri + ([in_parole(int(dec))] if int(dec) else []))
    return f"{in_parole(int(intero))} virgola {fine}"


def _indirizzo(m: re.Match) -> str:
    """Un sito o un'email: esempio.it → esempio punto it."""
    fine = {"it": "it", "com": "com", "org": "org", "net": "net", "eu": "e u", "io": "ai o", "tv": "ti vu"}
    s = m.group(0).replace("www.", "")
    corpo, _, coda = s.rpartition(".")
    corpo = corpo.replace("@", " chiocciola ").replace(".", " punto ").replace("_", " trattino basso ").replace("-", " trattino ")
    return f"{corpo} punto {fine.get(coda.lower(), coda)}"


def pronuncia(testo: str) -> str:
    """Il testo di a_voce() come lo deve leggere una voce italiana. I segni tra parentesi quadre restano com'è."""
    pezzi = re.split(r"(\[[^\]]*\])", testo or "")
    return "".join(p if p.startswith("[") else _pronuncia(p) for p in pezzi)


def _pronuncia(t: str) -> str:
    if not t.strip():
        return t
    from . import pronuncia as insegnate

    t = insegnate.applica_voce(t)  # prima le parole insegnate dall'utente: valgono più di ogni regola
    t = re.sub(r"\b(?:[\w.-]+@)?(?:[\w-]+\.)+(?:it|com|org|net|eu|io|tv)\b(?!\.\w)", _indirizzo, t, flags=re.I)
    t = re.sub(r"\b([\w-]{2,})\.(stl|pdf|jpe?g|png|mp3|mp4|zip|docx?|xlsx?|txt|html?|exe|apk|json|gif)\b", lambda m:
               f"{m.group(1)} punto {_sigla(m.group(2).upper())}", t)
    t = re.sub(r"(?<![\w.,])(\+39[\s.]?|0039[\s.]?)?(3\d\d|0\d{1,3})[\s./-]?(\d{3}[\s.-]?\d{2}[\s.-]?\d{1,3}|\d{5,8})(?![\w]|[.,]\d)",
               lambda m: _telefono(m) if m.group(1) or m.group(2)[0] == "0" or len(re.sub(r"\D", "", m.group(3))) in (6, 7)
               else m.group(0), t)
    t = re.sub(r"\b(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})\b(?!\.\d)", lambda m: " punto ".join(m.groups())
               if not (all(len(g) == 3 for g in m.groups()[1:]) and m.group(1) not in ("192", "172", "127", "255")) else m.group(0), t)
    t = _sigle(t)
    t = re.sub(r"(?<![\w.,])-(?=\d)", "meno ", t)
    t = re.sub(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?(?![.,]?\d)|\d+(?:,\d+)?", _numero, t)
    t = re.sub(r"\s+([,.;:!?])", r"\1", t)
    return re.sub(r"[ \t]+", " ", t)
