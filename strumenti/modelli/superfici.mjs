// Tabelle delle superfici esposte dei modelli 3D, per resistenza atmosferica e pressione di radiazione sulla forma vera.
// Per ogni direzione di provenienza ŝ (flusso solare, flusso d'aria, luce e calore del pianeta) su una griglia di 25 × 48 direzioni,
// il modello è rasterizzato in proiezione ortogonale lungo ŝ con un buffer di profondità: conta solo la prima superficie colpita,
// quindi le parti in ombra di altre parti (autoschermatura) non ricevono nulla. Per ogni pixel visibile, area proiettata dA, punto r
// (metri, assi corpo, origine del modello) e normale n̂ rivolta verso la sorgente, con c = n̂·ŝ, si accumulano
//   A = ΣdA, R0 = ΣdA r, N1 = ΣdA n̂, N2 = ΣdA c n̂, Q1 = ΣdA r×n̂, Q2 = ΣdA c r×n̂     (16 numeri per direzione)
// da cui, per un modello di superficie con riflessione speculare ρs e diffusa ρd (Wertz; Montenbruck e Gill 2000):
//   radiazione  F = −P [(1−ρs) A ŝ + 2ρs N2 + ⅔ρd N1],   M = −P [(1−ρs) R0×ŝ + 2ρs Q2 + ⅔ρd Q1]   (rispetto all'origine)
//   resistenza  F = −q CD A v̂,  M = −q CD R0×v̂  (ŝ = v̂, direzione del moto rispetto all'atmosfera)
// Parti mobili: i nodi con il nome che comincia per SARJ_ o BGA_ (strumenti/modelli/giunti_iss.mjs) ruotano nell'app attorno al loro
// perno (l'origine del nodo; SARJ attorno a z, BGA attorno a y). Per loro si scrivono a parte, in «parti», le tabelle nelle coordinate
// del nodo (griglia 13 × 24 direzioni), e in «fisso» quella di tutto il resto; «dati» resta la tabella del modello intero con i giunti
// a zero; una parte uguale a una già scritta (le ali) ha «come» al posto di «dati». L'app somma le parti ruotate, che lascia fuori
// l'ombra di una parte sull'altra; in «ancore» ci sono le correzioni esatte di quell'ombra per la luce del Sole e per il flusso lungo +y,
// in funzione della direzione del Sole che fissa i giunti (vedi correzioni() qui sotto e la nota nell'app).
// Classi ottiche (OTTICA_MODELLI): per i modelli che distinguono i materiali, ogni tabella ha in «classi» anche i 16 momenti delle sole
// superfici di ogni classe (celle, retro delle ali, radiatori...), con le stesse regole; «dati» resta il totale di tutte le superfici.
// Le «classi» stanno in <chiave>_ott.json, con la stessa struttura di <chiave>_sup.json.
// L'app dà a ogni classe le sue proprietà ottiche (tabella OTTICA, con le fonti) e al resto quelle della scheda Veicolo.
// Uso:  NPIX=768 node superfici.mjs <cartella dei .glb> [chiave,chiave,...]     scrive <chiave>_sup.json accanto ai .glb (NPIX: punti per lato)
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import fs from 'fs';
import { pathToFileURL } from 'url';
const [, , DIR, SOLO] = process.argv, NT = 24, NP = 48, NPIX = +(process.env.NPIX || 512);
export const io = new NodeIO().registerExtensions(ALL_EXTENSIONS);
const MOBILE = /^(SARJ|BGA)_/;
// Classi ottiche per modello: nomi delle classi e regole sui materiali. Con dir (assi del modello a riposo) il lato di una superficie rivolto
// alla sorgente con n̂·dir > 0,5 è della classe «si», ogni altro lato (retro e bordi) della classe «no»: come il colore delle celle nell'app.
// Numeri delle classi da 1; 0 = superfici senza classe.
export const OTTICA_MODELLI = {
  iss: { classi: ['celle', 'retro', 'radiatori'], regole: [{ mat: 'ISS_SolarBlanket', dir: [1, 0, 0], si: 1, no: 2 }, { mat: 'ISS_Radiator', si: 3, no: 3 }] } };
// Triangoli del modello: tutti in assi corpo (tutto), quelli fuori dalle parti mobili in assi corpo (fisso), e quelli di ogni parte
// mobile nelle coordinate del suo nodo (parti: nome → {T, padre, perno, asse}). Con ott (OTTICA_MODELLI) ogni triangolo ha due numeri
// di classe, per il lato della sua normale e per l'altro (tuttoC, fissoC, parti[nome].C; le parti non ruotano a riposo).
export function triangoli(doc, ott) {
  const tutto = [], fisso = [], parti = {}, tuttoC = [], fissoC = [];
  const classe = (mat, a, b, c) => { const r = ott && ott.regole.find(q => q.mat === mat); if (!r) return [0, 0]; if (!r.dir) return [r.si, r.si];
    const u = [b[0] - a[0], b[1] - a[1], b[2] - a[2]], w = [c[0] - a[0], c[1] - a[1], c[2] - a[2]], n = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]], l = Math.hypot(n[0], n[1], n[2]) || 1, d = (n[0] * r.dir[0] + n[1] * r.dir[1] + n[2] * r.dir[2]) / l;
    return [d > 0.5 ? r.si : r.no, -d > 0.5 ? r.si : r.no]; };
  const prendi = (nd, M, out, outC) => { const mesh = nd.getMesh(); if (!mesh) return;
    for (const p of mesh.listPrimitives()) { if (p.getMode() !== 4) continue; const pos = p.getAttribute('POSITION'), ind = p.getIndices(), n = ind ? ind.getCount() : pos.getCount(), e = [0, 0, 0], mat = p.getMaterial() ? p.getMaterial().getName() : '';
      const v = i => { pos.getElement(i, e); return [M[0] * e[0] + M[4] * e[1] + M[8] * e[2] + M[12], M[1] * e[0] + M[5] * e[1] + M[9] * e[2] + M[13], M[2] * e[0] + M[6] * e[1] + M[10] * e[2] + M[14]]; };
      for (let k = 0; k + 2 < n; k += 3) { const a = v(ind ? ind.getScalar(k) : k), b = v(ind ? ind.getScalar(k + 1) : k + 1), c = v(ind ? ind.getScalar(k + 2) : k + 2); out.push(...a, ...b, ...c); outC.push(...classe(mat, a, b, c)); } } };
  const I = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
  const visita = (nd, padre) => {
    prendi(nd, nd.getWorldMatrix(), tutto, tuttoC);
    const nome = nd.getName();
    if (MOBILE.test(nome)) { const pr = parti[nome] = { T: [], C: [], padre, perno: nd.getTranslation().slice(), asse: nome.startsWith('SARJ_') ? 'z' : 'y' };
      if (nd.getRotation().some((x, i) => Math.abs(x - (i === 3 ? 1 : 0)) > 1e-9) || nd.getScale().some(x => Math.abs(x - 1) > 1e-9)) throw new Error('parte mobile con rotazione o scala: ' + nome);
      prendi(nd, I, pr.T, pr.C); }
    else if (!padre) prendi(nd, nd.getWorldMatrix(), fisso, fissoC);
    else throw new Error('nodo dentro una parte mobile senza giunto: ' + nome);
    for (const c of nd.listChildren()) visita(c, MOBILE.test(nome) ? nome : padre); };
  const sc = doc.getRoot().getDefaultScene() || doc.getRoot().listScenes()[0];
  for (const n of sc.listChildren()) visita(n, null);
  for (const k in parti) { parti[k].T = new Float64Array(parti[k].T); parti[k].C = Uint8Array.from(parti[k].C); }
  return { tutto: new Float64Array(tutto), fisso: new Float64Array(fisso), parti, tuttoC: Uint8Array.from(tuttoC), fissoC: Uint8Array.from(fissoC), K: ott ? ott.classi.length : 0 };
}
// Preparazione di un insieme di triangoli V (Float64Array, 9 per triangolo, nelle coordinate in cui vanno letti i momenti), con le classi
// ottiche C (2 per triangolo, vedi triangoli()) e il loro numero K.
export function prepara(V, C, K) { const nt = V.length / 9;
  // normali, aree, centroide delle superfici, raggio
  const Nn = new Float64Array(nt * 3), Ar = new Float64Array(nt); let S = 0, cx = 0, cy = 0, cz = 0, R = 0;
  const mn = [1e9, 1e9, 1e9], mx = [-1e9, -1e9, -1e9];
  for (let t = 0; t < nt; t++) { const o = t * 9, ux = V[o + 3] - V[o], uy = V[o + 4] - V[o + 1], uz = V[o + 5] - V[o + 2], wx = V[o + 6] - V[o], wy = V[o + 7] - V[o + 1], wz = V[o + 8] - V[o + 2];
    let nx = uy * wz - uz * wy, ny = uz * wx - ux * wz, nz = ux * wy - uy * wx; const l = Math.hypot(nx, ny, nz); Ar[t] = l / 2; if (l > 0) { nx /= l; ny /= l; nz /= l; } Nn[t * 3] = nx; Nn[t * 3 + 1] = ny; Nn[t * 3 + 2] = nz;
    S += Ar[t]; cx += Ar[t] * (V[o] + V[o + 3] + V[o + 6]) / 3; cy += Ar[t] * (V[o + 1] + V[o + 4] + V[o + 7]) / 3; cz += Ar[t] * (V[o + 2] + V[o + 5] + V[o + 8]) / 3;
    for (let q = 0; q < 9; q += 3) { R = Math.max(R, Math.hypot(V[o + q], V[o + q + 1], V[o + q + 2])); for (let i = 0; i < 3; i++) { mn[i] = Math.min(mn[i], V[o + q + i]); mx[i] = Math.max(mx[i], V[o + q + i]); } } }
  R *= 1.001; const pix = 2 * R / NPIX, Z = new Float32Array(NPIX * NPIX), ID = new Int32Array(NPIX * NPIX), P = new Float64Array(nt * 9);
  // un punto di campionamento a caso dentro ogni pixel (campionamento stratificato): i bordi allineati alla griglia, frequenti nei modelli,
  // non danno errori sistematici sull'area, che restano rumore piccolo e senza segno
  const JX = new Float32Array(NPIX * NPIX), JY = new Float32Array(NPIX * NPIX); let seme = 12345; const caso = () => (seme = (seme * 16807) % 2147483647) / 2147483647;
  for (let q = 0; q < NPIX * NPIX; q++) { JX[q] = caso(); JY[q] = caso(); }
  return { V, nt, Nn, S, cx: cx / S, cy: cy / S, cz: cz / S, mn, mx, R, pix, Z, ID, P, JX, JY, C: C || null, K: C ? K : 0 };
}
// I 16 momenti per la sorgente nella direzione (sx, sy, sz), versore; con le classi ottiche seguono i 16 di ogni classe 1…K.
export function momenti(G, sx, sy, sz) { const { V, nt, Nn, R, pix, Z, ID, P, JX, JY, C, K } = G, dA = pix * pix, acc = new Float64Array(16 * (K + 1));
    // base del piano immagine: u, w ⟂ ŝ
    let ax = Math.abs(sz) < 0.9 ? 0 : 1, ay = 0, az = Math.abs(sz) < 0.9 ? 1 : 0;
    let ux = ay * sz - az * sy, uy = az * sx - ax * sz, uz = ax * sy - ay * sx; const ul = Math.hypot(ux, uy, uz); ux /= ul; uy /= ul; uz /= ul;
    const wx = sy * uz - sz * uy, wy = sz * ux - sx * uz, wz = sx * uy - sy * ux;
    for (let q = 0; q < nt * 3; q++) { const x = V[q * 3], y = V[q * 3 + 1], z = V[q * 3 + 2]; P[q * 3] = (x * ux + y * uy + z * uz + R) / pix; P[q * 3 + 1] = (x * wx + y * wy + z * wz + R) / pix; P[q * 3 + 2] = x * sx + y * sy + z * sz; }
    Z.fill(-Infinity); ID.fill(-1);
    for (let t = 0; t < nt; t++) { const o = t * 9, x0 = P[o], y0 = P[o + 1], z0 = P[o + 2], x1 = P[o + 3], y1 = P[o + 4], z1 = P[o + 5], x2 = P[o + 6], y2 = P[o + 7], z2 = P[o + 8];
      const den = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0); if (Math.abs(den) < 1e-12) continue;
      const X0 = Math.max(0, Math.floor(Math.min(x0, x1, x2))), X1 = Math.min(NPIX - 1, Math.floor(Math.max(x0, x1, x2))), Y0 = Math.max(0, Math.floor(Math.min(y0, y1, y2))), Y1 = Math.min(NPIX - 1, Math.floor(Math.max(y0, y1, y2)));
      for (let py = Y0; py <= Y1; py++) for (let px = X0; px <= X1; px++) { const q = py * NPIX + px, X = px + JX[q], Y = py + JY[q];
        const b1 = ((X - x0) * (y2 - y0) - (x2 - x0) * (Y - y0)) / den, b2 = ((x1 - x0) * (Y - y0) - (X - x0) * (y1 - y0)) / den, b0 = 1 - b1 - b2;
        if (b0 < 0 || b1 < 0 || b2 < 0) continue; const z = b0 * z0 + b1 * z1 + b2 * z2; if (z > Z[q]) { Z[q] = z; ID[q] = t; } } }
    for (let py = 0; py < NPIX; py++) for (let px = 0; px < NPIX; px++) { const q = py * NPIX + px, t = ID[q]; if (t < 0) continue;
      let nx = Nn[t * 3], ny = Nn[t * 3 + 1], nz = Nn[t * 3 + 2], c = nx * sx + ny * sy + nz * sz, k = C ? C[2 * t] : 0;
      if (c < 0) { nx = -nx; ny = -ny; nz = -nz; c = -c; if (C) k = C[2 * t + 1]; }   // superfici a due facce: si usa quella rivolta alla sorgente
      const a = (px + JX[q]) * pix - R, b = (py + JY[q]) * pix - R, d = Z[q], rx = a * ux + b * wx + d * sx, ry = a * uy + b * wy + d * sy, rz = a * uz + b * wz + d * sz;
      const tx = ry * nz - rz * ny, ty = rz * nx - rx * nz, tz = rx * ny - ry * nx, o = 16 * k;
      acc[o] += dA; acc[o + 1] += dA * rx; acc[o + 2] += dA * ry; acc[o + 3] += dA * rz; acc[o + 4] += dA * nx; acc[o + 5] += dA * ny; acc[o + 6] += dA * nz; acc[o + 7] += dA * c * nx; acc[o + 8] += dA * c * ny; acc[o + 9] += dA * c * nz;
      acc[o + 10] += dA * tx; acc[o + 11] += dA * ty; acc[o + 12] += dA * tz; acc[o + 13] += dA * c * tx; acc[o + 14] += dA * c * ty; acc[o + 15] += dA * c * tz; }
    // totale (classe 0 più tutte le altre), poi le classi 1…K
    const out = new Array(16 * (K + 1)); for (let i = 0; i < 16; i++) { let x = 0; for (let k = 0; k <= K; k++) x += acc[16 * k + i]; out[i] = x; }
    for (let i = 16; i < 16 * (K + 1); i++) out[i] = acc[i];
    return out;
}
// Tabella dei 16 momenti per (NT + 1) × NP direzioni (out) e, con le classi ottiche C, quella di ogni classe (cl[k − 1]).
export function tabella(V, NT, NP, C, K) { const G = prepara(V, C, K), n = (NT + 1) * NP * 16, out = new Float32Array(n), cl = [];
  for (let k = 0; k < G.K; k++) cl.push(new Float32Array(n));
  for (let i = 0; i <= NT; i++) for (let j = 0; j < NP; j++) {
    const th = Math.PI * i / NT, ph = 2 * Math.PI * j / NP, sx = Math.sin(th) * Math.cos(ph), sy = Math.sin(th) * Math.sin(ph), sz = Math.cos(th), m = momenti(G, sx, sy, sz), o = (i * NP + j) * 16;
    for (let q = 0; q < 16; q++) out[o + q] = m[q];
    for (let k = 0; k < G.K; k++) for (let q = 0; q < 16; q++) cl[k][o + q] = m[16 * (k + 1) + q];
  }
  return { out, cl, pix: G.pix, S: G.S, cx: G.cx, cy: G.cy, cz: G.cz, mn: G.mn, mx: G.mx, nt: G.nt };
}
// ---- parti mobili: legge d'inseguimento, somma delle tabelle, correzioni d'ombra (le stesse operazioni dell'app) ----
// Legge d'inseguimento del Sole (ISS in «autotrack»): con il Sole in ŝ (assi corpo) il SARJ gira di α = atan2(ŝy, ŝx) attorno a z e
// ogni BGA di γ = −asin(ŝz) attorno al suo asse y: la faccia +x delle ali (le celle) finisce esattamente verso ŝ.
export const giunti = s => ({ al: Math.atan2(s[1], s[0]), ga: -Math.asin(Math.max(-1, Math.min(1, s[2]))) });
const Rz = a => [Math.cos(a), -Math.sin(a), 0, Math.sin(a), Math.cos(a), 0, 0, 0, 1], Ry = a => [Math.cos(a), 0, Math.sin(a), 0, 1, 0, -Math.sin(a), 0, Math.cos(a)];   // per righe
const mm = (A, B) => { const C = new Array(9); for (let r = 0; r < 3; r++) for (let c = 0; c < 3; c++) C[3 * r + c] = A[3 * r] * B[c] + A[3 * r + 1] * B[3 + c] + A[3 * r + 2] * B[6 + c]; return C; };
export const mv = (A, v) => [A[0] * v[0] + A[1] * v[1] + A[2] * v[2], A[3] * v[0] + A[4] * v[1] + A[5] * v[2], A[6] * v[0] + A[7] * v[1] + A[8] * v[2]];
const mtv = (A, v) => [A[0] * v[0] + A[3] * v[1] + A[6] * v[2], A[1] * v[0] + A[4] * v[1] + A[7] * v[2], A[2] * v[0] + A[5] * v[1] + A[8] * v[2]];
const cr = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
// rotazione R (parte → corpo) e posizione t del perno di ogni parte, per i giunti (α, γ); parti = [{nome, padre, perno, asse}]
export function posa(parti, al, ga) { const P = {};
  for (const p of parti) { const Rl = p.asse === 'z' ? Rz(al) : Ry(ga);
    if (!p.padre) P[p.nome] = { R: Rl, t: p.perno.slice() };
    else { const s = P[p.padre], tl = mv(s.R, p.perno); P[p.nome] = { R: mm(s.R, Rl), t: [s.t[0] + tl[0], s.t[1] + tl[1], s.t[2] + tl[2]] }; } }
  return P; }
// lettura bilineare in (θ, φ), come supAt nell'app; e = {nt, np, d, c}: d il totale, c[k − 1] la classe ottica k (null: nessuna superficie)
const tab = (e, k) => k ? (e.c && e.c[k - 1]) || null : e.d;
export function leggi(e, x, y, z, k = 0) { const TAU = 2 * Math.PI, fi = Math.acos(Math.max(-1, Math.min(1, z))) / Math.PI * e.nt, ph = Math.atan2(y, x), fj = (ph < 0 ? ph + TAU : ph) / TAU * e.np, np = e.np, d = tab(e, k);
  if (!d) return new Array(16).fill(0);
  const i = Math.min(e.nt - 1, Math.floor(fi)), ti = fi - i, j0 = Math.floor(fj), tj = fj - j0, j = j0 % np, j2 = (j + 1) % np, a = (i * np + j) * 16, b = (i * np + j2) * 16, c = a + np * 16, g = b + np * 16;
  const w0 = (1 - ti) * (1 - tj), w1 = (1 - ti) * tj, w2 = ti * (1 - tj), w3 = ti * tj, o = new Array(16); for (let k = 0; k < 16; k++) o[k] = w0 * d[a + k] + w1 * d[b + k] + w2 * d[c + k] + w3 * d[g + k]; return o; }
// somma delle tabelle: il resto più ogni parte ruotata (R0 → R R0 + A t, N → R N, Q → R Q + t × R N); parti con .e = tabella; k: classe ottica (0 = totale)
export function somma(fisso, parti, P, u, k = 0) { const o = leggi(fisso, u[0], u[1], u[2], k);
  for (const p of parti) { const { R, t } = P[p.nome], ul = mtv(R, u), q = leggi(p.e, ul[0], ul[1], ul[2], k), A = q[0];
    const R0 = mv(R, [q[1], q[2], q[3]]), N1 = mv(R, [q[4], q[5], q[6]]), N2 = mv(R, [q[7], q[8], q[9]]), Q1 = mv(R, [q[10], q[11], q[12]]), Q2 = mv(R, [q[13], q[14], q[15]]), a1 = cr(t, N1), a2 = cr(t, N2);
    o[0] += A; for (let k = 0; k < 3; k++) { o[1 + k] += R0[k] + A * t[k]; o[4 + k] += N1[k]; o[7 + k] += N2[k]; o[10 + k] += Q1[k] + a1[k]; o[13 + k] += Q2[k] + a2[k]; } }
  return o; }
// vertici del modello intero con le parti nella posa P (G da triangoli()); classiInPosa: le classi ottiche nello stesso ordine
export function inPosa(G, parti, P) { const V = Array.from(G.fisso);
  for (const p of parti) { const { R, t } = P[p.nome], T = G.parti[p.nome].T; for (let q = 0; q < T.length; q += 3) { const v = mv(R, [T[q], T[q + 1], T[q + 2]]); V.push(v[0] + t[0], v[1] + t[1], v[2] + t[2]); } }
  return new Float64Array(V); }
export function classiInPosa(G, parti) { if (!G.K) return null; const C = Array.from(G.fissoC); for (const p of parti) C.push(...G.parti[p.nome].C); return Uint8Array.from(C); }
// Correzioni d'ombra fra parti diverse («ancore»), per le direzioni che contano di più con l'assetto LVLH: la luce del Sole (u = ŝ),
// il flusso d'aria lungo la velocità (u = +y, inclinato di ε = −3°, 0°, +3° verso ±z: l'atmosfera che ruota con la Terra sposta il
// flusso di lato fino a circa 2,8° per la ISS) e la luce del pianeta dal nadir (u = −x). Per ogni ŝ della griglia: modello intero in
// posa, rasterizzato lungo u, meno la somma delle tabelle.
export const ANCORE = [{ tipo: 'sole', nt: 24, np: 48 }, { tipo: 'y', eps: -3, nt: 12, np: 24 }, { tipo: 'y', eps: 0, nt: 12, np: 24 }, { tipo: 'y', eps: 3, nt: 12, np: 24 }, { tipo: 'nadir', nt: 12, np: 24 }];
export const dirAncora = (a, s) => a.tipo === 'sole' ? s : a.tipo === 'nadir' ? [-1, 0, 0] : [0, Math.cos(a.eps * Math.PI / 180), Math.sin(a.eps * Math.PI / 180)];
// Pesi delle ancore per la direzione u: f(d) = (cos d − cos 20°)/(1 − cos 20°) fra 0 e 1, con d la distanza angolare dall'ancora
// (piena sull'ancora, nulla oltre 20°). Le ancore del flusso sono una famiglia in ε: fra due vicine si interpola in ε, e la distanza
// è quella dal piano y-z più l'eventuale tratto oltre ±3°. Se più ancore valgono insieme (il Sole vicino alla velocità) si divide per Σw.
export const C20 = Math.cos(20 * Math.PI / 180), D2R = Math.PI / 180;
const fade = d => Math.max(0, Math.min(1, (Math.cos(d) - C20) / (1 - C20)));
export function pesi(ancore, s, u) { const w = new Array(ancore.length).fill(0), fam = [];
  ancore.forEach((a, i) => { if (a.tipo === 'y') fam.push(i); else { const d = dirAncora(a, s); w[i] = fade(Math.acos(Math.max(-1, Math.min(1, u[0] * d[0] + u[1] * d[1] + u[2] * d[2])))); } });
  if (fam.length && u[1] > 0) { fam.sort((i, j) => ancore[i].eps - ancore[j].eps); const e = Math.atan2(u[2], u[1]) / D2R, off = Math.asin(Math.max(-1, Math.min(1, u[0]))), e0 = ancore[fam[0]].eps, e1 = ancore[fam[fam.length - 1]].eps;
    const fuori = e < e0 ? (e0 - e) * D2R : e > e1 ? (e - e1) * D2R : 0, F = fade(Math.hypot(off, fuori));
    if (F > 0) { if (e <= e0) w[fam[0]] = F; else if (e >= e1) w[fam[fam.length - 1]] = F;
      else for (let k = 0; k + 1 < fam.length; k++) { const a0 = ancore[fam[k]].eps, a1 = ancore[fam[k + 1]].eps; if (e >= a0 && e <= a1) { const l = (e - a0) / (a1 - a0); w[fam[k]] = F * (1 - l); w[fam[k + 1]] = F * l; break; } } } }
  return w; }
// Valore finale per la direzione u con il Sole in s, come nell'app: somma più le correzioni delle ancore pesate (cl: classe ottica, 0 = totale).
export function finale(fisso, parti, ancore, s, u, cl = 0) { const g = giunti(s), P = posa(parti, g.al, g.ga), o = somma(fisso, parti, P, u, cl), w = pesi(ancore, s, u), W = w.reduce((x, y) => x + y, 0);
  if (W > 0) { const k1 = 1 / Math.max(1, W); ancore.forEach((a, i) => { if (!w[i]) return; const q = leggi(a, s[0], s[1], s[2], cl); for (let k = 0; k < 16; k++) o[k] += w[i] * k1 * q[k]; }); }
  return o; }
// correzione d'ombra dell'ancora a: out per il totale, cl[k − 1] per ogni classe ottica k (modello in posa meno la somma, classe per classe)
export function correzioni(G, fisso, parti, a) { const n = (a.nt + 1) * a.np * 16, out = new Float32Array(n), cl = [], CP = classiInPosa(G, parti);
  for (let k = 0; k < G.K; k++) cl.push(new Float32Array(n));
  for (let i = 0; i <= a.nt; i++) for (let j = 0; j < a.np; j++) {
    const th = Math.PI * i / a.nt, ph = 2 * Math.PI * j / a.np, s = [Math.sin(th) * Math.cos(ph), Math.sin(th) * Math.sin(ph), Math.cos(th)], g = giunti(s), P = posa(parti, g.al, g.ga), u = dirAncora(a, s);
    const e = momenti(prepara(inPosa(G, parti, P), CP, G.K), u[0], u[1], u[2]), o = (i * a.np + j) * 16;
    for (let k = 0; k <= G.K; k++) { const c = somma(fisso, parti, P, u, k), d = k ? cl[k - 1] : out; for (let q = 0; q < 16; q++) d[o + q] = e[16 * k + q] - c[q]; } }
  return { out, cl }; }
const b64 = a => Buffer.from(a.buffer).toString('base64');
// tabelle delle classi ottiche che hanno superfici: { nome della classe: base64 }
const classiB64 = (ott, cl) => { if (!ott) return undefined; const o = {}; cl.forEach((t, k) => { if (t.some(x => x !== 0)) o[ott.classi[k]] = b64(t); }); return Object.keys(o).length ? o : undefined; };
const decC = (ott, o) => ott ? ott.classi.map(n => o && o[n] ? new Float32Array(Buffer.from(o[n], 'base64').buffer.slice(0)) : null) : null;
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
const chiavi = SOLO ? SOLO.split(',') : fs.readdirSync(DIR).filter(f => f.endsWith('.glb')).map(f => f.slice(0, -4));
for (const k of chiavi) {
  const t0 = Date.now(), doc = await io.read(`${DIR}/${k}.glb`), ott = OTTICA_MODELLI[k] || null, G = triangoli(doc, ott), mobili = Object.keys(G.parti).length > 0;
  // classi ottiche della tabella intera solo senza parti mobili (con le parti l'app usa fisso, parti e ancore)
  const Tb = tabella(G.tutto, NT, NP, ott && !mobili ? G.tuttoC : null, G.K), { out, pix, S, mn, mx, nt } = Tb;
  const f = v => +v.toPrecision(5);
  const res = { versione: 1, modello: k, nt: NT, np: NP, pixel_m: f(pix), triangoli: nt, area_m2: f(S), centroide_m: [f(Tb.cx), f(Tb.cy), f(Tb.cz)], dimensioni_m: [0, 1, 2].map(i => f(mx[i] - mn[i])),
    ordine: 'A,R0,N1,N2,Q1,Q2 (m², m³ per R0 e Q): righe θ = 0…180° da +z, colonne φ = 0…360° da +x verso +y', dati: b64(out) };
  if (ott) { res.ottica = { classi: ott.classi, regole: ott.regole }; if (!mobili) res.classi = classiB64(ott, Tb.cl); }
  if (mobili) {   // parti mobili: tabella del resto e di ogni parte nelle sue coordinate, su una griglia più rada
    const ntp = NT / 2, npp = NP / 2, F = tabella(G.fisso, NT, NP, ott ? G.fissoC : null, G.K);
    res.fisso = { nt: NT, np: NP, triangoli: F.nt, area_m2: f(F.S), dati: b64(F.out), classi: classiB64(ott, F.cl) }; res.parti = []; const P0 = {};
    for (const [nome, p] of Object.entries(G.parti)) { const P = tabella(p.T, ntp, npp, ott ? p.C : null, G.K);
      const d = b64(P.out), c = classiB64(ott, P.cl), uguale = res.parti.find(q => q.dati === d && JSON.stringify(q.classi) === JSON.stringify(c));   // ali uguali nelle loro coordinate: la tabella si scrive una volta
      res.parti.push(Object.assign({ nome, padre: p.padre, perno: p.perno.map(v => +v.toFixed(6)), asse: p.asse, nt: ntp, np: npp, pixel_m: f(P.pix), triangoli: P.nt, area_m2: f(P.S) }, uguale ? { come: uguale.nome } : { dati: d, classi: c }));
      P0[nome] = P; }
    // le tabelle come le legge l'app (float32, perni arrotondati come nel file), poi le correzioni d'ombra
    const fis = { nt: NT, np: NP, d: F.out, c: decC(ott, res.fisso.classi) }, pts = res.parti.map(p => { const q = res.parti.find(x => x.nome === (p.come || p.nome));
      return { nome: p.nome, padre: p.padre, perno: p.perno, asse: p.asse, e: { nt: p.nt, np: p.np, d: P0[q.nome].out, c: decC(ott, q.classi) } }; });
    res.ancore = ANCORE.map(a => { const r = correzioni(G, fis, pts, a); return Object.assign({ tipo: a.tipo }, a.eps !== undefined ? { eps: a.eps } : {}, { nt: a.nt, np: a.np, dati: b64(r.out), classi: classiB64(ott, r.cl) }); }); }
  // le tabelle delle classi ottiche vanno in un file a parte, <chiave>_ott.json, che l'app carica solo quando calcola la radiazione
  // (non all'ingresso): stessa struttura, solo i campi «classi»; in <chiave>_sup.json resta ottica = {classi, regole, file}
  if (ott) { const sposta = o => { if (!o) return undefined; const c = o.classi; delete o.classi; return c; };
    const out2 = { versione: 1, modello: k, ottica: res.ottica, classi: sposta(res) };
    if (res.fisso) { out2.fisso = { classi: sposta(res.fisso) }; out2.parti = res.parti.map(p => p.come ? { nome: p.nome, come: p.come } : { nome: p.nome, classi: sposta(p) }); out2.ancore = res.ancore.map(a => ({ tipo: a.tipo, eps: a.eps, classi: sposta(a) })); }
    res.ottica.file = `${k}_ott.json`; fs.writeFileSync(`${DIR}/${k}_ott.json`, JSON.stringify(out2)); }
  fs.writeFileSync(`${DIR}/${k}_sup.json`, JSON.stringify(res));
  console.log(k.padEnd(10), nt, 'tri', 'area', f(S), 'pix', f(pix), 'A(+x)', f(out[(NT / 2 * NP) * 16]), 'A(+z)', f(out[0]), ((Date.now() - t0) / 1000).toFixed(1) + ' s');
}
}
