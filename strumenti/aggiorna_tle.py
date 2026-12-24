#!/usr/bin/env python3
"""Aggiorna il catalogo dei satelliti terrestri: data/active.txt, data/meta.json e data/lanci.json.

Scarica gli elementi TLE dei satelliti attivi da CelesTrak; se CelesTrak non risponde
ripiega su una copia pubblica ospitata su GitHub. Il file nuovo sostituisce quello
vecchio solo se supera i controlli (formato, cifre di controllo, numero di oggetti).
Le fonti di riserva sono in formato TLE classico, dove i numeri di catalogo da 100 000 in su non entrano: in quel caso
quei satelliti si tengono dal catalogo precedente, e di ogni satellite restano gli elementi con l'epoca più recente.

Uso:   python3 strumenti/aggiorna_tle.py            (dalla cartella del sito)
       python3 strumenti/aggiorna_tle.py --in-linea https://utente.github.io/atlante
Con --in-linea si parte dai dati del sito già pubblicato, se sono più recenti di quelli nella cartella:
così, quando le fonti non rispondono, resta in linea l'ultimo catalogo buono e non uno più vecchio.
Con --ore 6 non si chiede niente a nessuno se quel catalogo viene da CelesTrak e ha meno di sei ore: è il caso di una pubblicazione
dopo una modifica al sito, che così non aspetta CelesTrak e non gli chiede due volte gli stessi dati.
Serve solo Python 3, senza librerie aggiuntive.
Esce con 0 se i dati sono aggiornati o già uguali, con 1 se nessuna fonte ha dato dati validi.

data/lanci.json riporta data e sito reali di ogni lancio (catalogo SATCAT di CelesTrak) per i satelliti
presenti in active.txt; se il SATCAT non si scarica, il file resta com'è.
"""
import argparse, datetime, json, pathlib, re, sys, time, urllib.error, urllib.parse, urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import fonti

RADICE = pathlib.Path(__file__).resolve().parent.parent
AGENTE = 'keplario/1.0 (aggiornamento giornaliero del catalogo)'
FONTI = [
    # OMM in JSON per primo: contiene anche gli oggetti con numero di catalogo oltre 99 999, che nel formato TLE classico non entrano;
    # qui diventano righe TLE con il numero in forma Alpha-5 (fino a 339 999), che la pagina e SGP4 leggono come le altre
    ('CelesTrak (OMM in JSON)', 'https://celestrak.org/NORAD/elements/gp.php?GROUP=active&FORMAT=json'),
    ('CelesTrak', 'https://celestrak.org/NORAD/elements/gp.php?GROUP=active&FORMAT=tle'),
    ('CelesTrak (copia caelo-works/tle-mirror)', 'https://raw.githubusercontent.com/caelo-works/tle-mirror/main/tle/active.tle'),
]
MINIMO = 8000            # sotto questo numero di satelliti il file è di sicuro incompleto
ETA_MASSIMA = 30         # giorni: con elementi più vecchi un satellite non si riporta dal catalogo precedente (nel catalogo di CelesTrak i più vecchi hanno circa 25 giorni)


def scarica(url, tentativi=2):
    """Se il sito non risponde o ha un guasto (5xx) si riprova una volta; un rifiuto (4xx) si prende per buono, come chiede CelesTrak. Di un sito che
    nell'ultima ora è rimasto muto, anche con un altro strumento, si fa un solo tentativo breve."""
    ultimo, attesa = None, 90
    if fonti.sito_muto(url):
        tentativi, attesa = 1, 20
    for n in range(tentativi):
        try:
            rich = urllib.request.Request(url, headers={'User-Agent': AGENTE, 'Accept': 'text/plain,*/*'})
            with urllib.request.urlopen(rich, timeout=attesa) as r:
                testo = r.read().decode('utf-8', 'replace')
            fonti.segna(url, False)
            return testo
        except Exception as e:
            ultimo = e
            if isinstance(e, urllib.error.HTTPError) and e.code < 500:
                break
            if n < tentativi - 1:
                time.sleep(5)
    fonti.segna(url, not isinstance(ultimo, urllib.error.HTTPError))
    raise ultimo


def _esp(x):
    """Campo TLE a mantissa implicita (es. ' 12345-3' = 0,12345·10⁻³)."""
    if not x:
        return ' 00000+0'
    import math
    e = math.floor(math.log10(abs(x))) + 1
    m = round(abs(x) / 10 ** e * 1e5)
    if m >= 100000:
        m, e = round(m / 10), e + 1
    return ('-' if x < 0 else ' ') + '%05d' % m + ('-' if e < 0 else '+') + str(min(9, abs(e)))


def _con_cifra(riga):
    return riga + str(sum(int(c) if c.isdigit() else (1 if c == '-' else 0) for c in riga) % 10)


def omm_a_tle(testo):
    """OMM in JSON (CelesTrak) → testo TLE a tre righe. Scarta gli elementi non SGP4 e i numeri oltre 339 999."""
    fuori = []
    for o in json.loads(testo):
        try:
            if str(o.get('MEAN_ELEMENT_THEORY', 'SGP4')).upper() not in ('SGP4', ''):
                continue
            nid = int(o['NORAD_CAT_ID'])
            if nid > 339999:
                continue
            a5 = '%05d' % nid if nid < 100000 else 'ABCDEFGHJKLMNPQRSTUVWXYZ'[nid // 10000 - 10] + '%04d' % (nid % 10000)
            ep = datetime.datetime.fromisoformat(str(o['EPOCH']).replace('Z', ''))
            doy = (ep - datetime.datetime(ep.year, 1, 1)).total_seconds() / 86400 + 1
            m = re.match(r'^(\d{4})-(\d{3})([A-Z]{1,3})$', str(o.get('OBJECT_ID', '')).strip())
            intl = (m.group(1)[2:] + m.group(2) + m.group(3)).ljust(8) if m else ' ' * 8
            nd = float(o.get('MEAN_MOTION_DOT') or 0)
            r1 = _con_cifra('1 %s%s %s %02d%012.8f %s%s %s %s 0 %4d' % (a5, str(o.get('CLASSIFICATION_TYPE') or 'U')[:1], intl, ep.year % 100, doy,
                            '-' if nd < 0 else ' ', ('%.8f' % abs(nd))[1:], _esp(float(o.get('MEAN_MOTION_DDOT') or 0)), _esp(float(o.get('BSTAR') or 0)),
                            int(o.get('ELEMENT_SET_NO') or 999) % 10000))
            r2 = _con_cifra('2 %s %8.4f %8.4f %07d %8.4f %8.4f %11.8f%5d' % (a5, float(o['INCLINATION']), float(o['RA_OF_ASC_NODE']),
                            round(float(o['ECCENTRICITY']) * 1e7), float(o['ARG_OF_PERICENTER']), float(o['MEAN_ANOMALY']), float(o['MEAN_MOTION']),
                            int(o.get('REV_AT_EPOCH') or 0) % 100000))
            fuori += [str(o.get('OBJECT_NAME') or 'NORAD %d' % nid), r1, r2]
        except (KeyError, ValueError, TypeError):
            continue
    return '\n'.join(fuori) + '\n'


def cifra_ok(riga):
    """Cifra di controllo di una riga TLE: somma delle cifre, i segni meno valgono 1, modulo 10."""
    if len(riga) < 69 or not riga[68].isdigit():
        return False
    s = sum(int(c) if c.isdigit() else (1 if c == '-' else 0) for c in riga[:68])
    return s % 10 == int(riga[68])


def controlla(testo):
    """Restituisce (testo ripulito, numero di satelliti). Tiene solo le terne nome + riga 1 + riga 2 valide."""
    righe = [r.rstrip() for r in testo.replace('\r', '').split('\n')]
    fuori, n, scartati, i = [], 0, 0, 0
    while i < len(righe) - 1:
        a, b = righe[i], righe[i + 1]
        if a.startswith('1 ') and b.startswith('2 ') and len(a) >= 69 and len(b) >= 69:
            nome = righe[i - 1].strip() if i > 0 and righe[i - 1] and not righe[i - 1].startswith(('1 ', '2 ')) else ''
            if cifra_ok(a) and cifra_ok(b) and a[2:7] == b[2:7]:
                fuori += [nome or ('NORAD ' + a[2:7].strip()), a[:69], b[:69]]
                n += 1
            else:
                scartati += 1
            i += 2
        else:
            i += 1
    return '\n'.join(fuori) + '\n', n, scartati


def epoca(riga1):
    """Epoca degli elementi (riga 1 di un TLE), in UTC."""
    anno = int(riga1[18:20])
    return datetime.datetime((2000 if anno < 57 else 1900) + anno, 1, 1) + datetime.timedelta(days=float(riga1[20:32]) - 1)


def unisci(nuovo, vecchio, adesso):
    """Completa un catalogo arrivato in formato TLE classico con quello precedente (testi già passati da controlla).
    Un satellite presente in tutti e due tiene gli elementi più recenti; dal vecchio si aggiungono solo i numeri che il
    formato non può contenere (Alpha-5, da 100 000 in su), se gli elementi non hanno più di ETA_MASSIMA giorni.
    Gli altri satelliti spariti sono rientrati o non più attivi. Restituisce (testo, numero di satelliti, quanti aggiunti)."""
    def terne(testo):
        righe = testo.split('\n')
        return {righe[i + 1][2:7]: righe[i:i + 3] for i in range(0, len(righe) - 2, 3)}
    a, b = terne(nuovo), terne(vecchio)
    for k in a:
        if k in b and epoca(b[k][1]) > epoca(a[k][1]):
            a[k] = b[k]
    limite = adesso - datetime.timedelta(days=ETA_MASSIMA)
    tenuti = {k: t for k, t in b.items() if k not in a and k[0].isalpha() and epoca(t[1]) >= limite}
    a.update(tenuti)
    return '\n'.join(r for t in a.values() for r in t) + '\n', len(a), len(tenuti)


def leggi_meta(f_meta):
    try:
        return json.loads(f_meta.read_text(encoding='utf-8'))
    except Exception:
        return {}


def riprendi(base, f_tle, f_meta):
    """Se il sito in linea ha un catalogo valido e più recente di quello locale, lo copia nella cartella."""
    try:
        meta = json.loads(fonti.in_linea(base, 'data/meta.json'))
        if not str(meta.get('updated', '')) > str(leggi_meta(f_meta).get('updated', '')):
            return
        testo, n, scartati = controlla(fonti.in_linea(base, 'data/active.txt', 90))
        if n < MINIMO or scartati > 0.02 * n:
            return
        f_tle.write_text(testo, encoding='utf-8')
        f_meta.write_text(json.dumps({'updated': meta['updated'], 'count': n, 'source': str(meta.get('source', ''))}, ensure_ascii=False) + '\n', encoding='utf-8')
        print(f'Ripreso dal sito in linea il catalogo del {meta["updated"]} ({n} satelliti)')
    except Exception as e:
        print(f'Sito in linea: nessun catalogo da riprendere ({e})')


def eta_ore(meta):
    """Ore passate da quando il catalogo è stato scaricato; infinito se non si sa."""
    try:
        return (datetime.datetime.now(datetime.timezone.utc) - datetime.datetime.strptime(meta['updated'], '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc)).total_seconds() / 3600
    except (KeyError, TypeError, ValueError):
        return float('inf')


def riprendi_lanci(base, f_lanci):
    """Date e siti dei lanci del sito in linea, se sono più recenti di quelli nella cartella."""
    try:
        testo = fonti.in_linea(base, 'data/lanci.json')
        linea = json.loads(testo)
        if len(linea['l']) > 1000 and str(linea['updated']) > str(leggi_meta(f_lanci).get('updated', '')):
            f_lanci.write_text(testo, encoding='utf-8')
            print(f'Lanci: ripresi dal sito in linea quelli del {linea["updated"]}')
    except Exception as e:
        print(f'Sito in linea: nessun dato di lancio da riprendere ({e})')


def sigle_lanci(testo_tle):
    """Sigle dei lanci (anno-numero, per esempio 1998-067) dei satelliti di un file TLE."""
    lanci = set()
    for riga in testo_tle.split('\n'):
        m = re.match(r'^1 .{7}(\d\d)(\d{3})[A-Z]', riga)
        if m:
            anno = int(m.group(1))
            lanci.add('%d-%s' % ((2000 if anno < 57 else 1900) + anno, m.group(2)))
    return lanci


def aggiorna_lanci(dati):
    """Scrive data/lanci.json: sigla del lancio -> [data, sigla del sito], dal catalogo SATCAT."""
    f_tle, f_lanci = dati / 'active.txt', dati / 'lanci.json'
    if not f_tle.exists():
        return
    servono = sigle_lanci(f_tle.read_text(encoding='utf-8'))
    try:
        righe = fonti.satcat(log=lambda t: print('Lanci:', t))
    except Exception as e:
        print(f'Lanci: {e}; data/lanci.json resta com\'è.')
        return
    lanci = {}
    for r in righe:
        sigla = (r.get('OBJECT_ID') or '')[:8]
        if sigla in servono and sigla not in lanci and re.match(r'^\d{4}-\d\d-\d\d$', r.get('LAUNCH_DATE') or ''):
            lanci[sigla] = [r['LAUNCH_DATE'], (r.get('LAUNCH_SITE') or '').strip()]
    if len(lanci) < 0.9 * len(servono):
        print(f'Lanci: trovati solo {len(lanci)} lanci su {len(servono)}, scarto il file')
        return
    lanci = dict(sorted(lanci.items()))
    try:
        if json.loads(f_lanci.read_text(encoding='utf-8')).get('l') == lanci:
            print(f'Lanci: {len(lanci)}, nessuna novità')
            return
    except Exception:
        pass
    adesso = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    f_lanci.write_text(json.dumps({'updated': adesso, 'source': 'SATCAT, CelesTrak', 'l': lanci}, separators=(',', ':')) + '\n', encoding='utf-8')
    print(f'Lanci: scritti data e sito di {len(lanci)} lanci')


def main():
    esito = catalogo()
    try:
        ap = argparse.ArgumentParser(add_help=False)
        ap.add_argument('--cartella', default=str(RADICE / 'data'))
        ap.add_argument('--in-linea', default='')
        arg = ap.parse_known_args()[0]
        if arg.in_linea:
            riprendi_lanci(arg.in_linea, pathlib.Path(arg.cartella) / 'lanci.json')
        if esito is None:                            # catalogo abbastanza fresco: i lanci in linea sono dello stesso giro
            return 0
        aggiorna_lanci(pathlib.Path(arg.cartella))
    except Exception as e:                           # i dati di lancio non devono mai fermare l'aggiornamento dei TLE
        print(f'Lanci: non aggiornati ({e})')
    return esito


def catalogo():
    """0 se il catalogo è aggiornato, 1 se nessuna fonte ha risposto, None se quello che c'è ha meno di --ore ore e non si è chiesto niente."""
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--cartella', default=str(RADICE / 'data'), help='cartella dei dati (predefinita: data/ del sito)')
    ap.add_argument('--in-linea', default='', metavar='INDIRIZZO', help='indirizzo del sito già pubblicato, da cui riprendere i dati se più recenti')
    ap.add_argument('--ore', type=float, default=0, help='non chiede niente se il catalogo viene da CelesTrak e ha meno di queste ore')
    arg = ap.parse_args()
    dati = pathlib.Path(arg.cartella)
    dati.mkdir(parents=True, exist_ok=True)
    f_tle, f_meta = dati / 'active.txt', dati / 'meta.json'
    if arg.in_linea:
        riprendi(arg.in_linea, f_tle, f_meta)
    prima = leggi_meta(f_meta)
    if prima.get('source') == FONTI[0][0] and f_tle.exists() and eta_ore(prima) < arg.ore:
        print(f'Il catalogo del {prima["updated"]} ha {eta_ore(prima):.1f} ore: per questa pubblicazione va bene, non chiedo niente')
        return None
    soglia = max(MINIMO, int(0.6 * (prima.get('count') or 0)))

    for nome, url in FONTI:
        try:
            grezzo = scarica(url)
            testo, n, scartati = controlla(omm_a_tle(grezzo) if 'FORMAT=json' in url else grezzo)
        except Exception as e:
            print(f'{nome}: non raggiungibile ({e})')
            continue
        if n < soglia:
            print(f'{nome}: solo {n} satelliti validi (ne servono almeno {soglia}), scarto il file')
            continue
        if scartati > 0.02 * n:
            print(f'{nome}: {scartati} terne con cifre di controllo sbagliate, scarto il file')
            continue
        vecchio, ora = f_tle.read_text(encoding='utf-8') if f_tle.exists() else '', datetime.datetime.now(datetime.timezone.utc)
        if 'FORMAT=json' not in url:
            testo, n, tenuti = unisci(testo, controlla(vecchio)[0], ora.replace(tzinfo=None))
            if tenuti:
                print(f'{nome}: {tenuti} satelliti con numero da 100 000 in su ripresi dal catalogo precedente')
                nome += f', più {tenuti} satelliti dal catalogo precedente'
        if testo == vecchio:
            print(f'{nome}: {n} satelliti, nessuna novità rispetto al file già presente')
            return 0
        adesso = ora.strftime('%Y-%m-%dT%H:%M:%SZ')
        dati.mkdir(parents=True, exist_ok=True)
        f_tle.write_text(testo, encoding='utf-8')
        f_meta.write_text(json.dumps({'updated': adesso, 'count': n, 'source': nome}, ensure_ascii=False) + '\n', encoding='utf-8')
        print(f'{nome}: {n} satelliti, catalogo aggiornato alle {adesso}')
        return 0
    print('Nessuna fonte ha dato un catalogo valido: i file esistenti restano come sono.')
    return 1


if __name__ == '__main__':
    sys.exit(main())
