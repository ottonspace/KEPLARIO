// Ripara le ali dei pannelli solari della ISS schiacciate dalla semplificazione (prepara.mjs, errore 0,03).
// Nel modello NASA originale ogni ala è una scatola di 3,6 × 33 m con la faccia anteriore a x = −3,465 m e quella posteriore
// a x = −2,859 m (assi corpo dell'app). La semplificazione ne ha schiacciate tre: in una le due facce sono finite nello stesso
// piano (fronte e retro sovrapposti: il pannello sfarfalla, z-fighting), nelle altre due alcuni triangoli sono storti.
// Nel modello originale le 8 ali di un lato (stesso segno di y) sono scatole uguali, larghe 3,619 m lungo z, che differiscono solo
// per la posizione in z (il bordo interno è a |y| = 2,661 m da un lato e 2,668 m dall'altro). Un'ala rovinata si rifà quindi come
// copia di un'ala sana dello stesso lato, spostata lungo z nel suo posto. Il resto del file non cambia.
// Uso:  node ripara_ali_iss.mjs modelli/iss.glb      (riscrive il file; poi si rifanno le superfici con superfici.mjs)
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
const [, , FILE] = process.argv, io = new NodeIO().registerExtensions(ALL_EXTENSIONS), doc = await io.read(FILE);
// dopo giunti_iss.mjs le ali stanno nei nodi BGA_*, una per nodo: questo controllo vale solo per il modello intero, prima della divisione
if (doc.getRoot().listNodes().some(n => n.getName() === 'SARJ_P')) { console.log('modello già diviso nei giunti (ali già riparate): niente da fare'); process.exit(0); }
const TOL = 0.005;   // m
let fatto = false;
for (const nd of doc.getRoot().listNodes()) { const mesh = nd.getMesh(); if (!mesh) continue; const W = nd.getWorldMatrix();
  for (const p of mesh.listPrimitives()) { if (!p.getMaterial() || p.getMaterial().getName() !== 'ISS_SolarBlanket') continue;
    const pos = p.getAttribute('POSITION'), nor = p.getAttribute('NORMAL'), ind = p.getIndices(), n = ind.getCount() / 3;
    if (n < 100) continue;   // le 16 ali grandi stanno in una sola primitiva; l'altra (4 + 4 triangoli) sono i pannelli russi
    // la matrice del nodo è solo scala e traslazione: uno spostamento Δz nel mondo è Δz / sz nelle coordinate locali
    if ([1, 2, 3, 4, 6, 7, 8, 9, 11].some(k => Math.abs(W[k]) > 1e-9 * W[0])) throw new Error('matrice del nodo non prevista');
    const e = [0, 0, 0], wv = i => { pos.getElement(i, e); return [W[0] * e[0] + W[12], W[5] * e[1] + W[13], W[10] * e[2] + W[14]]; };
    const T = []; for (let k = 0; k < n; k++) T.push([0, 1, 2].map(j => ind.getScalar(3 * k + j)));
    const TW = T.map(t => t.map(wv));
    // posti delle ali: coppie consecutive dei valori di z dei vertici
    const zs = [...new Set(TW.flat().map(q => Math.round(q[2] * 100) / 100))].sort((a, b) => a - b);
    if (zs.length !== 16) throw new Error('attesi 16 valori di z, trovati ' + zs.length);
    const ala = {};
    TW.forEach((t, i) => { const z0 = Math.min(...t.map(q => q[2])), k = zs.findIndex(z => Math.abs(z - z0) < 0.02), s = k - (k % 2), y = Math.sign(t[0][1]);
      if (t.some(q => Math.sign(q[1]) !== y || q[2] > zs[s + 1] + 0.02)) throw new Error('triangolo fuori dalle ali: ' + i);
      (ala[s + (y > 0 ? '+' : '-')] = ala[s + (y > 0 ? '+' : '-')] || []).push(i); });
    // ala sana: 12 triangoli con i vertici solo a x = −3,465 e −2,859 m, due triangoli piatti davanti (−3,465) e due dietro (−2,859)
    const XF = -3.465, XB = -2.859, su = (x, x0) => Math.abs(x - x0) < TOL, piatto = (i, x0) => TW[i].every(q => su(q[0], x0));
    const sana = ids => ids.length === 12 && ids.every(i => TW[i].every(q => su(q[0], XF) || su(q[0], XB)))
      && ids.filter(i => piatto(i, XF)).length === 2 && ids.filter(i => piatto(i, XB)).length === 2;
    const togli = new Set(), nuovi = [];   // nuovi: [triangolo sorgente, spostamento z in metri]
    for (let s = 0; s < 16; s += 2) for (const lato of ['+', '-']) { const ids = ala[s + lato] || []; if (sana(ids)) continue;
      // sorgente: l'ala sana dello stesso lato con la stessa larghezza in z, la più vicina
      let best = null; for (let r = 0; r < 16; r += 2) { const src = ala[r + lato] || []; if (r === s || !sana(src) || Math.abs((zs[r + 1] - zs[r]) - (zs[s + 1] - zs[s])) > 0.002) continue;
        if (best === null || Math.abs(zs[r] - zs[s]) < Math.abs(zs[best] - zs[s])) best = r; }
      if (best === null) throw new Error('ala ' + zs[s] + '…' + zs[s + 1] + ' ' + lato + ': nessuna ala sana da copiare');
      // spostamento esatto: differenza dei valori di z veri (non arrotondati) dei bordi delle due ali
      const zmin = list => Math.min(...list.flatMap(i => TW[i].map(q => q[2]))), dz = ids.length ? zmin(ids) - zmin(ala[best + lato]) : zs[s] - zs[best];
      console.log('ala z', zs[s], '…', zs[s + 1], 'm, y', lato, ':', ids.length, 'triangoli sostituiti dai 12 dell\'ala', zs[best], '…', zs[best + 1], 'spostati di', dz.toFixed(4), 'm');
      ids.forEach(i => togli.add(i)); for (const i of ala[best + lato]) nuovi.push([T[i], dz]); }
    if (!nuovi.length) { console.log('nessuna ala da riparare'); fatto = true; continue; }
    const P = Array.from(pos.getArray()), N = Array.from(nor.getArray()), I = [];
    T.forEach((t, i) => { if (!togli.has(i)) I.push(...t); });
    let nv = pos.getCount();
    for (const [t, dz] of nuovi) for (const v of t) { P.push(P[3 * v], P[3 * v + 1], P[3 * v + 2] + dz / W[10]); N.push(N[3 * v], N[3 * v + 1], N[3 * v + 2]); I.push(nv++); }
    pos.setArray(new Float32Array(P)); nor.setArray(new Float32Array(N)); ind.setArray(nv > 65535 ? new Uint32Array(I) : new Uint16Array(I));
    console.log('triangoli', n, '→', I.length / 3); fatto = true; } }
if (!fatto) throw new Error('pannelli della ISS non trovati');
await io.write(FILE, doc);
