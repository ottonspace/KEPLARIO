#!/usr/bin/env python3
"""Aggiorna data/storici/: le orbite vere di ieri per i satelliti terrestri che JPL Horizons conosce (ISS, Mir, Hubble, Tiangong e altri).

Il catalogo del sito ha solo gli elementi orbitali di oggi, che valgono pochi giorni: portando la data indietro di mesi o anni il punto lungo
l'orbita non era più quello vero. Per un centinaio di satelliti Horizons tiene invece le posizioni di tutta la vita, ricavate dagli elementi
pubblicati giorno per giorno. Questo strumento le trasforma di nuovo in elementi per SGP4, il modello che la pagina usa per ogni satellite:
un gruppo di elementi per ogni tratto in cui bastano, più lungo che si può.

Per ogni satellite:
 1. copertura: primo e ultimo istante che Horizons ha (la risposta «No ephemeris ... prior to / after» lo dice);
 2. campioni: posizioni rispetto al centro della Terra (ICRF, tempi TDB) circa ogni 7 decimi di giro, portate nella terna TEME di SGP4
    (precessione IAU 1976, nutazione IAU 1980, equazione degli equinozi);
 3. tratti: dal primo campione si allunga il tratto finché gli elementi che lo descrivono meglio (minimi quadrati, elementi equinoziali)
    lasciano ogni campione entro la tolleranza: 8 km, o mezzo millesimo della distanza dal centro della Terra se è di più. Una manovra, o il
    passaggio da un gruppo di elementi pubblicato al successivo, comincia un tratto nuovo. Dove cinque campioni di fila non stanno su nessuna orbita
    (Horizons passa in modo graduale da un gruppo di elementi all'altro, e se i due non vanno d'accordo in mezzo non c'è un moto vero) il tratto
    prima e quello dopo si dividono il buco a metà, e il file lo dice nel campo «vuoti»: lì la pagina dà la posizione come indicativa;
 4. verifica: gli elementi, arrotondati come in un TLE, si confrontano con Horizons in istanti a caso che non sono serviti a trovarli. Lo scarto
    mediano, quello che 99 istanti su 100 non superano e il massimo stanno nel file, e la pagina li mostra.

Per i satelliti ancora in volo il file si allunga: si rifanno solo gli ultimi giorni e si aggiungono quelli nuovi. Un file più giovane di 7 giorni,
o quello di un satellite che non c'è più, non si rifà (salvo --forza).

Uso:   python3 strumenti/aggiorna_storici.py                       (dalla cartella del sito)
       python3 strumenti/aggiorna_storici.py --solo 25544,16609
       python3 strumenti/aggiorna_storici.py --minuti 10 --in-linea https://utente.github.io/atlante
       python3 strumenti/aggiorna_storici.py --prova                (prove senza rete)
Servono numpy, sgp4 e pyerfa (pip install numpy sgp4 pyerfa): se mancano non cambia nulla. Esce con 0 se almeno un file è valido, con 1 altrimenti.
"""
import argparse, datetime, json, math, pathlib, random, re, sys, time, urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import aggiorna_sonde as S
import aggiorna_traiettorie as T

RADICE = pathlib.Path(__file__).resolve().parent.parent
CARTELLA = RADICE / 'data' / 'storici'
TAU = 2 * math.pi
MU = 398600.4418                       # km³/s²
RAGGIO = 6378.137
JD_1950 = 2433281.5                    # epoca zero di sgp4init: 0 gennaio 1950
TOLL_KM, TOLL_REL = 8.0, 5e-4          # scarto ammesso sui campioni: km, o frazione della distanza dal centro della Terra
GIRO = 0.7236                          # passo dei campioni, in giri: frazione poco regolare, così i campioni cadono su tutta l'orbita
GIRO_LUNGO, PASSO_LUNGO = 1800, 240    # minuti: oltre 30 ore a giro (Chandra, XMM-Newton, Cluster) Luna e Sole cambiano l'orbita a ogni giro, e serve un campione ogni 4 ore
CAMPIONI_MIN = 5                       # campioni del tratto più corto: quindici numeri per sei elementi, un moto inventato non ci sta
VUOTO = 0.4                            # giorni: un buco più corto non si segnala
TRATTO_MAX = 90.0                      # giorni: oltre, gli elementi medi non aggiungono nulla
COSTO_B = 4000.0                       # km per unità di B*: tiene la resistenza a valori sensati nei tratti troppo corti per misurarla
CODA = 12.0                            # giorni in fondo a un file che si rifanno quando si allunga
ETA_MAX = 7.0                          # giorni: un file più giovane non si rifà

# Satelliti che in Horizons hanno un numero loro. Quelli con numero −1NNNNN sono i satelliti col numero di catalogo NNNNN.
NUMERI = {'-48': 20580, '-151': 25867, '-198': 27540, '-640': 23715, '-557': 37755, '-23230': 23230}
# Non sono satelliti terrestri, o il sito li ha già fra le sonde.
FUORI = {39479, 41043, 43205, 43435}
STADI = re.compile(r'\bR/?B\b|booster|stage|centaur|_RB\b', re.I)


# ---------------------------------------------------------------- terne e SGP4
def carica_librerie():
    """numpy, erfa e sgp4 servono solo qui: il resto degli strumenti ne fa a meno."""
    global np, erfa, Satrec, WGS72
    import warnings
    import numpy as np
    import erfa
    warnings.filterwarnings('ignore', category=erfa.ErfaWarning)              # date dopo l'ultimo secondo intercalare conosciuto dalla libreria: va bene
    from sgp4.api import Satrec, WGS72


def in_teme(jd_tdb, icrf):
    """Vettori ICRF (n, 3) agli istanti TDB (JD) → vettori TEME e istanti UTC in due pezzi (mezzanotte, frazione di giorno)."""
    jd = np.asarray(jd_tdb, float)
    giorno = np.floor(jd - 0.5) + 0.5
    parte = jd - giorno
    u1, u2 = erfa.taiutc(*erfa.tttai(giorno, parte))
    dpsi, deps = erfa.nut80(giorno, parte)
    eps = erfa.obl80(giorno, parte)
    M = erfa.numat(eps, dpsi, deps) @ erfa.pmat76(giorno, parte)            # J2000 → equatore ed equinozio veri della data
    ee = dpsi * np.cos(eps)                                                 # equazione degli equinozi: dall'equinozio vero a quello medio
    c, s, z = np.cos(ee), np.sin(ee), np.zeros_like(ee)
    R = np.stack([np.stack([c, s, z], -1), np.stack([-s, c, z], -1), np.stack([z, z, z + 1], -1)], -2)
    return np.einsum('nij,nj->ni', R @ M, np.asarray(icrf, float)), u1, u2


def record(x, epoca):
    """Record SGP4 da elementi equinoziali medi: n (rad/min), k = e cos(ω+Ω), h = e sin(ω+Ω), p = tan(i/2) cos Ω, q = tan(i/2) sin Ω, L = Ω+ω+M, B*."""
    n, k, h, p, q, L, b = [float(v) for v in x]
    O, W = math.atan2(q, p), math.atan2(h, k)
    s = Satrec()
    s.sgp4init(WGS72, 'i', 1, epoca - JD_1950, b, 0.0, 0.0, math.hypot(k, h), (W - O) % TAU, 2 * math.atan(math.hypot(p, q)), (L - W) % TAU, n, O % TAU)
    return s


def scarti(x, epoca, t, P):
    e, r, _ = record(x, epoca).sgp4_array(t[0], t[1])
    return (r - P) if not e.any() and np.isfinite(r).all() else None


def osculanti(r, v):
    """(elementi equinoziali osculanti, semiasse) da posizione e velocità: servono solo per cominciare. Nessun elemento se l'orbita è aperta."""
    r, v = np.asarray(r, float), np.asarray(v, float)
    rm = np.linalg.norm(r)
    a = 1 / (2 / rm - v @ v / MU)
    h = np.cross(r, v)
    ecc = np.cross(v, h) / MU - r / rm
    w = h / np.linalg.norm(h)
    p, q = -w[1] / (1 + w[2]), w[0] / (1 + w[2])
    # assi equinoziali nel piano dell'orbita
    d = 1 + p * p + q * q
    f = np.array([1 + p * p - q * q, 2 * p * q, -2 * q]) / d
    g = np.array([2 * p * q, 1 - p * p + q * q, 2 * p]) / d
    k, hh = float(ecc @ f), float(ecc @ g)
    e, W = math.hypot(k, hh), math.atan2(hh, k)
    if not (a > 0 and e < 0.97):
        return None, a
    L = math.atan2(r @ g, r @ f)
    nu = L - W
    E = 2 * math.atan2(math.sqrt(1 - e) * math.sin(nu / 2), math.sqrt(1 + e) * math.cos(nu / 2))
    return np.array([math.sqrt(MU / a ** 3) * 60, k, hh, p, q, W + E - e * math.sin(E), 0.0]), a


def porta(x, epoca, nuova):
    """Gli stessi elementi medi a un'altra epoca, con le derive secolari di SGP4."""
    s, dt = record(x, epoca), (nuova - epoca) * 1440
    n, k, h, p, q, L, b = x
    O, W, e, ti = math.atan2(q, p) + s.nodedot * dt, math.atan2(h, k) + (s.argpdot + s.nodedot) * dt, math.hypot(k, h), math.hypot(p, q)
    return np.array([n, e * math.cos(W), e * math.sin(W), ti * math.cos(O), ti * math.sin(O), L + (s.mdot + s.argpdot + s.nodedot) * dt, b])


PASSI = (1e-9, 1e-6, 1e-6, 1e-6, 1e-6, 1e-6, 1e-6)         # per le derivate


def aggiusta(x, epoca, t, P, toll, resistenza, giri=14):
    """Gauss–Newton sulle posizioni. Restituisce (elementi, rapporto massimo fra scarto e tolleranza) o None se non converge."""
    x = np.array(x, float)
    m = 7 if resistenza else 6
    b0, prima = x[6], None
    for _ in range(giri):
        d = scarti(x, epoca, t, P)
        if d is None:
            return None
        f = np.append(d.ravel(), COSTO_B * (x[6] - b0)) if resistenza else d.ravel()
        costo = float(np.sqrt((f * f).mean()))
        if prima is not None and abs(prima - costo) < 1e-4 * max(costo, 1e-3):
            break
        prima = costo
        J = np.zeros((f.size, m))
        for k in range(m):
            y = x.copy()
            y[k] += PASSI[k]
            d2 = scarti(y, epoca, t, P)
            if d2 is None:
                return None
            J[:d.size, k] = (d2 - d).ravel() / PASSI[k]
        if resistenza:
            J[-1, 6] = COSTO_B
        scala = np.linalg.norm(J, axis=0)
        scala[scala == 0] = 1
        dx = np.linalg.lstsq(J / scala, -f, rcond=1e-11)[0] / scala
        dx /= max(abs(dx[5]) / 0.3, math.hypot(dx[1], dx[2]) / 0.05, math.hypot(dx[3], dx[4]) / 0.1, 1.0)      # passi non più lunghi di così
        x[:m] += dx
        if math.hypot(x[1], x[2]) >= 0.97 or not x[0] > 0:
            return None
    d = scarti(x, epoca, t, P)
    return None if d is None else (x, float((np.sqrt((d * d).sum(1)) / toll).max()))


# ---------------------------------------------------------------- tratti
def dividi(u1, u2, P, V):
    """Lista di tratti (primo campione, numero di campioni, epoca, elementi, scarto in tolleranze); i campioni che non stanno su nessuna orbita restano fuori."""
    U = u1 + u2
    toll = np.maximum(TOLL_KM, TOLL_REL * np.linalg.norm(P, axis=1))
    N, k, lungo, fuori = len(U), 0, 8, []
    x = ep = None
    while k <= N - CAMPIONI_MIN:
        resta = N - k

        def prova(m, da, e0):
            epoca = round((U[k] + U[k + m - 1]) / 2, 4)                      # la stessa cifra che si scrive nel file
            if da is None:
                j = k + m // 2
                x0, epoca = osculanti(P[j], V[j])[0], round(U[j], 4)
                if x0 is None:
                    return None
                x0[5] += x0[0] * (epoca - U[j]) * 1440
            else:
                x0 = porta(da, e0, epoca)
            s = slice(k, k + m)
            perigeo = (MU / (x0[0] / 60) ** 2) ** (1 / 3) * (1 - math.hypot(x0[1], x0[2])) - RAGGIO
            r = aggiusta(x0, epoca, (u1[s], u2[s]), P[s], toll[s], perigeo < 2000 and m > 5)
            return None if r is None else (epoca,) + r

        def cresce(m, r):
            """Allunga il tratto finché sta nella tolleranza: a balzi, poi per bisezione."""
            alto = None
            while m < resta and U[k + m - 1] - U[k] < TRATTO_MAX:
                m2 = min(resta, max(m + 1, int(m * 1.4))) if alto is None else (m + alto) // 2
                if m2 <= m:
                    break
                r2 = prova(m2, r[1], r[0])
                if r2 is not None and r2[2] <= 1:
                    m, r = m2, r2
                else:
                    alto = m2                                                # fino all'ultimo campione: il tratto dopo comincia proprio alla manovra
            return m, r

        m, buono = min(resta, max(lungo, 6)), None
        while True:
            r = prova(m, x, ep) if x is not None else None
            if r is None or r[2] > 1:
                r0 = prova(m, None, 0) if m <= 24 else None
                if r0 is not None and (r is None or r0[2] < r[2]):
                    r = r0
            if r is not None and r[2] <= 1:
                buono = cresce(m, r)
                break
            if m <= CAMPIONI_MIN:
                break
            m = max(CAMPIONI_MIN, int(m / 1.5))
        if buono is None:                                                     # nessun tratto comincia da questo campione: si prova dal prossimo
            k += 1
            continue
        m, r = buono
        fuori.append((k, m, r[0], r[1], r[2]))
        x, ep = r[1], r[0]
        k += m
        lungo = m
    return fuori


def in_fila(tratti, U):
    """(righe del file, vuoti): ogni tratto vale dal suo primo campione; dopo un buco, dalla metà del buco."""
    el, vuoti, fine = [], [], None
    for k, m, ep, x, _ in tratti:
        inizio = U[k]
        if fine is not None and k > fine + 1:
            a, b = U[fine], U[k]
            inizio = max((a + b) / 2, b - TRATTO_MAX)                         # in un buco di anni gli elementi di dopo non risalgono oltre tre mesi
            if b - a > VUOTO:
                vuoti.append([round(a - 2400000, 2), round(b - 2400000, 2)])
        el.append(riga(inizio, ep, x))
        fine = k + m - 1
    return el, vuoti


def riga(inizio, epoca, x):
    """Un tratto come sta nel file: [inizio, epoca, n giri/giorno, e, i°, Ω°, ω°, M°, B*], con le cifre di un TLE. Gli istanti sono JD UTC − 2400000."""
    n, k, h, p, q, L, b = [float(v) for v in x]
    O, W = math.atan2(q, p), math.atan2(h, k)
    g = lambda a: round(math.degrees(a) % 360, 4) % 360
    return [math.floor((inizio - 2400000) * 1e4) / 1e4, round(epoca - 2400000, 4), round(n * 1440 / TAU, 8), round(math.hypot(k, h), 7), round(math.degrees(2 * math.atan(math.hypot(p, q))), 4),
            g(O), g(W - O), g(L - W), float('%.4e' % b)]


def record_riga(r):
    s = Satrec()
    s.sgp4init(WGS72, 'i', 1, r[1] + 2400000 - JD_1950, r[8], 0.0, 0.0, r[3], math.radians(r[6]), math.radians(r[4]), math.radians(r[7]), r[2] * TAU / 1440, math.radians(r[5]))
    return s


def misura(el, u1, u2, P):
    """Scarti (km e in tolleranze) degli elementi scritti nel file rispetto a posizioni che non sono servite a trovarli."""
    U = u1 + u2
    inizi = np.array([r[0] + 2400000 for r in el])
    km = np.full(len(U), np.nan)
    quale = np.searchsorted(inizi, U, side='right') - 1
    for i in np.unique(quale):
        s = quale == i
        e, r, _ = record_riga(el[max(i, 0)]).sgp4_array(u1[s], u2[s])
        km[s] = np.where(e == 0, np.linalg.norm(r - P[s], axis=1), np.nan)
    return km


# ---------------------------------------------------------------- un satellite
def elenco(hz):
    """[(numero NORAD, comando Horizons, nome)] dei satelliti terrestri nell'elenco dei corpi maggiori di Horizons."""
    url = S.API + "?format=text&COMMAND='MB'&OBJ_DATA='YES'&MAKE_EPHEM='NO'"
    testo = hz.scarica(url, urllib.request.Request(url.replace("'", '%27'), headers={'User-Agent': T.AGENTE}))
    return leggi_elenco(testo)


def leggi_elenco(testo):
    fuori = {}
    for r in testo.splitlines():
        m = re.match(r'\s*(-\d+)\s\s(.{34})', r)
        if not m:
            continue
        cmd, nome = m.group(1), re.sub(r'\s*\((spacecraft|spacec?r?a?f?t?)?\)?\s*$', '', m.group(2).strip(), flags=re.I).strip()
        norad = NUMERI.get(cmd) or (int(cmd[2:]) if re.fullmatch(r'-1\d{5}', cmd) else 0)
        if norad and norad not in FUORI and nome and not STADI.search(nome):
            fuori[norad] = (norad, cmd, nome)
    return sorted(fuori.values())


def campioni(hz, cmd, minuti):
    righe = hz.lista(cmd, 'earth', minuti)
    X = np.array([r[1:7] for r in righe])
    jd = [r[0] for r in righe]
    P, u1, u2 = in_teme(jd, X[:, :3])
    return u1, u2, P, in_teme(jd, X[:, 3:])[0]


def fai(hz, norad, cmd, nome, adesso_jd, vecchio=None, log=print):
    """Documento di un satellite: tutto da capo, o solo la coda se c'è già un file e il satellite vola ancora."""
    if vecchio:
        el, t_a = vecchio['el'], max(vecchio['a'] - CODA, vecchio['da'])
        tengo = [r for r in el if r[0] + 2400000 < t_a - 1e-6]
        if tengo:                                                             # si riparte dall'inizio dell'ultimo tratto che si tiene a metà
            t_a = tengo.pop()[0] + 2400000 if len(tengo) > 1 else t_a
        primo, ultimo = t_a + 69.2 / 86400, None
    else:
        tengo = []
        _, primo, ultimo = hz.copertura(cmd)
        primo += 2 / 1440
    if ultimo is None:
        ultimo = adesso_jd + 0.5
        try:
            hz.lista(cmd, 'earth', [T.minuto(ultimo)])
        except S.FineEffemeridi as e:
            ultimo = e.jd - 5 / 1440
    ultimo = min(ultimo, adesso_jd + 0.5)
    m0, m1 = T.minuto(primo) + 1, T.minuto(ultimo) - 1
    if m1 - m0 < 600:
        raise RuntimeError('meno di dieci ore di dati nuovi')
    a = [osculanti(p, v)[1] for p, v in zip(*campioni(hz, cmd, [m0 + k * (m1 - m0) // 8 for k in range(8)])[2:])]
    a = [q for q in a if q > 6400]
    if not a or min(a) > 200000:
        raise RuntimeError('non è in orbita attorno alla Terra')
    giro = TAU * math.sqrt(sorted(a)[len(a) // 2] ** 3 / MU) / 60               # minuti
    passo = max(20, int(giro * GIRO)) if giro < GIRO_LUNGO else PASSO_LUNGO
    u1, u2, P, V = campioni(hz, cmd, list(range(m0, m1 + 1, passo)))
    tratti = dividi(u1, u2, P, V)
    if not tratti:
        raise RuntimeError('nessun tratto riuscito')
    U = u1 + u2
    nuovi, vuoti = in_fila(tratti, U)
    el = tengo + nuovi
    vuoti = [v for v in (vecchio or {}).get('vuoti', []) if v[1] + 2400000 <= t_a] + vuoti if vecchio else vuoti
    fine = float(U[tratti[-1][0] + tratti[-1][1] - 1])
    caso = random.Random(norad * 7919 + m1)                                    # istanti a caso ma ripetibili, su tutta la vita del satellite
    z0 = T.minuto(el[0][0] + 2400000) + 3
    prove = sorted({caso.randint(z0, m1) for _ in range(6000)})
    q1, q2, Q, _ = campioni(hz, cmd, prove)
    km = misura(el, q1, q2, Q)
    q = q1 + q2 - 2400000
    dentro = np.isfinite(km) & (q + 2400000 <= fine)
    for a0, b0 in vuoti:
        dentro &= (q < a0 - 0.05) | (q > b0 + 0.05)
    buoni = np.sort(km[dentro])
    r = np.linalg.norm(Q, axis=1)
    p = lambda f: float(buoni[min(len(buoni) - 1, int(f * len(buoni)))])
    doc = {'v': 1, 'norad': norad, 'nome': nome, 'hz': cmd, 'generato': S.testo_data(adesso_jd)[:10], 'da': round(el[0][0] + 2400000, 4), 'a': round(fine, 4),
           'scarto': [round(p(0.5), 1), round(p(0.99), 1), round(float(buoni[-1]), 1)], 'dist': int(np.median(r)), 'vuoti': vuoti, 'el': el}
    log('%6d %-28s %5d tratti, %d campioni ogni %d min; scarto mediano %.1f km, 99%% entro %.1f km, massimo %.0f km (%d istanti a caso); %d vuoti, %.0f giorni' % (
        norad, nome[:28], len(el), len(U), passo, *doc['scarto'], len(buoni), len(vuoti), sum(b0 - a0 for a0, b0 in vuoti)))
    return doc


def controlla(doc):
    """Solleva ValueError se il documento non ha la forma che la pagina si aspetta o se gli elementi non descrivono l'orbita."""
    if doc.get('v') != 1 or not isinstance(doc.get('el'), list) or not doc['el']:
        raise ValueError('formato')
    prima = 0
    if any(len(v) != 2 or not v[0] < v[1] for v in doc.get('vuoti', [])):
        raise ValueError('vuoti')
    for r in doc['el']:
        if len(r) != 9 or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in r):
            raise ValueError('riga %s' % r)
        if not r[0] > prima or not 0 <= r[3] < 0.97 or not 0.05 < r[2] < 17 or not 0 <= r[4] <= 180 or abs(r[1] - r[0]) > 2 * TRATTO_MAX:
            raise ValueError('elementi impossibili: %s' % r)
        prima = r[0]
    if not doc['da'] <= doc['el'][0][0] + 2400000 + 1e-3 or not doc['a'] > doc['el'][-1][0] + 2400000 - 1e-3:
        raise ValueError('intervallo')
    lim = 4 * max(TOLL_KM, TOLL_REL * doc['dist'])
    if doc['scarto'][0] > lim / 2 or doc['scarto'][1] > 6 * lim:
        raise ValueError('scarto troppo grande: %s km' % doc['scarto'])


def scrivi(doc):
    CARTELLA.mkdir(parents=True, exist_ok=True)
    testo = json.dumps(doc, ensure_ascii=False, separators=(',', ':'))
    (CARTELLA / ('%d.json' % doc['norad'])).write_text(testo, encoding='utf-8')
    return len(testo)


def scrivi_indice():
    """data/storici/indice.json: per ogni file nome, primo e ultimo giorno, KB e scarti. La pagina legge solo questo finché non le serve un satellite."""
    sat = {}
    for f in sorted(CARTELLA.glob('[0-9]*.json'), key=lambda f: int(f.stem)):
        try:
            d = json.loads(f.read_text(encoding='utf-8'))
            controlla(d)
        except (ValueError, KeyError, OSError) as e:
            print('%s scartato: %s' % (f.name, e))
            continue
        sat[f.stem] = [d['nome'], d['da'], d['a'], round(f.stat().st_size / 1024), d['scarto']]
    if sat:
        (CARTELLA / 'indice.json').write_text(json.dumps({'v': 1, 'fonte': 'JPL Horizons, posizioni ricavate dagli elementi orbitali pubblicati negli anni', 'sat': sat}, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    return len(sat)


def leggi(norad):
    try:
        d = json.loads((CARTELLA / ('%d.json' % norad)).read_text(encoding='utf-8'))
        controlla(d)
        return d
    except (OSError, ValueError, KeyError):
        return None


def riprendi(base, log=print):
    """Copia dal sito in linea i file più recenti di quelli della cartella."""
    def prendi(nome):
        with urllib.request.urlopen(urllib.request.Request(base.rstrip('/') + '/data/storici/' + nome, headers={'User-Agent': T.AGENTE}), timeout=60) as r:
            return json.loads(r.read().decode('utf-8'))
    try:
        ind = prendi('indice.json')
    except Exception as e:
        log('nessun file storico in linea (%s)' % str(e)[:80])
        return
    n = 0
    for k, v in ind.get('sat', {}).items():
        mio = leggi(int(k))
        if mio and mio['a'] >= v[2] - 1e-3:
            continue
        try:
            d = prendi(k + '.json')
            controlla(d)
            if d['norad'] == int(k):
                scrivi(d)
                n += 1
        except Exception as e:
            log('%s non ripreso: %s' % (k, str(e)[:80]))
    log('%d file storici ripresi dal sito in linea' % n)


# ---------------------------------------------------------------- prove senza rete
def prova():
    testo = '\n'.join([' -116609  Mir (spacecraft)                   1986-07A', '      -48  Hubble Space Telescope (spacecraft)1990-037B    HST', ' -106197  IMP-7 (spacecraft)                 1972-073A',
                       ' -102770  Titan-3C RB (spacecraft)           1967-040F', ' -139459  Chang\'e_3_booster (spacecraft)     2013-070B', '      -31  Voyager 1 (spacecraft)             1977-084A', ' -139479  Gaia (spacecraft)                  2013-074A',
                       ' -136395  Solar Dynamics Observatory (spacecr2010-005A    SDO'])
    e = leggi_elenco(testo)
    assert [(a, b) for a, b, _ in e] == [(6197, '-106197'), (16609, '-116609'), (20580, '-48'), (36395, '-136395')], e
    assert dict((a, c) for a, _, c in e) == {6197: 'IMP-7', 16609: 'Mir', 20580: 'Hubble Space Telescope', 36395: 'Solar Dynamics Observatory'}, e
    print('1. elenco: satelliti sì, sonde e stadi no: ok')
    # un satellite finto: due gruppi di elementi, con una manovra in mezzo, uno basso, uno geostazionario e uno molto ellittico
    for nome, x1, x2, passo, giorni in (('basso', [15.6 * TAU / 1440, 2e-4, 5e-4, 0.35, 0.33, 1.0, 3e-4], [15.58 * TAU / 1440, 4e-4, 1e-4, 0.35, 0.33, 0.4, 3e-4], 67, 30),
                                        ('geostazionario', [1.0027 * TAU / 1440, 1e-4, 2e-4, 3e-4, 1e-4, 2.0, 0.0], [1.0031 * TAU / 1440, 1e-4, 1e-4, 3e-4, 2e-4, 2.0, 0.0], 1000, 120),
                                        ('ellittico', [2.006 * TAU / 1440, -0.5, -0.5, 0.4, 0.45, 0.3, 0.0], [2.0 * TAU / 1440, -0.5, -0.5, 0.4, 0.45, 0.35, 0.0], 517, 60)):
        t0 = 2451700.5
        n = int(giorni * 1440 / passo)
        u1 = np.full(n, t0)
        u2 = np.arange(n) * passo / 1440.0
        meta = giorni * 0.55
        A, B = record(x1, t0 + 5), record(x2, t0 + meta + 5)
        P, V = np.zeros((n, 3)), np.zeros((n, 3))
        for s, k in ((A, u2 < meta), (B, u2 >= meta)):
            err, r, v = s.sgp4_array(u1[k], u2[k])
            assert not err.any()
            P[k], V[k] = r, v
        tr = dividi(u1, u2, P, V)
        el, vuoti = in_fila(tr, u1 + u2)
        assert not vuoti, vuoti
        km = misura(el, u1, u2, P)
        toll = np.maximum(TOLL_KM, TOLL_REL * np.linalg.norm(P, axis=1))
        assert len(tr) <= 4 and (km <= 1.02 * toll).all(), (nome, len(tr), float(km.max()))
        controlla({'v': 1, 'el': el, 'da': el[0][0] + 2400000, 'a': t0 + giorni, 'scarto': [float(np.median(km)), float(km.max()), float(km.max())], 'dist': int(np.linalg.norm(P, axis=1).mean())})
        print('2. satellite %s con una manovra: %d tratti, scarto mediano %.3f km, massimo %.2f km: ok' % (nome, len(tr), np.median(km), km.max()))
    # la terna: un vettore dell'equatore medio J2000 dopo 30 anni di precessione sta dove deve (50,3″ all'anno lungo l'eclittica)
    P, u1, u2 = in_teme([2451545.0 + 30 * 365.25], [[1.0, 0, 0]])
    assert abs(math.degrees(math.atan2(P[0][1], P[0][0])) - 30 * 46.1244 / 3600) < 3e-4 and abs(math.degrees(math.asin(P[0][2])) - 30 * 20.0419 / 3600) < 3e-3, P
    print('3. da ICRF a TEME: ok')
    try:
        controlla({'v': 1, 'el': [[1, 1, 15, 0.99, 50, 0, 0, 0, 0]], 'da': 2400001, 'a': 2400002, 'scarto': [1, 1, 1], 'dist': 7000})
        raise SystemExit('un file impossibile è passato')
    except ValueError:
        pass
    n = 0
    for f in sorted(CARTELLA.glob('[0-9]*.json')) if CARTELLA.exists() else []:
        d = json.loads(f.read_text(encoding='utf-8'))
        controlla(d)
        assert int(f.stem) == d['norad'], f.name
        n += 1
    if n:
        ind = json.loads((CARTELLA / 'indice.json').read_text(encoding='utf-8'))['sat']
        assert len(ind) == n and {'25544', '16609', '20580'} <= set(ind), len(ind)
    print('4. file del sito: %d, tutti con la forma giusta: ok' % n)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--solo', default='', help='numeri NORAD separati da virgole')
    ap.add_argument('--minuti', type=float, default=0, help='tempo a disposizione: oltre, i satelliti che restano si fanno al giro dopo')
    ap.add_argument('--in-linea', default='', help='indirizzo del sito già pubblicato, da cui riprendere i file più recenti')
    ap.add_argument('--solo-ripresa', action='store_true')
    ap.add_argument('--cache', default=None)
    ap.add_argument('--forza', action='store_true')
    ap.add_argument('--prova', action='store_true')
    o = ap.parse_args()
    try:
        carica_librerie()
    except ImportError as e:                                                    # riprendere i file dal sito in linea si può anche senza
        if not o.solo_ripresa:
            print('Librerie mancanti (%s): le orbite storiche restano quelle di prima.' % e)
            return 0
    if o.prova:
        prova()
        print('Tutte le prove delle orbite storiche sono superate.')
        return 0
    if o.in_linea:
        riprendi(o.in_linea)
    if not o.solo_ripresa:
        hz = T.Orizzonte(o.cache, 0.5)
        if o.minuti:
            hz.scadenza = time.monotonic() + 60 * o.minuti
        adesso = T.jd_adesso(datetime.datetime.now(datetime.timezone.utc))
        solo = {int(k) for k in o.solo.split(',') if k.strip()}
        lista = [s for s in elenco(hz) if not solo or s[0] in solo]
        vecchi = {s[0]: leggi(s[0]) for s in lista}
        lista.sort(key=lambda s: (vecchi[s[0]] is not None, (vecchi[s[0]] or {}).get('a', 0)))       # prima chi non ha ancora un file, poi i più vecchi
        fatti = 0
        for norad, cmd, nome in lista:
            v = vecchi[norad]
            if v and not o.forza:
                vivo = v['a'] > S.jd_di(*map(int, v['generato'].split('-'))) - 5
                if not vivo or adesso - v['a'] < ETA_MAX:
                    continue
            try:
                d = fai(hz, norad, cmd, nome, adesso, None if o.forza else v)
                controlla(d)
                scrivi(d)
                fatti += 1
            except Exception as e:
                print('%6d %-28s non aggiornato: %s' % (norad, nome[:28], str(e)[:140]))
                if hz.scadenza is not None and time.monotonic() > hz.scadenza:
                    break
        print('%d orbite storiche aggiornate, %d richieste a Horizons' % (fatti, hz.richieste))
    n = scrivi_indice() if CARTELLA.exists() else 0
    print('%d satelliti in data/storici' % n)
    return 0 if n else 1


if __name__ == '__main__':
    sys.exit(main())
