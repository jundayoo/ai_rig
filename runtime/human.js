// 人間らしい通常モード(rig.json の auto.human。F57)。絵には触らず、「何を・いつ・どれだけ」だけを決める係
//   目と首の連動 … 基本はこちらを見る。たまによそ見して戻る。目が先に跳び、首は少し遅れてゆっくりついて行く(小さなよそ見は目だけ)。
//                   首がついて来た分、目は少し戻る。視線を大きく動かすほど、一緒にまばたきが出やすい
//   固視微動     … こちらを見ている間も、目は 1 秒に 1〜2 回小さく跳ぶ(相手の 左目 → 右目 → 口 を行き来する)+ じわっと流れる
//   止まる → 動く … 首と体は、しばらく同じ姿勢で止まり、ふっと次の姿勢へ移る(波でゆらゆらし続けない。残す波の割合 = still)
//   小さな仕草   … ときどき 首をかしげる・小さくうなずく・考える顔・深呼吸・あくび(顔と首と体だけ。急な微笑みは出さない)
// 数字の出どころ(実測): よそ見 = 聞いている時 平均 1.1 秒・7.2 秒おき / 考えている時 2.0 秒(Andrist 2014)。
//   首の遅れ 0〜0.1 秒・首は目よりずっと遅い・体は大きな視線移動だけ(Pejsa 2015)。視線移動が大きいほどまばたきが出る(Peters 2010・Gandhi 2011)
// ばね(gestures.js の follow と同じ式。この部品は他のファイルを読まない = 道具が 1 ファイルずつ読み込めるように)
function follow(s, target, hz, zeta, dt) {
  const w = 2 * Math.PI * hz, n = Math.max(1, Math.ceil(dt * 240)), h = dt / n;
  for (let i = 0; i < n; i++) { s.v += (w * w * (target - s.x) - 2 * zeta * w * s.v) * h; s.x += s.v * h; }
  return s.x;
}

const clamp = (v, a, b) => (v < a ? a : v > b ? b : v);
const lerp = (a, b, t) => a + (b - a) * t;

export const HUMAN_DEFAULTS = {
  gaze: {
    camHold: [4.5, 9.5],          // こちらを見ている秒
    awayHold: [0.75, 1.6],        // よそ見の秒
    thinkChance: 0.2,             // よそ見のうち、長め(考えている風)になる割合
    thinkHold: [1.7, 2.5],
    // よそ見の向き [重み, 横の範囲, 縦の範囲](横は左右どちらにもなる。目の振り切り = 1)
    dirs: [[5, [0.45, 0.8], [-0.1, 0.1]], [3, [0.25, 0.6], [-0.45, -0.2]], [2, [0.3, 0.7], [0.15, 0.35]]],
    eyeTau: 0.035,                // 目が跳ぶ速さ(秒)
    headFrom: 0.3,                // これより大きいよそ見だけ、首もついて行く
    headGain: [0.2, 0.18],        // 首の向き ÷ 視線(横・縦)
    headDelay: 0.09,              // 目が跳んでから首が動き出すまでの秒
    headHz: 1.3, headZeta: 0.85,
    recenter: 0.45,               // 首がついて来た分、目が戻る割合
    blink: { from: 0.25, to: 0.8, chance: [0.3, 0.85] },      // 視線の動いた量 from〜to で、まばたきの出る割合 chance[0]〜[1]
    fix: { amp: [0.08, 0.06], every: [0.35, 1.2], away: 0.4, drift: 0.015, driftSpeed: 0.5 },
  },
  pose: {
    hold: [5, 12],                // 同じ姿勢でいる秒
    angleX: 0.1, angleY: 0.06, angleZ: 0.26, bodyZ: 0.4, bodyX: 0.22,      // 姿勢の幅(±)
    hz: 0.9, zeta: 0.8,           // 姿勢を移す速さ
    still: 0.3,                   // 止まっている間に残す、今までの波(ゆらゆら)の割合
  },
  acts: {
    every: [8, 18],               // 仕草の間隔(秒)
    // 予備動作(ため): 本番の前に、逆向きへ小さく動く(じゅん「予備動作なさすぎ」2026-11-23)。antic = 量の倍率(0 で無し)。秒は仕草ごと
    antic: 1,
    // 出やすさ。微笑み(smile・tiltSmile)は既定では出さない: 何も無いのに急に にこっ とするのは謎(じゅん 2026-11-23)。きっかけ(話しかけられた等)がある時に外から出す物
    list: { tilt: 3, nod: 2, think: 2, sigh: 1, yawn: 1, smile: 0, tiltSmile: 0 },
    // 体も一緒に動かす(じゅん「体の動きもしっかりね」2026-11-23): bodyZ = 体の傾き・bodyX = 体の向き・bodyY = 反る +/かがむ −
    tilt: { z: 0.5, bodyZ: 0.3, hold: [1.2, 2.4] },
    nod: { y: -0.24, bodyY: -0.14, twice: 0.5 },
    smile: { expr: 'smile', hold: [1.3, 2.1] },
    sigh: { bodyY: 0.5, headY: 0.12, in: 1.3, out: 1.4 },
    // 考える顔: 斜め上を見て(首もついて行く)首をかしげ、途中で 1 回目を動かし、最後に小さく「うん」とうなずいて戻る
    // 口は小さく「うーん」(mouth = 開き・vowel = 口の形)
    think: { gaze: [0.9, 0.8], z: 0.42, headX: 0.22, headY: 0.16, bodyZ: 0.38, bodyX: 0.3, bodyY: 0.15, recenter: 0.1, mouth: 0.22, vowel: 'u', hold: [2.4, 3.8], nod: -0.16 },
    // あくび: 息を吸いながら顔が上がり、口が大きく開いて目が閉じる → 口が閉じて、しばらく眠そうな目(sleepy の表情)→ 元へ
    yawn: { vowel: 'yawn', open: 1, in: 2.0, hold: 0.9, out: 1.5, headY: 0.55, down: 0.25, headZ: 0.22, bodyY: 0.95, bodyZ: 0.45, bodyX: 0.3, slump: 0.65,      // 体は大きく(じゅん「もっと体がうごいたほうがリアル」): 反る bodyY・横へ傾く bodyZ・ひねる bodyX・首も少しかしげる headZ・吐く時に前へ slump
      sleepy: 'yawn', sleepyHold: 1.6 },      // vowel yawn = あくびの口の形(mouthParts.geom.yawn)・sleepy yawn = 眠そうな目 + 目じりの涙の粒(表情 yawn)。どちらもスプライトシートから
  },
};

function merge(a, b) {
  if (!b || typeof b !== 'object' || Array.isArray(b)) return b === undefined ? a : b;
  const o = { ...a };
  for (const k in b) o[k] = a && typeof a[k] === 'object' && !Array.isArray(a[k]) ? merge(a[k], b[k]) : b[k];
  return o;
}

export class Human {
  constructor(cfg, rand) {
    this.c = merge(HUMAN_DEFAULTS, cfg || {});
    this.rand = rand;
    const sp = () => ({ x: 0, v: 0 });
    this.mode = 'cam';            // 'cam' = こちらを見ている / 'away' = よそ見
    this.actName = null;          // 今出している仕草
    this.g = [0, 0];              // 視線の的(目の単位)
    this.eye = [0, 0];
    this.fixP = [0, 0]; this.fixI = -1; this.fixNext = 0;
    this.headT = [0, 0]; this.headPend = null; this.head = [sp(), sp()];
    this.poseT = { ax: 0, ay: 0, az: 0, bz: 0, bx: 0 }; this.pose = { ax: sp(), ay: sp(), az: sp(), bz: sp(), bx: sp() };
    this.actT = { x: 0, z: 0, y: 0, by: 0, bz: 0, bx: 0, br: 0, mouth: 0, lid: 1 }; this.actS = { x: sp(), z: sp(), y: sp(), by: sp(), bz: sp(), bx: sp(), br: sp(), mouth: sp(), lid: { x: 1, v: 0 } };
    this.recK = null;          // 仕草の間だけ変える「目が戻る割合」(null = 設定どおり)
    this.vowel = 'a';
    this.actKeys = null; this.actT0 = 0; this.expr = null;
    this.gNext = null; this.pNext = null; this.aNext = null;
    this.out = { headX: 0, headY: 0, headZ: 0, bodyX: 0, bodyY: 0, bodyZ: 0, eyeX: 0, eyeY: 0, still: this.c.pose.still, blink: false, expr: null, mouth: 0, vowel: 'a', lid: 1, breath: 0 };
  }

  _r(range) { return lerp(range[0], range[1], this.rand()); }

  _newPose(t) {
    const P = this.c.pose, T = this.poseT;
    // 前の姿勢と反対側へ寄せる(毎回ちゃんと変わって見える)
    const pick = (cur, amp) => { const v = (0.35 + 0.65 * this.rand()) * amp; return Math.abs(cur) < amp * 0.2 ? (this.rand() < 0.5 ? -v : v) : -Math.sign(cur) * v; };
    T.az = pick(T.az, P.angleZ); T.bz = pick(T.bz, P.bodyZ);
    T.ax = (this.rand() * 2 - 1) * P.angleX; T.ay = (this.rand() * 2 - 1) * P.angleY; T.bx = (this.rand() * 2 - 1) * P.bodyX;
    this.pNext = t + this._r(P.hold);
  }

  // 仕草を今すぐ 1 回出す(画面のボタン・外からの合図)。名前 = tilt / nod / think / sigh / yawn / smile
  play(name) { if (name in this.c.acts.list) this._force = name; }

  _startAct(t, forced) {
    const A = this.c.acts, L = A.list;
    let sum = 0; for (const k in L) sum += L[k];
    let r = this.rand() * sum, name = forced || null;
    if (!name) for (const k in L) { r -= L[k]; if (r <= 0) { name = k; break; } }
    name = name || Object.keys(L)[0];
    const keys = [];          // [秒, { z / y / by: 目標 }] か [秒, { expr }]・[秒, { blink: true }]
    let dur = 1;
    const tiltDir = this.poseT.az > 0 ? -1 : 1;          // 今の姿勢と反対へかしげる
    if (name === 'tilt' || name === 'tiltSmile') {
      const hold = this._r(A.tilt.hold);
      keys.push([0, { z: tiltDir * A.tilt.z * (name === 'tiltSmile' ? 0.7 : 1), bz: tiltDir * A.tilt.bodyZ, blink: true }], [hold, { z: 0, bz: 0 }]);
      dur = hold + 0.9;
      if (name === 'tiltSmile') keys.push([0.25, { expr: A.smile.expr }], [Math.max(1.3, hold - 0.1), { expr: null }]);
    } else if (name === 'nod') {
      keys.push([0, { y: A.nod.y, by: A.nod.bodyY }], [0.2, { y: 0 }], [0.3, { by: 0 }]);
      dur = 1.0;
      if (this.rand() < A.nod.twice) { keys.push([0.46, { y: A.nod.y * 0.65 }], [0.64, { y: 0 }]); dur = 1.4; }
    } else if (name === 'smile') {
      const hold = this._r(A.smile.hold);
      keys.push([0, { expr: A.smile.expr }], [hold, { expr: null }]);
      dur = hold + 0.6;
    } else if (name === 'sigh') {
      const S = A.sigh;
      keys.push([0, { by: S.bodyY, y: S.headY, br: 1 }], [S.in, { by: -0.6 * S.bodyY, y: -0.8 * S.headY, br: 0, blink: true }], [S.in + S.out, { by: 0, y: 0 }]);
      dur = S.in + S.out + 0.8;
    }
    else if (name === 'think') {
      const K = A.think, hold = this._r(K.hold), sx = this.rand() < 0.5 ? -1 : 1;
      this.vowel = K.vowel; this.recK = K.recenter;          // 考えている間は、首がついて来ても目は斜め上に残す
      keys.push([0, { g: [sx * K.gaze[0], K.gaze[1]], z: -sx * K.z, y: K.headY, x: sx * K.headX, bz: -sx * K.bodyZ, bx: sx * K.bodyX, by: K.bodyY }], [0.3, { mouth: K.mouth }],
        [hold * (0.45 + 0.2 * this.rand()), { g: [sx * K.gaze[0] * 0.55, K.gaze[1] * 1.1] }],
        [hold - 0.15, { mouth: 0 }], [hold, { g: [0, 0], z: 0, y: 0, x: 0, bz: 0, bx: 0, by: 0 }], [hold + 0.35, { y: K.nod, by: -0.12 }], [hold + 0.55, { y: 0, by: 0 }]);
      dur = hold + 1.3;
    } else if (name === 'yawn') {
      const Y = A.yawn, t1 = Y.in, t2 = Y.in + Y.hold;
      this.vowel = Y.vowel;
      // ゆっくり口を開けながら上を向いていき、口を閉じながら下を向いていく(じゅん 2026-11-23)。口と首と体を、同じ時間をかけて一緒に動かす
      const zs = this.rand() < 0.5 ? -1 : 1, n = 10, ez = (u) => u * u * (3 - 2 * u);
      for (let q = 1; q <= n; q++) { const u = ez(q / n); keys.push([t1 * q / n - t1 / n, { mouth: Y.open * u, y: Y.headY * u, z: -zs * Y.headZ * u, by: Y.bodyY * u, bz: zs * Y.bodyZ * u, bx: zs * Y.bodyX * u, br: u }]); }
      keys.push([t1 * 0.6, { lid: 0 }], [t1, { expr: Y.sleepy }]);
      for (let q = 1; q <= n; q++) { const u = 1 - ez(q / n), d = 1 - u; keys.push([t2 + Y.out * q / n - Y.out / n, { mouth: Y.open * u, y: Y.headY * u - Y.down * d, z: -zs * Y.headZ * u, by: Y.bodyY * u - Y.slump * d, bz: zs * Y.bodyZ * u, bx: zs * Y.bodyX * u, br: u }]); }
      const t3 = t2 + Y.out;
      keys.push([t3 + 0.15, { lid: 1 }], [t3 + 0.7, { y: 0, by: 0 }], [t3 + Y.sleepyHold, { expr: null, blink: true }]);
      dur = t3 + Y.sleepyHold + 0.6;
    }
    // 予備動作: 本番のキーを後ろへずらし、最初に「ため」を入れる
    const k = A.antic ?? 1;
    if (k > 0) {
      let a0 = 0, ant = null;
      if (name === 'tilt' || name === 'tiltSmile') { a0 = 0.32; ant = { z: -0.3 * tiltDir * A.tilt.z * k, bz: -0.3 * tiltDir * A.tilt.bodyZ * k, blink: true }; }
      else if (name === 'nod') { a0 = 0.2; ant = { y: 0.08 * k, by: 0.06 * k }; }
      else if (name === 'think') { a0 = 0.45; ant = { g: [0, -0.35 * k], y: -0.1 * k, by: -0.1 * k, blink: true }; }          // いったん目を伏せてから、斜め上へ
      else if (name === 'sigh') { a0 = 0.45; ant = { by: -0.18 * k, y: -0.07 * k }; }
      else if (name === 'yawn') { a0 = 0.8; ant = { lid: 0.9, y: -0.12 * k, by: -0.2 * k, mouth: 0.1 }; }          // まぶたが重くなって少しうつむき、口がゆるむ → 吸い上げる
      if (ant) { for (const q of keys) q[0] += a0; if (keys[0][1].blink && ant.blink) delete keys[0][1].blink; keys.unshift([0, ant]); dur += a0; }
      // あくび: まぶたは半分(0.55)まで、ための間にゆっくり下がる。そこから先は一気に閉じる
      if (ant && name === 'yawn') for (let q = 1; q <= 7; q++) keys.push([a0 * q / 7, { lid: 0.9 - 0.05 * q }]);
    }
    keys.sort((a, b) => a[0] - b[0]);
    this.actName = name === 'tiltSmile' ? 'tilt' : name; this.actKeys = keys; this.actT0 = t; this.actDur = dur; this.actI = 0;
  }

  _endAct(t) {
    const hadG = this.actG; this.actG = false; this._forced = false;
    this.actName = null; this.actKeys = null; this.actT.x = this.actT.z = this.actT.y = this.actT.by = this.actT.bz = this.actT.bx = this.actT.br = this.actT.mouth = 0; this.recK = null; this.actT.lid = 1; this.expr = null;
    if (hadG && (this.g[0] || this.g[1])) this._shift(t, 0, 0, 'cam');
    this.aNext = t + this._r(this.c.acts.every);
  }

  // 視線の的を変える(よそ見へ・こちらへ)。量に応じてまばたき、首の的は少し遅れて入る
  _shift(t, gx, gy, mode) {
    const G = this.c.gaze, a = Math.hypot(gx - this.g[0], gy - this.g[1]);
    this.g[0] = gx; this.g[1] = gy; this.mode = mode;
    const B = G.blink, p = lerp(B.chance[0], B.chance[1], clamp((a - B.from) / (B.to - B.from), 0, 1));
    if (a >= B.from * 0.5 && this.rand() < p) this._blink = true;
    const big = Math.hypot(gx, gy) > G.headFrom;
    this.headPend = { t: t + G.headDelay, x: big ? gx * G.headGain[0] : 0, y: big ? gy * G.headGain[1] : 0 };
    this.fixNext = t + this._r(G.fix.every); this.fixP[0] = this.fixP[1] = 0; this.fixI = -1;
    if (this.pNext != null && t >= this.pNext) this._newPose(t);          // 姿勢を変えるのは、視線を動かす時に合わせる
  }

  step(dt, t, o = {}) {
    // busy = マウス追従の間(仕草とよそ見を休む)。ただし合図(play)で出した仕草は、追従の間でも最後までやる(ボタンを押しに行くマウスで消えない)
    if (this._force && o.busy) { if (this.actName) this._endAct(t); this._startAct(t, this._force); this._force = null; this._forced = true; }
    const C = this.c, G = C.gaze, busy = !!o.busy && !this._forced;
    if (this.gNext == null) { this.gNext = t + this._r(G.camHold); this.pNext = t + this._r(C.pose.hold) * 0.5; this.aNext = t + this._r(C.acts.every) * 0.6; }
    this._blink = false;

    // --- 視線(こちら ↔ よそ見)
    if (busy) {
      if (this.actName) this._endAct(t);
      if (this.mode !== 'cam' || this.g[0] || this.g[1]) { this.g[0] = this.g[1] = 0; this.mode = 'cam'; this.headPend = { t, x: 0, y: 0 }; }
      this.gNext = t + this._r(G.camHold) * 0.5;
      if (this.actName) this._endAct(t);
      this.aNext = Math.max(this.aNext, t + 3);
    } else if (t >= this.gNext && !this.actName) {
      if (this.mode === 'cam') {
        let sum = 0; for (const d of G.dirs) sum += d[0];
        let r = this.rand() * sum, d = G.dirs[0];
        for (const q of G.dirs) { r -= q[0]; if (r <= 0) { d = q; break; } }
        const sx = this.rand() < 0.5 ? -1 : 1;
        const hold = this.rand() < G.thinkChance ? this._r(G.thinkHold) : this._r(G.awayHold);
        this._shift(t, sx * this._r(d[1]), this._r(d[2]), 'away');
        this.gNext = t + hold;
      } else {
        this._shift(t, 0, 0, 'cam');
        this.gNext = t + this._r(G.camHold);
      }
    }

    // --- 小さな仕草(こちらを見ている時だけ。途中でよそ見はしない)
    if (this._force && !busy) {          // 合図で出す: 今の仕草とよそ見を切り上げて、すぐ始める
      if (this.actName) this._endAct(t);
      if (this.mode !== 'cam') this._shift(t, 0, 0, 'cam');
      this._startAct(t, this._force); this._force = null; this._forced = true;
    }
    if (!busy && !this.actName && this.mode === 'cam' && t >= this.aNext && this.gNext - t > 0.6) this._startAct(t);
    if (this.actName) {
      const ta = t - this.actT0;
      while (this.actI < this.actKeys.length && this.actKeys[this.actI][0] <= ta) {
        const k = this.actKeys[this.actI++][1];
        for (const n of ['x', 'z', 'y', 'by', 'bz', 'bx', 'br', 'mouth', 'lid']) if (n in k) this.actT[n] = k[n];
        if (k.g) { this.actG = true; this._shift(t, k.g[0], k.g[1], 'cam'); }          // 仕草の中の視線(考える顔)。よそ見とは別扱い
        if ('expr' in k) this.expr = k.expr;
        if (k.blink) this._blink = true;
      }
      if (this.gNext < this.actT0 + this.actDur + 0.5) this.gNext = this.actT0 + this.actDur + 0.5;
      if (ta >= this.actDur) this._endAct(t);
    }
    follow(this.actS.x, this.actT.x, 1.3, 0.85, dt);
    follow(this.actS.z, this.actT.z, 1.5, 0.8, dt);
    follow(this.actS.y, this.actT.y, 3.2, 0.75, dt);
    follow(this.actS.by, this.actT.by, 0.8, 0.9, dt);
    follow(this.actS.bz, this.actT.bz, 0.8, 0.85, dt);
    follow(this.actS.bx, this.actT.bx, 0.8, 0.85, dt);
    follow(this.actS.br, this.actT.br, 0.9, 1.0, dt);
    follow(this.actS.mouth, this.actT.mouth, 1.3, 1.0, dt);
    follow(this.actS.lid, this.actT.lid, 7, 1.0, dt);          // まぶたはまばたきの速さで動かす(ゆっくり閉じると、開いた目 → 閉じ目の絵の入れ替わりが見える。ゆっくり下げたい所はキーを刻む)

    // --- 固視微動: 小さく跳ぶ + じわっと流れる
    const F = G.fix;
    if (t >= this.fixNext) {
      if (this.mode === 'cam' && !busy) {
        const pts = [[-1, 0.6], [1, 0.6], [0, -1]];          // 相手の 左目・右目・口
        let i = Math.floor(this.rand() * 3); if (i === this.fixI) i = (i + 1) % 3;
        this.fixI = i; this.fixP[0] = pts[i][0] * F.amp[0]; this.fixP[1] = pts[i][1] * F.amp[1];
      } else {
        const k = busy ? 0 : F.away;
        this.fixP[0] = (this.rand() * 2 - 1) * F.amp[0] * k; this.fixP[1] = (this.rand() * 2 - 1) * F.amp[1] * k;
      }
      this.fixNext = t + this._r(F.every);
    }
    const dr = busy ? 0 : F.drift, ph = t * F.driftSpeed * 2 * Math.PI;
    const dx = dr * Math.sin(ph * 1.0 + 1.3) * Math.sin(ph * 0.37), dy = dr * Math.sin(ph * 0.83 + 4.1) * Math.sin(ph * 0.29 + 2);

    // --- 首: 目より遅れて動き出し、ゆっくりついて行く
    if (this.headPend && t >= this.headPend.t) { this.headT[0] = this.headPend.x; this.headT[1] = this.headPend.y; this.headPend = null; }
    follow(this.head[0], this.headT[0], G.headHz, G.headZeta, dt);
    follow(this.head[1], this.headT[1], G.headHz, G.headZeta, dt);

    // --- 目: 的へ跳ぶ。首がついて来た分は戻す
    const rc = this.recK ?? G.recenter;
    const ex = this.g[0] + this.fixP[0] + dx - rc * (G.headGain[0] ? this.head[0].x / G.headGain[0] : 0);
    const ey = this.g[1] + this.fixP[1] + dy - rc * (G.headGain[1] ? this.head[1].x / G.headGain[1] : 0);
    const ke = 1 - Math.exp(-dt / G.eyeTau);
    this.eye[0] += (ex - this.eye[0]) * ke; this.eye[1] += (ey - this.eye[1]) * ke;

    // --- 姿勢: 止まる → ふっと移る
    const P = C.pose, S = this.pose, T = this.poseT;
    for (const k in S) follow(S[k], T[k], P.hz, P.zeta, dt);

    const out = this.out;
    out.headX = clamp(S.ax.x + this.head[0].x + this.actS.x.x, -0.9, 0.9);
    out.headY = clamp(S.ay.x + this.head[1].x + this.actS.y.x, -0.9, 0.9);
    out.headZ = clamp(S.az.x + this.actS.z.x, -0.9, 0.9);
    out.bodyX = clamp(S.bx.x + this.actS.bx.x, -0.8, 0.8);
    out.bodyY = clamp(this.actS.by.x, -0.8, 0.8);
    out.bodyZ = clamp(S.bz.x + this.actS.bz.x, -0.8, 0.8);
    out.breath = clamp(this.actS.br.x, 0, 1);          // 息を大きく吸う(胸のふくらみ。ふだんの呼吸より上なら、こちらが勝つ)
    out.eyeX = clamp(this.eye[0], -1, 1); out.eyeY = clamp(this.eye[1], -1, 1);
    out.still = P.still;
    out.blink = this._blink && !busy;
    out.expr = busy ? null : this.expr;
    out.mouth = clamp(this.actS.mouth.x, 0, 1); out.vowel = this.vowel; out.lid = clamp(this.actS.lid.x, 0, 1);
    return out;
  }
}
