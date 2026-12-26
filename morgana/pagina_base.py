"""La base delle app che Morgana scrive: lo stile e gli attrezzi che servono quasi sempre, già fatti e già provati.

Chi scrive il programma mette <!--BASE--> nella testata e pensa a quello che l'app deve fare; colori, tasti, finestrelle, grafici, numeri
all'italiana, salvataggi e il motore dei giochi sono qui. Nel file consegnato la base c'è per intero (funziona da solo, senza internet);
quando il programma si rilegge per cambiarlo torna a essere una riga sola."""
import re

VERSIONE = 1
SEGNO = "<!--BASE-->"
_INTERA = re.compile(r"<!--BASE v\d+-->.*?<!--/BASE-->", re.S)
_SEGNO = re.compile(r"<!--\s*BASE\s*-->", re.I)
_LA_USA = re.compile(r"\bM\.(?:leggi|salva|euro|numero|el|avviso|finestra|chiedi|grafico|gioco|scarica|suono|data|oggi|vista)\s*\(")

CSS = """
:root{--tinta:265;--p:oklch(52% .17 var(--tinta));--p2:oklch(43% .15 var(--tinta));--pc:oklch(95% .03 var(--tinta));--accento:oklch(62% .17 calc(var(--tinta) + 140));
--sfondo:oklch(97.5% .008 var(--tinta));--carta:#fff;--testo:oklch(24% .03 var(--tinta));--tenue:oklch(50% .025 var(--tinta));--bordo:oklch(90% .012 var(--tinta));--su-p:#fff;
--ok:#15803d;--errore:#b91c1c;--attesa:#a16207;--r:16px;--ombra:0 1px 2px rgb(20 20 50/.06),0 8px 24px -12px rgb(20 20 50/.18);
--s1:var(--p);--s2:var(--accento);--s3:oklch(62% .13 calc(var(--tinta) + 70));--s4:oklch(66% .15 calc(var(--tinta) + 215));--s5:oklch(58% .15 calc(var(--tinta) + 300));--s6:oklch(72% .06 var(--tinta));color-scheme:light}
[data-tema=scuro]{--p:oklch(70% .15 var(--tinta));--p2:oklch(80% .11 var(--tinta));--pc:oklch(30% .055 var(--tinta));--accento:oklch(76% .15 calc(var(--tinta) + 140));--sfondo:oklch(17% .025 var(--tinta));
--carta:oklch(22.5% .03 var(--tinta));--testo:oklch(95% .01 var(--tinta));--tenue:oklch(75% .025 var(--tinta));--bordo:oklch(33% .035 var(--tinta));--su-p:oklch(17% .03 var(--tinta));
--ok:#4ade80;--errore:#fb8c8c;--attesa:#facc15;--ombra:0 10px 30px -14px rgb(0 0 0/.7);color-scheme:dark}
@supports not (color:oklch(50% .1 200)){:root{--p:hsl(var(--tinta) 55% 40%);--p2:hsl(var(--tinta) 55% 30%);--pc:hsl(var(--tinta) 60% 95%);--accento:#b4530a;--sfondo:#f6f6fa;--testo:#1d1b2e;--tenue:#5d5a70;--bordo:#e0dfe8;--s3:#0f8a8a;--s4:#7a8f1f;--s5:#a83279;--s6:#8a8aa5}
[data-tema=scuro]{--p:hsl(var(--tinta) 70% 72%);--p2:hsl(var(--tinta) 70% 82%);--pc:#2d2a45;--accento:#f0a04b;--sfondo:#14121f;--carta:#1e1b2e;--testo:#f2f0fa;--tenue:#b5b1c8;--bordo:#37334d;--su-p:#14121f}}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;min-height:100vh;min-height:100dvh;background:var(--sfondo);color:var(--testo);font:16px/1.5 'Segoe UI',system-ui,-apple-system,Roboto,sans-serif;-webkit-tap-highlight-color:transparent;overflow-wrap:break-word}
h1,h2,h3{line-height:1.2;margin:0;text-wrap:balance}h1{font-size:clamp(1.45rem,1.1rem + 1.6vw,2.1rem);font-weight:700;letter-spacing:-.015em}h2{font-size:1.2rem;font-weight:650}h3{font-size:1.02rem;font-weight:650}
p{margin:0}a{color:var(--p2)}[hidden]{display:none!important}
button,input,select,textarea{font:inherit;color:inherit}
button,.tasto{display:inline-flex;align-items:center;justify-content:center;gap:8px;min-height:44px;padding:8px 18px;border:1px solid var(--bordo);border-radius:12px;background:var(--carta);color:var(--testo);font-weight:600;cursor:pointer;text-decoration:none;
transition:transform .12s,background-color .15s,border-color .15s,box-shadow .15s,filter .15s;touch-action:manipulation;user-select:none;-webkit-user-select:none}
button:hover,.tasto:hover{border-color:var(--p);background:var(--pc)}button:active,.tasto:active{transform:scale(.97)}button:disabled{opacity:.5;cursor:not-allowed;transform:none}
button.primo,.tasto.primo{background:var(--p);border-color:transparent;color:var(--su-p);box-shadow:0 6px 16px -8px var(--p)}button.primo:hover,.tasto.primo:hover{filter:brightness(1.08);background:var(--p)}
button.leggero{background:transparent;border-color:transparent}button.leggero:hover{background:var(--pc)}button.pericolo{color:var(--errore)}button.pericolo:hover{border-color:var(--errore)}
button.tondo{width:44px;padding:0;border-radius:50%;flex:none}button.grande{min-height:54px;padding:12px 28px;font-size:1.1rem;border-radius:14px}
:focus-visible{outline:3px solid var(--p);outline-offset:2px}
input:not([type=checkbox],[type=radio],[type=range],[type=color],[type=file],[type=button],[type=submit]),select,textarea{width:100%;min-height:44px;padding:9px 13px;border:1px solid var(--bordo);border-radius:12px;background:var(--carta);transition:border-color .15s,box-shadow .15s}
input:not([type=checkbox],[type=radio]):focus,select:focus,textarea:focus{outline:0;border-color:var(--p);box-shadow:0 0 0 4px var(--pc)}
input[type=checkbox],input[type=radio]{width:22px;height:22px;accent-color:var(--p);flex:none;margin:0}input[type=range]{width:100%;accent-color:var(--p);min-height:36px}textarea{min-height:96px;resize:vertical}::placeholder{color:var(--tenue);opacity:.8}
.app{max-width:1080px;margin:0 auto;padding:clamp(16px,3vw,32px);display:grid;gap:clamp(14px,2vw,22px);align-content:start}.app>*{min-width:0}
.testata{display:flex;align-items:center;gap:14px;flex-wrap:wrap}.testata>div{min-width:0}.testata p{color:var(--tenue);font-size:.95rem}
.icona{display:grid;place-items:center;width:52px;height:52px;border-radius:16px;font-size:26px;flex:none;background:linear-gradient(140deg,var(--p),var(--p2));box-shadow:var(--ombra)}
.a-destra{margin-left:auto}.riga{display:flex;align-items:center;gap:10px;flex-wrap:wrap}.riga>input,.riga>select{flex:1 1 150px;width:auto}
.scheda{background:var(--carta);border:1px solid var(--bordo);border-radius:var(--r);padding:clamp(14px,2vw,22px);box-shadow:var(--ombra);display:grid;gap:14px;align-content:start;min-width:0}
.griglia{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,210px),1fr));gap:14px}.griglia:has(>.numero){grid-template-columns:repeat(auto-fit,minmax(min(46%,150px),1fr))}.due{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.7fr);gap:18px;align-items:start}
.modulo{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,160px),1fr));gap:12px;align-items:end}.campo{display:grid;gap:5px;font-size:.9rem;font-weight:600;color:var(--tenue);min-width:0}.campo>*{font-weight:400;color:var(--testo);font-size:1rem}
.spunta{display:flex;align-items:center;gap:10px;min-height:44px;cursor:pointer}
.numero{background:var(--carta);border:1px solid var(--bordo);border-radius:var(--r);padding:16px 18px;display:grid;gap:2px;box-shadow:var(--ombra);min-width:0}.numero b{font-size:clamp(1.35rem,1rem + 1.7vw,1.9rem);line-height:1.15;font-variant-numeric:tabular-nums;letter-spacing:-.02em;overflow-wrap:anywhere}
.numero span,.tenue{color:var(--tenue);font-size:.9rem}.numero.forte{background:linear-gradient(140deg,var(--p),var(--p2));color:var(--su-p);border-color:transparent}.numero.forte span{color:inherit;opacity:.92}
.elenco{list-style:none;margin:0;padding:0;display:grid;gap:8px}.elenco>li{display:flex;align-items:center;gap:12px;padding:10px 12px;border:1px solid var(--bordo);border-radius:12px;background:var(--carta);min-width:0;animation:m-entra .22s ease-out}.elenco>li>.cresce,.cresce{flex:1;min-width:0}
.elenco>li.fatto .cresce{text-decoration:line-through;color:var(--tenue)}
.vuoto{display:grid;justify-items:center;gap:8px;text-align:center;padding:34px 16px;color:var(--tenue)}.vuoto>:first-child{font-size:44px;line-height:1}
.pillola{display:inline-flex;align-items:center;gap:6px;padding:3px 11px;border-radius:99px;background:var(--pc);color:var(--p2);font-size:.85rem;font-weight:600;white-space:nowrap}.pillola.ok{color:var(--ok)}.pillola.errore{color:var(--errore)}
.linguette{display:flex;gap:4px;padding:4px;border-radius:14px;background:var(--pc);overflow-x:auto;scrollbar-width:none}.linguette button{flex:1 0 auto;border:0;background:transparent;box-shadow:none;min-height:40px;color:var(--p2)}.linguette button[aria-selected=true]{background:var(--carta);color:var(--testo);box-shadow:var(--ombra)}
.tabella{overflow-x:auto;border:1px solid var(--bordo);border-radius:14px;background:var(--carta)}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}th,td{padding:10px 13px;text-align:left;border-bottom:1px solid var(--bordo)}th{font-size:.84rem;color:var(--tenue);font-weight:600;white-space:nowrap}
tr:last-child td{border-bottom:0}.cifra{text-align:right;white-space:nowrap}
.progresso{height:10px;border-radius:99px;background:var(--pc);overflow:hidden}.progresso>i{display:block;height:100%;border-radius:99px;background:linear-gradient(90deg,var(--p),var(--accento));transition:width .35s ease-out}
.errore-campo{color:var(--errore);font-size:.88rem;font-weight:600}
.m-avvisi{position:fixed;left:0;right:0;bottom:18px;z-index:90;display:grid;justify-items:center;gap:8px;padding:0 14px;pointer-events:none}.m-avvisi>div{display:flex;align-items:center;gap:12px;max-width:520px;padding:11px 18px;border-radius:14px;background:oklch(26% .03 var(--tinta));background-color:#24213a;color:#fff;
font-weight:600;box-shadow:0 14px 34px -12px rgb(0 0 0/.5);pointer-events:auto;animation:m-entra .22s ease-out}.m-avvisi .errore{background-color:#991b1b}.m-avvisi .ok{background-color:#166534}.m-avvisi button{min-height:34px;padding:2px 12px;background:rgb(255 255 255/.16);background-color:#4b4763;border:0;color:#fff}
dialog.m-finestra{border:0;border-radius:20px;padding:0;width:min(94vw,440px);max-height:88vh;background:var(--carta);color:var(--testo);box-shadow:0 30px 80px -20px rgb(0 0 0/.55)}dialog.m-finestra::backdrop{background:rgb(15 12 30/.5);backdrop-filter:blur(3px)}
dialog.m-finestra[open]{animation:m-entra .2s ease-out}.m-finestra form{padding:22px;display:grid;gap:14px}.m-finestra .riga{justify-content:flex-end}
.m-grafico{width:100%;min-width:0;position:relative}.m-grafico svg{display:block;width:100%;overflow:visible;font:12px 'Segoe UI',system-ui,sans-serif}.m-grafico text{fill:var(--tenue)}.m-grafico .v{fill:var(--testo);font-weight:600}.m-grafico .fetta,.m-grafico .barra-g{transition:opacity .15s}.m-grafico svg:hover .barra-g:not(:hover),.m-grafico svg:hover .fetta:not(:hover){opacity:.55}
.legenda{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:.88rem;margin-top:8px}.legenda span{display:inline-flex;align-items:center;gap:7px}.legenda i{width:11px;height:11px;border-radius:3px;flex:none}
.m-gioco{display:grid!important;position:relative!important;inset:auto!important;height:auto!important;max-height:none!important;overflow:visible!important;gap:10px;justify-items:center;width:100%}.m-gioco .m-campo{position:relative;width:100%;margin:0 auto;border-radius:18px;overflow:hidden;box-shadow:0 20px 50px -24px rgb(0 0 0/.6)}.m-gioco canvas{display:block;width:100%;height:auto;touch-action:none;background:#101426}
.m-gioco .m-alto{display:flex;gap:10px;align-items:center;width:100%;font-weight:600;font-variant-numeric:tabular-nums}.m-gioco .m-alto button{min-height:40px}
.m-velo{position:absolute;inset:0;display:grid;place-content:center;justify-items:center;gap:12px;text-align:center;padding:20px;color:#fff;background-color:#0b0d1cd9;animation:m-entra .2s ease-out}.m-velo h2{font-size:clamp(1.5rem,5vw,2.4rem)}.m-velo p{max-width:34ch;line-height:1.45;color:#e6e8f5}
.m-comandi{display:none;gap:12px;justify-content:center}.m-comandi button{width:68px;height:60px;font-size:1.5rem;padding:0;touch-action:none}@media (hover:none),(pointer:coarse){.m-comandi{display:flex}}
@keyframes m-entra{from{opacity:0;transform:translateY(8px)}}
@media (max-width:820px){.due{grid-template-columns:minmax(0,1fr)}}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation-duration:.01ms!important;transition-duration:.01ms!important;scroll-behavior:auto!important}}
@media print{body{background:#fff}button,.m-avvisi,.linguette,.non-stampare{display:none!important}.scheda,.numero{box-shadow:none;break-inside:avoid}.app{padding:0}}
"""

JS = r"""
(function(){'use strict';
var M={versione:1},calmo=false;try{calmo=matchMedia('(prefers-reduced-motion: reduce)').matches}catch(e){}
var due=function(n){return (n<10?'0':'')+n};
var oggetto=function(v){return !!v&&typeof v==='object'&&!Array.isArray(v)};
M.calmo=calmo;
/* dati che restano: se sono rovinati si riparte dal valore di base */
M.leggi=function(chiave,base){var v;try{v=JSON.parse(localStorage.getItem(chiave))}catch(e){v=null}
if(v===null||v===undefined)return base===undefined?null:base;
if(base!==undefined&&base!==null){if(Array.isArray(base)!==Array.isArray(v)||typeof base!==typeof v)return base;if(oggetto(base))return Object.assign({},base,v)}return v};
M.salva=function(chiave,valore){try{localStorage.setItem(chiave,JSON.stringify(valore));return true}catch(e){M.avviso('Non riesco a salvare: troppi dati','errore');return false}};
M.record=function(chiave,punti){var prima=M.leggi('record-'+chiave,0),nuovo=punti>prima;if(nuovo)M.salva('record-'+chiave,punti);return {record:Math.max(prima,punti),nuovo:nuovo}};
/* numeri e date all'italiana */
M.numero=function(v,decimali){v=Number(v);if(!isFinite(v))return '–';return new Intl.NumberFormat('it-IT',decimali===undefined?{maximumFractionDigits:2,useGrouping:'always'}:{minimumFractionDigits:decimali,maximumFractionDigits:decimali,useGrouping:'always'}).format(v)};
M.euro=function(v){v=Number(v);return isFinite(v)?M.numero(v,2)+'\u00a0€':'–'};
M.percento=function(v,decimali){return isFinite(v)?M.numero(v*100,decimali||0)+'%':'–'};
M.leggiNumero=function(t){if(typeof t==='number')return t;t=String(t===null||t===undefined?'':t).replace(/[\s\u00a0€%']/g,'').replace('−','-');if(!/^[+-]?[\d.,]+$/.test(t)||!/\d/.test(t))return NaN;
if(t.indexOf(',')>=0){if(t.lastIndexOf('.')>t.lastIndexOf(','))t=t.replace(/,/g,'');else t=t.replace(/\./g,'').replace(',','.')}else if(/^[+-]?[1-9]\d{0,2}(\.\d{3})+$/.test(t))t=t.replace(/\./g,'');
return /^[+-]?(\d+\.?\d*|\.\d+)$/.test(t)?Number(t):NaN};
var giorno=function(d){if(d instanceof Date)return d;var m=/^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(d);return m?new Date(+m[1],m[2]-1,+m[3]):new Date(d)};
M.iso=function(d){d=giorno(d);return d.getFullYear()+'-'+due(d.getMonth()+1)+'-'+due(d.getDate())};
M.oggi=function(){return M.iso(new Date())};
M.data=function(d,come){d=giorno(d);if(isNaN(d))return '';if(come==='lunga')return d.toLocaleDateString('it-IT',{weekday:'long',day:'numeric',month:'long',year:'numeric'});if(come==='breve')return d.toLocaleDateString('it-IT',{day:'numeric',month:'short'});
return due(d.getDate())+'/'+due(d.getMonth()+1)+'/'+d.getFullYear()};
M.giorniTra=function(a,b){a=giorno(a);b=giorno(b);return Math.round((Date.UTC(b.getFullYear(),b.getMonth(),b.getDate())-Date.UTC(a.getFullYear(),a.getMonth(),a.getDate()))/864e5)};
M.durata=function(s){s=Math.max(0,Math.round(s));var o=Math.floor(s/3600),m=Math.floor(s%3600/60);return (o?o+':'+due(m):m)+':'+due(s%60)};
/* elementi: M.el('li.fatto#x',{onclick:f,title:'…'},'testo',figlio). Le scritte non diventano mai codice */
M.el=function(cosa,opzioni){var p=/^([a-z0-9]*)((?:[#.][\w-]+)*)$/i.exec(cosa)||[0,'div',''],e=document.createElement(p[1]||'div'),figli=[].slice.call(arguments,2);
(p[2].match(/[#.][\w-]+/g)||[]).forEach(function(x){if(x[0]==='#')e.id=x.slice(1);else e.classList.add(x.slice(1))});
if(opzioni!==null&&opzioni!==undefined&&(!oggetto(opzioni)||opzioni.nodeType)){figli.unshift(opzioni);opzioni=null}
Object.keys(opzioni||{}).forEach(function(k){var v=opzioni[k];if(v===null||v===undefined)return;if(k.slice(0,2)==='on'&&typeof v==='function')e.addEventListener(k.slice(2).toLowerCase(),v);
else if(k==='style'&&oggetto(v))Object.keys(v).forEach(function(s){if(s.indexOf('--')===0)e.style.setProperty(s,v[s]);else e.style[s]=v[s]});else if(k==='dataset')Object.assign(e.dataset,v);
else if(k==='class'||k==='className')String(v).split(/\s+/).forEach(function(c){if(c)e.classList.add(c)});else if(k==='testo')e.textContent=v;else if(k==='html'||k==='innerHTML')e.textContent=v;
else if(k in e&&typeof v!=='string'){try{e[k]=v}catch(x){e.setAttribute(k,v)}}else if(k==='value')e.value=v;else e.setAttribute(k,v)});
(function metti(l){l.forEach(function(f){if(f===null||f===undefined||f===false||f===true)return;if(Array.isArray(f))metti(f);else e.append(f.nodeType?f:String(f))})})(figli);return e};
var trova=function(d){return typeof d==='string'?document.querySelector(d):d};M.q=trova;
/* dove mettere un gioco o un grafico: una tela o un disegno non mostrano quello che contengono, quindi diventano un riquadro */
var posto=function(d,chi){var e=trova(d);if(!e){console.error(chi+': nella pagina non c\'è «'+d+'»');return null}if(/^(canvas|svg|img|video|input|textarea)$/i.test(e.tagName)){var n=M.el('div');n.id=e.id;n.className=e.getAttribute('class')||'';e.replaceWith(n);e=n}return e};
M.riempi=function(dove){var e=trova(dove);e.replaceChildren();var l=[].slice.call(arguments,1);(function metti(l){l.forEach(function(f){if(f===null||f===undefined||f===false)return;if(Array.isArray(f))metti(f);else e.append(f.nodeType?f:String(f))})})(l);return e};
M.vuoto=function(icona,titolo,testo){return M.el('div.vuoto',null,M.el('div',{'aria-hidden':'true'},icona),M.el('h3',null,titolo),testo?M.el('p',null,testo):null)};
/* messaggi in basso: M.avviso('Salvato','ok') oppure M.avviso('Cancellata',{annulla:f}) */
M.avviso=function(testo,o){o=typeof o==='string'?{tipo:o}:o||{};var c=document.querySelector('.m-avvisi');if(!c){c=M.el('div.m-avvisi',{role:'status','aria-live':'polite'});document.body.append(c)}
var via=function(){a.remove()},a=M.el('div.avviso',{class:o.tipo||''},M.el('span',null,testo),typeof o.annulla==='function'?M.el('button',{type:'button',onclick:function(){via();o.annulla()}},'Annulla'):null);
[].slice.call(c.children).forEach(function(x,i,l){if(x.firstChild.textContent===a.firstChild.textContent||i<l.length-1)x.remove()});c.append(a);setTimeout(via,o.tempo||(o.annulla?6500:3200));return a};
/* una finestrella con dei campi: restituisce i valori, o null se si annulla */
M.finestra=function(o){return new Promise(function(fatto){var vecchio=document.querySelector('dialog.m-finestra');if(vecchio)vecchio.remove();var campi=o.campi||[],voci={},err=M.el('p.errore-campo#errore-finestra',{role:'alert',hidden:true});
var esci=function(v){if(d.open)d.close();d.remove();fatto(v)};
var f=M.el('form',{novalidate:true,onsubmit:function(ev){ev.preventDefault();var r={},guaio='',quale=null;campi.forEach(function(c){var e=voci[c.nome],v=e.type==='checkbox'?e.checked:e.value.trim?e.value.trim():e.value;
if(c.tipo==='numero'||c.tipo==='euro'){var vuoto=v==='';v=vuoto?null:M.leggiNumero(v);if(!vuoto&&isNaN(v)&&!guaio){guaio='«'+(c.etichetta||c.nome)+'» deve essere un numero';quale=e}else if(!guaio&&v!==null&&((c.min!==undefined&&v<c.min)||(c.max!==undefined&&v>c.max))){guaio='«'+(c.etichetta||c.nome)+'»: '+(c.min!==undefined&&v<c.min?'almeno '+M.numero(c.min):'al massimo '+M.numero(c.max));quale=e}}
if(c.obbligatorio&&(v===''||v===null)&&!guaio){guaio='Manca «'+(c.etichetta||c.nome)+'»';quale=e}r[c.nome]=v});
if(!guaio&&typeof o.controlla==='function')guaio=o.controlla(r)||'';if(guaio){err.textContent=guaio;err.hidden=false;if(quale)quale.focus();return}esci(campi.length?r:true)}},
o.titolo?M.el('h2',null,o.titolo):null,o.testo?M.el('p',null,o.testo):null,campi.map(function(c){var e,id='campo-'+c.nome,v=c.valore;
if(c.opzioni){e=M.el('select',{id:id},c.opzioni.map(function(x){var k=Array.isArray(x)?x:[x,x];return M.el('option',{value:String(k[0])},k[1])}));if(v!==undefined)e.value=String(v)}
else if(c.tipo==='lungo')e=M.el('textarea',{id:id,placeholder:c.segnaposto});else if(c.tipo==='spunta'){e=M.el('input',{id:id,type:'checkbox'});e.checked=!!v}
else e=M.el('input',{id:id,type:{numero:'text',euro:'text',data:'date',ora:'time',colore:'color',mail:'email',telefono:'tel'}[c.tipo]||'text',placeholder:c.segnaposto,inputmode:c.tipo==='numero'||c.tipo==='euro'?'decimal':null,maxlength:c.massimo?String(c.massimo):null});
if(!c.opzioni&&c.tipo!=='spunta'&&v!==undefined&&v!==null)e.value=typeof v==='number'?String(v).replace('.',','):v;voci[c.nome]=e;
return c.tipo==='spunta'?M.el('label.spunta',null,e,c.etichetta||c.nome):M.el('label.campo',null,c.etichetta||c.nome,e)}),o.contenuto||null,err,
M.el('div.riga',null,o.annulla===false?null:M.el('button#annulla-finestra',{type:'button',onclick:function(){esci(null)}},o.annulla||'Annulla'),M.el('button.primo#ok-finestra',{type:'submit'},o.ok||'Salva')));
var d=M.el('dialog.m-finestra',{'aria-label':o.titolo||'Finestra',oncancel:function(e){e.preventDefault();esci(null)},onclick:function(e){if(e.target===d&&o.annulla!==false&&!campi.length)esci(null)}},f);document.body.append(d);if(d.showModal)d.showModal();else d.setAttribute('open','')})};
M.chiedi=function(testo,o){o=o||{};return M.finestra({titolo:o.titolo||'Sei sicuro?',testo:testo,ok:o.ok||'Sì',annulla:o.annulla||'No'}).then(function(v){return v===true})};
/* viste: <nav class="linguette"><button data-vista="id">…; mostra <section id="id" class="vista"> */
M.vista=function(id){document.querySelectorAll('.vista').forEach(function(v){v.hidden=v.id!==id;if(v.style.display==='none')v.style.display=''});document.querySelectorAll('[data-vista]').forEach(function(b){b.setAttribute('aria-selected',String(b.dataset.vista===id))});
document.dispatchEvent(new CustomEvent('vista',{detail:id}))};
document.addEventListener('click',function(e){var b=e.target.closest&&e.target.closest('[data-vista]');if(b)M.vista(b.dataset.vista)});
document.addEventListener('DOMContentLoaded',function(){var b=document.querySelector('[data-vista][aria-selected=true]')||document.querySelector('[data-vista]');if(b)M.vista(b.dataset.vista)});
/* grafici: M.grafico('#dove',{tipo:'colonne|barre|linee|area|torta',etichette:[…],valori:[…]|serie:{nome:[…]},unita:'€'}) */
var S='http://www.w3.org/2000/svg',svg=function(t,a,testo){var e=document.createElementNS(S,t);for(var k in a)e.setAttribute(k,a[k]);if(testo!==undefined)e.textContent=testo;return e},colore=function(i){return 'var(--s'+(i%6+1)+')'};
var tacche=function(basso,alto){if(alto===basso)alto=basso+1;var g=(alto-basso)/4,p=Math.pow(10,Math.floor(Math.log10(g))),s=[1,2,2.5,5,10].map(function(m){return m*p}).filter(function(m){return m>=g*.999})[0],l=[];for(var v=Math.floor(basso/s)*s;v<alto+s*.999;v+=s)l.push(+v.toFixed(10));return l};
M.grafico=function(dove,o){var casa=posto(dove,'M.grafico');if(!casa)return;casa.classList.add('m-grafico');var et=(o.etichette||[]).map(String),serie=o.serie&&!Array.isArray(o.serie)?o.serie:Array.isArray(o.serie)?o.serie.reduce(function(a,s,i){a[s.nome||'Serie '+(i+1)]=s.valori||s;return a},{}):{'':o.valori||[]};
var nomi=Object.keys(serie),tutti=[];nomi.forEach(function(n){serie[n]=serie[n].map(function(v){v=Number(v);return isFinite(v)?v:0});tutti=tutti.concat(serie[n])});var u=o.unita||'',scrivi=function(v){return u==='€'?(Math.abs(v)>=1000||Number.isInteger(v)?M.numero(v,0)+' €':M.euro(v)):M.numero(v)+(u?(u==='%'?'':' ')+u:'')};
if(casa._oss)casa._oss.disconnect();
if(!tutti.length||!et.length||tutti.every(function(v){return v===0})){casa.replaceChildren(M.vuoto('📊',o.vuoto||'Ancora niente da mostrare'));return}
var disegna=function(){var W=Math.max(220,casa.clientWidth||600),H=o.altezza||260,g,tipo=o.tipo||'colonne';casa._largo=casa.clientWidth;
if(tipo==='torta'){var tot=serie[nomi[0]].reduce(function(a,b){return a+Math.max(0,b)},0)||1,R=Math.min(H,W)/2-6,a0=-Math.PI/2;g=svg('svg',{viewBox:'0 0 '+W+' '+H,height:H,role:'img'});
serie[nomi[0]].forEach(function(v,i){if(v<=0)return;var a1=a0+Math.min(v/tot,.99999)*2*Math.PI,p=function(r,a){return (W/2+r*Math.cos(a)).toFixed(2)+' '+(H/2+r*Math.sin(a)).toFixed(2)},l=a1-a0>Math.PI?1:0,r=R*.62;
var f=svg('path',{class:'fetta',d:'M'+p(R,a0)+'A'+R+' '+R+' 0 '+l+' 1 '+p(R,a1)+'L'+p(r,a1)+'A'+r+' '+r+' 0 '+l+' 0 '+p(r,a0)+'Z',style:'fill:'+colore(i)+';stroke:var(--carta);stroke-width:2'});f.append(svg('title',{},et[i]+': '+scrivi(v)+' ('+M.percento(v/tot)+')'));g.append(f);a0=a1});
g.append(svg('text',{class:'v',x:W/2,y:H/2+2,'text-anchor':'middle',style:'font-size:20px'},scrivi(tot)),svg('text',{x:W/2,y:H/2+20,'text-anchor':'middle'},'totale'));
casa.replaceChildren(g,M.el('div.legenda',null,et.map(function(e,i){return serie[nomi[0]][i]>0?M.el('span',null,M.el('i',{style:{background:colore(i)}}),e+' '+M.percento(serie[nomi[0]][i]/tot)):null})));return}
var basso=Math.min(0,Math.min.apply(null,tutti)),alto=Math.max(0,Math.max.apply(null,tutti)),t=tacche(basso,alto),y0=t[0],y1=t[t.length-1];
if(tipo==='barre'){var passo=o.altezza?H/et.length:Math.max(24,18*nomi.length+14);H=Math.round(passo*et.length+4);var sx=Math.min(W*.36,Math.max.apply(null,et.map(function(e){return e.length}))*7+12),dx=scrivi(alto).length*7.5+10,X=function(v){return sx+(v-basso)/((alto-basso)||1)*(W-sx-dx)};g=svg('svg',{viewBox:'0 0 '+W+' '+H,height:H,role:'img'});
et.forEach(function(e,i){var m=Math.floor(sx/7);g.append(svg('text',{x:sx-8,y:i*passo+passo/2+4,'text-anchor':'end'},e.length>m?e.slice(0,m-1)+'…':e));nomi.forEach(function(n,k){var v=serie[n][i]||0,h=Math.min(26,(passo-8)/nomi.length),y=i*passo+passo/2-h*nomi.length/2+k*h,b=svg('rect',{class:'barra-g',x:Math.min(X(0),X(v)),y:y,width:Math.max(1,Math.abs(X(v)-X(0))),height:h-2,rx:4,style:'fill:'+colore(k)});
b.append(svg('title',{},(n?n+' · ':'')+e+': '+scrivi(v)));g.append(b,svg('text',{class:'v',x:Math.max(X(0),X(v))+6,y:y+h/2+3},scrivi(v)))})})}
else{var L=Math.max.apply(null,t.map(function(v){return scrivi(v).length}))*7+10,B=26,T=16,Y=function(v){return T+(y1-v)/((y1-y0)||1)*(H-T-B)},P=(W-L-8)/et.length;g=svg('svg',{viewBox:'0 0 '+W+' '+H,height:H,role:'img'});
t.forEach(function(v){g.append(svg('line',{x1:L,x2:W-4,y1:Y(v),y2:Y(v),style:'stroke:var(--bordo);stroke-width:'+(v===0?1.6:1)}),svg('text',{x:L-8,y:Y(v)+4,'text-anchor':'end'},scrivi(v)))});
var ogni=Math.ceil(Math.max.apply(null,et.map(function(e){return Math.min(e.length,14)}))*7/P);et.forEach(function(e,i){if(i%ogni===0)g.append(svg('text',{x:L+P*i+P/2,y:H-7,'text-anchor':'middle'},e.length>14?e.slice(0,13)+'…':e))});
nomi.forEach(function(n,k){if(tipo==='linee'||tipo==='area'){var pt=serie[n].map(function(v,i){return [L+P*i+P/2,Y(v)]}),d='M'+pt.map(function(p){return p[0].toFixed(1)+' '+p[1].toFixed(1)}).join('L');
if(tipo==='area'||nomi.length===1)g.append(svg('path',{d:d+'L'+pt[pt.length-1][0]+' '+Y(Math.max(0,y0))+'L'+pt[0][0]+' '+Y(Math.max(0,y0))+'Z',style:'fill:'+colore(k)+';opacity:.13'}));g.append(svg('path',{d:d,style:'fill:none;stroke:'+colore(k)+';stroke-width:2.6;stroke-linejoin:round;stroke-linecap:round'}));
pt.forEach(function(p,i){var c=svg('circle',{cx:p[0],cy:p[1],r:et.length>40?2:4.5,style:'fill:var(--carta);stroke:'+colore(k)+';stroke-width:2.4'});c.append(svg('title',{},(n?n+' · ':'')+et[i]+': '+scrivi(serie[n][i])));g.append(c)})}
else serie[n].forEach(function(v,i){var l=Math.min(54,P*.68/nomi.length),x=L+P*i+P/2-l*nomi.length/2+k*l,b=svg('rect',{class:'barra-g',x:x+1,y:Math.min(Y(v),Y(0)),width:Math.max(1,l-2),height:Math.max(v?1.5:0,Math.abs(Y(v)-Y(0))),rx:Math.min(5,l/4),style:'fill:'+colore(k)});b.append(svg('title',{},(n?n+' · ':'')+et[i]+': '+scrivi(v)));g.append(b);
if(nomi.length===1&&v&&scrivi(v).length*6.6<P)g.append(svg('text',{class:'v',x:x+l/2,y:v>0?Y(v)-5:Y(v)+13,'text-anchor':'middle'},scrivi(v)))})})}
g.setAttribute('aria-label',(o.titolo?o.titolo+'. ':'')+nomi.map(function(n){return (n?n+': ':'')+et.map(function(e,i){return e+' '+scrivi(serie[n][i]||0)}).join(', ')}).join('; ').slice(0,900));
casa.replaceChildren(g);if(nomi.length>1)casa.append(M.el('div.legenda',null,nomi.map(function(n,i){return M.el('span',null,M.el('i',{style:{background:colore(i)}}),n)})))};
disegna();if(window.ResizeObserver){casa._oss=new ResizeObserver(function(){requestAnimationFrame(function(){if(casa.clientWidth&&Math.abs((casa._largo||0)-casa.clientWidth)>4)disegna()})});casa._oss.observe(casa)}};
/* file */
M.scarica=function(nome,contenuto,tipo){var a=M.el('a',{href:URL.createObjectURL(contenuto instanceof Blob?contenuto:new Blob([contenuto],{type:(tipo||'text/plain')+';charset=utf-8'})),download:nome,style:{display:'none'}});document.body.append(a);a.click();setTimeout(function(){URL.revokeObjectURL(a.href);a.remove()},4000)};
M.csv=function(righe){return '\ufeff'+righe.map(function(r){return r.map(function(v){v=typeof v==='number'?String(v).replace('.',','):String(v===null||v===undefined?'':v);return /[;"\n]/.test(v)?'"'+v.replace(/"/g,'""')+'"':v}).join(';')}).join('\r\n')};
M.leggiCsv=function(t){t=String(t).replace(/^\ufeff/,'');var prima=t.split('\n')[0],s=[';','\t',','].sort(function(a,b){return prima.split(b).length-prima.split(a).length})[0],righe=[[]],v='',q=false;
for(var i=0;i<t.length;i++){var c=t[i];if(q){if(c==='"'){if(t[i+1]==='"'){v+='"';i++}else q=false}else v+=c}else if(c==='"')q=true;else if(c===s){righe[righe.length-1].push(v);v=''}else if(c==='\n'){righe[righe.length-1].push(v);v='';righe.push([])}else if(c!=='\r')v+=c}
righe[righe.length-1].push(v);return righe.filter(function(r){return r.some(function(x){return x.trim()})})};
M.apriFile=function(accetta){return new Promise(function(fatto){var i=M.el('input',{type:'file',accept:accetta||'',onchange:function(){var f=i.files[0];if(!f)return fatto(null);var l=new FileReader();l.onload=function(){fatto({nome:f.name,testo:String(l.result),file:f})};l.onerror=function(){fatto(null)};l.readAsText(f)}});i.click()})};
/* suoni: partono solo dopo il primo tocco */
var audio=null,toccato=false;['pointerdown','keydown'].forEach(function(t){addEventListener(t,function(){toccato=true},{capture:true,passive:true})});M.muto=false;
var note={ok:[[660,0,.09],[880,.09,.14]],punto:[[880,0,.07]],errore:[[200,0,.2]],fine:[[440,0,.14],[330,.15,.14],[220,.3,.3]],salto:[[320,0,.05],[520,.05,.09]],colpo:[[130,0,.1]],vinto:[[523,0,.1],[659,.1,.1],[784,.2,.1],[1047,.3,.25]],tic:[[1200,0,.025]]};
M.suono=function(quale){if(M.muto||!toccato)return;try{audio=audio||new (window.AudioContext||window.webkitAudioContext)();if(audio.state==='suspended')audio.resume();(typeof quale==='number'?[[quale,0,.1]]:note[quale]||note.punto).forEach(function(n){var o=audio.createOscillator(),g=audio.createGain(),t=audio.currentTime+n[1];
o.type=quale==='errore'||quale==='colpo'?'square':'triangle';o.frequency.value=n[0];g.gain.setValueAtTime(.0001,t);g.gain.exponentialRampToValueAtTime(.16,t+.012);g.gain.exponentialRampToValueAtTime(.0001,t+n[2]);o.connect(g);g.connect(audio.destination);o.start(t);o.stop(t+n[2]+.03)})}catch(e){}};
/* piccoli aiuti */
M.casuale=function(a,b){return Math.floor(Math.random()*(b-a+1))+a};M.limita=function(v,a,b){return Math.max(a,Math.min(b,v))};
M.mescola=function(l){l=l.slice();for(var i=l.length-1;i>0;i--){var k=M.casuale(0,i),t=l[i];l[i]=l[k];l[k]=t}return l};
M.urto=function(a,b){var ca=a.r!==undefined,cb=b.r!==undefined;if(ca&&cb)return Math.hypot(a.x-b.x,a.y-b.y)<a.r+b.r;if(!ca&&!cb)return a.x<b.x+b.w&&a.x+a.w>b.x&&a.y<b.y+b.h&&a.y+a.h>b.y;var c=ca?a:b,q=ca?b:a;return Math.hypot(c.x-M.limita(c.x,q.x,q.x+q.w),c.y-M.limita(c.y,q.y,q.y+q.h))<c.r};
/* il motore dei giochi: tela, tempo, comandi, pausa, punteggio, record, effetti */
M.gioco=function(dove,o){var casa=posto(dove,'M.gioco')||document.body.appendChild(M.el('div')),W=o.larghezza||480,H=o.altezza||640,tela=M.el('canvas',{role:'img','aria-label':o.titolo||'Gioco'}),c=tela.getContext('2d'),campo=M.el('div.m-campo',null,tela),premuti={},pezzi=[],scossa=0,ultimo=0,dito=null;
var g={w:W,h:H,c:c,ctx:c,larghezza:W,altezza:H,width:W,height:H,canvas:{width:W,height:H},tela:tela,stato:'pronto',punti:0,record:0,tempo:0,tasti:premuti,punta:{x:W/2,y:H/2,giu:false}},chiave=o.chiave||o.titolo||'gioco';
g.record=M.leggi('record-'+chiave,0);var eP=M.el('b#punti','0'),eR=M.el('b#record',M.numero(g.record)),bP=M.el('button#pausa',{type:'button','aria-label':'Pausa',onclick:function(){if(g.stato==='gioca')g.pausa();else if(g.stato==='pausa')g.riprendi();else g.avvia()}},'⏸ Pausa'),bS=M.el('button#suono',{type:'button','aria-label':'Suono',onclick:function(){M.muto=!M.muto;bS.textContent=M.muto?'🔇':'🔊'}},'🔊');
var sopra=M.el('div.m-alto',null,M.el('span','Punti ',eP),M.el('span.tenue','Record ',eR),M.el('span.a-destra'),bP,bS),DIR={sinistra:['ArrowLeft','a','A'],destra:['ArrowRight','d','D'],su:['ArrowUp','w','W'],giu:['ArrowDown','s','S'],azione:[' ','Enter']},virtuali={};
Object.keys(DIR).forEach(function(k){Object.defineProperty(g,k,{get:function(){return !!virtuali[k]||DIR[k].some(function(t){return premuti[t]})}})});
var sotto=M.el('div.m-comandi',null,(o.comandi||[]).map(function(k){return M.el('button',{type:'button','aria-label':k,onpointerdown:function(e){e.preventDefault();virtuali[k]=true;if(o.tasto)o.tasto(DIR[k][0],g);if(o.scorri&&k!=='azione')o.scorri(k,g)},onpointerup:function(){virtuali[k]=false},onpointerleave:function(){virtuali[k]=false},onpointercancel:function(){virtuali[k]=false}},{sinistra:'◀',destra:'▶',su:'▲',giu:'▼',azione:'●'}[k])}));
casa.classList.add('m-gioco');casa.replaceChildren(sopra,campo,sotto);
var misura=function(){var su=Math.min(Math.max(0,casa.getBoundingClientRect().top+scrollY),innerHeight*.4),coda=0,f=casa.parentElement;for(;f&&f!==document.documentElement;f=f.parentElement){var s=getComputedStyle(f);coda+=(parseFloat(s.paddingBottom)||0)+(parseFloat(s.marginBottom)||0)+(parseFloat(s.borderBottomWidth)||0)}var altro=sopra.offsetHeight+sotto.offsetHeight+(sotto.offsetHeight?20:10)+Math.max(10,Math.min(coda,innerHeight*.15)+2),l=Math.max(200,Math.min(W*1.6,(innerHeight-su-altro)*W/H));campo.style.maxWidth=sopra.style.maxWidth='min(100%,'+Math.round(l)+'px)'};
var nitida=function(){misura();var k=Math.min(3,Math.max(1,(tela.clientWidth||W)/W*(window.devicePixelRatio||1)));tela.width=Math.round(W*k);tela.height=Math.round(H*k);g._k=k};
var velo=function(titolo,testo,tasto){var v=campo.querySelector('.m-velo');if(v)v.remove();if(titolo)campo.append(M.el('div.m-velo',null,M.el('h2',titolo),testo?M.el('p',testo):null,M.el('button.primo.grande#gioca',{type:'button',onclick:function(e){e.stopPropagation();if(g.stato==='pausa')g.riprendi();else g.avvia()}},tasto)))};
var mostra=function(){eP.textContent=M.numero(g.punti)};
g.avvia=function(){g.punti=0;g.tempo=0;pezzi=[];scossa=0;g.stato='gioca';velo();bP.textContent='⏸ Pausa';if(o.inizia)o.inizia(g);mostra();if(document.activeElement&&document.activeElement.blur)document.activeElement.blur()};
g.pausa=function(){if(g.stato!=='gioca')return;g.stato='pausa';bP.textContent='▶ Riprendi';velo('Pausa','','Riprendi')};
g.riprendi=function(){if(g.stato!=='pausa')return;g.stato='gioca';bP.textContent='⏸ Pausa';velo();ultimo=0};
g.finisci=function(titolo,testo){if(g.stato==='finito')return;g.stato='finito';var r=M.record(chiave,g.punti);g.record=r.record;eR.textContent=M.numero(r.record);mostra();bP.textContent='▶ Gioca';M.suono(r.nuovo&&g.punti?'vinto':'fine');velo(titolo||'Fine!',(testo?testo+' ':'')+'Punti: '+M.numero(g.punti)+(r.nuovo&&g.punti?'. Nuovo record!':'. Record: '+M.numero(r.record)),'Gioca ancora')};
g.trema=function(n){if(!calmo)scossa=Math.min(18,n||8)};
g.scoppio=function(x,y,col,n){if(!calmo)for(var i=0;i<(n||14)&&pezzi.length<400;i++){var a=Math.random()*6.283,v=40+Math.random()*180;pezzi.push({x:x,y:y,vx:Math.cos(a)*v,vy:Math.sin(a)*v,v:.35+Math.random()*.4,t:0,r:1.5+Math.random()*3,c:col||'#ffd166'})}};
g.passo=function(dt){if(g.stato!=='gioca')return;g.tempo+=dt;if(o.aggiorna)o.aggiorna(dt,g);mostra()};
g.disegna=function(){c.setTransform(g._k,0,0,g._k,0,0);c.clearRect(0,0,W,H);c.save();if(scossa>.4){c.translate((Math.random()-.5)*scossa,(Math.random()-.5)*scossa)}if(o.disegna)o.disegna(c,g);
pezzi.forEach(function(p){c.globalAlpha=Math.max(0,1-p.t/p.v);c.fillStyle=p.c;c.beginPath();c.arc(p.x,p.y,p.r,0,7);c.fill()});c.globalAlpha=1;c.restore()};
var giro=function(t){if(!tela.isConnected)return;var dt=Math.min(.034,(t-(ultimo||t))/1000);ultimo=t;g.passo(dt);if(g.stato!=='pausa'){scossa*=.88;pezzi=pezzi.filter(function(p){p.t+=dt;p.x+=p.vx*dt;p.y+=p.vy*dt;p.vy+=260*dt;return p.t<p.v})}g.disegna();requestAnimationFrame(giro)};
var scrive=function(e){return /^(INPUT|TEXTAREA|SELECT)$/.test((e.target&&e.target.tagName)||'')};
addEventListener('keydown',function(e){if(scrive(e)||!tela.isConnected)return;var bottone=e.target&&e.target.tagName==='BUTTON';if(/^(Arrow|\s$)/.test(e.key)&&!(bottone&&e.key===' '))e.preventDefault();if((e.key==='p'||e.key==='P'||e.key==='Escape')&&!e.repeat){if(g.stato==='gioca')g.pausa();else if(g.stato==='pausa')g.riprendi();return}
if((e.key==='Enter'||e.key===' ')&&!bottone&&!e.repeat&&g.stato!=='gioca'){if(g.stato==='pausa')g.riprendi();else g.avvia();return}premuti[e.key]=true;if(g.stato==='gioca'&&!e.repeat){if(o.tasto)o.tasto(e.key,g);if(o.scorri)['sinistra','destra','su','giu'].forEach(function(k){if(DIR[k].indexOf(e.key)>=0)o.scorri(k,g)})}});
addEventListener('keyup',function(e){delete premuti[e.key]});addEventListener('blur',function(){premuti=g.tasti={};virtuali={}});document.addEventListener('visibilitychange',function(){if(document.hidden)g.pausa()});
var punto=function(e){var r=tela.getBoundingClientRect();g.punta.x=(e.clientX-r.left)/r.width*W;g.punta.y=(e.clientY-r.top)/r.height*H};
tela.addEventListener('pointerdown',function(e){punto(e);g.punta.giu=true;dito={x:e.clientX,y:e.clientY,t:Date.now(),s:false};try{tela.setPointerCapture(e.pointerId)}catch(x){}if(g.stato==='gioca'&&o.tocca)o.tocca(g.punta.x,g.punta.y,g)});
tela.addEventListener('pointermove',function(e){punto(e);if(dito&&g.stato==='gioca'&&o.scorri){var dx=e.clientX-dito.x,dy=e.clientY-dito.y;if(Math.max(Math.abs(dx),Math.abs(dy))>26){o.scorri(Math.abs(dx)>Math.abs(dy)?dx>0?'destra':'sinistra':dy>0?'giu':'su',g);dito={x:e.clientX,y:e.clientY,t:Date.now(),s:true}}}});
['pointerup','pointercancel'].forEach(function(t){tela.addEventListener(t,function(){g.punta.giu=false;dito=null})});
nitida();addEventListener('resize',nitida);addEventListener('load',nitida);if(window.ResizeObserver)new ResizeObserver(function(){requestAnimationFrame(nitida)}).observe(campo);velo(o.titolo||'Pronto?',o.istruzioni||'','Gioca');queueMicrotask(function(){if(o.inizia&&o.anteprima!==false&&g.stato==='pronto'){try{o.inizia(g)}catch(e){console.error(e)}g.punti=0;mostra()}requestAnimationFrame(giro)});return g};
window.M=M})();
"""

GUIDA = """LA BASE (già pronta e già provata: usala sempre nelle app; nei siti e nei giochi per quello che serve)
Nella <head>, dopo <meta charset> e viewport, scrivi la riga <!--BASE-->: porta lo stile e l'oggetto M. Non riscrivere quello che c'è già, non spiegarla, non cambiarla. Sotto, il tuo <style> solo
per quello che è particolare di questa app: è lì che le dai un carattere suo.
STILE. Colore: <style>:root{{--tinta:145}}</style> (29 rosso, 55 arancio, 90 giallo, 145 verde, 195 acqua, 255 blu, 295 viola, 350 rosa: quello dell'argomento). Tema scuro: <html lang="it" data-tema="scuro">.
Variabili: --p (principale) --p2 --pc (sfondo tenue) --accento --sfondo --carta --testo --tenue --bordo --ok --errore, --s1…--s6 per le serie. Usa quelle, non colori fissi, per scritte e sfondi.
Classi: .app (contenitore) .testata (con .icona, <div><h1><p></div>, .a-destra) .scheda .griglia .due (due colonne) .riga .modulo con <label class="campo">Nome <input></label> .spunta
.numero (<div class="numero"><b id="totale">0</b><span>Totale</span></div>, con .forte in evidenza) .elenco > li (con .cresce; .fatto) .vuoto .pillola .linguette .tabella > table (.cifra per i numeri) .progresso > i
.errore-campo. Tasti: button, .primo (uno per schermata), .leggero, .pericolo, .tondo (icona), .grande. Campi e tasti sono già belli e grandi al punto giusto.
Schede: <nav class="linguette"><button data-vista="spese">Spese</button>…</nav> e <section class="vista" id="spese">: si aprono da sole, non nasconderle tu (l'evento «vista» su document dice quale).
M.leggi(chiave, base) / M.salva(chiave, valore): dati che restano, già in JSON e già protetti.
M.euro(12.5) M.numero(1234.5) M.percento(0.2) M.leggiNumero("1.234,50") → 1234.5 o NaN. M.oggi() → "2026-05-20" M.data(iso) → 20/05/2026 M.data(iso, "lunga"|"breve") M.giorniTra(a, b) M.durata(secondi)
M.el("li.fatto#id", {{onclick: f, title: "…"}}, "testo", figlio…) crea un elemento, sicuro anche con testi dell'utente. M.riempi("#elenco", …figli) svuota e riempie. M.vuoto("🧾", "Ancora niente", "Aggiungi la prima spesa")
M.avviso("Salvato", "ok"|"errore") messaggio in basso; M.avviso("Cancellata", {{annulla: () => …}}) con il tasto per tornare indietro: meglio di una conferma. Nelle prove: testo(".avviso").
await M.finestra({{titolo, testo, ok, campi: [{{nome, etichetta, tipo: "testo|numero|euro|data|ora|lungo|spunta|colore", valore, opzioni: ["a", ["valore", "Scritta"]], obbligatorio: true, min, max, segnaposto}}],
controlla: (v) => "errore" o ""}}) → {{nome: valore}} o null. Nelle prove: scrivi("#campo-nome", "…"), tocca("#ok-finestra"), testo("#errore-finestra"). await M.chiedi("Cancello tutto?") → true/false.
M.grafico("#dove", {{tipo: "colonne|barre|linee|area|torta", etichette, valori (o serie: {{"2025": […], "2026": […]}}), unita: "€", altezza}}): si richiama a ogni cambiamento.
M.scarica("spese.csv", M.csv([["Data", "Importo"], …]), "text/csv") M.leggiCsv(testo) await M.apriFile(".csv") → {{nome, testo}} window.print() M.suono("ok|punto|errore|fine|salto|colpo|vinto|tic")
M.casuale(1, 6) M.mescola(lista) M.limita(v, min, max) M.urto(a, b) (rettangoli {{x,y,w,h}} o cerchi {{x,y,r}})
Le classi che cominciano con m- sono della base: non cambiarle.
GIOCHI con la tela: <div id="gioco"></div> vuoto (un div, non un canvas: la tela la mette lei) e const g = M.gioco("#gioco", {{titolo, istruzioni, larghezza: 480, altezza: 640, comandi: ["sinistra","destra","azione"], inizia(g) {{…tutto da capo…}}, aggiorna(dt, g) {{…dt in secondi…}},
disegna(c, g) {{…}}, tocca(x, y, g), scorri("su|giu|sinistra|destra", g), tasto(k, g)}}). Fa già: avvio, pausa, fine, «Gioca ancora», punti e record a schermo, tastiera (g.sinistra g.destra g.su g.giu g.azione), dito
(g.punta.x g.punta.y g.punta.giu), nitidezza, stessa velocità ovunque. Le misure del campo sono g.w e g.h. Tu: g.punti += 10 (il record lo tiene lei: g.record), g.finisci("Hai perso"), g.scoppio(x, y, colore), g.trema(8), M.suono. Disegna sfondo e personaggi curati (sfumature, ombre,
occhi, scie), non rettangoli nudi. Forme, colori e misure a caso si scelgono quando l'oggetto nasce, mai dentro disegna: lì tremerebbero. Nelle prove: tocca("#gioca"), g.passo(0.016) avanza il tempo a mano, testo("#punti"), g.stato ("pronto|gioca|pausa|finito"): per questo tieni g e lo stato del gioco in variabili globali (let o const fuori dalle funzioni).
I giochi da tavolo, di carte, di parole o quiz falli con gli elementi della pagina, senza M.gioco."""


def _una_riga(testo: str) -> str:
    """Tutta su una riga: così i numeri di riga degli errori sono quelli del programma, non della base."""
    return " ".join(r.strip() for r in testo.strip().splitlines())


BLOCCO = f"<!--BASE v{VERSIONE}--><style>{_una_riga(CSS)}</style><script>{_una_riga(JS)}</script><!--/BASE-->"


def smonta(html: str) -> str:
    """La pagina com'è stata scritta: la base torna una riga sola."""
    return _INTERA.sub(SEGNO, html)


def monta(html: str) -> str:
    """La pagina intera, con la base dentro. Se il programma la usa ma ha dimenticato il segno, lo si mette."""
    testo = smonta(html)
    if not _SEGNO.search(testo):
        if not _LA_USA.search(testo) or re.search(r"\b(?:const|let|var|class|function)\s+M\b|window\.M\s*=", testo):
            return testo
        testa = re.search(r"</title>|<head[^>]*>", testo, re.I)
        testo = testo[:testa.end()] + SEGNO + testo[testa.end():] if testa else SEGNO + testo
    prima = True

    def metti(_):
        nonlocal prima
        blocco, prima = (BLOCCO if prima else ""), False
        return blocco

    return _SEGNO.sub(metti, testo)
