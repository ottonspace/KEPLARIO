// Verifica delle classi ottiche delle superfici (ISS: celle, retro delle ali, radiatori; superfici.mjs, OTTICA_MODELLI).
// Per direzioni del Sole ŝ in assi corpo fuori dalla griglia (β, θ come in prova_giunti.mjs) i giunti si mettono come nell'app; poi la
// forza di radiazione per unità di pressione, con i valori ottici di ogni classe (gli stessi di OTTICA nella pagina) e la ρs della
// scheda per le superfici senza classe (RS, ρd = 0,1), si calcola in due modi:
//   esatta   il modello intero in posa rasterizzato lungo u, classe per classe (momenti() con le classi)
//   app      le tabelle del totale e delle classi sommate come nell'app (finale(), con le correzioni d'ombra delle ancore)
// e si confronta con il modello di prima (ogni superficie con RS e ρd = 0,1). Casi: luce del Sole lungo ŝ, luce riflessa e infrarosso
// del pianeta dal nadir (−x). Stampa lo scarto peggiore fra app ed esatta e la variazione media rispetto a prima.
// Uso:  NPIX=768 RS=0.3 node prova_ottica.mjs modelli/iss.glb modelli/iss_sup.json modelli/iss_ott.json
import fs from 'fs';
import { io, triangoli, prepara, momenti, giunti, posa, finale, inPosa, classiInPosa, OTTICA_MODELLI } from './superfici.mjs';
const [, , GLB, SUP, OTT] = process.argv, RS = +(process.env.RS || 0.3), ott = OTTICA_MODELLI.iss;
const G = triangoli(await io.read(GLB), ott), J = JSON.parse(fs.readFileSync(SUP, 'utf8')), O = JSON.parse(fs.readFileSync(OTT, 'utf8'));
const dec = s => { const b = Buffer.from(s, 'base64'); return new Float32Array(b.buffer, b.byteOffset, b.length / 4); };
const cls = c => ott.classi.map(n => c && c[n] ? dec(c[n]) : null);
const fisso = { nt: J.fisso.nt, np: J.fisso.np, d: dec(J.fisso.dati), c: cls(O.fisso.classi) };
const parti = J.parti.map((p, i) => { const k = p.come ? J.parti.findIndex(q => q.nome === p.come) : i;
  return { nome: p.nome, padre: p.padre, perno: p.perno, asse: p.asse, e: { nt: p.nt, np: p.np, d: dec(J.parti[k].dati), c: cls(O.parti[k].classi) } }; });
const ancore = J.ancore.map((a, i) => ({ tipo: a.tipo, eps: a.eps, nt: a.nt, np: a.np, d: dec(a.dati), c: cls(O.ancore[i].classi) }));
// [α, ρs, ρd]: gli stessi numeri di OTTICA in sorgente/pagina-sorgente.html
const OTTICA = { celle: { sol: [0.81, 0.19, 0], ir: [0.81, 0.19, 0] }, retro: { sol: [0.90, 0.10, 0], ir: [0.90, 0.10, 0] }, radiatori: { sol: [0.16, 0, 0.84], ir: [0.91, 0, 0.09] } };
const pag = fs.readFileSync(process.env.PAGINA || new URL('../../sorgente/pagina-sorgente.html', import.meta.url), 'utf8');   // PAGINA: se lo script è copiato altrove
const mO = pag.match(/const OTTICA=(\{.*?\});\n/);
if (!mO || JSON.stringify(Function('return ' + mO[1])()) !== JSON.stringify(OTTICA)) throw new Error('OTTICA diversa nella pagina');
// forza per unità di pressione: tot e cl[k] i momenti del totale e della classe k; coeff. senza classe (1 − RS, RS, 0,1)
function forza(tot, cl, u, ir, conClassi) { const W = Array.from(tot), cu = [1 - RS, 0.1, RS];
  const pesa = (q, c1, c3, c2, s) => { for (let j = 0; j < 4; j++) W[j] += s * c1 * q[j]; for (let j = 4; j < 7; j++) W[j] += s * c3 * q[j]; for (let j = 7; j < 10; j++) W[j] += s * c2 * q[j]; for (let j = 10; j < 13; j++) W[j] += s * c3 * q[j]; for (let j = 13; j < 16; j++) W[j] += s * c2 * q[j]; };
  W.fill(0); pesa(tot, cu[0], cu[1], cu[2], 1);
  if (conClassi) ott.classi.forEach((n, k) => { const v = OTTICA[n][ir ? 'ir' : 'sol']; pesa(cl[k], 1 - v[1] - cu[0], v[2] - cu[1], v[1] - cu[2], 1); });
  return [0, 1, 2].map(j => -(W[0] * u[j] + 2 * W[7 + j] + 2 / 3 * W[4 + j])); }
const casi = { 'Sole': [s => s, false], 'pianeta luce': [() => [-1, 0, 0], false], 'pianeta IR': [() => [-1, 0, 0], true] }, peggio = {}, rapp = {};
console.log('β°  θ°   caso           |F| prima   |F| esatta   app−esatta   esatta/prima');
for (const be of [0, 23, 41, 58, 67, 74]) for (const th of [10, 55, 100, 145, 190, 235, 280, 325]) {
  const b = be * Math.PI / 180, t = th * Math.PI / 180, s = [Math.cos(b) * Math.cos(t), Math.cos(b) * Math.sin(t), Math.sin(b)], g = giunti(s), P = posa(parti, g.al, g.ga);
  const G1 = prepara(inPosa(G, parti, P), classiInPosa(G, parti), G.K);
  for (const [nome, [f, ir]] of Object.entries(casi)) { const u = f(s), m = momenti(G1, u[0], u[1], u[2]), te = m.slice(0, 16), ce = ott.classi.map((_, k) => m.slice(16 * (k + 1), 16 * (k + 2)));
    const ta = finale(fisso, parti, ancore, s, u, 0), ca = ott.classi.map((_, k) => finale(fisso, parti, ancore, s, u, k + 1));
    const Fe = forza(te, ce, u, ir, true), Fa = forza(ta, ca, u, ir, true), F0 = forza(te, ce, u, ir, false), n = v => Math.hypot(...v);
    const d = n([Fa[0] - Fe[0], Fa[1] - Fe[1], Fa[2] - Fe[2]]) / n(Fe), r = n(Fe) / n(F0);
    const w = peggio[nome] || (peggio[nome] = { d: 0, dove: '' }); if (d > w.d) { w.d = d; w.dove = `β ${be}°, θ ${th}°`; }
    (rapp[nome] = rapp[nome] || []).push(r);
    console.log(String(be).padStart(2), String(th).padStart(4), ' ', nome.padEnd(14), n(F0).toFixed(1).padStart(10), n(Fe).toFixed(1).padStart(11), (100 * d).toFixed(2).padStart(10) + ' %', r.toFixed(3).padStart(12)); } }
for (const [k, w] of Object.entries(peggio)) { const r = rapp[k], mr = r.reduce((a, b) => a + b, 0) / r.length;
  console.log('PEGGIO', k.padEnd(14), 'app contro esatta', (100 * w.d).toFixed(2), '% (' + w.dove + ');  |F| esatta/prima: media', mr.toFixed(3), ', da', Math.min(...r).toFixed(3), 'a', Math.max(...r).toFixed(3)); }
