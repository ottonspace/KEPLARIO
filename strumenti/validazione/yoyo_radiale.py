"""Uso: python3 yoyo_radiale.py (richiede SciPy). Rilascio radiale dello yo-yo: verifica indipendente.
1) fine dello srotolamento (cavo tangente, β = 0): ω e β̇ dalle sole conservazioni di H e T, confronto con la formula tangenziale classica;
2) rotazione del cavo sul suo attacco: equazioni di Lagrange integrate fino al cavo radiale (β = 90°), confronto con la formula della pagina
   (R + l)² = (Jω₀ − Iω)²/(m(Jω₀² − Iω²))."""
import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import brentq
RPM = 2 * np.pi / 60
def caso(I, m, R, l, w0):
    J = I + m * R * R; H0 = J * w0; T0 = 0.5 * J * w0 * w0
    A = I + m * (R * R + l * l)
    # β = 0: H = A ω + m l² β̇ ; 2T = A ω² + 2 m l² ω β̇ + m l² β̇²
    bd = lambda w: (H0 - A * w) / (m * l * l)
    g = lambda w: A * w * w + 2 * m * l * l * w * bd(w) + m * l * l * bd(w) ** 2 - 2 * T0
    ws = np.linspace(-3 * w0, w0, 4001); vals = [g(w) for w in ws]
    roots = [brentq(g, ws[i], ws[i + 1]) for i in range(len(ws) - 1) if vals[i] * vals[i + 1] < 0]
    w1 = [w for w in roots if bd(w) > 1e-9 * w0][0]      # la radice con β̇ > 0: l'altra è il moto rigido iniziale
    K = 1 + I / (m * R * R); p = (l / R) ** 2; wtan = w0 * (K - p) / (K + p)
    # fase 2: y = [β, θ̇, β̇]; (I + m|p|²) θ̇ + m l (R sinβ + l) β̇ = H0 ; (R sinβ + l) θ̈ + l β̈ = R cosβ θ̇²
    def f(t, y):
        b, w, bdt = y; s, c = np.sin(b), np.cos(b); P2 = R * R + 2 * R * l * s + l * l; Q = l * (R * s + l)
        # derivata di H: (I + m P2) ẇ + 2 m R l c b' w + m l R c b' b' + m Q b'' = 0
        M = np.array([[I + m * P2, m * Q], [R * s + l, l]])
        rhs = np.array([-(2 * m * R * l * c * bdt * w + m * l * R * c * bdt * bdt), R * c * w * w])
        wd, bdd = np.linalg.solve(M, rhs); return [bdt, wd, bdd]
    ev = lambda t, y: y[0] - np.pi / 2; ev.terminal = True; ev.direction = 1
    s = solve_ivp(f, (0, 1e4), [0.0, w1, bd(w1)], events=ev, rtol=1e-12, atol=1e-14)
    wR = s.y[1, -1]
    wform = w0 * (J * I - np.sqrt((m * (R + l) ** 2) * I * J * ((m * (R + l) ** 2) - m * R * R))) / (I * (I + m * (R + l) ** 2))
    lform = np.sqrt((J * w0 - I * wR) ** 2 / (m * (J * w0 ** 2 - I * wR ** 2))) - R
    Hend = (I + m * (R + l) ** 2) * wR + m * l * (R + l) * s.y[2, -1]
    return w1, wtan, wR, wform, lform, s.t[-1], Hend / H0 - 1
for I, m, R, l, w0 in [(300.0, 2.866, 0.6225, 12.15, 46 * RPM), (50.0, 1.0, 0.5, 3.0, 30 * RPM), (10.0, 0.4, 0.3, 4.0, 60 * RPM)]:
    w1, wtan, wR, wform, lform, tsw, dH = caso(I, m, R, l, w0)
    print('I %g m %g R %g l %g ω0 %.1f rpm' % (I, m, R, l, w0 / RPM))
    print('   fine srotolamento: conservazioni %.10f rpm, formula tangenziale %.10f rpm' % (w1 / RPM, wtan / RPM))
    print('   cavo radiale: Lagrange %.10f rpm, formula della pagina (yoRad) %.10f rpm; l dalla formula inversa %.10f m (dato %g); rotazione del cavo %.4f s; deriva di H %.1e' % (wR / RPM, wform / RPM, lform, l, tsw, dH))
