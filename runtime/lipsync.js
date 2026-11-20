// 声 → 口パク(母音 a i u e o・開き 0〜1・無音)。ブラウザの中だけで動く。外のサービスも学習済みの重みも使わない。
//
// やり方: 声の波形(約 40 ms)を 12 kHz に落とし、LPC(線形予測)で声道の山(フォルマント F1・F2)を出して、
// 5 つの母音の「F1・F2 の置き場所」にいちばん近い物を選ぶ。開きは声の大きさ(その声のいちばん大きい所との比)。
// - 声の高さ(基本周波数)は自己相関で見て、声帯が鳴っていない所(子音・息・無音)は母音を決め直さない(前の形を保つ)
// - 母音は 1 コマごとに変えない: 確からしさをならし、しきい値を超えて、かつ今の形を最小の時間保った後だけ切り替える
// - キャラには依らない(出すのは母音の名前と開きだけ。どの絵にするかは rig.json の visemes と puppet.js が決める)
//
// 使い方(実時間・マイク):
//   const ls = new LipSync(audioContext.sampleRate);
//   analyser.fftSize = 2048; analyser.getFloatTimeDomainData(buf);
//   const r = ls.process(buf, dt);   // { vowel: 'a'|'i'|'u'|'e'|'o', open: 0〜1, silent, voiced, conf, f1, f2 }
// 使い方(音声ファイル・前もって全部解析):
//   const track = analyzeTrack(samples, sampleRate);   // samples = モノラルの Float32Array
//   const r = track.at(audio.currentTime);              // { vowel, open, silent }
//   track.frames(fps) で、動画のコマごとの表も作れる(tools/kf_lipsync.py が使う)

export const VOWELS = ['a', 'i', 'u', 'e', 'o'];

// 母音の置き場所(Hz。F1, F2)。日本語の男女の声の中間。対数の物差しで比べるので、声の高い人・低い人のずれに強い。
// macOS の日本語の声 9 人と、あいの TTS の声で確かめた値(tools/kf_lipsync.py score)
export const DEFAULTS = {
  centers: { a: [820, 1500], i: [270, 2500], u: [340, 1550], e: [520, 2300], o: [540, 960] },
  sigma: 0.2,            // 置き場所からの離れ(対数)をどれだけ許すか
  f2Weight: 1.0,
  rate: 12000,           // 解析する時の標本化周波数の目安
  order: 12,             // LPC の次数
  minHold: 0.07,         // 母音を切り替えた後、次に切り替えられるまでの最小の時間(秒)
  smooth: 0.035,         // 確からしさをならす時定数(秒)
  minConf: 0.45,         // 切り替えに要る確からしさ
  margin: 0.12,          // 今の母音より、これだけ確からしい時だけ切り替える
  voicedMin: 0.4,        // 自己相関の山がこれより高ければ「声帯が鳴っている」
  silence: 0.006,        // これより小さい音(RMS)は無音
  gate: 0.07,            // その声のいちばん大きい所との比がこれ以下なら口は閉じる
  full: 0.85,            // 比がこれ以上で開き 1
  attack: 0.025, release: 0.08,   // 開きのならし(開く時・閉じる時の時定数。秒)
  peakDecay: 8,          // いちばん大きい所の覚えが半分に戻るまでの秒
  scaleRange: [0.8, 1.45], scalePrior: 0.2,   // 声の主に合わせる倍率を探す幅と、声の高さからの目安の効かせ方
  adapt: true,           // 実時間でも声の主に合わせ続ける
  onsetOpen: 0.35,       // 無音の後、母音が決まるまでの開きの倍率
  closeAfter: 0.12,      // 無音がこれだけ続いたら、次の声は待たずに母音を決める
};

export class LipSync {
  constructor(sampleRate, opt = {}) {
    this.o = { ...DEFAULTS, ...opt };
    this.sr = sampleRate;
    this.D = Math.max(1, Math.round(sampleRate / this.o.rate));
    this.fs = sampleRate / this.D;
    this.K = 192;                                  // 包絡を見る点の数(0〜fs/2)
    const p = this.o.order;
    this.cos = []; this.sin = [];
    for (let k = 0; k < this.K; k++) {
      const w = Math.PI * k / this.K, c = new Float32Array(p + 1), s = new Float32Array(p + 1);
      for (let j = 0; j <= p; j++) { c[j] = Math.cos(w * j); s[j] = Math.sin(w * j); }
      this.cos.push(c); this.sin.push(s);
    }
    this.env = new Float32Array(this.K);
    this.x = new Float32Array(0); this.win = new Float32Array(0);
    this.reset();
  }

  reset() {
    this.scale = this.o.scale || 1; this.hist = []; this.sinceFit = 0; this.f0s = [];
    this.vowel = 'a'; this.open = 0; this.peak = 0.05; this.hold = 1; this.quiet = 1;
    this.p = { a: 0, i: 0, u: 0, e: 0, o: 0 };
  }

  // 1 コマ分の特徴だけ(ならし・保持なし)。{ rms, voiced, f0, f1, f2, score: {a,i,u,e,o} }
  features(buf) {
    const D = this.D, n = Math.floor(buf.length / D), o = this.o;
    if (this.x.length !== n) {
      this.x = new Float32Array(n); this.y = new Float32Array(n); this.win = new Float32Array(n);
      for (let i = 0; i < n; i++) this.win[i] = 0.54 - 0.46 * Math.cos(2 * Math.PI * i / (n - 1));
    }
    const x = this.x, y = this.y;
    let sq = 0;
    for (let i = 0; i < n; i++) {
      let s = 0;
      for (let j = 0; j < D; j++) s += buf[i * D + j];
      x[i] = s / D; sq += x[i] * x[i];
    }
    const rms = Math.sqrt(sq / n);
    const out = { rms, voiced: false, f0: 0, f1: 0, f2: 0, score: null };
    if (rms < o.silence) return out;

    // 声帯が鳴っているか: 自己相関の山(70〜500 Hz)
    const lo = Math.floor(this.fs / 500), hi = Math.min(n >> 1, Math.ceil(this.fs / 70));
    let best = 0, bestLag = 0;
    for (let lag = lo; lag <= hi; lag++) {
      let a = 0, e1 = 0, e2 = 0;
      for (let i = 0; i + lag < n; i++) { a += x[i] * x[i + lag]; e1 += x[i] * x[i]; e2 += x[i + lag] * x[i + lag]; }
      const r = a / Math.sqrt(e1 * e2 + 1e-12);
      if (r > best) { best = r; bestLag = lag; }
    }
    out.periodicity = best;
    out.voiced = best >= o.voicedMin;
    out.f0 = bestLag ? this.fs / bestLag : 0;
    if (!out.voiced) return out;

    // LPC: 高い方を持ち上げ → 窓 → 自己相関 → レビンソン
    const p = o.order, w = this.win;
    y[0] = x[0] * w[0];
    for (let i = 1; i < n; i++) y[i] = (x[i] - 0.95 * x[i - 1]) * w[i];
    const R = new Float64Array(p + 1);
    for (let k = 0; k <= p; k++) { let s = 0; for (let i = k; i < n; i++) s += y[i] * y[i - k]; R[k] = s; }
    R[0] *= 1.0001;
    const a = new Float64Array(p + 1), t = new Float64Array(p + 1);
    a[0] = 1;
    let E = R[0];
    for (let i = 1; i <= p; i++) {
      let acc = R[i];
      for (let j = 1; j < i; j++) acc += a[j] * R[i - j];
      const k = -acc / E;
      for (let j = 1; j < i; j++) t[j] = a[j] + k * a[i - j];
      for (let j = 1; j < i; j++) a[j] = t[j];
      a[i] = k; E *= 1 - k * k;
      if (!(E > 0)) return out;
    }
    const env = this.env, K = this.K;
    for (let k = 0; k < K; k++) {
      let re = 0, im = 0; const c = this.cos[k], s = this.sin[k];
      for (let j = 0; j <= p; j++) { re += a[j] * c[j]; im -= a[j] * s[j]; }
      env[k] = -Math.log(re * re + im * im);
    }
    // 山を拾う(200〜4000 Hz)。放物線で細かく
    const hz = this.fs / 2 / K, peaks = [];
    for (let k = Math.max(1, Math.floor(180 / hz)); k < K - 1 && k * hz < 5000; k++) {
      if (env[k] > env[k - 1] && env[k] >= env[k + 1]) {
        const d = (env[k - 1] - env[k + 1]) / (2 * (env[k - 1] - 2 * env[k] + env[k + 1]) || 1);
        peaks.push([(k + d) * hz, env[k]]);
      }
    }
    out.peaks = peaks;
    if (!peaks.length) return out;
    out.score = this.scoreOf(peaks);
    out.f1 = out.score.f1; out.f2 = out.score.f2;
    return out;
  }

  // 山の並びから、母音ごとの確からしさ。山が 1 つにくっついた時(お・う)と、F1 が弱くて拾えない時(い)も見る
  scoreOf(peaks, scale = this.scale) {
    const o = this.o, cands = [], ls = Math.log(scale);
    const P = peaks.filter((q) => q[0] < 3600 * Math.max(1, scale));
    for (let i = 0; i < P.length && i < 2; i++) {
      if (P[i][0] > 1300 * scale) break;
      const next = i + 1 < P.length ? P[i + 1][0] : 0;
      if (next) cands.push([P[i][0], next, 1]);
      if (!next || next > 3000 * scale) cands.push([P[i][0], P[i][0] * 1.8, 0.8]);   // 次の山が遠い = F1 と F2 がくっついて 1 山になった(お・う)
    }
    if (!cands.length && P.length) cands.push([300 * scale, P[0][0], 0.8]);   // 低い山が無い(F1 が弱い)
    const sc = { a: 0, i: 0, u: 0, e: 0, o: 0, f1: 0, f2: 0 };
    let top = -1;
    for (const [f1, f2, wgt] of cands) {
      for (const v of VOWELS) {
        const c = o.centers[v], d1 = Math.log(f1 / c[0]) - ls, d2 = (Math.log(f2 / c[1]) - ls) * o.f2Weight;
        const s = wgt * Math.exp(-(d1 * d1 + d2 * d2) / (2 * o.sigma * o.sigma));
        if (s > sc[v]) sc[v] = s;
        if (s > top) { top = s; sc.f1 = f1; sc.f2 = f2; }
      }
    }
    const sum = sc.a + sc.i + sc.u + sc.e + sc.o;
    sc.fit = top;                                    // いちばん近い母音への近さ(0〜1)
    if (sum > 1e-9) for (const v of VOWELS) sc[v] /= sum;
    return sc;
  }

  // 声の主に合わせる: 声道の長さの違い(子供・アニメ声は山が全体に高く、低い声は低い)を 1 つの倍率で吸収する。
  // 倍率を振って、拾った山が 5 つの母音の置き場所にいちばんよく乗る所を選ぶ(声の高さからの目安も少し効かせる)
  fitScale(peaksList, f0) {
    const o = this.o, prior = Math.min(1.3, Math.max(0.9, 1 + 0.25 * Math.log2((f0 || 200) / 200)));
    let best = 1, bestS = -1;
    for (let a = o.scaleRange[0]; a <= o.scaleRange[1] + 1e-9; a += 0.025) {
      let sum = 0;
      for (const p of peaksList) sum += this.scoreOf(p, a).fit;
      const d = (a - prior) / o.scalePrior;
      sum *= Math.exp(-d * d / 2);
      if (sum > bestS) { bestS = sum; best = a; }
    }
    return best;
  }

  // 実時間の 1 コマ。buf = 最新の波形(AnalyserNode.getFloatTimeDomainData。fftSize 2048 が目安)、dt = 前のコマからの秒
  process(buf, dt) {
    const o = this.o, f = this.features(buf);
    // 開き: その声のいちばん大きい所との比
    this.peak = Math.max(f.rms, this.peak * Math.pow(0.5, dt / o.peakDecay), 0.02);
    const level = f.rms / this.peak;
    const silent = f.rms < o.silence || level < o.gate;
    let target = silent ? 0 : Math.min(1, Math.max(0, (level - o.gate) / (o.full - o.gate)));
    // 無音の後、母音が決まる前の子音(か・さ・た…)の間は、前の母音の形で大きく開けない
    if (this.quiet >= o.closeAfter && !(f.voiced && f.score)) target *= o.onsetOpen;
    this.open += (target - this.open) * (1 - Math.exp(-dt / (target > this.open ? o.attack : o.release)));
    this.hold += dt;
    if (silent) this.quiet += dt;
    let conf = 0;
    if (o.adapt && !silent && f.voiced && f.peaks?.length && level > 0.25) {
      this.hist.push(f.peaks); this.f0s.push(f.f0);
      if (this.hist.length > 240) { this.hist.shift(); this.f0s.shift(); }
      this.sinceFit += dt;
      if (this.sinceFit >= 0.4 && this.hist.length >= 20) {
        this.sinceFit = 0;
        const f0 = this.f0s.slice().sort((a, b) => a - b)[this.f0s.length >> 1];
        this.scale += (this.fitScale(this.hist, f0) - this.scale) * 0.5;
        f.score = this.scoreOf(f.peaks);
      }
    }
    if (!silent && f.voiced && f.score && f.score.fit > 0.05) {
      const fresh = this.quiet >= o.closeAfter;     // 無音の後の最初の声は、ならさずにそのまま使う
      this.quiet = 0;
      const k = fresh ? 1 : 1 - Math.exp(-dt / o.smooth);
      let bestV = this.vowel, bestP = -1;
      for (const v of VOWELS) {
        this.p[v] += (f.score[v] - this.p[v]) * k;
        if (this.p[v] > bestP) { bestP = this.p[v]; bestV = v; }
      }
      conf = bestP;
      if (bestV !== this.vowel && (fresh || (this.hold >= o.minHold && bestP >= o.minConf && bestP - this.p[this.vowel] >= o.margin))) {
        this.vowel = bestV; this.hold = 0;
      }
    }
    return { vowel: this.vowel, open: this.open, scale: this.scale, silent, voiced: f.voiced, conf, f1: f.f1, f2: f.f2, f0: f.f0, rms: f.rms };
  }
}

// AnalyserNode につなぐ小物(マイク用)。tick(dt) を毎コマ呼ぶ
export function fromAnalyser(analyser, opt) {
  analyser.fftSize = 2048;
  analyser.smoothingTimeConstant = 0;
  const buf = new Float32Array(analyser.fftSize), ls = new LipSync(analyser.context.sampleRate, opt);
  return { lipsync: ls, tick(dt) { analyser.getFloatTimeDomainData(buf); return ls.process(buf, dt); } };
}

// 音声ファイルを前もって全部解析する(実時間ではないので、先も見て決められる)。
// - 10 ms ごとに特徴 → 確からしさを前後 ±smooth 秒でならす → 短すぎる区間(minSeg 秒未満)は隣に吸わせる
// - 口は声より少し早く動かす(lead 秒。人の口は音より先に形を作る)
// 返す物: { duration, step, vowel[], open[], silent[], at(t), frames(fps) }
export function analyzeTrack(samples, sampleRate, opt = {}) {
  const o = { step: 0.01, window: 0.043, smoothTrack: 0.03, minSeg: 0.06, lead: 0.03, openAttack: 0.02, openRelease: 0.06, ...DEFAULTS, ...opt };
  const ls = new LipSync(sampleRate, o);
  const W = Math.round(o.window * sampleRate), hop = o.step * sampleRate;
  const n = Math.max(1, Math.ceil(samples.length / hop));
  const buf = new Float32Array(W);
  const rms = new Float32Array(n), ok = new Uint8Array(n), sc = VOWELS.map(() => new Float32Array(n));
  const pk = new Array(n), f0s = [];
  for (let i = 0; i < n; i++) {
    // i 番目のコマ = 時刻 i*step を真ん中にした窓
    const c = Math.round(i * hop), s0 = c - (W >> 1);
    for (let j = 0; j < W; j++) { const k = s0 + j; buf[j] = k >= 0 && k < samples.length ? samples[k] : 0; }
    const f = ls.features(buf);
    rms[i] = f.rms;
    if (f.voiced && f.peaks?.length) { pk[i] = f.peaks; f0s.push(f.f0); }
  }
  // 声の主に合わせる倍率を、曲全体の声の大きい所から決める
  const loud = Float32Array.from(rms).sort()[Math.floor(n * 0.95)] || 0;
  const strong = pk.filter((p, i) => p && rms[i] > loud * 0.25);
  if (o.scale) ls.scale = o.scale;
  else if (strong.length >= 10) ls.scale = ls.fitScale(strong, f0s.sort((a, b) => a - b)[f0s.length >> 1]);
  for (let i = 0; i < n; i++) {
    if (!pk[i]) continue;
    const s = ls.scoreOf(pk[i]);
    if (s.fit > 0.05) { ok[i] = 1; VOWELS.forEach((v, q) => { sc[q][i] = s[v]; }); }
  }
  // 大きさ: 曲全体のいちばん大きい所(上位 5% の所)との比
  const sorted = Float32Array.from(rms).sort(), peak = Math.max(0.02, sorted[Math.floor(n * 0.95)] || 0);
  const silent = new Uint8Array(n), target = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const level = rms[i] / peak;
    silent[i] = rms[i] < o.silence || level < o.gate ? 1 : 0;
    target[i] = silent[i] ? 0 : Math.min(1, Math.max(0, (level - o.gate) / (o.full - o.gate)));
  }
  // 確からしさを前後でならして、コマごとの母音(声帯が鳴っていない所は -1)
  const r = Math.max(1, Math.round(o.smoothTrack / o.step)), lab = new Int8Array(n).fill(-1);
  for (let i = 0; i < n; i++) {
    if (!ok[i] || silent[i]) continue;
    let best = -1, bv = -1;
    for (let q = 0; q < 5; q++) {
      let s = 0;
      for (let j = Math.max(0, i - r); j <= Math.min(n - 1, i + r); j++) if (ok[j]) s += sc[q][j] * (1 - Math.abs(j - i) / (r + 1));
      if (s > best) { best = s; bv = q; }
    }
    lab[i] = bv;
  }
  // 決まっていない所(子音・息)は、声の区間の中なら前の形を保つ。無音の後の頭は次の母音を先取りする
  let last = -1;
  for (let i = 0; i < n; i++) { if (lab[i] >= 0) last = lab[i]; else if (!silent[i] && last >= 0) lab[i] = last; if (silent[i]) last = -1; }
  for (let i = n - 2; i >= 0; i--) if (lab[i] < 0 && lab[i + 1] >= 0) lab[i] = lab[i + 1];
  for (let i = 1; i < n; i++) if (lab[i] < 0) lab[i] = lab[i - 1];
  if (lab[0] < 0) lab.fill(0);
  // 短すぎる区間を、長い方の隣に吸わせる
  const minN = Math.max(1, Math.round(o.minSeg / o.step));
  for (let pass = 0; pass < 3; pass++) {
    let i = 0;
    while (i < n) {
      let j = i; while (j < n && lab[j] === lab[i]) j++;
      if (j - i < minN && (i > 0 || j < n)) {
        let pl = 0, nl = 0;
        if (i > 0) { let k = i - 1; while (k >= 0 && lab[k] === lab[i - 1]) { k--; pl++; } }
        if (j < n) { let k = j; while (k < n && lab[k] === lab[j]) { k++; nl++; } }
        const to = pl >= nl ? lab[i - 1] : lab[j];
        for (let k = i; k < j; k++) lab[k] = to;
      }
      i = j;
    }
  }
  // 開きをならす(前から)。その後 lead 秒だけ早める
  const open = new Float32Array(n);
  let cur = 0;
  for (let i = 0; i < n; i++) { cur += (target[i] - cur) * (1 - Math.exp(-o.step / (target[i] > cur ? o.openAttack : o.openRelease))); open[i] = cur; }
  const L = Math.round(o.lead / o.step);
  const track = {
    duration: samples.length / sampleRate, step: o.step, lead: o.lead, scale: ls.scale,
    vowel: Array.from(lab, (q) => VOWELS[q]), open, silent,
    at(t) {
      const i = Math.min(n - 1, Math.max(0, Math.round(t / o.step) + L));
      return { vowel: VOWELS[lab[i]], open: open[i], silent: !!silent[i] };
    },
    // 動画のコマごと(コマ k は時刻 k/fps)
    frames(fps) {
      const m = Math.ceil(track.duration * fps), out = [];
      for (let k = 0; k < m; k++) { const a = track.at(k / fps); out.push({ t: k / fps, vowel: a.vowel, open: +a.open.toFixed(3), silent: a.silent }); }
      return out;
    },
  };
  return track;
}
