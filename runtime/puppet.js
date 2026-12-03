// あいのパペット(依存なしの WebGL)。
// - レイヤーごとに格子メッシュを持ち、毎フレーム CPU で頂点を動かして描く
// - 透過は premultiplied alpha(ONE, ONE_MINUS_SRC_ALPHA)
// - 動きは rig.json の設定で決まる。パラメータは puppet.set(name, value)
// - puppet.update(dt) は同じ dt の列なら同じ結果(乱数は種つき)
import { armPoint, handAlpha, webShift } from './arms.js';
import { GesturePlayer, follow } from './gestures.js';
import { frameMix, frameQuad, fillQuad, shapeName } from './hand3d.js';
import { Human } from './human.js';
import { lin3, kfTable, kfEval, buildTree, syncTree, treePoint, warpAt, breathForm } from './deformers.js';
import { ROPE_DEFAULTS, makeRope, resetRope, stepRope, ropeDepth } from './rope.js';
import { mixHair } from './wardrobe.js';
export { mixHair };

const EYE_MAX = 1.5;
export const PARAMS = {
  breath:   { min: 0, max: 1, def: 0 },
  angleX:   { min: -1, max: 1, def: 0 },
  angleY:   { min: -1, max: 1, def: 0 },
  angleZ:   { min: -1, max: 1, def: 0 },
  // 体の向き(左右)。首の向き(angleX)とは別のパラメータ(rig.json の bodyWarp がある時だけ効く。首を振っても体は回らない)
  bodyX:    { min: -1, max: 1, def: 0 },
  // 体の前後(反る +・かがむ −)。首の上下(angleY)とは別のパラメータ(bodyWarp に縦のキー "0,±1" がある時だけ効く)
  bodyY:    { min: -1, max: 1, def: 0 },
  // 体の傾き(左右)。体ごと傾いて、頭の位置が横へ動く(rig.json の body.sway がある時だけ効く。ふだんの揺れ = auto.sway.bodyZ)
  bodyZ:    { min: -1, max: 1, def: 0 },
  // 1 より上 = ふだんより大きく開く(まばたきの後の跳ね。rig.json の auto.blink.bounce)
  eyeOpenL: { min: 0, max: 1.25, def: 1 },
  eyeOpenR: { min: 0, max: 1.25, def: 1 },
  // 目線: ふだんの動き(マウス追従・よそ見)は ±1(= eyes.iris.px。じゅんが選んだ幅 F26)のまま。仕草・外からの set だけ、その先 ±EYE_MAX まで出せる(思い出す時の見上げ・ちらっ)
  eyeX:     { min: -EYE_MAX, max: EYE_MAX, def: 0 },
  eyeY:     { min: -EYE_MAX, max: EYE_MAX, def: 0 },
  mouthOpen:{ min: 0, max: 1, def: 1 },
  // 黒目の変形(rig.json の irisFx がある時だけ効く)
  irisSize: { min: 0.5, max: 1.5, def: 1 },
  pupilSize:{ min: 0.3, max: 2, def: 1 },
  irisWobble:{ min: 0, max: 1, def: 0 },
  irisSwirl:{ min: 0, max: 1, def: 0 },
  irisPulse:{ min: 0, max: 1, def: 0 },
  // 腕(rig.json の arms。F39): 関節の角度(度。+ = 体の外へ上げる向き)と、手の差し替え hand(0 = 下ろした手・+1 = 開いた手・−1 = ピース)、前腕の縮み short(0〜0.8。前腕が手前へ向いて短く見える分)
  armR_shoulder: { min: -60, max: 180, def: 0 }, armR_elbow: { min: -182, max: 260, def: 0 }, armR_wrist: { min: -90, max: 180, def: 0 }, armR_hand: { min: -1, max: 1, def: 0 }, armR_short: { min: 0, max: 0.8, def: 0 }, armR_lift: { min: 0, max: 0.6, def: 0 }, armR_cover: { min: 0, max: 9, def: 0 }, armR_front: { min: 0, max: 9, def: 0 }, armR_h3d: { min: 0, max: 9, def: 0 }, armR_palm: { min: -2, max: 2, def: 0 }, armR_hsize: { min: -0.5, max: 1, def: 0 }, armR_sleeve: { min: 0, max: 1, def: 0 }, armR_hlen: { min: -1, max: 0.5, def: 0 },
  armL_shoulder: { min: -60, max: 180, def: 0 }, armL_elbow: { min: -182, max: 260, def: 0 }, armL_wrist: { min: -90, max: 180, def: 0 }, armL_hand: { min: -1, max: 1, def: 0 }, armL_short: { min: 0, max: 0.8, def: 0 }, armL_lift: { min: 0, max: 0.6, def: 0 }, armL_cover: { min: 0, max: 9, def: 0 }, armL_front: { min: 0, max: 9, def: 0 }, armL_h3d: { min: 0, max: 9, def: 0 }, armL_palm: { min: -2, max: 2, def: 0 }, armL_hsize: { min: -0.5, max: 1, def: 0 }, armL_sleeve: { min: 0, max: 1, def: 0 }, armL_hlen: { min: -1, max: 0.5, def: 0 },
  // hlen = 3D の手の長さ(手首 → 指先の向き)だけに足す割合(−0.7 = 3 割の長さ。手がこちらを向いて短く見える分。幅は変えない)
  // sleeve = 前腕の袖を、その姿専用の絵(layers の arm.swap = true。seg 'patch')に差し替える割合 0〜1。0 → 0.5 で専用の絵が今の袖の上に出て、0.5 → 1 で今の前腕の袖(arm_ で始まる、上腕以外の層と手首の袖口)が消える
  // 3D の手(rig.json の hand3d。runtime/hand3d.js): h3d = 0 今までの 2D の手 / n = hand3d.shapes の n 番目の指の形。palm = 手のひらの向き(0 = 手のひら正面・±0.5 = 真横・±1 = 手の甲。− = 小指の側がこちらへ来る回り方 = 拍手の向き)。hsize = 3D の手の大きさに足す割合(0 = 今の手の絵と同じ・0.2 = 1.2 倍。手首の切り口を中心に。手をこちらへ出した姿 = 手が大きく見える)
};

const ZERO2 = [0, 0];
const clamp = (v, a, b) => (v < a ? a : v > b ? b : v);
const lerp = (a, b, t) => a + (b - a) * t;
const smooth = (e0, e1, x) => { const t = clamp((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t); };
// 揺れの上限: L を超えた分だけ弱く押し戻す(超えた量の 2 乗。壁のように跳ね返さない)。
// 大きく振れた所で空気の抵抗を足す作りは、戻りがジワーっと遅くなるのでやめた(じゅん 2026-11-20「ジワーはいらん」)
const wallF = (q, v, L, K) => {
  if (!(L > 0)) return 0;
  const e = Math.abs(q) - L;
  return e > 0 ? -Math.sign(q) * K * 4 * e * e / L : 0;
};

// 首振りの写し(擬似 3D)。Live2D のキーフォームと同じ考え方で、正面と「いっぱいに向いた時」の間を a(0..1)でつなぐ。
// keys = [[元の位置, いっぱいに向いた時の位置], ...](頭の楕円の半径を 1 とした座標。目標の動画を測って決める)
// 節の間は折り返さない 3 次エルミート(PCHIP)。edgeSlope が 1 なら両端の傾きを 1 にして輪郭線の太さを保つ
// 節の外(髪の外側など)は端と同じだけ平行移動。sg = -1 で左右を鏡写し(逆へ向く時)
function buildTurn(keys, a, sg, edgeSlope) {
  const xs = keys.map((k) => k[0]), ys = keys.map((k) => k[0] + (k[1] - k[0]) * a);
  const n = xs.length, sec = [], ms = new Array(n).fill(0);
  for (let i = 0; i < n - 1; i++) sec.push((ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]));
  for (let i = 1; i < n - 1; i++) ms[i] = sec[i - 1] * sec[i] > 0 ? 2 * sec[i - 1] * sec[i] / (sec[i - 1] + sec[i]) : 0;
  ms[0] = clamp(edgeSlope ?? sec[0], 0, 2.8 * sec[0]);
  ms[n - 1] = clamp(edgeSlope ?? sec[n - 2], 0, 2.8 * sec[n - 2]);
  return { a, sg, xs, ys, ms };
}
function turnMap(T, u) {
  u *= T.sg;
  const { xs, ys, ms } = T, n = xs.length;
  let r;
  if (u <= xs[0]) r = u + (ys[0] - xs[0]);
  else if (u >= xs[n - 1]) r = u + (ys[n - 1] - xs[n - 1]);
  else {
    let i = 0;
    while (u > xs[i + 1]) i++;
    const h = xs[i + 1] - xs[i], s = (u - xs[i]) / h, s2 = s * s, s3 = s2 * s;
    r = (2 * s3 - 3 * s2 + 1) * ys[i] + (s3 - 2 * s2 + s) * h * ms[i] + (-2 * s3 + 3 * s2) * ys[i + 1] + (s3 - s2) * h * ms[i + 1];
  }
  return r * T.sg;
}

// 口パクの絵の「口の穴」の大きさ [幅, 高さ](絵の画素)。縁の肌(絵の端の色に近い明るい所)でない、赤い・暗い所の箱
function mouthHole(img) {
  const cv = document.createElement('canvas');
  cv.width = img.width; cv.height = img.height;
  const g = cv.getContext('2d', { willReadFrequently: true });
  g.drawImage(img, 0, 0);
  const d = g.getImageData(0, 0, img.width, img.height).data;
  let x0 = 1e9, y0 = 1e9, x1 = -1, y1 = -1;
  for (let y = 0; y < img.height; y++) for (let x = 0; x < img.width; x++) {
    const i = (y * img.width + x) * 4;
    if (d[i + 3] > 128 && (d[i] - d[i + 1] > 45 || d[i] + d[i + 1] + d[i + 2] < 420)) { x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y); }
  }
  return x1 < 0 ? null : [x1 - x0 + 1, y1 - y0 + 1];
}

// 絵の不透明な所の箱 [x0, y0, x1, y1](絵の中の座標)。x の範囲を絞れる
function alphaBox(img, xa = 0, xb = img.width) {
  const cv = document.createElement('canvas');
  cv.width = img.width; cv.height = img.height;
  const g = cv.getContext('2d', { willReadFrequently: true });
  g.drawImage(img, 0, 0);
  const d = g.getImageData(0, 0, img.width, img.height).data;
  let x0 = 1e9, y0 = 1e9, x1 = -1, y1 = -1;
  for (let y = 0; y < img.height; y++) for (let x = Math.max(0, xa); x < Math.min(img.width, xb); x++) {
    if (d[(y * img.width + x) * 4 + 3] > 48) { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }
  }
  return x1 < 0 ? null : [x0, y0, x1 + 1, y1 + 1];
}

// 種つき乱数(mulberry32)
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

// 1 次元のなめらかなノイズ(-1..1)。種つきの格子値をコサインで補間、2 オクターブ
function makeNoise(rand) {
  const N = 256, tab = new Float32Array(N);
  for (let i = 0; i < N; i++) tab[i] = rand() * 2 - 1;
  const base = (x) => {
    const i = Math.floor(x), f = x - i;
    const a = tab[((i % N) + N) % N], b = tab[(((i + 1) % N) + N) % N];
    const u = (1 - Math.cos(f * Math.PI)) * 0.5;
    return a + (b - a) * u;
  };
  return (x) => (base(x) * 0.7 + base(x * 2.3 + 17.1) * 0.3);
}

const VS = `
attribute vec2 aPos;
attribute vec2 aRest;
attribute vec2 aUV;
attribute vec2 aClip;
uniform vec2 uCanvas;
uniform vec2 uOrigin;
varying vec2 vUV;
varying vec2 vRest;
varying vec2 vClip;
void main() {
  vUV = aUV;
  vRest = aRest;
  vClip = aClip;
  vec2 c = (aPos - uOrigin) / uCanvas * 2.0 - 1.0;
  gl_Position = vec4(c.x, -c.y, 0.0, 1.0);
}`;

const FS = `
#ifdef GL_FRAGMENT_PRECISION_HIGH
precision highp float;
#else
precision mediump float;
#endif
uniform sampler2D uTex;
uniform float uBias;
uniform float uAlpha;
uniform float uMaskOnly;
uniform float uEdgeCut;
uniform sampler2D uMask;
uniform float uUseMask;
uniform vec4 uMaskRect;
uniform vec2 uMaskOff;
uniform vec4 uFadeRect[3];
uniform float uFadeMul[3];
uniform float uTone;
uniform vec4 uToneP;
uniform vec4 uToneQ;
uniform vec3 uToneTo;
uniform float uUseClip;
uniform vec4 uClipC;
uniform vec4 uClipR;
uniform float uClipSplit;
uniform float uUseRamp;
uniform vec4 uRamp;
uniform vec2 uRampT;
varying vec2 vUV;
varying vec2 vRest;
varying vec2 vClip;
void main() {
  vec4 c = texture2D(uTex, vUV, uBias);
  if (uTone > 0.5 && c.a > 0.0) {
    // 色の調整(rig.json の color。絵は書き換えず、描く時にかける)。uToneP = 明るく・彩度・影の持ち上げ・線にかける割合、uToneQ = 線の明るさの範囲 [lo, hi]・影を寄せる先の明るさ
    vec3 k = c.rgb / c.a;
    float l = dot(k, vec3(0.299, 0.587, 0.114));
    float w = mix(uToneP.w, 1.0, smoothstep(uToneQ.x, uToneQ.y, l));
    vec3 t = min(k * (1.0 + uToneP.z * max(uToneQ.z - l, 0.0) / max(l, 0.05)), vec3(1.0));   // 暗い所ほど持ち上げる(色の比は保つ = 濁らない)
    t = mix(t, uToneTo, uToneP.x);                                                             // 全体を明るい色へ寄せる
    t = mix(vec3(dot(t, vec3(0.299, 0.587, 0.114))), t, uToneP.y);                             // 彩度
    c.rgb = clamp(mix(k, t, w), 0.0, 1.0) * c.a;
  }
  float a = uAlpha;
  for (int i = 0; i < 3; i++) {
    vec4 r = uFadeRect[i];
    if (vRest.x >= r.x && vRest.y >= r.y && vRest.x <= r.z && vRest.y <= r.w) a *= uFadeMul[i];
  }
  // 前腕を途中で分けて描く(armFx.frontSplit): 元の位置の座標で、肘 0 → 手首 1 の位置 t が uRampT の間で 0 → 1
  if (uUseRamp > 0.5) a *= smoothstep(uRampT.x, uRampT.y, dot(vRest - uRamp.xy, uRamp.zw));
  c *= mix(1.0, step(0.6, c.a), uEdgeCut);
  c *= a;
  if (uUseMask > 0.5) {
    // 白目の縁は 1 画素単位のギザギザなので、まわり 5 点の平均でなめらかに抜く
    vec2 mp = vRest + uMaskOff - uMaskRect.xy;
    float m = texture2D(uMask, mp / uMaskRect.zw).a * 0.4;
    m += texture2D(uMask, (mp + vec2(0.9, 0.0)) / uMaskRect.zw).a * 0.15;
    m += texture2D(uMask, (mp - vec2(0.9, 0.0)) / uMaskRect.zw).a * 0.15;
    m += texture2D(uMask, (mp + vec2(0.0, 0.9)) / uMaskRect.zw).a * 0.15;
    m += texture2D(uMask, (mp - vec2(0.0, 0.9)) / uMaskRect.zw).a * 0.15;
    c *= smoothstep(0.2, 0.8, m);
  }
  if (uUseClip > 0.5) {
    // 瞳孔・ハイライトの層は、黒目の楕円で切る(黒目の縁の外へ出さない)。vClip = 虹彩の元の位置の座標。uClipR = 楕円の半径と、切り始め・切り終わりの比
    vec2 cc = vClip.x >= uClipSplit ? uClipC.zw : uClipC.xy;
    c *= 1.0 - smoothstep(uClipR.z, uClipR.w, length((vClip - cc) / uClipR.xy));
  }
  if (uMaskOnly > 0.0 && c.a < uMaskOnly) discard;          // 形だけ描く時(ステンシル。arm.onto): 濃さが uMaskOnly より薄い所は描かない
  gl_FragColor = c;
}`;

// 色替えの計算(シェーダーの rcTint と同じ式。テストと道具が使う)。色は 0〜1 の [r, g, b]
export function hexRgb(h) { const s = String(h).replace('#', ''); return [0, 2, 4].map((i) => parseInt(s.slice(i, i + 2), 16) / 255); }
export function rgbHex(c) { return '#' + c.map((v) => Math.round(Math.min(1, Math.max(0, v)) * 255).toString(16).padStart(2, '0')).join(''); }
export function rcLum(c) { return c[0] * 0.299 + c[1] * 0.587 + c[2] * 0.114; }
export function rcTint(col, b, l) { return col.map((v) => v * (l / Math.max(b, 0.001))); }
// 1 画素の色替え: k = 元の色、mask = [R, G, B](0〜1。B = ニットだけの陰の濃さ ÷ 2。0 = 無し)、groups = [{ col, base } | null, …](ch 0・1)
// 印が 1 の所 = 選んだ色 × 陰(明るさ ÷ base の明るさ)。印が 1 より小さい所(境目の混ざった画素。F75)= 元の色 + 印 × (選んだ色 − base) × ニットだけの陰
// (元の色の中のニットの分だけを入れ替える。mix で混ぜると (1 − 印) × 元の色 の中に元のニットの色が残り、色を替えた時に明るい縁になった)
export function recolorPixel(k, mask, groups) {
  let o = k.slice();
  const l = rcLum(k);
  groups.forEach((g, ch) => {
    if (!g) return;
    const m = mask[ch] || 0, b = rcLum(g.base);
    if (m <= 0) return;
    const s = ch === 0 && mask[2] > 0 ? mask[2] * 2 : l / Math.max(b, 0.001), t = rcTint(g.col, b, l);
    const w = m >= 1 ? 1 : m <= 0.85 ? 0 : ((m - 0.85) / 0.15) ** 2 * (3 - 2 * (m - 0.85) / 0.15);      // smoothstep(0.85, 1, m)
    o = o.map((v, i) => { const x = v + m * (g.col[i] - g.base[i]) * s; return x + (t[i] - x) * w; });
  });
  return o.map((v) => Math.min(1, Math.max(0, v)));
}

// 色替えの層だけを描くシェーダー(rig.json の recolor で色を替えている間だけ使う)。いつものシェーダー FS は 1 文字も変えない
// (FS に分岐を足すだけで、首を振った姿の縮めた絵の読み方が変わり、色替えの無いモデルの絵が 70 画素ほど 1〜4 だけ変わった = 別のプログラムに分けた)
const FS_RC = FS.replace('varying vec2 vUV;', `uniform float uUseRc;
uniform sampler2D uRcTex;
uniform vec2 uRcOn;
uniform vec3 uRcCol0;
uniform vec3 uRcCol1;
uniform vec2 uRcBase;
uniform vec3 uRcBK0;
uniform vec3 uRcBK1;
varying vec2 vUV;
// 色替え(rig.json の recolor): 色 = 選んだ色 × 陰の濃さ(画素の明るさ ÷ 元の色の明るさ b)。tools/kf_haircolor.py と同じ考え
vec3 rcTint(vec3 col, float b, float l) {
  return col * (l / max(b, 0.001));
}`).replace('  float a = uAlpha;', `  if (uUseRc > 0.5 && c.a > 0.0) {
    // 色替え: 印の絵(層と同じ大きさ。R = 1 つ目の組・G = 2 つ目の組)の値で、元の色と替えた色を混ぜる
    vec4 m = texture2D(uRcTex, vUV, uBias);
    vec3 k = c.rgb / c.a;
    float l = dot(k, vec3(0.299, 0.587, 0.114));
    // 印が 1 の所は 選んだ色 × 陰。境目の混ざった画素(印 < 1)は、元の色のニットの分だけを入れ替える(B = ニットだけの陰 ÷ 2。recolorPixel と同じ式。F75)
    float s0 = m.b > 0.0 ? m.b * 2.0 : l / max(uRcBase.x, 0.001), s1 = l / max(uRcBase.y, 0.001);
    // 印 0.85〜1 の間は 2 つの式をなめらかにつなぐ(絵を縮めて読むと、印の値もにじむため)
    if (uRcOn.x > 0.5 && m.r > 0.0) k = mix(k + m.r * (uRcCol0 - uRcBK0) * s0, rcTint(uRcCol0, uRcBase.x, l), smoothstep(0.85, 1.0, m.r));
    if (uRcOn.y > 0.5 && m.g > 0.0) k = mix(k + m.g * (uRcCol1 - uRcBK1) * s1, rcTint(uRcCol1, uRcBase.y, l), smoothstep(0.85, 1.0, m.g));
    c.rgb = clamp(k, 0.0, 1.0) * c.a;
  }
  float a = uAlpha;`);

function compile(gl, type, src) {
  const s = gl.createShader(type);
  gl.shaderSource(s, src);
  gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
  return s;
}

function loadImage(url) {
  return new Promise((res, rej) => {
    const img = new Image();
    img.onload = () => res(img);
    img.onerror = () => rej(new Error('画像を読めません: ' + url));
    img.src = url;
  });
}

// 3D の手の絵と情報を読む(rig.json の "hand3d": { file: "hand3d/hand3d.json", … }。無いキャラは null = 今までどおり 2D の手だけ)。Puppet の opts.hand3d に渡す(道具 kf_cdp.py も同じ物を呼ぶ)
export async function loadHand3d(base, rig) {
  const H = rig.hand3d;
  if (!H || !H.file || H.on === false) return null;
  const dir = H.file.replace(/[^/]*$/, ''), meta = await fetch(base + H.file).then((r) => r.json());
  const names = H.shapes.filter((n) => meta.shapes[n]);
  const imgs = await Promise.all(names.map((n) => loadImage(base + dir + meta.shapes[n].file)));
  return { meta, images: Object.fromEntries(names.map((n, i) => [n, imgs[i]])) };
}

// 色替えの印の絵を読む(rig.json の "recolor": { groups: { <組>: { ch: 0|1, base: "#rrggbb", label } }, layers: { <層>: "<印の絵>" } })。
// 印の絵は層の絵と同じ大きさで、R = ch 0 の組・G = ch 1 の組の混ぜる割合。無いキャラは null = 今までどおり(描き方は 1 画素も変わらない)。Puppet の opts.recolor に渡す
export async function loadRecolor(base, rig) {
  const R = rig.recolor;
  if (!R || !R.layers) return null;
  const names = Object.keys(R.layers);
  const imgs = await Promise.all(names.map((n) => loadImage(base + R.layers[n])));
  return Object.fromEntries(names.map((n, i) => [n, imgs[i]]));
}

// 髪を別のモデルから持って来る(F75。runtime/wardrobe.js)。hairBase = 髪のモデルのフォルダ("models/ai5/")。C = 服のモデル(読んだ後の model・rig)。
// 髪の層の絵は C のフォルダから見た "../<髪のモデル>/layers/…" で読む。返す物は mixHair と同じ { model, rig, cut }
export async function loadHair(base, hairBase, model, rig, get = (u) => fetch(u).then((r) => r.json())) {
  const [hm, hr, wd] = await Promise.all([get(hairBase + 'model.json'), get(hairBase + 'rig.json'), get(base + '../wardrobe.json')]);
  if (typeof hr.cubism === 'string') hr.cubism = await get(hairBase + hr.cubism);
  return mixHair({ model, rig }, { model: hm, rig: hr }, wd.hairLayers, '../' + hairBase.split('/').filter(Boolean).pop() + '/');
}

// 持って来た髪の層の絵を、服のモデルの印の絵で削る(rig.json の hairSwap.cut。サンタ帽の下の後ろ髪)。絵の代わりにキャンバスを返す
export function cutLayer(img, L, mask, cut) {
  const cv = document.createElement('canvas');
  cv.width = img.width; cv.height = img.height;
  const g = cv.getContext('2d'), sx = img.width / L.w, sy = img.height / L.h;
  g.drawImage(img, 0, 0);
  g.globalCompositeOperation = 'destination-out';
  g.drawImage(mask, (cut.x - L.x) * sx, (cut.y - L.y) * sy, mask.width * sx, mask.height * sy);
  return cv;
}

export async function loadPuppet(canvas, opts = {}) {
  const base = opts.modelBase || 'models/ai/';
  let [model, rig] = await Promise.all([
    fetch(base + 'model.json').then((r) => r.json()),
    fetch(base + 'rig.json').then((r) => r.json()),
  ]);
  // デフォーマとキーフォームは別のファイルに置ける(rig.json の "cubism": "cubism.json"。道具 tools/kf_tool.py が書く)
  if (typeof rig.cubism === 'string') rig.cubism = await fetch(base + rig.cubism).then((r) => r.json());
  // 体のデフォーマ(rig.json の "bodyWarp": "body.json"。道具 tools/kf_body.py が書く)
  if (typeof rig.bodyWarp === 'string') rig.bodyWarp = await fetch(base + rig.bodyWarp).then((r) => r.json());
  // 髪を別のモデルから(opts.hairBase。無い時・自分と同じ時は今までどおり)
  let cut = null;
  if (opts.hairBase && opts.hairBase !== base) ({ model, rig, cut } = await loadHair(base, opts.hairBase, model, rig));
  const images = await Promise.all(model.layers.map((l) => loadImage(base + l.file)));
  if (cut) { const i = model.layers.findIndex((l) => l.name === cut.layer); images[i] = cutLayer(images[i], model.layers[i], await loadImage(base + cut.mask), cut); }
  const hand3d = await loadHand3d(base, rig);
  if (hand3d) opts = { ...opts, hand3d };
  const recolor = await loadRecolor(base, rig);
  if (recolor) opts = { ...opts, recolor };
  return new Puppet(canvas, model, rig, images, opts);
}

export class Puppet {
  constructor(canvas, model, rig, images, opts = {}) {
    this.canvas = canvas;
    this.model = model;
    this.rig = rig;
    this.W = model.canvas.w;
    this.H = model.canvas.h;
    this.clearColor = opts.clearColor || [0, 0, 0, 0];
    this.cameraGaze = !!(rig.auto && rig.auto.cameraGaze && rig.auto.cameraGaze.on);
    this.gest = new GesturePlayer(rig.gestures);
    // モデルごとの既定値(例: 口を閉じた絵が元なら mouthOpen は 0)
    for (const [k, v] of Object.entries(rig.defaults || {})) if (k in PARAMS) PARAMS[k].def = v;
    const ctxOpts = { alpha: true, premultipliedAlpha: true, stencil: true, antialias: false, preserveDrawingBuffer: true };
    const gl = canvas.getContext('webgl2', ctxOpts) || canvas.getContext('webgl', ctxOpts);
    if (!gl) throw new Error('WebGL が使えません');
    this.gl = gl;
    this._initGL();
    this._h3dSrc = opts.hand3d || null;
    this._buildLayers(images);
    this._buildRecolor(opts.recolor);
    // 最初の色(groups.<組>.start。じゅんが選んだ色で始める。base は絵の元の色のまま)
    if (this.rcProg) for (const [n, G] of Object.entries(this.rig.recolor?.groups || {})) if (G.start) this.setRecolor(n, G.start);
    this._buildStickers(images);
    this._buildKf();
    for (const g of Object.keys(rig.color || {})) this.setColor(g);
    // 眉を表情ごとに動かす(rig.json の brows)。口パクの母音(rig.json の visemes)
    this._browCfg = rig.brows ? this.byName[rig.brows.layer]?.cfg : null;
    this.vowel = 'a';
    // 口パクの絵ごとの、口の穴の大きさ(モデルの px)。形の切り替えをなめらかにする時に、絵どうしの大きさをそろえるのに使う
    this.visNat = {};
    if (rig.visemes) {
      model.layers.forEach((l, i) => {
        if (!Object.values(rig.visemes.shapes).some((sh) => sh.layer === l.name)) return;
        const h = mouthHole(images[i]), sx = l.w / images[i].width, sy = l.h / images[i].height;
        this.visNat[l.name] = h ? [h[0] * sx, h[1] * sy] : [rig.visemes.area[2] * 2, rig.visemes.area[3] * 2];
      });
    }
    // 口の部品(rig.json の mouthParts。tools/kf_mouthparts.py add が書く): 部品の層に印を付ける(on: false の間は出さない)
    for (const [part, name] of Object.entries(rig.mouthParts?.layers || {})) if (this.byName[name]) this.byName[name].cfg.mouthPart = part;
    // 表情のモーフ(rig.json の exprMorph。tools/kf_expr.py morph が書く): 素の目・眉と表情の目の絵を、途中で同じ形にそろえる格子の場
    this.morph = null;
    const MO = rig.exprMorph;
    if (MO && MO.on !== false) {
      const num = (t) => Float32Array.from(t.split(','), Number);
      this.morph = { box: MO.box, cols: MO.cols, rows: MO.rows, swap: MO.swap ?? 0.5, ex: {} };
      for (const [n, e] of Object.entries(MO.exprs)) {
        this.morph.ex[n] = { fwd: num(e.fwd), inv: num(e.inv), layers: e.layers };
        for (const name of e.layers) if (this.byName[name]) this.byName[name].cfg.morphArt = n;
      }
      for (const name of MO.base || []) if (this.byName[name]) this.byName[name].cfg.morphBase = true;
    }
    // まぶたのデフォーマ(rig.json の eyes.lid。F61): 層ごとの役(upper 上まつげ・lower 下まつげ・white 白目・iris 黒目)
    if (rig.eyes?.lid && rig.eyes.lid.on !== false) for (const [part, names] of Object.entries(rig.eyes.lid.parts)) for (const name of names) if (this.byName[name]) this.byName[name].cfg.lid = part;
    for (const [name, cfg] of Object.entries(rig.drops || {})) if (this.byName[name] && cfg.pivots) this.byName[name].cfg.drop = name;      // しずく(涙の粒)の層
    this.reset(opts.seed ?? 1);
  }

  // ---------- 外から触る口 ----------
  set(name, value) {
    if (!(name in PARAMS)) throw new Error('不明なパラメータ: ' + name);
    const p = PARAMS[name];
    this.manual[name] = clamp(+value, p.min, p.max);
    this.values[name] = this.manual[name];
  }
  get(name) { return this.values[name]; }
  release(name) { delete this.manual[name]; }
  releaseAll() { this.manual = {}; }
  isManual(name) { return name in this.manual; }

  // ---- 表情をパーツの変形で作る(rig.json の exprDeform { on }・exprParams・expressions.<名前>.params / deform) ----
  // params のある表情は、絵(show / hide)を入れ替えず、素の部品を変形させる。deform { show, hide } = 変形でも入れ替える物だけ(丸い口・ほお紅など)
  _exDeform(e) { const D = this.rig.exprDeform; return !!(D && D.on !== false && e.params && e.deform) && !(this.morph && this._exName(e) in this.morph.ex); }
  _exName(e) { if (!this._exNames) this._exNames = new Map(Object.entries(this.rig.expressions || {}).map(([n, x]) => [x, n])); return this._exNames.get(e); }
  _exShow(e) { return this._exDeform(e) ? e.deform.show || [] : e.show || []; }
  _exHide(e) { return this._exDeform(e) ? e.deform.hide || [] : e.hide || []; }

  // モーフの場のずれ(格子の双一次補間)。out に [dx, dy]
  _morphAt(F, x, y, out) {
    const M = this.morph, [x0, y0, x1, y1] = M.box, c = M.cols, r = M.rows;
    const u = clamp((x - x0) / (x1 - x0), 0, 1) * c, v = clamp((y - y0) / (y1 - y0), 0, 1) * r;
    const i = Math.min(c - 1, Math.floor(u)), j = Math.min(r - 1, Math.floor(v)), fu = u - i, fv = v - j, a = (j * (c + 1) + i) * 2, b = a + (c + 1) * 2;
    const w00 = (1 - fu) * (1 - fv), w10 = fu * (1 - fv), w01 = (1 - fu) * fv, w11 = fu * fv;
    out[0] = F[a] * w00 + F[a + 2] * w10 + F[b] * w01 + F[b + 2] * w11;
    out[1] = F[a + 1] * w00 + F[a + 3] * w10 + F[b + 1] * w01 + F[b + 3] * w11;
  }
  _isMorph(n) { return !!(this.morph && this.morph.ex[n]); }
  // その表情の目の絵を出すか: モーフの表情のうち重みがいちばん大きく、swap を越えている時。
  // 表情から表情へ(重みの合計が大きいまま)の時は、素の目へ戻らず、大きい方の絵を出す(途中で細い素の眉に戻って眉が消えて見えるのを防ぐ)
  _morphShown(n) {
    let top = null, tw = 0, sum = 0;
    for (const k in this.morph.ex) { const w = this._ew(k, 'eye'); sum += w; if (w > tw) { tw = w; top = k; } }
    return top === n && (tw >= this.morph.swap || sum >= 0.75);
  }
  // レイヤーごとの表情の重み。モーフの表情の目・眉の絵は、形がそろった所(swap)で 1 回だけ切り替える(重ねない)
  _ewL(n, name) {
    const part = this._exprPart(name);
    if (this._isMorph(n) && (part === 'eye' || part === 'brow')) return this._morphShown(n) ? 1 : 0;
    return this._ew(n, part);
  }

  // ---- 表情の重み ----
  // rig.json の exprCurve が無い(か on: false): 重みは 1 次の指数(exprTau 秒)。全部の部品が同時
  // exprCurve { tau, delay: { 部品: 秒 }, parts: { 部品: [レイヤー名に含まれる文字, ...] } }: 2 段の指数(= 2 次の臨界減衰。出だしがゆっくり)で、
  //   部品(目・眉・口)ごとに delay 秒遅れて切り替わる。parts に当たらないレイヤー・ほっぺ・黒目以外は遅れ 0
  _exprCurve() { const c = this.rig.exprCurve; return c && c.on !== false ? c : null; }
  _exprPart(name) {
    const C = this._exprCurve();
    if (!C || !name) return 'other';
    const m = this._exprPartMemo || (this._exprPartMemo = {});
    if (!(name in m)) {
      m[name] = 'other';
      for (const [part, keys] of Object.entries(C.parts || {})) if (keys.some((k) => name.includes(k))) { m[name] = part; break; }
    }
    return m[name];
  }
  // 部品ごとの重み(part を省くと遅れ 0 の重み)
  _ew(n, part) {
    if (!this.exprP) return this.exprW[n] || 0;
    this._exprSync();
    return (this.exprP[part] || this.exprP.other).w2[n] || 0;
  }
  // 今の exprW(外から直接書かれた値も)に、部品の重みを全部そろえる
  _exprSnap() {
    const C = this._exprCurve();
    this.exprQ = [[-1e9, this.exprTarget]];
    this.exprP = null;
    if (C) {
      this.exprP = {};
      for (const part of ['other', ...Object.keys(C.delay || {})]) this.exprP[part] = { w1: { ...this.exprW }, w2: { ...this.exprW } };
    }
    this._exprShadow = { ...this.exprW };
  }
  _exprSync() {
    const sh = this._exprShadow;
    for (const n in this.exprW) if (this.exprW[n] !== sh[n]) { this._exprSnap(); return; }
  }
  // 組み合わせの表情(expressions.<名前>.mix = { eye, brow, mouth, other: ほかの表情の名前 }): 自分の絵は持たず、部品ごとに、ほかの表情を出す
  //   (例 jito = 目と眉は half(ジト目)・口は sad2(への字))。書いていない部品は other、other も無ければ ふつう。exprCurve が無いキャラは other だけ
  _exprMix(name, part) { const m = name && this.rig.expressions[name]?.mix; return m ? m[part] ?? m.other ?? null : name; }
  _exprStep(dt) {
    const C = this._exprCurve();
    if (!C) {
      const ke = 1 - Math.exp(-dt / (this.rig.exprTau || 0.08)), tg = this._exprMix(this.exprTarget, 'other');
      for (const n in this.exprW) this.exprW[n] += ((n === tg ? 1 : 0) - this.exprW[n]) * ke;
      return;
    }
    if (!this.exprP) this._exprSnap(); else this._exprSync();
    const Q = this.exprQ;
    if (Q[Q.length - 1][1] !== this.exprTarget) Q.push([this.time, this.exprTarget]);
    while (Q.length > 1 && Q[1][0] <= this.time - 2) Q.shift();
    for (const part in this.exprP) {
      const d = part === 'other' ? 0 : C.delay[part] || 0, P = this.exprP[part];
      const k = 1 - Math.exp(-dt / ((C.tauPart && C.tauPart[part]) || C.tau));      // tauPart: 部品ごとの速さ(口は速く、目・ほっぺはゆっくり)
      let tgt = Q[0][1];
      for (const [t0, name] of Q) if (t0 <= this.time - d) tgt = name;
      tgt = this._exprMix(tgt, part);
      for (const n in this.exprW) {
        P.w1[n] += ((n === tgt ? 1 : 0) - P.w1[n]) * k;
        P.w2[n] += (P.w1[n] - P.w2[n]) * k;
      }
    }
    for (const n in this.exprW) this.exprW[n] = this.exprP.other.w2[n];
    this._exprShadow = { ...this.exprW };
  }

  // ---- 口の部品(rig.json の mouthParts。F49。じゅん「口のデフォーマはまだだっけ?」) ----
  // 口を、母音ごとの 1 枚絵の入れ替えでなく、部品(閉じた口の線 line・口の中 inner・舌 tongue・上の歯 teeth・線の下の光 gloss)を曲げて作る。絵は 開いた口(あ)と 閉じた口 の 2 つだけ。
  //   cx = 口の真ん中 x、hinge = 付け根の高さ(閉じた口の線の、真ん中の高さ。ここから上は上へ・下は下へ開く)
  //   line  { hw, curve[] } = 閉じた口の線: 半分の幅・線の高さ(u = −1〜1 を等分した点)
  //   inner { cx, hw, up, down, top[], bottom[] } = 開いた口(あ)の形: 半分の幅・付け根から上の端 / 下の端まで・上の縁と下の縁の高さ(付け根から。u ごと)
  //   geom.<母音> = [[開き, 半分の幅, 上へ, 下へ], …](px。今の口パクの絵から測った口の穴の大きさ)。開き 0 = [線の半分の幅, 0, 0](閉じた口)。間は線でつなぐ
  //   flat.<形> = この開きで、付け根の線の反りを 0 にする(細い口では反りが強く出て、上が平らな「おわん形」になる。あくびの丸い口用)
  //   teeth.<母音> = 歯を出すか(う・お の口は歯が見えない)、bendOpen = 開ききった時に、付け根の線の反りをどれだけ残すか
  //   forms.<表情> { layer, cx, hw, curve[], hole? } = 表情の口(その表情の口の絵 layer から測った形)。線の口(への字・波打つ口・にっこり)= 閉じた口の線を、その形 curve・幅 hw に曲げる。
  //     穴の口(丸い口)= hole [半分の幅, 上へ, 下へ] に開く。表情の重み(口の部品の重み)で、ふつうの形から混ぜる。forms のある表情は、口の絵 layer を出さず、その表情のまま喋れる(線の形の上に開く)。
  //     formsOn: false の間は使わない(表情の口は絵のまま)
  // 動かし方: 横は 口の真ん中から 半分の幅 に合わせて伸び縮み。口の中は、付け根の線(閉じた口の線の形)の上に、上半分 × 上へ / 元・下半分 × 下へ / 元 で開く(0 で線に畳まれて消える)。
  //   線は上の縁に乗る(口の中の下に描く = 開くと口の中の縁に隠れ、口の端だけ見える)。線の下の光は下の縁の真ん中について行く。
  //   歯は上の縁に沿って動く(列ごとに、上の縁の動いた分)。舌は下の縁の真ん中に付けて、口の開き(縦)に合わせて縦に縮む。歯と舌は口の中の形で切り抜く(切り抜く座標 = 口の中の元の絵の上の位置)
  get mp() { const M = this.rig.mouthParts; return M && M.on !== false ? M : null; }
  get mpForms() { const M = this.mp; return M && M.forms && M.formsOn !== false ? M.forms : null; }      // 表情の口の形(formsOn: false の間は、表情の口は絵のまま)
  _mpCurve(arr, u) { const n = arr.length - 1, t = clamp((u + 1) / 2, 0, 1) * n, i = Math.min(n - 1, Math.floor(t)); return arr[i] + (arr[i + 1] - arr[i]) * (t - i); }
  _mpGeom(key, open, hw0 = this.mp.line.hw) {      // hw0 = 閉じた時の半分の幅(表情の口では、その表情の線の幅)
    const P = this.mp, k = key === 'aHalf' ? 'a' : key, R = P.geom[k] || P.geom.a, o = Math.max(open, 0);
    let a = [0, hw0, 0, 0], b = R[0];
    for (const r of R) { b = r; if (o <= r[0]) break; a = r; }
    const t = b[0] > a[0] ? clamp((o - a[0]) / (b[0] - a[0]), 0, 1) : 1;
    const tf = P.teethFrom?.[k];      // teethFrom.<形> = 歯を出し始める開き(小さく開いている間は歯を出さない。あくび)
    return [lerp(a[1], b[1], t), lerp(a[2], b[2], t), lerp(a[3], b[3], t), (P.teeth?.[k] ?? 1) * (tf != null ? smooth(tf, tf + 0.2, o) : 1)];
  }
  _mpBase(u, m) { return m.hy + (this._mpCurve(m.curve, u) - m.hy) * m.kb; }      // 付け根の線(閉じた口の線の形 = 表情の口ではその表情の形。開くほど平らに)
  _mpPoint(x, y, part, m, out) {
    const P = this.mp, I = P.inner, Ln = P.line;
    if (part === 'inner') {
      const u = (x - I.cx) / I.hw;
      out[0] = m.cx + u * m.hw; out[1] = this._mpBase(u, m) + (y - P.hinge) * (y < P.hinge ? m.uf : m.df);
    } else if (part === 'line') {
      const u = (x - P.cx) / Ln.hw;
      out[0] = m.cx + u * m.hw; out[1] = y - this._mpCurve(Ln.curve, u) + this._mpBase(u, m) + this._mpCurve(I.top, u) * m.uf;
    } else if (part === 'gloss') {      // 線の下の光: 下の縁の真ん中について行く(横は、口が細い時だけ一緒に細く)
      out[0] = m.cx + (x - P.cx) * Math.min(1, m.hw / Ln.hw); out[1] = y + (m.hy - P.hinge) + I.down * m.df;
    } else if (part === 'teeth') {
      const u = (x - I.cx) / I.hw;      // 歯: 列ごとに、上の縁の動いた分だけ動く(上の縁に沿ったまま)
      out[0] = m.cx + u * m.hw; out[1] = y + (this._mpBase(u, m) - P.hinge) + this._mpCurve(I.top, u) * (m.uf - 1);
    } else {      // 舌: 下の縁の真ん中に付けて、縦は口の開きに合わせて縮む
      const yb = P.hinge + I.down;
      out[0] = m.cx + (x - I.cx) * m.hw / I.hw; out[1] = m.hy + I.down * m.df - (yb - y) * m.kt;
    }
  }
  // 口の中の形で切り抜く座標: 部品の点の行き先 (x, y) が、口の中の元の絵のどこに当たるか(口の中の動かし方の逆)
  _mpMask(x, y, m, out) {
    const P = this.mp, I = P.inner, u = (x - m.cx) / m.hw, b = this._mpBase(u, m);
    out[0] = I.cx + u * I.hw; out[1] = P.hinge + (y - b) / Math.max(y < b ? m.uf : m.df, 1e-3);
  }

  // ---- 口の形の切り替えをなめらかに(rig.json の visemes.smooth { tau, swap }) ----
  // 開き(縦)と幅を 2 段の指数(1 段 tau 秒)で追わせ、母音が変わる時は「前の形 → 次の形」の大きさを途中を通って動かす。
  // 絵は重ねない(二重に透けない): 途中の 1 点(swap)で、前の絵と次の絵を同じ大きさにそろえた瞬間に 1 回だけ入れ替える
  _visKey(open, vowel) { const V = this.rig.visemes; return vowel === 'a' && open < V.fullAt ? 'aHalf' : vowel; }
  _visGeom(key, open) {
    const V = this.rig.visemes, sh = V.shapes[key], n = this.visNat[sh.layer];
    return [n[0] * sh.width, n[1] * clamp(open / sh.ref, V.squash[0], V.squash[1])];
  }
  // しゃべっている重み: mouthOpen を外から入れている間(声・マイク・スライダー)は 1 へ速く、離したら 0 へゆっくり戻る(間の無音で、表情の口へ跳ね戻らない)
  _talkStep(dt) {
    const on = 'mouthOpen' in this.manual;
    this.talkW += ((on ? 1 : 0) - this.talkW) * (1 - Math.exp(-dt / (on ? 0.04 : 0.25)));
  }
  _mouthStep(dt) {
    const V = this.rig.visemes, C = V && V.smooth;
    if (!C || C.on === false) { this.mouthS = null; return; }
    const raw = this.values.mouthOpen;
    let M = this.mouthS;
    if (!M) M = this.mouthS = { o1: raw, o2: raw, from: this._visKey(raw, this.vowel), to: this._visKey(raw, this.vowel), b1: 1, b2: 1 };
    const k = 1 - Math.exp(-dt / C.tau);
    M.o1 += (raw - M.o1) * k; M.o2 += (M.o1 - M.o2) * k;
    const key = this._visKey(M.o2, this.vowel);
    if (key !== M.to) { M.from = M.b2 >= (C.swap ?? 0.5) ? M.to : M.from; M.to = key; M.b1 = 0; M.b2 = 0; }
    M.b1 += (1 - M.b1) * k; M.b2 += (M.b1 - M.b2) * k;
    M.rawOpen = raw; M.rawVowel = this.vowel;
  }

  // ---- 瞳孔・ハイライトの遅れ(rig.json の irisFx.lag { k: [横, 縦], hz, zeta, inner }) ----
  // 黒目の中(inner より内側)だけ、首の向きと逆へ 黒目の幅 × k × 向き だけずらし、そこへばねで遅れて寄る(頭を振って止めると、瞳孔が遅れて揺れる)
  _pupilTarget(v) {
    const L = this.rig.irisFx?.lag;
    if (!L || L.on === false) return ZERO2;
    const W = this.rig.irisFx.r[0] * 2;
    return [-L.k[0] * W * v.angleX, L.k[1] * W * v.angleY];
  }
  _pupilStep(dt) {
    const L = this.rig.irisFx?.lag, P = this.pupilLag, Q = this.hlLag;
    if (!L || L.on === false) { P.x = P.y = P.vx = P.vy = 0; Q.x = Q.y = Q.vx = Q.vy = 0; return; }
    // P.x / P.y は「目標(今の首の向きでのずれ)との差」。目標が動いた分だけ差が開き、ばねで 0 へ戻る
    const T = this._pupilTarget(this.values), prev = this._pupilPrev || T;
    const dx = T[0] - prev[0], dy = T[1] - prev[1];
    this._pupilPrev = [T[0], T[1]];
    const step = (S, k, hz, zeta) => {
      S.x -= dx * (k[0] ?? k); S.y -= dy * (k[1] ?? k);
      const w = 2 * Math.PI * hz, n = Math.max(1, Math.ceil(dt * 240)), h = dt / n;
      for (let i = 0; i < n; i++) {
        S.vx += h * (-w * w * S.x - 2 * zeta * w * S.vx); S.x += h * S.vx;
        S.vy += h * (-w * w * S.y - 2 * zeta * w * S.vy); S.y += h * S.vy;
      }
    };
    step(P, 1, L.hz, L.zeta);
    // ハイライトの層は瞳孔とは別のばね(irisFx.hl { on, follow, hz, zeta })。目標 = 瞳孔の目標 × follow(数 か [横, 縦]。− = 瞳孔と逆 = 首を向けた方へ寄る)
    const H = this._hlCfg();
    if (H) step(Q, H.follow ?? 1, H.hz ?? L.hz, H.zeta ?? L.zeta); else { Q.x = Q.y = Q.vx = Q.vy = 0; }
    this._swayStep(dt);
    this._dropsStep(dt);
    this._fluffStep(dt);
    this._lashStep(dt);
  }
  // ---- 髪のふわふわ(rig.json の fluff.<層>。F56。じゅん「後ろ髪がペラっぺらやなー / 髪の毛巻いてふわふわしてるのに固定されちゃってるから違和感ある」。無ければ今までどおり) ----
  // 今までの揺れ(springs)は、層を 1 枚の板として横にずらす(同じ高さの髪は全部同じだけ動く)= ペラペラに見える。層を横に bands 本の束に分けて、束ごとに少しずつ違う動きを足す。
  //   x [左, 右]・bands = 束の数(束の真ん中の間は、なめらかにつなぐ)、y [動き始めの高さ, 毛先の高さ]・exp = 毛先ほど大きく(高さの割合 ^ exp)
  //   idle { px, py, speed } = じっとしていても、束ごとに別々にゆらゆら(横 px・縦 py。毛先での量)。自動の動き(auto)の時だけ
  //   follow { hz [遅い束, 速い束], zeta, gain } = 揺れた時、束ごとに違う速さのばねで後を追う(行き過ぎ・遅れが束ごとにずれる)。追う相手 = その束の所の、今までの揺れ(springMix の毛先の量)。止まれば 0
  //   bounce { hz, zeta, gain, max, in { angleY, bodyY, breath, angleZ } } = 毛先の縦のはずみ(巻いた毛先がぽよんと上下する): 入力(値 × 重み px)をばねが追い、遅れ(ばね − 入力)× gain を縦に足す。束ごとに速さを少しずらす
  // まつげの毛(rig.json の eyes.lashHairs。F62。じゅん「この赤い点々の奴だけで良いのよ / 目をあけるまえはデフォーマで少し寝かせておいて、開けるときに立たせるの」)
  //   まつげの帯から出ている毛の 1 本 1 本(hairs = [根元 x, y, 毛先 x, y]。画面左の目の分。右の目は mirror で裏返す)を、根元のまわりに回す。
  //   目を閉じている間は deg 度寝かせておき(毛先が外・下へ)、開くと立つ。立ち方 = まぶたの開きを遅れて追う ばね(hz, zeta。zeta 1 = 跳ね返らず、ジワンと)
  //   width = [毛の芯からこの px までは毛と一緒に回る, この px で 0](まつげの帯は回さない)。root = 根元から毛の長さのこの割合までは回さない(付け根がちぎれない)
  _lashStep(dt) {
    const W = this.rig.eyes?.lashHairs;
    if (!W || W.on === false) { this._lash = null; return; }
    const v = this.values, st = this._lash || (this._lash = [{ x: 1, v: 0 }, { x: 1, v: 0 }]);
    for (let i = 0; i < 2; i++) follow(st[i], Math.min(1, i ? v.eyeOpenL : v.eyeOpenR), W.hz ?? 1.6, W.zeta ?? 1, dt);
    if (!W._h) {      // 毛ごとの下ごしらえ(左右)
      W._h = [0, 1].map((side) => W.hairs.map(([rx, ry, tx, ty]) => {
        if (side) { rx = W.mirror - rx; tx = W.mirror - tx; }
        const dx = tx - rx, dy = ty - ry, len = Math.hypot(dx, dy);
        return { rx, ry, ux: dx / len, uy: dy / len, len, sign: side ? 1 : -1 };
      }));
    }
  }
  // まつげの毛の点 (x, y) を、寝かせた位置へ(out に書く)。毛でない点はそのまま
  _lashHair(x, y, side, out) {
    const W = this.rig.eyes.lashHairs, lay = 1 - clamp(this._lash[side].x, 0, 1);
    out[0] = x; out[1] = y;
    if (lay < 1e-3) return;
    const w0 = W.width?.[0] ?? 2.5, w1 = W.width?.[1] ?? 5.5, r0 = W.root ?? 0.3;
    // 毛ごとの動きを、重みで混ぜる(いちばん近い毛だけで決めると、毛と毛の間で絵がちぎれる)
    let sw = 0, dx = 0, dy = 0;
    const A = (W.deg ?? 28) * Math.PI / 180 * lay;
    for (const h of W._h[side]) {
      const px = x - h.rx, py = y - h.ry, u = (px * h.ux + py * h.uy) / h.len;
      if (u < -0.2 || u > 1.8) continue;
      const d = Math.abs(px * h.uy - py * h.ux), w = smooth(0, r0, u) * (1 - smooth(1.3, 1.8, u)) * (1 - smooth(w0, w1, d));
      if (w < 1e-4) continue;
      const a = h.sign * A * smooth(0, 1, u), c = Math.cos(a), sn = Math.sin(a);      // 先ほど大きく回る(根元はつながったまま、しなる)
      dx += w * (px * c - py * sn - px); dy += w * (px * sn + py * c - py); sw += w;
    }
    if (sw > 1) { dx /= sw; dy /= sw; }
    out[0] = x + dx; out[1] = y + dy;
  }

  _fluffStep(dt) {
    const F = this.rig.fluff;
    if (!F) { this._fluff = null; return; }
    const Z = this._fluff || (this._fluff = {}), v = this.values, n = Math.max(1, Math.ceil(dt * 240)), h = dt / n;
    for (const name in F) {
      const c = F[name], L = this.byName[name];
      if (!L) continue;
      const B = c.bands, st = Z[name] || (Z[name] = Array.from({ length: B }, (_, i) => ({ q: null, v: 0, e: 0, bq: null, bv: 0, be: 0, ix: 0, iy: 0, r: ((i * 0.6180339887 + (c.seed || 0) * 0.137) % 1) })));
      const mx = L.cfg.springMix, sl = mx ? this.springs[mx.left] : (L.cfg.spring ? this.springs[L.cfg.spring] : null), sr = mx ? this.springs[mx.right] : sl;
      const I = c.bounce?.in || {}, uy = (I.angleY || 0) * v.angleY + (I.bodyY || 0) * (v.bodyY || 0) + (I.breath || 0) * v.breath + (I.angleZ || 0) * Math.abs(v.angleZ);
      for (let i = 0; i < B; i++) {
        const s = st[i], bx = lerp(c.x[0], c.x[1], (i + 0.5) / B);
        const tgt = sl ? (mx ? lerp(sl.out, sr.out, smooth(mx.x[0], mx.x[1], bx)) : sl.out) : 0;
        if (s.q == null) { s.q = tgt; s.bq = uy; }      // 作った直後: 入力の値から始める(揺れない)
        const fo = c.follow, bo = c.bounce;
        const w1 = fo ? 2 * Math.PI * lerp(fo.hz[0], fo.hz[1], s.r) : 0, w2 = bo ? 2 * Math.PI * bo.hz * (0.85 + 0.3 * ((s.r * 7.3) % 1)) : 0;
        for (let k = 0; k < n; k++) {
          if (fo) { s.v += h * (w1 * w1 * (tgt - s.q) - 2 * fo.zeta * w1 * s.v); s.q += h * s.v; }
          if (bo) { s.bv += h * (w2 * w2 * (uy - s.bq) - 2 * bo.zeta * w2 * s.bv); s.bq += h * s.bv; }
        }
        s.e = fo ? (s.q - tgt) * (fo.gain ?? 1) : 0;
        s.be = bo ? clamp((s.bq - uy) * (bo.gain ?? 1), -(bo.max ?? 12), bo.max ?? 12) : 0;
        const id = c.idle, t = this.time * (id?.speed ?? 0.5);
        s.ix = id && this.auto ? (id.px || 0) * this.noiseHair(t + s.r * 97) : 0;
        s.iy = id && this.auto ? (id.py || 0) * this.noiseHair(t * 1.3 + s.r * 53 + 11) : 0;
      }
    }
  }
  // ふわふわの層の、点 (x, y)(元の位置)に足す量。out に [dx, dy]
  _fluffAt(name, x, y, out) {
    const c = this.rig.fluff[name], st = this._fluff?.[name];
    out[0] = out[1] = 0;
    if (!st) return out;
    const t = clamp((y - c.y[0]) / (c.y[1] - c.y[0]), 0, 1);
    if (t <= 0) return out;
    const k = Math.pow(t, c.exp ?? 1.5), B = c.bands, f = clamp((x - c.x[0]) / (c.x[1] - c.x[0]) * B - 0.5, 0, B - 1), i = Math.min(B - 2, Math.floor(f)), u = smooth(0, 1, f - i), a = st[Math.max(i, 0)], b = st[Math.min(i + 1, B - 1)];
    out[0] = k * (lerp(a.e, b.e, u) + lerp(a.ix, b.ix, u)); out[1] = k * (lerp(a.be, b.be, u) + lerp(a.iy, b.iy, u));
    return out;
  }
  // ---- しずくのプルプル(rig.json の drops.<層> { pivots, anchor, idle, jiggle, drip }。F48。無ければ動かない) ----
  // じゅん「涙もなんかもっといい感じにプルプルしたりできる?」。1 枚の層に粒がいくつあってもよい: pivots = 粒ごとの [真ん中 x, y, 半径 横, 縦](モデルの px)。
  // 粒は、付け根(真ん中から上へ 半径 × anchor。まぶたに乗っている所)を止めて伸び縮みする。
  //   idle { hz, amp, hz2, amp2, phase } = ふだんのふるえ: 横 1 + w・縦 1 − w(w = amp × sin + amp2 × sin。つぶれた分だけ横に太る)。粒ごとに phase ずつずらす
  //   jiggle { hz, zeta, in { angleX, angleY, bodyX, eyeOpen }, shear, stretch, max } = 首・体・まばたきで ぷるん: 入力(値 × 重み)をばねが追い、
  //     遅れ(ばね − 入力)の横で粒の下を横へ流し(shear)、縦で伸び縮み(stretch)。止まれば 0
  //   drip { every, offset, grow, fall, drop, swell } = ふくらんで落ちる: every 秒で 1 周。はじめ grow の割合で湧き(0 → 元の大きさ)、fall の割合から先で下へ drop px 落ちながら細く伸びて消え、また湧く。
  //     粒ごとに offset(周の割合)ずつずらす。時刻(this.time)だけで決まる(止めた絵が、同じ時刻なら同じになる)
  _dropsStep(dt) {
    const D = this.rig.drops;
    if (!D) { this._drops = null; return; }
    const v = this.values, Z = this._drops || (this._drops = {}), n = Math.max(1, Math.ceil(dt * 240)), h = dt / n;
    for (const name in D) {
      const J = D[name].jiggle, P = D[name].pivots;
      if (!J || !P) { Z[name] = null; continue; }
      const G = Z[name] || (Z[name] = P.map(() => ({ qx: null, vx: 0, qy: null, vy: 0, dx: 0, dy: 0 })));
      const w = 2 * Math.PI * J.hz, z = J.zeta, I = J.in || {}, m = J.max ?? 6;
      P.forEach((pv, i) => {
        const st = G[i], ux = (I.angleX || 0) * v.angleX + (I.bodyX || 0) * (v.bodyX || 0);
        const uy = (I.angleY || 0) * v.angleY + (I.eyeOpen || 0) * Math.min(pv[0] >= this.rig.eyes.sideSplitX ? v.eyeOpenL : v.eyeOpenR, 1.25);
        if (st.qx == null) { st.qx = ux; st.qy = uy; }      // 作った直後: 入力の値から始める(揺れない)
        for (let k = 0; k < n; k++) {
          st.vx += h * (w * w * (ux - st.qx) - 2 * z * w * st.vx); st.qx += h * st.vx;
          st.vy += h * (w * w * (uy - st.qy) - 2 * z * w * st.vy); st.qy += h * st.vy;
        }
        st.dx = clamp(st.qx - ux, -m, m); st.dy = clamp(st.qy - uy, -m, m);
      });
    }
  }
  // しずくの層の 1 点の行き先(元の位置の座標で)
  _dropPoint(x, y, name, out) {
    const c = this.rig.drops[name], P = c.pivots, st = this._drops?.[name], t = this.time;
    let i = 0;
    for (let k = 1; k < P.length; k++) if (Math.abs(x - P[k][0]) < Math.abs(x - P[i][0])) i = k;
    const [cx, cy, , ry] = P[i], ax = cx, ay = cy - ry * (c.anchor ?? 0.6);
    let kx = 1, ky = 1, sh = 0, oy = 0, k = 1;
    const I = c.idle;
    if (I) { const w = (I.amp || 0) * Math.sin(2 * Math.PI * I.hz * t + i * (I.phase ?? 1.7)) + (I.amp2 || 0) * Math.sin(2 * Math.PI * (I.hz2 || 0) * t + i * 2.9); kx += w; ky -= w; }
    const J = c.jiggle;
    if (J && st) { sh = (J.shear || 0) * st[i].dx; const e = (J.stretch || 0) * st[i].dy; ky += e; kx -= e * 0.5; }
    const R = c.drip;
    if (R) {
      const u = (((t / R.every + i * (R.offset ?? 0.5)) % 1) + 1) % 1, g = R.grow ?? 0.25, f = R.fall ?? 0.8;
      if (u < g) { const a = u / g; k = a * a * (3 - 2 * a); }                                   // 湧く
      else if (u < f) { const a = (u - g) / (f - g); k = 1 + (R.swell ?? 0.1) * a * a; }          // 重くなってふくらむ
      else { const a = (u - f) / (1 - f); oy = (R.drop ?? 24) * a * a; ky *= 1 + 0.6 * a; kx *= 1 - 0.3 * a; k = (1 + (R.swell ?? 0.1)) * (1 - a * a * a); }      // 落ちながら細く伸びて消える
    }
    out[0] = ax + ((x - ax) * kx + (y - ay) * sh) * k; out[1] = ay + (y - ay) * ky * k + oy;
  }
  // ---- 目のゆれ(irisFx.sway { lash, pupil, iris, hl }。F46。無ければ形も大きさも変わらない) ----
  // Live2D の「ゆれる瞳」の作り(目の開閉を入力にした 2 段の振り子。ゆれ 1 = 縦の伸び縮み・ゆれ 2 = 横の伸び縮み)を、そのまま式にした物。
  // 組(まつげ・瞳孔・虹彩・ハイライト)ごと・目ごとに、ばねを 2 段: q1 がまぶたの開きを追い、q2 が q1 を追う。
  //   d1 = q1 − 開き(1 段目のずれ)・d2 = q2 − q1(2 段目のずれ。1 段目より遅れて振れる)。どちらも、止まれば 0
  //   hl だけ: py・px = 場所の揺れ(px)。縦 = −py × d1(開いた直後は下 → 上へ行き過ぎて → 戻る)・横 = px × d2
  //   in { eyeX, eyeY, angleX, angleY } = 入力に足す物(目線・首の向きの値 × 重み)。書くと、ほかの方を向いた時にも揺れる(向きを変えると 小さく → 大きく、戻すと逆)
  //   瞳孔・虹彩・ハイライト { hz, zeta, hz2, zeta2, size, v, h, min, max } = 縦の倍率 1 + (size + v) × d1・横の倍率 1 + size × d1 + h × d2(min より小さくしない)
  //   まつげ { hz, zeta, hz2, zeta2, mid, ends, inner, halfW } = 真ん中を mid × d1 px 上へ・両端を ends × d2 px 上へ(目頭側は × inner。目じりを大きく)
  _swayStep(dt) {
    const W = this.rig.irisFx?.sway;
    if (!W) { this._sway = null; return; }
    const v = this.values, op = [Math.min(v.eyeOpenR, 1.25), Math.min(v.eyeOpenL, 1.25)];      // side 0 = 画面の左の目(eyeOpenR)
    const Z = this._sway || (this._sway = {});
    const n = Math.max(1, Math.ceil(dt * 240)), h = dt / n;
    for (const key of ['lash', 'pupil', 'iris', 'hl']) {
      const c = W[key];
      if (!c) { Z[key] = null; continue; }
      const G = Z[key] || (Z[key] = [0, 1].map((i) => ({ q1: null, v1: 0, q2: null, v2: 0, d1: 0, d2: 0, kx: 1, ky: 1 })));
      const w1 = 2 * Math.PI * c.hz, z1 = c.zeta, w2 = 2 * Math.PI * (c.hz2 ?? c.hz), z2 = c.zeta2 ?? c.zeta, m = c.max ?? 1;
      const I = c.in, look = I ? (I.eyeX || 0) * v.eyeX + (I.eyeY || 0) * v.eyeY + (I.angleX || 0) * v.angleX + (I.angleY || 0) * v.angleY : 0;
      for (let side = 0; side < 2; side++) {
        const st = G[side], u = op[side] + look;
        if (st.q1 == null) st.q1 = st.q2 = u;      // 作った直後: 入力の値から始める(揺れない)
        for (let i = 0; i < n; i++) {
          st.v1 += h * (w1 * w1 * (u - st.q1) - 2 * z1 * w1 * st.v1); st.q1 += h * st.v1;
          st.v2 += h * (w2 * w2 * (st.q1 - st.q2) - 2 * z2 * w2 * st.v2); st.q2 += h * st.v2;
        }
        st.d1 = clamp(st.q1 - u, -m, m); st.d2 = clamp(st.q2 - st.q1, -m, m);
        const lo = c.min ?? 0.85, sz = (c.size || 0) * st.d1;
        st.kx = Math.max(lo, 1 + sz + (c.h || 0) * st.d2); st.ky = Math.max(lo, 1 + sz + (c.v || 0) * st.d1);
      }
    }
  }
  // ハイライトを瞳孔とは別に動かす設定(層が分かれていて、irisFx.hl.on が false でない時だけ)
  _hlCfg() { const H = this.rig.irisFx?.hl; return this.irisSplit && H && H.on !== false ? H : null; }

  // 表情(rig.json の expressions の名前)。null でふつうの顔。切り替えはふわっと(exprTau 秒。exprCurve があれば 2 段の曲線 + 部品ごとの遅れ)
  setExpression(name) { this.exprTarget = name && this.rig.expressions?.[name] ? name : null; }
  // 身振り(rig.json の gestures。F39): 手を振る 'wave'・ピース 'peace'。途中で次を出しても跳ばずにつながる(runtime/gestures.js)
  gesture(name) {
    // 身振りが使う関節に、手で入れた値(set・スライダー)が残っていたら外して、今の値から身振りへつなぐ(残したままだと、その関節だけ身振りが効かない)
    const G = this.rig.gestures?.[name];
    if (G) for (const [, v] of G.keys) for (const k in v) if (k in this.manual) { this.gest.vals[k] = this.manual[k]; delete this.manual[k]; }
    if (G && G.vowel && this.rig.visemes) this.setVowel(G.vowel);          // 型に mouthOpen のキーがある時の、口の形(拍手 = 口を開けた笑顔)
    return this.gest.play(name);
  }
  get gestureName() { return this.gest.name; }
  get expression() { return this.exprTarget; }

  // 色の調整(rig.json の color.<組> = { layers, use, levels, lineAt, pivot, to })。絵は書き換えず、その組のレイヤーを描く時にだけかける。
  // level = levels の名前 / 値そのもの { lighten, sat, shadowLift, line } / null(元の絵のまま)。省くと rig.json の use(無ければ元の絵のまま)
  setColor(group, level = this.rig.color?.[group]?.use) {
    const G = this.rig.color?.[group];
    if (!G) return;
    const lv = typeof level === 'string' ? G.levels?.[level] : level;
    const T = lv ? { lighten: 0, sat: 1, shadowLift: 0, line: 1, lineAt: G.lineAt || [0, 0], pivot: G.pivot ?? 1, to: G.to || [1, 1, 1], ...lv } : null;
    for (const n of G.layers || []) if (this.byName[n]) this.byName[n].tone = T;
  }

  // 色替え(rig.json の recolor。例 setRecolor('knit', '#f4c8d0')・setRecolor('string', '#ffffff'))。null か元の色(groups.<組>.base)で元の絵のまま
  setRecolor(group, hex = null) {
    const G = this.rig.recolor?.groups?.[group];
    if (!G) return false;
    const c = hex ? hexRgb(hex) : null;
    this.recolor[group] = c && hex.toLowerCase() !== G.base.toLowerCase() ? c : null;
    return true;
  }
  getRecolor(group) { const c = this.recolor?.[group]; return c ? rgbHex(c) : this.rig.recolor?.groups?.[group]?.base ?? null; }
  get recolorGroups() { return Object.entries(this.rig.recolor?.groups || {}).map(([name, g]) => ({ name, label: g.label || name, base: g.base, ch: g.ch })); }

  // 色替えの印の絵を GPU へ(層と同じ絵の座標で引く。印の絵は不透明 = 濃さの掛け算で値が変わらない)
  _buildRecolor(imgs) {
    this.recolor = {};
    this.rcProg = null;
    if (!imgs || !this.rig.recolor) return;
    const gl = this.gl;
    // 色替え用のプログラム(_initGL を FS_RC で呼んで、できた物を取り出し、いつもの物に戻す)
    const base = { prog: this.prog, a: this.a, u: this.u };
    this._initGL(FS_RC);
    this.rcProg = { prog: this.prog, a: this.a, u: this.u };
    Object.assign(this, base);
    for (const [name, img] of Object.entries(imgs)) {
      const L = this.byName[name];
      if (!L) continue;
      const tex = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
      gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      if (this.mipBias && typeof WebGL2RenderingContext !== 'undefined' && gl instanceof WebGL2RenderingContext) { gl.generateMipmap(gl.TEXTURE_2D); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR); }
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      L.rcTex = tex;
    }
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
  }

  // 口パクの母音(a / i / u / e / o)。開き具合は mouthOpen。rig.json に visemes がある時だけ効く
  // 人間らしい通常モードの仕草を 1 回出す(rig.json の auto.human がある時だけ。名前は runtime/human.js の acts.list)
  holdAct(name, side, pose) { if (this._hum) this._hum.hold(name, side, pose); }          // 仕草を releaseAct まで続ける(考える顔 'think'。同じ名前で呼び直しても何もしない・別の名前なら今のを終えてから)
  releaseAct() { if (this._hum) this._hum.release(); }          // holdAct を終える(今の姿勢から、戻る + 小さくうなずく)
  playAct(name, side, pose) { if (this._hum) this._hum.play(name, side, pose); }          // side = 手の仕草をどちらの手で出すか(r / l / both。省くとくじ引き)

  setVowel(v) { if (this.rig.visemes?.shapes[v]) this.vowel = v; }

  // カメラ目線の入り切り(rig.json に auto.cameraGaze がある時だけ効く)。自動でもマウス追従でも、首だけ動いて目は正面を見る
  setCameraGaze(on) { this.cameraGaze = !!on; }

  // マウス追従: x,y は -1..1(右・上が +)。null で離す
  lookAt(x, y) {
    if (x == null) { this.follow.active = false; return; }
    this.follow.active = true;
    this.follow.tx = clamp(x, -1, 1);
    this.follow.ty = clamp(y, -1, 1);
    this.follow.idle = 0;
  }

  reset(seed = this.seed) {
    this.seed = seed;
    const rand = rng(seed);
    this.rand = rand;
    this.noiseX = makeNoise(rng(seed * 7 + 1));
    this.noiseY = makeNoise(rng(seed * 7 + 2));
    this.noiseZ = makeNoise(rng(seed * 7 + 3));
    this.noiseHair = makeNoise(rng(seed * 7 + 4));
    this.noiseBody = makeNoise(rng(seed * 7 + 5));
    this.time = 0;
    this.auto = this.auto ?? true;
    this.manual = this.manual ?? {};
    if (this.gest) { this.gest.list = []; this.gest.vals = {}; }   // 身振りも止める
    this._hum = null;
    this._armSpr = null;
    this._bodyS = null;
    this.values = {};
    for (const k in PARAMS) this.values[k] = this.manual[k] ?? PARAMS[k].def;
    const A = this.rig.auto;
    this.breathPhase = 0;
    this.blink = { next: lerp(A.blinkInterval[0], A.blinkInterval[1], rand()), t: -1 };
    this.gaze = { x: 0, y: 0, tx: 0, ty: 0, next: lerp(A.gaze.hold[0], A.gaze.hold[1], rand()) };
    this.follow = { active: false, tx: 0, ty: 0, x: 0, y: 0, ex: 0, ey: 0, idle: 0 };
    this._fluff = null;
    this.springs = {};
    for (const [name, s] of Object.entries(this.rig.springs)) {
      this.springs[name] = { cfg: s, q: 0, v: 0, r: null, rv: 0, out: 0, phase: rand() * 100 };
      // chain: 振り子のくさり(Cubism の物理演算のように、根元から毛先へ節が遅れてついていく)
      if (s.chain) { const k = s.chain + 1; Object.assign(this.springs[name], { cq: new Float64Array(k), cv: new Float64Array(k), co: new Float64Array(k) }); }
    }
    this._ropes = this._buildRopes();
    this._prevRoot = null;
    this._driveCfg = this._driveCfg || {};
    this.exprTarget = this.exprTarget ?? null;
    this.exprW = {};
    for (const n in this.rig.expressions || {}) this.exprW[n] = n === this.exprTarget ? 1 : 0;
    this._exprSnap();
    this.lid = { o: 1, v: 0, from: 1 };          // まぶたの開き(開く時の跳ねのばね)
    this.mouthS = null;                            // 口の形のなめらかな切り替え(visemes.smooth)の状態
    this.talkW = 0;                                // しゃべっている重み 0〜1(mouthOpen が外から入っている間 1。丸い口の表情が口パクに勝たないように。_talkStep)
    this.pupilLag = { x: 0, y: 0, vx: 0, vy: 0 };   // 瞳孔・ハイライトの遅れ(目標からのずれ px)
    this.hlLag = { x: 0, y: 0, vx: 0, vy: 0 };      // ハイライトの層の遅れ(瞳孔とは別のばね。irisFx.hl)
  }

  // dt 秒進める。中で 1/120 秒以下の刻みに分けて物理を回す
  update(dt) {
    dt = Math.max(0, Math.min(dt, 0.25));
    if (dt === 0) return;
    const before = this._rootDisp();
    this._updateParams(dt);
    const after = this._rootDisp();
    // 揺れものを最初からやり直す時(道具が止めた姿に戻した後)は、ひものずれも捨てる
    if (this._ropes) for (const e of this._ropes.list) if (this._ropeStale(e.s)) { resetRope(e.s.rope.R, true); e.s.rope.has = false; e.s.rope.jump = 0; this._ropes.has = false; }
    const n = Math.max(1, Math.ceil(dt * 120 - 1e-9));
    const h = dt / n;
    for (let i = 1; i <= n; i++) {
      const f = i / n;
      for (const name in this.springs) {
        const s = this.springs[name], c = s.cfg;
        if (s.cq) { this._stepChain(s, c, h, before[name], after[name], f); continue; }
        const r = lerp(before[name], after[name], f);
        if (s.r === null) { s.r = r; s.rv = 0; }
        const rv = (r - s.r) / h;
        const ra = (rv - s.rv) / h;
        s.r = r; s.rv = rv;
        const w = 2 * Math.PI * c.hz;
        const K = w * w, D = 2 * c.damping * w;
        s.v += h * (-K * s.q + wallF(s.q, s.v, c.maxPx, K, D) - D * s.v - c.gain * ra);
        s.q += h * s.v;
        const lim = c.maxPx * 3;
        s.q = clamp(s.q, -lim, lim);
        s.v = clamp(s.v, -lim * 20, lim * 20);
      }
    }
    this.time += dt;
    this._exprStep(dt);
    this._pupilStep(dt);
    this._talkStep(dt);
    this._mouthStep(dt);
    for (const name in this.springs) {
      const s = this.springs[name], c = s.cfg;
      let idle = 0;
      if (this.auto && c.idlePx) idle = c.idlePx * this.noiseHair(this.time * 0.45 + s.phase);
      if (s.cq) {
        // 節ごとの横のずれ(根元 0)。待機の揺れは毛先ほど大きく
        const N = c.chain;
        // 上限は計算の中(wallF: 大きく振れた所で空気の抵抗を強くする)で効かせ、出力はそのまま使う(出力で平らに切ると見えない壁に張り付く)
        for (let j = 0; j <= N; j++) s.co[j] = j ? s.cq[j] + idle * Math.pow(j / N, c.exp) : 0;
        s.out = s.co[N];
        continue;
      }
      s.out = s.q + idle;
    }
    this._ropeStep(dt);
  }

  // 振り子のくさりを 1 刻み進める。節どうしをばねでつなぎ(根元は固定、毛先は自由)。
  // q[j] は「頭と一緒に動いた時の位置(rigid)」からのずれ。頭と一緒に動く座標で見ると、各節にはその節の rigid の位置の加速度の
  // 逆向きの見かけの力がかかる(gain 1 = 物理どおりの慣性)。根元の加速度で全部を振ると、根元より動かない髪の下の方が頭と逆に振れてしまう
  // 一番ゆっくりの揺れが hz になるように節のばねを強くする(節 N 個の弦の基本の揺れ = 2 sin(π / (2(2N+1))) × 節の速さ)
  // 速い揺れ(節ごとのぶるぶる)は節どうしの速さの差にかかる摩擦(内部の減衰)で消す。入力の加速度も 1/40 秒でならす(刻みの境目のとげを消す)
  // 顔の点(目・口)が、正面の時の場所からどれだけ動いているか [dx, dy]。手の追尾(armFx.poses.<名前>.track)が使う。1 コマ前の値で見る
  _trackShift(kind, sd) {
    const r = this.rig, p = kind === 'eye' ? r.irisFx && r.irisFx.centers && r.irisFx.centers[sd === 'r' ? 0 : 1] : r.mouthParts && [r.mouthParts.cx, r.mouthParts.hinge];
    const L = this.byName[kind === 'eye' ? 'eyelash' : 'mouth_close'];
    if (!p || !L) return null;
    const o = this._deformPoint(p[0], p[1], L.cfg, this._frameState(), [0, 0]);
    return [o[0] - p[0], o[1] - p[1]];
  }

  // ---- ひもの物理(rig.json の rope { ropes, colliders }。計算は runtime/rope.js。無ければ今までどおり) ----
  // じゅん「髪と手は絶対に貫通させないように芯を入れたらいい」「物理演算あるのに貫通しちゃうのはなんで?」。前の作り(腕の芯が髪の節を押す・引きずる「力」)は、速い手がすり抜け、節の間も素通りした。
  // ひも = ばね(springs)で揺れるレイヤー 1 枚。節 M+1 個を、高さ rootY〜tipY を等分した所に置く(横は通り道 path。無ければ ばねの rootX の柱)。
  //   節の「自由な場所」= その点を、レイヤーと同じ計算(_deformPoint + 揺れ _swing + ふわふわ)で動かした点 = 今までの揺れの形そのもの。ひもが持つのは、そこからのずれ D だけ。
  //   当たり相手に一度も触れていない間、D は厳密に 0 のまま = 今までの揺れと 1px も変わらない。
  // 当たり相手(colliders)= 円の並び。今ある種類は kind: "hand"(腕を上げている間の手。前腕の袖と上腕は当たらない = 髪の手前を通る)。
  //   円は、その側の手のレイヤーと同じ計算で動かす = 描かれる手と同じ場所(体の揺れ・追尾の分も入る)。別の種類(体・肩など)を足す時は、ここに種類を足す
  _buildRopes() {
    const RC = this.rig.rope;
    if (!RC || RC.on === false) return null;
    const list = [], cols = [];
    for (const g of RC.ropes || []) for (const name of g.springs || []) {
      const s = this.springs[name], L = this.layers.find((l) => l.cfg.spring === name);
      if (!s || !L) continue;
      const c = s.cfg, M = g.M ?? 20, P = g.path && g.path[name], px = new Float64Array(M + 1), py = new Float64Array(M + 1);
      for (let i = 0; i <= M; i++) {
        const y = py[i] = lerp(c.rootY, c.tipY, i / M);
        if (!P) { px[i] = c.rootX; continue; }
        // 通り道 [[x, y], …](上から下): その高さの x(間はまっすぐつなぐ。外は端の値)
        let k = 1; while (k < P.length - 1 && P[k][1] < y) k++;
        px[i] = lerp(P[k - 1][0], P[k][0], clamp((y - P[k - 1][1]) / (P[k][1] - P[k - 1][1]), 0, 1));
      }
      // 戻りのばね(hz・damping)は、書いていなければ元のばねの値。ほかは rope.js の既定(ROPE_DEFAULTS)を、書いた物だけ上書き
      const opt = { ...ROPE_DEFAULTS, hz: c.hz, damping: c.damping };
      for (const k in ROPE_DEFAULTS) if (g[k] !== undefined) opt[k] = g[k];
      // rootFreeY [y0, y1](画面の高さ): 当たらない所を、ひもごとの根元からの長さ(rootFree)に直す。根元の高さ(rootY)が違う ひもでも、同じ高さから当たり始める
      if (g.rootFreeY) opt.rootFree = [g.rootFreeY[0] - c.rootY, g.rootFreeY[1] - c.rootY];
      s.rope = { R: makeRope(M), px, py, opt, F0: new Float64Array(2 * M + 2), F1: new Float64Array(2 * M + 2), ox: new Float64Array(M + 1), oy: new Float64Array(M + 1), jump: 0, has: false, work: {} };
      list.push({ name, s, L });
    }
    for (const col of RC.colliders || []) {
      // 前腕(kind "fore"): circles = [[t, 半径, 外へ], …](t = 肘 0 → 手首 1 の位置。外へ = 下ろした姿で体の外へずらす px。省くと 0)。前腕の袖のレイヤーと同じ計算で動かす。
      // 手だけだと、動かす側の房が肘のあたりで腕をまたいで、上腕(胴の後ろ)と前腕(髪の手前)の間を通って見えた(じゅん「動かす手側の房が貫通するんよ」2026-11-27)
      if (col.kind === 'fore' && this.rig.arms) {
        for (const sd of ['r', 'l']) {
          const J = this.rig.arms[sd], Fl = this.layers.find((l) => l.name === 'arm_fore-' + sd);
          if (!J || !Fl) continue;
          for (const [t, r, off = 0] of col.circles || []) cols.push({ cfg: Fl.cfg, x: lerp(J.elbow[0], J.wrist[0], t) + (sd === 'r' ? -off : off), y: lerp(J.elbow[1], J.wrist[1], t), r, P: sd === 'r' ? 'armR_' : 'armL_', up: col.up || [25, 50] });
        }
        continue;
      }
      if (col.kind !== 'hand' || !this.rig.arms) continue;
      // 手: circles = [[外へ, 先へ, 半径], …](下ろした姿で、手首から 体の外へ・指先へ 何 px か)。up [a, b] = 肩と肘の角度の和が a 度から効き始め、b 度で全部(下ろしている間は当たらない)
      for (const sd of ['r', 'l']) {
        const J = this.rig.arms[sd], H = this.layers.find((l) => l.cfg.arm && l.cfg.arm.seg === 'hand' && l.cfg.arm.side === sd);
        if (!J || !H) continue;
        for (const [out, down, r] of col.circles || []) cols.push({ cfg: H.cfg, x: J.wrist[0] + (sd === 'r' ? -out : out), y: J.wrist[1] + down, r, P: sd === 'r' ? 'armR_' : 'armL_', up: col.up || [25, 50] });
      }
    }
    return list.length ? { list, cols, C0: new Float64Array(cols.length * 4), C1: new Float64Array(cols.length * 4), has: false } : null;
  }
  // 揺れもの(ばね)が、止めた姿に戻された直後か(道具の pose が ばねの持ち越しを消す)。その間は、ひものずれも無い物として扱う
  _ropeStale(s) { return s.cq ? !s.rj : s.r === null; }
  // 当たり相手の円を、今の姿で並べる。C に [x, y, 半径, 効き, …]。効き(0〜1)= 腕を上げた量(up)。効いている円があれば true。S が無ければ効きだけ見る(場所は出さない)
  _ropeCircles(S, C) {
    const t = this._rt || (this._rt = [0, 0]), cols = this._ropes.cols, V = this.values;
    let on = false;
    for (let i = 0; i < cols.length; i++) {
      const c = cols[i], k = smooth(c.up[0], c.up[1], Math.abs(V[c.P + 'shoulder'] || 0) + Math.abs(V[c.P + 'elbow'] || 0));
      if (k > 0) on = true;
      if (!S) continue;
      this._deformPoint(c.x, c.y, c.cfg, S, t);
      C[4 * i] = t[0]; C[4 * i + 1] = t[1]; C[4 * i + 2] = c.r; C[4 * i + 3] = k;
    }
    return on;
  }
  // ひもの節の自由な場所(_deformLayer が頂点を動かすのと同じ計算)。F に [x0, y0, x1, y1, …]
  _ropeFree(e, S, F) {
    const rp = e.s.rope, c = e.L.cfg, t = this._rt || (this._rt = [0, 0]), fl = this.rig.fluff && this.rig.fluff[e.L.name] && this._fluff;
    for (let i = 0; i < rp.px.length; i++) {
      const x = rp.px[i], y = rp.py[i];
      this._deformPoint(x, y, c, S, t);
      F[2 * i] = t[0] + this._swing(e.s, y); F[2 * i + 1] = t[1];
      if (fl) { const d = this._fluffAt(e.L.name, x, y, this._fo || (this._fo = [0, 0])); F[2 * i] += d[0]; F[2 * i + 1] += d[1]; }
    }
  }
  // ひもを dt 秒進める(update の最後。揺れの出力が決まった後)
  _ropeStep(dt) {
    const Q = this._ropes;
    if (!Q) return;
    const on = this._ropeCircles(null);
    let live = false;
    for (const e of Q.list) if (e.s.rope.R.live) live = true;
    // 当たり相手が無く、どのひももずれていない: 何もしない(今までの揺れのまま)
    if (!on && !live) { Q.has = false; for (const e of Q.list) { e.s.rope.has = false; e.s.rope.jump = 0; if (e.s.rope.R.grip) e.s.rope.R.grip.fill(1); } return; }
    const S = this._frameState();
    this._ropeCircles(S, Q.C1);
    if (!Q.has) Q.C0.set(Q.C1);          // 前のコマの円が無い(効き始め): 今の場所から
    for (const e of Q.list) {
      const rp = e.s.rope;
      this._ropeFree(e, S, rp.F1);
      if (!rp.has) rp.F0.set(rp.F1);
      const R = rp.R, ox = rp.ox, oy = rp.oy;
      ox.set(R.dx); oy.set(R.dy);
      stepRope(R, dt, rp.F0, rp.F1, Q.C0, Q.C1, rp.opt, rp.work);
      // jump = このコマで、節がずれを変えた量のいちばん大きい値 px(点検用。当たりが外れる時・戻る時に ひもが跳んでいないか)
      rp.jump = 0;
      for (let i = 1; i <= R.M; i++) rp.jump = Math.max(rp.jump, Math.hypot(R.dx[i] - ox[i], R.dy[i] - oy[i]));
      const f = rp.F0; rp.F0 = rp.F1; rp.F1 = f; rp.has = true;
    }
    const c = Q.C0; Q.C0 = Q.C1; Q.C1 = c; Q.has = true;
  }
  // ひものずれを、頂点の高さ y で読む(節の間は _swing と同じ Catmull-Rom)。[dx, dy]。入れ物は使い回す
  _ropeAt(rp, g, y) {
    const R = rp.R, M = R.M, o = this._ro || (this._ro = [0, 0]);
    const f = clamp((y - g.rootY) / (g.tipY - g.rootY), 0, 1) * M, j = Math.min(M - 1, Math.floor(f)), u = f - j, u2 = u * u, u3 = u2 * u;
    for (let k = 0; k < 2; k++) {
      const c = k ? R.dy : R.dx;
      const p0 = j > 0 ? c[j - 1] : 2 * c[0] - c[1], p1 = c[j], p2 = c[j + 1], p3 = j + 2 <= M ? c[j + 2] : 2 * c[M] - c[M - 1];
      o[k] = 0.5 * (2 * p1 + (p2 - p0) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u2 + (3 * p1 - p0 - 3 * p2 + p3) * u3);
    }
    return o;
  }
  // 点検用(tools/kf_hairhit.py): 今の姿で、ひもの節が当たり相手の円にどれだけ入っているか(px。根元の近くは rootFree で弱めた半径で数える)。
  //   depth = 当たりが効いている円(ひもごとの効き grip が 1)へのめり込みの最大(円の半径は、腕を上げた量 up で弱めた値)・free = ひもの物理が無かったら(ずれ 0 なら)めり込んでいた量の最大・
  //   pass = 当たりを外した円(grip < 1。横切る手・速すぎる手)が、ひもの手前を通っている量の最大(全部の半径で数えた重なり)・grip = 効きのいちばん小さい値・
  //   over = 腕を上げ始めて、当たりが効き切る前(up)に、効いている円が全部の半径で髪に重なっている量の最大・shift = ずれの最大・jump = 前の update から節がずれを変えた量の最大・live = ずれているひもの名前
  ropeHit() {
    const Q = this._ropes, o = { depth: 0, free: 0, pass: 0, over: 0, shift: 0, jump: 0, grip: 1, live: [] };
    if (!Q) return o;
    const S = this._frameState(), C = new Float64Array(Q.cols.length * 4), A = new Float64Array(C.length);
    this._ropeCircles(S, C);
    A.set(C);
    for (let i = 3; i < A.length; i += 4) A[i] = 1;
    for (const e of Q.list) {
      const rp = e.s.rope, R = rp.R, F = new Float64Array(rp.F0.length), stale = this._ropeStale(e.s), rest = !R.live || stale;
      this._ropeFree(e, S, F);
      o.free = Math.max(o.free, ropeDepth(R, F, C, rp.opt, 'free'));
      if (stale) continue;          // 止めた姿に戻された直後: 次の update で、ずれも効きも捨てる
      o.depth = Math.max(o.depth, ropeDepth(R, F, C, rp.opt, null, rest));
      o.pass = Math.max(o.pass, ropeDepth(R, F, A, rp.opt, 'pass', rest));
      o.over = Math.max(o.over, ropeDepth(R, F, A, rp.opt, null, rest));
      o.jump = Math.max(o.jump, rp.jump);
      if (R.grip) for (const g of R.grip) o.grip = Math.min(o.grip, g);
      if (rest) continue;
      o.live.push(e.name);
      for (let i = 1; i <= R.M; i++) o.shift = Math.max(o.shift, Math.hypot(R.dx[i], R.dy[i]));
    }
    return o;
  }

  _stepChain(s, c, h, before, after, f) {
    const N = c.chain, q = s.cq, v = s.cv;
    if (!s.rj) { s.rj = Float64Array.from(after); s.rvj = new Float64Array(N + 1); s.raj = new Float64Array(N + 1); }
    const w = 2 * Math.PI * c.hz, D = 2 * c.damping * w;
    const wn = w / (2 * Math.sin(Math.PI / (2 * (2 * N + 1)))), K = wn * wn, Di = 0.5 * wn;
    const lim = c.maxPx * 3, ka = 1 - Math.exp(-h * 40);
    for (let j = 1; j <= N; j++) {
      const r = lerp(before[j], after[j], f), rv = (r - s.rj[j]) / h;
      s.raj[j] += ((rv - s.rvj[j]) / h - s.raj[j]) * ka;
      s.rj[j] = r; s.rvj[j] = rv;
    }
    for (let j = 1; j <= N; j++) {
      const up = q[j - 1] - q[j], down = j < N ? q[j + 1] - q[j] : 0;
      const vup = v[j - 1] - v[j], vdown = j < N ? v[j + 1] - v[j] : 0;
      v[j] += h * (K * (up + down) + wallF(q[j], v[j], c.maxPx * j / N, K, D) + Di * (vup + vdown) - D * v[j] - c.gain * s.raj[j]);
      v[j] = clamp(v[j], -lim * 20, lim * 20);
    }
    for (let j = 1; j <= N; j++) q[j] = clamp(q[j] + h * v[j], -3 * c.maxPx * j / N, 3 * c.maxPx * j / N);
  }

  // その層が両目をまたいでいるか(目の間の線 eyes.sideSplitX の両側に 10px 以上ある)
  _twoEyes(L) { const x = this.rig.eyes.sideSplitX, m = L.meta; return m.x < x - 10 && m.x + m.w > x + 10; }

  hairState() {
    const o = {};
    for (const n in this.springs) o[n] = this.springs[n].out;
    return o;
  }

  // px = 高さ。幅は絵の縦横比から決まる
  resize(px) {
    const w = Math.round(px * this.W / this.H);
    if (this.canvas.width !== w || this.canvas.height !== px) {
      this.canvas.width = w;
      this.canvas.height = px;
    }
  }

  render() {
    const gl = this.gl;
    const S = this._frameState();
    gl.viewport(0, 0, this.canvas.width, this.canvas.height);
    const cc = this.clearColor;
    gl.clearColor(cc[0] * cc[3], cc[1] * cc[3], cc[2] * cc[3], cc[3]);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.useProgram(this.prog);
    // view: 映す範囲 [x, y, 幅, 高さ](モデルの座標)。無ければモデルの画面そのまま。画面の外へ出た腕なども撮れるように(点検の道具が使う)
    let VW = this.view || [0, 0, this.W, this.H];
    // 画面に寄る(human.js の zoom 0〜1。rig.json の auto.human.zoom = { gain 倍率 − 1(既定 0.45), pivot [x, y](既定 = 顔の真ん中 head.center) }): 支点を画面の同じ所に置いたまま、全部を 1 + gain × zoom 倍に映す
    if (this._zoom > 1e-4) {
      const Z = this.rig.auto?.human?.zoom || {}, pv = Z.pivot || this.rig.head.center, k = 1 / (1 + (Z.gain ?? 0.45) * this._zoom);
      VW = [pv[0] - (pv[0] - VW[0]) * k, pv[1] - (pv[1] - VW[1]) * k, VW[2] * k, VW[3] * k];
    }
    gl.uniform2f(this.u.canvas, VW[2], VW[3]);
    gl.uniform2f(this.u.origin, VW[0], VW[1]);
    gl.uniform1f(this.u.bias, this.mipBias || 0);
    if (this.rcProg) {
      const U = this.rcProg.u;
      gl.useProgram(this.rcProg.prog);
      gl.uniform2f(U.canvas, VW[2], VW[3]); gl.uniform2f(U.origin, VW[0], VW[1]); gl.uniform1f(U.bias, this.mipBias || 0);
      gl.useProgram(this.prog);
    }
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);

    // 頂点を全部動かす
    if (this.kf) this._kfSync(S);
    for (const L of this.layers) {
      L.alpha = this._layerAlpha(L, S) * (L.kfPart ? L.kfPart.alpha : 1);
      L.underAlpha = 0;
    }
    for (const d of this.order) if (d.under) d.L.underAlpha = Math.max(d.L.underAlpha, this._underAlpha(d.under, S));
    for (const L of this.layers) if ((L.alpha > 0 || L.underAlpha > 0) && !L.hand3d) this._deformLayer(L, S);          // 3D の手は描く時に、絵の四角ごとに形を作る(_drawHand3d)

    // 腕を顔の前へ(rig.json の armFx.frontAfter = レイヤーの名前か、その並び。F66): armR_front / armL_front が n(1 以上)の間、その側の手と前腕側の袖を、
    // いつもの場所(首と顔の後ろ)ではなく frontAfter の n 番目のレイヤーのすぐ上で描く(1 = 顔の前・前髪の後ろ、2 = 前髪の前 など。上腕側の袖は胴の後ろのまま)。
    // 手 → 袖 の順に描く(袖口が手首を隠す)
    const FAs = this.rig.armFx && this.rig.armFx.frontAfter, late = {};
    const list = this.kf ? this.kf.sorted : this.order;
    // _late の印は、このコマの最後まで残す(手の絵は並びの後ろの方にあるので、手前に描いた後で印を消すと、いつもの場所でもう 1 回描かれて、袖口の上に手首が乗る。じゅん「まず袖に入ってないし」)
    for (const d of list) { d.L._late = false; d.L._split = false; }
    // armFx.frontSplit [t0, t1](肘 0 → 手首 1): 手前へ出した前腕の袖を、途中で分けて描く。肘の側(t0 まで)は いつもの場所(胸に垂れる長い髪の後ろ)だけ・
    // t0 → t1 で手前の絵に移る。髪の束が肘のあたりで腕をまたぐ時、束が腕の上に乗って見える(上腕の上を通って前腕の下へもぐって見えない)。手は全部手前のまま
    // (じゅん「動かす手側の房が貫通するんよ」→ 選んだ物「肘は髪が乗る・手は手前」2026-11-27)
    const FSP = this.rig.armFx && this.rig.armFx.frontSplit;
    if (FAs) for (const d of list) {
      const ar = !d.under && d.L.cfg.arm;
      if (!ar || d.L.alpha <= 0 || d.L.name.startsWith('arm_upper') || ar.seg === 'cloth' || ar.onto) continue;          // arm.onto(影)は、落ちる先(上腕・胴)のすぐ上 = いつもの場所で描く          // 上腕側の袖・半袖の布は胴の所のまま
      // 値が整数でない間(n−1 と n の間)は切り替えの途中: いつもの場所にも描いたまま、n 番目の場所の絵をその割合の濃さで重ねる(描く順番がぱっと替わって見えないように)
      const fv = S.v[ar.side === 'r' ? 'armR_front' : 'armL_front'] || 0, n = Math.ceil(fv - 1e-6);
      if (n < 1) continue;
      d.L._lateA = Math.min(1, fv - (n - 1));
      const fa = Array.isArray(FAs) ? FAs[Math.min(n, FAs.length) - 1] : FAs;
      (late[fa] || (late[fa] = [])).push(d.L); d.L._late = true;
      if (FSP && ar.seg !== 'hand') d.L._split = true;
    }
    const drawLate = (l2) => {
      const J = l2._split && this.rig.arms && this.rig.arms[l2.cfg.arm.side];
      if (J) { const dx = J.wrist[0] - J.elbow[0], dy = J.wrist[1] - J.elbow[1], q = dx * dx + dy * dy || 1; this._ramp = [J.elbow[0], J.elbow[1], dx / q, dy / q, FSP[0], FSP[1]]; }
      this._draw(l2, S, l2.alpha * l2._lateA);
      this._ramp = null;
    };
    // 手 → 袖 の順。ただし arm.over の手(袖に手を入れた袖先の絵 = 前腕の袖口を覆う物)は、袖の後 = 袖の上に描く(袖口が 2 つ見えないように。じゅん「袖が2個ある」)
    const lateRank = (L) => (L.cfg.arm.back ? -1 : L.cfg.arm.seg !== 'hand' ? (L.cfg.arm.over ? 2 : 1) : L.cfg.arm.over ? 3 : 0);          // arm.back = 手より先(袖口の奥。拍手の袖の絵)      // 手 → 袖 → 袖口を隠す布(袖と同じ動き)→ 袖先の手
    for (const k in late) late[k].sort((p, q) => lateRank(p) - lateRank(q) || (p.cfg.arm.z || 0) - (q.cfg.arm.z || 0));          // arm.z = 同じ種類の中の順番(大きい物が上)
    // いつもの場所でも 手 → 袖 の順に描く: 顔の前で使う手の絵は並びの後ろの方にあるので、そのままだと前腕の袖の上に描かれる(手前へ切り替わる前の 1 コマだけ、手首が袖口の上に乗っていた。tools/kf_layers.py で見つけた)。
    // 前腕の袖より後ろに並んでいる手は、その側の前腕の袖の直前に描く
    const early = {}; let seenFore = { r: false, l: false };
    for (const d of list) {
      if (d.under) continue;
      const ar = d.L.cfg.arm; d.L._early = false;
      if (d.L.name.startsWith('arm_fore-')) seenFore[d.L.name.slice(-1)] = true;
      else if (ar && ar.seg === 'hand' && !ar.over && seenFore[ar.side] && d.L.alpha > 0) { (early['arm_fore-' + ar.side] || (early['arm_fore-' + ar.side] = [])).push(d.L); d.L._early = true; }
    }
    // arm.before / arm.after = レイヤーの名前: 並びの場所ではなく、そのレイヤーのすぐ前 / すぐ後に描く(肘の重なりの絵 kf_elbowlook.py。並びの最後に足した絵を、前腕の袖の所で描く。
    // 並びの途中に足すと、golden の「何番目のレイヤー」がずれる)。before は、手(early)よりも前
    const pre = {}, post = {};
    for (const d of list) {
      const ar = !d.under && d.L.cfg.arm; d.L._moved = false;
      if (!ar || !(ar.before || ar.after) || !this.byName[ar.before || ar.after]) continue;
      const M = ar.before ? pre : post, k = ar.before || ar.after;
      (M[k] || (M[k] = [])).push(d.L); d.L._moved = true;
    }
    for (const k in post) post[k].sort((p, q) => (p.cfg.arm.z || 0) - (q.cfg.arm.z || 0));
    const drawReg = (L) => {
      if (!(L.alpha > 0)) return;
      if (L.cfg.arm.onto) this._drawOnto(L, S, L.alpha);
      else if (!(L._late && L._lateA >= 1 && !L._split)) this._draw(L, S, L.alpha);
    };
    for (const d of list) {
      const L = d.L;
      if (L._moved && !d.under) { if (late[L.name]) { for (const l2 of late[L.name]) drawLate(l2); delete late[L.name]; } continue; }
      if (!d.under && pre[L.name]) for (const h of pre[L.name]) drawReg(h);
      const a = d.under ? this._underAlpha(d.under, S) : L.alpha;
      // 片目だけ閉じた時(目をこする): 両目が 1 枚に入っている絵(目の間をまたぐ層。まつげ・白目・黒目)は、開いている方の目に合わせて出ているので、閉じた目の側にも つぶれた絵が残る。
      // 左右の開きが違う間だけ、目の間で画面を 2 つに切って、側ごとの濃さで 2 回描く(ふだん = 左右同じ時は今までどおり 1 回)
      const EV = S.v, EC = !this.noEyeSplit && L.cfg.eye && !d.under && this._twoEyes(L) && Math.abs(EV.eyeOpenL - EV.eyeOpenR) > 0.02 ? this.rig.eyes : null;
      if (EC && a > 0) {
        const ef = (L.cfg.lid && EC.lid && EC.lid.eyeFade) || EC.eyeFade, m = smooth(ef[0], ef[1], Math.max(EV.eyeOpenL, EV.eyeOpenR));
        const sp = this._deformPoint(EC.sideSplitX, EC.lineY, L.cfg, S, [0, 0]), px = Math.round((sp[0] - VW[0]) / VW[2] * this.canvas.width);
        gl.enable(gl.SCISSOR_TEST);
        for (const [x0, w, o] of [[0, px, EV.eyeOpenR], [px, this.canvas.width - px, EV.eyeOpenL]]) {
          const k = m > 0 ? smooth(ef[0], ef[1], o) / m : 0;
          if (k > 0 && w > 0) { gl.scissor(x0, 0, w, this.canvas.height); this._draw(L, S, a * k); }
        }
        gl.disable(gl.SCISSOR_TEST);
      } else
      {
        if (!d.under && early[L.name]) for (const h of early[L.name]) if (!(h._late && h._lateA >= 1)) this._draw(h, S, h.alpha);
        if (a > 0 && !(L._late && !d.under && L._lateA >= 1 && !L._split) && !(L._early && !d.under)) this._draw(L, S, a);
      }
      if (!d.under && post[L.name]) for (const h of post[L.name]) drawReg(h);
      if (!d.under && late[L.name]) { for (const l2 of late[L.name]) drawLate(l2); delete late[L.name]; }
    }
    for (const k in late) for (const l2 of late[k]) drawLate(l2);
  }

  // ---------- 中身 ----------
  _initGL(fs = FS) {
    const gl = this.gl;
    const p = gl.createProgram();
    gl.attachShader(p, compile(gl, gl.VERTEX_SHADER, VS));
    gl.attachShader(p, compile(gl, gl.FRAGMENT_SHADER, fs));
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
    this.prog = p;
    this.a = { pos: gl.getAttribLocation(p, 'aPos'), rest: gl.getAttribLocation(p, 'aRest'), uv: gl.getAttribLocation(p, 'aUV'), clip: gl.getAttribLocation(p, 'aClip') };
    this.u = {
      canvas: gl.getUniformLocation(p, 'uCanvas'), origin: gl.getUniformLocation(p, 'uOrigin'),
      tex: gl.getUniformLocation(p, 'uTex'),
      bias: gl.getUniformLocation(p, 'uBias'),
      alpha: gl.getUniformLocation(p, 'uAlpha'),
      maskOnly: gl.getUniformLocation(p, 'uMaskOnly'),
      edgeCut: gl.getUniformLocation(p, 'uEdgeCut'),
      fadeRect: gl.getUniformLocation(p, 'uFadeRect'),
      fadeMul: gl.getUniformLocation(p, 'uFadeMul'),
      mask: gl.getUniformLocation(p, 'uMask'),
      useMask: gl.getUniformLocation(p, 'uUseMask'),
      maskRect: gl.getUniformLocation(p, 'uMaskRect'),
      maskOff: gl.getUniformLocation(p, 'uMaskOff'),
      tone: gl.getUniformLocation(p, 'uTone'),
      toneP: gl.getUniformLocation(p, 'uToneP'),
      toneQ: gl.getUniformLocation(p, 'uToneQ'),
      toneTo: gl.getUniformLocation(p, 'uToneTo'),
      useClip: gl.getUniformLocation(p, 'uUseClip'),
      clipC: gl.getUniformLocation(p, 'uClipC'),
      clipR: gl.getUniformLocation(p, 'uClipR'),
      clipSplit: gl.getUniformLocation(p, 'uClipSplit'),
      useRc: gl.getUniformLocation(p, 'uUseRc'), rcTex: gl.getUniformLocation(p, 'uRcTex'), rcOn: gl.getUniformLocation(p, 'uRcOn'),
      rcCol0: gl.getUniformLocation(p, 'uRcCol0'), rcCol1: gl.getUniformLocation(p, 'uRcCol1'), rcBase: gl.getUniformLocation(p, 'uRcBase'), rcBK0: gl.getUniformLocation(p, 'uRcBK0'), rcBK1: gl.getUniformLocation(p, 'uRcBK1'),
      useRamp: gl.getUniformLocation(p, 'uUseRamp'), ramp: gl.getUniformLocation(p, 'uRamp'), rampT: gl.getUniformLocation(p, 'uRampT'),
    };
  }

  _cfgFor(name) {
    const rig = this.rig;
    let own = rig.layers[name];
    if (!own) {
      const parent = (rig.reviewParents || {})[name] || (name.endsWith('__review') ? name.slice(0, -8) : null);
      if (parent && rig.layers[parent]) own = rig.layers[parent];
      else if (parent) own = { role: 'body' };
    }
    if (!own) { console.warn('rig.json に無いレイヤー(体として扱う):', name); own = { role: 'body' }; }
    return this._roleCfg(own);
  }

  _roleCfg(own) {
    const role = this.rig.roles[own.role];
    if (!role) throw new Error('rig.json に無い role: ' + own.role);
    const c = Object.assign({ head: 0, depth: [0, 0], edgeMin: 1, hangY: null }, role, own);
    if (typeof c.depth === 'number') c.depth = [c.depth, c.depth];
    return c;
  }

  _buildLayers(images) {
    const gl = this.gl;
    const { maxSeg } = this.rig.grid;
    this.layers = this.model.layers.map((m, i) => {
      const cfg = this._cfgFor(m.name);
      const cell = cfg.cell || this.rig.grid.cell;
      // 格子の線はキャンバスの cell の倍数にそろえる(隣り合うレイヤーの継ぎ目で同じ頂点を通り、隙間が出ない)
      const lines = (a, len) => {
        const out = [a];
        for (let g = (Math.floor(a / cell) + 1) * cell; g < a + len; g += cell) out.push(g);
        out.push(a + len);
        if (out.length - 1 > maxSeg) return Array.from({ length: maxSeg + 1 }, (_, i) => a + (i / maxSeg) * len);
        return out;
      };
      const gx = lines(m.x, m.w), gy = lines(m.y, m.h);
      const nx = gx.length - 1, ny = gy.length - 1;
      const nv = (nx + 1) * (ny + 1);
      const rest = new Float32Array(nv * 2), uv = new Float32Array(nv * 2), pos = new Float32Array(nv * 2);
      let k = 0;
      for (let j = 0; j <= ny; j++) for (let i2 = 0; i2 <= nx; i2++) {
        rest[k] = gx[i2]; rest[k + 1] = gy[j];
        uv[k] = (gx[i2] - m.x) / m.w; uv[k + 1] = (gy[j] - m.y) / m.h;
        k += 2;
      }
      pos.set(rest);
      const idx = new Uint16Array(nx * ny * 6);
      let q = 0;
      for (let j = 0; j < ny; j++) for (let i2 = 0; i2 < nx; i2++) {
        const a = j * (nx + 1) + i2, b = a + 1, c = a + nx + 1, d = c + 1;
        idx.set([a, b, c, b, d, c], q); q += 6;
      }
      const tex = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
      gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, images[i]);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      // キーフォームで絵が細く縮む所(奥の横の房は幅が 1/3 ほどになる)は、線が点々にならないように縮小用の絵(ミップマップ)と
      // 斜めの補正(異方性フィルタ)で描く。WebGL2 の時だけ(WebGL1 は 2 のべき乗でない絵にミップマップを使えない)
      if (this.rig.cubism && typeof WebGL2RenderingContext !== 'undefined' && gl instanceof WebGL2RenderingContext) {
        gl.generateMipmap(gl.TEXTURE_2D);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
        this.mipBias = -0.75;   // 全体を少し縮めて映すだけの時(0.6 倍くらいまで)は、前と同じ元の絵で描く(ぼけさせない)
        const af = gl.getExtension('EXT_texture_filter_anisotropic');
        if (af) gl.texParameterf(gl.TEXTURE_2D, af.TEXTURE_MAX_ANISOTROPY_EXT, Math.min(8, gl.getParameter(af.MAX_TEXTURE_MAX_ANISOTROPY_EXT)));
      }
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      const mk = (data, usage, target = gl.ARRAY_BUFFER) => { const b = gl.createBuffer(); gl.bindBuffer(target, b); gl.bufferData(target, data, usage); return b; };
      const fades = (this.rig.ghostFade || []).filter((g) => g.layer === m.name);
      return {
        name: m.name, meta: m, cfg, tex, rest, pos, nIdx: idx.length, fades,
        bPos: mk(pos, gl.DYNAMIC_DRAW), bRest: mk(rest, gl.STATIC_DRAW), bUV: mk(uv, gl.STATIC_DRAW),
        bIdx: mk(idx, gl.STATIC_DRAW, gl.ELEMENT_ARRAY_BUFFER), alpha: 1, underAlpha: 0,
      };
    });
    this._buildHand3d();
    // 描く順。underlays は指定のレイヤーの直後に差分をもう一度(下敷きとして)描く
    const byName = this.byName = Object.fromEntries(this.layers.map((L) => [L.name, L]));
    // 黒目が 虹彩・瞳孔・ハイライト の層に分かれているか(rig.json の layers の irisPart)
    this.irisSplit = this.layers.some((L) => L.cfg.irisPart);
    this.order = [];
    for (const L of this.layers) {
      this.order.push({ L });
      for (const u of this.rig.underlays || []) {
        if (u.after === L.name && byName[u.layer]) this.order.push({ L: byName[u.layer], under: u });
      }
    }
  }

  // 3D の手(rig.json の hand3d。runtime/hand3d.js): 側ごとに 1 つ、並びの最後にレイヤー hand3d-r / hand3d-l を足す(model.json には書かない。絵 = 指の形ごとのアトラス)。
  // 手の絵と同じ扱い(layers の arm { seg: 'hand', hand: '3d' } = 手首で回る・袖より先に描く・顔の前へ出す時は armR_front で手前へ)。毎コマ、向きに合う絵の四角へ頂点と絵の座標を書き直す
  _buildHand3d() {
    const H = this.rig.hand3d, src = this._h3dSrc;
    this.h3d = null;
    if (!H || !src || !this.rig.arms) return;
    const gl = this.gl, N = 2, nv = (N + 1) * (N + 1);
    // 絵(指の形ごとのアトラス。1 枚 2000 × 2300 ほど)は、その形を初めて描く時に GPU へ送る(3D の手を使わないパペット = 道具が作る画面に出さないパペットの大半、で場所を取らない)
    const tex = {}, texOf = (n) => {
      if (tex[n] !== undefined) return tex[n];
      const img = src.images[n];
      if (!img) return (tex[n] = null);
      const t = tex[n] = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, t);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
      gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      if (typeof WebGL2RenderingContext !== 'undefined' && gl instanceof WebGL2RenderingContext) { gl.generateMipmap(gl.TEXTURE_2D); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR); }
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      return t;
    };
    const idx = new Uint16Array(N * N * 6);
    for (let j = 0, q = 0; j < N; j++) for (let i = 0; i < N; i++) { const a = j * (N + 1) + i, b = a + 1, c = a + N + 1, d = c + 1; idx.set([a, b, c, b, d, c], q); q += 6; }
    const mk = (data, usage, target = gl.ARRAY_BUFFER) => { const b = gl.createBuffer(); gl.bindBuffer(target, b); gl.bufferData(target, data, usage); return b; };
    this.h3d = { cfg: H, meta: src.meta, texOf, has: (n) => !!src.images[n], N, layers: {} };
    for (const sd of ['r', 'l']) {
      if (!H.wrist || !H.wrist[sd] || !this.rig.arms[sd]) continue;
      const name = 'hand3d-' + sd, rest = new Float32Array(nv * 2), pos = new Float32Array(nv * 2), uv = new Float32Array(nv * 2);
      const cfg = this._roleCfg(this.rig.layers[name] || { role: 'body', arm: { side: sd, seg: 'hand', hand: '3d' } });
      const w = H.wrist[sd], L = {
        name, meta: { name, x: w[0] - 1, y: w[1] - 1, w: 2, h: 2, visible: true, opacity: 1 }, cfg, tex: null, rest, pos, uv, nIdx: idx.length, fades: [],
        bPos: mk(pos, gl.DYNAMIC_DRAW), bRest: mk(rest, gl.DYNAMIC_DRAW), bUV: mk(uv, gl.DYNAMIC_DRAW), bIdx: mk(idx, gl.STATIC_DRAW, gl.ELEMENT_ARRAY_BUFFER), alpha: 0, underAlpha: 0, hand3d: sd,
      };
      this.layers.push(L); this.h3d.layers[sd] = L;
    }
  }

  // 今の値から、その側の 3D の手に描く絵(1 枚か、混ぜる 2 枚)を決める。返す値 = { shape, S(アトラスの情報), mix: [[絵の番号, 濃さ], …] }。3D の手を出していなければ null
  hand3dState(sd, v = this.values) {
    const K = this.h3d;
    if (!K || !K.layers[sd]) return null;
    const P = sd === 'r' ? 'armR_' : 'armL_', shape = shapeName(K.cfg, v[P + 'h3d']), S = shape && K.meta.shapes[shape];
    if (!S || !K.has(shape)) return null;
    return { shape, S, mix: frameMix(S.frames, v[P + 'palm'] || 0, K.cfg.blend === undefined ? [0.25, 0.75] : K.cfg.blend) };
  }

  // 3D の手を描く: 絵を 1 枚ずつ(混ぜる時は 2 枚。1 枚目は全部の濃さ・2 枚目をその上に重ねる)、その絵の四角に頂点を置き直して、手の絵と同じ変形(手首 → 肘 → 肩 → 体)をかけて描く
  _drawHand3d(L, S, alpha) {
    const K = this.h3d, st = this.hand3dState(L.hand3d, S.v);
    if (!st) return;
    const gl = this.gl;
    L.tex = K.texOf(st.shape);
    if (!L.tex) return;
    for (const [fi, a] of st.mix) {
      const Q = frameQuad(st.S.frames[fi], K.meta.scale / (1 + (S.v[L.hand3d === 'r' ? 'armR_hsize' : 'armL_hsize'] || 0)), st.S.size, K.cfg.wrist[L.hand3d], L.hand3d);
      const hl = 1 + (S.v[L.hand3d === 'r' ? 'armR_hlen' : 'armL_hlen'] || 0), wy = K.cfg.wrist[L.hand3d][1];
      if (hl !== 1) { Q.y0 = wy + (Q.y0 - wy) * hl; Q.y1 = wy + (Q.y1 - wy) * hl; }
      fillQuad(Q, K.N, L.rest, L.uv);
      gl.bindBuffer(gl.ARRAY_BUFFER, L.bRest); gl.bufferSubData(gl.ARRAY_BUFFER, 0, L.rest);
      gl.bindBuffer(gl.ARRAY_BUFFER, L.bUV); gl.bufferSubData(gl.ARRAY_BUFFER, 0, L.uv);
      this._deformLayer(L, S);
      this._drawGeo(L, S, alpha * a);
    }
  }

  // ---------- パーツごとのデフォーマとキーフォーム(rig.json の cubism)----------
  // 考え方は Cubism と同じ: パーツ(レイヤー)は親のデフォーマに入り、デフォーマは親子にできる。
  //   warp     { box: [x0, y0, x1, y1], cols, rows, forms: { "ax,ay": [格子の点ごとのずれ dx, dy, ...] } }(格子の点は行ごとに左から)
  //   rotation { pivot: [x, y], forms: { "ax,ay": { angle(度。時計回りが +), dx, dy, scale } } }
  // forms のキーは angleX, angleY が -1 / 0 / +1 の時の形。間は pchip3 でつなぐ(2 軸は 1 軸ずつ順に)。
  // 子の点は「親が動く前の座標」で親に渡す(子 → 親 → その親 … の順に写す)。箱の外の点は、いちばん近い箱の端と同じだけ動く。
  // parts: { レイヤー名: { deformer, alpha: { "ax,ay": 濃さ }, order: { "ax,ay": 描く順 }, body: true(頭について行かない所にもキーフォームを足す) } }
  //   order は数字(model.json の並びの番号。小数で間に入る)か "above:レイヤー名" / "below:レイヤー名"
  _buildKf() {
    const C = this.rig.cubism, X = this.rig.deformers;
    this.kf = null; this.bodyW = null; this._live = []; this._breathN = null;
    if (!C && !X) return;
    // デフォーマの親子の木(runtime/deformers.js。組み合わせごとの伝わり方は公式の決まりどおり)。頭まわり = cubism.json、体まわり = rig.json の deformers
    const all = { ...(C ? C.deformers : null) };
    const cub = new Set(Object.keys(all));          // 頭まわり(cubism.json)のデフォーマの名前
    for (const [name, d] of Object.entries(X || {})) if (name[0] !== '_') all[name] = this._bodyDeformer(name, d);
    // _parents { 子: 親 }: 頭まわりの木の根(頭の回転・首)を、体まわりの木につなぐ
    for (const [child, parent] of Object.entries((X && X._parents) || {})) {
      if (!all[child]) continue;          // 頭まわりの木を読まない時(道具が、キーフォームなしの形と比べる時)は、つなぐ相手が無い
      all[child] = { ...all[child], parent };
    }
    // _plus { デフォーマ: 足すキーのワープ }: 頭まわりのデフォーマに、体の動きについてのキーを足す(首 neck + 首の付け根の配り方 neckLean)
    for (const [name, plus] of Object.entries((X && X._plus) || {})) if (all[name]) all[name] = { ...all[name], plus };
    const tree = buildTree(all), defs = tree.byName;
    for (const m of this._live) m.node = defs[m.name];
    this._breathW = this._breathN ? defs[this._breathN] : null;          // 胸がふくらむ呼吸のワープ(腕が、肩の点での動きを読む)
    // full = 頭まわりの木の根が全部、体まわりの木につながっている(頭の側のアートメッシュも、木だけで動く)
    const full = !!X && cub.size > 0 && [...cub].every((n) => { let d = defs[n]; while (d.parent) d = d.parent; return !cub.has(d.name); });
    const swayName = Object.keys(X || {}).find((n) => X[n].make === 'sway');
    // 体の格子(体の左右・前後)。腕・首・紐の揺れが、その場所の体の動きを読むのにも使う(_bodyShift)
    const bn = Object.keys(X || {}).find((n) => X[n].from === 'bodyWarp');
    if (bn) { this.bodyW = defs[bn]; this.bodyW.lag = this.rig.bodyWarp.lag || null; }
    // 体の側のアートメッシュ: roles / layers の deformer = 親のデフォーマの名前(頭まわりは下の cubism.parts)
    for (const L of this.layers) {
      if (!L.cfg.deformer) continue;
      if (!defs[L.cfg.deformer]) throw new Error('デフォーマが無い: ' + L.cfg.deformer + '(レイヤー ' + L.name + ')');
      L.cfg._tree = defs[L.cfg.deformer];
    }
    // グルー(roles / layers の glue = 体の側の親の名前): 頭について行く割合(head)が 1 より小さい所を、頭の側の鎖と、この親からの鎖の間でつなぐ
    for (const L of this.layers) {
      if (!L.cfg.glue) continue;
      if (!defs[L.cfg.glue]) throw new Error('デフォーマが無い: ' + L.cfg.glue + '(レイヤー ' + L.name + ' の glue)');
      L.cfg._glue = defs[L.cfg.glue];
    }
    const baseOf = (n) => this.order.findIndex((o) => !o.under && o.L.name === n);
    const parts = [];
    let hasOrder = false;
    this.order.forEach((o, i) => { o.base = i; o.key = i; });
    for (const [name, pc] of Object.entries((C && C.parts) || {})) {
      const L = this.byName[name];
      if (!L) { console.warn('cubism.parts に、model.json に無いレイヤー:', name); continue; }
      const part = { L, D: null, alphaT: null, orderT: null, alpha: 1, order: baseOf(name), one: new Float32Array(1) };
      if (pc.deformer) {
        if (!defs[pc.deformer]) throw new Error('cubism: デフォーマが無い: ' + pc.deformer);
        part.D = defs[pc.deformer];
        L.cfg._kf = part.D;
        // 頭まわりの木の、いちばん上の親(体まわりの木のデフォーマ)。自分のキーの動きだけを取り出す時に、ここで止める
        let top = part.D; while (top && cub.has(top.name)) top = top.parent;
        L.cfg._kfTop = top;
        if (full && typeof L.cfg.head !== 'number' && !L.cfg.glue) throw new Error('頭について行く割合が坂の部品には glue(体の側の親)が要る: ' + name);
        if (pc.body) L.cfg._kfBody = true;
      }
      const table = (obj, base, conv) => kfTable(Object.fromEntries(Object.entries(obj).map(([k, v]) => [k, [conv(v)]])), [base]);
      if (pc.alpha) part.alphaT = table(pc.alpha, 1, (v) => v);
      if (pc.order) {
        hasOrder = true;
        part.orderT = table(pc.order, part.order, (v) => {
          if (typeof v === 'number') return v;
          const [how, ref] = v.split(':'), b = baseOf(ref);
          if (b < 0) throw new Error('cubism: order の相手のレイヤーが無い: ' + v);
          return b + (how === 'below' ? -0.5 : 0.5);
        });
      }
      L.kfPart = part;
      parts.push(part);
    }
    this.kf = { tree, defs: tree.defs, byName: defs, parts, hasOrder, ax: null, ay: null, sorted: this.order, S: null, full, sway: swayName ? defs[swayName] : null };
    // デフォーマのキーを決めるパラメータの読み方: 首の向き・体の向きは、遅れや上書きを入れた後の値(_frameState)。ほかは今の値
    this._kfRead = (n) => { const S = this.kf.S; return n === 'angleX' ? S.ax : n === 'angleY' ? S.ay : n === 'bodyX' ? S.bx : n === 'bodyY' ? S.by : n === 'breathHead' ? S.bh : S.v[n]; };
  }

  // 今の angleX / angleY での、デフォーマの形・パーツの濃さ・描く順を計算する(同じ角度なら計算し直さない)
  _kfSync(S) {
    const K = this.kf;
    K.S = S;
    for (const m of this._live) {
      if (m.lean) continue;
      if (!m.tilt) { m.node.gain = m.src.px; continue; }
      const a = this.rig.head.angleZ.deg * m.tilt;
      if (m.node.linear[0][0] !== a) { m.node.linear[0][0] = a; m.node.px = NaN; }
    }
    syncTree(K.tree, this._kfRead);          // デフォーマごとに、自分のパラメータの値が変わった物だけ計算し直す
    // 首の付け根の配り方(lean): 体の格子の今の形から、自分の形を作る(体の格子が変わった時だけ)
    for (const m of this._live) {
      if (!m.lean) continue;
      const B = K.byName[m.of], key = B.px + ',' + B.py + ',' + B.gain;
      if (m.key === key) continue;
      m.key = key;
      const n = m.node, c = n.cur, d = this._wd || (this._wd = [0, 0]), [r0, r1] = m.lean;
      for (let j = 0, q = 0; j <= n.rows; j++) {
        const y = n.y0 + n.h * j / n.rows, t = clamp((y - r0) / (r1 - r0), 0, 1);
        for (let i = 0; i <= n.cols; i++, q += 2) { warpAt(B, n.x0 + n.w * i / n.cols, Math.max(y, r1), d); c[q] = d[0] * t; c[q + 1] = d[1] * t; }
      }
    }
    if (K.ax === S.ax && K.ay === S.ay) return;
    K.ax = S.ax; K.ay = S.ay;
    for (const p of K.parts) {
      if (p.alphaT) p.alpha = clamp(kfEval(p.alphaT, S.ax, S.ay, p.one, lin3)[0], 0, 1);
      if (p.orderT) p.order = kfEval(p.orderT, S.ax, S.ay, p.one, lin3)[0];
    }
    if (K.hasOrder) {
      for (const o of this.order) o.key = !o.under && o.L.kfPart ? o.L.kfPart.order : o.base;
      K.sorted = [...this.order].sort((a, b) => a.key - b.key || a.base - b.base);
    }
  }

  // ---------- 体まわりのデフォーマ(rig.json の deformers)----------
  // 頭のデフォーマと同じ木に入る(親子は parent)。書き方:
  //   { parent, params, from: "bodyWarp" } = 体の格子(rig.json の "bodyWarp": "body.json"。道具 tools/kf_body.py が見本から作る。体の左右 bodyX・前後 bodyY)
  //   { parent, params, make: "sway" | "breath" | "follow" } = 値に比例する体の動き。形と強さは、前からの設定をそのまま読む:
  //       sway   = 体の傾き(body.sway { px, headY, bottomY }: 絵の下の端を止めたまま、上へ行くほど横へ。headY で px)
  //       breath = 呼吸(breath { px, topY, bottomY }: topY より上は px だけ上へ、bottomY で 0)
  //       follow = 首振りにつられて体も少し同じ向きへ(body.angleX { px, topY, bottomY })
  // 体の向きは首の向きとは別のパラメータ(首を振っても体は回らない。じゅん「常に体も動かすのはちがう / 分けたい」)
  _bodyDeformer(name, d) {
    const r = this.rig;
    if (d.from === 'bodyWarp') {
      const B = r.bodyWarp;
      if (!B || typeof B !== 'object') throw new Error('deformers.' + name + ': rig.json に bodyWarp が無い');
      return { type: 'warp', parent: d.parent, params: d.params, box: B.box, cols: B.cols, rows: B.rows, forms: B.forms, gain: B.gain ?? 1 };
    }
    // lean = 首の付け根の配り方(体の左右・前後 bodyX / bodyY についての、首のキー。_plus で首のデフォーマ for に足す)。形は、体の格子(of)から毎回作る:
    //   付け根の高さ range[1] より下 = 体の格子と同じだけ動く / あごの下 range[0] より上 = 動かない / その間 = 付け根の高さの動きを、まっすぐ配る(首全体がなだらかに傾く)
    // 配らないと、頭について行く上の方は動かず、下の方だけが大きくずれて、首が根元で折れて見える(F40「体だけ動かすと首ら辺に違和感」)
    // 格子の縦の線は体の格子の線にそろえ、横の線は 1px ごと(折れ目の高さを通るので、体の格子を直に読むのと同じ値になる)
    if (d.make === 'lean') {
      if (!r.cubism || !r.cubism.deformers[d.for]) return { type: 'warp', params: [null, null], box: [0, 0, 1, 1], cols: 1, rows: 1, forms: {} };          // 頭まわりの木を読まない時
      const B = r.bodyWarp, pb = r.cubism.deformers[d.for].box, cw = (B.box[2] - B.box[0]) / B.cols, rh = (B.box[3] - B.box[1]) / B.rows;
      const x0 = B.box[0] + Math.floor((pb[0] - B.box[0]) / cw) * cw, x1 = B.box[0] + Math.ceil((pb[2] - B.box[0]) / cw) * cw;
      const y0 = d.range[0], y1 = B.box[1] + Math.ceil((Math.max(d.range[1], pb[3]) - B.box[1]) / rh) * rh;
      this._live.push({ name, lean: d.range, of: d.of, key: null });
      // キーは体の格子から作るので、ここの params は空にしておく(木の計算が形を上書きしない)。rig.json の params は「何で動くか」の表示
      return { type: 'warp', params: [null, null], box: [x0, y0, x1, y1], cols: Math.round((x1 - x0) / cw), rows: Math.round(y1 - y0), forms: {} };
    }
    // tilt = かしげ(angleZ)。頭の支点(head.pivot)のまわりに、±1 で head.angleZ.deg × scale 度(首は scale 0.5 = 半分だけ傾く)。hang: true = 垂れた髪は回さない
    if (d.make === 'tilt') {
      this._live.push({ name, tilt: d.scale ?? 1 });
      return { type: 'rotation', parent: d.parent, params: d.params, pivot: r.head.pivot, linear: true, hang: d.hang, forms: { '1,0': { angle: r.head.angleZ.deg * (d.scale ?? 1) } } };
    }
    // breathHead = 呼吸での頭の上下(breath.head { px, lag }): 頭の側の木の親。丸ごと px だけ上へ(値は、呼吸の値を lag 秒遅れて追う breathHead)。
    //   胸(breath)の子にしないので、頭は胸・肩より小さく、少し遅れて動く。首・垂れた髪は、頭の側とこの体の側(グルー)の間を、頭について行く割合でつなぐ
    if (d.make === 'breathHead') {
      const H = r.breath && r.breath.head;
      if (!H) throw new Error('deformers.' + name + ': rig.json の breath.head が無い');
      this._live.push({ name, src: H });
      return { type: 'warp', parent: d.parent, params: d.params, box: [0, 0, this.W, this.H], cols: 1, rows: 1, forms: { '1,0': [0, -1, 0, -1, 0, -1, 0, -1] }, linear: true };
    }
    // breath で breath.chest がある時 = 胸がふくらむ呼吸(F68「呼吸は胸が動いた方がいいんじゃない?」)。形は breathForm(下)。無ければ前からの形(上半身が丸ごと上下)
    if (d.make === 'breath' && r.breath && r.breath.chest) {
      const B = r.breath, y1 = B.bottomY, top = B.topY - (y1 - B.topY), cols = 24, rows = Math.max(8, Math.round((y1 - top) / 40)), F = [], o = [0, 0];
      for (let j = 0; j <= rows; j++) for (let i = 0; i <= cols; i++) { breathForm(B, this.W * i / cols, top + (y1 - top) * j / rows, o); F.push(o[0], o[1]); }
      this._live.push({ name, src: B });
      this._breathN = name;
      return { type: 'warp', parent: d.parent, params: d.params, box: [0, top, this.W, y1], cols, rows, forms: { '1,0': F }, linear: true, children: d.children };
    }
    const src = { sway: r.body && r.body.sway, breath: r.breath, follow: r.body && r.body.angleX }[d.make];
    if (!src) throw new Error('deformers.' + name + ': make "' + d.make + '" の元の設定が無い');
    // 1px の時の形を作り、強さ(px)は毎回設定から読む(_live。画面の調整で px を動かしても効く)。
    // 形は高さだけで決まる折れ線なので、折れ目(y0)と下の端(y1)に格子の線を置く(箱の上の端は y0 より同じだけ上。そこから上は端と同じ)
    const y1 = src.bottomY, y0 = d.make === 'sway' ? src.headY : src.topY, top = y0 - (y1 - y0);
    const f = d.make === 'sway' ? [2, 1, 0] : [1, 1, 0], F = [];
    for (const v of f) for (let i = 0; i < 2; i++) F.push(d.make === 'breath' ? 0 : v, d.make === 'breath' ? -v : 0);
    this._live.push({ name, src });
    return { type: 'warp', parent: d.parent, params: d.params, box: [0, top, this.W, y1], cols: 1, rows: 2, forms: { '1,0': F }, linear: true, children: d.children };
  }
  // 体の格子が (x, y) の点を動かす量 [dx, dy]。箱の外の点は、いちばん近い箱の端と同じだけ動く。入れ物は使い回す(呼んだ側が先に値を取っておく)
  _bodyShift(x, y, S) {
    this._kfSync(S);
    return warpAt(this.bodyW, x, y, this._bs || (this._bs = [0, 0]));
  }

  // 1 点を、デフォーマ D から親へ順に写す。out に [x, y]
  _kfPoint(x, y, D, S, out) {
    this._kfSync(S);
    return treePoint(x, y, D, out);
  }

  // 道具用: レイヤーの元の位置 (x, y) が、その値(省くと今の値)でどこに描かれるか。揺れもの(ばね)の分は入らない。今の状態は変えない
  pointAt(layerName, x, y, values) {
    const L = this.byName[layerName];
    if (!L) throw new Error('無いレイヤー: ' + layerName);
    const S = this._frameState(values ? { ...this.values, ...values } : this.values), out = [0, 0];
    this._deformPoint(x, y, L.cfg, S, out);
    return out;
  }

  _updateParams(dt) {
    const A = this.rig.auto, rand = this.rand, t = this.time;
    const out = {};
    for (const k in PARAMS) out[k] = PARAMS[k].def;
    const F = this.follow;
    if (F.active) {
      F.idle += dt;
      if (F.idle > A.follow.idleSeconds) F.active = false;
    }
    const fTarget = F.active ? [F.tx, F.ty] : [0, 0];
    const kf = 1 - Math.exp(-dt / A.follow.tau), ke = 1 - Math.exp(-dt / A.follow.eyeTau);
    F.x += (fTarget[0] - F.x) * kf; F.y += (fTarget[1] - F.y) * kf;
    F.ex += (fTarget[0] - F.ex) * ke; F.ey += (fTarget[1] - F.ey) * ke;
    const followW = Math.min(1, Math.hypot(F.x, F.y) * 4 + (F.active ? 1 : 0));
    // 追従のかしげ: 向いた方へ首をかしげる。上を向く時だけ強くできる(rig.json の auto.follow.tilt。F17)
    const FT = A.follow.tilt || { base: 0.25, up: 0 };
    const followZ = -F.x * followW * (FT.base + FT.up * Math.max(F.y * followW, 0));

    // 人間らしい通常モード(rig.json の auto.human。on の時だけ。runtime/human.js。F57): 目線・姿勢・小さな仕草をここが決める。
    // 無ければ今までどおり(首は波でゆらゆら・目線はランダム)。マウス追従の間は休む
    const HU = this.auto && A.human && A.human.on !== false ? (this._hum || (this._hum = new Human(A.human, rng(this.seed * 7 + 9)))) : null;
    const hu = HU ? HU.step(dt, t, { busy: followW > 0.02 }) : null;
    this._zoom = hu ? hu.zoom : 0;          // 画面に寄る(データの仕草の zoom の行。render が映す範囲を縮める)
    const stillK = hu ? hu.still : 1;
    if (hu) {
      // 微笑み: 表情が何も出ていない時だけ出す。人が表情を変えたら手を引く
      if (hu.expr && this.exprTarget == null) { this.setExpression(hu.expr); this._humExpr = hu.expr; }
      else if (!hu.expr && this._humExpr && this.exprTarget === this._humExpr) { this.setExpression(null); this._humExpr = null; }
      else if (this._humExpr && this.exprTarget !== this._humExpr) this._humExpr = null;
    } else if (this._humExpr) { if (this.exprTarget === this._humExpr) this.setExpression(null); this._humExpr = null; }

    if (this.auto) {
      // 呼吸
      this.breathPhase += dt * 2 * Math.PI / (A.breathPeriod * (1 + 0.08 * this.noiseZ(t * 0.07 + 40)));
      out.breath = (this.rig.breath.idle ?? 1) * (0.5 - 0.5 * Math.cos(this.breathPhase));          // breath.idle = ふだんの呼吸の深さ(1 = いっぱいに吸う。深呼吸・あくびは 1 まで吸う)
      if (hu && hu.breath > out.breath) out.breath = hu.breath;          // あくび・深呼吸: 大きく吸う
      // まばたき
      const B = this.blink, bl = A.blink;
      if (hu && hu.lid < 0.999 && B.t < 0 && B.next < t + 0.4) B.next = t + 0.4;          // あくびでまぶたを下げている間は、ふだんのまばたきを待たせる(閉じる所でちらつく)
      if (B.t < 0 && (t >= B.next || (hu && hu.blink))) B.t = 0;
      let close = 0;
      if (B.t >= 0) {
        B.t += dt;
        const tc = bl.close, th = tc + bl.hold, to = th + bl.open;
        if (B.t < tc) close = smooth(0, 1, B.t / tc);
        else if (B.t < th) close = 1;
        else if (B.t < to) close = 1 - smooth(0, 1, (B.t - th) / bl.open);
        else {
          B.t = -1; B.phase = 0;
          B.next = t + (rand() < A.doubleBlinkChance ? 0.08 + rand() * 0.06 : lerp(A.blinkInterval[0], A.blinkInterval[1], rand()));
        }
      }
      out.eyeOpenL = out.eyeOpenR = 1 - close;
      // 開く時の跳ね(auto.blink.bounce { hz, zeta }): 閉じる・閉じたままは今までどおり。開く所だけ、ばねで 1 へ(行き過ぎてから戻る)
      const BO = bl.bounce;
      if (BO && BO.on !== false) {
        const Ld = this.lid, tc = bl.close, th = tc + bl.hold;
        if (B.t >= 0 && B.t < tc) { if (B.phase !== 1) { B.phase = 1; Ld.from = Ld.o; } Ld.o = Ld.from * (1 - smooth(0, 1, B.t / tc)); Ld.v = 0; }
        else if (B.t >= 0 && B.t < th) { Ld.o = 0; Ld.v = 0; B.phase = 2; }
        else {
          const w = 2 * Math.PI * BO.hz, n = Math.max(1, Math.ceil(dt * 240)), h = dt / n;
          for (let i = 0; i < n; i++) { Ld.v += h * (w * w * (1 - Ld.o) - 2 * BO.zeta * w * Ld.v); Ld.o += h * Ld.v; }
        }
        out.eyeOpenL = out.eyeOpenR = Ld.o;
      }
      // 自動の時は口を閉じて待つ(開くのはマイクか set)
      out.mouthOpen = 0;
      // 人間らしい通常モードのあくび: 口を開け、目を閉じる
      if (hu) { if (hu.mouth > 0.01) { out.mouthOpen = hu.mouth; if (!('mouthOpen' in this.manual)) this.setVowel(hu.vowel); } if (hu.lid < 0.999) { const lo = hu.lidOther ?? hu.lid, hs = hu.handSide; out.eyeOpenR *= hs === 'l' ? lo : hu.lid; out.eyeOpenL *= hs === 'r' ? lo : hu.lid; } }          // 手の側の目 = lid・反対の目 = lidOther(右手 = 画面の左の目 eyeOpenR)
      // 首の揺らぎ
      const sw = A.sway, ts = t * sw.speed;
      let sx = sw.angleX * this.noiseX(ts) * stillK, sy = sw.angleY * this.noiseY(ts + 11) * stillK, sz = sw.angleZ * this.noiseZ(ts + 23) * stillK;
      if (hu) { sx += hu.headX; sy += hu.headY; sz += hu.headZ * 7 / this.rig.head.angleZ.deg; }          // human.js の首のかしげは「7 度で ±1」の時の量(かしげの最大を広げても、ふだんの量は同じ。F60)
      // 体の揺らぎ(auto.sway.bodyZ): 体ごとゆっくり左右に傾く。頭の位置が動く(首の揺らぎとは別の波)
      if (sw.bodyZ) out.bodyZ = sw.bodyZ * this.noiseBody(t * (sw.bodySpeed ?? sw.speed) + 57) * stillK;
      if (hu) out.bodyZ += hu.bodyZ;
      // 目線
      const G = this.gaze, ga = A.gaze;
      if (hu) { G.x = G.tx = hu.eyeX; G.y = G.ty = hu.eyeY; }
      else if (t >= G.next) {
        if (rand() < ga.centerChance) { G.tx = 0; G.ty = 0; }
        else { G.tx = (rand() * 2 - 1) * ga.range[0]; G.ty = (rand() * 2 - 1) * ga.range[1]; }
        G.next = t + lerp(ga.hold[0], ga.hold[1], rand());
      }
      const kg = 1 - Math.exp(-dt / ga.tau);
      if (!hu) { G.x += (G.tx - G.x) * kg; G.y += (G.ty - G.y) * kg; }
      const mix = 1 - followW * (1 - A.follow.swayMix);
      out.angleX = sx * mix + F.x * followW;
      out.angleY = sy * mix + F.y * followW;
      out.angleZ = sz * mix + followZ;
      out.eyeX = lerp(G.x, F.ex, followW);
      out.eyeY = lerp(G.y, F.ey, followW);
    } else if (followW > 0) {
      out.angleX = F.x * followW; out.angleY = F.y * followW; out.angleZ = followZ;
      out.eyeX = F.ex * followW; out.eyeY = F.ey * followW;
    }
    // 体の向きの自動(rig.json の auto.body。無ければ体は自分では回らない = スライダーか set だけ):
    //   follow { from, gain } = 首を from より大きく振り向いた時だけ、体もついて来る(首が from で 0、振り切りで gain)
    //   sway・swaySpeed       = ふだんの揺れに、体の向きを少しだけ混ぜる(首とは別の波。自動の時だけ)
    // 首を少し振っただけでは体は回らない(じゅん「常に体も動かすのはちがう」)。手で入れた値(set)が勝つ
    const AB = A.body;
    if (AB) {
      const hx = 'angleX' in this.manual ? this.manual.angleX : out.angleX;
      let b = 0;
      if (AB.follow) b += Math.sign(hx) * clamp((Math.abs(hx) - AB.follow.from) / (1 - AB.follow.from), 0, 1) * (AB.follow.gain ?? 1);
      if (AB.sway && this.auto) b += AB.sway * this.noiseBody(t * (AB.swaySpeed ?? 0.09) + 131) * stillK;
      if (hu) b += hu.bodyX;
      out.bodyX = b;
      // 体の前後(bodyY。反る +・かがむ −)も同じ考え方: followY = 首を大きく上下に向けた時だけ体もついて来る・swayY = ふだんの揺れに少し混ぜる
      if (AB.followY || AB.swayY) {
        const hy = 'angleY' in this.manual ? this.manual.angleY : out.angleY;
        let c = 0;
        if (AB.followY) c += Math.sign(hy) * clamp((Math.abs(hy) - AB.followY.from) / (1 - AB.followY.from), 0, 1) * (AB.followY.gain ?? 1);
        if (AB.swayY && this.auto) c += AB.swayY * this.noiseBody(t * (AB.swayYSpeed ?? 0.09) + 211) * stillK;
        out.bodyY = c;
      }
    }
    if (hu) out.bodyY += hu.bodyY;
    // 身振り: 腕の関節と手の差し替えを書く(表情・目線・口・首はそのまま動く。手で入れた値 set が勝つ)
    const gv = this.gest.step(dt);
    if (gv) for (const k in gv) {
      // 腕の関節と手は書き込む。首(angleX / Y / Z)は、自動の動きやマウス追従に足す(身振りにつられて頭も少し動く)
      if (k.startsWith('arm')) out[k] = gv[k]; else if (k in out) out[k] += gv[k];
    }
    // 顔の前へ手を持っていく仕草(rig.json の armFx.poses.<名前> = { side, shoulder, elbow, wrist, lift, short, shortEnd, hand, front, wiggle }。F66):
    // human.js の hand(0〜1)と handPose(名前)で、下ろした腕 → その姿 へ動かす。short は途中だけ(前腕がこちらを向いて体の前を上がっていく)、shortEnd は着いた時の short、liftMid は途中だけ上腕を短く(腕を外から上げる姿で、横へ大きく振れないように)。
    // hand = 着いた時の手の絵(armFx.hands の名前)・front = 描く場所(armFx.frontAfter の何番目)・wiggle { wrist, hz } = 着いている間、手首を小さく振る(目をこする)。
    // 身振り(手を振る・ピース)がその腕を使っている間は出さない
    // どちらの手で出すかは human.js の handSide(r / l / both。仕草のたびにくじ引き・合図で指定もできる)。左右は同じ角度(腕の計算が左右を裏返す)
    const YP = this.rig.armFx && this.rig.armFx.poses, YC0 = YP && hu && hu.hand > 0.002 && YP[hu.handPose];
    // 両手で出す時だけ変える値(仕草の both { … }。例: 途中の前腕の縮めを増やして、両手がおなかの前で交差しないようにする)
    const YC = YC0 && hu.handSide === 'both' && YC0.both ? { ...YC0, ...YC0.both } : YC0;
    if (YC) for (const sd of hu.handSide === 'both' ? ['r', 'l'] : [hu.handSide || YC.side || 'r']) {
      const P = sd === 'l' ? 'armL_' : 'armR_', u = hu.hand;
      if (gv && (P + 'shoulder') in gv) continue;
      const wg = YC.wiggle ? YC.wiggle.wrist * Math.sin(2 * Math.PI * YC.wiggle.hz * t) * clamp((u - 0.85) / 0.1, 0, 1) : 0;
      // 通り道(じゅん「これもおねがい」= 手がおなかの前を横向きに通る・指が一瞬横を指す): 途中は前腕がこちらを向く(short)ので、
      //   手首を先に起こして(wristLead 度。途中だけ)手が横を向く時間を短くし、手の絵は握った手(armFx.transit)にする = こちらを向いた手に見える。着く少し前に、その仕草の手に替える
      const FX = this.rig.armFx, lead = (YC.wristLead ?? FX.wristLead ?? 0) * Math.sin(Math.PI * Math.pow(u, YC.leadPow ?? FX.leadPow ?? 1));          // leadPow が 1 より小さいと、上げ始めに早く手首が起きる
      const mid = Math.pow(Math.sin(Math.PI * u), YC.midPow ?? 1);          // 途中だけ効く量の山(midPow が小さいほど、早く縮んで遅く伸びる)
      const V = YC.via;
      if (V) {
        // via { at, shoulder, elbow, lift, short }: 2 段で動かす(目をこする)。前半(hand 0 → at)は体の前を通って via の姿(握った手を胸の前へ)。
        // 後半(at → 1)は、そこから肘を外へ回して着いた姿へ。肘の角度は、前半の − の向きと同じ回り方を + で数え直して(+360)つなぐ = 見た目は跳ばない。腕のばねの今の値も同じだけずらす
        const hi = u >= V.at, W = this._viaWrap || (this._viaWrap = {}), sp = this._armSpr && this._armSpr[P + 'elbow'];
        const wrap = V.elbow < 0 ? 360 : 0;          // via の肘が −(体の前を通る)の時だけ数え直す。+(外から回す)ならそのままつながる
        if (hi !== !!W[sd]) { if (sp) sp.x += hi ? wrap : -wrap; W[sd] = hi; }
        if (!hi) {
          const k = u / V.at;
          out[P + 'shoulder'] = V.shoulder * k; out[P + 'elbow'] = V.elbow * k; out[P + 'wrist'] = 0; out[P + 'lift'] = (V.lift || 0) * k; out[P + 'short'] = (V.short || 0) * Math.sin(Math.PI / 2 * k) + (V.shortMid || 0) * Math.sin(Math.PI * k);
        } else {
          const k = (u - V.at) / (1 - V.at), L = (a0, a1) => a0 + (a1 - a0) * k;
          out[P + 'shoulder'] = L(V.shoulder, YC.shoulder); out[P + 'elbow'] = L(V.elbow + wrap, YC.elbow) + wg * 0.35; out[P + 'wrist'] = L(0, YC.wrist || 0) + wg;
          out[P + 'lift'] = L(V.lift || 0, YC.lift || 0); out[P + 'short'] = L(V.short || 0, YC.shortEnd || 0);
        }
      } else {
        // 上げる順番(armFx.order { shoulder, elbow }。仕草ごとに上書きできる): 肩(と lift)・肘の進み方の指数。1 = 同時。肩を 1 より小さく・肘を 1 より大きくすると、先に肘が持ち上がってから前腕が上がる
        const OD = YC.order || FX.order, us = OD ? Math.pow(u, OD.shoulder ?? 1) : u, ue = OD ? Math.pow(u, OD.elbow ?? 1) : u;
        // sweep: "front" = 肘を外へ張った姿(肘 +)へ、前腕を体の前を通して持っていく(目をこする B)。肘の角度を − の向きに回し続けて着く(着いた角度 − 360 へ向かう)。
        //   手は体のわきをほぼまっすぐ上がる(+ の向きにそのまま回すと、前腕が外へ振り出されて「やあ」と手を挙げたようになる)。−180 を越えたら + の数え方に直す(腕のばねの今の値も同じだけずらす)
        const eU = (YC.sweep === 'front' ? YC.elbow - 360 : YC.elbow) * ue, wr = eU < -180, SW = this._swWrap || (this._swWrap = {}), spE = this._armSpr && this._armSpr[P + 'elbow'];
        if (YC.sweep && wr !== !!SW[sd]) { if (spE) spE.x += wr ? 360 : -360; SW[sd] = wr; }
        out[P + 'shoulder'] = YC.shoulder * us; out[P + 'elbow'] = (wr ? eU + 360 : eU) + wg * 0.35; out[P + 'wrist'] = (YC.wrist || 0) * u + wg + lead;
        out[P + 'lift'] = (YC.lift || 0) * us + (YC.liftMid || 0) * mid; out[P + 'short'] = (YC.short || 0) * mid + (YC.shortEnd || 0) * u;
      }
      // 追尾(じゅん「位置じゃなくて目に追尾させられる?」。仕草の track = "eye" | "mouth"): 手の行き先を、顔の今の目・口の場所に合わせる。横や上下を向いても手がそこへ行く。
      //   顔のその点が正面の時からどれだけ動いたかを見て、手首が同じだけ動くように肩と肘の角度を足す(手首の動き方をその場で測って解く。2 回くり返す)。着く手前(hand 0.4〜0.9)からだんだん効かせる
      if (YC.track) {
        const d = this._trackShift(YC.track, sd), am = smooth(0.4, 0.9, u), J = this.rig.arms[sd];
        if (d && am > 0 && J) {
          if (J.side !== sd) J.side = sd;
          // 腕は、肩の所の体の動き(体の向き bodyX・呼吸・傾き)に固いまま乗って動く。顔の点の動きからその分を引かないと、体が回った分だけ手が行き過ぎる
          // (じゅん「あくびでめっちゃ口から手がはずれてる」= 顔を左右 25 度に向けると、手のひらが口から 100〜130px 外れていた)
          const HL = (this._handL || (this._handL = {}))[sd] || (this._handL[sd] = this.layers.find((l) => l.cfg.arm && l.cfg.arm.seg === 'hand' && l.cfg.arm.side === sd));
          if (HL) {
            const S0 = this._frameState(), V0 = S0.v, q = this._deformPoint(J.wrist[0], J.wrist[1], HL.cfg, S0, [0, 0]);
            const a0 = armPoint(J.wrist[0], J.wrist[1], 'hand', J, { shoulder: V0[P + 'shoulder'], elbow: V0[P + 'elbow'], wrist: V0[P + 'wrist'], short: V0[P + 'short'], lift: V0[P + 'lift'] }, [0, 0]);
            d[0] -= q[0] - a0[0]; d[1] -= q[1] - a0[1];
          }
          // trackOff [x, y](px): 手の行き先を、顔の点からずらす量。x の + = 顔の真ん中へ寄せる向き(右手は画面の右・左手は画面の左)
          if (YC.trackOff) { d[0] += (sd === 'l' ? -1 : 1) * YC.trackOff[0]; d[1] += YC.trackOff[1]; }
          const ang = { shoulder: out[P + 'shoulder'], elbow: out[P + 'elbow'], wrist: out[P + 'wrist'], short: out[P + 'short'], lift: out[P + 'lift'] };
          const W = (o) => armPoint(J.wrist[0], J.wrist[1], 'hand', J, o, [0, 0]).slice(), w0 = W(ang), tx = w0[0] + d[0] * am, ty = w0[1] + d[1] * am, s0 = ang.shoulder, e0 = ang.elbow;
          // 腕を深く折った姿(肘 −150 度あたり)では、肩と肘が手首をほぼ同じ向きに動かすので、そのまま解くと角度が大きく跳ぶ(目をこする手が口へ行った)。
          // 小さな動きを選ぶ解き方(減衰つき最小二乗: (JᵀJ + λ) Δ = Jᵀ r)で、4 回くり返す。1 回に動かすのは 12 度まで
          for (let it = 0; it < 4; it++) {
            const w = W(ang), ws = W({ ...ang, shoulder: ang.shoulder + 1 }), we = W({ ...ang, elbow: ang.elbow + 1 });
            const a = ws[0] - w[0], b2 = we[0] - w[0], c2 = ws[1] - w[1], d2 = we[1] - w[1], rx = tx - w[0], ry = ty - w[1];
            if (rx * rx + ry * ry < 0.25) break;
            const L2 = 6, m00 = a * a + c2 * c2 + L2, m01 = a * b2 + c2 * d2, m11 = b2 * b2 + d2 * d2 + L2, g0 = a * rx + c2 * ry, g1 = b2 * rx + d2 * ry, det = m00 * m11 - m01 * m01;
            let ds = clamp((g0 * m11 - m01 * g1) / det, -12, 12), de = clamp((m00 * g1 - m01 * g0) / det, -12, 12);
            // 肘が動かせる幅の端(PARAMS の min / max)に当たっていて、さらに外へ出ようとする時は、肩だけで合わせる(端で切られると、肩の分だけが効いて手がずれる)
            const EP = PARAMS[P + 'elbow'], SP = PARAMS[P + 'shoulder'];
            if ((ang.elbow + de < EP.min + 1 && de < 0) || (ang.elbow + de > EP.max - 1 && de > 0)) { de = clamp(de < 0 ? EP.min + 1 - ang.elbow : EP.max - 1 - ang.elbow, -12, 12); ds = clamp((a * (rx - b2 * de) + c2 * (ry - d2 * de)) / (a * a + c2 * c2 + L2), -12, 12); }
            ang.shoulder = clamp(ang.shoulder + ds, Math.max(s0 - 40, SP.min), Math.min(s0 + 40, SP.max)); ang.elbow = clamp(ang.elbow + de, Math.max(e0 - 40, EP.min + 1), Math.min(e0 + 40, EP.max - 1));
          }
          out[P + 'shoulder'] = ang.shoulder; out[P + 'elbow'] = ang.elbow;
        }
      }
      // 描く場所は 0.1 秒かけて切り替える(値が整数でない間は、render が両方の場所に描く)。上げる時は動き出してすぐ(hand 0.03)、下ろす時は腕がまだ動いている間(hand 0.12)に替える。
      // hand の値に比例させると、下ろし終わりのゆっくりした所で、半透明の袖が髪の上に何コマも残る
      const FS = (this._frontSt || (this._frontSt = {}))[sd] || (this._frontSt[sd] = { f: 0, u: 0 });
      FS.f = clamp(FS.f + (u > (u >= FS.u ? 0.03 : 0.12) ? 1 : -1) * dt / 0.1, 0, 1); FS.u = u;
      out[P + 'front'] = FS.f > 0 ? (YC.front || 1) - 1 + FS.f : 0; out[P + 'hand'] = 0;
      const HN = FX.hands || ['cover'], tr = YC.transit ?? FX.transit, T0 = FX.transitAt || [0.3, 0.3];
      out[P + 'cover'] = u > T0[1] ? 1 + Math.max(0, HN.indexOf(YC.hand || 'cover')) : tr && u > T0[0] ? 1 + Math.max(0, HN.indexOf(tr)) : 0;
    }
    // 腕のばね(rig.json の armSpring): 関節の角度を、目標から少し遅れて・少し行き過ぎて追わせる(手首ほどゆるい)。手で入れた値にはかけない
    const AS = this.rig.armSpring;
    if (AS) {
      const st = this._armSpr || (this._armSpr = {});
      for (const k in out) {
        const j = k.startsWith('arm') ? k.slice(5) : null, c = j && AS[j];
        if (!c) continue;
        const s = st[k] || (st[k] = { x: out[k], v: 0 });
        if (k in this.manual) { s.x = this.manual[k]; s.v = 0; continue; }
        out[k] = follow(s, out[k], c.hz, c.zeta, dt);
      }
    }
    for (const k in PARAMS) {
      const p = PARAMS[k];
      this.values[k] = k in this.manual ? this.manual[k] : clamp(out[k], p.min, p.max);
    }
    // 体の向き(bodyWarp.lag): 体はパラメータ bodyX の値へ、ばねで少し遅れて動く(スライダーや合図で値が跳んでも、体は跳ばない)
    const BL = this.bodyW && this.bodyW.lag;
    if (BL) {
      const st = this._bodyS || (this._bodyS = { x: { x: this.values.bodyX, v: 0 }, y: { x: this.values.bodyY, v: 0 } });
      follow(st.x, this.values.bodyX, BL.hz, BL.zeta, dt);
      follow(st.y, this.values.bodyY, BL.hz, BL.zeta, dt);
    }
    // 呼吸での頭の上下(breath.head.lag 秒): 頭は、胸と肩に少し遅れて動く
    const BH = this.rig.breath && this.rig.breath.head;
    if (BH) {
      if (this._breathS == null) this._breathS = this.values.breath;
      this._breathS += (this.values.breath - this._breathS) * (BH.lag > 0 ? 1 - Math.exp(-dt / BH.lag) : 1);
    }
    // カメラ目線: 首がどこを向いても、目は見ている人(画面の正面)を見続ける。首の向きの分だけ、目線を逆へ打ち消す。
    // rig.json の auto.cameraGaze.px = 首 ±1 で打ち消すのに要る黒目の動き [横, 縦] px。目線の範囲(±1 = eyes.iris.px)で頭打ち。手で入れた目線(set)はそのまま
    const CG = this.cameraGaze && A.cameraGaze;
    if (CG) {
      const ip = this.rig.eyes.iris.px;
      if (!('eyeX' in this.manual)) this.values.eyeX = clamp(-this.values.angleX * CG.px[0] / ip[0], -1, 1);
      if (!('eyeY' in this.manual)) this.values.eyeY = clamp(-this.values.angleY * CG.px[1] / ip[1], -1, 1);
    }
  }

  // 1 フレームで共通の値
  _frameState(values = this.values) {
    const r = this.rig, v = values, E = r.eyes, M = r.mouth;
    const ang = (r.head.angleZ.deg * v.angleZ) * Math.PI / 180;
    const eyeScale = (o) => lerp(E.minScale, 1, o);
    const S = {
      v,
      cx: r.head.center[0], cy: r.head.center[1], hw: r.head.halfSize[0], hh: r.head.halfSize[1],
      ax: v.angleX, ay: v.angleY,
      // 体の傾き(body.sway): 頭の高さでの横の動き px
      swayPx: r.body?.sway ? (v.bodyZ || 0) * r.body.sway.px : 0,
      // 体の向き(bodyWarp): パラメータ bodyX。動いている間は、その値を少し遅れて追う(_bodyS)。止めた姿(値を直接入れて描く時)は値そのまま
      bx: values === this.values && this._bodyS ? this._bodyS.x.x : (v.bodyX || 0), by: values === this.values && this._bodyS ? this._bodyS.y.x : (v.bodyY || 0),
      cos: Math.cos(ang), sin: Math.sin(ang), ang,
      pivot: r.head.pivot,
      breathPx: r.breath.px * v.breath,
      // 呼吸での頭の上下(breath.head): 動いている間は、呼吸の値を少し遅れて追う(_breathS)。止めた姿は値そのまま
      bh: values === this.values && this._breathS != null ? this._breathS : v.breath,
      eyeScaleL: eyeScale(v.eyeOpenL), eyeScaleR: eyeScale(v.eyeOpenR),
      irisX: v.eyeX * E.iris.px[0], irisY: -v.eyeY * E.iris.px[1],
      mouthScale: lerp(M.minScale, 1, v.mouthOpen),
    };
    // 口パク: 今の母音と開き具合で出す絵を 1 枚決める(閉じている時は null)
    const V = r.visemes;
    S.vis = null;
    const MS = this.mouthS;
    if (V && MS && MS.rawOpen === v.mouthOpen && MS.rawVowel === this.vowel) {
      // なめらかな切り替え(動いている間)。止まった姿(値を直接入れて描く時)は下の今までの式
      if (MS.o2 >= V.minOpen) {
        const a = this._visGeom(MS.from, MS.o2), b = this._visGeom(MS.to, MS.o2), t = MS.b2;
        const W = lerp(a[0], b[0], t), H = lerp(a[1], b[1], t);
        const key = t >= (V.smooth.swap ?? 0.5) ? MS.to : MS.from, n = this.visNat[V.shapes[key].layer];
        S.vis = { layer: V.shapes[key].layer, squash: H / n[1], width: W / n[0] };
      }
    } else if (V && v.mouthOpen >= V.minOpen) {
      const key = this.vowel === 'a' && v.mouthOpen < V.fullAt ? 'aHalf' : this.vowel;
      const sh = V.shapes[key];
      S.vis = { layer: sh.layer, squash: clamp(v.mouthOpen / sh.ref, V.squash[0], V.squash[1]), width: sh.width };
    }
    // 口の部品(mouthParts): 今の母音と開きから、口の穴の 半分の幅・上へ・下へ(母音が変わる間は、前の形と次の形の間)
    S.mp = null;
    if (this.mp) {
      const P = this.mp, I = P.inner, base = P.line.curve;
      // 表情の口(forms): 閉じた口の線の形・幅・真ん中を、表情の重みで混ぜる。穴の口(丸い口)は後で開きに混ぜる
      let curve = base, hw0 = P.line.hw, cx = P.cx, holes = null;
      const FM = this.mpForms;
      if (FM && this.exprW) for (const n in FM) {
        const F = FM[n], w = this._ew(n, 'mouth') * (F.hole ? 1 - this.talkW : 1);      // 穴の口(丸い口)の表情は、しゃべっている間は口パクに譲る(穴の形が固定で口が動かなくなる)。線の口(への字など)はそのまま喋れる
        if (w < 1e-4) continue;
        if (curve === base) curve = base.slice();
        for (let i = 0; i < curve.length; i++) curve[i] += w * (F.curve[i] - base[i]);
        hw0 += w * (F.hw - P.line.hw); cx += w * (F.cx - P.cx);
        if (F.hole) (holes || (holes = [])).push([w, F.hole]);
      }
      let g;
      if (MS && MS.rawOpen === v.mouthOpen && MS.rawVowel === this.vowel) {
        const a = this._mpGeom(MS.from, MS.o2, hw0), b = this._mpGeom(MS.to, MS.o2, hw0), t = MS.b2;
        g = a.map((x, i) => lerp(x, b[i], t));
      } else g = this._mpGeom(this.vowel, v.mouthOpen, hw0);
      if (holes) for (const [w, h] of holes) g = [lerp(g[0], h[0], w), lerp(g[1], h[1], w), lerp(g[2], h[2], w), g[3] * (1 - w)];
      const op = clamp((g[1] + g[2]) / (I.up + I.down), 0, 1);      // 縦の開き(開いた口「あ」を 1 として)
      S.mp = { hw: g[0], uf: g[1] / I.up, df: g[2] / I.down, teeth: g[3], kb: lerp(1, P.bendOpen ?? 0.3, op) * (P.flat?.[this.vowel] != null ? 1 - smooth(0, P.flat[this.vowel], op) : 1), kt: op * clamp(1.5 * g[0] / I.hw, 0.5, 1), curve, cx, hy: curve[(curve.length - 1) >> 1] };      // kt = 舌の縦の縮み(細い口では、舌をさらに低く: 丸い口・う・お の絵は舌が小さい)
    }
    // モーフ: 表情ごとの「目」の重み
    S.morphW = null;
    if (this.morph && this.exprW) { S.morphW = {}; for (const n in this.morph.ex) { const w = this._ew(n, 'eye'); if (w > 1e-4) S.morphW[n] = w; } }
    // 表情の目でも、ふつうの顔の黒目 3 層を使う(rig.json の exprEyes。tools/kf_exprparts.py が書く): その表情の目の絵が出ている間、
    // 黒目を絵の中の位置・大きさ(iris = [dx, dy, sx, sy])に置き、絵の白目(white)で切り抜く。目線・瞳孔・ハイライト・奥行き・ゆれは irisFx のまま効く
    S.xe = null;
    const XE = r.exprEyes;
    if (XE && this.morph && this.exprW) for (const n in XE) if (this._morphShown(n)) { S.xe = { n, c: XE[n], w: S.morphW[n] || 0, sq: !!this.byName[XE[n].white]?.cfg.eye }; break; }      // sq = その表情の白目がまばたきで縮む層(eye: true)か
    if (S.xe && S.xe.c.gaze) {
      // 目線の幅(gaze = [左, 右, 上, 下] px): まつ毛・まぶたの線が無い側は、黒目が目の縁からはみ出さない幅に縮める
      const g = S.xe.c.gaze, px = E.iris.px;
      S.irisX *= (S.irisX < 0 ? g[0] : g[1]) / px[0]; S.irisY *= (S.irisY < 0 ? g[2] : g[3]) / px[1];
    }
    // 表情のパラメータ(変形): 部品ごとの重みで混ぜる。量は exprParams(±1 の px・度)
    const XP = r.exprParams, X = S.ex = { browY: 0, browTilt: 0, browArch: 0, eyeTilt: 0, eyeSmile: 0, mouthForm: 0, eyeOpen: 1 };
    if (XP) for (const [n, e] of Object.entries(r.expressions || {})) {
      if (!this._exDeform(e)) continue;
      const P = e.params, wb = this._ew(n, 'brow'), we = this._ew(n, 'eye'), wm = this._ew(n, 'mouth');
      X.browY += (P.browY || 0) * XP.browY * wb; X.browTilt += (P.browTilt || 0) * XP.browTilt * wb; X.browArch += (P.browArch || 0) * XP.browArch * wb;
      X.eyeTilt += (P.eyeTilt || 0) * XP.eyeTilt * we; X.eyeSmile += (P.eyeSmile || 0) * XP.eyeSmile * we; X.eyeOpen *= lerp(1, P.eyeOpen ?? 1, we);
      X.mouthForm += (P.mouthForm || 0) * XP.mouthForm * wm;
    }
    if (X.eyeOpen !== 1) {
      S.eyeScaleL = eyeScale(v.eyeOpenL * X.eyeOpen); S.eyeScaleR = eyeScale(v.eyeOpenR * X.eyeOpen);
    }
    // 眉: 表情の重みで混ぜる
    S.browY = X.browY; S.browTilt = X.browTilt;
    for (const [n, e] of Object.entries(r.expressions || {})) {
      const w = this.exprW ? this._ew(n, 'brow') : 0;
      if (e.brow && w && !this._exDeform(e)) { S.browY += (e.brow.y || 0) * w; S.browTilt += (e.brow.tilt || 0) * w; }
    }
    // ほっぺの膨らみ(expressions.<名前>.puff): 表情の重みで混ぜる
    S.puff = 0;
    for (const [n, e] of Object.entries(r.expressions || {})) {
      const w = this.exprW?.[n] || 0;
      if (e.puff && w) { S.puff += w; S.puffCfg = e.puff; }
    }
    // 黒目の変形: スライダーの値に、表情の iris(size / pupil は倍率、wobble / swirl は足す)を重みで混ぜる
    const I = { size: v.irisSize, pupil: v.pupilSize, wobble: v.irisWobble, swirl: v.irisSwirl, t: this.time };
    let pulse = v.irisPulse;
    for (const [n, e] of Object.entries(r.expressions || {})) {
      const w = this.exprW ? this._ew(n, 'eye') : 0, ei = e.iris;
      if (this._exDeform(e) && e.params.irisSize && w) I.size *= lerp(1, e.params.irisSize, w);
      if (!ei || !w) continue;
      I.size *= lerp(1, ei.size ?? 1, w); I.pupil *= lerp(1, ei.pupil ?? 1, w);
      I.wobble += (ei.wobble || 0) * w; I.swirl += (ei.swirl || 0) * w; pulse += (ei.pulse || 0) * w;
    }
    // ドキドキ: 心臓の「ドクン・ドクン」(2 つ打ち)に合わせて瞳孔(と黒目を少し)が開く
    const PU = r.irisFx?.pulse;
    if (PU && pulse > 0) {
      const ph = (this.time * PU.bpm / 60) % 1, g = (c, s) => Math.exp(-(((ph - c) / s) ** 2));
      const beat = g(0.05, 0.06) + 0.6 * g(0.3, 0.06);
      I.pupil *= 1 + Math.min(pulse, 1) * PU.amp * beat; I.size *= 1 + Math.min(pulse, 1) * PU.size * beat;
    }
    S.iris = I;
    S.sw = this._sway;
    // 瞳孔・ハイライトのずれ = その首の向きでのずれ + ばねの差
    const PT = this._pupilTarget(v), PL = this.pupilLag || ZERO2;
    S.lagX = PT[0] + (PL.x || 0); S.lagY = PT[1] + (PL.y || 0);
    S.lagTX = PT[0]; S.lagTY = PT[1];
    // ハイライトの層のずれ(irisFx.hl が無い・切ってある時は瞳孔と同じ)
    const HC = this._hlCfg(), HL = this.hlLag || ZERO2, hf = HC ? HC.follow ?? 1 : 1;
    S.hlTX = PT[0] * (hf[0] ?? hf); S.hlTY = PT[1] * (hf[1] ?? hf);
    S.hlX = HC ? S.hlTX + (HL.x || 0) : S.lagX; S.hlY = HC ? S.hlTY + (HL.y || 0) : S.lagY;
    // 奥行き(irisFx.depth。F46。無ければ今までどおり 3 層とも同じ量): 目の中の層は、手前の物ほど大きく動く(遅れは付けない。見本 2 本とも、層は元の動きと同時に動いていた)
    //   gaze.hl / gaze.pupil [横, 縦] = 目線で黒目が動いた量に対して、その層が余分に動く割合(+ = 手前 = 目線の向きへ余分に / − = 奥 = 少し残る)
    //   lid = まぶたの開き(ふだん 1)に対する、ハイライトの縦の動き(黒目の幅の比)。開く時の跳ねで上へ行き過ぎて戻る・閉じる時は下がる。lidMax = 下がる量の上限(黒目の幅の比)
    const DP = r.irisFx?.depth;
    S.hlLid = null;
    if (DP) {
      const g = DP.gaze, W = r.irisFx.r[0] * 2;
      if (g?.pupil) { S.lagX += S.irisX * g.pupil[0]; S.lagY += S.irisY * g.pupil[1]; }
      if (g?.hl) { S.hlX += S.irisX * g.hl[0]; S.hlY += S.irisY * g.hl[1]; }
      if (DP.lid) {
        const f = (o) => Math.min(-DP.lid * W * (o - 1), (DP.lidMax ?? 0.2) * W);
        S.hlLid = [f(v.eyeOpenR), f(v.eyeOpenL)];      // side 0 = 画面の左の目(eyeOpenR)・1 = 右の目(eyeOpenL)
      }
    }
    return S;
  }

  // (前からの形の呼吸。胸がふくらむ呼吸 breath.chest のモデルでは、木のワープ breath / breathHead が動かす)
  _breathDy(y, S) {
    const b = this.rig.breath;
    return -S.breathPx * clamp((b.bottomY - y) / (b.bottomY - b.topY), 0, 1);
  }

  _headWeight(c, y) {
    const h = c.head;
    if (typeof h === 'number') return h;
    const [[y0, w0], [y1, w1]] = h;
    // headEase(役ごと): 坂の両端をなめらかに(まっすぐな坂だと、坂の始まりで縁が折れる。首。F64)
    return c.headEase ? lerp(w0, w1, smooth(y0, y1, y)) : lerp(w0, w1, clamp((y - y0) / (y1 - y0), 0, 1));
  }

  // 黒目の中だけの動き(瞳孔の拡大 → ぐるぐる → 黒目ごとの大きさ → うるうる → 目線)。out に [x, y]
  // 結果は白目で切り抜く時の座標にも使う(白目と同じ「目を閉じる前」の座標)
  // 黒目が 3 層(虹彩・瞳孔・ハイライト)に分かれているモデル(layers の irisPart: "pupil" / "hl")は、c = その層の設定:
  //   瞳孔の層 = 瞳孔の真ん中から丸ごと拡大(pupilSize)→ 遅れ(lag)で丸ごとずらす / ハイライトの層 = 自分の遅れ(hl)でずらす / 虹彩の層 = どちらも無し
  //   その後に、3 層とも同じ 黒目ごとの動き(ぐるぐる・大きさ・横向き・うるうる・目線)。out[2], out[3] = 黒目ごとの動きの前の座標(黒目の楕円で切る時に使う)
  _irisLocal(x, y, S, out, c) {
    const F = this.rig.irisFx, I = S.iris, part = c && c.irisPart, split = this.irisSplit, side0 = x >= this.rig.eyes.sideSplitX ? 1 : 0;
    if (F) {
      const side = x >= this.rig.eyes.sideSplitX ? 1 : 0;
      const [cx, cy] = F.centers[side], [rx, ry] = F.r;
      if (part === 'pupil') {
        const [px, py] = F.pupil.centers[side];
        const jp = S.sw?.pupil?.[side], pkx = I.pupil * (jp?.kx ?? 1), pky = I.pupil * (jp?.ky ?? 1);
        if (pkx !== 1 || pky !== 1) { x = px + (x - px) * pkx; y = py + (y - py) * pky; }
        if (F.lag && (S.lagX || S.lagY)) { const o = this._lagOff(side, S, S.lagX, S.lagY, S.lagTX, S.lagTY); x += o[0]; y += o[1]; }
      } else if (part === 'hl') {
        const jh = S.sw?.hl?.[side];
        if (F.lag && (S.hlX || S.hlY || S.hlLid || jh)) {
          // 黒目の縁に乗っている小さい点は動かさない(inner より外へ向けて 0)
          const inn = (F.hl && F.hl.inner) || F.lag.inner, k = 1 - smooth(inn[0], inn[1], Math.hypot((x - cx) / rx, (y - cy) / ry));
          // ハイライトのゆれ: 大きい点の真ん中(irisFx.hl.centers)から伸び縮み(まばたきで大きさが「ぷるん」)
          if (jh && F.hl.centers) { const [hx, hy] = F.hl.centers[side]; x = hx + (x - hx) * lerp(1, jh.kx, k); y = hy + (y - hy) * lerp(1, jh.ky, k); }
          if (jh) { const HW = F.sway.hl; x += (HW.px || 0) * jh.d2 * k; y -= (HW.py || 0) * jh.d1 * k; }
          const o = this._lagOff(side, S, S.hlX, S.hlY, S.hlTX, S.hlTY); x += o[0] * k; y += (o[1] + (S.hlLid ? S.hlLid[side] : 0)) * k;
        }
      } else if (!split && I.pupil !== 1) {
        // 瞳孔のまわりを虫眼鏡のように: 瞳孔の楕円の中は pupil 倍、outer(瞳孔の半径の何倍か)で元に戻る
        const P = F.pupil, [px, py] = P.centers[side];
        const d = Math.hypot((x - px) / P.r[0], (y - py) / P.r[1]);
        const k = lerp(I.pupil, 1, smooth(1, P.outer, d));
        x = px + (x - px) * k; y = py + (y - py) * k;
      }
      out[2] = x; out[3] = y;
      if (I.swirl) {
        // 黒目の楕円の中で、真ん中ほど大きく回す(縁は動かない)。swirlSpin(度/秒)で渦ごと回り続ける
        // 回り続ける分は黒目の縁の外(1.15)まで丸ごと回し、ねじれは外の透明な所(〜1.5)に逃がす(縁でねじると破片になる)
        const u = (x - cx) / rx, w = (y - cy) / ry, d = Math.hypot(u, w);
        if (d < 1.5) {
          const spin = I.swirl > 0.01 ? ((F.swirlSpin || 0) * I.t) % 360 * (1 - smooth(1.15, 1.5, d)) : 0;
          const twist = d < 1 ? F.swirlDeg * (1 - d) * (1 - d) : 0;
          const a = (I.swirl * twist + Math.min(I.swirl, 1) * spin) * Math.PI / 180, co = Math.cos(a), si = Math.sin(a);
          x = cx + (u * co - w * si) * rx; y = cy + (u * si + w * co) * ry;
        }
      }
      const ji = part ? null : S.sw?.iris?.[side], skx = I.size * (ji?.kx ?? 1), sky = I.size * (ji?.ky ?? 1);      // 虹彩のゆれは、虹彩の層だけ
      if (skx !== 1 || sky !== 1) { x = cx + (x - cx) * skx; y = cy + (y - cy) * sky; }
      // 横向き: 黒目を横に細く(向いた先の奥の目ほど細い)
      if (F.turn && S.ax) {
        const far = S.ax > 0 ? side === 1 : side === 0;
        x = cx + (x - cx) * (1 - Math.abs(S.ax) * (far ? F.turn.far : F.turn.near));
      }
      if (I.wobble) {
        // 水面のゆらぎ(涙でうるうる)。黒目の縁は動かさず、中だけ揺らす
        const W = F.wobble, t = I.t * W.speed, ox = x;
        const A = I.wobble * W.px * (1 - smooth(W.inner[0], W.inner[1], Math.hypot((x - cx) / rx, (y - cy) / ry)));
        x += A * Math.sin(y * W.freq + t);
        y += A * 0.7 * Math.sin(ox * W.freq * 1.3 + t * 1.27);
      }
    }
    if (F && F.lag && !split && (S.lagX || S.lagY)) {
      // 黒目の絵が 1 枚のモデル: 黒目の縁は動かさず、中(瞳孔・ハイライト)だけ変形でずらす
      const side = x >= this.rig.eyes.sideSplitX ? 1 : 0, [cx, cy] = F.centers[side], [rx, ry] = F.r;
      const k = 1 - smooth(F.lag.inner[0], F.lag.inner[1], Math.hypot((x - cx) / rx, (y - cy) / ry));
      const o = this._lagOff(side, S, S.lagX, S.lagY, S.lagTX, S.lagTY);
      x += o[0] * k; y += o[1] * k;
    }
    if (S.xe && F) {
      // 表情の目の中へ置く(ふつうの黒目の真ん中のまわりに sx・sy 倍して、dx・dy ずらす)。この後の座標 = 表情の絵の中の位置(絵の白目で切り抜く)
      const t = S.xe.c.iris[side0], cx = F.centers[side0][0], cy = F.centers[side0][1];
      x = cx + t[0] + (x - cx) * t[2]; y = cy + t[1] + (y - cy) * t[3];
    }
    out[0] = x + S.irisX; out[1] = y + S.irisY;
  }

  // 遅れのずれ [x, y]。(X, Y) = 今のずれ、(TX, TY) = そのうち止まった時の分
  _lagOff(side, S, X, Y, TX, TY) {
    const G = this.rig.irisFx.lag;
    // lag.away: 向いている方向と反対側の目(大きく見える方)だけ、止まった時の横のずれ(首と逆向き)に掛ける倍率。揺れる分はそのまま。無ければ 1
    const away = G.away != null && S.ax && (S.ax > 0 ? side === 0 : side === 1) ? G.away : 1;
    // lag.down: 下を向いた時(angleY < 0)の、止まった時の縦のずれ(首と逆 = 上へ)に掛ける倍率。両目とも。揺れる分はそのまま。無ければ 1
    const down = G.down != null && S.ay < 0 ? G.down : 1;
    const o = this._lagO || (this._lagO = [0, 0]);
    o[0] = X - TX * (1 - away); o[1] = Y - TY * (1 - down);
    return o;
  }

  // 1 点を動かす。out に [x, y]
  // 1 点の行き先。最後に、体の傾き(body.sway)を全部の層にかける: 絵の下の端(bottomY)を止めたまま、上へ行くほど横へずらす(headY で px)。
  // 下の端は動かさない(回すと下の角が持ち上がって、絵の無い所が見える)。揺れもの(髪・紐)を振る元の動きにも入る
  _deformPoint(x, y, c, S, out) {
    // turnSquash(層ごと。F65。じゅん「リボンの右側が右向いても奥に行く感じがしない もっと細くなるはず」):
    //   頭の横に付いた飾りは、その側へ首を振ると奥へ回るので、横に細くなる(反対へ振ると手前へ来て、少し広くなる)。
    //   { x = 付け根の x(ここは動かさない), base = 正面での面の傾き(度), turn = 首を振り切った時に回る角度(度), side = 1 画面の右側に付いている / −1 左側 }
    const TQ = c.turnSquash;
    // 幅 = cos(base + turn × 首の向き) ÷ cos(base): 飾りの面が、正面で base 度だけ奥へ傾いていて、首を振り切ると turn 度回る、という見え方。
    // 左右で式を分けない(分けると、正面を通る所で細くなる速さが急に変わる。じゅん「途中から一気に角度が変わる」)
    if (TQ) { const R = Math.PI / 180, b = (TQ.base ?? 25) * R, f = Math.cos(b + (TQ.turn ?? 30) * R * S.v.angleX * (TQ.side ?? 1)) / Math.cos(b); x = TQ.x + (x - TQ.x) * f; }
    this._deformPointBase(x, y, c, S, out);
    // 木だけで動くアートメッシュ(体の側の服・紐、頭の側)は、木の根の「体の傾き」で動いているので、ここでは足さない(腕と、木の無いモデルだけ)
    if (S.swayPx && !(c._tree && !c.arm) && !(c._kf && this.kf.full && !S.legacy)) { const B = this.rig.body.sway; out[0] += S.swayPx * Math.max(0, (B.bottomY - out[1]) / (B.bottomY - B.headY)); }
    return out;
  }
  // まぶたの線(eyes.lid): その列 x・開き s(0〜1)での、開いた上の線 T・下の線 B・今の上まぶた U・今の下まぶた L
  _lid(x, s) {
    const D = this.rig.eyes.lid, g = this._lidG || (this._lidG = { T: 0, B: 0, U: 0, L: 0, W: 1 });
    const f = clamp((x - D.x0) / D.dx, 0, D.T.length - 1), i = Math.min(D.T.length - 2, Math.floor(f)), t = f - i;
    const T = D.T[i] + (D.T[i + 1] - D.T[i]) * t, B = D.B[i] + (D.B[i + 1] - D.B[i]) * t, C = D.C[i] + (D.C[i + 1] - D.C[i]) * t;
    const su = D.upper ? Math.pow(s, D.upper) : s, sl = smooth(0, D.lower ?? 0.5, s);      // 上まぶたの下り方・下まぶたが動き出す開き
    g.T = T; g.B = B; g.U = C + (T - C) * su; g.L = C + (B - C) * sl; g.W = D.W ? D.W[i] + (D.W[i + 1] - D.W[i]) * t : 1;      // W = その列に白目があるか(0〜1)
    return g;
  }
  // 黒目を白目で切り抜く時の、白目の元の絵での高さ(白目の動かし方の逆。まぶたの外なら白目の絵の外 = 消える)
  _lidMaskY(x, y, s) {
    const g = this._lid(x, s);
    return g.L > g.U + 0.05 ? g.T + (y - g.U) / (g.L - g.U) * (g.B - g.T) : g.T - 99;
  }
  _deformPointBase(x, y, c, S, out) {
    const r = this.rig, mx0 = x, my0 = y;
    // 部品ごとの動き(元の位置の座標で)
    if (c.eye) {
      const E = r.eyes;
      const s = x >= E.sideSplitX ? S.eyeScaleL : S.eyeScaleR;
      if (c.iris) { this._irisLocal(x, y, S, out, c); x = out[0]; y = out[1]; }
      // 表情の目の中の黒目(exprEyes)は、その表情の白目と同じに: 白目が縮む層(eye: true)なら一緒に縮み、縮まない絵なら縮めない
      if (c.lid === 'upper' && this._lash && !S.xe) { this._lashHair(x, y, x >= E.sideSplitX ? 1 : 0, out); x = out[0]; y = out[1]; }
      if (c.lid && !S.xe) {
        // まぶたのデフォーマ(eyes.lid。F61): 縦に潰さない。上まぶたの線は 開いた線 T → 閉じ目の線 C へ列ごとに下り、上まつげはその分だけ下がる(太さはそのまま)。
        // 白目は上下のまぶたの間に収まり、黒目は動かさずに白目で隠れる(切り抜きの座標は _lidMaskY)。下まぶたは終わりの方で少し上がる
        const g = this._lid(x, s);
        if (c.lid === 'upper') {
          // 上の線から band px 下までは、絵の形のまま線と一緒に下がる(まつげの帯。絵が崩れない)。それより下(目じりの縦の所)は、下まぶたとの間に収める(下へ飛び出さない)
          const yr = g.T + (E.lid.band ?? 8), top = yr + g.U - g.T;
          y = y <= yr ? y + g.U - g.T : g.B > yr + 1 ? top + (y - yr) / (g.B - yr) * Math.max(0, g.L - top) : top;
        }
        else if (c.lid === 'lower') y += g.L - g.B;
        else if (c.lid === 'white') y = g.B > g.T + 0.01 ? g.U + (y - g.T) / (g.B - g.T) * (g.L - g.U) : g.U;
      } else if (!(c.iris && S.xe && !S.xe.sq)) y = E.lineY + (y - E.lineY) * s;
      // まつげのゆれ(irisFx.sway.lash): 黒目の層より外(まつげ・白目)の、目の線より上を、真ん中 / 両端でずらす。目じりを大きく
      const LW = S.sw?.lash;
      if (LW && !c.iris) {
        const side = mx0 >= E.sideSplitX ? 1 : 0, st = LW[side], cfg = r.irisFx.sway.lash, ctr = r.irisFx.centers[side];
        const u = clamp((mx0 - ctr[0]) / (cfg.halfW || r.irisFx.r[0] * 2.2), -1.3, 1.3), outer = side ? u > 0 : u < 0;
        const wy = clamp((E.lineY - my0) / (E.lineY - (ctr[1] - r.irisFx.r[1])), 0, 1.2);
        y -= wy * ((cfg.mid || 0) * st.d1 * Math.max(0, 1 - u * u) + (cfg.ends || 0) * st.d2 * u * u * (outer ? 1 : (cfg.inner ?? 0.35)));
      }
      const X = S.ex;
      if (X && (X.eyeTilt || X.eyeSmile) && r.irisFx) {
        const R = x >= E.sideSplitX, ctr = r.irisFx.centers[R ? 1 : 0];
        // 目尻の傾き(+ = つり目): 目の真ん中からの横の離れで縦にずらす
        // 黒目は傾けない(丸いまま。白目の切り抜きで形が決まる)
        if (X.eyeTilt && !c.iris) y -= (x - ctr[0]) * (R ? 1 : -1) * Math.tan(X.eyeTilt * Math.PI / 180);
        // 下まぶたを上げる: 目の真ん中より下を、下の端ほど大きく上へ
        if (X.eyeSmile) y -= X.eyeSmile * clamp((y - ctr[1]) / ((r.exprParams.eyeBottom || E.lineY) - ctr[1]), 0, 1.2);
      }
    }
    if (c.mouthPart && S.mp) { this._mpPoint(x, y, c.mouthPart, S.mp, out); x = out[0]; y = out[1]; }      // 口の部品
    if (c.drop && r.drops?.[c.drop]) { this._dropPoint(x, y, c.drop, out); x = out[0]; y = out[1]; }      // しずく(涙の粒)のプルプル
    // モーフ: 素の目・眉は 行きの場 × 重み、表情の絵は 帰りの場 × (1 − 重み)。場は元の位置で読む
    if (S.morphW && (c.morphBase || c.morphArt)) {
      const t2 = this._mo || (this._mo = [0, 0]);
      // 表情の目の中の黒目(exprEyes)は、その表情の絵の仲間として動く(場は、絵の中に置いた後の位置で読む)
      const xi = c.iris && S.xe, art = xi ? S.xe.n : c.morphArt;
      if (art) {
        const w = S.morphW[art] || 0, fx = xi ? x : mx0, fy = xi ? y : my0;
        if (w < 1) {
          this._morphAt(this.morph.ex[art].inv, fx, fy, t2);
          const ix = t2[0], iy = t2[1];
          x += ix * (1 - w); y += iy * (1 - w);
          // ほかの表情へ向かう途中: 素の形の位置(元の位置 + 帰りの場)で、相手の行きの場を重みの分だけ足す(相手の絵の形へ寄る)
          for (const n in S.morphW) if (n !== art) { this._morphAt(this.morph.ex[n].fwd, fx + ix, fy + iy, t2); x += t2[0] * S.morphW[n]; y += t2[1] * S.morphW[n]; }
        }
      } else for (const n in S.morphW) { this._morphAt(this.morph.ex[n].fwd, mx0, my0, t2); x += t2[0] * S.morphW[n]; y += t2[1] * S.morphW[n]; }
    }
    // 口の線: 両端を上下(+ = 笑い、− = への字)
    if (c.patch === 'mouth' && S.ex && S.ex.mouthForm) {
      const hw = r.exprParams.mouthHalfW || 20, u = (x - S.cx) / hw;
      y -= S.ex.mouthForm * (u * u - 1 / 3);
    }
    if (c.mouth) y = r.mouth.anchorY + (y - r.mouth.anchorY) * S.mouthScale;
    // 口パクの絵: 口の中(area の楕円)だけ縦に伸び縮み・横に幅を変える。縁の肌は動かさない
    if (c.viseme && S.vis) {
      const V = r.visemes, [acx, acy, arx, ary] = V.area;
      const inner = 1 - smooth(0.55, 0.95, Math.hypot((x - acx) / arx, (y - acy) / ary));
      if (inner > 0) {
        y = V.lineY + (y - V.lineY) * (1 + (S.vis.squash - 1) * inner);
        x = acx + (x - acx) * (1 + (S.vis.width - 1) * inner);
      }
    }
    // 眉: 上下(y)と、左右それぞれの中心まわりの傾き(+ で眉頭が下がる)
    if (c === this._browCfg && (S.browY || S.browTilt || (S.ex && S.ex.browArch))) {
      const B = r.brows, R = x >= B.splitX, ctr = B.centers[R ? 1 : 0];
      const inward = (x - ctr[0]) * (R ? -1 : 1);
      y += inward * Math.tan(S.browTilt * Math.PI / 180) - S.browY;
      // 眉の山(+ = 山が高い): 真ん中を上げ、両端を下げる
      if (S.ex && S.ex.browArch) { const u = (x - ctr[0]) / (r.exprParams.browHalfW || 45); y -= S.ex.browArch * (1 / 3 - u * u); }
    }
    // ほっぺの膨らみ: 行ごとに輪郭の幅を目標の幅へ(顔の中は横に伸ばし、外の耳は同じだけずらす。layers の puff: true の部品だけ)
    if (c.puff && S.puff) {
      const R = S.puffCfg.rows;
      if (y > R[0][0] && y < R[R.length - 1][0]) {
        let i = 1; while (R[i][0] < y) i++;
        const f = (y - R[i - 1][0]) / (R[i][0] - R[i - 1][0]), lerp = (k) => R[i - 1][k] + (R[i][k] - R[i - 1][k]) * f;
        const cx = lerp(1), hw0 = lerp(2), hw1 = lerp(3), dx = x - cx, ad = Math.abs(dx);
        const add = ad < hw0 ? ad * (hw1 / hw0 - 1) : hw1 - hw0;
        x += Math.sign(dx) * add * S.puff;
      }
    }
    // 体(呼吸)と、首振りにつられて体も少しだけ同じ向きへ(body.angleX: 上の端 topY で px、下の端 bottomY で 0)
    const BA = r.body?.angleX;
    // 脇の布(F39): 腕を上げると、胴の横の線が外へ引かれる(rig.json の arms.<側>.web。layers の armWeb: true の層 = 胴)
    if (c.armWeb && r.arms) {
      for (const sd of ['r', 'l']) {
        const J = r.arms[sd];
        if (!J || !J.web) continue;
        if (J.side !== sd) J.side = sd;
        x += webShift(x, y, J, S.v[sd === 'r' ? 'armR_shoulder' : 'armL_shoulder']);
      }
    }
    // 体の側のアートメッシュ(服・紐): 親のデフォーマの木だけで動く(体の左右・前後 → 首振りにつられる分 → 呼吸 → 体の傾き)
    if (c._tree && !c.arm) {
      this._kfSync(S);
      return treePoint(x, y - (r.body?.liftY || 0), c._tree, out);
    }
    // 腕(F39): 肩 → 肘 → 手首を回してから、肩の高さの体の動き(呼吸・angleX)に固いまま乗せる(腕の中で体の動きの量を変えない = 部品がゆがまない)
    if (c.arm && r.arms) {
      const sd = c.arm.side, J = r.arms[sd], V = S.v, P = sd === 'r' ? 'armR_' : 'armL_';
      if (J.side !== sd) J.side = sd;
      armPoint(x, y, c.arm.seg, J, { shoulder: V[P + 'shoulder'], elbow: V[P + 'elbow'], wrist: V[P + 'wrist'], short: V[P + 'short'], lift: V[P + 'lift'], rigid: c.arm.rigid }, out);
      const sy = J.shoulder[1];
      // 腕は肩の点の体の動きに固いまま乗る。ただし下ろしている時(肩と肘が 0 に近い時)は、腕も体の一部として体の格子の形で動く
      // (固いままだと、胴との境目で動く量が違って、すき間が開く)。上げていくと 25 度で固い動きに切り替わる
      const bs = this.bodyW && c._tree ? this._bodyShift(J.shoulder[0], sy, S) : null;
      if (BA) out[0] += S.ax * BA.px * clamp((BA.bottomY - sy) / (BA.bottomY - BA.topY), 0, 1);
      if (bs) {
        const sdx = bs[0], sdy = bs[1];          // 肩の点の動き(_bodyShift は同じ入れ物を使い回すので、先に取っておく)
        let dx = sdx, dy = sdy;
        const rest = clamp(1 - (Math.abs(V[P + 'shoulder']) + Math.abs(V[P + 'elbow'])) / 25, 0, 1);
        if (rest > 0) { const b2 = this._bodyShift(x, y, S); dx += (b2[0] - dx) * rest; dy += (b2[1] - dy) * rest; }
        out[0] += dx; out[1] += dy;
        // 腕の遠近(body.armTurn { near, far }): 体を回して手前に来た腕(near)と、奥へ行った腕(far)の、振り切った時の変化。
        //   scale = 大きさの倍率 − 1(支点 = 肩より体の内へ pivotIn px。腕の胴側の縁の線の上なので、伸び縮みしても胴との間が開かない)、dx = 体の真ん中へ寄せる px、dy = 下げる px
        // 腕は体の横に付いているので、体を回すと前後に大きく動く。大きさも位置も変わらないと、板が横にずれるだけに見える(F40「腕はまだペラペラ」)
        const AT = r.body?.armTurn;
        if (AT && S.bx) {
          const near = (sd === 'r' ? 1 : -1) * S.bx, inward = sd === 'r' ? 1 : -1;          // near + = この腕が手前
          const A = near > 0 ? AT.near : AT.far, k = Math.abs(near), f = 1 + (A.scale || 0) * k;
          const px = J.shoulder[0] + sdx + (BA ? S.ax * BA.px * clamp((BA.bottomY - sy) / (BA.bottomY - BA.topY), 0, 1) : 0) + inward * (AT.pivotIn || 0), py = sy + sdy;
          // 肩の高さから下へ fade[0] px までは変えず、袖の下へ行くほど(fade[1] px で全部)効かせる。肩より上は全く変えない。腕の部品の上の端は、肩でフードや胴と重ねてあるので、
          // そこまで大きくすると、重なりの縁がフードの輪郭の外へはみ出して、影のように見える(F40「腕とフードに影みたいなのできてる」)
          const fd = AT.fade || [0, 1], dd = out[1] - py;          // 肩の点より下へ何 px か
          const u = clamp((dd - fd[0]) / (fd[1] - fd[0]), 0, 1), w = u * u * (3 - 2 * u);
          out[0] += ((out[0] - px) * (f - 1) + inward * (A.dx || 0) * k) * w; out[1] += ((out[1] - py) * (f - 1) + (A.dy || 0) * k) * w;
        }
      }
      // 呼吸: 肩の点の動きに固いまま乗る。胸がふくらむ呼吸(breath.chest)では、下ろしている時は腕も体の一部として点ごとに動く(胸の横の広がりで、胴との境目が開かない)
      if (this._breathW) {
        this._kfSync(S);
        const q = warpAt(this._breathW, J.shoulder[0], sy, this._bq || (this._bq = [0, 0]));
        let qx = q[0], qy = q[1];
        const rest = clamp(1 - (Math.abs(V[P + 'shoulder']) + Math.abs(V[P + 'elbow'])) / 25, 0, 1);
        if (rest > 0) { warpAt(this._breathW, x, y, q); qx += (q[0] - qx) * rest; qy += (q[1] - qy) * rest; }
        out[0] += qx; out[1] += qy - (r.body?.liftY || 0);
      } else out[1] += this._breathDy(sy, S) - (r.body?.liftY || 0);
      return out;
    }
    // 頭の側のアートメッシュ(頭まわりの木が体まわりの木につながっているモデル): 木だけで動く。
    //   頭の側の鎖 = 自分のデフォーマ → 頭 → 頭の回転 → かしげ → 呼吸 → 体の傾き(垂れる所 hangY より下は、かしげで回さない)
    //   頭について行く割合(roles の head)が 1 より小さい所は、体の側の親(roles の glue)からの鎖との間を、その割合でつなぐ(グルー。首・後ろ髪の垂れた所)
    const K = this.kf;
    if (c._kf && K.full && !S.legacy) {
      this._kfSync(S);
      const w = this._headWeight(c, y), hang = c.hangY != null && y > c.hangY ? y - c.hangY : 0;
      if (w > 0) treePoint(x, y, c._kf, out, hang);
      if (w < 1) {
        const b = this._tg || (this._tg = [0, 0]);
        // 体の側の鎖にも、自分のキーを先に入れる: cubism.parts の body: true(垂れた後ろ髪など)は、首振りのキーの動き(頭の回転まで)。
        // ほかは、体の動きについてのキー(plus。首の付け根の配り方)だけ
        if (c._kfBody) treePoint(x, y, c._kf, b, 0, c._kfTop);
        else if (c._kf.plus) { warpAt(c._kf.plus, x, y, b); b[0] += x; b[1] += y; } else { b[0] = x; b[1] = y; }
        treePoint(b[0], b[1] - (r.body?.liftY || 0), c._glue, b);
        if (w > 0) { out[0] = lerp(b[0], out[0], w); out[1] = lerp(b[1], out[1], w); } else { out[0] = b[0]; out[1] = b[1]; }
        // tiltDrop(前に垂れる束。F54): 首をかしげると、頭から垂れた束は根元(hangX, hangY)と同じだけ上下する(かしげた側は下がって長く見え、反対側は上がって短く見える)。
        // 頭について行かない所(1 − w)に、根元がかしげで動く縦の量 × tiltDrop を足す。横は体の側のまま(束は体に乗っている)
        // 根元の横の位置 = hangX(束)。無ければその点の x を、髪が頭を離れる高さでの髪の幅 hangClampX [左, 右] の中に収めた値(後ろ髪。毛先が広がっていても、根元は頭の幅より外に無い)
        if (c.tiltDrop && S.ang) { const hx = c.hangX ?? (c.hangClampX ? clamp(x, c.hangClampX[0], c.hangClampX[1]) : x); out[1] += (1 - w) * c.tiltDrop * (c.tiltDropFade ? 1 - smooth(c.tiltDropFade[0], c.tiltDropFade[1], y) : 1) * ((hx - S.pivot[0]) * S.sin + ((c.hangY ?? y) - S.pivot[1]) * (S.cos - 1)); }      // tiltDropFade [y0, y1] = 絵の下の端の近くでは上下させない(持ち上がると、絵の下のまっすぐな切れ目が画面に入る。見回りが ai5 で見つけた)
      }
      return out;
    }
    // body.liftY: 首より下(頭について行かない所)を丸ごと上へ寄せる px。首の見える長さを詰める(首と髪は、頭について行く割合の坂の間で縮む)
    let bx = BA ? x + S.ax * BA.px * clamp((BA.bottomY - y) / (BA.bottomY - BA.topY), 0, 1) : x, by = y + this._breathDy(y, S) - (r.body?.liftY || 0);
    // cubism.parts の body: true(垂れた後ろ髪など): 頭について行かない所にも、キーフォームの動きをそのまま足す
    if (c._kfBody && !S.legacy) {
      const tb = this._kfPoint(x, y, c._kf, S, this._tb || (this._tb = [0, 0]));
      bx += tb[0] - x; by += tb[1] - y;
    }
    const w = this._headWeight(c, y);
    if (w <= 0) { out[0] = bx; out[1] = by; return; }
    // 頭: 垂れる部分は hangY の点と同じだけ平行移動
    const hy = c.hangY != null && y > c.hangY ? c.hangY : y;
    const H = r.head;
    // 視差の強さ: 頭を楕円の球とみなし、手前に出ている量(z)に比例。輪郭(z=0)では頭と同じだけ動く
    const u = (x - S.cx) / S.hw, vv = (hy - S.cy) / S.hh;
    const f = c.edgeMin + (1 - c.edgeMin) * Math.sqrt(Math.max(0, 1 - u * u - vv * vv));
    const sh = c.shiftPx || ZERO2;
    // headAxis { angleX, angleY, angleZ }: その部品が頭の向きにどれだけついて行くか(省くと 1。首は左右に振っても動かさない等)
    const HA = c.headAxis;
    const ax = HA ? S.ax * (HA.angleX ?? 1) : S.ax, ay = HA ? S.ay * (HA.angleY ?? 1) : S.ay;
    const kz = HA ? HA.angleZ ?? 1 : 1;
    const cos = kz === 1 ? S.cos : Math.cos(S.ang * kz), sin = kz === 1 ? S.sin : Math.sin(S.ang * kz);
    let px, py;
    if (c._kf && !S.legacy) {
      // パーツごとのデフォーマ(rig.json の cubism)。垂れる部分(hangY より下)も自分の形を持つので、元の点をそのまま写し、
      // かしげ(angleZ)だけは前と同じく hangY の点として回す
      const tp = this._kfPoint(x, y, c._kf, S, this._tp || (this._tp = [0, 0]));
      px = tp[0]; py = tp[1] - (y - hy);
    } else if (H.turn) {
      // 擬似 3D の首振り: 肌・髪は網ごと写し、目・眉・鼻・口は形を保ったシールとして置く
      const tp = c._st ? this._stickerPoint(x, hy, c, S) : this._turnPoint(x, hy, c, S);
      px = tp[0] + ax * (H.angleX.headPx + sh[0]);
      py = tp[1] - ay * (H.angleY.headPx + sh[1]);
    } else {
      px = x + ax * (H.angleX.headPx + H.angleX.parallaxPx * c.depth[0] * f + sh[0]);
      py = hy - ay * (H.angleY.headPx + H.angleY.parallaxPx * c.depth[1] * f + sh[1]);
    }
    // かしげ(首の支点まわり)
    const ox = px - S.pivot[0], oy = py - S.pivot[1];
    const rx = S.pivot[0] + ox * cos - oy * sin;
    const ry = S.pivot[1] + ox * sin + oy * cos;
    const headDy = this._breathDy(S.pivot[1], S);
    const hx = rx, hyy = ry + headDy + (y - hy);
    out[0] = lerp(bx, hx, w);
    out[1] = lerp(by, hyy, w);
  }

  // 首振りで 1 点がどこへ行くか(網ごと写す部品: 肌・髪・耳・首)。role の設定:
  //   ell [cx, cy, rx, ry] その部品が乗っている楕円(省くと頭)、keys { x, up, down } 写しの節(省くと頭の物)、
  //   top / chin 左右に振る時の上の端・下の端の動きの割合、side 上下に振る時の左右の端の割合、
  //   soft true で縁の傾きを決めず、縮みを全体にならす(髪)
  _turnPoint(x, y, c, S, out = this._tp || (this._tp = [0, 0])) {
    const T = this.rig.head.turn;
    const e = c.ell || T.ell, K = c.keys || T.keys;
    const u = (x - e[0]) / e[2], v = (y - e[1]) / e[3];
    const uc = clamp(u, -1, 1), vc = clamp(v, -1, 1);
    const es = c.soft ? null : T.edgeSlope;
    out[0] = x; out[1] = y;
    const aX = Math.abs(S.ax), sgX = S.ax < 0 ? -1 : 1;
    if (aX > 1e-5 && K.x) {
      if (!c._tx || c._tx.a !== aX || c._tx.sg !== sgX) c._tx = buildTurn(K.x, aX, sgX, es);
      // 上の端・あごの先ほど動きを小さくする。あごは chinPow で先だけ絞る(口の位置は保ち、あごの先は首の上に残す)
      const ax = vc < 0 ? 1 - (1 - (c.top ?? T.top)) * vc * vc : 1 - (1 - (c.chin ?? T.chin)) * Math.pow(vc, T.chinPow ?? 2);
      out[0] = x + e[2] * ax * (turnMap(c._tx, u) - u);
    }
    const aY = Math.abs(S.ay), ky = S.ay > 0 ? K.up : K.down;
    if (aY > 1e-5 && ky) {
      if (!c._ty || c._ty.a !== aY || c._ty.keys !== ky) { c._ty = buildTurn(ky, aY, 1, es); c._ty.keys = ky; }
      const ay = 1 - (1 - (c.side ?? T.side)) * uc * uc;
      out[1] = y + e[3] * ay * (turnMap(c._ty, v) - v);
      // あご: 上を向くと下半分が少し広がって丸く、うつむくと細くなる(顔の楕円に乗る部品だけ)
      if (T.jaw && !c.ell) out[0] += (out[0] - e[0]) * T.jaw * S.ay * smooth(T.jawV[0], T.jawV[1], v);
    }
    // 首: 左右に向くと、あごの裏に隠れる上の端だけあごの方へ曲げる(bendTop: [曲がり始める y, いちばん曲がる y, px]。あごの横に首の角が出ないように)
    if (c.bendTop) out[0] += c.bendTop[2] * S.ax * smooth(c.bendTop[0], c.bendTop[1], y);
    // 首: 上を向くとあごの下で細く見える(pinchUp: [割合, 細くなり始める y, いちばん細い y])
    if (c.pinchUp && S.ay > 0) out[0] = e[0] + (out[0] - e[0]) * (1 - c.pinchUp[0] * S.ay * smooth(c.pinchUp[1], c.pinchUp[2], y));
    return out;
  }

  // シール(目・眉・鼻・口・頬の赤み): 形を保ったまま、位置だけ頭の写しに沿って動かす。
  // c._st.parts = 絵の不透明な所の箱(左右 2 個か 1 個)。箱ごとに「置き場所・横の倍率・縦の倍率」を 1 フレームに 1 回だけ決める
  // - 手前の目: 箱の中心を写した所に置き、横は nearEye 倍(目標の実測でほぼ 1.0)
  // - 奥の目: 箱の外の端を写した所に合わせ(輪郭からはみ出さない)、横は farEye[0] 倍・縦は farEye[1] 倍
  // - 1 個の部品(鼻・口): 中心を写した所 × more(鼻は多めに回り込む)、横は squash 倍
  _stickerPoint(x, y, c, S) {
    const st = c._st, T = this.rig.head.turn, out = this._tp || (this._tp = [0, 0]);
    if (st.S !== S) {
      st.S = S;
      const a = Math.abs(S.ax), q = [0, 0], cx0 = T.ell[0];
      for (const p of st.parts) {
        const pcx = (p.x0 + p.x1) / 2, pcy = (p.y0 + p.y1) / 2;
        this._turnPoint(pcx, pcy, st.base, S, q);
        const cxT = q[0], cyT = q[1];
        if (st.parts.length === 1) {
          p.sx = lerp(1, c.squash ?? 1, a); p.sy = 1;
          p.ax = pcx; p.tx = pcx + (cxT - pcx) * (c.more ?? 1);
        } else if ((pcx - cx0) * S.ax > 0) {
          const outer = pcx > cx0 ? p.x1 : p.x0;
          this._turnPoint(outer, pcy, st.base, S, q);
          p.sx = lerp(1, T.farEye[0], a); p.sy = lerp(1, T.farEye[1], a);
          p.ax = outer; p.tx = q[0];
        } else {
          p.sx = lerp(1, T.nearEye, a); p.sy = 1;
          p.ax = pcx; p.tx = cxT;
        }
        // うつむくと目は縦に少しつぶれる(pitchEye: [上, 下] の縦の倍率。左右 2 個の部品だけ)
        if (st.parts.length === 2 && T.pitchEye) p.sy *= lerp(1, T.pitchEye[S.ay > 0 ? 0 : 1], Math.abs(S.ay));
        p.ay = pcy; p.ty = cyT;
      }
    }
    const P = st.parts, A = P[0];
    let ox = A.tx + A.sx * (x - A.ax), oy = A.ty + A.sy * (y - A.ay);
    if (P.length === 2) {
      // 2 個の箱の間(目と目の間)はなめらかに混ぜる
      const B = P[1], w = smooth(A.x1, B.x0, x);
      ox = lerp(ox, B.tx + B.sx * (x - B.ax), w);
      oy = lerp(oy, B.ty + B.sy * (y - B.ay), w);
    }
    out[0] = ox; out[1] = oy;
    return out;
  }

  // シールの箱を絵から作る。sticker: { ref: 箱を取るレイヤー名(省くと自分), pair: 左右 2 個か }
  _buildStickers(images) {
    const idx = Object.fromEntries(this.model.layers.map((m, i) => [m.name, i]));
    const cache = {};
    for (const L of this.layers) {
      const sc = L.cfg.sticker;
      if (!sc || !this.rig.head.turn) continue;
      const ref = sc.ref || L.name, key = ref + (sc.pair ? '|2' : '|1');
      if (!cache[key]) {
        const m = this.model.layers[idx[ref]], img = images[idx[ref]];
        if (!m) throw new Error('sticker.ref に無いレイヤー: ' + ref);
        const split = this.rig.eyes.sideSplitX - m.x;
        const boxes = sc.pair ? [alphaBox(img, 0, split), alphaBox(img, split)] : [alphaBox(img)];
        cache[key] = boxes.filter(Boolean).map((b) => ({ x0: m.x + b[0] * m.w / img.width, y0: m.y + b[1] * m.h / img.height, x1: m.x + b[2] * m.w / img.width, y1: m.y + b[3] * m.h / img.height }));
      }
      // 置き場所は顔の肌と同じ写しで決める(base = 顔の役)
      L.cfg._st = { parts: cache[key].map((p) => ({ ...p })), base: this._roleCfg({ role: sc.base || 'face' }), S: null };
    }
  }

  // 髪の根元の横の動き(ばねの入力)。ばねごとに、それを使うレイヤー(spring か springMix)の動き方で根元を動かす
  _rootDisp() {
    const S = this._frameState();
    // ばね(髪・紐)を振る元の動きは、実際に描く動き(キーフォーム)そのもの(2026-11-20 じゅん: 大きく振り向いたら髪もその分揺れる)
    const o = {}, tmp = [0, 0];
    for (const [name, s] of Object.entries(this.rig.springs)) {
      const L = this.layers.find((l) => l.cfg.spring === name || (l.cfg.springMix && (l.cfg.springMix.left === name || l.cfg.springMix.right === name)));
      if (!L) { o[name] = 0; continue; }
      if (s.drive) {
        // drive: 自分は動かない部品(服の紐)を、別の役(頭)の drivePoint の動きで揺らす
        const dc = this._driveCfg[s.drive] || (this._driveCfg[s.drive] = this._roleCfg({ role: s.drive }));
        this._deformPoint(s.drivePoint[0], s.drivePoint[1], dc, S, tmp);
        o[name] = tmp[0] - s.drivePoint[0];
        // bodyDrive: 体の向き(bodyWarp)で根元が動いた分も、揺らす入力に足す(体を動かした時に、紐が遅れて揺れる。値 = 掛ける倍率)。
        // 体が回っている間は、頭の動きの分を弱める(体が回り切ったら 0)。体が首について来る時に、頭の分と体の分が重なって、紐が 3 倍揺れるのを防ぐ
        if (s.bodyDrive && this.bodyW) o[name] = o[name] * (1 - Math.min(1, Math.abs(S.bx))) + s.bodyDrive * this._bodyShift(s.rootX, s.rootY, S)[0];
        continue;
      }
      if (s.chain) {
        // くさり: 節ごとの rigid の横の動き(その節を振る入力)
        const a = o[name] = new Float64Array(s.chain + 1);
        for (let j = 0; j <= s.chain; j++) {
          this._deformPoint(s.rootX, lerp(s.rootY, s.tipY, j / s.chain), L.cfg, S, tmp);
          a[j] = tmp[0] - s.rootX;
        }
        // headDrive: 節を振る入力に、頭(layer の絵の point。目など)の横の動きを mix だけ混ぜる。止まった形は変えず、動いている間だけ、
        // 頭について行かない垂れた髪も頭に振られて、遅れて同じ向きへ振れる(髪の参考動画: 毛先は頭と同じ向きに・遅れて・大きく。F20)
        const hd = s.headDrive;
        if (hd && hd.mix) {
          this._deformPoint(hd.point[0], hd.point[1], this.byName[hd.layer].cfg, S, tmp);
          const h = tmp[0] - hd.point[0];
          for (let j = 1; j <= s.chain; j++) a[j] += hd.mix * (h - a[j]);
        }
        continue;
      }
      this._deformPoint(s.rootX, s.rootY, L.cfg, S, tmp);
      o[name] = tmp[0] - s.rootX;
    }
    // shakeX: 体ごと横に動かした量(画面でキャラをつかんで揺さぶる時。描く位置は外で canvas ごと動かす)
    const sx = this.shakeX || 0;
    if (sx) for (const n in o) { if (typeof o[n] === 'number') o[n] += sx; else for (let j = 0; j < o[n].length; j++) o[n][j] += sx; }
    return o;
  }

  // 揺れもの(ばね s)が、高さ y の点を横へずらす量 px
  _swing(s, y) {
    const g = s.cfg;
    const t = clamp((y - g.rootY) / (g.tipY - g.rootY), 0, 1);
    // pin: [始まり, 終わり, 残す割合] 服に乗る所から下は揺れを止める
    const pin = g.pin ? lerp(1, g.pin[2], smooth(g.pin[0], g.pin[1], y)) : 1;
    if (s.co) {
      // 節の間はなめらかな曲線(Catmull-Rom)でつなぐ。直線だと大きく揺れた時に節の所で髪が折れる
      const N = g.chain, f = t * N, j = Math.min(N - 1, Math.floor(f)), u = f - j, c = s.co;
      const p0 = j > 0 ? c[j - 1] : 2 * c[0] - c[1], p1 = c[j], p2 = c[j + 1], p3 = j + 2 <= N ? c[j + 2] : 2 * c[N] - c[N - 1];
      const u2 = u * u, u3 = u2 * u;
      return 0.5 * (2 * p1 + (p2 - p0) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u2 + (3 * p1 - p0 - 3 * p2 + p3) * u3) * pin;
    }
    return s.out * Math.pow(t, g.exp) * pin;
  }

  _deformLayer(L, S) {
    const c = L.cfg, rest = L.rest, pos = L.pos, tmp = [0, 0];
    const sp = c.spring ? this.springs[c.spring] : null;
    // springMix: 左右のばねを x で混ぜる(後ろ髪の上と左右の房の継ぎ目を一緒に動かす)
    const mx = c.springMix ? [this.springs[c.springMix.left], this.springs[c.springMix.right]] : null;
    const fl = this.rig.fluff && this.rig.fluff[L.name] && this._fluff;
    // ひもの物理(rope): 当たり相手に押されてずれている間だけ、揺れの横ずれに、ひものずれ [dx, dy] を足す。ずれていなければ今までと同じ計算
    const rp = sp && sp.rope && sp.rope.R.live && !this._ropeStale(sp) ? sp.rope : null;
    for (let k = 0; k < rest.length; k += 2) {
      const x = rest[k], y = rest[k + 1];
      this._deformPoint(x, y, c, S, tmp);
      if (sp) tmp[0] += this._swing(sp, y);
      if (rp) { const d = this._ropeAt(rp, sp.cfg, y); tmp[0] += d[0]; tmp[1] += d[1]; }
      if (mx) tmp[0] += lerp(this._swing(mx[0], y), this._swing(mx[1], y), smooth(c.springMix.x[0], c.springMix.x[1], x));
      if (fl) { const d = this._fluffAt(L.name, x, y, this._fo || (this._fo = [0, 0])); tmp[0] += d[0]; tmp[1] += d[1]; }
      pos[k] = tmp[0]; pos[k + 1] = tmp[1];
    }
    const gl = this.gl;
    gl.bindBuffer(gl.ARRAY_BUFFER, L.bPos);
    gl.bufferSubData(gl.ARRAY_BUFFER, 0, pos);
    // 口の部品の歯・舌: 口の中の形で切り抜く座標(口の中の元の絵の上の位置)
    if (c.mouthPart && c.maskBy && S.mp) {
      if (!L.mrest) { L.mrest = new Float32Array(rest.length); L.bMask = gl.createBuffer(); }
      for (let k = 0; k < rest.length; k += 2) {
        this._mpPoint(rest[k], rest[k + 1], c.mouthPart, S.mp, tmp); this._mpMask(tmp[0], tmp[1], S.mp, tmp);
        L.mrest[k] = tmp[0]; L.mrest[k + 1] = tmp[1];
      }
      gl.bindBuffer(gl.ARRAY_BUFFER, L.bMask);
      gl.bufferData(gl.ARRAY_BUFFER, L.mrest, gl.DYNAMIC_DRAW);
    }
    // 黒目: 白目で切り抜く座標 = 黒目の中だけ動かした位置(目を閉じる・頭の動きの前)
    if (c.iris && c.eye) {
      if (!L.mrest) { L.mrest = new Float32Array(rest.length); L.bMask = gl.createBuffer(); }
      // 瞳孔・ハイライトの層(clip): 黒目の楕円で切る座標 = 黒目ごとの動きの前(虹彩の元の位置)
      if (c.clip && !L.crest) { L.crest = new Float32Array(rest.length); L.bClip = gl.createBuffer(); }
      for (let k = 0; k < rest.length; k += 2) {
        this._irisLocal(rest[k], rest[k + 1], S, tmp, c);
        L.mrest[k] = tmp[0]; L.mrest[k + 1] = c.lid && !S.xe ? this._lidMaskY(tmp[0], tmp[1], tmp[0] >= this.rig.eyes.sideSplitX ? S.eyeScaleL : S.eyeScaleR) : tmp[1];
        if (L.crest) { L.crest[k] = tmp[2]; L.crest[k + 1] = tmp[3]; }
      }
      gl.bindBuffer(gl.ARRAY_BUFFER, L.bMask);
      gl.bufferData(gl.ARRAY_BUFFER, L.mrest, gl.DYNAMIC_DRAW);
      if (L.crest) { gl.bindBuffer(gl.ARRAY_BUFFER, L.bClip); gl.bufferData(gl.ARRAY_BUFFER, L.crest, gl.DYNAMIC_DRAW); }
    }
  }

  // 表情: show に入っているレイヤーはその表情の時だけ出し、hide に入っているレイヤーは消す
  _exprMul(name) {
    let show = null, hide = 0;
    for (const [n, e] of Object.entries(this.rig.expressions || {})) {
      const w = this._ewL(n, name);
      if (this._exShow(e).includes(name)) show = Math.max(show ?? 0, w);
      else if (e.show?.includes(name) && this._exDeform(e)) show = show ?? 0;      // 変形で出す表情の、使わなくなった絵は出さない
      if (this._exHide(e).includes(name)) hide = Math.max(hide, w);
    }
    return (show ?? 1) * (1 - hide);
  }

  _layerAlpha(L, S) {
    // 表情の時のまばたき(rig.json の exprBlink): 目が閉じている間は描いた目(hide)を消し、閉じ目(show)を出す(重ねずに入れ替え)
    const EB = this.rig.exprBlink;
    if (EB) {
      const shut = (S.v.eyeOpenL + S.v.eyeOpenR) / 2 < EB.at;
      if (shut && L.cfg.iris && S.xe && EB.exprs[S.xe.n]) return 0;      // 表情の目(exprEyes)が閉じ目に入れ替わっている間は、黒目も消す
      let isShow = false, w = 0;
      for (const [n, e] of Object.entries(EB.exprs)) {
        if (this._exDeform(this.rig.expressions[n] || {})) { if (e.show.includes(L.name)) isShow = true; continue; }   // 変形の表情: 素の目がまばたきする(描いた閉じ目は出さない)
        if (e.show.includes(L.name)) { isShow = true; w = Math.max(w, this._ewL(n, L.name)); }
        if (shut && e.hide.includes(L.name)) return 0;
      }
      if (isShow) return shut ? w : 0;
    }
    const V = this.rig.visemes;
    if (L.cfg.mouthPart) {
      // 口の部品(mouthParts): 線 = ふつうの閉じ口の代わり(喋っている間も出たまま、上の縁に乗る)。口の中・歯・舌 = 口パクの絵の代わり(開き 0 では畳まれて見えない)
      if (!S.mp || !V) return 0;
      // 表情が消す分(ふつうの閉じ口 / 口パクの絵を消す表情)。口の形を forms に持つ表情は消さない(その形に曲げて出す・そのまま喋れる)
      const F = this.mpForms || {}, isLine = L.cfg.mouthPart === 'line' || L.cfg.mouthPart === 'gloss', key = isLine ? V.replace[0] : V.gate;
      let hide = 0;
      for (const [n, e] of Object.entries(this.rig.expressions || {})) if (!F[n] && this._exHide(e).includes(key)) hide = Math.max(hide, this._ewL(n, L.name));
      if (isLine) return (L.meta.opacity ?? 1) * (1 - hide);
      return (1 - hide) * (L.cfg.mouthPart === 'teeth' ? S.mp.teeth : 1) * smooth(0.05, 0.3, S.mp.uf + S.mp.df);      // 口がほぼ閉じる間(スムージングの尾)は、開きに合わせて歯・口の中・舌をなめらかに消す(固定の切り替えだと、閉じた後も歯の白い三日月が約 0.1 秒残る。ふつうの小さい口 = い・え は 0.3 以上)
    }
    if (V && S.mp) {
      const F = this.mpForms;
      if (F) for (const n in F) if (F[n].layer === L.name) return 0;      // 表情の口の絵(forms に形を取った物)は出さない
      if (L.cfg.viseme) return this._exprShow(L.name);      // 口パクの絵は使わない(表情が出す絵だけ)
      if (V.replace.includes(L.name)) return 0;             // 元の閉じ口・開いた口も使わない
    }
    if (V) {
      // 口パクの絵は重ねずに入れ替える(選ばれた 1 枚だけ。表情が出す絵はそのまま)
      if (L.cfg.viseme) {
        const gate = 1 - this._exprHide(V.gate);
        const talk = S.vis && S.vis.layer === L.name ? gate : 0;
        return Math.max(talk, this._exprShow(L.name));
      }
      const talking = S.vis && this._exprHide(V.gate) < 0.5;
      if (V.replace.includes(L.name)) {
        // 元の閉じ口は口パクの絵が出ていない時だけ。元の開いた口は使わない
        if (L.name !== V.replace[0]) return 0;
        return talking ? 0 : (L.meta.opacity ?? 1) * this._exprMul(L.name);
      }
      if (V.closedOnly.includes(L.name) && talking) return 0;
    }
    return this._baseAlpha(L, S) * this._exprMul(L.name);
  }

  // 表情でそのレイヤーを出す重み(show に入っている表情の重みの最大)と、消す重み
  _exprShow(name) {
    let w = 0;
    for (const [n, e] of Object.entries(this.rig.expressions || {})) if (this._exShow(e).includes(name)) w = Math.max(w, this._ewL(n, name));
    return w;
  }
  _exprHide(name) {
    let w = 0;
    for (const [n, e] of Object.entries(this.rig.expressions || {})) if (this._exHide(e).includes(name)) w = Math.max(w, this._ewL(n, name));
    return w;
  }

  _baseAlpha(L, S) {
    const c = L.cfg, v = S.v, E = this.rig.eyes, M = this.rig.mouth;
    let a = L.meta.opacity ?? 1;
    if (c.patch) {
      const o = c.patch === 'eyeL' ? v.eyeOpenL : c.patch === 'eyeR' ? v.eyeOpenR : v.mouthOpen;
      const f = c.patch === 'mouth' ? M.patchFade : (E.lid && E.lid.on !== false && E.lid.patchFade) || E.patchFade;
      return a * (1 - smooth(f[0], f[1], o));
    }
    if (!L.meta.visible) return 0;
    if (c.eye) {
      // 左右で開き具合が違う時は、レイヤーの中心がある側で決める
      const cx = L.meta.x + L.meta.w / 2;
      const o = cx >= E.sideSplitX ? v.eyeOpenL : v.eyeOpenR;
      const oo = this._twoEyes(L) ? Math.max(v.eyeOpenL, v.eyeOpenR) : o;          // 両目が 1 枚に入っている絵(目の間をまたぐ層)は、開いている方に合わせて出す(側ごとの濃さは render が分けて描く)
      const ef = (c.lid && E.lid.eyeFade) || E.eyeFade;
      a *= smooth(ef[0], ef[1], oo);
    }
    if (c.mouth) a *= smooth(M.mouthFade[0], M.mouthFade[1], v.mouthOpen);
    // 手の差し替え(F39): 下ろした手・開いた手・ピースのうち、armR_hand / armL_hand の値に合う物だけ出す
    // 顔の前で使う手(F66。口を隠す手 cover・考える手 point・こする手 fist …): armR_cover / armL_cover = rig.json の armFx.hands の何番目か(1 から。0 = ふだんの手)。
    // 混ぜずに切り替える(混ぜると手が半透明に二重に見える)
    if (c.arm && (c.arm.seg === 'hand' || c.arm.hand)) {      // 手の絵と、その手と一緒に出す袖の部品(袖口を隠す布 = seg sleeve + hand)
      const cv = Math.round(v[c.arm.side === 'r' ? 'armR_cover' : 'armL_cover'] || 0), h = c.arm.hand;
      // 3D の手(rig.json の hand3d): armR_h3d / armL_h3d が 1 以上の間は、その側の 2D の手の絵を全部消して、3D の手だけ出す(hand3d が無いキャラは今までどおり)
      const h3 = this.h3d && this.h3d.layers[c.arm.side] ? shapeName(this.h3d.cfg, v[c.arm.side === 'r' ? 'armR_h3d' : 'armL_h3d']) : null;
      if (h === '3d') return h3 ? a : 0;
      // 手首の袖口(arm.hand 'wcuff'。絵は source/hands3d/make_wristcuff.py): 3D の手を出していて、手首を曲げている間だけ出す(arm.wristFade [a0, a1] 度で 0 → 全部)。手と一緒に手首で回る袖口の帯 =
      // 前腕がこちらを向いて、手が袖口から上へ出る姿(拍手)で、手が袖口の横から出て見えないように覆う。手首が 0 の姿では、前腕の袖の袖口とぴったり重なる(= 出していなくても同じ絵)
      if (h === 'wcuff') { const wf = c.arm.wristFade || [12, 30]; return h3 ? a * smooth(wf[0], wf[1], Math.abs(v[c.arm.side === 'r' ? 'armR_wrist' : 'armL_wrist'] || 0)) * (1 - smooth(0.5, 1, v[c.arm.side === 'r' ? 'armR_sleeve' : 'armL_sleeve'] || 0)) : 0; }
      if (h3) return 0;
      if (h === 'rest' || h === 'open' || h === 'peace') a *= cv ? 0 : handAlpha(v[c.arm.side === 'r' ? 'armR_hand' : 'armL_hand'], h);
      else a *= cv && ((this.rig.armFx && this.rig.armFx.hands) || ['cover'])[cv - 1] === h ? 1 : 0;
    }
    // 前腕の袖の差し替え(armR_sleeve / armL_sleeve。拍手 = 手前へ伸びる袖の絵): 専用の絵(arm.swap)は 0 → 0.5 で出る・今の前腕の袖の層は 0.5 → 1 で消える(重ねてから消す = 途中で後ろが透けない)
    if (c.arm) {
      const sw = v[c.arm.side === 'r' ? 'armR_sleeve' : 'armL_sleeve'] || 0;
      if (c.arm.swap) a *= smooth(0, 0.5, sw);
      else if (sw > 0 && L.name.startsWith('arm_') && !L.name.startsWith('arm_upper')) a *= 1 - smooth(0.5, 1, sw);
    }
    // 前腕の縁取り(F39): 肘を曲げた時だけ出す(下ろした姿では 0)
    if (c.arm && c.arm.rim) a *= smooth(c.arm.rim[0], c.arm.rim[1], Math.abs(v[c.arm.side === 'r' ? 'armR_elbow' : 'armL_elbow']));
    // 肘の重なりの見せ方(rig.json の armFx.elbowLook = 名前の並び。絵は tools/kf_elbowlook.py): arm.look = その名前が並びにある時だけ出す・arm.unlook = ある時は消す。
    // arm.bend [a0, a1] = 肘の角度(符号つき。− = 体の前へ曲げる向き)が a0 → a1 の間で 0 → 全部
    if (c.arm && (c.arm.look || c.arm.unlook || c.arm.bend)) {
      const LK = (this.rig.armFx && this.rig.armFx.elbowLook) || [];
      if ((c.arm.look && !LK.includes(c.arm.look)) || (c.arm.unlook && LK.includes(c.arm.unlook))) return 0;
      if (c.arm.bend) { const t = Math.min(1, Math.max(0, (v[c.arm.side === 'r' ? 'armR_elbow' : 'armL_elbow'] - c.arm.bend[0]) / (c.arm.bend[1] - c.arm.bend[0]))); a *= t * t * (3 - 2 * t); }
    }
    return a;
  }

  // 閉じ目・閉じ口の差分を、縮めた目・口の下に敷く肌として使う時の濃さ
  _underAlpha(u, S) {
    const v = S.v;
    const o = u.by === 'eyeL' ? v.eyeOpenL : u.by === 'eyeR' ? v.eyeOpenR : v.mouthOpen;
    return 1 - smooth(u.range[0], u.range[1], o);
  }

  // arm.onto = [レイヤーの名前…]: その並びのレイヤーが描かれている所の上にだけ描く(前腕の袖の影を、上腕の袖と胴にだけ落とす。髪や背景は暗くしない)。
  // ステンシルに落ちる先の形(濃さ 0.5 以上)を書いてから、そこだけに描く。落ちる先は、このレイヤーより前に描かれている物
  _drawOnto(L, S, alpha) {
    const gl = this.gl, raw = Puppet.prototype._draw;          // 道具が _draw を差し替えて描いた順番を数える(kf_layers.py)ので、形だけの描きは数に入れない
    gl.enable(gl.STENCIL_TEST); gl.clearStencil(0); gl.clear(gl.STENCIL_BUFFER_BIT);
    gl.colorMask(false, false, false, false); gl.stencilFunc(gl.ALWAYS, 1, 0xff); gl.stencilOp(gl.KEEP, gl.KEEP, gl.REPLACE);
    gl.uniform1f(this.u.maskOnly, 0.5); this._maskOnly = 0.5;
    for (const n of L.cfg.arm.onto) { const T = this.byName[n]; if (T && T.alpha > 0) raw.call(this, T, S, 1); }
    gl.uniform1f(this.u.maskOnly, 0); this._maskOnly = 0;
    gl.colorMask(true, true, true, true); gl.stencilFunc(gl.EQUAL, 1, 0xff); gl.stencilOp(gl.KEEP, gl.KEEP, gl.KEEP);
    this._draw(L, S, alpha);
    gl.disable(gl.STENCIL_TEST);
  }

  _draw(L, S, alpha = L.alpha) {
    if (L.hand3d) this._drawHand3d(L, S, alpha); else this._drawGeo(L, S, alpha);
  }

  _rcUniforms() {
    const on = [0, 0], col = [[1, 1, 1], [1, 1, 1]], base = [1, 1], bk = [[1, 1, 1], [1, 1, 1]];
    for (const [name, G] of Object.entries(this.rig.recolor.groups || {})) {
      const c = this.recolor[name], ch = G.ch | 0;
      if (!c || ch > 1) continue;
      on[ch] = 1; col[ch] = c; bk[ch] = hexRgb(G.base); base[ch] = rcLum(bk[ch]);
    }
    return on[0] || on[1] ? { on, col, base, bk } : null;
  }

  _drawGeo(L, S, alpha = L.alpha) {
    // 色替え: 印の絵がある層で、組のどれかが元の色から替えてある時だけ、色替えのプログラムで描く(それ以外は今までと同じプログラム・同じ描き方)
    const RC = L.rcTex && this.rcProg ? this._rcUniforms() : null;
    if (!RC) return this._drawGeoWith(L, S, alpha);
    const gl = this.gl, base = { prog: this.prog, a: this.a, u: this.u };
    Object.assign(this, this.rcProg);
    gl.useProgram(this.prog);
    const u = this.u;
    gl.uniform1f(u.maskOnly, this._maskOnly || 0);
    gl.activeTexture(gl.TEXTURE2);
    gl.bindTexture(gl.TEXTURE_2D, L.rcTex);
    gl.uniform1i(u.rcTex, 2);
    gl.activeTexture(gl.TEXTURE0);
    gl.uniform1f(u.useRc, 1);
    gl.uniform2f(u.rcOn, RC.on[0], RC.on[1]);
    gl.uniform3fv(u.rcCol0, RC.col[0]); gl.uniform3fv(u.rcCol1, RC.col[1]);
    gl.uniform2f(u.rcBase, RC.base[0], RC.base[1]);
    gl.uniform3fv(u.rcBK0, RC.bk[0]); gl.uniform3fv(u.rcBK1, RC.bk[1]);
    try { this._drawGeoWith(L, S, alpha); } finally { Object.assign(this, base); gl.useProgram(this.prog); }
  }

  _drawGeoWith(L, S, alpha = L.alpha) {
    const gl = this.gl, a = this.a, v = S.v;
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, L.tex);
    gl.uniform1i(this.u.tex, 0);
    // 瞳は白目の絵の濃さでくり抜く(縁がなめらか)。白目と瞳は同じ変形なので、元の位置の座標で引ける
    const M = L.cfg.maskBy ? this.byName[L.cfg.iris && S.xe ? S.xe.c.white : L.cfg.maskBy] : null;      // 表情の目の間(exprEyes)は、その絵の白目で切り抜く
    gl.uniform1f(this.u.useMask, M ? 1 : 0);
    if (M) {
      gl.activeTexture(gl.TEXTURE1);
      gl.bindTexture(gl.TEXTURE_2D, M.tex);
      gl.uniform1i(this.u.mask, 1);
      gl.uniform4f(this.u.maskRect, M.meta.x, M.meta.y, M.meta.w, M.meta.h);
      gl.uniform2f(this.u.maskOff, L.bMask ? 0 : S.irisX, L.bMask ? 0 : S.irisY);
      gl.activeTexture(gl.TEXTURE0);
    }
    gl.uniform1f(this.u.alpha, alpha);
    // 黒目の楕円で切る(rig.json の layers.<層>.clip = [ここまで全部出す, ここから外は出さない]。黒目の楕円の半径に対する比)
    const CL = L.bClip && this.rig.irisFx ? L.cfg.clip : null;
    gl.uniform1f(this.u.useClip, CL ? 1 : 0);
    if (CL) {
      const F = this.rig.irisFx;
      gl.uniform4f(this.u.clipC, F.centers[0][0], F.centers[0][1], F.centers[1][0], F.centers[1][1]);
      gl.uniform4f(this.u.clipR, F.r[0], F.r[1], CL[0], CL[1]);
      gl.uniform1f(this.u.clipSplit, this.rig.eyes.sideSplitX);
    }
    const T = L.tone;
    gl.uniform1f(this.u.tone, T ? 1 : 0);
    if (T) {
      gl.uniform4f(this.u.toneP, T.lighten, T.sat, T.shadowLift, T.line);
      gl.uniform4f(this.u.toneQ, T.lineAt[0], T.lineAt[1], T.pivot, 0);
      gl.uniform3fv(this.u.toneTo, T.to);
    }
    const ec = this.rig.mouth.edgeCut;
    gl.uniform1f(this.u.edgeCut, L.cfg.mouth && ec ? 1 - smooth(ec[0], ec[1], v.mouthOpen) : 0);
    const rects = new Float32Array(12).fill(-1), muls = new Float32Array(3).fill(1);
    const gr = this.rig.ghostFadeRange || [0.7, 1];
    L.fades.slice(0, 3).forEach((f, i) => {
      rects.set(f.rect, i * 4);
      const o = f.by === 'eyeL' ? v.eyeOpenL : f.by === 'eyeR' ? v.eyeOpenR : v.mouthOpen;
      const ga = this.rig.ghostFadeAngle;
      muls[i] = smooth(gr[0], gr[1], o) * (ga ? 1 - smooth(ga[0], ga[1], Math.max(Math.abs(v.angleX), Math.abs(v.angleY))) : 1);
    });
    gl.uniform4fv(this.u.fadeRect, rects);
    gl.uniform1fv(this.u.fadeMul, muls);
    const R = this._ramp;
    gl.uniform1f(this.u.useRamp, R ? 1 : 0);
    if (R) { gl.uniform4f(this.u.ramp, R[0], R[1], R[2], R[3]); gl.uniform2f(this.u.rampT, R[4], R[5]); }
    gl.bindBuffer(gl.ARRAY_BUFFER, L.bPos);
    gl.enableVertexAttribArray(a.pos); gl.vertexAttribPointer(a.pos, 2, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ARRAY_BUFFER, L.bMask || L.bRest);
    gl.enableVertexAttribArray(a.rest); gl.vertexAttribPointer(a.rest, 2, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ARRAY_BUFFER, L.bUV);
    gl.enableVertexAttribArray(a.uv); gl.vertexAttribPointer(a.uv, 2, gl.FLOAT, false, 0, 0);
    if (a.clip >= 0) {
      gl.bindBuffer(gl.ARRAY_BUFFER, L.bClip || L.bRest);
      gl.enableVertexAttribArray(a.clip); gl.vertexAttribPointer(a.clip, 2, gl.FLOAT, false, 0, 0);
    }
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, L.bIdx);
    gl.drawElements(gl.TRIANGLES, L.nIdx, gl.UNSIGNED_SHORT, 0);
  }
}
