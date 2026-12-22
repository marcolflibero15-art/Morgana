// «Modella con le mani»: il modello 3D sta davanti alla telecamera e le mani lo lavorano come argilla.
// Le regole sono poche, e uguali nell'ologramma (gesti_mani.js):
//   mano aperta → riposa, non tocca niente      🤏 pizzicare il modello → lo si lavora con l'attrezzo scelto
//   ✊ pugno (o pizzicare fuori) → lo si gira    ✊✊ due prese → si avvicina, si sposta, si inclina
//   ☝️ dito su un tasto → lo preme
// Ogni presa parte da com'è il modello in quel momento: niente salti. Tutto si può anche dire a voce (comando()) o toccare.

import { mappatura } from './mani.js';
import { lettoreGesti, presaDoppia, tastiInAria } from './gesti_mani.js';
import { FORME, Scultura, infittisci, salda } from './scultura.js';
import { leggendaMani } from './leggenda_mani.js';

const tra = (v, a, b) => Math.min(b, Math.max(a, v));
const GRADI = Math.PI / 180;

export const ATTREZZI = [
  { id: 'tira', icona: '🤏', nome: 'Tira', cosa: 'lo tiri dove vuoi' },
  { id: 'gonfia', icona: '🎈', nome: 'Gonfia', cosa: 'aggiunge argilla' },
  { id: 'scava', icona: '🥄', nome: 'Scava', cosa: 'toglie argilla' },
  { id: 'liscia', icona: '🧽', nome: 'Liscia', cosa: 'toglie i bozzi' },
  { id: 'appiattisci', icona: '📐', nome: 'Appiattisci', cosa: 'fa una faccia piatta' },
];
const GESTI = [
  { id: 'lavora', icona: '🤏', nome: 'Pizzica', cosa: ATTREZZI[0].cosa },
  { id: 'gira', icona: '✊', nome: 'Pugno', cosa: 'lo giri' },
  { id: 'doppia', icona: '✊✊', nome: 'Due pugni', cosa: 'grande, piccolo, sposta' },
  { id: 'dito', icona: '☝️', nome: 'Dito fermo', cosa: 'preme un tasto' },
  { id: 'riposo', icona: '🖐️', nome: 'Mano aperta', cosa: 'riposo' },
];
const VOCI = ['più grande', 'gira a destra', 'gonfia', 'scava', 'liscia', 'annulla', 'salva'];
const TUTTE = [
  ['Con le mani', 'pizzica fuori dal modello: lo giri · pizzica con due mani: tiri da due parti · pugno e pizzico insieme: giri mentre lavori · avvicina la mano mentre tiri: viene in avanti'],
  ['Lavorare', 'tira · gonfia · scava · liscia · appiattisci · liscia tutto'],
  ['Il pennello', 'pennello più grande · pennello più piccolo · più forte · più piano'],
  ['Guardarlo', 'gira a destra · a sinistra · da sopra · da sotto · da dietro · di lato · davanti · gira da solo · fermo'],
  ['Avvicinarlo', 'più grande · più piccolo · più su · più giù · al centro'],
  ['Rimediare', 'annulla · rifai · ricomincia'],
  ['Una forma nuova', 'argilla nuova · cubo · uovo · cilindro · cono · ciambella'],
  ['Il resto', 'specchio · togli lo specchio · salva · chiudi la leggenda · comandi · chiudi'],
  ['Trucchi', 'un po\' più grande · molto più grande · ancora (rifà l\'ultima)'],
];

let lasciata = null;  // la scultura non salvata dell'ultima volta: chiudere per sbaglio non fa perdere il lavoro

export async function modella3D({ contenitore, riquadro = contenitore, video, url, avvisa = () => {}, suComando = () => {} }) {
  const THREE = await import('three');
  // quanto può essere fine l'argilla: dipende dal computer (più punti = dettagli più piccoli)
  const forte = (navigator.hardwareConcurrency || 4) >= 8, FINE = forte ? 62 : 38, TRIANGOLI = forte ? 260000 : 90000;

  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, forte ? 3 : 1.5)); renderer.setClearColor(0x000000, 0);
  contenitore.appendChild(renderer.domElement);
  const scena = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(40, 1, 0.1, 100); camera.position.set(0, 0, 6);
  scena.add(new THREE.HemisphereLight(0xf3e8ff, 0x2e1065, 1.15));
  const luce = new THREE.DirectionalLight(0xffffff, 2); luce.position.set(2.5, 3.5, 4); scena.add(luce);
  const taglio = new THREE.DirectionalLight(0x67e8f9, 1.3); taglio.position.set(-4, 1, -2); scena.add(taglio);  // di lato: si vedono i rilievi
  const gruppo = new THREE.Group(); scena.add(gruppo);
  const materiale = new THREE.MeshStandardMaterial({ color: 0xc084fc, roughness: 0.5, metalness: 0.06 });
  let mesh = null, s = null, precedente = null, salvato = true;

  // --- la forma -----------------------------------------------------------------------------------------------
  const metti = ({ pos, idx }, ricorda = true) => {
    const vecchia = mesh && ricorda ? { mesh, s, salvato } : null;
    if (mesh) gruppo.remove(mesh);
    if (!vecchia) mesh?.geometry.dispose();
    precedente?.mesh.geometry.dispose(); precedente = vecchia;  // «annulla» rimette anche la forma di prima
    const g = new THREE.BufferGeometry(), nor = new Float32Array(pos.length);
    s = new Scultura(pos, nor, idx); s.tutteLeNormali(); s.simmetria = simmetria;
    g.setAttribute('position', new THREE.BufferAttribute(pos, 3).setUsage(THREE.DynamicDrawUsage));
    g.setAttribute('normal', new THREE.BufferAttribute(nor, 3).setUsage(THREE.DynamicDrawUsage));
    g.setIndex(new THREE.BufferAttribute(idx, 1));
    mesh = new THREE.Mesh(g, materiale); mesh.frustumCulled = false; gruppo.add(mesh);
    salvato = true;
  };
  const centra = (pos) => {  // in mezzo, raggio 1
    const a = [Infinity, Infinity, Infinity], b = [-Infinity, -Infinity, -Infinity];
    for (let i = 0; i < pos.length; i++) { const k = i % 3; a[k] = Math.min(a[k], pos[i]); b[k] = Math.max(b[k], pos[i]); }
    const c = a.map((v, k) => (v + b[k]) / 2); let r = 0;
    for (let i = 0; i < pos.length; i += 3) r = Math.max(r, Math.hypot(pos[i] - c[0], pos[i + 1] - c[1], pos[i + 2] - c[2]));
    for (let i = 0; i < pos.length; i++) pos[i] = (pos[i] - c[i % 3]) / (r || 1);
    return pos;
  };
  const daGeometria = (g) => { const f = g.index ? g.toNonIndexed() : g, p = salda(centra(f.attributes.position.array.slice())); f.dispose(); g.dispose(); return p; };
  const forma = (nome = 'sfera') => {
    if (nome === 'ciambella') { const g = new THREE.TorusGeometry(0.68, 0.32, forte ? 64 : 40, forte ? 190 : 120); g.rotateX(-60 * GRADI); return daGeometria(g); }
    const { pos, idx } = daGeometria(new THREE.IcosahedronGeometry(1, FINE)), f = FORME[nome] || FORME.sfera;
    for (let i = 0; i < pos.length; i += 3) { const [x, y, z] = f(pos[i], pos[i + 1], pos[i + 2]); pos[i] = x; pos[i + 1] = y; pos[i + 2] = z; }
    return { pos: centra(pos), idx };
  };
  let simmetria = false, ripresa = false;
  if (url) {
    try {
      const { STLLoader } = await import('three/addons/loaders/STLLoader.js');
      const g = await new STLLoader().loadAsync(url); g.rotateX(-Math.PI / 2);
      const p = daGeometria(g); metti(infittisci(p.pos, p.idx, forte ? 0.05 : 0.08, TRIANGOLI), false);
    } catch { metti(forma(), false); }
  } else if (lasciata) { metti(lasciata, false); salvato = false; ripresa = true; } else metti(forma(), false);
  lasciata = null;

  // --- dove sta: posizione, grandezza e verso (ci arriva sempre dolcemente) --------------------------------------
  const meta = { pos: new THREE.Vector3(), scala: 1, q: new THREE.Quaternion() };
  const X = new THREE.Vector3(1, 0, 0), Y = new THREE.Vector3(0, 1, 0), Z = new THREE.Vector3(0, 0, 1), q1 = new THREE.Quaternion();
  const verso0 = new THREE.Quaternion().setFromAxisAngle(X, 0.12);
  let base = 1, giostra = false, calma = 0, W = 1, H = 1;
  const alMondo = () => 2 * 6 * Math.tan(20 * GRADI) / H;  // quanto vale un pixel, all'altezza del modello
  const ruota = (asse, angolo) => { meta.q.premultiply(q1.setFromAxisAngle(asse, angolo)).normalize(); };
  const limiti = () => {
    const x = W * alMondo() / 2, y = H * alMondo() / 2;
    meta.scala = tra(meta.scala, 0.2, 6); meta.pos.set(tra(meta.pos.x, -x, x), tra(meta.pos.y, -y, y), 0);
  };
  const comEra = () => { meta.pos.set(0, 0, 0); meta.scala = base; meta.q.copy(verso0); };
  const adatta = () => {
    W = contenitore.clientWidth || 1; H = contenitore.clientHeight || 1;
    renderer.setSize(W, H); camera.aspect = W / H;
    // il modello sta nello spazio libero tra la leggenda e i tasti, non dietro
    const alto = L?.aperta ? Math.min(L.el.offsetTop + L.el.offsetHeight, H * 0.6) : 0, basso = barra.offsetHeight ? barra.offsetHeight + 14 : 0;
    const libero = Math.max(H - alto - basso, H * 0.25), prima = base;
    riquadro.style.setProperty('--barra', `${basso}px`);
    camera.setViewOffset(W, H, 0, -((alto + libero / 2) - H / 2), W, H);
    base = tra(Math.min(libero, W * 1.05) / H * 1.75, 0.3, 1);
    if (Math.abs(meta.scala - prima) < 0.01) meta.scala = base;  // se l'utente l'ha già ingrandito, resta com'è
  };
  const chiSta = (P) => new THREE.Vector2((P.x / W) * 2 - 1, -(P.y / H) * 2 + 1);
  const raggio = new THREE.Raycaster(), inversa = new THREE.Matrix4(), piano = new THREE.Plane();
  const colpisci = (P, margine = 0) => {  // dove il dito tocca il modello, nelle misure del modello
    raggio.setFromCamera(chiSta(P), camera);
    inversa.copy(mesh.matrixWorld).invert();
    const o = raggio.ray.origin.clone().applyMatrix4(inversa), v = raggio.ray.direction.clone().transformDirection(inversa);
    return s.tocca(o.toArray(), v.toArray(), margine);
  };

  // --- attrezzi -----------------------------------------------------------------------------------------------
  let attrezzo = 'tira', pennello = 0.3, forza = 1;
  const raggioPennello = () => pennello / Math.max(gruppo.scale.x, 0.05);  // grande uguale sullo schermo: avvicinandosi si lavora di fino
  const barra = document.createElement('div'); barra.className = 'arg-barra';
  const B = (c, icona, nome, titolo) => `<button type="button" data-c="${c}" title="${titolo || nome}"><i aria-hidden="true">${icona}</i><span>${nome}</span></button>`;
  barra.innerHTML = `<div class="arg-gruppo" role="group" aria-label="Attrezzi">${ATTREZZI.map((a) => B(a.id, a.icona, a.nome, `${a.nome}: ${a.cosa}`)).join('')}</div>
    <div class="arg-gruppo">${B('pennello_meno', '－', 'Piccolo', 'Pennello più piccolo')}<b class="arg-misura" title="Quanto è grande il pennello"><u></u></b>${B('pennello_piu', '＋', 'Grande', 'Pennello più grande')}</div>
    <div class="arg-gruppo">${B('annulla', '↶', 'Annulla')}${B('rifai', '↷', 'Rifai')}${B('specchio', '🪞', 'Specchio', 'Quello che fai da una parte succede anche dall\'altra')}</div>`;
  riquadro.append(barra);
  const segnaBarra = () => {
    for (const b of barra.querySelectorAll('[data-c]')) {
      const c = b.dataset.c, acceso = c === attrezzo || (c === 'specchio' && simmetria);
      b.classList.toggle('attivo', acceso);
      if (c === 'annulla') b.disabled = !s.indietro.length && !precedente;
      if (c === 'rifai') b.disabled = !s.avanti.length;
    }
    barra.querySelector('u').style.width = barra.querySelector('u').style.height = `${Math.round(6 + pennello * 34)}px`;
    const a = ATTREZZI.find((x) => x.id === attrezzo);
    L?.cambia('lavora', a.cosa, attrezzo === 'tira' ? 'Pizzica' : `Pizzica: ${a.nome.toLowerCase()}`);
  };
  barra.onclick = (e) => { const b = e.target.closest('[data-c]'); if (b) comando(b.dataset.c); };

  // --- i comandi: gli stessi dai tasti, dalla leggenda e dalla voce. Tornano cosa dire sullo schermo ----------------
  const sceglie = (id) => () => { attrezzo = id; smettiTutto(); return ATTREZZI.find((a) => a.id === id).nome; };
  const vista = (asse, gradi, testo) => () => { giostra = false; meta.q.copy(verso0); if (asse) ruota(asse, gradi * GRADI); return testo; };
  const sposta = (x, y, testo) => (n) => { meta.pos.x += x * 0.45 * n; meta.pos.y += y * 0.45 * n; limiti(); return testo; };
  const giro = (asse, gradi, testo) => (n) => { giostra = false; ruota(asse, gradi * n * GRADI); return testo; };
  const nuova = (nome, testo) => () => { smettiTutto(); metti(forma(nome)); sporca = true; return testo; };
  const COMANDI = {
    ...Object.fromEntries(ATTREZZI.map((a) => [a.id, sceglie(a.id)])),
    liscia_tutto: () => { smettiTutto(); s.segna(); s.lisciaTutto(6); toccata(); return 'Lisciato tutto'; },
    pennello_piu: (n) => { pennello = tra(pennello * 1.35 ** n, 0.07, 0.9); return 'Pennello più grande'; },
    pennello_meno: (n) => { pennello = tra(pennello / 1.35 ** n, 0.07, 0.9); return 'Pennello più piccolo'; },
    forte: (n) => { forza = tra(forza * 1.5 ** n, 0.3, 3); return 'Più forte'; },
    piano: (n) => { forza = tra(forza / 1.5 ** n, 0.3, 3); return 'Più delicato'; },
    piu_grande: (n) => { meta.scala *= 1.35 ** n; limiti(); return 'Più grande'; },
    piu_piccolo: (n) => { meta.scala /= 1.35 ** n; limiti(); return 'Più piccolo'; },
    gira_destra: giro(Y, 45, 'Giro a destra'), gira_sinistra: giro(Y, -45, 'Giro a sinistra'),
    gira_su: giro(X, -35, 'Giro in su'), gira_giu: giro(X, 35, 'Giro in giù'),
    inclina_destra: giro(Z, -25, 'Inclinato a destra'), inclina_sinistra: giro(Z, 25, 'Inclinato a sinistra'),
    vista_sopra: vista(X, 80, 'Da sopra'), vista_sotto: vista(X, -80, 'Da sotto'), vista_dietro: vista(Y, 180, 'Da dietro'),
    vista_lato: vista(Y, -90, 'Di lato'), vista_davanti: vista(null, 0, 'Davanti'),
    gira_sempre: () => { giostra = true; return 'Gira da solo: di\' «fermo»'; },
    fermo: () => { giostra = false; smettiTutto(); return 'Fermo'; },
    su: sposta(0, 1, 'Più su'), giu: sposta(0, -1, 'Più giù'), destra: sposta(1, 0, 'Più a destra'), sinistra: sposta(-1, 0, 'Più a sinistra'),
    centro: () => { giostra = false; comEra(); return 'Al centro'; },
    annulla: (n) => {
      smettiTutto();
      if (n > 1 && s.indietro.length > 1) for (let i = 0; i < 2; i++) s.annulla();
      if (!s.annulla()) {
        if (!precedente) return 'Non c\'è altro da annullare';
        gruppo.remove(mesh); mesh.geometry.dispose(); ({ mesh, s, salvato } = precedente); precedente = null; gruppo.add(mesh); s.simmetria = simmetria;
        sporca = true; return 'Rimessa la forma di prima';
      }
      toccata(); return 'Annullato';
    },
    rifai: () => { smettiTutto(); if (!s.rifai()) return 'Non c\'è niente da rifare'; toccata(); return 'Rifatto'; },
    da_capo: () => { smettiTutto(); if (!s.daCapo()) return 'È già come all\'inizio'; toccata(); return 'Com\'era all\'inizio'; },
    nuova: nuova('sfera', 'Argilla nuova'), cubo: nuova('cubo', 'Un cubo'), uovo: nuova('uovo', 'Un uovo'), cilindro: nuova('cilindro', 'Un cilindro'),
    cono: nuova('cono', 'Un cono'), ciambella: nuova('ciambella', 'Una ciambella'),
    specchio: (n, da) => { simmetria = da === 'voce' ? true : !simmetria; s.simmetria = simmetria; return simmetria ? 'Specchio acceso' : 'Specchio spento'; },
    specchio_via: () => { simmetria = false; s.simmetria = false; return 'Specchio spento'; },
    leggenda: () => { L.mostra(true); return ''; }, leggenda_via: () => { L.mostra(false); return ''; },
    aiuto: () => { L.mostra(true); L.elenco(true); return ''; },
  };
  let ultimo = null;
  function comando(id, quanto = 1, da = '') {
    if (id === 'ancora') { if (!ultimo) return null; [id] = ultimo; quanto *= ultimo[1]; }
    const f = COMANDI[id];
    if (!f) return suComando(id, quanto, da) ?? null;  // salva, chiudi: li fa chi ha aperto il riquadro
    calma = performance.now() + 900;
    const testo = f(quanto, da);
    if (!/^(leggenda|aiuto|fermo)/.test(id)) ultimo = [id, quanto];
    segnaBarra();
    if (testo && da !== 'zitto') avvisa({ testo, fatto: true, breve: true });
    return testo;
  }

  // --- le mani -----------------------------------------------------------------------------------------------
  const lettore = lettoreGesti(), opere = new Map();  // cosa sta facendo ogni mano
  let tracce = [], doppia = null, ultimaMano = 0, sporca = false;
  const toccata = () => { sporca = true; salvato = false; };
  const tasti = tastiInAria({
    trova(x, y) {
      const r = contenitore.getBoundingClientRect(), k = r.width / W || 1;
      const b = document.elementFromPoint(r.left + x * k, r.top + y * k)?.closest('button');
      return b && riquadro.contains(b) && !b.disabled ? b : null;
    },
  });
  const inLavoro = () => [...opere.values()].filter((o) => o.tipo === 'lavora');
  const iTira = () => inLavoro().filter((o) => o.attrezzo === 'tira');
  function smetti(id, scarta = false) {
    const o = opere.get(id); opere.delete(id);
    if (!o) return;
    if (o.tipo === 'doppia') { doppia = null; for (const [k, v] of opere) if (v.tipo === 'doppia') opere.set(k, { tipo: 'ferma' }); }
    if (o.tipo !== 'lavora') return;
    const altri = iTira(); s.riparti(altri); for (const a of altri) a.da = a.qui.slice();
    if (scarta || (!o.fatto && !inLavoro().length)) {  // non ha cambiato niente (o era solo un pugno che si chiudeva): non conta
      if (s.annulla()) s.avanti.pop();
      sporca = true;
    }
    segnaBarra();
  }
  function smettiTutto() { for (const id of [...opere.keys()]) { smetti(id); opere.set(id, { tipo: 'ferma' }); } }
  function comincia(h, t) {
    const P = h.punto;
    if (h.stato === 'pinza') {
      if (tasti.pinza(P, t)) { opere.set(h.id, { tipo: 'ferma' }); return; }
      const r = raggioPennello() * (attrezzo === 'tira' ? 1.45 : 1), c = colpisci(P, Math.min(r * 0.45, 0.14));
      if (c) {
        giostra = false;
        if (!inLavoro().length) s.segna();  // due mani insieme sono una mossa sola
        const o = { tipo: 'lavora', attrezzo, x: P.x, y: P.y, da0: t, r, c, misura: h.forma.misura, vicino: 0, qui: c.p.slice(), da: c.p.slice(), fatto: false };
        if (attrezzo === 'tira') {
          const altri = iTira(); s.riparti(altri); for (const a of altri) a.da = a.qui.slice();
          o.zone = s.afferra(c.p, r); o.mondo = mesh.localToWorld(new THREE.Vector3(...c.p));
          o.scarto = scarto(P, o.mondo);
        }
        opere.set(h.id, o); return;
      }
    }
    giostra = false;
    const altra = [...opere].find(([id, o]) => id !== h.id && o.tipo === 'gira'), ha = altra && tracce.find((x) => x.id === altra[0]);
    if (ha) {
      doppia = { a: h.id, b: ha.id, presa: presaDoppia(P, ha.punto), pos: meta.pos.clone(), scala: meta.scala, q: meta.q.clone(), x: (P.x + ha.punto.x) / 2, y: (P.y + ha.punto.y) / 2 };
      opere.set(h.id, { tipo: 'doppia' }); opere.set(ha.id, { tipo: 'doppia' });
    } else opere.set(h.id, { tipo: 'gira', x: P.x, y: P.y });
  }
  const sulPiano = (P, dove, avanti = 0) => {  // il punto sotto il dito, alla stessa distanza di quello preso
    piano.setFromNormalAndCoplanarPoint(Z, dove.clone().addScaledVector(Z, avanti));
    raggio.setFromCamera(chiSta(P), camera);
    return raggio.ray.intersectPlane(piano, new THREE.Vector3()) || dove.clone();
  };
  const scarto = (P, mondo) => mondo.clone().sub(sulPiano(P, mondo));

  const suMani = (mani) => {
    const t = ultimaMano = performance.now(), a = mappatura(video, contenitore);
    for (const m of mani) m.p = m.lm.map(a);
    tracce = lettore.leggi(mani, t);
    for (const h of tracce) {
      if (h.lasciata) { const o = opere.get(h.id); smetti(h.id, h.stato === 'pugno' && o?.tipo === 'lavora' && t - o.da0 < 320); }
      if (h.appena) comincia(h, t);
    }
    tracce = tracce.filter((h) => !h.finita);
    for (const id of [...opere.keys()]) if (!tracce.some((h) => h.id === id)) smetti(id);
    let puntato = null;
    for (const h of tracce) {
      const o = opere.get(h.id), P = h.punto;
      if (o?.tipo === 'gira' && h.vista) {
        const k = 6.2 / Math.min(W, H);
        ruota(Y, (P.x - o.x) * k); ruota(X, (P.y - o.y) * k); o.x = P.x; o.y = P.y;
      } else if (o?.tipo === 'lavora' && h.vista) {
        o.meta = P;
        // tirando verso di sé (la mano si avvicina e si vede più grande) l'argilla viene in avanti; le piccole differenze non contano
        const r = h.forma.misura / o.misura - 1; o.metaVicino = Math.abs(r) < 0.14 ? 0 : tra(r - Math.sign(r) * 0.14, -0.5, 0.9) * 2.2;
      }
      if (!o && h.vista && h.stato === 'libera' && h.forma.puntato) puntato = h.m.p[8];
    }
    if (doppia) {
      const h1 = tracce.find((h) => h.id === doppia.a), h2 = tracce.find((h) => h.id === doppia.b);
      if (h1?.vista && h2?.vista) {
        const r = doppia.presa(h1.punto, h2.punto), m = alMondo(), centro = sulPiano(doppia, new THREE.Vector3());
        q1.setFromAxisAngle(Z, -r.giro); meta.q.copy(doppia.q).premultiply(q1);
        const prima = meta.scala = tra(doppia.scala * r.scala, 0.2, 6);
        // si allarga attorno al punto tra le mani, e lo segue
        meta.pos.copy(doppia.pos).sub(centro).multiplyScalar(prima / doppia.scala).applyQuaternion(q1).add(centro);
        meta.pos.x += r.dx * m; meta.pos.y -= r.dy * m; limiti();
      }
    }
    const tasto = tasti.punta(puntato, t);
    const cosa = new Set([...opere.values()].map((o) => o.tipo).filter((x) => x !== 'ferma'));
    if (tasto) cosa.add('dito');
    if (!cosa.size && tracce.some((h) => h.vista && h.stato === 'libera' && h.forma.chiuse === 0 && t - h.nata > 1500)) cosa.add('riposo');
    L.accendi([...cosa]);
  };

  // --- cosa si vede ---------------------------------------------------------------------------------------------
  const anelli = [0, 1].map(() => {  // dove si lavora, e quanto è grande il pennello
    const m = new THREE.Mesh(new THREE.RingGeometry(0.94, 1, 56), new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, depthTest: false, side: THREE.DoubleSide }));
    m.visible = false; m.renderOrder = 5; scena.add(m); return m;
  });
  const n3 = new THREE.Vector3(), nm = new THREE.Matrix3();
  function mostraAnelli() {
    let i = 0;
    nm.getNormalMatrix(mesh.matrixWorld);
    for (const h of tracce) {
      const o = opere.get(h.id);
      if (i > 1 || !h.punto || (o && o.tipo !== 'lavora') || (!o && (h.stato !== 'libera' || tasti.el))) continue;
      const r = o?.r ?? raggioPennello() * (attrezzo === 'tira' ? 1.45 : 1), c = o ? (o.attrezzo === 'tira' ? { p: o.qui, n: o.c.n } : o.c) : colpisci(h.punto, Math.min(r * 0.45, 0.14));
      if (!c) continue;
      const m = anelli[i++]; m.visible = true;
      m.position.copy(mesh.localToWorld(n3.set(...c.p)));
      m.quaternion.setFromUnitVectors(Z, n3.set(...c.n).applyMatrix3(nm).normalize());
      m.scale.setScalar(r * gruppo.scale.x);
      m.material.color.set(o ? 0xf0abfc : 0x67e8f9); m.material.opacity = o ? 1 : 0.65;
    }
    for (; i < 2; i++) anelli[i].visible = false;
  }
  function lavora(dt, adesso) {
    if (adesso - ultimaMano > 450) return;  // la telecamera si è fermata: niente lavoro alla cieca
    const prese = [];
    for (const o of inLavoro()) {
      const k = 1 - Math.exp(-dt * 26), P = o.meta || o;
      o.x += (P.x - o.x) * k; o.y += (P.y - o.y) * k; o.vicino += ((o.metaVicino || 0) - o.vicino) * k;
      if (o.attrezzo === 'tira') {
        const w = sulPiano(o, o.mondo, o.vicino).add(o.scarto);
        o.qui = mesh.worldToLocal(w).toArray(); o.v = o.qui.map((v, j) => v - o.da[j]);
        if (o.fatto || Math.hypot(...o.v) > 0.012) { o.fatto = true; prese.push(o); }
      } else {
        const c = colpisci(o, o.r * 0.3); if (!c) continue;
        o.c = c; o.fatto = true; toccata();
        s.passa(o.attrezzo, c.p, c.n, o.r, dt, forza * tra((adesso - o.da0 - 60) / 260, 0, 1));  // comincia piano: un tocco breve fa poco
      }
    }
    if (prese.length) { s.trascina(prese); toccata(); }
  }
  let prima = performance.now(), vivo = true;
  function fotogramma() {
    if (!vivo) return;
    // lo stesso inseguimento morbido a qualsiasi frequenza dello schermo (60, 144 Hz…): conta il tempo passato
    const adesso = performance.now(), dt = Math.min(adesso - prima, 100) / 1000, k = 1 - Math.exp(-dt * 1000 / (adesso < calma ? 170 : 55));
    prima = adesso;
    if (giostra) { ruota(Y, dt * 0.7); }
    gruppo.position.lerp(meta.pos, k);
    gruppo.scale.setScalar(gruppo.scale.x + (meta.scala - gruppo.scale.x) * k);
    gruppo.quaternion.slerp(meta.q, k); gruppo.updateMatrixWorld(true);
    lavora(dt, adesso);
    if (sporca) { mesh.geometry.attributes.position.needsUpdate = true; mesh.geometry.attributes.normal.needsUpdate = true; sporca = false; }
    mostraAnelli();
    renderer.render(scena, camera);
    requestAnimationFrame(fotogramma);
  }

  let L = null;
  L = leggendaMani({
    contenitore: riquadro, gesti: GESTI, voci: VOCI, tutte: TUTTE, chiave: 'argilla', suCambio: () => requestAnimationFrame(adatta),
    suFrase: (f) => suComando('frase', f),
  });
  const osserva = new ResizeObserver(adatta); osserva.observe(contenitore); osserva.observe(L.el); osserva.observe(barra);
  adatta(); comEra(); gruppo.quaternion.copy(meta.q); gruppo.scale.setScalar(meta.scala); segnaBarra();
  requestAnimationFrame(fotogramma);
  if (ripresa) avvisa({ testo: 'Ho tenuto la tua scultura di prima. Per ricominciare: «argilla nuova»', fatto: true });

  return {
    suMani, comando, leggenda: L,
    // sopra lo scheletro della mano: il cerchio che si riempie sul tasto puntato
    sopra(c) {
      if (!tasti.el || !tasti.progresso) return;
      c.strokeStyle = '#fde68a'; c.lineWidth = 5; c.lineCap = 'round';
      c.beginPath(); c.arc(tasti.x, tasti.y, 24, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * tasti.progresso); c.stroke();
    },
    get attrezzo() { return attrezzo; },
    async salva() {  // in millimetri (circa 10 cm), dritto per la stampa
      const { STLExporter } = await import('three/addons/exporters/STLExporter.js');
      const g = mesh.geometry.clone().rotateX(Math.PI / 2); g.scale(50, 50, 50);
      const dati = new STLExporter().parse(new THREE.Mesh(g), { binary: true });
      g.dispose();
      const r = await (await fetch('/api/mani/salva', { method: 'POST', body: dati.buffer || dati })).json();
      if (r?.ok) salvato = true;
      return r;
    },
    ferma() {
      vivo = false; osserva.disconnect();
      if (!salvato) lasciata = { pos: s.pos, idx: s.idx };
      precedente?.mesh.geometry.dispose(); mesh.geometry.dispose(); materiale.dispose(); renderer.dispose(); renderer.domElement.remove(); barra.remove(); L.togli();
    },
    _prova: { get s() { return s; }, get mesh() { return mesh; }, gruppo, meta, camera, opere, colpisci, get doppia() { return doppia; }, get pennello() { return pennello; }, get simmetria() { return simmetria; }, tasti, get giostra() { return giostra; } },
  };
}
