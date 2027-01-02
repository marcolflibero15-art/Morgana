"""Gli occhi di Morgana sui file che crea: ogni documento diventa un'immagine, e si vede com'è venuto davvero.

- PDF: li disegna Windows stesso (Windows.Data.Pdf), senza programmi in più.
- Word, PowerPoint, Excel: con Office, se su questo computer c'è, aperto nascosto e solo in lettura; Excel intanto rifà i conti
  delle formule e le salva nel file, così i numeri si leggono anche dove Excel non c'è (telefono, anteprime).
- Pagine (html): il browser nascosto delle prove, che le stampa anche in PDF e PNG.
Se manca qualcosa non è un errore: si torna una lista vuota e il file si consegna lo stesso, controllato in altri modi.
"""
import asyncio
import base64
import io
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

log = logging.getLogger("morgana.occhi_file")
SENZA_FINESTRA = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
OFFICE = {".docx": "WINWORD.EXE", ".pptx": "POWERPNT.EXE", ".xlsx": "EXCEL.EXE"}
_uno_alla_volta = asyncio.Lock()

_ATTESA = r"""
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$metodi=[System.WindowsRuntimeSystemExtensions].GetMethods()
$conTipo=($metodi|?{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'})[0]
$senza=($metodi|?{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and -not $_.IsGenericMethod})[0]
function Aspetta($op,$tipo){$t=$conTipo.MakeGenericMethod($tipo).Invoke($null,@($op));$t.Wait(-1)|Out-Null;$t.Result}
function Finisci($op){$t=$senza.Invoke($null,@($op));$t.Wait(-1)|Out-Null}
[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]|Out-Null
[Windows.Storage.StorageFolder,Windows.Storage,ContentType=WindowsRuntime]|Out-Null
[Windows.Storage.Streams.IRandomAccessStream,Windows.Storage.Streams,ContentType=WindowsRuntime]|Out-Null
[Windows.Data.Pdf.PdfDocument,Windows.Data.Pdf,ContentType=WindowsRuntime]|Out-Null
"""
_PDF = _ATTESA + r"""
$file=Aspetta ([Windows.Storage.StorageFile]::GetFileFromPathAsync($env:OCCHI_FILE)) ([Windows.Storage.StorageFile])
$cartella=Aspetta ([Windows.Storage.StorageFolder]::GetFolderFromPathAsync($env:OCCHI_DOVE)) ([Windows.Storage.StorageFolder])
$pdf=Aspetta ([Windows.Data.Pdf.PdfDocument]::LoadFromFileAsync($file)) ([Windows.Data.Pdf.PdfDocument])
"pagine $($pdf.PageCount)"
for($i=0;$i -lt [Math]::Min($pdf.PageCount,[int]$env:OCCHI_QUANTE);$i++){
$p=$pdf.GetPage($i);$o=New-Object Windows.Data.Pdf.PdfPageRenderOptions;$o.DestinationWidth=[uint32]$env:OCCHI_LARGO
$f=Aspetta ($cartella.CreateFileAsync("pagina_$($i+1).png",[Windows.Storage.CreationCollisionOption]::ReplaceExisting)) ([Windows.Storage.StorageFile])
$s=Aspetta ($f.OpenAsync([Windows.Storage.FileAccessMode]::ReadWrite)) ([Windows.Storage.Streams.IRandomAccessStream])
Finisci ($p.RenderToStreamAsync($s,$o));$s.Dispose();$p.Dispose()}
"""
# Office lavora su una copia, senza finestre, senza macro e senza domande; si chiude solo quello che si è aperto qui. Appena partito spesso
# risponde «sono occupato»: si riprova finché è pronto. Partono già nascosti: dirglielo (Visible) blocca Excel dietro una finestra che non si vede
_PAZIENZA = r"""
function Fai([scriptblock]$cosa){for($k=0;;$k++){try{return & $cosa}catch{if($k -ge 60 -or $_.Exception.ToString() -notmatch '800AC472|80010001|8001010A'){throw};Start-Sleep -Milliseconds 250}}}
"""
_WORD = r"""
$ErrorActionPreference='Stop';$a=New-Object -ComObject Word.Application;$a.DisplayAlerts=0;$a.AutomationSecurity=3
try{$d=Fai {$a.Documents.Open($env:OCCHI_FILE,$false,$false,$false)};foreach($i in $d.TablesOfContents){$i.Update()};if($d.TablesOfContents.Count){$d.Save()}
$d.ExportAsFixedFormat($env:OCCHI_PDF,17);"pagine $($d.ComputeStatistics(2))";try{$d.Close([ref]0)}catch{}}finally{try{Fai {$a.Quit([ref]0)}}catch{$a.Quit()};[void][Runtime.InteropServices.Marshal]::ReleaseComObject($a)}
"""
_POWERPOINT = r"""
$ErrorActionPreference='Stop';$a=New-Object -ComObject PowerPoint.Application;$prima=$a.Presentations.Count;$a.AutomationSecurity=3
try{$d=Fai {$a.Presentations.Open($env:OCCHI_FILE,-1,0,0)};"pagine $($d.Slides.Count)";$d.SaveAs($env:OCCHI_PDF,32);$d.Close()}
finally{if($prima -eq 0){Fai {$a.Quit()}};[void][Runtime.InteropServices.Marshal]::ReleaseComObject($a)}
"""
_EXCEL = r"""
$ErrorActionPreference='Stop';$a=New-Object -ComObject Excel.Application;$a.DisplayAlerts=$false;$a.AutomationSecurity=3
try{$d=Fai {$a.Workbooks.Open($env:OCCHI_FILE,0,$false)};[void](Fai {if(-not $a.Ready -or -not $d.Worksheets.Count){throw '800AC472'}});Fai {$a.CalculateFull()};$guai=@()
foreach($f in $d.Worksheets){try{$e=$f.UsedRange.SpecialCells(-4123,16);foreach($c in $e.Cells){if($guai.Count -lt 8){$guai+="$($f.Name)!$($c.Address($false,$false)): $($c.Formula) = $($c.Text)"}}}catch{}
try{foreach($c in $f.UsedRange.Cells){if($guai.Count -lt 8 -and $c.Text -match '^#{3,}$'){$guai+="$($f.Name)!$($c.Address($false,$false)): la colonna e' troppo stretta (si vede $($c.Text))"};if(++$n -gt 1500){break}}}catch{}}
Fai {$d.Save()};"errori "+(ConvertTo-Json @($guai) -Compress);Fai {$d.ExportAsFixedFormat(0,$env:OCCHI_PDF)};$d.Close($false)}
finally{Fai {$a.Quit()};[void][Runtime.InteropServices.Marshal]::ReleaseComObject($a)}
"""


def _powershell(testo: str, tempo: float, **ambiente) -> tuple[bool, str]:
    comando = base64.b64encode(("$ProgressPreference='SilentlyContinue';[Console]::OutputEncoding=[Text.Encoding]::UTF8;" + "try{" + testo + "}catch{\"ERRORE $($_.Exception.Message)\";exit 1}").encode("utf-16-le")).decode()
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-EncodedCommand", comando], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=tempo, env={**os.environ, **{k: str(v) for k, v in ambiente.items()}}, creationflags=SENZA_FINESTRA)
        return r.returncode == 0, (r.stdout or "") + ("" if r.returncode == 0 else (r.stderr or "")[-400:])
    except subprocess.TimeoutExpired:
        return False, "ci ha messo troppo"
    except OSError as e:
        return False, str(e)


def c_e_office(estensione: str) -> bool:
    if sys.platform != "win32" or estensione not in OFFICE:
        return False
    import winreg

    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths" + "\\" + OFFICE[estensione]))
        return True
    except OSError:
        return False


def _chiudi_rimasti(programma: str, da: float):
    """Se Office si è bloccato, si chiude solo la copia nascosta partita per noi (mai quella aperta dall'utente)."""
    import psutil

    for p in psutil.process_iter(["name", "cmdline", "create_time"]):
        try:
            if (p.info["name"] or "").upper() == programma and p.info["create_time"] >= da - 1 and any(x in " ".join(p.info["cmdline"] or []).lower() for x in ("-embedding", "/automation")):
                p.kill()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue


def _pagine_pdf(pdf: Path, dove: Path, quante: int, largo: int) -> tuple[list[bytes], int]:
    if sys.platform != "win32":
        return [], 0
    ok, uscita = _powershell(_PDF, 45, OCCHI_FILE=pdf, OCCHI_DOVE=dove, OCCHI_QUANTE=quante, OCCHI_LARGO=largo)
    foto = [f.read_bytes() for i in range(1, quante + 1) if (f := dove / f"pagina_{i}.png").exists() and f.stat().st_size]
    totale = next((int(r.split()[1]) for r in uscita.splitlines() if r.startswith("pagine ")), len(foto))
    if not ok:
        log.info("PDF non disegnato: %s", uscita.strip()[-200:])
    return foto, totale


def _guarda(p: Path, quante: int, largo: int, office: bool) -> dict:
    """{"foto": [png], "pagine": n, "errori": [formule che non tornano]}"""
    esito = {"foto": [], "pagine": 0, "errori": []}
    est = p.suffix.lower()
    dove = Path(tempfile.mkdtemp(prefix="morgana_occhi_"))
    try:
        pdf = p.resolve()
        if est in OFFICE:
            if not office or not c_e_office(est):
                return esito
            inizio, copia, pdf = time.time(), dove / f"copia{est}", dove / "copia.pdf"
            shutil.copy2(p, copia)
            ok, uscita = _powershell(_PAZIENZA + {".docx": _WORD, ".pptx": _POWERPOINT, ".xlsx": _EXCEL}[est], 75, OCCHI_FILE=copia, OCCHI_PDF=pdf)
            if not ok:
                log.info("%s non aperto da Office: %s", p.name, uscita.strip()[-250:])
                _chiudi_rimasti(OFFICE[est], inizio)
            for r in uscita.splitlines():
                if r.startswith("errori "):
                    esito["errori"] = [str(x) for x in json.loads(r[7:] or "[]") or []]
            if ok and est in (".xlsx", ".docx") and copia.stat().st_size > 0:
                try:
                    shutil.copy2(copia, p)  # con i conti già fatti (Excel) e l'indice con le pagine giuste (Word)
                except OSError as e:
                    log.debug("Copia rifinita non salvata: %s", e)
            if not pdf.exists():
                return esito
        elif est != ".pdf":
            return esito
        esito["foto"], esito["pagine"] = _pagine_pdf(pdf, dove, quante, largo)
        return esito
    finally:
        shutil.rmtree(dove, ignore_errors=True)


async def guarda(p: Path, quante: int = 4, largo: int = 900, office: bool = True) -> dict:
    async with _uno_alla_volta:
        try:
            return await asyncio.to_thread(_guarda, Path(p), quante, largo, office)
        except Exception as e:  # noqa: BLE001 - guardare è un di più: il file c'è già
            log.info("Non riesco a guardare %s: %s", Path(p).name, e)
            return {"foto": [], "pagine": 0, "errori": []}


def insieme(foto: list[bytes], largo: int = 1500) -> bytes | None:
    """Più pagine in un'immagine sola, per farle guardare con una domanda sola."""
    from PIL import Image

    if not foto:
        return None
    pagine = [Image.open(io.BytesIO(f)).convert("RGB") for f in foto]
    colonne = 1 if len(pagine) == 1 else 2 if len(pagine) <= 4 or pagine[0].width > pagine[0].height else 3
    w = largo // colonne - 12
    pagine = [im.resize((w, max(1, round(im.height * w / im.width))), Image.LANCZOS) for im in pagine]
    righe = [pagine[i:i + colonne] for i in range(0, len(pagine), colonne)]
    tela = Image.new("RGB", (largo if colonne > 1 else w + 12, sum(max(im.height for im in r) + 12 for r in righe) + 12), "#8a8f98")
    y = 12
    for r in righe:
        for k, im in enumerate(r):
            tela.paste(im, (6 + k * (w + 12), y))
        y += max(im.height for im in r) + 12
    b = io.BytesIO()
    tela.save(b, "JPEG", quality=86, subsampling=0)  # se no i colori dei quadratini piccoli (le legende) si mescolano
    return b.getvalue()


# --- Le pagine: dall'html a PDF e PNG ----------------------------------------------------------------------------------------------------------------
FORMATI = {"a4": (210, 297), "a5": (148, 210), "a6": (105, 148), "a3": (297, 420), "biglietto": (85, 55), "cartolina": (150, 105), "quadrato": (210, 210), "storia": (108, 192), "post": (108, 108),
           "schermo": (338.7, 190.5)}


def misure(formato: str) -> tuple[float, float]:
    """In millimetri: «A4», «A4 orizzontale», «85x55»."""
    import re

    t = str(formato or "a4").lower()
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*[x×]\s*(\d+(?:[.,]\d+)?)", t)
    if m:
        w, h = (float(x.replace(",", ".")) for x in m.groups())
    else:
        w, h = next((v for k, v in FORMATI.items() if k in t), FORMATI["a4"])
        if "orizz" in t and w < h:
            w, h = h, w
    return min(max(w, 20), 1200), min(max(h, 20), 1200)


# che cosa non va in una pagina, misurato: fuori dal foglio, scritte una sull'altra, tagliate, che non si leggono
_ESAME = r"""((W,H,FISSA)=>{const g=[],nome=(e)=>'«'+(e.innerText||e.alt||e.tagName).trim().replace(/\s+/g,' ').slice(0,38)+'»';
const vede=(e)=>{const r=e.getBoundingClientRect(),s=getComputedStyle(e);return r.width>1&&r.height>1&&s.visibility!=='hidden'&&+s.opacity>.05};
const lum=(c)=>{const v=c.map((n)=>{n/=255;return n<=.03928?n/12.92:((n+.055)/1.055)**2.4});return .2126*v[0]+.7152*v[1]+.0722*v[2]},visti={},num=(s)=>{if(/^rgba?\(/.test(s))return (s.match(/[\d.]+/g)||[]).map(Number);if(!visti[s]){const k=document.createElement('canvas');k.width=k.height=1;const x=k.getContext('2d');x.fillStyle=s;x.fillRect(0,0,1,1);const v=x.getImageData(0,0,1,1).data;visti[s]=[v[0],v[1],v[2],v[3]/255]}return visti[s]};
let basso=0,filo='';const d=document.documentElement;if(!FISSA&&Math.max(d.scrollWidth,document.body.scrollWidth)>W+2)g.push('il contenuto è più largo del foglio di '+Math.round((Math.max(d.scrollWidth,document.body.scrollWidth)-W)/3.78)+' mm');
const testi=[];for(const e of [...document.querySelectorAll('body *')].slice(0,1500)){if(!vede(e))continue;
 if(e.tagName==='IMG'&&(!e.complete||!e.naturalWidth))g.push('un\'immagine non si carica: '+(e.getAttribute('src')||'').slice(0,60));
 const suo=[...e.childNodes].filter((n)=>n.nodeType===3&&n.textContent.trim().length>1);if(!suo.length)continue;
 const s=getComputedStyle(e),q=document.createRange();q.selectNodeContents(suo[0]);if(suo.length>1)q.setEnd(suo[suo.length-1],suo[suo.length-1].textContent.length);const r=q.getBoundingClientRect();if(!r.width)continue;
 if(r.bottom>basso)basso=r.bottom;if(FISSA&&!filo&&W>300&&(r.left<8||r.right>W-8||r.top<8||r.bottom>H-8)&&r.right<W+2&&r.bottom<H+2)filo=nome(e);
 const px=parseFloat(s.fontSize);if(px<9.3)g.push('scritta troppo piccola da leggere stampata ('+(px*.75).toFixed(1)+' pt): '+nome(e));
 if(r.left<-1||r.right>W+1||(FISSA&&(r.top<-1||r.bottom>H+1)))g.push('esce dal foglio: '+nome(e));
 let f=e;while(f&&f!==document.body){const k=getComputedStyle(f);if(/hidden|clip/.test(k.overflow+k.overflowX+k.overflowY)){const b=f.getBoundingClientRect();if(r.right>b.right+2||r.bottom>b.bottom+2||r.left<b.left-2||r.top<b.top-2){g.push('scritta tagliata: '+nome(e));break}}f=f.parentElement}
 if(s.position!=='static'||px>8)testi.push([e,r,px]);
 let z=e,sf=null;while(z){const k=getComputedStyle(z);if(k.backgroundImage!=='none')break;const b=num(k.backgroundColor);if(b.length>=3&&(b[3]===undefined||b[3]>.95)){sf=b;break}z=z.parentElement}
 if(!z)sf=[255,255,255];if(sf){const t=num(s.color);if(t[3]===undefined||t[3]>.9){const a=lum(t.slice(0,3)),b=lum(sf.slice(0,3)),k=(Math.max(a,b)+.05)/(Math.min(a,b)+.05);if(k<2.4)g.push('si legge male, colore troppo simile allo sfondo: '+nome(e))}}}
for(let i=0;i<testi.length&&i<400;i++)for(let j=i+1;j<testi.length&&j<400;j++){const [a,p,pa]=testi[i],[b,q,pb]=testi[j];if(a.contains(b)||b.contains(a))continue;
 const w=Math.min(p.right,q.right)-Math.max(p.left,q.left),h=Math.min(p.bottom-pa*.2,q.bottom-pb*.2)-Math.max(p.top+pa*.28,q.top+pb*.28);if(w>4&&h>Math.min(pa,pb)*.25)g.push('due scritte una sull\'altra: '+nome(a)+' e '+nome(b))}
if(filo)g.push('scritta a filo del bordo del foglio, in stampa si taglia: '+filo);const alto=FISSA?basso:Math.max(d.scrollHeight,document.body.scrollHeight);return {guai:[...new Set(g)].slice(0,8),alto,testo:(document.body.innerText||'').trim().length}})"""


def _dentro(html: str, cartella: Path | None) -> str:
    """Le immagini della cartella di lavoro messe dentro la pagina. Solo quelle: altri file del computer la pagina non li può aprire."""
    import mimetypes
    import re
    from urllib.parse import unquote

    def dati(nome: str) -> str | None:
        if not cartella or re.match(r"(?:data|https?|file|blob):|[\\/]|[a-z]:", nome, re.I):
            return None
        p = (cartella / unquote(nome)).resolve()
        tipo = mimetypes.guess_type(p.name)[0] or ""
        if cartella.resolve() not in p.parents or not tipo.startswith("image/") or not p.is_file() or p.stat().st_size > 25_000_000:
            return None
        return f"data:{tipo};base64," + base64.b64encode(p.read_bytes()).decode()

    html = re.sub(r"""(\b(?:src|href)\s*=\s*)(["'])([^"'<>]+)\2""", lambda m: f"{m[1]}{m[2]}{d}{m[2]}" if (d := dati(m[3].strip())) else m[0], html, flags=re.I)
    return re.sub(r"""url\(\s*(["']?)([^"')]+)\1\s*\)""", lambda m: f"url({d})" if (d := dati(m[2].strip())) else m[0], html, flags=re.I)


def _html_pronto(html: str, w: float, h: float, cartella: Path | None = None, una: bool | None = None) -> str:
    """Il foglio: misure esatte, colori stampati come si vedono, niente script e niente da internet."""
    import re

    html = re.sub(r"<script\b.*?</script>|<(?:base|iframe|object|embed|frame|link|meta)\b[^>]*>", "", html, flags=re.S | re.I)
    html = _dentro(html, cartella)
    foglio = (f"<style>@page{{size:{w}mm {h}mm;margin:0}}html,body{{margin:0;padding:0}}*{{-webkit-print-color-adjust:exact!important;print-color-adjust:exact!important;box-sizing:border-box}}"
              "body{font-family:'Segoe UI',system-ui,sans-serif;display:flow-root}</style>")  # flow-root: il margine del primo titolo non sposta tutto il foglio
    if una:  # quello che esce dal foglio (macchie, forme decorative) si taglia: se no la stampa rimpicciolisce tutta la pagina per farcelo stare
        foglio = foglio.replace("</style>", f"html{{width:{w}mm;height:{h}mm;overflow:hidden!important}}body{{overflow:hidden!important;position:relative}}</style>")
    regola = "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; img-src data:; style-src 'unsafe-inline'; font-src data:\">"
    if re.search(r"<head[^>]*>", html, re.I):
        return re.sub(r"(<head[^>]*>)", lambda m: m.group(1) + "<meta charset=\"utf-8\">" + regola + foglio, html, count=1, flags=re.I)
    return f"<!doctype html><html lang=\"it\"><head><meta charset=\"utf-8\">{regola}{foglio}</head><body>{html}</body></html>" if "<body" not in html.lower() else f"{regola}{foglio}{html}"


async def impagina(html: str, uscite: list[Path], formato: str = "A4", una: bool | None = None, cartella: Path | None = None) -> dict:
    """Disegna una pagina html e la salva in PDF, PNG o JPG. {"guai": [...], "foto": [png], "pagine": n}. una = deve stare in un foglio solo."""
    from . import migliorie

    w, h = misure(formato)
    pw, ph = round(w * 96 / 25.4), round(h * 96 / 25.4)
    async with migliorie._Browser() as b:
        lavoro = b.profilo / "foglio"
        lavoro.mkdir(parents=True, exist_ok=True)
        (lavoro / "foglio.html").write_text(_html_pronto(html, w, h, cartella, una), encoding="utf-8")
        await b.misura(pw, ph)
        await b.manda("Page.navigate", url=(lavoro / "foglio.html").as_uri())
        for _ in range(60):
            if await b.js("document.readyState==='complete'&&location.href.endsWith('foglio.html')") is True:
                break
            await asyncio.sleep(0.1)
        if await b.js("location.href.endsWith('foglio.html')") is not True:
            raise RuntimeError("la pagina porta altrove")
        await b.js("document.fonts.ready.then(()=>1)")
        await asyncio.sleep(0.25)
        await b.manda("Emulation.setEmulatedMedia", media="print")
        x = await b.js(f"{_ESAME}({pw},{ph},{'true' if una else 'false'})") or {"guai": [], "alto": ph, "testo": 0}
        guai = list(x["guai"])
        if una and x["alto"] > ph + 1:
            guai.insert(0, f"non sta in un foglio solo: è più alto di {round((x['alto'] - ph) / 3.78)} mm. Stringi spazi e caratteri, o togli del testo")
        from pypdf import PdfReader

        async def stampa() -> bytes:
            return base64.b64decode((await b.manda("Page.printToPDF", printBackground=True, preferCSSPageSize=True, paperWidth=w / 25.4, paperHeight=h / 25.4, marginTop=0, marginBottom=0,
                                                   marginLeft=0, marginRight=0))["data"])

        pdf = await stampa()
        letto = PdfReader(io.BytesIO(pdf))
        if "data-pagina" in html:  # l'indice: a che pagina è finito ogni titolo si sa solo dopo averlo stampato
            dove = {}
            for nome, d in letto.named_destinations.items():
                try:
                    dove[str(nome).lstrip("/")] = letto.get_destination_page_number(d) + 1
                except Exception:  # noqa: BLE001 - senza il numero l'indice va bene lo stesso
                    continue
            if dove:
                await b.js(f"((d)=>document.querySelectorAll('[data-pagina]').forEach((e)=>{{e.textContent=d[e.dataset.pagina]||''}}))({json.dumps(dove)})")
                pdf = await stampa()
                letto = PdfReader(io.BytesIO(pdf))
        if una and len(letto.pages) > 1:  # un foglio solo vuol dire uno
            from pypdf import PdfWriter

            solo, b1 = PdfWriter(), io.BytesIO()
            solo.add_page(letto.pages[0])
            solo.write(b1)
            pdf = b1.getvalue()
            letto = PdfReader(io.BytesIO(pdf))
        pagine = len(letto.pages)
        nitido = min(3.0, 3600 / max(pw, ph))  # per la stampa e per i social: fino a 3 volte lo schermo
        await b.manda("Emulation.setDeviceMetricsOverride", width=pw, height=ph, deviceScaleFactor=nitido, mobile=False)
        quante = 1 if una else min(pagine, 4)
        foto = []
        for i in range(quante):
            foto.append(base64.b64decode((await b.manda("Page.captureScreenshot", format="png", captureBeyondViewport=True, clip={"x": 0, "y": i * ph, "width": pw, "height": ph, "scale": 1}))["data"]))
        for u in uscite:
            est = u.suffix.lower()
            if est == ".pdf":
                u.write_bytes(pdf)
            elif est == ".png":
                u.write_bytes(foto[0])
            elif est in (".jpg", ".jpeg"):
                from PIL import Image

                Image.open(io.BytesIO(foto[0])).convert("RGB").save(u, quality=93)
        return {"guai": guai, "foto": foto, "pagine": pagine}
