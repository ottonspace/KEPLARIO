#!/usr/bin/env python3
"""Prove di strumenti/scopri_sonde.py senza rete.   Uso: python3 strumenti/prove/prova_scoperta.py

1. L'elenco dei corpi di Horizons si legge bene, anche con i nomi tagliati a 35 caratteri e senza designazione.
2. Un SATCAT di prova con veicoli veri (dicembre 2026) e posizioni di prova: Roman finisce a L2, IMAP, SWFO-L1 e Carruthers
   a L1, MMX attorno al Sole, TESS attorno alla Terra; le sonde già nell'elenco fisso, gli stadi dei razzi, i satelliti
   con TLE e quelli spenti restano fuori; un oggetto che Horizons non conosce va fra i mancanti.
3. aggiorna_sonde.carica_scoperte accetta le voci buone e scarta quelle rotte o doppie.
"""
import csv, io, json, math, pathlib, sys, tempfile

SITO = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(SITO / 'strumenti'))
import aggiorna_sonde as S
import scopri_sonde as D

errori = 0


def controlla(cond, testo):
    global errori
    print(('ok    ' if cond else 'ERRORE ') + testo)
    if not cond:
        errori += 1


# ---- 1. elenco dei corpi
mb = D.leggi_mb((SITO / 'strumenti' / 'prove' / 'dati' / 'horizons_mb.txt').read_text(encoding='utf-8'))
controlla(mb['-211'] == ('Roman Space Telescope', '2026-199A', 'RST Nancy Grace'), 'Roman letto: %r' % (mb.get('-211'),))
controlla(mb['-170'][:2] == ('James Webb Space Telescope', '2021-130A'), 'nome tagliato senza spazio prima della designazione: %r' % (mb.get('-170'),))
controlla(mb['-171'][:2] == ('Carruthers Geocorona Observatory', '2025-215C'), 'nome tagliato a "(s": %r' % (mb.get('-171'),))
controlla(mb['-43'][:2] == ('IMAP', ''), 'veicolo senza designazione: %r' % (mb.get('-43'),))
controlla('-1100533' not in mb and '-937001' not in mb, 'stadi dei razzi e simulazioni esclusi')

# ---- 2. scoperta
CAMPI = 'OBJECT_NAME,OBJECT_ID,NORAD_CAT_ID,OBJECT_TYPE,OPS_STATUS_CODE,OWNER,LAUNCH_DATE,LAUNCH_SITE,DECAY_DATE,PERIOD,INCLINATION,APOGEE,PERIGEE,RCS,DATA_STATUS_CODE,ORBIT_CENTER,ORBIT_TYPE'
RIGHE = '''SOHO,1995-065A,23726,PAY,+,ESA,1995-12-02,AFETR,,,,,,,,EL1,ORB
TERRA,1999-068A,25994,PAY,+,US,1999-12-18,AFWTR,,98.8,98.2,705,703,,,EA,ORB
TESS,2018-038A,43435,PAY,+,US,2018-04-18,AFETR,,20503.95,56.23,364455,119094,,,EA,ORB
MARCO-B,2018-042C,43459,PAY,+,US,2018-05-05,AFWTR,,,,,,,,SU,ORB
JWST,2021-130A,50463,PAY,+,US,2021-12-25,FRGUI,,,,,,,,EL2,ORB
QUEQIAO-2,2024-051A,59276,PAY,+,PRC,2024-03-20,WSC,,,,,,,,MO,ORB
IMAP,2025-215A,65725,PAY,+,US,2025-09-24,AFETR,,,,,,,,SU,ORB
SWFO-L1,2025-215B,65726,PAY,+,US,2025-09-24,AFETR,,,,,,,,SU,ORB
CARRUTHERS,2025-215C,65727,PAY,+,US,2025-09-24,AFETR,,,,,,,,SU,ORB
NGRST,2026-199A,100532,PAY,+,US,2026-08-30,AFETR,,,,,,,,SU,ORB
FALCON HEAVY R/B,2026-199B,100533,R/B,,US,2026-08-30,AFETR,,,,,,,,SU,ORB
MMX,2026-236A,101109,PAY,+,JPN,2026-10-19,TANSC,,,,,,,,SU,ORB
WISE,2009-071A,36119,PAY,D,US,2009-12-14,AFWTR,2024-11-02,,,,,,,EA,IMP'''
satcat = list(csv.DictReader(io.StringIO(CAMPI + '\n' + RIGHE)))
SOLE = [1.45e8, 3.0e7, 1.3e7]
us = [x / math.sqrt(sum(y * y for y in SOLE)) for x in SOLE]
POS = {   # posizione rispetto alla Terra (km, km/s)
    '-211': [-1.45e6 * us[0] + 3e5, -1.45e6 * us[1] - 2e5, -1.45e6 * us[2] + 1e5, 0.1, 0.2, 0.1],     # dietro la Terra: L2
    '-43': [1.5e6 * us[0], 1.5e6 * us[1] + 4e5, 1.5e6 * us[2], 0.05, 0.3, 0.0],                     # verso il Sole: L1
    '-231': [1.48e6 * us[0], 1.48e6 * us[1] - 3e5, 1.48e6 * us[2], 0.0, -0.3, 0.1],
    '-171': [1.52e6 * us[0], 1.52e6 * us[1], 1.52e6 * us[2] + 2e5, 0.0, 0.25, 0.0],
    '-239': [2.0e7, 3.0e7, 1.0e7, 5.0, -3.0, 1.0],                                                      # in crociera verso Marte
    '-95': [2.5e5, 2.0e5, 1.0e5, -0.6, 0.9, 0.3],                                                       # TESS vicino all'apogeo
    '10': SOLE + [0.0, 0.0, 0.0],
}


class ReteFinta:
    def testo(self, url, timeout=0):
        import urllib.parse
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        cmd, centro = q['COMMAND'][0].strip("'"), q['CENTER'][0].strip("'")
        if cmd == '-66':
            return 'No ephemeris for target "MarCO-B (spacecraft)" after A.D. 2019-JAN-05 00:00:00.0000 TDB\n'
        if cmd not in POS:
            return 'Nessun dato per ' + cmd
        x = POS[cmd]
        if centro != '500@399':                                         # lontano da tutti gli altri corpi
            x = [x[0] + 3e8, x[1] + 3e8, x[2], 30.0, 0.0, 0.0]
        nome = {v: k for k, v in []}.get(cmd, mb.get(cmd, ('Sun',))[0])
        riga = '2461384.500000000, A.D. 2026-Dec-10 00:00:00.0000, %s,\n' % ', '.join('%.9E' % v for v in x)
        return 'Target body name: %s (%s)  {source: prova}\n$$SOE\n%s%s$$EOE\n' % (nome, cmd, riga, riga.replace('2461384.500000000', '2461384.541666667'))


schede = json.loads((SITO / 'strumenti' / 'sonde_schede.json').read_text(encoding='utf-8'))
schede = {k: v for k, v in schede.items() if not k.startswith('_')}
sonde, mancanti = D.scopri(satcat, mb, {25994}, ReteFinta(), 2461384.5, schede, {}, log=lambda *a: None)
per = {s['cmd']: s for s in sonde}
controlla(set(per) == {'-211', '-43', '-231', '-171', '-239', '-95'}, 'sonde nuove trovate: %s' % sorted(per))
controlla(per['-211']['id'] == 'ROMAN' and per['-211']['tipo'] == 'L' and per['-211']['punto'] == 2, 'Roman a L2: %s' % {k: per['-211'].get(k) for k in ('id', 'tipo', 'punto')})
controlla(all(per[c]['tipo'] == 'L' and per[c]['punto'] == 1 for c in ('-43', '-231', '-171')), 'IMAP, SWFO-L1 e Carruthers a L1')
controlla(per['-239']['tipo'] == 'kep' and 'c' not in per['-239'], 'MMX attorno al Sole')
controlla(per['-95']['tipo'] == 'kep' and per['-95'].get('c') == 'earth' and per['-95'].get('modello') == ['tess', 'TESS'], 'TESS attorno alla Terra, con il suo modello 3D')
controlla(per['-211']['sito'] == 'AFETR' and per['-239']['sito'] == 'TANSC', 'sito del lancio dal SATCAT')
controlla(per['-211']['info'][2] == '30 ago 2026' and per['-211']['info_en'][1] == '30 Aug 2026', 'data di lancio dal SATCAT, in italiano e in inglese')
controlla(any(m['nome'] == 'QUEQIAO-2' and m['motivo'] == 'non in Horizons' for m in mancanti), 'Queqiao-2 fra i mancanti (Horizons non la segue)')
controlla(any(m['nome'] == 'MARCO-B' for m in mancanti) and '-66' not in per, 'MarCO-B esclusa: Horizons non ha effemeridi dopo il 2019')
controlla('-21' not in per and '-170' not in per, 'SOHO e JWST restano quelle dell\'elenco fisso')
# una voce di prima resta anche se oggi non esce
vecchio = {'sonde': [dict(id='VECCHIA', cmd='-777', tipo='kep', nome='Vecchia', info=['Vecchia', 'NASA', '1 gen 2020', 'Prova.'])]}
sonde2, _ = D.scopri(satcat, mb, {25994}, ReteFinta(), 2461384.5, schede, vecchio, log=lambda *a: None)
controlla(any(s['id'] == 'VECCHIA' for s in sonde2), 'una sonda scoperta prima resta nel file')

# ---- 3. lettura da parte di aggiorna_sonde
with tempfile.TemporaryDirectory() as d:
    f = pathlib.Path(d) / 's.json'
    rotte = [dict(id='JWST', cmd='-999', tipo='L', punto=2, nome='x', info=['a', 'b', 'c', 'd']),      # sigla già usata
             dict(id='DOPPIA', cmd='-170', tipo='L', punto=2, nome='x', info=['a', 'b', 'c', 'd']),     # numero già usato
             dict(id='STRANA', cmd='-998', tipo='fit', c='pluto', nome='x', info=['a', 'b', 'c', 'd']),  # fit attorno a un corpo che la pagina non conosce
             dict(id='CORTA', cmd='-997', tipo='kep', nome='x', info=['a'])]
    f.write_text(json.dumps({'sonde': sonde + rotte}), encoding='utf-8')
    lette = S.carica_scoperte(f)
    controlla(sorted(s['id'] for s in lette) == sorted(s['id'] for s in sonde), 'carica_scoperte tiene le %d buone e scarta le 4 rotte: %s' % (len(sonde), sorted(s['id'] for s in lette)))
    controlla(all(s['scoperta'] for s in lette), 'le voci lette sono marcate come scoperte')
voce = S.con_scheda(dict(id='ROMAN', type='L', point=2), dict(per['-211'], scoperta=True))
controlla(voce['info'][0] == 'Nancy Grace Roman' and voce['info_en'][2].startswith('2.4 m') and voce['site'] == 'AFETR', 'la voce di probes.json porta la scheda e il sito del lancio')

print('Tutto bene.' if not errori else '%d errori.' % errori)
sys.exit(1 if errori else 0)
