import { test } from 'node:test';
import assert from 'node:assert/strict';
import { armPoint, handAlpha } from '../runtime/arms.js';
const J = { side: 'r', shoulder: [300, 470], elbow: [270, 700], wrist: [260, 900] };
const near = (a, b) => assert.ok(Math.hypot(a[0] - b[0], a[1] - b[1]) < 1e-6, `${a} vs ${b}`);
test('角度 0 なら動かない', () => {
  for (const seg of ['upper', 'fore', 'hand']) near(armPoint(280, 600, seg, J, { shoulder: 0, elbow: 0, wrist: 0 }, [0, 0]), [280, 600]);
});
test('肩を 90 度で肘は肩のまわりを回る(右腕は外 = 画面の左へ)', () => {
  const p = armPoint(270, 700, 'fore', J, { shoulder: 90, elbow: 0, wrist: 0 }, [0, 0]);
  near(p, [300 - 230, 470 - 30]);
});
test('肘を曲げても上腕は動かない', () => near(armPoint(290, 560, 'upper', J, { shoulder: 0, elbow: 120, wrist: 0 }, [0, 0]), [290, 560]));
test('左腕は鏡の向き', () => {
  const L = { ...J, side: 'l', shoulder: [660, 470], elbow: [690, 700] };
  const p = armPoint(690, 700, 'fore', L, { shoulder: 90, elbow: 0, wrist: 0 }, [0, 0]);
  near(p, [660 + 230, 470 - 30]);
});
test('手は 手首 → 肘 → 肩 の順に回る(肘 90 度 + 手首 90 度で、手首の先の点は肘から見て真上へ)', () => {
  // 手首 (260,900) の 50 下の点。手首を 90 → 手首の左 50。肘 (270,700) を 90 → 肘から見て (−200,−10) の手首の、さらに上へ 50
  const p = armPoint(260, 950, 'hand', J, { shoulder: 0, elbow: 90, wrist: 90 }, [0, 0]);
  near(p, [270 - 200, 700 - 10 - 50]);
});
test('手の不透明度の合計はいつも 1(下ろした手 0・開いた手 +1・ピース −1)', () => {
  for (let v = -1; v <= 1; v += 0.05) {
    const s = handAlpha(v, 'rest') + handAlpha(v, 'open') + handAlpha(v, 'peace');
    assert.ok(Math.abs(s - 1) < 1e-9);
  }
  assert.deepEqual(['rest', 'open', 'peace'].map((h) => handAlpha(0, h)), [1, 0, 0]);
  assert.deepEqual(['rest', 'open', 'peace'].map((h) => handAlpha(1, h)), [0, 1, 0]);
  assert.deepEqual(['rest', 'open', 'peace'].map((h) => handAlpha(-1, h)), [0, 0, 1]);
});
test('下ろした手からピースへ行く途中で、開いた手は出ない', () => {
  for (let v = 0; v >= -1; v -= 0.05) assert.equal(handAlpha(v, 'open'), 0);
});
test('前腕の縮み(short): 前腕は肘から手首の向きにだけ縮み、手は形を変えずに手首について行く', () => {
  const A = { shoulder: 0, elbow: 0, wrist: 0, short: 0.5 };
  // 手首の点: 前腕の層でも手の層でも、肘と手首のちょうど真ん中へ
  near(armPoint(260, 900, 'fore', J, A, [0, 0]), [265, 800]);
  near(armPoint(260, 900, 'hand', J, A, [0, 0]), [265, 800]);
  // 手の中の 2 点の間隔は変わらない(手は縮まない)
  const a = armPoint(250, 950, 'hand', J, A, [0, 0]).slice(), b = armPoint(270, 990, 'hand', J, A, [0, 0]).slice();
  assert.ok(Math.abs(Math.hypot(a[0] - b[0], a[1] - b[1]) - Math.hypot(20, 40)) < 1e-6);
  // 肘の点と上腕は動かない
  near(armPoint(270, 700, 'fore', J, A, [0, 0]), [270, 700]);
  near(armPoint(290, 560, 'upper', J, A, [0, 0]), [290, 560]);
});
test('short を書かなければ縮まない', () => near(armPoint(260, 900, 'fore', J, { shoulder: 0, elbow: 0, wrist: 0 }, [0, 0]), [260, 900]));
test('縮みと手首の回転を一緒に入れても、手は手首のまわりを回る', () => {
  // (260,950) = 手首の 50 下。手首 90 度 → 手首の左 50 = (210,900)。そこから前腕の縮み 0.5 の分(+5,−100)だけ動く
  near(armPoint(260, 950, 'hand', J, { shoulder: 0, elbow: 0, wrist: 90, short: 0.5 }, [0, 0]), [215, 800]);
});
