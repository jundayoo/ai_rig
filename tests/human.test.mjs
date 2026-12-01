// 人間らしい通常モード(runtime/human.js。F57)の決まりを、数字で確かめる
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Human, actToTracks, trackAt } from '../runtime/human.js';

function rng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const DT = 1 / 60;
// sec 秒まわして、毎コマの記録を返す
function run(sec, seed = 5, cfg = {}, busy = () => false) {
  const h = new Human(cfg, rng(seed)), rows = [];
  for (let i = 0, t = 0; t < sec; i++, t = i * DT) {
    const o = h.step(DT, t, { busy: busy(t) });
    rows.push({ t, ...o, mode: h.mode, act: h.actName });
  }
  return rows;
}
const R = run(600);
// 顔の動き(F71。acts.looks)の名前。仕草(acts.list)とは別のくじ
const LOOKS = ['eyesSide', 'eyesUp', 'eyesDown', 'peek', 'turnSide', 'turnScan', 'sideEye', 'headAway', 'lookUp', 'readDown', 'doubleTake', 'lookAround'];
// 首のかしげを使う顔の動き(F71 の続き)。同じくじ(acts.looks)
const TILTS = ['tiltSmall', 'tiltDeep', 'tiltEyes', 'tiltTurn', 'tiltGaze', 'tiltSwap'];
const ALL_LOOKS = [...LOOKS, ...TILTS];

test('出る値は範囲の中(首 ±0.9。顔の動きの間だけ横は ±1・かしげの顔の動きの間だけかしげは ±1.5・体 ±0.8・目 ±1)', () => {
  for (const r of R) {
    for (const k of ['headX', 'headY', 'headZ']) assert.ok(Math.abs(r[k]) <= (k === 'headX' && ALL_LOOKS.includes(r.act) ? 1 : k === 'headZ' && TILTS.includes(r.act) ? 1.5 : 0.9), `${k} ${r[k]} @${r.t}`);
    for (const k of ['bodyX', 'bodyY', 'bodyZ']) assert.ok(Math.abs(r[k]) <= 0.8, `${k} ${r[k]} @${r.t}`);
    for (const k of ['eyeX', 'eyeY']) assert.ok(Math.abs(r[k]) <= 1, `${k} ${r[k]} @${r.t}`);
    assert.ok(r.still > 0 && r.still <= 1);
  }
});

test('同じ種なら同じ動き', () => {
  const a = run(40, 9), b = run(40, 9);
  for (let i = 0; i < a.length; i++) assert.equal(a[i].headZ, b[i].headZ);
});

test('止まる → ふっと動く: 首がほぼ止まっているコマが 6 割以上・動くコマも 5% 以上', () => {
  let still = 0, move = 0;
  for (let i = 1; i < R.length; i++) {
    const v = (Math.abs(R[i].headX - R[i - 1].headX) + Math.abs(R[i].headY - R[i - 1].headY) + Math.abs(R[i].headZ - R[i - 1].headZ)) / DT;
    if (v < 0.02) still++; else if (v > 0.1) move++;
  }
  assert.ok(still / R.length >= 0.6, `止まっている割合 ${(still / R.length).toFixed(2)}`);
  assert.ok(move / R.length >= 0.05, `動いている割合 ${(move / R.length).toFixed(2)}`);
});

// 視線を動かした時刻(こちら ↔ よそ見 の切り替え)
const shifts = [];
for (let i = 1; i < R.length; i++) if (R[i].mode !== R[i - 1].mode) shifts.push(i);

test('こちらを見ている時間が 7〜9 割。よそ見は 1 回 0.6〜2.8 秒', () => {
  const cam = R.filter((r) => r.mode === 'cam').length / R.length;
  assert.ok(cam >= 0.7 && cam <= 0.96, `こちらを見ている割合 ${cam.toFixed(2)}`);          // 顔の動き(F71)の間も mode は cam のままなので、上は 0.96 まで(顔と目の向きで数えた割合は、下の「顔の動き: ふだんのくじ引き…」で見る)
  const durs = [];
  for (let k = 0; k + 1 < shifts.length; k++) if (R[shifts[k]].mode === 'away') durs.push(R[shifts[k + 1]].t - R[shifts[k]].t);
  assert.ok(durs.length >= 20, `よそ見の回数 ${durs.length}`);
  for (const d of durs) assert.ok(d >= 0.6 && d <= 2.8, `よそ見の長さ ${d.toFixed(2)}`);
});

test('目が先・首が後: よそ見の時、目が半分動いてから首が半分動くまで 0.08 秒以上', () => {
  // 姿勢の移り変わりと仕草を止めて、視線だけを見る
  const R = run(600, 5, { pose: { hold: [9999, 9999] }, acts: { every: [9999, 9999] } }), shifts = [];
  for (let i = 1; i < R.length; i++) if (R[i].mode !== R[i - 1].mode) shifts.push(i);
  let n = 0;
  for (let k = 0; k + 1 < shifts.length; k++) {
    const i0 = shifts[k], i1 = shifts[k + 1];
    if (R[i0].mode !== 'away') continue;
    const hx0 = R[i0 - 1].headX, ex0 = R[i0 - 1].eyeX;
    // 行き着いた先(よそ見の終わりの直前)
    const hx1 = R[i1 - 1].headX, exPeak = R.slice(i0, i0 + 12).reduce((m, r) => (Math.abs(r.eyeX - ex0) > Math.abs(m - ex0) ? r.eyeX : m), ex0);
    if (Math.abs(hx1 - hx0) < 0.05) continue;          // 首がついて行かない小さなよそ見は見ない
    const tE = R.slice(i0, i1).find((r) => Math.abs(r.eyeX - ex0) >= 0.5 * Math.abs(exPeak - ex0)).t;
    const tH = R.slice(i0, i1).find((r) => Math.abs(r.headX - hx0) >= 0.5 * Math.abs(hx1 - hx0)).t;
    assert.ok(tH - tE >= 0.08, `目 ${tE.toFixed(2)} 首 ${tH.toFixed(2)}`);
    assert.ok(Math.sign(hx1 - hx0) === Math.sign(exPeak - ex0), '首は目と同じ向きへ');
    n++;
  }
  assert.ok(n >= 10, `首がついて行くよそ見 ${n} 回`);
});

test('小さなよそ見では首は動かない(目だけ)', () => {
  const h = new Human({ gaze: { dirs: [[1, [0.2, 0.25], [0, 0]]], headFrom: 0.3, lookChance: 0 }, pose: { hold: [999, 999] }, acts: { every: [999, 999] } }, rng(3));
  let mx = 0, eye = 0;
  for (let i = 0; i < 60 * 60; i++) { const o = h.step(DT, i * DT, {}); mx = Math.max(mx, Math.abs(o.headX)); eye = Math.max(eye, Math.abs(o.eyeX)); }
  assert.ok(mx < 0.01, `首 ${mx}`);
  assert.ok(eye > 0.15, `目 ${eye}`);
});

test('視線を動かす時にまばたきが出る(3〜9.5 割)。それ以外で勝手には出さない(仕草の時を除く)', () => {
  let hit = 0;
  const near = new Set();
  for (const i of shifts) { let b = false; for (let j = i - 1; j <= i + 3; j++) { if (R[j]?.blink) b = true; near.add(j); } if (b) hit++; }
  const ratio = hit / shifts.length;
  assert.ok(ratio >= 0.3 && ratio <= 0.95, `視線の切り替え ${shifts.length} 回のうち ${hit} 回`);
  for (let i = 0; i < R.length; i++) if (R[i].blink && !near.has(i)) assert.ok(R[i].act, `仕草でも視線でもない時にまばたき @${R[i].t}`);
});

test('目もちょっと動く(固視微動): こちらを見ている間、1 秒に 0.7〜3 回、小さく(0.03〜0.25)跳ぶ', () => {
  let jumps = 0, sec = 0;
  for (let k = 0; k + 1 < shifts.length; k++) {
    const i0 = shifts[k] + 60, i1 = shifts[k + 1] - 6;          // 戻ってきて落ち着いた後だけ
    if (R[shifts[k]].mode !== 'cam' || i1 - i0 < 60) continue;
    for (let i = i0 + 6; i < i1; i += 6) {
      const d = Math.hypot(R[i].eyeX - R[i - 6].eyeX, R[i].eyeY - R[i - 6].eyeY);
      if (R[i].act === 'think' || R[i - 6].act === 'think') continue;          // 考える顔の視線は別
      if (ALL_LOOKS.includes(R[i].act) || ALL_LOOKS.includes(R[i - 6].act)) continue;          // 顔の動き(F71)の視線も別
      if (d > 0.03) { jumps++; assert.ok(d <= 0.25, `跳びが大きい ${d.toFixed(3)} @${R[i].t}`); }
    }
    sec += (i1 - i0) * DT;
  }
  const rate = jumps / sec;
  assert.ok(rate >= 0.7 && rate <= 3, `1 秒に ${rate.toFixed(2)} 回(${sec.toFixed(0)} 秒)`);
});

test('小さな仕草: 8〜18 秒おきに出て、全部の種類が出る。終わったら首は元の姿勢へ戻る', () => {
  const starts = [];
  for (let i = 1; i < R.length; i++) if (R[i].act && R[i].act !== R[i - 1].act && !ALL_LOOKS.includes(R[i].act)) starts.push(i);          // 顔の動き(F71)は別のくじなので数えない
  assert.ok(starts.length >= 600 / 18 * 0.6 && starts.length <= 600 / 8, `仕草 ${starts.length} 回`);
  const kinds = new Set(starts.map((i) => R[i].act));
  for (const k of ['tilt', 'nod', 'sigh', 'think', 'yawn']) assert.ok(kinds.has(k), `${k} が出ない(出た物: ${[...kinds]})`);
  assert.ok(!kinds.has('smile'), '急な微笑みは既定では出さない(じゅん「急なほほえみは謎やなw」)');
  for (const r of R) assert.ok(!r.expr || r.act === 'yawn', `表情が勝手に出た @${r.t}`);
  // かしげ: 首のかしげ(headZ)が 0.3 以上変わる
  for (const i of starts.filter((j) => R[j].act === 'tilt')) {
    const z0 = R[i - 1].headZ; let mx = 0;
    for (let j = i; j < i + 240 && j < R.length; j++) mx = Math.max(mx, Math.abs(R[j].headZ - z0));
    assert.ok(mx >= 0.3, `かしげの量 ${mx.toFixed(2)}`);
  }
  // うなずき: 首が 0.12 以上下がって、1.5 秒後には戻る
  for (const i of starts.filter((j) => R[j].act === 'nod')) {
    const y0 = R[i - 1].headY; let mn = 0;
    for (let j = i; j < i + 60; j++) mn = Math.min(mn, R[j].headY - y0);
    assert.ok(mn <= -0.12, `うなずきの量 ${mn.toFixed(2)}`);
  }
});

test('仕草の間は、よそ見をしない', () => {
  for (const r of R) if (r.act) assert.equal(r.mode, 'cam', `仕草 ${r.act} の途中でよそ見 @${r.t}`);
});

test('マウス追従の間(busy)は、よそ見も仕草も出さず、終わるとまた始まる', () => {
  const rows = run(120, 7, {}, (t) => t >= 30 && t < 90);
  for (const r of rows) if (r.t >= 31 && r.t < 90) { assert.equal(r.mode, 'cam'); assert.ok(!r.act, `仕草 @${r.t}`); assert.ok(!r.expr); assert.ok(!r.blink); }
  assert.ok(rows.some((r) => r.t > 92 && r.mode === 'away'), '追従の後によそ見が戻る');
});

test('微笑みは、設定で出やすさを入れた時だけ出る(1〜3 秒)', () => {
  const rows = run(600, 5, { acts: { list: { smile: 2, yawn: 0 } } });
  let on = null; const durs = [];
  for (const r of rows) { if (r.expr && on == null) on = r.t; else if (!r.expr && on != null) { durs.push(r.t - on); on = null; } }
  assert.ok(durs.length >= 3);
  for (const d of durs) assert.ok(d >= 1 && d <= 3, `微笑みの長さ ${d.toFixed(2)}`);
});

test('あくび: 口が 8 割以上開き、目が閉じ、終わると口は閉じて目は開く', () => {
  const starts = [];
  for (let i = 1; i < R.length; i++) if (R[i].act === 'yawn' && R[i - 1].act !== 'yawn') starts.push(i);
  assert.ok(starts.length >= 1);
  for (const i of starts) {
    let mo = 0, lid = 1, j = i;
    for (; j < R.length && R[j].act === 'yawn'; j++) { mo = Math.max(mo, R[j].mouth); lid = Math.min(lid, R[j].lid); }
    assert.ok(mo >= 0.8, `口 ${mo.toFixed(2)}`); assert.ok(lid <= 0.1, `目 ${lid.toFixed(2)}`);
    const e = R[Math.min(R.length - 1, j + 60)];
    assert.ok(e.mouth < 0.05 && e.lid > 0.95, `終わった後 口 ${e.mouth.toFixed(2)} 目 ${e.lid.toFixed(2)}`);
  }
  for (const r of R) if (r.act !== 'yawn') assert.ok(r.mouth < 0.3, `あくび以外で口が開いた @${r.t}`);
});

test('考える顔: 2 秒以上、斜め上を見る(目が上 + 首もついて行く)。終わるとこちらへ戻る', () => {
  const starts = [];
  for (let i = 1; i < R.length; i++) if (R[i].act === 'think' && R[i - 1].act !== 'think') starts.push(i);
  assert.ok(starts.length >= 2);
  for (const i of starts) {
    let up = 0, hy = 0, j = i;
    for (; j < R.length && R[j].act === 'think'; j++) { if (R[j].eyeY > 0.12) up++; hy = Math.max(hy, R[j].headY - R[i - 1].headY); }
    assert.ok(up * DT >= 2, `上を見ている秒 ${(up * DT).toFixed(2)}`); assert.ok(hy > 0.04, `首 ${hy.toFixed(3)}`);
    const e = R[Math.min(R.length - 1, j)];
    assert.ok(Math.abs(e.eyeY) < 0.12 && Math.abs(e.eyeX) < 0.15, `戻った後の目 ${e.eyeX.toFixed(2)}, ${e.eyeY.toFixed(2)}`);
  }
});

test('体もしっかり動く: あくびは反って(0.4 以上)から前へ抜ける(−0.2 以下)・胸がふくらむ。考える顔とかしげは体が傾く(0.2 以上)', () => {
  const seg = (name) => { const o = []; for (let i = 1; i < R.length; i++) if (R[i].act === name && R[i - 1].act !== name) { let j = i; while (j < R.length && R[j].act === name) j++; o.push([i, j]); } return o; };
  for (const [i, j] of seg('yawn')) {
    let up = 0, dn = 0, br = 0;
    for (let k = i; k < j; k++) { up = Math.max(up, R[k].bodyY); dn = Math.min(dn, R[k].bodyY); br = Math.max(br, R[k].breath); }
    assert.ok(up >= 0.4, `反り ${up.toFixed(2)}`); assert.ok(dn <= -0.2, `前へ ${dn.toFixed(2)}`); assert.ok(br >= 0.8, `胸 ${br.toFixed(2)}`);
  }
  for (const name of ['think', 'tilt']) for (const [i, j] of seg(name)) {
    let mx = 0; for (let k = i; k < j; k++) mx = Math.max(mx, Math.abs(R[k].bodyZ - R[i - 1].bodyZ));
    assert.ok(mx >= 0.2, `${name} の体の傾き ${mx.toFixed(2)}`);
  }
});

test('予備動作: かしげは、本番の前に逆向きへ小さく動く。あくびは、口が開く前に少しうつむいて目が重くなる', () => {
  const R = run(600, 5, { pose: { hold: [9999, 9999] } });          // 姿勢の移り変わりを止めて、仕草だけを見る
  const starts = (name) => { const o = []; for (let i = 1; i < R.length; i++) if (R[i].act === name && R[i - 1].act !== name) o.push(i); return o; };
  for (const i of starts('tilt')) {
    const z0 = R[i - 1].headZ; let peak = 0;
    for (let j = i; j < i + 120; j++) if (Math.abs(R[j].headZ - z0) > Math.abs(peak)) peak = R[j].headZ - z0;
    let ant = 0; for (let j = i; j < i + 24; j++) ant = Math.max(ant, -(R[j].headZ - z0) * Math.sign(peak));
    assert.ok(ant >= 0.02, `ため ${ant.toFixed(3)}(本番 ${peak.toFixed(2)})`);
  }
  for (const i of starts('yawn')) {
    const y0 = R[i - 1].headY; let dip = 0, lid = 1;
    for (let j = i; j < i + 42; j++) { dip = Math.min(dip, R[j].headY - y0); lid = Math.min(lid, R[j].lid); assert.ok(R[j].mouth < 0.35, `ための間に口が開いた ${R[j].mouth.toFixed(2)}`); }
    assert.ok(dip <= -0.05, `うつむき ${dip.toFixed(3)}`); assert.ok(lid <= 0.7, `まぶた ${lid.toFixed(2)}`);
    let up = 0; for (let j = i; j < i + 240; j++) up = Math.max(up, R[j].headY - y0);
    assert.ok(up >= 0.4, `上を向く量 ${up.toFixed(2)}`);
  }
});

test('あくび: 口を開けながら上を向き、口を閉じながら下を向く(口と首が半分になる時刻の差 0.3〜0.4 秒以内・開くのに 1 秒以上)', () => {
  const R = run(600, 5, { pose: { hold: [9999, 9999] } });
  let n = 0;
  for (let i = 1; i < R.length; i++) {
    if (!(R[i].act === 'yawn' && R[i - 1].act !== 'yawn')) continue;
    let j = i; while (j < R.length && R[j].act === 'yawn') j++;
    if (j >= R.length) continue;          // 流した時間の終わりで切れたあくびは見ない
    const seg = R.slice(i, j), y0 = R[i - 1].headY, mo = Math.max(...seg.map((r) => r.mouth)), hy = Math.max(...seg.map((r) => r.headY - y0));
    const pk = seg.findIndex((r) => r.mouth >= mo * 0.98);
    const tm = seg.find((r) => r.mouth >= 0.5 * mo).t, th = seg.find((r) => r.headY - y0 >= 0.5 * hy).t;
    assert.ok(Math.abs(tm - th) <= 0.3, `開く時 口 ${tm.toFixed(2)} 首 ${th.toFixed(2)}`);
    const t10 = seg.find((r) => r.mouth >= 0.15 * mo).t, t90 = seg.find((r) => r.mouth >= 0.9 * mo).t;
    assert.ok(t90 - t10 >= 1, `開く時間 ${(t90 - t10).toFixed(2)}`);
    const after = seg.slice(pk), tm2 = after.find((r) => r.mouth <= 0.5 * mo).t, th2 = after.find((r) => r.headY - y0 <= 0.5 * hy).t;
    assert.ok(Math.abs(tm2 - th2) <= 0.4, `閉じる時 口 ${tm2.toFixed(2)} 首 ${th2.toFixed(2)}`);
    n++;
  }
  assert.ok(n >= 1);
});

test('合図(play)で、仕草をすぐ 1 回出せる(よそ見の途中でも)', () => {
  const h = new Human({}, rng(4));
  let t = 0; for (; t < 20; t += DT) h.step(DT, t, {});
  h.play('yawn'); h.step(DT, t, {});
  assert.equal(h.actName, 'yawn'); assert.equal(h.mode, 'cam');
});

test('合図で出した仕草は、マウス追従の間(busy)でも最後までやる', () => {
  const h = new Human({}, rng(4));
  let t = 0; for (; t < 5; t += DT) h.step(DT, t, { busy: true });
  h.play('yawn'); let mo = 0, n = 0;
  for (const t1 = t + 8; t < t1; t += DT) { const o = h.step(DT, t, { busy: true }); mo = Math.max(mo, o.mouth); if (h.actName === 'yawn') n++; }
  assert.ok(mo >= 0.8, `口 ${mo.toFixed(2)}`); assert.ok(n * DT >= 4, `あくびの長さ ${(n * DT).toFixed(1)}`);
  assert.equal(h.actName, null);
});

// ---- データの仕草(rig.json の auto.human.acts.custom。tools/kf_act.py)----
const QUIET = { pose: { hold: [1e9, 1e9] }, gaze: { camHold: [1e9, 1e9], fix: { amp: [0, 0], drift: 0 } }, acts: { every: [1e9, 1e9] } };          // 仕草だけを見る(姿勢・よそ見・固視微動を止める)
const WAVE = { label: 'テスト', dur: 3, weight: 1, vowel: 'o',
  tracks: { headY: [[0.5, 0.6], [1.5, -0.3], [2.5, 0]], bodyZ: [[1, 0.5], [2.6, 0]], mouth: [[0.4, 0], [1, 0.7], [2, 0]], lid: [[0.8, 0.2], [2.2, 1]], gazeX: [[0.5, 0.6], [2.4, 0]] },
  exprs: [[1, 2, 'smile']], blinks: [0.2] };
// 仕草 name を t = 0 で出して、終わってから after 秒後までの記録を返す
function playOnce(cfg, name, seed = 4, after = 3) {
  const h = new Human(cfg, rng(seed)), rows = [];
  h.play(name);
  let end = null;
  for (let i = 0; i < 60 * 40; i++) {
    const t = i * DT, o = h.step(DT, t, {});
    rows.push({ t, ...o, act: h.actName });
    if (end == null && i > 0 && !h.actName) end = t;
    if (end != null && t > end + after) break;
  }
  return rows;
}

test('データの仕草: 入れると play で出て、線の値に 5% 以内でついて行き、表情・まばたき・口の形も出る。終わると 0 に戻る', () => {
  const rows = playOnce({ ...QUIET, acts: { ...QUIET.acts, custom: { wave: WAVE } } }, 'wave');
  assert.equal(rows[0].act, 'wave');
  const on = rows.filter((r) => r.act === 'wave');
  assert.ok(Math.abs(on.length * DT - WAVE.dur) < 0.05, `長さ ${(on.length * DT).toFixed(2)}`);
  for (const r of on) for (const [k, o] of [['headY', 'headY'], ['bodyZ', 'bodyZ'], ['mouth', 'mouth'], ['lid', 'lid']]) {
    const want = trackAt(WAVE.tracks[k], r.t, k === 'lid' ? 1 : 0);
    assert.ok(Math.abs(r[o] - want) <= 0.03, `${k} @${r.t.toFixed(2)} 出た ${r[o].toFixed(3)} 線 ${want.toFixed(3)}`);
  }
  // 線はキーを通り、行き過ぎない
  assert.ok(Math.abs(trackAt(WAVE.tracks.headY, 0.5) - 0.6) < 1e-9 && Math.abs(trackAt(WAVE.tracks.headY, 1.5) + 0.3) < 1e-9);
  for (let t = 0; t <= 3; t += 0.01) { const v = trackAt(WAVE.tracks.headY, t); assert.ok(v <= 0.6 + 1e-9 && v >= -0.3 - 1e-9, `行き過ぎ ${v} @${t}`); }
  assert.ok(Math.max(...on.map((r) => r.headY)) > 0.57 && Math.min(...on.map((r) => r.headY)) < -0.28);
  assert.ok(on.some((r) => r.eyeX > 0.5), '目線');
  assert.ok(on.every((r) => (r.expr === 'smile') === (r.t >= 1 && r.t < 2)), '表情は 1〜2 秒だけ');
  assert.equal(on.filter((r) => r.blink).length, 1); assert.ok(Math.abs(on.find((r) => r.blink).t - 0.2) < 0.02, 'まばたきは 0.2 秒');
  assert.equal(on[60].vowel, 'o');
  const e = rows[rows.length - 1];
  for (const k of ['headX', 'headY', 'headZ', 'bodyX', 'bodyY', 'bodyZ', 'mouth', 'breath', 'eyeX', 'eyeY']) assert.ok(Math.abs(e[k]) < 0.01, `終わった後の ${k} ${e[k]}`);
  assert.ok(e.lid > 0.99 && !e.expr);
});

test('データの仕草: ふだんのくじ引きでも出る(出やすさ weight)。入れなければ今までどおり', () => {
  const rows = run(600, 5, { acts: { custom: { wave: WAVE } } });
  const kinds = new Set(rows.map((r) => r.act).filter(Boolean));
  assert.ok(kinds.has('wave'), `出た物: ${[...kinds]}`); assert.ok(kinds.has('tilt'));
  const none = run(600, 5, { acts: { custom: { wave: { ...WAVE, weight: 0 } } } });
  assert.ok(!none.some((r) => r.act === 'wave'), '出やすさ 0 なら出ない');
  const a = run(60, 5), b = run(60, 5, { acts: {} });
  for (let i = 0; i < a.length; i++) assert.equal(a[i].headZ, b[i].headZ);
});

test('写した仕草: コードのあくびを tracks に書き出すと、コードのあくびと 口・首・体 が 0.05 以内で合う(ほかの仕草も)', () => {
  for (const name of ['yawn', 'think', 'tilt', 'nod', 'sigh']) {
    const def = actToTracks(name, {}, rng(11));
    const code = playOnce(QUIET, name, 11), data = playOnce({ ...QUIET, acts: { ...QUIET.acts, custom: { [name]: def } } }, name, 11);
    const n = code.filter((r) => r.act).length;
    assert.ok(Math.abs(n - data.filter((r) => r.act).length) <= 1, `${name} の長さ`);
    let worst = 0, at = '';
    for (let i = 0; i < Math.min(code.length, data.length); i++) for (const k of ['mouth', 'headX', 'headY', 'headZ', 'bodyX', 'bodyY', 'bodyZ', 'breath', 'lid']) {
      const d = Math.abs(code[i][k] - data[i][k]); if (d > worst) { worst = d; at = `${k} @${code[i].t.toFixed(2)}`; }
    }
    assert.ok(worst <= 0.05, `${name}: 一番のずれ ${worst.toFixed(3)}(${at})`);
    if (name === 'yawn') {
      assert.ok(Math.max(...data.map((r) => r.mouth)) >= 0.8 && Math.min(...data.map((r) => r.lid)) <= 0.1, 'あくびの口と目');
      assert.ok(data.some((r) => r.expr === 'yawn') && def.vowel === 'yawn');
      assert.ok(Object.values(def.tracks).every((k) => k.length <= 48));
    }
  }
});

// F66: あくびで口を隠す手。acts.yawn.hand が 1 のキャラだけ手が上がり、終わったら下りる
test('あくびの手: hand = 1 の時だけ上がって、最後は下りる', async () => {
  const { Human } = await import('../runtime/human.js');
  const run = (hand) => {
    let s = 5; const rand = () => (s = (s * 16807) % 2147483647) / 2147483647;
    const h = new Human({ acts: { yawn: { hand } } }, rand);
    h.play('yawn');
    let max = 0, last = 0;
    for (let i = 0; i < 60 * 12; i++) { const o = h.step(1 / 60, i / 60, {}); max = Math.max(max, o.hand); last = o.hand; }
    return [max, last];
  };
  const [m1, l1] = run(1), [m0] = run(0);
  assert.ok(m1 > 0.95, '上がりきらない: ' + m1);
  assert.ok(l1 < 0.02, '下りきらない: ' + l1);
  assert.equal(m0, 0);
});

// F66: 手の仕草(考える顔・照れ隠し・びっくり・目をこする)は、hand = 1 のキャラだけ手が上がり、姿の名前が仕草ごとに決まる
test('手の仕草: 仕草ごとの姿の名前と、hand = 0 では上がらないこと', async () => {
  const { Human } = await import('../runtime/human.js');
  const run = (name, hand) => {
    let s = 9; const rand = () => (s = (s * 16807) % 2147483647) / 2147483647;
    const h = new Human({ acts: { [name]: { hand }, yawn: { rub: 0 } } }, rand);
    h.play(name);
    let max = 0, pose = null, last = 0;
    for (let i = 0; i < 60 * 12; i++) { const o = h.step(1 / 60, i / 60, {}); if (o.hand > max) { max = o.hand; pose = o.handPose; } last = o.hand; }
    return [max, pose, last];
  };
  for (const [name, pose] of [['think', 'think'], ['shy', 'shy'], ['gasp', 'gasp'], ['rubEye', 'rub']]) {
    const [m1, p1, l1] = run(name, 1), [m0] = run(name, 0);
    assert.ok(m1 > 0.9, name + ' 上がりきらない: ' + m1);
    assert.equal(p1, pose);
    assert.ok(l1 < 0.03, name + ' 下りきらない: ' + l1);
    assert.equal(m0, 0, name);
  }
});

// ---- 仕草を続ける(holdAct / releaseAct。考える顔)----
function holdRun(plan, sec = 14, seed = 7) {
  const h = new Human({}, rng(seed)), rows = [];
  for (let i = 0, t = 0; t < sec; i++, t = i * DT) {
    plan(h, t);
    const o = h.step(DT, t, { busy: false });
    rows.push({ t, headX: o.headX, headY: o.headY, headZ: o.headZ, eyeX: o.eyeX, eyeY: o.eyeY, bodyY: o.bodyY, mouth: o.mouth, act: h.actName, hold: h.actHold });
  }
  return rows;
}
const ev = (list) => (h, t) => { for (const [at, f] of list) if (Math.abs(t - at) < DT / 2) f(h); };
const maxJump = (rows, k, a, b) => { let m = 0; for (let i = 1; i < rows.length; i++) if (rows[i].t >= a && rows[i].t <= b) m = Math.max(m, Math.abs(rows[i][k] - rows[i - 1][k])); return m; };

test('holdAct: 保っている間は出るまで続く・同じ名前の呼び直しでやり直さない', () => {
  let n = 0;
  const rows = holdRun(ev([[1, (h) => h.hold('think')], [3, (h) => h.hold('think')], [5, (h) => { h.hold('think'); n++; }], [10, (h) => h.release()]]), 14);
  assert.ok(rows.filter((r) => r.t > 2 && r.t < 9.9).every((r) => r.act === 'think' && r.hold), '保っている間は think のまま');
  const a = rows.find((r) => Math.abs(r.t - 2.9) < DT), b = rows.find((r) => Math.abs(r.t - 3.2) < DT);
  assert.ok(Math.abs(b.eyeY - a.eyeY) < 0.3 && Math.abs(b.headZ - a.headZ) < 0.05, '呼び直しで跳ばない(やり直し = 一度正面へ戻る、が起きない)');
  const mid = rows.filter((r) => r.t > 4 && r.t < 9.9);
  assert.ok(Math.abs(mid[mid.length - 1].headZ) > 0.1, '保っている間はかしげたまま');
});

test('releaseAct: 正面へ戻り、値は跳ばない(首・目の 1 コマの動きが小さい)', () => {
  const rows = holdRun(ev([[1, (h) => h.hold('think')], [9, (h) => h.release()]]), 16);
  const end = rows[rows.length - 1];
  assert.equal(end.act, null);
  assert.ok(Math.abs(end.headZ) < 0.25 && Math.abs(end.eyeY) < 0.3, `戻った headZ ${end.headZ} eyeY ${end.eyeY}`);
  for (const k of ['headX', 'headY', 'headZ']) assert.ok(maxJump(rows, k, 8.9, 12) < 0.08, `${k} jump ${maxJump(rows, k, 8.9, 12)}`);
  // 目は、今までの think の終わりと同じ素早い跳び(eyeTau 0.035 秒。今までの最大 0.44/コマ)を超えない
  assert.ok(maxJump(rows, 'eyeY', 8.9, 12) < 0.44 && maxJump(rows, 'eyeX', 8.9, 12) < 0.34);
});

test('releaseAct: 入る途中でも、その位置から出る(跳ばない)。何も保っていない時は何もしない', () => {
  const rows = holdRun(ev([[0.5, (h) => h.hold('think')], [1.2, (h) => h.release()], [0.2, (h) => h.release()]]), 8);
  for (const k of ['headX', 'headY', 'headZ']) assert.ok(maxJump(rows, k, 1.1, 6) < 0.08, `${k} jump`);
  assert.ok(maxJump(rows, 'eyeY', 1.1, 6) < 0.44);
  assert.equal(rows[rows.length - 1].act, null);
  const none = holdRun(ev([[2, (h) => h.release()]]), 4);
  assert.ok(none.every((r) => r.act !== 'think'));
});

test('holdAct: 保っている間、視線はゆっくり流れ続ける(止まって見えない)', () => {
  const rows = holdRun(ev([[1, (h) => h.hold('think')]]), 16).filter((r) => r.t > 4);
  const ys = rows.map((r) => r.eyeY), xs = rows.map((r) => r.eyeX);
  assert.ok(Math.max(...xs) - Math.min(...xs) > 0.05 || Math.max(...ys) - Math.min(...ys) > 0.05);
});

test('holdAct: 別の名前なら今のを終えてから始める', () => {
  const rows = holdRun(ev([[1, (h) => h.hold('think')], [5, (h) => h.hold('nod')]]), 12);
  assert.ok(rows.some((r) => r.t > 5.2 && r.act === 'nod'), 'nod が出る');
  assert.ok(!rows.some((r) => r.t > 8 && r.hold));
});

// ---- 顔と体の仕草(2026-11-27): 画面に寄る行 zoom・目線の振り切りの先・rig.json に入れた 8 つ ----
import { readFileSync } from 'node:fs';

test('zoom の行: 線のとおりに 0〜1 で出て、終わると行き過ぎずに 0 へ戻る。ふだんは 0 のまま', () => {
  const Z = { dur: 2, weight: 0, tracks: { zoom: [[0, 0], [0.5, 1], [1.5, 1], [2, 0.4]] } };
  const rows = playOnce({ ...QUIET, acts: { ...QUIET.acts, custom: { z: Z } } }, 'z');
  for (const r of rows) if (r.act === 'z') assert.ok(Math.abs(r.zoom - trackAt(Z.tracks.zoom, r.t - rows.find((q) => q.act === 'z').t, 0)) < 0.03, `zoom ${r.zoom} @${r.t}`);
  assert.ok(rows.some((r) => r.zoom > 0.99));
  const after = rows.filter((r, i) => i > 0 && !r.act && rows.slice(0, i).some((q) => q.act === 'z'));
  assert.ok(after.every((r) => r.zoom >= 0 && r.zoom <= 0.41), '戻りで跳ねない');
  assert.ok(R.every((r) => r.zoom === 0), 'ふだんは寄らない');
});

test('目線: ふだんは ±1 の中。仕草の gazeX / gazeY だけ、その先(±1.5)まで出る', () => {
  for (const r of R) assert.ok(Math.abs(r.eyeX) <= 1 && Math.abs(r.eyeY) <= 1);
  const G = { dur: 1.5, weight: 0, tracks: { gazeY: [[0, 0], [0.2, 1.4], [1.2, 1.4], [1.3, 0]], gazeX: [[0, 0], [0.2, -2], [1.2, -2], [1.3, 0]] } };
  const rows = playOnce({ ...QUIET, acts: { ...QUIET.acts, custom: { g: G } } }, 'g');
  assert.ok(Math.max(...rows.map((r) => r.eyeY)) > 1.3);
  assert.ok(Math.min(...rows.map((r) => r.eyeX)) === -1.5, '±1.5 で頭打ち');
});

test('rig.json に入れた顔と体の仕草 8 つ: 合図で出る・ふだんは出ない・値が範囲の中・始めと終わりで跳ばない', () => {
  const NAMES = ['shakeHead', 'leanIn', 'leanBack', 'lookAway', 'recall', 'lookUpEyes', 'lookDown', 'closeUp'];
  for (const m of ['ai4', 'ai4t', 'ai5', 'ai6']) {
    const rig = JSON.parse(readFileSync(new URL(`../models/${m}/rig.json`, import.meta.url)));
    const cu = rig.auto.human.acts.custom;
    for (const n of NAMES) {
      const d = cu[n];
      assert.ok(d && d.weight === 0, `${m} ${n}`);
      for (const e of d.exprs || []) assert.ok(rig.expressions[e[2]], `${m} ${n}: 表情 ${e[2]}`);
      for (const k in d.tracks) {
        const lim = k.startsWith('head') ? 0.9 : k.startsWith('body') ? 0.8 : k.startsWith('gaze') ? 1.5 : 1, lo = ['lid', 'zoom', 'mouth', 'breath'].includes(k) ? 0 : -lim;
        for (const [t, v] of d.tracks[k]) assert.ok(v >= lo && v <= lim && t >= 0 && t <= d.dur, `${m} ${n} ${k} ${v}@${t}`);
        assert.ok(Math.abs(d.tracks[k][d.tracks[k].length - 1][1] - (k === 'lid' ? 1 : 0)) < 1e-9, `${m} ${n} ${k}: 終わりは元の値`);
      }
      const rows = playOnce({ ...QUIET, acts: { ...QUIET.acts, custom: cu } }, n);
      assert.ok(rows.some((r) => r.act === n), `${m} ${n} が出る`);
      for (const k of ['headX', 'headY', 'headZ', 'bodyX', 'bodyY', 'bodyZ', 'zoom']) assert.ok(maxJump(rows, k, 0, 99) < 0.2, `${m} ${n} ${k} jump ${maxJump(rows, k, 0, 99)}`);
    }
    const idle = run(300, 3, { acts: { custom: cu } });
    assert.ok(idle.every((r) => !NAMES.includes(r.act)), `${m}: ふだんのくじには出ない`);
    assert.ok(rig.expressions.jito.mix && rig.expressions[rig.expressions.jito.mix.eye] && rig.expressions[rig.expressions.jito.mix.mouth], `${m}: jito`);
  }
});

// ---- 顔の動き(F71。じゅん「最大に横向いたり目だけ動かしたり横向きながら目だけ動かしたり色々」)----
// 顔の動き name を t = 1 で出して、終わってから 1.5 秒後までの記録(姿勢・よそ見・固視微動・くじ引きは止める)
function lookOnce(name, side, seed = 4, cfg = {}) {
  const h = new Human({ ...QUIET, ...cfg }, rng(seed)), rows = [];
  let end = null;
  for (let i = 0; i < 60 * 20; i++) {
    const t = i * DT;
    if (i === 60) h.play(name, side);
    const o = h.step(DT, t, {});
    rows.push({ t, ...o, act: h.actName });
    if (end == null && i > 61 && !h.actName) end = t;
    if (end != null && t > end + 1.5) break;
  }
  return rows;
}
const on = (rows) => rows.filter((r) => r.act);
const maxAbs = (rows, k) => Math.max(...rows.map((r) => Math.abs(r[k])));
// 目が跳んだ時刻(0.1 秒で d 以上)。続きは 1 回に数える
function jumps(rows, d = 0.25) {
  const o = []; let last = -99;
  for (let i = 6; i < rows.length; i++) if (Math.hypot(rows[i].eyeX - rows[i - 6].eyeX, rows[i].eyeY - rows[i - 6].eyeY) >= d && i - last > 9) { o.push(i); last = i; }
  return o;
}

test('顔の動き: 12 個ぜんぶ、合図(play)で出る・終わると首も目も元へ戻る・1 コマで首が跳ばない・目は ±1 の中', () => {
  for (const name of LOOKS) for (const seed of [4, 5, 6]) for (const side of ['r', 'l']) {
    const rows = lookOnce(name, side, seed), a = on(rows);
    assert.ok(a.length && a.every((r) => r.act === name), `${name} が出ない`);
    assert.ok(a.length * DT >= 1.2 && a.length * DT <= 7, `${name} の長さ ${(a.length * DT).toFixed(2)}`);
    const e = rows[rows.length - 1];
    for (const k of ['headX', 'headY', 'headZ', 'eyeX', 'eyeY', 'bodyX', 'bodyY', 'bodyZ']) assert.ok(Math.abs(e[k]) < 0.03, `${name}: 終わった後の ${k} ${e[k]}`);
    for (const k of ['headX', 'headY', 'headZ']) assert.ok(maxJump(rows, k, 0, 99) < 0.08, `${name} ${k} が跳ぶ ${maxJump(rows, k, 0, 99)}`);
    for (const r of rows) { assert.ok(Math.abs(r.eyeX) <= 1 && Math.abs(r.eyeY) <= 1 && Math.abs(r.headX) <= 1 && Math.abs(r.headY) <= 0.9); assert.ok(r.mouth === 0 && r.lid === 1 && !r.expr && r.hand === 0, `${name}: 口・まぶた・表情・手は動かさない`); }
  }
});

test('顔の動き: 目だけ横・上・下 は、首を動かさずに目だけが大きく動く', () => {
  for (const seed of [4, 5, 6, 7]) {
    for (const [name, k, sign] of [['eyesSide', 'eyeX', 1], ['eyesUp', 'eyeY', 1], ['eyesDown', 'eyeY', -1]]) {
      const rows = lookOnce(name, 'r', seed);
      assert.ok(maxAbs(rows, 'headX') < 0.01 && maxAbs(rows, 'headY') < 0.01 && maxAbs(rows, 'headZ') < 0.01, `${name}: 首が動いた`);
      const pk = Math.max(...rows.map((r) => r[k] * sign));
      assert.ok(pk >= 0.55, `${name}: 目 ${pk.toFixed(2)}`);
    }
    assert.ok(Math.max(...lookOnce('eyesSide', 'r', seed).map((r) => r.eyeX)) >= 0.7, '右を指定したら + の側');
    assert.ok(Math.min(...lookOnce('eyesSide', 'l', seed).map((r) => r.eyeX)) <= -0.7, '左を指定したら − の側');
    assert.ok(jumps(on(lookOnce('eyesDown', 'r', seed)), 0.1).length >= 4, '読む目: 小さく何回も跳ぶ');
  }
});

test('顔の動き: 最大近くまで横を向く(首 0.85 以上・振り切り 1 に届く回もある)。目が先・首が後・首が来た分だけ目が戻る', () => {
  let top = 0;
  for (let seed = 1; seed <= 12; seed++) {
    const rows = lookOnce('turnSide', 'r', seed), i0 = rows.findIndex((r) => r.act), hx = Math.max(...rows.map((r) => r.headX));
    assert.ok(hx >= 0.84 && hx <= 1, `首 ${hx.toFixed(3)}`); top = Math.max(top, hx);
    const tE = rows.find((r, i) => i >= i0 && r.eyeX >= 0.5).t, tH = rows.find((r, i) => i >= i0 && r.headX >= 0.5 * hx).t;
    assert.ok(tH - tE >= 0.15 && tH - tE <= 0.6, `目 ${tE.toFixed(2)} 首 ${tH.toFixed(2)}`);
    assert.ok(rows[i0 + 6].eyeX >= 0.9 && rows[i0 + 6].headX < 0.05, `0.1 秒後: 目は振り切り・首はまだ(目 ${rows[i0 + 6].eyeX.toFixed(2)} 首 ${rows[i0 + 6].headX.toFixed(2)})`);
    const at = rows.find((r) => r.headX >= 0.97 * hx);          // 首が着いた時、目は真ん中寄りへ戻っている(0.2〜0.65)
    assert.ok(at.eyeX >= 0.15 && at.eyeX <= 0.7, `着いた時の目 ${at.eyeX.toFixed(2)}`);
    const t90 = rows.find((r) => r.headX >= 0.9 * hx).t - rows.find((r) => r.headX >= 0.1 * hx).t;          // 首の速さ: 1 割 → 9 割に 0.3〜0.7 秒
    assert.ok(t90 >= 0.3 && t90 <= 0.7, `首の時間 ${t90.toFixed(2)}`);
  }
  assert.ok(top >= 0.97, `いちばん向いた回 ${top.toFixed(3)}`);
  assert.ok(Math.min(...lookOnce('turnSide', 'l', 3).map((r) => r.headX)) <= -0.84, '左も');
  // キャラごとの上限(look.max)で止まる
  const lim = lookOnce('turnSide', 'r', 3, { acts: { ...QUIET.acts, look: { max: 0.7 } } });
  assert.ok(Math.abs(Math.max(...lim.map((r) => r.headX)) - 0.7) < 0.02, '上限 0.7');
});

test('顔の動き: 横を向いたまま目だけ動かす(首が 0.6 以上で止まっている間に、目が 2 回以上跳ぶ)', () => {
  for (let seed = 1; seed <= 8; seed++) {
    const rows = lookOnce('turnScan', 'r', seed);
    let n = 0;
    for (const i of jumps(rows)) if (rows[i].headX >= 0.6 && Math.abs(rows[i].headX - rows[i - 9].headX) < 0.03) n++;
    assert.ok(n >= 2, `横向きのままの目の跳び ${n} 回`);
  }
});

test('顔の動き: 流し目(首は横 0.45 以上のまま、目だけこちら = 首と逆の側へ 0.4 以上。0.8 秒以上)', () => {
  for (let seed = 1; seed <= 8; seed++) {
    const rows = lookOnce('sideEye', 'r', seed);
    const sec = rows.filter((r) => r.headX >= 0.45 && r.eyeX <= -0.4).length * DT;
    assert.ok(sec >= 0.8, `流し目の秒 ${sec.toFixed(2)}`);
    rows.forEach((r, i) => { if (r.headX >= 0.45 && r.eyeX <= -0.4 && Math.abs(r.eyeX - rows[i - 3].eyeX) < 0.005) assert.ok(Math.abs(r.eyeX + r.headX) < 0.12, `目が止まった時、目線はこちら(目 ${r.eyeX.toFixed(2)} + 首 ${r.headX.toFixed(2)} ≈ 0)`); });
  }
});

test('顔の動き: 首だけ横(目はこちらに残る = 首と目が逆へ同じだけ動く)', () => {
  for (let seed = 1; seed <= 8; seed++) {
    const rows = lookOnce('headAway', 'r', seed), hx = Math.max(...rows.map((r) => r.headX));
    assert.ok(hx >= 0.38 && hx <= 0.62, `首 ${hx.toFixed(2)}`);
    for (const r of on(rows)) assert.ok(Math.abs(r.eyeX + r.headX) < 0.12, `目線がカメラから外れた @${r.t.toFixed(2)} 目 ${r.eyeX.toFixed(2)} 首 ${r.headX.toFixed(2)}`);
  }
});

test('顔の動き: 見上げる・下を見て読む は首も上下に動く(0.3 以上)。ちらっと見る は 1 秒以内に目がこちらへ戻り始める。二度見は 2 回見る。見回すは両側', () => {
  for (let seed = 1; seed <= 8; seed++) {
    const up = lookOnce('lookUp', 'r', seed), dn = lookOnce('readDown', 'r', seed);
    assert.ok(Math.max(...up.map((r) => r.headY)) >= 0.3 && Math.max(...up.map((r) => r.eyeY)) >= 0.35, '見上げる');
    assert.ok(Math.min(...dn.map((r) => r.headY)) <= -0.3 && Math.min(...dn.map((r) => r.eyeY)) <= -0.35, '下を見る');
    assert.ok(jumps(on(dn), 0.1).length >= 5, '読む目');
    const pk = lookOnce('peek', 'r', seed), i0 = pk.findIndex((r) => r.act), far = pk.filter((r) => r.eyeX >= 0.5);
    assert.ok(far.length * DT >= 0.2 && far[far.length - 1].t - pk[i0].t <= 1.0, `ちらっ ${(far.length * DT).toFixed(2)} 秒`);
    assert.ok(Math.max(...pk.map((r) => r.headX)) <= 0.45, 'ちらっ: 首は少しだけ');
    const dt2 = lookOnce('doubleTake', 'r', seed); let looks = 0, was = false;
    for (const r of dt2) { const f = r.eyeX + r.headX >= 0.5; if (f && !was) looks++; was = f; }
    assert.equal(looks, 2, '二度見');
    const ar = lookOnce('lookAround', 'r', seed);
    assert.ok(Math.max(...ar.map((r) => r.headX)) >= 0.45 && Math.min(...ar.map((r) => r.headX)) <= -0.45, '見回す');
  }
});

test('顔の動き: ふだんのくじ引きで 12 個ぜんぶ出る。首の横向きは 0.95 以上に届く。それでも、顔も目もこちらを向いている時間は 7 割以上', () => {
  const rows = run(1800, 5), kinds = new Set(rows.map((r) => r.act).filter(Boolean));
  for (const n of LOOKS) assert.ok(kinds.has(n), `${n} が出ない(出た物: ${[...kinds]})`);
  for (const n of ['tilt', 'nod', 'sigh', 'think', 'yawn']) assert.ok(kinds.has(n), `${n} が出ない`);
  assert.ok(maxAbs(rows, 'headX') >= 0.95, `横向きの最大 ${maxAbs(rows, 'headX').toFixed(3)}`);
  const cam = rows.filter((r) => Math.abs(r.headX) < 0.3 && Math.abs(r.headY) < 0.3 && Math.abs(r.eyeX) < 0.3 && Math.abs(r.eyeY) < 0.3).length / rows.length;
  assert.ok(cam >= 0.7 && cam <= 0.9, `顔も目もこちら ${cam.toFixed(3)}`);
  // 忙しくない: 顔の動きは 1 分に 2〜5 回・首を大きく(0.6 以上)振るのは 1 分に 2 回まで
  let n = 0, big = 0, was = null, wasBig = false;
  for (const r of rows) { if (r.act !== was) { was = r.act; if (ALL_LOOKS.includes(was)) n++; } const b = Math.abs(r.headX) >= 0.6; if (b && !wasBig) big++; wasBig = b; }
  assert.ok(n / 30 >= 2 && n / 30 <= 5, `顔の動き 1 分に ${(n / 30).toFixed(1)} 回`);
  assert.ok(big / 30 >= 0.3 && big / 30 <= 2, `大きな首振り 1 分に ${(big / 30).toFixed(1)} 回`);
  // 仕草(かしげ・うなずき…)の出る数は減らない: 8〜18 秒おきのまま
  let acts = 0; was = null;
  for (const r of rows) { if (r.act !== was) { was = r.act; if (was && !ALL_LOOKS.includes(was)) acts++; } }
  assert.ok(acts >= 1800 / 18 * 0.6 && acts <= 1800 / 8, `仕草 ${acts} 回`);
});

test('顔の動き: gaze.lookChance = 0 なら出ない(前の動きと 1 コマも変わらない形)。マウス追従の間(busy)は出さない', () => {
  const rows = run(600, 5, { gaze: { lookChance: 0 } });
  assert.ok(rows.every((r) => !ALL_LOOKS.includes(r.act)));
  assert.ok(maxAbs(rows, 'headX') <= 0.9);
  const b = run(120, 7, {}, (t) => t >= 20 && t < 100);
  for (const r of b) if (r.t >= 21 && r.t < 100) assert.ok(!r.act);
});

// ---- 首のかしげを使う顔の動き(F71 の続き。じゅん「首のかしげも追加で!」)----
// かしげの単位は headZ(7 度で 1)。puppet.js がキャラの振り切りの度数に直す
test('かしげの顔の動き: 6 個ぜんぶ、合図(play)で出る・終わると元へ戻る・1 コマで跳ばない・体は傾けない(仕草のかしげとの違い)・上限 1.5 の中', () => {
  for (const name of TILTS) for (const seed of [4, 5, 6]) for (const side of ['r', 'l']) {
    const rows = lookOnce(name, side, seed), a = on(rows);
    assert.ok(a.length && a.every((r) => r.act === name), `${name} が出ない`);
    assert.ok(a.length * DT >= 1.5 && a.length * DT <= 7, `${name} の長さ ${(a.length * DT).toFixed(2)}`);
    const e = rows[rows.length - 1];
    for (const k of ['headX', 'headY', 'headZ', 'eyeX', 'eyeY', 'bodyX', 'bodyY', 'bodyZ']) assert.ok(Math.abs(e[k]) < 0.03, `${name}: 終わった後の ${k} ${e[k]}`);
    for (const k of ['headX', 'headY', 'headZ']) assert.ok(maxJump(rows, k, 0, 99) < 0.08, `${name} ${k} が跳ぶ ${maxJump(rows, k, 0, 99)}`);
    assert.ok(maxAbs(rows, 'headZ') >= 0.3 && maxAbs(rows, 'headZ') <= 1.5, `${name}: かしげ ${maxAbs(rows, 'headZ').toFixed(2)}`);
    assert.ok(maxAbs(rows, 'bodyZ') < 0.01, `${name}: 体が傾いた`);
    for (const r of rows) { assert.ok(Math.abs(r.eyeX) <= 1 && Math.abs(r.eyeY) <= 1); assert.ok(r.mouth === 0 && r.lid === 1 && !r.expr && r.hand === 0); }
  }
  // 向き: r と l で逆。r は headZ が −(頭のてっぺんが画面の左へ)・l は +(画面の右へ)
  assert.ok(Math.min(...lookOnce('tiltDeep', 'r', 4).map((r) => r.headZ)) <= -1.2 && Math.max(...lookOnce('tiltDeep', 'l', 4).map((r) => r.headZ)) >= 1.2);
});

test('かしげの量: 小さく = 2〜4.5 度(0.3〜0.65)・深く = 8.5 度以上で上限(maxZ)まで。上限はキャラで下げられる。姿勢のかしげと合わせても上限を越えない', () => {
  let top = 0;
  for (let seed = 1; seed <= 10; seed++) {
    const sm = maxAbs(lookOnce('tiltSmall', 'r', seed), 'headZ'), dp = maxAbs(lookOnce('tiltDeep', 'r', seed), 'headZ');
    assert.ok(sm >= 0.3 && sm <= 0.65, `小さく ${sm.toFixed(2)}`);
    assert.ok(dp >= 1.2 && dp <= 1.5, `深く ${dp.toFixed(2)}`); top = Math.max(top, dp);
  }
  assert.ok(top >= 1.45, `いちばん深い回 ${top.toFixed(2)}`);
  const lim = lookOnce('tiltDeep', 'r', 3, { acts: { ...QUIET.acts, look: { maxZ: 1.0 } } });
  assert.ok(Math.abs(maxAbs(lim, 'headZ') - 1.0) < 0.03, `上限 1.0: ${maxAbs(lim, 'headZ').toFixed(3)}`);
  // ふだんの流れ(姿勢のかしげが乗っている)でも 1.5 を越えない
  const rows = run(1800, 6);
  assert.ok(maxAbs(rows, 'headZ') <= 1.5 + 1e-9);
});

test('かしげる速さ: 人の首のかしげのように、ゆっくり(1 割 → 9 割に 0.4〜0.9 秒)。仕草のかしげ(tilt)より遅い', () => {
  const rise = (rows) => { const m = maxAbs(rows, 'headZ'), a = rows.findIndex((r) => Math.abs(r.headZ) >= 0.1 * m), b = rows.findIndex((r) => Math.abs(r.headZ) >= 0.9 * m); return (b - a) * DT; };
  for (const name of ['tiltSmall', 'tiltDeep', 'tiltGaze']) for (const seed of [4, 5]) { const t = rise(lookOnce(name, 'r', seed)); assert.ok(t >= 0.4 && t <= 0.9, `${name} ${t.toFixed(2)} 秒`); }
  const tilt = lookOnce('tilt', 'r', 4).filter((r) => r.t >= 1.3);          // 仕草のかしげ(予備動作の後)
  assert.ok(rise(tilt) < rise(lookOnce('tiltSmall', 'r', 4)), '仕草のかしげの方が速い');
  assert.ok(maxAbs(lookOnce('tilt', 'r', 4), 'bodyZ') >= 0.2, '仕草のかしげは体も傾く');
});

test('かしげながら目だけ横 / 上: かしげて(0.5 以上)止まっている間に、首は横を向かずに目が 0.55 以上動き、こちらへ戻ってから首が戻る', () => {
  for (let seed = 1; seed <= 8; seed++) {
    const rows = lookOnce('tiltEyes', 'r', seed);
    assert.ok(maxAbs(rows, 'headX') < 0.01, '首は横を向かない');
    const far = rows.filter((r) => Math.abs(r.headZ) >= 0.5 && Math.hypot(r.eyeX, r.eyeY) >= 0.55);
    assert.ok(far.length * DT >= 0.5, `かしげて目だけ ${(far.length * DT).toFixed(2)} 秒`);
    const last = far[far.length - 1].t, back = rows.find((r) => r.t > last && Math.hypot(r.eyeX, r.eyeY) < 0.1);
    assert.ok(back && Math.abs(back.headZ) >= 0.4, '目がこちらへ戻った時、首はまだかしげている');
  }
});

test('横を向きながらかしげる: 首が横 0.45 以上と、かしげ 0.6 以上が同時(横向きのかしげ roll・マウス追従のかしげと同じ向き)', () => {
  for (let seed = 1; seed <= 8; seed++) for (const side of ['r', 'l']) {
    const rows = lookOnce('tiltTurn', side, seed), s = side === 'r' ? 1 : -1;
    const both = rows.filter((r) => r.headX * s >= 0.45 && -r.headZ * s >= 0.6);
    assert.ok(both.length * DT >= 0.8, `${side}: 横向きでかしげ ${(both.length * DT).toFixed(2)} 秒`);
  }
});

test('かしげて見つめる: かしげ 0.6 以上の間、目線はこちら(|目 + 首| < 0.12)・あごを少し引いた分だけ目は上目(0.05 以上)。1.5 秒以上', () => {
  for (let seed = 1; seed <= 8; seed++) {
    const rows = lookOnce('tiltGaze', 'r', seed), tl = rows.filter((r) => Math.abs(r.headZ) >= 0.6);
    assert.ok(tl.length * DT >= 1.5, `${(tl.length * DT).toFixed(2)} 秒`);
    for (const r of tl) assert.ok(Math.abs(r.eyeX + r.headX) < 0.12 && Math.abs(r.eyeY + r.headY) < 0.12, `目線が外れた @${r.t.toFixed(2)}`);
    assert.ok(Math.max(...tl.map((r) => r.eyeY)) >= 0.05, '上目');
  }
});

test('左右へゆっくり傾け直す: 片側(0.5 以上)→ 反対側(0.5 以上)→ まっすぐ。反対側へ移るのに 0.6 秒以上', () => {
  for (let seed = 1; seed <= 8; seed++) {
    const rows = lookOnce('tiltSwap', 'r', seed);
    const a = rows.findIndex((r) => r.headZ <= -0.5), b = rows.findIndex((r) => r.headZ >= 0.5);
    assert.ok(a >= 0 && b > a, '片側 → 反対側');
    const lastA = rows.findLastIndex((r, i) => i < b && r.headZ <= -0.4), firstB = rows.findIndex((r) => r.headZ >= 0.4);
    assert.ok((firstB - lastA) * DT >= 0.25, `移る速さ ${((firstB - lastA) * DT).toFixed(2)}`);
    const full = rows.findLastIndex((r, i) => i < b && r.headZ <= -0.9 * Math.abs(rows[a].headZ));
    assert.ok((b - Math.max(full, a)) * DT >= 0.6 || (b - a) * DT >= 0.6, '反対側へ 0.6 秒以上かけて移る');
  }
});

test('かしげの顔の動き: ふだんのくじ引きで 6 個ぜんぶ出る。かしげ 6 度(0.86)以上は時間の 3% まで・顔も目もこちらは 7 割以上', () => {
  const rows = run(1800, 5), kinds = new Set(rows.map((r) => r.act).filter(Boolean));
  for (const n of TILTS) assert.ok(kinds.has(n), `${n} が出ない`);
  const deep = rows.filter((r) => Math.abs(r.headZ) >= 6 / 7).length / rows.length;
  assert.ok(deep > 0 && deep <= 0.03, `6 度以上 ${(100 * deep).toFixed(1)}%`);
  assert.ok(maxAbs(rows, 'headZ') >= 1.2, `かしげの最大 ${maxAbs(rows, 'headZ').toFixed(2)}`);
  const cam = rows.filter((r) => Math.abs(r.headX) < 0.3 && Math.abs(r.headY) < 0.3 && Math.abs(r.eyeX) < 0.3 && Math.abs(r.eyeY) < 0.3).length / rows.length;
  assert.ok(cam >= 0.7, `顔も目もこちら ${cam.toFixed(3)}`);
});
