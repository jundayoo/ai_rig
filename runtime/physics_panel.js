// 振り子(揺れもの)の調整パネル。rig.springs をその場で書き換え、「保存」で serve.py 経由で rig.json に書く
// 左右の組(sideL/sideR など)は 1 本のスライダーで動かし、右は左との元の比を保つ(左右で少し速さを変えて揺れをずらしているため)

const GROUPS = [
  { label: '前髪の横の房', keys: ['sideL', 'sideR'] },
  { label: '後ろ髪', keys: ['tailL', 'tailR'] },
  { label: 'パーカーの紐', keys: ['strL', 'strR'] },
];
const FIELDS = [
  { k: 'gain', label: '揺れの強さ', min: 0, max: 8, step: 0.1 },
  { k: 'hz', label: '揺れの速さ', min: 0.3, max: 3, step: 0.01 },
  { k: 'damping', label: '止まりやすさ', min: 0.03, max: 1, step: 0.01 },
  { k: 'maxPx', label: '振れ幅の上限', min: 2, max: 200, step: 1 },
  { k: 'idlePx', label: '待機のそよぎ', min: 0, max: 8, step: 0.1 },
];

export function mountPhysicsPanel(puppet, box, modelName) {
  const S = puppet.rig.springs || {};
  const orig = JSON.parse(JSON.stringify(S));
  const inputs = [];
  const head = document.createElement('div');
  head.innerHTML = '<b>振り子(揺れもの)</b><div class="note">キャラか下の振り子の図をつかんで横に揺さぶると髪が揺れます</div>';
  box.appendChild(head);

  // 振り子のプレビュー(Cubism の物理演算の設定と同じ図): 黒 = 根元、青 = 節。根元はつかんだ横の動きで動く
  const sel = document.createElement('select');
  for (const n in S) sel.add(new Option(`${n}${S[n].chain ? `(${S[n].chain} 節)` : ''}`, n));
  sel.value = S.tailL ? 'tailL' : Object.keys(S)[0];
  const pv = document.createElement('canvas');
  pv.style.cssText = 'width:100%;height:220px;display:block;margin:4px 0;background:#fff;border:1px solid #0002;border-radius:6px';
  box.append(sel, pv);
  const view = { scale: 1 };
  const draw = () => {
    requestAnimationFrame(draw);
    if (!pv.isConnected || !pv.clientWidth) return;
    const dpr = devicePixelRatio || 1, W = pv.clientWidth, H = pv.clientHeight;
    if (pv.width !== Math.round(W * dpr)) { pv.width = Math.round(W * dpr); pv.height = Math.round(H * dpr); }
    const g = pv.getContext('2d');
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, W, H);
    g.font = '12px system-ui';
    const s = puppet.springs[sel.value], c = s.cfg;
    const len = c.tipY - c.rootY;
    const top = 48;
    view.scale = (H - top - 20) / len;
    const ox = W / 2, sx = (puppet.shakeX || 0) * view.scale;
    // 方眼
    g.strokeStyle = '#0000000f'; g.lineWidth = 1;
    for (let x = ox % 16; x < W; x += 16) { g.beginPath(); g.moveTo(x, 0); g.lineTo(x, H); g.stroke(); }
    g.strokeStyle = '#00000030';
    g.beginPath(); g.moveTo(ox, 0); g.lineTo(ox, H); g.stroke();
    g.beginPath(); g.moveTo(0, top); g.lineTo(W, top); g.stroke();
    // 節の位置: 縦は根元からの長さ、横は根元の動き + 振り子のずれ
    const N = s.co ? c.chain : 1;
    const pts = [];
    for (let j = 0; j <= N; j++) {
      const off = s.co ? s.co[j] : (j ? s.out : 0);
      pts.push([ox + sx + off * view.scale, top + (j / N) * len * view.scale]);
    }
    g.strokeStyle = '#555'; g.lineWidth = 2;
    g.beginPath(); pts.forEach(([x, y], j) => (j ? g.lineTo(x, y) : g.moveTo(x, y))); g.stroke();
    pts.forEach(([x, y], j) => {
      g.fillStyle = j ? '#2f7de1' : '#111';
      g.beginPath(); g.arc(x, y, j ? 5 : 6, 0, Math.PI * 2); g.fill();
      if (j) { g.fillText(String(j), x + 8, y + 4); }
    });
    const tip = pts[N], ang = Math.atan2(tip[0] - pts[0][0], tip[1] - pts[0][1]) * 180 / Math.PI;
    g.fillStyle = '#222';
    g.fillText(`Scale: ${view.scale.toFixed(2)}`, 8, 16);
    g.fillText(`Angle: ${ang.toFixed(1)}`, 8, 32);
  };
  draw();

  for (const g of GROUPS) {
    const [a, b] = g.keys;
    if (!S[a]) continue;
    const sub = document.createElement('div');
    sub.className = 'note';
    sub.textContent = g.label + (S[a].chain ? `(${S[a].chain} 節のくさり)` : '(ばね 1 つ)');
    box.appendChild(sub);
    for (const f of FIELDS) {
      const row = document.createElement('div');
      row.className = 'row';
      row.innerHTML = `<label>${f.label}</label><input type="range" min="${f.min}" max="${f.max}" step="${f.step}"><output></output>`;
      const inp = row.querySelector('input'), out = row.querySelector('output');
      const show = () => { inp.value = S[a][f.k] ?? 0; out.textContent = (+inp.value).toFixed(f.step < 1 ? 2 : 0); };
      inp.addEventListener('input', () => {
        const v = parseFloat(inp.value);
        S[a][f.k] = v;
        // 右は左との元の比を保つ(元が 0 の時は同じ値)
        if (S[b]) S[b][f.k] = orig[a][f.k] ? v * (orig[b][f.k] / orig[a][f.k]) : v;
        show();
      });
      show();
      inputs.push(show);
      box.appendChild(row);
    }
  }

  const btns = document.createElement('div');
  btns.className = 'btns';
  btns.style.marginTop = '6px';
  const mk = (text, fn) => { const el = document.createElement('button'); el.textContent = text; el.onclick = fn; btns.appendChild(el); return el; };
  // 首を振る・傾げる(なめらかに動かして止め、止めた後の毛先の残り揺れを見る)
  const move = (param, sec) => {
    const t0 = performance.now();
    const step = () => {
      const t = (performance.now() - t0) / 1000;
      if (t < sec) { puppet.set(param, Math.sin(t / sec * Math.PI * 2)); requestAnimationFrame(step); }
      else puppet.release(param);
    };
    step();
  };
  mk('首を振って試す', () => move('angleX', 1.4));
  mk('首を傾げて試す', () => move('angleZ', 1.6));
  // つかんで横に揺さぶる(キャラ本体と振り子のプレビューの両方)。離すと真ん中へなめらかに戻る
  const cv = puppet.canvas;
  let drag = null, back = 0;
  const place = (x) => { puppet.shakeX = x; cv.style.transform = x ? `translateX(${x * cv.clientWidth / puppet.W}px)` : ''; };
  const drop = () => {
    if (!drag) return;
    drag = null;
    let x = puppet.shakeX || 0, v = 0, t = performance.now();
    const step = (now) => {
      const h = Math.min(0.05, (now - t) / 1000); t = now;
      const w = 2 * Math.PI * 1.6; v += h * (-w * w * x - 2 * w * v); x += h * v; // 跳ね返らずに戻る(臨界減衰)
      if (Math.abs(x) < 0.3 && Math.abs(v) < 3) { place(0); return; }
      place(x); back = requestAnimationFrame(step);
    };
    back = requestAnimationFrame(step);
  };
  // modelPerCss(): 画面の 1px がモデルの何 px か
  const grab = (el, modelPerCss) => {
    el.style.touchAction = 'none';
    el.style.cursor = 'grab';
    el.addEventListener('pointerdown', (e) => { cancelAnimationFrame(back); drag = { x0: e.clientX, s0: puppet.shakeX || 0 }; el.setPointerCapture(e.pointerId); });
    el.addEventListener('pointermove', (e) => { if (drag) place(drag.s0 + (e.clientX - drag.x0) * modelPerCss()); });
    el.addEventListener('pointerup', drop);
    el.addEventListener('pointercancel', drop);
  };
  grab(cv, () => puppet.W / cv.clientWidth);
  grab(pv, () => 1 / view.scale);

  mk('元に戻す', () => {
    for (const n in orig) Object.assign(S[n], orig[n]);
    inputs.forEach((f) => f());
  });
  const save = mk('rig.json に保存', async () => {
    const body = {};
    for (const n in S) body[n] = Object.fromEntries(FIELDS.map((f) => [f.k, S[n][f.k]]).filter(([, v]) => v != null));
    try {
      const r = await fetch(`/api/springs?model=${encodeURIComponent(modelName)}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      save.textContent = r.ok ? '保存しました' : '保存できません';
      if (r.ok) Object.assign(orig, JSON.parse(JSON.stringify(S)));
    } catch { save.textContent = '保存できません'; }
    setTimeout(() => { save.textContent = 'rig.json に保存'; }, 1500);
  });
  box.appendChild(btns);
}
