// Facce complanari sovrapposte in un .glb: coppie di triangoli della stessa primitiva (stesso materiale) nello stesso piano, entro
// tol metri, che si coprono. Con i materiali a due facce dell'app due triangoli così si contendono gli stessi pixel e sfarfallano
// (z-fighting). Stampa le coppie oltre 0,5 m² e il totale per materiale, separando le facce con lo stesso verso da quelle opposte.
// Uso:  node facce_doppie.mjs modelli/iss.glb [tol_m, predefinita 0,005]
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import draco3d from 'draco3d';
const [, , FILE, TOL] = process.argv, tol = +(TOL || 0.005);
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({ 'draco3d.decoder': await draco3d.createDecoderModule() });
const doc = await io.read(FILE), root = doc.getRoot();
const out = [];
for (const nd of root.listNodes()) { const mesh = nd.getMesh(); if (!mesh) continue; const W = nd.getWorldMatrix();
  for (const p of mesh.listPrimitives()) { if (p.getMode() !== 4) continue; const pos = p.getAttribute('POSITION'), ind = p.getIndices(), n = ind ? ind.getCount() : pos.getCount(), e = [0, 0, 0];
    const v = i => { pos.getElement(i, e); return [W[0] * e[0] + W[4] * e[1] + W[8] * e[2] + W[12], W[1] * e[0] + W[5] * e[1] + W[9] * e[2] + W[13], W[2] * e[0] + W[6] * e[1] + W[10] * e[2] + W[14]]; };
    const T = []; for (let k = 0; k + 2 < n; k += 3) T.push([v(ind ? ind.getScalar(k) : k), v(ind ? ind.getScalar(k + 1) : k + 1), v(ind ? ind.getScalar(k + 2) : k + 2)]);
    out.push({ node: nd.getName(), mat: p.getMaterial() ? p.getMaterial().getName() : '', T }); } }
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]], cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
function clip(P, a, b) { const R = []; const s = (p) => (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]);
  for (let i = 0; i < P.length; i++) { const c = P[i], d = P[(i + 1) % P.length], sc = s(c), sd = s(d); if (sc >= 0) R.push(c); if ((sc >= 0) !== (sd >= 0)) { const t = sc / (sc - sd); R.push([c[0] + t * (d[0] - c[0]), c[1] + t * (d[1] - c[1])]); } } return R; }
const area2 = P => { let s = 0; for (let i = 0; i < P.length; i++) { const a = P[i], b = P[(i + 1) % P.length]; s += a[0] * b[1] - b[0] * a[1]; } return s / 2; };
let tot = 0; const per = {};
for (const pr of out) { const T = pr.T, info = [], buckets = new Map();
  T.forEach((t, i) => { let nrm = cross(sub(t[1], t[0]), sub(t[2], t[0])); const l = Math.hypot(...nrm); if (l < 1e-12) return; nrm = nrm.map(x => x / l);
    const k = nrm.reduce((m, x, j) => Math.abs(x) > Math.abs(nrm[m]) ? j : m, 0), sg = nrm[k] > 0 ? 1 : -1, nc = nrm.map(x => x * sg), d = dot(nc, t[0]);
    info[i] = { nc, sg, d, A: l / 2 };
    const key = nc.map(x => Math.round(x * 100)).join(',') + '|' + Math.round(d / tol); (buckets.get(key) || buckets.set(key, []).get(key)).push(i); });
  for (const ids of buckets.values()) { if (ids.length < 2) continue;
    for (let x = 0; x < ids.length; x++) for (let y = x + 1; y < ids.length; y++) { const a = ids[x], b = ids[y], A = info[a], B = info[b];
      if (dot(A.nc, B.nc) < 0.9999 || Math.abs(A.d - B.d) > tol) continue;
      const u0 = sub(T[a][1], T[a][0]), lu = Math.hypot(...u0), u = u0.map(q => q / lu), w = cross(A.nc, u), pj = p => [dot(sub(p, T[a][0]), u), dot(sub(p, T[a][0]), w)];
      let P = T[a].map(pj), Q = T[b].map(pj); if (area2(P) < 0) P = P.reverse(); if (area2(Q) < 0) Q = Q.reverse();
      let R = P; for (let i = 0; i < 3 && R.length; i++) R = clip(R, Q[i], Q[(i + 1) % 3]); const ov = R.length > 2 ? Math.abs(area2(R)) : 0;
      if (ov > 1e-4 * Math.min(A.A, B.A) && ov > 1e-6) { tot += ov; const key = pr.mat + ' · ' + (A.sg === B.sg ? 'stesso verso' : 'versi opposti'); per[key] = (per[key] || 0) + ov;
        if (ov > 0.5) console.log(pr.mat, pr.node, 'tri', a, b, A.sg === B.sg ? 'stesso verso' : 'versi opposti', 'sovrapposti', ov.toFixed(2), 'm²; dist piani', Math.abs(A.d - B.d).toExponential(1), 'm; centro', T[a][0].map(q => q.toFixed(2)).join(' ')); } } } }
console.log('TOTALE m² sovrapposti', tot.toFixed(2)); for (const [k, v] of Object.entries(per)) console.log('  ', k, v.toFixed(2));
