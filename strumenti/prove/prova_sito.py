#!/usr/bin/env python3
"""Prova del sito autonomo in un browser reale: caricamento senza CDN, service worker, apertura senza rete, installabilità.
Esce con errore se la pagina chiede file esterni (oltre a CelesTrak, che è facoltativo), se un file del sito manca, se c'è un
errore JavaScript, se senza rete manca qualcosa che serviva o se la pagina scorre di lato sul computer o sul telefono."""
import json, sys, time, pathlib
from playwright.sync_api import sync_playwright
from comune import ARGOMENTI_CHROMIUM, PRONTO, TEMPO_MAX_MS, apri, avvia_server, contesto, ferma_server, fine, osserva

SITO = pathlib.Path(sys.argv[1]).resolve()
OUT = pathlib.Path(sys.argv[2]).resolve(); OUT.mkdir(parents=True, exist_ok=True)
PORT, srv = avvia_server(SITO, 8765)
URL = f'http://localhost:{PORT}/'
esito = {}
try:
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=ARGOMENTI_CHROMIUM)
        esterni, problemi = [], []
        ctx = contesto(br, URL, esterni, viewport={'width': 1440, 'height': 900}, locale='it-IT')
        page = osserva(ctx.new_page(), URL, problemi)
        apri(page, URL)
        esito['stato'] = page.evaluate('atlante.state()')
        esito['librerie'] = page.evaluate('[...document.scripts].filter(s=>s.src).map(s=>new URL(s.src).pathname)')
        page.evaluate('document.fonts.ready.then(()=>1)')
        esito['caratteri'] = page.evaluate('[...document.fonts].filter(f=>f.status==="loaded").map(f=>f.family+" "+f.weight)')
        esito['margine_body'] = page.evaluate('getComputedStyle(document.body).margin')
        esito['nascosti_visibili'] = page.evaluate('[...document.querySelectorAll("[hidden]")].filter(e=>getComputedStyle(e).display!=="none").map(e=>e.id||e.className)')
        esito['scorrimento'] = page.evaluate('[document.documentElement.scrollWidth,innerWidth,document.documentElement.scrollHeight,innerHeight]')
        esito['stamp'] = page.inner_text('#stamp')
        time.sleep(2.5)
        page.screenshot(path=str(OUT / '1-apertura.png'))
        page.evaluate('atlante.select(25544)'); time.sleep(3.5)
        page.screenshot(path=str(OUT / '2-iss.png'))
        esito['iss'] = page.evaluate('document.querySelector("#detail h2").textContent')
        page.evaluate('atlante.probe("MRO")'); time.sleep(3.5)
        page.screenshot(path=str(OUT / '3-mro.png'))
        esito['mro_quota'] = page.evaluate('document.getElementById("sAlt").textContent')
        # service worker
        page.evaluate('navigator.serviceWorker.ready.then(()=>1)')
        page.wait_for_function('navigator.serviceWorker.controller!==null', timeout=TEMPO_MAX_MS)
        # il nome della cache lo decide sw.js (cambia con VERSIONE): si legge da caches.keys(), e si aspetta che ci sia qualcosa dentro
        page.wait_for_function('caches.keys().then(n=>Promise.all(n.map(x=>caches.open(x).then(c=>c.keys())))).then(a=>a.flat().length>0)', timeout=TEMPO_MAX_MS)
        time.sleep(2)
        esito['nomi_cache'] = page.evaluate('caches.keys()')
        esito['copie_locali'] = page.evaluate('caches.keys().then(n=>Promise.all(n.map(x=>caches.open(x).then(c=>c.keys())))).then(a=>a.flat().map(r=>new URL(r.url).pathname).sort())')
        assert esito['copie_locali'], 'il service worker non ha salvato nessuna copia'
        # i dati che la pagina chiede all'apertura devono esserci tutti già dopo la prima visita, prima di restare senza rete
        mancanti = [f for f in ('/index.html', '/data/active.txt', '/data/probes.json', '/data/gcat.json', '/data/eop.json', '/modelli/indice.json',
                                '/data/traiettorie/indice.json', '/vendor/three.min.js', '/tex/day.jpg') if f not in esito['copie_locali']]
        assert not mancanti, ('mancano nella copia locale', mancanti)
        # installabilità (protocollo di Chrome)
        cdp = ctx.new_cdp_session(page)
        man = cdp.send('Page.getAppManifest')
        esito['manifest_url'] = man.get('url'); esito['manifest_errori'] = man.get('errors')
        try: esito['installabilita_errori'] = cdp.send('Page.getInstallabilityErrors').get('installabilityErrors')
        except Exception as e: esito['installabilita_errori'] = 'n/d: ' + str(e)[:80]
        assert not esito['manifest_errori'], ('errori nel manifest', esito['manifest_errori'])
        assert not isinstance(esito['installabilita_errori'], list) or not esito['installabilita_errori'], ('non installabile', esito['installabilita_errori'])
        # senza rete: ricarica
        ctx.set_offline(True)
        prima_senza_rete = len(problemi)
        page.reload()
        page.wait_for_function(PRONTO, timeout=TEMPO_MAX_MS)
        time.sleep(3)
        esito['senza_rete'] = page.evaluate('atlante.state()')
        assert esito['senza_rete']['N'] > 0 and esito['senza_rete']['P'] > 0, esito['senza_rete']
        esito['senza_rete_stamp'] = page.inner_text('#stamp')
        esito['senza_rete_caratteri'] = page.evaluate('[...document.fonts].filter(f=>f.status==="loaded").length')
        page.screenshot(path=str(OUT / '4-senza-rete.png'))
        esito['problemi senza rete'] = problemi[prima_senza_rete:]
        ctx.set_offline(False)
        # telefono
        tel = contesto(br, URL, esterni, viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True, locale='it-IT')
        p2 = osserva(tel.new_page(), URL, problemi); apri(p2, URL, attesa_sonde=False); time.sleep(3)
        p2.screenshot(path=str(OUT / '5-telefono.png'))
        esito['telefono_scorrimento'] = p2.evaluate('[document.documentElement.scrollWidth,innerWidth]')
        esito['richieste_esterne'] = sorted(set(esterni))
        br.close()
    assert not esito['richieste_esterne'], ('la pagina chiede file a siti esterni', esito['richieste_esterne'])
    assert not esito['nascosti_visibili'], ('elementi [hidden] visibili', esito['nascosti_visibili'])
    assert esito['scorrimento'][0] <= esito['scorrimento'][1] and esito['telefono_scorrimento'][0] <= esito['telefono_scorrimento'][1], \
        ('la pagina scorre di lato', esito['scorrimento'], esito['telefono_scorrimento'])
finally:
    ferma_server(srv)
fine(esito, problemi)
