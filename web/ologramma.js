// Ologramma e laboratorio: un progetto 3D (STL, GLB, OBJ) diventa un ologramma sopra la fotocamera, sul PC o
// nell'app del telefono (anche da sola, senza PC: la pagina e le librerie sono dentro l'app). Come nei laboratori dei
// film: la figura di particelle o di linee luminose su una piattaforma o su un tavolo che brilla, girata e spostata
// con le mani; i pezzi del modello appesi su una parete, da sfogliare e da prendere con le dita; il pezzo indossato
// sul braccio o sulla mano; una mano robotica che copia la tua, dito per dito; lo sciame di particelle che segue il
// dito; il modello appoggiato su un tavolo vero (realtà aumentata, dove il browser la sa fare).
// Tutto succede nella pagina: le immagini della fotocamera non vanno da nessuna parte.
import * as THREE from 'three';
import { STLLoader } from 'three/addons/loaders/STLLoader.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { OBJLoader } from 'three/addons/loaders/OBJLoader.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { saldaVertici, spigoliVivi, leggiLeggero, normaliMorbide } from './maglia.js';
import { lisciatoreMani, previsore, ritmo, scia, VIDEO_MANI, VIDEO_TELEFONO } from './mani_lisce.js';
import { lettoreGesti } from './gesti_mani.js';
import { capisciMani, giroDelPolso, scriviParole } from './intenzioni_mani.js';
import { leggendaMani } from './leggenda_mani.js';
import { studiaSmontaggio, versoAParole } from './smontaggio.js';
import { leggiParti, scriviParti, separaParti, trovaParti } from './parti.js';
import { discorsoPezzo, etichettePezzi, inVolume, nomeBase, nomeVago, righePezzo, sicuro, volumeVero } from './componenti.js';
import { capisci as capisciFrase, prepara as preparaFrasi } from './voce_mani.js';
import { bancoPesi } from './peso.js';
import { lungo, misuraDetta, quale, righello } from './righello.js';
import { leggi3mf } from './tremf.js';
import { visore } from './visore.js';

const $ = (s) => document.querySelector(s);
const TELEFONO = matchMedia('(pointer: coarse)').matches;
const PARAMETRI = new URLSearchParams(location.search);
const NEL_PC = PARAMETRI.has('pc');
const PUNTI = TELEFONO ? 24000 : 48000;
const PUNTI_BORDI = TELEFONO ? 14000 : 26000;  // nello stile a linee: le particelle che fanno brillare gli spigoli
const MAX_TRIANGOLI_SPIGOLI = 300000;          // oltre, cercare gli spigoli costa troppo: restano le particelle
const MAX_PEZZI = 16;                          // sulla parete: i pezzi più grandi, gli altri insieme in «Altri pezzi»
const ALTEZZA = 1.6;  // il modello si porta sempre a questa altezza (metri «finti» della scena)
const NOME_BRACCIO = 'Braccio robotico';
const OSSA = [[0, 1], [1, 2], [2, 3], [3, 4], [0, 5], [5, 6], [6, 7], [7, 8], [5, 9], [9, 10], [10, 11], [11, 12],
  [9, 13], [13, 14], [14, 15], [15, 16], [13, 17], [0, 17], [17, 18], [18, 19], [19, 20]];
const tra = (v, a, b) => Math.min(b, Math.max(a, v));
const leggiL = (k) => { try { return localStorage.getItem(k); } catch { return null; } };
const salvaL = (k, v) => { try { localStorage.setItem(k, v); } catch { /* memoria del browser piena o vietata */ } };

// Gli stili: la scansione (superfici piene di righe di luce, come gli schermi trasparenti), l'ologramma di particelle,
// il laboratorio verde a linee sul tavolo luminoso, il progetto azzurro
const STILI = {
  scansione: { nome: '🔷 Scansione', titolo: 'SCANSIONE', a: '#0ea5e9', b: '#a5f3fc',
               anelli: ['#7dd3fc', '#0284c7', '#bae6fd', '#38bdf8'], cono: '#4cc3ff', linee: false, tavolo: false, righe: true },
  // la scansione con i colori veri del modello (quelli dell'immagine da cui è nato, o dei suoi pezzi), fatti di luce
  colori: { nome: '🎨 Colori veri', titolo: 'A COLORI', a: '#0ea5e9', b: '#a5f3fc',
            anelli: ['#7dd3fc', '#0284c7', '#bae6fd', '#38bdf8'], cono: '#4cc3ff', linee: false, tavolo: false, righe: true, dipinta: true },
  olografico: { nome: '✦ Olografico', titolo: 'OLOGRAMMA', a: '#22d3ee', b: '#e879f9',
                anelli: ['#67e8f9', '#a855f7', '#f0abfc', '#22d3ee'], cono: '#66d9ff', linee: false, tavolo: false },
  laboratorio: { nome: '🟩 Laboratorio', titolo: 'LABORATORIO', a: '#22c55e', b: '#d9f99d',
                 anelli: ['#86efac', '#16a34a', '#d9f99d', '#4ade80'], cono: '#59ff80', linee: true, tavolo: true },
  progetto: { nome: '🟦 Progetto', titolo: 'PROGETTO', a: '#0ea5e9', b: '#e0f2fe',
              anelli: ['#7dd3fc', '#0284c7', '#e0f2fe', '#38bdf8'], cono: '#59b3ff', linee: true, tavolo: true },
};
const ORDINE_STILI = Object.keys(STILI);

// --- Lo stato della pagina --------------------------------------------------------------------------------------------
// lo stile a righe di luce si vede una prima volta anche da chi ne aveva già scelto un altro (poi resta quello scelto)
if (!leggiL('ologramma_stile_righe')) { salvaL('ologramma_stile_righe', '1'); salvaL('ologramma_stile', 'scansione'); }
let stile = STILI[PARAMETRI.get('stile')] ? PARAMETRI.get('stile') : (STILI[leggiL('ologramma_stile')] ? leggiL('ologramma_stile') : 'scansione');
let modello = null;        // { nome, geometria (già portata all'altezza giusta), pezzi: [{ nome, geometria, mini }] }
let vista = 'intero';      // 'intero' (il modello), 'parete' (i pezzi appesi), 'pezzo' (un pezzo solo, in mano)
let indossa = '';          // '' | 'braccio' | 'mano': il modello segue il tuo braccio (o la mano) nella fotocamera
let robot = false;         // la mano robotica che copia la tua
let giro = true;
let celle = [], pagina = 0, presa = -1, evidenziata = -1, ultimoScorri = 0, storiaPalmo = [];
let pezzoVisto = -1;       // nella vista «pezzo»: quale pezzo del modello si sta guardando
let riconoscimento = 0;    // il numero del modello aperto: una risposta arrivata tardi non tocca il modello dopo
let robotVisto = 0;
let finestra = false;      // 🪟 la vetrina: lo schermo come il vetro di una teca, la vista segue la testa (vedi impostaFinestra)
const disegno = { sup: null, linee: null, bordi: null, pelle: null, ombra: null, riflesso: null };  // particelle, spigoli, particelle sugli spigoli, la «pelle» (con la sua profondità e il riflesso)
const posaIndossa = { pronta: false, x: 0, y: 0, ang: 0, s: 1 };
// stato attuale e obiettivo (lo stato si avvicina piano all'obiettivo: niente scatti). zoom, px, py: la telecamera che si
// avvicina e si sposta (l'ingrandimento vero: i dettagli si vedono, la figura non esce dallo schermo); esploso: i pezzi
// del banco di montaggio che si allontanano tra loro; rz e sospeso: tenuto in mano si inclina in ogni verso, attorno al suo
// centro (posato sulla base gira attorno al suo piede)
const stato = { rx: 0, ry: 0, rz: 0, sospeso: 0, x: 0, y: 0, esplosione: 0, sciame: 0, zoom: 1, px: 0, py: 0, esploso: 0 };
const obiettivo = { rx: 0.12, ry: 0, rz: 0, sospeso: 0, x: 0, y: 0, esplosione: 0, sciame: 0, zoom: 1, px: 0, py: 0, esploso: 0 };
const ZOOM_MIN = 0.6, ZOOM_MAX = 10;
const SU = new THREE.Vector3(0, 1, 0);
const ASSETTO = new THREE.Euler(0, 0, 0, 'ZXY'), CENTRO_FIGURA = new THREE.Vector3(0, ALTEZZA / 2, 0), PIENO = Math.PI * 2;
function posaFigura(s, q = new THREE.Quaternion(), p = new THREE.Vector3()) {  // il verso e il posto della figura
  q.setFromEuler(ASSETTO.set(s.rx, s.ry, s.rz, 'ZXY'));
  p.copy(CENTRO_FIGURA).applyQuaternion(q).negate().add(CENTRO_FIGURA).multiplyScalar(s.sospeso);
  return { q, p };
}
function drizza(rx, ry = obiettivo.ry) { if (renderer.xr.isPresenting) rx = 0;  // nella stanza vera il banco sta in piano
  Object.assign(obiettivo, { rx, ry, rz: Math.round(obiettivo.rz / PIENO) * PIENO, sospeso: 0 }); }
// gli angoli di un verso, scelti vicini a quelli di prima: così passando sottosopra non fa capriole
function scriviAssetto(q, s, prima) {
  const e = new THREE.Euler().setFromQuaternion(q, 'ZXY'), vicino = (a, b) => a + Math.round((b - a) / PIENO) * PIENO;
  const uno = [vicino(e.x, prima.rx), vicino(e.y, prima.ry), vicino(e.z, prima.rz)], due = [vicino(Math.PI - e.x, prima.rx), vicino(e.y + Math.PI, prima.ry), vicino(e.z + Math.PI, prima.rz)];
  const lontano = (v) => Math.abs(v[0] - prima.rx) + Math.abs(v[1] - prima.ry) + Math.abs(v[2] - prima.rz);
  [s.rx, s.ry, s.rz] = lontano(uno) <= lontano(due) ? uno : due;
}
function ruotaMondo(dq) {  // lo gira nello spazio così com'è, in qualunque verso: segue subito, senza ripassare dagli angoli
  const qO = posaFigura(obiettivo).q.premultiply(dq), qS = posaFigura(stato).q.premultiply(dq).slerp(qO, 0.35);
  scriviAssetto(qO, obiettivo, { ...obiettivo }); scriviAssetto(qS, stato, obiettivo);
}
// un giro dato con la mano o col mouse: dritto gira come su un piatto, se è stato inclinato gira come una palla
function giraDi(ax, ay) {
  const o = obiettivo;
  if (Math.abs(Math.sin(o.rz)) < 0.3 && Math.cos(o.rz) > 0 && Math.abs(o.rx) < 1.3) { o.ry += ax; o.rx = tra(o.rx + ay, Math.min(-1.2, o.rx), Math.max(1.2, o.rx)); return; }
  const c = camera.quaternion, asse = (x, y) => new THREE.Vector3(x, y, 0).applyQuaternion(c);
  ruotaMondo(new THREE.Quaternion().setFromAxisAngle(asse(0, 1), ax).multiply(new THREE.Quaternion().setFromAxisAngle(asse(1, 0), ay)));
}
let maneggiato = -1e9;  // l'ultima volta che una mano (o il mouse) l'ha mosso: mentre lo si muove segue subito, senza ritardo
const maneggia = () => { maneggiato = performance.now(); };
const metriPerPixel = (p) => 2 * camera.position.distanceTo(p) * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) / Math.max(innerHeight, 1);

// --- La scena ------------------------------------------------------------------------------------------------------
const tela = $('#scena');
const renderer = new THREE.WebGLRenderer({ canvas: tela, alpha: true, antialias: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
const DPR_MANI = Math.min(devicePixelRatio, TELEFONO ? 1.5 : 2);  // la tela delle mani: linee e dita, più di così non si vede
renderer.xr.enabled = true;
const scena = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(42, 1, 0.01, 100);
camera.position.set(0, 1.05, 4.2);
camera.lookAt(0, 0.8, 0);
const mondo = new THREE.Group();       // tutto l'ologramma (piattaforma compresa): si sposta, si indossa, si appoggia
const figura = new THREE.Group();      // il modello: gira e si ingrandisce
const parete = new THREE.Group();      // i pezzi appesi
const manoRobot = new THREE.Group();   // la mano robotica
const quote = new THREE.Group();       // il riquadro con le misure vere del pezzo guardato (come in un disegno tecnico)
mondo.add(figura, parete);
figura.add(manoRobot, quote);
quote.visible = false;
parete.visible = false; manoRobot.visible = false;
scena.add(mondo);

let misura = '';
function ridimensiona() {
  const w = innerWidth, h = innerHeight;
  // aperta nascosta (pannello di Morgana ancora chiuso) la pagina misura 0: niente conti, si riprova appena si vede
  if (!w || !h || misura === `${w}x${h}`) return;
  misura = `${w}x${h}`;
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  inquadra();
  const m = $('#mani'); m.width = Math.round(w * DPR_MANI); m.height = Math.round(h * DPR_MANI);
  if (vista === 'parete' && modello) costruisciParete();  // girato il telefono: righe e colonne nuove
}
// l'inquadratura di base (zoom 1): da lì la telecamera si avvicina verso un punto e si sposta di lato o in alto
const base = { pos: new THREE.Vector3(0, 1.05, 4.2), mira: new THREE.Vector3(0, 0.8, 0) };
const assi = { destra: new THREE.Vector3(1, 0, 0), su: new THREE.Vector3(0, 1, 0), avanti: new THREE.Vector3(0, 0, -1) };
function inquadra() {
  // schermo stretto (telefono in verticale): ci si allontana, così la figura e la piattaforma stanno dentro;
  // con il tavolo luminoso lo sguardo viene un po' dall'alto, così il tavolo si vede
  const distanza = 4.2 * Math.max(1, 0.8 / camera.aspect);
  base.pos.set(0, STILI[stile].tavolo ? 1.05 + distanza * 0.16 : 1.05, distanza);
  assi.avanti.subVectors(base.mira, base.pos).normalize();
  assi.destra.crossVectors(assi.avanti, SU).normalize();
  assi.su.crossVectors(assi.destra, assi.avanti).normalize();
  camera.updateProjectionMatrix();
  posizionaCamera();
}
const miraDi = (px, py, v = new THREE.Vector3()) => v.copy(base.mira).addScaledVector(assi.destra, px).addScaledVector(assi.su, py);
function posizionaCamera() {
  if (renderer.xr.isPresenting) return;
  const mira = miraDi(stato.px, stato.py);
  camera.position.copy(base.pos).sub(base.mira).divideScalar(Math.max(stato.zoom, 0.1)).add(mira);
  camera.lookAt(mira);
  if (finestra) proiezioneFinestra(mira);  // 🪟 la vetrina: l'occhio segue la testa vera
  camera.updateMatrixWorld();
}
addEventListener('resize', ridimensiona); ridimensiona();

// --- I materiali ------------------------------------------------------------------------------------------------------
// le particelle: posizione vera, direzione «di fuga» per l'esplosione, un seme per lo sfarfallio e lo sciame.
// In tutti i materiali: «quota» = a che altezza del modello sta il pezzo (per i colori dal basso all'alto anche nei pezzi
// staccati), «scelta» = 1 il pezzo scelto (più chiaro e caldo), -1 gli altri mentre uno è scelto (più tenui)
const MAX_PUNTO = Math.min(devicePixelRatio, 2) * 5.5;  // da vicino le particelle restano puntini, non macchie
const SCELTA_GLSL = `
        float su = max(scelta, 0.0), giu = max(-scelta, 0.0);
        col = mix(col, vec3(1.0, 0.93, 0.62), su * 0.5);
        float forza = 1.0 + su * 0.7 - giu * 0.6;`;
function nuovoMaterialePunti(dimensione) {
  return new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    uniforms: {
      tempo: { value: 0 }, esplosione: { value: 0 }, sciame: { value: 0 }, centroSciame: { value: new THREE.Vector3(0, 0.8, 0) },
      colA: { value: new THREE.Color('#22d3ee') }, colB: { value: new THREE.Color('#e879f9') },
      dimensione: { value: dimensione }, scala: { value: 1 }, quota: { value: 0 }, scelta: { value: 0 }, riduci: { value: 1 },
    },
    vertexShader: `
      attribute vec3 fuga; attribute float seme;
      uniform float tempo, esplosione, sciame, dimensione, scala, quota, riduci; uniform vec3 centroSciame;
      varying float vAlto; varying float vLuce;
      void main() {
        vec3 p = position;
        float e = smoothstep(0.0, 1.0, clamp(esplosione * 1.25 - seme * 0.25, 0.0, 1.0));
        p = mix(p, position + fuga * (0.6 + seme * 2.4) + vec3(0.0, sin(tempo + seme * 20.0) * 0.08, 0.0), e);
        // sciame: ogni particella gira attorno al dito su un guscio, a velocità diverse
        float a = seme * 6.2831 * 7.0 + tempo * (0.8 + seme * 1.6);
        float b = acos(1.0 - 2.0 * fract(seme * 13.37));
        float r = 0.28 + 0.12 * sin(tempo * 2.0 + seme * 40.0);
        vec3 guscio = centroSciame + r / max(scala, 0.2) * vec3(sin(b) * cos(a), cos(b), sin(b) * sin(a));
        p = mix(p, guscio, smoothstep(0.0, 1.0, clamp(sciame * 1.3 - seme * 0.3, 0.0, 1.0)));
        vec4 mv = modelViewMatrix * vec4(p, 1.0);
        gl_Position = projectionMatrix * mv;
        float sfarfallio = 0.75 + 0.25 * sin(tempo * 6.0 + seme * 90.0);
        gl_PointSize = min(dimensione * sfarfallio * (2.2 / -mv.z) * 3.0, ${MAX_PUNTO.toFixed(1)}) * riduci;  // riduci: il disegno piccolo del bagliore
        vAlto = clamp((position.y + quota) / ${ALTEZZA.toFixed(2)}, 0.0, 1.0);
        // la riga di scansione che sale lungo la figura
        vLuce = 1.0 - smoothstep(0.0, 0.035, abs(vAlto - fract(tempo * 0.22)));
      }`,
    fragmentShader: `
      uniform vec3 colA, colB; uniform float scelta; varying float vAlto; varying float vLuce;
      void main() {
        vec2 c = gl_PointCoord - 0.5; float d = length(c);
        if (d > 0.5) discard;
        float morbido = smoothstep(0.5, 0.0, d);
        vec3 col = mix(colA, colB, vAlto) + vec3(0.9) * vLuce;${SCELTA_GLSL}
        gl_FragColor = vec4(col, morbido * (0.55 + vLuce * 0.8) * forza);
      }`,
  });
}
// gli spigoli: linee sottili con la stessa riga di scansione, e l'energia che ci scorre dentro: brevi scie di luce
// che corrono lungo gli spigoli dal basso in alto, ognuna con il suo ritmo (come la corrente nei circuiti dei film)
function nuovoMaterialeLinee() {
  return new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    uniforms: { tempo: { value: 0 }, colA: { value: new THREE.Color() }, colB: { value: new THREE.Color() }, opacita: { value: 1 },
                quota: { value: 0 }, scelta: { value: 0 } },
    vertexShader: `
      uniform float tempo, quota; varying float vAlto; varying float vLuce; varying float vFlusso;
      void main() {
        vAlto = clamp((position.y + quota) / ${ALTEZZA.toFixed(2)}, 0.0, 1.0);
        vLuce = 1.0 - smoothstep(0.0, 0.05, abs(vAlto - fract(tempo * 0.22)));
        vFlusso = (position.y + quota) * 7.0 + (position.x * 2.3 - position.z * 1.7) - tempo * 1.6;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }`,
    fragmentShader: `
      uniform vec3 colA, colB; uniform float opacita, scelta; varying float vAlto; varying float vLuce; varying float vFlusso;
      void main() {
        float scia = pow(max(0.0, sin(vFlusso)), 28.0) * (0.55 + 0.45 * sin(vFlusso * 0.173 + 1.7));
        vec3 col = mix(colA, colB, vAlto * 0.5) + vec3(0.7) * vLuce + vec3(0.85) * scia;${SCELTA_GLSL}
        gl_FragColor = vec4(col, min(1.0, opacita * (0.75 + vLuce * 0.25 + scia * 0.6) * forza));
      }`,
  });
}
// la «pelle»: la superficie vera del modello, un velo luminoso più chiaro sui bordi (come il vetro). Da lontano quasi
// non si vede (restano particelle e linee); avvicinandosi si fa più presente, così i dettagli della forma si leggono.
// Nello stile a righe («righe» = 1) la pelle è la figura: fitte righe orizzontali di luce, i bordi più accesi, un
// leggero tremolio, e quando il modello arriva si costruisce dal basso verso l'alto («comparsa», con la riga accesa
// sul fronte). Le righe stanno ferme sul modello (seguono la sua altezza), non sullo schermo. Ogni tanto il segnale
// «salta»: una fascia sottile si accende e le sue righe scivolano per un attimo.
// La forma si legge dalla luce: una lampada in alto a sinistra di chi guarda schiarisce le parti rivolte verso di lei, gli
// incavi restano scuri e i rilievi piccoli (una bocca, una piega, una cucitura) si accendono sul filo. Sulle facce
// piatte verso l'alto le righe orizzontali non passano (sarebbe tutta una riga sola): lì vanno di traverso.
// «dipinta» = 1: ogni punto ha il suo colore vero (quello dell'immagine da cui è nato), fatto di luce.
// «riflesso» = 1: la stessa pelle capovolta sotto il pavimento (vedi materialeRiflesso), tenue e che svanisce scendendo;
// «specchio» = come è girata la figura, per sapere quanto ogni punto sta sopra il pavimento
const RIGHE = 60.0;  // righe per unità di altezza: circa 95 su tutta la figura
function nuovoMaterialePelle() {
  return new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
    extensions: { derivatives: true },
    uniforms: { tempo: { value: 0 }, colA: { value: new THREE.Color() }, colB: { value: new THREE.Color() }, opacita: { value: 0.08 },
                quota: { value: 0 }, scelta: { value: 0 }, righe: { value: 0 }, comparsa: { value: 1.15 },
                riflesso: { value: 0 }, specchio: { value: new THREE.Matrix4() }, dipinta: { value: 0 },
                centro: { value: new THREE.Vector3(0, ALTEZZA / 2, 0) }, ampiezza: { value: ALTEZZA * 0.6 } },
    vertexShader: `
      attribute vec3 tinta;
      uniform float tempo, quota, ampiezza; uniform mat4 specchio; uniform vec3 centro;
      varying float vAlto; varying float vLuce; varying vec3 vN; varying vec3 vOcchio; varying float vY; varying float vSotto; varying float vRaggio;
      varying float vVicino; varying float vPiano; varying float vTraverso; varying vec3 vTinta;
      void main() {
        vY = position.y + quota;
        vAlto = clamp(vY / ${ALTEZZA.toFixed(2)}, 0.0, 1.0);
        vLuce = 1.0 - smoothstep(0.0, 0.04, abs(vAlto - fract(tempo * 0.22)));
        vec4 q = specchio * vec4(position, 1.0);
        vSotto = q.y; vRaggio = length(q.xz);
        vec4 mv = modelViewMatrix * vec4(position, 1.0);
        // la profondità: le parti più vicine all'occhio un po' più accese, quelle in fondo più tenui
        vVicino = clamp(((modelViewMatrix * vec4(centro, 1.0)).z - mv.z) / -ampiezza, -1.0, 1.0);
        vN = normalMatrix * normal; vOcchio = -mv.xyz; vTinta = tinta;
        vPiano = abs(normal.y); vTraverso = position.x * 0.5 + position.z * 0.866;
        gl_Position = projectionMatrix * mv;
      }`,
    fragmentShader: `
      uniform vec3 colA, colB; uniform float opacita, scelta, tempo, righe, comparsa, riflesso, dipinta;
      varying float vAlto; varying float vLuce; varying vec3 vN; varying vec3 vOcchio; varying float vY; varying float vSotto; varying float vRaggio;
      varying float vVicino; varying float vPiano; varying float vTraverso; varying vec3 vTinta;
      void main() {
        float altoVero = vY / ${ALTEZZA.toFixed(2)};
        if (righe > 0.5 && altoVero > comparsa) discard;
        if (riflesso > 0.5 && vSotto < 0.0) discard;
        vec3 n = normalize(vN), occhio = normalize(vOcchio);
        float verso = dot(n, occhio);
        if (verso < 0.0) { n = -n; verso = -verso; }
        float vBordo = (1.0 - verso) * (1.0 - verso);
        // il rilievo: la lampada, la luce che rimbalza dal pavimento, e il filo acceso dove la superficie piega in fretta
        float lampada = max(0.0, dot(n, normalize(vec3(-0.45, 0.7, 0.62)))), rimbalzo = max(0.0, -n.y) * 0.25;
        float forma = 0.16 + lampada * lampada * 0.5 + lampada * 0.52 + rimbalzo;
        vec3 piega = fwidth(n);
        float filo = smoothstep(0.22, 0.9, piega.x + piega.y + piega.z) * (1.0 - smoothstep(0.55, 0.95, 1.0 - verso));
        vec3 col = mix(mix(colA, colB, vAlto), vTinta, dipinta);${SCELTA_GLSL}
        // a righe il pezzo scelto resta di luce (appena più caldo), non diventa bianco
        forza = mix(forza, 1.0 + su * 0.2 - giu * 0.4, righe);
        col = mix(col, mix(mix(mix(colA, colB, vAlto), vTinta, dipinta), vec3(1.0, 0.93, 0.62), su * 0.16), righe);
        float velo = opacita * (0.35 + vBordo * 1.4 + vLuce * 0.7);
        // il segnale che salta: sei volte al secondo si tira a sorte, circa una volta ogni due secondi e mezzo tocca
        float scatto = floor(tempo * 6.0);
        float caso = fract(sin(scatto * 12.9898) * 43758.5453), banda = fract(sin(scatto * 78.233) * 4375.8547);
        float disturbo = righe * step(0.93, caso) * (1.0 - smoothstep(0.0, 0.03, abs(vAlto - banda)));
        // le righe: nette da vicino, da lontano (più fitte dei pixel) diventano un velo uniforme, senza tremolii
        float r = vY * ${RIGHE.toFixed(1)} + disturbo * 0.5, aa = fwidth(r), d = abs(fract(r) - 0.5);
        float riga = 1.0 - smoothstep(0.22 - aa, 0.22 + aa, d);
        riga = mix(riga, 0.44, smoothstep(0.2, 0.5, aa));
        float r2 = vTraverso * ${RIGHE.toFixed(1)}, a2 = fwidth(r2), d2 = abs(fract(r2) - 0.5);
        float riga2 = mix(1.0 - smoothstep(0.22 - a2, 0.22 + a2, d2), 0.44, smoothstep(0.2, 0.5, a2));
        riga = mix(riga, riga2, smoothstep(0.90, 0.985, vPiano));
        float fronte = righe * (1.0 - smoothstep(0.0, 0.025, comparsa - altoVero));
        float tremolio = 0.92 + 0.08 * sin(tempo * 31.0 + vY * 2.0);
        float corpo = mix((0.07 + riga * 0.62) * forma, (0.34 + riga * 0.5) * (0.35 + forma * 0.75), dipinta);
        float scansione = opacita * (corpo + vBordo * mix(0.95, 0.5, dipinta) + filo * mix(0.5, 0.22, dipinta) + vLuce * 0.6 + disturbo * 0.5) * tremolio
                          * (1.0 + vVicino * 0.3);
        // il bordo resta della luce dell'ologramma anche quando la figura ha i suoi colori
        col = mix(col, mix(colA, colB, 0.65), dipinta * smoothstep(0.35, 0.9, vBordo) * 0.75 * righe);
        col += vec3(0.32) * lampada * lampada * lampada * righe * (1.0 - dipinta) + vec3(0.55) * vLuce * righe + vec3(0.9) * fronte + vec3(0.35) * disturbo;
        float a = min(1.0, (mix(velo, scansione, righe) + fronte) * forza);
        a *= mix(1.0, exp(-vSotto * 2.2) * (1.0 - smoothstep(0.7, 1.25, vRaggio)) * 0.32, riflesso);
        gl_FragColor = vec4(col, a);
      }`,
  });
}
// nello stile a righe la figura è «piena»: prima si scrive solo la sua profondità, così si vede la superficie davanti
// (non quella dietro, né le particelle e gli anelli nascosti dalla figura), come un oggetto vero fatto di luce
const materialeProfondita = new THREE.MeshBasicMaterial({ colorWrite: false, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 2 });
function ombraDi(gp) { const o = new THREE.Mesh(gp, materialeProfondita); o.renderOrder = -1; return o; }
const LIMITE_LISCIA = TELEFONO ? 200000 : 900000;  // triangoli: oltre, lisciare farebbe aspettare (e le facce sono già minuscole)
const LIMITE_PELLE = TELEFONO ? 350000 : 1500000;  // triangoli: oltre, la pelle peserebbe troppo (restano particelle e linee)
function geometriaPelle(geo) {  // le stesse posizioni (niente copie), con le normali per il velo
  if (triangoli(geo) > LIMITE_PELLE) return null;
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', geo.getAttribute('position'));
  if (triangoli(geo) <= LIMITE_LISCIA) g.setAttribute('normal', new THREE.BufferAttribute(normaliMorbide(geo.getAttribute('position').array), 3));
  else g.computeVertexNormals();
  const tinte = geo.userData.tinta;  // i colori veri, se il modello li ha (se no il disegno non li guarda)
  if (tinte?.length === geo.getAttribute('position').array.length) g.setAttribute('tinta', new THREE.BufferAttribute(tinte, 3, true));
  return g;
}
const materiale = nuovoMaterialePunti(TELEFONO ? 2.6 : 2.2);
const materialeCelle = nuovoMaterialePunti(TELEFONO ? 2.0 : 1.7);
const materialeLinee = nuovoMaterialeLinee();
const materialeLineeCelle = nuovoMaterialeLinee();
const materialePelle = nuovoMaterialePelle();
const COLORATI = [materiale, materialeCelle, materialeLinee, materialeLineeCelle, materialePelle];
// il riflesso sul pavimento lucido: gli stessi valori della pelle (tempo, colori, comparsa…), più i due suoi
const materialeRiflesso = nuovoMaterialePelle();
materialeRiflesso.uniforms = { ...materialePelle.uniforms, riflesso: { value: 1 }, specchio: { value: new THREE.Matrix4() } };
const LIMITE_RIFLESSO = TELEFONO ? 150000 : 800000;  // triangoli: oltre, il riflesso costerebbe troppo
const CAPOVOLGI = new THREE.Matrix4().makeScale(1, -1, 1);

function texturaGriglia(w, h, passo) {  // la griglia del tavolo luminoso (e della parete): bianca, il colore lo dà lo stile
  const t = document.createElement('canvas'); t.width = w; t.height = h;
  const c = t.getContext('2d'), g = c.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, Math.max(w, h) * 0.62);
  g.addColorStop(0, 'rgba(255,255,255,.26)'); g.addColorStop(1, 'rgba(255,255,255,.03)');
  c.fillStyle = g; c.fillRect(0, 0, w, h);
  c.strokeStyle = 'rgba(255,255,255,.2)'; c.lineWidth = 1.5; c.beginPath();
  for (let x = passo; x < w; x += passo) { c.moveTo(x, 0); c.lineTo(x, h); }
  for (let y = passo; y < h; y += passo) { c.moveTo(0, y); c.lineTo(w, y); }
  c.stroke();
  c.strokeStyle = 'rgba(255,255,255,.95)'; c.lineWidth = 5; c.shadowColor = '#fff'; c.shadowBlur = 14;
  c.strokeRect(9, 9, w - 18, h - 18);
  const tx = new THREE.CanvasTexture(t); tx.anisotropy = 4;
  return tx;
}
const GRIGLIA = texturaGriglia(512, 320, 32);
const materialeSfondo = new THREE.MeshBasicMaterial({ map: GRIGLIA, transparent: true, opacity: 0.3, blending: THREE.AdditiveBlending, depthWrite: false });

// --- La piattaforma: anelli che girano, un disco che brilla, un cono di luce che sale --------------------------------
const piattaforma = new THREE.Group();
const anelli = [];  // girano; il disco e il cono di luce no
const materialiAnelli = [];
let disco, cono, onda;
mondo.add(piattaforma);
(function costruisciPiattaforma() {
  const linea = (r, spessore, col, segmenti = 128, trattini = 0) => {
    const g = new THREE.RingGeometry(r - spessore, r, segmenti);
    const m = new THREE.MeshBasicMaterial({ color: col, transparent: true, opacity: 0.75, side: THREE.DoubleSide,
                                            blending: THREE.AdditiveBlending, depthWrite: false });
    materialiAnelli.push(m);
    const a = new THREE.Mesh(g, m); a.rotation.x = -Math.PI / 2;
    if (trattini) {  // anello a segmenti, come i mirini dell'HUD di Morgana
      // tutti i trattini in una forma sola: uno per uno erano cento oggetti da disegnare due volte a ogni fotogramma
      const archi = Array.from({ length: trattini }, (_, i) => new THREE.RingGeometry(r - spessore, r, 8, 1, (i / trattini) * Math.PI * 2, (Math.PI * 2 / trattini) * 0.6));
      const s = new THREE.Mesh(mergeGeometries(archi), m), gruppo = new THREE.Group();
      archi.forEach((x) => x.dispose()); g.dispose();
      s.rotation.x = -Math.PI / 2; gruppo.add(s);
      return gruppo;
    }
    return a;
  };
  const tacche = (r, n, col) => {  // la ghiera di tacche attorno, come quella di un mirino (una ogni dieci più lunga)
    const p = [];
    for (let i = 0; i < n; i++) {
      const a = (i / n) * Math.PI * 2, l = i % 10 ? 0.035 : 0.08, c = Math.cos(a), s = Math.sin(a);
      p.push(c * r, 0.002, s * r, c * (r + l), 0.002, s * (r + l));
    }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3));
    const m = new THREE.LineBasicMaterial({ color: col, transparent: true, opacity: 0.7, blending: THREE.AdditiveBlending, depthWrite: false });
    materialiAnelli.push(m);
    const gruppo = new THREE.Group(); gruppo.add(new THREE.LineSegments(g, m));
    return gruppo;
  };
  anelli.push(linea(0.95, 0.012, '#67e8f9'), linea(0.82, 0.03, '#a855f7', 128, 36), linea(0.62, 0.006, '#f0abfc'),
              linea(1.12, 0.008, '#22d3ee', 128, 60), tacche(1.2, 120, '#67e8f9'));
  piattaforma.add(...anelli);
  const t = document.createElement('canvas'); t.width = t.height = 256;
  const c = t.getContext('2d'), g = c.createRadialGradient(128, 128, 0, 128, 128, 128);
  g.addColorStop(0, 'rgba(240,171,252,.55)'); g.addColorStop(0.45, 'rgba(103,232,249,.22)'); g.addColorStop(1, 'rgba(0,0,0,0)');
  c.fillStyle = g; c.fillRect(0, 0, 256, 256);
  disco = new THREE.Mesh(new THREE.CircleGeometry(1.1, 64), new THREE.MeshBasicMaterial({
    map: new THREE.CanvasTexture(t), transparent: true, blending: THREE.AdditiveBlending, depthWrite: false }));
  disco.rotation.x = -Math.PI / 2; disco.position.y = 0.001; piattaforma.add(disco);
  // il cono di luce: raggi verticali che girano piano e respirano (davanti e dietro si incrociano, come un fascio vero
  // nella polvere) e un leggero tremolio che sale
  cono = new THREE.Mesh(new THREE.CylinderGeometry(0.55, 0.9, ALTEZZA * 1.15, 64, 1, true), new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
    uniforms: { col: { value: new THREE.Color('#66d9ff') }, tempo: { value: 0 } },
    vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
    fragmentShader: `uniform vec3 col; uniform float tempo; varying vec2 vUv;
      void main(){
        float a = vUv.x * 6.28318;
        float raggi = sin(a * 9.0 + tempo * 0.35) * sin(a * 23.0 - tempo * 0.6 + 1.3) * 0.5 + 0.5;
        raggi = mix(0.55, 1.5, smoothstep(0.15, 0.85, raggi));
        float sale = 0.85 + 0.15 * sin(vUv.y * 16.0 - tempo * 2.0);
        gl_FragColor = vec4(col, (1.0 - vUv.y) * 0.10 * raggi * sale);
      }` }));
  cono.position.y = ALTEZZA * 0.575; piattaforma.add(cono);
  // l'onda: a ogni passaggio della riga di scansione un anello di luce parte dalla base e si allarga sul pavimento
  onda = new THREE.Mesh(new THREE.CircleGeometry(1.35, 96), new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
    uniforms: { col: { value: new THREE.Color('#67e8f9') }, tempo: { value: 0 } },
    vertexShader: 'varying vec2 vP; void main(){ vP = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
    fragmentShader: `uniform vec3 col; uniform float tempo; varying vec2 vP;
      void main(){
        float d = length(vP), f = fract(tempo * 0.22) / 0.6;
        if (f > 1.0) discard;
        float r = mix(0.15, 1.35, sqrt(f)), x = (d - r) * 14.0, svanisce = (1.0 - f) * (1.0 - f);
        float scia = smoothstep(r - 0.3, r, d) * step(d, r) * 0.35;  // dietro il fronte resta una scia che si spegne
        gl_FragColor = vec4(col, (exp(-x * x) + scia) * svanisce * 0.85);
      }` }));
  onda.rotation.x = -Math.PI / 2; onda.position.y = 0.003; piattaforma.add(onda);
})();
// il pulviscolo nel cono di luce: puntini che salgono piano girando, si accendono e si spengono (come la polvere
// in un raggio di sole), più radi in alto dove il cono si stringe
const polvere = (() => {
  const n = TELEFONO ? 110 : 240, pos = new Float32Array(n * 3), seme = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const a = Math.random() * Math.PI * 2, r = Math.sqrt(Math.random()) * 0.78;
    pos.set([Math.cos(a) * r, Math.random(), Math.sin(a) * r], i * 3); seme[i] = Math.random();
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('seme', new THREE.BufferAttribute(seme, 1));
  const m = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    uniforms: { tempo: { value: 0 }, col: { value: new THREE.Color('#a5f3fc') }, riduci: { value: 1 } },
    vertexShader: `
      attribute float seme; uniform float tempo, riduci; varying float vA;
      void main() {
        float h = fract(position.y + tempo * (0.02 + seme * 0.04));
        float a = tempo * (0.1 + seme * 0.25) + seme * 30.0;
        vec3 p = vec3(position.x + sin(a) * 0.05, h * ${(ALTEZZA * 1.1).toFixed(2)}, position.z + cos(a) * 0.05);
        p.xz *= 1.0 - h * 0.38;
        vec4 mv = modelViewMatrix * vec4(p, 1.0);
        gl_Position = projectionMatrix * mv;
        gl_PointSize = min((1.0 + seme * 1.8) * (2.2 / -mv.z) * ${(2 * Math.min(devicePixelRatio, 2)).toFixed(2)}, 7.0) * riduci;
        vA = smoothstep(0.0, 0.1, h) * (1.0 - smoothstep(0.65, 1.0, h)) * (0.45 + 0.55 * sin(tempo * (1.2 + seme * 2.5) + seme * 50.0));
      }`,
    fragmentShader: `
      uniform vec3 col; varying float vA;
      void main() { float d = length(gl_PointCoord - 0.5); if (d > 0.5) discard; gl_FragColor = vec4(col, smoothstep(0.5, 0.0, d) * max(vA, 0.0) * 0.6); }`,
  });
  const p = new THREE.Points(g, m); p.frustumCulled = false; piattaforma.add(p);
  return m;
})();
// il tavolo luminoso del laboratorio: una lastra con la griglia, sotto la piattaforma
const tavolo = new THREE.Mesh(new THREE.PlaneGeometry(3.2, 2.0), new THREE.MeshBasicMaterial({
  map: GRIGLIA, transparent: true, opacity: 0.9, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide }));
tavolo.rotation.x = -Math.PI / 2; tavolo.position.y = -0.006;
mondo.add(tavolo);

// --- I modelli 3D ----------------------------------------------------------------------------------------------------
function soloPosizioni(geometria, matrice) {
  const g = geometria.index ? geometria.toNonIndexed() : geometria.clone();
  const pulita = new THREE.BufferGeometry();
  pulita.setAttribute('position', g.getAttribute('position').clone());
  if (matrice) pulita.applyMatrix4(matrice);
  g.dispose();
  return pulita;
}
const triangoli = (g) => g.getAttribute('position').count / 3;

// --- I colori veri ----------------------------------------------------------------------------------------------------
// Stanno in userData.tinta: rosso, verde, blu di ogni punto, nello stesso ordine delle posizioni (non un attributo della
// forma: così unire e tagliare i pezzi funziona come prima, e chi non li ha si vede con la luce dell'ologramma).
// Una luce non può fare il nero: le parti scure restano un'ombra azzurra, e i colori sono un po' più vivi
function accendiTinte(t) {
  for (let i = 0; i + 2 < t.length; i += 3) {
    const grigio = t[i] * 0.3 + t[i + 1] * 0.59 + t[i + 2] * 0.11, buio = Math.max(0, 1 - grigio / 84);
    t[i] = tra(grigio + (t[i] - grigio) * 1.22 + buio * 14, 0, 255);
    t[i + 1] = tra(grigio + (t[i + 1] - grigio) * 1.22 + buio * 48, 0, 255);
    t[i + 2] = tra(grigio + (t[i + 2] - grigio) * 1.22 + buio * 78, 0, 255);
  }
  return t;
}
async function tinteVere(url, punti) {  // «nome.colori.png» accanto allo STL (morgana/colori_3d.py): il primo pixel dice quanti punti sono
  if (!url.startsWith('/media/')) return null;
  try {
    const r = await fetch(url.replace(/\.stl(?=$|\?)/i, '.colori.png'));
    if (!r.ok) return null;
    const img = await createImageBitmap(await r.blob(), { premultiplyAlpha: 'none', colorSpaceConversion: 'none' });
    if (img.width * img.height < punti + 1) return null;
    const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
    const g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(img, 0, 0);
    const d = g.getImageData(0, 0, img.width, img.height).data;
    if ((d[0] << 16 | d[1] << 8 | d[2]) !== punti) return null;  // lo STL è cambiato: questi colori non sono più i suoi
    const t = new Uint8Array(punti * 3);
    for (let i = 0; i < punti; i++) { const k = (i + 1) * 4; t[i * 3] = d[k]; t[i * 3 + 1] = d[k + 1]; t[i * 3 + 2] = d[k + 2]; }
    return accendiTinte(t);
  } catch { return null; }
}
const tintaUnica = (punti, colore) => {  // un pezzo di un colore solo
  const c = new THREE.Color(colore).getHex(), t = new Uint8Array(punti * 3);
  for (let i = 0; i < t.length; i += 3) { t[i] = c >> 16; t[i + 1] = c >> 8 & 255; t[i + 2] = c & 255; }
  return accendiTinte(t);
};
function tinteInsieme(intero, pezzi) {  // il modello intero è fatto dei suoi pezzi uno dopo l'altro: anche i colori
  if (!pezzi.length || pezzi.some((p) => !p.geometria.userData.tinta)) return;
  const t = new Uint8Array(intero.getAttribute('position').array.length);
  let o = 0;
  for (const p of pezzi) { if (o + p.geometria.userData.tinta.length > t.length) return; t.set(p.geometria.userData.tinta, o); o += p.geometria.userData.tinta.length; }
  if (o === t.length) intero.userData.tinta = t;
}
// un pezzo appena tagliato: ogni punto riprende il colore che aveva lì il pezzo di prima (la faccia nuova del taglio
// quello dei punti più vicini)
function ridaiTinte(nuova, vecchia) {
  const tinte = vecchia.userData.tinta, da = vecchia.getAttribute('position').array, a = nuova.getAttribute('position').array;
  if (!tinte || tinte.length !== da.length) return;
  vecchia.computeBoundingBox();
  const b = vecchia.boundingBox, lato = Math.max(...b.getSize(new THREE.Vector3()).toArray(), 1e-6) / 72, L = 74, medie = new Map();
  const cella = (p, i) => (Math.floor((p[i] - b.min.x) / lato) * L + Math.floor((p[i + 1] - b.min.y) / lato)) * L + Math.floor((p[i + 2] - b.min.z) / lato);
  for (let i = 0; i < da.length; i += 3) {
    const k = cella(da, i); let m = medie.get(k);
    if (!m) medie.set(k, m = [0, 0, 0, 0]);
    m[0] += tinte[i]; m[1] += tinte[i + 1]; m[2] += tinte[i + 2]; m[3]++;
  }
  const { numero, quanti } = saldaVertici(da), esatti = new Map(), chiave = (p, i) => `${Math.round(p[i] * 1e4)},${Math.round(p[i + 1] * 1e4)},${Math.round(p[i + 2] * 1e4)}`;
  const visto = new Uint8Array(quanti);
  for (let i = 0; i < numero.length; i++) if (!visto[numero[i]]) { visto[numero[i]] = 1; esatti.set(chiave(da, i * 3), i * 3); }
  const t = new Uint8Array(a.length), ultimo = [120, 160, 190];
  for (let i = 0; i < a.length; i += 3) {
    const e = esatti.get(chiave(a, i));
    if (e !== undefined) { t[i] = tinte[e]; t[i + 1] = tinte[e + 1]; t[i + 2] = tinte[e + 2]; continue; }
    const k = cella(a, i); let r = 0, g = 0, z = 0, n = 0;
    for (let x = -1; x < 2; x++) for (let y = -1; y < 2; y++) for (let w = -1; w < 2; w++) { const m = medie.get(k + (x * L + y) * L + w); if (m) { r += m[0]; g += m[1]; z += m[2]; n += m[3]; } }
    if (n) { ultimo[0] = r / n; ultimo[1] = g / n; ultimo[2] = z / n; }
    t.set(ultimo, i);
  }
  nuova.userData.tinta = t;
}

function nomeDi(o, i) {  // il nome del pezzo nel file (se c'è), leggibile
  const n = String(o.name || o.parent?.name || '').replace(/[_.\-]+/g, ' ').replace(/\s+\d+$/, '').trim();
  return n ? n[0].toUpperCase() + n.slice(1, 28) : `Pezzo ${i + 1}`;
}

// un file con una forma sola (gli STL): i pezzi sono le parti che non si toccano tra loro
function dividiInPezzi(geo) {
  const n = triangoli(geo);
  if (n > 200000 || n < 4) return [{ nome: 'Pezzo unico', geometria: geo.clone() }];
  const { numero: idx, quanti } = saldaVertici(geo.getAttribute('position').array), padre = new Int32Array(quanti);
  for (let i = 0; i < padre.length; i++) padre[i] = i;
  const radice = (a) => { while (padre[a] !== a) { padre[a] = padre[padre[a]]; a = padre[a]; } return a; };
  for (let t = 0; t < idx.length; t += 3) {
    const a = radice(idx[t]);
    for (const v of [idx[t + 1], idx[t + 2]]) { const r = radice(v); if (r !== a) padre[r] = a; }
  }
  const gruppi = new Map();
  for (let t = 0; t < n; t++) {
    const r = radice(idx[t * 3]);
    let g = gruppi.get(r); if (!g) gruppi.set(r, g = []);
    g.push(t);
  }
  if (gruppi.size < 2) return [{ nome: 'Pezzo unico', geometria: geo.clone() }];
  const sorgente = geo.getAttribute('position').array, soglia = n * 0.005, minuterie = [], grandi = [], tinte = geo.userData.tinta;
  const fai = (tri) => {
    const a = new Float32Array(tri.length * 9);
    tri.forEach((t, k) => a.set(sorgente.subarray(t * 9, t * 9 + 9), k * 9));
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(a, 3));
    if (tinte?.length === sorgente.length) { const c = g.userData.tinta = new Uint8Array(a.length); tri.forEach((t, k) => c.set(tinte.subarray(t * 9, t * 9 + 9), k * 9)); }
    return g;
  };
  for (const tri of gruppi.values()) {
    if (tri.length < soglia) { for (const t of tri) minuterie.push(t); } else grandi.push(tri);
  }
  grandi.sort((a, b) => b.length - a.length);
  const pezzi = grandi.map((tri, i) => ({ nome: `Pezzo ${i + 1}`, geometria: fai(tri) }));
  if (minuterie.length) pezzi.push({ nome: 'Minuterie', geometria: fai(minuterie) });
  return pezzi;
}

function riordinaPezzi(pezzi) {
  pezzi.sort((a, b) => triangoli(b.geometria) - triangoli(a.geometria));
  if (pezzi.length > MAX_PEZZI) {
    const resto = pezzi.splice(MAX_PEZZI - 1);
    const altri = mergeGeometries(resto.map((p) => p.geometria)); tinteInsieme(altri, resto);
    pezzi.push({ nome: 'Altri pezzi', geometria: altri });
    resto.forEach((p) => p.geometria.dispose());
  }
  const visti = {};  // nomi uguali: un numero per distinguerli
  for (const p of pezzi) { visti[p.nome] = (visti[p.nome] || 0) + 1; if (visti[p.nome] > 1) p.nome += ` ${visti[p.nome]}`; }
  return pezzi;
}

// Quanti triangoli bastano qui: il telefono (e il PC che va a scatti) chiede al PC di Morgana una versione leggera del
// modello, con gli stessi pezzi: si apre in un attimo e si muove fluida. Chi è più forte ne chiede di più, e un PC con una
// buona scheda video legge sempre il modello intero (0)
function facceLeggere() {
  const lento = (Number(leggiL('ologramma_nitidezza')) || 0) >= 2, memoria = navigator.deviceMemory || 4;
  if (!TELEFONO) return lento ? 120000 : 0;
  return lento || memoria < 4 ? 35000 : memoria < 8 ? 60000 : 90000;
}
async function leggiLeggera(url) {  // null: qui non serve, o il PC dice di leggere l'originale
  const facce = facceLeggere();
  if (!facce || !pcRaggiunto || !url.startsWith('/media/')) return null;
  try {
    const data = Math.round(modelli.find((m) => m.url === url)?.data || 0);
    const r = await fetch(`/api/modelli3d/leggero?${new URLSearchParams({ url, facce, data })}`);
    if (r.status !== 200) return null;
    const l = leggiLeggero(await r.arrayBuffer());
    const pezzi = l.pezzi.map((p) => {
      const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(p.pos, 3));
      g.userData.gradi = l.pezzi.reduce((s, x) => s + x.n, 0) < l.facce ? 28 : 20;  // con meno facce le curve fanno angoli più larghi
      if (p.tinta) g.userData.tinta = accendiTinte(p.tinta);
      return { nome: p.nome, geometria: g, lati: p.lati };
    });
    const geometria = pezzi.length === 1 ? pezzi[0].geometria.clone() : mergeGeometries(pezzi.map((p) => p.geometria));
    geometria.userData.gradi = pezzi[0].geometria.userData.gradi; tinteInsieme(geometria, pezzi);
    // le misure sono quelle del modello vero (non cambiano di un pelo con i triangoli): tagli e composizioni combaciano
    return { geometria, pezzi, facceVere: l.facce, scatola: new THREE.Box3(new THREE.Vector3(...l.min), new THREE.Vector3(...l.max)) };
  } catch (e) { console.warn('versione leggera', e); return null; }
}

// un .3mf: i pezzi hanno già nome, colore, posto e misure vere (vedi tremf.js)
function daCad(lista) {
  const pezzi = lista.map((p, i) => {
    const geometria = new THREE.BufferGeometry(); geometria.setAttribute('position', new THREE.BufferAttribute(p.punti, 3)); geometria.rotateX(-Math.PI / 2);
    if (p.colore) geometria.userData.tinta = tintaUnica(p.punti.length / 3, p.colore);
    return { nome: p.nome ? p.nome[0].toUpperCase() + p.nome.slice(1) : `Pezzo ${i + 1}`, suoNome: !!p.nome, geometria };
  });
  const geometria = pezzi.length === 1 ? pezzi[0].geometria.clone() : mergeGeometries(pezzi.map((p) => p.geometria));
  if (pezzi.some((p) => p.geometria.userData.tinta)) {
    for (const p of pezzi) p.geometria.userData.tinta ||= tintaUnica(p.geometria.getAttribute('position').count, '#aab4c0');
    tinteInsieme(geometria, pezzi);
  }
  if (pezzi.length > 1) return { geometria, pezzi: riordinaPezzi(pezzi), mm: true };
  const parti = riordinaPezzi(dividiInPezzi(geometria));
  if (parti.length === 1) Object.assign(parti[0], { nome: pezzi[0].nome, suoNome: pezzi[0].suoNome });
  pezzi[0].geometria.dispose(); return { geometria, pezzi: parti, mm: true };
}
async function leggiModello(url, tipo, intero = false, fresco = 0) {  // fresco: appena riscritto dal CAD, quello in memoria non vale
  const leggera = intero ? null : await leggiLeggera(url), vero = url;
  if (leggera) return leggera;
  if (fresco) url += `?v=${fresco}`;
  if (tipo === '3mf') {
    const r = await fetch(url); if (!r.ok) throw new Error('il file non c\'è più');
    return daCad(await leggi3mf(await r.arrayBuffer()));
  }
  if (tipo === 'stl') {
    const g = await new STLLoader().loadAsync(url);
    g.rotateX(-Math.PI / 2);  // gli STL da stampare hanno l'alto lungo Z
    const geometria = soloPosizioni(g), tinta = await tinteVere(vero, geometria.getAttribute('position').count); g.dispose();
    if (tinta) geometria.userData.tinta = tinta;
    return { geometria, pezzi: riordinaPezzi(dividiInPezzi(geometria)) };
  }
  const radice = tipo === 'obj' ? await new OBJLoader().loadAsync(url) : (await new GLTFLoader().loadAsync(url)).scene;
  radice.updateMatrixWorld(true);
  const pezzi = [];
  let suoi = true;  // un ologramma fatto da Morgana: i pezzi hanno già il nome, a cosa servono e il loro colore
  radice.traverse((o) => {
    if (!o.isMesh || !o.geometry?.getAttribute('position')) return;
    const d = o.userData?.morgana ? o.userData : null, geometria = soloPosizioni(o.geometry, o.matrixWorld);
    suoi = suoi && !!d;
    const tinto = d ? /^#[0-9a-f]{6}$/i.test(d.colore) && d.colore : o.material?.color && !o.material.map && o.material.color.getHSL({}).s > 0.08 && o.material.color;
    if (tinto) geometria.userData.tinta = tintaUnica(geometria.getAttribute('position').count, tinto);
    pezzi.push(d ? { nome: String(d.nome || `Pezzo ${pezzi.length + 1}`).slice(0, 40), funzione: String(d.funzione || '').slice(0, 200),
                     colore: /^#[0-9a-f]{6}$/i.test(d.colore) ? d.colore : '', scheda: d.scheda && typeof d.scheda === 'object' ? d.scheda : null, geometria } : { nome: nomeDi(o, pezzi.length), geometria });
  });
  if (!pezzi.length) throw new Error('nel file non ci sono forme');
  const geometria = pezzi.length === 1 ? pezzi[0].geometria.clone() : mergeGeometries(pezzi.map((p) => p.geometria));
  if (!geometria) throw new Error('i pezzi del file non si uniscono');
  if (pezzi.some((p) => p.geometria.userData.tinta)) {  // qualche pezzo senza colore: per lui un grigio chiaro
    for (const p of pezzi) p.geometria.userData.tinta ||= tintaUnica(p.geometria.getAttribute('position').count, '#aab4c0');
    tinteInsieme(geometria, pezzi);
  }
  // progettato a componenti, in millimetri: si smonta davvero e ha già dentro tutte le informazioni
  if (suoi) return { geometria, pezzi, suoi, oggetto: radice.userData?.oggetto || null };
  geometria.computeBoundingBox();
  const s = geometria.boundingBox.getSize(new THREE.Vector3());
  if (s.z > s.y * 1.25) {  // un GLB salvato «in piedi» lungo Z (come quelli da stampare)
    geometria.rotateX(-Math.PI / 2);
    pezzi.forEach((p) => p.geometria.rotateX(-Math.PI / 2));
  }
  if (pezzi.length === 1) { pezzi[0].geometria.dispose(); return { geometria, pezzi: riordinaPezzi(dividiInPezzi(geometria)) }; }
  return { geometria, pezzi: riordinaPezzi(pezzi) };
}

// Il braccio robotico di Morgana: un modello fatto qui, con le forme semplici, sempre a disposizione (anche senza PC)
function braccioRobotico() {
  const M = (x, y, z, rx = 0, ry = 0, rz = 0) => new THREE.Matrix4().compose(new THREE.Vector3(x, y, z),
    new THREE.Quaternion().setFromEuler(new THREE.Euler(rx, ry, rz)), new THREE.Vector3(1, 1, 1));
  const pezzo = (nome, ...forme) => ({ nome, geometria: mergeGeometries(forme.map(([g, m]) => { const p = soloPosizioni(g, m); g.dispose(); return p; })) });
  const C = THREE.CylinderGeometry, B = THREE.BoxGeometry;
  const pistoni = [];
  for (const a of [Math.PI / 2, Math.PI * 7 / 6, Math.PI * 11 / 6]) {
    const x = Math.cos(a) * 0.23, z = Math.sin(a) * 0.23;
    pistoni.push([new C(0.04, 0.04, 0.62, 8), M(x, 0.47, z)], [new C(0.018, 0.018, 0.42, 6), M(x * 0.8, 0.95, z * 0.8)]);
  }
  const dita = [];
  [[-0.12, 0.92], [-0.04, 1], [0.04, 0.97], [0.12, 0.85]].forEach(([x, l]) => {
    let y = 1.74, z = 0, piega = 0;
    for (const lungo of [0.15, 0.12, 0.09].map((v) => v * l)) {
      piega += 0.18;
      dita.push([new B(0.06, lungo, 0.06), M(x, y + Math.cos(piega) * lungo / 2, z + Math.sin(piega) * lungo / 2, piega)]);
      y += Math.cos(piega) * lungo; z += Math.sin(piega) * lungo;
      dita.push([new THREE.IcosahedronGeometry(0.035, 0), M(x, y, z)]);
    }
  });
  let px = 0.19, py = 1.52;
  for (const lungo of [0.13, 0.1]) {  // il pollice, di lato e un po' aperto
    const f = -0.75;
    dita.push([new B(0.065, lungo, 0.065), M(px - Math.sin(f) * lungo / 2, py + Math.cos(f) * lungo / 2, 0.02, 0, 0, f)]);
    px -= Math.sin(f) * lungo; py += Math.cos(f) * lungo;
  }
  const pezzi = [
    pezzo('Attacco del gomito', [new C(0.27, 0.31, 0.12, 12), M(0, 0.06, 0)], [new THREE.TorusGeometry(0.29, 0.02, 4, 24), M(0, 0.13, 0, Math.PI / 2)]),
    pezzo('Struttura', [new B(0.2, 0.95, 0.15, 1, 4, 1), M(0, 0.62, 0)]),
    pezzo('Anelli', [new THREE.TorusGeometry(0.22, 0.03, 6, 20), M(0, 0.42, 0, Math.PI / 2)], [new THREE.TorusGeometry(0.2, 0.03, 6, 20), M(0, 0.86, 0, Math.PI / 2)]),
    pezzo('Pistoni', ...pistoni),
    pezzo('Snodo del polso', [new THREE.IcosahedronGeometry(0.14, 1), M(0, 1.22, 0)]),
    pezzo('Polso', [new C(0.12, 0.14, 0.14, 12), M(0, 1.38, 0)]),
    pezzo('Palmo', [new B(0.34, 0.27, 0.12), M(0, 1.6, 0)]),
    pezzo('Dita', ...dita),
  ];
  return { geometria: mergeGeometries(pezzi.map((p) => p.geometria)), pezzi };
}

function forma() {  // una forma astratta, per provare
  const geometria = soloPosizioni(new THREE.TorusKnotGeometry(0.55, 0.18, 260, 32, 2, 3).translate(0, 0.8, 0));
  return { geometria, pezzi: [{ nome: 'Forma', geometria: geometria.clone() }] };
}

function trasformaPer(geo, vera = null) {  // centrata, appoggiata a terra, alta ALTEZZA (vera: la scatola del modello intero)
  geo.computeBoundingBox();
  const b = vera || geo.boundingBox, s = b.getSize(new THREE.Vector3()), c = b.getCenter(new THREE.Vector3());
  const f = ALTEZZA / Math.max(s.y, s.x * 0.8, s.z * 0.8, 1e-6);
  return new THREE.Matrix4().makeScale(f, f, f).multiply(new THREE.Matrix4().makeTranslation(-c.x, -b.min.y, -c.z));
}
function liberaModello() {
  if (!modello) return;
  modello.geometria.dispose();
  for (const p of modello.pezzi) { p.geometria.dispose(); p.mini?.linee?.dispose(); p.mini?.punti?.dispose(); }
  modello = null;
}
function prepara(nome, letto) {
  liberaModello();
  const m = trasformaPer(letto.geometria, letto.scatola);
  letto.geometria.applyMatrix4(m);
  letto.pezzi.forEach((p) => p.geometria.applyMatrix4(m));  // i pezzi restano al loro posto nel modello intero
  modello = { nome, geometria: letto.geometria, pezzi: letto.pezzi, fattore: m.elements[0], facceVere: letto.facceVere || 0, suoi: !!letto.suoi && !letto.oggetto, componenti: letto.oggetto || null, mm: !!letto.mm };
}

// la figura: particelle sulla superficie (olografico) oppure spigoli e particelle sugli spigoli (laboratorio, progetto)
function geometriaParticelle(pos, fuga, seme) {
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  g.setAttribute('fuga', new THREE.BufferAttribute(fuga, 3));
  g.setAttribute('seme', new THREE.BufferAttribute(seme, 1));
  return g;
}
function campionaSuperficie(geo, n) {
  const p = geo.getAttribute('position').array, tri = p.length / 9 | 0, somma = new Float64Array(tri);
  const pos = new Float32Array(n * 3), fuga = new Float32Array(n * 3), seme = new Float32Array(n), nr = [0, 0, 0];
  const normale = (o) => {  // la normale del triangolo (lunga il doppio della sua area)
    const ux = p[o + 3] - p[o], uy = p[o + 4] - p[o + 1], uz = p[o + 5] - p[o + 2], wx = p[o + 6] - p[o], wy = p[o + 7] - p[o + 1], wz = p[o + 8] - p[o + 2];
    nr[0] = uy * wz - uz * wy; nr[1] = uz * wx - ux * wz; nr[2] = ux * wy - uy * wx;
    return Math.sqrt(nr[0] * nr[0] + nr[1] * nr[1] + nr[2] * nr[2]);
  };
  let totale = 0;
  for (let t = 0; t < tri; t++) { totale += normale(t * 9); somma[t] = totale; }
  for (let i = 0; i < n; i++) {  // un punto a caso: i triangoli più grandi ne prendono di più
    const r = Math.random() * totale;
    let lo = 0, hi = tri - 1;
    while (lo < hi) { const m = (lo + hi) >> 1; if (somma[m] < r) lo = m + 1; else hi = m; }
    const o = lo * 9, l = normale(o) || 1;
    let u = Math.random(), w = Math.random();
    if (u + w > 1) { u = 1 - u; w = 1 - w; }
    const x = p[o] + (p[o + 3] - p[o]) * u + (p[o + 6] - p[o]) * w, y = p[o + 1] + (p[o + 4] - p[o + 1]) * u + (p[o + 7] - p[o + 1]) * w;
    const z = p[o + 2] + (p[o + 5] - p[o + 2]) * u + (p[o + 8] - p[o + 2]) * w;
    const lv = Math.hypot(x, y - ALTEZZA / 2, z) || 1;
    const dx = x / lv + nr[0] / l * 0.6, dy = (y - ALTEZZA / 2) / lv + nr[1] / l * 0.6, dz = z / lv + nr[2] / l * 0.6, ld = Math.hypot(dx, dy, dz) || 1;
    const k = i * 3;
    pos[k] = x; pos[k + 1] = y; pos[k + 2] = z;
    fuga[k] = dx / ld; fuga[k + 1] = dy / ld; fuga[k + 2] = dz / ld;
    seme[i] = Math.random();
  }
  return geometriaParticelle(pos, fuga, seme);
}
function spigoli(geo, massimo = MAX_TRIANGOLI_SPIGOLI) {
  if (triangoli(geo) > massimo) return null;
  try {
    const { segmenti } = spigoliVivi(geo.getAttribute('position').array, geo.userData.gradi || 20);
    if (segmenti.length) return new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(segmenti, 3));
  } catch { /* forma strana: restano le particelle */ }
  return null;
}
function campionaSpigoli(e, n) {
  const p = e.getAttribute('position').array, segmenti = p.length / 6, somma = new Float32Array(segmenti);
  let totale = 0;
  for (let s = 0; s < segmenti; s++) {
    const i = s * 6;
    totale += Math.hypot(p[i + 3] - p[i], p[i + 4] - p[i + 1], p[i + 5] - p[i + 2]);
    somma[s] = totale;
  }
  const pos = new Float32Array(n * 3), fuga = new Float32Array(n * 3), seme = new Float32Array(n);
  for (let k = 0; k < n; k++) {
    const r = Math.random() * totale;
    let lo = 0, hi = segmenti - 1;
    while (lo < hi) { const m = (lo + hi) >> 1; if (somma[m] < r) lo = m + 1; else hi = m; }
    const i = lo * 6, t = Math.random();
    const x = p[i] + (p[i + 3] - p[i]) * t, y = p[i + 1] + (p[i + 4] - p[i + 1]) * t, z = p[i + 2] + (p[i + 5] - p[i + 2]) * t;
    pos.set([x, y, z], k * 3);
    const d = new THREE.Vector3(x + (Math.random() - 0.5) * 0.3, y - ALTEZZA / 2 + (Math.random() - 0.5) * 0.3, z + (Math.random() - 0.5) * 0.3).normalize();
    fuga.set([d.x, d.y, d.z], k * 3);
    seme[k] = Math.random();
  }
  return geometriaParticelle(pos, fuga, seme);
}
function svuotaFigura() {
  for (const k of Object.keys(disegno)) {
    const o = disegno[k];
    if (o) { o.parent?.remove(o); o.geometry.dispose(); disegno[k] = null; }
  }
}
function costruisciFigura(geo) {
  svuotaFigura(); togliQuote();
  disegno.sup = new THREE.Points(campionaSuperficie(geo, PUNTI), materiale);
  const e = spigoli(geo);
  if (e) {
    disegno.linee = new THREE.LineSegments(e, materialeLinee);
    disegno.bordi = new THREE.Points(campionaSpigoli(e, PUNTI_BORDI), materiale);
  }
  const gp = geometriaPelle(geo);
  if (gp) { disegno.pelle = new THREE.Mesh(gp, materialePelle); disegno.ombra = ombraDi(gp); }
  for (const k of ['sup', 'linee', 'bordi', 'pelle', 'ombra']) if (disegno[k]) { disegno[k].frustumCulled = false; figura.add(disegno[k]); }
  if (gp && triangoli(geo) <= LIMITE_RIFLESSO) {  // il riflesso sta nel mondo (sotto il pavimento), non nella figura che gira
    const r = disegno.riflesso = new THREE.Mesh(gp, materialeRiflesso);
    r.matrixAutoUpdate = false; r.frustumCulled = false; r.visible = false; mondo.add(r);
  }
  aggiornaVisibilita();
}
// il riflesso segue la figura capovolto rispetto al pavimento (non rispetto alla sua base: girata verso l'alto
// il riflesso resta sotto, come in uno specchio vero)
function aggiornaRiflesso() {
  const r = disegno.riflesso;
  if (!r?.visible) return;
  figura.updateMatrix();
  r.matrix.multiplyMatrices(CAPOVOLGI, figura.matrix); r.matrixWorldNeedsUpdate = true;
  materialeRiflesso.uniforms.specchio.value.copy(figura.matrix);
}
// quanto si vede la pelle: poco da lontano, di più avvicinandosi; nello stile a linee meno (le linee bastano); nello
// stile a righe è la figura stessa (mentre esplode o fa lo sciame lasciano il posto alle particelle)
function opacitaPelle() {
  if (STILI[stile].righe) return 0.9 * (1 - stato.sciame);
  const base = STILI[stile].linee ? 0.035 : 0.07;
  return base * (1 + (Math.min(stato.zoom, 6) - 1) * 0.55) * (1 - Math.max(stato.esplosione, stato.sciame));
}
// stile a righe: la figura è la pelle piena; le particelle ci sono solo mentre esplode, fa lo sciame o si forma.
// Ferma, ha anche gli spigoli accesi (le linee sottili sopra le righe) e il riflesso sul pavimento
function aggiornaRighe() {
  const righe = !!STILI[stile].righe, figuraSi = (vista === 'intero' || vista === 'pezzo') && !robot;
  if (disegno.riflesso) disegno.riflesso.visible = righe && figuraSi && piattaforma.visible && !renderer.xr.isPresenting;
  if (!righe || !disegno.pelle) return;
  const muove = Math.max(stato.esplosione, stato.sciame) > 0.02;
  if (disegno.sup) disegno.sup.visible = figuraSi && muove;
  if (disegno.linee) disegno.linee.visible = figuraSi && !muove;
  disegno.ombra.visible = figuraSi && !muove;
}

// un modello letto, già portato all'altezza giusta (per aggiungerne i pezzi al banco: il modello aperto resta quello)
async function leggiPronto(url, tipo, intero = false) {
  const letto = url === 'braccio' ? braccioRobotico() : url ? await leggiModello(url, tipo, intero) : forma();
  const m = trasformaPer(letto.geometria, letto.scatola);
  letto.geometria.applyMatrix4(m);
  letto.pezzi.forEach((p) => p.geometria.applyMatrix4(m));
  letto.fattore = m.elements[0];  // quanto è stato ingrandito (per salvarlo poi nelle misure di prima)
  return letto;
}
async function carica(url, tipo, nome, { banco: versoBanco = null, fresco = 0 } = {}) {
  if (!fresco) { $('#nome').textContent = 'carico…'; filo.data = 0; }
  const eraParete = vista === 'parete', eraBanco = versoBanco ?? vista === 'banco';
  let letto;
  try {
    letto = url === 'braccio' ? braccioRobotico() : url ? await leggiModello(url, tipo, false, fresco) : forma();
  } catch (e) {
    console.warn(e);
    if (fresco) return false;  // il CAD lo sta ancora scrivendo: resta quello di prima
    const perche = /3MF|troppo grande/.test(e.message) ? `«${nome}»: ${e.message}.` : `Non riesco ad aprire «${nome}».`;
    if (modello) { $('#nome').textContent = modello.componenti?.nome || modello.nome; suggerisci(`📂 ${perche}`, 8); return false; }  // resta quello di prima
    suggerisci(`📂 ${perche} Ti mostro il braccio robotico.`);
    letto = braccioRobotico(); nome = NOME_BRACCIO; url = 'braccio'; tipo = null;
  }
  if (vista === 'banco') svuotaBanco();
  metro.svuota();
  prepara(nome, letto);
  // da dove viene (per le composizioni salvate): un file aperto dal telefono non si può riaprire da solo
  modello.sorgente = url && url.startsWith('blob:') ? null : { url: url || '', tipo: tipo || '', nome };
  modello.tipo = tipo || ''; modello.mmDetti = grandezzeDette()[url] || 0;
  applicaTagliSalvati();  // i tagli fatti col coltello l'altra volta
  vista = 'intero'; presa = -1; pagina = 0; pezzoVisto = -1;
  costruisciFigura(modello.geometria);
  $('#nome').textContent = modello.componenti?.nome || nome;
  stato.esplosione = fresco ? 0 : 1; obiettivo.esplosione = 0;  // entra ricomponendosi dalle particelle
  if (eraBanco) apriBanco();
  else if (eraParete) apriParete(); else { svuotaParete(); aggiornaVisibilita(); aggiornaTasti(); }
  if (fresco) { riconoscimento++; modello.nomiPronti = true; return true; }  // è quello di prima, ritoccato: chi sono i pezzi si sa già
  riconosciPezzi(url);  // in sottofondo: i nomi veri dei pezzi e a cosa servono
  if (modello.geometria.userData.tinta && !STILI[stile].dipinta && !leggiL('ologramma_colori_detto')) {  // una volta sola
    salvaL('ologramma_colori_detto', '1');
    setTimeout(() => suggerisci('Questo modello ha i suoi colori veri: di\' «a colori», o cambia stile in ⋯ Altro.', 7), 6500);
  }
}

let modelli = [], pcRaggiunto = false;
function opzioniModelli(conComposizioni = true) {
  const pulisci = (s) => String(s).replace(/[<&>"]/g, '');
  const comp = conComposizioni ? composizioni().map((c, i) => `<option value="c:${i}">🧩 ${pulisci(c.nome)}</option>`).join('') : '';
  return modelli.map((m, i) => `<option value="${i}">${pulisci(m.nome)}</option>`).join('')
    + `<option value="braccio">🦾 ${NOME_BRACCIO}</option><option value="prova">✦ Forma di prova</option>` + comp;
}
async function elencoModelli() {
  const sel = $('#scelta');
  try { modelli = (await (await fetch(`/api/modelli3d?facce=${facceLeggere()}`)).json()).modelli || []; pcRaggiunto = true; } catch { /* senza PC: i modelli di qui */ }
  sel.innerHTML = opzioniModelli();
  sel.onchange = () => {
    const v = sel.value, m = modelli[Number(v)];
    if (v.startsWith('c:')) apriComposizione(composizioni()[Number(v.slice(2))]);
    else if (m) carica(m.url, m.tipo, m.nome);
    else if (v === 'braccio') carica('braccio', null, NOME_BRACCIO);
    else carica(null, null, 'Forma di prova');
  };
  const voluto = PARAMETRI.get('modello');
  if (voluto === 'braccio' || !modelli.length) { sel.value = 'braccio'; return carica('braccio', null, NOME_BRACCIO); }
  const inizio = Math.max(0, modelli.findIndex((m) => voluto && m.url === voluto));
  sel.value = String(inizio);
  return carica(modelli[inizio].url, modelli[inizio].tipo, modelli[inizio].nome);
}
$('#file').addEventListener('change', async (e) => {
  const f = e.target.files[0]; e.target.value = '';
  if (!f) return;
  chiudiFogli();
  const tipo = f.name.split('.').pop().toLowerCase(), url = URL.createObjectURL(f);
  if (/^(step|stp|iges|igs|f3d|f3z|sldprt|sldasm|fcstd|ipt|iam|blend|skp|dwg|dxf|3dm)$/.test(tipo)) { suggerisci(`«${f.name}» è il file di lavoro del programma: da lì esportalo in 3MF (tiene pezzi, nomi, colori e misure) o STL, e te lo apro.`, 12); return; }
  if (pcRaggiunto) {  // se sta nel PC in una cartella che Morgana guarda, si apre da lì: salvandolo di nuovo si aggiorna
    const suo = await fetch(`/api/cad/trova?${new URLSearchParams({ nome: f.name, grande: f.size, ora: f.lastModified })}`).then((r) => (r.ok ? r.json() : null)).catch(() => null);
    if (suo?.url) { await carica(suo.url, tipo, f.name.replace(/\.\w+$/, '')); setTimeout(() => { if (modello?.sorgente?.url === suo.url) suggerisci('🔗 Collegato al tuo file: quando lo esporti di nuovo, qui si aggiorna da solo.', 7); }, 5200); return; }
  }
  await carica(url, tipo === 'gltf' ? 'glb' : tipo, f.name.replace(/\.\w+$/, ''));
  URL.revokeObjectURL(url);
});

// --- La parete dei pezzi: si sfogliano di lato, si prendono con un tocco o con le dita --------------------------------
const geoCornice = (() => {  // gli angoli a squadra di un quadrato di lato 1
  const p = [], l = 0.22;
  for (const [sx, sy] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
    const x = sx * 0.5, y = sy * 0.5;
    p.push(x, y, 0, x - sx * l, y, 0, x, y, 0, x, y - sy * l, 0);
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3));
  return g;
})();
let sfondoParete = null;
const disposizione = () => (camera.aspect < 1 ? { colonne: 2, righe: 3, passo: 1.15 } : { colonne: 3, righe: 2, passo: 1.05 });

function miniatura(p) {  // il pezzo da solo, alto ALTEZZA: si calcola una volta
  if (p.mini) return p.mini;
  const g = p.geometria.clone(); g.applyMatrix4(trasformaPer(g));
  const linee = spigoli(g, 150000);
  const punti = linee ? campionaSpigoli(linee, 1600) : campionaSuperficie(g, 2500);
  g.dispose();
  return (p.mini = { linee, punti });
}
// una scritta nella scena: il nome e, sotto e più piccolo, a cosa serve (una riga, il resto nella scheda del pezzo)
function etichetta(testo, sotto = '') {
  const t = document.createElement('canvas'); t.width = 512; t.height = sotto ? 132 : 96;
  const c = t.getContext('2d');
  const accorcia = (s, max) => {
    let r = s;
    while (c.measureText(r).width > max && r.length > 4) r = r.slice(0, -1);
    return r === s ? r : r.trimEnd() + '…';
  };
  c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillStyle = '#fff';
  c.shadowColor = 'rgba(255,255,255,.8)'; c.shadowBlur = 10;
  c.font = '600 40px system-ui, sans-serif';
  c.fillText(accorcia(String(testo), 480), 256, 48);
  if (sotto) {
    c.font = '400 26px system-ui, sans-serif'; c.shadowBlur = 6; c.globalAlpha = 0.82;
    c.fillText(accorcia(String(sotto), 496), 256, 104);
  }
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(t), transparent: true, depthWrite: false,
                                                        color: STILI[stile].anelli[0] }));
  s.userData.forma = t.height / t.width;
  return s;
}
function svuotaParete() {
  for (const c of celle) {
    c.userData.nome.material.map.dispose(); c.userData.nome.material.dispose(); c.userData.cornice.material.dispose();
    parete.remove(c);
  }
  celle = []; evidenziata = -1;
  if (sfondoParete) { parete.remove(sfondoParete); sfondoParete.geometry.dispose(); sfondoParete = null; }
}
function costruisciParete() {
  svuotaParete();
  if (!modello) return;
  const { colonne, righe, passo } = disposizione(), per = colonne * righe, tot = modello.pezzi.length;
  const pagine = Math.max(1, Math.ceil(tot / per));
  pagina = ((pagina % pagine) + pagine) % pagine;
  const lato = passo * 0.8;
  sfondoParete = new THREE.Mesh(new THREE.PlaneGeometry(colonne * passo + 0.25, righe * passo + 0.25), materialeSfondo);
  sfondoParete.position.set(0, 1.0, -0.4);
  parete.add(sfondoParete);
  for (let k = 0; k < per; k++) {
    const i = pagina * per + k;
    if (i >= tot) break;
    const p = modello.pezzi[i], mini = miniatura(p);
    const cella = new THREE.Group(), girevole = new THREE.Group(), contenuto = new THREE.Group();
    contenuto.position.y = -ALTEZZA / 2;  // gira attorno al suo centro
    if (mini.linee) contenuto.add(new THREE.LineSegments(mini.linee, materialeLineeCelle));
    contenuto.add(new THREE.Points(mini.punti, materialeCelle));
    contenuto.children.forEach((o) => { o.frustumCulled = false; });
    girevole.add(contenuto);
    girevole.scale.setScalar(lato * 0.78 / ALTEZZA);
    girevole.rotation.y = k * 0.7;
    const cornice = new THREE.LineSegments(geoCornice, new THREE.LineBasicMaterial({ color: STILI[stile].anelli[0], transparent: true,
      opacity: 0.55, blending: THREE.AdditiveBlending, depthWrite: false }));
    cornice.scale.setScalar(lato);
    // sotto la cornice; con la riga della funzione un po' più stretta, così non tocca la riga di pezzi dopo
    const nome = etichetta(p.nome, p.funzione || ''), largo = p.funzione ? lato * 0.92 : lato, alta = largo * nome.userData.forma;
    nome.scale.set(largo, alta, 1); nome.position.y = -lato * 0.5 - 0.015 - alta / 2;
    cella.add(girevole, cornice, nome);
    const col = k % colonne, riga = Math.floor(k / colonne);
    cella.position.set((col - (colonne - 1) / 2) * passo, 1.0 + ((righe - 1) / 2 - riga) * passo, 0);
    cella.userData = { indice: i, casa: cella.position.clone(), girevole, cornice, nome };
    parete.add(cella); celle.push(cella);
  }
  const da = pagina * per + 1, a = Math.min(tot, da + per - 1);
  suggerisci(tot === 1 ? 'Questo modello è un pezzo unico: toccalo (o prendilo con le dita 🤏) per tenerlo in mano.'
    : `Pezzi ${da}–${a} di ${tot}. Tocca un pezzo, o prendilo con le dita 🤏.${pagine > 1 ? ' Scorri di lato (o passa la mano aperta) per gli altri.' : ''}`, 8);
}
function cambiaPagina(verso) {
  if (!modello || vista !== 'parete') return;
  const { colonne, righe } = disposizione();
  if (modello.pezzi.length <= colonne * righe) return;
  pagina += verso;
  costruisciParete();
}
function sulloSchermo(v3) {
  const v = v3.clone().project(camera);
  return { x: (v.x + 1) / 2 * innerWidth, y: (1 - v.y) / 2 * innerHeight };
}
function cellaVicina(x, y) {  // il pezzo sotto il dito (o sotto la mano), -1 se nessuno
  let migliore = -1, dMin = Infinity;
  for (const c of celle) {
    const centro = c.getWorldPosition(new THREE.Vector3()), s = sulloSchermo(centro);
    const bordo = sulloSchermo(centro.clone().add(new THREE.Vector3(c.userData.cornice.scale.x * 0.5 * mondo.scale.x, 0, 0)));
    const raggio = Math.abs(bordo.x - s.x) * 1.2, d = Math.hypot(x - s.x, y - s.y);
    if (d < raggio && d < dMin) { dMin = d; migliore = c.userData.indice; }
  }
  return migliore;
}
const cellaDi = (i) => celle.find((c) => c.userData.indice === i);
function evidenzia(i) {
  evidenziata = i;
  for (const c of celle) c.userData.cornice.material.opacity = c.userData.indice === i ? 1 : 0.55;
}
function apriParete() {
  if (!modello) return;
  if (vista === 'banco') chiudiBanco();
  if (indossa) { indossa = ''; posaIndossa.pronta = false; }
  robot = false;
  vista = 'parete'; presa = -1;
  resetVista();
  costruisciParete(); aggiornaVisibilita(); aggiornaTasti();
}
function scegliPezzo(i) {
  const p = modello?.pezzi[i];
  if (!p) return;
  presa = -1; vista = 'pezzo'; pezzoVisto = i;
  const g = p.geometria.clone(); g.applyMatrix4(trasformaPer(g));
  costruisciFigura(g);
  mostraQuote(g, misureVere(p));
  $('#nome').textContent = `${modello.nome} › ${p.nome}`;
  stato.esplosione = 1; obiettivo.esplosione = 0; resetVista();
  svuotaParete(); aggiornaVisibilita(); aggiornaTasti();
  suggerisci(`Ecco «${p.nome}». Avvicinati con due dita per i dettagli; 🗂 per tornare al modello intero, 🦾 per indossarlo.`, 6);
}
function tornaIntero() {
  if (vista === 'banco') { chiudiBanco(); return; }
  const eraPezzo = vista === 'pezzo';
  if (vista === 'parete') $('#aiuto').style.opacity = 0;  // il suggerimento dei pezzi non serve più
  vista = 'intero'; presa = -1;
  svuotaParete();
  if (eraPezzo && modello) {
    costruisciFigura(modello.geometria);
    $('#nome').textContent = modello.nome;
    stato.esplosione = 1; obiettivo.esplosione = 0;  // si rimonta dalle particelle
  }
  aggiornaVisibilita(); aggiornaTasti();
}
function animaParete(dt) {
  const k = Math.min(1, dt * 8);
  for (const c of celle) {
    const u = c.userData, viva = u.indice === evidenziata || u.indice === presa;
    u.girevole.rotation.y += dt * (viva ? 1.6 : 0.45);
    if (u.indice !== presa) c.position.lerp(u.casa, k);
    c.scale.setScalar(c.scale.x + ((viva ? 1.12 : 1) - c.scale.x) * k);
  }
}

// --- La mano robotica: 21 giunti e le ossa tra loro, come la mano vista dalla fotocamera -------------------------------
const ASSE_Y = new THREE.Vector3(0, 1, 0), tmpV = new THREE.Vector3();
const materialeMano = new THREE.LineBasicMaterial({ transparent: true, opacity: 0.95, blending: THREE.AdditiveBlending, depthWrite: false });
const materialeLuci = new THREE.PointsMaterial({ size: 0.07, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false,
  map: (() => {
    const t = document.createElement('canvas'); t.width = t.height = 64;
    const c = t.getContext('2d'), g = c.createRadialGradient(32, 32, 0, 32, 32, 32);
    g.addColorStop(0, 'rgba(255,255,255,1)'); g.addColorStop(0.35, 'rgba(255,255,255,.5)'); g.addColorStop(1, 'rgba(255,255,255,0)');
    c.fillStyle = g; c.fillRect(0, 0, 64, 64);
    return new THREE.CanvasTexture(t);
  })() });
const geoGiunto = new THREE.EdgesGeometry(new THREE.IcosahedronGeometry(1, 0));
const geoOsso = new THREE.EdgesGeometry(new THREE.CylinderGeometry(1, 1, 1, 6, 1));
const PUNTE = [4, 8, 12, 16, 20], LUCI_PER_OSSO = 7;
const giunti = [], ossa = [];
for (let i = 0; i < 21; i++) {
  const g = new THREE.LineSegments(geoGiunto, materialeMano);
  g.scale.setScalar(i === 0 ? 0.07 : PUNTE.includes(i) ? 0.03 : 0.045);
  manoRobot.add(g); giunti.push(g);
}
for (let j = 0; j < OSSA.length; j++) { const o = new THREE.LineSegments(geoOsso, materialeMano); manoRobot.add(o); ossa.push(o); }
const supporto = new THREE.LineSegments(geoOsso, materialeMano);  // il sostegno che la tiene sulla piattaforma
manoRobot.add(supporto);
const luci = new THREE.Points(new THREE.BufferGeometry().setAttribute('position',
  new THREE.BufferAttribute(new Float32Array((OSSA.length * LUCI_PER_OSSO + 21) * 3), 3)), materialeLuci);
const palmo = new THREE.LineLoop(new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(new Float32Array(18), 3)), materialeMano);
luci.frustumCulled = false; palmo.frustumCulled = false;
manoRobot.add(luci, palmo);
const posaAttuale = Array.from({ length: 21 }, () => new THREE.Vector3());
const posaBersaglio = Array.from({ length: 21 }, () => new THREE.Vector3());
// la mano aperta a riposo (polso in basso, dita in su), quando la tua non si vede
const MANO_APERTA = [[0, 0, 0], [0.12, 0.1, 0.05], [0.22, 0.22, 0.07], [0.3, 0.33, 0.08], [0.36, 0.43, 0.08],
  [0.12, 0.48, 0], [0.14, 0.66, 0], [0.15, 0.78, 0], [0.16, 0.88, 0], [0.03, 0.5, 0], [0.03, 0.7, 0], [0.03, 0.83, 0], [0.03, 0.94, 0],
  [-0.06, 0.47, 0], [-0.07, 0.65, 0], [-0.08, 0.77, 0], [-0.08, 0.87, 0], [-0.14, 0.42, 0], [-0.17, 0.56, 0], [-0.19, 0.65, 0], [-0.2, 0.73, 0]];
function posaRiposo(t) {
  MANO_APERTA.forEach(([x, y, z], i) => {
    const dito = i ? Math.floor((i - 1) / 4) : -1, nodo = i ? (i - 1) % 4 : 0;
    const piega = dito < 0 ? 0 : (0.5 + 0.5 * Math.sin(t * 1.6 - dito * 0.6)) * 0.09 * nodo;
    posaBersaglio[i].set(x * 1.3 - 0.06, y * 1.3 + 0.25 - piega * 0.5, z * 1.3 + piega);
  });
}
posaRiposo(0); posaAttuale.forEach((p, i) => p.copy(posaBersaglio[i]));
function disegnaManoRobot() {
  const P = posaAttuale, lp = luci.geometry.getAttribute('position');
  P.forEach((p, i) => { giunti[i].position.copy(p); lp.setXYZ(OSSA.length * LUCI_PER_OSSO + i, p.x, p.y, p.z); });
  OSSA.forEach(([a, b], j) => {
    const o = ossa[j];
    o.position.addVectors(P[a], P[b]).multiplyScalar(0.5);
    const d = tmpV.subVectors(P[b], P[a]), l = Math.max(d.length(), 1e-4);
    o.scale.set(0.028, l, 0.028);
    o.quaternion.setFromUnitVectors(ASSE_Y, d.divideScalar(l));
    for (let k = 0; k < LUCI_PER_OSSO; k++) {
      const f = (k + 0.5) / LUCI_PER_OSSO;
      lp.setXYZ(j * LUCI_PER_OSSO + k, P[a].x + (P[b].x - P[a].x) * f, P[a].y + (P[b].y - P[a].y) * f, P[a].z + (P[b].z - P[a].z) * f);
    }
  });
  lp.needsUpdate = true;
  const pp = palmo.geometry.getAttribute('position');
  [0, 1, 5, 9, 13, 17].forEach((i, k) => pp.setXYZ(k, P[i].x, P[i].y, P[i].z));
  pp.needsUpdate = true;
  const alto = Math.max(P[0].y, 0.05);
  supporto.position.set(P[0].x, alto / 2, P[0].z); supporto.scale.set(0.05, alto, 0.05);
}
function animaRobot(dt, t) {
  if (performance.now() - robotVisto > 700) posaRiposo(t);
  const k = Math.min(1, dt * 14);
  posaAttuale.forEach((p, i) => p.lerp(posaBersaglio[i], k));
  disegnaManoRobot();
}

// --- Stile e tasti ---------------------------------------------------------------------------------------------------
function applicaStile() {
  const s = STILI[stile];
  for (const m of COLORATI) { m.uniforms.colA.value.set(s.a); m.uniforms.colB.value.set(s.b); }
  materialiAnelli.forEach((m, i) => m.color.set(s.anelli[i % s.anelli.length]));
  disco.material.color.set(stile === 'olografico' ? '#ffffff' : s.a);
  cono.material.uniforms.col.value.set(s.cono); polvere.uniforms.col.value.set(s.b); onda.material.uniforms.col.value.set(s.anelli[0]);
  tavolo.material.color.set(s.a); materialeSfondo.color.set(s.a);
  materialeMano.color.set(s.a); materialeLuci.color.set(s.b);
  for (const c of celle) { c.userData.cornice.material.color.set(s.anelli[0]); c.userData.nome.material.color.set(s.anelli[0]); }
  pezziBanco.forEach(coloraPezzo);
  const righe = s.righe ? 1 : 0;
  materialePelle.uniforms.righe.value = righe;
  for (const pz of pezziBanco) pz.mat.pelle.uniforms.righe.value = righe;
  mirinoPezzo.colora(s.anelli[0]); coloraBasette(); scatola.colora(s.anelli[0]);
  for (const o of quote.children) o.material.color.set(s.anelli[0]);
  document.documentElement.style.setProperty('--ciano', s.anelli[0]);
  $('#titolo').textContent = s.titolo;
  if (!renderer.xr.isPresenting) inquadra();
  aggiornaVisibilita(); aggiornaTasti();
}
const BIANCO = new THREE.Color('#ffffff'), tinta = {};
function coloraPezzo(pz) {  // i colori dello stile, o quello suo (gli atomi, gli strati…): mai così scuro da sparire
  const s = STILI[stile];
  for (const m of Object.values(pz.mat)) {
    const { colA, colB } = m.uniforms;
    colA.value.set(pz.colore || s.a); colB.value.set(pz.colore || s.b);
    if (!pz.colore) continue;
    colA.value.getHSL(tinta); if (tinta.l < 0.5) colA.value.setHSL(tinta.h, tinta.s, 0.5);
    colB.value.copy(colA.value).lerp(BIANCO, 0.45);
  }
}
function cambiaStile(nuovo) {
  stile = STILI[nuovo] ? nuovo : ORDINE_STILI[(ORDINE_STILI.indexOf(stile) + 1) % ORDINE_STILI.length];
  salvaL('ologramma_stile', stile);
  applicaStile();
}
const dipinta = (pelle) => (STILI[stile].dipinta && pelle?.geometry.getAttribute('tinta') ? 1 : 0);
function aggiornaVisibilita() {
  const s = STILI[stile], figuraSi = (vista === 'intero' || vista === 'pezzo') && !robot, lineare = s.linee && !!disegno.linee;
  if (disegno.sup) disegno.sup.visible = figuraSi && !lineare;
  if (disegno.linee) disegno.linee.visible = figuraSi && lineare;
  if (disegno.bordi) disegno.bordi.visible = figuraSi && lineare;
  if (disegno.pelle) disegno.pelle.visible = figuraSi;
  if (disegno.ombra) disegno.ombra.visible = false;
  aggiornaRighe();
  materialePelle.uniforms.dipinta.value = dipinta(disegno.pelle);
  for (const pz of pezziBanco) {
    pz.mat.pelle.uniforms.dipinta.value = dipinta(pz.parti.pelle);
    const lin = s.linee && !!pz.parti.linee, pieno = !!s.righe && !!pz.parti.pelle;
    pz.parti.sup.visible = !lin && !pieno;
    if (pz.parti.linee) { pz.parti.linee.visible = lin || pieno; pz.parti.bordi.visible = lin; }
    if (pz.parti.ombra) pz.parti.ombra.visible = pieno;
  }
  banco.visible = vista === 'banco';
  parete.visible = vista === 'parete';
  manoRobot.visible = robot;
  lastra.mostra(vista === 'banco' && !!pesi);
  piattaforma.visible = !indossa && vista !== 'parete' && !(vista === 'banco' && (fila || pesi)) && !renderer.xr.isPresenting;
  tavolo.visible = s.tavolo && !indossa && vista !== 'parete' && !(vista === 'banco' && pesi) && !renderer.xr.isPresenting;
  quote.visible = vista === 'pezzo' && !robot && !indossa;
  aggiornaInfo();
}
const segna = (id, si) => $(id).classList.toggle('attivo', si);
const etichettaTasto = (id, icona, testo) => { const b = $(id); b.querySelector('i').textContent = icona; b.querySelector('span').textContent = testo; };
function aggiornaTasti() {
  $('#b-stile').textContent = STILI[stile].nome;
  etichettaTasto('#b-pezzi', '🗂', vista === 'parete' ? 'Chiudi' : vista === 'pezzo' ? 'Intero' : 'Parete');
  segna('#b-pezzi', vista === 'parete' || vista === 'pezzo');
  etichettaTasto('#b-indossa', indossa === 'mano' ? '🧤' : '🦾', indossa === 'braccio' ? 'Sul braccio' : indossa === 'mano' ? 'Sulla mano' : 'Indossa');
  segna('#b-indossa', !!indossa);
  segna('#b-robot', robot);
  segna('#b-componi', vista === 'banco');
  // nel banco di montaggio la barra in basso diventa quella dei suoi attrezzi
  $('#barra-principale').hidden = vista === 'banco';
  $('#barra-banco').hidden = vista !== 'banco';
  segna('#k-esploso', obiettivo.esploso > 0.5);
  $('#k-quanto').hidden = vista !== 'banco' || obiettivo.esploso < 0.05;
  $('#scheda').hidden = vista !== 'banco' || !scelto || !!guida;
  $('#guida').hidden = !guida; segna('#k-passo', !!guida);
  const suoi = vista === 'banco' ? pezziBanco.filter((p) => !p.aggiunto).length : 0;  // con un pezzo solo: prima si divide
  for (const id of ['#k-esploso', '#k-passo', '#k-smonta', '#k-rimonta']) $(id).hidden = suoi < 2;
  $('#k-dividi').hidden = suoi !== 1; $('#k-fila').hidden = pezziBanco.length < 2;
  $('#k-peso').hidden = !pezziBanco.length; segna('#k-peso', !!pesi); segna('#z-misura', misurando); $('#z-misura').hidden = !modello || robot || !!indossa || vista === 'parete' || vista === 'pezzo';
  $('#z-nomi').hidden = vista !== 'banco' || pezziBanco.length < 2; segna('#z-nomi', nomiAccesi());
  segna('#k-smonta', puzzle);
  segna('#k-fila', fila);
  segna('#b-vetrina', finestra);
  mostraZoom();
  if (maniAccese) { mostraLeggenda(!robot && !indossa); leggenda?.gesti(gestiAdesso()); }
}

async function impostaIndossa(modo) {
  if (modo && finestra) spegniFinestra();  // indossato serve la fotocamera che si vede
  indossa = modo; posaIndossa.pronta = false;
  if (modo) {
    if (vista === 'parete' || vista === 'banco') tornaIntero();
    robot = false;
    giro = false; segna('#b-giro', false);
    drizza(0.12, 0); resetVista();
    aggiornaVisibilita(); aggiornaTasti();
    if (!(await accendiMani(true))) { indossa = ''; aggiornaVisibilita(); aggiornaTasti(); return; }
    suggerisci(modo === 'braccio' ? '🦾 Mostra la mano e l\'avambraccio alla fotocamera: il pezzo si mette lungo il braccio. Tocca di nuovo per metterlo sulla mano.'
      : '🧤 Ora sta sulla mano. Tocca ancora per toglierlo.', 8);
  }
  aggiornaVisibilita(); aggiornaTasti();
}
async function impostaRobot(si) {
  if (si && finestra) spegniFinestra();
  robot = si;
  if (si) {
    if (vista === 'parete' || vista === 'banco') tornaIntero();
    indossa = ''; posaIndossa.pronta = false;
    giro = false; segna('#b-giro', false);
    drizza(0, 0); resetVista();
    suggerisci('🤖 Muovi la mano davanti alla fotocamera: la mano robotica ti copia, dito per dito.', 8);
  }
  aggiornaVisibilita(); aggiornaTasti();
  if (si && !(await accendiMani(true))) suggerisci('Senza fotocamera la mano robotica si muove da sola: accendi 📷 per farti copiare.', 8);
}
$('#b-stile').onclick = () => cambiaStile();
$('#b-pezzi').onclick = () => (vista === 'intero' ? apriParete() : tornaIntero());
$('#b-indossa').onclick = () => impostaIndossa(indossa === '' ? 'braccio' : indossa === 'braccio' ? 'mano' : '');
$('#b-robot').onclick = () => impostaRobot(!robot);

// --- Comandi ---------------------------------------------------------------------------------------------------------
function esplodi(si = obiettivo.esplosione < 0.5) { obiettivo.esplosione = si ? 1 : 0; segna('#b-esplodi', si); }
function sciame(si = obiettivo.sciame < 0.5) { obiettivo.sciame = si ? 1 : 0; segna('#b-sciame', si); }
$('#b-esplodi').onclick = () => { if (vista === 'banco') chiudiBanco(); esplodi(); };
$('#b-sciame').onclick = () => {
  if (vista === 'banco') chiudiBanco();
  sciame(); if (obiettivo.sciame) materiale.uniforms.centroSciame.value.set(0, ALTEZZA * 0.55, 0);
};
$('#b-giro').onclick = () => { giro = !giro; segna('#b-giro', giro); };

// l'ingrandimento: la telecamera si avvicina verso il punto indicato (le dita, il mouse, un pezzo) e si sposta di lato
const raggio = new THREE.Raycaster(), ndc = new THREE.Vector2();
function versoSchermo(cx, cy) {
  const r = tela.getBoundingClientRect();
  ndc.set(((cx - r.left) / r.width) * 2 - 1, -((cy - r.top) / r.height) * 2 + 1);
  raggio.setFromCamera(ndc, camera);
  return raggio;
}
const ingrandibile = () => !indossa && !robot && !renderer.xr.isPresenting;
function zoomVerso(nuovo, cx = null, cy = null) {
  if (!ingrandibile()) return;
  const z0 = obiettivo.zoom, z1 = tra(nuovo, ZOOM_MIN, ZOOM_MAX);
  if (cx !== null) {  // il punto sotto le dita resta sotto le dita
    const mira = miraDi(obiettivo.px, obiettivo.py);
    const p = versoSchermo(cx, cy).ray.intersectPlane(new THREE.Plane().setFromNormalAndCoplanarPoint(assi.avanti, mira), new THREE.Vector3());
    if (p) {
      const d = p.sub(mira), f = 1 - z0 / z1;
      obiettivo.px += d.dot(assi.destra) * f; obiettivo.py += d.dot(assi.su) * f;
    }
  }
  obiettivo.zoom = z1;
  if (z1 <= 1.02 && z1 < z0) { obiettivo.px *= 0.6; obiettivo.py *= 0.6; }  // allontanandosi torna piano al centro
  vistaAdattata = false;
  limitaVista(); mostraZoom();
}
function sposta(dxPixel, dyPixel) {  // due dita che scorrono: la vista si sposta (la figura segue le dita)
  if (!ingrandibile()) return;
  const metriPerPixel = 2 * base.pos.distanceTo(base.mira) / obiettivo.zoom * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) / tela.clientHeight;
  obiettivo.px -= dxPixel * metriPerPixel; obiettivo.py += dyPixel * metriPerPixel;
  if (dxPixel || dyPixel) vistaAdattata = false;
  limitaVista();
}
function limitaVista() {
  const piu = vista === 'banco' ? 1.4 : 0, largo = 1.2 + obiettivo.zoom * 0.1 + piu;  // sul banco i pezzi possono andare lontano
  obiettivo.px = tra(obiettivo.px, -largo, largo); obiettivo.py = tra(obiettivo.py, -1.1 - piu, 1.2 + piu);
}
function resetVista() { obiettivo.zoom = 1; obiettivo.px = 0; obiettivo.py = 0; vistaAdattata = false; mostraZoom(); }
function mostraZoom() {
  const z = obiettivo.zoom;
  $('#z-val').textContent = `×${z < 9.95 ? z.toFixed(1).replace('.0', '') : Math.round(z)}`;
  $('#z-reset').hidden = Math.abs(z - 1) < 0.03 && Math.hypot(obiettivo.px, obiettivo.py) < 0.02;
  $('#zoom').classList.toggle('spento', !ingrandibile());
}
function inquadraPezzo(pz) {  // avvicina la vista a un pezzo del banco, abbastanza da riempire mezzo schermo
  if (!pz || !ingrandibile()) return;
  const centro = pz.gruppo.getWorldPosition(new THREE.Vector3()).sub(base.mira);
  const alto0 = 2 * base.pos.distanceTo(base.mira) * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
  const r = Math.max(pz.raggio * pz.s * mondo.scale.x, 0.02);
  obiettivo.zoom = tra(alto0 * 0.45 / (2 * r), 1, ZOOM_MAX);
  obiettivo.px = centro.dot(assi.destra); obiettivo.py = centro.dot(assi.su);
  vistaAdattata = false;
  limitaVista(); mostraZoom();
}
$('#z-piu').onclick = () => zoomVerso(obiettivo.zoom * 1.5);
$('#z-meno').onclick = () => zoomVerso(obiettivo.zoom / 1.5);
$('#z-reset').onclick = () => resetVista();

// --- Il banco di montaggio («🧩 Componi») ----------------------------------------------------------------------------
// i pezzi veri del modello, ognuno un oggetto suo: si prendono e si spostano col dito (o con le dita a pinza davanti
// alla fotocamera), si allontanano tra loro (vista esplosa), si smontano tutti e si rimontano come un puzzle (vicino al
// suo posto il pezzo ci scatta da solo), si girano, si ingrandiscono, si nascondono; si aggiungono pezzi di altri
// modelli e la composizione si salva (qui, e nel PC anche come file 3D vero nella cartella degli ologrammi)
const banco = new THREE.Group(); figura.add(banco);
const pezziBanco = [];
const MAX_BANCO = TELEFONO ? 30 : 48, SCATTO = 0.15;
const centroBanco = new THREE.Vector3(0, ALTEZZA / 2, 0);
let scelto = null, puzzle = false, soloUno = null, trascinato = null, forzaEsploso = 1;
let smontaggio = null, tempoStudio = 0;  // come si smonta davvero: { pezzi, base, passi: [[pezzi]] } (vedi studiaIlBanco)
let guida = null;  // 🪜 passo passo: { passi, n (quanti ne ha fatti), ora (i pezzi di questo passo), fatti, auto, timer }
const tmpB = new THREE.Vector3(), tmpD = new THREE.Vector3(), tmpQ = new THREE.Quaternion(), tmpQ2 = new THREE.Quaternion();
// 💠 in fila: i pezzi uno accanto all'altro, ognuno sulla sua base luminosa, e quello al centro più grande che gira
// (come gli espositori degli ologrammi veri). Si scorre col dito, con le frecce o con la mano aperta di lato
let fila = false, filaCentro = 0, filaTocco = null;
const basette = new THREE.Group(); banco.add(basette);
let modoDito = 'sposta';  // cosa fa il dito su un pezzo: lo sposta, lo ruota, lo porta avanti e indietro
const storia = [];  // per ↶ Annulla: com'erano i pezzi prima di ogni mossa
let fantasma = null;  // il contorno del posto giusto, mentre si sposta un pezzo da rimontare
const materialeFantasma = new THREE.LineBasicMaterial({ color: 0x67e8f9, transparent: true, opacity: 0.3, depthWrite: false });
const materialeFantasmaPunti = new THREE.PointsMaterial({ color: 0x67e8f9, size: 0.012, transparent: true, opacity: 0.35, depthWrite: false });
const vibra = (ms) => {  // solo dopo un tocco vero sulla pagina (prima il browser non lo permette)
  if (TELEFONO && navigator.userActivation?.hasBeenActive !== false) try { navigator.vibrate?.(ms); } catch { /* il telefono non vibra */ }
};

function areaDi(geo) {
  const p = geo.getAttribute('position').array, a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3();
  let s = 0;
  for (let i = 0; i + 8 < p.length; i += 9) {
    a.fromArray(p, i); b.fromArray(p, i + 3).sub(a); c.fromArray(p, i + 6).sub(a);
    s += b.cross(c).length() / 2;
  }
  return s;
}
function nuovoPezzoBanco(nome, geoModello, { fonte = 'base', indice = -1, aggiunto = false, punti = 2000, colore = '' } = {}) {
  const geo = geoModello.clone();
  geo.computeBoundingBox();
  const c = geo.boundingBox.getCenter(new THREE.Vector3());
  geo.translate(-c.x, -c.y, -c.z);  // ogni pezzo gira e cresce attorno al suo centro
  geo.computeBoundingSphere();
  const mat = { punti: materiale.clone(), linee: materialeLinee.clone(), pelle: materialePelle.clone() };
  for (const m of Object.values(mat)) { m.uniforms.quota.value = c.y; m.uniforms.scelta.value = 0; }
  mat.punti.uniforms.esplosione.value = 0; mat.punti.uniforms.sciame.value = 0;
  const parti = { sup: new THREE.Points(campionaSuperficie(geo, punti), mat.punti) };
  const e = spigoli(geo);
  if (e) {
    parti.linee = new THREE.LineSegments(e, mat.linee);
    parti.bordi = new THREE.Points(campionaSpigoli(e, Math.max(200, Math.round(punti * PUNTI_BORDI / PUNTI))), mat.punti);
  }
  const gp = geometriaPelle(geo);
  if (gp) { parti.pelle = new THREE.Mesh(gp, mat.pelle); parti.ombra = ombraDi(gp); }
  mat.pelle.uniforms.comparsa.value = 1.15; mat.pelle.uniforms.righe.value = STILI[stile].righe ? 1 : 0;
  mat.pelle.uniforms.dipinta.value = dipinta(parti.pelle);
  mat.pelle.uniforms.centro.value.set(0, 0, 0); mat.pelle.uniforms.ampiezza.value = Math.max(geo.boundingSphere.radius, 0.05);
  const pieno = !!STILI[stile].righe && !!parti.pelle, lin = STILI[stile].linee && !!parti.linee;
  parti.sup.visible = !lin && !pieno;
  if (parti.linee) { parti.linee.visible = lin || pieno; parti.bordi.visible = lin; }
  if (parti.ombra) parti.ombra.visible = pieno;
  const gruppo = new THREE.Group();
  for (const o of Object.values(parti)) { o.frustumCulled = false; gruppo.add(o); }
  gruppo.position.copy(c);
  banco.add(gruppo);
  const pz = { nome, fonte, indice, aggiunto, geo, gruppo, parti, mat, raggio: geo.boundingSphere.radius, casa: c.clone(),
               posto: c.clone(), rot: new THREE.Quaternion(), s: 1, nascosto: false, aPosto: true, luce: 0, colore };
  if (colore) coloraPezzo(pz);
  pezziBanco.push(pz);
  return pz;
}
function liberaPezzo(pz) {
  banco.remove(pz.gruppo);
  for (const o of Object.values(pz.parti)) if (o.geometry !== pz.geo) o.geometry.dispose();
  pz.geo.dispose();
  for (const m of Object.values(pz.mat)) m.dispose();
}
function svuotaBanco() {
  chiudiGuida(); clearTimeout(tempoStudio); smontaggio = null; nomeInVolo(null);
  if (pezziBanco.some((p) => p.mano)) posaTutto();
  togliFantasma();
  fila = false; filaTocco = null; togliBasette();
  metroPrimo = null; metro.lascia(); metro.passa(capoSulModello);
  pezziBanco.forEach(liberaPezzo); pezziBanco.length = 0;
  scelto = null; soloUno = null; trascinato = null; puzzle = false; pesi = null;
  storia.forEach(dimentica); storia.length = 0; aggiornaAnnulla(); impostaModoDito('sposta', false);
  if (taglio) impostaTaglio(false);
}
const puntiPer = (geo, totale) => Math.max(300, Math.round(PUNTI * areaDi(geo) / Math.max(totale, 1e-9)));
function apriBanco({ fermo = false } = {}) {  // fermo: aperto prendendo un pezzo con la mano, resta girato e montato com'è
  if (!modello) return;
  if (indossa) { indossa = ''; posaIndossa.pronta = false; }
  robot = false;
  if (vista === 'parete') { svuotaParete(); $('#aiuto').style.opacity = 0; }
  if (vista === 'pezzo') { costruisciFigura(modello.geometria); $('#nome').textContent = modello.nome; }
  svuotaBanco();
  vista = 'banco'; presa = -1; giro = false; segna('#b-giro', false);
  // di fronte: i pezzi si aprono verso destra e sinistra, e quelli aggiunti stanno a destra
  if (!fermo) drizza(0.12, Math.round(obiettivo.ry / PIENO) * PIENO);
  if (obiettivo.esplosione) esplodi(false);
  if (obiettivo.sciame) sciame(false);
  const totale = modello.pezzi.reduce((s, p) => s + areaDi(p.geometria), 0);
  modello.pezzi.forEach((p, i) => nuovoPezzoBanco(p.nome, p.geometria, { indice: i, punti: puntiPer(p.geometria, totale), colore: p.colore }));
  metro.passa(capoSulPezzo);
  modello.geometria.computeBoundingBox(); modello.geometria.boundingBox.getCenter(centroBanco);
  stato.esploso = 0; obiettivo.esploso = 0;
  // si apre allontanando i pezzi; le cose costruite da Morgana (una molecola…) intere: la forma si guarda prima di smontarla
  studiaIlBanco(fermo);
  if (modello.pezzi.length > 1 && !fermo) vistaEsplosa(!modello.suoi);
  scegli(null);
  aggiornaVisibilita(); aggiornaTasti();
  if (fermo) return;
  suggerisci(modello.suoi && modello.pezzi.length > 1 ? 'Tocca un pezzo per sapere cos\'è, trascinalo per staccarlo. 💥 Esploso li separa tutti, 🪜 Passo passo te li presenta uno a uno.'
    : modello.pezzi.length > 1
    ? (TELEFONO ? 'Tocca un pezzo per sapere cos\'è, trascinalo per spostarlo; con due dita lo giri e lo ingrandisci. 🪜 Passo passo ti fa vedere come si smonta.'
                : 'Clic su un pezzo per sapere cos\'è; trascinalo per spostarlo, col tasto destro lo giri, con la rotellina mentre lo tieni lo avvicini. 🪜 Passo passo ti fa vedere come si smonta.')
    : 'È un pezzo unico: 🪄 Dividi trova da sola dove si stacca e ne fa pezzi veri; ✂️ Taglia dove vuoi tu; ➕ aggiungi pezzi di altri modelli.', 9);
}
function chiudiBanco() {
  if (vista !== 'banco') return;
  svuotaBanco(); chiudiFogli();
  vista = 'intero'; obiettivo.esploso = 0; stato.esploso = 0;
  if (vistaAdattata) resetVista();
  stato.esplosione = 1; obiettivo.esplosione = 0;  // il modello intero si riforma dalle particelle
  if (modello) $('#nome').textContent = modello.nome;
  scegli(null); aggiornaVisibilita(); aggiornaTasti();
}
// di quanto la vista esplosa allontana il pezzo: via dal centro del modello, un po' in alto o in basso; i pezzi uno
// dentro l'altro (attorno allo stesso asse) si aprono anche di lato, a ventaglio, così non restano sovrapposti
// Con lo smontaggio studiato (smontaggio.js) ognuno esce dalla sua parte vera, e nell'ordine: prima quelli fuori
function quantoFuori(pz) {
  if (guida) return guida.fatti.has(pz) ? 1 : 0;
  const passi = smontaggio?.passi.length || 0;
  return pz.fuori && passi > 1 ? tra(stato.esploso * 1.7 - pz.nota.passo / (passi - 1) * 0.7, 0, 1) : stato.esploso;
}
function spostamentoEsploso(pz, v = tmpD) {
  v.set(0, 0, 0);
  const quanto = pz.aggiunto ? 0 : quantoFuori(pz);
  if (quanto < 0.001) return v;
  if (pz.fuori) {
    v.copy(pz.fuori);
    if (guida && pz.nota.verso >= 0) for (let a = 0; a < 3; a++) if (a !== pz.nota.verso >> 1) v.setComponent(a, 0);  // tolto da solo: va dritto
    return v.multiplyScalar(quanto * forzaEsploso);
  }
  v.subVectors(pz.casa, centroBanco).multiplyScalar(0.55);
  v.y += Math.sign(v.y) * 0.05;
  const lato = Math.hypot(pz.casa.x - centroBanco.x, pz.casa.z - centroBanco.z), stretti = Math.max(0, 0.3 - lato);
  if (stretti > 0 && pezziBanco.length > 2) {
    const a = pz.indice * 2.39996 + 0.6;
    v.x += Math.cos(a) * stretti * 2.2; v.z += Math.sin(a) * stretti * 1.1;
  }
  return v.multiplyScalar(quanto * forzaEsploso);
}
function animaBanco(dt, t) {
  const k = Math.min(1, dt * 10), centro = fila ? centroFila() : null, righe = !!STILI[stile].righe;
  if (trascinato?.mosso && !trascinato.mano && !trascinato.due && trascinato.modo === 'sposta') bordoTrascina(dt);
  if (pesi) animaPeso(dt);
  for (const pz of pezziBanco) {
    // in fila il pezzo ha un posto, una misura e un giro suoi (quelli della composizione restano com'erano)
    const inFila = fila && pz.postoFila && !pz.nascosto;
    if (inFila) pz.giroFila = pz === centro ? pz.giroFila + dt * 0.7 : pz.giroFila + (0.55 - pz.giroFila) * Math.min(1, dt * 3);
    const cade = pesi && pz.corpo && !pz.mano && !pz.nelVisore && !(trascinato?.pz === pz && trascinato.mosso);  // dove sta lo dice il suo peso
    if (cade || pz.nelVisore) { /* già al suo posto */ }
    else if (pz.mano) {  // tenuto davanti alla telecamera: va dove sta andando la mano
      const s = pz.mano.scia, ora = performance.now(); tmpB.copy(pz.mano.meta);
      if (s && !pz.mano.sfila) { tmpB.x += s.dove('x', ora); tmpB.y += s.dove('y', ora); tmpB.z += s.dove('z', ora); }
      pz.gruppo.position.lerp(tmpB, 1 - Math.exp(-dt * 34));
    }
    else if (pz !== trascinato?.pz) pz.gruppo.position.lerp(inFila ? pz.postoFila : tmpB.copy(pz.posto).add(spostamentoEsploso(pz)), k);
    const kp = pz.mano || pz === trascinato?.pz ? Math.min(1, dt * 24) : k;  // il pezzo in mano segue subito le dita
    if (!cade && !pz.nelVisore) pz.gruppo.quaternion.slerp(inFila ? tmpQ.copy(pz.rot).premultiply(tmpQ2.setFromAxisAngle(SU, pz.giroFila)) : pz.rot, kp);
    const s = pz.s * (inFila ? pz.sFila : 1);
    pz.gruppo.scale.setScalar(pz.gruppo.scale.x + (s - pz.gruppo.scale.x) * kp);
    pz.gruppo.visible = !pz.nascosto;
    pz.luce = Math.max(0, pz.luce - dt * 1.6);  // il lampo quando il pezzo scatta al suo posto
    const voluto = guida ? (guida.ora.includes(pz) ? 1 : guida.n ? -0.7 : 0) : scelto ? (pz === scelto ? 1 : -1) : 0, sc = pz.mat.punti.uniforms.scelta.value;
    const nuovo = sc + (Math.max(voluto, pz.luce) - sc) * Math.min(1, dt * 12);
    for (const m of Object.values(pz.mat)) { m.uniforms.tempo.value = t; m.uniforms.scelta.value = nuovo; }
    pz.mat.pelle.uniforms.opacita.value = righe ? 0.9 : opacitaPelle() * 1.4 + 0.03;
    pz.mat.linee.uniforms.opacita.value = dipinta(pz.parti.pelle) ? 0.16 : righe ? 0.5 : 1;  // a righe gli spigoli sono un filo sopra la superficie (a colori, quasi niente: li coprirebbero)
  }
  if (fila) animaBasette(t, centro);
  mirinoPezzo.anima(dt, t);
}

// il mirino attorno al pezzo scelto: un cerchio con le tacche e due archi che girano, sempre rivolto verso chi guarda
// (come le schede rotonde degli ologrammi dei film). Sta sopra a tutto, così non lo copre nessun pezzo
const mirinoPezzo = (() => {
  const g = new THREE.Group(), mats = [];
  const opaco = (o) => {
    const m = new THREE.MeshBasicMaterial({ color: 0x7dd3fc, transparent: true, opacity: 0, blending: THREE.AdditiveBlending,
                                            depthWrite: false, depthTest: false, side: THREE.DoubleSide });
    mats.push([m, o]); return m;
  };
  const ghiera = new THREE.Mesh(new THREE.RingGeometry(0.985, 1, 96), opaco(0.75));
  const archi = new THREE.Group();
  for (const a0 of [0.3, 0.3 + Math.PI]) archi.add(new THREE.Mesh(new THREE.RingGeometry(1.05, 1.085, 48, 1, a0, Math.PI * 0.42), opaco(0.9)));
  const p = [];
  for (let i = 0; i < 72; i++) {
    const a = (i / 72) * Math.PI * 2, l = i % 6 ? 0.04 : 0.09;
    p.push(Math.cos(a) * 0.93, Math.sin(a) * 0.93, 0, Math.cos(a) * (0.93 - l), Math.sin(a) * (0.93 - l), 0);
  }
  const lg = new THREE.BufferGeometry(); lg.setAttribute('position', new THREE.Float32BufferAttribute(p, 3));
  const lm = new THREE.LineBasicMaterial({ color: 0x7dd3fc, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false, depthTest: false });
  mats.push([lm, 0.65]);
  const tacche = new THREE.LineSegments(lg, lm);
  g.add(ghiera, archi, tacche);
  g.traverse((o) => { o.renderOrder = 5; o.frustumCulled = false; });
  g.visible = false;
  banco.add(g);
  let luce = 0, tenue = 1;  // attorno a un pezzo grande il cerchio riempirebbe lo schermo: si vede appena
  const q = new THREE.Quaternion();
  return {
    colora(c) { for (const [m] of mats) m.color.set(c); },
    anima(dt, t) {
      const pz = vista === 'banco' && scelto && !scelto.nascosto ? scelto : null;
      luce += ((pz ? 1 : 0) - luce) * Math.min(1, dt * 7);
      g.visible = luce > 0.02;
      if (pz) tenue = tra(1.5 - pz.raggio * pz.gruppo.scale.x * Math.max(stato.zoom, 0.5) * 1.5, 0.16, 1);
      for (const [m, o] of mats) m.opacity = o * luce * tenue;
      if (!g.visible) return;
      if (pz) {
        g.position.copy(pz.gruppo.position);
        g.scale.setScalar(Math.max(pz.raggio * pz.gruppo.scale.x * 1.22, 0.06) * (1.25 - 0.25 * luce));
      }
      g.quaternion.copy(banco.getWorldQuaternion(q).invert().multiply(camera.quaternion));
      archi.rotation.z = t * 0.9; tacche.rotation.z = -t * 0.22;
    },
  };
})();

// --- 💠 In fila ------------------------------------------------------------------------------------------------------
const PASSO_FILA = 0.62, MISURA_FILA = 0.2, ALTO_FILA = 0.5;  // tra un posto e l'altro, il raggio di un pezzo, l'altezza delle basi
const pezziInFila = () => pezziBanco.filter((p) => !p.nascosto);
const centroFila = () => { const l = pezziInFila(); return l[tra(Math.round(filaCentro), 0, l.length - 1)] || null; };
function dispostaFila() {  // dove sta ogni pezzo (filaCentro può essere a metà strada, mentre si scorre)
  const lista = pezziInFila();
  filaCentro = tra(filaCentro, -0.45, Math.max(0, lista.length - 1) + 0.45);
  lista.forEach((pz, i) => {
    const k = i - filaCentro, vicino = Math.max(0, 1 - Math.abs(k)), r = MISURA_FILA * (1 + 0.45 * vicino);
    pz.sFila = r / Math.max(pz.raggio * pz.s, 1e-4);
    pz.giroFila ??= 0.55;
    // un leggero arco: quelli di lato un po' più indietro, così la fila ha profondità
    (pz.postoFila ||= new THREE.Vector3()).set(centroBanco.x + k * PASSO_FILA, ALTO_FILA + r + 0.03 + vicino * 0.06,
                                               centroBanco.z - Math.min(Math.abs(k), 3) * 0.1);
  });
}
// le basi: un anello, le tacche e un disco che brilla, con il nome del pezzo davanti
const geoBase = {
  anello: new THREE.RingGeometry(0.93, 1, 64), dentro: new THREE.RingGeometry(0.6, 0.62, 64), disco: new THREE.CircleGeometry(0.98, 48),
  tacche: (() => {
    const p = [];
    for (let i = 0; i < 48; i++) {
      const a = (i / 48) * Math.PI * 2, l = i % 4 ? 0.06 : 0.13;
      p.push(Math.cos(a) * 1.04, 0, Math.sin(a) * 1.04, Math.cos(a) * (1.04 + l), 0, Math.sin(a) * (1.04 + l));
    }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3));
    return g;
  })(),
};
function nuovaBase(pz) {
  const col = STILI[stile].anelli[0], add = { transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide };
  const mats = [new THREE.MeshBasicMaterial({ color: col, opacity: 0.8, ...add }), new THREE.MeshBasicMaterial({ color: col, opacity: 0.5, ...add }),
                new THREE.MeshBasicMaterial({ color: col, map: disco.material.map, opacity: 0.9, ...add }),
                new THREE.LineBasicMaterial({ color: col, opacity: 0.6, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false })];
  const g = new THREE.Group(), piano = new THREE.Group();
  piano.add(new THREE.Mesh(geoBase.anello, mats[0]), new THREE.Mesh(geoBase.dentro, mats[1]), new THREE.Mesh(geoBase.disco, mats[2]));
  piano.children.forEach((m) => { m.rotation.x = -Math.PI / 2; });
  const tacche = new THREE.LineSegments(geoBase.tacche, mats[3]);
  const nome = etichetta(pz.nome);
  g.add(piano, tacche, nome);
  g.traverse((o) => { o.frustumCulled = false; });
  g.userData = { pz, mats, nome, tacche, opacita: mats.map((m) => m.opacity) };
  return g;
}
function costruisciBasette() {
  togliBasette();
  for (const pz of pezziInFila()) basette.add(nuovaBase(pz));
}
function togliBasette() {
  for (const g of [...basette.children]) {
    g.userData.mats.forEach((m) => m.dispose());
    g.userData.nome.material.map.dispose(); g.userData.nome.material.dispose();
    basette.remove(g);
  }
}
function coloraBasette() {
  const c = STILI[stile].anelli[0];
  for (const g of basette.children) { g.userData.mats.forEach((m) => m.color.set(c)); g.userData.nome.material.color.set(c); }
}
function animaBasette(t, centro) {
  for (const g of basette.children) {
    const pz = g.userData.pz, r = pz.raggio * pz.gruppo.scale.x, su = pz === centro ? 1 : 0;
    g.visible = !pz.nascosto;
    g.position.set(pz.gruppo.position.x, ALTO_FILA, pz.gruppo.position.z);
    g.scale.setScalar(r * 1.15);
    g.userData.tacche.rotation.y = t * (su ? 0.5 : 0.15);
    g.userData.mats.forEach((m, i) => { m.opacity = g.userData.opacita[i] * (0.45 + 0.55 * su); });
    const nome = g.userData.nome, largo = 0.5 / (r * 1.15);
    nome.scale.set(largo, largo * nome.userData.forma, 1);
    nome.position.set(0, -0.22 / (r * 1.15), 0.9);
    nome.material.opacity = 0.5 + 0.5 * su;
  }
}
function inquadraFila() {  // si vedono il pezzo al centro e i vicini (uno per parte sul telefono in verticale, due se no)
  if (!ingrandibile()) return;
  const vicini = camera.aspect < 1 ? 1 : 2, posa = posaFigura(obiettivo);
  let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
  for (const [x, y] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) {
    const c = new THREE.Vector3(centroBanco.x + x * (vicini * PASSO_FILA + MISURA_FILA), y < 0 ? ALTO_FILA - 0.2 : ALTO_FILA + MISURA_FILA * 2.9 + 0.12, centroBanco.z)
      .applyQuaternion(posa.q).add(posa.p).multiplyScalar(mondo.scale.x).add(mondo.position).sub(base.mira);
    const px = c.dot(assi.destra), py = c.dot(assi.su);
    x0 = Math.min(x0, px); x1 = Math.max(x1, px); y0 = Math.min(y0, py); y1 = Math.max(y1, py);
  }
  inquadraIntervallo(x0, x1, y0, y1);
}
function impostaFila(si = !fila) {
  if (vista !== 'banco') return;
  if (si) senzaPeso();
  if (si && pezziInFila().length < 2) { suggerisci('💠 Con un pezzo solo non c\'è una fila: ✂️ taglialo in pezzi o ➕ aggiungine altri.', 7); return; }
  if (si === fila) return;
  if (si) {
    chiudiGuida();
    if (taglio) impostaTaglio(false);
    if (trascinato) finisciTrascina();
    const i = scelto ? pezziInFila().indexOf(scelto) : -1;
    fila = true; filaCentro = i >= 0 ? i : 0;
    obiettivo.esploso = 0;  // uscendo dalla fila i pezzi tornano dov'erano, montati
    for (const pz of pezziBanco) pz.giroFila = 0.55;
    dispostaFila(); costruisciBasette(); scegli(centroFila()); inquadraFila();
    suggerisci(TELEFONO ? '💠 I pezzi in fila: scorri col dito di lato, tocca un pezzo per portarlo al centro. 🧲 per rimontarlo.'
      : '💠 I pezzi in fila: trascina di lato (o le frecce ← →), clic su un pezzo per portarlo al centro. Con ✋ Gesti: la mano aperta di lato scorre, ☝ indica un pezzo per sceglierlo. 🧲 per rimontarlo.', 10);
  } else {
    fila = false; filaTocco = null; togliBasette();
    if (vistaAdattata) inquadraBanco();
  }
  aggiornaVisibilita(); aggiornaTasti();
}
function scorriFila(verso) {
  const prima = centroFila();
  filaCentro = tra(Math.round(filaCentro) + verso, 0, pezziInFila().length - 1);
  dispostaFila();
  const ora = centroFila();
  if (ora !== prima) { scegli(ora); vibra(8); }
}
function centraInFila(pz) {
  const i = pezziInFila().indexOf(pz);
  if (i < 0) return;
  filaCentro = i; dispostaFila(); scegli(pz); pz.luce = 1; vibra(12);
}
function rifaiFila() { if (fila) { dispostaFila(); costruisciBasette(); if (!centroFila()) impostaFila(false); else scegli(centroFila()); } }
function pixelPerPosto() {  // quanti pixel tra un posto della fila e il successivo (per scorrere seguendo il dito)
  const a = sulloSchermo(banco.localToWorld(new THREE.Vector3(centroBanco.x, ALTO_FILA, centroBanco.z)));
  const b = sulloSchermo(banco.localToWorld(new THREE.Vector3(centroBanco.x + PASSO_FILA, ALTO_FILA, centroBanco.z)));
  return Math.max(Math.hypot(b.x - a.x, b.y - a.y), 30);
}

// scegliere, trovare sotto il dito, trascinare
function scegli(pz) {
  scelto = pz;
  const s = $('#scheda');
  s.hidden = !pz || !!guida;
  if (!pz) return;
  riempiScheda(pz);
  s.querySelector('[data-a="nascondi"] span').textContent = pz.nascosto ? 'Mostra' : 'Nascondi';
  s.querySelector('[data-a="solo"]').classList.toggle('attivo', soloUno === pz);
  s.querySelector('[data-a="togli"]').hidden = !pz.aggiunto;
  for (const a of ['taglia', 'dividi']) s.querySelector(`[data-a="${a}"]`).hidden = pz.aggiunto || pz.fonte !== 'base';
  s.querySelector('[data-a="taglia"]').classList.toggle('attivo', taglio);
  s.querySelector('[data-a="posto"]').hidden = pz.aggiunto;
  s.querySelectorAll('[data-vai]').forEach((b) => { b.hidden = pezziBanco.length < 2; });
  chiediSchede();
}
function toccato(pz) {  // un tocco su un pezzo (o sulla sua etichetta): la sua scheda; passo passo va al suo passo
  if (!guida) { scegli(pz); return; }
  const k = pz ? guida.passi.findIndex((g) => g.includes(pz)) : -1;
  if (k >= 0) vaiAlPasso(k + 1);
}
function altroPezzo(verso) {  // la scheda del pezzo prima o dopo, nell'ordine in cui si smonterebbero
  const l = [...(smontaggio?.passi.flat() || []), ...pezziBanco].filter((p, i, t) => !p.nascosto && pezziBanco.includes(p) && t.indexOf(p) === i);
  if (!l.length) return;
  const pz = l[(l.indexOf(scelto) + verso + l.length * 2) % l.length] || l[0];
  scegli(pz); pz.luce = 1;
  if (obiettivo.zoom > 1.8 && !vistaAdattata) inquadraPezzo(pz);
}

// --- Come si smonta davvero ----------------------------------------------------------------------------------------------
// Aprendo il banco (e dopo ogni taglio) si studia la forma dei pezzi: da che parte esce ognuno senza passare attraverso gli
// altri, che cosa va tolto prima, chi si tocca, quali sono uguali (vedi smontaggio.js). Lo usano la vista esplosa, il pezzo
// che si sfila, il passo passo e la scheda. Le cose costruite da Morgana (una molecola…) non si smontano: si presentano
const senzaNumero = (n) => String(n || '').replace(/\s+\d+(-\d+)?$/, '').trim();
const LIMITE_STUDIO = TELEFONO ? 500000 : 3000000;
function studiaIlBanco(subito = false) {
  clearTimeout(tempoStudio); smontaggio = null;
  const mio = modello, suoi = pezziBanco.filter((p) => !p.aggiunto), tot = suoi.reduce((s, p) => s + triangoli(p.geo), 0);
  for (const pz of suoi) { pz.fuori = null; pz.nota = null; }
  if (!mio || suoi.length < 2 || tot > LIMITE_STUDIO) return;
  const studia = () => {
    if (modello !== mio || suoi.some((p) => !pezziBanco.includes(p))) return;
    try {
      const note = suoi.map((p) => (mio.componenti && mio.pezzi[p.indice].scheda) || {});  // progettato a componenti: si sa già come esce
      const e = studiaSmontaggio(suoi.map((p) => mio.pezzi[p.indice].geometria.getAttribute('position').array), { alto: ALTEZZA,
        esce: note.map((s) => ({ destra: 0, sinistra: 1, sopra: 2, sotto: 3, davanti: 4, dietro: 5 }[s.esce] ?? -1)),
        dopo: note.map((s) => (Array.isArray(s.dopo) ? suoi.flatMap((q, j) => (s.dopo.includes(senzaNumero(q.nome).toLowerCase()) ? [j] : [])) : [])) });
      suoi.forEach((pz, i) => { pz.nota = e.pezzi[i]; if (!mio.suoi) pz.fuori = new THREE.Vector3(...e.pezzi[i].fuori); });
      const perNome = new Map(); for (const p of suoi) { const n = nomeBase(p.nome); perNome.set(n, [...(perNome.get(n) || []), p]); }
      smontaggio = { pezzi: suoi, base: suoi[e.base], passi: mio.suoi ? [...perNome.values()] : e.passi.map((g) => g.map((i) => suoi[i])) };
    } catch (err) { console.warn('smontaggio', err); return; }
    if (obiettivo.esploso > 0.5 && vistaAdattata) inquadraBanco();
    if (scelto) riempiScheda(scelto);
  };
  if (subito || tot < 60000) studia(); else tempoStudio = setTimeout(studia, 80);  // prima si vede il banco
}

// 🪜 Passo passo: un pezzo alla volta, nell'ordine vero, con quello che c'è da sapere. A ritroso è come si rimonta
let vocePassi = leggiL('ologramma_voce_passi') !== 'no';
function apriGuida() {
  if (!modello || guida) return;
  if (vista !== 'banco') apriBanco({ fermo: true });
  if (pezziBanco.filter((p) => !p.aggiunto).length < 2) { suggerisci('È un pezzo solo: 🪄 Dividi trova da sola dove si stacca, poi lo smontiamo passo passo.', 7); return; }
  if (fila) impostaFila(false);
  if (taglio) impostaTaglio(false);
  rimonta();
  if (!smontaggio) studiaIlBanco(true);
  if (!smontaggio) { suggerisci('Questo modello è troppo fitto per studiarlo qui: 💥 Esploso separa comunque i pezzi.', 7); return; }
  guida = { passi: smontaggio.passi, n: 0, ora: [], fatti: new Set(), auto: false, timer: 0 };
  chiudiFogli(); scegli(null);
  $('#aiuto').style.opacity = 0;
  vistaAdattata = true; aggiornaTasti(); vaiAlPasso(0);
}
function chiudiGuida(sistema = false) {
  if (!guida) return;
  clearTimeout(guida.timer); guida = null; zitta();
  $('#guida').hidden = true;
  if (sistema) { scegli(null); if (vistaAdattata) inquadraBanco(0); aggiornaTasti(); }
}
function vaiAlPasso(n) {
  const g = guida;
  if (!g) return;
  const prima = g.n;
  g.n = tra(n, 0, g.passi.length);
  g.ora = g.n ? g.passi[g.n - 1] : [];
  g.fatti = new Set(modello.suoi ? g.ora : g.passi.slice(0, g.n).flat());
  for (const p of g.n >= prima ? g.ora : g.passi[g.n] || []) p.luce = 1;  // si accende quello che si muove
  if (g.n !== prima) vibra(10);
  scegli(g.ora[0] || null); chiediSchede(); scriviGuida();
  if (vistaAdattata) inquadraBanco(0);  // la vista si allarga man mano che i pezzi escono
  if (vocePassi && (g.n || prima)) racconta(paroleDelPasso()); else if (vocePassi) racconta(`${g.passi.length} passi. Tocca avanti e cominciamo.`);
}
const unSoloVerso = (g) => (g.every((p) => p.nota?.verso === g[0]?.nota?.verso) ? versoAParole(g[0]?.nota?.verso) : '');
function scriviGuida() {
  const g = guida, tot = g.passi.length, [p] = g.ora, d = p && datiDi(p), t = modello.schedaTutto;
  const quale = p ? (g.ora.length > 1 && /\d-\d+$/.test(p.nome) ? g.ora.map((q) => `«${q.nome}»`).join(' e ') : g.ora.length > 1 && !nomeVago(p.nome) ? `${g.ora.length} «${nomeBase(p.nome)}»` : g.ora.length > 1 ? `${g.ora.length} pezzi uguali` : `«${p.nome}»`) : '';
  $('#g-conto').textContent = g.n ? `Passo ${g.n} di ${tot}` : `${tot} passi`;
  $('#g-nome').textContent = !p ? 'Tutto montato' : modello.suoi ? quale.replace(/[«»]/g, '') : `Togli ${quale} ${p.nota?.forzato ? '' : unSoloVerso(g.ora)}`.trim();
  $('#g-testo').textContent = (p ? [d.funzione, d.scheda?.smontaggio, !d.scheda?.smontaggio && d.scheda?.fissaggio, d.scheda?.attenzione && `⚠️ ${d.scheda.attenzione}`,
    p.nota?.forzato && !modello.suoi ? 'Nel disegno è incastrato (o fuso) con gli altri: qui lo stacco lo stesso.' : '', g.n === tot && !modello.suoi && smontaggio?.base ? `Resta «${smontaggio.base.nome}», che regge tutto. ◀ per rimontarlo.` : '']
    : [modello.suoi ? 'Ti presento i pezzi uno alla volta.' : 'Ti faccio vedere in che ordine si smonta. Tornando indietro, è l\'ordine per rimontarlo.', t?.attrezzi && `🧰 ${t.attrezzi}`, t?.consiglio && `💡 ${t.consiglio}`])
    .filter(Boolean).map((x) => String(x).trim().replace(/([^.!?…])$/, '$1.')).join(' ');
  $('#g-riempi').style.width = `${(g.n / Math.max(tot, 1)) * 100}%`;
  $('#g-prima').disabled = !g.n; $('#g-dopo').disabled = g.n >= tot;
  $('#g-prima').textContent = modello.suoi ? '◀ Prima' : '◀ Rimetti'; $('#g-dopo').textContent = modello.suoi ? 'Dopo ▶' : g.n ? 'Togli ▶' : 'Comincia ▶';
  $('#g-auto').textContent = g.auto ? '⏸ Ferma' : '⏵ Da solo'; $('#g-voce').textContent = vocePassi ? '🔊' : '🔇';
}
function paroleDelPasso() {
  const g = guida, [p] = g.ora;
  if (!p) return 'Tutto montato.';
  const d = datiDi(p), via = modello.suoi || p.nota?.forzato ? '' : unSoloVerso(g.ora), nome = nomeVago(p.nome) ? p.nome : nomeBase(p.nome);
  return [`Passo ${g.n}: ${nome}${g.ora.length > 1 ? `, ${g.ora.length} pezzi` : ''}${via ? `, ${via}` : ''}`, d.scheda?.smontaggio || d.funzione, d.scheda?.attenzione && `Attenzione: ${d.scheda.attenzione}`,
    g.n === g.passi.length && !modello.suoi ? 'E questo era l\'ultimo' : ''].filter(Boolean).map((x) => x.trim().replace(/[.;,\s]+$/, '') + '.').join(' ');
}
function guidaDaSola(si = !guida?.auto) {
  const g = guida;
  if (!g) return;
  clearTimeout(g.timer); g.auto = si;
  const avanti = () => {
    if (guida !== g || !g.auto) return;
    if (g.n >= g.passi.length) { guidaDaSola(false); return; }
    vaiAlPasso(g.n + 1);
    g.timer = setTimeout(avanti, vocePassi && pcRaggiunto ? 2200 + paroleDelPasso().length * 68 : 2800);  // il tempo di vederlo (e di sentirlo)
  };
  if (si) { if (g.n >= g.passi.length) vaiAlPasso(0); avanti(); }
  scriviGuida();
}
$('#g-prima').onclick = () => { guidaDaSola(false); vaiAlPasso(guida.n - 1); };
$('#g-dopo').onclick = () => { guidaDaSola(false); vaiAlPasso(guida.n + 1); };
$('#g-auto').onclick = () => guidaDaSola();
$('#g-chiudi').onclick = () => chiudiGuida(true);
$('#g-voce').onclick = () => { vocePassi = !vocePassi; salvaL('ologramma_voce_passi', vocePassi ? 'si' : 'no'); if (vocePassi) racconta(paroleDelPasso()); else zitta(); scriviGuida(); };

// --- Le informazioni dei componenti ---------------------------------------------------------------------------------------
// Misure, volume, peso, chi tocca e come esce si calcolano qui, dalla forma. Materiale probabile, fissaggio, come funziona e a
// che cosa stare attenti li scrive il PC una volta sola per modello, dai nomi dei pezzi (e li conserva): sono stime, e si dice
const schedaDi = (nome) => modello?.schede?.get(nomeBase(nome).toLowerCase()) || null;
function datiDelPezzo(p) {
  const mm = misureVere(p);
  p.cm3 ??= mm ? volumeVero(p.geometria.getAttribute('position').array, modello.fattore / mmPerUnita()) : 0;
  const unico = modello.pezzi.length === 1, t = unico ? modello.schedaTutto : null;
  return { nome: p.nome, funzione: p.funzione || '', mm, cm3: p.cm3, nota: null, nomi: [], scheda: schedaDi(p.nome), suoi: !!modello.suoi, parti: t?.parti || [], attrezzi: t?.attrezzi || '', unico };
}
function datiDi(pz) {
  const p = (!pz.aggiunto || pz.fonte === 'base') ? modello?.pezzi[pz.indice] : null;
  if (!p) return { nome: pz.nome, funzione: '', mm: null, cm3: 0, nota: null, nomi: [], scheda: null, suoi: false };
  return { ...datiDelPezzo(p), nota: pz.aggiunto ? null : pz.nota, nomi: smontaggio?.pezzi.map((x) => x.nome) || [] };
}
const righeHtml = (d) => righePezzo(d).map(([i, t, x]) => `<div><i>${i}</i><span><b>${sicuro(t)}</b> ${sicuro(x)}</span></div>`).join('') + (d.scheda ? '<small>Materiale, montaggio e pesi sono stime dalla forma e dal nome: su un oggetto vero controlla il manuale.</small>' : '');
function riempiScheda(pz) {
  const d = datiDi(pz);
  $('#s-nome').textContent = pz.nome + (pz.aggiunto && pz.fonte !== 'base' && pz.fonte?.nome ? ` · da ${pz.fonte.nome}` : '');
  $('#s-funzione').textContent = d.funzione;
  const chip = [d.mm && `📏 ${d.mm.map(formatoMm).join(' × ')}`, d.cm3 && inVolume(d.cm3) && `🧊 ${inVolume(d.cm3)}`, d.nota?.uguali.length && !d.suoi && `×${d.nota.uguali.length + 1} uguali`, modello.chiedo && !d.scheda && '🔎 cerco materiale e montaggio…'];
  $('#s-dati').innerHTML = chip.filter(Boolean).map((x) => `<span>${sicuro(x)}</span>`).join('');
  $('#s-righe').innerHTML = righeHtml(d);
  mostraInfo();
}
let infoAperta = (leggiL('ologramma_info') || (TELEFONO ? 'no' : 'si')) === 'si';
function mostraInfo() {
  const c = !!$('#s-righe').firstChild;
  $('#s-righe').hidden = !infoAperta || !c; $('#s-info').hidden = !c; segna('#s-info', infoAperta);
}
$('#s-info').onclick = () => { infoAperta = !infoAperta; salvaL('ologramma_info', infoAperta ? 'si' : 'no'); mostraInfo(); };
$('#s-voce').onclick = () => raccontaPezzo();
$('#ip-voce').onclick = () => raccontaPezzo();
$('#s-altro').onclick = () => { const a = $('#s-attrezzi'); a.hidden = !a.hidden; segna('#s-altro', !a.hidden); };
document.querySelectorAll('#scheda [data-vai]').forEach((b) => { b.onclick = () => altroPezzo(Number(b.dataset.vai)); });

function chiediSchede() {
  const m = modello;
  if (!m || m.schede || !pcRaggiunto || !m.nomiPronti || performance.now() < (m.riprova || 0)) return m?.chiedo || null;
  if (m.chiedo) return m.chiedo;
  const gruppi = new Map();
  for (const p of m.pezzi) {
    const n = nomeBase(p.nome), k = n.toLowerCase();
    if (nomeVago(p.nome) || (!gruppi.has(k) && gruppi.size >= 24)) continue;
    const g = gruppi.get(k) || { nome: n, funzione: p.funzione || '', quanti: 0, misure: (misureVere(p) || []).map((v) => Math.round(v * 10) / 10) };
    g.quanti++; gruppi.set(k, g);
  }
  if (!gruppi.size) return null;  // nessun nome vero: niente da raccontare senza inventare
  const chiavi = [...gruppi.keys()];
  return (m.chiedo = (async () => {
    let d = null;
    try {
      const r = await fetch('/api/ologramma/schede', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ chiave: chiaveModello(), oggetto: m.oggetto || m.nome.replace(/^📁\s*/, ''), funzione: m.funzione || '', pezzi: [...gruppi.values()] }) });
      d = r.ok ? await r.json() : null;
    } catch { /* senza PC restano le misure */ }
    m.chiedo = null;
    if (!d?.ok) m.riprova = performance.now() + 60000;
    else if (modello === m) {
      m.schede = new Map(d.schede.filter((s) => chiavi[s.n - 1]).map((s) => [chiavi[s.n - 1], s])); m.schedaTutto = d.oggetto || null;
    }
    if (modello !== m) return;
    if (scelto) riempiScheda(scelto);
    if (guida) scriviGuida();
    if (vista === 'pezzo') aggiornaInfo();
  })());
}
// 🔊 lo dice Morgana, con la sua voce: nel PC parla il programma, dal telefono la voce arriva qui
let voceQui = null;
function zitta() {
  if (NEL_PC && parent !== window) parent.postMessage({ tipo: 'racconta', testo: '' }, location.origin);
  if (voceQui) { voceQui.pause(); voceQui = null; }
}
async function racconta(testo) {
  if (!testo) return;
  if (NEL_PC && parent !== window) { parent.postMessage({ tipo: 'racconta', testo }, location.origin); return; }
  zitta();
  if (!pcRaggiunto) return;  // da solo il telefono lo mostra scritto
  const a = voceQui = new Audio();
  try {
    const r = await (await fetch('/api/parla', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ testo }) })).json();
    for (const p of r.audio_parti || []) {
      if (voceQui !== a || !p.url) return;
      a.src = p.url; await a.play();
      await new Promise((fine) => { a.onended = a.onerror = a.onpause = fine; });
    }
  } catch { /* la voce non arriva: resta scritto */ }
}
async function raccontaPezzo(cosa = '') {
  if (!modello) return;
  const pz = vista === 'banco' ? scelto || guida?.ora[0] || null : null, solo = vista === 'pezzo' ? modello.pezzi[pezzoVisto] : null;
  if (pz && !guida && scelto !== pz) scegli(pz);
  const m = modello, dati = () => (pz ? datiDi(pz) : solo ? datiDelPezzo(solo) : null);
  if (cosa && cosa !== 'misure' && !(dati()?.scheda || m.schedaTutto)) {  // chiesto apposta: vale la pena aspettare la risposta
    const attesa = chiediSchede();
    if (attesa) { suggerisci('🔎 Ci penso un attimo…', 4); await attesa; if (modello !== m) return; }
  }
  const d = dati(), t = m.schedaTutto, tutto = { nome: m.oggetto || m.nome.replace(/^📁\s*/, ''), funzione: m.funzione || t?.funzionamento || '', mm: misureVere({ geometria: m.geometria }), nota: null,
    scheda: t && { materiale: t.materiale, funzionamento: t.funzionamento, smontaggio: [t.attrezzi, t.consiglio].filter(Boolean).join('. '), attenzione: t.attenzione }, suoi: true, parti: t?.parti || [] };
  const testo = discorsoPezzo(d || tutto, cosa);
  if (!d || cosa) suggerisci(testo, 4 + testo.length / 18);
  racconta(testo);
}

// 🏷️ I nomi attorno al modello, con il filo che va a ogni pezzo: aperto (💥, 🪜) sul PC si vedono da soli, 🏷️ li accende e li spegne
const etichette = etichettePezzi({ contenitore: $('#hud'), suTocco: (pz) => toccato(pz) });
let nomiSu = leggiL('ologramma_nomi') || 'auto', ultimeEtichette = 0, spazio = null, spazioDa = -1;
const nomiAccesi = () => nomiSu === 'si' || (nomiSu === 'auto' && !TELEFONO && (obiettivo.esploso > 0.5 || !!guida));
function impostaNomi(si = !nomiAccesi()) { nomiSu = si ? 'si' : 'no'; salvaL('ologramma_nomi', nomiSu); segna('#z-nomi', si); }
$('#z-nomi').onclick = () => impostaNomi();
function spazioLibero(t) {  // dove possono stare le etichette, senza coprire la scheda e i tasti (si rimisura ogni tanto)
  if (spazio && t - spazioDa < 0.3) return spazio;
  spazioDa = t;
  const W = innerWidth, H = innerHeight, legge = altezzaLeggenda(), p = [$('#scheda'), $('#guida')].find((x) => !x.hidden)?.getBoundingClientRect();
  spazio = { x0: 10, x1: W - 62, y0: 74 + legge, y1: H - (obiettivo.esploso > 0.05 ? 128 : 100) };
  if (p) { if (schedaDiLato()) { spazio.x0 = p.right + 10; spazio.unLato = W < 1000; } else spazio.y1 = Math.min(spazio.y1, p.top - 20); }
  return spazio;
}
function aggiornaEtichette(t) {
  if (t - ultimeEtichette < 0.03) return;
  ultimeEtichette = t;
  const si = vista === 'banco' && !fila && !taglio && !renderer.xr.isPresenting && nomiAccesi(), pezzi = si ? pezziBanco.filter((p) => !p.nascosto) : [];
  if (pezzi.length < 2) { if (etichette.quante) etichette.togli(); return; }
  const voci = [], gia = new Set();
  for (const pz of pezzi) {
    if (gia.has(pz)) continue;
    // i pezzi uguali al loro posto hanno un'etichetta sola: «Vite ×4»
    const gruppo = pz.aPosto && pz.nota && !pz.aggiunto ? [pz, ...pz.nota.uguali.map((i) => smontaggio?.pezzi[i])].filter((p) => p?.aPosto && !p.nascosto && !gia.has(p) && nomeBase(p.nome) === nomeBase(pz.nome)) : [pz];
    gruppo.forEach((p) => gia.add(p));
    const chi = gruppo.includes(scelto) ? scelto : gruppo[0];
    const s = sulloSchermo(chi.gruppo.localToWorld(tmpB.copy(ancoraDi(chi))));
    voci.push({ id: chi, testo: gruppo.length > 1 ? nomeBase(chi.nome) : chi.nome, quanti: gruppo.length, x: s.x, y: s.y, grande: chi.raggio,
                scelto: guida ? guida.ora.some((p) => gruppo.includes(p)) : chi === scelto, spento: guida ? guida.n && !guida.ora.some((p) => gruppo.includes(p)) : scelto && chi !== scelto });
  }
  voci.sort((a, b) => b.grande - a.grande);
  etichette.aggiorna(voci.slice(0, 26), spazioLibero(t));
}
function ancoraDi(pz) {  // il punto della sua superficie più vicino al centro: un anello ha il centro vuoto
  if (pz.ancora) return pz.ancora;
  const g = pz.parti.sup.geometry.getAttribute('position'), v = new THREE.Vector3(); let meglio = Infinity;
  pz.ancora = new THREE.Vector3();
  for (let i = 0; i < g.count; i += Math.max(1, Math.floor(g.count / 400))) { const d = v.fromBufferAttribute(g, i).lengthSq(); if (d < meglio) { meglio = d; pz.ancora.copy(v); } }
  return pz.ancora;
}
// il cartellino accanto al dito (o al mouse) che passa su un pezzo: come si chiama e a cosa serve
function nomeInVolo(pz, x = 0, y = 0) {
  const el = $('#in-volo');
  if (!pz || pz === scelto) { if (!el.hidden) el.hidden = true; return; }
  const f = datiDi(pz).funzione, testo = `${pz.nome}\n${f}`;
  if (el.dataset.testo !== testo) { el.dataset.testo = testo; el.innerHTML = `<b>${sicuro(pz.nome)}</b>${f ? `<span>${sicuro(f)}</span>` : ''}`; }
  el.hidden = false;
  const w = el.offsetWidth, h = el.offsetHeight;
  el.style.transform = `translate(${tra(x + 26 + w > innerWidth - 8 ? x - w - 26 : x + 26, 8, Math.max(8, innerWidth - w - 8)).toFixed(0)}px, ${tra(y - h - 12, 8, innerHeight - h - 8).toFixed(0)}px)`;
}
// dove lo spazio è poco, quando la scheda si apre (o si chiude) il modello si sposta nello spazio che resta, a dita alzate
const schedaDiLato = () => innerWidth >= 620 && innerHeight >= 330;  // come nella pagina: accanto al modello, non sotto
let altezzaPannelli = 0, tempoVista = 0;
function rifaiVista() {
  if (vista !== 'banco' || !vistaAdattata || fila) return;
  if (trascinato || dita.size || presaInMano()) { tempoVista = setTimeout(rifaiVista, 250); return; }
  inquadraBanco(guida ? 0 : obiettivo.esploso);
}
new ResizeObserver(() => {  // i suggerimenti stanno sopra la scheda (o la guida), qualunque sia la sua altezza
  const alto = Math.max($('#scheda').offsetHeight, $('#guida').offsetHeight, $('#righello').offsetHeight);
  document.body.style.setProperty('--sopra', alto ? `${alto + 8}px` : '0px'); spazio = null;
  document.body.style.setProperty('--accanto', alto && schedaDiLato() ? `${$('#pannelli').offsetWidth + 14}px` : '0px');
  const posto = !schedaDiLato() ? alto : innerWidth < 1100 && alto ? 999 : 0;  // di fianco conta solo se c'è, non quanto è alta
  if (Math.abs(posto - altezzaPannelli) > 24) { altezzaPannelli = posto; clearTimeout(tempoVista); tempoVista = setTimeout(rifaiVista, 160); }
}).observe($('#pannelli'));

function pezzoSotto(cx, cy) {
  const r = versoSchermo(cx, cy);
  let migliore = null, dMin = Infinity;
  banco.updateMatrixWorld(true);
  for (const pz of pezziBanco) {
    if (pz.nascosto) continue;
    let d = Infinity;
    if (pz.parti.pelle) { const h = r.intersectObject(pz.parti.pelle, false)[0]; if (h) d = h.distance; }
    else {
      const sfera = pz.geo.boundingSphere.clone().applyMatrix4(pz.gruppo.matrixWorld), p = r.ray.intersectSphere(sfera, tmpB);
      if (p) d = p.distanceTo(r.ray.origin);
    }
    if (d < dMin) { dMin = d; migliore = pz; }
  }
  if (migliore) return migliore;
  // col dito si sbaglia di poco: vale anche il pezzo il cui centro è a un passo dal tocco
  let vicino = null, pMin = TELEFONO ? 34 : 22;
  for (const pz of pezziBanco) {
    if (pz.nascosto) continue;
    const s = sulloSchermo(pz.gruppo.getWorldPosition(tmpB)), d = Math.hypot(s.x - cx, s.y - cy);
    if (d < pMin) { pMin = d; vicino = pz; }
  }
  return vicino;
}
// lo stesso con la mano, che guarda decine di volte al secondo: cercare tra tutti i triangoli del modello bloccava la
// pagina. Bastano qualche centinaio di punti sparsi sulla superficie di ogni pezzo: quello più vicino all'occhio vince
const raggioMano = new THREE.Ray(), inversa = new THREE.Matrix4(), puntoMano = new THREE.Vector3();
function pezzoSottoMano(cx, cy) {
  const r = versoSchermo(cx, cy).ray;
  let migliore = null, dMin = Infinity;
  banco.updateMatrixWorld(true);
  for (const pz of pezziBanco) {
    if (pz.nascosto) continue;
    raggioMano.copy(r).applyMatrix4(inversa.copy(pz.gruppo.matrixWorld).invert());  // nel pezzo: le sue misure vere
    if (raggioMano.distanceSqToPoint(puntoMano.set(0, 0, 0)) > pz.raggio * pz.raggio) continue;
    const pos = pz.parti.sup.geometry.getAttribute('position').array, n = Math.min(pos.length / 3, 600);
    const vicino = (pz.maglia ||= Math.max(1.5 * Math.sqrt(areaDi(pz.geo) / n), pz.raggio * 0.05)) ** 2;
    const scala = pz.gruppo.scale.x * mondo.scale.x;
    for (let i = 0; i < n; i++) {
      puntoMano.fromArray(pos, i * 3);
      if (raggioMano.distanceSqToPoint(puntoMano) > vicino) continue;
      const d = puntoMano.sub(raggioMano.origin).dot(raggioMano.direction) * scala;
      if (d > 0 && d < dMin) { dMin = d; migliore = pz; }
    }
  }
  return migliore;
}
// dal modello montato il pezzo si sfila: all'inizio scorre solo lungo la sua via d'uscita (quella vera, capita dalla forma: un
// tappo in su, una ruota di lato), come tirarlo fuori dal suo incastro; tirato abbastanza, si stacca e segue la mano dappertutto
function viaDuscita(pz) {
  if (!pz.aPosto || pz.aggiunto || puzzle || fila || stato.esploso >= 0.5 || pezziInFila().length < 2) return null;
  const v = pz.fuori ? pz.fuori.clone() : pz.casa.clone().sub(centroBanco);
  return v.length() > 0.04 ? v.normalize() : null;
}
// quanto è uscito lungo la sua via, seguendo un trascinamento d (nel banco): conta quello che si vede sullo schermo. Se la via
// va dritta verso chi guarda vale qualunque verso
function lungoLaVia(d, via, sguardo) {
  const p = via.clone().addScaledVector(sguardo, -via.dot(sguardo)), c = p.length();
  return c > 0.35 ? Math.max(0, d.dot(p) / (c * c)) : d.length();
}
const sogliaSfilato = (pz) => Math.max(pz.raggio * pz.s * 0.5, 0.07);
function iniziaTrascina(pz, cx, cy, mano = false, modo = modoDito) {
  const centro = pz.gruppo.getWorldPosition(new THREE.Vector3());
  const piano = new THREE.Plane().setFromNormalAndCoplanarPoint(camera.getWorldDirection(new THREE.Vector3()), centro);
  const p = versoSchermo(cx, cy).ray.intersectPlane(piano, new THREE.Vector3());
  if (!p) return false;
  const sfila = modo === 'sposta' ? viaDuscita(pz) : null;
  trascinato = { pz, piano, inizio: banco.worldToLocal(p), da: pz.gruppo.position.clone(), mosso: false, mano, x: cx, y: cy,
                 ux: cx, uy: cy, modo, rot0: pz.rot.clone(), origine: pz.gruppo.position.clone(),
                 vicino: pz.aPosto, sfila };
  return true;
}
// le direzioni dello schermo (destra, su, verso il fondo) viste dal banco, che è girato e ingrandito con la figura
function assiNelBanco() {
  const q = banco.getWorldQuaternion(new THREE.Quaternion()).invert().multiply(camera.quaternion);
  return { destra: new THREE.Vector3(1, 0, 0).applyQuaternion(q), su: new THREE.Vector3(0, 1, 0).applyQuaternion(q),
           avanti: new THREE.Vector3(0, 0, -1).applyQuaternion(q) };
}
function bancoPerPixel(pz) {  // quanto si sposta il pezzo (nelle misure del banco) per un pixel di dito, alla sua distanza
  const d = camera.position.distanceTo(pz.gruppo.getWorldPosition(tmpD));
  return 2 * d * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) / Math.max(tela.clientHeight, 1)
         / Math.max(banco.getWorldScale(new THREE.Vector3()).x, 1e-6);
}
function muoviTrascina(cx, cy) {
  const t = trascinato;
  t.ux = cx; t.uy = cy;
  if (!t.mosso && Math.hypot(cx - t.x, cy - t.y) < 6) return;
  const p = versoSchermo(cx, cy).ray.intersectPlane(t.piano, tmpB);
  if (!p && t.modo === 'sposta') return;
  if (!t.mosso) {
    t.mosso = true; ricorda([t.pz]); vibra(8);
    if (scelto !== t.pz) scegli(t.pz);
    mostraFantasma(t.pz);
  }
  if (t.modo === 'ruota') {  // il pezzo gira sotto il dito, come una palla: in orizzontale attorno al su, in verticale in avanti
    const a = assiNelBanco(), giroDito = new THREE.Quaternion().setFromAxisAngle(a.su, (cx - t.x) * 0.012)
      .multiply(new THREE.Quaternion().setFromAxisAngle(a.destra, (cy - t.y) * 0.012));
    t.pz.rot.copy(t.rot0).premultiply(giroDito);
    return;
  }
  if (t.modo === 'profondita') {  // in su si allontana, in giù si avvicina
    const passo = tra((t.y - cy) * bancoPerPixel(t.pz) * 2, -3, 3);
    t.pz.gruppo.position.copy(t.da).addScaledVector(assiNelBanco().avanti, passo);
  } else {
    const d = banco.worldToLocal(p).sub(t.inizio);
    if (t.sfila) {
      const lungo = lungoLaVia(d, t.sfila, assiNelBanco().avanti), soglia = sogliaSfilato(t.pz);
      if (lungo > soglia || d.length() > soglia * 1.8) {  // sfilato (o tirato via con decisione da un'altra parte): è libero
        t.da.copy(t.pz.gruppo.position); t.inizio.add(d); t.sfila = null;
        d.set(0, 0, 0); t.pz.luce = 1; vibra(22);
        const g = $('#gesto'); g.textContent = '⇱ SFILATO';
        setTimeout(() => { if (g.textContent === '⇱ SFILATO') g.textContent = ''; }, 1400);
      } else {
        const lato = d.clone().addScaledVector(t.sfila, -d.dot(t.sfila));
        d.copy(t.sfila).multiplyScalar(lungo * 0.9).addScaledVector(lato, 0.1);  // di lato quasi non si muove: è incastrato
      }
    }
    t.pz.gruppo.position.copy(t.da).add(d);
  }
  segnaVicino(t);
}
// due dita sul pezzo preso: lo portano dove sta il punto tra le dita, ruotandole lo girano, allargandole lo ingrandiscono
function iniziaManeggio() {
  const t = trascinato, [a, b] = [...dita.values()], c = centroDita();
  if (!t.mosso) {
    t.mosso = true; ricorda([t.pz]);
    if (scelto !== t.pz) scegli(t.pz);
    mostraFantasma(t.pz);
  }
  const p = versoSchermo(c.x, c.y).ray.intersectPlane(t.piano, new THREE.Vector3());
  t.due = { d: Math.max(c.d, 1), ang: Math.atan2(b.y - a.y, b.x - a.x), s: t.pz.s, rot: t.pz.rot.clone(),
            inizio: p ? banco.worldToLocal(p) : null, da: t.pz.gruppo.position.clone() };
  vibra(8);
}
function muoviManeggio() {
  const t = trascinato, m = t.due, [a, b] = [...dita.values()], c = centroDita();
  t.pz.s = tra(m.s * c.d / m.d, 0.1, 8);
  const ang = Math.atan2(b.y - a.y, b.x - a.x) - m.ang;
  t.pz.rot.copy(m.rot).premultiply(new THREE.Quaternion().setFromAxisAngle(assiNelBanco().avanti, Math.atan2(Math.sin(ang), Math.cos(ang))));
  const p = m.inizio && versoSchermo(c.x, c.y).ray.intersectPlane(t.piano, tmpB);
  if (p) t.pz.gruppo.position.copy(m.da).add(banco.worldToLocal(p).sub(m.inizio));
  segnaVicino(t);
}
function finisciManeggio() {  // si è alzato un dito: l'altro continua a spostare il pezzo
  const pz = trascinato.pz, origine = trascinato.origine, [r] = [...dita.values()];
  if (!r || !iniziaTrascina(pz, r.x, r.y)) return;
  Object.assign(trascinato, { mosso: true, origine });
}
function finisciTrascina() {
  const t = trascinato;
  trascinato = null;
  togliFantasma();
  if (!t?.mosso) return false;
  posaPezzo(t.pz, t.pz.gruppo.position, t.origine, t.modo === 'ruota');
  if (TELEFONO && !leggiL('ologramma_aiuto_dita')) {
    salvaL('ologramma_aiuto_dita', '1');
    suggerisci('Con due dita sul pezzo lo giri e lo ingrandisci. Nella scheda: 🔄 Ruota per girarlo col dito, ⇅ per portarlo avanti e indietro, 📐 per raddrizzarlo.', 9);
  }
  return true;
}
function posaPezzo(pz, dove, origine, soloGirato = false) {  // lasciato lì: ci resta, o scatta al suo posto se è vicino
  if (pesi) { pz.posto.copy(dove); pz.aPosto = false; return; }  // col peso: cade
  pz.posto.copy(dove).sub(spostamentoEsploso(pz, new THREE.Vector3()));
  // girato o ingrandito senza spostarlo: resta com'è (vicino al suo posto, se no, tornerebbe dritto da solo)
  const spostato = dove.distanceTo(origine) > Math.max(pz.raggio * 0.08, 0.01);
  if (soloGirato || !spostato) pz.aPosto = pz.aPosto && pz.s === 1 && Math.abs(pz.rot.w) > 0.9999;
  else {
    const era = pz.aPosto;
    controllaScatto(pz);
    if (pz.aPosto && !era) vibra(25);
  }
}
// il contorno del posto giusto: compare quando si sposta un pezzo che non è al suo posto, e si accende quando ci si è vicini
function mostraFantasma(pz) {
  if (pesi) return;
  togliFantasma();
  if (pz.aggiunto || !(puzzle || !pz.aPosto)) return;
  fantasma = pz.parti.linee ? new THREE.LineSegments(pz.parti.linee.geometry, materialeFantasma)
                            : new THREE.Points(pz.parti.sup.geometry, materialeFantasmaPunti);
  fantasma.frustumCulled = false;
  fantasma.position.copy(pz.casa).add(spostamentoEsploso(pz, new THREE.Vector3()));
  banco.add(fantasma);
  coloraFantasma(false);
}
function togliFantasma() { if (fantasma) { banco.remove(fantasma); fantasma = null; } }
function coloraFantasma(vicino) {
  for (const m of [materialeFantasma, materialeFantasmaPunti]) { m.opacity = vicino ? 0.85 : 0.3; m.color.set(vicino ? 0xfde68a : 0x67e8f9); }
}
function segnaVicino(t) {  // vicino al suo posto: il contorno si accende e il telefono vibra; lasciandolo, ci scatta
  const pz = t.pz;
  if (pz.aggiunto) return;
  banco.updateMatrixWorld(true);
  const vicino = vicinoAlPosto(pz, new THREE.Vector3().copy(pz.gruppo.position).sub(spostamentoEsploso(pz, new THREE.Vector3())));
  if (vicino && !t.vicino) vibra(14);
  if (vicino !== t.vicino && fantasma) coloraFantasma(vicino);
  t.vicino = vicino;
}
// il dito vicino al bordo dello schermo mentre sposta un pezzo: la vista scorre, così il pezzo può andare oltre
function bordoTrascina(dt) {
  const t = trascinato, r = tela.getBoundingClientRect(), m = TELEFONO ? 44 : 28;
  const vx = t.ux < r.left + m ? 1 : t.ux > r.right - m ? -1 : 0, vy = t.uy < r.top + m ? 1 : t.uy > r.bottom - m ? -1 : 0;
  if (!vx && !vy) return;
  sposta(vx * dt * 280, vy * dt * 280);
  muoviTrascina(t.ux, t.uy);
}
// ↶ Annulla: prima di ogni mossa si ricorda com'erano i pezzi toccati (fino a 40 mosse)
const fotoPezzo = (pz) => ({ pz, posto: pz.posto.clone(), rot: pz.rot.clone(), s: pz.s, nascosto: pz.nascosto, aPosto: pz.aPosto });
function ricorda(pezzi = [scelto], extra = {}) {
  if (pesi) return;  // ↶ riporta a com'era prima di farli cadere
  const stati = pezzi.filter(Boolean).map(fotoPezzo);
  if (!stati.length && !extra.nuovo) return;
  storia.push({ stati, puzzle, soloUno, ...extra }); ultimaMossa = performance.now();
  if (storia.length > 40) dimentica(storia.shift());
  aggiornaAnnulla();
}
function dimentica(passo) {  // una mossa che non si potrà più annullare: i pezzi interi di prima di un taglio vanno via
  if (passo?.taglio) passo.taglio.via.forEach(liberaPezzo);
}
const ancoraValido = (passo) => (passo.taglio ? passo.taglio.nuovi.some((p) => pezziBanco.includes(p))
  : (passo.nuovo && pezziBanco.includes(passo.nuovo)) || passo.stati.some((s) => pezziBanco.includes(s.pz)));
function annulla() {
  if (vista !== 'banco') return;
  if (guida?.n) { vaiAlPasso(guida.n - 1); return; }
  let passo;
  while ((passo = storia.pop()) && !ancoraValido(passo)) dimentica(passo);
  if (!passo) { aggiornaAnnulla(); return; }
  senzaPeso(); posaTutto();
  if (trascinato && !trascinato.mano) { trascinato = null; togliFantasma(); }
  if (passo.taglio) {
    annullaTaglio(passo.taglio);
    scegli(null); aggiornaTasti(); aggiornaAnnulla(); vibra(10);
    suggerisci('↶ Taglio annullato: il pezzo è di nuovo intero.', 3);
    clearTimeout(tempoNomi);
    tempoNomi = setTimeout(() => { if (vista === 'banco' && modello?.sorgente?.url) riconosciPezzi(modello.sorgente.url); }, 1500);
    return;
  }
  if (passo.nuovo && pezziBanco.includes(passo.nuovo)) {
    liberaPezzo(passo.nuovo); pezziBanco.splice(pezziBanco.indexOf(passo.nuovo), 1);
    if (scelto === passo.nuovo) scelto = null;
  }
  for (const s of passo.stati) {
    if (!pezziBanco.includes(s.pz)) continue;
    s.pz.posto.copy(s.posto); s.pz.rot.copy(s.rot); s.pz.s = s.s; s.pz.nascosto = s.nascosto; s.pz.aPosto = s.aPosto;
  }
  puzzle = passo.puzzle;
  soloUno = pezziBanco.includes(passo.soloUno) ? passo.soloUno : null;
  scegli(scelto && pezziBanco.includes(scelto) && !scelto.nascosto ? scelto : null);
  aggiornaTasti(); aggiornaAnnulla(); vibra(10);
  suggerisci('↶ Annullato.', 2);
}
function aggiornaAnnulla() { const b = $('#z-annulla'); if (b) b.hidden = vista !== 'banco' || !storia.length; }
// 📐 Dritto: la rotazione a squadra (multipli di 90°) più vicina a quella che ha
function inSquadra(q) {
  const m = new THREE.Matrix4().makeRotationFromQuaternion(q), x = new THREE.Vector3(), y = new THREE.Vector3(), z = new THREE.Vector3();
  m.extractBasis(x, y, z);
  const asse = (v, tranne = -1) => {
    let k = -1;
    for (let j = 0; j < 3; j++) if (j !== tranne && (k < 0 || Math.abs(v.getComponent(j)) > Math.abs(v.getComponent(k)))) k = j;
    return { k, v: new THREE.Vector3().setComponent(k, Math.sign(v.getComponent(k)) || 1) };
  };
  const ax = asse(x), ay = asse(y, ax.k), az = ax.v.clone().cross(ay.v);
  return new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(ax.v, ay.v, az));
}
function impostaModoDito(m, avvisa = true) {
  modoDito = m;
  document.querySelectorAll('#s-modi [data-modo]').forEach((b) => b.classList.toggle('attivo', b.dataset.modo === m));
  if (!avvisa) return;
  suggerisci({
    sposta: '✋ Il dito sposta il pezzo. Con due dita sul pezzo lo giri e lo ingrandisci.',
    ruota: '🔄 Trascina sul pezzo per girarlo in ogni verso. 📐 Dritto lo rimette in squadra.',
    profondita: '⇅ Trascina il pezzo in su per allontanarlo, in giù per avvicinarlo.',
  }[m], 5);
}
function vicinoAlPosto(pz, posto = pz.posto) {
  // vicino com'è visto: sullo schermo (col dito non si sceglie la profondità), oppure davvero vicino nello spazio
  if (posto.distanceTo(pz.casa) < SCATTO * Math.max(1, pz.raggio * 0.6)) return true;
  const off = spostamentoEsploso(pz, new THREE.Vector3());
  const qui = banco.localToWorld(posto.clone().add(off)), la = banco.localToWorld(pz.casa.clone().add(off));
  const a = sulloSchermo(qui), b = sulloSchermo(la), bordo = sulloSchermo(la.clone().addScaledVector(assi.destra, pz.raggio * mondo.scale.x));
  const soglia = tra(Math.hypot(bordo.x - b.x, bordo.y - b.y) * 0.45, TELEFONO ? 34 : 26, 80);
  return Math.hypot(a.x - b.x, a.y - b.y) < soglia;
}
function controllaScatto(pz) {  // vicino al suo posto: ci scatta da solo, dritto e della sua misura
  if (pz.aggiunto || pesi) return;
  banco.updateMatrixWorld(true);
  if (!vicinoAlPosto(pz)) { pz.aPosto = false; return; }
  const era = pz.aPosto;
  pz.posto.copy(pz.casa); pz.rot.identity(); pz.s = 1; pz.aPosto = true;
  if (!era) pz.luce = 1;
  if (puzzle && !era) {
    const originali = pezziBanco.filter((p) => !p.aggiunto), fatti = originali.filter((p) => p.aPosto).length;
    if (fatti === originali.length) {
      puzzle = false; aggiornaTasti();
      pezziBanco.forEach((p) => { p.luce = 1; });
      suggerisci(`🎉 Rimontato! ${originali.length} pezzi su ${originali.length}: «${modello.nome}» è di nuovo intero.`, 7);
    } else suggerisci(`✓ «${pz.nome}» al suo posto · ${fatti} di ${originali.length}`, 4);
  }
}

// gli attrezzi del banco
function smonta() {  // tutti i pezzi sparsi attorno, un po' girati: da rimontare
  const originali = pezziBanco.filter((p) => !p.aggiunto);
  if (originali.length < 2) { suggerisci('È un pezzo solo: 🪄 Dividi trova da sola dove si stacca, poi lo smonti.', 6); return; }
  chiudiGuida(); senzaPeso();
  if (fila) impostaFila(false);
  ricorda([...pezziBanco]);
  obiettivo.esploso = 0; puzzle = true; scegli(null); soloUno = null;
  originali.forEach((pz, i) => {
    const a = (i / originali.length) * Math.PI * 2 + Math.random() * 0.5, r = 0.95 + Math.random() * 0.45;
    pz.posto.set(Math.cos(a) * r, 0.25 + Math.random() * 1.2, Math.sin(a) * r * 0.55);
    pz.rot.setFromEuler(new THREE.Euler((Math.random() - 0.5) * 1.6, Math.random() * Math.PI * 2, (Math.random() - 0.5) * 1.6));
    pz.aPosto = false; pz.nascosto = false;
  });
  if (vistaAdattata || Math.abs(obiettivo.zoom - 1) < 0.05) inquadraBanco(0);
  aggiornaTasti();
  suggerisci(`🔧 Smontato in ${originali.length} pezzi. Trascinali al loro posto (vicino, scattano da soli): rimontalo!`, 8);
}
function rimonta() {
  chiudiGuida(); senzaPeso();
  if (fila) impostaFila(false);  // dalla fila i pezzi volano di nuovo al loro posto
  if (pezziBanco.some((p) => !p.aggiunto && (!p.aPosto || p.nascosto))) ricorda([...pezziBanco]);
  for (const pz of pezziBanco) if (!pz.aggiunto) { pz.posto.copy(pz.casa); pz.rot.identity(); pz.s = 1; pz.aPosto = true; pz.nascosto = false; }
  puzzle = false; soloUno = null; obiettivo.esploso = 0;
  if (vistaAdattata) inquadraBanco(0);
  scegli(scelto); aggiornaTasti();
}
function vistaEsplosa(si = obiettivo.esploso < 0.5) {
  chiudiGuida(); if (pesi) rimonta();
  if (fila) impostaFila(false);
  if (si && puzzle) rimonta();
  obiettivo.esploso = si ? 1 : 0;
  // aperto, il modello occupa più spazio: la vista si adatta (se l'utente non si era già avvicinato da sé)
  if (vistaAdattata || Math.abs(obiettivo.zoom - 1) < 0.05) inquadraBanco();
  aggiornaTasti();
}
// la vista che contiene tutti i pezzi del banco, sopra le barre in basso (su un telefono in verticale si avvicina,
// su uno schermo largo si allontana quanto serve)
let vistaAdattata = false;
function inquadraBanco(esploso = obiettivo.esploso) {
  if (pesi) { inquadraLastra(); return; }  // con il peso i pezzi stanno sul banco: si inquadra lui
  if (!ingrandibile() || !pezziBanco.some((p) => !p.nascosto)) return;
  const prima = stato.esploso, posa = posaFigura(obiettivo), g = guida;
  stato.esploso = esploso;  // dove saranno, non dove sono adesso. Passo passo: quelli già tolti e il prossimo
  if (g) guida = { ...g, fatti: new Set([...g.fatti, ...(g.passi[g.n] || [])]) };
  const palle = [], verso = tmpB.copy(base.pos).sub(base.mira).normalize().clone();  // ogni pezzo una sfera: di lato, in alto, verso chi guarda
  for (const pz of pezziBanco) {
    if (pz.nascosto) continue;
    const c = pz.posto.clone().add(spostamentoEsploso(pz, new THREE.Vector3())).applyQuaternion(posa.q).add(posa.p)
      .multiplyScalar(mondo.scale.x).add(mondo.position).sub(base.mira);
    palle.push([c.dot(assi.destra), c.dot(assi.su), c.dot(verso), pz.raggio * pz.s * mondo.scale.x]);
  }
  stato.esploso = prima; guida = g;
  inquadraPalle(palle);
}
// la vista più vicina che le contiene tutte nello spazio libero, contando la prospettiva: chi sta davanti sembra più grande
function inquadraPalle(palle) {
  const D = base.pos.distanceTo(base.mira), W = innerWidth, H = innerHeight, K = H / (2 * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)));
  const { su, giu, lato } = areaLibera(), nomi = schedaDiLato() && nomiAccesi() && palle.length > 1 ? 104 : 0, orlo = 10;  // ai lati, il posto delle etichette
  const soloDestra = lato >= 100 && W < 1000;  // con la scheda aperta e poco spazio i nomi stanno tutti dall'altra parte
  const conZoom = (z, sinistra, destra) => {  // il centro della vista che va bene per tutte, se c'è
    let xa = -Infinity, xb = Infinity, ya = -Infinity, yb = Infinity;
    for (const [x, y, t, r] of palle) {
      const s = K / Math.max(D / z - t, D * 0.08);
      xb = Math.min(xb, x - r + (W / 2 - sinistra) / s); xa = Math.max(xa, x + r - (destra - W / 2) / s);
      ya = Math.max(ya, y + r - (H / 2 - su) / s); yb = Math.min(yb, y - r + (giu - H / 2) / s);
    }
    return xa <= xb && ya <= yb ? { z, px: (xa + xb) / 2, py: (ya + yb) / 2 } : null;
  };
  const cerca = (sinistra, destra) => {
    let a = ZOOM_MIN, b = 2.4, r = conZoom(b, sinistra, destra);
    if (r) return r;
    for (let k = 0; k < 18; k++) { const m = (a + b) / 2, q = conZoom(m, sinistra, destra); if (q) { r = q; a = m; } else b = m; }
    return r;
  };
  const fianco = Math.max(lato, 66) + nomi, alCentro = W - 2 * fianco > W * 0.24 ? cerca(fianco, W - fianco) : null, diLato = lato >= 100 ? cerca(lato + (soloDestra ? 0 : nomi), W - 66 - (soloDestra && nomi ? 140 : nomi)) : null;
  // al centro, se la scheda non lo rimpicciolisce; se no nello spazio che resta accanto a lei
  const v = alCentro && (!diLato || alCentro.z >= diLato.z * 0.97) ? alCentro : diLato || cerca(66, W - 66) || cerca(orlo, W - orlo) || { z: ZOOM_MIN, px: 0, py: 0 };
  obiettivo.zoom = v.z; obiettivo.px = v.px; obiettivo.py = v.py;
  limitaVista(); mostraZoom();
  vistaAdattata = true;
}
function areaLibera() {  // lo spazio lasciato libero dai tasti, dalla leggenda e dalla scheda (a lato, sugli schermi larghi)
  const H = innerHeight, basso = !schedaDiLato() ? 108 + Math.max($('#guida').offsetHeight, $('#scheda').offsetHeight) : 118;
  return { su: 70 + altezzaLeggenda(), giu: H - basso - (obiettivo.esploso > 0.05 && basso > 118 ? 26 : 0), lato: schedaDiLato() && (guida || !$('#scheda').hidden) ? $('#pannelli').offsetWidth + 26 : 14 };
}
const altezzaLeggenda = () => parseFloat(document.body.style.getPropertyValue('--legge')) || 0;
function inquadraIntervallo(x0, x1, y0, y1) {  // la vista che contiene il rettangolo (in metri della scena, dal centro della vista)
  const mezzaAltezza = base.pos.distanceTo(base.mira) * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
  const W = innerWidth, H = innerHeight, { su, giu, lato } = areaLibera(), largo = Math.max(x1 - x0, 0.1), alto = Math.max(y1 - y0, 0.1);
  const perAlto = Math.max(giu - su, H * 0.3) * 0.9 / alto, alCentro = Math.max(W - 2 * Math.max(lato, 66), W * 0.3) * 0.94 / largo;
  const inMezzo = alCentro >= perAlto || lato < 100, px = inMezzo ? Math.min(perAlto, alCentro) : Math.min(perAlto, (W - 66 - lato) * 0.94 / largo);  // pixel per metro
  const z = tra(px * 2 * mezzaAltezza / H, ZOOM_MIN, 2.4), m = 2 * mezzaAltezza / (H * z);  // m: metri per pixel
  obiettivo.zoom = z; obiettivo.px = (x0 + x1) / 2 - (inMezzo ? 0 : ((lato + W - 66) / 2 - W / 2) * m); obiettivo.py = (y0 + y1) / 2 - (H / 2 - (su + giu) / 2) * m;
  limitaVista(); mostraZoom();
  vistaAdattata = true;
}
function attrezzo(a) {
  const pz = scelto;
  if (!pz) return;
  if (a === 'taglia') { if (fila) impostaFila(false); impostaTaglio(!taglio); return; }
  if (a === 'stampa') { stampaPezzo(pz); return; }
  if (fila && ['solo', 'nascondi', 'copia', 'togli'].includes(a)) setTimeout(rifaiFila, 0);  // la fila si rifà con i pezzi che restano
  if (['solo', 'nascondi', 'gira', 'ribalta', 'dritto', 'piu', 'meno', 'posto'].includes(a)) ricorda(a === 'solo' ? [...pezziBanco] : [pz]);
  if (a === 'solo') {
    soloUno = soloUno === pz ? null : pz;
    for (const p of pezziBanco) p.nascosto = soloUno ? p !== pz : false;
    if (soloUno) inquadraPezzo(pz); else resetVista();
  } else if (a === 'nascondi') {
    pz.nascosto = !pz.nascosto;
    if (pz.nascosto) { scegli(null); suggerisci(`«${pz.nome}» nascosto: lo ritrovi in 📋 Pezzi.`, 4); return; }
  } else if (a === 'avvicina') inquadraPezzo(pz);
  else if (a === 'gira') pz.rot.premultiply(new THREE.Quaternion().setFromAxisAngle(SU, Math.PI / 2));
  else if (a === 'ribalta') pz.rot.premultiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(1, 0, 0), Math.PI / 2));
  else if (a === 'dritto') pz.rot.copy(inSquadra(pz.rot));
  else if (a === 'piu') pz.s = tra(pz.s * 1.25, 0.1, 8);
  else if (a === 'meno') pz.s = tra(pz.s / 1.25, 0.1, 8);
  else if (a === 'posto') { pz.posto.copy(pz.casa); pz.rot.identity(); pz.s = 1; controllaScatto(pz); }
  else if (a === 'copia') {
    if (pezziBanco.length >= MAX_BANCO) { suggerisci(`Sul banco ci stanno al massimo ${MAX_BANCO} pezzi.`); return; }
    const tmp = pz.geo.clone().translate(pz.casa.x, pz.casa.y, pz.casa.z);
    const c = nuovoPezzoBanco(pz.nome, tmp, { fonte: pz.fonte, indice: pz.indice, aggiunto: true, punti: pz.parti.sup.geometry.getAttribute('position').count });
    tmp.dispose();
    c.rot.copy(pz.rot); c.s = pz.s;
    c.posto.copy(pz.posto).add(spostamentoEsploso(pz, new THREE.Vector3())).add(new THREE.Vector3(0.22 * Math.max(pz.s, 0.5), 0.08, 0));
    c.gruppo.position.copy(pz.gruppo.position); c.gruppo.quaternion.copy(pz.rot); c.gruppo.scale.setScalar(pz.s);
    ricorda([], { nuovo: c });
    scegli(c); return;
  } else if (a === 'togli' && pz.aggiunto) {
    liberaPezzo(pz); pezziBanco.splice(pezziBanco.indexOf(pz), 1);
    if (soloUno === pz) { soloUno = null; pezziBanco.forEach((p) => { p.nascosto = false; }); }
    scegli(null); return;
  }
  scegli(pz);
}
$('#scheda').addEventListener('click', (e) => {
  const b = e.target.closest('[data-a]'), m = e.target.closest('[data-modo]');
  if (b?.dataset.a === 'dividi') dividiDaSola(scelto);
  else if (b) attrezzo(b.dataset.a); else if (m) impostaModoDito(m.dataset.modo);
});
$('#s-chiudi').onclick = () => scegli(null);
$('#z-annulla').onclick = () => annulla();
addEventListener('keydown', (e) => {  // sul PC: Ctrl+Z annulla l'ultima mossa sul banco
  if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === 'z' && vista === 'banco' && !e.target.closest?.('input, select, textarea')) {
    e.preventDefault(); annulla();
  }
  if (e.key === 'Escape' && taglio) impostaTaglio(false);
  const freccia = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
  if (!freccia || e.ctrlKey || e.metaKey || e.altKey || e.target.closest?.('input, select, textarea') || !comandabile()) return;
  e.preventDefault();
  if (guida && freccia[0]) vaiAlPasso(guida.n + freccia[0]);  // passo passo: avanti e indietro
  else if (fila && vista === 'banco' && freccia[0]) scorriFila(freccia[0]);
  else { fermaGiro(); giraDi(freccia[0] * 0.26, freccia[1] * 0.2); }
});

// 🖨 Il pezzo per la stampante 3D: il file STL (nelle misure del modello di partenza, girato come lo si è messo) va nel
// PC, in ologrammi › Da stampare, e sul PC si apre con il programma che Windows usa per gli STL (lo slicer, se c'è)
async function stampaPezzo(pz) {
  if (!pcRaggiunto) { suggerisci('🖨 Per preparare la stampa serve il PC di Morgana.', 6); return; }
  if (!modello?.fattore) return;
  suggerisci(`🖨 Preparo «${pz.nome}» per la stampa…`, 5);
  try {
    const { buf } = stlBinario([pz], true, await formePiene([pz])), dati = new FormData();
    dati.append('nome', pz.nome); dati.append('file', new Blob([buf], { type: 'model/stl' }), 'pezzo.stl');
    const r = await fetch('/api/ologramma/stampa', { method: 'POST', body: dati });
    const d = await r.json().catch(() => ({}));
    if (!r.ok || !d.ok) throw new Error(d.errore || String(r.status));
    pz.luce = 1; vibra(20);
    suggerisci(`🖨 «${d.nome}.stl» è nel PC, in ologrammi › Da stampare${d.aperto ? ': l\'ho aperto con il programma della stampante' : ''}.${d.stima || ''}`, 12);
  } catch { suggerisci('🖨 Non sono riuscita a preparare il file per la stampa.', 6); }
}

// --- ✂️ Il coltello: il modello si taglia a mano in pezzi veri -------------------------------------------------------
// I modelli creati da Morgana (e tanti STL) sono un pezzo solo: col coltello si traccia una linea col dito (o col mouse)
// e il pezzo si taglia lì, lungo il piano che dalla vista passa per quella linea. Ogni parte resta chiusa (un «tappo»
// piatto sul taglio, come una fetta), le parti che si staccano tra loro diventano pezzi a sé, e il taglio resta
// ricordato per quel modello (anche nella parete e nelle composizioni). Dopo qualche secondo i pezzi nuovi prendono un
// nome vero (vedi riconosciPezzi). ↶ annulla l'ultimo taglio.
let taglio = false, lama = null, tempoNomi = null;
const MAX_PEZZI_TAGLIATI = 40;
const TAGLI_SALVATI = 'ologramma_tagli';

// le linee del taglio chiuse in anelli, poi riempite (con i buchi: una ciambella tagliata ha un tappo ad anello)
function tappi(segmenti, piano, rigido = true) {  // triangoli piatti sul piano, rivolti verso la sua normale
  const n = piano.normal, u = new THREE.Vector3(Math.abs(n.x) < 0.9 ? 1 : 0, Math.abs(n.x) < 0.9 ? 0 : 1, 0).cross(n).normalize();
  const v = new THREE.Vector3().crossVectors(n, u);
  const Q = 2e4, indice = new Map(), punti = [], vicini = [];
  const di = (x, y, z) => {
    const k = `${Math.round(x * Q)},${Math.round(y * Q)},${Math.round(z * Q)}`;
    let i = indice.get(k);
    if (i === undefined) { i = punti.length; indice.set(k, i); punti.push(new THREE.Vector3(x, y, z)); vicini.push([]); }
    return i;
  };
  for (let s = 0; s < segmenti.length; s += 6) {
    const a = di(segmenti[s], segmenti[s + 1], segmenti[s + 2]), b = di(segmenti[s + 3], segmenti[s + 4], segmenti[s + 5]);
    if (a !== b && !vicini[a].includes(b)) { vicini[a].push(b); vicini[b].push(a); }
  }
  // il piano che sfiora la superficie (tangente) fa anelli che si toccano in un punto: lì il tappo verrebbe storto
  if (rigido && vicini.some((v) => v.length && v.length !== 2)) return null;
  const usati = new Set(), anelli = [];
  const lato = (a, b) => (a < b ? `${a}|${b}` : `${b}|${a}`);
  for (let s = 0; s < punti.length; s++) {
    for (const primo of vicini[s]) {
      if (usati.has(lato(s, primo))) continue;
      const anello = [s];
      let prec = s, cur = primo, chiuso = false;
      usati.add(lato(s, primo));
      for (let passi = 0; passi < punti.length; passi++) {
        if (cur === s) { chiuso = true; break; }
        anello.push(cur);
        const dopo = vicini[cur].find((x) => x !== prec && !usati.has(lato(cur, x)));
        if (dopo === undefined) break;
        usati.add(lato(cur, dopo)); prec = cur; cur = dopo;
      }
      if (!chiuso && rigido) return null;  // un bordo che non si chiude: meglio riprovare col piano spostato di un niente
      if (chiuso && anello.length >= 3) anelli.push(anello);
    }
  }
  if (!anelli.length) return new Float32Array(0);
  const piatti = anelli.map((a) => a.map((i) => new THREE.Vector2(punti[i].dot(u), punti[i].dot(v))));
  const area = (p) => Math.abs(THREE.ShapeUtils.area(p));
  const dentro = (pt, poli) => {
    let si = false;
    for (let i = 0, j = poli.length - 1; i < poli.length; j = i++) {
      const a = poli[i], b = poli[j];
      if ((a.y > pt.y) !== (b.y > pt.y) && pt.x < ((b.x - a.x) * (pt.y - a.y)) / (b.y - a.y) + a.x) si = !si;
    }
    return si;
  };
  const ordine = piatti.map((_, i) => i).sort((a, b) => area(piatti[b]) - area(piatti[a]));
  const profondita = new Map(), padre = new Map();
  for (const i of ordine) {
    let d = 0, p = -1;
    for (const j of ordine) {
      if (j === i || area(piatti[j]) <= area(piatti[i]) || !dentro(piatti[i][0], piatti[j])) continue;
      d++;
      if (p < 0 || area(piatti[j]) < area(piatti[p])) p = j;
    }
    profondita.set(i, d); padre.set(i, p);
  }
  const fuori = ordine.filter((i) => profondita.get(i) % 2 === 0), tri = [];
  const a3 = new THREE.Vector3(), b3 = new THREE.Vector3(), c3 = new THREE.Vector3();
  for (const o of fuori) {
    const buchi = ordine.filter((i) => profondita.get(i) % 2 === 1 && padre.get(i) === o);
    const tutti = [o, ...buchi].flatMap((i) => anelli[i].map((k) => punti[k]));
    let facce;
    try { facce = THREE.ShapeUtils.triangulateShape(piatti[o], buchi.map((i) => piatti[i])); } catch { continue; }
    for (const [x, y, z] of facce) {
      a3.copy(tutti[x]); b3.copy(tutti[y]); c3.copy(tutti[z]);
      const giusto = b3.clone().sub(a3).cross(c3.clone().sub(a3)).dot(n) >= 0;
      tri.push(a3.x, a3.y, a3.z, ...(giusto ? [b3.x, b3.y, b3.z, c3.x, c3.y, c3.z] : [c3.x, c3.y, c3.z, b3.x, b3.y, b3.z]));
    }
  }
  return new Float32Array(tri);
}
function rovescia(tri) {  // lo stesso tappo, rivolto dall'altra parte
  const r = new Float32Array(tri.length);
  for (let i = 0; i < tri.length; i += 9) { r.set(tri.subarray(i, i + 3), i); r.set(tri.subarray(i + 6, i + 9), i + 3); r.set(tri.subarray(i + 3, i + 6), i + 6); }
  return r;
}
// i triangoli da una parte e dall'altra del piano; quelli a cavallo si dividono (uno da una parte, due dall'altra).
// Se il bordo del taglio viene storto (il piano sfiora la superficie), si riprova con il piano spostato di un niente
function tagliaGeometria(geo, piano) {
  geo.computeBoundingSphere();
  const passo = Math.max(geo.boundingSphere.radius, 1e-3) * 2e-4;
  for (const spinta of [0, 1, -1, 2.3, -2.3, 4.1]) {
    const p = piano.clone(); p.constant += spinta * passo;
    const fatto = tagliaConPiano(geo, p);
    if (fatto !== undefined) return fatto && { ...fatto, piano: p };
  }
  const ultimo = tagliaConPiano(geo, piano, true);  // un modello non chiuso: si tappano gli anelli che si chiudono
  return ultimo && { ...ultimo, piano };
}
function tagliaConPiano(geo, piano, comunque = false) {  // undefined = il bordo è storto (riprovare)
  const p = geo.getAttribute('position').array, sotto = [], sopra = [], seg = [];
  const V = [new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3()], d = [0, 0, 0];
  const P = new THREE.Vector3(), Qv = new THREE.Vector3();
  // il punto dove il piano passa su uno spigolo, calcolato sempre nello stesso verso: così i due triangoli che
  // condividono lo spigolo trovano lo stesso identico punto, e il bordo del taglio si chiude in anelli
  const prima = (a, b) => (a.x !== b.x ? a.x < b.x : a.y !== b.y ? a.y < b.y : a.z < b.z);
  const incrocio = (out, a, da, b, db) => (prima(a, b) ? out.copy(a).lerp(b, da / (da - db)) : out.copy(b).lerp(a, db / (db - da)));
  const metti = (dove, a, b, c) => {
    if (b.clone().sub(a).cross(c.clone().sub(a)).lengthSq() < 1e-16) return;  // triangolo schiacciato: niente
    dove.push(a.x, a.y, a.z, b.x, b.y, b.z, c.x, c.y, c.z);
  };
  for (let i = 0; i + 8 < p.length; i += 9) {
    for (let k = 0; k < 3; k++) { V[k].fromArray(p, i + k * 3); d[k] = piano.distanceToPoint(V[k]); }
    const pos = d.map((x) => x >= 0);
    if (pos[0] && pos[1] && pos[2]) { for (let k = 0; k < 9; k++) sopra.push(p[i + k]); continue; }
    if (!pos[0] && !pos[1] && !pos[2]) { for (let k = 0; k < 9; k++) sotto.push(p[i + k]); continue; }
    const solo = pos[0] === pos[1] ? 2 : pos[0] === pos[2] ? 1 : 0;  // il vertice da solo dalla sua parte
    const A = V[solo], B = V[(solo + 1) % 3], C = V[(solo + 2) % 3];
    const dA = d[solo], dB = d[(solo + 1) % 3], dC = d[(solo + 2) % 3];
    incrocio(P, A, dA, B, dB); incrocio(Qv, A, dA, C, dC);
    const suo = pos[solo] ? sopra : sotto, altro = pos[solo] ? sotto : sopra;
    metti(suo, A, P, Qv);
    metti(altro, P, B, C); metti(altro, P, C, Qv);
    seg.push(P.x, P.y, P.z, Qv.x, Qv.y, Qv.z);
  }
  if (!sotto.length || !sopra.length) return null;  // il piano non passa dal pezzo
  const tappo = tappi(seg, piano, !comunque);
  if (!tappo) return undefined;
  const fai = (tri, extra) => {
    const a = new Float32Array(tri.length + extra.length); a.set(tri); a.set(extra, tri.length);
    return new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(a, 3));
  };
  // la parte sotto il piano si chiude con il tappo rivolto in su (verso il piano), quella sopra con il tappo in giù
  return { sotto: fai(sotto, tappo), sopra: fai(sopra, rovescia(tappo)) };
}
// il pezzo i del modello tagliato col piano (nelle misure del modello): il primo pezzo nuovo prende il suo posto
// nell'elenco, gli altri vanno in fondo. Le parti staccate tra loro diventano pezzi a sé (fino a 6 per parte)
function tagliaPezzoModello(i, piano, nomi = null) {
  const vecchio = modello.pezzi[i];
  if (!vecchio || modello.pezzi.length >= MAX_PEZZI_TAGLIATI) return null;
  const metà = tagliaGeometria(vecchio.geometria, piano);
  if (!metà) return null;
  const parti = [];
  for (const [g, verso] of [[metà.sotto, -1], [metà.sopra, 1]]) {
    // le parti staccate diventano pezzi a sé solo se sono vere parti (non schegge sotto il 5% della metà)
    const staccate = dividiInPezzi(g), tutti = triangoli(g);
    const vere = staccate.length > 1 && staccate.length <= 6 && staccate.every((s) => triangoli(s.geometria) >= tutti * 0.05);
    if (vere) { staccate.forEach((s) => parti.push({ g: s.geometria, verso })); g.dispose(); }
    else { staccate.forEach((s) => s.geometria.dispose()); parti.push({ g, verso }); }
  }
  // il nome dice da che parte del taglio sta: sopra/sotto, destra/sinistra o davanti/dietro, secondo il verso del taglio
  // tagliato di nuovo: «Ruota (sopra)» diventa «Ruota (sopra, destra)»
  const LATI = /^(sopra|sotto|destra|sinistra|davanti|dietro)$/;
  const giaDetto = vecchio.nome.match(/^(.*?)\s*\(([^()]*)\)$/);
  const vecchiLati = giaDetto ? giaDetto[2].replace(/ \d+$/, '').split(', ') : [];
  const conLati = giaDetto && vecchiLati.every((x) => LATI.test(x));
  const radice = conLati ? giaDetto[1] : vecchio.nome;
  const davanti = conLati && vecchiLati.length < 2 ? `${vecchiLati[0]}, ` : '';
  const n = metà.piano.normal;
  const asse = [0, 1, 2].reduce((m, k) => (Math.abs(n.getComponent(k)) > Math.abs(n.getComponent(m)) ? k : m), 0);
  const segno = Math.sign(n.getComponent(asse)) || 1;
  const PAROLE = [['sinistra', 'destra'], ['sotto', 'sopra'], ['dietro', 'davanti']][asse];
  const contati = {}, esistenti = new Set(modello.pezzi.map((p) => p.nome));
  const nuovi = parti.map((pt) => {
    const parola = PAROLE[pt.verso * segno > 0 ? 1 : 0];
    contati[parola] = (contati[parola] || 0) + 1;
    return { pt, parola };
  });
  const indici = nuovi.map(({ pt, parola }, k) => {
    let nome = nomi?.[k] || `${radice} (${davanti}${parola}${contati[parola] > 1 ? ` ${nuovi.slice(0, k + 1).filter((x) => x.parola === parola).length}` : ''})`;
    if (!nomi?.[k]) { let n = 2; const base = nome; while (esistenti.has(nome)) nome = `${base} ${n++}`; }
    esistenti.add(nome);
    const voce = { nome, geometria: pt.g, verso: pt.verso };
    ridaiTinte(pt.g, vecchio.geometria);
    pt.g.userData.gradi = vecchio.geometria.userData.gradi;
    if (k === 0) { modello.pezzi[i] = voce; return i; }
    modello.pezzi.push(voce); return modello.pezzi.length - 1;
  });
  return { vecchio, indici, piano: metà.piano };
}
// il pezzo i diviso nelle sue parti naturali (campo: vedi parti.js), ognuna richiusa
function dividiPezzoModello(i, campo, nomi = null) {
  const vecchio = modello.pezzi[i];
  if (!vecchio || modello.pezzi.length + campo.quante - 1 > MAX_PEZZI_TAGLIATI) return null;
  const parti = separaParti(vecchio.geometria.getAttribute('position').array, campo, (seg, n) => tappi(seg, new THREE.Plane(new THREE.Vector3(...n), 0), false)).filter((p) => p.length > 90);
  if (parti.length < 2) return null;
  const indici = parti.map((pos, k) => {
    const geometria = new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(pos, 3)), voce = { nome: nomi?.[k] || `${vecchio.nome} (${k + 1})`, geometria, verso: 1 };
    geometria.userData.gradi = vecchio.geometria.userData.gradi; ridaiTinte(geometria, vecchio.geometria);
    if (k === 0) { modello.pezzi[i] = voce; return i; }
    modello.pezzi.push(voce); return modello.pezzi.length - 1;
  });
  return { vecchio, indici, campo };
}
const facceDelModello = () => modello.facceVere || triangoli(modello.geometria);  // quelle del file, anche se qui è alleggerito
function tagliSalvati() { try { return JSON.parse(leggiL(TAGLI_SALVATI) || '{}'); } catch { return {}; } }
function tagliDelModello() {
  const url = modello?.sorgente?.url, t = url && tagliSalvati()[url];
  return t && t.n === facceDelModello() ? t.tagli : [];
}
function salvaTagliDelModello(lista) {
  const url = modello?.sorgente?.url;
  if (!url || url === 'braccio') return;
  const tutti = tagliSalvati();
  delete tutti[url];
  if (lista.length) tutti[url] = { n: facceDelModello(), tagli: lista };
  const chiavi = Object.keys(tutti);  // i modelli tagliati più di recente (al massimo 30)
  for (const k of chiavi.slice(0, Math.max(0, chiavi.length - 30))) delete tutti[k];
  salvaL(TAGLI_SALVATI, JSON.stringify(tutti));
}
function firmaTagli() {  // per la chiave dei nomi: un modello tagliato in un altro modo ha altri pezzi
  const s = JSON.stringify(tagliDelModello());
  let h = 0;
  for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) | 0;
  return s === '[]' ? '' : `|t${(h >>> 0).toString(36)}`;
}
function applicaTagliSalvati(tagli = tagliDelModello()) {  // aprendo il modello: i tagli fatti l'altra volta, uguali
  for (const t of tagli) {
    if (t.f) { const campo = leggiParti(t.f), fatto = campo && dividiPezzoModello(t.i, campo, t.nomi); if (fatto) fatto.vecchio.geometria.dispose(); continue; }
    const piano = new THREE.Plane(new THREE.Vector3(t.p[0], t.p[1], t.p[2]), t.p[3]);
    const fatto = tagliaPezzoModello(t.i, piano, t.nomi);
    if (fatto) fatto.vecchio.geometria.dispose();
  }
}

function impostaTaglio(si = !taglio) {
  if (si && vista !== 'banco') apriBanco();
  taglio = si && vista === 'banco';
  if (taglio) { chiudiGuida(); senzaPeso(); impostaMisura(false); }
  if (!taglio && lama) { lama = null; disegnaLama(); }
  segna('#k-taglia', taglio);
  $('#scheda [data-a="taglia"]')?.classList.toggle('attivo', taglio);
  document.body.classList.toggle('coltello', taglio);
  if (taglio) {
    const girare = TELEFONO ? 'Due dita: sposti, ingrandisci e (ruotandole) giri il modello.' : 'Per girarlo spegni un attimo ✂️ (o Esc).';
    suggerisci(scelto ? `✂️ Traccia una linea attraverso «${scelto.nome}»: lo taglio lì. ${girare}`
                      : `✂️ Traccia una linea col dito attraverso il modello: lo taglio lì, chiuso da tutte e due le parti. Tocca un pezzo per tagliare solo lui. ${girare}`, 9);
  }
}
function disegnaLama() {
  const s = $('#lama');
  if (!lama) { s.hidden = true; return; }
  s.hidden = false;
  for (const l of s.querySelectorAll('line')) {
    l.setAttribute('x1', lama.x0); l.setAttribute('y1', lama.y0); l.setAttribute('x2', lama.x1); l.setAttribute('y2', lama.y1);
  }
}
// il piano del taglio: passa per l'occhio e per i due capi della linea tracciata (nella scena)
function pianoDallaLinea(l) {
  const a = versoSchermo(l.x0, l.y0).ray.direction.clone(), b = versoSchermo(l.x1, l.y1).ray.direction.clone();
  const n = a.cross(b);
  if (n.lengthSq() < 1e-12) return null;
  return new THREE.Plane().setFromNormalAndCoplanarPoint(n.normalize(), camera.position);
}
function lineaSulPezzo(l, pz) {  // la linea passa davvero sul pezzo (non solo sul suo prolungamento)?
  const c = sulloSchermo(pz.gruppo.getWorldPosition(new THREE.Vector3()));
  const bordo = sulloSchermo(pz.gruppo.localToWorld(new THREE.Vector3(pz.raggio, 0, 0)));
  const r = Math.max(Math.hypot(bordo.x - c.x, bordo.y - c.y), 12);
  const dx = l.x1 - l.x0, dy = l.y1 - l.y0, t = tra(((c.x - l.x0) * dx + (c.y - l.y0) * dy) / Math.max(dx * dx + dy * dy, 1), 0, 1);
  return Math.hypot(l.x0 + dx * t - c.x, l.y0 + dy * t - c.y) < r;
}
// i pezzi nuovi dove si vede quello vecchio (spostato, girato, ingrandito), un po' staccati lungo il taglio
function alPostoDi(pz, indici, normale = null) {
  const area = areaDi(pz.geo), quanti = pz.parti.sup.geometry.getAttribute('position').count, passo = Math.max(0.025, pz.raggio * 0.07) * pz.s;
  const fatti = indici.map((k) => {
    const voce = modello.pezzi[k];
    const np = nuovoPezzoBanco(voce.nome, voce.geometria, { indice: k, punti: Math.max(300, Math.round(quanti * areaDi(voce.geometria) / Math.max(area, 1e-9))) });
    pezziBanco.splice(pezziBanco.indexOf(np), 1);
    const spinta = new THREE.Vector3().subVectors(np.casa, pz.casa).multiplyScalar(pz.s).applyQuaternion(pz.rot);
    np.rot.copy(pz.rot); np.s = pz.s; np.aPosto = pz.aPosto && !normale; np.nascosto = false; np.luce = 1;
    np.posto.copy(pz.posto).add(spinta);
    if (normale) np.posto.addScaledVector(normale.clone().applyQuaternion(pz.rot), voce.verso * passo);
    np.gruppo.position.copy(pz.gruppo.position).add(spinta); np.gruppo.quaternion.copy(pz.rot); np.gruppo.scale.setScalar(pz.s);
    return np;
  });
  pezziBanco.splice(pezziBanco.indexOf(pz), 1, ...fatti);
  banco.remove(pz.gruppo);
  return fatti;
}
const r7 = (v) => Math.round(v * 1e7) / 1e7;  // un taglio ripetuto alla riapertura: deve venire uguale
const annotaTaglio = (i, fatto) => ({ i, ...(fatto.campo ? { f: scriviParti(fatto.campo) } : null), p: fatto.campo ? undefined : [...fatto.piano.normal.toArray().map(r7), r7(fatto.piano.constant)], nomi: fatto.indici.map((k) => modello.pezzi[k].nome) });
function tagliFatti(via, nuovi, prima, tagliPrima, salvati, attesa) {  // si salvano, si possono annullare, e poi si cerca il nome delle parti
  salvaTagliDelModello(salvati);
  storia.push({ stati: [], puzzle, soloUno, taglio: { via, nuovi, prima, tagli: tagliPrima } });
  if (storia.length > 40) dimentica(storia.shift());
  if (soloUno && !pezziBanco.includes(soloUno)) { soloUno = null; pezziBanco.forEach((p) => { p.nascosto = false; }); }
  modello.schede = null; studiaIlBanco();
  scegli(null); aggiornaVisibilita(); aggiornaTasti(); aggiornaAnnulla(); vibra(30);
  clearTimeout(tempoNomi);
  tempoNomi = setTimeout(() => { if (vista === 'banco' && modello?.sorgente?.url) riconosciPezzi(modello.sorgente.url); }, attesa);
}

// 🪄 Dividi: un pezzo unico (quasi tutti i modelli nati da una foto o da una frase) si divide da solo nelle sue parti: le ruote
// dalla scocca, la testa dal busto, il paralume dallo stelo. Le riconosce dalla forma (vedi parti.js)
const TROPPO_FITTO = TELEFONO ? 250000 : 1200000;
function dividiDaSola(solo = null) {
  if (!modello) return;
  if (vista !== 'banco') apriBanco({ fermo: true });
  chiudiGuida(); if (fila) impostaFila(false); if (taglio) impostaTaglio(false);
  suggerisci('🪄 Guardo di quali parti è fatto…', 6);
  setTimeout(() => { if (vista === 'banco' && modello) dividiOra(solo && pezziBanco.includes(solo) ? solo : null); }, 60);
}
function dividiOra(solo) {
  senzaPeso();
  const suoi = pezziBanco.filter((p) => !p.aggiunto && p.fonte === 'base' && (!solo || p === solo) && triangoli(p.geo) <= TROPPO_FITTO).sort((a, b) => areaDi(b.geo) - areaDi(a.geo));
  const prima = modello.pezzi.slice(), tagliPrima = tagliDelModello(), salvati = tagliPrima.slice(), inizio = performance.now(), via = [], fatti = [];
  let posti = Math.min(MAX_BANCO - pezziBanco.length, MAX_PEZZI_TAGLIATI - modello.pezzi.length, solo ? 12 : Math.max(4, 14 - suoi.length));
  for (const pz of suoi) {
    if (posti < 1 || performance.now() - inizio > 6000 || (via.length && areaDi(pz.geo) < areaDi(suoi[0].geo) * 0.3)) break;
    const campo = trovaParti(modello.pezzi[pz.indice].geometria.getAttribute('position').array, { celle: TELEFONO ? 52 : 64, massimo: Math.min(12, posti + 1) });
    const fatto = campo && campo.quante - 1 <= posti && dividiPezzoModello(pz.indice, campo);
    if (!fatto) continue;
    posti -= fatto.indici.length - 1; via.push(pz); fatti.push([pz.indice, fatto]);
  }
  if (!fatti.length) {
    suggerisci(solo ? `🪄 «${solo.nome}» è fatto tutto d'un pezzo, senza parti che si distinguono: con ✂️ Taglia tracci tu la linea.` : '🪄 È una forma tutta d\'un pezzo, senza parti che si distinguono: con ✂️ Taglia tracci tu la linea.', 7);
    return;
  }
  chiamaPerPosto(fatti.flatMap(([, f]) => f.indici));
  for (const [i, f] of fatti) salvati.push(annotaTaglio(i, f));
  const nuovi = via.flatMap((pz, k) => alPostoDi(pz, fatti[k][1].indici));
  tagliFatti(via, nuovi, prima, tagliPrima, salvati, 1800);
  vistaAdattata = true; vistaEsplosa(true);
  suggerisci(`🪄 Diviso in ${nuovi.length} parti${pcRaggiunto ? ': tra un attimo provo a dire che cosa sono' : ''}. 🪜 Passo passo per vederle una a una · ↶ torna intero.`, 8);
}
function chiamaPerPosto(indici) {  // finché non hanno un nome vero: dove stanno nel modello
  const tutto = modello.geometria.boundingBox || (modello.geometria.computeBoundingBox(), modello.geometria.boundingBox), lato = tutto.getSize(new THREE.Vector3()), usati = new Set();
  const posti = indici.map((i) => { const g = modello.pezzi[i].geometria; g.computeBoundingBox(); return { p: modello.pezzi[i], c: g.boundingBox.getCenter(new THREE.Vector3()).sub(tutto.min).divide(lato) }; });
  for (const { p, c } of posti.sort((a, b) => b.c.y - a.c.y)) {
    const alto = c.y > 0.66 ? 'in alto' : c.y < 0.34 ? 'in basso' : 'al centro', x = c.x - 0.5, z = c.z - 0.5;
    const lati = Math.max(Math.abs(x), Math.abs(z)) < 0.14 ? '' : Math.abs(x) >= Math.abs(z) ? (x > 0 ? ' a destra' : ' a sinistra') : (z > 0 ? ' davanti' : ' dietro');
    let nome = `Parte ${alto === 'al centro' && lati ? '' : alto}${lati}`.replace(/\s+/g, ' '), k = 2; const radice = nome;
    while (usati.has(nome)) nome = `${radice} ${k++}`;
    usati.add(nome); p.nome = nome;
  }
}
function tagliaConLinea(l) {
  if (Math.hypot(l.x1 - l.x0, l.y1 - l.y0) < 14) {  // un tocco: sceglie il pezzo da tagliare
    scegli(pezzoSotto(l.x0, l.y0));
    if (scelto) suggerisci(`✂️ Traccia una linea attraverso «${scelto.nome}».`, 4);
    return;
  }
  const pianoMondo = pianoDallaLinea(l);
  if (!pianoMondo) return;
  banco.updateMatrixWorld(true);
  const bersagli = (scelto ? [scelto] : pezziBanco.filter((p) => !p.nascosto && lineaSulPezzo(l, p)))
    .filter((p) => !p.aggiunto && p.fonte === 'base');
  if (scelto && (scelto.aggiunto || scelto.fonte !== 'base')) { suggerisci('✂️ Si tagliano i pezzi del modello aperto (non le copie né i pezzi aggiunti).', 5); return; }
  const prima = modello.pezzi.slice(), tagliPrima = tagliDelModello(), salvati = tagliPrima.slice(), via = [], nuovi = [];
  let pieno = false;
  for (const pz of bersagli) {
    if (pezziBanco.length + 2 > MAX_BANCO || modello.pezzi.length + 2 > MAX_PEZZI_TAGLIATI) { pieno = true; break; }
    const inverso = pz.gruppo.matrixWorld.clone().invert();
    const locale = pianoMondo.clone().applyMatrix4(inverso);  // nel pezzo (centrato)
    locale.normal.normalize();
    const nelModello = locale.clone().translate(pz.casa);    // nel modello intero, com'è a casa
    const fatto = tagliaPezzoModello(pz.indice, nelModello);
    if (!fatto) continue;
    salvati.push(annotaTaglio(pz.indice, fatto));
    nuovi.push(...alPostoDi(pz, fatto.indici, obiettivo.esploso < 0.5 ? locale.normal : null));
    via.push(pz);
  }
  if (!nuovi.length) {
    suggerisci(pieno ? `✂️ Ci sono già tanti pezzi (al massimo ${Math.min(MAX_BANCO, MAX_PEZZI_TAGLIATI)}): ↶ annulla qualche taglio prima.`
                     : '✂️ La linea non passa da nessun pezzo: tracciala attraverso il modello.', 5);
    return;
  }
  tagliFatti(via, nuovi, prima, tagliPrima, salvati, 6000);
  const nomi = nuovi.map((p) => `«${p.nome}»`);
  suggerisci(`✂️ Tagliato: ${nomi.slice(0, 4).join(', ')}${nomi.length > 4 ? '…' : ''}. Trascina un pezzo per staccarlo · ↶ annulla.`, 7);
}
// ↶ dopo un taglio: tornano il pezzo intero e l'elenco dei pezzi di prima
function annullaTaglio(t) {
  for (const np of t.nuovi) { if (pezziBanco.includes(np)) { liberaPezzo(np); pezziBanco.splice(pezziBanco.indexOf(np), 1); } }
  for (const pz of t.via) { banco.add(pz.gruppo); pezziBanco.push(pz); }
  for (const p of modello.pezzi) if (!t.prima.includes(p)) p.geometria.dispose();
  modello.pezzi.length = 0; modello.pezzi.push(...t.prima);
  salvaTagliDelModello(t.tagli);
  modello.schede = null; studiaIlBanco();
  if (scelto && !pezziBanco.includes(scelto)) scelto = null;
  aggiornaVisibilita();
}

// i fogli che salgono dal basso: altro, l'elenco dei pezzi, aggiungi da un altro modello, salva
function apriFoglio(id) {
  chiudiFogli(id);
  const f = $(id);
  f.hidden = false;
  requestAnimationFrame(() => f.classList.add('aperto'));
}
function chiudiFogli(tranne = '') {
  document.querySelectorAll('.foglio').forEach((f) => {
    if ('#' + f.id === tranne || f.hidden) return;
    f.classList.remove('aperto'); f.hidden = true;
  });
  if (tranne !== '#foglio-aggiungi') liberaDaAggiungere();
}
document.querySelectorAll('.foglio [data-chiudi]').forEach((b) => { b.onclick = () => chiudiFogli(); });
$('#b-altro').onclick = () => ($('#foglio-altro').hidden ? apriFoglio('#foglio-altro') : chiudiFogli());
$('#foglio-altro').addEventListener('click', (e) => { if (e.target.closest('.tessera') && !e.target.closest('#b-stile')) setTimeout(chiudiFogli, 150); });

function mostraElencoPezzi() {
  const el = $('#elenco-pezzi'), pulisci = (s) => String(s).replace(/[<&>"]/g, ''), semplice = (s) => String(s).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  const cerca = semplice($('#k-cerca').value).trim(), va = (pz) => !cerca || cerca.split(/\s+/).every((p) => semplice(`${pz.nome} ${datiDi(pz).funzione || ''}`).includes(p));
  $('#k-cerca').hidden = pezziBanco.length < 6 && !cerca; segna('#k-insieme', insieme); $('#k-insieme').hidden = pezziBanco.length < 2;
  el.innerHTML = pezziBanco.map((pz, i) => (va(pz) ? `<li data-i="${i}" class="${pz === scelto ? 'scelto' : ''}">
      <button class="nome">${pz.aggiunto ? '➕ ' : ''}${pulisci(pz.nome)}${puzzle && !pz.aggiunto ? (pz.aPosto ? ' <em>✓</em>' : ' <em>da rimontare</em>') : ''}${(datiDi(pz).funzione && `<small>${pulisci(datiDi(pz).funzione)}</small>`) || ''}</button>
      <button class="occhio" title="Mostra / nascondi">${pz.nascosto ? '🚫' : '👁'}</button></li>` : '')).join('')
    || `<li class="vuoto">${cerca ? 'Nessun pezzo si chiama così.' : 'Nessun pezzo sul banco.'}</li>`;
}
$('#k-cerca').oninput = () => mostraElencoPezzi();
$('#elenco-pezzi').addEventListener('pointerover', (e) => { const li = e.target.closest('li[data-i]'), pz = li && pezziBanco[Number(li.dataset.i)]; if (pz && !pz.nascosto) pz.luce = 1; });  // si accende sul modello
$('#elenco-pezzi').addEventListener('click', (e) => {
  const li = e.target.closest('li[data-i]'), pz = li && pezziBanco[Number(li.dataset.i)];
  if (!pz) return;
  if (e.target.closest('.occhio')) { pz.nascosto = !pz.nascosto; if (scelto === pz && pz.nascosto) scegli(null); mostraElencoPezzi(); return; }
  pz.nascosto = false; chiudiGuida(); scegli(pz); chiudiFogli(); inquadraPezzo(pz); aggiornaTasti();
});
$('#k-tutti').onclick = () => { pezziBanco.forEach((p) => { p.nascosto = false; }); soloUno = null; mostraElencoPezzi(); };

// aggiungere pezzi di un altro modello (o dello stesso), a grandezza reale quando si può
let daAggiungere = null;
function liberaDaAggiungere() {
  if (!daAggiungere) return;
  daAggiungere.letto.geometria.dispose(); daAggiungere.letto.pezzi.forEach((p) => p.geometria.dispose());
  daAggiungere = null;
}
function mostraAggiungi() {
  liberaDaAggiungere();
  const sel = $('#a-modello');
  sel.innerHTML = '<option value="">— scegli un modello —</option>' + opzioniModelli(false);
  $('#a-pezzi').innerHTML = ''; $('#a-tutti').hidden = true;
  apriFoglio('#foglio-aggiungi');
}
$('#a-modello').onchange = async () => {
  const v = $('#a-modello').value, m = modelli[Number(v)];
  liberaDaAggiungere();
  if (!v) return;
  const fonte = m ? { url: m.url, tipo: m.tipo, nome: m.nome.replace(/^📁\s*/, '') } : v === 'braccio' ? { url: 'braccio', tipo: '', nome: NOME_BRACCIO } : { url: '', tipo: '', nome: 'Forma di prova' };
  $('#a-pezzi').innerHTML = '<li class="vuoto">Carico…</li>';
  try { daAggiungere = { fonte, letto: await leggiPronto(fonte.url || null, fonte.tipo || null) }; }
  catch { $('#a-pezzi').innerHTML = '<li class="vuoto">Non riesco ad aprire questo modello.</li>'; return; }
  const pulisci = (s) => String(s).replace(/[<&>"]/g, '');
  $('#a-pezzi').innerHTML = daAggiungere.letto.pezzi.map((p, i) => `<li><span class="nome">${pulisci(p.nome)}</span><button data-i="${i}">➕ Aggiungi</button></li>`).join('');
  $('#a-tutti').hidden = daAggiungere.letto.pezzi.length < 2;
};
function aggiungiDa(indici) {
  if (!daAggiungere || vista !== 'banco') return;
  const { fonte, letto } = daAggiungere;
  const liberi = MAX_BANCO - pezziBanco.length;
  if (liberi <= 0) { suggerisci(`Sul banco ci stanno al massimo ${MAX_BANCO} pezzi.`); return; }
  // le stesse misure del modello aperto, se i due file usano unità simili; se no una grandezza comoda da vedere
  const fattore = modello.fattore / (letto.fattore || 1), scatola = new THREE.Box3(), gia = pezziBanco.filter((p) => p.aggiunto).length;
  let reale = true;
  indici.slice(0, liberi).forEach((i, k) => {
    const p = letto.pezzi[i];
    if (!p) return;
    scatola.setFromBufferAttribute(p.geometria.getAttribute('position'));
    const alto = scatola.getSize(tmpB).length();
    let s = fattore;
    if (!(alto * s > 0.03 && alto * s < 2.6)) { s = Math.min(1, 0.9 / Math.max(alto, 1e-6)); reale = false; }
    const pz = nuovoPezzoBanco(p.nome, p.geometria, { fonte, indice: i, aggiunto: true, punti: Math.max(600, Math.round(PUNTI / 6)) });
    pz.s = s; pz.gruppo.scale.setScalar(s);
    const n = gia + k;  // in colonna a destra del modello, senza coprire quelli aggiunti prima
    pz.posto.set(1.0 + (n % 3) * 0.32, 1.25 - (Math.floor(n / 3) % 4) * 0.33, 0.2);
    pz.gruppo.position.copy(pz.posto).add(new THREE.Vector3(0.6, 0, 0));  // arriva da destra
    pz.luce = 1;
    if (k === 0) scegli(pz);
  });
  chiudiFogli();
  if (vistaAdattata || Math.abs(obiettivo.zoom - 1) < 0.05) inquadraBanco();
  suggerisci(`➕ Aggiunto da «${fonte.nome}»${reale ? ', nelle misure vere' : ''}. Trascinalo dove vuoi; ↻ e ⤾ per girarlo.`, 6);
}
$('#a-pezzi').addEventListener('click', (e) => { const b = e.target.closest('button[data-i]'); if (b) aggiungiDa([Number(b.dataset.i)]); });
$('#a-tutti').onclick = () => daAggiungere && aggiungiDa(daAggiungere.letto.pezzi.map((_, i) => i));

// le composizioni salvate: qui (memoria della pagina) e, col PC raggiungibile, anche come file STL vero
const composizioni = () => { try { return JSON.parse(localStorage.getItem('ologramma_composizioni') || '[]'); } catch { return []; } };
const r4 = (v) => Math.round(v * 10000) / 10000;
function aggiornaScelta(valore) {
  const sel = $('#scelta'), prima = valore ?? sel.value;
  sel.innerHTML = opzioniModelli();
  if ([...sel.options].some((o) => o.value === prima)) sel.value = prima;
}
function mostraSalva() {
  if (!modello.sorgente) { suggerisci('Il file aperto dal telefono non si può riaprire da solo: mettilo nella cartella degli ologrammi del PC, poi salva la composizione.', 8); return; }
  $('#v-nome').value = $('#v-nome').value || `${modello.nome.replace(/^📁\s*/, '')} composto`;
  $('#v-file').closest('label').hidden = !pcRaggiunto;
  const elenco = composizioni(), pulisci = (s) => String(s).replace(/[<&>"]/g, '');
  $('#v-elenco').innerHTML = elenco.map((c, i) => `<li><button class="nome" data-apri="${i}">🧩 ${pulisci(c.nome)}</button><button data-togli="${i}" title="Elimina">🗑</button></li>`).join('')
    || '<li class="vuoto">Nessuna composizione salvata.</li>';
  apriFoglio('#foglio-salva');
}
function statoComposizione(nome) {
  return { nome, quando: Date.now(), base: modello.sorgente, tagli: (modello.sorgente?.url && tagliSalvati()[modello.sorgente.url]) || null,
           pezzi: pezziBanco.map((pz) => ({ fonte: pz.fonte, indice: pz.indice, nome: pz.nome, aggiunto: pz.aggiunto, nascosto: pz.nascosto,
                                             pos: pz.posto.toArray().map(r4), rot: pz.rot.toArray().map(r4), s: r4(pz.s) })) };
}
// i pezzi (di solito quelli visibili), nelle misure del file di partenza (con l'alto lungo Z, come vogliono le
// stampanti); «daSolo»: un pezzo per conto suo, girato e ingrandito come lo si è messo, ma senza il suo posto nel banco
// Dal telefono si vede la versione leggera, ma quello che si stampa o si salva è il modello vero: si rilegge intero, con gli
// stessi tagli, e di ogni pezzo sul banco si prende la sua forma completa
async function formePiene(lista) {
  const piene = new Map(), letti = new Map();
  const leggiTutto = async (url, tipo) => {
    if (!letti.has(url)) letti.set(url, await leggiPronto(url, tipo, true).catch(() => null));
    return letti.get(url);
  };
  for (const pz of lista) {
    const fonte = pz.fonte === 'base' ? modello.sorgente : pz.fonte;
    if (!fonte?.url || fonte.url === 'braccio' || (pz.fonte === 'base' && !modello.facceVere)) continue;
    const letto = await leggiTutto(fonte.url, fonte.tipo || null);
    if (!letto) continue;
    if (pz.fonte === 'base' && !letto.tagliato) {  // gli stessi tagli del modello che si vede
      const visto = modello, tagli = tagliDelModello();
      letto.tagliato = true;
      modello = { ...visto, geometria: letto.geometria, pezzi: letto.pezzi, fattore: letto.fattore };
      try { applicaTagliSalvati(tagli); } finally { modello = visto; }
    }
    const intero = letto.pezzi[pz.indice]?.geometria;
    if (intero) piene.set(pz, intero.clone().translate(-pz.casa.x, -pz.casa.y, -pz.casa.z));
  }
  for (const l of letti.values()) if (l) { l.geometria.dispose(); l.pezzi.forEach((p) => p.geometria.dispose()); }
  return piene;
}
function stlBinario(lista = pezziBanco.filter((p) => !p.nascosto), daSolo = false, piene = null) {
  const geos = [], m = new THREE.Matrix4(), zero = new THREE.Vector3(), indietro = new THREE.Matrix4().makeRotationX(Math.PI / 2)
    .multiply(new THREE.Matrix4().makeScale(1 / modello.fattore, 1 / modello.fattore, 1 / modello.fattore));
  for (const pz of lista) {
    m.compose(daSolo ? zero : pz.posto, pz.rot, new THREE.Vector3(pz.s, pz.s, pz.s)).premultiply(indietro);
    const g = new THREE.BufferGeometry().setAttribute('position', (piene?.get(pz) || pz.geo).getAttribute('position').clone());
    geos.push(g.applyMatrix4(m));
  }
  const n = geos.reduce((s, g) => s + g.getAttribute('position').count / 3, 0);
  const buf = new ArrayBuffer(84 + n * 50), dv = new DataView(buf);
  [...'Morgana - composizione'].forEach((ch, i) => dv.setUint8(i, ch.charCodeAt(0)));
  dv.setUint32(80, n, true);
  const a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3();
  let o = 84;
  for (const g of geos) {
    const p = g.getAttribute('position').array;
    for (let i = 0; i + 8 < p.length; i += 9) {
      a.fromArray(p, i); b.fromArray(p, i + 3); c.fromArray(p, i + 6);
      const nr = b.clone().sub(a).cross(c.clone().sub(a)).normalize();
      for (const v of [nr, a, b, c]) { dv.setFloat32(o, v.x, true); dv.setFloat32(o + 4, v.y, true); dv.setFloat32(o + 8, v.z, true); o += 12; }
      o += 2;
    }
    g.dispose();
  }
  return { buf, n };
}
async function salvaComposizione() {
  const nome = $('#v-nome').value.trim().slice(0, 60) || 'Composizione';
  const elenco = composizioni().filter((c) => c.nome !== nome);
  elenco.unshift(statoComposizione(nome));
  salvaL('ologramma_composizioni', JSON.stringify(elenco.slice(0, 30)));
  aggiornaScelta(); chiudiFogli();
  let detto = `💾 «${nome}» salvata: la riapri dall'elenco in alto (🧩).`;
  if (pcRaggiunto && $('#v-file').checked) {
    try {
      const visibili = pezziBanco.filter((p) => !p.nascosto);
      const { buf, n } = stlBinario(visibili, false, await formePiene(visibili)), dati = new FormData();
      dati.append('nome', nome); dati.append('file', new Blob([buf], { type: 'model/stl' }), 'composizione.stl');
      const r = await fetch('/api/modelli3d/salva', { method: 'POST', body: dati });
      if (!r.ok) throw new Error(String(r.status));
      const fatto = await r.json();
      try { modelli = (await (await fetch('/api/modelli3d')).json()).modelli || modelli; } catch { /* resta l'elenco di prima */ }
      aggiornaScelta();
      detto += ` E come file 3D «${fatto.nome}.stl» (${n.toLocaleString('it')} triangoli) in ologrammi › Composizioni.`;
    } catch { detto += ' Il file 3D nel PC invece non è riuscito.'; }
  }
  suggerisci(detto, 9);
}
async function apriComposizione(c) {
  if (!c?.base) return;
  if ('tagli' in c && c.base.url) {  // il modello tagliato com'era quando la composizione è stata salvata
    const tutti = tagliSalvati();
    if (c.tagli) tutti[c.base.url] = c.tagli; else delete tutti[c.base.url];
    salvaL(TAGLI_SALVATI, JSON.stringify(tutti));
  }
  await carica(c.base.url || null, c.base.tipo || null, c.base.nome, { banco: true });
  if (vista !== 'banco' || !modello) return;
  if ((modello.sorgente?.url || '') !== (c.base.url || '')) {  // il modello di partenza non c'è più: niente pezzi a caso
    suggerisci(`Non trovo più il modello di partenza di «${c.nome}» (spostato o rinominato?).`, 7);
    return;
  }
  obiettivo.esploso = 0; stato.esploso = 0;
  const usati = new Set(), letti = new Map();
  let mancano = 0;
  for (const s of c.pezzi || []) {
    let pz = null;
    if (s.fonte === 'base') {
      pz = s.aggiunto ? null : pezziBanco.find((p) => p.fonte === 'base' && p.indice === s.indice && !p.aggiunto && !usati.has(p));
      const orig = modello.pezzi[s.indice];
      if (!pz && orig && pezziBanco.length < MAX_BANCO) pz = nuovoPezzoBanco(orig.nome, orig.geometria, { indice: s.indice, aggiunto: true, punti: Math.max(600, Math.round(PUNTI / 6)) });
    } else if (s.fonte?.nome && pezziBanco.length < MAX_BANCO) {
      const chiave = s.fonte.url || s.fonte.nome;
      if (!letti.has(chiave)) letti.set(chiave, await leggiPronto(s.fonte.url || null, s.fonte.tipo || null).catch(() => null));
      const orig = letti.get(chiave)?.pezzi[s.indice];
      if (orig) pz = nuovoPezzoBanco(orig.nome, orig.geometria, { fonte: s.fonte, indice: s.indice, aggiunto: true, punti: Math.max(600, Math.round(PUNTI / 6)) });
    }
    if (!pz) { mancano++; continue; }
    usati.add(pz);
    pz.posto.fromArray(s.pos); pz.rot.fromArray(s.rot); pz.s = s.s || 1; pz.nascosto = !!s.nascosto;
    pz.aPosto = pz.posto.distanceTo(pz.casa) < 1e-3;
    pz.gruppo.position.copy(pz.posto); pz.gruppo.quaternion.copy(pz.rot); pz.gruppo.scale.setScalar(pz.s);
  }
  for (const l of letti.values()) if (l) { l.geometria.dispose(); l.pezzi.forEach((p) => p.geometria.dispose()); }
  $('#nome').textContent = `🧩 ${c.nome}`;
  inquadraBanco(0);
  aggiornaTasti();
  suggerisci(mancano ? `Riaperta «${c.nome}», ma ${mancano} pezzi non ci sono più (il loro file è stato tolto o rinominato).` : `🧩 Ecco «${c.nome}».`, 6);
}
$('#v-salva').onclick = () => salvaComposizione();
$('#v-elenco').addEventListener('click', (e) => {
  const apri = e.target.closest('[data-apri]'), togli = e.target.closest('[data-togli]'), elenco = composizioni();
  if (apri) { chiudiFogli(); const c = elenco[Number(apri.dataset.apri)]; aggiornaScelta(`c:${apri.dataset.apri}`); apriComposizione(c); }
  else if (togli) {
    elenco.splice(Number(togli.dataset.togli), 1);
    salvaL('ologramma_composizioni', JSON.stringify(elenco));
    aggiornaScelta(); mostraSalva();
  }
});

$('#b-componi').onclick = () => (vista === 'banco' ? chiudiBanco() : apriBanco());
$('#k-esploso').onclick = () => vistaEsplosa();
$('#k-quanto').oninput = (e) => { forzaEsploso = Number(e.target.value) / 50; if (obiettivo.esploso < 0.5) vistaEsplosa(true); };
$('#k-smonta').onclick = () => (puzzle ? rimonta() : smonta());
$('#k-rimonta').onclick = () => rimonta();
$('#k-passo').onclick = () => (guida ? chiudiGuida(true) : apriGuida());
$('#k-dividi').onclick = () => dividiDaSola();
$('#k-fila').onclick = () => impostaFila();
$('#k-taglia').onclick = () => impostaTaglio();
$('#k-elenco').onclick = () => { $('#k-cerca').value = ''; mostraElencoPezzi(); apriFoglio('#foglio-pezzi'); };
$('#k-peso').onclick = () => (pesi ? rimonta() : impostaPeso(true));
$('#k-insieme').onclick = () => { impostaInsieme(!insieme); mostraElencoPezzi(); };
$('#z-misura').onclick = () => impostaMisura(!misurando);
$('#r-fine').onclick = () => impostaMisura(false);
$('#r-togli').onclick = () => { metroPrimo = null; metro.svuota(); };
$('#r-alto').onchange = (e) => { const v = Number(String(e.target.value).replace(',', '.')); if (v > 0) dimmiGrande(v * 10, 'y'); };
$('#k-aggiungi').onclick = () => mostraAggiungi();
$('#k-salva').onclick = () => mostraSalva();
$('#k-fine').onclick = () => chiudiBanco();

// tocco e mouse: un dito gira, due dita ingrandiscono verso il punto tra le dita e spostano la vista, la rotellina
// ingrandisce verso il mouse, il doppio tocco avvicina (e di nuovo torna com'era). Sulla parete: un tocco prende il
// pezzo, trascinare di lato cambia pagina. Sul banco: il dito su un pezzo lo prende e lo sposta (o lo ruota, o lo porta
// avanti e indietro, secondo la scheda); un secondo dito mentre si tiene un pezzo lo gira e lo ingrandisce.
// Un giro dato di slancio continua da solo e rallenta piano
const dita = new Map();
let pinza0 = null, ultimoTocco = { t: 0, x: 0, y: 0 }, inizioTocco = null;
const lancio = { v: 0, t: 0, attivo: 0 };
const centroDita = () => { const [a, b] = [...dita.values()]; return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, d: Math.hypot(a.x - b.x, a.y - b.y) }; };
function frenaLancio(dt) {
  obiettivo.ry += lancio.attivo * dt;
  lancio.attivo *= Math.exp(-dt * 2.4);
  if (Math.abs(lancio.attivo) < 0.08) lancio.attivo = 0;
}
tela.addEventListener('pointerdown', (e) => {
  try { tela.setPointerCapture(e.pointerId); } catch { /* il puntatore è già andato via */ }
  dita.set(e.pointerId, { x: e.clientX, y: e.clientY });
  lancio.attivo = 0; lancio.v = 0; lancio.t = performance.now();
  if (dita.size === 1) inizioTocco = { x: e.clientX, y: e.clientY, pezzo: null, destro: e.button === 2 };
  nomeInVolo(null);
  if (vista === 'parete') return;
  if (taglio && vista === 'banco') {  // il coltello: un dito traccia la linea, il secondo dito la lascia perdere
    if (dita.size === 1) { lama = { x0: e.clientX, y0: e.clientY, x1: e.clientX, y1: e.clientY }; disegnaLama(); return; }
    if (lama) { lama = null; disegnaLama(); }
  }
  if (misurando && metroGiu(e)) return;
  if (dita.size === 2) {
    if (filaTocco) { filaTocco = null; filaCentro = Math.round(filaCentro); dispostaFila(); }  // due dita: si ingrandisce
    if (trascinato && !trascinato.mano) { iniziaManeggio(); return; }
    const c = centroDita(); pinza0 = { ...c, zoom: obiettivo.zoom };
    return;
  }
  if (dita.size !== 1) return;
  const adesso = performance.now(), doppio = adesso - ultimoTocco.t < 320 && Math.hypot(e.clientX - ultimoTocco.x, e.clientY - ultimoTocco.y) < 40;
  ultimoTocco = { t: doppio ? 0 : adesso, x: e.clientX, y: e.clientY };
  if (vista === 'banco' && fila) {  // in fila il dito scorre la fila (o tocca un pezzo per portarlo al centro)
    filaTocco = { x: e.clientX, c: filaCentro, pz: pezzoSotto(e.clientX, e.clientY), passo: pixelPerPosto(), mosso: false };
    return;
  }
  if (vista === 'banco') {
    const pz = pezzoSotto(e.clientX, e.clientY);
    inizioTocco.pezzo = pz;
    if (doppio && pz) { inquadraPezzo(pz); return; }
    if (pz && !insieme) { iniziaTrascina(pz, e.clientX, e.clientY, false, inizioTocco.destro ? 'ruota' : modoDito); return; }
  }
  if (doppio) zoomVerso(obiettivo.zoom > 1.6 ? 1 : 2.5, obiettivo.zoom > 1.6 ? null : e.clientX, obiettivo.zoom > 1.6 ? null : e.clientY);
});
tela.addEventListener('pointermove', (e) => {
  const prima = dita.get(e.pointerId);
  if (!prima) { if (!dita.size && e.pointerType === 'mouse') sottoIlMouse(e); return; }
  dita.set(e.pointerId, { x: e.clientX, y: e.clientY });
  if (metroDito) { metroMuovi(e); return; }
  if (vista === 'parete') return;
  if (lama) { if (dita.size === 1) { lama.x1 = e.clientX; lama.y1 = e.clientY; disegnaLama(); } return; }
  if (dita.size === 1) {
    if (filaTocco) {
      const dx = e.clientX - filaTocco.x;
      if (Math.abs(dx) > 8) filaTocco.mosso = true;
      if (filaTocco.mosso) { filaCentro = filaTocco.c - dx / filaTocco.passo; dispostaFila(); }
      return;
    }
    if (trascinato && !trascinato.mano) { muoviTrascina(e.clientX, e.clientY); return; }
    if (inizioTocco?.destro) { sposta(e.clientX - prima.x, e.clientY - prima.y); lancio.v = 0; return; }
    giraDi((e.clientX - prima.x) * 0.01, (e.clientY - prima.y) * 0.007); maneggia();
    giro = false; segna('#b-giro', false);
    const adesso = performance.now(), passato = Math.max(adesso - lancio.t, 1) / 1000;  // quanto in fretta gira, per lo slancio
    lancio.v = lancio.v * 0.5 + ((e.clientX - prima.x) * 0.01 / passato) * 0.5; lancio.t = adesso;
  } else if (dita.size === 2 && trascinato?.due) muoviManeggio();
  else if (dita.size === 2 && pinza0) {
    const c = centroDita();
    sposta(c.x - pinza0.x, c.y - pinza0.y);
    zoomVerso(pinza0.zoom * c.d / Math.max(pinza0.d, 1), c.x, c.y);
    if (taglio) {  // col coltello in mano, ruotando le due dita si gira il modello (per tagliarlo da un altro lato)
      const [a, b] = [...dita.values()], ang = Math.atan2(b.y - a.y, b.x - a.x);
      if (pinza0.ang !== undefined) obiettivo.ry -= Math.atan2(Math.sin(ang - pinza0.ang), Math.cos(ang - pinza0.ang));
      pinza0.ang = ang;
    }
    pinza0.x = c.x; pinza0.y = c.y; pinza0.zoom = obiettivo.zoom; pinza0.d = c.d;
  }
});
['pointerup', 'pointercancel'].forEach((tipo) => tela.addEventListener(tipo, (e) => {
  if (metroDito && dita.has(e.pointerId)) { dita.delete(e.pointerId); inizioTocco = null; metroSu(e, tipo === 'pointerup'); return; }
  if (lama && dita.has(e.pointerId)) {  // il dito del coltello si alza: il taglio
    const l = { ...lama, x1: e.clientX, y1: e.clientY };
    lama = null; disegnaLama();
    dita.delete(e.pointerId);
    if (!dita.size) inizioTocco = null;
    if (tipo === 'pointerup' && Math.hypot(l.x1 - l.x0, l.y1 - l.y0) >= 14) {  // un modello grande ci mette un attimo
      suggerisci('✂️ Taglio…', 3);
      setTimeout(() => tagliaConLinea(l), 40);
    } else if (tipo === 'pointerup') tagliaConLinea(l);
    return;
  }
  if (filaTocco && dita.has(e.pointerId) && dita.size === 1) {  // la fila: si ferma sul posto più vicino
    const f = filaTocco;
    filaTocco = null; dita.delete(e.pointerId); inizioTocco = null; pinza0 = null;
    if (f.mosso || tipo !== 'pointerup') {
      filaCentro = Math.round(filaCentro); dispostaFila();
      const c = centroFila();
      if (c && c !== scelto) { scegli(c); vibra(8); }
    } else if (f.pz) centraInFila(f.pz);
    return;
  }
  const eraLibero = dita.size === 1 && !trascinato && !pinza0;  // un dito solo che girava la figura
  dita.delete(e.pointerId);
  if (dita.size < 2) pinza0 = null;
  if (dita.size === 1 && trascinato?.due) finisciManeggio();
  if (eraLibero && !dita.size && vista !== 'parete' && tipo === 'pointerup' && performance.now() - lancio.t < 90 && Math.abs(lancio.v) > 1.5) {
    lancio.attivo = tra(lancio.v, -9, 9);
  }
  const fermo = inizioTocco && Math.hypot(e.clientX - inizioTocco.x, e.clientY - inizioTocco.y) < 14;
  if (tipo === 'pointerup' && vista === 'parete' && inizioTocco && !dita.size) {
    const dx = e.clientX - inizioTocco.x, dy = e.clientY - inizioTocco.y;
    if (Math.abs(dx) > 60 && Math.abs(dx) > Math.abs(dy)) cambiaPagina(dx < 0 ? 1 : -1);
    else if (fermo) { const i = cellaVicina(e.clientX, e.clientY); if (i >= 0) scegliPezzo(i); }
  }
  if (vista === 'banco' && !dita.size) {
    const mosso = trascinato && !trascinato.mano ? finisciTrascina() : false;
    if (tipo === 'pointerup' && fermo && !mosso && !fila) toccato(inizioTocco.pezzo || null);
  }
  if (!dita.size) inizioTocco = null;
}));
tela.addEventListener('contextmenu', (e) => e.preventDefault());
tela.addEventListener('pointerleave', () => nomeInVolo(null));
let ultimoSotto = 0;
function sottoIlMouse(e) {
  const t = performance.now();
  if (t - ultimoSotto < 50) return;
  ultimoSotto = t;
  if (misurando) { tela.style.cursor = 'crosshair'; if (metroPrimo) { const q = puntoVicino(e.clientX, e.clientY); if (q) metro.segna(metroPrimo, q); } return; }
  const pz = vista === 'banco' && !taglio ? pezzoSottoMano(e.clientX, e.clientY) : null;
  tela.style.cursor = pz ? 'grab' : '';
  nomeInVolo(pz, e.clientX, e.clientY);
}
tela.addEventListener('wheel', (e) => {
  e.preventDefault();
  const t = trascinato;
  if (t?.modo === 'sposta' && !t.due) {  // col pezzo in mano la rotellina lo porta avanti o indietro
    if (!t.mosso) { t.mosso = true; ricorda([t.pz]); if (scelto !== t.pz) scegli(t.pz); mostraFantasma(t.pz); }
    t.sfila = null; t.da.addScaledVector(assiNelBanco().avanti, tra(e.deltaY, -200, 200) * 0.0012); muoviTrascina(t.ux, t.uy);
    return;
  }
  zoomVerso(obiettivo.zoom * Math.exp(-e.deltaY * 0.0015), e.clientX, e.clientY);
}, { passive: false });

// --- 📏 Il metro (righello.js) -------------------------------------------------------------------------------------------
// Due punti sul modello: col mouse o col dito si toccano (o si trascina da uno all'altro) e il punto va da solo sugli angoli;
// con le mani è la distanza tra pollice e indice, o tra le due mani, e a mani ferme la misura resta lì. Chi non conosce le
// misure vere del suo modello gli dice quanto è alto («è alto 30 centimetri»), e da lì tornano tutte
let misurando = false, metroDito = null, metroPrimo = null, metroMano = null;
const grandezzeDette = () => { try { return JSON.parse(leggiL('ologramma_grandezze') || '{}'); } catch { return {}; } };
const mmPerUnita = () => (modello ? modello.mmDetti || (modello.tipo === 'stl' || modello.mm || modello.componenti ? 1 : 0) : 0);  // quanti millimetri vale una misura del file
const mmPerMisura = () => (modello?.fattore ? mmPerUnita() / modello.fattore : 0);
const metro = righello({ figura, camera, scala: mmPerMisura, pixel: (p) => (renderer.xr.isPresenting ? camera.position.distanceTo(p) * 0.0016 : metriPerPixel(p)) });
function puntoVicino(x, y, largo = 0.3) {  // il punto della superficie sotto x, y; se si è appena fuori, quello del bordo più vicino
  const r = versoSchermo(x, y).ray; let buono = null, dB = Infinity, riserva = null, dR = largo * largo;
  const guarda = (sup, o, quanti) => {
    const pos = sup?.geometry.getAttribute('position')?.array; if (!pos) return;
    sup.updateWorldMatrix(true, false); raggioMano.copy(r).applyMatrix4(inversa.copy(sup.matrixWorld).invert());
    const passo = Math.max(1, Math.floor(pos.length / 3 / quanti)) * 3, k = o ? o.scale.x : 1;
    for (let i = 0; i < pos.length; i += passo) {
      const d = raggioMano.distanceSqToPoint(puntoMano.fromArray(pos, i)) * k * k; if (d > dR && d > 0.0009) continue;
      const lungo = puntoMano.distanceTo(raggioMano.origin) * k;
      if (d < 0.0009) { if (lungo < dB) { dB = lungo; buono = { o, p: puntoMano.clone() }; } } else if (d < dR) { dR = d; riserva = { o, p: puntoMano.clone() }; }
    }
  };
  if (vista === 'banco') { for (const pz of pezziBanco) if (!pz.nascosto) guarda(pz.parti.sup, pz.gruppo, Math.max(400, 9000 / pezziBanco.length)); } else guarda(disegno.sup, null, 9000);
  return buono || riserva;
}
function puntoPreciso(x, y) {  // quello vero, sul triangolo; e se c'è un angolo a un passo, l'angolo
  const r = versoSchermo(x, y); let h = null, pz = null;
  const prova = (m, p) => { const c = m && r.intersectObject(m, false)[0]; if (c && (!h || c.distance < h.distance)) { h = c; pz = p; } };
  if (vista === 'banco') { banco.updateMatrixWorld(true); for (const p of pezziBanco) if (!p.nascosto) prova(p.parti.pelle, p); } else prova(disegno.pelle, null);
  if (!h) return puntoVicino(x, y, 0.12);
  const pos = h.object.geometry.getAttribute('position'), scelto3 = new THREE.Vector3(); let dMin = TELEFONO ? 26 : 14, trovato = false;
  for (const i of [h.face.a, h.face.b, h.face.c]) {
    const v = new THREE.Vector3().fromBufferAttribute(pos, i), s = sulloSchermo(h.object.localToWorld(v.clone())), d = Math.hypot(s.x - x, s.y - y);
    if (d < dMin) { dMin = d; scelto3.copy(v); trovato = true; }
  }
  return { o: pz?.gruppo || null, p: trovato ? scelto3 : h.object.worldToLocal(h.point.clone()) };
}
// passando dal modello intero ai pezzi (e ritorno) ogni capo resta attaccato al suo punto, sul pezzo che lo tocca
const triangolo = new THREE.Triangle(), vicinoLi = new THREE.Vector3();
function lontanoDa(geo, p, dMax) {
  const v = geo.getAttribute('position').array, ix = geo.index?.array, n = ix ? ix.length : v.length / 3; let d = dMax;
  for (let i = 0; i + 2 < n; i += 3) {
    const a = (ix ? ix[i] : i) * 3, b = (ix ? ix[i + 1] : i + 1) * 3, c = (ix ? ix[i + 2] : i + 2) * 3;
    if (Math.min(v[a], v[b], v[c]) > p.x + d || Math.max(v[a], v[b], v[c]) < p.x - d || Math.min(v[a + 1], v[b + 1], v[c + 1]) > p.y + d || Math.max(v[a + 1], v[b + 1], v[c + 1]) < p.y - d
      || Math.min(v[a + 2], v[b + 2], v[c + 2]) > p.z + d || Math.max(v[a + 2], v[b + 2], v[c + 2]) < p.z - d) continue;
    triangolo.a.fromArray(v, a); triangolo.b.fromArray(v, b); triangolo.c.fromArray(v, c);
    d = Math.min(d, triangolo.closestPointToPoint(p, vicinoLi).distanceTo(p));
  }
  return d;
}
function capoSulPezzo(e) {
  if (!e || e.o) return e;
  let meglio = null, dMin = 0.03;
  for (const pz of pezziBanco) {
    const p = e.p.clone().sub(pz.casa), d = pz.geo.boundingBox.distanceToPoint(p) < dMin ? lontanoDa(pz.geo, p, dMin) : dMin;
    if (d < dMin) { dMin = d; meglio = { o: pz.gruppo, p }; }
  }
  return meglio;
}
function capoSulModello(e) {
  const pz = e?.o && pezziBanco.find((z) => z.gruppo === e.o);
  return !pz ? e : pz.aggiunto ? null : { o: null, p: e.p.clone().add(pz.casa) };
}
function diceMetro() {
  $('#r-dice').textContent = maniAccese ? 'Metti il modello tra pollice e indice, o tra le due mani: a mani ferme la misura resta.'
    : metroPrimo ? 'Adesso il secondo punto.' : `Tocca due punti del modello, o trascina da uno all'altro.`;
  const mm = modello?.geometria && mmPerMisura() ? modello.geometria.boundingBox.getSize(new THREE.Vector3()).y * mmPerMisura() : 0;
  if (document.activeElement !== $('#r-alto')) $('#r-alto').value = mm ? String(Math.round(mm) / 10) : '';
  $('#r-alto').placeholder = mm ? '' : '?';
}
function impostaMisura(si = !misurando) {
  if (si === misurando) return;
  if (si) {
    if (!modello || robot || indossa) { suggerisci('📏 Il metro funziona sul modello: prima torna a lui.', 4); return; }
    if (vista === 'parete' || vista === 'pezzo') tornaIntero();
    if (taglio) impostaTaglio(false); if (fila) impostaFila(false);
    chiudiGuida(); posaTutto(); if (vista === 'banco') scegli(null);
    modello.geometria.computeBoundingBox(); fermaGiro();
  }
  misurando = si; metroPrimo = null; metroDito = null; metroMano = null; metro.lascia();
  $('#righello').hidden = !si; if (!si) tela.style.cursor = ''; else diceMetro();
  aggiornaTasti();
}
function fermaMisura() {
  const m = metro.ferma(); metroPrimo = null;
  if (m) { vibra(18); if (!mmPerMisura()) { suggerisci('Per avere i centimetri dimmi quanto è alto davvero, qui sotto o a voce: «è alto 30 centimetri».', 8); if (matchMedia('(pointer: fine)').matches) $('#r-alto').focus?.({ preventScroll: true }); } }
  if (misurando) diceMetro();
  return m;
}
function dimmiGrande(mm, lato = 'y') {  // «è alto trenta centimetri»: da qui tutte le altre misure
  if (!modello || !(mm > 0.05 && mm < 1e8)) { suggerisci('Dimmelo così: «è alto 30 centimetri».', 4); return; }
  modello.geometria.computeBoundingBox();
  const s = modello.geometria.boundingBox.getSize(new THREE.Vector3()), v = lato === 'x' ? s.x : lato === 'lungo' ? Math.max(s.x, s.z) : s.y;
  modello.mmDetti = mm * modello.fattore / Math.max(v, 1e-6);
  for (const p of modello.pezzi) delete p.cm3;
  if (modello.sorgente?.url) { const d = grandezzeDette(); d[modello.sorgente.url] = modello.mmDetti; const k = Object.keys(d); if (k.length > 60) delete d[k[0]]; salvaL('ologramma_grandezze', JSON.stringify(d)); }
  if (scelto) riempiScheda(scelto); if (misurando) diceMetro();
  const t = s.multiplyScalar(mmPerMisura()); suggerisci(`📐 Va bene: è ${formatoMm(t.x)} × ${formatoMm(t.z)}, alto ${formatoMm(t.y)}.`, 6);
}
function metroGiu(e) {  // il dito (o il mouse) scende: vero se ha preso un punto
  if (dita.size > 1) { if (metroDito) { metroDito = null; metroPrimo = null; metro.lascia(); diceMetro(); } return false; }
  if (e.button === 2) return false;
  const q = puntoPreciso(e.clientX, e.clientY); if (!q) return false;
  const secondo = !!metroPrimo; metroPrimo ||= q; metro.segna(metroPrimo, q); vibra(8);
  metroDito = { x: e.clientX, y: e.clientY, secondo, mosso: false, q }; return true;
}
function metroMuovi(e) {
  const d = metroDito; if (Math.hypot(e.clientX - d.x, e.clientY - d.y) > 9) d.mosso = true;
  const q = d.mosso && puntoVicino(e.clientX, e.clientY); if (q) { d.q = q; metro.segna(metroPrimo, q); }
}
function metroSu(e, bene) {
  const d = metroDito; metroDito = null;
  if (!bene) { metroPrimo = null; metro.lascia(); }
  else if (d.mosso || d.secondo) { metro.segna(metroPrimo, puntoPreciso(e.clientX, e.clientY) || d.q); fermaMisura(); }
  diceMetro();
}
function metroConLeMani(mani, t) {
  const m = mani[0], capo = (x) => (x.pinza ? x.puntoPinza : x.p[8]);
  if (!m || (mani.length < 2 && m.gesto === 'Closed_Fist')) { if (metroMano) { metro.lascia(); metroMano = null; } return; }
  const due = mani.length > 1, P = due ? [capo(mani[0]), capo(mani[1])].sort((a, b) => a.x - b.x) : [m.p[4], m.p[8]], w = metroMano;
  if (!w || w.due !== due) { metroMano = { due, P: P.map((p) => ({ ...p })), da: t, qui: P.map((p) => ({ ...p })), fatta: false }; return; }
  w.P.forEach((p, i) => { p.x += (P[i].x - p.x) * 0.45; p.y += (P[i].y - p.y) * 0.45; });
  const lontano = Math.max(...w.P.map((p, i) => Math.hypot(p.x - w.qui[i].x, p.y - w.qui[i].y)));
  if (w.fatta) { if (lontano < 46) return; w.fatta = false; }
  if (lontano > 9) { w.da = t; w.qui = w.P.map((p) => ({ ...p })); }
  const [a, b] = w.P.map((p) => puntoVicino(p.x, p.y, 0.34)), v = metro.viva;
  if (!a || !b) { metro.lascia(); w.da = t; return; }
  // i punti della superficie sono tanti ma non infiniti: passando da uno all'altro si scivola, senza scatti
  const morbido = (prima, ora) => { if (prima && prima.o === ora.o && prima.p.distanceTo(ora.p) < 0.25) ora.p.lerp(prima.p, 0.5); return ora; };
  const x = metro.segna(morbido(v?.a, a), morbido(v?.b, b));
  $('#gesto').textContent = '';
  if (t - w.da > 1000 && x && metro.distanza(x) !== null) { fermaMisura(); w.fatta = true; w.qui = w.P.map((p) => ({ ...p })); }
}

// --- ⚖️ Il peso dei pezzi (peso.js) ---------------------------------------------------------------------------------------
// I pezzi cadono sul banco, rotolano, si appoggiano; si prendono (mouse, dito, mano), si spingono tra loro e si lanciano.
// «Rimonta» li rimette insieme, ↶ torna a com'erano prima; senza peso restano dove sono, sospesi
let pesi = null, ultimoColpo = 0;
const lastra = (() => {  // il banco di lavoro: una lastra scura e trasparente col bordo di luce, e sotto ogni pezzo la sua ombra
  const g = new THREE.Group(); g.visible = false; figura.add(g);
  const piano = new THREE.Mesh(new THREE.BoxGeometry(2, 0.04, 2), new THREE.MeshBasicMaterial({ color: 0x0c2a3d, transparent: true, opacity: 0, depthWrite: false })); piano.position.y = -0.0215; piano.renderOrder = -4;
  const luceBordo = [0.009, 0.036].map((_, i) => new THREE.MeshBasicMaterial({ color: 0x59b8ff, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide, userData: { o: i ? 0.13 : 0.95 } }));
  const lati = []; for (const [i, m] of luceBordo.entries()) for (let k = 0; k < 4; k++) { const b = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), m); b.renderOrder = -3; b.userData = { k, s: i ? 0.036 : 0.009 }; lati.push(b); g.add(b); }
  const t = document.createElement('canvas'); t.width = t.height = 64; const c = t.getContext('2d'), sf = c.createRadialGradient(32, 32, 2, 32, 32, 31);
  sf.addColorStop(0, 'rgba(255,255,255,1)'); sf.addColorStop(0.55, 'rgba(255,255,255,.62)'); sf.addColorStop(1, 'rgba(255,255,255,0)'); c.fillStyle = sf; c.fillRect(0, 0, 64, 64);
  const tondo = new THREE.CanvasTexture(t), quadro = new THREE.PlaneGeometry(2, 2).rotateX(-Math.PI / 2), macchie = [];
  g.add(piano);
  let luce = 0, voluta = 0, misure = [1.6, 1];
  return {
    gruppo: g, get misure() { return misure; },
    mostra(si) { voluta = si ? 1 : 0; if (si) g.visible = true; },
    grande(x, z) {
      misure = [x, z]; piano.scale.set(x, 1, z);
      for (const b of lati) { const { k, s } = b.userData; b.scale.set(k < 2 ? x * 2 + s : s, s, k < 2 ? s : z * 2 - s); b.position.set(k < 2 ? 0 : k === 2 ? x : -x, 0, k < 2 ? (k ? z : -z) : 0); }
    },
    anima(dt, corpi) {
      luce += (voluta - luce) * Math.min(1, dt * 6); if (luce < 0.01 && !voluta) { g.visible = false; return; }
      piano.material.opacity = 0.62 * luce; for (const m of luceBordo) m.opacity = m.userData.o * luce;
      const solidi = !!STILI[stile].dipinta;  // i pezzi a colori fanno ombra; quelli di luce la luce la mandano sul banco
      corpi.forEach((k, i) => {
        const m = macchie[i] ||= (() => { const x = new THREE.Mesh(quadro, new THREE.MeshBasicMaterial({ map: tondo, transparent: true, depthWrite: false })); x.renderOrder = -2; g.add(x); return x; })();
        let x0 = 9, x1 = -9, z0 = 9, z1 = -9; for (let j = 0; j < k.mondo.length; j += 3) { x0 = Math.min(x0, k.mondo[j]); x1 = Math.max(x1, k.mondo[j]); z0 = Math.min(z0, k.mondo[j + 2]); z1 = Math.max(z1, k.mondo[j + 2]); }
        const su = Math.max(0, k.giu), largo = 1.15 + su * 0.5; m.visible = su < 1.6;
        m.position.set((x0 + x1) / 2, 0.003, (z0 + z1) / 2); m.scale.set(Math.max(x1 - x0, 0.04) / 2 * largo + 0.03, 1, Math.max(z1 - z0, 0.04) / 2 * largo + 0.03);
        m.material.color.set(solidi ? '#000308' : STILI[stile].anelli[0]); m.material.blending = solidi ? THREE.NormalBlending : THREE.AdditiveBlending;
        m.material.opacity = luce * (solidi ? 0.7 : 0.26) * Math.exp(-su * 2.4);
      });
      for (let i = corpi.length; i < macchie.length; i++) macchie[i].visible = false;
    },
  };
})();
const senzaPeso = () => { if (pesi) impostaPeso(false); };
function entraNelPeso(pz, spinta = 0) {
  let v = [0, 0, 0], w = [0, 0, 0];
  if (spinta) {  // montati: prima si staccano un po', ognuno dalla sua parte, e poi cadono
    tmpD.copy(pz.fuori && pz.fuori.length() > 0.02 ? pz.fuori : tmpB.copy(pz.casa).sub(centroBanco)); if (tmpD.length() < 0.02) tmpD.set(Math.random() - 0.5, 0.2, Math.random() - 0.5);
    tmpD.normalize().multiplyScalar(spinta); v = [tmpD.x, Math.max(tmpD.y, 0) * 0.7 + 0.45, tmpD.z]; w = [0, 0, 0].map(() => (Math.random() - 0.5) * 1.6);
  }
  pz.corpo = pesi.aggiungi({ pos: pz.geo.getAttribute('position').array, p: pz.gruppo.position.toArray(), q: pz.gruppo.quaternion.toArray(), scala: pz.s, v, w });
  pz.posto.copy(pz.gruppo.position); pz.rot.copy(pz.gruppo.quaternion); pz.aPosto = false;
}
function impostaPeso(si = !pesi) {
  if (!!si === !!pesi) return;
  if (!si) {
    for (const pz of pezziBanco) { if (pz.corpo && !pz.nascosto) { pz.posto.copy(pz.gruppo.position); pz.rot.copy(pz.gruppo.quaternion); } pz.corpo = null; }
    pesi = null; aggiornaVisibilita(); aggiornaTasti(); return;
  }
  if (!modello) return;
  if (robot) impostaRobot(false);
  if (vista !== 'banco') { if (vista !== 'intero') tornaIntero(); apriBanco({ fermo: true }); }
  chiudiGuida(); if (fila) impostaFila(false); if (taglio) impostaTaglio(false); posaTutto(); if (trascinato && !trascinato.mano) finisciTrascina(); togliFantasma();
  const suoi = pezziBanco.filter((p) => !p.aggiunto && !p.nascosto), montato = suoi.length > 1 && stato.esploso < 0.3 && suoi.every((p) => p.aPosto);
  ricorda([...pezziBanco]); puzzle = false; insieme = false; fermaGiro();
  if (renderer.xr.isPresenting) lastra.grande(...lastra.misure); else lastra.grande(...(camera.aspect < 0.8 ? [0.95, 1.05] : [1.6, 1]));
  pesi = bancoPesi({ largo: lastra.misure[0], fondo: lastra.misure[1] });
  for (const pz of pezziBanco) if (!pz.nascosto) entraNelPeso(pz, montato ? 0.85 : 0);
  stato.esploso = obiettivo.esploso = 0; scegli(null);
  if (!renderer.xr.isPresenting) { drizza(0.36); inquadraLastra(); }
  aggiornaVisibilita(); aggiornaTasti();
  suggerisci(TELEFONO ? '⚖️ Adesso i pezzi pesano: prendili col dito, impilali, spingili, lanciali. 🧲 li rimonta, ↶ torna a prima.' : '⚖️ Adesso i pezzi pesano: prendili, impilali, spingili, lanciali. «Rimonta» li rimette insieme, ↶ torna a prima.', 8);
}
function inquadraLastra() {  // si vede tutto il banco, con un po' d'aria sopra
  if (!ingrandibile()) return;
  const posa = posaFigura(obiettivo), verso = base.pos.clone().sub(base.mira).normalize(), [x, z] = lastra.misure;
  inquadraPalle([[-x, 0, -z], [x, 0, -z], [-x, 0, z], [x, 0, z], [0, 0.95, 0]].map((p) => {
    const c = new THREE.Vector3(...p).applyQuaternion(posa.q).add(posa.p).multiplyScalar(mondo.scale.x).add(mondo.position).sub(base.mira);
    return [c.dot(assi.destra), c.dot(assi.su), c.dot(verso), 0.05];
  }));
}
const giuVero = new THREE.Vector3();
function animaPeso(dt) {
  for (const pz of pezziBanco) if (pz.nascosto) { if (pz.corpo) { pesi.togli(pz.corpo); pz.corpo = null; } } else if (!pz.corpo) { if (pz.aggiunto) pz.gruppo.position.copy(pz.posto); entraNelPeso(pz); }
  for (const c of [...pesi.corpi]) if (!pezziBanco.some((p) => p.corpo === c)) pesi.togli(c);
  const inMano = (pz) => pz.mano || pz.nelVisore || (trascinato?.pz === pz && trascinato.mosso);
  for (const pz of pezziBanco) {
    const c = pz.corpo; if (!c) continue;
    pesi.misura(c, pz.s);
    if (inMano(pz)) {
      pesi.tieni(c, pz.gruppo.position.toArray(), pz.gruppo.quaternion.toArray(), dt);
      if (c.giu < 0) { pz.gruppo.position.y -= c.giu; c.p[1] -= c.giu; }  // non passa attraverso il banco
    } else if (c.tenuto) pesi.lascia(c);
    else if (Math.abs(pz.rot.x - c.q[0]) + Math.abs(pz.rot.y - c.q[1]) + Math.abs(pz.rot.z - c.q[2]) + Math.abs(pz.rot.w - c.q[3]) > 1e-3) { c.q = pz.rot.toArray(); c.p[1] += pz.raggio * pz.s * 0.3; pesi.sveglia(); }  // girato dalla scheda
  }
  // tenuto in mano e inclinato, il banco pende davvero e i pezzi scivolano; se no il giù è quello del banco
  giuVero.set(0, -1, 0); if (stato.sospeso > 0.5) { giuVero.applyQuaternion(banco.getWorldQuaternion(tmpQ).invert()); giuVero.y = Math.min(giuVero.y, -0.5); giuVero.normalize(); }
  pesi.avanti(dt, giuVero.toArray());
  if (pesi.colpi.some((x) => x.forza > 1.3) && performance.now() - ultimoColpo > 140) { ultimoColpo = performance.now(); vibra(6); }
  for (const pz of pezziBanco) if (pz.corpo && !inMano(pz)) { pz.gruppo.position.fromArray(pz.corpo.p); pz.gruppo.quaternion.fromArray(pz.corpo.q); pz.posto.copy(pz.gruppo.position); pz.rot.copy(pz.gruppo.quaternion); }
}

// 🔒 I pezzi restano uniti: si gira e si sposta tutto il modello, senza staccarne uno per sbaglio
let insieme = false;
function impostaInsieme(si) {
  if (si === insieme) return;
  if (si) { posaTutto(); if (pesi) rimonta(); }
  insieme = si; aggiornaTasti();
  suggerisci(si ? '🔒 I pezzi restano uniti: muovi tutto il modello. «Sblocca» per staccarli di nuovo.' : '🔓 I pezzi si possono di nuovo staccare.', 4);
}

// --- 🔗 Il filo con il programma CAD ----------------------------------------------------------------------------------------
// Il file aperto è stato salvato di nuovo dal suo programma: l'ologramma si aggiorna da solo, visto da dov'era, con i pezzi
// spostati ancora spostati, e dice che cosa è cambiato. Ogni due secondi e mezzo si chiede al PC solo l'ora del file
const filo = { data: 0, muto: false, occupato: false };
async function controllaFilo() {
  const url = modello?.sorgente?.url || '';
  if (filo.muto || filo.occupato || !pcRaggiunto || !url.startsWith('/media/') || document.visibilityState !== 'visible' || trascinato || metroDito || vive.length || taglio || guida) return;
  filo.occupato = true;
  try {
    const r = await fetch(`/api/cad/stato?${new URLSearchParams({ url })}`); if (r.status === 404) { filo.muto = r.headers.get('x-cad') !== '1'; return; }
    const { data = 0 } = await r.json(); if (modello?.sorgente?.url !== url || !data) return;
    if (filo.data && data !== filo.data && !(await aggiornaDalCad(data))) return;  // a metà scrittura: si riprova al prossimo giro
    filo.data = data;
  } catch { /* il PC non risponde: si riprova */ } finally { filo.occupato = false; }
}
setInterval(controllaFilo, 2500);
async function aggiornaDalCad(data) {
  const prima = modello, s = prima.sorgente, era = { ...obiettivo }, sulBanco = vista === 'banco', mio = scelto?.nome;
  const lati = (p, m) => { p.geometria.computeBoundingBox(); return p.geometria.boundingBox.getSize(new THREE.Vector3()).divideScalar(m.fattore).toArray(); };
  const vecchi = new Map(prima.pezzi.map((p) => [p.nome, { lati: lati(p, prima), n: triangoli(p.geometria), funzione: p.funzione }]));
  const messi = new Map(sulBanco && !pesi ? pezziBanco.filter((p) => !p.aggiunto && (!p.aPosto || p.nascosto)).map((p) => [p.nome, { d: p.posto.clone().sub(p.casa), rot: p.rot.clone(), s: p.s, nascosto: p.nascosto, aPosto: p.aPosto }]) : []);
  const inLista = modelli.find((m) => m.url === s.url); if (inLista) inLista.data = data;
  if (!(await carica(s.url, s.tipo, s.nome, { banco: false, fresco: data }))) return false;
  modello.oggetto = prima.oggetto; modello.funzione = prima.funzione; modello.schede = prima.schede; modello.schedaTutto = prima.schedaTutto;
  if (sulBanco) apriBanco({ fermo: true });
  Object.assign(obiettivo, era); for (const k of ['rx', 'ry', 'rz', 'sospeso', 'x', 'y', 'zoom', 'px', 'py', 'esploso']) stato[k] = era[k]; mostraZoom();
  const nuovi = [], cambiati = [];
  for (const p of modello.pezzi) {
    const v = vecchi.get(p.nome); if (!v) { nuovi.push(p.nome); continue; }
    p.funzione ||= v.funzione; vecchi.delete(p.nome);
    const l = lati(p, modello), k = [0, 1, 2].reduce((m, i) => (Math.abs(l[i] - v.lati[i]) > Math.abs(l[m] - v.lati[m]) ? i : m), 0);
    if (Math.abs(l[k] - v.lati[k]) > 0.002 * Math.max(l[k], v.lati[k])) cambiati.push(`«${p.nome}»${mmPerUnita() ? ` (${formatoMm(v.lati[k] * mmPerUnita())} → ${formatoMm(l[k] * mmPerUnita())})` : ''}`);
    else if (Math.abs(triangoli(p.geometria) - v.n) > 0) cambiati.push(`«${p.nome}»`); else continue;
    const pz = pezziBanco.find((x) => x.nome === p.nome); if (pz) { let n = 0; const lampo = setInterval(() => { pz.luce = 1; if (++n > 5) clearInterval(lampo); }, 350); }
  }
  for (const pz of pezziBanco) { const m = messi.get(pz.nome); if (m) { pz.posto.copy(pz.casa).add(m.d); pz.rot.copy(m.rot); pz.s = m.s; pz.nascosto = m.nascosto; pz.aPosto = m.aPosto; pz.gruppo.position.copy(pz.posto); pz.gruppo.quaternion.copy(pz.rot); } }
  const ancora = pezziBanco.find((p) => p.nome === mio); if (ancora) scegli(ancora); aggiornaTasti();
  const via = [...vecchi.keys()], dici = [cambiati.length && `cambia ${cambiati.slice(0, 3).join(', ')}${cambiati.length > 3 ? ` e altri ${cambiati.length - 3}` : ''}`, nuovi.length && `di nuovo c'è «${nuovi.slice(0, 2).join('», «')}»`, via.length && `non c'è più «${via.slice(0, 2).join('», «')}»`].filter(Boolean);
  suggerisci(`🔗 Aggiornato dal tuo programma${dici.length ? `: ${dici.join('; ')}.` : '.'}`, 7);
  return true;
}

// --- La fotocamera di sfondo ---------------------------------------------------------------------------------------
const video = $('#video');
let flusso = null, lato = TELEFONO ? 'environment' : 'user';
let remota = null, attesaTelefono = null;  // la fotocamera del telefono prestata al PC (vedi fotocamera_telefono.js)
async function fotocamera(accesa = !flusso) {
  if (attesaTelefono) { attesaTelefono.abort(); attesaTelefono = null; }
  if (remota) { remota.chiudi(); remota = null; }
  if (flusso) { flusso.getTracks().forEach((t) => t.stop()); flusso = null; }
  segna('#b-camera', false); segna('#b-telefono', false); video.hidden = true; $('#b-cambia').hidden = true;
  if (!accesa) { fermaMani(); if (finestra) spegniFinestra(); return false; }
  if (!navigator.mediaDevices?.getUserMedia) {
    if (!TELEFONO && pcRaggiunto) return fotocameraTelefono({ mani: false });
    suggerisci('La fotocamera qui non si può usare: sul telefono serve l\'indirizzo HTTPS (o l\'app di Morgana).'); return false;
  }
  try {
    flusso = await navigator.mediaDevices.getUserMedia({ video: { ...(TELEFONO ? VIDEO_TELEFONO : VIDEO_MANI), facingMode: lato }, audio: false });
  } catch {
    // il PC senza webcam: si usa quella del telefono
    if (!TELEFONO && pcRaggiunto) { suggerisci('Sul PC non c\'è una webcam: chiedo la fotocamera del telefono…', 6); return fotocameraTelefono({ mani: false }); }
    suggerisci(TELEFONO && !isSecureContext ? 'Il telefono presta la fotocamera solo con l\'indirizzo HTTPS (o dentro l\'app di Morgana).' : 'Non trovo una fotocamera (o non ho il permesso).');
    return false;
  }
  video.srcObject = flusso; video.hidden = false;
  video.classList.toggle('specchio', lato === 'user');
  await video.play().catch(() => {});
  segna('#b-camera', true);
  $('#b-cambia').hidden = !TELEFONO;
  return true;
}
$('#b-camera').onclick = () => fotocamera();
$('#b-cambia').onclick = () => { lato = lato === 'user' ? 'environment' : 'user'; fotocamera(true); };

// La fotocamera del telefono sul PC: il PC la chiede, al telefono arriva l'avviso e il video arriva qui dritto, come in
// una videochiamata. Con lei le mani comandano l'ologramma anche se il PC non ha una webcam
async function fotocameraTelefono({ mani = true } = {}) {
  if (attesaTelefono) { attesaTelefono.abort(); attesaTelefono = null; segna('#b-telefono', false); suggerisci('📱 Non aspetto più il telefono.', 3); return false; }
  if (remota) { fotocamera(false); suggerisci('📱 Fotocamera del telefono spenta.', 3); return false; }
  if (flusso) fotocamera(false);
  segna('#b-telefono', true);
  const ctrl = attesaTelefono = new AbortController();
  try {
    const { dalTelefono } = await import('/static/fotocamera_telefono.js');
    const r = await dalTelefono({ stato: (t) => { if (t && attesaTelefono === ctrl) suggerisci(t, 40); }, segnale: ctrl.signal });
    if (attesaTelefono !== ctrl) { r.chiudi(); return false; }
    attesaTelefono = null; remota = r; flusso = r.flusso; lato = r.lato;
    video.srcObject = flusso; video.hidden = false; video.classList.toggle('specchio', lato === 'user');
    await video.play().catch(() => {});
    segna('#b-camera', true); segna('#b-telefono', true);
    r.suLato((l) => { lato = l; video.classList.toggle('specchio', l === 'user'); });
    r.suFine(() => {
      if (remota !== r) return;
      remota = null; flusso = null; video.srcObject = null; video.hidden = true;
      segna('#b-camera', false); segna('#b-telefono', false); fermaMani();
      suggerisci('📱 Il telefono ha smesso di prestare la fotocamera.', 6);
    });
    const largo = () => { if (video.videoWidth) scalaVideo(innerWidth, innerHeight, video.videoWidth, video.videoHeight); };
    video.onresize = largo; largo();  // il telefono si gira: in piedi intero, di lato a tutto schermo
    suggerisci('📱 Vedi quello che vede il telefono: le mani davanti a lui comandano l\'ologramma (✋ Gesti).', 7);
    if (mani) accendiMani(true);
    return true;
  } catch (e) {
    if (attesaTelefono === ctrl) { attesaTelefono = null; segna('#b-telefono', false); }
    if (e?.message !== 'annullato') suggerisci('📱 La fotocamera del telefono non è arrivata: riprova.', 6);
    return false;
  }
}
$('#b-telefono').onclick = () => { chiudiFogli(); fotocameraTelefono(); };
// sul telefono: presta la fotocamera al PC (si apre la pagina che la manda)
$('#b-presta').onclick = () => { fotocamera(false); location.href = '/static/fotocamera.html?' + new URLSearchParams({ per: 'ologramma', torna: location.pathname + location.search }); };

let tempoAiuto;
function suggerisci(testo, secondi = 6) {
  const a = $('#aiuto'); a.textContent = testo; a.style.opacity = 1;
  clearTimeout(tempoAiuto); tempoAiuto = setTimeout(() => { a.style.opacity = 0; }, secondi * 1000);
}

// --- Le mani (MediaPipe, gratuito: gira tutto nella pagina) --------------------------------------------------------
const MP = 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14';
const MODELLO_MANI = 'https://storage.googleapis.com/mediapipe-models/gesture_recognizer/gesture_recognizer/float16/1/gesture_recognizer.task';
// il dito puntato su un pezzo del banco: tenuto lì un attimo lo sceglie (come toccare il vetro di un ologramma vero)
const ATTESA_MIRA = 750;
const mira = { pz: null, da: 0, progresso: 0, fatto: false };
let riconoscitore = null, maniAccese = false, timerMani = null;
let tenuto = { gesto: '', da: 0 };

async function preparaMani() {
  if (riconoscitore) return riconoscitore;
  const { FilesetResolver, GestureRecognizer } = await import(MP + '/vision_bundle.mjs');
  const file = await FilesetResolver.forVisionTasks(MP + '/wasm');
  for (const delegate of ['GPU', 'CPU']) {
    try {
      riconoscitore = await GestureRecognizer.createFromOptions(file, { baseOptions: { modelAssetPath: MODELLO_MANI, delegate },
        runningMode: 'VIDEO', numHands: 2, minHandDetectionConfidence: 0.5, minHandPresenceConfidence: 0.5, minTrackingConfidence: 0.5 });
      return riconoscitore;
    } catch (e) { if (delegate === 'CPU') throw e; }
  }
}

// quanto si ingrandisce il video per riempire lo schermo. Il telefono tenuto in piedi che fa da webcam a un PC largo si
// mostra intero (se no se ne vedrebbe una striscia, e le mani finirebbero fuori)
function scalaVideo(W, H, vw, vh) {
  const intero = !TELEFONO && vh > vw && W > H;
  if (video.classList.contains('intero') !== intero) video.classList.toggle('intero', intero);
  return intero ? Math.min(W / vw, H / vh) : Math.max(W / vw, H / vh);
}
function puntoSulloSchermo(p) {  // da 0..1 della fotocamera a pixel dello schermo (video «a tutto riquadro», forse specchiato)
  const W = innerWidth, H = innerHeight, vw = video.videoWidth || 1280, vh = video.videoHeight || 720;
  const s = scalaVideo(W, H, vw, vh), x = video.classList.contains('specchio') ? 1 - p.x : p.x;
  return { x: (W - vw * s) / 2 + x * vw * s, y: (H - vh * s) / 2 + p.y * vh * s };
}
function nelMondo(px, py) {  // un punto dello schermo, alla profondità della figura
  const v = new THREE.Vector3((px / innerWidth) * 2 - 1, -(py / innerHeight) * 2 + 1, 0.5).unproject(camera);
  const dir = v.sub(camera.position).normalize();
  const t = (0 - camera.position.z) / dir.z;
  return camera.position.clone().add(dir.multiplyScalar(t));
}

// Le mani davanti all'ologramma: con la fotocamera accesa la mano vera passa DAVANTI alla figura, come davanti a un
// oggetto vero (prima la figura le si disegnava sopra). La mano si ritaglia dal video (palmo, dita e polso, con il
// bordo sfumato) e va sopra l'ologramma; lo scheletro di luce resta sopra, più leggero. Si spegne in «⋯ Altro»
let maniDavanti = leggiL('ologramma_mani_davanti') !== 'no';
const sagomaMano = document.createElement('canvas');
function ritagliaMano(c, mani, W, H) {
  const vw = video.videoWidth, vh = video.videoHeight;
  if (!vw || !vh) return false;
  // solo il riquadro dove stanno le mani, in una tela piccola: ingrandita, il suo bordo viene già sfumato (sfocare tutto
  // lo schermo a ogni fotogramma sul telefono costava più dell'ologramma)
  let x0 = W, y0 = H, x1 = 0, y1 = 0;
  for (const m of mani) for (const p of m.p) {
    const b = m.misura * 0.8;
    x0 = Math.min(x0, p.x - b); y0 = Math.min(y0, p.y - b); x1 = Math.max(x1, p.x + b); y1 = Math.max(y1, p.y + b);
  }
  x0 = Math.max(0, Math.floor(x0)); y0 = Math.max(0, Math.floor(y0)); x1 = Math.min(W, Math.ceil(x1)); y1 = Math.min(H, Math.ceil(y1));
  const largo = x1 - x0, alto = y1 - y0;
  if (largo < 4 || alto < 4) return false;
  const q = 0.3, lw = Math.ceil(W * q), lh = Math.ceil(H * q);
  if (sagomaMano.width !== lw || sagomaMano.height !== lh) { sagomaMano.width = lw; sagomaMano.height = lh; }
  const s = sagomaMano.getContext('2d');
  s.setTransform(q, 0, 0, q, -x0 * q, -y0 * q);
  s.clearRect(x0, y0, largo + 4, alto + 4);
  s.fillStyle = s.strokeStyle = '#fff'; s.lineCap = s.lineJoin = 'round';
  for (const m of mani) {
    const p = m.p, g = m.misura;
    s.beginPath();
    [0, 1, 2, 5, 9, 13, 17].forEach((k, n) => (n ? s.lineTo(p[k].x, p[k].y) : s.moveTo(p[k].x, p[k].y)));
    s.closePath(); s.fill();
    for (const [i, j] of OSSA) {  // le dita: più grosse alla base, più sottili verso la punta
      s.lineWidth = g * (j % 4 === 0 ? 0.21 : 0.27);
      s.beginPath(); s.moveTo(p[i].x, p[i].y); s.lineTo(p[j].x, p[j].y); s.stroke();
    }
    const dx = p[0].x - p[9].x, dy = p[0].y - p[9].y;  // il polso, un po' oltre il punto 0 (verso il braccio)
    s.lineWidth = g * 0.8; s.beginPath(); s.moveTo(p[0].x, p[0].y); s.lineTo(p[0].x + dx * 0.7, p[0].y + dy * 0.7); s.stroke();
  }
  const sc = scalaVideo(W, H, vw, vh), dw = vw * sc, dh = vh * sc;
  c.save();
  c.beginPath(); c.rect(x0, y0, largo, alto); c.clip();
  c.imageSmoothingEnabled = true; c.globalAlpha = 0.92;  // come il video (opacità .92)
  c.drawImage(sagomaMano, 0, 0, largo * q, alto * q, x0, y0, largo, alto);
  c.globalAlpha = 1; c.globalCompositeOperation = 'source-in';  // dove c'è la sagoma, il video
  if (video.classList.contains('specchio')) { c.translate(W, 0); c.scale(-1, 1); }
  c.drawImage(video, (W - dw) / 2, (H - dh) / 2, dw, dh);
  if (video.classList.contains('specchio')) { c.translate(W, 0); c.scale(-1, 1); }
  // attorno, un filo di luce: si vede subito dov'è la mano, anche su uno sfondo confuso
  c.globalCompositeOperation = 'destination-over'; c.globalAlpha = 0.85;
  for (let k = 0; k < (TELEFONO ? 4 : 8); k++) { const a = k * Math.PI / (TELEFONO ? 2 : 4); c.drawImage(sagomaMano, 0, 0, largo * q, alto * q, x0 + Math.cos(a) * 1.8, y0 + Math.sin(a) * 1.8, largo, alto); }
  c.restore();
  return true;
}

function disegnaMani(mani) {
  const c = $('#mani').getContext('2d');
  c.setTransform(DPR_MANI, 0, 0, DPR_MANI, 0, 0); c.clearRect(0, 0, innerWidth, innerHeight);
  const davanti = mani.length > 0 && maniDavanti && !video.hidden && !finestra && ritagliaMano(c, mani, innerWidth, innerHeight);
  // nella vetrina la fotocamera non si vede: le mani sono «fantasmi» di luce, così si sa dove si sta indicando
  c.shadowColor = '#22d3ee'; c.shadowBlur = finestra ? 14 : 0;
  for (const m of mani) {
    const p = m.p;
    c.strokeStyle = davanti ? 'rgba(103,232,249,.22)' : 'rgba(103,232,249,.8)'; c.lineWidth = davanti ? 1.2 : 2.5;
    c.lineCap = 'round'; c.beginPath();
    for (const [i, j] of OSSA) { c.moveTo(p[i].x, p[i].y); c.lineTo(p[j].x, p[j].y); }
    c.stroke();
    c.fillStyle = '#f0abfc'; for (const i of [4, 8]) { c.beginPath(); c.arc(p[i].x, p[i].y, davanti ? 4.5 : 6, 0, 6.283); c.fill(); }
    if (m.pinza) { c.strokeStyle = '#fde68a'; c.lineWidth = 3; c.beginPath(); c.arc(m.puntoPinza.x, m.puntoPinza.y, 16, 0, 6.283); c.stroke(); }
    if (m.traccia) { c.shadowBlur = 0; scriviParole(c, { m: { p }, palmo: m.palmo }, intesa.parole(m.traccia), innerWidth); c.shadowBlur = finestra ? 14 : 0; }  // quello che ha capito
    if (m === mani[0] && (vista === 'banco' || mira.pz) && m.gesto === 'Pointing_Up') {  // il mirino sulla punta del dito, e quanto manca
      const x = p[8].x, y = p[8].y;
      c.strokeStyle = 'rgba(125,211,252,.95)'; c.lineWidth = 2; c.beginPath(); c.arc(x, y, 15, 0, 6.283); c.stroke();
      for (let k = 0; k < 4; k++) {
        const a = k * Math.PI / 2;
        c.beginPath(); c.moveTo(x + Math.cos(a) * 19, y + Math.sin(a) * 19); c.lineTo(x + Math.cos(a) * 26, y + Math.sin(a) * 26); c.stroke();
      }
      if (mira.progresso > 0) {
        c.strokeStyle = '#fde68a'; c.lineWidth = 4; c.beginPath();
        c.arc(x, y, 21, -Math.PI / 2, -Math.PI / 2 + mira.progresso * Math.PI * 2); c.stroke();
      }
    }
    if (m === mani[0] && tasto.el && tasto.progresso > 0) {  // il dito su un tasto: il cerchio che si riempie
      const x = p[8].x, y = p[8].y;
      c.strokeStyle = 'rgba(253,230,138,.35)'; c.lineWidth = 4; c.beginPath(); c.arc(x, y, 20, 0, 6.283); c.stroke();
      c.strokeStyle = '#fde68a'; c.beginPath(); c.arc(x, y, 20, -Math.PI / 2, -Math.PI / 2 + tasto.progresso * Math.PI * 2); c.stroke();
    }
  }
  c.shadowBlur = 0;
}

// Le mani si disegnano a ogni fotogramma dello schermo (nel ciclo dell'ologramma), non solo quando arriva un'immagine
// della telecamera: tra un'immagine e l'altra le dita vanno dove stavano andando (vedi mani_lisce.js), così si
// muovono morbide anche a 144 Hz
const lisciaMani = lisciatoreMani({ minimo: 2, beta: 10 }), passoMani = ritmo();
const previsti = new Map();  // lato della mano → dove sta andando
let ultimeMani = [], ultimaVista = 0, maniDisegnate = false;
function maniPreviste(t) {
  return ultimeMani.map((m) => {
    const p = previsti.get(m.lato)?.punti(t) || m.p;
    return { ...m, p, indice: p[8], puntoPinza: { x: (p[4].x + p[8].x) / 2, y: (p[4].y + p[8].y) / 2 } };
  });
}
function disegnaManiOra(t) {
  if (!maniAccese) return;
  if (ultimeMani.length && t - ultimaVista < 350) { disegnaMani(maniPreviste(t)); maniDisegnate = true; }
  else if (maniDisegnate) { disegnaMani([]); maniDisegnate = false; }
}

// ☝ I tasti si premono anche con il dito in aria, come i pulsanti di un ologramma: l'indice puntato su un tasto e
// tenuto lì un attimo (il cerchio si riempie) lo preme. Poi una pausa, così non si preme due volte
const ATTESA_TASTO = 700;
const tasto = { el: null, da: 0, progresso: 0, fatto: false, fino: 0 };
function tastoSotto(x, y) {
  for (const el of document.elementsFromPoint(x, y)) {
    if (el.id === 'scena') return null;  // sotto il dito c'è solo l'ologramma
    const b = el.closest?.('button');
    if (b && !b.disabled && b.offsetParent !== null) return b;
  }
  return null;
}
function lasciaTasto() {
  tasto.el?.classList.remove('mirato');
  Object.assign(tasto, { el: null, progresso: 0, fatto: false });
}
function premiTasto(m, adesso) {
  const punta = m && !m.pinza && m.gesto === 'Pointing_Up' ? m.p[8] : null;
  const b = punta ? tastoSotto(punta.x, punta.y) : null;
  if (b !== tasto.el) {
    lasciaTasto();
    if (b) { Object.assign(tasto, { el: b, da: adesso }); b.classList.add('mirato'); }
  }
  if (!b) return false;
  tasto.progresso = tasto.fatto ? 0 : Math.min(1, (adesso - tasto.da) / ATTESA_TASTO);
  if (tasto.progresso >= 1 && adesso > tasto.fino) {
    tasto.fatto = true; tasto.progresso = 0; tasto.fino = adesso + 900;
    vibra(15); b.click();
  }
  $('#gesto').textContent = `☝ ${(b.getAttribute('aria-label') || b.title || b.textContent || '').trim().slice(0, 26).toUpperCase()}`;
  return true;
}

function suMani(risultato, quando = performance.now()) {  // quando: l'istante dell'immagine (il risultato arriva dopo)
  const adesso = performance.now();
  risultatiMani++;
  const mani = (risultato.landmarks || []).map((lm, i) => {
    const g = risultato.gestures?.[i]?.[0];
    const p = lm.map(puntoSulloSchermo);
    const palmo = [0, 5, 9, 13, 17].reduce((s, k) => ({ x: s.x + p[k].x / 5, y: s.y + p[k].y / 5 }), { x: 0, y: 0 });
    const misura = Math.max(1, Math.hypot(p[0].x - p[9].x, p[0].y - p[9].y));
    const mondoLm = risultato.worldLandmarks?.[i];
    return { lm, p, palmo, indice: p[8], misura, mondoLm, mondo: nelVerso(mondoLm),
             lato: risultato.handedness?.[i]?.[0]?.categoryName || String(i),
             pinza: false,  // lo dice la lettura dei gesti (vedi lettoreMani)
             puntoPinza: { x: (p[4].x + p[8].x) / 2, y: (p[4].y + p[8].y) / 2 },
             gesto: g && g.score > 0.55 ? g.categoryName : 'None' };
  });
  const visti = new Set();
  for (const m of mani) {
    if (visti.has(m.lato)) m.lato += '+';
    visti.add(m.lato);
    if (!previsti.has(m.lato)) previsti.set(m.lato, previsore());
    previsti.get(m.lato).aggiorna(m.p, quando, adesso);
  }
  for (const k of [...previsti.keys()]) if (!visti.has(k)) previsti.delete(k);
  ultimeMani = mani; if (mani.length) ultimaVista = adesso;
  if (!maniAccese || document.visibilityState !== 'visible') disegnaMani(mani);  // (senza il ciclo dello schermo)
  const tracce = lettoreMani.leggi(mani, adesso);
  for (const m of mani) m.pinza = m.stato === 'pinza';
  vive = intesa.leggi(tracce, adesso); if (vive.some((h) => h.vista)) ultimaMano = adesso;
  for (const m of mani) if (m.gesto === 'Pointing_Up') Object.assign(ultimoDito, { x: m.indice.x, y: m.indice.y, t: adesso });
  const fanno = intesa.fanno(), prese = [...intesa.opere.values()].some((o) => !['riposo', 'tocca'].includes(o.tipo));
  aggiornaScia([...intesa.opere.values()].some((o) => ['gira', 'tieni', 'doppia'].includes(o.tipo)), adesso);
  if (!fanno.length && premiTasto(mani.find((m) => !m.pinza && m.gesto === 'Pointing_Up') || mani[0], adesso)) { segnaGesti('dito'); nomeInVolo(null); return; }
  if (robot) { aggiornaRobot(mani[0]); return; }
  if (indossa) { aggiornaIndossa(mani[0]); return; }
  if (misurando) { metroConLeMani(mani, adesso); return; }
  if (vista === 'parete') { segnaGesti(presa >= 0 ? 'pezzo' : mani[0]?.gesto === 'Open_Palm' ? 'scorri' : ''); maniParete(mani[0], adesso); return; }
  if (prese) { segnaGesti(...fanno); lasciaMira(); tenuto.gesto = ''; $('#gesto').textContent = ''; return; }
  const m = mani[0];
  if (maniBanco(m, adesso)) return;
  $('#gesto').textContent = '';
  if (!m) { tenuto.gesto = ''; segnaGesti(); return; }
  if (m.gesto !== tenuto.gesto) tenuto = { gesto: m.gesto, da: adesso };
  if (m.gesto === 'Pointing_Up' && obiettivo.sciame && vista !== 'banco') {  // lo sciame segue il dito
    materiale.uniforms.centroSciame.value.lerp(figura.worldToLocal(nelMondo(m.indice.x, m.indice.y)), 0.35);
  } else segnaGesti();
}
// i punti della mano nello spazio, nel verso in cui si vede sullo schermo (con lo specchio la destra è a sinistra; y in su, z
// verso chi guarda)
function nelVerso(w) {
  if (w?.length !== 21) return null;
  const s = video.classList.contains('specchio') ? -1 : 1;
  return w.map((q) => ({ x: q.x * s, y: -q.y, z: -q.z }));
}

// Che cosa fanno le mani lo capisce da solo intenzioni_mani.js, come per «Modella con le mani»: la mano aperta gli passa sopra
// e lui gira; chiusa, ce l'ha in mano (lo sposta, col polso lo inclina); due mani ai lati lo fanno grande e piccolo, chiuse lo
// aprono nei suoi pezzi; due dita (o la mano intera, quando sono staccati) prendono un pezzo. Qui c'è solo che cosa succede
const lettoreMani = lettoreGesti();
let vive = [], due = null, ultimaMano = -1e9;
const comandabile = () => !misurando && !robot && !indossa && vista !== 'parete' && !renderer.xr.isPresenting;
// dove sta andando il modello che le mani muovono (vedi scia in mani_lisce.js); con la fotocamera del telefono il video arriva
// da più lontano, e si anticipa un po' di più
const SEGUITI = ['rx', 'ry', 'rz', 'x', 'y', 'zoom', 'px', 'py', 'esploso'], sciaModello = scia();
function aggiornaScia(tiene, t) {
  if (!tiene) { sciaModello.ferma(); return; }
  sciaModello.avanti = remota ? 70 : 45;
  const v = {}; for (const k of SEGUITI) v[k] = obiettivo[k];
  sciaModello.letto(v, t);
}
const LIMITI_SCIA = { zoom: [ZOOM_MIN, ZOOM_MAX], esploso: [0, 1], x: [-2, 2], y: [-1.5, 1.5] };
function anticipo(k, t) {  // il valore a cui tendere in questo fotogramma
  const d = sciaModello.dove(k, t); if (!d) return obiettivo[k];
  const l = LIMITI_SCIA[k]; return l ? tra(obiettivo[k] + d, l[0], l[1]) : obiettivo[k] + d;
}
const centroVisto = new THREE.Vector3();
function cerchioFigura() {  // dove sta la figura sullo schermo (r = 0: adesso le mani fanno altro)
  const g = vista !== 'pezzo' && modello?.geometria;
  if (g && !g.boundingSphere) g.computeBoundingSphere();
  centroVisto.copy(g ? g.boundingSphere.center : CENTRO_FIGURA);
  const aperto = vista === 'banco' ? 1 + stato.esploso * 0.6 + (puzzle || pesi ? 0.5 : 0) : 1;
  const r = (g ? Math.min(g.boundingSphere.radius, 1.3) : 0.9) * 0.88 * aperto * mondo.scale.x / metriPerPixel(figura.localToWorld(centroVisto)), c = sulloSchermo(centroVisto);
  return { x: c.x, y: c.y, r: comandabile() ? tra(r, 90, Math.min(innerWidth, innerHeight) * 0.42) : 0 };
}
const fermaGiro = () => { giro = false; segna('#b-giro', false); lancio.attivo = 0; };
const nelloSchermo = (q) => { const c = camera.quaternion; return new THREE.Quaternion(...q).premultiply(c).multiply(c.clone().invert()); };
function spostaFigura(dx, dy) {
  cerchioFigura(); maneggia();
  const k = metriPerPixel(centroVisto);
  obiettivo.x = tra(obiettivo.x + dx * k, -2, 2); obiettivo.y = tra(obiettivo.y - dy * k, -1.5, 1.5);
}
const giroPerPixel = () => 1.15 / Math.max(cerchioFigura().r, 110);
const intesa = capisciMani({
  cerchio: cerchioFigura, gira: () => comandabile() && !fila,
  fai: {
    ferma: fermaGiro,
    gira(dx, dy) { const k = giroPerPixel(); maneggia(); giraDi(dx * k, dy * k); },
    slancio(vx) { lancio.attivo = tra(vx * 1000 * giroPerPixel(), -6, 6); },
    sposta: spostaFigura,
    ruota(q) { maneggia(); obiettivo.sospeso = 1; ruotaMondo(nelloSchermo(q)); },
    avvicina(f, P) { zoomVerso(obiettivo.zoom * f, P.x, P.y); },
    lasciato() {  // quasi dritto: si raddrizza da solo
      if (Math.abs(Math.sin(obiettivo.rz)) < 0.2 && Math.cos(obiettivo.rz) > 0 && Math.abs(obiettivo.rx) < 1.2) obiettivo.rz = Math.round(obiettivo.rz / PIENO) * PIENO;
    },
    doppia(c) { due = { c, zoom: obiettivo.zoom, esploso: obiettivo.esploso, dx: 0, dy: 0, giro: 0 }; },
    // due mani chiuse che tirano: si apre nei suoi pezzi, tanto quanto si tira; riavvicinandole si richiude
    siApre(inFuori) {
      if (!comandabile() || fila || (inFuori ? obiettivo.esploso > 0.97 : obiettivo.esploso < 0.03) || !siPuoAprire()) return false;
      prontoAdAprire(); return true;
    },
    apri(scala) { due.apre = true; apriFino(due.esploso + Math.log2(Math.max(scala, 0.05))); },
    apriDi(q) { if (siPuoAprire() && comandabile() && !fila) { prontoAdAprire(); apriFino(obiettivo.esploso + q); } },
    doppiaFinita() { if (due?.apre) finisciApertura(); },
    doppiaMuovi({ scala, dx, dy, giro: g }) {
      spostaFigura(dx - due.dx, dy - due.dy);
      if (Math.abs(g - due.giro) > 1e-4) { obiettivo.sospeso = 1; ruotaMondo(nelloSchermo([0, 0, Math.sin((due.giro - g) / 2), Math.cos((due.giro - g) / 2)])); }
      if (!due.apre) zoomVerso(due.zoom * scala, due.c.x + dx, due.c.y + dy);
      Object.assign(due, { dx, dy, giro: g });
    },
    segno: () => segnoVista(),
    torna(s) { Object.assign(obiettivo, s); mostraZoom(); },
    pizzica(h) {
      const P = h.punto, b = tastoSotto(P.x, P.y), adesso = performance.now();
      if (b) {  // pizzicare un tasto lo preme
        if (adesso > tasto.fino) { tasto.fino = adesso + 900; vibra(15); b.click(); }
        return { tipo: 'ferma' };
      }
      if (!comandabile()) return { tipo: 'ferma' };
      if (insieme) return null;  // 🔒 i pezzi restano uniti: due dita spostano tutto il modello
      // dal modello intero: si pizzica un pezzo e lo si sfila, senza aprire niente prima
      if (vista === 'intero' && modello?.pezzi.length > 1 && figuraSotto(P)) apriBanco({ fermo: true });
      const pz = vista === 'banco' ? pezzoSottoMano(P.x, P.y) : null;
      if (pz && fila) { centraInFila(pz); return { tipo: 'ferma' }; }
      return pz ? prendiInMano(h, pz) : null;
    },
    afferra(h) {  // la mano chiusa: tutta la figura, o il pezzo che ha sotto quando i pezzi sono staccati
      if (!comandabile() || fila) return { tipo: 'ferma' };
      if (insieme || vista !== 'banco' || !(puzzle || stato.esploso > 0.4 || pezziBanco.some((p) => !p.aPosto))) return null;
      const pz = pezzoSottoMano(h.palmo.x, h.palmo.y);
      return pz ? prendiInMano(h, pz) : null;
    },
    lavora: (h, o) => muoviInMano(h, o),
    riprendi: (h, o) => riprendi(h, o),
    molla: (h, o) => finisciInMano(o),
  },
});
const segnoVista = () => { const { rx, ry, rz, sospeso, x, y, zoom, px, py, esploso } = obiettivo; return { rx, ry, rz, sospeso, x, y, zoom, px, py, esploso }; };
const siPuoAprire = () => !pesi && !insieme && (vista === 'banco' ? !puzzle && pezziBanco.filter((p) => !p.aggiunto && !p.nascosto).length > 1 : vista === 'intero' && modello?.pezzi.length > 1 && !obiettivo.sciame);
function prontoAdAprire() { if (vista !== 'banco') apriBanco({ fermo: true }); chiudiGuida(); }
function apriFino(quanto) {
  const era = obiettivo.esploso > 0.5;
  obiettivo.esploso = tra(quanto, 0, 1);
  if (era !== obiettivo.esploso > 0.5) { aggiornaTasti(); vibra(12); }
  if (vistaAdattata || Math.abs(obiettivo.zoom - 1) < 0.05) inquadraBanco();
}
function finisciApertura() {  // quasi chiuso o quasi aperto: finisce da solo
  if (vista !== 'banco') return;
  if (obiettivo.esploso < 0.12) apriFino(0); else if (obiettivo.esploso > 0.88) apriFino(1);
  aggiornaTasti();
}
function figuraSotto(P) {  // il punto cade proprio sulla figura? (qualche migliaio di punti della sua superficie: basta e costa poco)
  const g = disegno.sup?.geometry.getAttribute('position'); if (!g) return false;
  figura.updateWorldMatrix(true, false);
  const r = raggioMano.copy(versoSchermo(P.x, P.y).ray).applyMatrix4(inversa.copy(figura.matrixWorld).invert()), passo = Math.max(1, Math.floor(g.count / 5000));
  for (let i = 0; i < g.count; i += passo) if (r.distanceSqToPoint(puntoMano.fromBufferAttribute(g, i)) < 0.0025) return true;
  return false;
}

// Un pezzo tenuto davanti alla telecamera: segue la mano (uno per mano), il polso lo gira, avvicinando la mano viene avanti
function prendiInMano(h, pz) {
  if (pz.mano) return { tipo: 'ferma' };  // ce l'ha già l'altra mano
  const P = h.punto, centro = pz.gruppo.getWorldPosition(new THREE.Vector3()), piano = new THREE.Plane().setFromNormalAndCoplanarPoint(camera.getWorldDirection(new THREE.Vector3()), centro);
  const p = versoSchermo(P.x, P.y).ray.intersectPlane(piano, new THREE.Vector3());
  if (!p) return null;
  const o = { tipo: 'lavora', pezzo: pz, piano, c0: piano.constant, scarto: centro.sub(p), P: { ...P }, m: h.forma.misura, avanti: 0, mosso: false, vicino: pz.aPosto,
              meta: pz.gruppo.position.clone(), origine: pz.gruppo.position.clone(), sfila: viaDuscita(pz), parole: `🤏 ${pz.nome}` };
  pz.mano = o; pz.luce = 1; vibra(10); scegli(pz);
  return o;
}
function muoviInMano(h, o) {
  const pz = o.pezzo, P = h.punto;
  if (h.candidato !== h.stato || !pezziBanco.includes(pz)) return;  // si sta aprendo: quello che si muove adesso sono le dita
  const giro = giroDelPolso(o, h), ora = performance.now(), film = o.film ||= [];
  if (!film.length || ora - film[film.length - 1].t > 70) { film.push({ t: ora, posto: o.meta.clone(), rot: pz.rot.clone(), P: { ...P } }); if (film.length > 60) film.splice(1, 1); }
  if (o.gira) {  // «giralo»: resta lì, e la mano lo fa girare
    giraPezzo(pz, (P.x - o.uP.x) * 0.012, (P.y - o.uP.y) * 0.012); o.uP = { ...P };
    if (giro) girato(pz, giro);
    o.parole = '🎙️ lo giri'; return;
  }
  if (!o.mosso) {
    if (Math.hypot(P.x - o.P.x, P.y - o.P.y) < Math.max(8, h.forma.misura * 0.07) && !giro) return;
    o.mosso = true; ricorda([pz]); mostraFantasma(pz);
  }
  const v = Math.log(h.forma.misura / o.m), avanti = o.sfila || (o.inclina && !o.avanti) || Math.abs(v) < 0.16 ? 0 : (v - Math.sign(v) * 0.16) * 1.1;
  o.avanti += (tra(avanti, -1.2, 1.2) - o.avanti) * 0.25;
  o.piano.constant = o.c0 + o.avanti;
  const p = versoSchermo(P.x, P.y).ray.intersectPlane(o.piano, tmpB);
  if (!p) return;
  const qui = banco.worldToLocal(p.add(o.scarto)).clone();
  if (o.sfila) {
    const d = qui.clone().sub(o.origine), lungo = lungoLaVia(d, o.sfila, assiNelBanco().avanti), soglia = sogliaSfilato(pz);
    if (lungo > soglia || d.length() > soglia * 1.8) { o.molla = o.meta.clone().sub(qui); o.sfila = null; o.detto = performance.now() + 900; pz.luce = 1; vibra(22); }
    else qui.copy(o.origine).addScaledVector(o.sfila, lungo * 0.95);
  } else if (giro) girato(pz, giro);
  if (o.molla) { qui.add(o.molla.multiplyScalar(Math.exp(-(h.dt || 16) / 90))); if (o.molla.length() < 0.004) o.molla = null; }  // sfilato: raggiunge la mano senza scatti
  o.meta.copy(qui); (o.scia ||= scia({ salto: 0.5 })).avanti = remota ? 70 : 45; o.scia.letto({ x: qui.x, y: qui.y, z: qui.z }, ora);
  segnaVicino({ pz, get vicino() { return o.vicino; }, set vicino(x) { o.vicino = x; } });
  o.parole = o.sfila ? '🤏 tira: lo sfili' : performance.now() < o.detto ? '⇱ sfilato!' : o.vicino && !pz.aggiunto ? '🧲 lascia: va al suo posto' : `🤏 ${pz.nome}`;
}
function finisciInMano(o) {
  const pz = o.pezzo;
  pz.mano = null; togliFantasma();
  if (o.mosso && pezziBanco.includes(pz)) posaPezzo(pz, o.meta, o.origine);
}
function girato(pz, giro) {  // il giro del polso, nel verso in cui si vede
  const b = banco.getWorldQuaternion(tmpQ), w = nelloSchermo(giro);
  pz.rot.premultiply(tmpQ2.copy(b).invert().multiply(w).multiply(b));
}
function giraPezzo(pz, x, y) {  // x: attorno alla verticale dello schermo, y: in avanti
  const a = assiNelBanco();
  pz.rot.premultiply(tmpQ.setFromAxisAngle(a.su, x)).premultiply(tmpQ.setFromAxisAngle(a.destra, y));
}
function riprendi(h, o) {  // la stessa presa, contata da dov'è la mano adesso
  const P = h.punto, centro = banco.localToWorld(o.meta.clone());
  o.piano.setFromNormalAndCoplanarPoint(camera.getWorldDirection(new THREE.Vector3()), centro);
  const p = versoSchermo(P.x, P.y).ray.intersectPlane(o.piano, new THREE.Vector3());
  if (p) o.scarto = centro.sub(p);
  Object.assign(o, { c0: o.piano.constant, avanti: 0, m: h.forma.misura, P: { ...P }, molla: null });
}
const posaTutto = () => intesa.smetti(performance.now(), vive);  // le mani lasciano quello che tengono (un comando a voce, ↶)
function lasciaPrese() { posaTutto(); intesa.azzera(); vive = []; lettoreMani.azzera(); nomeInVolo(null); }

// La leggenda in alto (gesti e frasi), aperta la prima volta che si accendono i gesti
const G = (id, icona, nome, cosa) => ({ id, icona, nome, cosa });
const G_GIRA = G('gira', '🖐️', 'Passaci sopra la mano', 'gira'), G_TIENI = G('tieni', '✊', 'Afferralo', 'lo sposti e lo inclini'), G_DUE = G('doppia', '👐', 'Due mani ai lati', 'più grande, più piccolo');
const G_PEZZO = G('lavora', '🤏', 'Pizzica un pezzo', 'lo sfili e lo porti via'), G_SEPARA = G('apri', '✊✊', 'Tiralo ai lati', 'si apre nei suoi pezzi'), G_DITO = G('dito', '☝️', 'Indica', 'ti dice cos\'è, preme i tasti');
const GESTI_VISTA = {
  intero: [G_GIRA, G_TIENI, G_DUE, G_PEZZO, G_SEPARA, G_DITO],
  banco: [G_PEZZO, G_GIRA, G_TIENI, G_DUE, G_SEPARA, G_DITO],
  fila: [G('scorri', '🖐️', 'Mano di lato', 'scorri i pezzi'), G('pezzo', '🤏', 'Pizzica un pezzo', 'va al centro'), G_DUE, G_DITO],
  parete: [G('pezzo', '🤏', 'Pizzica un pezzo', 'lo prendi'), G('scorri', '🖐️', 'Mano di lato', 'cambi pagina'), G_DITO],
};
const FRASI_OLOGRAMMA = ['cos\'è questo', 'aprilo', 'passo passo', 'togli questo', 'rimontalo', 'giralo', 'no'];
const TUTTE_OLOGRAMMA = [
  ['Mentre muovi la mano', 'giralo · spostalo · aprilo · più grande · lascialo · mettilo qui · no (disfa) · no, giralo'],
  ['Indicando, o per nome', 'cos\'è questo · togli questo · prendi questo · solo questo · togli il coperchio · dov\'è il filtro · rimetti il manico · quanto pesa la base'],
  ['Guardarlo', 'gira a destra · a sinistra · da sopra · da sotto · da dietro · di lato · davanti · gira da solo · fermo'],
  ['Avvicinarlo', 'più grande · più piccolo · più su · più giù · a destra · a sinistra · al centro'],
  ['I pezzi', 'passo passo · dividilo · smontalo · rimontalo · i pezzi · in fila · prossimo · precedente · mostra tutti · intero'],
  ['Che cos\'è', 'cos\'è · di che materiale è · quanto misura · come si smonta · mostra i nomi · togli i nomi'],
  ['Effetti', 'esplodi · ricomponi · cambia stile'],
  ['Il resto', 'annulla · chiudi la leggenda · comandi · chiudi'],
  ['Trucchi', 'un po\' più grande · molto più grande · ancora (rifà l\'ultima) · con una mano tieni il modello, con l\'altra sfili i pezzi'],
];
let leggenda = null, voceDi = null, orecchioQui = null;
function mostraLeggenda(si) {
  if (si && !leggenda) {
    leggenda = leggendaMani({ contenitore: $('#hud'), gesti: gestiAdesso(), voci: FRASI_OLOGRAMMA, tutte: TUTTE_OLOGRAMMA, chiave: 'ologramma3', classe: 'olo',
      titolo: 'Muovi le mani come con una cosa vera, e intanto parlami: capisco da sola.',
      suFrase: (f) => { const c = capisciFrase(f, 'o', nomiPezzi()); if (c) sentita({ ...c, frase: f }); }, suCambio: () => requestAnimationFrame(postoLeggenda) });
    new ResizeObserver(postoLeggenda).observe(leggenda.el);
    if (voceDi) leggenda.microfono(...voceDi);
  } else if (!si && leggenda) { leggenda.togli(); leggenda = null; postoLeggenda(); }
}
const gestiAdesso = () => GESTI_VISTA[vista === 'banco' && fila ? 'fila' : vista === 'banco' || vista === 'parete' ? vista : 'intero'];
function postoLeggenda() {
  document.body.style.setProperty('--legge', leggenda?.aperta ? `${leggenda.el.offsetHeight + 8}px` : '0px'); spazio = null;
  if (vista === 'banco' && vistaAdattata && !fila) inquadraBanco();
}
function segnaGesti(...ids) { leggenda?.accendi(ids.filter(Boolean)); }

// --- La voce mentre le mani lavorano: le frasi arrivano dal programma sul PC (o, dal telefono, da orecchio_mani.js) ---------
// Le parole danno senso alle mani (vedi intenzioni_mani.js) e dicono di quale pezzo si parla: quello indicato, quello in mano, o
// chiamato per nome («togli il coperchio»). Torna falso se non era il caso: allora non si dice niente
let ultimaFrase = null, primaFrase = null, poi = 0, ultimoTolto = null, ultimaMossa = -1e9;
const nomiPezzi = () => [...new Set((vista === 'banco' ? pezziBanco : modello?.pezzi || []).map((p) => p.nome).filter((n) => n && n.length <= 40))].slice(0, 60);
const PLURALE = /\b(?:i|gli|le|dei|degli|delle|tutti|tutte|sono)\b/;
function seNonSiMuove(allora) {  // l'ha detto ma la mano resta ferma: lo fa lei
  const s = segnoVista(); clearTimeout(poi);
  poi = setTimeout(() => { if (maniAccese && Object.keys(s).every((k) => Math.abs(obiettivo[k] - s[k]) < 0.06)) allora(); }, 1300);
}
function pezziDetti(nome) {
  const n = nome.toLowerCase(), esatti = pezziBanco.filter((p) => p.nome.toLowerCase() === n);
  return esatti.length ? esatti : pezziBanco.filter((p) => senzaNumero(p.nome).toLowerCase() === n);
}
const FA_AL_PEZZO = {
  cose: (q) => { mostra(q[0]); raccontaPezzo(); }, materiale: (q) => { mostra(q[0]); raccontaPezzo('materiale'); }, misure: (q) => { mostra(q[0]); raccontaPezzo('misure'); },
  come_smonta: (q) => { mostra(q[0]); raccontaPezzo('smontaggio'); },
  solo(q) {
    ricorda([...pezziBanco]); soloUno = q[0];
    for (const p of pezziBanco) p.nascosto = !q.includes(p);
    scegli(q[0]); if (q.length < 2) inquadraPezzo(q[0]);
  },
  nascondi(q) { ricorda(q); for (const p of q) p.nascosto = true; scegli(null); suggerisci(`${inElenco(q)} nascost${q.length > 1 ? 'i' : 'o'}: «mostra tutti» per rivederlo.`, 4); },
  togli: (q) => togliPezzi(q), rimetti: (q) => rimettiPezzi(q), prendi: (q) => dammi(q[0]), dove: (q) => doveSono(q),
  vicino: (q) => { mostra(q[0]); inquadraPezzo(q[0]); },
};
const inElenco = (q) => (q.length > 1 ? `${q.length} «${nomeBase(q[0].nome)}»` : `«${q[0].nome}»`);
const mostra = (pz) => { pz.nascosto = false; pz.luce = 1; if (guida) chiudiGuida(); scegli(pz); };
function comandoPezzo(id, d) {
  if (d.pezzo && vista !== 'banco') apriBanco({ fermo: true });
  const SERVE = { togli: (p) => p.aPosto && !p.nascosto, rimetti: (p) => !p.aPosto || p.nascosto, nascondi: (p) => !p.nascosto };
  let q = d.pezzo ? pezziDetti(d.pezzo) : [questo()].filter(Boolean);
  if (id === 'rimetti' && !d.pezzo && !(q[0] && SERVE.rimetti(q[0]))) q = pezziBanco.includes(ultimoTolto) ? [ultimoTolto] : q;
  if (!q.length) return false;
  if (q.length > 1 && !PLURALE.test(d.frase || '')) { const s = SERVE[id]; q = [q.includes(scelto) && (!s || s(scelto)) ? scelto : (s && q.find(s)) || q[0]]; }  // «la vite»: una, quella che serve
  if (fila && !['cose', 'materiale', 'misure', 'come_smonta'].includes(id)) impostaFila(false);
  FA_AL_PEZZO[id](q); return true;
}
function togliPezzi(q) {  // «toglilo»: esce dalla sua strada e si posa lì accanto
  if (guida) { toccato(q[0]); return; }
  posaTutto(); senzaPeso();
  if (q[0].aggiunto) { scegli(q[0]); attrezzo('togli'); return; }
  const via = new THREE.Vector3(); q = q.filter((p) => p.aPosto || p.nascosto); if (!q.length) return;
  ricorda(q);
  for (const pz of q) {
    via.copy(pz.fuori && pz.fuori.length() > 0.04 ? pz.fuori : tmpB.copy(pz.casa).sub(centroBanco)); if (via.length() < 0.04) via.set(0, 1, 0);
    const lungo = Math.max(via.length() * forzaEsploso, pz.raggio * 2.1, 0.35);
    pz.posto.copy(pz.casa).addScaledVector(via.normalize(), lungo); pz.aPosto = false; pz.nascosto = false; pz.luce = 1; ultimoTolto = pz;
  }
  scegli(q[0]); aggiornaTasti(); if (vistaAdattata || Math.abs(obiettivo.zoom - 1) < 0.05) inquadraBanco();
  const prima = (q[0].nota?.prima || []).map((i) => smontaggio?.pezzi[i]).filter((p) => p?.aPosto && !p.nascosto && !q.includes(p));
  suggerisci(`⇱ ${inElenco(q)} via.${prima.length ? ` Dal vero prima andrebbe tolto «${nomeBase(prima[0].nome)}».` : ''} «Rimettilo» per rimontarlo.`, 5);
}
function rimettiPezzi(q) {
  posaTutto(); senzaPeso(); q = q.filter((p) => !p.aggiunto); if (!q.length) return;
  ricorda(q); banco.updateMatrixWorld(true);
  for (const pz of q) { pz.nascosto = false; pz.posto.copy(pz.casa); pz.rot.identity(); pz.s = 1; controllaScatto(pz); pz.luce = 1; }
  scegli(q[0]); aggiornaTasti(); if (vistaAdattata) inquadraBanco();
}
function doveSono(q) {  // si accende, e se è coperto dagli altri il modello si apre
  for (const p of q) p.nascosto = false;
  mostra(q[0]);
  let n = 0; const luce = setInterval(() => { for (const p of q) if (pezziBanco.includes(p)) p.luce = 1; if (++n > 6) clearInterval(luce); }, 380);
  const s = sulloSchermo(q[0].gruppo.localToWorld(ancoraDi(q[0]).clone()));
  if (obiettivo.esploso < 0.5 && siPuoAprire() && !q.includes(pezzoSottoMano(s.x, s.y))) { vistaEsplosa(true); suggerisci(`${inElenco(q)} sta dentro: apro il modello, così lo vedi.`, 5); }
}
function dammi(pz) {  // «prendi questo»: vola nella mano e la segue finché non lo lascia («lascialo», o chiudendo e riaprendo la mano)
  if (guida) chiudiGuida();
  pz.nascosto = false;
  const h = vive.find((x) => x.vista && x.stato === 'libera' && !intesa.opere.get(x.id)?.pezzo), o = h && !pz.mano && prendiInMano(h, pz);
  if (!o?.pezzo) { scegli(pz); pz.luce = 1; if (!h) suggerisci(`Fammi vedere la mano: ti do «${pz.nome}».`, 4); return; }
  ricorda([pz]); Object.assign(o, { tipo: 'segue', mosso: true, sfila: null });
  o.molla = o.scarto.clone().applyQuaternion(banco.getWorldQuaternion(new THREE.Quaternion()).invert()).divideScalar(Math.max(banco.getWorldScale(new THREE.Vector3()).x, 1e-6)); o.scarto.set(0, 0, 0);
  if (!intesa.affida(h, o)) { pz.mano = null; return; }
  mostraFantasma(pz);
}
function mettiQui() {  // «mettilo qui»: lascia quello che ha in mano; se no porta il pezzo scelto (o tutto il modello) dove indica il dito
  if (presaInMano()) { posaTutto(); return true; }
  if (performance.now() - ultimoDito.t > 3000) return false;
  if (vista !== 'banco' || !pezziBanco.includes(scelto)) { const c = cerchioFigura(); spostaFigura(ultimoDito.x - c.x, ultimoDito.y - c.y); return true; }
  const pz = scelto, centro = pz.gruppo.getWorldPosition(new THREE.Vector3()), piano = new THREE.Plane().setFromNormalAndCoplanarPoint(camera.getWorldDirection(new THREE.Vector3()), centro);
  const p = versoSchermo(ultimoDito.x, ultimoDito.y).ray.intersectPlane(piano, new THREE.Vector3()); if (!p) return false;
  ricorda([pz]); posaPezzo(pz, banco.worldToLocal(p), pz.gruppo.position.clone()); pz.luce = 1; return true;
}
// le frasi che, dette con un pezzo in mano (o «questo»), valgono per lui e non per tutto il modello
function alPezzo(id, quanto, d) {
  const p = presaInMano(), pz = p ? p.o.pezzo : d.questo && vista !== 'parete' && !fila ? questo() : null; if (!pz) return false;
  const giri = { gira_destra: [1, 0], gira_sinistra: [-1, 0], inclina_destra: [0.5, 0], inclina_sinistra: [-0.5, 0], gira_su: [0, -1], gira_giu: [0, 1] }[id];
  if (id === 'gira' && p) { pezzoGira(p); return true; }
  if (id === 'sposta') { if (!p) dammi(pz); else if (p.o.gira) { p.o.gira = false; riprendi(p.h, p.o); } return true; }
  const misura = { piu_grande: 1.4, piu_piccolo: 1 / 1.4 }[id], dritto = id === 'vista_davanti' && /dritt|raddrizza/.test(d.frase || '');
  if (!giri && !misura && !dritto && id !== 'gira') return false;
  if (!p) { scegli(pz); ricorda([pz]); } else if (!p.o.mosso) { p.o.mosso = true; ricorda([pz]); mostraFantasma(pz); }
  if (misura) pz.s = tra(pz.s * misura ** quanto, 0.1, 8);
  else if (dritto) pz.rot.copy(inSquadra(pz.rot));
  else { const [x, y] = giri || [1, 0]; giraPezzo(pz, x * 0.8 * quanto, y * 0.8 * quanto); }
  pz.aPosto = false; pz.luce = 1; return true;
}
function pezzoGira({ h, o }) {  // la strada fatta mentre lo diceva diventa un giro: il pezzo torna dov'era e gira
  const f = o.film?.find((x) => x.t >= performance.now() - 2600) || o.film?.[0], pz = o.pezzo;
  if (!o.mosso) { o.mosso = true; ricorda([pz]); mostraFantasma(pz); }
  if (o.gira) return;
  if (f) { o.meta.copy(f.posto); pz.rot.copy(f.rot); giraPezzo(pz, (h.punto.x - f.P.x) * 0.012, (h.punto.y - f.P.y) * 0.012); }
  Object.assign(o, { gira: true, sfila: null, molla: null, uP: { ...h.punto } });
}
function comeNonDetto() {  // «no», «non così»: disfa l'ultima cosa, delle mani o delle parole. Falso se non c'era niente: parlava d'altro
  const p = presaInMano(), adesso = performance.now(); clearTimeout(poi);
  if (p) { if (p.o.mosso) annulla(); else posaTutto(); return true; }
  if (intesa.correggi()) { finisciApertura(); return true; }
  const f = primaFrase;
  if (vista === 'banco' && storia.length && adesso - ultimaMossa < 7000 && ultimaMossa > (f?.t || 0) + 400) { annulla(); return true; }  // l'ultima cosa l'hanno fatta le mani
  primaFrase = null;
  if (f && adesso - f.t < 9000) {
    if (vista === 'banco' && storia.length > f.storia) annulla();
    if (vista === f.vista || vista === 'banco') { fermaGiro(); Object.assign(obiettivo, f.segno); mostraZoom(); aggiornaTasti(); }
    return true;
  }
  return false;
}
function comandoVoce(d) {
  let { id, quanto = 1 } = d;
  const no = /^no\b/.test(d.frase || '');
  if (id === 'no') return comeNonDetto();
  if (misurando && metro.viva && (id === 'lascia' || id === 'fermo')) { fermaMisura(); return true; }
  if (misurando && id === 'annulla') { metro.ultima(); return true; }
  if (id === 'ancora') { if (!ultimaFrase) return false; d = ultimaFrase; id = d.id; quanto *= d.quanto || 1; }
  clearTimeout(poi);
  if (!/^(leggenda|aiuto|silenzio|lascia|ancora)/.test(id)) primaFrase = { t: performance.now(), segno: segnoVista(), storia: storia.length, vista };
  const tieni = () => { if (!/^(leggenda|aiuto|fermo|chiudi|lascia)/.test(id)) ultimaFrase = { ...d, id, quanto }; };
  if (FA_AL_PEZZO[id] && (d.pezzo || !['cose', 'materiale', 'misure', 'come_smonta'].includes(id) || questo())) {
    if (comandoPezzo(id, d)) { tieni(); return true; }
    suggerisci('Quale pezzo? Indicalo con il dito, o dimmi come si chiama.', 4); return true;
  }
  if (alPezzo(id, quanto, d)) { tieni(); return true; }
  const gira = (x, y) => () => { giro = false; segna('#b-giro', false); giraDi(x * quanto, y * quanto); };
  const guarda = (x, y) => () => {  // da quel lato, per la strada più corta
    giro = false; segna('#b-giro', false);
    drizza(x, y + Math.round((obiettivo.ry - y) / PIENO) * PIENO);
  };
  const vai = (x, y) => () => { obiettivo.x = tra(obiettivo.x + x * quanto, -2, 2); obiettivo.y = tra(obiettivo.y + y * quanto, -1.5, 1.5); };
  const banco = (f) => () => { if (vista !== 'banco') apriBanco(); f?.(); };
  const pagina = (verso) => () => { if (guida) vaiAlPasso(guida.n + verso); else if (vista === 'banco' && fila) scorriFila(verso); else if (vista === 'banco') altroPezzo(verso); else if (vista === 'parete') cambiaPagina(verso); else if (vista === 'pezzo' && modello) scegliPezzo((pezzoVisto + verso + modello.pezzi.length) % modello.pezzi.length); };
  const zoom = (verso) => () => { if (!intesa.vuole('scala', { no, verso })) zoomVerso(obiettivo.zoom * 1.5 ** (quanto * verso)); };
  const fai = {
    piu_grande: zoom(1), piu_piccolo: zoom(-1),
    // detto e fatto con la mano: vedi intenzioni_mani.js. Se la mano non lo muove, un quarto di giro lo fa lei
    gira() { const g = gira(0.8, 0), r = intesa.vuole('gira', { no }); if (r > 1) return; if (maniInVista()) seNonSiMuove(() => { intesa.vuole(''); g(); }); else { intesa.vuole(''); g(); } },
    sposta() { if (intesa.vuole('sposta', { no }) < 2) suggerisci('🎙️ Muovi la mano: lo sposto con te.', 3); },
    apri() {
      if (vista === 'banco' ? pezziBanco.length < 2 : (modello?.pezzi.length || 0) < 2) { suggerisci('È un pezzo unico: di\' «dividilo» e trovo da sola dove si stacca.', 6); return; }
      if (puzzle) rimonta(); if (fila) impostaFila(false);
      if (vista !== 'banco' && vista !== 'intero') tornaIntero();
      const r = intesa.vuole('apri', { no }), tutto = () => { intesa.vuole(''); if (vista !== 'banco') apriBanco({ fermo: true }); vistaEsplosa(true); };
      if (!r) tutto(); else if (r < 2 || obiettivo.esploso < 0.12) seNonSiMuove(tutto);
    },
    qui: () => { if (!mettiQui()) suggerisci('Indicami dove, con il dito.', 3); }, lascia: () => { intesa.vuole(''); posaTutto(); },
    gira_destra: gira(0.8, 0), gira_sinistra: gira(-0.8, 0), inclina_destra: gira(0.4, 0), inclina_sinistra: gira(-0.4, 0), gira_su: gira(0, -0.4), gira_giu: gira(0, 0.4),
    gira_sempre: () => { giro = true; segna('#b-giro', true); }, fermo: () => { giro = false; segna('#b-giro', false); if (obiettivo.sciame) sciame(false); lancio.attivo = 0; intesa.vuole(''); posaTutto(); },
    vista_sopra: guarda(0.9, 0), vista_sotto: guarda(-0.9, 0), vista_dietro: guarda(0.12, Math.PI), vista_lato: guarda(0.12, -Math.PI / 2), vista_davanti: guarda(0.12, 0),
    su: vai(0, 0.3), giu: vai(0, -0.3), destra: vai(0.35, 0), sinistra: vai(-0.35, 0), centro: () => { obiettivo.x = 0; obiettivo.y = 0; drizza(tra(obiettivo.rx, -0.3, 0.3)); resetVista(); },
    annulla: () => { if (vista === 'banco' && (storia.length || guida?.n)) annulla(); else suggerisci('Non c\'è niente da annullare.', 2); },
    esplodi: () => { if (vista === 'banco') vistaEsplosa(true); else esplodi(true); }, ricomponi: () => { if (vista === 'banco') { if (puzzle || pezziBanco.some((p) => !p.aggiunto && !p.aPosto)) rimonta(); else vistaEsplosa(false); } else { esplodi(false); sciame(false); } },
    esploso: banco(() => vistaEsplosa(true)), componi: banco(), smonta: banco(() => smonta()), rimonta: () => { if (vista === 'banco') rimonta(); else tornaIntero(); },
    fila: banco(() => impostaFila(true)), pezzi: () => apriParete(), prossimo: pagina(1), precedente: pagina(-1), intero: () => { tornaIntero(); resetVista(); }, stile: () => cambiaStile(), colori: () => cambiaStile('colori'), stile_luce: () => cambiaStile('scansione'),
    leggenda: () => leggenda?.mostra(true), leggenda_via: () => leggenda?.mostra(false), aiuto: () => { leggenda?.mostra(true); leggenda?.elenco(true); },
    chiudi: () => $('#chiudi').click(),
    cose: () => raccontaPezzo(), materiale: () => raccontaPezzo('materiale'), misure: () => raccontaPezzo('misure'), come_smonta: () => { if (modello?.pezzi.length > 1) apriGuida(); else raccontaPezzo('smontaggio'); },
    misura: () => impostaMisura(true), misura_via: () => { impostaMisura(false); metro.svuota(); }, alto_vero: () => dimmiGrande(misuraDetta(d.frase || ''), quale(d.frase || '')),
    gravita: () => impostaPeso(true), gravita_via: () => senzaPeso(), insieme: () => impostaInsieme(true), sciolti: () => impostaInsieme(false),
    passo: () => apriGuida(), dividi: () => dividiDaSola(d.questo ? questo() : scelto), nomi: banco(() => impostaNomi(true)), nomi_via: () => impostaNomi(false),
    tutti: () => { if (vista === 'banco') $('#k-tutti').click(); }, silenzio: () => zitta(),
  }[id];
  if (!fai) return false;
  fai(); tieni();
  if (!/^(gira|sposta|apri|piu_grande|piu_piccolo|lascia|fermo|leggenda|aiuto|cose|materiale|misure|nomi|silenzio)$/.test(id)) intesa.scorda();
  return true;
}
function sentita(d) {  // una frase capita (o quasi)
  if (d.id === 'no') { if (comandoVoce(d)) suggerisci('↩️ Come non detto.', 2); return; }
  if (d.id) { leggenda?.detta(d.frase || ''); suggerisci(`🎙️ «${d.frase}»`, 1.6); comandoVoce(d); } else if (d.forse) suggerisci(`🎙️ Forse volevi dire «${d.forse}»?`, 2.5);
}
function statoVoce(si, perche, azione) { voceDi = [si, perche, azione]; leggenda?.microfono(si, perche, azione); }

// indossato: dal gomito (stimato: il braccio continua oltre il polso) alla punta del medio, oppure solo sulla mano
function aggiornaIndossa(m) {
  if (!m) { $('#gesto').textContent = indossa === 'braccio' ? '🦾 MOSTRA IL BRACCIO' : '🧤 MOSTRA LA MANO'; return; }
  const polso = m.p[0], medio = m.p[9], punta = m.p[12];
  const lungo = Math.hypot(medio.x - polso.x, medio.y - polso.y) || 1;
  const dx = (medio.x - polso.x) / lungo, dy = (medio.y - polso.y) / lungo;
  const mano = Math.max(Math.hypot(punta.x - polso.x, punta.y - polso.y), lungo);
  const da = indossa === 'braccio' ? { x: polso.x - dx * mano * 1.9, y: polso.y - dy * mano * 1.9 } : polso;
  const a = indossa === 'braccio' ? punta : { x: polso.x + dx * mano * 1.05, y: polso.y + dy * mano * 1.05 };
  const wDa = nelMondo(da.x, da.y), v = nelMondo(a.x, a.y).sub(wDa);
  Object.assign(posaIndossa, { pronta: true, x: wDa.x, y: wDa.y, ang: Math.atan2(v.y, v.x) - Math.PI / 2, s: v.length() / ALTEZZA });
  $('#gesto').textContent = indossa === 'braccio' ? '🦾 SUL BRACCIO' : '🧤 SULLA MANO';
}

// la mano robotica copia la tua: dai punti «veri» in metri (se ci sono), se no da quelli sullo schermo
const K_MANO = 6.5;
function aggiornaRobot(m) {
  if (!m) { $('#gesto').textContent = '🤖 MOSTRA LA MANO'; return; }
  const w = m.mondoLm, verso = video.classList.contains('specchio') ? -1 : 1;
  if (w?.length === 21) w.forEach((q, i) => posaBersaglio[i].set(q.x * K_MANO * verso, -q.y * K_MANO + 0.85, -q.z * K_MANO));
  else {
    const o = m.p[0], s = 1.3 / Math.max(m.misura * 2.2, 1);
    m.p.forEach((q, i) => posaBersaglio[i].set((q.x - o.x) * s, -(q.y - o.y) * s + 0.25, -((m.lm[i].z || 0) - (m.lm[0].z || 0)) * 4));
  }
  robotVisto = performance.now();
  $('#gesto').textContent = '🤖 TI COPIO';
}

// sulla parete: la mano aperta che passa di lato cambia pagina; le dita a pinza prendono un pezzo, aprirle lo lascia
function maniParete(m, adesso) {
  if (!m) { if (presa >= 0) lasciaPezzo(); $('#gesto').textContent = ''; storiaPalmo = []; evidenzia(-1); return; }
  if (m.pinza) {
    if (presa < 0) { const i = cellaVicina(m.puntoPinza.x, m.puntoPinza.y); if (i >= 0) { presa = i; evidenzia(i); } }
    const c = presa >= 0 ? cellaDi(presa) : null;
    if (c) {
      const w = parete.worldToLocal(nelMondo(m.puntoPinza.x, m.puntoPinza.y));
      c.position.lerp(w.setZ(0.4), 0.5);
      $('#gesto').textContent = '🤏 PRESO';
    }
    return;
  }
  if (presa >= 0) { lasciaPezzo(); return; }
  evidenzia(cellaVicina(m.indice.x, m.indice.y));
  if (m.gesto === 'Open_Palm') {
    $('#gesto').textContent = '✋ SCORRI';
    storiaPalmo.push({ x: m.palmo.x, t: adesso });
    storiaPalmo = storiaPalmo.filter((s) => adesso - s.t < 450);
    const dx = m.palmo.x - storiaPalmo[0].x;
    if (Math.abs(dx) > innerWidth * 0.22 && adesso - ultimoScorri > 900) { cambiaPagina(dx < 0 ? 1 : -1); ultimoScorri = adesso; storiaPalmo = []; }
  } else { storiaPalmo = []; $('#gesto').textContent = '🤏 PRENDI UN PEZZO'; }
}
function lasciaPezzo() { const i = presa; presa = -1; scegliPezzo(i); }

// l'indice puntato su un pezzo dice subito che cos'è; tenuto lì lo sceglie e apre la sua scheda. In fila la mano aperta che passa
// di lato scorre
function maniBanco(m, adesso = performance.now()) {
  const sulModello = vista === 'banco' || (vista === 'intero' && modello?.pezzi.length > 1 && !obiettivo.sciame);
  if (sulModello && m?.gesto === 'Pointing_Up') { segnaGesti('dito'); puntaPezzo(m, adesso); return true; }
  lasciaMira();
  if (m && fila && vista === 'banco' && m.gesto === 'Open_Palm') { segnaGesti('scorri'); scorriConLaMano(m, adesso); return true; }
  return false;
}
// «Questo»: il pezzo che ha in mano; se no quello che il dito ha indicato di più negli ultimi secondi (la frase arriva un attimo
// dopo); se no quello della scheda aperta, o quello che ha sotto la mano
const puntati = [], ultimoDito = { x: 0, y: 0, t: -1e9 };
function segnaPuntato(pz, P, t = performance.now()) {
  if (pz) puntati.push({ pz, t, P: { x: P.x, y: P.y } });
  while (puntati.length && t - puntati[0].t > 3500) puntati.shift();
}
const presaInMano = () => { for (const h of vive) { const o = intesa.opere.get(h.id); if (o?.pezzo) return { h, o }; } return null; };
const maniInVista = () => vive.some((h) => h.vista);
function questo() {
  const p = presaInMano(); if (p) return p.o.pezzo;
  segnaPuntato(null);
  const ultimo = puntati[puntati.length - 1];
  if (ultimo && vista === 'intero' && modello?.pezzi.length > 1) {  // indicava il modello intero: il pezzo sotto il dito
    apriBanco({ fermo: true }); const pz = pezzoSottoMano(ultimo.P.x, ultimo.P.y);
    puntati.length = 0; if (pz) puntati.push({ ...ultimo, pz });
    return pz;
  }
  const voti = new Map(); let meglio = null;
  for (const x of puntati) if (pezziBanco.includes(x.pz)) { voti.set(x.pz, (voti.get(x.pz) || 0) + 1); if (!meglio || voti.get(x.pz) > voti.get(meglio)) meglio = x.pz; }
  if (meglio) return meglio;
  if (pezziBanco.includes(scelto)) return scelto;
  if (vista === 'banco') for (const h of vive) if (h.vista && h.stato === 'libera') { const pz = pezzoSottoMano(h.punto.x, h.punto.y); if (pz) return pz; }
  return null;
}
function lasciaMira() { if (mira.pz) nomeInVolo(null); mira.pz = null; mira.progresso = 0; }
function puntaPezzo(m, adesso) {
  const P = m.indice, suoi = vista === 'banco', pz = suoi ? pezzoSottoMano(P.x, P.y) : figuraSotto(P) ? modello : null;
  segnaPuntato(pz, P, adesso);
  if (pz !== mira.pz) { mira.pz = pz; mira.da = adesso; mira.fatto = false; }
  $('#gesto').textContent = '';
  if (!pz) { mira.progresso = 0; nomeInVolo(null); return; }
  if (suoi) { pz.luce = Math.max(pz.luce, 0.35); nomeInVolo(pz, P.x, P.y); }  // si accende appena il dito ci passa sopra
  mira.progresso = mira.fatto ? 0 : Math.min(1, (adesso - mira.da) / ATTESA_MIRA);
  if (mira.progresso < 1 || mira.fatto) return;
  mira.fatto = true; mira.progresso = 0; vibra(15);
  if (!suoi) { apriBanco({ fermo: true }); const suo = pezzoSottoMano(P.x, P.y); Object.assign(mira, { pz: suo, da: adesso, fatto: true }); if (suo) scegli(suo); return; }
  pz.luce = 1; if (fila) centraInFila(pz); else scegli(pz);
}
function scorriConLaMano(m, adesso) {
  $('#gesto').textContent = '✋ SCORRI';
  storiaPalmo.push({ x: m.palmo.x, t: adesso });
  storiaPalmo = storiaPalmo.filter((s) => adesso - s.t < 450);
  const dx = m.palmo.x - storiaPalmo[0].x;
  if (Math.abs(dx) > innerWidth * 0.18 && adesso - ultimoScorri > 700) { scorriFila(dx < 0 ? 1 : -1); ultimoScorri = adesso; storiaPalmo = []; }
}

// Il riconoscimento lavora su un filo a parte (occhio_mani.js), così l'ologramma non si ferma mai ad aspettarlo; dove il
// browser non lo sa fare, o se si rompe, si riconosce nella pagina come prima
let occhio = null, occhioRotto = false, tempoOcchio = null, risultatiMani = 0;
async function preparaOcchio() {
  if (occhio) return true;
  if (occhioRotto) return false;
  try {
    const { occhioMani } = await import('./occhio_mani.js');
    occhio = await occhioMani({ base: MP, modello: MODELLO_MANI, prima: TELEFONO ? 'CPU' : 'GPU',
      suRisultato: (ris, t) => { nitidezza.lettura(occhio?.costo); if (maniAccese) { try { suMani(lisciaMani.liscia(ris, t), t); } catch (e) { console.warn(e); } } },
      suScelta: (s) => { if (s.mani === 1 && maniAccese) suggerisci('✋ Per andare fluida seguo una mano alla volta: per ingrandire usa due dita sullo schermo.', 7); } });
    occhio.seSiRompe = () => {
      occhio?.chiudi(); occhio = null; occhioRotto = true;
      if (maniAccese) preparaMani().catch(() => {});
    };
    return true;
  } catch (e) { console.warn('mani: riconosco nella pagina', e); occhio = null; occhioRotto = true; return false; }
}
async function accendiMani(soloAccendi = false) {
  if (maniAccese) { if (!soloAccendi) fermaMani(); return true; }
  if (window.__provaMani) { maniAccese = true; segna('#b-mani', true); gestiAccesi(true); return true; }  // per le prove: mani finte, senza fotocamera
  if (!flusso && !(await fotocamera(true))) return false;
  suggerisci('Carico il riconoscimento delle mani…', 4);
  clearTimeout(tempoOcchio);
  try { if (!(await preparaOcchio())) await preparaMani(); } catch { suggerisci('Non riesco a caricare il riconoscimento delle mani (internet?).'); return false; }
  maniAccese = true; segna('#b-mani', true); nitidezza.mani(true);
  gestiAccesi(true);
  // ogni immagine nuova della telecamera appena arriva (fino a 60 al secondo), con i punti lisciati; se il
  // riconoscimento costa troppo si salta qualche immagine (vedi mani_lisce.js)
  let ultimo = -1;
  timerMani = setInterval(() => {
    const adesso = performance.now();
    if (!video.videoWidth || video.currentTime === ultimo) return;
    if (occhio) {  // sempre l'immagine più recente, appena il filo a parte ha finito quella di prima
      if (!occhio.libero) return;
      ultimo = video.currentTime;
      try { occhio.guarda(video, adesso); } catch { /* il video non è ancora pronto */ }
      return;
    }
    if (!riconoscitore || !passoMani.pronto(adesso)) return;
    ultimo = video.currentTime;
    try {
      const ris = lisciaMani.liscia(riconoscitore.recognizeForVideo(video, adesso), adesso);
      passoMani.misura(adesso, performance.now());
      suMani(ris);
    } catch { /* un fotogramma perso */ }
  }, 12);
  return true;
}
// i gesti accesi: la leggenda in alto, e la voce che comanda senza dire «Morgana» (nel PC la sente il programma)
function gestiAccesi(si) {
  mostraLeggenda(si && !robot && !indossa);
  if (!si) lasciaPrese();
  preparaFrasi().catch(() => {});
  clearInterval(tempoPezzi); pezziDettiAlPc = '';
  if (si && NEL_PC && parent !== window) tempoPezzi = setInterval(diciPezzi, 1500);  // come si chiamano i pezzi, così «togli il coperchio» si capisce
  if (NEL_PC) { if (parent !== window) parent.postMessage({ tipo: 'gesti_ologramma', attivi: si, pezzi: si ? nomiPezzi() : [] }, location.origin); else statoVoce(false, 'Qui non ti sento'); }
  else if (si) ascoltaQui(); else { orecchioQui?.ferma(); orecchioQui = null; }
}
let tempoPezzi = 0, pezziDettiAlPc = '';
function diciPezzi() {
  const nomi = nomiPezzi(), k = nomi.join('|');
  if (k !== pezziDettiAlPc) { pezziDettiAlPc = k; parent.postMessage({ tipo: 'pezzi_ologramma', pezzi: nomi }, location.origin); }
}
function accendiVoceSola(voceSola, si) { voceSola(si); orecchioQui?.ferma(); orecchioQui = null; if (maniAccese) ascoltaQui(); }
async function ascoltaQui() {  // dal telefono: le frasi le sente lui e le capisce il PC (niente esce dai tuoi dispositivi); senza PC, vedi orecchio_mani.js
  statoVoce(false, 'Tra un attimo ti sento');
  let voceSola;
  try {
    const m = await import('./orecchio_mani.js'); voceSola = m.voceSola;
    const o = await m.orecchioMani({ dove: 'o', suFrase: sentita, pezzi: nomiPezzi, vede: () => performance.now() - ultimaMano < 6000, avvisa: suggerisci });
    if (!maniAccese || orecchioQui) { o.ferma(); return; }
    orecchioQui = o; statoVoce(true, o.sola ? 'con Groq' : '', o.sola ? { testo: 'Spegni', fai: () => accendiVoceSola(voceSola, false) } : null);
  } catch (e) { statoVoce(false, e?.message || 'Non ti sento', e?.accendi ? { testo: '🎙️ Accendi', fai: () => accendiVoceSola(voceSola, true) } : null); }
}
function fermaMani() {
  clearInterval(timerMani); maniAccese = false; segna('#b-mani', false); $('#gesto').textContent = '';
  nitidezza.mani(false);
  clearTimeout(tempoOcchio);  // spente da un po': si libera la memoria del riconoscimento (si ricarica se servono)
  tempoOcchio = setTimeout(() => { if (!maniAccese && occhio) { occhio.chiudi(); occhio = null; } }, 60000);
  ultimeMani = []; previsti.clear(); lasciaTasto(); gestiAccesi(false);
  const c = $('#mani').getContext('2d'); c.clearRect(0, 0, $('#mani').width, $('#mani').height);
  if (indossa) { indossa = ''; posaIndossa.pronta = false; }
  presa = -1;
  aggiornaVisibilita(); aggiornaTasti();
}
$('#b-mani').onclick = () => accendiMani();

// --- 🪟 La vetrina: lo schermo come la teca di un ologramma vero ------------------------------------------------------
// Gli ologrammi «veri» dei video sono schermi trasparenti dentro una teca: il nero non si vede, la figura di luce sembra
// sospesa lì dentro e chi si sposta la vede da un altro lato. Su uno schermo normale si ottiene lo stesso con la webcam:
// segue gli occhi di chi guarda e la vista cambia come da una finestra (la prospettiva «fuori asse»: lo schermo è il
// vetro, la figura sta dietro, dentro una teca di righe di luce). Il fondo diventa nero e le mani, fantasmi di luce,
// comandano tutto. Il viso si riconosce qui nella pagina (MediaPipe): le immagini non vanno da nessuna parte
const MODELLO_VOLTO = 'https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task';
let volto = null, timerVolto = null;
// dove sono gli occhi: x e y in mezzi schermi dal centro, z la distanza (1 = quella di quando si è accesa la vetrina)
const testa = { x: 0, y: 0, z: 1, base: null, visto: 0 };
const sguardo = { x: 0, y: 0, z: 1 };  // lo stesso, ammorbidito a ogni fotogramma
const GUADAGNO = { x: 3.2, y: 3.0 };   // quanto si sposta l'occhio della scena per uno spostamento della testa nell'immagine
async function preparaVolto() {
  if (volto) return volto;
  const { FilesetResolver, FaceLandmarker } = await import(MP + '/vision_bundle.mjs');
  const file = await FilesetResolver.forVisionTasks(MP + '/wasm');
  for (const delegate of ['GPU', 'CPU']) {
    try {
      volto = await FaceLandmarker.createFromOptions(file, { baseOptions: { modelAssetPath: MODELLO_VOLTO, delegate },
        runningMode: 'VIDEO', numFaces: 1, minFaceDetectionConfidence: 0.5, minTrackingConfidence: 0.5 });
      return volto;
    } catch (e) { if (delegate === 'CPU') throw e; }
  }
}
function suVolto(r) {
  const lm = r?.faceLandmarks?.[0], ora = performance.now();
  if (!lm) {  // nessuno davanti: dopo un attimo la vista torna dritta
    if (ora - testa.visto > 1200) { testa.x *= 0.9; testa.y *= 0.9; testa.z += (1 - testa.z) * 0.1; }
    return;
  }
  const a = lm[468] || lm[33], b = lm[473] || lm[263];  // le pupille (se no gli angoli degli occhi)
  const vw = video.videoWidth || 1280, vh = video.videoHeight || 720;
  const cx = (a.x + b.x) / 2, cy = (a.y + b.y) / 2, occhi = Math.hypot((a.x - b.x) * vw, (a.y - b.y) * vh) / vw;
  if (!occhi) return;
  if (!testa.base) testa.base = { x: cx, y: cy, occhi };
  else {  // chi si sposta e ci resta: piano piano quella diventa la vista dritta
    testa.base.x += (cx - testa.base.x) * 0.004; testa.base.y += (cy - testa.base.y) * 0.004;
    testa.base.occhi += (occhi - testa.base.occhi) * 0.004;
  }
  testa.visto = ora;
  // nell'immagine (non specchiata) chi va alla sua destra va a sinistra: l'occhio della scena va a destra
  const x = tra((testa.base.x - cx) * GUADAGNO.x, -1.4, 1.4), y = tra((testa.base.y - cy) * GUADAGNO.y, -1.1, 1.1);
  const z = tra(testa.base.occhi / occhi, 0.6, 1.7);  // più vicino = occhi più distanti nell'immagine
  testa.x += (x - testa.x) * 0.5; testa.y += (y - testa.y) * 0.5; testa.z += (z - testa.z) * 0.5;
}
function avviaVolto() {
  clearInterval(timerVolto);
  let ultimo = -1;
  timerVolto = setInterval(() => {
    if (!finestra || !volto || !video.videoWidth || video.currentTime === ultimo) return;
    ultimo = video.currentTime;
    try { suVolto(volto.detectForVideo(video, performance.now())); } catch { /* un fotogramma perso */ }
  }, TELEFONO ? 90 : 50);
}
async function impostaFinestra(si = !finestra) {
  if (si === finestra) return;
  if (!si) { spegniFinestra(); suggerisci('🪟 Vetrina spenta.', 3); return; }
  if (renderer.xr.isPresenting) return;
  if (indossa) await impostaIndossa('');
  if (robot) await impostaRobot(false);
  segna('#b-vetrina', true);
  const prova = !!window.__provaVolto;  // per le prove: niente fotocamera, il viso arriva da suVolto
  if (!prova) {
    if (TELEFONO && lato !== 'user' && !remota) { lato = 'user'; if (flusso) fotocamera(false); }  // serve quella davanti
    if (!flusso && !(await fotocamera(true))) { segna('#b-vetrina', false); return; }
    suggerisci('🪟 Carico il riconoscimento del viso…', 4);
    try { await preparaVolto(); } catch { segna('#b-vetrina', false); suggerisci('Non riesco a caricare il riconoscimento del viso (internet?).', 6); return; }
  }
  finestra = true;
  Object.assign(testa, { x: 0, y: 0, z: 1, base: null, visto: performance.now() });
  document.body.classList.add('vetrina');
  if (!prova) { avviaVolto(); accendiMani(true); }
  aggiornaTasti();
  suggerisci(TELEFONO ? '🪟 Vetrina: tieni il telefono davanti al viso e spostalo piano: vedi il modello da un lato e dall\'altro, come dentro una teca.'
    : '🪟 Vetrina: lo schermo è il vetro di una teca. Muovi la testa (a mezzo metro, col viso nella webcam): vedi il modello di lato, da sopra, più da vicino. Le ✋ mani lo comandano.', 11);
}
function spegniFinestra() {
  finestra = false; clearInterval(timerVolto); timerVolto = null;
  document.body.classList.remove('vetrina');
  Object.assign(sguardo, { x: 0, y: 0, z: 1 });
  camera.updateProjectionMatrix();
  aggiornaTasti();
}
$('#b-vetrina').onclick = () => impostaFinestra();
// la prospettiva della finestra: l'occhio della scena dove sono gli occhi veri, lo schermo fermo come un vetro. Il vetro
// sta un po' davanti al modello (così il modello è dentro la teca); con la testa dritta la vista è quella di sempre
const vetro = { centro: new THREE.Vector3(), H: 1, W: 1 };
const vetroRiflesso = $('#vetro');
const asseD = new THREE.Vector3(), asseS = new THREE.Vector3(), asseI = new THREE.Vector3();
function proiezioneFinestra(mira) {
  const Dm = camera.position.distanceTo(mira), D = Dm - Math.min(1.0, Dm * 0.3);
  asseD.set(1, 0, 0).applyQuaternion(camera.quaternion); asseS.set(0, 1, 0).applyQuaternion(camera.quaternion);
  asseI.set(0, 0, 1).applyQuaternion(camera.quaternion);
  const H = D * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)), W = H * camera.aspect;
  vetro.centro.copy(mira).addScaledVector(asseI, Dm - D); vetro.H = H; vetro.W = W;
  const ex = sguardo.x * W, ey = sguardo.y * H, ez = D * sguardo.z, k = camera.near / ez;
  camera.position.copy(vetro.centro).addScaledVector(asseD, ex).addScaledVector(asseS, ey).addScaledVector(asseI, ez);
  camera.projectionMatrix.makePerspective((-W - ex) * k, (W - ex) * k, (H - ey) * k, (-H - ey) * k, camera.near, camera.far);
  camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert();
}
// la teca: dagli spigoli dello schermo le righe vanno in fondo, con qualche cornice lungo la strada e la griglia del
// pavimento (più tenui in fondo). Ferma col vetro: è lei che fa sentire la profondità quando si muove la testa
const scatola = (() => {
  const g = new THREE.Group();
  const m = new THREE.LineBasicMaterial({ color: 0x7dd3fc, vertexColors: true, transparent: true, opacity: 0,
                                         blending: THREE.AdditiveBlending, depthWrite: false });
  let linee = null, forma = 0, luce = 0;
  const PROF = 2.4;  // quanto è profonda, in mezze altezze dello schermo
  function costruisci(a) {
    if (linee) { g.remove(linee); linee.geometry.dispose(); }
    const p = [], c = [];
    const seg = (x1, y1, z1, x2, y2, z2) => {
      p.push(x1, y1, z1, x2, y2, z2);
      for (const z of [z1, z2]) { const v = 1 - 0.7 * (-z / PROF); c.push(v, v, v); }
    };
    const anello = (z) => { seg(-a, -1, z, a, -1, z); seg(-a, 1, z, a, 1, z); seg(-a, -1, z, -a, 1, z); seg(a, -1, z, a, 1, z); };
    for (const [x, y] of [[-a, -1], [a, -1], [-a, 1], [a, 1]]) seg(x, y, 0, x, y, -PROF);
    for (let i = 1; i <= 4; i++) anello(-PROF * i / 4);
    for (let j = 1; j < 6; j++) { const x = -a + (2 * a * j) / 6; seg(x, -1, 0, x, -1, -PROF); }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.Float32BufferAttribute(p, 3));
    geo.setAttribute('color', new THREE.Float32BufferAttribute(c, 3));
    linee = new THREE.LineSegments(geo, m); linee.frustumCulled = false;
    g.add(linee); forma = a;
  }
  g.visible = false;
  scena.add(g);
  return {
    colora(col) { m.color.set(col); },
    anima(dt) {
      const si = finestra && !renderer.xr.isPresenting;
      luce += ((si ? 1 : 0) - luce) * Math.min(1, dt * 4);
      g.visible = luce > 0.01;
      if (!g.visible) return;
      if (Math.abs(forma - camera.aspect) > 1e-3) costruisci(camera.aspect);
      m.opacity = 0.32 * luce;
      g.position.copy(vetro.centro); g.quaternion.copy(camera.quaternion); g.scale.setScalar(vetro.H);
    },
  };
})();

// --- Sul tavolo vero e nel visore (WebXR) --------------------------------------------------------------------------------
// «Sul tavolo»: il telefono Android con ARCore, il modello appoggiato dove si tocca. «Nel visore»: il modello davanti a sé, da
// prendere con le mani (visore.js). Tutti e due vogliono l'indirizzo HTTPS
let mirino = null, fonteColpi = null, appoggiato = false, elencoVisore = -1;  // l'elenco dei pezzi sul pannello: a che pagina è (-1: i tasti)
const VISORE = /Quest|OculusBrowser|Pico|Android XR|VisionOS|Wolvic|HoloLens/i.test(navigator.userAgent);
const qGiu = new THREE.Quaternion(), pGiu = new THREE.Vector3(), sGiu = new THREE.Vector3(), mGiu = new THREE.Matrix4();
const vr = visore({ renderer, scena, camera, mondo, banco, api: {
  // il pezzo a portata di mano (i punti della sua superficie), o tutto il modello se è intero o tenuto insieme
  cerca(punto, largo) {
    let meglio = null, dMin = largo;
    const guarda = (sup, pz) => {
      const pos = sup?.geometry.getAttribute('position')?.array; if (!pos) return; sup.updateWorldMatrix(true, false);
      const k = sup.getWorldScale(sGiu).x, p = sup.worldToLocal(pGiu.copy(punto)), passo = Math.max(1, Math.floor(pos.length / 3 / 2600)) * 3; let d = Infinity;
      for (let i = 0; i < pos.length; i += passo) d = Math.min(d, (pos[i] - p.x) ** 2 + (pos[i + 1] - p.y) ** 2 + (pos[i + 2] - p.z) ** 2);
      d = Math.sqrt(d) * k; if (d < dMin) { dMin = d; meglio = { pz, d }; }
    };
    if (vista === 'banco') { for (const pz of pezziBanco) if (!pz.nascosto) guarda(pz.parti.sup, insieme ? null : pz); } else guarda(disegno.sup, null);
    return meglio;
  },
  mira(o, d) {
    const r = new THREE.Raycaster(o, d, 0, 6), prova = (m, pz) => { const c = m && r.intersectObject(m, false)[0]; return c ? [{ pz, d: c.distance }] : []; };
    const c = vista === 'banco' ? pezziBanco.filter((p) => !p.nascosto).flatMap((p) => prova(p.parti.pelle, insieme ? null : p)) : prova(disegno.pelle, null);
    return c.sort((a, b) => a.d - b.d)[0] || null;
  },
  prendi(pz) { ricorda([pz]); lancio.attivo = 0; pz.nelVisore = { da: pz.gruppo.position.clone(), rot: pz.rot.clone(), vicino: false }; scegli(pz); pz.luce = 1; mostraFantasma(pz); },
  muovi(pz, m) {
    banco.updateWorldMatrix(true, false); mGiu.copy(banco.matrixWorld).invert().multiply(m).decompose(pGiu, qGiu, sGiu); pz.gruppo.position.copy(pGiu); pz.gruppo.quaternion.copy(qGiu); pz.rot.copy(qGiu);
    if (pz.nelVisore && !pesi) segnaVicino(Object.assign(pz.nelVisore, { pz }));
  },
  lascia(pz) { const n = pz.nelVisore; pz.nelVisore = null; if (!n || !pezziBanco.includes(pz)) return; posaPezzo(pz, pz.gruppo.position.clone(), n.da); togliFantasma(); aggiornaTasti(); },
  misurando: () => misurando,
  punto(p, largo) {  // un capo del metro: sulla superficie se è a portata, se no a mezz'aria
    let buono = null, dMin = largo * 0.6; const prova = (sup, o) => {
      const pos = sup?.geometry.getAttribute('position')?.array; if (!pos) return; sup.updateWorldMatrix(true, false); const k = sup.getWorldScale(sGiu).x, l = sup.worldToLocal(pGiu.copy(p));
      for (let i = 0; i < pos.length; i += 3) { const d = Math.sqrt((pos[i] - l.x) ** 2 + (pos[i + 1] - l.y) ** 2 + (pos[i + 2] - l.z) ** 2) * k; if (d < dMin) { dMin = d; buono = { o, p: new THREE.Vector3().fromArray(pos, i) }; } }
    };
    if (vista === 'banco') { for (const pz of pezziBanco) if (!pz.nascosto) prova(pz.parti.sup, pz.gruppo); } else prova(disegno.sup, null);
    figura.updateWorldMatrix(true, false); return buono || { o: null, p: figura.worldToLocal(p.clone()) };
  },
  segna: (a, b) => metro.segna(a, b), ferma: () => fermaMisura(),
  diritto: () => !!pesi,  // con i pezzi appoggiati il banco resta in piano
  posato: () => vr.appoggia(),
  vibra: (id) => vr.vibra(id), suggerisci: (t) => suggerisci(t, 6),
  dice() {
    const d = scelto && vista === 'banco' ? datiDi(scelto) : modello?.pezzi.length === 1 ? datiDelPezzo(modello.pezzi[0]) : null, mm = d?.mm;
    const m = metro.viva || metro.lista.at(-1), v = m && misurando && m.a && m.b ? metro.distanza(m) : 0;
    return { titolo: elencoVisore >= 0 ? 'I pezzi' : scelto && vista === 'banco' ? scelto.nome : modello?.oggetto || modello?.nome || 'Ologramma',
             dati: v ? `📏 ${lungo(v)}` : mm ? mm.map(formatoMm).join(' × ') : modello && mmPerMisura() ? `×${(mondo.scale.x * 1000 / mmPerMisura()).toFixed(2).replace('.', ',')} del vero` : '',
             testo: ($('#aiuto').style.opacity !== '0' && !/^(Clic|Tocca un|Trascina)|rotellina/.test($('#aiuto').textContent) && $('#aiuto').textContent) || d?.funzione || modello?.funzione || 'Pizzica un pezzo per prenderlo; con due mani lo fai grande o piccolo.' };
  },
  tasti() {
    if (elencoVisore >= 0) {
      const da = elencoVisore * 10, l = pezziBanco.slice(da, da + 10).map((pz, i) => ({ id: `p${da + i}`, testo: `${pz.nascosto ? '🚫 ' : ''}${pz.nome}`, acceso: pz === scelto }));
      return [...l, { id: 'indietro', testo: '← Tasti' }, ...(pezziBanco.length > 10 ? [{ id: 'altri', testo: 'Altri →' }] : [])];
    }
    const b = vista === 'banco', piu = (modello?.pezzi.length || 0) > 1;
    return [{ id: 'apri', testo: b ? '🧩 Ricomponi' : piu ? '🧩 Apri' : '🧩 Sul banco', acceso: b }, b && piu && { id: 'esploso', testo: '💥 Esploso', acceso: obiettivo.esploso > 0.5 },
            { id: 'peso', testo: '⚖️ Peso', acceso: !!pesi }, { id: 'misura', testo: '📏 Misura', acceso: misurando }, b && piu && { id: 'pezzi', testo: '🔎 Pezzi' },
            b && piu && { id: 'insieme', testo: '🔒 Insieme', acceso: insieme }, b && storia.length > 0 && { id: 'annulla', testo: '↶ Annulla' }, metro.lista.length > 0 && { id: 'pulisci', testo: '🧹 Via misure' },
            { id: 'vero', testo: '📐 Grandezza vera' }, { id: 'tavolo', testo: '⬇️ Sul tavolo' }, { id: 'aspetto', testo: '🎨 Aspetto' }, { id: 'esci', testo: '✕ Esci' }].filter(Boolean);
  },
  premi(id) {
    if (id[0] === 'p' && Number(id.slice(1)) >= 0) { const pz = pezziBanco[Number(id.slice(1))]; if (pz) { if (pz.nascosto) { pz.nascosto = false; aggiornaVisibilita(); } scegli(pz); let n = 0; const lampo = setInterval(() => { pz.luce = 1; if (++n > 6) clearInterval(lampo); }, 300); } return; }
    ({ apri: () => (vista === 'banco' ? chiudiBanco() : apriBanco()), esploso: () => vistaEsplosa(), peso: () => (pesi ? rimonta() : impostaPeso(true)), misura: () => impostaMisura(!misurando), pezzi: () => { elencoVisore = 0; },
       indietro: () => { elencoVisore = -1; }, altri: () => { elencoVisore = (elencoVisore + 1) % Math.ceil(pezziBanco.length / 10); }, insieme: () => impostaInsieme(!insieme), annulla: () => annulla(), pulisci: () => metro.svuota(),
       tavolo: () => vr.appoggia(true), esci: () => vr.esci(), aspetto: () => { const n = Object.keys(STILI); cambiaStile(n[(n.indexOf(stile) + 1) % n.length]); },
       vero() { const k = mmPerMisura(); if (!k) { suggerisci('Non so quanto è grande davvero: scrivilo nel metro (📏) prima di entrare, o dimmelo: «è alto 30 centimetri».', 8); return; } vr.grande(k / 1000); suggerisci('📐 Ecco: è grande come quello vero.', 4); } })[id]?.();
    if (vista !== 'banco') elencoVisore = -1;
  },
  entrato(modo) {
    if (flusso) fotocamera(false); if (finestra) impostaFinestra(false); if (indossa) impostaIndossa(''); if (robot) impostaRobot(false); if (vista === 'parete' || vista === 'pezzo') tornaIntero(); if (fila) impostaFila(false); if (taglio) impostaTaglio(false);
    chiudiGuida(); chiudiFogli(); fermaGiro(); posaTutto(); resetVista(); drizza(0); Object.assign(obiettivo, { x: 0, y: 0 }); elencoVisore = -1; mondo.visible = false; $('#sfondo').hidden = modo === 'immersive-ar';
    if (pesi) lastra.grande(...lastra.misure); for (const m of COLORATI) if (m.uniforms.riduci) m.uniforms.riduci.value = 0.6;
    setTimeout(() => { aggiornaVisibilita(); aggiornaTasti(); }, 0);
    suggerisci('Pizzica il modello per spostarlo, con due mani lo fai grande o piccolo. I tasti si toccano con l\'indice.', 14);
  },
  uscito() {
    mondo.visible = true; $('#sfondo').hidden = false; camera.fov = 42; camera.scale.setScalar(1); for (const m of COLORATI) if (m.uniforms.riduci) m.uniforms.riduci.value = 1;
    setTimeout(() => { misura = ''; ridimensiona(); if (pesi) { lastra.grande(...lastra.misure); drizza(0.36); inquadraLastra(); } aggiornaVisibilita(); aggiornaTasti(); }, 0);
  },
} });
const vrDelVisore = vr.anima;
vr.anima = (fotogramma, dt) => {
  vrDelVisore(fotogramma, dt);
  if (!fonteColpi || !mirino || appoggiato) return;
  const posa = fotogramma.getHitTestResults(fonteColpi)[0]?.getPose(renderer.xr.getReferenceSpace());
  mirino.visible = Boolean(posa); if (posa) mirino.matrix.fromArray(posa.transform.matrix);
};
async function preparaTavolo() {
  if (!navigator.xr) return;
  if ((VISORE || !TELEFONO) && await vr.prepara()) {
    $('#b-visore').hidden = false;
    $('#b-visore').onclick = async () => { chiudiFogli(); if (!(await vr.entra())) suggerisci('Il visore non è partito: controlla che sia acceso e collegato.', 6); };
  }
  if (VISORE || !(await navigator.xr.isSessionSupported('immersive-ar').catch(() => false)) || !$('#b-visore').hidden) return;
  $('#b-tavolo').hidden = false;
  $('#b-tavolo').onclick = async () => {
    const sessione = await navigator.xr.requestSession('immersive-ar', { requiredFeatures: ['hit-test'],
      optionalFeatures: ['dom-overlay'], domOverlay: { root: $('#hud') } }).catch(() => null);
    if (!sessione) { suggerisci('La realtà aumentata non è partita su questo telefono.'); return; }
    if (flusso) fotocamera(false);
    if (vista !== 'intero') tornaIntero();
    if (robot) impostaRobot(false);
    impostaMisura(false); resetVista(); stato.zoom = 1; stato.px = 0; stato.py = 0;
    $('#sfondo').hidden = true;
    renderer.xr.setReferenceSpaceType('local');
    await renderer.xr.setSession(sessione);
    const spazio = await sessione.requestReferenceSpace('viewer');
    fonteColpi = await sessione.requestHitTestSource({ space: spazio });
    mirino = new THREE.Mesh(new THREE.RingGeometry(0.06, 0.08, 40).rotateX(-Math.PI / 2),
                            new THREE.MeshBasicMaterial({ color: STILI[stile].anelli[0], transparent: true, opacity: 0.9 }));
    mirino.matrixAutoUpdate = false; mirino.visible = false; scena.add(mirino);
    mondo.visible = false; appoggiato = false;
    suggerisci('Inquadra il tavolo e tocca lo schermo dove vuoi l\'ologramma.', 8);
    sessione.addEventListener('select', () => {
      if (!mirino?.visible || appoggiato) return;
      mondo.position.setFromMatrixPosition(mirino.matrix);
      mondo.rotation.set(0, 0, 0);
      mondo.scale.setScalar(mmPerMisura() ? tra(mmPerMisura() / 1000, 0.03, 1.4) : 0.22);  // grande come quello vero, se si sa; se no circa 35 cm
      mondo.visible = true; appoggiato = true; mirino.visible = false;
      if (mmPerMisura()) suggerisci('📐 È grande come quello vero.', 4);
    });
    sessione.addEventListener('end', () => {
      fonteColpi = null; scena.remove(mirino); mirino = null; mondo.visible = true; mondo.position.set(0, 0, 0);
      mondo.scale.setScalar(1); $('#sfondo').hidden = false;
    });
  };
}

// --- Il giro di disegno --------------------------------------------------------------------------------------------
function posizionaMondo(dt) {  // indossato: segue il braccio; se no torna al suo posto, dritto e a grandezza normale
  const k = Math.min(1, dt * (performance.now() - maneggiato < 260 ? 28 : 10));
  if (indossa && posaIndossa.pronta) {
    mondo.position.x += (posaIndossa.x - mondo.position.x) * k;
    mondo.position.y += (posaIndossa.y - mondo.position.y) * k;
    mondo.rotation.z += Math.atan2(Math.sin(posaIndossa.ang - mondo.rotation.z), Math.cos(posaIndossa.ang - mondo.rotation.z)) * k;
    mondo.scale.setScalar(mondo.scale.x + (posaIndossa.s - mondo.scale.x) * k);
  } else {
    mondo.position.x += (stato.x - mondo.position.x) * k;
    mondo.position.y += (stato.y - mondo.position.y) * k;
    mondo.rotation.z *= 1 - k;
    mondo.scale.setScalar(mondo.scale.x + (1 - mondo.scale.x) * k);
  }
  mondo.position.z = 0;
}
const SEGUE = { rx: 34, ry: 34, rz: 34, x: 34, y: 34, zoom: 26, px: 26, py: 26 };  // mentre lo si tiene o lo si gira
const VELOCITA = { sospeso: 7, esplosione: 2.2, sciame: 2.2, esploso: 3.5, zoom: 12, px: 12, py: 12 };  // quanto in fretta segue l'obiettivo
const orologio = new THREE.Clock();

// 🌗 La luce della stanza. Con la fotocamera accesa l'ologramma si regola sulla stanza vera, come una luce vera: al
// buio brilla di più e illumina un po' quello che ha attorno (un alone del suo colore attorno alla base, sul tavolo e
// sulle cose vicine), in una stanza chiara si fa più discreto. La chiarezza si misura due volte al secondo su una copia
// piccolissima dell'immagine (32×18 punti); l'alone si aggiorna solo quando cambia davvero (niente lavoro inutile per
// la scheda video, che serve anche alla voce)
const luceStanza = (() => {
  const piccola = document.createElement('canvas'); piccola.width = 32; piccola.height = 18;
  const pc = piccola.getContext('2d', { willReadFrequently: true });
  const alone = document.createElement('div'); alone.id = 'alone-stanza';
  tela.before(alone);
  const qui = new THREE.Vector3();
  let chiarezza = 0.5, misurata = -1, aggiornata = -1, ultimo = '', opacita = -1;
  const misura = () => {
    try {
      pc.drawImage(video, 0, 0, 32, 18);
      const d = pc.getImageData(0, 0, 32, 18).data;
      let s = 0;
      for (let i = 0; i < d.length; i += 4) s += d[i] * 0.2126 + d[i + 1] * 0.7152 + d[i + 2] * 0.0722;
      chiarezza += (s / (d.length / 4) / 255 - chiarezza) * 0.35;
    } catch { /* il video non è ancora pronto */ }
  };
  const acceso = () => maniDavanti && !video.hidden && video.videoWidth > 0 && !finestra && !renderer.xr.isPresenting;
  return {
    get chiarezza() { return acceso() ? chiarezza : 0.5; },
    anima(t) {
      if (!acceso()) { if (opacita !== 0) { alone.style.opacity = '0'; opacita = 0; } return; }
      if (t - aggiornata < 1 / 12) return;  // dodici volte al secondo bastano
      aggiornata = t;
      if (t - misurata >= (TELEFONO ? 2 : 0.5)) { misurata = t; misura(); }
      qui.set(0, 0.02, 0); mondo.localToWorld(qui); qui.project(camera);  // la base della figura sullo schermo
      const x = ((qui.x * 0.5 + 0.5) * 100).toFixed(0), y = ((-qui.y * 0.5 + 0.5) * 100).toFixed(0);
      const sfondo = `radial-gradient(ellipse 36% 24% at ${x}% ${y}%, ${STILI[stile].cono}, transparent 70%)`;
      if (sfondo !== ultimo) { alone.style.background = sfondo; ultimo = sfondo; }
      const o = Math.round(Math.max(0, 0.5 - chiarezza * 0.45) * 50) / 50;
      if (o !== opacita) { alone.style.opacity = String(o); opacita = o; }
    },
  };
})();
segna('#b-realismo', maniDavanti);
$('#b-realismo').onclick = () => {
  maniDavanti = !maniDavanti; salvaL('ologramma_mani_davanti', maniDavanti ? 'si' : 'no'); segna('#b-realismo', maniDavanti);
  suggerisci(maniDavanti ? '🌗 Realismo: la mano passa davanti all\'ologramma e la sua luce segue la stanza.' : '🌗 Realismo spento.', 4);
};

// La nitidezza si adatta all'apparecchio: chi è forte disegna l'ologramma al massimo, chi va sotto i 38 fotogrammi al
// secondo lo disegna con qualche pixel in meno (la differenza quasi non si vede, gli scatti sì). Se poi va bene per un po'
// si riprova a salire; il gradino giusto resta ricordato. Con le mani accese il telefono parte già un gradino più giù:
// una parte della scheda video serve a riconoscerle
const nitidezza = (() => {
  const GRADI = [1, 0.8, 0.64, 0.5], piena = Math.min(devicePixelRatio, 2);
  const minimo = GRADI.findLastIndex((g) => piena * g >= 0.6);
  let grado = tra(Number(leggiL('ologramma_nitidezza')) || 0, 0, minimo), conMani = false, messo = -1, leggero = tra(Number(leggiL('ologramma_leggero')) || 0, 0, 3), lente = 0;
  let somma = 0, n = 0, bene = 0, soffitto = 0, provato = 0;
  const applica = () => {
    const g = Math.min(Math.max(grado, conMani && TELEFONO ? 1 : 0, conMani ? leggero : 0), minimo);
    if (g === messo) return;
    messo = g;
    renderer.setPixelRatio(piena * GRADI[g]);
    for (const m of [materiale, materialeCelle, polvere]) if (m.uniforms.riduci) m.uniforms.riduci.value = GRADI[g];
  };
  applica();
  return {
    get grado() { return messo; }, get alMinimo() { return messo >= minimo; },
    mani(si) { conMani = si; applica(); this.ricomincia(); },
    // le mani si leggono piano (la scheda video è la stessa, e non basta per tutti e due): l'ologramma cede qualche pixel, un
    // gradino alla volta, finché le mani tornano svelte. Il gradino giusto resta ricordato
    lettura(costo) {
      if (!conMani || !costo) return;
      lente = costo > 45 ? lente + 1 : costo < 20 ? Math.max(0, lente - 1) : lente;
      if (lente < 14 || leggero >= 3) return;
      lente = 0; leggero++; salvaL('ologramma_leggero', String(leggero)); applica(); this.ricomincia();
    },
    get povero() { return conMani && leggero > 0; },
    ricomincia() { somma = 0; n = 0; },  // dopo un caricamento: i fotogrammi persi lì non contano
    controlla(dt) {
      if (document.visibilityState !== 'visible' || renderer.xr.isPresenting) return;
      if (dt > 0.25) { this.ricomincia(); return; }
      somma += dt; n++;
      if (n < 45) return;
      const medio = somma / n, ora = performance.now();
      this.ricomincia();
      if (medio > 1 / 38) {
        bene = 0;
        if (messo < minimo) { if (provato && ora - provato < 12000) soffitto = messo + 1; grado = messo + 1; provato = 0; applica(); salvaL('ologramma_nitidezza', String(grado)); }
      } else if (medio < 1 / 50 && grado > soffitto) {
        bene += medio * 45;
        if (bene > 8) { bene = 0; grado--; provato = ora; applica(); salvaL('ologramma_nitidezza', String(grado)); }
      } else bene = 0;
    },
  };
})();

// 🔆 Il bagliore: la luce dell'ologramma si spande attorno, come quella vera. La scena si disegna una seconda volta
// piccola (un terzo, sul telefono un quarto), si sfuma e si somma sopra: costa poco e la figura sembra fatta di luce.
// Se l'apparecchio va a scatti si spegne da solo (e si può spegnere in «⋯ Altro»)
const bagliore = (() => {
  const SCALA = TELEFONO ? 0.25 : 0.34, FORZA = TELEFONO ? 0.6 : 0.7;
  const nuovo = () => new THREE.WebGLRenderTarget(2, 2, { depthBuffer: true, stencilBuffer: false });
  const rt = [nuovo(), nuovo(), nuovo()];  // la scena piccola, poi la sfumatura avanti e indietro
  const vert = 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }';
  const sfuma = new THREE.ShaderMaterial({
    uniforms: { t: { value: null }, passo: { value: new THREE.Vector2() }, soglia: { value: 0 } },
    vertexShader: vert, depthTest: false, depthWrite: false,
    fragmentShader: `uniform sampler2D t; uniform vec2 passo; uniform float soglia; varying vec2 vUv;
      vec3 prendi(vec2 uv){ vec3 c = texture2D(t, uv).rgb; return soglia > 0.0 ? max(c - soglia, 0.0) / (1.0 - soglia) : c; }
      void main(){
        vec3 s = prendi(vUv) * 0.227027;
        s += (prendi(vUv + passo * 1.384615) + prendi(vUv - passo * 1.384615)) * 0.316216;
        s += (prendi(vUv + passo * 3.230769) + prendi(vUv - passo * 3.230769)) * 0.070270;
        gl_FragColor = vec4(s, 1.0);
      }`,
  });
  // sommandolo, la luce sparsa si comporta come quella che passa da una lente vera: ai bordi il rosso e il blu si
  // separano appena (più lontano dal centro, più si separano) e c'è una grana finissima che si muove, come in una ripresa
  const somma = new THREE.ShaderMaterial({
    uniforms: { t: { value: null }, forza: { value: FORZA }, tempo: { value: 0 } },
    vertexShader: vert, depthTest: false, depthWrite: false, transparent: true,
    blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor,
    blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneFactor,
    fragmentShader: `uniform sampler2D t; uniform float forza, tempo; varying vec2 vUv;
      void main(){
        vec2 lente = (vUv - 0.5) * 0.012;
        vec3 c = vec3(texture2D(t, vUv + lente).r, texture2D(t, vUv).g, texture2D(t, vUv - lente).b) * forza;
        float grana = fract(sin(dot(vUv * 731.7 + fract(tempo * 7.13), vec2(12.9898, 78.233))) * 43758.5453);
        c *= 0.9 + grana * 0.2;
        gl_FragColor = vec4(c, max(c.r, max(c.g, c.b)) * 0.6);
      }`,
  });
  const quadro = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), sfuma);
  quadro.frustumCulled = false;
  const scenaQuadro = new THREE.Scene(), occhio = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  scenaQuadro.add(quadro);
  let acceso = leggiL('ologramma_bagliore') !== 'no', w = 0, h = 0, lenti = 0, contati = 0, spentoDaSolo = false;
  const passa = (mat, sorgente, dest) => { quadro.material = mat; mat.uniforms.t.value = sorgente.texture; renderer.setRenderTarget(dest); renderer.render(scenaQuadro, occhio); };
  return {
    get acceso() { return acceso; },
    imposta(si) { acceso = si; salvaL('ologramma_bagliore', si ? 'si' : 'no'); segna('#b-bagliore', si); },
    controlla(dt) {  // a scatti per un po' (meno di 22 fotogrammi al secondo): si spegne
      if (!acceso || spentoDaSolo || !nitidezza.alMinimo || document.visibilityState !== 'visible' || dt > 0.25) return;
      contati++; if (dt > 1 / 22) lenti++;
      if (contati < 150) return;
      if (lenti > 110) {
        spentoDaSolo = true; acceso = false; segna('#b-bagliore', false);
        suggerisci('🔆 Ho spento il bagliore: qui l\'ologramma andava a scatti (lo riaccendi in ⋯ Altro).', 6);
      }
      contati = 0; lenti = 0;
    },
    disegna(tempo = 0) {
      somma.uniforms.tempo.value = tempo;
      // la stanza: al buio la luce dell'ologramma si spande di più, in una stanza chiara di meno (vedi luceStanza)
      somma.uniforms.forza.value = FORZA * (1.25 - luceStanza.chiarezza * 0.55);
      const W = Math.max(2, Math.round(tela.width * SCALA)), H = Math.max(2, Math.round(tela.height * SCALA));
      if (W !== w || H !== h) { w = W; h = H; rt.forEach((r) => r.setSize(W, H)); }
      const prima = renderer.getRenderTarget(), autoClear = renderer.autoClear;
      // nel disegno piccolo particelle e linee restano grandi in pixel (cioè più grosse e più luminose): si riducono
      const toccati = new Map();
      scena.traverse((o) => {
        const u = o.visible && o.material?.uniforms;
        if (!u) return;
        // la superficie a righe è tutta luce: nel bagliore conta un po' meno, se no la figura si scioglie in un alone
        const piena = o.isMesh && u.righe?.value > 0.5;
        const quale = o.isPoints ? u.riduci : o.isLineSegments || piena ? u.opacita : null;
        if (!quale || toccati.has(quale)) return;
        toccati.set(quale, quale.value);
        quale.value = o.isPoints ? SCALA : quale.value * (piena ? 0.55 : SCALA);
      });
      renderer.setRenderTarget(rt[0]); renderer.clear(); renderer.render(scena, camera);
      for (const [u, v] of toccati) u.value = v;
      sfuma.uniforms.soglia.value = 0.12; sfuma.uniforms.passo.value.set(1.6 / W, 0); passa(sfuma, rt[0], rt[1]);
      sfuma.uniforms.soglia.value = 0; sfuma.uniforms.passo.value.set(0, 1.6 / H); passa(sfuma, rt[1], rt[2]);
      sfuma.uniforms.passo.value.set(3.2 / W, 0); passa(sfuma, rt[2], rt[1]);
      sfuma.uniforms.passo.value.set(0, 3.2 / H); passa(sfuma, rt[1], rt[2]);
      renderer.setRenderTarget(prima); renderer.autoClear = false;
      passa(somma, rt[2], prima);
      renderer.autoClear = autoClear;
    },
  };
})();
segna('#b-bagliore', bagliore.acceso);
$('#b-bagliore').onclick = () => bagliore.imposta(!bagliore.acceso);
renderer.setAnimationLoop((_, fotogrammaXR) => {
  if (!renderer.xr.isPresenting) ridimensiona();  // costa niente se la misura non è cambiata
  const passato = orologio.getDelta(), dt = Math.min(passato, 0.05), t = orologio.elapsedTime;
  if (giro && !indossa && !robot) obiettivo.ry += dt * 0.35;
  if (lancio.attivo) frenaLancio(dt);
  const ora = performance.now(), inMano = ora - maneggiato < 260, conMani = maniAccese && ora - ultimaMano < 400;
  for (const k of Object.keys(stato)) {
    const v = inMano && SEGUE[k] ? SEGUE[k] : conMani && k === 'esploso' && due?.apre ? 16 : VELOCITA[k] || 6;
    stato[k] += ((conMani ? anticipo(k, ora) : obiettivo[k]) - stato[k]) * (1 - Math.exp(-dt * v));
  }
  posaFigura(stato, figura.quaternion, figura.position);
  if (finestra) {  // l'occhio della scena segue la testa, morbido (niente tremolii del riconoscimento)
    const kt = Math.min(1, dt * 12);
    sguardo.x += (testa.x - sguardo.x) * kt; sguardo.y += (testa.y - sguardo.y) * kt; sguardo.z += (testa.z - sguardo.z) * kt;
    // il riflesso sul vetro scorre con la testa (come quello di una lampada su una vetrina vera)
    vetroRiflesso.style.backgroundPosition = `${(50 + sguardo.x * 22).toFixed(1)}% 0, 0 0`;
  }
  if (!renderer.xr.isPresenting) { posizionaMondo(dt); posizionaCamera(); }
  scatola.anima(dt);
  anelli.forEach((a, i) => {  // il cono resta dritto; gli anelli a trattini (gruppi) girano attorno all'asse verticale
    const angolo = (i % 2 ? -1 : 1) * t * (0.15 + i * 0.07);
    if (a.isGroup) a.rotation.y = angolo; else a.rotation.z = angolo;
  });
  for (const m of COLORATI) m.uniforms.tempo.value = t;
  polvere.uniforms.tempo.value = cono.material.uniforms.tempo.value = onda.material.uniforms.tempo.value = t;
  materiale.uniforms.esplosione.value = stato.esplosione;
  materiale.uniforms.sciame.value = stato.sciame;
  // esplode: restano le particelle; a righe gli spigoli sono un filo di luce sopra la superficie
  materialeLinee.uniforms.opacita.value = (dipinta(disegno.pelle) ? 0.16 : STILI[stile].righe ? 0.5 : 1) * (1 - Math.max(stato.esplosione, stato.sciame) * 0.9);
  materialePelle.uniforms.opacita.value = opacitaPelle();
  // a righe: il modello che arriva (o si ricompone) si costruisce dal basso, mentre le particelle arrivano
  materialePelle.uniforms.comparsa.value = 1.15 - stato.esplosione * 1.3;
  aggiornaRighe(); aggiornaRiflesso();
  if (vista === 'parete') animaParete(dt);
  if (vista === 'banco') animaBanco(dt, t);
  metro.anima(dt, vista === 'parete' || vista === 'pezzo'); lastra.anima(dt, pesi ? pesi.corpi : []);
  if (robot) animaRobot(dt, t);
  if (fotogrammaXR) vr.anima(fotogrammaXR, dt);
  renderer.render(scena, camera);
  if (bagliore.acceso && !nitidezza.povero && !renderer.xr.isPresenting) { bagliore.disegna(t); bagliore.controlla(dt); }
  nitidezza.controlla(passato);
  disegnaManiOra(performance.now());
  aggiornaEtichette(t);
  luceStanza.anima(t);
});

$('#chiudi').onclick = () => {
  if (renderer.xr.isPresenting) { renderer.xr.getSession().end(); return; }
  fotocamera(false);
  if (NEL_PC && parent !== window) { parent.postMessage({ tipo: 'chiudi_ologramma' }, location.origin); return; }
  const torna = PARAMETRI.get('torna') || '';
  location.href = /^\/(?![/\\])/.test(torna) ? torna : '/telefono';  // solo pagine di qui, mai un altro sito
};
addEventListener('message', (e) => {  // dalla finestra di Morgana (comandi a voce)
  if (e.origin !== location.origin) return;
  const d = e.data || {};
  if (d.tipo === 'voce_mani') sentita(d);  // detto mentre le mani lavorano, senza «Morgana»
  else if (d.tipo === 'voce_mani_stato') statoVoce(!!d.attiva, d.perche);
  else if (d.tipo === 'esplodi') { if (vista === 'banco') vistaEsplosa(); else esplodi(); }
  else if (d.tipo === 'sciame') { if (vista === 'banco') chiudiBanco(); sciame(); }
  else if (d.tipo === 'mani') accendiMani(true);
  else if (d.tipo === 'stile') cambiaStile(d.valore);
  else if (d.tipo === 'pezzi') apriParete();
  else if (d.tipo === 'componi') { if (vista !== 'banco') apriBanco(); }
  else if (d.tipo === 'smonta') { if (vista !== 'banco') apriBanco(); smonta(); }
  else if (d.tipo === 'rimonta') { if (vista === 'banco') rimonta(); else tornaIntero(); }
  else if (d.tipo === 'esploso') { if (vista !== 'banco') apriBanco(); vistaEsplosa(d.valore !== 'no'); }
  else if (d.tipo === 'zoom') comandoZoom(d.valore);
  else if (d.tipo === 'pezzo') mostraPezzoDiNome(String(d.valore || ''));
  else if (d.tipo === 'intero') { tornaIntero(); resetVista(); }
  else if (d.tipo === 'indossa') impostaIndossa(d.valore === 'mano' ? 'mano' : d.valore === 'no' ? '' : 'braccio');
  else if (d.tipo === 'mano_robotica') impostaRobot(d.valore !== 'no');
  else if (d.tipo === 'fotocamera_telefono') { if (!remota && !attesaTelefono) fotocameraTelefono(); }
  else if (d.tipo === 'taglia') { if (!taglio) impostaTaglio(true); }
  else if (d.tipo === 'passo') apriGuida();
  else if (d.tipo === 'dividi') dividiDaSola();
  else if (d.tipo === 'nomi') impostaNomi(d.valore !== 'no');
  else if (d.tipo === 'fila') { if (vista !== 'banco') apriBanco(); impostaFila(true); }
  else if (d.tipo === 'vetrina') impostaFinestra(d.valore !== 'no');
  else if (d.tipo === 'misura') impostaMisura(d.valore !== 'no');
  else if (d.tipo === 'peso') { if (d.valore === 'no') senzaPeso(); else impostaPeso(true); }
  else if (d.tipo === 'apri_modello') apriModelloNuovo(String(d.valore || ''));
});
// un modello appena creato (per esempio dalla foto del telefono): si apre qui, senza chiudere la fotocamera
async function apriModelloNuovo(url) {
  if (!/^\/media\//.test(url)) return;
  try { modelli = (await (await fetch('/api/modelli3d')).json()).modelli || modelli; } catch { /* resta l'elenco di prima */ }
  const i = modelli.findIndex((m) => m.url === url);
  aggiornaScelta(i >= 0 ? String(i) : undefined);
  const m = modelli[i] || { url, tipo: url.split('.').pop().toLowerCase(), nome: decodeURIComponent(url.split('/').pop().replace(/\.\w+$/, '')) };
  await carica(m.url, m.tipo, m.nome);
  suggerisci(`🧊 Ecco «${m.nome}», appena creato.`, 6);
}
function comandoZoom(v) {  // «più vicino», «più lontano», «com'era», oppure un numero (×2, ×4…)
  const n = Number(String(v ?? '').replace(/[^\d.,]/g, '').replace(',', '.'));
  if (v === 'reset' || v === 'no') resetVista();
  else if (v === 'meno') zoomVerso(obiettivo.zoom / 1.8);
  else if (n > 0 && /\d/.test(String(v))) zoomVerso(n);
  else zoomVerso(obiettivo.zoom * 1.8);
}
function mostraPezzoDiNome(nome) {  // «fammi vedere il palmo»: lo trova (anche a metà parola), lo sceglie e ci si avvicina
  if (!modello) return;
  const cerca = nome.toLowerCase().trim(), nomi = modello.pezzi.map((p) => p.nome.toLowerCase());
  let indice = nomi.indexOf(cerca);
  if (indice < 0) indice = nomi.findIndex((n) => cerca && (n.includes(cerca) || cerca.includes(n)));
  if (indice < 0) { suggerisci(`Non trovo un pezzo «${nome}». Ci sono: ${modello.pezzi.map((p) => p.nome).join(', ')}.`, 8); return; }
  if (vista !== 'banco') apriBanco();
  const pz = pezziBanco.find((p) => p.fonte === 'base' && p.indice === indice);
  if (pz) { pz.nascosto = false; scegli(pz); setTimeout(() => inquadraPezzo(pz), 350); }
}

// --- I pezzi: il nome vero, a cosa serve ognuno, le misure ----------------------------------------------------------
// I file STL non hanno nomi («Pezzo 1, 2…»). La pagina fa un'immagine sola, nel riquadro 0 il modello intero e negli
// altri lo stesso modello con un pezzo alla volta in arancione (i pezzi piccoli da vicino); il PC la fa guardare a un
// cervello che vede e conserva la risposta, così la volta dopo arriva subito. Senza PC restano i nomi del file.
// le schede dei suoi componenti: è un modello di Morgana, quindi si conoscono già (anche senza PC)
const SCHEDE_BRACCIO = {
  'Attacco del gomito': { materiale: 'Alluminio anodizzato', funzionamento: 'Scarica sul gomito il peso di tutto il braccio; l\'anello lo tiene centrato mentre ruota.', smontaggio: 'Si toglie per ultimo: prima si alleggerisce il braccio, poi si allentano le viti dell\'anello.', fissaggio: 'Anello con sei viti M4', attenzione: 'Sostieni il braccio con l\'altra mano mentre lo sviti.' },
  'Struttura': { materiale: 'Alluminio, profilo cavo', funzionamento: 'È il telaio: gli altri pezzi si fissano a lei e dentro passano i cavi.', smontaggio: 'Prima si staccano i pistoni e gli anelli, poi si sfila dall\'attacco tenendola dritta.', fissaggio: 'Quattro viti a brugola M5 sull\'attacco', attenzione: 'Dentro ci sono i cavi dei motori: scollegali prima di tirare.' },
  'Anelli': { materiale: 'Acciaio inossidabile', funzionamento: 'Tengono i pistoni alla stessa distanza dal centro, così spingono tutti allo stesso modo.', smontaggio: 'Si apre la fascetta di lato e si fanno scorrere lungo la struttura.', fissaggio: 'Fascetta con una vite ciascuno' },
  'Pistoni': { materiale: 'Acciaio cromato', funzionamento: 'Sono tre e lavorano insieme: allungandosi in modo diverso piegano il polso in ogni direzione.', smontaggio: 'Si toglie il perno in basso, poi quello in alto, uno alla volta.', fissaggio: 'Un perno con copiglia per ogni estremità', attenzione: 'Scarica la pressione prima di toccarli: possono scattare.', curiosita: 'Tre pistoni bastano per orientare un piano in qualunque verso, come il tavolo di un simulatore di volo.' },
  'Snodo del polso': { materiale: 'Acciaio temprato', funzionamento: 'Una sfera nella sua sede: lascia inclinare il polso ma non lo fa sfilare.', smontaggio: 'Si svita la ghiera e la sfera esce dalla sede con una leggera pressione.', fissaggio: 'Ghiera filettata', attenzione: 'Rimettilo con un velo di grasso, se no si consuma.' },
  'Polso': { materiale: 'Alluminio', funzionamento: 'Fa ruotare la mano su sé stessa con un motore e un riduttore.', smontaggio: 'Si tolgono le viti attorno al bordo e si sfila verso l\'alto.', fissaggio: 'Sei viti M3 attorno al bordo', attenzione: 'Non girarlo a forza a motore spento: il riduttore si rovina.' },
  'Palmo': { materiale: 'Fibra di carbonio con telaio in alluminio', funzionamento: 'Contiene i motorini delle dita, uno per dito, e la scheda che li comanda.', smontaggio: 'Si apre il guscio, si scollega il cavo piatto e si sfila dal polso.', fissaggio: 'Quattro viti M3 sul dorso', attenzione: 'Il cavo piatto è delicato: si tira dal connettore, non dal filo.' },
  'Dita': { materiale: 'Nylon rinforzato, con punte in gomma', funzionamento: 'Ogni dito ha tre falangi tirate da un cavetto, come un tendine: tirando si chiude, la molla lo riapre.', smontaggio: 'Si allenta il cavetto nel palmo, poi si toglie il perno alla base del dito.', fissaggio: 'Un perno per dito, alla base', attenzione: 'Tieni le tue dita lontane mentre si chiudono.', curiosita: 'Anche nella tua mano i muscoli che chiudono le dita stanno quasi tutti nell\'avambraccio, e tirano dei tendini.' },
};
const TUTTO_BRACCIO = { materiale: 'Soprattutto alluminio e acciaio, dita in nylon', funzionamento: 'I tre pistoni inclinano il polso, un motore lo fa ruotare e cinque cavetti chiudono le dita.', attrezzi: 'Chiavi a brugola da 2,5 a 4 mm, pinza per copiglie', consiglio: 'Si smonta dall\'alto: prima dita e palmo, poi polso e pistoni, per ultimo l\'attacco', attenzione: 'Togli corrente e pressione prima di cominciare.', parti: [] };
const FUNZIONI_BRACCIO = {
  'Attacco del gomito': "Si aggancia all'avambraccio e regge il peso di tutto il braccio.",
  'Struttura': 'La spina dorsale del braccio: tiene insieme tutti gli altri pezzi.',
  'Anelli': 'Rinforzano la struttura e tengono in riga i pistoni.',
  'Pistoni': 'Danno la forza: spingono e tirano per muovere polso e dita.',
  'Snodo del polso': 'Lo snodo a sfera che fa piegare e ruotare la mano.',
  'Polso': 'Collega lo snodo al palmo e gli passa la rotazione.',
  'Palmo': 'La base della mano: regge le dita e i loro motori.',
  'Dita': 'Afferrano e stringono gli oggetti, falange per falange.',
};
const MAX_TRIANGOLI_FOGLIO = 3000000;  // oltre, le fotografie dei pezzi peserebbero troppo sulla pagina

function formatoMm(v) { return `${v >= 100 ? Math.round(v) : v.toFixed(1).replace('.', ',').replace(/,0$/, '')} mm`; }
function misureVere(p) {  // larghezza × profondità × altezza in millimetri: dagli STL e dai modelli a componenti, che sono in millimetri
  const k = mmPerUnita();
  if (!k || !p?.geometria || !modello.fattore) return null;
  if (p.lati) return [p.lati[0] * k, p.lati[2] * k, p.lati[1] * k];  // versione leggera: le misure vere le ha già prese il PC
  p.geometria.computeBoundingBox();
  const s = p.geometria.boundingBox.getSize(new THREE.Vector3()).multiplyScalar(k / modello.fattore);
  return s.x > 0 ? [s.x, s.z, s.y] : null;
}
function togliQuote() {
  for (const o of [...quote.children]) { quote.remove(o); o.geometry?.dispose(); o.material?.map?.dispose(); o.material?.dispose(); }
}
function mostraQuote(g, mm) {  // il riquadro attorno al pezzo, con le tre misure sui suoi spigoli
  togliQuote();
  if (!mm) return;
  g.computeBoundingBox();
  const b = g.boundingBox.clone(), col = STILI[stile].anelli[0];
  const riquadro = new THREE.Box3Helper(b, col);
  Object.assign(riquadro.material, { transparent: true, opacity: 0.5, depthWrite: false });
  quote.add(riquadro);
  const metti = (testo, x, y, z) => {
    const e = etichetta(testo), largo = 0.85;
    e.scale.set(largo, largo * e.userData.forma, 1); e.position.set(x, y, z); quote.add(e);
  };
  metti(formatoMm(mm[0]), (b.min.x + b.max.x) / 2, b.min.y - 0.1, b.max.z);    // larghezza: lo spigolo davanti in basso
  metti(formatoMm(mm[2]), b.max.x + 0.32, (b.min.y + b.max.y) / 2, b.max.z);    // altezza: lo spigolo davanti a destra
  metti(formatoMm(mm[1]), b.max.x + 0.28, b.min.y - 0.1, (b.min.z + b.max.z) / 2);  // profondità: in basso a destra
}
function aggiornaInfo() {  // la scheda del pezzo guardato: nome, a cosa serve, misure
  const p = vista === 'pezzo' && !robot && !indossa ? modello?.pezzi[pezzoVisto] : null;
  $('#info-pezzo').hidden = !p;
  if (!p) return;
  const mm = misureVere(p);
  $('#ip-nome').textContent = p.nome;
  $('#ip-funzione').textContent = p.funzione || '';
  $('#ip-misure').textContent = mm ? `📏 ${mm.map(formatoMm).join(' × ')}` : '';
  $('#ip-righe').innerHTML = righeHtml(datiDelPezzo(p)); chiediSchede();
}

function fogliettoPezzi(n) {  // l'immagine da far guardare: riquadro 0 il modello intero, poi un pezzo alla volta
  const riquadri = n > 1 ? n + 1 : 1, L = riquadri <= 4 ? 384 : 256, colonne = Math.min(4, Math.ceil(Math.sqrt(riquadri)));
  const righe = Math.ceil(riquadri / colonne);
  const r = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  r.setPixelRatio(1); r.setSize(L, L, false);
  const sc = new THREE.Scene(); sc.background = new THREE.Color('#ffffff');
  sc.add(new THREE.HemisphereLight('#ffffff', '#8d939c', 2.2));
  const sole = new THREE.DirectionalLight('#ffffff', 1.7); sole.position.set(2.5, 4, 3); sc.add(sole);
  const cam = new THREE.PerspectiveCamera(30, 1, 0.01, 100);
  const grigio = new THREE.MeshStandardMaterial({ color: '#aab1bb', roughness: 0.7, metalness: 0.05, side: THREE.DoubleSide });
  const velo = new THREE.MeshStandardMaterial({ color: '#c8cdd5', roughness: 0.9, transparent: true, opacity: 0.25,
                                                depthWrite: false, side: THREE.DoubleSide });
  const arancio = new THREE.MeshStandardMaterial({ color: '#ff6a00', emissive: '#5a2000', roughness: 0.5, side: THREE.DoubleSide });
  const conNormali = (geo) => {  // le stesse posizioni (niente copie), con le normali per la luce
    const g = new THREE.BufferGeometry(); g.setAttribute('position', geo.getAttribute('position')); g.computeVertexNormals();
    return g;
  };
  const verso = new THREE.Vector3(0.9, 0.6, 1.35).normalize();  // di tre quarti, un po' dall'alto
  const inquadraSu = (sfera, margine) => {
    const d = sfera.radius * margine / Math.sin(THREE.MathUtils.degToRad(cam.fov / 2));
    cam.position.copy(sfera.center).addScaledVector(verso, d);
    cam.near = Math.max(0.001, d - sfera.radius * 3); cam.far = d + sfera.radius * 3;
    cam.lookAt(sfera.center); cam.updateProjectionMatrix();
  };
  const foglio = document.createElement('canvas'); foglio.width = colonne * L; foglio.height = righe * L;
  const c = foglio.getContext('2d');
  c.fillStyle = '#fff'; c.fillRect(0, 0, foglio.width, foglio.height);
  const scatta = (k) => {
    r.render(sc, cam);
    const x = (k % colonne) * L, y = Math.floor(k / colonne) * L;
    c.drawImage(r.domElement, x, y);
    c.strokeStyle = '#9ca3af'; c.lineWidth = 2; c.strokeRect(x + 1, y + 1, L - 2, L - 2);
    c.fillStyle = '#111827'; c.fillRect(x + 6, y + 6, k > 9 ? 44 : 32, 30);
    c.fillStyle = '#fff'; c.font = 'bold 22px system-ui, sans-serif'; c.textAlign = 'center'; c.textBaseline = 'middle';
    c.fillText(String(k), x + 6 + (k > 9 ? 22 : 16), y + 22);
  };
  const intero = new THREE.Mesh(conNormali(modello.geometria), grigio);
  sc.add(intero);
  try {
    modello.geometria.computeBoundingSphere();
    const tutto = modello.geometria.boundingSphere;
    inquadraSu(tutto, 0.92); scatta(0);  // la sfera attorno al modello è più larga di quello che si vede: un po' più vicino
    if (n > 1) {
      intero.material = velo;
      for (let i = 0; i < n; i++) {
        const p = modello.pezzi[i], pezzo = new THREE.Mesh(conNormali(p.geometria), arancio);
        p.geometria.computeBoundingSphere();
        const s = p.geometria.boundingSphere, piccolo = s.radius < tutto.radius * 0.3;
        sc.add(pezzo);
        inquadraSu(piccolo ? s : tutto, piccolo ? 3 : 0.92);  // un pezzo piccolo da vicino, con attorno il resto
        scatta(i + 1);
        sc.remove(pezzo); pezzo.geometry.dispose();
      }
    }
    return foglio.toDataURL('image/jpeg', 0.85);
  } finally {
    intero.geometry.dispose(); grigio.dispose(); velo.dispose(); arancio.dispose();
    r.dispose(); r.forceContextLoss();
  }
}

function applicaPezzi(d, appenaRiconosciuti = false) {
  if (!modello || !d) return;
  const o = d.oggetto || {};
  if (o.nome) modello.oggetto = String(o.nome).slice(0, 50);
  if (o.funzione) modello.funzione = String(o.funzione).slice(0, 160);
  const usati = new Set();
  for (const x of d.pezzi || []) {
    const p = modello.pezzi[Number(x.n) - 1];
    if (!p || !x.nome) continue;
    let nome = String(x.nome).trim().slice(0, 40), k = 2;
    while (usati.has(nome.toLowerCase())) nome = `${String(x.nome).trim().slice(0, 36)} ${k++}`;  // due «Ruota»: «Ruota 2»
    if (!p.suoNome) p.nome = nome;  // il nome dato nel CAD resta quello
    usati.add(p.nome.toLowerCase());
    if (x.funzione) p.funzione = String(x.funzione).trim().slice(0, 140);
  }
  if (modello.pezzi.length === 1 && modello.oggetto && !modello.pezzi[0].suoNome) {  // un pezzo solo: è l'oggetto stesso
    modello.pezzi[0].nome = modello.oggetto; modello.pezzi[0].funzione = modello.pezzi[0].funzione || modello.funzione || '';
  }
  for (const pz of pezziBanco) {
    const p = (!pz.aggiunto || pz.fonte === 'base') ? modello.pezzi[pz.indice] : null;
    if (p) pz.nome = p.nome;
  }
  if (vista === 'parete') costruisciParete();
  if (vista === 'pezzo' && modello.pezzi[pezzoVisto]) $('#nome').textContent = `${modello.nome} › ${modello.pezzi[pezzoVisto].nome}`;
  modello.schede = null; modello.schedaTutto = null; modello.nomiPronti = true;
  if (scelto) scegli(scelto); else if (guida) { scriviGuida(); chiediSchede(); }
  aggiornaInfo();
  if (appenaRiconosciuti && modello.oggetto) {
    suggerisci(`🔎 È «${modello.oggetto}»${modello.funzione ? `: ${modello.funzione.replace(/\.$/, '')}` : ''}.`
      + (modello.pezzi.length > 1 ? ' Tocca un pezzo per sapere cos\'è e come si smonta.' : ''), 8);
  }
}

const chiaveModello = (url = modello?.sorgente?.url || '') => (url ? `${url}|${modello.pezzi.length}|${Math.round(modelli.find((m) => m.url === url)?.data || 0)}${firmaTagli()}` : '');
async function riconosciPezzi(url) {
  const mio = ++riconoscimento;
  if (!modello) return;
  if (url === 'braccio') {  // il braccio robotico è di Morgana: i suoi pezzi li conosce già
    applicaPezzi({ oggetto: { nome: NOME_BRACCIO, funzione: 'Un braccio robotico da indossare, con la mano che copia la tua.' },
                   pezzi: modello.pezzi.map((p, i) => ({ n: i + 1, nome: p.nome, funzione: FUNZIONI_BRACCIO[p.nome] || '' })) });
    modello.schede = new Map(Object.entries(SCHEDE_BRACCIO).map(([n, s]) => [n.toLowerCase(), s])); modello.schedaTutto = TUTTO_BRACCIO;
    if (scelto) riempiScheda(scelto); else if (guida) scriviGuida();
    aggiornaInfo(); return;
  }
  if (modello.componenti) {  // progettato a componenti: nomi, funzioni e schede sono nel file
    const o = modello.componenti;
    applicaPezzi({ oggetto: { nome: o.nome, funzione: o.funzione }, pezzi: [] });
    modello.schede = new Map(modello.pezzi.filter((p) => p.scheda).map((p) => [nomeBase(p.nome).toLowerCase(), p.scheda])); modello.schedaTutto = o;
    if (scelto) riempiScheda(scelto);
    aggiornaInfo(); return;
  }
  if (modello.suoi) { modello.nomiPronti = true; aggiornaInfo(); return; }  // fatto da Morgana: nomi e funzioni ci sono già
  if (!url || url.startsWith('blob:') || !pcRaggiunto || triangoli(modello.geometria) > MAX_TRIANGOLI_FOGLIO) { modello.nomiPronti = true; return; }
  const n = modello.pezzi.length, chiave = chiaveModello(url);
  try {
    const r = await fetch(`/api/ologramma/pezzi?chiave=${encodeURIComponent(chiave)}`);
    const d = r.ok ? await r.json() : null;
    if (d?.ok) { if (mio === riconoscimento) applicaPezzi(d); return; }
    if (!r.ok) return;
  } catch { return; }  // senza PC: restano i nomi del file
  await new Promise((fatto) => setTimeout(fatto, 900));  // prima si vede la figura, poi le fotografie dei pezzi
  if (mio !== riconoscimento || !modello) return;
  let immagine;
  try { immagine = fogliettoPezzi(n); } catch (e) { console.warn(e); return; }
  if (vista === 'parete' || vista === 'banco') suggerisci('🔎 Riconosco i pezzi e a cosa servono…', 4);
  try {
    const r = await fetch('/api/ologramma/pezzi', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ chiave, nome: modello.nome.replace(/^📁\s*/, ''), nomi: modello.pezzi.map((p) => p.nome), immagine }),
    });
    const d = await r.json();
    if (mio === riconoscimento && d.ok) applicaPezzi(d, true);
  } catch { /* niente: restano i nomi di prima */ }
  if (mio === riconoscimento && modello) modello.nomiPronti = true;
}

window.__ologramma = {  // per le prove
  stato, obiettivo, camera, figura, parete, manoRobot, posaAttuale, posaIndossa, mondo, disegno, banco, pezziBanco,
  suMani, apriParete, scegliPezzo, tornaIntero, cambiaStile, impostaIndossa, impostaRobot, cellaVicina, sulloSchermo, cambiaPagina,
  apriBanco, chiudiBanco, smonta, rimonta, vistaEsplosa, attrezzo, scegli, pezzoSotto, zoomVerso, resetVista, inquadraPezzo,
  comandoZoom, mostraPezzoDiNome, apriComposizione, composizioni, statoComposizione, stlBinario, salvaComposizione, aggiungiDa,
  controllaScatto, applicaPezzi, fogliettoPezzi, riconosciPezzi, misureVere, quote, carica,
  impostaTaglio, tagliaConLinea, tagliaGeometria, tagliDelModello, bagliore, fotocameraTelefono, apriModelloNuovo,
  impostaFila, scorriFila, centraInFila, stampaPezzo, impostaFinestra, suVolto, testa, sguardo, mira, maniBanco, mirinoPezzo,
  get taglio() { return taglio; }, get fila() { return fila; }, get filaCentro() { return filaCentro; }, get finestra() { return finestra; },
  get pezzoVisto() { return pezzoVisto; }, get daAggiungere() { return daAggiungere; }, get scelto() { return scelto; }, get puzzle() { return puzzle; },
  get celle() { return celle; }, get modello() { return modello; }, get vista() { return vista; }, get stile() { return stile; },
  get indossa() { return indossa; }, get robot() { return robot; }, get pagina() { return pagina; }, get presa() { return presa; },
  get punti() { return disegno.sup; },
  accendiMani, fermaMani, intesa, cerchioFigura, posaFigura, comandoVoce, sentita, questo, nomiPezzi,
  premiTasto, lasciaTasto, tastoSotto, luceStanza, disegnaManiOra, get tasto() { return tasto; },
  studiaIlBanco, apriGuida, chiudiGuida, vaiAlPasso, dividiDaSola, chiediSchede, datiDi, raccontaPezzo, etichette, impostaNomi, toccato, altroPezzo,
  get guida() { return guida; }, get smontaggio() { return smontaggio; },
  get maniDavanti() { return maniDavanti; }, get ultimeMani() { return ultimeMani; },
  accendiMani, fermaMani, nitidezza, pezzoSottoMano, sciaModello, maniPreviste,
  misuraMani: () => ({ n: risultatiMani, costo: Math.round(occhio ? occhio.costo : passoMani.costo), aParte: !!occhio, ...occhio?.info }),
};
Object.assign(window.__ologramma, { metro, impostaMisura, dimmiGrande, puntoVicino, puntoPreciso, impostaPeso, senzaPeso, impostaInsieme, lastra, aggiornaDalCad, controllaFilo, filo, mmPerMisura, vr, tela, renderer });
Object.defineProperties(window.__ologramma, { pesi: { get: () => pesi }, misurando: { get: () => misurando }, insieme: { get: () => insieme } });
window.__ologramma.maneggio = {  // per le prove: le mani sui pezzi del banco
  annulla, impostaModoDito, inSquadra, storia, lancio, assiNelBanco,
  get trascinato() { return trascinato; }, get modoDito() { return modoDito; }, get fantasma() { return fantasma; },
};
applicaStile();
preparaTavolo();
suggerisci(TELEFONO ? 'Un dito lo gira, due dita lo avvicinano (e lo spostano), doppio tocco per guardare da vicino. 🧩 Componi per smontarlo e comporlo.'
                    : 'Trascina per girarlo, rotellina per avvicinarti al punto del mouse, doppio clic per guardare da vicino. 🧩 Componi per smontarlo e comporlo.', 8);
elencoModelli().then(() => {  // aperta con un comando: «mano robotica», «indossa il braccio», «i pezzi», «smontalo»
  const ind = PARAMETRI.get('indossa'), v = PARAMETRI.get('vista');
  if (PARAMETRI.get('mano') === '1') impostaRobot(true);
  else if (ind === 'braccio' || ind === 'mano') impostaIndossa(ind);
  else if (v === 'pezzi') apriParete();
  else if (v === 'componi') apriBanco();
  else if (v === 'smonta') { apriBanco(); smonta(); }
  if (PARAMETRI.get('pezzo')) mostraPezzoDiNome(PARAMETRI.get('pezzo'));
  if (PARAMETRI.get('zoom')) setTimeout(() => comandoZoom(PARAMETRI.get('zoom')), 300);
  // la fotocamera del telefono: sul PC la si chiede, sul telefono (collegato al PC) la si presta
  $('#b-telefono').hidden = TELEFONO || !pcRaggiunto;
  $('#b-presta').hidden = !TELEFONO || !pcRaggiunto || !window.RTCPeerConnection;
  if (PARAMETRI.get('fotocamera') === 'telefono' && !TELEFONO && pcRaggiunto) fotocameraTelefono();
  if (PARAMETRI.get('taglia')) impostaTaglio(true);
  if (PARAMETRI.get('fila') && vista === 'banco') impostaFila(true);
  if (PARAMETRI.get('vetrina') === '1') impostaFinestra(true);
  if (PARAMETRI.get('passo')) apriGuida();
  if (PARAMETRI.get('dividi')) dividiDaSola();
  if (PARAMETRI.get('peso')) impostaPeso(true);
  if (PARAMETRI.get('misura')) impostaMisura(true);
  if (PARAMETRI.get('nomi')) { if (vista !== 'banco') apriBanco(); impostaNomi(true); }
});
