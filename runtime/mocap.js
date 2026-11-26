// カメラで拾った人の腕 → あいの腕の角度 → 身振りの型(試作。tools/mocap.html が使う)。純粋な関数だけ(DOM なし。テストは tests/mocap.test.mjs)
// 角度の意味と向きは runtime/arms.js の armPoint と同じ(度。+ = 腕を体の外へ上げる向き。画面は y が下向き)。
//   肩 = 上腕(肩 → 肘)の向きが、下ろした姿から何度回ったか
//   肘 = 前腕(肘 → 手首)の向きが、上腕に対して何度回ったか(下ろした姿で 0)
//   手首 = 手(手首 → 指の付け根)の向きが、前腕に対して何度回ったか
//   short / lift = 前腕 / 上腕が奥行きの向きへ傾いて短く見える割合(0 = 画面と平行)
const sm = (u) => (u <= 0 ? 0 : u >= 1 ? 1 : u * u * (3 - 2 * u));
const clamp = (v, a, b) => (v < a ? a : v > b ? b : v);
const wrap = (a, lo) => { a = (a - lo) % 360; if (a < 0) a += 360; return a + lo; };      // lo 〜 lo + 360 に入れる

// MediaPipe Pose の 33 点のうち腕の点(r = 写っている人の右腕)
const IDX = { r: { sh: 12, el: 14, wr: 16, pinky: 18, index: 20, thumb: 22 }, l: { sh: 11, el: 13, wr: 15, pinky: 17, index: 19, thumb: 21 } };
export const SLIP = 0.2;          // 肘の点のすべりとみなす、骨の映りの伸び(3D の長さに対する割合)
// 丸める範囲 = あい(ai4)の腕が、手作りの wave(じゅんが合格を出した姿)より崩れずに出せる範囲。2026-11-26 に tools/kf_deform.py sweep で 肩 × 肘 × short × lift を振って測った
// (合格の線 = 手作りの wave を同じ道具で測った値。輪郭の角は測りのゆれ 15 度・荒れは 25% を足した所まで)。前は 肩 −30〜170・肘 0〜175・short 0.8・lift 0.6(点検 kf_arms.py seams の範囲と PARAMS の上限)で、
// 収録した wave は、測ったコマの大半が「手作りより悪い」と出た(lift 0.5〜0.6 で 伸び縮み 3.4(線 1.99)・模様の溶け 61(線 15.5)、short 0.3 前後で裏返り 43(線 41))。
//   shoulder −10〜70: 肩 80・90 は 肘 120〜135 で輪郭の荒れ 106〜110px(線 104)。70 までは 肘 112〜160 で外れ無し。− 側は −10 まで測って外れ無し(手作りの wave は −8 まで使う)
//   elbow    0〜160:  肘 175 は肩のどの角度でも輪郭の角 126〜172 度(線 121。袖口が上腕に重なる所)。165 は short / lift が 0.1 以上で 肩 30・45 が 137〜143 度。160 までは外れ無し
//                     肩が 25 度より下では 155 まで(ELBOW_LOW。肩 0〜20 × 肘 160〜170 で、たたんだ前腕と肩の間に地がのぞく = 肩のつなぎ目のすき間 185〜893px・線 150)
//   short    0〜0.2:  0.4 は 肘 120 度から先で袖の網の裏返り 44〜61 個(線 41)。0.2 は外れ 1 個(肩 45 × 肘 150 で 42 個)
//   lift     0〜0.2:  0.4 は 肘 135 度から先で 伸び縮み 2.0〜3.0・模様の溶け 16〜60。0.2 は外れ 1 個(肩 45 × 肘 165 で溶け 19)。肘の点のすべりで出るうその lift(0.5〜0.6)もここで止まる
//   wrist    Pose の手の点が粗いので控えめ(前のまま)
export const LIMITS = { shoulder: [-10, 70], elbow: [0, 160], wrist: [-45, 45], short: [0, 0.2], lift: [0, 0.2] };
export const ELBOW_LOW = { shoulder: [20, 30], elbow: 155 };          // 肩がこの幅より下では、肘の上限をこの値に(幅の中はなめらかにつなぐ)
// 肘を止めておけない幅: 肩が GAP.shoulder 度より上で、肘が GAP.elbow の間(55〜105 度)の姿は、前腕の縁が階段になる(輪郭の荒れ 105〜135px・線 104。肩 30 度から出始め、45〜70 度では幅のほぼ全部)。
// 肩が 15 度以下なら、この幅でも外れ無し。trackToGesture が、この幅に入ったコマの肘を、近い方の端(50 か 110)へ寄せる(行ったり来たりしないよう、入った側を覚える)。通り抜ける数コマは残る
export const ELBOW_GAP = { shoulder: 25, elbow: [50, 110] };
const elbowMax = (sh) => ELBOW_LOW.elbow + (LIMITS.elbow[1] - ELBOW_LOW.elbow) * sm((sh - ELBOW_LOW.shoulder[0]) / (ELBOW_LOW.shoulder[1] - ELBOW_LOW.shoulder[0]));

// 画面の向き(dx, dy)が、真下から何度回っているか。s = 右腕 1・左腕 −1(arms.js の rot と同じ向き = 右腕は画面で時計回りが +)
const dirAngle = (dx, dy, s) => s * Math.atan2(-dx, dy) * 180 / Math.PI;

// landmarks = 画面の点(x, y は 0〜1。MediaPipe の landmarks[0])、worldLandmarks = 3D の点(m。無ければ short / lift は 0)、side = 'r' | 'l'(あいのどちらの腕か)
// 演者の右腕 → あいの右腕(armR = 画面の左)。映像は鏡にしていない向き(演者の右腕が映像の左に映る)が前提。
// opts.mirrored = 鏡の映像(自撮りの見え方): 左右の点を入れ替え、x を裏返して読む
// opts.aspect = 映像の 幅 ÷ 高さ(landmarks の x と y の長さをそろえる。px の点を渡す時は 1)
// opts.noFrame = 点が映像の外でもそのまま読む(px の点を渡す時)
// opts.joints = rig.json の arms.<側>(下ろした姿の関節の位置。あいの下ろした腕は真下から少し開いているので、その分を 0 に合わせる。無ければ真下が 0)
// 返す値: { shoulder, elbow, wrist, short, lift, hand, vis }(hand = 手を上げていれば 1(開いた手)、vis = 腕の 3 点が見えている確からしさ 0〜1)
export function armAngles(landmarks, worldLandmarks, side, opts = {}) {
  const s = side === 'l' ? -1 : 1, mir = !!opts.mirrored, ax = (opts.aspect || 1) * (mir ? -1 : 1);
  const I = IDX[mir ? (side === 'l' ? 'r' : 'l') : side], L = landmarks;
  const d2 = (a, b) => [(L[b].x - L[a].x) * ax, L[b].y - L[a].y];
  const J = opts.joints;
  const restU = J ? dirAngle(J.elbow[0] - J.shoulder[0], J.elbow[1] - J.shoulder[1], s) : 0;
  const restF = J ? dirAngle(J.wrist[0] - J.elbow[0], J.wrist[1] - J.elbow[1], s) : 0;
  // 手首が映像の下へ切れている(または肘が下へ切れて、手首も肩より下)= 腕を下ろしている(上半身だけ映すカメラでは、下ろした腕は映らない)。
  // 点は当てずっぽうになるので読まずに 0 を返す。肘だけが少し下へ切れて手は上がっている時は、そのまま読む(手を振る時の肘はよく切れる)。
  // どれかの点が映像の外へ大きく(15%)出ている時は分からない(vis = 0。呼ぶ側はそのコマを使わない)
  const rest = !opts.noFrame && (L[I.wr].y > 1 || (L[I.el].y > 1 && L[I.wr].y > L[I.sh].y));
  if (rest) return { shoulder: 0, elbow: 0, wrist: 0, short: 0, lift: 0, hand: 0, vis: 1 };
  const far = (i) => !opts.noFrame && (L[i].x < -0.15 || L[i].x > 1.15 || L[i].y < -0.15 || L[i].y > 1.15);
  const u = d2(I.sh, I.el), f = d2(I.el, I.wr);
  // 肩: 真後ろをまたぐ向き(−100 度より内側)は、上から回った物として読む。範囲の外は端へ丸める
  const shoulder = clamp(wrap(dirAngle(u[0], u[1], s) - restU, -100), ...LIMITS.shoulder);
  // 肘: 丸めた後の肩から測る(肩を丸めても、前腕の画面での向きは人と同じになる)。逆に曲げた姿(−)は 0 へ
  const fa = dirAngle(f[0], f[1], s);
  const elbow = clamp(wrap(fa - restF - shoulder, -90), LIMITS.elbow[0], elbowMax(shoulder));
  // 手首: 手の向き = 手首 → 人差し指と小指の付け根の真ん中。下ろした姿では前腕と同じ向きとみなす
  let wrist = 0;
  if (L[I.index] && L[I.pinky]) {
    const hx = ((L[I.index].x + L[I.pinky].x) / 2 - L[I.wr].x) * ax, hy = (L[I.index].y + L[I.pinky].y) / 2 - L[I.wr].y;
    if (hx || hy) wrist = clamp(wrap(dirAngle(hx, hy, s) - fa, -180), ...LIMITS.wrist);
  }
  // short / lift: 3D の骨の長さ(world)に対して、画面に映る長さが何割短いか。画面と 3D の縮尺は両肩の幅で合わせる(正面を向いている前提)。
  // world の奥行き(z)そのものは粗いので使わない(骨の長さは安定している)
  let short = 0, lift = 0, slip = false;
  const Wd = worldLandmarks;
  if (Wd) {
    const len3 = (a, b) => Math.hypot(Wd[b].x - Wd[a].x, Wd[b].y - Wd[a].y, Wd[b].z - Wd[a].z), len2 = (a, b) => Math.hypot(...d2(a, b));
    const scale = len2(11, 12) / Math.max(1e-9, len3(11, 12));
    const cut = (a, b) => { const n = len3(a, b) * scale; return n > 1e-9 ? 1 - len2(a, b) / n : 0; };
    const rs = cut(I.el, I.wr), rl = cut(I.sh, I.el);
    // 肘の点のすべり: 骨が、3D の長さより SLIP 以上長く映る事は無い(腕を深くたたむと、肘の点が肩や手の方へすべって、片方の骨が長く・もう片方が短く映る)。そのコマは使わない(vis 0)
    slip = rs < -SLIP || rl < -SLIP;
    // あいの腕は、絵の腕が長い分を rig の shorten で短くしてある(arms.<側>.shorten。armPoint は short + shorten と足す)。人の縮みの割合をそのまま入れると、縮みが二重にかかって
    // 前腕が短くなりすぎる(見える長さ = 1 − short − shorten。正しくは (1 − shorten) × (1 − 人の縮み))ので、その分を差し引く: short = 人の縮み × (1 − shorten)
    const SH = (J && J.shorten) || {};
    short = clamp(rs * (1 - (SH.fore || 0)), ...LIMITS.short);
    lift = clamp(rl * (1 - (SH.upper || 0)), ...LIMITS.lift);
  }
  // 手: 手首が肘より上で、前腕が真横より上を向いていれば開いた手(Pose の点では指の開きまでは分からない)
  const hand = f[1] < 0 && shoulder + elbow > 100 ? 1 : 0;
  const vis = slip || far(I.el) || far(I.wr) ? 0 : Math.min(L[I.sh].visibility ?? 1, L[I.el].visibility ?? 1, L[I.wr].visibility ?? 1);
  return { shoulder, elbow, wrist, short, lift, hand, vis, palm: Wd ? palmAngle(Wd, side, opts) : null };
}

// 手のひらの向き(3D の手 rig.json の hand3d の armR_palm / armL_palm と同じ値: 0 = 手のひらがカメラ向き・±0.5 = 真横・±1 = 手の甲。+ = 親指の側がこちらへ来る回り方)。試作。
// worldLandmarks の 手首・人差し指の付け根・小指の付け根(Pose の 3D の点)から、手の軸(手首 → 指の付け根の真ん中)のまわりに、手の横の向き(小指 → 人差し指)がどれだけ回っているかを読む。
// 画面の中の回転(手の軸が画面のどちらを向いているか)には依らない(それは手首の角度の側)。手がカメラの方を向いている(軸が奥行きとほぼ平行)時は分からないので null。
// MediaPipe の world は x = 映像の右・y = 下・z = カメラから遠い方が +。Pose の手の点は粗いので、呼ぶ側でよくならす(JOINT.palm)
export function palmAngle(worldLandmarks, side, opts = {}) {
  const mir = !!opts.mirrored, I = IDX[mir ? (side === 'l' ? 'r' : 'l') : side], W = worldLandmarks;
  if (!W || !W[I.wr] || !W[I.index] || !W[I.pinky]) return null;
  // 左手は右手の鏡。鏡の映像も左右が逆。どちらも x を裏返して、右手の式で読む
  const sx = (side === 'l' ? -1 : 1) * (mir ? -1 : 1);
  const P = (i) => [W[i].x * sx, W[i].y, W[i].z];
  const w = P(I.wr), a = P(I.index), b = P(I.pinky);
  const sub = (p, q) => [p[0] - q[0], p[1] - q[1], p[2] - q[2]], dot = (p, q) => p[0] * q[0] + p[1] * q[1] + p[2] * q[2];
  const cross = (p, q) => [p[1] * q[2] - p[2] * q[1], p[2] * q[0] - p[0] * q[2], p[0] * q[1] - p[1] * q[0]];
  const norm = (p) => { const l = Math.hypot(p[0], p[1], p[2]); return l > 1e-9 ? [p[0] / l, p[1] / l, p[2] / l] : null; };
  const u = norm(sub([(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2], w));          // 手の軸
  if (!u) return null;
  const c = [0, 0, -1], cu = dot(c, u);                                                       // カメラの方
  const e2 = norm([c[0] - u[0] * cu, c[1] - u[1] * cu, c[2] - u[2] * cu]);                     // 軸に直角な、カメラ寄りの向き
  if (!e2 || Math.abs(cu) > 0.9) return null;
  const e1 = cross(u, e2);                                                                    // 手のひらがカメラ向きの時の、小指 → 人差し指 の向き(右手)
  const v = sub(a, b);
  const th = Math.atan2(dot(v, e2), dot(v, e1));
  return th / Math.PI;
}

// 肘の点のすべりを、画面の点だけから見つける(3D の点を残していない収録の作り直し用。tools/mocap_regen.mjs)。
// samples[i] と bones[i](= { t, L: [[x, y], …] })は同じコマ。骨の映りの長さ ÷ 両肩の幅 を、腕を上げているコマの真ん中の値と比べ、
// 前腕が 1.25 倍より長い か 上腕が 0.6 倍より短いコマは、その腕の値を消す(rec_wave: ふだん 上腕 0.69・前腕 0.69、すべったコマ 上腕 0.22・前腕 1.01)。返す値 = 消したコマの数
export function dropSlips(samples, bones, side, opts = {}) {
  const ax = opts.aspect || 1, I = IDX[opts.mirrored ? (side === 'l' ? 'r' : 'l') : side], P = side === 'l' ? 'armL_' : 'armR_';
  const len = (L, a, b) => Math.hypot((L[b][0] - L[a][0]) * ax, L[b][1] - L[a][1]);
  const R = samples.map((p, i) => { const L = bones[i] && bones[i].L, sw = L ? len(L, 11, 12) : 0; return sw > 1e-9 ? [len(L, I.sh, I.el) / sw, len(L, I.el, I.wr) / sw] : null; });
  const up = samples.map((p, i) => (R[i] && (p[P + 'elbow'] > 50 || p[P + 'shoulder'] > 30) ? i : -1)).filter((i) => i >= 0);
  if (up.length < 5) return 0;
  const mid = (j) => { const a = up.map((i) => R[i][j]).sort((x, y) => x - y); return a[a.length >> 1]; }, mu = mid(0), mf = mid(1);
  let n = 0;
  for (const i of up) if (R[i][1] > 1.25 * mf || R[i][0] < 0.6 * mu) { for (const k of Object.keys(samples[i])) if (k.startsWith(P)) delete samples[i][k]; n++; }
  return n;
}

// 収録済みの 1 コマ(samples の 1 つ)の、腕 side の値を今の LIMITS に丸め直す(決まりを変える前の収録を作り直す時。tools/mocap_regen.mjs)。
// armAngles と同じく、肩を丸めた分は肘に足す(前腕の画面での向きを保つ)。oldJoints = shorten の差し引きを入れる前の収録なら rig.json の arms.<側>(short / lift に (1 − shorten) を掛ける)。
// 返す値 = 値が変わったら 1
export function limitSample(p, side, oldJoints) {
  const P = side === 'l' ? 'armL_' : 'armR_', SH = (oldJoints && oldJoints.shorten) || {}, o = {};
  const sh0 = p[P + 'shoulder'] ?? 0;
  o.shoulder = clamp(sh0, ...LIMITS.shoulder);
  o.elbow = clamp((p[P + 'elbow'] ?? 0) + sh0 - o.shoulder, LIMITS.elbow[0], elbowMax(o.shoulder));
  o.wrist = clamp(p[P + 'wrist'] ?? 0, ...LIMITS.wrist);
  o.short = clamp((p[P + 'short'] ?? 0) * (1 - (SH.fore || 0)), ...LIMITS.short);
  o.lift = clamp((p[P + 'lift'] ?? 0) * (1 - (SH.upper || 0)), ...LIMITS.lift);
  let n = 0;
  for (const j in o) if (P + j in p) { if (Math.abs(p[P + j] - o[j]) > 1e-9) n = 1; p[P + j] = o[j]; }
  return n;
}

// ---- 収録 → 身振りの型 ----
// 関節ごとの設定: smooth = ならす回数(5 点の山形。手首と縮みは点が粗いので多め)、tol = 間引いた後に許す最大のずれ、move = これより動かなければキーに入れない
const JOINT = {
  shoulder: { smooth: 1, tol: 3, move: 5 }, elbow: { smooth: 1, tol: 3, move: 5 }, wrist: { smooth: 3, tol: 4, move: 8 },
  short: { smooth: 4, tol: 0.05, move: 0.1 }, lift: { smooth: 4, tol: 0.05, move: 0.1 },
  palm: { smooth: 4, tol: 0.06, move: 0.12 },          // 手のひらの向き(3D の手。−1〜+1 で 1 周。Pose の手の点は粗いので多めにならす)
};
// 番号の値(間をつながない): hand = 手の差し替え(−1 / 0 / +1)・h3d = 3D の手の指の形の番号(0 = 2D の手)
const DISC = (j) => j === 'hand' || j === 'h3d';
const snap = (j, v) => (j === 'h3d' ? Math.max(0, Math.round(v)) : v > 0.5 ? 1 : v < -0.5 ? -1 : 0);
const jointOf = (k) => k.slice(k.indexOf('_') + 1);
// 端は折り返して読む(端のコマを繰り返すと、最後の 1 コマの飛びが残る)
const median = (a, w) => a.map((_, i) => { const n = a.length - 1, v = []; for (let j = i - w; j <= i + w; j++) v.push(a[clamp(j < 0 ? -j : j > n ? 2 * n - j : j, 0, n)]); v.sort((x, y) => x - y); return v[w]; });
const binomial = (a) => a.map((_, i) => { const g = (j) => a[clamp(i + j, 0, a.length - 1)]; return (g(-2) + 4 * g(-1) + 6 * g(0) + 4 * g(1) + g(2)) / 16; });

// 折れ点だけ残す: キー(コマの番号)の間を、再生と同じつなぎ方(止まって・動いて・止まる)でつないだ時のずれが、どの区間でも tol 以下になる、いちばん少ないキーの並びを探す
// (同じ数なら、ずれの合計が小さい方)。pins = 必ずキーにするコマ。1 区間は 3 秒分(90 コマ)まで
function decimate(d, pins, tol) {
  // 区間 i〜j のずれ。速く動いている所は、時刻が 1/3 コマずれただけで大きな差になるので、その分は差し引く
  const err = (i, j) => { let w = 0; for (let k = i + 1; k < j && w <= tol; k++) w = Math.max(w, Math.abs(d[i] + (d[j] - d[i]) * sm((k - i) / (j - i)) - d[k]) - Math.abs(d[k + 1] - d[k - 1]) / 6); return w; };
  const P = [...new Set(pins)].sort((a, b) => a - b), keys = [P[0]];
  for (let c = 0; c + 1 < P.length; c++) {
    const a = P[c], b = P[c + 1], n = b - a, cnt = new Array(n + 1).fill(Infinity), sum = new Array(n + 1).fill(0), prev = new Array(n + 1).fill(-1);
    cnt[0] = 0;
    for (let j = 1; j <= n; j++) for (let i = Math.max(0, j - 90); i < j; i++) {
      if (cnt[i] + 1 > cnt[j]) continue;
      const e = err(a + i, a + j);
      if (e > tol && j - i > 1) continue;
      if (cnt[i] + 1 < cnt[j] || sum[i] + e < sum[j]) { cnt[j] = cnt[i] + 1; sum[j] = sum[i] + e; prev[j] = i; }
    }
    const seg = [];
    for (let j = n; j > 0; j = prev[j]) seg.push(a + j);
    keys.push(...seg.reverse());
  }
  return keys;
}

// samples = [{ t: 秒, armR_shoulder: 度, armR_elbow, armR_wrist, armR_short, armR_lift, armR_hand, armL_… }, …](30fps 前後。t は昇順でなくてよい)
// 返す値 = rig.json の gestures と同じ形 { keys: [[秒, { 関節: 値 }], …], up, loop: [a, b], release }。腕が動いていなければ null。lag は付けない(人の実測にもう遅れが入っている)
// opts: info = 渡した入れ物に t0(型の 0 秒にあたる収録の時刻)を書く、fps = 並べ直すコマ数(30)、tol = 角度の間引きのずれ(3 度)、raise = 上げ切りとみなす割合(0.85)、loopTol = 繰り返しの両端で許す姿の差(12 度)
export function trackToGesture(samples, opts = {}) {
  const fps = opts.fps || 30, S = samples.filter((p) => Number.isFinite(p.t)).sort((a, b) => a.t - b.t);
  if (S.length < 3) return null;
  const names = [...new Set(S.flatMap((p) => Object.keys(p)))].filter((k) => k !== 't' && k.includes('_'));
  // 1. 同じ間隔に並べ直す(カメラのコマは間隔がばらつく)
  const n = Math.floor((S[S.length - 1].t - S[0].t) * fps) + 1;
  const raw = {};
  // 関節ごとに、その値があるコマだけをつなぐ(腕が見えなかった・肘の点がすべったコマは値が無い = 前後のコマの間をまっすぐつなぐ。0 に落とさない)
  for (const k of names) {
    const P = S.filter((p) => Number.isFinite(p[k])), d = raw[k] = new Array(n), hand = DISC(jointOf(k));
    // 手のひらの向きは 1 周でつながる値(+1 と −1 が同じ向き): 前のコマから近い側へほどいてからつなぐ(ほどかないと、手の甲をまたぐ所で手のひらの側を通ってしまう)
    if (jointOf(k) === 'palm' && P.length) {
      const un = [P[0][k]];
      for (let i = 1; i < P.length; i++) { let v = P[i][k]; while (v - un[i - 1] > 1) v -= 2; while (v - un[i - 1] < -1) v += 2; un.push(v); }
      const mid = un.reduce((x, y) => x + y, 0) / un.length, sh = 2 * Math.round(mid / 2);
      P.forEach((p, i) => { P[i] = { t: p.t, [k]: clamp(un[i] - sh, -2, 2) }; });
    }
    for (let i = 0, q = 0; i < n; i++) {
      const t = S[0].t + i / fps;
      while (q + 2 < P.length && P[q + 1].t <= t) q++;
      const a = P[q], b = P[Math.min(q + 1, P.length - 1)], w = clamp((t - a.t) / Math.max(1e-9, b.t - a.t), 0, 1);
      d[i] = hand ? (w < 0.5 ? a[k] : b[k]) : a[k] + (b[k] - a[k]) * w;
    }
  }
  // 2. ノイズ取り: 点の飛び(1 コマだけの外れ)は真ん中の値で消し、手ぶれは山形の平均でならす(前後を同じだけ見るので遅れない)
  for (const k of names) {
    const j = jointOf(k);
    if (DISC(j)) { raw[k] = median(raw[k], 2).map((v) => snap(j, v)); continue; }
    let a = median(raw[k], 1);
    for (let r = 0; r < (JOINT[j]?.smooth ?? 1); r++) a = binomial(a);
    raw[k] = a;
  }
  // 2b. 肘を止めておけない幅(ELBOW_GAP)に入ったコマは、近い方の端へ寄せる。どちらの端かは、幅の真ん中 ±10 度を越えた時だけ替える。寄せた後は、もう一度ならす(端から端へは 0.2 秒ほどで移る)
  for (const k of names) {
    if (jointOf(k) !== 'elbow' || opts.gap === false) continue;
    const e = raw[k], sh = raw[k.slice(0, k.indexOf('_')) + '_shoulder'], [g0, g1] = ELBOW_GAP.elbow, mid = (g0 + g1) / 2;
    let hi = null, any = false;
    for (let i = 0; i < n; i++) {
      if (hi === null) hi = e[i] > mid; else if (e[i] > mid + 10) hi = true; else if (e[i] < mid - 10) hi = false;
      if (sh && sh[i] > ELBOW_GAP.shoulder && e[i] > g0 && e[i] < g1) { e[i] = hi ? g1 : g0; any = true; }
    }
    if (any) raw[k] = binomial(binomial(binomial(e)));
  }
  // 3. 頭と尻の、腕を下ろしたままの所を切る(肩か肘が 15 度を超える少し前から、最後に下回った少し後まで)
  const big = names.filter((k) => ['shoulder', 'elbow'].includes(jointOf(k)));
  const act = (i) => Math.max(0, ...big.map((k) => Math.abs(raw[k][i])));
  let i0 = 0, i1 = n - 1;
  while (i0 < n && act(i0) <= 15) i0++;
  if (i0 === n) return null;
  while (act(i1) <= 15) i1--;
  const pad = Math.round(0.2 * fps);
  i0 = Math.max(0, i0 - pad); i1 = Math.min(n - 1, i1 + pad);
  // 4. 頭と尻に、下ろした姿(全部 0)とつなぐ区間を足す(収録が腕を上げた所から始まっていても、型は 0 から始まり 0 で終わる)。離れているほど長く(1 秒に 400 度まで)
  const leadOf = (i) => Math.round(clamp(act(i) / 400, 0.1, 0.5) * fps);
  const nA = leadOf(i0), nB = leadOf(i1), m = i1 - i0 + 1, N = nA + m + nB, T = (i) => +(i / fps).toFixed(3);
  const D = {};
  for (const k of names) {
    const hand = DISC(jointOf(k)), d = D[k] = new Array(N);
    for (let i = 0; i < N; i++) {
      if (i < nA) d[i] = hand ? 0 : raw[k][i0] * sm(i / nA);
      else if (i < nA + m) d[i] = raw[k][i0 + i - nA];
      else d[i] = hand ? 0 : raw[k][i1] * (1 - sm((i - nA - m + 1) / nB));
    }
  }
  // 動かなかった関節はキーに入れない
  const used = names.filter((k) => { const j = jointOf(k), mx = Math.max(...D[k].map(Math.abs)); return DISC(j) ? mx > 0 : mx >= (JOINT[j]?.move ?? 5); });
  const ang = used.filter((k) => ['shoulder', 'elbow', 'wrist'].includes(jointOf(k)));
  // 5. up = 腕が上がり切った最初のコマ、release = 下ろし始めるコマ。腕の高さ = 肩 + 肘(前腕が真下から何度上がったか)。両腕ならその時高い方
  const arms = [...new Set(big.map((k) => k.slice(0, k.indexOf('_'))))];
  const H = Array.from({ length: N }, (_, i) => Math.max(...arms.map((a) => (D[a + '_shoulder']?.[i] ?? 0) + (D[a + '_elbow']?.[i] ?? 0))));
  const top = Math.max(...H) * (opts.raise ?? 0.85);
  let up = H.findIndex((h) => h >= top), rel = H.findLastIndex((h) => h >= top);
  if (up < 0) up = rel = H.indexOf(Math.max(...H));          // 上がる向きに動いていない(内へ回しただけ)
  up = Math.max(1, Math.min(up, N - 6)); rel = clamp(rel, up + 3, N - 3);
  // 6. loop = up 〜 release の中で、両端が近い姿になる 1 区間。いちばん動いた関節の山から山(谷から谷)を 1 回分とみなし、両端の姿の差がいちばん小さい物
  let loop = [up, rel];
  const vary = (k) => { let v = 0; for (let i = up + 1; i <= rel; i++) v += Math.abs(D[k][i] - D[k][i - 1]); return v; };
  const dom = ang.slice().sort((a, b) => vary(b) - vary(a))[0];
  if (dom) {
    // 山と谷(前後 0.1 秒でいちばん高い / 低い・となりの山谷と 6 度以上の差)
    const d = D[dom], w = Math.max(2, Math.round(0.1 * fps)), ext = [];
    for (let i = up; i <= rel; i++) {
      let hi = true, lo = true;
      for (let j = Math.max(up, i - w); j <= Math.min(rel, i + w); j++) { if (d[j] > d[i] || (d[j] === d[i] && j < i)) hi = false; if (d[j] < d[i] || (d[j] === d[i] && j < i)) lo = false; }
      if (hi === lo) continue;          // 山でも谷でもない(平らな所は両方になるので外す)
      const p = ext[ext.length - 1];
      if (!p || (p.hi !== hi && Math.abs(d[p.i] - d[i]) >= 6)) ext.push({ i, hi });
      else if (p.hi === hi && (hi ? d[i] > d[p.i] : d[i] < d[p.i])) p.i = i;
    }
    let best = opts.loopTol ?? 12;
    for (let q = 0; q + 2 < ext.length; q++) {
      const a = ext[q].i, b = ext[q + 2].i;
      if (used.some((k) => DISC(jointOf(k)) && D[k][a] !== D[k][b])) continue;
      const cost = Math.max(...ang.map((k) => Math.abs(D[k][a] - D[k][b])));
      if (cost < best) { best = cost; loop = [a, b]; }
    }
    // 両端を同じ姿にそろえる(2 つの平均へ。前後 0.15 秒でなめらかに寄せる)
    if (loop[0] !== up || loop[1] !== rel) {
      const r = Math.max(2, Math.round(0.15 * fps));
      for (const k of used) {
        if (DISC(jointOf(k))) continue;
        const d = D[k], mid = (d[loop[0]] + d[loop[1]]) / 2, da = mid - d[loop[0]], db = mid - d[loop[1]];
        for (let j = -r; j <= r; j++) {
          const g = 0.5 + 0.5 * Math.cos(Math.PI * j / r);
          if (loop[0] + j > nA && loop[0] + j < loop[1]) d[loop[0] + j] += da * g;
          if (loop[1] + j > loop[0] && loop[1] + j < nA + m - 1) d[loop[1] + j] += db * g;
        }
        d[loop[1]] = d[loop[0]] = mid;
      }
    }
  }
  // 7. 関節ごとに折れ点だけ残し、時刻ごとにまとめる。最初と最後のキーは全部 0
  const at = new Map(), put = (i, k, v) => { if (!at.has(i)) at.set(i, {}); at.get(i)[k] = v; };
  for (const k of used) {
    const j = jointOf(k), d = D[k];
    if (DISC(j)) {
      // 手の差し替えは短く(2 コマ)。変わり目の前後にだけキーを置く
      put(0, k, 0); put(N - 1, k, 0);
      for (let i = 1; i < N; i++) if (d[i] !== d[i - 1]) { put(Math.max(0, i - 2), k, d[i - 1]); put(i, k, d[i]); }
      put(loop[0], k, d[loop[0]]); put(loop[1], k, d[loop[1]]);
      continue;
    }
    const tol = (j === 'shoulder' || j === 'elbow') && opts.tol ? opts.tol : JOINT[j]?.tol ?? 3, dec = j === 'short' || j === 'lift' || j === 'palm' ? 100 : 10;
    for (const i of decimate(d, [0, N - 1, loop[0], loop[1]], tol)) put(i, k, i === 0 || i === N - 1 ? 0 : Math.round(d[i] * dec) / dec);
  }
  const keys = [...at.keys()].sort((a, b) => a - b).map((i) => [T(i), at.get(i)]);
  if (opts.info) opts.info.t0 = S[0].t + (i0 - nA) / fps;          // 型の 0 秒が、収録の時刻でいつか(骨の記録と並べて見る時に使う)
  return { keys, up: T(up), loop: [T(loop[0]), T(loop[1])], release: T(rel) };
}
