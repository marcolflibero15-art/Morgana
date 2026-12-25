"""Il montaggio automatico di un video parlato (vlog, lezione, reel): come un montatore che lavora da solo.

1) L'audio diventa testo parola per parola, con il momento esatto di ogni parola (Whisper su Groq, gratis; senza
   internet il Whisper sul PC).
2) Si tolgono le pause lunghe e gli «ehm»: restano i pezzi parlati, con un attimo di respiro ai bordi.
3) I sottotitoli grandi, una riga corta alla volta, con la parola detta in quel momento accesa in oro.
4) Il cervello sceglie fino a quattro momenti chiave e per ognuno scrive una scheda (titolo e due parole): le schede
   entrano scivolando e se ne vanno sfumando.
5) ffmpeg mette tutto insieme in un video nuovo, «nome (montato).mp4»; l'originale non si tocca.

Prima Morgana analizza e propone (cosa taglia, quanto dura dopo, quali schede); il montaggio parte solo con il sì.
Tutto sul processore, senza scheda video: la voce resta libera.
"""
import asyncio
import json
import logging
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import config

log = logging.getLogger("morgana.montaggio")
ESTENSIONI = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi"}
SENZA_FINESTRA = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
# solo i suoni di esitazione: «e» da sola è una parola vera (e resta), «eh», «ehm», «uhm», «mmm» no
RIEMPITIVI = re.compile(r"^(eh+m*|e{2,}h*m*|em{1,}|u+h+m*|uh*m+|m{2,}|hm+|ah+m+)$", re.I)
PAUSA_MAX = 0.45      # una pausa più lunga di così si accorcia
RESPIRO = 0.12        # quanto si lascia prima e dopo ogni pezzo parlato
DURATA_MAX = 40 * 60  # oltre i 40 minuti meglio un programma di montaggio vero
ORO, BIANCO = "&H008AE6FD", "&H00FFFFFF"  # colori dei sottotitoli (ASS: blu, verde, rosso al contrario)


def _ffmpeg() -> str:
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def trova_video(nome: str = "") -> Path:
    """Il video da montare: il percorso o il nome dato, se no l'ultimo video registrato o caricato."""
    from . import libreria_giochi

    cartelle = [config.CARICATI, Path.home() / "Videos", Path.home() / "Videos" / "Captures", Path.home() / "Desktop",
                Path.home() / "OneDrive" / "Desktop", Path.home() / "Downloads", config.GENERATI]
    registrazioni = libreria_giochi.clip(quante=400)  # le cartelle vere dei video (anche OBS), con le sottocartelle
    nome = (nome or "").strip().strip('"«»')
    if nome:
        p = Path(nome).expanduser()
        if p.is_file() and p.suffix.lower() in ESTENSIONI:
            return p
        chiave = re.sub(r"\W+", "", nome.lower())
        for c in cartelle:
            if not c.is_dir():
                continue
            for f in sorted(c.iterdir(), key=lambda x: -x.stat().st_mtime):
                if f.suffix.lower() in ESTENSIONI and chiave and chiave in re.sub(r"\W+", "", f.stem.lower()):
                    return f
        for f in registrazioni:  # «l'ultima clip di Silksong»: il gioco sta nel nome del file o della cartella
            if chiave and chiave in re.sub(r"\W+", "", f"{f.parent.name}{f.stem}".lower()):
                return f
        raise FileNotFoundError(f"Non trovo un video che si chiama «{nome}» (guardo in Video, Desktop, Download e "
                                "nei file che mi hai mandato).")
    candidati = list(registrazioni)
    for c in cartelle:
        if c.is_dir():
            candidati += [f for f in c.iterdir() if f.is_file() and f.suffix.lower() in ESTENSIONI
                          and "(montato)" not in f.stem]
    if not candidati:
        raise FileNotFoundError("Non trovo video da montare: mandamelo o dimmi come si chiama.")
    return max(candidati, key=lambda f: f.stat().st_mtime)


def misura(percorso: Path) -> dict:
    """Larghezza e altezza come si vede (girato se il telefono l'ha registrato in verticale), durata, fotogrammi al
    secondo e se c'è l'audio."""
    r = subprocess.run([_ffmpeg(), "-hide_banner", "-i", str(percorso)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=30, creationflags=SENZA_FINESTRA)
    testo = r.stderr or ""
    m = re.search(r"Video:.*?, (\d{2,5})x(\d{2,5})\b", testo)
    if not m:
        raise RuntimeError("non è un video che riesco a leggere")
    w, h = int(m.group(1)), int(m.group(2))
    giro = re.search(r"rotation of (-?[\d.]+) degrees|rotate\s*:\s*(-?\d+)", testo)
    if giro and round(abs(float(giro.group(1) or giro.group(2)))) % 180 == 90:
        w, h = h, w
    d = re.search(r"Duration: (\d+):(\d+):([\d.]+)", testo)
    fps = re.search(r"(\d+(?:\.\d+)?) fps", testo)
    return {"w": w, "h": h, "durata": int(d.group(1)) * 3600 + int(d.group(2)) * 60 + float(d.group(3)) if d else 0.0,
            "fps": float(fps.group(1)) if fps else 30.0, "audio": "Audio:" in testo}


def durata_a_parole(s: float) -> str:
    s = int(round(s))
    m, s = divmod(s, 60)
    if not m:
        return f"{s} secondi"
    return (f"{m} minut{'o' if m == 1 else 'i'}" + (f" e {s} second{'o' if s == 1 else 'i'}" if s else ""))


# --- Le parole -----------------------------------------------------------------------------------------------------
def _estrai_audio(video: Path, cartella: Path) -> Path:
    uscita = cartella / "voce.ogg"  # mono, 16 kHz, compresso: un'ora sta sotto i 25 MB che Groq accetta
    subprocess.run([_ffmpeg(), "-loglevel", "error", "-y", "-i", str(video), "-vn", "-ac", "1", "-ar", "16000",
                    "-c:a", "libopus", "-b:a", "40k", str(uscita)], check=True, timeout=900, creationflags=SENZA_FINESTRA)
    return uscita


async def _parole_groq(audio: Path) -> list[dict] | None:
    from . import llm

    p = llm.PROVIDERS.get("groq")
    if not p or audio.stat().st_size > 24_000_000:
        return None
    r = await p.client.with_options(timeout=300).audio.transcriptions.create(
        model=config.env("GROQ_MODELLO_TRASCRIZIONE", "whisper-large-v3"), file=(audio.name, audio.read_bytes()),
        response_format="verbose_json", timestamp_granularities=["word"], language=config.LINGUA, temperature=0)
    parole = getattr(r, "words", None) or (r.model_extra or {}).get("words") or []
    out = []
    for w in parole:
        g = w if isinstance(w, dict) else {"word": getattr(w, "word", ""), "start": getattr(w, "start", 0),
                                            "end": getattr(w, "end", 0)}
        if str(g.get("word", "")).strip():
            out.append({"p": str(g["word"]).strip(), "a": float(g["start"]), "b": float(g["end"])})
    return out or None


def _parole_locali(audio: Path) -> list[dict]:
    from faster_whisper import WhisperModel

    # un modello a parte (non quello dell'ascolto): così mentre trascrive il video Morgana continua a sentire
    modello = WhisperModel(config.MODELLO_ASCOLTO, device="cpu", compute_type="int8", cpu_threads=2,
                           download_root=str(config.MODELLI_LOCALI / "whisper"))
    segmenti, _ = modello.transcribe(str(audio), language=config.LINGUA, word_timestamps=True, beam_size=1,
                                     vad_filter=True, condition_on_previous_text=False)
    return [{"p": w.word.strip(), "a": float(w.start), "b": float(w.end)}
            for s in segmenti for w in (s.words or []) if w.word.strip()]


async def trascrivi(video: Path, cartella: Path) -> tuple[list[dict], str]:
    """Le parole con i loro tempi, e chi le ha trascritte."""
    audio = await asyncio.to_thread(_estrai_audio, video, cartella)
    try:
        parole = await _parole_groq(audio)
        if parole:
            return parole, "groq"
    except Exception as e:  # noqa: BLE001
        log.info("Montaggio: trascrizione online non riuscita (%s), uso quella sul PC", e)
    return await asyncio.to_thread(_parole_locali, audio), "pc"


# --- I tagli -------------------------------------------------------------------------------------------------------
def tagli(parole: list[dict], durata: float, fps: float) -> tuple[list[tuple[float, float]], int, int]:
    """I pezzi da tenere (inizio, fine) e quante pause e quanti «ehm» si tolgono. I bordi cadono sui fotogrammi,
    così immagine e suono restano allineati anche dopo cento tagli."""
    tenute = [w for w in parole if not RIEMPITIVI.match(re.sub(r"[^\w]", "", w["p"])) or w["b"] - w["a"] > 1.2]
    riempitivi = len(parole) - len(tenute)
    pezzi: list[list[float]] = []
    pause = 0
    for w in tenute:
        a, b = max(0.0, w["a"] - RESPIRO), min(durata or w["b"] + RESPIRO, w["b"] + RESPIRO)
        if pezzi and a - pezzi[-1][1] <= PAUSA_MAX - 2 * RESPIRO:
            pezzi[-1][1] = max(pezzi[-1][1], b)
        else:
            if pezzi:
                pause += 1
            pezzi.append([a, b])
    passo = 1 / fps
    finali = []
    for a, b in pezzi:
        a, b = round(a / passo) * passo, round(b / passo) * passo
        if b - a >= 2 * passo:
            if finali and a <= finali[-1][1]:
                finali[-1] = (finali[-1][0], max(finali[-1][1], b))
            else:
                finali.append((a, b))
    return finali, pause, riempitivi


def dopo_il_taglio(t: float, pezzi: list[tuple[float, float]]) -> float | None:
    """Dove cade il momento t del video originale nel video montato (None se è in un pezzo tolto)."""
    fatto = 0.0
    for a, b in pezzi:
        if t < a:
            return None
        if t <= b:
            return fatto + t - a
        fatto += b - a
    return None


# --- Le schede -----------------------------------------------------------------------------------------------------
def _frasi(parole: list[dict]) -> list[dict]:
    frasi, inizio = [], 0
    for i, w in enumerate(parole):
        fine = re.search(r"[.!?]$", w["p"]) or (i + 1 < len(parole) and parole[i + 1]["a"] - w["b"] > 0.9)
        if fine or i == len(parole) - 1 or i - inizio >= 30:
            frasi.append({"i": inizio, "testo": " ".join(x["p"] for x in parole[inizio:i + 1])})
            inizio = i + 1
    return frasi


async def scegli_schede(parole: list[dict], quante: int = 4) -> list[dict]:
    from . import llm

    frasi = _frasi(parole)
    if len(frasi) < 3:
        return []
    elenco = "\n".join(f"{n}: {f['testo']}" for n, f in enumerate(frasi))[:12000]
    try:
        msg, _ = await llm.chat([
            {"role": "system", "content": (
                "Sei una montatrice video. Dalle frasi di un video parlato scegli i momenti chiave (al massimo "
                f"{quante}, distanziati, mai due vicine) in cui una scheda grafica aiuta chi guarda: un concetto, un "
                "numero, un elenco, una parola importante. Per ognuno: titolo (massimo 4 parole, nella lingua del "
                "video) e sotto (massimo 8 parole). Rispondi SOLO con JSON: "
                "{\"schede\": [{\"frase\": numero, \"titolo\": \"...\", \"sotto\": \"...\"}]}")},
            {"role": "user", "content": elenco}], max_token=600, temperatura=0.4)
        trovato = re.search(r"\{.*\}", msg.content or "", re.S)
        scelte = json.loads(trovato.group(0)).get("schede", []) if trovato else []
    except Exception as e:  # noqa: BLE001
        log.info("Montaggio: schede non scelte (%s)", e)
        return []
    out, usate = [], set()
    for s in scelte[:quante]:
        try:
            n = int(s.get("frase"))
        except (TypeError, ValueError):
            continue
        titolo = str(s.get("titolo") or "").strip()[:40]
        if 0 <= n < len(frasi) and titolo and n not in usate:
            usate.add(n)
            out.append({"parola": frasi[n]["i"], "titolo": titolo, "sotto": str(s.get("sotto") or "").strip()[:70]})
    return sorted(out, key=lambda x: x["parola"])


def _font(grassetto: bool, misura: int):
    from PIL import ImageFont

    cartella = Path(r"C:\Windows\Fonts")
    for nome in (["seguisb.ttf", "segoeuib.ttf", "arialbd.ttf"] if grassetto else ["segoeui.ttf", "arial.ttf"]):
        if (cartella / nome).exists():
            return ImageFont.truetype(str(cartella / nome), misura)
    return ImageFont.load_default(misura)


def disegna_scheda(titolo: str, sotto: str, larghezza: int, uscita: Path) -> tuple[int, int]:
    """Una scheda di vetro scuro con il bordo che sfuma dall'oro al viola e una stellina: come le schede di Morgana."""
    from PIL import Image, ImageDraw, ImageFilter

    s = larghezza / 900
    ft, fs = _font(True, round(64 * s)), _font(False, round(38 * s))
    margine, alto = round(44 * s), round(40 * s)
    prova = ImageDraw.Draw(Image.new("RGBA", (10, 10)))

    def a_capo(testo, font, largo):
        righe, riga = [], ""
        for parola in testo.split():
            nuova = (riga + " " + parola).strip()
            if prova.textlength(nuova, font=font) <= largo or not riga:
                riga = nuova
            else:
                righe.append(riga)
                riga = parola
        return righe + ([riga] if riga else [])

    spazio = larghezza - 2 * margine - round(84 * s)
    rt, rs = a_capo(titolo, ft, spazio)[:2], a_capo(sotto, fs, spazio)[:2] if sotto else []
    h = alto * 2 + len(rt) * round(74 * s) + (round(14 * s) + len(rs) * round(48 * s) if rs else 0)
    ombra = round(30 * s)
    img = Image.new("RGBA", (larghezza + 2 * ombra, h + 2 * ombra), (0, 0, 0, 0))
    sotto_img = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sotto_img).rounded_rectangle((ombra, ombra + round(8 * s), ombra + larghezza, ombra + h + round(8 * s)),
                                                radius=round(36 * s), fill=(0, 0, 0, 120))
    img.alpha_composite(sotto_img.filter(ImageFilter.GaussianBlur(round(16 * s))))
    d = ImageDraw.Draw(img)
    riquadro = (ombra, ombra, ombra + larghezza, ombra + h)
    d.rounded_rectangle(riquadro, radius=round(36 * s), fill=(18, 12, 34, 205))
    # il bordo: dall'oro al viola, sfumato lungo la larghezza
    bordo = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(bordo).rounded_rectangle(riquadro, radius=round(36 * s), outline=(255, 255, 255, 255),
                                            width=max(2, round(3 * s)))
    sfumo = Image.new("RGBA", img.size)
    for x in range(img.width):
        k = x / max(1, img.width - 1)
        ImageDraw.Draw(sfumo).line([(x, 0), (x, img.height)], fill=(round(253 - 61 * k), round(230 - 98 * k),
                                                                   round(138 + 114 * k), 230))
    img.alpha_composite(Image.composite(sfumo, Image.new("RGBA", img.size, (0, 0, 0, 0)), bordo.split()[3]))
    # la stellina a quattro punte
    cx, cy, r = ombra + margine + round(26 * s), ombra + alto + round(36 * s), round(26 * s)
    d.polygon([(cx, cy - r), (cx + r * .28, cy - r * .28), (cx + r, cy), (cx + r * .28, cy + r * .28), (cx, cy + r),
               (cx - r * .28, cy + r * .28), (cx - r, cy), (cx - r * .28, cy - r * .28)], fill=(253, 230, 138, 255))
    x, y = ombra + margine + round(84 * s), ombra + alto
    for riga in rt:
        d.text((x, y), riga, font=ft, fill=(255, 255, 255, 255))
        y += round(74 * s)
    if rs:
        y += round(14 * s)
        for riga in rs:
            d.text((x, y), riga, font=fs, fill=(221, 214, 254, 235))
            y += round(48 * s)
    img.save(uscita)
    return img.size


# --- I sottotitoli -------------------------------------------------------------------------------------------------
def _tempo_ass(t: float) -> str:
    cs = max(0, int(round(t * 100)))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def sottotitoli(parole_dopo: list[dict], w: int, h: int, uscita: Path, carattere: str) -> None:
    """Righe corte (al massimo 3-4 parole), in basso al centro, grandi; la parola detta si accende in oro e si gonfia
    appena un attimo."""
    verticale = h > w
    misura = round((h * 0.052) if verticale else (h * 0.075))
    max_lettere = 18 if verticale else 26
    gruppi, gruppo = [], []
    for wd in parole_dopo:
        lunghezza = sum(len(x["p"]) + 1 for x in gruppo) + len(wd["p"])
        if gruppo and (lunghezza > max_lettere or len(gruppo) >= 4 or wd["a"] - gruppo[-1]["b"] > 0.6
                       or re.search(r"[.!?]$", gruppo[-1]["p"])):
            gruppi.append(gruppo)
            gruppo = []
        gruppo.append(wd)
    if gruppo:
        gruppi.append(gruppo)
    righe = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {w}", f"PlayResY: {h}", "WrapStyle: 2",
        "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding",
        f"Style: Parole,{carattere},{misura},{BIANCO},{BIANCO},&H00140A1E,&H96000000,-1,0,0,0,100,100,0,0,1,"
        f"{max(2, round(misura * 0.09))},{max(1, round(misura * 0.05))},2,{round(w * 0.06)},{round(w * 0.06)},"
        f"{round(h * (0.2 if verticale else 0.09))},1", "",
        "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    for n, g in enumerate(gruppi):
        fine_gruppo = min(g[-1]["b"] + 0.35, gruppi[n + 1][0]["a"]) if n + 1 < len(gruppi) else g[-1]["b"] + 0.5
        for i, wd in enumerate(g):
            a = wd["a"] if i else min(wd["a"], g[0]["a"])
            b = g[i + 1]["a"] if i + 1 < len(g) else fine_gruppo
            if b - a < 0.02:
                continue
            testo = " ".join(
                (r"{\c" + ORO + r"&\fscx112\fscy112\t(0,90,\fscx100\fscy100)}" + _pulito(x["p"]) + r"{\c" + BIANCO
                 + r"&\fscx100\fscy100}") if j == i else _pulito(x["p"]) for j, x in enumerate(g))
            righe.append(f"Dialogue: 0,{_tempo_ass(a)},{_tempo_ass(b)},Parole,,0,0,0,,{testo}")
    uscita.write_text("\n".join(righe) + "\n", encoding="utf-8")


def _pulito(p: str) -> str:
    return p.replace("{", "(").replace("}", ")").replace("\\", "/")


# --- L'analisi e il montaggio --------------------------------------------------------------------------------------
async def analizza(video: Path, sottotitoli: bool = True, schede: bool = True) -> dict:
    """Prepara il montaggio senza toccare niente: parole, tagli, schede. Il piano torna a `monta`."""
    m = await asyncio.to_thread(misura, video)
    if not m["audio"]:
        raise RuntimeError("il video non ha l'audio: senza parole non so dove tagliare")
    if m["durata"] > DURATA_MAX:
        raise RuntimeError(f"è lungo {durata_a_parole(m['durata'])}: oltre i 40 minuti meglio un programma di "
                           "montaggio vero")
    fps = min(60, max(15, round(m["fps"]))) if m["fps"] < 200 else 30
    cartella = Path(tempfile.mkdtemp(prefix="morgana_montaggio_"))
    try:
        parole, chi = await trascrivi(video, cartella)
    finally:
        shutil.rmtree(cartella, ignore_errors=True)
    if len(parole) < 3:
        raise RuntimeError("non sento abbastanza parole nel video")
    pezzi, pause, riempitivi = tagli(parole, m["durata"], fps)
    dopo = []
    for w in parole:
        a, b = dopo_il_taglio(w["a"], pezzi), dopo_il_taglio(w["b"], pezzi)
        if a is not None and b is not None and not RIEMPITIVI.match(re.sub(r"[^\w]", "", w["p"])):
            dopo.append({"p": w["p"], "a": a, "b": b})
    scelte = await scegli_schede(parole) if schede else []
    for s in scelte:
        t = dopo_il_taglio(parole[s["parola"]]["a"], pezzi)
        s["da"] = t if t is not None else 0.0
    piano = {"video": str(video), "w": m["w"], "h": m["h"], "fps": fps,
             "durata_prima": m["durata"], "durata_dopo": sum(b - a for a, b in pezzi), "pezzi": pezzi,
             "pause": pause, "riempitivi": riempitivi, "parole": dopo, "sottotitoli": bool(sottotitoli),
             "schede": [s for s in scelte if "da" in s], "trascrizione": chi, "creato": time.time()}
    log.info("Montaggio: %s, %.0f s → %.0f s, %d pause, %d riempitivi, %d schede (%s)", video.name, m["durata"],
             piano["durata_dopo"], pause, riempitivi, len(piano["schede"]), chi)
    return piano


def proposta_a_parole(piano: dict) -> str:
    nome = Path(piano["video"]).name
    parti = [f"montare il video «{nome}» ({durata_a_parole(piano['durata_prima'])})"]
    tolte = []
    if piano["pause"]:
        tolte.append(f"{piano['pause']} paus{'a' if piano['pause'] == 1 else 'e'}")
    if piano["riempitivi"]:
        tolte.append(f"{piano['riempitivi']} «ehm»")
    if tolte:
        parti.append("tolgo " + " e ".join(tolte) + f", così dura {durata_a_parole(piano['durata_dopo'])}")
    if piano["sottotitoli"]:
        parti.append("metto i sottotitoli parola per parola")
    if piano["schede"]:
        parti.append(f"{len(piano['schede'])} schede: " + ", ".join(f"«{s['titolo']}»" for s in piano["schede"]))
    parti.append(f"l'originale resta com'è, esce «{Path(piano['video']).stem} (montato).mp4»")
    return "; ".join(parti)


def stima_secondi(piano: dict) -> float:
    pixel = piano["w"] * piano["h"] / (1280 * 720)
    return max(20.0, piano["durata_dopo"] * (0.35 + 0.45 * pixel))


def _comando(piano: dict, cartella: Path, carattere_ok: bool) -> tuple[list[str], Path]:
    w, h = _misure_finali(piano)
    fps = piano["fps"]
    quando = "+".join(f"gte(t,{a - 0.001:.4f})*lt(t,{b - 0.001:.4f})" for a, b in piano["pezzi"])
    filtri = [f"[0:v]fps={fps},scale={w}:{h}:flags=lanczos,setsar=1,select='{quando}',setpts=N/{fps}/TB[v0]",
              # il suono a pezzetti di un millesimo di secondo: così i tagli cadono esatti come quelli dell'immagine
              f"[0:a]aresample=48000,asetnsamples=n=48:p=0,aselect='{quando}',asetpts=N/SR/TB[a]"]
    ingressi = ["-i", piano["video"]]
    ultimo = "v0"
    verticale = h > w
    for n, s in enumerate(piano["schede"]):
        larga = round(w * (0.86 if verticale else 0.42))
        lw, lh = disegna_scheda(s["titolo"], s["sotto"], larga, cartella / f"scheda{n}.png")
        da, a = s["da"], min(s["da"] + 3.4, piano["durata_dopo"])
        if a - da < 1:
            continue
        ingressi += ["-loop", "1", "-framerate", str(fps), "-t", f"{a + 0.5:.2f}", "-i", f"scheda{n}.png"]
        x = f"{(w - lw) // 2}" if verticale else f"{w - lw - round(w * 0.03)}"
        y0 = round(h * (0.1 if verticale else 0.06))
        # entra scivolando dall'alto (frenando), esce sfumando
        y = f"{y0}-{round(h * 0.04)}*pow(max(0,1-(t-{da:.2f})/0.35),2)"
        filtri.append(f"[{n + 1}:v]format=rgba,fade=t=in:st={da:.2f}:d=0.3:alpha=1,"
                      f"fade=t=out:st={a - 0.35:.2f}:d=0.35:alpha=1[s{n}]")
        filtri.append(f"[{ultimo}][s{n}]overlay=x={x}:y='{y}':eval=frame:enable='between(t,{da:.2f},{a:.2f})'"
                      f":eof_action=pass[v{n + 1}]")
        ultimo = f"v{n + 1}"
    if piano["sottotitoli"] and piano["parole"] and carattere_ok:
        filtri.append(f"[{ultimo}]ass=sottotitoli.ass:fontsdir=caratteri[vf]")
        ultimo = "vf"
    uscita = _uscita(Path(piano["video"]))
    (cartella / "filtri.txt").write_text(";\n".join(filtri), encoding="utf-8")
    comando = [_ffmpeg(), "-loglevel", "error", "-y", *ingressi, "-filter_complex_script", "filtri.txt",
               # a fotogrammi costanti: se no l'mp4 ne scarta qualcuno e il labiale scivola rispetto alla voce
               "-map", f"[{ultimo}]", "-map", "[a]", "-fps_mode", "cfr", "-r", str(fps),
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
               "-pix_fmt", "yuv420p", "-threads", "4", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart",
               str(cartella / "montato.mp4")]
    return comando, uscita


def _uscita(video: Path) -> Path:
    config.GENERATI.mkdir(parents=True, exist_ok=True)
    base = config.GENERATI / f"{video.stem} (montato).mp4"
    n = 2
    while base.exists():
        base = config.GENERATI / f"{video.stem} (montato {n}).mp4"
        n += 1
    return base


def _prepara_carattere(cartella: Path) -> str | None:
    """Il carattere dei sottotitoli copiato accanto (così ffmpeg lo trova di sicuro): Segoe UI Black, se no Arial."""
    sorgente = Path(r"C:\Windows\Fonts")
    (cartella / "caratteri").mkdir(exist_ok=True)
    for file, nome in (("seguibl.ttf", "Segoe UI Black"), ("arialbd.ttf", "Arial")):
        if (sorgente / file).exists():
            shutil.copyfile(sorgente / file, cartella / "caratteri" / file)
            return nome
    return None


def _monta(piano: dict) -> Path:
    cartella = Path(tempfile.mkdtemp(prefix="morgana_montaggio_"))
    try:
        carattere = _prepara_carattere(cartella)
        if piano["sottotitoli"] and piano["parole"] and carattere:
            sottotitoli(piano["parole"], *_misure_finali(piano), cartella / "sottotitoli.ass", carattere)
        comando, uscita = _comando(piano, cartella, bool(carattere))
        # con priorità bassa: il PC resta reattivo e la voce non si inceppa mentre lavora
        r = subprocess.run(comando, cwd=cartella, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=3 * 3600,
                           creationflags=SENZA_FINESTRA | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
        if r.returncode != 0 or not (cartella / "montato.mp4").exists():
            righe = (r.stderr or "ffmpeg non ha finito").strip().splitlines() or ["ffmpeg non ha finito"]
            raise RuntimeError(righe[-1][:200])
        shutil.move(str(cartella / "montato.mp4"), uscita)
        return uscita
    finally:
        shutil.rmtree(cartella, ignore_errors=True)


def _misure_finali(piano: dict) -> tuple[int, int]:
    w, h = piano["w"], piano["h"]
    if max(w, h) > 1920:
        k = 1920 / max(w, h)
        w, h = int(w * k) // 2 * 2, int(h * k) // 2 * 2
    return w // 2 * 2, h // 2 * 2


async def monta(piano: dict) -> Path:
    inizio = time.time()
    uscita = await asyncio.to_thread(_monta, piano)
    log.info("Montaggio finito: %s in %.0f s", uscita.name, time.time() - inizio)
    return uscita
