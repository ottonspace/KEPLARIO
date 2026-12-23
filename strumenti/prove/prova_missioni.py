#!/usr/bin/env python3
"""Prove di strumenti/aggiorna_missioni.py senza rete.   Uso: python3 strumenti/prove/prova_missioni.py

1. Numeri di catalogo Alpha-5 e lettura di active.txt e dei CSV di CelesTrak.
2. Tabelle dei nomi: radar, ottica e famiglie miste (negativi).
3. Regole di priorità tra le categorie.
4. Formato del file e riporto dei gruppi mancanti.
5. Controlli: il file nuovo non sostituisce quello vecchio se non è valido.
6. Giro completo con una cartella finta: scrittura compatta, gruppo fermo dopo un errore HTTP, file recente.
"""
import json, pathlib, sys, tempfile

SITO = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(SITO / 'strumenti'))
import aggiorna_missioni as M

M.PAUSA = 0


def csv_gruppo(righe):
    return 'OBJECT_NAME,OBJECT_ID,NORAD_CAT_ID\n' + ''.join('%s,2020-001A,%d\n' % (n, i) for i, n in righe)


# ---- 1. Alpha-5 e lettura dei file
assert M.decodifica_norad('25544') == 25544
assert M.decodifica_norad('00900') == 900
assert M.decodifica_norad('A0000') == 100000
assert M.decodifica_norad('A0001') == 100001
assert M.decodifica_norad('H9999') == 179999           # H = 17
assert M.decodifica_norad('J0000') == 180000           # la I è saltata: J = 18
assert M.decodifica_norad('N0123') == 220123
assert M.decodifica_norad('P0000') == 230000           # la O è saltata: P = 23
assert M.decodifica_norad('Z9999') == 339999
TLE = ('ISS (ZARYA)\n1 25544U 98067A   26334.50000000  .00010000  00000+0  18000-3 0  9990\n2 25544  51.6400 100.0000 0005000  50.0000  30.0000 15.50000000 10000\n'
       'NUOVO SAT\n1 A0001U 26160A   26333.93492496  .00011993  00000+0  41021-3 0  9992\n2 A0001  53.0000 100.0000 0005000  50.0000  30.0000 15.50000000 10000\n')
assert M.leggi_catalogo(TLE) == {25544: 'ISS (ZARYA)', 100001: 'NUOVO SAT'}
assert M.leggi_gruppo(csv_gruppo([(100001, 'NUOVO SAT'), (25544, 'ISS (ZARYA)')])) == {100001: 'NUOVO SAT', 25544: 'ISS (ZARYA)'}
assert M.leggi_gruppo('<html>errore</html>') == {}
print('1. Alpha-5 (A0000 = 100000, la I e la O saltate), lettura di active.txt e dei CSV: ok')

# ---- 2. Tabelle dei nomi
RADAR = ['SENTINEL-1A', 'SENTINEL-1C', 'ICEYE-X2', 'ICEYE-X109', 'COSMO-SKYMED 3', 'CSG-1', 'CAPELLA-14 (ACADIA-4)', 'UMBRA-07', 'TERRASAR-X',
         'TANDEM-X', 'PAZ', 'RADARSAT-2', 'RCM-1', 'SAOCOM 1B', 'ALOS-2', 'ALOS-4 (DAICHI-4)', 'NISAR', 'ARIRANG-5 (KOMPSAT-5)', 'KOMPSAT-6',
         'RISAT-2BR1', 'EOS-4', 'NOVASAR 1', 'STRIX-3', 'QPS-SAR-10 (WADATSUMI-I)', 'BIOMASS', 'ASNARO-2', 'LUDI TANCE 1-01A (L-SAR 01A)']
OTTICA = ['SENTINEL-2A', 'SENTINEL-2B', 'LANDSAT 9', 'LANDSAT 8', 'WORLDVIEW-3 (WV-3)', 'LEGION 2', 'PLEIADES 1A', 'PLEIADES NEO 3', 'SPOT 6',
          'FLOCK 4BE-18', 'SKYSAT-C5', 'PELICAN-2', 'TANAGER-1', 'JILIN-1 GAOFEN 03D08', 'JILIN GAOFEN OBJECT A', 'SUPERVIEW NEO-1 01',
          'ARIRANG-3 (KOMPSAT-3)', 'KOMPSAT-3A', 'KOMPSAT-7', 'CARTOSAT-3', 'PRISMA', 'DEIMOS-2', 'ASNARO', 'CBERS 4A', 'NUSAT-26 (M SOMERVILLE)']
MISTE = ['SENTINEL-3A', 'SENTINEL-5P', 'SENTINEL-6A', 'GAOFEN-3', 'GAOFEN-1', 'GAOFEN-12 01', 'YAOGAN-30 01', 'HUANJING 1A (HJ-1A)', 'TIANHUI 2-01A',
         'TERRA', 'AQUA', 'ISS (ZARYA)', 'STARLINK-1007', 'COSMOS 2251', 'GEO-KOMPSAT-2A', 'ICESAT-2', 'HAWK-A', 'SENTINEL-1', 'XSENTINEL-1A', 'MYICEYE-X2']
for n in RADAR:
    assert M.categoria_da_nome(n) == 'radar', n
for n in OTTICA:
    assert M.categoria_da_nome(n) == 'ottica', n
for n in MISTE:
    assert M.categoria_da_nome(n) is None, n
assert M.categoria_da_nome('KOMPSAT-5') == 'radar' and M.categoria_da_nome('KOMPSAT-2') == 'ottica'
assert M.categoria_da_nome('KOMPSAT-50') is None and M.categoria_da_nome('ALOS-3') is None and M.categoria_da_nome('ALOS') is None
assert all(c.strip() for _, c in M.TABELLA_RADAR + M.TABELLA_OTTICA)       # ogni voce ha il suo commento su operatore e sensore
print('2. Tabelle dei nomi: %d radar, %d ottica; SENTINEL-3, GAOFEN, YAOGAN e simili restano fuori: ok' % (len(M.TABELLA_RADAR), len(M.TABELLA_OTTICA)))

# ---- 3. Priorità
catalogo = {1: 'ISS (ZARYA)', 2: 'STARLINK-1', 3: 'SENTINEL-1A', 4: 'FLOCK 4BE-1', 5: 'GAOFEN-1', 6: 'USA 100', 7: 'TDRS 13', 8: 'HST', 9: 'GPS BIIR-2',
            10: 'METEOSAT-12', 11: 'SENTINEL-3A', 12: 'ICEYE-X2', 13: 'ANTENNA ROTA', 14: 'TOY-SAT', 15: 'NOAA 20', 100001: 'FLOCK 4Z-1', 339999: 'SAR-LUPE 2'}
gruppi = {
    'stations': {1: 'ISS (ZARYA)'},
    'starlink': {2: 'STARLINK-1', 1: 'ISS (ZARYA)'},                   # 1 sta in due gruppi: vince stazioni
    'resource': {3: 'SENTINEL-1A', 4: 'FLOCK 4BE-1', 5: 'GAOFEN-1', 11: 'SENTINEL-3A', 12: 'ICEYE-X2', 100001: 'FLOCK 4Z-1', 99: 'NON ATTIVO'},
    'military': {6: 'USA 100', 5: 'GAOFEN-1'},                       # 5 sta in eo e mil: vince eo
    'tdrss': {7: 'TDRS 13', 8: 'HST', 15: 'NOAA 20'},                 # solo i veri TDRS contano come com
    'science': {8: 'HST'},
    'sarsat': {9: 'GPS BIIR-2', 10: 'METEOSAT-12', 13: 'ANTENNA ROTA'},
    'gps-ops': {9: 'GPS BIIR-2'},
    'weather': {10: 'METEOSAT-12', 11: 'SENTINEL-3A', 15: 'NOAA 20', 12: 'ICEYE-X2'},     # ICEYE nel gruppo meteo (caso finto): meteo vince sul radar
    'radar': {14: 'TOY-SAT'},                                         # gruppo "Radar Calibration": altro
    'sar': {3: 'SENTINEL-1A'},
}
c = M.classifica(catalogo, gruppi)
atteso = {1: 'stazioni', 2: 'com', 3: 'radar', 4: 'ottica', 5: 'eo', 6: 'mil', 7: 'com', 8: 'scienza', 9: 'nav', 10: 'meteo', 11: 'meteo', 12: 'meteo',
          13: 'altro', 14: 'altro', 15: 'meteo', 100001: 'ottica', 339999: 'radar'}
assert c == atteso, {k: (c.get(k), v) for k, v in atteso.items() if c.get(k) != v}
assert 99 not in c                                                    # fuori dal catalogo attivo: non conta
# senza il gruppo meteo, ICEYE e SENTINEL-1 restano radar e SENTINEL-3A passa a eo (se sta in resource)
senza = dict(gruppi); del senza['weather']
c2 = M.classifica(catalogo, senza)
assert c2[12] == 'radar' and c2[11] == 'eo' and c2[5] == 'eo' and 15 not in c2 and c2[10] == 'altro'
# il nome della tabella vale anche per chi non sta in nessun gruppo, ma non scavalca stazioni, nav e meteo
assert M.classifica({20: 'ICEYE-X9', 21: 'LANDSAT 9'}, {}) == {20: 'radar', 21: 'ottica'}
assert M.classifica({22: 'SENTINEL-2A'}, {'gnss': {22: 'SENTINEL-2A'}}) == {22: 'nav'}
assert M.classifica({22: 'SENTINEL-2A'}, {'stations': {22: 'SENTINEL-2A'}}) == {22: 'stazioni'}
assert M.PRIORITA == ['stazioni', 'nav', 'meteo', 'radar', 'ottica', 'eo', 'scienza', 'mil', 'com', 'tec', 'altro']
print('3. Priorità stazioni > nav > meteo > radar > ottica > eo > scienza > mil > com > tec > altro; tdrss solo per i TDRS: ok')

# ---- 4. Formato e riporto
doc, riportati = M.costruisci(catalogo, gruppi, [], None, '2026-12-04T05:00:00Z')
assert list(doc) == ['versione', 'aggiornato', 'fonte', 'gruppi_mancanti', 'norad'] and doc['versione'] == 1
assert doc['fonte'] == 'CelesTrak, gruppi GP per scopo; ottica e radar dai nomi delle costellazioni'
assert list(doc['norad']) == ['stazioni', 'com', 'nav', 'meteo', 'ottica', 'radar', 'eo', 'scienza', 'tec', 'mil', 'altro']
assert doc['norad']['radar'] == [3, 339999] and doc['norad']['ottica'] == [4, 100001] and doc['norad']['tec'] == []
assert all(type(n) is int for v in doc['norad'].values() for n in v)
tutti = [n for v in doc['norad'].values() for n in v]
assert len(tutti) == len(set(tutti)) == len(c) and riportati == 0
# gruppo mancante: i satelliti della stessa categoria del file precedente restano, se sono ancora attivi e non classificati altrove
prec = {'versione': 1, 'aggiornato': '2026-12-03T05:00:00Z', 'norad': {k: [] for k in doc['norad']}}
prec['norad']['eo'] = [16, 17, 5]            # 16 è ancora attivo, 17 non è più nel catalogo, 5 è già classificato
prec['norad']['com'] = [18]
cat2 = dict(catalogo); cat2[16] = 'SAT-VECCHIO'; cat2[18] = 'SAT-COM'
parziale = {k: v for k, v in gruppi.items() if k != 'resource'}
doc2, rip = M.costruisci(cat2, parziale, ['resource'], prec, '2026-12-04T05:00:00Z')
assert doc2['gruppi_mancanti'] == ['resource'] and rip == 1 and 16 in doc2['norad']['eo'] and 17 not in sum(doc2['norad'].values(), [])
assert 18 not in sum(doc2['norad'].values(), [])    # com non era tra i gruppi mancanti: niente riporto
print('4. Formato del file e riporto dei gruppi mancanti: ok')

# ---- 5. Controlli
def doc_con(n, mancanti=()):
    liste = {k: [] for k in M.ORDINE_FILE}
    liste['com'] = list(range(1, n + 1))
    return {'versione': 1, 'aggiornato': '2026-12-04T05:00:00Z', 'fonte': M.FONTE, 'gruppi_mancanti': list(mancanti), 'norad': liste}

assert M.controlla(doc_con(M.MINIMO_CLASSIFICATI)) == []
assert M.controlla(doc_con(M.MINIMO_CLASSIFICATI - 1))                                  # troppo pochi
assert M.controlla(doc_con(M.MINIMO_CLASSIFICATI, ['a', 'b', 'c', 'd', 'e']))           # troppi gruppi mancanti
assert M.controlla(doc_con(M.MINIMO_CLASSIFICATI, ['a', 'b', 'c', 'd'])) == []          # pochi mancanti: va bene
assert M.controlla(doc_con(M.MINIMO_CLASSIFICATI + 100), doc_con(M.MINIMO_CLASSIFICATI * 4))   # sotto il 60 % del file precedente
assert M.controlla(doc_con(M.MINIMO_CLASSIFICATI * 3), doc_con(M.MINIMO_CLASSIFICATI * 4)) == []
d = doc_con(M.MINIMO_CLASSIFICATI); d['norad']['mil'] = [5]; assert M.controlla(d)      # numero ripetuto tra due categorie
d = doc_con(M.MINIMO_CLASSIFICATI); d['norad']['com'][0], d['norad']['com'][1] = 2, 1; assert M.controlla(d)   # lista non ordinata
d = doc_con(M.MINIMO_CLASSIFICATI); d['norad']['com'][0] = '1'; assert M.controlla(d)   # non intero
d = doc_con(M.MINIMO_CLASSIFICATI); del d['norad']['altro']; assert M.controlla(d)      # categoria mancante
assert M.controlla({'versione': 2})
print('5. Controlli (minimo, mancanti, duplicati, ordine, tipi, categorie): ok')

# ---- 6. Giro completo con cartelle finte
M.MINIMO_CLASSIFICATI = 1000
with tempfile.TemporaryDirectory() as tmp:
    tmp = pathlib.Path(tmp)
    dati, cache = tmp / 'data', tmp / 'cache'
    dati.mkdir(); cache.mkdir()
    righe = []
    for i in range(1, 1301):                                     # 1300 satelliti finti: lo strumento ne vuole almeno 1000
        nome = 'STARLINK-%d' % i if i <= 1200 else ('ICEYE-X%d' % i if i <= 1250 else 'SAT-%d' % i)
        a5 = '%05d' % i
        righe.append('%s\n1 %sU 26001A   26334.50000000  .00010000  00000+0  18000-3 0  9990\n2 %s  51.6400 100.0000 0005000  50.0000  30.0000 15.50000000 10000\n' % (nome, a5, a5))
    (dati / 'active.txt').write_text(''.join(righe), encoding='utf-8')
    for g, _, _ in M.GRUPPI:
        membri = [(i, 'STARLINK-%d' % i) for i in range(1, 1201)] if g == 'starlink' else [(1251, 'SAT-1251')] if g == 'sbas' else [(1252, 'SAT-1252')]
        (cache / (g + '.csv')).write_text(csv_gruppo(membri), encoding='utf-8')

    # a) tutto va bene: file compatto, ordine delle chiavi, ogni NORAD una volta
    assert M.main(['--cartella', str(dati), '--cache', str(cache)]) == 0
    testo = (dati / 'missioni.json').read_text(encoding='utf-8')
    out = json.loads(testo)
    assert testo == json.dumps(out, ensure_ascii=False, separators=(',', ':')) + '\n'      # compatto: una riga, nessuno spazio di formattazione
    assert testo.startswith('{"versione":1,"aggiornato":"') and '"gruppi_mancanti":[]' in testo
    assert out['gruppi_mancanti'] == [] and len(out['norad']['com']) == 1200 and out['norad']['radar'] == list(range(1201, 1251))
    assert out['norad']['nav'] == [1251] and out['norad']['stazioni'] == [1252]          # 1252 sta in molti gruppi: vince stazioni
    assert M.controlla(out) == []
    vecchio = testo

    # b) CelesTrak risponde 403: ci si ferma alla prima richiesta, il file vecchio resta com'è (troppi gruppi mancanti)
    chiamate = []
    def scarica_403(url, *a, **k):
        chiamate.append(url)
        raise M.ErroreHttp(403)
    originale = M.scarica
    M.scarica = scarica_403
    try:
        assert M.main(['--cartella', str(dati), '--cache', str(tmp / 'cache-vuota')]) == 1
    finally:
        M.scarica = originale
    assert len(chiamate) == 1, chiamate                                  # nessuna seconda richiesta dopo l'errore
    assert (dati / 'missioni.json').read_text(encoding='utf-8') == vecchio

    # c) solo gli ultimi due gruppi non si scaricano: il file si scrive, i gruppi sono elencati e i loro satelliti riportati
    fallisce = {'argos', 'radar'}
    def scarica_parziale(url, *a, **k):
        g = url.split('GROUP=')[1].split('&')[0]
        if g in fallisce:
            raise ValueError('timeout')
        return csv_gruppo([(i, 'STARLINK-%d' % i) for i in range(1, 1201)] if g == 'starlink' else [(1252, 'SAT-1252')])
    M.scarica = scarica_parziale
    try:
        assert M.main(['--cartella', str(dati), '--forza']) == 0
    finally:
        M.scarica = originale
    out2 = json.loads((dati / 'missioni.json').read_text(encoding='utf-8'))
    assert out2['gruppi_mancanti'] == ['argos', 'radar'] and M.controlla(out2) == [] and len(out2['norad']['com']) == 1200

    # d) file più giovane di 2 ore, o --solo-ripresa anche con un file vecchio: nessuna richiesta
    recente = (dati / 'missioni.json').read_text(encoding='utf-8')
    M.scarica = lambda *a, **k: (_ for _ in ()).throw(AssertionError('richiesta inutile'))
    try:
        assert M.main(['--cartella', str(dati)]) == 0
        (dati / 'missioni.json').write_text(recente.replace(out2['aggiornato'], '2026-01-01T00:00:00Z'), encoding='utf-8')
        assert M.main(['--cartella', str(dati), '--solo-ripresa']) == 0
    finally:
        M.scarica = originale

    # d2) CelesTrak muto: dopo due gruppi senza risposta si smette (con un'attesa piena per ogni gruppo passerebbero ore), il file resta com'è
    muti = []
    def scarica_muto(url, *a, **k):
        muti.append(url)
        raise TimeoutError('timed out')
    vecchio2 = (dati / 'missioni.json').read_text(encoding='utf-8')
    M.scarica = scarica_muto
    try:
        assert M.main(['--cartella', str(dati)]) == 1
        assert len(muti) == M.MUTI_DI_FILA, len(muti)
        # a tempo scaduto non si chiede più nulla
        muti.clear()
        assert M.main(['--cartella', str(dati), '--minuti', '-1']) == 1 and not muti
    finally:
        M.scarica = originale
    assert (dati / 'missioni.json').read_text(encoding='utf-8') == vecchio2
    (dati / 'missioni.json').write_text(recente, encoding='utf-8')

    # e) --prova non scrive nulla
    prima = (dati / 'missioni.json').read_bytes()
    (dati / 'missioni.json').unlink()
    assert M.main(['--cartella', str(dati), '--cache', str(cache), '--prova']) == 0
    assert not (dati / 'missioni.json').exists()
    (dati / 'missioni.json').write_bytes(prima)

    # f) senza catalogo: errore chiaro
    (dati / 'active.txt').unlink()
    assert M.main(['--cartella', str(dati), '--cache', str(cache)]) == 1
print('6. Giro completo: file compatto, stop dopo il 403 o due silenzi con file vecchio intatto, gruppi mancanti riportati, file recente, --solo-ripresa, --prova: ok')
print('Tutte le prove passate.')
