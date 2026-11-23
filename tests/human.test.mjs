// 人間らしい通常モード(runtime/human.js。F57)の決まりを、数字で確かめる
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Human } from '../runtime/human.js';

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
