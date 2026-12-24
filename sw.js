/* Keplario: service worker.
   Tiene una copia del sito sul dispositivo, così l'app si apre anche senza rete.

   - Pagine (index.html e quelle del laboratorio, come orbite.html): prima la rete, la copia locale se la rete manca.
   - Dati che cambiano (data/active.txt, meta.json, missioni.json, probes.json, lanci.json, meteo_spaziale.json, sonde_storie.json, gcat.json, spenti.json, luminosi.json, eop.json,
     traiettorie/ e l'elenco dei modelli modelli/indice.json): prima la rete, la copia locale se la rete manca. Si copiano tutti
     all'installazione, così dalla seconda apertura in poi anche senza rete non manca niente di ciò che la pagina chiede all'avvio.
   - Orbite degli anni passati (data/storici/): l'indice si copia all'installazione, i file (da 20 a 130 kB per satellite) al primo uso.
   - Effemeridi degli asteroidi (data/asteroidi/): anche loro prima la rete; l'indice si copia all'installazione, i file degli
     asteroidi (da 110 a 420 kB l'uno) al primo uso nel laboratorio.
   - Tutto il resto (librerie, caratteri, texture, stelle, icone): subito la copia locale,
     che viene poi rinfrescata in sottofondo per l'apertura successiva. I modelli 3D (modelli/) si copiano
     al primo uso: senza rete si vedono quelli già aperti almeno una volta.

   Cambia VERSIONE solo per buttare via le copie vecchie (per esempio dopo aver tolto dei file). */
'use strict';

const VERSIONE = 'atlante-v11';
const BASE = new URL('./', self.location).href;          // cartella in cui vive il sito
const INDICE = new URL('index.html', BASE).href, INDICE_EN = new URL('en/index.html', BASE).href;

const FISSI = [
  'index.html', 'en/index.html', 'stasera.html', 'domande.html',
  'laboratorio.html', 'orbite.html', 'assetto.html', 'propulsione.html', 'strutture.html', 'comunicazioni.html', 'sistemi.html', 'lagrange.html', 'volo.html', 'osservazioni.html', 'calcolatore.html',
  'manifest.webmanifest', 'LICENZE.txt',
  'vendor/three.min.js', 'vendor/OrbitControls.js', 'vendor/LineSegmentsGeometry.js', 'vendor/LineGeometry.js',
  'vendor/LineMaterial.js', 'vendor/LineSegments2.js', 'vendor/Line2.js', 'vendor/GLTFLoader.js', 'vendor/satellite.min.js', 'vendor/astronomy.browser.min.js',
  'fonts/b612-latin-400-normal.woff2', 'fonts/b612-latin-700-normal.woff2',
  'fonts/b612-mono-latin-400-normal.woff2', 'fonts/b612-mono-latin-700-normal.woff2',
  'icone/icona.svg', 'icone/icona-32.png', 'icone/icona-180.png', 'icone/icona-192.png', 'icone/icona-512.png', 'icone/icona-maschera-512.png',
  'tex/day.jpg', 'tex/night.jpg', 'tex/spec.jpg', 'tex/clouds.jpg', 'tex/sun.jpg', 'tex/mercury.jpg', 'tex/venus.jpg', 'tex/moon.jpg',
  'tex/mars.jpg', 'tex/jupiter.jpg', 'tex/saturn.jpg', 'tex/ring.png', 'tex/uranus.jpg', 'tex/neptune.jpg',
  'data/stars.json', 'data/costellazioni.json', 'data/campo_marte.json', 'data/citta.txt', 'data/igrf.json', 'data/meteo_passato.json',
  'data/gravita_terra.json', 'data/gravita_luna.json', 'data/gravita_marte.json', 'data/gravita_venere.json',
];
const VARIABILI = ['data/meta.json', 'data/active.txt', 'data/missioni.json', 'data/probes.json', 'data/lanci.json', 'data/meteo_spaziale.json',
  'data/sonde_storie.json', 'data/gcat.json', 'data/spenti.json', 'data/luminosi.json', 'data/eop.json', 'data/traiettorie/indice.json', 'data/storici/indice.json', 'modelli/indice.json', 'data/asteroidi/indice.json'];
// Le traiettorie reali delle sonde (data/traiettorie/<ID>.json), le orbite passate (data/storici/) e la spinta delle sonde (data/spinta.json) si rigenerano ogni tanto: anche loro prima la rete.
const eVariabile = rel => VARIABILI.includes(rel) || rel === 'data/spinta.json' || /^data\/(traiettorie|storici|asteroidi)\/[A-Za-z0-9_-]+\.json$/.test(rel);

const chiave = url => { const u = new URL(url); return u.origin + u.pathname; };   // senza ?query e #frammento

// Mette da parte una copia della risposta senza far aspettare la pagina: la scrittura prosegue in sottofondo.
function salva(ev, cache, url, risposta) {
  if (risposta && risposta.status === 200 && risposta.type === 'basic') {
    const scrittura = cache.put(chiave(url), risposta.clone()).catch(() => { /* spazio esaurito: si continua senza copia */ });
    if (ev) ev.waitUntil(scrittura);
  }
  return risposta;
}

self.addEventListener('install', ev => {
  ev.waitUntil((async () => {
    const cache = await caches.open(VERSIONE);
    // Un file che non si riesce a scaricare non blocca l'installazione: verrà copiato al primo uso.
    await Promise.all(FISSI.concat(VARIABILI).map(async rel => {
      const url = new URL(rel, BASE).href;
      try { const r = await fetch(url, { cache: 'no-cache' }); if (r.status === 200) await cache.put(chiave(url), r); } catch (e) {}
    }));
    // Traiettorie reali: i file elencati nell'indice si copiano subito (circa 2,5 MB), così il Cielo mostra i percorsi veri anche senza rete.
    // Quelli oltre 300 kB (migliaia di orbite attorno alla Luna) si copiano quando servono, come nella pagina (TRJ_KB).
    try {
      const ind = await cache.match(chiave(new URL('data/traiettorie/indice.json', BASE).href));
      const sonde = ind ? (await ind.json()).sonde || {} : {};
      const ids = Object.keys(sonde).filter(id => /^[A-Za-z0-9_-]+$/.test(id) && !(sonde[id].kb > 300));
      await Promise.all(ids.map(async id => {
        const url = new URL('data/traiettorie/' + id + '.json', BASE).href;
        try { const r = await fetch(url, { cache: 'no-cache' }); if (r.status === 200) await cache.put(chiave(url), r); } catch (e) {}
      }));
    } catch (e) {}
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', ev => {
  ev.waitUntil((async () => {
    for (const nome of await caches.keys()) if (nome.startsWith('atlante-') && nome !== VERSIONE) await caches.delete(nome);
    await self.clients.claim();
  })());
});

function conScadenza(promessa, ms) {
  return new Promise((ok, no) => { const t = setTimeout(() => no(new Error('tempo scaduto')), ms); promessa.then(v => { clearTimeout(t); ok(v); }, e => { clearTimeout(t); no(e); }); });
}

// Prima la rete; se manca o tarda troppo, la copia locale.
async function primaLaRete(ev, urlCopia, attesaMs) {
  const cache = await caches.open(VERSIONE);
  const inCopia = await cache.match(chiave(urlCopia));
  const rete = fetch(ev.request).then(r => salva(ev, cache, urlCopia, r));
  if (!inCopia) return rete;
  try { const r = await conScadenza(rete, attesaMs); if (r && r.ok) return r; } catch (e) { rete.catch(() => {}); }
  return inCopia;
}

// Subito la copia locale; in sottofondo se ne scarica una nuova per la prossima volta.
async function copiaPoiRete(ev) {
  const cache = await caches.open(VERSIONE), url = ev.request.url;
  const inCopia = await cache.match(chiave(url));
  const rete = fetch(ev.request).then(r => salva(ev, cache, url, r));
  if (inCopia) { ev.waitUntil(rete.catch(() => {})); return inCopia; }
  return rete;
}

self.addEventListener('fetch', ev => {
  const richiesta = ev.request;
  if (richiesta.method !== 'GET' || richiesta.headers.has('range')) return;
  if (!richiesta.url.startsWith(BASE)) return;                       // CelesTrak e ogni altro sito passano senza essere toccati
  const rel = new URL(richiesta.url).pathname.slice(new URL(BASE).pathname.length);
  if (richiesta.mode === 'navigate') {                               // apertura della pagina: index.html o la versione inglese in en/
    if (rel === '' || rel === 'index.html') ev.respondWith(primaLaRete(ev, INDICE, 4000));
    else if (rel === 'en') ev.respondWith(Response.redirect(BASE + 'en/' + new URL(richiesta.url).search, 302));
    else if (rel === 'en/' || rel === 'en/index.html') ev.respondWith(primaLaRete(ev, INDICE_EN, 4000));
    else if (/^[a-z]+\.html$/.test(rel)) ev.respondWith(primaLaRete(ev, richiesta.url, 4000));   // pagine del laboratorio
    return;
  }
  if (rel === 'sw.js') return;
  if (eVariabile(rel)) { ev.respondWith(primaLaRete(ev, richiesta.url, 12000)); return; }
  ev.respondWith(copiaPoiRete(ev));
});
