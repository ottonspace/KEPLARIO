#!/usr/bin/env python3
"""Prove della scheda «Radiazioni» (sistemi.html) in un browser vero.   Uso: python3 strumenti/prove/prova_radiazioni.py [cartella del sito] [cartella delle immagini] [conti|pagina]

1. Campo magnetico e guscio L in punti a caso, contro IRBEM-LIB, la libreria dell'ONERA.
2. Elettroni e protoni incontrati da sei orbite, contro IRBEM seguito punto per punto con NumPy; la dose che ne viene, contro il programma SHIELDOSE-2 del NIST.
3. Elettroni in orbita geostazionaria e del GPS contro IGE-2006 e MEO-V2 chiamati per tutto il ciclo solare; tempeste solari contro la tabella I-3 della norma ECSS-E-ST-10-04C.
4. La pagina: tasti che non si spostano, numeri impossibili, un satellite vero, collegamenti, telefono, inglese, un browser senza 3D, il file dei modelli che manca.
Serve: playwright, numpy, Linux x86-64: IRBEM e SHIELDOSE-2 stanno nella ruota di SpacePy, che prepara_dati.py scarica da PyPI."""
import ctypes, math, pathlib, statistics, sys, tempfile

import numpy as np
from playwright.sync_api import sync_playwright

from comune import ARGOMENTI_CHROMIUM, TEMPO_MAX_MS, avvia_server, contesto, ferma_server, fine, osserva

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'radiazioni'))
from prepara_dati import carica, intero, reale, scarica, vettore

SITO = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else '.').resolve()
FOTO = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else '/tmp/schermate')
PARTE = sys.argv[3] if len(sys.argv) > 3 else ''
FOTO.mkdir(parents=True, exist_ok=True)
problemi = []
R = {'controlli': 0, 'non passati': [], 'problemi nella pagina': problemi}
A, E2, MU, J2, ANNO = 6378.137, (2 - 1 / 298.257223563) / 298.257223563, 398600.4418, 1.08262668e-3, 31557600.
NT = 100000                 # dimensione fissa dei vettori di IRBEM
ORBITE = {'Stazione spaziale': (420, 420, 51.6, 0), 'Hubble': (525, 525, 28.5, 0), 'eliosincrona': (800, 800, 98.6, 0), 'GPS': (20180, 20180, 55, 0), 'trasferimento': (250, 35786, 6, 178), 'Molniya': (600, 39750, 63.4, 270)}


def controlla(ok, nome, dettaglio=''):
    R['controlli'] += 1
    print('  %s  %s%s' % ('ok' if ok else 'NO', nome, ': %s' % (dettaglio,) if dettaglio != '' else ''), flush=True)
    if not ok:
        R['non passati'].append('%s: %s' % (nome, dettaglio))


# ---------- riferimenti: IRBEM-LIB e SHIELDOSE-2 ----------
def interi(v):
    return v.ctypes.data_as(ctypes.POINTER(ctypes.c_int))


def geodetica(x, z):
    la = math.atan2(z, x * (1 - E2))
    for _ in range(30):
        n = A / math.sqrt(1 - E2 * math.sin(la) ** 2)
        la = math.atan2(z + n * E2 * math.sin(la), x)
    return la


def sposta(p):
    """il punto da dare a IRBEM perché calcoli il campo proprio in p: lui usa il raggio e la latitudine geodetica come se fosse quella geocentrica"""
    r = math.sqrt(sum(v * v for v in p))
    la = q = math.asin(p[2] / r)
    lo = math.atan2(p[1], p[0])
    for _ in range(40):
        q -= geodetica(r * 6371.2 * math.cos(q), r * 6371.2 * math.sin(q)) - la
    return r * math.cos(q) * math.cos(lo), r * math.cos(q) * math.sin(lo), r * math.sin(q)


def campo(L, nome, p):
    L.initize_()
    getattr(L, nome)()
    b = [ctypes.c_double() for _ in range(3)]
    L.get_intfield_(*[reale(v) for v in p], *[ctypes.byref(v) for v in b])
    return np.array([v.value for v in b])


def gusci(L, quale, punti, geodetici=False):
    """L di McIlwain e campo (nT) nei punti dati: assi geografici in raggi terrestri, oppure quota (km), latitudine geodetica e longitudine. quale: 2 Jensen e Cain 1960, 3 GSFC 12/66"""
    n, x = len(punti), np.zeros((3, NT))
    x[:, :n] = np.array(punti).T
    esce = [np.zeros(NT) for _ in range(6)]
    L.make_lstar1_(intero(n), intero(0), (ctypes.c_int * 5)(0, 0, 9, 9, quale), intero(0 if geodetici else 1), interi(np.full(NT, 1970 if quale == 3 else 1960, np.int32)), interi(np.full(NT, 1, np.int32)),
                   vettore(np.zeros(NT)), *[vettore(x[k].copy()) for k in range(3)], vettore(np.zeros(25 * NT)), *[vettore(v) for v in esce])
    return np.abs(esce[0][:n]), esce[2][:n]


def giro(o, n):
    """n punti a caso ben sparsi sull'orbita, sulle longitudini e (per le orbite allungate) sulla posizione del perigeo in un anno: raggio, latitudine, longitudine"""
    hp, ha, i, w = o
    a, e, i = A + (hp + ha) / 2, (ha - hp) / 2 / (A + (hp + ha) / 2), math.radians(i)
    M = 2 * np.pi * (np.arange(n) + .5) / n
    E = M.copy()
    for _ in range(50):
        E -= (E - e * np.sin(E) - M) / (1 - e * np.cos(E))
    nu, p = 2 * np.arctan2(np.sqrt(1 + e) * np.sin(E / 2), np.sqrt(1 - e) * np.cos(E / 2)), a * (1 - e * e) / A
    g = .75 * math.sqrt(MU / a ** 3) * J2 / p ** 2 * (5 * math.cos(i) ** 2 - 1) * ANNO if e > .005 else 0
    k = np.arange(n)
    u = nu + math.radians(w) + g * ((k * .41421356) % 1)
    return a * (1 - e * np.cos(E)), np.arcsin(math.sin(i) * np.sin(u)), 2 * np.pi * ((k * .7320508) % 1)


def flussi(L, o, richieste, n=16000):
    """flussi integrali medi lungo l'orbita, /cm² s. richieste: (modello, energie), con 1 AE-8 minimo, 2 AE-8 massimo, 3 AP-8 minimo, 4 AP-8 massimo, ognuno con il campo della sua epoca"""
    r, la, lo = giro(o, n)
    s, c = np.sin(la), np.cos(la)
    N = A / np.sqrt(1 - E2 * s * s)
    h = r - 6371.
    for _ in range(8):      # quota che, alla latitudine geodetica la, dà il raggio r (vedi sposta)
        x, z = (N + h) * c, (N * (1 - E2) + h) * s
        q = np.hypot(x, z)
        h -= (q - r) / ((x * c + z * s) / q)
    punti, campi, esce = np.stack([h, np.degrees(la), (np.degrees(lo) + 180) % 360 - 180], 1), {}, []
    for modello, energie in richieste:
        quale = 3 if modello == 4 else 2
        if quale not in campi:
            campi[quale] = gusci(L, quale, punti, True)
        l, b = campi[quale]
        ok, ll, bb, media = (l > 0) & (l < 20), np.zeros(NT), np.zeros(NT), []
        ll[:n], bb[:n] = np.where(ok, l, 0), np.where(ok, np.maximum(1, b * l ** 3 / 31165.3), 0)
        for k in range(0, len(energie), 25):
            pezzo = energie[k:k + 25]
            en, fl = np.zeros((25, 2)), np.zeros((25, NT))
            en[:len(pezzo), 0] = pezzo
            L.get_ae8_ap8_flux_(intero(n), intero(-modello), intero(3), intero(len(pezzo)), vettore(en), vettore(bb), vettore(ll), vettore(fl))
            media += list(np.where(fl > 0, fl, 0)[:len(pezzo), :n].mean(1))
        esce.append(np.array(media))
    return esce


def shieldose(L, z, protoni, elettroni, secondi):
    """dose in krad(Si) al centro di una sfera piena, dal programma vero: protoni, elettroni, raggi X. Spettri integrali (E, J), /cm² s"""
    def pendenze(E, J):
        d = (J[:-1] - J[1:]) / np.diff(E)
        ok = d > 0
        return np.sqrt(E[:-1] * E[1:])[ok], d[ok]

    def pieno(v, n):
        w = np.zeros(n)
        w[:len(v)] = v
        return vettore(w)
    (ep, p), (ee, e) = pendenze(*protoni), pendenze(*elettroni)
    esce, zz = [np.zeros(71 * 3) for _ in range(5)], np.geomspace(.04, 33, 71)
    if len(ep) < 5:
        ep, p = np.array([1.5, 3, 10, 30, 100]), np.full(5, 1e-30)
    L.shieldose2_(intero(3), intero(2), intero(71), intero(3), pieno(zz, 71), reale(ep[0]), reale(ep[-1]), reale(ep[0]), reale(ep[-1]), intero(1001), reale(ee[0]), reale(ee[-1]), intero(1001), intero(0), intero(len(ep)), intero(len(ee)),
                  reale(1), reale(secondi), pieno([], 301), pieno([], 301), pieno(ep, 301), pieno(p, 301), pieno(ee, 301), pieno(e, 301), *[vettore(v) for v in esce])
    return [np.exp(np.interp(np.log(z), np.log(zz), np.log(np.maximum(2 * d.reshape(3, 71)[2], 1e-30)))) / 1e3 for d in esce[1:4]]


# IRBEM dà i protoni solo fino a 300 MeV, la pagina legge la mappa fino a 400: per il confronto si tolgono quelli oltre 299
GIRA = """([o, caso, M]) => { const g = RAD.media(Object.assign({ M }, o), caso); let r; do r = g.next(); while (!r.done); r = r.value; const E = RAD.dati.ep, j = RAD.interp(E, r.jp, 299), z = [1, 3, 6, 10];
  const dose = R => { const B = RAD.bilancio(R, o, 'min', 0.95); return z.map(B.a); };
  return { e1: r.e1, p10: r.p10, tutta: dose(r), fino: dose(Object.assign({}, r, { jp: r.jp.map((v, k) => E[k] < 299 ? Math.max(0, v - j) : 0) })) }; }"""


def conti(page):
    page.evaluate('() => caricaRad().then(() => 1)')
    with tempfile.TemporaryDirectory() as tmp:
        scarica('spacepy', '0.8.0', lambda n: n.endswith('.whl') and 'manylinux' in n and 'x86_64' in n, tmp)
        L = carica(pathlib.Path(tmp))
    caso = np.random.default_rng(1964)
    print('Campo magnetico e gusci')
    for k, nome, quale, momento in (('jc', 'jensenandcain1960_', 2, 31033.52), ('gs', 'gsfc1266_', 3, 30875.10)):
        P = caso.normal(size=(60, 3))
        P *= (caso.uniform(1.03, 5, 60) / np.linalg.norm(P, axis=1))[:, None]
        B = np.array(page.evaluate('([k, P]) => P.map(p => Array.from(RAD.dati.B[k](...p)))', [k, P.tolist()]))
        Q = [sposta(p) for p in P]
        d = max(np.linalg.norm(b - campo(L, nome, q)) / np.linalg.norm(b) for b, q in zip(B, Q))
        l = np.array(page.evaluate('([k, P, M]) => P.map(p => RAD.coordinate(RAD.dati.B[k], ...p, M, 13)[0])', [k, P.tolist(), momento]))
        m = gusci(L, quale, Q)[0]
        ok = (l > 0) & (l < 10) & (m < 1e3)
        s = np.abs(l[ok] / m[ok] - 1)
        controlla(d < 5e-6 and ok.sum() > 40 and s.max() < .006, 'Jensen e Cain 1960' if quale == 2 else 'GSFC 12/66 nel 1970', 'campo entro %.0e, L entro %.2f %% in %d punti (metà entro %.2f %%)' % (d, 100 * s.max(), ok.sum(), 100 * np.median(s)))

    print('Sei orbite, un anno')
    EE, EP, z = np.geomspace(.05, 6.99, 75), np.geomspace(1.2, 299, 75), np.array([1., 3, 6, 10])
    for nome, o in ORBITE.items():
        a = A + (o[0] + o[1]) / 2
        q = dict(a=a, e=(o[1] - o[0]) / 2 / a, i=math.radians(o[2]), w=math.radians(o[3]), anni=1)
        for sole, me, mp in (('pru', 2, 3), ('max', 2, 4), ('min', 1, 3)):
            if sole != 'pru' and nome not in ('eliosincrona', 'trasferimento'):
                continue
            r = page.evaluate(GIRA, [q, sole, dict(jc=31033.52, gs=30875.10)])
            je, jp = flussi(L, o, ((me, np.append(EE, 1.)), (mp, np.append(EP, 10.))))
            P, E, B = shieldose(L, z, (EP, jp[:-1]), (EE, je[:-1]), ANNO)
            de, dp = r['e1'] / je[-1] - 1, r['p10'] / jp[-1] - 1 if jp[-1] > 0 else 0
            d = np.array(r['fino']) / (P + E + B) - 1
            controlla(abs(de) < .06 and abs(dp) < .02 and np.abs(d).max() < .04, '%s (%s)' % (nome, sole),
                      'elettroni oltre 1 MeV %.4g (%+.1f %%), protoni oltre 10 MeV %.4g (%+.1f %%), krad dietro 1, 3, 6, 10 mm: %s; sulle stesse energie %s %%' % (r['e1'], 100 * de, r['p10'], 100 * dp, ' '.join('%.3g' % v for v in r['tutta']), ' '.join('%+.1f' % (100 * v) for v in d)))

    print('Modelli europei e tempeste solari')
    for nome, o, f, quale, anno, e in (('geostazionaria', (35786, 35786, 0, 0), 'fly_in_ige1_', 3, 1990, [.1, .5, 1, 2, 4]), ('GPS', (20180, 20180, 55, 0), 'fly_in_meo_gnss1_', 2, 1990, [.3, .5, 1, 1.5, 2])):
        en, (basso, medio, alto) = np.zeros((50, 2)), [np.zeros(50) for _ in range(3)]
        en[:5, 0] = e
        getattr(L, f)(intero(anno), intero(11), intero(quale), intero(3), intero(5), vettore(en), vettore(basso), vettore(medio), vettore(alto))
        a = A + o[0]
        r = np.array(page.evaluate("([o, E]) => ['pru', 'max'].map(c => { const R = { je: new Float64Array(RAD.dati.ee.length).fill(1), e1: 1, me: 1 }, V = RAD.elettroniEuropei(R, o, c); return E.map(x => RAD.interp(RAD.dati.ee, V.je, x)); })", [dict(a=a, e=0, i=math.radians(o[2]), w=0, anni=11), e]))
        d = max(np.abs(r[0] / (4 * math.pi * alto[:5]) - 1).max(), np.abs(r[1] / (4 * math.pi * medio[:5]) - 1).max())
        controlla(d < .02, nome + ': elettroni in un ciclo intero', 'cinque energie, versione media e alta: differenza più grande %.2f %%' % (100 * d))
    tab, w = {(1, .5): (2.60e9, 3.26e8, 1.98e7), (1, .95): (3.51e10, 7.59e9, 7.09e8), (7, .95): (1.97e11, 5.29e10, 5.71e9)}, []      # ECSS, tabella I-3: oltre 10, 30, 100 MeV
    for (anni, c), v in tab.items():
        q = page.evaluate("([y, c]) => { const S = RAD.solari(y, 'max', c); return [10, 30, 100].map(e => RAD.interp(S.E, S.J, e)); }", [anni, c])
        w += [abs(x / y - 1) for x, y in zip(q, v)]
    controlla(max(w) < .006, 'protoni delle tempeste solari, tabella I-3', 'nove valori, differenza più grande %.1f %%' % (100 * max(w)))
    u = page.evaluate('() => [0.5, 0.9, 0.95, 0.99].map(RAD.quantile)')
    controlla(max(abs(x - statistics.NormalDist().inv_cdf(p)) for x, p in zip(u, (.5, .9, .95, .99))) < 1e-8, 'quantili della distribuzione normale')


def pronta(page):
    """dose, giorno e altre quote calcolati"""
    page.wait_for_function("() => rM && rG && !rLav && !document.querySelector('#out-rad').textContent.includes('…')", timeout=TEMPO_MAX_MS)


def posti(page, *cod):
    return page.evaluate("c => c.map(i => { const r = document.getElementById(i).getBoundingClientRect(); return [Math.round(r.left), Math.round(r.top + scrollY), Math.round(r.width), Math.round(r.height)]; })", cod)


def testo(page):
    return page.inner_text('#out-rad').replace('\u202f', ' ').replace('\xa0', ' ')


def pagina(b, base):
    print('La pagina, sul telefono')
    ctx = contesto(b, base, viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True, device_scale_factor=2, locale='it-IT')
    page = ctx.new_page()
    osserva(page, base, problemi)
    page.goto(base + 'sistemi.html#m=rad', timeout=TEMPO_MAX_MS)
    pronta(page)
    page.wait_for_function('() => R3 && R3.S && R3.giro.visible', timeout=TEMPO_MAX_MS)
    tasti = ('rP', 'rE', 'rPl', 'ex-rad', 'clr-rad')
    p0 = posti(page, *tasti)
    controlla(all(x[3] >= 43.5 for x in p0) and page.evaluate('() => document.documentElement.scrollWidth <= innerWidth'), 'tasti alti almeno 44 e niente che esce di lato', [x[3] for x in p0])
    mossi = []
    for t in ('rE', 'rP', 'rPl', 'rPl', 'rE', 'rP'):
        page.tap('#' + t)
        page.wait_for_timeout(200)
        if posti(page, *tasti) != p0:
            mossi.append(t)
    controlla(not mossi, 'premendo i tasti niente si sposta sotto il dito', mossi)
    page.evaluate("() => { const e = document.getElementById('rTm'); e.value = 720; e.dispatchEvent(new Event('input', { bubbles: true })); }")
    ora = page.evaluate("() => [rTau, rSuona, document.getElementById('rPl').textContent]")
    controlla(ora == [720, False, 'Riprendi'], 'il tempo si sposta con il dito e si ferma', ora)
    page.screenshot(path=str(FOTO / 'radiazioni-telefono.png'))
    s = page.evaluate("() => { const B = RAD.bilancio(rM, rO.o, rO.caso, rO.c), z = RAD.spessore(B, rO.lim / rO.mar); return [B.a(rO.z), B.a(z), rO.lim / rO.mar, durataRad(rO.lim / rO.mar), rO.o.anni]; }")
    controlla(abs(s[1] / s[2] - 1) < 1e-6 and (s[3] > s[4]) == (s[0] < s[2]), 'spessore e durata tornano con la dose', s)
    page.select_option('#ro', 'gps')
    page.wait_for_function("() => rO && Math.abs(rO.hp - 20180) < 1", timeout=TEMPO_MAX_MS)
    pronta(page)
    t = testo(page)
    controlla('MEO-V2' in t and 'fuori dalla loro zona' in t and page.input_value('#ri') == '55' and not page.evaluate('() => rEl'), 'GPS: modello europeo, niente protoni, e nel disegno resta quello che avevi scelto')
    page.fill('#rp', '40000')
    page.fill('#ra', '500')
    page.wait_for_function("() => document.querySelector('#msg-rad .msg')", timeout=TEMPO_MAX_MS)
    controlla(page.evaluate("() => [document.getElementById('ro').value, document.getElementById('ra').classList.contains('bad'), document.getElementById('out-rad').textContent]") == ['', True, ''], 'apogeo sotto il perigeo', page.inner_text('#msg-rad'))
    page.fill('#rp', '')
    page.wait_for_timeout(400)
    controlla('NaN' not in page.inner_text('main') and page.inner_text('#out-rad') == '', 'campo vuoto: nessun numero inventato', page.inner_text('#msg-rad'))
    strani, visti = [], 0
    for hp, ha, i, anni, z, lim in (('150', '', '0', '0,1', '0,1', '0,001'), ('100000', '', '90', '50', '27', '1'), ('300', '99000', '180', '1', '1', '1000000'), ('19000', '', '0', '15', '0,1', '5'), ('36000', '36200', '3', '20', '20', '0,01'), ('1500', '', '90', '3', '5', '')):
        page.evaluate("v => { K.fill(v); run(); }", dict(ro='', rp=hp, ra=ha, ri=i, rw='', ry=anni, rz=z, rl=lim, rm=''))
        page.wait_for_function("h => rO && Math.abs(rO.hp - h) < 1 && rM && !document.querySelector('#out-rad').textContent.includes('…')", arg=float(hp), timeout=TEMPO_MAX_MS)
        t = testo(page) + page.inner_text('#msg-rad')
        visti += 1
        if any(w in t for w in ('NaN', 'undefined', 'Infinity', 'null')) or 'krad' not in t:
            strani.append((hp, ha, t[:200]))
    controlla(not strani, 'sei missioni ai limiti dei campi', strani or visti)
    ctx.close()

    print('Un satellite vero, inglese, niente 3D, niente rete')
    ctx = contesto(b, base, viewport={'width': 1366, 'height': 900}, locale='en-US')
    page = ctx.new_page()
    osserva(page, base, problemi)
    page.goto(base + 'sistemi.html?sat=25544#m=rad&ry=7', timeout=TEMPO_MAX_MS)
    page.wait_for_function('() => rSat', timeout=TEMPO_MAX_MS)
    pronta(page)
    s = page.evaluate("() => [rO.hp, rO.i, rO.o.anni, document.getElementById('ro').value, rG.ora > 0]")
    t = testo(page)
    controlla(330 < s[0] < 460 and abs(s[1] - 51.63) < .1 and s[2:] == [7, '', True], 'la Stazione spaziale dal catalogo, con la durata scritta nel collegamento', s)
    tx = page.inner_text('#m-rad').lower()
    controlla('total dose' in tx and not [w for w in ('dose totale', 'elettroni', 'protoni', 'quota', 'anni', 'ore ', 'alluminio') if w in tx], 'tutto in inglese', '')
    page.screenshot(path=str(FOTO / 'radiazioni-computer.png'))
    ctx.close()
    ctx = contesto(b, base, viewport={'width': 1366, 'height': 900}, locale='it-IT')
    ctx.add_init_script("const g = HTMLCanvasElement.prototype.getContext; HTMLCanvasElement.prototype.getContext = function (t, ...a) { return /webgl/.test(t) ? null : g.call(this, t, ...a); };")
    page = ctx.new_page()
    osserva(page, base, problemi)
    page.goto(base + 'sistemi.html#m=rad&ro=geo', timeout=TEMPO_MAX_MS)
    pronta(page)
    controlla(page.evaluate("() => [document.getElementById('rv3').offsetParent, document.getElementById('rPl').offsetParent, !!document.querySelector('#ch-r2 svg'), rEl]") == [None, None, True, True] and 'IGE-2006' in testo(page), 'senza 3D restano i numeri e i grafici')
    ctx.close()
    ctx = contesto(b, base, viewport={'width': 1366, 'height': 900}, locale='it-IT')
    page = ctx.new_page()
    page.route('**/data/fasce.json', lambda r: r.abort())
    page.goto(base + 'sistemi.html#m=rad', timeout=TEMPO_MAX_MS)
    page.wait_for_function("() => document.querySelector('#msg-rad .msg')", timeout=TEMPO_MAX_MS)
    m = page.inner_text('#msg-rad')
    page.unroute('**/data/fasce.json')
    page.fill('#ry', '3')
    pronta(page)
    controlla('non si sono caricati' in m and 'krad' in testo(page), 'senza il file dei modelli lo dice, e quando torna la rete riparte', m)
    ctx.close()


porta, proc = avvia_server(SITO, 8797)
base = 'http://localhost:%d/' % porta
try:
    with sync_playwright() as p:
        b = p.chromium.launch(args=ARGOMENTI_CHROMIUM)
        if PARTE != 'pagina':
            ctx = contesto(b, base, viewport={'width': 1200, 'height': 800}, locale='it-IT')
            page = ctx.new_page()
            osserva(page, base, problemi)
            page.goto(base + 'sistemi.html', timeout=TEMPO_MAX_MS)
            conti(page)
            ctx.close()
        if PARTE != 'conti':
            pagina(b, base)
        b.close()
finally:
    ferma_server(proc)
fine(R, problemi)
