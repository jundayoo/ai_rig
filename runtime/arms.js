// 腕の関節(肩 → 肘 → 手首)の回転。下ろした姿の座標を、回した後の座標にする(rig.json の arms。F39)
// 角度は度。+ = 腕を体の外へ上げる向き(右腕 = 画面の左の腕は画面で時計回り、左腕は反時計回り)
const rot = (p, c, deg) => {
  const a = deg * Math.PI / 180, cs = Math.cos(a), sn = Math.sin(a), dx = p[0] - c[0], dy = p[1] - c[1];
  p[0] = c[0] + dx * cs - dy * sn; p[1] = c[1] + dx * sn + dy * cs;
};

// 袖の形(J.shape。道具 kf_arms.py shape が角度ごとの見本から測って書く): 肩の角度ごとに、腕の軸(肩 → axis)に直角な向きの
// 下の縁 lo・上の縁 hi(軸からの距離 px。外側が +)を持つ。下ろした形 rest の縁の間の割合を保ったまま、その角度の縁の間へ移す。
// 腕を上げると袖の布が下へたるんで太く見える・付け根が広がる、を見本どおりに出す(固い部品を回すだけだと細い棒のままになる)
const sstep = (a, b, x) => { const t = x <= a ? 0 : x >= b ? 1 : (x - a) / (b - a); return t * t * (3 - 2 * t); };
const at = (T, V, t) => {
  if (t <= T[0]) return V[0];
  const n = T.length - 1;
  if (t >= T[n]) return V[n];
  let i = 1; while (T[i] < t) i++;
  return V[i - 1] + (V[i] - V[i - 1]) * (t - T[i - 1]) / (T[i] - T[i - 1]);
};
export function shapeWarp(x, y, J, angle, out, wm) {
  out[0] = x; out[1] = y;
  const S = J.shape;
  if (!S || !(angle > 0) || !S.keys.length) return out;
  const sx = J.shoulder[0], sy = J.shoulder[1], vx = S.axis[0] - sx, vy = S.axis[1] - sy, L = Math.hypot(vx, vy);
  const ux = vx / L, uy = vy / L, sg = J.side === 'l' ? -1 : 1, nx = -uy * sg, ny = ux * sg;      // n = 軸に直角で外側が +
  const t = ((x - sx) * ux + (y - sy) * uy) / L, n0 = (x - sx) * nx + (y - sy) * ny;
  let n = n0;
  // 重み: wm があればそれ(袖の層 = 付け根の線から入った深さ。線の上は 0)。無ければ、付け根と先で弱める(fade)
  const w = wm !== undefined ? wm : sstep(S.fade.root[0], S.fade.root[1], t) * (1 - sstep(S.fade.tip[0], S.fade.tip[1], t));
  if (w <= 0) return out;
  // 角度の前後の見本(0 度 = 下ろした形)
  let k = 0; while (k < S.keys.length && S.keys[k].angle < angle) k++;
  const A = k === 0 ? { angle: 0, lo: S.rest.lo, hi: S.rest.hi } : S.keys[k - 1], B = S.keys[Math.min(k, S.keys.length - 1)];
  const f = B.angle > A.angle ? Math.min(1, (angle - A.angle) / (B.angle - A.angle)) : 1;
  // S.gainLo / S.gainHi(0〜1。無ければ S.gain、それも無ければ 1): 見本から測った縁(下の縁 lo・上の縁 hi)を、下ろした形の縁からどれだけ動かすか。
  //   見本(生成した絵)の袖はたるんで太い。そのまま合わせる(1)と、上げた腕の上腕が前腕より太くなる(肩 125 度で袖の筒の +75%)
  //   S.gainT [t0, t1]: 効かせ方を弱めるのは付け根から t0 まで。t0 → t1 で 1(見本どおり)へ戻す = 前腕と袖口の側は見本の形のまま(見本は、袖口の上の布のたまりを平らにする。
  //   ここまで弱めると、たまりの段が立って、前腕の輪郭に角が出る)
  const gT = S.gainT ? sstep(S.gainT[0], S.gainT[1], t) : 0, g0L = S.gainLo !== undefined ? S.gainLo : S.gain !== undefined ? S.gain : 1, g0H = S.gainHi !== undefined ? S.gainHi : S.gain !== undefined ? S.gain : 1;
  const gL = g0L + (1 - g0L) * gT, gH = g0H + (1 - g0H) * gT;
  const rl = at(S.t, S.rest.lo, t), rh = at(S.t, S.rest.hi, t);
  const loK = at(S.t, A.lo, t) + (at(S.t, B.lo, t) - at(S.t, A.lo, t)) * f, hiK = at(S.t, A.hi, t) + (at(S.t, B.hi, t) - at(S.t, A.hi, t)) * f;
  const lo = rl + (loK - rl) * gL; let hi = rh + (hiK - rh) * gH;
  // S.hiFloor { px, from: [a0, a1](度), t: [t0, t1] }: 腕を高く上げた時(a0 → a1 度)、付け根(t0 まで全部・t1 で 0)の上の縁を、下ろした形より px だけ外に保つ。
  //   いちばん高い見本(163 度)の上の縁は、下ろした形より内側(17 → 5px)にある。そのまま寄せると、肩の点のすぐ横(胴の絵の袖ぐりの切り欠き)を袖がおおえず、穴があく
  let hiF = 0;
  if (S.hiFloor) { hiF = S.hiFloor.px * sstep(S.hiFloor.from[0], S.hiFloor.from[1], angle) * (1 - sstep(S.hiFloor.t[0], S.hiFloor.t[1], t)); if (hi < rh + hiF) hi = rh + hiF; }
  // 縁の間は割合を保って移す。縁より外の点(袖の付け根の下敷きなど、袖の絵から離れた所)は、縁の動きを 30px 先で 0 まで弱める
  // (縁の外まで同じ式で延ばすと、離れた点ほど大きく動いて、回した時に脇からとがって飛び出す)
  const map = (lo0, hi0, m, lo, hi) => {
    const far = n < lo0 ? lo0 - n : n > hi0 ? n - hi0 : 0, kk = (hi - lo) / (hi0 - lo0);
    if (!far) return lo + (n - lo0) / (hi0 - lo0) * (hi - lo);
    const sgn = n < lo0 ? -1 : 1, e0 = sgn < 0 ? lo0 : hi0, e1 = sgn < 0 ? lo : hi;
    if (!m) return n + (e1 - e0) * Math.max(0, 1 - far / 30);
    // m = S.edge(px): 縁から外へこの px までは、縁の内側と同じ傾きのまま延ばし、その先でなめらかに弱める。縁のすぐ外で式を切り替えると、
    // 縁をまたぐ網の升(8px)の中で傾きが折れて、升ごとに輪郭が 2〜5px 波打つ(F39 肩の上の縁のギザギザ)。弱める幅は、点の並びが裏返らない長さ(ずれの 2.5 倍)
    if (far <= m) return e1 + sgn * far * kk;
    const D = (e1 - e0) * sgn + m * (kk - 1), F = Math.max(30, Math.abs(D) * 2.5), u = Math.min(1, (far - m) / F);
    return n + sgn * D * (1 - u) * (1 - u);
  };
  // S.edgeAll(true = S.edge と同じ px・数 = その px): 前腕と袖口の側(33px おきの縁を使う所)でも、縁の外 S.edge px までは縁の内側と同じ傾きで延ばす(2026-11-26)。33px おきの縁は本当の袖の縁から数 px ずれるので、
  // 縁で式を切り替えると、袖の絵の中で傾きが折れて、網の升(8px)ごとに輪郭が歯のように波打つ(肩を 115 度から先へ上げると、袖の胴側の縁がギザギザになる)
  let n2 = map(rl, rh, S.edgeAll ? (S.edgeAll === true ? S.edge || 0 : S.edgeAll) : 0, lo, hi);
  // rest.fine(道具 kf_arms.py shapefine が書く。t0 から dt おきの、下ろした形の細かい縁)と S.edge は、付け根から fade [始め, 終わり](t)まで使う(その先 = 肘から先は前の式のまま)。
  // 33px おきの rest.lo / hi は、縁が急に変わる所(肩の下敷きの円 → 袖の縁)を斜めにつないでしまい、そこの袖の縁が見本の縁まで届かない(F39 脇の下の段)
  const Fn = S.rest.fine, g = Fn ? 1 - sstep(Fn.fade[0], Fn.fade[1], t) : 0;
  if (g > 0) {
    const q = Math.min(Fn.lo.length - 1, Math.max(0, (t - Fn.t0) / Fn.dt)), i = Math.min(Fn.lo.length - 2, Math.floor(q)), f2 = q - i;
    const l0 = Fn.lo[i] + (Fn.lo[i + 1] - Fn.lo[i]) * f2, h0 = Fn.hi[i] + (Fn.hi[i + 1] - Fn.hi[i]) * f2;
    // いちばん小さい見本の角度までは、細かい縁そのもの(= 動かない)から見本の縁へ向かう(33px おきの縁から始めると、腕を少し動かしただけで形が跳ぶ)
    n2 += (map(l0, h0, S.edge || 0, l0 + ((k === 0 ? l0 + (at(S.t, B.lo, t) - l0) * f : loK) - l0) * gL, Math.max(h0 + hiF, h0 + ((k === 0 ? h0 + (at(S.t, B.hi, t) - h0) * f : hiK) - h0) * gH)) - n2) * g;
  }
  const d = (n2 - n0) * w;
  // len: 袖の長さの比(腕を上げると袖が腕に沿って短く見える)。軸に沿って縮める
  const l0 = A.len === undefined ? 1 : A.len, l1 = B.len === undefined ? 1 : B.len, len = l0 + (l1 - l0) * f;
  const dt = (len - 1) * Math.max(0, t) * L * w * (S.gain === undefined ? 1 : S.gain);
  out[0] = x + nx * d + ux * dt; out[1] = y + ny * d + uy * dt;
  return out;
}

// 袖の形の下の縁(軸からの距離 px。内側が −)を、肩の角度 angle・軸に沿った位置 t で返す(見本の間をつなぐ。rest.fine は見ない)。脇の線(J.armpit.lo = 'shape')が使う
export function shapeLo(J, angle, t) {
  const S = J.shape;
  if (!S) return 0;
  const rl = at(S.t, S.rest.lo, t);
  if (!(angle > 0) || !S.keys.length) return rl;
  let k = 0; while (k < S.keys.length && S.keys[k].angle < angle) k++;
  const A = k === 0 ? { angle: 0, lo: S.rest.lo } : S.keys[k - 1], B = S.keys[Math.min(k, S.keys.length - 1)];
  const f = B.angle > A.angle ? Math.min(1, (angle - A.angle) / (B.angle - A.angle)) : 1;
  const gT = S.gainT ? sstep(S.gainT[0], S.gainT[1], t) : 0, g0 = S.gainLo !== undefined ? S.gainLo : S.gain !== undefined ? S.gain : 1;
  return rl + (at(S.t, A.lo, t) + (at(S.t, B.lo, t) - at(S.t, A.lo, t)) * f - rl) * (g0 + (1 - g0) * gT);
}

// 脇の布(J.web。道具 kf_arms.py shape が見本から測って書く): 腕を上げると、袖の付け根の布に引かれて胴の横の線が外へ出る。
// 胴の点 (x, y) の横の動き(px)を返す。行 y ごとに 胴の縁の x(edge)と、角度ごとの外へ出る量(keys[].d)を持つ。
// 縁の点は全部の量・縁から width だけ内側で 0(その間の布が伸びる)。縁より外の点(輪郭の線)は縁と同じ量
export function webShift(x, y, J, angle) {
  const Wb = J.web;
  if (!Wb || !(angle > 0) || !Wb.keys.length) return 0;
  const Y = Wb.y, n = Y.length - 1;
  if (y < Y[0] || y > Y[n]) return 0;
  let k = 0; while (k < Wb.keys.length && Wb.keys[k].angle < angle) k++;
  const A = k === 0 ? null : Wb.keys[k - 1], B = Wb.keys[Math.min(k, Wb.keys.length - 1)];
  const a0 = A ? A.angle : 0, f = B.angle > a0 ? Math.min(1, (angle - a0) / (B.angle - a0)) : 1;
  // Wb.gain(0〜1。無ければ 1): 見本から測った「外へ出る量」をどれだけ効かせるか。そのまま(1)だと、腕を上げた時に胴の横の線が 100px 外へ出て、胸の横が丸く膨らむ
  const d0 = A ? at(Y, A.d, y) : 0, d = (d0 + (at(Y, B.d, y) - d0) * f) * (Wb.gain === undefined ? 1 : Wb.gain);
  const sg = J.side === 'l' ? -1 : 1, inward = (x - at(Y, Wb.edge, y)) * sg;            // 縁から内側へ何 px か
  const w = inward <= 0 ? 1 : inward >= Wb.width ? 0 : 1 - inward / Wb.width;
  return -sg * d * w + 0;       // + 0: −0 を 0 にそろえる
}

// 付け根の線(折れ線。上から下)から、袖の側へ入った深さ px(胴の側は −)。sg = 右腕 1・左腕 −1(右腕は線の画面左が袖)
function seamDepth(x, y, L, sg, pitK = 1) {
  let best = Infinity, sign = 1, below = false;
  for (let i = 0; i + 1 < L.length; i++) {
    const ax = L[i][0], ay = L[i][1], bx = L[i + 1][0], by = L[i + 1][1], dx = bx - ax, dy = by - ay;
    const raw = ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy), t = raw < 0 ? 0 : raw > 1 ? 1 : raw;
    // 線の端より先は、端の点からの距離。線の下の端(脇)より下は、どちら側でも袖(脇の下の袖は、脇の点から離れるほど大きく回る = 胴へ布が張らない)
    const d = Math.hypot(x - (ax + dx * t), y - (ay + dy * t));
    if (d < best) { best = d; below = i + 2 === L.length && raw > 1; sign = below || (dx * (y - ay) - dy * (x - ax)) * sg >= 0 ? 1 : -1; }
  }
  // pitK: 脇より下は、深さを pitK 倍に数える(blend.pit px で全部回る)
  return best * sign * (below ? pitK : 1);
}

// 肩の扇(J.blend.fan { full: [内, 外](度), rise: 度 }。F39 脇の段差・肩の上のギザギザ): 肩で回る量を、腕の軸に沿った位置ではなく「肩の点から見た向き」で決める。
//   向き = 腕の軸(肩 → 肘)から測った角度(外側が +)。full の間は全部回る(= 固い腕)。full[0] から内側へ rise 度の間で 0 まで下がる(脇。ここは扇のように伸びる)。
//   full[1] から外側は、残りの向き全部(肩の上 → 首 → 胴の中)を使って、まっすぐ 0 まで下がる(ここは縮む側。幅が回す角度より広ければ、網が裏返らない)。
//   軸に沿った位置で決める前の式は、縮む側(肩の上)で網が折り重なって縁がギザギザになり、胴の下に隠れていた下敷きが半分だけ回って脇の下に段を作った。
//   warped: true = 向きを「袖の形(shapeWarp)をかけた後の位置」で測る(2026-11-26)。かける前の位置で測ると、肩の点のそばで袖の形に大きく横へ動いた点が、
//   動く前の向きの量で回るので、隣の点と回る量の順が入れ替わって網が折り重なり、そこの模様が斜めに断たれる(肩 45 度から先)。かけた後の位置で測れば、扇の中の順は入れ替わらない
//   腕を内へ回す時(角度が −)は、別の配り方(fan.neg { full, rise }。無ければ full [-20, 60]・rise 90)。r0 = 肩の点のすぐそば(px)は、向きに依らず半分に寄せる(点の上で量が飛ばない)
export function fanWeight(dx, dy, J, th, s) {
  const F = J.blend.fan, ux = J.elbow[0] - J.shoulder[0], uy = J.elbow[1] - J.shoulder[1];
  let phi = Math.atan2((dx * -uy + dy * ux) * s, dx * ux + dy * uy) * 180 / Math.PI;      // 外側が +
  const f0 = F.full[0], z = f0 - F.rise;
  if (phi < z) phi += 360;
  let w;
  if (th < 0) {
    // 腕を内へ回す時(角度が −。顔の前へ手を持っていく仕草): 肩の点より上(付け根 = フードの下の下敷き)は回さない(回すと、フードの下から肩の外へ黒いかたまりが出る)。
    // 腕の向き full の間は全部。外側は rise 度で 0 へ(ここは伸びる側)。内側は 0 の向き z まで、まっすぐ下がる(縮む側。幅 95 度 ≧ 回す角度 60 度 × 1.15)
    const N = F.neg || { full: [-20, 60], rise: 90 }, n0 = N.full[0], n1 = N.full[1];
    w = phi < n0 ? (phi - z) / (n0 - z) : phi <= n1 ? 1 : 1 - sstep(n1, n1 + N.rise, phi);
  } else {
    // 縮む側の幅(full[1] → 0 になる向き)は、いつも回す角度の 1.15 倍以上にする(足りない時は full[1] を手前へ寄せる = 網が裏返らない)
    const f1 = Math.max(f0, Math.min(F.full[1], z + 360 - 1.15 * th));
    w = phi < f0 ? sstep(z, f0, phi) : phi <= f1 ? 1 : Math.max(0, 1 - (phi - f1) / (z + 360 - f1));
  }
  const r0 = F.r0 === undefined ? 12 : F.r0, r = Math.hypot(dx, dy);
  return r >= r0 ? w : 0.5 + (w - 0.5) * sstep(0, r0, r);
}

// seg: 'sleeve'(腕ごと 1 枚の長袖)| 'limb'(素肌の腕)| 'cloth'(素肌の腕にかぶる袖)| 'hand'(手)| 'upper'(上腕)| 'fore'(前腕)。J: { side: 'r' | 'l', shoulder, elbow, wrist, blend }。ang: { shoulder, elbow, wrist, short }
// 'sleeve' = 上腕と前腕を分けない 1 枚の袖。肩と肘のまわりで、回る量を少しずつ変える(J.blend.shoulder / elbow = 関節から前後この px の間で 0 → 全部)。
//   関節からの距離は変えずに回る向きだけ変わるので、布は縮まずにしなる。別々の部品を重ねないので継ぎ目が無い。
//   肩より付け根側は回らない = 袖の付け根は胴にくっついたまま。肘より先は固い前腕と同じ所へ行く = 手とつながる
// 'upper' / 'fore' = 固い部品として回す(手・点検・古い形のため)
export function armPoint(x, y, seg, J, ang, out) {
  // 画面の座標は y が下向き = rot の + は見た目で時計回り。右腕は +、左腕は −
  // 下ろした姿の座標のまま 手首 → 肘 → 肩 の順に回す(先の関節から回すと、親の回転に子がついて行く)
  const s = J.side === 'l' ? -1 : 1, p = [x, y];
  const cloth = seg === 'cloth', limb = seg === 'limb', soft = seg === 'sleeve' || cloth || limb;
  // 肩で回る量: 付け根の線(J.seam = 袖と胴の境の線。上から下)があれば、線から袖の側へ入った深さで決める(線の上と胴の側は 0 = 胴にくっついたまま)
  const wseam = (cloth || seg === 'sleeve') && J.seam ? sstep(0, J.blend.shoulder, seamDepth(x, y, J.seam, s, J.blend.pit ? J.blend.shoulder / J.blend.pit : 1)) : 1;
  // 袖の形(回す前の座標で)。cloth = 素肌の腕にかぶる袖の層(形と長さを付け根の線からの深さでかける) / sleeve・upper・fore = 腕ごと袖の長袖
  if (J.shape && cloth) shapeWarp(x, y, J, ang.shoulder, p, wseam);
  else if (J.shape && !limb && seg !== 'hand') shapeWarp(x, y, J, ang.shoulder, p);
  if (seg === 'hand') rot(p, J.wrist, s * ang.wrist);
  const fx = J.wrist[0] - J.elbow[0], fy = J.wrist[1] - J.elbow[1], f2 = fx * fx + fy * fy;      // 前腕の軸(肘 → 手首)
  let af = ((p[0] - J.elbow[0]) * fx + (p[1] - J.elbow[1]) * fy) / f2;                            // 肘から手首へ何割か(回す前)
  let we = 1, ws = 1;
  if (soft) {
    const B = J.blend, ux = J.elbow[0] - J.shoulder[0], uy = J.elbow[1] - J.shoulder[1], ul = Math.hypot(ux, uy);
    we = cloth ? 0 : sstep(-B.elbow, B.elbow, af * Math.sqrt(f2));          // 袖(cloth)は肘では曲がらない
    // 肘の折れる側は、深く曲げたら固く重ねる(B.rigid { from: [a0, a1](度), side: px }。レイヤーの arm.rigid = 'upper' | 'fore' が ang.rigid に来る。2026-11-26 じゅん「基本角があったらおかしいからね」)。
    //   1 枚の布として曲げると、折れる側(前腕が倒れていく側)は 100 度あたりから網が折り重なって、そこの模様がしずく形にちぎれる・輪になる。
    //   折れる側だけ、上腕側の絵は回さず(0)・前腕側の絵は全部回して(1)、前腕を上腕の上に重ねる(本物の布の折れ目と同じ = 模様は前腕の縁の下へ入る)。
    //   伸びる側(肘の外)は今までどおり 1 枚の布のまま(2 枚の絵は同じ動きで重なる = 継ぎ目が無い・肘の外は丸い)。浅い角度(a0 まで)も今までどおり。
    //   折れる側か伸びる側かは、前腕の軸からの横の位置で決め、軸の前後 side px でなめらかに移る
    if (ang.rigid && !cloth && B.rigid) {
      const k = sstep(B.rigid.from[0], B.rigid.from[1], Math.abs(ang.elbow));
      if (k > 0) {
        const fl = Math.sqrt(f2), nl = ((p[0] - J.elbow[0]) * -fy + (p[1] - J.elbow[1]) * fx) / fl * s * Math.sign(ang.elbow);      // + = 折れる側
        const kk = k * sstep(-B.rigid.side, B.rigid.side, nl);
        we += ((ang.rigid === 'fore' ? 1 : 0) - we) * kk;
        // 折れる側では、肘の線をこえて重ねてある分(上腕側の絵の、線より先・前腕側の絵の、線より手前)を、肘の線の上へたたむ。
        // 残すと、160 度から先で、上腕側の絵の端が前腕の縁の外へ三角にはみ出す(前腕が真後ろへたたまれると、線より先の分だけ横へずれる)
        if (ang.rigid === 'fore' ? af < 0 : af > 0) { p[0] -= kk * af * fx; p[1] -= kk * af * fy; af *= 1 - kk; }
        // tuck(px): 深くたたんだ時(a1 → 150 度)、上腕側の絵の折れる側の縁を、この px だけ軸の方へ寄せる(肩の近くでは 0)。前腕は上腕の真上に重なるが、袖の太さは場所で違うので、
        // 寄せないと、上腕側の袖の縁(と模様)が前腕の縁の外へ数 px のぞいて、切れ端に見える
        if (ang.rigid === 'upper' && B.rigid.tuck) {
          // 寄せる所は、下ろした姿の座標で決める(袖の形で動いた後の位置で決めると、腕の軸の上の点まで寄って、骨が曲がる)。肘に近い側だけ(上腕のまん中より肩の側は寄せない = 上腕の太さは変えない)
          const gx0 = J.elbow[0] - J.shoulder[0], gy0 = J.elbow[1] - J.shoulder[1], u = ((x - J.shoulder[0]) * gx0 + (y - J.shoulder[1]) * gy0) / (gx0 * gx0 + gy0 * gy0), sg = s * Math.sign(ang.elbow);
          const nl0 = ((x - J.elbow[0]) * -fy + (y - J.elbow[1]) * fx) / fl * sg;
          const d = B.rigid.tuck * sstep(B.rigid.from[1], 150, Math.abs(ang.elbow)) * sstep(B.rigid.side, 3 * B.rigid.side, nl0) * sstep(0.5, 0.8, u);
          p[0] -= -fy / fl * sg * d; p[1] -= fx / fl * sg * d;
        }
      }
    }
    // 素肌の腕(limb)は肩で全部回る(付け根は袖と胴の下に隠れる)。袖は付け根の線からの深さ。線が無い長袖は、腕の軸に沿った位置で決める
    ws = limb ? 1 : J.seam ? wseam : B.fan ? fanWeight((B.fan.warped ? p[0] : x) - J.shoulder[0], (B.fan.warped ? p[1] : y) - J.shoulder[1], J, ang.shoulder, s) : sstep(-B.shoulder, B.shoulder, ((p[0] - J.shoulder[0]) * ux + (p[1] - J.shoulder[1]) * uy) / ul);
  }
  // short(0〜1): 前腕がこちら(見ている人の方)へ向いて短く見える分。前腕は肘 → 手首の向きにだけ縮め、手は形を変えずに手首について行く。
  // lift(0〜1): 上腕が手前へ向いて短く見える分(肘が肩へ寄る = 上がって見える)。肘から先は形を変えずについて行く。
  // J.bend(道具 kf_arms.py bend が肘を曲げた見本から測って書く): 肘の角度ごとの short・lift。肘を曲げると自動で足す
  //   (人の腕は、肘を曲げると前腕が手前へ来る。足さないと、前腕が真横へ大きく振れて、見本と合わない・画面の外へ出る)
  let sh = ang.short || 0, lf = ang.lift || 0;
  // J.shorten { upper, fore }(0〜1): 腕そのものを短くする割合(いつも効く。F39。描き足した腕が体に対して約 2 割長かった)。上腕は肩 → 肘の向きに、前腕は肘 → 手首の向きに縮める
  // from [a0, a1](度): 腕を下ろした姿(元の絵。じゅんの OK 済みの見た目)は変えない。肩か肘を a0 → a1 度動かす間に、短くする量を 0 → 全部 へ
  if (J.shorten) { const F = J.shorten.from, k = F ? sstep(F[0], F[1], Math.max(Math.abs(ang.shoulder), Math.abs(ang.elbow))) : 1; sh += (J.shorten.fore || 0) * k; lf += (J.shorten.upper || 0) * k; }
  if (J.bend) { const e = Math.abs(ang.elbow); sh = Math.min(0.85, sh + at(J.bend.angle, J.bend.short, e)); lf = Math.min(0.7, lf + at(J.bend.angle, J.bend.lift, e)); }
  const gx = J.elbow[0] - J.shoulder[0], gy = J.elbow[1] - J.shoulder[1];                         // 上腕の軸(肩 → 肘)
  const au = seg === 'hand' ? 1 : Math.min(1, Math.max(0, ((p[0] - J.shoulder[0]) * gx + (p[1] - J.shoulder[1]) * gy) / (gx * gx + gy * gy)));
  if (sh && seg !== 'upper') {
    const a = seg === 'hand' ? 1 : soft ? Math.max(0, af) : af;
    p[0] -= sh * a * fx; p[1] -= sh * a * fy;
  }
  if (seg !== 'upper') rot(p, J.elbow, s * ang.elbow * we);
  if (lf) { p[0] -= lf * au * gx; p[1] -= lf * au * gy; }
  rot(p, J.shoulder, s * ang.shoulder * ws);
  // 脇の布をまっすぐ張る(J.armpit { anchor: [dx, dy], aw: px, lo: px, from: [a0, a1](度) }。2026-11-26 じゅん「胸の横らへんが膨らむけどわざと?」「手を上にあげると膨らむの」)。
  //   腕を上げた時の脇は、袖の下の線(肩から aw px 先・軸から lo px の点 A)と、胴の横の点 T(肩の点 + anchor。右腕の向き。左腕は dx を裏返す)を結ぶまっすぐな線にする。
  //   A の角は round px で丸める(とがらせない)。この線より外へ出た袖の点(腕と一緒に回った付け根の下敷きの円・袖の下の布)を、線に直角な向きに、線の上まで寄せる(a0 → a1 度で全部)。
  //   寄せないと、下敷き(下ろした姿では胴の前の絵に隠れている半径 96px の円)が脇の下へ丸く出て、脇〜胸の横が前腕より太い黒いかたまりになる。本物は、脇の布が胴へ引かれて細くなる。
  //   前は、この丸みを袖の形(shape の下の縁)と脇の布(web = 胴の横の線を外へ出す)でさらに太らせて隠していた
  //   2026-11-26 じゅん「まだ前の方がいいかも 腕が細くなりすぎ 胸の横を少し膨らませなければいいだけやん」: 袖の形は見本どおりに戻し、lo = 'shape'(A を見本の下の縁の上に置く)で付け根の側だけ詰める
  if (J.armpit && soft && !limb && ang.shoulder > J.armpit.from[0]) {
    const Ap = J.armpit, gl = Math.hypot(gx, gy), ax0 = ((x - J.shoulder[0]) * gx + (y - J.shoulder[1]) * gy) / gl, rd = Ap.round || 1;
    if (ax0 < Ap.aw + rd) {
      const sx0 = J.shoulder[0], sy0 = J.shoulder[1];
      // lo = 'shape': A を、その角度の袖の形の下の縁(見本どおりの太さ)の上に置く = aw から先の腕の太さは変えず、付け根の側だけを線へ詰める(2026-11-26 じゅん「腕が細くなりすぎ」)
      const loA = Ap.lo === 'shape' ? shapeLo(J, ang.shoulder, Ap.aw / Math.hypot(J.shape.axis[0] - sx0, J.shape.axis[1] - sy0)) - (Ap.pad || 0) : Ap.lo;
      const A1 = [sx0 + gx / gl * Ap.aw + s * gy / gl * -loA, sy0 + gy / gl * Ap.aw - s * gx / gl * -loA];      // 袖の下の線の上の点 A(下ろした姿)
      rot(A1, J.shoulder, s * ang.shoulder);
      // anchorHi { at: [dx, dy], from: [a0, a1](度) }: 真上近くまで上げた時だけ、胴の横の点 T を下へずらす(170 度では、A と T を結ぶ線が肩の点のすぐそばを通り、付け根の模様の端まで詰めてしまう)
      const kh = Ap.anchorHi ? sstep(Ap.anchorHi.from[0], Ap.anchorHi.from[1], ang.shoulder) : 0, an0 = Ap.anchor[0] + (kh ? (Ap.anchorHi.at[0] - Ap.anchor[0]) * kh : 0), an1 = Ap.anchor[1] + (kh ? (Ap.anchorHi.at[1] - Ap.anchor[1]) * kh : 0);
      const ax = A1[0] - sx0, ay = A1[1] - sy0, tx = s * an0, ty = an1, el = Math.hypot(tx - ax, ty - ay);
      if (el > 1) {
        const ex = (tx - ax) / el, ey = (ty - ay) / el;
        // 線に直角で、袖の下の側(下ろした姿で胴の側)へ向かう向き = 外。肩の点のある側を内と決めると、真上近くで線が肩の点をまたいだ時に内と外が入れ替わって、腕ごと詰めてしまう
        const N0 = [sx0 + s * gy / gl, sy0 - s * gx / gl]; rot(N0, J.shoulder, s * ang.shoulder);
        let nx2 = -ey, ny2 = ex; if ((N0[0] - sx0) * nx2 + (N0[1] - sy0) * ny2 < 0) { nx2 = -nx2; ny2 = -ny2; }
        // 肩の点は、線の内側に margin px 以上入れておく(真上近くでは A と T を結ぶ線が肩の点のすぐそばを通り、付け根の模様の端まで詰めてしまう。足りない分だけ、線を外へ平行にずらす)
        const dS = ax * nx2 + ay * ny2, sh2 = Ap.margin ? Math.max(0, Ap.margin - dS) : 0;
        const vx = p[0] - sx0 - ax, vy = p[1] - sy0 - ay, sl = vx * ex + vy * ey, d = vx * nx2 + vy * ny2 - sh2, bw = Ap.band || 8;
        if (d > -bw) {
          // 線の手前 band px から先を、線へ向かってなめらかに詰める(線に直角な向きにだけ動かす = 点の順番は入れ替わらない = 網が裏返らない)。少しだけ傾き(0.02)を残す
          const d2 = -bw + bw * (1 - Math.exp(-(d + bw) / bw)) + 0.02 * (d + bw);
          // 効かせる量: 角度(a0 → a1)× 線に沿った位置(A の手前 round px → 先 round px でなめらかに = A の角が丸くなる)× 腕に沿った位置(肩から aw → aw + round で 0 = 前腕には効かせない)
          const k2 = sstep(Ap.from[0], Ap.from[1], ang.shoulder) * sstep(-rd, rd, sl) * (1 - sstep(Ap.aw, Ap.aw + rd, ax0));
          p[0] += nx2 * (d2 - d) * k2; p[1] += ny2 * (d2 - d) * k2;
        }
      }
    }
  }
  out[0] = p[0]; out[1] = p[1];
  return out;
}

// 手の差し替え: v = 0(下ろした手)・+1(開いた手)・−1(ピース)。間は下ろした手と入れ替えながらつなぐ(合計はいつも 1)
// 開いた手とピースを数字の上で隣に置かない(0・1・2 と並べると、下ろした手 → ピース の途中で開いた手が出てしまう)
export function handAlpha(v, hand) {
  return hand === 'rest' ? 1 - Math.min(1, Math.abs(v)) : Math.min(1, Math.max(0, hand === 'open' ? v : -v));
}
