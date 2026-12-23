#!/usr/bin/env python3
"""Prova di aggiorna_meteo_spaziale.py senza rete: la serie intera la prima volta, poi solo gli ultimi anni uniti ai giorni già scritti;
previsioni vecchie sostituite dalle misure; rifiuto se mancano anni; e i due file del sito che si toccano senza buchi il 1° gennaio 2000.

Uso (dalla cartella del sito): python3 strumenti/prove/prova_meteo.py
"""
import datetime as dt, json, pathlib, sys, tempfile

RADICE = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(RADICE / 'strumenti'))
import aggiorna_meteo_spaziale as M

errori = []


def controlla(cosa, ok, dettaglio=''):
    print(('OK    ' if ok else 'ERRORE ') + cosa + (' · ' + str(dettaglio) if dettaglio != '' else ''))
    if not ok:
        errori.append(cosa)


def csv_finto(da, oss, prev, mesi, base):
    """Un file di CelesTrak in piccolo: misure da «da» a «oss», previsioni fino a «prev», poi mesi previsti."""
    r = ['DATE,AP_AVG,F10.7_OBS,F10.7_DATA_TYPE,F10.7_OBS_CENTER81']
    d = da
    while d <= prev:
        k = (d - dt.date(1957, 10, 1)).days
        r.append('%s,%d,%.1f,%s,%.1f' % (d, 5 + k % 40, base + k % 97, 'OBS' if d <= oss else 'PRD', base + 40))
        d += dt.timedelta(days=1)
    for k in range(mesi):
        q = (prev.replace(day=1) + dt.timedelta(days=32 * (k + 1))).replace(day=1)
        r.append('%s,,%.1f,PRM,%.1f' % (q, 100 + k, 101 + k))
    return '\n'.join(r) + '\n'


with tempfile.TemporaryDirectory() as c:
    M.FILE = pathlib.Path(c) / 'meteo_spaziale.json'
    G = dt.date
    print('1. Prima volta: la serie intera')
    M.aggiorna([csv_finto(G(1957, 10, 1), G(2026, 12, 1), G(2027, 1, 15), 12, 70)], {}, 'prova')
    a = json.loads(M.FILE.read_text())
    controlla('comincia dal 1° gennaio 2000', a['jd0'] == 2451544.5, a['jd0'])
    controlla('misure fino al 1° dicembre 2026', a['osservati'] == (G(2026, 12, 1) - G(2000, 1, 1)).days + 1, a['osservati'])
    controlla('mesi previsti solo dopo i giorni previsti', len(a['mensili']) == 12 and a['mensili'][0][0] > a['jd0'] + len(a['f107']) - 1)

    print('2. Ogni giorno: gli ultimi cinque anni, uniti ai giorni già scritti')
    M.aggiorna([csv_finto(G(2021, 1, 1), G(2026, 12, 20), G(2027, 2, 3), 6, 200)], M.gia_scritti(a), 'prova')
    b = json.loads(M.FILE.read_text())
    k = (G(2021, 1, 1) - G(2000, 1, 1)).days
    controlla('gli anni vecchi restano quelli di prima', b['jd0'] == a['jd0'] and b['f107'][:k] == a['f107'][:k] and b['ap'][:k] == a['ap'][:k])
    controlla('gli ultimi cinque anni sono quelli nuovi', b['f107'][k] == a['f107'][k] + 130 and b['osservati'] == a['osservati'] + 19)
    controlla('le previsioni diventate vecchie lasciano il posto alle misure', b['osservati'] == (G(2026, 12, 20) - G(2000, 1, 1)).days + 1)

    print('3. Casi da rifiutare')
    for nome, args in (('solo cinque anni e niente di già scritto', ([csv_finto(G(2021, 1, 1), G(2026, 12, 20), G(2027, 2, 3), 6, 200)], {}, 'x')),
                       ('file quasi vuoto', ([csv_finto(G(2026, 1, 1), G(2026, 3, 1), G(2026, 4, 1), 0, 200)], M.gia_scritti(a), 'x'))):
        prima = M.FILE.read_text()
        try:
            M.aggiorna(*args); esito = False
        except SystemExit:
            esito = M.FILE.read_text() == prima
        controlla(nome, esito)
    controlla('un file che non comincia dal 2000 non si unisce', M.gia_scritti({'jd0': 2455000.5, 'osservati': 10, 'f107': [1] * 10}) == {})

print('4. I due file del sito')
oggi = json.loads((RADICE / 'data' / 'meteo_spaziale.json').read_text(encoding='utf-8'))
ieri = json.loads((RADICE / 'data' / 'meteo_passato.json').read_text(encoding='utf-8'))
controlla('il passato comincia prima dello Sputnik 1 e finisce dove comincia l\'altro', ieri['jd0'] == M.jd(G(1957, 10, 1)) and ieri['jd0'] + len(ieri['f107']) == oggi['jd0'])
controlla('tre elenchi della stessa lunghezza, valori possibili', len({len(ieri[k]) for k in ('f107', 'f107c81', 'ap')}) == 1 and 55 < min(ieri['f107']) and max(ieri['f107']) < 460 and 0 <= min(ieri['ap']) and max(ieri['ap']) <= 400)
controlla('la tempesta del 13 marzo 1989 (Ap 246)', ieri['ap'][(G(1989, 3, 13) - G(1957, 10, 1)).days] == 246)
controlla('la media su 81 giorni passa da un file all\'altro senza salti', abs(ieri['f107c81'][-1] - oggi['f107c81'][0]) < 2, (ieri['f107c81'][-1], oggi['f107c81'][0]))

print('\nTutte le prove passano.' if not errori else '\n%d ERRORI: %s' % (len(errori), '; '.join(errori)))
sys.exit(1 if errori else 0)
