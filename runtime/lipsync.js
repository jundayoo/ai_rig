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
// - 口は拍(モーラ)ごとに開け閉めする: 声の大きさの谷・無声の子音ですぼめ、開きの大きさは母音ごと(あ 大・え お 中・い う 小)
// 使い方(音声ファイル・前もって全部解析):
//   const track = analyzeTrack(samples, sampleRate, { text: '読みがな' });   // samples = モノラルの Float32Array。text は無くてもよい
//   読みがながあると強制アラインメント(かなの並びを音声に割り当てる。ま・ば・ぱ行と っ で口を閉じる)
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
  attack: 0.015, release: 0.03,   // 開きのならし(開く時・閉じる時の時定数。秒。拍ごとの開け閉めが残る速さ)
  vowelOpen: { a: 1, i: 0.6, u: 0.55, e: 0.75, o: 0.8 },   // 母音ごとの開きの大きさ(あ 大・え お 中・い う 小)
  dip: [0.35, 0.8], dipFloor: 0.1, dipHalf: 0.06,   // 大きさの谷(拍の区切り)ですぼめる: 山との比の幅・いちばんすぼめた時の倍率・山を忘れる速さ(秒)
  unvoicedOpen: 0.5,     // 声帯が鳴っていない子音の間の開きの倍率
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
    this.fast = 0; this.vowel = 'a'; this.open = 0; this.peak = 0.05; this.hold = 1; this.quiet = 1;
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
    // 包絡の形(200〜4500 Hz を 14 の帯に。平均を引く): 読みがなで割り当てた後、その声の母音の形を覚えるのに使う
    const B = 14, bands = new Float32Array(B), mel = (f) => 2595 * Math.log10(1 + f / 700), m0 = mel(200), m1 = mel(4500);
    let mean = 0;
    for (let b = 0; b < B; b++) {
      const f0b = 700 * (10 ** ((m0 + (m1 - m0) * b / B) / 2595) - 1), f1b = 700 * (10 ** ((m0 + (m1 - m0) * (b + 1) / B) / 2595) - 1);
      const k0 = Math.max(1, Math.round(f0b / hz)), k1 = Math.min(K - 1, Math.max(k0 + 1, Math.round(f1b / hz)));
      let a = 0; for (let k = k0; k < k1; k++) a += env[k];
      bands[b] = a / (k1 - k0); mean += bands[b] / B;
    }
    for (let b = 0; b < B; b++) bands[b] -= mean;
    out.bands = bands;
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
    // 拍ごとに開け閉めする: 直前の山(速く忘れる)に対して声が小さくなった所 = 拍の区切りで、すぼめる。声帯が鳴っていない子音でもすぼめる
    this.fast = Math.max(f.rms, (this.fast || 0) * Math.pow(0.5, dt / o.dipHalf));
    const dipF = Math.min(1, Math.max(0, (f.rms / (this.fast || 1) - o.dip[0]) / (o.dip[1] - o.dip[0])));
    target *= (o.dipFloor + (1 - o.dipFloor) * dipF) * (f.voiced ? 1 : o.unvoicedOpen) * o.vowelOpen[this.vowel];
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

// ---- 音声ファイルを前もって全部解析する(実時間ではないので、先も見て決められる) ----
// analyzeTrack(samples, sampleRate, { text }) → { duration, step, vowel[], open[], silent[], segments, at(t), frames(fps) }
// - text(読みがな)がある時 = 強制アラインメント: かな → 拍(モーラ)の並び → 並びの順番を守ったまま、音声のどこからどこまでが
//   どの拍かを割り当てる(母音を当てる問題が「どこで切り替わるか」だけになる)。口の開け閉めは拍ごと(下の mouthFromSegments)
// - text が無い時: コマごとの母音の確からしさをならして決め、声の大きさの谷(拍の区切り)で口をすぼめる
// - どちらも、口は声より少し早く動かす(lead 秒。人の口は音より先に形を作る)
const TRACK = {
  style: 'pro',                                    // 読みがなで割り当てた時の既定 = プロの型(じゅん 2026-11-21 choice_pro で「プロの型」を選んだ)。'own' で今までの形
  step: 0.01, window: 0.043, smoothTrack: 0.03, minSeg: 0.06, lead: 0.03,
  openAttack: 0.012, openRelease: 0.012,          // 開きのならし(拍ごとの開け閉めが残る速さ)
  consOpen: { none: 1, glide: 0.75, voiced: 0.4, unvoiced: 0.4, lip: 0 },   // 子音の間の開き(次の母音の開きに掛ける)。ま・ば・ぱ行は閉じる
  nasalOpen: 0.35,                                 // ん(次が ま・ば・ぱ行なら 0 = 閉じる)
  alignAdapt: 2, alignAdaptMin: 6,                 // 割り当てた結果からその声の母音の形を覚えて割り当て直す回数・覚えるのに要るコマ数
  alignFloor: 0.15, alignDip: 1.2,                 // 割り当て: 母音の確からしさの外れをどこまで許すか・大きさの谷(子音)と山(母音)をどれだけ信じるか
  innerSil: 0.15,                                  // 言葉の途中の、これより短い無音は息つぎではなく子音の閉じとして扱う
  consMin: 0.04,                                   // 子音ですぼめる最低の秒
  lipMin: 0.07,                                    // 閉じる子音は、最低この秒だけ閉じる(動画の 1 コマに写るように)
};

// やわらかさの段(読みがなで割り当てた時だけ効く。時刻の割り当ては変えない): 0 = 今まで / 1 = やわらか / 2 = もっとやわらか
// cons = ま・ば・ぱ行以外の子音のすぼめ(次の母音の何割まで) / glide = や・わ行 / short = これより短い拍(秒)は子音ですぼめず前とつなぐ
// even = 母音ごとの開きの差をならす割合 / sigma = 開きの山をなだらかにする幅(秒。前後対称なので時刻はずれない)
// rampClose・rampOpen = 閉じる所(ま・ば・ぱ行・その前の ん・っ)へ向かって閉じていく秒・閉じた後に開いていく秒(閉じる方をゆっくり)
export const SOFT = [
  null,
  { cons: 0.7, glide: 0.9, short: 0.08, even: 0.3, sigma: 0.022, rampClose: 0.06, rampOpen: 0.045 },
  { cons: 0.85, glide: 1, short: 0.1, even: 0.5, sigma: 0.035, rampClose: 0.085, rampOpen: 0.06 },
];

// プロの型(opt.style = 'pro'。読みがなで割り当てた時だけ効く。時刻の割り当ては変えない。既定 = TRACK.style):
// 日本のリミテッドアニメの口パクの型 = 口の絵は少ない枚数(とじ・中あき・あき)を、1 枚を 2〜3 コマ(24 fps。約 0.08〜0.125 秒)は保って入れ替える。
// 語の途中は子音ごとにすぼめず大まかな開閉だけ、文の終わりは音より 2〜3 コマ遅れて閉じる(最後が閉じる音なら遅らせない)。ま・ば・ぱ行は必ず閉じる
// pose = 母音 → [出す母音の名前, 開き](= 口の絵 1 枚)。あ = あき / い・え = 中あき(母音 a を開き 0.5 = 半開きの絵)/ う・お = まる(o の絵)の 3 枚 + とじ = 4 段。
//   い・え を 1 枚にするのは絵がほぼ同じ大きさだから(あいの口の穴: 半開き 36×18・い 44×15 px)。う・お(19×18 px)は幅が半分で見分けがつくので残す
// nasalAs = ん の時の形(前の母音の小さい方の絵)/ hold = 1 枚の最短の保持(秒)/ lipMin = 閉じる音の最低の秒 / endDelay = 文の終わりで閉じるのを遅らせる秒 / endShut = 息つぎの間に必ず閉じておく秒
export const PRO = {
  pose: { a: ['a', 0.9], i: ['a', 0.5], e: ['a', 0.5], u: ['o', 0.7], o: ['o', 0.7] },
  nasalAs: { a: 'i', i: 'i', e: 'i', u: 'u', o: 'u' },
  hold: 0.1, lipMin: 0.08, endDelay: 0.1, endShut: 0.06,
};

// info = 割り当てた区間(alignMorae の中の形)→ コマごとの口の絵(lab = 母音・target = 開き・keep = 閉じる音のコマ)
function proMouth(info, n, o) {
  const P = { ...PRO, ...(o.pro || {}) }, N = (sec) => Math.max(1, Math.round(sec / o.step));
  const poses = [], SHUT = -1;
  const id = ([v, op]) => { let k = poses.findIndex((q) => q[0] === v && q[1] === op); if (k < 0) k = poses.push([v, op]) - 1; return k; };
  const s = new Int16Array(n).fill(SHUT), keep = new Uint8Array(n), pause = new Uint8Array(n);
  let prev = SHUT, prevV = null;
  info.forEach((g, i) => {
    const nx = info[i + 1], lipNext = nx && nx.type === 'C' && nx.c === 'lip';
    const nxt = info.slice(i + 1).find((x) => x.type === 'V' || (x.type === 'SIL' && !x.inner)), nv = nxt && nxt.type === 'V' ? nxt.v : null;
    let q = SHUT, shut = false;
    if (g.type === 'V') { q = id(P.pose[g.v]); prevV = g.v; }
    else if (g.type === 'C') { if (g.c === 'lip') shut = true; else q = nv ? id(P.pose[nv]) : prev; }   // 子音ではすぼめない(次の母音の形を先に作る)。ま・ば・ぱ行だけ閉じる
    else if (g.type === 'Q') shut = true;
    else if (g.type === 'N') { if (lipNext) shut = true; else q = id(P.pose[P.nasalAs[prevV || nv || 'a']]); }
    else if (g.inner) { if (lipNext) shut = true; else q = prev; }                                       // 言葉の途中の短い無音は前の形のまま
    for (let k = g.a; k < g.b; k++) { s[k] = q; keep[k] = shut ? 1 : 0; pause[k] = g.type === 'SIL' && !g.inner ? 1 : 0; }
    if (shut) for (let k = Math.max(0, g.b - N(P.lipMin)); k < g.a; k++) { s[k] = SHUT; keep[k] = 1; pause[k] = 0; }   // 閉じる音は最低 lipMin 秒(前の形の終わりを削る)
    prev = q;
  });
  // 1 枚の最短の保持: hold より短い絵は、隣の長い方の絵に吸わせる(閉じる音と息つぎの閉じは消さない)
  const hold = N(P.hold);
  for (let pass = 0; pass < 20; pass++) {
    let changed = false;
    for (let a = 0; a < n;) {
      let b = a; while (b < n && s[b] === s[a] && keep[b] === keep[a]) b++;
      if (s[a] !== SHUT && b - a < hold) {
        let pl = 0, nl = 0;
        if (a > 0 && s[a - 1] !== SHUT) { let k = a - 1; while (k >= 0 && s[k] === s[a - 1]) { k--; pl++; } }
        if (b < n && s[b] !== SHUT) { let k = b; while (k < n && s[k] === s[b]) { k++; nl++; } }
        if (pl || nl) { const to = pl >= nl ? s[a - 1] : s[b]; for (let k = a; k < b; k++) s[k] = to; changed = true; }
      }
      a = b;
    }
    if (!changed) break;
  }
  // 文の終わり: 息つぎの頭 endDelay 秒は前の絵のまま(音より遅れて閉じる)。前が閉じる音なら遅らせない。息つぎの中に endShut 秒は閉じを残す
  for (let a = 0; a < n;) {
    let b = a; while (b < n && pause[b] === pause[a]) b++;
    if (pause[a] && a > 0 && s[a - 1] !== SHUT) { const ext = Math.min(N(P.endDelay), b - a - N(P.endShut)); for (let k = a; k < a + ext; k++) s[k] = s[a - 1]; }
    a = b;
  }
  // 閉じているコマの母音は、次に開く絵(先に形を作る)。無ければ前の絵
  const lab = new Int8Array(n).fill(-1), target = new Float32Array(n);
  for (let k = 0; k < n; k++) if (s[k] !== SHUT) { lab[k] = VOWELS.indexOf(poses[s[k]][0]); target[k] = poses[s[k]][1]; }
  for (let k = n - 2; k >= 0; k--) if (lab[k] < 0) lab[k] = lab[k + 1];
  for (let k = 1; k < n; k++) if (lab[k] < 0) lab[k] = lab[k - 1];
  if (lab[0] < 0) lab.fill(0);
  return { lab, target, keep };
}

// コマごとの特徴(10 ms ごと): 大きさ・無音・声帯・母音の確からしさ・大きさの谷
function trackFeatures(samples, sampleRate, o) {
  const ls = new LipSync(sampleRate, o);
  const W = Math.round(o.window * sampleRate), hop = o.step * sampleRate;
  const n = Math.max(1, Math.ceil(samples.length / hop));
  const buf = new Float32Array(W);
  const rms = new Float32Array(n), ok = new Uint8Array(n), vo = new Uint8Array(n), sc = VOWELS.map(() => new Float32Array(n));
  const pk = new Array(n), f0s = [], bands = new Array(n);
  for (let i = 0; i < n; i++) {
    // i 番目のコマ = 時刻 i*step を真ん中にした窓
    const c = Math.round(i * hop), s0 = c - (W >> 1);
    for (let j = 0; j < W; j++) { const k = s0 + j; buf[j] = k >= 0 && k < samples.length ? samples[k] : 0; }
    const f = ls.features(buf);
    rms[i] = f.rms;
    if (f.voiced && f.peaks?.length) { pk[i] = f.peaks; vo[i] = 1; f0s.push(f.f0); bands[i] = f.bands; }
  }
  // 声の主に合わせる倍率を、曲全体の声の大きい所から決める
  const peak = Math.max(0.02, Float32Array.from(rms).sort()[Math.floor(n * 0.95)] || 0);
  const strong = pk.filter((p, i) => p && rms[i] > peak * 0.25);
  if (o.scale) ls.scale = o.scale;
  else if (strong.length >= 10) ls.scale = ls.fitScale(strong, f0s.sort((a, b) => a - b)[f0s.length >> 1]);
  for (let i = 0; i < n; i++) {
    if (!pk[i]) continue;
    const s = ls.scoreOf(pk[i]);
    if (s.fit > 0.05) { ok[i] = 1; VOWELS.forEach((v, q) => { sc[q][i] = s[v]; }); }
  }
  // 大きさ: 曲全体のいちばん大きい所(上位 5% の所)との比。谷: 前後 0.1 秒の山の低い方との比(1 = 山・小さい = 谷)
  const level = new Float32Array(n), silent = new Uint8Array(n), depth = new Float32Array(n), env = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    level[i] = rms[i] / peak;
    silent[i] = rms[i] < o.silence || level[i] < o.gate ? 1 : 0;
    env[i] = (rms[Math.max(0, i - 1)] + 2 * rms[i] + rms[Math.min(n - 1, i + 1)]) / 4;
  }
  const R = Math.round(0.1 / o.step);
  for (let i = 0; i < n; i++) {
    let l = 0, r = 0;
    for (let j = Math.max(0, i - R); j <= i; j++) if (env[j] > l) l = env[j];
    for (let j = i; j <= Math.min(n - 1, i + R); j++) if (env[j] > r) r = env[j];
    depth[i] = env[i] / (Math.min(l, r) || 1);
  }
  return { ls, n, rms, level, silent, ok, vo, sc, depth, bands };
}

// 開きの目標(コマごと)をならして、表の形にする
function makeTrack(samples, sampleRate, o, F, lab, target, segments, shut) {
  const n = F.n, open = new Float32Array(n), S = segments && shut ? SOFT[o.soft || 0] : null;
  if (S) {
    // やわらか: 開きの目標を前後対称になだらかにして(時刻はずれない)、閉じる所だけは別に、ゆっくり閉じて少し速く開く形を掛ける(必ず閉じる)
    const r = Math.ceil(3 * S.sigma / o.step), w = [];
    for (let j = -r; j <= r; j++) w.push(Math.exp(-0.5 * (j * o.step / S.sigma) ** 2));
    for (let i = 0; i < n; i++) {
      let a = 0, b = 0;
      for (let j = -r; j <= r; j++) { const k = i + j; if (k >= 0 && k < n) { a += w[j + r] * target[k]; b += w[j + r]; } }
      open[i] = a / b;
    }
    const ahead = new Float32Array(n).fill(1e9), behind = new Float32Array(n).fill(1e9);
    for (let i = n - 1, d = 1e9; i >= 0; i--) { d = shut[i] ? 0 : d + 1; ahead[i] = d; }
    for (let i = 0, d = 1e9; i < n; i++) { d = shut[i] ? 0 : d + 1; behind[i] = d; }
    const ss = (x) => (x >= 1 ? 1 : x <= 0 ? 0 : x * x * (3 - 2 * x));
    for (let i = 0; i < n; i++) open[i] *= Math.min(ss(ahead[i] * o.step / S.rampClose), ss(behind[i] * o.step / S.rampOpen));
  } else if (segments && shut && o.style === 'pro') {
    open.set(target);                              // プロの型: 絵を保って入れ替える(ここではならさない。途中の形はパペットの visemes.smooth が作る)
  } else {
    let cur = 0;
    for (let i = 0; i < n; i++) { cur += (target[i] - cur) * (1 - Math.exp(-o.step / (target[i] > cur ? o.openAttack : o.openRelease))); open[i] = cur; }
  }
  const L = Math.round(o.lead / o.step);
  const track = {
    duration: samples.length / sampleRate, step: o.step, lead: o.lead, scale: F.ls.scale, aligned: !!segments, segments: segments || null,
    vowel: Array.from(lab, (q) => VOWELS[q]), open, silent: F.silent, level: F.level,
    at(t) {
      const i = Math.min(n - 1, Math.max(0, Math.round(t / o.step) + L));
      return { vowel: VOWELS[lab[i]], open: open[i], silent: !!F.silent[i] };
    },
    // 動画のコマごと(コマ k は時刻 k/fps)
    frames(fps) {
      const m = Math.ceil(track.duration * fps), out = [];
      for (let k = 0; k < m; k++) { const a = track.at(k / fps); out.push({ t: +(k / fps).toFixed(4), vowel: a.vowel, open: +a.open.toFixed(3), silent: a.silent }); }
      return out;
    },
  };
  return track;
}

export function analyzeTrack(samples, sampleRate, opt = {}) {
  const o = { ...TRACK, ...DEFAULTS, ...opt };
  const F = trackFeatures(samples, sampleRate, o);
  if (o.text) {
    const al = alignMorae(F, kanaToMorae(o.text), o);
    if (al) return makeTrack(samples, sampleRate, o, F, al.lab, al.target, al.segments, al.shut);
  }
  const { n, ok, sc, silent, level, depth, vo } = F;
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
  // 開き: 声の大きさ × 母音ごとの大きさ。大きさの谷(拍の区切り)と、声帯が鳴っていない子音ではすぼめる
  const target = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    if (silent[i]) continue;
    let t = Math.min(1, Math.max(0, (level[i] - o.gate) / (o.full - o.gate))) * o.vowelOpen[VOWELS[lab[i]]];
    const f = Math.min(1, Math.max(0, (depth[i] - o.dip[0]) / (o.dip[1] - o.dip[0])));
    t *= o.dipFloor + (1 - o.dipFloor) * f;
    if (!vo[i]) t *= o.unvoicedOpen;
    target[i] = t;
  }
  return makeTrack(samples, sampleRate, o, F, lab, target, null);
}

// ---- 読みがな → 拍(モーラ)の並び ----
// 返す物: [{ kana, v: 'a'…'o'|null, c: 'none'|'glide'|'voiced'|'unvoiced'|'lip', kind: 'V'(ふつうの拍)|'N'(ん)|'Q'(っ), long: ー の数, pause: 前に息つぎ }]
const KANA = (() => {
  const rows = { none: 'あいうえお', glide: 'や ゆ よ', unvoiced: 'かきくけこさしすせそたちつてとはひふへほ', voiced: 'なにぬねのらりるれろがぎぐげござじずぜぞだぢづでど', lip: 'まみむめもばびぶべぼぱぴぷぺぽ' };
  const m = {};
  for (const [c, ks] of Object.entries(rows)) [...ks].forEach((k, i) => { if (k !== ' ') m[k] = [c, VOWELS[i % 5]]; });
  m['わ'] = ['glide', 'a']; m['を'] = ['none', 'o']; m['ゔ'] = ['voiced', 'u'];
  return m;
})();
const SMALL = { 'ゃ': 'a', 'ゅ': 'u', 'ょ': 'o', 'ぁ': 'a', 'ぃ': 'i', 'ぅ': 'u', 'ぇ': 'e', 'ぉ': 'o', 'ゎ': 'a' };
export function kanaToMorae(text) {
  const out = [];
  let pause = true;
  for (let ch of text) {
    const code = ch.codePointAt(0);
    if (code >= 0x30a1 && code <= 0x30f6) ch = String.fromCodePoint(code - 0x60);   // カタカナ → ひらがな
    const last = out[out.length - 1];
    if (ch === 'ー') { if (last && last.kind === 'V' && !pause) { last.long++; last.kana += ch; } continue; }
    if (SMALL[ch]) {
      if (last && last.kind === 'V' && !pause && !last.long) { last.v = SMALL[ch]; last.kana += ch; if (last.c === 'none') last.c = 'glide'; }
      else { out.push({ kana: ch, v: SMALL[ch], c: 'none', kind: 'V', long: 0, pause }); pause = false; }
      continue;
    }
    if (ch === 'ん') { out.push({ kana: ch, v: null, c: 'none', kind: 'N', long: 0, pause }); pause = false; continue; }
    if (ch === 'っ') { out.push({ kana: ch, v: null, c: 'none', kind: 'Q', long: 0, pause }); pause = false; continue; }
    const k = KANA[ch];
    if (k) { out.push({ kana: ch, v: k[1], c: k[0], kind: 'V', long: 0, pause }); pause = false; continue; }
    if (out.length) pause = true;                                                    // 記号・空白 = 息つぎができる所
  }
  return out;
}

// ---- 強制アラインメント: 拍の並びの順番を守ったまま、各コマをどの拍の子音・母音に割り当てるか(区間の長さつきの動的計画法) ----
function alignMorae(F, morae, o) {
  const { n, silent, level, vo, ok, sc, depth, bands } = F;
  if (!morae.length) return null;
  // コマごとの「らしさ」(対数): 母音 5 つ / 無音 / 無声の子音 / 有声の子音 / ん / っ。prob = コマごとの母音の確からしさ(5 つで 1)
  const E = { SIL: 5, CU: 6, CV: 7, N: 8, Q: 9 }, NE = 10;
  const pre = Array.from({ length: NE }, () => new Float64Array(n + 1));
  const fill = (prob) => {
    for (let i = 0; i < n; i++) {
      const e = new Array(NE);
      for (let q = 0; q < 5; q++) e[q] = silent[i] ? -6 : vo[i] ? (prob[q][i] >= 0 ? Math.log(o.alignFloor + prob[q][i]) : -1.2) + o.alignDip * (depth[i] - 0.7) : -3;
      e[E.SIL] = silent[i] ? 0.3 : -2 - 4 * level[i];
      e[E.CU] = silent[i] ? -0.3 : vo[i] ? -2.5 : 0.3;
      e[E.CV] = silent[i] ? -0.5 : vo[i] ? -1.4 + 2 * o.alignDip * (1 - depth[i]) : -0.3;
      e[E.N] = silent[i] ? -1.5 : vo[i] ? -0.9 + 0.5 * o.alignDip * (1 - depth[i]) : -2;
      e[E.Q] = silent[i] ? 0.3 : vo[i] ? -3 : -0.3;
      for (let q = 0; q < NE; q++) pre[q][i + 1] = pre[q][i] + e[q];
    }
  };
  // 状態の並び: (無音)子音 母音 (無音)子音 母音 … (無音)。無音は飛ばせる
  let speech = 0;
  for (let i = 0; i < n; i++) speech += silent[i] ? 0 : 1;
  const units = morae.reduce((a, m) => a + 1 + m.long, 0), mbar = Math.max(4, speech / units);   // 1 拍の平均の長さ(コマ)
  const st = [];
  const sil = (min) => st.push({ t: 'SIL', e: E.SIL, min, max: 40, mu: 0, opt: true });
  morae.forEach((m, k) => {
    sil(m.pause ? 3 : 8);
    if (m.kind === 'N') st.push({ t: 'N', e: E.N, min: 2, max: 40, mu: mbar, k });
    else if (m.kind === 'Q') st.push({ t: 'Q', e: E.Q, min: 2, max: 40, mu: mbar, k });
    else {
      const hasC = m.c !== 'none';
      if (hasC) st.push({ t: 'C', e: m.c === 'unvoiced' || m.kana[0] === 'ぱ' || 'ぴぷぺぽ'.includes(m.kana[0]) ? E.CU : E.CV, min: 1, max: 25, mu: Math.max(1.5, (m.c === 'glide' ? 0.25 : 0.35) * mbar), k });
      st.push({ t: 'V', e: VOWELS.indexOf(m.v), min: 2, max: 30 + 30 * m.long, mu: (hasC ? 0.65 : 1) * mbar + m.long * mbar, k });
    }
  });
  sil(3);
  const K = st.length, NEG = -1e18;
  const solve = () => {
  const dp = Array.from({ length: K }, () => new Float64Array(n + 1).fill(NEG));
  const bd = Array.from({ length: K }, () => new Int16Array(n + 1));       // その区間の長さ
  const bp = Array.from({ length: K }, () => new Int16Array(n + 1).fill(-2));   // 前の状態(-1 = 最初)
  const durLp = (s, d) => { if (!s.mu) return 0; const x = Math.log(d / s.mu) / 0.5; return -0.5 * x * x; };
  for (let k = 0; k < K; k++) {
    const s = st[k], P = pre[s.e];
    for (let t = s.min; t <= n; t++) {
      let best = NEG, bD = 0, bP = -2;
      for (let d = s.min; d <= s.max && d <= t; d++) {
        const a = t - d;
        // 前に来られる状態: 1 つ前 / 1 つ前が飛ばせる無音なら 2 つ前 / 無音は自分の続き / 最初
        let pv = NEG, pk = -2;
        if (a === 0 && (k === 0 || (k === 1 && st[0].opt))) { pv = 0; pk = -1; }
        if (k > 0 && dp[k - 1][a] > pv) { pv = dp[k - 1][a]; pk = k - 1; }
        if (k > 1 && st[k - 1].opt && dp[k - 2][a] > pv) { pv = dp[k - 2][a]; pk = k - 2; }
        if (s.t === 'SIL' && dp[k][a] > pv) { pv = dp[k][a]; pk = k; }
        if (pv <= NEG / 2) continue;
        const v = pv + P[t] - P[a] + durLp(s, d);
        if (v > best) { best = v; bD = d; bP = pk; }
      }
      dp[k][t] = best; bd[k][t] = bD; bp[k][t] = bP;
    }
  }
  let k = dp[K - 1][n] >= dp[K - 2][n] ? K - 1 : K - 2;
  if (dp[k][n] <= NEG / 2) return null;                                   // 音声が短すぎて並びが入らない
  const segs = [];
  for (let t = n; t > 0 && k >= 0;) { const d = bd[k][t]; segs.push({ k, a: t - d, b: t }); const pk = bp[k][t]; t -= d; k = pk; }
  return segs.reverse();
  };
  // 1 回目: 一般の母音の置き場所(F1・F2)で割り当てる
  const base = sc.map((a, q) => Float32Array.from(a, (v, i) => (ok[i] ? v : -1)));
  fill(base);
  let segs = solve();
  if (!segs) return null;
  // 2 回目から: 割り当てた結果から「この声の あ・い・う・え・お の包絡の形」を覚えて、それで割り当て直す
  // (声が高いと F1・F2 が倍音に引っぱられて読み違えるので、その声の癖ごと覚える)
  for (let it = 0; it < o.alignAdapt; it++) {
    const B = 14, sum = VOWELS.map(() => new Float64Array(B)), cnt = [0, 0, 0, 0, 0];
    for (const g of segs) {
      const s = st[g.k];
      if (s.t !== 'V') continue;
      const trim = g.b - g.a >= 4 ? 1 : 0;
      for (let i = g.a + trim; i < g.b - trim; i++) if (bands[i]) { cnt[s.e]++; for (let b = 0; b < B; b++) sum[s.e][b] += bands[i][b]; }
    }
    let varSum = 0, varN = 0;
    for (let q = 0; q < 5; q++) if (cnt[q]) for (let b = 0; b < B; b++) sum[q][b] /= cnt[q];
    for (const g of segs) {
      const s = st[g.k];
      if (s.t !== 'V') continue;
      for (let i = g.a; i < g.b; i++) if (bands[i]) { for (let b = 0; b < B; b++) { const d = bands[i][b] - sum[s.e][b]; varSum += d * d; } varN++; }
    }
    const v2 = Math.max(1e-6, varSum / Math.max(1, varN));              // 1 コマの、形からの離れの 2 乗の平均
    const prob = VOWELS.map(() => new Float32Array(n).fill(-1));
    for (let i = 0; i < n; i++) {
      if (!bands[i]) continue;
      const p = [0, 0, 0, 0, 0]; let tot = 0;
      for (let q = 0; q < 5; q++) {
        let learned = 0;
        if (cnt[q] >= o.alignAdaptMin) { let d = 0; for (let b = 0; b < B; b++) { const x = bands[i][b] - sum[q][b]; d += x * x; } learned = Math.exp(-d / v2); }
        p[q] = cnt[q] >= o.alignAdaptMin ? 0.25 * (ok[i] ? sc[q][i] : 0.2) + 0.75 * learned : (ok[i] ? sc[q][i] : 0.2);
        tot += p[q];
      }
      for (let q = 0; q < 5; q++) prob[q][i] = p[q] / (tot || 1);
    }
    fill(prob);
    segs = solve() || segs;
  }
  // 区間 → コマごとの母音(口の形)と開きの目標
  const lab = new Int8Array(n).fill(-1), target = new Float32Array(n), segments = [];
  const meanLevel = (a, b) => { let s = 0; for (let i = a; i < b; i++) s += level[i]; return s / Math.max(1, b - a); };
  const info = segs.map(({ k: q, a, b }) => {
    const s = st[q], m = s.k === undefined ? null : morae[s.k];
    return { type: s.t, a, b, m, v: s.t === 'V' ? m.v : null, c: s.t === 'C' ? m.c : null, open: 0 };
  });
  const loud = (x) => 0.6 + 0.4 * Math.min(1, x / 0.7);
  const S = SOFT[o.soft || 0];
  const vOpen = (v) => (S ? o.vowelOpen[v] + (0.78 - o.vowelOpen[v]) * S.even : o.vowelOpen[v]);
  const cOpen = (c) => (S && (c === 'voiced' || c === 'unvoiced') ? S.cons : S && c === 'glide' ? S.glide : o.consOpen[c]);
  for (const g of info) if (g.type === 'V') g.open = vOpen(g.v) * loud(meanLevel(g.a, g.b));
  info.forEach((g, i) => {
    const nextV = info.slice(i + 1).find((x) => x.type === 'V' || x.type === 'SIL'), prevV = info.slice(0, i).reverse().find((x) => x.type === 'V' || x.type === 'SIL');
    const nv = nextV && nextV.type === 'V' ? nextV : null, pv = prevV && prevV.type === 'V' ? prevV : null;
    const nx = info[i + 1];
    if (g.type === 'C') {
      // 短い拍は、子音ですぼめずに前とつないで 1 つの山にする(やわらかの段だけ。閉じる子音は別)
      const short = S && g.c !== 'lip' && nv && (nv.b - nv.a) * o.step < S.short;
      g.open = (nv ? nv.open : 0.5) * (short ? 1 : cOpen(g.c)); g.v = nv ? nv.v : pv ? pv.v : 'a';
    }
    else if (g.type === 'N') { g.open = nx && nx.type === 'C' && nx.c === 'lip' ? 0 : o.nasalOpen * (pv ? pv.open : 0.6); g.v = pv ? pv.v : nv ? nv.v : 'u'; }
    else if (g.type === 'Q') { g.open = 0; g.v = pv ? pv.v : nv ? nv.v : 'a'; }
    else if (g.type === 'SIL') {
      // 言葉の途中の短い無音 = つまる音(か・た行など)の閉じ。息つぎではないので、子音と同じにすぼめるだけ(次が ま・ば・ぱ行なら閉じる)
      const inner = i > 0 && nx && nx.m && !nx.m.pause && (g.b - g.a) * o.step < o.innerSil;
      g.open = inner && nv && !(nx.type === 'C' && nx.c === 'lip') ? nv.open * cOpen('unvoiced') : 0;
      g.v = nv ? nv.v : pv ? pv.v : 'a'; g.inner = inner;
    }
  });
  for (const g of info) {
    const q = VOWELS.indexOf(g.v);
    for (let i = g.a; i < g.b; i++) { lab[i] = q; target[i] = g.open; }
    segments.push({ t0: +(g.a * o.step).toFixed(3), t1: +(g.b * o.step).toFixed(3), type: g.type, kana: g.m ? g.m.kana : '', vowel: g.v, cons: g.c, open: +g.open.toFixed(3), closed: g.open === 0 && g.type !== 'SIL', pause: g.type === 'SIL' && !g.inner });
  }
  // 閉じる子音(ま・ば・ぱ行・っ)は、最低 lipMin 秒は閉じる(短すぎると動画のコマに写らない): 前の区間の終わりを削る
  // ほかの子音も、すぼめる時間が consMin 秒より短ければ同じように前へ伸ばす(拍ごとの開け閉めが見えるように)
  const shutAt = new Uint8Array(n);
  for (const g of info) {
    const shut = g.type !== 'SIL' && g.open === 0, cons = g.type === 'C' || (g.type === 'SIL' && g.inner);
    if (!shut && !cons) continue;
    const minN = Math.round((shut ? o.lipMin : o.consMin) / o.step);
    for (let i = Math.max(0, g.b - minN); i < g.a; i++) target[i] = Math.min(target[i], g.open);
    if (shut) for (let i = Math.max(0, Math.min(g.a, g.b - minN)); i < g.b; i++) shutAt[i] = 1;
  }
  if (o.style === 'pro') { const p = proMouth(info, n, o); return { lab: p.lab, target: p.target, segments, shut: p.keep }; }
  return { lab, target, segments, shut: shutAt };
}
