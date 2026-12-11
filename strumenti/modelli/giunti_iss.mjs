// Divide il modello della ISS nelle parti che ruotano, per far seguire il Sole ai pannelli come sulla stazione vera.
// Sulla ISS i due giunti SARJ (Solar Alpha Rotary Joint, fra i segmenti S3/S4 e P3/P4 del traliccio) fanno girare tutta la parte
// esterna del traliccio attorno al suo asse, un giro per orbita; gli otto giunti BGA (Beta Gimbal Assembly) girano ciascuna ala
// attorno al proprio albero, per l'angolo fra il Sole e il piano perpendicolare al traliccio (NASA, Reference Guide to the ISS, 2015).
// Nel modello (assi corpo dell'app: x verso lo zenit, y lungo la velocità, z lungo il traliccio) il traliccio esterno comincia
// oltre |z| ≈ 31 m e fra |z| ≈ 27 m e 31 m non c'è niente, salvo la trave lunga che fa da anima a tutto il traliccio: il taglio
// sta a metà di quel vuoto, e i triangoli della trave che lo attraversano sono divisi in due sul piano del taglio.
// Parti che escono (nodi del .glb, con il perno nell'origine del nodo e i vertici relativi al perno):
//   fisso                    tutto quello che non ruota
//   SARJ_P, SARJ_S           traliccio esterno di sinistra (z < 0) e di destra, con l'asse di rotazione lungo z che passa per
//                            il centro della sezione della trave (la trave ha la sezione centrata sull'asse del traliccio)
//   BGA_P4m … BGA_S6p        le 8 ali (2 coperte ciascuna), figlie del loro SARJ: 4 = modulo interno, 6 = esterno,
//                            m/p = verso −y/+y; asse lungo y, sulla linea di mezzo fra le due coperte
// Con i giunti a zero il modello è identico a prima: stessi triangoli e stesse normali (più quelli nati dal taglio della trave).
// Uso:  node giunti_iss.mjs modelli/iss.glb [uscita.glb]     (senza uscita riscrive il file; se è già diviso non fa niente)
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import { prune } from '@gltf-transform/functions';
const [, , FILE, OUT] = process.argv, io = new NodeIO().registerExtensions(ALL_EXTENSIONS), doc = await io.read(FILE), root = doc.getRoot();
if (root.listNodes().some(n => n.getName() === 'SARJ_P')) { console.log('modello già diviso nei giunti: niente da fare'); process.exit(0); }
const buf = root.listBuffers()[0];

// 1. triangoli in assi corpo, con le normali, per materiale; i vertici restano condivisi come nel file
const V = [], T = [];   // V: {p, n}; T: {mat, v:[i,j,k]}
for (const nd of root.listNodes()) { const mesh = nd.getMesh(); if (!mesh) continue; const W = nd.getWorldMatrix();
  const m = [W[0], W[1], W[2], W[4], W[5], W[6], W[8], W[9], W[10]];   // colonne
  const det = m[0] * (m[4] * m[8] - m[7] * m[5]) - m[3] * (m[1] * m[8] - m[7] * m[2]) + m[6] * (m[1] * m[5] - m[4] * m[2]);
  const inv = [(m[4] * m[8] - m[5] * m[7]) / det, (m[2] * m[7] - m[1] * m[8]) / det, (m[1] * m[5] - m[2] * m[4]) / det, (m[5] * m[6] - m[3] * m[8]) / det, (m[0] * m[8] - m[2] * m[6]) / det, (m[2] * m[3] - m[0] * m[5]) / det, (m[3] * m[7] - m[4] * m[6]) / det, (m[1] * m[6] - m[0] * m[7]) / det, (m[0] * m[4] - m[1] * m[3]) / det];
  for (const pr of mesh.listPrimitives()) { if (pr.getMode() !== 4) throw new Error('primitiva non a triangoli');
    const pos = pr.getAttribute('POSITION'), nor = pr.getAttribute('NORMAL'), ind = pr.getIndices(), mat = pr.getMaterial(), base = V.length, e = [0, 0, 0], f = [0, 0, 0];
    for (let i = 0; i < pos.getCount(); i++) { pos.getElement(i, e); nor.getElement(i, f);
      const p = [0, 1, 2].map(r => W[r] * e[0] + W[4 + r] * e[1] + W[8 + r] * e[2] + W[12 + r]);
      const n = [0, 1, 2].map(r => inv[3 * r] * f[0] + inv[3 * r + 1] * f[1] + inv[3 * r + 2] * f[2]), l = Math.hypot(...n);   // (M⁻¹)ᵀ n
      V.push({ p, n: n.map(x => x / l) }); }
    for (let k = 0; k < ind.getCount(); k += 3) T.push({ mat, v: [0, 1, 2].map(j => base + ind.getScalar(k + j)) }); } }
const lo = t => Math.min(...t.v.map(i => V[i].p[2])), hi = t => Math.max(...t.v.map(i => V[i].p[2]));

// 2. piano del taglio per ogni lato: a metà dell'intervallo più largo, fra 20 e 31 m, attraversato solo dalla trave
const tagli = {};
for (const sg of [1, -1]) { const ev = [];
  for (const t of T) { const a = sg * lo(t), b = sg * hi(t), z0 = Math.min(a, b), z1 = Math.max(a, b); if (z1 < 20 || z0 > 31.5) continue; ev.push([z0, z1]); }
  // gli intervalli occupati da triangoli corti (non la trave): il vuoto è lo spazio libero più largo fra loro
  const corti = ev.filter(([a, b]) => b - a < 20).sort((x, y) => x[0] - y[0]); let fine = 20, best = null;
  for (const [a, b] of corti) { if (a > fine && (!best || a - fine > best[1] - best[0])) best = [fine, a]; fine = Math.max(fine, b); }
  if (!best || best[1] - best[0] < 2) throw new Error('vuoto per il taglio non trovato sul lato ' + (sg > 0 ? 'S' : 'P'));
  tagli[sg] = sg * (best[0] + best[1]) / 2; console.log('lato', sg > 0 ? 'S' : 'P', 'vuoto', best.map(x => (sg * x).toFixed(3)).join(' … '), 'm, taglio a z =', tagli[sg].toFixed(3)); }

// 3. asse dei SARJ: centro della sezione della trave (i triangoli che attraversano il taglio)
const assi = {};
for (const sg of [1, -1]) { const zc = tagli[sg], tr = T.filter(t => lo(t) < zc && hi(t) > zc), xs = [], ys = [];
  for (const t of tr) for (const i of t.v) { xs.push(V[i].p[0]); ys.push(V[i].p[1]); }
  assi[sg] = [(Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...ys) + Math.max(...ys)) / 2];
  console.log('lato', sg > 0 ? 'S' : 'P', tr.length, 'triangoli della trave nel taglio; asse SARJ x =', assi[sg][0].toFixed(4), 'y =', assi[sg][1].toFixed(4)); }

// 4. taglio della trave: ogni triangolo che attraversa un piano è diviso in pezzi su ciascun lato (normali interpolate sui lati)
function dividi(t, zc) { const d = t.v.map(i => V[i].p[2] - zc), lati = [[], []];
  for (let k = 0; k < 3; k++) { const a = t.v[k], b = t.v[(k + 1) % 3], da = d[k], db = d[(k + 1) % 3];
    (da >= 0 ? lati[1] : lati[0]).push(a);
    if ((da >= 0) !== (db >= 0)) { const s = da / (da - db), pa = V[a], pb = V[b], n = [0, 1, 2].map(r => pa.n[r] + s * (pb.n[r] - pa.n[r])), l = Math.hypot(...n);
      V.push({ p: [0, 1, 2].map(r => r === 2 ? zc : pa.p[r] + s * (pb.p[r] - pa.p[r])), n: n.map(x => x / l) }); const j = V.length - 1; lati[0].push(j); lati[1].push(j); } }
  const out = []; for (const L of lati) for (let k = 1; k + 1 < L.length; k++) out.push({ mat: t.mat, v: [L[0], L[k], L[k + 1]] }); return out; }
for (const sg of [1, -1]) { const zc = tagli[sg];
  for (let q = T.length - 1; q >= 0; q--) { const t = T[q]; if (lo(t) < zc && hi(t) > zc) T.splice(q, 1, ...dividi(t, zc)); } }

// 5. parti: ogni triangolo va col suo centro; le coperte formano le ali (2 coperte vicine in z, stesso segno di y)
const parte = t => { const c = [0, 1, 2].map(r => (V[t.v[0]].p[r] + V[t.v[1]].p[r] + V[t.v[2]].p[r]) / 3); return c[2] > tagli[1] ? 1 : c[2] < tagli[-1] ? -1 : 0; };
const coperte = T.filter(t => t.mat && t.mat.getName() === 'ISS_SolarBlanket' && parte(t) !== 0);
const ali = [];   // {sg, ys, z0, z1, x0, x1, tri:Set}
for (const t of coperte) { const ps = t.v.map(i => V[i].p), sg = Math.sign(ps[0][2]), sy = Math.sign(ps[0][1]), z0 = Math.min(...ps.map(p => p[2])), z1 = Math.max(...ps.map(p => p[2]));
  let a = ali.find(a => a.sg === sg && a.sy === sy && z0 <= a.z1 + 1.5 && z1 >= a.z0 - 1.5);
  if (!a) { a = { sg, sy, z0, z1, x0: 1e9, x1: -1e9, tri: new Set() }; ali.push(a); }
  a.z0 = Math.min(a.z0, z0); a.z1 = Math.max(a.z1, z1); for (const p of ps) { a.x0 = Math.min(a.x0, p[0]); a.x1 = Math.max(a.x1, p[0]); } a.tri.add(t); }
if (ali.length !== 8) throw new Error('attese 8 ali, trovate ' + ali.length);
for (const a of ali) {   // delle due ali con lo stesso lato e lo stesso verso di y, la più vicina al centro è nel modulo 4 (S4/P4), l'altra nel 6
  const vicine = ali.filter(b => b.sg === a.sg && b.sy === a.sy && Math.abs(b.z0 + b.z1) < Math.abs(a.z0 + a.z1));
  a.nome = 'BGA_' + (a.sg > 0 ? 'S' : 'P') + (vicine.length ? 6 : 4) + (a.sy > 0 ? 'p' : 'm');
  a.perno = [(a.x0 + a.x1) / 2, assi[a.sg][1], (a.z0 + a.z1) / 2];
  console.log(a.nome, a.tri.size, 'triangoli, z', a.z0.toFixed(3), '…', a.z1.toFixed(3), 'asse BGA x =', a.perno[0].toFixed(4), 'z =', a.perno[2].toFixed(4)); }
if (new Set(ali.map(a => a.nome)).size !== 8) throw new Error('nomi delle ali ripetuti');

// 6. nuove mesh: una per parte, una primitiva per materiale, vertici relativi al perno del nodo
function mesh(nome, tri, perno) { const m = doc.createMesh(nome), per = new Map();
  for (const t of tri) { const k = t.mat; (per.get(k) || per.set(k, []).get(k)).push(t); }
  for (const [mat, L] of per) { const idx = new Map(), P = [], N = [], I = [];
    for (const t of L) for (const i of t.v) { let j = idx.get(i); if (j === undefined) { j = P.length / 3; idx.set(i, j); P.push(V[i].p[0] - perno[0], V[i].p[1] - perno[1], V[i].p[2] - perno[2]); N.push(...V[i].n); } I.push(j); }
    const ia = doc.createAccessor().setType('SCALAR').setArray(P.length / 3 > 65535 ? new Uint32Array(I) : new Uint16Array(I)).setBuffer(buf);
    const pr = doc.createPrimitive().setMaterial(mat).setIndices(ia)
      .setAttribute('POSITION', doc.createAccessor().setType('VEC3').setArray(new Float32Array(P)).setBuffer(buf))
      .setAttribute('NORMAL', doc.createAccessor().setType('VEC3').setArray(new Float32Array(N)).setBuffer(buf));
    m.addPrimitive(pr); }
  return m; }
const inAla = new Set(ali.flatMap(a => [...a.tri]));
const scena = root.getDefaultScene() || root.listScenes()[0];
for (const n of scena.listChildren()) { scena.removeChild(n); n.dispose(); }
for (const nd of root.listNodes()) nd.dispose();
const corpo = doc.createNode('corpo'); scena.addChild(corpo);
corpo.addChild(doc.createNode('fisso').setMesh(mesh('fisso', T.filter(t => parte(t) === 0), [0, 0, 0])));
for (const sg of [-1, 1]) { const nome = sg > 0 ? 'SARJ_S' : 'SARJ_P', perno = [assi[sg][0], assi[sg][1], 0];
  const nodo = doc.createNode(nome).setTranslation(perno).setMesh(mesh(nome, T.filter(t => parte(t) === sg && !inAla.has(t)), perno)); corpo.addChild(nodo);
  for (const a of ali.filter(a => a.sg === sg).sort((x, y) => x.nome < y.nome ? -1 : 1))
    nodo.addChild(doc.createNode(a.nome).setTranslation([a.perno[0] - perno[0], a.perno[1] - perno[1], a.perno[2]]).setMesh(mesh(a.nome, [...a.tri], a.perno))); }
await doc.transform(prune());
await io.write(OUT || FILE, doc);
const conta = n => n.getMesh() ? n.getMesh().listPrimitives().reduce((s, p) => s + p.getIndices().getCount() / 3, 0) : 0;
for (const n of root.listNodes()) console.log('nodo', n.getName().padEnd(8), 'triangoli', conta(n), 'traslazione', n.getTranslation().map(x => x.toFixed(4)).join(' '));
console.log('scritto', OUT || FILE, 'triangoli', T.length);
