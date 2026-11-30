"""Uso: python3 anello_chiuso_poli.py. Poli in anello chiuso del modello linearizzato in LVLH (Wie, cap. 6: x rollio lungo la velocità, y beccheggio contro la normale, z imbardata verso il nadir),
con i guadagni del PD mostrati dalla pagina (ω_n = 0,1 rad/s, ζ = 0,7, inerzie 5; 5,6; 3,4 kg·m², 650 km)."""
import numpy as np
mu = 398600.4418; a = 6378.137 + 650; n = np.sqrt(mu / a**3)
J1, J2, J3 = 5.0, 5.6, 3.4
M = np.diag([J1, J2, J3])
# J1 φ̈ − n(J1 − J2 + J3) ψ̇ + 4n²(J2 − J3) φ = u1 ;  J2 θ̈ + 3n²(J1 − J3) θ = u2 ;  J3 ψ̈ + n(J1 − J2 + J3) φ̇ + n²(J2 − J1) ψ = u3
Kq = np.diag([4 * n**2 * (J2 - J3), 3 * n**2 * (J1 - J3), n**2 * (J2 - J1)])
G = np.zeros((3, 3)); c = n * (J1 - J2 + J3); G[0, 2] = -c; G[2, 0] = c
Kp = np.diag([0.05, 0.056, 0.034]); Kd = np.diag([0.7, 0.784, 0.476])
A = np.block([[np.zeros((3, 3)), np.eye(3)], [-np.linalg.solve(M, Kq + Kp), -np.linalg.solve(M, G + Kd)]])
ev = np.linalg.eigvals(A); ev = ev[np.argsort(ev.real)]
print('n =', n)
for e in ev: print(f'{e.real:+.5f} {e.imag:+.5f}j')
# libration in beccheggio ad anello aperto
KP = (J1 - J3) / J2; print('periodo di libraz. beccheggio', 2 * np.pi / (n * np.sqrt(3 * KP)))
