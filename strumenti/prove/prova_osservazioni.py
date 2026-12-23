#!/usr/bin/env python3
"""Prove di «Dalle osservazioni all'orbita» (osservazioni.html) in un browser vero.   Uso: python3 strumenti/prove/prova_osservazioni.py [cartella del sito] [cartella delle immagini] [conti|pagina]

1. Misure fatte qui (python-sgp4, posto sulla Terra che gira e tempo della luce rifatti da capo, errori a caso) e scritte nella pagina a mano: sette satelliti,
   dalla quota più bassa alla geostazionaria, radar, telescopio e occhio. L'orbita trovata è quella vera entro l'incertezza che la pagina dichiara, ed è la stessa
   dei minimi quadrati rifatti qui con NumPy, incertezze comprese. Il TLE che la pagina scrive, letto da python-sgp4, porta il satellite nello stesso posto.
2. Le stesse misure riferite alle stelle (ascensione retta e declinazione J2000, con precessione, nutazione e aberrazione rifatte qui) e nel formato IOD;
   un orologio che sbaglia; un satellite che accende i motori fra due passaggi.
3. L'incertezza è onesta: su molti satelliti veri scelti a caso l'errore vero sta entro una deviazione standard due volte su tre.
4. «Che cos'era?»: passaggi veri, visibili a occhio nudo, raccontati male (direzioni sbagliate di otto gradi, ora di un minuto): il satellite giusto
   esce quasi sempre per primo.
5. Cerere: con le tre misure di Gauss il punto del cielo rifatto qui dagli elementi, contro quello di JPL Horizons del 7 e del 31 dicembre 1801.
6. La pagina: tasti che non si spostano, cerchi trascinati con il dito, copia nel riquadro, collegamento, telefono, inglese.
Serve: playwright, sgp4, numpy."""
import datetime, json, math, pathlib, re, sys

import numpy as np
from playwright.sync_api import sync_playwright
from sgp4.api import Satrec, WGS72

from comune import ARGOMENTI_CHROMIUM, TEMPO_MAX_MS, avvia_server, contesto, ferma_server, fine, osserva

SITO = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else '.').resolve()
FOTO = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else '/tmp/schermate')
PARTE = sys.argv[3] if len(sys.argv) > 3 else ''
FOTO.mkdir(parents=True, exist_ok=True)
problemi = []
R = {'controlli': 0, 'non passati': [], 'problemi nella pagina': problemi}
D2R, R2D, AS, GIORNO, LUCE, RT = math.pi / 180, 180 / math.pi, math.pi / 648000, 86400e3, 299792.458, 6378.137


def controlla(ok, nome, dettaglio=''):
    R['controlli'] += 1
    print('  %s  %s%s' % ('ok' if ok else 'NO', nome, ': %s' % (dettaglio,) if dettaglio != '' else ''), flush=True)
    if not ok:
        R['non passati'].append('%s: %s' % (nome, dettaglio))


# ---------- calcolo indipendente: millisecondi UTC dal 1970, chilometri, assi di SGP4 (TEME) ----------
EOP = json.loads((SITO / 'data' / 'eop.json').read_text())
EU, EX, EY = (np.cumsum(EOP[k]) * EOP[s] for k, s in (('u', 'su'), ('x', 'sp'), ('y', 'sp')))


def rot(ms):
    """matrice da Terra ad assi di SGP4: tempo siderale con UT1, più il moto del polo"""
    d = ms / GIORNO + 40587 - EOP['mjd0']
    k = min(len(EU) - 2, int(d))
    f = min(1.0, d - k)
    du, xp, yp = (v[k] + f * (v[k + 1] - v[k]) for v in (EU, EX, EY))
    T = (ms / GIORNO + 2440587.5 + du / 86400 - 2451545) / 36525
    g = math.radians(((67310.54841 + (876600 * 3600 + 8640184.812866) * T + 0.093104 * T * T - 6.2e-6 * T ** 3) % 86400) / 240)
    xp, yp = xp * AS, yp * AS
    Z = np.array([[math.cos(g), -math.sin(g), 0], [math.sin(g), math.cos(g), 0], [0, 0, 1]])
    return Z @ np.array([[1, 0, -xp], [0, 1, yp], [xp, -yp, 1]])


class Luogo:
    def __init__(s, lat, lon, h):
        s.lat, s.lon, s.h = lat, lon, h
        a, o, f = lat * D2R, lon * D2R, 1 / 298.257223563
        N = RT / math.sqrt(1 - f * (2 - f) * math.sin(a) ** 2)
        s.x = np.array([(N + h / 1e3) * math.cos(a) * math.cos(o), (N + h / 1e3) * math.cos(a) * math.sin(o), (N * (1 - f) ** 2 + h / 1e3) * math.sin(a)])
        s.B = np.array([[-math.sin(o), math.cos(o), 0], [-math.sin(a) * math.cos(o), -math.sin(a) * math.sin(o), math.cos(a)], [math.cos(a) * math.cos(o), math.cos(a) * math.sin(o), math.sin(a)]])

    def dove(s, ms):
        M = rot(ms)
        return M @ s.x, s.B @ M.T                            # posizione e matrice da assi di SGP4 a est, nord, su


def stato(sat, ms):
    e, r, v = sat.sgp4(2440587.5, ms / GIORNO)
    return (None, None) if e else (np.array(r), np.array(v))


def vista(sat, S, ms, luce):
    """vettore dal posto al satellite; con luce=True il satellite è dov'era quando la luce è partita"""
    P, _ = S.dove(ms)
    r = stato(sat, ms)[0]
    if r is None:
        return None
    if luce:
        r = stato(sat, ms - np.linalg.norm(r - P) / LUCE * 1e3)[0]
        if r is None:
            return None
    return r - P


def altezza(sat, S, ms):
    P, B = S.dove(ms)
    r = stato(sat, ms)[0]
    if r is None:
        return -9
    v = B @ (r - P)
    return math.asin(v[2] / np.linalg.norm(v))


def passaggi(sat, S, da, quanti, minimo=15 * D2R, giorni=6, buono=lambda ms: True):
    out, x, inizio = [], da, None
    passo = 30e3 if sat.no_kozai > 0.03 else 240e3
    while x < da + giorni * GIORNO and len(out) < quanti:
        su = altezza(sat, S, x) > minimo and buono(x)
        if su and inizio is None:
            inizio = x
        if inizio is not None and (not su or x - inizio > 6 * 3600e3):
            if x - inizio > 150e3:
                out.append((inizio, x - passo))
                if x - inizio > 6 * 3600e3:
                    x = inizio + GIORNO
            inizio = None
        x += passo
    return out


def verso(B, az, el):
    return B.T @ np.array([math.cos(el) * math.sin(az), math.cos(el) * math.cos(az), math.sin(el)])


def data(ms):
    return datetime.datetime.fromtimestamp(ms / 1e3, datetime.timezone.utc)


def quando(ms):
    return data(ms).strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]


# gli stessi minimi quadrati, con NumPy: moto medio, eccentricità e inclinazione in forma equinoziale, resistenza dell'aria presa dalla pagina
def equi(n, e, i, O, w, M):
    return np.array([n, e * math.cos(w + O), e * math.sin(w + O), math.tan(i / 2) * math.cos(O), math.tan(i / 2) * math.sin(O), M + w + O])


def classici(p):
    n, k, h, q, s, L = p
    e, i, O, W = math.hypot(h, k), 2 * math.atan(math.hypot(q, s)), math.atan2(s, q), math.atan2(h, k)
    return n, e, i, O % (2 * math.pi), (W - O) % (2 * math.pi), (L - W) % (2 * math.pi)


def satellite(p, b, ms):
    n, e, i, O, w, M = classici(p)
    s = Satrec()
    s.sgp4init(WGS72, 'i', 99999, ms / GIORNO + 2440587.5 - 2433281.5, b, 0, 0, e, w, i, M, n, O)
    return s


def scarti(p, b, ms0, S, mis, luce):
    s, y = satellite(p, b, ms0), []
    for ms, u, d, sa, sd in mis:
        v = vista(s, S, ms, luce)
        B = S.dove(ms)[1]
        l, m = B @ (v / np.linalg.norm(v)), B @ u
        a, az = math.asin(m[2]), math.atan2(m[0], m[1])
        y += [((math.atan2(l[0], l[1]) - az + math.pi) % (2 * math.pi) - math.pi) * math.cos(a) / sa, (math.asin(l[2]) - a) / sa]
        if d is not None:
            y.append((np.linalg.norm(v) - d) / sd)
    return np.array(y)


PASSI = np.array([2e-8, 2e-7, 2e-7, 2e-7, 2e-7, 2e-7])


def minimi(p, b, ms0, S, mis, luce):
    for _ in range(12):
        y = scarti(p, b, ms0, S, mis, luce)
        J = np.array([(scarti(p + h * e, b, ms0, S, mis, luce) - scarti(p - h * e, b, ms0, S, mis, luce)) / (2 * h) for h, e in zip(PASSI, np.eye(6))]).T
        c = np.linalg.norm(J, axis=0)
        dp = -np.linalg.lstsq(J / c, y, rcond=None)[0] / c
        p = p + dp
        if np.max(np.abs(dp * c)) < 1e-3:
            break
    return p, np.linalg.inv((J / c).T @ (J / c)) / np.outer(c, c), scarti(p, b, ms0, S, mis, luce)


def prevista(p, P, b, ms0, ms, sb=0):
    """incertezza della posizione all'istante ms, lungo raggio, percorso e lato; sb è quella della resistenza dell'aria, se non è fra le incognite"""
    r, v = stato(satellite(p, b, ms0), ms)
    x = r / np.linalg.norm(r)
    w = np.cross(r, v)
    w /= np.linalg.norm(w)
    A = np.array([x, np.cross(w, x), w])
    G = np.array([(stato(satellite(p + h * e, b, ms0), ms)[0] - stato(satellite(p - h * e, b, ms0), ms)[0]) / (2 * h) for h, e in zip(PASSI, np.eye(6))]).T
    B = A @ (stato(satellite(p, b + 2e-6, ms0), ms)[0] - stato(satellite(p, b - 2e-6, ms0), ms)[0]) / 4e-6 * sb
    return np.sqrt(np.diag(A @ G @ P @ G.T @ A.T) + B * B), A


# le stelle: dagli assi di SGP4 a J2000 (precessione IAU 1976, termini principali della nutazione, aberrazione annua)
def j2000(u, ms):
    T = (ms / GIORNO + 2440587.5 + 69.2 / 86400 - 2451545) / 36525
    L, l, Mm, O, Ms = (math.radians(x) for x in (280.4665 + 36000.7698 * T, 218.3165 + 481267.8813 * T, 134.963 + 477198.8676 * T, 125.04452 - 1934.136261 * T, 357.5277 + 35999.0503 * T))
    dp = -17.1996 * math.sin(O) - 1.3187 * math.sin(2 * L) - 0.2274 * math.sin(2 * l) + 0.2062 * math.sin(2 * O) + 0.1426 * math.sin(Ms) + 0.0712 * math.sin(Mm) - 0.0517 * math.sin(2 * L + Ms) - 0.0386 * math.sin(2 * l - O)
    de = 9.2025 * math.cos(O) + 0.5736 * math.cos(2 * L) + 0.0977 * math.cos(2 * l) - 0.0895 * math.cos(2 * O) + 0.0224 * math.cos(2 * L + Ms) + 0.02 * math.cos(2 * l - O)
    e0 = math.radians(23.4392911 - 0.0130042 * T)
    e1 = e0 + de * AS
    X = lambda a: np.array([[1, 0, 0], [0, math.cos(a), math.sin(a)], [0, -math.sin(a), math.cos(a)]])
    Y = lambda a: np.array([[math.cos(a), 0, -math.sin(a)], [0, 1, 0], [math.sin(a), 0, math.cos(a)]])
    Z = lambda a: np.array([[math.cos(a), math.sin(a), 0], [-math.sin(a), math.cos(a), 0], [0, 0, 1]])
    ze, z, th = ((a * T + b * T * T + c * T ** 3) * AS for a, b, c in ((2306.2181, 0.30188, 0.017998), (2306.2181, 1.09468, 0.018203), (2004.3109, -0.42665, -0.041833)))
    N = X(-e1) @ Z(-dp * AS) @ X(e0)
    P = Z(-z) @ Y(th) @ Z(-ze)
    vera = Z(-dp * AS * math.cos(e1)) @ u                       # dall'equinozio medio di SGP4 a quello vero
    g = P.T @ N.T @ vera
    ls = L + (1.9146 * math.sin(Ms) + 0.02 * math.sin(2 * Ms)) * D2R
    pe, k, e = math.radians(102.937 + 1.7195 * T), 20.49552 * AS, 0.016709
    v = k * np.array([math.sin(ls) - e * math.sin(pe), -(math.cos(ls) - e * math.cos(pe)) * math.cos(e0), -(math.cos(ls) - e * math.cos(pe)) * math.sin(e0)])
    s = g - (P.T @ v)
    s /= np.linalg.norm(s)
    return math.atan2(s[1], s[0]) % (2 * math.pi), math.asin(s[2])


def sole(ms):
    """Sole (unità astronomiche) nell'equatore della data: Meeus, «Astronomical Algorithms», cap. 25 (0,01°)"""
    T = (ms / GIORNO + 2440587.5 + 69.2 / 86400 * (ms > 0) - 2451545) / 36525
    M = math.radians(357.52911 + 35999.05029 * T - 0.0001537 * T * T)
    C = (1.914602 - 0.004817 * T - 0.000014 * T * T) * math.sin(M) + (0.019993 - 0.000101 * T) * math.sin(2 * M) + 0.000289 * math.sin(3 * M)
    l, e, x = math.radians(280.46646 + 36000.76983 * T + 0.0003032 * T * T + C), 0.016708634 - 0.000042037 * T, math.radians(23.4392911 - 0.0130042 * T)
    return 1.000001018 * (1 - e * e) / (1 + e * math.cos(M + C * D2R)) * np.array([math.cos(l), math.cos(x) * math.sin(l), math.sin(x) * math.sin(l)])


def buio(sat, S, ms):
    """cielo scuro (Sole 6° sotto l'orizzonte) e satellite illuminato"""
    q = sole(ms)
    q /= np.linalg.norm(q)
    r = stato(sat, ms)[0]
    if r is None or S.dove(ms)[1][2] @ q > math.sin(-6 * D2R):
        return False
    k = r @ q
    return k > 0 or np.linalg.norm(r - k * q) > RT


def magnitudine(sat, S, da, a, m):
    """la più luminosa fra due istanti: m è quella a 1000 km con il Sole di lato, sfera diffondente"""
    out = 99
    for ms in np.arange(da, a + 1, 20e3):
        v, q = vista(sat, S, ms, False), sole(ms)
        d = np.linalg.norm(v)
        f = math.acos(max(-1, min(1, -(v @ q) / d / np.linalg.norm(q))))
        out = min(out, m + 5 * math.log10(d / 1000) - 2.5 * math.log10(max(1e-6, (math.pi - f) * math.cos(f) + math.sin(f))))
    return out


SAT = {
    'ISS': ('1 25544U 98067A   26354.80248597  .00003030  00000+0  61201-4 0  9992', '2 25544  51.6321  96.4588 0006895 150.0174 210.1211 15.49933219600680'),
    'Hubble': ('1 20580U 90037B   26354.94270860  .00002414  00000+0  67155-4 0  9998', '2 20580  28.4722 242.3205 0002331  62.3183 297.7650 15.32665544817230'),
    'Sentinel-2A': ('1 40697U 15028A   26354.92778031 -.00000241  00000+0 -75382-4 0  9996', '2 40697  98.5635  67.0347 0001208  88.3625 271.7696 14.30818285600435'),
    'Galileo 24': ('1 43567U 18060D   26354.67361304 -.00000061  00000+0  00000+0 0  9996', '2 43567  57.0970 336.7393 0005996 292.6230  67.3180  1.70475345 52358'),
    'Meridian 7': ('1 40296U 14069A   26354.62103541  .00000305  00000+0  00000+0 0  9999', '2 40296  63.4537 197.3717 6588936 269.2212  20.7951  2.00604860 88977'),
    'Astra 1P': ('1 60086U 24115A   26354.46823426  .00000145  00000+0  00000+0 0  9996', '2 60086   0.0564 346.3989 0005217 277.9708  12.4631  1.00260367  9061'),
}
DA = datetime.datetime(2026, 12, 21, 0, 0, tzinfo=datetime.timezone.utc).timestamp() * 1e3
STRU = {'radar': (0.03 * D2R, 0.03, False), 'tel': (5 * AS, None, True), 'occhio': (1 * D2R, None, True)}
ROMA, SIDNEY, NAIROBI, TROMSO = Luogo(41.9, 12.5, 50), Luogo(-33.87, 151.21, 40), Luogo(-1.29, 36.82, 1700), Luogo(69.65, 18.96, 10)


def misure(sat, S, tipo, np_, nm, seme, sat2=None, dal=99):
    """[(ms, direzione vera più errori, distanza, errori)] ; sat2: il satellite dopo la manovra, dal passaggio numero dal"""
    g = np.random.default_rng(seme)
    sa, sd, luce = STRU[tipo]
    out = []
    for k, (a, b) in enumerate(passaggi(sat, S, DA, np_)):
        for j in range(nm):
            ms = round(a + (b - a) * (j + 0.5) / nm)
            v = vista(sat2 if k >= dal else sat, S, ms, luce)
            B = S.dove(ms)[1]
            w = B @ (v / np.linalg.norm(v))
            el = math.asin(w[2]) + sa * g.normal()
            az = math.atan2(w[0], w[1]) + sa * g.normal() / math.cos(el)
            out.append((ms, verso(B, az, el), np.linalg.norm(v) + sd * g.normal() if sd else None, sa, sd))
    return out


def righe(S, mis):
    t = []
    for ms, u, d, _, _ in mis:
        w = S.dove(ms)[1] @ u
        t.append('%s  %.5f  %.5f%s' % (quando(ms), math.degrees(math.atan2(w[0], w[1])) % 360, math.degrees(math.asin(w[2])), '  %.4f' % d if d is not None else ''))
    return '\n'.join(t)


CHIEDI = '''async ([S, testo, st, di, se]) => { const Q = window.osservazioni, O = Q.OSS, $ = id => document.getElementById(id);
  Object.assign(Q.LU, S); delete Q.LU._x; await Q.rotazione; for (const [k, v] of Object.entries({ og: 'mie', st, di, ou: 'utc', se: String(se), mi: testo })) $(k).value = v; await Q.runO();
  const X = Q.X; if (!X.R || !X.R.F) return { msg: $('msgO').textContent }; const F = X.R.F, q = F.q, z = X.M[X.M.length - 1].ms, D = 864e5, s = O.sgp4(O.rec(q), z), s1 = O.sgp4(O.rec(q), z + D), f = g => O.incerto(F, g);
  return { msg: $('msgO').textContent, q: [q.n, q.e, q.i, q.O, q.w, q.M, q.b, q.ms], np: F.np, rms: F.rms, tondo: !!F.tondo, usate: X.R.usate.length, z, r: s.r, r1: s1.r, e0: O.ellisse(F, z, X.R.sb || 0), e1: O.ellisse(F, z + D, X.R.sb || 0), sn: f(x => x.n), si: f(x => x.i), se: f(x => x.e), sb: X.R.sb || 0, fuori: X.R.fuori.map(m => m.ms), tle: X.tle, righe: $('outO').innerText }; }'''


def luogo(S):
    return {'lat': S.lat, 'lon': S.lon, 'h': S.h, 'place': '', 'tz': 'UTC'}


porta, proc = avvia_server(SITO, 8792)
URL = f'http://localhost:{porta}/'
try:
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=ARGOMENTI_CHROMIUM)
        if PARTE != 'pagina':
            ctx = contesto(br, URL, viewport={'width': 1280, 'height': 900}, locale='it-IT', timezone_id='Europe/Rome', service_workers='block')
            pc = ctx.new_page()
            osserva(pc, URL, problemi)
            esito = []
            pc.on('console', lambda m: esito.append(m.text) if m.text.startswith('selfTest') else None)
            pc.goto(URL + 'osservazioni.html?test', wait_until='load', timeout=TEMPO_MAX_MS)
            pc.wait_for_function('window.osservazioni && window.osservazioni.X.R', timeout=TEMPO_MAX_MS)
            for _ in range(100):
                if esito:
                    break
                pc.wait_for_timeout(200)
            controlla(esito and 'ALL OK' in esito[0], 'esempi dei libri (Curtis, Vallado) nella pagina', esito[:1])

            # ---- 1. sette satelliti misurati qui, l'orbita trovata dalla pagina
            CASI = [('ISS', ROMA, 'radar', 1, 12), ('ISS', ROMA, 'tel', 3, 8), ('Hubble', NAIROBI, 'radar', 2, 10), ('Sentinel-2A', TROMSO, 'tel', 2, 10), ('Sentinel-2A', SIDNEY, 'occhio', 2, 20), ('Galileo 24', SIDNEY, 'tel', 2, 12),
                    ('Meridian 7', ROMA, 'tel', 2, 12), ('Astra 1P', ROMA, 'radar', 2, 8), ('Astra 1P', NAIROBI, 'tel', 2, 10)]
            peggio = 0
            for k, (nome, S, tipo, np_, nm) in enumerate(CASI):
                vero = Satrec.twoline2rv(*SAT[nome])
                mis = misure(vero, S, tipo, np_, nm, 40 + k)
                r = pc.evaluate(CHIEDI, [luogo(S), righe(S, mis), tipo, 'ae', 0])
                etichetta = '%s, %s, %s' % (nome, {'radar': 'radar', 'tel': 'telescopio', 'occhio': 'occhio'}[tipo], '%d passaggi' % np_ if np_ > 1 else 'un passaggio')
                if 'q' not in r or len(mis) != np_ * nm:
                    controlla(False, etichetta, r.get('msg'))
                    continue
                n, e, i, O, w, M, b, ms0 = r['q']
                p, P, y = minimi(equi(n, e, i, O, w, M), b, ms0, S, mis, STRU[tipo][2]) if r['np'] == 6 else (equi(n, e, i, O, w, M), None, None)
                z = r['z']
                d0 = np.linalg.norm(stato(satellite(p, b, ms0), z)[0] - r['r'])
                rv, vv = stato(vero, z)
                s0, A = (np.array(r['e0']), prevista(p, np.eye(6) * 0, b, ms0, z)[1])
                errore = A @ (np.array(r['r']) - rv)
                zeta = np.abs(errore) / s0
                t = Satrec.twoline2rv(r['tle'][1], r['tle'][2], WGS72)
                dt = np.linalg.norm(stato(t, z)[0] - r['r'])
                buono = r['usate'] == len(mis) and np.max(zeta) < 3.8 and 0.5 < r['rms'] < 1.5 and dt < (0.05 if np.linalg.norm(rv) < 9000 else 0.3)
                testo = 'errore vero %s km, previsto %s km' % (np.round(np.abs(errore), 3), np.round(s0, 3))
                if P is not None and not r['tondo']:
                    s1, _ = prevista(p, P, b, ms0, z, r['sb'])
                    buono = buono and d0 < 0.05 * np.linalg.norm(s0) + 1e-4 and np.max(np.abs(s1 / s0 - 1)) < 0.03 and abs(math.sqrt(P[0, 0]) / r['sn'] - 1) < 0.03
                    testo += '; rifatto qui: a %.1f m, incertezza uguale entro %.1f%%' % (d0 * 1e3, 100 * np.max(np.abs(s1 / s0 - 1)))
                peggio = max(peggio, np.max(zeta))
                controlla(buono, etichetta, testo)
                controlla('NaN' not in r['righe'] and 'undefined' not in r['righe'] and 'Infinity' not in r['righe'], etichetta + ', righe pulite')

            # ---- 2. riferite alle stelle, formato IOD, orologio, motori
            iss = Satrec.twoline2rv(*SAT['ISS'])
            mis = misure(iss, ROMA, 'tel', 2, 10, 7)
            G = [(ms, *j2000(u, ms)) for ms, u, *_ in mis]
            d = pc.evaluate('G=>G.map(([ms,a,d])=>window.osservazioni.stelle(a,d,ms))', G)
            s = max(np.linalg.norm(np.cross(a, m[1])) / AS for a, m in zip(d, mis))
            controlla(s < 0.35, 'da J2000 agli assi di SGP4: precessione, nutazione e aberrazione rifatte qui', '%.2f″ di differenza al massimo' % s)
            sess = lambda x, n: '%s%02d:%02d:%0*.*f' % ('-' if x < 0 else '', int(abs(x)), int(abs(x) * 60 % 60), n + 3, n, abs(x) * 3600 % 60)
            fuori = lambda r, vero: np.max(np.abs(prevista(equi(*r['q'][:6]), np.eye(6) * 0, r['q'][6], r['q'][7], r['z'])[1] @ (np.array(r['r']) - stato(vero, r['z'])[0])) / np.array(r['e0'])) if 'q' in r else 99
            r = pc.evaluate(CHIEDI, [luogo(ROMA), '\n'.join('%s  %s  %s' % (quando(ms), sess(a * R2D / 15, 3), sess(de * R2D, 2)) for ms, a, de in G), 'tel', 'rd', 0])
            controlla('q' in r and fuori(r, iss) < 3.8 and r['rms'] < 1.5, 'ascensione retta e declinazione', '%.1f volte l\'incertezza, scarti %.2f' % (fuori(r, iss), r.get('rms', 0)))

            def iod(ms, a, de):
                x, y = a * R2D / 15, abs(de) * R2D
                s10 = round(x * 36000) % 864000
                sy = round(y * 3600)
                return '25544 98 067A   4171 G %s 17 15 %02d%02d%03d%s%02d%02d%02d 58' % (data(ms).strftime('%Y%m%d%H%M%S%f')[:17], s10 // 36000, s10 // 600 % 60, s10 % 600, '-' if de < 0 else '+', sy // 3600, sy // 60 % 60, sy % 60)
            r = pc.evaluate(CHIEDI, [luogo(ROMA), '\n'.join(iod(*g) for g in G), 'tel', 'rd', 0])
            controlla('q' in r and fuori(r, iss) < 3.8 and r['rms'] < 1.6, 'righe in formato IOD', '%.1f volte l\'incertezza, scarti %.2f' % (fuori(r, iss), r.get('rms', 0)))
            caso = np.random.default_rng(3)
            storte = [(ms + round(250 * caso.normal()), *x) for ms, *x in mis]
            testo = '\n'.join(sorted('%s  %.5f  %.5f' % (quando(q[0]), *[math.degrees(z) for z in (lambda w: (math.atan2(w[0], w[1]) % (2 * math.pi), math.asin(w[2])))(ROMA.dove(m[0])[1] @ m[1])]) for q, m in zip(storte, mis)))
            senza, con = (pc.evaluate(CHIEDI, [luogo(ROMA), testo, 'tel', 'ae', x]) for x in (0, 0.25))
            controlla('q' in con and fuori(con, iss) < 3.8 and con['rms'] < 1.5 and (senza.get('rms', 99) > 5 or 'q' not in senza), 'orologio sbagliato di un quarto di secondo: con l\'errore dichiarato torna, senza la pagina avverte',
                      'scarti %.2f con, %.0f senza' % (con.get('rms', 0), senza.get('rms', 0)))
            q = equi(iss.no_kozai, iss.ecco, iss.inclo, iss.nodeo, iss.argpo, iss.mo)
            ms_e = (iss.jdsatepoch + iss.jdsatepochF - 2440587.5) * GIORNO
            dopo = satellite(q * np.array([1 - 0.0007, 1, 1, 1, 1, 1]), iss.bstar, ms_e)           # tre chilometri più in alto
            r = pc.evaluate(CHIEDI, [luogo(ROMA), righe(ROMA, misure(iss, ROMA, 'radar', 5, 6, 9, dopo, 3)), 'radar', 'ae', 0])
            controlla('motori' in r['msg'] and r['usate'] == 18 and r['rms'] < 1.6, 'il satellite accende i motori fra il terzo e il quarto passaggio: restano i primi tre', r['msg'])
            storta = righe(ROMA, misure(iss, ROMA, 'tel', 2, 8, 12)).split('\n')
            a = storta[5].split()
            storta[5] = ' '.join([a[0], a[1], '%.5f' % (float(a[2]) + 10), a[3]])                       # una cifra sbagliata nel copiare
            r = pc.evaluate(CHIEDI, [luogo(ROMA), '\n'.join(storta), 'tel', 'ae', 0])
            controlla('d\'accordo' in r['msg'] and a[1][:8] in r['msg'] and r['usate'] == 15 and fuori(r, iss) < 3.8, 'una riga copiata male: la pagina dice quale', r['msg'])

            # ---- 3. quanto vale l'incertezza dichiarata
            z = pc.evaluate('''async ()=>{ const Q=window.osservazioni, O=Q.OSS, D=O.D2R, C=(await (await fetch('data/active.txt')).text()).split('\\n').map(x=>x.replace(/\\r$/,'')), N=Math.floor(C.length/3), g=O.caso(2026), u=()=>{const x=g()*1e3; return x-Math.floor(x);}, out=[]; let falliti=0, casi=0, lento=0;
              for (let k=0; casi<66 && k<400; k++) { const j=Math.floor(u()*N)*3; if(!C[j+2]) continue; const q=O.daTle(C[j+1],C[j+2]), S={lat:-65+130*u(),lon:-180+360*u(),h:100}, tipo=['tel','radar','occhio'][k%3], I={tel:{s:5*D/3600,ott:true},radar:{s:0.03*D,sd:0.03},occhio:{s:D,ott:true}}[tipo];
                const r=O.rec(q), da=q.ms+O.GIORNO*u(), pp=O.passaggi(r,S,da,da+2.5*O.GIORNO,2,15,null).filter(p=>p[1]-p[0]>150e3), M=[]; if(pp.length<2) continue;
                for (const [a,b0] of pp) { const b=Math.min(b0,a+8*36e5); for(let i=0;i<15;i++){ const ms=Math.round(a+(b-a)*(i+0.5)/15), P=O.posto(S,ms), m={ms,P,s:I.s,ott:I.ott}, w=O.vede(r,m); if(!w) continue; const [az,el]=O.azel(P,w.x); m.u=O.verso(P,az+I.s*g()/Math.max(0.02,Math.cos(el)),el+I.s*g()); if(I.sd){m.d=w.d+I.sd*g(); m.sd=I.sd;} M.push(m);} }
                casi++; const t0=performance.now(), R=O.trova(M); lento=Math.max(lento,performance.now()-t0); if(!R.F||R.usate.length<M.length||R.F.rms>1.8){ falliti++; continue; } const ms=M[M.length-1].ms, s=O.ellisse(R.F,ms,R.sb||0), d=O.scarto(q,R.F.q,ms); if(s&&d) d.forEach((v,i)=>out.push(Math.abs(v)/s[i])); if(k%6===0) await new Promise(x=>setTimeout(x)); }
              return { casi, falliti, lento, out }; }''')
            q = np.array(z['out'])
            controlla(z['falliti'] <= 2 and z['casi'] >= 60 and 0.58 < np.mean(q < 1) < 0.86 and np.mean(q < 2) > 0.9 and np.mean(q < 3) > 0.96, 'satelliti a caso: orbita trovata, errore vero e incertezza dichiarata',
                      '%d su %d; entro 1 σ %.0f%%, 2 σ %.0f%%, 3 σ %.1f%%; il conto più lento %.0f ms' % (z['casi'] - z['falliti'], z['casi'], 100 * np.mean(q < 1), 100 * np.mean(q < 2), 100 * np.mean(q < 3), z['lento']))

            # ---- 4. che cos'era: passaggi visibili di satelliti luminosi, raccontati con gli errori di un testimone
            LUM = json.loads((SITO / 'data' / 'luminosi.json').read_text())['sat']
            g = np.random.default_rng(23)
            luoghi, casi, k = [ROMA, SIDNEY, NAIROBI, Luogo(51.5, -0.1, 20), Luogo(40.7, -74, 10), Luogo(-23.5, -46.6, 760)], [], 0
            while len(casi) < 48 and k < 1000:
                x, S = LUM[int(g.integers(len(LUM)))], luoghi[k % len(luoghi)]
                k += 1
                t = Satrec.twoline2rv(x[6], x[7])
                da = (t.jdsatepoch + t.jdsatepochF - 2440587.5) * GIORNO + GIORNO * (0.5 + g.random())
                pp = passaggi(t, S, da, 1, giorni=1.5, buono=lambda ms: buio(t, S, ms))
                if not pp or magnitudine(t, S, *pp[0], x[4]) > 4.5:
                    continue
                q = []
                for ms in pp[0]:
                    v = vista(t, S, ms, False)
                    w = S.dove(ms)[1] @ (v / np.linalg.norm(v))
                    h = math.asin(w[2])
                    q += [math.atan2(w[0], w[1]) + 8 * D2R * g.normal() / max(0.2, math.cos(h)), min(89 * D2R, max(2 * D2R, h + 7 * D2R * g.normal()))]
                casi.append((x[0], luogo(S), {'ms': round((pp[0][0] + 60e3 * g.normal()) / 60e3) * 60000, 'a1': q[0] % (2 * math.pi), 'h1': q[1], 'a2': q[2] % (2 * math.pi), 'h2': q[3], 'st': 1.5, 'mag': None}))
            posti = pc.evaluate('''async C=>{ const Q=window.osservazioni, o=[]; for (const [id,S,D] of C) { Object.assign(Q.LU,S); delete Q.LU._x; const r=await Q.identifica(D); o.push(r.L.findIndex(x=>x.o.id===id||(x.con||[]).includes(id))); } return o; }''', casi)
            primi, tre = sum(x == 0 for x in posti), sum(0 <= x < 3 for x in posti)
            controlla(len(casi) == 48 and primi >= 36 and tre >= 43, 'che cos\'era: il satellite giusto', 'primo %d volte su %d, nei primi tre %d' % (primi, len(casi), tre))

            # ---- 5. Cerere: dagli elementi trovati con le tre misure di Gauss al punto del cielo, contro JPL Horizons (ascensione retta e declinazione J2000 dal centro della Terra)
            c = pc.evaluate('''()=>{ const {CER,CE,mancaC}=window.osservazioni, o=CER.gauss(0,8,18), e=CER.elementi(o), v=CE.o, G=Date.UTC(1801,0,1)/864e5; CE.o=o; const m=[340,364].map(d=>mancaC(G+d)); CE.o=v; return { a:e.a, e:e.e, i:e.i, O:e.O, w:e.w, nu:e.nu, t:o.t, m }; }''')
            k2 = 2.9591220828559115e-4
            E0 = 2 * math.atan(math.sqrt((1 - c['e']) / (1 + c['e'])) * math.tan(c['nu'] / 2))
            M0, n = E0 - c['e'] * math.sin(E0), math.sqrt(k2 / c['a'] ** 3)

            def cerere(t):
                M = M0 + n * (t - c['t'])
                E = M
                for _ in range(30):
                    E -= (E - c['e'] * math.sin(E) - M) / (1 - c['e'] * math.cos(E))
                x, y = c['a'] * (math.cos(E) - c['e']), c['a'] * math.sqrt(1 - c['e'] ** 2) * math.sin(E)
                X = lambda a: np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
                Z = lambda a: np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
                return X(23.43929111 * D2R) @ Z(c['O']) @ X(c['i']) @ Z(c['w']) @ np.array([x, y, 0])

            def precessione(ms):                                                              # da J2000 all'equatore medio della data (IAU 1976)
                T = (ms / GIORNO + 2440587.5 - 2451545) / 36525
                ze, z, th = ((a * T + b * T * T + q * T ** 3) * AS for a, b, q in ((2306.2181, 0.30188, 0.017998), (2306.2181, 1.09468, 0.018203), (2004.3109, -0.42665, -0.041833)))
                Y = lambda a: np.array([[math.cos(a), 0, -math.sin(a)], [0, 1, 0], [math.sin(a), 0, math.cos(a)]])
                Z = lambda a: np.array([[math.cos(a), math.sin(a), 0], [-math.sin(a), math.cos(a), 0], [0, 0, 1]])
                return Z(-z) @ Y(th) @ Z(-ze)

            def dallaterra(ms):
                t, terra = ms / GIORNO, -precessione(ms).T @ sole(ms)
                x = cerere(t) - terra
                for _ in range(3):
                    x = cerere(t - np.linalg.norm(x) / 173.1446326846693) - terra
                return x / np.linalg.norm(x)

            ad = lambda a, d: np.array([math.cos(d) * math.cos(a), math.cos(d) * math.sin(a), math.sin(d)])
            G0 = datetime.datetime(1801, 1, 1, tzinfo=datetime.timezone.utc).timestamp() * 1e3
            mio = [math.acos(dallaterra(G0 + d * GIORNO) @ ad(a * D2R, b * D2R)) * R2D for d, a, b in ((340, 180.718557347, 10.755960875), (364, 187.0190252, 10.000457684))]
            controlla(max(abs(x - y) for x, y in zip(mio, c['m'])) < 0.015 and max(mio) < 0.5, 'Cerere, 7 e 31 dicembre 1801: quanto manca il punto calcolato da quello vero', 'rifatto qui %.3f° e %.3f°, nella pagina %.3f° e %.3f°' % (*mio, *c['m']))
            controlla(abs(c['a'] - 2.7661) < 0.02 and abs(c['e'] - 0.0806) < 0.005 and abs(c['i'] * R2D - 10.632) < 0.1 and abs(c['O'] * R2D - 83.63) < 0.2, 'Cerere, elementi con tre misure contro JPL', 'a %.4f, e %.4f, i %.3f°, nodo %.2f°' % (c['a'], c['e'], c['i'] * R2D, c['O'] * R2D))
            # le tre misure di Piazzi (Monatliche Correspondenz, settembre 1801): gli elementi trovati ci ripassano sopra
            sx = lambda q: (lambda a: a[0] + a[1] / 60 + a[2] / 3600)([float(x) for x in q.split()])
            PIAZZI = [(1, 1, '8 43 17.8', '51 47 48.8', '15 37 45.5'), (1, 21, '7 24 2.7', '51 38 34.1', '16 58 35.9'), (2, 11, '6 11 58.2', '54 16 38.1', '18 47 58.8')]
            lontano = []
            for m, giorno, ora, ar, de in PIAZZI:
                ms = datetime.datetime(1801, m, giorno, 12, tzinfo=datetime.timezone.utc).timestamp() * 1e3 + (sx(ora) - 13.3533 / 15) * 3600e3
                lontano.append(math.acos(min(1, (precessione(ms) @ dallaterra(ms)) @ ad(sx(ar) * D2R, sx(de) * D2R))) * R2D)
            controlla(max(lontano) < 0.03, 'Cerere: l\'orbita trovata ripassa per le tre misure di Piazzi', ['%.3f°' % x for x in lontano])
            ctx.close()

        # ---- 6. la pagina
        if PARTE != 'conti':
            pronta = 'window.osservazioni && window.osservazioni.X.R && window.osservazioni.X.R.F'
            scatola = lambda pg, sel: pg.evaluate('s=>{const r=document.querySelector(s).getBoundingClientRect(); return [r.x,r.y,r.width,r.height]}', sel)
            fermo = lambda x, y: max(abs(p - q) for p, q in zip(x, y)) <= 0.5
            ctx = contesto(br, URL, viewport={'width': 1280, 'height': 900}, locale='it-IT', timezone_id='Europe/Rome', service_workers='block', permissions=['clipboard-read', 'clipboard-write'])
            pc = ctx.new_page()
            osserva(pc, URL, problemi)
            pc.goto(URL + 'osservazioni.html?test&sat=20580', wait_until='load', timeout=TEMPO_MAX_MS)
            pc.wait_for_function(pronta + ' && window.osservazioni.X.V.id === 20580', timeout=TEMPO_MAX_MS)
            controlla(pc.input_value('#og') == 'alt', 'dal satellite scelto nel Cielo: si apre su quello', pc.evaluate('window.osservazioni.X.V.nome'))
            pc.goto('about:blank')
            pc.goto(URL + 'osservazioni.html?test', wait_until='load', timeout=TEMPO_MAX_MS)
            pc.wait_for_function(pronta, timeout=TEMPO_MAX_MS)
            pc.wait_for_timeout(600)
            segno = lambda: pc.inner_text('#outO') + pc.get_attribute('#ov', 'aria-pressed') + pc.inner_text('#tleC')
            for sel in ('#altri', '#ov', '#tleC'):
                pc.evaluate('s=>document.querySelector(s).scrollIntoView({block:"center"})', sel)
                pc.wait_for_timeout(250)
                prima, testo = scatola(pc, sel), segno()
                x, y, w, h = prima
                pc.mouse.click(x + w / 2, y + h / 2)
                pc.wait_for_timeout(700)
                controlla(fermo(prima, scatola(pc, sel)) and testo != segno(), 'il tasto %s risponde e resta fermo' % sel, scatola(pc, sel))
            t = pc.evaluate('navigator.clipboard.readText()').split('\n')
            somma = lambda l: sum(int(q) if q.isdigit() else q == '-' for q in l[:68]) % 10
            controlla(len(t) == 3 and all(len(l) == 69 and somma(l) == int(l[68]) for l in t[1:]), 'TLE copiato: due righe di 69 caratteri con la somma giusta', t[1:])
            pc.screenshot(path=str(FOTO / 'osservazioni-computer.png'))
            ctx.close()

            ctx = contesto(br, URL, viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, device_scale_factor=2, locale='it-IT', timezone_id='Europe/Rome', service_workers='block')
            tel = ctx.new_page()
            osserva(tel, URL, problemi)
            tel.goto(URL + 'stasera.html', wait_until='load', timeout=TEMPO_MAX_MS)
            tel.locator('a[href="osservazioni.html#m=che"]').click()
            tel.wait_for_selector('#outV .row', timeout=TEMPO_MAX_MS)
            controlla(tel.is_visible('#m-che') and 'Quasi di sicuro' in tel.inner_text('#outV'), 'da «Stasera» a «Che cos\'era?», con un esempio vero già riconosciuto', tel.inner_text('#outV').split('\n')[:2])
            tel.goto('about:blank')
            tel.goto(URL + 'osservazioni.html?test#m=che', wait_until='load', timeout=TEMPO_MAX_MS)
            tel.wait_for_selector('#outV .row', timeout=TEMPO_MAX_MS)
            tel.evaluate('document.querySelector("#vV").scrollIntoView({block:"start"})')
            tel.wait_for_timeout(300)
            cdp = ctx.new_cdp_session(tel)
            prima, giro, su = tel.evaluate('["a1","h1"].map(k=>+document.getElementById(k).value)'), tel.evaluate('window.osservazioni.CHE.giro'), tel.evaluate('scrollY')
            x, y, w, h = scatola(tel, '#p1')
            c0, c1 = tel.evaluate('(()=>{const r=document.querySelector("#vV").getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()')
            cx, cy, ax, ay = x + w / 2, y + h / 2, c0 + 0.3 * (x + w / 2 - c0), c1 + 0.3 * (y + h / 2 - c1)          # verso lo zenit
            cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': cx, 'y': cy}]})
            for f in (0.2, 0.4, 0.6, 0.8, 1):
                cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': cx + f * (ax - cx), 'y': cy + f * (ay - cy)}]})
                tel.wait_for_timeout(40)
            cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
            tel.wait_for_function('g=>window.osservazioni.CHE.giro>g', arg=giro, timeout=TEMPO_MAX_MS)
            dopo = tel.evaluate('["a1","h1"].map(k=>+document.getElementById(k).value)')
            controlla(dopo[1] > prima[1] + 15 and tel.evaluate('scrollY') == su and w >= 44 and h >= 44, 'telefono: il cerchio trascinato con il dito cambia direzione e altezza, la pagina non scorre', [prima, dopo, [w, h]])
            tel.wait_for_timeout(1200)
            tel.screenshot(path=str(FOTO / 'osservazioni-che.png'))
            tel.evaluate('location.reload()')
            tel.wait_for_function('window.osservazioni && document.querySelector("#outV .row")', timeout=TEMPO_MAX_MS)
            controlla(tel.evaluate('["a1","h1"].map(k=>+document.getElementById(k).value)') == dopo, 'telefono: ricaricando restano le risposte date', dopo)
            misura = '''()=>[document.documentElement.scrollWidth-innerWidth, [...document.querySelectorAll("main input:not([type=range]):not([type=checkbox]), main select, main button, main .btn")].filter(e=>e.offsetParent).map(e=>[e.id||e.textContent.slice(0,20),Math.round(e.getBoundingClientRect().height)]).filter(e=>e[1]<44)]'''
            piccoli = {}
            for m in ('tro', 'che', 'cer', 'info'):
                tel.click('#seg [data-m=%s]' % m)
                tel.wait_for_timeout(900)
                piccoli[m] = tel.evaluate(misura)
            controlla(all(v[0] <= 0 and not v[1] for v in piccoli.values()), 'telefono: niente scorre di lato, comandi alti almeno 44 px', piccoli)
            tel.click('#seg [data-m=cer]')
            tel.select_option('#c4', '4')
            tel.wait_for_timeout(500)
            storto = tel.inner_text('#outC').replace('\n', ' ')
            tel.click('#cg')
            tel.wait_for_timeout(500)
            dritto = tel.inner_text('#outC').replace('\n', ' ')
            gradi = lambda s: float(re.search(r'sbagli di\s+([\d.,]+)', s).group(1).replace(',', '.'))
            controlla(gradi(storto) > 1.5 and gradi(dritto) == 0.28, 'Cerere: con tre misure vicine si sbaglia di molto, con quelle di Gauss no', [gradi(storto), gradi(dritto)])
            tel.screenshot(path=str(FOTO / 'osservazioni-cerere.png'))
            tel.click('#seg [data-m=tro]')
            tel.wait_for_function(pronta, timeout=TEMPO_MAX_MS)
            tel.click('#mano')
            tel.wait_for_function(pronta + ' && document.querySelector("#og").value==="mie" && document.querySelector("#outO").textContent.includes("nel catalogo")', timeout=TEMPO_MAX_MS)
            controlla(tel.is_visible('#mi') and len(tel.input_value('#mi').split('\n')) == 20 and 'ISS' in tel.inner_text('#outO'), 'telefono: le misure copiate nel riquadro ridanno la Stazione', re.findall(r'Il più vicino[^\n]*\n+[^\n]*', tel.inner_text('#outO')))
            tel.fill('#mi', '2026-12-24 05:42:01 10 20\n05:43 12')
            tel.wait_for_function('document.querySelector("#msgO").textContent.includes("Riga 2")', timeout=TEMPO_MAX_MS)
            controlla(tel.inner_text('#outO').strip() == '', 'una riga incompleta: la pagina dice quale', tel.inner_text('#msgO'))
            ctx.close()

            ctx = contesto(br, URL, viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, locale='en-GB', timezone_id='Europe/Rome', service_workers='block')
            en = ctx.new_page()
            osserva(en, URL, problemi)
            en.goto(URL + 'osservazioni.html?test', wait_until='load', timeout=TEMPO_MAX_MS)
            en.wait_for_function(pronta, timeout=TEMPO_MAX_MS)
            testo = ''
            for m, attesa in (('tro', '#outO .row'), ('che', '#outV .row'), ('cer', '#outC .row'), ('info', '#m-info p')):
                en.click('#seg [data-m=%s]' % m)
                en.wait_for_selector(attesa, timeout=TEMPO_MAX_MS)
                en.wait_for_timeout(500)
                testo += en.inner_text('main') + '\n'
            ital = sorted(set(re.findall(r'\b(della|delle|dello|degli|quota|misure|misura|passaggio|passaggi|dopo|sotto|sopra|orbita|perché|con|una|quello|quella|giorno|vera|vero|alle|dal)\b', testo)))
            controlla(not ital and not re.search('NaN|undefined|Infinity', testo) and 'Time for one lap' in testo and 'Where to look for it' in testo, 'inglese', ital or 'nessuna parola italiana')
            ctx.close()
        br.close()
finally:
    ferma_server(proc)

fine(R, problemi)
