// Facce complanari sovrapposte in un .glb: coppie di triangoli della stessa primitiva (stesso materiale) nello stesso piano, entro
// tol metri, che si coprono. Con i materiali a due facce dell'app due triangoli così si contendono gli stessi pixel e sfarfallano
// (z-fighting). Stampa le coppie oltre 0,5 m² e il totale per materiale, separando le facce con lo stesso verso da quelle opposte.
// Uso:  node facce_doppie.mjs modelli/iss.glb [tol_m, predefinita 0,005]
// Come modulo:  sovrapposizioni(doc, { tol }) → { tot, opposti, stesso, area, per, coppie }  (aree in m², nelle unità del mondo)
import { pathToFileURL } from 'url';

const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]], cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
function clip(P, a, b) { const R = []; const s = (p) => (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]);
  for (let i = 0; i < P.length; i++) { const c = P[i], d = P[(i + 1) % P.length], sc = s(c), sd = s(d); if (sc >= 0) R.push(c); if ((sc >= 0) !== (sd >= 0)) { const t = sc / (sc - sd); R.push([c[0] + t * (d[0] - c[0]), c[1] + t * (d[1] - c[1])]); } } return R; }
const area2 = P => { let s = 0; for (let i = 0; i < P.length; i++) { const a = P[i], b = P[(i + 1) % P.length]; s += a[0] * b[1] - b[0] * a[1]; } return s / 2; };

// Triangoli di ogni primitiva nelle coordinate del mondo (matrice del nodo applicata).
function primitive(doc) { const out = [];
  for (const nd of doc.getRoot().listNodes()) { const mesh = nd.getMesh(); if (!mesh) continue; const W = nd.getWorldMatrix();
    for (const p of mesh.listPrimitives()) { if (p.getMode() !== 4) continue; const pos = p.getAttribute('POSITION'), ind = p.getIndices(), n = ind ? ind.getCount() : pos.getCount(), e = [0, 0, 0];
      const v = i => { pos.getElement(i, e); return [W[0] * e[0] + W[4] * e[1] + W[8] * e[2] + W[12], W[1] * e[0] + W[5] * e[1] + W[9] * e[2] + W[13], W[2] * e[0] + W[6] * e[1] + W[10] * e[2] + W[14]]; };
      const T = []; for (let k = 0; k + 2 < n; k += 3) T.push([v(ind ? ind.getScalar(k) : k), v(ind ? ind.getScalar(k + 1) : k + 1), v(ind ? ind.getScalar(k + 2) : k + 2)]);
      out.push({ node: nd.getName(), mat: p.getMaterial() ? p.getMaterial().getName() : '', T }); } }
  return out; }

export function sovrapposizioni(doc, { tol = 0.005 } = {}) {
  let tot = 0, opposti = 0, stesso = 0, area = 0; const per = {}, coppie = [];
  for (const pr of primitive(doc)) { const T = pr.T, info = [], gruppi = new Map();
    T.forEach((t, i) => { let nrm = cross(sub(t[1], t[0]), sub(t[2], t[0])); const l = Math.hypot(...nrm); if (l < 1e-12) return; nrm = nrm.map(x => x / l); area += l / 2;
      const k = nrm.reduce((m, x, j) => Math.abs(x) > Math.abs(nrm[m]) ? j : m, 0), sg = nrm[k] > 0 ? 1 : -1, nc = nrm.map(x => x * sg), d = dot(nc, t[0]);
      const lo = [0, 1, 2].map(j => Math.min(t[0][j], t[1][j], t[2][j]) - tol), hi = [0, 1, 2].map(j => Math.max(t[0][j], t[1][j], t[2][j]) + tol);
      info[i] = { nc, sg, d, A: l / 2, lo, hi };
      const key = nc.map(x => Math.round(x * 100)).join(','); (gruppi.get(key) || gruppi.set(key, []).get(key)).push(i); });
    for (const ids of gruppi.values()) { if (ids.length < 2) continue;
      // piani vicini: ordinati per distanza dall'origine, catene con passo ≤ tol (nessun confine di arrotondamento)
      ids.sort((a, b) => info[a].d - info[b].d); const piani = []; let cur = [ids[0]];
      for (let q = 1; q < ids.length; q++) { if (info[ids[q]].d - info[ids[q - 1]].d <= tol) cur.push(ids[q]); else { piani.push(cur); cur = [ids[q]]; } } piani.push(cur);
      for (const pl of piani) { if (pl.length < 2) continue;
        // ricerca per intervalli lungo l'asse più parallelo al piano: solo le coppie con le scatole che si toccano
        const nc = info[pl[0]].nc, ax = [0, 1, 2].reduce((m, j) => Math.abs(nc[j]) < Math.abs(nc[m]) ? j : m, 0);
        pl.sort((a, b) => info[a].lo[ax] - info[b].lo[ax]);
        for (let x = 0; x < pl.length; x++) { const a = pl[x], A = info[a];
          for (let y = x + 1; y < pl.length; y++) { const b = pl[y], B = info[b]; if (B.lo[ax] > A.hi[ax]) break;
            if (A.lo[0] > B.hi[0] || B.lo[0] > A.hi[0] || A.lo[1] > B.hi[1] || B.lo[1] > A.hi[1] || A.lo[2] > B.hi[2] || B.lo[2] > A.hi[2]) continue;
            if (dot(A.nc, B.nc) < 0.9999 || Math.abs(A.d - B.d) > tol) continue;
            const u0 = sub(T[a][1], T[a][0]), lu = Math.hypot(...u0), u = u0.map(q => q / lu), w = cross(A.nc, u), pj = p => [dot(sub(p, T[a][0]), u), dot(sub(p, T[a][0]), w)];
            let P = T[a].map(pj), Q = T[b].map(pj); if (area2(P) < 0) P = P.reverse(); if (area2(Q) < 0) Q = Q.reverse();
            let R = P; for (let i = 0; i < 3 && R.length; i++) R = clip(R, Q[i], Q[(i + 1) % 3]); const ov = R.length > 2 ? Math.abs(area2(R)) : 0;
            if (ov > 1e-4 * Math.min(A.A, B.A) && ov > 1e-6) { tot += ov; const op = A.sg !== B.sg; if (op) opposti += ov; else stesso += ov;
              const k = pr.mat + ' · ' + (op ? 'versi opposti' : 'stesso verso'); per[k] = (per[k] || 0) + ov;
              if (ov > 0.5) coppie.push({ mat: pr.mat, node: pr.node, a, b, op, ov, dd: Math.abs(A.d - B.d), c: T[a][0] }); } } } } } }
  return { tot, opposti, stesso, area, per, coppie };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const { NodeIO } = await import('@gltf-transform/core'), { ALL_EXTENSIONS } = await import('@gltf-transform/extensions'), draco3d = (await import('draco3d')).default;
  const [, , FILE, TOL] = process.argv, tol = +(TOL || 0.005);
  const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({ 'draco3d.decoder': await draco3d.createDecoderModule() });
  const r = sovrapposizioni(await io.read(FILE), { tol });
  for (const c of r.coppie) console.log(c.mat, c.node, 'tri', c.a, c.b, c.op ? 'versi opposti' : 'stesso verso', 'sovrapposti', c.ov.toFixed(2), 'm²; dist piani', c.dd.toExponential(1), 'm; centro', c.c.map(q => q.toFixed(2)).join(' '));
  console.log('TOTALE m² sovrapposti', r.tot.toFixed(2), 'su', r.area.toFixed(1), 'm² di superficie'); for (const [k, v] of Object.entries(r.per)) console.log('  ', k, v.toFixed(2));
}
