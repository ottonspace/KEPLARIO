#!/usr/bin/env python3
"""Prova del sito autonomo in un browser reale: caricamento senza CDN, service worker, apertura senza rete, installabilità."""
import json, sys, time, pathlib
from playwright.sync_api import sync_playwright
from comune import ARGOMENTI_CHROMIUM, PRONTO, TEMPO_MAX_MS, apri, avvia_server, contesto, ferma_server

SITO = pathlib.Path(sys.argv[1]).resolve()
OUT = pathlib.Path(sys.argv[2]).resolve(); OUT.mkdir(parents=True, exist_ok=True)
PORT, srv = avvia_server(SITO, 8765)
URL = f'http://localhost:{PORT}/'
esito = {}
try:
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=ARGOMENTI_CHROMIUM)
        esterni, errori, falliti = [], [], []
        ctx = contesto(br, URL, esterni, viewport={'width': 1440, 'height': 900}, locale='it-IT')
        page = ctx.new_page()
        page.on('console', lambda m: errori.append(m.text) if m.type == 'error' else None)
        page.on('pageerror', lambda e: errori.append('pageerror: ' + str(e)))
        page.on('requestfailed', lambda r: falliti.append(r.url))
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
        # installabilità (protocollo di Chrome)
        cdp = ctx.new_cdp_session(page)
        man = cdp.send('Page.getAppManifest')
        esito['manifest_url'] = man.get('url'); esito['manifest_errori'] = man.get('errors')
        try: esito['installabilita_errori'] = cdp.send('Page.getInstallabilityErrors').get('installabilityErrors')
        except Exception as e: esito['installabilita_errori'] = 'n/d: ' + str(e)[:80]
        # senza rete: ricarica
        ctx.set_offline(True)
        errori_prima = len(errori)
        page.reload()
        page.wait_for_function(PRONTO, timeout=TEMPO_MAX_MS)
        time.sleep(3)
        esito['senza_rete'] = page.evaluate('atlante.state()')
        esito['senza_rete_stamp'] = page.inner_text('#stamp')
        esito['senza_rete_caratteri'] = page.evaluate('[...document.fonts].filter(f=>f.status==="loaded").length')
        page.screenshot(path=str(OUT / '4-senza-rete.png'))
        esito['errori_senza_rete'] = errori[errori_prima:]
        ctx.set_offline(False)
        # telefono
        tel = contesto(br, URL, esterni, viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True, locale='it-IT')
        p2 = tel.new_page(); apri(p2, URL, attesa_sonde=False); time.sleep(3)
        p2.screenshot(path=str(OUT / '5-telefono.png'))
        esito['telefono_scorrimento'] = p2.evaluate('[document.documentElement.scrollWidth,innerWidth]')
        esito['richieste_esterne'] = sorted(set(esterni)); esito['errori_console'] = errori[:errori_prima][:12]; esito['richieste_fallite'] = [f for f in falliti if f.startswith(URL)][:12]
        br.close()
finally:
    ferma_server(srv)
print(json.dumps(esito, indent=1, ensure_ascii=False))
