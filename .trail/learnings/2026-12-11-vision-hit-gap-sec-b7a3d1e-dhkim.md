---
title: "헤드압착 셈 이어 세기(vision_hit_gap_sec)는 셈이 짧게 끊기는 장면에서만 알람을 앞당기고, 효과가 검출 차이에 크게 좌우된다(브랜치 b7a3d1e, 기본 꺼짐)"
author: Dhkim
date: 2026-12-11
branch: main
cost: { minutes: 25, tokens: 166209 }
id: l-663437ea
scope: repo
status: active
src: agent
touches:
  - docs/deliverables/헤드압착시험_3호기_20261211/ovl_cmp.py
  - multi_event_port.py
  - docs/deliverables/YT비전모드_20261209/tests/vision_grid_test.py
  - docs/deliverables/헤드압착시험_3호기_20261211/det_clip.py
---

## Decided
- 12/11 사용자 "이어세기가 들어가면 발생시간이 더 빨라지나" → "고쳐서 확인한 영상". VisionCraneState.chain_hit을 격자 단계 뒤에 불러 판정기로 가는 vision_hit.sec를 끊긴 틈 ≤ vision_hit_gap_sec면 처음 시작부터 이어 셈. 기본 0(꺼짐), 값은 사용자가 정함.

## Watch out
- 유지 3초: 3-2 16:05 시험 51.3 → 48.3(틈 1.5초, 1.0초는 효과 없음: 끊김 1.3초). 2-2 12/09 14:13 시험은 12/09 검출 기록으로 01.0 → 59.4(1.0) → 49.8(1.5).
- 같은 226 14:13을 지금 13클래스 INT8로 다시 검출하면 셈이 안 끊겨 이어 세기 효과가 0이다(세 코드 모두 14:12:56.6). 효과는 검출 차이에 민감하다.
- 틈 1.5초면 226 14:13은 3.4초 중 실제 조건이 맞은 시간이 1.2초뿐인데도 알람한다. 탑 4대 클립 100개에서 바뀐 알람은 없지만 평상 클립에 셈 자체가 거의 없어 여유 증거는 아니다.

In the code: multi_event_port.py VisionCraneState.chain_hit, YTDischargeMonitor.update(grid.update 뒤), YT_DEFAULT_CONFIG vision_hit_gap_sec. 확인 영상: docs/deliverables/헤드압착시험_3호기_20261211/ovl_cmp.py(--run 여러 칸).
