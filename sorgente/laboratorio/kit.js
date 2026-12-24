/* Keplario · laboratorio: funzioni comuni a tutte le pagine di calcolo.
   K.bar(...)       barra in alto con l'indice degli strumenti, le materie, Cielo e la lingua (K.passo(): i parametri che passano da una pagina all'altra)
   K.en, K.t(it,en) lingua (stessa scelta dell'app: #en/#it, ?lang=, localStorage «atlante-lingua», lingua del browser)
   K.num(id)        legge un campo: null se vuoto, NaN se non è un numero (accetta virgola, spazi, 1e-3, −)
   K.fmt, K.sig     numeri all'italiana o all'inglese (spazio per le migliaia)
   K.der(id, x)     mostra in verde, dentro un campo lasciato vuoto, il valore che la pagina ha ricavato
   K.rows(el, ...)  righe di risultati; K.msg(el, testo) avvisi
   K.room(vista)    spazio di bottoni e legenda quando la vista è ferma in cima al telefono (null se non lo è)
   K.live(el, fn)   ricalcola a ogni modifica; K.keep(ids) ricorda i dati nell'indirizzo (#a=…&e=…)
   K.sat(el, fn)    «parti da un satellite reale»: cerca nel catalogo data/active.txt e dà gli elementi medi del TLE
   K.earth(THREE)   Terra realistica (giorno, notte, riflesso del mare, nuvole, atmosfera)
   K.chart(el, ...) grafico a linee con assi, legenda e lettura al passaggio del puntatore */
'use strict';
const K = (() => {
  const $ = id => typeof id === 'string' ? document.getElementById(id) : id;

  /* ---------- lingua ---------- */
  const lang = (() => {
    const h = (location.hash || '').slice(1);
    if (h === 'en' || h === 'it') return h;
    const q = (location.search.match(/[?&]lang=(en|it)\b/) || [])[1]; if (q) return q;
    try { const s = localStorage.getItem('atlante-lingua'); if (s === 'en' || s === 'it') return s; } catch (e) {}
    return /^it\b/i.test(navigator.language || 'it') ? 'it' : 'en';
  })();
  const en = lang === 'en';
  const t = (it, e) => en ? e : it;
  function applyLang(root) {
    document.documentElement.lang = lang;
    if (!en) return;
    (root || document).querySelectorAll('[data-en]').forEach(el => { el.innerHTML = el.getAttribute('data-en'); });
    for (const a of ['title', 'aria-label', 'placeholder', 'content', 'alt', 'label'])
      (root || document).querySelectorAll('[data-en-' + a + ']').forEach(el => el.setAttribute(a, el.getAttribute('data-en-' + a)));
  }

  // «28 000 km/h» resta intero a fine riga: nei testi di spiegazione lo spazio fra le cifre e quello prima dell'unità diventano fissi
  const LEGA = /(\d) (?=\d{3}(?!\d)|(?:(?:[kcmµn]?m|k?m\/s|km\/h)[²³]?|m\/s²|k?g|t|[kMm]?N|[kMGh]?Pa|[kMGm]?W|[kMG]?Hz|[kMG]?J|[km]?V|dB|K|°C|UA|AU|mas|%|s|min|h)(?![\wà-ù²³/]))/g;
  function lega(root) {
    (root || document).querySelectorAll('.lead,.pnl p,.pnl li,.ris p,.spie td,.hint,.why,.sub,.note').forEach(el => {
      const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT); let n;
      while ((n = w.nextNode())) { const s = n.nodeValue; if (/\d /.test(s)) { const r = s.replace(LEGA, '$1\u00a0'); if (r !== s) n.nodeValue = r; } }
    });
  }

  /* ---------- barra in alto ---------- */
  // pagina, nome nella barra e nome per esteso (it, en): nella barra stanno i nomi brevi, così se ne vedono di più anche sul telefono
  const SUBJ = [
    ['laboratorio', 'Strumenti', 'Tools', 'Che cosa vuoi calcolare?', 'What do you want to work out?'],
    ['orbite', 'Orbite', 'Orbits', 'Orbite e manovre', 'Orbits and manoeuvres'],
    ['assetto', 'Assetto', 'Attitude', 'Assetto e controllo', 'Attitude and control'],
    ['propulsione', 'Propulsione', 'Propulsion', 'Propulsione e lanciatori', 'Propulsion and launchers'],
    ['strutture', 'Strutture', 'Structures', 'Strutture e materiali', 'Structures and materials'],
    ['comunicazioni', 'Comunicazioni', 'Communications', 'Comunicazioni e navigazione', 'Communications and navigation'],
    ['sistemi', 'Sistemi', 'Systems', 'Sistemi e missione', 'Systems and mission'],
    ['lagrange', 'Tre corpi', 'Three bodies', 'Tre corpi e punti di Lagrange', 'Three bodies and Lagrange points'],
    ['volo', 'Volo', 'Flight', 'Dal lancio al rientro', 'From launch to re-entry'],
    ['osservazioni', 'Osservazioni', 'Observations', 'Dalle osservazioni all\'orbita', 'From observations to the orbit'],
  ];
  // quello che arriva dal Cielo (satellite, orbita, massa, nome) e la lingua passano da una pagina all'altra
  function passo() {
    const curQ = new URLSearchParams(location.search), qp = new URLSearchParams();
    for (const k of ['sat', 'orb', 'ep', 'ang', 'c', 'm', 'nm']) if (curQ.has(k)) qp.set(k, curQ.get(k));
    if (en) qp.set('lang', 'en');
    return qp.toString() ? '?' + qp.toString() : '';
  }
  const sky = () => en ? 'en/' : './';
  // opt.nav === false: una pagina che non è una materia (Stasera sopra di te) ha solo i comandi, con «Laboratorio» accanto a «Cielo»
  function bar(cur, opt) {
    const q = passo(), materie = !(opt && opt.nav === false);
    const h = document.createElement('header'); h.className = 'kb';
    h.innerHTML = '<div class="kb-in"><a class="kb-home" href="' + sky() + '">Keplario</a>' +
      (materie ? '<nav class="kb-nav" aria-label="' + t('Laboratorio', 'Lab') + '">' +
        SUBJ.map(s => '<a href="' + s[0] + '.html' + q + '" title="' + (en ? s[4] : s[3]) + '"' + (s[0] === cur ? ' aria-current="page"' : '') + '>' + (en ? s[2] : s[1]) + '</a>').join('') + '</nav>' : '') +
      '<div class="kb-cmd"><a class="kb-sky" href="' + sky() + '#cielo">' + t('Cielo', 'Sky') + '</a>' +
      (materie ? '' : '<a href="laboratorio.html' + q + '">' + t('Laboratorio', 'Lab') + '</a>') +
      '<button class="kb-link" type="button" title="' + t('Copia il link con i parametri attuali', 'Copy link with current parameters') + '">Link</button>' +
      '<button class="kb-lang" type="button" title="' + (en ? 'Italiano' : 'English') + '">' + (en ? 'IT' : 'EN') + '</button></div></div>';
    const c = document.createElement('div'); c.className = 'kb-cima'; c.setAttribute('aria-hidden', 'true');
    document.body.prepend(c, h);
    const bl = h.querySelector('.kb-link');
    // la conferma non allarga il tasto: un segno di spunta al posto della parola e il messaggio sotto la barra, così «Cielo» non si sposta
    let tl = 0;
    bl.onclick = () => {
      save();
      const done = s => {
        clearTimeout(tl); const old = h.querySelector('.kb-msg'); if (old) old.remove();
        bl.style.width = getComputedStyle(bl).width;   // non getBoundingClientRect: mentre si preme il tasto è un poco più stretto
        bl.innerHTML = '<svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M2 7.5 5.5 11 12 3.5"/></svg>'; bl.setAttribute('aria-label', 'Link');
        const m = document.createElement('span'); m.className = 'kb-msg'; m.setAttribute('role', 'status'); m.textContent = s; bl.parentElement.append(m);
        tl = setTimeout(() => { m.remove(); bl.textContent = 'Link'; bl.style.width = ''; bl.removeAttribute('aria-label'); }, 2200);
      };
      const no = () => done(t('Link nell\'indirizzo', 'Link in the address bar'));
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(location.href).then(() => done(t('Link copiato', 'Link copied')), no);
      else no();
    };
    h.querySelector('.kb-lang').onclick = () => {
      const next = en ? 'it' : 'en';
      let saved = false;
      try { localStorage.setItem('atlante-lingua', next); saved = localStorage.getItem('atlante-lingua') === next; } catch (e) {}
      const u = new URL(location.href);
      if (saved) u.searchParams.delete('lang'); else u.searchParams.set('lang', next);
      if (u.hash === '#en' || u.hash === '#it') u.hash = '';
      // stessa pagina e stessa query: location.replace con il solo #hash cambiato non ricarica, quindi si ricarica a mano
      if (u.pathname + u.search === location.pathname + location.search) { history.replaceState(null, '', u.href); location.reload(); }
      else location.replace(u.href);
    };
    // le materie non stanno in una riga (inglese, finestre medie): la barra va su due righe come sul telefono
    const nav = h.querySelector('.kb-nav');
    const fit = () => { h.classList.remove('kb-two'); if (innerWidth <= 760 || nav.scrollWidth > nav.clientWidth + 1) h.classList.add('kb-two'); };
    if (nav) { fit(); addEventListener('resize', fit); if (document.fonts && document.fonts.ready) document.fonts.ready.then(fit); }
    watchScroll(nav);
    const cn = h.querySelector('[aria-current=page]'); if (cn && cn.scrollIntoView) setTimeout(() => cn.scrollIntoView({ block: 'nearest', inline: 'center' }), 0);
    const f = document.createElement('footer'); f.className = 'foot';
    f.innerHTML = '<span>' + t('Strumento didattico: non usarlo per operazioni di volo.', 'A learning tool: not for flight operations.') + '</span>' +
      '<a href="' + sky() + '">' + t('Torna al cielo', 'Back to the sky') + '</a><a href="LICENZE.txt">' + t('Licenze', 'Licences') + '</a>';
    document.body.append(f);
  }
  function watchScroll(el) {
    if (!el) return;
    const upd = () => {
      const ov = el.scrollWidth > el.clientWidth + 2;
      const l = ov && el.scrollLeft > 4, r = ov && el.scrollLeft + el.clientWidth < el.scrollWidth - 4;
      el.classList.toggle('sc-l', l && !r); el.classList.toggle('sc-r', r && !l); el.classList.toggle('sc-lr', l && r);
    };
    el.addEventListener('scroll', upd, { passive: true });
    addEventListener('resize', upd);
    if (window.ResizeObserver) new ResizeObserver(upd).observe(el);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(upd);
    upd();
  }
  // una colonna sola (telefono, tablet in verticale): la vista resta in cima mentre cambi i dati e in fondo una riga dà il risultato principale.
  // La vista è la prima visibile con data-live, altrimenti la prima .view, .wf o .chart a destra dei dati; data-live="no" la lascia dov'è.
  function liveView() {
    const small = () => innerWidth <= 900, shown = e => !!e && e.getClientRects().length > 0;
    const dock = document.createElement('div'); dock.className = 'kb-dock'; dock.hidden = true;
    dock.innerHTML = '<button type="button"><span class="k"></span><span class="go"></span></button>';
    document.body.append(dock);
    const btn = dock.firstChild, key = btn.firstChild, go = btn.lastChild;
    const labs = () => [...document.querySelectorAll('.lab')].filter(l => shown(l) || shown(l.firstElementChild));
    const redraw = e => { if (e._draw) e._draw(); };
    const pick = lab => {
      const form = lab.firstElementChild, ok = e => !form.contains(e) && e.dataset.live !== 'no' && shown(e);
      const l = [...lab.querySelectorAll('[data-live]')].find(ok) || [...lab.querySelectorAll('.view,.wf,.chart')].find(ok);
      // una figura con altezza propria resta ferma solo se lascia spazio ai dati
      return l && (l.matches('.view,[data-live]') || l._draw || l.offsetHeight <= innerHeight * 0.4) ? l : null;
    };
    const place = () => {
      const want = new Map();                                  // elemento → classe
      if (small()) labs().forEach(lab => {
        const l = pick(lab); if (!l) return;
        want.set(l, 'kb-live');
        const b = l.nextElementSibling; if (b && b.matches('.bar')) want.set(b, 'kb-tm');
        for (let p = l.parentElement; p && p !== lab; p = p.parentElement) want.set(p, 'kb-ct');
      });
      document.querySelectorAll('.kb-live,.kb-tm,.kb-ct').forEach(e => { const c = want.get(e); ['kb-live', 'kb-tm', 'kb-ct'].forEach(k => { if (k !== c && e.classList.contains(k)) { e.classList.remove(k); if (k === 'kb-live') redraw(e); } }); });
      want.forEach((c, e) => { if (!e.classList.contains(c)) { e.classList.add(c); if (c === 'kb-live') redraw(e); } });
    };
    // mentre scrivi la riga in fondo sparisce: con la tastiera aperta lo spazio serve ai campi
    const typing = () => { const e = document.activeElement; return !!(e && /^(INPUT|SELECT|TEXTAREA)$/.test(e.tagName) && !/^(checkbox|radio|button|range)$/.test(e.type || '')); };
    let cur = null, res = null, back = false;
    const results = lab => [...lab.querySelectorAll('.out,.row')].find(e => !lab.firstElementChild.contains(e) && shown(e) && e.textContent.trim());
    const sync = () => {
      const L = small() ? labs() : [], live = L.map(l => l.querySelector('.kb-live')).find(Boolean);
      document.documentElement.style.scrollPaddingTop = live && getComputedStyle(live).position === 'sticky' ? live.offsetHeight + 12 + 'px' : '';
      document.documentElement.style.scrollPaddingBottom = L.length ? '60px' : '';
      cur = L.find(l => l.getBoundingClientRect().bottom > innerHeight * 0.6) || L[L.length - 1] || null;
      const warn = cur && [...cur.querySelectorAll('.msg:not(.info)')].find(e => shown(e) && e.textContent.trim());
      res = cur && (results(cur) || warn);
      if (!cur || !res || typing()) { dock.hidden = true; return; }
      const mine = e => shown(e) && !cur.firstElementChild.contains(e), row = [...cur.querySelectorAll('.row.key')].find(mine) || [...cur.querySelectorAll('.row')].find(mine);
      const v = row && row.querySelector('.v');
      key.classList.toggle('am', !!(v ? row.classList.contains('warn') : warn));
      const h = v ? '<span>' + row.firstElementChild.innerHTML + '</span><b' + (v.textContent.replace(/[^a-zà-ù]/gi, '').length > 12 ? ' class="nome"' : '') + '>' + v.innerHTML + '</b>' : warn ? '<span>' + esc(warn.textContent) + '</span>' : '';
      if (key._h !== h) { key._h = h; key.innerHTML = h; }
      back = res.getBoundingClientRect().top < innerHeight * 0.7;
      const g = back ? t('↑ Dati', '↑ Inputs') : res === warn ? t('Leggi ↓', 'Read ↓') : t('Risultati ↓', 'Results ↓'); if (go.textContent !== g) go.textContent = g;
      dock.hidden = false;
    };
    // la legenda della vista ferma scorre di lato: il dito sulla legenda non deve girare anche la vista 3D
    document.querySelectorAll('.view .cap').forEach(c => c.addEventListener('pointerdown', e => e.stopPropagation()));
    let raf = 0; const all = () => { if (!raf) raf = requestAnimationFrame(() => { raf = 0; place(); sync(); }); };
    btn.onclick = () => { if (cur) (back ? cur.firstElementChild : res).scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth', block: 'start' }); };
    addEventListener('scroll', () => { if (small()) sync(); }, { passive: true });
    addEventListener('resize', all);
    document.addEventListener('focusin', () => { if (small()) sync(); });
    document.addEventListener('focusout', () => setTimeout(all, 150));
    // schede, menu e risultati cambiano la vista da tenere ferma e il numero in fondo
    const main = document.querySelector('main');
    if (main) {
      new MutationObserver(all).observe(main, { subtree: true, attributes: true, attributeFilter: ['hidden'] });
      const mo = new MutationObserver(all); main.querySelectorAll('.out').forEach(o => mo.observe(o, { subtree: true, childList: true, characterData: true }));
    }
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(all);
    place(); sync(); addEventListener('load', all);
  }
  // vista ferma in cima (telefono): quanto spazio prendono i bottoni in alto e la legenda in basso, così il disegno sta tutto nel mezzo; null se la vista non è ferma
  function room(host) {
    host = $(host); if (!host.classList.contains('kb-live')) return null;
    const h = host.getBoundingClientRect(), vis = q => [...host.querySelectorAll(q)].filter(e => e.offsetHeight).map(e => e.getBoundingClientRect());
    return { top: Math.max(0, ...vis('.tl').map(r => r.bottom - h.top)), bottom: Math.max(0, ...vis('.cap').map(r => h.bottom - r.top)) };
  }
  // su iPhone e iPad Safari ingrandisce la pagina da solo quando tocchi un campo con testo sotto i 16 px; con maximum-scale=1 non lo fa, e le due dita ingrandiscono ancora
  function noAutoZoom() {
    if (!(/iP(hone|ad|od)/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1))) return;
    const m = document.querySelector('meta[name=viewport]'); if (m && !/maximum-scale/.test(m.content)) m.content += ',maximum-scale=1';
  }
  // si vede quando premi (stile: .giu in kit.css). Se il dito esce dal tasto o comincia a far scorrere la pagina la luce si spegne e il tasto non scatta
  function press() {
    const KEYS = '.btn,.seg button,.kb-nav a,.kb-cmd a,.kb-cmd button,.kb-home,.kb-dock button,.sat li';
    let giu = null, r = null;
    const su = () => { if (giu) { const b = giu; giu = null; b.classList.remove('giu'); b._tocco = setTimeout(() => b.classList.remove('tocco'), 260); } };
    const key = e => { const b = e.target && e.target.closest ? e.target.closest(KEYS) : null; return b && !b.disabled ? b : null; };
    document.addEventListener('pointerdown', e => { su(); const b = e.button ? null : key(e); if (b) { giu = b; r = b.getBoundingClientRect(); clearTimeout(b._tocco); b.classList.add('giu', 'tocco'); } }, true);
    document.addEventListener('pointermove', e => { if (giu && (e.clientX < r.left - 12 || e.clientX > r.right + 12 || e.clientY < r.top - 12 || e.clientY > r.bottom + 12)) su(); }, { capture: true, passive: true });
    document.addEventListener('pointerup', su, true); document.addEventListener('pointercancel', su, true); addEventListener('blur', su); addEventListener('pagehide', su);
    document.addEventListener('click', e => {
      const b = key(e); if (!b || !b.isConnected || !b.animate || b.classList.contains('pri')) return;
      b.animate([{ backgroundColor: getComputedStyle(document.documentElement).getPropertyValue('--giu').trim() }, {}], { duration: 450, easing: 'ease-out' });
    });
  }
  function init(cur, opt) {
    applyLang(); lega(); bar(cur, opt); press();
    document.querySelectorAll('.seg').forEach(watchScroll);
    noAutoZoom(); liveView();
    if ('serviceWorker' in navigator && /^https?:$/.test(location.protocol)) addEventListener('load', () => { setTimeout(() => { navigator.serviceWorker.register('sw.js').catch(() => {}); }, 3500); });
  }

  /* ---------- numeri ---------- */
  function num(id) {
    const el = $(id); if (!el) return null;
    let v = String(el.value).trim(); if (v === '') return null;
    v = v.replace(/[\s  ']/g, '').replace(/−/g, '-').replace(/[×x]10\^?/i, 'e');
    // separatore decimale: con punto e virgola insieme vale l'ultimo dei due (1.234,5 e 1,234.5);
    // da soli, un punto o una virgola sono decimali (0.366 e 0,366); ripetuti sono migliaia (1.234.567)
    const dot = v.lastIndexOf('.'), com = v.lastIndexOf(',');
    if (dot >= 0 && com >= 0) v = dot > com ? v.replace(/,/g, '') : v.replace(/\./g, '').replace(',', '.');
    else if ((v.match(/\./g) || []).length > 1) v = v.replace(/\./g, '');
    else if ((v.match(/,/g) || []).length > 1) v = v.replace(/,/g, '');
    else v = v.replace(',', '.');
    const x = Number(v); return Number.isFinite(x) ? x : NaN;
  }
  const DEC = en ? '.' : ',';
  function group(s) { return s.replace(/\B(?=(\d{3})+(?!\d))/g, ' '); }
  function fmt(x, d) {
    if (x == null || !Number.isFinite(x)) return '—';
    d = d == null ? 2 : d;
    let s = Math.abs(x).toFixed(d); const p = s.split('.');
    const neg = x < 0 && Number(s) !== 0;
    return (neg ? '−' : '') + group(p[0]) + (p[1] ? DEC + p[1] : '');
  }
  const SUP = { '-': '⁻', '0': '⁰', '1': '¹', '2': '²', '3': '³', '4': '⁴', '5': '⁵', '6': '⁶', '7': '⁷', '8': '⁸', '9': '⁹' };
  function sig(x, n) {     // n cifre significative; potenze di dieci fuori da 10⁻³…10⁷
    if (x == null || !Number.isFinite(x)) return '—';
    n = n || 4; if (x === 0) return '0';
    const ax = Math.abs(x), e = Math.floor(Math.log10(ax));
    if (e < -3 || e > 7) {
      const m = x / Math.pow(10, e);
      return fmt(m, n - 1).replace(new RegExp('\\' + DEC + '?0+$'), '') + '·10' + String(e).split('').map(c => SUP[c]).join('');
    }
    return fmt(x, Math.max(0, n - 1 - e));
  }
  const plain = (x, d) => (x == null || !Number.isFinite(x)) ? '' : fmt(x, d).replace(/ /g, ' ');

  /* ---------- campi ricavati e campi in conflitto ---------- */
  function der(id, x, d) {
    const el = $(id); if (!el) return;
    if (el.dataset.ph === undefined) el.dataset.ph = el.placeholder || '';
    if (el.value.trim() !== '') return;
    const ok = x != null && Number.isFinite(x);
    el.placeholder = ok ? (typeof d === 'string' ? d : (d == null ? sig(x, 5) : plain(x, d))) : el.dataset.ph;
    el.classList.toggle('der', ok);
  }
  function clear(scope) {
    (scope ? $(scope) : document).querySelectorAll('input').forEach(el => {
      if (el.dataset.ph !== undefined) el.placeholder = el.dataset.ph;
      el.classList.remove('der', 'bad');
    });
  }
  function bad(id, on) { const el = $(id); if (el) el.classList.toggle('bad', on !== false); }
  const given = id => { const el = $(id); return !!el && el.value.trim() !== ''; };

  /* ---------- risultati e avvisi ---------- */
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  // voce: ['#', 'Titolo'] oppure [etichetta, valore, unità, nota, classe]  (valore già formattato). Con '@v_p' come prima voce la riga ha anche i passaggi della grandezza v_p (verifica.js)
  function rows(el, list) {
    $(el).innerHTML = list.filter(Boolean).map(r => String(r[0])[0] === '@' ? Object.assign(r.slice(1), { q: r[0].slice(1) }) : r).map(r => r[0] === '#' ? '<h3>' + r[1] + '</h3>' :
      '<div class="row' + (r[4] ? ' ' + r[4] : '') + '"' + (r.q ? ' data-q="' + r.q + '"' : '') + '><span>' + r[0] + '</span><span class="v">' + r[1] + (r[2] ? '<small>' + r[2] + '</small>' : '') + '</span>' +
      (r[3] ? '<span class="n">' + r[3] + '</span>' : '') + '</div>').join('');
  }
  function msg(el, text, kind) { $(el).innerHTML = text ? '<p class="msg' + (kind ? ' ' + kind : '') + '">' + text + '</p>' : ''; }

  /* ---------- ricalcolo e memoria nell'indirizzo ---------- */
  function live(scope, fn, ms) {
    let tm = 0; const go = () => { clearTimeout(tm); tm = setTimeout(fn, ms == null ? 160 : ms); };
    $(scope).addEventListener('input', go); $(scope).addEventListener('change', go); return go;
  }
  let keepIds = [], keepExtra = {}, keepDef = {}, lastSave = [], hook = null;
  function keep(ids, extra) {          // salva solo i campi diversi dai valori predefiniti nell'indirizzo
    keepIds = ids; keepExtra = extra || {}; keepDef = {};
    ids.forEach(id => { const el = $(id); if (!el) return; keepDef[id] = el.type === 'checkbox' ? (el.checked ? '1' : '0') : el.value.trim(); });
    const h = (location.hash || '').slice(1);
    if (h && h.includes('=')) {
      const p = new URLSearchParams(h);
      ids.forEach(id => { const el = $(id); if (!el || !p.has(id)) return; if (el.type === 'checkbox') el.checked = p.get(id) === '1'; else el.value = p.get(id); });
      const v = /^[\w-]+$/.test(p.get('vai') || '') && $(p.get('vai'));   // «vai=id»: la pagina si apre già su quel riquadro (lo usa l'indice degli strumenti)
      if (v) {     // finché la pagina si compone (risultati e grafici arrivano dopo) il riquadro resta in cima; appena tocchi o scorri comandi tu
        // sul telefono la vista ferma in cima copre solo i riquadri della sua scheda: davanti agli altri lo spazio non serve
        const fermo = e => !!e && getComputedStyle(e).position === 'sticky', barra = document.querySelector('.kb');
        const va = () => {
          const c = parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) || 0, lab = v.closest('.lab'), viva = lab && lab.querySelector('.kb-live');
          v.style.scrollMarginTop = (fermo(viva) && !v.contains(viva) ? viva.offsetHeight + 12 : fermo(barra) ? c : 12) - c + 'px'; v.scrollIntoView({ block: 'start' });
        }, segni = ['wheel', 'touchstart', 'pointerdown', 'keydown']; let ro = null, finito = false;
        const basta = () => { finito = true; if (ro) ro.disconnect(); segni.forEach(k => removeEventListener(k, basta, true)); }; segni.forEach(k => addEventListener(k, basta, true));
        const parti = () => { if (finito) return; va(); if (window.ResizeObserver) { ro = new ResizeObserver(va); ro.observe(document.body); } setTimeout(basta, 6000); };
        if (document.readyState === 'complete') setTimeout(parti, 0); else addEventListener('load', () => setTimeout(parti, 0));
      }
      p.vuoto = [...p.keys()].every(k => ['m', 'cm', 'vai', 'vq', 'vx', 'vu'].includes(k));   // l'indirizzo dice solo quale scheda aprire: la pagina mette i suoi esempi, come senza indirizzo
      return p;
    }
    return null;
  }
  function save(extra, salta) {        // salta: campi da lasciare fuori dall'indirizzo
    if (extra) lastSave = [extra, salta]; else [extra, salta] = lastSave;      // senza argomenti (tasto Link, numero da controllare): gli stessi dell'ultima volta
    const p = new URLSearchParams();
    Object.entries(Object.assign({}, keepExtra, extra || {}, hook && hook() || {})).forEach(([k, v]) => { if (v != null && v !== '') p.set(k, v); });
    keepIds.forEach(id => {
      const el = $(id); if (!el || salta && salta.includes(id)) return;
      const cur = el.type === 'checkbox' ? (el.checked ? '1' : '0') : el.value.trim();
      if (cur !== (keepDef[id] ?? '')) p.set(id, cur);
    });
    const s = p.toString(); try { history.replaceState(null, '', location.pathname + location.search + (s ? '#' + s : '')); } catch (e) {}
  }
  function openInSky(o) {
    if (!o || !(o.a > 0)) return;
    const c = o.c || 'earth', e = Math.max(1e-5, Math.min(0.99, Number(o.e) || 0));
    const vals = [c, Number(o.a).toFixed(2), e.toFixed(6), (Number(o.i) || 0).toFixed(3), (Number(o.raan) || 0).toFixed(3), (Number(o.argp) || 0).toFixed(3), (Number(o.nu) || 0).toFixed(3)];
    const qp = new URLSearchParams(); qp.set('nuova', vals.join(','));
    if (o.nm) qp.set('nm', String(o.nm).slice(0, 40));
    if (en) qp.set('lang', 'en');
    location.href = sky() + '?' + qp.toString() + '#cielo';
  }
  function fill(map) { Object.entries(map).forEach(([id, v]) => { const el = $(id); if (!el) return; if (el.type === 'checkbox') el.checked = !!v; else el.value = v; }); }
  function wipe(scope) { $(scope).querySelectorAll('input:not([type=checkbox]):not([type=range]):not([data-keep])').forEach(el => { el.value = ''; }); clear(scope); }

  /* ---------- costanti e utilità di meccanica orbitale ---------- */
  const MU = 398600.4418, RE = 6378.137, J2 = 1.08262668e-3, D2R = Math.PI / 180, G0 = 9.80665, OMEGA_E = 7.2921159e-5;
  function kepler(M, e) { let E = e < 0.8 ? M : Math.PI; for (let k = 0; k < 50; k++) { const d = (E - e * Math.sin(E) - M) / (1 - e * Math.cos(E)); E -= d; if (Math.abs(d) < 1e-13) break; } return E; }
  function nuFromM(M, e) { const E = kepler(((M % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI), e); return 2 * Math.atan2(Math.sqrt(1 + e) * Math.sin(E / 2), Math.sqrt(1 - e) * Math.cos(E / 2)); }
  function gmst(date) {   // tempo siderale medio di Greenwich, rad (IAU 1982)
    const jd = date.getTime() / 86400000 + 2440587.5, T = (jd - 2451545) / 36525;
    let s = 67310.54841 + (876600 * 3600 + 8640184.812866) * T + 0.093104 * T * T - 6.2e-6 * T * T * T;
    return ((s % 86400 + 86400) % 86400) / 86400 * 2 * Math.PI;
  }
  // perifocale → inerziale (ECI). Angoli in radianti.
  function pqw2eci(x, y, i, raan, argp) {
    const cw = Math.cos(argp), sw = Math.sin(argp), ci = Math.cos(i), si = Math.sin(i), co = Math.cos(raan), so = Math.sin(raan);
    const x1 = x * cw - y * sw, y1 = x * sw + y * cw, y2 = y1 * ci, z2 = y1 * si;
    return [x1 * co - y2 * so, x1 * so + y2 * co, z2];
  }

  /* ---------- satelliti reali dal catalogo dell'app ---------- */
  let CAT = null;
  // numero NORAD dal TLE: oltre 99 999 le prime cifre diventano una lettera (Alpha-5: A0000 = 100000, I e O saltate)
  function decodeNorad(s) {
    s = String(s || '').trim();
    const c = s.charCodeAt(0);
    if (c >= 65 && c <= 90) { let v = c - 55; if (c > 73) v--; if (c > 79) v--; return v * 10000 + parseInt(s.slice(1), 10); }
    return parseInt(s, 10);
  }
  function catalog() {
    if (CAT) return CAT;
    CAT = fetch('data/active.txt').then(r => { if (!r.ok) throw new Error('catalogo'); return r.text(); }).then(txt => {
      const L = txt.split(/\r?\n/), out = [];
      for (let k = 0; k < L.length - 2; k++) {
        if (L[k + 1].startsWith('1 ') && L[k + 2].startsWith('2 ') && !L[k].startsWith('1 ') && !L[k].startsWith('2 ')) {
          out.push({ name: L[k].trim().replace(/^0 /, ''), l1: L[k + 1], l2: L[k + 2], norad: decodeNorad(L[k + 1].slice(2, 7)) }); k += 2;
        }
      }
      return out;
    });
    CAT.catch(() => { CAT = null; });
    return CAT;
  }
  // dal numero NORAD: fra i satelliti attivi, poi fra quelli spenti con elementi pubblici (un file a parte, senza nomi: il nome lo porta il Cielo); null se non ce ne sono
  async function satellite(n) {
    const s = (await catalog()).find(x => x.norad === n); if (s) return s;
    const r = await fetch('data/spenti.json'), T = r.ok ? (await r.json()).tle || [] : [], k = T.findIndex(l => l[0] === '1' && decodeNorad(l.slice(2, 7)) === n); if (k < 0) return null;
    const sp = new URLSearchParams(location.search); return { name: decodeNorad(sp.get('sat')) === n && sp.get('nm') || 'NORAD ' + n, l1: T[k], l2: T[k + 1], norad: n };
  }
  function elements(s) {   // elementi medi del TLE (non osculanti): bastano per i calcoli del laboratorio
    const l1 = s.l1, l2 = s.l2;
    const i = +l2.slice(8, 16), raan = +l2.slice(17, 25), e = +('0.' + l2.slice(26, 33).trim()), argp = +l2.slice(34, 42), M = +l2.slice(43, 51), nrev = +l2.slice(52, 63);
    const yy = +l1.slice(18, 20), day = +l1.slice(20, 32), year = yy < 57 ? 2000 + yy : 1900 + yy;
    const epoch = new Date(Date.UTC(year, 0, 1) + (day - 1) * 86400000);
    const n = nrev * 2 * Math.PI / 86400, a = Math.cbrt(MU / (n * n));
    const nu = nuFromM(M * D2R, e) / D2R;
    return { name: s.name, norad: s.norad, i, raan, e, argp, M, nu: (nu + 360) % 360, a, n, revDay: nrev, epoch, hp: a * (1 - e) - RE, ha: a * (1 + e) - RE, T: 2 * Math.PI / n };
  }
  const POP = [25544, 20580, 48274, 40697, 41866, 49260, 43013, 39084];
  let satN = 0;
  function sat(host, onPick, corpi) {      // corpi: attorno a che cosa può girare l'orbita che arriva dal Cielo (di solito solo la Terra)
    host = $(host); host.classList.add('sat'); const id = 'sat' + (++satN);
    host.innerHTML = '<label class="vh" for="' + id + 'Q">' + t('Cerca un satellite', 'Search for a satellite') + '</label>' +
      '<input id="' + id + 'Q" type="search" autocomplete="off" spellcheck="false" placeholder="' + t('Nome o numero NORAD, es. ISS', 'Name or NORAD number, e.g. ISS') + '" role="combobox" aria-expanded="false" aria-controls="' + id + 'L">' +
      '<ul id="' + id + 'L" role="listbox" hidden></ul><p class="satnote">' + t('Oppure inserisci i tuoi numeri qui sotto.', 'Or type your own numbers below.') + '</p>';
    const q = host.querySelector('input'), ul = host.querySelector('ul'), note = host.querySelector('.satnote');
    let list = [], sel = -1;
    const close = () => { ul.hidden = true; q.setAttribute('aria-expanded', 'false'); sel = -1; };
    const draw = () => {
      ul.innerHTML = list.map((s, k) => '<li role="option" id="' + id + 'O' + k + '" aria-selected="' + (k === sel) + '" data-k="' + k + '"><span>' + esc(s.name) + '</span><small>' + s.norad + '</small></li>').join('');
      ul.hidden = !list.length; q.setAttribute('aria-expanded', String(!!list.length));
      if (sel >= 0) q.setAttribute('aria-activedescendant', id + 'O' + sel); else q.removeAttribute('aria-activedescendant');
    };
    const search = () => catalog().then(cat => {
      const v = q.value.trim().toLowerCase();
      if (!v) list = POP.map(n => cat.find(s => s.norad === n)).filter(Boolean);
      else if (/^\d+$/.test(v)) list = cat.filter(s => String(s.norad).startsWith(v)).slice(0, 12);
      else { const a = cat.filter(s => s.name.toLowerCase().startsWith(v)), b = cat.filter(s => !s.name.toLowerCase().startsWith(v) && s.name.toLowerCase().includes(v)); list = a.concat(b).slice(0, 12); }
      sel = -1; draw();
    }).catch(() => { note.textContent = t('Catalogo non disponibile: inserisci i dati a mano.', 'Catalogue not available: type the data by hand.'); });
    const pick = s => {
      close(); q.value = s.name; const el = elements(s);
      note.innerHTML = t('Elementi medi del TLE del ', 'Mean TLE elements, epoch ') + el.epoch.toISOString().slice(0, 16).replace('T', ' ') + ' UTC · <a href="' + sky() + '#sat-' + s.norad + '">' + t('vedilo nel cielo', 'see it in the sky') + '</a>';
      onPick(el);
    };
    q.addEventListener('focus', search); q.addEventListener('input', search);
    q.addEventListener('keydown', e => {
      if (e.key === 'ArrowDown') { if (!list.length) return; sel = Math.min(list.length - 1, sel + 1); draw(); e.preventDefault(); }
      else if (e.key === 'ArrowUp') { if (!list.length) return; sel = Math.max(0, sel - 1); draw(); e.preventDefault(); }
      else if (e.key === 'Enter') { if (!ul.hidden && list[sel >= 0 ? sel : 0]) { pick(list[sel >= 0 ? sel : 0]); e.preventDefault(); } }
      else if (e.key === 'Escape') close();
    });
    ul.addEventListener('mousedown', e => { const li = e.target.closest('li'); if (li) { e.preventDefault(); pick(list[+li.dataset.k]); } });
    q.addEventListener('blur', () => setTimeout(close, 120));
    // ?sat=25544 o ?orb=a,e,i,raan,argp,nu&c=corpo&ep=secondi dal 1970&nm=... (arriva dal Cielo 3D); ang=no: dell'orbita si conoscono solo a, e, i
    const sp = new URLSearchParams(location.search);
    const wantM = sp.get('sat'), want = wantM ? decodeNorad(wantM) : 0;
    const orbM = sp.get('orb');
    if (want) satellite(want).then(s => { if (s) pick(s); else note.textContent = t('Di questo satellite non ci sono elementi pubblici: inserisci i tuoi numeri qui sotto.', 'There are no public elements for this satellite: type your own numbers below.'); }).catch(() => {});
    else if (orbM) {
      const a6 = orbM.split(',').map(Number), c = sp.get('c') || 'earth', nm = sp.get('nm') || t('Oggetto dal Cielo 3D', 'Object from 3D Sky');
      if (a6.length >= 6 && a6.every(Number.isFinite) && a6[0] > 0 && a6[1] >= 0 && a6[1] < 1) {
        const torna = '<a href="' + location.pathname + (en ? '?lang=en' : '') + '">' + t('Ripristina valori d\'esempio', 'Reset example') + '</a>';
        if (!(corpi || ['earth']).includes(c)) {
          note.textContent = t('L\'orbita di ' + nm + ' non è attorno alla Terra, e questi conti valgono solo per la Terra. Inserisci i tuoi numeri qui sotto.', 'The orbit of ' + nm + ' is not around the Earth, and these calculations hold only for the Earth. Type your own numbers below.');
          return { pick };
        }
        const [a, e, i, raan, argp, nu] = a6, E = 2 * Math.atan2(Math.sqrt(1 - e) * Math.sin(nu * D2R / 2), Math.sqrt(1 + e) * Math.cos(nu * D2R / 2)), ep = +sp.get('ep');
        q.value = nm;
        note.innerHTML = t('Dati caricati da «', 'Loaded from “') + esc(nm) + t('» · ', '” · ') +
          (sp.get('ang') === 'no' ? t('quota e inclinazione sono del catalogo; nodo, perigeo e posizione non sono pubblici, quindi qui valgono zero · ', 'altitude and inclination come from the catalogue; node, perigee and position are not public, so here they are zero · ') : '') + torna;
        const el = { name: nm, norad: 0, c, a, e, i, raan, argp, nu, M: ((E - e * Math.sin(E)) / D2R + 360) % 360, epoch: ep ? new Date(ep * 1000) : new Date(), fromOrb: true };
        if (c === 'earth') { const n = Math.sqrt(MU / (a * a * a)); Object.assign(el, { n, revDay: n * 86400 / (2 * Math.PI), hp: a * (1 - e) - RE, ha: a * (1 + e) - RE, T: 2 * Math.PI / n }); }
        setTimeout(() => onPick(el), 0);     // come dal catalogo: quando la pagina ha finito di prepararsi
      }
    }
    return { pick };
  }

  /* ---------- Terra realistica (three.js r128) ---------- */
  function earth(THREE, R, opt) {
    R = R || 1; opt = opt || {};
    const TL = new THREE.TextureLoader(), tx = n => { const x = TL.load('tex/' + n + '.jpg'); x.anisotropy = 8; return x; };
    const sun = (opt.sun || new THREE.Vector3(5, 2.5, 4)).clone().normalize();
    const g = new THREE.Group();
    const mat = new THREE.ShaderMaterial({
      uniforms: { day: { value: tx('day') }, night: { value: tx('night') }, spec: { value: tx('spec') }, sun: { value: sun } },
      vertexShader: 'varying vec2 vUv; varying vec3 vN; varying vec3 vV; void main(){ vUv=uv; vN=normalize(normalMatrix*normal); vec4 mv=modelViewMatrix*vec4(position,1.); vV=normalize(-mv.xyz); gl_Position=projectionMatrix*mv; }',
      fragmentShader: 'uniform sampler2D day,night,spec; uniform vec3 sun; varying vec2 vUv; varying vec3 vN; varying vec3 vV; void main(){ vec3 n=normalize(vN); vec3 L=normalize((viewMatrix*vec4(sun,0.)).xyz); float d=dot(n,L); float k=smoothstep(-0.12,0.18,d); vec3 dc=texture2D(day,vUv).rgb; vec3 nc=texture2D(night,vUv).rgb*1.4; vec3 c=mix(nc,dc*(0.25+0.95*max(d,0.)),k); float sp=texture2D(spec,vUv).r; vec3 h=normalize(L+vV); c+=sp*pow(max(dot(n,h),0.),48.)*0.45*k; float f=pow(1.-max(dot(n,vV),0.),3.); c+=vec3(.25,.5,1.)*f*0.3*(0.2+k); gl_FragColor=vec4(c,1.); }'
    });
    const ball = new THREE.Mesh(new THREE.SphereGeometry(R, 128, 96), mat); g.add(ball);
    const cm = new THREE.MeshPhongMaterial({ transparent: true, opacity: 0.5, depthWrite: false });
    TL.load('tex/clouds.jpg', x => { cm.alphaMap = x; cm.needsUpdate = true; });
    const clouds = new THREE.Mesh(new THREE.SphereGeometry(R * 1.008, 96, 72), cm); g.add(clouds);
    const atm = new THREE.Mesh(new THREE.SphereGeometry(R * 1.08, 64, 48), new THREE.ShaderMaterial({
      transparent: true, side: THREE.BackSide, depthWrite: false, blending: THREE.AdditiveBlending,
      vertexShader: 'varying vec3 vN; void main(){ vN=normalize(normalMatrix*normal); gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }',
      fragmentShader: 'varying vec3 vN; void main(){ float i=pow(0.72-dot(vN,vec3(0.,0.,1.)),3.); gl_FragColor=vec4(.3,.55,1.,1.)*i*0.42; }'
    }));
    g.add(atm);
    return { group: g, ball, clouds, setSun(v) { mat.uniforms.sun.value.copy(v).normalize(); } };
  }
  function stars(THREE, n, r) {
    n = n || 1400; r = r || 80;
    const pos = new Float32Array(n * 3), col = new Float32Array(n * 3);
    for (let k = 0; k < n; k++) {
      const u = Math.random() * 2 - 1, a = Math.random() * 6.283, s = Math.sqrt(1 - u * u), rr = r * (1 + Math.random() * 0.4);
      pos.set([rr * s * Math.cos(a), rr * u, rr * s * Math.sin(a)], k * 3);
      const b = 0.45 + Math.random() * 0.55; col.set([b, b, b * (0.92 + Math.random() * 0.12)], k * 3);
    }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('color', new THREE.BufferAttribute(col, 3));
    return new THREE.Points(g, new THREE.PointsMaterial({ size: r * 0.0018, vertexColors: true, transparent: true, opacity: 0.9, depthWrite: false }));
  }
  // ECI (km) → coordinate three.js con l'asse y in alto e il raggio terrestre come unità
  const v3 = (THREE, p, unit) => new THREE.Vector3(p[0] / (unit || RE), p[2] / (unit || RE), -p[1] / (unit || RE));
  // scena pronta: renderer, camera, controlli, ridimensionamento, ciclo di disegno che si ferma fuori dallo schermo
  // un solo contesto WebGL per pagina: il canvas passa alla vista visibile (i browser ne tengono pochi, e una pagina può avere cinque viste 3D)
  let GL = null;
  function scene3(THREE, host, opt) {
    host = $(host); opt = opt || {};
    if (!GL) { const c0 = document.createElement('canvas'), r0 = new THREE.WebGLRenderer({ canvas: c0, antialias: true, alpha: true }); r0.setPixelRatio(Math.min(devicePixelRatio || 1, 2)); GL = { cv: c0, renderer: r0, owner: null, w: 0, h: 0 }; }
    const cv = GL.cv, renderer = GL.renderer;
    host.prepend(cv); GL.owner = host; GL.w = 0; GL.h = 0;
    const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(opt.fov || 38, 1, 0.01, 2000);
    scene.add(new THREE.AmbientLight(0x8a8a9a, opt.ambient == null ? 0.9 : opt.ambient));
    const light = new THREE.DirectionalLight(0xfff1e0, 1.5); light.position.set(5, 2.5, 4); scene.add(light);
    let controls = null;
    if (THREE.OrbitControls && opt.controls !== false) { host.style.touchAction = 'none'; controls = new THREE.OrbitControls(camera, host); controls.enableDamping = true; controls.dampingFactor = 0.08; controls.enablePan = false;
      // OrbitControls ferma ogni tocco sulla vista per girare la scena: senza questa riga con il dito i tasti sopra la vista non scattano e la legenda non scorre
      host.addEventListener('touchstart', e => { if (e.target.closest && e.target.closest('.tl,.cap,button,a,input,select')) e.stopImmediatePropagation(); }, { capture: true, passive: true }); }
    const size = () => { const w = host.clientWidth, h = host.clientHeight; if (!w || !h) return; camera.aspect = w / h; camera.updateProjectionMatrix(); if (GL.owner === host && (GL.w !== w || GL.h !== h)) { renderer.setSize(w, h, false); GL.w = w; GL.h = h; } };
    if (window.ResizeObserver) new ResizeObserver(() => requestAnimationFrame(size)).observe(host); else addEventListener('resize', size);
    size();
    let vis = true, hooks = [];
    if (window.IntersectionObserver) new IntersectionObserver(es => { vis = es[0].isIntersecting; }).observe(host);
    let last = performance.now();
    (function loop(now) {
      requestAnimationFrame(loop);
      if (controls) controls.enabled = GL.owner === host;
      if (!vis || document.hidden) { last = now; return; }
      const cw = host.clientWidth, ch = host.clientHeight;
      if (!cw || !ch) { last = now; return; }
      if (GL.owner !== host) { host.prepend(cv); GL.owner = host; GL.w = 0; GL.h = 0; if (controls) controls.enabled = true; }
      if (GL.w !== cw || GL.h !== ch) size();
      const dt = Math.min(0.1, (now - last) / 1000); last = now;
      hooks.forEach(f => f(dt, now));
      if (controls) controls.update();
      renderer.render(scene, camera);
    })(last);
    return { THREE, renderer, scene, camera, controls, light, cv, size, onFrame(f) { hooks.push(f); } };
  }
  const has3D = () => { try { const c = document.createElement('canvas'); return !!(window.WebGLRenderingContext && (c.getContext('webgl') || c.getContext('experimental-webgl'))); } catch (e) { return false; } };

  /* ---------- grafici a linee ---------- */
  const C = { cy: '#35d4f2', gr: '#58e07f', vi: '#a995ff', ic: '#cfe3f5', am: '#ffb224', tx3: '#85919d' };
  function ticks(lo, hi, n) {
    if (!Number.isFinite(lo) || !Number.isFinite(hi)) { lo = 0; hi = 1; }
    if (!(hi > lo)) { hi = lo + 1; }
    const span = hi - lo, step0 = span / (n || 5), mag = Math.pow(10, Math.floor(Math.log10(step0))), r = step0 / mag;
    const step = (r < 1.5 ? 1 : r < 3 ? 2 : r < 7 ? 5 : 10) * mag, out = [];
    if (!(step > 0) || !Number.isFinite(step)) return { out: [lo, hi], step: span };
    // v = (k0 + k)·step e non v += step: con passi molto più piccoli di |v| la somma non avanzerebbe mai (ciclo infinito)
    for (let k0 = Math.ceil(lo / step), k = 0; k < 200; k++) { const v = (k0 + k) * step; if (v > hi + step * 1e-9) break; out.push(Math.abs(v) < step * 1e-9 ? 0 : v); }
    return { out, step };
  }
  function tickFmt(v, step) { const d = Math.max(0, -Math.floor(Math.log10(step) + 1e-9)); return Math.abs(v) >= 1e6 || (Math.abs(v) < 1e-3 && v !== 0) ? sig(v, 2) : fmt(v, Math.min(d, 6)); }
  // o = { title, x: [...], series: [{ name, y: [...], color, dash, dots (punti al posto della linea) }], xLabel, yLabel, yFmt(v), xFmt(v), marks: [{ x, label, color, dy }], yMin, yMax, h, xTicks: [...] (tacche scelte, per gli assi logaritmici) }
  function chart(host, o) {
    host = $(host); host.classList.add('chart');
    const ser = o.series || [];
    const draw = () => {
      const W = Math.max(280, host.clientWidth - 16), H = host.classList.contains('kb-live') ? Math.max(130, Math.min(o.h || 230, Math.round(innerHeight * 0.36) - 66)) : o.h || 230, L = 56, Rm = 14, T = 10, B = 34;
      const xs = o.x && o.x.length ? o.x : [0, 1];
      let yMinD = Infinity, yMaxD = -Infinity;
      ser.forEach(s => (s.y || []).forEach(v => { if (Number.isFinite(v)) { if (v < yMinD) yMinD = v; if (v > yMaxD) yMaxD = v; } }));
      if (!Number.isFinite(yMinD)) { yMinD = 0; yMaxD = 1; }
      let y0 = o.yMin != null && Number.isFinite(o.yMin) ? o.yMin : yMinD, y1 = o.yMax != null && Number.isFinite(o.yMax) ? o.yMax : yMaxD;
      if (y0 === y1) { y0 -= 1; y1 += 1; }
      const pad = (y1 - y0) * 0.06; if (o.yMin == null) y0 -= pad; if (o.yMax == null) y1 += pad;
      const x0 = xs[0], x1 = xs[xs.length - 1];
      const X = v => L + (v - x0) / (x1 - x0 || 1) * (W - L - Rm), Y = v => T + (1 - (v - y0) / (y1 - y0)) * (H - T - B);
      const ty = ticks(y0, y1, 5), tx = o.xTicks ? { out: o.xTicks, step: 1 } : ticks(x0, x1, Math.max(3, Math.floor(W / 110)));
      let s = '<svg viewBox="0 0 ' + W + ' ' + H + '" width="' + W + '" height="' + H + '" role="img" aria-label="' + esc(o.title || '') + '">';
      ty.out.forEach(v => { if (v < y0 || v > y1) return; s += '<line class="gd" x1="' + L + '" x2="' + (W - Rm) + '" y1="' + Y(v) + '" y2="' + Y(v) + '"/><text x="' + (L - 6) + '" y="' + (Y(v) + 4) + '" text-anchor="end">' + (o.yFmt ? o.yFmt(v) : tickFmt(v, ty.step)) + '</text>'; });
      tx.out.forEach(v => { if (v < x0 || v > x1) return; s += '<line class="gd" y1="' + T + '" y2="' + (H - B) + '" x1="' + X(v) + '" x2="' + X(v) + '" opacity=".6"/><text x="' + X(v) + '" y="' + (H - B + 15) + '" text-anchor="middle">' + (o.xFmt ? o.xFmt(v) : tickFmt(v, tx.step)) + '</text>'; });
      s += '<line class="ax" x1="' + L + '" x2="' + (W - Rm) + '" y1="' + (H - B) + '" y2="' + (H - B) + '"/>';
      if (o.xLabel) s += '<text x="' + (W - Rm) + '" y="' + (H - 4) + '" text-anchor="end">' + esc(o.xLabel) + '</text>';
      (o.marks || []).forEach(m => { if (m.x < x0 || m.x > x1) return; const sx = X(m.x) + 10 + 7 * (m.label || '').length > W;      // vicino al bordo destro la scritta va a sinistra della riga
        s += '<line x1="' + X(m.x) + '" x2="' + X(m.x) + '" y1="' + T + '" y2="' + (H - B) + '" stroke="' + (m.color || C.tx3) + '" stroke-dasharray="3 3"/><text x="' + (X(m.x) + (sx ? -4 : 4)) + '"' + (sx ? ' text-anchor="end"' : '') + ' y="' + (T + 11 + (m.dy || 0)) + '" style="fill:' + (m.color || C.tx3) + '">' + esc(m.label || '') + '</text>'; });
      (o.bands || []).forEach(b => {
        const bx0 = Math.max(L, Math.min(W - Rm, X(b.x0))), bx1 = Math.max(L, Math.min(W - Rm, X(b.x1)));
        if (bx1 > bx0) s += '<rect x="' + bx0.toFixed(1) + '" width="' + (bx1 - bx0).toFixed(1) + '" y="' + T + '" height="' + (H - T - B) + '" fill="' + (b.color || C.ic) + '" opacity="' + (b.op || 0.06) + '"/>';
      });
      ser.forEach(se => {
        if (se.dots) { (se.y || []).forEach((v, k) => { if (Number.isFinite(v)) s += '<circle cx="' + X(xs[k]).toFixed(1) + '" cy="' + Y(Math.max(y0, Math.min(y1, v))).toFixed(1) + '" r="3" fill="' + (se.color || C.cy) + '"/>'; }); return; }
        let d = '', pen = false;
        (se.y || []).forEach((v, k) => { if (!Number.isFinite(v)) { pen = false; return; } d += (pen ? 'L' : 'M') + X(xs[k]).toFixed(1) + ' ' + Y(Math.max(y0, Math.min(y1, v))).toFixed(1); pen = true; });
        s += '<path d="' + d + '" fill="none" stroke="' + (se.color || C.cy) + '" stroke-width="2" stroke-linejoin="round"' + (se.dash ? ' stroke-dasharray="5 4"' : '') + '/>';
      });
      s += '<line class="hx" y1="' + T + '" y2="' + (H - B) + '" stroke="' + C.ic + '" stroke-opacity=".5" visibility="hidden"/>';
      ser.forEach((se, k) => { s += '<circle data-k="' + k + '" r="4" fill="' + (se.color || C.cy) + '" stroke="#000" stroke-width="2" visibility="hidden"/>'; });
      s += '<rect x="' + L + '" y="' + T + '" width="' + (W - L - Rm) + '" height="' + (H - T - B) + '" fill="transparent" style="cursor:crosshair"/></svg>';
      const head = '<div class="ttl"><b>' + esc(o.title || '') + '</b>' + (o.yLabel ? '<span>' + esc(o.yLabel) + '</span>' : '') +
        (ser.length > 1 ? ser.map(se => '<span style="color:' + (se.color || C.cy) + '"><i' + (se.dash ? ' class="da"' : '') + '></i><span style="color:var(--tx2)">' + esc(se.name) + '</span></span>').join('') : '') + '</div>';
      host.innerHTML = head + s + '<div class="tip" hidden></div>';
      const svg = host.querySelector('svg'), tip = host.querySelector('.tip'), hx = svg.querySelector('.hx'), dots = svg.querySelectorAll('circle[data-k]'), hit = svg.querySelector('rect:last-of-type');
      const show = ev => {
        const r = svg.getBoundingClientRect(), px = (ev.clientX - r.left) * W / r.width;
        const xv = x0 + (px - L) / (W - L - Rm) * (x1 - x0);
        let k = 0, best = Infinity; xs.forEach((v, j) => { const d = Math.abs(v - xv); if (d < best) { best = d; k = j; } });
        hx.setAttribute('x1', X(xs[k])); hx.setAttribute('x2', X(xs[k])); hx.setAttribute('visibility', 'visible');
        let html = '<span style="color:var(--tx2)">' + (o.xName ? esc(o.xName) + ' ' : '') + (o.xFmt ? o.xFmt(xs[k]) : sig(xs[k], 4)) + '</span>';
        ser.forEach((se, j) => { const v = (se.y || [])[k]; const c = dots[j]; if (Number.isFinite(v)) { c.setAttribute('cx', X(xs[k])); c.setAttribute('cy', Y(Math.max(y0, Math.min(y1, v)))); c.setAttribute('visibility', 'visible'); } else c.setAttribute('visibility', 'hidden');
          html += '<span style="color:' + (se.color || C.cy) + '">' + (ser.length > 1 ? esc(se.name) + ' ' : '') + (o.yFmt ? o.yFmt(v) : sig(v, 4)) + (o.unit ? ' ' + esc(o.unit) : '') + '</span>'; });
        tip.innerHTML = html; tip.hidden = false;
        const hr = host.getBoundingClientRect(), tw = tip.offsetWidth, cx = ev.clientX - hr.left;
        tip.style.left = Math.min(hr.width - tw - 6, Math.max(6, cx + 12)) + 'px'; tip.style.top = (ev.clientY - hr.top - 46) + 'px';
      };
      const hide = () => { tip.hidden = true; hx.setAttribute('visibility', 'hidden'); dots.forEach(c => c.setAttribute('visibility', 'hidden')); };
      hit.addEventListener('pointermove', show); hit.addEventListener('pointerdown', show); hit.addEventListener('pointerleave', hide);
    };
    draw();
    if (!host._ro && window.ResizeObserver) { let w = host.clientWidth, raf = 0; host._ro = new ResizeObserver(() => { cancelAnimationFrame(raf); raf = requestAnimationFrame(() => { if (host._draw && Math.abs(host.clientWidth - w) > 4) { w = host.clientWidth; host._draw(); } }); }); host._ro.observe(host); }
    host._draw = draw;
  }

  function unchart(host) { host = $(host); if (!host) return; host._draw = null; host.innerHTML = ''; }   // toglie un grafico (non si ridisegna più)

  /* ---------- salvare i risultati ---------- */
  function csv(name, head, data) {
    const sep = en ? ',' : ';', dec = v => typeof v === 'number' ? (en ? String(v) : String(v).replace('.', ',')) : '"' + String(v).replace(/"/g, '""') + '"';
    const txt = [head.map(dec).join(sep)].concat(data.map(r => r.map(dec).join(sep))).join('\r\n');
    const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob(['﻿' + txt], { type: 'text/csv' })); a.download = name; document.body.append(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500);
  }

  /* ---------- schede di modo ---------- */
  function tabs(host, onChange) {     // <div class="seg" role="tablist"><button role="tab" data-m="..." aria-controls="...">
    host = $(host); const bs = [...host.querySelectorAll('[role=tab]')];
    const set = m => {
      if (!bs.some(b => b.dataset.m === m)) return;   // una scheda che non c'è (un collegamento vecchio): resta quella di adesso, non una pagina vuota
      const old = bs.find(b => b.getAttribute('aria-selected') === 'true'), now = bs.find(b => b.dataset.m === m);
      bs.forEach(b => { const on = b === now; b.setAttribute('aria-selected', String(on)); b.tabIndex = on ? 0 : -1; if (on && b.scrollIntoView) b.scrollIntoView({ inline: 'center', block: 'nearest', behavior: 'smooth' }); const p = $(b.getAttribute('aria-controls')); if (p) p.hidden = !on; });
      // la riga ciano scorre dalla scheda di prima a questa
      if (old && now && old !== now && now.animate && now.offsetWidth && !matchMedia('(prefers-reduced-motion:reduce)').matches) now.animate([{ transform: 'translateX(' + (old.offsetLeft - now.offsetLeft) + 'px) scaleX(' + old.offsetWidth / now.offsetWidth + ')' }, { transform: 'none' }], { duration: 260, easing: 'cubic-bezier(.22,1,.36,1)', pseudoElement: '::after' });
      onChange && onChange(m);
    };
    host.addEventListener('click', e => { const b = e.target.closest('[role=tab]'); if (b) set(b.dataset.m); });
    host.addEventListener('keydown', e => { const k = bs.indexOf(document.activeElement); if (k < 0) return; let j = k; if (e.key === 'ArrowRight') j = (k + 1) % bs.length; else if (e.key === 'ArrowLeft') j = (k - 1 + bs.length) % bs.length; else return; bs[j].focus(); set(bs[j].dataset.m); e.preventDefault(); });
    return { set, get: () => (bs.find(b => b.getAttribute('aria-selected') === 'true') || bs[0]).dataset.m };
  }

  return { $, lang, en, t, init, applyLang, SUBJ, passo, sky, openInSky, num, fmt, sig, plain, der, clear, bad, given, esc, rows, msg, live, keep, save, resave: () => save(), saveHook: f => { hook = f; }, fill, wipe, decodeNorad,
    MU, RE, J2, D2R, G0, OMEGA_E, kepler, nuFromM, gmst, pqw2eci, catalog, satellite, elements, sat, earth, stars, v3, scene3, has3D, C, chart, unchart, ticks, csv, tabs, room };
})();
