---
title: "Side cameras on PCTC cranes are zoomed to a fixed count of lens steps from the wide end, because the camera cannot report its zoom"
author: Dhkim
date: 2026-11-25
branch: plc-cps-interface-import-logic
cost: { minutes: 1, tokens: 3593 }
id: l-0c5792e7
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

Applies to the cone NG side cameras grouped in `event_config.cone_ng.groups` (ConeNgGroup in multi_event_port.py). The zoom tool itself lives only on the terminals, not in this repo.

## Decided
- The Hanwha QNO-C6083R side cameras (gc-004 240~243, gc-002 220~223) cannot report zoom (Query/Absolute/Relative Zoom all "Not Supported"; only continuous and stepped moves). Zoom is quantified as "lens steps from the wide end-stop": drive fully out, then step in with image.cgi focus Zoom=+100/+10/+1.
- Standard set on 11/25 = 896 steps = 2.44x the wide-end view. Measured on 240 (hand-tuned view); user asked 241 and all others to match 240. 241 was originally 939 steps (2.51x). All 8 cameras landed at 2.42~2.45x, so equal steps give equal field of view across units.
- Wide-end snapshots of 240 (gc-004) and 220 (gc-002) show the opposite leg span at about the same width (~238 vs ~233 px of 640), so the two cranes' camera geometry matches and one step count fits both.

## Tried and ruled out
- Reading zoom from the camera API: not implemented on this model.
- Measuring right after a move: SimpleFocus takes longer than 6 s; frames grabbed earlier are blurred (Laplacian var ~50 vs 1500+) and give few SIFT matches and a wrong scale. Wait until two consecutive frames agree within 0.3%.
- Linear step->magnification estimate (1 + 0.00172 x steps, fitted on 243 at 0~900) is off above ~800 steps; only a first guess, confirm by image.

## Watch out
- Always approach a target from the wide side (overshoot out, then step in) to cancel backlash.
- Moving zoom on a live unit opens cone sessions (ARMED/DEPARTED_OK) during the move; no NG was produced on 11/25. SIFT at 1080p also loads the terminal CPU while it runs.
- In the code: cam_zoom.py, camera_zoom.json and camera_zoom/<ip>_{target,wide,before,final}.jpg sit in ~/pctc on each terminal (untracked). Usage: python3 cam_zoom.py measure <ip> / apply <ip> 896.
