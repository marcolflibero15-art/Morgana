// Morgana dal suo disegno (web/volto: fronte.png, e schiena.png per quando si gira). Il disegno resta com'è, con i suoi
// colori, pieno e nitido, senza piattaforma: solo un filo di luce del tema sui contorni e un'ombra leggera ai piedi.
// Con OLOGRAFICO = true torna l'ologramma di fantascienza (piattaforma con anelli, righe, banda di luce che sale).
//
// Come si muove un disegno: la figura è un foglio diviso in tanti quadratini che si piegano con dolcezza. Sopra il
// collo la testa si inclina, annuisce e scuote; sopra la vita il busto ondeggia e respira; tutto il foglio si gira
// (dietro c'è la schiena), si inchina, salta. La bocca si apre con la voce e gli occhi sbattono le palpebre, disegnati
// sopra il viso solo in quel momento (da chiusa la bocca è quella del disegno).
import * as THREE from 'three';

const ALTEZZA = 2.0;
const OLOGRAFICO = false;
const tra = (v, a, b) => Math.min(b, Math.max(a, v));
const liscio = (a, b, x) => { const t = tra((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const ondaLenta = (t, a, b, c) => Math.sin(t * a) * 0.5 + Math.sin(t * b + 1.3) * 0.3 + Math.sin(t * c + 2.1) * 0.2;
const campana = (f, a, b) => liscio(a, a + (b - a) * 0.3, f) * (1 - liscio(b - (b - a) * 0.3, b, f));

const VERTICI = `
  uniform vec2 dim, collo, vita;
  uniform float respiro, busto, rollio, annuisci, scuoti, curva, petto;
  varying vec2 vUv;
  vec2 gira(vec2 v, float a) { float c = cos(a), s = sin(a); return vec2(c * v.x - s * v.y, s * v.x + c * v.y); }
  void main() {
    vUv = uv;
    vec3 p = position;
    vec2 pc = (collo - 0.5) * dim, pv = (vita - 0.5) * dim;
    float wT = smoothstep(pc.y - 0.05, pc.y + 0.09, p.y);              // la testa: sopra il collo
    vec2 dt = p.xy - pc;
    dt.y *= 1.0 - annuisci * 0.07 * wT;
    dt.x = dt.x * (1.0 - abs(scuoti) * 0.06 * wT) + scuoti * 0.035 * wT;
    dt = mix(dt, gira(dt, rollio), wT);
    p.xy = pc + dt;
    p.y -= annuisci * 0.018 * wT;
    float wB = smoothstep(pv.y - 0.2, pv.y + 0.12, p.y);               // il busto: sopra la vita
    vec2 db = p.xy - pv;
    db.y *= 1.0 + (respiro * 0.008 + petto * 0.04) * wB;
    db.x *= 1.0 + (respiro * 0.004 + petto * 0.015) * wB;
    p.xy = pv + mix(db, gira(db, busto), wB);
    float x = clamp(p.x / (dim.x * 0.5), -1.0, 1.0);
    p.z += curva * (1.0 - x * x);                                    // un po' bombato: girandosi ha uno spessore
    gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
  }`;

const FRAMMENTI = `
  uniform sampler2D mappa;
  uniform vec2 px;
  uniform float tempo, comparsa, opacita, scatto, scattoY, retro, bagliore, olo;
  uniform vec3 colA, colB;
  uniform vec2 bocca, occhioA, occhioB;
  uniform float boccaLarga, boccaAng, apertura, occhioLargo, occhioAlto, scalaB, occhiAng, palpA, palpB;
  uniform vec3 pelle, labbra, dentro, ciglia;
  varying vec2 vUv;
  vec2 ruota(vec2 v, float a) { float c = cos(a), s = sin(a); return vec2(c * v.x + s * v.y, -s * v.x + c * v.y); }
  // la palpebra che scende: dentro l'occhio si vede la pelle della guancia (verso la bocca), sul bordo le ciglia
  vec3 palpebra(vec2 p, vec2 centro, float k, float scala) {
    if (k < 0.02) return vec3(0.0);
    vec2 d = ruota(p - centro * px, occhiAng);
    // occhi tondi o a mandorla (occhioAlto); di tre quarti l'occhio lontano è più piccolo (scala)
    float a = occhioLargo * px.x * 0.58 * scala, b = a * occhioAlto;
    float e = (d.x * d.x) / (a * a) + (d.y * d.y) / (b * b);
    float bordo = -b + 1.9 * b * k + k * 0.45 * b * (1.0 - clamp((d.x * d.x) / (a * a), 0.0, 1.0));
    float coperto = (1.0 - smoothstep(0.82, 1.0, e)) * (1.0 - smoothstep(bordo - 1.0, bordo + 1.0, d.y));
    vec2 giu = normalize((bocca - centro) * px) * b * 2.2;
    float riga = (1.0 - smoothstep(0.7, 2.0, abs(d.y - bordo))) * (1.0 - smoothstep(0.8, 1.05, e)) * smoothstep(0.05, 0.3, k);
    return vec3(giu * coperto, riga);
  }
  void main() {
    vec2 uv = vUv;
    uv.x += scatto * 0.01 * (1.0 - smoothstep(0.0, 0.018, abs(uv.y - scattoY)));
    vec2 p = vec2(uv.x, 1.0 - uv.y) * px;
    vec3 pa = vec3(0.0), pb = vec3(0.0);
    vec2 sposta = vec2(0.0);
    float vis = 0.0, eI = 9.0, eL = 9.0, dy = 0.0, bb = 1.0;
    if (retro < 0.5) {
      pa = palpebra(p, occhioA, palpA, 1.0); pb = palpebra(p, occhioB, palpB, scalaB);
      sposta = pa.xy + pb.xy;
      vis = smoothstep(0.04, 0.14, apertura);
      if (vis > 0.0) {   // la bocca aperta: più larga che alta, il labbro sopra sottile, quello sotto azzurro
        vec2 d = ruota(p - bocca * px, boccaAng);
        float a = boccaLarga * px.x * 0.46;
        bb = max(apertura * a * 0.46, 0.6);
        d.y -= bb * 0.35; dy = d.y;
        eI = pow(abs(d.x) / a, 2.4) + (d.y * d.y) / (bb * bb);
        float sotto = d.y > 0.0 ? bb + 4.5 : bb + 1.6;
        eL = pow(abs(d.x) / (a * 1.06), 2.4) + (d.y * d.y) / (sotto * sotto);
        float ePelle = pow(abs(d.x) / (a * 1.3), 2.0) + ((d.y + 2.0) * (d.y + 2.0)) / ((bb + 9.0) * (bb + 9.0));
        float c = cos(boccaAng), s = sin(boccaAng);
        sposta += vec2(-s, c) * (bb + 16.0) * (1.0 - smoothstep(0.75, 1.0, ePelle)) * vis;
      }
    }
    vec4 t = texture2D(mappa, uv + vec2(sposta.x, -sposta.y) / px);
    vec3 col = t.rgb;
    if (retro < 0.5) {
      col = mix(col, ciglia, max(pa.z, pb.z) * 0.92);
      if (vis > 0.0) {
        vec3 bocca2 = mix(dentro, vec3(0.86, 0.45, 0.58), smoothstep(0.15, 0.95, dy / bb) * 0.6);
        bocca2 = mix(bocca2, vec3(0.97, 0.94, 0.97), (1.0 - smoothstep(-0.92, -0.62, dy / bb)) * 0.85 * smoothstep(0.35, 0.7, apertura));
        vec3 lab = dy < 0.0 ? mix(labbra, ciglia, 0.45) : labbra * 1.04;
        col = mix(col, lab, (1.0 - smoothstep(0.9, 1.04, eL)) * vis);
        col = mix(col, bocca2, (1.0 - smoothstep(0.88, 1.0, eI)) * vis);
      }
    }
    vec2 o = 3.0 / px, o2 = 7.0 / px;
    float amin = min(min(texture2D(mappa, uv + vec2(o.x, 0.0)).a, texture2D(mappa, uv - vec2(o.x, 0.0)).a),
                     min(texture2D(mappa, uv + vec2(0.0, o.y)).a, texture2D(mappa, uv - vec2(0.0, o.y)).a));
    float amax = max(max(texture2D(mappa, uv + vec2(o2.x, 0.0)).a, texture2D(mappa, uv - vec2(o2.x, 0.0)).a),
                     max(texture2D(mappa, uv + vec2(0.0, o2.y)).a, texture2D(mappa, uv - vec2(0.0, o2.y)).a));
    float contorno = clamp(t.a - amin, 0.0, 1.0);
    float alone = amax * (1.0 - t.a);
    // olo = 1: ologramma (righe, banda di luce che sale, contorni accesi, piedi che sfumano); olo = 0: lei com'è,
    // piena e nitida, con appena un filo di luce del tema sui contorni
    float righe = mix(1.0, 0.955 + 0.045 * sin(gl_FragCoord.y * 1.7 - tempo * 6.0), olo);
    float sale = olo * exp(-pow((vUv.y - fract(tempo * 0.11) * 1.3 + 0.15) * 26.0, 2.0));
    col = col * righe + colA * (contorno * mix(0.2, 0.85, olo) + sale * 0.16 * t.a + bagliore * mix(0.12, 0.25, olo) * t.a);
    col = mix(col, col * 0.88 + colB * 0.12, 0.1 * olo);
    float a = t.a * opacita + contorno * 0.5 * olo + alone * mix(0.06, 0.28, olo);
    col = mix(colA, col, clamp(t.a * 1.5, 0.0, 1.0));
    float fronte = comparsa * 1.25 - 0.1;
    a *= 1.0 - smoothstep(fronte - 0.02, fronte + 0.02, vUv.y);
    col += colA * exp(-pow((vUv.y - fronte) * 55.0, 2.0)) * mix(0.45, 1.4, olo) * step(comparsa, 0.999);
    a *= smoothstep(0.0, mix(0.012, 0.14, olo), vUv.y);
    if (a < 0.004) discard;
    gl_FragColor = vec4(col, clamp(a, 0.0, 1.0));
  }`;

async function leggiTrama(url, renderer) {
  const t = await new THREE.TextureLoader().loadAsync(url);
  t.anisotropy = renderer.capabilities.getMaxAnisotropy();
  t.minFilter = THREE.LinearMipmapLinearFilter;
  t.generateMipmaps = true;
  return t;
}

export async function avviaAvatar(tela, { leggi }) {
  const renderer = new THREE.WebGLRenderer({ canvas: tela, alpha: true, antialias: true, powerPreference: 'low-power' });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  const scena = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(28, 1, 0.05, 50);
  const figura = new THREE.Group();
  scena.add(figura);
  const colori = { a: new THREE.Color('#22d3ee'), b: new THREE.Color('#a855f7'), c: new THREE.Color('#f5d0fe') };

  // --- la piattaforma: anelli che girano, un disco che brilla, un cono di luce e polvere che sale ---
  const piattaforma = new THREE.Group(); scena.add(piattaforma);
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
  const cono = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.75, ALTEZZA * 1.2, 48, 1, true), new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, uniforms: { col: { value: colori.a } },
    vertexShader: 'varying float vY; void main(){ vY = uv.y; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
    fragmentShader: 'uniform vec3 col; varying float vY; void main(){ gl_FragColor = vec4(col, (1.0 - vY) * 0.04); }' }));
  cono.position.y = ALTEZZA * 0.6; piattaforma.add(cono);
  const polvere = (() => {
    const n = 380, pos = new Float32Array(n * 3), dati = [];
    for (let i = 0; i < n; i++) dati.push({ a: Math.random() * 6.283, r: 0.15 + Math.random() * 0.8, y: Math.random() * 2.6, v: 0.08 + Math.random() * 0.25 });
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    const p = new THREE.Points(g, new THREE.PointsMaterial({ color: colori.c, size: 0.012, transparent: true, opacity: 0.55,
                                                             blending: THREE.AdditiveBlending, depthWrite: false }));
    scena.add(p);
    return { p, pos, dati };
  })();
  piattaforma.visible = polvere.p.visible = OLOGRAFICO;
  // senza piattaforma: un'ombra morbida ai piedi, così sta in piedi su qualcosa invece di galleggiare
  const ombra = (() => {
    const t = document.createElement('canvas'); t.width = t.height = 128;
    const c = t.getContext('2d'), g = c.createRadialGradient(64, 64, 0, 64, 64, 64);
    g.addColorStop(0, 'rgba(0,0,0,.55)'); g.addColorStop(0.55, 'rgba(0,0,0,.22)'); g.addColorStop(1, 'rgba(0,0,0,0)');
    c.fillStyle = g; c.fillRect(0, 0, 128, 128);
    const o = new THREE.Mesh(new THREE.CircleGeometry(0.5, 48), new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(t),
      transparent: true, depthWrite: false }));
    o.rotation.x = -Math.PI / 2; o.scale.set(1, 0.32, 1); o.position.set(0, 0.07, 0.02); o.renderOrder = 1;
    o.visible = !OLOGRAFICO; scena.add(o); return o;
  })();

  // --- la figura: due fogli schiena contro schiena (davanti il disegno, dietro la schiena) ---
  const uni = {
    dim: { value: new THREE.Vector2(1, 1) }, collo: { value: new THREE.Vector2(0.5, 0.65) }, vita: { value: new THREE.Vector2(0.5, 0.27) },
    respiro: { value: 0 }, busto: { value: 0 }, rollio: { value: 0 }, annuisci: { value: 0 }, scuoti: { value: 0 }, curva: { value: 0.07 },
    petto: { value: 0 }, tempo: { value: 0 }, comparsa: { value: 0 }, opacita: { value: OLOGRAFICO ? 0.95 : 1 }, scatto: { value: 0 },
    olo: { value: OLOGRAFICO ? 1 : 0 },
    scattoY: { value: 0.5 }, bagliore: { value: 0 }, colA: { value: colori.a }, colB: { value: colori.b },
    px: { value: new THREE.Vector2(1, 1) }, bocca: { value: new THREE.Vector2() }, occhioA: { value: new THREE.Vector2() },
    occhioB: { value: new THREE.Vector2() }, boccaLarga: { value: 0.05 }, boccaAng: { value: 0 }, apertura: { value: 0 },
    occhioLargo: { value: 0.04 }, occhioAlto: { value: 0.52 }, scalaB: { value: 1 }, occhiAng: { value: 0 }, palpA: { value: 0 }, palpB: { value: 0 },
    pelle: { value: new THREE.Color() }, labbra: { value: new THREE.Color() }, dentro: { value: new THREE.Color() },
    ciglia: { value: new THREE.Color() },
  };
  const materiale = (mappa, retro) => new THREE.ShaderMaterial({
    uniforms: { ...uni, mappa: { value: mappa }, retro: { value: retro ? 1 : 0 },
                collo: retro ? { value: new THREE.Vector2() } : uni.collo, vita: retro ? { value: new THREE.Vector2() } : uni.vita },
    vertexShader: VERTICI, fragmentShader: FRAMMENTI, transparent: true, depthWrite: false, side: THREE.FrontSide });
  let davanti = null, dietro = null, pronto = false, base = 0.1;

  async function carica(info) {
    pronto = false;
    const punti = info.punti;
    const [tF, tR] = await Promise.all([leggiTrama(info.fronte, renderer), leggiTrama(info.schiena || info.fronte, renderer)]);
    const prop = punti.larghezza / punti.altezza, h = ALTEZZA * 0.98, w = h * prop;
    uni.dim.value.set(w, h);
    uni.px.value.set(punti.larghezza, punti.altezza);
    const uv = (p) => new THREE.Vector2(p[0], 1 - p[1]);
    uni.collo.value.copy(uv(punti.collo)); uni.vita.value.copy(uv(punti.vita));
    uni.bocca.value.set(punti.bocca[0], punti.bocca[1]);
    uni.occhioA.value.set(punti.occhio_a[0], punti.occhio_a[1]); uni.occhioB.value.set(punti.occhio_b[0], punti.occhio_b[1]);
    uni.boccaLarga.value = punti.bocca_larga; uni.boccaAng.value = THREE.MathUtils.degToRad(punti.bocca_angolo);
    uni.occhioLargo.value = punti.occhio_largo; uni.occhiAng.value = THREE.MathUtils.degToRad(punti.occhi_angolo);
    uni.occhioAlto.value = punti.occhio_alto || 0.52;   // quanto è alto l'occhio rispetto a quanto è largo
    uni.scalaB.value = punti.occhio_b_scala || 1;       // l'occhio lontano, in un viso di tre quarti
    const rgb = (c, d) => new THREE.Color(...(c || d).map((v) => v / 255));
    uni.pelle.value.copy(rgb(punti.pelle, [236, 205, 172])); uni.labbra.value.copy(rgb(punti.labbra, [150, 214, 226]));
    uni.dentro.value.copy(rgb(punti.bocca_dentro, [92, 30, 70])); uni.ciglia.value.copy(rgb(punti.ciglia, [96, 40, 150]));
    for (const m of [davanti, dietro]) if (m) { figura.remove(m); m.geometry.dispose(); m.material.dispose(); }
    const geo = () => new THREE.PlaneGeometry(w, h, 48, 64);
    davanti = new THREE.Mesh(geo(), materiale(tF, false));
    dietro = new THREE.Mesh(geo(), materiale(tR, true));
    dietro.material.uniforms.collo.value.set(1 - uni.collo.value.x, uni.collo.value.y);  // la schiena è specchiata
    dietro.material.uniforms.vita.value.set(1 - uni.vita.value.x, uni.vita.value.y);
    dietro.rotation.y = Math.PI;
    for (const m of [davanti, dietro]) { m.frustumCulled = false; m.renderOrder = 2; figura.add(m); }
    base = h / 2 + 0.08;
    uni.comparsa.value = 0; avvioSaluto = ora() + 0.8;
    pronto = true;
    return { umanoide: true };
  }

  // --- i movimenti ---
  const ora = () => performance.now() / 1000;
  const m = { yaw: 0, beccheggio: 0, salto: 0, scala: 1, rollio: 0, annuisci: 0, scuoti: 0, busto: 0, petto: 0, apertura: 0,
              palpA: 0, palpB: 0, vis: 1 };
  let voltata = false, voltataFino = 0, vicino = 1, nascosta = false, gesti = [];
  let prossimoBattito = 2, battito = -1, occhiolino = -1, avvioSaluto = 0, ultimoStato = '';
  const GESTI = {
    giro: { durata: 1.9, fa: (f, d) => { d.giro = Math.PI * 2 * liscio(0, 1, f); d.salto += 0.05 * Math.sin(Math.PI * f); } },
    annuisci: { durata: 1.5, fa: (f, d) => { d.annuisci += 0.9 * Math.max(0, Math.sin(f * Math.PI * 4)) * (1 - f * 0.4); } },
    no: { durata: 1.5, fa: (f, d) => { d.scuoti += Math.sin(f * Math.PI * 5) * (1 - f); d.yaw += Math.sin(f * Math.PI * 5) * (1 - f) * 0.12; } },
    inchino: { durata: 2.2, fa: (f, d) => { const k = campana(f, 0, 1); d.beccheggio += 0.42 * k; d.annuisci += 0.6 * k; } },
    salta: { durata: 1.0, fa: (f, d) => { d.salto += 0.32 * Math.sin(Math.PI * f) ** 1.2; d.scala *= 1 + 0.03 * Math.sin(Math.PI * f); } },
    balla: { durata: 6.5, fa: (f, d, t) => {
      const e = liscio(0, 0.08, f) * (1 - liscio(0.9, 1, f));
      d.busto += 0.07 * Math.sin(t * 6.2) * e; d.rollio += 0.12 * Math.sin(t * 6.2 + 0.6) * e;
      d.salto += 0.05 * Math.abs(Math.sin(t * 6.2)) * e; d.yaw += 0.25 * Math.sin(t * 3.1) * e; } },
    inclina: { durata: 2.6, fa: (f, d) => { d.rollio += 0.17 * campana(f, 0, 1); } },
    destra: { durata: 2.6, fa: (f, d) => { d.yaw -= 0.55 * campana(f, 0, 1); } },
    sinistra: { durata: 2.6, fa: (f, d) => { d.yaw += 0.55 * campana(f, 0, 1); } },
    saluta: { durata: 2.4, fa: (f, d) => { const k = Math.sin(Math.PI * f); d.salto += 0.07 * Math.sin(Math.PI * tra(f * 2, 0, 1));
      d.rollio += 0.1 * k; d.bagliore += 0.8 * k; d.annuisci += 0.4 * Math.max(0, Math.sin(f * Math.PI * 2)) * (1 - f); } },
    // si sgranchisce: petto in fuori, testa all'indietro, uno sbadiglio, poi ondeggia il busto e gira la testa
    sgranchisciti: { durata: 5.2, fa: (f, d, t) => {
      const su = campana(f, 0, 0.45);
      d.petto += su; d.annuisci -= 0.9 * su; d.beccheggio -= 0.1 * su; d.sbadiglio = Math.max(d.sbadiglio, campana(f, 0.08, 0.42));
      const giro = campana(f, 0.42, 0.95);
      d.busto += 0.06 * giro * Math.sin((f - 0.42) / 0.53 * Math.PI * 2); d.rollio += 0.16 * giro * Math.cos((f - 0.42) / 0.53 * Math.PI * 2);
      d.yaw += 0.18 * giro * Math.sin((f - 0.42) / 0.53 * Math.PI * 2); } },
    spalle: { durata: 1.6, fa: (f, d) => { const k = campana(f, 0, 1); d.petto += 0.5 * k; d.rollio += 0.08 * k; d.salto += 0.02 * k; } },
    esplodi: { durata: 2.8, fa: (f, d) => { d.vis *= f < 0.25 ? 1 - liscio(0, 0.25, f) : f < 0.45 ? 0 : liscio(0.45, 1, f); d.bagliore += 1 - Math.abs(f - 0.35) * 2; } },
  };
  GESTI.stiracchiati = GESTI.sgranchisciti;

  /** Un gesto chiesto a voce («girati», «annuisci», «fai un giro»…). Ritorna false se non lo conosce. */
  function gesto(nome) {
    const t = ora();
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
        return true;
    }
  }

  function movimenti(t, stato, L) {
    const d = { yaw: voltata ? Math.PI : 0, giro: 0, beccheggio: 0, salto: 0, scala: vicino, rollio: 0, annuisci: 0, scuoti: 0,
                busto: 0, petto: 0, bagliore: 0, vis: nascosta ? 0 : 1, sbadiglio: 0 };
    if (voltata && t > voltataFino) voltata = false;
    d.busto += 0.012 * ondaLenta(t, 0.37, 0.61, 0.93);
    d.rollio += 0.022 * ondaLenta(t, 0.23, 0.5, 0.81);
    if (stato === 'ascolto') { d.rollio += 0.07; d.scala *= 1.015; d.annuisci += 0.15; }
    else if (stato === 'pensa') { d.rollio -= 0.06; d.annuisci -= 0.35 + 0.1 * Math.sin(t * 0.8); d.busto -= 0.01; }
    else if (stato === 'parla') {
      d.annuisci += 0.35 * L * Math.max(0, Math.sin(t * 6.3));
      d.rollio += 0.035 * L * Math.sin(t * 2.2);
      d.busto += 0.02 * L * Math.sin(t * 1.6);
    }
    gesti = gesti.filter((g) => t < g.inizio + g.durata);
    for (const g of gesti) GESTI[g.nome].fa((t - g.inizio) / g.durata, d, t);
    return d;
  }

  // --- dimensioni e inquadratura ---
  let misura = '';
  function inquadra() {
    const w = tela.clientWidth, h = tela.clientHeight;
    if (!w || !h || misura === `${w}x${h}`) return;
    misura = `${w}x${h}`;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    // inquadrata dalla piattaforma alla testa (è una figura a mezzo busto: più vicina, si vede meglio ogni dettaglio)
    const altezzaScena = 2.28, distanza = (altezzaScena / 2) / Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) * Math.max(1, 0.7 / camera.aspect);
    camera.position.set(0, 1.16, distanza); camera.lookAt(0, 1.07, 0);
    camera.updateProjectionMatrix();
  }

  // --- il giro ---
  let fermo = false, prima = ora(), prossimoScatto = 3, livello = 0;
  const colTarget = { a: new THREE.Color(), b: new THREE.Color(), c: new THREE.Color() };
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
    livello += (L - livello) * Math.min(1, dt * 14);
    if (col) for (const k of ['a', 'b', 'c']) if (col[k]) { colTarget[k].set(col[k]); colori[k].lerp(colTarget[k], Math.min(1, dt * 3)); }
    if (stato !== ultimoStato) {
      if (stato === 'ascolto' && (ultimoStato === 'attesa' || ultimoStato === 'riposo')) gesto('saluta');
      ultimoStato = stato;
    }
    if (avvioSaluto && t > avvioSaluto) { gesto('saluta'); avvioSaluto = 0; }
    uni.tempo.value = t;
    if (pronto) {
      const d = movimenti(t, stato, livello);
      const k = Math.min(1, dt * 5);
      m.yaw += tra((d.yaw - m.yaw) * Math.min(1, dt * 2.6), -dt * 3.4, dt * 3.4);
      for (const n of ['beccheggio', 'salto', 'rollio', 'annuisci', 'scuoti', 'busto', 'petto']) m[n] += (d[n] - m[n]) * k;
      m.scala += (d.scala - m.scala) * Math.min(1, dt * 4);
      m.vis += (d.vis - m.vis) * Math.min(1, dt * 4);
      const voluto = Math.max(d.sbadiglio * 0.85, stato === 'parla'
        ? tra((livello - 0.05) * 2.3, 0, 1) * (0.62 + 0.38 * Math.abs(Math.sin(t * 13.7) * Math.sin(t * 7.3 + 1))) : 0);
      m.apertura += (voluto - m.apertura) * Math.min(1, dt * (voluto > m.apertura ? 22 : 14));
      if (t > prossimoBattito) { battito = t; prossimoBattito = t + 2.4 + Math.random() * 4; }
      const chiusura = (t0, dur) => (t0 < 0 || t - t0 > dur ? 0 : Math.sin(Math.PI * (t - t0) / dur));
      const b = chiusura(battito, 0.17);
      m.palpA = Math.max(b, d.sbadiglio * 0.7); m.palpB = Math.max(b, chiusura(occhiolino, 0.55), d.sbadiglio * 0.7);
      uni.rollio.value = m.rollio; uni.annuisci.value = m.annuisci; uni.scuoti.value = m.scuoti; uni.busto.value = m.busto;
      uni.petto.value = m.petto; uni.respiro.value = 0.5 + 0.5 * Math.sin(t * 1.45);
      uni.apertura.value = m.apertura; uni.palpA.value = m.palpA; uni.palpB.value = m.palpB;
      uni.bagliore.value = d.bagliore + livello * 0.15;
      uni.comparsa.value = Math.min(1, uni.comparsa.value + dt * 0.6) * m.vis;
      figura.rotation.y = m.yaw + d.giro;
      figura.rotation.x = m.beccheggio;
      figura.scale.setScalar(m.scala);
      figura.position.y = base * m.scala + m.salto + 0.02 * Math.sin(t * 0.9);
      figura.position.z = (m.scala - 1) * 0.6;
      // l'ombra segue i piedi: più piccola e chiara quando salta, sparisce con lei
      ombra.scale.set(m.scala * (1 - m.salto * 0.8), 0.32 * m.scala * (1 - m.salto * 0.8), 1);
      ombra.material.opacity = m.vis * uni.comparsa.value * tra(1 - m.salto * 2.5, 0.3, 1);
      if (OLOGRAFICO && t > prossimoScatto) { uni.scatto.value = (Math.random() - 0.5) * 2; uni.scattoY.value = 0.2 + Math.random() * 0.7; prossimoScatto = t + 4 + Math.random() * 7; }
      uni.scatto.value *= 0.82;
    }
    if (OLOGRAFICO) {
      for (const [a, v] of anelli) a.rotation.y = t * v * (stato === 'pensa' ? 3 : 1);
      disco.material.opacity = 0.75 + 0.25 * Math.sin(t * 2) + livello * 0.4;
      for (let i = 0; i < polvere.dati.length; i++) {
        const p = polvere.dati[i];
        p.y += p.v * dt * (stato === 'pensa' ? 2.2 : 1); if (p.y > 2.6) p.y = 0;
        p.a += dt * 0.2;
        polvere.pos.set([Math.cos(p.a) * p.r, p.y, Math.sin(p.a) * p.r], i * 3);
      }
      polvere.p.geometry.attributes.position.needsUpdate = true;
    }
    renderer.render(scena, camera);
  }
  requestAnimationFrame(giro);

  return {
    carica,
    gesto,
    saluta() { gesto('saluta'); },
    esplodi() { gesto('esplodi'); },
    distruggi() { fermo = true; renderer.dispose(); },
    get umanoide() { return true; },
  };
}
