#!/usr/bin/env python3
"""Prove di «Avvicinamento» e «Rientro» (volo.html) in un browser vero; la scheda «Lancio» ha la sua, prova_lancio.py.   Uso: python3 strumenti/prove/prova_volo.py [cartella del sito] [cartella delle immagini]

I numeri della pagina si confrontano con un calcolo rifatto qui da capo, senza una riga in comune:
1. le formule di Clohessy e Wiltshire contro l'esponenziale della matrice del sistema lineare; il moto «esatto» contro due corpi integrati in assi fermi;
2. il viaggio fino all'attracco: ogni tappa senza motori ripartita dal suo stato iniziale e integrata in assi fermi, le due accensioni di Hohmann, la durata, il piano di volo di Crew-5;
3. il rientro: caduta balistica e portanza fissa rifatte con un altro integratore (coordinate sferiche che girano con la Terra) e un'altra atmosfera standard 1976
   (integrata dall'equilibrio idrostatico): decelerazione, calore, tempi e punto di atterraggio;
4. i voli veri: Soyuz MS-05, Apollo 11, Stardust, Shuttle;
5. telefono (i tasti non si spostano), dati ricordati nell'indirizzo, avvisi, inglese.
Serve Playwright con Chromium e NumPy."""
import json, math, pathlib, re, sys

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


# ---------- 1 e 2: moto relativo ----------
MU, RT = 398600.4418, 6378.137


def esponenziale(A, t):
    """Matrice e^(A·t): serie di Taylor dopo aver diviso il tempo per 2^k."""
    k = max(0, int(math.ceil(math.log2(max(1e-12, np.abs(A * t).sum())))) + 4)
    M, T = np.eye(len(A)), np.eye(len(A))
    for i in range(1, 16):
        T = T @ (A * t / 2 ** k) / i
        M = M + T
    for _ in range(k):
        M = M @ M
    return M


def relativo(a, r, v, tempi):
    """Nave e Stazione integrate in assi fermi con la gravità di un corpo solo; torna le coordinate viste dalla Stazione (km) agli istanti chiesti."""
    n = math.sqrt(MU / a ** 3)
    th, rr = r[1] / a, a + r[0]
    vt = rr * (n + v[1] / a)
    s = np.array([rr * math.cos(th), rr * math.sin(th), r[2], v[0] * math.cos(th) - vt * math.sin(th), v[0] * math.sin(th) + vt * math.cos(th), v[2]])

    def f(q):
        return np.concatenate([q[3:], -MU * q[:3] / np.linalg.norm(q[:3]) ** 3])
    out, t, giri = [], 0.0, th
    for tt in tempi:
        N = max(1, int(math.ceil((tt - t) / 3)))
        h = (tt - t) / N
        for _ in range(N):
            k1 = f(s); k2 = f(s + h / 2 * k1); k3 = f(s + h / 2 * k2); k4 = f(s + h * k3)
            s = s + h / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
            t += h
            d = math.atan2(s[1], s[0]) - n * t - giri
            giri += math.atan2(math.sin(d), math.cos(d))
        out.append([math.hypot(s[0], s[1]) - a, a * giri, s[2]])
    return np.array(out)


# ---------- 3: rientro in coordinate sferiche che girano con la Terra (raggio, longitudine, latitudine, velocità, angolo, rotta) ----------
OM, J2, FL, REM, MUM, G0 = 7.2921159e-5, 1.08262668e-3, 1 / 298.257223563, 6378137.0, MU * 1e9, 9.80665


def atmosfera():
    """Standard 1976 integrata dall'equilibrio idrostatico, dalle temperature degli strati; sopra gli 86 km i valori pubblicati della tabella."""
    strati = [(0, 288.15, -6.5), (11, 216.65, 0), (20, 216.65, 1), (32, 228.65, 2.8), (47, 270.65, 0), (51, 270.65, -2.8), (71, 214.65, -2)]
    z = np.arange(0, 86000.0, 20.0)
    H = 6356766 * z / (6356766 + z) / 1000

    def T(h):
        s = [q for q in strati if q[0] <= h][-1]
        return s[1] + s[2] * (h - s[0])
    Te = np.array([T(h) for h in H])
    g_RT = G0 / (287.05287 * Te)
    lnp = math.log(101325) - np.concatenate([[0], np.cumsum(np.diff(H * 1000) * (g_RT[1:] + g_RT[:-1]) / 2)])
    rho = np.exp(lnp) / (287.05287 * Te)
    alto = [(86, 6.958e-6), (90, 3.416e-6), (95, 1.393e-6), (100, 5.604e-7), (105, 2.325e-7), (110, 9.708e-8), (115, 4.289e-8), (120, 2.222e-8), (130, 8.152e-9), (140, 3.831e-9), (150, 2.076e-9), (160, 1.233e-9), (180, 5.194e-10), (200, 2.541e-10), (250, 6.073e-11), (300, 1.916e-11), (350, 7.014e-12), (400, 2.803e-12), (450, 1.184e-12), (500, 5.215e-13)]
    zz = np.concatenate([z, [q[0] * 1000 for q in alto]])
    ln = np.log(np.concatenate([rho, [q[1] for q in alto]]))
    return lambda h: math.exp(float(np.interp(max(0.0, h), zz, ln)))


ARIA = atmosfera()


def quota(r, lat):
    """Quota sull'ellissoide WGS-84 e latitudine geodetica, per tentativi."""
    e2, p, z = FL * (2 - FL), r * math.cos(lat), r * math.sin(lat)
    f = math.atan2(z, p * (1 - e2))
    for _ in range(6):
        N = REM / math.sqrt(1 - e2 * math.sin(f) ** 2)
        h = p / math.cos(f) - N
        f = math.atan2(z, p * (1 - e2 * N / (N + h)))
    return h, f


def rientro(s, V):
    """s = posizione e velocità in assi fermi (m, m/s) al tempo zero. V = m, S, cd, ld (portanza/resistenza), su (parte della portanza rivolta in alto), fine (quota in m)."""
    x, y, z, u, v, w = s
    u, v = u + OM * y, v - OM * x                     # velocità rispetto all'aria
    r = math.sqrt(x * x + y * y + z * z); lon = math.atan2(y, x); lat = math.asin(z / r)
    su = (u * math.cos(lon) + v * math.sin(lon)) * math.cos(lat) + w * math.sin(lat)
    est = -u * math.sin(lon) + v * math.cos(lon)
    nord = -(u * math.cos(lon) + v * math.sin(lon)) * math.sin(lat) + w * math.cos(lat)
    W = math.sqrt(su * su + est * est + nord * nord)
    q = np.array([r, lon, lat, W, math.asin(su / W), math.atan2(est, nord)])
    B = V['S'] * V['cd'] / V['m']

    def f(q):
        r, lon, lat, W, g, k = q
        h = quota(r, lat)[0]
        D = 0.5 * ARIA(h) * W * W * B if h < 500e3 else 0.0
        L = D * V['ld'] * V['su']
        sl, cl, sg, cg, sk, ck = math.sin(lat), math.cos(lat), math.sin(g), math.cos(g), math.sin(k), math.cos(k)
        j = 1.5 * J2 * (REM / r) ** 2
        gr = MUM / r ** 2 * (1 - j * (3 * sl * sl - 1)); gn = -MUM / r ** 2 * j * 2 * sl * cl          # gravità verso il centro e verso nord
        dW = -D - gr * sg + gn * cg * ck + OM * OM * r * cl * (sg * cl - cg * ck * sl)
        dg = (L + (W * W / r - gr) * cg - gn * sg * ck + 2 * OM * W * cl * sk + OM * OM * r * cl * (cg * cl + sg * ck * sl)) / W
        dk = (W * W / r * cg * sk * math.tan(lat) - gn * sk / cg - 2 * OM * W * (math.tan(g) * cl * ck - sl) + OM * OM * r / cg * sk * sl * cl) / W
        return np.array([W * sg, W * cg * sk / (r * cl), W * cg * ck / r, dW, dg, dk]), D, h
    t, best, Q, qp = 0.0, {'g': 0}, 0.0, None
    while t < 30000:
        k1, D, h = f(q)
        if h <= V['fine']:
            break
        g = D * math.hypot(1, V['ld']) / G0                 # con l'assetto inclinato la portanza c'è tutta, solo che spinge anche di lato
        c = 1.7415e-8 * math.sqrt(ARIA(h) / V['rn']) * q[3] ** 3 if h < 500e3 else 0.0
        if g > best['g']:
            best.update(g=g, gh=h, gt=t)
        if c > best.get('q', 0):
            best['q'] = c
        if 'ei' not in best and h < 121920:
            best['ei'] = t
        dt = 10.0 if h > 200e3 else 2.0 if h > 125e3 else 0.4
        k2 = f(q + dt / 2 * k1)[0]; k3 = f(q + dt / 2 * k2)[0]; k4 = f(q + dt * k3)[0]
        q = q + dt / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
        if qp is not None:
            Q += (c + qp) / 2 * dt
        qp = c
        t += dt
    best.update(t=t, lat=math.degrees(quota(q[0], q[2])[1]), lon=math.degrees(q[1]), Q=Q, v=q[3])
    return best


def dist(a, b):
    f, g = math.radians(a[0]), math.radians(b[0])
    return 6371 * math.acos(min(1, math.sin(f) * math.sin(g) + math.cos(f) * math.cos(g) * math.cos(math.radians(a[1] - b[1]))))


porta, proc = avvia_server(SITO, 8788)
URL = f'http://localhost:{porta}/'
try:
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=ARGOMENTI_CHROMIUM)
        ctx = contesto(br, URL, viewport={'width': 1280, 'height': 900}, locale='it-IT', service_workers='block')
        pc = ctx.new_page()
        osserva(pc, URL, problemi)
        esiti = []
        pc.on('console', lambda m: esiti.append(m.text) if m.text.startswith('selfTest') else None)
        pc.goto(URL + 'volo.html?test#m=avv', wait_until='load', timeout=TEMPO_MAX_MS)
        pc.wait_for_function('typeof AV !== "undefined" && AV.S', timeout=TEMPO_MAX_MS)
        for _ in range(60):
            if any('passaggi confrontati' not in e for e in esiti):      # quella riga conta soltanto; il giudizio è nell'altra
                break
            pc.wait_for_timeout(250)
        controlla([e for e in esiti if 'passaggi confrontati' not in e] == ['selfTest ALL OK'], 'prova interna della pagina', esiti)

        def scrivi(campi, segno):
            """Cambia i campi come una persona e aspetta che il risultato sia quello nuovo."""
            pc.evaluate('window.__prima = %s' % segno)
            pc.evaluate('''o=>{ for (const [k,v] of Object.entries(o)) { const e=document.getElementById(k); e.value=v; e.dispatchEvent(new Event('input',{bubbles:true})); e.dispatchEvent(new Event('change',{bubbles:true})); } }''', campi)
            pc.wait_for_function('%s && %s !== window.__prima' % (segno, segno), timeout=TEMPO_MAX_MS)

        # ---- 1. le formule
        a = RT + 418
        n = math.sqrt(MU / a ** 3)
        A = np.zeros((6, 6)); A[0:3, 3:6] = np.eye(3); A[3, 0] = 3 * n * n; A[3, 4] = 2 * n; A[4, 3] = -2 * n; A[5, 2] = -n * n
        peggio = 0
        for s0, t in [([-2.5, -7, 0.3, 1e-4, 3e-4, -2e-4], 1500), ([0.2, 5, -1, -3e-4, 1e-4, 5e-4], 5000), ([-0.4, 0, 0, 0, 1e-3, 0], 9000)]:
            q = np.array(pc.evaluate('([n,r,v,t])=>CW.va(n,r,v,t).flat()', [n, s0[:3], s0[3:], t]))
            peggio = max(peggio, float(np.abs((esponenziale(A, t) @ np.array(s0) - q)[:3]).max() * 1e3))
        controlla(peggio < 1e-3, 'Clohessy e Wiltshire contro la matrice esponenziale', '%.1e m' % peggio)
        v = pc.evaluate('([n,r,q,t])=>CW.serve(n,r,q,t)', [n, [-2.5, -7, 0.3], [0, -0.2, 0], 2000])
        arr = esponenziale(A, 2000) @ np.array([-2.5, -7, 0.3] + v)
        controlla(np.abs(arr[:3] - [0, -0.2, 0]).max() < 1e-6, 'due accensioni: arriva dove deve', '%.1e m' % (np.abs(arr[:3] - [0, -0.2, 0]).max() * 1e3))
        q = np.array(pc.evaluate('([a,r,v,t])=>CW.esatto(a,r,v,t,40).P', [a, [0.1, -1, 0.2], [1e-4, 8e-4, -3e-4], 14000]))
        m = relativo(a, [0.1, -1, 0.2], [1e-4, 8e-4, -3e-4], q[1:, 0])
        controlla(np.abs(m - q[1:, 1:]).max() * 1e3 < 0.05, 'il moto esatto contro due corpi in assi fermi', '%.1e m in 2 giri e mezzo' % (np.abs(m - q[1:, 1:]).max() * 1e3))

        # ---- 2. dal primo giro all'attracco
        for nave, porte in [('dragon', 'd'), ('soyuz', 's'), ('progress', 'i'), ('cygnus', 's')]:
            if nave != 'dragon':
                scrivi({'na': nave}, 'AV.S.T')
            M = pc.evaluate('({a:AV.S.a,n:AV.S.n,T:AV.S.T,psi:AV.S.psi,porta:AV.S.porta,dv:[AV.S.dv1,AV.S.dv2,AV.S.dv],E:AV.S.E,F:AV.S.F.map(q=>({nome:q.nome,T:q.t1-q.t0,forza:!!q.forza,da:q.f(0),a:q.f(q.t1-q.t0)}))})')
            scarti = {}
            for f in M['F']:
                if f['forza'] or f['T'] < 1:
                    continue
                e = relativo(M['a'], f['da'][0], f['da'][1], [f['T']])[0]
                scarti[f['nome']] = float(np.linalg.norm(e - np.array(f['a'][0])) * 1e3)
            vicine = max(v for k, v in scarti.items() if k in ('avv', 'gir'))
            esatte = max(v for k, v in scarti.items() if k not in ('avv', 'gir'))
            controlla(M['porta'] == porte and esatte < 1.5 and vicine < 40, nave + ': tappe senza motori contro due corpi, m', {k: round(v, 2) for k, v in scarti.items()})
        scrivi({'na': 'dragon'}, 'AV.S.T')
        r1, r2 = RT + 200, RT + 415.5
        h1 = math.sqrt(MU / r1) * (math.sqrt(2 * r2 / (r1 + r2)) - 1); h2 = math.sqrt(MU / r2) * (1 - math.sqrt(2 * r1 / (r1 + r2)))
        d = pc.evaluate('[AV.S.dv1,AV.S.dv2]')
        controlla(abs(d[0] - h1) < 1e-7 and abs(d[1] - h2) < 1e-7, 'salita di Hohmann, m/s', [round(x * 1e3, 2) for x in d])
        av = pc.evaluate('({d:AV.S.E.find(e=>e.nome==="avv").d,dt:AV.S.F.find(q=>q.nome==="avv").t1-AV.S.F.find(q=>q.nome==="avv").t0,T:AV.S.T})')
        controlla(abs(av['d'] - 7.5) < 0.3 and abs(av['dt'] / 60 - 45) < 2 and abs(av['T'] / 3600 + 9 / 60 - 29) < 0.2, 'piano di volo di Crew-5: 7,5 km, 45 minuti, 29 ore', [round(av['d'], 2), round(av['dt'] / 60, 1), round(av['T'] / 3600 + 9 / 60, 2)])
        # la durata cresce di 1/(n1 − n2) per ogni grado di anticipo della Stazione, e sotto l'angolo minimo serve un giro intero
        T0 = av['T']
        scrivi({'fs': '100'}, 'AV.S.T')
        rate = math.sqrt(MU / r1 ** 3) - n
        controlla(abs(T0 - pc.evaluate('AV.S.T') - math.radians(176) / rate) < 1, 'durata e angolo della Stazione')
        scrivi({'fs': '3'}, 'AV.S.T')
        controlla('giro intero' in pc.inner_text('#msgA') and pc.evaluate('AV.S.T') / 3600 > 30, 'appuntamento perso: lo dice e aspetta un giro', '%.1f ore' % (pc.evaluate('AV.S.T') / 3600))
        # spinta in avanti: resta indietro di 3·T·Δv
        scrivi({'mo': 'spi'}, 'AV.S.T')
        testo = pc.inner_text('#outA')
        controlla(re.search(r'8,4\s*km', testo) and "all'indietro" in testo, 'una spinta in avanti fa restare indietro', re.sub(r'\s+', ' ', testo)[:80])
        scrivi({'mo': 'tap'}, 'AV.S.T')
        q = pc.evaluate('({v:AV.S.P.map(p=>p.slice(1)),T:AV.S.T,s:AV.S.stato(0).s})')
        e = relativo(a, q['s'][0], q['s'][1], [q['T']])[0]
        controlla(np.linalg.norm(e - [0, 0.2, 0]) * 1e3 < 0.5, 'da un punto a un altro, contro due corpi', '%.2f m' % (np.linalg.norm(e - [0, 0.2, 0]) * 1e3))
        pc.screenshot(path=str(FOTO / 'volo-tappa.png'))

        # ---- 3. il rientro
        pc.click('#seg [data-m=rie]')
        pc.wait_for_function('RI.S && RI.S.R', timeout=TEMPO_MAX_MS)
        Q = 'RI.S&&RI.S.R.t'
        dati = '({s:[RI.S.P[0].x,RI.S.P[0].y,RI.S.P[0].z],R:{g:RI.S.R.g,gh:RI.S.R.gh,gt:RI.S.R.gt,t:RI.S.R.t,q:RI.S.R.q,qr:RI.S.R.qr,Q:RI.S.R.Q,v:RI.S.R.v,ei:RI.S.R.ei.t},V:{m:RI.S.V.m,S:RI.S.V.S,cd:RI.S.V.cd,ld:RI.S.V.ld,su:RI.S.V.su==null?1:RI.S.V.su,rn:RI.S.V.rn,fine:RI.S.V.fine},fin:RI.S.fin.map(x=>x*180/Math.PI),lu:LUOGHI[document.getElementById("lu").value].slice(1)})'
        
        def confronta(nome, tg=0.02, km=12):
            """Dallo stato della pagina a 122 km, la stessa discesa con l'altro integratore."""
            D = pc.evaluate(dati)
            s = pc.evaluate('RI.S.R.ei.s'); t0 = D['R']['ei']
            c, z = math.cos(OM * t0), math.sin(OM * t0)            # riporto gli assi al meridiano di Greenwich dell'istante d'ingresso
            s = [s[0] * c + s[1] * z, -s[0] * z + s[1] * c, s[2], s[3] * c + s[4] * z, -s[3] * z + s[4] * c, s[5]]
            m = rientro(s, D['V']); p = D['R']
            ok = abs(m['g'] / p['g'] - 1) < tg and abs(m['gh'] - p['gh']) < 700 and abs(m['t'] - (p['t'] - t0)) < 4 and dist((m['lat'], m['lon']), D['fin']) < km and abs(m['q'] / (p['q'] - p['qr']) - 1) < 0.03
            controlla(ok, nome + ': discesa rifatta', 'g %.2f (%.2f), quota %.1f km (%.1f), %.0f s (%.0f), calore %.0f (%.0f), atterra a %.1f km' % (p['g'], m['g'], p['gh'] / 1e3, m['gh'] / 1e3, p['t'] - t0, m['t'], p['q'] - p['qr'], m['q'], dist((m['lat'], m['lon']), D['fin'])))
            controlla(dist(D['fin'], D['lu']) < 1, nome + ': arriva sul luogo scelto', '%.2f km' % dist(D['fin'], D['lu']))
            return D
        scrivi({'pp': 'n'}, Q)
        confronta('Soyuz balistica')
        g = pc.evaluate('RI.S.R.g')
        controlla(8 < g < 9, 'Soyuz balistica: 8–9 g come quelle vere', '%.2f g' % g)
        scrivi({'pp': 'f', 'su': '60'}, Q)
        confronta('Soyuz con la portanza al 60%')
        scrivi({'ve': 'stardust'}, Q)
        D = confronta('Stardust')
        controlla(abs(D['R']['g'] - 32.89) < 1.5 and abs(D['R']['t'] + 7 - 137.9) < 5, 'Stardust contro la NASA: 32,9 g', '%.1f g' % D['R']['g'])
        scrivi({'ve': 'mio', 'an': '80', 'vi': '9'}, Q)
        g = pc.evaluate('RI.S.R.g'); vr = pc.evaluate('RI.S.R.ei.vr'); gm = pc.evaluate('-RI.S.R.ei.gr')
        controlla(abs(g / (vr ** 2 * math.sin(gm) / (2 * math.e * 6300) / G0) - 1) < 0.15, 'ingresso ripido contro Allen ed Eggers', '%.0f g' % g)
        # ---- 4. voli veri, con la guida
        scrivi({'ve': 'soyuz'}, Q)
        D = pc.evaluate(dati); terra = pc.evaluate('(RI.S.R.t+RIE.paracadute(...VEI.soyuz.p))/60')
        controlla(abs(terra + 140 / 60 - 53.5) < 1.2 and 3 < D['R']['g'] < 4.5, 'Soyuz MS-05: 53 minuti e mezzo, 4,1 g', [round(terra + 140 / 60, 1), round(D['R']['g'], 2)])
        scrivi({'ve': 'apollo'}, Q)
        D = pc.evaluate(dati)
        controlla(abs(D['R']['g'] - 6.56) < 0.6 and 250 < D['R']['q'] < 420, 'Apollo 11: 6,56 g, 325 W/cm²', [round(D['R']['g'], 2), round(D['R']['q'])])
        scrivi({'ve': 'shuttle'}, Q)
        D = pc.evaluate(dati); T4 = (D['R']['q'] * 1e4 / 0.85 / 5.670374e-8) ** 0.25 - 273.15
        controlla(D['R']['g'] < 2 and abs(T4 - 1477) < 60, 'Shuttle: meno di 2 g, 1 477 °C', [round(D['R']['g'], 2), round(T4)])
        pc.wait_for_timeout(300)
        scuri = pc.evaluate('''()=>{const s=document.querySelectorAll('#chR1 svg path,#chR2 svg path,#chR3 svg path,#chR4 svg path');return [...s].every(p=>!/NaN/.test(p.getAttribute('d')))&&s.length}''')
        controlla(scuri == 5, 'quattro grafici disegnati', scuri)
        scrivi({'ve': 'apollo'}, Q)
        pc.evaluate('window.__prima=1'); pc.fill('#an', '4'); pc.wait_for_function('!RI.S', timeout=TEMPO_MAX_MS)
        controlla('Rimbalza' in pc.inner_text('#msgR') and pc.inner_text('#outR').strip() == '', 'troppo di striscio: rimbalza')
        pc.fill('#an', '6,48'); pc.wait_for_function('RI.S', timeout=TEMPO_MAX_MS)
        pc.select_option('#lu', 'kaz'); pc.wait_for_function('!RI.S', timeout=TEMPO_MAX_MS)
        controlla('inclinazione' in pc.inner_text('#msgR'), 'luogo troppo a nord per quell\'inclinazione', pc.inner_text('#msgR')[:90])
        pc.select_option('#lu', 'pac'); pc.wait_for_function('RI.S', timeout=TEMPO_MAX_MS)
        pc.wait_for_timeout(700)
        pc.screenshot(path=str(FOTO / 'volo-rientro.png'))
        ind = pc.evaluate('location.href')
        ctx.close()

        # ---- 5. telefono, dati nell'indirizzo, inglese
        ctx = contesto(br, URL, viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, locale='it-IT', service_workers='block')
        tel = ctx.new_page()
        osserva(tel, URL, problemi)
        tel.goto(ind, wait_until='load', timeout=TEMPO_MAX_MS)
        tel.wait_for_function('typeof RI !== "undefined" && RI.S && RI.S.R', timeout=TEMPO_MAX_MS)
        controlla(tel.input_value('#ve') == 'apollo' and tel.input_value('#lu') == 'pac', 'l\'indirizzo riporta gli stessi dati')
        mosse = {}
        for scheda, tasti in [('rie', ['rv', 'plR']), ('avv', ['off', 'plA'])]:
            tel.tap('#seg [data-m=%s]' % scheda)
            tel.wait_for_timeout(500)
            for i in tasti:
                b = tel.locator('#' + i)
                p0, prima = b.bounding_box(), b.get_attribute('aria-pressed')
                b.tap()
                tel.wait_for_timeout(350)
                p1 = b.bounding_box()
                mosse[i] = [max(abs(p0[k] - p1[k]) for k in ('x', 'y')), min(p0['height'], p1['height']), b.get_attribute('aria-pressed') != prima]
        controlla(all(v[0] <= 0.5 and v[1] >= 44 and v[2] for v in mosse.values()), 'telefono: i tasti premuti restano fermi e si accendono', mosse)
        f0 = tel.evaluate('AV.f')
        tel.wait_for_timeout(900)
        controlla(tel.evaluate('AV.f') > f0, 'telefono: la nave si muove da sola')
        tel.evaluate('suonaA(false)')
        for f, d in [(0.0, 'Terra'), (0.6, 'arrivo'), (1.0, 'attracco')]:
            tel.evaluate('f=>{const e=document.getElementById("tA");e.value=f*1000;e.dispatchEvent(new Event("input",{bubbles:true}))}', f)
            tel.wait_for_timeout(200)
            tel.screenshot(path=str(FOTO / ('volo-%s.png' % d)))
        largo = tel.evaluate('document.documentElement.scrollWidth-innerWidth')
        controlla(largo <= 0, 'telefono: niente scorre di lato', largo)
        ctx.close()
        ctx = contesto(br, URL, viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, locale='en-GB', service_workers='block')
        en = ctx.new_page()
        osserva(en, URL, problemi)
        en.goto(URL + 'volo.html#m=avv', wait_until='load', timeout=TEMPO_MAX_MS)
        en.wait_for_function('typeof AV !== "undefined" && AV.S', timeout=TEMPO_MAX_MS)
        testo = ''
        for m in ['avv', 'rie', 'info']:
            en.evaluate('m=>document.querySelector(`#seg [data-m=${m}]`).click()', m)
            en.wait_for_timeout(900)
            testo += en.inner_text('main') + '\n'
        for m in ['spi', 'tap']:
            en.evaluate('m=>{document.querySelector("#seg [data-m=avv]").click();const e=document.getElementById("mo");e.value=m;e.dispatchEvent(new Event("change",{bubbles:true}))}', m)
            en.wait_for_timeout(500)
            testo += en.inner_text('main') + '\n'
        ital = sorted(set(re.findall(r'\b(della|delle|dello|degli|rientro|giro|quota|Stazione|nave|percorso|dopo|sotto|sopra|velocità|frenata|calore|perché|serve|con|una|per)\b', testo)))
        guasti = re.findall(r'NaN|undefined|Infinity', testo)
        controlla(not ital and not guasti and 'Peak deceleration' in testo and 'Total Δv' in testo, 'inglese', ital or guasti or 'nessuna parola italiana')
        ctx.close()
        br.close()
finally:
    ferma_server(proc)

fine(R, problemi)
