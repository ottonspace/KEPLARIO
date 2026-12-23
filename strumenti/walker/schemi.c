/* Schemi di Walker con meno satelliti possibile, per la scheda «Costellazione» di comunicazioni.html.
 *
 * Uno schema T/P/F ha T satelliti in P piani con la stessa inclinazione e i nodi a 360°/P; da un piano al successivo ogni satellite è più avanti
 * di F · 360°/T. Il suo raggio R è la distanza, vista dal centro della Terra, fra il punto messo peggio e il q-esimo satellite più vicino, nel
 * momento peggiore: se ogni satellite vede una zona di raggio almeno R, da ogni punto si vedono sempre almeno q satelliti.
 *
 *   cc -O3 -march=native -ffast-math -o schemi schemi.c -lm
 *   ./schemi cerca q fino Pmin Pmax T1 T2-T3 …    per ogni T e P il migliore F e la migliore inclinazione; stampa «T P F i R» solo se nessuno
 *                                                 schema con non più satelliti e non più piani ha un raggio più piccolo
 *   ./schemi rifinisci q fino < elenco            per ogni riga «T P F i R» ritocca l'inclinazione e riscrive il raggio
 *   ./schemi raggio q fino < elenco               solo il raggio, all'inclinazione scritta (la R della riga può essere una stima)
 *
 * q: satelliti che servono insieme (da 1 a 4). fino: latitudine in gradi fino a cui la copertura non deve avere buchi. tabella.py fa tutto il giro. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define RAD (M_PI / 180)
#define MAX_T 1200
#define MAX_Q 4

static int T, Q;
static double FINO;                                     /* radianti */
static float ora[3][MAX_T];                             /* le direzioni dei satelliti alla fase fissata con istante() */

typedef struct { int n; double A[3][MAX_T], B[3][MAX_T]; } Gruppo;      /* direzione del satellite k alla fase t: A cos t + B sin t */
static Gruppo tutti, vicini;

typedef struct { int P, F; double i, c; } Schema;       /* c = coseno del raggio: più è grande, meglio è */
typedef struct { double x[3]; double lat, lon; } Punto;
typedef struct { float c; int punto; float t; } Prova;

static int mcd(int a, int b) { while (b) { int r = a % b; a = b; b = r; } return a; }

static void disponi(int P, int F, double i) {
  const int S = T / P;
  const double ci = cos(i), si = sin(i);
  tutti.n = T;
  for (int k = 0; k < T; k++) {
    const double nodo = 2 * M_PI * (k / S) / P, u = 2 * M_PI * (k % S) / S + 2 * M_PI * F * (k / S) / T;
    const double cn = cos(nodo), sn = sin(nodo), cu = cos(u), su = sin(u);
    tutti.A[0][k] = cn * cu - sn * su * ci;  tutti.A[1][k] = sn * cu + cn * su * ci;  tutti.A[2][k] = su * si;
    tutti.B[0][k] = -cn * su - sn * cu * ci; tutti.B[1][k] = -sn * su + cn * cu * ci; tutti.B[2][k] = cu * si;
  }
}

static void istante(double t) {
  const double c = cos(t), s = sin(t);
  for (int a = 0; a < 3; a++) for (int k = 0; k < T; k++) ora[a][k] = tutti.A[a][k] * c + tutti.B[a][k] * s;
}

/* il q-esimo valore più grande */
static inline double qesimo(const double *d, int n) {
  double v[MAX_Q] = { -2, -2, -2, -2 };
  if (Q == 1) { double m = -2; for (int k = 0; k < n; k++) m = d[k] > m ? d[k] : m; return m; }
  for (int k = 0; k < n; k++) if (d[k] > v[Q - 1]) {
    int j = Q - 1;
    for (; j > 0 && v[j - 1] < d[k]; j--) v[j] = v[j - 1];
    v[j] = d[k];
  }
  return v[Q - 1];
}

static inline float qesimo_ora(const double *x) {       /* lo stesso alla fase fissata, in precisione singola: serve per le griglie */
  float d[MAX_T], v[MAX_Q] = { -2, -2, -2, -2 };
  const float a = x[0], b = x[1], c = x[2];
  for (int k = 0; k < T; k++) d[k] = a * ora[0][k] + b * ora[1][k] + c * ora[2][k];
  if (Q == 1) { float m = -2; for (int k = 0; k < T; k++) m = d[k] > m ? d[k] : m; return m; }
  for (int k = 0; k < T; k++) if (d[k] > v[Q - 1]) {
    int j = Q - 1;
    for (; j > 0 && v[j - 1] < d[k]; j--) v[j] = v[j - 1];
    v[j] = d[k];
  }
  return v[Q - 1];
}

/* sposta il punto x di a verso nord e di b verso est sul piano tangente, così il polo è un punto come gli altri; oltre la latitudine FINO torna sul bordo */
static void sposta(const double *x, double a, double b, double *y) {
  const double r = hypot(x[0], x[1]);
  const double est[3] = { r < 1e-9 ? 0 : -x[1] / r, r < 1e-9 ? 1 : x[0] / r, 0 };
  const double nord[3] = { x[1] * est[2] - x[2] * est[1], x[2] * est[0] - x[0] * est[2], x[0] * est[1] - x[1] * est[0] };
  double m = 0;
  for (int k = 0; k < 3; k++) { y[k] = x[k] + a * nord[k] + b * est[k]; m += y[k] * y[k]; }
  for (int k = 0; k < 3; k++) y[k] /= sqrt(m);
  const double z = sin(FINO);
  if (FINO < M_PI / 2 - 1e-9 && fabs(y[2]) > z) {
    const double q = sqrt((1 - z * z) / (y[0] * y[0] + y[1] * y[1]));
    y[0] *= q; y[1] *= q; y[2] = y[2] > 0 ? z : -z;
  }
}

/* quanto è allineato il punto x con ogni satellite del gruppo, alla fase t */
static void allinea(const Gruppo *g, const double *x, double t, double *d) {
  const double c = cos(t), s = sin(t);
  for (int k = 0; k < g->n; k++)
    d[k] = (x[0] * g->A[0][k] + x[1] * g->A[1][k] + x[2] * g->A[2][k]) * c + (x[0] * g->B[0][k] + x[1] * g->B[1][k] + x[2] * g->B[2][k]) * s;
}

static double coseno(const Gruppo *g, const double *x, double t) { double d[MAX_T]; allinea(g, x, t, d); return qesimo(d, g->n); }

/* mette in `vicini` i satelliti che stanno entro `largo` radianti da x: con mille satelliti le discese lavorano su una trentina */
static void scegli_vicini(const double *x, double t, double largo) {
  double d[MAX_T];
  const double limite = cos(fmin(largo, M_PI));
  allinea(&tutti, x, t, d);
  vicini.n = 0;
  for (int k = 0; k < T; k++) if (d[k] >= limite) {
    for (int a = 0; a < 3; a++) { vicini.A[a][vicini.n] = tutti.A[a][k]; vicini.B[a][vicini.n] = tutti.B[a][k]; }
    vicini.n++;
  }
}

static double a_caso(void) { static unsigned s = 12345; s = s * 1103515245u + 12345u; return ((s >> 8) & 0xffff) / 32768. - 1; }

/* prova i 26 passi vicini e dieci a caso, e dimezza il passo quando nessuno migliora */
static double tasta(const Gruppo *gr, double *x, double *t, double h) {
  double y[3], c = coseno(gr, x, *t);
  for (int giri = 0; h > 1e-5 && giri < 4000; giri++) {
    int meglio = 0;
    for (int e = 0; e < 36 && !meglio; e++) {
      double a, b, g;
      if (e < 26) { const int q = e < 13 ? e : e + 1; a = q % 3 - 1; b = q / 3 % 3 - 1; g = q / 9 - 1; }
      else { a = a_caso(); b = a_caso(); g = a_caso(); }
      sposta(x, a * h, b * h, y);
      const double v = coseno(gr, y, *t + g * h);
      if (v < c - 1e-13) { c = v; memcpy(x, y, sizeof y); *t += g * h; meglio = 1; }
    }
    if (!meglio) h /= 2;
  }
  return c;
}

/* Il coseno dal satellite più vicino è un massimo fra tante funzioni: ha spigoli, e lì una discesa qualsiasi si ferma troppo presto. Al suo posto si
   minimizza con Newton il massimo smussato ln Σ exp(β d) / β, mentre β cresce: alla fine i due coincidono. I Q − 1 satelliti più vicini restano fuori
   dal massimo. Con `fermo` la fase non cambia. Porta x e t nel posto peggiore trovato e ne restituisce il coseno */
static double scendi(const Gruppo *gr, double *x, double *t, double beta0, int fermo) {
  const int n = gr->n;
  double p[3] = { x[0], x[1], x[2] }, tp = *t, meglio = 2;            /* l'ultimo punto accettato */
  for (int giro = 0; giro < 4; giro++) {
    double d[MAX_T], mu = 1;
    const double prima = meglio, v0 = coseno(gr, p, tp);
    char fuori[MAX_T] = { 0 };
    if (v0 < meglio) { meglio = v0; memcpy(x, p, sizeof p); *t = tp; }
    if (Q > 1) {
      allinea(gr, p, tp, d);
      for (int q = 1; q < Q; q++) { int m = -1; for (int k = 0; k < n; k++) if (!fuori[k] && (m < 0 || d[k] > d[m])) m = k; fuori[m] = 1; }
    }
    for (double beta = beta0; beta < 3e7; beta *= 6) {
      double f0 = 1e9, y[3] = { p[0], p[1], p[2] }, ty = tp, G[3] = { 0 }, H[3][3] = { { 0 } };
      for (int passi = 0; passi < 12; passi++) {                      /* y, ty: il punto da provare */
        const double c = cos(ty), s = sin(ty), r = hypot(y[0], y[1]);
        const double est[2] = { r < 1e-9 ? 0 : -y[1] / r, r < 1e-9 ? 1 : y[0] / r };
        const double nord[3] = { -y[2] * est[1], y[2] * est[0], y[0] * est[1] - y[1] * est[0] };
        double top = -2, somma = 0, g[3] = { 0 }, h[3][3] = { { 0 } }, dir[3][MAX_T], vel[3][MAX_T];
        for (int a = 0; a < 3; a++) for (int k = 0; k < n; k++) { dir[a][k] = gr->A[a][k] * c + gr->B[a][k] * s; vel[a][k] = gr->B[a][k] * c - gr->A[a][k] * s; }
        for (int k = 0; k < n; k++) { d[k] = y[0] * dir[0][k] + y[1] * dir[1][k] + y[2] * dir[2][k]; if (!fuori[k] && d[k] > top) top = d[k]; }
        for (int k = 0; k < n; k++) if (!fuori[k] && d[k] > top - 30 / beta) {
          const double w = exp(beta * (d[k] - top));
          const double v[3] = { nord[0] * dir[0][k] + nord[1] * dir[1][k] + nord[2] * dir[2][k], est[0] * dir[0][k] + est[1] * dir[1][k], y[0] * vel[0][k] + y[1] * vel[1][k] + y[2] * vel[2][k] };
          const double nt = w * (nord[0] * vel[0][k] + nord[1] * vel[1][k] + nord[2] * vel[2][k]), et = w * (est[0] * vel[0][k] + est[1] * vel[1][k]);
          somma += w;
          for (int a = 0; a < 3; a++) { g[a] += w * v[a]; h[a][a] -= w * d[k]; for (int b = 0; b < 3; b++) h[a][b] += beta * w * v[a] * v[b]; }
          h[0][2] += nt; h[2][0] += nt; h[1][2] += et; h[2][1] += et;
        }
        const double f = top + log(somma) / beta, vero = qesimo(d, n);
        if (vero < meglio) { meglio = vero; memcpy(x, y, sizeof y); *t = ty; }
        if (f < f0) {
          const int finito = f0 - f < 1e-10;
          for (int a = 0; a < 3; a++) G[a] = g[a] / somma;
          for (int a = 0; a < 3; a++) for (int b = 0; b < 3; b++) H[a][b] = h[a][b] / somma - beta * G[a] * G[b];
          f0 = f; memcpy(p, y, sizeof p); tp = ty; mu *= .2;
          if (finito) break;
        } else mu *= 8;
        /* (H + μ) δ = −G sulle direzioni libere: oltre la latitudine FINO non si va, e con `fermo` il tempo non si muove */
        const int bordo = FINO < M_PI / 2 - 1e-9 && fabs(p[2]) > sin(FINO) - 1e-12 && G[0] * p[2] < 0;
        double M[3][4], delta[3];
        for (int ok = 0; !ok;) {
          for (int a = 0; a < 3; a++) { for (int b = 0; b < 3; b++) M[a][b] = H[a][b] + (a == b ? mu : 0); M[a][3] = -G[a]; }
          for (int z = 0; z < 3; z += 2) if (z == 0 ? bordo : fermo) { for (int b = 0; b < 3; b++) M[z][b] = M[b][z] = 0; M[z][z] = 1; M[z][3] = 0; }
          ok = 1;
          for (int a = 0; a < 3 && ok; a++) {           /* se un perno non è positivo la matrice non lo è: serve un μ più grande */
            if (M[a][a] <= 1e-12) ok = 0;
            else for (int z = a + 1; z < 3; z++) { const double q = M[z][a] / M[a][a]; for (int b = a; b < 4; b++) M[z][b] -= q * M[a][b]; }
          }
          if (!ok) mu = fmax(4 * mu, 1e-3);
        }
        for (int a = 2; a >= 0; a--) { delta[a] = M[a][3]; for (int b = a + 1; b < 3; b++) delta[a] -= M[a][b] * delta[b]; delta[a] /= M[a][a]; }
        const double lungo = sqrt(delta[0] * delta[0] + delta[1] * delta[1] + delta[2] * delta[2]);
        if (lungo < 1e-9) break;
        if (lungo > .05) for (int a = 0; a < 3; a++) delta[a] *= .05 / lungo;
        sposta(p, delta[0], delta[1], y); ty = tp + delta[2];
      }
    }
    if (Q == 1 || meglio > prima - 1e-7) break;         /* con Q > 1 i satelliti lasciati fuori possono essere cambiati: si riprova da qui */
  }
  return meglio;
}

/* il posto peggiore vicino a un punto della griglia. Tre partenze più o meno smussate, e ogni volta un controllo a tentoni: su 252 schemi a caso il
   raggio torna entro 0,0002° con quello di una griglia 1,7 volte più fitta e di quattro partenze */
static double fondo(const double *x0, double t0, double passo, double circa) {
  const double scala = 1 / (sin(circa) * passo);
  const Gruppo *gr = &vicini;
  double c = 2;
  scegli_vicini(x0, t0, circa + 8 * passo);
  if (vicini.n < Q + 3) gr = &tutti;
  for (double b = 2; b < 100; b *= 6) {
    double x[3] = { x0[0], x0[1], x0[2] }, t = t0, v = scendi(gr, x, &t, b * scala, 0), prima;
    int giri = 0;
    do { prima = v; v = fmin(v, tasta(gr, x, &t, passo * .3)); v = fmin(v, scendi(gr, x, &t, 72 * scala, 0)); } while (v < prima - 1e-7 && ++giri < 5);
    if (gr != &tutti && coseno(&tutti, x, t) > v + 1e-9) { gr = &tutti; b /= 6; continue; }        /* contava un satellite lasciato fuori: si rifà con tutti */
    c = fmin(c, v);
  }
  return c;
}

/* punti a distanza `passo` (radianti) dall'equatore alla latitudine FINO, su `giro` radianti di longitudine: l'altro emisfero è uguale, mezzo ciclo dopo */
static Punto *griglia(double passo, double giro, int *n) {
  static Punto *L; static int posto;
  const int righe = (int)ceil(FINO / passo) + 1;
  *n = 0;
  for (int a = righe - 1; a >= 0; a--) {
    const double f = FINO * a / (righe - 1);
    const int m = (int)ceil(giro / passo * fmax(.03, cos(f)));
    for (int k = 0; k < m; k++) {
      if (*n >= posto) { posto = posto ? 2 * posto : 1 << 14; L = realloc(L, posto * sizeof *L); }
      const double l = giro * k / m;
      L[(*n)++] = (Punto){ { cos(f) * cos(l), cos(f) * sin(l), sin(f) }, f, l };
    }
  }
  return L;
}

/* stima veloce: poche fasi, il punto peggiore della griglia e una discesa. Smette appena il risultato è peggio di `soglia` */
static double stima(Schema s, const Punto *G, int n, int fasi, double soglia) {
  static int primo;                                     /* il punto che ha bocciato l'ultimo schema boccia spesso anche il prossimo */
  disponi(s.P, s.F, s.i);
  double c = 2;
  for (int q = 0; q < fasi; q++) {
    const double t = 2 * M_PI / T * mcd(s.P, s.F ? s.F : s.P) * q / fasi;
    istante(t);
    if (primo < n && qesimo_ora(G[primo].x) < soglia) return -2;
    int b = 0; double m = 2;
    for (int p = 0; p < n; p++) { const double v = qesimo_ora(G[p].x); if (v < soglia) { primo = p; return v; } if (v < m) { m = v; b = p; } }
    double x[3] = { G[b].x[0], G[b].x[1], G[b].x[2] }, tx = t;
    c = fmin(c, scendi(&tutti, x, &tx, 60, 1));
    if (c < soglia) return c;
  }
  return c;
}

static int per_coseno(const void *a, const void *b) { const float x = ((const Prova *)a)->c, y = ((const Prova *)b)->c; return x < y ? -1 : x > y; }

/* il raggio esatto: griglia di punti e di fasi, poi una discesa da ogni zona che può nascondere il massimo. La distanza dal satellite non cambia più in
   fretta del punto e della fase, quindi un massimo alto H lascia sulla griglia almeno H − margine: più in basso non serve cercare */
static double esatto(Schema s, double circa, double soglia) {
  static Prova *L, *S; static int posto;
  const int g = mcd(s.P, s.F ? s.F : s.P);
  const double ciclo = 2 * M_PI / T * g, passo = fmin(3.5 * RAD, circa / 7);
  int fasi = 2 * (int)ceil(ciclo / passo * .6), n, prove = 0, fatte = 0;
  if (fasi < 12) fasi = 12;
  const double dt = ciclo / fasi, margine = .71 * passo + .5 * dt;
  const Punto *G = griglia(passo, 2 * M_PI / g, &n);
  if (n * fasi > posto) { posto = n * fasi; L = realloc(L, posto * sizeof *L); S = realloc(S, posto * sizeof *S); }
  disponi(s.P, s.F, s.i);
  double c = 2;
  for (int q = 0; q < fasi; q++) {
    istante(dt * q);
    for (int p = 0; p < n; p++) {
      const float v = qesimo_ora(G[p].x);
      if (v < soglia - 1e-6) return v;
      c = fmin(c, v);
      L[prove++] = (Prova){ v, p, dt * q };
    }
  }
  qsort(L, prove, sizeof *L, per_coseno);
  for (int k = 0; k < prove && acos(L[k].c) >= acos(c) - margine; k++) {
    const double *x = G[L[k].punto].x;
    int nuova = 1;
    for (int z = fatte - 1; z >= 0 && nuova; z--) {
      const double *y = G[S[z].punto].x;
      nuova = fabs(S[z].t - L[k].t) > 1.6 * dt || x[0] * y[0] + x[1] * y[1] + x[2] * y[2] < cos(1.6 * passo);
    }
    if (!nuova) continue;
    S[fatte++] = L[k];
    c = fmin(c, fondo(x, L[k].t, passo, circa));
    if (c < soglia) return c;
  }
  return c;
}

/* sposta l'inclinazione finché il raggio diminuisce */
static void ritocca(Schema *s, double circa) {
  for (double h = .16 * RAD; h > .009 * RAD;) {
    int meglio = 0;
    for (int v = -1; v <= 1 && !meglio; v += 2) {
      Schema k = *s; k.i += v * h;
      if (k.i > M_PI / 2 || k.i < RAD) continue;
      k.c = esatto(k, circa, s->c + 1e-9);
      if (k.c > s->c + 1e-9) { *s = k; meglio = 1; }
    }
    if (!meglio) h /= 2;
  }
}

static void cerca(int P0, int P1, int n, char **quali) {
  static double migliore[MAX_T + 1];
  for (int k = 0; k <= MAX_T; k++) migliore[k] = -2;
  for (int a = 0; a < n; a++) {
    const char *fino_a = strchr(quali[a], '-');
    const int ultimo = atoi(fino_a ? fino_a + 1 : quali[a]);
    for (T = atoi(quali[a]); T <= ultimo && T <= MAX_T; T++) for (int P = P0; P <= T && P <= P1; P++) if (T % P == 0) {
      double limite = -1;
      for (int k = 1; k <= P; k++) limite = fmax(limite, migliore[k]);
      const double largo = T < 20 ? 5 : T < 50 ? 4 : T < 240 ? 3 : T < 500 ? 2.2 : 1.7;
      Schema L[5]; int presi = 0, punti;                /* i cinque sfasamenti più promettenti */
      const Punto *G = griglia(largo * RAD, 2 * M_PI, &punti);
      for (int F = 0; F < P; F++) {
        Schema k = { P, F, 0, -2 };
        for (double i = FINO / RAD < 89 ? fmax(5, FINO / RAD - 35) : 30; i <= 90; i++) {
          Schema p = { P, F, i * RAD, 0 };
          const double soglia = fmax(fmax(limite, k.c), presi == 5 ? L[4].c : -2);
          p.c = stima(p, G, punti, 5, soglia);
          if (p.c > soglia) k = p;
        }
        if (k.c <= limite || (presi == 5 && k.c <= L[4].c)) continue;
        int j = presi < 5 ? presi++ : 4;
        for (; j > 0 && L[j - 1].c < k.c; j--) L[j] = L[j - 1];
        L[j] = k;
      }
      Schema M = { 0, 0, 0, limite };
      for (int k = 0; k < presi; k++) {
        Schema s = L[k];
        if (s.c <= M.c) continue;
        const double circa = acos(s.c);
        G = griglia(largo * .6 * RAD, 2 * M_PI, &punti);
        s.c = stima(s, G, punti, 8, -2);
        for (double h = .5 * RAD; h > .01 * RAD;) {
          int meglio = 0;
          for (int v = -1; v <= 1 && !meglio; v += 2) {
            Schema p = s; p.i += v * h;
            if (p.i > M_PI / 2 || p.i < RAD) continue;
            p.c = stima(p, G, punti, 8, s.c + 1e-9);
            if (p.c > s.c + 1e-9) { s = p; meglio = 1; }
          }
          if (!meglio) h /= 2;
        }
        if (s.c <= M.c) continue;
        s.c = esatto(s, circa, M.c);
        if (s.c <= M.c) continue;
        ritocca(&s, circa);
        M = s;
      }
      if (M.P && acos(M.c) < acos(limite) - 2e-5) { migliore[P] = M.c; printf("%d %d %d %.2f %.4f\n", T, M.P, M.F, M.i / RAD, acos(M.c) / RAD); fflush(stdout); }
    }
  }
}

static void rifinisci(int solo_raggio) {
  Schema s; double i, R;
  while (scanf("%d %d %d %lf %lf", &T, &s.P, &s.F, &i, &R) == 5) {
    s.i = i * RAD;
    if (!solo_raggio) {
      s.c = esatto(s, R * RAD, -2);
      ritocca(&s, R * RAD);
      s.i = floor(s.i / RAD * 100 + .5) / 100 * RAD;    /* il raggio vale per l'inclinazione scritta, al centesimo di grado */
    }
    printf("%d %d %d %.2f %.4f\n", T, s.P, s.F, s.i / RAD, acos(esatto(s, R * RAD, -2)) / RAD); fflush(stdout);
  }
}

int main(int n, char **v) {
  if (n >= 4) { Q = atoi(v[2]); FINO = atof(v[3]) * RAD; }
  if (n >= 7 && !strcmp(v[1], "cerca") && Q >= 1 && Q <= MAX_Q) { cerca(atoi(v[4]), atoi(v[5]), n - 6, v + 6); return 0; }
  if (n == 4 && !strcmp(v[1], "rifinisci") && Q >= 1 && Q <= MAX_Q) { rifinisci(0); return 0; }
  if (n == 4 && !strcmp(v[1], "raggio") && Q >= 1 && Q <= MAX_Q) { rifinisci(1); return 0; }
  fprintf(stderr, "schemi cerca q fino Pmin Pmax T1 T2-T3 …\nschemi rifinisci q fino < elenco\nschemi raggio q fino < elenco\n");
  return 2;
}
