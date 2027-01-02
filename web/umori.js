// Che faccia fa Morgana: dalle parole di chi le parla (e dalla sua risposta) capisce se è contenta, offesa, assonnata…
// Le regole sono in viva/umori.json, le stesse di morgana/umori.py.
const MASSIMO_PAROLE = 16;
// queste si vedono appena l'utente lo dice, senza aspettare la risposta
const SUBITO = new Set(['arrabbiata', 'offesa', 'furiosa', 'affetto', 'bacio', 'innamorata', 'imbarazzata', 'timida', 'spaventata', 'risata', 'orgogliosa', 'gattina', 'commossa']);
let regole = null;
const prepara = (righe) => righe.map(([n, e, s]) => [n, new RegExp(`(?:^| )(?:${e})(?= |$)`), s]);
export async function caricaUmori() {
  if (regole) return regole;
  try { const d = await (await fetch('/static/viva/umori.json')).json(); regole = { tu: prepara(d.tu), lei: prepara(d.lei), domanda: d.domanda }; }
  catch (e) { console.warn('umori', e); }
  return regole;
}
export const piano = (t) => String(t || '').normalize('NFKD').replace(/\p{M}+/gu, '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
/** { nome, secondi } oppure null se non c'è niente da mostrare. */
export function umore(tu, lei = '') {
  if (!regole) return null;
  const detto = piano(tu), risposta = piano(String(lei || '').slice(0, 170));
  if (detto && detto.split(' ').length <= MASSIMO_PAROLE) for (const [nome, e, secondi] of regole.tu) if (e.test(detto)) return { nome, secondi };
  for (const [nome, e, secondi] of regole.lei) if (e.test(risposta)) return { nome, secondi };
  if (regole.domanda && String(lei || '').trimEnd().endsWith('?')) return { nome: regole.domanda[0], secondi: regole.domanda[1] };
  return null;
}
/** La faccia da fare già mentre parla l'utente, oppure null. */
export const umoreSubito = (tu) => { const u = umore(tu); return u && SUBITO.has(u.nome) ? u : null; };
