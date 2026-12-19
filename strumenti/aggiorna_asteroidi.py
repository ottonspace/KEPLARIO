#!/usr/bin/env python3
"""Aggiorna data/asteroidi/: effemeridi precise degli asteroidi dell'elenco strumenti/asteroidi.json, da JPL Horizons.

Servono al Laboratorio (Orbite e manovre, «Missione con più sorvoli»): un asteroide può essere partenza, sorvolo o arrivo.
Il browser non può chiedere le posizioni a Horizons (il servizio non permette richieste da altri siti), quindi le prepara
questo strumento e le pubblica con il sito.

Per ogni asteroide chiede a Horizons posizione e velocità rispetto al centro del Sole, nell'eclittica e equinozio J2000
(la terna delle effemeridi dei pianeti della pagina), tempi TDB, dal 1° gennaio 1950 al 1° gennaio 2100. Horizons le calcola
integrando l'orbita della soluzione JPL con i pianeti DE441, i 16 asteroidi più grandi e la relatività generale.
Le posizioni diventano polinomi di Chebyshev a tratti (grado 14 per coordinata), come le effemeridi JPL DE:
 1. campioni ogni giorno; ogni tratto (di base 128 giorni) si adatta ai minimi quadrati;
 2. un tratto che sbaglia più di TOLL_KM sui campioni o su una griglia di controllo sfalsata si divide in due, fino a 22,5 minuti;
    ai tratti rimasti con pochi campioni (passaggi vicini al Sole o ai pianeti, come Apophis nel 2029) se ne chiedono di più
    fitti, tutti insieme: Horizons accetta elenchi di istanti (TLIST) fino a 10 000 per richiesta;
 3. verifica finale su una terza griglia mai usata per adattare né per dividere, più fitta dove i tratti sono corti:
    l'errore massimo va nel file.
Le coordinate eliocentriche contengono il moto del Sole attorno al baricentro (Mercurio lo sposta di circa 10 km in 88 giorni):
per questo il grado è alto anche per un asteroide lontano.

Uso:   python3 strumenti/aggiorna_asteroidi.py                       (dalla cartella del sito)
       python3 strumenti/aggiorna_asteroidi.py --solo 143506,433 --forza
       python3 strumenti/aggiorna_asteroidi.py --aggiungi "143506, 2024 YR4"   (aggiunge all'elenco, poi aggiorna)
       python3 strumenti/aggiorna_asteroidi.py --prova                  (prove senza rete: adattamento e file esistenti)
Con --in-linea INDIRIZZO si riprendono i file del sito già pubblicato se più recenti di quelli nella cartella.
Un file si rifà solo se manca, se JPL ha una soluzione dell'orbita nuova (controllata al più una volta ogni 7 giorni) o con --forza.
Con --cache CARTELLA le risposte di Horizons si salvano lì e si riusano. Serve solo Python 3, senza librerie aggiuntive.
Esce con 0 se almeno un file è valido, con 1 se non ne risulta nessuno.
"""
import argparse, datetime, hashlib, json, math, pathlib, re, sys, time, urllib.parse, urllib.request, bisect

RADICE = pathlib.Path(__file__).resolve().parent.parent
ELENCO = RADICE / 'strumenti' / 'asteroidi.json'
CARTELLA = RADICE / 'data' / 'asteroidi'
API = 'https://ssd.jpl.nasa.gov/api/horizons.api'
API_FILE = 'https://ssd.jpl.nasa.gov/api/horizons_file.api'     # stessa API con un file di comandi (per gli elenchi di istanti)
AGENTE = 'keplario/1.0 (effemeridi degli asteroidi per il laboratorio)'

INIZIO = 2433282.5              # 1950-01-01 00:00 TDB
FINE = 2488069.5                # 2100-01-01 00:00 TDB
GRADO = 14                      # grado dei polinomi di Chebyshev (15 coefficienti per coordinata)
TOLL_KM = 0.1                   # scarto massimo ammesso rispetto a Horizons, km
SEG_BASE = 128.0                # lunghezza di base di un tratto, giorni (poi si divide dove serve)
SEG_MIN = 1.0 / 64              # tratto più corto: 22,5 minuti
PASSO_CONTROLLO = 3.7           # griglia di controllo (decide le divisioni), giorni, sfalsata di 0,3 giorni
PASSO_VERIFICA = 9.1            # griglia di verifica (solo per il resoconto), giorni, sfalsata di 0,61 giorni
RIGHE_RICHIESTA = 20000         # righe al massimo in una risposta di Horizons
TEMPI_RICHIESTA = 10000         # istanti al massimo in un elenco (TLIST): è il limite di Horizons
GRIGLIA_FITTA = 16 * (GRADO + 1)    # intervalli della griglia chiesta per un tratto con pochi campioni (un istante su due al controllo)
ETA_CONTROLLO_GIORNI = 7        # la soluzione JPL di un file più giovane non si ricontrolla
UNITA = 1e-3                    # i coefficienti si scrivono come interi in metri

MESI = {'JAN': 1, 'FEB': 2, 'MAR': 3, 'APR': 4, 'MAY': 5, 'JUN': 6, 'JUL': 7, 'AUG': 8, 'SEP': 9, 'OCT': 10, 'NOV': 11, 'DEC': 12}


# ---------------------------------------------------------------- tempo

def data_di(jd):
    """(anno, mese, giorno, ora, minuto) del calendario gregoriano (giuliano prima del 1582) per un giorno giuliano."""
    z = int(jd + 0.5); f = jd + 0.5 - z
    if z < 2299161:
        a = z
    else:
        al = int((z - 1867216.25) / 36524.25); a = z + 1 + al - int(al / 4)
    b = a + 1524; c = int((b - 122.1) / 365.25); d = int(365.25 * c); e = int((b - d) / 30.6001)
    giorno = b - d - int(30.6001 * e) + f
    mese = e - 1 if e < 14 else e - 13
    anno = c - 4716 if mese > 2 else c - 4715
    g = int(giorno); minuti = int(round((giorno - g) * 1440))
    if minuti >= 1440:                                  # arrotondamento a mezzanotte: si rifà dal giorno dopo
        return data_di(math.floor(jd - 0.5) + 1.5)
    return anno, mese, g, minuti // 60, minuti % 60


def testo_data(jd):
    return '%04d-%02d-%02d %02d:%02d' % data_di(jd)


def iso_utc(t):
    return t.strftime('%Y-%m-%dT%H:%M:%SZ')


# ---------------------------------------------------------------- elenco

def id_di(voce):
    """Numero (es. «143506») o designazione con il trattino basso al posto dello spazio (es. «2024_YR4»)."""
    v = voce.strip()
    if re.fullmatch(r'\d{1,7}', v):
        return str(int(v))
    m = re.fullmatch(r'(\d{4})\s*([A-Z]{2}\d{0,4})', v.upper())
    if m:
        return m.group(1) + '_' + m.group(2)
    raise ValueError('«%s» non è un numero di asteroide né una designazione come «2024 YR4»' % voce)


def comando_di(aid):
    """Comando Horizons: numero seguito da «;» (solo corpi minori), oppure DES= per la designazione."""
    return aid + ';' if aid.isdigit() else 'DES=%s;' % aid.replace('_', ' ')


def leggi_elenco(f=ELENCO):
    d = json.loads(pathlib.Path(f).read_text(encoding='utf-8'))
    voci = []
    for v in d['asteroidi']:
        v = {'id': v} if isinstance(v, str) else dict(v)
        v['id'] = id_di(v['id'])
        voci.append(v)
    return d, voci


# ---------------------------------------------------------------- Horizons

class Orizzonte:
    """Richieste a Horizons, una alla volta, con pausa, ripetizioni e risposte salvate in cache (se data una cartella)."""
    def __init__(self, cache=None, pausa=1.0):
        self.cache = pathlib.Path(cache) if cache else None
        self.pausa, self.ultima, self.richieste = pausa, 0.0, 0
        self.scadenza = None

    def testo(self, par):
        url = API + '?' + urllib.parse.urlencode(par, quote_via=urllib.parse.quote)
        return self.chiedi(url, urllib.request.Request(url, headers={'User-Agent': AGENTE}))

    def testo_file(self, comandi):
        """Richiesta con un file di comandi: serve per gli elenchi lunghi di istanti, che in un indirizzo non stanno."""
        inp = '!$$SOF\n' + '\n'.join(comandi) + '\n!$$EOF\n'
        b = '----keplario' + hashlib.sha1(inp.encode()).hexdigest()[:16]
        corpo = ('--%s\r\nContent-Disposition: form-data; name="format"\r\n\r\ntext\r\n'
                 '--%s\r\nContent-Disposition: form-data; name="input"; filename="richiesta.txt"\r\nContent-Type: text/plain\r\n\r\n'
                 '%s\r\n--%s--\r\n') % (b, b, inp, b)
        req = urllib.request.Request(API_FILE, data=corpo.encode('utf-8'),
                                     headers={'User-Agent': AGENTE, 'Content-Type': 'multipart/form-data; boundary=' + b})
        return self.chiedi(API_FILE + '\n' + inp, req)

    def chiedi(self, chiave, req):
        f = self.cache / (hashlib.sha1(chiave.encode()).hexdigest()[:20] + '.txt') if self.cache else None
        if f is not None and f.exists():
            return f.read_text(encoding='utf-8')
        if self.scadenza is not None and time.monotonic() > self.scadenza:
            raise RuntimeError('tempo a disposizione finito, si riprende al prossimo giro')
        ultimo = None
        for n in range(4):
            attesa = self.pausa - (time.time() - self.ultima)
            if attesa > 0:
                time.sleep(attesa)
            try:
                with urllib.request.urlopen(req, timeout=240) as r:
                    t = r.read().decode('utf-8', 'replace')
                self.ultima = time.time(); self.richieste += 1
                if f is not None and ('$$SOE' in t or 'Rec #' in t):
                    self.cache.mkdir(parents=True, exist_ok=True); f.write_text(t, encoding='utf-8')
                return t
            except Exception as e:
                ultimo = e; self.ultima = time.time(); time.sleep(5 * (n + 1))
        raise RuntimeError('Horizons non raggiungibile: %s' % ultimo)

    def scheda(self, aid):
        """Dati dell'oggetto (nome, soluzione dell'orbita, massa, raggio, elementi) senza effemeridi."""
        t = self.testo({'format': 'text', 'COMMAND': "'%s'" % comando_di(aid), 'OBJ_DATA': 'YES', 'MAKE_EPHEM': 'NO'})
        return leggi_scheda(t, aid)

    def vettori(self, aid, jd0, jd1, passo_min):
        """Righe (jd TDB, x, y, z, vx, vy, vz) in km e km/s, eliocentriche, eclittica J2000, fra due istanti a passo uniforme."""
        passo_min = max(1, int(round(passo_min)))
        jd0 = round(jd0 * 1440) / 1440                  # Horizons riceve gli istanti al minuto
        n_tot = int(math.floor((jd1 - jd0) * 1440 / passo_min + 1e-9)) + 1
        righe, i = [], 0
        while i < n_tot:
            k = min(RIGHE_RICHIESTA, n_tot - i)
            a = jd0 + i * passo_min / 1440; b = jd0 + (i + k - 1) * passo_min / 1440
            if k == 1:
                b = a + 1 / 1440
            par = {'format': 'text', 'COMMAND': "'%s'" % comando_di(aid), 'OBJ_DATA': 'NO', 'MAKE_EPHEM': 'YES', 'EPHEM_TYPE': 'VECTORS',
                   'CENTER': "'500@10'", 'REF_PLANE': 'ECLIPTIC', 'REF_SYSTEM': 'ICRF', 'OUT_UNITS': 'KM-S', 'VEC_TABLE': '2',
                   'VEC_CORR': 'NONE', 'VEC_LABELS': 'NO', 'CSV_FORMAT': 'YES', 'TIME_DIGITS': 'FRACSEC',
                   'START_TIME': "'%s'" % testo_data(a), 'STOP_TIME': "'%s'" % testo_data(b), 'STEP_SIZE': "'%d m'" % (passo_min if k > 1 else 1)}
            for r in leggi_vettori(self.testo(par)):
                if r[0] <= jd0 + (n_tot - 1) * passo_min / 1440 + 1e-7 and (not righe or r[0] > righe[-1][0] + 1e-7):
                    righe.append(r)
            i += k
        return righe

    def tempi(self, aid, lista):
        """Righe come vettori(), agli istanti dati (JD TDB, arrotondati al microgiorno, cioè 0,0864 s: Horizons
        riscrive l'istante con 9 decimali, quindi quello della riga è esattamente quello chiesto)."""
        lista = sorted({round(x, 6) for x in lista})
        righe = []
        for i in range(0, len(lista), TEMPI_RICHIESTA):
            pezzo = lista[i:i + TEMPI_RICHIESTA]
            com = ["COMMAND='%s'" % comando_di(aid), "OBJ_DATA='NO'", "MAKE_EPHEM='YES'", "EPHEM_TYPE='VECTORS'", "CENTER='500@10'",
                   "REF_PLANE='ECLIPTIC'", "REF_SYSTEM='ICRF'", "OUT_UNITS='KM-S'", "VEC_TABLE='2'", "VEC_CORR='NONE'", "VEC_LABELS='NO'",
                   "CSV_FORMAT='YES'", "TIME_DIGITS='FRACSEC'", "TIME_TYPE='TDB'", "TLIST_TYPE='JD'", 'TLIST=']
            got = leggi_vettori(self.testo_file(com + ["'%.6f'" % x for x in pezzo]))
            if len(got) != len(pezzo) or any(abs(r[0] - x) > 2e-9 for r, x in zip(got, pezzo)):
                raise RuntimeError('Horizons ha dato %d istanti diversi dai %d chiesti' % (len(got), len(pezzo)))
            righe.extend(got)
        return righe


def numero(x):
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def leggi_scheda(t, aid):
    # scheda normale («Rec #») o di un oggetto con traiettoria speciale già calcolata da JPL, come Bennu («*SPECIAL*»)
    if 'Rec #' not in t and 'Soln.date' not in t:
        if re.search(r'Matching small-bodies|Multiple major-bodies', t):
            raise RuntimeError('«%s» corrisponde a più oggetti in Horizons: usa il numero o la designazione esatta' % aid.replace('_', ' '))
        riga = next((r.strip() for r in t.splitlines() if r.strip() and not r.startswith(('API', '*'))), '')
        raise RuntimeError('Horizons non conosce «%s»: %s' % (aid.replace('_', ' '), riga[:160]))
    m = (re.search(r'JPL/HORIZONS\s+(.*?)\s{2,}\d{4}-[A-Za-z]{3}-\d{2}', t)
         or re.search(r'^\s*Revised:\s+[A-Za-z]{3}\s+\d{1,2},\s+\d{4}\s+(.*?)\s{2,}\d+\s*$', t, re.M))
    nome_hz = m.group(1).strip() if m else aid
    num, proprio, des = None, None, None
    m1 = re.fullmatch(r'(\d+)\s+\(([^)]*)\)', nome_hz)                  # 143506 (2003 DO17)
    m2 = re.fullmatch(r'(\d+)\s+(.+?)\s+\(([^)]*)\)', nome_hz)          # 433 Eros (A898 PA)
    m3 = re.fullmatch(r'(\d+)\s+(.+)', nome_hz)                         # 433 Eros
    m4 = re.fullmatch(r'\(([^)]*)\)', nome_hz)                          # (2024 YR4)
    if m1:
        num, des = int(m1.group(1)), m1.group(2)
    elif m2:
        num, proprio, des = int(m2.group(1)), m2.group(2), m2.group(3)
    elif m3:
        num, proprio = int(m3.group(1)), m3.group(2)
    else:
        des = m4.group(1) if m4 else nome_hz
    if aid.isdigit() and num != int(aid):
        raise RuntimeError('Horizons ha risposto con un altro oggetto per «%s»: %s' % (aid, nome_hz))
    sol = re.search(r'Soln\.date:\s*(\d{4})-([A-Za-z]{3})-(\d{2})_(\d{2}):(\d{2}):(\d{2})', t)
    data_sol = '%s-%02d-%sT%s:%s:%sZ' % (sol.group(1), MESI[sol.group(2).upper()], sol.group(3), sol.group(4), sol.group(5), sol.group(6)) if sol else ''
    rif = re.search(r'soln ref\.=\s*([^,\s]+)', t)
    oss = re.search(r'# obs:\s*(\d+)\s*\((\d{4})-(\d{4})\)', t)
    val = lambda k: numero(re.search(r'\b' + re.escape(k) + r'=\s*(\S+)', t).group(1)) if re.search(r'\b' + re.escape(k) + r'=\s*(\S+)', t) else None
    el = {k: val(h) for k, h in (('epoca', 'EPOCH'), ('e', 'EC'), ('q', 'QR'), ('i', 'IN'), ('nodo', 'OM'), ('peri', 'W'), ('a', 'A'), ('M', 'MA'), ('periodo', 'PER'))}
    gm = val('GM')
    return {'id': aid, 'nome_horizons': nome_hz, 'numero': num, 'proprio': proprio, 'designazione': des,
            'soluzione': rif.group(1) if rif else '', 'data_soluzione': data_sol,
            'osservazioni': {'n': int(oss.group(1)), 'da': int(oss.group(2)), 'a': int(oss.group(3))} if oss else None,
            'gm': gm if gm and gm > 0 else None, 'raggio': val('RAD'), 'H': val('H'), 'albedo': val('ALBEDO'), 'elementi': el}


def leggi_vettori(t):
    if '$$SOE' not in t:
        riga = next((r.strip() for r in t.splitlines() if r.strip() and not r.startswith(('API', '*'))), '')
        raise RuntimeError('risposta senza tabella: ' + riga[:200])
    righe = []
    for r in t.split('$$SOE', 1)[1].split('$$EOE', 1)[0].splitlines():
        p = [x.strip() for x in r.split(',')]
        if len(p) >= 8 and p[0]:
            righe.append([float(p[0])] + [float(x) for x in p[2:8]])
    return righe


# ---------------------------------------------------------------- Chebyshev

def cheb_base(tau, n):
    T = [1.0, tau]
    for k in range(2, n + 1):
        T.append(2 * tau * T[-1] - T[-2])
    return T[:n + 1]


def cheb_valuta(c, tau):
    """Valore e derivata (rispetto a tau) della serie di Chebyshev c (Clenshaw)."""
    n = len(c) - 1
    T0, T1, D0, D1 = 1.0, tau, 0.0, 1.0
    v = c[0] + (c[1] * tau if n >= 1 else 0.0); d = c[1] if n >= 1 else 0.0
    for k in range(2, n + 1):
        T2 = 2 * tau * T1 - T0; D2 = 2 * T1 + 2 * tau * D1 - D0
        v += c[k] * T2; d += c[k] * D2
        T0, T1, D0, D1 = T1, T2, D1, D2
    return v, d


def minimi_quadrati(A, Y):
    """Soluzione ai minimi quadrati di A x = Y (più colonne in Y) con le riflessioni di Householder."""
    m, n = len(A), len(A[0])
    R = [row[:] for row in A]; Q = [row[:] for row in Y]; nb = len(Y[0])
    for j in range(n):
        s = math.sqrt(sum(R[i][j] ** 2 for i in range(j, m)))
        if s == 0:
            raise RuntimeError('matrice singolare')
        a = -s if R[j][j] > 0 else s
        v = [0.0] * m
        v[j] = R[j][j] - a
        for i in range(j + 1, m):
            v[i] = R[i][j]
        vv = sum(x * x for x in v[j:])
        if vv == 0:
            continue
        for k in range(j, n):
            f = 2 * sum(v[i] * R[i][k] for i in range(j, m)) / vv
            for i in range(j, m):
                R[i][k] -= f * v[i]
        for k in range(nb):
            f = 2 * sum(v[i] * Q[i][k] for i in range(j, m)) / vv
            for i in range(j, m):
                Q[i][k] -= f * v[i]
    X = [[0.0] * nb for _ in range(n)]
    for k in range(nb):
        for j in range(n - 1, -1, -1):
            X[j][k] = (Q[j][k] - sum(R[j][i] * X[i][k] for i in range(j + 1, n))) / R[j][j]
    return X


def adatta(campioni, s0, s1, grado=GRADO):
    """Coefficienti (in km) di x, y, z sul tratto [s0, s1] dai campioni (jd, x, y, z, ...)."""
    w = s1 - s0
    A = [cheb_base((2 * r[0] - s0 - s1) / w, grado) for r in campioni]
    Y = [r[1:4] for r in campioni]
    X = minimi_quadrati(A, Y)
    return [[X[j][k] for j in range(grado + 1)] for k in range(3)]


def stato(seg, jd):
    """Posizione (km) e velocità (km/s) da un tratto (s0, s1, coefficienti)."""
    s0, s1, c = seg
    w = s1 - s0; tau = (2 * jd - s0 - s1) / w
    r, v = [], []
    for k in range(3):
        a, d = cheb_valuta(c[k], tau)
        r.append(a); v.append(d * 2 / (w * 86400))
    return r, v


def scarto(seg, campioni):
    """Scarto massimo in posizione (km) e in velocità (km/s) fra il tratto e i campioni."""
    ep = ev = 0.0
    for q in campioni:
        r, v = stato(seg, q[0])
        ep = max(ep, math.dist(r, q[1:4])); ev = max(ev, math.dist(v, q[4:7]))
    return ep, ev


class Campioni:
    """Campioni ordinati per tempo, con la ricerca di quelli dentro un intervallo."""
    def __init__(self, righe=()):
        self.r = sorted(righe); self.t = [x[0] for x in self.r]

    def aggiungi(self, righe):
        nuove = {round(x[0], 7): x for x in self.r}
        for x in righe:
            nuove.setdefault(round(x[0], 7), x)
        self.r = sorted(nuove.values()); self.t = [x[0] for x in self.r]

    def dentro(self, a, b, bordo=False):
        """Campioni fra a e b; con bordo=True anche il primo prima di a e il primo dopo b, se distano al più due passi
        dei campioni interni: il polinomio resta vincolato fino agli estremi del tratto (senza, vicino ai bordi sbaglierebbe
        di più), ma un campione lontano, oltre il bordo di un tratto corto, non lo deforma."""
        i, j = bisect.bisect_left(self.t, a - 1e-9), bisect.bisect_right(self.t, b + 1e-9)
        if bordo and j - i >= 2:
            h = 2.0 * (b - a) / (j - i - 1)
            if i > 0 and a - self.t[i - 1] <= h:
                i -= 1
            if j < len(self.t) and self.t[j] - b <= h:
                j += 1
        return self.r[i:j]


def costruisci_tratti(fit, ctrl, inizio, fine, scarica=None, toll=TOLL_KM, grado=GRADO, log=print):
    """Tratti di Chebyshev (s0, s1, coefficienti) che stanno entro toll sui campioni di adattamento e di controllo.
    Si procede a giri: a ogni giro si adattano tutti i tratti in attesa, e quelli che sbagliano troppo si dividono a metà.
    Ai tratti con pochi campioni si dà prima una griglia più fitta, chiesta tutta insieme con scarica(istanti) -> righe
    (un istante su due va all'adattamento, gli altri al controllo; gli estremi del tratto sono fra i campioni)."""
    # tratti di base di SEG_BASE giorni esatti (l'ultimo prende il resto): con le divisioni a metà i bordi restano frazioni
    # binarie del giorno, scritte nel file senza arrotondare (1e-6 giorni di errore sul bordo sarebbero già 0,4 km)
    n_base = max(1, int((fine - inizio) // SEG_BASE))
    bordi = [inizio + k * SEG_BASE for k in range(n_base)] + [fine]
    attesa = [(bordi[k], bordi[k + 1]) for k in range(n_base)]
    tratti, giri = [], 0
    # almeno 4(n+1) campioni per l'adattamento: con meno, i minimi quadrati su istanti equidistanti possono oscillare fra un
    # campione e l'altro (servono circa n² / 4 punti per grado n); il controllo, sfalsato, lo scoprirebbe comunque
    pochi = lambda s: len(fit.dentro(*s)) < 4 * (grado + 1) or len(ctrl.dentro(*s)) < grado + 1
    while attesa:
        poveri = [s for s in attesa if pochi(s)]
        if poveri and scarica is not None:
            ruolo = {}
            for s0, s1 in poveri:
                for k in range(GRIGLIA_FITTA + 1):
                    ruolo.setdefault(round(s0 + k * (s1 - s0) / GRIGLIA_FITTA, 6), k % 2)
            righe = scarica(sorted(ruolo))
            fit.aggiungi([r for r in righe if ruolo.get(round(r[0], 6), 0) == 0])
            ctrl.aggiungi([r for r in righe if ruolo.get(round(r[0], 6), 0) == 1])
            giri += 1
        nuovi = []
        for s0, s1 in attesa:
            if len(fit.dentro(s0, s1)) < grado + 5:
                raise RuntimeError('campioni insufficienti fra JD %.4f e %.4f' % (s0, s1))
            dentro = fit.dentro(s0, s1, bordo=True)
            seg = (s0, s1, adatta(dentro, s0, s1, grado))
            err = max(scarto(seg, dentro)[0], scarto(seg, ctrl.dentro(s0, s1))[0])
            if err <= toll:
                tratti.append(seg)
            elif (s1 - s0) / 2 < SEG_MIN * (1 - 1e-9):
                raise RuntimeError('non si scende sotto %.3f km fra JD %.4f e %.4f (scarto %.3f km)' % (toll, s0, s1, err))
            else:
                m = 0.5 * (s0 + s1)
                nuovi += [(s0, m), (m, s1)]
        attesa = nuovi
    tratti.sort(key=lambda s: s[0])
    return tratti, giri


# ---------------------------------------------------------------- file

def documento(sch, voce, tratti, verifica, rif, adesso):
    c = []
    for s0, s1, cc in tratti:
        for k in range(3):
            c.extend(int(round(x / UNITA)) for x in cc[k])
    t = [tratti[0][0]] + [s[1] for s in tratti]                  # frazioni binarie del giorno: esatte anche in decimale
    el = sch['elementi']
    return {'versione': 1, 'id': sch['id'], 'numero': sch['numero'], 'proprio': voce.get('nome') or sch['proprio'],
            'designazione': sch['designazione'], 'nome_horizons': sch['nome_horizons'],
            'fonte': 'JPL Horizons', 'soluzione': sch['soluzione'], 'data_soluzione': sch['data_soluzione'], 'osservazioni': sch['osservazioni'],
            'gm': sch['gm'], 'raggio': sch['raggio'], 'H': sch['H'], 'albedo': sch['albedo'],
            'elementi': {k: el[k] for k in ('epoca', 'a', 'e', 'i', 'nodo', 'peri', 'M', 'q', 'periodo')},
            'terna': 'eclittica ed equinozio J2000, centro del Sole', 'tempo': 'TDB',
            'inizio': t[0], 'fine': t[-1], 'grado': GRADO, 'unita_km': UNITA, 't': t, 'c': c,
            'verifica': verifica, 'rif': rif, 'generato': iso_utc(adesso)}


def tratti_di(doc):
    n1 = doc['grado'] + 1; u = doc['unita_km']; t = doc['t']; c = doc['c']; out = []
    for i in range(len(t) - 1):
        b = 3 * n1 * i
        out.append((t[i], t[i + 1], [[c[b + k * n1 + j] * u for j in range(n1)] for k in range(3)]))
    return out


def stato_doc(tratti, jd):
    t0 = [s[0] for s in tratti]
    i = max(0, min(len(tratti) - 1, bisect.bisect_right(t0, jd) - 1))
    return stato(tratti[i], jd)


def controlla_documento(doc):
    """Elenco dei problemi del file (vuoto se va bene)."""
    p = []
    try:
        for k in ('id', 't', 'c', 'grado', 'unita_km', 'inizio', 'fine', 'verifica', 'rif'):
            if k not in doc:
                p.append('manca ' + k)
        if p:
            return p
        t, n1 = doc['t'], doc['grado'] + 1
        if len(doc['c']) != 3 * n1 * (len(t) - 1):
            p.append('numero di coefficienti sbagliato')
        if any(b <= a for a, b in zip(t, t[1:])):
            p.append('tratti non in ordine')
        if abs(t[0] - doc['inizio']) > 1e-6 or abs(t[-1] - doc['fine']) > 1e-6 or t[0] > INIZIO + 1e-6 or t[-1] < FINE - 1e-6:
            p.append('intervallo incompleto')
        if p:
            return p
        tr = tratti_di(doc)
        for s in tr[::max(1, len(tr) // 50)]:
            r, _ = stato(s, 0.5 * (s[0] + s[1]))
            d = math.hypot(*r) / 149597870.7
            if not 0.05 < d < 300:
                p.append('distanza dal Sole impossibile (%.3f UA)' % d); break
        salto = 0.0
        for a, b in zip(tr, tr[1:]):
            salto = max(salto, math.dist(stato(a, a[1])[0], stato(b, b[0])[0]))
        if salto > 3 * TOLL_KM:
            p.append('salto di %.3f km fra due tratti' % salto)
        er = max((math.dist(stato_doc(tr, q[0])[0], q[1:4]) for q in doc['rif']), default=1e9)
        if not doc['rif'] or er > 1.5 * TOLL_KM:
            p.append('i campioni di riferimento di Horizons non tornano (%.3f km)' % er)
        if not doc['verifica'] or doc['verifica'].get('errore_km', 1e9) > 1.5 * TOLL_KM:
            p.append('verifica non superata')
    except Exception as e:
        p.append('file illeggibile: %s' % e)
    return p


def elabora(hz, voce, adesso, log=print):
    aid = voce['id']
    richieste = hz.richieste
    sch = hz.scheda(aid)
    log('  %s · soluzione %s del %s' % (sch['nome_horizons'], sch['soluzione'], sch['data_soluzione'][:10]))
    t0 = time.monotonic()
    fit = Campioni(hz.vettori(aid, INIZIO, FINE, 1440))
    ctrl = Campioni(hz.vettori(aid, INIZIO + 0.3, FINE - 0.3, round(PASSO_CONTROLLO * 1440)))
    ver = hz.vettori(aid, INIZIO + 0.61, FINE - 0.2, round(PASSO_VERIFICA * 1440))

    tratti, fitti = costruisci_tratti(fit, ctrl, INIZIO, FINE, lambda lista: hz.tempi(aid, lista), log=log)
    # verifica indipendente: la griglia di verifica più, in ogni tratto corto (passaggi vicini al Sole o ai pianeti),
    # 24 istanti chiesti apposta, sfalsati rispetto ai campioni usati per adattare e per controllare
    corti = [round(s[0] + (k + 0.37) * (s[1] - s[0]) / 24, 6) for s in tratti if s[1] - s[0] < 64 - 1e-9 for k in range(24)]
    if corti:
        ver.extend(hz.tempi(aid, corti))
    ver.sort()
    ep = ev = 0.0
    for q in ver:
        r, v = stato_doc(tratti, q[0])
        ep = max(ep, math.dist(r, q[1:4])); ev = max(ev, math.dist(v, q[4:7]))
    passi = sorted({round(s[1] - s[0], 3) for s in tratti})
    verifica = {'istanti': len(ver), 'errore_km': round(ep, 4), 'errore_vel_mm_s': round(ev * 1e6, 4), 'tratti': len(tratti),
                'tratto_min_giorni': round(min(s[1] - s[0] for s in tratti), 5), 'giri_fitti': fitti}
    passo_rif = max(1, len(ver) // 4)
    rif = [[x if i == 0 else round(x, 6) if i < 4 else round(x, 12) for i, x in enumerate(q)] for q in ver[passo_rif // 2::passo_rif][:4]]   # il tempo resta intero: 1e-7 giorni sono già 0,1 km
    log('  %d tratti (%s giorni), verifica su %d istanti: scarto massimo %.4f km, %.3f mm/s (%d richieste, %.0f s)' % (
        len(tratti), ', '.join('%g' % x for x in passi[:4]) + (' …' if len(passi) > 4 else ''), len(ver), ep, ev * 1e6,
        hz.richieste - richieste, time.monotonic() - t0))
    return documento(sch, voce, tratti, verifica, rif, adesso), sch


def leggi_file(f):
    try:
        return json.loads(pathlib.Path(f).read_text(encoding='utf-8'))
    except Exception:
        return None


def eta_giorni(iso, adesso):
    try:
        t = datetime.datetime.strptime(iso, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc)
        return (adesso - t).total_seconds() / 86400
    except Exception:
        return 1e9


def nome_breve(d):
    return d.get('proprio') or (str(d['numero']) if d.get('numero') else (d.get('designazione') or d['id']))


def nome_lungo(d):
    if d.get('numero') and d.get('proprio'):
        return '%d %s' % (d['numero'], d['proprio'])
    if d.get('numero'):
        return '%d (%s)' % (d['numero'], d['designazione']) if d.get('designazione') else str(d['numero'])
    return d.get('designazione') or d['id']


def scrivi_indice(cartella, adesso, controllati=None):
    vecchio = leggi_file(cartella / 'indice.json') or {}
    ctr = dict(vecchio.get('controllati', {}), **(controllati or {}))
    ast = {}
    for f in sorted(cartella.glob('*.json')):
        if f.name == 'indice.json':
            continue
        d = leggi_file(f)
        if d and not controlla_documento(d):
            el = d['elementi']
            ast[d['id']] = {'nome': nome_lungo(d), 'breve': nome_breve(d), 'numero': d.get('numero'), 'gm': d.get('gm'), 'raggio': d.get('raggio'),
                            'a': el.get('a'), 'e': el.get('e'), 'i': el.get('i'), 'soluzione': d.get('soluzione'), 'data_soluzione': d.get('data_soluzione'),
                            'inizio': d['inizio'], 'fine': d['fine'], 'errore_km': d['verifica']['errore_km'], 'kb': round(f.stat().st_size / 1024, 1),
                            'generato': d['generato']}
    ctr = {k: v for k, v in ctr.items() if k in ast}
    (cartella / 'indice.json').write_text(json.dumps({'versione': 1, 'generato': iso_utc(adesso), 'asteroidi': ast, 'controllati': ctr},
                                                     separators=(',', ':'), ensure_ascii=False) + '\n', encoding='utf-8')
    return ast


def scrivi(cartella, doc):
    cartella.mkdir(parents=True, exist_ok=True)
    (cartella / (doc['id'] + '.json')).write_text(json.dumps(doc, separators=(',', ':'), ensure_ascii=False) + '\n', encoding='utf-8')


def riprendi(base, cartella, ids):
    """Copia nella cartella i file del sito in linea più recenti di quelli locali (e validi)."""
    url = base.rstrip('/') + '/data/asteroidi/'
    try:
        with urllib.request.urlopen(urllib.request.Request(url + 'indice.json', headers={'User-Agent': AGENTE}), timeout=90) as r:
            ind = json.loads(r.read().decode('utf-8'))
    except Exception as e:
        print('Sito in linea: indice degli asteroidi non disponibile (%s)' % e)
        return
    for i in ids:
        voce = ind.get('asteroidi', {}).get(i)
        locale = leggi_file(cartella / (i + '.json'))
        if not voce or (locale and str(voce.get('generato', '')) <= str(locale.get('generato', ''))):
            continue
        try:
            with urllib.request.urlopen(urllib.request.Request(url + i + '.json', headers={'User-Agent': AGENTE}), timeout=90) as r:
                doc = json.loads(r.read().decode('utf-8'))
            if doc.get('id') != i or controlla_documento(doc):
                continue
            scrivi(cartella, doc)
            print('Ripreso dal sito in linea l\'asteroide %s del %s' % (i, doc['generato']))
        except Exception as e:
            print('Sito in linea: asteroide %s non ripreso (%s)' % (i, e))
    # i controlli della soluzione fatti dal sito in linea valgono anche qui
    if ind.get('controllati'):
        loc = leggi_file(cartella / 'indice.json') or {}
        ctr = loc.get('controllati', {})
        for k, v in ind['controllati'].items():
            if str(v) > str(ctr.get(k, '')):
                ctr[k] = v
        loc['controllati'] = ctr
        cartella.mkdir(parents=True, exist_ok=True)
        (cartella / 'indice.json').write_text(json.dumps(loc, separators=(',', ':'), ensure_ascii=False) + '\n', encoding='utf-8')


def aggiungi(testo, hz, f=ELENCO):
    """Aggiunge all'elenco gli asteroidi scritti in testo (numeri o designazioni separati da virgole), dopo averli cercati in Horizons."""
    d, voci = leggi_elenco(f)
    gia = {v['id'] for v in voci}
    nuovi = []
    for x in re.split(r'[,;\n]+', testo or ''):
        if not x.strip():
            continue
        aid = id_di(x)
        if aid in gia:
            print('%s è già nell\'elenco' % x.strip()); continue
        sch = hz.scheda(aid)                            # solleva un errore se Horizons non lo conosce o se è ambiguo
        print('Aggiunto %s (%s)' % (aid, sch['nome_horizons']))
        d['asteroidi'].append(aid); gia.add(aid); nuovi.append(aid)
    if nuovi:
        pathlib.Path(f).write_text(json.dumps(d, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    return nuovi


# ---------------------------------------------------------------- prova senza rete

def prova():
    """Adattamento su un'orbita sintetica (Kepler + un'oscillazione come quella del Sole) e controllo dei file esistenti."""
    mu, a, e = 132712440041.279, 3.0 * 149597870.7, 0.2
    n = math.sqrt(mu / a ** 3)

    def kep(jd):
        M = n * (jd - 2451545.0) * 86400
        E = M
        for _ in range(40):
            E -= (E - e * math.sin(E) - M) / (1 - e * math.cos(E))
        x, y = a * (math.cos(E) - e), a * math.sqrt(1 - e * e) * math.sin(E)
        Ed = n / (1 - e * math.cos(E))
        vx, vy = -a * math.sin(E) * Ed, a * math.sqrt(1 - e * e) * math.cos(E) * Ed
        w = 2 * math.pi / 88.0                          # come il Sole spinto da Mercurio: 10 km in 88 giorni
        s = 10.0 * math.sin(w * (jd - 2451545.0)); sd = 10.0 * w * math.cos(w * (jd - 2451545.0)) / 86400
        return [jd, x + s, y, 0.1 * y, vx + sd, vy, 0.1 * vy]
    j0, j1 = 2451545.0, 2451545.0 + 1000
    fit = Campioni([kep(j0 + k) for k in range(1001)])
    ctrl = Campioni([kep(j0 + 0.3 + 3.7 * k) for k in range(270)])
    tr, _ = costruisci_tratti(fit, ctrl, j0, j1, None, log=lambda *x: None)
    err = max(math.dist(stato_doc(tr, j)[0], kep(j)[1:4]) for j in [j0 + 0.61 + 9.1 * k for k in range(109)])
    errv = max(math.dist(stato_doc(tr, j)[1], kep(j)[4:7]) for j in [j0 + 0.61 + 9.1 * k for k in range(109)])
    ok = err < TOLL_KM and errv < 1e-6
    print('%s orbita sintetica: %d tratti, scarto massimo %.4f km, %.4f mm/s' % ('ok  ' if ok else 'NO  ', len(tr), err, errv * 1e6))
    # passaggio ravvicinato sintetico: la velocità cambia di 0,5 km/s in circa un'ora (come Apophis vicino alla Terra nel 2029);
    # i campioni fitti arrivano da scarica(), come da Horizons, e il polinomio deve stare entro TOLL_KM anche lì
    tc, w, dv = j0 + 500.3, 0.05, 0.5

    def kep2(jd):
        q = kep(jd); u = (jd - tc) / w
        q[1] += dv * w * 86400 * (abs(u) + math.log1p(math.exp(-2 * abs(u))) - math.log(2))       # dv·w·ln cosh(u)
        q[4] += dv * math.tanh(u)
        return q
    richieste = []

    def scarica(lista):
        richieste.append(len(lista))
        return [kep2(x) for x in lista]
    fit2 = Campioni([kep2(j0 + k) for k in range(1001)])
    ctrl2 = Campioni([kep2(j0 + 0.3 + 3.7 * k) for k in range(270)])
    tr2, giri = costruisci_tratti(fit2, ctrl2, j0, j1, scarica, log=lambda *x: None)
    prove = [j0 + 0.61 + 9.1 * k for k in range(109)] + [tc - 3 + 0.00037 + 6 * k / 4000 for k in range(4000)]
    err2 = max(math.dist(stato_doc(tr2, j)[0], kep2(j)[1:4]) for j in prove)
    salto = max(math.dist(stato(a, a[1])[0], stato(b, b[0])[0]) for a, b in zip(tr2, tr2[1:]))
    ok3 = err2 < TOLL_KM and salto < 3 * TOLL_KM and giri == len(richieste) and min(s[1] - s[0] for s in tr2) >= SEG_MIN
    print('%s passaggio ravvicinato sintetico: %d tratti (il più corto %.3f giorni), %d giri di campioni fitti (%d istanti), '
          'scarto massimo %.4f km' % ('ok  ' if ok3 else 'NO  ', len(tr2), min(s[1] - s[0] for s in tr2), giri, sum(richieste), err2))
    ok = ok and ok3
    jd = 2451545.25
    ok2 = testo_data(jd) == '2000-01-01 18:00' and testo_data(2433282.5) == '1950-01-01 00:00' and id_di(' 2024 yr4 ') == '2024_YR4' and comando_di('433') == '433;'
    print('%s date, numeri e designazioni' % ('ok  ' if ok2 else 'NO  '))
    tutto = ok and ok2
    for f in sorted(CARTELLA.glob('*.json')) if CARTELLA.exists() else []:
        if f.name == 'indice.json':
            continue
        p = controlla_documento(leggi_file(f) or {})
        print('%s %s%s' % ('ok  ' if not p else 'NO  ', f.name, (': ' + '; '.join(p)) if p else ''))
        tutto = tutto and not p
    return 0 if tutto else 1


# ---------------------------------------------------------------- avvio

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--cartella', default=str(CARTELLA), help='cartella dei file (predefinita: data/asteroidi/ del sito)')
    ap.add_argument('--elenco', default=str(ELENCO), help='elenco degli asteroidi (predefinito: strumenti/asteroidi.json)')
    ap.add_argument('--solo', default='', help='asteroidi da aggiornare, separati da virgola (predefinito: tutti)')
    ap.add_argument('--aggiungi', default='', help='asteroidi da aggiungere all\'elenco: numeri o designazioni separati da virgole')
    ap.add_argument('--forza', action='store_true', help='rifà i file anche se la soluzione JPL non è cambiata')
    ap.add_argument('--in-linea', default='', metavar='INDIRIZZO', help='indirizzo del sito già pubblicato, da cui riprendere i file se più recenti')
    ap.add_argument('--cache', default='', metavar='CARTELLA', help='salva qui le risposte di Horizons e le riusa se già presenti')
    ap.add_argument('--minuti', type=float, default=0, help='tempo massimo: oltre, non comincia altri asteroidi (0 = senza limite)')
    ap.add_argument('--prova', action='store_true', help='prove senza rete e controllo dei file esistenti')
    arg = ap.parse_args(argv)
    if arg.prova:
        return prova()
    inizio = time.monotonic()
    cartella = pathlib.Path(arg.cartella)
    adesso = datetime.datetime.now(datetime.timezone.utc)
    hz = Orizzonte(arg.cache or None)
    if arg.minuti:
        hz.scadenza = inizio + arg.minuti * 60
    if arg.aggiungi.strip():
        try:
            aggiungi(arg.aggiungi, hz, arg.elenco)
        except Exception as e:
            print('::error::Asteroide non aggiunto: %s' % e)
            return 1
    _, voci = leggi_elenco(arg.elenco)
    solo = {id_di(x) for x in arg.solo.split(',') if x.strip()}
    voci = [v for v in voci if not solo or v['id'] in solo]
    if arg.in_linea:
        riprendi(arg.in_linea, cartella, [v['id'] for v in voci])
    ind = leggi_file(cartella / 'indice.json') or {}
    controllati = dict(ind.get('controllati', {}))
    riuscite, fallite, uguali = 0, 0, 0
    for v in voci:
        aid = v['id']
        if arg.minuti and time.monotonic() - inizio > arg.minuti * 60:
            print('%s: rimandato al prossimo giro (superati i %.0f minuti)' % (aid, arg.minuti)); continue
        vecchio = leggi_file(cartella / (aid + '.json'))
        valido = vecchio is not None and not controlla_documento(vecchio)
        try:
            if valido and not arg.forza:
                if eta_giorni(controllati.get(aid, vecchio['generato']), adesso) < ETA_CONTROLLO_GIORNI:
                    uguali += 1; continue
                sch = hz.scheda(aid)
                controllati[aid] = iso_utc(adesso)
                if sch['soluzione'] == vecchio.get('soluzione') and sch['data_soluzione'] == vecchio.get('data_soluzione'):
                    print('%s: soluzione %s del %s, già nel file' % (aid, sch['soluzione'], sch['data_soluzione'][:10])); uguali += 1; continue
                print('%s: soluzione nuova (%s del %s): rifaccio il file' % (aid, sch['soluzione'], sch['data_soluzione'][:10]))
            else:
                print('%s' % aid)
            doc, _ = elabora(hz, v, adesso)
            p = controlla_documento(doc)
            if p:
                raise RuntimeError('; '.join(p))
            scrivi(cartella, doc); controllati[aid] = iso_utc(adesso); riuscite += 1
            scrivi_indice(cartella, adesso, controllati)
        except Exception as e:
            fallite += 1
            print('  NON aggiornato (%s): %s' % ('resta il file di prima' if valido else 'nessun file', e))
    validi = scrivi_indice(cartella, adesso, controllati) if cartella.exists() else {}
    print('%d asteroidi rifatti, %d non aggiornati, %d già aggiornati; %d file validi. Richieste a Horizons: %d.' % (riuscite, fallite, uguali, len(validi), hz.richieste))
    return 0 if validi else 1


if __name__ == '__main__':
    sys.exit(main())
