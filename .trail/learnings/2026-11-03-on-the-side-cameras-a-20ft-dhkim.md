---
title: "On the side cameras a 20ft container in a twin lift is narrower than the cone check's 30% width gate, so its corners are never checked"
author: Dhkim
date: 2026-11-03
branch: cone_ng_send
cost: { minutes: 53, tokens: 389661 }
id: l-c5c16687
scope: repo
status: active
src: agent
touches:
  - docs/deliverables/콘묶음_20261027/tests/cone_crop_dump.py
  - docs/deliverables/콘묶음_20261027/tests/cone_overlay_video.py
  - multi_event_port.py
---

## Decided
To see what the cone model does on recorded side-camera video, run it on device 146 with the width gate lowered to 0.1 and max_containers lifted, and color containers by whether the real gate would pick them.

## Tried and ruled out
- Running with operating settings: on camera 230 (14-37-31, SINOKOR+EAS twin lift) the SINOKOR box is 548 px wide = 28.5% of 1920, below min_w_frac 0.3, so no corner crop is made and the cone model never runs, even in the near lane. EAS (~380 px) is excluded too.

## Watch out
- Lowering the gate brings back far background containers; the gate exists for those. A fix needs a per-camera width or a gate tied to the box height, not a global lower value.
- With the gate lowered, the flat-cone ground-truth corner gave no cone score at or above cone_conf 0.05 during 480-520 s; one 0.048 hit between the two containers at 484 s and a 0.08 hit on an object on the ground at 493 s.
- Device 146 runs the overlay at about 42 frames/s (side + up to 4 corner crops) with the dx-runtime venv python.

In the code: multi_event_port.py CONE_NG_DEFAULTS min_w_frac=0.3, ConeObserver._target. docs/deliverables/콘묶음_20261027/tests/cone_overlay_video.py (MIN_W_FRAC env, default 0.1). On 146: ~/flatcone_overlay_20261103 (app copied from ~/cone_ng_send_check/app, HF models as of 2026-11-02), python /home/hudaters/dx-all-suite/dx-runtime/venv-dx-runtime/bin/python3.
