#!/usr/bin/env python3
"""Prova delle forme reali: avvicina la camera a più veicoli e controlla che il modello 3D venga caricato e disegnato, e che nel
riquadro dell'assetto ci sia ancora quando la camera si è allontanata e si distingua da ogni lato, anche nell'ombra della Terra.
Uso: python3 strumenti/prove/prova_forme.py . /tmp/schermate      (serve Playwright)"""
import base64, json, sys, time, pathlib
from playwright.sync_api import sync_playwright
from comune import ARGOMENTI_CHROMIUM, TEMPO_MAX_MS, apri, avvia_server, contesto, ferma_server, fine, osserva

SITO = pathlib.Path(sys.argv[1]).resolve(); OUT = pathlib.Path(sys.argv[2]).resolve(); OUT.mkdir(parents=True, exist_ok=True)
PORT, srv = avvia_server(SITO, 8785)
URL = f'http://localhost:{PORT}/'
R = {}
# quanta parte di un'immagine è occupata da una figura piena, in percento: le righe sottili come gli assi non contano, perché un punto vale
# solo se è acceso (rosso + verde + blu sopra la soglia) anche due punti più in là in tutte le direzioni. La legge la pagina stessa, così la
# prova non ha bisogno di altre librerie
PIENO = '''async ([b,soglia])=>{ const i=new Image(); i.src='data:image/png;base64,'+b; await i.decode(); const k=document.createElement('canvas'), W=k.width=i.width, H=k.height=i.height;
  const g=k.getContext('2d'); g.drawImage(i,0,0); const d=g.getImageData(0,0,W,H).data, acceso=(x,y)=>{ const q=4*(y*W+x); return d[q]+d[q+1]+d[q+2]>soglia; }; let n=0;
  for(let y=2;y<H-2;y++) for(let x=2;x<W-2;x++) if([-2,0,2].every(a=>[-2,0,2].every(b=>acceso(x+a,y+b)))) n++; return 100*n/(W*H); }'''


def riquadro_pieno(pg, soglia=24):
    """Quanta parte del riquadro dell'assetto occupa il veicolo, in percento, senza il titolo."""
    b = pg.locator('#inset').bounding_box()
    foto = pg.screenshot(clip={'x': b['x'] + 2, 'y': b['y'] + 22, 'width': b['width'] - 4, 'height': b['height'] - 24})
    return round(pg.evaluate(PIENO, [base64.b64encode(foto).decode(), soglia]), 2)


def gira(pg):
    """Guarda il veicolo da un altro lato, trascinando la vista grande: il riquadro dell'assetto gira con lei."""
    pg.mouse.move(400, 520); pg.mouse.down(); pg.mouse.move(480, 520, steps=3); pg.mouse.move(560, 520, steps=3); pg.mouse.up()


# il punto più chiaro (rosso + verde + blu) sull'orlo interno del riquadro: sopra, a destra, sotto, a sinistra
ORLO = '''async b=>{ const i=new Image(); i.src='data:image/png;base64,'+b; await i.decode(); const k=document.createElement('canvas'), W=k.width=i.width, H=k.height=i.height;
  const g=k.getContext('2d'); g.drawImage(i,0,0); const d=g.getImageData(0,0,W,H).data, u=(x,y)=>{ const q=4*(y*W+x); return d[q]+d[q+1]+d[q+2]; };
  const r=n=>[...Array(n).keys()]; return [r(W).map(x=>u(x,0)),r(H).map(y=>u(W-1,y)),r(W).map(x=>u(x,H-1)),r(H).map(y=>u(0,y))].map(a=>Math.max(...a)); }'''

# i nomi della vista grande (corpi, sonde, oggetto scelto, assi) che si vedono sopra il riquadro
SOPRA = '''()=>{ const b=document.getElementById('inset').getBoundingClientRect(), visto=e=>{ const s=getComputedStyle(e); return !e.hidden&&s.visibility!=='hidden'&&+s.opacity>0.05; };
  return [...document.querySelectorAll('#labels>*,.tag')].filter(visto).filter(e=>{ const r=e.getBoundingClientRect(); return r.width&&r.left<b.right&&r.right>b.left&&r.top<b.bottom&&r.bottom>b.top; }).map(e=>e.textContent); }'''


try:
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=ARGOMENTI_CHROMIUM)
        err = []; esterni = []
        ctx = contesto(br, URL, esterni, viewport={'width': 1280, 'height': 800}, locale='it-IT')
        pg = osserva(ctx.new_page(), URL, err)
        apri(pg, URL)
        ev = pg.evaluate
        casi = [('iss', 'atlante.select(25544)', True), ('hubble', 'atlante.select(20580)', True), ('goes', 'atlante.select(41866)', True), ('landsat9', 'atlante.select(49260)', True), ('jwst', 'atlante.probe("JWST")', True),
                ('juno', 'atlante.probe("JUNO")', True), ('mro', 'atlante.probe("MRO")', True), ('voyager', 'atlante.probe("VGR1")', True), ('starlink', 'atlante.select(atlante.sats.find(s=>/^STARLINK/.test(s.name)).norad)', False)]
        for nome, sel, reale in casi:
            ev(sel); time.sleep(1.2); pg.click('#btnNear')
            if reale: pg.wait_for_function('atlante.near.real!==""', timeout=TEMPO_MAX_MS)
            # la camera si avvicina in 2,3 s; con il disegno software (SwiftShader, come su GitHub) un fotogramma può durare più
            # di un secondo: si aspetta che il veicolo sia davvero grande sullo schermo invece di un tempo fisso
            pg.wait_for_function('atlante.near.on', timeout=TEMPO_MAX_MS); time.sleep(1.0); n = ev('atlante.near'); st = ev('atlante.state()')
            R[nome] = dict(vicino=n['on'], modello=n['real'], dimensione_m=round(n['size'] / 0.62, 1) if n['real'] else None, distanza_m=round(ev('(()=>{ const s=atlante.state(); return 0; })()') or 0, 1), segue=st['follow'], didascalia=ev('document.querySelector("#inset .it").textContent'))
            assert n['on'] and st['follow'] and (bool(n['real']) == reale), (nome, n)
            # il veicolo deve stare davvero nella scena ravvicinata, non solo nel riquadro dell'assetto
            R[nome]['disegnato'] = ev('atlante.near.drawn'); assert R[nome]['disegnato'] > 0, nome
            pg.screenshot(path=str(OUT / ('%s.png' % nome)))
        # il riquadro dell'assetto disegna lo stesso modello della vista ravvicinata, che lo fa sfumare con la distanza: quando la camera si è
        # allontanata il veicolo ci deve essere ancora, non solo gli assi (satellite e sonda con la forma vera, Starlink con quella generica)
        for nome, sel, _ in (casi[2], casi[4], casi[-1]):
            ev(sel); time.sleep(0.5); pg.click('#btnNear'); pg.wait_for_function('atlante.near.on', timeout=TEMPO_MAX_MS); time.sleep(0.6)
            pg.click('#btnBody'); pg.wait_for_function('!atlante.near.on && !document.getElementById("inset").classList.contains("off")', timeout=TEMPO_MAX_MS); time.sleep(1)
            # senza veicolo ne resta lo 0,01%, da qualunque lato. Un satellite piatto visto proprio di taglio può scendere anche lui sotto lo 0,3%
            # (uno Starlink, il 22 dicembre 2026 alle 21:37 UTC: 0,26%), quindi prima di dire che manca lo si guarda da altri due lati
            pieno = [riquadro_pieno(pg)]
            while pieno[-1] < 0.3 and len(pieno) < 3: gira(pg); time.sleep(0.8); pieno.append(riquadro_pieno(pg))
            R[nome]['riquadro dopo essersi allontanati, % piena'] = pieno
            assert pieno[-1] >= 0.3, 'riquadro dell\'assetto senza veicolo dopo essersi allontanati da %s (%s%%)' % (nome, pieno)
        # con la rotella ci si allontana e ci si riavvicina restando sul veicolo
        ev('atlante.select(25544)'); time.sleep(1); pg.click('#btnNear'); time.sleep(2.5); pg.mouse.move(640, 400)
        for _ in range(12): pg.mouse.wheel(0, 300); time.sleep(0.05)
        time.sleep(0.8); R['dopo la rotella indietro'] = ev('atlante.near.on')
        for _ in range(40): pg.mouse.wheel(0, -300); time.sleep(0.03)
        pg.wait_for_function('atlante.near.on', timeout=TEMPO_MAX_MS); R['dopo la rotella avanti'] = ev('atlante.near.on')
        pg.click('#btnBody'); pg.wait_for_function('!atlante.near.on', timeout=TEMPO_MAX_MS); R['tornando alla vista del pianeta'] = ev('atlante.near.on')
        # il riquadro serve a leggere l'assetto, quindi il veicolo si deve distinguere dal fondo nero anche quando il Sole gli sta dietro e quando è
        # nell'ombra della Terra. Hubble è scuro e nell'ombra ci passa a ogni giro (95 minuti); con la luce di una volta quasi tutti i suoi punti
        # restavano sotto 60 su 765 e il riquadro sembrava vuoto
        def hubble(ombra):
            for _ in range(30):
                if ev('atlante.env.ecl') == ombra: return
                ev('atlante.setTime(atlante.sup.simMs + 4 * 60e3)'); time.sleep(0.4)
            raise AssertionError('Hubble non è mai %s dell\'ombra della Terra' % ('dentro' if ombra else 'fuori'))
        ev('atlante.select(20580)'); time.sleep(1); hubble(False); giro = []
        for _ in range(6):      # un giro completo intorno al veicolo, trascinando la vista
            time.sleep(0.8); giro.append(riquadro_pieno(pg, 60)); gira(pg)
        R['riquadro al Sole girando intorno a Hubble, % ben visibile'] = giro
        assert min(giro) >= 2, 'da un lato il veicolo non si distingue nel riquadro dell\'assetto (%s%%)' % giro
        hubble(True); time.sleep(1); R['riquadro nell\'ombra della Terra, % ben visibile'] = pieno = riquadro_pieno(pg, 90)
        assert pieno >= 2, 'nell\'ombra della Terra il veicolo non si distingue nel riquadro dell\'assetto (%s%%)' % pieno
        # sul telefono: il disegno riempie il riquadro fino alla cornice. Con la Terra dietro, su nessun lato se ne deve vedere una riga
        tel = osserva(contesto(br, URL, esterni, viewport={'width': 402, 'height': 700}, device_scale_factor=2, is_mobile=True, has_touch=True, locale='it-IT').new_page(), URL, err)
        apri(tel, URL); tel.evaluate('atlante.select(41866)'); tel.wait_for_selector('#btnBody'); time.sleep(1); tel.tap('#btnBody'); tel.mouse.move(120, 200)
        for _ in range(40): tel.mouse.wheel(0, -300); time.sleep(0.03)
        time.sleep(2); tel.screenshot(path=str(OUT / 'riquadro sul telefono.png')); b = tel.locator('#inset').bounding_box()
        R['orlo del riquadro sul telefono, punto più chiaro per lato'] = orlo = tel.evaluate(ORLO, base64.b64encode(tel.screenshot(
            clip={'x': b['x'] + 1, 'y': b['y'] + 1, 'width': b['width'] - 2, 'height': b['height'] - 2})).decode())
        assert max(orlo) <= 12, 'lungo la cornice del riquadro dell\'assetto si vede la scena dietro (%s)' % orlo
        # nessun nome della vista grande finisce sopra il riquadro, da qualunque lato si guardi
        tel.evaluate('atlante.select(25544)'); time.sleep(1.5); sopra = []
        for k in range(8):
            tel.mouse.move(120, 200); tel.mouse.down(); tel.mouse.move(160, 206 if k % 2 else 194, steps=2); tel.mouse.up(); time.sleep(0.25)
            sopra += tel.evaluate(SOPRA)
        R['nomi sopra il riquadro in otto viste'] = sopra
        assert not sopra, 'nomi della vista grande sopra il riquadro dell\'assetto: %s' % sopra
        R['modelli caricati'] = ev('atlante.near.loaded'); R['richieste esterne'] = sorted(set(esterni))
        br.close()
finally:
    ferma_server(srv)
fine(R, err)
