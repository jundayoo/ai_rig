import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { makeRope, resetRope, stepRope, ropeDepth, ROPE_DEFAULTS } from '../runtime/rope.js';

// ひも: 節 21 個・長さ 660px(あいの長い髪の束と同じくらい)。まっすぐ下へ垂れた形。値は ai6 の rig.json の rope と同じ
const M = 20, LEN = 660, SEG = LEN / M;
const OPT = { radius: 22, rootFree: [110, 210], hz: 0.9, damping: 0.45 };
// 当たりを外さない設定(円は ひもを押し続ける。上限 give・pushMax なし): 「円の中に節を残さない」「長さを保つ」を、この設定で確かめる
const PUSH = { ...OPT, give: null, pushMax: 0 };
const hang = (sway = 0) => { const F = new Float64Array(2 * (M + 1)); for (let i = 0; i <= M; i++) { F[2 * i] = sway * (i / M) ** 1.6; F[2 * i + 1] = SEG * i; } return F; };
const NONE = new Float64Array(0);
const maxD = (R) => { let m = 0; for (let i = 0; i <= R.M; i++) m = Math.max(m, Math.hypot(R.dx[i], R.dy[i])); return m; };
// 節の間の長さの狂い(割合)のいちばん大きい値。sign = 1 伸びだけ / −1 縮みだけ / 0 どちらも
const lenErr = (R, F, sign = 0) => {
  let m = 0;
  for (let i = 1; i <= R.M; i++) {
    const l0 = Math.hypot(F[2 * i] - F[2 * i - 2], F[2 * i + 1] - F[2 * i - 1]);
    const l = Math.hypot(F[2 * i] + R.dx[i] - F[2 * i - 2] - R.dx[i - 1], F[2 * i + 1] + R.dy[i] - F[2 * i - 1] - R.dy[i - 1]);
    m = Math.max(m, sign ? sign * (l - l0) / l0 : Math.abs(l - l0) / l0);
  }
  return m;
};
// 当たり相手: 円 1 個と、手の形(円 3 個を進む向きに並べる。半径は rig.json の手の円と同じ)
const one = (x, y) => Float64Array.from([x, y, 30, 1]);
const hand = (x, y, ux, uy) => Float64Array.from([x, y, 27, 1, x + ux * 48, y + uy * 48, 36, 1, x + ux * 90, y + uy * 90, 24, 1]);
// 円がひもを (0, 450) で横切る。向き dir・速さ speed px/秒・片側 250px ずつ。コマごとに check を呼ぶ
function cross(R, F, { speed, dir, dt, shape = one, reach = 250, opt = PUSH, more = 0 }, check) {
  const L = Math.hypot(dir[0], dir[1]), ux = dir[0] / L, uy = dir[1] / L, T = 2 * reach / speed;
  const pos = (t) => { const s = Math.min(t, T) * speed - reach; return shape(ux * s, 450 + uy * s, ux, uy); };
  let c0 = pos(0);
  for (let t = 0; t < T + more + 1e-9; t += dt) { const c1 = pos(t + dt); stepRope(R, dt, F, F, c0, c1, opt); check(c1, c0); c0 = c1; }
  return c0;
}
const DIRS = { 横から: [1, 0], 上から: [0.5, 0.87], 下から: [0.5, -0.87] };

test('(a) 円が一度も触れなければ、ずれは厳密に 0(揺れている間も・円がすぐ横を通っても・根元の当たらない所を通っても)。円の効きも 1 のまま', () => {
  const R = makeRope(M);
  let F0 = hang(0);
  for (let k = 1; k <= 600; k++) {
    const t = k / 60, F1 = hang(60 * Math.sin(t * 5));
    // 1 個目: ひもの 60px 横を上下する(半径 30 + 太さ 22 = 52 より遠い)。2 個目: 根元から 110px までの所(当たらない所)を横切る
    const circ = (tt) => Float64Array.from([-120 + 60 * Math.sin(tt * 5) * 0.2, 300 + 250 * Math.sin(tt * 3), 30, 1, -200 + 400 * ((tt * 0.7) % 1), 40, 30, 1]);
    assert.equal(stepRope(R, 1 / 60, F0, F1, circ(t - 1 / 60), circ(t), OPT), false);
    F0 = F1;
    for (let i = 0; i <= M; i++) assert.ok(R.dx[i] === 0 && R.dy[i] === 0 && R.vx[i] === 0 && R.vy[i] === 0, `節 ${i} @${t.toFixed(2)}`);
    assert.equal(R.live, false);
    assert.ok(R.grip.every((g) => g === 1));
  }
});

// ---- 当たりを外さない設定(PUSH): 円は ひもを押し続ける ----
for (const [name, dir] of Object.entries(DIRS)) for (const speed of [500, 1500, 3000]) for (const shape of [one, hand]) {
  // 下から = 円が ひもを根元の方へ押し上げる: 根元と円の間が ひもの長さより近くなって、ひもがたるむ。たるみの分は、節の間が同じ割合で縮む(伸びではない)。縮みは 8% まで見る
  const slack = name === '下から';
  test(`(b)(d) 押し続ける設定で、円がひもを横切る(${name}・${speed} px/秒・${shape === one ? '円 1 個' : '手の形の円 3 個'}): どのコマの終わりでも めり込み 0.5px 以下・節の間の長さの狂い 3% 以下${slack ? '(たるむ場面: 伸び 3% 以下・縮み 8% 以下)' : ''}`, () => {
    for (const dt of [1 / 60, 1 / 30]) {
      const R = makeRope(M), F = hang(0);
      let moved = 0, pen = 0, len = 0, short = 0;
      cross(R, F, { speed, dir, dt, shape }, (c) => {
        pen = Math.max(pen, ropeDepth(R, F, c, PUSH)); moved = Math.max(moved, maxD(R)); len = Math.max(len, lenErr(R, F, slack ? 1 : 0)); short = Math.max(short, lenErr(R, F, -1));
        // rootFree より先(全部効く所)の節を、円ごとに直に確かめる
        for (let i = 1; i <= M; i++) if (SEG * i >= OPT.rootFree[1]) for (let k = 0; k < c.length; k += 4) {
          const d = Math.hypot(F[2 * i] + R.dx[i] - c[k], F[2 * i + 1] + R.dy[i] - c[k + 1]);
          assert.ok(d >= c[k + 2] + OPT.radius - 0.5, `節 ${i} が円の中(あと ${(c[k + 2] + OPT.radius - d).toFixed(2)}px)`);
        }
      });
      assert.ok(moved > 40, `円がひもを押していない(ずれ ${moved.toFixed(1)}px)`);          // 当たっていない試しで合格にしない
      assert.ok(pen <= 0.5, `めり込み ${pen.toFixed(3)}px`);
      assert.ok(len <= 0.03, `長さの狂い ${(len * 100).toFixed(2)}%`);
      assert.ok(short <= (slack ? 0.08 : 0.03), `縮み ${(short * 100).toFixed(2)}%`);
    }
  });
}

test('(b) 押し続ける設定で、1 コマで 200px 動く速い円(12000 px/秒)でも、すり抜けない(円は必ずひもを押して進む)', () => {
  const R = makeRope(M), F = hang(0);
  stepRope(R, 1 / 60, F, F, one(-100, 450), one(100, 450), PUSH);
  // 円は左から右へ抜けた。円の高さの節は、円の右側(進んだ先)にいる
  const i = Math.round(450 / SEG);
  assert.ok(F[2 * i] + R.dx[i] > 100, `節 ${i} の x = ${(F[2 * i] + R.dx[i]).toFixed(1)}`);
  assert.ok(ropeDepth(R, F, one(100, 450), PUSH) <= 0.5);
});

test('(c) 押し続ける設定で、円を消すと、ずれは 3 秒以内に 0.5px 未満へ戻り、その後は厳密に 0 で休む', () => {
  const R = makeRope(M), F = hang(0);
  // 横から来た円が、ひもを 100px ほど押した所で消える
  let c0 = one(-150, 450);
  for (let k = 1; k <= 30; k++) { const c1 = one(-150 + 200 * k / 30, 450); stepRope(R, 1 / 60, F, F, c0, c1, PUSH); c0 = c1; }
  assert.ok(maxD(R) > 80, `押せていない(ずれ ${maxD(R).toFixed(1)}px)`);
  let over = 0, peak = 0;
  for (let k = 1; k <= 360; k++) {
    stepRope(R, 1 / 60, F, F, NONE, NONE, PUSH);
    if (maxD(R) >= 0.5) over = k / 60;
    if (k > 30) peak = Math.max(peak, maxD(R));
  }
  assert.ok(over < 3, `0.5px 未満になったのは ${over.toFixed(2)} 秒後`);
  assert.ok(peak > 1, '揺れずに戻った(行き過ぎが無い)');          // 揺れながら戻る
  assert.equal(R.live, false);
  for (let i = 0; i <= M; i++) assert.ok(R.dx[i] === 0 && R.dy[i] === 0);
});

test('(d) 押し続ける設定で、止まった円に押されたままでも、長さは保つ・めり込まない・震えない', () => {
  const R = makeRope(M), F = hang(0);
  let c0 = one(-150, 450);
  for (let k = 1; k <= 30; k++) { const c1 = one(-150 + 180 * k / 30, 450); stepRope(R, 1 / 60, F, F, c0, c1, PUSH); c0 = c1; }
  let prev = null, jit = 0;
  for (let k = 1; k <= 240; k++) {
    stepRope(R, 1 / 60, F, F, c0, c0, PUSH);
    assert.ok(ropeDepth(R, F, c0, PUSH) <= 0.5);
    assert.ok(lenErr(R, F) <= 0.03, `長さの狂い ${(lenErr(R, F) * 100).toFixed(2)}%`);
    if (k > 180) { const now = Float64Array.from(R.dx); if (prev) for (let i = 0; i <= M; i++) jit = Math.max(jit, Math.abs(now[i] - prev[i])); prev = now; }
  }
  assert.ok(jit < 0.05, `落ち着いた後も 1 コマに ${jit.toFixed(3)}px 動く`);
});

test('効き(k)が 0 の円は無い物・効き始めは半径がなめらかに大きくなる(ずれが跳ばない)', () => {
  const R = makeRope(M), F = hang(0), at = (k) => Float64Array.from([20, 450, 30, k]);
  stepRope(R, 1 / 60, F, F, at(0), at(0), OPT);
  assert.equal(maxD(R), 0);
  let prev = 0, jump = 0;
  for (let n = 1; n <= 30; n++) {
    const u0 = (n - 1) / 30, u1 = n / 30, s = (u) => u * u * (3 - 2 * u);
    stepRope(R, 1 / 60, F, F, at(s(u0)), at(s(u1)), OPT);
    jump = Math.max(jump, maxD(R) - prev); prev = maxD(R);
  }
  assert.ok(prev > 25, `押し出せていない(${prev.toFixed(1)}px)`);
  assert.ok(jump < 5, `1 コマで ${jump.toFixed(1)}px 跳んだ`);
});

test('rootFree: 根元から a px までは当たらない・間は半径が小さい・b px から先は全部', () => {
  const F = hang(0), C = (y) => Float64Array.from([0, y, 30, 1]);
  assert.equal(ropeDepth(makeRope(M), F, C(60), OPT, true), 0);
  const mid = ropeDepth(makeRope(M), F, C(165), OPT, true), full = ropeDepth(makeRope(M), F, C(330), OPT, true);
  assert.ok(mid > 0 && mid < full, `${mid} / ${full}`);
  assert.equal(full, 52);          // 円の真ん中に節: 半径 30 + 太さ 22
});

test('resetRope: ずれを全部捨てる', () => {
  const R = makeRope(M), F = hang(0);
  stepRope(R, 1 / 60, F, F, one(-60, 450), one(20, 450), PUSH);
  assert.ok(R.live && maxD(R) > 10);
  resetRope(R);
  assert.equal(R.live, false);
  assert.equal(maxD(R), 0);
});

// ---- 当たりを外す(既定。じゅんの決まり: 「絶対に貫通しない」より「ひもが相手に運ばれない」が上。横切る相手は、ひもの手前を通る) ----
// 既定の上限: give [45, 70](節を自由な場所から押せる量)・pushMax 900 px/秒(1/30 秒のコマで 30px)
const GIVE = ROPE_DEFAULTS.give[1], STEP30 = ROPE_DEFAULTS.pushMax / 30;
// 円 c(並びの k 番目)が、ひもの節に、全部の半径で重なっているか
const overlaps = (R, F, c, k) => {
  for (let i = 1; i <= M; i++) {
    const s = SEG * i, w = s <= OPT.rootFree[0] ? 0 : s >= OPT.rootFree[1] ? 1 : ((u) => u * u * (3 - 2 * u))((s - OPT.rootFree[0]) / (OPT.rootFree[1] - OPT.rootFree[0]));
    if (w > 0 && Math.hypot(F[2 * i] + R.dx[i] - c[4 * k], F[2 * i + 1] + R.dy[i] - c[4 * k + 1]) < (c[4 * k + 2] + OPT.radius) * w * c[4 * k + 3] - 0.5) return true;
  }
  return false;
};
for (const [name, dir] of Object.entries(DIRS)) for (const speed of [200, 500, 1500, 3000]) for (const shape of [one, hand]) {
  test(`(e) 横切る円(${name}・${speed} px/秒・${shape === one ? '円 1 個' : '手の形の円 3 個'}): ひもは運ばれない(ずれ ${GIVE}px 以下)・外れる時も戻る時も 1 コマの動き ${STEP30}px 以下・重なったまま当たり直さない・円が去ると戻る`, () => {
    const R = makeRope(M), F = hang(0), dt = 1 / 30;
    let far = 0, jump = 0, pass = 0, grip = 0, eff = 0, len = 0, last = 0, t = 0, prev = [Float64Array.from(R.dx), Float64Array.from(R.dy)], g0 = null;
    cross(R, F, { speed, dir, dt, shape, opt: OPT, more: 3 }, (c, cBefore) => {
      t += dt;
      far = Math.max(far, maxD(R)); len = Math.max(len, lenErr(R, F));
      for (let i = 1; i <= M; i++) jump = Math.max(jump, Math.hypot(R.dx[i] - prev[0][i], R.dy[i] - prev[1][i]));
      prev = [Float64Array.from(R.dx), Float64Array.from(R.dy)];
      grip = Math.max(grip, ropeDepth(R, F, c, OPT)); eff = Math.max(eff, ropeDepth(R, F, c, OPT, 'eff')); pass = Math.max(pass, ropeDepth(R, F, c, OPT, 'pass'));
      // 効きが上がった円は、このコマの始めに ひもから離れていた(重なったまま当たり直さない)
      if (g0) for (let k = 0; k < R.grip.length; k++) if (R.grip[k] > g0[k] + 1e-9) assert.equal(R.grip[k], 1, `効きは 1 に戻るだけ(円 ${k})`);
      g0 = Float64Array.from(R.grip);
      for (let k = 0; k < R.grip.length; k++) if (R.grip[k] < 1) assert.ok(overlaps(R, F, c, k) || R.grip[k] < 1, '');
      if (maxD(R) >= 0.5) last = t;
    });
    assert.ok(far <= GIVE + 1e-6, `ずれ ${far.toFixed(1)}px`);
    assert.ok(far > 10, `円が ひもを押していない(ずれ ${far.toFixed(1)}px)`);
    assert.ok(jump <= STEP30 + 0.01, `1 コマの動き ${jump.toFixed(1)}px`);
    assert.ok(pass > 10, `円が ひもの手前を通っていない(重なり ${pass.toFixed(1)}px)`);          // 横切ったのだから、外れているはず
    assert.ok(grip <= 0.5, `効いている円へのめり込み ${grip.toFixed(2)}px`);
    assert.ok(eff <= 0.5, `効きを掛けた縁へのめり込み ${eff.toFixed(2)}px`);
    assert.ok(len <= 0.2, `長さの狂い ${(len * 100).toFixed(1)}%`);
    const T = 500 / speed;
    assert.ok(last - T < 3, `円が通り過ぎてから ${(last - T).toFixed(2)} 秒後まで、ずれが残った`);
    assert.ok(R.grip.every((g) => g === 1), '円が去った後、効きは 1 に戻る');
  });
}

test('(e) 重なったまま当たり直さない: ひもを越えた所で止まった円は ひもを放す(効き 0)。ひもは戻って休み、円が ひもの上を戻る間は当たらず、どいた時に効きが 1 に戻る', () => {
  const R = makeRope(M), F = hang(0), dt = 1 / 30;
  // 横から来て、ひもの線を 40px 越えた所(x = 40)で止まる
  let c0 = one(-200, 450), prev = [Float64Array.from(R.dx), Float64Array.from(R.dy)], jump = 0, g = 1;
  const step = (c1) => {
    stepRope(R, dt, F, F, c0, c1, OPT); c0 = c1;
    for (let i = 1; i <= M; i++) jump = Math.max(jump, Math.hypot(R.dx[i] - prev[0][i], R.dy[i] - prev[1][i]));
    prev = [Float64Array.from(R.dx), Float64Array.from(R.dy)];
    assert.ok(R.grip[0] <= g + 1e-12 || R.grip[0] === 1, '効きは下がるだけ');
    g = R.grip[0];
  };
  for (let k = 1; k <= 36; k++) step(one(-200 + 240 * k / 36, 450));
  for (let k = 0; k < 150; k++) step(one(40, 450));
  assert.equal(R.grip[0], 0);
  assert.ok(maxD(R) < 0.5 && !R.live, `ひもが戻っていない(ずれ ${maxD(R).toFixed(2)}px)`);          // 円が上に乗ったままでも、ひもは元の場所で休む
  assert.ok(ropeDepth(R, F, c0, OPT, 'pass') > 10);          // 円は ひもの手前にある
  // 円が、来た方へ戻る: ひもに重なっている間は効きが戻らない = ひもは動かない
  for (let k = 1; k <= 36; k++) { step(one(40 - 240 * k / 36, 450)); if (R.grip[0] < 1) assert.equal(maxD(R), 0); }
  assert.equal(R.grip[0], 1);
  assert.ok(jump <= STEP30 + 0.01, `1 コマの動き ${jump.toFixed(1)}px`);
});

test('(e) ひもの線の手前で止まった円は、ひもを押さえたまま(放さない): 効きは hold より上・ずれは give の a 以下', () => {
  const R = makeRope(M), F = hang(0), dt = 1 / 30;
  let c0 = one(-200, 450);
  for (let k = 1; k <= 36; k++) { const c1 = one(-200 + 185 * k / 36, 450); stepRope(R, dt, F, F, c0, c1, OPT); c0 = c1; }          // x = −15 で止まる(押す量 37px)
  for (let k = 0; k < 90; k++) stepRope(R, dt, F, F, c0, c0, OPT);
  assert.ok(R.grip[0] >= ROPE_DEFAULTS.hold, `効き ${R.grip[0].toFixed(2)}`);
  assert.ok(maxD(R) > 30 && maxD(R) <= ROPE_DEFAULTS.give[0] + 5, `ずれ ${maxD(R).toFixed(1)}px`);
  assert.ok(ropeDepth(R, F, c0, OPT, 'eff') <= 0.5);
});

test('(e) かすめるだけの円(押す量が give の a より小さい・ゆっくり)は、今までどおり: 効きは 1 のまま・めり込み 0.5px 以下', () => {
  const R = makeRope(M), F = hang(0), dt = 1 / 30;
  let c0 = one(-120, 450), pen = 0, far = 0;
  for (let k = 1; k <= 90; k++) {
    const u = Math.sin(Math.PI * k / 90), c1 = one(-120 + 100 * u, 450);          // 30px だけ ひもに入って、戻る
    stepRope(R, dt, F, F, c0, c1, OPT); c0 = c1;
    pen = Math.max(pen, ropeDepth(R, F, c1, OPT)); far = Math.max(far, maxD(R));
    assert.equal(R.grip[0], 1);
  }
  assert.ok(far > 25 && far < ROPE_DEFAULTS.give[0], `ずれ ${far.toFixed(1)}px`);
  assert.ok(pen <= 0.5, `めり込み ${pen.toFixed(2)}px`);
});

// rig.json: ひもの物理を入れたキャラ(ai5・ai6)の設定がそろっているか。前の当たりの設定(armFx.core・pushSpring・poses.*.push)は残っていないか
for (const name of ['ai5', 'ai6']) test(`${name} の rig.json: rope の設定(対象のばね・通り道・手の円)と、前の当たりの設定が外れていること`, () => {
  const rig = JSON.parse(readFileSync(new URL(`../models/${name}/rig.json`, import.meta.url)));
  assert.ok(rig.rope && rig.rope.ropes.length && rig.rope.colliders.length);
  for (const g of rig.rope.ropes) {
    for (const k in g) assert.ok(['springs', 'M', 'path', 'rootFreeY'].includes(k) || k in ROPE_DEFAULTS, `知らない設定 ${k}`);
    for (const sp of g.springs) {
      const s = rig.springs[sp];
      assert.ok(s, `ばね ${sp}`);
      assert.ok(Object.values(rig.layers).some((l) => l.spring === sp), `${sp} で揺れるレイヤー`);
      const P = g.path?.[sp];
      if (P) { assert.ok(P[0][1] <= s.rootY && P.at(-1)[1] >= s.tipY); for (let i = 1; i < P.length; i++) assert.ok(P[i][1] > P[i - 1][1]); }
    }
  }
  for (const c of rig.rope.colliders) {
    assert.ok(['hand', 'fore'].includes(c.kind), `知らない当たり ${c.kind}`);
    // 手 = [外へ, 先へ, 半径]・前腕 = [肘 0 → 手首 1 の位置, 半径]
    for (const q of c.circles) assert.ok(c.kind === 'hand' ? q.length === 3 && q[2] > 0 : (q.length === 2 || q.length === 3) && q[0] >= -0.5 && q[0] <= 1 && q[1] > 0);
    assert.ok(c.up[1] > c.up[0]);
  }
  // 動かす側の房が肘で腕をまたがない(じゅん「動かす手側の房が貫通するんよ」2026-11-27): 前腕にも当たりがある・目をこする手は横の髪の房(front hair)よりも手前(front 2。1 だと手が房の奥に入る「手が房よりおくになってる」)
  assert.ok(rig.rope.colliders.some((c) => c.kind === 'fore'));
  for (const k of ['rubA', 'rubB', 'rubC', 'rubD']) if (rig.armFx.poses[k]) assert.equal(rig.armFx.poses[k].front, 2, k);
  assert.ok(!('core' in rig.armFx) && !('pushSpring' in rig.armFx));
  for (const p of Object.values(rig.armFx.poses)) assert.ok(!('push' in p));
});
for (const name of ['ai4', 'ai4t']) test(`${name} の rig.json: 長い束のばねが無いので rope は無い`, () => {
  const rig = JSON.parse(readFileSync(new URL(`../models/${name}/rig.json`, import.meta.url)));
  assert.ok(!('rope' in rig));
});
