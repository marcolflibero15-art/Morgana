// 🥽 L'ologramma nella stanza, con il visore: si vede davanti a sé, della grandezza che si vuole (anche quella vera), e si
// prende con le mani o con i comandi del visore. Niente gesti da imparare: si pizzica quello che si vuole prendere.
//  - un pezzo del banco: lo si porta dove si vuole; lasciato vicino al suo posto ci scatta, con il peso cade
//  - tutto il modello: con una mano si sposta e si gira, con due si allarga e si stringe
//  - il metro: si pizzica un punto e si tira fino all'altro (o un punto per mano): misura mentre si muove
//  - il pannello: i tasti si toccano con l'indice, o si puntano da lontano
// `maniNelloSpazio` è la parte che ragiona e non sa niente del visore (riceve mani e tempo); `visore` è il collegamento
import * as THREE from 'three';

const V = () => new THREE.Vector3(), Q = () => new THREE.Quaternion(), M = () => new THREE.Matrix4();
const SU = new THREE.Vector3(0, 1, 0), UNO = new THREE.Vector3(1, 1, 1);
const VICINO = 0.045, SCALA_MIN = 0.02, SCALA_MAX = 6;  // a quanti metri dal modello una presa vale; quanto si può rimpicciolire
const soloGiro = (q) => { const y = 2 * Math.atan2(q.y, q.w); return Q().setFromAxisAngle(SU, y); };  // di un verso, solo quanto è girato sul tavolo

// --- Il pannello: una lavagna di luce con i tasti ------------------------------------------------------------------------
const LARGO = 0.3, ALTO = 0.4, PX = 640, PY = Math.round(PX * ALTO / LARGO), TESTA = 236, RIGHE = 6, COLONNE = 2;
function pannello() {
  const tela = document.createElement('canvas'); tela.width = PX; tela.height = PY;
  const trama = new THREE.CanvasTexture(tela); trama.colorSpace = THREE.SRGBColorSpace;
  const o = new THREE.Mesh(new THREE.PlaneGeometry(LARGO, ALTO), new THREE.MeshBasicMaterial({ map: trama, transparent: true, side: THREE.DoubleSide, depthWrite: false, toneMapped: false }));
  o.renderOrder = 20; o.visible = false;
  let tasti = [], scritto = '';
  const riquadro = (i) => { const l = (PX - 60) / COLONNE, a = (PY - TESTA - 24) / RIGHE; return [20 + (i % COLONNE) * (l + 20), TESTA + Math.floor(i / COLONNE) * a, l, a - 14]; };
  const aCapo = (c, testo, largo, righe) => {
    const r = ['']; for (const p of String(testo).split(/\s+/)) { const u = r.length - 1, t = r[u] ? `${r[u]} ${p}` : p; if (c.measureText(t).width <= largo || !r[u]) r[u] = t; else r.push(p); }
    if (r.length > righe) { r.length = righe; r[righe - 1] = r[righe - 1].replace(/.{2}$/, '…'); } return r;
  };
  return {
    o, get tasti() { return tasti; },
    scrivi({ titolo, dati, testo }, nuovi, sopra = -1) {
      const firma = JSON.stringify([titolo, dati, testo, nuovi, sopra]); if (firma === scritto) return; scritto = firma; tasti = nuovi;
      const c = tela.getContext('2d'); c.clearRect(0, 0, PX, PY);
      c.fillStyle = 'rgba(8,14,34,.86)'; c.beginPath(); c.roundRect(4, 4, PX - 8, PY - 8, 34); c.fill(); c.strokeStyle = 'rgba(103,232,249,.6)'; c.lineWidth = 3; c.stroke();
      c.fillStyle = 'rgba(103,232,249,.35)'; c.beginPath(); c.roundRect(PX / 2 - 60, 16, 120, 8, 4); c.fill();  // la maniglia: da qui si sposta
      c.textBaseline = 'middle'; c.textAlign = 'left'; c.fillStyle = '#fff'; c.font = '700 36px system-ui, sans-serif'; c.fillText(aCapo(c, titolo || '', PX - 60, 1)[0], 30, 62);
      c.fillStyle = '#67e8f9'; c.font = '600 25px system-ui, sans-serif'; c.fillText(aCapo(c, dati || '', PX - 60, 1)[0], 30, 102);
      c.fillStyle = 'rgba(224,242,254,.88)'; c.font = '400 25px system-ui, sans-serif'; aCapo(c, testo || '', PX - 60, 3).forEach((r, i) => c.fillText(r, 30, 140 + i * 31));
      tasti.slice(0, RIGHE * COLONNE).forEach((t, i) => {
        const [x, y, l, a] = riquadro(i);
        c.fillStyle = t.acceso ? 'rgba(14,116,144,.95)' : i === sopra ? 'rgba(88,60,150,.95)' : 'rgba(40,28,84,.9)'; c.beginPath(); c.roundRect(x, y, l, a, 22); c.fill();
        c.strokeStyle = i === sopra ? '#fde68a' : t.acceso ? '#67e8f9' : 'rgba(240,171,252,.35)'; c.lineWidth = i === sopra ? 5 : 2; c.stroke();
        c.fillStyle = '#fff'; c.textAlign = 'center'; let corpo = 28; do { c.font = `600 ${corpo}px system-ui, sans-serif`; } while (c.measureText(t.testo).width > l - 24 && --corpo > 17);
        c.fillText(t.testo, x + l / 2, y + a / 2 + 1); c.textAlign = 'left';
      });
      trama.needsUpdate = true;
    },
    tasto(x, y) {  // quale tasto c'è in quel punto del pannello (metri dal suo centro)
      const px = (x / LARGO + 0.5) * PX, py = (0.5 - y / ALTO) * PY;
      return tasti.slice(0, RIGHE * COLONNE).findIndex((_, i) => { const [a, b, l, h] = riquadro(i); return px >= a && px <= a + l && py >= b && py <= b + h; });
    },
    dentro: (x, y) => Math.abs(x) < LARGO / 2 && Math.abs(y) < ALTO / 2,
    centro(i) { const [x, y, l, a] = riquadro(i); return new THREE.Vector3(((x + l / 2) / PX - 0.5) * LARGO, (0.5 - (y + a / 2) / PY) * ALTO, 0); },
  };
}

// --- Le mani nello spazio ------------------------------------------------------------------------------------------------
// mani: [{ id, presa: Vector3, q: Quaternion, pinza, punta: Vector3|null, raggio: { o, d }|null }], in metri nella stanza.
// api: cerca(punto, largo) e mira(o, d) → null | { pz }, prendi(pz), muovi(pz, matrice), lascia(pz), misurando(), punto(p, largo),
// segna(a, b), ferma(), diritto() (il modello resta in piedi), dice(), tasti(), premi(id), vibra(id)
export function maniNelloSpazio({ mondo, banco, api }) {
  const lavagna = pannello(), tiene = new Map();  // cosa sta facendo ogni mano
  const p1 = V(), p2 = V(), q1 = Q(), s1 = V(), m1 = M(), m2 = M();
  let due = null, metro = null, sopra = -1, premuto = null, meta = null;
  const posaMano = (m, dove = M()) => dove.compose(m.presa, m.q, UNO);
  const locale = (o, punto, v = p1) => { o.updateWorldMatrix(true, false); return o.worldToLocal(v.copy(punto)); };
  function sulPannello(raggio) {  // dove il raggio incontra il pannello
    if (!raggio || !lavagna.o.visible) return null;
    const a = locale(lavagna.o, raggio.o, V()), b = locale(lavagna.o, V().copy(raggio.o).add(raggio.d), V()).sub(a);
    if (Math.abs(b.z) < 1e-5) return null; const t = -a.z / b.z; if (t < 0 || t > 3) return null;
    const x = a.x + b.x * t, y = a.y + b.y * t; return lavagna.dentro(x, y) ? { x, y, t } : null;
  }
  const premi = (i, m) => { const t = lavagna.tasti[i]; if (!t) return; api.vibra(m.id); premuto = { i, t: 0.18 }; api.premi(t.id); };
  function prendeTutto(m) {
    mondo.updateWorldMatrix(true, false); tiene.set(m.id, { cosa: 'tutto', off: posaMano(m).invert().multiply(mondo.matrixWorld), q0: mondo.quaternion.clone(), m0: m.q.clone() }); meta = null;
  }
  function inizia(m) {  // ha appena pizzicato: che cosa?
    const alto = locale(lavagna.o, m.presa), diFianco = lavagna.o.visible && lavagna.dentro(alto.x, alto.y) && Math.abs(alto.z) < 0.03;
    const r = diFianco ? { x: alto.x, y: alto.y } : sulPannello(m.raggio);
    if (r && (diFianco || !api.cerca(m.presa, VICINO))) {
      const i = lavagna.tasto(r.x, r.y);
      if (i >= 0) { premi(i, m); tiene.set(m.id, { cosa: 'niente' }); return; }
      lavagna.o.updateWorldMatrix(true, false); tiene.set(m.id, { cosa: 'pannello', off: posaMano(m).invert().multiply(lavagna.o.matrixWorld) }); return;
    }
    if (api.misurando()) { tiene.set(m.id, { cosa: 'metro' }); metro ||= { primo: null }; if (!metro.primo) metro.primo = { id: m.id, capo: api.punto(m.presa, VICINO) }; api.vibra(m.id); return; }
    const trovato = api.cerca(m.presa, VICINO) || (m.raggio && api.mira(m.raggio.o, m.raggio.d));
    if (!trovato) { tiene.set(m.id, { cosa: 'niente' }); return; }
    api.vibra(m.id);
    if (!trovato.pz) { prendeTutto(m); return; }
    for (const [id, t] of tiene) if (t.pz === trovato.pz) tiene.set(id, { cosa: 'niente' });  // da una mano all'altra
    if (![...tiene.values()].some((t) => t.pz === trovato.pz)) api.prendi(trovato.pz);
    trovato.pz.gruppo.updateWorldMatrix(true, false);
    tiene.set(m.id, { cosa: 'pezzo', pz: trovato.pz, off: posaMano(m).invert().multiply(trovato.pz.gruppo.matrixWorld) });
  }
  function finisce(id) {
    const t = tiene.get(id); tiene.delete(id); if (!t) return;
    if (t.cosa === 'pezzo') api.lascia(t.pz);
    if (t.cosa === 'metro') { if (metro && api.ferma()) api.vibra(id); metro = null; for (const [k, x] of tiene) if (x.cosa === 'metro') tiene.set(k, { cosa: 'niente' }); }
    if (t.cosa === 'tutto' && ![...tiene.values()].some((x) => x.cosa === 'tutto')) {  // lasciato quasi dritto: si raddrizza, come appoggiato
      const su = p1.copy(SU).applyQuaternion(mondo.quaternion); if (su.y > 0.94) meta = { q: soloGiro(mondo.quaternion) };
      api.posato?.();
    }
  }
  function conDue(a, b) {
    const d = V().subVectors(b.presa, a.presa), c = V().addVectors(a.presa, b.presa).multiplyScalar(0.5);
    if (!due || due.a !== a.id || due.b !== b.id) due = { a: a.id, b: b.id, d, c, p: mondo.position.clone(), q: mondo.quaternion.clone(), s: mondo.scale.x };
    const diritto = api.diritto(), k = THREE.MathUtils.clamp(due.s * d.length() / Math.max(due.d.length(), 0.02), SCALA_MIN, SCALA_MAX) / due.s;
    if (diritto) q1.setFromAxisAngle(SU, Math.atan2(d.x, d.z) - Math.atan2(due.d.x, due.d.z)); else q1.setFromUnitVectors(p1.copy(due.d).normalize(), p2.copy(d).normalize());
    mondo.position.copy(due.p).sub(due.c).multiplyScalar(k).applyQuaternion(q1).add(c); mondo.quaternion.copy(q1).multiply(due.q); mondo.scale.setScalar(due.s * k);
  }
  return {
    lavagna, tiene, get occupate() { return [...tiene.values()].some((t) => t.cosa !== 'niente'); },
    vai(q, p, s) { meta = { q, p, s }; },
    svuota() { for (const id of [...tiene.keys()]) finisce(id); due = null; metro = null; meta = null; },
    passo(mani, dt) {
      for (const id of [...tiene.keys()]) if (!mani.some((m) => m.id === id && m.pinza)) finisce(id);  // lasciato, o la mano non si vede più
      for (const m of mani) if (m.pinza && !tiene.has(m.id)) inizia(m);
      const tutto = mani.filter((m) => tiene.get(m.id)?.cosa === 'tutto');
      if (tutto.length > 1) conDue(tutto[0], tutto[1]);
      else {
        if (due) { due = null; if (tutto[0]) prendeTutto(tutto[0]); }  // ne resta una: continua da dov'è
        if (tutto[0]) {
          const t = tiene.get(tutto[0].id); m1.multiplyMatrices(posaMano(tutto[0], m1), t.off).decompose(p1, q1, s1); mondo.position.copy(p1);
          if (api.diritto()) {  // in piedi: gira solo su se stesso, e resta sotto la mano
            const giro = soloGiro(q1.copy(tutto[0].q).multiply(q2(t.m0))); mondo.quaternion.copy(giro).multiply(soloGiro(t.q0));
            p2.setFromMatrixPosition(m2.copy(t.off).invert()); mondo.position.copy(tutto[0].presa).sub(p2.multiplyScalar(1).applyMatrix4(m2.compose(ZERO, mondo.quaternion, mondo.scale)));
          } else mondo.quaternion.copy(q1);
        }
      }
      if (meta && !tutto.length) {
        const k = 1 - Math.exp(-dt * 9); if (meta.q) mondo.quaternion.slerp(meta.q, k); if (meta.p) mondo.position.lerp(meta.p, k); if (meta.s) mondo.scale.setScalar(mondo.scale.x * (meta.s / mondo.scale.x) ** k);
        if ((!meta.q || mondo.quaternion.angleTo(meta.q) < 0.004) && (!meta.p || mondo.position.distanceTo(meta.p) < 0.001) && (!meta.s || Math.abs(mondo.scale.x / meta.s - 1) < 0.004)) { if (meta.q) mondo.quaternion.copy(meta.q); if (meta.p) mondo.position.copy(meta.p); if (meta.s) mondo.scale.setScalar(meta.s); meta = null; }
      }
      mondo.updateMatrixWorld(true);
      for (const m of mani) {
        const t = tiene.get(m.id);
        if (t?.cosa === 'pezzo') api.muovi(t.pz, m1.multiplyMatrices(posaMano(m, m1), t.off));
        else if (t?.cosa === 'pannello') { m1.multiplyMatrices(posaMano(m, m1), t.off).decompose(lavagna.o.position, q1, s1); lavagna.o.quaternion.copy(q1); }
      }
      if (metro) {  // un capo dove si è pizzicato, l'altro segue la mano; con tutte e due le mani, un capo per mano
        const chi = mani.filter((m) => tiene.get(m.id)?.cosa === 'metro');
        if (chi.length > 1) api.segna(api.punto(chi[0].presa, VICINO), api.punto(chi[1].presa, VICINO)); else if (chi[0]) api.segna(metro.primo.capo, api.punto(chi[0].presa, VICINO));
      }
      // l'indice sul pannello: il tasto si accende da vicino e si preme passandoci attraverso
      sopra = -1;
      if (lavagna.o.visible) {
        for (const m of mani) {
          if (tiene.has(m.id)) { m.eraFuori = false; continue; }
          if (m.punta) {
            const l = locale(lavagna.o, m.punta), dentro = lavagna.dentro(l.x, l.y), i = dentro && l.z < 0.07 && l.z > -0.05 ? lavagna.tasto(l.x, l.y) : -1, f = fuori.get(m.id);
            if (i >= 0) { sopra = i; if (l.z < 0.004 && f) { fuori.set(m.id, false); premi(i, m); } }
            if (!dentro || l.z > 0.018) fuori.set(m.id, l.z > 0 || !dentro);
            if (i >= 0) continue;
          }
          const r = sulPannello(m.raggio); if (r && sopra < 0) sopra = lavagna.tasto(r.x, r.y);
        }
        if (premuto && (premuto.t -= dt) <= 0) premuto = null;
        lavagna.scrivi(api.dice(), api.tasti(), premuto ? premuto.i : sopra);
      }
    },
    get sopra() { return sopra; },
  };
}
const fuori = new Map(), ZERO = V(), tmpInv = Q(), q2 = (q) => tmpInv.copy(q).invert();

// --- Il collegamento con il visore ---------------------------------------------------------------------------------------
const GIUNTI = ['wrist', 'thumb-tip', 'index-finger-tip', 'middle-finger-tip', 'ring-finger-tip', 'pinky-finger-tip', 'index-finger-phalanx-proximal', 'middle-finger-phalanx-proximal', 'pinky-finger-phalanx-proximal'];
export function visore({ renderer, scena, camera, mondo, banco, api }) {
  const logica = maniNelloSpazio({ mondo, banco, api }), ricordi = new Map(), luci = new THREE.Group();
  const sfera = new THREE.SphereGeometry(1, 12, 8), lucePunta = new THREE.MeshBasicMaterial({ color: '#a5f3fc', transparent: true, opacity: 0.85 }), luceFilo = new THREE.LineBasicMaterial({ color: '#a5f3fc', transparent: true, opacity: 0.5 });
  let sessione = null, modo = '', pronta = false, primo = true, fonte = null, attesa = 0;
  const sa = (m) => navigator.xr?.isSessionSupported(m).catch(() => false);
  async function prepara() {  // c'è un visore? (su un telefono la realtà aumentata è l'altro tasto, «Sul tavolo»)
    if (!navigator.xr) return false;
    modo = (await sa('immersive-ar')) ? 'immersive-ar' : (await sa('immersive-vr')) ? 'immersive-vr' : '';
    return !!modo;
  }
  const mano = (id) => { let r = ricordi.get(id); if (!r) { r = { presa: V(), q: Q(), punta: V(), pinza: false, visto: 0, luci: [], filo: null }; ricordi.set(id, r); } return r; };
  function leggi(frame, spazio, dt, ora) {  // le mani (o i comandi) di questo istante, con un filo di calma contro i tremolii
    const mani = [], posa = (s) => (s ? frame.getPose(s, spazio) : null);
    [...sessione.inputSources].forEach((src, n) => {
      const id = src.handedness && src.handedness !== 'none' ? src.handedness : `x${n}`, r = mano(id); let presa = null, q = null, punta = null, pinza = false;
      if (src.hand) {
        const g = {}; for (const k of GIUNTI) { const s = src.hand.get(k), p = s && frame.getJointPose?.(s, spazio); if (p) g[k] = p.transform; }
        const a = g['thumb-tip']?.position, b = g['index-finger-tip']?.position; if (!a || !b || !g.wrist) return;
        const largo = Math.hypot(a.x - b.x, a.y - b.y, a.z - b.z); pinza = r.pinza ? largo < 0.03 : largo < 0.017;  // si chiude stretta, si apre larga: non si perde la presa
        presa = V().set((a.x + b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2); q = Q().copy(g.wrist.orientation); punta = V().copy(b); r.giunti = g;
      } else {
        const p = posa(src.gripSpace) || posa(src.targetRaySpace); if (!p) return; r.giunti = null;
        presa = V().copy(p.transform.position); q = Q().copy(p.transform.orientation);
        pinza = src.targetRayMode === 'transient-pointer' || !!(src.gamepad?.buttons[0]?.pressed || src.gamepad?.buttons[1]?.pressed);
      }
      const t = posa(src.targetRaySpace), raggio = t && { o: V().copy(t.transform.position), d: V().set(0, 0, -1).applyQuaternion(Q().copy(t.transform.orientation)) };
      if (!src.hand && raggio) punta = presa.clone().addScaledVector(raggio.d, 0.06);
      if (ora - r.visto > 0.4) { r.presa.copy(presa); r.q.copy(q); } else {  // ferma: più calma; veloce: segue subito
        const v = r.presa.distanceTo(presa) / Math.max(dt, 1e-3), k = 1 - Math.exp(-dt * (16 + v * 130)); r.presa.lerp(presa, k); r.q.slerp(q, 1 - Math.exp(-dt * (18 + r.q.angleTo(q) / Math.max(dt, 1e-3) * 12)));
      }
      r.pinza = pinza; r.visto = ora; r.src = src; mani.push({ id, presa: r.presa, q: r.q, pinza, punta, raggio });
    });
    return mani;
  }
  function disegna(mani, ora) {  // le punte delle dita, e il filo di luce quando si punta il pannello da lontano
    for (const [id, r] of ricordi) {
      const m = mani.find((x) => x.id === id), g = m && r.giunti, tutte = renderer.xr.getEnvironmentBlendMode() === 'opaque', chi = g ? (tutte ? GIUNTI : ['thumb-tip', 'index-finger-tip']) : [];
      chi.forEach((k, i) => { const l = r.luci[i] ||= (() => { const x = new THREE.Mesh(sfera, lucePunta); x.renderOrder = 21; luci.add(x); return x; })(); l.visible = !!g[k]; if (g[k]) l.position.copy(g[k].position); l.scale.setScalar(m.pinza ? 0.0065 : 0.0045); });
      for (let i = chi.length; i < r.luci.length; i++) r.luci[i].visible = false;
      r.filo ||= (() => { const x = new THREE.Line(new THREE.BufferGeometry().setFromPoints([V(), V()]), luceFilo); x.frustumCulled = false; x.renderOrder = 21; luci.add(x); return x; })();
      r.filo.visible = !!(m?.raggio && !logica.tiene.has(id) && (!g || logica.sopra >= 0));
      if (r.filo.visible) { const p = r.filo.geometry.getAttribute('position'), f = V().copy(m.raggio.o).addScaledVector(m.raggio.d, 1.2); p.setXYZ(0, m.raggio.o.x, m.raggio.o.y, m.raggio.o.z); p.setXYZ(1, f.x, f.y, f.z); p.needsUpdate = true; }
      if (!m && ora - r.visto > 2) { for (const l of [...r.luci, r.filo]) luci.remove(l); r.filo?.geometry.dispose(); ricordi.delete(id); }
    }
  }
  function davanti(frame, spazio) {  // appena entrati: il modello davanti agli occhi, un po' in basso, e il pannello alla sua sinistra
    const v = frame.getViewerPose(spazio); if (!v) return false;
    const testa = V().copy(v.transform.position), d = V().set(0, 0, -1).applyQuaternion(Q().copy(v.transform.orientation)); d.y = 0; if (d.length() < 0.1) d.set(0, 0, -1); d.normalize();
    const q = Q().setFromAxisAngle(SU, Math.atan2(-d.x, -d.z)), lato = V().crossVectors(d, SU).normalize();
    mondo.position.copy(testa).addScaledVector(d, 0.62).addScaledVector(SU, -0.42); mondo.quaternion.copy(q); mondo.scale.setScalar(0.22);
    logica.lavagna.o.position.copy(testa).addScaledVector(d, 0.52).addScaledVector(lato, -0.34).addScaledVector(SU, -0.16);
    logica.lavagna.o.quaternion.setFromRotationMatrix(M().lookAt(testa, logica.lavagna.o.position, SU)); logica.lavagna.o.visible = true;
    return true;
  }
  async function appoggia(forte = false) {  // cerca il piano vero sotto il modello (tavolo, pavimento) e ce lo posa
    if (!sessione?.requestHitTestSource || typeof XRRay === 'undefined') { if (forte) api.suggerisci('Questo visore non mi dice dove sono i tavoli: appoggialo tu con la mano.'); return; }
    const p = mondo.position; fonte?.cancel?.(); fonte = null; attesa = 45;
    const suo = await sessione.requestHitTestSource({ space: renderer.xr.getReferenceSpace(), offsetRay: new XRRay({ x: p.x, y: p.y + (forte ? 0.5 : 0.12), z: p.z, w: 1 }, { x: 0, y: -1, z: 0, w: 0 }) }).catch(() => null);
    if (suo) { fonte = suo; fonte.forte = forte; } else if (forte) api.suggerisci('Qui non riesco a trovare il tavolo.');
  }
  function cercaPiano(frame, spazio) {
    if (!fonte) return;
    const y = frame.getHitTestResults(fonte).map((r) => r.getPose(spazio)?.transform.position.y).filter((v) => v !== undefined).sort((a, b) => b - a)[0], forte = fonte.forte;
    if (y === undefined) { if (--attesa <= 0) { fonte.cancel?.(); fonte = null; if (forte) api.suggerisci('Non vedo un piano qui sotto: guarda un attimo il tavolo e riprova.'); } return; }
    fonte.cancel?.(); fonte = null;
    if (forte || Math.abs(y - mondo.position.y) < 0.09) { logica.vai(soloGiro(mondo.quaternion), V().copy(mondo.position).setY(y), null); api.vibra(null); }
  }
  return {
    prepara, logica, appoggia, get sessione() { return sessione; }, get modo() { return modo; }, get attivo() { return !!sessione && pronta; },
    async entra() {
      if (sessione) return true;
      const s = await navigator.xr.requestSession(modo, { optionalFeatures: ['hand-tracking', 'hit-test', 'local-floor'] }).catch(() => null);
      if (!s) return false;
      sessione = s; pronta = false; primo = true; renderer.xr.setReferenceSpaceType('local');
      s.addEventListener('end', () => {
        logica.svuota(); sessione = null; pronta = false; fonte = null; scena.remove(luci, logica.lavagna.o); logica.lavagna.o.visible = false; fuori.clear();
        for (const r of ricordi.values()) for (const l of [...r.luci, r.filo]) if (l) luci.remove(l); ricordi.clear();
        mondo.position.set(0, 0, 0); mondo.quaternion.identity(); mondo.scale.setScalar(1); api.uscito();
      });
      api.entrato(modo); scena.add(luci, logica.lavagna.o); await renderer.xr.setSession(s); pronta = true; return true;
    },
    esci() { sessione?.end(); },
    grande(scala) { logica.vai(soloGiro(mondo.quaternion), null, THREE.MathUtils.clamp(scala, 1e-4, 60)); },
    vibra(id) { const h = [...(sessione?.inputSources || [])].filter((s) => !id || s.handedness === id).map((s) => s.gamepad?.hapticActuators?.[0]).filter(Boolean); for (const x of h) x.pulse?.(0.5, 25); },
    anima(frame, dt) {
      if (!sessione || !pronta) return;
      const spazio = renderer.xr.getReferenceSpace(), ora = performance.now() / 1000; if (!spazio) return;
      if (primo) { if (!davanti(frame, spazio)) return; primo = false; mondo.visible = true; }
      const mani = leggi(frame, spazio, Math.max(dt, 1e-3), ora); logica.passo(mani, dt); cercaPiano(frame, spazio); disegna(mani, ora);
    },
  };
}
