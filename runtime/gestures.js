// 身振りの型(rig.json の gestures。F39): 時刻 → 関節の値
// G = { keys: [[秒, { パラメータ: 値, … }], …], lag: { パラメータ: 遅れる秒 } }
// - パラメータごとに、その値が書いてあるキーだけをつなぐ(書いていないキーは飛ばす)。キーの間はなめらか(止まって・動いて・止まる)
// - lag: その関節だけ時刻を遅らせる(肩が先・肘と手首が後 = ロボットっぽさを避ける)。最初と最後の 15% では遅れを 0 に戻す(始まりと終わりの姿は変えない)
const sm = (u) => (u <= 0 ? 0 : u >= 1 ? 1 : u * u * (3 - 2 * u));
// 番号の値(3D の手の指の形 armR_h3d / armL_h3d): 間をつながない。キーの時刻でぱっと切り替える(1 → 3 の途中で 2 番の形が出ないように)
const STEP = (k) => k.endsWith('_h3d') || k.endsWith('_sleeve');          // _sleeve = 袖の差し替えの番号

export function sampleGesture(G, t) {
  const K = G.keys, T = K[K.length - 1][0];
  if (t < 0 || t > T) return null;
  const mid = sm(t / (0.15 * T)) * (1 - sm((t - 0.85 * T) / (0.15 * T)));
  const o = {};
  for (const [, vals] of K) for (const k in vals) o[k] = null;
  for (const k in o) {
    const tk = t - (G.lag?.[k] || 0) * mid;
    let a = null, b = null;
    for (const key of K) {
      if (!(k in key[1])) continue;
      if (key[0] <= tk) a = key; else { b = key; break; }
    }
    if (!a) a = b; if (!b) b = a;
    o[k] = a === b || STEP(k) ? a[1][k] : a[1][k] + (b[1][k] - a[1][k]) * sm((tk - a[0]) / (b[0] - a[0]));
  }
  return o;
}

// 身振りを出す係。play(名前) で始め、毎フレーム step(dt) が関節の値を返す(何も出していなければ null)
// 型の時刻: up = 上げ終わる時刻、loop = [始め, 終わり](上げたまま繰り返せる 1 回分。両端で同じ姿)、release = 下ろし始める時刻
// - 別の身振りが来たら: 新しい身振りが使う関節だけ引き取る(今の値からつなぐ)。前の身振りは、残った関節で最後まで続く(手を振りながら反対の手でピース)
// - 同じ身振りがもう一度来たら(腕を下ろし直さない):
//     上げている途中 … そのまま
//     上げ終わって下ろす前 … loop をもう 1 回足す(今の動きは止めない。連打・押しっぱなしでも振り続ける。予約は 3 回まで)
//     下ろしている途中 … 上げる区間の、同じ高さの時刻へ移って上げ直す(上げ終わった姿へまっすぐ行くと、前腕が真横へ振れる)
// - つなぐ時間は fade 秒。値が離れているほど長くする(180 度/秒より速くつながない = 型の動きと足しても跳んで見えない)
export class GesturePlayer {
  constructor(gestures, fade = 0.2, rate = 590) { this.G = gestures || {}; this.fade = fade; this.rate = rate; this.list = []; this.vals = {}; }
  get name() { return this.list.length ? this.list[this.list.length - 1].name : null; }
  // hold を終える(名前を省くと全部)。今の 1 回分が終わったら下ろす
  release(name) { for (const e of this.list) if (!name || e.name === name) e.hold = false; }
  play(name, opts) {
    const G = this.G[name];
    if (!G) return false;
    const same = this.list.find((e) => e.name === name);
    if (same && opts && opts.hold) same.hold = true;
    if (same) {
      const T = G.keys[G.keys.length - 1][0];
      if (same.t >= G.release) { same.t = G.up * (T - same.t) / (T - G.release); same.more = 0; this._join(same); }
      else if (same.t >= G.loop[1]) {                 // 繰り返しの区間を過ぎて、下ろす前: 1 回分戻って続ける(姿が少し違う分は今の値からつなぐ)
        while (same.t >= G.loop[1]) same.t -= G.loop[1] - G.loop[0];
        same.more = 0; this._join(same);
      } else if (same.t >= G.up) same.more = Math.min(3, same.more + 1);
      return true;
    }
    const e = { name, G, t: 0, own: {}, from: null, fade: 0, ft: 0, more: 0, hold: !!(opts && opts.hold) };
    for (const [, v] of G.keys) for (const k in v) e.own[k] = true;
    for (const o of this.list) for (const k in e.own) delete o.own[k];
    this.list = this.list.filter((o) => Object.keys(o.own).length);
    this._join(e);
    this.list.push(e);
    return true;
  }
  _join(e) {
    const to = sampleGesture(e.G, e.t), from = {};
    let far = 0, any = false;
    for (const k in e.own) {
      from[k] = this.vals[k] ?? 0;
      if (Math.abs(from[k] - to[k]) > 1e-6) any = true;
      if (!k.endsWith('_hand') && !k.endsWith('_short')) far = Math.max(far, Math.abs(from[k] - to[k]));
    }
    // 今の値と型の値が同じ(下ろした姿から始める時)は、つながずに型のとおり動かす
    e.from = from; e.fade = any ? Math.max(this.fade, far / 180) : 0; e.ft = 0;
  }
  step(dt) {
    const out = {};
    for (const e of this.list) {
      e.t += dt; e.ft += dt;
      if (e.hold && e.t >= e.G.loop[1]) e.t -= e.G.loop[1] - e.G.loop[0];          // hold: release(名前) まで、上げたままの 1 回分を繰り返す(手を当てたまま止める)
      else if (e.more > 0 && e.t >= e.G.loop[1]) { e.t -= e.G.loop[1] - e.G.loop[0]; e.more--; }     // 予約した分だけ、上げたままの 1 回分を繰り返す
      const v = sampleGesture(e.G, e.t);
      if (!v) { e.done = true; continue; }
      const u = e.ft < e.fade ? sm(e.ft / e.fade) : 1;
      for (const k in e.own) out[k] = u < 1 && !STEP(k) ? e.from[k] + (v[k] - e.from[k]) * u : v[k];
    }
    this.list = this.list.filter((e) => !e.done);
    // 速さの上限: 関節の角度は 1 秒に rate 度まで(つなぎと型の動きが重なっても跳ばない)。手の差し替え・前腕の縮みは角度ではないので外す
    const lim = this.rate * dt;
    for (const k in out) {
      if (k.endsWith('_hand') || k.endsWith('_short') || STEP(k)) continue;
      const a = this.vals[k] ?? 0;
      if (out[k] > a + lim) out[k] = a + lim; else if (out[k] < a - lim) out[k] = a - lim;
    }
    this.vals = out;
    return this.list.length ? out : null;
  }
}

// 関節のばね: 目標の値 target を、ばね(1 秒に hz 回の速さ・しぶさ zeta)で追う。s = { x: 今の値, v: 速さ } を書き換える。
// 目標どおりに動かすと機械のように見えるので、少し遅れて・少し行き過ぎてから落ち着かせる(手首ほどゆるく = 遅れてついてくる)
export function follow(s, target, hz, zeta, dt) {
  const w = 2 * Math.PI * hz, n = Math.max(1, Math.ceil(dt * 240));
  const h = dt / n;
  for (let i = 0; i < n; i++) {
    s.v += (w * w * (target - s.x) - 2 * zeta * w * s.v) * h;       // 速さを先に直してから位置(粗いコマでも暴れにくい)
    s.x += s.v * h;
  }
  return s.x;
}
