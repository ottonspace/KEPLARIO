#!/usr/bin/env python3
"""Trova da solo i veicoli nuovi oltre l'orbita bassa e li aggiunge alle sonde del sito: data/sonde_scoperte.json.

Il catalogo dei satelliti terrestri (aggiorna_tle.py) prende già da solo ogni satellite nuovo, perché scarica il gruppo
"active" di CelesTrak. Le sonde invece vengono da JPL Horizons, che non ha un elenco di "sonde attive": per questo fino
a dicembre 2026 erano un elenco scritto a mano in aggiorna_sonde.py, e un veicolo appena lanciato (per esempio il
telescopio Nancy Grace Roman, in viaggio verso L2 dal 30 agosto 2026) restava fuori finché qualcuno non lo aggiungeva.

Questo strumento incrocia due elenchi pubblici, ogni giorno:
 1. il SATCAT di CelesTrak: ogni oggetto lanciato, con stato operativo, centro dell'orbita (EA Terra, EL1/EL2 punti di
    Lagrange Sole-Terra, MO Luna, MA Marte, SU Sole, ...) e designazione internazionale COSPAR;
 2. l'elenco dei corpi di Horizons (COMMAND='MB'), dove ogni veicolo con effemeridi ha un numero negativo e, quasi
    sempre, la stessa designazione COSPAR.
Un carico utile operativo (stato +, P, B, S o X, non rientrato) che sta fuori dall'orbita terrestre, oppure in orbita
terrestre ma senza elementi TLE pubblici (come TESS), e che Horizons conosce, diventa una sonda del sito.
Prima di aggiungerlo si chiede a Horizons dove si trova oggi e fino a quando ha effemeridi: un veicolo che Horizons non
segue più non entra. Il tipo si decide dalla posizione vera, non dal SATCAT (che resta a lungo indietro: Roman vi risulta
ancora "SU" quando è già a L2):
   entro 3 milioni di km dalla Terra, vicino alla congiungente Sole-Terra  -> tipo "L", punto 1 o 2;
   legato alla Luna, a Marte, a Venere, a Mercurio o a Giove               -> tipo "fit" attorno a quel corpo;
   legato alla Terra (orbita alta senza TLE)                               -> tipo "kep" attorno alla Terra;
   altrimenti                                                              -> tipo "kep" attorno al Sole.
Le sonde già nell'elenco di aggiorna_sonde.py (stesso numero Horizons) non si toccano. Un veicolo scoperto una volta
resta nel file anche se un giorno le fonti non rispondono; il suo tipo si ricalcola a ogni passaggio.

La scheda (nome, operatore, data di lancio, una riga di descrizione in italiano e in inglese) viene da
strumenti/sonde_schede.json se lì c'è una scheda scritta a mano per quel numero Horizons, altrimenti si compone dai dati
del SATCAT e di Horizons, senza inventare nulla.

Gli oggetti fuori dall'orbita terrestre che Horizons non segue (molte sonde cinesi, per esempio) non si possono mostrare
con dati veri: finiscono nell'elenco "mancanti" del file e nel riepilogo del flusso su GitHub, così si vede cosa manca.

Uso:   python3 strumenti/scopri_sonde.py                 (dalla cartella del sito)
       python3 strumenti/scopri_sonde.py --prova         (scarica e stampa, non scrive)
       python3 strumenti/scopri_sonde.py --cache CARTELLA (salva e riusa le risposte, per provare senza pesare sui server)
       python3 strumenti/scopri_sonde.py --satcat F --mb F --posizioni F   (dati da file, senza rete: per le prove)
Serve solo Python 3, senza librerie aggiuntive. Esce con 0 se il file è aggiornato, con 1 se le fonti non hanno risposto
(il file di prima resta com'è).
"""
import argparse, csv, datetime, hashlib, io, json, math, os, pathlib, re, sys, time, urllib.parse, urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import aggiorna_sonde as S

RADICE = pathlib.Path(__file__).resolve().parent.parent
AGENTE = 'keplario/1.0 (scoperta giornaliera delle sonde nuove)'
FILE = RADICE / 'data' / 'sonde_scoperte.json'
SCHEDE = RADICE / 'strumenti' / 'sonde_schede.json'
FONTI_SATCAT = [
    ('CelesTrak', 'https://celestrak.org/pub/satcat.csv'),
    ('CelesTrak (copia caelo-works/tle-mirror)', 'https://raw.githubusercontent.com/caelo-works/tle-mirror/main/tle/satcat.csv'),
]
URL_MB = S.API + "?format=text&COMMAND='MB'"

STATI_ATTIVI = {'+', 'P', 'B', 'S', 'X'}       # operativo, in parte, di riserva, di scorta, missione estesa (legenda SATCAT)
CENTRI_FUORI = {'EL1', 'EL2', 'MO', 'MA', 'SU', 'VE', 'ME', 'JU', 'SA', 'EM', 'SS'}
CENTRO_DI = {'MO': 'moon', 'MA': 'mars', 'VE': 'venus', 'ME': 'mercury', 'JU': 'jupiter'}
ORBITER = ['moon', 'mars', 'venus', 'mercury', 'jupiter']          # corpi attorno a cui la pagina sa propagare un "fit"
DIST_L = (0.8e6, 3.0e6)                        # km dalla Terra: fascia dei punti L1 e L2 Sole-Terra (1,5 milioni di km)
ANGOLO_L = 35.0                                # gradi al massimo fra veicolo e congiungente Sole-Terra (orbite di alone ampie)

PAESI = {'US': ('Stati Uniti', 'United States'), 'ESA': ('ESA', 'ESA'), 'JPN': ('Giappone', 'Japan'), 'PRC': ('Cina', 'China'),
         'IND': ('India', 'India'), 'CIS': ('Russia', 'Russia'), 'SKOR': ('Corea del Sud', 'South Korea'), 'UAE': ('Emirati Arabi Uniti', 'United Arab Emirates'),
         'FR': ('Francia', 'France'), 'GER': ('Germania', 'Germany'), 'IT': ('Italia', 'Italy'), 'UK': ('Regno Unito', 'United Kingdom'),
         'CA': ('Canada', 'Canada'), 'ISRA': ('Israele', 'Israel'), 'LUXE': ('Lussemburgo', 'Luxembourg'), 'SAUD': ('Arabia Saudita', 'Saudi Arabia'),
         'NOR': ('Norvegia', 'Norway'), 'AB': ('Arab Satellite Communications Organization', 'Arab Satellite Communications Organization')}
MESI_IT = 'gen feb mar apr mag giu lug ago set ott nov dic'.split()
MESI_EN = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()
LUOGO = {'L': ('attorno al punto L%d Sole-Terra', 'around the Sun-Earth L%d point'),
         'moon': ('in orbita attorno alla Luna', 'orbiting the Moon'), 'mars': ('in orbita attorno a Marte', 'orbiting Mars'),
         'venus': ('in orbita attorno a Venere', 'orbiting Venus'), 'mercury': ('in orbita attorno a Mercurio', 'orbiting Mercury'),
         'jupiter': ('in orbita attorno a Giove', 'orbiting Jupiter'), 'earth': ('in orbita terrestre alta, senza elementi TLE pubblici', 'in a high Earth orbit with no public TLE elements'),
         'sun': ('in orbita attorno al Sole', 'orbiting the Sun')}


# ---------------------------------------------------------------- rete (con cache facoltativa)

class Rete:
    def __init__(self, cache=None):
        self.cache = pathlib.Path(cache) if cache else None
        if self.cache:
            self.cache.mkdir(parents=True, exist_ok=True)

    def testo(self, url, timeout=120):
        f = self.cache / (hashlib.sha1(url.encode()).hexdigest()[:16] + '.txt') if self.cache else None
        if f and f.exists():
            return f.read_text(encoding='utf-8')
        ultimo = None
        for n in range(3):
            try:
                rich = urllib.request.Request(url, headers={'User-Agent': AGENTE})
                with urllib.request.urlopen(rich, timeout=timeout) as r:
                    t = r.read().decode('utf-8', 'replace')
                if 'horizons' in url:
                    time.sleep(0.5)                # Horizons chiede di non sovrapporre le richieste
                if f:
                    f.write_text(t, encoding='utf-8')
                return t
            except Exception as e:
                ultimo = e
                time.sleep(4 * (n + 1))
        raise RuntimeError('%s non raggiungibile: %s' % (url.split('/')[2], ultimo))


# ---------------------------------------------------------------- lettura delle fonti

def leggi_satcat(testo):
    righe = list(csv.DictReader(io.StringIO(testo)))
    if len(righe) < 50000 or 'ORBIT_CENTER' not in righe[0]:
        raise RuntimeError('SATCAT incompleto o in un formato inatteso (%d righe)' % len(righe))
    return righe


def leggi_mb(testo):
    """Elenco dei corpi di Horizons -> {numero: (nome, cospar, alias)} solo per i veicoli (numeri negativi)."""
    out = {}
    for r in testo.splitlines():
        m = re.match(r'^\s*(-\d+)\s{2}(.{35})(\d{4}-\d{2,3}[A-Z]{1,3})?\s*(.*)$', r)
        if not m:
            continue
        nome = re.sub(r'\s*\((spacecraft|spacecr\w*|space\w*|s)\)?\s*$', '', m.group(2).strip(), flags=re.I).strip()
        nome = re.sub(r'\s*\(s(p(a(c(e(c(r(a(f(t)?)?)?)?)?)?)?)?)?$', '', nome, flags=re.I).strip()
        if not nome or re.search(r'\b(simulation|debris|NEOCP|booster|stage|centaur|RB|SRC|impactor|fragment)\b', m.group(2), re.I):
            continue
        out[m.group(1)] = (nome, m.group(3) or '', m.group(4).strip())
    if len(out) < 50:
        raise RuntimeError('elenco dei corpi di Horizons incompleto (%d veicoli)' % len(out))
    return out


def norad_tle(percorso):
    """Numeri di catalogo presenti in data/active.txt (anche in forma Alpha-5)."""
    out = set()
    try:
        for r in pathlib.Path(percorso).read_text(encoding='utf-8').splitlines():
            if r.startswith('1 ') and len(r) > 7:
                s = r[2:7]
                if s[0].isalpha():
                    s = str('ABCDEFGHJKLMNPQRSTUVWXYZ'.index(s[0]) + 10) + s[1:]
                if s.strip().isdigit():
                    out.add(int(s))
    except Exception:
        pass
    return out


def semplice(s):
    return re.sub(r'[^A-Z0-9]', '', s.upper())


def abbina(sat, mb):
    """Numero Horizons del carico utile del SATCAT: stessa designazione COSPAR, oppure stesso nome."""
    cospar = sat['OBJECT_ID'].strip()
    for k, (nome, cos, alias) in mb.items():
        if cos and cos == cospar:
            return k
    n = semplice(re.sub(r'\(.*?\)', '', sat['OBJECT_NAME']))
    if len(n) >= 3:
        for k, (nome, cos, alias) in mb.items():
            if not cos and (semplice(nome) == n or n in [semplice(a) for a in alias.split()]):
                return k
    return None


# ---------------------------------------------------------------- posizione di oggi

def stato_oggi(rete, cmd, centro, jd):
    """(nome, [x, y, z, vx, vy, vz]) del veicolo rispetto al centro, oppure solleva FineEffemeridi/RuntimeError."""
    par = {'format': 'text', 'COMMAND': "'%s'" % cmd, 'OBJ_DATA': 'NO', 'MAKE_EPHEM': 'YES', 'EPHEM_TYPE': 'VECTORS',
           'CENTER': "'%s'" % S.CENTRO[centro], 'REF_PLANE': 'FRAME', 'REF_SYSTEM': 'ICRF', 'OUT_UNITS': 'KM-S',
           'VEC_TABLE': '2', 'VEC_CORR': 'NONE', 'VEC_LABELS': 'NO', 'CSV_FORMAT': 'YES',
           'START_TIME': "'%s'" % S.testo_data(jd), 'STOP_TIME': "'%s'" % S.testo_data(jd + 1 / 24), 'STEP_SIZE': "'60 m'"}
    t = rete.testo(S.API + '?' + urllib.parse.urlencode(par, quote_via=urllib.parse.quote))
    nome, righe = S.leggi_risposta(t)
    return nome, list(righe[0][1:7])


def legato(r, v, corpo, sfera):
    d = math.sqrt(sum(x * x for x in r))
    return d < sfera and sum(x * x for x in v) / 2 - S.GM[corpo] / d < 0


def classifica(posizioni, sole_geo, satcat_centro):
    """Tipo del veicolo dalla posizione vera. posizioni: {corpo: (r, v)} rispetto ai centri; sole_geo: Sole visto dalla Terra."""
    sfere = dict(S.SFERA, earth=9.25e5 * 1.0)
    for corpo in ORBITER:
        if corpo in posizioni and legato(*posizioni[corpo], corpo, sfere[corpo]):
            return dict(tipo='fit', c=corpo)
    r, v = posizioni['earth']
    d = math.sqrt(sum(x * x for x in r))
    if DIST_L[0] <= d <= DIST_L[1]:
        ds = math.sqrt(sum(x * x for x in sole_geo))
        cosang = sum(a * b for a, b in zip(r, sole_geo)) / (d * ds)
        ang = math.degrees(math.acos(max(-1, min(1, abs(cosang)))))
        if ang <= ANGOLO_L:
            return dict(tipo='L', punto=1 if cosang > 0 else 2)
    if d < sfere['earth'] and legato(r, v, 'earth', 2e6):
        return dict(tipo='kep', c='earth')
    if satcat_centro in ('EL1', 'EL2') and d <= DIST_L[1]:
        return dict(tipo='L', punto=int(satcat_centro[-1]))
    return dict(tipo='kep')


# ---------------------------------------------------------------- scheda

def data_lancio(iso):
    try:
        a, m, g = (int(x) for x in iso.split('-'))
        return '%d %s %d' % (g, MESI_IT[m - 1], a), '%d %s %d' % (g, MESI_EN[m - 1], a)
    except Exception:
        return '—', '—'


def sigla_da(nome, usate):
    base = semplice(nome)[:10] or 'SONDA'
    s, k = base, 2
    while s in usate:
        s, k = base[:8] + str(k), k + 1
    return s


def scheda(cmd, nome_hz, sat, tipo, schede):
    """[nome, operatore, lancio, descrizione] in italiano e [operatore, lancio, descrizione] in inglese."""
    a_it, a_en = data_lancio(sat.get('LAUNCH_DATE', ''))
    w = schede.get(cmd) or {}
    nome = w.get('nome') or nome_hz
    op_it, op_en = PAESI.get(sat.get('OWNER', ''), (sat.get('OWNER', '') or '—',) * 2)
    op_it, op_en = w.get('op') or op_it, w.get('op_en') or w.get('op') or op_en
    luogo = LUOGO['L'] if tipo['tipo'] == 'L' else LUOGO[tipo.get('c', 'sun')]
    if tipo['tipo'] == 'L':
        luogo = (luogo[0] % tipo['punto'], luogo[1] % tipo['punto'])
    d_it = w.get('it') or ('Veicolo %s, aggiunto in automatico dal catalogo SATCAT (CelesTrak) e da JPL Horizons.' % luogo[0])
    d_en = w.get('en') or ('Spacecraft %s, added automatically from the SATCAT catalogue (CelesTrak) and JPL Horizons.' % luogo[1])
    return [nome, op_it, a_it, d_it], [op_en, a_en, d_en]


# ---------------------------------------------------------------- programma

def scopri(satcat, mb, tle, rete, jd, schede, vecchio, log=print):
    note_cmd = {s['cmd'] for s in S.SONDE_FISSE if s.get('cmd')} | {v[0] for v in PUNTI_L_FISSI.values()}
    gia = {s['cmd']: s for s in vecchio.get('sonde', [])}
    usate = {s['id'] for s in S.SONDE_FISSE} | {s['id'] for s in vecchio.get('sonde', [])}
    sonde, mancanti, visti = [], [], set()
    sole_geo = None
    for sat in satcat:
        if sat.get('OBJECT_TYPE') != 'PAY' or sat.get('OPS_STATUS_CODE') not in STATI_ATTIVI or sat.get('DECAY_DATE'):
            continue
        centro = sat.get('ORBIT_CENTER', '')
        if sat.get('ORBIT_TYPE') not in ('ORB', ''):
            continue                                            # atterrati, impatti, rientri
        try:
            norad = int(sat['NORAD_CAT_ID'])
        except ValueError:
            continue
        fuori = centro in CENTRI_FUORI
        senza_tle = centro == 'EA' and norad not in tle and sat.get('DATA_STATUS_CODE', '') == ''
        if not (fuori or senza_tle):
            continue
        cmd = abbina(sat, mb)
        if cmd is None:
            n = semplice(re.sub(r'\(.*?\)', '', sat['OBJECT_NAME']))
            if any(semplice(mb[c][0]) == n for c in note_cmd if c in mb):
                continue                                        # già nel sito con un'altra designazione (Hayabusa 2: 2014-076A e 2014-076K)
            if fuori:
                mancanti.append(dict(norad=norad, nome=sat['OBJECT_NAME'], cospar=sat['OBJECT_ID'], centro=centro, motivo='non in Horizons'))
            continue
        if cmd in note_cmd or cmd in visti:
            continue
        visti.add(cmd)
        try:
            nome_hz, rv_e = stato_oggi(rete, cmd, 'earth', jd)
            if sole_geo is None:
                _, sg = stato_oggi(rete, '10', 'earth', jd)
                sole_geo = sg[:3]
            pos = {'earth': (rv_e[:3], rv_e[3:])}
            d = math.sqrt(sum(x * x for x in rv_e[:3]))
            if d > 2e6:                                          # lontano dalla Terra: serve sapere se è legato a un altro corpo
                for corpo in ORBITER[1:]:
                    try:
                        _, rv = stato_oggi(rete, cmd, corpo, jd)
                    except Exception:
                        continue
                    pos[corpo] = (rv[:3], rv[3:])
            elif d < 5e5:
                _, rv = stato_oggi(rete, cmd, 'moon', jd)
                pos['moon'] = (rv[:3], rv[3:])
        except S.FineEffemeridi as e:
            mancanti.append(dict(norad=norad, nome=sat['OBJECT_NAME'], cospar=sat['OBJECT_ID'], centro=centro, horizons=cmd,
                                 motivo='Horizons non ha effemeridi per oggi (%s)' % e))
            continue
        except Exception as e:
            if cmd in gia:
                sonde.append(gia[cmd])
                log('%-10s %s: Horizons non risponde, resta la voce di prima (%s)' % (gia[cmd]['id'], cmd, e))
            else:
                mancanti.append(dict(norad=norad, nome=sat['OBJECT_NAME'], cospar=sat['OBJECT_ID'], centro=centro, horizons=cmd, motivo=str(e)[:160]))
            continue
        tipo = classifica(pos, sole_geo, centro)
        w = schede.get(cmd) or {}
        sigla = gia[cmd]['id'] if cmd in gia else (w.get('id') if w.get('id') and w['id'] not in usate else sigla_da(w.get('nome') or mb[cmd][0], usate))
        usate.add(sigla)
        info, info_en = scheda(cmd, mb[cmd][0], sat, tipo, schede)
        parole = [re.escape(x) for x in {mb[cmd][0], nome_hz.split('(')[0].strip()} if x]
        voce = dict(id=sigla, cmd=cmd, tipo=tipo['tipo'], nome='|'.join(parole) or re.escape(sigla), norad=norad, cospar=sat['OBJECT_ID'],
                    info=info, info_en=info_en)
        if tipo['tipo'] == 'L':
            voce['punto'] = tipo['punto']
        if tipo.get('c'):
            voce['c'] = tipo['c']
        if w.get('modello'):
            voce['modello'] = w['modello']
        sonde.append(voce)
        log('%-10s %-8s %-40s %s%s' % (sigla, cmd, mb[cmd][0][:40], tipo['tipo'], ' L%d' % tipo['punto'] if tipo['tipo'] == 'L' else ' ' + tipo.get('c', 'sun')))
    # le voci di prima che oggi non sono uscite (fonte giù, stato cambiato) restano: meglio una sonda in più che una in meno
    presenti = {s['cmd'] for s in sonde}
    for c, s in gia.items():
        if c not in presenti and c not in note_cmd:
            sonde.append(s)
    sonde.sort(key=lambda s: s['id'])
    mancanti.sort(key=lambda m: m['norad'])
    return sonde, mancanti



def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--file', default=str(FILE))
    ap.add_argument('--tle', default=str(RADICE / 'data' / 'active.txt'))
    ap.add_argument('--prova', action='store_true', help='stampa ma non scrive')
    ap.add_argument('--cache', default='', help='cartella in cui salvare e riusare le risposte')
    ap.add_argument('--satcat', default='', help='SATCAT da file invece che dalla rete')
    ap.add_argument('--mb', default='', help='elenco dei corpi di Horizons da file invece che dalla rete')
    ap.add_argument('--in-linea', default='', metavar='INDIRIZZO', help='sito già pubblicato, da cui riprendere le sonde scoperte se più recenti')
    arg = ap.parse_args()
    rete = Rete(arg.cache or None)
    percorso = pathlib.Path(arg.file)
    try:
        vecchio = json.loads(percorso.read_text(encoding='utf-8'))
    except Exception:
        vecchio = {}
    if arg.in_linea:                                   # il file nel repository si salva solo il lunedì: il sito in linea è più fresco
        try:
            linea = json.loads(rete.testo(arg.in_linea.rstrip('/') + '/data/sonde_scoperte.json', timeout=60))
            if isinstance(linea.get('sonde'), list) and str(linea.get('generated', '')) > str(vecchio.get('generated', '')):
                vecchio = linea
                print('Riprese dal sito in linea le sonde scoperte del', linea['generated'])
        except Exception as e:
            print('Sito in linea: nessuna sonda scoperta da riprendere (%s)' % str(e)[:120])
    try:
        schede = json.loads(SCHEDE.read_text(encoding='utf-8'))
        schede = {k: v for k, v in schede.items() if not k.startswith('_')}
    except Exception:
        schede = {}
    satcat = None
    if arg.satcat:
        satcat = leggi_satcat(pathlib.Path(arg.satcat).read_text(encoding='utf-8'))
    else:
        for nome, url in FONTI_SATCAT:
            try:
                satcat = leggi_satcat(rete.testo(url, timeout=180))
                print('SATCAT da', nome, '-', len(satcat), 'oggetti')
                break
            except Exception as e:
                print('SATCAT da %s non disponibile: %s' % (nome, e))
    try:
        mb = leggi_mb(pathlib.Path(arg.mb).read_text(encoding='utf-8') if arg.mb else rete.testo(URL_MB))
        print('Horizons:', len(mb), 'veicoli in elenco')
    except Exception as e:
        print('Elenco dei corpi di Horizons non disponibile:', e)
        mb = None
    if not satcat or not mb:
        print('Fonti non disponibili: il file delle sonde scoperte resta com\'è.')
        return 1
    oggi = datetime.datetime.now(datetime.timezone.utc)
    jd = S.jd_di(oggi.year, oggi.month, oggi.day)
    sonde, mancanti = scopri(satcat, mb, norad_tle(arg.tle), rete, jd, schede, vecchio)
    print('%d sonde scoperte in automatico, %d oggetti fuori dall\'orbita terrestre senza effemeridi in Horizons.' % (len(sonde), len(mancanti)))
    riepilogo = os.environ.get('GITHUB_STEP_SUMMARY')
    if riepilogo:
        with open(riepilogo, 'a', encoding='utf-8') as f:
            f.write('### Sonde scoperte in automatico: %d\n\n' % len(sonde))
            f.write(''.join('- %s (Horizons %s, %s%s)\n' % (s['info'][0], s['cmd'], s['tipo'], ' L%d' % s['punto'] if s.get('punto') else ' ' + s.get('c', 'sun')) for s in sonde))
            f.write('\n### Oggetti attivi fuori dall\'orbita terrestre che non si possono mostrare: %d\n\n' % len(mancanti))
            f.write(''.join('- %s, %s, centro %s: %s\n' % (m['nome'], m['cospar'], m['centro'], m['motivo']) for m in mancanti))
    if arg.prova:
        return 0
    doc = {'generated': oggi.strftime('%Y-%m-%d'), 'source': 'CelesTrak SATCAT + JPL Horizons', 'sonde': sonde, 'mancanti': mancanti}
    percorso.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print('Scritto', percorso)
    return 0


PUNTI_L_FISSI = {}
try:
    import aggiorna_traiettorie as _T                  # i numeri Horizons delle sonde ai punti di Lagrange stanno là
    PUNTI_L_FISSI = _T.PUNTI_L_FISSI
except Exception:
    pass

if __name__ == '__main__':
    sys.exit(main())
