#!/usr/bin/env python3
"""Rifà la tabella degli schemi di Walker con meno satelliti (costante WT di sorgente/laboratorio/comunicazioni.html), o la controlla.

    python3 strumenti/walker/tabella.py [--cartella elenchi] [--processi 4]      circa tre ore di calcolo su quattro processori
    python3 strumenti/walker/tabella.py --prova [uno ogni n]                     ricalcola i raggi della tabella che c'è (serve un compilatore C)

Dodici elenchi: copertura con 1, 2 o 4 satelliti insieme, su tutta la Terra o fino a 60°, 45° o 30° di latitudine. Il calcolo lo fa schemi.c: prova tutti i
T fino a 240 e, più in alto, i T che si dividono in molti modi, con al massimo 60 piani; per ognuno tutti gli F e tutte le inclinazioni. Uno schema resta
nella tabella se a ogni satellite basta coprire un cerchio più piccolo che in tutti gli schemi senza più satelliti né più piani: fino a 60 satelliti restano
tutti, da 61 in su quelli che guadagnano almeno lo 0,5%.
Formato: «q/latitudine:T,P,F,inclinazione × 100,raggio × 1000 …», elenchi separati da «|»; il raggio è arrotondato per eccesso.
"""
import argparse, concurrent.futures, os, pathlib, re, subprocess, sys, tempfile

QUI = pathlib.Path(__file__).resolve().parent
PAGINA = QUI.parent.parent / 'sorgente' / 'laboratorio' / 'comunicazioni.html'
PIANI = 60
ALTI = [252, 264, 270, 280, 288, 300, 312, 320, 324, 330, 336, 350, 352, 360, 378, 384, 390, 396, 400, 408, 416, 420, 432, 440, 448, 450, 462, 468, 480, 486, 490, 495, 500, 504, 512,
        520, 528, 540, 546, 550, 560, 570, 572, 576, 588, 594, 600, 612, 616, 624, 630]
ALTISSIMI = [640, 648, 650, 660, 672, 680, 684, 693, 700, 702, 704, 714, 720, 728, 735, 740, 750, 756, 768, 770, 780, 784, 792, 800, 810, 816, 819, 828, 832, 840, 850, 858, 864, 880,
             882, 888, 896, 900, 910, 912, 924, 936, 945, 950, 952, 960, 972, 975, 980, 988, 990, 1000]


def compila(dove):
    eseguibile = pathlib.Path(dove) / 'schemi'
    subprocess.run([os.environ.get('CC', 'cc'), '-O3', '-march=native', '-ffast-math', '-o', str(eseguibile), str(QUI / 'schemi.c'), '-lm'], check=True)
    return str(eseguibile)


def lavori():
    for fino in (90, 60, 45, 30):
        for q in (1, 2, 4):
            yield q, fino, 'tutti', ['1', str(PIANI), '%d-240' % (3 + q)]
            yield q, fino, 'alti', ['5', str(PIANI)] + [str(T) for T in ALTI]
        yield 1, fino, 'altissimi', ['5', str(PIANI)] + [str(T) for T in ALTISSIMI]


def raggi(schemi, q, fino, righe):
    esce = subprocess.run([schemi, 'raggio', str(q), str(fino)], input=''.join(' '.join(map(str, r)) + '\n' for r in righe), check=True, capture_output=True, text=True).stdout
    return [float(r.split()[4]) for r in esce.splitlines()]


def ripassa(schemi, q, fino, testo):
    """ricalcola ogni raggio da altre due griglie di punti e tiene il più grande: circa una volta su mille la ricerca si ferma su un posto che non è proprio il peggiore"""
    righe = [r.split() for r in testo.splitlines()]
    volte = [raggi(schemi, q, fino, [r[:4] + ['%.4f' % (float(r[4]) * k)] for r in righe]) for k in (1, 1.06)]
    return ''.join('%s %.4f\n' % (' '.join(r[:4]), max(float(r[4]), *v)) for r, *v in zip(righe, *volte))


def cerca(schemi, cartella, processi):
    def uno(lavoro):
        q, fino, nome, resto = lavoro
        f = cartella / ('q%d-f%d-%s.txt' % (q, fino, nome))
        if not f.exists():                                                         # gli elenchi già fatti non si rifanno: il giro si può interrompere
            testo = subprocess.run([schemi, 'cerca', str(q), str(fino)] + resto, check=True, capture_output=True, text=True).stdout
            testo = subprocess.run([schemi, 'rifinisci', str(q), str(fino)], input=testo, check=True, capture_output=True, text=True).stdout
            f.write_text(ripassa(schemi, q, fino, testo))
        print(f.name, flush=True)
    with concurrent.futures.ThreadPoolExecutor(processi) as p:
        list(p.map(uno, lavori()))


def componi(cartella):
    parti = []
    for q in (1, 2, 4):
        for fino in (90, 60, 45, 30):
            righe, tieni = [], []
            for f in sorted(cartella.glob('q%d-f%d-*.txt' % (q, fino))):
                righe += [r.split() for r in f.read_text().splitlines()]
            for T, P, F, i, R in sorted((int(a), int(b), int(c), round(float(d) * 100), int(float(e) * 1000 + 0.95)) for a, b, c, d, e in righe):
                if P <= PIANI and R < 89000 and R < (1 if T <= 60 else 0.995) * min((w[4] for w in tieni if w[1] <= P), default=1e9):
                    tieni.append((T, P, F, i, R))
            parti.append('%d/%d:%s' % (q, fino, ' '.join(','.join(map(str, v)) for v in tieni)))
    return '|'.join(parti)


def prova(ogni):
    """i raggi della tabella nella pagina, ricalcolati: non devono essere più piccoli del vero, e più grandi al massimo di un centesimo di grado"""
    tabella = re.search(r"const WT = '([^']+)'", PAGINA.read_text(encoding='utf-8')).group(1)
    peggio, n = [0, 0], 0
    with tempfile.TemporaryDirectory() as d:
        schemi = compila(d)
        for parte in tabella.split('|'):
            chiave, valori = parte.split(':')
            voci = [list(map(int, v.split(','))) for v in valori.split(' ')][::ogni]
            for v, r in zip(voci, raggi(schemi, *chiave.split('/'), [v[:3] + [v[3] / 100, v[4] / 1000] for v in voci])):
                d_ = v[4] / 1000 - r
                peggio, n = [min(peggio[0], d_), max(peggio[1], d_)], n + 1
                if not -0.0003 <= d_ <= 0.01:
                    print('NO  %s  %d/%d/%d: nella tabella %.3f°, ricalcolato %.4f°' % (chiave, *v[:3], v[4] / 1000, r))
    ok = n > 0 and peggio[0] >= -0.0003 and peggio[1] <= 0.01
    print('%s: %d schemi su %d elenchi, tabella meno calcolo da %+.4f° a %+.4f°' % ('Tabella a posto' if ok else 'Tabella da rifare', n, len(tabella.split('|')), *peggio))
    return ok


def main():
    a = argparse.ArgumentParser()
    a.add_argument('--prova', nargs='?', type=int, const=1, metavar='n')
    a.add_argument('--cartella', type=pathlib.Path)
    a.add_argument('--processi', type=int, default=os.cpu_count())
    o = a.parse_args()
    if o.prova:
        sys.exit(0 if prova(o.prova) else 1)
    with tempfile.TemporaryDirectory() as d:
        cartella = o.cartella or pathlib.Path(d) / 'elenchi'
        cartella.mkdir(parents=True, exist_ok=True)
        cerca(compila(d), cartella, o.processi)
        t = componi(cartella)
    s = PAGINA.read_bytes().decode()
    s, n = re.subn(r"const WT = '[^']+'", lambda _: "const WT = '%s'" % t, s)
    if n != 1:
        sys.exit('la costante WT non è in ' + str(PAGINA))
    PAGINA.write_bytes(s.encode())
    print('%d schemi, %d byte. Adesso: python3 strumenti/costruisci_laboratorio.py comunicazioni' % (t.count(',') // 4, len(t)))


if __name__ == '__main__':
    main()
