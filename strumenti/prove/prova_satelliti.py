#!/usr/bin/env python3
"""Prove nel browser su satelliti e ricerca.   Uso: python3 strumenti/prove/prova_satelliti.py [cartella-del-sito] [cartella-schermate]

Il catalogo storico e gli elementi dei satelliti spenti si danno alla pagina già pronti (data/gcat.json del sito portato alla forma nuova, con
masse e misure note, e un data/spenti.json di tre satelliti), così la prova non dipende da che cosa ha trovato l'ultimo aggiornamento.

1. Ricerca: nomi, soprannomi italiani e inglesi, trattini, numeri romani, NORAD e COSPAR danno per primo l'oggetto giusto; Invio lo apre.
2. Satelliti spenti con elementi pubblici: posizione da SGP4, uguale a quella di python-sgp4, e pagina Passaggi.
3. Satelliti senza elementi: la pagina dice che la posizione è indicativa, non dà latitudine e longitudine e non calcola passaggi.
4. Masse e misure dal GCAT per satelliti e sonde; niente ali dove non ci sono; TESS una volta sola.
5. Passaggi: «a occhio nudo» solo fino alla magnitudine 6; per gli altri la pagina dice che sono troppo deboli.
6. Pagina iniziale: si citano solo i programmi con cui il confronto c'è davvero in VALIDAZIONE.md.
7. Collegamenti: un indirizzo apre anche un satellite spento o rientrato e una missione finita, nel tempo in cui c'erano (anche prima del 1970), e il tasto Link
   ridà lo stesso indirizzo; dalla scheda al Laboratorio passano gli elementi veri, o solo quota e inclinazione quando il resto non è pubblico.
Un numero che non è un numero (NaN) o un errore JavaScript fa fallire la prova."""
import datetime, json, math, pathlib, re, sys, time
from playwright.sync_api import sync_playwright
from sgp4.api import Satrec, WGS72
from comune import ARGOMENTI_CHROMIUM, TEMPO_MAX_MS, apri, avvia_server, contesto, ferma_server, fine, osserva

SITO = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else '.').resolve()
OUT = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else '/tmp/schermate')
OUT.mkdir(parents=True, exist_ok=True)

ADESSO = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


def cifra(riga):
    return riga + str(sum(int(c) if c.isdigit() else c == '-' for c in riga) % 10)


def tle(norad, cospar, inc, nodo, ecc, peri, anomalia, moto, epoca):
    giorno = (epoca - datetime.datetime(epoca.year, 1, 1)).total_seconds() / 86400 + 1
    return [cifra('1 %05dU %-8s %02d%012.8f  .00000100  00000+0  20000-4 0  999' % (norad, cospar[2:4] + cospar[5:], epoca.year % 100, giorno)),
            cifra('2 %05d %8.4f %8.4f %07d %8.4f %8.4f %11.8f%5d' % (norad, inc, nodo, round(ecc * 1e7), peri, anomalia, moto, 100))]


SPENTI = {27386: tle(27386, '2002-009A', 98.1230, 300.1, 0.0001, 90, 270, 14.38, ADESSO - datetime.timedelta(days=2)),
          25994: tle(25994, '1999-068A', 98.1000, 200.5, 0.0002, 80, 280, 14.62, ADESSO - datetime.timedelta(days=9)),
          37755: tle(37755, '2011-037B', 51.6, 20.0, 0.6, 180, 10, 2.9, ADESSO - datetime.timedelta(days=30))}


def catalogo_di_prova():
    """data/gcat.json nella forma nuova, con le masse e le misure (GCAT) di alcuni satelliti e sonde."""
    g = json.loads((SITO / 'data' / 'gcat.json').read_text(encoding='utf-8'))
    note = {33053: (4303, 28, 25, 150, 'b', 4303, 0, 'Fermi'), 27386: (8211, 105, 26, 260, 'b', 7891, 0, ''), 25994: (5190, 68, 35, 90, 'b', 4850, 0, 'EOS AM-1')}
    righe = []
    for r in g['rows']:
        r = (r + [0] * 18)[:18]
        if r[0] in note:
            m, lun, dia, ape, forma, vuoto, stime, altro = note[r[0]]
            r[10:18] = [m, lun, dia, ape, forma, vuoto, stime, altro]
        elif not r[14]:
            r[14] = 'b'
        r[17] = r[17] or ''
        righe.append(r)
    sonde = {'VGR1': [826, 722, 5, 37, 37, 'b', 0], 'JUNO': [3625, 1593, 35, 35, 200, 'b', 0], 'CASSINI': [5712, 2125, 68, 40, 40, 'b', 0]}
    return dict(g, v=2, gcat=True, rows=righe, sonde=sonde)


# che cosa si scrive nella ricerca, che cosa deve venire per primo (l'inizio del nome)
CERCA_IT = [('iss', 'ISS (ZARYA)'), ('stazione spaziale', 'ISS (ZARYA)'), ('hubble', 'HST'), ('telescopio hubble', 'HST'), ('tiangong', 'CSS (TIANHE)'), ('gps', 'NAVSTAR'), ('galileo', 'GSAT0'),
            ('luna', 'Luna'), ('moon', 'Luna'), ('marte', 'Marte'), ('sentinel 2', 'SENTINEL-2A'), ('SENTINEL-2A', 'SENTINEL-2A'), ('cosmo skymed 2', 'COSMO-SKYMED 2'), ('1998-067A', 'ISS (ZARYA)'),
            ('1998 067a', 'ISS (ZARYA)'), ('25544', 'ISS (ZARYA)'), ('27386', 'Envisat'), ('fermi', 'FGRST'), ('sputnik', 'Sputnik 1'), ('mir', 'Mir'), ('skylab', 'Skylab'), ('webb', 'James Webb'),
            ('titano', 'Cassini'), ('cerere', 'Dawn'), ('apophis', 'OSIRIS-APEX'), ('bennu', 'OSIRIS-APEX'), ('europa', 'Europa'), ('plutone', 'New Horizons'), ('voyager 2', 'Voyager 2'),
            ('artemis 1', 'Artemis I'), ('goes 16', 'GOES 16'), ('tess', 'TESS')]
CERCA_EN = [('space station', 'ISS (ZARYA)'), ('moon', 'Moon'), ('vesta', 'Dawn'), ('jupiter', 'Jupiter'), ('ganymede', 'Ganymede'), ('pluto', 'New Horizons')]


def primo(page, testo):
    page.fill('#q', '')
    page.fill('#q', testo)
    return page.evaluate("(()=>{const b=document.querySelector('#results button');return b?b.querySelector('.nm').textContent:document.getElementById('results').textContent;})()")


def scheda(page):
    return page.evaluate("(()=>{const d=document.getElementById('detail');d.querySelectorAll('details').forEach(x=>x.open=true);return d.hidden?'':d.innerText;})()")


def vai(page, nome):
    """Preme la linguetta con questo nome: prima la sezione, poi la pagina."""
    page.evaluate("n=>{const b=[...document.querySelectorAll('#detail [role=tab]')].find(x=>x.textContent.trim()===n);if(!b)throw new Error('manca la linguetta '+n);b.click();}", nome)
    page.wait_for_timeout(300)


def pagine(page, sezione):
    """I nomi delle pagine di una sezione; alla fine torna alla Panoramica."""
    vai(page, sezione)
    nomi = page.evaluate("[...document.querySelectorAll('#detail [role=tab]')].map(b=>b.textContent.trim())")
    vai(page, 'Panoramica')
    return nomi


porta, server = avvia_server(SITO, 8786)
URL = 'http://localhost:%d/' % porta
problemi, esito = [], {}
T0 = time.time()


def passo(nome):
    print('%5.1f s  %s' % (time.time() - T0, nome), flush=True)


try:
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=ARGOMENTI_CHROMIUM)
        ctx = contesto(br, URL, None, viewport={'width': 1440, 'height': 900}, locale='it-IT', timezone_id='Europe/Rome', service_workers='block')
        gcat = json.dumps(catalogo_di_prova())
        spenti = json.dumps({'v': 1, 'updated': ADESSO.strftime('%Y-%m-%dT%H:%M:%SZ'), 'source': 'prova', 'count': 3, 'senza_elementi': 0, 'tle': [r for v in SPENTI.values() for r in v]})
        ctx.route('**/data/gcat.json', lambda r: r.fulfill(body=gcat, content_type='application/json'))
        ctx.route('**/data/spenti.json', lambda r: r.fulfill(body=spenti, content_type='application/json'))
        # i fotogrammi non servono: con quattro al secondo la pagina risponde subito anche su una macchina lenta
        ctx.add_init_script("window.requestAnimationFrame=f=>setTimeout(()=>f(performance.now()),250);window.cancelAnimationFrame=clearTimeout;")
        page = osserva(ctx.new_page(), URL, problemi)
        apri(page, URL)
        page.wait_for_function('atlante.sats.some(s=>s.off)', timeout=TEMPO_MAX_MS)

        # ---- 1. ricerca
        passo('ricerca')
        sbagliate = [(q, a, t) for q, a in CERCA_IT for t in [primo(page, q)] if not t.startswith(a)]
        assert not sbagliate, ('ricerca, il primo risultato è un altro', sbagliate)
        for q, titolo in [('iss', 'ISS (ZARYA)'), ('hubble', 'HST'), ('1998-067A', 'ISS (ZARYA)')]:
            primo(page, q)
            page.press('#q', 'Enter')
            page.wait_for_function("t=>{const h=document.querySelector('#detail h2');return h&&h.textContent.includes(t);}", arg=titolo)
        assert 'NORAD' in primo(page, 'xyzzy'), 'una ricerca senza risultati deve dire che cosa si può scrivere'
        page.fill('#q', '')
        esito['ricerca'] = '%d parole giuste' % len(CERCA_IT)

        # ---- 2. spenti con elementi
        passo('satelliti spenti con elementi')
        page.evaluate('atlante.setTime(%d)' % (ADESSO.replace(tzinfo=datetime.timezone.utc).timestamp() * 1000))
        for n, righe in SPENTI.items():
            page.evaluate('n=>atlante.select(n)', n)
            page.wait_for_timeout(700)
            assert 'Passaggi' in pagine(page, 'Traiettoria'), n
            assert page.evaluate("document.getElementById('indTxt').hidden"), ('non è indicativa', n)
            x = page.evaluate("n=>{const s=atlante.sats.find(q=>q.norad===n), jd=2440587.5+atlante.state().simMs/864e5, p=atlante.satPv(s,jd).position; return [jd,p.x,p.y,p.z,s.off,!!s.hist];}", n)
            sat = Satrec.twoline2rv(righe[0], righe[1], WGS72)
            err, r, _ = sat.sgp4(2400000.5, x[0] - 2400000.5)
            scarto = math.dist(r, x[1:4])
            assert err == 0 and scarto < 0.01 and x[4] and not x[5], (n, scarto, x)
        esito['spenti'] = 'tre satelliti spenti con la posizione di python-sgp4 entro 10 m'

        # ---- 3. senza elementi
        passo('satelliti senza elementi')
        senza = page.evaluate('''()=>{const t=atlante.state().simMs, a=atlante.sats.filter(s=>s.hist&&s.lMs<=t&&(s.dMs==null||s.dMs>t)); return {n:a.length, geo:a.find(s=>s.regime===2&&s.norad>0).norad, leo:a.find(s=>s.regime===0&&s.norad>0).norad};}''')
        assert senza['n'] > 1000, senza
        for n in (senza['geo'], senza['leo']):
            page.evaluate('n=>atlante.select(n)', n)
            page.wait_for_timeout(700)
            t = scheda(page)
            assert 'indicativa' in t and 'Passaggi' not in pagine(page, 'Traiettoria'), (n, t[:300])
            assert page.inner_text('#sLat').strip() == '—' and page.inner_text('#sLon').strip() == '—', (n, page.inner_text('#sLat'))
            assert page.inner_text('#sAlt').strip() not in ('', '—'), n
        page.screenshot(path=str(OUT / 'satellite-senza-elementi.png'))
        # il conto dei satelliti dice quanti sono
        esito['senza elementi'] = senza['n']

        # ---- 4. masse, misure, doppioni
        passo('masse e misure')
        assert page.evaluate('atlante.sats.filter(s=>s.norad===43435).length') == 0, 'TESS è anche fra i satelliti'
        for n, m in ((33053, 4303), (27386, 7891), (25994, 4850)):
            page.evaluate('n=>atlante.select(n)', n)
            page.wait_for_timeout(500)
            q = page.evaluate("(()=>{const v=atlante.scModel(atlante.sup.sel);return {m:v.m,ap:v.ap,src:v.src};})()")
            assert abs(q['m'] - m) < 0.5 and q['ap'] > 0 and 'GCAT' in q['src'], (n, q)
        for sigla, m, ali in (('VGR1', 826, False), ('JUNO', 3625, True), ('CASSINI', 5712, False)):
            page.evaluate("s=>{const p=atlante.probes.find(q=>q.id===s);if(s==='CASSINI')atlante.setTime(Date.UTC(2010,5,1));atlante.probe(s);}", sigla)
            page.wait_for_timeout(700)
            q = page.evaluate("(()=>{const v=atlante.scModel(atlante.sup.sel);return {m:v.m,ap:v.ap,src:v.src};})()")
            assert abs(q['m'] - m) < 0.5 and (q['ap'] > 0) == ali, (sigla, q)
            for sezione in ('Veicolo', 'Ingegneria'):
                vai(page, sezione)
                for pagina in [x for x in page.evaluate("[...document.querySelectorAll('#detail .tabs.sub [role=tab]')].map(b=>b.textContent.trim())")]:
                    vai(page, pagina)
                    t = scheda(page)
                    assert 'NaN' not in t and 'undefined' not in t and 'Infinity' not in t, (sigla, sezione, pagina, t[:400])
        page.evaluate('atlante.setTime(%d)' % (ADESSO.replace(tzinfo=datetime.timezone.utc).timestamp() * 1000))
        esito['masse'] = 'dal GCAT per tre satelliti e tre sonde'

        # ---- 5. passaggi
        passo('passaggi')
        page.evaluate("localStorage.setItem('atlante-osservatore',JSON.stringify({lat:41.9,lon:12.5,h:50,minEl:10,days:10,vis:false,place:'Roma, IT'}))")
        page.reload()
        page.wait_for_function('window.atlante&&atlante.state().N>0&&atlante.sats.some(s=>s.off)', timeout=TEMPO_MAX_MS)
        page.evaluate('atlante.setTime(%d)' % (ADESSO.replace(tzinfo=datetime.timezone.utc).timestamp() * 1000))
        deboli = visti = 0
        for n in (25544, 40697, 27386, page.evaluate("atlante.sats.find(s=>/^(FLOCK|LEMUR)/.test(s.name)&&!s.hist&&s.inc>90).norad")):
            page.evaluate('n=>atlante.select(n)', n)
            page.wait_for_timeout(400)
            vai(page, 'Traiettoria')
            vai(page, 'Passaggi')
            page.wait_for_function("document.querySelectorAll('#oList .pass').length>0", timeout=TEMPO_MAX_MS)
            for riga, visibile in page.evaluate("[...document.querySelectorAll('#oList .pass')].map(e=>[e.innerText,e.classList.contains('nudo')])"):
                mag = [float(x.replace('−', '-').replace(',', '.')) for x in re.findall(r'magnitudine stimata (−?\d+(?:,\d+)?)', riga)]
                if visibile:
                    visti += 1
                    assert mag and mag[0] <= 6.0, ('a occhio nudo?', n, riga)
                elif 'Troppo debole' in riga:
                    deboli += 1
                    assert mag[0] > 5.94, (n, riga)
        assert deboli, 'nessun passaggio troppo debole: la prova non prova niente'
        page.screenshot(path=str(OUT / 'passaggi.png'))
        esito['passaggi'] = '%d a occhio nudo, %d troppo deboli' % (visti, deboli)

        # ---- 6. pagina iniziale
        passo('pagina iniziale')
        validazione = (SITO / 'VALIDAZIONE.md').read_text(encoding='utf-8')
        frase = page.evaluate("document.getElementById('hvVer').textContent")
        for nome in ('GMAT', 'Orekit', 'Basilisk', 'JPL Horizons'):
            assert nome not in frase or nome in validazione, ('la pagina iniziale cita un confronto che non c\'è', nome, frase)

        # ---- 7. collegamenti
        passo('collegamenti')
        ora = round(ADESSO.replace(tzinfo=datetime.timezone.utc).timestamp())
        aperto = "window.atlante&&atlante.sats.length>20000&&!document.getElementById('detail').hidden"

        def collegamento(h):
            page.goto('about:blank')
            page.goto(URL + h)
            page.wait_for_function(aperto, timeout=TEMPO_MAX_MS)
            page.wait_for_timeout(500)
            return page.evaluate("[document.querySelector('#detail h2').textContent,Math.round(atlante.state().simMs/1000)]")
        lancio_mir = page.evaluate('atlante.sats.find(s=>s.norad===16609).lMs/1000')
        for h, nome, quando in (('#sat-27386-t%d-stato' % (ora + 3600), 'Envisat', ora + 3600), ('#sat-16609-t804430738-stato', 'Mir', 804430738), ('#sat-16609', 'Mir', lancio_mir + 86400),
                                ('#sat-2-tm385700000-stato', 'Sputnik 1', -385700000), ('#sat-2-t-385700000-stato', 'Sputnik 1', -385700000),
                                ('#sonda-CASSINI', 'Cassini', datetime.datetime(2017, 9, 14, 10, 32, tzinfo=datetime.timezone.utc).timestamp())):
            chi, t = collegamento(h)
            assert chi.startswith(nome) and abs(t - quando) < 90, (h, chi, t, quando)
        collegamento('#sat-2-tm385700000-stato')
        page.click('#btnLink')
        assert page.evaluate('location.hash') == '#sat-2-tm385700000-stato', page.evaluate('location.hash')

        def laboratorio(apre):
            page.goto(URL + apre.split('/')[-1])
            page.wait_for_function("document.querySelector('#sat input').value!==''||/pubblici/.test(document.querySelector('.satnote').textContent)", timeout=TEMPO_MAX_MS)
            page.wait_for_timeout(300)
            return page.evaluate("""()=>{const n=id=>parseFloat(document.getElementById(id).value.replace(',','.'));
              return [document.querySelector('#sat input').value,document.querySelector('.satnote').textContent,n('a'),n('inc'),/NaN|undefined/.test(document.body.innerText)];}""")
        collegamento('#sat-27386')
        chi, nota, a, inc, rotto = laboratorio(page.get_attribute('#btnLab', 'href'))
        assert chi == 'Envisat' and 'Elementi medi' in nota and abs(inc - 98.123) < 1e-3 and 7130 < a < 7150 and not rotto, (chi, nota, a, inc, rotto)
        collegamento('#sat-%d' % senza['leo'])
        quota = page.evaluate('n=>{const g=atlante.sats.find(s=>s.norad===n).gcat;return [6378.137+(g.hp+g.ha)/2,g.inc];}', senza['leo'])
        chi, nota, a, inc, rotto = laboratorio(page.get_attribute('#btnLab', 'href'))
        assert 'del catalogo' in nota and abs(a - quota[0]) < 1 and abs(inc - quota[1]) < 0.01 and not rotto, (chi, nota, a, inc, quota, rotto)
        chi, nota, a, inc, rotto = laboratorio('orbite.html?sat=99999')
        assert chi == '' and 'non ci sono elementi pubblici' in nota and not rotto, (chi, nota)
        # da una sonda: l'orbita attorno al suo corpo in Orbite, un avviso nelle pagine che fanno i conti solo per la Terra
        for sigla, nome, corpo in (('JUNO', 'Juno', 'jupiter'), ('MRO', 'Mars Reconnaissance Orbiter', 'mars'), ('PSP', 'Parker Solar Probe', 'sun'), ('BEPI', 'BepiColombo', None)):
            collegamento('#sonda-' + sigla)
            v = page.evaluate("[document.getElementById('btnLab').getAttribute('href'),document.getElementById('btnLab').href.match(/c=(\\w+)/)[1],atlante.state().simMs]")
            page.goto(URL + v[0])
            page.wait_for_function("document.querySelectorAll('#oo1 .row').length>3&&document.querySelector('#sat input').value!==''", timeout=TEMPO_MAX_MS)
            q = page.evaluate("""()=>{const n=id=>parseFloat(document.getElementById(id).value.replace(',','.')), p=new URLSearchParams(location.search).get('orb').split(',').map(Number);
              return [document.querySelector('#sat input').value,document.getElementById('body').value,Math.abs(n('a')/p[0]-1)<1e-6&&Math.abs(n('e')-p[1])<1e-6&&Math.abs(n('inc')-p[2])<1e-3,Date.parse(document.getElementById('gep').value.replace(' ','T')+'Z'),/NaN|undefined/.test(document.body.innerText)];}""")
            assert q[0] == nome and q[1] == v[1] == (corpo or v[1]) and q[2] and abs(q[3] - v[2]) < 6e4 and not q[4], (sigla, v, q)
            if sigla == 'JUNO':
                for pagina in ('assetto', 'comunicazioni', 'sistemi', 'osservazioni'):
                    page.goto(URL + v[0].replace('orbite', pagina))
                    page.wait_for_timeout(700)
                    n = page.evaluate("[document.querySelector('.satnote').textContent,document.querySelectorAll('main .row').length,/NaN|undefined/.test(document.body.innerText)]")
                    assert 'non è attorno alla Terra' in n[0] and n[1] > 3 and not n[2], (pagina, n)
        # e ritorno: l'orbita trovata in Orbite da un periodo e un'eccentricità, attorno a Marte
        page.goto(URL + 'orbite.html#body=mars&T=300&e=0.4&inc=60')
        page.wait_for_function("document.querySelectorAll('#oo1 .row').length>3", timeout=TEMPO_MAX_MS)
        page.click('#osky')
        page.wait_for_function(aperto, timeout=TEMPO_MAX_MS)
        a = (42828.374857 * (300 * 60 / (2 * math.pi)) ** 2) ** (1 / 3)
        m = page.evaluate("(()=>{const p=atlante.sup.sel.p;return [p.c,p.a,p.e,p.i*180/Math.PI];})()")
        assert m[0] == 'mars' and abs(m[1] - a) < 1 and abs(m[2] - 0.4) < 1e-6 and abs(m[3] - 60) < 1e-6, (m, a)
        esito['collegamenti'] = 'sei indirizzi, sette passaggi al Laboratorio e uno al Cielo'

        # ---- in inglese
        passo('in inglese')
        ctx2 = contesto(br, URL, None, viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, locale='en-US', service_workers='block')
        ctx2.route('**/data/gcat.json', lambda r: r.fulfill(body=gcat, content_type='application/json'))
        ctx2.route('**/data/spenti.json', lambda r: r.fulfill(body=spenti, content_type='application/json'))
        ctx2.add_init_script("window.requestAnimationFrame=f=>setTimeout(()=>f(performance.now()),250);window.cancelAnimationFrame=clearTimeout;")
        p2 = osserva(ctx2.new_page(), URL, problemi)
        apri(p2, URL, 'en')
        p2.wait_for_function('atlante.sats.some(s=>s.off)', timeout=TEMPO_MAX_MS)
        sbagliate = [(q, a, t) for q, a in CERCA_EN for t in [primo(p2, q)] if not t.startswith(a)]
        assert not sbagliate, ('search, the first result is another one', sbagliate)
        # «ceres» è anche il nome di tre satelliti francesi in orbita: vengono prima loro, ma la sonda che ha visitato Cerere resta fra i primi
        primo(p2, 'ceres')
        nomi = p2.evaluate("[...document.querySelectorAll('#results .nm')].slice(0,6).map(b=>b.textContent)")
        assert 'Dawn' in nomi, ('ceres', nomi)
        p2.fill('#q', '')
        p2.evaluate('n=>atlante.select(n)', senza['geo'])
        p2.wait_for_timeout(700)
        assert 'ndicative position' in scheda(p2), scheda(p2)[:300]
        p2.screenshot(path=str(OUT / 'satellite-senza-elementi-en.png'))
        br.close()
finally:
    ferma_server(server)
fine(esito, problemi)
