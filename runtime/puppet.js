// あいのパペット(依存なしの WebGL)。
// - レイヤーごとに格子メッシュを持ち、毎フレーム CPU で頂点を動かして描く
// - 透過は premultiplied alpha(ONE, ONE_MINUS_SRC_ALPHA)
// - 動きは rig.json の設定で決まる。パラメータは puppet.set(name, value)
// - puppet.update(dt) は同じ dt の列なら同じ結果(乱数は種つき)

export const PARAMS = {
  breath:   { min: 0, max: 1, def: 0 },
  angleX:   { min: -1, max: 1, def: 0 },
  angleY:   { min: -1, max: 1, def: 0 },
  angleZ:   { min: -1, max: 1, def: 0 },
  eyeOpenL: { min: 0, max: 1, def: 1 },
  eyeOpenR: { min: 0, max: 1, def: 1 },
  eyeX:     { min: -1, max: 1, def: 0 },
  eyeY:     { min: -1, max: 1, def: 0 },
  mouthOpen:{ min: 0, max: 1, def: 1 },
};

const ZERO2 = [0, 0];
const clamp = (v, a, b) => (v < a ? a : v > b ? b : v);
const lerp = (a, b, t) => a + (b - a) * t;
const smooth = (e0, e1, x) => { const t = clamp((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t); };

// 首振りの写し(擬似 3D)。頭の幅を -1..1 として、th ラジアン回した時に u がどこへ行くかを返す
// - 真ん中(knots の内側)は本当の回転: sin(asin(u) + th)。奥の目は縮み、手前の目は広がる
// - 進む側の縁はほとんど動かない(輪郭は球の縁のまま、少しだけふくらむ = bulge)
// - 残る側の縁は内へ引っ込む(retreat。後ろ頭が見えてくる分)
// - 縁の傾きは edgeSlope(1 なら輪郭線の太さが変わらない)。縮みは線の無い頬の肌に寄せる
// 節ごとの 3 次エルミートでつなぎ、折り返さないよう傾きを抑える
function buildTurn(th, o) {
  const sg = th < 0 ? -1 : 1, t = Math.abs(th);
  const xs = [-1], ys = [-1 + o.retreat * (1 - Math.cos(t))], ms = [0];
  const inner = [...o.knots.map((k) => -k).reverse(), 0, ...o.knots];
  for (const k of inner) {
    const a = Math.asin(k);
    xs.push(k); ys.push(Math.sin(a + t)); ms.push(Math.cos(a + t) / Math.cos(a));
  }
  xs.push(1); ys.push(1 + o.bulge * Math.sin(t)); ms.push(0);
  const n = xs.length, sec = [];
  for (let i = 0; i < n - 1; i++) sec.push((ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]));
  ms[0] = o.edgeSlope ?? sec[0];
  ms[n - 1] = o.edgeSlope ?? sec[n - 2];
  for (let i = 0; i < n; i++) {
    const lim = 2.8 * Math.min(sec[Math.max(0, i - 1)], sec[Math.min(n - 2, i)]);
    ms[i] = clamp(ms[i], 0, Math.max(0, lim));
  }
  return { th, sg, xs, ys, ms };
}
function turnMap(T, u) {
  u *= T.sg;
  const { xs, ys, ms } = T, n = xs.length;
  let r;
  if (u <= -1) r = u + (ys[0] + 1);
  else if (u >= 1) r = u + (ys[n - 1] - 1);
  else {
    let i = 0;
    while (u > xs[i + 1]) i++;
    const h = xs[i + 1] - xs[i], s = (u - xs[i]) / h, s2 = s * s, s3 = s2 * s;
    r = (2 * s3 - 3 * s2 + 1) * ys[i] + (s3 - 2 * s2 + s) * h * ms[i] + (-2 * s3 + 3 * s2) * ys[i + 1] + (s3 - s2) * h * ms[i + 1];
  }
  return r * T.sg;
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
uniform vec2 uCanvas;
varying vec2 vUV;
varying vec2 vRest;
void main() {
  vUV = aUV;
  vRest = aRest;
  vec2 c = aPos / uCanvas * 2.0 - 1.0;
  gl_Position = vec4(c.x, -c.y, 0.0, 1.0);
}`;

const FS = `
#ifdef GL_FRAGMENT_PRECISION_HIGH
precision highp float;
#else
precision mediump float;
#endif
uniform sampler2D uTex;
uniform float uAlpha;
uniform float uMaskOnly;
uniform float uEdgeCut;
uniform sampler2D uMask;
uniform float uUseMask;
uniform vec4 uMaskRect;
uniform vec2 uMaskOff;
uniform vec4 uFadeRect[3];
uniform float uFadeMul[3];
varying vec2 vUV;
varying vec2 vRest;
void main() {
  vec4 c = texture2D(uTex, vUV);
  float a = uAlpha;
  for (int i = 0; i < 3; i++) {
    vec4 r = uFadeRect[i];
    if (vRest.x >= r.x && vRest.y >= r.y && vRest.x <= r.z && vRest.y <= r.w) a *= uFadeMul[i];
  }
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
  if (uMaskOnly > 0.5 && c.a < 0.004) discard;
  gl_FragColor = c;
}`;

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

export async function loadPuppet(canvas, opts = {}) {
  const base = opts.modelBase || 'models/ai/';
  const [model, rig] = await Promise.all([
    fetch(base + 'model.json').then((r) => r.json()),
    fetch(base + 'rig.json').then((r) => r.json()),
  ]);
  const images = await Promise.all(model.layers.map((l) => loadImage(base + l.file)));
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
    // モデルごとの既定値(例: 口を閉じた絵が元なら mouthOpen は 0)
    for (const [k, v] of Object.entries(rig.defaults || {})) if (k in PARAMS) PARAMS[k].def = v;
    const ctxOpts = { alpha: true, premultipliedAlpha: true, stencil: true, antialias: false, preserveDrawingBuffer: true };
    const gl = canvas.getContext('webgl2', ctxOpts) || canvas.getContext('webgl', ctxOpts);
    if (!gl) throw new Error('WebGL が使えません');
    this.gl = gl;
    this._initGL();
    this._buildLayers(images);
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

  // 表情(rig.json の expressions の名前)。null でふつうの顔。切り替えはふわっと(exprTau 秒)
  setExpression(name) { this.exprTarget = name && this.rig.expressions?.[name] ? name : null; }
  get expression() { return this.exprTarget; }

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
    this.time = 0;
    this.auto = this.auto ?? true;
    this.manual = this.manual ?? {};
    this.values = {};
    for (const k in PARAMS) this.values[k] = this.manual[k] ?? PARAMS[k].def;
    const A = this.rig.auto;
    this.breathPhase = 0;
    this.blink = { next: lerp(A.blinkInterval[0], A.blinkInterval[1], rand()), t: -1 };
    this.gaze = { x: 0, y: 0, tx: 0, ty: 0, next: lerp(A.gaze.hold[0], A.gaze.hold[1], rand()) };
    this.follow = { active: false, tx: 0, ty: 0, x: 0, y: 0, ex: 0, ey: 0, idle: 0 };
    this.springs = {};
    for (const [name, s] of Object.entries(this.rig.springs)) {
      this.springs[name] = { cfg: s, q: 0, v: 0, r: null, rv: 0, out: 0, phase: rand() * 100 };
    }
    this._prevRoot = null;
    this._driveCfg = this._driveCfg || {};
    this.exprTarget = this.exprTarget ?? null;
    this.exprW = {};
    for (const n in this.rig.expressions || {}) this.exprW[n] = n === this.exprTarget ? 1 : 0;
  }

  // dt 秒進める。中で 1/120 秒以下の刻みに分けて物理を回す
  update(dt) {
    dt = Math.max(0, Math.min(dt, 0.25));
    if (dt === 0) return;
    const before = this._rootDisp();
    this._updateParams(dt);
    const after = this._rootDisp();
    const n = Math.max(1, Math.ceil(dt * 120 - 1e-9));
    const h = dt / n;
    for (let i = 1; i <= n; i++) {
      const f = i / n;
      for (const name in this.springs) {
        const s = this.springs[name], c = s.cfg;
        const r = lerp(before[name], after[name], f);
        if (s.r === null) { s.r = r; s.rv = 0; }
        const rv = (r - s.r) / h;
        const ra = (rv - s.rv) / h;
        s.r = r; s.rv = rv;
        const w = 2 * Math.PI * c.hz;
        const K = w * w, D = 2 * c.damping * w;
        s.v += h * (-K * s.q - D * s.v - c.gain * ra);
        s.q += h * s.v;
        const lim = c.maxPx * 3;
        s.q = clamp(s.q, -lim, lim);
        s.v = clamp(s.v, -lim * 20, lim * 20);
      }
    }
    this.time += dt;
    const ke = 1 - Math.exp(-dt / (this.rig.exprTau || 0.08));
    for (const n in this.exprW) this.exprW[n] += ((n === this.exprTarget ? 1 : 0) - this.exprW[n]) * ke;
    for (const name in this.springs) {
      const s = this.springs[name], c = s.cfg;
      let idle = 0;
      if (this.auto && c.idlePx) idle = c.idlePx * this.noiseHair(this.time * 0.45 + s.phase);
      s.out = c.maxPx * Math.tanh((s.q + idle) / c.maxPx);
    }
  }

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
    gl.uniform2f(this.u.canvas, this.W, this.H);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);

    // 頂点を全部動かす
    for (const L of this.layers) {
      L.alpha = this._layerAlpha(L, S);
      L.underAlpha = 0;
    }
    for (const d of this.order) if (d.under) d.L.underAlpha = Math.max(d.L.underAlpha, this._underAlpha(d.under, S));
    for (const L of this.layers) if (L.alpha > 0 || L.underAlpha > 0) this._deformLayer(L, S);

    for (const d of this.order) {
      const L = d.L;
      const a = d.under ? this._underAlpha(d.under, S) : L.alpha;
      if (a <= 0) continue;
      this._draw(L, S, a);
    }
  }

  // ---------- 中身 ----------
  _initGL() {
    const gl = this.gl;
    const p = gl.createProgram();
    gl.attachShader(p, compile(gl, gl.VERTEX_SHADER, VS));
    gl.attachShader(p, compile(gl, gl.FRAGMENT_SHADER, FS));
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
    this.prog = p;
    this.a = { pos: gl.getAttribLocation(p, 'aPos'), rest: gl.getAttribLocation(p, 'aRest'), uv: gl.getAttribLocation(p, 'aUV') };
    this.u = {
      canvas: gl.getUniformLocation(p, 'uCanvas'),
      tex: gl.getUniformLocation(p, 'uTex'),
      alpha: gl.getUniformLocation(p, 'uAlpha'),
      maskOnly: gl.getUniformLocation(p, 'uMaskOnly'),
      edgeCut: gl.getUniformLocation(p, 'uEdgeCut'),
      fadeRect: gl.getUniformLocation(p, 'uFadeRect'),
      fadeMul: gl.getUniformLocation(p, 'uFadeMul'),
      mask: gl.getUniformLocation(p, 'uMask'),
      useMask: gl.getUniformLocation(p, 'uUseMask'),
      maskRect: gl.getUniformLocation(p, 'uMaskRect'),
      maskOff: gl.getUniformLocation(p, 'uMaskOff'),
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
    // 描く順。underlays は指定のレイヤーの直後に差分をもう一度(下敷きとして)描く
    const byName = this.byName = Object.fromEntries(this.layers.map((L) => [L.name, L]));
    this.order = [];
    for (const L of this.layers) {
      this.order.push({ L });
      for (const u of this.rig.underlays || []) {
        if (u.after === L.name && byName[u.layer]) this.order.push({ L: byName[u.layer], under: u });
      }
    }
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

    if (this.auto) {
      // 呼吸
      this.breathPhase += dt * 2 * Math.PI / (A.breathPeriod * (1 + 0.08 * this.noiseZ(t * 0.07 + 40)));
      out.breath = 0.5 - 0.5 * Math.cos(this.breathPhase);
      // まばたき
      const B = this.blink, bl = A.blink;
      if (B.t < 0 && t >= B.next) B.t = 0;
      let close = 0;
      if (B.t >= 0) {
        B.t += dt;
        const tc = bl.close, th = tc + bl.hold, to = th + bl.open;
        if (B.t < tc) close = smooth(0, 1, B.t / tc);
        else if (B.t < th) close = 1;
        else if (B.t < to) close = 1 - smooth(0, 1, (B.t - th) / bl.open);
        else {
          B.t = -1;
          B.next = t + (rand() < A.doubleBlinkChance ? 0.08 + rand() * 0.06 : lerp(A.blinkInterval[0], A.blinkInterval[1], rand()));
        }
      }
      out.eyeOpenL = out.eyeOpenR = 1 - close;
      // 自動の時は口を閉じて待つ(開くのはマイクか set)
      out.mouthOpen = 0;
      // 首の揺らぎ
      const sw = A.sway, ts = t * sw.speed;
      const sx = sw.angleX * this.noiseX(ts), sy = sw.angleY * this.noiseY(ts + 11), sz = sw.angleZ * this.noiseZ(ts + 23);
      // 目線
      const G = this.gaze, ga = A.gaze;
      if (t >= G.next) {
        if (rand() < ga.centerChance) { G.tx = 0; G.ty = 0; }
        else { G.tx = (rand() * 2 - 1) * ga.range[0]; G.ty = (rand() * 2 - 1) * ga.range[1]; }
        G.next = t + lerp(ga.hold[0], ga.hold[1], rand());
      }
      const kg = 1 - Math.exp(-dt / ga.tau);
      G.x += (G.tx - G.x) * kg; G.y += (G.ty - G.y) * kg;
      const mix = 1 - followW * (1 - A.follow.swayMix);
      out.angleX = sx * mix + F.x * followW;
      out.angleY = sy * mix + F.y * followW;
      out.angleZ = sz * mix - F.x * followW * 0.25;
      out.eyeX = lerp(G.x, F.ex, followW);
      out.eyeY = lerp(G.y, F.ey, followW);
    } else if (followW > 0) {
      out.angleX = F.x * followW; out.angleY = F.y * followW; out.angleZ = -F.x * followW * 0.25;
      out.eyeX = F.ex * followW; out.eyeY = F.ey * followW;
    }
    for (const k in PARAMS) {
      const p = PARAMS[k];
      this.values[k] = k in this.manual ? this.manual[k] : clamp(out[k], p.min, p.max);
    }
  }

  // 1 フレームで共通の値
  _frameState(values = this.values) {
    const r = this.rig, v = values, E = r.eyes, M = r.mouth;
    const ang = (r.head.angleZ.deg * v.angleZ) * Math.PI / 180;
    const eyeScale = (o) => lerp(E.minScale, 1, o);
    return {
      v,
      cx: r.head.center[0], cy: r.head.center[1], hw: r.head.halfSize[0], hh: r.head.halfSize[1],
      ax: v.angleX, ay: v.angleY,
      turnX: r.head.turn ? v.angleX * r.head.turn.deg[0] * Math.PI / 180 : 0,
      turnY: r.head.turn ? -v.angleY * r.head.turn.deg[1] * Math.PI / 180 : 0,
      cos: Math.cos(ang), sin: Math.sin(ang),
      pivot: r.head.pivot,
      breathPx: r.breath.px * v.breath,
      eyeScaleL: eyeScale(v.eyeOpenL), eyeScaleR: eyeScale(v.eyeOpenR),
      irisX: v.eyeX * E.iris.px[0], irisY: -v.eyeY * E.iris.px[1],
      mouthScale: lerp(M.minScale, 1, v.mouthOpen),
    };
  }

  _breathDy(y, S) {
    const b = this.rig.breath;
    return -S.breathPx * clamp((b.bottomY - y) / (b.bottomY - b.topY), 0, 1);
  }

  _headWeight(c, y) {
    const h = c.head;
    if (typeof h === 'number') return h;
    const [[y0, w0], [y1, w1]] = h;
    return lerp(w0, w1, clamp((y - y0) / (y1 - y0), 0, 1));
  }

  // 1 点を動かす。out に [x, y]
  _deformPoint(x, y, c, S, out) {
    const r = this.rig;
    // 部品ごとの動き(元の位置の座標で)
    if (c.eye) {
      const E = r.eyes;
      const s = x >= E.sideSplitX ? S.eyeScaleL : S.eyeScaleR;
      if (c.iris) { x += S.irisX; y += S.irisY; }
      y = E.lineY + (y - E.lineY) * s;
    }
    if (c.mouth) y = r.mouth.anchorY + (y - r.mouth.anchorY) * S.mouthScale;
    // 体(呼吸)
    const bx = x, by = y + this._breathDy(y, S);
    const w = this._headWeight(c, y);
    if (w <= 0) { out[0] = bx; out[1] = by; return; }
    // 頭: 垂れる部分は hangY の点と同じだけ平行移動
    const hy = c.hangY != null && y > c.hangY ? c.hangY : y;
    const H = r.head;
    // 視差の強さ: 頭を楕円の球とみなし、手前に出ている量(z)に比例。輪郭(z=0)では頭と同じだけ動く
    const u = (x - S.cx) / S.hw, vv = (hy - S.cy) / S.hh;
    const f = c.edgeMin + (1 - c.edgeMin) * Math.sqrt(Math.max(0, 1 - u * u - vv * vv));
    const sh = c.shiftPx || ZERO2;
    let px, py;
    if (H.turn) {
      // 擬似 3D の首振り: 頭の表面に貼った点として回す(buildTurn の説明を参照)
      const tp = this._turnPoint(x, hy, c, S);
      px = tp[0] + S.ax * (H.angleX.headPx + sh[0]);
      py = tp[1] - S.ay * (H.angleY.headPx + sh[1]);
    } else {
      px = x + S.ax * (H.angleX.headPx + H.angleX.parallaxPx * c.depth[0] * f + sh[0]);
      py = hy - S.ay * (H.angleY.headPx + H.angleY.parallaxPx * c.depth[1] * f + sh[1]);
    }
    // かしげ(首の支点まわり)
    const ox = px - S.pivot[0], oy = py - S.pivot[1];
    const rx = S.pivot[0] + ox * S.cos - oy * S.sin;
    const ry = S.pivot[1] + ox * S.sin + oy * S.cos;
    const headDy = this._breathDy(S.pivot[1], S);
    const hx = rx, hyy = ry + headDy + (y - hy);
    out[0] = lerp(bx, hx, w);
    out[1] = lerp(by, hyy, w);
  }

  // 首振りで 1 点がどこへ行くか。role の設定:
  //   ell [cx, cy, rx, ry] その部品が乗っている楕円(省くと頭)、turn [左右, 上下] 回る量の倍率、
  //   top / chin 左右に振る時の上の端・下の端の動きの割合、side 上下に振る時の左右の端の割合、
  //   soft true で縁の傾きを決めず、縮みを全体にならす(髪)
  _turnPoint(x, y, c, S) {
    const T = this.rig.head.turn, out = this._tp || (this._tp = [0, 0]);
    const e = c.ell || T.ell, k = c.turn || T.role;
    const u = (x - e[0]) / e[2], v = (y - e[1]) / e[3];
    const uc = clamp(u, -1, 1), vc = clamp(v, -1, 1);
    const thx = S.turnX * k[0], thy = S.turnY * k[1];
    out[0] = x; out[1] = y;
    if (c.slide != null) {
      // 耳: 頭の真横に付いているので、回すとどちら側も内へ寄る(cos の分)。頬や髪の裏に入る
      // 進む側は 2 倍寄せる(あごが動いて空いた所に耳たぶが残らないように)
      out[0] = x - Math.sign(u) * e[2] * (1 - Math.cos(thx)) * c.slide * (u * thx > 0 ? 2 : 1);
    } else if (Math.abs(thx) > 1e-5) {
      if (!c._tx || c._tx.th !== thx) c._tx = buildTurn(thx, this._turnOpts(c, 0));
      const ax = 1 - (1 - (vc < 0 ? c.top ?? T.top : c.chin ?? T.chin)) * vc * vc;
      out[0] = x + e[2] * ax * (turnMap(c._tx, u) - u);
    }
    if (Math.abs(thy) > 1e-5) {
      if (!c._ty || c._ty.th !== thy) c._ty = buildTurn(thy, this._turnOpts(c, 1));
      const ay = 1 - (1 - (c.side ?? T.side)) * uc * uc;
      out[1] = y + e[3] * ay * (turnMap(c._ty, v) - v);
      // あご: 上を向くと下半分が広がって丸く、うつむくと細くなる(顔の楕円に乗る部品だけ)
      if (T.jaw && !c.ell) out[0] += (out[0] - e[0]) * T.jaw * -Math.sin(thy) * smooth(T.jawV[0], T.jawV[1], v);
    }
    return out;
  }

  // axis: 0 = 左右、1 = 上下
  _turnOpts(c, axis) {
    const T = this.rig.head.turn;
    const pick = (v) => (Array.isArray(v) ? v[axis] : v);
    const o = { knots: T.knots, bulge: pick(c.bulge ?? T.bulge), retreat: pick(c.retreat ?? T.retreat), edgeSlope: T.edgeSlope };
    if (c.soft) { o.knots = []; o.edgeSlope = null; }
    return o;
  }

  // 髪の根元の横の動き(ばねの入力)。ばねごとに、それを使うレイヤー(spring か springMix)の動き方で根元を動かす
  _rootDisp() {
    const S = this._frameState();
    const o = {}, tmp = [0, 0];
    for (const [name, s] of Object.entries(this.rig.springs)) {
      const L = this.layers.find((l) => l.cfg.spring === name || (l.cfg.springMix && (l.cfg.springMix.left === name || l.cfg.springMix.right === name)));
      if (!L) { o[name] = 0; continue; }
      if (s.drive) {
        // drive: 自分は動かない部品(服の紐)を、別の役(頭)の drivePoint の動きで揺らす
        const dc = this._driveCfg[s.drive] || (this._driveCfg[s.drive] = this._roleCfg({ role: s.drive }));
        this._deformPoint(s.drivePoint[0], s.drivePoint[1], dc, S, tmp);
        o[name] = tmp[0] - s.drivePoint[0];
        continue;
      }
      this._deformPoint(s.rootX, s.rootY, L.cfg, S, tmp);
      o[name] = tmp[0] - s.rootX;
    }
    return o;
  }

  _deformLayer(L, S) {
    const c = L.cfg, rest = L.rest, pos = L.pos, tmp = [0, 0];
    const sp = c.spring ? this.springs[c.spring] : null;
    // springMix: 左右のばねを x で混ぜる(後ろ髪の上と左右の房の継ぎ目を一緒に動かす)
    const mx = c.springMix ? [this.springs[c.springMix.left], this.springs[c.springMix.right]] : null;
    const swing = (s, y) => {
      const g = s.cfg;
      const t = clamp((y - g.rootY) / (g.tipY - g.rootY), 0, 1);
      // pin: [始まり, 終わり, 残す割合] 服に乗る所から下は揺れを止める
      const pin = g.pin ? lerp(1, g.pin[2], smooth(g.pin[0], g.pin[1], y)) : 1;
      return s.out * Math.pow(t, g.exp) * pin;
    };
    for (let k = 0; k < rest.length; k += 2) {
      const x = rest[k], y = rest[k + 1];
      this._deformPoint(x, y, c, S, tmp);
      if (sp) tmp[0] += swing(sp, y);
      if (mx) tmp[0] += lerp(swing(mx[0], y), swing(mx[1], y), smooth(c.springMix.x[0], c.springMix.x[1], x));
      pos[k] = tmp[0]; pos[k + 1] = tmp[1];
    }
    const gl = this.gl;
    gl.bindBuffer(gl.ARRAY_BUFFER, L.bPos);
    gl.bufferSubData(gl.ARRAY_BUFFER, 0, pos);
  }

  // 表情: show に入っているレイヤーはその表情の時だけ出し、hide に入っているレイヤーは消す
  _exprMul(name) {
    let show = null, hide = 0;
    for (const [n, e] of Object.entries(this.rig.expressions || {})) {
      const w = this.exprW[n] || 0;
      if (e.show?.includes(name)) show = Math.max(show ?? 0, w);
      if (e.hide?.includes(name)) hide = Math.max(hide, w);
    }
    return (show ?? 1) * (1 - hide);
  }

  _layerAlpha(L, S) {
    return this._baseAlpha(L, S) * this._exprMul(L.name);
  }

  _baseAlpha(L, S) {
    const c = L.cfg, v = S.v, E = this.rig.eyes, M = this.rig.mouth;
    let a = L.meta.opacity ?? 1;
    if (c.patch) {
      const o = c.patch === 'eyeL' ? v.eyeOpenL : c.patch === 'eyeR' ? v.eyeOpenR : v.mouthOpen;
      const f = c.patch === 'mouth' ? M.patchFade : E.patchFade;
      return a * (1 - smooth(f[0], f[1], o));
    }
    if (!L.meta.visible) return 0;
    if (c.eye) {
      // 左右で開き具合が違う時は、レイヤーの中心がある側で決める
      const cx = L.meta.x + L.meta.w / 2;
      const o = cx >= E.sideSplitX ? v.eyeOpenL : v.eyeOpenR;
      const oo = L.meta.w > 200 ? Math.max(v.eyeOpenL, v.eyeOpenR) : o;
      a *= smooth(E.eyeFade[0], E.eyeFade[1], oo);
    }
    if (c.mouth) a *= smooth(M.mouthFade[0], M.mouthFade[1], v.mouthOpen);
    return a;
  }

  // 閉じ目・閉じ口の差分を、縮めた目・口の下に敷く肌として使う時の濃さ
  _underAlpha(u, S) {
    const v = S.v;
    const o = u.by === 'eyeL' ? v.eyeOpenL : u.by === 'eyeR' ? v.eyeOpenR : v.mouthOpen;
    return 1 - smooth(u.range[0], u.range[1], o);
  }

  _draw(L, S, alpha = L.alpha) {
    const gl = this.gl, a = this.a, v = S.v;
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, L.tex);
    gl.uniform1i(this.u.tex, 0);
    // 瞳は白目の絵の濃さでくり抜く(縁がなめらか)。白目と瞳は同じ変形なので、元の位置の座標で引ける
    const M = L.cfg.maskBy ? this.byName[L.cfg.maskBy] : null;
    gl.uniform1f(this.u.useMask, M ? 1 : 0);
    if (M) {
      gl.activeTexture(gl.TEXTURE1);
      gl.bindTexture(gl.TEXTURE_2D, M.tex);
      gl.uniform1i(this.u.mask, 1);
      gl.uniform4f(this.u.maskRect, M.meta.x, M.meta.y, M.meta.w, M.meta.h);
      gl.uniform2f(this.u.maskOff, S.irisX, S.irisY);
      gl.activeTexture(gl.TEXTURE0);
    }
    gl.uniform1f(this.u.alpha, alpha);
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
    gl.bindBuffer(gl.ARRAY_BUFFER, L.bPos);
    gl.enableVertexAttribArray(a.pos); gl.vertexAttribPointer(a.pos, 2, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ARRAY_BUFFER, L.bRest);
    gl.enableVertexAttribArray(a.rest); gl.vertexAttribPointer(a.rest, 2, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ARRAY_BUFFER, L.bUV);
    gl.enableVertexAttribArray(a.uv); gl.vertexAttribPointer(a.uv, 2, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, L.bIdx);
    gl.drawElements(gl.TRIANGLES, L.nIdx, gl.UNSIGNED_SHORT, 0);
  }
}
