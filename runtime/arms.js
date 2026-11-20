// 腕の関節(肩 → 肘 → 手首)の回転。下ろした姿の座標を、回した後の座標にする(rig.json の arms。F39)
// 角度は度。+ = 腕を体の外へ上げる向き(右腕 = 画面の左の腕は画面で時計回り、左腕は反時計回り)
const rot = (p, c, deg) => {
  const a = deg * Math.PI / 180, cs = Math.cos(a), sn = Math.sin(a), dx = p[0] - c[0], dy = p[1] - c[1];
  p[0] = c[0] + dx * cs - dy * sn; p[1] = c[1] + dx * sn + dy * cs;
};

// seg: 'upper'(上腕)| 'fore'(前腕)| 'hand'(手)。J: { side: 'r' | 'l', shoulder, elbow, wrist }。ang: { shoulder, elbow, wrist, short }
export function armPoint(x, y, seg, J, ang, out) {
  // 画面の座標は y が下向き = rot の + は見た目で時計回り。右腕は +、左腕は −
  // 下ろした姿の座標のまま 手首 → 肘 → 肩 の順に回す(先の関節から回すと、親の回転に子がついて行く)
  const s = J.side === 'l' ? -1 : 1, p = [x, y];
  if (seg === 'hand') rot(p, J.wrist, s * ang.wrist);
  // short(0〜1): 前腕がこちら(見ている人の方)へ向いて短く見える分。前腕は肘 → 手首の向きにだけ縮め、手は形を変えずに手首について行く。
  // 腕を上げる途中で入れると、手が体の近くを通って上がる(入れないと、前腕が真横へ大きく振れて画面の外へ出る)
  if (ang.short && seg !== 'upper') {
    const ux = J.wrist[0] - J.elbow[0], uy = J.wrist[1] - J.elbow[1], n2 = ux * ux + uy * uy;
    const a = seg === 'hand' ? 1 : ((p[0] - J.elbow[0]) * ux + (p[1] - J.elbow[1]) * uy) / n2;
    p[0] -= ang.short * a * ux; p[1] -= ang.short * a * uy;
  }
  if (seg !== 'upper') rot(p, J.elbow, s * ang.elbow);
  rot(p, J.shoulder, s * ang.shoulder);
  out[0] = p[0]; out[1] = p[1];
  return out;
}

// 手の差し替え: v = 0(下ろした手)・+1(開いた手)・−1(ピース)。間は下ろした手と入れ替えながらつなぐ(合計はいつも 1)
// 開いた手とピースを数字の上で隣に置かない(0・1・2 と並べると、下ろした手 → ピース の途中で開いた手が出てしまう)
export function handAlpha(v, hand) {
  return hand === 'rest' ? 1 - Math.min(1, Math.abs(v)) : Math.min(1, Math.max(0, hand === 'open' ? v : -v));
}
