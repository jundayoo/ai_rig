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
  { k: 'maxPx', label: '振れ幅の上限', min: 2, max: 60, step: 1 },
  { k: 'idlePx', label: '待機のそよぎ', min: 0, max: 8, step: 0.1 },
];

export function mountPhysicsPanel(puppet, box, modelName) {
  const S = puppet.rig.springs || {};
  const orig = JSON.parse(JSON.stringify(S));
  const inputs = [];
  const head = document.createElement('div');
  head.innerHTML = '<b>振り子(揺れもの)</b><div class="note">キャラをつかんで横に揺さぶると髪が揺れます</div>';
  box.appendChild(head);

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
  // キャラをつかんで横に揺さぶる(Cubism の物理演算のプレビューと同じ)。離すと真ん中へなめらかに戻る
  const cv = puppet.canvas;
  let drag = null, back = 0;
  const place = (x) => { puppet.shakeX = x; cv.style.transform = x ? `translateX(${x * cv.clientWidth / puppet.W}px)` : ''; };
  cv.style.touchAction = 'none';
  cv.style.cursor = 'grab';
  cv.addEventListener('pointerdown', (e) => { cancelAnimationFrame(back); drag = { x0: e.clientX, s0: puppet.shakeX || 0 }; cv.setPointerCapture(e.pointerId); });
  cv.addEventListener('pointermove', (e) => { if (drag) place(drag.s0 + (e.clientX - drag.x0) * puppet.W / cv.clientWidth); });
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
  cv.addEventListener('pointerup', drop);
  cv.addEventListener('pointercancel', drop);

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
