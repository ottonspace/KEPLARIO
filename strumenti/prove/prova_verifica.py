#!/usr/bin/env python3
"""Prove di «Controlla il tuo risultato» e dei passaggi con i numeri (sorgente/laboratorio/verifica.js) in un browser vero.
Uso: python3 strumenti/prove/prova_verifica.py [cartella del sito] [cartella delle immagini]

1. la prova interna delle pagine (?test): ogni riga dei risultati che ha i passaggi deve dare, rifatta con i passaggi, lo stesso numero scritto dalla pagina;
   e una formula guastata apposta deve farla fallire;
2. il giudizio: i numeri giusti e quelli sbagliati si calcolano qui da capo, con le formule dei libri; la pagina deve dire se tornano e, se no, nominare
   proprio l'errore che è stato fatto. Un numero a caso non deve ricevere una spiegazione inventata;
3. uso: tasto che porta al riquadro, unità scritte insieme al numero, dati cambiati, indirizzo da condividere, campi vuoti;
4. telefono, inglese, mai NaN con dati a caso.
Serve Playwright con Chromium."""
import math, pathlib, random, re, sys

from playwright.sync_api import sync_playwright

from comune import ARGOMENTI_CHROMIUM, TEMPO_MAX_MS, avvia_server, contesto, ferma_server, fine, osserva

SITO = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else '.').resolve()
FOTO = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else '/tmp/schermate')
FOTO.mkdir(parents=True, exist_ok=True)
problemi = []
R = {'controlli': 0, 'non passati': [], 'problemi nella pagina': problemi}
PAGINE = sorted(p.stem for p in (SITO / 'sorgente' / 'laboratorio').glob('*.html') if not p.stem.startswith('_') and 'K.verifica(' in p.read_text(encoding='utf-8'))
MU, RT, G0 = 398600.4418, 6378.137, 9.80665
sq, pi, gradi, rad = math.sqrt, math.pi, math.degrees, math.radians


def controlla(ok, nome, dettaglio=''):
    R['controlli'] += 1
    print('  %s  %s%s' % ('ok' if ok else 'NO', nome, ': %s' % (dettaglio,) if dettaglio != '' else ''), flush=True)
    if not ok:
        R['non passati'].append('%s: %s' % (nome, dettaglio))


def casi_orbite():
    """(scheda, grandezza, numero scritto, unità scelta o None, parole attese nella risposta)"""
    C = []
    rp, ra = RT + 413, RT + 422
    a, e = (rp + ra) / 2, (ra - rp) / (ra + rp)
    p, T = a * (1 - e * e), 2 * pi * sq(a ** 3 / MU)
    n, i = 2 * pi / T, 51.64
    nodo = -1.5 * n * 1.08262668e-3 * (RT / p) ** 2 * math.cos(rad(i)) * 86400
    o = [('T', T / 60, None, 'Torna'), ('T', T, None, "l'unità no"), ('T', T / 60 / 2, None, 'salti il fattore 2'), ('T', T / 60 / 2 / pi, None, 'salti il fattore 2 π'),
         ('T', 2 * pi * sq(a * a / MU) / 60, None, 'il quadrato di a invece del cubo'), ('T', 2 * pi * sq(((413 + 422) / 2) ** 3 / MU) / 60, None, 'le quote al posto dei raggi'),
         ('T', 2 * pi * sq((a - RT + 6371) ** 3 / MU) / 60, None, '6 371 km'), ('T', 2 * pi * sq((a - RT + 6371) ** 3 / MU), 's', '6 371 km'),
         ('v_p', sq(MU * (2 / rp - 1 / a)), None, 'Torna'), ('v_p', sq(2 * MU / rp), None, 'Velocità di fuga'), ('v_p', sq(MU * (2 / 413 - 1 / a)), None, 'la quota hp al posto del raggio rp'),
         ('dOm', gradi(nodo), None, 'Torna'), ('dOm', -gradi(nodo), None, 'segno opposto'), ('dOm', nodo, None, 'in radianti'), ('dOm', gradi(nodo) / math.cos(rad(i)) * math.sin(rad(i)), None, 'sin al posto di cos'),
         ('a', a * 1000, None, 'È in metri'), ('a', 417.5, None, 'quot'), ('e', e, None, 'Torna'), ('e', (ra + rp) / (ra - rp), None, 'scambi sopra e sotto'),
         ('T', 61.7, None, 'Nessuno degli errori tipici'), ('T', 71.3, None, 'Nessuno degli errori tipici')]
    C += [('vo',) + x for x in o]
    r1, r2 = RT + 300, RT + 35786
    at = (r1 + r2) / 2
    v1, v2, w1, w2 = sq(MU / r1), sq(MU / r2), sq(MU * (2 / r1 - 1 / at)), sq(MU * (2 / r2 - 1 / at))
    C += [('vm',) + x for x in [('dv', w1 - v1 + v2 - w2, None, 'Torna'), ('dv', (w1 - v1 + v2 - w2) * 1000, None, "l'unità no"), ('dv', (w1 - v1) - (v2 - w2), None, 'un meno al posto del più'), ('dv', w1 - v1, None, 'Prima accensione'),
                                ('t_t', pi * sq(at ** 3 / MU) / 3600, 'h', 'Torna'), ('t_t', 2 * pi * sq(at ** 3 / MU), None, 'il doppio del'), ('dv_1', w1, None, 'salti il termine v1'), ('a_t', at / 2, None, 'metà'), ('a_t', r1 + r2, None, 'non dividi per 2')]]
    return C


APRI = {'orbite': 'orbite.html#hp=413&ha=422&inc=51.64&raan=0&argp=0&nu=30&mv=hoh&h1=300&h2=35786&m=%s'}
CASI = {'orbite': casi_orbite}
SCHEDA = {'orbite': {'vo': 'orb', 'vm': 'man'}}
CHIEDI = '''([h,q,x,u])=>{ const s=document.getElementById(h+'Q'), i=document.getElementById(h+'X'), k=document.getElementById(h+'U');
  if (![...s.options].some(o=>o.value===q)) return 'MANCA '+q; s.value=q; s.dispatchEvent(new Event('change')); if (u) { k.value=u; k.dispatchEvent(new Event('change')); }
  i.value=x; k.dispatchEvent(new Event('change')); return document.querySelector('#'+h+' .vkr').innerText; }'''


def scritto(x, cifre=6):
    return ('%.*g' % (cifre, x) if 1e-3 < abs(x) < 1e6 else '%.*e' % (cifre - 1, x)).replace('.', ',')


porta, proc = avvia_server(SITO, 8802)
URL = f'http://localhost:{porta}/'
try:
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=ARGOMENTI_CHROMIUM)

        # ---------- 1. prova interna, e formula guastata apposta ----------
        print('Prova interna (?test)', flush=True)
        for nome in PAGINE:
            ctx = contesto(br, URL, viewport={'width': 1280, 'height': 900}, locale='it-IT', service_workers='block')
            pg = ctx.new_page()
            righe = []
            pg.on('console', lambda m, righe=righe: righe.append(m.text) if m.text.startswith('selfTest') else None)
            osserva(pg, URL, problemi)
            pg.goto(URL + nome + '.html?test', wait_until='load', timeout=TEMPO_MAX_MS)
            for _ in range(TEMPO_MAX_MS // 100):
                if any('ALL OK' in r or 'SOME CHECKS' in r for r in righe):
                    break
                pg.wait_for_timeout(100)
            conto = next((r.split(':')[1].strip() for r in righe if 'passaggi confrontati' in r), '0')
            male = [r for r in righe if ' FAIL ' in r]
            controlla(any('ALL OK' in r for r in righe) and int(conto) > 0, nome + ': passaggi uguali ai risultati', male[:3] or conto + ' righe')
            guasto = pg.evaluate('''() => { const P=K.verifica.PAN.find(P=>P.F && P.L.some(z=>z.q && Number.isFinite(P.V[z.q]))); if(!P) return null; const f=P.o.foglio; let ok=null;
                P.o.foglio=()=>{ const F=f(); F.passi=F.passi.slice(); const k=F.passi.map((s,j)=>P.L.some(z=>z.q===s.split('=')[0].trim())?j:-1).filter(j=>j>=0).pop(); F.passi[k]=F.passi[k].replace('=','= 1.001*(')+')'; return F; };
                K.verifica.prova((n,g)=>{ ok=g; },P,'guasta'); P.o.foglio=f; P.aggiorna(); return ok; }''')
            controlla(guasto and guasto > 0, nome + ': una formula sbagliata dello 0,1% si vede', guasto)
            ctx.close()

        # ---------- 2. il giudizio ----------
        for nome, casi in CASI.items():
            print('Numeri giusti e sbagliati: ' + nome, flush=True)
            ctx = contesto(br, URL, viewport={'width': 1280, 'height': 900}, locale='it-IT', service_workers='block')
            pg = ctx.new_page()
            osserva(pg, URL, problemi)
            ora = None
            for h, q, x, u, atteso in casi():
                m = SCHEDA[nome][h]
                if m != ora:
                    pg.goto('about:blank')
                    pg.goto(URL + APRI[nome] % m, wait_until='load', timeout=TEMPO_MAX_MS)
                    pg.wait_for_function('h=>{const e=document.getElementById(h); return e && !e.hidden}', arg=h, timeout=TEMPO_MAX_MS)
                    ora = m
                testo = pg.evaluate(CHIEDI, [h, q, scritto(x), u]).replace('\u00a0', ' ').replace('\u202f', ' ').replace('\n', ' ')
                giusto = atteso in testo and (atteso == 'Torna') == testo.startswith('Torna.')
                controlla(giusto, '%s = %s, atteso «%s»' % (q, scritto(x), atteso), testo[:230])
            ctx.close()

        # ---------- 3. uso ----------
        print('Uso', flush=True)
        ctx = contesto(br, URL, viewport={'width': 1280, 'height': 900}, locale='it-IT', service_workers='block', reduced_motion='reduce')
        pg = ctx.new_page()
        osserva(pg, URL, problemi)
        pg.goto(URL + APRI['orbite'] % 'orb', wait_until='load', timeout=TEMPO_MAX_MS)
        pg.wait_for_function("!document.getElementById('vo').hidden", timeout=TEMPO_MAX_MS)
        pg.click('[data-vk=vo]')
        pg.wait_for_timeout(300)
        controlla(pg.evaluate("document.activeElement.id") == 'voX' and 40 < pg.evaluate("document.getElementById('vo').getBoundingClientRect().top") < 200, 'il tasto porta al riquadro')
        pg.fill('#voX', '1,5487 h')
        pg.wait_for_function("document.querySelector('#vo .vkr').innerText.startsWith('Torna')", timeout=5000)
        controlla(pg.input_value('#voU') == 'h', "l'unità si può scrivere insieme al numero", pg.inner_text('#vo .vkr'))
        ind = pg.evaluate('location.href')
        pg.fill('#ha', '500')
        pg.wait_for_function("document.querySelector('#vo .vkr').innerText.startsWith('Ci sei') || document.querySelector('#vo .vkr').innerText.startsWith('Non')", timeout=5000)
        controlla('500' in pg.inner_text('#vo .vkd'), 'cambiando i dati cambiano risposta e passaggi', pg.inner_text('#vo .vkr'))
        pg.click('#oclr')
        pg.wait_for_function("document.getElementById('vo').hidden", timeout=5000)
        controlla(pg.is_disabled('[data-vk=vo]'), 'senza dati il riquadro non c\'è e il tasto è spento')
        due = ctx.new_page()
        osserva(due, URL, problemi)
        due.goto(ind, wait_until='load', timeout=TEMPO_MAX_MS)
        due.wait_for_function("document.querySelector('#vo .vkr').innerText.startsWith('Torna')", timeout=TEMPO_MAX_MS)
        controlla(due.input_value('#voX') == '1,5487 h' and due.input_value('#voQ') == 'T', "l'indirizzo riapre lo stesso controllo", ind.split('#')[1][:120])
        due.locator('#vo').screenshot(path=str(FOTO / 'verifica-computer.png'))
        ctx.close()

        # ---------- 4. telefono, inglese, dati a caso ----------
        print('Telefono e inglese', flush=True)
        for largo, lingua in ((390, 'it-IT'), (320, 'en-GB')):
            ctx = contesto(br, URL, viewport={'width': largo, 'height': 780}, is_mobile=True, has_touch=True, locale=lingua, service_workers='block')
            for nome in PAGINE:
                pg = ctx.new_page()
                osserva(pg, URL, problemi)
                pg.goto(URL + nome + '.html?lang=' + lingua[:2], wait_until='load', timeout=TEMPO_MAX_MS)
                pg.wait_for_function('K.verifica.PAN.some(P=>P.L.length)', timeout=TEMPO_MAX_MS)
                pg.wait_for_timeout(300)
                esito = pg.evaluate('''async () => { const fuori=[], bassi=[], testo=[]; for (const P of K.verifica.PAN) { const h=document.getElementById(P.id), s=h.closest('section[id^=m-]'); const era=s&&s.hidden; if(s) s.hidden=false;
                    const q=document.getElementById(P.id+'Q'), i=document.getElementById(P.id+'X'); for (const o of [...q.options]) { q.value=o.value; q.dispatchEvent(new Event('change')); i.value='123,4'; document.getElementById(P.id+'U').dispatchEvent(new Event('change'));
                      if (!h.hidden) { testo.push(h.innerText); h.querySelectorAll('*').forEach(e=>{ if(e.offsetParent && e.clientWidth && e.scrollWidth>e.clientWidth+1 && !/SELECT|INPUT/.test(e.tagName)) fuori.push(o.value+' '+e.className+' '+e.textContent.slice(0,50)); }); } }
                    if (!h.hidden) [q,i].forEach(e=>{ if(e.getBoundingClientRect().height<43.5) bassi.push(e.id); }); if(s) s.hidden=era; }
                    return { fuori:fuori.slice(0,5), bassi, testo:testo.join('\\n'), largo:document.documentElement.scrollWidth }; }''')
                guasti = re.findall(r'NaN|undefined|Infinity|\[object', esito['testo'])
                ital = sorted(set(re.findall(r'\b(della|delle|dello|degli|quota|raggio|velocità|metti|salti|usi|torna|passaggi|con|una|giorni|massa|durata|numero|valore)\b', esito['testo']))) if lingua[:2] == 'en' else []
                controlla(not esito['fuori'] and not esito['bassi'] and esito['largo'] <= largo and not guasti and not ital, '%s a %d px in %s' % (nome, largo, lingua[:2]), esito['fuori'] or esito['bassi'] or guasti or ital or 'niente tagliato')
                if nome == 'orbite':
                    pg.locator('#vo').screenshot(path=str(FOTO / ('verifica-%d.png' % largo)))
                pg.close()
            ctx.close()

        ctx = contesto(br, URL, viewport={'width': 1280, 'height': 900}, locale='it-IT', service_workers='block')
        pg = ctx.new_page()
        osserva(pg, URL, problemi)
        pg.goto(URL + 'orbite.html', wait_until='load', timeout=TEMPO_MAX_MS)
        pg.wait_for_function('K.verifica.PAN.some(P=>P.L.length)', timeout=TEMPO_MAX_MS)
        random.seed(7)
        coppie = [[random.choice(['', str(round(10 ** random.uniform(1.5, 6), 2)), '0', '-3', 'x']) for _ in range(2)] + [str(round(random.uniform(-400, 400), 1)), scritto(10 ** random.uniform(-4, 6)), random.choice(['hp ha', 'rp e', 'a e', 'T e', 'p vp', 'rp eps'])] for _ in range(150)]
        brutti = pg.evaluate('''L => { const no=[]; for (const [a,b,nu,x,c] of L) { SH.forEach(i=>{$(i).value=''}); const [i,j]=c.split(' '); $(i).value=a; $(j).value=b; $('nu').value=nu; ORD=[]; runOrb(); const P=K.verifica.PAN[0]; P.aggiorna(); if($('vo').hidden) continue;
              const q=$('voQ'); for (const o of [...q.options]) { q.value=o.value; q.dispatchEvent(new Event('change')); $('voX').value=x; $('voU').dispatchEvent(new Event('change')); if(/NaN|undefined|Infinity/.test($('vo').innerText)) no.push([a,b,nu,x,c,o.value].join(',')); } } return no; }''', coppie)
        controlla(not brutti, 'mai NaN con 150 orbite a caso', brutti[:4])
        ctx.close()
        br.close()
finally:
    ferma_server(proc)

fine(R, problemi)
