// Morgana viva: il suo disegno diviso in tanti pezzi (una settantina: ogni ciocca, occhi, iridi, ciglia, sopracciglia,
// bocche, braccia, gonna, cappotto, gambe) che si muovono ognuno per conto suo. La testa si gira seguendo i punti presi dai disegni in cui
// guarda a sinistra, a destra, in su e in giù; ogni ciocca pende dalla sua radice e ondeggia con il suo peso; le palpebre
// scendono davvero; e quando prova qualcosa si vede, con i segni dei fumetti accanto alla testa.
//
// I pezzi stanno in web/viva: il busto (figura.webp), dalla vita in giù e la schiena (intera.webp), le braccia in posa (pose.webp), le facce disegnate (visi.webp), lei seduta
// (seduta.webp, solo per la barra) e viva.json, che dice dove va ognuno. Le espressioni sono in viva_facce.js. I disegni di partenza in web/volto non cambiano.
// Nella finestra e nelle chiamate si vede tutta intera fin dall'inizio: nasce da una sfera di luce (viva_scintille.js).
// Niente librerie: tutti i conti li fa la scheda video in un colpo solo, anche quella piccola di un telefono.
// Stesse funzioni di avatar2d.js e avatar_vrm.js (avviaAvatar → carica, gesto, saluta…), più sentimento(nome, secondi).
// Con sprite = true non si anima da sola: dà i fotogrammi per la figura piccola sulla barra delle app (hud_figura.py).
// Con guidata = true è viva come nella finestra, ma il tempo glielo dà chi la usa (avanza): la figura piccola dal vivo
// (hud_viva_lavoro.js), che gira senza una pagina attorno.
import { segniniDaFumetto, SEGNI, foglioVuoto } from './viva_segni.js';
import { pezziSeduti, BORDO, FONDO } from './avatar_seduta.js';
import { SENTIMENTI, VOLTI, VISI, ROSSE, SPALANCATE, FACCE, BOCCHE_NUOVE, SENZA_IRIDE, foglioFacce } from './viva_facce.js';
import { scintille } from './viva_scintille.js';
export { SENTIMENTI };

const CARTELLA = '/static/viva/';
const tra = (v, a, b) => Math.min(b, Math.max(a, v));
const liscio = (a, b, x) => { const t = tra((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const campana = (f, a, b) => liscio(a, a + (b - a) * 0.3, f) * (1 - liscio(b - (b - a) * 0.3, b, f));

// i punti del disegno (in pixel del mezzo busto, 1254 × 1254)
const COLLO = [628, 455], VITA = [629, 1240], CUTE = [629, 200];
// le braccia sono fatte di pezzi veri: giù (intero) e piegato (manica alta, avambraccio e tre mani), con spalla, gomito e polso.
// I pezzi sono quelli del braccio a destra; l'altro è lo stesso, girato attorno all'asse del corpo
const SPALLA = [908, 655], ARTI = { giu: { gomito: [1009, 1122], polso: [1196, 1588], verso: [0.372, 0.928] }, piegato: { gomito: [1013, 1146], polso: [1109, 703], verso: [0.208, -0.978] } };
// a figura intera: le gambe vanno dall'anca alla caviglia (il piede resta a terra da solo), la stoffa pende dalla vita.
// Ogni pezzo di stoffa: da dove pende, dove arriva, quanto è rigido, quanto si muove con l'aria, e da che parte si apre
const ANCA = 1400, CAVIGLIA = { s: [404, 2876], d: [915, 2876] }, VESTE = [
  { da: [372, 1180], a: [150, 2750], dura: 9, vento: 0.011, lato: 1 }, { da: [880, 1180], a: [1110, 2750], dura: 8.2, vento: 0.011, lato: -1 },   // i due lembi del cappotto
  { da: [400, 1230], a: [330, 1640], dura: 26, vento: 0.016, lato: 0.7 }, { da: [536, 1262], a: [565, 1650], dura: 19, vento: 0.026, lato: 0.1 }, { da: [860, 1300], a: [900, 1665], dura: 24, vento: 0.016, lato: -0.7 },   // gonna, nastro, gonna
  { da: [866, 1312], a: [1093, 2847], dura: 6.4, vento: 0.012, lato: -0.25 },   // la cinghia che pende
];
// seduta sul bordo della barra o di una finestra (avatar_seduta.js): dove passa il bordo e cosa si inquadra
export const SEDUTA = { bordo: BORDO, vista: [629, -450, 2762.5, 10, 9999] };
// piccola sul bordo, seduta o in piedi: la stessa inquadratura attorno al bordo (tanto sopra, tanto sotto), così passa da una posa
// all'altra senza che cambi niente intorno. In piedi il bordo passa sotto le suole
const TERRA = 3366, SOPRA = 3760, SOTTO = 1131.5, attornoA = (y) => [629, y - SOPRA, y + SOTTO, 10, 9999];
export const PICCOLA = { sale: TERRA - BORDO, quota: SOPRA / (SOPRA + SOTTO), viste: { seduta: attornoA(BORDO), piedi: attornoA(TERRA) } };
const ASSE = 1261, B_ALTO = 5, POSTI_ARTI = { giu: 1, m_ciao: 2, m_indice: 3, m_vittoria: 4, alta: 6 };
// le pose disegnate con le braccia intere (pose.webp). Per ogni braccio: di quanto parte girato attorno alla spalla e al gomito (poi arriva al disegno);
// prima: quale braccio sta dietro; viso: il punto del viso che le mani toccano e devono seguire; vive: come si muove mentre resta lì
const POSE_BRACCIA = {
  fianchi: { d: [-0.04, -0.22], s: [-0.04, -0.22], vive: (q, onda) => [0.008 * onda(1.5), 0.012 * onda(1.5, 0.6)] },
  mento: { d: [0.03, 0.26], s: [-0.03, -0.2], prima: 'd', viso: [700, 400], vive: (q, onda) => [0.006 * onda(1.3), 0.02 * onda(0.9, 0.4)] },
  pollice: { s: [0.03, 0.3], d: [-0.03, -0.2], vive: (q, onda, l) => [0, l === 's' ? 0.1 * Math.max(0, Math.sin((q - 0.45) * 9)) * liscio(0.45, 0.6, q) * (1 - liscio(1.6, 1.9, q)) + 0.015 * onda(1.4) : 0.01 * onda(1.4)] },
  cuore: { d: [0.03, 0.24], s: [0.03, 0.24], vive: (q, onda) => [0.02 * onda(5.2), 0.012 * onda(5.2, 0.5)] },
  guance: { d: [0.03, 0.24], s: [0.03, 0.24], viso: [629, 400], vive: () => [0, 0] },
  guancia: { s: [0.03, 0.24], pezzo: 'guance', viso: [560, 380], vive: () => [0, 0] },
  presenta: { d: [0.04, 0.34], s: [0.04, 0.34], vive: (q, onda) => [0.012 * onda(1.7), 0.05 * onda(1.7, 0.5)] },
};
// cosa si inquadra: centro x, da che altezza a che altezza, larghezza minima, e dove comincia a sfumare in basso
const INQUADRATURE = {
  mezzo: [629, -48, 1186, 1010, 1030], primo: [629, -40, 720, 640, 610], intera: [629, -190, 3530, 1500, 9999],
};
const OCCHI = ['aperti', 'chiusi', 'felici', 'sorpresi', 'socchiusi', 'arrabbiati', 'tristi', 'occhiolino'];
const BOCCHE = ['chiusa', 'a', 'riso', 'o', 'e', 'broncio', 'u', 'sorriso', ...BOCCHE_NUOVE];
const APRI = { a: 1, riso: 0.8, o: 0.7, e: 0.4, u: 0.25, urlo: 1, lingua: 0.3, denti: 0.2 };
const GIA_CHIUSI = new Set(['chiusi', 'felici']);
// quanto si vede ogni gruppo di pezzi: il posto di ognuno nella tabella delle trasparenze
const F_SEMPRE = 0, F_OCCHI = 5, F_CIGLIA = 13, F_BOCCHE = 21, F_GUANCE = 29, F_SOPRA = 30, F_SOTTO = 31, F_IRIDI = 32, F_FACCE = 40, F_QUANTI = 64;
// le facce disegnate hanno la loro tabella: occhi (con iride e ciglia), sopracciglia, le stesse sopra la frangia, bocche, lacrime, rossori
const V_OCCHI = 0, V_CIGLIO = 12, V_SOPRA = 24, V_BOCCHE = 36, V_LACRIME = 48, V_ROSSE = 60;
const postoBocca = (i) => (i < 8 ? F_BOCCHE + i : F_FACCE + FACCE.indexOf(BOCCHE[i]));

const VERTICI = `
  precision highp float;
  attribute vec2 aP, aUv;
  attribute vec4 aLati, aSuGiu;          // quanto si sposta con la testa tutta a sinistra, a destra, in su, in giù
  attribute vec4 aC;                     // le due ciocche che segue: numero e distanza dalla radice (0-1) di ognuna (iridi: dove sta l'apertura dell'occhio)
  attribute vec4 aW;                     // testa, aria nei capelli, giro del busto, posto nella tabella delle trasparenze
  attribute vec4 aE;                     // palpebra sinistra e destra (capelli e stoffa: quanto segue le due ciocche); sopracciglio (da fuori a dentro) e quale; braccia: quanto gira il polso; stoffa: quanto fa l'onda; gambe: stivale, -, da anca (0) a caviglia (1)
  attribute vec4 aA;                     // mento, braccia (2 = dalla spalla, 3 = dal gomito in poi) o gambe (-1, -2), petto, quanto segue il bacino (iridi: i bordi della figurina)
  uniform vec4 vista, posa, aria, corpo, corpo2, ciglia, arto, snodi, bacino, stoffa, piedi[2];   // bacino: x, y, giro; piede: x, y, giro alla caviglia, ginocchio
  uniform vec2 palpebre, sguardo, punto;
  uniform float apri, ferma, corto;
  uniform float dietro;                  // 1: sta ancora tutta dietro il bordo da cui spunta, e lì finisce
  uniform vec4 cio[60], forze[16];
  varying vec2 vUv; varying vec3 vF;     // vF: quanto si vede, dov'era nel disegno, dov'è adesso
  #ifdef IRIDE
  varying vec2 vMaschera; varying vec4 vBordi;
  #endif
  vec2 ruota(vec2 p, vec2 c, float a) { float s = sin(a), k = cos(a); p -= c; return c + vec2(p.x * k - p.y * s, p.x * s + p.y * k); }
  void main() {
    vec4 q = forze[int(floor(aW.w / 4.0) + 0.5)]; float r = mod(aW.w, 4.0), f = r < 0.5 ? q.x : r < 1.5 ? q.y : r < 2.5 ? q.z : q.w;
    if (f < 0.003) { gl_Position = vec4(3.0, 3.0, 3.0, 1.0); return; }
    vec2 p = aP; vUv = aUv;
    float lid = aC.x > -0.5 ? 0.0 : aE.x * palpebre.x + aE.y * palpebre.y; p.y += lid;
  #ifdef IRIDE
    vUv += (vec2(0.0, lid) - sguardo) * punto; vMaschera = aC.zw; vBordi = aA;
  #else
    if (aE.w > 0.5) p.y += mix(ciglia.z, ciglia.w, aE.z); else if (aE.w < -0.5) p.y += mix(ciglia.x, ciglia.y, aE.z);
    p.y += aA.x * apri;
    if (aA.y > 1.5) {   // braccio a pezzi: prima il polso, poi il gomito, poi tutto attorno alla spalla
      p = ruota(p, snodi.zw, arto.z * aE.z); p = ruota(p, snodi.xy, arto.y * (aA.y - 2.0));
      p.y -= corto * (min(aA.y - 2.0, 1.0) > 0.5 ? snodi.y - ${SPALLA[1].toFixed(1)} : max(0.0, p.y - ${SPALLA[1].toFixed(1)}));   // il gomito viene avanti: visto di fronte, il braccio si accorcia
      p = ruota(p, vec2(arto.w > 0.5 ? ${(ASSE - SPALLA[0]).toFixed(1)} : ${SPALLA[0].toFixed(1)}, ${SPALLA[1].toFixed(1)}), arto.x);
    }
    if (aC.x > -0.5) {   // ogni ciocca gira attorno alla sua radice, la punta più della base
      vec4 a = cio[int(aC.x + 0.5)], b = cio[int(aC.z + 0.5)]; vec2 o = p;
      p += aE.x * (ruota(o, a.zw, a.x * aC.y + a.y * aC.y * aC.y) - o) + aE.y * (ruota(o, b.zw, b.x * aC.w + b.y * aC.w * aC.w) - o);
      p = mix(p, o, ferma * smoothstep(960.0, 1140.0, aP.y));   // a figura intera le punte in basso combaciano con il resto
    }
    p.x += (1.0 - ferma * smoothstep(960.0, 1140.0, aP.y)) * aW.y * (aP.x < 629.0 ? mix(aria.x, aria.y, smoothstep(500.0, 1150.0, aP.y)) : mix(aria.z, aria.w, smoothstep(500.0, 1150.0, aP.y)));
    if (aA.y > -0.5) p.x += stoffa.y * aE.z * (1.0 - step(0.5, abs(aE.w))) * (1.0 - step(1.5, aA.y)) * (sin(aP.y * 0.0058 + aP.x * 0.0036 - stoffa.x) + 0.45 * sin(aP.y * 0.0113 - aP.x * 0.005 - stoffa.z));
    p = mix(p, ruota(p, vec2(${VITA.map((v) => v.toFixed(1))}), bacino.z) + bacino.xy, aA.w);
    if (aA.y < -0.5) {   // la gamba: in cima segue il bacino, in fondo il piede; in mezzo il ginocchio
      vec4 o = aA.y > -1.5 ? piedi[0] : piedi[1]; vec2 c = aA.y > -1.5 ? vec2(${CAVIGLIA.s.map((v) => v.toFixed(1))}) : vec2(${CAVIGLIA.d.map((v) => v.toFixed(1))});
      p = mix(p, ruota(p, c, o.z), aE.x);
      p = mix(ruota(p, vec2(${VITA.map((v) => v.toFixed(1))}), bacino.z) + bacino.xy + vec2(corpo.w, 0.0), p + o.xy, aE.z); p.x += o.w * sin(3.14159 * aE.z);
    }
    p.x += aA.z * corpo2.x;
  #endif
    p += aLati.xy * posa.x + aLati.zw * posa.y + aSuGiu.xy * posa.z + aSuGiu.zw * posa.w;
    p = mix(p, ruota(p, vec2(${COLLO.map((v) => v.toFixed(1))}), corpo2.w), aW.x); p.y += corpo2.y * aW.x;   // seduta la testa sta un poco più giù
    // il busto: si gira un poco con la testa, respira, si piega sul bacino e porta con sé tutto il resto
  #ifdef IRIDE
    float yb = aP.y;
  #else
    float yb = aA.y > 1.5 ? 880.0 : aA.w > 0.99 ? 1240.0 : aP.y;   // il braccio segue la spalla tutto insieme, anche quando la mano è in alto
  #endif
    float su = 1.0 - smoothstep(780.0, 1230.0, yb);
    p.x += aW.z * corpo.x * su; p.y -= corpo.y * su;
    p = mix(p, ruota(p, vec2(${VITA.map((v) => v.toFixed(1))}), corpo.z), 1.0 - smoothstep(880.0, 1240.0, yb));
    if (aA.y > -0.5 || aC.x > -0.5) p.x += corpo.w;
  #ifndef IRIDE
    if (abs(aE.w) > 0.5 && f < 0.9) f *= smoothstep(0.1, 0.4, aE.z);   // sopra i capelli il sopracciglio svanisce verso la tempia
  #endif
    vF = vec3(f, aP.y, dietro < 0.5 && aA.y > 1.5 ? -9999.0 : p.y);
    gl_Position = vec4(p.x * vista.x + vista.z, p.y * vista.y + vista.w, 0.0, 1.0);
  }`;
const FRAMMENTI = `
  #ifdef GL_FRAGMENT_PRECISION_HIGH
  precision highp float;
  #else
  precision mediump float;
  #endif
  uniform sampler2D mappa;
  uniform float luce;
  uniform float taglio;
  uniform vec3 tinta;
  varying vec2 vUv; varying vec3 vF;
  uniform float orlo;
  #ifdef IRIDE
  varying vec2 vMaschera; varying vec4 vBordi;
  #endif
  void main() {
    vec4 c = texture2D(mappa, vUv);
  #ifdef IRIDE
    vec2 d = step(vBordi.xy, vUv) * step(vUv, vBordi.zw); c *= d.x * d.y * texture2D(mappa, vMaschera).a;
  #endif
    c.rgb += tinta * luce * c.a;
    gl_FragColor = c * (vF.x * (1.0 - smoothstep(taglio - 34.0, taglio, vF.y)) * (1.0 - smoothstep(orlo - 3.0, orlo + 3.0, vF.z)));
  }`;
// i segni dei fumetti: rettangoli semplici
const V_SEGNI = 'precision highp float; attribute vec2 aP, aUv; uniform vec4 vista; varying vec2 vUv; void main() { vUv = aUv; gl_Position = vec4(aP.x * vista.x + vista.z, aP.y * vista.y + vista.w, 0.0, 1.0); }';
const F_SEGNI = 'precision mediump float; uniform sampler2D mappa; uniform float forza; uniform vec3 tinge; varying vec2 vUv; void main() { gl_FragColor = texture2D(mappa, vUv) * vec4(tinge, 1.0) * forza; }';
const ATTRIBUTI = [['aP', 2], ['aUv', 2], ['aLati', 4], ['aSuGiu', 4], ['aC', 4], ['aW', 4], ['aE', 4], ['aA', 4]], PASSO = 28;

function programma(gl, vertici, frammenti, prima = '') {
  const p = gl.createProgram();
  for (const [tipo, testo] of [[gl.VERTEX_SHADER, vertici], [gl.FRAGMENT_SHADER, frammenti]]) {
    const s = gl.createShader(tipo); gl.shaderSource(s, prima + testo); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS) && !gl.isContextLost()) throw new Error(gl.getShaderInfoLog(s));
    gl.attachShader(p, s);
  }
  gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS) && !gl.isContextLost()) throw new Error(gl.getProgramInfoLog(p));
  const n = { p, a: {}, u: {} };
  for (let i = gl.getProgramParameter(p, gl.ACTIVE_ATTRIBUTES) - 1; i >= 0; i--) { const { name } = gl.getActiveAttrib(p, i); n.a[name] = gl.getAttribLocation(p, name); }
  for (let i = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS) - 1; i >= 0; i--) { const { name } = gl.getActiveUniform(p, i); n.u[name.replace('[0]', '')] = gl.getUniformLocation(p, name); }
  return n;
}

const immagini = new Map();
async function senzaPagina(url) {   // in un lavoro in sottofondo le <img> non ci sono
  const r = await fetch(url); if (!r.ok) throw new Error(`non trovo ${url}`);
  return createImageBitmap(await r.blob(), { premultiplyAlpha: 'premultiply' });
}
function immagine(url) {   // la stessa per la finestra e per il pannello
  if (!immagini.has(url) && typeof Image === 'undefined') { const p = senzaPagina(url); p.catch(() => immagini.delete(url)); immagini.set(url, p); }
  if (!immagini.has(url)) {
    immagini.set(url, new Promise((si, no) => {
      const i = new Image(); i.decoding = 'async'; i.onload = () => si(i);
      i.onerror = () => { immagini.delete(url); no(new Error(`non trovo ${url}`)); }; i.src = url;
    }));
  }
  return immagini.get(url);
}

// --- le misure di ogni punto (una volta sola) ---------------------------------------------------------------------------
/** Quanto si sposta un punto quando la testa è tutta girata: la superficie elastica che passa dai punti presi dai disegni. */
function lastra(l, x, y) {
  const X = (x - 629) / 400, Y = (y - 300) / 400, n = l.p.length, u = new Float64Array(n + 3); u[n] = 1; u[n + 1] = X; u[n + 2] = Y;
  for (let i = 0; i < n; i++) { const dx = X - l.p[i][0], dy = Y - l.p[i][1], r = dx * dx + dy * dy; u[i] = r * Math.log(r + 1e-9); }
  const s = (w) => { let t = 0; for (let i = 0; i < n + 3; i++) t += w[i] * u[i]; return t; };
  return [s(l.sin[0]), s(l.sin[1]), s(l.des[0]), s(l.des[1]), s(l.su[0]), s(l.su[1]), s(l.giu[0]), s(l.giu[1])];
}
/** A che punto della ciocca siamo: 0 alla radice, 1 alla punta. */
function lungo(c, x, y) {
  let meglio = 1e9, dove = 0;
  for (let i = 1, fatti = 0; i < c.punti.length; i++) {
    const [ax, ay] = c.punti[i - 1], [bx, by] = c.punti[i], dx = bx - ax, dy = by - ay, l2 = dx * dx + dy * dy, l = Math.sqrt(l2);
    const k = tra(((x - ax) * dx + (y - ay) * dy) / l2, 0, 1), d = Math.hypot(x - ax - dx * k, y - ay - dy * k);
    if (d < meglio) { meglio = d; dove = fatti + l * k; }
    fatti += l;
  }
  return [dove / c.lungo, meglio];
}
/** Le due ciocche che un punto della chioma segue, e quanto: cambia piano da un punto all'altro, così la chioma non si strappa. */
function seguite(ciocche, x, y) {
  const v = []; ciocche.forEach((c, i) => { if (c.davanti) return; const [t, d] = lungo(c, x, y); v.push([Math.exp(-d * d / 1500), i, t]); });
  v.sort((a, b) => b[0] - a[0]); const [a, b, z] = v, pa = a[0] - z[0] + 1e-6, pb = b[0] - z[0], quanto = liscio(0, 0.3, a[0]) / (pa + pb);
  return [a[1], a[2], b[1], b[2], pa * quanto, pb * quanto];
}
/** Di quanto scende la palpebra in quel punto a occhio tutto chiuso. */
function palpebra([ax, ay, aw, ah], x, y) {
  const chiuso = ay + ah * 0.8, basso = ay + ah, giu = chiuso - ay;
  const lato = liscio(ax - 46, ax + 4, x) * (1 - liscio(ax + aw - 4, ax + aw + 46, x));
  if (y <= ay) return lato * giu * liscio(ay - 48, ay - 16, y);
  if (y <= basso) return lato * (giu + (chiuso - basso - giu) * (y - ay) / ah);
  return lato * (chiuso - basso) * (1 - liscio(basso, basso + 14, y));
}
const peso = {   // quanto ogni punto segue l'inclinazione della testa
  dietro: (x, y) => 1 - liscio(190, 620, Math.hypot(x - CUTE[0], y - CUTE[1])),
  davanti: (x, y) => 1 - liscio(372, 640, y),
  corpo: (x, y) => 0.75 * (1 - liscio(405, 490, y)),
};

export async function avviaAvatar(tela, { leggi = () => ({}), sprite = false, guidata = false, inizio = 'intera' } = {}) {
  const daSola = !sprite && !guidata;   // si anima da sé, nella sua tela
  const come = { alpha: true, premultipliedAlpha: true, antialias: false, preserveDrawingBuffer: sprite, powerPreference: 'low-power' };
  const gl2 = tela.getContext('webgl2', come), gl = gl2 || tela.getContext('webgl', come);
  if (!gl) throw new Error('questa finestra non ha WebGL');
  let prog = null, progIridi = null, progSegni = null, dati = null, rete = null, reteFacce = null, facce = null, visi = null, granelli = null, reteArti = null, retePose = null, reteIntera = null, trame = {}, ciocche = [], vesti = [], pronto = false, fermo = false, ricetta = null, seduti = null;
  const prepara = () => { prog = programma(gl, VERTICI, FRAMMENTI); progIridi = programma(gl, VERTICI, FRAMMENTI, '#define IRIDE\n'); progSegni = programma(gl, V_SEGNI, F_SEGNI); seduti = pezziSeduti(gl, programma); granelli = sprite ? null : scintille(gl, programma); };
  prepara();

  // --- i fogli ---------------------------------------------------------------------------------------------------------
  function trama(img) {
    const t = gl.createTexture(), massimo = Math.min(gl.getParameter(gl.MAX_TEXTURE_SIZE), 4096), potenza = (n) => (n & (n - 1)) === 0;
    let fonte = img, w = Math.min(img.width, massimo), h = Math.min(img.height, massimo);
    if (!gl2) { w = 2 ** Math.round(Math.log2(w)); h = 2 ** Math.round(Math.log2(h)); }   // schede vecchie: solo misure «tonde»
    if (w !== img.width || h !== img.height) { fonte = foglioVuoto(w, h); const c = fonte.getContext('2d'); c.imageSmoothingQuality = 'high'; c.drawImage(img, 0, 0, w, h); }
    gl.bindTexture(gl.TEXTURE_2D, t);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, fonte);
    for (const [k, v] of [[gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE], [gl.TEXTURE_MAG_FILTER, gl.LINEAR]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
    // le copie più piccole: da lontano resta nitida e non sfarfalla
    if (gl2 || (potenza(w) && potenza(h))) {
      gl.generateMipmap(gl.TEXTURE_2D); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
      if (gl2) gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAX_LEVEL, 3);
    } else gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    return t;
  }

  /** Quali due pezzi di stoffa segue un punto del vestito, a che altezza di ognuno, quanto, e quanto fa l'onda. */
  function segueStoffa(nome, x, y) {
    const cappotto = tra((y - 1180) / 1570, 0, 1), cinta = 1262 + (x - 400) * 0.3, gonna = tra((y - cinta) / (1662 - cinta), 0, 1), m = nome === 'gonna' ? liscio(380, 880, x) : liscio(300, 980, x);
    if (nome === 'gonna') return [2, gonna, 4, gonna, 1 - m, m, gonna * 0.45];
    if (nome === 'nastro') { const t = tra((y - 1262) / 390, 0, 1); return [3, t, 3, 0, 1, 0, t * 0.3]; }
    if (nome === 'cinghia') { const t = tra((y - 1312) / 1535, 0, 1); return [1, cappotto, 5, t, 0.55, 1, t * 0.8]; }
    return [0, cappotto, 1, cappotto, 1 - m, m, cappotto ** 1.3];
  }
  /** Una rete elastica sola con tutti i pezzi, dal fondo a quello davanti; «tratti» dice dove cominciano e finiscono le iridi. */
  function tessi(strati, foglio, doppi = [], gira = false) {
    const punti = [], lati = [], tratti = [], L = dati.lastre; let fronte = 0;
    for (const s of [...strati, ...doppi]) {
      const { n: nome, t: tipo, r, k, u, q: [nx, ny], s: usate } = s, primo = punti.length / PASSO, iride = tipo === 'iride';
      if (!tratti.length || tratti[tratti.length - 1].iride !== iride || nome === 'falda_d' || (tipo === 'davanti' && !fronte)) { if (tipo === 'davanti' && !fronte) fronte = tratti.length; tratti.push({ iride, da: lati.length, quanti: 0 }); }
      const cio = s.i === undefined ? null : ciocche[s.i], veste = tipo === 'veste', gamba = tipo === 'gamba' ? nome.slice(-1) : '', espr = nome.split('_')[1], tavola = tipo === 'dietro' ? L.dietro : tipo === 'davanti' ? L.davanti : ['viso', 'occhi', 'iride', 'ciglia', 'ciglio', 'faccia'].includes(tipo) ? L.viso : null;
      const posa = tipo === 'posa', arto = tipo === 'arto' ? ARTI[nome === 'giu' ? 'giu' : 'piegato'] : posa ? { gomito: s.g, polso: s.p, spalla: nome.endsWith('_s') ? ASSE - SPALLA[0] : SPALLA[0] } : null, volta = s.gira ?? gira;
      const forza = s.forza ?? (posa ? F_SEMPRE : arto ? POSTI_ARTI[nome] ?? B_ALTO : tipo === 'faccia' ? F_FACCE + FACCE.indexOf(nome) : iride ? F_IRIDI + OCCHI.indexOf(espr) : tipo === 'occhi' ? F_OCCHI + OCCHI.indexOf(espr) : tipo === 'ciglia' ? F_CIGLIA + OCCHI.indexOf(espr)
        : nome.startsWith('bocca_') ? F_BOCCHE + BOCCHE.indexOf(espr) : nome === 'guance' ? F_GUANCE : tipo === 'ciglio' ? F_SOTTO : F_SEMPRE);
      const occhio = ['occhi', 'iride', 'ciglia'].includes(tipo) ? (foglio.aperture || dati.aperture)[espr] : s.occhi ? dati.aperture[s.occhi] : null, ap = s.apre;
      const area = iride ? ap.r : r;   // l'iride si disegna dentro l'apertura dell'occhio
      for (let j = 0; j <= ny; j++) for (let i = 0; i <= nx; i++) {
        const x = area[0] + area[2] * i / nx, y = area[1] + area[3] * j / ny, m = tavola ? lastra(tavola, x, y) : [0, 0, 0, 0, 0, 0, 0, 0];
        const testa = tipo === 'dietro' || tipo === 'davanti' || tipo === 'corpo' ? peso[tipo](x, y) : tavola ? 1 : 0;
        const aria = tipo === 'dietro' ? 11 * liscio(260, 1150, y) : tipo === 'sotto' ? 11 + 26 * liscio(1000, 1640, y) ** 1.4 : 0, bomb = Math.sqrt(Math.max(0, 1 - ((x - 629) / 340) ** 2));
        const ch = tipo === 'dietro' ? seguite(ciocche, x, y) : null;
        const uv = [(u[0] + (x - r[0]) * k) / foglio.w, (u[1] + (y - r[1]) * k) / foglio.h];
        punti.push(volta ? ASSE - x : x, y, ...uv, ...m);
        const w = veste ? segueStoffa(nome, x, y) : null;
        if (w) punti.push(w[0], w[1], w[2], w[3]); else if (iride) punti.push(-1, 0, (ap.u[0] + x - ap.r[0]) / foglio.w, (ap.u[1] + y - ap.r[1]) / foglio.h);
        else if (cio) punti.push(s.i, lungo(cio, x, y)[0], s.i, 0); else if (ch) punti.push(ch[0], ch[1], ch[2], ch[3]); else punti.push(-1, 0, 0, 0);
        punti.push(testa, aria, arto ? 26 : 17 + 15 * bomb, forza);
        const ps = occhio?.s ? palpebra(occhio.s, x, y) : 0, pd = occhio?.d ? palpebra(occhio.d, x, y) : 0;
        if (tipo === 'ciglio') { const sin = nome.startsWith('ciglio_s'); punti.push(0, 0, sin ? tra((x - r[0]) / r[2], 0, 1) : tra((r[0] + r[2] - x) / r[2], 0, 1), sin ? -1 : 1); }
        else if (posa) punti.push(0, 0, 0, 0);
        else if (arto) punti.push(0, 0, nome.startsWith('m_') ? 1 : nome !== 'giu' ? 0 : liscio(-46, 26, (x - arto.polso[0]) * arto.verso[0] + (y - arto.polso[1]) * arto.verso[1]), 0);
        else if (w) punti.push(w[4], w[5], w[6], 0);
        else if (gamba) punti.push(liscio(-40, 30, y - CAVIGLIA[gamba][1]), 0, tra((y - ANCA) / (CAVIGLIA[gamba][1] - ANCA), 0, 1), 0);
        else if (cio || ch) punti.push(cio ? 1 : ch[4], cio ? 0 : ch[5], 0, 0);
        else punti.push(x < 630 ? ps : 0, x < 630 ? 0 : pd, 0, 0);
        if (iride) punti.push(u[0] / foglio.w, u[1] / foglio.h, (u[0] + r[2] * k) / foglio.w, (u[1] + r[3] * k) / foglio.h);
        else if (posa) {   // avambraccio o manica alta? quello a cui il punto è più vicino, con un passaggio morbido attorno al gomito
          const su = lungo({ punti: [[arto.spalla, SPALLA[1]], arto.gomito], lungo: 1 }, x, y)[1], giu = lungo({ punti: [arto.gomito, arto.polso, [2 * arto.polso[0] - arto.gomito[0], 2 * arto.polso[1] - arto.gomito[1]]], lungo: 1 }, x, y)[1];
          punti.push(0, 2 + liscio(-70, 70, su - giu), 0, 0);
        } else if (arto) punti.push(0, 2 + (nome === 'alta' ? 0 : nome !== 'giu' ? 1 : liscio(-10, 150, (x - arto.gomito[0]) * arto.verso[0] + (y - arto.gomito[1]) * arto.verso[1])), 0, 0);
        else {
          const mento = nome.startsWith('bocca_') || BOCCHE_NUOVE.includes(nome) ? 7 * tra((y - 394) / 34, 0, 1) : nome === 'viso' ? 6 * liscio(400, 452, y) * liscio(540, 590, x) * (1 - liscio(672, 722, x)) : 0;
          const petto = tipo === 'corpo' && y > 560 && y < 1010 ? tra((x - 629) / 130, -1, 1) * Math.sin(Math.PI * (y - 560) / 450) * (1 - liscio(220, 330, Math.abs(x - 629))) : 0;
          punti.push(mento, gamba ? (gamba === 's' ? -1 : -2) : 0, petto, veste ? 1 : tipo === 'corpo' ? liscio(960, 1236, y) : 0);
        }
      }
      for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
        if (!iride && usate && usate[j * nx + i] === '0') continue;
        const a = primo + j * (nx + 1) + i, b = a + 1, c = a + nx + 1, d = c + 1; lati.push(a, c, b, b, c, d);
      }
      tratti[tratti.length - 1].quanti = lati.length - tratti[tratti.length - 1].da;
    }
    const v = gl.createBuffer(), i = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, v); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(punti), gl.STATIC_DRAW);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, i); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(lati), gl.STATIC_DRAW);
    return { v, i, tratti, fronte, vertici: punti.length / PASSO };
  }

  function preparaCiocche() {
    vesti = VESTE.map((c, i) => {
      const dx = c.a[0] - c.da[0], dy = c.a[1] - c.da[1], l = Math.hypot(dx, dy);
      return { ...c, i, corta: l < 600, max: l < 600 ? 0.09 : 0.22, ux: dx / l, uy: dy / l, braccio: l * 1.1, freno: 2 * Math.sqrt(c.dura) * 0.3, a: 0, va: 0, b: 0, vb: 0, px: null, py: null };
    });
    ciocche = dati.ciocche.map((punti, i) => {
      let l = 0; for (let k = 1; k < punti.length; k++) l += Math.hypot(punti[k][0] - punti[k - 1][0], punti[k][1] - punti[k - 1][1]);
      const [x, y] = punti[0], c = punti.slice(1).reduce((s, p) => [s[0] + p[0], s[1] + p[1]], [0, 0]).map((v) => v / (punti.length - 1)), d = Math.hypot(c[0] - x, c[1] - y) || 1;
      const nome = dati.nomi_ciocche[i], frangia = /^(frangia|lato)/.test(nome), petto = /^lunga_/.test(nome), posata = /^(corona|interno|media|bassa|piega|goccia)/.test(nome), davanti = frangia || petto, dura = 34 * (170 / l) ** 0.75 + 7;
      // le ciocche corte sono più rigide e svelte, quelle lunghe pesano e arrivano dopo; la frangia si muove poco, se no copre gli occhi
      return { punti, davanti, petto, lungo: l, x, y, ux: (c[0] - x) / d, uy: (c[1] - y) / d, braccio: Math.max(60, d * 1.5), quanto: posata ? 0.16 : frangia ? 0.42 : petto ? 0.6 : 0.62, dura, freno: 2 * Math.sqrt(dura) * (davanti ? 0.34 : 0.24),
               vento: (posata ? 0.008 : frangia ? 0.012 : petto ? 0.02 : 0.034) * Math.min(1.5, (190 / l) ** 0.35), fase: x * 0.0046 + y * 0.0032, ritmo: 0.86 + ((i * 37) % 17) / 17 * 0.5, a: 0, va: 0, b: 0, vb: 0, px: null, py: null,
               mosse: lastra(davanti ? dati.lastre.davanti : dati.lastre.dietro, x, y), testa: peso[davanti ? 'davanti' : 'dietro'](x, y) };
    });
  }

  async function costruisci() {
    const v = `?v=${dati.versione || 1}`, foglio = await immagine(CARTELLA + dati.foglio.file + v);
    if (!ciocche.length) preparaCiocche();
    trame = { figura: trama(foglio), segni: trama(segniniDaFumetto()) };
    facce = foglioFacce(foglio, dati.strati.find((s) => s.n === 'viso')); trame.facce = trama(facce.tela); reteFacce = tessi(facce.strati, facce); facce.tela = null;
    // le sopracciglia si vedono anche attraverso la frangia, come nei fumetti: si ripassano sopra, più leggere
    rete = tessi(dati.strati, dati.foglio, dati.strati.filter((s) => s.t === 'ciglio').map((s) => ({ ...s, forza: F_SOPRA })));
    reteArti = dati.arti ? { s: tessi(dati.arti, dati.foglio, [], true), d: tessi(dati.arti, dati.foglio) } : null;
    reteIntera = retePose = visi = null; cercata = cercatePose = cercatiVisi = null; quadri = gl.createBuffer();
  }
  let cercata = null, cercatePose = null, cercatiVisi = null, quadri = null;
  /** Le facce disegnate: arrivano anche loro un attimo dopo. Sotto la frangia rossori, occhi, iridi, lacrime, sopracciglia e bocche; sopra le ciglia nere e, più leggere, le sopracciglia. */
  function cercaVisi() {
    if (cercatiVisi || !dati?.visi) return cercatiVisi || Promise.resolve(false); const p = dati.visi;
    cercatiVisi = immagine(`${CARTELLA}${p.file}?v=${dati.versione || 1}`).then((i) => {
      if (fermo) return false; trame.visi = trama(i); const sotto = [], sopra_ = [], ordine_ = { rosse: 0, occhi: 1, iride: 2, lacrime: 3, ciglio: 4, bocca: 5, ciglia: 6 };
      for (const s of p.strati) {
        const [che, a, b] = s.n.split('_'), nome = che === 'ciglio' ? b : a, k = VISI.indexOf(nome);
        const forza = che === 'rosse' ? V_ROSSE + ROSSE.indexOf(nome) : { occhi: V_OCCHI, iride: V_OCCHI, ciglia: V_OCCHI, ciglio: V_CIGLIO, bocca: V_BOCCHE, lacrime: V_LACRIME }[che] + k, q = { ...s, forza, ordine: ordine_[che] };
        if (che === 'ciglia') sopra_.push(q); else { sotto.push(q); if (che === 'ciglio') sopra_.push({ ...q, forza: V_SOPRA + k, ordine: 7 }); }
      }
      const fila = (l) => l.sort((a, b) => a.ordine - b.ordine), lacrime = new Set(p.strati.filter((s) => s.n.startsWith('lacrime_')).map((s) => s.n.slice(8)));
      visi = { sotto: tessi(fila(sotto), p), sopra: tessi(fila(sopra_), p), lacrime, punto: [2 / p.w, 2 / p.h] }; return true;
    }).catch(() => { setTimeout(() => { cercatiVisi = null; }, 20000); return false; });
    return cercatiVisi;
  }
  // quanto si vede ogni faccia disegnata adesso, e le sopracciglia quando le muove solo parlando
  const volti = { volto: {}, labbra: {}, rosse: {}, lacrime: {} }, ciglioVivo = [0, 0, 0, 0]; let voltoPrima = '';
  const voltoDi = (nome) => (visi ? VOLTI[nome] : null);
  /** Le braccia in posa: arrivano un attimo dopo il resto, così l'apertura non aspetta. Ogni braccio è una rete; «presenta» vale anche girato. */
  function cercaPose() {
    if (cercatePose || !dati?.pose) return cercatePose || Promise.resolve(false); const p = dati.pose;
    cercatePose = immagine(`${CARTELLA}${p.file}?v=${dati.versione || 1}`).then((i) => {
      if (fermo) return false; trame.pose = trama(i); const r = {}; for (const s of p.strati) r[s.n] = { rete: tessi([s], p), snodi: [...s.g, ...s.p] };
      for (const s of p.strati) { const altro = s.n.replace(/_d$/, '_s'); if (!r[altro]) r[altro] = { rete: tessi([{ ...s, gira: true }], p), snodi: [ASSE - s.g[0], s.g[1], ASSE - s.p[0], s.p[1]] }; }
      retePose = r; return true;
    }).catch(() => { setTimeout(() => { cercatePose = null; }, 20000); return false; });
    return cercatePose;
  }
  /** Dalla vita in giù, la schiena e (sulla barra) lei seduta. Si riprova se la rete non va; intanto resta a mezzo busto. */
  function cercaIntera() {
    if (cercata || !dati?.intera) return cercata; const fogli = [dati.intera, daSola ? null : dati.seduta];
    cercata = Promise.all(fogli.map((f) => f && immagine(`${CARTELLA}${f.file}?v=${dati.versione || 1}`))).then(([i, s]) => {
      if (fermo) return; trame.intera = trama(i); if (s) { trame.seduta = trama(s); seduti.prepara(dati.seduta); }
      const a = dati.altri; reteIntera = { veste: tessi(a.veste, dati.intera), schiena: tessi(a.schiena, dati.intera), capelli: tessi(a.capelli, dati.intera) };
    }).catch(() => { setTimeout(() => { cercata = null; }, 20000); });
    return cercata;
  }

  async function carica(info) {
    pronto = false; ricetta = info;
    if (!dati) { const r = await fetch(`${CARTELLA}viva.json`, { cache: 'no-cache' }); if (!r.ok) throw new Error('mancano gli strati'); dati = await r.json(); }
    await costruisci(); if (!sprite) await cercaIntera(); if (sprite) await Promise.all([cercaPose(), cercaVisi()]); else { setTimeout(() => { if (!fermo) cercaVisi(); }, 500); setTimeout(() => { if (!fermo) cercaPose(); }, 1200); }
    comparsa = daSola ? 0 : 1; if (daSola) { quanto = calma ? 1 : -0.3; Object.assign(vistaOra, INQUADRATURE[reteIntera ? casa : 'mezzo']); } pronto = true; prima = ora();
    if (daSola) setTimeout(() => { if (!fermo && !mano) gesto('saluta'); }, calma ? 900 : 2500);
    return { umanoide: true };
  }
  tela.addEventListener('webglcontextlost', (e) => { e.preventDefault(); pronto = false; });
  tela.addEventListener('webglcontextrestored', () => { prepara(); if (ricetta) costruisci().then(() => { pronto = true; quanto = 1; cercaIntera(); cercaPose(); cercaVisi(); }).catch(() => {}); });

  // --- come sta adesso ---------------------------------------------------------------------------------------------------
  const ora = () => performance.now() / 1000;
  let T = 0, prima = ora(), comparsa = 0, livello = 0, giroSprite = 0;   // T: il suo tempo; giroSprite: durata del giro nei fotogrammi
  const molla = (forza, freno) => ({ v: 0, d: 0, forza, freno });
  const spingi = (m, verso, dt) => { m.d += ((verso - m.v) * m.forza - m.d * m.freno) * dt; m.v += m.d * dt; return m.v; };
  const testa = { gira: molla(62, 12.5), alza: molla(70, 13), inclina: molla(52, 11) }, busto = { x: molla(26, 8), piega: molla(30, 9), y: molla(120, 13), gira: molla(16, 7) };
  const aria = [molla(13, 2.6), molla(8, 2), molla(12, 2.5), molla(7.4, 1.9)], sopra = [0, 0, 0, 0];
  const braccio = () => ({ spalla: molla(30, 5), gomito: molla(38, 6.5), polso: molla(46, 7), chiede: 0, prossimo: 0 }), braccia = { d: braccio(), s: braccio() };   // il braccio pesa: resta indietro e poi si calma
  // da che parte appoggia il peso, il bacino, i piedi (x, y, giro, ginocchio)
  const bacino = { x: molla(30, 8), gira: molla(30, 8), peso: molla(9, 5.4), verso: 0, prossimo: 3 }, piedi = { s: [0, 0, 0, 0], d: [0, 0, 0, 0] }; let giroPrima = 0;
  const guarda = { x: 0, y: 0, vx: 0, vy: 0, prossimo: 1.5, testaX: 0, testaY: 0 };
  let sentito = 'neutra', sentitoFino = 0, sentitoDa = 0, occhiPrima = 'aperti', occhiAdesso = 'aperti', occhiMix = 1, boccaPrima = 'chiusa', boccaAdesso = 'chiusa', boccaMix = 1, apertura = 0;
  let battito = -1, prossimoBattito = 2.5, occhiolino = -1, rossore = 0, prossimoSuono = 0, suono = 'chiusa', mano = null, prossimaSpiega = 0, dopo = '', gesti = [], voltata = false, voltataFino = 0;
  // quanto: dalla sfera di luce (0) a lei tutta intera (1); casa: l'inquadratura a cui torna sempre
  const calma = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches; let quanto = 1, daSeminare = true, casa = inizio;
  let nascosta = false, vis = 1, vicino = 1, vicinoOra = 1, girata = 0, statoPrima = '', fermaDa = 0, inquadra = casa, inquadraFino = 0, presentando = false, passatempo = 25, segniVivi = [], prossimoSegno = 0, prossimaGoccia = 0, luce = 0;
  const vistaOra = INQUADRATURE[sprite || guidata ? 'mezzo' : casa].slice();
  // guidata da fuori: dove guarda (destra e giù, da -1 a 1), verso dove cammina, quanto sta sotto il bordo da cui spunta
  let seduta = false; const SED = { braccia: 0.24, china: 0.06, mento: [6, -48], collo: 26, corto: 0.5 };
  // davanti: le gambe hanno già scavalcato il bordo; aria: sta saltando su o giù (ginocchia raccolte, braccia larghe); gambe: quanto posto c'è sotto il bordo
  const posto = { davanti: true, aria: 0, gambe: 1100, piedi: false }, dondola = molla(34, 4.6), scalcia = { v: 0, d: 0, forza: 6, freno: 4.4, verso: 1, prossimo: 4 };
  // la mano libera: al mento quando pensa, si riposa o si appisola; sul ginocchio quando parla, ascolta o si anima (0 = mento, 1 = ginocchio)
  const mossa = { v: 0, verso: 0, prossimo: 14 }, quieta = { neutra: 1, assonnata: 1, triste: 1, confusa: 1, curiosa: 1 };
  let fissa = null, verso = 0, cammina = 0, passo = 0, sotto = 0;
  let strada = 0, versoPasso = 1; const FALCATA = 165;   // in piedi cammina davvero: quanta strada ha fatto decide dov'è ogni piede, così quello a terra non scivola

  // nei fotogrammi ogni oscillazione deve tornare al punto di partenza alla fine del giro
  const ritmo = (w) => (giroSprite ? (2 * Math.PI * Math.max(1, Math.round((w * giroSprite) / (2 * Math.PI)))) / giroSprite : w);
  const onda = (w, fase = 0) => Math.sin(T * ritmo(w) + fase);

  /** Quello che prova, per un po': si vede dal viso e dal segno accanto alla testa. */
  function sentimento(nome, secondi = 6) {
    if (!SENTIMENTI[nome]) return false;
    if (nome !== sentito) { sentitoDa = T; prossimoSegno = T; for (const x of segniVivi) x.dura = Math.min(x.dura, T - x.da + 0.25); if (SENTIMENTI[nome].salto) busto.y.d -= 230 * SENTIMENTI[nome].salto; }
    sentito = nome; sentitoFino = nome === 'neutra' ? 0 : T + secondi; passatempo = T + 20;
    return true;
  }
  // un'emozione che le viene da sola, da quello che ci si dice: ogni tanto la accompagnano anche le mani
  const ACCOMPAGNA = { timida: ['guance', 0.55], felice: ['pollice', 0.35], sollevata: ['pollice', 0.3], commossa: ['cuore_mani', 0.4], preoccupata: ['guancia', 0.4] };
  let maniDaSole = -99;
  function sente(nome, secondi = 6) {
    const cambiata = nome !== sentito, si = sentimento(nome, secondi), [g, quanto] = ACCOMPAGNA[nome] || [SENTIMENTI[nome]?.mano, 0.8];
    if (si && g && retePose && cambiata && !sprite && !voltata && !nascosta && inquadra !== 'primo' && T - maniDaSole > 15 && (!mano || mano.durata > 1e5 || ['spiega', 'presenta'].includes(mano.cosa)) && Math.random() < quanto) { maniDaSole = T; gesto(g); }
    return si;
  }

  const GESTI = {
    giro: { durata: 1.6, fa: (f, m) => { m.giro = Math.PI * 2 * liscio(0, 1, f); m.braccia[0] = m.braccia[1] = 0.8 * Math.sin(Math.PI * f); m.y -= 32 * Math.sin(Math.PI * f); } },
    annuisci: { durata: 1.4, fa: (f, m) => { m.alza += 0.3 * Math.max(0, Math.sin(f * Math.PI * 4)) * (1 - f * 0.4); } },
    no: { durata: 1.5, fa: (f, m) => { m.gira += 0.36 * Math.sin(f * Math.PI * 5) * (1 - f * 0.6); } },
    inchino: { durata: 2.2, fa: (f, m) => { const k = campana(f, 0, 1); m.alza += 0.4 * k; m.y += 80 * k; m.piega += 0.03 * k; m.chiudi = Math.max(m.chiudi, k); } },
    salta: { durata: 1.05, fa: (f, m) => {   // si piega sulle gambe, stacca, raccoglie i piedi, atterra e si rialza
      const v = Math.sin(Math.PI * tra((f - 0.2) / 0.56, 0, 1)), giu = campana(f, 0, 0.27) + campana(f, 0.72, 1); m.y += 74 * giu - 160 * v; 
      m.braccia[0] = m.braccia[1] = 0.95 * v; for (const l of 'sd') { const g = l === 's' ? -1 : 1; m.piedi[l][3] += g * 20 * giu; } } },
    balla: { durata: 7, fa: (f, m) => {
      const e = liscio(0, 0.06, f) * (1 - liscio(0.92, 1, f)), w = T * 6.28;
      m.braccia[0] = (0.35 + 0.6 * Math.sin(w / 2)) * e; m.braccia[1] = (0.35 - 0.6 * Math.sin(w / 2)) * e;
      const s = Math.sin(w / 2); m.x += 46 * s * e; m.piega += 0.045 * s * e; m.inclina += 0.12 * Math.sin(w / 2 + 0.7) * e; m.y += (26 - 30 * Math.abs(s)) * e; m.gira += 0.2 * Math.sin(w / 4) * e;
      m.bacino[0] += 34 * s * e; m.bacino[1] -= 0.055 * s * e;   // i fianchi vanno da una parte e il piede dall'altra si stacca
      for (const l of 'sd') { const g = l === 's' ? -1 : 1, su = Math.max(0, -g * s) ** 1.4 * e; m.piedi[l][0] += g * 30 * su; m.piedi[l][1] -= 62 * su; m.piedi[l][2] -= g * 0.16 * su; m.piedi[l][3] += g * (12 * e + 30 * su); } } },
    cammina: { durata: 4.8, fa: (f, m) => {   // passi sul posto, verso chi guarda
      const e = liscio(0, 0.08, f) * (1 - liscio(0.9, 1, f)), w = T * 6.6, s = Math.sin(w); m.x += 13 * s * e; m.y += (10 - 15 * Math.abs(s)) * e; m.bacino[0] += 24 * s * e; m.bacino[1] -= 0.045 * s * e; m.piega += 0.012 * s * e; m.gira += 0.05 * s * e;
      m.braccia[0] = 0.3 * Math.max(0, s) * e; m.braccia[1] = 0.3 * Math.max(0, -s) * e;
      for (const l of 'sd') { const g = l === 's' ? -1 : 1, su = Math.max(0, -g * s) ** 1.2 * e; m.piedi[l][0] -= g * 16 * su; m.piedi[l][1] -= 78 * su; m.piedi[l][2] += g * 0.05 * su; m.piedi[l][3] += g * 14 * su; } } },
    inclina: { durata: 2.6, fa: (f, m) => { m.inclina += 0.2 * campana(f, 0, 1); } },
    destra: { durata: 2.6, fa: (f, m) => { const k = campana(f, 0, 1); m.gira += 0.42 * k; m.sx += k; } },
    sinistra: { durata: 2.6, fa: (f, m) => { const k = campana(f, 0, 1); m.gira -= 0.42 * k; m.sx -= k; } },
    sgranchisciti: { durata: 5, fa: (f, m) => {
      const su = campana(f, 0, 0.5), g = campana(f, 0.45, 1); m.alza -= 0.3 * su; m.y -= 18 * su; m.bocca = f > 0.12 && f < 0.42 ? 'a' : m.bocca; m.chiudi = Math.max(m.chiudi, campana(f, 0.05, 0.48));
      m.inclina += 0.17 * g * Math.cos((f - 0.45) * 11); m.gira += 0.22 * g * Math.sin((f - 0.45) * 11); m.piega += 0.03 * g * Math.sin((f - 0.45) * 11); } },
    spalle: { durata: 1.5, fa: (f, m) => { const k = campana(f, 0, 1); m.y -= 18 * k; m.inclina += 0.1 * k; m.braccia[0] = m.braccia[1] = 0.7 * k; } },
    esplodi: { durata: 3.6, fa: (f, m) => { if (f < 0.5) m.vis = 0; } },   // si scioglie in granelli di luce e si ricompone
    risata: { durata: 3.4, fa: (f, m) => { const k = campana(f, 0, 1), s = Math.abs(Math.sin(f * 30)); m.alza -= 0.1 * k * s; m.y += (16 - 20 * s) * k; m.piega += 0.035 * k * Math.sin(f * 9); m.braccia[0] = m.braccia[1] = 0.25 * k; } },
    dondola: { durata: 6, fa: (f, m) => { const k = campana(f, 0, 1), s = Math.sin(f * 15); m.x += 20 * s * k; m.piega += 0.02 * s * k; m.inclina += 0.08 * s * k; m.bacino[0] += 20 * s * k; m.bacino[1] -= 0.03 * s * k; } },
    batte: { durata: 2.6, fa: (f, m) => { const k = campana(f, 0, 1), s = Math.max(0, Math.sin(f * 26)); m.piedi.d[1] -= 26 * s * k; m.piedi.d[2] -= 0.07 * s * k; m.y += 4 * k; } },   // picchietta il piede, impaziente
    punte: { durata: 2.2, fa: (f, m) => { const k = campana(f, 0, 1), s = Math.max(0, Math.sin(f * 12.6)); m.y -= 30 * s * k; m.alza -= 0.06 * s * k; } },
  };
  GESTI.stiracchiati = GESTI.sgranchisciti;
  // che mano, per quanto, e con che braccio (d = quello a destra nell'immagine, che è il suo sinistro; senza: uno dei due)
  const MANI = { saluta: ['ciao', 2.8], ciao: ['ciao', 2.8], indica: ['indice', 3], indice: ['indice', 3], vittoria: ['vittoria', 2.8], pensosa: ['indice', 5, 'd', 'mento'], zitta: ['indice', 3, 'd'], posa: ['vittoria', 3.2, 'd'], esulta: ['ciao', 2.8, 'ds'], spiega: ['ciao', 2.1],
                 mano_destra: ['ciao', 2.8, 's'], mano_sinistra: ['ciao', 2.8, 'd'], conserte: ['', 6, 'ds'],
                 fianchi: ['', 6, 'ds', 'fianchi'], pollice: ['', 3.2, 'ds', 'pollice'], cuore_mani: ['', 3.8, 'ds', 'cuore'], guance: ['', 4.6, 'ds', 'guance'], guancia: ['', 5, 's', 'guancia'], presenta: ['', 3.6, '', 'presenta'] };
  // se il foglio delle pose non c'è (ancora), il gesto più simile; e cosa prova mentre lo fa
  const RIPIEGO = { fianchi: 'conserte', pollice: 'annuisci', cuore_mani: 'affetto', guance: 'imbarazzata', guancia: 'sognante', presenta: 'spiega' }, CON = { pensosa: '', fianchi: 'contenta', pollice: 'contenta', cuore_mani: 'affetto', guance: 'imbarazzata', guancia: 'sognante', presenta: '', conserte: '', spiega: '' };

  /** Un gesto chiesto a voce o deciso da lei. Ritorna false se non lo conosce. */
  function gesto(nome) {
    if (MANI[nome]) {
      const inPosa = retePose ? MANI[nome][3] : ''; if (RIPIEGO[nome] && !inPosa) { cercaPose(); const r = RIPIEGO[nome]; return SENTIMENTI[r] ? sentimento(r, 5) : gesto(r); }
      if (mano && !sprite && T - mano.da > 0.25 && mano.da + mano.durata - T > 0.2) { mano.durata = Math.min(mano.durata, Math.max(0.75, T - mano.da + 0.55)); dopo = nome; return true; }   // prima riabbassa la mano che ha su
      mano = { nome: inPosa ? '' : MANI[nome][0], cosa: nome, posa: inPosa, da: T, durata: MANI[nome][1], lati: inPosa === 'mento' ? 'ds' : MANI[nome][2] || (!seduta && !sprite && Math.random() < (nome === 'spiega' ? 0.5 : 0.25) ? 's' : 'd') };
      if (nome !== 'spiega') voltata = false;   // di spalle non si vedrebbe
      if (nome === 'esulta') { if (sentito === 'neutra') sentimento('felice', 2.8); gesti.push({ nome: 'salta', da: T + 0.25, durata: 0.95 }); } else if (sentito === 'neutra' && (CON[nome] ?? 'contenta')) sentimento(CON[nome] ?? 'contenta', MANI[nome][1]);
      if (inquadra === 'intera' && !reteArti) { inquadra = 'mezzo'; inquadraFino = 0; }   // la mano si vede da vicino
      return true;
    }
    if (SENTIMENTI[nome]) {   // una faccia chiesta: con il gesto che di solito l'accompagna
      const si = sentimento(nome, 7), g = SENTIMENTI[nome].mano; if (inquadra === 'primo') inquadraFino = Math.max(inquadraFino, T + 20); if (nome === 'risata') gesto('ride'); else if (g && !sprite) gesto(g); return si;
    }
    if (nome === 'ride') nome = 'risata';
    if (guidata && ['avvicinati', 'allontanati', 'sparisci', 'riappari', 'intera', 'mezzo', 'viso'].includes(nome)) return false;   // lì l'inquadratura è una sola
    switch (nome) {
      case 'girati': voltata = !voltata; voltataFino = T + 30; cercaIntera(); return true;
      case 'voltati': case 'guardami': voltata = false; return true;
      case 'avvicinati': vicino = tra(vicino * 1.22, 0.6, 1.8); return true;
      case 'allontanati': vicino = tra(vicino / 1.22, 0.6, 1.8); return true;
      case 'sparisci': nascosta = true; return true;
      case 'riappari': nascosta = false; return true;
      case 'intera': case 'mezzo': casa = inquadra = nome; inquadraFino = 0; cercaIntera(); return true;
      case 'viso': inquadra = 'primo'; inquadraFino = T + 60; return true;
      case 'normale': voltata = nascosta = false; vicino = 1; gesti = []; inquadra = casa; sentimento('neutra'); return true;
      case 'occhiolino': occhiolino = T; if (sentito === 'neutra') sentimento('contenta', 1.6); return true;
      default:
        if (!GESTI[nome]) return false;
        gesti = gesti.filter((g) => g.nome !== nome); gesti.push({ nome, da: T, durata: GESTI[nome].durata });
        if (!guidata && ['giro', 'salta', 'balla', 'inchino', 'cammina'].includes(nome)) { inquadraFino = Math.max(inquadraFino, T + GESTI[nome].durata + 0.4); if (inquadra === 'mezzo') inquadra = 'intera'; }
        return true;
    }
  }

  // che forma ha la bocca per questo suono: dalle frequenze della voce se ci sono, se no a caso ma credibile
  function forma(L, voce) {
    if (L < 0.055) return 'chiusa';
    if (voce) {
      const { bassi = 0, medi = 0, alti = 0 } = voce, tot = bassi + medi + alti + 1e-3;
      if (alti / tot > 0.36) return L > 0.3 ? 'e' : 'chiusa';
      if (bassi / tot > 0.62) return L > 0.34 ? 'o' : 'u';
      return L > 0.22 ? 'a' : 'e';
    }
    const c = L > 0.45 ? ['a', 'a', 'e', 'a', 'o'] : L > 0.2 ? ['a', 'e', 'o', 'a', 'u'] : ['e', 'u', 'chiusa'];
    return c[Math.floor(Math.random() * c.length)];
  }

  /** Quando nessuno le parla non sta lì impalata: ogni tanto fa qualcosa di piccolo. */
  const PASSATEMPI = ['dondola', 'dondola', 'inclina', 'destra', 'sinistra', 'punte', 'conserte', 'fianchi', 'fianchi', 'guancia', 'sgranchisciti', 'spalle', 'contenta', 'contenta', 'curiosa', 'sognante', 'musica', 'occhiolino'];
  function passaIlTempo(stato) {
    if ((stato !== 'riposo' && stato !== 'attesa') || sentito !== 'neutra' || mano || gesti.length || nascosta || quanto < 1 || T < passatempo) { passatempo = Math.max(passatempo, T + (sentito === 'neutra' && !mano ? 0 : 12)); return; }
    passatempo = T + 14 + Math.random() * 22; if (voltata || inquadra !== 'intera') return;
    const n = PASSATEMPI[Math.floor(Math.random() * PASSATEMPI.length)]; if (SENTIMENTI[n]) sentimento(n, n === 'contenta' ? 12 : n === 'musica' ? 7 : 4); else gesto(n);
  }

  const posa = [0, 0, 0, 0], compare = {};   // compare: quanto si vede ogni pezzo nuovo del viso
  /** I piedi mentre cammina lungo il bordo: uno resta dov'è e lei gli passa sopra, l'altro si alza e va avanti. */
  function passeggia(m, w, k) {
    for (const l of 'sd') {
      const g = l === 's' ? -1 : 1, u = (((w / (2 * Math.PI) + (g === versoPasso ? 0 : 0.5)) % 1) + 1) % 1, q = (u - 0.5) * 2, vola = q > 0;
      const x = FALCATA * (vola ? -Math.cos(Math.PI * q) : 1 - 4 * u), su = vola ? Math.sin(Math.PI * q) : 0;
      m.piedi[l][0] += versoPasso * x * k; m.piedi[l][1] -= 74 * su * k; m.piedi[l][2] += versoPasso * 0.1 * su * k; m.piedi[l][3] += versoPasso * 34 * su * k;
    }
    m.bacino[0] += 14 * Math.sin(w) * k; m.bacino[1] -= 0.024 * Math.sin(w) * k; m.braccia[0] = Math.max(m.braccia[0], 0.26 * Math.max(0, Math.sin(w)) * k); m.braccia[1] = Math.max(m.braccia[1], 0.26 * Math.max(0, -Math.sin(w)) * k);
  }
  function muovi(dt, stato, L, voce) {
    T += dt;
    const m = { gira: 0, alza: 0, inclina: 0, x: 0, y: 0, piega: 0, sx: 0, sy: 0, chiudi: 0, bocca: '', giro: 0, vis: nascosta ? 0 : 1, luce: 0, schiaccia: 0, braccia: [0, 0], bacino: [0, 0], piedi: { s: [0, 0, 0, 0], d: [0, 0, 0, 0] } };
    if (sentito !== 'neutra' && sentitoFino && T > sentitoFino) sentito = 'neutra';
    if (dopo && !mano) { const n = dopo; dopo = ''; gesto(n); }
    if (daSola) passaIlTempo(stato);
    if (stato !== statoPrima) { fermaDa = T; if (stato === 'ascolto' && statoPrima && statoPrima !== 'parla' && !sprite) testa.alza.d -= 1.4; statoPrima = stato; }
    // da sola per molto tempo, senza che nessuno le parli: le viene sonno
    if (!sprite && stato !== 'riposo' && stato !== 'attesa' && sentito === 'assonnata') sentimento('neutra');
    const s = SENTIMENTI[sentito], V = voltoDi(sentito), entrata = liscio(0, 0.35, T - sentitoDa);
    // si guarda in giro: prima gli occhi, poi la testa li segue
    if (T > guarda.prossimo && !sprite) {
      const lontano = Math.random() < 0.4;
      guarda.vx = (Math.random() * 2 - 1) * (lontano ? 1 : 0.35); guarda.vy = (Math.random() * 2 - 1) * (lontano ? 0.6 : 0.25);
      guarda.prossimo = T + 1.4 + Math.random() * (lontano ? 2 : 4);
    }
    let gx = guarda.vx, gy = guarda.vy;
    if (stato === 'ascolto') { gx *= 0.2; gy *= 0.2; m.inclina += 0.07; m.alza += 0.04; }
    else if (stato === 'pensa') { gx = -0.75 + 0.2 * onda(0.9); gy = -0.9; m.gira -= 0.14; m.alza -= 0.13; m.inclina -= 0.05; }
    else if (stato === 'parla') { gx *= 0.4; gy *= 0.4; m.alza += 0.12 * L * onda(6.4) + 0.03; m.gira += 0.09 * onda(1.7) * (0.5 + L); m.inclina += 0.04 * onda(2.3, 1); m.y -= 7 * L; m.x += 5 * onda(1.7, -0.5); }
    if (fissa && stato !== 'pensa') { const k = stato === 'parla' ? 0.45 : 1; gx = fissa[0] * k; gy = fissa[1] * k; m.gira += 0.26 * fissa[0] * k; m.alza += 0.15 * fissa[1] * k; }   // segue qualcosa con lo sguardo
    else if (verso) { gx = tra(gx + 0.25 * verso, -1, 1); m.gira += 0.08 * verso; }
    if (Math.abs(passo) > 0.01 || cammina) { passo += (cammina - passo) * Math.min(1, dt * 7); const aPiedi = posto.piedi && !seduta, w = aPiedi ? (strada * Math.PI) / (2 * FALCATA) : T * 9.4, k = Math.abs(passo); if (aPiedi) passeggia(m, w, k); gx += 0.7 * passo; m.gira += 0.24 * passo; m.piega += 0.03 * passo + 0.012 * Math.sin(w) * k; m.y -= 15 * Math.abs(Math.sin(w)) * k; m.x += 9 * Math.sin(w) * k; }
    if (V?.volto) { const g = V.guarda || [0, 0]; gx = g[0] + gx * 0.22; gy = g[1] + gy * 0.22; } else if (s.guarda) { gx = s.guarda[0]; gy = s.guarda[1]; }   // nei disegni l'iride è già dove deve stare: si muove appena
    if (s.testa) { m.gira += s.testa[0] * entrata; m.alza += s.testa[1] * entrata; m.inclina += s.testa[2] * entrata; }
    if (s.molla) { m.y -= 12 * s.molla * Math.abs(onda(5.2)) * entrata; m.inclina += 0.03 * onda(5.2); }
    if (s.tempo) { m.inclina += 0.1 * onda(3.14); m.alza += 0.08 * Math.abs(onda(3.14, 0.4)); m.x += 11 * onda(3.14, -0.3); }
    if (s.sonno) { m.alza += 0.07 * onda(0.7); }
    if (s.ride) { const r = Math.abs(onda(9.4)); m.y -= 9 * r * entrata; m.alza += 0.07 * r * entrata; m.piega += 0.012 * onda(2.1) * entrata; m.inclina += 0.03 * onda(2.1, 1); }
    if (s.trema) { m.x += 3.4 * s.trema * onda(31) * entrata; m.inclina += 0.006 * s.trema * onda(27, 1) * entrata; m.y += 1.6 * s.trema * onda(37) * entrata; }
    if (s.dondola) { m.inclina += 0.05 * s.dondola * onda(1.7) * entrata; m.x += 9 * s.dondola * onda(1.7, -0.4) * entrata; m.piega += 0.008 * s.dondola * onda(1.7, -0.2) * entrata; }
    if (s.gira) { m.inclina += 0.11 * onda(2.4) * entrata; m.gira += 0.12 * onda(2.4, 1.57) * entrata; m.x += 14 * onda(2.4, -0.4) * entrata; }
    m.gira += 0.075 * onda(0.47) + 0.035 * onda(1.03, 1.3); m.inclina += 0.026 * onda(0.61, 0.6); m.alza += 0.03 * onda(0.79, 2); m.x += 6 * onda(0.47, -0.5); m.piega += 0.006 * onda(0.61, 0.2);
    gesti = gesti.filter((g) => T < g.da + g.durata);
    for (const g of gesti) if (T >= g.da) GESTI[g.nome].fa((T - g.da) / g.durata, m);
    // in piedi: ogni tanto sposta il peso da una gamba all'altra; il fianco esce, l'altro ginocchio si ammorbidisce
    if (T > bacino.prossimo) { bacino.verso = sprite ? 0 : [-1, 1, 0.5, -0.5, 0][Math.floor(Math.random() * 5)]; bacino.prossimo = T + (stato === 'parla' ? 2.2 : 4.5) + Math.random() * 4; }
    if (seduta) {
      if (T > mossa.prossimo) { mossa.verso = mossa.verso ? 0 : 1; mossa.prossimo = T + (mossa.verso ? 5 + Math.random() * 5 : 20 + Math.random() * 20); }
      const attiva = stato === 'parla' || stato === 'ascolto' || mano || gesti.length || posto.aria > 0.3 || cammina || !quieta[sentito];
      if (attiva) { mossa.verso = 0; mossa.prossimo = T + 18; }   // finito di parlare o di fare un gesto, torna con il mento sulla mano
      const giu = attiva ? 1 : stato === 'pensa' || sprite || sentito !== 'neutra' ? 0 : mossa.verso;
      mossa.v = tra(mossa.v + tra(giu - mossa.v, -dt * 2.6, dt * 2.6), 0, 1); const su = 1 - mossa.v;   // con il mento sulla mano la testa si muove meno, e pende un poco
      m.gira *= 1 - 0.55 * su; m.alza *= 1 - 0.6 * su; m.inclina = m.inclina * (1 - 0.6 * su) + SED.china * su; m.x *= 0.35; m.piega *= 0.7; m.y = Math.min(12, m.y); m.bacino[0] = m.bacino[1] = 0; if (posto.aria > 0.05) { const k = 0.9 * posto.aria; m.braccia[0] = Math.max(m.braccia[0], k); m.braccia[1] = Math.max(m.braccia[1], k); m.alza -= 0.1 * posto.aria; } }
    if (posto.piedi && !seduta && posto.aria > 0.05) { const k = 0.85 * posto.aria; m.braccia[0] = Math.max(m.braccia[0], k); m.braccia[1] = Math.max(m.braccia[1], k); m.alza -= 0.08 * posto.aria; }   // in aria allarga le braccia
    const tocca = mano && POSE_BRACCIA[mano.posa]?.viso ? liscio(0, 0.4, T - mano.da) * (1 - liscio(mano.durata - 0.4, mano.durata, T - mano.da)) : 0; if (tocca) { m.gira *= 1 - 0.6 * tocca; m.alza *= 1 - 0.6 * tocca; m.inclina = m.inclina * (1 - 0.45 * tocca) + (mano.posa === 'guance' ? 0.05 * onda(1.9) : mano.posa === 'guancia' ? -0.06 : 0.03) * tocca; }
    const peso = seduta ? spingi(bacino.peso, 0, dt) : spingi(bacino.peso, gesti.length || cammina ? 0 : bacino.verso, dt) + (sprite ? 0.5 * onda(0.5) : 0.1 * onda(0.43));
    if (!seduta) m.bacino[0] += 25 * peso; m.bacino[1] -= 0.026 * peso; m.piega += 0.011 * peso; m.x -= 6 * peso;
    for (const l of 'sd') { const g = l === 's' ? -1 : 1, libera = Math.max(0, -g * peso); m.piedi[l][3] -= g * 17 * libera; m.piedi[l][2] += g * 0.03 * libera; }
    guarda.x += (tra(gx + m.sx, -1, 1) - guarda.x) * Math.min(1, dt * 16); guarda.y += (tra(gy + m.sy, -1, 1) - guarda.y) * Math.min(1, dt * 16);
    guarda.testaX += (gx - guarda.testaX) * Math.min(1, dt * 2.6); guarda.testaY += (gy - guarda.testaY) * Math.min(1, dt * 2.6);
    m.gira += guarda.testaX * 0.17; m.alza += guarda.testaY * 0.09;
    spingi(testa.gira, tra(m.gira, -0.5, 0.5), dt); spingi(testa.alza, tra(m.alza, -0.42, 0.44), dt); spingi(testa.inclina, tra(m.inclina, -0.24, 0.24), dt);
    spingi(busto.x, m.x, dt); spingi(busto.piega, m.piega + testa.inclina.v * 0.09, dt); spingi(busto.y, m.y, dt); spingi(busto.gira, testa.gira.v, dt); spingi(bacino.x, m.bacino[0], dt); spingi(bacino.gira, m.bacino[1], dt);
    for (const l of 'sd') for (let i = 0; i < 4; i++) piedi[l][i] += (m.piedi[l][i] - piedi[l][i]) * Math.min(1, dt * 22);
    if (seduta) {   // il piede dondola, a volte di più a volte di meno, e resta indietro quando lei si sposta
      if (T > scalcia.prossimo) { scalcia.verso = [0.15, 0.6, 1, 1.4][Math.floor(Math.random() * 4)]; scalcia.prossimo = T + 3 + Math.random() * 7; }
      spingi(scalcia, sprite ? 0.8 : scalcia.verso * (sentito === 'assonnata' ? 0.3 : 1) + (gesti.length ? 0.7 : 0), dt); spingi(dondola, -0.2 * passo, dt);
    }
    const g = tra(testa.gira.v / 0.62, -0.85, 0.85), a = tra(testa.alza.v / 0.62, -0.8, 0.8);
    posa[0] = Math.max(0, -g); posa[1] = Math.max(0, g); posa[2] = Math.max(0, -a); posa[3] = Math.max(0, a);
    // i capelli: ogni ciocca resta indietro quando la sua radice si sposta, poi oltrepassa e si calma; in più, un filo d'aria
    const si = Math.sin(testa.inclina.v), co = Math.cos(testa.inclina.v);
    for (const c of ciocche) {
      const q = c.mosse; let x = c.x + q[0] * posa[0] + q[2] * posa[1] + q[4] * posa[2] + q[6] * posa[3], y = c.y + q[1] * posa[0] + q[3] * posa[1] + q[5] * posa[2] + q[7] * posa[3];
      const rx = x - COLLO[0], ry = y - COLLO[1]; x += (rx * co - ry * si - rx) * c.testa + busto.x.v + 32 * busto.gira.v; y += (rx * si + ry * co - ry) * c.testa + busto.y.v + sotto * 0.12;
      if (c.px === null) { c.px = x; c.py = y; }
      const spinta = tra((c.uy * (x - c.px) - c.ux * (y - c.py)) / c.braccio, -0.09, 0.09) * c.quanto; c.px = x; c.py = y;
      const folata = c.vento * (onda(0.83 * c.ritmo, -c.fase * 2.2) + 0.55 * onda(1.61 * c.ritmo, -c.fase * 3.1 + 1) + 0.3 * onda(2.7, -c.fase * 4)), verso = folata - testa.inclina.v * 0.32 * c.testa * c.quanto * c.uy + (tocca && c.petto && mano.posa !== 'mento' ? (c.x < 629 ? -0.14 : 0.14) * tocca : 0);
      c.a = tra(c.a + spinta, -0.2, 0.2); c.va += ((verso - c.a) * c.dura - c.va * c.freno) * dt; c.a += c.va * dt;
      const dura2 = c.dura * 0.5; c.b = tra(c.b + spinta * 0.7, -0.26, 0.26); c.vb += ((c.a * 1.15 + folata * 0.5 - c.b) * dura2 - c.vb * c.freno * 0.62) * dt; c.b += c.vb * dt;
    }
    // la stoffa: resta indietro quando il bacino si sposta, si apre quando scende o gira su se stessa, e ha sempre un filo d'aria
    const gira = tra((m.giro - giroPrima) / Math.max(dt, 1e-3), 0, 12), apre = tra(busto.y.d * 0.00016, -0.02, 0.13) + 0.016 * gira; giroPrima = m.giro;
    for (const c of vesti) {
      const x = c.da[0] + busto.x.v + bacino.x.v + (c.da[1] - VITA[1]) * -bacino.gira.v, y = c.da[1] + busto.y.v + (c.da[0] - VITA[0]) * bacino.gira.v; if (c.px === null) { c.px = x; c.py = y; }
      const spinta = tra((c.uy * (x - c.px) - c.ux * (y - c.py)) / c.braccio, -0.03, 0.03) * (c.corta ? 0.55 : 1.5); c.px = x; c.py = y;
      const verso = c.vento * (onda(0.62, -c.i * 0.8) + 0.5 * onda(1.13, -c.i * 1.7)) + c.lato * apre + bacino.gira.v * 0.2; c.a = tra(c.a + spinta, -c.max, c.max); c.va += ((verso - c.a) * c.dura - c.va * c.freno) * dt; c.a += c.va * dt;
      c.b = tra(c.b + spinta * 0.8, -c.max, c.max); c.vb += ((c.a * 0.7 + c.vento * onda(0.9, -c.i - 1) - c.b) * c.dura * 0.62 - c.vb * c.freno * 0.6) * dt; c.b += c.vb * dt;
    }
    const tira = -(busto.x.d * 0.012 + testa.gira.d * 0.5);
    aria.forEach((r, i) => spingi(r, (i % 2 ? aria[i - 1].v * 1.1 : tira) + 0.55 * onda(0.71 + (i >> 1) * 0.08, i * 0.8) + 0.25 * onda(1.33, i * 1.7), dt));
    // il braccio giù: dondola con il corpo e, mentre parla, l'avambraccio accompagna le parole
    for (const l of ['d', 's']) {   // gli angoli sono quelli del braccio a destra: meno di zero = in fuori
      const b = braccia[l], v = l === 'd' ? 1 : -1, fuori = m.braccia[l === 'd' ? 1 : 0], fase = l === 'd' ? 0 : 1.1;
      if (stato !== 'parla') { b.chiede = 0; b.prossimo = 0; } else if (sprite) b.chiede = -0.13 - 0.12 * onda(2.1, l === 'd' ? 0 : 2.4);
      else if (T > b.prossimo) { b.chiede = Math.random() < 0.35 ? 0 : -(0.08 + Math.random() * 0.24); b.prossimo = T + 0.5 + Math.random() * 0.9; }
      spingi(b.spalla, (seduta || inquadra === 'mezzo' && daSola ? 0 : SCIOLTE[0]) + 0.012 * onda(0.8, fase) - v * busto.x.d * 0.0011 - v * busto.piega.v * 0.5 + b.chiede * 0.14 - fuori * 0.1, dt);
      spingi(b.gomito, (seduta || inquadra === 'mezzo' && daSola ? 0 : SCIOLTE[1]) - 0.02 + 0.022 * onda(0.8, fase - 0.7) - v * busto.x.d * 0.0012 + b.chiede * (0.7 + 0.5 * L) - fuori * 0.55, dt);
      spingi(b.polso, (seduta || inquadra === 'mezzo' && daSola ? 0 : SCIOLTE[2]) + 0.03 * onda(0.8, fase - 1.4) + b.gomito.d * 0.05 + b.chiede * 0.3 - fuori * 0.2, dt);
    }
    // a figura intera, mentre parla, ogni tanto alza una mano per spiegarsi
    if (stato === 'pensa' && !sprite && !seduta && !mano && sentito === 'neutra' && T > fermaDa + 0.5 && (daSola ? inquadra === 'intera' : posto.piedi)) mano = retePose ? { nome: '', cosa: 'pensosa', posa: 'mento', da: T, durata: 1e6, lati: 'ds' } : { nome: 'indice', cosa: 'pensosa', da: T, durata: 1e6, lati: 'd' };
    if (mano?.cosa === 'pensosa' && mano.durata > 1e5 && stato !== 'pensa') mano.durata = Math.max(0.75, T - mano.da + 0.5);
    if (stato !== 'parla') prossimaSpiega = T + 2 + Math.random() * 3; else if (!sprite && (inquadra === 'intera' || posto.piedi) && !mano && T > prossimaSpiega) { gesto(retePose && Math.random() < 0.4 ? 'presenta' : 'spiega'); prossimaSpiega = T + 6 + Math.random() * 6; }
    // occhi: battito, occhiolino, e il cambio quando prova qualcosa di diverso
    if (T > prossimoBattito && !sprite) { battito = T; prossimoBattito = T + (Math.random() < 0.18 ? 0.32 : 2 + Math.random() * 4.2); }
    const chiusura = (t0, d) => { const q = (T - t0) / d; return t0 < 0 || q > 1 ? 0 : liscio(0, 0.32, q) * (1 - liscio(0.48, 1, q)); };   // giù svelta, su più piano
    m.chiudi = Math.max(m.chiudi, chiusura(battito, 0.26), s.sonno ? tra(0.5 + 0.62 * onda(0.5), 0, 1) : 0);
    m.occhiolino = chiusura(occhiolino, 0.8);
    if (s.occhi !== occhiAdesso) { occhiPrima = occhiAdesso; occhiAdesso = s.occhi; occhiMix = 0; if (!sprite) battito = T - 0.05; }
    occhiMix = Math.min(1, occhiMix + dt * 9);
    const cg = s.ciglia || [0, 0], voluto = [cg[0], cg[1], cg[2] ?? cg[0], cg[3] ?? cg[1]], alza = stato === 'parla' ? -6 * L : stato === 'ascolto' ? -4 : stato === 'pensa' ? -5 : 0;
    for (let i = 0; i < 4; i++) { const vive = alza * (i % 2 ? 1.4 : 1) + 5 * m.chiudi * (i % 2 ? 0.6 : 0.3); sopra[i] += (voluto[i] * entrata + vive - sopra[i]) * Math.min(1, dt * 11); ciglioVivo[i] += (vive - ciglioVivo[i]) * Math.min(1, dt * 11); }
    // bocca: i suoni quando parla, se no quella di come sta
    let vuoleBocca = m.bocca || s.bocca;
    if (stato === 'parla') { if (T > prossimoSuono) { suono = forma(L, voce); prossimoSuono = T + 0.075 + Math.random() * 0.06; } vuoleBocca = suono === 'chiusa' && L < 0.03 ? s.bocca : suono; }
    if (vuoleBocca !== boccaAdesso) { boccaPrima = boccaAdesso; boccaAdesso = vuoleBocca; boccaMix = 0; }
    boccaMix = Math.min(1, boccaMix + dt * (stato === 'parla' ? 22 : 9));
    const verso_ = (tavola, nome, su, giu = su) => { if (nome && tavola[nome] === undefined) tavola[nome] = 0; for (const n in tavola) tavola[n] = n === nome ? Math.min(1, tavola[n] + dt * su) : Math.max(0, tavola[n] - dt * giu); };
    const labbra = V ? V.labbra ?? V.volto : '', zitta_ = !m.bocca && !(stato === 'parla' && (!(suono === 'chiusa' && L < 0.03) || SPALANCATE.has(labbra)));
    if ((V?.volto || '') !== voltoPrima) { voltoPrima = V?.volto || ''; if (!sprite) battito = T - 0.05; }   // un battito copre il passaggio
    verso_(volti.volto, V?.volto || '', 11); verso_(volti.labbra, zitta_ ? labbra : '', stato === 'parla' ? 22 : 10); verso_(volti.lacrime, V?.volto && V.lacrime !== 0 && visi.lacrime.has(V.volto) ? V.volto : '', 5);
    for (const n of ROSSE) volti.rosse[n] = (volti.rosse[n] || 0) + ((V?.rosse?.[0] === n ? V.rosse[1] * entrata : 0) - (volti.rosse[n] || 0)) * Math.min(1, dt * 5);
    apertura += ((APRI[boccaAdesso] || 0) * (stato === 'parla' ? 0.5 + L * 1.1 : 0.7) - apertura) * Math.min(1, dt * 20);
    rossore += (((V ? 0 : s.rossore || 0) * entrata) - rossore) * Math.min(1, dt * 4);
    for (const n of FACCE) if (!BOCCHE_NUOVE.includes(n)) { const si = V?.volto ? !!V.resta?.includes(n) : (s.dentro === n && occhiMix > 0.5) || (s.viso?.includes(n) && !(V && n === 'vampa_guance')); compare[n] = tra((compare[n] || 0) + (si ? dt * 5 : -dt * 6), 0, 1); }
    luce += ((m.luce + (stato === 'ascolto' ? 0.05 : 0) + L * 0.05) - luce) * Math.min(1, dt * 6);
    if (sprite || calma || !granelli) vis += (m.vis - vis) * Math.min(1, dt * 5); else quanto = m.vis ? Math.min(1, quanto + dt / 1.9) : Math.max(0, quanto - dt / 1.5);
    comparsa = Math.min(1, comparsa + dt * 1.6);
    if (voltata && T > voltataFino) voltata = false;
    girata += tra(((voltata ? Math.PI : 0) - girata) * Math.min(1, dt * 5), -dt * 6, dt * 6);
    vicinoOra += (vicino - vicinoOra) * Math.min(1, dt * 4);
    if (inquadraFino && T > inquadraFino) { inquadra = casa; inquadraFino = 0; }
    if (inquadra === 'intera') cercaIntera();
    const v = INQUADRATURE[inquadra === 'intera' && !reteIntera ? 'mezzo' : inquadra].slice(), alzata = (mano?.nome || mano?.posa === 'presenta') && inquadra === 'mezzo' && daSola && T < mano.da + mano.durata - 0.4;
    if (alzata) {   // la mano alzata sporge a destra: ci si sposta quanto basta e, se la tela è stretta, si allarga un po'
      const w = tela.clientWidth || 1, h = tela.clientHeight || 1, vede = w / Math.min(h / (v[2] - v[1]), w / v[3]), largo = mano.nome === 'ciao' ? 1385 : mano.posa ? 1305 : 1262, si = mano.lati.includes('s'), de = mano.lati.includes('d'), destra = de ? largo + vede * 0.05 : ASSE - 300, sinistra = si ? ASSE - largo - vede * 0.05 : 300;
      if (si) { if (vede < destra - sinistra) v[3] = destra - sinistra; v[0] = de ? ASSE / 2 : Math.min(v[0], sinistra + Math.max(vede, v[3], destra - sinistra) / 2); }
      else if (v[0] + vede / 2 < destra) { if (vede >= destra - sinistra) v[0] = destra - vede / 2; else { v[3] = destra - sinistra; v[0] = (destra + sinistra) / 2; } }
    }
    if (inquadra === 'primo' && daSola) {   // su uno schermo alto il viso sta in alto e si vede anche il busto, non il vuoto sopra la testa
      const serve = v[3] * (tela.clientHeight || 1) / (tela.clientWidth || 1), c = v[2] - v[1];
      if (serve > c) { const giu = Math.min(serve - c, INQUADRATURE.mezzo[2] - v[2]); v[2] += giu; v[4] += giu * 0.85; v[1] -= (serve - c - giu) * 0.5; }
    }
    for (let i = 0; i < 5; i++) vistaOra[i] += (v[i] - vistaOra[i]) * Math.min(1, dt * (alzata ? 9 : 3.4));
    segnetti(s);
    return m;
  }

  // --- i segni dei fumetti -----------------------------------------------------------------------------------------------
  // fissi (saltano fuori accanto alla testa e pulsano) o che salgono uno dopo l'altro (cuori, note, zzz)
  const statoSegno = (s) => (statoPrima === 'pensa' && !s.segno ? 'puntini' : s.segno), QUALI_OCCHI = [[545, 322], [716, 322]];
  /** Dove va a finire un punto del viso con la testa girata così. */
  function sulViso(x, y) {
    const q = lastra(dati.lastre.viso, x, y), si = Math.sin(testa.inclina.v), co = Math.cos(testa.inclina.v); x += q[0] * posa[0] + q[2] * posa[1] + q[4] * posa[2] + q[6] * posa[3] - COLLO[0]; y += q[1] * posa[0] + q[3] * posa[1] + q[5] * posa[2] + q[7] * posa[3] - COLLO[1];
    return [COLLO[0] + x * co - y * si + busto.x.v + 26 * busto.gira.v, COLLO[1] + x * si + y * co];
  }
  function segnetti(s) {
    const nome = statoSegno(s), d = SEGNI[nome], k = Math.random;
    if (d?.sale && T > prossimoSegno) {
      const c = d.celle; segniVivi.push({ cella: c[Math.floor(k() * c.length)], da: T, x: 812 + k() * 70, y: 175, vx: 16 + k() * 30, fase: k() * 6, dura: d.dura || 2.2 });
      prossimoSegno = T + d.ogni;
    }
    if (d?.scende && T > prossimoSegno) { segniVivi.push({ come: 'scende', cella: d.celle[Math.floor(k() * d.celle.length)], da: T, x: 280 + k() * 700, y: -150 + k() * 90, vx: (k() - 0.5) * 90, giu: d.scende * (0.8 + 0.4 * k()), fase: k() * 6, lato: d.lato * (0.7 + 0.6 * k()), dura: d.dura }); prossimoSegno = T + d.ogni; }
    if (d?.soffia && T > prossimoSegno) { const [x, y] = sulViso(664, 398); segniVivi.push({ come: 'soffia', cella: d.celle[0], da: T, x, y, dura: d.dura, fase: 0 }); prossimoSegno = T + d.ogni; }
    if (s.cade && T > prossimaGoccia && !sprite) { const [x, y] = s.cade === 'sudore' ? sulViso(k() < 0.5 ? 505 : 755, 250) : sulViso(...(k() < 0.5 ? [541, 442] : [721, 442])); segniVivi.push({ come: 'cade', cella: SEGNI.goccia.celle[0], da: T, x, y, lato: 34 + 14 * k(), dura: 0.9, fase: 0 }); prossimaGoccia = T + 0.3 + 0.35 * k(); }
    segniVivi = segniVivi.filter((x) => T - x.da < x.dura);
  }

  // --- si disegna --------------------------------------------------------------------------------------------------------
  const forze = new Float32Array(F_QUANTI), angoli = new Float32Array(240), pieghe = new Float32Array(240), passi = new Float32Array(8), stesa = new Float32Array(4);
  function quadro(foglio, a, uv, forza) {   // un rettangolo libero: angoli dati, pezzo di foglio dato
    if (forza <= 0.003) return;
    gl.bindTexture(gl.TEXTURE_2D, foglio); gl.uniform1f(progSegni.u.forza, forza); gl.bindBuffer(gl.ARRAY_BUFFER, quadri);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([a[0], a[1], uv[0], uv[1], a[2], a[3], uv[2], uv[1], a[4], a[5], uv[0], uv[3], a[6], a[7], uv[2], uv[3]]), gl.DYNAMIC_DRAW);
    gl.enableVertexAttribArray(progSegni.a.aP); gl.vertexAttribPointer(progSegni.a.aP, 2, gl.FLOAT, false, 16, 0); gl.enableVertexAttribArray(progSegni.a.aUv); gl.vertexAttribPointer(progSegni.a.aUv, 2, gl.FLOAT, false, 16, 8);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
  }
  function stendi(r, foglio, d, primo = 0, ultimo = 99) {
    gl.bindTexture(gl.TEXTURE_2D, foglio); gl.bindBuffer(gl.ARRAY_BUFFER, r.v); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, r.i);
    for (const t of r.tratti.slice(primo, ultimo)) {
      const p = t.iride ? progIridi : prog, { u } = p; gl.useProgram(p.p);
      let da = 0; for (const [n, quanti] of ATTRIBUTI) { if (p.a[n] !== undefined) { gl.enableVertexAttribArray(p.a[n]); gl.vertexAttribPointer(p.a[n], quanti, gl.FLOAT, false, PASSO * 4, da * 4); } da += quanti; }
      gl.uniform1i(u.mappa, 0); gl.uniform4fv(u.vista, stesa); gl.uniform4fv(u.posa, posa); gl.uniform4fv(u.corpo, d.corpo); gl.uniform4fv(u.corpo2, d.corpo2); gl.uniform4fv(u.forze, d.forze || forze);
      gl.uniform2fv(u.palpebre, d.palpebre); gl.uniform1f(u.luce, luce); gl.uniform1f(u.taglio, d.taglio); gl.uniform1f(u.ferma, d.ferma); gl.uniform3fv(u.tinta, tinta); gl.uniform1f(u.dietro, posto.davanti ? 0 : 1); gl.uniform1f(u.orlo, seduta ? BORDO - busto.y.v - sotto : posto.piedi && !posto.davanti ? TERRA - busto.y.v - sotto : 99999);
      if (t.iride) { gl.uniform2f(u.sguardo, guarda.x * 6.5, guarda.y * 3.5); gl.uniform2fv(u.punto, d.punto || [1 / dati.foglio.w, 1 / dati.foglio.h]); }
      else { gl.uniform4fv(u.aria, d.aria); gl.uniform4fv(u.ciglia, d.ciglia || sopra); gl.uniform4fv(u.arto, d.arto || ZERO4); gl.uniform4fv(u.snodi, d.snodi || ZERO4); gl.uniform1f(u.corto, d.corto || 0); gl.uniform1f(u.apri, apertura); gl.uniform4fv(u.cio, d.angoli || angoli); gl.uniform4fv(u.bacino, d.bacino); gl.uniform4fv(u.stoffa, d.stoffa || ZERO4); gl.uniform4fv(u.piedi, passi); }
      gl.drawElements(gl.TRIANGLES, t.quanti, gl.UNSIGNED_SHORT, t.da * 2);
    }
  }

  /** Il viso disegnato: «su» = quello che passa sopra la frangia. Se non c'è niente da far vedere non costa niente. */
  const forzeVisi = new Float32Array(F_QUANTI);
  function stendiVisi(d, su) { if (visi && forzeVisi.viva) stendi(su ? visi.sopra : visi.sotto, trame.visi, { ...d, forze: forzeVisi, ciglia: ciglioVivo, punto: visi.punto }); }

  /** Un braccio in posa: entra girato e si ferma sul disegno, oltrepassandolo appena; se tocca il viso lo segue. */
  function braccioInPosa(l, d, q, fine) {
    const P = POSE_BRACCIA[mano.posa], r = retePose[`${P.pezzo || mano.posa}_${l}`], v = l === 'd' ? 1 : -1, entra = fine > q, k = tra((Math.min(q, fine) - 0.15) / (entra ? 0.34 : 0.22), 0, 1), su = entra ? 1 + 2.4 * (k - 1) ** 3 + 1.4 * (k - 1) ** 2 : liscio(0, 1, k);
    const [a0, g0] = P[l] || P.d, [va, vg] = P.vive(q, onda, l), w = 1 - su, [gx, gy, px, py] = r.snodi; let g = g0 * w + vg * k, y = 0;
    if (P.viso) {   // di quanto si è spostato quel punto del viso: il gomito gira per starci dietro, il resto si alza o si abbassa
      const [x, yv] = sulViso(...P.viso), dx = (x - P.viso[0] - busto.x.v - 26 * busto.gira.v) * k, L = Math.max(200, gy - P.viso[1]); y = (yv - P.viso[1] + d.corpo2[1]) * k; if (l === 'd' || mano.posa !== 'mento') g += v * tra(dx / L, -0.2, 0.2); }
    const f = forzePose[l]; f[F_SEMPRE] = liscio(0, 1, tra((Math.min(q, fine) - 0.13) / 0.05, 0, 1));
    return { rete: r.rete, foglio: trame.pose, come: { ...d, taglio: 99999, corpo: [d.corpo[0], d.corpo[1] - y, d.corpo[2], d.corpo[3]], arto: [v * (a0 * w + va * k), v * g, 0, l === 'd' ? 0 : 1], snodi: [gx, gy, px, py], corto: 0, forze: f } };
  }
  const forzePose = { d: new Float32Array(F_QUANTI), s: new Float32Array(F_QUANTI) };
  /** Le braccia non posate, una alla volta: quella in posa sostituisce quella giù con un passaggio di pochi centesimi. */
  function stendiBraccio(l, d, p = posaBraccio(l)) {
    const inPosa = mano?.posa && retePose && mano.lati.includes(l), q = inPosa ? T - mano.da - (mano.lati.length > 1 && l === 's' ? 0.05 : 0) : -1, fine = mano ? mano.durata - q : 0, m1 = Math.min(q, fine);
    if (!(m1 > 0.18)) stendi(reteArti[l], trame.figura, { ...d, taglio: 99999, ...p });
    if (m1 > 0.13) { const b = braccioInPosa(l, d, q, fine); stendi(b.rete, b.foglio, b.come); }
  }
  const ordine = () => (POSE_BRACCIA[mano?.posa]?.prima === 'd' ? ['d', 's'] : ['s', 'd']);

  /** Com'è messo un braccio: giù con le sue molle, o alzato. A metà strada il disegno dritto lascia il posto a quello piegato, e l'avambraccio gira sul gomito. */
  const forzeArti = { d: new Float32Array(F_QUANTI), s: new Float32Array(F_QUANTI) };
  function posaBraccio(l) {
    const b = braccia[l], f = forzeArti[l], CAMBIO = 0.15; f.fill(0);
    const q = mano && mano.lati.includes(l) ? T - mano.da - (mano.lati.length > 1 && l === 's' ? 0.05 : 0) : -1, fine = q >= 0 ? mano.durata - q : -1, m1 = Math.min(q, fine);
    let a = b.spalla.v, g = b.gomito.v, p = b.polso.v, dove = ARTI.giu, corto = 0;
    if (m1 > CAMBIO && !(mano.posa && retePose)) {
      const vicinoBusto = inquadra === 'mezzo', cosa = mano.cosa, k = tra((m1 - CAMBIO) / 0.36, 0, 1), sale = fine > q ? 1 + 2.2 * (k - 1) ** 3 + 1.2 * (k - 1) ** 2 : liscio(0, 1, k), dentro = liscio(0.36, 0.6, q) * (1 - liscio(mano.durata - 0.75, mano.durata - 0.45, q));
      f[B_ALTO] = f[POSTI_ARTI.alta] = 1; dove = ARTI.piegato;
      if (cosa === 'conserte') {   // un avambraccio sopra l'altro, le mani spariscono dietro le maniche
        const v = l === 'd' ? 1 : -1, x = (n) => (l === 'd' ? n : ASSE - n), e = fine > q ? liscio(0, 1.5, k * 1.5) : liscio(0, 1, k);
        return { arto: [v * (CONSERTE[l][0] * e + 0.006 * onda(1.5)), v * (1.92 + (CONSERTE[l][1] - 1.92) * e + 0.012 * onda(1.5, 0.6)), 0, l === 'd' ? 0 : 1], snodi: [x(dove.gomito[0]), dove.gomito[1], x(dove.polso[0]), dove.polso[1]], corto: CONSERTE[l][2] * e, forze: f };
      }
      f[POSTI_ARTI[`m_${mano.nome}`]] = 1;
      // dove si ferma la mano e come si muove lassù: saluta, dà due colpetti, dondola, accompagna le parole
      const w = (q - 0.42) * (cosa === 'esulta' ? 13 : 10.5), fermo = { indice: -0.16, vittoria: -0.1, spiega: 0.62, esulta: vicinoBusto ? -0.04 : 0.12 }[cosa] ?? (mano.nome === 'indice' ? -0.16 : sprite && vicinoBusto ? -0.18 : 0);
      const posata = VICINO_AL_VISO[cosa];
      const [da, dp] = posata ? [0.015 * Math.sin(q * 1.6), 0.03 * Math.sin(q * 1.6 + 1)] : mano.nome === 'indice' ? [0.05 * Math.sin(q * 5), 0.12 * Math.max(0, Math.sin(q * 7))] : mano.nome === 'vittoria' ? [0.06 * Math.sin(q * 4.4), 0.1 * Math.sin(q * 4.4 - 0.8)]
        : cosa === 'spiega' ? [0.1 * Math.sin(q * 5.2), 0.14 * Math.sin(q * 5.2 - 0.9)] : [(vicinoBusto ? sprite ? 0.11 : 0.13 : 0.19) * Math.sin(w), 0.13 * Math.sin(w - 0.9)];   // da vicino si muove meno, così la mano resta nell'immagine
      a = -0.05 * (1 - sale) + 0.012 * Math.sin(w - 0.6) * dentro + b.spalla.v * 0.6;
      g = fermo + (1.92 - fermo) * (1 - sale) + da * dentro + 0.02 * onda(1.1); p = 0.34 * (1 - sale) + dp * dentro + (cosa === 'spiega' ? 0.16 * sale : 0);
      if (posata) { a += posata[0] * sale; g += posata[1] * sale; p += posata[2] * sale; corto = posata[3] * sale; }   // la mano va verso il viso
    } else {
      f[POSTI_ARTI.giu] = 1;
      if (m1 >= 0) { const parte = liscio(0, CAMBIO + 0.05, m1); a -= 0.09 * parte; g -= (mano.posa === 'fianchi' ? 0.3 : 0.6) * parte; p += 0.3 * parte; }
    }
    const v = l === 'd' ? 1 : -1, x = (n) => (l === 'd' ? n : ASSE - n);
    return { arto: [v * a, v * g, v * p, l === 'd' ? 0 : 1], snodi: [x(dove.gomito[0]), dove.gomito[1], x(dove.polso[0]), dove.polso[1]], corto: seduta && dove === ARTI.giu ? SED.braccia * (1 - 0.4 * posto.aria) : corto, forze: f, posata: seduta && dove === ARTI.giu && posto.aria < 0.35 && !(m1 > 0.13) };
  }

  const SCIOLTE = [0.11, 0.1, 0.4];   // a figura intera le braccia stanno più vicine al corpo che nel disegno
  const CONSERTE = { d: [0.27, 4.42, 0.33], s: [0.2, 4.4, 0.27] };
  // spalla, gomito, polso, quanto il gomito viene avanti
  const VICINO_AL_VISO = { pensosa: [0, 0.02, -0.81, 0], zitta: [0.26, -0.88, 0.72, 0], posa: [0.25, -0.34, 0.1, 0] };
  function disegna(m) {
    const w = tela.width, h = tela.height; if (!w || !h) return;
    gl.viewport(0, 0, w, h); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
    if (!pronto) return;
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.activeTexture(gl.TEXTURE0);
    // l'inquadratura: il centro, quanto si vede, e il giro su se stessa (si stringe e dall'altra parte c'è la schiena)
    const [cx, alto, basso, largo, sfuma] = vistaOra, k0 = Math.min(h / (basso - alto), w / largo) * vicinoOra * (0.965 + 0.035 * liscio(0, 1, comparsa));
    const gr = girata + m.giro, gira = Math.cos(gr), dietro = gira < 0, kx = k0 * Math.max(0.03, Math.abs(gira)), ky = k0 * (1 - m.schiaccia);
    // quando è a mezzo busto poggia in basso, come se sbucasse dal bordo; con più spazio sopra resta al centro
    const fondo = lineaFissa ?? h, yBasso = basso - (basso - alto) * (1 - 1 / vicinoOra) * 0.35;
    stesa.set([2 * kx * specchio / w, -2 * ky / h, -2 * cx * kx * specchio / w + (2 * centroX) / w, 1 - 2 * (fondo - yBasso * ky + (busto.y.v + sotto) * k0) / h]);
    const f = vis * (daSola && !granelli ? liscio(0, 0.7, comparsa) : 1), respiro = 0.5 + 0.5 * onda(SENTIMENTI[sentito].sonno ? 0.95 : 1.5), interaSi = reteIntera && basso > 1300;
    if (daSola) { const o = f > 0.995 ? '' : f.toFixed(3); if (tela.style.opacity !== o) tela.style.opacity = o; }
    if (f <= 0.003) return;
    const misteriosa = !sprite && granelli && quanto < 1; if (!misteriosa) daSeminare = true;
    if (misteriosa && daSeminare) { daSeminare = false; const v = [...stesa]; figura(m, f, respiro, interaSi, basso, sfuma, dietro, true); granelli.semina(v, w * h > 260000 ? 7000 : 3600); gl.clear(gl.COLOR_BUFFER_BIT); gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.activeTexture(gl.TEXTURE0); }
    if (daSola && interaSi) pedana(misteriosa ? liscio(-0.3, 0.3, quanto) : 1);
    if (!misteriosa || quanto > 0.44) figura(m, f, respiro, interaSi, basso, sfuma, dietro, false);
    if (misteriosa) incanta(k0, interaSi);
  }
  /** I granelli di luce, e la figura che si vede solo fin dove sono arrivati. */
  function incanta(k0, interaSi) {
    const ok = granelli.pronte, riga = ok ? granelli.soglia(quanto) : 0, morbido = ok ? granelli.alta * 0.05 : 1; if (!ok) return;
    if (quanto > 0.44) { sfumo(); gl.useProgram(progSegni.p); gl.uniform3f(progSegni.u.tinge, 1, 1, 1); gl.uniform1i(progSegni.u.mappa, 0); gl.uniform4fv(progSegni.u.vista, stesa); gl.blendFunc(gl.ZERO, gl.SRC_ALPHA); const su = riga - 9000; quadro(trame.sfumo, [-9000, su, 9000, su, -9000, riga + morbido, 9000, riga + morbido], [0, (9000 + morbido) / morbido, 1, 0], 1); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); }
    granelli.disegna(stesa, quanto, { centro: interaSi ? [629, 1180] : [629, 560], raggio: interaSi ? 400 : 250, tempo: T, punto: Math.max(2.2, k0 * (interaSi ? 13 : 7)), luce: [0.35 + tinta[0] * 0.75, 0.3 + tinta[1] * 0.75, 0.35 + tinta[2] * 0.75] });
  }
  /** Ai suoi piedi: cerchi di luce che girano piano, e un velo che sale, come un ologramma proiettato. */
  function pedana(forza) {
    if (!trame.pedana) { trame.pedana = trama(cerchi()); } const X = 645, Y = 3366, cerchio = (r, a, uv, q) => { const p = [[-1, -1], [1, -1], [-1, 1], [1, 1]].flatMap(([x, y]) => { const c = Math.cos(a) * r, s = Math.sin(a) * r; return [X + x * c - y * s, Y + (x * s + y * c) * 0.2]; }); quadro(trame.pedana, p, uv, q * forza); };
    gl.useProgram(progSegni.p); gl.uniform3f(progSegni.u.tinge, 0.35 + tinta[0] * 0.7, 0.3 + tinta[1] * 0.7, 0.35 + tinta[2] * 0.7); gl.uniform1i(progSegni.u.mappa, 0); gl.uniform4fv(progSegni.u.vista, stesa); gl.blendFunc(gl.ONE, gl.ONE);
    const vivo = 0.75 + 0.25 * onda(1.1) + 0.5 * livello + (statoPrima === 'ascolto' ? 0.35 : 0);
    quadro(trame.pedana, [X - 1050, -420, X + 1050, -420, X - 1050, 3500, X + 1050, 3500], [0.5, 0, 1, 1], 0.2 * forza * vivo);   // un chiarore dietro di lei: i vestiti scuri si staccano dallo sfondo
    cerchio(760, 0, [0.5, 0, 1, 1], 0.5 * vivo); cerchio(700, T * 0.22, [0, 0, 0.5, 1], 0.75 * vivo); cerchio(500, -T * (statoPrima === 'pensa' ? 1.6 : 0.34), [0, 0, 0.5, 1], 0.6 * vivo);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
  }
  function cerchi() {   // a sinistra gli anelli, a destra l'alone
    const t = foglioVuoto(1024, 512), c = t.getContext('2d'); c.save(); c.translate(256, 256); c.strokeStyle = '#fff'; const arco = (r, l, a, b, al) => { c.globalAlpha = al; c.lineWidth = l; c.beginPath(); c.arc(0, 0, r, a, b); c.stroke(); };
    arco(236, 3, 0, 7, 0.9); arco(222, 9, 0.3, 1.7, 0.75); arco(222, 9, 2.6, 3.5, 0.75); arco(222, 9, 4.3, 5.9, 0.75); arco(196, 1.6, 0, 7, 0.6); for (let i = 0; i < 72; i++) { const a = i * Math.PI / 36, r = i % 6 ? 204 : 198; c.globalAlpha = i % 6 ? 0.45 : 0.9; c.lineWidth = i % 6 ? 1.6 : 3; c.beginPath(); c.moveTo(Math.cos(a) * r, Math.sin(a) * r); c.lineTo(Math.cos(a) * 213, Math.sin(a) * 213); c.stroke(); } c.restore();
    const g = c.createRadialGradient(768, 256, 0, 768, 256, 250); g.addColorStop(0, 'rgba(255,255,255,.62)'); g.addColorStop(0.35, 'rgba(255,255,255,.3)'); g.addColorStop(1, 'rgba(255,255,255,0)'); c.fillStyle = g; c.fillRect(512, 0, 512, 512); return t;
  }
  function figura(m, f, respiro, interaSi, basso, sfuma, dietro, zitta) {
    const d = { corpo: [busto.gira.v, 6 * respiro, busto.piega.v, busto.x.v], corpo2: [3 * respiro, seduta ? SED.collo * (1 - 0.7 * liscio(0, 1, mossa.v)) : 0, 0, testa.inclina.v], bacino: interaSi ? [bacino.x.v, 0, bacino.gira.v, 0] : ZERO4, aria: aria.map((r) => r.v * (interaSi ? 0.4 : 1)),
                palpebre: [0, 0], taglio: interaSi ? 1206 : 99999, ferma: interaSi ? 1 : 0 };
    if (dietro && reteIntera) { stendi(reteIntera.schiena, trame.intera, { ...d, corpo2: ZERO4, forze: TUTTO, taglio: 99999 }); if (!interaSi) { sfumaSotto(sfuma, basso - 10); sfumaLati(); } return; }
    // quanto si vede ogni pezzo
    forze.fill(0); forze[F_SEMPRE] = 1; forze[F_SOTTO] = 1; forze[F_SOPRA] = 0.62; forze[F_GUANCE] = rossore;
    if (mano && T > mano.da + mano.durata) mano = null;
    // occhi: quello di prima se ne va sotto quello nuovo; la palpebra scende e in fondo c'è l'occhio chiuso
    const disegnato = voltoDi(sentito)?.volto, chiusoGia = disegnato ? disegnato === 'ridente' : GIA_CHIUSI.has(occhiAdesso);
    const iA = OCCHI.indexOf(occhiAdesso), iP = OCCHI.indexOf(occhiPrima), chiusi = OCCHI.indexOf('chiusi'), wink = OCCHI.indexOf('occhiolino'), c = chiusoGia ? 0 : m.chiudi, giuTutta = liscio(0.72, 0.98, c);
    if (occhiMix < 1) { if (iP < iA) { forze[F_OCCHI + iP] = 1; forze[F_OCCHI + iA] = occhiMix; } else { forze[F_OCCHI + iA] = 1; forze[F_OCCHI + iP] = 1 - occhiMix; } forze[F_CIGLIA + iP] = 1 - occhiMix; forze[F_CIGLIA + iA] = occhiMix; }
    else forze[F_OCCHI + iA] = forze[F_CIGLIA + iA] = 1;
    if (giuTutta > 0) { for (let i = 0; i < 8; i++) { if (i > chiusi) forze[F_OCCHI + i] *= 1 - giuTutta; forze[F_CIGLIA + i] *= 1 - giuTutta; } forze[F_OCCHI + chiusi] = Math.max(forze[F_OCCHI + chiusi], iA > chiusi ? 1 : giuTutta); forze[F_CIGLIA + chiusi] = Math.max(forze[F_CIGLIA + chiusi], giuTutta); }
    // la faccia disegnata prende il posto di occhi, sopracciglia e bocca; quando la palpebra arriva in fondo c'è lo stesso occhio chiuso di sempre
    let qV = 0, qB = 0; forzeVisi.fill(0);
    for (const n in volti.volto) qV = Math.max(qV, volti.volto[n]); for (const n in volti.labbra) qB = Math.max(qB, volti.labbra[n]);
    if (qV > 0) {
      const via = 1 - liscio(0, 1, qV); for (let i = 0; i < 8; i++) { forze[F_OCCHI + i] *= via; forze[F_CIGLIA + i] *= via; } forze[F_SOTTO] *= via; forze[F_SOPRA] *= via;
      if (giuTutta > 0) { forze[F_OCCHI + chiusi] = Math.max(forze[F_OCCHI + chiusi], giuTutta); forze[F_CIGLIA + chiusi] = Math.max(forze[F_CIGLIA + chiusi], giuTutta); }
    }
    const lid = Math.min(1, c / 0.86), o = chiusoGia || disegnato === 'linguaccia' ? 0 : m.occhiolino, k = liscio(0.7, 0.95, o); d.palpebre = [lid, Math.max(lid, Math.min(1, o / 0.85))];
    if (k > 0) { const via = Math.min(1, 2 - 2 * k), entra = Math.min(1, 2 * k); for (let i = 0; i < 7; i++) { forze[F_OCCHI + i] *= via; forze[F_CIGLIA + i] *= via; } if (qV < 0.5) forze[F_OCCHI + wink] = forze[F_CIGLIA + wink] = entra; }
    for (let i = 0; i < 8; i++) forze[F_IRIDI + i] = forze[F_OCCHI + i];
    forzeVisi.viva = qV > 0 || qB > 0; const resta = (1 - giuTutta) * (1 - liscio(0.3, 1, k));
    VISI.forEach((n, i) => { const q = liscio(0, 1, volti.volto[n] || 0); forzeVisi[V_OCCHI + i] = q * resta; forzeVisi[V_CIGLIO + i] = q; forzeVisi[V_SOPRA + i] = 0.62 * q; forzeVisi[V_BOCCHE + i] = liscio(0, 1, volti.labbra[n] || 0); forzeVisi[V_LACRIME + i] = volti.lacrime[n] || 0; if (volti.lacrime[n] > 0) forzeVisi.viva = true; });
    if (k > 0 && qV >= 0.5) { const i = VISI.indexOf('linguaccia'); forzeVisi[V_OCCHI + i] = Math.max(forzeVisi[V_OCCHI + i], Math.min(1, 2 * k) * (1 - giuTutta)); }   // l'occhiolino disegnato
    ROSSE.forEach((n, i) => { const q = volti.rosse[n] || 0; forzeVisi[V_ROSSE + i] = q; if (q > 0.01) forzeVisi.viva = true; });
    for (const [n, q] of Object.entries(compare)) { if (q < 0.004) continue; const negli = facce.strati.find((x) => x.n === n).occhi; forze[F_FACCE + FACCE.indexOf(n)] = negli ? q * (1 - liscio(0.55, 0.9, c)) : q; if (SENZA_IRIDE.has(n)) for (let i = 0; i < 8; i++) forze[F_IRIDI + i] *= 1 - q; }
    const bA = BOCCHE.indexOf(boccaAdesso), bP = BOCCHE.indexOf(boccaPrima), sA = postoBocca(bA), sP = postoBocca(bP);
    if (boccaMix < 1 && bP !== bA) { if (bA > 7 || bP > 7) { forze[sP] = 1 - boccaMix; forze[sA] = boccaMix; } else if (bP < bA) { forze[sP] = 1; forze[sA] = boccaMix; } else { forze[sA] = 1; forze[sP] = 1 - boccaMix; } } else forze[sA] = 1;
    if (qB > 0) { const via = 1 - liscio(0, 1, qB); forze[sA] *= via; if (sP !== sA) forze[sP] *= via; }
    ciocche.forEach((x, i) => { angoli[i * 4] = x.a * (interaSi ? 0.5 : 1); angoli[i * 4 + 1] = (x.b - x.a * 0.2) * (interaSi ? 0.5 : 1); angoli[i * 4 + 2] = x.x; angoli[i * 4 + 3] = x.y; });
    if (interaSi) stendi(reteIntera.capelli, trame.intera, { ...d, aria: aria.map((r) => r.v), forze: TUTTO, taglio: 99999, ferma: 0 });   // le punte dei capelli, dietro a tutto
    if (seduta && interaSi && trame.seduta) { disegnaSeduta(d); if (!zitta) disegnaSegni(1, true); return; }
    stendi(rete, trame.figura, d, 0, rete.fronte); stendiVisi(d); stendi(reteFacce, trame.facce, d); stendi(rete, trame.figura, d, rete.fronte); stendiVisi(d, true);
    if (interaSi) {   // dalla vita in giù sta sopra, così la giunta non si vede; i piedi restano a terra anche quando il corpo scende o si alza
      vesti.forEach((c, i) => { pieghe[i * 4] = c.a; pieghe[i * 4 + 1] = c.b; pieghe[i * 4 + 2] = c.da[0]; pieghe[i * 4 + 3] = c.da[1]; });
      const su = -busto.y.v, vola = Math.max(liscio(34, 150, su), posto.piedi ? posto.aria : 0);   // oltre un certo punto i piedi si staccano, e in aria si raccolgono
      ['s', 'd'].forEach((l, i) => { const p = piedi[l], g = l === 's' ? -1 : 1; passi[i * 4] = p[0] - g * 10 * vola; passi[i * 4 + 1] = p[1] + Math.min(su, 34) - (i ? 46 : 84) * vola; passi[i * 4 + 2] = p[2] - g * 0.1 * vola; passi[i * 4 + 3] = p[3] + g * (Math.max(0, -su) * 0.2 + 18 * vola); });
      stendi(reteIntera.veste, trame.intera, { ...d, palpebre: [0, 0], ferma: 0, angoli: pieghe, stoffa: [T * ritmo(1.5), 7, T * ritmo(2.2), 0], forze: TUTTO, taglio: 99999 });
    }
    if (reteArti) {
      const p = { s: posaBraccio('s'), d: posaBraccio('d') }; for (const l of ordine()) stendiBraccio(l, d, p[l]);
      if (mano?.cosa === 'conserte') { const f = SOLO_ALTO; f.fill(0); f[POSTI_ARTI.alta] = 1; stendi(reteArti.s, trame.figura, { ...d, taglio: 99999, ...p.s, forze: f }); }   // la manica copre la mano dell'altro braccio
    }
    if (!interaSi) { sfumaSotto(sfuma, basso - 10); sfumaLati(); }
    if (!zitta) disegnaSegni(quanto < 1 ? liscio(0.9, 1, quanto) : 1, interaSi);
  }
  /** Seduta: il cappotto tra i capelli e il busto, poi le gambe accavallate, poi le braccia (posate, o alzate se sta facendo un gesto). */
  function disegnaSeduta(d) {
    const [giroB, respiro, piega, spostato] = d.corpo, seno = Math.sin(testa.inclina.v), cose = Math.cos(testa.inclina.v), su = 1 - liscio(780, 1230, 880), mx = 645, my = 466;
    if (!SED.lastra) SED.lastra = lastra(dati.lastre.viso, mx, my);   // di quanto si sposta il mento quando la testa si gira
    const q = SED.lastra, cx = mx + q[0] * posa[0] + q[2] * posa[1] + q[4] * posa[2] + q[6] * posa[3] - COLLO[0], cy = my + q[1] * posa[0] + q[3] * posa[1] + q[5] * posa[2] + q[7] * posa[3] - COLLO[1];
    const busto_ = (x, y) => { x += 26 * giroB * su - VITA[0]; y -= respiro * su + VITA[1]; const s = Math.sin(piega), c = Math.cos(piega); return [VITA[0] + x * c - y * s + spostato, VITA[1] + x * s + y * c]; };
    const s = { onda, dondola: dondola.v, scalcia: scalcia.v, aria: posto.aria, posa: liscio(0, 1, mossa.v), corte: tra(posto.gambe / (FONDO - BORDO), SED.corto, 1) * (1 - 0.16 * posto.aria), busto: busto_,
      mento: [COLLO[0] + cx * cose - cy * seno - mx + SED.mento[0], COLLO[1] + cx * seno + cy * cose - my + SED.mento[1] + d.corpo2[1]] };
    const o = { foglio: trame.seduta, vista: stesa, luce, tinta, orlo: posto.davanti ? 99999 : BORDO - busto.y.v - sotto }, metti = (nome, forza = 1) => seduti.metti(nome, s, { ...o, forza });
    stendi(rete, trame.figura, d, 0, 1); metti('cappotto'); stendi(rete, trame.figura, d, 1, rete.fronte); stendiVisi(d); stendi(reteFacce, trame.facce, d); stendi(rete, trame.figura, d, rete.fronte); stendiVisi(d, true);
    metti('sotto'); metti('vita'); metti('sopra');
    for (const l of ordine()) {
      const p = posaBraccio(l); if (!p.posata) { stendiBraccio(l, d, p); continue; }
      if (l === 's') { metti('braccio_s'); continue; }
      metti('ginocchio', liscio(0.5, 0.62, s.posa)); metti('mento', 1 - liscio(0.6, 0.74, s.posa));
    }
    if (mano?.cosa === 'conserte') { const f = SOLO_ALTO; f.fill(0); f[POSTI_ARTI.alta] = 1; const p = posaBraccio('s'); if (!p.posata) stendi(reteArti.s, trame.figura, { ...d, taglio: 99999, ...p, forze: f }); }
  }
  function sfumo() {   // da pieno a niente, in 64 passi
    if (!trame.sfumo) { const t = foglioVuoto(2, 64), x = t.getContext('2d'); for (let i = 0; i < 64; i++) { x.fillStyle = `rgba(255,255,255,${1 - liscio(1, 62, i)})`; x.fillRect(0, i, 2, 1); } trame.sfumo = trama(t); }
    return trame.sfumo;
  }
  /** In basso la figura svanisce tutta insieme (se no, sotto la manica mezza trasparente si vedrebbe il braccio). */
  function sfumaSotto(da, a) {
    if (da > 5000) return; sfumo();
    gl.useProgram(progSegni.p); gl.uniform3f(progSegni.u.tinge, 1, 1, 1); gl.uniform1i(progSegni.u.mappa, 0); gl.uniform4fv(progSegni.u.vista, stesa); gl.blendFunc(gl.ZERO, gl.SRC_ALPHA);
    const y = a + 900; quadro(trame.sfumo, [-9000, da, 9000, da, -9000, y, 9000, y], [0, 0, 1, (y - da) / (a - da)], 1);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
  }
  /** I capelli che escono dai lati della tela svaniscono piano, invece di finire con un taglio dritto. */
  function sfumaLati() {
    if (!daSola) return;
    gl.useProgram(progSegni.p); gl.uniform3f(progSegni.u.tinge, 1, 1, 1); gl.uniform1i(progSegni.u.mappa, 0); gl.uniform4f(progSegni.u.vista, 1, 1, 0, 0); gl.blendFunc(gl.ZERO, gl.SRC_ALPHA);
    for (const l of [-1, 1]) quadro(sfumo(), [l * 0.89, -1, l * 0.89, 1, l, -1, l, 1], [0, 0, 1, 1], 1);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
  }
  const TUTTO = new Float32Array(F_QUANTI).fill(1), SOLO_ALTO = new Float32Array(F_QUANTI), ZERO4 = [0, 0, 0, 0];
  let lineaFissa = null, centroX = 0, specchio = 1; const tinta = [0.6, 0.35, 0.95];

  function disegnaSegni(f, lontano = false) {
    gl.useProgram(progSegni.p); gl.uniform3f(progSegni.u.tinge, 1, 1, 1); gl.uniform1i(progSegni.u.mappa, 0); gl.uniform4fv(progSegni.u.vista, stesa);
    const uv = (c) => { const [x, y] = [c % SEGNI.colonne, Math.floor(c / SEGNI.colonne)], n = SEGNI.colonne, r = SEGNI.righe; return specchio < 0 ? [(x + 1) / n, y / r, x / n, (y + 1) / r] : [x / n, y / r, (x + 1) / n, (y + 1) / r]; };
    const segno = (x, y, lato, a, cella, forza) => { const c = Math.cos(a) * lato / 2, s = Math.sin(a) * lato / 2; quadro(trame.segni, [x - c + s, y - s - c, x + c + s, y + s - c, x - c - s, y - s + c, x + c - s, y + s + c], uv(cella), forza); };
    const ox = busto.x.v + testa.gira.v * 80, oy = testa.alza.v * 50, S = SENTIMENTI[sentito], nome = statoSegno(S), d = SEGNI[nome], G = !lontano ? 1 : guidata ? 2.4 : 1.75, lx = (x) => (lontano ? 629 + (x - 629) * 1.24 : x), ly = (y) => (lontano ? 200 + (y - 200) * 1.3 : y);   // da lontano più grandi, se no non si leggono
    if (d?.posti) {
      const q = T - Math.max(sentitoDa, nome === 'puntini' ? fermaDa : 0), k = liscio(0, 0.22, q), rimbalzo = 1 + 0.35 * Math.sin(Math.min(q, 0.5) / 0.5 * Math.PI) * (1 - liscio(0.2, 0.5, q));
      const fuori = sentitoFino && nome !== 'puntini' ? 1 - liscio(sentitoFino - 0.3, sentitoFino, T) : 1;
      d.celle.forEach((c, i) => { const p = d.posti[i % d.posti.length];
        const acceso = nome === 'puntini' ? liscio(i * 0.33, i * 0.33 + 0.2, (T * 0.8) % 1.4) : 1;
        segno(lx(p[0]) + ox, ly(p[1]) + oy + 5 * onda(2.4, i), p[2] * G * k * rimbalzo * (1 + 0.05 * onda(d.pulsa || 3, i)), (p[3] || 0) + (d.gira ? T * d.gira : 0.05 * onda(2.2, i)), c, f * k * fuori * acceso); });
    }
    if (d?.orbita) for (let i = 0; i < d.orbita; i++) {   // stelline che le girano attorno alla testa
      const a = T * ritmo(3.1) + i * 2 * Math.PI / d.orbita, vicino = 0.5 + 0.5 * Math.sin(a), k = liscio(0, 0.4, T - sentitoDa); segno(629 + ox + 255 * Math.cos(a), 78 + oy + 52 * Math.sin(a), (52 + 34 * vicino) * (lontano ? G * 0.77 : 1) * k, 0.3 * onda(2, i), d.celle[i % d.celle.length], f * k * (0.35 + 0.65 * vicino));
    }
    for (const x of segniVivi) {
      const q = (T - x.da) / x.dura, t = T - x.da, entra = liscio(0, 0.15, q) * (1 - liscio(0.7, 1, q));
      if (x.come === 'scende') { const g = lontano ? 1.5 : 1, L = lontano ? G * 0.86 : 1; segno(629 + (x.x - 629) * g + x.vx * t + 30 * Math.sin(t * 2.2 + x.fase), (x.y + x.giu * t) * g, x.lato * L, t * 1.3 * (x.fase > 3 ? 1 : -1) + x.fase, x.cella, f * entra); continue; }
      if (x.come === 'soffia') { segno(x.x + 190 * liscio(0, 1.3, q) + 30, x.y + 8 - 26 * q, (50 + 80 * q) * (lontano ? 1.4 : 1), 0, x.cella, f * entra * 0.95); continue; }
      if (x.come === 'cade') { segno(x.x, x.y + 30 * t + 520 * t * t, x.lato * (lontano ? 1.5 : 1), 0, x.cella, f * (1 - liscio(0.75, 1, q))); continue; }
      const lato = (40 + 60 * liscio(0, 0.5, q)) * G;
      segno(lx(x.x) + ox + x.vx * q * 2 + 14 * Math.sin(q * 6 + x.fase), ly(x.y) + oy - 210 * q * (lontano ? 1.3 : 1), lato, 0.18 * Math.sin(q * 5 + x.fase), x.cella, f * entra);
    }
  }

  // --- il giro -------------------------------------------------------------------------------------------------------------
  let misura = '', piu = 2, lenti = 0;
  function misure() {
    if (sprite) return;
    const r = Math.min(Math.max(devicePixelRatio || 1, 1) * piu, 2), w = Math.round(tela.clientWidth * r), h = Math.round(tela.clientHeight * r);
    if (misura === `${w}x${h}`) return;
    misura = `${w}x${h}`; tela.width = w; tela.height = h;
  }
  function giro() {
    if (fermo) return;
    requestAnimationFrame(giro);
    if (document.hidden || !tela.clientWidth) return;
    const t = ora(), { stato = 'riposo', livello: L = 0, colori: col, voce } = leggi() || {};
    // la voce si genera sulla stessa scheda video: mentre pensa e parla 30 fotogrammi al secondo, se no 60
    if (t - prima < 1 / (sentito === 'assonnata' ? 20 : stato === 'pensa' || stato === 'parla' ? 30 : 60) - 0.002) return;
    if (piu > 1 && quanto >= 1 && stato !== 'parla' && stato !== 'pensa' && sentito !== 'assonnata') { lenti = t - prima > 0.03 ? lenti + 1 : Math.max(0, lenti - 0.25); if (lenti > 50) { piu = 1; lenti = 0; } }
    const dt = Math.min(0.05, t - prima); prima = t;
    misure(); livello += (L - livello) * Math.min(1, dt * 18);
    if (col?.a) { const c = esa(col.a); for (let i = 0; i < 3; i++) tinta[i] += (c[i] - tinta[i]) * Math.min(1, dt * 3); }
    if (!pronto) { gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); return; }
    let m; for (let resta = dt; resta > 1e-5; resta -= 1 / 60) m = muovi(Math.min(resta, 1 / 60), stato, livello, voce);   // a passi piccoli: i capelli restano fluidi anche a pochi fotogrammi
    disegna(m);
  }
  const esa = (c) => { const m = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})/i.exec(String(c)); if (m) return m.slice(1, 4).map((v) => parseInt(v, 16) / 255);
    const n = String(c).match(/\d+(\.\d+)?/g); return n && n.length >= 3 ? n.slice(0, 3).map((v) => v / 255) : [0.6, 0.35, 0.95]; };
  if (daSola) requestAnimationFrame(giro);

  // --- guidata da fuori (la figura piccola dal vivo) ----------------------------------------------------------------------
  /** Un passo di «dt» secondi e il disegno; «vista» è l'inquadratura, «giu» quanto è nascosta sotto il bordo da cui spunta. */
  function avanza(dt, { stato = 'riposo', livello: L = 0, voce = null, giu = 0, vista = null } = {}) {
    if (!pronto) return false;
    let m = null; const da = sotto; dt = tra(dt, 0.001, 0.25); livello += (L - livello) * Math.min(1, dt * 18);
    for (let resta = dt; resta > 1e-5; resta -= 1 / 60) { const p = Math.min(resta, 1 / 60); sotto = giu + (da - giu) * tra((resta - p) / dt, 0, 1); m = muovi(p, stato, livello, voce); }
    if (vista) vistaOra.splice(0, 5, ...vista);
    disegna(m); return true;
  }
  /** La spostano di colpo (trascinata, o mentre cammina): capelli, testa e braccia restano indietro e poi la raggiungono. */
  function scuoti(dx, dy = 0) {
    if (cammina && posto.piedi) { strada += Math.abs(dx); if (dx) versoPasso = Math.sign(dx); }
    for (const c of ciocche) if (c.px !== null) { const k = c.davanti ? 0.1 : 0.34; c.px -= dx * k; c.py -= dy * k; }   // la frangia meno, se no copre gli occhi
    const x = tra(dx, -90, 90); busto.x.v = tra(busto.x.v - x * 0.09 * (seduta ? 0.3 : posto.piedi ? 0.4 : 1), -40, 40); dondola.d = tra(dondola.d + x * 0.02, -2.2, 2.2); testa.inclina.d = tra(testa.inclina.d - x * 0.0065, -1.3, 1.3); testa.gira.d = tra(testa.gira.d + x * 0.004, -1.2, 1.2);
  }
  function rivolgi({ guarda: g, verso: v, cammina: c } = {}) { if (g !== undefined) fissa = g; if (v !== undefined) verso = v; if (c !== undefined) { if (c && !cammina) strada = FALCATA; cammina = c; } }
  /** Tocca terra dopo un salto: il corpo scende sulle ginocchia e si rialza, i capelli arrivano dopo. */
  function atterra(forza = 1) { busto.y.d += 620 * forza; for (const c of ciocche) if (c.py !== null) c.py -= 26 * forza; }

  // --- i fotogrammi per la figura sulla barra ---------------------------------------------------------------------------
  // ogni posa: quanto dura il giro, in che stato è, cosa prova, che cosa fa
  const POSE = {
    riposo: { stato: 'riposo', batte: [0.36, 0.86] }, parla: { stato: 'parla' }, ascolta: { stato: 'ascolto', batte: [0.6] }, pensa: { stato: 'pensa', batte: [0.5], tiene: 'pensosa' },
    risata: { prova: 'risata' }, innamorata: { prova: 'innamorata', batte: [0.5], tiene: 'guance' }, entusiasta: { prova: 'entusiasta' }, furba: { prova: 'furba', batte: [0.5] }, orgogliosa: { prova: 'orgogliosa', tiene: 'fianchi' }, offesa: { prova: 'offesa' }, furiosa: { prova: 'furiosa' }, piange: { prova: 'piange' }, spaventata: { prova: 'spaventata' }, stordita: { prova: 'stordita' },
    saluta: { stato: 'riposo', gesto: 'saluta', prova: 'felice', una: true }, felice: { prova: 'felice' }, affetto: { prova: 'affetto', tiene: 'cuore_mani' }, arrabbiata: { prova: 'arrabbiata', batte: [0.5] },
    assonnata: { prova: 'assonnata' }, sorpresa: { prova: 'sorpresa', una: true }, confusa: { prova: 'confusa', batte: [0.5] }, musica: { prova: 'musica' }, triste: { prova: 'triste', batte: [0.5] }, idea: { prova: 'idea', una: true, gesto: 'indice' }, vittoria: { prova: 'contenta', una: true, gesto: 'vittoria' }, esulta: { prova: 'felice', una: true, gesto: 'esulta' }, spiega: { stato: 'parla', una: true, gesto: 'spiega' }, balla: { prova: 'felice', una: true, gesto: 'balla' }, cammina: { una: true, gesto: 'cammina' }, inchino: { una: true, gesto: 'inchino' }, conserte: { prova: 'arrabbiata', una: true, gesto: 'conserte' }, salta: { prova: 'felice', una: true, gesto: 'salta' }, giro: { prova: 'felice', una: true, gesto: 'giro' },
    imbarazzata: { prova: 'imbarazzata', batte: [0.5], tiene: 'guance' }, curiosa: { prova: 'curiosa', batte: [0.6] }, occhiolino: { prova: 'contenta', una: true, gesto: 'occhiolino' }, guarda: { una: true, gesti: [['destra', 0], ['sinistra', 0.5]] },
  };
  let posaFatta = '';
  function fotogramma(quale, f, durata = 3, inquadratura = null) {   // «_s»: girata dall'altra parte, con i segni che si leggono
    const nome = quale.replace(/_s$/, ''), p = POSE[nome] || POSE.riposo, passo = 1 / 60, SUONI = ['a', 'chiusa', 'e', 'a', 'o', 'a', 'chiusa', 'u', 'e', 'a', 'a', 'chiusa'];
    if (inquadratura) { vistaOra.splice(0, 5, ...inquadratura.vista); lineaFissa = inquadratura.linea; centroX = inquadratura.centro || 0; }
    const vaiA = (fino) => {
      let m; do {
        const dt = Math.min(passo, Math.max(1e-4, fino - T)), q = ((T % durata) + durata) % durata / durata;
        for (const b of p.batte || []) if (Math.abs(q - b) < dt / durata) battito = T;
        const L = p.stato === 'parla' ? 0.35 + 0.25 * Math.sin(q * Math.PI * 2 * Math.round(durata * 3)) : 0;
        if (p.stato === 'parla') { suono = SUONI[Math.floor(q * SUONI.length * Math.max(1, Math.round(durata * 7 / SUONI.length))) % SUONI.length]; prossimoSuono = 1e9; }
        sentitoFino = 1e9; m = muovi(dt, p.stato || 'riposo', L, null); Object.assign(vistaOra, inquadratura?.vista || {});
      } while (T < fino - 1e-6);
      return m;
    };
    specchio = quale === nome ? 1 : -1;
    if (posaFatta !== quale || f === 0) {   // si riparte: due giri a vuoto, così capelli e testa sono già in movimento
      posaFatta = quale; giroSprite = durata; T = 0; gesti = []; mano = null; dopo = ''; segniVivi = []; battito = occhiolino = -1; prossimoSegno = 0; occhiMix = boccaMix = 1; for (const n in compare) compare[n] = 0; for (const t of Object.values(volti)) for (const n in t) t[n] = 0; ciglioVivo.fill(0); sentito = 'neutra'; vis = comparsa = 1; livello = 0; sopra.fill(0); apertura = 0;
      Object.assign(posto, { davanti: true, aria: 0 }); mossa.v = ['riposo', 'pensa', 'assonnata', 'triste', 'confusa', 'curiosa'].includes(nome) ? 0 : 1;
      for (const x of [dondola, scalcia, ...Object.values(testa), ...Object.values(busto), ...aria, ...Object.values(braccia).flatMap((b) => [b.spalla, b.gomito, b.polso]), bacino.x, bacino.gira, bacino.peso]) x.v = x.d = 0;
      piedi.s.fill(0); piedi.d.fill(0); giroPrima = bacino.verso = 0; bacino.prossimo = 1e9;
      for (const c of [...ciocche, ...vesti]) { c.a = c.va = c.b = c.vb = 0; c.px = null; }
      Object.assign(guarda, { x: 0, y: 0, vx: 0, vy: 0, testaX: 0, testaY: 0, prossimo: 1e9 }); prossimoBattito = 1e9;
      if (!p.una) { if (p.prova) sentimento(p.prova, 1e9); if (p.tiene && retePose && !seduta) mano = { nome: '', cosa: p.tiene, posa: MANI[p.tiene][3], da: -9, durata: 1e9, lati: 'ds' }; vaiA(durata * 2); sentitoDa = Math.min(sentitoDa, T - 9); } else { vaiA(durata); if (p.prova) sentimento(p.prova, 1e9); if (p.gesto) { gesto(p.gesto); if (mano) mano.durata = durata * 0.92; }
        for (const [g, q] of p.gesti || []) gesti.push({ nome: g, da: T + q * durata, durata: durata * 0.5 }); }
      fotogramma.da = T;
    }
    const m = f > 0 ? vaiA(fotogramma.da + f * durata) : vaiA(T + 1e-4);
    if (p.una) { sentitoFino = fotogramma.da + durata; if (f > 0.86) sentito = 'neutra'; }
    disegna(m); gl.finish();
    return { linea: Math.round(lineaFissa ?? tela.height), larghezza: tela.width, altezza: tela.height };
  }

  return {
    carica, gesto, sentimento: sente, fotogramma, avanza, 
    /** Seduta su un bordo, con le gambe accavallate davanti, oppure lì in piedi (come.piedi); «come» dice anche a che punto è il salto per arrivarci (posto).
     *  Falso finché il corpo non è caricato. */
    siediti(si, come = null) {
      if (!!si !== seduta) { seduta = !!si; voltata = false; girata = 0; gesti = []; if (mano) mano = null; }
      posto.piedi = false; if (come) Object.assign(posto, come); const serve = si || posto.piedi; if (serve) cercaIntera();
      return !serve || !!(reteIntera && trame.seduta);
    }, SED, scuoti, rivolgi, atterra, sentimenti: Object.keys(SENTIMENTI),
    saluta() { gesto('saluta'); }, esplodi() { gesto('esplodi'); },
    presenta(si) { presentando = !!si; if (!presentando) return; gesto('sinistra'); if (retePose && !mano && gesto('presenta')) mano.lati = 's'; },
    distruggi() { fermo = true; pronto = false; gl.getExtension('WEBGL_lose_context')?.loseContext(); },
    get umanoide() { return true; }, get viva() { return true; }, get stato() { return { sentito, occhiAdesso, boccaAdesso, pronto, pose: !!retePose, visi: !!visi, volto: voltoDi(sentito)?.volto || '', inquadra, casa, quanto, T, piu, mano: mano?.cosa, vertici: rete?.vertici }; }, VICINO_AL_VISO, CONSERTE, SCIOLTE, braccia,
  };
}
