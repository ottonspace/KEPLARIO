#!/usr/bin/env python3
"""Prove di strumenti/aggiorna_tle.py senza rete.   Uso: python3 strumenti/prove/prova_catalogo.py

1. Epoca degli elementi e unione di due cataloghi: elementi più recenti, numeri da 100 000 in su, limite d'età.
2. Giro completo sul catalogo vero (data/active.txt) quando risponde solo la copia di riserva, che non ha i numeri da 100 000 in su.
3. Giro completo quando CelesTrak risponde: il suo elenco vale così com'è.
4. Catalogo fresco: con --ore, se quello in linea viene da CelesTrak e ha poche ore, non si chiede niente; i lanci si riprendono dal sito in linea.
5. Sito muto: dopo due tentativi a vuoto, agli altri suoi file si chiede una volta sola; un errore HTTP non conta come silenzio.
"""
import datetime, io, json, os, pathlib, sys, tempfile, urllib.error

os.environ['KEPLARIO_CACHE'] = tempfile.mkdtemp()           # la memoria dei siti muti di questa prova, non quella vera
SITO = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(SITO / 'strumenti'))
import aggiorna_tle as T

T.time.sleep = lambda s: None


def sat(numero, nome, epoca, moto=15.5):
    """Tre righe valide per un satellite con il numero in forma di catalogo ('25544', 'A0001') e l'epoca data (anno e giorno)."""
    return '\n'.join([nome, T._con_cifra('1 %sU 20001A   %14s  .00010000  00000+0  18000-3 0  999' % (numero, epoca)),
                      T._con_cifra('2 %s  51.6400 100.0000 0005000  50.0000  30.0000 %11.8f 1000' % (numero, moto))]) + '\n'


def nomi(testo):
    return testo.split('\n')[:-1:3]


# ---- 1. epoca e unione
ADESSO = datetime.datetime(2026, 12, 22, 1, 16)
assert T.epoca(sat('25544', 'ISS', '26356.50000000').split('\n')[1]) == datetime.datetime(2026, 12, 22, 12)
assert T.epoca(sat('00005', 'VANGUARD 1', '58001.00000000').split('\n')[1]) == datetime.datetime(1958, 1, 1)
vecchio = T.controlla(sat('25544', 'ISS vecchia', '26354.00000000') + sat('20580', 'HST recente', '26355.90000000') + sat('40000', 'RIENTRATO', '26355.00000000')
                      + sat('A0001', 'NUOVO', '26355.00000000') + sat('A0002', 'NUOVO FERMO', '26320.00000000'))
nuovo = T.controlla(sat('25544', 'ISS recente', '26355.50000000') + sat('20580', 'HST vecchio', '26355.10000000') + sat('48274', 'TIANHE', '26355.20000000'))
assert vecchio[1:] == (5, 0) and nuovo[1:] == (3, 0)
testo, n, tenuti = T.unisci(nuovo[0], vecchio[0], ADESSO)
assert nomi(testo) == ['ISS recente', 'HST recente', 'TIANHE', 'NUOVO'], nomi(testo)
assert (n, tenuti) == (4, 1) and T.controlla(testo) == (testo, 4, 0)
assert T.unisci(nuovo[0], T.controlla('')[0], ADESSO) == (nuovo[0], 3, 0)
print('1. epoca, elementi più recenti, numeri da 100 000 in su tenuti fino a %d giorni, rientrati tolti: ok' % T.ETA_MASSIMA)


# ---- 2 e 3. giro completo con il catalogo vero
richieste = []


def giro(risposte, prima, opzioni=(), scaricato='2026-01-01T00:00:00Z', fonte='prova', lanci=None):
    """Esegue main() in una cartella finta; risposte: pezzo dell'indirizzo -> testo (assente: il sito non risponde)."""
    richieste.clear()

    def finta(url, tentativi=2):
        richieste.append(url)
        for pezzo, testo in risposte.items():
            if pezzo in url:
                return testo
        raise urllib.error.URLError('timed out')
    def satcat(**k):
        richieste.append('satcat')
        raise RuntimeError('SATCAT finto: non serve')
    vera, argv, vero_satcat, T.scarica, T.fonti.satcat = T.scarica, sys.argv, T.fonti.satcat, finta, satcat
    try:
        with tempfile.TemporaryDirectory() as d:
            dati = pathlib.Path(d)
            (dati / 'active.txt').write_text(prima, encoding='utf-8')
            (dati / 'meta.json').write_text(json.dumps({'updated': scaricato, 'count': len(nomi(prima)), 'source': fonte}), encoding='utf-8')
            if lanci:
                (dati / 'lanci.json').write_text(json.dumps(lanci), encoding='utf-8')
            sys.argv = ['aggiorna_tle.py', '--cartella', d, *opzioni]
            esito = T.main()
            if lanci:
                lanci.update(json.loads((dati / 'lanci.json').read_text(encoding='utf-8')))
            return esito, (dati / 'active.txt').read_text(encoding='utf-8'), json.loads((dati / 'meta.json').read_text(encoding='utf-8'))
    finally:
        T.scarica, sys.argv, T.fonti.satcat = vera, argv, vero_satcat


vero, quanti, _ = T.controlla((SITO / 'data' / 'active.txt').read_text(encoding='utf-8'))
righe = vero.split('\n')
terne = [righe[i:i + 3] for i in range(0, len(righe) - 2, 3)]
ultima = max(T.epoca(t[1]) for t in terne if t[1][2].isalpha())
T.ETA_MASSIMA = (datetime.datetime.now() - ultima).days + 60          # il catalogo nel repository può avere più di 30 giorni
grandi = sum(t[1][2].isalpha() for t in terne)
assert grandi > 1000, grandi
copia = '\n'.join(r for t in terne if not t[1][2].isalpha() for r in t) + '\n'
esito, testo, meta = giro({'tle-mirror': copia}, vero)
assert esito == 0 and sorted(nomi(testo)) == sorted(nomi(vero)) and T.controlla(testo)[1:] == (quanti, 0)
esito, testo, meta = giro({'tle-mirror': copia.replace('ISS (ZARYA)', 'ISS RINOMINATA')}, vero)
assert esito == 0 and meta['count'] == quanti and ('più %d satelliti' % grandi) in meta['source'], meta
assert 'ISS RINOMINATA' in testo and T.controlla(testo)[1:] == (quanti, 0)
print(f'2. solo la copia di riserva: restano tutti i {quanti} satelliti, {grandi} con numero da 100 000 in su: ok')

omm = json.dumps([{'OBJECT_NAME': 'SAT %d' % k, 'OBJECT_ID': '2020-001A', 'NORAD_CAT_ID': k, 'EPOCH': '2026-12-21T12:00:00', 'INCLINATION': 53, 'RA_OF_ASC_NODE': 1,
                   'ECCENTRICITY': 0.001, 'ARG_OF_PERICENTER': 2, 'MEAN_ANOMALY': 3, 'MEAN_MOTION': 15.1} for k in range(90000, 90000 + max(T.MINIMO, quanti))])
esito, testo, meta = giro({'FORMAT=json': omm, 'tle-mirror': copia}, vero)
assert esito == 0 and meta['source'] == 'CelesTrak (OMM in JSON)' and meta['count'] == max(T.MINIMO, quanti) and 'ISS (ZARYA)' not in testo
print('3. CelesTrak risponde: il suo elenco sostituisce tutto il catalogo: ok')

# ---- 4. catalogo fresco: con --ore non si chiede niente a nessuno, e i lanci vengono dal sito in linea
def fa(ore):
    return (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=ore)).strftime('%Y-%m-%dT%H:%M:%SZ')


risposte, celestrak = {'FORMAT=json': omm, 'tle-mirror': copia}, T.FONTI[0][0]
in_linea = {'data/meta.json': json.dumps({'updated': fa(2), 'count': quanti, 'source': celestrak}), 'data/active.txt': vero,
            'data/lanci.json': json.dumps({'updated': fa(2), 'source': 'prova', 'l': {'%d-%03d' % (1990 + k // 100, k % 100): ['2020-01-01', 'X'] for k in range(1500)}})}
vera_linea, T.fonti.in_linea = T.fonti.in_linea, lambda base, nome, *a, **k: in_linea[nome]
try:
    lanci = {'updated': '2026-01-01T00:00:00Z', 'l': {}}
    esito, testo, meta = giro(risposte, vero, ['--in-linea', 'https://esempio.it', '--ore', '6'], lanci=lanci)
    assert esito == 0 and not richieste and testo == vero and meta['source'] == celestrak and len(lanci['l']) == 1500, (esito, richieste, meta, len(lanci['l']))
finally:
    T.fonti.in_linea = vera_linea
for opzioni, scaricato, fonte in ((['--ore', '6'], fa(7), celestrak), (['--ore', '6'], fa(2), T.FONTI[2][0] + ', più 1204 satelliti'), ([], fa(2), celestrak), (['--ore', '6'], '', celestrak)):
    esito, testo, meta = giro(risposte, vero, opzioni, scaricato, fonte)
    assert esito == 0 and richieste[:1] == [T.FONTI[0][1]] and meta['count'] == max(T.MINIMO, quanti), (opzioni, scaricato, fonte, richieste)
print('4. catalogo di due ore fa e --ore 6: nessuna richiesta; se è più vecchio, se viene dalla copia o senza --ore si chiede: ok')

# ---- 5. sito muto
chieste = []


def apri(rich, timeout):
    chieste.append((rich.full_url, timeout))
    if 'muto' in rich.full_url:
        raise TimeoutError('timed out')
    for pezzo, codice in (('rifiuta', 403), ('guasto', 503)):
        if pezzo in rich.full_url:
            raise urllib.error.HTTPError(rich.full_url, codice, 'finto', {}, None)
    return io.BytesIO(b'ok')


T.urllib.request.urlopen = apri
INDIRIZZI = ['https://muto.it/a', 'https://muto.it/b', 'https://rifiuta.it/a', 'https://guasto.it/a']
for url in INDIRIZZI:
    try:
        T.scarica(url)
        raise SystemExit('doveva fallire: ' + url)
    except (TimeoutError, urllib.error.HTTPError):
        pass
assert T.scarica('https://buono.it/a') == 'ok'
assert [sum(u == x for u, _ in chieste) for x in INDIRIZZI] == [2, 1, 1, 2], chieste
assert ('https://muto.it/b', 20) in chieste and [T.fonti.sito_muto(u) for u in INDIRIZZI] == [True, True, False, False]
print('5. sito muto: due tentativi, poi uno solo e breve; un rifiuto (403) non si riprova, un guasto (503) una volta: ok')
print('Tutte le prove del catalogo sono superate.')
