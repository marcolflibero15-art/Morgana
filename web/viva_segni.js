// I segni dei fumetti accanto alla testa di Morgana (rabbia, zzz, cuori, note, spirale…): disegnati qui, una volta sola,
// su un foglio a quadretti che avatar_vivo.js usa come figurine.
const LATO = 128, COLONNE = 4, RIGHE = 7;
const CELLE = { rabbia: 0, z: 1, zz: 2, cuore: 3, cuorino: 4, spirale: 5, nota: 6, note: 7, goccia: 8, esclama: 9, domanda: 10, scintilla: 11, puntino: 12, lampadina: 13, stella: 14, raggi: 15,
                fiamma: 16, nuvola: 17, fiocco: 18, sole: 19, spezzato: 20, petalo: 21, fulmine: 22, sbuffo: 23, coriandolo: 24, striscia: 25, ricciolo: 26 };

// posti: x, y (pixel del disegno), grandezza, inclinazione
export const SEGNI = {
  colonne: COLONNE, righe: RIGHE,
  rabbia: { celle: [CELLE.rabbia], posti: [[822, 95, 130, 0.1]], pulsa: 9 },
  zzz: { celle: [CELLE.z, CELLE.zz], sale: true, ogni: 0.85, dura: 2.8 },
  cuori: { celle: [CELLE.cuore, CELLE.cuorino], sale: true, ogni: 0.42, dura: 2.1 },
  note: { celle: [CELLE.nota, CELLE.note], sale: true, ogni: 0.62, dura: 2.4 },
  spirale: { celle: [CELLE.spirale], posti: [[840, 90, 134, 0]], gira: 2.6 },
  goccia: { celle: [CELLE.goccia], posti: [[806, 150, 102, 0.12]], pulsa: 2 },
  esclama: { celle: [CELLE.esclama], posti: [[838, 84, 144, 0.16]], pulsa: 7 },
  domanda: { celle: [CELLE.domanda], posti: [[840, 88, 138, 0.14]], pulsa: 3 },
  lampadina: { celle: [CELLE.raggi, CELLE.lampadina], posti: [[840, 80, 184, 0], [840, 84, 118, 0.08]], pulsa: 4 },
  scintille: { celle: [CELLE.scintilla, CELLE.stella, CELLE.scintilla], posti: [[846, 90, 94, 0], [912, 178, 62, 0.2], [416, 100, 66, 0]], pulsa: 6 },
  fiamma: { celle: [CELLE.fiamma, CELLE.fiamma], posti: [[838, 84, 138, 0.08], [414, 104, 92, -0.1]], pulsa: 11 },
  nuvola: { celle: [CELLE.nuvola], posti: [[846, 92, 138, 0]], pulsa: 2 },
  sole: { celle: [CELLE.sole], posti: [[856, 76, 150, 0]], gira: 0.5, pulsa: 2 },
  spezzato: { celle: [CELLE.spezzato], posti: [[842, 96, 128, 0.08]], pulsa: 2 },
  fulmine: { celle: [CELLE.fulmine], posti: [[838, 86, 148, 0.08]], pulsa: 17 },
  // che scendono attorno a lei, che soffia, che le girano attorno alla testa
  neve: { celle: [CELLE.fiocco], scende: 190, lato: 62, ogni: 0.24, dura: 3.4 },
  petali: { celle: [CELLE.petalo], scende: 120, lato: 52, ogni: 0.42, dura: 4.2 },
  coriandoli: { celle: [CELLE.coriandolo, CELLE.striscia, CELLE.ricciolo, CELLE.stella], scende: 250, lato: 50, ogni: 0.11, dura: 3 },
  sbuffo: { celle: [CELLE.sbuffo], soffia: true, ogni: 1.5, dura: 1.2 },
  stelline: { celle: [CELLE.stella, CELLE.scintilla], orbita: 4 },
  puntini: { celle: [CELLE.puntino, CELLE.puntino, CELLE.puntino], posti: [[812, 108, 50, 0], [864, 95, 56, 0], [920, 82, 63, 0]] },
};

function cuore(c, x, y, r) {
  c.beginPath(); c.moveTo(x, y + r * 0.95);
  c.bezierCurveTo(x - r * 1.45, y - r * 0.1, x - r * 0.75, y - r * 1.15, x, y - r * 0.38);
  c.bezierCurveTo(x + r * 0.75, y - r * 1.15, x + r * 1.45, y - r * 0.1, x, y + r * 0.95); c.closePath();
}
function stella(c, punte, fuori, dentro, giro = -Math.PI / 2) {
  c.beginPath(); for (let i = 0; i < punte * 2; i++) { const a = giro + i * Math.PI / punte, r = i % 2 ? dentro : fuori; c.lineTo(Math.cos(a) * r, Math.sin(a) * r); } c.closePath();
}

const DISEGNI = {
  // la vena della rabbia: quattro angoli curvi che si guardano
  rabbia(c, bordo) { for (let i = 0; i < 4; i++) { c.save(); c.rotate(i * Math.PI / 2); c.beginPath(); c.moveTo(9, 42); c.quadraticCurveTo(12, 12, 42, 9); bordo(15, '#ff3b57'); c.restore(); } },
  z(c, bordo) { c.beginPath(); c.moveTo(-26, -26); c.lineTo(26, -26); c.lineTo(-26, 26); c.lineTo(26, 26); bordo(13, '#a5b4fc'); },
  zz(c, bordo) { c.beginPath(); c.moveTo(-18, -18); c.lineTo(18, -18); c.lineTo(-18, 18); c.lineTo(18, 18); bordo(10, '#c7d2fe'); },
  cuore(c, bordo, pieno) { cuore(c, 0, 0, 36); pieno('#ff5c93', '#ff9ac0'); },
  cuorino(c, bordo, pieno) { cuore(c, 0, 0, 25); pieno('#f472b6', '#fbcfe8'); },
  spirale(c, bordo) { c.beginPath(); for (let a = 0; a < Math.PI * 5.2; a += 0.12) c.lineTo(Math.cos(a) * a * 2.55, Math.sin(a) * a * 2.55); bordo(8.5, '#c084fc'); },
  nota(c, bordo, pieno) { c.beginPath(); c.moveTo(12, 26); c.lineTo(12, -38); c.quadraticCurveTo(20, -20, 36, -16); bordo(8, '#67e8f9'); c.beginPath(); c.ellipse(-2, 28, 16, 12, -0.35, 0, 7); pieno('#67e8f9', '#cffafe'); },
  note(c, bordo, pieno) {
    c.beginPath(); c.moveTo(-16, 26); c.lineTo(-16, -28); c.lineTo(32, -38); c.lineTo(32, 16); bordo(8, '#f0abfc');
    c.beginPath(); c.ellipse(-27, 28, 14, 11, -0.35, 0, 7); pieno('#f0abfc', '#fae8ff'); c.beginPath(); c.ellipse(21, 18, 14, 11, -0.35, 0, 7); pieno('#f0abfc', '#fae8ff');
  },
  goccia(c, bordo, pieno) { c.beginPath(); c.moveTo(0, -44); c.bezierCurveTo(8, -16, 29, 0, 29, 18); c.arc(0, 18, 29, 0, Math.PI); c.bezierCurveTo(-29, 0, -8, -16, 0, -44); pieno('#7dd3fc', '#e0f2fe'); },
  esclama(c, bordo, pieno) { c.beginPath(); c.moveTo(-14, -46); c.lineTo(14, -46); c.lineTo(7, 14); c.lineTo(-7, 14); c.closePath(); pieno('#fbbf24', '#fef3c7'); c.beginPath(); c.arc(0, 34, 11, 0, 7); pieno('#fbbf24', '#fef3c7'); },
  domanda(c, bordo, pieno) { c.beginPath(); c.arc(0, -20, 22, Math.PI * 0.95, Math.PI * 2.32); c.quadraticCurveTo(0, 4, 0, 16); bordo(13, '#a78bfa'); c.beginPath(); c.arc(0, 38, 9.5, 0, 7); pieno('#a78bfa', '#ede9fe'); },
  scintilla(c, bordo, pieno) { stella(c, 4, 50, 11); pieno('#fde047', '#ffffff'); },
  puntino(c, bordo, pieno) { c.beginPath(); c.arc(0, 0, 34, 0, 7); pieno('#e9d5ff', '#ffffff'); },
  lampadina(c, bordo, pieno) { c.beginPath(); c.arc(0, -10, 32, Math.PI * 0.8, Math.PI * 2.2); c.lineTo(13, 26); c.lineTo(-13, 26); c.closePath(); pieno('#fde047', '#fffbeb'); c.beginPath(); c.moveTo(-10, 37); c.lineTo(10, 37); bordo(8, '#94a3b8'); },
  stella(c, bordo, pieno) { stella(c, 5, 44, 20); pieno('#fbbf24', '#fef9c3'); },
  fiamma(c, bordo, pieno) {
    c.beginPath(); c.moveTo(2, -50); c.bezierCurveTo(8, -28, 36, -14, 33, 14); c.bezierCurveTo(31, 38, 14, 48, 0, 48); c.bezierCurveTo(-18, 48, -34, 35, -33, 12); c.bezierCurveTo(-32, -4, -22, -10, -19, -24); c.bezierCurveTo(-10, -18, -8, -10, -8, -4); c.bezierCurveTo(2, -16, 6, -32, 2, -50); c.closePath(); pieno('#ff5a1f', '#ff9a3d');
    c.beginPath(); c.moveTo(3, -8); c.bezierCurveTo(8, 6, 19, 12, 17, 26); c.bezierCurveTo(15, 38, 8, 42, 0, 42); c.bezierCurveTo(-10, 42, -17, 35, -16, 24); c.bezierCurveTo(-15, 12, -2, 8, 3, -8); c.closePath(); c.fillStyle = '#ffe066'; c.fill();
  },
  nuvola(c, bordo) { c.beginPath(); for (let i = 0; i <= 150; i++) { const a = i / 150 * Math.PI * 9.2, r = 30 + 7 * Math.sin(a * 0.37) + 5 * Math.sin(a * 2.3); c.lineTo(Math.cos(a) * r * 1.25 + 3 * Math.sin(a * 0.9), Math.sin(a) * r * 0.78 + 4 * Math.cos(a * 0.6)); } bordo(4.5, '#8b7fb0'); },
  fiocco(c, bordo) { c.beginPath(); for (let i = 0; i < 6; i++) { const a = i * Math.PI / 3, x = Math.cos(a), y = Math.sin(a), p = (r, d) => [Math.cos(a + d) * r, Math.sin(a + d) * r]; c.moveTo(0, 0); c.lineTo(x * 44, y * 44); c.moveTo(...p(40, 0.32)); c.lineTo(x * 27, y * 27); c.lineTo(...p(40, -0.32)); } bordo(6, '#7cc4ff'); },
  sole(c, bordo, pieno) { c.beginPath(); for (let i = 0; i < 10; i++) { const a = i * Math.PI / 5; c.moveTo(Math.cos(a) * 36, Math.sin(a) * 36); c.lineTo(Math.cos(a) * 50, Math.sin(a) * 50); } bordo(7, '#ffb020'); c.beginPath(); c.arc(0, 0, 26, 0, 7); pieno('#ffb020', '#fff3b0'); },
  spezzato(c, bordo, pieno) { cuore(c, 0, 0, 36); pieno('#8f5fd6', '#c7a8f2'); c.beginPath(); c.moveTo(3, -19); c.lineTo(-9, -4); c.lineTo(8, 8); c.lineTo(-3, 33); c.strokeStyle = '#fff'; c.lineWidth = 7; c.stroke(); c.strokeStyle = '#3b1d6e'; c.lineWidth = 2.4; c.stroke(); },
  petalo(c, bordo, pieno) { c.beginPath(); c.moveTo(0, 40); c.bezierCurveTo(-34, 14, -26, -30, -7, -36); c.lineTo(0, -25); c.lineTo(8, -37); c.bezierCurveTo(27, -28, 33, 14, 0, 40); c.closePath(); pieno('#f59ac4', '#ffe3ef'); },
  fulmine(c, bordo, pieno) { c.beginPath(); c.moveTo(12, -50); c.lineTo(-26, 6); c.lineTo(-4, 6); c.lineTo(-14, 50); c.lineTo(28, -12); c.lineTo(6, -12); c.lineTo(22, -50); c.closePath(); pieno('#ffd22e', '#fffbe0'); },
  sbuffo(c, bordo, pieno) { c.beginPath(); c.arc(-20, 6, 16, Math.PI * 0.55, Math.PI * 1.6); c.arc(0, -10, 19, Math.PI * 1.1, Math.PI * 1.95); c.arc(22, 4, 17, Math.PI * 1.45, Math.PI * 0.5); c.closePath(); pieno('#dfe6fb', '#ffffff'); },
  coriandolo(c, bordo, pieno) { c.beginPath(); c.rect(-18, -26, 36, 52); pieno('#38e0c8', '#b9fff3'); },
  striscia(c, bordo, pieno) { c.beginPath(); c.rect(-12, -34, 24, 68); pieno('#ff5c93', '#ffc1d8'); },
  ricciolo(c, bordo) { c.beginPath(); for (let i = 0; i <= 40; i++) c.lineTo(Math.sin(i * 0.5) * 15, -40 + i * 2); bordo(9, '#a78bfa'); },
  raggi(c) { c.strokeStyle = 'rgba(253,224,71,.85)'; c.lineWidth = 6; c.lineCap = 'round'; for (let i = 0; i < 8; i++) { const a = i * Math.PI / 4 + 0.2; c.beginPath(); c.moveTo(Math.cos(a) * 44, Math.sin(a) * 44 - 4); c.lineTo(Math.cos(a) * 57, Math.sin(a) * 57 - 4); c.stroke(); } },
};

/** Un foglio trasparente su cui disegnare: nella pagina, o in un lavoro in sottofondo che la pagina non ce l'ha. */
export function foglioVuoto(largo, alto) {
  if (typeof document === 'undefined') return new OffscreenCanvas(largo, alto);
  const t = document.createElement('canvas'); t.width = largo; t.height = alto; return t;
}

/** Il foglio con tutti i segni: contorno chiaro, come gli adesivi. */
export function segniniDaFumetto() {
  const tela = foglioVuoto(LATO * COLONNE, LATO * RIGHE);
  const c = tela.getContext('2d'); c.lineJoin = c.lineCap = 'round';
  for (const [nome, i] of Object.entries(CELLE)) {
    c.save(); c.translate((i % COLONNE + 0.5) * LATO, (Math.floor(i / COLONNE) + 0.5) * LATO);
    const bordo = (spesso, colore) => { c.strokeStyle = 'rgba(255,255,255,.96)'; c.lineWidth = spesso + 8; c.stroke(); c.strokeStyle = colore; c.lineWidth = spesso; c.stroke(); };
    const pieno = (colore, chiaro) => {
      c.strokeStyle = 'rgba(255,255,255,.96)'; c.lineWidth = 9; c.stroke();
      const g = c.createRadialGradient(-10, -14, 2, 0, 0, 52); g.addColorStop(0, chiaro); g.addColorStop(0.45, colore); g.addColorStop(1, colore); c.fillStyle = g; c.fill();
    };
    DISEGNI[nome](c, bordo, pieno); c.restore();
  }
  return tela;
}
