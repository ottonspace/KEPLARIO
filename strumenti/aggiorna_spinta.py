#!/usr/bin/env python3
"""Aggiorna data/spinta.json: quando e quanto hanno spinto davvero le sonde con i motori elettrici, giorno per giorno.

JPL Horizons non dà la spinta, ma dà posizione e velocità. Da un giorno al successivo la sonda si integra con la sola gravità (Sole, pianeti,
Luna, e per Dawn Vesta e Cerere): la velocità che le manca per trovarsi dove Horizons la dà davvero gliel'ha messa il motore. Divisa per la
durata è l'accelerazione media di quel giorno. Il fondo (pressione della luce, piccole correzioni) sta attorno a 0,1 µm/s²; un motore
elettrico ne dà da 15 a 150.

Per ogni sonda:
 1. posizioni e velocità ogni giorno rispetto al Sole, dalla partenza alla fine della missione (o fin dove arrivano le previsioni di JPL);
 2. l'accelerazione di ogni giorno, in tre parti: lungo la velocità, di lato nel piano dell'orbita (verso l'esterno), fuori dal piano;
 3. pulizia: vicino a un pianeta la gravità conta troppo e il giorno si lascia fuori; dove Horizons unisce due pezzi di percorso la posizione
    salta (la correzione di posizione non torna con quella di velocità) e il giorno prende il valore dei vicini; lo stesso per i giorni con più
    spinta di quanta il motore ne possa dare; una spinta isolata di un giorno solo è di solito una manovra con i motori chimici e non conta;
 4. il percorso ogni cinque giorni, sull'eclittica, per disegnarlo.

Uso:   python3 strumenti/aggiorna_spinta.py                       (dalla cartella del sito)
       python3 strumenti/aggiorna_spinta.py --solo PSYCHE
       python3 strumenti/aggiorna_spinta.py --minuti 3 --in-linea https://utente.github.io/atlante
       python3 strumenti/aggiorna_spinta.py --prova                (prove senza rete)
Serve numpy: se manca non cambia nulla. Esce con 0 se il file è valido, con 1 altrimenti.
"""
import argparse, datetime, json, math, pathlib, sys, time, urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import aggiorna_sonde as S
import aggiorna_traiettorie as T

FILE = pathlib.Path(__file__).resolve().parent.parent / 'data' / 'spinta.json'
UA, GIORNO, CLUCE, OBL = 149597870.7, 86400.0, 299792.458, math.radians(23.4392911)
PASSI = 24                             # passi d'integrazione al giorno
OGNI = 5                               # giorni fra due punti del percorso
ACCESO, CODA = 4.0, 1.5                # µm/s²: sopra il primo valore il motore è acceso; sopra il secondo lo è se lo è un giorno accanto
ETA_MAX = 14.0                         # giorni: una missione in corso più giovane non si rifà
# pianeti e Luna: numero Horizons e distanza (km) sotto la quale il giorno si lascia fuori
VICINI = {'mercury': ('199', 6e5), 'venus': ('299', 2e6), 'earth': ('399', 3e6), 'moon': ('301', 2e6), 'mars': ('499', 2e6),
          'jupiter': ('5', 5e7), 'saturn': ('6', 5e7), 'uranus': ('7', 5e7), 'neptune': ('8', 5e7)}
# Sonde: accelerazione più grande possibile per quel motore (µm/s²: spinta massima diviso la massa a fine viaggio, con un margine), fine della
# missione (None = in corso), asteroidi raggiunti (numero Horizons, GM in km³/s², distanza sotto la quale ci gira attorno). Il resto è in aggiorna_sonde.py.
# Hayabusa manca: Horizons ne ha solo gli ultimi diciotto mesi.
SONDE = {'DS1': (215.0, '2001-12-18', {}),
         'DAWN': (110.0, '2015-04-20', {'vesta': ('2000004', 17.288245, 5000.0), 'ceres': ('2000001', 62.6284, 14000.0)}),
         'HAY2': (62.0, None, {}), 'BEPI': (78.0, '2026-11-21', {}), 'PSYCHE': (115.0, None, {})}


def carica_librerie():
    global np
    import numpy as np


# ---------------------------------------------------------------- l'accelerazione che la gravità non spiega
def hermite(A, B, s, dt):
    """Posizioni fra le righe di A e quelle di B (jd, x, y, z, vx, vy, vz), alla frazione s dell'intervallo."""
    s2, s3 = s * s, s ** 3
    return (2 * s3 - 3 * s2 + 1) * A[:, 1:4] + (s3 - 2 * s2 + s) * dt * A[:, 4:7] + (3 * s2 - 2 * s3) * B[:, 1:4] + (s3 - s2) * dt * B[:, 4:7]


def gravita(r, v, corpi, gm):
    """km/s² rispetto al Sole: Sole con la correzione relativistica, gli altri corpi con il termine indiretto."""
    d = np.linalg.norm(r, axis=1)[:, None]
    m = S.GM['sun']
    a = -m * r / d ** 3 + m / (CLUCE ** 2 * d ** 3) * ((4 * m / d - (v * v).sum(1)[:, None]) * r + 4 * (r * v).sum(1)[:, None] * v)
    for k, p in corpi.items():
        q = p - r
        a = a + gm[k] * (q / np.linalg.norm(q, axis=1)[:, None] ** 3 - p / np.linalg.norm(p, axis=1)[:, None] ** 3)
    return a


def misura(R, corpi, gm):
    """R: righe della sonda; corpi: {nome: righe} agli stessi istanti. Torna, per ogni intervallo, l'accelerazione dalla velocità e quella dalla posizione
    (µm/s²: uguali se la spinta è costante) e la distanza minima da ogni corpo (km)."""
    A, B = R[:-1], R[1:]
    dt = GIORNO * (B[:, 0] - A[:, 0])[:, None]
    h = dt / PASSI
    r, v = A[:, 1:4].copy(), A[:, 4:7].copy()
    posti = lambda s: {k: hermite(p[:-1], p[1:], s, dt) for k, p in corpi.items()}
    P0 = posti(0.0)
    minima = {k: np.linalg.norm(p - r, axis=1) for k, p in P0.items()}
    for i in range(PASSI):
        Pm, P1 = posti((i + 0.5) / PASSI), posti((i + 1) / PASSI)
        a1 = gravita(r, v, P0, gm)
        v2 = v + h / 2 * a1
        a2 = gravita(r + h / 2 * v, v2, Pm, gm)
        v3 = v + h / 2 * a2
        a3 = gravita(r + h / 2 * v2, v3, Pm, gm)
        v4 = v + h * a3
        a4 = gravita(r + h * v3, v4, P1, gm)
        r, v = r + h / 6 * (v + 2 * v2 + 2 * v3 + v4), v + h / 6 * (a1 + 2 * a2 + 2 * a3 + a4)
        P0 = P1
        for k, p in P0.items():
            minima[k] = np.minimum(minima[k], np.linalg.norm(p - r, axis=1))
    return (B[:, 4:7] - v) / dt * 1e9, 2 * (B[:, 1:4] - r) / dt ** 2 * 1e9, minima


def assi(R):
    """Terna di ogni riga: avanti (lungo la velocità), di lato nel piano (verso l'esterno), fuori dal piano (lungo il momento angolare)."""
    r, v = R[:, 1:4], R[:, 4:7]
    t = v / np.linalg.norm(v, axis=1)[:, None]
    w = np.cross(r, v)
    w /= np.linalg.norm(w, axis=1)[:, None]
    return t, np.cross(t, w), w


def pulisci(a, b, fuori, massima):
    """Dalle accelerazioni di ogni giorno (da velocità e da posizione) agli archi di spinta. fuori: giorni che non si misurano.
    Torna (accelerazioni pulite, zero dove il motore è spento; giorni riempiti con i vicini)."""
    n = len(a)
    m = np.linalg.norm(a, axis=1)
    salto = ~fuori & (m > ACCESO) & ((np.linalg.norm(b - a, axis=1) > 1.5 * m + 20) | (m > massima))
    buoni = ~fuori & ~salto
    on = buoni & (m > ACCESO)
    on |= buoni & (m > CODA) & (np.r_[False, on[:-1]] | np.r_[on[1:], False])
    c, riempiti = np.where(on[:, None], a, 0.0), []
    i = 0
    while i < n:                                                               # un salto fra due giorni di spinta: la media dei vicini
        if not salto[i]:
            i += 1
            continue
        j = i
        while j < n and salto[j]:
            j += 1
        if i > 0 and j < n and on[i - 1] and on[j] and j - i <= 15:
            for k in range(i, j):
                f = (k - i + 1) / (j - i + 1)
                c[k] = (1 - f) * a[i - 1] + f * a[j]
                on[k] = True
                riempiti.append(k)
        i = j
    i = 0
    while i < n:                                                               # archi di un giorno o due con poca spinta: correzioni, non il motore elettrico
        if not on[i]:
            i += 1
            continue
        j = i
        while j < n and on[j]:
            j += 1
        if j - i < 3 and np.linalg.norm(c[i:j], axis=1).sum() * 0.0864 < 3.0:
            c[i:j] = 0
        i = j
    return c, riempiti


def intervalli(q):
    """[(inizio, fine)] dei tratti veri di un vettore di sì e no; la fine è esclusa."""
    d = np.diff(np.r_[0, q.astype(int), 0])
    return list(zip(np.where(d == 1)[0].tolist(), np.where(d == -1)[0].tolist()))


def riassumi(R, corpi, gm, soglie, massima, orbite=()):
    """La voce del file per una sonda. soglie: {corpo: distanza sotto la quale il giorno si lascia fuori}; orbite: i corpi attorno a cui la sonda gira."""
    a, b, minima = misura(R, corpi, gm)
    fuori = np.zeros(len(a), bool)
    for k, d in soglie.items():
        fuori |= minima[k] < d
    # dopo l'arrivo attorno a un corpo la spinta non si misura più, anche nei giorni in cui l'orbita sale sopra la soglia
    giri = []
    for k in orbite:
        q = np.where(minima[k] < soglie[k])[0]
        if len(q):
            fuori[q[0]:q[-1] + 1] = True
            giri.append([int(q[0]), int(q[-1]) + 1, k])
    t, n, w = assi((R[:-1] + R[1:]) / 2)                                       # la terna di metà giornata: vicino al Sole gira anche di 5° al giorno
    c, riempiti = pulisci(a, b, fuori, massima)
    v = np.rint(10 * np.stack([(c * t).sum(1), (c * n).sum(1), (c * w).sum(1)], 1)).astype(int)
    archi = [[i, v[i:j].ravel().tolist()] for i, j in intervalli(np.abs(v).sum(1) > 0)]
    vicino = []
    for k, d in soglie.items():
        if k in orbite or k == 'moon':
            continue
        for i, j in intervalli(minima[k] < d):
            vicino.append([int(i + np.argmin(minima[k][i:j])), k])
    e = R[::OGNI, 1:4] / UA * 1e4
    p = np.rint(np.stack([e[:, 0], e[:, 1] * math.cos(OBL) + e[:, 2] * math.sin(OBL), e[:, 2] * math.cos(OBL) - e[:, 1] * math.sin(OBL)], 1)).astype(int)
    quieti = ~fuori & (np.linalg.norm(c, axis=1) == 0) & (np.linalg.norm(a, axis=1) < CODA)
    return {'da': float(R[0, 0]), 'n': len(a), 'ogni': OGNI, 'p': p.ravel().tolist(), 'archi': archi, 'vicino': sorted(vicino), 'orbita': sorted(giri), 'riempiti': riempiti,
            'fondo': round(float(np.median(np.linalg.norm(a[quieti], axis=1))), 3) if quieti.any() else 0.0}


def fai(hz, sigla, adesso, log=print):
    massima, fine, asteroidi = SONDE[sigla]
    cmd = next(q['cmd'] for q in S.SONDE_FISSE if q['id'] == sigla)
    nome, primo, ultimo = hz.copertura(cmd)
    if fine:
        ultimo = min(ultimo, S.jd_di(*map(int, fine.split('-'))) + 1)
    da, a = math.ceil(primo) + 0.5, math.floor(ultimo) - 0.5                   # mezzanotti TDB dentro la copertura
    righe = lambda c: np.array(hz.serie(c, 'sun', da, a, 1440)[1])
    R = righe(cmd)
    da, a = R[0, 0], R[-1, 0]
    corpi = {k: righe(c) for k, (c, _) in VICINI.items()}
    corpi.update({k: righe(c) for k, (c, _, _) in asteroidi.items()})
    if any(len(p) != len(R) for p in corpi.values()):
        raise RuntimeError('righe diverse fra la sonda e i pianeti')
    gm = dict(S.GM, **{k: g for k, (_, g, _) in asteroidi.items()})
    soglie = dict({k: d for k, (_, d) in VICINI.items()}, **{k: d for k, (_, _, d) in asteroidi.items()})
    d = riassumi(R, corpi, gm, soglie, massima, tuple(asteroidi))
    d['fatto'] = round(adesso, 3)
    log('%-7s %s → %s, %d archi di spinta, %d giorni, %.0f m/s, %d giorni riempiti, fondo %.2f µm/s²' % (
        sigla, S.testo_data(da)[:10], S.testo_data(a)[:10], len(d['archi']), *totale(d), len(d['riempiti']), d['fondo']))
    return d


def totale(d):
    """(giorni accesi, Δv in m/s) di una voce del file."""
    v = [math.hypot(*q[i:i + 3]) for _, q in d['archi'] for i in range(0, len(q), 3)]
    return len(v), sum(v) * 0.1 * GIORNO * 1e-6


# ---------------------------------------------------------------- file
def controlla(sigla, d):
    """Solleva ValueError se la voce non ha la forma che la pagina si aspetta."""
    if sigla not in SONDE or not 2440000.5 < d['da'] < 2500000 or not 100 < d['n'] < 20000 or d['ogni'] != OGNI or len(d['p']) != 3 * (d['n'] // OGNI + 1):
        raise ValueError('%s: formato' % sigla)
    if not all(isinstance(x, int) and abs(x) < 400000 for x in d['p']):
        raise ValueError('%s: percorso' % sigla)
    fine = 0
    for i, q in d['archi']:
        if i < fine or not q or len(q) % 3 or not all(isinstance(x, int) for x in q) or i + len(q) // 3 > d['n']:
            raise ValueError('%s: arco %s' % (sigla, i))
        if max(math.hypot(*q[k:k + 3]) for k in range(0, len(q), 3)) > 10 * SONDE[sigla][0] + 2:
            raise ValueError('%s: spinta impossibile' % sigla)
        fine = i + len(q) // 3
    if not d['archi'] or not all(0 <= i < d['n'] and k in S.GM for i, k in d['vicino']) or not all(0 <= i < j <= d['n'] for i, j, _ in d['orbita']) or not 0 <= d['fondo'] < CODA:
        raise ValueError('%s: eventi' % sigla)


def leggi(testo):
    """{sigla: voce} da un file spinta.json; le voci che non passano i controlli si lasciano fuori."""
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
    FILE.write_text(json.dumps({'v': 1, 'fonte': 'JPL Horizons', 'nota': 'Accelerazione media di ogni giorno acceso, decimi di µm/s²: avanti, di lato verso l\'esterno, fuori dal piano. '
                                'Giorni contati da «da» (JD TDB). Percorso p ogni «ogni» giorni: x, y, z eclittiche in decimillesimi di unità astronomica.',
                                'sonde': {k: sonde[k] for k in sorted(sonde)}}, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')


# ---------------------------------------------------------------- prove senza rete
def prova():
    m, gm = S.GM['sun'], dict(S.GM)
    n = 700
    giorni = np.arange(n + 1.0)
    # un pianeta finto su un cerchio (Giove) e uno che la sonda sfiora
    def cerchio(r, fase):
        w = math.sqrt(m / r ** 3)
        u = w * giorni * GIORNO + fase
        z = 0 * u
        return np.stack([2460000.5 + giorni, r * np.cos(u), r * np.sin(u), z, -r * w * np.sin(u), r * w * np.cos(u), z], 1)
    corpi = {'jupiter': cerchio(7.785e8, 1.0), 'mars': cerchio(2.279e8, 2.2)}
    # spinta vera, µm/s², nella terna avanti-lato-fuori: due archi, il secondo con la direzione che gira
    vera = np.zeros((n, 3))
    vera[40:300] = (60, -12, 8)
    vera[420:640, 0] = -40 * np.cos(np.linspace(0, 1.2, 220))
    vera[420:640, 2] = 40 * np.sin(np.linspace(0, 1.2, 220))
    s = np.array([[1.5e8, 0, 0, 0, math.sqrt(m / 1.5e8) * math.cos(0.05), math.sqrt(m / 1.5e8) * math.sin(0.05)]])
    righe, passi = [s[0].copy()], 48
    for g in range(n):
        A = {k: p[g:g + 2] for k, p in corpi.items()}
        dt = np.array([[GIORNO]])
        t, l, w = assi(np.r_[0.0, s[0]][None])
        extra = (vera[g][0] * t + vera[g][1] * l + vera[g][2] * w) * 1e-9
        def f(q, x):
            P = {k: hermite(p[:1], p[1:], x, dt) for k, p in A.items()}
            return np.c_[q[:, 3:], gravita(q[:, :3], q[:, 3:], P, gm) + extra]
        for i in range(passi):
            h, x = GIORNO / passi, i / passi
            k1 = f(s, x); k2 = f(s + h / 2 * k1, x + .5 / passi); k3 = f(s + h / 2 * k2, x + .5 / passi); k4 = f(s + h * k3, x + 1 / passi)
            s = s + h / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
        righe.append(s[0].copy())
    R = np.c_[2460000.5 + giorni, np.array(righe)]
    a, b, minima = misura(R, corpi, gm)
    t, l, w = assi(R[:-1])
    trovata = np.stack([(a * t).sum(1), (a * l).sum(1), (a * w).sum(1)], 1)
    scarto = np.abs(trovata - vera).max()
    assert scarto < 0.02 and np.abs(b - a).max() < 0.05, (float(scarto), float(np.abs(b - a).max()))
    print('1. sonda finta con due archi di spinta: accelerazione ritrovata entro %.3f µm/s² su 60: ok' % scarto)
    # un salto di 2 000 km a metà del primo arco (due pezzi di percorso uniti male), un giorno impossibile, una correzione isolata di 1 m/s
    Q = R.copy()
    Q[171:, 1] += 2000.0
    a, b, minima = misura(Q, corpi, gm)
    a[200] *= 5
    a[350] = a[350] + 1e6 / GIORNO * np.array([1.0, 0, 0])
    c, riempiti = pulisci(a, b, np.zeros(n, bool), 90.0)
    dv = np.linalg.norm(c, axis=1).sum() * 0.0864
    atteso = np.linalg.norm(vera, axis=1).sum() * 0.0864
    assert riempiti == [170, 200] and not c[350].any() and abs(dv / atteso - 1) < 5e-3, (riempiti, c[350], dv, atteso)
    print('2. salto nei dati, giorno impossibile, correzione isolata: %.1f m/s invece di %.1f, %d giorni riempiti: ok' % (dv, atteso, len(riempiti)))
    d = riassumi(R, corpi, gm, {'mars': 2e7, 'jupiter': 5e7}, 90.0)
    d['fatto'] = 2460800.0
    controlla('BEPI', dict(d))
    g, tot = totale(d)
    assert abs(tot / (np.linalg.norm(vera[np.linalg.norm(trovata, axis=1) > 0], axis=1).sum() * 0.0864) - 1) < 0.2 and g > 300
    for guasto in (dict(d, ogni=4), dict(d, archi=[]), dict(d, archi=[[0, [9000, 0, 0]]]), dict(d, archi=[[5, [600, 0, 0] * 9], [6, [600, 0, 0]]])):
        try:
            controlla('BEPI', guasto)
        except ValueError:
            continue
        raise AssertionError('un file guasto è passato')
    print('3. la voce del file e i suoi controlli: ok')
    assert all(any(q['id'] == k for q in S.SONDE_FISSE) for k in SONDE)
    if FILE.exists():
        sonde = leggi(FILE.read_text(encoding='utf-8'))
        assert set(sonde) == set(SONDE), sorted(sonde)
        # contro i numeri pubblicati: Hayabusa 2, terza fase dei motori a ioni (10 gennaio – 3 giugno 2018), 393 m/s; Dawn fino a Vesta, 6,7 km/s
        def fra(k, x, y):
            q = sonde[k]
            i0, i1 = S.jd_di(*x) - q['da'], S.jd_di(*y) - q['da']
            return sum(math.hypot(*v[j:j + 3]) for i, v in q['archi'] for j in range(0, len(v), 3) if i0 <= i + j // 3 < i1) * 0.1 * GIORNO * 1e-6
        h, w = fra('HAY2', (2018, 1, 1), (2018, 6, 6)), fra('DAWN', (2007, 9, 28), (2011, 7, 17))
        assert abs(h - 393) < 6 and abs(w - 6700) < 150, (h, w)
        print('4. file del sito: %d sonde; Hayabusa 2 nel 2018 %.0f m/s (pubblicati 393), Dawn fino a Vesta %.0f m/s (pubblicati 6700): ok' % (len(sonde), h, w))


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
    except ImportError as e:                                                    # riprendere il file dal sito in linea si può anche senza
        if not o.solo_ripresa:
            print('Libreria mancante (%s): la spinta delle sonde resta quella di prima.' % e)
            return 0
    if o.prova:
        prova()
        print('Tutte le prove della spinta sono superate.')
        return 0
    sonde = leggi(FILE.read_text(encoding='utf-8')) if FILE.exists() else {}
    if o.in_linea:
        try:
            with urllib.request.urlopen(urllib.request.Request(o.in_linea.rstrip('/') + '/data/spinta.json', headers={'User-Agent': T.AGENTE}), timeout=60) as r:
                linea = leggi(r.read().decode('utf-8'))
            riprese = [k for k, d in linea.items() if k not in sonde or d['fatto'] > sonde[k]['fatto'] + 1e-3]
            sonde.update({k: linea[k] for k in riprese})
            print('%d sonde riprese dal sito in linea' % len(riprese))
        except Exception as e:
            print('Nessun dato di spinta da riprendere dal sito in linea (%s)' % str(e)[:80])
    if not o.solo_ripresa:
        hz = T.Orizzonte(o.cache, 0.5)
        if o.minuti:
            hz.scadenza = time.monotonic() + 60 * o.minuti
        adesso = T.jd_adesso(datetime.datetime.now(datetime.timezone.utc))
        solo, fatte = {k.strip().upper() for k in o.solo.split(',') if k.strip()}, 0
        for sigla in sorted(SONDE, key=lambda k: (k in sonde, sonde.get(k, {}).get('fatto', 0))):
            v, fine = None if o.forza else sonde.get(sigla), SONDE[sigla][1]
            finita = fine and adesso > S.jd_di(*map(int, fine.split('-'))) + 30
            if solo and sigla not in solo or v and (finita or adesso - v['fatto'] < ETA_MAX):
                continue
            try:
                d = fai(hz, sigla, adesso)
                controlla(sigla, d)
                sonde[sigla] = d
                fatte += 1
                scrivi(sonde)
            except Exception as e:
                print('%-7s non aggiornata: %s' % (sigla, str(e)[:160]))
                if hz.scadenza is not None and time.monotonic() > hz.scadenza:
                    break
        print('%d sonde aggiornate, %d richieste a Horizons' % (fatte, hz.richieste))
    if sonde:
        scrivi(sonde)
    print('%d sonde in %s' % (len(sonde), FILE.name))
    return 0 if sonde else 1


if __name__ == '__main__':
    sys.exit(main())
