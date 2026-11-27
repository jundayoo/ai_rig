// 手首・肘の行き先と手の向きから、腕の角度を総当たりで出す(make_cheek.py が使う。拍手の時の探し方を道具にした物)。
//   echo '{"model":"ai6","side":"r","wrist":[x,y],"elbow":[x,y],"axis":度}' | node source/hands3d/arm_solve.mjs
// axis = 手の向き(手首 → 指先)。真上から、体の外へ何度か。返す値 = { shoulder, elbow, lift, short, wrist(手首の角度), wristAt, elbowAt, miss(px) }
import fs from 'fs';
import { armPoint } from '../../runtime/arms.js';
const a = JSON.parse(fs.readFileSync(0, 'utf8'));
const rig = JSON.parse(fs.readFileSync(new URL(`../../models/${a.model || 'ai6'}/rig.json`, import.meta.url)));
const sd = a.side || 'r', J = { ...rig.arms[sd], side: sd }, s = sd === 'l' ? -1 : 1;
const tx = sd === 'l' ? a.wrist[0] : a.wrist[0], T = a.wrist, E = a.elbow;
let best = null;
for (let sh = -60; sh <= 60; sh += 1) for (let el = -175; el <= -40; el += 1) for (let lf = 0; lf <= 0.6001; lf += 0.05) for (let st = 0; st <= 0.4001; st += 0.05) {
  const ang = { shoulder: sh, elbow: el, wrist: 0, short: st, lift: lf };
  const w = armPoint(J.wrist[0], J.wrist[1], 'hand', J, ang, [0, 0]).slice(), e = armPoint(J.elbow[0], J.elbow[1], 'limb', J, ang, [0, 0]).slice();
  const d = Math.hypot(w[0] - T[0], w[1] - T[1]) + 0.5 * Math.hypot(e[0] - E[0], e[1] - E[1]) + 20 * st;          // 前腕の縮めは、同じなら少ない方
  if (!best || d < best.d) best = { d, sh, el, lf, st, w, e, miss: Math.hypot(w[0] - T[0], w[1] - T[1]) };
}
const fx = J.wrist[0] - J.elbow[0], fy = J.wrist[1] - J.elbow[1], fl = Math.hypot(fx, fy);
let bw = null;
for (let wr = -90; wr <= 180; wr += 0.5) {
  const ang = { shoulder: best.sh, elbow: best.el, wrist: wr, short: best.st, lift: best.lf };
  const p0 = armPoint(J.wrist[0], J.wrist[1], 'hand', J, ang, [0, 0]).slice(), p1 = armPoint(J.wrist[0] + fx / fl * 100, J.wrist[1] + fy / fl * 100, 'hand', J, ang, [0, 0]).slice();
  const deg = Math.atan2(-(p1[0] - p0[0]) * s, -(p1[1] - p0[1])) * 180 / Math.PI;
  let df = Math.abs(deg - a.axis); if (df > 180) df = 360 - df;
  if (!bw || df < bw.df) bw = { df, wr };
}
const r1 = (v) => +v.toFixed(1);
console.log(JSON.stringify({ shoulder: best.sh, elbow: best.el, lift: +best.lf.toFixed(2), short: +best.st.toFixed(2), wrist: bw.wr, wristAt: best.w.map(r1), elbowAt: best.e.map(r1), miss: r1(best.miss) }));
