// La figura piccola dal vivo, dalla parte della finestra: avvia il lavoro che la disegna (hud_viva_lavoro.js), gli dice dove
// sta il programma che la mostra, i colori del tema e, mentre parla, quanto suona la voce: così la bocca è quella giusta.
export function figuraPiccola({ get, analisi, colori, registra }) {
  let lavoro = null, chiave = '', orologio = 0, attesa = 0;
  const manda = (d) => lavoro?.postMessage(d);
  function ascolta(si) {   // solo mentre è a vista
    clearInterval(orologio); orologio = 0;
    if (si) { manda({ colori: colori() }); orologio = setInterval(() => { const a = analisi(); if (a) manda({ voce: a }); }, 30); }
  }
  async function cerca() {
    clearTimeout(attesa);
    let d = {};
    try { d = await get('/api/hud_viva'); } catch { /* riprova più tardi */ }
    if (!d.porta) { attesa = setTimeout(cerca, 30000); return; }
    if (!lavoro) {
      lavoro = new Worker('/static/hud_viva_lavoro.js', { type: 'module' });
      lavoro.onmessage = ({ data }) => { if (data.accesa !== undefined) ascolta(data.accesa); if (data.persa) attesa = setTimeout(cerca, 60000); };
      lavoro.onerror = (e) => { registra(`figura piccola dal vivo: ${e.message || 'non parte'}`); lavoro.terminate(); lavoro = null; ascolta(false); };
    }
    chiave = d.chiave; manda({ dove: { porta: d.porta, chiave }, colori: colori() });
  }
  return { cerca, colori: () => manda({ colori: colori() }) };
}
