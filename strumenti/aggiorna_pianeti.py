#!/usr/bin/env python3
"""Prepara data/pianeti/: effemeridi precise degli otto pianeti dal 1800 al 2200, dalle effemeridi JPL DE440.

Servono al Laboratorio (Orbite e manovre): «Tra pianeti», il sorvolo di un pianeta a una data e la «Missione con più sorvoli».
Il browser non può leggere il file di JPL (114 MB) né chiedere le posizioni a Horizons (il servizio non permette richieste da
altri siti), quindi le prepara questo strumento e le pubblica con il sito.

Per ogni pianeta il file DE440 di JPL dà, a polinomi di Chebyshev, il moto rispetto al baricentro del sistema solare. Lo strumento
ne ricava posizione e velocità rispetto al centro del Sole, nell'eclittica e equinozio J2000 (obliquità 84381,448″, la terna di
JPL Horizons e degli asteroidi della pagina), in tempo TDB, e le riduce a nuovi polinomi di Chebyshev a tratti uguali:
 1. per ogni tratto (da 32 a 128 giorni secondo il pianeta, allineati ai tratti di DE440) un adattamento ai minimi quadrati
    su 3(n + 1) nodi di Chebyshev, poi i coefficienti diventano interi in decimi di metro;
 2. verifica su una griglia sfalsata (40 istanti per tratto e i due capi, mai usati per adattare): posizione e velocità contro DE440;
    lo scarto massimo va nel file e non può superare TOLL_KM (10 m);
 3. nel file vanno anche 20 stati di DE440 in istanti a caso, per la prova interna della pagina.
I file sono a pezzi di 50 anni (l'ultimo di 51, fino al 1° gennaio 2201), così la pagina scarica solo quelli delle date che usi.
Punti: centro di Mercurio, Venere e Terra; per Marte e i pianeti giganti il baricentro del sistema con le lune (DE440 non contiene
i centri: il centro di Marte ne dista meno di un metro, quelli dei giganti fino a 220 km per Giove e 312 km per Saturno).

Uso:   python3 strumenti/aggiorna_pianeti.py --bsp de440.bsp        rifà tutti i file (servono numpy e jplephem; senza --bsp
                                                                    scarica DE440 da JPL in una cartella temporanea)
       python3 strumenti/aggiorna_pianeti.py --bsp de440.bsp --verifica      ricontrolla i file pubblicati contro DE440 in istanti nuovi
       python3 strumenti/aggiorna_pianeti.py --horizons 60          confronta i file con JPL Horizons (in rete), 60 istanti per pianeta
       python3 strumenti/aggiorna_pianeti.py --delta-t              ricava da Horizons il ΔT prima del 1962 e stampa la tabella della pagina
       python3 strumenti/aggiorna_pianeti.py --prova                prove senza rete né librerie: file pubblicati e calcolo dei polinomi
DE440 non cambia: i file si rifanno solo se JPL pubblica effemeridi nuove (allora si cambia FILE_DE) o se cambia questo strumento.
"""
import argparse, bisect, datetime, hashlib, json, math, os, pathlib, random, sys, tempfile, time, urllib.parse, urllib.request

RADICE = pathlib.Path(__file__).resolve().parent.parent
CARTELLA = RADICE / 'data' / 'pianeti'
FILE_DE = 'de440.bsp'
URL_DE = 'https://ssd.jpl.nasa.gov/ftp/eph/planets/bsp/' + FILE_DE
SHA256_DE = 'a4ce9bf9b3282becc9f4b2ac3cebe03a2ae7599981aabd7265fd8482fff7c4b5'
API = 'https://ssd.jpl.nasa.gov/api/horizons.api'
AGENTE = 'keplario/1.0 (effemeridi dei pianeti per il laboratorio)'

J0_DE = 2287184.5               # inizio di DE440 (1549-12-31): i tratti si allineano a quelli del file di JPL
ANNI = [1800, 1850, 1900, 1950, 2000, 2050, 2100, 2150]     # inizio di ogni file (1° gennaio, 0 h TDB)
ANNO_FINE = 2201                # l'ultimo file arriva al 1° gennaio 2201
MARGINE = 2.0                   # giorni coperti in più a ogni capo: una data UTC vicina al confine sta in tutti e due i file
TOLL_KM = 0.01                  # scarto massimo ammesso da DE440, km
UNITA = 1e-4                    # i coefficienti si scrivono come interi in decimi di metro
N_VERIFICA = 40                 # istanti di verifica per tratto, più i due capi
N_RIF = 20                      # stati di DE440 scritti in ogni file per la prova della pagina
EPS = math.radians(84381.448 / 3600)     # obliquità di J2000 della terna eclittica di JPL (IAU 1976)
AU = 149597870.7

# chiave della pagina: NAIF (punto), catena di segmenti di DE440, passo (giorni), grado, nomi
PIANETI = {
    'mercury': (199, [(0, 1), (1, 199)], 32, 22, ['Mercurio', 'Mercury'], ['centro di Mercurio', 'centre of Mercury']),
    'venus':   (299, [(0, 2), (2, 299)], 128, 24, ['Venere', 'Venus'], ['centro di Venere', 'centre of Venus']),
    'earth':   (399, [(0, 3), (3, 399)], 32, 23, ['Terra', 'Earth'], ['centro della Terra', 'centre of the Earth']),
    'mars':    (4, [(0, 4)], 128, 23, ['Marte', 'Mars'], ['baricentro di Marte e delle sue lune, a meno di un metro dal centro del pianeta',
                                                        'barycentre of Mars and its moons, less than a metre from the planet\'s centre']),
    'jupiter': (5, [(0, 5)], 128, 22, ['Giove', 'Jupiter'], ['baricentro del sistema di Giove, fino a 220 km dal centro del pianeta',
                                                          'barycentre of the Jupiter system, up to 220 km from the planet\'s centre']),
    'saturn':  (6, [(0, 6)], 128, 22, ['Saturno', 'Saturn'], ['baricentro del sistema di Saturno, fino a 312 km dal centro del pianeta',
                                                           'barycentre of the Saturn system, up to 312 km from the planet\'s centre']),
    'uranus':  (7, [(0, 7)], 128, 22, ['Urano', 'Uranus'], ['baricentro del sistema di Urano, fino a 45 km dal centro del pianeta',
                                                         'barycentre of the Uranus system, up to 45 km from the planet\'s centre']),
    'neptune': (8, [(0, 8)], 128, 22, ['Nettuno', 'Neptune'], ['baricentro del sistema di Nettuno, fino a 75 km dal centro del pianeta',
                                                            'barycentre of the Neptune system, up to 75 km from the planet\'s centre']),
}


# ---------------------------------------------------------------- tempo e nomi

def jd_anno(y):
    """Giorno giuliano del 1° gennaio (0 h) di un anno del calendario gregoriano."""
    return 2451544.5 + (datetime.date(y, 1, 1) - datetime.date(2000, 1, 1)).days


def confini():
    return [jd_anno(y) for y in ANNI] + [jd_anno(ANNO_FINE)]


def id_file(chiave, anno):
    return '%s_%d' % (chiave, anno)


def iso_utc(t):
    return t.strftime('%Y-%m-%dT%H:%M:%SZ')


def data_testo(jd):
    z = int(jd + 0.5); f = jd + 0.5 - z
    al = int((z - 1867216.25) / 36524.25); a = z + 1 + al - int(al / 4) if z >= 2299161 else z
    b = a + 1524; c = int((b - 122.1) / 365.25); d = int(365.25 * c); e = int((b - d) / 30.6001)
    g = b - d - int(30.6001 * e) + f; m = e - 1 if e < 14 else e - 13; y = c - 4716 if m > 2 else c - 4715
    s = round((g - int(g)) * 86400)
    return '%04d-%02d-%02d %02d:%02d:%02d' % (y, m, int(g), s // 3600, s % 3600 // 60, s % 60)


# ---------------------------------------------------------------- polinomi di Chebyshev (Python puro: servono anche alle prove)

def cheb_valuta(c, tau):
    """Valore e derivata (rispetto a tau) della serie di Chebyshev c."""
    n = len(c) - 1
    T0, T1, D0, D1 = 1.0, tau, 0.0, 1.0
    v = c[0] + (c[1] * tau if n >= 1 else 0.0); d = c[1] if n >= 1 else 0.0
    for k in range(2, n + 1):
        T2 = 2 * tau * T1 - T0; D2 = 2 * T1 + 2 * tau * D1 - D0
        v += c[k] * T2; d += c[k] * D2
        T0, T1, D0, D1 = T1, T2, D1, D2
    return v, d


def tratti_di(doc):
    n1 = doc['grado'] + 1; u = doc['unita_km']; t = doc['t']; c = doc['c']; out = []
    for i in range(len(t) - 1):
        b = 3 * n1 * i
        out.append((t[i], t[i + 1], [[c[b + k * n1 + j] * u for j in range(n1)] for k in range(3)]))
    return out


def stato(seg, jd):
    """Posizione (km) e velocità (km/s) da un tratto (s0, s1, coefficienti)."""
    s0, s1, c = seg
    w = s1 - s0; tau = (2 * jd - s0 - s1) / w
    r, v = [], []
    for k in range(3):
        a, d = cheb_valuta(c[k], tau)
        r.append(a); v.append(d * 2 / (w * 86400))
    return r, v


def stato_doc(tratti, jd):
    t0 = [s[0] for s in tratti]
    i = max(0, min(len(tratti) - 1, bisect.bisect_right(t0, jd) - 1))
    return stato(tratti[i], jd)


def coefficienti_nodi(f, s0, s1, grado):
    """Interpolazione sui nodi di Chebyshev (Python puro, per le prove): coefficienti di f(jd) -> [x, y, z] su [s0, s1]."""
    m = grado + 1; th = [(k + 0.5) * math.pi / m for k in range(m)]
    val = [f(0.5 * (s0 + s1) + 0.5 * (s1 - s0) * math.cos(a)) for a in th]
    out = []
    for q in range(3):
        cq = []
        for j in range(m):
            s = sum(val[k][q] * math.cos(j * th[k]) for k in range(m)) * 2 / m
            cq.append(s / 2 if j == 0 else s)
        out.append(cq)
    return out


# ---------------------------------------------------------------- DE440 (servono numpy e jplephem)

def apri_de(percorso):
    from jplephem.spk import SPK
    p = pathlib.Path(percorso) if percorso else pathlib.Path(tempfile.gettempdir()) / FILE_DE
    if not p.exists():
        print('scarico %s (114 MB) in %s' % (URL_DE, p))
        req = urllib.request.Request(URL_DE, headers={'User-Agent': AGENTE})
        with urllib.request.urlopen(req, timeout=600) as r, open(str(p) + '.parziale', 'wb') as f:
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                f.write(b)
        os.replace(str(p) + '.parziale', p)
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    if h.hexdigest() != SHA256_DE:
        raise RuntimeError('%s non è il file DE440 atteso (sha256 %s)' % (p, h.hexdigest()))
    return SPK.open(str(p))


class Effemeridi:
    """Stati eliocentrici (eclittica J2000, km e km/s) di DE440 per un pianeta, a vettori di istanti TDB."""
    def __init__(self, spk):
        import numpy as np
        self.np, self.spk = np, spk
        ce, se = math.cos(EPS), math.sin(EPS)
        self.R = np.array([[1.0, 0, 0], [0, ce, se], [0, -se, ce]])

    def _pv(self, via, jd, jd2):
        np = self.np
        p = np.zeros((3, len(jd))); v = np.zeros((3, len(jd)))
        for a, b in via:
            q, w = self.spk[a, b].compute_and_differentiate(jd, jd2)
            p += q; v += w
        return p, v / 86400.0

    def stati(self, chiave, jd, jd2=None):
        """jd + jd2: un istante in due parti (inizio del tratto e frazione), perché un solo numero a 2,4 milioni di giorni
        arrotonda il tempo a 40 µs, cioè fino a 2 m sulla posizione di Mercurio."""
        np = self.np
        jd = np.asarray(jd, dtype=float); jd2 = np.zeros_like(jd) if jd2 is None else np.asarray(jd2, dtype=float)
        p, v = self._pv(PIANETI[chiave][1], jd, jd2)
        ps, vs = self._pv([(0, 10)], jd, jd2)
        return self.R @ (p - ps), self.R @ (v - vs)


def costruisci(eff, chiave, anno, adesso):
    """Documento di un pianeta per il pezzo che comincia nell'anno dato."""
    np = eff.np
    naif, _, L, N, nome, punto = PIANETI[chiave]
    B = confini(); k = ANNI.index(anno); a, b = B[k] - MARGINE, B[k + 1] + MARGINE
    s0 = J0_DE + math.floor((a - J0_DE) / L) * L
    nseg = int(math.ceil((b - s0) / L)); starts = s0 + L * np.arange(nseg)
    # 1. adattamento ai minimi quadrati sui nodi di Chebyshev di ogni tratto
    m = 3 * (N + 1)
    tau = np.cos((np.arange(m) + 0.5) * np.pi / m)[::-1]
    V = np.polynomial.chebyshev.chebvander(tau, N)
    pinv = np.linalg.pinv(V)
    P, _ = eff.stati(chiave, np.repeat(starts, m), np.tile((tau + 1) * L / 2, nseg))
    C = np.einsum('km,cnm->nck', pinv, P.reshape(3, nseg, m))            # (tratti, coordinate, coefficienti) in km
    Q = np.rint(C / UNITA).astype(np.int64)
    Cq = Q * UNITA
    # 2. verifica su una griglia sfalsata: posizione e velocità contro DE440
    tt = np.concatenate([[-1.0], -1 + 2 * (np.arange(N_VERIFICA) + 0.37) / N_VERIFICA, [1.0]]); q = len(tt)    # anche i due capi del tratto
    Vt = np.polynomial.chebyshev.chebvander(tt, N)
    Dt = np.zeros((q, N + 1))
    for j in range(N + 1):
        e = np.zeros(N + 1); e[j] = 1
        Dt[:, j] = np.polynomial.chebyshev.chebval(tt, np.polynomial.chebyshev.chebder(e))
    Pt, Vv = eff.stati(chiave, np.repeat(starts, q), np.tile((tt + 1) * L / 2, nseg))
    Pf = np.einsum('qk,nck->cnq', Vt, Cq).reshape(3, -1)
    Vf = (np.einsum('qk,nck->cnq', Dt, Cq) * 2 / (L * 86400)).reshape(3, -1)
    ep = float(np.max(np.linalg.norm(Pf - Pt, axis=0))); ev = float(np.max(np.linalg.norm(Vf - Vv, axis=0)))
    # 3. stati di riferimento in istanti a caso del pezzo (sempre gli stessi per lo stesso file)
    rnd = random.Random(int(hashlib.sha1(id_file(chiave, anno).encode()).hexdigest()[:12], 16))
    jr = sorted(round(B[k] + rnd.random() * (B[k + 1] - B[k]), 6) for _ in range(N_RIF))
    Pr, Vr = eff.stati(chiave, jr)
    rif = [[j] + [round(float(x), 6) for x in Pr[:, i]] + [round(float(x), 9) for x in Vr[:, i]] for i, j in enumerate(jr)]
    t = [float(x) for x in starts] + [float(starts[-1] + L)]
    return {'versione': 1, 'id': id_file(chiave, anno), 'corpo': chiave, 'naif': naif, 'nome': nome, 'punto': punto,
            'fonte': 'JPL DE440', 'file_jpl': FILE_DE, 'sha256_jpl': SHA256_DE,
            'terna': 'eclittica ed equinozio J2000 (obliquità 84381,448″), centro del Sole', 'tempo': 'TDB',
            'anni': [anno, ANNI[k + 1] if k + 1 < len(ANNI) else ANNO_FINE], 'inizio': t[0], 'fine': t[-1],
            'grado': N, 'passo_giorni': L, 'unita_km': UNITA, 't': t, 'c': [int(x) for x in Q.ravel()],
            'verifica': {'istanti': int(nseg * q), 'errore_km': math.ceil(ep * 1e5) / 1e5, 'errore_vel_mm_s': math.ceil(ev * 1e8) / 1e2, 'toll_km': TOLL_KM},
            'rif': rif, 'generato': iso_utc(adesso)}


def controlla_documento(doc, chiave=None, anno=None):
    """Elenco dei problemi del file (vuoto se va bene). Python puro."""
    p = []
    try:
        for k in ('id', 'corpo', 't', 'c', 'grado', 'unita_km', 'inizio', 'fine', 'verifica', 'rif', 'anni', 'tempo'):
            if k not in doc:
                p.append('manca ' + k)
        if p:
            return p
        if chiave and (doc['corpo'] != chiave or doc['id'] != id_file(chiave, anno)):
            p.append('file di un altro pianeta o di un altro periodo')
        t, n1 = doc['t'], doc['grado'] + 1
        if len(doc['c']) != 3 * n1 * (len(t) - 1):
            p.append('numero di coefficienti sbagliato')
        if any(abs((b - a) - doc['passo_giorni']) > 1e-9 for a, b in zip(t, t[1:])):
            p.append('tratti non uguali o non in ordine')
        B = confini(); k = ANNI.index(doc['anni'][0]) if doc['anni'][0] in ANNI else -1
        if k < 0 or abs(t[0] - doc['inizio']) > 1e-9 or abs(t[-1] - doc['fine']) > 1e-9 or t[0] > B[k] - MARGINE + 1e-9 or t[-1] < B[k + 1] + MARGINE - 1e-9:
            p.append('periodo non coperto')
        if doc['tempo'] != 'TDB':
            p.append('scala di tempo diversa da TDB')
        if p:
            return p
        tr = tratti_di(doc)
        for s in tr[::max(1, len(tr) // 40)]:
            r, _ = stato(s, 0.5 * (s[0] + s[1]))
            d = math.hypot(*r) / AU
            if not 0.2 < d < 40:
                p.append('distanza dal Sole impossibile (%.3f UA)' % d); break
        salto = max((math.dist(stato(a, a[1])[0], stato(b, b[0])[0]) for a, b in zip(tr, tr[1:])), default=0.0)
        if salto > 2 * TOLL_KM:
            p.append('salto di %.4f km fra due tratti' % salto)
        er = ev = 0.0
        for q in doc['rif']:
            r, v = stato_doc(tr, q[0])
            er = max(er, math.dist(r, q[1:4])); ev = max(ev, math.dist(v, q[4:7]))
        if len(doc['rif']) < 10 or er > TOLL_KM or ev > 1e-6:
            p.append('gli stati di DE440 scritti nel file non tornano (%.4f km, %.3f mm/s)' % (er, ev * 1e6))
        if doc['verifica'].get('errore_km', 1e9) > TOLL_KM:
            p.append('verifica non superata')
    except Exception as e:
        p.append('file illeggibile: %s' % e)
    return p


def leggi_file(f):
    try:
        return json.loads(pathlib.Path(f).read_text(encoding='utf-8'))
    except Exception:
        return None


def scrivi(cartella, doc):
    cartella.mkdir(parents=True, exist_ok=True)
    (cartella / (doc['id'] + '.json')).write_text(json.dumps(doc, separators=(',', ':'), ensure_ascii=False) + '\n', encoding='utf-8')


def scrivi_indice(cartella, adesso):
    pl = {}
    for chiave, (naif, _, L, N, nome, punto) in PIANETI.items():
        fl, ep, ev, kb = [], 0.0, 0.0, 0.0
        for anno in ANNI:
            f = cartella / (id_file(chiave, anno) + '.json'); d = leggi_file(f)
            if d is None:
                continue
            fl.append(d['id']); ep = max(ep, d['verifica']['errore_km']); ev = max(ev, d['verifica']['errore_vel_mm_s'])
            kb += f.stat().st_size / 1024
        pl[chiave] = {'naif': naif, 'nome': nome, 'punto': punto, 'passo_giorni': L, 'grado': N, 'file': fl,
                      'errore_km': ep, 'errore_vel_mm_s': ev, 'kb': round(kb, 1)}
    doc = {'versione': 1, 'fonte': 'JPL DE440', 'file_jpl': FILE_DE, 'sha256_jpl': SHA256_DE,
           'terna': 'eclittica ed equinozio J2000 (obliquità 84381,448″), centro del Sole', 'tempo': 'TDB',
           'anni': ANNI, 'anno_fine': ANNO_FINE, 'confini_jd': confini(), 'margine_giorni': MARGINE, 'toll_km': TOLL_KM,
           'pianeti': pl, 'generato': iso_utc(adesso)}
    (cartella / 'indice.json').write_text(json.dumps(doc, separators=(',', ':'), ensure_ascii=False) + '\n', encoding='utf-8')
    return doc


# ---------------------------------------------------------------- confronti in rete con JPL Horizons

def horizons(par):
    url = API + '?' + urllib.parse.urlencode(dict(par, format='json'), quote_via=urllib.parse.quote)
    ultimo = None
    for n in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': AGENTE}), timeout=240) as r:
                t = json.load(r)['result']
            if '$$SOE' not in t:
                raise RuntimeError(t[:300])
            return t
        except Exception as e:
            ultimo = e; time.sleep(5 * (n + 1))
    raise RuntimeError('Horizons non raggiungibile: %s' % ultimo)


def righe_tabella(t):
    return [[x.strip() for x in l.split(',')] for l in t.split('$$SOE')[1].split('$$EOE')[0].strip().splitlines()]


def confronta_horizons(cartella, n):
    """Ogni pianeta in n istanti a caso fra il 1800 e il 2200 (TDB): file della pagina contro i vettori di Horizons (DE441)."""
    rnd = random.Random(); B = confini(); peggio = 0.0
    for chiave, (naif, *_rest) in PIANETI.items():
        docs = {}
        jd = sorted(round(B[0] + rnd.random() * (B[-1] - B[0]), 6) for _ in range(n))
        ep = ev = 0.0
        for i in range(0, len(jd), 40):
            pezzo = jd[i:i + 40]
            t = horizons({'COMMAND': "'%d'" % naif, 'OBJ_DATA': 'NO', 'MAKE_EPHEM': 'YES', 'EPHEM_TYPE': 'VECTORS', 'CENTER': "'500@10'",
                          'REF_PLANE': 'ECLIPTIC', 'REF_SYSTEM': 'ICRF', 'VEC_CORR': 'NONE', 'OUT_UNITS': 'KM-S', 'VEC_TABLE': '2',
                          'CSV_FORMAT': 'YES', 'TIME_TYPE': 'TDB', 'TLIST_TYPE': 'JD', 'TLIST': ' '.join("'%.6f'" % x for x in pezzo)})
            for f in righe_tabella(t):
                j = float(f[0]); k = max(i for i in range(len(ANNI)) if B[i] <= j)
                if k not in docs:
                    docs[k] = tratti_di(leggi_file(cartella / (id_file(chiave, ANNI[k]) + '.json')))
                r, v = stato_doc(docs[k], j)
                ep = max(ep, math.dist(r, [float(x) for x in f[2:5]])); ev = max(ev, math.dist(v, [float(x) for x in f[5:8]]))
        peggio = max(peggio, ep)
        print('%-8s %d istanti: scarto massimo da Horizons %.4f km in posizione, %.4f mm/s in velocità' % (chiave, n, ep, ev * 1e6))
    return 0 if peggio <= TOLL_KM + 0.001 else 1


def delta_t():
    """ΔT = TDB − UT1 di Horizons dal 1800 al 19 gennaio 1962 (modello di Stephenson, Morrison e Hohenkerk 2016 con l'aggiunta
    del 2020): è una spline cubica a pezzi. Trova i pezzi dai campioni ogni 5 giorni e stampa la tabella per la pagina:
    [giorno giuliano del nodo, c0, c1, c2, c3] con ΔT = c0 + c1 u + c2 u² + c3 u³, u = (jd − nodo) / 365,25."""
    camp = []
    for a, b in [('1799-12-01', '1880-12-31'), ('1881-01-01', '1962-01-19 11:50')]:
        t = horizons({'COMMAND': "'10'", 'OBJ_DATA': 'NO', 'MAKE_EPHEM': 'YES', 'EPHEM_TYPE': 'OBSERVER', 'CENTER': "'500@399'",
                      'START_TIME': "'%s'" % a, 'STOP_TIME': "'%s'" % b, 'STEP_SIZE': "'5 d'", 'QUANTITIES': "'30'", 'CSV_FORMAT': 'YES',
                      'TIME_TYPE': 'UT', 'CAL_FORMAT': 'JD'})
        camp += [(float(f[0]), float(f[3])) for f in righe_tabella(t)]
    # anche il 1° gennaio di ogni anno: i nodi della spline cadono lì
    t = horizons({'COMMAND': "'10'", 'OBJ_DATA': 'NO', 'MAKE_EPHEM': 'YES', 'EPHEM_TYPE': 'OBSERVER', 'CENTER': "'500@399'",
                  'START_TIME': "'1800-01-01'", 'STOP_TIME': "'1962-01-01'", 'STEP_SIZE': "'1 y'", 'QUANTITIES': "'30'", 'CSV_FORMAT': 'YES',
                  'TIME_TYPE': 'UT', 'CAL_FORMAT': 'JD'})
    camp += [(float(f[0]), float(f[3])) for f in righe_tabella(t)]
    camp = sorted(set(camp))
    import numpy as np
    jd = np.array([c[0] for c in camp]); dt = np.array([c[1] for c in camp])
    fine = 2437684.0                                             # 1962-01-19 12:00 UT: da qui Horizons conta in UTC

    def cubica(a, b):
        s = (jd >= a) & (jd < b)
        u = (jd[s] - a) / 365.25; c = np.polyfit(u, dt[s], 3)
        return float(np.max(np.abs(np.polyval(c, u) - dt[s]))), c[::-1]
    nodi = [jd_anno(1800)]
    anni = [jd_anno(y) for y in range(1801, 1963)] + [fine]
    i = 0
    while i < len(anni):                                         # pezzo più lungo possibile che resti una cubica
        j = i
        while j + 1 < len(anni) and cubica(nodi[-1], anni[j + 1])[0] < 3e-6:
            j += 1
        if j + 1 >= len(anni):
            break
        nodi.append(anni[j]); i = j + 1
    tab, peggio = [], 0.0
    for a, b in zip(nodi, nodi[1:] + [fine]):
        _, c = cubica(a, b)
        c = [float('%.10g' % x) for x in c]                       # come si scrivono nella pagina
        s = (jd >= a) & (jd < b); u = (jd[s] - a) / 365.25
        peggio = max(peggio, float(np.max(np.abs(c[0] + u * (c[1] + u * (c[2] + u * c[3])) - dt[s]))))
        tab.append([a] + c)
    print('// %d pezzi, scarto massimo dai campioni di Horizons %.1e s' % (len(tab), peggio))
    print('const DT_SMH = [' + ', '.join('[' + ', '.join(('%.1f' % v) if k == 0 else ('%.10g' % v) for k, v in enumerate(r)) + ']' for r in tab) + '];')
    return 0 if peggio < 3e-6 else 1


# ---------------------------------------------------------------- prove senza rete

def prova(cartella):
    """Calcolo dei polinomi su un'orbita sintetica e controllo dei file pubblicati (Python puro)."""
    mu, a, e = 132712440041.279, 1.0 * AU, 0.0167
    n = math.sqrt(mu / a ** 3)

    # tempo in giorni da J2000: con numeri piccoli i nodi e le differenze finite non perdono precisione
    def kep(u):
        M = n * u * 86400; E = M
        for _ in range(40):
            E -= (E - e * math.sin(E) - M) / (1 - e * math.cos(E))
        return [a * (math.cos(E) - e), a * math.sqrt(1 - e * e) * math.sin(E), 4671.0 * math.sin(2 * math.pi * u / 27.32)]

    def kepv(u):
        M = n * u * 86400; E = M
        for _ in range(40):
            E -= (E - e * math.sin(E) - M) / (1 - e * math.cos(E))
        Ed = n / (1 - e * math.cos(E)); w = 2 * math.pi / 27.32
        return [-a * math.sin(E) * Ed, a * math.sqrt(1 - e * e) * math.cos(E) * Ed, 4671.0 * w * math.cos(w * u) / 86400]
    tr = [(s, s + 32.0, coefficienti_nodi(kep, s, s + 32.0, 24)) for s in [-8.5 + 32 * k for k in range(12)]]
    jj = [-5.0 + 0.37 + 3.1 * k for k in range(110)]
    err = max(math.dist(stato_doc(tr, j)[0], kep(j)) for j in jj)
    errv = max(math.dist(stato_doc(tr, j)[1], kepv(j)) for j in jj)
    ok = err < 1e-5 and errv < 1e-9
    print('%s orbita sintetica con un\'oscillazione come quella della Luna: scarto %.2e km, %.2e mm/s' % ('ok  ' if ok else 'NO  ', err, errv * 1e6))
    B = confini()
    ok2 = len(B) == len(ANNI) + 1 and B[0] == 2378496.5 and B[-1] == 2524958.5 and data_testo(2451545.0) == '2000-01-01 12:00:00'
    print('%s confini dei file (1800 … 2201) e date' % ('ok  ' if ok2 else 'NO  '))
    tutto = ok and ok2
    ind = leggi_file(cartella / 'indice.json')
    if ind is None:
        print('NO  manca %s' % (cartella / 'indice.json')); return 1
    if ind.get('anni') != ANNI or ind.get('anno_fine') != ANNO_FINE or ind.get('toll_km') != TOLL_KM:
        print('NO  indice.json non corrisponde allo strumento'); tutto = False
    for chiave in PIANETI:
        for anno in ANNI:
            f = cartella / (id_file(chiave, anno) + '.json')
            d = leggi_file(f)
            pr = controlla_documento(d, chiave, anno) if d is not None else ['manca il file']
            if d is not None and not pr and id_file(chiave, anno) not in ind['pianeti'][chiave]['file']:
                pr = ['non è nell\'indice']
            print('%s %s%s' % ('ok  ' if not pr else 'NO  ', f.name, (': ' + '; '.join(pr)) if pr else ' (scarto %.4f km, %.3f mm/s)' % (d['verifica']['errore_km'], d['verifica']['errore_vel_mm_s'])))
            tutto = tutto and not pr
        # continuità fra un pezzo e il successivo: nei giorni in comune i due file danno lo stesso stato
        for k in range(len(ANNI) - 1):
            d1, d2 = leggi_file(cartella / (id_file(chiave, ANNI[k]) + '.json')), leggi_file(cartella / (id_file(chiave, ANNI[k + 1]) + '.json'))
            if d1 is None or d2 is None:
                continue
            t1, t2 = tratti_di(d1), tratti_di(d2)
            s = max(math.dist(stato_doc(t1, j)[0], stato_doc(t2, j)[0]) for j in [B[k + 1] - 1.5 + 0.25 * i for i in range(13)])
            if s > 2 * TOLL_KM:
                print('NO  %s: i file del %d e del %d differiscono di %.4f km al confine' % (chiave, ANNI[k], ANNI[k + 1], s)); tutto = False
    return 0 if tutto else 1


def verifica(eff, cartella):
    """Ricontrolla ogni file contro DE440 in istanti nuovi, scelti a caso a ogni giro."""
    np = eff.np; rnd = np.random.default_rng(); peggio = 0.0; B = confini()
    for chiave in PIANETI:
        ep = ev = 0.0
        for k, anno in enumerate(ANNI):
            d = leggi_file(cartella / (id_file(chiave, anno) + '.json'))
            if d is None or controlla_documento(d, chiave, anno):
                print('NO  %s_%d mancante o non valido' % (chiave, anno)); return 1
            tr = tratti_di(d)
            jd = np.sort(B[k] - MARGINE + rnd.random(400) * (B[k + 1] - B[k] + 2 * MARGINE))
            P, V = eff.stati(chiave, jd)
            for i, j in enumerate(jd):
                r, v = stato_doc(tr, float(j))
                ep = max(ep, math.dist(r, P[:, i])); ev = max(ev, math.dist(v, V[:, i]))
        peggio = max(peggio, ep)
        print('%s %-8s 3200 istanti nuovi: scarto massimo da DE440 %.4f km, %.4f mm/s' % ('ok  ' if ep <= TOLL_KM else 'NO  ', chiave, ep, ev * 1e6))
    return 0 if peggio <= TOLL_KM else 1


# ---------------------------------------------------------------- avvio

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--cartella', default=str(CARTELLA), help='cartella dei file (predefinita: data/pianeti/ del sito)')
    ap.add_argument('--bsp', default='', help='file DE440 di JPL (de440.bsp); senza, lo scarica in una cartella temporanea')
    ap.add_argument('--solo', default='', help='pianeti da rifare, separati da virgola (predefinito: tutti)')
    ap.add_argument('--verifica', action='store_true', help='ricontrolla i file contro DE440 in istanti nuovi')
    ap.add_argument('--horizons', type=int, default=0, metavar='N', help='confronta i file con JPL Horizons in N istanti per pianeta')
    ap.add_argument('--delta-t', action='store_true', help='ricava da Horizons il ΔT prima del 1962 e stampa la tabella della pagina')
    ap.add_argument('--prova', action='store_true', help='prove senza rete né librerie e controllo dei file pubblicati')
    arg = ap.parse_args(argv)
    cartella = pathlib.Path(arg.cartella)
    if arg.prova:
        return prova(cartella)
    if arg.delta_t:
        return delta_t()
    if arg.horizons:
        return confronta_horizons(cartella, arg.horizons)
    eff = Effemeridi(apri_de(arg.bsp))
    if arg.verifica:
        return verifica(eff, cartella)
    adesso = datetime.datetime.now(datetime.timezone.utc)
    solo = [x.strip() for x in arg.solo.split(',') if x.strip()] or list(PIANETI)
    for chiave in solo:
        if chiave not in PIANETI:
            print('pianeta sconosciuto: %s' % chiave); return 1
        for anno in ANNI:
            t0 = time.monotonic()
            doc = costruisci(eff, chiave, anno, adesso)
            p = controlla_documento(doc, chiave, anno)
            if p:
                print('NO  %s: %s' % (doc['id'], '; '.join(p))); return 1
            scrivi(cartella, doc)
            print('%-14s %4d tratti di %3d giorni, grado %d: scarto massimo %.4f km, %.3f mm/s (%.1f s)' % (
                doc['id'], len(doc['t']) - 1, doc['passo_giorni'], doc['grado'], doc['verifica']['errore_km'], doc['verifica']['errore_vel_mm_s'], time.monotonic() - t0))
    scrivi_indice(cartella, adesso)
    return 0


if __name__ == '__main__':
    sys.exit(main())
