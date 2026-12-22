#!/usr/bin/env python3
"""Server della prova su iPhone: serve una copia del sito e aggiunge a ogni pagina una sonda che racconta che cosa
riceve i tocchi. Uso: python3 server.py <cartella del sito> <porta> <file del registro> <nome dell'icona> [stile]

La sonda scrive nel registro, una riga per volta: misure dello schermo (altezza, bordi sicuri, viewport), ogni tocco
con il comando che lo ha ricevuto, ogni cambio di pagina, ogni errore JavaScript.
  /_nota?x=testo   aggiunge una riga al registro (la usa la prova in Swift)
  /_dove?x=testo   centro del comando con quel testo, in punti dello schermo: «x,y,larghezza,altezza»
  /_ultimo         come è finito l'ultimo tocco («click #btnLink «Link»», «pointercancel …») e lo dimentica
  /_misure         «schermo,cima,fondo,bordo in alto,bordo in basso»: dove comincia e finisce l'app sullo schermo, in punti
  /_installa       pagina leggera con la stessa testata del sito, da cui aggiungere l'app alla schermata Home; con [stile] prende
                   quel valore di apple-mobile-web-app-status-bar-style, come un'app installata prima di un cambio
"""
import json, os, re, sys, threading, time, urllib.parse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

SITO, PORTA, REGISTRO, NOME = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
STILE = sys.argv[5] if len(sys.argv) > 5 else ''
T0 = time.time(); LUCE = threading.Lock(); COMANDI, MISURE, ULTIMO = {}, {}, ''

SONDA = r"""<script>(function(){
var S=function(t,d){try{d=d||{};d.t=t;d.pagina=location.pathname.split('/').pop()+location.search+location.hash;navigator.sendBeacon('/_sonda',JSON.stringify(d))}catch(e){}};
var nome=function(e){if(!e||!e.closest)return String(e&&e.nodeName);var q=e.closest('button,a,input,label,select,summary');var c=q||e;return (q?'':'fuori dai comandi: ')+(c.id?'#'+c.id+' ':'')+'«'+((c.textContent||c.placeholder||c.getAttribute('aria-label')||'').trim().slice(0,26))+'»'};
var V=null;var scost=function(alto){return navigator.standalone&&!parseFloat(alto)?screen.height-innerHeight:0};   // con la barra di stato opaca la pagina comincia sotto l'ora
var misure=function(){if(!document.body)return {};if(!V){V=document.createElement('div');V.style.cssText='position:fixed;left:-99px;top:0;width:1px;height:0;visibility:hidden;pointer-events:none;padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)';document.body.appendChild(V)}
 var c=getComputedStyle(V),v=window.visualViewport||{},a=document.getElementById('app')||document.querySelector('.app'),r=a&&a.getBoundingClientRect(),d=document.documentElement;
 return {schermo:screen.height,innerH:innerHeight,clientH:d.clientHeight,docH:d.scrollHeight,scrollY:Math.round(scrollY),vvH:Math.round(v.height),vvTop:Math.round(v.offsetTop),scala:v.scale,bordi:c.paddingTop+' '+c.paddingBottom,app:r?Math.round(r.top)+'-'+Math.round(r.bottom):null,installata:!!navigator.standalone,scost:scost(c.paddingTop)}};
window.addEventListener('error',function(e){S('ERRORE',{m:String(e.message)})});
['pointerdown','pointerup','pointercancel','click'].forEach(function(t){addEventListener(t,function(e){S(t,{x:Math.round(e.clientX),y:Math.round(e.clientY),su:nome(e.target)})},true)});
['resize','pageshow','pagehide'].forEach(function(t){addEventListener(t,function(){S(t,misure())})});
if(window.visualViewport)visualViewport.addEventListener('resize',function(){S('vv-resize',misure())});
document.addEventListener('visibilitychange',function(){S('visibile:'+document.visibilityState,misure())});
addEventListener('scroll',function(e){if(e.target===document)S('scorre',{y:Math.round(scrollY)})},true);
addEventListener('load',function(){S('load',Object.assign(misure(),{ua:navigator.userAgent}));setTimeout(function(){S('dopo 3 s',misure())},3000)});
setInterval(function(){try{var o={},m=misure(),giu=m.scost||0;document.querySelectorAll('button,a[href],input').forEach(function(e){var r=e.getBoundingClientRect();if(!r.width||!r.height)return;var x=r.x+r.width/2,y=r.y+r.height/2;if(x<0||y<0||x>innerWidth||y>innerHeight)return;var h=document.elementFromPoint(x,y);if(!h||!(h===e||e.contains(h)))return;var n=(e.textContent||e.placeholder||e.getAttribute('aria-label')||e.id||'').trim();if(n&&!(n in o))o[n]=[Math.round(x),Math.round(y+giu),Math.round(r.width),Math.round(r.height)]});navigator.sendBeacon('/_comandi',JSON.stringify({c:o,m:m}))}catch(e){}},700);
})()</script>"""

def scrivi(testo):
    with LUCE:
        with open(REGISTRO, 'a', encoding='utf-8') as f:
            f.write('%7.1f %s\n' % (time.time() - T0, testo))

class Mano(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k): super().__init__(*a, directory=SITO, **k)
    def log_message(self, *a): pass
    def _testo(self, s, tipo='text/plain; charset=utf-8'):
        b = s.encode('utf-8'); self.send_response(200); self.send_header('Content-Type', tipo)
        self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_POST(self):
        dati = self.rfile.read(int(self.headers.get('Content-Length') or 0)).decode('utf-8', 'replace')
        global COMANDI, MISURE, ULTIMO
        if self.path == '/_comandi':
            try: d = json.loads(dati); COMANDI, MISURE = d['c'], d['m']
            except ValueError: pass
        elif self.path == '/_sonda':
            try:
                d = json.loads(dati); t = d.pop('t', '?'); scrivi('   pagina  %-12s %s' % (t, json.dumps(d, ensure_ascii=False)))
                if t in ('click', 'pointercancel'): ULTIMO = t + ' ' + d.get('su', '')
            except ValueError: scrivi('   pagina  ?? ' + dati[:200])
        self._testo('ok')
    def do_GET(self):
        global ULTIMO
        u = urllib.parse.urlparse(self.path); x = urllib.parse.parse_qs(u.query).get('x', [''])[0]
        if u.path == '/_nota': scrivi('PROVA ' + x); return self._testo('ok')
        if u.path == '/_dove':
            c = COMANDI.get(x) or next((v for k, v in COMANDI.items() if k.startswith(x)), None)
            return self._testo(','.join(map(str, c)) if c else '')
        if u.path == '/_ultimo': t, ULTIMO = ULTIMO, ''; return self._testo(t)
        if u.path == '/_misure':
            if not MISURE.get('app'): return self._testo('')
            cima, fondo = map(int, MISURE['app'].split('-')); alto, basso = (float(v.replace('px', '')) for v in MISURE['bordi'].split()); g = MISURE['scost']
            return self._testo('%g,%g,%g,%g,%g' % (MISURE['schermo'], cima + g, fondo + g, alto + g, basso))
        if u.path == '/manifest.webmanifest':
            m = json.load(open(os.path.join(SITO, 'manifest.webmanifest'), encoding='utf-8')); m['name'] = m['short_name'] = NOME
            return self._testo(json.dumps(m), 'application/manifest+json')
        if u.path == '/_installa':
            t = open(os.path.join(SITO, 'index.html'), encoding='utf-8').read().split('<style>')[0]
            righe = [r for r in t.split('\n') if re.match(r'<(meta name="(viewport|theme-color|mobile-web|apple-)|link rel="(manifest|apple-touch-icon)")', r) and 'web-app-title' not in r]
            t = '\n'.join(righe)
            if STILE: t = re.sub(r'(status-bar-style" content=")[^"]*', r'\g<1>' + STILE, t)
            scrivi('INSTALLA ' + ' '.join(re.findall(r'status-bar-style" content="[^"]*"', t)))
            return self._testo('<!doctype html><html><head><meta charset="utf-8"><title>%s</title>\n%s</head><body><h1>%s</h1></body></html>' % (NOME, t, NOME), 'text/html; charset=utf-8')
        p = self.translate_path(u.path)
        if os.path.isdir(p): p = os.path.join(p, 'index.html')
        if p.endswith('.html') and os.path.isfile(p):
            s = open(p, encoding='utf-8', newline='').read(); i = s.lower().find('<head>')
            return self._testo(s[:i + 6] + SONDA + s[i + 6:] if i >= 0 else s, 'text/html; charset=utf-8')
        return super().do_GET()

if __name__ == '__main__':
    open(REGISTRO, 'w').close()
    ThreadingHTTPServer(('', PORTA), Mano).serve_forever()
