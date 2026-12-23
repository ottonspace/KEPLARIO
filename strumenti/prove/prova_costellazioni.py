#!/usr/bin/env python3
"""Prove della scheda «Costellazione» (comunicazioni.html) in un browser vero.   Uso: python3 strumenti/prove/prova_costellazioni.py [cartella del sito] [cartella delle immagini] [conti|pagina]

1. La tabella degli schemi con meno satelliti: per voci scelte a caso il raggio che serve, rifatto qui con NumPy provando punto per punto; i valori pubblicati da
   Walker (1970) e Ballard (1980); la stella polare di Iridium; il limite di Fejes Tóth sui poliedri regolari.
2. I satelliti veri (Galileo, GPS, Globalstar, Iridium) propagati qui con python-sgp4 e contati uno per uno da ogni punto: medie, minimi, parte di Terra coperta,
   minuto per minuto da un posto, PDOP con numpy.linalg.
3. Schemi di Walker in moto (J₂ e Terra che gira) rifatti qui: copertura e buco più lungo; distanza minima fra i satelliti.
4. La pagina: tasti che non si spostano, numeri impossibili, «Guardala girare», collegamenti, telefono, inglese, un browser senza 3D.
Serve: playwright, sgp4, numpy."""
import json, math, pathlib, random, sys, time

import numpy as np
from playwright.sync_api import sync_playwright
from sgp4.api import Satrec, SatrecArray

from comune import ARGOMENTI_CHROMIUM, TEMPO_MAX_MS, avvia_server, contesto, ferma_server, fine, osserva

SITO = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else '.').resolve()
FOTO = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else '/tmp/schermate')
PARTE = sys.argv[3] if len(sys.argv) > 3 else ''
FOTO.mkdir(parents=True, exist_ok=True)
problemi = []
R = {'controlli': 0, 'non passati': [], 'problemi nella pagina': problemi}
D2R, RT, MU, J2, OM, GIORNO = math.pi / 180, 6378.137, 398600.4418, 1.08262668e-3, 7.2921159e-5, 86400


def controlla(ok, nome, dettaglio=''):
    R['controlli'] += 1
    print('  %s  %s%s' % ('ok' if ok else 'NO', nome, ': %s' % (dettaglio,) if dettaglio != '' else ''), flush=True)
    if not ok:
        R['non passati'].append('%s: %s' % (nome, dettaglio))


# ---------- calcolo indipendente ----------
def versori(T, P, F, i, passo=None):
    """direzioni dei satelliti di uno schema: funzione della fase (radianti)"""
    S = T // P
    j, k = np.divmod(np.arange(T), S)
    O = j * (passo if passo else 2 * math.pi / P)
    u0 = 2 * math.pi * k / S + 2 * math.pi * F * j / T

    def f(t):
        u = u0 + t
        return np.stack([np.cos(O) * np.cos(u) - np.sin(O) * np.sin(u) * math.cos(i), np.sin(O) * np.cos(u) + np.cos(O) * np.sin(u) * math.cos(i), np.sin(u) * math.sin(i)], 1)
    return f


def esimo(D, q):
    """il q-esimo valore più grande di ogni riga"""
    return D.max(1) if q == 1 else np.partition(D, D.shape[1] - q, 1)[:, D.shape[1] - q]


def raggio(T, P, F, i, q, fino, circa, passo=None, fasi=38):
    """quanto dista dal suo q-esimo satellite il punto messo peggio, in gradi: prima una griglia di punti e di fasi, poi attorno ai 200 posti peggiori,
    lontani fra loro, una griglia più piccola che si sposta e si stringe, in latitudine, longitudine e fase insieme. Il risultato può solo stare un po' sotto quello vero"""
    f = versori(T, P, F, i * D2R, passo)
    g = 1 if passo else math.gcd(P, F) if F else P
    st = min(3.0, circa / 7)
    punti = [(a, o) for a in np.arange(0 if not passo else -fino, fino + 1e-9, st) for o in np.arange(0, 360 / g, st / max(0.05, math.cos(a * D2R)))]
    A = np.array(punti) * D2R

    def xyz(B):
        return np.stack([np.cos(B[..., 0]) * np.cos(B[..., 1]), np.cos(B[..., 0]) * np.sin(B[..., 1]), np.sin(B[..., 0])], -1)
    X, ciclo = xyz(A).astype(np.float32), 2 * math.pi / T * (P if passo else g)
    posti, largo = [], math.cos(1.8 * st * D2R)
    for n in range(fasi):       # comprese sempre la fase 0 e la metà del ciclo, dove molti schemi regolari hanno il buco più grande
        c, presi = esimo(X @ f(ciclo * n / fasi).T.astype(np.float32), q), []
        for k in np.argsort(c)[:80]:
            if len(presi) < 12 and all(X[k] @ X[j] < largo for j in presi):
                presi.append(k)
        posti += [(float(c[k]), *A[k], ciclo * n / fasi) for k in presi]
    posti.sort()
    w, r = 1, np.linspace(-1, 1, 5)
    for c, la, lo, t in posti[:200]:
        h, ht = st * D2R, ciclo / fasi
        for _ in range(9):
            la1 = np.clip(la + r * h, -fino * D2R, fino * D2R)
            G = np.stack(np.meshgrid(la1, lo + r * h / max(0.05, math.cos(la)), indexing='ij'), -1).reshape(-1, 2)
            v = np.array([esimo(xyz(G) @ f(t + d * ht).T, q) for d in r])
            j, k = np.unravel_index(v.argmin(), v.shape)
            la, lo, t, c = G[k, 0], G[k, 1], t + r[j] * ht, v[j, k]
            h, ht = h / 1.9, ht / 1.9
        w = min(w, c)
    return math.degrees(math.acos(max(-1, min(1, w))))


def suolo(lat, lon):
    f, l, e2 = np.radians(lat), np.radians(lon), (2 - 1 / 298.257223563) / 298.257223563
    n = RT / np.sqrt(1 - e2 * np.sin(f) ** 2)
    return np.stack([n * np.cos(f) * np.cos(l), n * np.cos(f) * np.sin(l), n * (1 - e2) * np.sin(f)], -1), np.stack([np.cos(f) * np.cos(l), np.cos(f) * np.sin(l), np.sin(f)], -1)


def gmst(ms):
    T = (ms / 86400e3 + 2440587.5 - 2451545) / 36525
    return math.radians((67310.54841 + (876600 * 3600 + 8640184.812866) * T + 0.093104 * T * T) % 86400 / 240)


def quanti(X, lat, lon, el):
    """X: (tempi, satelliti, 3) negli assi della Terra; satelliti sopra l'elevazione el (gradi) da un punto, a ogni tempo"""
    p, u = suolo(np.asarray(lat, float), np.asarray(lon, float))
    d = X - p
    return ((d @ u) >= math.sin(el * D2R) * np.linalg.norm(d, axis=-1)).sum(-1)


CAT = [r.rstrip() for r in (SITO / 'data' / 'active.txt').read_text().splitlines()]
NORAD = {}
for k in range(0, len(CAT) - 2, 3):
    NORAD[CAT[k + 1][2:7]] = (CAT[k].strip(), CAT[k + 1], CAT[k + 2])


def sgp4(cod, ms0, secondi):
    """posizioni SGP4 negli assi della Terra: (tempi, satelliti, 3)"""
    S = SatrecArray([Satrec.twoline2rv(*NORAD[c][1:]) for c in cod])
    ms = ms0 + np.asarray(secondi) * 1000.0
    jd = np.floor(ms / 86400e3) + 2440587.5
    e, r, _ = S.sgp4(jd, (ms / 86400e3) % 1)
    r = np.transpose(np.where(e[..., None] > 0, np.nan, r), (1, 0, 2))
    g = np.array([gmst(m) for m in ms])[:, None]
    return np.stack([np.cos(g) * r[..., 0] + np.sin(g) * r[..., 1], -np.sin(g) * r[..., 0] + np.cos(g) * r[..., 1], r[..., 2]], -1)


CONTO = '([chi, el, q, qui]) => { const C = typeof chi === "string" ? window["C_" + chi] : chi, g = contoGiorno(C, el * D2R, q, qui); let r; do r = g.next(); while (!r.done); return r.value; }'


def conti(page):
    print('La tabella degli schemi')
    W = page.evaluate("() => WT.split('|').map(r => { const [k, v] = r.split(':'); return [k, v.split(' ').map(s => s.split(',').map(Number))]; })")
    tab = {tuple(map(int, k.split('/'))): v for k, v in W}
    controlla(len(tab) == 12 and all(len(v) > 15 for v in tab.values()), 'dodici tabelle', {('%d/%d' % k): len(v) for k, v in tab.items()})
    caso, t0, peggio, n = random.Random(1970), time.time(), [0, 0], 0
    for (q, fino), V in tab.items():
        for T, P, F, i, r in caso.sample(V, min(3, len(V))) + [V[-1]]:
            d = r / 1000 - raggio(T, P, F, i / 100, q, fino, r / 1000)
            peggio, n = [min(peggio[0], d), max(peggio[1], d)], n + 1
            if not -0.002 < d < 0.03:
                controlla(False, 'schema %d/%d/%d a %.2f°, %d insieme, fino a %d°' % (T, P, F, i / 100, q, fino), 'tabella %.3f°, qui %.3f°' % (r / 1000, r / 1000 - d))
    controlla(peggio[0] > -0.002 and peggio[1] < 0.03, 'raggio che serve, punto per punto (qui la griglia può solo restare un po\' sotto)', '%d schemi, differenze da %+.3f° a %+.3f° (%.0f s)' % (n, peggio[0], peggio[1], time.time() - t0))
    lib = {(5, 5, 1): 69.15, (6, 6, 4): 66.42, (7, 7, 5): 60.26, (8, 8, 6): 56.52, (9, 9, 7): 54.81, (10, 10, 7): 51.53, (11, 11, 4): 47.62, (12, 3, 1): 47.90, (13, 13, 5): 43.76, (14, 7, 4): 41.96, (15, 3, 1): 42.13}
    qui = {(T, P, F): r / 1000 for T, P, F, i, r in tab[1, 90]}
    controlla(all(k in qui and abs(qui[k] - v) < 0.02 for k, v in lib.items()), 'Ballard 1980: raggi pubblicati', ', '.join('%d/%d/%d %.2f (%.2f)' % (*k, qui.get(k, 0), v) for k, v in lib.items()))
    st = page.evaluate('() => { const s = stella(COS.raggio(RE + 780, 8.2 * D2R)); return [s.T, s.P, s.S, s.g / D2R, COS.raggio(RE + 780, 8.2 * D2R) / D2R]; }')
    r = raggio(66, 6, 3, 90, 1, 90, 19.9, passo=31.396 * D2R)
    controlla(st[:3] == [66, 6, 11] and abs(r - 19.907) < 0.01, 'stella polare alla quota di Iridium', '%d satelliti, %d piani da %d; la stella 6 × 11 chiede %.3f°, ogni satellite ne vede %.3f°' % (*st[:3], r, st[4]))
    f = page.evaluate('() => [70.5288, 54.7356, 37.3774].map(r => minimoSfera((r + 0.001) * D2R))')
    controlla(f == [4, 6, 12], 'limite della geometria', 'tetraedro, ottaedro e icosaedro: %s' % f)

    print('I satelliti veri, contro SGP4')
    ms0 = page.evaluate('() => Date.now()')
    L = page.evaluate("""async ms => { const cat = await K.catalog(), g = K.gmst(new Date(ms)), o = {}; for (const id of Object.keys(KO)) { const S = scegliVeri(cat, id); window['C_' + id] = COS.veri(S.L, ms, g);
        const nomi = cat.filter(s => KO[id].re.test(s.name)), h = o2 => Math.cbrt(MU / (+o2.l2.slice(52, 63) * 2 * Math.PI / 86400) ** 2) - RE, H = new Map(S.L.map(s => [s.h.toFixed(6), 1])); o[id] = { tutti: S.tutti, cod: nomi.filter(s => H.has(h(s).toFixed(6))).map(s => s.l1.slice(2, 7)), T: S.L.length }; } return o; }""", ms0)
    controlla(all(24 <= L[k]['T'] <= 40 for k in ('gal', 'gps', 'glo', 'bei', 'gst')) and L['iri']['T'] >= 60 and L['one']['T'] > 400 and L['sta']['T'] > 5000 and L['kui']['T'] > 100, 'quanti ne conta', {k: '%d su %d' % (v['T'], v['tutti']) for k, v in L.items()})
    sec = np.arange(0, GIORNO, 240)
    for id_, el, q in (('gal', 5, 4), ('gst', 10, 1), ('iri', 8.2, 1)):
        cod = L[id_]['cod']
        P = page.evaluate(CONTO, [id_, el, q, [41.9, 12.5]])
        X = sgp4(cod, ms0, sec)
        dm, dn, lat = 0, 0, dict(zip(P['lat'], range(len(P['lat']))))
        for f in (-80, -60, -40, -20, 0, 20, 42, 60, 80):
            N = np.stack([quanti(X, f, o, el) for o in range(0, 360, 6)])
            dm = max(dm, abs(N.mean() - P['me'][lat[f]]))
            dn = max(dn, abs(int(N.min()) - P['mn'][lat[f]]), abs(int(N.max()) - P['mx'][lat[f]]))
        W2 = np.cos(np.radians(np.arange(-87.5, 90, 5)))
        c = np.array([np.mean([quanti(X, f, o + (f * 7) % 10, el) >= q for o in range(0, 360, 10)]) for f in np.arange(-87.5, 90, 5)])
        tutto = float((c * W2).sum() / W2.sum())
        me = quanti(sgp4(cod, ms0, np.array(P['qui']['t']) * 3600), 41.9, 12.5, el)
        diversi = int((me != np.array(P['qui']['n'])).sum())
        controlla(len(cod) == L[id_]['T'] and dm < 0.03 and dn <= 1 and abs(tutto - P['tutto']) < 0.004 and diversi <= len(me) * 0.02, id_ + ': copertura',
                  '%d satelliti; medie per latitudine entro %.3f; Terra coperta %.2f %% (qui %.2f); da Roma %d minuti diversi su %d' % (len(cod), dm, 100 * P['tutto'], 100 * tutto, diversi, len(me)))
    X, dif, caso, saltati = sgp4(L['gps']['cod'], ms0, np.arange(0, GIORNO, 1800)), [], random.Random(6), 0
    for _ in range(120):
        k, la, lo = caso.randrange(48), caso.uniform(-85, 85), caso.uniform(-180, 180)
        p, u = suolo(np.array(la), np.array(lo))
        d = X[k] - p
        e = d / np.linalg.norm(d, axis=1)[:, None]
        s = np.degrees(np.arcsin(e @ u))
        if (abs(s - 5) < 0.15).any():      # un satellite proprio sul limite: conta o no per venti chilometri di differenza
            saltati += 1
            continue
        H = np.hstack([e[s >= 5], np.ones((int((s >= 5).sum()), 1))])
        Q = np.linalg.inv(H.T @ H)
        v = u @ Q[:3, :3] @ u
        w = page.evaluate("([t, la, lo]) => pdop(sulSuolo(la, lo), COS.dove(C_gps, t), 5 * D2R)", [k * 1800, la, lo])
        dif.append(max(abs(w[0] / math.sqrt(np.trace(Q[:3, :3])) - 1), abs(w[2] / math.sqrt(v) - 1)))
    controlla(max(dif) < 0.01, 'PDOP del GPS', '%d casi, differenza più grande %.2f %%, saltati %d' % (len(dif), 100 * max(dif), saltati))

    d = page.evaluate("""async () => { const v = (await (await fetch('index.html')).text()).match(/const COST=(\\[.*\\]);\\n/)[1], cost = (0, eval)(v), male = []; let n = 0;
        for (const s of await K.catalog()) { const a = cost.find(c => c[0].test(s.name)), b = Object.keys(KO).find(id => KO[id].re.test(s.name)); if (a || b) n++; if ((a && a[1]) !== b) male.push(s.name); } return [n, male.slice(0, 5)]; }""")
    controlla(d[0] > 10000 and not d[1], 'il collegamento dalla scheda di un satellite porta alla sua costellazione', d)

    print('Schemi in moto')
    for T, P_, F, i, h, el, q in ((6, 3, 1, 50, 1200, 10, 1), (24, 3, 1, 56, 23222, 5, 4), (12, 4, 2, 70, 1400, 5, 1)):
        P = page.evaluate("([s, el, q]) => { window.CX = COS.schema(s); return (%s)([CX, el, q, [-33.9, 18.4]]); }" % CONTO, [{'T': T, 'P': P_, 'F': F, 'i': i * D2R, 'h': h}, el, q])
        a = RT + h
        n = math.sqrt(MU / a ** 3)
        k = 1.5 * J2 * (RT / a) ** 2 * n
        f, sec = versori(T, P_, F, i * D2R), np.arange(0, GIORNO + 1, 20)
        X = []
        for s in sec:       # il piano gira di −k·cos i, il satellite avanza di n + k(4cos²i − 1): derive secolari di J₂ su un'orbita circolare
            v, g = f((n + k * (4 * math.cos(i * D2R) ** 2 - 1)) * s) * a, (-k * math.cos(i * D2R) - OM) * s
            X.append(np.stack([math.cos(g) * v[:, 0] - math.sin(g) * v[:, 1], math.sin(g) * v[:, 0] + math.cos(g) * v[:, 1], v[:, 2]], 1))
        X = np.array(X)
        giu = quanti(X, -33.9, 18.4, el) < q
        lungo = corso = 0
        for b in giu:
            corso = corso + 1 if b else 0
            lungo = max(lungo, corso)
        W2, fa = np.cos(np.radians(np.arange(-88, 90, 4))), np.arange(-88, 90, 4)
        c = np.array([np.mean([quanti(X[::9], f_, o, el) >= q for o in range(0, 360, 12)]) for f_ in fa])
        tutto = float((c * W2).sum() / W2.sum())
        b, coperto = P.get('buco'), True
        if b and not b.get('sempre'):      # il buco più lungo che la pagina dice: qui, in quel punto, comincia e finisce agli stessi istanti
            t1 = np.array([b['quando'] - 30, b['quando'] + 5, b['quando'] + b['s'] / 2, b['quando'] + b['s'] - 5, b['quando'] + b['s'] + 30])
            Y = []
            for s in t1:
                v, g = f((n + k * (4 * math.cos(i * D2R) ** 2 - 1)) * s) * a, (-k * math.cos(i * D2R) - OM) * s
                Y.append(np.stack([math.cos(g) * v[:, 0] - math.sin(g) * v[:, 1], math.sin(g) * v[:, 0] + math.cos(g) * v[:, 1], v[:, 2]], 1))
            m = quanti(np.array(Y), b['lat'], b['lon'], el) < q
            coperto = list(m) == [False, True, True, True, False]
        controlla(abs(P['tutto'] - tutto) < 0.004 and abs(P['qui']['lungo'] - lungo * 20) <= 80 and abs(P['qui']['giu'] - giu.mean()) < 0.004 and coperto, 'schema %d/%d/%d a %d°, %d km' % (T, P_, F, i, h),
                  'coperto %.2f %% (qui %.2f); da Città del Capo al massimo %.1f min senza (qui %.1f); buco più lungo %s' % (100 * P['tutto'], 100 * tutto, P['qui']['lungo'] / 60, lungo / 3, '%.1f min a %d°' % (b['s'] / 60, b['lat']) if b else 'nessuno'))
    for T, P_, F, i, h in ((1584, 72, 65, 53, 550), (66, 6, 3, 86.4, 780), (24, 3, 1, 56, 23222), (1296, 36, 11, 42, 610)):
        g = 31.6 * D2R if T == 66 else None
        f = versori(T, P_, F, i * D2R, g)
        d2 = np.stack([((v[1:] - v[0]) ** 2).sum(1) for v in map(f, np.linspace(0, 2 * math.pi, 720, endpoint=False))])      # il primo satellite contro tutti gli altri, per un giro
        a, c = np.roll(d2, 1, 0), np.roll(d2, -1, 0)                     # fra un istante e l'altro il quadrato della distanza segue una parabola: se ne prende il fondo
        curva = np.maximum(a + c - 2 * d2, 1e-18)
        m = math.sqrt(max(1e-18, float(np.where((d2 <= a) & (d2 <= c), d2 - (a - c) ** 2 / (8 * curva), d2).min())))
        v = page.evaluate('s => COS.vicini(s)', {'T': T, 'P': P_, 'F': F, 'i': i * D2R, 'h': h, 'passo': g or 0})
        controlla(abs(v / (m * (RT + h)) - 1) < 0.004, 'distanza minima %d/%d/%d' % (T, P_, F), '%.2f km (qui %.2f)' % (v, m * (RT + h)))


def aspetta(page):
    page.wait_for_function("() => { const e = document.querySelector('#outK .row.key .v'); return KR && e && !/…/.test(e.textContent); }", timeout=TEMPO_MAX_MS)


def posti(page, *ids):
    return page.evaluate('ids => ids.map(i => { const b = document.getElementById(i).getBoundingClientRect(); return [b.x, b.y + scrollY, b.width, b.height].map(v => Math.round(v * 2) / 2); })', list(ids))


def pagina(b, base):
    print('La pagina, sul telefono')
    ctx = contesto(b, base, viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True, device_scale_factor=2, locale='it-IT')
    page = ctx.new_page()
    osserva(page, base, problemi)
    page.goto(base + 'comunicazioni.html#m=cos', timeout=TEMPO_MAX_MS)
    aspetta(page)
    tasti = ('kV', 'kS', 'ks', 'kGl', 'kMa', 'kPl', 'kNo')
    p0 = posti(page, *tasti)
    controlla(all(x[3] >= 43.5 for x in p0) and page.evaluate('() => document.documentElement.scrollWidth <= innerWidth'), 'tasti alti almeno 44 e niente che esce di lato', [x[3] for x in p0])
    mossi = []
    for t in ('kMa', 'kPl', 'kPl', 'kNo', 'kPl', 'kGl', 'kS', 'kV'):
        page.tap('#' + t)
        page.wait_for_timeout(250)
        if posti(page, *tasti) != p0:
            mossi.append(t)
    controlla(not mossi, 'premendo i tasti niente si sposta sotto il dito', mossi)
    page.tap('#kMa')
    aspetta(page)
    page.evaluate("() => { const e = document.getElementById('kTm'); e.value = 720; e.dispatchEvent(new Event('input', { bubbles: true })); }")
    ora = page.evaluate("() => [kTau, kSuona, document.getElementById('kPl').textContent, document.getElementById('kmap').width]")
    controlla(ora[0] == 43200 and ora[1] is False and ora[2] == 'Riprendi' and ora[3] == 780, 'il tempo si sposta con il dito e si ferma', ora)
    page.screenshot(path=str(FOTO / 'costellazione-telefono.png'))
    page.select_option('#ks', 'iri')
    page.tap('#kS')
    page.wait_for_function("() => KC && KC.T === 66 && KR", timeout=TEMPO_MAX_MS)
    v = page.evaluate("() => ['kT', 'kP', 'kFF', 'kI', 'kH', 'kG', 'kE', 'kQ'].map(i => document.getElementById(i).value)")
    controlla(v == ['66', '6', '3', '86,4', '780', '31,6', '8,2', '1'], 'lo schema di Iridium nei campi', v)
    page.fill('#kP', '7')
    page.wait_for_function("() => document.querySelector('#msgK .msg')", timeout=TEMPO_MAX_MS)
    controlla(page.evaluate("() => [document.getElementById('ks').value, document.getElementById('kP').classList.contains('bad'), document.getElementById('kV').disabled]") == ['mia', True, True], 'sette piani non dividono 66', page.inner_text('#msgK'))
    page.fill('#kP', '')
    page.wait_for_timeout(400)
    controlla('NaN' not in page.inner_text('main') and page.inner_text('#outK') == '', 'campo vuoto: nessun numero inventato', page.inner_text('#msgK'))
    page.evaluate("() => { const q = document.getElementById('qH'); q.value = '1200'; q.dispatchEvent(new Event('input', { bubbles: true })); }")
    page.wait_for_function("() => qSol && qSol.h === 1200", timeout=TEMPO_MAX_MS)
    page.tap('#qV')
    page.wait_for_function("() => KC && !KC.vera && Math.abs(KC.a - RE - 1200) < 1e-6 && KR", timeout=TEMPO_MAX_MS)
    s = page.evaluate("() => [KC.T === qSol.T, KR.mn.every((v, k) => Math.abs(KR.lat[k]) < 0 || v >= 1), KR.tutto, qSol.T, qSol.P]")
    controlla(s[0] and s[2] > 0.9999, '«Guardala girare»: lo schema trovato copre davvero tutta la Terra', '%d satelliti in %d piani, coperto il %.3f %%' % (s[3], s[4], 100 * s[2]))
    ctx.close()

    print('Collegamenti, inglese, niente 3D')
    ctx = contesto(b, base, viewport={'width': 1366, 'height': 900}, locale='en-US')
    page = ctx.new_page()
    osserva(page, base, problemi)
    page.goto(base + 'comunicazioni.html#m=cos&ks=gst&kv=s&kA=60', timeout=TEMPO_MAX_MS)
    aspetta(page)
    s = page.evaluate("() => [kVeri, KC.T, kQui[0], document.getElementById('kE').value, document.getElementById('fD').value, document.getElementById('rr').value]")
    controlla(s[:4] == [False, 48, 60, '10'] and s[4] != '' and s[5] != '', 'un collegamento apre lo schema scelto e le altre schede hanno il loro esempio', s)
    tx = page.inner_text('#m-cos')
    controlla('Earth covered' in tx and not [w for w in ('coperta', 'satelliti', 'vista', 'giorno', 'quota') if w in tx.lower()], 'tutto in inglese', '')
    page.screenshot(path=str(FOTO / 'costellazione-computer.png'))
    ctx.close()
    ctx = contesto(b, base, viewport={'width': 1366, 'height': 900}, locale='it-IT')
    ctx.add_init_script("const g = HTMLCanvasElement.prototype.getContext; HTMLCanvasElement.prototype.getContext = function (t, ...a) { return /webgl/.test(t) ? null : g.call(this, t, ...a); };")
    page = ctx.new_page()
    osserva(page, base, problemi)
    page.goto(base + 'comunicazioni.html#m=cos&ks=kui', timeout=TEMPO_MAX_MS)
    aspetta(page)
    s = page.evaluate("() => { const c = document.getElementById('kmap'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let n = 0; for (let k = 0; k < d.length; k += 4) if (d[k + 2] > 60) n++; return [c.hidden, n / (d.length / 4)]; }")
    controlla(s[0] is False and s[1] > 0.3, 'senza 3D resta la mappa', s)
    ctx.close()


porta, proc = avvia_server(SITO, 8796)
base = 'http://localhost:%d/' % porta
try:
    with sync_playwright() as p:
        b = p.chromium.launch(args=ARGOMENTI_CHROMIUM)
        if PARTE != 'pagina':
            ctx = contesto(b, base, viewport={'width': 1200, 'height': 800}, locale='it-IT')
            page = ctx.new_page()
            osserva(page, base, problemi)
            page.goto(base + 'comunicazioni.html', timeout=TEMPO_MAX_MS)
            conti(page)
            ctx.close()
        if PARTE != 'conti':
            pagina(b, base)
        b.close()
finally:
    ferma_server(proc)
fine(R, problemi)
