#!/usr/bin/env python3
"""Cose in comune fra gli strumenti dei dati: lo scaricamento educato da CelesTrak e una sola copia del catalogo SATCAT per giro.

CelesTrak chiede di scaricare ogni file una volta per aggiornamento, compresso e in CSV, e di fermarsi al primo errore HTTP
(https://celestrak.org/usage-policy.php). Il SATCAT (circa 7 MB) serve a tre strumenti dello stesso flusso: il primo che lo scarica
lo lascia in una cartella temporanea e gli altri lo leggono da lì, se ha meno di sei ore.

C'è anche la lettura dei file del sito già pubblicato (in_linea), da cui parte ogni strumento.
"""
import csv, gzip, io, os, pathlib, tempfile, time, urllib.error, urllib.request

AGENTE = 'keplario/1.0 (aggiornamento dei dati)'
FONTI_SATCAT = [
    ('CelesTrak', 'https://celestrak.org/pub/satcat.csv'),
    ('CelesTrak (copia caelo-works/tle-mirror)', 'https://raw.githubusercontent.com/caelo-works/tle-mirror/main/tle/satcat.csv'),
]
CARTELLA = pathlib.Path(os.environ.get('KEPLARIO_CACHE') or pathlib.Path(tempfile.gettempdir()) / 'keplario-fonti')
ETA_SATCAT = 6 * 3600          # secondi: il SATCAT di CelesTrak cambia una o due volte al giorno


def scarica(url, attesa=120, agente=AGENTE):
    """Una richiesta sola, compressa. Gli errori HTTP e di rete arrivano a chi chiama, che decide se fermarsi."""
    rich = urllib.request.Request(url, headers={'User-Agent': agente, 'Accept-Encoding': 'gzip'})
    with urllib.request.urlopen(rich, timeout=attesa) as r:
        dati = r.read()
    if dati[:2] == b'\x1f\x8b':                                     # compresso: lo dicono i primi due byte
        dati = gzip.decompress(dati)
    return dati.decode('utf-8', 'replace')


_sito_muto = False


def in_linea(base, percorso, attesa=60, tentativi=5, prendi=None, dorme=time.sleep):
    """Un file del sito già pubblicato, per esempio in_linea(indirizzo, 'data/gcat.json').
    Se il server dà un errore dei suoi (5xx) o la rete cade si riprova, in tutto per circa un minuto: il 23 dicembre 2026 un solo 503 aveva
    rimesso in linea il catalogo storico di due settimane prima, quello del repository, senza le masse. Un file che non c'è (404) si sa subito.
    Se il sito resta muto per tutti i tentativi, ai file dopo se ne fa uno solo."""
    global _sito_muto
    url, ultimo = base.rstrip('/') + '/' + percorso.lstrip('/'), None
    volte = 1 if _sito_muto else tentativi
    for n in range(volte):
        try:
            testo = prendi(url) if prendi else scarica(url, attesa)
            _sito_muto = False
            return testo
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 429:
                raise
            ultimo = e
        except Exception as e:                                      # rete assente, lenta o interrotta a metà
            ultimo = e
        if n < volte - 1:
            dorme(4 * 2 ** n)
    _sito_muto = True
    raise ultimo


def satcat(prendi=None, log=print):
    """Righe del SATCAT (dizionari), dalla copia di questo giro o dalla rete. Solleva RuntimeError se nessuna fonte risponde."""
    f = CARTELLA / 'satcat.csv'
    try:
        if time.time() - f.stat().st_mtime < ETA_SATCAT:
            return leggi_satcat(f.read_text(encoding='utf-8'))
    except (OSError, RuntimeError):
        pass
    motivi = []
    for nome, url in FONTI_SATCAT:
        try:
            testo = (prendi or scarica)(url)
            righe = leggi_satcat(testo)
        except Exception as e:                                      # rete, errore HTTP o file incompleto: si prova la copia
            motivi.append('%s: %s' % (nome, str(e)[:120]))
            continue
        try:
            CARTELLA.mkdir(parents=True, exist_ok=True)
            f.write_text(testo, encoding='utf-8')
        except OSError:
            pass
        log('SATCAT da %s: %d oggetti' % (nome, len(righe)))
        return righe
    raise RuntimeError('SATCAT non disponibile (%s)' % '; '.join(motivi))


def leggi_satcat(testo):
    righe = list(csv.DictReader(io.StringIO(testo)))
    if len(righe) < 50000 or 'ORBIT_CENTER' not in righe[0]:
        raise RuntimeError('SATCAT incompleto o in un formato inatteso (%d righe)' % len(righe))
    return righe


def alfa5(numero):
    """Numero di catalogo nelle cinque colonne di un TLE: da 100 000 a 339 999 la prima cifra diventa una lettera."""
    return '%05d' % numero if numero < 100000 else 'ABCDEFGHJKLMNPQRSTUVWXYZ'[numero // 10000 - 10] + '%04d' % (numero % 10000)


def da_alfa5(campo):
    s = campo.strip()
    if s and s[0].isalpha():
        s = str('ABCDEFGHJKLMNPQRSTUVWXYZ'.index(s[0]) + 10) + s[1:]
    return int(s) if s.isdigit() else 0


def numeri_tle(percorso):
    """Numeri di catalogo presenti in un file TLE."""
    try:
        return {da_alfa5(r[2:7]) for r in pathlib.Path(percorso).read_text(encoding='utf-8').splitlines() if r.startswith('1 ') and len(r) > 60} - {0}
    except OSError:
        return set()
