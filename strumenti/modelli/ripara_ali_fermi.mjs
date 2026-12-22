// Rifà i due fogli sottili delle ali di Fermi nel modello NASA originale (prima di prepara.mjs).
// Uso: node ripara_ali_fermi.mjs <fermi.glb della NASA> <uscita.glb>
// Ogni ala ha tre pannelli. Sotto le celle ogni pannello ha due fogli paralleli (GLAST-black e SolarB-SolarPanelBack): un rettangolo con quattro
// fori quadrati. Nel file della NASA a tutti e due mancano triangoli (metà del rettangolo centrale e gli spicchi accanto ai fori), quindi dietro
// l'ala si vedono buchi e strisce di celle. Qui ogni foglio si rifà per intero sulle sue stesse coordinate: bordi, fori, piano e materiale restano quelli.
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import draco3d from 'draco3d';
const [, , DA, A] = process.argv;
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({ 'draco3d.decoder': await draco3d.createDecoderModule() });
const doc = await io.read(DA), root = doc.getRoot();
for (const e of root.listExtensionsUsed()) if (e.extensionName === 'KHR_draco_mesh_compression') e.dispose();
const FOGLI = ['GLAST-black-fl.001', 'SolarB-SolarPanelBack.001'];
const fogli = root.listMeshes().flatMap(m => m.listPrimitives().some(p => /SolarPanelBack/.test(p.getMaterial().getName())) ? m.listPrimitives() : []).filter(p => FOGLI.includes(p.getMaterial().getName()));
if (fogli.length !== 2) throw new Error('fogli delle ali non trovati: ' + fogli.length);
const valori = v => [...v].sort((a, b) => a - b).reduce((L, x) => { if (!L.length || x - L[L.length - 1] > 0.02) L.push(x); return L; }, []);   // valori distinti di una coordinata
const area = t => ((t[1][2] - t[0][2]) * (t[2][0] - t[0][0]) - (t[1][0] - t[0][0]) * (t[2][2] - t[0][2])) / 2;                                   // area con segno nel piano x-z: il segno dà il verso della faccia
for (const p of fogli) {
  const pos = p.getAttribute('POSITION'), ix = p.getIndices().getArray(), piani = [], resto = [];
  for (let i = 0; i < ix.length; i += 3) {
    const t = [0, 1, 2].map(k => pos.getElement(ix[i + k], [])), y = t.map(v => v[1]);
    if (Math.max(...y) - Math.min(...y) < 2e-3) piani.push({ i, t }); else resto.push(ix[i], ix[i + 1], ix[i + 2]);      // resto: i bordi sottili del pannello e dei fori, già completi
  }
  const xs = valori(piani.flatMap(q => q.t.map(v => v[0]))), zs = valori(piani.flatMap(q => q.t.map(v => v[2])));
  if (xs.length !== 6 || zs.length !== 36) throw new Error(`${p.getMaterial().getName()}: ${xs.length} × ${zs.length} linee invece di 6 × 36, il file della NASA è cambiato`);
  const y = piani[0].t[0][1], su = area(piani[0].t) > 0, v0 = ix[piani[0].i], n0 = pos.getCount(), nuovi = [], tri = [];
  let prima = 0, dopo = 0; for (const q of piani) prima += Math.abs(area(q.t));
  for (let k = 0; k < 36; k += 6) {                       // i sei pannelli: bordo, foro, foro, foro, foro, bordo
    const z = zs.slice(k, k + 6), b = n0 + nuovi.length; for (const vz of z) for (const vx of xs) nuovi.push([vx, y, vz]);
    for (let j = 0; j < 5; j++) for (let i = 0; i < 5; i++) {
      if (i % 2 && j % 2) continue;                       // i quattro fori
      const q = [b + j * 6 + i, b + j * 6 + i + 1, b + (j + 1) * 6 + i + 1, b + (j + 1) * 6 + i], giro = area([q[0], q[1], q[2]].map(n => nuovi[n - n0])) > 0 === su ? q : [q[0], q[3], q[2], q[1]];
      tri.push(giro[0], giro[1], giro[2], giro[0], giro[2], giro[3]); dopo += (xs[i + 1] - xs[i]) * (z[j + 1] - z[j]);
    }
  }
  for (const s of p.listSemantics()) {
    const a = p.getAttribute(s), d = a.getElementSize(), T = a.getArray(), U = new T.constructor(T.length + nuovi.length * d), q = [];
    U.set(T); a.getElement(v0, q);
    const c = a.clone().setArray(U); nuovi.forEach((v, n) => c.setElement(n0 + n, s === 'POSITION' ? v : q)); p.setAttribute(s, c);
  }
  p.setIndices(doc.createAccessor().setType('SCALAR').setBuffer(root.listBuffers()[0]).setArray(new Uint32Array([...resto, ...tri])));
  console.log(`${p.getMaterial().getName()}: area ${prima.toFixed(1)} → ${dopo.toFixed(1)}, triangoli ${piani.length} → ${tri.length / 3}`);
}
await io.write(A, doc);
