---
title: "Sea-side zone follows the quay edge on screen, not metric ground calibration"
author: Dhkim
date: 2026-10-28
branch: seaside_person
cost: { minutes: 96, tokens: 626473 }
id: l-8a779591
scope: repo
status: active
src: agent
touches:
  - multi_event_integrated.py
  - docs/deliverables/해측추락방지_20261027/01_설계문서.md
  - docs/deliverables/콘묶음_20261027/쉬운설명.md
---

## Decided
- No distance calibration is possible on site, so the sea-side danger zone is drawn on screen once and moved/rotated with the quay edge found each frame. Zone size is kept (cameras go on the crane legs/beam, so the edge distance barely changes).
- The quay edge is chosen by colour (water on the sea side, land on the land side, most seaward wins), never by "longest line".

## Tried and ruled out
- Metric homography from measured ground points: user said measuring is impossible.
- Longest parallel line: locked onto the vessel rail 1 m outside the edge; snapping the wizard click to the longest line picked the yellow safety line.
- Per-frame motion threshold only: slow trolley motion (~2.5 px/frame) never triggered, ROI lagged 25 px; now shift is accumulated and every frame is checked for 1 s after motion.

## Watch out
- Only synthetic scenes so far; color_tol and strip widths need real footage (waves, glare, night).

In the code: multi_event_integrated.py SeaSideEdgeTracker, run_wizard_seaside_setup, seaside_snap_edge; branch seaside_person eb8403d.
