---
title: "Container and cone models run only on the DeepX device, and the corner crop covers only the largest container"
author: Dhkim
date: 2026-11-02
branch: cone_ng_send
cost: { minutes: 2, tokens: 21267 }
id: l-e03aaade
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
  - download.sh
---

## Decided
To get container boxes and corner crops off recorded video, run on the DeepX device or use the side model's training .pt with ultralytics on a PC.

## Tried and ruled out
- A dev PC run: the Hugging Face repo HudatersU/port has side and cone only as .dxnn (the only .onnx is plate_ocr), and dx_engine isn't installable off-device.

## Watch out
- With max_containers 1, a twin lift gets corner crops for one container only, the largest box. Inner corners of the other container (or both, if the pair is boxed as one) are never checked.
- Cone crops run only in the LANDED and DEPARTING stages, so the descent is never inspected.

In the code: multi_event_port.py `ConeObserver.observe` (max_containers, default 1 at L328), `ConeNgDetector.process` (with_cones = stage in LANDED/DEPARTING), `_cone_corner_roi`; docs/deliverables/콘묶음_20261027/tests/cone_video_check.py runs the real pipeline on a video folder (device only); download.sh lists the HF models.
