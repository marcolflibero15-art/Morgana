// 📏 Il metro dell'ologramma: due punti (toccati col mouse o col dito, tra due dita o tra le due mani) e la distanza vera
// tra loro. I capi restano attaccati ai pezzi: spostandone uno, la misura cambia mentre lo si muove
import * as THREE from 'three';

const virgola = (v, d) => v.toFixed(d).replace(/\.?0+$/, '').replace('.', ',');
export function lungo(mm) {  // come lo direbbe una persona: millimetri, poi centimetri, poi metri
  if (mm < 100) return `${virgola(mm, mm < 10 ? 2 : 1)} mm`;
  return mm < 1000 ? `${virgola(mm / 10, 1)} cm` : `${virgola(mm / 1000, 2)} m`;
}

// «trenta centimetri», «1 metro e 20», «un metro e mezzo», «12,5 cm»: in millimetri (0 = non è una misura)
const UNITA = { zero: 0, un: 1, uno: 1, una: 1, due: 2, tre: 3, quattro: 4, cinque: 5, sei: 6, sette: 7, otto: 8, nove: 9, dieci: 10, undici: 11, dodici: 12, tredici: 13, quattordici: 14, quindici: 15, sedici: 16, diciassette: 17, diciotto: 18, diciannove: 19 };
const DECINE = { venti: 20, trenta: 30, quaranta: 40, cinquanta: 50, sessanta: 60, settanta: 70, ottanta: 80, novanta: 90 };
export function numero(s) {
  s = String(s).trim().toLowerCase(); if (/^\d+(?:[.,]\d+)?$/.test(s)) return Number(s.replace(',', '.'));
  if (s in UNITA) return UNITA[s];
  const c = s.match(/^(due|tre|quattro|cinque|sei|sette|otto|nove)?cento(.*)$/);
  if (c) { const r = c[2] ? numero(c[2]) : 0; return Number.isNaN(r) ? NaN : (c[1] ? UNITA[c[1]] : 1) * 100 + r; }
  for (const [n, v] of Object.entries(DECINE)) {
    if (s === n) return v;
    const corta = n.slice(0, -1);  // ventuno, trentotto
    if (s.startsWith(n)) { const r = UNITA[s.slice(n.length).replace('tré', 'tre')]; if (r > 0 && r < 10) return v + r; }
    if (s === `${corta}uno`) return v + 1; if (s === `${corta}otto`) return v + 8;
  }
  return NaN;
}
const PER = (u) => (/^(?:mm|millim)/.test(u) ? 1 : /^(?:cm|centim)/.test(u) ? 10 : 1000);
export function misuraDetta(frase) {
  const m = String(frase).toLowerCase().match(/(\d+(?:(?:[.,]| virgola | )\d+)?|[a-zà-ù]+) (mm|millimetr[oi]|cm|centimetr[oi]|m|metr[oi])\b(?: e (mezzo|\d+|[a-zà-ù]+)(?: (mm|millimetri|cm|centimetri))?)?/);
  if (!m) return 0;
  // scritta a voce la virgola può sparire: «12 5 cm» è dodici e mezzo, «1 200 mm» milleduecento
  const n = numero(m[1].replace(' virgola ', '.').replace(/ (\d{3})$/, '$1').replace(' ', '.')), u = PER(m[2]); if (!(n > 0)) return 0;
  let mm = n * u;
  if (m[3] === 'mezzo') mm += u / 2; else if (m[3]) { const r = numero(m[3]); if (r > 0) mm += r * (m[4] ? PER(m[4]) : u === 1000 ? 10 : 1); }
  return mm;
}

export const quale = (frase) => (/larg/.test(frase) ? 'x' : /lung|profond/.test(frase) ? 'lungo' : 'y');

// scala() = quanti millimetri veri vale una misura della scena (0 = non si sa); pixel(p) = quanto è grande un pixel lì
export function righello({ figura, scala, pixel, camera }) {
  const g = new THREE.Group(); figura.add(g);
  const asta = new THREE.CylinderGeometry(1, 1, 1, 8).rotateX(Math.PI / 2), pallina = new THREE.SphereGeometry(1, 14, 10);
  const lista = [], MAX = 6, a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3(), q = new THREE.Quaternion(), Z = new THREE.Vector3(0, 0, 1);
  const materia = (colore, opacity) => new THREE.MeshBasicMaterial({ color: colore, transparent: true, opacity, depthTest: false, depthWrite: false });
  function targhetta() {
    const t = document.createElement('canvas'); t.width = 420; t.height = 128;
    const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(t), transparent: true, depthTest: false, depthWrite: false })); s.renderOrder = 12;
    s.userData.scrivi = (testo, sotto, viva) => {
      const x = t.getContext('2d'); x.clearRect(0, 0, 420, 128); x.textAlign = 'center'; x.textBaseline = 'middle'; x.font = '700 50px system-ui, sans-serif';
      const largo = x.measureText(testo).width; x.font = '500 26px system-ui, sans-serif';
      const l = Math.min(Math.max(largo, sotto ? x.measureText(sotto).width : 0) + 44, 416), alto = sotto ? 118 : 78, y = (128 - alto) / 2;
      x.fillStyle = 'rgba(6,16,28,.82)'; x.beginPath(); x.roundRect(210 - l / 2, y, l, alto, 22); x.fill();
      x.strokeStyle = viva ? 'rgba(253,230,138,.9)' : 'rgba(125,211,252,.55)'; x.lineWidth = 3; x.stroke();
      x.font = '700 50px system-ui, sans-serif'; x.fillStyle = viva ? '#fde68a' : '#e0f2fe'; x.fillText(testo, 210, sotto ? y + 40 : 64);
      if (sotto) { x.font = '500 26px system-ui, sans-serif'; x.fillStyle = 'rgba(186,230,253,.85)'; x.fillText(sotto, 210, y + 88, 384); }
      s.material.map.needsUpdate = true;
    };
    return s;
  }
  function nuova(viva) {
    const m = { a: null, b: null, viva, lampo: viva ? 0 : 1, testo: '', filo: new THREE.Mesh(asta, materia('#fde68a', 0.95)), capi: [0, 1].map(() => new THREE.Mesh(pallina, materia('#fde68a', 1))), nome: targhetta() };
    for (const o of [m.filo, ...m.capi, m.nome]) { o.frustumCulled = false; if (o !== m.nome) o.renderOrder = 11; g.add(o); }
    lista.push(m); if (lista.filter((x) => !x.viva).length > MAX) via(lista.find((x) => !x.viva));
    return m;
  }
  function via(m) {
    const i = lista.indexOf(m); if (i < 0) return; lista.splice(i, 1);
    for (const o of [m.filo, ...m.capi, m.nome]) { g.remove(o); o.material.map?.dispose(); o.material.dispose(); }
  }
  const dove = (e, v) => { v.copy(e.p); if (e.o) { e.o.updateWorldMatrix(true, false); e.o.localToWorld(v); figura.worldToLocal(v); } return v; };
  const siVede = (e) => !e.o || (e.o.visible && !!e.o.parent);
  const distanza = (m) => dove(m.a, a).distanceTo(dove(m.b, b));
  function scritte(m) {
    const d = distanza(m), k = scala(); c.subVectors(b, a);
    if (!k) return [`${virgola(d / 1.6 * 100, 0)}%`, 'quanto è alto davvero?'];
    const lati = [['↔', Math.abs(c.x)], ['↕', Math.abs(c.y)], ['⤢', Math.abs(c.z)]].filter(([, x]) => x > d * 0.06);
    return [lungo(d * k), lati.length > 1 && !m.viva ? lati.map(([s, x]) => `${s} ${lungo(x * k)}`).join('  ') : ''];
  }
  return {
    lista, distanza: (m) => distanza(m) * scala(),
    get viva() { return lista.find((m) => m.viva) || null; },
    segna(primo, secondo) {  // la misura che si sta prendendo (segue il dito o le mani)
      const m = this.viva || nuova(true); m.a = primo; m.b = secondo; return m;
    },
    ferma() { const m = this.viva; if (!m) return null; if (!m.a || !m.b || distanza(m) < 0.004) { via(m); return null; } m.viva = false; m.lampo = 1; m.testo = ''; if (lista.filter((x) => !x.viva).length > MAX) via(lista.find((x) => !x.viva)); return m; },
    lascia() { const m = this.viva; if (m) via(m); },
    ultima() { const m = [...lista].reverse().find((x) => !x.viva); if (m) via(m); return !!m; },
    svuota() { for (const m of [...lista]) via(m); },
    passa(cambia) { for (const m of [...lista]) { m.a = cambia(m.a); m.b = cambia(m.b); if (!m.a || !m.b) via(m); } },  // da modello intero a pezzi, e ritorno
    anima(dt, via_ = false) {
      g.visible = lista.length > 0 && !via_; if (!g.visible) return;
      for (const m of [...lista]) {
        if (!m.a || !m.b || (m.a.o && !m.a.o.parent) || (m.b.o && !m.b.o.parent)) { via(m); continue; }  // il pezzo non c'è più
        const si = siVede(m.a) && siVede(m.b); for (const o of [m.filo, ...m.capi, m.nome]) o.visible = si; if (!si) continue;
        const l = distanza(m), px = pixel(figura.localToWorld(c.addVectors(a, b).multiplyScalar(0.5))) / Math.max(figura.getWorldScale(new THREE.Vector3()).x, 1e-6);
        m.lampo = Math.max(0, m.lampo - dt * 1.4); const grosso = px * (1.5 + m.lampo * 2.5);
        m.filo.position.addVectors(a, b).multiplyScalar(0.5); m.filo.scale.set(grosso, grosso, Math.max(l, 1e-5)); m.filo.quaternion.copy(q.setFromUnitVectors(Z, c.subVectors(b, a).normalize()));
        m.capi[0].position.copy(a); m.capi[1].position.copy(b); for (const o of m.capi) o.scale.setScalar(px * (4.5 + m.lampo * 4));
        const colore = m.viva ? '#fde68a' : '#7dd3fc'; for (const o of [m.filo, ...m.capi]) o.material.color.set(colore);
        const [testo, sotto] = scritte(m); if (testo + sotto + m.viva !== m.testo) { m.testo = testo + sotto + m.viva; m.nome.userData.scrivi(testo, sotto, m.viva); }
        m.nome.material.opacity = m.viva || !this.viva ? 1 : 0.3;  // mentre se ne prende una nuova, quelle di prima si fanno da parte
        // la targhetta un po' sopra il filo, sempre della stessa grandezza sullo schermo
        m.nome.position.copy(m.filo.position); c.set(0, 1, 0).applyQuaternion(camera.quaternion).applyQuaternion(figura.getWorldQuaternion(q).invert()); m.nome.position.addScaledVector(c, px * 34); m.nome.scale.set(px * 150, px * 150 * 128 / 420, 1);
      }
    },
  };
}
