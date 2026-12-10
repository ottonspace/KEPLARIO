#!/usr/bin/env python3
"""Controlla ogni settimana i modelli 3D pubblicati dalla NASA e aggiunge da solo quelli dei veicoli che il sito mostra.

Fonte: NASA 3D Resources (https://science.nasa.gov/3d-resources/), materiale NASA di norma libero da diritti negli Stati
Uniti (vedi modelli/CREDITI.txt). Le pagine della raccolta si leggono dall'interfaccia pubblica di WordPress del sito:
  https://science.nasa.gov/wp-json/wp/v2/topic?parent=447593   (377 voci a dicembre 2026, con data di ultima modifica)
Per ogni voce nuova o cambiata rispetto a strumenti/modelli/nasa3d_visti.json lo strumento:
 1. legge la pagina e cerca i file .glb (i modelli con colori e scritte; gli .stl da stampa non hanno colori e si scartano);
 2. cerca a quale veicolo del sito appartiene, solo con regole sicure: stesso nome o stessa sigla fra parentesi di un satellite
    di data/active.txt, oppure di una sonda (schede in sorgente/pagina-sorgente.html e data/sonde_scoperte.json).
    Una voce che va bene per più veicoli diversi, o per nessuno, non si usa e finisce nel riepilogo;
 3. scarica il .glb e lo prepara come gli altri (strumenti/modelli/prepara.mjs: metri, assi corpo, meno triangoli, texture WebP);
 4. controlla che le misure siano plausibili per un veicolo (lato maggiore fra 0,3 e 120 m) e che il file stia sotto 6 MB;
    solo allora calcola la tabella delle superfici (superfici.mjs, per resistenza e radiazione sulla forma vera);
 5. scrive modelli/<chiave>.glb, modelli/<chiave>_sup.json, la voce in modelli/indice.json (letta dalla pagina) e la riga dei crediti.
I modelli già in uso (elencati in modelli/CREDITI.txt) non si toccano; quelli aggiunti da questo strumento si rifanno se la
NASA li aggiorna. Ricavare un modello 3D da fotografie in automatico non è affidabile (servirebbero decine di foto calibrate
da tutti i lati, che per un veicolo in orbita non esistono): non si fa.

Uso:   python3 strumenti/modelli/controlla_nasa3d.py                  (dalla cartella del sito; serve Node con i pacchetti di LEGGIMI.md)
       python3 strumenti/modelli/controlla_nasa3d.py --prova          (dice cosa farebbe, non scarica modelli e non scrive)
       python3 strumenti/modelli/controlla_nasa3d.py --elenco F       (voci da un file JSON invece che dalla rete: per le prove)
Esce con 0 anche se non c'è nulla di nuovo; con 1 solo se la raccolta NASA non risponde.
"""
import argparse, html, json, os, pathlib, re, shutil, subprocess, sys, tempfile, time, urllib.parse, urllib.request

QUI = pathlib.Path(__file__).resolve().parent
RADICE = QUI.parent.parent
API = 'https://science.nasa.gov/wp-json/wp/v2/topic?parent=447593&per_page=100&orderby=modified&order=desc&_fields=id,slug,link,modified,title&page=%d'
AGENTE = 'keplario/1.0 (controllo settimanale dei modelli 3D NASA)'
VISTI = QUI / 'nasa3d_visti.json'
INDICE = RADICE / 'modelli' / 'indice.json'
CREDITI = RADICE / 'modelli' / 'CREDITI.txt'
LATO = (0.5, 30.0)             # metri: senza una misura nota, un file fuori da qui non è in metri (Cassini, LADEE: decimetri)
MISURE = QUI / 'misure.json'   # lato maggiore vero dei veicoli, con la fonte: se c'è, il modello si porta a quella misura
KB_MAX = 6000
GLB = re.compile(r'https://assets\.science\.nasa\.gov/content/dam/science/cds/3d/resources/model/[^"\'\s<>?]+?\.glb', re.I)
PAROLE_VUOTE = {'THE', 'AND', 'OF', 'FOR', 'A', 'AN', 'SPACE', 'SATELLITE', 'OBSERVATORY', 'TELESCOPE', 'MISSION', 'PROBE', 'SPACECRAFT'}


def scarica(url, binario=False, timeout=120):
    ultimo = None
    for n in range(3):
        try:
            rich = urllib.request.Request(url, headers={'User-Agent': AGENTE})
            with urllib.request.urlopen(rich, timeout=timeout) as r:
                b = r.read()
            time.sleep(1)                      # con calma: è un sito pubblico
            return b if binario else b.decode('utf-8', 'replace')
        except Exception as e:
            ultimo = e
            time.sleep(5 * (n + 1))
    raise RuntimeError('%s non raggiungibile: %s' % (url.split('/')[2], ultimo))


def voci_nasa():
    out = []
    for p in range(1, 20):
        lotto = json.loads(scarica(API % p))
        out += [dict(slug=v['slug'], titolo=html.unescape(v['title']['rendered']), modificato=v['modified'], link=v['link']) for v in lotto]
        if len(lotto) < 100:
            break
    if len(out) < 100:
        raise RuntimeError('raccolta NASA incompleta (%d voci)' % len(out))
    return out


# ---------------------------------------------------------------- nomi

def norm(s):
    return re.sub(r'[^A-Z0-9]', '', s.upper())


def pulisci_titolo(t):
    """'Nancy Grace Roman Space Telescope (A) 3D Model' -> ('Nancy Grace Roman Space Telescope', ['...'], variante 'A')."""
    t = re.sub(r'\s*3D Model\b', '', t.strip(), flags=re.I).strip()       # la NASA scrive sia "X (A) 3D Model" sia "X 3D Model (A)"
    m = re.search(r'\s*\(([A-Z])\)\s*$', t)
    var = m.group(1) if m else ''
    if m:
        t = t[:m.start()]
    sigle = [x for x in re.findall(r'\(([^)]+)\)', t)]
    base = re.sub(r'\s*\([^)]*\)', '', t).strip()
    return base, sigle, var


def obiettivi():
    """Veicoli del sito: ('sat', nome) dai TLE e ('sonda', sigla, nome) dalle schede."""
    sat = set()
    try:
        righe = (RADICE / 'data' / 'active.txt').read_text(encoding='utf-8').splitlines()
        for i, r in enumerate(righe):
            if r.startswith('1 ') and i > 0 and not righe[i - 1].startswith(('1 ', '2 ')):
                sat.add(righe[i - 1].strip())
    except Exception:
        pass
    sonde = {}
    try:
        src = (RADICE / 'sorgente' / 'pagina-sorgente.html').read_text(encoding='utf-8')
        blocco = src[src.index('const PINFO={'):]
        blocco = blocco[:blocco.index('};')]
        for m in re.finditer(r"\b([A-Z][A-Z0-9]+):\['((?:[^'\\]|\\.)*)'", blocco):
            sonde[m.group(1)] = m.group(2).replace("\\'", "'")
    except Exception:
        pass
    try:
        for s in json.loads((RADICE / 'data' / 'sonde_scoperte.json').read_text(encoding='utf-8')).get('sonde', []):
            sonde.setdefault(s['id'], s['info'][0])
    except Exception:
        pass
    return sat, sonde


def abbina(titolo, sat, sonde):
    """Veicolo a cui appartiene il modello: ('sonda', sigla, nome) oppure ('sat', regex, nome); None se nessuno o più d'uno."""
    base, sigle, _ = pulisci_titolo(titolo)
    chiavi = {norm(base)} | {norm(s) for s in sigle}
    chiavi = {c for c in chiavi if len(c) >= 3 and c not in PAROLE_VUOTE}
    trovati = set()
    for sig, nome in sonde.items():
        n = norm(nome)
        if n in chiavi or norm(sig) in chiavi or (len(n) >= 8 and norm(base).startswith(n)):
            trovati.add(('sonda', sig, nome))
    if not trovati:
        # per i satelliti solo la sigla fra parentesi o un nome di almeno due parole: una parola sola ("Hammer", "Polar")
        # può essere un attrezzo o un altro satellite con lo stesso nome
        chiavi_sat = {norm(s) for s in sigle if len(norm(s)) >= 3} | ({norm(base)} if len(base.split()) >= 2 else set())
        for nome in sat:
            n = norm(nome)
            for c in chiavi_sat:
                if n == c or re.fullmatch(re.escape(c) + r'[A-Z]?\d{0,2}', n):
                    trovati.add(('sat', '^' + re.escape(re.sub(r'\d+$', '', nome).rstrip(' -')) + r'([- ]?\w{0,3})?$' if n != c else '^' + re.escape(nome) + '$',
                                 base if len(base) <= 40 else (sigle[0] if sigle else base)))
        if len({t[1] for t in trovati}) > 1:
            # più satelliti della stessa famiglia (TDRS 3, TDRS 5, ...): una regola sola per la famiglia, se il prefisso è la sigla
            fam = {t[1] for t in trovati if t[1].endswith(r'([- ]?\w{0,3})?$')}
            if len(fam) == 1:
                trovati = {t for t in trovati if t[1] in fam}
    if len({(t[0], t[1]) for t in trovati}) != 1:
        return None, sorted(trovati)
    return next(iter(trovati)), []


def gia_con_modello():
    """Sigle delle sonde e nomi di satellite che hanno già un modello scelto a mano nella pagina (REAL_PROBE, REAL_SAT)."""
    sonde, regole = set(), []
    try:
        src = (RADICE / 'sorgente' / 'pagina-sorgente.html').read_text(encoding='utf-8')
        b = src[src.index('const REAL_PROBE={'):]
        sonde = set(re.findall(r'\b([A-Z][A-Z0-9]+):\[', b[:b.index('};')]))
        b = src[src.index('const REAL_SAT=['):]
        for m in re.finditer(r'\[/((?:[^/\\]|\\.)+)/(i?),', b[:b.index(']];') + 2]):
            try:
                regole.append(re.compile(m.group(1).replace('\\/', '/'), re.I if m.group(2) else 0))
            except re.error:
                pass
    except Exception:
        pass
    try:                                                 # sonde scoperte con un modello scelto a mano nella loro scheda (TESS)
        sch = json.loads((RADICE / 'strumenti' / 'sonde_schede.json').read_text(encoding='utf-8'))
        sonde |= {v['id'] for k, v in sch.items() if not k.startswith('_') and v.get('modello') and v.get('id')}
    except Exception:
        pass
    return sonde, regole


def chiave_file(base, usate):
    k = re.sub(r'[^a-z0-9]', '', base.lower())[:16] or 'modello'
    s, n = k, 2
    while s in usate:
        s, n = k[:14] + str(n), n + 1
    return s


def originali_in_uso():
    """Titoli NASA già usati a mano (colonna destra di CREDITI.txt), normalizzati."""
    out = set()
    try:
        for r in CREDITI.read_text(encoding='utf-8').splitlines():
            m = re.match(r'^\S+\.glb \| ([^/]+)/', r)
            if m:
                out.add(norm(m.group(1)))
    except Exception:
        pass
    return out


# ---------------------------------------------------------------- preparazione

def prepara(url, chiave, cartella_tmp, lato_vero=None, log=print):
    sorgente = pathlib.Path(cartella_tmp) / 'da'
    uscita = pathlib.Path(cartella_tmp) / 'a'
    sorgente.mkdir(exist_ok=True)
    uscita.mkdir(exist_ok=True)
    (sorgente / (chiave + '.glb')).write_bytes(scarica(url, binario=True, timeout=600))
    elenco = pathlib.Path(cartella_tmp) / 'elenco.json'
    elenco.write_text(json.dumps({chiave: {'file': chiave, 'max': lato_vero, 'tri': 50000}}), encoding='utf-8')
    subprocess.run(['node', str(QUI / 'prepara.mjs'), str(sorgente), str(uscita), str(elenco)], check=True, cwd=str(QUI))
    esito = json.loads((uscita / 'esito.json').read_text(encoding='utf-8')).get(chiave)
    if not esito:
        raise RuntimeError('prepara.mjs non ha prodotto il modello')
    lato = max(esito['x'], esito['y'], esito['z'])
    if not lato_vero and not (LATO[0] <= lato <= LATO[1]):
        raise RuntimeError('lato maggiore %.2f nelle unità del file: la scala non è in metri e la misura vera non è in misure.json' % lato)
    if esito['kB'] > KB_MAX:
        raise RuntimeError('file preparato di %d kB, troppo grande per il sito' % esito['kB'])
    sup = None
    if lato_vero:                     # tabella delle superfici (fisica di resistenza e radiazione) solo con la scala verificata
        subprocess.run(['node', str(QUI / 'superfici.mjs'), str(uscita), chiave], check=True, cwd=str(QUI), env=dict(os.environ, NPIX='768'))
        sup = uscita / (chiave + '_sup.json')
    return uscita / (chiave + '.glb'), sup, esito


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--prova', action='store_true')
    ap.add_argument('--elenco', default='', help='voci della raccolta da un file JSON (prove senza rete)')
    arg = ap.parse_args()
    try:
        voci = json.loads(pathlib.Path(arg.elenco).read_text(encoding='utf-8')) if arg.elenco else voci_nasa()
    except Exception as e:
        print('Raccolta NASA 3D Resources non disponibile:', e)
        return 1
    try:
        visti = json.loads(VISTI.read_text(encoding='utf-8'))
    except Exception:
        visti = {}
    try:
        indice = json.loads(INDICE.read_text(encoding='utf-8'))
    except Exception:
        indice = {'sat': [], 'sonde': {}}
    indice.setdefault('sat', [])
    indice.setdefault('sonde', {})
    indice.setdefault('origine', {})
    try:
        misure = {k: v for k, v in json.loads(MISURE.read_text(encoding='utf-8')).items() if not k.startswith('_')}
    except Exception:
        misure = {}
    voci = sorted(voci, key=lambda v: (pulisci_titolo(v['titolo'])[0], pulisci_titolo(v['titolo'])[2] or 'A'))   # la variante (A) prima
    in_uso = originali_in_uso()
    sat, sonde = obiettivi()
    usate = {p.stem for p in (RADICE / 'modelli').glob('*.glb')}
    sonde_mod, regole_sat = gia_con_modello()
    note, aggiunti = [], []
    for v in voci:
        if visti.get(v['slug']) == v['modificato']:
            continue
        base, sigle, var = pulisci_titolo(v['titolo'])
        if norm(re.sub(r'\s*3D Model\s*$', '', v['titolo'], flags=re.I)) in in_uso:
            visti[v['slug']] = v['modificato']
            continue
        bersaglio, dubbi = abbina(v['titolo'], sat, sonde)
        if not bersaglio:
            if dubbi:
                note.append('%s: va bene per più veicoli (%s), da scegliere a mano' % (v['titolo'], ', '.join(d[2] for d in dubbi[:4])))
            visti[v['slug']] = v['modificato']
            continue
        nostro = v['slug'] in indice['origine']
        altro = [s for s, o in indice['origine'].items() if s != v['slug'] and o.get('bersaglio') == list(bersaglio[:2])]
        if not nostro and altro:
            visti[v['slug']] = v['modificato']                   # una variante dello stesso veicolo c'è già
            continue
        if not nostro and ((bersaglio[0] == 'sonda' and bersaglio[1] in sonde_mod) or
                           (bersaglio[0] == 'sat' and any(r.search(n) for r in regole_sat for n in sat if re.search(bersaglio[1], n, re.I)))):
            visti[v['slug']] = v['modificato']                   # quel veicolo ha già un modello scelto a mano
            continue
        try:
            pagina = v.get('html') if 'html' in v else scarica(v['link'])
        except Exception as e:
            note.append('%s: pagina non letta (%s), si riprova la settimana prossima' % (v['titolo'], e))
            continue
        glb = sorted(set(GLB.findall(pagina)))
        if not glb:
            note.append('%s: per %s c\'è solo un file senza colori (STL o archivio), non usato' % (v['titolo'], bersaglio[2]))
            visti[v['slug']] = v['modificato']
            continue
        origine = indice['origine'].get(v['slug'])
        chiave = origine['chiave'] if origine else chiave_file(bersaglio[2] if bersaglio[0] == 'sat' else bersaglio[1], usate)
        print('%-12s %s -> %s %s (%s)' % (chiave, v['titolo'], bersaglio[0], bersaglio[1], glb[0].rsplit('/', 1)[-1]))
        if arg.prova:
            aggiunti.append(chiave)
            continue
        try:
            with tempfile.TemporaryDirectory() as tmp:
                lato_vero = (misure.get(bersaglio[1]) or misure.get(bersaglio[2]) or [None])[0]
                f_glb, f_sup, esito = prepara(glb[0], chiave, tmp, lato_vero)
                shutil.copy(f_glb, RADICE / 'modelli' / f_glb.name)
                if f_sup:
                    shutil.copy(f_sup, RADICE / 'modelli' / f_sup.name)
        except Exception as e:
            note.append('%s: non aggiunto (%s)' % (v['titolo'], e))
            visti[v['slug']] = v['modificato']
            continue
        usate.add(chiave)
        nome = bersaglio[2]
        if bersaglio[0] == 'sonda':
            indice['sonde'][bersaglio[1]] = [chiave, nome]
        else:
            indice['sat'] = [s for s in indice['sat'] if s[1] != chiave] + [[bersaglio[1], chiave, nome]]
        indice['origine'][v['slug']] = dict(chiave=chiave, titolo=v['titolo'], url=glb[0], pagina=v['link'], modificato=v['modificato'],
                                            misure_m=[esito['x'], esito['y'], esito['z']], triangoli=esito['tri'], bersaglio=list(bersaglio[:2]),
                                            scala='misura vera (misure.json)' if lato_vero else 'unità del file, non verificata')
        riga = '%s.glb | %s (%s), aggiunto in automatico il %s' % (chiave, urllib.parse.unquote(glb[0].rsplit('/', 1)[-1]), v['link'], time.strftime('%Y-%m-%d'))
        testo = CREDITI.read_text(encoding='utf-8')
        testo = '\n'.join(r for r in testo.splitlines() if not r.startswith(chiave + '.glb | ')) + '\n'
        if '\nAggiunti in automatico' not in testo:
            testo += '\nAggiunti in automatico da strumenti/modelli/controlla_nasa3d.py (stessa fonte, stesse modifiche):\n'
        CREDITI.write_text(testo + riga + '\n', encoding='utf-8')
        visti[v['slug']] = v['modificato']
        aggiunti.append(chiave)
    print('%d modelli nuovi o aggiornati: %s' % (len(aggiunti), ', '.join(aggiunti) or 'nessuno'))
    for n in note:
        print('  nota:', n)
    riepilogo = os.environ.get('GITHUB_STEP_SUMMARY')
    if riepilogo:
        with open(riepilogo, 'a', encoding='utf-8') as f:
            f.write('### Modelli 3D NASA: %d nuovi o aggiornati\n\n%s\n\n' % (len(aggiunti), ', '.join(aggiunti) or 'nessuno'))
            f.write(''.join('- %s\n' % n for n in note))
    if not arg.prova:
        VISTI.write_text(json.dumps(dict(sorted(visti.items())), ensure_ascii=False, indent=0) + '\n', encoding='utf-8')
        INDICE.write_text(json.dumps(indice, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
