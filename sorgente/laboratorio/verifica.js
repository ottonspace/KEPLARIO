/* Keplario · laboratorio: «Controlla il tuo risultato» e i passaggi con i numeri di chi usa la pagina (oggetto K.verifica).
   Il costruttore mette questo file dopo kit.js in ogni pagina.

   Una pagina scrive le formule una volta sola, come testo:  'v_p = sqrt(mu*(2/r_p - 1/a))'.  Dalla stessa formula vengono
   - il passaggio scritto con i simboli e quello con i numeri;
   - il valore da confrontare con quello di chi usa la pagina;
   - gli errori tipici: la formula si rifà togliendo una radice, scambiando un segno, usando la quota al posto del raggio, i metri al posto
     dei chilometri, i radianti al posto dei gradi... Se uno di questi conti dà proprio il numero scritto, la pagina lo dice.
   Non è un'ipotesi generica: ogni causa mostrata è stata calcolata e dà quel numero.

   K.verifica(host, { righe: ['oo1', 'oo2'], simboli, foglio })
     righe     contenitori riempiti con K.rows: le loro righe sono i risultati che si possono controllare. Una riga che comincia
               con '@v_p' (['@v_p', etichetta, valore, unità, nota, classe]) ha anche i passaggi, quelli della grandezza v_p del foglio
     simboli   { v_p: ['v<sub>p</sub>', 'km/s', 'Velocità al perigeo', 'Speed at perigee', opzioni] }; opzioni: { diam: 1 } un raggio che si può
               confondere con il diametro, { quota: 1 } una quota
     Un tasto con data-vk="vo" porta al riquadro con id vo, ed è spento finché non ci sono risultati da controllare.
     foglio    () => { dati: { h_p: 400 }, passi: ['r_p = R + h_p', …], scambi: [['r_p', 'r_a']] } oppure null
   Nelle formule gli angoli sono in gradi: sin(i) vuol dire il seno di i gradi, asin dà gradi; rad(x) e deg(x) convertono e si vedono nei passaggi.
   K.verifica.calc(foglio) → { nome: valore }: serve alle prove interne delle pagine. */
K.verifica = (() => {
  const t = K.t, TAU = 2 * Math.PI, R2D = 180 / Math.PI, NB = '\u00a0';

  /* ---------- formule: dal testo all'albero ---------- */
  const PARSED = new Map();
  function parse(src) {
    if (PARSED.has(src)) return PARSED.get(src);
    const T = src.match(/\d+\.?\d*(?:e[+-]?\d+)?|[A-Za-z_]\w*|[-+*/^(),]/g) || []; let k = 0;
    const eat = c => { if (T[k] !== c) throw new Error('formula: «' + c + '» atteso in ' + src); k++; };
    const sum = () => { let a = prod(); while (T[k] === '+' || T[k] === '-') { const o = T[k++]; a = { t: o, a, b: prod() }; } return a; };
    const prod = () => { if (T[k] === '-') { k++; return { t: 'neg', a: prod() }; } let a = pow(); while (T[k] === '*' || T[k] === '/') { const o = T[k++]; a = { t: o, a, b: T[k] === '-' ? (k++, { t: 'neg', a: pow() }) : pow() }; } return a; };
    const pow = () => { const a = atom(); if (T[k] !== '^') return a; k++; const neg = T[k] === '-' ? (k++, -1) : 1, b = atom(); return { t: '^', a, b: neg < 0 ? { t: 'neg', a: b } : b }; };
    const atom = () => {
      const x = T[k++]; if (x === '(') { const a = sum(); eat(')'); return a; }
      if (/^\d/.test(x)) return { t: 'n', v: +x };
      if (x === 'pi') return { t: 'pi' };
      if (T[k] === '(') { k++; const a = [sum()]; while (T[k] === ',') { k++; a.push(sum()); } eat(')'); return { t: 'f', f: x, a }; }
      if (!/^[A-Za-z_]/.test(x || '')) throw new Error('formula: ' + src);
      return { t: 's', id: x };
    };
    const r = sum(); if (k !== T.length) throw new Error('formula: resto in ' + src);
    PARSED.set(src, r); return r;
  }
  function step(s) { if (typeof s !== 'string') return s; const k = s.indexOf('='); return { id: s.slice(0, k).trim(), e: parse(s.slice(k + 1)) }; }

  /* ---------- calcolo ---------- */
  function keplerE(M, e) { const E = K.kepler(((M / R2D) % TAU + TAU) % TAU, e); return E * R2D; }
  const FN = {
    sqrt: Math.sqrt, cbrt: Math.cbrt, abs: Math.abs, exp: Math.exp, ln: Math.log, log10: Math.log10, sinh: Math.sinh, cosh: Math.cosh, tanh: Math.tanh,
    asinh: Math.asinh, acosh: Math.acosh, atanh: Math.atanh, min: Math.min, max: Math.max, rad: x => x / R2D, deg: x => x * R2D, kepE: keplerE, giro: x => (x % 360 + 360) % 360,
  };
  const FX = {};      // funzioni della pagina, per i conti che si fanno per tentativi: FX.machE = { f: (eps, g) => …, scrivi: ([a, b]) => testo }
  const DIR = { sin: 1, cos: 1, tan: 1 }, INV = { asin: 1, acos: 1, atan: 1, atan2: 1 };
  function ev(n, v, o) {      // o.rad: la calcolatrice è rimasta in radianti
    switch (n.t) {
      case 'n': return n.v; case 'pi': return Math.PI;
      case 's': if (!(n.id in v)) throw new Error('manca ' + n.id); return v[n.id];
      case 'neg': return -ev(n.a, v, o);
      case '+': return ev(n.a, v, o) + ev(n.b, v, o); case '-': return ev(n.a, v, o) - ev(n.b, v, o);
      case '*': return ev(n.a, v, o) * ev(n.b, v, o); case '/': return ev(n.a, v, o) / ev(n.b, v, o);
      case '^': return Math.pow(ev(n.a, v, o), ev(n.b, v, o));
      case 'f': {
        const a = n.a.map(x => ev(x, v, o)), k = o && o.rad ? 1 : R2D;
        if (DIR[n.f]) return Math[n.f](a[0] / k);
        if (INV[n.f]) return Math[n.f](...a) * k;
        if (n.f === 'rad' && o && o.gradi) return a[0];
        if (FX[n.f]) return FX[n.f].f(...a);
        if (!FN[n.f]) throw new Error('funzione ' + n.f); return FN[n.f](...a);
      }
    }
  }
  const syms = (n, s) => { s = s || new Set(); if (n.t === 's') s.add(n.id); else { if (n.a) (Array.isArray(n.a) ? n.a : [n.a]).forEach(x => syms(x, s)); if (n.b) syms(n.b, s); } return s; };
  function run(F, steps, opt) {      // opt: { id: valore imposto dopo il calcolo } non serve; opt.rad come in ev
    const v = Object.assign({}, F.dati, opt && opt.dati);
    for (const s of steps) { try { v[s.id] = ev(s.e, v, opt); } catch (e) { v[s.id] = NaN; } }
    return v;
  }
  function closure(F, id) {      // i passi che servono per arrivare a id, nell'ordine del foglio
    const P = F.P, need = new Set([id]), out = [];
    for (let k = P.length - 1; k >= 0; k--) if (need.has(P[k].id)) { need.delete(P[k].id); out.unshift(P[k]); syms(P[k].e).forEach(x => need.add(x)); }
    const usati = []; out.forEach(s => syms(s.e).forEach(x => { if (need.has(x) && !usati.includes(x)) usati.push(x); }));      // i dati nell'ordine in cui servono
    return { steps: out, dati: usati.filter(x => x in F.dati) };
  }
  // nomi più corti per il menu, quando quello della riga non ci sta su un telefono stretto
  const CORTI = {
    'Longitudine eclittica λ (della data)': 'Longitudine eclittica λ',
    'Antenna che trasmette (satellite)': 'Antenna che trasmette',
    'Richiesto, con la perdita di implementazione': 'Richiesto, con le perdite',
    'Orologio a terra (rotazione e schiacciamento)': 'Orologio a terra',
    'Errore di posizione in un giorno, senza correzione': 'Errore in un giorno',
    'Distanza per un errore di tempo di 10 ns': 'Distanza per 10 ns',
    'Doppler con tutta la velocità orbitale': 'Doppler a velocità piena',
    'Crescita della perturbazione 1/σ': 'Crescita 1/σ',
    'Accumulo per una coppia ciclica': 'Accumulo, coppia ciclica',
    'Accumulo per una coppia costante': 'Accumulo, coppia costante',
    'Accelerazione angolare dai disturbi': 'Accelerazione dai disturbi',
    'Massa a secco con i margini': 'Massa a secco e margini',
    'La Stazione deve essere avanti di almeno': 'Vantaggio della Stazione',
    'Neighbouring tracks at the equator': 'Neighbouring tracks',
    'Julian centuries from J2000.0 T': 'Julian centuries T',
    'Transmitting antenna (spacecraft)': 'Transmitting antenna',
    'Required, with implementation loss': 'Required, with losses',
    'Ground clock (rotation and flattening)': 'Ground clock',
    'Position error in one day, uncorrected': 'Error in one day',
    'Distance for a timing error of 10 ns': 'Distance for 10 ns',
    'Doppler with the full orbital speed': 'Doppler at full speed',
    'Largest Doppler seen from the ground': 'Largest Doppler',
    'Plate restrained in two directions': 'Plate, two directions',
    'Angular acceleration from the disturbances': 'Acceleration, disturbances',
    'The Station must be ahead by at least': 'Station lead',
  };
  function ready(f) { return f && !f.P ? Object.assign(f, { P: (f.passi || []).filter(Boolean).map(step) }) : f; }
  const calc = f => run(ready(f), f.P);
  // i passi quando i dati possono essere diversi: dalle regole ('m_f = m_0 - m_p', 'm_f = m_p/(R - 1)', …) prende, nell'ordine, quelle che servono a ricavare ciò che manca
  function catena(F, regole) {
    const noti = new Set(Object.keys(F.dati).concat(F.passi.map(s => step(s).id))); let ch = true;
    while (ch) { ch = false; for (const s of regole) { const q = step(s); if (noti.has(q.id) || ![...syms(q.e)].every(x => noti.has(x))) continue; F.passi.push(s); noti.add(q.id); ch = true; } }
    F.noti = noti; return F;
  }

  /* ---------- scrittura ---------- */
  const strip = s => /[.,]\d/.test(s) ? s.replace(/([.,]\d*?)0+(?=$|·)/, '$1').replace(/[.,](?=$|·)/, '') : s;
  const nf = (x, n) => strip(K.sig(x, n || 7)).replace(/ /g, NB);
  function prec(n) { return n.t === '+' || n.t === '-' ? 1 : n.t === 'neg' ? 1.5 : n.t === '*' || n.t === '/' || (n.t === 'f' && (n.f === 'rad' || n.f === 'deg')) ? 2 : n.t === '^' ? 3 : 4; }
  const FNAME = { ln: 'ln', log10: 'log₁₀', sinh: 'sinh', cosh: 'cosh', tanh: 'tanh', asinh: 'arcsinh', acosh: 'arccosh', atanh: 'arctanh', asin: 'arcsin', acos: 'arccos', atan: 'arctan', atan2: 'arctan2', min: 'min', max: 'max' };
  // leaf(id) → [testo, precedenza]; num: vero nella riga con i numeri (il per è un punto)
  function show(n, leaf, num) {
    const go = x => x.t === 's' ? leaf(x.id) : [draw(x), prec(x)], par = (x, p) => { const [s, q] = go(x); return q < p ? '(' + s + ')' : s; };
    function draw(x) {
      switch (x.t) {
        case 'n': return nf(x.v, 10); case 'pi': return 'π'; case 's': return leaf(x.id)[0];
        case 'neg': return '−' + par(x.a, 2);
        case '+': return par(x.a, 1) + ' + ' + par(x.b, 1.6); case '-': return par(x.a, 1) + ' − ' + par(x.b, 2);
        case '*': return par(x.a, 2) + (num || x.b.t === 'n' || (x.b.t === '/' && x.b.a.t === 'n') ? NB + '· ' : ' ') + par(x.b, 2);
        case '/': return par(x.a, 2) + '/' + par(x.b, 3);
        case '^': if (x.a.t === 'f' && DIR[x.a.f]) return x.a.f + '<sup>' + draw(x.b) + '</sup>(' + go(x.a.a[0])[0] + ')'; return par(x.a, 4) + '<sup>' + draw(x.b) + '</sup>';
        case 'f': {
          const a = x.a.map(y => go(y)[0]);
          if (x.f === 'sqrt' || x.f === 'cbrt') return (x.f === 'sqrt' ? '√' : '∛') + (x.a[0].t === 's' && !num ? a[0] : '(' + a[0] + ')');
          if (x.f === 'abs') return '|' + a[0] + '|';
          if (x.f === 'exp') return 'e<sup>' + a[0] + '</sup>';
          if (x.f === 'rad') return par(x.a[0], 2) + (num ? NB + '· ' : ' ') + 'π/180';
          if (x.f === 'deg') return par(x.a[0], 2) + (num ? NB + '· ' : ' ') + '180/π';
          if (FX[x.f]) return FX[x.f].scrivi(a, num);
          if (x.f === 'kepE') return t('E con E − e sin E = M: M = ', 'E with E − e sin E = M: M = ') + a[0] + ', e = ' + a[1];
          if (x.f === 'giro') return a[0] + t(', riportato fra 0° e 360°', ', brought between 0° and 360°');
          return (FNAME[x.f] || x.f) + '(' + a.join('; ') + ')';
        }
      }
    }
    return go(n)[0];
  }

  /* ---------- unità ---------- */
  const FAM = [
    { m: 1, km: 1e3, cm: 1e-2, mm: 1e-3, 'µm': 1e-6, UA: 149597870700, AU: 149597870700, 'milioni di km': 1e9, 'million km': 1e9 }, { 'm/s': 1, 'km/s': 1e3, 'km/h': 1 / 3.6 }, { s: 1, min: 60, h: 3600, ore: 3600, hours: 3600, d: 86400, giorni: 86400, days: 86400, anni: 31557600, years: 31557600, ms: 1e-3 }, { '°': 1, rad: R2D },
    { 'km²/s²': 1, 'MJ/kg': 1, 'J/kg': 1e-6 }, { 'km²/s': 1, 'm²/s': 1e-6 }, { kg: 1, g: 1e-3, t: 1e3 }, { N: 1, kN: 1e3, MN: 1e6, mN: 1e-3, 'µN': 1e-6 }, { Pa: 1, kPa: 1e3, MPa: 1e6, GPa: 1e9, bar: 1e5 },
    { 'N·s': 1, 'kN·s': 1e3, 'MN·s': 1e6 }, { W: 1, kW: 1e3, MW: 1e6, mW: 1e-3 }, { Hz: 1, kHz: 1e3, MHz: 1e6, GHz: 1e9 }, { J: 1, kJ: 1e3, MJ: 1e6, Wh: 3600, kWh: 3.6e6 }, { 'N·m': 1, 'mN·m': 1e-3, 'µN·m': 1e-6, 'kN·m': 1e3 }, { '°/s': 1, 'rad/s': R2D, 'giri/min': 6, rpm: 6, '°/min': 1 / 60, '°/h': 1 / 3600 },
    { '°/giorno': 1, '°/day': 1, '°/s ': 86400, 'rad/s ': 86400 * R2D }, { 'm²': 1, 'cm²': 1e-4, 'mm²': 1e-6 }, { 'm³': 1, 'l': 1e-3, 'cm³': 1e-6 }, { 'm/s²': 1, 'mm/s²': 1e-3, 'µm/s²': 1e-6, g: 9.80665 }, { 'kg·m²': 1, 'g·cm²': 1e-7 }, { 'Mbit/s': 1e6, 'kbit/s': 1e3, 'bit/s': 1, 'Gbit/s': 1e9 },
    { '': 1, '%': 0.01 },
  ];
  const NOMI = { m: ['metri', 'metres'], km: ['chilometri', 'kilometres'], cm: ['centimetri', 'centimetres'], mm: ['millimetri', 'millimetres'], s: ['secondi', 'seconds'], min: ['minuti', 'minutes'], h: ['ore', 'hours'], d: ['giorni', 'days'], '°': ['gradi', 'degrees'], rad: ['radianti', 'radians'], kg: ['chilogrammi', 'kilograms'], g: ['grammi', 'grams'], t: ['tonnellate', 'tonnes'] };
  const un = u => NOMI[u] ? t(...NOMI[u]) : u;
  const fam = u => FAM.find(f => u in f);
  const usate = { m: 1, km: 1, mm: 1, cm: 1, 'm/s': 1, 'km/s': 1, 'km/h': 1, s: 1, min: 1, h: 1, '°': 1, rad: 1, kg: 1, g: 1, t: 1, N: 1, kN: 1, Pa: 1, MPa: 1, GPa: 1, bar: 1, W: 1, kW: 1, Hz: 1, MHz: 1, GHz: 1, J: 1, kJ: 1, Wh: 1, '°/s': 1, 'rad/s': 1, 'm²': 1, 'cm²': 1, kPa: 1, 'N·s': 1, 'kN·s': 1, 'MN·s': 1, 'km²/s²': 1, 'J/kg': 1, 'mm²': 1, 'mN': 1, 'N·m': 1, 'mN·m': 1, '%': 1 };
  function altre(u) {      // le unità fra cui si può scegliere, quella della pagina per prima
    const f = fam(u); if (!f || u === '') return [u];
    const giorno = u === 'giorni' || u === 'days' || u === 'd', ora = u === 'ore' || u === 'hours';
    return [u].concat(Object.keys(f).filter(x => x !== u && f[x] !== f[u] && x === x.trim() && (usate[x] && !(ora && x === 'h') || x === 'd' && !giorno) && Math.abs(Math.log10(f[x] / f[u])) < 7));
  }

  /* ---------- il numero di chi usa la pagina ---------- */
  function read(s) {      // «7,61», «7612 m/s», «1,2·10^-3» → { x, u, tol: mezza unità dell'ultima cifra, n: cifre significative }
    s = String(s).trim().replace(/−/g, '-').replace(/[⁰¹²³⁴⁵⁶⁷⁸⁹⁻]+/g, (m, k, all) => /10$/.test(all.slice(0, k).trim()) ? '^' + [...m].map(c => '⁰¹²³⁴⁵⁶⁷⁸⁹'.indexOf(c)).map(d => d < 0 ? '-' : d).join('') : m);
    if (!s) return null;
    const m = s.match(/^([-+]?[\d.,' \u00a0\u202f]*\d[.,]?)\s*(?:(?:[×x·*]\s*10\s*\^?\s*|e)([-+]?\d+))?\s*([^\d\s].*)?$/i); if (!m) return { x: NaN };
    let c = m[1].replace(/[\s\u00a0\u202f']/g, ''); const dot = c.lastIndexOf('.'), com = c.lastIndexOf(',');      // stesse regole di K.num
    if (dot >= 0 && com >= 0) c = dot > com ? c.replace(/,/g, '') : c.replace(/\./g, '').replace(',', '.');
    else if ((c.match(/\./g) || []).length > 1) c = c.replace(/\./g, ''); else if ((c.match(/,/g) || []).length > 1) c = c.replace(/,/g, ''); else c = c.replace(',', '.');
    const p = Math.pow(10, +(m[2] || 0)), dec = (c.split('.')[1] || '').length, x = Number(c) * p;
    return { x, u: (m[3] || '').trim(), tol: 0.5 * Math.pow(10, -dec) * p, n: c.replace(/^[-+]?0*\.?0*/, '').replace('.', '').length };
  }

  /* ---------- gli errori tipici ---------- */
  const COST = {      // costanti che i libri arrotondano
    Ru: [8314, 8314.3, 8314.4, 8314.5, 8310, 8315], mu: [398600, 398600.5, 398601, 3.986e5], R: [6378, 6371, 6370, 6378.14, 6380, 6400], g0: [9.81, 9.8, 9.8067, 10], J2: [1.083e-3, 1.0826e-3, 1.08e-3], c: [3e8, 299792.458, 3e5], sigma: [5.67e-8], SF: [1361, 1366, 1367, 1370, 1400], kB: [1.38e-23],
  };
  function* faults(F, C, S) {      // ogni voce: { peso, it, en, passo, val: () => valore di chi } ; S(id) il simbolo scritto
    const lit = n => show(n, id => [S(id), 4], false), st = C.steps, tot = n => n.t === 'n' || n.t === 'pi' || (n.t === '*' || n.t === '/' || n.t === '^') && tot(n.a) && tot(n.b);
    const tempo = n => n.t === 'n' && (n.v === 60 ? ['lasci il tempo in minuti invece di passare ai secondi', 'you leave the time in minutes instead of turning it into seconds'] : n.v === 3600 ? ['lasci il tempo in ore invece di passare ai secondi', 'you leave the time in hours instead of turning it into seconds'] : null);
    const inUn = (k, e) => ({ steps: st.map((s, j) => j === k ? { id: s.id, e } : s) });
    // sostituisce un pezzo dell'albero alla volta
    function* walk(n, put) {
      const sub = (key, idx) => c => { const m = Object.assign({}, n); if (idx == null) m[key] = c; else { m.a = n.a.slice(); m.a[idx] = c; } return put(m); };
      const L = n.a && !Array.isArray(n.a) ? n.a : null, Rr = n.b;
      if (n.t === 'f') {
        if (n.f === 'sqrt') yield [1.6, 'salti la radice quadrata', 'you skip the square root', put(n.a[0])];
        if (n.f === 'cbrt') { yield [1.8, 'salti la radice cubica', 'you skip the cube root', put(n.a[0])]; yield [2, 'fai la radice quadrata invece della cubica', 'you take the square root instead of the cube root', put({ t: 'f', f: 'sqrt', a: n.a })]; }
        if (n.f === 'sin' || n.f === 'cos') { const g = n.f === 'sin' ? 'cos' : 'sin'; yield [2.4, 'usi ' + g + ' al posto di ' + n.f, 'you use ' + g + ' instead of ' + n.f, put({ t: 'f', f: g, a: n.a })]; }
        if (n.f === 'rad') yield [1.4, 'non trasformi ' + lit(n.a[0]) + ' da gradi in radianti', 'you do not turn ' + lit(n.a[0]) + ' from degrees into radians', put(n.a[0])];
        if (n.f === 'deg') yield [1.6, 'lasci ' + lit(n.a[0]) + ' in radianti', 'you leave ' + lit(n.a[0]) + ' in radians', put(n.a[0])];
        if (n.f === 'ln') yield [1.4, 'usi il logaritmo in base 10 al posto di quello naturale', 'you use the base-10 logarithm instead of the natural one', put({ t: 'f', f: 'log10', a: n.a })];
        if (n.f === 'log10') yield [1.4, 'usi il logaritmo naturale al posto di quello in base 10', 'you use the natural logarithm instead of the base-10 one', put({ t: 'f', f: 'ln', a: n.a })];
        for (let j = 0; j < n.a.length; j++) yield* walk(n.a[j], sub('a', j));
        return;
      }
      if (n.t === 'neg') yield [2, 'perdi il segno meno', 'you lose the minus sign', put(L)];
      if (n.t === '^' && n.b.t === 'n') {
        if (n.b.v === 2) yield [1.6, 'non fai il quadrato di ' + lit(L), 'you do not square ' + lit(L), put(L)];
        if (n.b.v === 3) { yield [1.8, 'non fai il cubo di ' + lit(L), 'you do not cube ' + lit(L), put(L)]; yield [1.8, 'fai il quadrato di ' + lit(L) + ' invece del cubo', 'you square ' + lit(L) + ' instead of cubing it', put({ t: '^', a: L, b: { t: 'n', v: 2 } })]; }
        if (n.b.v === 4) { yield [1.8, 'fai il quadrato di ' + lit(L) + ' invece della quarta potenza', 'you square ' + lit(L) + ' instead of taking the fourth power', put({ t: '^', a: L, b: { t: 'n', v: 2 } })]; yield [2, 'fai il cubo di ' + lit(L) + ' invece della quarta potenza', 'you cube ' + lit(L) + ' instead of taking the fourth power', put({ t: '^', a: L, b: { t: 'n', v: 3 } })]; }
      }
      if (n.t === '+' || n.t === '-') {
        const quota = n.t === '+' && L.t === 's' && L.id === 'R' && Rr.t === 's', torna = n.t === '-' && Rr.t === 's' && Rr.id === 'R';
        if (quota) yield [1, 'usi la quota ' + lit(Rr) + ' al posto del raggio, senza aggiungere R', 'you use the altitude ' + lit(Rr) + ' instead of the radius, without adding R', put(Rr)];
        else if (torna) yield [1, 'dai il raggio ' + lit(L) + ' al posto della quota, senza togliere R', 'you give the radius ' + lit(L) + ' instead of the altitude, without subtracting R', put(L)];
        else {
          yield [2.2, n.t === '+' ? 'metti un meno al posto del più davanti a ' + lit(Rr) : 'metti un più al posto del meno davanti a ' + lit(Rr), n.t === '+' ? 'you put a minus instead of the plus before ' + lit(Rr) : 'you put a plus instead of the minus before ' + lit(Rr), put(Object.assign({}, n, { t: n.t === '+' ? '-' : '+' }))];
          if (Rr.t === 'n' && Rr.v === 273.15) yield [1, n.t === '-' ? 'lasci la temperatura in kelvin' : 'lasci la temperatura in gradi Celsius', n.t === '-' ? 'you leave the temperature in kelvin' : 'you leave the temperature in degrees Celsius', put(L)];
          yield [2.2, 'salti il termine ' + lit(Rr), 'you leave out the term ' + lit(Rr), put(L)];
          yield [tot(L) ? 3 : 2.2, 'salti il termine ' + lit(L), 'you leave out the term ' + lit(L), put(n.t === '-' ? { t: 'neg', a: Rr } : Rr)];
        }
      }
      if (n.t === '*') {
        if (L.t === 'n' && (L.v === 10 || L.v === 20) && Rr.t === 'f' && Rr.f === 'log10') yield [1.3, L.v === 20 ? 'usi 10 log al posto di 20 log' : 'usi 20 log al posto di 10 log', L.v === 20 ? 'you use 10 log instead of 20 log' : 'you use 20 log instead of 10 log', put(Object.assign({}, n, { a: { t: 'n', v: 30 - L.v } }))];
        for (const [A, B] of [[L, Rr], [Rr, L]]) if (tempo(A)) yield [1.6, ...tempo(A), put(B)];
        for (const [A, B] of [[L, Rr], [Rr, L]]) if (A.t === 'f' && DIR[A.f] || A.t === '/' && A.a.t === 's' && A.b.t === 'n' && A.b.v === 100) yield [1.9, 'salti il fattore ' + lit(A), 'you leave out the factor ' + lit(A), put(B)];
        if (tot(L)) yield [1.8, 'salti il fattore ' + lit(L), 'you leave out the factor ' + lit(L), put(Rr)];
        for (const [A, B] of [[L, Rr], [Rr, L]]) if (A.t === 's' && A.id === 'g0') yield [1.5, 'salti il fattore ' + lit(A), 'you leave out the factor ' + lit(A), put(B)];
        if (tot(Rr)) yield [1.8, 'salti il fattore ' + lit(Rr), 'you leave out the factor ' + lit(Rr), put(L)];
      }
      if (n.t === '/') {
        if (tot(Rr) || Rr.t === 's' && Rr.id === 'g0') yield [Rr.t === 's' ? 1.5 : 1.8, 'non dividi per ' + lit(Rr), 'you do not divide by ' + lit(Rr), put(L)];
        else if (!tot(L)) yield [2.6, 'scambi sopra e sotto nella frazione ' + lit(n), 'you swap top and bottom in the fraction ' + lit(n), put({ t: '/', a: Rr, b: L })];
      }
      if (L) yield* walk(L, sub('a'));
      if (Rr) yield* walk(Rr, sub('b'));
    }
    for (let k = 0; k < st.length; k++) for (const [peso, it, en, e] of walk(st[k].e, x => x)) yield { peso, scala: /(fattore|dividi per) (10<sup>|\d{3}|\d+[\s\u00a0\u202f]\d{3})/.test(it), it, en, k, steps: inUn(k, e).steps };
    // altre scelte che portano a un altro numero, scritte dal foglio: { id, e: formula ('@' è quella giusta), it, en }
    for (const q of F.varianti || []) { const k = st.findIndex(s => s.id === q.id); if (k < 0) continue; const w = n => n.t === 's' && n.id === 'giusta' ? st[k].e : Object.assign({}, n, n.a ? { a: Array.isArray(n.a) ? n.a.map(w) : w(n.a) } : {}, n.b ? { b: w(n.b) } : {}); yield { peso: q.peso || 0.8, it: q.it, en: q.en, k, steps: inUn(k, w(parse(q.e.replace('@', 'giusta')))).steps }; }
    // tutta la calcolatrice in radianti
    const trig = n => n.t === 'f' && (DIR[n.f] || INV[n.f]) || [].concat(n.a || [], n.b || []).some(x => x && x.t && trig(x));
    const kT = st.findIndex(s => trig(s.e)); if (kT >= 0) yield { peso: 1.2, it: 'tieni la calcolatrice in radianti invece che in gradi', en: 'your calculator is in radians instead of degrees', k: kT, steps: st, opt: { rad: true } };
    // tutte le velocità angolari lasciate in gradi
    const quanti = n => n.t === 'f' && n.f === 'rad' ? 1 : [].concat(n.a || [], n.b || []).reduce((s, x) => s + (x && x.t ? quanti(x) : 0), 0), kG = st.findIndex(s => quanti(s.e));
    if (kG >= 0 && st.reduce((s, x) => s + quanti(x.e), 0) > 1) yield { peso: 1.2, it: 'lasci gli angoli in gradi invece di passare ai radianti', en: 'you leave the angles in degrees instead of turning them into radians', k: kG, steps: st, opt: { gradi: true } };
    // la quota al posto del raggio: dappertutto, oppure in un passo solo
    const rq = st.filter(s => s.e.t === '+' && s.e.a.t === 's' && s.e.a.id === 'R' && s.e.b.t === 's').map(s => [s.id, s.e.b.id]);
    if (rq.length > 1) yield { peso: 0.9, it: 'usi le quote al posto dei raggi, senza aggiungere R', en: 'you use the altitudes instead of the radii, without adding R', k: st.findIndex(s => s.id === rq[0][0]), steps: st.map(s => rq.some(x => x[0] === s.id) ? { id: s.id, e: s.e.b } : s) };
    for (const [r, h] of rq) for (let k = 0; k < st.length; k++) if (st[k].id !== r && syms(st[k].e).has(r)) {
      const sw = n => n.t === 's' ? (n.id === r ? { t: 's', id: h } : n) : Object.assign({}, n, n.a ? { a: Array.isArray(n.a) ? n.a.map(sw) : sw(n.a) } : {}, n.b ? { b: sw(n.b) } : {});
      yield { peso: 1.3, it: 'usi la quota ' + S(h) + ' al posto del raggio ' + S(r), en: 'you use the altitude ' + S(h) + ' instead of the radius ' + S(r), k, steps: inUn(k, sw(st[k].e)).steps };
    }
    // due grandezze simili scambiate in un passo
    for (const [a, b] of F.scambi || []) for (let k = 0; k < st.length; k++) {
      const U = syms(st[k].e), da = U.has(a), db = U.has(b); if (!da && !db) continue;
      const sw = n => n.t === 's' ? { t: 's', id: n.id === a ? b : n.id === b ? a : n.id } : Object.assign({}, n, n.a ? { a: Array.isArray(n.a) ? n.a.map(sw) : sw(n.a) } : {}, n.b ? { b: sw(n.b) } : {});
      const e = sw(st[k].e), noti = F.P.slice(0, F.P.indexOf(st[k])).map(x => x.id).concat(Object.keys(F.dati));      // l'altra grandezza si può usare solo se a quel punto si conosce già
      if (![...syms(e)].every(x => noti.includes(x))) continue;
      const S2 = S(da ? b : a), S1 = S(da ? a : b), due = da && db, manca = closure(F, da ? b : a).steps.filter(x => !st.includes(x));
      yield { peso: 1.6, it: due ? 'scambi ' + S(a) + ' e ' + S(b) : 'usi ' + S2 + ' al posto di ' + S1, en: due ? 'you swap ' + S(a) + ' and ' + S(b) : 'you use ' + S2 + ' instead of ' + S1, k, steps: manca.concat(inUn(k, e).steps) };
    }
  }
  function* inputFaults(F, C, S, sym) {
    const primo = id => C.steps.findIndex(s => syms(s.e).has(id)), uno = id => (sym[id] || [])[1] || '';
    // lunghezze in metri con μ in km³/s²
    if (C.dati.some(id => uno(id) === 'km³/s²')) { const km = C.dati.filter(id => uno(id) === 'km'); if (km.length) yield { peso: 1.3, scala: 1, it: 'metti le lunghezze in metri e lasci ' + S(C.dati.find(id => uno(id) === 'km³/s²')) + ' in km³/s²', en: 'you enter the lengths in metres and leave ' + S(C.dati.find(id => uno(id) === 'km³/s²')) + ' in km³/s²', k: primo(km[0]), steps: C.steps, opt: { dati: Object.fromEntries(km.map(id => [id, F.dati[id] * 1000])) } }; }
    for (const id of C.dati) {
      const x = F.dati[id], q = sym[id] || [], u = q[1] || '', o = q[4] || {}, f = fam(u), k = primo(id), con = COST[id];
      if (con) for (const y of con) if (Math.abs(y / x - 1) < 0.07 && Math.abs(y / x - 1) > 1e-9) yield { peso: 0.4, costante: 1, it: 'usi ' + S(id) + ' = ' + nf(y) + (u ? ' ' + u : '') + ' (qui ' + nf(x, 10) + ')', en: 'you use ' + S(id) + ' = ' + nf(y) + (u ? ' ' + u : '') + ' (here ' + nf(x, 10) + ')', k, steps: C.steps, opt: { dati: { [id]: y } } };
      if (!x) continue;
      for (const [q2, it, en] of o.alt || []) yield { peso: 1.2, it, en, k, steps: C.steps, opt: { dati: { [id]: x * q2 } } };
      if (o.fisso && id !== 'R') continue;
      if (f && u && !con) for (const w of altre(u).slice(1)) { if (u === '°' || (f[u] / f[w] > 1e3 || f[u] / f[w] < 1e-3) && !(u === 's' || w === 's')) continue; yield { peso: 1.5, scala: 1, it: 'metti ' + S(id) + ' in ' + un(w) + ' invece che in ' + un(u), en: 'you enter ' + S(id) + ' in ' + un(w) + ' instead of ' + un(u), k, steps: C.steps, opt: { dati: { [id]: x * f[u] / f[w] } } }; }
      if (id === 'R') yield { peso: 1.8, it: 'metti ' + S(id) + ' in metri e il resto in chilometri', en: 'you enter ' + S(id) + ' in metres and the rest in kilometres', k, steps: C.steps, opt: { dati: { R: x * 1000 } } };
      if (o.diam) yield { peso: 1.4, it: 'usi il diametro al posto del raggio ' + S(id), en: 'you use the diameter instead of the radius ' + S(id), k, steps: C.steps, opt: { dati: { [id]: 2 * x } } };
      if (o.raggio) yield { peso: 1.4, it: 'usi il raggio al posto del diametro ' + S(id), en: 'you use the radius instead of the diameter ' + S(id), k, steps: C.steps, opt: { dati: { [id]: x / 2 } } };
      if (o.quota === 0 && F.dati.R) yield { peso: 1.6, it: 'aggiungi R a ' + S(id) + ', che è già un raggio', en: 'you add R to ' + S(id) + ', which is already a radius', k, steps: C.steps, opt: { dati: { [id]: x + F.dati.R } } };
    }
  }

  // il confronto. r = { x, tol, n } nell'unità u; Q = { v, u, tol } il valore giusto nell'unità della pagina; altri = [{ nome, v, u }] gli altri risultati
  function judge(r, u, Q, F, id, sym, altri) {
    const f = fam(Q.u), k = f && f[u] != null ? f[u] / f[Q.u] : 1, x = r.x * k, tol = Math.max(r.tol * k, Q.tol || 0), v = Q.v, d = x - v, av = Math.abs(v);
    const S = i => (sym && sym[i] || [i])[0], out = { v, x, rel: av ? d / av : NaN, cause: [] };
    if (Math.abs(d) <= tol * 1.0001 + 1e-12 * av) { out.esito = 'si'; if (r.n < 3 && av && tol / av > 5e-3) out.poche = true; return out; }
    const C = F && id ? closure(F, id) : null, tm = c => Math.max(tol, 5e-4 * Math.abs(c)), add = (c, m) => out.cause.push(Object.assign({ c, p: m.peso + 0.4 * Math.abs(x - c) / tm(c) }, m));
    if (!x) { out.esito = 'no'; return out; }
    const dB = /^dB/.test(Q.u), vicino = dB ? Math.abs(d) <= 0.5 : av && !((sym && sym[id] || [])[4] || {}).assoluto && Math.abs(d) <= 0.01 * av, val = (m) => run(F, m.steps, m.opt)[id];
    const prova = m => { const c = val(m); if (!Number.isFinite(c) || Math.abs(c - v) <= 1e-7 * av) return; if (Math.abs(x - c) <= (m.costante ? Math.max(tol, 0.12 * Math.abs(c - v)) : tm(c)) && Math.abs(x - c) < 0.5 * Math.abs(d)) add(c, m.scala && Math.abs(c - v) < 0.5 * av ? Object.assign({}, m, { peso: 2.6 }) : m); return c; };      // un mille di troppo che cambia poco il risultato: più facile che manchi un pezzo intero
    if (Q.u === '°' && Math.abs(Math.abs(d) - 360) <= tol + 1e-9) { out.esito = 'giro'; return out; }
    if (f) for (const w in f) if (w !== u && w === w.trim() && f[w] !== f[u]) { const y = r.x * f[w] / f[Q.u], ty = Math.max(r.tol * f[w] / f[Q.u], 2e-4 * av); if (av && Math.abs(y - v) <= ty) { out.esito = 'unita'; out.u = w; return out; } }
    if (C) { const M = [...inputFaults(F, C, S, sym || {})]; for (const m of faults(F, C, S)) M.push(m); M.forEach(prova); }
    if (vicino) { out.esito = Math.abs(d) <= (dB ? 0.1 : 0.002 * av) ? 'quasi' : 'poco'; out.cause = out.cause.filter(c => c.costante || c.p < 3).sort((a, b) => a.p - b.p).slice(0, 1); if (out.cause[0] && !out.cause[0].costante) out.esito = 'poco'; return out; }
    out.esito = 'no';
    if (av && Math.abs(x + v) <= tm(v)) add(-v, { peso: 1, segno: 1, it: 'hai il segno opposto', en: 'you have the opposite sign' });
    for (const a of altri || []) { const g = fam(a.u); if (!g || g !== f) continue; const c = a.v * g[a.u] / g[Q.u]; if (Math.abs(c - v) > 1e-3 * av && Math.abs(x - c) <= Math.max(tol, 2e-4 * Math.abs(c))) add(c, { peso: 0.9, altra: a.nome }); }
    // un errore e in più un'altra unità nel risultato
    if (C && !out.cause.length && r.n >= 3 && f) for (const w of altre(Q.u)) if (f[w] !== f[u]) { const y = r.x * f[w] / f[Q.u]; for (const m of [...inputFaults(F, C, S, sym || {}), ...faults(F, C, S)]) { if (m.costante) continue; const c = val(m); if (Number.isFinite(c) && Math.abs(c - v) > 5e-3 * av && Math.abs(y - c) <= Math.max(r.tol * f[w] / f[Q.u], 2e-4 * Math.abs(c))) out.cause.push(Object.assign({ c, p: m.peso + 2, piuUnita: w }, m)); } }
    out.cause.sort((a, b) => a.p - b.p); const vis = new Set(); out.cause = out.cause.filter(c => { const q = c.altra || c.it; if (vis.has(q)) return false; vis.add(q); return true; }).slice(0, 3);
    if (!out.cause.length && av && x) {      // nessuna causa sola dà quel numero: almeno il rapporto, se è uno di quelli che dicono qualcosa
      const q = Math.abs(x / v), R = [[2, 'il doppio del', 'twice'], [0.5, 'la metà del', 'half'], [Math.PI, 'π volte il', 'π times'], [1 / Math.PI, '1/π del', '1/π of'], [TAU, '2π volte il', '2π times'], [1 / TAU, '1/(2π) del', '1/(2π) of'], [Math.SQRT2, '√2 volte il', '√2 times'], [Math.SQRT1_2, '1/√2 del', '1/√2 of'], [1000, 'mille volte il', 'a thousand times'], [0.001, 'un millesimo del', 'one thousandth of'], [K.G0, 'g₀ volte il', 'g₀ times'], [1 / K.G0, '1/g₀ del', '1/g₀ of'], [R2D, '180/π volte il', '180/π times'], [1 / R2D, 'π/180 del', 'π/180 of']].find(z => Math.abs(q / z[0] - 1) <= Math.max(3e-4, tol / Math.abs(x)));
      if (R) out.rapporto = t(R[1], R[2]);
    }
    return out;
  }

  /* ---------- il pannello ---------- */
  const PAN = [], H0 = new URLSearchParams((location.hash || '').includes('=') ? location.hash.slice(1) : '');
  const plainTxt = h => { const d = document.createElement('div'); d.innerHTML = String(h).replace(/<sub>(.*?)<\/sub>/g, (m, x) => { const G = { 0: '₀', 1: '₁', 2: '₂', 3: '₃', 4: '₄', 5: '₅', 6: '₆', 7: '₇', 8: '₈', 9: '₉', a: 'ₐ', e: 'ₑ', p: 'ₚ', t: 'ₜ', h: 'ₕ', m: 'ₘ', n: 'ₙ', s: 'ₛ', x: 'ₓ', o: 'ₒ' }, L = [...x].map(c => G[c]); return L.every(Boolean) ? L.join('') : x; }); return d.textContent.trim(); };
  function rowValue(txt, u) {      // il valore scritto in una riga dei risultati: serve quando la riga non ha i passaggi
    const s = txt.trim().replace(/^±\s*/, ''); if (!s) return null;
    if (!u && /^[−+-]?\s*(?:\d[\d.,]*\s*(?:d|h|min|s)(?:\s+|$))+$/.test(s)) { let v = 0, ok = false, ul = 1; for (const m of s.matchAll(/([\d.,]+)\s*(d|h|min|s)\b/g)) { const w = { d: 86400, h: 3600, min: 60, s: 1 }[m[2]]; v += Number(m[1].replace(',', '.')) * w; ul = w * 0.5 * Math.pow(10, -((m[1].split(/[.,]/)[1] || '').length)); ok = true; } return ok ? { v: /^[−-]/.test(s) ? -v : v, u: 's', tol: ul } : null; }
    if (!/^[−+-]?[\d\s\u00a0.,]*\d(\s*·\s*10[⁻⁰¹²³⁴⁵⁶⁷⁸⁹]+)?\s*[°%]?$/.test(s)) return null;
    const r = read(s.replace(/[°%]$/, '')); return r && Number.isFinite(r.x) ? { v: r.x, u: /°$/.test(s) ? '°' : /%$/.test(s) ? '%' : u, tol: r.tol } : null;
  }
  function crea(host, o) {
    host = K.$(host); if (!host) return null;
    const id = host.id || 'vk' + PAN.length, P = { id, o, L: [], sig: '', key: '', un: '' }; PAN.push(P);
    host.classList.add('pnl', 'vk'); host.hidden = true;
    host.innerHTML = '<h2>' + t('Controlla il tuo risultato', 'Check your result') + '</h2>' +
      '<p class="why">' + t('Con gli stessi dati, scrivi il numero che ti è venuto. La pagina ti dice se torna e, se no, cerca quale errore dà proprio quel numero.', 'With the same data, type the number you got. The page tells you whether it matches and, if not, looks for the mistake that gives exactly that number.') + '</p>' +
      '<div class="vkf"><select id="' + id + 'Q" aria-label="' + t('Che cosa controllare', 'What to check') + '"></select>' +
      '<input id="' + id + 'X" inputmode="text" autocomplete="off" spellcheck="false" placeholder="' + t('il tuo numero', 'your number') + '" aria-label="' + t('Il tuo numero', 'Your number') + '">' +
      '<select id="' + id + 'U" aria-label="' + t('Unità', 'Unit') + '"></select></div>' +
      '<div class="vkr" aria-live="polite"></div><div class="vks"></div>';
    const sq = host.querySelector('select'), inp = host.querySelector('input'), su = host.querySelectorAll('select')[1], res = host.querySelector('.vkr'), box = host.querySelector('.vks');
    const tasti = [...document.querySelectorAll('[data-vk="' + id + '"]')];      // i tasti che portano qui dal modulo dei dati
    let voluta = H0.get('vq') && H0.get('vq').startsWith(id + '.') ? H0.get('vq').slice(id.length + 1) : '';
    if (voluta) { inp.value = H0.get('vx') || ''; P.un = H0.get('vu') || ''; }
    function elenco() {      // le righe dei risultati, con i loro titoli
      const L = []; let g = '', n = 0;
      (o.righe || []).forEach(c => { const el = K.$(c); if (!el) return; el.querySelectorAll('h3,.row').forEach(e => {
        if (e.tagName === 'H3') { g = plainTxt(e.innerHTML); return; }
        n++; const sp = e.children, vv = sp[1], ss = vv ? vv.querySelectorAll('small') : [], sm = ss.length === 1 ? ss[0] : null, u = sm ? sm.textContent.trim() : '', q = e.dataset.q || '';
        const txt = vv ? [...vv.childNodes].filter(z => z !== sm).map(z => z.textContent).join('') : '', w = rowValue(txt, u);
        if (!w && !(q && P.F && o.simboli[q] && Number.isFinite(P.V[q])) || w && !q && w.v === 0) return;
        L.push({ key: q || 'n' + n, q, nome: plainTxt(sp[0].innerHTML).replace(/^(?=(per|for) )/, g.split(',')[0] + ' '), g, w, main: e.classList.contains('key') });
      }); });
      return L;
    }
    const cur = () => P.L.find(x => x.key === P.key);
    function valore(z) {      // valore giusto di una voce: dal foglio, con tutte le cifre, oppure dalla riga
      const s = z.q && P.F && o.simboli[z.q], v = s ? P.V[z.q] : NaN;
      if (Number.isFinite(v)) return { v, u: s[1] || '', tol: 0 };
      return z.w;
    }
    function unita() {
      const z = cur(), w = z && valore(z); if (!w) return; const vis = z.w && fam(z.w.u) === fam(w.u) && z.w.u ? z.w.u : w.u, A = altre(vis), k = A.includes(P.un) ? P.un : vis;
      const h = A.map(x => '<option' + (x === k ? ' selected' : '') + ' value="' + x + '">' + (x || '—') + '</option>').join(''); if (su._h !== h) { su._h = h; su.innerHTML = h; } su.value = k; su.disabled = A.length < 2;
    }
    function aggiorna() {
      P.F = null; try { P.F = o.foglio ? ready(o.foglio()) : null; if (P.F) P.V = run(P.F, P.F.P); } catch (e) { console.error('K.verifica', id, e); }
      P.L = elenco(); host.hidden = !P.L.length; tasti.forEach(b => { b.disabled = host.hidden; }); if (!P.L.length) return;
      if (voluta && P.L.some(x => x.key === voluta)) { P.key = voluta; voluta = ''; }
      if (!cur()) { if (P.key && !voluta) inp.value = ''; P.key = (P.L.find(x => x.main) || P.L[0]).key; P.un = voluta ? P.un : ''; }
      const s = P.L.map(x => x.key + '|' + x.nome + '|' + x.g).join('\n');
      if (s !== P.sig) { P.sig = s; let h = '', g = null; P.L.forEach(x => { if (x.g !== g) { h += (g ? '</optgroup>' : '') + (x.g ? '<optgroup label="' + K.esc(x.g) + '">' : ''); g = x.g; } h += '<option value="' + x.key + '">' + K.esc(CORTI[x.nome] || x.nome) + '</option>'; }); sq.innerHTML = h + (g ? '</optgroup>' : ''); }
      sq.value = P.key; unita(); passaggi(); verdetto();
    }
    const mio = i => P.F && P.F.nomi && P.F.nomi[i], simb = i => mio(i) && mio(i)[2] || (o.simboli && o.simboli[i] || [i])[0], opz = i => (o.simboli && o.simboli[i] || [])[4] || {};
    const nome = i => { const m = mio(i), s = o.simboli && o.simboli[i]; return m ? t(m[0], m[1]) : s ? t(s[2] || '', s[3] || s[2] || '') : ''; };
    const conU = (x, u, n) => nf(x, n) + (u ? (u === '°' || u === '%' ? '' : NB) + u : '');
    const altraU = (x, u) => { const f = fam(u), w = su.value; return f && w in f && f[w] !== f[u] ? ' = <b>' + conU(x * f[u] / f[w], w) + '</b>' : ''; };      // l'ultimo passaggio anche nell'unità scelta
    function passaggi() {
      const z = cur(), F = P.F; let h = '<h3>' + t('I passaggi con i tuoi numeri', 'The steps with your numbers') + '</h3>';
      if (!z.q || !F || !Number.isFinite(P.V[z.q])) { box.innerHTML = z.q || !o.senza ? h + '<p class="note">' + (o.senza || t('Per questo numero la pagina non mostra i passaggi: il conto è troppo lungo per poche righe, o si fa per tentativi. Il metodo è in «Come funziona».', 'For this number the page does not show the steps: the calculation is too long for a few lines, or it is done by trial. The method is in “How it works”.')) + '</p>' : h + '<p class="note">' + o.senza + '</p>'; return; }
      const C = closure(F, z.q);
      if (!C.steps.length) { box.innerHTML = h + '<p class="note">' + t('Questo è un dato di partenza: non c\'è niente da calcolare.', 'This is one of the inputs: there is nothing to work out.') + '</p>'; return; }
      h += '<p class="vkd">' + C.dati.map(i => '<span>' + simb(i) + ' = ' + conU(F.dati[i], (o.simboli[i] || [])[1], opz(i).cifre || 10) + '</span>').join('') + '</p><ol>';
      C.steps.forEach((s, k) => {
        const S1 = o.simboli[s.id] || [s.id], leafN = i => { const x = P.V[i], u = (o.simboli[i] || [])[1]; return [nf(x, opz(i).cifre || (i in F.dati ? 10 : 7)) + (u === '°' ? '°' : ''), x < 0 ? 1.5 : /·10/.test(nf(x)) ? 2 : 4]; };
        const a = show(s.e, i => [simb(i), 4], false), b = show(s.e, leafN, true), v = conU(P.V[s.id], S1[1], opz(s.id).cifre), diretto = b === nf(P.V[s.id]);
        h += '<li data-k="' + k + '"><span class="t">' + nome(s.id) + '</span><div class="vf">' + simb(s.id) + ' = ' + a + '</div><div class="vf">' + (diretto ? '' : '= ' + b + ' ') + '= <b>' + v + '</b>' + (k === C.steps.length - 1 ? altraU(P.V[s.id], S1[1] || '') : '') + '</div>' + (s.nota ? '<p class="note">' + s.nota + '</p>' : '') + '</li>';
      });
      box.innerHTML = h + '</ol><p class="note">' + t('Qui i numeri sono scritti con al massimo sette cifre; il conto le usa tutte.', 'Numbers are written here with at most seven digits; the calculation uses all of them.') + '</p>';
    }
    function verdetto() {
      const z = cur(), w = z && valore(z), r = read(inp.value); let h = '', cls = '', passo = -1;
      inp.classList.remove('bad');
      if (w && r) {
        if (!Number.isFinite(r.x)) { inp.classList.add('bad'); h = t('Scrivi un numero, per esempio 7,61.', 'Type a number, for example 7.61.'); cls = 'no'; }
        else {
          const f = fam(w.u), nomU = r.u && f ? Object.keys(f).find(x => x.trim().toLowerCase() === r.u.toLowerCase().replace('^', '').replace(/2$/, '²')) : null; if (nomU && nomU !== su.value && [...su.options].some(x => x.value === nomU)) { su.value = nomU; P.un = nomU; passaggi(); }
          const u = su.value, altri = P.L.filter(x => x !== z).map(x => { const y = valore(x); return y && { nome: x.nome, v: y.v, u: y.u }; }).filter(Boolean);
          if (P.F && z.q) closure(P.F, z.q).steps.forEach(s => { if (s.id !== z.q && !P.L.some(x => x.q === s.id) && Number.isFinite(P.V[s.id])) altri.push({ nome: nome(s.id) + ' (' + plainTxt(simb(s.id)) + ')', v: P.V[s.id], u: (o.simboli[s.id] || [])[1] || '' }); });
          const J = judge(r, u, w, z.q && P.F && z.q in P.V ? P.F : null, z.q, o.simboli || {}, altri), k = f && f[u] != null ? f[w.u] / f[u] : 1, ass = z.q && opz(z.q).assoluto || /^dB|^°C/.test(w.u), giusto = conU(w.v * k, u, z.q && opz(z.q).cifre || (w.tol ? 6 : 7)), pc = Math.abs(J.rel * 100), pct = nf(pc, pc < 0.01 ? 1 : 2) + '%';
          const frase = c => t(c.it, c.en), dove = c => c.k >= 0 && z.q && P.F && closure(P.F, z.q).steps.length > 1 ? t(' (passo ', ' (step ') + (c.k + 1) + ')' : '';
          const dir = J.rel * w.v > 0 ? t('più alto', 'higher') : t('più basso', 'lower'), scarto = /^dB/.test(w.u) ? t(' di ', ' by ') + conU(Math.abs(J.x - J.v), 'dB', 3) : ' (' + (J.rel * w.v > 0 ? '+' : '−') + pct + ')';
          cls = 'no';
          if (J.esito === 'si') { cls = 'si'; h = '<b>' + t('Torna.', 'It matches.') + '</b> ' + t('Il valore è ', 'The value is ') + '<em>' + giusto + '</em>' + (J.poche ? t(': con così poche cifre il controllo è largo, scrivine almeno tre.', ': with so few digits this is a loose check, type at least three.') : '.'); }
          else if (J.esito === 'quasi' || J.esito === 'poco') { cls = J.esito === 'quasi' ? 'si' : 'no';
            h = '<b>' + (J.esito === 'quasi' ? t('Torna, a meno degli arrotondamenti.', 'It matches, apart from rounding.') : t('Ci sei quasi.', 'Almost there.')) + '</b> ' + t('Il valore è ', 'The value is ') + '<em>' + giusto + '</em>: ' + t('il tuo è ', 'yours is ') + dir + scarto + '. ' +
              (J.cause[0] ? t('Il tuo numero viene così se ', 'You get your number if ') + frase(J.cause[0]) + '.' : t('Di solito dipende da un valore intermedio arrotondato troppo presto: confronta i passaggi qui sotto.', 'It usually comes from an intermediate value rounded too early: compare the steps below.')); }
          else if (J.esito === 'unita') h = '<b>' + t('Il numero è giusto, l\'unità no.', 'The number is right, the unit is not.') + '</b> ' + t('È in ', 'It is in ') + un(J.u) + t(', qui hai scelto ', ', here you picked ') + un(u) + ': ' + '<em>' + giusto + '</em>.';
          else if (J.esito === 'giro') { cls = 'si'; h = '<b>' + t('Torna.', 'It matches.') + '</b> ' + t('È lo stesso angolo, con un giro intero di differenza: ', 'It is the same angle, a full turn apart: ') + '<em>' + giusto + '</em>.'; }
          else {
            const q = Math.abs(J.x / J.v), quanto = J.v === 0 || J.x * J.v <= 0 ? '' : ass ? t('il tuo è ', 'yours is ') + dir + t(' di ', ' by ') + conU(Math.abs(J.x - J.v), /^dB/.test(w.u) ? 'dB' : w.u, /^dB/.test(w.u) ? 4 : 7) : q > 3 || q < 1 / 3 ? t('il tuo è ', 'yours is ') + (q >= 1 ? nf(q, 3) + t(' volte tanto', ' times that') : nf(1 / q, 3) + t(' volte più piccolo', ' times smaller')) : t('il tuo è ', 'yours is ') + dir + scarto;
            h = '<b>' + t('Non torna.', 'It does not match.') + '</b> ' + t('Il valore è ', 'The value is ') + '<em>' + giusto + '</em>' + (quanto ? ': ' + quanto : '') + '.';
            if (J.cause.length) {
              const una = c => frase(c) + dove(c) + (c.piuUnita ? t(', e scrivi il risultato in ', ', and give the result in ') + un(c.piuUnita) : ''), c0 = J.cause[0], conto = J.cause.filter(c => !c.altra && !c.segno), k0 = c0.altra || c0.segno ? 0 : 1;
              passo = k0 ? c0.k : -1;
              h += '<br>' + (c0.altra ? t('Questo numero è un\'altra grandezza: ', 'This number is another quantity: ') + '<b>' + K.esc(c0.altra) + '</b>.' : c0.segno ? t('Il numero è quello, ma con il segno opposto.', 'The number is right, but with the opposite sign.') : t('Il tuo numero viene così se ', 'You get your number if ') + una(c0) + '.');
              const al = conto.slice(k0).filter(c => c.p < c0.p + 1.6); if (al.length) h += ' ' + t('Lo stesso numero viene anche se ', 'You also get it if ') + al.map(una).join(t(', oppure se ', ', or if ')) + '.';
            } else h += '<br>' + (J.rapporto ? t('È ', 'It is ') + J.rapporto + t(' valore giusto. ', ' the right value. ') : '') + (z.q && P.F ? t('Nessuno degli errori tipici, da solo, dà questo numero: confronta i tuoi valori intermedi con i passaggi qui sotto. Il primo che non torna è il punto da rivedere.', 'No single typical mistake gives this number: compare your intermediate values with the steps below. The first one that differs is the one to look at.') : t('Controlla che i dati qui a sinistra siano proprio i tuoi e che le unità siano quelle scritte.', 'Check that the data on the left are really yours and that the units are the ones shown.'));
          }
        }
      }
      const H = h ? '<p class="vkm ' + cls + '">' + h + '</p>' : ''; if (res._h !== H) { res._h = H; res.innerHTML = H; }
      box.querySelectorAll('li').forEach((l, k) => l.classList.toggle('qui', k === passo));
    }
    const salva = () => { if (K.resave) K.resave(); };
    P.stato = () => inp.value.trim() ? { vq: id + '.' + P.key, vx: inp.value.trim(), vu: P.un } : voluta ? { vq: id + '.' + voluta, vx: inp.value, vu: P.un } : null;
    sq.addEventListener('change', () => { P.key = sq.value; P.un = ''; unita(); passaggi(); verdetto(); salva(); });
    su.addEventListener('change', () => { P.un = su.value; passaggi(); verdetto(); salva(); });
    let tm = 0; inp.addEventListener('input', () => { clearTimeout(tm); tm = setTimeout(() => { verdetto(); salva(); }, 250); });
    let raf = 0; const mo = new MutationObserver(() => { if (!raf) raf = setTimeout(() => { raf = 0; aggiorna(); }, 0); });
    (o.guarda || o.righe || []).forEach(c => { const el = K.$(c); if (el) mo.observe(el, { childList: true }); });      // guarda: quando le righe stanno in un riquadro che la pagina ricrea ogni volta, si tiene d'occhio quello che lo contiene
    P.aggiorna = aggiorna; P.elenco = elenco; P.vai = () => { host.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth', block: 'start' }); if (matchMedia('(hover:hover)').matches) inp.focus({ preventScroll: true }); };      // sul telefono la tastiera coprirebbe il riquadro
    tasti.forEach(b => b.addEventListener('click', P.vai)); aggiorna();
    return P;
  }
  if (K.saveHook) K.saveHook(() => { for (const P of PAN) { const s = P.stato(); if (s) return s; } return PAN.length || !H0.has('vq') ? null : { vq: H0.get('vq'), vx: H0.get('vx'), vu: H0.get('vu') }; });

  // prova interna: ogni riga con i passaggi deve dare lo stesso numero scritto dalla pagina
  function prova(ck, P, nome) {
    P.aggiorna(); let n = 0; const no = [];
    P.L.forEach(z => { if (!z.q) return; const s = P.o.simboli[z.q], v = P.F && s ? P.V[z.q] : NaN; n++; if (!Number.isFinite(v)) { no.push(z.q + ': senza passaggi'); return; } if (!z.w) return;
      const f = fam(s[1] || ''), g = fam(z.w.u); if (f !== g && (s[1] || '') !== z.w.u) { no.push(z.q + ': unità ' + s[1] + ' e ' + z.w.u); return; } const k = f && f === g ? f[s[1] || ''] / f[z.w.u] : 1; if (Math.abs(v * k - z.w.v) > z.w.tol * 1.02 + 1e-9 * Math.abs(z.w.v)) no.push(z.q + ' = ' + v * k + ', nella pagina ' + z.w.v); });
    ck('passaggi ' + nome + ': ' + n + ' righe' + (no.length ? ' · ' + no.join(' · ') : ''), no.length, 0, 0, true); return n;
  }
  // la spiegazione nella scheda «Come funziona»: un riquadro vuoto con data-vkinfo
  document.querySelectorAll('[data-vkinfo]').forEach(d => { d.innerHTML = '<h2>' + t('Controlla il tuo risultato', 'Check your result') + '</h2><p>' +
    t('Metti i tuoi dati come sempre, poi scorri sotto i risultati: scegli una grandezza e scrivi il numero che ti è venuto. Se torna, la pagina te lo dice, tenendo conto di quante cifre hai scritto. Se non torna, rifà il conto con gli errori tipici, uno alla volta: una radice o un quadrato saltati, un segno sbagliato, un\'unità non convertita, una grandezza al posto di un\'altra, la calcolatrice in radianti. Nomina un errore solo quando quel conto dà il tuo numero.',
      'Enter your data as usual, then scroll below the results: pick a quantity and type the number you got. If it matches, the page says so, taking into account how many digits you wrote. If it does not, the page redoes the calculation with the typical mistakes, one at a time: a skipped root or square, a wrong sign, a unit not converted, one quantity instead of another, the calculator in radians. It names a mistake only when that calculation gives your number.') + '</p><p>' +
    t('Due errori diversi possono dare quasi lo stesso numero: allora la pagina ne elenca più di uno. Se ne hai fatti due insieme può non trovarli, e allora servono i passaggi: confrontali con i tuoi partendo dal primo.',
      'Two different mistakes can give almost the same number: then the page lists more than one. If you made two mistakes together it may find neither, and then the steps help: compare them with yours from the top.') + '</p><p>' +
    t('Un libro può usare costanti un po\' diverse: il risultato cambia alla quarta o quinta cifra, e la pagina te lo dice.', 'A book may use slightly different constants: the result changes in the fourth or fifth digit, and the page tells you.') + '</p><p>' +
    '<a href="domande.html' + K.passo() + '">' + t('Domande vere, con i numeri', 'Real questions, with the numbers') + '</a>' + t(': perché un conto non torna, caso per caso.', ': why a calculation does not match, case by case.') + '</p>'; });
  return Object.assign(crea, { FX, catena, parse, show, calc, run, ready, closure, judge, read, faults, PAN, prova, fam });
})();
