// Le chat passate: ogni conversazione resta sul telefono con il suo titolo. Si sfogliano e si cercano da ☰ → 💬 Le tue chat, si
// riaprono con un tocco e si continua da dove si era rimasti: la Morgana del telefono e quella del PC ricevono i messaggi di
// quella chat, non gli ultimi detti altrove. «Nuova chat» comincia davvero da capo. Solo testo, e niente esce da qui e dal PC.
// Salvate così: «chat» è l'indice, «chat_c…» gli scambi di una chat { s: inizio, t: fine, d: domanda, r: risposta, u: cosa mostrava },
// «chat_ora» la chat in corso, «chat_tolte» i momenti cancellati (perché non tornino dal PC).
(() => {
  const PAUSA = 3600, RIPRESA = 1800, A_VISTA = 6 * 3600;      // dopo quanto silenzio comincia un'altra chat
  const QUANTE = 200, SPAZIO = 1200000, A_SCHERMO = 40;
  const q = (s) => document.querySelector(s), piccola = () => modo === 'piccola';
  const ora = () => Math.floor(Date.now() / 100) / 10;  // (i decimi bastano a distinguere due domande vicine)
  const nuovoId = () => 'c' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
  const corto = (t, n) => { t = String(t || '').replace(/\s+/g, ' ').trim(); if (t.length <= n) return t; const x = t.slice(0, n); return x.slice(0, Math.max(x.lastIndexOf(' '), n * 0.6)).replace(/[\s,;:.]+$/, '') + '…'; };
  const piatto = (t) => normalizza(t).normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  const senzaSegno = (t) => String(t || '').replace(/^(?:🎙️|📷)\s*/u, '');
  const crea = (tag, classe = '', testo = '') => { const e = document.createElement(tag); if (classe) e.className = classe; if (testo) e.textContent = testo; if (tag === 'button') e.type = 'button'; return e; };

  // --- Dove stanno ---------------------------------------------------------------------------------------------------------
  const indice = () => { const v = leggiL('chat', []); return Array.isArray(v) ? v : []; };
  const scambiDi = (i) => { const v = leggiL('chat_' + i, []); return Array.isArray(v) ? v : []; };
  const inOrdine = (x) => x.sort((a, b) => b.t - a.t);
  const via = (i) => { try { localStorage.removeItem('morgana_chat_' + i); } catch { /* niente */ } };
  function scrivi(k, v) {  // con la memoria del telefono piena se ne vanno le chat più vecchie, non quella di adesso
    for (let giro = 0; giro < 8; giro++) {
      try { localStorage.setItem('morgana_' + k, JSON.stringify(v)); return true; } catch {
        const tutte = inOrdine(indice()), vecchie = tutte.filter((e) => !e.f && 'chat_' + e.i !== k).slice(-3);
        if (!vecchie.length) return false;
        vecchie.forEach((e) => via(e.i));
        if (k === 'chat') v = v.filter((e) => !vecchie.some((x) => x.i === e.i));
        else try { localStorage.setItem('morgana_chat', JSON.stringify(tutte.filter((e) => !vecchie.includes(e)))); } catch { /* al prossimo giro */ }
      }
    }
    return false;
  }
  const SALUTI = /^(?:(?:ehi|hey|ehil[aà]|ciao|buongiorno|buonasera|buon pomeriggio|ok(?:ay)?|senti|ascolta|scusa(?:mi)?|morgana|per favore|allora)(?![\wàèéìòù])[\s,.!:]*)+/i;
  function titolo(scambi) {
    const frasi = scambi.slice(0, 6).map((s) => corto(senzaSegno(s.d), 400).replace(SALUTI, '').trim());
    const t = corto(frasi.find((x) => x.split(' ').length >= 3) || frasi.find(Boolean) || senzaSegno(scambi[0]?.d) || 'Chat', 60);
    return t.charAt(0).toUpperCase() + t.slice(1);
  }
  // salva gli scambi di una o più chat e rimette a posto l'indice (le più vecchie lasciano il posto, quelle fissate no)
  function salva(cambiate) {
    let idx = indice();
    for (const [i, scambi] of cambiate) {
      let e = idx.find((x) => x.i === i);
      if (!scambi.length) { via(i); idx = idx.filter((x) => x !== e); continue; }
      if (!e) idx.push(e = { i });
      scambi.sort((a, b) => a.t - b.t);
      if (!scrivi('chat_' + i, scambi)) continue;
      e.t = scambi[scambi.length - 1].t; e.n = scambi.length; e.z = JSON.stringify(scambi).length;
      if (!e.m) e.o = titolo(scambi);
    }
    inOrdine(idx);
    let spazio = 0;
    const restano = idx.filter((e, n) => { spazio += e.z || 0; return e.f || (n < QUANTE && spazio <= SPAZIO); });
    for (const e of idx) if (!restano.includes(e)) via(e.i);
    scrivi('chat', restano); cercabili = null;
  }

  // --- La chat in corso ------------------------------------------------------------------------------------------------------
  // { i, t: ultima volta, a: quando è stata riaperta o cominciata apposta }. Senza «a» è la conversazione di sempre: il PC la sa già
  const chiamate = {};
  const inCorso = () => {
    const c = leggiL('chat_ora', null);
    return c?.i && ora() - Math.max(c.t || 0, c.a || 0) < (!piccola() && messaggi.querySelector('.msg.lei') ? A_VISTA : RIPRESA) ? c : null;
  };
  function inizia() {  // → la chat in cui va la domanda che parte adesso
    if (inChiamata && chiamataId) return (chiamate[chiamataId] ||= nuovoId());
    const c = inCorso() || { i: nuovoId() };
    c.t = ora(); c.s = c.t; salvaL('chat_ora', c);
    return c.i;
  }
  const scelta = () => { const c = piccola() || inChiamata ? null : inCorso(); return c?.a ? c : null; };
  let continua = false;
  function registra(domanda, risposta, { ui = [], chat = '', breve = false, foto = false } = {}) {
    let d = senzaSchermo(domanda), r = String(risposta || '').trim();
    if (!d || !r) return;
    if (foto) d = '📷 ' + d;
    const c = leggiL('chat_ora', null), i = chat || inizia(), scambi = scambiDi(i), t = ora();
    // «che ore sono», la torcia, un timer: da soli non fanno una chat, dentro una chat sì
    if (!scambi.length && (breve || SI_FA_SUBITO(d))) return;
    const u = (ui || []).filter((x) => DA_RITROVARE.has(x.tipo) && !/^(?:blob|data):/.test(x.url || ''));
    const nuovo = { s: Math.min(c?.i === i && c.s ? c.s : t, t), t, d: d.slice(0, 6000), r: r.slice(0, 8000) };
    if (u.length && JSON.stringify(u).length < 20000) nuovo.u = u;
    const ultimo = scambi[scambi.length - 1];
    if (continua && ultimo?.d === nuovo.d && nuovo.t - ultimo.t < 600) { ultimo.r = `${ultimo.r}\n\n${nuovo.r}`.slice(0, 8000); ultimo.t = nuovo.t; if (nuovo.u) ultimo.u = [...(ultimo.u || []), ...nuovo.u]; } else scambi.push(nuovo);
    continua = false;
    salva([[i, scambi]]);
    if (c?.i === i) salvaL('chat_ora', { ...c, t });
  }
  // La risposta arriva quando si è già passati a un'altra chat: resta nella sua, qui solo un avviso per aprirla
  function altrove(chat) {
    if (!chat || inChiamata || Object.values(chiamate).includes(chat) || leggiL('chat_ora', null)?.i === chat) return false;
    setTimeout(() => {  // (prima la risposta viene salvata)
      const e = indice().find((x) => x.i === chat);
      if (!e) return;
      const el = aggiungi('avviso', `Ho risposto nell'altra chat: «${e.o}» `), b = crea('button', '', 'Apri');
      b.onclick = () => apri(chat); el.appendChild(b);
    }, 0);
    return true;
  }
  // Di cosa si parla, per chi risponde. null: la conversazione di sempre
  const forma = (come) => { let f = null; return (d) => (f ||= new Intl.DateTimeFormat('it-IT', come)).format(d); };  // (prepararla costa: una volta sola)
  const IL_GIORNO = forma({ day: 'numeric', month: 'long' }), L_ORA = forma({ hour: '2-digit', minute: '2-digit' }), CORTO = forma({ weekday: 'short', day: 'numeric', month: 'short' }), IL_MESE = forma({ month: 'long' }), MESE_E_ANNO = forma({ month: 'long', year: 'numeric' });
  const QUANDO = (t) => IL_GIORNO(new Date(t * 1000));
  function storia() {
    const c = scelta();
    return c && scambiDi(c.i).slice(-5).flatMap((s) => [{ role: 'user', content: senzaSegno(s.d) }, { role: 'assistant', content: s.r }]);
  }
  function nota() {  // una chat di giorni fa: il tempo, i prezzi e «domani» di allora non valgono più
    const c = scelta(), prima = c ? scambiDi(c.i).filter((s) => s.t < c.a).pop() : null;
    return prima && c.a - prima.t > 12 * 3600 ? `\nL'utente ha riaperto una vostra chat del ${QUANDO(prima.t)}: i messaggi di prima sono di allora. «Oggi», «domani», il tempo, i prezzi e le notizie di quei messaggi non valgono più: se servono, ricontrollali.` : '';
  }
  function perIlPc() {
    const c = scelta();
    if (!c) return undefined;
    const adesso = ora(), prima = scambiDi(c.i).filter((s) => s.t < c.a).slice(-8);
    return { da: Math.max(0, Math.round((adesso - c.a) * 10) / 10), prima: prima.flatMap((s) => [['user', senzaSegno(s.d), s.s || s.t], ['assistant', s.r, s.t]]
      .map(([ruolo, testo, t]) => ({ ruolo, testo: testo.slice(0, 1500), fa: Math.max(0, Math.round(adesso - t)) }))) };
  }

  // --- Quelle che arrivano da fuori: l'archivio di prima, la pagina dentro l'app, il PC -------------------------------------------
  function unisci(nuovi) {
    const linea = indice().flatMap((e) => scambiDi(e.i).map((s) => ({ i: e.i, t: s.t, d: piatto(senzaSegno(s.d)).slice(0, 80), r: piatto(s.r).slice(0, 60) }))).sort((a, b) => a.t - b.t);
    const tolte = leggiL('chat_tolte', []), cambiate = new Map();
    const posto = (t) => { let a = 0, b = linea.length; while (a < b) { const m = (a + b) >> 1; if (linea[m].t < t) a = m + 1; else b = m; } return a; };
    for (const x of nuovi.filter((x) => x?.t > 0).sort((a, b) => a.t - b.t)) {
      const d = String(x.d || '').trim(), r = String(x.r || '').trim(), t = Math.round(Number(x.t) * 10) / 10, kd = piatto(senzaSegno(d)).slice(0, 80), kr = piatto(r).slice(0, 60);
      if (!d || !r || !(t > 0) || d.startsWith('[') || tolte.some((z) => t >= z.da && t <= z.a)) continue;
      const p = posto(t); let gia = false;
      for (const passo of [-1, 1]) for (let k = passo < 0 ? p - 1 : p; !gia && linea[k] && Math.abs(linea[k].t - t) <= 300; k += passo) {
        const y = linea[k], lontano = Math.abs(y.t - t);
        gia = y.d === kd || lontano <= 6 || (lontano <= 30 && y.r === kr);
      }
      if (gia) continue;
      const vicini = [linea[p - 1], linea[p]].filter((y) => y && Math.abs(y.t - t) <= PAUSA).sort((a, b) => Math.abs(a.t - t) - Math.abs(b.t - t));
      if (!vicini.length && SI_FA_SUBITO(d)) continue;
      const i = vicini[0]?.i || nuovoId();
      if (!cambiate.has(i)) cambiate.set(i, scambiDi(i));
      cambiate.get(i).push({ s: Math.round(Number(x.s) * 10) / 10 || Math.max(t - 60, (linea[p - 1]?.t ?? -Infinity) + 0.1), t, d: d.slice(0, 6000), r: r.slice(0, 8000), ...(x.u?.length ? { u: x.u } : {}) });
      linea.splice(p, 0, { i, t, d: kd, r: kr });
    }
    if (cambiate.size) salva(cambiate);
    return cambiate.size;
  }
  function daUnire() {  // consegnate dalla pagina dentro l'app (vedi prendiConsegne)
    const c = leggiL('chat_da_unire', null);
    if (!c) return;
    salvaL('chat_da_unire', null);
    if (c.tolte?.length) { togliTra(c.tolte); salvaL('chat_tolte', [...leggiL('chat_tolte', []), ...c.tolte].slice(-300)); }
    unisci(c.scambi || []);
  }
  let senzaPc = false, chiedendo = null;
  function dalPc() {  // il PC sa anche le chat più vecchie, e toglie quelle eliminate qui. Un PC con Morgana di prima non risponde: pazienza
    if (SOLO || !collegata || senzaPc) return Promise.resolve(false);
    return (chiedendo ||= (async () => {
      const tolte = leggiL('chat_tolte', []), dopo = leggiL('chat_pc', 0);
      const r = await conTempo('/api/telefono/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ dopo, quanti: REMOTO ? 200 : 1500, ora: ora(), tolte: tolte.filter((z) => !z.f).map((z) => [z.da, z.a]) }) }, 20000);
      if (!r.ok) { senzaPc = r.status === 404 || r.status === 405; return false; }
      const d = await r.json(), sposta = ora() - Number(d.ora), nuovi = [];
      let domanda = null;
      for (const [ruolo, testo, ts] of d.messaggi || []) {  // la domanda, e la prima risposta dopo
        if (ruolo === 'user') domanda = { d: testo, s: ts + sposta };
        else if (domanda) { nuovi.push({ ...domanda, r: testo, t: ts + sposta }); domanda = null; }
      }
      const fatte = new Set(tolte.map((z) => `${z.da}|${z.a}`));
      salvaL('chat_tolte', leggiL('chat_tolte', []).map((z) => (fatte.has(`${z.da}|${z.a}`) ? { ...z, f: 1 } : z)).slice(-300));
      salvaL('chat_pc', Number(d.ultimo) >= dopo ? Number(d.ultimo) : 0);
      return unisci(nuovi) > 0;
    })().catch(() => false).finally(() => { chiedendo = null; }));
  }

  // --- Eliminare ---------------------------------------------------------------------------------------------------------------
  function togliTra(pezzi) {
    const fuori = (s) => pezzi.some((z) => s.t >= z.da && s.t <= z.a), cambiate = [];
    for (const e of indice()) { const tutti = scambiDi(e.i), restano = tutti.filter((s) => !fuori(s)); if (restano.length < tutti.length) cambiate.push([e.i, restano]); }
    if (cambiate.length) salva(cambiate);
  }
  function elimina(i) {  // da qui subito, dal PC appena c'è; e chi risponde non la vede più
    const suoi = scambiDi(i), altri = indice().filter((e) => e.i !== i).flatMap((e) => scambiDi(e.i));
    const pezzi = suoi.map((s) => {
      const da = s.s || s.t - 60, prima = Math.max(-Infinity, ...altri.filter((x) => x.t <= s.t).map((x) => x.t)), dopo = Math.min(Infinity, ...altri.filter((x) => x.t > s.t).map((x) => x.s || x.t));
      return { da: Math.max(da - 20, prima + 0.1), a: Math.max(s.t, Math.min(s.t + 20, dopo - 0.1)) };
    });
    salvaL('chat_tolte', [...leggiL('chat_tolte', []), ...pezzi].slice(-300));
    salva([[i, []]]);
    const detti = new Set(suoi.flatMap((s) => [senzaSegno(s.d), s.r]).map((x) => piatto(x).slice(0, 200))), suo = (t) => detti.has(piatto(t).slice(0, 200));
    const momento = (t) => pezzi.some((z) => t >= z.da && t <= z.a);
    salvaL('archivio_chat', leggiL('archivio_chat', []).filter((s) => !(momento(s.t) && suo(s.d))));
    cambi = leggiL('cambi', []).filter((c) => !(c.tipo === 'messaggio' && momento(c.ts) && suo(c.testo))); salvaL('cambi', cambi);
    storicoSola = leggiL('storico_sola', []).filter((m) => !suo(m.content)); salvaL('storico_sola', storicoSola);
    memoria = leggiL('memoria', memoria);
    if (memoria.cronologia?.length) { memoria.cronologia = memoria.cronologia.filter((m) => !suo(m.testo)); salvaL('memoria', memoria); }
    if (leggiL('chat_ora', null)?.i === i) nuovaChat();
    dalPc();
  }
  function cancellatePrimaDi(quando) {  // «cancella le conversazioni passate», detto sul PC
    if (!(quando > leggiL('chat_cancellate', 0))) return;
    salvaL('chat_cancellate', quando);
    togliTra([{ da: 0, a: quando }]);
  }
  function svuota() { for (const e of indice()) via(e.i); salvaL('chat', []); cercabili = null; recenti(); }

  // --- Riaprirne una -------------------------------------------------------------------------------------------------------------
  function bolle(scambi) {
    const pezzi = [];
    for (const s of scambi) {
      pezzi.push(crea('div', 'msg tu', s.d));
      const el = crea('div', 'msg lei', testoPulito(s.r));
      if (s.u?.length) mostraUi(el, s.u);
      pezzi.push(el);
    }
    return pezzi;
  }
  function mostra(i, finoA = 0) {
    const scambi = scambiDi(i);
    let da = Math.max(0, Math.min(scambi.length - A_SCHERMO, finoA));
    const giorno = crea('div', 'chat-giorno', `Chat del ${QUANDO(scambi[0].t)}`);
    messaggi.replaceChildren(giorno, ...bolle(scambi.slice(da))); bolla = null;
    if (da > 0) {
      const b = crea('button', 'chat-prima', 'Mostra i messaggi precedenti');
      b.onclick = () => { const alto = messaggi.scrollHeight, fine = da; da = Math.max(0, da - A_SCHERMO); b.after(...bolle(scambi.slice(da, fine))); if (!da) b.remove(); messaggi.scrollTop += messaggi.scrollHeight - alto; };
      giorno.after(b);
    }
    document.body.classList.add('ha-messaggi');
    messaggi.scrollTop = messaggi.scrollHeight;
  }
  function apri(i, { punto = -1 } = {}) {
    const e = indice().find((x) => x.i === i), scambi = e ? scambiDi(i) : [];
    if (!scambi.length) { salva([[i, []]]); return null; }
    zittisci(); chiudiCassetto(); chiudiElenco();
    const c = inCorso();
    salvaL('chat_ora', c?.i === i ? { ...c, t: ora() } : { i, t: ora(), a: ora() });
    mostra(i, punto >= 0 ? Math.max(0, punto - 2) : Infinity);
    if (punto >= 0) messaggi.querySelectorAll('.msg.tu')[punto - Math.max(0, Math.min(scambi.length - A_SCHERMO, Math.max(0, punto - 2)))]?.scrollIntoView({ block: 'start' });
    return e;
  }
  function nuova() { salvaL('chat_ora', { i: nuovoId(), a: ora() }); }
  // la pagina si è appena aperta: se lo schermo è vuoto, la chat riaperta prima non è più quella davanti
  function allAvvio() {
    daUnire();
    const c = leggiL('chat_ora', null);
    if (c?.a && !piccola() && !messaggi.querySelector('.msg.lei')) salvaL('chat_ora', c.t > c.a + 1 ? { i: c.i, t: c.t } : null);
    dallaPiccola();
  }

  // --- L'elenco -------------------------------------------------------------------------------------------------------------------
  const gruppo = (e) => {
    if (e.f) return '📌 In alto';
    const g = new Date(), d = new Date(e.t * 1000), giorni = Math.round((new Date(g.getFullYear(), g.getMonth(), g.getDate()) - new Date(d.getFullYear(), d.getMonth(), d.getDate())) / 86400000);
    if (giorni <= 0) return 'Oggi';
    if (giorni === 1) return 'Ieri';
    if (giorni < 7) return 'Ultimi 7 giorni';
    if (giorni < 30) return 'Ultimi 30 giorni';
    return (d.getFullYear() !== g.getFullYear() ? MESE_E_ANNO : IL_MESE)(d);
  };
  const momentoDi = (e) => { const d = new Date(e.t * 1000), oggi = d.toDateString() === new Date().toDateString(), ieri = d.toDateString() === new Date(Date.now() - 86400000).toDateString(); return (oggi || ieri ? L_ORA : CORTO)(d); };
  let davanti = '', cercabili = null, cercato = '', azioni = '', passo = '', storiaElenco = false, giroElenco = 0;
  function trova(parole) {  // le chat che contengono tutte le parole: prima quelle che le hanno nel titolo
    const p = piatto(parole).split(' ').filter(Boolean);
    if (!p.length) return [];
    cercabili ||= indice().map((e) => ({ e, o: piatto(e.o), s: scambiDi(e.i).map((s) => ({ testo: `${senzaSegno(s.d)} — ${s.r}`, p: piatto(s.d + ' ' + s.r) })) }));
    return cercabili.map((c) => {
      const nelTitolo = p.every((x) => c.o.includes(x)), punto = c.s.findIndex((s) => p.every((x) => s.p.includes(x)));
      return nelTitolo || punto >= 0 || p.every((x) => c.o.includes(x) || c.s.some((s) => s.p.includes(x))) ? { e: c.e, punto: nelTitolo ? -1 : punto, pezzo: punto >= 0 ? intorno(c.s[punto].testo, p[0]) : '', peso: nelTitolo ? 2 : punto >= 0 ? 1 : 0 } : null;
    }).filter(Boolean).sort((a, b) => b.peso - a.peso || b.e.t - a.e.t);
  }
  function intorno(testo, parola) {
    const t = testo.replace(/\s+/g, ' '), i = t.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').indexOf(parola), da = Math.max(0, i - 30);
    return (da ? '…' : '') + t.slice(da, da + 110).trim() + (t.length > da + 110 ? '…' : '');
  }
  function riga({ e, pezzo = '', punto = -1 }) {
    const r = crea('div', 'chat-riga'), su = crea('button', 'chat-apri'), testo = crea('span'), altro = crea('button', 'chat-altro', '⋮');
    if (davanti === e.i) r.classList.add('ora');
    testo.append(crea('b', '', e.o), crea('small', '', pezzo || `${momentoDi(e)} · ${e.n === 1 ? '1 domanda' : `${e.n} domande`}`));
    su.append(testo); su.onclick = () => apri(e.i, { punto });
    altro.setAttribute('aria-label', `Altro su «${e.o}»`); altro.setAttribute('aria-expanded', String(azioni === e.i));
    altro.onclick = () => { azioni = azioni === e.i ? '' : e.i; passo = ''; elenco(); };
    r.append(su, altro);
    if (azioni === e.i) r.append(sotto(e));
    return r;
  }
  function sotto(e) {
    const box = crea('div', 'chat-azioni'), tasto = (testo, fai, classe = '') => { const b = crea('button', classe, testo); b.onclick = fai; box.append(b); return b; };
    const dopo = (x = '') => { passo = x; if (!x) azioni = ''; elenco(); };
    if (passo === 'nome') {
      const campo = crea('input'); campo.value = e.o; campo.maxLength = 80; campo.setAttribute('aria-label', 'Nome della chat'); box.append(campo);
      const fatto = () => { rinomina(e.i, campo.value); dopo(); };
      campo.onkeydown = (k) => { if (k.key === 'Enter') { k.preventDefault(); fatto(); } };
      tasto('Salva', fatto, 'si'); setTimeout(() => { campo.focus(); campo.select(); }, 0);
    } else if (passo === 'elimina') {
      box.append(crea('p', '', `Elimino «${e.o}»? ${SOLO ? '' : 'Sparisce anche dal PC. '}Non si recupera.`));
      tasto('Elimina', () => { azioni = passo = ''; elimina(e.i); elenco(); }, 'no'); tasto('Annulla', () => dopo());
    } else {
      tasto('✏️ Rinomina', () => dopo('nome'));
      tasto(e.f ? '📌 Togli dall\'alto' : '📌 Tieni in alto', () => { const idx = indice(), x = idx.find((y) => y.i === e.i); if (x) { if (x.f) delete x.f; else x.f = 1; scrivi('chat', idx); cercabili = null; } dopo(); });
      tasto('🗑️ Elimina', () => dopo('elimina'));
    }
    return box;
  }
  function rinomina(i, nome) {
    nome = String(nome || '').replace(/\s+/g, ' ').trim().slice(0, 80);
    const idx = indice(), e = idx.find((x) => x.i === i);
    if (!e) return false;
    if (nome) { e.o = nome; e.m = 1; } else { delete e.m; e.o = titolo(scambiDi(i)); }
    scrivi('chat', idx); cercabili = null;
    return true;
  }
  function elenco() {
    const posto = q('#chat-elenco');
    if (!posto) return;
    davanti = inCorso()?.i || '';
    const tutte = inOrdine(indice()), pezzi = [], trovate = cercato.trim() ? trova(cercato) : null;
    let prima = '', resto = [];
    const fila = (lista) => lista.flatMap((e) => { const g = gruppo(e), nuovo = g !== prima; prima = g; return nuovo ? [crea('h4', '', g), riga({ e })] : [riga({ e })]; });
    if (trovate) pezzi.push(...trovate.slice(0, 60).map(riga));
    else { resto = [...tutte.filter((x) => x.f), ...tutte.filter((x) => !x.f)]; pezzi.push(...fila(resto.splice(0, Math.max(25, resto.findIndex((e) => e.i === azioni) + 1)))); }
    if (!pezzi.length) pezzi.push(crea('p', 'chat-vuoto', trovate ? `Nessuna chat con «${cercato.trim()}».` : 'Qui trovi le conversazioni fatte da questo telefono: appena mi chiedi qualcosa, compare la prima.'));
    posto.replaceChildren(...pezzi);
    const giro = ++giroElenco, altre = () => { if (giro !== giroElenco || !resto.length || !posto.isConnected) return; posto.append(...fila(resto.splice(0, 25))); setTimeout(altre, 30); };
    setTimeout(altre, 60);  // quelle sotto, subito dopo: l'elenco si apre senza aspettarle
    q('#chat-cerca').hidden = !tutte.length;
  }
  function apriElenco(cerca = '') {
    chiudiCassetto(); if (vivoAperto) chiudiVivo();
    cercato = cerca; azioni = passo = '';
    const c = q('#foglio-contenuto'), campo = crea('input'), posto = crea('div');
    campo.type = 'search'; campo.id = 'chat-cerca'; campo.placeholder = 'Cerca nelle chat'; campo.value = cerca; campo.setAttribute('aria-label', 'Cerca nelle chat'); campo.enterKeyHint = 'search';
    let aspetta = null;
    campo.oninput = () => { clearTimeout(aspetta); aspetta = setTimeout(() => { cercato = campo.value; azioni = passo = ''; elenco(); }, 150); };
    campo.onkeydown = (k) => { if (k.key === 'Enter') campo.blur(); };
    posto.id = 'chat-elenco'; c.replaceChildren(campo, posto);
    apriFoglio('💬 Le tue chat', 'chat'); elenco(); c.scrollTop = 0;
    if (!storiaElenco) { storiaElenco = true; history.pushState({ chat: 1 }, ''); }  // il tasto «indietro» chiude l'elenco, non Morgana
    dalPc().then((nuove) => { if (nuove && foglioAperto === 'chat' && !azioni) elenco(); });
  }
  function chiudiElenco() { if (foglioAperto === 'chat') chiudiFoglio(); }
  // chiuso dal ✕, da fuori o aprendo una chat: si toglie anche il passo in più della cronologia
  new MutationObserver(() => { if (storiaElenco && (q('#foglio').hidden || foglioAperto !== 'chat')) { storiaElenco = false; history.back(); } }).observe(q('#foglio'), { attributes: true, attributeFilter: ['hidden'] });
  addEventListener('popstate', () => { if (storiaElenco) { storiaElenco = false; chiudiElenco(); } });
  function recenti() {  // le ultime tre, già nel menu
    const posto = q('#chat-recenti');
    if (!posto) return;
    const c = leggiL('chat_ora', null);
    posto.replaceChildren(...inOrdine(indice()).slice(0, 3).map((e) => { const b = crea('button', 'chat-recente' + (c?.i === e.i && inCorso() ? ' ora' : ''), e.o); b.onclick = () => apri(e.i); return b; }));
  }
  q('#menu')?.addEventListener('click', recenti);

  // --- A voce o scritto: «mostrami le chat passate», «riapri la chat sulla carbonara», «nuova chat» ------------------------------------
  const ALTRE = /\b(?:whatsapp|telegram|messenger|instagram|signal|discord|teams|sms|messaggi|gruppo)\b/i, COSA = '(?:chat|conversazion[ei]|discorso)';
  const PRIMA_DI = /^(?:(?:ehi|hey|ok|senti|ascolta|morgana|per favore|mi|puoi|potresti|vorrei|voglio)[\s,]+)+/i;
  const ELENCO = new RegExp(`^(?:(?:apri(?:re|mi)?|mostra(?:re|mi)?|fammi vedere|vedere|vedi|dammi|dove (?:sono|trovo))\\s+)?(?:l['’]elenco\\s+(?:delle|di tutte le)\\s+|la (?:lista|cronologia)\\s+(?:delle|di tutte le)\\s+|tutte\\s+)?(?:le\\s+)?(?:(?:(?:mie|nostre|tue|vecchie)\\s+)+(?:chat|conversazioni)(?:\\s+(?:passate|vecchie|precedenti|salvate|di prima|con te))?|(?:chat|conversazioni)\\s+(?:passate|vecchie|precedenti|salvate|di prima|con te))$`, 'i');
  const CRONOLOGIA = /^(?:(?:apri|mostra(?:mi)?|fammi vedere)\s+)?la cronologia(?: delle (?:nostre )?(?:chat|conversazioni))?$/i;
  const NUOVA = /^(?:(?:apri|inizia(?:mo)?|comincia(?:mo)?|fai|facciamo|crea|iniziare|aprire)\s+)?(?:una\s+)?(?:nuova\s+(?:chat|conversazione)|(?:chat|conversazione)\s+nuova)$/i;
  const RIAPRI = new RegExp(`^(?:riapri(?:re|mi)?|riprendi(?:amo)?|riprendere|torna|torniamo|ritrova(?:mi)?|apri(?:mi)?)\\s+(?:alla\\s+|al\\s+|la\\s+|il\\s+|quella\\s+|quel\\s+|l['’])?((?:nostra|nostro|vecchia|ultima|ultimo)\\s+)?${COSA}(?=\\s|$)\\s*(.*)$`, 'i');
  const TOGLI = new RegExp(`^(?:elimina|cancella|togli)\\s+(questa|la(?:\\s+nostra)?)\\s+(?:chat|conversazione)(?=\\s|$)\\s*(.*)$`, 'i');
  const NOME = /^(?:rinomina|chiama)\s+questa\s+(?:chat|conversazione)\s+(?:(?:in|come)\s+)?(.+)$/i;
  const DI_COSA = /^(?:dove|in cui|che|quando)\s+(?:(?:ti|mi|ci)\s+)?(?:parlav\w+|si parlava|abbiamo parlato|parla|avevo chiesto|chiedevo|avevamo parlato)\s+(?:di|del|dello|della|dei|degli|delle|dell['’]|su|sul|sulla)\s*(.+)$|^(?:sull['’]\s*|su(?:l|llo|lla|i|gli|lle)?\s+)(.+)$/i;
  const GIORNI = ['domenica', 'lunedi', 'martedi', 'mercoledi', 'giovedi', 'venerdi', 'sabato'];
  function delGiorno(t) {  // «di ieri», «di lunedì», «del 27 dicembre» → da che momento a che momento
    const p = piatto(t).replace(/^(?:di|del|dell|della|dello) /, ''), g = new Date(); g.setHours(0, 0, 0, 0);
    const giorno = (n) => { const a = new Date(g); a.setDate(a.getDate() - n); const b = new Date(a); b.setDate(b.getDate() + 1); return [a / 1000, b / 1000]; };
    if (/^(?:oggi|stamattina|stamane|stasera|questa mattina)$/.test(p)) return giorno(0);
    if (/^(?:ieri(?: (?:sera|mattina|pomeriggio))?|stanotte)$/.test(p)) return giorno(1);
    if (p === 'l altro ieri' || p === 'altro ieri' || p === 'avantieri') return giorno(2);
    const s = GIORNI.indexOf(p.replace(/ scors[oa]$/, ''));
    if (s >= 0) return giorno(((g.getDay() - s + 7) % 7) || 7);
    const m = p.match(/^(\d{1,2}) (\w+)(?: (\d{4}))?$/), mese = m ? MESI.indexOf(m[2]) : -1;
    if (mese < 0) return null;
    const a = new Date(m[3] ? +m[3] : g.getFullYear(), mese, +m[1]); if (!m[3] && a > g) a.setFullYear(a.getFullYear() - 1);
    const b = new Date(a); b.setDate(b.getDate() + 1);
    return [a / 1000, b / 1000];
  }
  // → l'id della chat di cui parla la frase, null se non c'è, undefined se non parla delle nostre chat
  function quale(resto, adesso) {
    const t = resto.trim();
    const tutte = inOrdine(indice());
    if (!t || /^(?:di prima|precedente|passata|ultima|recente|di poco fa)$/i.test(t)) return tutte.find((e) => e.i !== adesso)?.i || null;
    if (/^con\b/i.test(t)) return undefined;
    const tra = delGiorno(t);
    if (tra) return tutte.find((e) => e.i !== adesso && scambiDi(e.i).some((s) => s.t >= tra[0] && s.t < tra[1]))?.i || null;
    const m = t.match(DI_COSA), di = m ? null : t.match(/^(?:di|del|dello|della|dei|degli|delle|dell['’])\s*(.+)$/i);
    const parole = (m ? m[1] || m[2] : di?.[1] || '').replace(/^(?:il|lo|la|i|gli|le|un|una|uno)\s+|^l['’]/i, '');
    if (!parole) return undefined;
    const trovata = trova(parole)[0] || trova(paroleChat(parole).join(' '))[0];
    return trovata ? trovata.e.i : di ? undefined : null;  // «la chat di Mario» può essere un'altra cosa: passa oltre
  }
  function togliComando(testo) {  // il comando non è una domanda: non resta scritto
    const m = [...messaggi.querySelectorAll('.msg.tu')].pop();
    if (m && m.textContent.trim() === String(testo).trim()) m.remove();
    if (!messaggi.querySelector('.msg, .avviso')) document.body.classList.remove('ha-messaggi');
  }
  // dalla versione piccola si passa all'app intera, che riprende da qui
  function allaGrande(cosa) {
    salvaL('apri_chat', { ...cosa, quando: Date.now() });
    conversa = false; faseVoce = 'ferma';
    if (appNativa() && window.MorganaApp.espandi) window.MorganaApp.espandi(window.__morganaChiave); else { impostaModo('piena'); dallaPiccola(); }
  }
  function dallaPiccola() {
    const c = leggiL('apri_chat', null);
    if (!c || piccola()) return;
    salvaL('apri_chat', null);
    if (Date.now() - c.quando < 15000) setTimeout(() => { if (c.chat) apri(c.chat); else if (c.nuova) nuovaChat(); else apriElenco(c.cerca || ''); }, 60);
  }
  function capisci(testo) {  // → { testo da dire, scritto: va anche in chat } o null
    let t = String(testo || '').trim().replace(/[\s.!?]+$/, '').replace(/\s+per favore$/i, '');
    t = t.replace(PRIMA_DI, '');
    if (!t || t.length > 120 || !/chat|conversazion|discorso|cronologia/i.test(t) || ALTRE.test(t)) return null;
    const ora_ = messaggi.querySelector('.msg.lei') ? leggiL('chat_ora', null)?.i || '' : '', vedi = (cosa, detto) => { togliComando(testo); if (piccola()) allaGrande(cosa); else if (cosa.chat) apri(cosa.chat); else if (cosa.nuova) nuovaChat(); else apriElenco(cosa.cerca || ''); return { testo: detto }; };
    if (NUOVA.test(t)) return vedi({ nuova: 1 }, 'Chat nuova: dimmi.');
    if (ELENCO.test(t) || CRONOLOGIA.test(t)) return vedi({}, indice().length ? 'Ecco le nostre chat.' : 'Qui non c\'è ancora nessuna chat salvata.');
    let m = t.match(NOME);
    if (m) { const nome = m[1].replace(/^[«"“']|[»"”']$/g, ''); return ora_ && rinomina(ora_, nome.charAt(0).toUpperCase() + nome.slice(1)) ? { testo: `Fatto: questa chat adesso si chiama «${nome}».`, scritto: true } : { testo: 'Questa chat non ha ancora niente da salvare: parliamo un po\', poi le do un nome.', scritto: true }; }
    if ((m = t.match(TOGLI))) {  // si conferma sempre con un tocco
      const i = /^questa/i.test(m[1]) && !m[2].trim() ? ora_ : m[2].trim() ? quale(m[2], '') : undefined;
      if (i === undefined) return null;
      if (!i || !indice().some((e) => e.i === i)) return vedi({}, 'Non la trovo: queste sono quelle salvate.');
      if (piccola()) return vedi({ cerca: indice().find((e) => e.i === i).o }, 'Eccola: toccala per eliminarla.');
      togliComando(testo); apriElenco(); azioni = i; passo = 'elimina'; elenco(); q('.chat-azioni')?.scrollIntoView({ block: 'center' });
      return { testo: 'La elimino? Conferma con un tocco.' };
    }
    if ((m = t.match(RIAPRI))) {
      if (/^apri/i.test(t) && !m[1] && !DI_COSA.test(m[2]) && !/^(?:di prima|precedente|passata|di ieri|di oggi)$/i.test(m[2])) return null;  // «apri la chat di Mario» è WhatsApp
      if (!m[2] && /discorso$/i.test(t)) return null;  // «riprendi il discorso»: va avanti, qui
      const i = quale(m[2], ora_);
      if (i === undefined) return null;
      if (!i) return vedi({}, indice().length ? 'Quella non la trovo: queste sono le chat salvate.' : 'Qui non c\'è ancora nessuna chat salvata.');
      return vedi({ chat: i }, `Eccola: «${indice().find((e) => e.i === i).o}».`);
    }
    return null;
  }

  window.chatPassate = { inizia, registra, altrove, storia, nota, perIlPc, nuova, apri, apriElenco, capisci, unisci, daUnire, dalPc, elimina, svuota, cancellatePrimaDi, allAvvio, dallaPiccola,
    segue() { continua = true; }, scambi: () => indice().flatMap((e) => scambiDi(e.i)).sort((a, b) => a.t - b.t), elenco: () => inOrdine(indice()) };

  // --- Avvio: la prima volta l'elenco nasce dalle conversazioni già salvate ------------------------------------------------------------
  if (leggiL('chat', null) === null) { salvaL('chat', []); unisci(leggiL('archivio_chat', [])); }
  if (chatRitrovata) allAvvio();
})();
