# MediaPipe Tasks Vision(既製品。そのまま置いてある。書き換えない)

- 物: Google の MediaPipe Tasks Vision(ブラウザ用。姿勢の推定 Pose Landmarker)。`tools/mocap.html`(身振りの収録の試作)が使う
- 版: **1.2.3**(npm `@mediapipe/tasks-vision@1.2.3`)
- ライセンス: Apache-2.0(このフォルダの `LICENSE`。配る時は一緒に付ける)
- 入手: 2026-11-26
  - `npm pack @mediapipe/tasks-vision@1.2.3 --ignore-scripts` の中身(package/)から `vision_bundle.mjs`・`package.json`・`wasm/vision_wasm_internal.js`・`wasm/vision_wasm_internal.wasm` だけ(tarball: https://registry.npmjs.org/@mediapipe/tasks-vision/-/tasks-vision-1.2.3.tgz)
  - モデル `pose_landmarker_full.task`: https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/1/pose_landmarker_full.task (Google の公式置き場。Apache-2.0)
  - `LICENSE`: https://github.com/google-ai-edge/mediapipe の LICENSE
- sha256:
  - vision_bundle.mjs fb0c02c296f44ce0cc324ba16bd646d8773eb4a7847db4019cc4d0430db7a9b5
  - wasm/vision_wasm_internal.js 2aa5fd3fdd3d8208cd7587df0bb19fb6925c4ea16a76dd025aedc1f64d6a6309
  - wasm/vision_wasm_internal.wasm 225bc06c0f51a9cf31fea0e9e0b0243e9e01fb5ef332cc1a7fa6656dbdfdaabf
  - pose_landmarker_full.task 5134a3aad27a58b93da0088d431f366da362b44e3ccfbe3462b3827a839011b1
