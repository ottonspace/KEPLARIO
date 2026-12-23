#!/usr/bin/env python3
"""Prove della spinta continua (orbite.html, «Spirale con un motore elettrico» e «Quanto hanno spinto le sonde vere») in un browser vero.
Uso: python3 strumenti/prove/prova_spinta.py [cartella del sito] [cartella delle immagini]

I numeri della pagina si confrontano con un calcolo rifatto qui da capo, senza una riga in comune:
1. la spirale: posizione e velocità integrate in assi fermi con la spinta di Edelbaum, giro per giro, anche con il cambio di piano e con il motore spento in
   ombra; la pagina deve finire sulla stessa orbita, nello stesso tempo e con lo stesso propellente. Il Δv deve stare fra Hohmann e la spirale con β fisso;
2. un caso vero: Dawn che scende attorno a Cerere (la NASA contò 118 giri in 45 giorni);
3. i dati del motore: spinta, potenza, rendimento, durata, ognuno ricavato dagli altri, e gli avvisi;
4. la spinta vera delle sonde (data/spinta.json): da un giorno della traiettoria di JPL si va avanti due mesi con la gravità e con la spinta del file; bisogna
   ritrovarsi dove JPL dice che la sonda era davvero, mentre senza la spinta si finisce centinaia di migliaia di chilometri più in là;
5. telefono, dati ricordati nell'indirizzo, file che non arriva, ricerca nell'indice, inglese, mai NaN con dati a caso.
Serve Playwright con Chromium."""
import base64, json, math, pathlib, random, re, struct, sys

from playwright.sync_api import sync_playwright

from comune import ARGOMENTI_CHROMIUM, TEMPO_MAX_MS, avvia_server, contesto, ferma_server, fine, osserva

SITO = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else '.').resolve()
FOTO = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else '/tmp/schermate')
FOTO.mkdir(parents=True, exist_ok=True)
problemi = []
R = {'controlli': 0, 'non passati': [], 'problemi nella pagina': problemi}
MU, RT, G0, GIORNO, UA = 398600.4418, 6378.137, 9.80665, 86400.0, 149597870.7


def controlla(ok, nome, dettaglio=''):
    R['controlli'] += 1
    print('  %s  %s%s' % ('ok' if ok else 'NO', nome, ': %s' % (dettaglio,) if dettaglio != '' else ''), flush=True)
    if not ok:
        R['non passati'].append('%s: %s' % (nome, dettaglio))


def incrocio(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def punto(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


# ---------- 1. la spirale in assi fermi ----------
def spirale(r1, r2, gradi, m0, F_mN, isp, buio=False, passi=160):
    """Posizione e velocità integrate (Runge-Kutta 4) con la legge di Edelbaum: β dal suo valore iniziale e dalla velocità accumulata, lato opposto a 90° dal nodo
    (asse x). L'ombra è un cilindro dietro la Terra, a 45° dal nodo. Torna semiasse, eccentricità, piano girato, tempo, giri e propellente."""
    v0, v1, k = math.sqrt(MU / r1), math.sqrt(MU / r2), math.pi / 2 * math.radians(gradi)
    b0 = math.atan2(v1 * math.sin(k), v0 - v1 * math.cos(k))
    dv = math.sqrt(v0 * v0 + v1 * v1 - 2 * v0 * v1 * math.cos(k))
    ve, F = isp * G0 / 1000, F_mN * 1e-6                       # km/s, kg·km/s²
    acceso_tot = m0 * ve / F * (1 - math.exp(-dv / ve))
    q2 = math.sqrt(0.5)

    def derivata(y):
        r, v, on = y[0:3], y[3:6], y[6]
        rr = math.sqrt(punto(r, r))
        h = incrocio(r, v)
        hh = math.sqrt(punto(h, h))
        w = (h[0] / hh, h[1] / hh, h[2] / hh)
        ru = (r[0] / rr, r[1] / rr, r[2] / rr)
        tr = incrocio(w, ru)
        m = m0 - F / ve * on
        s = min(dv, ve * math.log(m0 / m))
        b = math.atan2(v0 * math.sin(b0), v0 * math.cos(b0) - s)
        lungo = (r[0] + r[1]) * q2
        spento = buio and lungo > 0 and rr * rr - lungo * lungo < RT * RT
        a = 0.0 if spento else F / m
        aT, aW, g = a * math.cos(b), a * math.sin(b) * (1 if ru[0] >= 0 else -1), -MU / rr ** 3
        return (v[0], v[1], v[2], g * r[0] + aT * tr[0] + aW * w[0], g * r[1] + aT * tr[1] + aW * w[1], g * r[2] + aT * tr[2] + aW * w[2], 0.0 if spento else 1.0)
    y, t, ang = (r1, 0.0, 0.0, 0.0, v0, 0.0, 0.0), 0.0, 0.0
    while y[6] < acceso_tot:
        rr = math.sqrt(punto(y[0:3], y[0:3]))
        h = min(2 * math.pi * math.sqrt(rr ** 3 / MU) / passi, max(1e-3, acceso_tot - y[6]))
        k1 = derivata(y)
        k2 = derivata(tuple(a + h / 2 * b for a, b in zip(y, k1)))
        k3 = derivata(tuple(a + h / 2 * b for a, b in zip(y, k2)))
        k4 = derivata(tuple(a + h * b for a, b in zip(y, k3)))
        z = tuple(a + h / 6 * (b + 2 * c + 2 * d + e) for a, b, c, d, e in zip(y, k1, k2, k3, k4))
        ang += math.acos(max(-1, min(1, punto(y[0:3], z[0:3]) / rr / math.sqrt(punto(z[0:3], z[0:3])))))
        y, t = z, t + h
    r, v = y[0:3], y[3:6]
    rr, vv, h, rv = math.sqrt(punto(r, r)), punto(v, v), incrocio(r, v), punto(r, v)
    e = [((vv - MU / rr) * r[j] - rv * v[j]) / MU for j in range(3)]
    return {'dv': dv, 'a': 1 / (2 / rr - vv / MU), 'e': math.sqrt(punto(e, e)), 'i': math.degrees(math.acos(h[2] / math.sqrt(punto(h, h)))),
            't': t, 'giri': ang / (2 * math.pi), 'kg': F / ve * y[6]}


def hohmann(r1, r2, gradi):
    """Due accensioni, con il piano diviso fra le due nel modo che costa meno (cercato a passi fitti)."""
    di, at = math.radians(gradi), (r1 + r2) / 2
    v1, v2 = math.sqrt(MU / r1), math.sqrt(MU / r2)
    p, q = math.sqrt(MU * (2 / r1 - 1 / at)), math.sqrt(MU * (2 / r2 - 1 / at))
    return min(math.sqrt(v1 * v1 + p * p - 2 * v1 * p * math.cos(x)) + math.sqrt(v2 * v2 + q * q - 2 * v2 * q * math.cos(di - x)) for x in [di * k / 4000 for k in range(4001)])


# ---------- 4. la spinta vera ----------
ELE = {'earth': (3.00348961e-6, 1.00000261, 0.01671123, -0.00001531, 100.46457166, 35999.37244981, 102.93768193, 0.0), 'mars': (3.22715e-7, 1.52371034, 0.09339410, 1.84969142, -4.55343205, 19140.30268499, -23.94362959, 49.55953891),
       'venus': (2.4478383e-6, 0.72333566, 0.00677672, 3.39467605, 181.97909950, 58517.81538729, 131.60246718, 76.67984255), 'jupiter': (9.547919e-4, 5.20288700, 0.04838624, 1.30439695, 34.39644051, 3034.74612775, 14.72847983, 100.47390909),
       'saturn': (2.858857e-4, 9.53667594, 0.05386179, 2.48599187, 49.95424423, 1222.49362201, 92.59887831, 113.66242448)}
GMS, OBL = 132712440041.279, math.radians(23.4392911)


def pianeta(k, jd):
    """Posizione eliocentrica con gli elementi medi di Standish, in assi equatoriali J2000 (km): basta per il disturbo."""
    _, a, e, i, L0, Ld, wb, O = ELE[k]
    M = math.radians((L0 + Ld * (jd - 2451545) / 36525 - wb) % 360)
    E = M
    for _ in range(12):
        E -= (E - e * math.sin(E) - M) / (1 - e * math.cos(E))
    x, y, w, O, i = a * UA * (math.cos(E) - e), a * UA * math.sqrt(1 - e * e) * math.sin(E), math.radians(wb - O), math.radians(O), math.radians(i)
    p, q = x * math.cos(w) - y * math.sin(w), x * math.sin(w) + y * math.cos(w)
    X, Y, Z = p * math.cos(O) - q * math.cos(i) * math.sin(O), p * math.sin(O) + q * math.cos(i) * math.cos(O), q * math.sin(i)
    return (X, Y * math.cos(OBL) - Z * math.sin(OBL), Y * math.sin(OBL) + Z * math.cos(OBL))


def traiettoria(sigla):
    d = json.loads((SITO / 'data/traiettorie' / (sigla + '.json')).read_text(encoding='utf-8'))
    out = []
    for f in d['fasi']:
        if f['centro'] == 'sun':
            b = base64.b64decode(f['dati'])
            v = struct.unpack('<%dd' % (len(b) // 8), b)
            out += [v[7 * j:7 * j + 7] for j in range(f['n'])]
    return out


def avanti(sigla, sonda, T, j0, giorni, spinta):
    """Da un punto della traiettoria di JPL a un altro, circa quei giorni dopo, con la gravità di Sole e pianeti (e la spinta del file); torna di quanti km si
    sbaglia e i giorni passati. Si parte e si arriva sui punti del file, che sono quelli esatti di JPL: in mezzo la curva può scostarsi di centinaia di chilometri."""
    nodo, arrivo = (min(T, key=lambda n: abs(n[0] - j)) for j in (j0, j0 + giorni))
    giorni = arrivo[0] - nodo[0]
    per_giorno = {}
    for i, v in sonda['archi']:
        for j in range(0, len(v), 3):
            per_giorno[i + j // 3] = [x * 1e-10 for x in v[j:j + 3]]          # decimi di µm/s² → km/s²
    n, dt = int(giorni * 8), giorni * GIORNO / int(giorni * 8)
    y = list(nodo[1:7])

    def derivata(y, jd):
        r, v = y[0:3], y[3:6]
        g = -GMS / punto(r, r) ** 1.5
        a = [g * x for x in r]
        for k, e in ELE.items():
            p = P[k](jd)
            d = [p[j] - r[j] for j in range(3)]
            m = GMS * e[0]
            q, w = m / punto(d, d) ** 1.5, m / punto(p, p) ** 1.5
            for j in range(3):
                a[j] += q * d[j] - w * p[j]
        s = per_giorno.get(int(math.floor(jd - sonda['da']))) if spinta else None
        if s:
            vv = math.sqrt(punto(v, v))
            t = [x / vv for x in v]
            h = incrocio(r, v)
            hh = math.sqrt(punto(h, h))
            w = [x / hh for x in h]
            l = incrocio(t, w)
            for j in range(3):
                a[j] += s[0] * t[j] + s[1] * l[j] + s[2] * w[j]
        return v + a
    P = {}
    for k in ELE:
        memoria = {}
        P[k] = lambda jd, k=k, m=memoria: m.setdefault(jd, None) or m.__setitem__(jd, pianeta(k, jd)) or m[jd]
    jd = nodo[0]
    for _ in range(n):
        k1 = derivata(y, jd + 1e-9)
        k2 = derivata([a + dt / 2 * b for a, b in zip(y, k1)], jd + dt / 2 / GIORNO)
        k3 = derivata([a + dt / 2 * b for a, b in zip(y, k2)], jd + dt / 2 / GIORNO)
        k4 = derivata([a + dt * b for a, b in zip(y, k3)], jd + dt / GIORNO - 1e-9)
        y = [a + dt / 6 * (b + 2 * c + 2 * d + e) for a, b, c, d, e in zip(y, k1, k2, k3, k4)]
        jd += dt / GIORNO
    return math.dist(arrivo[1:4], y[0:3]), giorni


porta, proc = avvia_server(SITO, 8799)
URL = f'http://localhost:{porta}/'
PRONTA = 'typeof MA !== "undefined" && MA.S && $("mtl").textContent !== "—"'
try:
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=ARGOMENTI_CHROMIUM)
        ctx = contesto(br, URL, viewport={'width': 1280, 'height': 900}, locale='it-IT', service_workers='block')
        pc = ctx.new_page()
        osserva(pc, URL, problemi)
        pc.goto(URL + 'orbite.html#m=man&mv=ele', wait_until='load', timeout=TEMPO_MAX_MS)
        pc.wait_for_function(PRONTA, timeout=TEMPO_MAX_MS)

        def compila(dati, corpo='earth'):
            """Riempie i campi da capo e calcola subito; torna numeri e avvisi."""
            return pc.evaluate('''([v,c])=>{ fillMan({v:Object.assign({mb:c},v)}); runMan(); const S=MA.S, g=i=>{const e=$(i); return e.value.trim()||e.placeholder}; return {
                S:S?{t:S.total,ver:S.verifica,rows:S.rows1.concat(S.rows2).map(r=>r.filter((x,i)=>i||!/^@/.test(x)).slice(0,4).join(' | ')),cap:S.cap[1][1]}:null, avvisi:$('mmsg').innerText,
                campi:Object.fromEntries(['h1','r1','h2','r2','em','eF','eP','eh','eI','et'].map(i=>[i,g(i)])), ambra:[...document.querySelectorAll('#fm .bad')].map(e=>e.id)}; }''', [dati, corpo])

        def numero(testo):
            return float(re.sub(r'[^0-9,.\-−]', '', testo).replace('.', '').replace(',', '.').replace('−', '-'))

        def riga(q, inizio):
            r = next(x for x in q['S']['rows'] if x.startswith(inizio))
            return numero(r.split(' | ')[1])

        # ---- 1. la spirale contro il moto in assi fermi
        casi = [('da 370 a 530 km, 170 mN su 800 kg', dict(h1='370', h2='530', em='800', eF='170', eI='2500'), (RT + 370, RT + 530, 0, 800, 170, 2500), 0.05, 1e-4),
                ('da 7 000 a 9 000 km con 5° di piano, 1 N su 1 000 kg', dict(r1='7000', r2='9000', di='5', em='1000', eF='1000', eI='2000'), (7000, 9000, 5, 1000, 1000, 2000), 1.5, 2e-3),
                ('in discesa da 1 200 a 600 km, 60 mN su 150 kg, spento in ombra', dict(h1='1200', h2='600', em='150', eF='60', eI='1500', eo='off'), (RT + 1200, RT + 600, 0, 150, 60, 1500, True), 1.5, 2e-3)]
        for nome, dati, arg, tol_a, tol_e in casi:
            q, s = compila(dati), spirale(*arg)
            v = q['S']['ver']
            controlla(abs(v['a'] - s['a']) < tol_a and abs(v['e'] - s['e']) < tol_e and abs(math.degrees(v['i']) - s['i']) < 0.01 and abs(v['giri'] / s['giri'] - 1) < 3e-3,
                      nome + ': la pagina finisce sulla stessa orbita', 'a %.2f e %.2f km, e %.5f e %.5f, piano %.3f° e %.3f°, giri %.1f e %.1f' % (v['a'], s['a'], v['e'], s['e'], math.degrees(v['i']), s['i'], v['giri'], s['giri']))
            controlla(abs(v['t'] / s['t'] - 1) < 2e-3 and abs(q['S']['t'] / s['t'] - 1) < (0.02 if len(arg) > 6 else 1e-4) and abs(riga(q, 'Propellente') - s['kg']) < 0.06,
                      '   stessa durata e stesso propellente', '%.3f e %.3f giorni, %s e %.2f kg' % (q['S']['t'] / GIORNO, s['t'] / GIORNO, riga(q, 'Propellente'), s['kg']))
        q = compila(dict(r1='7000', r2='42166', di='28.5', em='1000', eF='350', eI='3300'))
        d, hh = pc.evaluate('eleVia(BODIES.earth.mu,7000,42166,28.5*D2R).dv'), hohmann(7000, 42166, 28.5)
        # con β fisso: Δi = (2/π) tan β ln(v₁/v₂), s = (v₁ − v₂)/cos β
        v0, v1 = math.sqrt(MU / 7000), math.sqrt(MU / 42166)
        fisso = (v0 - v1) / math.cos(math.atan(math.pi / 2 * math.radians(28.5) / math.log(v0 / v1)))
        controlla(hh < d < fisso, 'dall\'orbita bassa alla geostazionaria: costa più di Hohmann e meno della spirale con β fisso', '%.3f < %.3f < %.3f km/s' % (hh, d, fisso))
        controlla(abs(riga(q, 'Hohmann') - hh) < 1e-3 and abs(q['S']['ver']['a'] - 42166) < 5 and abs(math.degrees(q['S']['ver']['i']) - 28.5) < 0.05, '   il confronto con Hohmann e il controllo giro per giro', [riga(q, 'Hohmann'), round(q['S']['ver']['a'], 1), round(math.degrees(q['S']['ver']['i']), 3)])

        # ---- 2. Dawn attorno a Cerere
        q = compila(dict(mmu='62.628', mR='470', h1='1470', h2='385', em='800', et='45', eI='1900'), 'custom')
        controlla(abs(riga(q, 'Giri') - 118) < 2 and abs(numero(q['campi']['eF']) - 19) < 1, 'Dawn scende a Cerere: giri contro i 118 contati dalla NASA, spinta contro i 19 mN del motore al minimo', [riga(q, 'Giri'), q['campi']['eF']])

        # ---- 3. i dati del motore
        base = dict(h1='370', h2='530', em='800', eI='2500')
        q = compila(dict(base, eF='170', eP='4.2'))
        controlla(abs(numero(q['campi']['eh']) - 100 * 0.170 * 2500 * G0 / (2 * 4200)) < 0.06, 'il rendimento da spinta e potenza (SpaceX dichiara il 50 %)', q['campi']['eh'])
        q1 = compila(dict(base, eP='4.2', eh='49.62'))
        q2 = compila(dict(base, et=q['campi']['et'].replace(',', '.')))
        controlla(abs(numero(q1['campi']['eF']) - 170) < 0.3 and abs(numero(q2['campi']['eF']) - 170) < 0.6, 'la stessa spinta ricavata dalla potenza e dalla durata', [q1['campi']['eF'], q2['campi']['eF']])
        for nome, dati, frase, campo in [('potenza troppo piccola', dict(base, eF='170', eP='1'), 'rendimento supererebbe il 100', 'eP'), ('durata che non torna', dict(base, eF='170', et='30'), 'svuota la durata', 'et'),
                                         ('piano girato di 120°', dict(base, eF='170', di='120'), 'Oltre 114,6°', 'di'), ('spinta negativa', dict(base, eF='-3'), 'maggiore di zero', 'eF'), ('niente motore', dict(h1='370', h2='530'), 'Dai la massa', None),
                                         ('orbite uguali', dict(base, h2='370', eF='170'), 'non serve spingere', None), ('spinta forte', dict(base, h2='20000', eF='900000'), 'in pochi giri', None)]:
            q = compila(dati)
            controlla(frase in q['avvisi'] and (campo is None or campo in q['ambra']), 'avviso: ' + nome, q['avvisi'][:90])
        caso, male = random.Random(20261223), []
        for k in range(120):
            d = {}
            for i, lo, hi in [('h1', 150, 40000), ('h2', 150, 40000), ('di', 0, 110), ('em', 0.5, 9000), ('eF', 0.05, 5000), ('eI', 200, 8000), ('eP', 0.02, 50), ('eh', 5, 90), ('et', 0.2, 900)]:
                if i in ('h1', 'h2', 'em', 'eI') or caso.random() < 0.55:
                    d[i] = '%.4g' % math.exp(caso.uniform(math.log(max(lo, 1e-3)), math.log(hi)))
            d['eo'] = caso.choice(['on', 'off'])
            q = compila(d, caso.choice(['earth', 'moon', 'mars', 'sun', 'jupiter']))
            testo = pc.inner_text('#m-man')
            if re.search(r'NaN|undefined|Infinity', testo) or (q['S'] is None and not q['avvisi'].strip()):
                male.append(d)
        controlla(not male, '120 combinazioni a caso: mai NaN e mai una pagina vuota senza spiegazione', male[:2])
        pc.evaluate("$('mv').value='ele'; fillMan(MEX.ele[1]); runMan()")
        pc.wait_for_timeout(400)
        pc.screenshot(path=str(FOTO / 'spinta-geostazionaria.png'))

        # ---- 4. la spinta vera
        D = json.loads((SITO / 'data/spinta.json').read_text(encoding='utf-8'))['sonde']
        # (Hayabusa 2 e Deep Space 1 hanno anche giorni in cui il percorso di JPL salta, dove si uniscono due ricostruzioni: 39 000 km il 7 marzo 2018 e 9 000 km il 21 agosto 2000)
        for sigla, j0, giorni in [('DAWN', 2455100, 70), ('DAWN', 2456700, 80), ('PSYCHE', 2460600, 40), ('HAY2', 2458131, 50), ('BEPI', 2460170, 25), ('DS1', 2451779, 45)]:
            T = traiettoria(sigla)
            (con, quanti), (senza, _) = avanti(sigla, D[sigla], T, j0, giorni, True), avanti(sigla, D[sigla], T, j0, giorni, False)
            controlla(con < 0.005 * senza and senza > 4e4, '%s, %.0f giorni di spinta: ci si ritrova dove JPL dice che era' % (sigla, quanti), 'scarto %.0f km con la spinta misurata, %.0f km senza' % (con, senza))
        pc.goto(URL + 'orbite.html#m=man&mv=ion&isn=PSYCHE', wait_until='load', timeout=TEMPO_MAX_MS)
        pc.reload(wait_until='load')
        pc.wait_for_function(PRONTA + ' && MA.S.X', timeout=TEMPO_MAX_MS)
        controlla(pc.input_value('#isn') == 'PSYCHE' and 'Psyche' in pc.inner_text('#mo1'), 'l\'indirizzo apre la sonda chiesta', pc.input_value('#isn'))
        attese = {'DAWN': (10.3, 10.7, 91), 'PSYCHE': (5.5, 7.5, 240), 'BEPI': (2.9, 3.4, 250), 'HAY2': (2.0, 2.5, 30), 'DS1': (4.15, 4.35, 92)}
        for sigla, (lo, hi, mN) in attese.items():
            pc.select_option('#isn', sigla)
            pc.wait_for_function('k=>MA.S && MA.S.X && MA.S.X.Q===SPV_S[k]', arg=sigla, timeout=TEMPO_MAX_MS)
            q = pc.evaluate('({dv:MA.S.X.dv[MA.S.X.n], forte:Math.max(...MA.S.X.med.filter(Number.isFinite)), testo:$("m-man").innerText, curve:MA.S.curves.filter(c=>c.w===2.8).length, max:MA.S.X.Q.max})')
            mio = sum(math.hypot(*v[j:j + 3]) for _, v in D[sigla]['archi'] for j in range(0, len(v), 3)) * 1e-10 * GIORNO
            controlla(abs(q['dv'] / mio - 1) < 1e-9 and lo < q['dv'] < hi and q['max'] == mN and 0.7 * mN < q['forte'] < 1.05 * mN and q['curve'] >= 3 and not re.search(r'NaN|undefined|Infinity', q['testo']),
                      '%s nella pagina: Δv e spinta più forte contro quella dichiarata' % sigla, '%.2f km/s, %.0f mN su %d' % (q['dv'], q['forte'], mN))
        # la freccia della spinta: accesa con il motore, spenta altrimenti
        frecce = pc.evaluate('''()=>{ const X=MA.S.X, r=[]; for (const on of [true,false]) { const g=X.acc.findIndex((a,i)=>i>5 && (on ? a>0 && X.acc[i+1]>0 : !(a>0) && !(X.acc[i+1]>0))); MA.play=false; MA.t=(g+0.5)*86400; showMan(); r.push([on, $('mtl').textContent, [...document.querySelectorAll('#mv2 line')].filter(l=>l.getAttribute('visibility')==='visible').length]); } return r; }''')
        controlla(frecce[0][2] == 1 and 'mN' in frecce[0][1] and frecce[1][2] == 0 and 'spento' in frecce[1][1], 'la freccia segue il motore', frecce)
        pc.screenshot(path=str(FOTO / 'spinta-sonde.png'))
        # il collegamento dal Cielo e la ricerca nell'indice
        controlla("orbite.html'+(LANG==='en'?'?lang=en':'')+'#m=man&mv=ion&isn='" in (SITO / 'index.html').read_text(encoding='utf-8'), 'il Cielo porta qui dal percorso reale di queste sonde')
        pc.goto(URL + 'laboratorio.html', wait_until='load', timeout=TEMPO_MAX_MS)
        trovati = pc.evaluate("['edelbaum','spinta elettrica','xeno','psyche'].map(s=>{ q.value=s; cerca(); return primo ? primo.li.querySelector('a').getAttribute('href') : null; })")
        controlla('mv=ele' in trovati[0] and 'mv=ele' in trovati[1] and all(t and re.search('mv=(ele|ion)', t) for t in trovati), 'l\'indice degli strumenti le trova', trovati)
        ctx.close()

        # ---- 5. telefono
        ctx = contesto(br, URL, viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, locale='it-IT', service_workers='block')
        tel = ctx.new_page()
        osserva(tel, URL, problemi)
        tel.goto(URL + 'orbite.html#m=man&mv=ele', wait_until='load', timeout=TEMPO_MAX_MS)
        tel.wait_for_function(PRONTA, timeout=TEMPO_MAX_MS)
        a0 = tel.evaluate('MA.t')
        tel.wait_for_timeout(700)
        controlla(tel.evaluate('MA.t') > a0, 'telefono: la spirale si muove da sola')
        visti = []
        for _ in range(4):
            tel.evaluate("$('mex').click()")
            tel.wait_for_timeout(250)
            visti.append(tel.inner_text('#mexn'))
        controlla(len(set(visti)) == 4 and 'Starlink' in visti[-1], 'gli esempi si seguono e ricominciano', [v[:40] for v in visti])
        alti = tel.evaluate("['eF','eo','isn'].map(i=>{const e=$(i); if(i==='isn'){ $('mv').value='ion'; $('mv').dispatchEvent(new Event('change',{bubbles:true})); } return Math.round(e.getBoundingClientRect().height)})")
        controlla(all(h >= 44 for h in alti), 'telefono: campi e menu alti almeno 44 punti', alti)
        tel.wait_for_function('MA.S && MA.S.X', timeout=TEMPO_MAX_MS)
        controlla(tel.evaluate('document.documentElement.scrollWidth-innerWidth') <= 0 and tel.evaluate("$('mex').closest('.acts').hidden"), 'telefono: niente scorre di lato')
        tel.screenshot(path=str(FOTO / 'spinta-telefono.png'))
        ctx.close()

        # il file che non arriva: un avviso, e scegliendo di nuovo si riprova
        ctx = contesto(br, URL, viewport={'width': 1280, 'height': 900}, locale='it-IT', service_workers='block')
        ctx.route('**/data/spinta.json', lambda r: r.fulfill(status=503, body='no'))
        gu, muti = ctx.new_page(), []
        osserva(gu, URL, muti)
        gu.goto(URL + 'orbite.html#m=man&mv=ion&isn=DAWN', wait_until='load', timeout=TEMPO_MAX_MS)
        gu.wait_for_function("$('mmsg').innerText.includes('503')", timeout=TEMPO_MAX_MS)
        ctx.unroute('**/data/spinta.json')
        gu.select_option('#isn', 'DS1')
        gu.wait_for_function('MA.S && MA.S.X', timeout=TEMPO_MAX_MS)
        controlla(gu.inner_text('#mmsg').strip() == '' and all('503' in m or 'spinta.json' in m for m in muti), 'se il file non arriva lo dice, e si riprova', muti[:3])
        ctx.close()

        # inglese
        ctx = contesto(br, URL, viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, locale='en-GB', service_workers='block')
        en = ctx.new_page()
        osserva(en, URL, problemi)
        en.goto(URL + 'orbite.html#m=man&mv=ele', wait_until='load', timeout=TEMPO_MAX_MS)
        en.wait_for_function(PRONTA, timeout=TEMPO_MAX_MS)
        testo = ''
        for k in range(4):
            en.evaluate("$('mex').click()")
            en.wait_for_timeout(200)
            testo += en.inner_text('#m-man') + '\n'
        for k in attese:
            en.evaluate("k=>{ $('mv').value='ion'; $('isn').value=k; $('isn').dispatchEvent(new Event('change',{bubbles:true})); }", k)
            en.wait_for_function('k=>MA.S && MA.S.X && MA.S.X.Q===SPV_S[k]', arg=k, timeout=TEMPO_MAX_MS)
            en.wait_for_timeout(200)
            testo += en.inner_text('#m-man') + '\n'
        ital = sorted(set(re.findall(r'\b(della|delle|dello|degli|giro|giri|quota|sonda|percorso|dopo|sotto|sopra|velocità|spinta|motore|perché|serve|con|una|giorni|piano|ombra|massa|durata|xeno|spento)\b', testo)))
        guasti = re.findall(r'NaN|undefined|Infinity', testo)
        controlla(not ital and not guasti and 'Strongest thrust' in testo and 'Total Δv' in testo, 'inglese', ital or guasti or 'nessuna parola italiana')
        ctx.close()
        br.close()
finally:
    ferma_server(proc)

fine(R, problemi)
