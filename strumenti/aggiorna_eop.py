#!/usr/bin/env python3
"""Scarica i parametri di orientamento della Terra (EOP) e scrive data/eop.json: UT1 − UTC e coordinate del polo, un valore al giorno.

La pagina li usa per la rotazione della Terra: tempo siderale da UT1 invece che da UTC (fino a 0,9 s, cioè fino a 0,4 km all'equatore)
e moto del polo (fino a una decina di metri sulla superficie).

Fonti
  - dal 1° gennaio 1962 fino a poche settimane fa: la serie di riferimento IERS EOP 20 C04 dell'Osservatorio di Parigi (valori
    definitivi), https://hpiers.obspm.fr/iers/eop/eopc04/eopc04.1962-now. Se non risponde, restano i valori definitivi del file
    già scritto.
  - dopo l'ultimo giorno della C04: il Bollettino A dell'IERS Rapid Service/Prediction Center (USNO), valori osservati e poi
    previsti fino a un anno, dalla serie finals2000A aggiornata ogni giorno:
    https://maia.usno.navy.mil/ser7/finals2000A.daily.extended (formato in readme.finals2000A). Se non risponde:
    https://datacenter.iers.org/data/9/finals2000A.all (IERS) e https://maia.usno.navy.mil/ser7/finals2000A.all.
    Le colonne del Bollettino B di quei file non si usano: per gli anni '70 sono la vecchia serie del BIH, con il polo diverso
    dalla C04 anche di 30 mas.

Controlli prima di scrivere: |UT1 − UTC| < 0,95 s dal 1972, |x|, |y| < 1,5″, e UT1 − TAI che cambia meno di 5 ms da un giorno
all'altro (UT1 − TAI non salta con i secondi intercalari: se salta, la tabella di TAI − UTC qui sotto o i dati sono sbagliati).
Se un controllo non passa, il file resta com'era.

Formato di data/eop.json: mjd0 (primo giorno, MJD alle 0h UTC); u, x, y: UT1 − UTC in unità di su secondi, x e y in unità di sp
secondi d'arco. Il primo numero di ogni elenco è il valore del giorno mjd0, gli altri sono le differenze dal giorno prima.

Uso:   python3 strumenti/aggiorna_eop.py                      (dalla cartella del sito; scarica e riscrive il file)
       python3 strumenti/aggiorna_eop.py --finals finals2000A.all [--c04 eopc04.1962-now]   (copie locali)
       python3 strumenti/aggiorna_eop.py --prova              (controlla il file scritto, senza rete)
Serve solo Python 3, senza librerie aggiuntive.
"""
import datetime as dt, json, pathlib, sys, urllib.request

RADICE = pathlib.Path(__file__).resolve().parent.parent
FILE = RADICE / 'data' / 'eop.json'
URL_FINALS = ['https://maia.usno.navy.mil/ser7/finals2000A.daily.extended',
              'https://datacenter.iers.org/data/9/finals2000A.all',
              'https://maia.usno.navy.mil/ser7/finals2000A.all']
URL_C04 = 'https://hpiers.obspm.fr/iers/eop/eopc04/eopc04.1962-now'
MJD_C04 = 37665            # 1962-01-01
SU, SP = 1e-5, 1e-5        # 10 µs (4,6 mm all'equatore) e 10 µas (0,3 mm): sotto l'incertezza dei dati stessi

# TAI − UTC (s), come nella pagina: secondi intercalari dal 1972 (Bollettino C dell'IERS) e, 1961–1971, la tabella USNO a tratti
# TAI − UTC = base + (MJD − MJD0) × pendenza (la stessa di ERFA eraDat).
SALTI = [(1972, 1, 10), (1972, 7, 11), (1973, 1, 12), (1974, 1, 13), (1975, 1, 14), (1976, 1, 15), (1977, 1, 16), (1978, 1, 17),
         (1979, 1, 18), (1980, 1, 19), (1981, 7, 20), (1982, 7, 21), (1983, 7, 22), (1985, 7, 23), (1988, 1, 24), (1990, 1, 25),
         (1991, 1, 26), (1992, 7, 27), (1993, 7, 28), (1994, 7, 29), (1996, 1, 30), (1997, 7, 31), (1999, 1, 32), (2006, 1, 33),
         (2009, 1, 34), (2012, 7, 35), (2015, 7, 36), (2017, 1, 37)]
SALTI0 = [(1960, 1, 1.4178180, 37300, 0.0012960), (1961, 1, 1.4228180, 37300, 0.0012960), (1961, 8, 1.3728180, 37300, 0.0012960),
          (1962, 1, 1.8458580, 37665, 0.0011232), (1963, 11, 1.9458580, 37665, 0.0011232), (1964, 1, 3.2401300, 38761, 0.0012960),
          (1964, 4, 3.3401300, 38761, 0.0012960), (1964, 9, 3.4401300, 38761, 0.0012960), (1965, 1, 3.5401300, 38761, 0.0012960),
          (1965, 3, 3.6401300, 38761, 0.0012960), (1965, 7, 3.7401300, 38761, 0.0012960), (1965, 9, 3.8401300, 38761, 0.0012960),
          (1966, 1, 4.3131700, 39126, 0.0025920), (1968, 2, 4.2131700, 39126, 0.0025920)]


def mjd(a, m, g):
    return (dt.date(a, m, g) - dt.date(1858, 11, 17)).days


def tai_utc(mj):
    """TAI − UTC (s) alle 0h UTC del giorno mj."""
    if mj < mjd(1972, 1, 1):
        q = SALTI0[0]
        for r in SALTI0:
            if mj >= mjd(r[0], r[1], 1): q = r
        return q[2] + (mj - q[3]) * q[4]
    s = 10
    for a, m, v in SALTI:
        if mj >= mjd(a, m, 1): s = v
    return s


def leggi_finals(testo):
    """{mjd: (UT1−UTC s, x ″, y ″, tipo)} dalle colonne del Bollettino A del formato finals2000A; tipo: 'I' osservato, 'P' previsto."""
    out = {}
    for r in testo.splitlines():
        if len(r) < 68 or not r[7:15].strip():
            continue
        try:
            mj = round(float(r[7:15]))
        except ValueError:
            continue
        num = lambda a, b: float(r[a:b]) if r[a:b].strip() else None
        uA, xA, yA = num(58, 68), num(18, 27), num(37, 46)
        if uA is None or xA is None or yA is None:
            continue
        out[mj] = (uA, xA, yA, 'P' if r[57] == 'P' or r[16] == 'P' else 'I')
    return out


def leggi_c04(testo):
    out = {}
    for r in testo.splitlines():
        p = r.split()
        if len(p) < 8 or r.startswith('#') or not p[0].isdigit():
            continue
        out[round(float(p[4]))] = (float(p[7]), float(p[5]), float(p[6]), 'B')
    return out


def scarica(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Keplario/1.0 (aggiornamento giornaliero, GitHub Actions)'})
    return urllib.request.urlopen(req, timeout=90).read().decode('ascii', 'replace')


def decodifica(j):
    """{mjd: (UT1−UTC, x, y)} dal file scritto."""
    out, u, x, y = {}, 0, 0, 0
    for i in range(len(j['u'])):
        u += j['u'][i]; x += j['x'][i]; y += j['y'][i]
        out[j['mjd0'] + i] = (u * j['su'], x * j['sp'], y * j['sp'])
    return out


def controlla(giorni):
    """Elenco dei problemi (vuoto se tutto va bene)."""
    err, prec = [], None
    for mj in sorted(giorni):
        u, x, y = giorni[mj][:3]
        if mj >= mjd(1972, 1, 1) and abs(u) >= 0.95: err.append('%d: |UT1 − UTC| = %.4f s' % (mj, u))
        if abs(x) >= 1.5 or abs(y) >= 1.5: err.append('%d: polo fuori scala (%.4f″, %.4f″)' % (mj, x, y))
        d = u - tai_utc(mj)
        if prec is not None:
            if mj != prec[0] + 1: err.append('%d: manca il giorno prima' % mj)
            elif abs(d - prec[1]) >= 0.005: err.append('%d: UT1 − TAI cambia di %.4f s in un giorno' % (mj, d - prec[1]))
        prec = (mj, d)
    return err


def scrivi(giorni, fonte, c04_fonte):
    m0, m1 = min(giorni), max(giorni)
    U, X, Y, pu, px, py = [], [], [], 0, 0, 0
    for mj in range(m0, m1 + 1):
        u, x, y = giorni[mj][:3]
        iu, ix, iy = round(u / SU), round(x / SP), round(y / SP)
        U.append(iu - pu); X.append(ix - px); Y.append(iy - py); pu, px, py = iu, ix, iy
    tipo = lambda t: max((mj for mj, v in giorni.items() if len(v) > 3 and v[3] in t), default=None)
    out = {'fonte': 'IERS EOP 20 C04 (Osservatorio di Parigi): ' + c04_fonte +
                    '; dopo: Bollettino A, IERS Rapid Service/Prediction Center (USNO): ' + fonte,
           'aggiornato': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'),
           'mjd0': m0, 'definitivi_fino_a': tipo('B'), 'osservati_fino_a': tipo('BI'), 'su': SU, 'sp': SP, 'u': U, 'x': X, 'y': Y,
           'nota': 'u: UT1 − UTC (unità su, secondi); x, y: coordinate del polo (unità sp, secondi d\'arco); un valore al giorno alle 0h UTC '
                   'dal giorno mjd0 (MJD); il primo numero è il valore, gli altri le differenze dal giorno prima. Valori definitivi '
                   '(C04) fino a definitivi_fino_a, osservati (Bollettino A) fino a osservati_fino_a, poi previsti (Bollettino A).'}
    FILE.write_text(json.dumps(out, separators=(',', ':'), ensure_ascii=False), encoding='utf-8')
    print('Scritto', FILE, '-', m1 - m0 + 1, 'giorni, MJD', m0, '-', m1, '(definitivi fino a', out['definitivi_fino_a'],
          ', osservati fino a', out['osservati_fino_a'], ')')


def prova():
    j = json.loads(FILE.read_text(encoding='utf-8'))
    g = decodifica(j)
    err = controlla(g)
    oggi = mjd(*dt.date.today().timetuple()[:3])
    if j['osservati_fino_a'] < oggi - 30: err.append('ultimo valore osservato più vecchio di 30 giorni (MJD %d)' % j['osservati_fino_a'])
    if max(g) < oggi + 30: err.append('previsioni che finiscono fra meno di 30 giorni (MJD %d)' % max(g))
    if min(g) != MJD_C04: err.append('la serie non parte dal 1962')
    # valori della serie C04 copiati dal file originale (1° gennaio 1962, 1973 e 2000)
    for mj, u, x, y in [(37665, 0.0326338, -0.012700, 0.213000), (41683, 0.8105944, 0.124800, 0.125000), (51544, 0.3554724, 0.043261, 0.377991)]:
        v = g[mj]
        if abs(v[0] - u) > SU / 2 + 1e-12 or abs(v[1] - x) > SP / 2 + 1e-12 or abs(v[2] - y) > SP / 2 + 1e-12:
            err.append('MJD %d: %s invece di %s' % (mj, v, (u, x, y)))
    print('data/eop.json:', len(g), 'giorni, MJD', min(g), '-', max(g), '; osservati fino a', j['osservati_fino_a'])
    for e in err[:20]: print('  ' + e)
    return not err


if __name__ == '__main__':
    a = sys.argv[1:]
    if '--prova' in a:
        sys.exit(0 if prova() else 1)
    if '--finals' in a:
        nome = a[a.index('--finals') + 1]; testo = pathlib.Path(nome).read_text(encoding='ascii', errors='replace'); fonte = pathlib.Path(nome).name
    else:
        testo = fonte = None
        for u in URL_FINALS:
            try:
                testo = scarica(u); fonte = u
                if len(leggi_finals(testo)) > 15000: break
                print('Risposta incompleta da', u); testo = None
            except Exception as e:
                print('Non risponde', u, '-', str(e)[:120])
        if testo is None: sys.exit('Nessuna fonte del Bollettino A risponde: file non aggiornato.')
    finals = leggi_finals(testo)
    # valori definitivi: serie C04 (scaricata o data con --c04); se non risponde, quelli del file già scritto
    c04, c04_fonte = {}, URL_C04
    try:
        if '--c04' in a:
            nome = a[a.index('--c04') + 1]; c04 = leggi_c04(pathlib.Path(nome).read_text(encoding='ascii', errors='replace')); c04_fonte = pathlib.Path(nome).name
        elif '--finals' not in a:
            c04 = leggi_c04(scarica(URL_C04))
    except Exception as e:
        print('Non risponde', URL_C04, '-', str(e)[:120])
    if len(c04) < 20000 and FILE.exists():
        j = json.loads(FILE.read_text(encoding='utf-8'))
        c04 = {mj: v + ('B',) for mj, v in decodifica(j).items() if mj <= j['definitivi_fino_a']}
        c04_fonte = j['fonte'].split(': ', 1)[1].split('; dopo')[0] + ' (copia del ' + j['aggiornato'][:10] + ')'
        print('Valori definitivi presi dal file già scritto, fino a MJD', max(c04))
    if len(c04) < 20000:
        sys.exit('Serie C04 non disponibile: file non aggiornato.')
    giorni = {mj: v for mj, v in c04.items() if mj >= MJD_C04}
    fine_c04 = max(giorni)
    giorni.update({mj: v for mj, v in finals.items() if mj > fine_c04})
    err = controlla(giorni)
    if max(giorni) < fine_c04 + 60 or err:
        for e in err[:20]: print('  ' + e)
        sys.exit('Dati EOP incompleti o non coerenti: file non aggiornato.')
    scrivi(giorni, fonte, c04_fonte)
