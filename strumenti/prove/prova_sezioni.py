#!/usr/bin/env python3
"""Prove nel browser sulla disposizione delle pagine e sulle missioni salvate.   Uso: python3 strumenti/prove/prova_sezioni.py [cartella-del-sito] [cartella-schermate] [parte]
parte: «cielo», «missioni» o «strumenti» per farne una sola.

1. Scheda di un satellite sul telefono: in Traiettoria si apre per primi sui Passaggi e il primo passaggio si vede senza scorrere; fuori dalla prima
   sezione l'intestazione è una riga; le pagine di Ingegneria stanno su una riga che scorre e quella aperta è sempre in vista.
2. Passaggi: il luogo ha un nome, si cambia dalla ricerca, le coordinate stanno in un riquadro che si apre.
3. Missioni: il link porta orbita, epoca, scopo, requisiti e veicolo (anche con un trattino nel nome e un angolo negativo); il file ridà le stesse
   missioni, non raddoppia quelle che ci sono già e salta quelle non valide; su iPhone il file passa dal foglio di condivisione.
4. Che cosa vuoi calcolare?: ogni collegamento porta a una scheda che c'è, con i suoi risultati; la ricerca mette per primo lo strumento giusto.
5. Un collegamento vecchio a una scheda che non c'è più non apre una pagina vuota.
Un errore JavaScript fa fallire la prova."""
import json, pathlib, re, sys
from playwright.sync_api import sync_playwright
from comune import ARGOMENTI_CHROMIUM, TEMPO_MAX_MS, apri, avvia_server, contesto, ferma_server, fine, osserva

SITO = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else '.').resolve()
OUT = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else '/tmp/schermate')
PARTE = sys.argv[3] if len(sys.argv) > 3 else ''
OUT.mkdir(parents=True, exist_ok=True)
R, KO, problemi = [], [], []
TEL = dict(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, device_scale_factor=1, locale='it-IT', timezone_id='Europe/Rome', service_workers='block')
PC = dict(viewport={'width': 1440, 'height': 900}, locale='it-IT', timezone_id='Europe/Rome', service_workers='block', accept_downloads=True)
IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 Mobile/15E148 Safari/604.1'
# i fotogrammi del 3D sono lenti senza scheda grafica e qui non servono: quattro al secondo
LENTO = "window.requestAnimationFrame=cb=>setTimeout(()=>cb(performance.now()),250);window.cancelAnimationFrame=clearTimeout;"


def vedi(nome, ok, dettaglio=''):
    R.append((nome, ok))
    print(('  ok  ' if ok else ' NO   ') + nome + (': ' + str(dettaglio) if dettaglio != '' else ''), flush=True)
    if not ok:
        KO.append(nome)


def cielo(browser, base):
    ctx = contesto(browser, base, **TEL)
    ctx.add_init_script(LENTO)
    page = osserva(ctx.new_page(), base, problemi)
    page.goto(base + '#sat-25544', wait_until='load', timeout=TEMPO_MAX_MS)
    page.wait_for_function('window.atlante&&atlante.state().N>0&&!document.getElementById("detail").hidden', timeout=TEMPO_MAX_MS)
    page.click('#detail .gt[data-g=tra]')
    page.wait_for_function("document.querySelectorAll('#oList .pass').length>0", timeout=TEMPO_MAX_MS)
    d = page.evaluate("""()=>{const q=s=>document.querySelector(s).getBoundingClientRect(), D=q('#detail');
      return {scelta:document.querySelector('#detail .tabs.sub [aria-selected=true]').dataset.t, testa:q('#detail .dhead').height, passo:(r=>r.height>30&&r.top+30<D.bottom)(q('#oList .pass')), luogo:document.getElementById('oCity').value,
        chiuso:!document.getElementById('oAltri').open, link:q('#btnLink').height, x:q('#btnClose').height}}""")
    vedi('Traiettoria si apre sui Passaggi', d['scelta'] == 'passaggi', d['scelta'])
    vedi('intestazione di una riga', d['testa'] <= 48 and d['link'] >= 44 and d['x'] >= 44, d['testa'])
    vedi('il primo passaggio si vede senza scorrere', d['passo'])
    vedi('il luogo di partenza ha un nome', d['luogo'] == 'Roma, IT' and d['chiuso'], d['luogo'])
    page.screenshot(path=str(OUT / 'sezioni-passaggi.png'))
    prima = page.inner_text('#oList')
    page.fill('#oCity', 'milano')
    page.wait_for_selector('#oCityL button', timeout=TEMPO_MAX_MS)
    page.click('#oCityL button')
    page.wait_for_function("t=>document.getElementById('oList').innerText!==t", arg=prima, timeout=TEMPO_MAX_MS)
    o = page.evaluate("JSON.parse(localStorage.getItem('atlante-osservatore'))")
    vedi('il luogo si cambia dalla ricerca', o['place'].startswith('Milan') and abs(o['lat'] - 45.46) < 0.1, o['place'])
    page.click('#oAltri summary')
    vedi('le coordinate stanno nel riquadro', page.is_visible('#oLat') and abs(float(page.input_value('#oLat')) - o['lat']) < 1e-6)
    page.click('#detail .gt[data-g=ing]')
    for s in ('com', 'prop'):
        page.evaluate("s=>document.querySelector('#detail .tabs.sub [data-s='+s+']').click()", s)
        page.wait_for_timeout(300)
        v = page.evaluate("""s=>{const r=document.querySelector('#detail .tabs.sub'), b=r.querySelector('[data-s='+s+']'), R=r.getBoundingClientRect(), B=b.getBoundingClientRect();
          return {alta:R.height, dentro:B.left>=R.left-1&&B.right<=R.right+1, scelta:b.getAttribute('aria-selected'), di_lato:document.documentElement.scrollWidth<=innerWidth}}""", s)
        vedi('Ingegneria su una riga, «%s» in vista' % s, 40 <= v['alta'] <= 52 and v['dentro'] and v['scelta'] == 'true' and v['di_lato'], v)
    ctx.close()


STATO = """()=>{const d=JSON.parse(localStorage.getItem('atlante-missioni')||'{"list":[],"sc":{}}'), g=x=>+(((x*180/Math.PI)%360+360)%360).toFixed(5);
  return d.list.map(m=>[m.name,m.c,+m.a.toFixed(4),+m.e.toFixed(9),g(m.i),g(m.Om),g(m.w),+(((m.nu0%360)+360)%360).toFixed(5),+m.t0.toFixed(7),m.mis,m.mode,m.cls,m.acc,m.slewA,m.slewT,m.life,m.marg||0,m.ispA||0,d.sc[m.id]||null])}"""


def uguali(a, b):
    """Le stesse missioni: i numeri del veicolo passano dal link e dal file con sette cifre."""
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return abs(a - b) <= 1e-6 * max(1, abs(a))
    if isinstance(a, list):
        return isinstance(b, list) and len(a) == len(b) and all(uguali(x, y) for x, y in zip(a, b))
    if isinstance(a, dict):
        return isinstance(b, dict) and a.keys() == b.keys() and all(uguali(a[k], b[k]) for k in a)
    return a == b


def missioni(browser, base):
    ctx = contesto(browser, base, **PC)
    ctx.add_init_script(LENTO)
    page = osserva(ctx.new_page(), base, problemi)
    apri(page, base)

    def scrivi(sel, val):
        page.fill(sel, val)
        page.dispatch_event(sel, 'change')
        page.wait_for_timeout(60)
    page.evaluate("location.hash='#missioni'")
    page.wait_for_selector('#btnNewDes', state='visible')
    vedi('senza missioni non c\'è niente da salvare', not page.is_visible('#btnDesSave') and page.is_visible('#btnDesOpen'))
    page.click('#btnNewDes')
    page.wait_for_selector('#mName')
    scrivi('#mName', 'Prova-uno è qui')
    page.select_option('#mMis', 'com')
    page.select_option('#mMode', 'inerziale')
    page.select_option('#mCls', 'med')
    scrivi('#mHa', '1234.5')
    scrivi('#mW', '-33.5')
    scrivi('#mAcc', '0.02')
    scrivi('#mSA', '45')
    scrivi('#mST', '90')
    scrivi('#mLife', '12')
    page.click('#detail .gt[data-g=vei]')
    page.wait_for_selector('#detail input[data-k=m]')
    scrivi('#detail input[data-k=m]', '1777')
    scrivi('#detail input[data-k=pl]', '7.25')
    page.click('#vIm')
    page.wait_for_selector('#v_J3')
    scrivi('#v_J3', '12.5')
    page.click('#detail .gt[data-g=pro]')
    page.wait_for_selector('#mSave')
    s0 = page.evaluate(STATO)
    page.click('#btnLink')
    page.wait_for_timeout(200)
    link = page.evaluate('location.href')
    with page.expect_download() as dl:
        page.click('#mSave')
    f = OUT / dl.value.suggested_filename
    dl.value.save_as(f)
    doc = json.loads(f.read_text(encoding='utf-8'))
    m = doc['missioni'][0]
    vedi('file leggibile, con unità nei nomi', f.name == 'missione-prova-uno-e-qui.json' and m['orbita']['argomento_pericentro_gradi'] == 326.5 and m['veicolo']['massa_kg'] == 1777 and len(m['veicolo']['inerzia_xx_yy_zz_xy_xz_yz_kg_m2']) == 6, f.name)
    # dopo una modifica l'indirizzo non dice più com'era la missione
    scrivi('#mLife', '13')
    vedi('dopo una modifica l\'indirizzo non è più quello del link', page.evaluate("location.hash").startswith('#sonda-D'), page.evaluate("location.hash"))
    scrivi('#mLife', '12')
    # lo stesso file non raddoppia
    page.evaluate("location.hash='#missioni'")
    page.set_input_files('#desFile', str(f))
    page.wait_for_function("document.getElementById('desMsg').textContent!==''")
    vedi('le missioni che ci sono già non si raddoppiano', page.evaluate(STATO) == s0, page.inner_text('#desMsg'))
    # un altro dispositivo: prima con il link, poi con il file
    for modo in ('link', 'file'):
        c2 = contesto(browser, base, **PC)
        c2.add_init_script(LENTO)
        p2 = osserva(c2.new_page(), base, problemi)
        if modo == 'link':
            p2.goto(link, wait_until='load', timeout=TEMPO_MAX_MS)
            p2.wait_for_function("window.atlante&&atlante.state().N>0&&!!document.querySelector('#mName')", timeout=TEMPO_MAX_MS)
        else:
            p2.goto(base + '#missioni', wait_until='load', timeout=TEMPO_MAX_MS)
            p2.wait_for_function("window.atlante&&atlante.state().N>0", timeout=TEMPO_MAX_MS)
            due = OUT / 'due.json'
            due.write_text(json.dumps(dict(doc, missioni=[m, dict(m, nome='Seconda', veicolo=None), {'nome': 'rotta', 'corpo': 'earth', 'orbita': {}}, None])), encoding='utf-8')
            p2.set_input_files('#desFile', str(due))
            p2.wait_for_function("document.getElementById('desMsg').textContent!==''")
            t = p2.inner_text('#desMsg')
            vedi('il file dice quante missioni ha aperto e quante ne ha saltate', 'Aperte 2 missioni' in t and '2 non sono valide' in t, t)
            due.write_text('{"a": 1}', encoding='utf-8')
            p2.set_input_files('#desFile', str(due))
            p2.wait_for_function("document.getElementById('desMsg').textContent.includes('non è un file di missioni')")
        s1 = p2.evaluate(STATO)
        vedi('dal %s torna la stessa missione' % modo, bool(s1) and uguali(s1[0], s0[0]) and len(s1) == (1 if modo == 'link' else 2), '' if s1 and uguali(s1[0], s0[0]) else (s0, s1))
        if modo == 'link':
            p2.reload(wait_until='load')
            p2.wait_for_function("window.atlante&&atlante.state().N>0&&!!document.querySelector('#mName')", timeout=TEMPO_MAX_MS)
            vedi('ricaricando la pagina resta una sola', len(p2.evaluate(STATO)) == 1)
        c2.close()
    # link fatti prima di oggi, senza il veicolo
    c3 = contesto(browser, base, **dict(TEL, user_agent=IPHONE))
    c3.add_init_script(LENTO + "navigator.canShare=d=>!!(d&&d.files&&d.files.length);navigator.share=d=>{window.__cond=d.files[0];return Promise.resolve();};")
    p3 = osserva(c3.new_page(), base, problemi)
    p3.goto(base + '#des-earth_7078.1_0.00100_98.19_10.00_-20.00_5.0_Vecchia-missione-t1797992712-missione', wait_until='load', timeout=TEMPO_MAX_MS)
    p3.wait_for_function("window.atlante&&atlante.state().N>0&&!!document.querySelector('#mName')", timeout=TEMPO_MAX_MS)
    s3 = p3.evaluate(STATO)
    vedi('i link vecchi si aprono ancora', len(s3) == 1 and s3[0][0] == 'Vecchia-missione' and abs(s3[0][6] - 340) < 1e-6, s3[0][:7])
    p3.evaluate("document.getElementById('mSave').click()")
    c = p3.evaluate("window.__cond?window.__cond.text().then(t=>[window.__cond.name,JSON.parse(t).missioni.length]):null")
    vedi('su iPhone il file passa dal foglio di condivisione', c == ['missione-vecchia-missione.json', 1], c)
    c3.close()
    ctx.close()


def strumenti(browser, base):
    # una pagina nuova deve entrare anche nell'elenco, nella copia per l'uso senza rete e nella sitemap
    pagine = sorted(p.stem for p in (SITO / 'sorgente' / 'laboratorio').glob('[a-z]*.html'))
    dove = {'sw.js': lambda p: "'%s.html'" % p, 'sitemap.xml': lambda p: '/%s.html</loc>' % p, 'laboratorio.html': lambda p: 'href="%s.html' % p,
            'index.html': lambda p: ('href="%s.html' if p in ('laboratorio', 'stasera', 'domande') else "['%s',") % p}
    testo = {f: (SITO / f).read_text(encoding='utf-8') for f in dove}
    manca = [(f, p) for f in dove for p in pagine if dove[f](p) not in testo[f] and not (p == 'laboratorio' and f == 'laboratorio.html')]
    vedi('%d pagine del Laboratorio in tutti gli elenchi' % len(pagine), len(pagine) > 6 and not manca, manca)
    ctx = contesto(browser, base, **PC)
    ctx.add_init_script(LENTO)
    page = osserva(ctx.new_page(), base, problemi)
    note = []
    page.on('console', lambda m: note.append(m.text) if 'selfTest' in m.text else None)
    page.goto(base + 'laboratorio.html?test', wait_until='load')
    page.wait_for_timeout(200)
    vedi('ricerca degli strumenti', any('ALL OK' in t for t in note), note)
    link = page.evaluate("[...document.querySelectorAll('.mat li a')].map(a=>[a.querySelector('b').textContent,a.href])")
    lab = [x for x in link if '.html#' in x[1]]
    male, ultimo = [], ''
    for nome, href in lab:
        page.goto('about:blank')
        page.goto(href, wait_until='load')
        h = dict(x.split('=') for x in href.split('#')[1].split('&'))
        try:
            page.wait_for_function("""()=>[...document.querySelectorAll('main .row .v, main .row .n')].some(e=>e.getClientRects().length&&/\\d/.test(e.textContent))""", timeout=15000)
        except Exception:
            male.append(nome + ': nessun risultato')
            continue
        s = page.evaluate("""h=>{const q=document.querySelector('[role=tab][aria-selected=true]'), v=i=>{const e=document.getElementById(i);return e&&e.value};
          return {m:q&&q.dataset.m, mv:v('mv'), cm:v('cm'), nan:/\\bNaN\\b/.test(document.querySelector('main').innerText)}}""", h)
        if s['m'] != h.get('m') or ('mv' in h and s['mv'] != h['mv']) or ('cm' in h and s['cm'] != h['cm']) or s['nan']:
            male.append('%s: %s' % (nome, s))
        if 'vai' in h:
            page.wait_for_timeout(700)
            for _ in range(20):        # una macchina lenta compone la pagina più tardi: il riquadro torna in cima da solo
                y = page.evaluate("i=>document.getElementById(i).getBoundingClientRect().top", h['vai'])
                if -5 <= y <= 300:
                    break
                page.wait_for_timeout(250)
            if not -5 <= y <= 300:
                male.append('%s: il riquadro è a %d px' % (nome, y))
    vedi('%d collegamenti del Laboratorio' % len(lab), len(lab) > 45 and not male, male[:6])
    # i collegamenti vecchi non aprono una pagina vuota
    page.goto('about:blank')
    page.goto(base + 'orbite.html#m=tra', wait_until='load')
    page.wait_for_timeout(300)
    vedi('una scheda che non c\'è più non lascia la pagina vuota', page.evaluate("document.querySelectorAll('[role=tab][aria-selected=true]').length===1&&document.querySelector('main').offsetHeight>900"))
    # quelli del Cielo: nella stessa pagina, cambiando solo l'indirizzo
    cielo_ = [x for x in link if '.html' not in x[1]]
    apri(page, base)
    male = []
    for nome, href in cielo_:
        h = href.split('#')[1]
        page.evaluate("h=>{location.hash='#cielo';location.hash=h}", h)
        page.wait_for_timeout(250)
        s = page.evaluate("""()=>{const t=document.querySelector('#detail .tabs.sub [aria-selected=true]'), g=document.querySelector('#detail .gt[aria-selected=true]');
          return {t:t&&(t.dataset.t||'ing_'+t.dataset.s), g:g&&g.dataset.g, mis:document.getElementById('btnMis').getAttribute('aria-pressed')}}""")
        if (h == 'missioni' and s['mis'] != 'true') or (h != 'missioni' and s['t'] != h.split('-')[-1]):
            male.append('%s: %s' % (nome, s))
    vedi('%d collegamenti del Cielo' % len(cielo_), len(cielo_) > 12 and not male, male[:6])
    # il satellite scelto nel Cielo passa agli strumenti
    page.goto(base + 'laboratorio.html?sat=20580', wait_until='load')
    s = page.evaluate("[...document.querySelectorAll('.mat li a')].map(a=>a.getAttribute('href'))")
    vedi('il satellite scelto passa agli strumenti', all('sat=20580' in x or 'sat-20580' in x or 'JUNO' in x or 'missioni' in x for x in s), next((x for x in s if '20580' not in x and 'JUNO' not in x and 'missioni' not in x), ''))
    ctx.close()


def main():
    porta, proc = avvia_server(SITO, 8791)
    base = 'http://127.0.0.1:%d/' % porta
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(args=ARGOMENTI_CHROMIUM)
            for nome, f in (('cielo', cielo), ('missioni', missioni), ('strumenti', strumenti)):
                if PARTE in ('', nome):
                    print('== ' + nome, flush=True)
                    f(b, base)
            b.close()
    finally:
        ferma_server(proc)
    fine({'controlli': len(R), 'non passati': KO}, problemi)
    sys.exit(1 if KO else 0)


if __name__ == '__main__':
    main()
