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

// ---- 袖の形(shape): 肩の角度ごとに、腕の軸に直角な向きの 下の縁・上の縁 を見本の形に合わせる
import { shapeWarp } from '../runtime/arms.js';
// 軸 = 肩 (300,400) → (300,1000)(真下。長さ 600)。右腕なので 直角の向き n = 画面の左が +
const SH = {
  side: 'r', shoulder: [300, 400], elbow: [300, 700], wrist: [300, 1000],
  shape: {
    axis: [300, 1000], t: [0, 0.5, 1], rest: { lo: [-50, -50, -50], hi: [50, 50, 50] },
    keys: [{ angle: 90, lo: [-80, -80, -80], hi: [60, 60, 60] }], fade: { root: [-0.1, 0.05], tip: [0.85, 0.97] },
  },
};
test('角度 0 では形を変えない', () => near(shapeWarp(270, 700, SH, 0, [0, 0]), [270, 700]));
test('形の無い腕(shape なし)は変えない', () => near(shapeWarp(270, 700, J, 90, [0, 0]), [270, 700]));
test('見本の角度では、縁が見本の縁へ行く(腕の真ん中 t = 0.5)', () => {
  near(shapeWarp(350, 700, SH, 90, [0, 0]), [380, 700]);     // 下の縁(n = −50 = 画面の右 50)→ −80
  near(shapeWarp(250, 700, SH, 90, [0, 0]), [240, 700]);     // 上の縁(n = +50 = 画面の左 50)→ +60
  near(shapeWarp(300, 700, SH, 90, [0, 0]), [310, 700]);     // 軸の上の点は、縁の間の同じ割合の所へ(−80〜60 の真ん中 = −10)
});
test('角度の途中は、下ろした形と見本の形の間', () => near(shapeWarp(350, 700, SH, 45, [0, 0]), [365, 700]));
test('見本より大きい角度は、いちばん大きい見本の形のまま', () => near(shapeWarp(350, 700, SH, 150, [0, 0]), [380, 700]));
test('手首の近く(tip の終わりより先)と、肩より根元側(root の始まりより手前)は変えない', () => {
  near(shapeWarp(350, 990, SH, 90, [0, 0]), [350, 990]);
  near(shapeWarp(350, 330, SH, 90, [0, 0]), [350, 330]);
});
test('軸に沿った位置(t)は変えない(直角の向きにだけ動かす)', () => {
  const p = shapeWarp(340, 640, SH, 90, [0, 0]);
  assert.ok(Math.abs(p[1] - 640) < 1e-6);
});
test('左腕は外側が画面の右(鏡の向き)', () => {
  const L = { ...SH, side: 'l' };
  near(shapeWarp(250, 700, L, 90, [0, 0]), [220, 700]);      // 左腕の下の縁(内側 = 画面の左 50)→ 80
});

// ---- 脇の布(web): 腕を上げると、胴の横の線が外へ引かれる
import { webShift } from '../runtime/arms.js';
const WB = { side: 'r', web: { y: [600, 800], edge: [300, 320], width: 40, keys: [{ angle: 90, d: [0, 0] }, { angle: 170, d: [40, 20] }] } };
test('脇の布: 角度 0・web なしは動かない', () => {
  assert.equal(webShift(300, 600, WB, 0), 0);
  assert.equal(webShift(300, 600, J, 170), 0);
});
test('脇の布: 見本の角度で、胴の縁の点は見本の縁まで外へ(右腕 = 画面の左へ)', () => {
  assert.equal(webShift(300, 600, WB, 170), -40);
  assert.equal(webShift(320, 800, WB, 170), -20);
  assert.equal(webShift(310, 700, WB, 170), -30);          // 行の間は、縁も量もつなぐ
});
test('脇の布: 縁から width だけ内側で 0 になる(その間はなめらかに減る)・縁より外は縁と同じ量', () => {
  assert.equal(webShift(340, 600, WB, 170), 0);
  assert.equal(webShift(400, 600, WB, 170), 0);
  assert.equal(webShift(320, 600, WB, 170), -20);
  assert.equal(webShift(290, 600, WB, 170), -40);
});
test('脇の布: 角度の途中は見本の間・行の範囲の外は動かない', () => {
  assert.equal(webShift(300, 600, WB, 130), -20);
  assert.equal(webShift(300, 500, WB, 170), 0);
  assert.equal(webShift(300, 900, WB, 170), 0);
});
test('脇の布: 左腕は画面の右へ', () => {
  const L = { side: 'l', web: { y: [600, 800], edge: [660, 640], width: 40, keys: [{ angle: 170, d: [40, 20] }] } };
  assert.equal(webShift(660, 600, L, 170), 40);
  assert.equal(webShift(640, 600, L, 170), 20);
  assert.equal(webShift(620, 600, L, 170), 0);
});

// ---- 1 枚の袖(seg 'sleeve'): 上腕と前腕を分けず、肩と肘のまわりで回る量を少しずつ変えて、なめらかに曲げる(継ぎ目を作らない)
const SL = { side: 'r', shoulder: [300, 400], elbow: [300, 700], wrist: [300, 1000], blend: { shoulder: 50, elbow: 60 } };
const A0 = { shoulder: 0, elbow: 0, wrist: 0 };
test('袖: 角度 0 なら動かない', () => near(armPoint(280, 650, 'sleeve', SL, A0, [0, 0]), [280, 650]));
test('袖: 肘から blend より先(手首側)は、固い前腕と同じ所へ行く(手とつながる)', () => {
  const ang = { shoulder: 30, elbow: 120, wrist: 0 };
  for (const q of [[300, 770], [270, 900], [330, 1000]]) near(armPoint(q[0], q[1], 'sleeve', SL, ang, [0, 0]), armPoint(q[0], q[1], 'fore', SL, ang, [0, 0]));
});
test('袖: 肩と肘の間(どちらの blend にも入らない所)は、固い上腕と同じ', () => {
  const ang = { shoulder: 70, elbow: 120, wrist: 0 };
  for (const q of [[300, 500], [270, 600]]) near(armPoint(q[0], q[1], 'sleeve', SL, ang, [0, 0]), armPoint(q[0], q[1], 'upper', SL, ang, [0, 0]));
});
test('袖: 肩より付け根側(blend より手前)は動かない = 胴にくっついたまま', () => {
  near(armPoint(300, 340, 'sleeve', SL, { shoulder: 150, elbow: 0, wrist: 0 }, [0, 0]), [300, 340]);
  near(armPoint(260, 345, 'sleeve', SL, { shoulder: 150, elbow: 90, wrist: 0 }, [0, 0]), [260, 345]);
});
test('袖: 肘の点・肩の点そのものは、その関節を回しても動かない', () => {
  near(armPoint(300, 700, 'sleeve', SL, { shoulder: 0, elbow: 140, wrist: 0 }, [0, 0]), [300, 700]);
  near(armPoint(300, 400, 'sleeve', SL, { shoulder: 140, elbow: 0, wrist: 0 }, [0, 0]), [300, 400]);
});
test('袖: 肘を曲げても、肘からの距離は変わらない(布が縮まない)', () => {
  for (const q of [[250, 680], [345, 725], [300, 755]]) {
    const o = armPoint(q[0], q[1], 'sleeve', SL, { shoulder: 0, elbow: 130, wrist: 0 }, [0, 0]);
    assert.ok(Math.abs(Math.hypot(o[0] - 300, o[1] - 700) - Math.hypot(q[0] - 300, q[1] - 700)) < 1e-6);
  }
});
test('袖: 継ぎ目が無い(腕に沿って 1px 動いた点は、曲げた後も 6px より離れない。blend の縁でも)', () => {
  const ang = { shoulder: 110, elbow: 140, wrist: 0, short: 0.5 };
  for (const x of [250, 300, 350]) {
    let prev = armPoint(x, 330, 'sleeve', SL, ang, [0, 0]).slice();
    for (let y = 331; y <= 1000; y++) {
      const o = armPoint(x, y, 'sleeve', SL, ang, [0, 0]);
      assert.ok(Math.hypot(o[0] - prev[0], o[1] - prev[1]) < 6, `x=${x} y=${y} で ${Math.hypot(o[0] - prev[0], o[1] - prev[1]).toFixed(1)}px 跳んだ`);
      prev = o.slice();
    }
  }
});
test('袖: 前腕の縮み(short)は肘から先だけ・手首の点は手と同じ所へ', () => {
  const ang = { shoulder: 20, elbow: 100, wrist: 0, short: 0.5 };
  near(armPoint(300, 1000, 'sleeve', SL, ang, [0, 0]), armPoint(300, 1000, 'hand', SL, ang, [0, 0]));
  near(armPoint(300, 500, 'sleeve', SL, ang, [0, 0]), armPoint(300, 500, 'upper', SL, ang, [0, 0]));
});
test('袖の形: 縁より外へ離れた点(袖の付け根の下敷きなど)は、離れるほど動かさない(30px 先で 0)', () => {
  // 下の縁 n = −50 は −80 へ(30 動く)。縁から 15 外(n = −65)は半分の 15、30 以上外(n = −80・−150)は動かない
  near(shapeWarp(365, 700, SH, 90, [0, 0]), [380, 700]);
  near(shapeWarp(380, 700, SH, 90, [0, 0]), [380, 700]);
  near(shapeWarp(450, 700, SH, 90, [0, 0]), [450, 700]);
  // 上の縁 n = +50 は +60 へ。30 以上外(n = +90)は動かない
  near(shapeWarp(210, 700, SH, 90, [0, 0]), [210, 700]);
});

// ---- 上腕の縮み(lift)と、肘の角度に応じた自動の縮み(J.bend)
test('上腕の縮み(lift): 肘の点は肩へ寄り、肘から先(前腕・手)は形を変えずについて行く。肩の点と付け根側は動かない', () => {
  const A = { shoulder: 0, elbow: 0, wrist: 0, lift: 0.5 };
  near(armPoint(300, 700, 'sleeve', SL, A, [0, 0]), [300, 550]);       // 肘 → 肩と肘の真ん中
  near(armPoint(300, 1000, 'sleeve', SL, A, [0, 0]), [300, 850]);      // 手首は 150 上へ(前腕の長さはそのまま)
  near(armPoint(300, 1000, 'hand', SL, A, [0, 0]), [300, 850]);
  near(armPoint(300, 400, 'sleeve', SL, A, [0, 0]), [300, 400]);
  near(armPoint(300, 340, 'sleeve', SL, A, [0, 0]), [300, 340]);
  near(armPoint(300, 550, 'sleeve', SL, A, [0, 0]), [300, 475]);       // 上腕の真ん中は半分だけ
});
test('自動の縮み(J.bend): 肘の角度に応じて、前腕と上腕の縮みが足される(手で入れた short / lift に足す)', () => {
  const JB = { ...SL, bend: { angle: [0, 90, 150], short: [0, 0.5, 0], lift: [0, 0, 0.3] } };
  const same = (a, b) => near(a.slice(), b);
  same(armPoint(300, 1000, 'sleeve', JB, { shoulder: 0, elbow: 90, wrist: 0 }, [0, 0]), armPoint(300, 1000, 'sleeve', SL, { shoulder: 0, elbow: 90, wrist: 0, short: 0.5 }, [0, 0]));
  same(armPoint(300, 1000, 'hand', JB, { shoulder: 0, elbow: 150, wrist: 0 }, [0, 0]), armPoint(300, 1000, 'hand', SL, { shoulder: 0, elbow: 150, wrist: 0, lift: 0.3 }, [0, 0]));
  same(armPoint(300, 1000, 'sleeve', JB, { shoulder: 0, elbow: 45, wrist: 0 }, [0, 0]), armPoint(300, 1000, 'sleeve', SL, { shoulder: 0, elbow: 45, wrist: 0, short: 0.25 }, [0, 0]));
  same(armPoint(300, 1000, 'sleeve', JB, { shoulder: 0, elbow: 0, wrist: 0 }, [0, 0]), [300, 1000]);
});

// ---- 付け根の線(J.seam): 袖と胴の境の線。回る量は「線から袖の側へどれだけ入ったか」で決める(線の上と胴の側は動かない)
const SM = { side: 'r', shoulder: [300, 500], elbow: [300, 800], wrist: [300, 1100], blend: { shoulder: 60, elbow: 30 }, seam: [[250, 560], [320, 660], [320, 800]] };
test('付け根の線: 線の上の点・胴の側の点は、肩を回しても動かない', () => {
  const A = { shoulder: 120, elbow: 0, wrist: 0 };
  near(armPoint(285, 610, 'sleeve', SM, A, [0, 0]), [285, 610]);        // 線の上(1 つ目の区間の真ん中)
  near(armPoint(320, 730, 'sleeve', SM, A, [0, 0]), [320, 730]);        // 線の上(2 つ目の区間)
  near(armPoint(360, 620, 'sleeve', SM, A, [0, 0]), [360, 620]);        // 胴の側
  near(armPoint(300, 540, 'sleeve', SM, A, [0, 0]), [300, 540]);        // 線の始まりより上の肩(胴の側)
});
test('付け根の線: 線から blend より深く袖の側へ入った点は、固い上腕と同じ所へ', () => {
  const A = { shoulder: 80, elbow: 0, wrist: 0 };
  for (const q of [[230, 760], [200, 700], [240, 800]]) near(armPoint(q[0], q[1], 'sleeve', SM, A, [0, 0]), armPoint(q[0], q[1], 'upper', SM, A, [0, 0]));
});
test('付け根の線: 線から袖の側へ入るほど、なめらかに大きく回る(継ぎ目なし)', () => {
  const A = { shoulder: 100, elbow: 0, wrist: 0 };
  let prev = armPoint(340, 730, 'sleeve', SM, A, [0, 0]).slice(), moved = 0;
  for (let x = 339; x >= 200; x--) {
    const o = armPoint(x, 730, 'sleeve', SM, A, [0, 0]);
    assert.ok(Math.hypot(o[0] - prev[0], o[1] - prev[1]) < 12, `x=${x}`);   // 隣の点と 12px より離れない(100 度回すと、付け根の帯の布は伸びる)
    const m = Math.hypot(o[0] - x, o[1] - 730);
    assert.ok(m >= moved - 1e-6 || x > 320, `x=${x} で動きが戻った`); moved = Math.max(moved, m);
    prev = o.slice();
  }
});
test('付け根の線: 左腕は線の右が袖', () => {
  const L = { ...SM, side: 'l', shoulder: [660, 500], elbow: [660, 800], wrist: [660, 1100], seam: [[710, 560], [640, 660], [640, 800]] };
  near(armPoint(600, 620, 'sleeve', L, { shoulder: 120, elbow: 0, wrist: 0 }, [0, 0]), [600, 620]);
  const o = armPoint(760, 760, 'sleeve', L, { shoulder: 80, elbow: 0, wrist: 0 }, [0, 0]);
  near(o, armPoint(760, 760, 'upper', L, { shoulder: 80, elbow: 0, wrist: 0 }, [0, 0]));
});

// ---- 素肌の腕(seg 'limb')と、その上にかぶる袖(seg 'cloth')
const LB = { side: 'r', shoulder: [300, 500], elbow: [300, 800], wrist: [300, 1100], blend: { shoulder: 60, elbow: 30 }, seam: [[320, 460], [320, 660]] };
test('素肌の腕(limb): 肩では全部回る(付け根の線に関係なく、固い上腕と同じ)・肘はなめらかに曲がる', () => {
  const A = { shoulder: 70, elbow: 0, wrist: 0 };
  for (const q of [[300, 520], [310, 470], [290, 700]]) near(armPoint(q[0], q[1], 'limb', LB, A, [0, 0]), armPoint(q[0], q[1], 'upper', LB, A, [0, 0]));
  const B = { shoulder: 0, elbow: 120, wrist: 0 };
  near(armPoint(300, 900, 'limb', LB, B, [0, 0]), armPoint(300, 900, 'fore', LB, B, [0, 0]));
  near(armPoint(300, 700, 'limb', LB, B, [0, 0]), [300, 700]);
});
test('袖(cloth): 肘を曲げても動かない・肩は付け根の線から入った深さで回る', () => {
  near(armPoint(280, 790, 'cloth', LB, { shoulder: 0, elbow: 140, wrist: 0 }, [0, 0]), [280, 790]);
  near(armPoint(320, 600, 'cloth', LB, { shoulder: 90, elbow: 0, wrist: 0 }, [0, 0]), [320, 600]);
  near(armPoint(240, 700, 'cloth', LB, { shoulder: 90, elbow: 0, wrist: 0 }, [0, 0]), armPoint(240, 700, 'upper', LB, { shoulder: 90, elbow: 0, wrist: 0 }, [0, 0]));
});
test('袖の形(cloth + shape): 長さ len で軸に沿って縮む・縁は見本の縁へ。付け根の線の上では動かない', () => {
  const JS = { ...LB, shape: { axis: [300, 800], t: [0, 1], rest: { lo: [-50, -50], hi: [50, 50] }, keys: [{ angle: 90, len: 0.5, lo: [-30, -30], hi: [40, 40] }] } };
  const A0 = { shoulder: 0, elbow: 0, wrist: 0 };
  // 角度 0 なら変わらない
  near(armPoint(250, 800, 'cloth', JS, A0, [0, 0]), [250, 800]);
  // 90 度: 回す前の形で見ると、袖の先 (t = 1) は半分の長さへ・下の縁 −50 → −30。回した後 = 固い上腕で (その点) を回した所
  const want = armPoint(300 + 30, 500 + 150, 'upper', LB, { shoulder: 90, elbow: 0, wrist: 0 }, [0, 0]).slice();
  // 袖の下の縁の点: 右腕は 外側 n が画面の左 = +。下の縁 lo = −50 は画面の右 (x = 350)
  near(armPoint(350, 800, 'cloth', JS, { shoulder: 90, elbow: 0, wrist: 0 }, [0, 0]), want);
  // 付け根の線の上は動かない
  near(armPoint(320, 560, 'cloth', JS, { shoulder: 90, elbow: 0, wrist: 0 }, [0, 0]), [320, 560]);
});
test('付け根の線: 脇(線の下の端)より下は、blend.pit px で全部回る(脇の下の袖が扇のように広がらない)', () => {
  const P = { ...LB, blend: { shoulder: 60, elbow: 30, pit: 12 } };
  const A = { shoulder: 120, elbow: 0, wrist: 0 };
  near(armPoint(315, 680, 'cloth', P, A, [0, 0]), armPoint(315, 680, 'upper', P, A, [0, 0]));     // 脇の点 (320,660) から 20px 下 = もう全部回る
  const o = armPoint(315, 680, 'cloth', LB, A, [0, 0]), u = armPoint(315, 680, 'upper', LB, A, [0, 0]);
  assert.ok(Math.hypot(o[0] - u[0], o[1] - u[1]) > 20, 'pit が無ければ、まだ途中');
});

// ---- 肩の扇(blend.fan)・袖の形の細かい縁(shape.rest.fine)・縁の延ばし(shape.edge)。F39 じゅんの赤丸(脇の段差・肩の上のギザギザ)
import { fanWeight } from '../runtime/arms.js';
const JF = { side: 'r', shoulder: [300, 500], elbow: [300, 800], wrist: [300, 1100], blend: { shoulder: 50, elbow: 78, fan: { full: [-90, 125], rise: 25 } } };
const fdir = (deg, r = 100) => { const a = deg * Math.PI / 180; return [-Math.sin(a) * r, Math.cos(a) * r]; };      // 腕の軸(真下)から、体の外(右腕 = 画面の左)へ deg 度の向き
test('肩の扇: 腕の向き・袖の上の縁の側は全部回る。胴の中(内側の真横より奥)はほとんど回らない', () => {
  for (const d of [0, 45, 90, 120, -60, -89]) assert.equal(fanWeight(...fdir(d), JF, 90, 1), 1, `向き ${d}`);
  assert.ok(fanWeight(...fdir(-115), JF, 90, 1) < 0.01);
  assert.ok(fanWeight(...fdir(-120), JF, 90, 1) < 0.05);       // 縮む側の終わり(= −115 度)のすぐ手前
});
test('肩の扇: 向きを一周しても、回した後の向きが逆戻りしない(網が裏返らない)。肩 30〜180 度', () => {
  for (const th of [30, 60, 95, 120, 150, 180]) {
    let prev = -Infinity;
    for (let d = -115; d < 245; d += 0.5) {
      const now = d + th * fanWeight(...fdir(d), JF, th, 1);
      assert.ok(now > prev - 1e-9, `肩 ${th} 度・向き ${d}: ${now} < ${prev}`);
      prev = now;
    }
  }
});
test('肩の扇: 全部回る向きの点は、固い上腕と同じ所へ。左腕は鏡の向き', () => {
  const a = { shoulder: 80, elbow: 0, wrist: 0 };
  near(armPoint(280, 640, 'sleeve', JF, a, [0, 0]), armPoint(280, 640, 'upper', JF, a, [0, 0]));
  const JL = { ...JF, side: 'l', shoulder: [660, 500], elbow: [660, 800], wrist: [660, 1100] };
  const p = armPoint(280, 640, 'sleeve', JF, a, [0, 0]), q = armPoint(960 - 280, 640, 'sleeve', JL, a, [0, 0]);
  near([960 - p[0], p[1]], q);
});
test('肩の扇: 腕を内へ回す時(角度が −)は、肩の点より上(付け根)を回さない。腕の向きは全部回り、向きを一周しても逆戻りしない', () => {
  for (const d of [150, 180, 220]) assert.equal(fanWeight(...fdir(d), JF, -40, 1), 0, `向き ${d}`);
  for (const d of [-20, 0, 40, 60]) assert.equal(fanWeight(...fdir(d), JF, -40, 1), 1, `向き ${d}`);
  for (const th of [-20, -40, -60]) {
    let prev = -Infinity;
    for (let d = -115; d < 245; d += 0.5) { const now = d + th * fanWeight(...fdir(d), JF, th, 1); assert.ok(now > prev - 1e-9, `肩 ${th} 度・向き ${d}`); prev = now; }
  }
});
// 袖の形: 下ろした縁 ±30(33px おき)。細かい縁は、付け根の近く(t 0.1 のまわり)だけ下の縁が −60 まで広い(下敷きの円のつもり)
const SHF = (fine, edge) => ({ ...JF, blend: { shoulder: 50, elbow: 78 }, shape: { axis: [300, 1100], t: [0, 0.5, 1], rest: { lo: [-30, -30, -30], hi: [30, 30, 30], ...(fine ? { fine } : {}) },
  keys: [{ angle: 60, lo: [-80, -80, -80], hi: [50, 50, 50] }], fade: { root: [-0.3, -0.2], tip: [2, 3] }, ...(edge ? { edge } : {}) } });
const FINE_R = { fade: [0.3, 0.45], t0: 0, dt: 0.05, lo: [-30, -45, -60, -45, -30, -30, -30, -30, -30, -30, -30], hi: Array(11).fill(30) };
const nOfF = (p) => 300 - p[0];          // 軸(x = 300)から外へ何 px か
test('袖の形: 細かい縁の上の点は、見本の角度で見本の縁へ行く(33px おきの縁だけだと届かない)', () => {
  const y = 500 + 600 * 0.1;            // t = 0.1。細かい縁 −60
  assert.ok(Math.abs(nOfF(shapeWarp(300 + 60, y, SHF(FINE_R, 12), 60, [0, 0])) - -80) < 1e-6);
  assert.ok(nOfF(shapeWarp(300 + 60, y, SHF(null, 0), 60, [0, 0])) > -70);          // 前の式: 縁の外の点として扱われて、見本の縁まで届かない
});
test('袖の形: 細かい縁を使っても、腕を少し動かしただけでは形が跳ばない(下ろした姿から連続)', () => {
  for (const x of [240, 270, 300, 330, 360]) {
    const p = shapeWarp(x, 560, SHF(FINE_R, 12), 0.5, [0, 0]);
    assert.ok(Math.hypot(p[0] - x, p[1] - 560) < 0.6, `x ${x}: ${p}`);
  }
});
test('袖の形: 縁の延ばし(edge)があると、縁のすぐ内と外で動く量の傾きが同じ(升ごとの波が出ない)。無いと傾きが折れる', () => {
  const y = 500 + 600 * 0.25, at2 = (J2, n) => nOfF(shapeWarp(300 - n, y, J2, 60, [0, 0]));          // 上の縁 30 のまわり
  const slope = (J2, a, b) => (at2(J2, b) - at2(J2, a)) / (b - a);
  const withE = SHF(FINE_R, 12), noE = SHF(FINE_R, 0);
  assert.ok(Math.abs(slope(withE, 26, 30) - slope(withE, 30, 34)) < 1e-6);
  assert.ok(Math.abs(slope(noE, 26, 30) - slope(noE, 30, 34)) > 0.5);
  // 縁より外でも、点の並びは裏返らない
  let prev = -Infinity;
  for (let n = 0; n < 200; n += 2) { const v = at2(withE, n); assert.ok(v > prev, `n ${n}`); prev = v; }
});
test('袖の形: 細かい縁は fade の先(前腕)では使わない = 前の式と同じ所へ', () => {
  const y = 500 + 600 * 0.7;
  for (const x of [250, 300, 345]) near(shapeWarp(x, y, SHF(FINE_R, 12), 40, [0, 0]), shapeWarp(x, y, SHF(null, 0), 40, [0, 0]));
});

// ---- 肘の折れる側を固く重ねる(blend.rigid。2026-11-26 じゅん「基本角があったらおかしいからね」= 深く曲げた肘で、折れる側の網が折り重なって模様がちぎれる)
const SR = { ...SL, blend: { ...SL.blend, rigid: { from: [60, 100], side: 14 } } };
test('固い重ね: 浅い角度(from の始めまで)は、今までの 1 枚の布と同じ', () => {
  for (const q of [[250, 690], [350, 690], [300, 720], [260, 760]]) for (const rg of ['upper', 'fore'])
    near(armPoint(q[0], q[1], 'sleeve', SR, { shoulder: 0, elbow: 55, wrist: 0, rigid: rg }, [0, 0]), armPoint(q[0], q[1], 'sleeve', SL, { shoulder: 0, elbow: 55, wrist: 0 }, [0, 0]));
});
test('固い重ね: 深く曲げた時、折れる側(右腕の + は画面の左)は、上腕側の絵は動かず・前腕側の絵は固い前腕と同じ所へ', () => {
  const ang = { shoulder: 0, elbow: 150, wrist: 0 };
  for (const q of [[250, 690], [240, 660]]) near(armPoint(q[0], q[1], 'sleeve', SR, { ...ang, rigid: 'upper' }, [0, 0]), q);
  for (const q of [[240, 710], [260, 730]]) near(armPoint(q[0], q[1], 'sleeve', SR, { ...ang, rigid: 'fore' }, [0, 0]), armPoint(q[0], q[1], 'fore', SL, ang, [0, 0]));
});
test('固い重ね: 折れる側では、肘の線をこえて重ねてある分を、肘の線の上へたたむ(上腕側の絵の端が、前腕の縁の外へはみ出さない)', () => {
  const ang = { shoulder: 0, elbow: 150, wrist: 0 };
  near(armPoint(260, 730, 'sleeve', SR, { ...ang, rigid: 'upper' }, [0, 0]), [260, 700]);                                                   // 上腕側の絵の、線より先
  near(armPoint(250, 690, 'sleeve', SR, { ...ang, rigid: 'fore' }, [0, 0]), armPoint(250, 700, 'fore', SL, ang, [0, 0]));                 // 前腕側の絵の、線より手前
});
test('固い重ね: 伸びる側(肘の外)は、上腕側の絵も前腕側の絵も、今までの 1 枚の布と同じ(2 枚が重なったまま = 継ぎ目が無い)', () => {
  const ang = { shoulder: 0, elbow: 150, wrist: 0 };
  for (const q of [[340, 690], [350, 720], [330, 660]]) for (const rg of ['upper', 'fore'])
    near(armPoint(q[0], q[1], 'sleeve', SR, { ...ang, rigid: rg }, [0, 0]), armPoint(q[0], q[1], 'sleeve', SL, ang, [0, 0]));
});
test('固い重ね: 肘を逆へ曲げると(角度が −)、折れる側も逆になる', () => {
  const ang = { shoulder: 0, elbow: -150, wrist: 0 };
  near(armPoint(350, 690, 'sleeve', SR, { ...ang, rigid: 'upper' }, [0, 0]), [350, 690]);
  near(armPoint(250, 690, 'sleeve', SR, { ...ang, rigid: 'upper' }, [0, 0]), armPoint(250, 690, 'sleeve', SL, ang, [0, 0]));
});
test('固い重ね: 左腕は鏡', () => {
  const L = { ...SR, side: 'l' }, ang = { shoulder: 0, elbow: 150, wrist: 0 };
  near(armPoint(350, 690, 'sleeve', L, { ...ang, rigid: 'upper' }, [0, 0]), [350, 690]);       // 左腕の + は画面の右へ倒れる = 右が折れる側
});
test('扇の warped: 袖の形が無ければ、付けても同じ', () => {
  const JW = { ...JF, blend: { ...JF.blend, fan: { ...JF.blend.fan, warped: true } } };
  for (const q of [[280, 470], [330, 520], [260, 600]]) near(armPoint(q[0], q[1], 'sleeve', JW, { shoulder: 70, elbow: 0, wrist: 0 }, [0, 0]), armPoint(q[0], q[1], 'sleeve', JF, { shoulder: 70, elbow: 0, wrist: 0 }, [0, 0]));
});

// ---- 袖の形の縁の外への延ばしを、袖の全部の長さで(shape.edgeAll。2026-11-26 肩を 115 度から先へ上げると、袖の縁が網の升ごとに歯になる)
import { shapeWarp as shapeWarpE } from '../runtime/arms.js';
test('edgeAll: 縁のすぐ外の点も、縁の内側と同じ傾きで動く(縁で傾きが折れない)。付けなければ折れる', () => {
  const mk = (edgeAll) => ({ side: 'r', shoulder: [300, 500], shape: { axis: [300, 1100], t: [0, 0.5, 1], rest: { lo: [-30, -30, -30], hi: [30, 30, 30] }, keys: [{ angle: 90, lo: [-60, -60, -60], hi: [60, 60, 60] }], fade: { root: [-0.2, -0.1], tip: [2, 3] }, edge: 12, edgeAll } });
  const n = (J, off) => 300 - shapeWarpE(300 - off, 800, J, 90, [0, 0])[0];          // 右腕は画面の左が外(+)
  const A = mk(true), B = mk(false);
  assert.ok(Math.abs((n(A, 34) - n(A, 30)) - (n(A, 30) - n(A, 26))) < 1e-6);          // 縁(30)をはさんで同じ傾き(2 倍)
  assert.ok(Math.abs((n(B, 34) - n(B, 30)) - (n(B, 30) - n(B, 26))) > 1);             // 付けない時は縁で傾きが折れる
  assert.ok(Math.abs(n(A, 20) - n(B, 20)) < 1e-9);                                    // 縁の内側は同じ
});

// ---- 脇の布をまっすぐ張る(armpit)・見本の縁の効かせ方(gainLo / gainHi)・脇の布の量(web.gain)。2026-11-26 じゅん「胸の横らへんが膨らむけどわざと?」「手を上にあげると膨らむの」
import { webShift as webShiftG } from '../runtime/arms.js';
const JA = { side: 'r', shoulder: [300, 500], elbow: [300, 800], wrist: [300, 1100], blend: { shoulder: 50, elbow: 78, fan: { full: [-77, 125], rise: 15 } },
  armpit: { anchor: [40, 70], aw: 120, lo: -60, round: 50, margin: 10, from: [25, 60] } };
test('脇の線: 角度が from の始めより小さければ、付けても同じ', () => {
  const J0 = { ...JA, armpit: undefined };
  for (const q of [[330, 560], [370, 520], [300, 600]]) near(armPoint(q[0], q[1], 'sleeve', JA, { shoulder: 20, elbow: 0, wrist: 0 }, [0, 0]), armPoint(q[0], q[1], 'sleeve', J0, { shoulder: 20, elbow: 0, wrist: 0 }, [0, 0]));
});
test('脇の線: 腕を上げた時、付け根の胴の側の点(下敷き)は、A と T を結ぶ線より外へ 3px より出ない。腕の軸の上・前腕の側の点は動かさない', () => {
  const J0 = { ...JA, armpit: undefined }, ang = { shoulder: 120, elbow: 0, wrist: 0 };
  const A = armPoint(360, 620, 'fore', { ...JA, blend: undefined }, ang, [0, 0]).slice(), T = [340, 570];          // A = 下ろした姿の (300 + 60, 500 + 120) を固く回した所
  const ex = T[0] - A[0], ey = T[1] - A[1], el = Math.hypot(ex, ey), side = (p) => ((p[0] - A[0]) * -ey + (p[1] - A[1]) * ex) / el, sS = Math.sign(side([300, 500]));
  let moved = 0;
  for (let x = 330; x <= 390; x += 12) for (let y = 505; y <= 590; y += 12) {
    const p0 = armPoint(x, y, 'sleeve', J0, ang, [0, 0]).slice(), p1 = armPoint(x, y, 'sleeve', JA, ang, [0, 0]).slice();
    const al = ((p1[0] - A[0]) * ex + (p1[1] - A[1]) * ey) / el;
    if (al > 50 && al < el) assert.ok(side(p1) * sS > -3, `(${x},${y}) が線の外 ${(-side(p1) * sS).toFixed(1)}px`);
    if (Math.hypot(p1[0] - p0[0], p1[1] - p0[1]) > 5) moved++;
  }
  assert.ok(moved > 3, '下敷きの点が動いていない');
  for (const q of [[300, 560], [300, 700], [280, 760], [340, 760]]) near(armPoint(q[0], q[1], 'sleeve', JA, ang, [0, 0]), armPoint(q[0], q[1], 'sleeve', J0, ang, [0, 0]));
});
import { shapeLo } from '../runtime/arms.js';
test("脇の線 lo = 'shape': A はその角度の袖の形の下の縁の上 = 同じ値を数で書いた時と同じ動き", () => {
  const shape = { axis: [300, 1100], t: [0, 0.5, 1], rest: { lo: [-30, -30, -30], hi: [30, 30, 30] }, keys: [{ angle: 90, lo: [-60, -80, -60], hi: [60, 60, 60] }], fade: { root: [-0.2, -0.1], tip: [2, 3] } };
  const JS = { ...JA, shape, armpit: { ...JA.armpit, lo: 'shape' } }, ang = { shoulder: 90, elbow: 0, wrist: 0 };
  const lo = shapeLo(JS, 90, 120 / 600);
  assert.ok(Math.abs(lo - (-68)) < 1e-9);          // t = 0.2: −60 と −80 の間の 4 割
  assert.equal(shapeLo(JS, 0, 0.2), -30);          // 下ろした姿は下ろした形の縁
  const JN = { ...JS, armpit: { ...JA.armpit, lo } };
  for (const q of [[330, 560], [370, 520], [340, 600], [300, 700]]) near(armPoint(q[0], q[1], 'sleeve', JS, ang, [0, 0]), armPoint(q[0], q[1], 'sleeve', JN, ang, [0, 0]));
});
test('脇の布の量 web.gain: 0 なら胴の横の線は動かない・0.5 なら半分', () => {
  const Wb = { y: [500, 600, 700], edge: [330, 330, 330], width: 40, keys: [{ angle: 90, d: [0, 50, 50] }] };
  assert.equal(webShiftG(330, 600, { side: 'r', web: { ...Wb, gain: 0 } }, 90), 0);
  assert.ok(Math.abs(webShiftG(330, 600, { side: 'r', web: { ...Wb, gain: 0.5 } }, 90) - webShiftG(330, 600, { side: 'r', web: Wb }, 90) / 2) < 1e-9);
});
test('見本の縁の効かせ方: gainLo = gainHi = 0 なら袖の形は変わらない・gainHi だけなら下の縁は動かない', () => {
  const mk = (g) => ({ side: 'r', shoulder: [300, 500], shape: { axis: [300, 1100], t: [0, 0.5, 1], rest: { lo: [-30, -30, -30], hi: [30, 30, 30] }, keys: [{ angle: 90, lo: [-60, -60, -60], hi: [60, 60, 60] }], fade: { root: [-0.2, -0.1], tip: [2, 3] }, ...g } });
  near(shapeWarpE(280, 800, mk({ gainLo: 0, gainHi: 0 }), 90, [0, 0]), [280, 800]);
  near(shapeWarpE(330, 800, mk({ gainLo: 0, gainHi: 1 }), 90, [0, 0]), [330, 800]);              // 下の縁(軸から −30 = 画面の右へ 30)
  assert.ok(Math.abs(shapeWarpE(270, 800, mk({ gainLo: 0, gainHi: 1 }), 90, [0, 0])[0] - 240) < 1e-6);      // 上の縁(+30)は +60 へ
  assert.ok(Math.abs(shapeWarpE(270, 800, mk({ gainLo: 0, gainHi: 0.5 }), 90, [0, 0])[0] - 255) < 1e-6);
});
test('見本の縁の効かせ方 gainT: 弱めるのは付け根から t0 まで・t1 から先は見本どおり', () => {
  const mk = (g) => ({ side: 'r', shoulder: [300, 500], shape: { axis: [300, 1100], t: [0, 0.5, 1], rest: { lo: [-30, -30, -30], hi: [30, 30, 30] }, keys: [{ angle: 90, lo: [-60, -60, -60], hi: [60, 60, 60] }], fade: { root: [-0.2, -0.1], tip: [2, 3] }, ...g } });
  const G = { gainLo: 0, gainHi: 0, gainT: [0.4, 0.5] };
  near(shapeWarpE(270, 680, mk(G), 90, [0, 0]), [270, 680]);                                          // t = 0.3: 動かない
  near(shapeWarpE(270, 860, mk(G), 90, [0, 0]), shapeWarpE(270, 860, mk({}), 90, [0, 0]));            // t = 0.6: 見本どおり
});
