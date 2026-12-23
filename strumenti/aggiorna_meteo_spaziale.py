#!/usr/bin/env python3
"""Scarica da CelesTrak gli indici di attività solare e geomagnetica e scrive data/meteo_spaziale.json, usato dal modello di atmosfera
NRLMSISE-00 dell'app.

Per ogni giorno dal 1° gennaio 2000: flusso solare F10.7 osservato (sfu), la sua media su 81 giorni centrata, Ap giornaliero; poi le
previsioni giornaliere (45 giorni) e mensili (fino a una ventina d'anni) pubblicate da CelesTrak.
Gli anni prima, dal 1° ottobre 1957 (tre giorni prima dello Sputnik 1), non cambiano più: stanno in data/meteo_passato.json, scritto una
volta sola con --passato, e la pagina lo carica solo quando l'orologio va prima del 2000.
Fonte: CelesTrak, T.S. Kelso, «Space Weather Data», https://celestrak.org/SpaceData/ (dati NOAA/SWPC, GFZ Potsdam, NRCan).
La serie intera (SW-All.csv) si scarica solo se il file manca: quando quello del sito comincia già dal 2000 bastano gli ultimi cinque anni
(SW-Last5Years.csv, dieci volte più leggero, come chiede CelesTrak), e i giorni più vecchi restano quelli che ci sono.

Uso:   python3 strumenti/aggiorna_meteo_spaziale.py [--in-linea INDIRIZZO]   (dalla cartella del sito; scarica e riscrive il file)
       python3 strumenti/aggiorna_meteo_spaziale.py --file SW-All.txt [SW-Last5Years.txt ...]
                                                   (copie locali, formato .csv o .txt di CelesTrak; i file successivi aggiornano i precedenti)
       python3 strumenti/aggiorna_meteo_spaziale.py --passato SW-All.txt     (scrive data/meteo_passato.json)
Serve solo Python 3, senza librerie aggiuntive. Una richiesta al giorno, come chiede CelesTrak.
"""
import csv, datetime as dt, io, json, pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import fonti

RADICE = pathlib.Path(__file__).resolve().parent.parent
URL_TUTTO = 'https://celestrak.org/SpaceData/SW-All.csv'
URL_RECENTI = 'https://celestrak.org/SpaceData/SW-Last5Years.csv'
INIZIO = dt.date(2000, 1, 1)
INIZIO_PASSATO = dt.date(1957, 10, 1)
FILE = RADICE / 'data' / 'meteo_spaziale.json'
FILE_PASSATO = RADICE / 'data' / 'meteo_passato.json'

def jd(d):
    return (d - dt.date(2000, 1, 1)).days + 2451544.5   # giorno civile alle 0h UT

def leggi_csv(testo):
    giorni, mesi = {}, []
    for r in csv.DictReader(io.StringIO(testo)):
        d = dt.date.fromisoformat(r['DATE'])
        tipo = (r.get('F10.7_DATA_TYPE') or '').strip()
        def num(k):
            v = (r.get(k) or '').strip()
            return float(v) if v else None
        f, c, ap = num('F10.7_OBS'), num('F10.7_OBS_CENTER81'), num('AP_AVG')
        if tipo == 'PRM':
            if f is not None: mesi.append((d, f, c if c is not None else f))
        elif f is not None:
            giorni[d] = (f, c if c is not None else f, ap, 'P' if tipo == 'PRD' else 'O')
    return giorni, mesi

def leggi_txt(testo):
    giorni, mesi, sez = {}, [], None
    for riga in testo.splitlines():
        if riga.startswith('BEGIN '): sez = riga.split()[1]; continue
        if riga.startswith('END '): sez = None; continue
        if not sez or not riga.strip() or riga.startswith('#'): continue
        d = dt.date(int(riga[0:4]), int(riga[5:7]), int(riga[8:10]))
        campo = lambda a, b: float(riga[a:b]) if riga[a:b].strip() else None
        if sez == 'MONTHLY_PREDICTED':
            f, c = campo(112, 118), campo(118, 124)       # F10.7 osservato e media centrata su 81 giorni
            if f is not None: mesi.append((d, f, c if c is not None else f))
        elif sez in ('OBSERVED', 'DAILY_PREDICTED'):
            ap, f, c = campo(79, 83), campo(112, 118), campo(118, 124)
            if f is not None: giorni[d] = (f, c if c is not None else f, ap, 'O' if sez == 'OBSERVED' else 'P')
    return giorni, mesi

def gia_scritti(doc):
    """Giorni misurati di un file già pubblicato che comincia da INIZIO, altrimenti niente."""
    if not doc or doc.get('jd0') != jd(INIZIO) or not doc.get('osservati'):
        return {}
    return {INIZIO + dt.timedelta(days=k): (doc['f107'][k], doc['f107c81'][k], doc['ap'][k], 'O') for k in range(doc['osservati'])}

def serie(giorni, d0, ultimo):
    """Valori giorno per giorno da d0 a ultimo (un giorno che manca ripete il precedente) e numero dei giorni fino all'ultimo misurato."""
    F, C, A = [], [], []; n_oss = 0; d = d0; prec = None
    while d <= ultimo:
        v = giorni.get(d) or prec
        F.append(round(v[0], 1)); C.append(round(v[1], 1)); A.append(round(v[2] if v[2] is not None else 12))
        if v[3] == 'O' and d in giorni: n_oss = len(F)
        prec = v; d += dt.timedelta(days=1)
    return F, C, A, n_oss

def scrivi(giorni, mesi, fonte):
    d0 = max(INIZIO, min(giorni)); ultimo = max(giorni)
    F, C, A, n_oss = serie(giorni, d0, ultimo)
    M = [[jd(m[0]), round(m[1], 1), round(m[2], 1)] for m in mesi if m[0] > ultimo]
    out = {'fonte': 'CelesTrak, Space Weather Data (NOAA/SWPC, GFZ, NRCan): ' + fonte, 'aggiornato': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'),
           'jd0': jd(d0), 'osservati': n_oss, 'f107': F, 'f107c81': C, 'ap': A, 'mensili': M,
           'nota': 'f107: flusso solare a 10,7 cm osservato (sfu); f107c81: media su 81 giorni centrata; ap: Ap giornaliero. '
                   'I primi «osservati» giorni sono misure, gli altri previsioni giornaliere; «mensili»: [JD, F10.7, media 81 giorni] previsti.'}
    FILE.write_text(json.dumps(out, separators=(',', ':')), encoding='utf-8')
    print('Scritto', FILE, '-', len(F), 'giorni da', d0, 'a', ultimo, '(osservati', n_oss, '),', len(M), 'mesi previsti')

def scrivi_passato(giorni):
    ultimo = INIZIO - dt.timedelta(days=1)
    mancanti = [d for d in (INIZIO_PASSATO + dt.timedelta(days=k) for k in range((INIZIO - INIZIO_PASSATO).days)) if d not in giorni]
    if INIZIO_PASSATO not in giorni or len(mancanti) > 100: sys.exit('Serie incompleta prima del 2000: %d giorni mancano. File non scritto.' % len(mancanti))
    F, C, A, _ = serie(giorni, INIZIO_PASSATO, ultimo)
    for k in range(1, len(F) - 1):                                # due giorni sbagliati alla fonte (53,5 il 1° marzo 1997, 56,8 il 2 marzo 1998):
        if F[k] < 60: F[k] = round((F[k - 1] + F[k + 1]) / 2, 1)   # il flusso non è mai sceso sotto 64 sfu, si mette la media dei giorni accanto
    FILE_PASSATO.write_text(json.dumps({'fonte': 'CelesTrak, Space Weather Data (NOAA/SWPC, GFZ, NRCan)', 'jd0': jd(INIZIO_PASSATO), 'f107': F, 'f107c81': C, 'ap': A},
                                       separators=(',', ':'), ensure_ascii=False) + '\n', encoding='utf-8')
    print('Scritto', FILE_PASSATO, '-', len(F), 'giorni da', INIZIO_PASSATO, 'a', ultimo, '(', len(mancanti), 'mancanti )')

def leggi(testo):
    return leggi_csv(testo) if testo.lstrip().startswith('DATE') else leggi_txt(testo)

def aggiorna(testi, vecchi, fonte):
    """Unisce i testi (i successivi aggiornano i precedenti) ai giorni già scritti e riscrive il file."""
    giorni, mesi = {}, []
    for testo in testi:
        g, m = leggi(testo)
        oss = max((d for d, v in g.items() if v[3] == 'O'), default=None)
        giorni = {d: v for d, v in giorni.items() if oss is None or d <= oss or v[3] == 'O'}   # le previsioni vecchie lasciano il posto alle misure
        giorni.update(g); mesi = m or mesi
    if len(giorni) < 1000: sys.exit('Dati di meteo spaziale incompleti: file non aggiornato.')
    primo = min(giorni)
    giorni.update({d: v for d, v in vecchi.items() if d < primo})
    if min(giorni) > INIZIO: sys.exit('Mancano gli anni dal %d al %d: file non aggiornato.' % (INIZIO.year, primo.year))
    scrivi(giorni, mesi, fonte)

if __name__ == '__main__':
    if '--passato' in sys.argv:
        scrivi_passato(leggi(pathlib.Path(sys.argv[sys.argv.index('--passato') + 1]).read_text(encoding='utf-8'))[0])
    elif '--file' in sys.argv:
        nomi = sys.argv[sys.argv.index('--file') + 1:]
        aggiorna([pathlib.Path(f).read_text(encoding='utf-8') for f in nomi], {}, ', '.join(pathlib.Path(f).name for f in nomi))
    else:
        vecchi = {}
        for prendi in (lambda: FILE.read_text(encoding='utf-8'), lambda: fonti.scarica(sys.argv[sys.argv.index('--in-linea') + 1].rstrip('/') + '/data/meteo_spaziale.json')):
            try: vecchi = vecchi or gia_scritti(json.loads(prendi()))
            except Exception: pass
        url = URL_RECENTI if vecchi else URL_TUTTO
        aggiorna([fonti.scarica(url)], vecchi, url)
