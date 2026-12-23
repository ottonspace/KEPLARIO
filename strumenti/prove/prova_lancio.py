#!/usr/bin/env python3
"""Prove della scheda «Lancio» di volo.html in un browser vero.   Uso: python3 strumenti/prove/prova_lancio.py [cartella del sito] [cartella delle immagini]

1. Gli otto razzi rifatti qui da capo, senza una riga in comune con la pagina: assi che girano con la Terra (la pagina usa assi fermi), forza centrifuga e di Coriolis,
   gravità dal potenziale, atmosfera standard 1976 scritta a strati, passi corti e uguali. Alla pagina si chiede solo la rotta (azimut, piega, guida);
   arrivo in orbita, propellente avanzato, tappe, pressione e accelerazione massime devono tornare.
2. L'orbita raggiunta è quella chiesta: punto più basso, più alto e inclinazione dallo stato finale.
3. La rotta è davvero la migliore: con pieghe un po' diverse avanza meno propellente. Il carico più grande non dipende dal carico da cui si parte.
4. I voli veri: Apollo 11 (tempi, quote, propellente, dove ricadono i primi due stadi), i manuali di Soyuz e Vega-C, i carichi dichiarati.
5. La pagina: razzo cambiato a mano, avvisi, collegamento, telefono, inglese.
Serve Playwright con Chromium."""
import json, math, pathlib, re, sys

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


# ---------- 1: la salita in assi che girano con la Terra; metri, chili, secondi ----------
GM, RE, J2, OM, FL, G0 = 3.986004418e14, 6378137.0, 1.0826298e-3, 7.292115e-5, 1 / 298.257223563, 9.80665
E2 = FL * (2 - FL)
# U.S. Standard Atmosphere 1976: base degli strati in quota geopotenziale (km), temperatura e gradiente; sopra gli 86 km densità dalla tabella pubblicata
STRATI = [(0, 288.15, -6.5), (11, 216.65, 0), (20, 216.65, 1), (32, 228.65, 2.8), (47, 270.65, 0), (51, 270.65, -2.8), (71, 214.65, -2.0), (84.852, 186.946, 0)]
ALTE = [(86, 6.958e-6), (90, 3.416e-6), (95, 1.393e-6), (100, 5.604e-7), (105, 2.325e-7), (110, 9.708e-8), (115, 4.289e-8), (120, 2.222e-8), (125, 1.291e-8), (130, 8.152e-9), (140, 3.831e-9), (150, 2.076e-9), (160, 1.233e-9), (180, 5.194e-10), (200, 2.541e-10), (250, 6.073e-11), (300, 1.916e-11), (400, 2.803e-12), (500, 5.215e-13), (1000, 3.561e-15)]
GMR = 34.163195
PB = [101325.0]
for (h0, t0, l0), (h1, _, _) in zip(STRATI, STRATI[1:]):
    PB.append(PB[-1] * ((t0 / (t0 + l0 * (h1 - h0))) ** (GMR / l0) if l0 else math.exp(-GMR * (h1 - h0) / t0)))


def aria(h):
    """densità, velocità del suono, pressione alla quota geometrica h in metri"""
    z = max(0.0, h) / 1e3
    if z < 86:
        g = 6356.766 * z / (6356.766 + z)
        k = 0
        while k < 6 and g >= STRATI[k + 1][0]:
            k += 1
        h0, t0, l0 = STRATI[k]
        T = t0 + l0 * (g - h0)
        p = PB[k] * ((t0 / T) ** (GMR / l0) if l0 else math.exp(-GMR * (g - h0) / t0))
        return p / (287.05287 * T), math.sqrt(1.4 * 287.05287 * T), p
    if z >= 1000:
        return 0.0, 274.1, 0.0
    k = 0
    while z >= ALTE[k + 1][0]:
        k += 1
    (a, ra), (b, rb) = ALTE[k], ALTE[k + 1]
    return ra * (rb / ra) ** ((z - a) / (b - a)), 274.1, 0.0


def quota(x, y, z):
    """quota sull'ellissoide, con la latitudine trovata per tentativi"""
    p = math.hypot(x, y)
    la = math.atan2(z, p * (1 - E2))
    for _ in range(3):
        n = RE / math.sqrt(1 - E2 * math.sin(la) ** 2)
        la = math.atan2(z + E2 * n * math.sin(la), p)
    n = RE / math.sqrt(1 - E2 * math.sin(la) ** 2)
    return p * math.cos(la) + z * math.sin(la) - RE * RE / n


MACH = [(0, .30), (.6, .28), (.85, .32), (1, .46), (1.15, .53), (1.4, .48), (2, .36), (3, .27), (4, .23), (5, .21), (8, .20)]


def tratti(P, x):
    """linea spezzata; dove due punti hanno la stessa ascissa vale il secondo"""
    if x >= P[-1][0]:
        return P[-1][1]
    k = len(P) - 2
    while k > 0 and x < P[k][0]:
        k -= 1
    (a, u), (b, v) = P[k][:2], P[k + 1][:2]
    return u + (x - a) / (b - a) * (v - u) if b > a else v


def dura(q):
    c = q.get('cu') or [[0, 1], [1, 1]]
    return q['mp'] * q['Is'] * G0 / (q['F'] * sum((b[0] - a[0]) * (a[1] + b[1]) / 2 for a, b in zip(c, c[1:])))


def sali(V, P, az, ki, a, b, vT, dt=0.05):
    st, fi, S, la = V['st'], V.get('fi'), math.pi / 4 * V['d'] ** 2, V['lat']
    n0 = RE / math.sqrt(1 - E2 * math.sin(la) ** 2)
    x, y, z = n0 * math.cos(la), 0.0, n0 * (1 - E2) * math.sin(la)
    su, nord, est = (math.cos(la), 0.0, math.sin(la)), (-math.sin(la), 0.0, math.cos(la)), (0.0, 1.0, 0.0)
    av = [math.cos(az) * nord[k] + math.sin(az) * est[k] for k in range(3)]                   # avanti: l'orizzontale nella direzione del lancio
    TS, TB = [dura(q) for q in st], dura(fi) if fi else 0
    i, mp, mb, og, fase, tb, tG, acceso, ta, att, stacca = 0, st[0]['mp'], fi['mp'] if fi else 0, V.get('og') or 0, 0, 0, 0, True, 0.0, 0.0, False
    m = P + og + sum(q['mp'] + q['ms'] for q in st) + (fi['n'] * (fi['mp'] + fi['ms']) if fi else 0)
    s, t, E, qm, am = [x, y, z, 0.0, 0.0, 0.0], 0.0, [], 0.0, 0.0
    lim = V['g'] * G0 if V.get('g') else 1e9

    def spinta(tt):
        Fv = Ae = ms = mB = 0.0
        if acceso:
            q = st[i]
            e = tratti(q['cu'], (tt - ta) / TS[i]) if q.get('cu') else 1.0
            Fv = q['F'] * e
            ms = Fv / (q['Is'] * G0)
            if q.get('F0'):
                Ae = (q['F'] - q['F0']) / 101325 * (e if q.get('liq') else min(1, 20 * e))
        if mb > 0:
            e = tratti(fi['cu'], tt / TB) if fi.get('cu') else 1.0
            Fv += fi['n'] * fi['F'] * e
            mB = fi['F'] * e / (fi['Is'] * G0)
            Ae += fi['n'] * (fi['F'] - fi['F0']) / 101325 * min(1, 20 * e)
        return Fv, Ae, ms, mB

    def accelera(tt, q, mm, sp):
        x, y, z, u, v, w = q
        r = math.sqrt(x * x + y * y + z * z)
        # gravità: derivata del potenziale GM/r·(1 − J2·(RE/r)²·(3·sen²φ − 1)/2)
        k, sf = J2 * (RE / r) ** 2, z / r
        gr = -GM / r ** 2 * (1 - 1.5 * k * (3 * sf * sf - 1))                                 # lungo il raggio
        gt = -3 * GM / r ** 2 * k * sf                                                        # lungo l'asse dei poli, il resto del gradiente
        ax = gr * x / r + gt * (-sf * x / r) + OM * OM * x + 2 * OM * v
        ay = gr * y / r + gt * (-sf * y / r) + OM * OM * y - 2 * OM * u
        aw = gr * z / r + gt * (1 - sf * sf)
        W = math.sqrt(u * u + v * v + w * w)
        h = quota(x, y, z)
        ro, c, p = aria(h)
        pd = ro * W * W / 2
        D = pd * S * tratti(MACH, W / c) / mm
        Fv, Ae, _, _ = sp
        T = max(0.0, Fv - p * Ae) / mm
        ridotta = min(1.0, lim / T) if T > 0 else 1.0
        T *= ridotta
        if fase == 0:
            d = su
        elif fase == 1:
            al = min(ki, (tt - tb) * math.pi / 180)
            d = [math.cos(al) * su[k] + math.sin(al) * av[k] for k in range(3)]
        elif fase == 2:
            al = math.atan2(u * av[0] + v * av[1] + w * av[2], u * su[0] + v * su[1] + w * su[2])
            d = [math.cos(al) * su[k] + math.sin(al) * av[k] for k in range(3)]
        else:
            U, Z = u - OM * y, v + OM * x                                                     # velocità di chi guarda da fermo
            f = (x * U + y * Z + z * w) / (r * r)
            o = [U - f * x, Z - f * y, w - f * z]
            n = math.sqrt(o[0] ** 2 + o[1] ** 2 + o[2] ** 2)
            g = math.atan(a + b * (tt - tG))
            d = [math.cos(g) * o[k] / n + math.sin(g) * (x, y, z)[k] / r for k in range(3)]
        f = D / W if W > 1e-9 else 0.0
        return (u, v, w, ax + T * d[0] - f * u, ay + T * d[1] - f * v, aw + T * d[2] - f * w), pd, T, h, W, ridotta

    def inclina(s):
        a, b = s[3] * av[0] + s[4] * av[1] + s[5] * av[2], s[3] * su[0] + s[4] * su[1] + s[5] * su[2]
        return math.atan2(a, b)

    def segna(n, k=None):
        E.append((n, i if k is None else k, t, quota(*s[:3]), math.sqrt(s[3] ** 2 + s[4] ** 2 + s[5] ** 2)))
    for _ in range(200000):
        W = math.sqrt(s[3] ** 2 + s[4] ** 2 + s[5] ** 2)
        h = quota(*s[:3])
        if fase == 0 and h >= 120 - 1e-6:
            fase, tb = 1, t
        if fase == 1 and (t - tb) * math.pi / 180 >= ki - 1e-7 and inclina(s) >= ki - 1e-9:
            fase = 2
        if og and (t >= V['tog'] if V.get('tog') else t > 60 and aria(h)[0] * W ** 3 / 2 < 1136):
            m -= og
            og = 0
            segna('ogiva')
        if fi and mb <= 0 and not any(e[0] == 'fianchi' for e in E):
            segna('fianchi')
            m -= fi['n'] * fi['ms']
        if acceso and i < len(st) - 1 and (t - ta >= TS[i] - 1e-9 if st[i].get('cu') else mp <= (st[i].get('tieni') or 0) + 1e-9):
            segna('spegne')
            acceso, stacca, att = False, True, st[i].get('coda') or 0
        if not acceso and att <= 1e-9:
            if stacca:
                segna('stacca')
                m -= st[i]['ms'] + mp
                i += 1
                mp, stacca, att = st[i]['mp'], False, st[i - 1].get('attesa') or 0
            if att <= 1e-9:
                acceso, ta = True, t
        if fase == 2 and (i > 0 or (fi and any(e[0] == 'fianchi' for e in E))):
            fase, tG = 3, t
        sp = spinta(t + 1e-9)
        k1, pd, T, _, _, rid = accelera(t, s, m, sp)
        qm, am = max(qm, pd), max(am, T)
        dm = (sp[2] + (fi['n'] * sp[3] if fi else 0)) * rid
        # il passo: corto nell'aria, e mai oltre la fine di un propellente, di un'attesa o di un pezzo della curva di spinta
        H = dt if fase < 3 else 2 * dt
        if fase == 1 and (t - tb) * math.pi / 180 < ki:
            H = min(H, max(1e-7, tb + ki * 180 / math.pi - t))
        if not acceso:
            H = min(H, att)
        elif st[i].get('cu'):
            H = min([H] + [ta + c[0] * TS[i] - t for c in st[i]['cu'] if ta + c[0] * TS[i] - t > 1e-9])
        elif i < len(st) - 1:
            H = min(H, max(1e-6, (mp - (st[i].get('tieni') or 0)) / (sp[2] * rid)))
        if mb > 0:
            H = min([H] + [c[0] * TB - t for c in fi['cu'] if c[0] * TB - t > 1e-9]) if fi.get('cu') else min(H, max(1e-6, mb / (sp[3] * rid)))

        def passo(H):
            q = spinta(t + H / 2)                                                             # la spinta a metà del passo
            f = lambda c, k: [s[j] + c * k[j] for j in range(6)]
            k1 = accelera(t, s, m, q)[0]
            k2 = accelera(t + H / 2, f(H / 2, k1), m - dm * H / 2, q)[0]
            k3 = accelera(t + H / 2, f(H / 2, k2), m - dm * H / 2, q)[0]
            k4 = accelera(t + H, f(H, k3), m - dm * H, q)[0]
            return [s[j] + H / 6 * (k1[j] + 2 * k2[j] + 2 * k3[j] + k4[j]) for j in range(6)], q
        w, q = passo(H)
        # l'istante in cui comincia a piegarsi e quello in cui ha finito si cercano dentro il passo: un ritardo di un ventesimo di secondo cambia tutta la strada
        oltre = (lambda w: quota(*w[:3]) >= 120) if fase == 0 else (lambda w: inclina(w) >= ki) if fase == 1 and (t - tb) * math.pi / 180 >= ki - 1e-7 else None
        if oltre and oltre(w):
            lo, hi = 0.0, H
            for _ in range(36):
                H = (lo + hi) / 2
                lo, hi = (lo, H) if oltre(passo(H)[0]) else (H, hi)
            H = hi
            w, q = passo(H)
        dm = (q[2] + (fi['n'] * q[3] if fi else 0)) * rid
        ferma = lambda w: math.sqrt((w[3] - OM * w[1]) ** 2 + (w[4] + OM * w[0]) ** 2 + w[5] ** 2)
        basta = i == len(st) - 1 and fase == 3 and acceso and ferma(w) >= vT
        if basta:
            lo, hi = 0.0, H
            for _ in range(40):
                H = (lo + hi) / 2
                w, q = passo(H)
                if ferma(w) < vT:
                    lo = H
                else:
                    hi = H
        s, t, m = w, t + H, m - dm * H
        if acceso:
            mp -= q[2] * rid * H
        else:
            att -= H
        if mb > 0:
            mb -= q[3] * rid * H
            if mb < 1e-6 * fi['mp'] or (fi.get('cu') and t >= TB - 1e-6):
                mb = 0
        if basta or h < -100 or t > 5000:
            break
    x, y, z, u, v, w = s
    U, Z = u - OM * y, v + OM * x
    r = math.sqrt(x * x + y * y + z * z)
    return {'t': t, 'r': r, 'vr': (x * U + y * Z + z * w) / r, 'v': math.sqrt(u * u + v * v + w * w), 'resta': mp, 'm': m, 'qm': qm, 'g': am / G0, 'E': E, 's': (x, y, z, U, Z, w)}


def orbita(s):
    """punto più basso e più alto (km sopra il raggio dell'equatore) e inclinazione (gradi), da posizione e velocità in assi fermi"""
    x, y, z, u, v, w = s
    r, V2 = math.sqrt(x * x + y * y + z * z), u * u + v * v + w * w
    h = (y * w - z * v, z * u - x * w, x * v - y * u)
    H = math.sqrt(sum(k * k for k in h))
    en = V2 / 2 - GM / r
    A = -GM / (2 * en)
    e = math.sqrt(max(0, 1 + 2 * en * H * H / GM ** 2))
    return (A * (1 - e) - RE) / 1e3, (A * (1 + e) - RE) / 1e3, math.degrees(math.acos(h[2] / H))


ROTTA = '''()=>{ const S=LA.S; return { V:S.V, P:S.P, az:S.m.az, ki:S.m.ki, a:S.m.a, b:S.m.b, vT:S.B.v, hp:S.B.hp, ha:S.B.ha, hi:S.B.hi, i:S.B.i/D2R, dv:S.B.dv, m:S.m.m, max:S.max, t:S.q.t, r:S.q.r, vr:S.q.vr, v:S.q.v, resta:S.q.resta, qm:S.q.qm, g:S.q.am/9.80665, L:S.q.L,
  E:S.q.E.map(e=>[e.n,e.i,e.t,e.h,e.v]), giu:S.giu.map(g=>[g.nome,g.km,g.t1]) }; }'''

porta, proc = avvia_server(SITO, 8791)
URL = f'http://localhost:{porta}/'
try:
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=ARGOMENTI_CHROMIUM)
        ctx = contesto(br, URL, viewport={'width': 1280, 'height': 900}, locale='it-IT', service_workers='block')
        pc = ctx.new_page()
        osserva(pc, URL, problemi)
        pronta = 'typeof LA !== "undefined" && LA.S && LA.S.max != null'
        voli = {}
        for k in ['f9r', 'f9e', 'soy', 'a62', 'a64', 'vega', 'sls', 'sat']:
            pc.goto('about:blank')
            pc.goto(URL + 'volo.html#m=lan&ra=' + k, wait_until='load', timeout=TEMPO_MAX_MS)
            pc.wait_for_function(pronta, timeout=TEMPO_MAX_MS)
            q = voli[k] = pc.evaluate(ROTTA)
            io = sali(q['V'], q['P'], q['az'], q['ki'], q['a'], q['b'], q['vT'])
            d = {'secondi': io['t'] - q['t'], 'quota, m': io['r'] - q['r'], 'in su, m/s': io['vr'] - q['vr'], 'propellente, kg': io['resta'] - q['resta'], 'pressione': io['qm'] / q['qm'] - 1, 'g': io['g'] - q['g']}
            tappe = max(abs(e[2] - next(p for p in q['E'] if p[0] == e[0] and (e[0] in ('ogiva', 'fianchi') or p[1] == e[1]))[2]) for e in io['E'])
            limite = max(3, 2e-5 * q['V']['st'][-1]['mp'])                                    # Vega finisce con un motore da 2,45 kN: mezzo chilo di propellente è mezzo secondo
            controlla(abs(d['secondi']) < 1 and abs(d['quota, m']) < 400 and abs(d['in su, m/s']) < 0.6 and abs(d['propellente, kg']) < limite and abs(d['pressione']) < 0.003 and abs(d['g']) < 0.01 and tappe < 0.2,
                      k + ': la salita rifatta in assi che girano', '%s, tappe entro %.2f s' % ({n: round(v, 3) for n, v in d.items()}, tappe))
            # 2. l'orbita: dallo stato finale della pagina
            s = pc.evaluate('LA.S.q.s')
            hp, ha, inc = orbita(s[:6])
            if q['dv'] == 0:
                controlla(abs(hp - q['hp']) < 0.5 and abs(ha - q['ha']) < 1.5 and abs(inc - q['i']) < 0.002, k + ': l\'orbita chiesta', '%.1f × %.1f km, %.3f°' % (hp, ha, inc))
            else:
                controlla(abs(hp - q['hi']) < 0.5 and abs(ha - q['ha']) < 1.5 and abs(inc - q['i']) < 0.002, k + ': l\'orbita di arrivo, da cui si riaccende', '%.1f × %.1f km, %.3f°' % (hp, ha, inc))
                r1, r2 = RE + q['hi'] * 1e3, RE + q['ha'] * 1e3
                serve = math.sqrt(GM * (2 / r2 - 2 / (r2 + RE + q['hp'] * 1e3))) - math.sqrt(GM * (2 / r2 - 2 / (r1 + r2)))
                u = q['V']['st'][-1]['Is'] * G0
                mm = io['m'] * (1 - math.exp(-serve / u))
                controlla(abs(serve - q['dv']) < 0.05 and abs(q['resta'] - mm - q['m']) < 5, k + ': l\'ultima accensione', '%.1f m/s, %.0f kg' % (serve, mm))
            # 3. la rotta migliore
            meno = pc.evaluate('''()=>{ const S=LA.S, m=S.m; return [0.8,0.9,1.1,1.25].map(f=>{ const p=SAL.primo(S.V,S.P,m.ki*f,m.B,1,m.az), g=p&&SAL.guida(S.V,S.P,p.da,m.B,[m.a,m.b],1,0.001); return g&&g.ok?[p.qa/D2R/1e3,g.q.resta-SAL.giro(S.V,m.B,g.q)-m.m]:null; }); }''')
            controlla(all(x is None or x[1] < 1 or x[0] > 78 for x in meno), k + ': con pieghe diverse avanza meno propellente', ['–' if x is None else '%.0f kg' % x[1] if x[0] <= 78 else 'troppo di traverso' for x in meno])
            controlla(abs(q['L'][0] - q['L'][1] - q['L'][2] - q['L'][3] - q['v']) < 0.5, k + ': i metri al secondo tornano', '%.0f = %.0f + %.0f + %.0f + %.0f' % (q['L'][0], q['v'], q['L'][1], q['L'][2], q['L'][3]))
        # il carico più grande non dipende dal carico di partenza
        mas = pc.evaluate('''()=>['f9r','vega','sat'].map(k=>{ const X=RAZZI[k], V=Object.assign({},X,{lat:BASI[X.ba][1]*D2R}); return [k,[0.1,0.6,1.3].map(f=>{ const m=SAL.tutto(SAL.piano(V,X.car*f,X.hp,X.ha,X.il*D2R,X.dz==='s',{x:Math.log(X.via[0]*D2R)})); return SAL.tutto(SAL.massimo(V,X.car*f,m)).P; })]; })''')
        controlla(all(max(v) / min(v) - 1 < 2e-3 for _, v in mas), 'il carico più grande non dipende da quello di partenza', {k: [round(x) for x in v] for k, v in mas})

        # ---- 4. i voli veri
        def tappa(k, n, i=None):
            return next(e for e in voli[k]['E'] if e[0] == n and (i is None or e[1] == i))
        a = voli['sat']
        # NASA SP-4029: spegnimenti a 161,63 s e 66,1 km, 548,22 s e 187,3 km, 699,33 s; suono a 66,3 s; pressione massima 35,2 kPa a 83 s; avanzano 75,7 t
        vero = [('primo stadio, s', tappa('sat', 'spegne', 0)[2], 161.63, 1), ('primo stadio, km', tappa('sat', 'spegne', 0)[3] / 1e3, 66.1, 2), ('secondo stadio, s', tappa('sat', 'spegne', 1)[2], 548.22, 2), ('secondo stadio, km', tappa('sat', 'spegne', 1)[3] / 1e3, 187.3, 4),
                ('in orbita, s', a['t'], 699.33, 4), ('suono, s', tappa('sat', 'mach')[2], 66.3, 3), ('pressione, kPa', a['qm'] / 1e3, 35.2, 2.5), ('avanzano, t', a['m'] / 1e3, 75.7, 1),
                ('ricade il primo stadio, km', a['giu'][0][1], 357.1 * 1.852, 25), ('dopo, s', a['giu'][0][2], 543.7, 25), ('ricade il secondo stadio, km', a['giu'][1][1], 2371.8 * 1.852, 220), ('dopo, s ', a['giu'][1][2], 1213.7, 30)]
        controlla(all(abs(x - y) <= e for _, x, y, e in vero), 'Apollo 11, calcolato e vero', {n: '%.1f e %.1f' % (x, y) for n, x, y, _ in vero})
        vero = [('razzi di fianco, s', tappa('soy', 'fianchi')[2], 118, 3), ('stadio centrale, s', tappa('soy', 'spegne', 0)[2], 288, 5), ('ultimo stadio, s', voli['soy']['t'], 559, 20), ('g', voli['soy']['g'], 4.3, 0.3)]
        controlla(all(abs(x - y) <= e for _, x, y, e in vero), 'Soyuz, calcolato e manuale', {n: '%.1f e %.1f' % (x, y) for n, x, y, _ in vero})
        vero = [('primo stadio, s', tappa('vega', 'spegne', 0)[2], 142, 3), ('primo stadio, km', tappa('vega', 'spegne', 0)[3] / 1e3, 60, 12), ('secondo stadio, s', tappa('vega', 'spegne', 1)[2], 245, 4), ('secondo stadio, km', tappa('vega', 'spegne', 1)[3] / 1e3, 121, 17), ('terzo stadio, s', tappa('vega', 'stacca', 2)[2], 417, 8), ('terzo stadio, km', tappa('vega', 'stacca', 2)[3] / 1e3, 190, 12)]
        controlla(all(abs(x - y) <= e for _, x, y, e in vero), 'Vega-C, calcolato e manuale', {n: '%.1f e %.1f' % (x, y) for n, x, y, _ in vero})
        # carichi dichiarati, ognuno verso la sua orbita: sulla carta si porta un po' di più, mai molto di meno
        CASI = [('f9r', 'cap', 200, 200, 28.6, 18500), ('f9e', 'cap', 200, 200, 28.6, 22800), ('f9e', 'cap', 200, 35786, 28.6, 8300), ('soy', 'baj', 200, 200, 51.64, 8200), ('a62', 'kou', 500, 500, 97.4, 7200), ('a64', 'kou', 500, 500, 97.4, 15500), ('a64', 'kou', 250, 35786, 6, 11500), ('vega', 'kou', 500, 500, 88, 2250), ('sat', 'cap', 185, 185, 28.6, 118000)]
        rap = pc.evaluate('''c=>c.map(([k,b,hp,ha,i,P])=>{ const X=RAZZI[k], V=Object.assign({},X,{lat:BASI[b][1]*D2R}), m=SAL.tutto(SAL.piano(V,P*0.9,hp,ha,Math.max(i*D2R,RIE.gc(V.lat)),false,{x:Math.log(X.via[0]*D2R)})), M=m&&SAL.tutto(SAL.massimo(V,P*0.9,m)); return M?M.P/P:null; })''', CASI)
        controlla(all(x and 0.92 < x < 1.25 for x in rap), 'carico più grande e carico dichiarato', ['%s %d×%d km: %.2f' % (c[0], c[2], c[3], x or 0) for c, x in zip(CASI, rap)])

        # ---- 5. la pagina
        pc.goto('about:blank')
        pc.goto(URL + 'volo.html', wait_until='load', timeout=TEMPO_MAX_MS)
        pc.wait_for_function(pronta, timeout=TEMPO_MAX_MS)
        controlla(pc.get_attribute('#seg [data-m=lan]', 'aria-selected') == 'true' and pc.input_value('#ra') == 'f9r' and pc.is_hidden('#pMi'), 'si apre sul lancio di un Falcon 9')
        prima = pc.evaluate(ROTTA)
        pc.click('#cor')
        pc.wait_for_function('$("ra").value==="mio" && LA.S && LA.S.D.mio && LA.S.max != null', timeout=TEMPO_MAX_MS)
        dopo = pc.evaluate(ROTTA)
        controlla(pc.is_visible('#pMi') and abs(prima['m'] - dopo['m']) < 30 and abs(prima['max'] - dopo['max']) < 60, '«Cambia questi numeri»: stesso razzo, stesso volo', '%.0f e %.0f kg avanzati, %.0f e %.0f kg al massimo' % (prima['m'], dopo['m'], prima['max'], dopo['max']))

        def scrivi(campi):
            pc.evaluate('''o=>{ LA.S=null; for (const [k,v] of Object.entries(o)) { const e=document.getElementById(k); e.value=v; e.dispatchEvent(new Event('input',{bubbles:true})); e.dispatchEvent(new Event('change',{bubbles:true})); } }''', campi)
        scrivi({'mp2': '60'})
        pc.wait_for_function(pronta, timeout=TEMPO_MAX_MS)
        controlla(pc.evaluate('LA.S.max') < dopo['max'] - 1500, 'con meno propellente nel secondo stadio porta meno', '%.0f kg' % pc.evaluate('LA.S.max'))
        avvisi = {}
        for nome, campi, attesa in [('riga a metà', {'mp3': '10'}, 'Completa la riga'), ('carico di troppo', {'mp3': '', 'mp2': '106,4', 'car': '40000'}, 'al massimo'), ('base troppo a nord', {'car': '5000', 'il': '20'}, 'inclinazione va da'), ('non si alza', {'il': '51,6', 'mf1': '4000'}, 'Non si alza da terra'), ('troppo in basso', {'mf1': '8227', 'ha': '120', 'hp': '120'}, 'almeno a 160 km')]:
            scrivi(campi)
            try:
                pc.wait_for_function('s=>$("msgL").textContent.includes(s)', arg=attesa, timeout=30000)
            except Exception:
                pass
            avvisi[nome] = attesa in pc.inner_text('#msgL') and pc.inner_text('#outL').strip() == '' and pc.evaluate('LA.S') is None
        controlla(all(avvisi.values()), 'avvisi chiari al posto dei risultati', avvisi)
        scrivi({'ha': '35786', 'hp': '250', 'il': '28,6', 'car': '4000'})
        pc.wait_for_function(pronta, timeout=TEMPO_MAX_MS)
        testo = pc.inner_text('#outL') + pc.inner_text('#tabL')
        controlla('si riaccende' in testo.lower() and not re.search('NaN|undefined|Infinity', testo), 'verso l\'orbita geostazionaria il motore si riaccende', re.findall(r'[^\n]*riaccende[^\n]*', testo)[:2])
        ind = pc.url
        ctx.close()

        ctx = contesto(br, URL, viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, locale='it-IT', service_workers='block')
        tel = ctx.new_page()
        osserva(tel, URL, problemi)
        tel.goto(ind, wait_until='load', timeout=TEMPO_MAX_MS)
        tel.wait_for_function(pronta, timeout=TEMPO_MAX_MS)
        controlla(tel.input_value('#ra') == 'mio' and tel.input_value('#ha') == '35786' and tel.input_value('#mp2') == '106,4', 'l\'indirizzo riporta lo stesso razzo e la stessa orbita')
        largo = tel.evaluate('document.documentElement.scrollWidth-innerWidth')
        alti = tel.evaluate('[...document.querySelectorAll("#m-lan input:not([type=range]), #m-lan select, #m-lan button")].filter(e=>e.offsetParent).map(e=>[e.id,e.getBoundingClientRect().height]).filter(e=>e[1]<44)')
        controlla(largo <= 0 and not alti, 'telefono: niente scorre di lato, comandi alti almeno 44 px', [largo, alti])
        tel.goto('about:blank')
        tel.goto(URL + 'volo.html#m=lan&ra=a64', wait_until='load', timeout=TEMPO_MAX_MS)
        tel.wait_for_function(pronta, timeout=TEMPO_MAX_MS)
        b = tel.locator('#plL')
        p0 = b.bounding_box()
        b.tap()
        tel.wait_for_timeout(900)
        p1 = b.bounding_box()
        controlla(tel.evaluate('LA.f') > 0.005 and b.get_attribute('aria-pressed') == 'true' and max(abs(p0[k] - p1[k]) for k in ('x', 'y')) <= 0.5, 'telefono: il razzo parte e il tasto resta fermo', round(tel.evaluate('LA.f'), 3))
        b.tap()
        for f in (0.0, 0.12, 0.4, 0.7, 1.0):
            tel.evaluate('f=>{const e=document.getElementById("tL");e.value=f*1000;e.dispatchEvent(new Event("input",{bubbles:true}))}', f)
            tel.wait_for_timeout(120)
            tel.screenshot(path=str(FOTO / ('lancio-%02d.png' % round(f * 10))))
        controlla(tel.inner_text('#tLT') == '%d min %02d s' % divmod(int(voli['a64']['t']), 60), 'telefono: in fondo al cursore c\'è l\'orbita', tel.inner_text('#tLT'))
        ctx.close()
        ctx = contesto(br, URL, viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, locale='en-GB', service_workers='block')
        en = ctx.new_page()
        osserva(en, URL, problemi)
        testo = ''
        for k in ['f9r', 'a62', 'sls', 'sat']:
            en.goto('about:blank')
            en.goto(URL + 'volo.html#m=lan&ra=' + k, wait_until='load', timeout=TEMPO_MAX_MS)
            en.wait_for_function(pronta, timeout=TEMPO_MAX_MS)
            testo += en.inner_text('main') + '\n'
        en.click('#cor')
        en.wait_for_timeout(500)
        testo += en.inner_text('main') + '\n'
        ital = sorted(set(re.findall(r'\b(della|delle|dello|degli|razzo|carico|quota|stadio|propellente|dopo|sotto|sopra|velocità|spinta|orbita|perché|partenza|con|una|quello)\b', testo)))
        controlla(not ital and not re.search('NaN|undefined|Infinity', testo) and 'In orbit after' in testo and 'Largest payload' in testo, 'inglese', ital or 'nessuna parola italiana')
        ctx.close()
        br.close()
finally:
    ferma_server(proc)

fine(R, problemi)
