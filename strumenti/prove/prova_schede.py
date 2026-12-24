#!/usr/bin/env python3
"""Prove nel browser sulle schede.   Uso: python3 strumenti/prove/prova_schede.py [cartella-del-sito] [cartella-schermate]

1. Ogni sonda in ogni scheda, a sei date dal 1969 a fra tre anni: nessuna eccezione, nessun numero che non è un numero, nessuna data impossibile.
   (Il 24 dicembre 2026 la scheda «Fonte» di MAVEN si fermava con un errore in ogni data dal 2014 al 2026, e nessuna prova apriva proprio quella.)
2. Lo stesso per un campione di satelliti: in servizio, spenti e rientrati, di ogni quota e di ogni decennio.
3. Orbiter di Luna e Marte attorno a oggi: la pagina li mette dove dicono gli elementi a pezzi di data/probes.json, la scheda dichiara lo scarto misurato
   contro JPL Horizons, e oltre l'ultimo pezzo avverte che la posizione è indicativa.
Tre pagine lavorano insieme, una in inglese. Un errore JavaScript o un testo rotto fa fallire la prova."""
import datetime, json, math, pathlib, random, sys, time
from playwright.sync_api import sync_playwright
from comune import ARGOMENTI_CHROMIUM, TEMPO_MAX_MS, apri, avvia_server, contesto, ferma_server, fine, osserva

SITO = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else '.').resolve()
sys.path.insert(0, str(SITO / 'strumenti'))
import aggiorna_sonde as S

GIORNO = 864e5
ORA = time.time() * 1000
SCHEDE = ['stato', 'orbita', 'percorso', 'assetto', 'disturbi', 'veicolo', 'relativo', 'scheda', 'dati', 'ing', 'passaggi', 'evoluzione']
# Qui contano le schede, non la vista: cinque fotogrammi al secondo lasciano il processore al giro
LENTA = 'window.requestAnimationFrame = f => setTimeout(() => f(performance.now()), 200); window.cancelAnimationFrame = clearTimeout;'
VAI = '''async ([quando, attesa]) => { atlante.setTime(quando); const pronto = new Function('return ' + attesa), t = Date.now();
  while (!pronto() && Date.now() - t < 60000) await new Promise(f => setTimeout(f, 50)); if (!pronto()) throw new Error('mai pronto: ' + attesa);
  atlante.setTime(quando); for (let k = 0; k < 3; k++) await new Promise(f => requestAnimationFrame(f)); }'''
# Apre ogni oggetto in ogni scheda alla data in cui è la pagina. Il giro parte e basta: la prova torna a guardare quando è finito (__giro).
GIRO = '''([cosa, schede, quando]) => { window.__giro = null; (async () => {
  const guasti = [], d = document.getElementById('detail'); let n = 0, L;
  if (cosa === 'sonde') L = atlante.probes.map(q => q.id);
  else { const G = {}; L = [25544, 20580, 16609, 5, 27386, 40069];      // ISS, Hubble, Mir, Vanguard 1, Envisat, Meteor-M 2
    for (const s of atlante.sats) { const k = [s.off ? 'spento' : s.hist ? 'archivio' : 'attivo', !!s.dMs, s.ha < 2000 ? 0 : s.ha < 30000 ? 1 : 2, s.lMs ? Math.floor(new Date(s.lMs).getUTCFullYear() / 10) : 0].join(); (G[k] = G[k] || []).push(s.norad); }
    for (const k in G) L.push(G[k][G[k].length >> 1]); }
  for (const id of L) for (const t of schede) { let e = ''; atlante.setTime(quando);
    try { if (cosa === 'sonde') atlante.probe(id); else atlante.select(id); atlante.setTab(t); } catch (x) { e = String(x).slice(0, 160); }
    const m = e || (d.innerText.match(/.{0,40}(NaN|undefined|Infinity|(?<!v)∞|Invalid Date|\\bnull\\b).{0,30}/) || [''])[0].replace(/\\s+/g, ' ');
    if (m) guasti.push(id + ', scheda ' + t + ': ' + m); if (++n % 50 === 0) await new Promise(f => setTimeout(f, 0)); }
  window.__giro = { n, oggetti: L.length, guasti }; })().catch(e => { window.__giro = { n: 0, oggetti: 0, guasti: ['il giro si è fermato: ' + e] }; }); }'''


def ms(*q):
    return datetime.datetime(*q, tzinfo=datetime.timezone.utc).timestamp() * 1000


porta, server = avvia_server(SITO, 8798)
URL = 'http://localhost:%d/' % porta
R, err, no = {}, [], []
try:
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=ARGOMENTI_CHROMIUM)
        pagine = []
        for lingua in ('it', 'it', 'en'):
            ctx = contesto(br, URL, viewport={'width': 1300, 'height': 850}, locale='it-IT' if lingua == 'it' else 'en-GB')
            ctx.add_init_script(LENTA)
            pg = osserva(ctx.new_page(), URL, err)
            apri(pg, URL, lingua)
            pagine.append(pg)
        for pg in pagine:
            pg.wait_for_function('atlante.sats.length > 20000 && atlante.sats.some(s => s.off) && atlante.trj.TRJ.ids', timeout=TEMPO_MAX_MS)
            pg.evaluate('atlante.setRate && atlante.setRate(0)')

        # ---- 1 e 2. ogni oggetto, ogni scheda, tante date
        giri = [('sonde', q) for q in (ms(1969, 5, 24), ms(2001, 1, 1), ms(2012, 6, 1), ms(2020, 5, 1), ORA, ORA + 1100 * GIORNO)]
        giri += [('satelliti', q) for q in (ms(1986, 2, 20), ORA, ORA + 100 * GIORNO)]
        conto, coda, attivi = {'sonde': [0, 0, 0], 'satelliti': [0, 0, 0]}, list(giri), {}
        limite = time.time() + 900
        while coda or attivi:
            assert time.time() < limite, ('giri non finiti in un quarto d\'ora', attivi.values())
            for k, pg in enumerate(pagine):
                if k in attivi:
                    r = pg.evaluate('window.__giro')
                    if r:
                        cosa, quando = attivi.pop(k)
                        conto[cosa] = [conto[cosa][0] + r['n'], r['oggetti'], conto[cosa][2] + 1]
                        no += ['%s %s' % (datetime.datetime.fromtimestamp(quando / 1000, datetime.timezone.utc).date(), g) for g in r['guasti'][:6]]
                if k not in attivi and coda:
                    attivi[k] = coda.pop(0)
                    pg.evaluate(VAI, [attivi[k][1], 'atlante.MED.by' if attivi[k][1] < ORA - 3 * GIORNO else 'true'])
                    pg.evaluate(GIRO, [attivi[k][0], SCHEDE, attivi[k][1]])
            pagine[0].wait_for_timeout(300)
        assert conto['sonde'][1] > 80 and conto['satelliti'][1] > 30, conto
        for cosa, k in (('sonde', '1'), ('satelliti', '2')):
            R['%s. %s, ogni scheda in ogni epoca' % (k, cosa)] = '%d schede aperte: %d %s, %d date' % (conto[cosa][0], conto[cosa][1], cosa, conto[cosa][2])

        # ---- 3. gli orbiter attorno a oggi
        pg, en = pagine[0], pagine[2]
        dati = [p for p in json.loads((SITO / 'data' / 'probes.json').read_text(encoding='utf-8'))['probes'] if p['type'] == 'fit' and 'medi' in p]
        assert {'ARTP1', 'ARTP2', 'LRO', 'MRO'} <= {p['id'] for p in dati}, [p['id'] for p in dati]
        caso, peggio, istanti = random.Random(24), 0.0, 0
        for p in dati:
            m = p['medi']
            jt = [caso.uniform(m['da'], m['a']) for _ in range(40)]
            q = pg.evaluate('''([id, L]) => { const p = atlante.probes.find(q => q.id === id), o = [0, 0, 0]; return L.map(jt => { const jd = atlante.trj.utcMsOfJt(jt) / 864e5 + 2440587.5;
                return [atlante.trj.jtOf(jd), atlante.trj.probeRel(p, jd, o), ...o]; }); }''', [p['id'], jt])
            for t, corpo, *r in q:
                assert corpo == p['c'], (p['id'], corpo)
                peggio, istanti = max(peggio, math.dist(r, S.posizione_medi(m, t))), istanti + 1
        assert peggio < 0.05, 'la pagina non usa gli elementi a pezzi: %.1f km' % peggio
        frasi = []
        for lingua, pag in (('it', pg), ('en', en)):
            for sigla in ('ARTP2', 'LRO'):
                m = next(p for p in dati if p['id'] == sigla)['medi']
                meta = (m['da'] + m['a']) / 2
                for quando, dentro in ((meta, True), (m['a'] + 9, False)):
                    pag.evaluate(VAI, [(quando - 2440587.5) * 864e5, 'true'])
                    pag.evaluate('id => atlante.probe(id)', sigla)
                    pag.evaluate('atlante.setTab("stato")')
                    nota = pag.evaluate('document.getElementById("sNote").textContent')
                    pag.evaluate('atlante.setTab("dati")')
                    fonte = pag.evaluate('document.getElementById("srcTxt").textContent + " " + document.getElementById("srcVal").textContent')
                    scarto = ('scarto mediano %d km, sotto %d km' if lingua == 'it' else 'median error %d km, below %d km') % tuple(m['scarto_km'])
                    gruppi = '%d %s' % (len(m['pezzi']), 'gruppi' if lingua == 'it' else 'sets')
                    fuori = 'indicativa' if lingua == 'it' else 'approximate'
                    if not ((scarto in nota) == dentro and (gruppi in fonte) == dentro and (fuori in fonte) != dentro and (nota != '') and 'Invalid' not in fonte):
                        no.append('%s %s %s: «%s» · «%s»' % (sigla, lingua, 'dentro' if dentro else 'fuori', nota, fonte))
                    frasi.append(nota)
        R['3. orbiter attorno a oggi'] = '%d sonde, %d istanti: a %.4f km dagli elementi a pezzi; per ARTEMIS P2 la scheda dice «%s»' % (len(dati), istanti, peggio, frasi[0])
finally:
    ferma_server(server)
R['non passati'] = no
fine(R, err)
