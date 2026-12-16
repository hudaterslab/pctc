---
title: "PCTC PLC values pick the YT under the container by trolley position only, and pause cone judgment while the gantry moves; CPS lane is log-only"
author: Dhkim
date: 2026-11-24
branch: plc-cps-interface-import-logic
cost: { minutes: 165, tokens: 1050055 }
id: l-deb50509
scope: repo
status: active
replaces: l-92ad47a8
src: agent
touches:
  - multi_event_port.py
  - docs/deliverables/PLC_CPS인터페이스_20261123/tests/plc_logic_test.py
  - docs/deliverables/PLC_CPS인터페이스_20261123/01_설계문서.md
  - CLAUDE.md
---

## Decided
- YT head crush and HDS (yt_zone_person) count only the YT the locked container is physically above: spreader twistLock true AND chassis center inside the screen band of the plc_lanes lane that holds trolley_pos. CPS lane is NOT required to match (user 2026-11-24: lowering in another lane is fine; overlapping a YT there is the danger, and head crush on that YT covers it). So there is no "wrong-lane discharge" alarm.
- CPS lane is only logged (calibration check: during discharge CPS lane should equal trolley lane). A missing/bad CPS lane no longer turns PLC selection off. Trolley outside every lane range (over the vessel) = no YT under a container.
- HDS zone only while a locked container is over that YT (user choice), same as head crush.
- *_cmd fields mean "moving" (user confirmed). gantry_cmd true pauses cone NG inference for the whole lane group, and on the false->true edge the group's judgment state (per-camera landing anchors, session) is cleared; after the gantry stops judgment starts fresh (user chose "start over"). A container landed before the move is not judged.
- Backreach: PCTC development spec has NO Backreach; HJIT has Backreach but no PLC yet. The hatchCover_mode gate is kept for when HJIT gets PLC. User also wants, during hatch-cover work, the crane-under work area (topdown camera, one camera two events) treated as a danger zone; not implemented because without PLC the topdown camera sees the spreader during every discharge and would alarm constantly.
- Pending decision (explained, not implemented): Backreach alarms only on PERSON, VEHICLE, YT_HEADER, YT_CHASSIS_EMPTY, YT_CHASSIS_HALF (drop SPREADER/CONTAINER/TANK), HJIT included.

## Tried and ruled out
- Requiring CPS lane == trolley lane (11/23 version): silenced head crush/HDS exactly when the crane lowered over a YT in another lane.
- Only returning early while gantry_cmd is true: when inference resumes, the landed container appears shifted from its old anchor and is judged as a departure, so the false NG comes back. The reset on the edge is required.

## Watch out
- Gantry false NG is real in the logic: test G01 reproduces it (landed container shifted 200 px sideways with corner cones -> NG).
- stale_sec 5 s assumes the PLC resends periodically; if it only sends on change, gantry_cmd=true goes stale mid-move and cone inference resumes during the move.
- plc_lanes are still dummy; with trolley-only selection a wrong calibration watches the wrong YT, so calibrate before enabling use_for_events.

In the code: multi_event_port.py yt_plc_target / yt_plc_over / YTDischargeMonitor.update / _log_plc, ConeNgGroup.hold_for_gantry, ConeNgDetector.process (top). Tests: docs/deliverables/PLC_CPS인터페이스_20261123/tests/plc_logic_test.py (31/31, Y03/Y07 changed, Y13/Y14/G01-G05 added).
