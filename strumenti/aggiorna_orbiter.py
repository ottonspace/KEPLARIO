#!/usr/bin/env python3
"""Aggiorna data/storici/sonde.json: le orbite vere di ieri per le sonde attorno alla Luna, a Mercurio, a Venere, a Marte e, molto in alto, alla Terra (TESS).

data/probes.json descrive l'orbita di oggi di ogni orbiter e vale qualche settimana; data/traiettorie/ ha il viaggio, dal lancio alla cattura.
In mezzo restano gli anni passati in orbita: migliaia di giri, troppi per un file del percorso. Questo strumento li riassume in elementi orbitali
medi a pezzi, uno nuovo ogni volta che l'orbita cambia (una manovra, l'attrito, l'attrazione del Sole): è il modello che la pagina usa già
per MAVEN (campo «medi» di probes.json).

Per ogni sonda:
 1. da quando JPL Horizons la dà legata al corpo (energia negativa, dentro la sfera d'influenza) fino a oggi, o alla fine della missione;
 2. posizioni rispetto al corpo circa ogni 7 decimi di giro, con il giro di quel momento: durante l'aerofrenata passa da giorni a ore;
 3. pezzi: semiasse, eccentricità, inclinazione costanti, nodo e pericentro che ruotano a velocità costante, argomento di latitudine medio con un
    termine quadratico (minimi quadrati sulle posizioni). Un pezzo si allunga finché ogni campione resta entro la tolleranza (TOLL della distanza);
 4. verifica in istanti a caso che non sono serviti a trovarli: lo scarto mediano e quello che 99 istanti su 100 non superano stanno nel file.

Per le missioni in corso si rifanno solo gli ultimi giorni e si aggiungono quelli nuovi.

Uso:   python3 strumenti/aggiorna_orbiter.py                       (dalla cartella del sito)
       python3 strumenti/aggiorna_orbiter.py --solo MRO,LRO
       python3 strumenti/aggiorna_orbiter.py --minuti 6 --in-linea https://utente.github.io/atlante
       python3 strumenti/aggiorna_orbiter.py --prova                (prove senza rete)
Serve numpy: se manca non cambia nulla. Esce con 0 se il file è valido, con 1 altrimenti.
"""
import argparse, datetime, json, math, pathlib, random, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import aggiorna_sonde as S
import aggiorna_traiettorie as T
import fonti

FILE = pathlib.Path(__file__).resolve().parent.parent / 'data' / 'storici' / 'sonde.json'
TAU = 2 * math.pi
TOLL = 0.02                            # scarto ammesso sui campioni, in frazioni della distanza dal centro del corpo
GIRO = 0.7236                          # passo dei campioni, in giri: una frazione poco regolare, così cadono su tutta l'orbita
CAMPIONI_MIN = 6                       # campioni del pezzo più corto
PEZZO_MAX = 120.0                      # giorni
# Passo dei campioni (giri), tolleranza e passo massimo (minuti) di chi non segue la regola, per sigla o per corpo. ARTEMIS P1 e P2 girano attorno alla Luna
# fino a 19 000 km, e la Terra ne cambia l'orbita a ogni giro: campioni più fitti e tolleranza più larga, se no i pezzi sarebbero migliaia. BepiColombo è
# arrivata il 21 novembre 2026 con giri di dieci giorni, accorciati a nove ore in tre settimane: campioni fitti, se no fra una manovra e l'altra non bastano.
# Attorno alla Terra ci va chi sta troppo in alto per avere un TLE: TESS fa un giro in 13,7 giorni, e la Luna ne cambia l'orbita di continuo.
PARTICOLARI = {'ARTP1': (0.2618, 0.05, 1e9), 'ARTP2': (0.2618, 0.05, 1e9), 'BEPI': (0.0618, 0.005, 90), 'earth': (0.0118, 0.002, 1e9)}
# Per i giorni attorno a oggi (di_oggi) i pezzi sono pochi, quindi la tolleranza è più stretta: frazione della distanza e mai più di KM_OGGI chilometri.
# Si allarga solo se di pezzi ne servono più di PEZZI_OGGI.
TOLL_OGGI, KM_OGGI, PEZZI_OGGI = 0.005, 20.0, 80
VUOTO = 0.4                            # giorni: un buco più corto non si segnala
CODA = 20.0                            # giorni in fondo che si rifanno quando il file si allunga
ETA_MAX = 7.0                          # giorni: più giovane non si rifà
J2 = {'earth': 1.08263e-3, 'moon': 2.0323e-4, 'mercury': 5.03e-5, 'venus': 4.458e-6, 'mars': 1.95545e-3}
RAGGIO = {'earth': 6378.137, 'moon': 1738.0, 'mercury': 2440.5, 'venus': 6051.0, 'mars': 3396.0}

# Orbiter: sigla, corpo, fine della missione (None = in corso). Il numero Horizons e il nome atteso stanno in aggiorna_sonde.py.
# Mancano, perché ci sono già: MAVEN (probes.json) e quelli il cui percorso intero sta in data/traiettorie (Kaguya, Clementine, CAPSTONE, Mangalyaan...).
ORBITER = [('MRO', 'mars', None), ('ODY', 'mars', '2026-12-07'), ('MEX', 'mars', None), ('TGO', 'mars', None), ('HOPE', 'mars', None),
           ('LRO', 'moon', None), ('CH2', 'moon', None), ('KPLO', 'moon', None), ('ARTP1', 'moon', None), ('ARTP2', 'moon', None),
           ('LP', 'moon', '1999-07-31'), ('GRAILA', 'moon', '2012-12-17'), ('GRAILB', 'moon', '2012-12-17'), ('LADEE', 'moon', '2014-04-18'),
           ('MESSENGER', 'mercury', '2015-04-30'), ('BEPI', 'mercury', None), ('VEX', 'venus', '2014-11-28'), ('TESS', 'earth', None)]
# In più quelle trovate da scopri_sonde.py, se girano attorno a un corpo: arrivano qui da sole.
ORBITER += [(s['id'], s['c'], None) for s in S.SONDE if s.get('scoperta') and not s.get('storica') and s['tipo'] in ('fit', 'kep') and s.get('c') in J2 and s['id'] not in {q[0] for q in ORBITER}]


# ---------------------------------------------------------------- modello
def carica_librerie():
    global np
    import numpy as np


def kepler(M, e):
    """Anomalia eccentrica, per vettori."""
    M = np.mod(M + math.pi, TAU) - math.pi
    E = M + 0.85 * e * np.sign(M)
    for _ in range(12):
        s, c = np.sin(E), np.cos(E)
        f, f1 = E - e * s - M, 1 - e * c
        d = f / f1
        d = f / (f1 - 0.5 * d * e * s)
        E = E - d
        if np.abs(d).max() < 1e-12:
            break
    return E


def posizioni(x, tau):
    """Posizioni (n, 3) nella terna equatoriale del corpo. x = [a, k, h, p, q, L, Ω', ϖ', L', L"/2]: k = e cos ϖ, h = e sin ϖ, p = tan(i/2) cos Ω,
    q = tan(i/2) sin Ω, L = ϖ + M all'epoca (rad); derive in rad al giorno; tau in giorni dall'epoca."""
    a, k, h, p, q, L, dO, dW, n, n2 = x
    e, W, O, i = math.hypot(k, h), math.atan2(h, k), math.atan2(q, p), 2 * math.atan(math.hypot(p, q))
    W, O = W + dW * tau, O + dO * tau
    E = kepler(L + (n + n2 * tau) * tau - W, e)
    X, Y = a * (np.cos(E) - e), a * math.sqrt(1 - e * e) * np.sin(E)
    cw, sw, cO, sO, ci, si = np.cos(W - O), np.sin(W - O), np.cos(O), np.sin(O), math.cos(i), math.sin(i)
    u, v = X * cw - Y * sw, X * sw + Y * cw
    return np.stack([u * cO - v * sO * ci, u * sO + v * cO * ci, v * si], -1)


def derive(corpo, a, e, i):
    """Derive secolari di J2: nodo, pericentro + nodo, longitudine media (rad al giorno)."""
    n = math.sqrt(S.GM[corpo] / a ** 3) * 86400
    c = 1.5 * J2[corpo] * (RAGGIO[corpo] / (a * (1 - e * e))) ** 2 * n
    dO = -c * math.cos(i)
    dw = c * (2 - 2.5 * math.sin(i) ** 2)
    dM = c * math.sqrt(1 - e * e) * (1 - 1.5 * math.sin(i) ** 2)
    return dO, dO + dw, n + dO + dw + dM


def osculanti(corpo, r, v, epoca_da=0.0):
    """Elementi del modello da posizione e velocità nella terna del corpo: servono solo per cominciare."""
    el = S.elementi(tuple(r), tuple(v), S.GM[corpo])
    if not (0 <= el['e'] < 0.99) or not el['a'] > 0:
        return None
    dO, dW, n = derive(corpo, el['a'], el['e'], el['i'])
    W, ti = el['w'] + el['O'], math.tan(el['i'] / 2)
    return np.array([el['a'], el['e'] * math.cos(W), el['e'] * math.sin(W), ti * math.cos(el['O']), ti * math.sin(el['O']), W + el['M'] + n * epoca_da, dO, dW, n, 0.0])


def porta(x, dt):
    """Gli stessi elementi a un'epoca spostata di dt giorni."""
    a, k, h, p, q, L, dO, dW, n, n2 = x
    e, W, ti, O = math.hypot(k, h), math.atan2(h, k) + dW * dt, math.hypot(p, q), math.atan2(q, p) + dO * dt
    return np.array([a, e * math.cos(W), e * math.sin(W), ti * math.cos(O), ti * math.sin(O), L + (n + n2 * dt) * dt, dO, dW, n + 2 * n2 * dt, n2])


def aggiusta(corpo, x, tau, P, toll, giri=12):
    """Gauss–Newton sulle posizioni pesate con la tolleranza. Restituisce (elementi, rapporto massimo fra scarto e tolleranza) o None."""
    x = np.array(x, float)
    durata = max(float(tau[-1] - tau[0]), 1e-3)
    a0, e0 = x[0], math.hypot(x[1], x[2])
    dO, dW, n = derive(corpo, a0, min(e0, 0.95), 2 * math.atan(math.hypot(x[3], x[4])))
    passi = np.array([a0 * 1e-7, 1e-7, 1e-7, 1e-7, 1e-7, 1e-7, 1e-7 / durata, 1e-7 / durata, 1e-7 / durata, 1e-7 / durata ** 2])
    # Un pezzo corto non misura le derive: restano vicine a quelle di J2, con un peso che un pezzo lungo non sente.
    peso = np.array([1 / (0.3 * abs(dO) + 2e-3), 1 / (0.3 * abs(dW) + 2e-3), 1 / 2e-2]) * 0.3
    attese = np.array([dO, dW, 0.0])
    prima = None
    P1 = P / toll[:, None]

    def residui(y):
        if math.hypot(y[1], y[2]) >= 0.985 or not y[0] > 0:
            return None
        return np.concatenate([(posizioni(y, tau) / toll[:, None] - P1).ravel(), (y[[6, 7, 9]] - attese) * peso])

    f = residui(x)
    if f is None:
        return None
    for _ in range(giri):
        costo = float(f @ f)
        if prima is not None and prima - costo < 1e-5 * prima:
            break
        prima = costo
        J = np.empty((f.size, 10))
        for k in range(10):
            y = x.copy()
            y[k] += passi[k]
            g = residui(y)
            if g is None:
                return None
            J[:, k] = (g - f) / passi[k]
        scala = np.linalg.norm(J, axis=0)
        scala[scala == 0] = 1
        dx = -np.linalg.lstsq(J / scala, f, rcond=1e-10)[0] / scala
        dx /= max(abs(dx[5]) / 0.5, abs(dx[0]) / (0.1 * x[0]), math.hypot(dx[1], dx[2]) / 0.1, 1.0)
        for passo in (1.0, 0.3, 0.1):                                          # se il passo intero peggiora si accorcia
            g = residui(x + passo * dx)
            if g is not None and float(g @ g) < costo * (1 + 1e-9):
                break
        else:
            break
        x, f = x + passo * dx, g
    m = f[:-3].reshape(-1, 3)
    return x, float(np.sqrt((m * m).sum(1)).max())


def dividi(corpo, t, P, V, toll_rel=TOLL, toll_km=math.inf):
    """Lista di pezzi (primo campione, numero di campioni, epoca, elementi, scarto in tolleranze); i campioni che non stanno su nessuna orbita restano fuori."""
    toll = np.minimum(toll_rel * np.linalg.norm(P, axis=1), toll_km)
    N, k, lungo, fuori = len(t), 0, 12, []
    x = ep = None
    while k <= N - CAMPIONI_MIN:
        resta = N - k

        def prova(m, da, e0):
            epoca = (t[k] + t[k + m - 1]) / 2
            if da is None:
                j = k + m // 2
                x0 = osculanti(corpo, P[j], V[j], epoca - t[j])
                if x0 is None:
                    return None
            else:
                x0 = porta(da, epoca - e0)
            s = slice(k, k + m)
            r = aggiusta(corpo, x0, t[s] - epoca, P[s], toll[s])
            return None if r is None else (epoca,) + r

        def cresce(m, r):
            alto = None
            while m < resta and t[k + m - 1] - t[k] < PEZZO_MAX:
                m2 = min(resta, max(m + 1, int(m * 1.4))) if alto is None else (m + alto) // 2
                if m2 <= m:
                    break
                r2 = prova(m2, r[1], r[0])
                if r2 is not None and r2[2] <= 1:
                    m, r = m2, r2
                else:
                    alto = m2
            return m, r

        m, buono = min(resta, max(lungo, 8)), None
        while True:
            r = prova(m, x, ep) if x is not None else None
            if r is None or r[2] > 1:
                r0 = prova(m, None, 0) if m <= 40 else None
                if r0 is not None and (r is None or r0[2] < r[2]):
                    r = r0
            if r is not None and r[2] <= 1:
                buono = cresce(m, r)
                break
            if m <= CAMPIONI_MIN:
                break
            m = max(CAMPIONI_MIN, int(m / 1.5))
        if buono is None:
            k += 1
            continue
        m, r = buono
        fuori.append((k, m, r[0], r[1], r[2]))
        x, ep = r[1], r[0]
        k += m
        lungo = m
    return fuori


def riga(inizio, epoca, x):
    """Un pezzo come sta nel file e come lo legge la pagina (medOsc): [inizio, a, e, i, Ω, Ω', ω, ω', u, u', u"/2] (JD TDB, km, gradi, giorni), all'istante d'inizio."""
    a, k, h, p, q, L, dO, dW, n, n2 = [float(v) for v in porta(x, inizio - epoca)]
    g = math.degrees
    O, W = math.atan2(q, p), math.atan2(h, k)
    return [inizio, round(a, 2), round(math.hypot(k, h), 6), round(g(2 * math.atan(math.hypot(p, q))), 4), round(g(O) % 360, 4), round(g(dO), 6),
            round(g(W - O) % 360, 4), round(g(dW - dO), 6), round(g(L - O) % 360, 4), round(g(n - dO), 6), round(g(n2), 8)]


def in_fila(tratti, t):
    """(pezzi, vuoti): ogni pezzo vale dal suo primo campione; dopo un buco, dalla metà del buco."""
    pezzi, vuoti, fine = [], [], None
    for k, m, ep, x, _ in tratti:
        inizio = float(t[k])
        if fine is not None and k > fine + 1:
            a, b = float(t[fine]), float(t[k])
            inizio = (a + b) / 2
            if b - a > VUOTO:
                vuoti.append([round(a, 2), round(b, 2)])
        pezzi.append(riga(math.floor(inizio * 1e4) / 1e4, ep, x))
        fine = k + m - 1
    return pezzi, vuoti


def da_pezzi(corpo, pezzi, t):
    """Posizioni nella terna del corpo dai pezzi scritti nel file, come le calcola la pagina."""
    inizi = np.array([p[0] for p in pezzi])
    fuori = np.empty((len(t), 3))
    quale = np.maximum(np.searchsorted(inizi, t, side='right') - 1, 0)
    r = math.radians
    for j in np.unique(quale):
        s, p = quale == j, pezzi[j]
        O, w, u = r(p[4]), r(p[6]), r(p[8])
        W, ti = O + w, math.tan(r(p[3]) / 2)
        x = [p[1], p[2] * math.cos(W), p[2] * math.sin(W), ti * math.cos(O), ti * math.sin(O), O + u, r(p[5]), r(p[5] + p[7]), r(p[5] + p[9]), r(p[10])]
        fuori[s] = posizioni(x, t[s] - p[0])
    return fuori


# ---------------------------------------------------------------- una sonda
def campioni(hz, cmd, corpo, minuti):
    """(istanti JD TDB, posizioni, velocità) nella terna equatoriale del corpo."""
    righe = np.array([r[:7] for r in hz.lista(cmd, corpo, minuti)], float)
    B = np.array(S.base_corpo(corpo))
    return righe[:, 0], righe[:, 1:4] @ B.T, righe[:, 4:7] @ B.T


def giri(corpo, P, V):
    """Periodo osculante (giorni) in ogni campione; inf se la sonda non è legata al corpo."""
    mu, r = S.GM[corpo], np.linalg.norm(P, axis=1)
    en = (V * V).sum(1) / 2 - mu / r
    legata = (en < 0) & (r < S.SFERA[corpo])
    a = np.where(legata, -mu / (2 * np.where(legata, en, -1.0)), np.inf)
    return TAU * np.sqrt(a ** 3 / mu) / 86400


def fine_viaggio(sigla):
    """JD in cui finisce il percorso vero (data/traiettorie), che la pagina preferisce a questi elementi; infinito se non c'è."""
    try:
        doc = json.loads((FILE.parent.parent / 'traiettorie' / (sigla + '.json')).read_text(encoding='utf-8'))
        return max(f['a'] for f in doc['fasi'])
    except (OSError, ValueError, KeyError):
        return 1e9


def fai(hz, sigla, corpo, fine, adesso, vecchio=None, log=print):
    s = next(q for q in S.SONDE if q['id'] == sigla)
    passo, toll, passo_max = PARTICOLARI.get(sigla) or PARTICOLARI.get(corpo) or (GIRO, TOLL, 1e9)
    cmd = s['cmd']
    if vecchio:
        t_a = max(vecchio['a'] - CODA, vecchio['da'])
        tengo = [p for p in vecchio['pezzi'] if p[0] < t_a - 1e-6]
        if len(tengo) > 1:
            t_a = tengo.pop()[0]
        primo = t_a
    else:
        tengo = []
        primo = hz.copertura(cmd)[1] + 2 / 1440
    ultimo = S.jd_di(*map(int, fine.split('-'))) + 1 if fine else adesso
    if not vecchio or fine is None:
        try:
            hz.lista(cmd, corpo, [T.minuto(ultimo)])
        except S.FineEffemeridi as e:
            ultimo = min(ultimo, e.jd - 5 / 1440)
    m0, m1 = T.minuto(primo) + 1, T.minuto(ultimo) - 1
    if m1 - m0 < 1440:
        raise RuntimeError('meno di un giorno di dati nuovi')
    # Da quando è legata: campioni ogni sei ore, poi ogni dieci minuti attorno all'ultimo istante in cui non lo era.
    t, P, V = campioni(hz, cmd, corpo, list(range(m0, m1, 360)))
    g = giri(corpo, P, V)
    if not vecchio:
        libera = np.nonzero(~np.isfinite(g))[0]
        libera = libera[libera < len(g) - 1]
        while fine and len(libera) and libera[-1] > 0.98 * len(g):             # gli ultimi istanti di una missione finita (impatto) non contano
            libera = libera[:-1]
        if len(libera):
            j = int(libera[-1])
            a = T.minuto(t[j])
            t1, P1, V1 = campioni(hz, cmd, corpo, list(range(a, a + 371, 10)))
            q = int(np.nonzero(~np.isfinite(giri(corpo, P1, V1)))[0][-1]) + 1
            m0 = T.minuto(t1[min(q, len(t1) - 1)])
            t, P, V, g = t[j + 1:], P[j + 1:], V[j + 1:], g[j + 1:]
        m0 = min(m0, T.minuto(fine_viaggio(sigla)) - 30)                       # il percorso vero finisce poco prima, se la cattura è lenta: nessun buco in mezzo
    g = np.where(np.isfinite(g), g, np.nan)
    # periodo del momento: mediana mobile su due giorni, per non inseguire le oscillazioni
    med = np.array([np.nanmedian(g[max(0, k - 4):k + 5]) if np.isfinite(g[max(0, k - 4):k + 5]).any() else np.nanmedian(g) for k in range(len(g))])
    minuti, m = [], m0
    while m <= m1:
        minuti.append(m)
        m += max(5, int(min(passo_max, passo * 1440 * float(med[min(len(med) - 1, max(0, (m - T.minuto(t[0])) // 360))]))))
    t, P, V = campioni(hz, cmd, corpo, minuti)
    tratti = dividi(corpo, t, P, V, toll)
    if not tratti:
        raise RuntimeError('nessun pezzo riuscito')
    nuovi, vuoti = in_fila(tratti, t)
    pezzi = tengo + nuovi
    if vecchio:
        vuoti = [v for v in vecchio.get('vuoti', []) if v[1] <= t_a] + vuoti
    a = float(t[tratti[-1][0] + tratti[-1][1] - 1])
    caso = random.Random(len(pezzi) * 7919 + m1)
    prove = sorted({caso.randint(T.minuto(pezzi[0][0]) + 2, T.minuto(a) - 1) for _ in range(6000)})
    q, Q, _ = campioni(hz, cmd, corpo, prove)
    km = np.linalg.norm(da_pezzi(corpo, pezzi, q) - Q, axis=1)
    rel = km / np.linalg.norm(Q, axis=1)
    dentro = np.ones(len(q), bool)
    for a0, b0 in vuoti:
        dentro &= (q < a0 - 0.05) | (q > b0 + 0.05)
    buoni = np.sort(km[dentro])
    p = lambda f: float(buoni[min(len(buoni) - 1, int(f * len(buoni)))])
    d = {'c': corpo, 'da': round(pezzi[0][0], 4), 'a': round(a, 4), 'generato': S.testo_data(adesso)[:10], 'scarto_km': [round(p(0.5)) or 1, 5 * math.ceil(p(0.99) / 5)], 'vuoti': vuoti, 'pezzi': pezzi}
    log('%-10s %5d pezzi, %d campioni; scarto mediano %.1f km (%.2f%% della distanza), 99%% entro %.0f km, massimo %.0f km; %d vuoti, %.0f giorni; %d KB' % (
        sigla, len(pezzi), len(t), p(0.5), 100 * float(np.median(rel[dentro])), p(0.99), float(buoni[-1]), len(vuoti), sum(b0 - a0 for a0, b0 in vuoti), len(json.dumps(d, separators=(',', ':'))) // 1024))
    return d


def scarti(km):
    """[scarto mediano, scarto che 99 istanti su 100 non superano] in km interi, come li scrive la pagina."""
    km = np.sort(km)
    p = lambda f: float(km[min(len(km) - 1, int(f * len(km)))])
    return [round(p(0.5)) or 1, max(5 * math.ceil(p(0.99) / 5), round(p(0.5)) or 1)]


def di_oggi(corpo, righe):
    """Per il campo «medi» di data/probes.json: gli stessi pezzi per i giorni attorno a oggi, da campioni fitti (jd, r, v) ICRF rispetto al corpo.
    Si adattano su un campione ogni due e si misurano sugli altri, che non hanno mai visto: è lo scarto che la pagina dichiara."""
    R, B = np.array([r[:7] for r in righe], float), np.array(S.base_corpo(corpo))
    t, P, V = R[:, 0], R[:, 1:4] @ B.T, R[:, 4:7] @ B.T
    for larga in (1, 2, 4, 8, 16):
        tratti = dividi(corpo, t[::2], P[::2], V[::2], larga * TOLL_OGGI, larga * KM_OGGI)
        if tratti and len(tratti) <= PEZZI_OGGI:
            break
    else:
        raise RuntimeError('nessun gruppo di elementi segue le effemeridi')
    pezzi, vuoti = in_fila(tratti, t[::2])
    fine = float(t[::2][tratti[-1][0] + tratti[-1][1] - 1])
    s = (t >= pezzi[0][0]) & (t <= fine) & (np.arange(len(t)) % 2 == 1)
    for a, b in vuoti:
        s &= (t < a) | (t > b)
    km = np.linalg.norm(da_pezzi(corpo, pezzi, t[s]) - P[s], axis=1)
    return {'c': corpo, 'da': pezzi[0][0], 'a': round(fine, 4), 'scarto_km': scarti(km), 'vuoti': vuoti, 'pezzi': pezzi}


def controlla(sigla, d):
    """Solleva ValueError se la voce non ha la forma che la pagina si aspetta."""
    if d.get('c') not in J2 or not d.get('pezzi') or len(d.get('scarto_km', [])) != 2:
        raise ValueError('%s: formato' % sigla)
    prima = 0
    for p in d['pezzi']:
        if len(p) != 11 or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in p):
            raise ValueError('%s: pezzo %s' % (sigla, p))
        if not p[0] > prima or not 0 <= p[2] < 0.985 or not 0 < p[1] < 1e6 or not 0 <= p[3] <= 180 or not p[9] > 0:
            raise ValueError('%s: elementi impossibili %s' % (sigla, p))
        prima = p[0]
    if not d['da'] <= d['pezzi'][0][0] + 1e-3 or not d['a'] > prima - 1e-3 or not 0 < d['scarto_km'][0] <= d['scarto_km'][1]:
        raise ValueError('%s: intervallo o scarto' % sigla)
    r = sorted(p[1] * (1 + p[2] ** 2 / 2) for p in d['pezzi'])[len(d['pezzi']) // 2]        # distanza media nel tempo
    if d['scarto_km'][0] > 0.02 * r or d['scarto_km'][1] > 0.15 * r:
        raise ValueError('%s: scarto troppo grande %s' % (sigla, d['scarto_km']))


def leggi(testo):
    """{sigla: voce} da un file sonde.json; le voci che non passano i controlli si lasciano fuori."""
    fuori = {}
    try:
        doc = json.loads(testo)
        for k, d in doc.get('sonde', {}).items() if doc.get('v') == 1 else []:
            try:
                controlla(k, d)
                fuori[k] = d
            except (ValueError, KeyError, TypeError) as e:
                print('Scartata %s: %s' % (k, str(e)[:120]))
    except ValueError:
        pass
    return fuori


def scrivi(sonde):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps({'v': 1, 'fonte': 'JPL Horizons', 'nota': 'Elementi medi a pezzi, [inizio JD TDB, a km, e, i, Ω, Ω\' al giorno, ω, ω\', u, u\', u"/2], gradi, equatore del corpo.',
                                'sonde': {k: sonde[k] for k in sorted(sonde)}}, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')


# ---------------------------------------------------------------- prove senza rete
def prova():
    t0 = 2459000.5
    for nome, corpo, el, giorni in (('basso attorno a Marte', 'mars', (3657.0, 0.009, 92.7, 40, 270, 10), 60), ('ellittico attorno a Venere', 'venus', (39480.0, 0.84, 90.0, 100, 200, 0), 80),
                                    ('retrogrado attorno alla Luna', 'moon', (10000.0, 0.75, 170.0, 200, 30, 50), 40)):
        def voce(a, e, i, O, w, M):
            O, w, M, i = map(math.radians, (O, w, M, i))
            dO, dW, n = derive(corpo, a, e, i)
            return np.array([a, e * math.cos(O + w), e * math.sin(O + w), math.tan(i / 2) * math.cos(O), math.tan(i / 2) * math.sin(O), O + w + M, dO, dW, n, 0.0])
        x1 = voce(*el)
        x2 = porta(x1, giorni / 2)
        x2[0] *= 1.004                                                         # una manovra a metà: semiasse più grande, passo più lento
        x2[8] *= 1.004 ** -1.5
        passo = GIRO * TAU / x1[8]
        t = t0 + np.arange(int(giorni / passo)) * passo
        dopo = t - t0 >= giorni / 2
        f = lambda t: np.where((t - t0 >= giorni / 2)[:, None], posizioni(x2, t - t0 - giorni / 2), posizioni(x1, t - t0))
        P = f(t)
        V = (f(t + 1e-4) - f(t - 1e-4)) / (2e-4 * 86400)
        V[np.abs(t - t0 - giorni / 2) < 2e-4] = V[~dopo][-1]
        tr = dividi(corpo, t, P, V)
        pezzi, vuoti = in_fila(tr, t)
        q = np.sort(t0 + np.random.default_rng(7).uniform(0, t[-1] - t0, 3000))
        q = q[np.abs(q - t0 - giorni / 2) > passo]
        rel = np.linalg.norm(da_pezzi(corpo, pezzi, q) - f(q), axis=1) / np.linalg.norm(f(q), axis=1)
        assert len(pezzi) <= 4 and not vuoti and np.median(rel) < 0.004 and np.quantile(rel, 0.99) < 0.05, (nome, len(pezzi), vuoti, float(np.median(rel)), float(rel.max()))
        d = {'c': corpo, 'da': pezzi[0][0], 'a': float(t[-1]), 'scarto_km': [1, 5], 'pezzi': pezzi}
        controlla(nome, d)
        # gli stessi pezzi letti dalla funzione degli elementi medi di aggiorna_sonde.py (quella di MAVEN, uguale alla pagina)
        B = np.array(S.base_corpo(corpo))
        km = [math.dist(S.posizione_medi(d, float(j)), da_pezzi(corpo, pezzi, np.array([j]))[0] @ B) for j in q[::300]]
        assert max(km) < 1e-3, km
        print('1. orbiter finto, %s: %d pezzi con una manovra in mezzo, scarto mediano %.3f%% della distanza: ok' % (nome, len(pezzi), 100 * float(np.median(rel))))
    # un'orbita come quella di ARTEMIS P2, con la Terra che la cambia a ogni giro (Runge-Kutta del quarto ordine, passo di un minuto): un modello solo
    # non la segue, i pezzi sì, entro la tolleranza e con uno scarto dichiarato che torna in istanti mai visti
    mu, muT, d, nT = S.GM['moon'], S.GM['earth'], 384400.0, TAU / 27.321661 / 86400
    B, inc = np.array(S.base_corpo('moon')), math.radians(6.7)

    def acc(r, tempo):
        T = d * np.array([math.cos(nT * tempo), math.sin(nT * tempo) * math.cos(inc), math.sin(nT * tempo) * math.sin(inc)])
        v = T - r
        return -mu * r / np.linalg.norm(r) ** 3 + muT * (v / np.linalg.norm(v) ** 3 - T / d ** 3)

    a, e, giorni, h = 10500.0, 0.80, 24, 60.0
    r, v, righe = np.array([a * (1 - e), 0.0, 0.0]), np.array([0.0, math.sqrt(mu * (1 + e) / (a * (1 - e))), 0.0]), []
    for k in range(giorni * 1440 + 1):
        if k % 20 == 0:
            righe.append((t0 + k / 1440,) + tuple(r @ B) + tuple(v @ B))
        q = k * h
        k1 = acc(r, q); v2 = v + h / 2 * k1
        k2 = acc(r + h / 2 * v, q + h / 2); v3 = v + h / 2 * k2
        k3 = acc(r + h / 2 * v2, q + h / 2); v4 = v + h * k3
        k4 = acc(r + h * v3, q + h)
        r, v = r + h / 6 * (v + 2 * v2 + 2 * v3 + v4), v + h / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
    solo = S.adatta('moon', righe[:361], t0)[1] * a                             # i primi cinque giorni, la finestra più corta del modello unico
    d = di_oggi('moon', righe[::2])
    controlla('orbita con la Terra', d)
    mai = [r for r in righe[1::2] if d['da'] < r[0] < d['a']]                 # istanti che di_oggi non ha avuto
    km = scarti(np.array([math.dist(S.posizione_medi(d, r[0]), r[1:4]) for r in mai]))
    assert solo > 500 and len(d['pezzi']) < 60 and not d['vuoti'] and d['scarto_km'][0] <= 12 and d['scarto_km'][1] <= 35, (solo, d['scarto_km'], len(d['pezzi']))
    assert km[0] <= 1.3 * d['scarto_km'][0] + 2 and km[1] <= 1.3 * d['scarto_km'][1] + 5, (km, d['scarto_km'])
    print('2. orbita lunare che la Terra cambia a ogni giro: un modello solo sbaglia fino a %.0f km in 5 giorni, %d pezzi in %d giorni di %d km (mediana) e %d km (99%%): ok' % (solo, len(d['pezzi']), giorni, *km))
    note = {q['id'] for q in S.SONDE}
    assert all(k in note and c in J2 for k, c, _ in ORBITER)
    if FILE.exists():
        sonde = leggi(FILE.read_text(encoding='utf-8'))
        assert len(sonde) >= 10 and {'MRO', 'LRO', 'VEX'} <= set(sonde), sorted(sonde)
        print('3. file del sito: %d sonde, tutte con la forma giusta: ok' % len(sonde))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--solo', default='')
    ap.add_argument('--minuti', type=float, default=0, help='tempo a disposizione: oltre, le sonde che restano si fanno al giro dopo')
    ap.add_argument('--in-linea', default='', help='indirizzo del sito già pubblicato, da cui riprendere le voci più recenti')
    ap.add_argument('--solo-ripresa', action='store_true')
    ap.add_argument('--cache', default=None)
    ap.add_argument('--forza', action='store_true')
    ap.add_argument('--prova', action='store_true')
    o = ap.parse_args()
    try:
        carica_librerie()
    except ImportError as e:                                                    # riprendere i file dal sito in linea si può anche senza
        if not o.solo_ripresa:
            print('Libreria mancante (%s): le orbite passate delle sonde restano quelle di prima.' % e)
            return 0
    if o.prova:
        prova()
        print('Tutte le prove degli orbiter sono superate.')
        return 0
    sonde = leggi(FILE.read_text(encoding='utf-8')) if FILE.exists() else {}
    if o.in_linea:
        try:
            linea = leggi(fonti.in_linea(o.in_linea, 'data/storici/sonde.json'))
            riprese = [k for k, d in linea.items() if k not in sonde or d['a'] > sonde[k]['a'] + 1e-3]
            sonde.update({k: linea[k] for k in riprese})
            print('%d sonde riprese dal sito in linea' % len(riprese))
        except Exception as e:
            print('Nessun dato delle sonde da riprendere dal sito in linea (%s)' % str(e)[:80])
    if not o.solo_ripresa:
        hz = T.Orizzonte(o.cache, 0.5)
        if o.minuti:
            hz.scadenza = time.monotonic() + 60 * o.minuti
        adesso = T.jd_adesso(datetime.datetime.now(datetime.timezone.utc))
        solo, fatte = {k.strip().upper() for k in o.solo.split(',') if k.strip()}, 0
        for sigla, corpo, fine in sorted(ORBITER, key=lambda q: (q[0] in sonde, sonde.get(q[0], {}).get('a', 0))):
            v = None if o.forza else sonde.get(sigla)
            if solo and sigla not in solo or v and (fine or adesso - v['a'] < ETA_MAX):
                continue
            try:
                d = fai(hz, sigla, corpo, fine, adesso, v)
                controlla(sigla, d)
                sonde[sigla] = d
                fatte += 1
                scrivi(sonde)
            except Exception as e:
                print('%-10s non aggiornata: %s' % (sigla, str(e)[:160]))
                if hz.scadenza is not None and time.monotonic() > hz.scadenza:
                    break
        print('%d sonde aggiornate, %d richieste a Horizons' % (fatte, hz.richieste))
    if sonde:
        scrivi(sonde)
    print('%d sonde in %s' % (len(sonde), FILE.name))
    return 0 if sonde else 1


if __name__ == '__main__':
    sys.exit(main())
