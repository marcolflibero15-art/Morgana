// La Plancia: la schermata di Morgana che può fare da Home del telefono. Niente griglia di app: l'ora, la prossima
// sveglia, una barra per cercare le app (o chiedere a Morgana), quattro schede (compiti, abitudini, piano della giornata,
// soldi), il tempo passato sullo schermo e l'anello al centro per parlarle. Si comanda anche a voce: «ho bevuto due
// caffè», «ho speso 12 euro di benzina», «aggiungi compra il latte domani», «palestra alle 9, poi lezione», «ho finito
// di montare il video». I dati restano sul telefono (nell'app Android in un posto solo, che vedono anche la versione
// piccola e il guardiano; nel browser nella pagina). Senza internet funziona lo stesso, con i tasti.
(() => {
  'use strict';
  const PICCOLA = document.body.dataset.modo === 'piccola';
  const q = (s, r = document) => r.querySelector(s);
  const esc = (t) => String(t ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const app = () => (window.MorganaApp && window.__morganaChiave && window.MorganaApp.planciaDati ? window.MorganaApp : null);
  const K = () => window.__morganaChiave;
  const globale = (f, d) => { try { return f(); } catch { return d; } };  // le cose di telefono.js (se ci sono)

  // --- Date, ore, numeri ----------------------------------------------------------------------------------------------
  const due = (n) => String(n).padStart(2, '0');
  const giorno = (d = new Date()) => `${d.getFullYear()}-${due(d.getMonth() + 1)}-${due(d.getDate())}`;
  const traGiorni = (n, d = new Date()) => giorno(new Date(d.getFullYear(), d.getMonth(), d.getDate() + n));
  const daGiorno = (s) => { const [a, m, g] = String(s).split('-').map(Number); return new Date(a, (m || 1) - 1, g || 1); };
  const minuti = (hhmm) => { const m = String(hhmm || '').match(/^(\d{1,2})(?::(\d{2}))?$/); return m ? Math.min(1440, +m[1] * 60 + (+m[2] || 0)) : -1; };
  const ora = (min) => `${due(Math.floor(min / 60))}:${due(Math.round(min % 60))}`;
  const adessoMin = () => { const d = new Date(); return d.getHours() * 60 + d.getMinutes(); };
  const num = (n, cifre = 1) => Number(n || 0).toLocaleString('it-IT', { maximumFractionDigits: cifre });
  const nuovoId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
  const normale = (t) => String(t || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9 ]+/g, ' ').replace(/\s+/g, ' ').trim();
  const GIORNI = ['domenica', 'lunedì', 'martedì', 'mercoledì', 'giovedì', 'venerdì', 'sabato'];
  const MESI = ['gennaio', 'febbraio', 'marzo', 'aprile', 'maggio', 'giugno', 'luglio', 'agosto', 'settembre', 'ottobre', 'novembre', 'dicembre'];
  const giornoAParole = (g) => {
    if (!g) return 'senza data';
    if (g === giorno()) return 'oggi';
    if (g === traGiorni(1)) return 'domani';
    if (g === traGiorni(-1)) return 'ieri';
    const d = daGiorno(g);
    return `${GIORNI[d.getDay()]} ${d.getDate()} ${MESI[d.getMonth()]}`;
  };
  const NUMERI = { un: 1, uno: 1, una: 1, mezzo: 0.5, mezza: 0.5, due: 2, tre: 3, quattro: 4, cinque: 5, sei: 6, sette: 7, otto: 8, nove: 9,
    dieci: 10, undici: 11, dodici: 12, tredici: 13, quattordici: 14, quindici: 15, sedici: 16, diciassette: 17, diciotto: 18,
    diciannove: 19, venti: 20, trenta: 30, quaranta: 40, cinquanta: 50, sessanta: 60, settanta: 70, ottanta: 80, novanta: 90, cento: 100,
    duecento: 200, trecento: 300, cinquecento: 500, mille: 1000 };
  const numeroDa = (s) => {  // «2», «2,5», «due», «un paio» → numero (o NaN)
    const t = String(s || '').trim().toLowerCase();
    if (/^\d+(?:[.,]\d+)?$/.test(t)) return parseFloat(t.replace(',', '.'));
    if (t === 'un paio' || t === 'paio') return 2;
    return NUMERI[t] ?? NaN;
  };
  const PAROLA_NUM = '(\\d+(?:[.,]\\d+)?|un paio|' + Object.keys(NUMERI).sort((a, b) => b.length - a.length).join('|') + ')';

  // «domani», «lunedì», «il 15», «tra 3 giorni», «la prossima settimana» → { giorno, resto } (giorno '' se non c'è)
  function trovaGiorno(testo) {
    let t = ` ${testo} `, g = '';
    const togli = (re, f) => { const m = t.match(re); if (m && !g) { g = f(m); t = t.replace(re, ' '); } };
    togli(/\s(?:per\s+)?(?:oggi|stasera|stamattina|stanotte|oggi pomeriggio)\s/i, () => giorno());
    togli(/\s(?:per\s+)?dopodomani\s/i, () => traGiorni(2));
    togli(/\s(?:per\s+)?domani(?:\s+(?:mattina|pomeriggio|sera))?\s/i, () => traGiorni(1));
    togli(/\s(?:tra|fra)\s+(\d+|due|tre|quattro|cinque|sei|sette|dieci)\s+giorni\s/i, (m) => traGiorni(numeroDa(m[1]) || 1));
    togli(/\s(?:entro\s+|per\s+)?(?:la\s+)?(?:settimana\s+prossima|prossima\s+settimana)\s/i, () => traGiorni(7));
    togli(/\s(?:entro\s+|per\s+)?questa\s+settimana\s/i, () => '');
    togli(/\s(?:entro\s+|per\s+)?(?:il\s+|di\s+)?(luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|sabato|domenica)(?:\s+prossim[oa])?\s/i, (m) => {
      const cercato = GIORNI.findIndex((x) => normale(x) === normale(m[1])), oggi = new Date().getDay();
      return traGiorni(((cercato - oggi + 7) % 7) || 7);
    });
    togli(/\s(?:entro\s+|per\s+)?il\s+(\d{1,2})(?:\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre))?\s/i, (m) => {
      const oggi = new Date(), mese = m[2] ? MESI.indexOf(m[2].toLowerCase()) : oggi.getMonth();
      let d = new Date(oggi.getFullYear(), mese, +m[1]);
      if (d < new Date(oggi.getFullYear(), oggi.getMonth(), oggi.getDate())) d = m[2] ? new Date(oggi.getFullYear() + 1, mese, +m[1]) : new Date(oggi.getFullYear(), mese + 1, +m[1]);
      return giorno(d);
    });
    return { giorno: g, resto: t.replace(/\s+/g, ' ').trim() };
  }

  // --- I dati ---------------------------------------------------------------------------------------------------------
  const MATTINA = ['Rifare il letto', 'Colazione', 'Lavarsi e vestirsi', '10 minuti di lettura'];
  const vuoti = () => ({ v: 1, nome: '', compiti: [], abitudini: [], piano: {}, soldi: [], valuta: '€', scheda: 'compiti', sempre: false,
    regola: { attiva: false, da: '04:00', fino: '11:00', compiti: [...MATTINA], fatti: { giorno: '', quali: [] }, permesse: [] },
    guardiano: { attivo: false, minuti: 10, app: [] } });
  let D = vuoti();
  function completa(d) {
    const v = vuoti(), x = d && typeof d === 'object' ? d : {};
    const r = { ...v, ...x, regola: { ...v.regola, ...(x.regola || {}) }, guardiano: { ...v.guardiano, ...(x.guardiano || {}) } };
    for (const k of ['compiti', 'abitudini', 'soldi']) if (!Array.isArray(r[k])) r[k] = [];
    if (!r.piano || typeof r.piano !== 'object') r.piano = {};
    if (!r.regola.fatti || typeof r.regola.fatti !== 'object') r.regola.fatti = { giorno: '', quali: [] };
    for (const a of r.abitudini) if (!a.valori || typeof a.valori !== 'object') a.valori = {};
    return r;
  }
  function carica() {
    let locale = null, nativi = null;
    try { locale = JSON.parse(localStorage.getItem('morgana_plancia') || 'null'); } catch { /* rovinati */ }
    const a = app();
    if (a) { try { const s = a.planciaDati(K()); nativi = s ? JSON.parse(s) : null; } catch { /* app vecchia */ } }
    D = completa(nativi || locale);
    if (a && !nativi && locale) salva();  // la prima volta nell'app: quello fatto nella pagina passa all'app
  }
  function salva() {
    D.nome = globale(() => memoria.utente?.nome, '') || D.nome || '';
    const s = JSON.stringify(D);
    try { localStorage.setItem('morgana_plancia', s); } catch { /* spazio pieno */ }
    const a = app();
    if (a) { try { a.planciaSalva(K(), s); } catch { /* app vecchia */ } }
  }
  // ogni modifica rilegge prima i dati: l'app intera e la versione piccola possono averli cambiati
  function cambia(f) { carica(); const r = f(D); pulisci(); salva(); if (aperta()) disegna(); return r; }
  function pulisci() {
    const vecchio = Date.now() - 30 * 86400000, prima = traGiorni(-14), primaAb = traGiorni(-120);
    D.compiti = D.compiti.filter((c) => !c.fatto || (c.fattoIl || 0) > vecchio).slice(-400);
    for (const g of Object.keys(D.piano)) if (g < prima) delete D.piano[g];
    for (const a of D.abitudini) for (const g of Object.keys(a.valori)) if (g < primaAb) delete a.valori[g];
    D.soldi = D.soldi.slice(-6000);
  }

  // --- Compiti ----------------------------------------------------------------------------------------------------------
  const fattoOggi = (c) => c.fatto && c.fattoIl && giorno(new Date(c.fattoIl)) === giorno();
  function compitiDi(vista) {
    const oggi = giorno(), domani = traGiorni(1);
    const l = D.compiti.filter((c) => {
      if (vista === 'oggi') return c.giorno && c.giorno <= oggi && (!c.fatto || fattoOggi(c));
      if (vista === 'domani') return c.giorno === domani && (!c.fatto || fattoOggi(c));
      return (!c.giorno || c.giorno > domani) && !c.fatto;
    });
    return l.sort((a, b) => (a.fatto - b.fatto) || String(a.giorno || '9').localeCompare(String(b.giorno || '9')) || (a.creato - b.creato));
  }
  const contaOggi = () => { const l = compitiDi('oggi'); return [l.filter((c) => c.fatto).length, l.length]; };
  function aggiungiCompito(testo, g = giorno()) {
    const t = String(testo || '').replace(/^[\s:,.-]+|[\s.!]+$/g, '').replace(/^(?:di|a|che)\s+/i, '');
    if (t.length < 2) return null;
    carica();
    const gia = D.compiti.find((x) => !x.fatto && x.giorno === g && normale(x.testo) === normale(t));
    if (gia) return gia;  // c'è già: niente doppioni
    const c = { id: nuovoId(), testo: t[0].toUpperCase() + t.slice(1, 160), giorno: g, fatto: false, creato: Date.now() };
    cambia((d) => d.compiti.push(c));
    return c;
  }
  function spunta(id, si = null) {
    return cambia((d) => {
      const c = d.compiti.find((x) => x.id === id);
      if (!c) return null;
      c.fatto = si ?? !c.fatto; c.fattoIl = c.fatto ? Date.now() : 0;
      return c;
    });
  }
  // «ho finito di montare il video» → il compito aperto con più parole in comune (se è uno solo)
  const VUOTE = new Set('il lo la i gli le un uno una di a da in con su per tra fra e o che del della dei delle al alla ai alle mio mia miei mie ho finito fatto completato'.split(' '));
  const parole = (t) => normale(t).split(' ').filter((p) => p.length > 2 && !VUOTE.has(p));
  function trovaCompito(testo) {
    const cercate = parole(testo);
    if (!cercate.length) return null;
    const aperti = D.compiti.filter((c) => !c.fatto && (!c.giorno || c.giorno <= traGiorni(7)));
    const voti = aperti.map((c) => {
      const sue = parole(c.testo);
      return [c, cercate.filter((p) => sue.some((s) => s.startsWith(p.slice(0, 5)) || p.startsWith(s.slice(0, 5)))).length / Math.max(1, Math.min(cercate.length, sue.length))];
    }).filter(([, v]) => v >= 0.5).sort((a, b) => b[1] - a[1]);
    if (!voti.length || (voti[1] && voti[1][1] === voti[0][1])) return null;
    return voti[0][0];
  }

  // --- Abitudini --------------------------------------------------------------------------------------------------------
  // tipo: riduci (al massimo «obiettivo», che scende di «passo» ogni settimana), aumenta (almeno), sino (fatto o no),
  // conta (solo contare)
  const NOTE = [
    { re: /caff[eè]|espress|cappuccin/i, nome: 'Caffè', unita: 'tazze', tipo: 'riduci', obiettivo: 3, passo: 0.5, minimo: 1 },
    { re: /sigarett|\bfumat/i, nome: 'Sigarette', unita: 'sigarette', tipo: 'riduci', obiettivo: 10, passo: 1, minimo: 0 },
    { re: /acqua|bicchier/i, nome: 'Acqua', unita: 'bicchieri', tipo: 'aumenta', obiettivo: 8 },
    { re: /birr|vino|alcol|cocktail|spritz|amaro|superalcolic/i, nome: 'Alcol', unita: 'bicchieri', tipo: 'riduci', obiettivo: 2, passo: 0.5, minimo: 0 },
    { re: /dolc|merendin|snack|caramell|cioccolat|biscott/i, nome: 'Dolci', unita: 'volte', tipo: 'riduci', obiettivo: 2, passo: 0.5, minimo: 0 },
    { re: /coca|bibit|energy|red ?bull|monster|lattin/i, nome: 'Bibite', unita: 'lattine', tipo: 'riduci', obiettivo: 1, passo: 0.5, minimo: 0 },
    { re: /pagin/i, nome: 'Lettura', unita: 'pagine', tipo: 'aumenta', obiettivo: 20 },
    { re: /\bpass[io]\b/i, nome: 'Passi', unita: 'passi', tipo: 'aumenta', obiettivo: 8000 },
    { re: /\bkm\b|chilometr/i, nome: 'Corsa', unita: 'km', tipo: 'aumenta', obiettivo: 3 },
    { re: /palestra|allenament|pesi\b|workout/i, nome: 'Palestra', unita: '', tipo: 'sino' },
    { re: /yoga/i, nome: 'Yoga', unita: '', tipo: 'sino' },
    { re: /medita/i, nome: 'Meditazione', unita: '', tipo: 'sino' },
    { re: /stretching/i, nome: 'Stretching', unita: '', tipo: 'sino' },
  ];
  function obiettivoDi(a, g = giorno()) {
    if (a.tipo !== 'riduci' || !a.passo) return a.obiettivo;
    const settimane = Math.max(0, Math.floor((daGiorno(g) - daGiorno(a.inizio || g)) / (7 * 86400000)));
    return Math.max(a.minimo ?? 0, +(a.obiettivo - a.passo * settimane).toFixed(2));
  }
  function riuscita(a, g) {
    const v = a.valori[g] || 0;
    if (a.tipo === 'sino') return v > 0;
    if (a.tipo === 'aumenta') return v >= (a.obiettivo || 1);
    if (a.tipo === 'riduci') return v <= obiettivoDi(a, g);
    return true;
  }
  function trovaAbitudine(testo, crea = true) {
    const n = normale(testo);
    const mia = D.abitudini.find((a) => n.includes(normale(a.nome)) || (a.unita && n.split(' ').includes(normale(a.unita))));
    if (mia) return mia;
    const nota = NOTE.find((x) => x.re.test(testo));
    if (!nota) return null;
    const gia = D.abitudini.find((a) => a.nome === nota.nome);
    if (gia || !crea) return gia || null;
    const nuova = { id: nuovoId(), nome: nota.nome, unita: nota.unita, tipo: nota.tipo, obiettivo: nota.obiettivo ?? 0, passo: nota.passo || 0,
      minimo: nota.minimo ?? 0, inizio: giorno(), valori: {} };
    D.abitudini.push(nuova);
    return nuova;
  }
  function segnaAbitudine(id, quanto, g = giorno()) {
    return cambia((d) => {
      const a = d.abitudini.find((x) => x.id === id);
      if (!a) return null;
      a.valori[g] = a.tipo === 'sino' ? (quanto > 0 ? 1 : 0) : Math.max(0, +((a.valori[g] || 0) + quanto).toFixed(2));
      return a;
    });
  }
  const valoreAParole = (a, g = giorno()) => {
    const v = a.valori[g] || 0;
    if (a.tipo === 'sino') return v ? 'fatto' : 'non ancora';
    const ob = obiettivoDi(a, g);
    return `${num(v)}${a.tipo !== 'conta' && ob ? ` su ${num(ob)}` : ''}${a.unita ? ' ' + a.unita : ''}`;
  };

  // --- Piano della giornata -----------------------------------------------------------------------------------------------
  const pianoDi = (g = giorno()) => (D.piano[g] || []).slice().sort((a, b) => minuti(a.da) - minuti(b.da));
  function mettiNelPiano(g, blocchi) {
    return cambia((d) => {
      const l = (d.piano[g] || []).filter((b) => !blocchi.some((n) => minuti(n.da) < minuti(b.a) && minuti(b.da) < minuti(n.a)));
      d.piano[g] = [...l, ...blocchi.map((b) => ({ id: nuovoId(), ...b }))].sort((a, b) => minuti(a.da) - minuti(b.da)).slice(0, 40);
      return d.piano[g];
    });
  }
  function adessoEPoi(g = giorno()) {
    const m = adessoMin(), l = pianoDi(g);
    return { ora: l.find((b) => minuti(b.da) <= m && m < minuti(b.a)) || null, poi: l.filter((b) => minuti(b.da) > m).slice(0, 3) };
  }
  // «palestra alle 9, poi lezione», «dalle 10 alle 12:30 montare il video», «19-20 cena» → i blocchi
  const ORE_PAROLE = { una: 1, due: 2, tre: 3, quattro: 4, cinque: 5, sei: 6, sette: 7, otto: 8, nove: 9, dieci: 10, undici: 11, dodici: 12,
    tredici: 13, quattordici: 14, quindici: 15, sedici: 16, diciassette: 17, diciotto: 18, diciannove: 19, venti: 20, ventuno: 21,
    ventidue: 22, ventitre: 23, mezzogiorno: 12, mezzanotte: 0 };
  const ORA_RE = '(\\d{1,2}(?:[:.]\\d{2})?|' + Object.keys(ORE_PAROLE).join('|') + ')(\\s+e\\s+(?:mezza|mezzo|un quarto|quarantacinque|trenta|quindici))?';
  const oraDa = (h, extra) => {
    let base = /^\d/.test(h) ? (() => { const [o, m] = h.split(/[:.]/); return +o * 60 + (+m || 0); })() : (ORE_PAROLE[h.toLowerCase()] ?? NaN) * 60;
    if (extra) base += /mezz|trenta/.test(extra) ? 30 : /quarantacinque/.test(extra) ? 45 : 15;
    return base;
  };
  function leggiPiano(testo, g, inizioLibero, durata = 60) {
    const ora_ = g === giorno() ? adessoMin() : -1;  // oggi: «alle 5» detto alle 14 sono le 17
    const pezzi = testo.split(/\s*(?:,|;|\be poi\b|\bpoi\b|\bdopo di che\b|\bdopodiché\b|\bquindi\b)\s*/i).map((p) => p.trim()).filter(Boolean);
    const blocchi = [];
    let fine = -1;  // la fine del blocco prima (-1: è il primo)
    const sera = /\bstasera|sera\b|pomeriggio/i.test(testo);
    for (const p of pezzi) {
      let da = -1, a = -1, att = p;
      let m = p.match(new RegExp(`\\bdalle\\s+${ORA_RE}\\s+alle\\s+${ORA_RE}`, 'i'));
      if (m) { da = oraDa(m[1], m[2]); a = oraDa(m[3], m[4]); att = p.replace(m[0], ' '); }
      if (da < 0 && (m = p.match(/\b(\d{1,2})(?:[:.](\d{2}))?\s*[-–]\s*(\d{1,2})(?:[:.](\d{2}))?\b/))) {
        da = +m[1] * 60 + (+m[2] || 0); a = +m[3] * 60 + (+m[4] || 0); att = p.replace(m[0], ' ');
      }
      if (da < 0 && (m = p.match(new RegExp(`\\b(?:alle|all'|verso le|per le|a)\\s*${ORA_RE}`, 'i')))) { da = oraDa(m[1], m[2]); att = p.replace(m[0], ' '); }
      if (da < 0 && (m = p.match(/\ba\s+(mezzogiorno|mezzanotte)\b/i))) { da = oraDa(m[1]); att = p.replace(m[0], ' '); }
      att = att.replace(/\b(?:di sera|di pomeriggio|del pomeriggio|di mattina|stasera|stamattina|oggi|domani)\b/gi, ' ')
        .replace(/^\s*(?:e|poi|dopo|quindi|faccio|vado a|vado in|vado|ho|c'è|c'e|devo)\s+/i, '').replace(/^\s*(?:la|il|lo|l'|un|una|i|le|gli|a|in|al|alla)\s+/i, '')
        .replace(/\s+/g, ' ').trim();
      if (!att || Number.isNaN(da)) continue;
      // «alle 5» per un'attività è quasi sempre il pomeriggio (se non dice «di mattina»)
      if (da >= 60 && da <= 5 * 60 && !/mattin|notte|alba|presto/i.test(testo)) { da += 12 * 60; if (a >= 0 && a <= 6 * 60) a += 12 * 60; }
      // «alle 3» di pomeriggio, o dopo un blocco che finisce più tardi: è il pomeriggio
      if (da >= 0 && da < 12 * 60 && ((sera && da < 8 * 60) || (fine >= 0 && da + 12 * 60 >= fine && da < fine - 30)
        || (fine < 0 && ora_ >= 0 && da < ora_ - 30 && da + 12 * 60 > ora_))) da += 12 * 60;
      if (a >= 0 && a <= da && a + 12 * 60 > da) a += 12 * 60;
      if (da < 0) da = fine >= 0 ? fine : inizioLibero;
      blocchi.push({ da, a, testo: att[0].toUpperCase() + att.slice(1, 80) });
      fine = a >= 0 ? a : da + durata;
    }
    // la fine che manca: un'ora, o fino all'inizio del blocco dopo (se viene prima)
    blocchi.forEach((b, i) => {
      if (b.a < 0) { const dopo = blocchi[i + 1]?.da; b.a = dopo > b.da ? Math.min(b.da + durata, dopo) : b.da + durata; }
      b.da = Math.max(0, b.da); b.a = Math.min(1440, b.a);
    });
    // quello che finirebbe dopo mezzanotte non ci sta (resta almeno un quarto d'ora per cosa)
    return blocchi.filter((b) => b.da <= 1440 - 15 && b.a - b.da >= 15).map((b) => ({ da: ora(b.da), a: ora(b.a), testo: b.testo }));
  }

  // --- Soldi --------------------------------------------------------------------------------------------------------------
  const CATEGORIE_USCITA = [
    ['Cibo', /cib|mangi|spesa|supermercat|pane|latte|pizz|ristorant|\bbar\b|caff|colazion|pranz|cena|aperitiv|panin|kebab|sushi|gelat|frutta|verdur|carne|pesce|lidl|conad|coop|esselunga|eurospin|carrefour|deliveroo|glovo|just ?eat|mcdonald|burger|merend/i],
    ['Trasporti', /benzin|diesel|gasolio|carburant|treno|autobus|\bbus\b|metro|taxi|uber|autostrad|pedagg|parchegg|trenitalia|italo|aereo|volo|meccanic|gomm|bollo|assicurazion|monopattin/i],
    ['Casa', /affitt|bollett|luce|\bgas\b|internet|ricaric|condomin|mutuo|\btim\b|vodafone|iliad|wind|fastweb|detersiv/i],
    ['Svago', /cinema|film|netflix|spotify|disney|gioc|videogioc|steam|playstation|xbox|nintendo|concert|discotec|serata|libr|fumett|abbonament/i],
    ['Salute', /farmac|medic|dottor|dentist|visita|analisi|palestra|ottic|occhial/i],
    ['Shopping', /vestit|scarpe|magli|pantalon|giacc|amazon|zalando|shein|regal|profum|cuffie|telefono/i],
  ];
  const CATEGORIE_ENTRATA = [['Stipendio', /stipendi|lavor|paga\b|busta/i], ['Regalo', /regal|nonn|compleann|mancia/i], ['Vendita', /vend|vinted|subito/i]];
  const categoriaDi = (testo, entrata) => ((entrata ? CATEGORIE_ENTRATA : CATEGORIE_USCITA).find(([, re]) => re.test(testo)) || ['Altro'])[0];
  const SCELTE_USCITA = ['Cibo', 'Trasporti', 'Casa', 'Svago', 'Salute', 'Shopping', 'Altro'], SCELTE_ENTRATA = ['Stipendio', 'Regalo', 'Vendita', 'Altro'];
  const valuta = () => D.valuta || '€';
  const euro = (n) => `${Number(n || 0).toLocaleString('it-IT', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ${valuta()}`;
  function segnaSoldi(importo, entrata, nota, categoria, quando = Date.now()) {
    const v = Math.round(Math.abs(+importo) * 100) / 100;
    if (!v || v > 1e7) return null;
    const voce = { id: nuovoId(), quando, importo: v, tipo: entrata ? 'entrata' : 'uscita', categoria: categoria || categoriaDi(nota || '', entrata), nota: String(nota || '').slice(0, 80) };
    cambia((d) => d.soldi.push(voce));
    return voce;
  }
  const totaleGiorno = (g = giorno(), tipo = 'uscita') => D.soldi.filter((s) => s.tipo === tipo && giorno(new Date(s.quando)) === g).reduce((t, s) => t + s.importo, 0);
  function statistiche(giorni) {
    const fine = Date.now(), inizio = daGiorno(traGiorni(-(giorni - 1))).getTime(), primaInizio = inizio - giorni * 86400000;
    const dentro = D.soldi.filter((s) => s.quando >= inizio && s.quando <= fine), prima = D.soldi.filter((s) => s.quando >= primaInizio && s.quando < inizio);
    const somma = (l, t) => l.filter((s) => s.tipo === t).reduce((x, s) => x + s.importo, 0);
    const spesi = somma(dentro, 'uscita'), presi = somma(dentro, 'entrata'), spesiPrima = somma(prima, 'uscita');
    const perGiorno = {};
    for (const s of dentro) { const g = giorno(new Date(s.quando)); (perGiorno[g] ||= { u: 0, e: 0 })[s.tipo === 'uscita' ? 'u' : 'e'] += s.importo; }
    const caro = Object.entries(perGiorno).sort((a, b) => b[1].u - a[1].u)[0];
    const categorie = {};
    for (const s of dentro) if (s.tipo === 'uscita') categorie[s.categoria] = (categorie[s.categoria] || 0) + s.importo;
    const giorniSegnati = new Set(D.soldi.map((s) => giorno(new Date(s.quando))));
    let serie = 0;
    for (let i = 0; giorniSegnati.has(traGiorni(-i)); i++) serie++;
    const primo = D.soldi.length ? Math.min(...D.soldi.map((s) => s.quando)) : 0;
    return { giorni, inizio, spesi, presi, spesiPrima, perGiorno, caro, categorie, serie, primo, voci: D.soldi.length, segnati: giorniSegnati.size,
      alGiorno: spesi / giorni, confronto: spesiPrima ? Math.round(((spesi - spesiPrima) / spesiPrima) * 100) : null };
  }

  // =====================================================================================================================
  // Capire le frasi (scritte o dette): prima di andare al PC o al cervello. → la risposta, o '' se non è roba della Plancia
  // =====================================================================================================================
  const INIZIO = /^\s*(?:(?:ehi|hey|ok)\s+)?(?:morgana[\s,]+)?/i;
  const NON_PIANO = /\b(ricordami|ricorda|chiamami|svegliami|sveglia|timer|promemoria|allarme|avvisami)\b/i;
  function capisci(testoOriginale) {
    const testo = String(testoOriginale || '').replace(INIZIO, '').replace(/[\s.!]+$/, '').trim();
    if (testo.length < 3 || testo.length > 300) return '';
    carica();
    return mattinaDetta(testo) || abitudineDetta(testo) || soldiDetti(testo) || compitoDetto(testo) || pianoDetto(testo) || domandaDetta(testo) || '';
  }
  // «ho fatto colazione» durante la regola del mattino → il compito del mattino spuntato
  function mattinaDetta(testo) {
    const r = D.regola;
    if (!r.attiva || !/^(?:ho\s+)?(?:fatto|finito|completato|rifatto|preso)\b/i.test(testo)) return '';
    const cercate = parole(testo.replace(/^(?:ho\s+)?(?:fatto|finito|completato|rifatto|preso)\s+/i, ''));
    const i = r.compiti.findIndex((c) => { const p = parole(c); return cercate.some((x) => p.some((y) => y.startsWith(x.slice(0, 5)) || x.startsWith(y.slice(0, 5)))); });
    if (i < 0) return '';
    segnaMattina(i, true);
    const [f, t] = contaMattina();
    return f >= t ? `☀️ Fatto «${r.compiti[i]}». Compiti del mattino finiti: adesso si apre tutto. Bravo!` : `☀️ Fatto «${r.compiti[i]}»: ${f} su ${t}. Ne mancano ${t - f}.`;
  }
  function abitudineDetta(testo) {
    let m = testo.match(/^(?:oggi\s+|ieri\s+)?(?:ho|abbiamo)\s+(?:gi[aà]\s+|appena\s+)?(bevuto|preso|fumato|mangiato|fatto|letto|camminato|corso|meditato)\b\s*(.*)$/i);
    let resto = '', verbo = '';
    if (m) { verbo = m[1].toLowerCase(); resto = m[2] || ''; } else if ((m = testo.match(/^(?:segna(?:mi)?|aggiungi)\s+(.+)$/i)) && new RegExp(`^${PAROLA_NUM}\\s`, 'i').test(m[1]) && !/\blista\b|\bspesa\b/i.test(m[1])) resto = m[1];
    else return '';
    if (verbo === 'meditato') resto = 'meditazione';
    if (verbo === 'corso' && !/km|chilometr/i.test(resto)) resto = resto.replace(/^\s*/, '') + ' corsa km';
    if (!resto.trim()) return '';
    const nm = resto.match(new RegExp(`^(?:${PAROLA_NUM})\\s+`, 'i'));
    let quanto = nm ? numeroDa(nm[1]) : 1;
    const nota = NOTE.find((x) => x.re.test(resto));
    const mia = D.abitudini.find((a) => normale(resto).includes(normale(a.nome)));
    if (!nota && !mia) return '';
    if (/litr/i.test(resto) && (mia?.nome || nota?.nome) === 'Acqua') quanto *= 4;  // un litro ≈ 4 bicchieri
    const ieri = /^ieri\b/i.test(testo), g = ieri ? traGiorni(-1) : giorno();
    const a = cambia(() => trovaAbitudine(resto));
    if (!a) return '';
    const dopo = segnaAbitudine(a.id, a.tipo === 'sino' ? 1 : quanto, g);
    // con il prezzo («un caffè a 1,20 euro») anche nei soldi
    const prezzo = resto.match(/(\d+(?:[.,]\d{1,2})?)\s*(?:€|euro\b)/i);
    if (prezzo) segnaSoldi(parseFloat(prezzo[1].replace(',', '.')), false, a.nome.toLowerCase(), '', ieri ? Date.now() - 86400000 : Date.now());
    const ob = obiettivoDi(dopo, g), v = dopo.valori[g] || 0;
    let frase = `Segnato: ${dopo.nome}, ${valoreAParole(dopo, g)}${ieri ? ' ieri' : ' oggi'}.`;
    if (dopo.tipo === 'riduci' && v > ob) frase += ` Hai superato il limite di ${num(ob)}: domani si fa meglio.`;
    if (dopo.tipo === 'aumenta' && v >= ob && v - quanto < ob) frase += ' Obiettivo raggiunto, bravo!';
    if (dopo.tipo === 'sino') frase = `Segnato: ${dopo.nome} fatta${ieri ? ' ieri' : ' oggi'}. Bravo!`.replace('Palestra fatta', 'palestra fatta');
    return (prezzo ? frase + ` E ${euro(parseFloat(prezzo[1].replace(',', '.')))} nei soldi.` : frase);
  }
  const IMPORTO = new RegExp(`(?:€\\s*(\\d+(?:[.,]\\d{1,2})?)|(\\d+(?:[.,]\\d{1,2})?)\\s*(?:€|euro\\b|eur\\b)|\\b(${Object.keys(NUMERI).filter((k) => NUMERI[k] >= 1).join('|')})\\s+euro\\b)`, 'i');
  function soldiDetti(testo) {
    const uscita = testo.match(/^(?:oggi\s+|ieri\s+)?(?:ho\s+)?(speso|pagato|spesi|comprato|uscit[aei])\b\s*(.*)$/i);
    const entrata = !uscita && testo.match(/^(?:oggi\s+|ieri\s+)?(?:ho\s+|mi\s+hanno\s+)?(guadagnato|incassato|ricevuto|vinto|dato|pagato|restituito|ridato|regalato)\b\s*(.*)$/i);
    const m = uscita || entrata;
    if (!m) return '';
    if (entrata && /^(?:dato|pagato|restituito|ridato|regalato)$/i.test(m[1]) && !/^\s*mi\s+hanno/i.test(testo.replace(/^(?:oggi|ieri)\s+/i, ''))) return '';
    // «ho speso 12 di benzina»: anche senza «euro», se il numero viene subito dopo
    const im = m[2].match(IMPORTO) || testo.match(IMPORTO) || (/^(?:speso|spesi|guadagnato|incassato)$/i.test(m[1]) ? m[2].match(/^()(\d+(?:[.,]\d{1,2})?)(?=\s|$)/) : null);
    if (!im) return '';
    const importo = im[1] || im[2] ? parseFloat((im[1] || im[2]).replace(',', '.')) : NUMERI[im[3].toLowerCase()];
    const nota = m[2].replace(im[0], ' ').replace(/^(?:\s*(?:di|per|in|al|alla|allo|ai|alle|a|il|la|lo|le|i|gli|un|una|da|del|della)\s+)+/i, '')
      .replace(/\s+(?:a|da|per|di|con|in)\s*$/i, '').replace(/\s+/g, ' ').trim().slice(0, 60);
    const ieri = /^ieri\b/i.test(testo);
    const voce = segnaSoldi(importo, !!entrata, nota, '', ieri ? Date.now() - 86400000 : Date.now());
    if (!voce) return '';
    const oggiSpesi = totaleGiorno(ieri ? traGiorni(-1) : giorno());
    return entrata ? `Segnato: +${euro(voce.importo)} (${voce.categoria}${nota ? ', ' + nota : ''}).`
      : `Segnato: ${euro(voce.importo)} in ${voce.categoria}${nota ? ` (${nota})` : ''}. ${ieri ? 'Ieri' : 'Oggi'} hai speso ${euro(oggiSpesi)}.`;
  }
  const NON_COMPITO = /\b(liste?|spesa|sveglie?|promemoria|timer|allarmi?|calendario|appuntament[oi]|preferiti|carrello|playlist|contatt[oi]|rubrica|evento|riunione)\b/i;
  function compitoDetto(testo) {
    let m = testo.match(/^(?:aggiungi|metti|segna|scrivi|crea)(?:mi)?\s+(?:un\s+|il\s+|tra\s+i\s+|nei\s+)?(?:compit[oi]|cos[ae] da fare|task|da fare)\s*[:,]?\s*(.+)$/i)
      || testo.match(/^(?:nuovo compito|da fare|devo ricordarmi di fare)\s*[:,]?\s*(.+)$/i);
    let grezzo = m?.[1];
    if (!grezzo && (m = testo.match(/^(?:aggiungi|metti|segna)(?:mi)?\s+(.+?)\s+(?:ai|tra i|nei|alle|tra le)\s+(?:compiti|cose da fare|task)\b(.*)$/i))) grezzo = `${m[1]} ${m[2]}`;
    if (!grezzo && (m = testo.match(/^(?:aggiungi|metti)(?:mi)?\s+(.+)$/i)) && !NON_COMPITO.test(testo)) {
      const g = trovaGiorno(m[1]);
      if (g.giorno && g.resto.length >= 2 && /(oggi|domani|dopodomani|luned|marted|mercoled|gioved|venerd|sabato|domenica|settimana|giorni|\bil \d)/i.test(m[1].split(' ').slice(-3).join(' '))) grezzo = m[1];
    }
    if (grezzo) {
      const g = trovaGiorno(grezzo), c = aggiungiCompito(g.resto, g.giorno || giorno());
      return c ? `Aggiunto ai compiti di ${giornoAParole(c.giorno)}: «${c.testo}».` : '';
    }
    // «ho finito di montare il video», «fatto: rispondere alla prof», «spunta la spesa»
    if ((m = testo.match(/^(?:ho\s+)?(?:finito|completato|terminato|fatto)\s*(?:di\s+|:\s*)?(.+)$/i) || testo.match(/^(?:spunta|segna come fatto|segna fatto)\s+(.+)$/i))) {
      if (/^(?:un|il mio|i miei)?\s*compit[oi]$/i.test(m[1].trim())) return '';
      // «ho finito il latte» vuol dire che non ce n'è più, non che il compito «compra il latte» è fatto
      if (/finito/i.test(testo) && !/finito\s+di\b/i.test(testo) && /\b(latte|pane|caff[eè]|benzina|soldi|acqua|carta|batteria|giga|credito|shampoo|dentifricio|uova|zucchero|sale|olio|pasta|sapone|detersivo|cibo|spesa|birra|vino|sigarette)\b/i.test(m[1])) return '';
      const c = trovaCompito(m[1]);
      if (!c) return '';
      spunta(c.id, true);
      const [f, t] = contaOggi();
      return `Fatto «${c.testo}». ${f >= t ? 'Compiti di oggi finiti, grande!' : `Oggi: ${f} su ${t}.`}`;
    }
    // «ho comprato il latte», «ho chiamato la mamma»: se c'è il compito con lo stesso verbo («compra il latte»), è fatto
    if ((m = testo.match(/^(?:ho\s+)?(comprato|chiamato|pagato|scritto|mandato|inviato|prenotato|portato|lavato|sistemato|studiato|ripassato|riparato|consegnato|risposto)\s+(.+)$/i))) {
      const c = trovaCompito(m[2]);  // le cose (il latte) devono combaciare, e il verbo pure
      if (!c || !parole(c.testo).some((p) => p.slice(0, 4) === normale(m[1]).slice(0, 4))) return '';
      spunta(c.id, true);
      const [f, t] = contaOggi();
      return `Fatto «${c.testo}». ${f >= t ? 'Compiti di oggi finiti, grande!' : `Oggi: ${f} su ${t}.`}`;
    }
    return '';
  }
  const INIZIO_PIANO = /^(?:(?:il\s+)?(?:mio\s+)?(?:piano|programma)(?:\s+(?:di|per))?\s*(oggi|domani|stasera)?|(?:la\s+mia\s+giornata|la\s+giornata(?:\s+di)?\s*(oggi|domani)?)|(?:organizza(?:mi)?|pianifica(?:mi)?|programma(?:mi)?)\s+(?:la\s+)?(?:giornata|mattina|serata|pomeriggio)?\s*(?:di\s+)?(oggi|domani)?|(oggi|domani|stasera|stamattina)\s+(?:faccio|ho|devo|voglio|vorrei|guardo|vado))\s*[:,]?\s+/i;
  // «stasera film e lettura»: «stasera» e almeno due cose, che non sia una domanda
  const STASERA_ELENCO = /^stasera\s+(?!(?:che|cosa|com|dove|quando|chi|perch|piove|nevica|c'?[eè]|ce\b|fa\b|danno|gioca|esco\b|sei|sono))[^?]+(?:\s+e\s+|,\s*)[^?]+$/i;
  function pianoDetto(testo) {
    if (NON_PIANO.test(testo)) return '';
    const p = testo.match(INIZIO_PIANO) || (STASERA_ELENCO.test(testo) ? testo.match(/^(stasera)\s+/i) : null);
    let corpo = p ? testo.slice(p[0].length) : testo;
    const testa = (p ? p[0] : testo.split(' ')[0]).toLowerCase();
    const quale = /domani/.test(testa) ? 'domani' : /stasera|serata/.test(testa) ? 'stasera' : '';
    if (!p) {  // senza «piano:» davanti: almeno due cose, un'ora e un «poi» («palestra alle 9, poi lezione»)
      if (!/\bpoi\b/i.test(testo) || !new RegExp(`\\b(?:alle|dalle|all')\\s*${ORA_RE}|\\b\\d{1,2}[:.]\\d{2}\\b`, 'i').test(testo)) return '';
      corpo = testo.replace(/^(?:oggi|domani)\s+/i, '');
    }
    let g = quale === 'domani' ? traGiorni(1) : giorno();
    // da quando si comincia (senza ore): stasera dalle 21 (o dalla prossima mezz'ora), oggi dalla prossima ora, domani dalle 9
    const mezzora = Math.ceil((adessoMin() + 5) / 30) * 30;
    const libero = (x) => (x === giorno() ? (quale === 'stasera' ? Math.max(21 * 60, mezzora) : Math.ceil((adessoMin() + 5) / 60) * 60) : 9 * 60);
    // senza ore: «film e lettura» → una cosa dopo l'altra, un'ora ciascuna
    const senzaOre = !new RegExp(`\\b(?:alle|dalle|all'|verso le|a)\\s*${ORA_RE}|\\d{1,2}\\s*[-–]\\s*\\d{1,2}`, 'i').test(corpo);
    const daLeggere = senzaOre && p ? corpo.replace(/\s+e\s+/gi, ', ') : corpo;
    // senza ore e a tarda sera: le cose si stringono per stare prima di mezzanotte (almeno mezz'ora ciascuna)
    const quante = daLeggere.split(/\s*(?:,|;|\bpoi\b)\s*/i).filter(Boolean).length || 1, inizio = Math.min(libero(g), 23 * 60);
    const durata = senzaOre ? Math.max(30, Math.min(60, Math.floor((1440 - inizio) / quante / 15) * 15)) : 60;
    let blocchi = leggiPiano(daLeggere, g, inizio, durata);
    // tutto già passato e il giorno non detto («palestra alle 9, poi lezione» detto la sera): è per domani
    if (!quale && !/\boggi\b/i.test(testo) && blocchi.length && blocchi.every((b) => minuti(b.a) <= adessoMin())) {
      g = traGiorni(1); blocchi = leggiPiano(daLeggere, g, 9 * 60);
    }
    if (!blocchi.length || (!p && blocchi.length < 2)) return '';
    mettiNelPiano(g, blocchi);
    return `Piano di ${giornoAParole(g)}: ${blocchi.map((b) => `${b.da}–${b.a} ${b.testo}`).join(', ')}.`;
  }
  // «cosa devo fare oggi?», «che compiti ho domani?» → dalla Plancia (se c'è qualcosa)
  function domandaDetta(testo) {
    if (/^(?:cosa|che)\s+(?:faccio|dovrei fare)\s+(?:adesso|ora)\??$/i.test(testo)) return cosaFaccio().testo;
    const m = testo.match(/^(?:quali|che)\s+compiti\s+(?:ho|mi restano|devo fare)(?:\s+(oggi|domani))?\??$|^(?:cosa|che cosa)\s+(?:devo|ho da)\s+fare(?:\s+(oggi|domani))?\??$/i);
    if (!m) return '';
    const domani = /domani/i.test(m[1] || m[2] || ''), l = compitiDi(domani ? 'domani' : 'oggi').filter((c) => !c.fatto), piano = pianoDi(domani ? traGiorni(1) : giorno());
    if (!l.length && !piano.length) return '';
    const parti = [];
    if (l.length) parti.push(`Compiti di ${domani ? 'domani' : 'oggi'}: ${l.slice(0, 6).map((c) => c.testo).join(', ')}.`);
    if (piano.length) parti.push(`Nel piano: ${piano.slice(0, 5).map((b) => `${b.da} ${b.testo}`).join(', ')}.`);
    return parti.join(' ');
  }

  // --- La regola del mattino ------------------------------------------------------------------------------------------
  const contaMattina = () => { const r = D.regola, q = r.fatti?.giorno === giorno() ? r.fatti.quali || [] : []; return [Math.min(q.length, r.compiti.length), r.compiti.length]; };
  function regolaInCorso() {
    const r = D.regola, m = adessoMin();
    if (!r.attiva || m < minuti(r.da || '04:00') || m >= minuti(r.fino || '11:00')) return false;
    const [f, t] = contaMattina();
    return t > 0 && f < t;
  }
  function segnaMattina(i, si = null) {
    cambia((d) => {
      const r = d.regola;
      if (r.fatti?.giorno !== giorno()) r.fatti = { giorno: giorno(), quali: [] };
      const ha = r.fatti.quali.includes(i), vuole = si ?? !ha;
      r.fatti.quali = vuole ? [...new Set([...r.fatti.quali, i])] : r.fatti.quali.filter((x) => x !== i);
    });
  }

  // --- Le domande veloci (anche senza internet: le risposte le fa la Plancia) ------------------------------------------------
  const IDEE = ['una passeggiata di dieci minuti', 'chiamare un amico che non senti da un po\'', 'mettere in ordine una cosa piccola (la scrivania, lo zaino)',
    'leggere qualche pagina di un libro', 'un bicchiere d\'acqua e due minuti di stretching', 'imparare cinque parole nuove in inglese',
    'scrivere tre cose belle di oggi', 'preparare le cose per domani'];
  function cosaFaccio() {
    const { ora: adesso, poi } = adessoEPoi(), aperti = compitiDi('oggi').filter((c) => !c.fatto);
    if (adesso) return { testo: `Adesso nel piano c'è: ${adesso.testo}, fino alle ${adesso.a}.${poi[0] ? ` Dopo: ${poi[0].testo} alle ${poi[0].da}.` : ''}` };
    if (aperti.length) return { testo: `Ti consiglio: ${aperti[0].testo}.${aperti[1] ? ` Poi ${aperti[1].testo.toLowerCase()}.` : ''}${poi[0] ? ` Alle ${poi[0].da} hai ${poi[0].testo.toLowerCase()}.` : ''}` };
    const manca = D.abitudini.find((a) => (a.tipo === 'aumenta' || a.tipo === 'sino') && !riuscita(a, giorno()));
    if (manca) return { testo: `Hai finito i compiti. Potresti pensare a ${manca.nome.toLowerCase()}: oggi ${valoreAParole(manca)}.` };
    if (poi[0]) return { testo: `Sei libero fino alle ${poi[0].da}, poi ${poi[0].testo.toLowerCase()}. Intanto: ${IDEE[Math.floor(Math.random() * IDEE.length)]}?` };
    return { testo: `Compiti finiti e niente in programma: goditi un po' di tempo libero. Un'idea: ${IDEE[Math.floor(Math.random() * IDEE.length)]}.` };
  }
  function miAnnoio() {
    const aperti = compitiDi('oggi').filter((c) => !c.fatto).sort((a, b) => a.testo.length - b.testo.length);
    const idea = IDEE[Math.floor(Math.random() * IDEE.length)];
    if (aperti.length) return { testo: `Ti tolgo la noia con una cosa veloce: ${aperti[0].testo.toLowerCase()}. Oppure ${idea}. Ma niente video brevi, eh!` };
    return { testo: `Proviamo con ${idea}. Oppure dimmi cosa ti va e ti aiuto a organizzarlo.` };
  }
  function hoFinito() {
    const aperti = compitiDi('oggi').filter((c) => !c.fatto);
    if (!aperti.length) return { testo: 'Oggi non ci sono compiti aperti: sei a posto!' };
    return { testo: 'Bravo! Quale hai finito?', tasti: aperti.slice(0, 6).map((c) => [`✓ ${c.testo}`, () => {
      spunta(c.id, true);
      const [f, t] = contaOggi();
      rispondi(`Fatto «${c.testo}». ${f >= t ? 'Compiti di oggi finiti, grande!' : `Ne mancano ${t - f}.`}`);
    }]) };
  }
  function nonStoBene() {
    const aperti = compitiDi('oggi').filter((c) => !c.fatto), resto = pianoDi().filter((b) => minuti(b.da) > adessoMin());
    const tasti = [];
    if (aperti.length) tasti.push([`⤵ Sposta a domani i compiti (${aperti.length})`, () => {
      cambia((d) => { for (const c of d.compiti) if (!c.fatto && c.giorno && c.giorno <= giorno()) c.giorno = traGiorni(1); });
      rispondi('Fatto: i compiti di oggi sono su domani. Adesso pensa solo a riposarti.');
    }]);
    if (resto.length) tasti.push([`🧹 Libera il resto della giornata (${resto.length})`, () => {
      cambia((d) => { d.piano[giorno()] = (d.piano[giorno()] || []).filter((b) => minuti(b.da) <= adessoMin()); });
      rispondi('Ho liberato il resto della giornata.');
    }]);
    return { testo: 'Mi dispiace. Oggi pensa a te: riposati e bevi un po\' d\'acqua. Se è qualcosa di serio chiama il medico, e il 112 se è un\'emergenza.'
      + (tasti.length ? ' Vuoi che alleggerisca la giornata?' : ''), tasti };
  }
  const DOMANDE = [['Cosa faccio adesso?', cosaFaccio], ['Mi annoio', miAnnoio], ['Ho finito un compito', hoFinito], ['Non mi sento bene', nonStoBene]];

  // =====================================================================================================================
  // La schermata
  // =====================================================================================================================
  let el = null, vista = 'oggi', vistaPiano = 'oggi', periodo = 30, elencoApp = null, elencoQuando = 0, tempo = null, stato = {}, iconeApp = new Map();
  const aperta = () => !!el && !el.hidden;
  const ICONA = {
    campana: '<path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15zM10 20a2 2 0 0 0 4 0"/>',
    cerca: '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>',
    mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
  };
  const svg = (n) => `<svg class="i" viewBox="0 0 24 24">${ICONA[n]}</svg>`;

  function costruisci() {
    if (el) return;
    el = document.createElement('section');
    el.id = 'plancia'; el.hidden = true; el.setAttribute('aria-label', 'Plancia');
    el.innerHTML = `
      <header class="pl-testa">
        <b class="pl-ora" id="pl-ora">--:--</b>
        <button type="button" class="pl-campana" id="pl-campana" aria-label="Impegni e sveglia">${svg('campana')}<i id="pl-badge" hidden>0</i><small id="pl-sveglia">--:--</small></button>
        <div class="pl-data"><b id="pl-giorno"></b><span id="pl-mese"></span><small id="pl-link">LINK · …</small></div>
      </header>
      <div class="pl-codice" aria-hidden="true"></div>
      <div class="pl-avviso" id="pl-avviso" hidden></div>
      <section class="pl-regola" id="pl-regola" hidden></section>
      <label class="pl-cerca">${svg('cerca')}<input id="pl-cerca" type="search" autocomplete="off" spellcheck="false" placeholder="› CERCA APP O CHIEDI A MORGANA"><span class="pl-cursore"></span></label>
      <div class="pl-risultati" id="pl-risultati" hidden></div>
      <nav class="pl-schede" role="tablist">
        <button type="button" data-scheda="compiti">COMPITI</button><button type="button" data-scheda="abitudini">ABITUDINI</button>
        <button type="button" data-scheda="piano">PIANO</button><button type="button" data-scheda="soldi">SOLDI</button></nav>
      <div class="pl-pannello" id="pl-pannello"></div>
      <div class="pl-console" id="pl-console" hidden></div>
      <nav class="pl-domande">${DOMANDE.map(([t], i) => `<button type="button" data-domanda="${i}">${esc(t)}</button>`).join('')}</nav>
      <footer class="pl-base">
        <button type="button" class="pl-colonna" id="pl-sx"><small>VIDEO BREVI</small><b id="pl-brevi">—</b><small>COMPITI</small><b id="pl-compiti">0/0</b></button>
        <button type="button" class="pl-anello" id="pl-anello" aria-label="Parla con Morgana (tieni premuto per la modalità voce)"><i></i><i></i><i></i>${svg('mic')}</button>
        <button type="button" class="pl-colonna destra" id="pl-dx"><small>SCHERMO OGGI</small><b id="pl-totale">—</b><span id="pl-top"></span></button>
      </footer>
      <div class="pl-tasti"><button type="button" id="pl-mic">🎙️ PARLA</button><button type="button" id="pl-chat">💬 CHAT</button><button type="button" id="pl-imp" aria-label="Impostazioni della Plancia">⚙️</button></div>
      <div class="pl-foglio" id="pl-foglio" hidden><div class="pl-foglio-sfondo" data-chiudi></div>
        <div class="pl-foglio-corpo"><header><b id="pl-foglio-titolo"></b><button type="button" data-chiudi aria-label="Chiudi">✕</button></header><div id="pl-foglio-dentro"></div></div></div>`;
    document.body.appendChild(el);
    el.addEventListener('click', clic);
    el.addEventListener('submit', invio);
    el.addEventListener('change', cambio);
    q('#pl-cerca', el).addEventListener('input', cercaApp);
    q('#pl-cerca', el).addEventListener('focus', () => { prendiApp(); cercaApp(); });
    q('#pl-cerca', el).addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); invioCerca(); } });
    // l'anello: un tocco e ti ascolta; tenuto premuto, la modalità voce
    let premuto = null;
    const anello = q('#pl-anello', el);
    anello.addEventListener('pointerdown', () => { premuto = setTimeout(() => { premuto = 'lungo'; chiudi(); globale(() => apriVivo()); }, 650); });
    anello.addEventListener('pointerup', () => { if (premuto !== 'lungo') { clearTimeout(premuto); parla(); } premuto = null; });
    anello.addEventListener('pointerleave', () => { if (premuto && premuto !== 'lungo') clearTimeout(premuto); premuto = null; });
  }

  function apri() {
    if (PICCOLA || document.body.dataset.modo === 'piccola') return;
    costruisci();
    carica();
    el.hidden = false;
    document.body.classList.add('plancia-aperta');
    globale(() => chiudiCassetto());
    disegna();
    aggiornaTelefono();
  }
  function chiudi() { if (!el) return; el.hidden = true; document.body.classList.remove('plancia-aperta'); q('#pl-foglio', el).hidden = true; }
  function parla() {
    if (globale(() => appNativa(), false)) { globale(() => premiMicrofono()); return; }
    // nel browser il microfono è quello della chat: si torna lì
    chiudi(); globale(() => $('#tastoVocale').click());
  }

  function disegna() {
    if (!el) return;
    orologio();
    disegnaRegola();
    el.querySelectorAll('[data-scheda]').forEach((b) => b.classList.toggle('on', b.dataset.scheda === D.scheda));
    const p = q('#pl-pannello', el);
    p.innerHTML = D.scheda === 'abitudini' ? pannelloAbitudini() : D.scheda === 'piano' ? pannelloPiano() : D.scheda === 'soldi' ? pannelloSoldi() : pannelloCompiti();
    const [f, t] = contaOggi();
    q('#pl-compiti', el).textContent = `${f}/${t}`;
    disegnaBase();
  }

  // --- La testata: ora, data, sveglia, collegamento -------------------------------------------------------------------------
  function orologio() {
    if (!el) return;
    const d = new Date();
    q('#pl-ora', el).textContent = `${due(d.getHours())}:${due(d.getMinutes())}`;
    q('#pl-giorno', el).textContent = GIORNI[d.getDay()].toUpperCase();
    q('#pl-mese', el).textContent = `${d.getDate()} ${MESI[d.getMonth()].toUpperCase()}`;
    // i promemoria di Morgana ancora da suonare oggi, e il primo tra loro e la sveglia del telefono
    const adesso = Date.now() / 1000, fineGiorno = daGiorno(traGiorni(1)).getTime() / 1000;
    const impegni = globale(() => memoria.impegni || [], []).filter((i) => i.quando > adesso && i.quando < fineGiorno + 86400).sort((a, b) => a.quando - b.quando);
    const oggi = impegni.filter((i) => i.quando < fineGiorno);
    const prossimi = [impegni[0]?.quando * 1000, stato.sveglia].filter((x) => x > Date.now() && x < Date.now() + 36 * 3600000);
    const primo = prossimi.length ? new Date(Math.min(...prossimi)) : null;
    q('#pl-sveglia', el).textContent = primo ? `${due(primo.getHours())}:${due(primo.getMinutes())}` : '--:--';
    const badge = q('#pl-badge', el);
    badge.hidden = !oggi.length; badge.textContent = oggi.length;
    const coll = globale(() => collegata, false), sola = globale(() => puoPensareDaSola(), false), solo = globale(() => SOLO, false);
    q('#pl-link', el).textContent = !navigator.onLine || (solo && !sola) ? 'LINK · OFF' : coll ? 'LINK · PC' : sola ? 'LINK · DA SOLA' : 'LINK · PC SPENTO';
    q('#pl-link', el).classList.toggle('off', !navigator.onLine || (!coll && !sola));
  }

  function disegnaRegola() {
    const box = q('#pl-regola', el), r = D.regola;
    if (!regolaInCorso()) { box.hidden = true; return; }
    const [f, t] = contaMattina(), quali = r.fatti?.giorno === giorno() ? r.fatti.quali : [];
    box.hidden = false;
    box.innerHTML = `<div class="pl-regola-testa"><b>☀️ REGOLA DEL MATTINO</b><small>${f}/${t} · poi tutto</small></div>
      <div class="pl-progresso"><i style="width:${Math.round((f / t) * 100)}%"></i></div>
      <div class="pl-chip riga">${r.compiti.map((c, i) => `<button type="button" data-a="mattina" data-i="${i}" class="${quali.includes(i) ? 'on' : ''}">${quali.includes(i) ? '✓' : '○'} ${esc(c)}</button>`).join('')}</div>`;
  }

  // --- Compiti ------------------------------------------------------------------------------------------------------------------
  function pannelloCompiti() {
    const oggi = compitiDi('oggi'), domani = compitiDi('domani'), dopo = compitiDi('dopo'), [f, t] = contaOggi();
    const l = vista === 'domani' ? domani : vista === 'dopo' ? dopo : oggi;
    const fatti = l.filter((c) => c.fatto).length;
    const righe = l.map((c, i) => `<li class="${c.fatto ? 'fatto' : ''}">
        <button type="button" class="pl-spunta" data-a="spunta" data-id="${c.id}" aria-label="${c.fatto ? 'Da rifare' : 'Fatto'}">${c.fatto ? '✓' : ''}</button>
        <span class="n">${due(i + 1)}</span><span class="t">${esc(c.testo)}${vista !== 'oggi' || (c.giorno && c.giorno < giorno()) ? `<small>${esc(giornoAParole(c.giorno))}</small>` : ''}</span>
        ${!c.fatto && vista !== 'domani' ? `<button type="button" class="pl-mini" data-a="domani" data-id="${c.id}" aria-label="Sposta a domani">⤵</button>` : ''}
        <button type="button" class="pl-mini" data-a="togli" data-id="${c.id}" aria-label="Togli">✕</button></li>`).join('');
    return `<div class="pl-sotto">
        <button type="button" data-vista="oggi" class="${vista === 'oggi' ? 'on' : ''}">OGGI <b>${f}/${t}</b></button>
        <button type="button" data-vista="domani" class="${vista === 'domani' ? 'on' : ''}">DOMANI <b>${domani.length}</b></button>
        <button type="button" data-vista="dopo" class="${vista === 'dopo' ? 'on' : ''}">PROSSIMI <b>${dopo.length}</b></button></div>
      <div class="pl-progresso puntini"><i style="width:${l.length ? Math.round((fatti / l.length) * 100) : 0}%"></i></div>
      ${righe ? `<ol class="pl-lista">${righe}</ol>` : `<p class="pl-vuoto">${vista === 'oggi' ? 'Niente da fare oggi. Aggiungi un compito qui sotto, o dimmelo: «aggiungi rispondere alla prof domani».' : 'Niente qui.'}</p>`}
      <form class="pl-aggiungi" data-form="compito"><input name="t" maxlength="160" placeholder="› AGGIUNGI" autocomplete="off">
        <select name="g" aria-label="Quando"><option value="${giorno()}" ${vista === 'oggi' ? 'selected' : ''}>oggi</option><option value="${traGiorni(1)}" ${vista === 'domani' ? 'selected' : ''}>domani</option>
          <option value="${traGiorni(7)}">tra una settimana</option><option value="" ${vista === 'dopo' ? 'selected' : ''}>senza data</option></select><button type="submit">+</button></form>`;
  }

  // --- Abitudini ----------------------------------------------------------------------------------------------------------------
  function settimana() {  // da lunedì a domenica di questa settimana
    const d = new Date(), lun = new Date(d.getFullYear(), d.getMonth(), d.getDate() - ((d.getDay() + 6) % 7));
    return Array.from({ length: 7 }, (_, i) => giorno(new Date(lun.getFullYear(), lun.getMonth(), lun.getDate() + i)));
  }
  function pannelloAbitudini() {
    const gg = settimana(), oggi = giorno(), conObiettivo = D.abitudini.filter((a) => a.tipo !== 'conta');
    const riga = gg.map((g, i) => {
      const quelle = conObiettivo.filter((a) => (a.inizio || g) <= g);  // (prima di cominciarla, un'abitudine non conta)
      const ok = g <= oggi && quelle.length && quelle.every((a) => riuscita(a, g));
      return `<span class="${g === oggi ? 'oggi' : ''} ${g > oggi ? 'futuro' : ok ? 'ok' : ''}"><i>${g > oggi ? '' : ok ? '✓' : ''}</i>${['LU', 'MA', 'ME', 'GI', 'VE', 'SA', 'DO'][i]}</span>`;
    }).join('');
    const schede = D.abitudini.map((a) => {
      const v = a.valori[oggi] || 0, ob = obiettivoDi(a);
      const massimo = Math.max(1, ...gg.map((g) => a.valori[g] || 0), ob || 0);
      const barre = gg.map((g, i) => `<span class="${g === oggi ? 'oggi' : ''} ${g <= oggi && g >= (a.inizio || g) && a.tipo !== 'conta' && !riuscita(a, g) && (g < oggi || a.tipo === 'riduci') ? 'no' : ''}">
          <small>${g > oggi ? '' : a.tipo === 'sino' ? ((a.valori[g] || 0) ? '✓' : '·') : num(a.valori[g] || 0)}</small><i style="height:${g > oggi ? 0 : Math.round(((a.tipo === 'sino' ? (a.valori[g] ? 1 : 0.05) : (a.valori[g] || 0) / massimo)) * 100)}%"></i><em>${['L', 'M', 'M', 'G', 'V', 'S', 'D'][i]}</em></span>`).join('');
      const sotto = a.tipo === 'riduci' ? `ogni settimana −${num(a.passo)} · la prossima ≤ ${num(obiettivoDi(a, traGiorni(7)))}`
        : a.tipo === 'aumenta' ? `almeno ${num(a.obiettivo)} al giorno · serie: ${serieDi(a)} giorni` : a.tipo === 'sino' ? `serie: ${serieDi(a)} giorni` : 'solo da contare';
      const tasti = a.tipo === 'sino'
        ? `<button type="button" class="${v ? 'on' : ''}" data-a="ab" data-id="${a.id}" data-q="${v ? -1 : 1}">${v ? '✓ Fatto oggi' : '○ Segna fatto oggi'}</button>`
        : [-1, -0.5, 0.5, 1].map((x) => `<button type="button" data-a="ab" data-id="${a.id}" data-q="${x}">${x > 0 ? '+' : '−'}${Math.abs(x) === 0.5 ? '½' : '1'}</button>`).join('');
      return `<article class="pl-ab ${a.tipo}">
        <header><b>${esc(a.nome)}</b><span class="pl-valore ${a.tipo === 'riduci' && v > ob ? 'troppo' : ''}">${a.tipo === 'sino' ? (v ? '✓' : '—') : num(v)}${a.tipo !== 'sino' && a.tipo !== 'conta' && ob ? `<small> / ${num(ob)}${a.unita ? ' ' + esc(a.unita) : ''}</small>` : a.unita ? `<small> ${esc(a.unita)}</small>` : ''}</span>
          <button type="button" class="pl-mini" data-a="togli-ab" data-id="${a.id}" aria-label="Togli">✕</button></header>
        <small class="pl-tipo">${{ riduci: 'DA RIDURRE', aumenta: 'DA AUMENTARE', sino: 'OGNI GIORNO', conta: 'CONTATORE' }[a.tipo]}${a.unita ? ' · ' + esc(a.unita).toUpperCase() : ''}</small>
        <div class="pl-tasti-ab">${tasti}</div>
        <div class="pl-barre">${barre}</div>
        <small class="pl-sottotitolo">${sotto}</small></article>`;
    }).join('');
    const spesi = totaleGiorno(), mese = statistiche(new Date().getDate());
    return `<div class="pl-settimana">${riga}</div>
      ${schede || '<p class="pl-vuoto">Nessuna abitudine ancora. Dimmi «ho bevuto due caffè» o «ho fatto palestra» e comincio a contarle, oppure aggiungine una qui sotto.</p>'}
      <article class="pl-ab soldi" data-a="vai-soldi"><header><b>Spese</b><span class="pl-valore">${euro(spesi)}</span></header>
        <small class="pl-tipo">SOLDI · OGGI</small><small class="pl-sottotitolo">questo mese −${euro(mese.spesi)} · +${euro(mese.presi)}${Object.entries(mese.categorie).sort((a, b) => b[1] - a[1]).slice(0, 2).map(([c, v]) => ` · ${esc(c)} ${euro(v)}`).join('')}</small></article>
      <div class="pl-nuovi"><button type="button" data-a="nuova-ab" data-tipo="sino">+ ABITUDINE</button><button type="button" data-a="nuova-ab" data-tipo="riduci">+ DA RIDURRE</button><button type="button" data-a="nuova-ab" data-tipo="aumenta">+ CONTATORE</button></div>`;
  }
  function serieDi(a) { let n = 0; for (let i = riuscita(a, giorno()) ? 0 : 1; i < 400 && riuscita(a, traGiorni(-i)) && (a.valori[traGiorni(-i)] || a.tipo === 'riduci'); i++) n++; return n; }

  // --- Piano ------------------------------------------------------------------------------------------------------------------
  const COLORI = ['var(--accento)', 'var(--rosa)', 'var(--lilla)', '#facc15', '#4ade80', '#fb923c', '#60a5fa'];
  function quadrante(blocchi, da, titolo, lancetta) {  // un orologio di 12 ore con i blocchi a spicchi
    const c = 60, r = 46, punto = (min, rr) => { const ang = ((min - da) / 720) * 2 * Math.PI - Math.PI / 2; return [c + rr * Math.cos(ang), c + rr * Math.sin(ang)]; };
    const spicchi = blocchi.map((b, i) => {
      const s = Math.max(da, minuti(b.da)), e = Math.min(da + 720, minuti(b.a));
      if (e <= s) return '';
      const [x1, y1] = punto(s, r), [x2, y2] = punto(e, r), grande = e - s > 360 ? 1 : 0;
      return `<path d="M${c} ${c}L${x1.toFixed(1)} ${y1.toFixed(1)}A${r} ${r} 0 ${grande} 1 ${x2.toFixed(1)} ${y2.toFixed(1)}Z" fill="${COLORI[i % COLORI.length]}" opacity=".75"/>`;
    }).join('');
    const tacche = Array.from({ length: 12 }, (_, i) => { const [x1, y1] = punto(da + i * 60, r + 3), [x2, y2] = punto(da + i * 60, r + 8); return `<line x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}"/>`; }).join('');
    const ago = lancetta >= da && lancetta < da + 720 ? (() => { const [x, y] = punto(lancetta, r + 4); return `<line class="ago" x1="${c}" y1="${c}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}"/>`; })() : '';
    return `<figure class="pl-quadrante"><svg viewBox="0 0 120 120"><circle cx="${c}" cy="${c}" r="${r}" class="fondo"/>${spicchi}<g class="tacche">${tacche}</g>${ago}<circle cx="${c}" cy="${c}" r="3" class="centro"/></svg><figcaption>${titolo}</figcaption></figure>`;
  }
  function pannelloPiano() {
    const g = vistaPiano === 'domani' ? traGiorni(1) : giorno(), l = pianoDi(g), { ora: adesso, poi } = vistaPiano === 'oggi' ? adessoEPoi(g) : { ora: null, poi: l.slice(0, 3) };
    const lancetta = vistaPiano === 'oggi' ? adessoMin() : -1;
    return `<div class="pl-sotto"><button type="button" data-vpiano="oggi" class="${vistaPiano === 'oggi' ? 'on' : ''}">OGGI <b>${pianoDi().length}</b></button>
        <button type="button" data-vpiano="domani" class="${vistaPiano === 'domani' ? 'on' : ''}">DOMANI <b>${pianoDi(traGiorni(1)).length}</b></button></div>
      ${vistaPiano === 'oggi' ? `<p class="pl-adesso"><small>ADESSO</small> ${adesso ? `<b>${esc(adesso.testo)}</b> <em>fino alle ${adesso.a}</em>` : '<b>Tempo libero.</b>'}</p>` : ''}
      <p class="pl-adesso"><small>${vistaPiano === 'oggi' ? 'DOPO' : 'IL PIANO'}</small></p>
      ${poi.length ? `<ul class="pl-dopo">${poi.map((b) => `<li><span>${b.da}–${b.a}</span> ${esc(b.testo)}</li>`).join('')}</ul>` : '<p class="pl-vuoto">Niente in programma. Dimmi per esempio «palestra alle 9, poi lezione» o «piano di domani: dalle 10 alle 12 studio, poi pranzo».</p>'}
      <div class="pl-quadranti">${quadrante(l, 0, 'MATTINA · 0–12', lancetta)}${quadrante(l, 720, 'POMERIGGIO · 12–24', lancetta)}</div>
      ${l.length ? `<ol class="pl-lista piano">${l.map((b, i) => `<li><span class="pl-pallino" style="background:${COLORI[i % COLORI.length]}"></span><span class="n">${b.da}</span><span class="t">${esc(b.testo)}<small>fino alle ${b.a}</small></span>
        <button type="button" class="pl-mini" data-a="togli-blocco" data-g="${g}" data-id="${b.id}" aria-label="Togli">✕</button></li>`).join('')}</ol>` : ''}
      <form class="pl-aggiungi" data-form="blocco" data-g="${g}"><input name="da" type="time" required aria-label="Dalle" value="${ora(Math.min(23 * 60, Math.ceil((adessoMin() + 5) / 60) * 60))}"><input name="a" type="time" aria-label="Alle"><input name="t" maxlength="80" placeholder="› COSA" required autocomplete="off"><button type="submit">+</button></form>
      <div class="pl-nuovi">${globale(() => appNativa(), false) && l.some((b) => vistaPiano === 'domani' || minuti(b.da) > adessoMin()) ? '<button type="button" data-a="avvisi-piano">🔔 AVVISAMI A OGNI INIZIO</button>' : ''}${l.length ? `<button type="button" data-a="svuota-piano" data-g="${g}">🧹 SVUOTA</button>` : ''}</div>`;
  }

  // --- Soldi --------------------------------------------------------------------------------------------------------------------
  function grafico(s) {
    const giorni = Array.from({ length: s.giorni }, (_, i) => traGiorni(-(s.giorni - 1 - i)));
    const passo = s.giorni > 120 ? 7 : 1, punti = [];
    for (let i = 0; i < giorni.length; i += passo) {
      const pezzo = giorni.slice(i, i + passo);
      punti.push({ g: pezzo[0], u: pezzo.reduce((t, g) => t + (s.perGiorno[g]?.u || 0), 0), e: pezzo.reduce((t, g) => t + (s.perGiorno[g]?.e || 0), 0) });
    }
    const massimo = Math.max(1, ...punti.map((p) => Math.max(p.u, p.e))), L = 300, A = 110;
    const linea = (k) => punti.map((p, i) => `${((i / Math.max(1, punti.length - 1)) * L).toFixed(1)},${(A - (p[k] / massimo) * (A - 8) - 4).toFixed(1)}`).join(' ');
    return `<svg class="pl-grafico" viewBox="0 0 ${L} ${A + 14}" preserveAspectRatio="none" role="img" aria-label="Spesi ed entrate">
      <line x1="0" y1="${A}" x2="${L}" y2="${A}" class="asse"/><polyline points="${linea('u')}" class="spesi"/><polyline points="${linea('e')}" class="presi"/>
      <text x="0" y="${A + 12}">${esc(giornoAParole(punti[0]?.g))}</text><text x="${L}" y="${A + 12}" text-anchor="end">oggi</text><text x="2" y="10">${euro(massimo)}</text></svg>`;
  }
  function pannelloSoldi() {
    const s = statistiche(periodo), avanzo = s.presi - s.spesi;
    const ultime = [...D.soldi].sort((a, b) => b.quando - a.quando).slice(0, 12);
    const categorie = Object.entries(s.categorie).sort((a, b) => b[1] - a[1]), massimo = categorie[0]?.[1] || 1;
    return `<div class="pl-sotto">${[[7, '7 GIORNI'], [30, '30 GIORNI'], [91, '3 MESI'], [365, '1 ANNO']].map(([n, t]) => `<button type="button" data-periodo="${n}" class="${periodo === n ? 'on' : ''}">${t}</button>`).join('')}</div>
      <div class="pl-tessere">
        <div class="rosso"><small>SPESI</small><b>${euro(s.spesi)}</b></div><div class="verde"><small>ENTRATE</small><b>${euro(s.presi)}</b></div>
        <div><small>AVANZO</small><b class="${avanzo < 0 ? 'meno' : ''}">${avanzo >= 0 ? '+' : ''}${euro(avanzo)}</b></div><div><small>AL GIORNO</small><b>${euro(s.alGiorno)}</b></div>
        <div><small>RISPETTO A PRIMA</small><b>${s.confronto === null ? '—' : `spesi ${s.confronto > 0 ? '+' : ''}${s.confronto}%`}</b></div><div><small>GIORNO PIÙ CARO</small><b>${s.caro ? `${euro(s.caro[1].u)} · ${esc(giornoAParole(s.caro[0]))}` : '—'}</b></div>
        <div class="largo"><small>SEGNATI</small><b>${s.serie ? `da ${s.serie} giorni di fila` : 'oggi ancora niente'}</b><em>${s.primo ? `dal ${esc(giornoAParole(giorno(new Date(s.primo))))} · ${s.segnati} giorni · ${s.voci} voci` : 'segna la prima spesa qui sotto o a voce: «ho speso 5 euro al bar»'}</em></div>
      </div>
      ${grafico(s)}<div class="pl-legenda"><span class="rosso">● spesi</span><span class="verde">● entrate</span></div>
      ${categorie.length ? `<div class="pl-categorie">${categorie.map(([c, v]) => `<div><span>${esc(c)}</span><i style="width:${Math.round((v / massimo) * 100)}%"></i><b>${euro(v)}</b></div>`).join('')}</div>` : ''}
      <form class="pl-aggiungi soldi" data-form="soldi">
        <select name="tipo" aria-label="Tipo"><option value="uscita">− spesa</option><option value="entrata">+ entrata</option></select>
        <input name="importo" inputmode="decimal" placeholder="0,00" required aria-label="Importo" autocomplete="off">
        <select name="cat" aria-label="Categoria">${['', ...SCELTE_USCITA].map((c) => `<option value="${c}">${c || 'categoria…'}</option>`).join('')}</select>
        <input name="nota" maxlength="60" placeholder="› per cosa" autocomplete="off"><button type="submit">+</button></form>
      ${ultime.length ? `<ol class="pl-lista soldi">${ultime.map((v) => `<li class="${v.tipo}"><span class="n">${esc(giornoAParole(giorno(new Date(v.quando))))}</span>
        <span class="t">${esc(v.nota || v.categoria)}<small>${esc(v.categoria)}</small></span><b>${v.tipo === 'uscita' ? '−' : '+'}${euro(v.importo)}</b>
        <button type="button" class="pl-mini" data-a="togli-soldi" data-id="${v.id}" aria-label="Togli">✕</button></li>`).join('')}</ol>` : ''}`;
  }

  // --- La base: video brevi, compiti, anello, tempo sullo schermo ------------------------------------------------------------
  function disegnaBase() {
    if (!el) return;
    const t = tempo;
    q('#pl-brevi', el).textContent = t?.permesso ? `${t.brevi} min` : '—';
    q('#pl-brevi', el).classList.toggle('allarme', !!t?.permesso && t.brevi >= (D.guardiano.minuti || 10) * 3);
    q('#pl-totale', el).textContent = t?.permesso ? `${Math.floor(t.totale / 60)}h ${due(t.totale % 60)}` : globale(() => appNativa(), false) ? 'tocca' : '—';
    const top = t?.permesso ? t.app.slice(0, 3) : [], massimo = Math.max(1, ...top.map((a) => a.min));
    q('#pl-top', el).innerHTML = top.map((a) => `<span><em>${esc(a.nome.slice(0, 12).toUpperCase())}</em><small>${a.min >= 60 ? `${Math.floor(a.min / 60)}h${due(a.min % 60)}` : `${a.min}m`}</small><i style="width:${Math.round((a.min / massimo) * 100)}%"></i></span>`).join('');
  }
  function aggiornaTelefono() {
    const a = app();
    if (!a) { disegnaBase(); return; }
    try { stato = JSON.parse(a.statoPlancia(K()) || '{}'); } catch { stato = {}; }
    try { tempo = JSON.parse(a.tempoSchermo(K()) || '{}'); } catch { tempo = null; }
    orologio(); disegnaBase();
  }

  // --- Cercare le app (o chiedere a Morgana) ------------------------------------------------------------------------------
  function prendiApp() {
    const a = app();
    if (!a || (elencoApp && Date.now() - elencoQuando < 600000)) return;
    try { elencoApp = JSON.parse(a.appInstallate(K()) || '[]'); elencoQuando = Date.now(); } catch { elencoApp = []; }
  }
  function bloccataQui(pkg) { return regolaInCorso() && !(D.regola.permesse || []).includes(pkg); }
  function cercaApp() {
    const box = q('#pl-risultati', el), testo = normale(q('#pl-cerca', el).value);
    if (!testo) { box.hidden = true; return; }
    prendiApp();
    let righe = [];
    if (elencoApp) {
      righe = elencoApp.map((x) => [x, normale(x.nome)]).filter(([, n]) => n.includes(testo) || n.split(' ').some((p) => p.startsWith(testo)))
        .sort((a, b) => (a[1].startsWith(testo) ? 0 : 1) - (b[1].startsWith(testo) ? 0 : 1)).slice(0, 7)
        .map(([x]) => `<button type="button" data-a="apri-app" data-pkg="${esc(x.pkg)}"><img alt="" data-icona="${esc(x.pkg)}">${esc(x.nome)}${bloccataQui(x.pkg) ? ' <em>🔒</em>' : ''}</button>`);
    } else {
      const web = globale(() => APP_TELEFONO, {});
      righe = Object.entries(web).filter(([k]) => normale(k).includes(testo)).slice(0, 5).map(([k, u]) => `<a href="${esc(u)}" target="_blank" rel="noopener">🌐 ${esc(k)}</a>`);
    }
    righe.push(`<button type="button" data-a="chiedi" class="chiedi">💬 Chiedi a Morgana: «${esc(q('#pl-cerca', el).value.slice(0, 60))}»</button>`);
    box.innerHTML = righe.join('');
    box.hidden = false;
    box.querySelectorAll('img[data-icona]').forEach((img) => {
      const pkg = img.dataset.icona;
      if (!iconeApp.has(pkg)) { try { iconeApp.set(pkg, app()?.iconaApp(K(), pkg) || ''); } catch { iconeApp.set(pkg, ''); } }
      if (iconeApp.get(pkg)) img.src = iconeApp.get(pkg); else img.remove();
    });
  }
  function apriApp(pkg) {
    const a = app();
    if (!a) return;
    const perche = a.apriPacchetto(K(), pkg);
    if (perche) { avviso(perche, true); return; }
    q('#pl-cerca', el).value = ''; q('#pl-risultati', el).hidden = true;
  }
  function invioCerca() {
    const testo = q('#pl-cerca', el).value.trim();
    if (!testo) return;
    const prima = q('#pl-risultati [data-a="apri-app"]', el);
    if (prima && elencoApp?.some((x) => normale(x.nome) === normale(testo))) { apriApp(prima.dataset.pkg); return; }
    chiedi(testo);
  }
  function chiedi(testo) {
    q('#pl-cerca', el).value = ''; q('#pl-risultati', el).hidden = true; q('#pl-cerca', el).blur();
    eco('tu', testo);
    globale(() => { aggiungi('tu', testo); invia(testo); });
  }

  // --- La console: l'ultima cosa detta da Morgana, con i tasti (le risposte della Plancia e quelle vere) -------------------
  let domandaEco = '';
  const CHIUDI_CONSOLE = '<button type="button" class="pl-mini pl-via" data-a="chiudi-console" aria-label="Chiudi">✕</button>';
  function eco(tipo, testo) {
    if (!aperta()) return;
    const c = q('#pl-console', el);
    if (tipo === 'tu') { domandaEco = String(testo || ''); c.hidden = false; c.innerHTML = `${CHIUDI_CONSOLE}<p class="tu">› ${esc(domandaEco)}</p><p class="lei pensa">…</p>`; return; }
    if (tipo !== 'lei' && tipo !== 'avviso') return;
    c.hidden = false;
    c.innerHTML = `${CHIUDI_CONSOLE}${domandaEco ? `<p class="tu">› ${esc(domandaEco)}</p>` : ''}<p class="${tipo}">${esc(globale(() => testoPulito(testo), testo))}</p>`;
    domandaEco = '';
  }
  function rispondi(testo, tasti = [], domanda = '') {
    globale(() => { if (domanda) aggiungi('tu', domanda); aggiungi('lei', testo); });
    if (aperta()) {
      if (domanda) domandaEco = domanda;
      eco('lei', testo);
      if (tasti.length) {
        const box = document.createElement('div'); box.className = 'pl-chip';
        for (const [etichetta, fai] of tasti) { const b = document.createElement('button'); b.type = 'button'; b.textContent = etichetta; b.onclick = () => { box.remove(); fai(); }; box.appendChild(b); }
        q('#pl-console', el).appendChild(box);
      }
    }
    globale(() => parlaSola(testo));
  }
  function avviso(testo, forte = false) {
    const a = q('#pl-avviso', el);
    a.textContent = testo; a.hidden = false; a.classList.toggle('forte', forte);
    a.onclick = () => { a.hidden = true; };
    clearTimeout(avviso.t); avviso.t = setTimeout(() => { a.hidden = true; }, 9000);
  }

  // --- I tocchi -----------------------------------------------------------------------------------------------------------
  function clic(e) {
    const b = e.target.closest('button, [data-a], [data-chiudi]');
    if (!b || !el.contains(b)) return;
    const d = b.dataset;
    if (d.chiudi !== undefined) { q('#pl-foglio', el).hidden = true; return; }
    if (d.scheda) { cambia((x) => { x.scheda = d.scheda; }); return; }
    if (d.vista) { vista = d.vista; disegna(); return; }
    if (d.vpiano) { vistaPiano = d.vpiano; disegna(); return; }
    if (d.periodo) { periodo = +d.periodo; disegna(); return; }
    if (d.domanda) { const [t, f] = DOMANDE[+d.domanda]; const r = f(); rispondi(r.testo, r.tasti || [], t); return; }
    switch (b.id) {
      case 'pl-chat': chiudi(); return;
      case 'pl-mic': parla(); return;
      case 'pl-imp': impostazioni(); return;
      case 'pl-campana': chiudi(); globale(() => $('#agenda').click()); return;
      case 'pl-dx': schermoOggi(); return;
      case 'pl-sx': if (!tempo?.permesso) schermoOggi(); else cambia((x) => { x.scheda = 'compiti'; }); return;
      default:
    }
    switch (d.a) {
      case 'spunta': spunta(d.id); break;
      case 'domani': cambia((x) => { const c = x.compiti.find((y) => y.id === d.id); if (c) c.giorno = traGiorni(1); }); break;
      case 'togli': cambia((x) => { x.compiti = x.compiti.filter((y) => y.id !== d.id); }); break;
      case 'mattina': segnaMattina(+d.i); if (!regolaInCorso()) rispondi('Compiti del mattino finiti: adesso si apre tutto. Buona giornata!'); break;
      case 'ab': segnaAbitudine(d.id, +d.q); break;
      case 'togli-ab': if (confirm('Togliere questa abitudine e tutti i suoi numeri?')) cambia((x) => { x.abitudini = x.abitudini.filter((y) => y.id !== d.id); }); break;
      case 'nuova-ab': nuovaAbitudine(d.tipo); break;
      case 'vai-soldi': cambia((x) => { x.scheda = 'soldi'; }); break;
      case 'togli-blocco': cambia((x) => { x.piano[d.g] = (x.piano[d.g] || []).filter((y) => y.id !== d.id); }); break;
      case 'svuota-piano': if (confirm('Svuotare il piano di questo giorno?')) cambia((x) => { delete x.piano[d.g]; }); break;
      case 'avvisi-piano': avvisiPiano(); break;
      case 'togli-soldi': cambia((x) => { x.soldi = x.soldi.filter((y) => y.id !== d.id); }); break;
      case 'chiudi-console': q('#pl-console', el).hidden = true; break;
      case 'apri-app': apriApp(d.pkg); break;
      case 'chiedi': chiedi(q('#pl-cerca', el).value.trim()); break;
      case 'permesso-uso': app()?.permessoUso(K()); break;
      case 'permesso-sopra': app()?.permessoSopra(K()); break;
      case 'casa': app()?.scegliCasa(K(), d.si === '1'); break;
      case 'togli-mattina': cambia((x) => { x.regola.compiti.splice(+d.i, 1); x.regola.fatti = { giorno: '', quali: [] }; }); impostazioni(); break;
      default:
    }
  }
  function invio(e) {
    const f = e.target.closest('form[data-form]');
    if (!f) return;
    e.preventDefault();
    const v = Object.fromEntries(new FormData(f).entries());
    if (f.dataset.form === 'compito') {
      const g = trovaGiorno(v.t || '');
      if (aggiungiCompito(g.resto, g.giorno || v.g)) { vista = (g.giorno || v.g) === giorno() ? 'oggi' : (g.giorno || v.g) === traGiorni(1) ? 'domani' : 'dopo'; disegna(); q('[data-form="compito"] input', el)?.focus(); }
    } else if (f.dataset.form === 'blocco') {
      const da = minuti(v.da), a = v.a ? minuti(v.a) : da + 60;
      if (da >= 0 && v.t.trim()) mettiNelPiano(f.dataset.g, [{ da: ora(da), a: ora(Math.max(da + 5, Math.min(1440, a))), testo: v.t.trim().slice(0, 80) }]);
    } else if (f.dataset.form === 'soldi') {
      const importo = parseFloat(String(v.importo).replace(',', '.'));
      if (importo > 0) segnaSoldi(importo, v.tipo === 'entrata', v.nota, v.cat || '');
    } else if (f.dataset.form === 'nuova-ab') {
      const nome = String(v.nome || '').trim().slice(0, 30);
      if (!nome) return;
      cambia((x) => x.abitudini.push({ id: nuovoId(), nome: nome[0].toUpperCase() + nome.slice(1), unita: String(v.unita || '').trim().slice(0, 15), tipo: f.dataset.tipo,
        obiettivo: Math.max(0, parseFloat(String(v.obiettivo || '0').replace(',', '.')) || 0), passo: Math.max(0, parseFloat(String(v.passo || '0').replace(',', '.')) || 0),
        minimo: 0, inizio: giorno(), valori: {} }));
      q('#pl-foglio', el).hidden = true;
    } else if (f.dataset.form === 'mattina') {
      const t = String(v.t || '').trim().slice(0, 60);
      if (t) { cambia((x) => { x.regola.compiti.push(t); }); impostazioni(); }
    }
  }
  function cambio(e) {
    const t = e.target, d = t.dataset;
    if (t.name === 'tipo' && t.closest('[data-form="soldi"]')) {  // le categorie giuste per spese ed entrate
      const scelte = t.value === 'entrata' ? SCELTE_ENTRATA : SCELTE_USCITA;
      t.form.cat.innerHTML = ['', ...scelte].map((c) => `<option value="${c}">${c || 'categoria…'}</option>`).join('');
      return;
    }
    if (!d.imp) return;
    cambia((x) => {
      if (d.imp === 'sempre') x.sempre = t.checked;
      if (d.imp === 'guardiano') x.guardiano.attivo = t.checked;
      if (d.imp === 'minuti') x.guardiano.minuti = +t.value;
      if (d.imp === 'regola') x.regola.attiva = t.checked;
      if (d.imp === 'fino') x.regola.fino = t.value || '11:00';
      if (d.imp === 'valuta') x.valuta = t.value;
      if (d.imp === 'brevi' || d.imp === 'permessa') {
        const k = d.imp === 'brevi' ? 'guardiano' : 'regola', campo = d.imp === 'brevi' ? 'app' : 'permesse';
        let l = x[k][campo] || [];
        if (d.imp === 'brevi' && !l.length) l = predefiniteBrevi();
        x[k][campo] = t.checked ? [...new Set([...l, d.pkg])] : l.filter((p) => p !== d.pkg);
      }
    });
    if (d.imp === 'guardiano' || d.imp === 'regola') impostazioni();
  }

  // --- I fogli: nuova abitudine, impostazioni, tempo sullo schermo -----------------------------------------------------
  function foglio(titolo, html) {
    q('#pl-foglio-titolo', el).textContent = titolo;
    q('#pl-foglio-dentro', el).innerHTML = html;
    q('#pl-foglio', el).hidden = false;
  }
  function nuovaAbitudine(tipo) {
    const es = { sino: ['Palestra', '', ''], riduci: ['Caffè', 'tazze', '3'], aumenta: ['Acqua', 'bicchieri', '8'] }[tipo];
    foglio({ sino: 'Nuova abitudine (ogni giorno)', riduci: 'Da ridurre piano piano', aumenta: 'Contatore con obiettivo' }[tipo],
      `<form class="pl-modulo" data-form="nuova-ab" data-tipo="${tipo}">
        <label>Nome<input name="nome" required maxlength="30" placeholder="es. ${es[0]}"></label>
        ${tipo !== 'sino' ? `<label>Unità<input name="unita" maxlength="15" placeholder="es. ${es[1]}"></label>
        <label>${tipo === 'riduci' ? 'Al massimo, al giorno (adesso)' : 'Almeno, al giorno'}<input name="obiettivo" inputmode="decimal" placeholder="${es[2]}"></label>` : ''}
        ${tipo === 'riduci' ? '<label>Quanto in meno ogni settimana<input name="passo" inputmode="decimal" placeholder="0,5"></label>' : ''}
        <button type="submit">Aggiungi</button></form>
      <p class="pl-nota">${tipo === 'riduci' ? 'Come scalare una tazza alla volta: ogni settimana il limite scende un po\', senza strappi.' : 'Si segna con i tasti o a voce («ho bevuto due bicchieri d\'acqua»).'}</p>`);
  }
  const predefiniteBrevi = () => (elencoApp || []).map((x) => x.pkg).filter((p) => BREVI.includes(p));
  const BREVI = ['com.zhiliaoapp.musically', 'com.ss.android.ugc.trill', 'com.instagram.android', 'com.instagram.lite', 'com.google.android.youtube',
    'com.facebook.katana', 'com.facebook.lite', 'com.snapchat.android', 'com.reddit.frontpage', 'com.twitter.android'];
  function impostazioni() {
    carica();
    const a = app();
    if (a) { prendiApp(); try { stato = JSON.parse(a.statoPlancia(K()) || '{}'); } catch { /* app vecchia */ } }
    const g = D.guardiano, r = D.regola, elenco = elencoApp || [];
    const brevi = g.app?.length ? g.app : predefiniteBrevi();
    const spunte = (lista, imp) => elenco.map((x) => `<label class="pl-spuntina"><input type="checkbox" data-imp="${imp}" data-pkg="${esc(x.pkg)}" ${lista.includes(x.pkg) ? 'checked' : ''}>${esc(x.nome)}</label>`).join('');
    const permesso = a && !stato.uso ? '<button type="button" class="pl-largo" data-a="permesso-uso">🔓 Dai a Morgana l\'«accesso all\'utilizzo»</button><p class="pl-nota">Serve al tempo sullo schermo, al guardiano e alla regola del mattino: Android le dice quale app è davanti, mai cosa c\'è dentro.</p>' : '';
    const davanti = a && !stato.casa && !stato.sopra ? `<p class="pl-nota">${stato.amici ? 'Per riportarti alla Plancia da sola, Morgana deve essere la tua Home (qui sopra): se no ti manda una notifica.' : 'Per mettersi davanti da sola (chiamata e blocco) Morgana deve essere la Home, o avere «aprire le app da sola»: se no ti manda una notifica.'}</p>${stato.amici ? '' : '<button type="button" class="pl-largo" data-a="permesso-sopra">🪟 Permetti «aprire le app da sola»</button>'}` : '';
    foglio('⚙️ Plancia', `
      ${a ? `<section><h4>🏠 Al posto della Home</h4>
        <p class="pl-nota">${stato.casa ? 'Morgana è la tua Home: il tasto Home apre la Plancia.' : 'Il tasto Home apre la Plancia invece della schermata con le icone. Si torna indietro quando vuoi, da qui.'}</p>
        <button type="button" class="pl-largo" data-a="casa" data-si="${stato.casa ? '0' : '1'}">${stato.casa ? '↩️ Torna alla Home di prima' : '🏠 Usa la Plancia come Home'}</button></section>` : ''}
      <section><label class="pl-interruttore"><input type="checkbox" data-imp="sempre" ${D.sempre ? 'checked' : ''}> Apri Morgana sempre sulla Plancia</label></section>
      <section><h4>👀 Guardiano dei video brevi</h4>
        ${a ? `<label class="pl-interruttore"><input type="checkbox" data-imp="guardiano" ${g.attivo ? 'checked' : ''}> Chiamami se scorro troppo</label>
        <label class="pl-riga">Dopo <select data-imp="minuti">${[5, 10, 15, 20, 30, 45].map((n) => `<option value="${n}" ${g.minuti === n ? 'selected' : ''}>${n} minuti</option>`).join('')}</select> di fila</label>
        ${permesso}${g.attivo ? davanti : ''}
        <details><summary>Le app da tenere d'occhio (${brevi.length})</summary><div class="pl-spunte">${spunte(brevi, 'brevi')}</div></details>
        <p class="pl-nota">Morgana non vede quanti video scorri (servirebbe un permesso che legge lo schermo, e non lo usa): conta i minuti di fila su queste app.</p>`
        : '<p class="pl-nota">Funziona nell\'app Android di Morgana.</p>'}</section>
      <section><h4>☀️ Regola del mattino</h4>
        <label class="pl-interruttore"><input type="checkbox" data-imp="regola" ${r.attiva ? 'checked' : ''}> Prima i compiti del mattino, poi le altre app</label>
        <label class="pl-riga">Fino alle <input type="time" data-imp="fino" value="${esc(r.fino || '11:00')}"> (dopo, si apre tutto comunque)</label>
        <ol class="pl-lista mattina">${r.compiti.map((c, i) => `<li><span class="n">${due(i + 1)}</span><span class="t">${esc(c)}</span><button type="button" class="pl-mini" data-a="togli-mattina" data-i="${i}" aria-label="Togli">✕</button></li>`).join('')}</ol>
        <form class="pl-aggiungi" data-form="mattina"><input name="t" maxlength="60" placeholder="› AGGIUNGI UN COMPITO DEL MATTINO" autocomplete="off"><button type="submit">+</button></form>
        ${a ? `${r.attiva ? permesso + davanti : ''}<details><summary>App sempre permesse (${(r.permesse || []).length})</summary><div class="pl-spunte">${spunte(r.permesse || [], 'permessa')}</div></details>
        <p class="pl-nota">Telefono, impostazioni e Morgana restano sempre aperti.</p>` : '<p class="pl-nota">Nel browser blocca solo le app cercate dalla Plancia: il blocco vero c\'è nell\'app Android.</p>'}</section>
      <section><label class="pl-riga">Valuta <select data-imp="valuta">${['€', '$', '£', 'CHF'].map((v) => `<option ${D.valuta === v ? 'selected' : ''}>${v}</option>`).join('')}</select></label></section>`);
  }
  function schermoOggi() {
    const a = app();
    aggiornaTelefono();
    if (!a) { foglio('📱 Schermo di oggi', '<p class="pl-nota">Il tempo sullo schermo si vede nell\'app Android di Morgana.</p>'); return; }
    if (!tempo?.permesso) { foglio('📱 Schermo di oggi', '<p class="pl-nota">Per contare il tempo su ogni app (e i video brevi) Morgana ha bisogno dell\'«accesso all\'utilizzo»: Android le dice quale app è davanti, mai cosa c\'è dentro.</p><button type="button" class="pl-largo" data-a="permesso-uso">🔓 Dai l\'accesso</button>'); return; }
    const massimo = Math.max(1, ...tempo.app.map((x) => x.min));
    foglio('📱 Schermo di oggi', `<p class="pl-grande">${Math.floor(tempo.totale / 60)}h ${due(tempo.totale % 60)}<small> in tutto · video brevi ${tempo.brevi} min</small></p>
      <div class="pl-categorie">${tempo.app.map((x) => `<div class="${x.breve ? 'breve' : ''}"><span>${esc(x.nome)}</span><i style="width:${Math.round((x.min / massimo) * 100)}%"></i><b>${x.min >= 60 ? `${Math.floor(x.min / 60)}h ${due(x.min % 60)}` : `${x.min} min`}</b></div>`).join('')}</div>`);
  }
  function avvisiPiano() {
    const a = window.MorganaApp, g = vistaPiano === 'domani' ? traGiorni(1) : giorno();
    let messi = 0;
    for (const b of pianoDi(g)) {
      const quando = daGiorno(g).getTime() / 1000 + minuti(b.da) * 60;
      if (quando < Date.now() / 1000 + 30) continue;
      try { if (a.promemoria(K(), JSON.stringify({ testo: `▶ ${b.testo} (fino alle ${b.a})`, quando, ripeti: '', chiamata: false }))) messi++; } catch { /* app vecchia */ }
    }
    rispondi(messi ? `Fatto: ti avviso all'inizio di ${messi === 1 ? 'un\'attività' : `${messi} attività`} del piano.` : 'Non ci sono attività ancora da cominciare.');
  }

  // --- Per il cervello del telefono: lo strumento e il riassunto ----------------------------------------------------------
  function strumento(a = {}) {
    carica();
    const azione = String(a.azione || '');
    if (azione === 'compito') { const g = trovaGiorno(String(a.testo || '')); const c = aggiungiCompito(g.resto, /^\d{4}-\d{2}-\d{2}$/.test(a.giorno || '') ? a.giorno : g.giorno || giorno()); return c ? `Aggiunto: «${c.testo}» (${giornoAParole(c.giorno)}).` : 'Manca il compito.'; }
    if (azione === 'fatto') { const c = trovaCompito(String(a.testo || '')); if (!c) return 'Non trovo quel compito tra quelli aperti: chiedi quale.'; spunta(c.id, true); return `Segnato fatto: «${c.testo}».`; }
    if (azione === 'abitudine') { const r = abitudineDetta(`ho fatto ${a.quanto ? a.quanto + ' ' : ''}${a.nome || a.testo || ''}`) || abitudineDetta(`ho bevuto ${a.quanto || 1} ${a.nome || a.testo || ''}`); return r || 'Non so che abitudine sia: chiedi di aggiungerla dalla scheda Abitudini.'; }
    if (azione === 'spesa' || azione === 'entrata') { const v = segnaSoldi(+a.importo, azione === 'entrata', String(a.testo || a.categoria || ''), ''); return v ? `Segnato: ${azione === 'entrata' ? '+' : '−'}${euro(v.importo)} (${v.categoria}).` : 'Manca l\'importo.'; }
    if (azione === 'piano') { const g = /^\d{4}-\d{2}-\d{2}$/.test(a.giorno || '') ? a.giorno : giorno(); const b = leggiPiano(String(a.testo || ''), g, g === giorno() ? Math.ceil((adessoMin() + 5) / 60) * 60 : 540); if (!b.length) return 'Non capisco il piano: scrivilo come «09:00-10:00 Palestra; 10:00-11:00 Lezione».'; mettiNelPiano(g, b); return `Piano di ${giornoAParole(g)}: ${b.map((x) => `${x.da}–${x.a} ${x.testo}`).join(', ')}.`; }
    return riassunto() || 'La Plancia è vuota.';
  }
  function riassunto() {
    carica();
    const aperti = compitiDi('oggi').filter((c) => !c.fatto), [f, t] = contaOggi(), piano = pianoDi(), parti = [];
    if (t) parti.push(`compiti di oggi ${f}/${t}${aperti.length ? ` (da fare: ${aperti.slice(0, 5).map((c) => c.testo).join(', ')})` : ''}`);
    const domani = compitiDi('domani').filter((c) => !c.fatto);
    if (domani.length) parti.push(`domani: ${domani.slice(0, 4).map((c) => c.testo).join(', ')}`);
    if (piano.length) parti.push(`piano di oggi: ${piano.slice(0, 6).map((b) => `${b.da}–${b.a} ${b.testo}`).join(', ')}`);
    const ab = D.abitudini.filter((a) => a.valori[giorno()] !== undefined || a.tipo !== 'conta').slice(0, 5).map((a) => `${a.nome} ${valoreAParole(a)}`);
    if (ab.length) parti.push(`abitudini: ${ab.join(', ')}`);
    const spesi = totaleGiorno();
    if (spesi) parti.push(`spesi oggi ${euro(spesi)}`);
    if (regolaInCorso()) { const [mf, mt] = contaMattina(); parti.push(`regola del mattino in corso (${mf}/${mt})`); }
    return parti.join('; ');
  }

  // --- Dall'app: Home, indietro, blocco -------------------------------------------------------------------------------------
  function blocco(motivo) {
    apri();
    avviso(/^☀|^🔒/.test(motivo) ? motivo : `🔒 ${motivo}`, true);
    if (Date.now() - (blocco.ultima || 0) > 120000) { blocco.ultima = Date.now(); globale(() => parlaSola('Prima i compiti del mattino, poi si apre tutto.')); }
  }
  function indietro() {
    if (aperta()) {
      if (!q('#pl-foglio', el).hidden) { q('#pl-foglio', el).hidden = true; return; }
      if (!q('#pl-risultati', el).hidden) { q('#pl-cerca', el).value = ''; q('#pl-risultati', el).hidden = true; return; }
      return;
    }
    // dalla chat (o da un foglio): si chiude quello che c'è sopra, poi la Plancia
    for (const s of ['#cassetto', '#foglio', '#seleziona']) { const x = q(s); if (x && !x.hidden) { x.hidden = true; return; } }
    if (globale(() => vivoAperto, false)) { globale(() => chiudiVivo()); return; }
    apri();
  }

  // A riposo (☰ → 💤): si spegne quello che lavora da solo e spariscono i tasti; i dati restano sul telefono
  let spenta = false;
  function spegni() {
    if (D.sempre || D.guardiano.attivo || D.regola.attiva) cambia((d) => { d.sempre = d.guardiano.attivo = d.regola.attiva = false; });
    const a = app();
    try { if (a && JSON.parse(a.statoPlancia(K()) || '{}').casa) a.scegliCasa(K(), false); } catch { /* app vecchia */ }
    chiudi(); spenta = true; el?.remove(); stile.remove();
    for (const s of ['#apri-plancia', '#menu-plancia']) q(s)?.remove();
    window.plancia = undefined;
  }

  // --- Avvio --------------------------------------------------------------------------------------------------------------
  carica();
  // lo stile subito (anche nella versione piccola: lì arriva la chiamata del guardiano)
  const stile = document.createElement('style');
  stile.textContent = css();
  document.head.appendChild(stile);
  if (!PICCOLA) {
    // il tasto per aprirla, nella testata della chat
    const agenda = q('#agenda');
    if (agenda) {
      const b = document.createElement('button');
      b.className = 'icona'; b.id = 'apri-plancia'; b.type = 'button'; b.setAttribute('aria-label', 'Plancia');
      b.innerHTML = '<svg class="i" viewBox="0 0 24 24"><circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="4"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3"/></svg>';
      b.addEventListener('click', apri);
      agenda.before(b);
    }
    const voce = q('#cassetto [data-apri="agenda"]');
    if (voce) {
      const m = document.createElement('button');
      m.className = 'voce'; m.id = 'menu-plancia'; m.type = 'button'; m.innerHTML = '<span class="e">🛰️</span>Plancia';
      m.addEventListener('click', apri);
      voce.before(m);
    }
    const parametri = new URLSearchParams(location.search);
    if (parametri.get('casa') === '1' || D.sempre) apri();
    setInterval(() => { if (aperta() && !document.hidden) { orologio(); if (new Date().getSeconds() < 6) disegnaRegola(); } }, 5000);
    setInterval(() => { if (aperta() && !document.hidden) { aggiornaTelefono(); disegna(); } }, 60000);
    addEventListener('morgana-app', () => { if (spenta) return; carica(); if (D.sempre && !aperta()) apri(); if (aperta()) { disegna(); aggiornaTelefono(); } });
    addEventListener('online', orologio); addEventListener('offline', orologio);
  }

  window.plancia = {
    apri, chiudi, indietro, blocco, capisci, strumento, riassunto, eco, spegni,
    casa() { apri(); },
    ritorno() { carica(); if (aperta()) { aggiornaTelefono(); disegna(); if (!q('#pl-foglio', el).hidden && q('#pl-foglio-titolo', el).textContent.startsWith('⚙️')) impostazioni(); } },
    aperta,
    // per le prove
    _prove: { leggiPiano, trovaGiorno, capisci, dati: () => D, azzera: () => { D = vuoti(); salva(); }, statistiche, obiettivoDi, regolaInCorso },
  };

  // --- L'aspetto (con i colori del tema di Morgana) -----------------------------------------------------------------------
  function css() {
    return `
  #plancia { position: fixed; inset: 0; z-index: 38; display: flex; flex-direction: column; gap: 8px; overflow-x: hidden; overflow-y: auto;
    padding: calc(var(--alto) + 10px) 14px calc(var(--basso) + 10px); color: var(--scritta);
    background: radial-gradient(ellipse 90% 45% at 50% 0%, rgba(var(--rgb-primario), .22), transparent 70%),
      radial-gradient(ellipse 70% 40% at 50% 100%, rgba(var(--rgb-accento), .12), transparent 70%), var(--sfondo);
    --mono: ui-monospace, "Roboto Mono", "Cascadia Mono", Consolas, monospace; font-family: var(--mono); }
  #plancia::before { content: ""; position: absolute; inset: 0; pointer-events: none; opacity: .05;
    background: repeating-linear-gradient(0deg, #fff 0 1px, transparent 1px 3px); }
  #plancia[hidden], #plancia [hidden] { display: none !important; }
  #plancia > * { flex-shrink: 0; }
  #plancia > .pl-pannello { flex-shrink: 1; }
  :where(#plancia) button { font: inherit; color: inherit; cursor: pointer; }
  .pl-testa { display: grid; grid-template-columns: auto 1fr auto; align-items: center; gap: 10px; }
  .pl-ora { font-size: clamp(46px, 15vw, 64px); line-height: 1; letter-spacing: 1px; font-weight: 800;
    background: var(--sfumato); -webkit-background-clip: text; background-clip: text; color: transparent;
    filter: drop-shadow(0 0 12px rgba(var(--rgb-rosa), .35)); }
  .pl-campana { justify-self: center; position: relative; display: flex; flex-direction: column; align-items: center; gap: 2px;
    background: none; border: 0; padding: 4px; color: var(--rosa); }
  .pl-campana .i { width: 30px; height: 30px; filter: drop-shadow(0 0 6px rgba(var(--rgb-rosa), .6)); }
  .pl-campana i { position: absolute; top: 0; right: -2px; min-width: 17px; height: 17px; border-radius: 4px; font: 700 11px/17px var(--mono);
    background: #facc15; color: #111; font-style: normal; }
  .pl-campana small { font-size: 11px; color: var(--scritta-tenue); }
  .pl-data { text-align: right; display: flex; flex-direction: column; line-height: 1.25; }
  .pl-data b { color: var(--accento); font-size: 15px; letter-spacing: 2px; }
  .pl-data span { font-size: 13px; letter-spacing: 1px; }
  .pl-data small { font-size: 10.5px; color: var(--accento); letter-spacing: 1px; opacity: .85; }
  .pl-data small.off { color: #fb7185; }
  .pl-codice { height: 10px; opacity: .55; background: repeating-linear-gradient(90deg, var(--rosa) 0 2px, transparent 2px 4px, var(--rosa) 4px 5px, transparent 5px 8px, var(--lilla) 8px 11px, transparent 11px 13px); }
  .pl-avviso { position: fixed; z-index: 4; top: calc(var(--alto) + 8px); left: 14px; right: 14px; max-width: 680px; margin: 0 auto; padding: 10px 12px; border-radius: 10px;
    border: 1px solid rgba(var(--rgb-accento), .6); background: var(--carta); box-shadow: 0 8px 30px rgba(0, 0, 0, .6); font-size: 14px; font-family: Roboto, system-ui, sans-serif;
    animation: plScende .25s ease-out both; }
  .pl-avviso.forte { border-color: #fb7185; background: linear-gradient(rgba(251, 113, 133, .16), rgba(251, 113, 133, .16)), var(--carta); }
  @keyframes plScende { from { transform: translateY(-12px); opacity: 0; } }
  .pl-regola { border: 1px solid #facc15; border-radius: 12px; padding: 8px 10px; background: rgba(250, 204, 21, .07); display: flex; flex-direction: column; gap: 6px; flex: none; }
  .pl-regola-testa { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; white-space: nowrap; }
  .pl-regola b { color: #facc15; font-size: 13px; letter-spacing: 1px; }
  .pl-regola small { color: var(--scritta-tenue); font-size: 12px; }
  .pl-progresso { height: 6px; border-radius: 3px; background: rgba(255, 255, 255, .08); overflow: hidden; }
  .pl-progresso i { display: block; height: 100%; background: #facc15; transition: width .3s; }
  .pl-progresso.puntini { height: 4px; background: repeating-linear-gradient(90deg, rgba(var(--rgb-accento), .25) 0 4px, transparent 4px 7px); }
  .pl-progresso.puntini i { background: var(--accento); box-shadow: 0 0 8px var(--accento); }
  .pl-chip { display: flex; flex-wrap: wrap; gap: 6px; }
  .pl-chip button { border: 1px solid var(--linea); background: rgba(255, 255, 255, .04); border-radius: 999px; padding: 6px 11px; font-size: 12.5px; font-family: Roboto, system-ui, sans-serif; }
  .pl-chip button.on { border-color: #4ade80; color: #4ade80; }
  .pl-chip.riga { flex-wrap: nowrap; overflow-x: auto; scrollbar-width: none; }
  .pl-chip.riga button { flex: none; white-space: nowrap; }
  .pl-cerca { display: flex; align-items: center; gap: 0; border: 1px solid rgba(var(--rgb-rosa), .55); border-radius: 10px; overflow: hidden; background: rgba(0, 0, 0, .25); }
  .pl-cerca .i { width: 44px; height: 40px; padding: 10px; background: rgba(var(--rgb-rosa), .85); color: #111; flex: none; }
  .pl-cerca input { flex: 1; min-width: 0; background: none; border: 0; outline: 0; color: var(--scritta); padding: 10px 12px; font: 14px var(--mono); letter-spacing: .5px; }
  .pl-cerca input::placeholder { color: var(--scritta-tenue); }
  .pl-cursore { width: 34px; height: 8px; margin-right: 10px; background: var(--accento); opacity: .7; animation: plLampeggia 1.2s steps(2) infinite; }
  @keyframes plLampeggia { 50% { opacity: 0; } }
  .pl-risultati { display: flex; flex-direction: column; border: 1px solid var(--linea); border-radius: 10px; background: var(--carta); overflow: hidden; max-height: 46vh; overflow-y: auto; flex: none; }
  .pl-risultati > * { display: flex; align-items: center; gap: 10px; padding: 10px 12px; background: none; border: 0; border-bottom: 1px solid var(--linea); text-align: left; text-decoration: none; color: var(--scritta); font-family: Roboto, system-ui, sans-serif; font-size: 15px; }
  .pl-risultati img { width: 28px; height: 28px; border-radius: 7px; }
  .pl-risultati em { margin-left: auto; font-style: normal; }
  .pl-risultati .chiedi { color: var(--accento); font-size: 13.5px; }
  .pl-schede { display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; }
  .pl-schede button, .pl-sotto button { border: 1px solid var(--linea); background: rgba(255, 255, 255, .03); padding: 8px 2px; font-size: 11.5px; letter-spacing: 1px;
    clip-path: polygon(0 0, calc(100% - 8px) 0, 100% 8px, 100% 100%, 0 100%); }
  .pl-schede button.on { background: var(--accento); color: #0b0b10; border-color: var(--accento); font-weight: 700; box-shadow: 0 0 14px rgba(var(--rgb-accento), .45); }
  .pl-pannello { flex: 1; min-height: 190px; overflow-y: auto; border: 1px solid var(--linea); border-radius: 12px; padding: 10px; background: rgba(0, 0, 0, .18);
    display: flex; flex-direction: column; gap: 10px; scrollbar-width: thin; }
  .pl-pannello > * { flex-shrink: 0; }
  .pl-sotto { display: flex; gap: 6px; }
  .pl-sotto button { flex: 1; font-size: 11px; }
  .pl-sotto button b { color: var(--accento); margin-left: 3px; }
  .pl-sotto button.on { border-color: var(--rosa); color: var(--rosa); }
  .pl-lista { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
  .pl-lista li { display: flex; align-items: center; gap: 10px; padding: 9px 2px; border-bottom: 1px dashed var(--linea); }
  .pl-lista .n { color: var(--scritta-tenue); font-size: 12px; min-width: 22px; }
  .pl-lista .t { flex: 1; min-width: 0; font-family: Roboto, system-ui, sans-serif; font-size: 15px; overflow-wrap: anywhere; }
  .pl-lista .t small { display: block; font-size: 11.5px; color: var(--scritta-tenue); }
  .pl-lista li.fatto .t { text-decoration: line-through; opacity: .5; }
  .pl-spunta { width: 26px; height: 26px; flex: none; border-radius: 50%; border: 2px solid var(--accento); background: none; color: #0b0b10; font-size: 14px; font-weight: 800; padding: 0; }
  li.fatto .pl-spunta { background: #4ade80; border-color: #4ade80; }
  .pl-mini { background: none; border: 0; color: var(--scritta-tenue); font-size: 15px; min-width: 38px; min-height: 38px; margin: -4px 0; padding: 4px 6px; flex: none; }
  .pl-vuoto { margin: 4px 2px; color: var(--scritta-tenue); font-family: Roboto, system-ui, sans-serif; font-size: 14px; }
  .pl-aggiungi { display: flex; gap: 6px; align-items: stretch; }
  .pl-aggiungi input, .pl-modulo input, :where(#plancia) select, :where(#plancia) input[type=time] { min-width: 0; background: rgba(0, 0, 0, .3); border: 1px solid var(--linea); border-radius: 8px;
    color: var(--scritta); padding: 9px 10px; font: 14px var(--mono); color-scheme: dark; }
  .pl-aggiungi input[name=t], .pl-aggiungi input[name=nota] { flex: 1; }
  .pl-aggiungi select { flex: none; max-width: 112px; padding: 9px 4px; }
  .pl-aggiungi.soldi { flex-wrap: wrap; }
  .pl-aggiungi.soldi input[name=importo] { width: 88px; }
  .pl-aggiungi button, .pl-modulo button { flex: none; min-width: 42px; border: 1px solid var(--accento); background: rgba(var(--rgb-accento), .12); color: var(--accento); border-radius: 8px; font-size: 18px; font-weight: 700; }
  .pl-settimana { display: grid; grid-template-columns: repeat(7, 1fr); gap: 4px; text-align: center; font-size: 10.5px; color: var(--scritta-tenue); }
  .pl-settimana span { display: flex; flex-direction: column; align-items: center; gap: 3px; }
  .pl-settimana i { width: 28px; height: 28px; border: 1.5px solid var(--linea); display: flex; align-items: center; justify-content: center; font-style: normal; font-weight: 800; }
  .pl-settimana .ok i { border-color: #4ade80; color: #4ade80; box-shadow: 0 0 8px rgba(74, 222, 128, .35); }
  .pl-settimana .oggi { color: var(--rosa); }
  .pl-settimana .oggi i { border-color: var(--rosa); }
  .pl-settimana .futuro i { opacity: .35; }
  .pl-ab { border: 1px solid var(--linea); border-radius: 12px; padding: 10px 12px; display: flex; flex-direction: column; gap: 7px; background: rgba(255, 255, 255, .025); }
  .pl-ab header { display: flex; align-items: baseline; gap: 8px; }
  .pl-ab header b { font-family: Roboto, system-ui, sans-serif; font-size: 17px; flex: 1; }
  .pl-valore { color: #4ade80; font-size: 22px; font-weight: 800; }
  .pl-valore small { color: var(--scritta-tenue); font-size: 12px; font-weight: 400; }
  .pl-valore.troppo { color: #fb7185; }
  .pl-tipo { font-size: 10.5px; letter-spacing: 1.5px; color: var(--scritta-tenue); }
  .pl-tasti-ab { display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; }
  .pl-ab.sino .pl-tasti-ab { grid-template-columns: 1fr; }
  .pl-tasti-ab button { border: 1px solid var(--linea); background: none; border-radius: 6px; padding: 7px 0; font: 15px Roboto, system-ui, sans-serif; }
  .pl-tasti-ab button.on { border-color: #4ade80; color: #4ade80; }
  .pl-barre { display: grid; grid-template-columns: repeat(7, 1fr); gap: 6px; height: 64px; align-items: end; }
  .pl-barre span { display: flex; flex-direction: column; align-items: center; justify-content: flex-end; height: 100%; gap: 2px; }
  .pl-barre i { width: 70%; background: linear-gradient(var(--accento), rgba(var(--rgb-accento), .3)); border-radius: 2px; min-height: 2px; }
  .pl-barre .no i { background: linear-gradient(#fb7185, rgba(251, 113, 133, .3)); }
  .pl-barre .oggi i { box-shadow: 0 0 10px var(--accento); }
  .pl-barre small, .pl-barre em { font-size: 9.5px; color: var(--scritta-tenue); font-style: normal; }
  .pl-sottotitolo { font-size: 11px; color: var(--scritta-tenue); }
  .pl-ab.soldi { cursor: pointer; border-color: rgba(251, 113, 133, .35); }
  .pl-ab.soldi .pl-valore { color: #fb7185; }
  .pl-nuovi { display: flex; gap: 6px; flex-wrap: wrap; }
  .pl-nuovi button { flex: 1; border: 1px solid var(--accento); background: none; color: var(--accento); border-radius: 6px; padding: 9px 4px; font-size: 11.5px; letter-spacing: .5px; }
  .pl-adesso { margin: 0; font-family: Roboto, system-ui, sans-serif; font-size: 15px; }
  .pl-adesso small { font-family: var(--mono); color: var(--rosa); letter-spacing: 1.5px; font-size: 11px; margin-right: 6px; }
  .pl-adesso em { color: var(--scritta-tenue); font-style: normal; font-size: 13px; }
  .pl-dopo { margin: 0; padding-left: 4px; list-style: none; font-family: Roboto, system-ui, sans-serif; font-size: 14px; display: flex; flex-direction: column; gap: 4px; }
  .pl-dopo span { font-family: var(--mono); color: var(--accento); font-size: 12.5px; margin-right: 6px; }
  .pl-quadranti { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
  .pl-quadrante { margin: 0; text-align: center; }
  .pl-quadrante svg { width: 100%; max-width: 170px; }
  .pl-quadrante .fondo { fill: rgba(255, 255, 255, .03); stroke: var(--linea); }
  .pl-quadrante .tacche line { stroke: var(--scritta-tenue); stroke-width: 1; }
  .pl-quadrante .ago { stroke: #fff; stroke-width: 2; stroke-linecap: round; filter: drop-shadow(0 0 3px var(--rosa)); }
  .pl-quadrante .centro { fill: var(--rosa); }
  .pl-quadrante figcaption { font-size: 10px; letter-spacing: 1px; color: var(--scritta-tenue); }
  .pl-pallino { width: 10px; height: 10px; border-radius: 50%; flex: none; }
  .pl-lista.piano .n { color: var(--accento); min-width: 44px; }
  .pl-aggiungi input[type=time] { width: 92px; padding: 9px 4px; }
  .pl-tessere { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
  .pl-tessere div { border: 1px solid var(--linea); border-radius: 8px; padding: 8px 10px; display: flex; flex-direction: column; gap: 2px; clip-path: polygon(0 0, calc(100% - 10px) 0, 100% 10px, 100% 100%, 0 100%); }
  .pl-tessere small { font-size: 10px; letter-spacing: 1px; color: var(--scritta-tenue); }
  .pl-tessere b { font-size: 15px; }
  .pl-tessere em { font-size: 10.5px; color: var(--accento); font-style: normal; }
  .pl-tessere .rosso { border-color: rgba(251, 113, 133, .7); } .pl-tessere .rosso b { color: #fb7185; font-size: 20px; }
  .pl-tessere .verde b { color: #4ade80; font-size: 20px; }
  .pl-tessere b.meno { color: #fb7185; }
  .pl-tessere .largo { grid-column: span 2; }
  .pl-grafico { width: 100%; height: 130px; }
  .pl-grafico .asse { stroke: var(--linea); }
  .pl-grafico polyline { fill: none; stroke-width: 2; vector-effect: non-scaling-stroke; }
  .pl-grafico .spesi { stroke: #fb7185; } .pl-grafico .presi { stroke: #4ade80; }
  .pl-grafico text { fill: var(--scritta-tenue); font-size: 9px; font-family: var(--mono); }
  .pl-legenda { display: flex; gap: 14px; font-size: 11px; } .pl-legenda .rosso { color: #fb7185; } .pl-legenda .verde { color: #4ade80; }
  .pl-categorie { display: flex; flex-direction: column; gap: 6px; }
  .pl-categorie div { display: grid; grid-template-columns: 100px 1fr auto; align-items: center; gap: 8px; font-size: 12.5px; }
  .pl-categorie span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-family: Roboto, system-ui, sans-serif; }
  .pl-categorie i { height: 6px; border-radius: 3px; background: var(--rosa); min-width: 3px; }
  .pl-categorie .breve i { background: #fb7185; }
  .pl-lista.soldi b { font-size: 13.5px; } .pl-lista.soldi .uscita b { color: #fb7185; } .pl-lista.soldi .entrata b { color: #4ade80; }
  .pl-lista.soldi .n { min-width: 64px; font-size: 11px; }
  .pl-console { position: relative; border-left: 2px solid var(--accento); padding: 6px 30px 6px 10px; background: rgba(var(--rgb-accento), .06); border-radius: 0 10px 10px 0;
    font-family: Roboto, system-ui, sans-serif; font-size: 14px; max-height: 24vh; overflow-y: auto; display: flex; flex-direction: column; gap: 6px; flex: none; }
  .pl-console[hidden] { display: none; }
  .pl-via { position: absolute; top: 2px; right: 2px; }
  .pl-console p { margin: 0; white-space: pre-wrap; }
  .pl-console .tu { color: var(--scritta-tenue); font-family: var(--mono); font-size: 12.5px; }
  .pl-console .avviso { color: #facc15; }
  .pl-console .pensa { animation: plLampeggia 1s steps(2) infinite; }
  .pl-domande { display: flex; gap: 6px; overflow-x: auto; scrollbar-width: none; flex: none; }
  .pl-domande button { flex: none; border: 1px solid var(--linea); background: rgba(255, 255, 255, .04); border-radius: 999px; padding: 7px 12px; font: 12.5px Roboto, system-ui, sans-serif; white-space: nowrap; }
  .pl-base { display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; gap: 8px; flex: none; }
  .pl-colonna { background: none; border: 0; display: flex; flex-direction: column; align-items: flex-start; text-align: left; padding: 0; gap: 0; min-width: 0; }
  .pl-colonna.destra { align-items: stretch; }
  .pl-colonna small { font-size: 9.5px; letter-spacing: 1.2px; color: var(--scritta-tenue); }
  .pl-colonna b { font-size: 21px; color: var(--rosa); line-height: 1.15; margin-bottom: 3px; }
  .pl-colonna b.allarme { color: #fb7185; text-shadow: 0 0 10px #fb7185; }
  .pl-colonna.destra b { text-align: right; }
  #pl-top span { display: grid; grid-template-columns: 1fr auto; font-size: 9.5px; gap: 0 6px; }
  #pl-top em { font-style: normal; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; color: var(--scritta-tenue); }
  #pl-top i { grid-column: span 2; height: 3px; background: var(--rosa); border-radius: 2px; margin: 1px 0 3px; }
  .pl-anello { position: relative; width: 96px; height: 96px; border-radius: 50%; border: 0; background: radial-gradient(circle, rgba(var(--rgb-accento), .18), transparent 65%); display: grid; place-items: center; padding: 0; }
  .pl-anello i { position: absolute; inset: 0; border-radius: 50%; border: 2px solid var(--accento); box-shadow: 0 0 16px rgba(var(--rgb-accento), .55), inset 0 0 12px rgba(var(--rgb-accento), .35); }
  .pl-anello i:nth-child(2) { inset: 10px; border-style: dashed; border-color: var(--lilla); animation: plGira 14s linear infinite; box-shadow: none; }
  .pl-anello i:nth-child(3) { inset: 21px; border-width: 3px; border-color: transparent var(--rosa) transparent var(--rosa); animation: plGira 6s linear infinite reverse; box-shadow: none; }
  .pl-anello .i { width: 26px; height: 26px; color: var(--accento); filter: drop-shadow(0 0 6px var(--accento)); }
  @keyframes plGira { to { transform: rotate(360deg); } }
  body[data-stato="ascolto"] .pl-anello i:first-child { animation: plRespira 1s ease-in-out infinite; border-color: var(--rosa); }
  body[data-stato="pensa"] .pl-anello i:nth-child(2) { animation-duration: 1.6s; }
  body[data-stato="parla"] .pl-anello i:first-child { animation: plRespira .6s ease-in-out infinite; }
  @keyframes plRespira { 50% { transform: scale(1.08); box-shadow: 0 0 28px rgba(var(--rgb-rosa), .8); } }
  .pl-tasti { display: grid; grid-template-columns: 1fr 1fr auto; gap: 6px; flex: none; }
  .pl-tasti button { border: 1px solid var(--linea); background: rgba(255, 255, 255, .04); border-radius: 8px; padding: 9px 12px; font-size: 12.5px; letter-spacing: 1px; }
  .pl-foglio { position: fixed; inset: 0; z-index: 5; display: flex; align-items: flex-end; }
  .pl-foglio[hidden] { display: none; }
  .pl-foglio-sfondo { position: absolute; inset: 0; background: rgba(0, 0, 0, .55); }
  .pl-foglio-corpo { position: relative; width: 100%; max-height: 86vh; overflow-y: auto; background: var(--carta); border-top: 1px solid var(--accento);
    border-radius: 16px 16px 0 0; padding: 12px 16px calc(var(--basso) + 18px); display: flex; flex-direction: column; gap: 12px; font-family: Roboto, system-ui, sans-serif; }
  .pl-foglio-corpo header { display: flex; justify-content: space-between; align-items: center; font-size: 16px; }
  .pl-foglio-corpo header button { background: none; border: 0; font-size: 18px; }
  .pl-foglio-corpo section { display: flex; flex-direction: column; gap: 8px; padding-bottom: 12px; border-bottom: 1px solid var(--linea); }
  .pl-foglio-corpo h4 { margin: 0; font-size: 15px; color: var(--accento); }
  .pl-nota { margin: 0; font-size: 13px; color: var(--scritta-tenue); }
  .pl-largo { border: 1px solid var(--accento); background: rgba(var(--rgb-accento), .1); color: var(--accento); border-radius: 10px; padding: 11px; font-size: 14.5px; }
  .pl-interruttore, .pl-riga, .pl-spuntina { display: flex; align-items: center; gap: 10px; font-size: 14.5px; }
  .pl-interruttore input, .pl-spuntina input { width: 20px; height: 20px; accent-color: var(--accento); }
  .pl-spunte { display: grid; grid-template-columns: 1fr 1fr; gap: 6px 10px; max-height: 40vh; overflow-y: auto; padding-top: 6px; }
  .pl-spuntina { font-size: 13px; }
  .pl-foglio-corpo details summary { cursor: pointer; color: var(--accento); font-size: 14px; }
  .pl-modulo { display: flex; flex-direction: column; gap: 10px; }
  .pl-modulo label { display: flex; flex-direction: column; gap: 4px; font-size: 13px; color: var(--scritta-tenue); }
  .pl-modulo button { padding: 11px; font-size: 15px; }
  .pl-grande { margin: 0; font: 800 34px var(--mono); color: var(--rosa); }
  .pl-grande small { font: 13px Roboto, system-ui, sans-serif; color: var(--scritta-tenue); }
  @media (max-height: 700px) { .pl-ora { font-size: 42px; } .pl-anello { width: 78px; height: 78px; } .pl-domande { display: none; } }
  @media (min-width: 720px) { #plancia { padding-left: max(14px, calc(50vw - 340px)); padding-right: max(14px, calc(50vw - 340px)); } }
  /* la chiamata del guardiano: l'anello rosso */
  #chiamata.guardiano #ch-nucleo { filter: hue-rotate(70deg) saturate(1.5); }
  #chiamata.guardiano #ch-titolo { color: #fb7185; letter-spacing: 2px; }
  `;
  }
})();
