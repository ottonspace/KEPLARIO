#!/usr/bin/env python3
"""Prove di strumenti/fonti.py senza rete, con un piccolo server su questa macchina.   Uso: python3 strumenti/prove/prova_fonti.py

1. Un file del sito già pubblicato si riprende anche se il server dà qualche errore passeggero (503), aspettando ogni volta di più.
2. Un file che non c'è (404) si sa subito, senza riprovare.
3. Se il sito resta muto si smette dopo cinque tentativi, e ai file dopo se ne fa uno solo; appena risponde si torna a riprovare.
4. Ogni strumento che parte dai dati del sito in linea passa da qui.
5. Le risposte compresse si leggono come le altre.
6. Un sito che non risponde a uno strumento, gli strumenti dopo (programmi a sé) lo aspettano poco; appena risponde si torna all'attesa piena.
"""
import gzip, http.server, os, pathlib, re, subprocess, sys, tempfile, threading, time, urllib.error

os.environ['KEPLARIO_CACHE'] = tempfile.mkdtemp()           # la memoria dei siti muti di questa prova, non quella vera
QUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(QUI.parent))
import fonti

risposte, chiamate, attese = {}, [], []


class Sito(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        chiamate.append(self.path)
        coda = risposte.get(self.path, [])
        codice, testo = coda.pop(0) if len(coda) > 1 else coda[0] if coda else (404, 'non c\'è')
        if testo == 'silenzio':
            time.sleep(2.5)
            return
        corpo = testo.encode('utf-8')
        self.send_response(codice)
        if testo.startswith('compresso') and 'gzip' in (self.headers.get('Accept-Encoding') or ''):
            corpo = gzip.compress(corpo)
            self.send_header('Content-Encoding', 'gzip')
        self.send_header('Content-Length', str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *a):
        pass


server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Sito)
threading.Thread(target=server.serve_forever, daemon=True).start()
BASE = 'http://127.0.0.1:%d/sito/' % server.server_port


def prendi(nome, **k):
    chiamate.clear()
    attese.clear()
    return fonti.in_linea(BASE, 'data/' + nome, dorme=attese.append, **k)


def errore(nome, **k):
    try:
        prendi(nome, **k)
    except Exception as e:
        return e
    raise AssertionError('%s: doveva dare un errore' % nome)


# ---- 1. errori passeggeri
risposte['/sito/data/gcat.json'] = [(503, ''), (502, ''), (200, '{"v":2}')]
assert prendi('gcat.json') == '{"v":2}' and len(chiamate) == 3 and attese == [4, 8], (chiamate, attese)
print('1. Due errori passeggeri, poi il file: ok')

# ---- 2. un file che non c'è
e = errore('manca.json')
assert isinstance(e, urllib.error.HTTPError) and e.code == 404 and len(chiamate) == 1 and not attese, (e, chiamate)
print('2. File che non c\'è: un tentativo solo: ok')

# ---- 3. sito muto
risposte['/sito/data/muto.json'] = [(503, '')]
e = errore('muto.json')
assert e.code == 503 and len(chiamate) == 5 and attese == [4, 8, 16, 32], (chiamate, attese)
errore('muto.json')
assert len(chiamate) == 1, chiamate
risposte['/sito/data/gcat.json'] = [(200, '{"v":2}')]
prendi('gcat.json')
errore('muto.json')
assert len(chiamate) == 5, chiamate
print('3. Sito muto: cinque tentativi in un minuto, uno solo per i file dopo, poi si torna a riprovare: ok')
fonti._sito_muto = False

# ---- 4. tutti gli strumenti passano da in_linea
diretti = []
for f in sorted(QUI.parent.glob('*.py')):
    testo = f.read_text(encoding='utf-8')
    if "'--in-linea'" not in testo:
        continue
    if f.name != 'scopri_sonde.py' and 'fonti.in_linea(' not in testo:          # scopri_sonde riprova già tre volte per conto suo
        diretti.append(f.name)
    if re.search(r"(urlopen|scarica)\([^\n]*in_linea", testo):
        diretti.append(f.name + ' (lettura diretta)')
assert not diretti, ('strumenti che leggono il sito in linea senza riprovare', diretti)
print('4. Tutti gli strumenti con --in-linea riprovano: ok')

# ---- 5. risposta compressa
risposte['/sito/data/active.txt'] = [(200, 'compresso: à è ì')]
assert prendi('active.txt') == 'compresso: à è ì'
print('5. Risposta compressa: ok')

# ---- 6. un sito muto, visto da due programmi diversi
fonti.ATTESA_MUTO = 0.4
risposte['/sito/muto'], risposte['/sito/rifiuto'], risposte['/sito/buono'] = [(200, 'silenzio')], [(403, '')], [(200, 'eccomi')]


def durata(nome, attesa):
    t = time.monotonic()
    try:
        fonti.scarica(BASE + nome, attesa)
    except urllib.error.HTTPError:
        pass
    except Exception:
        return time.monotonic() - t
    return None


altro = lambda: subprocess.run([sys.executable, '-c', 'import sys; sys.path.insert(0, %r); import fonti; print(fonti.sito_muto(%r))' % (str(QUI.parent), BASE)],
                               capture_output=True, text=True, check=True).stdout.strip()
assert durata('rifiuto', 5) is None and altro() == 'False'                       # un rifiuto è una risposta
assert 1.4 < durata('muto', 1.5) < 2.4 and altro() == 'True'
assert 0.3 < durata('muto', 1.5) < 1.2                                           # gli strumenti dopo aspettano poco
assert durata('buono', 5) is None and altro() == 'False'
assert 1.4 < durata('muto', 1.5) < 2.4
vecchio = time.time
time.time = lambda: vecchio() + fonti.ETA_MUTO + 1                               # dopo un'ora non se ne tiene più conto
assert not fonti.sito_muto(BASE)
time.time = vecchio
print('6. Un sito che non risponde si aspetta una volta sola, anche fra strumenti diversi: ok')
server.shutdown()
print('Tutte le prove passate.')
