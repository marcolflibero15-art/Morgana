"""Gli attrezzi delle capacità su misura (vedi capacita.py).

Una capacità è un programmino scritto da Morgana per il mestiere di chi la usa: gira chiuso nel recinto del laboratorio e
qui trova già pronte le cose difficili, fatte bene una volta per tutte: segnare i punti su una foto, costruire un ologramma
a pezzi (che si staccano e si analizzano), le molecole, confrontare due versioni di un codice, tabelle e file.
Questo file viene copiato accanto al programma con il nome «attrezzi.py». Usa solo Python e le librerie di Morgana.
"""
import ast
import difflib
import json
import math
import re
import struct
from pathlib import Path

USCITA = {"testo": [], "immagini": [], "ologrammi": [], "file": [], "manca": ""}
LIVELLI = {"alto": ("#ff4d5e", "da cambiare"), "medio": ("#ffb020", "da controllare"), "basso": ("#4cc9ff", "consiglio"),
           "ok": ("#2fd67b", "va bene")}
# quanto spingersi su questo computer (lo scrive Morgana prima di partire: vedi dispositivo.py)
QUALITA = {"dpi": 150, "lato": 2200, "dettaglio": 1.0, "pezzi": 48, "forza": "medio"}


def qualita(cosa="dpi"):
    """Il valore giusto per questo computer: "dpi" dei grafici, "lato" massimo delle immagini in pixel, "dettaglio" (1 = normale; per
    moltiplicare quanti punti o passi fare), "pezzi" massimi di un ologramma."""
    return QUALITA.get(cosa, 1)


def _giri(quanti):
    """I lati di una forma tonda: più liscia dove il computer è potente, più leggera dove non lo è."""
    return max(8, round(quanti * float(QUALITA["dettaglio"])))


# --- Le parole -----------------------------------------------------------------------------------------------------------
def testo(*righe):
    """Quello che l'utente legge (e Morgana riassume a voce). **grassetto**, elenchi con «- », titoli con «## »."""
    for r in righe:
        if r is not None and str(r).strip():
            USCITA["testo"].append(re.sub(r"(?m)^(\s*)(?:[-•*] +){2,}", r"\1- ", str(r).rstrip()))


def manca(cosa):
    """Serve un'informazione che non c'è: Morgana la chiede all'utente."""
    USCITA["manca"] = str(cosa)[:300]


def numero(x, decimali=2):
    """Un numero come si scrive in Italia: 1.234,5"""
    try:
        s = f"{float(x):,.{decimali}f}"
    except (TypeError, ValueError):
        return str(x)
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s.replace(",", "§").replace(".", ",").replace("§", ".")


def euro(x):
    """Un prezzo: 1.234,50 €"""
    return f"{float(x):,.2f} €".replace(",", "§").replace(".", ",").replace("§", ".")


def tabella(righe, intestazioni=None):
    """Una tabella nel testo. righe: liste (o dizionari con le stesse chiavi)."""
    righe = list(righe or [])
    if not righe:
        return
    if isinstance(righe[0], dict):
        intestazioni = intestazioni or list(righe[0])
        righe = [[r.get(k, "") for k in intestazioni] for r in righe]
    pulisci = lambda v: (numero(v) if isinstance(v, float) else str(v)).replace("|", "/").replace("\n", " ")  # noqa: E731
    intestazioni = intestazioni or [""] * len(righe[0])
    testo("\n".join(["| " + " | ".join(map(pulisci, intestazioni)) + " |", "|" + "---|" * len(intestazioni)]
                    + ["| " + " | ".join(map(pulisci, r)) + " |" for r in righe[:60]]))


# --- I file --------------------------------------------------------------------------------------------------------------
def _nome_file(nome, predefinito="risultato.txt"):
    nome = re.sub(r"[^\w.\- ]+", "_", Path(str(nome or predefinito)).name).strip(" .") or predefinito
    return nome[:80]


def file(nome, contenuto):
    """Salva e consegna un file di testo (o di byte): es. il codice corretto."""
    nome = _nome_file(nome)
    if isinstance(contenuto, (bytes, bytearray)):
        Path(nome).write_bytes(contenuto)
    else:
        Path(nome).write_text(str(contenuto), encoding="utf-8", newline="")
    if nome not in USCITA["file"]:
        USCITA["file"].append(nome)
    return nome


def consegna(percorso, contenuto=None):
    """Consegna un file all'utente: con il contenuto lo scrive, senza è uno già salvato dal programma (Excel, Word, PDF…)."""
    if contenuto is not None:
        return file(percorso, contenuto)
    nome = Path(str(percorso)).name
    if Path(nome).is_file() and nome not in USCITA["file"]:
        USCITA["file"].append(nome)


def _per_la_carta(v):
    """Un valore come si stampa: numeri all'italiana, niente emoji (i caratteri di un PDF non le hanno)."""
    if v is None:
        return ""
    t = numero(v) if isinstance(v, float) else str(v)
    return re.sub(r"[\U00010000-\U0010ffff\ufe0f\u200d]", "", t).replace("--", "–").replace("__", "_").strip()


def documento(nome, titolo, *parti, sotto=""):
    """Un PDF impaginato, da stampare o da dare a qualcuno (preventivo, relazione, scheda). Ogni parte è: un testo («## » titoli, «- »
    elenchi, **grassetto**), una tabella {"righe": [[…]], "intestazioni": […], "totali": [["Totale", "", 120.0]]}, o un'immagine già
    salvata ("grafico.png")."""
    import matplotlib
    from fpdf import FPDF
    from fpdf.enums import TableCellFillMode
    from fpdf.fonts import FontFace

    class Foglio(FPDF):
        def footer(self):
            self.set_y(-14)
            self.set_font("testo", size=8)
            self.set_text_color(130, 130, 130)
            self.cell(0, 6, f"{self.page_no()} / {{nb}}", align="C")

    pdf, caratteri = Foglio(format="A4"), Path(matplotlib.get_data_path()) / "fonts" / "ttf"
    for stile, f in (("", "DejaVuSans.ttf"), ("B", "DejaVuSans-Bold.ttf")):
        pdf.add_font("testo", stile, str(caratteri / f))
    segni = getattr(pdf.fonts["testo"], "cmap", None) or {}
    carta = lambda v: "".join(x for x in _per_la_carta(v) if not segni or x == "\n" or ord(x) in segni).strip()  # noqa: E731
    pdf.set_margins(18, 18, 18)
    pdf.c_margin = 0
    pdf.set_auto_page_break(True, 20)
    pdf.set_title(carta(titolo))
    pdf.add_page()

    def scrivi(t, misura=10.5, grassetto=False, colore=(35, 35, 40), alto=6.0, rientro=0, dopo=1.5):
        pdf.set_font("testo", "B" if grassetto else "", misura)
        pdf.set_text_color(*colore)
        pdf.set_x(pdf.l_margin + rientro)
        pdf.multi_cell(0, alto, carta(t), markdown=not grassetto, align="L", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(dopo)

    scrivi(titolo, 19, True, (30, 20, 60), 9, dopo=1)
    if sotto:
        scrivi(sotto, 10, colore=(110, 110, 120), alto=5.5, dopo=1)
    pdf.set_draw_color(120, 80, 220)
    pdf.set_line_width(0.6)
    pdf.line(pdf.l_margin, pdf.get_y() + 1, pdf.l_margin + 32, pdf.get_y() + 1)
    pdf.ln(6)
    for p in parti:
        if isinstance(p, dict):
            righe, sotto_righe = [list(r) for r in p.get("righe") or []], [list(r) for r in p.get("totali") or []]
            testa = [str(v) for v in p.get("intestazioni") or []]
            colonne = max((len(r) for r in [testa] + righe + sotto_righe), default=0)
            if not colonne:
                continue
            pieni = lambda r: [carta(v) for v in r] + [""] * (colonne - len(r))  # noqa: E731
            corpo = [pieni(r) for r in righe + sotto_righe]
            # le colonne di numeri a destra; larghezze secondo quello che c'è scritto
            cifre = [any(r[i] for r in corpo) and all(re.fullmatch(r"[\s€%\d.,+-]*(?:€|%|m²|m2|mq|m|h|kg|pz|l)?", r[i]) for r in corpo) for i in range(colonne)]
            larghe = [min(46, max(7, *(len(x) for r in corpo + [pieni(testa)] for x in [r[i]]))) for i in range(colonne)]
            pdf.set_font("testo", "", 9.5)
            pdf.set_text_color(35, 35, 40)
            pdf.set_draw_color(205, 205, 215)
            pdf.set_line_width(0.2)
            with pdf.table(col_widths=tuple(larghe), text_align=tuple("RIGHT" if c else "LEFT" for c in cifre), line_height=6, padding=1.2,
                           borders_layout="HORIZONTAL_LINES", cell_fill_color=(247, 246, 251), cell_fill_mode=TableCellFillMode.EVEN_ROWS,
                           first_row_as_headings=bool(testa), headings_style=FontFace(emphasis="BOLD", color=(255, 255, 255), fill_color=(84, 58, 160))) as t:
                if testa:
                    t.row(pieni(testa))
                for n, r in enumerate(corpo):
                    t.row(r, style=FontFace(emphasis="BOLD", fill_color=(233, 228, 250)) if n >= len(righe) else None)
            pdf.ln(5)
        elif isinstance(p, (str, Path)) and Path(str(p)).suffix.lower() in (".png", ".jpg", ".jpeg") and Path(Path(str(p)).name).is_file():
            pdf.image(str(Path(str(p)).name), w=pdf.epw)
            pdf.ln(5)
        else:
            for riga in str(p or "").splitlines():
                r = riga.strip()
                if not r:
                    pdf.ln(2)
                elif r.startswith("#"):
                    pdf.ln(2)
                    scrivi(r.lstrip("# ").replace("**", ""), 13, True, (60, 40, 120), 7)
                elif re.match(r"[-•*]\s+", r):
                    scrivi("• " + re.sub(r"^[-•*]\s+", "", r), rientro=4, dopo=0.8)
                else:
                    scrivi(r)
    nome = _nome_file(nome, "documento.pdf")
    nome = nome if nome.lower().endswith(".pdf") else Path(nome).stem + ".pdf"
    pdf.output(nome)
    consegna(nome)
    return nome


def foglio(nome, righe, intestazioni=None, somma=(), titolo="Foglio"):
    """Un Excel ordinato: intestazioni in evidenza, colonne larghe il giusto, filtri; `somma`: le colonne da sommare in fondo, con la
    formula vera (si aggiorna se l'utente cambia un numero). Una cella che inizia con «=» è una formula (la prima riga di dati è la 2)."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    righe = list(righe or [])
    if righe and isinstance(righe[0], dict):
        intestazioni = intestazioni or list(righe[0])
        righe = [[r.get(k) for k in intestazioni] for r in righe]
    intestazioni = [str(v) for v in intestazioni or []]
    libro = Workbook()
    f = libro.active
    f.title = re.sub(r"[\[\]:*?/\\]", " ", str(titolo))[:31] or "Foglio"
    f.append(intestazioni or [""] * len(righe[0] if righe else [""]))
    for r in righe:
        f.append([v if isinstance(v, (int, float, str)) or v is None or hasattr(v, "isoformat") else str(v) for v in r])
    ultima = f.max_row
    for c in f[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="543AA0")
        c.alignment = Alignment(vertical="center", wrap_text=True)
    if somma and righe:
        f.append([])
        for nome_colonna in somma:
            if nome_colonna in intestazioni:
                i = intestazioni.index(nome_colonna) + 1
                lettera = get_column_letter(i)
                f.cell(ultima + 1, i, f"=SUM({lettera}2:{lettera}{ultima})")
        f.cell(ultima + 1, 1).value = f.cell(ultima + 1, 1).value or "Totale"
        for c in f[ultima + 1]:
            c.font, c.fill = Font(bold=True), PatternFill("solid", fgColor="E9E4FA")
    for i, colonna in enumerate(f.iter_cols(1, f.max_column), 1):
        f.column_dimensions[get_column_letter(i)].width = min(60, max(10, *(len(str(c.value or "")) + 3 for c in colonna if not str(c.value or "").startswith("="))))
        for c in colonna[1:]:
            if isinstance(c.value, float) or (isinstance(c.value, str) and c.value.startswith("=")):
                c.number_format = "#,##0.00"
            elif isinstance(c.value, str) and len(c.value) > 57:
                c.alignment = Alignment(wrap_text=True, vertical="top")
    f.freeze_panes = "A2"
    if righe and intestazioni:
        f.auto_filter.ref = f"A1:{get_column_letter(len(intestazioni))}{ultima}"
    nome = _nome_file(nome, "tabella.xlsx")
    nome = nome if nome.lower().endswith(".xlsx") else Path(nome).stem + ".xlsx"
    libro.save(nome)
    consegna(nome)
    return nome


def immagine(percorso, descrizione=""):
    """Un'immagine già salvata dal programma (es. un grafico di matplotlib): la mostra."""
    nome = Path(str(percorso)).name
    if Path(nome).is_file():
        USCITA["immagini"].append({"file": nome, "descrizione": str(descrizione)[:200], "punti": []})


# --- Segnare i punti su una foto o un disegno ------------------------------------------------------------------------------
def _carattere(misura, grassetto=False):
    from PIL import ImageFont

    for nome in (("segoeuib.ttf", "arialbd.ttf") if grassetto else ("segoeui.ttf", "arial.ttf")):
        try:
            return ImageFont.truetype(rf"C:\Windows\Fonts\{nome}", misura)
        except OSError:
            continue
    return ImageFont.load_default()


def riquadro_giusto(r):
    """[alto, sinistra, basso, destra] da 0 a 1000: ordinato e dentro la foto; None se non è un riquadro."""
    try:
        y0, x0, y1, x1 = (float(v) for v in list(r)[:4])
    except (TypeError, ValueError):
        return None
    if max(y0, x0, y1, x1) <= 1.0 and max(y0, x0, y1, x1) > 0:  # scritto da 0 a 1
        y0, x0, y1, x1 = (v * 1000 for v in (y0, x0, y1, x1))
    y0, y1 = sorted((min(1000.0, max(0.0, y0)), min(1000.0, max(0.0, y1))))
    x0, x1 = sorted((min(1000.0, max(0.0, x0)), min(1000.0, max(0.0, x1))))
    if y1 - y0 < 12:
        m = (y0 + y1) / 2
        y0, y1 = max(0.0, m - 12), min(1000.0, m + 12)
    if x1 - x0 < 12:
        m = (x0 + x1) / 2
        x0, x1 = max(0.0, m - 12), min(1000.0, m + 12)
    return [round(v, 1) for v in (y0, x0, y1, x1)]


def segna(foto, punti, nome="segnata.png", elenco=True):
    """Segna i punti sulla foto (numerati e colorati) e li spiega. punti: [{"titolo", "perche", "cosa_fare" (facoltativo),
    "livello": "alto"|"medio"|"basso"|"ok", "riquadro": [alto, sinistra, basso, destra] da 0 a 1000}]."""
    from PIL import Image, ImageDraw, ImageOps

    if not foto or not Path(str(foto)).is_file():
        manca("la foto o il disegno da guardare")
        return []
    im = ImageOps.exif_transpose(Image.open(foto)).convert("RGB")
    im.thumbnail((int(QUALITA["lato"]),) * 2)
    buoni = []
    for p in (punti or [])[:24]:
        if not isinstance(p, dict):
            continue
        r = riquadro_giusto(p.get("riquadro"))
        livello = str(p.get("livello") or "medio").lower()
        buoni.append({"n": len(buoni) + 1, "titolo": str(p.get("titolo") or "Da guardare").strip()[:90],
                      "perche": str(p.get("perche") or "").strip()[:500],
                      "cosa_fare": str(p.get("cosa_fare") or "").strip()[:400],
                      "livello": livello if livello in LIVELLI else "medio", "riquadro": r})
    fogli = im.copy()
    d = ImageDraw.Draw(fogli, "RGBA")
    w, h = im.size
    u = max(2, round(min(w, h) / 260))
    car = _carattere(max(13, u * 7), True)
    for p in buoni:
        if not p["riquadro"]:
            continue
        y0, x0, y1, x1 = p["riquadro"]
        x0, x1, y0, y1 = x0 * w / 1000, x1 * w / 1000, y0 * h / 1000, y1 * h / 1000
        colore = LIVELLI[p["livello"]][0]
        rgb = tuple(int(colore[i:i + 2], 16) for i in (1, 3, 5))
        d.rounded_rectangle((x0, y0, x1, y1), radius=u * 3, outline=rgb + (255,), width=u, fill=rgb + (34,))
        raggio = u * 6
        cx, cy = min(w - raggio - 1, max(raggio + 1, x0)), min(h - raggio - 1, max(raggio + 1, y0))
        d.ellipse((cx - raggio, cy - raggio, cx + raggio, cy + raggio), fill=rgb + (255,), outline=(10, 8, 20, 255), width=max(1, u // 2))
        d.text((cx, cy), str(p["n"]), font=car, fill=(10, 8, 20, 255), anchor="mm")
    nome = _nome_file(nome, "segnata.png")
    if not nome.lower().endswith((".png", ".jpg")):
        nome += ".png"
    fogli.save(nome)
    pulita = "pulita_" + Path(nome).stem + ".jpg"
    im.save(pulita, quality=90)
    USCITA["immagini"].append({"file": nome, "pulita": pulita, "descrizione": "I punti segnati", "punti": buoni})
    if elenco:
        for p in buoni:
            testo(f"{p['n']}. **{p['titolo']}** ({LIVELLI[p['livello']][1]}): {p['perche']}"
                  + (f" → {p['cosa_fare']}" if p["cosa_fare"] else ""))
    return buoni


# --- Il codice -------------------------------------------------------------------------------------------------------------
def controlla_python(codice):
    """'' se è Python scritto bene, se no l'errore con la riga."""
    try:
        ast.parse(codice)
        return ""
    except SyntaxError as e:
        return f"riga {e.lineno}: {e.msg}"


def righe_vere(codice):
    """Le righe con qualcosa dentro (senza vuote e senza quelle di solo commento)."""
    return sum(1 for r in str(codice).splitlines() if r.strip() and not r.strip().startswith(("#", "//")))


def confronta_codice(prima, dopo, nome="codice.py"):
    """Consegna il codice nuovo e racconta la differenza: righe prima e dopo, e cosa è cambiato."""
    prima, dopo = str(prima or ""), str(dopo or "")
    if not dopo.strip():
        manca("il codice da guardare")
        return
    a, b = righe_vere(prima), righe_vere(dopo)
    if nome.lower().endswith(".py"):
        errore = controlla_python(dopo)
        if errore:
            testo(f"Attenzione: nel codice nuovo c'è un errore ({errore}).")
    if prima.strip():
        differenza = [r for r in difflib.unified_diff(prima.splitlines(), dopo.splitlines(), lineterm="", n=1)][2:]
        testo(f"Righe di codice (senza contare quelle vuote e i commenti): **{a} → {b}**"
              + (f", il {round((a - b) * 100 / a)}% in meno." if a and b < a else "."))
        if differenza:
            testo("```diff\n" + "\n".join(differenza[:120]) + "\n```")
    file(nome, dopo)


# --- L'ologramma a pezzi -----------------------------------------------------------------------------------------------------
def _colore(c, predefinito="#67e8f9"):
    c = str(c or predefinito).strip()
    if re.fullmatch(r"#[0-9a-fA-F]{3}", c):
        c = "#" + "".join(x * 2 for x in c[1:])
    return c.lower() if re.fullmatch(r"#[0-9a-fA-F]{6}", c) else predefinito


def _sfera(centro, raggio, giri=20):
    import numpy as np

    fette = max(6, giri // 2)
    t, f = np.meshgrid(np.linspace(0, np.pi, fette + 1), np.linspace(0, 2 * np.pi, giri, endpoint=False), indexing="ij")
    v = np.stack([np.sin(t) * np.cos(f), np.cos(t), np.sin(t) * np.sin(f)], -1).reshape(-1, 3) * raggio + np.asarray(centro, float)
    tri = []
    for i in range(fette):
        for j in range(giri):
            a, b = i * giri + j, i * giri + (j + 1) % giri
            c, e = a + giri, b + giri
            if i:
                tri.append((a, b, c))
            if i < fette - 1:
                tri.append((b, e, c))
    return v, np.array(tri, int)


def _cilindro(da, a, raggio, raggio2=None, giri=18):
    """Un cilindro (o un cono, se i due raggi sono diversi) da un punto all'altro, chiuso."""
    import numpy as np

    da, a = np.asarray(da, float), np.asarray(a, float)
    raggio2 = raggio if raggio2 is None else raggio2
    asse = a - da
    lungo = float(np.linalg.norm(asse)) or 1e-6
    asse = asse / lungo
    lato = np.cross(asse, [0, 1, 0] if abs(asse[1]) < 0.9 else [1, 0, 0])
    lato /= np.linalg.norm(lato)
    altro = np.cross(asse, lato)
    ang = np.linspace(0, 2 * np.pi, giri, endpoint=False)
    giro = np.cos(ang)[:, None] * lato + np.sin(ang)[:, None] * altro
    v = np.vstack([da + giro * raggio, a + giro * raggio2, da[None], a[None]])
    tri = []
    for i in range(giri):
        j = (i + 1) % giri
        tri += [(i, j, giri + i), (j, giri + j, giri + i), (2 * giri, j, i), (2 * giri + 1, giri + i, giri + j)]
    return v, np.array(tri, int)


def _scatola(centro, misure):
    import numpy as np

    m = np.asarray(misure, float) / 2
    v = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float) * m + np.asarray(centro, float)
    tri = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4),
           (1, 5, 7), (1, 7, 3)]
    return v, np.array(tri, int)


def _tubo(punti, raggio, giri=12):
    import numpy as np

    parti = []
    for p, q in zip(punti[:-1], punti[1:]):
        parti += [_cilindro(p, q, raggio, giri=giri), _sfera(q, raggio, giri)]
    return _unisci(parti)


def _unisci(parti):
    import numpy as np

    v, f, base = [], [], 0
    for vv, ff in parti:
        v.append(np.asarray(vv, float))
        f.append(np.asarray(ff, int) + base)
        base += len(vv)
    return np.vstack(v), np.vstack(f)


def superficie(altezze, lato_x, lato_z, spessore=None):
    """Una superficie da una griglia di altezze (es. un terreno), chiusa sotto: {"vertici", "facce"} per ologramma()."""
    import numpy as np

    h = np.asarray(altezze, float)
    righe, colonne = h.shape
    spessore = spessore or max(1e-6, (h.max() - h.min()) * 0.25 + max(lato_x, lato_z) * 0.02)
    xs, zs = np.linspace(-lato_x / 2, lato_x / 2, colonne), np.linspace(-lato_z / 2, lato_z / 2, righe)
    gx, gz = np.meshgrid(xs, zs)
    sopra = np.stack([gx, h - h.min() + spessore, gz], -1).reshape(-1, 3)
    sotto = sopra.copy()
    sotto[:, 1] = 0
    n, tri = righe * colonne, []
    for i in range(righe - 1):
        for j in range(colonne - 1):
            a, b, c, d = i * colonne + j, i * colonne + j + 1, (i + 1) * colonne + j, (i + 1) * colonne + j + 1
            tri += [(a, c, b), (b, c, d), (a + n, b + n, c + n), (b + n, d + n, c + n)]
    giro = ([(0, j) for j in range(colonne)] + [(i, colonne - 1) for i in range(1, righe)]
            + [(righe - 1, j) for j in range(colonne - 2, -1, -1)] + [(i, 0) for i in range(righe - 2, 0, -1)])
    giro = [i * colonne + j for i, j in giro]
    for p, q in zip(giro, giro[1:] + giro[:1]):
        tri += [(p, q, p + n), (q, q + n, p + n)]
    return {"vertici": np.vstack([sopra, sotto]), "facce": np.array(tri, int)}


def _forma(p):
    """I triangoli di una forma semplice (o di più forme unite: «parti»)."""
    import numpy as np

    if p.get("parti"):
        return _unisci([_forma(q) for q in p["parti"]])
    if p.get("vertici") is not None and p.get("facce") is not None:
        return np.asarray(p["vertici"], float).reshape(-1, 3), np.asarray(p["facce"], int).reshape(-1, 3)
    forma = str(p.get("forma") or "").lower()
    if forma == "sfera":
        return _sfera(p.get("centro") or [0, 0, 0], float(p.get("raggio") or 1), _giri(int(p.get("giri") or 20)))
    if forma == "scatola":
        return _scatola(p.get("centro") or [0, 0, 0], p.get("misure") or [1, 1, 1])
    if forma in ("cilindro", "cono"):
        return _cilindro(p.get("da") or [0, 0, 0], p.get("a") or [0, 1, 0], float(p.get("raggio") or 0.5),
                         float(p.get("raggio2") or 1e-4) if forma == "cono" else p.get("raggio2"), _giri(18))
    if forma == "tubo" and len(p.get("punti") or []) > 1:
        return _tubo(p["punti"], float(p.get("raggio") or 0.1), _giri(12))
    raise ValueError(f"forma non conosciuta: {forma or p.get('nome')}")


def _normali(v, f):
    import numpy as np

    n = np.zeros_like(v)
    faccia = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    for k in range(3):
        np.add.at(n, f[:, k], faccia)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


# quanto è metallo, quanto è ruvido e quanto si vede attraverso
FINITURE = {"metallo": (0.85, 0.3, 1), "lucido": (0.0, 0.18, 1), "satinato": (0.0, 0.45, 1), "opaco": (0.0, 0.8, 1), "gomma": (0.0, 0.95, 1),
            "legno": (0.0, 0.7, 1), "vetro": (0.0, 0.06, 0.35), "luce": (0.0, 0.5, 1)}


def _finitura(p):
    detta = str(p.get("finitura") or "").lower().strip()
    return next(((k, v) for k, v in FINITURE.items() if k in detta), ("", (0.1, 0.5, 1)))


def glb(pezzi, oggetto=None):
    """I byte di un file 3D (GLB) con i pezzi separati, ognuno con il suo nome, a cosa serve e il suo colore. `oggetto`: le notizie
    sull'insieme, per i modelli in millimetri da smontare (vedi modello_a_pezzi.py); la «scheda» di un pezzo va con lui."""
    import numpy as np

    dati, viste, accessi, maglie, nodi, materiali = bytearray(), [], [], [], [], []

    def aggiungi(array, scopo):
        while len(dati) % 4:
            dati.append(0)
        b = array.tobytes()
        viste.append({"buffer": 0, "byteOffset": len(dati), "byteLength": len(b), "target": scopo})
        dati.extend(b)
        return len(viste) - 1

    for i, p in enumerate(pezzi):
        v, f = _forma(p)
        if not len(f) or not np.isfinite(v).all():
            continue
        n = _normali(v, f)
        v, n, f = v.astype("<f4"), n.astype("<f4"), f.astype("<u4")
        a, attributi = len(accessi), {}
        tinte = p.get("tinte")  # un colore per ogni punto: un pezzo con scritte o particolari di un altro colore
        accessi += [{"bufferView": aggiungi(v, 34962), "componentType": 5126, "count": len(v), "type": "VEC3",
                     "min": v.min(0).tolist(), "max": v.max(0).tolist()},
                    {"bufferView": aggiungi(n, 34962), "componentType": 5126, "count": len(n), "type": "VEC3"},
                    {"bufferView": aggiungi(f.reshape(-1), 34963), "componentType": 5125, "count": f.size, "type": "SCALAR"}]
        colore = _colore(p.get("colore"))
        lineare = [round((int(colore[k:k + 2], 16) / 255) ** 2.2, 4) for k in (1, 3, 5)]
        if tinte is not None and len(tinte) == len(v):
            accessi.append({"bufferView": aggiungi((np.asarray(tinte, float).clip(0, 1) ** 2.2).astype("<f4"), 34962), "componentType": 5126,
                            "count": len(v), "type": "VEC3"})
            attributi, lineare = {"COLOR_0": a + 3}, [1, 1, 1]
        quale, (metallo, ruvido, pieno) = _finitura(p)
        materiali.append({"pbrMetallicRoughness": {"baseColorFactor": lineare + [pieno], "metallicFactor": metallo, "roughnessFactor": ruvido},
                          "doubleSided": True, **({"alphaMode": "BLEND"} if pieno < 1 else {}),
                          **({"emissiveFactor": [min(1, x * 0.8) for x in lineare]} if quale == "luce" else {})})
        maglie.append({"primitives": [{"attributes": {"POSITION": a, "NORMAL": a + 1, **attributi}, "indices": a + 2,
                                       "material": len(materiali) - 1}]})
        titolo = str(p.get("nome") or f"Pezzo {i + 1}").strip()[:40]
        nodi.append({"mesh": len(maglie) - 1, "name": titolo,
                     "extras": {"morgana": 1, "nome": titolo, "funzione": str(p.get("funzione") or "").strip()[:200],
                                "colore": colore, **({"scheda": p["scheda"]} if p.get("scheda") else {})}})
    if not nodi:
        return b""
    gltf = {"asset": {"version": "2.0", "generator": "Morgana"}, "scene": 0,
            "scenes": [{"nodes": list(range(len(nodi))), **({"extras": {"oggetto": oggetto}} if oggetto else {})}],
            "nodes": nodi, "meshes": maglie, "materials": materiali, "accessors": accessi, "bufferViews": viste,
            "buffers": [{"byteLength": len(dati)}]}
    testa = json.dumps(gltf, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    testa += b" " * (-len(testa) % 4)
    dati.extend(b"\0" * (-len(dati) % 4))
    return (struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(testa) + 8 + len(dati)) + struct.pack("<II", len(testa), 0x4E4F534A) + testa
            + struct.pack("<II", len(dati), 0x004E4942) + bytes(dati))


def ologramma(nome, pezzi):
    """Un ologramma fatto di pezzi veri, che l'utente stacca, gira e guarda uno per uno. pezzi: [{"nome", "funzione" (cosa è o a
    cosa serve, una frase), "colore": "#rrggbb", e la forma: "forma": "sfera" (centro, raggio), "scatola" (centro, misure
    [x, y, z]), "cilindro" (da, a, raggio), "cono" (da, a, raggio alla base), "tubo" (punti, raggio); oppure "vertici" e
    "facce"; oppure "parti": [più forme]}]. L'alto è y. Al massimo qualita("pezzi"): gli altri si uniscono all'ultimo."""
    pezzi = [p for p in (pezzi or []) if isinstance(p, dict)]
    if not pezzi:
        return None
    massimi = int(QUALITA["pezzi"])
    if len(pezzi) > massimi:
        resto = pezzi[massimi - 1:]
        pezzi = pezzi[:massimi - 1] + [{"nome": "Altri pezzi", "funzione": f"{len(resto)} pezzi piccoli insieme",
                                              "colore": resto[0].get("colore"), "parti": resto}]
    dati = glb(pezzi)
    if not dati:
        return None
    destinazione = _nome_file(re.sub(r"\s+", "_", str(nome or "ologramma")), "ologramma") + ".glb"
    Path(destinazione).write_bytes(dati)
    USCITA["ologrammi"].append({"file": destinazione, "nome": str(nome or "Ologramma")[:60], "pezzi": len(pezzi)})
    return destinazione


# --- Le molecole ---------------------------------------------------------------------------------------------------------------
# simbolo: (nome, massa, raggio covalente Å, elettronegatività, colore)
ELEMENTI = {
    "H": ("Idrogeno", 1.008, 0.31, 2.20, "#f2f4ff"), "He": ("Elio", 4.003, 0.28, 0, "#d9ffff"),
    "Li": ("Litio", 6.94, 1.28, 0.98, "#cc80ff"), "Be": ("Berillio", 9.012, 0.96, 1.57, "#c2ff00"),
    "B": ("Boro", 10.81, 0.84, 2.04, "#ffb5b5"), "C": ("Carbonio", 12.011, 0.76, 2.55, "#8f98a8"),
    "N": ("Azoto", 14.007, 0.71, 3.04, "#4f74ff"), "O": ("Ossigeno", 15.999, 0.66, 3.44, "#ff3b3b"),
    "F": ("Fluoro", 18.998, 0.57, 3.98, "#7dff5a"), "Ne": ("Neon", 20.180, 0.58, 0, "#b3e3f5"),
    "Na": ("Sodio", 22.990, 1.66, 0.93, "#ab5cf2"), "Mg": ("Magnesio", 24.305, 1.41, 1.31, "#8aff00"),
    "Al": ("Alluminio", 26.982, 1.21, 1.61, "#bfa6a6"), "Si": ("Silicio", 28.085, 1.11, 1.90, "#f0c8a0"),
    "P": ("Fosforo", 30.974, 1.07, 2.19, "#ff8c1a"), "S": ("Zolfo", 32.06, 1.05, 2.58, "#ffe23b"),
    "Cl": ("Cloro", 35.45, 1.02, 3.16, "#2ee65c"), "Ar": ("Argon", 39.95, 1.06, 0, "#80d1e3"),
    "K": ("Potassio", 39.098, 2.03, 0.82, "#8f40d4"), "Ca": ("Calcio", 40.078, 1.76, 1.00, "#3dff00"),
    "Ti": ("Titanio", 47.867, 1.60, 1.54, "#bfc2c7"), "Cr": ("Cromo", 51.996, 1.39, 1.66, "#8a99c7"),
    "Mn": ("Manganese", 54.938, 1.39, 1.55, "#9c7ac7"), "Fe": ("Ferro", 55.845, 1.32, 1.83, "#e06633"),
    "Co": ("Cobalto", 58.933, 1.26, 1.88, "#f090a0"), "Ni": ("Nichel", 58.693, 1.24, 1.91, "#50d050"),
    "Cu": ("Rame", 63.546, 1.32, 1.90, "#c88033"), "Zn": ("Zinco", 65.38, 1.22, 1.65, "#7d80b0"),
    "As": ("Arsenico", 74.922, 1.19, 2.18, "#bd80e3"), "Se": ("Selenio", 78.971, 1.20, 2.55, "#ffa100"),
    "Br": ("Bromo", 79.904, 1.20, 2.96, "#c0392b"), "Ag": ("Argento", 107.868, 1.45, 1.93, "#c0c0c0"),
    "Sn": ("Stagno", 118.710, 1.39, 1.96, "#668080"), "I": ("Iodio", 126.904, 1.39, 2.66, "#a02bd6"),
    "Ba": ("Bario", 137.327, 2.15, 0.89, "#00c900"), "Pt": ("Platino", 195.084, 1.36, 2.28, "#d0d0e0"),
    "Au": ("Oro", 196.967, 1.36, 2.54, "#ffd123"), "Hg": ("Mercurio", 200.592, 1.32, 2.00, "#b8b8d0"),
    "Pb": ("Piombo", 207.2, 1.46, 2.33, "#575961"),
}
_PEDICI = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
_LEGAME = {1: "singolo", 2: "doppio", 3: "triplo"}


def _disponi(simboli, legami):
    """La forma nello spazio dai soli legami: lunghezze e angoli giusti, il resto lontano (se le coordinate vere non ci sono)."""
    import numpy as np

    n, caso = len(simboli), np.random.default_rng(7)
    raggi = np.array([ELEMENTI[s][2] for s in simboli])
    vicini, ordine = {i: [] for i in range(n)}, {}
    for i, j, o in legami:
        vicini[i].append(j)
        vicini[j].append(i)
        ordine[i, j] = ordine[j, i] = o
    voluta, forte = np.full((n, n), 0.0), np.zeros((n, n))
    for i, j, o in legami:
        voluta[i, j] = voluta[j, i] = (raggi[i] + raggi[j]) * {1: 1.0, 2: 0.87, 3: 0.78}.get(o, 1.0)
        forte[i, j] = forte[j, i] = 1.0
    for c in range(n):  # l'angolo attorno a ogni atomo: 180, 120 o quello del tetraedro
        lineare = any(ordine[c, v] == 3 for v in vicini[c]) or sum(ordine[c, v] == 2 for v in vicini[c]) > 1
        piano = any(ordine[c, v] == 2 for v in vicini[c]) or simboli[c] == "B"
        angolo = math.radians(180 if lineare and len(vicini[c]) == 2 else 120 if piano else 104.5 if simboli[c] == "O"
                              else 92 if simboli[c] == "S" and len(vicini[c]) == 2 else 109.5)
        if len(vicini[c]) > 4:
            continue  # cinque o sei legami: li sistema la repulsione
        for a in range(len(vicini[c])):
            for b in range(a):
                i, j = vicini[c][a], vicini[c][b]
                if not forte[i, j]:
                    p, q = voluta[c, i], voluta[c, j]
                    voluta[i, j] = voluta[j, i] = math.sqrt(p * p + q * q - 2 * p * q * math.cos(angolo))
                    forte[i, j] = forte[j, i] = 0.5
    # quanto devono stare lontani due atomi che non si toccano: prima molto (la catena si stende), alla fine il giusto
    vicino = raggi[:, None] + raggi[None] + 0.95
    # attorno a un doppio legame (e negli anelli come il benzene) gli atomi stanno tutti su un piano
    piatti = [sorted({i, j, *vicini[i], *vicini[j]}) for i, j, o in legami if o == 2 and len(vicini[i]) < 4 and len(vicini[j]) < 4]
    migliore, meno = None, float("inf")
    for _ in range(8):
        x = caso.normal(size=(n, 3)) * (1 + n ** (1 / 3))
        for passo in range(900):
            diff = x[:, None] - x[None]
            d = np.linalg.norm(diff, axis=-1) + np.eye(n)
            largo, spinta = (vicino + 1.4, 0.10) if passo < 420 else (vicino, 0.05)
            molla = np.where(forte > 0, forte * (voluta - d), np.where(d < largo, spinta * (largo - d), 0.0))
            np.fill_diagonal(molla, 0)
            x = x + (diff / d[..., None] * molla[..., None]).sum(1) * 0.22
            if passo < 300:
                x += caso.normal(size=x.shape) * 0.06 * (1 - passo / 300)
            elif passo % 4 == 0:
                for g in piatti:
                    p = x[g] - x[g].mean(0)
                    fuori = np.linalg.svd(p, full_matrices=False)[2][-1]
                    x[g] -= 0.35 * (p @ fuori)[:, None] * fuori
        d = np.linalg.norm(x[:, None] - x[None], axis=-1) + np.eye(n) * 9
        errore = float((forte * (voluta - d) ** 2).sum() + (np.maximum(0, vicino - d) ** 2 * (forte == 0)).sum())
        if errore < meno:
            migliore, meno = x, errore
    return migliore


def formula(simboli):
    """La formula grezza, nell'ordine dei chimici (prima C e H)."""
    conta = {s: simboli.count(s) for s in dict.fromkeys(simboli)}
    primi = [s for s in ("C", "H") if s in conta and "C" in conta]
    return "".join(s + (str(conta[s]).translate(_PEDICI) if conta[s] > 1 else "") for s in primi + sorted(set(conta) - set(primi)))


def molecola(nome, atomi, legami, racconta=True):
    """Una molecola come ologramma: ogni atomo è un pezzo con il suo nome, i suoi legami e la sua scheda, e si stacca. atomi:
    [{"simbolo": "C", "x", "y", "z" (facoltativi, in ångström)}]; legami: [[i, j, ordine]] con i numeri degli atomi da 0.
    Racconta formula, massa, composizione, legami polari e gruppi. Restituisce anche i numeri."""
    import numpy as np

    def simbolo(a):
        s = str(a.get("simbolo") if isinstance(a, dict) else a).strip()
        return s[:1].upper() + s[1:2].lower()

    simboli = [simbolo(a) for a in atomi or []]
    if not simboli:
        manca("quale molecola guardare")
        return {}
    strani = sorted({s for s in simboli if s not in ELEMENTI})
    if strani:
        raise ValueError(f"elementi che non conosco: {', '.join(strani)}")
    n, puliti = len(simboli), {}
    for l in legami or []:
        i, j, o = int(l[0]), int(l[1]), int(round(float(l[2]))) if len(l) > 2 else 1
        if 0 <= i < n and 0 <= j < n and i != j:
            puliti[min(i, j), max(i, j)] = min(3, max(1, o))
    legami = [(i, j, o) for (i, j), o in puliti.items()]
    vere = all(isinstance(a, dict) and all(isinstance(a.get(k), (int, float)) for k in "xyz") for a in atomi)
    x = np.array([[a["x"], a["y"], a["z"]] for a in atomi], float) if vere else _disponi(simboli, legami)
    x = x - x.mean(0)
    if n > 2:  # la si guarda dal lato largo
        _, _, assi = np.linalg.svd(x, full_matrices=False)
        x = x @ assi.T if np.linalg.det(assi) > 0 else x @ (assi * [[1], [1], [-1]]).T
    vicini = {i: [] for i in range(n)}
    for i, j, o in legami:
        vicini[i].append((j, o))
        vicini[j].append((i, o))
    etichetta = [s + (str(simboli[:i + 1].count(s)) if simboli.count(s) > 1 else "") for i, s in enumerate(simboli)]
    unisci_h = n > int(QUALITA["pezzi"])  # tanti atomi: ogni idrogeno resta attaccato al suo vicino
    di = {i: next((j for j, _ in vicini[i]), i) if unisci_h and simboli[i] == "H" else i for i in range(n)}
    parti = {i: [] for i in range(n) if di[i] == i}
    for i, s in enumerate(simboli):
        parti[di[i]].append({"forma": "sfera", "centro": x[i].tolist(), "raggio": 0.24 + ELEMENTI[s][2] * 0.28, "giri": 22})
        for j, o in vicini[i]:  # mezzo legame per parte: staccando l'atomo si porta via il suo
            asse = x[j] - x[i]
            lato = np.cross(asse, [0.0, 0.0, 1.0])
            if np.linalg.norm(lato) < 1e-3:
                lato = np.cross(asse, [0.0, 1.0, 0.0])
            lato = lato / np.linalg.norm(lato) * 0.13
            for k in range(o):
                s0 = lato * (k - (o - 1) / 2)
                parti[di[i]].append({"forma": "cilindro", "da": (x[i] + s0).tolist(), "a": (x[i] + asse / 2 + s0).tolist(),
                                     "raggio": 0.09 if o == 1 else 0.065})
    pezzi = []
    for i in parti:
        s, dati = simboli[i], ELEMENTI[simboli[i]]
        idrogeni = [j for j, _ in vicini[i] if di[j] == i and j != i]
        con = ", ".join(f"{_LEGAME[o]} con {etichetta[j]}" for j, o in vicini[i] if j not in idrogeni)
        pezzi.append({"nome": f"{dati[0]} {etichetta[i]}" + (f" + {len(idrogeni)} H" if idrogeni else ""), "colore": dati[4],
                      "funzione": f"Massa {numero(dati[1])}" + (f", elettronegatività {numero(dati[3])}" if dati[3] else "")
                                  + (f". Legami: {con}" if con else ". Non ha legami con altri atomi") + ".",
                      "parti": parti[i]})
    ologramma(nome, pezzi)
    massa = sum(ELEMENTI[s][1] for s in simboli)
    polari = sorted(((abs(ELEMENTI[simboli[i]][3] - ELEMENTI[simboli[j]][3]), i, j) for i, j, _ in legami
                     if ELEMENTI[simboli[i]][3] and ELEMENTI[simboli[j]][3]), reverse=True)
    gruppi = _gruppi(simboli, vicini)
    esito = {"formula": formula(simboli), "massa": round(massa, 3), "atomi": n, "legami": len(legami), "gruppi": gruppi,
             "coordinate_vere": vere}
    if racconta:
        testo(f"## {nome}", f"- Formula **{esito['formula']}**, massa molare **{numero(massa)} g/mol**, {n} atomi e {len(legami)} legami.")
        quote = [(ELEMENTI[s][0], simboli.count(s) * ELEMENTI[s][1] * 100 / massa) for s in dict.fromkeys(simboli)]
        testo("- In massa: " + ", ".join(f"{a} {numero(q, 1)}%" for a, q in sorted(quote, key=lambda v: -v[1])) + ".")
        if gruppi:
            testo("- Gruppi: " + ", ".join(f"{g} ({c})" if c > 1 else g for g, c in gruppi.items()) + ".")
        if polari and polari[0][0] >= 0.5:
            d, i, j = polari[0]
            testo(f"- Il legame più polare è {etichetta[i]}–{etichetta[j]} (differenza di elettronegatività {numero(d)}).")
        testo("- La forma nello spazio è quella " + ("misurata o calcolata dai chimici." if vere else
                                                     "stimata da me con le lunghezze e gli angoli tipici dei legami."))
    return esito


def _gruppi(simboli, vicini):
    """I gruppi funzionali più comuni, contati una volta sola ciascuno."""
    conta = {}

    def piu(nome):
        conta[nome] = conta.get(nome, 0) + 1

    def h(i):
        return sum(simboli[j] == "H" for j, _ in vicini[i])

    for c, s in enumerate(simboli):
        if s == "C":
            doppi = [j for j, o in vicini[c] if o == 2 and simboli[j] == "O"]
            singoli = [j for j, o in vicini[c] if o == 1 and simboli[j] == "O"]
            azoti = [j for j, o in vicini[c] if o == 1 and simboli[j] == "N"]
            if doppi and any(h(j) for j in singoli):
                piu("carbossile −COOH")
            elif doppi and singoli:
                piu("estere −COO−")
            elif doppi and azoti:
                piu("ammide −CON−")
            elif doppi and len(doppi) == 1:
                piu("aldeide −CHO" if h(c) else "chetone C=O")
            for j, o in vicini[c]:
                if o == 3 and simboli[j] == "N":
                    piu("nitrile −C≡N")
                elif o == 2 and simboli[j] == "C" and c < j:
                    piu("doppio legame C=C")
                elif o == 3 and simboli[j] == "C" and c < j:
                    piu("triplo legame C≡C")
        elif s == "O" and h(s_i := c) == 1:
            vicino = next((j for j, _ in vicini[s_i] if simboli[j] != "H"), None)
            if vicino is not None and simboli[vicino] == "C" and not any(o == 2 and simboli[j] == "O" for j, o in vicini[vicino]):
                piu("ossidrile −OH")
        elif s == "O" and len(vicini[c]) == 2 and all(simboli[j] == "C" for j, _ in vicini[c]) \
                and not any(o == 2 and simboli[k] == "O" for j, _ in vicini[c] for k, o in vicini[j]):
            piu("etere C−O−C")
        elif s == "N" and h(c) and not any(o == 2 and simboli[k] == "O" for j, _ in vicini[c] for k, o in vicini[j]):
            piu("ammina −NH₂" if h(c) >= 2 else "ammina −NH−")
    return conta


# --- L'uscita (la legge Morgana) ---------------------------------------------------------------------------------------------------
def _salva():
    Path("uscita.json").write_text(json.dumps({**USCITA, "testo": "\n".join(USCITA["testo"])}, ensure_ascii=False, default=str),
                                   encoding="utf-8", newline="")
