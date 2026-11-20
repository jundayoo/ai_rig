// 声 → 口パクの「別の解析器」: 既製品 wLipSync(uLipSync のブラウザ WASM 版。MIT。runtime/vendor/wlipsync = 1.3.1 をそのまま)。
// 既定は今までどおり runtime/lipsync.js(自作)。こちらは比べる・切り替える用で、lipsync.js は 1 行も変えていない。
//
// 仕組み(製品のまま): 声を 16 kHz に落とした約 64 ms の窓 → MFCC(12 個の数)→ プロファイル(その声の あ・い・う・え・お… の MFCC の見本)と
// 比べていちばん近い音素を 1 つ選ぶ(512 サンプルごと)。音素ごとの重み(0〜1)と声の大きさを、ばね(smoothDamp 0.05)でならす。
// - 読みがなは使えない(声だけで決める)。先も見ない(実時間の作り)。プロファイルは声ごとに作る(models/ai4/wlipsync_profile.json = あいの TTS の声)
// - ここでやるのは ① 製品の wasm を、製品の AudioWorklet(dist/audio-processor.js)と同じ手順で動かす ② 製品の節(WLipSyncAudioNode)と同じ式でならす
//   ③ 重みと大きさを、あいの口(母音 1 つ + 開き 0〜1。閉じ = 開き 0)に写す(mouthOf)。①② を自前で回すのは、音声ファイルを前もって全部解析するため
//   (node でも動く。tools/kf_lipsync.py が使う)。マイクは製品の節をそのまま使える(index.html)
//
// 使い方:
//   const wasm = await fetch('runtime/vendor/wlipsync/dist/wlipsync.wasm').then((r) => r.arrayBuffer());
//   const profile = await fetch('models/ai4/wlipsync_profile.json').then((r) => r.json());
//   const track = await analyzeTrackW(samples, sampleRate, profile, wasm);   // lipsync.js の analyzeTrack と同じ形(at(t)・frames(fps))
//   const r = mouthOf(node.weights, node.volume);                            // 製品の節(マイク)の値 → { vowel, open, silent }
import { VOWELS, DEFAULTS } from './lipsync.js';

export const WLIP = {
  blockSize: 512, smoothness: 0.05, minVolume: -2.5, maxVolume: -1.5,   // 製品の既定(blockSize = 何サンプルごとに決め直すか。大きさは log10(RMS))
  // 音素の名前 → あいの口。A I U E O = その母音(開きの大きさは自作と同じ vowelOpen)、N = ん・ま行などの鼻の音(閉じる)、S = 声帯の鳴らない子音(前の母音の形のまま少しすぼめる)
  open: { A: DEFAULTS.vowelOpen.a, I: DEFAULTS.vowelOpen.i, U: DEFAULTS.vowelOpen.u, E: DEFAULTS.vowelOpen.e, O: DEFAULTS.vowelOpen.o, N: 0, S: 0.4 },
  silent: 0.02,          // ならした大きさがこれ未満は無音
  step: 0.01,            // 表の刻み(秒)
  lead: 0.1,             // 音声ファイルの時、口を声より早く引く秒 = 解析の遅れ 0.07(窓の半分 0.032 + ばね。tools/kf_lipsync.py wlip-score が測る)+ 自作と同じ先行 0.03
};

// Unity の SmoothDamp と同じ式(製品の www/utils.ts)。返すのは [値, 速さ]
function smoothDamp(cur, target, vel, smooth, dt) {
  const om = 2 / smooth, x = om * dt, ex = 1 / (1 + x + 0.48 * x * x + 0.235 * x * x * x);
  const ch = cur - target, tmp = (vel + om * ch) * dt;
  return [target + (ch + tmp) * ex, (vel - om * tmp) * ex];
}

// 重み(音素の名前 → 0〜1)と大きさ(0〜1)→ あいの口。prev = 前の母音(母音の重みが無い時はそのまま)
export function mouthOf(weights, volume, prev = 'a', o = WLIP) {
  let best = 0, vowel = prev, open = 0;
  for (const name in weights) {
    const w = weights[name], v = name[0].toLowerCase();
    open += w * (o.open[name[0]] ?? 0);
    if (VOWELS.includes(v) && w > best) { best = w; vowel = v; }
  }
  return { vowel, open: Math.min(1, volume * open), silent: volume < o.silent };
}

// 製品の wasm を 1 本の声の流れとして動かす(dist/audio-processor.js と同じ手順 + WLipSyncAudioNode と同じならし)
export class WLipSync {
  static async create(wasm, profile, sampleRate, opt = {}) {
    const memory = new WebAssembly.Memory({ initial: 4 });
    const mod = wasm instanceof WebAssembly.Module ? wasm : await WebAssembly.compile(wasm);
    const inst = await WebAssembly.instantiate(mod, { env: { memory } });
    return new WLipSync(inst.exports, memory, profile, sampleRate, opt);
  }

  constructor(ex, memory, profile, sampleRate, opt) {
    this.o = { ...WLIP, ...opt }; this.ex = ex; this.sr = sampleRate; this.names = profile.mfccs.map((m) => m.name);
    const n = profile.mfccs.length;
    const ptr = ex.load_profile(profile.targetSampleRate, profile.sampleCount, profile.melFilterBankChannels, profile.compareMethod, n, profile.mfccDataCount, profile.useStandardization ? 1 : 0);
    const raw = new Float32Array(memory.buffer, ptr, n * profile.mfccDataCount * 12);
    let i = 0;
    for (const m of profile.mfccs) for (const d of m.mfccCalibrationDataList) for (const v of d.array) raw[i++] = v;
    ex.precompute_profile();
    ex.set_input(sampleRate);
    this.size = ex.get_input_buffer_size();
    this.buf = new Float32Array(memory.buffer, ex.get_input_buffer(), this.size);
    this.vol = new Float32Array(memory.buffer, ex.get_volume_ptr(), 1);
    this.mfcc = new Float32Array(memory.buffer, ex.mfccOut.value, 12);      // 今の窓の MFCC(プロファイルを作る時に読む)
    this.pos = 0; this.since = 0; this.fed = 0;
    this.volume = 0; this.volVel = 0; this.weights = {}; this.vel = {}; this.vowel = 'a'; this.index = -1; this.rms = 0;
    for (const nm of this.names) { this.weights[nm] = 0; this.vel[nm] = 0; }
  }

  // 波形を足す。blockSize サンプルたまるごとに決め直して onBlock(秒, this) を呼ぶ
  push(samples, onBlock) {
    const o = this.o;
    for (let i = 0; i < samples.length; i++) {
      this.buf[this.pos] = samples[i]; this.pos = (this.pos + 1) % this.size; this.fed++;
      if (++this.since < o.blockSize) continue;
      this.since = 0;
      const dt = o.blockSize / this.sr;
      this.index = this.ex.execute(this.pos);
      this.rms = Number.isNaN(this.vol[0]) ? 0 : this.vol[0];
      const lv = Math.max(0, Math.min(1, (Math.log10(this.rms) - o.minVolume) / (o.maxVolume - o.minVolume)));
      [this.volume, this.volVel] = smoothDamp(this.volume, lv, this.volVel, o.smoothness, dt);
      const hit = this.names[this.index];
      for (const nm in this.weights) [this.weights[nm], this.vel[nm]] = smoothDamp(this.weights[nm], +(nm === hit), this.vel[nm], o.smoothness, dt);
      if (onBlock) onBlock(this.fed / this.sr, this);
    }
  }

  mouth() { const r = mouthOf(this.weights, this.volume, this.vowel, this.o); this.vowel = r.vowel; return r; }
}

// 音声ファイルを前もって全部通す。返す形は lipsync.js の analyzeTrack と同じ(at(t)・frames(fps)・open・vowel・silent・level)
// 中身は実時間と同じ(先は見ない)。違いは、口を声より lead 秒早く引くことだけ(ファイルは先に全部解析できるので、遅れを打ち消せる)
export async function analyzeTrackW(samples, sampleRate, profile, wasm, opt = {}) {
  const o = { ...WLIP, ...opt };
  const ls = await WLipSync.create(wasm, profile, sampleRate, o);
  const tail = o.lead + 0.25;                                                // 終わりの後に無音を足して通す(早めて引く分 + 口が閉じ切るまで)
  const n = Math.max(1, Math.ceil((samples.length / sampleRate + tail) / o.step));
  const open = new Float32Array(n), level = new Float32Array(n), silent = new Uint8Array(n).fill(1), lab = new Int8Array(n), raw = new Int8Array(n).fill(-1);
  let k = 0, cur = { vowel: 'a', open: 0, silent: true }, vol = 0, idx = -1;
  const fillTo = (t) => { for (; k < n && k * o.step < t; k++) { open[k] = cur.open; level[k] = vol; silent[k] = cur.silent ? 1 : 0; lab[k] = VOWELS.indexOf(cur.vowel); raw[k] = idx; } };
  const onBlock = (t) => { fillTo(t); cur = ls.mouth(); vol = ls.volume; idx = ls.index; };   // 時刻 t に決まった値は、t 以後のコマに効く
  ls.push(samples, onBlock);
  ls.push(new Float32Array(Math.ceil(tail * sampleRate)), onBlock);
  fillTo(Infinity);
  const L = Math.round(o.lead / o.step);
  const track = {
    engine: 'wlipsync', duration: samples.length / sampleRate, step: o.step, lead: o.lead, scale: 1, aligned: false, segments: null,
    vowel: Array.from(lab, (q) => VOWELS[q]), open, silent, level, names: ls.names, raw,
    at(t) {
      const i = Math.min(n - 1, Math.max(0, Math.round(t / o.step) + L));
      return { vowel: VOWELS[lab[i]], open: open[i], silent: !!silent[i] };
    },
    frames(fps) {
      const m = Math.ceil(track.duration * fps), out = [];
      for (let q = 0; q < m; q++) { const a = track.at(q / fps); out.push({ t: +(q / fps).toFixed(4), vowel: a.vowel, open: +a.open.toFixed(3), silent: a.silent }); }
      return out;
    },
  };
  return track;
}

// プロファイル作り用: 音声を通して、決め直すたびの { t(窓の終わりの秒), rms, mfcc(12 個) } を返す。profile は窓の作り(sampleCount など)だけ使う
export async function mfccFrames(samples, sampleRate, base, wasm, blockSize = 128) {
  const blank = { ...base, mfccDataCount: 1, mfccs: Array.from({ length: 12 }, (_, i) => ({ name: 'x' + i, mfccCalibrationDataList: [{ array: new Array(12).fill(0) }] })) };
  const ls = await WLipSync.create(wasm, blank, sampleRate, { blockSize });
  const out = [];
  ls.push(samples, (t) => out.push({ t, rms: ls.rms, mfcc: Array.from(ls.mfcc) }));
  return out;
}
