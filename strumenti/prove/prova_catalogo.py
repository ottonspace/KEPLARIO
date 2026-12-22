#!/usr/bin/env python3
"""Prove di strumenti/aggiorna_tle.py senza rete.   Uso: python3 strumenti/prove/prova_catalogo.py

1. Epoca degli elementi e unione di due cataloghi: elementi più recenti, numeri da 100 000 in su, limite d'età.
2. Giro completo sul catalogo vero (data/active.txt) quando risponde solo la copia di riserva, che non ha i numeri da 100 000 in su.
3. Giro completo quando CelesTrak risponde: il suo elenco vale così com'è.
4. Sito muto: dopo tre tentativi a vuoto, agli altri suoi file si chiede una volta sola; un errore HTTP non conta come silenzio.
"""
import datetime, io, json, pathlib, sys, tempfile, urllib.error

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
def giro(risposte, prima):
    """Esegue catalogo() in una cartella finta; risposte: pezzo dell'indirizzo -> testo (assente: il sito non risponde)."""
    def finta(url, tentativi=3):
        for pezzo, testo in risposte.items():
            if pezzo in url:
                return testo
        raise urllib.error.URLError('timed out')
    vera, argv, T.scarica = T.scarica, sys.argv, finta
    try:
        with tempfile.TemporaryDirectory() as d:
            dati = pathlib.Path(d)
            (dati / 'active.txt').write_text(prima, encoding='utf-8')
            (dati / 'meta.json').write_text(json.dumps({'updated': '2026-01-01T00:00:00Z', 'count': len(nomi(prima)), 'source': 'prova'}), encoding='utf-8')
            sys.argv = ['aggiorna_tle.py', '--cartella', d]
            esito = T.catalogo()
            return esito, (dati / 'active.txt').read_text(encoding='utf-8'), json.loads((dati / 'meta.json').read_text(encoding='utf-8'))
    finally:
        T.scarica, sys.argv = vera, argv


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

# ---- 4. sito muto
chieste = []


def apri(rich, timeout):
    chieste.append((rich.full_url, timeout))
    if 'muto' in rich.full_url:
        raise TimeoutError('timed out')
    if 'rifiuta' in rich.full_url:
        raise urllib.error.HTTPError(rich.full_url, 403, 'Forbidden', {}, None)
    return io.BytesIO(b'ok')


T.urllib.request.urlopen = apri
for url in ['https://muto.it/a', 'https://muto.it/b', 'https://rifiuta.it/a', 'https://rifiuta.it/b']:
    try:
        T.scarica(url)
        raise SystemExit('doveva fallire: ' + url)
    except (TimeoutError, urllib.error.HTTPError):
        pass
assert T.scarica('https://buono.it/a') == 'ok'
assert [sum(u == x for u, _ in chieste) for x in ['https://muto.it/a', 'https://muto.it/b', 'https://rifiuta.it/a', 'https://rifiuta.it/b']] == [3, 1, 3, 3], chieste
assert T.MUTI == {'muto.it'} and ('https://muto.it/b', 20) in chieste
print('4. sito muto: tre tentativi, poi uno solo e breve; un errore HTTP si riprova come prima: ok')
print('Tutte le prove del catalogo sono superate.')
