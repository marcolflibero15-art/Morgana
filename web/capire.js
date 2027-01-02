// Capire meglio, quando risponde il telefono da solo: quello che si guarda in una frase prima di passarla al cervello.
// Le stesse regole del PC (morgana/capire.py e morgana/imparare.py): cambiandole qui vanno cambiate anche lì.
// - le richieste doppie («accendi la torcia e dimmi che tempo fa»): si dividono, e si fanno tutte;
// - le correzioni («intendevo Roma», «no, alle 18:30»): si rifà la richiesta di prima, quella giusta;
// - i modi di dire («quando dico la solita intendo la mia playlist») e le regole («d'ora in poi…») dette dall'utente.
// Nessun cervello online: sono regole, quindi rispondono all'istante e anche senza internet.
(() => {
  'use strict';
  const L = '\\p{L}\\p{N}_';  // le lettere, anche accentate (per JavaScript da solo «è» non è una lettera)
  // Ogni regola si prepara la prima volta che serve (o da ferma, vedi in fondo): così la pagina si apre prima
  let daPreparare = [];
  function rx(testo, segni = 'iu') {
    let r;
    const vera = () => (r ||= traduci(testo, segni));
    daPreparare?.push(vera);
    return { test: (t) => vera().test(t), exec: (t) => vera().exec(t), [Symbol.match]: (t) => t.match(vera()), [Symbol.replace]: (t, n) => t.replace(vera(), n), [Symbol.split]: (t, n) => t.split(vera(), n) };
  }
  // le espressioni si scrivono come in Python: \w, \W e \b valgono anche per le lettere accentate
  function traduci(testo, segni) {
    let s = '', classe = false;
    for (let i = 0; i < testo.length; i++) {
      const c = testo[i];
      if (c === '\\') {
        const d = testo[++i];
        if (d === 'w') s += classe ? L : `[${L}]`;
        else if (d === 'W') s += `[^${L}]`;
        else if (d === 'b') s += `(?:(?<![${L}])(?=[${L}])|(?<=[${L}])(?![${L}]))`;
        else s += c + d;
        continue;
      }
      if (c === '[') classe = true; else if (c === ']') classe = false;
      s += c;
    }
    return new RegExp(s, segni.includes('u') ? segni : segni + 'u');
  }
  const intero = (r) => rx(`^(?:${r})$`);
  const scappa = (t) => t.replace(/[.*+?^${}()|[\]\\/]/g, '\\$&');
  const spazi = (t) => String(t || '').split(/\s+/).filter(Boolean).join(' ');
  const parole = (t) => String(t || '').split(/\s+/).filter(Boolean);
  const togliAiLati = (t, segni) => { let a = 0, b = t.length; while (a < b && segni.includes(t[a])) a++; while (b > a && segni.includes(t[b - 1])) b--; return t.slice(a, b); };

  // Minuscole, senza accenti né punteggiatura (le ore «18:30» restano intere)
  function piana(testo) {
    const t = String(testo || '').toLowerCase().replace(/’/g, "'").normalize('NFKD').replace(/[^\x00-\x7f]/g, '')
      .replace(/(?<=\d)[:.](?=\d\d\b)/g, '§');
    return spazi(t.replace(/[^\w§]+/g, ' ')).replace(/§/g, ':');
  }
  // Quanto si somigliano due frasi, da 0 a 1 (i pezzi uguali più lunghi, come fa il PC)
  function somiglianza(a, b) {
    if (!a.length && !b.length) return 1;
    const dove = new Map();
    [...b].forEach((c, j) => { if (!dove.has(c)) dove.set(c, []); dove.get(c).push(j); });
    let uguali = 0;
    const coda = [[0, a.length, 0, b.length]];
    while (coda.length) {
      const [a0, a1, b0, b1] = coda.pop();
      let bi = a0, bj = b0, lungo = 0, prima = new Map();
      for (let i = a0; i < a1; i++) {
        const ora = new Map();
        for (const j of dove.get(a[i]) || []) {
          if (j < b0) continue;
          if (j >= b1) break;
          const k = (prima.get(j - 1) || 0) + 1;
          ora.set(j, k);
          if (k > lungo) { bi = i - k + 1; bj = j - k + 1; lungo = k; }
        }
        prima = ora;
      }
      if (!lungo) continue;
      uguali += lungo;
      if (a0 < bi && b0 < bj) coda.push([a0, bi, b0, bj]);
      if (bi + lungo < a1 && bj + lungo < b1) coda.push([bi + lungo, a1, bj + lungo, b1]);
    }
    return 2 * uguali / (a.length + b.length);
  }
  // Lo «scheletro» di come suona un nome, all'italiana: «stim» e «Steam» → «stm»
  function suono(testo) {
    let t = String(testo || '').toLowerCase().replace(/^(microsoft|google|adobe)\s+/, '').replace(/[^a-z]/g, '');
    for (const [a, b] of [['ph', 'f'], ['ck', 'k'], ['ch', 'k'], ['gh', 'g'], ['sh', 's'], ['th', 't'], ['c', 'k'], ['q', 'k'], ['x', 'ks'], ['z', 's'], ['j', 'g'], ['w', ''], ['h', ''], ['y', '']]) t = t.split(a).join(b);
    return t.replace(/[aeiou]/g, '').replace(/(.)\1+/g, '$1');
  }
  function somiglia(a, b) {
    a = piana(a); b = piana(b);
    if (!a || !b) return 0;
    let voto = somiglianza(a, b);
    const sa = suono(a), sb = suono(b);
    if (sa.length >= 2 && sa === sb) voto = Math.max(voto, 0.9);
    else if (Math.min(sa.length, sb.length) >= 3) voto = Math.max(voto, 0.92 * somiglianza(sa, sb));
    return voto;
  }

  // --- Le richieste con più cose dentro ---------------------------------------------------------------------------------
  const VERBI = 'apr(?:i|imi|ilo|ila)|chiud(?:i|imi|ilo|ila)|mett(?:i|imi|ici|ilo|ila)|togl(?:i|imi|ilo|ila)|lev(?:a|ami|alo|ala)|abbass(?:a|ami|alo|ala)|'
    + 'alz(?:a|ami|alo|ala)|spegn(?:i|imi|ilo|ila)|accend(?:i|imi|ilo|ila)|cerc(?:a|ami)|trov(?:a|ami)|dimmi|dammi|fammi|fai|mand(?:a|agli|ale|ami)|'
    + 'scriv(?:i|imi|igli|ile)|avvi(?:a|ami|alo)|ferm(?:a|alo|ala)|riavvi(?:a|alo)|mostr(?:a|ami)|ricord(?:a|ami|ati)|segn(?:a|ami|alo|ati|atelo)|aggiung(?:i|ici|imi)|'
    + 'impost(?:a|ami)|svegliami|chiam(?:a|ami|alo|ala)|legg(?:i|imi)|controll(?:a|ami)|cre(?:a|ami)|spieg(?:a|ami)|traduc(?:i|imi)|salt(?:a|alo)|'
    + 'riduc(?:i|ilo|ila)|ingrandisc(?:i|ilo|ila)|minimizz(?:a|ala)|massimizz(?:a|ala)|spost(?:a|ati|alo|ala)|vai|portami|riproduci|attiv(?:a|ala|alo)|'
    + 'disattiv(?:a|ala|alo)|scaric(?:a|ami)|guard(?:a|ami)|elimin(?:a|alo)|cancell(?:a|alo|ala)|rispond(?:i|igli|ile)|blocc(?:a|alo)|pulisc(?:i|imi)|'
    + 'regol(?:a|ala)|disegn(?:a|ami)|gener(?:a|ami)|copi(?:a|alo)|salv(?:a|alo|ala)|stamp(?:a|ami)|invi(?:a|agli)|digli|dille|lanci(?:a|ami)|passa|'
    + 'volume\\s+(?:al?|su|gi[uù]|pi[uù]|di)|timer\\s+(?:di|da|per)|pausa\\s+(?:la\\s+)?musica|silenzi(?:a|ami)|zittisci|muta|smuta|riattiv(?:a|ala|alo)|suona(?:mi)?|registra|'
    + 'organizz(?:a|ami)|prepar(?:a|ami)|calcol(?:a|ami)|correggi(?:lo|la|mi)?|programm(?:a|ami)|riassum(?:i|imi)|smett(?:i|ila)|torna|prendi|installa';
  const DOMANDE = "che (?:tempo|ore?|giorno|cosa)|quant[oaie]\\b|quando\\b|cosa\\b|com[e']|dov[e']|chi\\b|quali?\\b";
  const STACCO = rx(`\\s*(?:[,;.!]\\s*(?:e\\s+)?(?:anche\\s+)?(?:poi\\s+|dopo\\s+|quindi\\s+)?|\\s(?:e\\s+)?(?:poi|dopodich[eé]|infine)\\s+|\\se\\s+(?:anche\\s+|dopo\\s+|adesso\\s+)?)`
    + `(?=(?:mi\\s+)?(?:${VERBI}|${DOMANDE})\\b)`, 'giu');
  const VERBO = rx(`^(?:mi\\s+|puoi\\s+|per favore\\s+)?(?:${VERBI})\\b`);
  const DOMANDA = rx(`^(?:${DOMANDE})`);
  // dopo questi comincia un contenuto a parole libere («scrivi a Luca che arrivo e porto il pane»): non si taglia
  const DETTATURA = rx("^\\W*(?:morgana\\W+|ehi\\W+|per favore\\W+|mi\\s+|puoi\\s+)*(?:scriv\\w*|mand\\w*|invi\\w*|rispond\\w*|digli|dille|segna\\w*|annot\\w*|appunt\\w*|ricord\\w*|traduc\\w*|cre[ai]\\w*|"
    + "programm\\w*|gener\\w*|disegn\\w*|raccont\\w*|chied\\w*|quando|se|appena|ogni|prima|dopo|fai (?:una?|il|la|un'|finta)|fammi (?:una?|il|la|un')|svegliami|"
    + 'impar\\w*|immagin\\w*|spieg\\w*|cerca\\w*|calcol\\w*|organizz\\w*|prepar\\w*|modific\\w*|cambi\\w*|aggiung\\w*|corregg\\w*|costru\\w*|progett\\w*)\\b');
  const CHIAMATA = rx('^\\W*(?:ehi\\W+|ok\\W+|senti\\W+|allora\\W+)*morgana\\b\\W*');

  // Le cose chieste in una frase, una per una; la frase intera se è una sola (o se dentro c'è un testo dettato)
  function parti(testo) {
    const intera = spazi(testo).replace(CHIAMATA, '').trim();
    if (intera.length < 9 || intera.length > 260 || rx('[«"“].*\\b(e|poi)\\b.*[»"”]').test(intera)) return [intera];
    const pezzi = intera.split(STACCO).map((p) => togliAiLati(p || '', ' ,;.')).filter(Boolean);
    if (pezzi.length < 2 || pezzi.length > 8) return [intera];
    // un testo dettato o una condizione può contenere altri verbi: si taglia solo se è l'ultima cosa detta
    if (pezzi.slice(0, -1).some((p) => DETTATURA.test(p))) return [intera];
    if (!VERBO.test(pezzi[0]) && !DOMANDA.test(pezzi[0])) return [intera];
    return pezzi;
  }
  // «apri Spotify e Discord» → [«apri Spotify», «apri Discord»]; [] se non è così
  function stessoVerbo(pezzo) {
    const m = String(pezzo || '').match(/^(apri|avvia|chiudi|accendi|spegni|lancia)\s+(.+)$/i);
    const cose = m ? m[2].split(/\s*,\s*|\s+e\s+(?:poi\s+)?/) : [];
    return cose.length < 2 || cose.length > 4 || cose.some((c) => !c || parole(c).length > 4) ? [] : cose.map((c) => `${m[1]} ${c}`);
  }
  function notaParti(testo) {
    const pezzi = parti(testo);
    return pezzi.length < 2 ? '' : `\n\n[Nota automatica, l'utente non la vede: sono ${pezzi.length} richieste in una: ${pezzi.map((p, i) => `${i + 1}) ${p}`).join('; ')}. Falle tutte, in quest'ordine, e rispondi una volta sola.]`;
  }

  // --- Le correzioni ----------------------------------------------------------------------------------------------------
  const CORREZIONE_ENTRO = 600;  // secondi: oltre, «intendevo…» non parla più dell'ultima richiesta
  const NIENTE = rx('^(?:no+ )*(niente|nulla|grazie|no+$|basta|lascia (stare|perdere)|annulla|fa niente|non importa|tranquilla|stop|aspetta|ferma|va bene|ok)\\b');
  const INTENDEVO = rx("^\\W*(?:(?:no+|ma|scusa|aspetta|ehm|morgana)\\W+)*(?:io\\s+)?(?:intendevo|intendo|volevo dire|volevo|dicevo|(?:ti\\s+)?(?:avevo|ho)\\s+(?:detto|chiesto)|era|"
    + 'parlavo di|mi riferivo a)\\s+(?:dire\\s+|di\\s+)?(?<x>.+?)\\W*$', 'isu');
  const NON_MA = rx('^\\W*(?:no+\\W+)?non\\s+(?:ho detto\\s+|intendevo\\s+|volevo\\s+|era\\s+)?(?<no>[^,;]{2,40}?)\\s*[,;]?\\s+(?:ma|bens[iì]|intendevo|ho detto|volevo|era)\\s+(?<si>.+?)\\W*$');
  const SI_NON = rx('^\\W*(?:no+\\W+)?(?:ho detto\\s+|intendevo\\s+|volevo\\s+|era\\s+)?(?<si>[^,;]{2,60}?)\\s*[,;]\\s*(?:e\\s+)?non\\s+(?<no>[^,;]{2,40}?)\\W*$');
  const NO_BREVE = rx('^\\W*no+[\\s,.!]+(?<x>[^?]{2,160}?)\\W*$');
  const HAI_CAPITO = rx('\\bhai capito\\s+(?<no>[^,;.]{2,40}?)[\\s,;.]+(?:ma|invece)?\\s*(?:io\\s+)?(?:ho detto|intendevo|dicevo|era)\\s+(?<si>.+?)\\W*$');
  const ORA = "(?:alle |all'|le |ore |dalle )?\\d{1,2}(?:[:.]\\d{2}| e (?:mezza|un quarto|\\d{1,2}))?(?: (?:di|del) (?:mattina|pomeriggio|sera|notte))?";
  const GIORNO = '(?:oggi|domani|dopodomani|stasera|stamattina|stanotte|luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|sabato|domenica)';

  function piuSimile(cosa, frase, minimo) {  // il pezzo di `frase` (da una a tre parole) che somiglia di più a `cosa`
    const p = frase.match(rx("[\\w':]+", 'gu')) || [], quante = parole(cosa).length;
    let meglio = ['', 0];
    for (const n of new Set([Math.max(1, quante - 1), quante, quante + 1])) {
      for (let i = 0; i + n <= p.length; i++) {
        const pezzo = p.slice(i, i + n).join(' '), voto = somiglia(cosa, pezzo);
        if (voto > meglio[1] && piana(pezzo) !== piana(cosa)) meglio = [pezzo, voto];
      }
    }
    return meglio[1] >= minimo ? meglio[0] : '';
  }
  function mettiAlPosto(frase, vecchio, nuovo) {
    const p = (vecchio.match(rx("[\\w']+", 'gu')) || []).map(scappa).join('\\W+');
    return p ? frase.replace(rx(`(?<!\\w)${p}(?!\\w)`), () => nuovo) : frase;
  }
  // La frase corregge la richiesta di prima? { rifatta: la richiesta giusta ('' se non si può ricostruire), sentito,
  // giusto, detta: cosa ha precisato }; null se non è una correzione. `quando` in secondi.
  function correzione(testo, precedente, quando = 0) {
    testo = spazi(testo); precedente = spazi(precedente);
    if (!testo || !precedente || testo.length > 200 || testo.endsWith('?') || (quando && Date.now() / 1000 - quando > CORREZIONE_ENTRO)) return null;
    if (NIENTE.test(piana(testo)) && parole(testo).length > 1 && !rx('\\b(intend|detto|volevo|non)\\w*').test(testo)) return null;
    for (const regola of [HAI_CAPITO, NON_MA, SI_NON]) {
      const m = testo.match(regola)?.groups;
      if (!m) continue;
      const sbagliata = piana(precedente).includes(piana(m.no)) ? m.no.trim() : piuSimile(m.no, precedente, 0.62);
      if (sbagliata && piana(m.si) !== piana(sbagliata) && parole(m.si).length <= 8) {
        return { rifatta: mettiAlPosto(precedente, sbagliata, m.si.trim()), sentito: sbagliata, giusto: m.si.trim(), detta: m.si.trim() };
      }
    }
    let m = testo.match(INTENDEVO)?.groups, chiara = true;
    if (!m) { m = testo.match(NO_BREVE)?.groups; chiara = false; }
    if (!m || NIENTE.test(piana(m.x))) return null;
    const cosa = togliAiLati(m.x, ' .,;');
    // l'ora o il giorno giusto: si cambia quello
    for (const tipo of [ORA, GIORNO]) {
      if (!intero(tipo).test(cosa)) continue;
      const vecchia = precedente.match(rx(`(?<![\\w:])${tipo}(?![\\w:])`)), detta = { sentito: '', giusto: '', detta: cosa }, PRIMA = /^(alle |all'|le |ore |dalle )/i;
      if (!vecchia) return { rifatta: `${precedente.replace(/[ .!?]+$/, '')} ${cosa}`, ...detta };
      const articolo = vecchia[0].match(PRIMA), nuova = !articolo || PRIMA.test(cosa) ? cosa : articolo[1] + cosa;
      return { rifatta: (precedente.slice(0, vecchia.index) + nuova + precedente.slice(vecchia.index + vecchia[0].length)).trim(), ...detta };
    }
    // una parola capita male: quella che le somiglia nella richiesta di prima («glock» → «Grok»)
    if (parole(cosa).length <= 3) {
      const sentito = piuSimile(cosa, precedente, chiara ? 0.56 : 0.66);
      if (sentito) return { rifatta: mettiAlPosto(precedente, sentito, cosa), sentito, giusto: cosa, detta: cosa };
    }
    // «no, mettila più piano»: è una richiesta nuova, che parte da quella di prima
    return chiara || parole(cosa).length >= 2 ? { rifatta: '', sentito: '', giusto: '', detta: cosa } : null;
  }
  // (sul telefono non c'è chi toglie il promemoria sbagliato di prima: lo si dice al cervello)
  const notaCorrezione = (c, precedente) => (c.rifatta
    ? `\n\n[Nota automatica, l'utente non la vede: sta correggendo la richiesta di prima. Quella giusta è: «${c.rifatta.slice(0, 300)}». Falla adesso così, senza scusarti a lungo e senza ripetere la risposta sbagliata. Se prima avevi già salvato qualcosa di sbagliato (promemoria, lista, spesa), toglilo.]`
    : `\n\n[Nota automatica, l'utente non la vede: la risposta di prima non era quella che voleva. Aveva chiesto «${precedente.slice(0, 200)}» e ora precisa «${c.detta.slice(0, 200)}»: metti insieme le due frasi e fai quello che voleva davvero, in un altro modo.]`);
  // La stessa richiesta detta di nuovo dopo poco: di solito la prima volta non era andata
  function ripetuta(testo, precedente, quando) {
    const a = piana(testo).slice(0, 400), b = piana(precedente).slice(0, 400), fa = Date.now() / 1000 - (quando || 0);
    return !!a && !!b && parole(a).length >= 4 && fa > 0 && fa < 180 && somiglianza(a, b) >= 0.82;
  }
  const NOTA_RIPETUTA = "\n\n[Nota automatica, l'utente non la vede: ha appena ripetuto la stessa richiesta, quindi la risposta di prima non gli è bastata (o non è successo niente). Non dire le stesse parole: controlla se è andata a buon fine e, se no, prova con un altro strumento o dimmi cosa manca.]";

  // --- I modi di dire dell'utente ---------------------------------------------------------------------------------------
  const VIRG = '[«"“\'‘]?', VIRG2 = '[»"”\'’]?';
  const INSEGNA = rx('^\\W*(?:morgana\\W+)?(?:(?:ricordati|ricorda|impara|sappi|tieni a mente)\\s+che\\s+)?(?:(?:quando|se|ogni volta che)\\s+(?:io\\s+)?(?:ti\\s+)?(?:dico|scrivo|chiedo|parlo di|nomino)|per|con)\\s+'
    + `${VIRG}(?<x>.{2,60}?)${VIRG2}\\s*,?\\s+(?:io\\s+)?(?:intendo(?:\\s+dire)?|voglio dire|vuol dire|significa|sto parlando di|mi riferisco a|devi (?:capire|intendere))\\s+(?:di\\s+)?`
    + `${VIRG}(?<y>.{2,200}?)${VIRG2}\\W*$`, 'isu');
  const ELENCO = intero('(quali|che|dimmi i|elenca i|mostrami i) (miei )?modi di dire( miei)?( (conosci|sai|hai imparato|ti ho insegnato))?|(che|quali) (parole|espressioni) (mie )?ti ho insegnato');
  const DIMENTICA = rx(`^\\W*(?:morgana\\W+)?(?:dimentica|togli|cancella)\\s+(?:il modo di dire|l'espressione|la parola)\\s+${VIRG}(?<x>.+?)${VIRG2}\\W*$`);
  // chiavi, password e numeri di carta: non si tengono (come riservato.py)
  const SEGRETI = /\b(?:sk|rk|pk|gsk|hf|gh[oprsu]|github_pat|xox[abprs])[-_][\w-]{16,}|\bAIza[\w-]{30,}|\beyJ[\w-]{8,}\.|\b(?:password|passwd|pwd|passcode|parola d'ordine|pin|api[ _-]?key|token|secret)\s*[:=]\s*["']?[^\s"',;]{4,}|(?<![\d.,])[3-6]\d{3}(?:[ -]?\d){9,15}(?![\d.,])/i;
  const segreto = (t) => SEGRETI.test(String(t || ''));

  // Le frasi con cui l'utente insegna, chiede o toglie i suoi modi di dire → { testo, cambi }; null se parla d'altro
  function comando(testo, modi = []) {
    testo = spazi(testo);
    let m = testo.length < 330 && !testo.includes('?') ? testo.match(INSEGNA)?.groups : null;
    if (m && !rx('^(?:quest|quell|favore|me\\b|te\\b)').test(m.x)) {
      const frase = togliAiLati(m.x, ' «»"\'“”.,;:'), vuol_dire = togliAiLati(spazi(m.y), ' «»"“”.,;:');
      if (segreto(frase) || segreto(vuol_dire)) return { testo: "Questo non lo tengo: c'è dentro una password o una chiave.", cambi: [] };
      if (parole(frase).length === 1 && parole(vuol_dire).length <= 2 && somiglia(frase, vuol_dire) >= 0.6 && piana(frase).length >= 3) {
        // una parola sentita male, non un modo di dire: si corregge già in ascolto
        return { testo: `D'accordo: quando sento «${frase}» capisco «${vuol_dire}».`, cambi: [{ tipo: 'correzione', sentito: frase, giusto: vuol_dire }] };
      }
      return { testo: `Imparato: quando dici «${frase}» intendi «${vuol_dire}».`, cambi: [{ tipo: 'modo', frase, vuol_dire }] };
    }
    m = testo.match(DIMENTICA)?.groups;
    if (m) {
      return modi.some((x) => piana(x.frase) === piana(m.x)) ? { testo: `Dimenticato: «${m.x}» torna una frase normale.`, cambi: [{ tipo: 'togli_modo', frase: m.x }] }
        : { testo: `«${m.x}» non è tra i modi di dire che mi hai insegnato.`, cambi: [] };
    }
    if (ELENCO.test(piana(testo))) {
      return { testo: modi.length ? `Quelli che mi hai insegnato: ${modi.slice(-12).map((x) => `«${x.frase}» = ${x.vuol_dire}`).join('; ')}.`
        : 'Ancora nessuno. Insegnamene uno così: «quando dico la solita intendo la mia playlist preferita».', cambi: [] };
    }
    return null;
  }
  // [la frase con i modi di dire tradotti, nota per il cervello]
  function espandi(testo, modi = []) {
    const detta = piana(testo);
    if (!modi.length || !detta) return [testo, ''];
    const senzaNome = detta.replace(/^(?:ehi |ok |senti )*(?:morgana )?|( morgana| per favore| grazie)+$/g, '').trim();
    for (const m of [...modi].sort((a, b) => b.frase.length - a.frase.length)) {
      const frase = piana(m.frase);
      if (!frase) continue;
      if (senzaNome === frase) return [m.vuol_dire, `\n\n[Nota automatica, l'utente non la vede: ha detto «${m.frase}», che per lui vuol dire «${m.vuol_dire}».]`];
      if (new RegExp(`\\b${scappa(frase)}\\b`).test(detta)) {
        return [VERBO.test(m.vuol_dire) ? testo : mettiAlPosto(testo, m.frase, m.vuol_dire), `\n\n[Nota automatica, l'utente non la vede: per lui «${m.frase}» vuol dire «${m.vuol_dire}».]`];
      }
    }
    return [testo, ''];
  }

  // --- Le regole dette in chiaro (vedi imparare.py) -----------------------------------------------------------------------
  const REGOLA = rx("\\b(d['’ ]?ora in (poi|avanti)|da (ora|adesso|oggi) in (poi|avanti)|la prossima volta|le prossime volte|(ogni|tutte le) volt[ae] che|"
    + 'non (lo |la |mi |ti |ci )*(\\w+ ){1,5}(mai )?pi[uù]\\b|non .{2,40} mai pi[uù]|(ricordati|impara|tieni a mente|tieni presente|sappi) (sempre )?(che|di)\\b|'
    + '(devi|dovresti) sempre|non devi mai|preferisco (sempre |di solito )?(che|se|quando)|di solito (voglio|preferisco|mi piace))');
  // non sono regole: promemoria, automazioni, permessi e impostazioni hanno già il loro posto
  const NON_REGOLA = rx("\\?\\s*$|\\b(ricordati|ricordami) di (?!non\\b)|\\b(alle|tra) \\d|\\bnon (ce la faccio|posso|riesco|so|ne posso|voglio|c'[eè]|ho|sono|sto|mi (va|ricordo|serve)) .{0,20}pi[uù]\\b|"
    + '\\b(luc[ei]|tapparell|serrand|termostat|riscaldament|cancello|password|pin|codice)\\b|quando (arrivo|esco|torno|apro|chiudo|si (apre|chiude))|'
    + '\\b(la voce|non disturb|chiamarmi|chiamami)\\b');
  // La regola che l'utente ha appena dato, pronta da tenere; '' se la frase non ne contiene una
  function regolaDetta(testo, nome = 'L\'utente') {
    let t = spazi(testo);
    const quante = parole(t).length;
    if (quante < 4 || quante > 45 || !REGOLA.test(t) || NON_REGOLA.test(t) || segreto(t)) return '';
    t = togliAiLati(t.replace(rx('^\\W*(?:(?:no|ok|ehi|senti|allora|morgana|per favore)\\W+)+'), ''), ' .!');
    return `${nome} ha detto: «${t.slice(0, 240)}»`;
  }
  const VUOTE = new Set(`alla alle allo agli anche ancora adesso avere bene cosa come dalla dalle della delle dello degli dopo dove essere fare farlo fatto favore
grazie hanno mettere metti molto morgana nella nelle nello negli oggi ogni ora perche piu poco prima puoi quale quali quando quanto quella quelle quelli quello questa
queste questi questo sempre senza sono sono stai state stato sulla sulle tutto tutta tutti utente vuole vorrei voglio dimmi fammi utente assistente preferisce apprezza
deve devono mentre invece chiede quindi tipo solo`.split(/\s+/));
  const radici = (testo) => new Set(piana(testo).split(' ').filter((p) => p.length > 3 && !VUOTE.has(p) && !/^\d+$/.test(p)).map((p) => p.slice(0, 5)));
  const comuni = (a, b) => [...a].filter((p) => b.has(p)).length;
  // I ricordi (anche vecchi) che parlano della richiesta e che nelle istruzioni non ci sono già
  function ricordiUtili(testo, tutti = [], giaDetti = '', quanti = 5) {
    const cercate = radici(testo);
    if (!cercate.size) return [];
    const presenti = giaDetti.split('\n').filter((r) => r.trim()).map(radici), gia = piana(giaDetti), trovati = [];
    tutti.forEach((riga, n) => {
      const sue = radici(riga), quante = comuni(cercate, sue);
      if (!quante || gia.includes(piana(riga)) || presenti.some((p) => p.size && comuni(sue, p) / Math.max(1, sue.size) >= 0.75)) return;
      trovati.push([quante / (cercate.size ** 0.5 * sue.size ** 0.3), n, riga]);
    });
    return trovati.sort((a, b) => b[0] - a[0] || b[1] - a[1]).filter(([voto]) => voto >= 0.3).slice(0, quanti).map((x) => x[2]);
  }
  // Due regole che dicono la stessa cosa, anche con altre parole (vale l'ultima)
  function simili(a, b) {
    const ra = radici(a), rb = radici(b);
    if (!ra.size || !rb.size) return piana(a) === piana(b);
    const c = comuni(ra, rb);
    return (c / (ra.size + rb.size - c) >= 0.62 && Math.min(ra.size, rb.size) >= 3) || somiglianza(piana(a), piana(b)) >= 0.86;
  }
  // La parola «sentita male» l'utente la usa davvero (l'ha detta anche in altre richieste)? Allora non si cambia sempre
  function parolaSua(parola, precedente, frasi = []) {
    const p = piana(parola);
    if (p.length < 4 || /^\d+$/.test(p)) return true;
    const intera = rx(`(?<!\\w)${scappa(String(parola).toLowerCase())}(?!\\w)`);
    return frasi.some((f) => intera.test(String(f).toLowerCase()) && piana(f) !== piana(precedente));
  }

  (typeof window === 'undefined' ? globalThis : window).capire = { piana, somiglia, parti, stessoVerbo, notaParti, correzione, notaCorrezione, ripetuta, NOTA_RIPETUTA,
    comando, espandi, regolaDetta, ricordiUtili, simili, parolaSua, segreto };

  // aperta la pagina, nei momenti liberi si preparano le regole: la prima frase non aspetta
  const inAttesa = daPreparare;
  daPreparare = null;
  if (typeof requestIdleCallback === 'function') {
    const alcune = (d) => { do inAttesa.pop()?.(); while (inAttesa.length && d.timeRemaining() > 5); if (inAttesa.length) requestIdleCallback(alcune); };
    setTimeout(() => requestIdleCallback(alcune), 2000);
  }
})();
