#!/usr/bin/env python3
"""Elementi orbitali veri dei satelliti non più attivi: data/spenti.json.

Il catalogo del sito (data/active.txt) è il gruppo «active» di CelesTrak. I satelliti spenti ma ancora in orbita (Envisat, i vecchi
Cosmos, i geostazionari a fine vita…) non ne fanno parte: prima del 23 dicembre 2026 il sito li metteva sulla loro orbita di catalogo
in un punto qualsiasi. Il Comando spaziale statunitense li segue come gli altri e CelesTrak ne pubblica gli elementi, ma non in un file
unico: si chiedono per zona (SPECIAL=GPZ-PLUS, attorno all'orbita geostazionaria), per nome (NAME=COSMOS), per lancio (INTDES) o per numero (CATNR).

Quali servono: i carichi utili in orbita attorno alla Terra del SATCAT che non sono nel gruppo «active» e che hanno elementi pubblici.
Restano fuori quelli per cui il SATCAT dice che non ce ne sono (colonna DATA_STATUS_CODE: NCE, NIE, NEA), quasi tutti militari:
il sito li mostra con la scritta «posizione indicativa».

Per pesare poco su CelesTrak (https://celestrak.org/usage-policy.php): un giro al giorno al massimo, in CSV compresso, una richiesta ogni
due secondi, prima quelle che ne coprono di più (un nome serve se porta abbastanza satelliti utili rispetto a tutti gli oggetti con quel
nome, detriti compresi), poi le richieste singole che stanno nelle 160 del giro: prima i satelliti di cui non c'è ancora niente, dal più
pesante (Envisat, Terra…), poi quelli con gli elementi più vecchi. Al primo rifiuto (403) o a tre errori ci si ferma: quello che c'è già
resta. Un satellite rientrato esce dal file; elementi più vecchi di 60 giorni non si usano.

Uso:   python3 strumenti/aggiorna_spenti.py [--in-linea INDIRIZZO] [--solo-ripresa] [--prova]
       --solo-ripresa: prende solo il file del sito in linea, se è più recente (quando cambia il sito, senza rifare il giro)
       --prova: fa le richieste e stampa il risultato, ma non scrive
Serve solo Python 3. Esce con 0 anche quando non c'è niente da fare, con 1 se le fonti non rispondono (il file di prima resta).
"""
import argparse, collections, csv, datetime, io, json, pathlib, re, sys, time, urllib.error, urllib.parse

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import aggiorna_tle as T
import fonti

RADICE = pathlib.Path(__file__).resolve().parent.parent
FILE = RADICE / 'data' / 'spenti.json'
CATALOGO = RADICE / 'data' / 'gcat.json'            # masse, per dare la precedenza ai satelliti più grandi
API = 'https://celestrak.org/NORAD/elements/gp.php?'
ORE_MINIME = 20            # fra un giro e l'altro
ETA_MASSIMA = 60           # giorni: oltre, gli elementi di un satellite spento non dicono più dov'è
MAX_RICHIESTE, MAX_NOMI, MAX_LANCI = 160, 40, 30    # per giro; quelle che nomi e lanci non usano vanno ai satelliti presi uno alla volta
PAUSA = 2.0                # secondi fra due richieste
RESA_NOME = 25             # oggetti ricevuti per ogni satellite utile: oltre non conviene


def da_cercare(satcat, attivi):
    """{numero: (nome, lancio)} dei carichi utili in orbita terrestre con elementi pubblici, fuori dal gruppo «active»."""
    out = {}
    for r in satcat:
        n = r.get('NORAD_CAT_ID', '')
        if not n.isdigit() or r.get('OBJECT_TYPE') != 'PAY' or r.get('DECAY_DATE') or r.get('ORBIT_CENTER') != 'EA' or int(n) in attivi or int(n) > 339999:
            continue
        if (r.get('ORBIT_TYPE') or 'ORB') not in ('ORB', '') or (r.get('DATA_STATUS_CODE') or '').strip():
            continue
        out[int(n)] = ((r.get('OBJECT_NAME') or '').strip().upper(), (r.get('OBJECT_ID') or '')[:8])
    return out


def masse(percorso=CATALOGO):
    """{numero: kg al lancio} dal catalogo storico del sito; vuoto se il file non c'è."""
    try:
        return {r[0]: r[10] for r in json.loads(pathlib.Path(percorso).read_text(encoding='utf-8'))['rows'] if r[0] > 0}
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return {}


def piano(servono, satcat, eta, kg=None):
    """Richieste da fare, nell'ordine: [(tipo, valore, utili attesi)]. eta: numero -> giorni degli elementi già in mano; kg: numero -> massa."""
    restano = {n: v for n, v in servono.items() if eta.get(n, 1e9) > 2.5}          # quelli freschi possono aspettare il prossimo giro
    if not restano:
        return []
    piano_, orbita = [('SPECIAL', 'GPZ-PLUS', 0)], collections.Counter()
    nomi = [(r.get('OBJECT_NAME') or '').upper() for r in satcat if not r.get('DECAY_DATE') and r.get('ORBIT_CENTER') == 'EA' and not (r.get('DATA_STATUS_CODE') or '').strip()]
    parole = collections.Counter(re.split(r'[\s\-(/]', v[0])[0] for v in restano.values())
    parole = {p: k for p, k in parole.items() if len(p) >= 3 and k >= 3}
    for p in parole:
        orbita[p] = sum(p in n for n in nomi)
    fatte = 0
    for p, _ in sorted(parole.items(), key=lambda x: (-x[1], x[0])):
        utili = [n for n, v in restano.items() if p in v[0]]
        if len(utili) < 3 or orbita[p] > RESA_NOME * len(utili) or fatte >= MAX_NOMI:
            continue
        piano_.append(('NAME', p, len(utili)))
        fatte += 1
        for n in utili:
            del restano[n]
    lanci = collections.Counter(v[1] for v in restano.values() if re.match(r'^\d{4}-\d{3}$', v[1]))
    for sigla, k in sorted(lanci.items(), key=lambda x: (-x[1], x[0]))[:MAX_LANCI]:
        if k < 2:
            break
        piano_.append(('INTDES', sigla, k))
        for n in [n for n, v in restano.items() if v[1] == sigla]:
            del restano[n]
    kg = kg or {}
    for n in sorted(restano, key=lambda n: (-eta.get(n, 1e9), -kg.get(n, 0), n))[:MAX_RICHIESTE - len(piano_)]:
        piano_.append(('CATNR', str(n), 1))
    return piano_


def leggi_csv(testo):
    """CSV di CelesTrak (stessi nomi di campo dell'OMM in JSON) -> {numero: (riga 1, riga 2)}."""
    if not testo.lstrip().startswith('OBJECT_NAME'):
        return {}
    t, n, _ = T.controlla(T.omm_a_tle(json.dumps(list(csv.DictReader(io.StringIO(testo))))))
    righe = t.split('\n')
    return {fonti.da_alfa5(righe[i + 1][2:7]): (righe[i + 1], righe[i + 2]) for i in range(0, 3 * n, 3)}


def raccogli(richieste, servono, prendi, log=print, pausa=PAUSA):
    """Fa le richieste e restituisce (elementi trovati, richieste riuscite, motivo se si è fermato prima)."""
    trovati, riuscite, errori = {}, 0, 0
    for k, (tipo, valore, attesi) in enumerate(richieste):
        if k:
            time.sleep(pausa)
        try:
            nuovi = leggi_csv(prendi(API + urllib.parse.urlencode({tipo: valore, 'FORMAT': 'csv'})))
        except urllib.error.HTTPError as e:
            if e.code == 404:                                     # nessun elemento per questa richiesta: non è un guasto, ma non insistere
                errori += 0.25
            elif e.code in (301, 403, 429, 500, 503):
                return trovati, riuscite, 'CelesTrak risponde %d a %s=%s' % (e.code, tipo, valore)
            else:
                errori += 1
            nuovi = {}
        except Exception as e:
            errori += 1
            nuovi = {}
            log('%s=%s: %s' % (tipo, valore, str(e)[:100]))
        else:
            riuscite += 1
        utili = {n: v for n, v in nuovi.items() if n in servono}
        trovati.update(utili)
        if tipo != 'CATNR':
            log('%-8s %-12s %5d oggetti, %4d utili (attesi %d)' % (tipo, valore, len(nuovi), len(utili), attesi))
        if errori >= 3:
            return trovati, riuscite, 'troppi errori'
    return trovati, riuscite, ''


def unisci(vecchi, nuovi, servono, adesso):
    """Elementi più recenti per ogni satellite ancora utile, non più vecchi di ETA_MASSIMA giorni."""
    limite, out = adesso - datetime.timedelta(days=ETA_MASSIMA), {}
    for fonte in (vecchi, nuovi):
        for n, (a, b) in fonte.items():
            if n in servono and T.epoca(a) >= limite and (n not in out or T.epoca(a) >= T.epoca(out[n][0])):
                out[n] = (a, b)
    return dict(sorted(out.items()))


def leggi(testo):
    d = json.loads(testo)
    if d.get('v') != 1 or not isinstance(d.get('tle'), list) or len(d['tle']) % 2:
        raise ValueError('formato inatteso')
    return d, {fonti.da_alfa5(d['tle'][i][2:7]): (d['tle'][i], d['tle'][i + 1]) for i in range(0, len(d['tle']), 2)}


def componi(tutti, senza, adesso):
    return {'v': 1, 'updated': adesso.strftime('%Y-%m-%dT%H:%M:%SZ'), 'source': 'CelesTrak (elementi GP dei satelliti non attivi)',
            'count': len(tutti), 'senza_elementi': senza, 'tle': [r for v in tutti.values() for r in v]}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--file', default=str(FILE))
    ap.add_argument('--tle', default=str(RADICE / 'data' / 'active.txt'))
    ap.add_argument('--in-linea', default='', metavar='INDIRIZZO')
    ap.add_argument('--solo-ripresa', action='store_true')
    ap.add_argument('--prova', action='store_true')
    ap.add_argument('--forza', action='store_true', help='anche se l\'ultimo giro è recente')
    arg = ap.parse_args()
    percorso, adesso = pathlib.Path(arg.file), datetime.datetime.now(datetime.timezone.utc)
    prima, vecchi = {}, {}
    try:
        prima, vecchi = leggi(percorso.read_text(encoding='utf-8'))
    except Exception:
        pass
    if arg.in_linea:
        try:
            testo = fonti.scarica(arg.in_linea.rstrip('/') + '/data/spenti.json', 60)
            linea, el = leggi(testo)
            if linea['updated'] > prima.get('updated', ''):
                prima, vecchi = linea, el
                if not arg.prova:
                    percorso.write_text(testo, encoding='utf-8')
                print('Ripresi dal sito in linea gli elementi del %s (%d satelliti)' % (linea['updated'], len(el)))
        except Exception as e:
            print('Sito in linea: niente da riprendere (%s)' % str(e)[:100])
    if arg.solo_ripresa:
        return 0
    if prima.get('updated') and not arg.forza:
        ore = (adesso - datetime.datetime.fromisoformat(prima['updated'].replace('Z', '+00:00'))).total_seconds() / 3600
        if ore < ORE_MINIME:
            print('Ultimo giro %.1f ore fa: aspetto le %d' % (ore, ORE_MINIME))
            return 0
    try:
        cat = fonti.satcat()
    except RuntimeError as e:
        print(e)
        return 1
    attivi = fonti.numeri_tle(arg.tle)
    if len(attivi) < T.MINIMO:
        print('Catalogo degli attivi incompleto (%d): non faccio niente' % len(attivi))
        return 1
    servono, naif = da_cercare(cat, attivi), adesso.replace(tzinfo=None)
    eta = {n: (naif - T.epoca(v[0])).total_seconds() / 86400 for n, v in vecchi.items()}
    richieste = piano(servono, cat, eta, masse())
    print('%d satelliti spenti con elementi pubblici, %d già in mano, %d richieste' % (len(servono), len(set(vecchi) & set(servono)), len(richieste)))
    trovati, riuscite, stop = raccogli(richieste, servono, fonti.scarica)
    if stop:
        print('::warning::Satelliti spenti: giro interrotto (%s)' % stop)
    if richieste and not riuscite:
        return 1
    tutti = unisci(vecchi, trovati, servono, naif)
    print('Elementi di %d satelliti spenti su %d; %d nuovi in questo giro' % (len(tutti), len(servono), len(trovati)))
    if len(tutti) < 0.7 * len(set(vecchi) & set(servono)):
        print('Troppi satelliti in meno di prima: tengo il file com\'è')
        return 1
    if not arg.prova:
        percorso.write_text(json.dumps(componi(tutti, len(servono) - len(tutti), adesso), ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
        print('Scritto', percorso)
    return 0


if __name__ == '__main__':
    sys.exit(main())
