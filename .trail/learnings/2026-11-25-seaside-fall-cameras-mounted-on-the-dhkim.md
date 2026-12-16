---
title: "Seaside fall cameras mounted on the crane use a fixed danger zone, because the quay edge does not move in their image and a berthed ship hides the water"
author: Dhkim
date: 2026-11-25
branch: fix_SeaSide
cost: { minutes: 26, tokens: 235780 }
id: l-242ac692
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
  - CLAUDE.md
  - docs/deliverables/해측추락방지_20261027/tests/seaside_test.py
---

Applies to SeaSidePersonDetector / run_wizard_seaside_setup in multi_event_port.py.

## Decided
- PCTC 2호기 fall cameras (224·225 along the quay from the crane sill beam, 227 dome looking straight down) use edge.mode "fixed": the danger zone is drawn once and never moved. The crane only travels parallel to the quay edge, so the edge line stays at the same pixels.
- Fixed mode needs only zone_norm (11/25 change). Edge/sea point/colours are optional and only used for the drift warning.
- Zone extent chosen by the user (11/25): A = the whole apron strip between the quay edge (fender line) and the crane rail, not only the edge-side half. Expect alarms for mooring workers on the apron.
- 227 uses foot "center" (box centre) because it looks straight down; 224·225 keep "bottom".
- Zones for 224·225·227 were drawn from full-res snapshots (docs/camera_snapshots/20261125_seaside), not with the VNC wizard.

## Tried and ruled out
- vision mode (track the edge by water colour): with a ship berthed the far side of the edge is hull, not water, so the tracker never confirms and judgment stops.

## Watch out
- Person detection uses the topdown PERSON class, trained for a top-down crane view. 224·225 see people small and far along the quay; detection rate there is untested.
- Seaside events do not yet trigger the quay IP speaker (192.168.1.228, SPA-H200); play_site_sound is only called for speeding.
