// ひもの物理(髪の束・紐・三つ編みなど「ひも状の部品」が、円(手・体など)に絶対にめり込まないように動く)。GL を使わない純粋な計算(node でテストできる。arms.js・gestures.js と同じ流儀)
// じゅん「髪と手は絶対に貫通させないように芯を入れたらいい」「物理演算あるのに貫通しちゃうのはなんで?」「物理演算システム作れば髪の毛以外も恩恵があるでしょ?」
//
// ひも 1 本 = 節 M+1 個(根元 0 → 先 M)。節 i には「自由な場所」F_i(何にも当たっていない時の場所。呼ぶ側が毎コマ渡す = 今までの揺れの形そのもの)があり、
// ひもが持ち越すのは「自由な場所からのずれ」D_i = (dx, dy) と、その速さだけ。**何にも触れていない間、D は厳密に 0 のまま**(足し算もしない)= 今までの動きと 1px も変わらない。
// 力で押す作りは、速い相手がすり抜ける・節の間を素通りする。ここは位置で解く(PBD): 1 刻みごとに
//   ばねで D を 0 へ寄せる(離れたら揺れながら戻る)→ X_i = F_i + D_i
//   → [隣の節との間が伸びた所を引き寄せる(長さ = |F_i − F_{i−1}|。根元は固定)→ 円の中の節を円の外へ出す] をくり返す
//   → [通り道の上に、節を元の間隔の割合で並べ直す(ひもが滑る)→ 円の外へ出す] で仕上げる → D_i = X_i − F_i
// どのくり返しも最後は当たり = 刻みの終わりに、節は「効いている円」の中に残らない。円は、コマの始めと終わりの間を刻みごとに補間し、1 刻みで大きく動く時は刻みをさらに割る(速い相手でもすり抜けない)。
//
// 当たりを外す(じゅんの決まり: 「絶対に貫通しない」より「ひもが相手に運ばれない」が上。横切る相手は、ひもの手前を通る):
// ひもは伸びないので、円がひもを横切って進むと、押し続ける限り ひもは円に引っかかって運ばれる。そこで、円が ひもを動かせる量に上限を置く。
//   give [a, b] = 節を自由な場所から押せる量。a px から先は押し返しがだんだん弱くなり、b px より遠くへは行かない
//   pushMax    = 節を動かせる速さ px/秒。速い円には、ひもは付いて行けない(1 コマに大きく跳ばない)
// 上限のせいで円の中に残った節がある時は、その円の「効き」(grip。円ごと・ひもごとに 0〜1。半径に掛ける)を、節がちょうど縁に来る所まで下げる = その分だけ、円が ひもの手前を通る。
// 効きが hold より下がった円は ひもを放す(効きを letGo 秒かけて 0 まで下げる)。効きは、その円が ひもに重なっている間は下がるだけ(急に当たり直して ひもが跳ばない)。
// 円が ひもから離れた時に 1 に戻す。放された ひもは、ばねで揺れながら元へ戻る。

const sstep = (a, b, x) => { const t = x <= a ? 0 : x >= b ? 1 : (x - a) / (b - a); return t * t * (3 - 2 * t); };

// 既定の値(opt に書いた物だけ上書き)
//   hz・damping = D を 0 へ戻すばねの速さと減衰(ζ)/ iters = 1 刻みの中で「隣との長さ → 当たり」をくり返す回数 / radius = ひもの太さ(円の半径に足す px。束の半分の幅)。数 1 つ = どの節も同じ太さ / 並び [r0, r1, …](節 0 = 根元 → 節 M = 先。足りない分は最後の値)= 節ごとの太さ(房の絵の幅に合わせる。じゅん「同じにしないと腕に付いたときに腕を貫通して見える」)。
//     並びの中の負の値 = その節は当たらない(絵が無い所。毛先より先の節など)。[[y, 半径], …] の表や、ひもの名前ごとの書き方は ropeRadii で節ごとの並びに直してから渡す
//   rootFree [a, b] = 根元から a px までは当たらない・b px から先は全部効く(間はなめらかに半径を 0 → 全部。頭に付いている髪の上には手が乗る、という決まり)
//   slides = 仕上げに「通り道の上に並べ直す → 当たり」を回す回数 / bend = こし(0〜1。押された所だけがへこまず、上下もなだらかについて来る強さ。0 = 無し)/ fold = 隣り合う節の間の折れ角の上限(度。これより深く折れない = ぎざぎざにならない。0 = 見ない)
//   vmax = ずれの速さの上限 px/秒(はじかれて飛びすぎない)/ h = いちばん長い刻み(秒)/ move = 1 刻みで円が動いてよい量(いちばん小さい円の半径の何倍か。超える時は刻みを割る)
//   give [a, b] = 円が節を押せる量 px(a から弱まり、b を超えない。null = 上限なし = 円は ひもを押し続ける)/ pushMax = 節を動かせる速さの上限 px/秒(0 = 上限なし)
//   stretch = 節の間の 1 区間が、元の長さのこの倍より伸びて円を突き抜けたら、その円は ひもを放す(ひもが円をまたいで裂けた時。0 = 見ない)
//   hold = 円の効きがこれより下がったら、その円は ひもを放す(効きを 0 まで下げる。ひもは元へ戻る)/ letGo = 放す時に、効きを 1 → 0 へ下げる速さ(秒)
export const ROPE_DEFAULTS = { hz: 1, damping: 0.4, iters: 8, slides: 4, radius: 0, rootFree: [0, 0], fold: 70, bend: 0.3, vmax: 160, h: 1 / 120, move: 0.25, give: [45, 70], pushMax: 900, hold: 0.85, letGo: 0.15, stretch: 1.6 };

// ひもの入れ物。M = 節の間の数(節は M+1 個)。grip = 円ごとの効き(0〜1。stepRope が円の数に合わせて作る)
export function makeRope(M) {
  const n = M + 1, A = () => new Float64Array(n);
  return { M, dx: A(), dy: A(), vx: A(), vy: A(), live: false, grip: null, x: A(), y: A(), len: A(), w: A(), rad: A(), ox: A(), oy: A(), tx: A(), ty: A() };
}

// ひもの太さの書き方を、節ごとの並び(か、数 1 つ)に直す。ys = 節の高さの並び(根元 → 先)。name = ひもの名前(名前ごとに書いた時に引く)
//   数 → その数のまま(どの節も同じ。今までの書き方)/ [r0, r1, …] → 節ごと(足りない分は最後の値)/ [[y, 半径], …](y の小さい順)→ 節の高さで読む(間はまっすぐつなぐ。外は端の値。
//   負の値 = 当たらない所: つなぐ 2 行のどちらかが負なら、近い方の行の値をそのまま使う)/ { 名前: 上のどれか, … } → その名前の分(無ければ default、それも無ければ 0)
export function ropeRadii(spec, ys, name) {
  if (spec && typeof spec === 'object' && !Array.isArray(spec) && !ArrayBuffer.isView(spec)) spec = spec[name] ?? spec.default ?? 0;
  if (spec == null) return 0;
  if (typeof spec === 'number') return spec;
  const n = ys.length, out = new Float64Array(n);
  if (!spec.length) return 0;
  if (Array.isArray(spec[0])) {
    for (let i = 0; i < n; i++) {
      const y = ys[i];
      let k = 1; while (k < spec.length - 1 && spec[k][0] < y) k++;
      const a = spec[Math.max(0, k - 1)], b = spec[Math.min(spec.length - 1, k)];
      const t = b[0] > a[0] ? Math.min(1, Math.max(0, (y - a[0]) / (b[0] - a[0]))) : 0;
      out[i] = a[1] < 0 || b[1] < 0 ? (t < 0.5 ? a[1] : b[1]) : a[1] + (b[1] - a[1]) * t;
    }
    return out;
  }
  for (let i = 0; i < n; i++) out[i] = spec[Math.min(i, spec.length - 1)];
  return out;
}

// 節ごとの太さを R.rad に入れる(数 1 つなら全部その値)。返す値 = 当たる節(負でない)の中でいちばん細い太さ(当たる節が無ければ 0)
function radii(R, radius) {
  const rad = R.rad, n = R.M + 1;
  if (typeof radius === 'number') { rad.fill(radius); return radius; }
  let m = Infinity;
  for (let i = 0; i < n; i++) { const r = rad[i] = radius[Math.min(i, radius.length - 1)]; if (i > 0 && r >= 0 && r < m) m = r; }
  return m < Infinity ? m : 0;
}

// ずれを全部捨てる(止めた姿に戻す時)。all = 円の効きも 1 に戻す
export function resetRope(R, all) { R.dx.fill(0); R.dy.fill(0); R.vx.fill(0); R.vy.fill(0); R.live = false; if (all && R.grip) R.grip.fill(1); }

// 円の数に合わせた、効きの並び(無ければ全部 1 で作る)
function grips(R, C) {
  const n = C.length >> 2;
  if (!R.grip || R.grip.length !== n) R.grip = new Float64Array(n).fill(1);
  return R.grip;
}

// 節ごとの、根元からの長さによる当たりの効き(0〜1)と、節の間の長さ、節ごとの太さ(R.rad)。F = 自由な場所 [x0, y0, x1, y1, …]
function shape(R, F, opt) {
  const a = opt.rootFree[0], b = opt.rootFree[1];
  let s = 0;
  R.len[0] = 0; R.w[0] = 0;
  radii(R, opt.radius);
  for (let i = 1; i <= R.M; i++) {
    const l = Math.hypot(F[2 * i] - F[2 * i - 2], F[2 * i + 1] - F[2 * i - 1]);
    R.len[i] = l; s += l;
    // 太さが負の節は当たらない(効き 0)
    R.w[i] = R.rad[i] < 0 ? 0 : b > a ? sstep(a, b, s) : s >= a ? 1 : 0;
  }
}

// 節 (x, y)(効き w)が、円の並び C = [x, y, r, k, …](k = その円の効き始め 0〜1)にいちばん深くめり込んでいる量 px(めり込んでいなければ 0 以下)。
// G = 円ごとの効き(grip)。how: 0 = 効きを半径に掛ける(今、節が入れない広さ)/ 1 = 効きが 1 の円だけ・全部の半径 / 2 = 効きを下げた円だけ・全部の半径 / 3 = 効きを見ない
function depthAt(x, y, w, C, radius, G, how) {
  let m = -Infinity;
  for (let c = 0; c < C.length; c += 4) {
    const g = G ? G[c >> 2] : 1;
    if (how === 1 ? g < 0.999 : how === 2 ? g >= 0.999 : false) continue;
    const re = (C[c + 2] + radius) * w * C[c + 3] * (how ? 1 : g);
    if (re <= 0) continue;
    const d = re - Math.hypot(x - C[c], y - C[c + 1]);
    if (d > m) m = d;
  }
  return m;
}

// 今のひも(自由な場所 F + ずれ)が、円の並び C に入っている量のいちばん大きい値 px(根元の近くは rootFree で弱めた半径で数える。入っていない = 0)。
// how: 省く = 当たりが効いている円(効き 1)へのめり込み / 'pass' = 当たりを外した円(効き < 1)が ひもの手前を通っている量(全部の半径で数えた重なり)/
//      'eff' = 効きを掛けた半径へのめり込み(いつも 0 のはず)/ 'free' = ずれが無かった時(自由な場所のまま)に、全部の円に入っていた量(= この物理が無ければ、どれだけめり込んでいたか)
// rest = true なら、ずれを見ない(ひもが自由な場所にいる物として数える)
export function ropeDepth(R, F, C, o, how, rest) {
  const opt = { ...ROPE_DEFAULTS, ...o }, free = how === 'free' || how === true || !!rest, G = R.grip && R.grip.length === C.length >> 2 ? R.grip : null;
  const mode = how === 'free' || how === true ? 3 : how === 'pass' ? 2 : how === 'eff' ? 0 : 1;
  shape(R, F, opt);
  let m = 0;
  for (let i = 1; i <= R.M; i++) {
    if (R.w[i] <= 0) continue;
    const d = depthAt(F[2 * i] + (free ? 0 : R.dx[i]), F[2 * i + 1] + (free ? 0 : R.dy[i]), R.w[i], C, R.rad[i], G, mode);
    if (d > m) m = d;
  }
  return m;
}

// 円の中の節を、円の外へ出す(円の真ん中から節への向きへ)。円の半径には効き G を掛ける。円が重なっている所は、どの円にも入らなくなるまで回す。出した節があれば true。
// give [a, b] があれば、出した先を自由な場所 F から a px までは そのまま・その先はだんだん詰めて b px を超えない所にする(節は円の中に残る = 後で、その円の効きを下げる)
function collide(R, C, G, F, give) {
  const X = R.x, Y = R.y, rad = R.rad;
  let hit = false;
  for (let pass = 0; pass < 12; pass++) {
    let any = false;
    for (let i = 1; i <= R.M; i++) {
      const w = R.w[i];
      if (w <= 0) continue;
      for (let c = 0; c < C.length; c += 4) {
        const re = (C[c + 2] + rad[i]) * w * C[c + 3] * G[c >> 2];
        if (re <= 0) continue;
        let ux = X[i] - C[c], uy = Y[i] - C[c + 1];
        const d = Math.hypot(ux, uy);
        if (d >= re - 1e-7) continue;
        // 円の真ん中にいる節は、前の節から見た向きの横(ひもに直角)へ出す
        if (d < 1e-9) { ux = Y[i] - Y[i - 1]; uy = X[i - 1] - X[i]; const l = Math.hypot(ux, uy) || 1; ux /= l; uy /= l; if (!(ux || uy)) ux = 1; } else { ux /= d; uy /= d; }
        let nx = C[c] + ux * re, ny = C[c + 1] + uy * re;
        if (give) {
          const ex = nx - F[2 * i], ey = ny - F[2 * i + 1], e = Math.hypot(ex, ey), a = give[0], b = give[1];
          if (e > a) {
            const q = (b > a ? a + (b - a) * (1 - Math.exp(-(e - a) / (b - a))) : a) / e;
            nx = F[2 * i] + ex * q; ny = F[2 * i + 1] + ey * q;
            // 押し切れなかった分だけ、この円の効きをその場で下げる(節が縁に来る所まで)。下げずに回し続けると、円の中に残った節が、円の真ん中から ばらばらの向きへ押されて、ひもが裂ける
            const d2 = Math.hypot(nx - C[c], ny - C[c + 1]);
            if (d2 < re - 1e-7) G[c >> 2] *= d2 / re;
          }
        }
        if (Math.abs(nx - X[i]) + Math.abs(ny - Y[i]) > 1e-7) any = true;
        X[i] = nx; Y[i] = ny; hit = true;
      }
    }
    if (!any) break;
  }
  return hit;
}

// ひもの形を整える(1 回分): こし → 隣の節との間が伸びた所を引き寄せる(根元は固定。ぴんと張ったひもがまっすぐになる)→ 折れすぎを戻す。
// fold = cos(折れ角の上限 ÷ 2)(0 = 見ない): 隣り合う 2 つの間が上限より深く折れた所だけ、1 つ飛ばしの節を押し広げる(自由な形が、もともと上限より深く折れている所は、その形まで)
function lengths(R, fold, F, bend) {
  const X = R.x, Y = R.y, M = R.M;
  // こし(bend): 続く 3 つの節の曲がり具合(真ん中の節が、両隣の真ん中からどれだけ外れているか)を、自由な形と同じに寄せる。押された所だけがへこまず、上下の節もなだらかについて来る
  if (bend > 0) for (let i = 2; i <= M; i++) {
    const a = 2 * i, cx = X[i] - 2 * X[i - 1] + X[i - 2] - (F[a] - 2 * F[a - 2] + F[a - 4]), cy = Y[i] - 2 * Y[i - 1] + Y[i - 2] - (F[a + 1] - 2 * F[a - 1] + F[a - 3]);
    const k = bend / (i === 2 ? 5 : 6);
    if (i > 2) { X[i - 2] -= k * cx; Y[i - 2] -= k * cy; }
    X[i - 1] += 2 * k * cx; Y[i - 1] += 2 * k * cy; X[i] -= k * cx; Y[i] -= k * cy;
  }
  for (let i = 1; i <= M; i++) {
    const ex = X[i] - X[i - 1], ey = Y[i] - Y[i - 1], l = Math.hypot(ex, ey);
    if (l < 1e-9) continue;
    if (l <= R.len[i]) continue;          // 縮んだ所(たるみ)は押し広げない(押し広げると、押されたひもがぎざぎざに折れる)
    const k = (l - R.len[i]) / l;
    if (i === 1) { X[i] -= ex * k; Y[i] -= ey * k; } else { X[i - 1] += ex * k * 0.5; Y[i - 1] += ey * k * 0.5; X[i] -= ex * k * 0.5; Y[i] -= ey * k * 0.5; }
  }
  if (fold > 0) for (let i = 2; i <= M; i++) {
    // 上限は、自由な形の折れより深くしない(毛先のカールなど、絵の真ん中の線がもともと深く折れている所を、押し広げない)
    const ex = X[i] - X[i - 2], ey = Y[i] - Y[i - 2], l = Math.hypot(ex, ey), l0 = Math.min((R.len[i] + R.len[i - 1]) * fold, Math.hypot(F[2 * i] - F[2 * i - 4], F[2 * i + 1] - F[2 * i - 3]));
    if (l >= l0 || l < 1e-9) continue;
    const k = (l - l0) / l;
    if (i === 2) { X[i] -= ex * k; Y[i] -= ey * k; } else { X[i - 2] += ex * k * 0.5; Y[i - 2] += ey * k * 0.5; X[i] -= ex * k * 0.5; Y[i] -= ey * k * 0.5; }
  }
}

// 節を、今のひもの通り道(折れ線)の上に、元の間隔の割合で並べ直す(ひもが通り道の上を滑る)。
// 長さを 1 つずつ直すだけだと、速い円に引っかかって全体がぴんと張った時に、伸びがひも全体に残る(直しが節 1 つずつしか伝わらない)。通り道の上で並べ直すと 1 回でそろう。
// 通り道がひもより長い時(張っている)= 元の長さどおりに並べる(先が引き上げられる)。短い時(たるんでいる)= 通り道の中に、同じ割合で縮めて並べる
// (たるみを先へ押し出すと、先の節が通り道の外へ飛ぶ。1 か所に寄せると、絵がそこだけつぶれる)
function slide(R) {
  const X = R.x, Y = R.y, M = R.M, tx = R.tx, ty = R.ty;
  let A = 0, S = 0;
  for (let i = 1; i <= M; i++) { A += Math.hypot(X[i] - X[i - 1], Y[i] - Y[i - 1]); S += R.len[i]; }
  const q = S > 1e-9 ? Math.min(1, A / S) : 1;
  let k = 1, s0 = 0, l = Math.hypot(X[1] - X[0], Y[1] - Y[0]), b = 0;          // k = 今いる折れ線の区間(節 k−1 → k)・s0 = その区間の始めまでの長さ・l = その区間の長さ・b = 節 i を置く所(根元からの長さ)
  for (let i = 1; i <= M; i++) {
    b += R.len[i] * q;
    while (k < M && b > s0 + l) { s0 += l; k++; l = Math.hypot(X[k] - X[k - 1], Y[k] - Y[k - 1]); }
    const f = l > 1e-9 ? Math.min(1, (b - s0) / l) : 0;
    tx[i] = X[k - 1] + (X[k] - X[k - 1]) * f; ty[i] = Y[k - 1] + (Y[k] - Y[k - 1]) * f;
  }
  for (let i = 1; i <= M; i++) { X[i] = tx[i]; Y[i] = ty[i]; }
}

// ひもを dt 秒進める。
//   F0・F1 = コマの始めと終わりの自由な場所 [x0, y0, x1, y1, …](節 M+1 個)。C0・C1 = コマの始めと終わりの円の並び [x, y, r, k, …](同じ順・同じ個数。k = 効き 0〜1)
//   opt = ROPE_DEFAULTS の上書き。work = 作業用の入れ物(省ける。毎コマ作らないため)
// 返す値 = このコマで円に触れたか
export function stepRope(R, dt, F0, F1, C0, C1, o, work) {
  const opt = { ...ROPE_DEFAULTS, ...o }, M = R.M, nc = C1.length;
  if (!(dt > 0)) return false;
  // 刻み: h 秒以下。円がいちばん小さい円の半径 × move より大きく動く時は、さらに割る
  let n = Math.max(1, Math.ceil(dt / opt.h - 1e-9)), far = 0, rmin = Infinity;
  const thin = radii(R, opt.radius);          // いちばん細い節の太さ(刻みは、いちばん小さい「円 + 節」に合わせる)
  for (let c = 0; c < nc; c += 4) {
    if (C0[c + 3] <= 0 && C1[c + 3] <= 0) continue;
    far = Math.max(far, Math.hypot(C1[c] - C0[c], C1[c + 1] - C0[c + 1]));
    rmin = Math.min(rmin, Math.max(C0[c + 2], C1[c + 2]) + thin);
  }
  if (!R.live && rmin === Infinity) return false;          // 円が無く、ずれも無い: 何もしない
  if (rmin < Infinity && rmin > 0) n = Math.max(n, Math.ceil(far / (opt.move * rmin) - 1e-9));
  const h = dt / n, om = 2 * Math.PI * opt.hz, K = om * om, Dm = 2 * opt.damping * om;
  const fold = opt.fold > 0 ? Math.cos(opt.fold * Math.PI / 360) : 0;
  const W = work || {}, F = W.F && W.F.length === F1.length ? W.F : (W.F = new Float64Array(F1.length)), C = W.C && W.C.length === nc ? W.C : (W.C = new Float64Array(nc));
  const X = R.x, Y = R.y, dx = R.dx, dy = R.dy, vx = R.vx, vy = R.vy, ox = R.ox, oy = R.oy, G = grips(R, C1);
  const give = opt.give && opt.give[1] > 0 ? opt.give : null, far1 = opt.pushMax > 0 ? opt.pushMax * h : 0;
  let touched = false;
  for (let s = 1; s <= n; s++) {
    const f = s / n;
    for (let i = 0; i < F.length; i++) F[i] = F0[i] + (F1[i] - F0[i]) * f;
    for (let i = 0; i < nc; i++) C[i] = C0[i] + (C1[i] - C0[i]) * f;
    shape(R, F, opt);
    // 効きを下げていた円が、ひもから離れたら(全部の半径で、どの節にも重ならない)効きを 1 に戻す。重なっている間は戻さない(急に当たり直して ひもが跳ばない)
    for (let c = 0; c < nc; c += 4) {
      if (G[c >> 2] >= 1) continue;
      let clear = true;
      if (C[c + 3] > 0) for (let i = 1; i <= M && clear; i++) {
        const re = (C[c + 2] + R.rad[i]) * R.w[i] * C[c + 3];
        if (re > 0 && Math.hypot(F[2 * i] + dx[i] - C[c], F[2 * i + 1] + dy[i] - C[c + 1]) < re - 1e-9) clear = false;
      }
      if (clear) G[c >> 2] = 1;
      // 効きが hold より下がった円は、ひもを放す: 効きをなめらかに 0 まで下げる(小さくなった円が ひもを押さえたままにならない。ひもは、ばねで元へ戻る)
      else if (G[c >> 2] < opt.hold && G[c >> 2] > 0) G[c >> 2] = Math.max(0, G[c >> 2] - h / opt.letGo);
    }
    if (!R.live) {
      // まだ何にも触れていない: 自由な場所の節が(効いている)円に入った時だけ、動かし始める(それまで D には触らない)
      let hit = false;
      for (let i = 1; i <= M && !hit; i++) if (R.w[i] > 0 && depthAt(F[2 * i], F[2 * i + 1], R.w[i], C, R.rad[i], G, 0) > 0) hit = true;
      if (!hit) continue;
      R.live = true;
    }
    // ばね: ずれを 0 へ(半陰的オイラー)
    for (let i = 1; i <= M; i++) {
      ox[i] = dx[i]; oy[i] = dy[i];
      vx[i] += h * (-K * dx[i] - Dm * vx[i]); vy[i] += h * (-K * dy[i] - Dm * vy[i]);
      X[i] = F[2 * i] + dx[i] + h * vx[i]; Y[i] = F[2 * i + 1] + dy[i] + h * vy[i];
    }
    X[0] = F[0]; Y[0] = F[1];
    // 長さ → 当たり をくり返す。最後は当たり(節は円の中に残らない)
    let hit = false;
    for (let it = 0; it < opt.iters; it++) { lengths(R, fold, F, opt.bend); if (collide(R, C, G, F, give)) hit = true; }
    // 仕上げ: 通り道の上で長さをそろえてから、もう一度当たり(slides 回)
    for (let it = 0; it < opt.slides; it++) { slide(R); if (collide(R, C, G, F, give)) hit = true; }
    if (hit) touched = true;
    // 上限: どの節も、自由な場所から give[1] より遠くへ行かない(円に押されていない節も、隣に引かれて出る事がある)
    if (give) for (let i = 1; i <= M; i++) {
      const ex = X[i] - F[2 * i], ey = Y[i] - F[2 * i + 1], e = Math.hypot(ex, ey);
      if (e > give[1]) { X[i] = F[2 * i] + ex * give[1] / e; Y[i] = F[2 * i + 1] + ey * give[1] / e; }
    }
    // 上限: 1 刻みに pushMax × 刻み より大きく動かない。いちばん動く節に合わせて、全部の節の動きを同じ割合で縮める(節ごとに切ると、隣との長さが狂う)
    if (far1) {
      let m = 0;
      for (let i = 1; i <= M; i++) m = Math.max(m, Math.hypot(X[i] - F[2 * i] - ox[i], Y[i] - F[2 * i + 1] - oy[i]));
      if (m > far1) { const q = far1 / m; for (let i = 1; i <= M; i++) { X[i] = F[2 * i] + ox[i] + (X[i] - F[2 * i] - ox[i]) * q; Y[i] = F[2 * i + 1] + oy[i] + (Y[i] - F[2 * i + 1] - oy[i]) * q; } }
    }
    // ひもが円をまたいで裂けた時は、その円が ひもを放す: 節が円の両側に分かれて寄り、間の 1 区間だけが元の長さの stretch 倍より伸びて、円(半径 + ひもの太さ)の中を 2px より深く通っている
    // (節はどれも円の外なのに、節の間の絵が円の中を通る = 腕を貫通して見える。どちらの側へも回り込めないので、押し続けても直らない)。効きを hold のすぐ下にして、放し始める
    if (opt.stretch > 0) for (let i = 1; i <= M; i++) {
      const ax = X[i - 1], ay = Y[i - 1], ex = X[i] - ax, ey = Y[i] - ay, l2 = ex * ex + ey * ey;
      if (l2 <= R.len[i] * R.len[i] * opt.stretch * opt.stretch || R.w[i] <= 0) continue;
      for (let c = 0; c < nc; c += 4) {
        if (C[c + 3] <= 0 || G[c >> 2] < opt.hold) continue;
        const u = Math.min(1, Math.max(0, ((C[c] - ax) * ex + (C[c + 1] - ay) * ey) / l2));
        if (Math.hypot(ax + ex * u - C[c], ay + ey * u - C[c + 1]) < (C[c + 2] + Math.max(0, Math.min(R.rad[i - 1], R.rad[i]))) * R.w[i] * C[c + 3] * G[c >> 2] - 2) G[c >> 2] = opt.hold - 1e-3;
      }
    }
    // 上限のせいで円の中に残った節がある円は、節が縁に来る所まで効きを下げる(その分だけ、円が ひもの手前を通る)
    for (let c = 0; c < nc; c += 4) {
      if (C[c + 3] <= 0 || G[c >> 2] <= 0) continue;
      for (let i = 1; i <= M; i++) {
        const re = (C[c + 2] + R.rad[i]) * R.w[i] * C[c + 3];
        if (re <= 0) continue;
        const d = Math.hypot(X[i] - C[c], Y[i] - C[c + 1]);
        if (d < re * G[c >> 2] - 1e-6) G[c >> 2] = d / re;
      }
    }
    // ずれと速さを書き戻す(位置の動きから速さを出す = 当たって止まった向きの速さは消える)
    let big = 0;
    for (let i = 1; i <= M; i++) {
      dx[i] = X[i] - F[2 * i]; dy[i] = Y[i] - F[2 * i + 1];
      let ax = (dx[i] - ox[i]) / h, ay = (dy[i] - oy[i]) / h;
      const v = Math.hypot(ax, ay);
      if (v > opt.vmax) { ax *= opt.vmax / v; ay *= opt.vmax / v; }
      vx[i] = ax; vy[i] = ay;
      big = Math.max(big, Math.abs(dx[i]), Math.abs(dy[i]), Math.min(v, opt.vmax) * 0.02);
    }
    // 触れていなくて、ずれも速さもほぼ 0 になったら、厳密な 0 に戻して休む
    if (!hit && big < 0.02) resetRope(R);
  }
  return touched;
}
