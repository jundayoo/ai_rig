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
  const t = ((x - sx) * ux + (y - sy) * uy) / L, n = (x - sx) * nx + (y - sy) * ny;
  // 重み: wm があればそれ(袖の層 = 付け根の線から入った深さ。線の上は 0)。無ければ、付け根と先で弱める(fade)
  const w = wm !== undefined ? wm : sstep(S.fade.root[0], S.fade.root[1], t) * (1 - sstep(S.fade.tip[0], S.fade.tip[1], t));
  if (w <= 0) return out;
  // 角度の前後の見本(0 度 = 下ろした形)
  let k = 0; while (k < S.keys.length && S.keys[k].angle < angle) k++;
  const A = k === 0 ? { angle: 0, lo: S.rest.lo, hi: S.rest.hi } : S.keys[k - 1], B = S.keys[Math.min(k, S.keys.length - 1)];
  const f = B.angle > A.angle ? Math.min(1, (angle - A.angle) / (B.angle - A.angle)) : 1;
  const lo = at(S.t, A.lo, t) + (at(S.t, B.lo, t) - at(S.t, A.lo, t)) * f, hi = at(S.t, A.hi, t) + (at(S.t, B.hi, t) - at(S.t, A.hi, t)) * f;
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
  let n2 = map(at(S.t, S.rest.lo, t), at(S.t, S.rest.hi, t), 0, lo, hi);
  // rest.fine(道具 kf_arms.py shapefine が書く。t0 から dt おきの、下ろした形の細かい縁)と S.edge は、付け根から fade [始め, 終わり](t)まで使う(その先 = 肘から先は前の式のまま)。
  // 33px おきの rest.lo / hi は、縁が急に変わる所(肩の下敷きの円 → 袖の縁)を斜めにつないでしまい、そこの袖の縁が見本の縁まで届かない(F39 脇の下の段)
  const Fn = S.rest.fine, g = Fn ? 1 - sstep(Fn.fade[0], Fn.fade[1], t) : 0;
  if (g > 0) {
    const q = Math.min(Fn.lo.length - 1, Math.max(0, (t - Fn.t0) / Fn.dt)), i = Math.min(Fn.lo.length - 2, Math.floor(q)), f2 = q - i;
    const l0 = Fn.lo[i] + (Fn.lo[i + 1] - Fn.lo[i]) * f2, h0 = Fn.hi[i] + (Fn.hi[i + 1] - Fn.hi[i]) * f2;
    // いちばん小さい見本の角度までは、細かい縁そのもの(= 動かない)から見本の縁へ向かう(33px おきの縁から始めると、腕を少し動かしただけで形が跳ぶ)
    n2 += (map(l0, h0, S.edge || 0, k === 0 ? l0 + (at(S.t, B.lo, t) - l0) * f : lo, k === 0 ? h0 + (at(S.t, B.hi, t) - h0) * f : hi) - n2) * g;
  }
  const d = (n2 - n) * w;
  // len: 袖の長さの比(腕を上げると袖が腕に沿って短く見える)。軸に沿って縮める
  const l0 = A.len === undefined ? 1 : A.len, l1 = B.len === undefined ? 1 : B.len, len = l0 + (l1 - l0) * f;
  const dt = (len - 1) * Math.max(0, t) * L * w;
  out[0] = x + nx * d + ux * dt; out[1] = y + ny * d + uy * dt;
  return out;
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
  const d0 = A ? at(Y, A.d, y) : 0, d = d0 + (at(Y, B.d, y) - d0) * f;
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
  // 'patch' = 前腕に貼る絵(手前へ伸びる袖など、その姿専用に描いた前腕の絵。rig.json の layers の arm { seg: 'patch' }。絵は source/hands3d/make_clapsleeve.py):
  //   下ろした姿の 肘 → 手首 の軸に対する位置(軸に沿って何割か・軸から直角に何 px か)を保って、今の 肘 → 手首 の軸へ写す。軸に沿っては前腕の見えている長さに合わせて伸び縮みし、直角の向きは変えない。
  //   袖の形の変形(shapeWarp)・肩と肘のしなり はかけない = 絵は肘と手首の 2 点にだけ付いて行く
  if (seg === 'patch') {
    const a0 = { shoulder: ang.shoulder, elbow: ang.elbow, wrist: 0, short: ang.short, lift: ang.lift };
    const w = armPoint(J.wrist[0], J.wrist[1], 'hand', J, a0, [0, 0]), e = armPoint(J.elbow[0], J.elbow[1], 'limb', J, a0, [0, 0]);
    const ax = J.wrist[0] - J.elbow[0], ay = J.wrist[1] - J.elbow[1], al = Math.hypot(ax, ay), px = x - J.elbow[0], py = y - J.elbow[1];
    const t = (px * ax + py * ay) / (al * al), n = (px * -ay + py * ax) / al;
    const bx = w[0] - e[0], by = w[1] - e[1], bl = Math.hypot(bx, by) || 1;
    out[0] = e[0] + t * bx + n * -by / bl; out[1] = e[1] + t * by + n * bx / bl;
    return out;
  }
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
  const af = ((p[0] - J.elbow[0]) * fx + (p[1] - J.elbow[1]) * fy) / f2;                          // 肘から手首へ何割か(回す前)
  let we = 1, ws = 1;
  if (soft) {
    const B = J.blend, ux = J.elbow[0] - J.shoulder[0], uy = J.elbow[1] - J.shoulder[1], ul = Math.hypot(ux, uy);
    // ang.rigid(試作: 円の関節。レイヤーの arm.rigid = 'upper' | 'fore'): 肘では固く回す(上腕側の絵は回らない・前腕側の絵は全部回る)。絵は肘の点を中心の円で互いに重なる
    we = cloth ? 0 : sstep(-B.elbow, B.elbow, af * Math.sqrt(f2));          // 袖(cloth)は肘では曲がらない
    // 浅い角度はやわらかい曲げ方のまま(じゅん 2026-11-25「45は前の方が全然きれい」)。B.rigid [a0, a1](度)の間で、固い関節へ移る(深く曲げても袖と模様が溶けない)
    if (ang.rigid && !cloth) { const R = B.rigid || [50, 95], k = sstep(R[0], R[1], Math.abs(ang.elbow)); we += ((ang.rigid === 'fore' ? 1 : 0) - we) * k; }
    // 素肌の腕(limb)は肩で全部回る(付け根は袖と胴の下に隠れる)。袖は付け根の線からの深さ。線が無い長袖は、腕の軸に沿った位置で決める
    ws = limb ? 1 : J.seam ? wseam : B.fan ? fanWeight(x - J.shoulder[0], y - J.shoulder[1], J, ang.shoulder, s) : sstep(-B.shoulder, B.shoulder, ((p[0] - J.shoulder[0]) * ux + (p[1] - J.shoulder[1]) * uy) / ul);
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
  out[0] = p[0]; out[1] = p[1];
  return out;
}

// 手の差し替え: v = 0(下ろした手)・+1(開いた手)・−1(ピース)。間は下ろした手と入れ替えながらつなぐ(合計はいつも 1)
// 開いた手とピースを数字の上で隣に置かない(0・1・2 と並べると、下ろした手 → ピース の途中で開いた手が出てしまう)
export function handAlpha(v, hand) {
  return hand === 'rest' ? 1 - Math.min(1, Math.abs(v)) : Math.min(1, Math.max(0, hand === 'open' ? v : -v));
}
