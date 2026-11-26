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

test('出る値は範囲の中(首 ±0.9・体 ±0.8・目 ±1)', () => {
  for (const r of R) {
    for (const k of ['headX', 'headY', 'headZ']) assert.ok(Math.abs(r[k]) <= 0.9, `${k} ${r[k]} @${r.t}`);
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
  assert.ok(cam >= 0.7 && cam <= 0.92, `こちらを見ている割合 ${cam.toFixed(2)}`);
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
  const h = new Human({ gaze: { dirs: [[1, [0.2, 0.25], [0, 0]]], headFrom: 0.3 }, pose: { hold: [999, 999] }, acts: { every: [999, 999] } }, rng(3));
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
      if (d > 0.03) { jumps++; assert.ok(d <= 0.25, `跳びが大きい ${d.toFixed(3)} @${R[i].t}`); }
    }
    sec += (i1 - i0) * DT;
  }
  const rate = jumps / sec;
  assert.ok(rate >= 0.7 && rate <= 3, `1 秒に ${rate.toFixed(2)} 回(${sec.toFixed(0)} 秒)`);
});

test('小さな仕草: 8〜18 秒おきに出て、全部の種類が出る。終わったら首は元の姿勢へ戻る', () => {
  const starts = [];
  for (let i = 1; i < R.length; i++) if (R[i].act && R[i].act !== R[i - 1].act) starts.push(i);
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

// ---- 合図で出す手の仕草(手を振る wave・拍手 clap・ほっぺに手 cheek・両手を合わせる pray)----
// 1 回出して、毎コマの記録と、仕草の長さ(秒)・手が上がっていた長さ(hand > 0.9 の秒)を返す
function actRun(name, { side, pose = null, opt, hand = 1, cfg = {}, seed = 9, sec = 20, via = 'play', releaseAt = null } = {}) {
  // ふだんの姿勢の入れ替え・よそ見・仕草のくじ引きは止める(合図で出した仕草だけを見る)
  const h = new Human({ ...cfg, pose: { hold: [1e9, 1e9] }, gaze: { camHold: [1e9, 1e9] }, acts: { every: [1e9, 1e9], [name]: { hand }, yawn: { rub: 0 }, ...(cfg.acts || {}) } }, rng(seed)), rows = [];
  h[via](name, side, pose, opt);
  let len = 0, up = 0, gests = 0;
  for (let i = 0; i < 60 * sec; i++) {
    const t = i * DT;
    if (releaseAt != null && Math.abs(t - releaseAt) < DT / 2) h.release();
    const o = h.step(DT, t, {});
    if (h.actName === name) len = t + DT;
    if (o.hand > 0.9) up += DT;
    if (o.gest) gests++;
    rows.push({ t, ...o, act: h.actName });
  }
  return { rows, len, up, gests, h };
}
const peak = (rows, k) => rows.reduce((m, r) => (Math.abs(r[k]) > Math.abs(m) ? r[k] : m), 0);

test('手を振る・拍手・ほっぺに手・両手を合わせる: ふだんのくじには入らない(合図の時だけ)', () => {
  const seen = new Set(R.map((r) => r.act));
  for (const n of ['wave', 'clap', 'cheek', 'pray']) assert.ok(!seen.has(n), n);
});

test('ほっぺに手: 手が上がって下りる・姿は cheek・手の側へ首をかしげる(左右で逆。両手はかしげない)・表情付き', () => {
  const r = actRun('cheek', { side: 'r' }), l = actRun('cheek', { side: 'l' }), b = actRun('cheek', { side: 'both' });
  for (const [x, sd] of [[r, 'r'], [l, 'l'], [b, 'both']]) {
    assert.ok(peak(x.rows, 'hand') > 0.9, sd + ' 上がりきらない');
    assert.ok(x.rows[x.rows.length - 1].hand < 0.03, sd + ' 下りきらない');
    const top = x.rows.find((q) => q.hand > 0.9);
    assert.equal(top.handPose, 'cheek'); assert.equal(top.handSide, sd); assert.equal(top.expr, 'shy');
  }
  assert.ok(peak(r.rows, 'headZ') > 0.15 && peak(l.rows, 'headZ') < -0.15, 'かしげる向きが左右で逆');
  assert.ok(Math.abs(peak(b.rows, 'headZ')) < 0.02, '両手はかしげない');
  assert.equal(peak(actRun('cheek', { side: 'r', hand: 0 }).rows, 'hand'), 0, 'hand 0 のキャラは腕を出さない');
});

test('両手を合わせる・拍手: いつも両手・それぞれの姿・終わると下りる。合わせる時は目を閉じて頭を下げる', () => {
  for (const [name, pose] of [['pray', 'pray'], ['clap', 'clap']]) for (const sd of [undefined, 'r', 'l']) {
    const x = actRun(name, { side: sd }), top = x.rows.find((q) => q.hand > 0.9);
    assert.ok(top, name); assert.equal(top.handPose, pose); assert.equal(top.handSide, 'both');
    assert.ok(x.rows[x.rows.length - 1].hand < 0.03, name + ' 下りきらない');
  }
  const p = actRun('pray');
  assert.ok(Math.min(...p.rows.map((q) => q.lid)) < 0.1, '目を閉じる');
  assert.ok(peak(p.rows, 'headY') < -0.15 && peak(p.rows, 'bodyY') < -0.1, '頭を下げる');
  assert.ok(p.rows[p.rows.length - 1].lid > 0.99);
  assert.equal(actRun('clap').rows.find((q) => q.hand > 0.9).expr, 'smile');
});

test('手を振る: 身振りの合図 gest を出す(hand 1 の時だけ)・指定が無ければ右手・顔は微笑む', () => {
  const w = actRun('wave');
  assert.equal(w.gests, 3, '型の 1 回 + 足す 2 回');
  assert.equal(w.rows.find((q) => q.gest).gest, 'wave'); assert.equal(w.rows.find((q) => q.gest).handSide, 'r');
  assert.equal(actRun('wave', { side: 'l' }).rows.find((q) => q.gest).handSide, 'l');
  assert.ok(w.rows.some((q) => q.expr === 'smile')); assert.equal(peak(w.rows, 'hand'), 0, '腕は身振りが動かす(手の仕草の hand は使わない)');
  assert.equal(actRun('wave', { hand: 0 }).gests, 0);
});

test('holdAct: 手の仕草(ほっぺ・合わせる・拍手・手を振る)も releaseAct まで続き、放すと下りる', () => {
  for (const name of ['cheek', 'pray', 'clap']) {
    const x = actRun(name, { via: 'hold', releaseAt: 8, sec: 12 });
    assert.ok(x.rows.filter((q) => q.t > 1.5 && q.t < 7.9).every((q) => q.act === name && q.hand > 0.9), name + ' 保っている間は上げたまま');
    assert.ok(x.rows[x.rows.length - 1].hand < 0.03 && x.rows[x.rows.length - 1].act !== name, name + ' 放すと下りて終わる');
    let j = 0; for (let i = 1; i < x.rows.length; i++) j = Math.max(j, Math.abs(x.rows[i].hand - x.rows[i - 1].hand));
    assert.ok(j < 0.06, name + ' 手は跳ばない ' + j);
  }
  const w = actRun('wave', { via: 'hold', releaseAt: 6, sec: 10 });
  assert.ok(w.gests > 10, '保っている間は振りを足し続ける ' + w.gests);
  assert.ok(!w.rows.some((q) => q.t > 6.05 && q.gest), '放したら足さない');
  assert.ok(w.rows[w.rows.length - 1].act !== 'wave');
});

// ---- playAct の 4 つ目 { speed, hold }(じゅん「手が動く速さとか いつまでその手をそのままにするとかもあるよ」)----
test('playAct の opt: 省けば今までと同じ(空の opt・speed 1 でも、毎コマ同じ値)', () => {
  for (const name of ['shy', 'think', 'yawn', 'tilt', 'cheek', 'pray']) {
    const a = actRun(name, {}).rows, b = actRun(name, { opt: {} }).rows, c = actRun(name, { opt: { speed: 1 } }).rows, d = actRun(name, { pose: undefined, opt: undefined }).rows;
    for (let i = 0; i < a.length; i += 7) for (const k of ['headY', 'headZ', 'bodyY', 'hand', 'mouth', 'lid']) { assert.equal(b[i][k], a[i][k], name + k); assert.equal(c[i][k], a[i][k], name + k); assert.equal(d[i][k], a[i][k]); }
  }
});

test('playAct の opt.hold: 手を保つ長さが、その秒になる(コードの仕草・新しい仕草)。pose は null でよい', () => {
  for (const name of ['shy', 'gasp', 'rubEye', 'think', 'cheek', 'pray', 'clap']) {
    const a = actRun(name, { opt: { hold: 1.5 } }), b = actRun(name, { opt: { hold: 5 } });
    assert.ok(Math.abs((b.up - a.up) - 3.5) < 0.25, `${name}: 上げている長さの差 ${(b.up - a.up).toFixed(2)}(3.5 のはず)`);
    assert.ok(Math.abs((b.len - a.len) - 3.5) < 0.05, `${name}: 仕草の長さの差 ${(b.len - a.len).toFixed(2)}`);
  }
  const t1 = actRun('tilt', { opt: { hold: 1 }, hand: 0 }), t4 = actRun('tilt', { opt: { hold: 4 }, hand: 0 });
  assert.ok(Math.abs(t4.len - t1.len - 3) < 0.05, 'かしげ');
  const y1 = actRun('yawn', { opt: { hold: 0.5 } }), y3 = actRun('yawn', { opt: { hold: 3 } });
  assert.ok(Math.abs(y3.len - y1.len - 2.5) < 0.05, 'あくび(口を開けたままの長さ)');
  const w1 = actRun('wave', { opt: { hold: 0.9 } }), w3 = actRun('wave', { opt: { hold: 3 } });
  assert.equal(w1.gests, 1); assert.equal(w3.gests, 1 + Math.round(2.1 / 0.36), '手を振る: 振っている長さに合う回数だけ足す');
});

test('playAct の opt.speed: 動きが速く・遅くなる(上げる時間と仕草の長さ)。保つ長さ hold は変わらない。0.6〜1.6 に丸める', () => {
  for (const name of ['shy', 'cheek', 'pray', 'think']) {
    const rise = (x) => x.rows.find((q) => q.hand > 0.9).t - x.rows.find((q) => q.hand > 0.02).t;
    const s = actRun(name, { opt: { speed: 0.6, hold: 2 } }), n = actRun(name, { opt: { hold: 2 } }), f = actRun(name, { opt: { speed: 1.6, hold: 2 } });
    assert.ok(Math.abs(rise(n) / rise(f) - 1.6) < 0.12, `${name}: 上げる時間の比 ${(rise(n) / rise(f)).toFixed(2)}(1.6 のはず)`);
    assert.ok(Math.abs(rise(s) / rise(n) - 1 / 0.6) < 0.12, `${name}: 遅い方 ${(rise(s) / rise(n)).toFixed(2)}`);
    assert.ok(f.len < n.len && n.len < s.len, name + ' 長さ');
    // 保つ長さ(着いてから下ろし始めるまで)は、どの速さでもほぼ同じ(上げ切るまでの時間の分だけずれる。速さの比 2.7 倍に比べて小さい)
    assert.ok(Math.abs(f.up - n.up) < 0.5 && Math.abs(s.up - n.up) < 0.75, `${name}: 保つ長さ 遅 ${s.up.toFixed(2)} / 並 ${n.up.toFixed(2)} / 速 ${f.up.toFixed(2)}`);
    assert.equal(actRun(name, { opt: { speed: 9, hold: 2 } }).len, f.len, '上は 1.6 に丸める');
    assert.equal(actRun(name, { opt: { speed: 0.1, hold: 2 } }).len, s.len, '下は 0.6 に丸める');
  }
  const n = actRun('nod', { hand: 0 }), f = actRun('nod', { hand: 0, opt: { speed: 1.6 } });
  assert.ok(Math.abs(n.len / f.len - 1.6) < 0.05, 'うなずき(保つ所の無い仕草は、全体が速くなる)');
  assert.equal(actRun('wave', { opt: { speed: 1.6 } }).rows.find((q) => q.act === 'wave').speed, 1.6, '身振りの速さ用に speed を出す');
});

test('playAct の opt はデータの仕草にも効く: speed = 時刻を縮める・hold = いちばん長く止まっている区間をその秒に', async () => {
  const { holdSpan } = await import('../runtime/human.js');
  const def = { dur: 3, weight: 0, tracks: { headZ: [[0, 0], [0.5, 0.4], [1.5, 0.4], [2.2, 0]], bodyY: [[0, 0], [0.5, 0.2], [1.5, 0.2], [2.5, 0]] }, exprs: [[0.2, 2.0, 'smile']] };
  assert.deepEqual(holdSpan(def), [0.5, 1.5]);
  assert.deepEqual(holdSpan({ dur: 2, tracks: { headZ: [[0, 0], [1, 0.4], [2, 0]] } }), [1, 1], '止まる所が無ければ まん中の 1 点');
  const cfg = { acts: { custom: { bow: def } } };
  const run = (opt) => actRun('bow', { cfg, opt, hand: 0 });
  const stay = (x) => x.rows.filter((q) => q.act === 'bow' && Math.abs(q.headZ - x.rows[0].headZ - 0.4) < 0.004).length * DT;
  const a = run(), h = run({ hold: 4 }), f = run({ speed: 1.6 }), fh = run({ speed: 1.6, hold: 4 });
  assert.ok(Math.abs(a.len - 3) < 0.03 && Math.abs(stay(a) - 1) < 0.08, `元: 長さ ${a.len} 止まる ${stay(a)}`);
  assert.ok(Math.abs(h.len - 6) < 0.03 && Math.abs(stay(h) - 4) < 0.08, `hold 4: 長さ ${h.len} 止まる ${stay(h)}`);
  assert.ok(Math.abs(f.len - 3 / 1.6) < 0.03, `speed 1.6: 長さ ${f.len}`);
  assert.ok(Math.abs(stay(fh) - 4) < 0.08 && Math.abs(fh.len - (2 / 1.6 + 4)) < 0.03, `speed 1.6 + hold 4: 長さ ${fh.len} 止まる ${stay(fh)}`);
  let j = 0; for (let i = 1; i < h.rows.length; i++) j = Math.max(j, Math.abs(h.rows[i].headZ - h.rows[i - 1].headZ));
  assert.ok(j < 0.03, '跳ばない ' + j);
  assert.ok(h.rows.some((q) => q.t > 4.5 && q.t < 5.4 && q.expr === 'smile'), '表情の区間も一緒にずれる');
});
