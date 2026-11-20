# wLipSync(既製品。そのまま置いてある。書き換えない)

- 物: wLipSync(uLipSync のブラウザ WASM 版。MFCC で声 → 音素)。作者 Noeri Huisman(元の uLipSync は hecomi)
- 版: **1.3.1**(npm `wlipsync@1.3.1`。GitHub mrxz/wlipsync のタグ v1.3.1 = 177f3ac4095dbad81be0a800a8c6f975abe4ae04)
- ライセンス: MIT(このフォルダの `LICENSE`。配る時は一緒に付ける)
- 入手: `npm pack wlipsync@1.3.1 --ignore-scripts` の中身(package/)をそのまま。2026-11-21
  - tarball: https://registry.npmjs.org/wlipsync/-/wlipsync-1.3.1.tgz
  - integrity: sha512-R7m2b7UkfpXxvQYxypIkJqtmgmgMXNZ/z3558u9S0rI0HoMhKusXz4tFdDSsct3eRoZg1WBan6YfcawGxJqP1g==
  - sha256: dist/wlipsync.wasm 5363c79d7481195a232205faa183403781f11c3fde0f4b394e76ed68525cd21b / dist/wlipsync-single.js 54b6d6a67fa2a933c47b9300b03dbd38f0831e4bbbb3d55aa2f881ad73f844af
- ai_rig が使うのは `dist/wlipsync.wasm`(`runtime/lipsync_wlip.js` が直接動かす)。`dist/wlipsync-single.js`(AudioWorklet の節)は同梱だけ
- プロファイル(声ごとの MFCC の校正)はこの製品には付いていない。あいの声の分は `models/ai4/wlipsync_profile.json`(`tools/kf_lipsync.py wlip-calib` で作る)
