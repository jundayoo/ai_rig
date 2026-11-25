// 収録の生の記録(tools/mocap.html の __mocap.last を書き出した物 = { name, samples, bones })から、身振りの型を作り直す。
// runtime/mocap.js の決まり(丸める範囲 LIMITS・肘の点のすべり・shorten の差し引き)を変えた後、撮り直さずに型だけ作り直す時に使う。
//   node tools/mocap_regen.mjs <生の記録.json> [--model ai4] [--aspect 1.7778] [--mirrored] [--old] > <名前>.gesture.json
// - 肘の点がすべったコマ(dropSlips)は捨てて、前後のコマの間をつなぐ
// - samples の角度は、収録した時の armAngles の値。今の LIMITS に丸め直す(肩を丸めた分は肘に足す = armAngles と同じく、前腕の画面での向きを保つ)
// - --old = shorten の差し引きを入れる前(2026-11-26 より前)の収録: short / lift に (1 − shorten) を掛ける
// 何をしたか(捨てたコマ・丸めたコマの数)は stderr に出す
import { readFileSync } from 'node:fs';
import { trackToGesture, dropSlips, limitSample } from '../runtime/mocap.js';

const args = process.argv.slice(2), opt = (k, d) => { const i = args.indexOf(k); return i < 0 ? d : args[i + 1]; };
const file = args.find((a, i) => !a.startsWith('--') && !(i && ['--model', '--aspect'].includes(args[i - 1])));
if (!file) { console.error('使い方: node tools/mocap_regen.mjs <生の記録.json> [--model ai4] [--aspect 1.7778] [--mirrored] [--old]'); process.exit(2); }
const raw = JSON.parse(readFileSync(file)), model = opt('--model', 'ai4'), aspect = +opt('--aspect', 16 / 9);
const rig = JSON.parse(readFileSync(new URL(`../models/${model}/rig.json`, import.meta.url)));
const S = raw.samples.map((p) => ({ ...p }));
let slips = 0, cut = 0;
for (const sd of ['r', 'l']) {
  const P = sd === 'r' ? 'armR_' : 'armL_';
  if (!S.some((p) => P + 'shoulder' in p)) continue;
  if (raw.bones) slips += dropSlips(S, raw.bones, sd, { aspect, mirrored: args.includes('--mirrored') });
  for (const p of S) if (P + 'shoulder' in p) cut += limitSample(p, sd, args.includes('--old') ? rig.arms[sd] : null);
}
const g = trackToGesture(S);
if (!g) { console.error('腕の動きを拾えませんでした'); process.exit(1); }
console.error(`${raw.samples.length} コマ・肘の点のすべりで捨てた ${slips} コマ・範囲に丸めた ${cut} コマ → キー ${g.keys.length} 個・${g.keys.at(-1)[0]} 秒`);
console.log(JSON.stringify({ [raw.name || 'rec']: g }));
