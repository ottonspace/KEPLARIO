#!/usr/bin/env python3
"""Prove di «Stasera sopra di te» (stasera.html) in un browser vero.   Uso: python3 strumenti/prove/prova_stasera.py [cartella del sito] [cartella delle immagini]

1. Passaggi contro un calcolo indipendente in Python (python-sgp4, Sole con le formule di Meeus, cono d'ombra rifatto da capo) da quattro luoghi, emisfero
   sud e notte polare compresi: nessuno manca e nessuno è inventato, orari entro 1,5 secondi, direzioni entro 0,1°, magnitudine entro 0,05.
2. Mappa: le stelle al loro posto (Sirio e la Polare contro lo stesso calcolo), in alto la direzione del passaggio scelto, est a destra con il nord in alto,
   e con la bussola in alto la direzione del telefono; il nord magnetico riportato al nord vero contro la libreria ppigrf (IGRF-14).
3. Un treno di Starlink finto: una voce sola con tutti i satelliti e la lunghezza della fila.
4. Telefono: la mappa resta in cima, la riga premuta non si sposta, la notte dopo, la città cercata con il suo fuso orario, il luogo salvato per il Cielo,
   il collegamento condiviso (che non cambia il luogo salvato), il file del calendario, l'inglese.
5. Lo stesso passaggio della Stazione spaziale nella scheda Passaggi del Cielo, con gli stessi orari.
Serve: playwright, sgp4, numpy, ppigrf.
"""
import datetime, json, math, pathlib, re, sys

import numpy as np, ppigrf
from playwright.sync_api import sync_playwright
from sgp4.api import Satrec, WGS72

from comune import ARGOMENTI_CHROMIUM, avvia_server, contesto, ferma_server, fine, osserva

SITO = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else '.').resolve()
FOTO = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else '/tmp/schermate')
FOTO.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(SITO / 'strumenti'))
import aggiorna_luminosi as L
import fonti

R2D, D2R = 180 / math.pi, math.pi / 180
R, problemi = {}, []


def controlla(ok, nome, dato=''):
    R[nome] = ('ok' if ok else 'NO') + (' · ' + str(dato) if dato != '' else '')
    if not ok:
        problemi.append(nome + ': ' + str(dato))


# ---------- calcolo indipendente (tempi in secondi UTC dal 1970, vettori NumPy)

def gmst(t):
    jd = t / 86400 + 2440587.5
    T = (jd - 2451545.0) / 36525
    s = 67310.54841 + (876600 * 3600 + 8640184.812866) * T + 0.093104 * T ** 2 - 6.2e-6 * T ** 3
    return np.mod(s, 86400) / 86400 * 2 * np.pi


def sole(t):
    """Sole (km) nell'equatore della data: Meeus, «Astronomical Algorithms», cap. 25 (0,01°)."""
    T = (t / 86400 + 2440587.5 + 69.2 / 86400 - 2451545.0) / 36525
    L0, M = 280.46646 + 36000.76983 * T + 0.0003032 * T ** 2, (357.52911 + 35999.05029 * T - 0.0001537 * T ** 2) * D2R
    C = (1.914602 - 0.004817 * T) * np.sin(M) + (0.019993 - 0.000101 * T) * np.sin(2 * M) + 0.000289 * np.sin(3 * M)
    e, om = 0.016708634 - 0.000042037 * T, (125.04 - 1934.136 * T) * D2R
    lam, eps = (L0 + C - 0.00569 - 0.00478 * np.sin(om)) * D2R, (23.4392911 - 0.0130042 * T + 0.00256 * np.cos(om)) * D2R
    r = 1.000001018 * (1 - e * e) / (1 + e * np.cos(M + C * D2R)) * 149597870.7
    return np.array([r * np.cos(lam), r * np.cos(eps) * np.sin(lam), r * np.sin(eps) * np.sin(lam)])


class Luogo:
    def __init__(s, lat, lon, h):
        f, a = 1 / 298.257223563, 6378.137
        la, lo = lat * D2R, lon * D2R
        N = a / math.sqrt(1 - (2 * f - f * f) * math.sin(la) ** 2)
        s.p = np.array([(N + h / 1000) * math.cos(la) * math.cos(lo), (N + h / 1000) * math.cos(la) * math.sin(lo), (N * (1 - f) ** 2 + h / 1000) * math.sin(la)])
        s.su = np.array([math.cos(la) * math.cos(lo), math.cos(la) * math.sin(lo), math.sin(la)])
        s.est = np.array([-math.sin(lo), math.cos(lo), 0.0])
        s.nord = np.cross(s.su, s.est)


def fissa(v, t):
    """Dagli assi dell'equatore della data a quelli che girano con la Terra."""
    g = gmst(t)
    return np.array([np.cos(g) * v[0] + np.sin(g) * v[1], -np.sin(g) * v[0] + np.cos(g) * v[1], v[2]])


def stato(sat, m, lu, t):
    """Per ogni istante: altezza e direzione (°), distanza, parte di Sole visibile dal satellite, altezza del Sole, magnitudine."""
    t = np.atleast_1d(np.asarray(t, float))
    e, r, _ = sat.sgp4_array(np.full(t.shape, 2440587.5), t / 86400)
    r = np.where(e[:, None] == 0, r, np.nan).T
    d = fissa(r, t) - lu.p[:, None]
    dist = np.linalg.norm(d, axis=0)
    el, az = np.arcsin(lu.su @ d / dist) * R2D, np.degrees(np.arctan2(lu.est @ d, lu.nord @ d)) % 360
    S = sole(t)
    s_oss = fissa(S, t)
    h_sole = np.arcsin(lu.su @ s_oss / np.linalg.norm(s_oss, axis=0)) * R2D
    # dal satellite: raggio apparente del Sole e della Terra, distanza fra i centri; area del Sole che resta scoperta
    vs, rm = S - r, np.linalg.norm(r, axis=0)
    ds = np.linalg.norm(vs, axis=0)
    a, b = np.arcsin(695700 / ds), np.arcsin(np.minimum(1, 6378.137 / rm))
    c = np.arccos(np.clip(np.sum(-r * vs, axis=0) / rm / ds, -1, 1))
    x = (c * c + a * a - b * b) / (2 * np.maximum(c, 1e-12))
    y = np.sqrt(np.maximum(0, a * a - x * x))
    coperta = a * a * np.arccos(np.clip(x / a, -1, 1)) + b * b * np.arccos(np.clip((c - x) / b, -1, 1)) - c * y
    lit = np.where(c >= a + b, 1.0, np.where(c <= b - a, 0.0, 1 - coperta / (np.pi * a * a)))
    # angolo di fase: Sole, satellite, chi guarda
    g = gmst(t)
    oss = np.array([np.cos(g) * lu.p[0] - np.sin(g) * lu.p[1], np.sin(g) * lu.p[0] + np.cos(g) * lu.p[1], np.full(t.shape, lu.p[2])]) - r
    fase = np.arccos(np.clip(np.sum(oss * vs, axis=0) / np.linalg.norm(oss, axis=0) / ds, -1, 1))
    with np.errstate(divide='ignore', invalid='ignore'):
        mag = m + 5 * np.log10(dist / 1000) - 2.5 * np.log10((np.sin(fase) + (np.pi - fase) * np.cos(fase)) * lit)
    return el, az, dist, lit, h_sole, mag


def visibili(sat, m, lu, a, b):
    """Tratti visibili nella notte (altezza ≥ 10°, Sole oltre 6° sotto, satellite in luce), cercati ogni 10 secondi senza scorciatoie."""
    t = np.arange(a - 1200, b + 1200, 10.0)
    vede = lambda x: (lambda q: (q[0] >= 10) & (q[3] > 0.5) & (q[4] < -6))(stato(sat, m, lu, x))
    s = np.concatenate([[False], vede(t), [False]])
    out = []
    for i, j in zip(np.flatnonzero(s[1:] & ~s[:-1]), np.flatnonzero(~s[1:] & s[:-1])):       # primo e ultimo+1
        if i == 0 or j == len(t):
            continue

        def soglia(x0, x1):
            for _ in range(20):
                xm = (x0 + x1) / 2
                if vede(xm)[0]:
                    x1 = xm
                else:
                    x0 = xm
            return x1
        v0, v1 = soglia(t[i - 1], t[i]), soglia(t[j], t[j - 1])
        q = stato(sat, m, lu, np.append(np.arange(v0, v1, 2.0), v1))
        tm = v0 + 2.0 * int(np.nanargmin(q[5]))                  # attorno al momento più luminoso, dieci istanti al secondo
        lampo = stato(sat, m, lu, np.clip(np.arange(tm - 3, tm + 3, 0.1), v0, v1))[5]
        out.append((v0, v1, float(min(np.nanmin(q[5]), np.nanmin(lampo))), float(np.nanmax(q[0]))))
    return out


# ---------- pagina

LUOGHI = [('Roma', 41.9, 12.5, 50, 'Europe/Rome'), ('Sydney', -33.87, 151.21, 20, 'Australia/Sydney'), ('Tromso', 69.65, 18.96, 10, 'Europe/Oslo'), ('Quito', -0.23, -78.52, 2850, 'America/Guayaquil')]
DATI = json.loads((SITO / 'data' / 'luminosi.json').read_text(encoding='utf-8'))
ADESSO = datetime.datetime.strptime(DATI['updated'], '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc).timestamp() + 3600
OROLOGIO = '(()=>{const D=Date,d=%d-D.now();window.Date=class extends D{constructor(...a){a.length?super(...a):super(D.now()+d)}static now(){return D.now()+d}};})()' % (ADESSO * 1000)
PRONTA = 'window.stasera&&stasera.fatto'
LISTA = 'stasera.lista.map(p=>({id:p.O.id,treno:p.treno?p.treno.id:"",v0:p.v0/1000,v1:p.v1/1000,t0:p.t0/1000,t1:p.t1/1000,th:p.th/1000,mag:p.mag,p0:p.p0,ph:p.ph,p1:p.p1}))'


def indirizzo(l, altro=''):
    return 'stasera.html?test#l=%s,%s&n=%s&z=%s%s' % (l[1], l[2], l[0], l[4], altro)


def riga2(l2, nodo, M, moto):
    r = l2[:17] + '%8.4f' % (nodo % 360) + l2[25:43] + '%8.4f' % (M % 360) + ' ' + '%11.8f' % moto + l2[63:68]
    return r + str(sum(int(c) if c.isdigit() else c == '-' for c in r) % 10)


def treno_finto(l, a, b):
    """Ventiquattro satelliti a 300 km, uno ogni 0,35° (cinque secondi e mezzo), su un'orbita a 53° girata finché passa in piena luce sopra il luogo l nella notte a-b."""
    cat = L.terne_tle((SITO / 'data' / 'active.txt').read_text(encoding='utf-8'))
    _, l1, l2 = max((x for x in cat if x[0].startswith('STARLINK') and 52 < float(x[2][8:16]) < 54), key=lambda x: L.T.epoca(x[1]))
    lu, moto = Luogo(*l[1:4]), 15.9
    for nodo in range(0, 360, 20):
        for M in range(0, 360, 40):
            q = [t for t in visibili(Satrec.twoline2rv(l1, riga2(l2, nodo, M, moto), WGS72), 4.6, lu, a, b) if t[1] - t[0] > 150 and t[3] > 35 and t[2] < 3]
            if q:
                return ['2026-900', 'Starlink', '2026-12-21', 4.6, [[l1, riga2(l2, nodo, M - 0.35 * k, moto)] for k in range(24)]]
    raise SystemExit('nessun treno visibile: controllare il calcolo di prova')


with sync_playwright() as pw:
    porta, proc = avvia_server(SITO, 8793)
    URL = 'http://localhost:%d/' % porta
    try:
        br = pw.chromium.launch(args=ARGOMENTI_CHROMIUM)
        # ---- 1. passaggi
        ctx = contesto(br, URL, viewport={'width': 1440, 'height': 900}, locale='it-IT', timezone_id='Europe/Rome', service_workers='block')
        ctx.add_init_script(OROLOGIO)
        pc = osserva(ctx.new_page(), URL, problemi)
        quanti = 0
        sats = {v[0]: (Satrec.twoline2rv(v[6], v[7], WGS72), v[4]) for v in DATI['sat']}
        for l in LUOGHI:
            pc.goto('about:blank')
            pc.goto(URL + indirizzo(l))
            pc.wait_for_function(PRONTA)
            # l'altezza sul mare non passa nel collegamento (50 m): qui si mette quella vera
            pc.evaluate('h=>{stasera.P.h=h;return stasera.calcola()}', l[3])
            pc.wait_for_function(PRONTA)
            N, lista = pc.evaluate('({a:stasera.N.a/1000,b:stasera.N.b/1000,sempre:!!stasera.N.sempre})'), pc.evaluate(LISTA)
            lu = Luogo(*l[1:4])
            veri = {n: visibili(s, m, lu, N['a'], N['b']) for n, (s, m) in sats.items()}
            dt, da, dm, errati = 0, 0, 0, []
            for p in lista:
                if p['treno']:
                    continue
                q = min(veri[p['id']], key=lambda x: abs(x[0] - p['v0']), default=None)
                if q is None or abs(q[0] - p['v0']) > 1.5 or abs(q[1] - p['v1']) > 1.5:
                    errati.append((p['id'], round(p['v0']), q and [round(q[0] - p['v0'], 1), round(q[1] - p['v1'], 1)]))
                    continue
                dt, dm = max(dt, abs(q[0] - p['v0']), abs(q[1] - p['v1'])), max(dm, abs(q[2] - p['mag']))
                e, a, *_ = stato(*sats[p['id']], lu, [p['v0'], p['th'], p['v1']])
                for k, x in enumerate((p['p0'], p['ph'], p['p1'])):
                    da = max(da, abs(e[k] - x[1]), abs((a[k] - x[0] + 180) % 360 - 180) * math.cos(e[k] * D2R))
            inizio = max(N['a'], ADESSO - 60)
            mancanti = [(n, round(x[0])) for n, v in veri.items() for x in v if x[1] - x[0] >= 20 and x[2] <= 4.95 and x[1] > inizio + 5 and x[0] < N['b'] - 5
                        and not any(p['id'] == n and p['t0'] - 2 <= x[0] and x[1] <= p['t1'] + 2 for p in lista)]
            quanti += len(lista)
            controlla(not errati and not mancanti and da < 0.1 and dm < 0.05, 'passaggi da ' + l[0],
                      '%d, orari entro %.1f s, direzioni entro %.3f°, magnitudine entro %.3f%s%s' % (len(lista), dt, da, dm, ', ERRATI %s' % errati[:4] if errati else '', ', MANCANO %s' % mancanti[:4] if mancanti else ''))
            hs = [math.asin(float(lu.su @ fissa(sole(np.array([x])), np.array([x]))[:, 0]) / float(np.linalg.norm(sole(np.array([x]))))) * R2D for x in (N['a'], N['b'])]
            controlla(N['sempre'] or max(abs(h + 6) for h in hs) < 0.02, 'il buio da ' + l[0], 'sempre' if N['sempre'] else 'Sole a %.3f° e %.3f°' % tuple(hs))
        controlla(quanti >= 10, 'passaggi in tutto', quanti)
        # ---- 2. mappa
        pc.goto('about:blank')
        pc.goto(URL + indirizzo(LUOGHI[0]))
        pc.wait_for_function(PRONTA)
        q = pc.evaluate('({x:stasera.M.q/1000,SU:stasera.SU,ph:stasera.scelto.ph,cima:stasera.sulla(stasera.SU,0),destra:stasera.sulla((stasera.SU+90)%360,0),centro:[stasera.M.X,stasera.M.Y],R:stasera.M.R,sirio:stasera.orizzonte(101.2872,-16.7161,stasera.M.q),polare:stasera.orizzonte(37.9546,89.2641,stasera.M.q)})')
        # Sirio e la Polare: posizione J2000 portata alla data con la precessione rigorosa (Meeus, cap. 21)
        t = np.array([q['x']])
        T = (q['x'] / 86400 + 2440587.5 - 2451545.0) / 36525
        zeta, z, th = [(x * T + y * T * T) / 3600 * D2R for x, y in ((2306.2181, 0.30188), (2306.2181, 1.09468), (2004.3109, -0.42665))]
        lu, scarti = Luogo(*LUOGHI[0][1:4]), []
        for (ra, de), chiave in (((101.2872, -16.7161), 'sirio'), ((37.9546, 89.2641), 'polare')):
            ra, de = ra * D2R, de * D2R
            A, Bb, C = math.cos(de) * math.sin(ra + zeta), math.cos(th) * math.cos(de) * math.cos(ra + zeta) - math.sin(th) * math.sin(de), math.sin(th) * math.cos(de) * math.cos(ra + zeta) + math.cos(th) * math.sin(de)
            r1, d1 = math.atan2(A, Bb) + z, math.asin(C)
            v = fissa(np.array([[math.cos(d1) * math.cos(r1)], [math.cos(d1) * math.sin(r1)], [math.sin(d1)]]), t)[:, 0]
            e, a = math.asin(lu.su @ v) * R2D, math.degrees(math.atan2(lu.est @ v, lu.nord @ v)) % 360
            scarti += [abs(e - q[chiave][1]), abs((a - q[chiave][0] + 180) % 360 - 180) * math.cos(e * D2R)]
        controlla(max(scarti) < 0.02, 'stelle sulla mappa', 'Sirio e la Polare entro %.4f°' % max(scarti))
        controlla(abs(q['SU'] - q['ph'][0]) < 1e-6 and math.dist(q['cima'], (q['centro'][0], q['centro'][1] - q['R'])) < 0.5 and math.dist(q['destra'], (q['centro'][0] + q['R'], q['centro'][1])) < 0.5, 'in alto la direzione del passaggio, a destra quello che hai a destra', '%.0f°' % q['SU'])
        pc.click('#nord')
        est = pc.evaluate('({e:stasera.sulla(90,0),n:stasera.sulla(0,0),X:stasera.M.X,Y:stasera.M.Y})')
        controlla(est['e'][0] > est['X'] + 50 and est['n'][1] < est['Y'] - 50, 'nord in alto, est a destra')
        pc.click('#nord')
        pc.wait_for_timeout(300)
        pc.screenshot(path=str(FOTO / 'stasera-computer.png'))
        # ---- 3. treno
        l = LUOGHI[1]                                    # Sydney: qui la notte è sempre tutta davanti, che ora sia
        pc.goto('about:blank')
        pc.goto(URL + indirizzo(l))
        pc.wait_for_function(PRONTA)
        finto = json.dumps(dict(DATI, treni=[treno_finto(l, *pc.evaluate('[Math.max(stasera.N.a,Date.now())/1000,stasera.N.b/1000]'))]))
        ctx.route('**/data/luminosi.json', lambda r: r.fulfill(body=finto, content_type='application/json'))
        pc.goto('about:blank')
        pc.goto(URL + indirizzo(l))
        pc.wait_for_function(PRONTA)
        tr = pc.evaluate('stasera.lista.filter(p=>p.treno).map(p=>({nome:p.nome,fila:p.fila/1000,k:stasera.lista.indexOf(p),mag:p.mag}))')
        atteso = 23 * 0.35 / 360 * 86400 / 15.9
        controlla(bool(tr) and all(x['nome'] == 'Treno di 24 Starlink' and abs(x['fila'] - atteso) < 12 for x in tr), 'treno di Starlink', tr and 'fila di %.0f s (attesa %.0f)' % (tr[0]['fila'], atteso))
        if tr:
            pc.evaluate('k=>document.querySelector("#passi li[data-k=\\""+k+"\\"] .passo").click()', tr[0]['k'])
            pc.wait_for_timeout(400)
            controlla('Lanciati lunedì 21 dicembre' in pc.inner_text('#passi .scelto .fasi'), 'treno: data del lancio')
            pc.screenshot(path=str(FOTO / 'stasera-treno.png'))
        # ---- 5. la stessa Stazione nel Cielo
        iss = DATI['sat'][[v[0] for v in DATI['sat']].index(25544)]
        ctx.unroute('**/data/luminosi.json')
        pc.goto('about:blank')
        pc.goto(URL + indirizzo(LUOGHI[0]))
        pc.wait_for_function(PRONTA)
        mia = None
        for k in range(7):
            pp = [p for p in pc.evaluate(LISTA) if p['id'] == 25544]
            if pp:
                mia = pp[0]
                break
            if pc.is_disabled('#dopo'):
                break
            pc.click('#dopo')
            pc.wait_for_function(PRONTA)
        if mia:
            pc.evaluate("localStorage.setItem('atlante-osservatore',JSON.stringify({lat:41.9,lon:12.5,h:50,minEl:10,days:1,vis:true,place:'Roma, IT',tz:'Europe/Rome'}))")
            pc.goto('about:blank')
            pc.goto(URL + 'index.html#sat-25544-t%d-passaggi' % (mia['t0'] - 1800))
            pc.wait_for_function('window.atlante && atlante.state().N>0')
            pc.wait_for_function('atlante.passaggi && atlante.passaggi().length>0')
            sua = min(pc.evaluate('atlante.passaggi()'), key=lambda p: abs(p['t0'] / 1000 - mia['t0']))
            d = [round(sua[k] / 1000 - mia[k], 1) for k in ('t0', 't1')] + [round(sua['mag'] - mia['mag'], 2)]
            controlla(abs(d[0]) < 1.2 and abs(d[1]) < 1.2 and abs(d[2]) < 0.1 and sua['vis'], 'la Stazione nella scheda Passaggi', 'orari a %s s, magnitudine a %s' % (d[:2], d[2]))
        else:
            controlla(True, 'la Stazione nella scheda Passaggi', 'nessun passaggio visibile da Roma nei prossimi giorni')
        ctx.close()
        # ---- 4. telefono
        ctx = contesto(br, URL, viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, locale='it-IT', timezone_id='Europe/Rome', service_workers='block', accept_downloads=True)
        ctx.add_init_script(OROLOGIO + ';Object.defineProperty(navigator,"share",{value:d=>{window.__cond=d;return Promise.resolve()},configurable:true});if(window.DeviceOrientationEvent)DeviceOrientationEvent.requestPermission=()=>Promise.resolve("granted")')
        tel = osserva(ctx.new_page(), URL, problemi)
        tel.goto(URL + 'stasera.html?test')
        tel.wait_for_function(PRONTA)
        controlla(tel.evaluate('document.documentElement.scrollWidth') == 390, 'telefono: niente scorrimento di lato')
        controlla(tel.input_value('#q') == 'Roma, IT' and tel.evaluate('localStorage.getItem("atlante-osservatore")') is None, 'telefono: si parte da Roma senza salvarla')
        if tel.evaluate('stasera.lista.filter(p=>p.mag<=2.5).length') < 3:
            tel.tap('#deb')
        tel.screenshot(path=str(FOTO / 'stasera-telefono.png'))
        # la bussola: il telefono segna l'est magnetico, quindi in cima c'è 90° più la declinazione, a destra il sud e in basso l'ovest
        tel.tap('#bus')
        tel.wait_for_function('document.getElementById("bus").getAttribute("aria-pressed")==="true"&&stasera.IGRF')
        oggi, scarti = tel.evaluate('Date.now()/1000'), []
        posti = [(41.9, 12.5), (45.63, 9.03), (64.1, -21.9), (-54.8, -68.3), (37.8, -122.4), (-33.9, 18.4), (1.35, 103.8), (78.2, 15.6)]
        for lat, lon in posti:
            Be, Bn, _ = [float(np.ravel(v)[0]) for v in ppigrf.igrf(lon, lat, 0, datetime.datetime.fromtimestamp(oggi, datetime.timezone.utc).replace(tzinfo=None))]
            scarti.append(abs(tel.evaluate('([a,o])=>stasera.declinazione(a,o,1970+Date.now()/31556952e3)', [lat, lon]) - math.degrees(math.atan2(Be, Bn))))
        controlla(max(scarti) < 0.02, 'dal nord magnetico al nord vero', '%d posti, scarto massimo %.4f°' % (len(posti), max(scarti)))
        tel.evaluate("(()=>{const e=new Event('ondeviceorientationabsolute' in window?'deviceorientationabsolute':'deviceorientation');e.webkitCompassHeading=90;dispatchEvent(e)})()")
        tel.wait_for_function('Math.abs(stasera.SU-90-stasera.declinazione(stasera.P.lat,stasera.P.lon,1970+Date.now()/31556952e3))<0.01')
        b = tel.evaluate('({e:stasera.sulla(stasera.SU,0),s:stasera.sulla(stasera.SU+90,0),o:stasera.sulla(stasera.SU+180,0),X:stasera.M.X,Y:stasera.M.Y,R:stasera.M.R,su:stasera.SU,cap:document.getElementById("cap").textContent})')
        controlla(math.dist(b['e'], (b['X'], b['Y'] - b['R'])) < 0.5 and math.dist(b['s'], (b['X'] + b['R'], b['Y'])) < 0.5 and math.dist(b['o'], (b['X'], b['Y'] + b['R'])) < 0.5 and b['cap'].endswith('guardando verso est'), 'telefono: bussola, in alto dove guardi', '%s, %.1f°' % (b['cap'], b['su']))
        tel.screenshot(path=str(FOTO / 'stasera-bussola.png'))
        tel.tap('#bus')
        righe = tel.locator('#passi .passo')
        mosse, alte = [], []
        for k in [min(3, righe.count() - 1), 0, righe.count() - 1, 1]:
            b = righe.nth(k)
            b.scroll_into_view_if_needed()
            tel.evaluate('k=>{const e=document.querySelectorAll("#passi .passo")[k],m=document.getElementById("mappa").getBoundingClientRect().bottom;scrollBy(0,e.getBoundingClientRect().top-m-60)}', k)
            tel.wait_for_timeout(120)
            y0 = b.bounding_box()
            b.tap()
            tel.wait_for_timeout(250)
            y1 = b.bounding_box()
            mosse.append(round(abs(y1['y'] - y0['y']), 1))
            alte.append(y0['height'])
        controlla(max(mosse) <= 1, 'telefono: la riga premuta non si sposta', mosse)
        controlla(min(alte) >= 44, 'telefono: righe alte almeno 44 px', min(alte))
        controlla(abs(tel.evaluate('document.getElementById("mappa").getBoundingClientRect().top')) < 1, 'telefono: la mappa resta in cima')
        # calendario e condivisione del passaggio aperto
        aperto = tel.locator('#passi .scelto')
        with tel.expect_download() as dw:
            aperto.locator('[data-fa=cal]').tap()
        ics = pathlib.Path(dw.value.path()).read_bytes().decode('utf-8')
        s = tel.evaluate('({v0:stasera.scelto.v0,v1:stasera.scelto.v1,id:stasera.scelto.O.id})')
        fmt = lambda ms: datetime.datetime.fromtimestamp(ms // 1000, datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        controlla('DTSTART:' + fmt(s['v0']) in ics and 'DTEND:' + fmt(s['v1']) in ics and ics.count('\r\n') == ics.count('\n') and max(len(r.encode()) for r in ics.split('\r\n')) <= 75 and 'TRIGGER:-PT10M' in ics, 'file del calendario', '%d righe' % ics.count('\n'))
        aperto.locator('[data-fa=cond]').tap()
        cond = tel.evaluate('window.__cond')
        controlla('Roma' in cond['text'] and 's=%d' % s['id'] in cond['url'], 'condividi', cond['text'])
        # un'altra città, con il suo fuso
        tel.evaluate('scrollTo(0,0)')
        tel.tap('#q')
        tel.fill('#q', 'new york')
        tel.locator('#ql li').first.tap()
        tel.wait_for_function(PRONTA + '&&stasera.P.tz==="America/New_York"')
        salvato = json.loads(tel.evaluate('localStorage.getItem("atlante-osservatore")'))
        controlla(salvato['tz'] == 'America/New_York' and abs(salvato['lat'] - 40.71) < 0.05 and salvato['minEl'] == 10, 'la città cercata si salva con il suo fuso', salvato['place'])
        ny = tel.evaluate('[stasera.N.tram,document.getElementById("sole").textContent]')
        ora = datetime.datetime.fromtimestamp(ny[0] / 1000 - 5 * 3600 + 30, datetime.timezone.utc).strftime('%H:%M')
        controlla(ora in ny[1] or datetime.datetime.fromtimestamp(ny[0] / 1000 - 5 * 3600, datetime.timezone.utc).strftime('%H:%M') in ny[1] or datetime.datetime.fromtimestamp(ny[0] / 1000 - 4 * 3600, datetime.timezone.utc).strftime('%H:%M') in ny[1], 'gli orari sono nel fuso del luogo', ny[1][:60])
        # il collegamento di prima riporta a Roma e allo stesso passaggio, senza toccare il luogo salvato
        tel.goto('about:blank')
        tel.goto(cond['url'].replace('stasera.html', 'stasera.html?test', 1))
        tel.wait_for_function(PRONTA)
        q = tel.evaluate('({id:stasera.scelto&&stasera.scelto.O.id,v0:stasera.scelto&&stasera.scelto.v0,q:document.getElementById("q").value,s:JSON.parse(localStorage.getItem("atlante-osservatore")).tz})')
        controlla(q['id'] == s['id'] and abs(q['v0'] - s['v0']) < 3000 and q['q'] == 'Roma, IT' and q['s'] == 'America/New_York', 'collegamento condiviso', q)
        # le altre notti
        for _ in range(6):
            tel.tap('#dopo')
            tel.wait_for_function(PRONTA)
        controlla(tel.is_disabled('#dopo') and tel.is_enabled('#prima') and 'Mancano ancora' in tel.inner_text('#msg'), 'sette notti', tel.inner_text('#notte').replace('\n', ' '))
        ctx.close()
        ctx = contesto(br, URL, viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, locale='en-GB', timezone_id='Europe/London', service_workers='block')
        ctx.add_init_script(OROLOGIO)
        en = osserva(ctx.new_page(), URL, problemi)
        en.goto(URL + 'stasera.html?test')
        en.wait_for_function(PRONTA)
        en.tap('#deb')
        testo = en.inner_text('body')
        ital = sorted(set(re.findall(r'\b(passaggi|notte|Luna|Sole|della|sopra|cielo|verso|fino|Stazione|alle|sono|che|il)\b', testo)))
        controlla(not ital and 'Tonight' in testo, 'inglese', ital or 'nessuna parola italiana')
        en.screenshot(path=str(FOTO / 'stasera-inglese.png'))
        br.close()
    finally:
        ferma_server(proc)
fine(R, problemi)
