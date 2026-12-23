#!/usr/bin/env python3
"""Riferimento indipendente per la rotazione della Terra con UT1 − UTC e moto del polo (voce F3 del check-up, 11 dic 2026).

Per alcuni istanti dal 1962 al 2023 (valori definitivi della serie C04, che non cambiano più) prende da data/eop.json una finestra
di 8 giorni attorno all'istante, la interpola qui da capo (Lagrange a 4 punti su UT1 − TAI, con TAI − UTC di ERFA eraDat) e calcola
con ERFA la matrice dagli assi J2000 (EME2000, quelli della pagina) all'ITRS: c2t06a (IAU 2006/2000A, ERA di UT1, moto del polo con s′) per la trasposta
della rotazione fra GCRS ed EME2000 (bp06), con e senza i parametri di orientamento. UT1 = UTC + (UT1 − UTC) all'istante. Aggiunge la nutazione intera
(nut00a) e i termini complementari dell'equazione degli equinozi (eect00) in 60 istanti dal 1957 al 2060. Scrive tutto in rotazione_terra.json:
prova_motore.js dà le stesse finestre al motore della pagina e confronta (1) UT1 − UTC e polo interpolati, (2) la rotazione dovuta ai parametri,
(3) la matrice intera, (4) la nutazione, (5) la rotazione da GCRF a J2000.

Uso:  python3 strumenti/validazione/rif_rotazione_terra.py          (servono numpy e pyerfa)
"""
import datetime as dt, json, pathlib
import numpy as np, erfa

RADICE = pathlib.Path(__file__).resolve().parent.parent.parent
AS2R = np.pi / 648000
ISTANTI = ['1962-06-15T03:20:00Z', '1968-03-10T11:00:00Z', '1972-06-30T18:00:00Z', '1972-07-01T06:00:00Z', '1990-05-05T21:30:00Z',
           '2016-12-31T12:00:00Z', '2017-01-01T12:00:00Z', '2020-07-15T06:30:00Z', '2023-03-01T15:45:00Z', '2025-10-06T02:20:00Z']


def tai_utc(mjd):
    d = dt.date(1858, 11, 17) + dt.timedelta(days=int(np.floor(mjd)))
    return erfa.dat(d.year, d.month, d.day, mjd - np.floor(mjd))


def main():
    j = json.loads((RADICE / 'data' / 'eop.json').read_text(encoding='utf-8'))
    u = np.cumsum(j['u']) * j['su']; x = np.cumsum(j['x']) * j['sp']; y = np.cumsum(j['y']) * j['sp']
    casi = []
    for iso in ISTANTI:
        t = dt.datetime.fromisoformat(iso.replace('Z', '+00:00'))
        mjd = (t - dt.datetime(1858, 11, 17, tzinfo=dt.timezone.utc)).total_seconds() / 86400
        i0 = int(np.floor(mjd)) - 3 - j['mjd0']                      # finestra di 8 giorni: da 3 giorni prima a 4 dopo
        assert 0 <= i0 and i0 + 8 <= len(u) and j['mjd0'] + i0 + 8 <= j['definitivi_fino_a'], iso
        U, X, Y = u[i0:i0 + 8], x[i0:i0 + 8], y[i0:i0 + 8]
        m0 = j['mjd0'] + i0
        q = lambda v: int(round(v))
        fin = {'mjd0': m0, 'su': j['su'], 'sp': j['sp'], 'u': [q(U[0] / j['su'])] + [q((U[k] - U[k - 1]) / j['su']) for k in range(1, 8)],
               'x': [q(X[0] / j['sp'])] + [q((X[k] - X[k - 1]) / j['sp']) for k in range(1, 8)],
               'y': [q(Y[0] / j['sp'])] + [q((Y[k] - Y[k - 1]) / j['sp']) for k in range(1, 8)]}
        # Lagrange a 4 punti sui nodi i−1 … i+2 attorno all'istante, su UT1 − TAI (continuo anche nei giorni dei secondi intercalari)
        d = mjd - m0; i = int(np.floor(d)) - 1; p = d - i
        w = [-(p - 1) * (p - 2) * (p - 3) / 6, p * (p - 2) * (p - 3) / 2, -p * (p - 1) * (p - 3) / 2, p * (p - 1) * (p - 2) / 6]
        ut1tai = sum(w[k] * (U[i + k] - tai_utc(m0 + i + k)) for k in range(4))
        dut1 = ut1tai + tai_utc(mjd)
        xp = sum(w[k] * X[i + k] for k in range(4)); yp = sum(w[k] * Y[i + k] for k in range(4))
        utc1, utc2 = 2400000.5, mjd
        tai1, tai2 = erfa.utctai(utc1, utc2); tt1, tt2 = erfa.taitt(tai1, tai2)
        ut11, ut12 = utc1, utc2 + dut1 / 86400      # UT1 = UTC + (UT1 − UTC) all'istante (erfa.utcut1 userebbe TAI − UTC delle 0h: prima del 1972 sbaglia di qualche ms)
        B = erfa.bp06(tt1, tt2)[0]                               # da GCRS all'equatore e all'equinozio medi del 2000 (EME2000)
        R = erfa.c2t06a(tt1, tt2, ut11, ut12, xp * AS2R, yp * AS2R) @ B.T
        R0 = erfa.c2t06a(tt1, tt2, utc1, utc2, 0.0, 0.0) @ B.T   # come prima: UT1 = UTC, polo nell'origine
        casi.append({'utc': iso, 'eop': fin, 'dut1': dut1, 'xp': xp, 'yp': yp, 'c2t': R.ravel().tolist(), 'c2t_senza': R0.ravel().tolist()})
        print(iso, 'UT1−UTC %.7f s  xp %.6f″  yp %.6f″' % (dut1, xp, yp))
    nut = []
    for T in np.linspace(-0.43, 0.60, 60):                                          # secoli dal 2000: Δψ, Δε e termini complementari, in mas
        dp, de = erfa.nut00a(2451545.0, T * 36525)
        nut.append([round(float(T), 9), float(dp / AS2R * 1000), float(de / AS2R * 1000), float(erfa.eect00(2451545.0, T * 36525) / AS2R * 1000)])
    out = {'fonte': 'ERFA ' + erfa.__version__ + ' (c2t06a, bp06, nut00a, eect00, dat); finestre da data/eop.json del ' + j['aggiornato'][:10], 'casi': casi, 'nutazione': nut, 'gcrs_j2000': erfa.bp06(2451545.0, 0.0)[0].ravel().tolist()}
    p = RADICE / 'strumenti' / 'validazione' / 'rotazione_terra.json'
    p.write_text(json.dumps(out, indent=0), encoding='utf-8')
    print('Scritto', p)


if __name__ == '__main__':
    main()
