"""La bella copia: documenti, presentazioni, fogli di calcolo e pagine grafiche curate, da poche righe di programma.

Il laboratorio mette questo file accanto ai programmi che scrive (si chiama «stile»): il programma pensa ai contenuti, qui ci sono
colori, caratteri, spazi, tabelle, grafici e formule fatti bene una volta per tutte. Gira dentro la guardia del laboratorio: niente
rete, scrive solo nella cartella di lavoro. I PDF e le pagine grafiche escono come «lavori di stampa» (_stampa_*.json) che
Morgana disegna dopo, fuori da qui.
"""
import datetime as _dt
import html as _html
import json as _json
import math as _math
import os as _os
import re as _re

TEMI = {  # primario, scuro (testi importanti), chiaro (sfondi), accento, colori delle serie
    "blu": ("#1D5FA8", "#0F2F57", "#EAF2FB", "#F2A93B", ["#1D5FA8", "#F2A93B", "#3FA796", "#C8553D", "#7B6BB5", "#8FB8DE"]),
    "verde": ("#2B7A4B", "#143D26", "#EAF5EE", "#E8A33D", ["#2B7A4B", "#E8A33D", "#3A86A8", "#C65D47", "#8BBF6A", "#7A6AA8"]),
    "viola": ("#6A3FA0", "#331C54", "#F3EDFA", "#F0A04B", ["#6A3FA0", "#F0A04B", "#2F9E94", "#D05A7A", "#4C7BC9", "#B79AD9"]),
    "rosso": ("#B3332E", "#4F1513", "#FBEDEC", "#2F7F93", ["#B3332E", "#2F7F93", "#E3A23C", "#5F7F4F", "#7D5BA6", "#E29A96"]),
    "arancio": ("#C85A11", "#53250A", "#FDF1E8", "#1F7A8C", ["#C85A11", "#1F7A8C", "#EDB13F", "#7B9E44", "#9A4C95", "#F0B58A"]),
    "rosa": ("#B83A74", "#531733", "#FCEEF4", "#3B8EA5", ["#B83A74", "#3B8EA5", "#F2AE49", "#7C6BB0", "#6BA368", "#E7A2C0"]),
    "grafite": ("#37434F", "#1A2128", "#F1F3F5", "#C7973B", ["#37434F", "#C7973B", "#5B8FA8", "#A8574B", "#7E9A6B", "#9AA7B3"]),
    "acqua": ("#0E7C86", "#063F45", "#E6F5F6", "#EE8A3C", ["#0E7C86", "#EE8A3C", "#4B6CB7", "#8DB255", "#C0547B", "#8ACBD0"]),
}
CARATTERE, FORTE = "Segoe UI", "Segoe UI Semibold"
VIRGOLETTE = "«»“”\" "
STRETTO = min(max(int(_os.environ.get("STILE_STRETTO") or 0), 0), 2)  # 1 e 2: stessi contenuti in meno spazio, quando l'ultima pagina avanza per poche righe
_FITTO = (1.0, 0.72, 0.5)[STRETTO]  # quanto resta degli spazi tra un blocco e l'altro
_FIGURE = (1.0, 0.8, 0.64)[STRETTO]  # e della grandezza di immagini e grafici
MESI = "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split()


def _tema(nome):
    primario, scuro, chiaro, accento, colori = TEMI.get(str(nome or "").lower().strip()) or TEMI["blu"]
    return primario, scuro, chiaro, accento, [*colori, _mescola(accento, 0.45, scuro), _mescola(primario, 0.45)]


def _mescola(colore, quanto, con="#FFFFFF"):
    a, b = ([int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in (colore, con))
    return "#" + "".join(f"{round(x + (y - x) * quanto):02X}" for x, y in zip(a, b))


def oggi():
    d = _dt.date.today()
    return f"{d.day} {MESI[d.month - 1]} {d.year}"


def numero(v, decimali=None):
    """1234.5 → «1.234,5»"""
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return "" if v is None else str(v)
    if isinstance(v, float) and (_math.isnan(v) or _math.isinf(v)):
        return "–"
    if decimali is None:
        decimali = 0 if float(v).is_integer() else 2
        t = f"{v:,.{decimali}f}"
        t = t.rstrip("0").rstrip(".") if "." in t else t
    else:
        t = f"{v:,.{decimali}f}"
    return t.replace(",", "§").replace(".", ",").replace("§", ".")


def euro(v, decimali=2):
    """1234.5 → «1.234,50 €»"""
    return numero(v, decimali) + "\u00a0€" if isinstance(v, (int, float)) else str(v)


def percento(v, decimali=0):
    """0.125 → «12,5%» con decimali=1 (v è una frazione: 0.5 = 50%)"""
    return numero(v * 100, decimali) + "%" if isinstance(v, (int, float)) else str(v)


def _cella(v, formato=""):
    if isinstance(v, (_dt.datetime, _dt.date)):
        return v.strftime("%d/%m/%Y")
    if hasattr(v, "item") and not isinstance(v, str):
        v = v.item()
    if formato == "euro":
        return euro(v)
    if formato in ("percento", "percentuale"):
        return percento(v, 1).replace(",0%", "%")
    return numero(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else "" if v is None else str(v)


def _pezzi(testo):
    """«un **grassetto** e *corsivo*» → [(testo, grassetto, corsivo)]"""
    fuori = []
    for p in _re.split(r"(\*\*.+?\*\*|(?<!\*)\*[^*\n]+?\*(?!\*))", str(testo)):
        if p.startswith("**") and p.endswith("**") and len(p) > 4:
            fuori.append((p[2:-2], True, False))
        elif p.startswith("*") and p.endswith("*") and len(p) > 2:
            fuori.append((p[1:-1], False, True))
        elif p:
            fuori.append((p, False, False))
    return fuori


def _senza_segni(testo):
    return "".join(t for t, _, _ in _pezzi(testo))


def _colonne(teste, righe, destra, totale=470.0, pt=10.0):
    """Le larghezze di una tabella (in punti): ai numeri lo spazio esatto, senza andare a capo; il resto si divide secondo quanto c'è scritto."""
    n = len(teste)
    serve, minimo = [], []
    for i in range(n):
        lunghi = [_larga(str(r[i]), pt, True) for r in righe] or [0]
        parola = max((_larga(p, pt, True) for p in str(teste[i]).split() or [""]), default=0)
        serve.append(max(max(lunghi), _larga(str(teste[i]), pt, True) if not destra[i] else parola) + 17)
        minimo.append(max(lunghi) + 17 if destra[i] or max(lunghi) < 60 else max([parola] + [_larga(p, pt) for r in righe for p in str(r[i]).split()]) + 17)
        minimo[i] = max(minimo[i], parola + 17)
    if sum(serve) <= totale:
        resto = (totale - sum(serve)) / n
        return [s + resto for s in serve]
    liberi = sum(serve) - sum(minimo)
    quota = max(0.0, (totale - sum(minimo)) / liberi) if liberi > 0 else 0
    return [m + (s - m) * quota for s, m in zip(serve, minimo)]


def _lista(voci):
    """Un elenco scritto come testo vale lo stesso: una voce per riga."""
    if isinstance(voci, str):
        voci = [_re.sub(r"^\s*(?:[-•*]|\d+[.)])\s+", "", r) for r in voci.split("\n") if r.strip()]
    return [" – ".join(str(x) for x in v if x) if isinstance(v, (list, tuple)) else str(v) for v in voci]


def _tollera(classe):
    """Un argomento che non esiste non ferma il lavoro: si ignora (il resto del documento viene lo stesso)."""
    import functools
    import inspect

    for nome, f in list(vars(classe).items()):
        if (nome.startswith("_") and nome != "__init__") or not inspect.isfunction(f):
            continue
        firma = inspect.signature(f).parameters
        if any(x.kind is x.VAR_KEYWORD for x in firma.values()):
            continue

        def fatta(f=f, noti=frozenset(firma)):
            @functools.wraps(f)
            def chiama(*a, **k):
                return f(*a, **{c: v for c, v in k.items() if c in noti})
            return chiama

        setattr(classe, nome, fatta())
    return classe


def _nome(nome, estensione):
    n = _re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", _os.path.basename(str(nome))).strip() or "documento"
    return n if n.lower().endswith(estensione) else _os.path.splitext(n)[0] + estensione if "." in n[-6:] else n + estensione


# --- Disegni fatti da Morgana: li prepara prima di avviare il programma --------------------------------------------------------------------------------
def nome_disegno(descrizione, formato="orizzontale"):
    import hashlib

    return hashlib.sha1(f"{descrizione}|{formato}".encode("utf-8")).hexdigest()[:12] + ".jpg"


def disegno(descrizione, formato="orizzontale"):
    """Il percorso di un'illustrazione fatta apposta (o None se adesso non si può: tutto funziona lo stesso senza)."""
    p = "disegni/" + nome_disegno(descrizione, formato)
    return p if _os.path.exists(p) else None


# --- I grafici ----------------------------------------------------------------------------------------------------------------------------------------
def _passo(v):
    """Il passo «tondo» di un asse: 1, 2, 2,5, 5, 10…"""
    p = 10 ** _math.floor(_math.log10(v)) if v > 0 else 1
    return next(p * k for k in (1, 2, 2.5, 5, 10) if p * k >= v * 0.999)


def _serie(valori):
    if isinstance(valori, dict):
        return {str(k): [float(x) if x is not None else float("nan") for x in v] for k, v in valori.items()}
    return {"": [float(x) if x is not None else float("nan") for x in valori]}


def _asse(v, unita=""):
    t = numero(round(v, 1 if abs(v) >= 100 else 2)) if abs(v) < 1e4 else numero(v / 1e6) + " mln" if abs(v) >= 1e6 else numero(v / 1e3) + " mila"
    return t + (unita if unita == "%" else f" {unita}" if unita else "")


def grafico(tipo, titolo, etichette, valori, nome="", unita="", tema="blu", sottotitolo="", evidenzia=None, larghezza=9.0, altezza=4.2):
    """Un'immagine PNG. tipo: colonne, barre (orizzontali), linee, area, torta, punti. valori: una lista o {"serie": [...]}. Restituisce il nome del file."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    primario, scuro, chiaro, accento, colori = _tema(tema)
    etichette, serie = [str(e) for e in etichette], _serie(valori)
    una = len(serie) == 1
    tipo = {"barre_orizzontali": "barre", "istogramma": "colonne", "linea": "linee", "ciambella": "torta", "bar": "colonne", "line": "linee", "pie": "torta"}.get(tipo, tipo)
    if tipo == "barre":
        altezza = max(min(altezza, 1.2 + 0.55 * len(etichette) * (1 if una else 0.5 * len(serie) + 0.5)), 0.8 + 0.4 * len(etichette) * (1 if una else 0.55 * len(serie) + 0.4))
    with plt.rc_context({"font.family": [CARATTERE, "DejaVu Sans"], "font.size": 11, "text.color": "#2B3440", "axes.labelcolor": "#5B6672", "xtick.color": "#5B6672", "ytick.color": "#5B6672"}):
        fig, ax = plt.subplots(figsize=(larghezza, altezza))
        fig.patch.set_facecolor("white")
        for lato in ("top", "right", "left", "bottom"):
            ax.spines[lato].set_visible(False)
        ax.tick_params(length=0, pad=6)
        ax.set_axisbelow(True)
        massimo = max((x for v in serie.values() for x in v if not _math.isnan(x)), default=1) or 1
        if tipo == "torta":
            v = [0 if _math.isnan(x) else max(x, 0) for x in next(iter(serie.values()))]
            tot = sum(v) or 1
            coppie = sorted(zip(v, etichette), reverse=True)
            if len(coppie) > 7:  # più di sette fette non si leggono: le piccole insieme
                coppie = coppie[:6] + [(sum(x for x, _ in coppie[6:]), "Altro")]
            tinte = [colori[i % len(colori)] for i in range(len(coppie))]
            ax.pie([x for x, _ in coppie], colors=tinte, startangle=90, counterclock=False, wedgeprops={"width": 0.42, "edgecolor": "white", "linewidth": 2.5})
            ax.text(0, 0, _asse(tot, unita), ha="center", va="center", fontsize=17, fontweight="bold", color=scuro)
            ax.legend([f"{e}   {percento(x / tot, 1).replace(',0%', '%')}" for x, e in coppie], loc="center left", bbox_to_anchor=(1.02, 0.5), frameon=False, fontsize=11, labelspacing=0.9)
        elif tipo == "barre":
            n, y = len(serie), range(len(etichette))
            for i, (k, v) in enumerate(serie.items()):
                alt = 0.62 if una else 0.78 / n
                pos = [a + (0 if una else (i - (n - 1) / 2) * alt) for a in y]
                tinte = [accento if evidenzia is not None and e == str(evidenzia) else colori[i % len(colori)] for e in etichette]
                b = ax.barh(pos, v, height=alt * 0.94, color=tinte, label=k)
                ax.bar_label(b, labels=[_asse(x, unita) if not _math.isnan(x) else "" for x in v], padding=6, color="#2B3440", fontsize=10.5 if una else 9)
            ax.set_yticks(list(y), etichette)
            ax.set_ylim(len(etichette) - 0.45, -0.55)
            ax.set_xticks([])
            ax.set_xlim(min(0, *(x for v in serie.values() for x in v if not _math.isnan(x))) * 1.15, massimo * 1.16)
        else:
            x, n = range(len(etichette)), len(serie)
            ax.grid(axis="y", color="#E3E7EB", linewidth=1)
            for i, (k, v) in enumerate(serie.items()):
                tinta = colori[i % len(colori)]
                if tipo in ("linee", "area"):
                    ax.plot(x, v, color=tinta, linewidth=2.8, marker="o", markersize=6 if len(etichette) <= 16 else 0, markerfacecolor="white", markeredgewidth=2.2, label=k, solid_capstyle="round")
                    if tipo == "area" or una:
                        ax.fill_between(x, v, min(0, min((q for q in v if not _math.isnan(q)), default=0)), color=tinta, alpha=0.13)
                    if una and len(etichette) <= 13:
                        for a, b in zip(x, v):
                            if not _math.isnan(b):
                                ax.annotate(_asse(b, unita), (a, b), textcoords="offset points", xytext=(0, 10), ha="center", fontsize=10, color=scuro)
                elif tipo == "punti":
                    ax.scatter(x, v, s=70, color=tinta, alpha=0.8, edgecolor="white", linewidth=1.2, label=k)
                else:
                    lar = 0.64 if una else 0.8 / n
                    tinte = [accento if evidenzia is not None and e == str(evidenzia) else tinta for e in etichette]
                    b = ax.bar([a + (0 if una else (i - (n - 1) / 2) * lar) for a in x], v, width=lar * 0.94, color=tinte, label=k)
                    if len(etichette) * n <= 18:
                        ax.bar_label(b, labels=[_asse(q, unita) if not _math.isnan(q) else "" for q in v], padding=4, fontsize=10 if una else 8.5, color="#2B3440")
            lungo = max((len(e) for e in etichette), default=0)
            storte = lungo * len(etichette) > 95
            passo = max(1, _math.ceil(len(etichette) / 24))
            ax.set_xticks(list(x)[::passo], etichette[::passo], rotation=35 if storte else 0, ha="right" if storte else "center")
            ax.yaxis.set_major_formatter(lambda v, _: _asse(v, unita))
            ax.yaxis.set_major_locator(matplotlib.ticker.MaxNLocator(5))
            ax.margins(y=0.16)
            if tipo not in ("linee", "punti") or min((q for v in serie.values() for q in v if not _math.isnan(q)), default=0) >= 0:
                ax.set_ylim(bottom=min(0, ax.get_ylim()[0]) if min((q for v in serie.values() for q in v if not _math.isnan(q)), default=0) < 0 else 0)
        if not una and tipo != "torta":
            ax.legend(loc="upper left", bbox_to_anchor=(0, 1.0 + 0.42 / altezza), ncols=min(4, len(serie)), frameon=False, fontsize=10.5, borderaxespad=0, handlelength=1.2)
        fig.subplots_adjust(top=0.985)
        su = 1.0 + (0.5 / altezza if not una and tipo != "torta" else 0.12 / altezza)
        if sottotitolo:
            fig.text(0.02, su, str(sottotitolo), fontsize=11, color="#5B6672", va="bottom")
            su += 0.26 / altezza
        if titolo:
            fig.text(0.02, su + 0.05 / altezza, str(titolo), fontsize=16, fontweight="bold", color=scuro, va="bottom")
        nome = _nome(nome, ".png") if nome else f"_grafico_{len([f for f in _os.listdir('.') if f.startswith('_grafico_')]) + 1}.png"
        fig.savefig(nome, dpi=190, bbox_inches="tight", facecolor="white", pad_inches=0.18)
        plt.close(fig)
    return nome


# --- Le pagine: PDF e immagini li disegna Morgana dopo, col browser -------------------------------------------------------------------------------------
def pagina(nome, contenuto, formato="A4", una=True, anche_immagine=False):
    """Una pagina grafica scritta in HTML e CSS → PDF, PNG o JPG (secondo il nome). una=True: deve stare in un foglio solo."""
    est = _os.path.splitext(str(nome))[1].lower()
    est = est if est in (".pdf", ".png", ".jpg", ".jpeg") else ".pdf"
    n = len([f for f in _os.listdir(".") if f.startswith("_stampa_")]) + 1
    uscite = [_nome(nome, est)] + ([_os.path.splitext(_nome(nome, est))[0] + ".png"] if anche_immagine and est == ".pdf" else [])
    with open(f"_stampa_{n}.json", "w", encoding="utf-8") as f:
        _json.dump({"html": str(contenuto), "uscite": uscite, "formato": str(formato), "una": bool(una)}, f, ensure_ascii=False)
    return uscite[0]


# --- Word e PDF: lo stesso contenuto --------------------------------------------------------------------------------------------------------------------
_RIQUADRI = {"nota": ("#2F6FB0", "#EDF4FB", "Nota"), "consiglio": ("#2B7A4B", "#ECF6F0", "Consiglio"), "attenzione": ("#B8590B", "#FDF3E7", "Attenzione")}


def _da_sommare(nomi, tipi):
    """Quali colonne ha senso sommare in fondo a una tabella: gli importi sì, i prezzi unitari no; dei numeri solo le quantità (la somma di watt, anni o voti non dice niente)."""
    soldi = [i for i, f in enumerate(tipi) if f == "euro"]
    interi = [i for i in soldi if not _re.search(r"prezz|unit|tariff|\bcad|/|\bal\b|media", nomi[i], _re.I)]
    si = set(interi or (soldi if len(soldi) == 1 and not any(_re.search(r"quant|\bn\.|pezzi", n, _re.I) for n in nomi) else []))
    numeri = [i for i, f in enumerate(tipi) if f in ("numero", "intero")]
    quantita = {i for i in numeri if _re.search(r"kwh|quant|pezzi|litri|\bkm\b|\bkg\b|consum|total|ospiti|persone|iscritti|calorie|kcal", nomi[i], _re.I) and not _re.search(r"medi|/|prezz|potenz", nomi[i], _re.I)}
    return si | (quantita if soldi or quantita else set(numeri))


@_tollera
class Documento:
    """Relazioni, lettere, guide, preventivi, verbali… Si aggiungono i blocchi e si salva: .docx (Word) o .pdf."""

    def __init__(self, titolo, sottotitolo="", tema="blu", autore="", data=None, copertina=False, indice=False, intestazione="", lettera=False):
        self.titolo_, self.sotto, self.nome_tema, self.autore = str(titolo or ""), str(sottotitolo or ""), tema, str(autore or "")
        self.t, self.blocchi = _tema(tema), []
        self.data = oggi() if data is None else str(data or "")
        self.con_copertina, self.con_indice, self.intestazione, self.lettera = bool(copertina), bool(indice), str(intestazione or ""), bool(lettera)

    def _metti(self, *b):
        self.blocchi.append(b)
        return self

    def titolo(self, testo, livello=1):
        return self._metti("titolo", str(testo), min(max(int(livello), 1), 3))

    def testo(self, testo, allinea="sinistra"):
        for p in str(testo).split("\n\n"):
            if p.strip():
                self._metti("testo", p.strip(), allinea)
        return self

    def elenco(self, voci, numerato=False, spunte=False):
        return self._metti("elenco", _lista(voci), bool(numerato), bool(spunte))

    def tabella(self, intestazioni, righe, totale=None, formati=None, larghezze=None, didascalia=""):
        """formati: per ogni colonna "testo", "numero", "euro" o "percento". totale: la riga finale (una lista), o True per sommare le colonne di numeri ed euro."""
        righe = [list(r.values()) if isinstance(r, dict) else list(r) for r in righe]
        intestazioni = [str(i) for i in intestazioni]
        n = len(intestazioni)
        righe = [(r + [""] * n)[:n] for r in righe]
        numeri = [bool(righe) and all(isinstance(r[i], (int, float)) or hasattr(r[i], "item") or r[i] in ("", None) for r in righe) and any(r[i] not in ("", None) for r in righe) for i in range(n)]
        formati = (list(formati or []) + [""] * n)[:n]
        formati = [f or ("numero" if numeri[i] else "testo") for i, f in enumerate(formati)]
        if totale is True:
            somme = _da_sommare(intestazioni, formati)
            totale = ["Totale" if i == 0 else sum(r[i] for r in righe if isinstance(r[i], (int, float)) or hasattr(r[i], "item")) if numeri[i] and i in somme else "" for i in range(n)]
        testi = [[_cella(v, formati[i]) for i, v in enumerate(r)] for r in righe]
        finale = [_cella(v, formati[i]) for i, v in enumerate((list(totale) + [""] * n)[:n])] if totale else None
        destra = [formati[i] in ("numero", "euro", "percento", "percentuale") for i in range(n)]
        if not larghezze or len(larghezze) != n:
            larghezze = _colonne(intestazioni, testi + ([finale] if finale else []), destra)
        return self._metti("tabella", intestazioni, testi, finale, destra, [float(x) for x in larghezze], str(didascalia or ""))

    def numeri(self, voci):
        """I numeri importanti in grande: [("Costo annuo", "675 €", "−12% con i LED"), …] (da 2 a 4)"""
        return self._metti("numeri", [(str(v[0]), _cella(v[1]), str(v[2]) if len(v) > 2 and v[2] else "") for v in voci][:4])

    def riquadro(self, testo, titolo="", tipo="nota"):
        return self._metti("riquadro", str(testo), str(titolo or _RIQUADRI.get(tipo, _RIQUADRI["nota"])[2]), tipo if tipo in _RIQUADRI else "nota")

    def scheda(self, voci):
        """Dati a coppie: [("Cliente", "Sig. Neri"), ("Data", "3 marzo")]"""
        return self._metti("scheda", [(str(a), _cella(b)) for a, b in (voci.items() if isinstance(voci, dict) else voci)])

    def grafico(self, tipo, titolo, etichette, valori, unita="", didascalia="", **altro):
        altro.pop("nome", None)
        altro.setdefault("tema", self.nome_tema)
        return self._metti("immagine", grafico(tipo, titolo, etichette, valori, unita=unita, **altro), str(didascalia or ""), 1.0)

    def immagine(self, percorso, didascalia="", larghezza=0.8):
        if percorso and _os.path.exists(str(percorso)):
            self._metti("immagine", str(percorso), str(didascalia or ""), min(max(float(larghezza), 0.1), 1.0))
        return self

    def citazione(self, testo, autore=""):
        return self._metti("citazione", str(testo), str(autore or ""))

    def firma(self, *righe):
        """Lo spazio per firmare: firma("Luogo e data", "Il cliente")"""
        return self._metti("firma", [str(r) for r in righe] or ["Firma"])

    def spazio(self):
        return self._metti("spazio")

    def sottotitolo(self, testo):
        return self.titolo(testo, 2)

    def paragrafo(self, testo, allinea="sinistra"):
        return self.testo(testo, allinea)

    def pagina(self):
        return self._metti("pagina")

    def salva(self, nome):
        if str(nome).lower().endswith(".pdf"):
            return self._pdf(_nome(nome, ".pdf"))
        return self._word(_nome(nome, ".docx"))

    # -- in Word: stili veri (Titolo 1, Elenco…), così si cambia tutto dal menu Stili
    def _word(self, nome):
        from docx import Document
        from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
        from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_TAB_ALIGNMENT
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        from docx.shared import Cm, Pt, RGBColor

        primario, scuro, chiaro, accento, _ = self.t
        rgb = lambda c: RGBColor.from_string(c[1:])  # noqa: E731
        d = Document()
        s = d.sections[0]
        s.page_width, s.page_height = Cm(21), Cm(29.7)
        lato = (2.2, 2.0, 1.8)[STRETTO]
        s.left_margin = s.right_margin = Cm(lato)
        s.top_margin, s.bottom_margin = Cm((2.2, 1.8, 1.5)[STRETTO]), Cm((2.0, 1.7, 1.5)[STRETTO])
        utile = 21 - 2 * lato

        def carattere(st, nome_c, pt, colore=None, forte=None):
            st.font.name, st.font.size = nome_c, Pt(pt)
            rpr = st.element.get_or_add_rPr()
            rf = rpr.find(qn("w:rFonts"))
            for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
                rf.set(qn(a), nome_c)
            for a in ("w:asciiTheme", "w:hAnsiTheme", "w:cstheme", "w:eastAsiaTheme"):
                if rf.get(qn(a)) is not None:
                    del rf.attrib[qn(a)]
            if colore:
                st.font.color.rgb = rgb(colore)
            if forte is not None:
                st.font.bold = forte

        normale = d.styles["Normal"]
        carattere(normale, CARATTERE, (10.5, 10.5, 10)[STRETTO], "#2B3440")
        normale.paragraph_format.space_after, normale.paragraph_format.line_spacing = Pt(8 * _FITTO), (1.18, 1.1, 1.05)[STRETTO]
        lingua = OxmlElement("w:lang")
        lingua.set(qn("w:val"), "it-IT")
        normale.element.get_or_add_rPr().append(lingua)
        for liv, pt, prima, dopo in ((1, 18, 20, 6), (2, 13.5, 14, 4), (3, 11.5, 10, 3)):
            st = d.styles[f"Heading {liv}"]
            carattere(st, FORTE, pt, primario if liv < 3 else scuro, False)
            st.paragraph_format.space_before, st.paragraph_format.space_after, st.paragraph_format.keep_with_next = Pt(prima * _FITTO), Pt(dopo * _FITTO), True
        for stile in ("List Bullet", "List Number"):
            d.styles[stile].paragraph_format.space_after = Pt(4 * _FITTO)

        def scrivi(p, testo, pt=None, colore=None, forte=False, nome_c=None):
            for t, b, i in _pezzi(testo):
                r = p.add_run(t)
                r.bold, r.italic = (b or forte) or None, i or None
                if pt:
                    r.font.size = Pt(pt)
                if colore:
                    r.font.color.rgb = rgb(colore)
                if nome_c:
                    r.font.name = nome_c
            return p

        def sfondo(cella, colore):
            el = OxmlElement("w:shd")
            for a, v in (("w:val", "clear"), ("w:color", "auto"), ("w:fill", colore[1:])):
                el.set(qn(a), v)
            cella._tc.get_or_add_tcPr().append(el)

        def bordi(cella, **lati):  # lato=(ottavi di punto, colore)
            el = OxmlElement("w:tcBorders")
            for lato in ("top", "left", "bottom", "right"):
                x = OxmlElement(f"w:{lato}")
                q = lati.get(lato)
                x.set(qn("w:val"), "single" if q else "nil")
                if q:
                    x.set(qn("w:sz"), str(q[0]))
                    x.set(qn("w:color"), q[1][1:])
                el.append(x)
            cella._tc.get_or_add_tcPr().append(el)

        def margini(tab, su=80, lato=120):
            pr = tab._tbl.tblPr
            el = OxmlElement("w:tblCellMar")
            for k, v in (("top", su * _FITTO), ("left", lato), ("bottom", su * _FITTO), ("right", lato)):
                x = OxmlElement(f"w:{k}")
                x.set(qn("w:w"), str(round(v)))
                x.set(qn("w:type"), "dxa")
                el.append(x)
            pr.append(el)

        def stretta(cella):  # le colonnine vuote tra un riquadro e l'altro
            el = OxmlElement("w:tcMar")
            for k in ("left", "right"):
                x = OxmlElement(f"w:{k}")
                x.set(qn("w:w"), "0")
                x.set(qn("w:type"), "dxa")
                el.append(x)
            cella._tc.get_or_add_tcPr().append(el)
            cella.paragraphs[0].paragraph_format.space_after = Pt(0)

        def tabella(righe, colonne, larghe):
            t = d.add_table(rows=righe, cols=colonne)
            t.alignment, t.autofit = WD_TABLE_ALIGNMENT.CENTER, False
            somma = sum(larghe) or 1
            for i, q in enumerate(larghe):
                t.columns[i].width = Cm(utile * q / somma)
                for c in t.columns[i].cells:
                    c.width = Cm(utile * q / somma)
            return t

        def campo(p, istruzione, colore="#7A8490", pt=8.5):
            for tipo, testo in (("begin", None), (None, istruzione), ("separate", None), ("t", "1"), ("end", None)):
                r = p.add_run(testo if tipo == "t" else "")
                r.font.size, r.font.color.rgb = Pt(pt), rgb(colore)
                if tipo in ("begin", "separate", "end"):
                    f = OxmlElement("w:fldChar")
                    f.set(qn("w:fldCharType"), tipo)
                    r._r.append(f)
                elif tipo is None:
                    it = OxmlElement("w:instrText")
                    it.set(qn("xml:space"), "preserve")
                    it.text = testo
                    r._r.append(it)
                    for t in r._r.findall(qn("w:t")):
                        r._r.remove(t)

        def respiro(pt=6):
            p = d.add_paragraph()
            p.paragraph_format.space_after, p.paragraph_format.line_spacing = Pt(0), Pt(max(pt * _FITTO, 4))
            return p

        prop = d.core_properties
        prop.title, prop.author, prop.subject, prop.language, prop.comments = self.titolo_, self.autore, self.sotto, "it-IT", ""
        # la testa del documento
        if self.con_copertina:
            for _ in range(8):
                d.add_paragraph()
            barra = tabella(1, 1, [1])
            margini(barra, 120, 340)
            bordi(barra.cell(0, 0), left=(48, accento))
            c = barra.cell(0, 0)
            p = c.paragraphs[0]
            p.paragraph_format.line_spacing, p.paragraph_format.space_after = 1.0, Pt(8)
            scrivi(p, self.titolo_, 34, scuro, nome_c=FORTE)
            if self.sotto:
                scrivi(c.add_paragraph(), self.sotto, 15, "#5B6672")
            p = d.add_paragraph()
            p.paragraph_format.space_before = Pt(28)
            scrivi(p, "  ·  ".join(x for x in (self.autore, self.data) if x), 11, "#5B6672")
            p.add_run().add_break(WD_BREAK.PAGE)
            s.different_first_page_header_footer = True
        elif not self.lettera and self.titolo_:
            p = d.add_paragraph()
            p.paragraph_format.line_spacing, p.paragraph_format.space_after = 1.0, Pt(3)
            scrivi(p, self.titolo_, 26, scuro, nome_c=FORTE)
            riga = "  ·  ".join(x for x in (self.sotto, self.autore, self.data) if x)
            p = d.add_paragraph()
            scrivi(p, riga, 11, "#5B6672")
            p.paragraph_format.space_after = Pt(12)
            pb = OxmlElement("w:pBdr")
            sotto = OxmlElement("w:bottom")
            for a, v in (("w:val", "single"), ("w:sz", "18"), ("w:space", "8"), ("w:color", accento[1:])):
                sotto.set(qn(a), v)
            pb.append(sotto)
            p._p.get_or_add_pPr().append(pb)
        if self.con_indice:
            p = d.add_paragraph()
            scrivi(p, "Indice", 18, primario, nome_c=FORTE)
            campo(d.add_paragraph(), r'TOC \o "1-2" \h \z \u', "#2B3440", 10.5)
            if self.con_copertina or sum(b[0] == "titolo" and b[2] < 3 for b in self.blocchi) > 14:
                d.add_page_break()

        for b in self.blocchi:
            tipo = b[0]
            if tipo == "titolo":
                d.add_heading(_senza_segni(b[1]), b[2])
            elif tipo == "testo":
                p = scrivi(d.add_paragraph(), b[1])
                p.alignment = {"centro": WD_ALIGN_PARAGRAPH.CENTER, "destra": WD_ALIGN_PARAGRAPH.RIGHT, "giustificato": WD_ALIGN_PARAGRAPH.JUSTIFY}.get(b[2])
            elif tipo == "elenco":
                if b[2]:  # numerato: ogni elenco riparte da 1
                    for i, v in enumerate(b[1], 1):
                        p = d.add_paragraph()
                        p.paragraph_format.left_indent, p.paragraph_format.first_line_indent, p.paragraph_format.space_after = Cm(0.9), Cm(-0.7), Pt(4)
                        p.paragraph_format.tab_stops.add_tab_stop(Cm(0.9))
                        scrivi(p, f"{i}.\t", colore=primario, forte=True)
                        scrivi(p, v)
                else:
                    for v in b[1]:
                        if b[3]:
                            p = d.add_paragraph()
                            p.paragraph_format.left_indent, p.paragraph_format.first_line_indent, p.paragraph_format.space_after = Cm(0.9), Cm(-0.7), Pt(4)
                            p.paragraph_format.tab_stops.add_tab_stop(Cm(0.9))
                            scrivi(p, "☐\t", colore=primario, nome_c="Segoe UI Symbol")
                            scrivi(p, v)
                        else:
                            scrivi(d.add_paragraph(style="List Bullet"), v)
                d.paragraphs[-1].paragraph_format.space_after = Pt(10)
            elif tipo == "tabella":
                _, teste, righe, finale, destra, larghe, dida = b
                t = tabella(1 + len(righe) + bool(finale), len(teste), larghe)
                margini(t)
                for i, testo in enumerate(teste):
                    c = t.cell(0, i)
                    sfondo(c, primario)
                    bordi(c)
                    scrivi(c.paragraphs[0], testo, 10, "#FFFFFF", nome_c=FORTE)
                for k, r in enumerate(righe + ([finale] if finale else []), 1):
                    ultima = bool(finale) and k == len(righe) + 1
                    for i, testo in enumerate(r):
                        c = t.cell(k, i)
                        bordi(c, **({"top": (12, primario)} if ultima else {"bottom": (4, "#D9DEE4")}))
                        if ultima or k % 2 == 0:
                            sfondo(c, chiaro)
                        scrivi(c.paragraphs[0], testo, 10, scuro if ultima else None, ultima)
                for k, r in enumerate(t.rows):
                    pr = r._tr.get_or_add_trPr()
                    pr.append(OxmlElement("w:cantSplit"))
                    if k == 0:
                        pr.append(OxmlElement("w:tblHeader"))
                    for i, c in enumerate(r.cells):
                        c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                        p = c.paragraphs[0]
                        p.paragraph_format.space_after, p.paragraph_format.line_spacing = Pt(0), 1.05
                        if destra[i]:
                            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                        if k < len(t.rows) - 1 and (k == 0 or k >= len(t.rows) - 3 or len(t.rows) < 9):
                            p.paragraph_format.keep_with_next = True
                if dida:
                    p = scrivi(d.add_paragraph(), dida, 9, "#6B7580")
                    p.paragraph_format.space_before = Pt(4)
                respiro(8)
            elif tipo == "numeri":
                n = len(b[1])
                larghe = [x for i in range(n) for x in ([10] if i == n - 1 else [10, 0.5])]
                t = tabella(1, len(larghe), larghe)
                margini(t, 130, 160)
                for i in range(1, len(larghe), 2):
                    stretta(t.cell(0, i))
                for i, (nome_v, valore, nota) in enumerate(b[1]):
                    c = t.cell(0, i * 2)
                    sfondo(c, chiaro)
                    bordi(c, top=(24, primario))
                    p = scrivi(c.paragraphs[0], nome_v, 9.5, "#5B6672")
                    p.paragraph_format.space_after = Pt(0)
                    p = scrivi(c.add_paragraph(), valore, 20 if max(len(v[1]) for v in b[1]) < 11 else 15, scuro, nome_c=FORTE)
                    p.paragraph_format.space_after, p.paragraph_format.line_spacing = Pt(0), 1.05
                    if nota:
                        scrivi(c.add_paragraph(), nota, 9, primario).paragraph_format.space_after = Pt(0)
                respiro(12)
            elif tipo == "riquadro":
                colore, fondo, _ = _RIQUADRI[b[3]]
                t = tabella(1, 1, [1])
                margini(t, 130, 200)
                c = t.cell(0, 0)
                sfondo(c, fondo)
                bordi(c, left=(36, colore))
                p = scrivi(c.paragraphs[0], b[2], 10.5, colore, nome_c=FORTE)
                p.paragraph_format.space_after = Pt(2)
                for riga in b[1].split("\n"):
                    if riga.strip():
                        scrivi(c.add_paragraph(), riga.strip(), 10).paragraph_format.space_after = Pt(2)
                respiro(12)
            elif tipo == "scheda":
                t = tabella(len(b[1]), 2, [3, 7])
                margini(t, 60)
                for k, (a, v) in enumerate(b[1]):
                    for i, (testo, col, f) in enumerate(((a, "#5B6672", CARATTERE), (v, scuro, FORTE))):
                        c = t.cell(k, i)
                        bordi(c, bottom=(4, "#D9DEE4"))
                        p = scrivi(c.paragraphs[0], testo, 10, col, nome_c=f)
                        p.paragraph_format.space_after, p.paragraph_format.keep_with_next = Pt(0), k < len(b[1]) - 1
                respiro(12)
            elif tipo == "immagine":
                from PIL import Image

                with Image.open(b[1]) as im:
                    rapporto = im.height / im.width
                w = min(utile * b[3], 20 / rapporto) * _FIGURE
                p = d.add_paragraph()
                p.alignment, p.paragraph_format.space_after, p.paragraph_format.keep_with_next = WD_ALIGN_PARAGRAPH.CENTER, Pt(4 if b[2] else 10), bool(b[2])
                p.add_run().add_picture(b[1], width=Cm(w))
                if b[2]:
                    p = scrivi(d.add_paragraph(), b[2], 9, "#6B7580")
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            elif tipo == "citazione":
                p = d.add_paragraph()
                p.paragraph_format.left_indent, p.paragraph_format.right_indent, p.paragraph_format.space_before = Cm(1), Cm(1), Pt(8)
                for t_, _, _ in _pezzi(f"«{b[1].strip(VIRGOLETTE)}»"):
                    r = p.add_run(t_)
                    r.italic, r.font.size, r.font.color.rgb = True, Pt(13), rgb(primario)
                if b[2]:
                    p.add_run(f"\n— {b[2]}").font.size = Pt(10)
            elif tipo == "firma":
                respiro(26)
                t = tabella(1, len(b[1]) * 2 - 1, [x for i in range(len(b[1])) for x in ([8] if i == len(b[1]) - 1 else [8, 1])])
                for i, r in enumerate(b[1]):
                    c = t.cell(0, i * 2)
                    bordi(c, top=(6, "#7A8490"))
                    scrivi(c.paragraphs[0], r, 9, "#6B7580")
            elif tipo == "spazio":
                respiro(14)
            elif tipo == "pagina":
                d.add_page_break()
        # in fondo a ogni pagina: il titolo e il numero
        if not self.lettera:
            p = s.footer.paragraphs[0]
            p.style = d.styles["Normal"]  # lo stile del piè di pagina ha dei punti di arresto suoi
            p.paragraph_format.tab_stops.add_tab_stop(Cm(utile), WD_TAB_ALIGNMENT.RIGHT)
            scrivi(p, (self.intestazione or self.titolo_)[:90] + "\t", 8.5, "#7A8490")
            campo(p, "PAGE")
            scrivi(p, " / ", 8.5, "#7A8490")
            campo(p, "NUMPAGES")
        d.save(nome)
        return nome

    # -- in PDF: una pagina impaginata dal browser
    def _pdf(self, nome):
        primario, scuro, chiaro, accento, _ = self.t
        e = lambda t: _html.escape(str(t), quote=True)  # noqa: E731

        def ricco(t):
            return "".join(("<b>%s</b>" if b else "<i>%s</i>" if i else "%s") % e(x).replace("\n", "<br>") for x, b, i in _pezzi(t))

        fuori, titoli = [], []
        for b in self.blocchi:
            tipo = b[0]
            if tipo == "titolo":
                titoli.append((b[2], b[1]))
                fuori.append(f"<h{b[2]} id='t{len(titoli)}'>{ricco(b[1])}</h{b[2]}>")
            elif tipo == "testo":
                fuori.append(f"<p class='{b[2] if b[2] in ('centro', 'destra', 'giustificato') else ''}'>{ricco(b[1])}</p>")
            elif tipo == "elenco":
                capo = "ol" if b[2] else "ul"
                fuori.append(f"<{capo} class='{'spunte' if b[3] else ''}'>" + "".join(f"<li>{ricco(v)}</li>" for v in b[1]) + f"</{capo}>")
            elif tipo == "tabella":
                _, teste, righe, finale, destra, larghe, dida = b
                cl = ["d" if x else "" for x in destra]
                r = lambda v, t="td": "<tr>" + "".join(f"<{t} class='{cl[i]}'>{ricco(x)}</{t}>" for i, x in enumerate(v)) + "</tr>"  # noqa: E731
                fuori.append("<table><colgroup>" + "".join(f"<col style='width:{100 * x / sum(larghe):.1f}%'>" for x in larghe) + f"</colgroup><thead>{r(teste, 'th')}</thead><tbody>" + "".join(map(r, righe))
                             + (r(finale).replace("<tr>", "<tr class='tot'>", 1) if finale else "") + "</tbody></table>" + (f"<p class='dida'>{ricco(dida)}</p>" if dida else ""))
            elif tipo == "numeri":
                fuori.append("<div class='numeri'>" + "".join(f"<div><span>{e(n)}</span><strong>{e(v)}</strong><em>{e(k)}</em></div>" for n, v, k in b[1]) + "</div>")
            elif tipo == "riquadro":
                colore, fondo, _ = _RIQUADRI[b[3]]
                fuori.append(f"<div class='riquadro' style='border-color:{colore};background:{fondo}'><b style='color:{colore}'>{e(b[2])}</b><p>{ricco(b[1])}</p></div>")
            elif tipo == "scheda":
                fuori.append("<table class='scheda'>" + "".join(f"<tr><td>{e(a)}</td><td>{ricco(v)}</td></tr>" for a, v in b[1]) + "</table>")
            elif tipo == "immagine":
                fuori.append(f"<figure><img src='{e(b[1]).replace(chr(92), '/')}' style='width:{b[3] * 100:.0f}%'>" + (f"<figcaption>{ricco(b[2])}</figcaption>" if b[2] else "") + "</figure>")
            elif tipo == "citazione":
                fuori.append(f"<blockquote>«{ricco(b[1].strip(VIRGOLETTE))}»" + (f"<cite>— {e(b[2])}</cite>" if b[2] else "") + "</blockquote>")
            elif tipo == "firma":
                fuori.append("<div class='firme'>" + "".join(f"<div>{e(r)}</div>" for r in b[1]) + "</div>")
            elif tipo == "spazio":
                fuori.append("<div style='height:7mm'></div>")
            elif tipo == "pagina":
                fuori.append("<div class='salto'></div>")
        riga = "  ·  ".join(x for x in (self.sotto, self.autore, self.data) if x)
        testa = ""
        if self.con_copertina:
            testa = (f"<section class='copertina'><div class='fascia'></div><h1 class='grande'>{e(self.titolo_)}</h1>" + (f"<p class='sotto'>{e(self.sotto)}</p>" if self.sotto else "")
                     + f"<p class='chi'>{e('  ·  '.join(x for x in (self.autore, self.data) if x))}</p></section>")
        elif not self.lettera and self.titolo_:
            testa = f"<header><h1 class='grande'>{e(self.titolo_)}</h1><p>{e(riga)}</p></header>"
        if self.con_indice:
            testa += "<nav><h1>Indice</h1>" + "".join(f"<a class='l{n}' href='#t{i}'>{ricco(t)}<i data-pagina='t{i}'></i></a>" for i, (n, t) in enumerate(titoli, 1) if n < 3) + "</nav>"
        piede = "" if self.lettera else (f"@bottom-left{{content:{_json.dumps((self.intestazione or self.titolo_)[:90], ensure_ascii=False)};font:8pt 'Segoe UI';color:#7A8490}}"
                                         "@bottom-right{content:counter(page) ' / ' counter(pages);font:8pt 'Segoe UI';color:#7A8490}")
        css = f"""@page{{size:210mm 297mm;margin:{('20mm 20mm 19mm', '16mm 18mm 16mm', '14mm 17mm 15mm')[STRETTO]};{piede}}}@page :first{{{'margin:0;@bottom-left{content:none}@bottom-right{content:none}' if self.con_copertina else ''}}}
body{{font:10.5pt/1.55 'Segoe UI',sans-serif;color:#2B3440;hyphens:auto}}h1,h2,h3{{font-family:'Segoe UI Semibold','Segoe UI';font-weight:400;line-height:1.2;break-after:avoid}}
h1{{font-size:18pt;color:{primario};margin:8mm 0 2.5mm}}h2{{font-size:13.5pt;color:{primario};margin:6mm 0 2mm}}h3{{font-size:11.5pt;color:{scuro};margin:4mm 0 1mm}}p{{margin:0 0 3mm;orphans:3;widows:3}}
.grande{{font-size:27pt;color:{scuro};margin:0 0 1.5mm}}header{{border-bottom:.7mm solid {accento};margin-bottom:6mm}}header p{{color:#5B6672;font-size:11pt;margin-bottom:3mm}}header+h1{{margin-top:0}}
.centro{{text-align:center}}.destra{{text-align:right}}.giustificato{{text-align:justify}}ul,ol{{margin:0 0 4mm;padding-left:6mm}}li{{margin-bottom:1.2mm;padding-left:1mm}}li::marker{{color:{primario};font-weight:600}}
ul.spunte{{list-style:none;padding-left:0}}ul.spunte li{{padding-left:7mm;position:relative}}ul.spunte li::before{{content:'';position:absolute;left:0;top:.9mm;width:3.4mm;height:3.4mm;border:.35mm solid {primario};border-radius:.6mm}}
table{{width:100%;border-collapse:collapse;margin:2mm 0 5mm;font-size:10pt;line-height:1.35}}thead{{display:table-header-group}}tr{{break-inside:avoid}}th{{background:{primario};color:#fff;font-family:'Segoe UI Semibold';font-weight:400;text-align:left;padding:2.2mm 2.6mm}}
td{{padding:1.9mm 2.6mm;border-bottom:.2mm solid #D9DEE4}}tbody tr:nth-child(even) td{{background:{chiaro}}}.d{{text-align:right;font-variant-numeric:tabular-nums}}.tot td{{background:{chiaro};border-top:.5mm solid {primario};border-bottom:0;font-weight:700;color:{scuro}}}
.scheda td{{background:none!important}}.scheda td:first-child{{width:32%;color:#5B6672}}.scheda td:last-child{{font-family:'Segoe UI Semibold';color:{scuro}}}
.numeri{{display:flex;gap:4mm;margin:2mm 0 6mm}}.numeri div{{flex:1;background:{chiaro};border-top:.9mm solid {primario};padding:3.4mm 4mm;break-inside:avoid}}.numeri span{{display:block;font-size:9pt;color:#5B6672}}.numeri strong{{display:block;font:400 19pt/1.2 'Segoe UI Semibold';color:{scuro}}}.numeri em{{font-style:normal;font-size:9pt;color:{primario}}}
.riquadro{{border-left:1.3mm solid;padding:3.4mm 5mm;margin:2mm 0 5mm;break-inside:avoid}}.riquadro p{{margin:.8mm 0 0;font-size:10pt}}figure{{margin:2mm 0 5mm;text-align:center;break-inside:avoid}}figure img{{max-height:200mm;object-fit:contain}}figcaption,.dida{{font-size:9pt;color:#6B7580;margin-top:1mm}}
blockquote{{margin:5mm 10mm;font:italic 13pt/1.5 Georgia,serif;color:{primario};break-inside:avoid}}cite{{display:block;font:normal 10pt 'Segoe UI';color:#5B6672;margin-top:1mm}}.firme{{display:flex;gap:16mm;margin-top:18mm;break-inside:avoid}}.firme div{{flex:1;border-top:.3mm solid #7A8490;padding-top:1.5mm;font-size:9pt;color:#6B7580}}
.salto{{break-after:page}}.copertina{{height:297mm;padding:88mm 24mm 0;background:linear-gradient(160deg,{chiaro} 0 58%,{primario} 58.1%);break-after:page;position:relative}}.fascia{{width:26mm;height:2mm;background:{accento};margin-bottom:8mm}}.copertina .grande{{font-size:36pt;line-height:1.12}}.copertina .sotto{{font-size:15pt;color:#5B6672;margin-top:4mm}}.copertina .chi{{position:absolute;bottom:26mm;right:24mm;color:#fff;font-size:11pt}}
nav{{{'break-after:page' if self.con_copertina or len(titoli) > 14 else 'margin-bottom:8mm'}}}nav i{{font-style:normal;color:#7A8490}}nav a{{display:flex;justify-content:space-between;color:#2B3440;text-decoration:none;padding:1.6mm 0;border-bottom:.2mm solid #E3E7EB}}nav a.l2{{padding-left:7mm;color:#5B6672;font-size:10pt}}"""
        if STRETTO:
            css += (f"body{{font-size:{(0, 10.3, 9.8)[STRETTO]}pt;line-height:{(0, 1.46, 1.38)[STRETTO]}}}h1{{margin:{8 * _FITTO:.1f}mm 0 {2.5 * _FITTO:.1f}mm}}h2{{margin:{6 * _FITTO:.1f}mm 0 {2 * _FITTO:.1f}mm}}p{{margin-bottom:{3 * _FITTO:.1f}mm}}"
                    f"figure{{margin:1mm 0 {5 * _FITTO:.1f}mm}}figure img{{zoom:{_FIGURE}}}table,.riquadro,.numeri{{margin-bottom:{5 * _FITTO:.1f}mm}}td{{padding:{1.9 * _FITTO:.1f}mm 2.6mm}}th{{padding:{2.2 * _FITTO:.1f}mm 2.6mm}}"
                    f".riquadro,.numeri div{{padding:{3.4 * _FITTO:.1f}mm 4mm}}li{{margin-bottom:{1.2 * _FITTO:.1f}mm}}header{{margin-bottom:{6 * _FITTO:.1f}mm}}.firme{{margin-top:14mm}}")
        n = len([f for f in _os.listdir(".") if f.startswith("_stampa_")]) + 1
        with open(f"_stampa_{n}.json", "w", encoding="utf-8") as f:
            _json.dump({"html": f"<!doctype html><html lang='it'><head><meta charset='utf-8'><title>{e(self.titolo_ or nome)}</title><style>{css}</style></head><body>{testa}{''.join(fuori)}</body></html>",
                        "uscite": [nome], "formato": "A4", "una": False, "documento": True}, f, ensure_ascii=False)
        return nome


# --- PowerPoint -----------------------------------------------------------------------------------------------------------------------------------------
def _larga(testo, pt, forte=False):
    """Quanto è larga una scritta, in punti (con il carattere vero)."""
    from PIL import ImageFont

    chiave = (forte, 100)
    f = _larga.__dict__.setdefault("caratteri", {})
    if chiave not in f:
        for nome in (("seguisb.ttf", "segoeuib.ttf") if forte else ("segoeui.ttf",)) + ("arial.ttf", "DejaVuSans.ttf"):
            try:
                f[chiave] = ImageFont.truetype(nome, 100)
                break
            except OSError:
                continue
        else:
            f[chiave] = None
    return (f[chiave].getlength(testo) if f[chiave] else len(testo) * 52) * pt / 100


def _righe(testo, pt, larghezza, forte=False):
    n = 0
    for par in str(testo).split("\n"):
        riga, n = 0.0, n + 1
        for parola in par.split(" "):
            w = _larga(parola + " ", pt, forte)
            if riga and riga + w > larghezza:
                n, riga = n + 1, 0.0
            riga += w
    return n


def _sta(paragrafi, larghezza, altezza, massimo, minimo, dopo=0.5, forte=False, interlinea=1.22):
    """Il corpo più grande con cui i paragrafi stanno nel riquadro (tutto in punti)."""
    pt = massimo
    while pt > minimo:
        if sum(_righe(_senza_segni(p), pt, larghezza * 0.96, forte) * pt * interlinea + pt * dopo for p in paragrafi) <= altezza:
            break
        pt -= 0.5
    return pt


@_tollera
class Presentazione:
    """Diapositive 16:9 con titoli veri, grafici modificabili e note per chi parla. Ogni metodo aggiunge una diapositiva."""

    def __init__(self, titolo, sottotitolo="", tema="blu", autore="", immagine=None):
        from pptx import Presentation
        from pptx.util import Inches

        self.nome_tema, self.t = tema, _tema(tema)
        self.p = Presentation()
        self.p.slide_width, self.p.slide_height = Inches(13.333), Inches(7.5)
        self.titolo_ = str(titolo)
        self._prepara_modello()
        c = self.p.core_properties
        c.title, c.author, c.language = self.titolo_, str(autore or ""), "it-IT"
        s = self._nuova("copertina")
        primario, scuro, chiaro, accento, _ = self.t
        con = bool(immagine and _os.path.exists(str(immagine)))
        self._rett(s, 0, 0, 13.333, 7.5, scuro)
        if con:
            self._foto(s, immagine, 7.4, 0, 5.933, 7.5)
        else:
            for x, y, d, col in ((9.6, -1.4, 5.6, primario), (11.3, 3.4, 4.2, _mescola(primario, 0.22)), (8.9, 5.2, 1.5, accento)):
                self._forma(s, "OVAL", x, y, d, d, col)
        largo = 6.3 if con else 8.6
        self._rett(s, 0.9, 2.05, 1.1, 0.09, accento)
        alto = self._titolo(s, self.titolo_, 0.9, 2.3, largo, 2.6, "#FFFFFF", 54, 28, "top")
        if sottotitolo:
            self._scritta(s, [str(sottotitolo)], 0.9, 2.5 + alto, largo, 1.1, 22, 14, _mescola(chiaro, 0.1), "top")
        riga = "  ·  ".join(x for x in (str(autore or ""), oggi()) if x)
        self._scritta(s, [riga], 0.9, 6.55, largo, 0.4, 13, 11, _mescola(chiaro, 0.25, scuro), "top")

    def _prepara_modello(self):
        """Colori e caratteri del tema anche nel modello: così le diapositive aggiunte a mano vengono uguali."""
        from pptx.util import Emu

        primario, scuro, chiaro, accento, serie = self.t
        for rel in self.p.slide_masters[0].part.rels.values():
            if rel.reltype.endswith("/theme"):
                parte = rel.target_part
                x = parte.blob.decode("utf-8")
                for tag, col in (("dk2", scuro), ("lt2", chiaro), *((f"accent{i}", serie[i - 1]) for i in range(1, 7)), ("hlink", primario)):
                    x = _re.sub(rf"<a:{tag}>.*?</a:{tag}>", f'<a:{tag}><a:srgbClr val="{col[1:]}"/></a:{tag}>', x, flags=_re.S)
                x = _re.sub(r"(<a:majorFont>\s*<a:latin typeface=\")[^\"]*", r"\g<1>" + FORTE, x)
                x = _re.sub(r"(<a:minorFont>\s*<a:latin typeface=\")[^\"]*", r"\g<1>" + CARATTERE, x)
                parte._blob = x.encode("utf-8")
        k = 13.333 / 10
        for foglio in [self.p.slide_masters[0], *self.p.slide_layouts]:  # il modello di partenza è 4:3
            for f in foglio.placeholders:
                if f._element.spPr.xfrm is not None:
                    f.left, f.width = Emu(int(f.left * k)), Emu(int(f.width * k))

    # -- i mattoni
    def _nuova(self, tipo, note=""):
        s = self.p.slides.add_slide(self.p.slide_layouts[5])
        s.element.append(self._xml('<p:transition xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" spd="med"><p:fade/></p:transition>'))
        if note:
            s.notes_slide.notes_text_frame.text = str(note)
        self.tipo = tipo
        return s

    @staticmethod
    def _xml(testo):
        from pptx.oxml import parse_xml

        return parse_xml(testo)

    @staticmethod
    def _rgb(colore):
        from pptx.dml.color import RGBColor

        return RGBColor.from_string(colore[1:])

    def _forma(self, s, tipo, x, y, w, h, colore, raggio=None):
        from pptx.enum.shapes import MSO_SHAPE
        from pptx.util import Inches

        f = s.shapes.add_shape(getattr(MSO_SHAPE, tipo), Inches(x), Inches(y), Inches(w), Inches(h))
        f.fill.solid()
        f.fill.fore_color.rgb = self._rgb(colore)
        f.line.fill.background()
        f.shadow.inherit = False
        if raggio is not None and len(f.adjustments):
            f.adjustments[0] = min(0.5, raggio / min(w, h))
        return f

    def _rett(self, s, x, y, w, h, colore, raggio=None):
        return self._forma(s, "ROUNDED_RECTANGLE" if raggio else "RECTANGLE", x, y, w, h, colore, raggio)

    def _riempi(self, cornice, paragrafi, pt, colore, forte=False, allinea="sinistra", dopo=0.5, ancora="top", punti=False):
        from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
        from pptx.util import Pt

        cornice.word_wrap = True
        cornice.margin_left = cornice.margin_right = cornice.margin_top = cornice.margin_bottom = 0
        cornice.vertical_anchor = {"top": MSO_ANCHOR.TOP, "centro": MSO_ANCHOR.MIDDLE, "sotto": MSO_ANCHOR.BOTTOM}[ancora]
        for i, testo in enumerate(paragrafi):
            p = cornice.paragraphs[0] if i == 0 else cornice.add_paragraph()
            p.alignment = {"centro": PP_ALIGN.CENTER, "destra": PP_ALIGN.RIGHT}.get(allinea, PP_ALIGN.LEFT)
            p.space_after, p.line_spacing = Pt(pt * dopo if i < len(paragrafi) - 1 else 0), 1.05
            for t, b, c in _pezzi(testo):
                r = p.add_run()
                r.text, r.font.size, r.font.color.rgb, r.font.name = t, Pt(pt), self._rgb(colore), FORTE if (forte or b) else CARATTERE
                r.font.italic = c or None
                r._r.get_or_add_rPr().set("lang", "it-IT")
            if punti:
                pr = p._p.get_or_add_pPr()
                pr.set("marL", str(int(pt * 12700 * 1.15)))
                pr.set("indent", str(-int(pt * 12700 * 1.15)))
                a = "http://schemas.openxmlformats.org/drawingml/2006/main"
                pr.append(self._xml(f'<a:buClr xmlns:a="{a}"><a:srgbClr val="{self.t[3][1:]}"/></a:buClr>'))
                pr.append(self._xml(f'<a:buFont xmlns:a="{a}" typeface="Arial"/>'))
                pr.append(self._xml(f'<a:buChar xmlns:a="{a}" char="•"/>'))

    def _scritta(self, s, paragrafi, x, y, w, h, massimo, minimo, colore, ancora="top", forte=False, allinea="sinistra", dopo=0.5, punti=False):
        from pptx.util import Inches

        t = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        pt = _sta(paragrafi, w * 72 - (massimo * 1.2 if punti else 0), h * 72, massimo, minimo, dopo, forte)
        self._riempi(t.text_frame, paragrafi, pt, colore, forte, allinea, dopo, ancora, punti)
        return t, pt

    @staticmethod
    def _alto(testi, pt, larghezza, dopo=0.0, forte=False, interlinea=1.26):
        """Quanto è alto un testo, in pollici."""
        return sum(_righe(_senza_segni(p), pt, larghezza * 72 * 0.96, forte) * pt * interlinea + pt * dopo for p in testi) / 72

    def _titolo(self, s, testo, x, y, w, h, colore, massimo, minimo, ancora="centro", allinea="sinistra"):
        from pptx.util import Inches

        f = s.shapes.title
        f.left, f.top, f.width, f.height = Inches(x), Inches(y), Inches(w), Inches(h)
        testo = _senza_segni(testo)
        pt = _sta([testo], w * 72, h * 72, massimo, minimo, 0, True, 1.15)
        self._riempi(f.text_frame, [testo], pt, colore, True, allinea, 0, ancora)
        s.shapes._spTree.remove(f._element)  # sopra le forme già messe
        s.shapes._spTree.append(f._element)
        return self._alto([testo], pt, w, 0, True, 1.2)

    def _foto(self, s, percorso, x, y, w, h, raggio=0):
        """Riempie il riquadro ritagliando i bordi, senza deformare."""
        from PIL import Image
        from pptx.util import Inches

        with Image.open(percorso) as im:
            r = im.width / im.height
        f = s.shapes.add_picture(str(percorso), Inches(x), Inches(y), Inches(w), Inches(h))
        q = w / h
        if r > q:
            f.crop_left = f.crop_right = (1 - q / r) / 2
        else:
            f.crop_top = f.crop_bottom = (1 - r / q) / 2
        return f

    def _base(self, titolo, note=""):
        """Una diapositiva normale: titolo in alto, numero in basso. L'area libera è x 0,8–12,5 e y 1,75–6,75."""
        s = self._nuova("normale", note)
        self._rett(s, 0, 0, 0.22, 7.5, self.t[0])
        self._titolo(s, titolo, 0.8, 0.5, 11.7, 0.95, self.t[1], 32, 20)
        self._scritta(s, [self.titolo_[:70]], 0.8, 6.98, 9, 0.3, 10, 9, "#8A949E")
        self._scritta(s, [str(len(self.p.slides))], 11.5, 6.98, 1.0, 0.3, 10, 9, "#8A949E", allinea="destra")
        return s

    # -- le diapositive
    def sezione(self, titolo, sottotitolo="", note=""):
        s = self._nuova("sezione", note)
        self._rett(s, 0, 0, 13.333, 7.5, self.t[0])
        self._forma(s, "OVAL", 10.2, 3.9, 5.2, 5.2, _mescola(self.t[0], 0.14))
        self._rett(s, 0.9, 2.75, 1.1, 0.09, self.t[3])
        alto = self._titolo(s, titolo, 0.9, 3.0, 9.5, 1.5, "#FFFFFF", 44, 24, "top")
        if sottotitolo:
            self._scritta(s, [str(sottotitolo)], 0.9, 3.15 + alto, 9.0, 1.2, 19, 14, _mescola(self.t[2], 0.1))
        return self

    def punti(self, titolo, punti, immagine=None, note=""):
        """Da 2 a 6 punti; con un'immagine a destra se c'è."""
        s = self._base(titolo, note)
        con = bool(immagine and _os.path.exists(str(immagine)))
        punti, w = _lista(punti), 6.6 if con else 11.4
        pt = _sta(punti, w * 72 - 34, 4.75 * 72, 28 if len(punti) <= 4 else 24, 13, 0.6)
        nudo = self._alto(punti, pt, w - 0.45)  # lo spazio che avanza si divide tra un punto e l'altro, così la diapositiva è piena
        dopo = min(1.5, max(0.45, (4.3 - nudo) * 72 / pt / max(1, len(punti) - 1)))
        self._scritta(s, punti, 0.8, 1.85, w, 4.85, pt, min(pt, 13), "#2B3440", "top", dopo=dopo if self._alto(punti, pt, w - 0.45, dopo) < 4.85 else 0.45, punti=True)
        if con:
            self._foto(s, immagine, 7.9, 1.8, 4.65, 4.9)
        return self

    def numeri(self, titolo, voci, note=""):
        """I numeri grandi: [("Pianeti", "8", "attorno al Sole"), …] (da 2 a 4)"""
        s, voci = self._base(titolo, note), [tuple(v) for v in voci][:4]
        n = len(voci)
        w = (11.7 - 0.35 * (n - 1)) / n
        pt = max(18, min(54, *((w - 0.75) * 72 / max(1.0, _larga(_cella(v[1]), 1, True)) for v in voci)))  # su una riga sola
        for i, v in enumerate(voci):
            x = 0.8 + i * (w + 0.35)
            self._rett(s, x, 2.15, w, 3.6, self.t[2], 0.12)
            self._rett(s, x + 0.35, 2.5, 0.7, 0.07, self.t[3])
            self._scritta(s, [_cella(v[1])], x + 0.35, 2.7, w - 0.6, 1.1, pt, pt, self.t[0], "centro", True)
            self._scritta(s, [str(v[0])], x + 0.35, 3.85, w - 0.6, 0.6, 20, 12, self.t[1], "top", True)
            if len(v) > 2 and v[2]:
                self._scritta(s, [str(v[2])], x + 0.35, 4.45, w - 0.6, 1.1, 16, 11, "#5B6672")
        return self

    def carte(self, titolo, voci, note=""):
        """Riquadri con icona, titolo e testo: [("🌞", "Il Sole", "Una stella che…"), …] (da 2 a 6)"""
        s, voci = self._base(titolo, note), [tuple(v) if len(v) > 2 else ("", *v) for v in voci][:6]
        n = len(voci)
        colonne = n if n <= 3 else 2 if n == 4 else 3
        righe = _math.ceil(n / colonne)
        w, h = (11.7 - 0.3 * (colonne - 1)) / colonne, (4.95 - 0.3 * (righe - 1)) / righe
        icone, una = any(v[0] for v in voci), righe == 1
        lato = 0 if una or not icone else 0.95  # con più file l'icona sta di fianco
        testa = 0.35 + (0.95 if una and icone else 0)
        pt = min(_sta([str(v[2])], (w - 0.7 - lato) * 72, (h - testa - 0.95) * 72, 22 if una else 17, 11, 0) for v in voci)
        serve = testa + 0.62 + max(self._alto([str(v[2])], pt, w - 0.7 - lato) for v in voci) + 0.4
        h = min(h, max(serve, 3.3 if una else 1.7))
        y0 = 1.8 + max(0, 4.95 - h * righe - 0.3 * (righe - 1)) * 0.35
        pt_t = min(_sta([str(v[1])], (w - 0.7 - lato) * 72, 0.5 * 72, 22 if una else 19, 12, 0, True) for v in voci)
        for i, v in enumerate(voci):
            x, y = 0.8 + (i % colonne) * (w + 0.3), y0 + (i // colonne) * (h + 0.3)
            self._rett(s, x, y, w, h, self.t[2], 0.12)
            if v[0]:
                self._scritta(s, [str(v[0])], x + 0.32, y + 0.3, 1.0, 0.8, 38 if una else 32, 20, self.t[0])
            self._scritta(s, [str(v[1])], x + 0.35 + lato, y + testa, w - 0.7 - lato, 0.5, pt_t, pt_t, self.t[1], "top", True)
            self._scritta(s, [str(v[2])], x + 0.35 + lato, y + testa + 0.58, w - 0.7 - lato, max(0.4, h - testa - 0.75), pt, pt, "#3A444F")
        return self

    def passi(self, titolo, voci, note=""):
        """Fasi in ordine o una linea del tempo: [("1957", "Sputnik, il primo satellite"), …] (da 3 a 6)"""
        s, voci = self._base(titolo, note), [(str(v[0]), str(v[1])) if not isinstance(v, str) else (v, "") for v in voci][:6]
        n = len(voci)
        w = 11.7 / n
        pt_t = min(_sta([a], (w - 0.25) * 72, 0.95 * 72, 24, 11, 0, True) for a, _ in voci)
        pt = min(_sta([b], (w - 0.3) * 72, 2.3 * 72, 19, 10.5, 0) for _, b in voci)
        alto = max(self._alto([a], pt_t, w - 0.25, 0, True) for a, _ in voci)
        y = 2.2 + max(0, 4.4 - 1.35 - alto - max(self._alto([b], pt, w - 0.3) for _, b in voci)) * 0.35
        self._rett(s, 0.8 + w / 2, y + 0.42, 11.7 - w, 0.06, _mescola(self.t[0], 0.55))
        for i, (a, b) in enumerate(voci):
            x = 0.8 + i * w
            f = self._forma(s, "OVAL", x + w / 2 - 0.45, y, 0.9, 0.9, self.t[0] if i % 2 == 0 else self.t[4][2])
            self._riempi(f.text_frame, [str(i + 1)], 22, "#FFFFFF", True, "centro", 0, "centro")
            self._scritta(s, [a], x + 0.12, y + 1.1, w - 0.24, alto + 0.1, pt_t, pt_t, self.t[1], "top", True, "centro")
            if b:
                self._scritta(s, [b], x + 0.15, y + 1.25 + alto, w - 0.3, 2.3, pt, pt, "#3A444F", "top", False, "centro")
        return self

    def confronto(self, titolo, sinistra, destra, note=""):
        """Due colonne: ("Vantaggi", ["…"]), ("Svantaggi", ["…"])"""
        s = self._base(titolo, note)
        lati = [(str(a), _lista(b)) for a, b in (sinistra, destra)]
        pt = min(_sta(v, 4.75 * 72, 3.55 * 72, 24, 12, 0.6) for _, v in lati)
        alto = min(4.95, max(3.6, 1.5 + max(self._alto(v, pt, 4.7, 0.6) for _, v in lati)))
        for i, (nome, voci) in enumerate(lati):
            x, col = 0.8 + i * 6.0, (self.t[0], self.t[4][2])[i]
            self._rett(s, x, 1.8, 5.7, alto, self.t[2], 0.12)
            self._rett(s, x, 1.8, 5.7, 0.8, col, 0.12)
            self._rett(s, x, 2.3, 5.7, 0.3, col)
            self._scritta(s, [nome], x + 0.35, 1.85, 5.0, 0.7, 20, 13, "#FFFFFF", "centro", True)
            self._scritta(s, voci, x + 0.35, 2.9, 5.05, alto - 1.3, pt, pt, "#2B3440", dopo=0.6, punti=True)
        return self

    def grafico(self, titolo, tipo, etichette, valori, unita="", commento="", note=""):
        """Un grafico vero di PowerPoint (si modifica con un doppio clic). tipo: colonne, barre, linee, area, torta."""
        from pptx.chart.data import CategoryChartData
        from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
        from pptx.util import Inches, Pt

        s, serie = self._base(titolo, note), _serie(valori)
        una, etichette = len(serie) == 1, [str(e) for e in etichette]
        tipi = {"barre": XL_CHART_TYPE.BAR_CLUSTERED, "linee": XL_CHART_TYPE.LINE_MARKERS, "area": XL_CHART_TYPE.AREA, "torta": XL_CHART_TYPE.DOUGHNUT}
        if tipo == "torta":  # le percentuali stanno nella legenda: sulle fette piccole si accavallerebbero
            v = [0 if _math.isnan(x) else max(0, x) for x in next(iter(serie.values()))]
            coppie = sorted(zip(v, etichette), reverse=True)
            coppie = coppie if len(coppie) <= 7 else coppie[:6] + [(sum(x for x, _ in coppie[6:]), "Altro")]
            etichette = [f"{e}   {percento(x / (sum(v) or 1), 1).replace(',0%', '%')}" for x, e in coppie]
            serie = {"": [x for x, _ in coppie]}
        massimo = max((x for v in serie.values() for x in v if not _math.isnan(x)), default=1) or 1
        d = CategoryChartData(number_format="General")
        d.categories = etichette
        for k, v in serie.items():
            d.add_series(k or titolo, [None if _math.isnan(x) else x for x in v])
        largo = 8.0 if commento else 11.7
        ch = s.shapes.add_chart(tipi.get(tipo, XL_CHART_TYPE.COLUMN_CLUSTERED), Inches(0.8), Inches(1.75), Inches(largo), Inches(5.0), d).chart
        ch.font.size, ch.font.name, ch.font.color.rgb = Pt(13), CARATTERE, self._rgb("#3A444F")
        ch.has_title = False
        ch.has_legend = tipo == "torta" or not una
        if ch.has_legend:
            ch.legend.position, ch.legend.include_in_layout = (XL_LEGEND_POSITION.RIGHT if tipo == "torta" else XL_LEGEND_POSITION.TOP), False
        pl = ch.plots[0]
        interi = all(float(x).is_integer() for v in serie.values() for x in v if not _math.isnan(x))
        forma = ("#,##0" if interi else "#,##0.0") + (f'" {unita}"' if unita and unita != "%" else '"%"' if unita else "")
        colori = self.t[4]
        if tipo == "torta":
            for i in range(len(etichette)):
                q = pl.series[0].points[i].format
                q.fill.solid()
                q.fill.fore_color.rgb = self._rgb(colori[i % len(colori)])
            ch.legend.font.size = Pt(18 if len(etichette) <= 5 else 16)
        else:
            for i, q in enumerate(pl.series):
                if tipo == "linee":
                    q.format.line.color.rgb, q.format.line.width, q.smooth = self._rgb(colori[i % len(colori)]), Pt(3), False
                    q.marker.format.fill.solid()
                    q.marker.format.fill.fore_color.rgb = self._rgb(colori[i % len(colori)])
                    q.marker.format.line.color.rgb, q.marker.size = self._rgb("#FFFFFF"), 9
                else:
                    q.format.fill.solid()
                    q.format.fill.fore_color.rgb = self._rgb(colori[i % len(colori)])
            if tipo in ("colonne", "barre") or tipo not in tipi:
                pl.gap_width, pl.overlap = 55, -8 if not una else 0
            if len(etichette) * len(serie) <= 18 and tipo != "area":
                pl.has_data_labels = True
                pl.data_labels.number_format, pl.data_labels.number_format_is_linked, pl.data_labels.font.size = forma, False, Pt(12)
                pl.data_labels.position = XL_LABEL_POSITION.ABOVE if tipo == "linee" else XL_LABEL_POSITION.OUTSIDE_END
            v = ch.value_axis
            v.has_major_gridlines, v.tick_labels.number_format, v.tick_labels.number_format_is_linked = True, forma, False
            v.format.line.fill.background()
            v.major_gridlines.format.line.color.rgb, v.tick_labels.font.size = self._rgb("#E3E7EB"), Pt(12)
            passo = _passo(massimo / 5)
            if min((x for q in serie.values() for x in q if not _math.isnan(x)), default=0) >= 0 and massimo > 0:
                v.minimum_scale, v.major_unit, v.maximum_scale = 0, passo, massimo * 1.18 if tipo == "barre" else passo * _math.ceil(massimo * 1.06 / passo)
            if tipo == "barre":
                ch.category_axis.reverse_order = True
                v.visible, v.has_major_gridlines = False, False
            ch.category_axis.format.line.color.rgb = self._rgb("#C9D0D7")
            ch.category_axis.has_major_gridlines = False
        if commento:
            self._rett(s, 9.15, 2.0, 3.35, 4.5, self.t[2], 0.12)
            self._rett(s, 9.45, 2.3, 0.7, 0.07, self.t[3])
            self._scritta(s, [x for x in str(commento).split("\n") if x.strip()], 9.45, 2.55, 2.8, 3.7, 22, 12, self.t[1], dopo=0.7)
        return self

    def tabella(self, titolo, intestazioni, righe, formati=None, note=""):
        from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
        from pptx.util import Emu, Inches, Pt

        s = self._base(titolo, note)
        finta = Documento("").tabella(intestazioni, righe, formati=formati).blocchi[-1]
        _, teste, testi, _, destra, larghe, _ = finta
        testi = testi[:12]
        n = len(testi) + 1
        alta = min(0.62, 4.9 / n)
        pt = 16
        while pt > 10 and any(_righe(x, pt, 11.7 * 72 * larghe[i] / sum(larghe) - 18, k == 0) * pt * 1.25 + 8 > alta * 72 for k, r in enumerate([teste] + testi) for i, x in enumerate(r)):
            pt -= 0.5
        t = s.shapes.add_table(n, len(teste), Inches(0.8), Inches(1.8), Inches(11.7), Inches(alta * n)).table
        t._tbl.tblPr.set("bandRow", "0")
        for i, q in enumerate(larghe):
            t.columns[i].width = Emu(int(Inches(11.7) * q / sum(larghe)))
        for k, r in enumerate([teste] + testi):
            t.rows[k].height = Inches(alta)
            for i, x in enumerate(r):
                c = t.cell(k, i)
                c.fill.solid()
                c.fill.fore_color.rgb = self._rgb(self.t[0] if k == 0 else self.t[2] if k % 2 == 0 else "#FFFFFF")
                self._riempi(c.text_frame, [x], pt, "#FFFFFF" if k == 0 else "#2B3440", k == 0, "destra" if destra[i] else "sinistra", 0)
                c.vertical_anchor, c.margin_left, c.margin_right = MSO_ANCHOR.MIDDLE, Inches(0.12), Inches(0.12)
                c.margin_top = c.margin_bottom = Inches(0.03)
        return self

    def immagine(self, titolo, percorso, testo="", note=""):
        """L'immagine grande, con una didascalia sotto."""
        if not percorso or not _os.path.exists(str(percorso)):
            return self.punti(titolo, [testo], note=note) if testo else self
        from PIL import Image
        from pptx.util import Inches

        s = self._base(titolo, note)
        with Image.open(percorso) as im:
            r = im.width / im.height
        h = 4.35 if testo else 5.0
        w = min(11.7, h * r)
        s.shapes.add_picture(str(percorso), Inches(0.8 + (11.7 - w) / 2), Inches(1.75), Inches(w), Inches(w / r))
        if testo:
            self._scritta(s, [str(testo)], 0.8, 6.2, 11.7, 0.6, 16, 11, "#5B6672", "centro", allinea="centro")
        return self

    def citazione(self, testo, autore="", note=""):
        s = self._nuova("citazione", note)
        self._rett(s, 0, 0, 13.333, 7.5, self.t[2])
        self._scritta(s, ["“"], 0.9, 0.7, 2, 1.6, 120, 120, self.t[3], "top", True)
        self._titolo(s, str(testo).strip(VIRGOLETTE), 1.6, 2.1, 10.1, 3.2, self.t[1], 34, 18, "centro")
        if autore:
            self._scritta(s, [f"— {autore}"], 1.6, 5.5, 10.1, 0.6, 18, 13, self.t[0])
        return self

    def fine(self, titolo="Grazie", testo="", note=""):
        s = self._nuova("fine", note)
        self._rett(s, 0, 0, 13.333, 7.5, self.t[1])
        for x, y, d, col in ((-1.6, 4.4, 5.0, self.t[0]), (11.2, -1.2, 3.8, _mescola(self.t[0], 0.2)), (2.9, 6.3, 0.9, self.t[3])):
            self._forma(s, "OVAL", x, y, d, d, col)
        self._titolo(s, titolo, 1.6, 2.6, 10.1, 1.4, "#FFFFFF", 48, 28, "centro", "centro")
        if testo:
            self._scritta(s, [x for x in str(testo).split("\n") if x.strip()], 2.6, 4.1, 8.1, 1.6, 20, 13, _mescola(self.t[2], 0.1), allinea="centro")
        return self

    def salva(self, nome):
        nome = _nome(nome, ".pptx")
        for s in self.p.slides:  # la transizione va dopo il contenuto, prima dei tempi
            for tr in s.element.findall("{http://schemas.openxmlformats.org/presentationml/2006/main}transition"):
                s.element.remove(tr)
                dopo = s.element.find("{http://schemas.openxmlformats.org/presentationml/2006/main}clrMapOvr")
                dopo.addnext(tr) if dopo is not None else s.element.append(tr)
        self.p.save(nome)
        return nome


# --- Excel ----------------------------------------------------------------------------------------------------------------------------------------------
_FUNZIONI = {"SOMMA": "SUM", "SE": "IF", "MEDIA": "AVERAGE", "CONTA.SE": "COUNTIF", "CONTA.PIÙ.SE": "COUNTIFS", "SOMMA.SE": "SUMIF", "SOMMA.PIÙ.SE": "SUMIFS", "CERCA.VERT": "VLOOKUP", "CERCA.ORIZZ": "HLOOKUP",
             "CONTA.NUMERI": "COUNT", "CONTA.VALORI": "COUNTA", "CONTA.VUOTE": "COUNTBLANK", "ARROTONDA": "ROUND", "ARROTONDA.PER.ECC": "ROUNDUP", "ARROTONDA.PER.DIF": "ROUNDDOWN", "OGGI": "TODAY", "ADESSO": "NOW",
             "ANNO": "YEAR", "MESE": "MONTH", "GIORNO": "DAY", "GIORNO.SETTIMANA": "WEEKDAY", "DATA": "DATE", "SE.ERRORE": "IFERROR", "E": "AND", "O": "OR", "NON": "NOT", "INDICE": "INDEX", "CONFRONTA": "MATCH",
             "MEDIA.SE": "AVERAGEIF", "MEDIA.PIÙ.SE": "AVERAGEIFS", "TESTO": "TEXT", "CONCATENA": "CONCATENATE", "SINISTRA": "LEFT", "DESTRA": "RIGHT", "STRINGA.ESTRAI": "MID", "LUNGHEZZA": "LEN", "MAIUSC": "UPPER",
             "MINUSC": "LOWER", "MATR.SOMMA.PRODOTTO": "SUMPRODUCT", "RATA": "PMT", "FINE.MESE": "EOMONTH", "DATA.MESE": "EDATE", "GIORNI.LAVORATIVI.TOT": "NETWORKDAYS", "VAL.VUOTO": "ISBLANK", "ASS": "ABS", "INT": "INT",
             "RESTO": "MOD", "RADQ": "SQRT", "GRANDE": "LARGE", "PICCOLO": "SMALL", "RANGO": "RANK", "INDIRETTO": "INDIRECT", "SCARTO": "OFFSET", "ORA": "HOUR", "MINUTO": "MINUTE", "SCEGLI": "CHOOSE"}


def _formula(f):
    """Le formule in un file si scrivono in inglese e con le virgole: quelle all'italiana si traducono."""
    f, fuori = str(f).strip(), []
    f = f if f.startswith("=") else "=" + f
    for i, p in enumerate(_re.split(r'("(?:[^"]|"")*")', f)):
        if i % 2 == 0:
            p = _re.sub(r"(?<![\w.!'$])([A-ZÀÈÌÒÙ][A-ZÀÈÌÒÙ.]*)(?=\()", lambda m: _FUNZIONI.get(m.group(1), m.group(1)), p, flags=0)
            p = p.replace(";", ",")
        fuori.append(p)
    return "".join(fuori)


_FORMATI = {"euro": '#,##0.00 "€"', "numero": "#,##0.##", "intero": "#,##0", "percento": "0.0%", "percentuale": "0.0%", "data": "dd/mm/yyyy", "ora": "hh:mm", "mese": "mmmm yyyy", "testo": "General"}
_LARGHE = {"euro": 14, "numero": 12, "intero": 10, "percento": 11, "data": 13, "ora": 9, "mese": 17, "scelta": 18, "testo": 24, "spunta": 9}


@_tollera
class _Foglio:
    def __init__(self, cartella, nome, colonne, righe, vuote, totali, titolo, nota):
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter as lettera
        from openpyxl.worksheet.datavalidation import DataValidation
        from openpyxl.worksheet.table import Table, TableStyleInfo

        self.x, self.nome = cartella, cartella._libero(nome)
        primario, scuro, chiaro, accento, _ = cartella.t
        w = self.w = cartella._pagina(self.nome)
        self.colonne = []
        for c in colonne:
            c = (c, "") if isinstance(c, str) else tuple(c)
            tipo = str(c[1] if len(c) > 1 else "" or "").lower()
            self.colonne.append({"nome": str(c[0]), "tipo": tipo, "scelte": list(c[2]) if tipo == "scelta" and len(c) > 2 else None,
                                 "formula": next((str(q) for q in c[1:] if isinstance(q, str) and q.startswith("=")), "")})
        righe = [list(r.values()) if isinstance(r, dict) else list(r) for r in (righe or [])]
        for i, c in enumerate(self.colonne):  # il tipo, se non è detto, si capisce dai dati
            if c["tipo"].startswith("="):
                c["tipo"] = ""
            if not c["tipo"]:
                v = [r[i] for r in righe if i < len(r) and r[i] not in ("", None)]
                c["tipo"] = ("data" if v and all(isinstance(q, (_dt.date, _dt.datetime)) for q in v) else "euro" if _re.search(r"€|import|prezz|cost|spes|total|incass|ricav", c["nome"], _re.I) and (c["formula"] or (v and all(isinstance(q, (int, float)) for q in v)))
                             else "numero" if c["formula"] or (v and all(isinstance(q, (int, float)) for q in v)) else "testo")
        n = len(self.colonne)
        w["A1"] = str(titolo or self.nome)
        w["A1"].font = Font(name=FORTE, size=18, color=scuro[1:])
        w.row_dimensions[1].height = 32
        w["A2"] = str(nota or "")
        w["A2"].font = Font(name=CARATTERE, size=10, color="6B7580")
        self.testa, self.prima = 4, 5
        self.vuote = max(0, int(vuote))
        self.ultima = self.prima + max(1, len(righe) + self.vuote) - 1
        filo = Side(style="thin", color="E3E7EB")
        for i, c in enumerate(self.colonne, 1):
            q = w.cell(self.testa, i, c["nome"])
            q.font, q.fill = Font(name=FORTE, size=11, color="FFFFFF"), PatternFill("solid", fgColor=primario[1:])
            q.alignment = Alignment(horizontal="right" if c["tipo"] in ("euro", "numero", "intero", "percento") else "left", vertical="center", wrap_text=True, indent=1)
            c["lettera"] = lettera(i)
        w.row_dimensions[self.testa].height = 26
        for k in range(self.prima, self.ultima + 1):
            r = righe[k - self.prima] if k - self.prima < len(righe) else []
            for i, c in enumerate(self.colonne, 1):
                q = w.cell(k, i)
                v = r[i - 1] if i - 1 < len(r) else None
                if hasattr(v, "item") and not isinstance(v, str):
                    v = v.item()
                if c["formula"] and v in (None, ""):
                    f = _re.sub(r"\[([^\[\]]+)\]", lambda m: self._col(m.group(1)) + str(k), c["formula"])
                    if k - self.prima >= len(righe):  # nelle righe ancora vuote non si vedono gli zeri
                        usate = [x for x in self.colonne if f"[{x['nome']}]" in c["formula"] and not x["formula"]]
                        f = f'=IF(COUNTA({",".join(x["lettera"] + str(k) for x in usate)})=0,"",{_formula(f)[1:]})' if usate else f
                    v = _formula(f)
                elif isinstance(v, str) and v.startswith("="):
                    v = _formula(v)
                elif c["tipo"] == "data" and isinstance(v, str):
                    m = _re.fullmatch(r"\s*(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\s*|\s*(\d{4})-(\d\d)-(\d\d)\s*", v)
                    v = _dt.date(int(m[3]), int(m[2]), int(m[1])) if m and m[1] else _dt.date(int(m[4]), int(m[5]), int(m[6])) if m else v
                q.value = v
                q.number_format = _FORMATI.get(c["tipo"], "General")
                q.font, q.border = Font(name=CARATTERE, size=10.5, color="2B3440"), Border(bottom=filo)
                q.alignment = Alignment(vertical="center", horizontal="right" if c["tipo"] in ("euro", "numero", "intero", "percento") else "center" if c["tipo"] == "spunta" else "left", wrap_text=c["tipo"] == "testo", indent=0 if c["tipo"] == "spunta" else 1)
        for i, c in enumerate(self.colonne, 1):
            zona = f"{c['lettera']}{self.prima}:{c['lettera']}{self.ultima}"
            lungo = max([len(c["nome"]) + 3] + [len(_cella(r[i - 1], c["tipo"])) + 2 for r in righe[:300] if i - 1 < len(r)])
            w.column_dimensions[c["lettera"]].width = min(max(lungo * 1.08 + 2, _LARGHE.get(c["tipo"], 12) if self.vuote else 9), 46)
            if c["scelte"]:
                testo = ",".join(str(s) for s in c["scelte"])
                if len(testo) > 250 or any(q in str(s) for s in c["scelte"] for q in ',"'):  # l'elenco corto sta nella regola; quello lungo, o con le virgole nei nomi, in un foglio a parte
                    testo = cartella._elenco(c["nome"], c["scelte"])
                    d = DataValidation(type="list", formula1=testo, allow_blank=True)
                else:
                    d = DataValidation(type="list", formula1=f'"{testo}"', allow_blank=True)
                d.errorTitle, d.error, d.errorStyle = "Valore non in elenco", "Scegli una voce dalla tendina.", "warning"
            elif c["tipo"] == "data":
                d = DataValidation(type="date", operator="greaterThan", formula1="1", allow_blank=True)
                d.errorTitle, d.error = "Data non valida", "Scrivi la data così: 31/12/2026"
            elif c["tipo"] in ("euro", "numero", "intero", "percento") and not c["formula"]:
                d = DataValidation(type="decimal", operator="between", formula1="-1000000000", formula2="1000000000", allow_blank=True)
                d.errorTitle, d.error = "Serve un numero", "Qui ci va un numero, senza lettere."
            else:
                continue
            w.add_data_validation(d)
            d.add(zona)
        if n and len({c["nome"].lower() for c in self.colonne}) == n:
            t = Table(displayName=cartella._nome_tabella(self.nome), ref=f"A{self.testa}:{lettera(n)}{self.ultima}")
            t.tableStyleInfo = TableStyleInfo(name="TableStyleLight1", showRowStripes=False)
            w.add_table(t)
        if nota and n:
            larga = sum(w.column_dimensions[c["lettera"]].width for c in self.colonne)
            if n > 1:
                w.merge_cells(start_row=2, end_row=2, start_column=1, end_column=n)
            w["A2"].alignment = Alignment(wrap_text=True, vertical="top")
            w.row_dimensions[2].height = 15 * max(1, _math.ceil(len(str(nota)) * 0.98 / max(larga, 10))) + 2
        w.freeze_panes = f"A{self.prima}"
        if totali:  # in alto, accanto al titolo: restano visibili anche scorrendo, e le righe nuove sono già contate
            da_sommare = {self.colonne[i]["lettera"] for i in _da_sommare([c["nome"] for c in self.colonne], [c["tipo"] for c in self.colonne])}
            somme = [c for c in self.colonne if (c["lettera"] in da_sommare if totali is True else c["nome"] in totali)]
            for c in somme:
                q = w[f"{c['lettera']}3"]
                q.value = f"=SUBTOTAL(109,{c['lettera']}{self.prima}:{c['lettera']}{self.ultima})"
                q.number_format, q.font = _FORMATI.get(c["tipo"], "General"), Font(name=FORTE, size=11, color=primario[1:])
                q.alignment, q.fill = Alignment(horizontal="right", indent=1), PatternFill("solid", fgColor=chiaro[1:])
            if somme and not somme[0]["lettera"] == "A":
                w["A3"], w["A3"].alignment = "Totale", Alignment(indent=1)
                w["A3"].font = Font(name=FORTE, size=11, color=primario[1:])
        w.sheet_view.showGridLines = False
        w.page_setup.orientation, w.page_setup.paperSize, w.page_setup.fitToWidth, w.page_setup.fitToHeight = ("landscape" if n > 6 else "portrait"), 9, 1, 0
        w.sheet_properties.pageSetUpPr.fitToPage = True
        w.print_title_rows = f"{self.testa}:{self.testa}"
        w.print_area = f"A1:{lettera(n)}{self.prima + max(len(righe), min(self.vuote, 25)) - 1 if righe or self.vuote else self.ultima}"
        w.sheet_properties.tabColor = primario[1:]
        self._libera = 0

    def _col(self, nome):
        n = nome.strip().lower()
        c = next((c for c in self.colonne if c["nome"].lower() == n), None) or next((c for c in self.colonne if n in c["nome"].lower()), None)
        if not c:
            raise ValueError(f"nel foglio «{self.nome}» non c'è la colonna «{nome}»: ci sono {[c['nome'] for c in self.colonne]}")
        return c["lettera"]

    def zona(self, colonna, assoluta=True):
        """Le celle di una colonna, da usare in una formula di un altro foglio: zona("Importo") → 'Spese'!$D$5:$D$204"""
        c = self._col(colonna)
        return f"'{self.nome}'!${c}${self.prima}:${c}${self.ultima}"

    def grafico(self, tipo, titolo, etichette, valori, posizione=None, unita=""):
        """Un grafico di Excel con i dati del foglio. etichette e valori sono nomi di colonne: grafico("colonne", "Spese", "Mese", ["Uscite"])"""
        from openpyxl.chart import Reference, Series

        g = self.x._grafico(tipo, titolo, unita)
        valori = [valori] if isinstance(valori, str) else list(valori)
        from openpyxl.utils import column_index_from_string as indice

        fine = self.ultima - self.vuote if self.ultima - self.vuote >= self.prima else self.ultima
        for i, v in enumerate(valori):
            k = indice(self._col(v))
            g.append(Series(Reference(self.w, min_col=k, min_row=self.prima, max_row=fine), title=v))
        g.set_categories(Reference(self.w, min_col=indice(self._col(etichette)), min_row=self.prima, max_row=fine))
        self.x._colora(g, tipo, len(valori), fine - self.prima + 1)
        from openpyxl.utils import get_column_letter as lettera

        self.w.add_chart(g, posizione or f"{lettera(len(self.colonne) + 2)}{4 + self._libera}")
        self._libera += 19
        return self


@_tollera
class Cartella:
    """Un file Excel: fogli con tabelle, tendine, formule vere, riepiloghi e grafici che si aggiornano da soli."""

    def __init__(self, titolo="", tema="blu"):
        from openpyxl import Workbook

        self.libro, self.t, self.titolo_ = Workbook(), _tema(tema), str(titolo or "")
        self.libro.remove(self.libro.active)
        self.libro.properties.title, self.libro.properties.creator = self.titolo_, ""
        self._elenchi = None

    @property
    def w(self):
        """Il libro di openpyxl, per quello che qui non c'è."""
        return self.libro

    def _libero(self, nome):
        n = _re.sub(r"[\\/*?:\[\]']", " ", str(nome)).strip()[:31] or "Foglio"
        k, base = 2, n
        while n.lower() in {s.lower() for s in self.libro.sheetnames}:
            n, k = f"{base[:28]} {k}", k + 1
        return n

    def _pagina(self, nome):
        return self.libro.create_sheet(nome)

    def _nome_tabella(self, nome):
        import unicodedata

        n = "T_" + _re.sub(r"\W+", "_", unicodedata.normalize("NFD", nome).encode("ascii", "ignore").decode()).strip("_")
        usati = {t for w in self.libro.worksheets for t in w.tables}
        k, base = 2, n
        while n in usati:
            n, k = f"{base}_{k}", k + 1
        return n

    def _elenco(self, nome, voci):
        from openpyxl.utils import get_column_letter as lettera

        if self._elenchi is None:
            self._elenchi = self.libro.create_sheet("Elenchi")
            self._elenchi.sheet_state = "hidden"
        c = 1 + (self._elenchi.max_column if self._elenchi["A1"].value else 0)
        self._elenchi.cell(1, c, nome)
        for i, v in enumerate(voci, 2):
            self._elenchi.cell(i, c, v)
        return f"Elenchi!${lettera(c)}$2:${lettera(c)}${len(voci) + 1}"

    def foglio(self, nome, colonne, righe=None, vuote=0, totali=False, titolo="", nota=""):
        """colonne: ("Nome", "tipo") con tipo testo, numero, intero, euro, percento, data, ora, scelta (terzo valore: le voci) o ("Totale", "euro", "=[Quantità]*[Prezzo]").
        vuote: righe pronte da riempire. totali: True somma le colonne di numeri, in alto."""
        return _Foglio(self, nome, colonne, righe, vuote, totali, titolo, nota)

    def _grafico(self, tipo, titolo, unita=""):
        from openpyxl.chart import AreaChart, BarChart, DoughnutChart, LineChart

        g = {"linee": LineChart, "area": AreaChart, "torta": DoughnutChart}.get(tipo, BarChart)()
        if isinstance(g, BarChart):
            g.type, g.gapWidth = ("bar" if tipo == "barre" else "col"), 55
        g.title, g.height, g.width, g.style = str(titolo), 9, 17, 2
        return g

    def _colora(self, g, tipo, serie, punti):
        from openpyxl.chart.label import DataLabelList
        from openpyxl.chart.layout import Layout, ManualLayout
        from openpyxl.chart.series import DataPoint
        from openpyxl.chart.shapes import GraphicalProperties
        from openpyxl.chart.text import RichText
        from openpyxl.drawing.line import LineProperties
        from openpyxl.drawing.text import CharacterProperties, Font as F, Paragraph, ParagraphProperties

        def scritta(pt, colore="3A444F", forte=False):
            return CharacterProperties(sz=int(pt * 100), b=forte, solidFill=colore, latin=F(typeface=CARATTERE))

        colori = [c[1:] for c in self.t[4]]
        if tipo == "torta":
            g.holeSize = 58
            s = g.series[0]
            s.dPt = [DataPoint(idx=i, spPr=GraphicalProperties(solidFill=colori[i % len(colori)], ln=LineProperties(solidFill="FFFFFF", w=19050))) for i in range(punti)]
            g.dataLabels = DataLabelList(showPercent=True, showVal=False, showSerName=False, showCatName=False, showLegendKey=False, showLeaderLines=False)
            g.dataLabels.txPr = RichText(p=[Paragraph(pPr=ParagraphProperties(defRPr=scritta(10, "FFFFFF", True)), endParaRPr=scritta(10))])
            g.legend.position = "r"
        else:
            for i, s in enumerate(g.series):
                if tipo == "linee":
                    s.graphicalProperties = GraphicalProperties(ln=LineProperties(solidFill=colori[i % len(colori)], w=31750))
                    s.marker.symbol, s.marker.size, s.smooth = "circle", 7, False
                    s.marker.graphicalProperties = GraphicalProperties(solidFill=colori[i % len(colori)], ln=LineProperties(solidFill="FFFFFF"))
                else:
                    s.graphicalProperties = GraphicalProperties(solidFill=colori[i % len(colori)], ln=LineProperties(noFill=True))
            for a in (g.x_axis, g.y_axis):
                a.delete, a.title = False, None
                a.txPr = RichText(p=[Paragraph(pPr=ParagraphProperties(defRPr=scritta(9.5)), endParaRPr=scritta(9.5))])
            g.y_axis.majorGridlines.spPr = GraphicalProperties(ln=LineProperties(solidFill="E3E7EB"))
            g.y_axis.spPr = GraphicalProperties(ln=LineProperties(noFill=True))
            g.x_axis.spPr = GraphicalProperties(ln=LineProperties(solidFill="C9D0D7"))
            g.y_axis.number_format, g.y_axis.majorTickMark, g.x_axis.majorTickMark = "#,##0", "none", "none"
            if tipo == "barre":
                g.x_axis.scaling.orientation = "maxMin"
            if serie == 1:
                g.legend = None
            else:
                g.legend.position = "b"
        g.title.tx.rich.p[0].pPr = ParagraphProperties(defRPr=scritta(13, self.t[1][1:], True))
        for r in g.title.tx.rich.p[0].r:
            r.rPr = scritta(13, self.t[1][1:], True)
        g.title.overlay = False
        g.graphical_properties = GraphicalProperties(solidFill="FFFFFF", ln=LineProperties(solidFill="E3E7EB"))

    def riepilogo(self, foglio, righe, valore=None, mesi=None, anno=None, nome="Riepilogo", titolo="", grafico="colonne", voci=None, unita="", numeri=None, primo=True):
        """Il cruscotto: somma «valore» per ogni voce della colonna «righe» (e per mese se «mesi» è una colonna di date), con formule che si aggiornano da sole.
        numeri: altri conti in alto, [("Media al mese", "=AVERAGE(…)", "euro")]. Senza «valore» conta le righe."""
        from openpyxl.chart import Reference, Series
        from openpyxl.formatting.rule import DataBarRule
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter as lettera

        primario, scuro, chiaro, accento, _ = self.t
        c = next(q for q in foglio.colonne if q["lettera"] == foglio._col(righe))
        if voci is None:
            voci = c["scelte"] or list(dict.fromkeys(str(foglio.w[f"{c['lettera']}{k}"].value) for k in range(foglio.prima, foglio.ultima + 1) if foglio.w[f"{c['lettera']}{k}"].value not in (None, "")))
        voci = [str(v) for v in voci] or ["(nessuna)"]
        tipo_v = next(q for q in foglio.colonne if q["lettera"] == foglio._col(valore))["tipo"] if valore else "intero"
        f = _FORMATI.get(tipo_v, "#,##0")
        w = self._pagina(self._libero(nome))
        if primo:
            self.libro.move_sheet(w, -(len(self.libro.sheetnames) - 1))
        w.sheet_view.showGridLines = False
        w["A1"] = titolo or (self.titolo_ if primo else "") or nome
        w["A1"].font = Font(name=FORTE, size=20, color=scuro[1:])
        w.row_dimensions[1].height = 34
        testo = Font(name=CARATTERE, size=10.5, color="2B3440")
        zv, zr = foglio.zona(valore) if valore else "", foglio.zona(righe)
        r0 = 7
        if mesi:
            w["A2"], w["B2"] = "Anno", anno or _dt.date.today().year
            w["B2"].font, w["A2"].font = Font(name=FORTE, size=12, color=primario[1:]), Font(name=CARATTERE, size=10, color="6B7580")
            w["B2"].fill, w["B2"].border = PatternFill("solid", fgColor=chiaro[1:]), Border(*(Side(style="thin", color=primario[1:]),) * 4)
            w["B2"].alignment, w["C2"] = Alignment(horizontal="center"), "← cambia l'anno e si aggiorna tutto"
            w["C2"].font = Font(name=CARATTERE, size=9, italic=True, color="8A949E")
            colonne = [m[:3].capitalize() for m in MESI] + ["Totale"]
        else:
            colonne = [valore or "Quanti", "Quota"]
        tot = r0 + len(voci) + 1
        uc = lettera(len(colonne) + (1 if mesi else 0))  # la colonna del totale
        for i, t in enumerate([c["nome"], *colonne], 1):
            q = w.cell(r0, i, t)
            q.font, q.fill = Font(name=FORTE, size=10.5, color="FFFFFF"), PatternFill("solid", fgColor=primario[1:])
            q.alignment = Alignment(horizontal="left" if i == 1 else "right", vertical="center")
        w.row_dimensions[r0].height = 24
        filo = Side(style="thin", color="E3E7EB")
        for k, v in enumerate(voci, r0 + 1):
            w.cell(k, 1, v)
            if mesi:
                zm = foglio.zona(mesi)
                for m in range(12):
                    crit = f'{zr},$A{k},{zm},">="&DATE($B$2,{m + 1},1),{zm},"<"&DATE($B$2,{m + 2},1)'
                    w.cell(k, m + 2, f"=SUMIFS({zv},{crit})" if valore else f"=COUNTIFS({crit})")
                w.cell(k, 14, f"=SUM(B{k}:M{k})")
            else:
                w.cell(k, 2, f"=SUMIFS({zv},{zr},$A{k})" if valore else f"=COUNTIFS({zr},$A{k})")
                w.cell(k, 3, f"=IF(B${tot}=0,0,B{k}/B${tot})")
        w.cell(tot, 1, "Totale")
        for i in range(2, len(colonne) + 2):
            l = lettera(i)
            w.cell(tot, i, f"=SUM({l}{r0 + 1}:{l}{tot - 1})")
        for k in range(r0 + 1, tot + 1):
            for i in range(1, len(colonne) + 2):
                q = w.cell(k, i)
                forte = k == tot or (mesi and i == 14)
                q.font = Font(name=FORTE if forte else CARATTERE, size=10.5, color=(scuro if forte else "#2B3440")[1:])
                q.border = Border(top=Side(style="medium", color=primario[1:])) if k == tot else Border(bottom=filo)
                q.number_format = "General" if i == 1 else "0.0%" if not mesi and i == 3 else (f if not mesi else f.replace(".00", "") + ";-" + f.replace(".00", "") + ';"–"')
                q.alignment = Alignment(horizontal="left" if i == 1 else "right")
                if k == tot:
                    q.fill = PatternFill("solid", fgColor=chiaro[1:])
        # i numeri grandi in alto
        totale = f"{uc}{tot}" if mesi else f"B{tot}"
        primi = [("Totale", f"={totale}", tipo_v), ("La voce più alta", f'=IF({totale}=0,"–",INDEX($A${r0 + 1}:$A${tot - 1},MATCH(MAX({uc if mesi else "B"}{r0 + 1}:{uc if mesi else "B"}{tot - 1}),{uc if mesi else "B"}{r0 + 1}:{uc if mesi else "B"}{tot - 1},0)))', "testo")]
        if mesi:
            primi.insert(1, ("Media al mese", f'=IFERROR({totale}/COUNTIF(B{tot}:M{tot},">0"),0)', tipo_v))
        primi += [(str(q[0]), str(q[1]), str(q[2]) if len(q) > 2 else "numero") for q in (numeri or [])]
        passo = 3 if mesi else 1
        for i, (t, formula, tp) in enumerate(primi[:4 if mesi else 3]):
            col = 1 if i == 0 else (2 + (i - 1) * passo if mesi else 1 + i)
            a, b = w.cell(4, col, t), w.cell(5, col, _formula(formula))
            a.font, b.font = Font(name=CARATTERE, size=9.5, color="6B7580"), Font(name=FORTE, size=15, color=primario[1:])
            b.number_format = _FORMATI.get(tp, "General")
            a.alignment = b.alignment = Alignment(horizontal="left", shrink_to_fit=not mesi, vertical="center")
            if mesi and col > 1:
                w.merge_cells(start_row=5, end_row=5, start_column=col, end_column=col + passo - 1)
        w.row_dimensions[5].height = 26
        w.column_dimensions["A"].width = max(20, min(34, max(len(v) for v in voci) + 4))
        for i in range(2, len(colonne) + 2):
            w.column_dimensions[lettera(i)].width = 11.5 if mesi and i < 14 else 15 if mesi else 20
        cm = lambda larga: (larga * 7 + 5) / 96 * 2.54  # noqa: E731 - quanto è larga davvero una colonna
        cu = uc if mesi else "B"
        w.conditional_formatting.add(f"{cu}{r0 + 1}:{cu}{tot - 1}", DataBarRule("num", 0, "formula", f"MAX(1,${cu}${r0 + 1}:${cu}${tot - 1})", color=_mescola(primario, 0.55)[1:], minLength=0, maxLength=100))
        g1 = self._grafico("colonne" if mesi else grafico, "Mese per mese" if mesi else titolo or f"{valore or 'Quanti'} per {righe.lower()}", unita)
        if mesi:
            g1.append(Series(Reference(w, min_col=2, max_col=13, min_row=tot), title="Totale"))
            g1.set_categories(Reference(w, min_col=2, max_col=13, min_row=r0))
            self._colora(g1, "colonne", 1, 12)
            g1.width = cm(w.column_dimensions["A"].width) + 6 * cm(11.5) - 0.4
            w.add_chart(g1, f"A{tot + 2}")
            g2 = self._grafico("torta" if len(voci) <= 7 else "barre", f"Per {righe.lower()}", unita)
            g2.append(Series(Reference(w, min_col=14, min_row=r0 + 1, max_row=tot - 1), title="Totale"))
            g2.set_categories(Reference(w, min_col=1, min_row=r0 + 1, max_row=tot - 1))
            self._colora(g2, "torta" if len(voci) <= 7 else "barre", 1, len(voci))
            g2.width = 6 * cm(11.5) + cm(15)
            w.add_chart(g2, f"H{tot + 2}")
        else:
            g1.append(Series(Reference(w, min_col=2, min_row=r0 + 1, max_row=tot - 1), title=valore or "Quanti"))
            g1.set_categories(Reference(w, min_col=1, min_row=r0 + 1, max_row=tot - 1))
            self._colora(g1, grafico, 1, len(voci))
            w.add_chart(g1, "E4")
        for g in (g1, *([g2] if mesi else [])):
            if hasattr(g, "y_axis"):
                g.y_axis.number_format = '[=0]0;[<1]"";#,##0'  # finché è vuoto, niente 0 0 0 1 1 1 sull'asse
        w.freeze_panes = f"B{r0 + 1}" if mesi else None
        w.sheet_properties.tabColor = accento[1:]
        w.page_setup.orientation, w.page_setup.paperSize, w.page_setup.fitToWidth, w.page_setup.fitToHeight = "landscape", 9, 1, 1
        w.page_margins.left = w.page_margins.right = w.page_margins.top = w.page_margins.bottom = 0.4
        w.sheet_properties.pageSetUpPr.fitToPage = True
        return w

    def salva(self, nome):
        nome = _nome(nome, ".xlsx")
        self.libro.active = 0
        for i, w in enumerate(self.libro.worksheets):
            w.sheet_view.tabSelected = i == 0
        self.libro.calculation.fullCalcOnLoad = True
        self.libro.save(nome)
        return nome
