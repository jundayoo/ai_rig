// ほっぺに手の上げ下げの通り道を数字で見る(make_cheek.py の型 → 1/30 秒ごとの 肘・手首 の画面の位置)。
//   node source/hands3d/cheek_path.mjs [名前] [--json]
// 見る物: 手首が体の真ん中を越えるか(両手が X に重なる)・前腕の見えている長さ(縮み)・手首の動き(1 コマで何 px)
import fs from 'fs';
import { armPoint } from '../../runtime/arms.js';
import { sampleGesture } from '../../runtime/gestures.js';
const rig = JSON.parse(fs.readFileSync(new URL('../../models/ai6/rig.json', import.meta.url)));
const pts = JSON.parse(fs.readFileSync(new URL('../arm_sheet/cheek1/points.json', import.meta.url)));
const cx = pts.ai6_face.cx;
const names = process.argv.slice(2).filter((a) => !a.startsWith('--'));
const out = {};
for (const name of names.length ? names : ['cheekPalm', 'cheekFinger', 'cheekBoth']) {
  const G = rig.gestures[name], T = G.keys.at(-1)[0], J = { ...rig.arms.r, side: 'r' };
  const al = Math.hypot(J.wrist[0] - J.elbow[0], J.wrist[1] - J.elbow[1]);
  const rows = [];
  for (let i = 0; i <= Math.round(T * 30); i++) {
    const v = sampleGesture(G, i / 30) || {};
    const ang = { shoulder: v.armR_shoulder || 0, elbow: v.armR_elbow || 0, wrist: 0, short: v.armR_short || 0, lift: v.armR_lift || 0 };
    const w = armPoint(J.wrist[0], J.wrist[1], 'hand', J, ang, [0, 0]).slice(), e = armPoint(J.elbow[0], J.elbow[1], 'limb', J, ang, [0, 0]).slice();
    const fx = J.wrist[0] - J.elbow[0], fy = J.wrist[1] - J.elbow[1], fl = Math.hypot(fx, fy);
    const tip = armPoint(J.wrist[0] + fx / fl * 90, J.wrist[1] + fy / fl * 90, 'hand', J, { ...ang, wrist: v.armR_wrist || 0 }, [0, 0]).slice();
    const hand = Math.atan2(tip[0] - w[0], -(tip[1] - w[1])) * 180 / Math.PI;          // 手首 → 指先の向き(度。0 = 真上・+ = 体の真ん中の方・± 180 = 真下)
    const fore = Math.atan2(w[0] - e[0], -(w[1] - e[1])) * 180 / Math.PI;
    rows.push({ i, t: +(i / 30).toFixed(3), hand: +hand.toFixed(0), foreDeg: +fore.toFixed(0), tipOver: +(tip[0] - cx).toFixed(1), w: w.map((x) => +x.toFixed(1)), e: e.map((x) => +x.toFixed(1)), fore: +(Math.hypot(w[0] - e[0], w[1] - e[1]) / al).toFixed(2), over: +(w[0] - cx).toFixed(1), h3d: v.armR_h3d, sleeve: v.armR_sleeve, palm: v.armR_palm });
  }
  out[name] = rows;
  if (!process.argv.includes('--json')) {
    console.log(`# ${name}(右腕。over = 手首が体の真ん中を越えた px(+ = 越えた)・fore = 前腕の見えている長さ ÷ 下ろした姿・hand = 手首 → 指先の向き(0 真上・+ 体の真ん中の方)・tipOver = 指先(手首から 90px)が真ん中を越えた px)`);
    for (const r of rows) console.log(r.i, r.t, 'hand', r.hand, 'foreDeg', r.foreDeg, 'tipOver', r.tipOver, 'w', r.w.join(','), 'e', r.e.join(','), 'fore', r.fore, 'over', r.over, 'h3d', r.h3d, 'sl', r.sleeve, 'palm', r.palm);
  }
}
if (process.argv.includes('--json')) console.log(JSON.stringify(out));
