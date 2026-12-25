// L'ologramma di Morgana in 3D dal suo modello VRoid (un file .vrm nella cartella web/volto, fatto dall'utente con
// VRoid Studio), in piedi sulla piattaforma olografica. Il modello resta com'è, con i suoi colori e i suoi materiali:
// l'ologramma aggiunge la luce sui contorni, la comparsa dal basso e la piattaforma.
//
// Si muove con il suo scheletro: respira, ondeggia, sbatte le palpebre e guarda chi le parla; quando parla la bocca
// segue la voce e le mani accompagnano; i gesti chiesti a voce («sgranchisciti», «salutami», «girati», «balla»…)
// muovono braccia, busto, testa e gambe. Capelli e vestiti seguono i movimenti da soli (la fisica del modello).
//
// Le pose sono scritte per un modello che guarda verso +Z (VRM 1.0); per i VRM 0.0 le rotazioni attorno a X e Z
// cambiano segno (il modello nasce girato dall'altra parte).
//
// Un modello senza scheletro (un normale file glTF, anche se si chiama .vrm) si mostra FERMO, con tutti i suoi
// dettagli: niente gesti, respiro, sguardo o bocca; restano le luci, la piattaforma e la comparsa dal basso.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { VRMLoaderPlugin, VRMUtils } from './lib/three-vrm/three-vrm.module.min.js';  // copia locale: va anche offline

const tra = (v, a, b) => Math.min(b, Math.max(a, v));
const liscio = (a, b, x) => { const t = tra((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const ondaLenta = (t, a, b, c) => Math.sin(t * a) * 0.5 + Math.sin(t * b + 1.3) * 0.3 + Math.sin(t * c + 2.1) * 0.2;
const campana = (f, a, b) => liscio(a, a + (b - a) * 0.3, f) * (1 - liscio(b - (b - a) * 0.3, b, f));

// le ossa che si muovono (nomi dello standard VRM)
const OSSA = ['hips', 'spine', 'chest', 'upperChest', 'neck', 'head', 'leftShoulder', 'rightShoulder', 'leftUpperArm',
  'rightUpperArm', 'leftLowerArm', 'rightLowerArm', 'leftHand', 'rightHand', 'leftUpperLeg', 'rightUpperLeg',
  'leftLowerLeg', 'rightLowerLeg', 'leftFoot', 'rightFoot'];
const ESPRESSIONI = ['aa', 'ih', 'ou', 'ee', 'oh', 'blink', 'blinkLeft', 'blinkRight', 'happy', 'relaxed', 'surprised'];

// La posa: per ogni osso una rotazione [x, y, z]. `lato` scrive la stessa mossa sui due lati, specchiata
// (a sinistra come scritta, a destra con y e z di segno opposto).
class Posa {
  constructor() { this.o = {}; }
  add(n, x = 0, y = 0, z = 0) { const r = this.o[n] || (this.o[n] = [0, 0, 0]); r[0] += x; r[1] += y; r[2] += z; return this; }
  lato(n, x = 0, y = 0, z = 0) { this.add(`left${n}`, x, y, z); this.add(`right${n}`, x, -y, -z); return this; }
}

export async function avviaAvatar(tela, { leggi, sprite = false } = {}) {
  // sprite: niente animazione continua, solo fotogrammi a richiesta (per la Morgana piccola sulla barra delle app)
  const renderer = new THREE.WebGLRenderer({ canvas: tela, alpha: true, antialias: true, powerPreference: 'low-power',
                                             preserveDrawingBuffer: sprite });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.localClippingEnabled = true;
  const scena = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(26, 1, 0.05, 50);
  // «insieme» si sposta, ingrandisce e gira con il mouse (figura, piattaforma e luce tutte insieme)
  const insieme = new THREE.Group(); scena.add(insieme);
  const figura = new THREE.Group();
  insieme.add(figura);
  const colori = { a: new THREE.Color('#22d3ee'), b: new THREE.Color('#a855f7'), c: new THREE.Color('#f5d0fe') };

  // le luci: una davanti (i colori veri del modello), una morbida dappertutto, una del colore del tema da dietro
  // luci da studio: la principale calda davanti in alto a destra, una più fredda e morbida da sinistra, il cielo
  // lilla e il riflesso azzurro dal basso; da dietro due luci dei colori del tema che disegnano i contorni
  // (l'effetto ologramma), e una luce che sale dalla piattaforma
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.12;
  const sole = new THREE.DirectionalLight(0xfff1e6, Math.PI * 0.95); sole.position.set(1.2, 2.4, 2.6); scena.add(sole);
  const riempi = new THREE.DirectionalLight(0xdfe8ff, Math.PI * 0.32); riempi.position.set(-2.2, 1.4, 1.8); scena.add(riempi);
  scena.add(new THREE.HemisphereLight(0xe9d5ff, 0x0e3a4a, 0.75));
  const controluce = new THREE.DirectionalLight(colori.a, 2.2); controluce.position.set(-1.4, 1.8, -2.2); scena.add(controluce);
  const controluce2 = new THREE.DirectionalLight(colori.b, 1.8); controluce2.position.set(1.5, 1.5, -2.0); scena.add(controluce2);
  const dalBasso = new THREE.PointLight(colori.a, 2.5, 3.2, 1.6); dalBasso.position.set(0, 0.12, 0.45); scena.add(dalBasso);

  // --- la piattaforma: anelli che girano, un disco che brilla, un cono di luce e polvere che sale ---
  const piattaforma = new THREE.Group(); insieme.add(piattaforma);
  const anelli = [];
  const matLinea = (col, op = 0.8) => new THREE.MeshBasicMaterial({ color: col, transparent: true, opacity: op, side: THREE.DoubleSide,
                                                                    blending: THREE.AdditiveBlending, depthWrite: false });
  const anello = (r, sp, mat, trattini = 0) => {
    const gr = new THREE.Group();
    if (!trattini) { const m = new THREE.Mesh(new THREE.RingGeometry(r - sp, r, 128), mat); m.rotation.x = -Math.PI / 2; gr.add(m); }
    for (let i = 0; i < trattini; i++) {
      const m = new THREE.Mesh(new THREE.RingGeometry(r - sp, r, 6, 1, (i / trattini) * Math.PI * 2, (Math.PI * 2 / trattini) * 0.55), mat);
      m.rotation.x = -Math.PI / 2; gr.add(m);
    }
    piattaforma.add(gr); return gr;
  };
  const mA = matLinea(colori.a), mB = matLinea(colori.b), mC = matLinea(colori.c, 0.6);
  anelli.push([anello(0.62, 0.012, mA), 0], [anello(0.74, 0.03, mB, 40), 0.25], [anello(0.5, 0.006, mC), 0],
              [anello(0.9, 0.01, mA, 72), -0.15], [anello(1.05, 0.004, mC, 120), 0.08]);
  const disco = (() => {
    const t = document.createElement('canvas'); t.width = t.height = 256;
    const c = t.getContext('2d'), g = c.createRadialGradient(128, 128, 0, 128, 128, 128);
    g.addColorStop(0, 'rgba(255,255,255,.55)'); g.addColorStop(0.4, 'rgba(255,255,255,.18)'); g.addColorStop(1, 'rgba(0,0,0,0)');
    c.fillStyle = g; c.fillRect(0, 0, 256, 256);
    const m = new THREE.Mesh(new THREE.CircleGeometry(0.95, 64), new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(t),
      color: colori.a, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false }));
    m.rotation.x = -Math.PI / 2; m.position.y = 0.002; piattaforma.add(m); return m;
  })();
  const cono = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.75, 2.2, 48, 1, true), new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, uniforms: { col: { value: colori.a } },
    vertexShader: 'varying float vY; void main(){ vY = uv.y; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
    fragmentShader: 'uniform vec3 col; varying float vY; void main(){ gl_FragColor = vec4(col, (1.0 - vY) * 0.035); }' }));
  cono.position.y = 1.1; piattaforma.add(cono);
  const polvere = (() => {
    const n = 380, pos = new Float32Array(n * 3), dati = [];
    for (let i = 0; i < n; i++) dati.push({ a: Math.random() * 6.283, r: 0.15 + Math.random() * 0.8, y: Math.random() * 2.4, v: 0.08 + Math.random() * 0.25 });
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    const p = new THREE.Points(g, new THREE.PointsMaterial({ color: colori.c, size: 0.012, transparent: true, opacity: 0.55,
                                                             blending: THREE.AdditiveBlending, depthWrite: false }));
    insieme.add(p);
    return { p, pos, dati };
  })();

  // la comparsa dal basso: tutto quello che sta sopra il «taglio» non si vede; sul taglio un anello di luce
  const taglio = new THREE.Plane(new THREE.Vector3(0, -1, 0), 0);
  const lama = new THREE.Mesh(new THREE.RingGeometry(0.33, 0.36, 64), new THREE.MeshBasicMaterial({ color: colori.a, transparent: true,
    opacity: 0.85, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide }));
  lama.rotation.x = -Math.PI / 2; insieme.add(lama);

  // --- il modello ---
  let vrm = null, segno = 1, altezza = 1.6, pronto = false, materiali = [], statico = false;
  const guarda = new THREE.Object3D(); scena.add(guarda);   // dove guardano gli occhi
  const ossa = {}, attuale = {}, espr = {}, esprAttuali = {}, correzione = {}, correzioneGambe = {};
  let sedile = 0.8, testaY = 1.5;   // a che altezza sta il sedere quando si siede (dalle anche)

  async function carica(info) {
    pronto = false;
    if (!info?.vrm?.url) throw new Error('manca il modello VRM');
    const caricatore = new GLTFLoader();
    caricatore.register((p) => new VRMLoaderPlugin(p));
    const gltf = await caricatore.loadAsync(info.vrm.url);
    // senza scheletro VRM: il modello fermo (stessa interfaccia, ma niente ossa né espressioni)
    statico = !gltf.userData.vrm;
    const nuovo = gltf.userData.vrm || { scene: gltf.scene, meta: null, update() {} };
    if (!statico) {
      VRMUtils.removeUnnecessaryVertices(gltf.scene);
      (VRMUtils.combineSkeletons || VRMUtils.removeUnnecessaryJoints)?.(gltf.scene);
      VRMUtils.rotateVRM0(nuovo);
    }
    if (vrm) { figura.remove(vrm.scene); VRMUtils.deepDispose(vrm.scene); }
    vrm = nuovo;
    segno = vrm.meta?.metaVersion === '0' ? -1 : 1;
    const box = new THREE.Box3().setFromObject(vrm.scene);
    altezza = tra(box.max.y - box.min.y, 0.8, 2.6);
    vrm.scene.position.y = -box.min.y;
    figura.add(vrm.scene);
    materiali = [];
    vrm.scene.traverse((o) => {
      if (!o.isMesh) return;
      o.frustumCulled = false;
      for (const m of Array.isArray(o.material) ? o.material : [o.material]) {
        m.clippingPlanes = [taglio]; m.clipping = true;
        materiali.push(m);
      }
    });
    for (const k of Object.keys(ossa)) delete ossa[k];
    for (const n of OSSA) { const o = vrm.humanoid?.getNormalizedBoneNode(n); if (o) { ossa[n] = o; attuale[n] = [0, 0, 0]; } }
    // le pose sono scritte per un modello a riposo con le braccia aperte a T; se a riposo le braccia sono già giù
    // (i modelli fatti da un'immagine), si toglie l'angolo che hanno già, così «braccia lungo i fianchi» resta tale
    for (const k of Object.keys(correzione)) delete correzione[k];
    vrm.scene.updateMatrixWorld(true);
    for (const [lato, s] of [['left', 1], ['right', -1]]) {
      const a = ossa[`${lato}UpperArm`], b = ossa[`${lato}LowerArm`];
      if (!a || !b) continue;
      const d = b.getWorldPosition(new THREE.Vector3()).sub(a.getWorldPosition(new THREE.Vector3()));
      const riposo = Math.atan2(s * d.y, s * d.x);   // 0 = braccio orizzontale, −π/2 = giù
      if (Math.abs(riposo) > 0.2) correzione[`${lato}UpperArm`] = [0, 0, -riposo];
    }
    // un modello fatto da un'immagine ha braccia e vestiti «fusi» insieme: alzando molto le braccia si strappa.
    // Lì le braccia si muovono meno (testa, busto e gambe come sempre)
    bracciaPiano = Object.keys(correzione).length > 0;
    // le gambe dritte (a riposo il modello può essere a passo di camminata): servono per sedersi e camminare.
    // Angoli nel piano di lato: >0 = in avanti
    for (const k of Object.keys(correzioneGambe)) delete correzioneGambe[k];
    const avanti = (d) => Math.atan2(d.z, -d.y);
    const anche = [];
    for (const lato of ['left', 'right']) {
      const a = ossa[`${lato}UpperLeg`], b = ossa[`${lato}LowerLeg`], c = ossa[`${lato}Foot`];
      if (!a || !b) continue;
      const pa = a.getWorldPosition(new THREE.Vector3()), pb = b.getWorldPosition(new THREE.Vector3());
      anche.push(pa.y);
      const coscia = avanti(pb.clone().sub(pa));
      correzioneGambe[`${lato}UpperLeg`] = [coscia, 0, 0];
      if (c) correzioneGambe[`${lato}LowerLeg`] = [avanti(c.getWorldPosition(new THREE.Vector3()).sub(pb)) - coscia, 0, 0];
    }
    sedile = anche.length ? anche.reduce((x, y) => x + y, 0) / anche.length - 0.05 * altezza / 1.7 : altezza * 0.5;
    // dov'è il volto (per l'inquadratura «solo il volto»): un poco sopra l'attacco della testa
    testaY = ossa.head ? ossa.head.getWorldPosition(new THREE.Vector3()).y + 0.1 * altezza / 1.7 : altezza * 0.92;
    for (const k of Object.keys(esprAttuali)) delete esprAttuali[k];   // quelle del modello di prima
    for (const n of ESPRESSIONI) if (vrm.expressionManager?.getExpression(n)) esprAttuali[n] = 0;
    if (vrm.lookAt) { vrm.lookAt.target = guarda; vrm.lookAt.autoUpdate = true; }
    misura = '';
    comparsa = 0; avvioSaluto = ora() + 0.9;
    pronto = true;
    vrm.update(0);
    vrm.springBoneManager?.reset();
    if (statico) gesti = [];
    return { umanoide: !statico, fermo: statico };
  }

  // --- i movimenti ---
  const ora = () => performance.now() / 1000;
  let voltata = false, voltataFino = 0, vicino = 1, nascosta = false, gesti = [], comparsa = 0, avvioSaluto = 0, ultimoStato = '';
  let prossimoBattito = 2, battito = -1, occhiolino = -1, yaw = 0, scala = 1, salto = 0, vis = 1;
  let visema = 'aa', prossimoVisema = 0, bracciaPiano = false, prossimoDaSola = 8;
  const QUANTO_BRACCIA = { Shoulder: 0.5, UpperArm: 0.1, LowerArm: 0.15, Hand: 0.4 };
  const GESTI = {
    giro: { durata: 2.0, fa: (f, p, e, g) => { g.giro = Math.PI * 2 * liscio(0, 1, f); g.salto += 0.04 * Math.sin(Math.PI * f); e.happy += 0.4 * Math.sin(Math.PI * f); } },
    annuisci: { durata: 1.5, fa: (f, p) => { const k = Math.max(0, Math.sin(f * Math.PI * 4)) * (1 - f * 0.4); p.add('head', 0.26 * k).add('neck', 0.08 * k); } },
    no: { durata: 1.5, fa: (f, p) => { const k = Math.sin(f * Math.PI * 5) * (1 - f); p.add('head', 0, 0.38 * k).add('neck', 0, 0.1 * k); } },
    inchino: { durata: 2.4, fa: (f, p) => {
      const k = campana(f, 0, 1);
      p.add('spine', 0.28 * k).add('chest', 0.22 * k).add('neck', 0.12 * k).add('head', 0.12 * k);
      p.lato('UpperArm', -0.25 * k, 0, 0.12 * k).lato('LowerArm', 0, -0.5 * k); } },
    salta: { durata: 1.3, fa: (f, p, e, g) => {
      const giu = campana(f, 0, 0.34) + campana(f, 0.68, 1) * 0.8, aria = f > 0.3 && f < 0.72 ? Math.sin(Math.PI * (f - 0.3) / 0.42) : 0;
      p.lato('UpperLeg', -0.75 * giu).lato('LowerLeg', 1.35 * giu).lato('Foot', -0.55 * giu).add('spine', 0.25 * giu);
      p.lato('UpperArm', 0, 0, 1.6 * aria).lato('LowerArm', 0, 0, 0.3 * aria);
      g.salto += 0.3 * aria ** 1.1 - 0.1 * altezza / 1.6 * giu; e.happy += 0.6 * aria; } },
    balla: { durata: 7, fa: (f, p, e, g, t) => {
      const k = liscio(0, 0.08, f) * (1 - liscio(0.9, 1, f)), s = Math.sin(t * 6.2), c = Math.sin(t * 3.1);
      p.add('hips', 0, 0.12 * c * k, 0.09 * s * k).add('spine', 0, 0, -0.07 * s * k).add('chest', 0, 0.12 * c * k);
      p.add('head', 0, 0, 0.12 * Math.sin(t * 6.2 + 0.7) * k);
      p.add('leftUpperArm', 0, 0, (0.6 + 0.6 * s) * k).add('rightUpperArm', 0, 0, -(0.6 - 0.6 * s) * k);
      p.lato('LowerArm', 0, -0.9 * k, 0.4 * k);
      p.add('leftUpperLeg', -0.25 * Math.max(0, s) * k).add('rightUpperLeg', -0.25 * Math.max(0, -s) * k);
      p.add('leftLowerLeg', 0.45 * Math.max(0, s) * k).add('rightLowerLeg', 0.45 * Math.max(0, -s) * k);
      g.salto += 0.035 * Math.abs(s) * k; g.yaw += 0.22 * c * k; e.happy += 0.7 * k; } },
    inclina: { durata: 2.6, fa: (f, p) => { const k = campana(f, 0, 1); p.add('head', 0, 0, 0.26 * k).add('neck', 0, 0, 0.08 * k); } },
    destra: { durata: 2.6, fa: (f, p) => { const k = campana(f, 0, 1); p.add('head', 0, -0.6 * k).add('neck', 0, -0.15 * k).add('chest', 0, -0.15 * k); } },
    sinistra: { durata: 2.6, fa: (f, p) => { const k = campana(f, 0, 1); p.add('head', 0, 0.6 * k).add('neck', 0, 0.15 * k).add('chest', 0, 0.15 * k); } },
    // saluta con la mano destra: il braccio si alza, l'avambraccio va su e fa ciao
    saluta: { durata: 2.8, fa: (f, p, e) => {
      const k = campana(f, 0, 1), ciao = Math.sin(f * Math.PI * 7) * liscio(0.2, 0.35, f) * (1 - liscio(0.75, 0.9, f));
      p.add('rightUpperArm', -0.15 * k, 0, -1.45 * k).add('rightLowerArm', 0, -0.25 * k, -1.35 * k + 0.4 * ciao);
      p.add('rightHand', 0, 0, 0.2 * ciao).add('rightShoulder', 0, 0, -0.1 * k);
      p.add('head', 0, 0.05 * k, 0.1 * k).add('chest', 0, 0, 0.04 * k);
      e.happy += 0.75 * k; } },
    // si sgranchisce: braccia in alto, schiena e testa all'indietro, uno sbadiglio; poi ruota il busto e il collo
    sgranchisciti: { durata: 5.6, fa: (f, p, e, g) => {
      const su = campana(f, 0, 0.5), sb = campana(f, 0.08, 0.44);
      p.lato('UpperArm', -0.15 * su, 0, 2.55 * su).lato('LowerArm', 0, 0.25 * su, 0.55 * su).lato('Hand', 0, 0, 0.3 * su);
      p.lato('Shoulder', 0, 0, 0.18 * su).add('chest', -0.16 * su).add('spine', -0.1 * su).add('head', -0.32 * su).add('neck', -0.1 * su);
      e.aa += 0.95 * sb; e.blink += 0.85 * sb; g.salto += 0.025 * su;
      const giro = campana(f, 0.46, 0.97), w = tra((f - 0.46) / 0.51, 0, 1) * Math.PI * 2;
      p.add('spine', 0, 0.32 * giro * Math.sin(w)).add('chest', 0, 0.14 * giro * Math.sin(w));
      p.add('head', 0.12 * giro * Math.sin(w), 0, 0.2 * giro * Math.cos(w));
      p.lato('Shoulder', 0, 0, 0.12 * giro * Math.max(0, Math.sin(w * 2)));
      p.lato('UpperArm', 0, 0, 0.15 * giro); e.relaxed += 0.5 * giro; } },
    // alza le spalle: spalle su, avambracci avanti con i palmi in alto, testa un po' di lato
    spalle: { durata: 1.8, fa: (f, p, e) => {
      const k = campana(f, 0, 1);
      p.lato('Shoulder', 0, 0, 0.3 * k).lato('UpperArm', 0, 0, 0.3 * k).lato('LowerArm', 0.9 * k, -0.95 * k);
      p.add('head', 0, 0, 0.12 * k); e.surprised += 0.3 * k; } },
    esplodi: { durata: 2.8, fa: (f, p, e, g) => { g.vis *= f < 0.25 ? 1 - liscio(0, 0.25, f) : f < 0.45 ? 0 : liscio(0.45, 1, f); } },
    // i piccoli movimenti da sola, quando non fa niente: si guarda intorno, un respiro profondo, sposta il peso
    guardati: { durata: 5, fa: (f, p, e, g) => { const k = campana(f, 0, 1), w = Math.sin(f * Math.PI * 2);
      p.add('head', 0.04 * k, 0.38 * w * k, 0.04 * w * k).add('neck', 0, 0.1 * w * k).add('chest', 0, 0.06 * w * k); g.guardaLato = 0.8 * w * k; } },
    respiro: { durata: 3.2, fa: (f, p, e) => { const k = campana(f, 0, 1);
      p.add('chest', -0.07 * k).add('spine', -0.03 * k).lato('Shoulder', 0, 0, 0.07 * k).add('head', -0.05 * k); e.relaxed += 0.4 * k; } },
    peso: { durata: 5.5, fa: (f, p, e, g) => { const k = campana(f, 0, 1);
      p.add('hips', 0, 0.05 * k, 0.07 * k).add('spine', 0, 0, -0.05 * k).add('chest', 0, 0, -0.02 * k);
      p.add('leftUpperLeg', -0.12 * k, 0, -0.04 * k).add('leftLowerLeg', 0.22 * k).add('rightUpperLeg', 0, 0, 0.05 * k);
      g.salto -= 0.012 * k; } },
  };
  GESTI.stiracchiati = GESTI.sgranchisciti;

  /** Un gesto chiesto a voce («girati», «annuisci», «fai un giro»…). Ritorna false se non lo conosce. */
  function gesto(nome) {
    const t = ora();
    if (statico && !['sparisci', 'riappari', 'normale'].includes(nome)) return false;   // il modello fermo non si muove
    switch (nome) {
      case 'girati': voltata = !voltata; voltataFino = t + 30; return true;
      case 'voltati': case 'guardami': voltata = false; return true;
      case 'avvicinati': vicino = tra(vicino * 1.22, 0.6, 1.5); return true;
      case 'allontanati': vicino = tra(vicino / 1.22, 0.6, 1.5); return true;
      case 'sparisci': nascosta = true; return true;
      case 'riappari': nascosta = false; return true;
      case 'normale': voltata = false; vicino = 1; nascosta = false; gesti = []; return true;
      case 'occhiolino': occhiolino = t; return true;
      default:
        if (!GESTI[nome]) return false;
        gesti = gesti.filter((g) => g.nome !== nome);
        gesti.push({ nome, inizio: t, durata: GESTI[nome].durata });
        if (GESTI_COL_CORPO.has(nome)) corpoFino = Math.max(corpoFino, t + GESTI[nome].durata + 0.8);   // esce col corpo
        return true;
    }
  }

  function movimenti(t, stato, L) {
    const p = new Posa(), e = Object.fromEntries(ESPRESSIONI.map((n) => [n, 0]));
    const g = { yaw: voltata ? Math.PI : 0, giro: 0, salto: 0, scala: vicino, vis: nascosta ? 0 : 1, guardaSu: 0, guardaLato: 0 };
    if (voltata && t > voltataFino) voltata = false;
    // a riposo: braccia lungo i fianchi, gomiti appena piegati, il respiro e un lieve ondeggiare
    const r = 0.5 + 0.5 * Math.sin(t * 1.45), o = ondaLenta(t, 0.37, 0.61, 0.93), o2 = ondaLenta(t, 0.23, 0.5, 0.81);
    p.lato('UpperArm', -0.08, 0, -1.3 + 0.03 * Math.sin(t * 0.9)).lato('LowerArm', 0, -0.28).lato('Hand', 0, 0, -0.08);
    p.lato('Shoulder', 0, 0, 0.015 * r).add('spine', -0.015 * r).add('chest', -0.012 * r);
    p.add('hips', 0, 0.02 * o2, 0.022 * o).add('spine', 0, 0, -0.016 * o).add('head', 0.02 * o2, 0.05 * o2, 0.03 * o);
    p.add('leftUpperLeg', 0, 0, 0.02 * o).add('rightUpperLeg', 0, 0, 0.02 * o);
    const base = bracciaPiano ? JSON.parse(JSON.stringify(p.o)) : null;
    if (presentando) {   // girata verso quello che ti mostra (alla sua destra sullo schermo), con lo sguardo a te
      g.yaw += 0.6; p.add('head', 0, -0.32, 0.04).add('neck', 0, -0.12).add('chest', 0, -0.08); e.happy += 0.2;
    }
    if (stato === 'ascolto') { p.add('head', 0.04, 0, 0.13).add('spine', 0.05); e.happy += 0.12; g.scala *= 1.01; }
    else if (stato === 'pensa') {
      p.add('head', -0.14 + 0.03 * Math.sin(t * 0.8), 0.08, -0.1).add('spine', -0.02);
      p.add('rightUpperArm', -0.75, 0, 0.6).add('rightLowerArm', 0, 1.85, 0.2).add('rightHand', 0, 0, -0.3);   // la mano al mento
      g.guardaSu = 0.35; g.guardaLato = 0.25;
    } else if (stato === 'parla') {
      p.add('head', 0.06 * L * Math.max(0, Math.sin(t * 6.3)), 0.04 * L * Math.sin(t * 1.3), 0.04 * L * Math.sin(t * 2.2));
      p.add('chest', 0, 0.03 * L * Math.sin(t * 1.6));
      const a = 0.5 + 0.5 * Math.sin(t * 3.1), b = 0.5 + 0.5 * Math.sin(t * 2.3 + 1.7);
      p.add('rightLowerArm', 0, 0.55 * L * a).add('rightUpperArm', -0.25 * L * a).add('rightHand', 0, 0, 0.2 * L * a);
      p.add('leftLowerArm', 0, -0.4 * L * b).add('leftUpperArm', -0.18 * L * b);
    }
    gesti = gesti.filter((x) => t < x.inizio + x.durata);
    for (const x of gesti) GESTI[x.nome].fa((t - x.inizio) / x.durata, p, e, g, t);
    if (base) {  // le braccia: solo una parte del movimento (rispetto alla posa a riposo)
      for (const [pezzo, k] of Object.entries(QUANTO_BRACCIA)) {
        for (const n of [`left${pezzo}`, `right${pezzo}`]) {
          const v = p.o[n], b = base[n] || [0, 0, 0];
          if (v) for (let i = 0; i < 3; i++) v[i] = b[i] + (v[i] - b[i]) * k;
        }
      }
    }
    return { p, e, g };
  }

  // --- dimensioni e inquadratura: di solito solo il volto (testa e spalle); tutta la figura, dalla piattaforma
  // alla testa, quando fa qualcosa (un gesto con il corpo) o quando ti mostra qualcosa (presenta) ---
  let misura = '';
  function inquadra() {
    const w = tela.clientWidth, h = tela.clientHeight;
    if (!w || !h || misura === `${w}x${h}|${altezza}`) return;
    misura = `${w}x${h}|${altezza}`;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }
  let vistaCorpo = 0, corpoFino = 0, presentando = false;
  const GESTI_COL_CORPO = new Set(['giro', 'salta', 'balla', 'inchino', 'sgranchisciti', 'stiracchiati', 'spalle', 'esplodi']);
  function posaCamera(dt, t) {
    const voluto = presentando || t < corpoFino || voltata ? 1 : 0;
    vistaCorpo += (voluto - vistaCorpo) * Math.min(1, dt * 2.2);
    const k = liscio(0, 1, vistaCorpo), tanF = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
    const largo = Math.max(1, 0.62 / camera.aspect);
    const hC = altezza * 1.24 + 0.25, dC = (hC / 2) / tanF * largo;          // tutta la figura
    const hV = 1.02 * altezza / 1.7, dV = (hV / 2) / tanF * largo;            // a mezzo busto: dalla vita in su
    const centroV = testaY - 0.3 * altezza / 1.7;
    const y = centroV + 0.03 + (altezza * 0.62 - centroV - 0.03) * k, guardaY = centroV + (altezza * 0.5 - centroV) * k;
    camera.position.set(0, y, dV + (dC - dV) * k);
    camera.lookAt(0, guardaY, 0);
  }
  /** Ti mostra qualcosa: esce con tutto il corpo e si gira verso quello che mostra (a destra), guardandoti. */
  function presenta(si) { presentando = !!si; }

  // --- spostarla, ingrandirla e girarla con il mouse (figura e piattaforma insieme) ---
  const utente = { x: 0, y: 0, zoom: 1, giro: 0 };
  /** Cambi relativi: dx, dy (metri), zoom (moltiplica), giro (radianti); azzera: torna come all'inizio. */
  function regola(c = {}) {
    if (c.azzera) Object.assign(utente, { x: 0, y: 0, zoom: 1, giro: 0 });
    if (c.imposta) Object.assign(utente, c.imposta);
    // dentro il suo riquadro: più è grande, meno si può spostare prima di uscire dai bordi
    utente.x = tra(utente.x + (c.dx || 0), -0.55, 0.55);
    utente.y = tra(utente.y + (c.dy || 0), -0.7, 0.45);
    utente.zoom = tra(utente.zoom * (c.zoom || 1), 0.35, 3.5);
    utente.giro = (utente.giro + (c.giro || 0)) % (Math.PI * 2);
    return { ...utente };
  }

  // --- i fotogrammi della Morgana piccola sulla barra delle app (HUD): una posa ferma per volta, su fondo
  // trasparente, senza piattaforma. La riga y = 0 è il bordo della barra: seduta ci appoggia il sedere (le gambe
  // pendono davanti alla barra), in piedi ci appoggia i piedi. Ogni posa è un giro (f da 0 a 1) che ricomincia ---
  const cameraSprite = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.05, 50);
  const SPRITE = { sotto: 0.58, sopra: 1.12 };   // quanto entra nel fotogramma, in altezze della figura
  let lineaSprite = 0;
  function inquadraSprite() {
    const w = tela.width, h = tela.height;
    renderer.setPixelRatio(1);
    renderer.setSize(w, h, false);
    const sopra = altezza * SPRITE.sopra, sotto = -altezza * SPRITE.sotto, mezzo = (sopra - sotto) * (w / h) / 2;
    Object.assign(cameraSprite, { left: -mezzo, right: mezzo, top: sopra, bottom: sotto });
    cameraSprite.position.set(0, 0, 10); cameraSprite.lookAt(0, 0, 0);
    cameraSprite.updateProjectionMatrix();
    lineaSprite = Math.round(h * sopra / (sopra - sotto));
  }
  function posaSprite(nome, f) {
    const p = new Posa(), e = Object.fromEntries(ESPRESSIONI.map((n) => [n, 0])), g = { yaw: 0, quota: 0 };
    const w = Math.PI * 2 * f, r = 0.5 + 0.5 * Math.sin(w), o = Math.sin(w) * 0.6 + Math.sin(2 * w + 1) * 0.4;
    p.lato('UpperArm', -0.08, 0, -1.3).lato('LowerArm', 0, -0.28).lato('Hand', 0, 0, -0.08);
    p.lato('Shoulder', 0, 0, 0.015 * r).add('spine', -0.015 * r).add('chest', -0.012 * r);
    for (const [n, c] of Object.entries(correzioneGambe)) p.add(n, ...c);
    const seduta = nome === 'cammina' ? 0 : nome === 'alzati' ? 1 - liscio(0, 1, f) : 1;
    if (seduta > 0) {   // seduta sul bordo: cosce in avanti, stinchi giù, appena chinata in avanti
      p.lato('UpperLeg', -1.5 * seduta, 0, -0.05 * seduta).lato('LowerLeg', 1.42 * seduta).lato('Foot', -0.15 * seduta);
      p.add('spine', 0.05 * seduta).add('chest', 0.03 * seduta);
      g.quota = -sedile * seduta;
      g.yaw = 0.6 + (1.1 - 0.6) * (1 - seduta);   // di tre quarti: si vedono le ginocchia piegate
    }
    if (nome !== 'cammina' && nome !== 'alzati') {   // il respiro e un lieve ondeggiare (anche da ferma)
      p.add('head', 0.02 * o, 0.05 * o, 0.025 * o).add('spine', 0, 0, -0.012 * o);
      e.blink = Math.max(0, Math.sin(Math.PI * tra((f - 0.62) / 0.06, 0, 1)));   // una volta per giro
    }
    if (nome === 'parla') {
      p.add('head', 0.05 * Math.max(0, Math.sin(2 * w)), 0.04 * Math.sin(w), 0.035 * Math.sin(3 * w));
      e.aa = 0.2 + 0.65 * Math.abs(Math.sin(5 * w)) * (0.6 + 0.4 * Math.sin(3 * w));
    } else if (nome === 'ascolta') {
      p.add('head', 0.05, 0.03 * Math.sin(w), 0.14).add('spine', 0.03); e.happy = 0.15;
    } else if (nome === 'pensa') {   // guarda in su, verso la finestra che apre sopra di sé
      p.add('head', -0.32 + 0.03 * Math.sin(w), 0.06 * Math.sin(w), -0.08).add('neck', -0.08).add('chest', -0.04);
    } else if (nome === 'saluta') {   // da seduta: alza il braccio e fa ciao
      const k = campana(f, 0, 1), ciao = Math.sin(f * Math.PI * 7) * liscio(0.2, 0.35, f) * (1 - liscio(0.75, 0.9, f));
      g.yaw = 0.6 - 0.75 * k;   // si gira verso chi guarda, se no il braccio resta nascosto dai capelli
      p.add('rightUpperArm', -0.15 * k, 0, -2.0 * k).add('rightLowerArm', 0, -0.25 * k, -0.95 * k + 0.45 * ciao);
      p.add('rightHand', 0, 0, 0.25 * ciao).add('rightShoulder', 0, 0, -0.14 * k);
      p.add('head', 0, 0.05 * k, 0.1 * k).add('chest', 0, 0, 0.04 * k);
      e.happy = 0.75 * k;
    } else if (nome === 'dondola') {   // le gambe vanno avanti e indietro una alla volta, intanto si guarda intorno
      const k = campana(f, 0, 1), d = Math.sin(3 * w);
      p.add('rightLowerLeg', -0.34 * k * d).add('leftLowerLeg', 0.34 * k * d);
      p.add('rightFoot', 0.12 * k * d).add('leftFoot', -0.12 * k * d);
      p.add('head', -0.05 * k, 0.32 * k * Math.sin(w), 0.05 * k).add('spine', 0, 0.06 * k * Math.sin(w), 0);
      e.happy = 0.3 * k;
    } else if (nome === 'cammina') {   // di tre quarti verso destra (verso sinistra la HUD specchia l'immagine)
      g.yaw = 1.1;
      const s = Math.sin(w), c = Math.cos(w);
      p.add('rightUpperLeg', -0.42 * s).add('leftUpperLeg', 0.42 * s);
      p.add('rightLowerLeg', 0.75 * Math.max(0, c)).add('leftLowerLeg', 0.75 * Math.max(0, -c));
      p.add('rightFoot', -0.15 * s).add('leftFoot', 0.15 * s);
      p.add('spine', 0.04, 0.06 * s).add('chest', 0, -0.05 * s).add('head', 0, -0.03 * s);
      g.quota = 0.012 * altezza / 1.7 * (Math.abs(c) - 0.5);
    }
    return { p, e, g };
  }
  /** Disegna una posa ferma (nome, f da 0 a 1) e dice dove cade il bordo della barra (riga in pixel). */
  function fotogramma(nome, f) {
    if (!pronto || !vrm) return null;
    inquadraSprite();
    const { p, e, g } = posaSprite(nome, f);
    if (statico) { g.yaw = 0.3; g.quota = 0; }   // il modello fermo: in piedi sulla barra, appena di tre quarti
    for (const [n, osso] of Object.entries(ossa)) {
      const v = p.o[n] || [0, 0, 0], c = correzione[n] || [0, 0, 0];
      osso.rotation.set((v[0] + c[0]) * segno, v[1] + c[1], (v[2] + c[2]) * segno);
    }
    for (const n of Object.keys(esprAttuali)) vrm.expressionManager.setValue(n, tra(e[n] || 0, 0, 1));
    figura.rotation.y = g.yaw; figura.position.set(0, g.quota, 0); figura.scale.setScalar(1);
    vrm.update(1 / 30);
    renderer.render(scena, cameraSprite);
    return { linea: lineaSprite, larghezza: tela.width, altezza: tela.height };
  }
  if (sprite) { piattaforma.visible = false; polvere.p.visible = false; lama.visible = false; taglio.constant = 1000; }

  // --- il giro ---
  let fermo = false, prima = ora(), livello = 0;
  const colTarget = { a: new THREE.Color(), b: new THREE.Color(), c: new THREE.Color() };
  const bordo = new THREE.Color();
  function giro() {
    if (fermo) return;
    requestAnimationFrame(giro);
    if (document.hidden || !tela.clientWidth) return;
    const t = ora();
    const { stato = 'riposo', livello: L = 0, colori: col } = leggi() || {};
    // la voce si genera sulla stessa scheda video: mentre pensa e parla 30 fotogrammi al secondo, se no 60
    if (t - prima < 1 / (stato === 'pensa' || stato === 'parla' ? 30 : 60) - 0.002) return;
    const dt = Math.min(0.05, t - prima); prima = t;
    inquadra();
    if (!sprite) posaCamera(dt, t);
    livello += (L - livello) * Math.min(1, dt * 14);
    if (col) for (const k of ['a', 'b', 'c']) if (col[k]) { colTarget[k].set(col[k]); colori[k].lerp(colTarget[k], Math.min(1, dt * 3)); }
    if (stato !== ultimoStato) {
      if (stato === 'ascolto' && (ultimoStato === 'attesa' || ultimoStato === 'riposo')) gesto('saluta');
      ultimoStato = stato;
    }
    if (avvioSaluto && t > avvioSaluto) { gesto('saluta'); avvioSaluto = 0; }
    // da ferma non resta immobile: ogni tanto un piccolo movimento (con tutto il corpo quando la si vede intera)
    if ((stato === 'riposo' || stato === 'attesa') && !gesti.length && t > prossimoDaSola) {
      const scelte = vistaCorpo > 0.5 ? ['peso', 'guardati', 'respiro', 'inclina', 'peso'] : ['guardati', 'respiro', 'inclina', 'respiro'];
      gesto(scelte[Math.floor(Math.random() * scelte.length)]);
      prossimoDaSola = t + 9 + Math.random() * 9;
    }
    if (pronto && vrm) {
      const { p, e, g } = movimenti(t, stato, livello);
      if (statico) Object.assign(g, { yaw: 0, giro: 0, salto: 0, scala: 1 });   // fermo: solo comparire e sparire
      // le ossa: si avvicinano alla posa voluta con dolcezza
      const k = Math.min(1, dt * 7);
      for (const [n, osso] of Object.entries(ossa)) {
        const v = p.o[n] || [0, 0, 0], a = attuale[n], c = correzione[n];
        for (let i = 0; i < 3; i++) a[i] += (v[i] + (c ? c[i] : 0) - a[i]) * k;
        osso.rotation.set(a[0] * segno, a[1], a[2] * segno);
      }
      // la bocca con la voce: vocali che cambiano a scatti, aperte quanto è forte la voce
      if (stato === 'parla' && t > prossimoVisema) {
        const scelte = ['aa', 'aa', 'oh', 'ih', 'ou', 'ee'].filter((n) => n in esprAttuali);
        visema = scelte[Math.floor(Math.random() * scelte.length)] || 'aa';
        prossimoVisema = t + 0.07 + Math.random() * 0.08;
      }
      if (stato === 'parla') e[visema] += tra((livello - 0.04) * 2.4, 0, 1) * (0.65 + 0.35 * Math.abs(Math.sin(t * 13.7)));
      if (t > prossimoBattito) { battito = t; prossimoBattito = t + 2.4 + Math.random() * 4; }
      const chiusura = (t0, dur) => (t0 < 0 || t - t0 > dur ? 0 : Math.sin(Math.PI * (t - t0) / dur));
      e.blink = Math.max(e.blink, chiusura(battito, 0.16));
      const wink = chiusura(occhiolino, 0.6);
      if (wink > 0) { e.blinkRight += wink; e.happy += 0.35 * wink; e.blink = 0; }
      for (const n of Object.keys(esprAttuali)) {
        const voluto = tra(e[n] || 0, 0, 1), veloce = n === 'blink' || n.startsWith('blink') ? 30 : ['aa', 'ih', 'ou', 'ee', 'oh'].includes(n) ? 20 : 6;
        esprAttuali[n] += (voluto - esprAttuali[n]) * Math.min(1, dt * veloce);
        vrm.expressionManager.setValue(n, esprAttuali[n]);
      }
      // dove guarda: chi le parla (la telecamera), un po' in alto e di lato quando pensa
      guarda.position.set(camera.position.x + g.guardaLato, camera.position.y + g.guardaSu, camera.position.z);
      // tutta la figura: girata, in salto, più vicina o più lontana, che compare o sparisce dal basso
      yaw += tra((g.yaw - yaw) * Math.min(1, dt * 2.6), -dt * 3.4, dt * 3.4);
      scala += (g.scala - scala) * Math.min(1, dt * 4);
      salto += (g.salto - salto) * Math.min(1, dt * 9);
      vis += (g.vis - vis) * Math.min(1, dt * 4);
      figura.rotation.y = yaw + g.giro;
      figura.scale.setScalar(scala);
      figura.position.set(0, salto, (scala - 1) * 0.6);
      insieme.position.set(utente.x, utente.y, 0); insieme.scale.setScalar(utente.zoom); insieme.rotation.y = utente.giro;
      comparsa = Math.min(1, comparsa + dt * 0.55);
      const alto = (altezza + 0.35) * scala, livelloTaglio = -0.02 + (comparsa * vis) * (alto + 0.4);
      taglio.constant = utente.y + livelloTaglio * utente.zoom;   // il taglio è nello spazio della scena
      lama.position.y = livelloTaglio;
      lama.visible = comparsa * vis < 0.995 && livelloTaglio > 0.01 && livelloTaglio < alto;
      lama.material.color.copy(colori.a);
      controluce.color.copy(colori.a); controluce2.color.copy(colori.b); dalBasso.color.copy(colori.a);
      dalBasso.intensity = 2.2 + 1.4 * livello + 0.3 * Math.sin(t * 2);
      bordo.copy(colori.a).multiplyScalar(0.3 + livello * 0.3);
      for (const m of materiali) if (m.parametricRimColorFactor) { m.parametricRimColorFactor.copy(bordo); m.parametricRimFresnelPowerFactor = 3.2; }
      vrm.update(dt);
    }
    for (const [a, v] of anelli) a.rotation.y = t * v * (stato === 'pensa' ? 3 : 1);
    disco.material.opacity = 0.75 + 0.25 * Math.sin(t * 2) + livello * 0.4;
    for (let i = 0; i < polvere.dati.length; i++) {
      const q = polvere.dati[i];
      q.y += q.v * dt * (stato === 'pensa' ? 2.2 : 1); if (q.y > 2.4) q.y = 0;
      q.a += dt * 0.2;
      polvere.pos.set([Math.cos(q.a) * q.r, q.y, Math.sin(q.a) * q.r], i * 3);
    }
    polvere.p.geometry.attributes.position.needsUpdate = true;
    renderer.render(scena, camera);
  }
  if (!sprite) requestAnimationFrame(giro);

  return {
    carica,
    gesto,
    regola,
    fotogramma,
    presenta,
    saluta() { gesto('saluta'); },
    esplodi() { gesto('esplodi'); },
    distruggi() { fermo = true; if (vrm) VRMUtils.deepDispose(vrm.scene); renderer.dispose(); },
    get umanoide() { return true; },
  };
}


