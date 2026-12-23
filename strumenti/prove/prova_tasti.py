#!/usr/bin/env python3
"""Prova dei tasti: la scheda di un satellite nel Cielo e i comandi del Laboratorio, premuti uno per uno con un dito vero (eventi touch,
come sull'iPhone) e con il mouse sul computer.
Uso: python3 strumenti/prove/prova_tasti.py [cartella del sito] [numero della prova, da 0 a 6: solo quella]

Per ogni tasto controlla che:
- mentre premi sia acceso lui e nessun altro, e che si spenga quando lo lasci;
- il tocco arrivi proprio a lui, anche premuto sul bordo (mentre premi il tasto si stringe e potrebbe sfuggire da sotto il dito);
- dopo il tocco gli altri tasti siano rimasti dov'erano: niente deve spostarsi sotto il dito.
Nella scheda controlla poi che sia accesa una vista per volta (Vicino, Segui, Vista Terra) e quella giusta, al computer anche con il
mouse ancora sopra al tasto; che la conferma di «Link» compaia e sparisca, che un dito che scivola via non faccia scattare il tasto e
che solo «Laboratorio» porti a un'altra pagina.
Gli schermi hanno i bordi di un iPhone (barra di stato e barra in basso), a schermo pieno e con l'altezza più corta che iOS 26 dà alle
app installate; in più un telefono stretto, l'iPhone più piccolo in inglese e il computer."""
import pathlib, sys
from playwright.sync_api import sync_playwright
from comune import ARGOMENTI_CHROMIUM, TEMPO_MAX_MS, avvia_server, contesto, ferma_server, fine, osserva

SITO = pathlib.Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parents[2]
PORT, srv = avvia_server(SITO, 8786)
URL = f'http://localhost:{PORT}/'
#         nome                larghezza altezza, bordi sopra e sotto, lingua, dito (altrimenti mouse)
CIELO = [('iPhone 16',              393, 852, 59, 34, 'it', True),
         ('iPhone 16, più corto',   393, 793, 59, 34, 'it', True),
         ('telefono stretto',       360, 640, 0, 0, 'it', True),
         ('iPhone SE',              320, 568, 20, 0, 'en', True),
         ('computer',               1100, 700, 0, 0, 'it', False)]
LAB = [('Laboratorio, telefono',    393, 759, 0, 0, 'it', True),
       ('Laboratorio, computer',    1440, 900, 0, 0, 'en', False)]
TASTI = ['#btnNear', '#btnFollow', '#btnBody', '#btnLink', '.gt[data-g=tra]', '.gt[data-g=vei]', '.gt[data-g=ing]', '.gt[data-g=dat]', '.gt[data-g=pan]',
         '.sub [data-t=orbita]', '.sub [data-t=scheda]', '.sub [data-t=stato]']
VISTA = {'#btnNear': 'vicino', '#btnFollow': 'segui', '#btnBody': 'corpo'}

# quale tasto ha ricevuto il clic, letto prima che la pagina faccia qualcosa
ASCOLTA = '''()=>{window.__clic=[];window.__nome=e=>e.id||e.dataset.g||e.dataset.t||e.dataset.m||e.dataset.k||e.className.replace(/\\s*\\b(giu|tocco)\\b/g,'')||e.textContent.trim();
  addEventListener('click',e=>{const b=e.target.closest('button,a');window.__clic.push(b?__nome(b):'fuori')},true)}'''
ACCESI = '''()=>[...document.querySelectorAll('.giu')].map(e=>[__nome(e),getComputedStyle(e).backgroundColor])'''
VISTE = '''()=>[...document.querySelectorAll('.vis [aria-pressed=true]')].map(e=>e.dataset.v)'''
LUCE = '''()=>{const e=document.createElement('i');e.style.background='var(--giu)';document.body.append(e);const c=getComputedStyle(e).backgroundColor;e.remove();return c}'''
# posizione e larghezza di ogni tasto, senza la stretta che ha mentre lo premi
POSTI = '''s=>Object.fromEntries([...document.querySelectorAll(s)].filter(e=>e.offsetWidth).map(e=>{let x=0,y=0;for(let p=e;p;p=p.offsetParent){x+=p.offsetLeft;y+=p.offsetTop}return [__nome(e),[x,y,e.offsetWidth,e.offsetHeight]]}))'''
# il colore del passaggio del mouse sul telefono resta acceso dopo il tocco: le regole :hover dei tasti devono stare dentro @media (hover:hover)
HOVER = '''s=>{const fuori=[],giro=(rr,ok)=>{for(const r of rr){if(r.cssRules&&r.media)giro(r.cssRules,ok||/hover:\\s*hover/.test(r.media.mediaText));else if(!ok&&r.selectorText&&r.selectorText.includes(':hover'))
  for(const q of r.selectorText.split(','))if(q.includes(':hover')){let e=null;try{e=[...document.querySelectorAll(q.replace(/:hover/g,''))].find(x=>x.closest(s))}catch(_){}if(e)fuori.push(q.trim())}}};
  for(const f of document.styleSheets){try{giro(f.cssRules,false)}catch(_){}}return fuori}'''


class Dito:
    """Un dito sullo schermo, con gli eventi touch del protocollo di Chromium; oppure il mouse."""
    def __init__(self, page, dito):
        self.p, self.c, self.dito = page, page.context.new_cdp_session(page), dito

    def _manda(self, tipo, punti):
        self.c.send('Input.dispatchTouchEvent', {'type': tipo, 'touchPoints': [{'x': x, 'y': y} for x, y in punti]})

    def giu(self, posto, lato=None):
        """Appoggia il dito in mezzo al tasto, oppure a 1,5 px da uno dei suoi bordi."""
        posto.scroll_into_view_if_needed()
        r = posto.bounding_box()
        self.x, self.y = r['x'] + r['width'] / 2, r['y'] + r['height'] / 2
        if lato in ('sinistra', 'destra'):
            self.x = r['x'] + (1.5 if lato == 'sinistra' else r['width'] - 1.5)
        elif lato:
            self.y = r['y'] + (1.5 if lato == 'alto' else r['height'] - 1.5)
        if self.dito:
            self._manda('touchStart', [(self.x, self.y)])
        else:
            self.p.mouse.move(self.x, self.y); self.p.mouse.down()

    def scivola(self, dx, dy):
        for k in range(1, 6):
            x, y = self.x + dx * k / 5, self.y + dy * k / 5
            if self.dito:
                self._manda('touchMove', [(x, y)])
            else:
                self.p.mouse.move(x, y)

    def su(self):
        if self.dito:
            self._manda('touchEnd', [])
        else:
            self.p.mouse.up()


esito, errori, problemi, esterni = {}, [], [], []


def apri_pagina(br, w, h, sopra, sotto, lingua, dito, dove):
    ctx = contesto(br, URL, esterni, viewport={'width': w, 'height': h}, is_mobile=dito, has_touch=dito, locale='en-GB' if lingua == 'en' else 'it-IT', service_workers='block')
    page = osserva(ctx.new_page(), URL, problemi)
    if dito:
        ctx.new_cdp_session(page).send('Emulation.setSafeAreaInsetsOverride', {'insets': {'top': sopra, 'bottom': sotto, 'left': 0, 'right': 0}})
    page.goto(URL + dove, wait_until='load', timeout=TEMPO_MAX_MS)
    return ctx, page


def premi(page, d, posto, ko, luce, gruppo, fermi=True):
    """Preme e lascia un tasto: luce, bersaglio, niente che si sposta. Restituisce il nome del tasto."""
    chi = posto.evaluate('e=>__nome(e)')
    prima = page.evaluate(POSTI, gruppo); page.evaluate('window.__clic=[]')
    d.giu(posto); page.wait_for_timeout(90)
    acc = page.evaluate(ACCESI)
    if acc != [[chi, luce]]:
        ko.append(f'{chi}: mentre premi risulta acceso {acc}')
    d.su(); page.wait_for_timeout(120)
    clic = page.evaluate('window.__clic')
    if clic != [chi]:
        ko.append(f'{chi}: il tocco è arrivato a {clic}')
    if page.evaluate(ACCESI):
        ko.append(f'{chi}: resta acceso dopo il tocco')
    dopo = page.evaluate(POSTI, gruppo)
    mossi = [k for k in prima if k in dopo and max(abs(a - b) for a, b in zip(prima[k], dopo[k])) > 1]
    if fermi and mossi:
        ko.append(f'{chi}: si sono spostati {mossi}')
    return chi


def bordi(page, d, posti, ko):
    """Premuto vicino a ogni bordo il tasto scatta come in mezzo. Qui il clic si ferma appena arriva, così la pagina non cambia."""
    page.evaluate("()=>{window.__ferma=true;addEventListener('click',e=>{if(window.__ferma){e.preventDefault();e.stopImmediatePropagation()}},true)}")
    for posto in posti:
        chi = posto.evaluate('e=>__nome(e)')
        for lato in ('sinistra', 'destra', 'alto', 'basso'):
            page.evaluate('window.__clic=[]')
            d.giu(posto, lato); page.wait_for_timeout(100); d.su(); page.wait_for_timeout(330)
            if page.evaluate('window.__clic') != [chi]:
                ko.append(f"{chi}: premuto sul bordo ({lato}) il tocco è arrivato a {page.evaluate('window.__clic')}")
    page.evaluate('window.__ferma=false')


def conferma(page, messaggio, tasto, gruppo, prima, ko):
    """Dopo «Link»: un messaggio solo, che poi sparisce, e la riga torna com'era."""
    m = page.evaluate('s=>[...document.querySelectorAll(s)].map(e=>e.textContent)', messaggio)
    if len(m) != 1 or 'ink' not in m[0]:
        ko.append(f'Link: conferma {m}')
    page.wait_for_function("([m,t])=>!document.querySelector(m)&&document.querySelector(t).textContent==='Link'", arg=[messaggio, tasto], timeout=TEMPO_MAX_MS)
    if page.evaluate(POSTI, gruppo) != prima:
        ko.append('Link: la riga non torna com\'era')


def scheda(br, nome, w, h, sopra, sotto, lingua, dito):
    ctx, page = apri_pagina(br, w, h, sopra, sotto, lingua, dito, ('en/' if lingua == 'en' else '') + '#sat-20580')
    page.wait_for_selector('#btnNear', timeout=TEMPO_MAX_MS)
    page.wait_for_function("document.querySelector('.vis [data-v=corpo][aria-pressed=true]')", timeout=TEMPO_MAX_MS)
    page.evaluate(ASCOLTA); page.wait_for_timeout(300)
    d, ko, luce, gruppo = Dito(page, dito), [], page.evaluate(LUCE), '.d-actions .sk,.d-link .sk,.gt,#btnClose,#nav .sk'
    t = lambda sel: page.locator('#detail ' + sel)
    # la riga delle viste: una sola, oppure due con le tre viste che riempiono la prima (telefoni stretti e nomi lunghi, come «Vista Mercurio»)
    nome_corpo = page.evaluate("document.querySelector('#btnBody').textContent")
    for testo in (nome_corpo, nome_corpo.split(' ')[0] + (' Mercury' if lingua == 'en' else ' Mercurio')):
        m = page.evaluate('''t=>{document.querySelector('#btnBody').textContent=t;const r=e=>e.getBoundingClientRect(),q=document.querySelector('.d-actions'),v=r(q.querySelector('.vis')),l=r(q.querySelector('#btnLink')||q.querySelector('#btnLab'));
          return {righe:new Set([...q.querySelectorAll('.sk')].map(e=>Math.round((r(e).top+r(e).bottom)/2))).size,vuoto:Math.round((l.top>=v.bottom?r(q).right-6:l.left)-v.right),fuori:[...q.querySelectorAll('.sk')].some(e=>e.scrollWidth>e.clientWidth+1)}}''', testo)
        if m['righe'] > 2 or not 0 <= m['vuoto'] <= 8 or m['fuori']:
            ko.append(f'prima riga della scheda con «{testo}»: {m}')
    page.evaluate("t=>{document.querySelector('#btnBody').textContent=t}", nome_corpo)
    if dito and page.evaluate("[...document.querySelectorAll('.d-actions .sk,.gt')].some(e=>e.getBoundingClientRect().right>innerWidth-8)"):
        ko.append('un tasto esce dallo schermo')
    ko += [f'regola :hover che resta accesa dopo il tocco: {q}' for q in page.evaluate(HOVER, '.sk,.gt,.chip,.rows button,.results button')]
    if sotto:   # la barra dei pianeti arriva al bordo dello schermo: sotto di lei lo stesso colore, non una striscia nera
        y = page.evaluate("document.querySelector('.bottom').getBoundingClientRect().bottom")
        barra, bordo = (page.screenshot(clip={'x': 2, 'y': v - 9, 'width': 8, 'height': 8}) for v in (y, h))   # in basso, dove non arriva l'ombra della scheda
        if barra != bordo:
            ko.append('sotto la barra dei pianeti resta una striscia di un altro colore')

    for sel in TASTI:
        prima = page.evaluate(POSTI, gruppo)
        chi = premi(page, d, t(sel), ko, luce, gruppo)
        if sel in VISTA:
            if page.evaluate(VISTE) != [VISTA[sel]]:
                ko.append(f'{chi}: vista accesa {page.evaluate(VISTE)}')
            page.wait_for_timeout(300)
            if not dito:   # al computer il mouse resta sopra al tasto: la vista scelta si deve vedere accesa come quando lo porti via
                col_mouse = t(sel).screenshot(animations='disabled')
                page.locator('#detail .dhead').hover(); page.wait_for_timeout(100)
                if t(sel).screenshot(animations='disabled') != col_mouse:
                    ko.append(f'{chi}: con il mouse ancora sopra non si vede acceso')
        if sel == '#btnLink':
            conferma(page, '.d-msg', '#btnLink', gruppo, prima, ko)

    # Segui premuto due volte: la camera resta ferma, nessuna vista accesa; Vista Terra la riaccende
    for sel, atteso in (('#btnFollow', ['segui']), ('#btnFollow', []), ('#btnBody', ['corpo']), ('#btnNear', ['vicino'])):
        d.giu(t(sel)); d.su(); page.wait_for_timeout(250)
        if page.evaluate(VISTE) != atteso:
            ko.append(f'{sel}: viste accese {page.evaluate(VISTE)}, attese {atteso}')

    # il dito scivola via: la luce si spegne e il tasto non scatta
    page.evaluate('window.__clic=[]'); d.giu(t('#btnBody')); page.wait_for_timeout(60); d.scivola(0, -90); page.wait_for_timeout(60)
    if page.evaluate(ACCESI):
        ko.append('il tasto resta acceso anche se il dito è uscito')
    d.su(); page.wait_for_timeout(200)
    if page.evaluate(VISTE) != ['vicino'] or page.evaluate("window.__clic.includes('btnBody')"):
        ko.append('il tasto è scattato anche se il dito è scivolato via')

    if nome in ('iPhone 16', 'computer'):
        bordi(page, d, [t(q) for q in ('#btnNear', '#btnBody', '#btnLink', '#btnLab', '.gt[data-g=tra]')], ko)

    # solo Laboratorio porta via dal Cielo, e ci va con i dati del satellite
    link = page.evaluate("[...document.querySelectorAll('.d-actions a')].map(a=>a.getAttribute('href').split('/').pop())")
    if link != ['orbite.html?sat=20580' + ('&lang=en' if lingua == 'en' else '')]:
        ko.append(f'collegamenti nella prima riga: {link}')
    if '/orbite.html' in page.url:
        ko.append('un tasto della scheda ha portato fuori dal Cielo')
    d.giu(t('#btnLab')); d.su(); page.wait_for_url('**/orbite.html?sat=20580*', timeout=TEMPO_MAX_MS)
    ctx.close()
    return ko


def laboratorio(br, nome, w, h, sopra, sotto, lingua, dito):
    ctx, page = apri_pagina(br, w, h, sopra, sotto, lingua, dito, 'strutture.html' + ('?lang=en' if lingua == 'en' else ''))
    page.wait_for_selector('.kb-link', timeout=TEMPO_MAX_MS); page.evaluate('document.fonts.ready.then(()=>1)')
    page.evaluate(ASCOLTA); page.wait_for_timeout(300)
    d, ko, luce, barra = Dito(page, dito), [], page.evaluate(LUCE), '.kb-home,.kb-cmd>a,.kb-cmd>button'
    ko += [f'regola :hover che resta accesa dopo il tocco: {q}' for q in page.evaluate(HOVER, '.btn,.seg button,.kb-nav a,.kb-cmd a,.kb-cmd button,.kb-home,.kb-dock button,.sat li')]
    prima = page.evaluate(POSTI, barra)
    premi(page, d, page.locator('.kb-link'), ko, luce, barra)
    conferma(page, '.kb-msg', '.kb-link', barra, prima, ko)
    schede = page.locator('.seg [role=tab]')
    for i in list(range(1, schede.count())) + [0]:
        chi = premi(page, d, schede.nth(i), ko, luce, barra + ',.seg button'); page.wait_for_timeout(350)   # la striscia delle schede scorre fino a quella scelta
        scelte = page.evaluate("[...document.querySelectorAll('.seg [aria-selected=true]')].map(e=>e.id)")
        if scelte != [chi]:
            ko.append(f'{chi}: scheda scelta {scelte}')
    tasti = page.locator('main .btn:visible')
    for i in range(min(tasti.count(), 4)):
        premi(page, d, tasti.nth(i), ko, luce, barra, fermi=False)
    page.evaluate('scrollTo(0,0)')
    bordi(page, d, [page.locator('.kb-link'), page.locator('.kb-lang'), schede.nth(1), tasti.first], ko)
    ctx.close()
    return ko


try:
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=ARGOMENTI_CHROMIUM)
        prove = [(scheda, s) for s in CIELO] + [(laboratorio, s) for s in LAB]
        for prova, s in ([prove[int(sys.argv[2])]] if len(sys.argv) > 2 else prove):
            ko = prova(br, *s)
            esito[s[0]] = ko or 'tutto a posto'
            errori += [f'{s[0]}: {k}' for k in ko]
        br.close()
finally:
    ferma_server(srv)
fine({'prove': esito, 'richieste esterne bloccate': len(esterni)}, problemi + errori)
