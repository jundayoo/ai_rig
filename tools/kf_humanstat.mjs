#!/usr/bin/env node
// 通常モード(runtime/human.js)を何分か流して、顔の動きを数字で出す道具(F71)。絵は使わない(node だけ)。
//   node tools/kf_humanstat.mjs [--model ai6] [--min 30] [--seeds 4] [--human <human.js の場所>] [--json] [--acts]
//   --human = 別の版の human.js で測る(前の版と比べる時。例: git show <版>:runtime/human.js > /…/human_old.mjs)
//   --acts  = 出た仕草・顔の動きの回数も出す
// 出る値は human.js の出力(首 headX/Y/Z・目 eyeX/Y)。画面ではこの上に、残した波(auto.sway × still。あいで首 横 ±0.03)が足される
// 言葉の決め方(測り方):
//   顔も目もこちら   = |首 横| < 0.3・|首 上下| < 0.3・|目 横| < 0.3・|目 縦| < 0.3
//   目線がこちら     = |目 + W × 首| < 0.4(横・縦とも。W = 首 1 が目いくつ分か = 1)。首だけ横で目がこちらへ戻っている時(流し目)も入る
//   目だけよそ       = 首はほぼ正面(|首 横| < 0.15・|首 上下| < 0.15)で、目が 0.35 以上よそを向いている秒
//   目だけ大きくよそ = 同じく首はほぼ正面で、目が 0.7 以上よそを向いている秒
//   首と目が別       = 首が横(|首 横| ≥ 0.35)で、目が首と逆の側(目 × 首の向き ≤ −0.2)にある秒
//   目だけ跳ぶ       = 目が 0.1 秒で 0.3 以上動き、その前後で首が止まっている(0.1/秒 未満)回数
//   横向きで目が跳ぶ = そのうち、首が横(|首 横| ≥ 0.4)の時の回数
//   首と目が逆へ動く = 首と目が、同時に逆向きへ動いている秒(どちらも 0.2/秒 以上)
//   かしげ(度)       = |首 かしげ headZ| × 7(human.js は 7 度で 1。puppet.js がキャラの振り切りの度数に直すので、画面の角度はキャラに依らずこの度数)
//   かしげ N 度以上 % = その度数以上かしげている時間の割合 / かしげの分布 = 0〜2・2〜4・4〜6・6〜8・8 度以上 の時間の割合
//   横向きでかしげ   = 首が横(|首 横| ≥ 0.4)で、かしげ 5 度以上の秒
import { readFileSync } from 'node:fs';
import { pathToFileURL, fileURLToPath } from 'node:url';
import { resolve, dirname } from 'node:path';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const arg = (k, d) => { const i = process.argv.indexOf('--' + k); return i < 0 ? d : process.argv[i + 1]; };
const has = (k) => process.argv.includes('--' + k);
const model = arg("model", "ai6"), MIN = +arg("min", 30), SEEDS = +arg("seeds", 4), W = 1;
const { Human } = await import(pathToFileURL(resolve(arg('human', ROOT + '/runtime/human.js'))).href);
const cfg = JSON.parse(readFileSync(`${ROOT}/models/${model}/rig.json`, 'utf8')).auto.human;

function rng(seed) {
  let a = seed >>> 0;
  return () => { a = (a + 0x6d2b79f5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
const DT = 1 / 60, N = Math.round(MIN * 60 / DT);
const S = { tz3: 0, tz6: 0, tz9: 0, turnTilt: 0, zbin: [0, 0, 0, 0, 0], n: 0, onCam: 0, gazeCam: 0, eyeOnly: 0, eyeFar: 0, split: 0, opp: 0, jump: 0, jumpSide: 0, hx3: 0, hx6: 0, hx85: 0 };
const A = { headX: [], headY: [], headZ: [], eyeX: [], eyeY: [] }, acts = {};
for (let s = 0; s < SEEDS; s++) {
  const h = new Human(cfg, rng(101 + s * 17)), R = [];
  let was = null;
  for (let i = 0; i < N; i++) {
    const o = h.step(DT, i * DT, {});
    R.push([o.headX, o.headY, o.headZ, o.eyeX, o.eyeY]);
    if (h.actName !== was) { was = h.actName; if (was) acts[was] = (acts[was] || 0) + 1; }
  }
  let lastJump = -99;
  for (let i = 0; i < N; i++) {
    const [hx, hy, hz, ex, ey] = R[i];
    S.n++;
    A.headX.push(Math.abs(hx)); A.headY.push(Math.abs(hy)); A.headZ.push(Math.abs(hz)); A.eyeX.push(Math.abs(ex)); A.eyeY.push(Math.abs(ey));
    if (Math.abs(hx) < 0.3 && Math.abs(hy) < 0.3 && Math.abs(ex) < 0.3 && Math.abs(ey) < 0.3) S.onCam++;
    if (Math.abs(ex + W * hx) < 0.4 && Math.abs(ey + W * hy) < 0.4) S.gazeCam++;
    if (Math.abs(hx) < 0.15 && Math.abs(hy) < 0.15 && Math.hypot(ex, ey) >= 0.35) { S.eyeOnly++; if (Math.hypot(ex, ey) >= 0.7) S.eyeFar++; }
    if (Math.abs(hx) >= 0.35 && ex * Math.sign(hx) <= -0.2) S.split++;
    const zd = Math.abs(hz) * 7;
    if (zd >= 3) S.tz3++; if (zd >= 6) S.tz6++; if (zd >= 9) S.tz9++; S.zbin[Math.min(4, Math.floor(zd / 2))]++;
    if (Math.abs(hx) >= 0.4 && zd >= 5) S.turnTilt++;
    if (Math.abs(hx) > 0.3) S.hx3++; if (Math.abs(hx) > 0.6) S.hx6++; if (Math.abs(hx) > 0.85) S.hx85++;
    if (i >= 15 && i + 9 < N) {
      const vh = (R[i][0] - R[i - 6][0]) / (6 * DT), ve = (R[i][3] - R[i - 6][3]) / (6 * DT);
      if (Math.abs(vh) >= 0.2 && Math.abs(ve) >= 0.2 && vh * ve < 0) S.opp++;
      const d = Math.hypot(R[i][3] - R[i - 6][3], R[i][4] - R[i - 6][4]);
      const hs = Math.max(Math.hypot(R[i - 6][0] - R[i - 15][0], R[i - 6][1] - R[i - 15][1]), Math.hypot(R[i + 9][0] - R[i][0], R[i + 9][1] - R[i][1])) / (9 * DT);
      if (d >= 0.3 && hs < 0.1 && i - lastJump > 9) { lastJump = i; S.jump++; if (Math.abs(hx) >= 0.4) S.jumpSide++; }
    }
  }
}
const pct = (a, p) => { const b = a.slice().sort((x, y) => x - y); return b[Math.min(b.length - 1, Math.floor(b.length * p))]; };
const per10 = (n) => +(n * DT / (S.n * DT / 600)).toFixed(1), cnt10 = (n) => +(n / (S.n * DT / 600)).toFixed(1), share = (n) => +(100 * n / S.n).toFixed(1);
const out = { model, minutes: MIN * SEEDS };
for (const k in A) out[k] = { max: +Math.max(...A[k].slice(0, 1).concat(pct(A[k], 1))).toFixed(3), p99: +pct(A[k], 0.99).toFixed(3), p95: +pct(A[k], 0.95).toFixed(3), p50: +pct(A[k], 0.5).toFixed(3) };
for (const k in A) { let m = 0; for (const v of A[k]) if (v > m) m = v; out[k].max = +m.toFixed(3); }
Object.assign(out, {
  '顔も目もこちら %': share(S.onCam), '目線がこちら %': share(S.gazeCam),
  '首 横 > 0.3 %': share(S.hx3), '首 横 > 0.6 %': share(S.hx6), '首 横 > 0.85 %': share(S.hx85),
  '目だけよそ 秒/10分': per10(S.eyeOnly), '目だけ大きくよそ 秒/10分': per10(S.eyeFar), '首と目が別 秒/10分': per10(S.split), '首と目が逆へ動く 秒/10分': per10(S.opp),
  '目だけ跳ぶ 回/10分': cnt10(S.jump), '横向きで目が跳ぶ 回/10分': cnt10(S.jumpSide),
  'かしげ 最大 度': +(out.headZ.max * 7).toFixed(1), 'かしげ 99% 度': +(out.headZ.p99 * 7).toFixed(1),
  'かしげ 3 度以上 %': share(S.tz3), 'かしげ 6 度以上 %': share(S.tz6), 'かしげ 9 度以上 %': share(S.tz9), '横向きでかしげ 秒/10分': per10(S.turnTilt),
  'かしげの分布 0-2/2-4/4-6/6-8/8- 度 %': S.zbin.map(share).join(' / '),
});
if (has('acts')) { out.acts = {}; for (const k of Object.keys(acts).sort()) out.acts[k] = cnt10(acts[k]); }
if (has('json')) console.log(JSON.stringify(out));
else {
  console.log(`${model}  ${out.minutes} 分(${SEEDS} 通りの乱数 × ${MIN} 分)  モデルの振り切り: 首 ±1・目 ±1(仕草は ±1.5)`);
  console.log('             最大    99%    95%    50%(絶対値)');
  for (const k in A) console.log(`  ${k.padEnd(6)}  ${Object.values(out[k]).map((v) => v.toFixed(3).padStart(6)).join(' ')}`);
  for (const k in out) if (/[%分度]$/.test(k)) console.log(`  ${k}: ${out[k]}`);
  if (out.acts) console.log('  出た回数(10 分あたり): ' + Object.entries(out.acts).map(([k, v]) => `${k} ${v}`).join(' / '));
}
