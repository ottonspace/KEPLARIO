#!/usr/bin/env python3
"""I satelliti che si vedono a occhio nudo: data/luminosi.json, per la pagina «Stasera sopra di te».

Il catalogo del sito ha quasi 17 000 satelliti, ma a occhio nudo se ne vedono poche centinaia: stazioni spaziali, grandi satelliti attivi o
spenti e stadi di razzo rimasti in orbita. Questo strumento li sceglie e dà a ognuno una magnitudine di riferimento: quella che avrebbe a
1000 km da chi guarda, con il Sole di lato (angolo di fase di 90°). Da lì la pagina ricava quella di ogni passaggio.

Da dove vengono i satelliti:
 1. data/active.txt e data/spenti.json (gli elementi già pubblicati dal sito), con le dimensioni di data/gcat.json;
 2. gli stadi di razzo del gruppo «visual» di CelesTrak (i 150 oggetti più luminosi): nel catalogo dei satelliti non ci sono;
 3. i «treni» di Starlink appena lanciati, dal gruppo «last-30-days» di CelesTrak: finché volano bassi e in fila.

Da dove viene la magnitudine di riferimento:
 - misurata: le stazioni, Hubble, Envisat e gli stadi Zenit-2 (Heavens-Above, «intrinsic brightness»); i BlueBird (Mallama e altri, arXiv
   2505.05820: 3,84 i primi cinque, 1,3 in meno i seguenti, tre volte più grandi); gli Starlink appena lanciati (Mallama e altri, arXiv
   2405.12007: 4,58 sotto i 357 km; più in alto si girano e diventano troppo deboli);
 - stimata dalle dimensioni per tutti gli altri: una sfera diffondente con l'area media del veicolo, che riflette il 20% della luce se è un
   satellite e il 60% se è uno stadio (il valore che ridà la magnitudine misurata degli Zenit-2). Può sbagliare di una magnitudine.
Restano fuori le grandi costellazioni al lavoro (Starlink, OneWeb, Kuiper, Qianfan, Guowang): migliaia di satelliti quasi sempre al limite.

Per «Che cos'era?» (osservazioni.html) il file porta anche la luce stimata di tutti gli altri satelliti sotto i 6000 km, campo «luce»: così un cubo di
dieci centimetri non passa per il punto luminoso che qualcuno ha visto. Per ogni magnitudine a 1000 km, arrotondata a mezza, i numeri NORAD in ordine,
scritti come differenze dal precedente.

Uso:   python3 strumenti/aggiorna_luminosi.py [--in-linea INDIRIZZO] [--prova]
Le due richieste a CelesTrak si fanno al massimo ogni ORE_GRUPPI ore: se il file di prima (o quello del sito in linea) è più giovane, stadi e treni
si riprendono da lì. Serve solo Python 3. Esce con 0 anche se CelesTrak non risponde: in quel caso stadi e treni restano quelli di prima, finché
i loro elementi non sono troppo vecchi.
"""
import argparse, csv, datetime, io, json, math, pathlib, re, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import aggiorna_tle as T
import fonti

RADICE = pathlib.Path(__file__).resolve().parent.parent
GRUPPO = 'https://celestrak.org/NORAD/elements/gp.php?GROUP=%s&FORMAT=csv'
ORE_GRUPPI = 12            # fra due richieste a CelesTrak
MAX_SATELLITI = 420        # oltre, sono comunque al limite dell'occhio nudo
LIMITE = 5.0               # magnitudine al passaggio più alto, con il Sole di lato: più deboli non si tengono
ETA_STADI, ETA_TRENI, ETA_ATTIVI = 14, 3, 20       # giorni: elementi più vecchi non danno un orario
QUOTA_ALTRI, DEBOLE = 6000, 9                     # gli altri: perigeo massimo (km), magnitudine oltre la quale è inutile distinguere
MU, RT, J2 = 398600.4418, 6378.137, 1.08262668e-3

# misurate: numero NORAD -> magnitudine a 1000 km con il Sole di lato, nome in italiano e in inglese se cambia
MISURATE = {25544: (-1.8, 'Stazione spaziale internazionale', 'International Space Station'), 48274: (0.0, 'Stazione spaziale Tiangong', 'Tiangong space station'),
            20580: (2.2, 'Hubble', ''), 27386: (3.7, 'Envisat', '')}
STARLINK_BASSO, QUOTA_STARLINK = 4.6, 357          # i treni: sotto questa quota i satelliti sono ancora «a libro aperto»
BLUEBIRD_1, BLUEBIRD_2 = 3.8, 2.5
FUORI = re.compile(r'^(STARLINK|ONEWEB|KUIPER|QIANFAN|HULIANWANG|TBA)', re.I)

# stadi di razzo: nome nel catalogo, nome del razzo, lunghezza e diametro in metri (Anselmo e Pardini, «Ranking upper stages in low Earth orbit for
# active removal», Acta Astronautica 122, 2016; terzo stadio della Soyuz: manuale di Arianespace), magnitudine misurata se c'è
STADI = [(r'^SL-16 ', 'Zenit-2', 11.5, 3.9, 2.7), (r'^SL-8 ', 'Kosmos-3M', 6.0, 2.4, 0), (r'^SL-3 ', 'Vostok', 2.84, 2.56, 0), (r'^SL-14 ', 'Tsiklon-3', 2.58, 2.25, 0),
         (r'^SL-4 ', 'Soyuz', 6.7, 2.66, 0), (r'^CZ-4', 'Lunga Marcia 4|Long March 4', 6.24, 2.9, 0), (r'^CZ-2C', 'Lunga Marcia 2C|Long March 2C', 7.5, 3.35, 0),
         (r'^CZ-2D', 'Lunga Marcia 2D|Long March 2D', 10.41, 3.35, 0), (r'^H-2A', 'H-IIA', 9.2, 4.0, 0), (r'^ARIANE 4\d', 'Ariane 4', 11.05, 2.6, 0),
         (r'^DELTA (1|2|II)\b', 'Delta II', 5.89, 1.7, 0), (r'^ATLAS 5', 'Atlas V', 12.68, 3.05, 0), (r'^ATLAS (CENTAUR|2)', 'Atlas Centaur', 10.1, 3.05, 0),
         (r'^ATLAS AGENA', 'Atlas Agena', 7.09, 1.52, 0), (r'^THOR', 'Thor', 7.1, 1.5, 0)]


def magnitudine(area, riflessa):
    """Magnitudine a 1000 km con il Sole di lato di una sfera diffondente con quest'area media (m²)."""
    return -26.74 - 2.5 * math.log10(2 / 3 * riflessa * area / (math.pi ** 2 * 1e12))


def area_satellite(lung, diam, span, forma):
    """Area media vista da tutte le direzioni (un quarto della superficie), con le stesse regole di scGcat nella pagina."""
    tondo = forma in ('a', 's', 'c', 'k')
    d = (diam or lung) * (math.sqrt(math.pi) / 2 if tondo else 1)
    l = d if forma in ('a', 's') else (lung or diam)
    if not (d > 0 and l > 0):
        return 0.0
    ala = (span - d) / 2 if not tondo and span > 1.2 * diam and span > 1.05 * lung else 0.0
    return d * l + d * d / 2 + min(ala / 3, 2.6) * ala


def stadio(nome):
    """(nome it, nome en, magnitudine, stima) di uno stadio, dal nome nel catalogo."""
    for modello, razzo, lung, diam, misurata in STADI:
        if re.match(modello, nome):
            it, _, en = razzo.partition('|')
            m = misurata or magnitudine((math.pi * lung * diam + math.pi * diam ** 2 / 2) / 4, 0.6)
            return it, en, round(m, 1), 0 if misurata else 1
    altro = re.sub(r'\s*\bR/B.*$', '', nome).strip()
    cz = re.match(r'CZ-(\w+)', altro)
    return ('Lunga Marcia ' + cz.group(1), 'Long March ' + cz.group(1), 4.2, 1) if cz else (altro.title() or 'Razzo', '', 4.2, 1)


# ---------- elementi

def elementi(l1, l2):
    """Quota media e di perigeo (km), epoca e angoli medi (°) con le loro derivate secolari (° al giorno), da un TLE."""
    n, e, i = float(l2[52:63]) * 2 * math.pi / 86400, float('0.' + l2[26:33].strip()), math.radians(float(l2[8:16]))
    a = (MU / n ** 2) ** (1 / 3)
    f = 1.5 * J2 * (RT / (a * (1 - e * e))) ** 2 * n
    al_giorno = 86400 * 180 / math.pi
    return {'a': a - RT, 'hp': a * (1 - e) - RT, 'i': float(l2[8:16]), 'O': float(l2[17:25]), 'u': float(l2[34:42]) + float(l2[43:51]), 't': T.epoca(l1),
            'dO': -f * math.cos(i) * al_giorno, 'du': (n + f * (2 - 2.5 * math.sin(i) ** 2) + f * math.sqrt(1 - e * e) * (1 - 1.5 * math.sin(i) ** 2)) * al_giorno}


def angoli(x, quando):
    """Nodo e argomento di latitudine medi portati a un altro istante."""
    g = (quando - x['t']).total_seconds() / 86400
    return (x['O'] + x['dO'] * g) % 360, (x['u'] + x['du'] * g) % 360


def distanza(a, b):
    return abs((a - b + 180) % 360 - 180)


def attraccati(voci, stazioni):
    """Numeri dei veicoli che volano insieme a una stazione (moduli, navette attraccate): si vedono come una cosa sola."""
    fuori = set()
    for s in stazioni:
        if s not in voci:
            continue
        x = voci[s]
        for n, y in voci.items():
            if n == s or abs(y['i'] - x['i']) > 0.03 or abs(y['a'] - x['a']) > 8:
                continue
            t = max(x['t'], y['t'])
            (O1, u1), (O2, u2) = angoli(x, t), angoli(y, t)
            if distanza(O1, O2) < 0.15 and distanza(u1, u2) < 0.8:
                fuori.add(n)
    return fuori


def treni(terne, date, adesso):
    """Gruppi di Starlink appena lanciati che volano in fila: [[lancio, nome, data, magnitudine, [[riga 1, riga 2], …]], …]."""
    per_lancio = {}
    for nome, l1, l2 in terne:
        if nome.upper().startswith('STARLINK') and (adesso - T.epoca(l1)).total_seconds() < ETA_TRENI * 86400:
            per_lancio.setdefault(l1[9:14], []).append((l1, l2))
    out = []
    for lancio, righe in sorted(per_lancio.items(), reverse=True):
        x = [elementi(a, b) for a, b in righe]
        t = max(v['t'] for v in x)
        u = sorted((angoli(v, t)[1], k) for k, v in enumerate(x) if v['a'] < QUOTA_STARLINK)
        if len(u) < 10:
            continue
        # la fila: si parte dal vuoto più grande e si tengono i satelliti a meno di 5° (80 secondi) dal precedente
        salti = [((u[(k + 1) % len(u)][0] - u[k][0]) % 360, k) for k in range(len(u))]
        inizio = (max(salti)[1] + 1) % len(u)
        giro, file_, prima = [u[(inizio + k) % len(u)] for k in range(len(u))], [[]], None
        for ang, k in giro:
            if prima is not None and (ang - prima) % 360 > 5:
                file_.append([])
            file_[-1].append(k)
            prima = ang
        fila = max(file_, key=len)
        if len(fila) < 10:
            continue
        anno = int(lancio[:2])
        sigla = '%d-%s' % ((2000 if anno < 57 else 1900) + anno, lancio[2:5])
        out.append([sigla, 'Starlink', date.get(sigla, [''])[0], STARLINK_BASSO, [list(righe[k]) for k in fila]])
    return out


# ---------- raccolta

def terne_tle(testo):
    r = [x.rstrip() for x in testo.replace('\r', '').split('\n')]
    return [(r[k].strip(), r[k + 1], r[k + 2]) for k in range(len(r) - 2) if r[k + 1].startswith('1 ') and r[k + 2].startswith('2 ') and not r[k].startswith(('1 ', '2 '))]


def terne_csv(testo):
    """Un gruppo GP in CSV di CelesTrak → terne nome, riga 1, riga 2 (stessa conversione del catalogo)."""
    righe = list(csv.DictReader(io.StringIO(testo)))
    if not righe or 'MEAN_MOTION' not in righe[0]:
        raise ValueError('risposta inattesa: ' + testo[:80].replace('\n', ' '))
    return terne_tle(T.controlla(T.omm_a_tle(json.dumps(righe)))[0])


def scegli(attivi, spenti, misure, stadi, adesso):
    """Satelliti e stadi abbastanza luminosi, dal più luminoso: [[numero, nome, nome inglese, tipo, magnitudine, stima, riga 1, riga 2], …]."""
    voci, x = {}, {}
    for terne, spento in ((attivi, False), (spenti, True)):
        for nome, l1, l2 in terne:
            n = fonti.da_alfa5(l1[2:7])
            g = misure.get(n)
            if not n or n in voci or (n not in MISURATE and (FUORI.match(nome) or g and FUORI.match(g[0]))):
                continue
            if n in MISURATE:
                m, it, en = MISURATE[n]
                stima = 0
            elif re.match(r'SPACEMOBILE-(\d+)', nome) or nome.startswith('BLUEWALKER'):
                k = re.match(r'SPACEMOBILE-(\d+)', nome)
                k = int(k.group(1)) if k else 0
                m, it, en, stima = (BLUEBIRD_2, 'BlueBird %d' % k, '', 1) if k > 5 else (BLUEBIRD_1, 'BlueBird %d' % k if k else 'BlueWalker 3', '', 0 if k else 1)
            else:
                area = area_satellite(*g[1:5]) if g else 0
                if not area:
                    continue
                m, it, en, stima = magnitudine(area, 0.2), g[0] or nome, '', 1
            voci[n], x[n] = [n, it, en, 's', round(m, 1), stima, l1, l2], elementi(l1, l2)
    for n in attraccati(x, (25544, 48274)):
        voci.pop(n, None)
    for nome, l1, l2 in stadi:
        n = fonti.da_alfa5(l1[2:7])
        if n and n not in voci:
            it, en, m, stima = stadio(nome)
            voci[n], x[n] = [n, it, en, 'r', m, stima, l1, l2], elementi(l1, l2)
    scelti = []
    for n, v in voci.items():
        eta = (adesso - x[n]['t']).total_seconds() / 86400
        if eta < (ETA_STADI if v[3] == 'r' else ETA_ATTIVI) and x[n]['hp'] > 120:
            luce = v[4] + 5 * math.log10(x[n]['hp'] / 1000)
            if luce <= LIMITE:
                scelti.append((luce, v))
    scelti.sort(key=lambda s: (s[0], s[1][0]))
    return [v for _, v in scelti[:MAX_SATELLITI]]


def luce_degli_altri(terne, misure, scelti):
    """{magnitudine a 1000 km, arrotondata a mezza: numeri NORAD come differenze} dei satelliti fuori dall'elenco, senza le grandi costellazioni."""
    visti, gruppi = {v[0] for v in scelti}, {}
    for nome, l1, l2 in terne:
        n = fonti.da_alfa5(l1[2:7])
        g = misure.get(n)
        area = area_satellite(*g[1:5]) if g else 0
        if not n or n in visti or not area or FUORI.match(nome) or FUORI.match(g[0]) or elementi(l1, l2)['hp'] > QUOTA_ALTRI:
            continue
        visti.add(n)
        gruppi.setdefault(min(DEBOLE, round(magnitudine(area, 0.2) * 2) / 2), []).append(n)
    return {'%g' % m: [b - a for a, b in zip([0] + sorted(v), sorted(v))] for m, v in sorted(gruppi.items())}


def leggi(testo):
    d = json.loads(testo)
    if d.get('v') != 1 or not isinstance(d.get('sat'), list) or not isinstance(d.get('treni'), list):
        raise ValueError('formato inatteso')
    return d


def ora(t):
    return t.strftime('%Y-%m-%dT%H:%M:%SZ')


def ore_da(testo, adesso):
    try:
        return (adesso - datetime.datetime.strptime(testo, '%Y-%m-%dT%H:%M:%SZ')).total_seconds() / 3600
    except (TypeError, ValueError):
        return 1e9


def main(argv=None, prendi=fonti.scarica, adesso=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--cartella', default=str(RADICE / 'data'))
    ap.add_argument('--in-linea', default='', metavar='INDIRIZZO')
    ap.add_argument('--prova', action='store_true', help='fa tutto ma non scrive')
    arg = ap.parse_args(argv)
    dati, adesso = pathlib.Path(arg.cartella), adesso or datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    f = dati / 'luminosi.json'
    prima = {'gruppi': '', 'sat': [], 'treni': []}
    try:
        prima = leggi(f.read_text(encoding='utf-8'))
    except Exception:
        pass
    if arg.in_linea:
        try:
            linea = leggi(fonti.in_linea(arg.in_linea, 'data/luminosi.json', prendi=None if prendi is fonti.scarica else prendi))
            if linea.get('gruppi', '') > prima.get('gruppi', ''):
                prima = linea
                print('Stadi e treni del sito in linea, del %s' % linea['gruppi'])
        except Exception as e:
            print('Sito in linea: niente da riprendere (%s)' % str(e)[:100])

    stadi = [(v[1] if v[2] == '' else v[2], v[6], v[7]) for v in prima['sat'] if v[3] == 'r']
    vecchi = {fonti.da_alfa5(v[6][2:7]): v for v in prima['sat'] if v[3] == 'r'}
    file_treni, gruppi = prima['treni'], prima.get('gruppi', '')
    nuovi = None
    if ore_da(gruppi, adesso) >= ORE_GRUPPI:
        try:
            visual, recenti = terne_csv(prendi(GRUPPO % 'visual')), terne_csv(prendi(GRUPPO % 'last-30-days'))
            nuovi = [t for t in visual if re.search(r'\bR/B\b', t[0]) or re.match(r'ATLAS CENTAUR|ARIANE', t[0])]
            date = {}
            try:
                date = json.loads((dati / 'lanci.json').read_text(encoding='utf-8'))['l']
            except Exception:
                pass
            file_treni, gruppi = treni(recenti, date, adesso), ora(adesso)
            print('CelesTrak: %d stadi di razzo fra i %d oggetti più luminosi, %d treni di Starlink in %d oggetti dell\'ultimo mese' % (len(nuovi), len(visual), len(file_treni), len(recenti)))
        except Exception as e:
            print('::warning::Stadi e treni non aggiornati (%s): restano quelli del %s' % (str(e)[:120], gruppi or 'mai'))
    file_treni = [t for t in file_treni if t[4] and (adesso - T.epoca(t[4][0][0])).total_seconds() < ETA_TRENI * 86400]

    attivi = terne_tle((dati / 'active.txt').read_text(encoding='utf-8'))
    if len(attivi) < T.MINIMO:
        print('Catalogo degli attivi incompleto (%d): non faccio niente' % len(attivi))
        return 1
    spenti, misure = [], {}
    try:
        d = json.loads((dati / 'spenti.json').read_text(encoding='utf-8'))['tle']
        spenti = [('', d[k], d[k + 1]) for k in range(0, len(d), 2)]
    except Exception as e:
        print('Senza satelliti spenti (%s)' % str(e)[:80])
    try:
        for r in json.loads((dati / 'gcat.json').read_text(encoding='utf-8'))['rows']:
            if r[11] or r[12]:
                misure[r[0]] = (r[2], r[11] / 10, r[12] / 10, r[13] / 10, r[14])
    except Exception as e:
        print('Senza dimensioni (%s)' % str(e)[:80])
    if nuovi is None:                                  # gli stadi di prima hanno già nome e magnitudine: si tengono come sono
        sat = scegli(attivi, spenti, misure, [], adesso)
        tenuti = [v for v in vecchi.values() if (adesso - T.epoca(v[6])).total_seconds() < ETA_STADI * 86400]
        luce = lambda v: v[4] + 5 * math.log10(max(120, elementi(v[6], v[7])['hp']) / 1000)
        sat = sorted(sat + tenuti, key=lambda v: (luce(v), v[0]))[:MAX_SATELLITI]
    else:
        sat = scegli(attivi, spenti, misure, nuovi, adesso)
    if not any(v[0] == 25544 for v in sat):
        print('Manca la Stazione spaziale: tengo il file di prima')
        return 1
    doc = {'v': 1, 'updated': ora(adesso), 'gruppi': gruppi, 'source': 'CelesTrak (elementi GP), GCAT di J. McDowell (dimensioni, CC BY 4.0), Heavens-Above e A. Mallama (magnitudini misurate)', 'sat': sat, 'treni': file_treni,
           'luce': luce_degli_altri(attivi + spenti, misure, sat)}
    testo = json.dumps(doc, ensure_ascii=False, separators=(',', ':')) + '\n'
    print('%d satelliti e %d stadi luminosi, %d treni; la luce di altri %d satelliti; %d kB' % (sum(v[3] == 's' for v in sat), sum(v[3] == 'r' for v in sat), len(file_treni), sum(map(len, doc['luce'].values())), len(testo) // 1024))
    if not arg.prova:
        f.write_text(testo, encoding='utf-8')
        print('Scritto', f)
    return 0


if __name__ == '__main__':
    sys.exit(main())
