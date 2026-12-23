#!/usr/bin/env python3
"""Prova del sito autonomo in un browser reale: caricamento senza CDN, service worker, apertura senza rete, installabilità.
Esce con errore se la pagina chiede file esterni (oltre a CelesTrak, che è facoltativo), se un file del sito manca, se c'è un
errore JavaScript, se senza rete manca qualcosa che serviva o se la pagina scorre di lato sul computer o sul telefono.
Controlla anche che all'ingresso la vista 3D arrivi in fondo alla finestra (sul telefono fino al riquadro) e mostri un satellite alla luce
del Sole, che nell'elenco i satelliti in evidenza stiano prima dei punti di Lagrange e che sul telefono i comandi siano alti almeno 44 px."""
import json, math, sys, time, pathlib
from playwright.sync_api import sync_playwright
from comune import ARGOMENTI_CHROMIUM, PRONTO, TEMPO_MAX_MS, apri, avvia_server, cima_ferma, contesto, ferma_server, fine, osserva

SITO = pathlib.Path(sys.argv[1]).resolve()
OUT = pathlib.Path(sys.argv[2]).resolve(); OUT.mkdir(parents=True, exist_ok=True)
PORT, srv = avvia_server(SITO, 8765)
URL = f'http://localhost:{PORT}/'
esito = {}
# comandi visibili più bassi di 44 px (mezzo pixel di tolleranza): barre, ricerca e scheda dell'oggetto scelto
BASSI = '''[...document.querySelectorAll('.top button,.top a,.searchrow input,.searchrow button,.bottom button,#detail button,#detail a.sk')]
  .filter(e=>e.offsetWidth>0&&!e.closest('[hidden],.pop')).map(e=>[(e.id||e.textContent).trim(),e.getBoundingClientRect().height]).filter(x=>x[1]<43.5)'''


def alla_luce(norad, ms, ms_sole):
    """Il satellite è fuori dall'ombra della Terra? Ricalcolato da capo: SGP4 di Python, direzione del Sole con la formula breve
    dell'Astronomical Almanac (0,01°) all'istante ms_sole, ombra cilindrica."""
    from sgp4.api import Satrec, jday
    righe = (SITO / 'data' / 'active.txt').read_text(encoding='utf-8').splitlines()
    k = next(i for i, r in enumerate(righe) if r.startswith('1 ') and r[2:7].strip() == str(norad))
    err, r, _ = Satrec.twoline2rv(righe[k], righe[k + 1]).sgp4(2440587.5, ms / 864e5)
    assert err == 0, ('SGP4', norad, err)
    n = 2440587.5 + ms_sole / 864e5 - 2451545.0
    L, g, eps = math.radians(280.460 + 0.9856474 * n), math.radians(357.528 + 0.9856003 * n), math.radians(23.439 - 4e-7 * n)
    lam = L + math.radians(1.915 * math.sin(g) + 0.020 * math.sin(2 * g))
    s = (math.cos(lam), math.cos(eps) * math.sin(lam), math.sin(eps) * math.sin(lam))
    lungo = sum(a * b for a, b in zip(r, s))
    return lungo > 0 or math.sqrt(sum(a * a for a in r) - lungo * lungo) > 6378.137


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
        mancanti = [f for f in ('/index.html', '/data/active.txt', '/data/probes.json', '/data/gcat.json', '/data/spenti.json', '/data/eop.json', '/data/igrf.json', '/data/meteo_passato.json', '/data/storici/indice.json', '/modelli/indice.json', '/stasera.html', '/data/luminosi.json', '/data/costellazioni.json',
                                '/data/traiettorie/indice.json', '/vendor/three.min.js', '/tex/day.jpg') if f not in esito['copie_locali']]
        assert not mancanti, ('mancano nella copia locale', mancanti)
        # i percorsi veri delle sonde si caricano e si copiano subito, tranne i file oltre 300 kB: quelli quando servono, per esempio quando si sceglie la loro sonda
        sonde = json.loads((SITO / 'data' / 'traiettorie' / 'indice.json').read_text(encoding='utf-8'))['sonde']
        copiate = {pathlib.PurePosixPath(f).stem for f in esito['copie_locali'] if f.startswith('/data/traiettorie/')} - {'indice'}
        pesanti = sorted((i for i, s in sonde.items() if s['kb'] > 300), key=lambda i: sonde[i]['kb'])
        assert copiate == set(sonde) - set(pesanti), ('percorsi delle sonde nella copia locale: mancano o non dovevano esserci', sorted(copiate ^ (set(sonde) - set(pesanti))))
        if pesanti:
            s = sonde[pesanti[0]]; page.evaluate('t=>atlante.setTime(t)', ((s['da'] + s['a']) / 2 - 2440587.5) * 864e5)
            with page.expect_response(lambda r: r.url.endswith(f'/data/traiettorie/{pesanti[0]}.json') and r.ok, timeout=TEMPO_MAX_MS): page.evaluate('i=>atlante.probe(i)', pesanti[0])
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
        p2.evaluate('atlante.select(25544)'); p2.wait_for_selector('#btnNear')
        esito['telefono_comandi_bassi'] = p2.evaluate(BASSI)
        esito['cima_cielo'] = cima_ferma(p2)
        p2.screenshot(path=str(OUT / '6-telefono-iss.png'))
        # in fondo iOS chiede 34 px liberi. Nell'app installata (la pagina la riconosce da navigator.standalone) la barra dei pianeti ne lascia 20
        # sotto di sé, in Safari tutti e 34; in tutti e due i casi il suo colore arriva al bordo dello schermo, senza una fascia nera
        for dove in ('installata', 'in Safari'):
            p4 = tel.new_page(); tel.new_cdp_session(p4).send('Emulation.setSafeAreaInsetsOverride', {'insets': {'top': 0, 'bottom': 34}})
            if dove == 'installata': p4.add_init_script("Object.defineProperty(Navigator.prototype,'standalone',{get:()=>true})")
            p4.goto(URL + '#cielo', wait_until='domcontentloaded'); p4.add_style_tag(content='#loading{display:none!important}')
            barra = p4.locator('.bottom').bounding_box(); sotto = barra['y'] + barra['height']
            colore = [p4.screenshot(clip={'x': 2, 'y': y, 'width': 8, 'height': 3}) for y in (barra['y'] + 4, sotto + 1, 841)]
            esito['fondo ' + dove] = [844 - sotto, 'colore della barra fino al bordo' if colore[0] == colore[1] == colore[2] else 'fascia di un altro colore']; p4.close()
        # pagina d'ingresso da computer: la vista 3D riempie la finestra fino in fondo
        ing = contesto(br, URL, esterni, viewport={'width': 1440, 'height': 900}, locale='it-IT')
        p3 = osserva(ing.new_page(), URL, problemi); p3.goto(URL); p3.wait_for_function(PRONTO, timeout=TEMPO_MAX_MS)
        esito['ingresso_vista'] = p3.evaluate('[document.getElementById("app").classList.contains("intro"),document.getElementById("gl").getBoundingClientRect().bottom,innerHeight]')
        # il satellite dell'ingresso sta alla luce del Sole: si chiede alla pagina quale sceglierebbe ogni 10 minuti nelle prossime 24 ore
        esito['ingresso_satellite'] = p3.evaluate('document.querySelector("#hvLive b").textContent')
        adesso = p3.evaluate('atlante.sup.simMs')
        scelti = p3.evaluate('t=>[...Array(144).keys()].map(k=>[t+k*6e5,...atlante.introPick(t+k*6e5)])', adesso)
        esito['ingresso_scelte'] = {n: sum(1 for x in scelti if x[3] == n) for n in sorted({x[3] for x in scelti})}
        esito['ingresso_al_sole'] = sum(alla_luce(x[1], x[0], adesso) for x in scelti) / len(scelti)
        esito['evidenza_prima'] = p3.evaluate('!!(document.getElementById("secFeat").compareDocumentPosition(document.getElementById("secProbes"))&Node.DOCUMENT_POSITION_FOLLOWING)')
        # la stessa pagina su un telefono: ai lati del riquadro la vista finisce dove lui comincia. Il cielo, che è nero, qui diventa
        # bianco: così si vede fin dove arriva la vista, e sotto quel punto tutto deve restare nero come nell'angolo in basso
        p3.set_viewport_size({'width': 390, 'height': 844}); p3.evaluate("document.getElementById('gl').style.filter='invert(1)'"); time.sleep(2)
        alto = p3.evaluate('document.querySelector(".hv-card").getBoundingClientRect().top')
        lati = [p3.screenshot(clip={'x': 2, 'y': y, 'width': 8, 'height': 8}) for y in (alto - 12, alto + 4, 834)]
        esito['ingresso_telefono'] = {'vista sopra al riquadro': lati[0] != lati[2], 'nero ai suoi lati': lati[1] == lati[2]}
        # app installata su iPhone: all'ingresso, passando al Cielo e una volta dentro la cima resta ferma, altrimenti iOS la sfoca
        esito['cima_ingresso'] = cima_ferma(p3); p3.click('text=Esplora il Cielo 3D'); esito['cima_passaggio'] = cima_ferma(p3)
        p3.wait_for_function('document.getElementById("about").hidden', timeout=TEMPO_MAX_MS); esito['cima_dopo_ingresso'] = cima_ferma(p3)
        esito['richieste_esterne'] = sorted(set(esterni))
        br.close()
    assert not esito['richieste_esterne'], ('la pagina chiede file a siti esterni', esito['richieste_esterne'])
    assert not esito['nascosti_visibili'], ('elementi [hidden] visibili', esito['nascosti_visibili'])
    assert esito['scorrimento'][0] <= esito['scorrimento'][1] and esito['telefono_scorrimento'][0] <= esito['telefono_scorrimento'][1], \
        ('la pagina scorre di lato', esito['scorrimento'], esito['telefono_scorrimento'])
    assert esito['ingresso_vista'][0] and abs(esito['ingresso_vista'][1] - esito['ingresso_vista'][2]) < 1, ('all\'ingresso la vista non arriva in fondo', esito['ingresso_vista'])
    assert all(esito['ingresso_telefono'].values()), ('all\'ingresso sul telefono la vista finisce nel punto sbagliato', esito['ingresso_telefono'])
    cima = {k: v for k, v in esito.items() if k.startswith('cima_') and v}
    assert not cima, ('su iPhone la cima dell\'app verrebbe sfocata', cima)
    assert esito['ingresso_al_sole'] > 0.95, ('all\'ingresso il satellite è spesso in ombra', esito['ingresso_al_sole'], esito['ingresso_scelte'])
    assert esito['evidenza_prima'], 'nell\'elenco i satelliti in evidenza non stanno prima dei punti di Lagrange'
    assert not esito['telefono_comandi_bassi'], ('comandi troppo piccoli sul telefono', esito['telefono_comandi_bassi'])
    for dove, spazio in (('installata', 20), ('in Safari', 34)):
        assert esito['fondo ' + dove] == [spazio, 'colore della barra fino al bordo'], ('sotto la barra dei pianeti, app ' + dove, esito['fondo ' + dove])
finally:
    ferma_server(srv)
fine(esito, problemi)
