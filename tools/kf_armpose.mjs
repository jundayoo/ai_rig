// 腕の姿を、手首の行き先から出す道具(F66)。顔の前へ手を持っていく仕草(rig.json の armFx.poses)の角度を決める時に使う。
// 使い方: node tools/kf_armpose.mjs <キャラ> <r|l> <手首 x> <手首 y> [肘 x 肘 y] [--out]
//   手首が (x, y) に来る 肩・肘の角度と lift・short を総当たりで探す(肘は体の前を通る向き = 右腕なら肘の角度が −)。肘の場所は「できれば」の目安(省くと脇の少し前)。
//   出る物: rig.json に書く値と、その時の手首・肘の場所、手の向き(上から時計回りの度)、合わなかった距離 px
import fs from 'fs';
import { armPoint } from '../runtime/arms.js';
const out = process.argv.includes('--out');          // --out = 腕を外から上げる向き(肩 +・肘 +。手を振る時と同じ側)で探す
const [model, side, tx, ty, ex, ey] = process.argv.slice(2).filter((v) => v !== '--out');
if (!model || !side || ty == null) { console.error('使い方: node tools/kf_armpose.mjs <キャラ> <r|l> <手首 x> <手首 y> [肘 x 肘 y]'); process.exit(2); }
const rig = JSON.parse(fs.readFileSync(new URL(`../models/${model}/rig.json`, import.meta.url)));
const J = { ...rig.arms[side], side }, T = [+tx, +ty], sg = side === 'l' ? -1 : 1;
const E = ex != null ? [+ex, +ey] : [J.shoulder[0] + sg * 40, J.shoulder[1] + 110];
let best = null;
for (let sh = out ? 0 : -60; sh <= (out ? 120 : 60); sh += 2) for (let el = out ? 60 : -160; el <= (out ? 180 : -60); el += 2) for (let lf = 0; lf <= 0.5001; lf += 0.05) for (let st = 0; st <= 0.4001; st += 0.1) {
  const ang = { shoulder: sh, elbow: el, wrist: 0, short: st, lift: lf };
  const w = armPoint(J.wrist[0], J.wrist[1], 'hand', J, ang, [0, 0]).slice();
  const e = armPoint(J.elbow[0], J.elbow[1], 'limb', J, ang, [0, 0]).slice();
  const miss = Math.hypot(w[0] - T[0], w[1] - T[1]), d = miss + 0.15 * Math.hypot(e[0] - E[0], e[1] - E[1]);
  if (!best || d < best.d) best = { d, miss, sh, el, lf, st, w, e };
}
const r1 = (v) => Math.round(v * 10) / 10;
const dir = Math.atan2(best.w[0] - best.e[0], -(best.w[1] - best.e[1])) * 180 / Math.PI;
console.log(JSON.stringify({ pose: { side, shoulder: best.sh, elbow: best.el, lift: r1(best.lf * 100) / 100, shortEnd: r1(best.st) }, wrist: best.w.map(r1), elbow: best.e.map(r1), handDir: r1(dir), miss: r1(best.miss) }));
