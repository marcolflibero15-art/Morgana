// «Modella con le mani»: il modello 3D sta davanti alla telecamera e le mani lo lavorano come argilla.
// Non c'è niente da scegliere: che cosa stanno facendo le mani lo capisce intenzioni_mani.js (uguale per l'ologramma).
//   una mano aperta che ci passa sopra lo gira, una che si chiude lo prende e lo sposta, due mani ai lati lo ingrandiscono
//   due dita pizzicano e tirano l'argilla, un dito ci fa una fossetta, strofinando si liscia
// Quanta argilla si prende dipende da quanto è grande la mano sullo schermo: è quella che si vede tra le dita. Gli attrezzi
// scelti apposta (gonfia, appiattisci…) restano sotto «🧰 Attrezzi» e a voce (comando()).

import { mappatura } from './mani.js';
import { lettoreGesti, tastiInAria } from './gesti_mani.js';
import { capisciMani, scriviParole } from './intenzioni_mani.js';
import { FORME, Scultura, infittisci, salda } from './scultura.js';
import { leggendaMani } from './leggenda_mani.js';

const tra = (v, a, b) => Math.min(b, Math.max(a, v));
const GRADI = Math.PI / 180;

export const ATTREZZI = [
  { id: 'tira', icona: '✨', nome: 'Da sola', cosa: 'tiri l\'argilla' },
  { id: 'gonfia', icona: '🎈', nome: 'Gonfia', cosa: 'aggiunge argilla' },
  { id: 'scava', icona: '🥄', nome: 'Scava', cosa: 'toglie argilla' },
  { id: 'liscia', icona: '🧽', nome: 'Liscia', cosa: 'toglie i bozzi' },
  { id: 'appiattisci', icona: '📐', nome: 'Appiattisci', cosa: 'fa una faccia piatta' },
];
const GESTI = [
  { id: 'gira', icona: '🖐️', nome: 'Passaci la mano', cosa: 'lo giri' },
  { id: 'tieni', icona: '✊', nome: 'Afferralo', cosa: 'lo sposti, lo inclini' },
  { id: 'doppia', icona: '👐', nome: 'Due mani ai lati', cosa: 'grande o piccolo' },
  { id: 'lavora', icona: '🤏', nome: 'Pizzica', cosa: ATTREZZI[0].cosa },
  { id: 'premi', icona: '☝️', nome: 'Premi col dito', cosa: 'una fossetta' },
  { id: 'strofina', icona: '🧽', nome: 'Strofina', cosa: 'lo lisci' },
];
const PAROLE = { tira: '🤏 tiri l\'argilla', gonfia: '🎈 gonfi', scava: '🥄 scavi', liscia: '🧽 lisci', appiattisci: '📐 appiattisci' };
const VOCI = ['giralo', 'gonfia', 'scava', 'liscia tutto', 'specchio', 'no', 'salva'];
const TUTTE = [
  ['Mentre muovi la mano', 'giralo · spostalo · più grande · scava · gonfia · liscia · lascialo · no (disfa) · no, giralo'],
  ['Con le mani', 'un colpo di mano: gira da solo, appoggiaci la mano e si ferma · afferralo con una e lavoralo con l\'altra · pizzica con due mani: tiri da due parti · avvicina la mano mentre tiri: viene in avanti'],
  ['Lavorare', 'gonfia · scava · liscia · appiattisci: le dita fanno quello finché ti serve, poi torno a capirlo da sola · liscia tutto'],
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
  let attrezzo = 'tira', pennello = 0.3, forza = 1, attrezzoFino = 0;  // attrezzoFino: detto a voce vale finché lo si usa, poi torna a capirlo da sola
  // quanta argilla: quella che sta tra le dita, come si vede sullo schermo (il pennello la allarga o la stringe). Da vicino si lavora di fino
  const raggioMano = (h, quanto) => tra(tra(h.forma.misura * quanto * alMondo(), 0.1, 0.5) * pennello / 0.3, 0.05, 1) / Math.max(gruppo.scale.x, 0.05);
  let aperti = false;  // gli attrezzi si vedono?
  const barra = document.createElement('div'); barra.className = 'arg-barra';
  const B = (c, icona, nome, titolo) => `<button type="button" data-c="${c}" title="${titolo || nome}"><i aria-hidden="true">${icona}</i><span>${nome}</span></button>`;
  barra.innerHTML = `<div class="arg-gruppo arg-altro" role="group" aria-label="Attrezzi" hidden>${ATTREZZI.map((a) => B(a.id, a.icona, a.nome, `${a.nome}: ${a.cosa}`)).join('')}</div>
    <div class="arg-gruppo arg-altro" hidden>${B('pennello_meno', '－', 'Piccolo', 'Pennello più piccolo')}<b class="arg-misura" title="Quanto è grande il pennello"><u></u></b>${B('pennello_piu', '＋', 'Grande', 'Pennello più grande')}</div>
    <div class="arg-gruppo">${B('annulla', '↶', 'Annulla')}${B('rifai', '↷', 'Rifai')}${B('specchio', '🪞', 'Specchio', 'Quello che fai da una parte succede anche dall\'altra')}${B('attrezzi', '🧰', 'Attrezzi', 'Se vuoi sceglierli tu')}</div>`;
  riquadro.append(barra);
  const segnaBarra = () => {
    for (const b of barra.querySelectorAll('[data-c]')) {
      const c = b.dataset.c, acceso = c === attrezzo || (c === 'specchio' && simmetria);
      b.classList.toggle('attivo', acceso);
      if (c === 'annulla') b.disabled = !s.indietro.length && !precedente;
      if (c === 'rifai') b.disabled = !s.avanti.length;
    }
    barra.querySelector('u').style.width = barra.querySelector('u').style.height = `${Math.round(6 + pennello * 34)}px`;
    const a = ATTREZZI.find((x) => x.id === attrezzo), scelto = attrezzo !== 'tira', q = barra.querySelector('[data-c=attrezzi]');
    for (const g of barra.querySelectorAll('.arg-altro')) g.hidden = !aperti;
    q.classList.toggle('attivo', scelto || aperti); q.setAttribute('aria-expanded', aperti);
    q.querySelector('i').textContent = scelto ? a.icona : '🧰'; q.querySelector('span').textContent = scelto ? a.nome : 'Attrezzi';
    L?.cambia('lavora', a.cosa, scelto ? `Pizzica: ${a.nome.toLowerCase()}` : 'Pizzica');
  };
  barra.onclick = (e) => { const b = e.target.closest('[data-c]'); if (b) comando(b.dataset.c); };

  // --- i comandi: gli stessi dai tasti, dalla leggenda e dalla voce. Tornano cosa dire sullo schermo ----------------
  const sceglie = (id) => (n, da) => {
    attrezzo = id; attrezzoFino = da === 'voce' && id !== 'tira' ? performance.now() + 14000 : 0;
    const vive = da === 'voce' && id !== 'tira' ? inLavoro().filter((o) => o.tipo === 'lavora') : [];
    if (!vive.length) smettiTutto();
    else {  // le dita stavano già lavorando: quello che facevano diventa questo, nello stesso punto
      if (vive.some((o) => o.fatto) && s.annulla()) s.avanti.pop();
      s.segna(); sporca = true;
      for (const o of vive) Object.assign(o, { attrezzo: id, fatto: false, da0: performance.now(), parole: PAROLE[id], x: (o.meta || o).x, y: (o.meta || o).y });
    }
    return id === 'tira' ? 'Capisco da sola cosa fai' : ATTREZZI.find((a) => a.id === id).nome; };
  const vista = (asse, gradi, testo) => () => { giostra = false; slancio.x = slancio.y = 0; meta.q.copy(verso0); if (asse) ruota(asse, gradi * GRADI); return testo; };
  const sposta = (x, y, testo) => (n) => { meta.pos.x += x * 0.45 * n; meta.pos.y += y * 0.45 * n; limiti(); return testo; };
  const giro = (asse, gradi, testo) => (n) => { giostra = false; ruota(asse, gradi * n * GRADI); return testo; };
  // l'ha detto ma la mano resta ferma: lo fa lei
  let poi = 0, primaFrase = null, ultimaOpera = -1e9;
  const seNonSiMuove = (allora) => {
    const q = meta.q.clone(), x = meta.pos.clone(), k = meta.scala; clearTimeout(poi);
    poi = setTimeout(() => { if (vivo && q.angleTo(meta.q) < 0.06 && x.distanceTo(meta.pos) < 0.06 && Math.abs(k - meta.scala) < 0.06) allora(); }, 1300);
  };
  function comeNonDetto() {  // «no»: disfa l'ultima cosa, delle mani o delle parole
    const t = performance.now(), fatto = inLavoro().some((o) => o.fatto), f = primaFrase; clearTimeout(poi);
    const disfa = () => { if (s.annulla()) toccata(); return 'Come non detto'; };
    if (inLavoro().length) { smettiTutto(); return fatto ? disfa() : 'Come non detto'; }
    if (capite.correggi()) return 'Come non detto';
    if (t - ultimaOpera < 7000 && ultimaOpera > (f?.t || 0)) return disfa();  // l'ultima cosa l'hanno fatta le mani
    primaFrase = null;
    if (f && t - f.t < 9000) {
      if (s !== f.s) return COMANDI.annulla(1);
      if (s.indietro.length > f.n) disfa();
      giostra = false; slancio.x = slancio.y = 0; meta.pos.copy(f.segno.pos); meta.scala = f.segno.scala; meta.q.copy(f.segno.q); return 'Come non detto';
    }
    return null;
  }
  const segno = () => ({ pos: meta.pos.clone(), scala: meta.scala, q: meta.q.clone() });
  const zoom = (verso, testo) => (n, da, no) => { if (da !== 'voce' || !capite.vuole('scala', { no, verso })) { meta.scala *= 1.35 ** (n * verso); limiti(); } return testo; };
  const nuova = (nome, testo) => () => { smettiTutto(); metti(forma(nome)); sporca = true; return testo; };
  const COMANDI = {
    ...Object.fromEntries(ATTREZZI.map((a) => [a.id, sceglie(a.id)])),
    liscia_tutto: () => { smettiTutto(); s.segna(); s.lisciaTutto(6); toccata(); return 'Lisciato tutto'; },
    pennello_piu: (n) => { pennello = tra(pennello * 1.35 ** n, 0.07, 0.9); return 'Pennello più grande'; },
    pennello_meno: (n) => { pennello = tra(pennello / 1.35 ** n, 0.07, 0.9); return 'Pennello più piccolo'; },
    forte: (n) => { forza = tra(forza * 1.5 ** n, 0.3, 3); return 'Più forte'; },
    piano: (n) => { forza = tra(forza / 1.5 ** n, 0.3, 3); return 'Più delicato'; },
    piu_grande: zoom(1, 'Più grande'), piu_piccolo: zoom(-1, 'Più piccolo'),
    gira(n, da, no) {  // detto mentre la mano lo tiene: gira con lei. Se non lo muove, un quarto di giro lo fa lei
      const giralo = () => { capite.vuole(''); giostra = false; ruota(Y, 45 * n * GRADI); };
      const r = da === 'voce' ? capite.vuole('gira', { no }) : 0;
      if (r < 2) { if (da === 'voce' && tracce.some((h) => h.vista)) seNonSiMuove(giralo); else giralo(); }
      return 'Lo giri';
    },
    sposta: (n, da, no) => (capite.vuole('sposta', { no }) > 1 ? 'Lo sposti' : 'Muovi la mano: lo sposto con te'),
    lascia: () => { capite.vuole(''); smettiTutto(); return 'Lasciato'; }, no: () => comeNonDetto(),
    gira_destra: giro(Y, 45, 'Giro a destra'), gira_sinistra: giro(Y, -45, 'Giro a sinistra'),
    gira_su: giro(X, -35, 'Giro in su'), gira_giu: giro(X, 35, 'Giro in giù'),
    inclina_destra: giro(Z, -25, 'Inclinato a destra'), inclina_sinistra: giro(Z, 25, 'Inclinato a sinistra'),
    vista_sopra: vista(X, 80, 'Da sopra'), vista_sotto: vista(X, -80, 'Da sotto'), vista_dietro: vista(Y, 180, 'Da dietro'),
    vista_lato: vista(Y, -90, 'Di lato'), vista_davanti: vista(null, 0, 'Davanti'),
    gira_sempre: () => { giostra = true; return 'Gira da solo: di\' «fermo»'; },
    fermo: () => { giostra = false; slancio.x = slancio.y = 0; capite.vuole(''); smettiTutto(); return 'Fermo'; },
    attrezzi: () => { aperti = !aperti; return ''; },
    su: sposta(0, 1, 'Più su'), giu: sposta(0, -1, 'Più giù'), destra: sposta(1, 0, 'Più a destra'), sinistra: sposta(-1, 0, 'Più a sinistra'),
    centro: () => { giostra = false; slancio.x = slancio.y = 0; comEra(); return 'Al centro'; },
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
  function comando(id, quanto = 1, da = '', frase = '') {
    if (id === 'ancora') { if (!ultimo) return null; [id] = ultimo; quanto *= ultimo[1]; }
    const f = COMANDI[id];
    if (!f) return suComando(id, quanto, da) ?? null;  // salva, chiudi: li fa chi ha aperto il riquadro
    clearTimeout(poi);
    if (!/^(gira|sposta|lascia)$/.test(id)) calma = performance.now() + 900;
    if (!/^(leggenda|aiuto|attrezzi|no|lascia)/.test(id)) primaFrase = { t: performance.now(), segno: segno(), s, n: s.indietro.length };
    const testo = f(quanto, da, /^no\b/.test(frase));
    if (!/^(leggenda|aiuto|fermo|attrezzi|no|lascia)/.test(id)) ultimo = [id, quanto];
    if (/^(gira_|inclina|vista|su$|giu$|destra|sinistra|centro)/.test(id)) capite.scorda();
    segnaBarra();
    if (testo && da !== 'zitto') avvisa({ testo, fatto: true, breve: true });
    return testo;
  }

  // --- le mani -----------------------------------------------------------------------------------------------
  const lettore = lettoreGesti(), slancio = { x: 0, y: 0 };
  let tracce = [], ultimaMano = 0, sporca = false;
  const toccata = () => { sporca = true; salvato = false; };
  const trovaTasto = (x, y) => {
    const r = contenitore.getBoundingClientRect(), k = r.width / W || 1;
    const b = document.elementFromPoint(r.left + x * k, r.top + y * k)?.closest('button');
    return b && riquadro.contains(b) && !b.disabled ? b : null;
  };
  const tasti = tastiInAria({ trova: trovaTasto });
  const inLavoro = () => [...capite.opere.values()].filter((o) => o.attrezzo);
  const iTira = () => inLavoro().filter((o) => o.attrezzo === 'tira');
  const smettiTutto = () => capite.smetti(performance.now(), tracce);
  const sulPiano = (P, dove, avanti = 0) => {  // il punto sotto il dito, alla stessa distanza di quello preso
    piano.setFromNormalAndCoplanarPoint(Z, dove.clone().addScaledVector(Z, avanti));
    raggio.setFromCamera(chiSta(P), camera);
    return raggio.ray.intersectPlane(piano, new THREE.Vector3()) || dove.clone();
  };
  const cerchio = () => {  // dove sta il modello sullo schermo
    const v = meta.pos.clone().project(camera);
    return { x: (v.x + 1) / 2 * W, y: (1 - v.y) / 2 * H, r: Math.max(meta.scala / alMondo(), 70) };
  };
  const perPixel = () => 1 / Math.max(cerchio().r, 110);  // la superficie segue la mano, come un mappamondo sotto il palmo
  // una mossa sull'argilla: due mani insieme sono una mossa sola («annulla» le toglie tutte e due)
  const opera = (tipo, quale, P, r, c, h, t) => {
    if (!inLavoro().length) s.segna();
    return { tipo, attrezzo: quale, x: P.x, y: P.y, da0: t, r, c, misura: h.forma.misura, vicino: 0, qui: c.p.slice(), da: c.p.slice(), fatto: false, parole: tipo === 'premi' ? PAROLE[quale].replace(/^\S+/, '☝️') : PAROLE[quale] };
  };
  let due = null;  // le due mani: com'era all'ultimo passo
  const capite = capisciMani({
    cerchio, strofina: true, mirino: (P) => !trovaTasto(P.x, P.y) && !!colpisci(P),
    fai: {
      segno: () => segno(),
      torna: (x) => { meta.pos.copy(x.pos); meta.scala = x.scala; meta.q.copy(x.q); },
      ferma: () => { giostra = false; slancio.x = slancio.y = 0; },
      gira: (dx, dy) => { const k = perPixel(); ruota(Y, dx * k); ruota(X, dy * k); },
      slancio: (vx, vy) => { const k = perPixel() * 1000; slancio.x = tra(vy * k, -5, 5); slancio.y = tra(vx * k, -5, 5); },
      sposta: (dx, dy) => { const m = alMondo(); meta.pos.x += dx * m; meta.pos.y -= dy * m; limiti(); },
      ruota: ([x, y, z, w]) => { meta.q.premultiply(q1.set(x, y, z, w)).normalize(); },
      avvicina: (f) => { meta.scala *= f; limiti(); },
      doppia: (P) => { due = { ...P, scala: 1, dx: 0, dy: 0, giro: 0 }; },
      doppiaMuovi(r) {  // cresce attorno al punto tra le mani, e lo segue
        const m = alMondo(), k = r.scala / due.scala, qui = sulPiano({ x: due.x + due.dx, y: due.y + due.dy }, new THREE.Vector3()), prima = meta.scala;
        meta.scala = tra(meta.scala * k, 0.2, 6); q1.setFromAxisAngle(Z, due.giro - r.giro); meta.q.premultiply(q1).normalize();
        meta.pos.sub(qui).multiplyScalar(meta.scala / prima).applyQuaternion(q1).add(qui);
        meta.pos.x += (r.dx - due.dx) * m; meta.pos.y -= (r.dy - due.dy) * m; limiti(); Object.assign(due, r);
      },
      pizzica(h, t) {
        const P = h.punto;
        if (tasti.pinza(P, t)) return { tipo: 'ferma' };
        const r = raggioMano(h, 0.45), c = colpisci(P, tra(r * gruppo.scale.x * 0.45, 0.04, 0.14));
        if (!c) return null;  // lì non c'è argilla: vuol dire che lo prende
        const o = opera('lavora', attrezzo, P, r, c, h, t);
        if (attrezzo === 'tira') {
          const altri = iTira(); s.riparti(altri); for (const a of altri) a.da = a.qui.slice();
          o.zone = s.afferra(c.p, r); o.mondo = mesh.localToWorld(new THREE.Vector3(...c.p));
          o.scarto = o.mondo.clone().sub(sulPiano(P, o.mondo));
        }
        return o;
      },
      premi(h, P, t) { const c = colpisci(P); return c && opera('premi', attrezzo === 'tira' ? 'scava' : attrezzo, P, raggioMano(h, 0.3), c, h, t); },
      liscia(h, P, t) { const c = colpisci(P, 0.14); return c && opera('strofina', 'liscia', P, raggioMano(h, 0.6), c, h, t); },
      lavora(h, o, t, dove) {
        o.meta = dove || (o.tipo === 'premi' ? h.m.p[8] : h.punto);
        // tirando verso di sé (la mano si avvicina e si vede più grande) l'argilla viene in avanti; le piccole differenze non contano
        const r = h.forma.misura / o.misura - 1; o.metaVicino = Math.abs(r) < 0.14 ? 0 : tra(r - Math.sign(r) * 0.14, -0.5, 0.9) * 2.2;
      },
      molla(h, o, t) {
        const altri = iTira(); s.riparti(altri); for (const a of altri) a.da = a.qui.slice();
        if (o.fatto) ultimaOpera = t;
        // non ha cambiato niente, o era solo la mano che si chiudeva per prenderlo: non conta
        if ((h.stato === 'pugno' && o.tipo === 'lavora' && t - o.da0 < 320) || (!o.fatto && !inLavoro().length)) { if (s.annulla()) s.avanti.pop(); sporca = true; }
        segnaBarra();
      },
    },
  });

  const suMani = (mani) => {
    const t = ultimaMano = performance.now(), a = mappatura(video, contenitore);
    for (const m of mani) m.p = m.lm.map(a);
    tracce = capite.leggi(lettore.leggi(mani, t), t);
    const dito = tracce.find((h) => h.vista && h.stato === 'libera' && h.forma.puntato && capite.opere.get(h.id)?.tipo !== 'premi');
    const fanno = capite.fanno();
    if (tasti.punta(dito ? dito.m.p[8] : null, t)) fanno.push('premi');
    L.accendi(fanno);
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
      const f = capite.opere.get(h.id), o = f?.attrezzo ? f : null, mira = f?.tipo === 'mira';
      // la mano aperta gira, quella che sta per pizzicare mira: il cerchio dice quanta argilla prenderebbe
      if (i > 1 || !h.punto || (!o && !mira && (f || h.stato !== 'libera' || h.forma.aperta || h.forma.puntato || h.forma.apertura > 0.9))) continue;
      const r = o?.r ?? raggioMano(h, mira ? 0.3 : 0.45), c = o ? (o.attrezzo === 'tira' ? { p: o.qui, n: o.c.n } : o.c) : colpisci(mira ? h.m.p[8] : h.punto, mira ? 0 : tra(r * gruppo.scale.x * 0.45, 0.04, 0.14));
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
    if (attrezzoFino) {
      if (inLavoro().length) attrezzoFino = Math.max(attrezzoFino, adesso + 8000); else if (adesso > attrezzoFino) { attrezzoFino = 0; attrezzo = 'tira'; segnaBarra(); }
    }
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
    if (giostra) ruota(Y, dt * 0.7);
    if (slancio.x || slancio.y) {  // il colpo di mano: continua e rallenta piano
      ruota(Y, slancio.y * dt); ruota(X, slancio.x * dt);
      const f = Math.exp(-dt * 1.8); slancio.x *= f; slancio.y *= f;
      if (Math.hypot(slancio.x, slancio.y) < 0.06) slancio.x = slancio.y = 0;
    }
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
    contenitore: riquadro, gesti: GESTI, voci: VOCI, tutte: TUTTE, chiave: 'argilla3', titolo: 'Muovi le mani come con una cosa vera, e intanto parlami: capisco da sola.', suCambio: () => requestAnimationFrame(adatta),
    suFrase: (f) => suComando('frase', f),
  });
  const osserva = new ResizeObserver(adatta); osserva.observe(contenitore); osserva.observe(L.el); osserva.observe(barra);
  adatta(); comEra(); gruppo.quaternion.copy(meta.q); gruppo.scale.setScalar(meta.scala); segnaBarra();
  requestAnimationFrame(fotogramma);
  if (ripresa) avvisa({ testo: 'Ho tenuto la tua scultura di prima. Per ricominciare: «argilla nuova»', fatto: true });

  return {
    suMani, comando, leggenda: L,
    // sopra lo scheletro della mano: due parole su quello che ho capito, e il cerchio che si riempie sotto il dito
    sopra(c, largo) {
      for (const h of tracce) if (h.vista) scriviParole(c, h, capite.parole(h), largo);
      const mira = tracce.find((h) => h.vista && capite.opere.get(h.id)?.progresso), P = tasti.el ? tasti : mira?.m.p[8];
      const quanto = tasti.el ? tasti.progresso : mira && capite.opere.get(mira.id).progresso;
      if (!P || !quanto) return;
      c.strokeStyle = '#fde68a'; c.lineWidth = 5; c.lineCap = 'round';
      c.beginPath(); c.arc(P.x, P.y, 24, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * quanto); c.stroke();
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
    _prova: { get s() { return s; }, get mesh() { return mesh; }, gruppo, meta, camera, opere: capite.opere, capite, slancio, cerchio, colpisci, get doppia() { return capite.coppia; }, get pennello() { return pennello; }, get simmetria() { return simmetria; }, tasti, get giostra() { return giostra; } },
  };
}
