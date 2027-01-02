// I 10 temi di Morgana: i colori della finestra, della sfera e dell'ologramma. Si scelgono in ⚙️ Impostazioni
// (o a voce: «metti il tema smeraldo»). Ogni tema dà i colori come terne R,G,B: il foglio di stile li usa con
// rgba(var(--rgb-…), trasparenza), il disegno della sfera e l'ologramma li leggono da qui.
const T = (nome, c) => ({ nome, ...c });
export const TEMI = {
  ametista: T('Ametista', { primario: [124, 58, 237], secondario: [168, 85, 247], chiaro: [216, 180, 254], rosa: [232, 121, 249],
    accento: [103, 232, 249], vetro: [46, 16, 101], scuro: [10, 2, 25], scuro2: [20, 4, 44], tenue: [196, 181, 253],
    profondo: [76, 29, 149], magenta: [192, 38, 211], fondi: ['#0b0214', '#1a0633', '#3b0d6b'], testo: '#f3e8ff' }),
  oceano: T('Oceano', { primario: [37, 99, 235], secondario: [59, 130, 246], chiaro: [191, 219, 254], rosa: [56, 189, 248],
    accento: [94, 234, 212], vetro: [15, 40, 95], scuro: [2, 8, 23], scuro2: [6, 18, 44], tenue: [147, 197, 253],
    profondo: [30, 58, 138], magenta: [14, 165, 233], fondi: ['#020617', '#0b1a3a', '#1e3a8a'], testo: '#e0f2fe' }),
  smeraldo: T('Smeraldo', { primario: [5, 150, 105], secondario: [16, 185, 129], chiaro: [167, 243, 208], rosa: [52, 211, 153],
    accento: [190, 242, 100], vetro: [6, 60, 45], scuro: [1, 14, 10], scuro2: [3, 28, 20], tenue: [110, 231, 183],
    profondo: [6, 95, 70], magenta: [20, 184, 166], fondi: ['#010d09', '#05261c', '#065f46'], testo: '#ecfdf5' }),
  cremisi: T('Cremisi', { primario: [220, 38, 38], secondario: [239, 68, 68], chiaro: [254, 202, 202], rosa: [251, 113, 133],
    accento: [251, 191, 36], vetro: [80, 10, 20], scuro: [18, 2, 5], scuro2: [36, 5, 10], tenue: [252, 165, 165],
    profondo: [127, 29, 29], magenta: [225, 29, 72], fondi: ['#120205', '#2a0509', '#7f1d1d'], testo: '#fff1f2' }),
  oro: T('Oro', { primario: [217, 119, 6], secondario: [245, 158, 11], chiaro: [253, 230, 138], rosa: [251, 191, 36],
    accento: [253, 224, 71], vetro: [70, 40, 5], scuro: [15, 9, 2], scuro2: [32, 20, 4], tenue: [252, 211, 77],
    profondo: [120, 53, 15], magenta: [234, 88, 12], fondi: ['#0f0902', '#2a1a05', '#78350f'], testo: '#fffbeb' }),
  ghiaccio: T('Ghiaccio', { primario: [14, 165, 233], secondario: [56, 189, 248], chiaro: [224, 242, 254], rosa: [186, 230, 253],
    accento: [255, 255, 255], vetro: [20, 50, 80], scuro: [3, 10, 20], scuro2: [8, 22, 40], tenue: [186, 230, 253],
    profondo: [12, 74, 110], magenta: [103, 232, 249], fondi: ['#030a14', '#0c2238', '#0c4a6e'], testo: '#f0f9ff' }),
  tramonto: T('Tramonto', { primario: [234, 88, 12], secondario: [249, 115, 22], chiaro: [254, 215, 170], rosa: [244, 114, 182],
    accento: [252, 211, 77], vetro: [80, 25, 40], scuro: [20, 4, 10], scuro2: [40, 10, 20], tenue: [253, 186, 116],
    profondo: [124, 45, 18], magenta: [219, 39, 119], fondi: ['#14040a', '#2f0a1c', '#7c2d12'], testo: '#fff7ed' }),
  notte: T('Notte', { primario: [100, 116, 139], secondario: [148, 163, 184], chiaro: [226, 232, 240], rosa: [203, 213, 225],
    accento: [125, 211, 252], vetro: [30, 41, 59], scuro: [3, 6, 12], scuro2: [10, 15, 25], tenue: [203, 213, 225],
    profondo: [51, 65, 85], magenta: [148, 163, 184], fondi: ['#030509', '#0f172a', '#334155'], testo: '#f8fafc' }),
  neon: T('Neon', { primario: [219, 39, 119], secondario: [236, 72, 153], chiaro: [251, 207, 232], rosa: [244, 114, 182],
    accento: [34, 211, 238], vetro: [40, 10, 50], scuro: [5, 2, 10], scuro2: [15, 5, 25], tenue: [249, 168, 212],
    profondo: [112, 26, 117], magenta: [6, 182, 212], fondi: ['#050208', '#1a0526', '#4a044e'], testo: '#fdf4ff' }),
  sakura: T('Sakura', { primario: [236, 72, 153], secondario: [244, 114, 182], chiaro: [252, 231, 243], rosa: [249, 168, 212],
    accento: [216, 180, 254], vetro: [70, 20, 50], scuro: [20, 5, 14], scuro2: [36, 10, 26], tenue: [251, 207, 232],
    profondo: [131, 24, 67], magenta: [219, 39, 119], fondi: ['#14050e', '#2b0a1d', '#831843'], testo: '#fdf2f8' }),
};

const hex = ([r, g, b]) => '#' + [r, g, b].map((x) => x.toString(16).padStart(2, '0')).join('');
const schiarisci = ([r, g, b], f) => [r, g, b].map((x) => Math.round(x + (255 - x) * f));

/** Applica un tema alla pagina (variabili CSS) e lo restituisce, con i colori pronti per la sfera e l'ologramma. */
export function applicaTema(nome) {
  const t = TEMI[nome] || TEMI.ametista;
  const s = document.documentElement.style;
  for (const k of ['primario', 'secondario', 'chiaro', 'rosa', 'accento', 'vetro', 'scuro', 'scuro2', 'tenue', 'profondo', 'magenta']) {
    s.setProperty(`--rgb-${k}`, t[k].join(', '));
  }
  s.setProperty('--fondo-1', t.fondi[0]); s.setProperty('--fondo-2', t.fondi[1]); s.setProperty('--fondo-3', t.fondi[2]);
  s.setProperty('--viola', hex(t.primario)); s.setProperty('--lilla', hex(t.secondario));
  s.setProperty('--lilla-chiaro', hex(t.chiaro)); s.setProperty('--rosa', hex(t.rosa));
  s.setProperty('--rosa-chiaro', hex(schiarisci(t.rosa, 0.45))); s.setProperty('--accento', hex(t.accento));
  s.setProperty('--magenta', hex(t.magenta)); s.setProperty('--testo', t.testo); s.setProperty('--testo-tenue', hex(t.tenue));
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', t.fondi[2]);
  return colori(t);
}

/** I colori «vivi» di un tema: per la sfera (terne) e per l'ologramma (esadecimali), stato per stato. */
export function colori(t) {
  const chiaroRosa = schiarisci(t.rosa, 0.55);
  return {
    nome: t.nome,
    nucleo: { ascolto: t.accento, attesa: t.chiaro, parla: chiaroRosa, pensa: t.secondario, riposo: t.rosa },
    alone: [t.magenta, t.primario, t.profondo], particelle: schiarisci(t.rosa, 0.6), stelle: hex(t.chiaro),
    onda: { normale: hex(schiarisci(t.rosa, 0.4)), ascolto: hex(schiarisci(t.accento, 0.4)), ombra: hex(t.rosa), ombraAscolto: hex(t.accento) },
    anelli: [t.chiaro, t.rosa, t.secondario],
    // l'ologramma: chiaro e luminoso (come nei video), dal colore d'accento ai piedi a quello del tema in alto
    avatar(stato) {
      if (stato === 'ascolto') return { a: hex(schiarisci(t.accento, 0.15)), b: hex(schiarisci(t.accento, 0.45)), c: hex(schiarisci(t.accento, 0.8)), lame: hex(schiarisci(t.accento, 0.3)) };
      if (stato === 'pensa') return { a: hex(schiarisci(t.secondario, 0.2)), b: hex(schiarisci(t.secondario, 0.5)), c: hex(schiarisci(t.chiaro, 0.5)), lame: hex(schiarisci(t.secondario, 0.35)) };
      if (stato === 'parla') return { a: hex(schiarisci(t.accento, 0.2)), b: hex(schiarisci(t.rosa, 0.45)), c: hex(schiarisci(t.rosa, 0.85)), lame: hex(schiarisci(t.rosa, 0.45)) };
      return { a: hex(schiarisci(t.accento, 0.1)), b: hex(schiarisci(t.secondario, 0.4)), c: hex(schiarisci(t.chiaro, 0.6)), lame: hex(schiarisci(t.rosa, 0.3)) };
    },
  };
}
