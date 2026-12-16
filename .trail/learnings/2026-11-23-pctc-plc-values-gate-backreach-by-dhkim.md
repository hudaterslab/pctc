---
title: PCTC PLC values gate Backreach by hatch-cover mode and pick the loaded YT by CPS lane plus trolley position; video stays the fallback
author: Dhkim
date: 2026-11-23
branch: plc-cps-interface-import-logic
cost: { minutes: 402, tokens: 2967743 }
id: l-92ad47a8
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
  - sounds/01_hds_person_zone.wav
  - sounds/02_yt_head_crush.wav
  - sounds/03_cone_departure.wav
  - sounds/04_seaside_fall.wav
  - sounds/05_qc_backreach.wav
  - sounds/06_speeding.wav
  - test_port.py
  - install.sh
---

## Decided
- Backreach monitoring is ON only while the crane PLC reports hatch-cover work mode (hatchCover_mode true), OFF otherwise (user decision 2026-11-23). The old "twist_lock" signal was only a test simulator (plc_simulator, toggled every 15 s, removed 10/30), never a real spec.
- YT head crush and HDS (yt_zone_person, receiver 10 QC_APRON_HDS) count only the YT that has a locked container over it: spreader twistLock true AND CPS lane == lane of trolley_pos AND chassis center inside that lane's screen band. Head crush takes container size from spreaderLength (twin = 40ft footprint).
- One topdown camera sees every lane, so a per-camera lane setting cannot work; lanes are mapped per screen band.
- PLC data is "live" only if plc_update_at / lane_updated_at changed since app start and within stale_sec. The interface server returns the last value forever (no delete API), so received time says nothing.
- Everything is behind plc_cps.use_for_events (default off). Off, stale or invalid data -> exact old video-only behavior (HJIT unchanged).

## Tried and ruled out
- twistLock alone for HDS: crane-wide signal, cannot tell which YT, and is true from vessel pick-up.
- Staleness by comparing reportedAt to the local clock: sender clock, no timezone, future times accepted.

## Watch out
- plc_lanes (trolley mm ranges, screen bands) are dummy values (4 lanes, 4 m, screen quarters); must be calibrated per crane/camera from real logs before enabling.
- Staleness assumes the PLC re-sends periodically even when idle; unconfirmed. If it only sends on change, the freshness rule must change.
- As of 2026-11-23 no real PLC/CPS data has reached gc-004 or gc-002, and there are no YT/Backreach cameras on PCTC terminals yet.

In the code: multi_event_port.py plc_cps_now / plc_cps_ingest / plc_cps_problem, BackreachSpreaderGate.update(plc=...), yt_plc_target / yt_plc_over, YT_DEFAULT_CONFIG["plc_lanes"], SYS_CFG plc_cps.use_for_events / stale_sec. Unit test: docs/deliverables/PLC_CPS인터페이스_20261123/tests/plc_logic_test.py (23/23).
