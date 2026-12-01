// 人間らしい通常モード(rig.json の auto.human。F57)。絵には触らず、「何を・いつ・どれだけ」だけを決める係
//   目と首の連動 … 基本はこちらを見る。たまによそ見して戻る。目が先に跳び、首は少し遅れてゆっくりついて行く(小さなよそ見は目だけ)。
//                   首がついて来た分、目は少し戻る。視線を大きく動かすほど、一緒にまばたきが出やすい
//   固視微動     … こちらを見ている間も、目は 1 秒に 1〜2 回小さく跳ぶ(相手の 左目 → 右目 → 口 を行き来する)+ じわっと流れる
//   止まる → 動く … 首と体は、しばらく同じ姿勢で止まり、ふっと次の姿勢へ移る(波でゆらゆらし続けない。残す波の割合 = still)
//   小さな仕草   … ときどき 首をかしげる・小さくうなずく・考える顔・深呼吸・あくび(顔と首と体だけ。急な微笑みは出さない)
//   顔の動き     … よそ見の番のうち何割か(gaze.lookChance)は、名前の付いた顔の動き(acts.looks。F71)になる: 目だけ横・上・下 / 最大近くまで横を向く /
//                   横を向いたまま目だけ動かす / 流し目 / 首だけ横(目はこちら)/ 見上げる / 下を見て読む / ちらっと見る / 二度見 / 見回す
//                   首のかしげ(angle Z)を使う物(じゅん「首のかしげも追加で!」): 小さくかしげる / 深くかしげる / かしげながら目だけ動かす / 横を向きながらかしげる /
//                   かしげて見つめる / 左右へゆっくり傾け直す。仕草のかしげ(tilt)とは別 = 体は傾けない・予備動作なし・首はゆっくり・目の動きと組む
// 数字の出どころ(実測): よそ見 = 聞いている時 平均 1.1 秒・7.2 秒おき / 考えている時 2.0 秒(Andrist 2014)。
//   首の遅れ 0〜0.1 秒・首は目よりずっと遅い・体は大きな視線移動だけ(Pejsa 2015)。視線移動が大きいほどまばたきが出る(Peters 2010・Gandhi 2011)
//   顔の動き(F71): 目の跳び(サッカード)は 20〜40 度で 0.07〜0.11 秒(長さ ≈ 2.2 ms × 度 + 21 ms。Carpenter 1988)= eyeTau 0.035 秒のまま。
//   小さな視線移動(±15〜20 度まで)は目だけ・それより大きいと首も動く(Freedman & Sparks 1997・Stahl 1999)。首は目の 0.03〜0.1 秒後に動き出し、
//   40〜60 度の首振りに 0.5〜0.8 秒かかる(Guitton & Volle 1987)。首が動いている間、目は首と逆へ同じだけ動いて的に残る(前庭動眼反射。比 ≈ 1)。
//   大きく向いた後の目は、真ん中へは戻りきらない(10〜20 度 残る)。読む時の目 = 0.2〜0.25 秒止まって小さく跳ぶ(Rayner 1998)
// ばね(gestures.js の follow と同じ式。この部品は他のファイルを読まない = 道具が 1 ファイルずつ読み込めるように)
function follow(s, target, hz, zeta, dt) {
  const w = 2 * Math.PI * hz, n = Math.max(1, Math.ceil(dt * 240)), h = dt / n;
  for (let i = 0; i < n; i++) { s.v += (w * w * (target - s.x) - 2 * zeta * w * s.v) * h; s.x += s.v * h; }
  return s.x;
}

const EYE_MAX = 1.5;      // 目線の振り切り(puppet.js の PARAMS.eyeX / eyeY と同じ)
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
    lookChance: 0.5,              // よそ見の番のうち、顔の動き(acts.looks)になる割合(0 = 出さない = 前と 1 コマも変わらない)
    headWorth: [1, 1],            // 首の向き 1 が、目いくつ分か(横・縦)。首 0.6 + 目 −0.6 で、こちらを見て見える(あいの絵で確かめた)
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
    list: { tilt: 3, nod: 2, think: 2, sigh: 1, yawn: 1, smile: 0, tiltSmile: 0, shy: 0, gasp: 0, rubEye: 0 },      // shy・gasp・rubEye は合図(play)で出す(ふだんのくじ引きには入れない)
    shy: { expr: 'shy', hold: [1.8, 2.6], headY: -0.18, headZ: 0.3, bodyZ: 0.25, hand: 0, both: 0.3 },      // 照れて口元を隠す
    gasp: { expr: 'surprised', hold: [1.2, 1.7], headY: 0.14, bodyY: 0.35, hand: 0, handHz: 3.2, both: 0.4 },      // both = 両手で出す確率(残りは左右半々)      // びっくりして口に手(速い)
    rubEye: { hold: [1.8, 2.6], headY: -0.1, headZ: 0.12, lid: 0, lidOther: 0.6, mouth: 0.13, vowel: 'u', poses: ['rub'], hand: 0 },      // 目をこする(見本から作った 4 通り。じゅん「これくらい全部つくれないとだめよ」): poses = 腕の姿の名前の並び(armFx.poses。出すたびにくじ引き)・lid = こする側の目・lidOther = 反対の目(半分開いた眠そうな目)・手首を小さく振るのは armFx.poses.<名前>.wiggle
    // 体も一緒に動かす(じゅん「体の動きもしっかりね」2026-11-23): bodyZ = 体の傾き・bodyX = 体の向き・bodyY = 反る +/かがむ −
    tilt: { z: 0.5, bodyZ: 0.3, hold: [1.2, 2.4] },
    nod: { y: -0.24, bodyY: -0.14, twice: 0.5 },
    smile: { expr: 'smile', hold: [1.3, 2.1] },
    sigh: { bodyY: 0.5, headY: 0.12, in: 1.3, out: 1.4 },
    // 考える顔: 斜め上を見て(首もついて行く)首をかしげ、途中で 1 回目を動かし、最後に小さく「うん」とうなずいて戻る
    // 口は小さく「うーん」(mouth = 開き・vowel = 口の形)
    think: { gaze: [0.9, 0.8], z: 0.42, headX: 0.22, headY: 0.16, bodyZ: 0.38, bodyX: 0.3, bodyY: 0.15, recenter: 0.1, mouth: 0.22, vowel: 'u', hold: [2.4, 3.8], nod: -0.16, hand: 0 },
    // あくび: 息を吸いながら顔が上がり、口が大きく開いて目が閉じる → 口が閉じて、しばらく眠そうな目(sleepy の表情)→ 元へ
    yawn: { vowel: 'yawn', open: 1, in: 2.0, hold: 0.9, out: 1.5, headY: 0.78, down: 0.25, headZ: 0.22, bodyY: 0.95, bodyZ: 0.45, bodyX: 0.3, slump: 0.65, hand: 0, handUp: 0.12, handDown: 0.8, rub: 0,      // hand = 手で口を隠す(1 で入)・rub = あくびの後に目をこする確率      // 体は大きく(じゅん「もっと体がうごいたほうがリアル」): 反る bodyY・横へ傾く bodyZ・ひねる bodyX・首も少しかしげる headZ・吐く時に前へ slump
      sleepy: 'yawn', sleepyHold: 1.6 },      // vowel yawn = あくびの口の形(mouthParts.geom.yawn)・sleepy yawn = 眠そうな目 + 目じりの涙の粒(表情 yawn)。どちらもスプライトシートから
    // ---- 顔の動き(F71。じゅん「最大に横向いたり目だけ動かしたり横向きながら目だけ動かしたり色々」)----
    // looks = 出やすさ(よそ見の番が来た時に gaze.lookChance で、この中からくじ引き。仕草 list とは別のくじ = かしげ・うなずきの出る数は減らない)。合図(play)でも出せる
    looks: { eyesSide: 5, eyesUp: 3, eyesDown: 3, peek: 3, turnSide: 2, turnScan: 2, sideEye: 2, headAway: 2, lookUp: 1.5, readDown: 2, doubleTake: 1, lookAround: 1,
      tiltSmall: 2, tiltDeep: 0.8, tiltEyes: 1.5, tiltTurn: 1, tiltGaze: 1.2, tiltSwap: 0.7 },      // 下の 6 個 = 首のかしげを使う顔の動き
    look: {
      max: 1, maxUp: 0.6, maxDown: 0.6,      // 首の向きの上限(横・上・下)。崩れるキャラは rig.json で下げる
      delay: 0.07,                // 目が跳んでから首が動き出すまでの秒
      hz: [1.1, 1.0], zeta: 0.9,  // 首の速さ(横・縦)。1.1 Hz = 9 割まで 0.56 秒
      roll: 0.25,                 // 横を向く時に首をかしげる量(÷ 首の向き。マウス追従のかしげ auto.follow.tilt と同じ向き・同じくらい)
      settle: 1.0,                // 首を戻し始めてから、終わりにするまでの秒
      rest: 1.0,                  // 顔の動きの後、こちらを見ている秒(gaze.camHold)に掛ける
      after: 2.5,                 // 顔の動きの後、仕草(list)を出すまでに空ける秒
      blinkMid: 0.3,              // 向いた先で目だけ動かす時の、まばたきの出やすさに掛ける数(向く時・戻る時は 1)
      eyesSide: { x: [0.75, 1], y: [-0.12, 0.12], hold: [0.8, 1.7], again: 0.4 },      // 目だけ横(首はそのまま)。again = 途中でもう 1 回、目を少し動かす割合
      eyesUp: { x: [0.15, 0.6], y: [0.6, 0.9], hold: [1.0, 2.0], again: 0.4 },         // 目だけ上(斜め上)
      eyesDown: { x: [0.15, 0.3], y: [0.6, 0.9], fix: [0.2, 0.32], step: [0.14, 0.22], n: [3, 5] },      // 目だけ下(手元をちらっと読む): fix 秒止まって step ずつ横へ n 回
      peek: { head: [0.25, 0.4], eye: [0.6, 0.75], y: [-0.1, 0.1], hold: [0.3, 0.6], hz: [1.6, 1.6] },      // ちらっと見てすぐ戻る(首は少しだけ・速い)
      turnSide: { head: [0.85, 1], y: [-0.08, 0.08], eye: [0.3, 0.55], hold: [1.4, 2.8], again: 0.6 },      // 最大近くまで横を向く(呼ばれてそっちを見る・横の画面を見る)
      turnScan: { head: [0.7, 0.9], first: [0.5, 0.9], hold: [0.45, 0.9], n: [2, 3] },      // 横を向いたまま、目だけ動かす(横の画面の中を見る)
      sideEye: { head: [0.5, 0.65], eye: [0.2, 0.4], hold: [0.7, 1.2], back: [0.9, 1.6] },      // 流し目: 横を向いて、目だけこちらへ戻す(back 秒)→ 首も戻る
      headAway: { head: [0.4, 0.6], y: [-0.1, 0.1], hold: [1.4, 2.6], hz: [0.9, 0.9] },      // 首だけ横(目はこちらに残る = 首と目が逆へ動く)
      lookUp: { head: [0.4, 0.6], x: [0.08, 0.25], eye: [0.4, 0.7], ex: [0.1, 0.4], hold: [1.3, 2.4], again: 0.5 },      // 見上げる(上を見て考える。首も上がる)
      readDown: { head: [0.35, 0.55], eye: [0.45, 0.7], x: [0.2, 0.35], fix: [0.2, 0.32], step: [0.14, 0.2], n: [3, 4], lines: [1, 2] },      // 下を見て読む(首も下がる。行の終わりで、目が行の頭へ戻る)
      doubleTake: { x: [0.7, 0.9], peek: [0.25, 0.4], gap: [0.3, 0.5], head: [0.7, 0.9], eye: [0.3, 0.5], hold: [0.9, 1.5], hz: [1.5, 1.2] },      // 二度見: 目だけちらっ → こちら → 首ごと速く見直す
      lookAround: { head: [0.5, 0.7], eye: [0.3, 0.5], hold: [0.6, 1.0] },      // 見回す: 片側 → 反対側 → こちら
      // ---- 首のかしげを使う顔の動き(F71 の続き。じゅん「首のかしげも追加で!」)----
      // かしげの単位は human.js の headZ(7 度で 1。puppet.js が rig.json の head.angleZ.deg に直す。4 キャラは 11 度 = 1.57 が振り切り)。
      // z = かしげの量(今の姿勢のかしげと合わせた量。maxZ で止める)・zh = かしげる速さ(Hz。ばねの減衰は zeta)。向き = 合図の side の側へ頭のてっぺんが倒れる
      maxZ: 1.5,                  // かしげの上限(10.5 度。キャラの振り切り 11 度の手前 = ふだんの揺れを足しても振り切りに当たらない)。崩れるキャラは rig.json で下げる
      tiltSmall: { z: [0.35, 0.6], hold: [1.2, 2.2], zh: 1.0 },      // 小さくかしげる(2.5〜4 度)。目はこちらのまま
      tiltDeep: { z: [1.25, 1.5], hold: [1.0, 2.0], zh: 0.8 },       // 深くかしげる(9〜10.5 度 = 最大近く)。ゆっくり倒して、しばらく止める
      tiltEyes: { z: [0.6, 0.95], first: [0.5, 0.8], eye: [0.65, 0.9], up: 0.4, hold: [0.7, 1.3], again: 0.4, back: [0.4, 0.7], zh: 0.9 },      // かしげながら目だけ横 / 上(up = 上の割合)→ 目がこちらへ戻ってから首も戻る
      tiltTurn: { head: [0.5, 0.75], z: [0.7, 1.1], eye: [0.25, 0.45], hold: [1.2, 2.2], back: 0.5, zh: 0.9 },      // 横を向きながらかしげる(横向きのかしげ roll・マウス追従のかしげと同じ向きへ倒す)。back = 向いた先で目だけこちらへ戻す割合
      tiltGaze: { z: [0.8, 1.15], y: [0.08, 0.15], hold: [1.8, 3.0], zh: 0.75 },      // かしげて見つめる(あごを少し引く = 目は少し上目でこちらに残る)
      tiltSwap: { z: [0.6, 0.9], hold: [0.8, 1.4], zh: 0.6 },        // 左右へゆっくり傾け直す(片側 → 反対側 → まっすぐ)
    },
  },
};

// ---- データの仕草(rig.json の auto.human.acts.custom.<名前>。tools/kf_act.py で作る・直す)----
// { label, dur 秒, weight 出やすさ, tracks: { headY: [[秒, 値], …], … }, vowel 口の形, exprs: [[始め, 終わり, 表情]], blinks: [秒] }
// tracks の行 → 中の名前。値はキーの間をなめらかにつなぎ(行き過ぎない 3 次の線)、その線のとおりに出す(ばねで追わない = 描いた線がそのまま動きになる)。
// 行に無い項目は動かさない。最初のキーが 0 秒より後なら、0 秒の「何もしない値」(0。lid は 1)からつなぐ。終わる(dur)と、ばねで元へ戻る
const DOWN = 0.85;      // 手を下ろす速さ(Hz)。上げる時(1.1)より少しゆっくり = 力を抜いて下ろす
export const ACT_TRACKS = { headX: 'x', headY: 'y', headZ: 'z', bodyX: 'bx', bodyY: 'by', bodyZ: 'bz', breath: 'br', mouth: 'mouth', lid: 'lid', hand: 'hand', gazeX: 'gx', gazeY: 'gy', zoom: 'zoom' };      // zoom = 画面に寄る(0〜1。体ごと前に出て、顔が大きくなる。量と支点は puppet.js が auto.human.zoom から読む)
export const trackRest = (name) => (name === 'lid' ? 1 : 0);
// キーの列 keys([[秒, 値], …]。秒の順)の、時刻 t の値
export function trackAt(keys, t, rest = 0) {
  const n = keys.length;
  if (!n) return rest;
  const T = (i) => (i < 0 ? 0 : keys[i][0]), V = (i) => (i < 0 ? rest : keys[i][1]);
  const lo = keys[0][0] > 0 ? -1 : 0;          // −1 = 0 秒に置く、見えないキー(何もしない値)
  if (t <= T(lo)) return V(lo);
  if (t >= keys[n - 1][0]) return keys[n - 1][1];
  let i = lo; while (keys[i + 1][0] <= t) i++;
  // 傾き: 山と谷・両端は 0(行き過ぎない)。途中のキーは、前後の傾きの調和平均(Fritsch–Carlson)
  const m = (j) => {
    if (j <= lo || j >= n - 1) return 0;
    const h0 = T(j) - T(j - 1), h1 = T(j + 1) - T(j);
    if (h0 <= 0 || h1 <= 0) return 0;
    const d0 = (V(j) - V(j - 1)) / h0, d1 = (V(j + 1) - V(j)) / h1;
    return d0 * d1 <= 0 ? 0 : 3 * (h0 + h1) / ((2 * h1 + h0) / d0 + (h1 + 2 * h0) / d1);
  };
  const h = T(i + 1) - T(i), u = (t - T(i)) / h, u2 = u * u, u3 = u2 * u;
  return (2 * u3 - 3 * u2 + 1) * V(i) + (u3 - 2 * u2 + u) * h * m(i) + (-2 * u3 + 3 * u2) * V(i + 1) + (u3 - u2) * h * m(i + 1);
}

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
    // データの仕草を、くじ引きの表に入れる(同じ名前のコードの仕草があれば、データの方が勝つ)
    const cu = this.c.acts.custom;
    if (cu) { const L = { ...this.c.acts.list }; for (const k in cu) L[k] = cu[k].weight ?? L[k] ?? 1; this.c.acts = { ...this.c.acts, list: L }; }
    this.actDef = null; this.actTa = -1; this._cu = null;
    const sp = () => ({ x: 0, v: 0 });
    this.mode = 'cam';            // 'cam' = こちらを見ている / 'away' = よそ見
    this.actName = null;          // 今出している仕草
    this.g = [0, 0];              // 視線の的(目の単位)
    this.eye = [0, 0];
    this.fixP = [0, 0]; this.fixI = -1; this.fixNext = 0;
    this.headT = [0, 0]; this.headPend = null; this.head = [sp(), sp()];
    this.poseT = { ax: 0, ay: 0, az: 0, bz: 0, bx: 0 }; this.pose = { ax: sp(), ay: sp(), az: sp(), bz: sp(), bx: sp() };
    this.actT = { x: 0, z: 0, y: 0, by: 0, bz: 0, bx: 0, br: 0, mouth: 0, lid: 1, hand: 0, zoom: 0 }; this.actS = { zoom: sp(), x: sp(), z: sp(), y: sp(), by: sp(), bz: sp(), bx: sp(), br: sp(), mouth: sp(), hand: sp(), lid: { x: 1, v: 0 } };
    this.recK = null;          // 仕草の間だけ変える「目が戻る割合」(null = 設定どおり)
    this.vowel = 'a';
    this.actKeys = null; this.actT0 = 0; this.expr = null;
    this.gNext = null; this.pNext = null; this.aNext = null;
    this.out = { headX: 0, headY: 0, headZ: 0, bodyX: 0, bodyY: 0, bodyZ: 0, eyeX: 0, eyeY: 0, still: this.c.pose.still, blink: false, expr: null, mouth: 0, vowel: 'a', lid: 1, breath: 0, zoom: 0 };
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
  play(name, side, pose) { if (name in this.c.acts.list || name in (this.c.acts.looks || {})) { this._force = name; this._forceSide = side === 'r' || side === 'l' || side === 'both' ? side : null; this._forcePose = pose || null; } }          // pose = 腕の姿の名前を指定(目をこする の 4 通りなど。省くとくじ引き)

  // 仕草を「合図が来るまで」続ける(考える顔のみ。他の名前は 1 回出すだけ)。同じ名前で呼び直しても何もしない(やり直さない)。
  // 別の名前で呼ぶと、今のを release してから(終わってから)新しいのを始める。入る → 保つ(視線はゆっくり流れ続ける)→ release で出る
  hold(name, side, pose) {
    if (name !== 'think') { this.play(name, side, pose); return; }
    if (this.holdName === name) return;
    if (this.holdName) { this._releaseHold(); this._holdPending = [name, side, pose]; return; }
    this._holdPending = null; this.holdName = name; this._forceHold = true; this.play(name, side, pose);
  }
  // 保っている仕草を終える: 今の姿勢から、戻る + 小さくうなずく(跳ばない。入る途中でも、その位置から出る)。何も保っていなければ何もしない
  release() { this._holdPending = null; this._releaseHold(); }
  _releaseHold() {
    if (!this.holdName) return;
    if (this._forceHold && !this.actHold) { this._force = null; this._forceHold = false; this.holdName = null; return; }          // まだ始まっていない
    if (!this.actHold) return;
    const K = this.c.acts.think, r = this.lastT - this.actT0, keys = [[r, { mouth: 0 }]];
    if (K.hand) keys[0][1].hand = 0, keys[0][1].hs = DOWN;
    keys.push([r + 0.15, { g: [0, 0], z: 0, y: 0, x: 0, bz: 0, bx: 0, by: 0 }], [r + 0.5, { y: K.nod, by: -0.12 }], [r + 0.7, { y: 0, by: 0 }]);
    this.actKeys = keys; this.actI = 0; this.actDur = r + 1.45; this.actHold = false; this.holdName = null;
  }

  _startAct(t, forced) {
    const A = this.c.acts, L = A.list;
    let sum = 0; for (const k in L) sum += L[k];
    let r = this.rand() * sum, name = forced || null;
    if (!name) for (const k in L) { r -= L[k]; if (r <= 0) { name = k; break; } }
    name = name || Object.keys(L)[0];
    // 手の仕草をどちらの手で出すか(F66): 合図で指定があればそれ。無ければ、両手の確率 both → 両手、あとは左右半々(hand が入のキャラだけくじを引く)
    const AK = A[name];
    if (this._forceSide && forced) this.handSide = this._forceSide;
    else if (AK && AK.hand) this.handSide = this.rand() < (AK.both || 0) ? 'both' : this.rand() < 0.5 ? 'r' : 'l';
    const side = forced ? this._forceSide : null;
    this._forceSide = null; const forcedPose = forced ? this._forcePose : null; this._forcePose = null; this.lidRatio = 1;
    const def = A.custom && A.custom[name];
    if (def) {          // データの仕草: キーは使わず、step が tracks の線をそのまま出す
      let end = 0; for (const k in def.tracks || {}) for (const q of def.tracks[k]) end = Math.max(end, q[0]);
      if (def.vowel) this.vowel = def.vowel;
      if (def.handPose) this.handPose = def.handPose;
      this.actDef = def; this.actTa = -1; this.actName = name; this.actKeys = []; this.actT0 = t; this.actDur = def.dur ?? end + 0.3; this.actI = 0;
      return;
    }
    const hold0 = !!(forced && this._forceHold && forced === 'think'); this._forceHold = false; this.actHold = hold0; this.holdDrift = null;
    const keys = [];          // [秒, { z / y / by: 目標 }] か [秒, { expr }]・[秒, { blink: true }]
    let dur = 1;
    const tiltDir = this.poseT.az > 0 ? -1 : 1;          // 今の姿勢と反対へかしげる
    if (A.looks && name in A.looks) {          // 顔の動き(F71)。向く側 = 合図の side(r = キャラの右 = 画面の左・l = 逆)。無ければくじ引き
      if (this.pNext != null && t >= this.pNext) this._newPose(t);          // 姿勢を変えるのは、視線を動かす時に合わせる(_shift と同じ)
      dur = this._lookKeys(name, keys, side === 'r' ? 1 : side === 'l' ? -1 : this.rand() < 0.5 ? -1 : 1);
      this.actLook = true; this.lookG = [0, 0];
    } else if (name === 'tilt' || name === 'tiltSmile') {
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
      this.holdSx = sx;
      this.vowel = K.vowel; this.recK = K.recenter;          // 考えている間は、首がついて来ても目は斜め上に残す
      if (K.hand) keys.push([0.25, { hand: 1, pose: 'think' }]);
      if (K.hand && !hold0) keys.push([hold - 0.25, { hand: 0, hs: DOWN }]);
      keys.push([0, { g: [sx * K.gaze[0], K.gaze[1]], z: -sx * K.z, y: K.headY, x: sx * K.headX, bz: -sx * K.bodyZ, bx: sx * K.bodyX, by: K.bodyY }], [0.3, { mouth: K.mouth }]);
      if (hold0) dur = 1e9;          // 保つ: 出る(release)まで。視線の流れは step が続ける
      else {
        keys.push([hold * (0.45 + 0.2 * this.rand()), { g: [sx * K.gaze[0] * 0.55, K.gaze[1] * 1.1] }],
          [hold - 0.15, { mouth: 0 }], [hold, { g: [0, 0], z: 0, y: 0, x: 0, bz: 0, bx: 0, by: 0 }], [hold + 0.35, { y: K.nod, by: -0.12 }], [hold + 0.55, { y: 0, by: 0 }]);
        dur = hold + 1.3;
      }
    } else if (name === 'shy') {
      const K = A.shy, hold = this._r(K.hold);
      keys.push([0, { expr: K.expr, y: K.headY, z: tiltDir * K.headZ, bz: -tiltDir * K.bodyZ, blink: true }], [0.1, K.hand ? { hand: 1, pose: 'shy' } : {}], [hold, { hand: 0, hs: DOWN }], [hold + 0.35, { expr: null, y: 0, z: 0, bz: 0 }]);
      dur = hold + 1.1;
    } else if (name === 'gasp') {
      const K = A.gasp, hold = this._r(K.hold);
      keys.push([0, { expr: K.expr, y: K.headY, by: K.bodyY, br: 1 }, ], [0.05, K.hand ? { hand: 1, pose: 'gasp', hs: K.handHz } : {}], [hold, { hand: 0, hs: 1.4, br: 0 }], [hold + 0.3, { expr: null, y: 0, by: 0 }]);
      dur = hold + 1.0;
    } else if (name === 'rubEye') {
      const K = A.rubEye, hold = this._r(K.hold), PS = K.poses || ['rub'], pose = forcedPose && PS.includes(forcedPose) ? forcedPose : PS[Math.floor(this.rand() * PS.length) % PS.length];
      // 手が着く頃(0.45 秒)に、こする側の目を閉じる。反対の目は半分(lidOther)。両手の時は両目
      this.lidRatio = K.lid < 1 ? (1 - (K.lidOther ?? K.lid)) / (1 - K.lid) : 1; this.vowel = K.vowel || this.vowel;
      keys.push([0, K.hand ? { hand: 1, pose } : {}], [0.45, { lid: K.lid, y: K.headY, z: K.headZ, mouth: K.mouth || 0 }], [hold, { hand: 0, hs: DOWN }], [hold + 0.25, { lid: 1, y: 0, z: 0, mouth: 0, blink: true }]);
      dur = hold + 1.0;
    } else if (name === 'yawn') {
      const Y = A.yawn, t1 = Y.in, t2 = Y.in + Y.hold;
      this.vowel = Y.vowel;
      // ゆっくり口を開けながら上を向いていき、口を閉じながら下を向いていく(じゅん 2026-11-23)。口と首と体を、同じ時間をかけて一緒に動かす
      const zs = this.rand() < 0.5 ? -1 : 1, n = 10, ez = (u) => u * u * (3 - 2 * u);
      for (let q = 1; q <= n; q++) { const u = ez(q / n); keys.push([t1 * q / n - t1 / n, { mouth: Y.open * u, y: Y.headY * u, z: -zs * Y.headZ * u, by: Y.bodyY * u, bz: zs * Y.bodyZ * u, bx: zs * Y.bodyX * u, br: u }]); }
      keys.push([t1 * 0.6, { lid: 0 }], [t1, { expr: Y.sleepy }]);
      for (let q = 1; q <= n; q++) { const u = 1 - ez(q / n), d = 1 - u; keys.push([t2 + Y.out * q / n - Y.out / n, { mouth: Y.open * u, y: Y.headY * u - Y.down * d, z: -zs * Y.headZ * u, by: Y.bodyY * u - Y.slump * d, bz: zs * Y.bodyZ * u, bx: zs * Y.bodyX * u, br: u }]); }
      const t3 = t2 + Y.out;
      // 手で口を隠す(Y.hand が 1 の時だけ。腕と「口を隠す手」の絵があるキャラ。F66): 口が開き始めたら上げ、閉じかけたら下ろす
      if (Y.hand) keys.push([t1 * Y.handUp, { hand: 1, pose: 'yawn' }], [t2 + Y.out * Y.handDown, { hand: 0, hs: DOWN }]);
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
    if (this.actName === 'yawn' && !this.actDef && this.c.acts.yawn.rub && !this._force && this.rand() < this.c.acts.yawn.rub) this._force = 'rubEye';          // あくびの後に目をこする
    const hadG = this.actG, wasLook = this.actLook; this.actG = false; this._forced = false; this.actLook = false; this.lookG = null; this.lookHz = null; this.lookZh = null;
    this.actHold = false; if (!this._force) { this.holdName = null; this._forceHold = false; }          // 次の合図(hold)が待っている時は、その印を消さない
    this.actName = null; this.actKeys = null; this.actDef = null; this._cu = null; this.actT.x = this.actT.z = this.actT.y = this.actT.by = this.actT.bz = this.actT.bx = this.actT.br = this.actT.mouth = this.actT.hand = this.actT.zoom = 0; this.recK = null; this.actT.lid = 1; this.expr = null;
    if (hadG && (this.g[0] || this.g[1])) this._shift(t, 0, 0, 'cam');
    // 顔の動きの後は、仕草の番を数え直さない(顔の動きを足しても、かしげ・うなずきの出る数が減らないように)。少し空けて、しばらくこちらを見る
    if (wasLook) { const K = this.c.acts.look; this.aNext = Math.max(this.aNext, t + K.after); this.gNext = t + this._r(this.c.gaze.camHold) * K.rest; }
    else this.aNext = t + this._r(this.c.acts.every);
    if (this._holdPending) { const [n, sd, pz] = this._holdPending; this._holdPending = null; this.hold(n, sd, pz); }
  }

  // ---- 顔の動き(F71)----
  _pickLook() {
    const L = this.c.acts.looks || {}; let sum = 0; for (const k in L) sum += L[k];
    if (sum <= 0) return null;
    let r = this.rand() * sum; for (const k in L) { r -= L[k]; if (r <= 0 && L[k] > 0) return k; }
    return null;
  }
  // 顔の動きの視線の的 look(カメラ = 0。目の単位)を変える。目は step で「的 − 首の向き × headWorth」へ跳ぶ(振り切り ±1)。だから
  //   大きく向く時 = 目が先に振り切りまで跳ぶ → 首が遅れてついて行く → 首が来た分だけ目が戻る / 首だけ動かす時 = 目は逆へ動いて的に残る(前庭動眼反射と同じ形)
  // 動かした量に応じてまばたき(_shift と同じ割合。0.25 より小さい跳び = 読む時の目 では出さない)。k = 割合に掛ける数(向いた先で目だけ動かす時は少なめ = まばたきだらけにしない)
  _look(t, gx, gy, k = 1) {
    const G = this.c.gaze, B = G.blink, L = this.lookG, a = Math.min(1, Math.hypot(gx - L[0], gy - L[1]));
    L[0] = gx; L[1] = gy;
    if (a >= B.from && this.rand() < k * lerp(B.chance[0], B.chance[1], clamp((a - B.from) / (B.to - B.from), 0, 1))) this._blink = true;
    this.fixNext = t + this._r(G.fix.every); this.fixP[0] = this.fixP[1] = 0; this.fixI = -1;
  }
  // 顔の動き name のキーを keys に足して、長さ(秒)を返す。sx = 向く側(±1)。数字は acts.look.<名前>
  _lookKeys(name, keys, sx) {
    const K = this.c.acts.look, P = K[name], W = this.c.gaze.headWorth, r = (a) => this._r(a), n = (a) => a[0] + Math.floor(this.rand() * (a[1] - a[0] + 1));
    const side = (v) => sx * Math.min(v, K.max), up = (v) => Math.min(v, K.maxUp), down = (v) => -Math.min(v, K.maxDown);
    let H = [0, 0], Z = 0;          // 今の首の的・足しているかしげ
    const az = this.poseT.az, tz = (v) => clamp(az + v, -K.maxZ, K.maxZ) - az;          // かしげ v(姿勢のかしげと合わせた量)を、上限 maxZ で止めた時の、足す量
    const eyes = (t, ex, ey, bk = K.blinkMid) => keys.push([t, { look: [W[0] * H[0] + ex, W[1] * H[1] + ey], bk }]);          // 目だけ: 首の向きから (ex, ey) の所を見る(bk = まばたきの出やすさに掛ける数)
    const head = (t, x, y, hz) => { H = [x, y]; keys.push([t, { x, y, z: -K.roll * x + Z, hz: hz || K.hz }]); };
    const tilt = (t, v, zh) => { Z = v === 0 ? 0 : tz(v); keys.push([t, { z: -K.roll * H[0] + Z, zh }]); };          // かしげる(v = 0 でまっすぐへ)。横向きのかしげ(roll)に足す
    const turn = (t, x, y, ex, ey, hz) => { H = [x, y]; eyes(t, ex, ey, 1); head(t + K.delay, x, y, hz); };          // 向く: 目が先・首が後。向いた先で、目は首から (ex, ey)
    const home = (t) => { const far = H[0] || H[1] || Z; Z = 0; keys.push([t, { look: [0, 0] }]); head(t + K.delay, 0, 0, this.lookHzEnd); return t + (far ? K.settle : 0.45); };          // こちらへ: 目が先に戻り、首が後
    this.lookHzEnd = P.hz || K.hz;
    let t = 0;
    if (name === 'eyesSide' || name === 'eyesUp') {
      const gx = sx * r(P.x), gy = r(P.y); eyes(0, gx, gy, 1); t = r(P.hold);
      if (this.rand() < P.again) { if (name === 'eyesSide') eyes(t, gx * r([0.45, 0.7]), gy + r([-0.2, 0.2])); else eyes(t, -gx * r([0.5, 1]), gy * r([0.85, 1])); t += r(P.hold) * 0.6; }
    } else if (name === 'eyesDown') {
      let gx = -sx * r(P.x); const gy = -r(P.y); eyes(0, gx, gy, 1);
      for (let i = n(P.n); i > 0; i--) { t += r(P.fix); gx += sx * r(P.step); eyes(t, gx, gy); }
      t += r(P.fix);
    } else if (name === 'peek') {
      turn(0, side(r(P.head)), 0, sx * r(P.eye), r(P.y), P.hz); t = r(P.hold);
    } else if (name === 'turnSide') {
      const e = sx * r(P.eye); turn(0, side(r(P.head)), r(P.y), e, 0); t = r(P.hold);
      if (this.rand() < P.again) eyes(t * r([0.4, 0.6]), e * r([0.2, 0.6]), r([-0.3, 0.3]));          // 向いた先で、目が 1 回動く
    } else if (name === 'turnScan') {
      turn(0, side(r(P.head)), 0, sx * 0.3, 0); t = r(P.first);
      const pts = [[-sx * r([0.2, 0.5]), r([-0.45, -0.15])], [sx * r([0.4, 0.7]), r([0.1, 0.4])], [sx * r([0, 0.25]), r([-0.5, -0.2])]];
      for (let i = 0, m = n(P.n); i < m; i++) { eyes(t, pts[i][0], pts[i][1]); t += r(P.hold); }
    } else if (name === 'sideEye') {
      turn(0, side(r(P.head)), 0, sx * r(P.eye), 0); t = r(P.hold);
      keys.push([t, { look: [0, 0], bk: K.blinkMid }]); t += r(P.back);          // 目だけこちらへ(首は横のまま)
      head(t, 0, 0); return t + K.settle;
    } else if (name === 'headAway') {
      keys.push([0, { look: [0, 0] }]); head(0, side(r(P.head)), r(P.y), P.hz); t = r(P.hold);          // 的はカメラのまま、首だけ動かす
      head(t, 0, 0, P.hz); return t + K.settle + 0.2;
    } else if (name === 'lookUp') {
      const e = sx * r(P.ex); turn(0, sx * r(P.x), up(r(P.head)), e, r(P.eye)); t = r(P.hold);
      if (this.rand() < P.again) eyes(t * r([0.45, 0.65]), -e, r(P.eye));          // 考えながら、目が反対側へ
    } else if (name === 'readDown') {
      const x0 = -sx * r(P.x), gy = -r(P.eye); turn(0, 0, down(r(P.head)), x0, gy); t = 0.35;
      for (let l = n(P.lines), y = gy; l > 0; l--, y -= 0.08) {
        let gx = x0; eyes(t, gx, y);
        for (let i = n(P.n); i > 0; i--) { t += r(P.fix); gx += sx * r(P.step); eyes(t, gx, y); }
        t += r(P.fix);
      }
    } else if (name === 'doubleTake') {
      eyes(0, sx * r(P.x), 0, 1); t = r(P.peek); keys.push([t, { look: [0, 0], bk: K.blinkMid }]); t += r(P.gap);
      turn(t, side(r(P.head)), 0, sx * r(P.eye), 0, P.hz); t += r(P.hold);
    } else if (name === 'lookAround') {
      turn(0, -side(r(P.head)), 0, -sx * r(P.eye), 0); t = r(P.hold) + 0.5;
      turn(t, side(r(P.head)), 0, sx * r(P.eye), 0); t += r(P.hold) + 0.6;
    } else if (name === 'tiltSmall' || name === 'tiltDeep') {
      tilt(0, -sx * r(P.z), P.zh); t = r(P.hold) + 0.4;
    } else if (name === 'tiltEyes') {
      tilt(0, -sx * r(P.z), P.zh); t = r(P.first);
      const upw = this.rand() < P.up, ex = upw ? sx * r([0.1, 0.35]) : sx * r(P.eye), ey = upw ? r(P.eye) : r([-0.1, 0.15]);
      eyes(t, ex, ey, 1); t += r(P.hold);
      if (this.rand() < P.again) { eyes(t, upw ? -ex : ex * r([0.4, 0.7]), upw ? ey * r([0.8, 1]) : ey + r([0.15, 0.35])); t += r(P.hold) * 0.7; }
      keys.push([t, { look: [0, 0], bk: K.blinkMid }]); t += r(P.back);          // 目だけ先にこちらへ(首はかしげたまま)
    } else if (name === 'tiltTurn') {
      const e = sx * r(P.eye); turn(0, side(r(P.head)), 0, e, 0); tilt(K.delay, -sx * r(P.z), P.zh); t = r(P.hold);
      if (this.rand() < P.back) { const t1 = t * r([0.4, 0.6]); keys.push([t1, { look: [0, 0], bk: K.blinkMid }]); t += 0.4; }          // 向いた先で、目だけこちらへ
    } else if (name === 'tiltGaze') {
      head(0, 0, -r(P.y), [0.8, 0.8]); tilt(0, -sx * r(P.z), P.zh); t = r(P.hold);          // 的はカメラのまま。あごを引いた分、目は上へ残る
    } else if (name === 'tiltSwap') {
      tilt(0, -sx * r(P.z), P.zh); t = r(P.hold) + 0.5;
      tilt(t, sx * r(P.z), P.zh); t += r(P.hold) + 0.7;
    }
    return home(t);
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
    this.lastT = t;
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
      const lk = this.mode === 'cam' && G.lookChance > 0 && this.rand() < G.lookChance ? this._pickLook() : null;
      if (lk) this._startAct(t, lk);          // 顔の動き(F71)。終わると、しばらくこちらを見る(_endAct)
      else if (this.mode === 'cam') {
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
        for (const n of ['x', 'z', 'y', 'by', 'bz', 'bx', 'br', 'mouth', 'lid', 'hand']) if (n in k) this.actT[n] = k[n];
        if (k.pose) { this.handPose = k.pose; this.handHz = 1.1; }
        if (k.hs) this.handHz = k.hs;
        if (k.look) this._look(t, k.look[0], k.look[1], k.bk);
        if (k.hz) this.lookHz = k.hz;
        if (k.zh) this.lookZh = k.zh;
        if (k.g) { this.actG = true; this._shift(t, k.g[0], k.g[1], 'cam'); }          // 仕草の中の視線(考える顔)。よそ見とは別扱い
        if ('expr' in k) this.expr = k.expr;
        if (k.blink) this._blink = true;
      }
      if (this.actDef) {          // データの仕草: 線の値をそのまま目標にする(下で、ばねの今の値にも入れる)
        const D = this.actDef, TR = D.tracks || {}, cu = this._cu = {};
        for (const k in TR) {
          const n = ACT_TRACKS[k]; if (!n || !TR[k].length) continue;
          const v = trackAt(TR[k], ta, trackRest(k));
          if (n === 'gx' || n === 'gy') { this.g[n === 'gx' ? 0 : 1] = v; this.actG = true; continue; }
          cu[n] = [v, (v - trackAt(TR[k], ta - 1 / 240, trackRest(k))) * 240];
          this.actT[n] = v;
        }
        let ex = null; for (const e of D.exprs || []) if (ta >= e[0] && ta < e[1]) ex = e[2];
        this.expr = ex;
        for (const b of D.blinks || []) if (b > this.actTa && b <= ta) this._blink = true;
        this.actTa = ta;
      }
      if (this.actHold && this.actI >= this.actKeys.length) {          // 保っている間: 視線をときどきゆっくり流す(止まって見えない)
        const K = this.c.acts.think;
        if (this.holdDrift == null) this.holdDrift = t + this._r([1.6, 2.6]);
        else if (t >= this.holdDrift) {
          const sx = this.holdSx; this.actG = true;
          this._shift(t, sx * K.gaze[0] * (0.55 + 0.45 * this.rand()), K.gaze[1] * (0.9 + 0.2 * this.rand()), 'cam');
          this.holdDrift = t + this._r([1.6, 2.6]);
        }
      }
      const actEnd = this.actHold ? t : this.actT0 + this.actDur;
      if (this.gNext < actEnd + 0.5) this.gNext = actEnd + 0.5;
      if (ta >= this.actDur) this._endAct(t);
    }
    const LH = this.lookHz, LZ = C.acts.look.zeta;          // 顔の動きの間は、首の速さをキーが決める
    follow(this.actS.x, this.actT.x, LH ? LH[0] : 1.3, LH ? LZ : 0.85, dt);
    follow(this.actS.z, this.actT.z, this.lookZh || 1.5, this.lookZh ? LZ : 0.8, dt);          // かしげの顔の動きの間は、かしげる速さもキーが決める
    follow(this.actS.y, this.actT.y, LH ? LH[1] : 3.2, LH ? LZ : 0.75, dt);
    follow(this.actS.by, this.actT.by, 0.8, 0.9, dt);
    follow(this.actS.bz, this.actT.bz, 0.8, 0.85, dt);
    follow(this.actS.bx, this.actT.bx, 0.8, 0.85, dt);
    follow(this.actS.br, this.actT.br, 0.9, 1.0, dt);
    follow(this.actS.mouth, this.actT.mouth, 1.3, 1.0, dt);
    follow(this.actS.hand, this.actT.hand, this.handHz || 1.1, 1.0, dt);          // 口を隠す手(あくび。0 = 下ろしたまま・1 = 口の前)
    follow(this.actS.zoom, this.actT.zoom, 0.9, 1.0, dt);          // 画面に寄る(データの仕草の zoom の行。終わると、行き過ぎずに戻る)
    follow(this.actS.lid, this.actT.lid, 7, 1.0, dt);          // まぶたはまばたきの速さで動かす(ゆっくり閉じると、開いた目 → 閉じ目の絵の入れ替わりが見える。ゆっくり下げたい所はキーを刻む)
    if (this._cu) for (const n in this._cu) { this.actS[n].x = this._cu[n][0]; this.actS[n].v = this._cu[n][1]; }
    if (!this.actDef) this._cu = null;

    // --- 固視微動: 小さく跳ぶ + じわっと流れる
    const F = G.fix;
    if (t >= this.fixNext) {
      if (this.mode === 'cam' && !busy && !(this.lookG && (this.lookG[0] || this.lookG[1]))) {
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
    let ex = this.g[0] + this.fixP[0] + dx - rc * (G.headGain[0] ? this.head[0].x / G.headGain[0] : 0);
    let ey = this.g[1] + this.fixP[1] + dy - rc * (G.headGain[1] ? this.head[1].x / G.headGain[1] : 0);
    if (this.lookG) {          // 顔の動き: 的 − 首の向き(振り切り ±1)
      ex = clamp(ex + this.lookG[0] - G.headWorth[0] * this.actS.x.x, -1, 1);
      ey = clamp(ey + this.lookG[1] - G.headWorth[1] * this.actS.y.x, -1, 1);
    }
    const ke = 1 - Math.exp(-dt / G.eyeTau);
    this.eye[0] += (ex - this.eye[0]) * ke; this.eye[1] += (ey - this.eye[1]) * ke;

    // --- 姿勢: 止まる → ふっと移る
    const P = C.pose, S = this.pose, T = this.poseT;
    for (const k in S) follow(S[k], T[k], P.hz, P.zeta, dt);

    const out = this.out;
    const xMax = this.actLook ? Math.max(0.9, C.acts.look.max) : 0.9;          // 顔の動きの間だけ、横は振り切り(±1)まで
    out.headX = clamp(S.ax.x + this.head[0].x + this.actS.x.x, -xMax, xMax);
    out.headY = clamp(S.ay.x + this.head[1].x + this.actS.y.x, -0.9, 0.9);
    const zMax = Math.max(0.9, C.acts.look.maxZ ?? 0.9);          // かしげの顔の動きだけが 0.9 の先(maxZ)まで出す。ほかの動きは 0.9 に届かない = 前と同じ値
    out.headZ = clamp(S.az.x + this.actS.z.x, -zMax, zMax);
    out.bodyX = clamp(S.bx.x + this.actS.bx.x, -0.8, 0.8);
    out.bodyY = clamp(this.actS.by.x, -0.8, 0.8);
    out.bodyZ = clamp(S.bz.x + this.actS.bz.x, -0.8, 0.8);
    out.breath = clamp(this.actS.br.x, 0, 1);          // 息を大きく吸う(胸のふくらみ。ふだんの呼吸より上なら、こちらが勝つ)
    out.eyeX = clamp(this.eye[0], -EYE_MAX, EYE_MAX); out.eyeY = clamp(this.eye[1], -EYE_MAX, EYE_MAX);          // ふだんのよそ見は ±1 の中(gaze.dirs)。その先は、データの仕草の gazeX・gazeY だけが使う
    out.still = P.still;
    out.blink = this._blink && !busy;
    out.expr = busy ? null : this.expr;
    out.mouth = clamp(this.actS.mouth.x, 0, 1); out.vowel = this.vowel; out.lid = clamp(this.actS.lid.x, 0, 1); out.lidOther = 1 - (1 - out.lid) * (this.lidRatio ?? 1);          // lidOther = 手の反対側の目(目をこする)
    out.zoom = clamp(this.actS.zoom.x, 0, 1);
    out.hand = clamp(this.actS.hand.x, 0, 1); out.handPose = this.handPose || 'yawn'; out.handSide = this.handSide || 'r';
    return out;
  }
}

// コードの仕草(tilt・nod・think・sigh・yawn・smile・tiltSmile)を、同じ動きになるデータの仕草に書き出す(tools/kf_act.py export)。
// 姿勢の移り変わり・よそ見・固視微動を止めた Human でその仕草を 1 回出し、出た値を 60 分の 1 秒おきに記録して、線が tol 以内で合うまでキーを足す。
// 向き・長さのくじ引きは rand で決まる(同じ rand なら同じ結果)
const ACT_LABELS = { tilt: 'かしげ', nod: 'うなずき', think: '考える顔', sigh: '深呼吸', yawn: 'あくび', smile: '微笑み', tiltSmile: 'かしげて微笑む' };
export function actToTracks(name, cfg, rand, { tol = 0.025, maxKeys = 48 } = {}) {
  const c = { ...(cfg || {}) }; c.acts = { ...(c.acts || {}), custom: undefined };
  const h = new Human(merge(c, { pose: { hold: [1e9, 1e9] }, gaze: { camHold: [1e9, 1e9], fix: { amp: [0, 0], drift: 0 } }, acts: { every: [1e9, 1e9] } }), rand);
  if (!(name in h.c.acts.list)) throw new Error('知らない仕草: ' + name);
  const dt = 1 / 60, S = [], OUT = { headX: 'headX', headY: 'headY', headZ: 'headZ', bodyX: 'bodyX', bodyY: 'bodyY', bodyZ: 'bodyZ', breath: 'breath', mouth: 'mouth', lid: 'lid', hand: 'hand', gazeX: 'eyeX', gazeY: 'eyeY' };
  const exprs = [], blinks = [];
  h.play(name);
  let dur = 0, ex = null;
  for (let i = 0; i < 60 * 60; i++) {
    const t = i * dt, o = h.step(dt, t, {});
    if (!h.actName) break;
    dur = h.actDur; S.push({ ...o });
    if (o.expr !== ex) { if (ex) exprs[exprs.length - 1][1] = +t.toFixed(3); if (o.expr) exprs.push([+t.toFixed(3), dur, o.expr]); ex = o.expr; }
    if (o.blink) blinks.push(+t.toFixed(3));
  }
  if (ex) exprs[exprs.length - 1][1] = +dur.toFixed(3);
  const tracks = {};
  for (const k in OUT) {
    const rest = trackRest(k), ys = S.map((o) => o[OUT[k]]);
    if (!ys.some((y) => Math.abs(y - rest) > 0.005)) continue;
    const key = (i) => [+(i * dt).toFixed(3), +ys[i].toFixed(3)];
    const at = new Set([0, ys.length - 1]);
    let keys;
    for (;;) {
      keys = [...at].sort((a, b) => a - b).map(key);
      let worst = -1, err = tol;
      for (let i = 0; i < ys.length; i++) { const e = Math.abs(trackAt(keys, i * dt, rest) - ys[i]); if (e > err) { err = e; worst = i; } }
      if (worst < 0 || at.size >= maxKeys) break;
      at.add(worst);
    }
    tracks[k] = keys;
  }
  const out = { label: ACT_LABELS[name] || name, dur: +dur.toFixed(3), weight: h.c.acts.list[name], tracks };
  if (tracks.mouth) out.vowel = h.vowel;
  if (tracks.hand) out.handPose = h.handPose;
  if (exprs.length) out.exprs = exprs;
  if (blinks.length) out.blinks = blinks;
  return out;
}
