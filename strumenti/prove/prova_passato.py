#!/usr/bin/env python3
"""Prove nel browser sul passato.   Uso: python3 strumenti/prove/prova_passato.py [cartella-del-sito] [cartella-schermate]

1. Satelliti con le orbite di allora (data/storici/): ISS, Mir, Hubble e Tiangong-1 stanno dove li mette JPL Horizons in dieci istanti fra il 1987 e il
   2020 (posizioni scritte qui sotto), e la pagina propaga quegli elementi come python-sgp4.
2. Dove quegli elementi non ci sono la pagina lo dice: nei buchi dei dati, e per un satellite di oggi portato indietro oltre il limite della sua quota.
3. Sonde attorno a Luna, Marte, Venere, Giove, Mercurio e, molto in alto, alla Terra (TESS) nel passato: vicino a Horizons entro lo scarto che la pagina dichiara.
4. Attività solare: Ap e F10.7 misurati il 13 marzo 1989 (la tempesta che spense il Québec) e il primo giorno della serie, nel 1957.
5. Campo magnetico nel 1961, 1986 e 1999 contro la libreria ppigrf (IGRF-14).
6. Artemis II: distanza dalla Luna e dalla Terra il 6 aprile 2026, prima del lancio e dopo l'ammaraggio non c'è.
7. I file del passato si scaricano solo quando la data va indietro: aprendo la pagina a oggi non parte nessuna di quelle richieste. In inglese le frasi nuove
   sono in inglese.
Un numero che non è un numero (NaN) o un errore JavaScript fa fallire la prova."""
import datetime, json, math, pathlib, re, sys
import numpy as np, ppigrf
from playwright.sync_api import sync_playwright
from sgp4.api import Satrec, WGS72
from comune import ARGOMENTI_CHROMIUM, TEMPO_MAX_MS, apri, avvia_server, contesto, ferma_server, fine, osserva

SITO = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else '.').resolve()
OUT = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else '/tmp/schermate')
OUT.mkdir(parents=True, exist_ok=True)

# Posizioni da JPL Horizons il 23 e 24 dicembre 2026: [istante UTC in ms, x, y, z in km]; satelliti nella terna TEME, sonde rispetto al corpo in ICRF.
HORIZONS = json.loads('''{"25544":[[994247935816,-240.029,4196.957,5290.961],[1337961533816,3536.492,-2274.44,5304.757],[1590933530816,-1715.517,5078.257,4168.549]],
"16609":[[542354344816,-647.961,5776.151,3389.341],[804430738816,-3960.437,-1740.859,5200.385],[965764735816,6448.318,-1710.268,-927.112]],
"20580":[[755243939816,5019.181,4732.757,942.046],[1242647933816,-6261.591,249.909,-2988.981],[1572746330816,5450.127,4160.968,896.135]],
"37820":[[1371099532816,5535.601,3649.916,1028.448]],
"MRO":[[1211756334816,248.996,2573.792,-2557.855],[1551441530816,546.92,-2537.945,-2575.04]],"LRO":[[1314878333816,1754.765,-71.071,357.021],[1642226330816,-1776.273,-337.509,-269.594]],
"VEX":[[1181080734816,-7459.815,42218.239,-54094.281],[1338951533816,-3576.794,11217.298,2466.803]],"JUNO":[[1563681530816,-8482.267,44277.307,65309.232],[1664444090816,158191.877,-589134.544,-277980.596]],
"BEPI":[[1795589930816,-6759.512,-39067.748,-2817.551],[1796840930816,-2058.185,-12378.913,-877.659]],
"TESS":[[1561982330816,-205432.813,123490.254,-65070.253],[1678856330816,206011.975,219074.507,-115154.848],[1795946330816,-188339.833,-184850.529,-94390.994]]}''')
NOMI = {'25544': 'ISS', '16609': 'Mir', '20580': 'Hubble', '37820': 'Tiangong-1'}
PASSATO = re.compile(r'/data/(storici/(\d+|sonde)|igrf|meteo_passato)\.json')
MESI = 'gen feb mar apr mag giu lug ago set ott nov dic'.split()


def ms(*q):
    return int(datetime.datetime(*q, tzinfo=datetime.timezone.utc).timestamp() * 1000)


def jd(m):
    return m / 864e5 + 2440587.5


def sgp4(riga, quando):
    """Posizione TEME (km) dagli elementi di una riga di data/storici, con python-sgp4."""
    s, g = Satrec(), math.radians
    s.sgp4init(WGS72, 'i', 1, riga[1] + 2400000 - 2433281.5, riga[8], 0.0, 0.0, riga[3], g(riga[6]), g(riga[4]), g(riga[7]), riga[2] * 2 * math.pi / 1440, g(riga[5]))
    e, r, _ = s.sgp4(math.floor(quando) + 0.5, quando - math.floor(quando) - 0.5)
    assert e == 0, e
    return r


porta, server = avvia_server(SITO, 8796)
URL = 'http://localhost:%d/' % porta
R, err = {}, []
VAI = '''async ([quando, attesa]) => { atlante.setTime(quando);
  const pronto = new Function('return ' + attesa), t = Date.now(); while (!pronto() && Date.now() - t < 60000) await new Promise(f => setTimeout(f, 50));
  if (!pronto()) throw new Error('mai pronto: ' + attesa); atlante.setTime(quando); await new Promise(f => requestAnimationFrame(() => requestAnimationFrame(f))); }'''
TESTO = '() => document.getElementById("detail").innerText'

try:
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=ARGOMENTI_CHROMIUM)
        ctx = contesto(br, URL, viewport={'width': 1440, 'height': 900}, locale='it-IT')
        ctx.set_default_timeout(TEMPO_MAX_MS)
        chieste = []
        pg = ctx.new_page()
        pg.on('request', lambda r: chieste.append(r.url) if PASSATO.search(r.url) else None)
        osserva(pg, URL, err)
        apri(pg, URL)
        ev = pg.evaluate
        pg.wait_for_function('atlante.sats.length > 20000 && atlante.trj.TRJ.ids')
        ev('atlante.setRate && atlante.setRate(0)')

        # ---- 7. oggi non serve niente del passato
        pg.wait_for_timeout(1500)
        assert not chieste, ('aprendo la pagina a oggi', chieste)

        # ---- 1. le orbite di allora
        peggio, contro = 0.0, 0.0
        for norad in ('25544', '16609', '20580', '37820'):
            doc = json.loads((SITO / 'data' / 'storici' / (norad + '.json')).read_text(encoding='utf-8'))
            ev('n => atlante.select(n)', int(norad))
            for quando, *r in HORIZONS[norad]:
                ev(VAI, [quando, 'atlante.STC.ix && atlante.STC.by[%s] && atlante.STC.by[%s].el' % (norad, norad)])
                p = ev('''([n, jd]) => { const s = atlante.sats.find(q => q.norad === n), v = atlante.satPv(s, jd); return [v.position.x, v.position.y, v.position.z, atlante.satInd(s, jd)]; }''', [int(norad), jd(quando)])
                assert p[3] is False, (norad, quando, 'segnata come indicativa')
                d = math.dist(p[:3], r)
                assert d <= max(25, doc['scarto'][1]), '%s: a %.0f km da Horizons' % (NOMI[norad], d)
                riga = [q for q in doc['el'] if q[0] + 2400000 <= jd(quando)][-1]
                k = math.dist(p[:3], sgp4(riga, jd(quando)))
                assert k < 0.05, '%s: a %.3f km da python-sgp4 con gli stessi elementi' % (NOMI[norad], k)
                peggio, contro = max(peggio, d), max(contro, k)
        R['1. posizioni di allora contro Horizons'] = '10 istanti fra il 1987 e il 2020, al massimo %.1f km; dagli stessi elementi, a %.4f km da python-sgp4' % (peggio, contro)
        ev(VAI, [HORIZONS['16609'][1][0], 'true'])
        ev('atlante.select(16609)')
        ev('atlante.setTab("dati")')
        pg.wait_for_timeout(900)
        t = ev(TESTO)
        assert 'Horizons' in t and 'indicativa' not in t.lower(), t[:600]
        ev('atlante.setTab("stato")')
        pg.wait_for_timeout(900)
        t = ev(TESTO)
        assert 'Latitudine' in t and 'indicativa' not in t.lower(), t[:600]
        pg.screenshot(path=str(OUT / 'passato-mir-1995.png'))

        # ---- 2. dove non si sa, lo dice
        vuoti = json.loads((SITO / 'data' / 'storici' / '16609.json').read_text(encoding='utf-8'))['vuoti']
        a, b = max(vuoti, key=lambda v: v[1] - v[0])
        dentro = ev('jd => atlante.satInd(atlante.sats.find(q => q.norad === 16609), jd)', (a + b) / 2 + 2400000)
        assert dentro is True, ('buco dei dati di Mir', a, b)
        lontano = ev('''() => { const o = [], ora = Date.now() / 864e5 + 2440587.5; for (const s of atlante.sats) if (!s.hist && !atlante.STC.ix[s.norad] && s.rec && Math.abs(s.rec.jdsatepoch - ora) < 5) {
            const lim = s.hp < 500 ? 45 : s.hp < 700 ? 90 : s.hp < 1000 ? 180 : 365; o.push(atlante.satInd(s, s.rec.jdsatepoch - lim + 1) === false && atlante.satInd(s, s.rec.jdsatepoch - lim - 1) === true); } return [o.length, o.filter(x => !x).length]; }''')
        assert lontano[0] > 5000 and lontano[1] == 0, lontano
        R['2. dove la posizione è solo indicativa'] = 'nei buchi dei dati, e oltre 45, 90, 180 o 365 giorni dagli elementi secondo la quota (%d satelliti)' % lontano[0]

        # ---- 3. sonde attorno agli altri corpi
        doc = json.loads((SITO / 'data' / 'storici' / 'sonde.json').read_text(encoding='utf-8'))['sonde']
        righe = []
        for sigla, corpo in (('MRO', 'mars'), ('LRO', 'moon'), ('VEX', 'venus'), ('JUNO', 'jupiter'), ('BEPI', 'mercury'), ('TESS', 'earth')):
            for quando, *r in HORIZONS[sigla]:
                ev(VAI, [quando, 'atlante.trj.realAt(atlante.probes.find(p=>p.id==="JUNO"),2458000)' if sigla == 'JUNO' else 'atlante.MED.by'])
                ev('id => atlante.probe(id)', sigla)
                c, p = ev('([id, jd]) => { const o = [0, 0, 0], p = atlante.probes.find(q => q.id === id); return [atlante.trj.probeRel(p, jd, o), o]; }', [sigla, jd(quando)])
                lim = 1.5e-4 * math.hypot(*r) if sigla == 'JUNO' else 2 * doc[sigla]['scarto_km'][1]        # il percorso di Juno sta entro un decimillesimo della distanza
                assert c == corpo and math.dist(p, r) <= lim, '%s attorno a %s: a %.0f km da Horizons' % (sigla, c, math.dist(p, r))
                righe.append('%s %.0f km' % (sigla, math.dist(p, r)))
            ev('atlante.setTab("stato")')
            pg.wait_for_timeout(500)
            t = ev(TESTO)
            assert ('99 istanti su 100' in t) == (sigla != 'JUNO') and 'indicativa' not in t.lower(), (sigla, t[:500])
        R['3. sonde nel passato contro Horizons'] = ', '.join(righe)

        # ---- 4. attività solare
        ev(VAI, [ms(1989, 3, 13, 12), 'atlante.swAt(2447599).ap > 200'])
        s = ev('atlante.swAt(2447599)')
        assert s['ap'] == 246 and s['kind'] == 'misurati' and 200 < s['f107'] < 300, s
        p = ev('atlante.swAt(2436114.5)')
        assert p['kind'] == 'misurati' and p['f107'] > 150, p
        q = ev('atlante.swAt(2451545)')
        assert q['kind'] == 'misurati' and 100 < q['f107'] < 180, q
        R['4. attività solare'] = '13 marzo 1989: Ap %d, F10.7 %.0f; ottobre 1957: F10.7 %.0f' % (s['ap'], s['f107'], p['f107'])

        # ---- 5. campo magnetico
        scarto = 0.0
        for anno, mese, giorno in ((1961, 4, 12), (1986, 2, 20), (1999, 12, 1)):
            quando = ms(anno, mese, giorno)
            ev(VAI, [quando, '(atlante.bField([6778,0,0],0,%r,[0,0,0]),atlante.IGH)' % jd(quando)])
            for r, colat, lon in ((6778.0, 38.2, 51.0), (7378.0, 90.0, -45.0), (42164.0, 97.0, 120.0)):
                t, f = math.radians(colat), math.radians(lon)
                x = [r * math.sin(t) * math.cos(f), r * math.sin(t) * math.sin(f), r * math.cos(t)]
                pag = np.array(ev('([x, j]) => atlante.bField(x, 0, j, [0, 0, 0])', [x, jd(quando)]))
                Br, Bt, Bp = [float(np.ravel(v)[0]) for v in ppigrf.igrf_gc(r, colat, lon, datetime.datetime(anno, mese, giorno))]
                mio = np.array([Br * math.sin(t) * math.cos(f) + Bt * math.cos(t) * math.cos(f) - Bp * math.sin(f), Br * math.sin(t) * math.sin(f) + Bt * math.cos(t) * math.sin(f) + Bp * math.cos(f),
                                Br * math.cos(t) - Bt * math.sin(t)]) * 1e-9
                scarto = max(scarto, float(np.linalg.norm(pag - mio) / np.linalg.norm(mio)))
        assert scarto < 3e-4, scarto
        R['5. campo magnetico contro ppigrf'] = '1961, 1986 e 1999, tre punti ciascuno: scarto massimo %.1e' % scarto

        # ---- 6. Artemis II
        vivo = '() => { const p = atlante.probes.find(q => q.id === "ARTEMIS2"); return [p.dead, p.c]; }'
        ev(VAI, [ms(2026, 3, 20), 'true'])
        assert ev(vivo)[0] is True
        quando = ms(2026, 4, 6, 23, 1)
        ev(VAI, [quando, 'atlante.trj.realAt(atlante.probes.find(p=>p.id==="ARTEMIS2"),2461137.4)'])
        assert ev(vivo)[0] is False
        ev('atlante.probe("ARTEMIS2")')
        terra, luna = ev('''jd => { const o = [0, 0, 0], p = atlante.probes.find(q => q.id === "ARTEMIS2"), c = atlante.trj.probeRel(p, jd, o), g = Astronomy.GeoMoon(Astronomy.MakeTime(jd - 2451545)), u = 149597870.7;
            return [Math.hypot(...o), Math.hypot(o[0] - g.x * u, o[1] - g.y * u, o[2] - g.z * u)]; }''', jd(quando))
        assert abs(terra - 413146) < 60 and abs(luna - 8282) < 60, (terra, luna)
        for scheda in ('stato', 'orbita', 'percorso', 'dati'):
            ev('t => atlante.setTab(t)', scheda)
            pg.wait_for_timeout(500)
            t = ev(TESTO)
            assert 'NaN' not in t and 'undefined' not in t and len(t) > 200, (scheda, t[:300])
        ev('atlante.setTab("percorso")')
        pg.wait_for_timeout(1500)
        assert 'ritorno libero' in ev(TESTO)
        pg.screenshot(path=str(OUT / 'passato-artemis2.png'))
        ev(VAI, [ms(2026, 4, 12), 'true'])
        assert ev(vivo)[0] is True
        R['6. Artemis II'] = 'il 6 aprile 2026 alle 23:01 UTC a %.0f km dal centro della Luna e a %.0f km da quello della Terra; non c\'è prima del lancio e dopo l\'ammaraggio' % (luna, terra)
        ctx.close()

        # ---- 7. in inglese, su un telefono
        ctx = contesto(br, URL, viewport={'width': 390, 'height': 844}, locale='en-GB', is_mobile=True, has_touch=True)
        pg = osserva(ctx.new_page(), URL, err)
        apri(pg, URL, 'en')
        ev = pg.evaluate
        pg.wait_for_function('atlante.sats.length > 20000 && atlante.trj.TRJ.ids')
        ev(VAI, [HORIZONS['16609'][1][0], 'atlante.STC.ix && atlante.MED.by'])
        ev('atlante.select(16609)')
        ev(VAI, [HORIZONS['16609'][1][0], 'atlante.STC.by[16609] && atlante.STC.by[16609].el'])
        frasi = []
        for chi, scheda in (('atlante.select(16609)', 'dati'), ('atlante.probe("MRO")', 'stato'), ('atlante.probe("MRO")', 'dati')):
            if 'MRO' in chi:
                ev(VAI, [HORIZONS['MRO'][0][0], 'atlante.MED.by'])
            ev(chi)
            ev('t => atlante.setTab(t)', scheda)
            pg.wait_for_timeout(700)
            frasi.append(ev('() => document.getElementById("detail").textContent'))
        tutto = ' '.join(frasi)
        assert 'Horizons' in tutto and 'NaN' not in tutto and not re.search(r'\b(posizione|elementi|scarto|istanti|satellite è|dell\'istante|giorni)\b', tutto, re.I), re.findall(r'.{40}\b(?:posizione|elementi|scarto|istanti|giorni)\b.{40}', tutto)[:4]
        pg.screenshot(path=str(OUT / 'passato-inglese-telefono.png'))
        R['7. file del passato solo quando servono, frasi in inglese'] = 'ok'
        ctx.close()
        br.close()
finally:
    ferma_server(server)

fine(R, err)
