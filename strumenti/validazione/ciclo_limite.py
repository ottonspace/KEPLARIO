"""Uso: python3 ciclo_limite.py (richiede SciPy). Ciclo limite del trigger di Schmitt su ε = θ + τω (Assetto → Propulsori on/off): simulazione indipendente
con solve_ivp ed eventi, contro le formule chiuse della pagina."""
import numpy as np
from scipy.integrate import solve_ivp
D2R = np.pi / 180
def formula(I, T, d, tau, uon, uoff, dtm):
    a, b, h = T / I, abs(d) / I, uon - uoff
    if b == 0:
        ts = h / (tau * a); ton = max(ts, dtm); wl = a * ton / 2; tha = uon - tau * wl
        return dict(thmax=tha + wl * wl / (2 * a), wl=wl, P=4 * tha / wl + 2 * ton, ton=ton)
    ap = a - b; ts = h / (tau * ap); ton = max(ts, dtm); wl = ap * ton / 2; tha = uon - tau * wl
    return dict(thmax=tha + wl * wl / (2 * ap), thturn=tha - wl * wl / (2 * b), wl=wl, P=ton * a / b, ton=ton)
def simula(I, T, d, tau, uon, uoff, dtm, th0, w0, tend):
    t, y, c, ton = 0.0, np.array([th0, w0]), 0, None
    tr = [(t, *y, c)]; fires = []
    eps = lambda y: y[0] + tau * y[1]
    while t < tend:
        f = lambda tt, yy: [yy[1], (c * T + d) / I]
        evs = []
        if c == 0 and abs(eps(y)) >= uon - 1e-12:
            c = -1 if eps(y) > 0 else 1; ton = t; fires.append((t, c)); continue
        if c == 0:
            e1 = lambda tt, yy: eps(yy) - uon; e1.terminal = True; e1.direction = 1
            e2 = lambda tt, yy: eps(yy) + uon; e2.terminal = True; e2.direction = -1
            evs = [e1, e2]
        else:
            if t - ton < dtm - 1e-12:      # accensione più breve
                s = solve_ivp(f, (t, ton + dtm), y, rtol=1e-12, atol=1e-15, max_step=0.05)
                t, y = s.t[-1], s.y[:, -1]; tr.append((t, *y, c)); continue
            g = (lambda tt, yy: eps(yy) - uoff) if c < 0 else (lambda tt, yy: eps(yy) + uoff)
            g.terminal = True; g.direction = -1 if c < 0 else 1; evs = [g]
        s = solve_ivp(f, (t, tend), y, events=evs, rtol=1e-12, atol=1e-15, max_step=2.0)
        t, y = s.t[-1], s.y[:, -1]
        for k in range(len(s.t)): tr.append((s.t[k], s.y[0, k], s.y[1, k], c))
        if s.status == 1:
            if c == 0:
                c = -1 if eps(y) >= uon - 1e-12 else 1; ton = t; fires.append((t, c))
            else: c = 0
        else: break
    return np.array(tr), fires
def regime(tr, fires, P):
    t1 = tr[-1, 0]; m = tr[:, 0] > t1 - 3 * P
    return tr[m, 1].max(), tr[m, 1].min(), np.abs(tr[m, 2]).max()
casi = [('senza disturbo', 500, 1.6, 0.0, 10, 0.5 * D2R, 0.46 * D2R, 0.0),
        ('disturbo 1e-4 N·m (esempio della pagina)', 500, 1.6, 1e-4, 10, 0.5 * D2R, 0.46 * D2R, 0.02),
        ('disturbo 5e-3 N·m', 200, 0.5, 5e-3, 5, 0.3 * D2R, 0.2 * D2R, 0.0)]
for nome, I, T, d, tau, uon, uoff, dtm in casi:
    F = formula(I, T, d, tau, uon, uoff, dtm)
    if d == 0:     # senza disturbo ogni accensione riduce la distanza dal ciclo solo di (τa − ωc)/(τa + ωc) ≈ 0,998: si parte sul ciclo e si guarda se ci resta
        tr, fires = simula(I, T, d, tau, uon, uoff, dtm, uon - tau * F['wl'], F['wl'], 6 * F['P'])
    else:
        tr, fires = simula(I, T, d, tau, uon, uoff, dtm, 3 * D2R, 0.05 * D2R, 40 * F['P'] + 3000)
    same = [f[0] for f in fires if f[1] == fires[-1][1]]; Ps = same[-1] - same[-2]
    thx, thn, wx = regime(tr, fires, F['P'])
    print(nome)
    print('  θmax  formula %.6f°  simulazione %.6f°' % (F['thmax'] / D2R, (thx if d >= 0 else -thn) / D2R))
    if 'thturn' in F: print('  ritorno formula %.6f°  simulazione %.6f°' % (F['thturn'] / D2R, thn / D2R))
    print('  ωc    formula %.7f °/s simulazione %.7f °/s' % (F['wl'] / D2R, wx / D2R))
    print('  P     formula %.4f s  simulazione %.4f s' % (F['P'], Ps if d else (same[-1] - same[-2])))
