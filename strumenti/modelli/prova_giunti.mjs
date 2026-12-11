// Verifica delle tabelle delle superfici a parti mobili (ISS: giunti SARJ e BGA che seguono il Sole).
// Per direzioni del Sole ŝ in assi corpo fuori dalla griglia delle tabelle (angolo β fra il Sole e il piano dell'orbita, posizione θ
// lungo l'orbita) i giunti si mettono come nell'app (superfici.mjs: giunti()). Poi si confrontano, per la luce del Sole (ŝ), per il
// flusso d'aria lungo la velocità (+y) e inclinato di qualche grado (verso ±z il vento dell'atmosfera che ruota con la Terra, fino a
// circa 2,8° per la ISS; verso x l'errore di puntamento), e per la luce del pianeta (−x):
//   esatto      il modello intero con le parti ruotate, rasterizzato come in superfici.mjs (ogni parte fa ombra alle altre)
//   somma       la somma delle tabelle delle parti, senza le ombre fra parti diverse
//   app         la somma più le correzioni d'ombra delle ancore, come la calcola l'app
// Stampa per ogni caso l'area esposta e lo scarto della forza di radiazione (ρs = ρd = 0,1) e alla fine lo scarto peggiore.
// Uso:  NPIX=768 node prova_giunti.mjs modelli/iss.glb modelli/iss_sup.json
import fs from 'fs';
import { io, triangoli, prepara, momenti, giunti, posa, somma, finale, inPosa } from './superfici.mjs';
const [, , GLB, SUP] = process.argv, G = triangoli(await io.read(GLB)), J = JSON.parse(fs.readFileSync(SUP, 'utf8'));
const dec = s => { const b = Buffer.from(s, 'base64'); return new Float32Array(b.buffer, b.byteOffset, b.length / 4); };
const fisso = { nt: J.fisso.nt, np: J.fisso.np, d: dec(J.fisso.dati) };
const parti = J.parti.map(p => ({ nome: p.nome, padre: p.padre, perno: p.perno, asse: p.asse, e: { nt: p.nt, np: p.np, d: dec(p.dati || J.parti.find(q => q.nome === p.come).dati) } }));
const ancore = J.ancore.map(a => ({ tipo: a.tipo, eps: a.eps, nt: a.nt, np: a.np, d: dec(a.dati) }));
const forza = (o, u) => [0, 1, 2].map(k => -(0.9 * o[0] * u[k] + 0.2 * o[7 + k] + 2 / 3 * 0.1 * o[4 + k]));
const sc = (a, b, u) => { const Fa = forza(a, u), Fb = forza(b, u); return Math.hypot(Fa[0] - Fb[0], Fa[1] - Fb[1], Fa[2] - Fb[2]) / Math.hypot(...Fb); };
const tilt = (ex, ez) => { const x = Math.tan(ex * Math.PI / 180), z = Math.tan(ez * Math.PI / 180), l = Math.hypot(x, 1, z); return [x / l, 1 / l, z / l]; };
const casi = { 'Sole': s => s, 'aria +y': () => [0, 1, 0], 'aria z 2,8°': () => tilt(0, 2.8), 'aria z −1,7°': () => tilt(0, -1.7), 'aria x 0,8 z 2,8': () => tilt(0.8, 2.8), 'aria x 2,4 z 3,2': () => tilt(2.4, 3.2), 'pianeta −x': () => [-1, 0, 0] }, peggio = {};
console.log('β°  θ°   caso         A esatta   somma     app    forza: somma     app');
for (const be of [0, 23, 41, 58, 67, 74]) for (const th of [10, 55, 100, 145, 190, 235, 280, 325]) {
  const b = be * Math.PI / 180, t = th * Math.PI / 180, s = [Math.cos(b) * Math.cos(t), Math.cos(b) * Math.sin(t), Math.sin(b)], g = giunti(s), P = posa(parti, g.al, g.ga), G1 = prepara(inPosa(G, parti, P));
  for (const [nome, f] of Object.entries(casi)) { const u = f(s), e = momenti(G1, u[0], u[1], u[2]), c = somma(fisso, parti, P, u), a = finale(fisso, parti, ancore, s, u), ds = sc(c, e, u), da = sc(a, e, u);
    const w = peggio[nome] || (peggio[nome] = { s: 0, a: 0, ss: '', sa: '', A: 0 }); if (ds > w.s) { w.s = ds; w.ss = `β ${be}°, θ ${th}°`; } if (da > w.a) { w.a = da; w.sa = `β ${be}°, θ ${th}°`; } w.A = Math.max(w.A, Math.abs(a[0] - e[0]) / e[0]);
    console.log(String(be).padStart(2), String(th).padStart(4), ' ', nome.padEnd(17), e[0].toFixed(1).padStart(8), c[0].toFixed(1).padStart(8), a[0].toFixed(1).padStart(8), (100 * ds).toFixed(2).padStart(10) + ' %', (100 * da).toFixed(2).padStart(7) + ' %'); } }
for (const [k, w] of Object.entries(peggio)) console.log('PEGGIO', k.padEnd(17), 'forza: somma', (100 * w.s).toFixed(2), '% (' + w.ss + '), app', (100 * w.a).toFixed(2), '% (' + w.sa + '); area app', (100 * w.A).toFixed(2), '%');
