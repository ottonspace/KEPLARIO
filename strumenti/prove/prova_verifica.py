#!/usr/bin/env python3
"""Prove di «Controlla il tuo risultato» e dei passaggi con i numeri (sorgente/laboratorio/verifica.js) in un browser vero.
Uso: python3 strumenti/prove/prova_verifica.py [cartella del sito] [cartella delle immagini]

1. la prova interna delle pagine (?test): ogni riga dei risultati che ha i passaggi deve dare, rifatta con i passaggi, lo stesso numero scritto dalla pagina;
   e ogni formula guastata apposta, una alla volta, deve farla fallire;
2. il giudizio: i numeri giusti e quelli sbagliati si calcolano qui da capo, con le formule dei libri; la pagina deve dire se tornano e, se no, nominare
   proprio l'errore che è stato fatto. Un numero a caso non deve ricevere una spiegazione inventata;
3. uso: tasto che porta al riquadro, unità scritte insieme al numero, dati cambiati, indirizzo da condividere, campi vuoti;
4. telefono, inglese, mai NaN con dati a caso.
Con un terzo argomento si fanno solo quelle parti, per esempio 45 per il solo telefono (4 a 390 px in italiano, 5 a 320 px in inglese).
Serve Playwright con Chromium."""
import math, pathlib, random, re, sys

from playwright.sync_api import sync_playwright

from comune import ARGOMENTI_CHROMIUM, TEMPO_MAX_MS, avvia_server, contesto, ferma_server, fine, osserva

SITO = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else '.').resolve()
FOTO = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else '/tmp/schermate')
FOTO.mkdir(parents=True, exist_ok=True)
PARTI = sys.argv[3] if len(sys.argv) > 3 else '12345'
problemi = []
R = {'controlli': 0, 'non passati': [], 'problemi nella pagina': problemi}
PAGINE = sorted(p.stem for p in (SITO / 'sorgente' / 'laboratorio').glob('*.html') if not p.stem.startswith('_') and 'K.verifica(' in p.read_text(encoding='utf-8'))
MU, RT, G0 = 398600.4418, 6378.137, 9.80665
sq, pi, gradi, rad = math.sqrt, math.pi, math.degrees, math.radians


def controlla(ok, nome, dettaglio=''):
    R['controlli'] += 1
    print('  %s  %s%s' % ('ok' if ok else 'NO', nome, ': %s' % (dettaglio,) if dettaglio != '' else ''), flush=True)
    if not ok:
        R['non passati'].append('%s: %s' % (nome, dettaglio))


def casi_orbite():
    """(scheda, grandezza, numero scritto, unità scelta o None, parole attese nella risposta)"""
    C = []
    rp, ra = RT + 413, RT + 422
    a, e = (rp + ra) / 2, (ra - rp) / (ra + rp)
    p, T = a * (1 - e * e), 2 * pi * sq(a ** 3 / MU)
    n, i = 2 * pi / T, 51.64
    nodo = -1.5 * n * 1.08262668e-3 * (RT / p) ** 2 * math.cos(rad(i)) * 86400
    o = [('T', T / 60, None, 'Torna'), ('T', T, None, "l'unità no"), ('T', T / 60 / 2, None, 'salti il fattore 2'), ('T', T / 60 / 2 / pi, None, 'salti il fattore 2 π'),
         ('T', 2 * pi * sq(a * a / MU) / 60, None, 'il quadrato di a invece del cubo'), ('T', 2 * pi * sq(((413 + 422) / 2) ** 3 / MU) / 60, None, 'le quote al posto dei raggi'),
         ('T', 2 * pi * sq((a - RT + 6371) ** 3 / MU) / 60, None, '6 371 km'), ('T', 2 * pi * sq((a - RT + 6371) ** 3 / MU), 's', '6 371 km'),
         ('v_p', sq(MU * (2 / rp - 1 / a)), None, 'Torna'), ('v_p', sq(2 * MU / rp), None, 'Velocità di fuga'), ('v_p', sq(MU * (2 / 413 - 1 / a)), None, 'la quota hp al posto del raggio rp'),
         ('dOm', gradi(nodo), None, 'Torna'), ('dOm', -gradi(nodo), None, 'segno opposto'), ('dOm', nodo, None, 'in radianti'), ('dOm', gradi(nodo) / math.cos(rad(i)) * math.sin(rad(i)), None, 'sin al posto di cos'),
         ('a', a * 1000, None, 'È in metri'), ('a', 417.5, None, 'quot'), ('e', e, None, 'Torna'), ('e', (ra + rp) / (ra - rp), None, 'scambi sopra e sotto'),
         ('T', 61.7, None, 'Nessuno degli errori tipici'), ('T', 71.3, None, 'Nessuno degli errori tipici')]
    C += [('vo',) + x for x in o]
    r1, r2 = RT + 300, RT + 35786
    at = (r1 + r2) / 2
    v1, v2, w1, w2 = sq(MU / r1), sq(MU / r2), sq(MU * (2 / r1 - 1 / at)), sq(MU * (2 / r2 - 1 / at))
    C += [('vm',) + x for x in [('dv', w1 - v1 + v2 - w2, None, 'Torna'), ('dv', (w1 - v1 + v2 - w2) * 1000, None, "l'unità no"), ('dv', (w1 - v1) - (v2 - w2), None, 'un meno al posto del più'), ('dv', w1 - v1, None, 'Prima accensione'),
                                ('t_t', pi * sq(at ** 3 / MU) / 3600, 'h', 'Torna'), ('t_t', 2 * pi * sq(at ** 3 / MU), None, 'il doppio del'), ('dv_1', w1, None, 'salti il termine v1'), ('a_t', at / 2, None, 'metà'), ('a_t', r1 + r2, None, 'non dividi per 2')]]
    return C


def casi_propulsione():
    C = []
    m0, mp, isp, F = 126500, 107500, 348, 981e3
    mf = m0 - mp
    c, Rm = isp * G0, m0 / mf
    dv, md = c * math.log(Rm), F / c
    C += [('vr',) + x for x in [('dv', dv, None, 'Torna'), ('dv', dv / 1000, None, "l'unità no"), ('dv', isp * math.log(Rm), None, 'il fattore g₀'), ('dv', c * math.log10(Rm), None, 'il logaritmo in base 10'), ('dv', c * math.log(m0 / mp), None, 'mp al posto di mf'),
                                ('dv', -dv, None, 'segno opposto'), ('mdot', md, None, 'Torna'), ('mdot', F / isp, None, 'il fattore g₀'), ('t_b', mp / md, None, 'Torna'), ('t_b', m0 / md, None, 'm0 al posto di mp'), ('a_0', F / m0, None, 'Torna'), ('a_f', F / m0, None, "all'accensione"),
                                ('dv', 5533, None, 'Nessuno degli errori tipici')]]
    s, p, i, mL = (22.2, 4), (410.9, 107.5), (300, 348), 22.8
    M2 = s[1] + p[1] + mL
    M1 = s[0] + p[0] + M2
    d1, d2 = i[0] * G0 * math.log(M1 / (M1 - p[0])), i[1] * G0 * math.log(M2 / (M2 - p[1]))
    solo = i[0] * G0 * math.log((s[0] + p[0]) / s[0])
    req = 1000 * sq(MU / (RT + 200)) + 1500 + 150 + 250 - pi * 2 * RT * 1000 / 86164.0905 * math.cos(rad(28.5))
    C += [('vst',) + x for x in [('dv', d1 + d2, None, 'Torna'), ('dv', solo + d2, None, 'salti il termine M2'), ('dv', d1 + d2 / G0, None, 'il fattore g₀'), ('dv', d2, None, 'salti il termine Δv1'), ('D_r', req, None, 'Torna'), ('D_r', 1000 * sq(MU / (RT + 200)) + 1500 + 150 + 250, None, 'salti il termine vrot'), ('pi_c', 100 * mL / M1, None, 'Torna'), ('pi_c', mL / M1, None, "l'unità no")]]
    g, pc, Tc, W, eps, pa = 1.22, 9.7e6, 3670, 22.6, 16, 101325
    ar = lambda M: 1 / M * (2 / (g + 1) * (1 + (g - 1) / 2 * M * M)) ** ((g + 1) / 2 / (g - 1))
    lo, hi = 1, 50
    for _ in range(200):
        me = (lo + hi) / 2
        lo, hi = (me, hi) if ar(me) < eps else (lo, me)
    r = (1 + (g - 1) / 2 * me * me) ** (-g / (g - 1))
    Rg, Ga = 8314.462618 / W, sq(g) * (2 / (g + 1)) ** ((g + 1) / 2 / (g - 1))
    cs, ve = sq(Rg * Tc) / Ga, sq(2 * g / (g - 1) * Rg * Tc * (1 - r ** ((g - 1) / g)))
    Cv = Ga * sq(2 * g / (g - 1) * (1 - r ** ((g - 1) / g))) + r * eps
    CF = Cv - pa / pc * eps
    At = 845e3 / CF / pc
    C += [('vu',) + x for x in [('M_e', me, None, 'Torna'), ('p_e', r * pc / 1000, None, 'Torna'), ('p_e', r * pc / 1e6, None, "l'unità no"), ('v_e', ve, None, 'Torna'), ('v_e', ve / sq(1000), None, '8,314 J/(mol·K)'), ('c_s', cs, None, 'Torna'), ('I_a', cs * CF / G0, None, 'Torna'), ('I_a', cs * CF, None, 'non dividi per g₀'),
                                ('I_a', cs * Cv / G0, None, 'nel vuoto'), ('D_t', 200 * sq(At / pi), None, 'Torna'), ('D_t', 100 * sq(At / pi), None, 'salti il fattore 2')]]
    return C


def casi_comunicazioni():
    C = []
    c, k = 299792458, 10 * math.log10(1.380649e-23)
    L = lambda x: 10 * math.log10(x)
    h, el, f = 550, 10, 2200e6
    d = sq((RT + h) ** 2 - (RT * math.cos(rad(el))) ** 2) - RT * math.sin(rad(el))
    la = c / f
    Ls = 2 * L(4 * pi * d * 1000 / la)
    Gr = L(0.55 * (pi * 3.7 / la) ** 2)
    EI = L(2) - 1 + 6
    CN = EI - Ls - 1.1 + Gr - L(200) - k
    EN = CN - L(1e7)
    M = EN - 2.5 - 2
    C += [('vl',) + x for x in [('lam', la * 100, None, 'Torna'), ('d', d, None, 'Torna'), ('d', h, None, 'Nessuno'), ('L_s', Ls, None, 'Torna'), ('L_s', L(4 * pi * d * 1000 / la), None, '10 log al posto di 20 log'), ('L_s', Ls - 60, None, 'il fattore 1 000'), ('G_r', Gr, None, 'Torna'), ('G_r', L(0.55 * pi * 3.7 / la), None, 'il quadrato'),
                                ('EI', EI, None, 'Torna'), ('EI', 2 - 1 + 6, None, 'PW al posto di Pt'), ('CN', CN, None, 'Torna'), ('EN', EN, None, 'Torna'), ('EN', CN - L(1e4), None, 'il fattore 1 000'), ('M', M, None, 'Torna'), ('M', M + 2, None, 'salti il termine Li')]]
    h, el = 700, 10
    ro = gradi(math.asin(RT / (RT + h)))
    eta = gradi(math.asin(math.cos(rad(el)) * math.sin(rad(ro))))
    lam = 90 - el - eta
    T = 2 * pi * sq((RT + h) ** 3 / MU)
    w = 360 / T - gradi(7.2921150e-5) * math.cos(rad(98.2))
    C += [('vc',) + x for x in [('rho', ro, None, 'Torna'), ('rho', rad(ro), None, 'radianti'), ('eta', eta, None, 'Torna'), ('eta', ro, None, 'Raggio angolare'), ('lam_c', lam, None, 'Torna'), ('S', RT * rad(lam), None, 'Torna'), ('S', RT * lam, None, 'da gradi in radianti'), ('T', T / 60, None, 'Torna'), ('T', 2 * pi * sq(h ** 3 / MU) / 60, None, 'la quota'), ('t_m', 2 * lam / w / 60, None, 'Torna'), ('t_m', lam / w / 60, None, 'salti il fattore 2')]]
    r, ck = 26561.75, c / 1000
    gr, ve = MU / ck ** 2 * (1 / RT - 1 / r) * 86400e6, -MU / r / 2 / ck ** 2 * 86400e6
    te = (62.636856 - MU / RT) / ck ** 2 * 86400e6
    C += [('vn',) + x for x in [('x_g', gr, None, 'Torna'), ('x_v', ve, None, 'Torna'), ('x_v', -ve, None, 'segno opposto'), ('x', gr + ve + te, None, 'Torna'), ('x', gr + ve, None, 'salti il termine Δtt'), ('f_o', 1575.42e3 * sq(MU / r) / ck, None, 'Torna'), ('f_g', 1575.42e3 * sq(MU / r) / ck * RT / r, None, 'Torna'), ('f_g', 1575.42e3 * sq(MU / r) / ck, None, 'tutta la velocità')]]
    return C


def casi_strutture():
    C = []
    R_, t, L, m, hc, E, nu, rho = 0.47, 1.6e-3, 1.2, 1500, 1.6, 71.7e9, 0.33, 2810
    A, I = 2 * pi * R_ * t, pi * R_ ** 3 * t
    mb = rho * A * L
    k = 1.25 * 1.2
    C += [('v-car',) + x for x in [('m_b', mb, None, 'Torna'), ('m_b', rho * L * A * 2, None, 'il diametro al posto del raggio')]]
    nx, ny = max(((5.0, 1.3), (4.5, 1.35), (5.0, 0.7), (4.0, 0.9)), key=lambda q: (m + mb) * q[0] + 2 * (m * hc + mb * L / 2) * q[1] / R_)
    P, Mo = (m + mb) * nx * G0, (m * hc + mb * L / 2) * ny * G0
    s = (P + 2 * Mo / R_) / A
    C += [('v-car',) + x for x in [('P', P / 1000, None, 'Torna'), ('P', (m + mb) * nx / 1000, None, 'il fattore g₀'), ('P', m * nx * G0 / 1000, None, 'salti il termine mb'), ('sig', s / 1e6, None, 'Torna'), ('sig', P / A / 1e6, None, 'salti il termine'), ('M_u', 572e6 / k / 1.25 / s - 1, None, 'Torna'), ('M_u', 572e6 / k / 1.25 / s, None, 'salti il termine 1'), ('M_u', 503e6 / k / 1.25 / s - 1, None, 'σy')]]
    G = E / 2 / (1 + nu)
    kl = 1 / ((hc ** 3 - (hc - L) ** 3) / 3 / E / I + L / 0.5 / G / A)
    fa = sq(E * A / L / (m + mb / 3)) / 2 / pi
    C += [('v-fre',) + x for x in [('I', I, None, 'Torna'), ('k_l', kl / 1e6, None, 'Torna'), ('f_a', fa, None, 'Torna'), ('f_a', fa * 2 * pi, None, '2 π'), ('f_a', sq(E * A / L / m) / 2 / pi, None, 'salti il termine mb/3')]]
    ga = 1 - 0.901 * (1 - math.exp(-sq(R_ / t) / 16))
    Pc = 2 * pi * E * t * t / sq(3 * (1 - nu * nu))
    C += [('v-ins',) + x for x in [('gam', ga, None, 'Torna'), ('P_cl', Pc / 1000, None, 'Torna'), ('P_al', ga * Pc / 1000, None, 'Torna'), ('P_al', Pc / 1000, None, 'critico classico')]]
    C += [('v-mat',) + x for x in [('dL', 23.6e-6 * L * 60 * 1000, None, 'Torna'), ('s_1', E * 23.6e-6 * 60 / 1e6, None, 'Torna'), ('s_2', E * 23.6e-6 * 60 / 1e6 / (1 - nu), None, 'Torna'), ('s_2', E * 23.6e-6 * 60 / 1e6 / (1 + nu), None, 'un più al posto del meno')]]
    return C


def casi_assetto():
    D2R, C = pi / 180, []
    I, w = (10, 15, 20), (0.5, 30, 0.5)
    H = math.hypot(*[I[k] * w[k] * D2R for k in range(3)])
    T = sum(I[k] * (w[k] * D2R) ** 2 for k in range(3)) / 2
    C += [('vk-free',) + x for x in [('H', H, None, 'Torna'), ('H', H / D2R, None, 'gradi'), ('E', T, None, 'Torna'), ('E', 2 * T, None, '0,5'), ('I_e', H * H / 2 / T, None, 'Torna'),
          ('t_s', 1 / (w[1] * D2R * sq((15 - 10) * (20 - 15) / (10 * 20))), None, 'Torna')]]
    n = sq(MU / (RT + 700) ** 3)
    kr, ky, kp = (78.83 - 3.333) / 76.83, (78.83 - 76.83) / 3.333, (76.83 - 3.333) / 78.83
    b = 1 + 3 * kr + kr * ky
    d = sq(b * b - 16 * kr * ky)
    C += [('vk-stab',) + x for x in [('K_R', kr, None, 'Torna'), ('K_P', kp, None, 'Torna'), ('T_b', 2 * pi / n / sq(3 * kp) / 60, None, 'Torna'), ('T_b', 2 * pi / n / sq(3 * kp), None, 'secondi'),
          ('T_1', 2 * pi / n / sq((b - d) / 2) / 60, None, 'Torna'), ('T_2', 2 * pi / n / sq((b + d) / 2) / 60, None, 'Torna')]]
    r = RT + 700
    tg = 3 * MU / 2 / r ** 3 * 30 * math.sin(2 * D2R)
    ts = 1361 / 299792458 * 2 * 1.6 * 0.3
    B = 1.9 * 7.96e15 / (r * 1000) ** 3
    C += [('vk-dist',) + x for x in [('T_g', tg, None, 'Torna'), ('T_g', 3 * MU / 2 / r ** 3 * 30 * math.sin(1 * D2R), None, '2'), ('T_s', ts, None, 'Torna'), ('T_s', ts / 1.6, None, 'salti'), ('T_m', B, None, 'Torna'), ('B', B * 1e6, None, 'Torna'),
          ('V', sq(MU / r), None, 'Torna'), ('V', sq(MU / 700), None, 'la quota')]]
    P = 2 * pi / n
    hk = 5.2e-5 * P
    N = 365.25 * 86400 / P
    C += [('vk-ctl',) + x for x in [('h_c', hk / 4 * 0.707, None, 'Torna'), ('h_k', hk, None, 'Torna'), ('h_k', 5.2e-5 * P / 60, None, 'in minuti'), ('T_c', 4 * 30 * D2R * 90 / 3600, None, 'Torna'), ('T_c', 4 * 30 * 90 / 3600, None, 'gradi'),
          ('h_w', hk / 4 / 0.1 / D2R, None, 'Torna'), ('F', hk / 0.5, None, 'Torna'), ('m_y', hk / 0.5 * N / 220 / G0, None, 'Torna'), ('m_v', hk / 0.5 * N / 220 / G0 * 5, None, 'Torna'), ('m_v', hk / 0.5 * N / 220 * 5, None, 'g₀')]]
    R, m, IS, l, w0 = 0.6225, 2.866, 420, 7, 46
    k = 1 + IS / (m * R * R)
    wf = w0 * (k - (l / R) ** 2) / (k + (l / R) ** 2)
    C += [('vk-yoyo',) + x for x in [('w_f', wf, None, 'Torna'), ('l_0', R * sq(k), None, 'Torna'), ('t_l', l / (R * w0 * pi / 30), None, 'Torna'), ('E_0', (IS + m * R * R) / 2 * (w0 * pi / 30) ** 2, None, 'Torna'), ('E_f', IS / 2 * (wf * pi / 30) ** 2, None, 'Torna')]]
    return C


def casi_sistemi():
    D2R, C = pi / 180, []
    r = RT + 550
    T = 2 * pi * sq(r ** 3 / MU)
    fe = math.acos(sq(550 ** 2 + 2 * RT * 550) / (r * math.cos(20 * D2R))) / D2R
    Te = fe / 180 * T
    Td = T - Te
    psa = (70 * Te / 0.6 + 84 * Td / 0.8) / Td
    pb = 0.28 * 1361 * 0.77 * math.cos(23.5 * D2R)
    pf = pb * (1 - 0.0275) ** 5
    C += [('vk-pow',) + x for x in [('T', T / 60, None, 'Torna'), ('b_c', math.asin(RT / r) / D2R, None, 'Torna'), ('T_e', Te / 60, None, 'Torna'), ('T_e', Te / 30, None, 'il doppio'), ('T_d', Td / 60, None, 'Torna'), ('N_d', 86400 / T, None, 'Torna'),
          ('P_sa', psa, None, 'Torna'), ('P_b', pb, None, 'Torna'), ('P_b', pb / math.cos(23.5 * D2R), None, 'cos'), ('P_f', pf, None, 'Torna'), ('A', psa / pf, None, 'Torna'), ('A', psa / pb, None, 'PBOL'),
          ('E_e', 70 * Te / 3600 / 0.9, None, 'Torna'), ('C_r', 70 * Te / 3600 / 0.9 / 0.3 / 2, None, 'Torna'), ('C_r', 70 * Te / 3600 / 0.9 / 2, None, 'DoD/100')]]
    # sfera senza albedo: conto chiuso
    A, sb = pi * 0.8 ** 2, 5.670374419e-8
    qs, qi = 0.25 * 1400 * pi * 0.8 ** 2 / 4, 0.85 * 250 * (1 - sq(1 - (RT / r) ** 2)) / 2 * A
    Th = ((qs + qi + 84) / (0.85 * sb * A)) ** 0.25
    C += [('vk-th',) + x for x in [('A_r', A, None, 'Torna'), ('s_h', qs, None, 'Torna'), ('i_h', qi, None, 'Torna'), ('C_h', Th - 273.15, None, 'Torna'), ('C_h', Th, None, 'kelvin'), ('C_h', ((qs + qi) / (0.85 * sb * A)) ** 0.25 - 273.15, None, 'salti il termine')]]
    mn, mm = 100 + 50 + 20, 100 * 0.2 + 50 * 0.1 + 20 * 0.05
    ms = (mn + mm) * 0.2
    md = mn + mm + ms
    dv = 30 * 1.05 + 12 * 5 * 2
    mp = md * (math.exp(dv / 220 / G0) - 1) * 1.02
    C += [('vk-bud',) + x for x in [('m_m', mm, None, 'Torna'), ('m_s', ms, None, 'Torna'), ('m_s', mn * 0.2, None, 'salti il termine'), ('m_d', md, None, 'Torna'), ('m_d', mn + mm, None, 'salti il termine'), ('dv', dv, None, 'Torna'), ('dv', 30 * 1.05 + 12 * 5, None, 'Non torna'),
          ('m_p', mp, None, 'Torna'), ('m_l', md + mp, None, 'Torna'), ('P_l', (60 * 0.3 + 25) * 1.1, None, 'Torna'), ('P_l', 60 * 0.3 + 25, None, 'k/100'), ('P_o', 25 * 1.1, None, 'Torna')]]
    return C


def casi_lagrange():
    ga, gb, D = 398600.4355, 4902.8001, 384400
    mu = gb / (ga + gb)
    n = sq((ga + gb) / D ** 3)

    def zero(f, a, b):          # per tentativi, dimezzando
        for _ in range(200):
            c = (a + b) / 2
            a, b = (c, b) if (f(c) > 0) == (f(a) > 0) else (a, c)
        return a
    x1 = zero(lambda x: x - (1 - mu) / (x + mu) ** 2 + mu / (1 - mu - x) ** 2, 0.5, 0.98)
    x2 = zero(lambda x: x - (1 - mu) / (x + mu) ** 2 - mu / (x - 1 + mu) ** 2, 1.0, 2.0)
    x3 = zero(lambda x: x + (1 - mu) / (x + mu) ** 2 + mu / (x - 1 + mu) ** 2, -2.0, -0.5)
    C = [('vk-pun',) + x for x in [('mu', mu, None, 'Torna'), ('mu', gb / ga, None, 'Non torna'), ('T_g', 2 * pi / n / 86400, None, 'Torna'), ('d_1', (1 - mu - x1) * D, None, 'Torna'), ('d_1', D * (mu / 3) ** (1 / 3), None, 'formula approssimata'), ('d_1', (x1 + mu) * D, None, 'dalla Terra'),
         ('d_2', (x2 - 1 + mu) * D, None, 'Torna'), ('d_2', x2 * D, None, 'baricentro'), ('d_3', (-mu - x3) * D, None, 'Torna'), ('d_3', D, None, 'stessa distanza')]]
    r = RT + 200
    v = sq(ga / r) + 3.13
    x0, V = -mu - r / D, n * D
    c = x0 * x0 + 2 * (1 - mu) / (r / D) + 2 * mu / abs(x0 - 1 + mu)
    cj = c - ((v - n * r) / V) ** 2
    C += [('vk-pun',) + x for x in [('v', v, None, 'Torna'), ('C', cj, None, 'Torna'), ('C', cj + mu * (1 - mu), None, 'altra definizione'), ('C', cj / 2, None, 'metà di C'), ('C', c - (v / V) ** 2, None, 'assi fermi')]]
    x, y, w = 200000 / D - mu, 1000 / D, math.hypot(0.1, 0.8) / V
    cj = x * x + y * y + 2 * (1 - mu) / math.hypot(x + mu, y) + 2 * mu / math.hypot(x - 1 + mu, y) - w * w
    return C + [('vk-tra', 'C', cj, None, 'Torna'), ('vk-tra', 'C', cj + mu * (1 - mu), None, 'altra definizione')]


def casi_volo():
    n = sq(MU / (RT + 418) ** 3)
    t, x0, y0, z0, x1 = 2400, -2500, -7000, 300, -400
    s, c = math.sin(n * t), math.cos(n * t)
    # le due equazioni di Clohessy e Wiltshire nel piano, risolte con Cramer
    a11, a12, a21, a22 = s / n, 2 * (1 - c) / n, -2 * (1 - c) / n, (4 * s - 3 * n * t) / n
    b1, b2 = x1 - (4 - 3 * c) * x0, -y0 - 6 * (s - n * t) * x0
    d = a11 * a22 - a12 * a21
    u, w, q = (b1 * a22 - a12 * b2) / d, (a11 * b2 - a21 * b1) / d, -c * z0 * n / s
    d1 = math.hypot(u, w + 1.5 * n * x0, q)
    uf, wf, qf = 3 * n * s * x0 + c * u + 2 * s * w, 6 * n * (c - 1) * x0 - 2 * s * u + (4 * c - 3) * w, -n * s * z0 + c * q
    d2 = math.hypot(uf, -1.5 * n * x1 - wf, qf)
    return [('vk-avv',) + x for x in [('dv_1', d1, None, 'Torna'), ('dv_2', d2, None, 'Torna'), ('dv', d1 + d2, None, 'Torna'), ('dv', d1, None, 'Per partire'), ('dv_1', math.hypot(u, w, q), None, 'salti il termine')]]


# la pagina con i dati dei casi; %s è la scheda
APRI = {'orbite': 'orbite.html#hp=413&ha=422&inc=51.64&raan=0&argp=0&nu=30&mv=hoh&h1=300&h2=35786&m=%s',
        'propulsione': 'propulsione.html#risp=348&rm0=126500&rmp=107500&rF=981&sn=2&smo=a&si1=300&ss1=22.2&sp1=410.9&si2=348&ss2=4&sp2=107.5&spl=22.8&sh=200&sgl=1500&sdl=150&ssl=250&slat=28.5&ug=1.22&upc=9.7&utc=3670&umm=22.6&uf=845&ueps=16&upa=101.325&m=%s',
        'comunicazioni': 'comunicazioni.html#fD=2200&h=550&el=10&sP=2&sLl=1&sG=6&gD=3.7&gE=55&gT=200&Lp=0.5&Lpol=0.3&La=0.3&RbD=10000&modD=rs&Li=2&Mt=3&ch=700&ce=10&ci=98.2&rr=26561.75&nf=1575.42&nte=10&m=%s',
        'strutture': 'strutture.html#mat=al7075&lv=vegac&bc=free&R=0.47&t=1.6&L=1.2&mass=1500&hcg=1.6&dT=60&m=%s',
        'assetto': 'assetto.html#Ix=10&Iy=15&Iz=20&wx=0.5&wy=30&wz=0.5&sIx=76.83&sIy=78.83&sIz=3.333&sh=700&h=700&lam=1.9&Imax=90&Imin=60&th=1&As=2&cps=0.3&refl=0.6&sinc=0&cpa=0.2&D=1&Td=5.2e-5&hc=700&sa=30&st=60&Isl=90&acc=0.1&Lt=0.5&isp=220&tb=1&life=5&cm=yoyo&yI=420&yR=0.6225&ym=2.866&yw0=46&yl=7&m=%s',
        'sistemi': 'sistemi.html#h=550&beta=20&Pd=84&Pe=70&reg=mppt&eta=28&Id=0.77&th=23.5&dg=2.75&life=5&spw=60&nb=2&nt=0.9&dod=30&shape=sph&dim=0.8&al=0.25&em=0.85&qh=84&qc=58&sh=1400&sc=1322&ah=0&ac=0&irh=250&irc=216&msys=20&isp=220&res=2&lv=250&pmar=10&mb=a*100*20~b*50*10~c*20*5&dv=a*30*1*5~b*12*5*100&pw=a*60*30*0~b*25**&m=%s',
        'lagrange': 'lagrange.html#sy=em&pb=1&h0=200&dv=3.13&ca=mia&sm=em&x0=200000&y0=1000&vx=0.1&vy=0.8&gg=20&m=%s',
        'volo': 'volo.html#mo=tap&hs=418&x0=-2500&y0=-7000&z0=300&x1=-400&y1=0&z1=0&tt=40&m=%s'}
CASI = {'orbite': casi_orbite, 'propulsione': casi_propulsione, 'comunicazioni': casi_comunicazioni, 'strutture': casi_strutture,
        'assetto': casi_assetto, 'sistemi': casi_sistemi, 'lagrange': casi_lagrange, 'volo': casi_volo}
SCHEDA = {'orbite': {'vo': 'orb', 'vm': 'man'}, 'propulsione': {'vr': 'razzo', 'vst': 'stadi', 'vu': 'ugello'}, 'comunicazioni': {'vl': 'link', 'vc': 'cov', 'vn': 'nav'}, 'strutture': {'v-car': 'car', 'v-fre': 'fre', 'v-ins': 'ins', 'v-mat': 'mat'},
          'assetto': {'vk-free': 'free', 'vk-stab': 'stab', 'vk-dist': 'dist', 'vk-ctl': 'ctl', 'vk-yoyo': 'ctl'}, 'sistemi': {'vk-pow': 'pow', 'vk-th': 'th', 'vk-bud': 'bud'},
          'lagrange': {'vk-pun': 'pun', 'vk-tra': 'tra'}, 'volo': {'vk-avv': 'avv'}}
CHIEDI = '''([h,q,x,u])=>{ const s=document.getElementById(h+'Q'), i=document.getElementById(h+'X'), k=document.getElementById(h+'U');
  if (![...s.options].some(o=>o.value===q)) return 'MANCA '+q; s.value=q; s.dispatchEvent(new Event('change')); if (u) { k.value=u; k.dispatchEvent(new Event('change')); }
  i.value=x; k.dispatchEvent(new Event('change')); return document.querySelector('#'+h+' .vkr').innerText; }'''


FINE = r'ALL OK|SOME CHECKS|tutto ok|ATTENZIONE|ERRORI|selfTest ok \[|FALLITO|ci sono errori|fine delle prove|selfTest KO'


def scritto(x, cifre=6):
    return ('%.*g' % (cifre, x) if 1e-3 < abs(x) < 1e6 else '%.*e' % (cifre - 1, x)).replace('.', ',')


# apre le schede una dopo l'altra, come farebbe una persona: qualche pagina fa il conto solo quando la scheda si apre. Rende i riquadri rimasti vuoti
TUTTE = '''async () => { const vuoti=[]; for (const b of document.querySelectorAll('[role=tab][aria-controls^="m-"]')) { if (b.dataset.m==='info') continue; b.click();
  const s=document.getElementById(b.getAttribute('aria-controls')), qui=()=>K.verifica.PAN.filter(P=>s.contains(document.getElementById(P.id)) && !P.L.length).map(P=>P.id);
  for (let k=0; k<300 && (k<2 || qui().length); k++) await new Promise(r=>setTimeout(r,100)); vuoti.push(...qui()); } return vuoti; }'''
# guasta una formula alla volta, dello 0,1% o del poco di più che serve perché si veda con le cifre mostrate, e conta quelle che la prova interna si lascia sfuggire
GUASTA = '''async () => { let viste=0; const no=[]; for (const b of document.querySelectorAll('[role=tab][aria-controls^="m-"]')) { if (b.dataset.m==='info') continue; b.click(); await new Promise(r=>setTimeout(r,300)); for (const P of K.verifica.PAN) { if (!document.getElementById(b.getAttribute('aria-controls')).contains(document.getElementById(P.id))) continue; P.aggiorna(); const f=P.o.foglio; for (const q of new Set(P.L.filter(z=>z.q && z.w && z.w.v && P.F && Number.isFinite(P.V[z.q])).map(z=>z.q))) {
    const w=P.L.find(z=>z.q===q && z.w && z.w.v).w, d=1+Math.max(1e-3, 3*w.tol/Math.abs(w.v)); let male=0, toccata=false;
    P.o.foglio=()=>{ const F0=f(); if (!F0) return F0; const F=Object.assign({},F0,{P:null, passi:F0.passi.slice()}); const k=F.passi.map(s=>s.split('=')[0].trim()).lastIndexOf(q); if (k>=0) { toccata=true; F.passi[k]=F.passi[k].replace('=','= '+d+'*(')+')'; } return F; };
    K.verifica.prova((n,g)=>{ male=g; },P,'guasta'); if (toccata) { if (male) viste++; else no.push(P.id+'.'+q); } } P.o.foglio=f; P.aggiorna(); } } return [viste, no]; }'''

porta, proc = avvia_server(SITO, 8802)
URL = f'http://localhost:{porta}/'
try:
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=ARGOMENTI_CHROMIUM)

        # ---------- 1. prova interna, e formula guastata apposta ----------
        print('Prova interna (?test)', flush=True)
        for nome in PAGINE if '1' in PARTI else []:
            ctx = contesto(br, URL, viewport={'width': 1280, 'height': 900}, locale='it-IT', service_workers='block')
            pg = ctx.new_page()
            righe = []
            pg.on('console', lambda m, righe=righe: righe.append(m.text) if m.text.startswith('selfTest') else None)
            osserva(pg, URL, problemi)
            pg.goto(URL + nome + '.html?test', wait_until='load', timeout=TEMPO_MAX_MS)
            for _ in range(TEMPO_MAX_MS // 100):
                if any(re.search(FINE, r) for r in righe) and any('passaggi confrontati' in r for r in righe):
                    break
                pg.wait_for_timeout(100)
            conto = next((r.split(':')[1].strip() for r in righe if 'passaggi confrontati' in r), '0')
            male = [r for r in righe if re.search(r' FAIL | NO |SOME CHECKS|FALLITO|ATTENZIONE|ERRORI|NON VA|ci sono errori|selfTest KO', r)]
            controlla(any(re.search(FINE, r) for r in righe) and not male and int(conto) > 0, nome + ': passaggi uguali ai risultati', male[:3] or conto + ' righe')
            vuoti = pg.evaluate(TUTTE)
            controlla(not vuoti, nome + ': ogni scheda ha il suo riquadro', vuoti or 'nessuno vuoto')
            viste, sfuggite = pg.evaluate(GUASTA)
            controlla(viste > 0 and not sfuggite, nome + ': ogni formula guastata apposta si vede', sfuggite[:6] or '%d formule' % viste)
            ctx.close()

        # ---------- 2. il giudizio ----------
        for nome, casi in CASI.items() if '2' in PARTI else []:
            print('Numeri giusti e sbagliati: ' + nome, flush=True)
            ctx = contesto(br, URL, viewport={'width': 1280, 'height': 900}, locale='it-IT', service_workers='block')
            pg = ctx.new_page()
            osserva(pg, URL, problemi)
            ora = None
            for h, q, x, u, atteso in casi():
                m = SCHEDA[nome][h]
                if m != ora:
                    pg.goto('about:blank')
                    pg.goto(URL + APRI[nome] % m, wait_until='load', timeout=TEMPO_MAX_MS)
                    pg.wait_for_function('h=>{const e=document.getElementById(h); return e && !e.hidden}', arg=h, timeout=TEMPO_MAX_MS)
                    ora = m
                testo = pg.evaluate(CHIEDI, [h, q, scritto(x), u]).replace('\u00a0', ' ').replace('\u202f', ' ').replace('\n', ' ')
                giusto = atteso in testo and (atteso == 'Torna') == testo.startswith('Torna.')
                controlla(giusto, '%s = %s, atteso «%s»' % (q, scritto(x), atteso), testo[:230])
            ctx.close()

        # ---------- 3. uso ----------
        print('Uso', flush=True)
        ctx = contesto(br, URL, viewport={'width': 1280, 'height': 900}, locale='it-IT', service_workers='block', reduced_motion='reduce')
        pg = ctx.new_page()
        osserva(pg, URL, problemi)
        pg.goto(URL + APRI['orbite'] % 'orb', wait_until='load', timeout=TEMPO_MAX_MS)
        pg.wait_for_function("!document.getElementById('vo').hidden", timeout=TEMPO_MAX_MS)
        pg.click('[data-vk=vo]')
        pg.wait_for_timeout(300)
        controlla(pg.evaluate("document.activeElement.id") == 'voX' and 40 < pg.evaluate("document.getElementById('vo').getBoundingClientRect().top") < 200, 'il tasto porta al riquadro')
        pg.fill('#voX', '1,5487 h')
        pg.wait_for_function("document.querySelector('#vo .vkr').innerText.startsWith('Torna')", timeout=5000)
        controlla(pg.input_value('#voU') == 'h', "l'unità si può scrivere insieme al numero", pg.inner_text('#vo .vkr'))
        ind = pg.evaluate('location.href')
        pg.fill('#ha', '500')
        pg.wait_for_function("document.querySelector('#vo .vkr').innerText.startsWith('Ci sei') || document.querySelector('#vo .vkr').innerText.startsWith('Non')", timeout=5000)
        controlla('500' in pg.inner_text('#vo .vkd'), 'cambiando i dati cambiano risposta e passaggi', pg.inner_text('#vo .vkr'))
        pg.click('#oclr')
        pg.wait_for_function("document.getElementById('vo').hidden", timeout=5000)
        controlla(pg.is_disabled('[data-vk=vo]'), 'senza dati il riquadro non c\'è e il tasto è spento')
        due = ctx.new_page()
        osserva(due, URL, problemi)
        due.goto(ind, wait_until='load', timeout=TEMPO_MAX_MS)
        due.wait_for_function("document.querySelector('#vo .vkr').innerText.startsWith('Torna')", timeout=TEMPO_MAX_MS)
        controlla(due.input_value('#voX') == '1,5487 h' and due.input_value('#voQ') == 'T', "l'indirizzo riapre lo stesso controllo", ind.split('#')[1][:120])
        due.locator('#vo').screenshot(path=str(FOTO / 'verifica-computer.png'))
        ctx.close()

        # ---------- 4. telefono, inglese, dati a caso ----------
        print('Telefono e inglese', flush=True)
        for largo, lingua in [(w, l) for p, w, l in (('4', 390, 'it-IT'), ('5', 320, 'en-GB')) if p in PARTI]:
            ctx = contesto(br, URL, viewport={'width': largo, 'height': 780}, is_mobile=True, has_touch=True, locale=lingua, service_workers='block')
            for nome in PAGINE:
                pg = ctx.new_page()
                osserva(pg, URL, problemi)
                pg.goto(URL + APRI[nome].replace('#', '?lang=' + lingua[:2] + '#') % list(SCHEDA[nome].values())[0], wait_until='load', timeout=TEMPO_MAX_MS)
                pg.wait_for_function('typeof K !== "undefined" && K.verifica && K.verifica.PAN.length', timeout=TEMPO_MAX_MS)
                vuoti = pg.evaluate(TUTTE)
                controlla(not vuoti, '%s a %d px: riquadri pieni' % (nome, largo), vuoti or 'tutti')
                esito = pg.evaluate('''async () => { const fuori=[], bassi=[], testo=[], cx=document.createElement('canvas').getContext('2d'); for (const P of K.verifica.PAN) { const h=document.getElementById(P.id), s=h.closest('section[id^=m-]'); const era=s&&s.hidden; if(s) s.hidden=false;
                    const q=document.getElementById(P.id+'Q'), i=document.getElementById(P.id+'X'), sq=getComputedStyle(q); cx.font=sq.font; for (const o of [...q.options]) { const posto=q.clientWidth-parseFloat(sq.paddingLeft)-parseFloat(sq.paddingRight)-cx.measureText(o.text).width; if (q.offsetParent && posto<24) fuori.push('voce di menu tagliata: '+o.text+' '+Math.round(posto)); q.value=o.value; q.dispatchEvent(new Event('change')); i.value='123,4'; document.getElementById(P.id+'U').dispatchEvent(new Event('change'));
                      if (!h.hidden) { testo.push(h.innerText); h.querySelectorAll('*').forEach(e=>{ if(e.offsetParent && e.clientWidth && e.scrollWidth>e.clientWidth+1 && !/SELECT|INPUT/.test(e.tagName)) fuori.push(o.value+' '+e.className+' '+e.textContent.slice(0,50)); }); } }
                    if (!h.hidden) [q,i].forEach(e=>{ if(e.offsetParent && e.getBoundingClientRect().height<43.5) bassi.push(e.id); }); if(s) s.hidden=era; }
                    return { fuori:fuori.slice(0,5), bassi, testo:testo.join('\\n'), largo:document.documentElement.scrollWidth }; }''')
                guasti = re.findall(r'NaN|undefined|Infinity|\[object', esito['testo'])
                ital = sorted(set(re.findall(r'\b(della|delle|dello|degli|quota|raggio|velocità|metti|salti|usi|torna|passaggi|con|una|giorni|massa|durata|numero|valore)\b', esito['testo']))) if lingua[:2] == 'en' else []
                controlla(not esito['fuori'] and not esito['bassi'] and esito['largo'] <= largo and not guasti and not ital, '%s a %d px in %s' % (nome, largo, lingua[:2]), esito['fuori'] or esito['bassi'] or guasti or ital or 'niente tagliato')
                if nome == 'orbite':
                    pg.click('[role=tab][data-m=orb]')
                    pg.locator('#vo').screenshot(path=str(FOTO / ('verifica-%d.png' % largo)))
                pg.close()
            ctx.close()

        ctx = contesto(br, URL, viewport={'width': 1280, 'height': 900}, locale='it-IT', service_workers='block')
        pg = ctx.new_page()
        osserva(pg, URL, problemi)
        pg.goto(URL + 'orbite.html', wait_until='load', timeout=TEMPO_MAX_MS)
        pg.wait_for_function('K.verifica.PAN.some(P=>P.L.length)', timeout=TEMPO_MAX_MS)
        random.seed(7)
        coppie = [[random.choice(['', str(round(10 ** random.uniform(1.5, 6), 2)), '0', '-3', 'x']) for _ in range(2)] + [str(round(random.uniform(-400, 400), 1)), scritto(10 ** random.uniform(-4, 6)), random.choice(['hp ha', 'rp e', 'a e', 'T e', 'p vp', 'rp eps'])] for _ in range(150)]
        brutti = pg.evaluate('''L => { const no=[]; for (const [a,b,nu,x,c] of L) { SH.forEach(i=>{$(i).value=''}); const [i,j]=c.split(' '); $(i).value=a; $(j).value=b; $('nu').value=nu; ORD=[]; runOrb(); const P=K.verifica.PAN[0]; P.aggiorna(); if($('vo').hidden) continue;
              const q=$('voQ'); for (const o of [...q.options]) { q.value=o.value; q.dispatchEvent(new Event('change')); $('voX').value=x; $('voU').dispatchEvent(new Event('change')); if(/NaN|undefined|Infinity/.test($('vo').innerText)) no.push([a,b,nu,x,c,o.value].join(',')); } } return no; }''', coppie)
        controlla(not brutti, 'mai NaN con 150 orbite a caso', brutti[:4])
        ctx.close()
        br.close()
finally:
    ferma_server(proc)

fine(R, problemi)
