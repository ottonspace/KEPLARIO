#!/usr/bin/env python3
"""Prove di «Domande vere, con i numeri» (domande.html) in un browser vero.   Uso: python3 strumenti/prove/prova_domande.py [cartella del sito] [cartella delle immagini]

1. I numeri scritti nelle risposte, rifatti qui da capo; quelli che vengono da una simulazione, confrontati con lo strumento che la risposta apre.
2. Ogni numero delle tabelle, scritto nello strumento, dà proprio la causa che la risposta promette.
3. Italiano e inglese dicono gli stessi numeri; ricerca, indirizzo di una domanda, telefono senza testi tagliati.
"""
import math
import pathlib
import re
import sys

from playwright.sync_api import sync_playwright

from comune import ARGOMENTI_CHROMIUM, TEMPO_MAX_MS, avvia_server, contesto, ferma_server, fine, osserva

SITO = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else '.').resolve()
FOTO = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else '/tmp/domande')
FOTO.mkdir(parents=True, exist_ok=True)
R = {'controlli': 0, 'non passati': []}
MU, RT, G0, J2, S0, SB = 398600.4418, 6378.137, 9.80665, 1.08262668e-3, 1361, 5.670374419e-8
sq, pi, gr = math.sqrt, math.pi, math.pi / 180


def controlla(ok, nome, dettaglio=''):
    R['controlli'] += 1
    print('  %s  %s%s' % ('ok' if ok else 'NO', nome, ': %s' % (dettaglio,) if dettaglio != '' else ''), flush=True)
    if not ok:
        R['non passati'].append('%s: %s' % (nome, dettaglio))


def it(x, d):
    """come lo scrive la pagina: virgola, spazio ogni tre cifre, il segno meno vero"""
    return ('%s' % format(x, ',.%df' % d)).replace(',', ' ').replace('.', ',').replace('-', '−')


def numeri():
    """domanda → numeri che la risposta deve contenere"""
    N = {}
    r1, r2 = RT + 300, RT + 35786
    a = (r1 + r2) / 2
    v1, v2, w1, w2 = sq(MU / r1), sq(MU / r2), sq(MU * (2 / r1 - 1 / a)), sq(MU * (2 / r2 - 1 / a))
    N['dv-diverso-dal-libro'] = [it(w1 - v1 + v2 - w2, 3), it(w1 - v1 + sq(w2 ** 2 + v2 ** 2 - 2 * w2 * v2 * math.cos(28.5 * gr)), 3), it((w1 - v1) - (v2 - w2), 4)]
    N['piu-in-alto-piu-piano'] = [it(x, 2) for x in (v1, w1, w2, v2)]
    N['cambio-di-piano'] = [it(2 * v1 * math.sin(14.25 * gr), 2), it(2 * v2 * math.sin(14.25 * gr), 2)]
    N['calcolatrice-in-radianti'] = [it(math.sin(30), 3), it(2 * v1 * math.sin(14.25 * gr), 3), it(2 * v1 * math.sin(14.25), 2), it(v1 * math.sin(14.25 * gr), 3)]
    r = RT + 400
    N['quota-o-raggio'] = [it(sq(MU / r), 3), it(sq(MU / 400), 2), it(sq(2 * MU / r), 2)]
    N['mille-volte'] = [it(1000 * sq(MU / r), 0), it(sq(MU / r / 1000), 4)]
    r = RT + 700
    i = math.degrees(math.acos(-(2 * pi / 365.2421897 / 86400) / (1.5 * J2 * sq(MU / r ** 3) * (RT / r) ** 2)))
    N['eliosincrona-oltre-90'] = [it(360 / 365.2421897, 4), it(i, 2), it(180 - i, 2)]
    N['arcocoseno-sbagliato'] = [it(math.degrees(math.atan2(0.2 * math.sin(330 * gr), 1 + 0.2 * math.cos(330 * gr))), 3)]
    k = 180 / pi
    E = (10 * 0.25 + 15 * 900 + 20 * 0.25) / 2
    N['energia-3000-volte'] = [it(k, 1), it(k * k, 0), it(E / k / k, 3), it(E, 0), it(2 * E / k / k, 3)]
    N['asse-intermedio'] = [it(1 / (30 * gr * sq((15 - 10) * (20 - 15) / (10 * 20))), 1), it(math.e, 1)]
    P = 2 * pi / sq(MU / r ** 3)
    N['quanto-grande-la-ruota'] = [it(5.2e-5 * P / 4 * 0.707, 4), it(5.2e-5 * P, 3)]
    c = 300 * G0
    N['razzo-numero-piccolo'] = [it(c * math.log(5), 0), it(300 * math.log(5), 1), it(c * math.log10(5), 0), it(G0, 1), it(math.log(10), 1)]
    N['impulso-specifico-unita'] = [it(c, 0)]
    dv = lambda m0, mp: 350 * G0 * math.log(m0 / (m0 - mp))
    N['perche-due-stadi'] = [it(dv(300, 0.9 * 290), 0), it(dv(300, 0.9 * 245) + dv(55, 0.9 * 45), 0)]
    g, lo, hi = 1.22, 1, 50
    for _ in range(100):
        M = (lo + hi) / 2
        lo, hi = (M, hi) if (2 / (g + 1) * (1 + (g - 1) / 2 * M * M)) ** ((g + 1) / 2 / (g - 1)) / M < 16 else (lo, M)
    N['ugello-che-si-allarga'] = [it(lo, 2)]
    d = sq((RT + 550) ** 2 - (RT * math.cos(10 * gr)) ** 2) - RT * math.sin(10 * gr)
    L = 20 * math.log10(4 * pi * d * 1000 * 2.2e9 / 299792458)
    N['bilancio-radio-db'] = [it(d, 0), it(L, 1), it(L / 2, 2), it(L - 60, 1)]
    N['quel-92-45'] = [it(20 * math.log10(4 * pi / 299792458 * 1e3 * f), 2) for f in (1e9, 1e6)]
    T = 2 * pi * sq((RT + 550) ** 3 / MU)
    N['durata-del-passaggio'] = [it(T / 60, 1)]
    C = 299792.458
    g, v, t = MU / C ** 2 * (1 / RT - 1 / 26561.75) * 86400e6, -MU / 26561.75 / 2 / C ** 2 * 86400e6, (62.636856 - MU / RT) / C ** 2 * 86400e6
    N['gps-e-relativita'] = [it(g, 1), it(-v, 1), it(g + v + t, 1), it((g + v + t) * 1e-6 * C, 1), it(g + v + t, 2), it(g + v, 2)]
    ga, pc = 1 - 0.901 * (1 - math.exp(-sq(0.47 / 1.6e-3) / 16)), 2 * pi * 71.7e6 * 1.6e-3 ** 2 / sq(3 * (1 - 0.33 ** 2))
    N['cilindro-che-cede-prima'] = [it(ga, 3), it(ga * pc, 1), it(pc, 1)]
    A = 2 * pi * 0.47 * 1.6e-3
    f = sq(71.7e9 * A / 1.2 / (1500 + 2810 * A * 1.2 / 3)) / 2 / pi
    N['frequenza-sei-volte'] = [it(2 * pi, 2), it(f, 2), it(2 * pi * f, 1)]
    r = RT + 550
    Te = math.acos(sq(550 ** 2 + 2 * RT * 550) / (r * math.cos(20 * gr))) / pi * T
    En = 70 * Te / 3600 / 0.9
    N['batteria-troppo-piccola'] = [it(Te / 60, 1), it(En, 1), it(En / 0.3, 1)]
    if not 5450 < 365.25 * 86400 / T < 5550:
        N['batteria-troppo-piccola'].append('cicli in un anno')
    Pb = 0.28 * S0 * 0.77 * math.cos(23.5 * gr)
    Ps = (70 * Te / 0.6 + 84 * (T - Te) / 0.8) / (T - Te)
    N['pannelli-piu-grandi'] = [it(Ps / Pb / (1 - 0.0275) ** 5, 3), it(84 / S0, 3), it(Ps / Pb, 4)]
    A = pi * 0.8 ** 2
    Tk = ((0.25 * 1400 * A / 4 + 0.85 * 250 * (1 - sq(1 - (RT / r) ** 2)) / 2 * A + 84) / (0.85 * SB * A)) ** 0.25
    N['temperatura-in-orbita'] = [it((S0 / 4 / SB) ** 0.25 - 273.15, 0) + ' °C', it((S0 / 4 / SB * 0.2 / 0.9) ** 0.25 - 273.15, 0) + ' °C', it(Tk - 273.15, 2), it(Tk, 1)]
    N['margini-di-massa'] = [it(1.2 * (100 * 1.2 + 50 * 1.1 + 20 * 1.05), 1), it(100 * 1.2 + 50 * 1.1 + 20 * 1.05, 0)]
    m, D = 4902.8001 / (398600.4355 + 4902.8001), 384400
    lo, hi = 0.5, 0.98
    for _ in range(100):
        x = (lo + hi) / 2
        lo, hi = (x, hi) if x - (1 - m) / (x + m) ** 2 + m / (1 - m - x) ** 2 < 0 else (lo, x)
    N['distanza-di-l1'] = [it(x, 0) for x in ((1 - m - lo) * D, D * (m / 3) ** (1 / 3), (lo + m) * D, lo * D)]
    r = RT + 200
    n = sq((398600.4355 + 4902.8001) / D ** 3)
    x = -m - r / D
    cj = x * x + 2 * (1 - m) * D / r + 2 * m / abs(x - 1 + m) - ((sq(398600.4355 / r) + 3.13 - n * r) / n / D) ** 2
    N['costante-di-jacobi'] = [it(m * (1 - m), 4), it(cj, 4), it(cj + m * (1 - m), 4), it(cj / 2, 4)]
    n = sq(MU / (RT + 418) ** 3)
    if not 16.5 < 3 * 2 * pi / n / 1000 < 17:
        N['frenare-per-raggiungere'] = ['quasi 17 km a ogni giro']
    return N


# che cosa risponde lo strumento a un numero sbagliato; le righe che non sono qui devono tornare
CAUSE = {('dv-diverso-dal-libro', '17.791'): 'le quote al posto dei raggi', ('dv-diverso-dal-libro', '0.95891'): 'un meno al posto del più davanti a Δv2', ('dv-diverso-dal-libro', '3.8954'): 'R = 6 371 km',
         ('mille-volte', '7669'): 'È in m/s', ('mille-volte', '0.2425'): 'le lunghezze in metri', ('calcolatrice-in-radianti', '15.353'): 'in radianti invece che in gradi', ('calcolatrice-in-radianti', '1.9017'): 'salti il fattore 2',
         ('quante-cifre', '7.70'): 'Ci sei quasi', ('quali-costanti', '92.415'): 'R = 6 371 km', ('quota-o-raggio', '31.567'): 'le quote al posto dei raggi', ('eliosincrona-oltre-90', '81.812'): 'perdi il segno meno', ('arcocoseno-sbagliato', '4.872'): 'segno opposto',
         ('energia-3000-volte', '6753.8'): 'in gradi invece', ('energia-3000-volte', '4.1146'): 'salti il fattore 0,5', ('razzo-numero-piccolo', '482.83'): 'il fattore g₀', ('razzo-numero-piccolo', '2056.4'): 'logaritmo in base 10',
         ('bilancio-radio-db', '82.238'): '10 log al posto di 20 log', ('bilancio-radio-db', '104.48'): 'il fattore 1 000', ('gps-e-relativita', '38.439'): 'salti il termine', ('cilindro-che-cede-prima', '705.37'): 'critico classico', ('frequenza-sei-volte', '433.07'): '2 π',
         ('batteria-troppo-piccola', '45.082'): 'DoD', ('pannelli-piu-grandi', '0.6379'): 'PBOL al posto di PEOL', ('temperatura-in-orbita', '251.89'): 'in kelvin', ('margini-di-massa', '196.0'): 'salti il termine msis',
         ('distanza-di-l1', '61274'): 'formula approssimata', ('distanza-di-l1', '326381'): 'dalla Terra', ('distanza-di-l1', '321710'): 'dal baricentro', ('costante-di-jacobi', '2.3715'): 'altra definizione', ('costante-di-jacobi', '1.1797'): 'metà di C'}
# numeri di una simulazione: devono stare nei risultati dello strumento
SIMULATI = {'quanto-serve-per-l-orbita': ['9 192', '1 565', '41', '95', '7 490'], 'durata-del-passaggio': ['8,3'], 'frenare-per-raggiungere': ['17']}


def main():
    porta, proc = avvia_server(SITO, 8803)
    URL, problemi = f'http://localhost:{porta}/', []
    try:
        with sync_playwright() as p:
            br = p.chromium.launch(args=ARGOMENTI_CHROMIUM)
            ctx = contesto(br, URL, viewport={'width': 1280, 'height': 900}, locale='it-IT', service_workers='block')
            pg = osserva(ctx.new_page(), URL, problemi)
            note = []
            pg.on('console', lambda m: note.append(m.text) if 'selfTest' in m.text else None)
            pg.goto(URL + 'domande.html?test', wait_until='load', timeout=TEMPO_MAX_MS)
            pulisci = lambda s: s.replace('\u00a0', ' ').replace('\u202f', ' ')
            print('Numeri delle risposte', flush=True)
            controlla(any('ALL OK' in x for x in note), 'la ricerca trova la domanda giusta', note)
            D = pg.evaluate("[...document.querySelectorAll('.dom')].map(d=>({id:d.id, t:d.textContent, en:[...d.querySelectorAll('[data-en]')].map(e=>[e.textContent,e.dataset.en]), a:[...d.querySelectorAll('.ris a')].map(a=>a.href)}))")
            controlla(len({d['id'] for d in D}) == len(D) > 30, '%d domande, ognuna con il suo nome' % len(D))
            testo = {d['id']: pulisci(d['t']) for d in D}
            N = numeri()
            for k, L in N.items():
                manca = [x for x in L if not re.search(r'(?<![\d,])' + re.escape(x) + r'(?!\d|,\d)', testo[k])]
                controlla(not manca, '%s: %d numeri rifatti' % (k, len(L)), manca or '')
            cifre = lambda s, en: sorted(re.findall(r'\d+(?:\.\d+)?', re.sub(r'(?<=\d)[ ](?=\d{3})', '', pulisci(s)).replace(',', '.') if not en else re.sub(r'(?<=\d)[, ](?=\d{3})', '', pulisci(s))))
            male = [(d['id'], a[:60], sorted(set(cifre(a, 0)) ^ set(cifre(b, 1)))) for d in D for a, b in d['en'] if set(cifre(a, 0)) != set(cifre(b, 1))]
            controlla(not male, 'italiano e inglese hanno gli stessi numeri', male[:4])
            print('Gli strumenti aperti dalle risposte', flush=True)
            for d in D:
                for h in dict.fromkeys(d['a']):
                    q = dict(x.split('=', 1) for x in h.split('#')[1].split('&') if '=' in x)
                    if '#sat-' in h:
                        continue
                    pg.goto('about:blank')
                    pg.goto(h, wait_until='load', timeout=TEMPO_MAX_MS)
                    if 'vx' in q:
                        pg.wait_for_selector('#%s .vkr:not(:empty)' % q['vai'], state='attached', timeout=TEMPO_MAX_MS)
                        v = pulisci(pg.evaluate("i=>document.querySelector('#'+i+' .vkr').innerText", q['vai'])).replace('\n', ' ')
                        att = CAUSE.get((d['id'], q['vx']))
                        controlla(att in v if att else v.startswith('Torna.'), '%s, %s: %s' % (d['id'], q['vx'], att or 'torna'), v[:200])
                    else:
                        try:
                            pg.wait_for_function("()=>[...document.querySelectorAll('main .row .v')].some(e=>e.getClientRects().length&&/\\d/.test(e.textContent))", timeout=20000)
                            if 'vq' in q:
                                pg.wait_for_function("i=>{const e=document.getElementById(i);return e&&!e.hidden&&e.querySelector('.vks li')}", arg=q['vai'], timeout=20000)
                            pg.wait_for_timeout(200)
                            s = pg.evaluate("()=>[...document.querySelectorAll('main .row .v')].filter(e=>e.getClientRects().length).map(e=>e.textContent).join(' | ')")
                        except Exception as e:
                            s = 'NaN ' + str(e)[:80]
                        manca = [x for x in SIMULATI.get(d['id'], []) if not re.search(r'(?<![\d,])' + re.escape(x) + r'(?!\d)', pulisci(s)) or x not in testo[d['id']]]
                        controlla('NaN' not in s and not manca, '%s: lo strumento si apre con i suoi numeri' % d['id'], manca or s[:80])
            ctx.close()
            print('Telefono, inglese, indirizzo', flush=True)
            for larg, lingua in ((390, 'it'), (320, 'it'), (320, 'en')):
                ctx = contesto(br, URL, viewport={'width': larg, 'height': 844}, is_mobile=True, has_touch=True, locale='it-IT', service_workers='block')
                pg = osserva(ctx.new_page(), URL, problemi)
                pg.goto(URL + 'domande.html?lang=%s#d=distanza-di-l1' % lingua, wait_until='load', timeout=TEMPO_MAX_MS)
                pg.wait_for_timeout(400)
                y = pg.evaluate("(()=>{const d=document.getElementById('distanza-di-l1');return d.open?d.getBoundingClientRect().top:-1})()")
                controlla(0 <= y < 300, '%d px %s: l\'indirizzo apre la domanda' % (larg, lingua), y)
                if larg == 390:
                    pg.screenshot(path=str(FOTO / 'domande-telefono.png'))
                m = pg.evaluate("""()=>{document.querySelectorAll('.dom').forEach(d=>d.open=true);const w=innerWidth,L=[];if(document.documentElement.scrollWidth>w)L.push('la pagina scorre di lato');
                  document.querySelectorAll('.dom *').forEach(e=>{const r=e.getBoundingClientRect();if(r.width&&(r.right>w+0.5||e.scrollWidth>e.clientWidth+1&&getComputedStyle(e).display!=='inline'))L.push(e.tagName+' '+e.textContent.slice(0,40))});
                  document.querySelectorAll('.dom summary,.ris a').forEach(e=>{const h=e.getBoundingClientRect().height;if(h<43.5&&h>0)L.push('basso '+h+' '+e.textContent.slice(0,30))});return L}""")
                controlla(not m, '%d px %s: niente tagliato, tutto facile da toccare' % (larg, lingua), m[:4])
                pg.fill('#q', 'zzz')
                controlla(pg.locator('.dom:visible').count() == 0 and pg.locator('#esito a').count() == 1, '%d px %s: senza risultati c\'è il collegamento agli strumenti' % (larg, lingua))
                ctx.close()
            br.close()
    finally:
        ferma_server(proc)
    fine(R, problemi)


main()
