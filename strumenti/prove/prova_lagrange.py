#!/usr/bin/env python3
"""Prove di «Tre corpi» (lagrange.html) in un browser vero.   Uso: python3 strumenti/prove/prova_lagrange.py [cartella del sito] [cartella delle immagini]

I numeri della pagina si confrontano con un calcolo rifatto qui da capo, senza una riga in comune:
1. i cinque punti (radici della quintica con NumPy), le loro energie e il Δv minimo da un'orbita bassa;
2. le orbite halo: lo stato di partenza della pagina, integrato qui con un Runge-Kutta 4 a passo fitto, deve tornare al punto di partenza dopo il periodo scritto;
3. SOHO e Webb: ampiezze e periodo dal file di JPL Horizons, con il Sole di Meeus, contro la tabella «Vera e calcolata»; CAPSTONE contro i valori di Gateway;
4. il ritorno libero, l'orbita retrograda e il periodo dei Troiani (contro la formula per le piccole oscillazioni);
5. telefono (i tasti non si spostano), collegamento dal Cielo, inglese.
Serve Playwright con Chromium e NumPy."""
import base64, json, math, pathlib, re, sys, time

import numpy as np
from playwright.sync_api import sync_playwright

from comune import ARGOMENTI_CHROMIUM, TEMPO_MAX_MS, avvia_server, contesto, ferma_server, fine, osserva

SITO = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else '.').resolve()
FOTO = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else '/tmp/schermate')
FOTO.mkdir(parents=True, exist_ok=True)
problemi = []
R = {'controlli': 0, 'non passati': [], 'problemi nella pagina': problemi}


def controlla(ok, nome, dettaglio=''):
    R['controlli'] += 1
    print('  %s  %s%s' % ('ok' if ok else 'NO', nome, ': %s' % (dettaglio,) if dettaglio != '' else ''), flush=True)
    if not ok:
        R['non passati'].append('%s: %s' % (nome, dettaglio))


# ---------- il calcolo di controllo ----------
def moto(mu, s):
    x, y, z, u, v, w = s
    a, b = x + mu, x - 1 + mu
    r1, r2 = (a * a + y * y + z * z) ** -1.5 * (1 - mu), (b * b + y * y + z * z) ** -1.5 * mu
    return (u, v, w, 2 * v + x - r1 * a - r2 * b, -2 * u + y - (r1 + r2) * y, -(r1 + r2) * z)


def integra(mu, s, T, passo=0.004, minimi=None):
    """Runge-Kutta 4 con il passo legato alla distanza dai due corpi."""
    t, verso = 0.0, 1 if T > 0 else -1
    while abs(t) < abs(T):
        d1, d2 = math.sqrt((s[0] + mu) ** 2 + s[1] ** 2 + s[2] ** 2), math.sqrt((s[0] - 1 + mu) ** 2 + s[1] ** 2 + s[2] ** 2)
        if minimi is not None:
            minimi[0], minimi[1] = min(minimi[0], d1), min(minimi[1], d2)
        h = verso * min(abs(T) - abs(t), passo * min(1, d1 ** 1.5 / math.sqrt(1 - mu), d2 ** 1.5 / math.sqrt(mu)))
        k1 = moto(mu, s)
        k2 = moto(mu, [a + h / 2 * b for a, b in zip(s, k1)])
        k3 = moto(mu, [a + h / 2 * b for a, b in zip(s, k2)])
        k4 = moto(mu, [a + h * b for a, b in zip(s, k3)])
        s = [a + h / 6 * (p + 2 * q + 2 * r + w) for a, p, q, r, w in zip(s, k1, k2, k3, k4)]
        t += h
        if abs(h) < 1e-14:
            break
    return s


def C2(mu, x, y=0.0):
    return x * x + y * y + 2 * (1 - mu) / math.hypot(x + mu, y) + 2 * mu / math.hypot(x - 1 + mu, y)


def punti(mu):
    """x di L1, L2, L3 dalle radici del polinomio di quinto grado nella distanza dal corpo vicino."""
    def radice(c):
        return min(float(r.real) for r in np.roots(c) if abs(r.imag) < 1e-9 and 0 < r.real < 2)
    g1 = radice([1, -(3 - mu), 3 - 2 * mu, -mu, 2 * mu, -mu])
    g2 = radice([1, 3 - mu, 3 - 2 * mu, -mu, -2 * mu, -mu])
    g3 = radice([1, 2 + mu, 1 + 2 * mu, -(1 - mu), -2 * (1 - mu), -(1 - mu)])
    return 1 - mu - g1, 1 - mu + g2, -mu - g3


def sonda(ident, da, a):
    """Percorso di JPL Horizons in assi che seguono il Sole (Meeus, cap. 25; longitudine riportata all'equinozio J2000): ampiezze (mila km) e periodi (giorni)."""
    d = json.loads((SITO / 'data' / 'traiettorie' / (ident + '.json')).read_text())
    f = max((f for f in d['fasi'] if f['centro'] == 'earth'), key=lambda f: f['a'])
    v = np.frombuffer(base64.b64decode(f['dati']), dtype='<f8').reshape(-1, 7)
    t = np.linspace(da, a, 700)
    i = np.clip(np.searchsorted(v[:, 0], t) - 1, 0, len(v) - 2)
    p, q = v[i], v[i + 1]
    h = (q[:, 0] - p[:, 0])
    u = ((t - p[:, 0]) / h)[:, None]
    h = h[:, None] * 86400
    P = (2 * u ** 3 - 3 * u ** 2 + 1) * p[:, 1:4] + (u ** 3 - 2 * u ** 2 + u) * h * p[:, 4:7] + (3 * u ** 2 - 2 * u ** 3) * q[:, 1:4] + (u ** 3 - u ** 2) * h * q[:, 4:7]
    T = (t - 2451545) / 36525
    M = np.radians(357.52911 + 35999.05029 * T)
    lon = np.radians(280.46646 + 36000.76983 * T + (1.914602 - 0.004817 * T) * np.sin(M) + 0.019993 * np.sin(2 * M) + 0.000289 * np.sin(3 * M) - 0.00569 - 1.396971 * T)
    e = math.radians(23.4392911)
    ecl = np.column_stack([P[:, 0], P[:, 1] * math.cos(e) + P[:, 2] * math.sin(e), -P[:, 1] * math.sin(e) + P[:, 2] * math.cos(e)])
    x = -(ecl[:, 0] * np.cos(lon) + ecl[:, 1] * np.sin(lon))
    y = -(-ecl[:, 0] * np.sin(lon) + ecl[:, 1] * np.cos(lon))
    z = ecl[:, 2]

    def periodo(c):
        c = c - c.mean()
        k = np.where((c[:-1] < 0) & (c[1:] >= 0))[0]
        n = k - c[k] / (c[k + 1] - c[k])
        return (n[-1] - n[0]) / (len(n) - 1) * (a - da) / 699
    return dict(x=(x.min() / 1e3, x.max() / 1e3), y=(y.max() - y.min()) / 2e3, z=(z.min() / 1e3, z.max() / 1e3), Ty=periodo(y), Tz=periodo(z))


numero = lambda s: float(re.sub(r'[^\d,.\-−]', '', s).replace('−', '-').replace('.', '').replace(',', '.'))
porta, proc = avvia_server(SITO, 8797)
URL = 'http://localhost:%d/' % porta
PRONTA = 'document.querySelector("main section:not([hidden]) .out").textContent.length>40'
try:
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=ARGOMENTI_CHROMIUM)
        ctx = contesto(br, URL, viewport={'width': 1280, 'height': 900}, locale='it-IT', service_workers='block')
        pc = osserva(ctx.new_page(), URL, problemi)
        pc.set_default_timeout(TEMPO_MAX_MS)
        dette = []
        pc.on('console', lambda m: dette.append(m.text))

        # ---- 1. punti, energie, Δv
        pc.goto(URL + 'lagrange.html?test')
        pc.wait_for_function(PRONTA)
        for _ in range(100):
            if any('selfTest' in d and 'passaggi confrontati' not in d for d in dette):
                break
            pc.wait_for_timeout(100)
        controlla(any('selfTest ALL OK' in d for d in dette), 'controllo interno della pagina', [d for d in dette if 'selfTest' in d])
        peggio, dvp = 0, 0
        for k in ['em', 'se', 'sm', 'sj', 'je', 'st']:
            S = pc.evaluate('k=>{const S=sistema(k);return {mu:S.mu,L:S.L,V:S.V,n:S.n,g:S.b.g||S.b.gm,gm:S.b.gm,R:S.b.R,P:S.P.map(p=>[p.x,p.y,p.C]),dv:[0,1,2,3].map(i=>partenza(S,2,200).dv(S.P[i].C))}}', k)
            mu, mie = S['mu'], punti(S['mu'])
            peggio = max(peggio, *(abs(S['P'][i][0] - mie[i]) for i in range(3)), abs(S['P'][3][0] - 0.5 + mu), abs(S['P'][3][1] - math.sqrt(3) / 2), *(abs(S['P'][i][2] - C2(mu, mie[i])) for i in range(3)), abs(S['P'][3][2] - (3 - mu + mu * mu)))
            r = S['R'] + 200          # Δv: energia del punto, letta in assi fermi vicino al corpo; il termine dell'altro corpo è quello del suo potenziale
            for i in range(4):
                x = 1 - mu + r / S['L']
                resto = (x * x + 2 * (1 - mu) / (x + mu) - S['P'][i][2]) * S['V'] ** 2
                v = math.sqrt(resto + 2 * S['g'] / r) + S['n'] * r - math.sqrt(S['g'] / r)
                dvp = max(dvp, abs(v - S['dv'][i]))
        controlla(peggio < 1e-9, 'i cinque punti e le loro energie in sei sistemi', '%.1e' % peggio)
        controlla(dvp < 1e-6, 'Δv minimo per aprire i passaggi', '%.1e km/s' % dvp)
        pc.click('#quanto [data-l="2"]')
        pc.wait_for_timeout(250)
        aperti = pc.inner_text('#outP .row.key .v')
        controlla(aperti == 'L1, L2' and abs(numero(pc.input_value('#dv')) - 3.0909) < 2e-4, 'il tasto L2 apre L1 e L2', '%s con %s km/s' % (aperti, pc.input_value('#dv')))
        pc.fill('#dv', '3,0')
        pc.wait_for_timeout(400)
        controlla(pc.inner_text('#outP .row.key .v') == 'nessuno', 'con 3,0 km/s i passaggi sono chiusi')
        # la mappa: L1 vietato con i passaggi chiusi, libero con L1 aperto
        colore = '()=>{const c=document.getElementById("cP"),x=c.getContext("2d"),S=PE.S,q=c.width/c.parentElement.clientWidth,k=PE.key.split(",").map(Number),X=k[6]+(S.P[0].x-0.012-k[4])*k[3],Y=k[5];return [...x.getImageData(Math.round(X*q),Math.round((Y-7)*q),1,1).data].slice(0,3)}'
        chiuso = pc.evaluate(colore)
        pc.click('#quanto [data-l="4"]')
        pc.wait_for_timeout(300)
        libero = pc.evaluate(colore)
        controlla(sum(chiuso) > 60 and sum(libero) < 30, 'la mappa colora le zone vietate', '%s, poi %s' % (chiuso, libero))
        pc.screenshot(path=str(FOTO / 'lagrange-punti.png'))

        # ---- 2. orbite halo richiuse da un altro integratore
        scarti = []
        for k, n, az in [('se', 1, 127000), ('se', 2, 430000), ('em', 1, 20000), ('em', 2, 60000), ('sj', 2, 15e6)]:
            o = pc.evaluate('([k,n,a])=>{const S=sistema(k),o=halo(S,n,a);return {mu:S.mu,X:o.X,T:o.T,L:S.L}}', [k, n, az])
            s0 = [o['X'][0], 0, o['X'][1], 0, o['X'][2], 0]
            s1 = integra(o['mu'], s0, o['T'], 0.002)
            scarti.append(round(math.dist(s0[:3], s1[:3]) * o['L'] / (az * 1.0), 6))
        controlla(max(scarti) < 1e-3, 'cinque orbite halo si richiudono (scarto diviso ampiezza)', scarti)

        # ---- 3. sonde vere
        for ident, ty, lato in [('SOHO', 0.02, 0.02), ('JWST', 0.02, 0.09)]:
            pc.goto('about:blank')
            pc.goto(URL + 'lagrange.html#m=hal&sv=' + ident)
            pc.wait_for_function('window.HA===undefined && typeof HA!=="undefined" && HA.V && HA.O && document.querySelector(".conf")')
            V = pc.evaluate('({x:HA.V.x,y:HA.V.y,z:HA.V.z,Ty:HA.V.Ty,Tz:HA.V.Tz,da:HA.V.da,a:HA.V.a,T:HA.O.T*HA.S.gg,Y:HA.O.g.m.y*HA.S.L})')
            m = sonda(ident, V['da'], V['a'])
            d = [abs(V['x'][0] / 1e3 - m['x'][0]), abs(V['x'][1] / 1e3 - m['x'][1]), abs((V['y'][1] - V['y'][0]) / 2e3 - m['y']), abs(V['z'][0] / 1e3 - m['z'][0]), abs(V['z'][1] / 1e3 - m['z'][1]), abs(V['Ty'] - m['Ty']), abs(V['Tz'] - m['Tz'])]
            controlla(max(d[:5]) < 1.5 and max(d[5:]) < 0.5, '%s: misure del percorso vero' % ident, 'scarti in mila km e giorni %s' % [round(q, 2) for q in d])
            controlla(abs(V['T'] / m['Ty'] - 1) < ty and abs(V['Y'] / 1e3 / m['y'] - 1) < lato, '%s: il modello contro il vero' % ident, 'periodo %.1f contro %.1f, di lato %.0f contro %.0f' % (V['T'], m['Ty'], V['Y'] / 1e3, m['y']))
        pc.screenshot(path=str(FOTO / 'lagrange-webb.png'))
        pc.goto('about:blank')
        pc.goto(URL + 'lagrange.html#m=hal&sv=CAPSTONE')
        pc.wait_for_function('typeof HA!=="undefined" && HA.V && HA.O && document.querySelector(".conf")')
        c = pc.evaluate('({T:HA.O.T*HA.S.gg,r:HA.O.g.m.rp*HA.S.L,Tv:HA.V.Tz,rv:Math.min(...HA.V.p.map(p=>Math.hypot(...p)))})')
        controlla(abs(c['T'] - 6.56) < 0.1 and abs(c['Tv'] - 6.56) < 0.08 and 3000 < c['r'] < 3600 and 3000 < c['rv'] < 3600, 'CAPSTONE: 6,56 giorni e circa 3 200 km dalla Luna', {k: round(v, 2) for k, v in c.items()})
        pc.check('#vie')
        pc.wait_for_function('HA.W && HA.W.bassa')
        pc.select_option('#sv', 'SOHO')
        pc.wait_for_function('HA.V && HA.V.id==="SOHO" && HA.W')
        w = pc.evaluate('({y:HA.W.bassa.s,mu:HA.S.mu,t:HA.W.bassa.t,X:HA.O.X,T:HA.O.T,seg:+document.getElementById("ns").value,L:HA.S.L,g:HA.O.g.p})')
        s1 = integra(w['mu'], w['y'], w['t'], 0.002)       # dal punto più basso in avanti: deve finire sull'orbita
        arr = [(s1[0] - 1 + w['mu']) * w['L'], s1[1] * w['L'], s1[2] * w['L']]
        dist = min(math.dist(arr, p) for p in w['g'])
        controlla(dist < 6000, 'una via d\'arrivo, seguita in avanti, finisce sull\'orbita', '%.0f km' % dist)

        # ---- 4. traiettorie
        pc.goto('about:blank')
        pc.goto(URL + 'lagrange.html#m=tra')
        pc.wait_for_function(PRONTA + '&&typeof TR!=="undefined"&&TR.p')
        for hm, giorni in [('254', 5.80), ('6545', 7.49)]:
            pc.fill('#hm', hm)
            pc.wait_for_function('h=>TR.p&&TR.c==="lib"&&Math.abs(+document.getElementById("hm").value-h)<1&&Math.abs((TR.ult2=1)&&TR.T*TR.S.gg-%f)<0.05' % giorni, arg=float(hm))
            q = pc.evaluate('({s:TR.s0,T:TR.T,mu:TR.S.mu,L:TR.S.L,Ra:TR.S.a.R,Rb:TR.S.b.R})')
            m = [9, 9]
            s1 = integra(q['mu'], q['s'], q['T'], 0.002, m)
            quota = [m[0] * q['L'] - q['Ra'], m[1] * q['L'] - q['Rb'], math.hypot(s1[0] + q['mu'], s1[1]) * q['L'] - q['Ra']]
            controlla(abs(quota[0] - 185) < 6 and abs(quota[1] - float(hm)) < 2 and abs(quota[2] - 185) < 6, 'ritorno libero a %s km dalla Luna' % hm, 'quote %s' % [round(x, 1) for x in quota])
        pc.select_option('#ca', 'dro')
        pc.wait_for_function('TR.p&&TR.c==="dro"')
        q = pc.evaluate('({s:TR.s0,T:TR.ex.per,mu:TR.S.mu,L:TR.S.L,gg:TR.S.gg})')
        s1 = integra(q['mu'], q['s'], q['T'], 0.002)
        controlla(math.dist(s1[:2], q['s'][:2]) * q['L'] < 5 and 13 < q['T'] * q['gg'] < 14.5, 'orbita retrograda chiusa', '%.2f giorni, scarto %.2f km' % (q['T'] * q['gg'], math.dist(s1[:2], q['s'][:2]) * q['L']))
        pc.select_option('#ca', 'tro')
        pc.wait_for_function('TR.p&&TR.c==="tro"')
        pc.fill('#sp', '0,3')
        pc.wait_for_function('Math.abs(TR.s0[0]-(1.003*0.5-TR.S.mu))<1e-9')
        q = pc.evaluate('({mu:TR.S.mu,gg:TR.S.gg})')
        mio, suo = 2 * math.pi / math.sqrt((1 - math.sqrt(1 - 27 * q['mu'] * (1 - q['mu']))) / 2) * q['gg'] / 365.25, numero(pc.inner_text('#outT .row.key .v'))
        controlla(abs(suo / mio - 1) < 0.03, 'Troiano di Giove: periodo delle piccole oscillazioni', '%.0f anni, formula %.1f' % (suo, mio))
        pc.select_option('#ca', 'fer')
        pc.wait_for_function('TR.p&&TR.c==="fer"')
        a = pc.inner_text('#outT')
        controlla('13° … 347°' in a, 'ferro di cavallo: gira indietro prima della Terra', re.findall(r'\d+° … \d+°', a))
        pc.click('#cop')
        pc.wait_for_function('TR.c==="mia"')
        ctx.close()

        # ---- 5. telefono, collegamento dal Cielo, inglese
        ctx = contesto(br, URL, viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, locale='it-IT', service_workers='block')
        tel = osserva(ctx.new_page(), URL, problemi)
        tel.set_default_timeout(TEMPO_MAX_MS)
        mosse = {}
        for m, tasto in [('pun', '#zv'), ('hal', '#hv'), ('tra', '#rF'), ('tra', '#play')]:
            tel.goto('about:blank')
            tel.goto(URL + 'lagrange.html#m=' + m)
            tel.wait_for_function(PRONTA)
            tel.wait_for_timeout(500)
            b = tel.locator(tasto)
            p0, prima = b.bounding_box(), b.get_attribute('aria-pressed')
            b.tap()
            tel.wait_for_timeout(350)
            p1 = b.bounding_box()
            mosse[tasto] = [round(abs(p1['x'] - p0['x']) + abs(p1['y'] - p0['y']), 1), p0['height'], prima != b.get_attribute('aria-pressed')]
        controlla(all(v[0] <= 0.5 and v[1] >= 44 and v[2] for v in mosse.values()), 'telefono: i tasti premuti restano fermi e si accendono', mosse)
        f0 = tel.evaluate('TR.f')
        tel.wait_for_timeout(600)
        controlla(tel.evaluate('TR.f') > f0, 'telefono: la sonda si muove da sola')
        tel.screenshot(path=str(FOTO / 'lagrange-telefono.png'))
        tel.goto('about:blank')
        tel.goto(URL + 'index.html#sonda-JWST-orbita')
        tel.wait_for_selector('a[href*="lagrange.html"][href*="sv=JWST"]', state='attached')
        href = tel.get_attribute('a[href*="lagrange.html"][href*="sv=JWST"]', 'href')
        ctx.close()
        ctx = contesto(br, URL, viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, locale='en-GB', service_workers='block')
        en = osserva(ctx.new_page(), URL, problemi)
        en.set_default_timeout(TEMPO_MAX_MS)
        en.goto(URL + href)
        en.wait_for_function('typeof HA!=="undefined" && HA.V && document.querySelector(".conf")')
        controlla(en.input_value('#sv') == 'JWST' and en.input_value('#pt') == '2', 'dal Cielo si arriva su Webb', href)
        testo = en.inner_text('body')
        for m in ['tra', 'pun', 'info']:
            en.evaluate('m=>document.querySelector(`#seg [data-m=${m}]`).click()', m)
            en.wait_for_timeout(500)
            testo += en.inner_text('main')
        ital = sorted(set(re.findall(r'\b(orbita|punti|Terra|Luna|Sole|della|dalla|giorni|giro|sonda|quanto|sono|che|il|di|anni|ore)\b', testo)))
        controlla(not ital and 'Real and computed' in testo, 'inglese', ital or 'nessuna parola italiana')
        br.close()
finally:
    ferma_server(proc)
fine(R, problemi)
