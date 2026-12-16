---
title: "3호기 236 헤드압착 오탐은 12/01 세로 화면 스프레더 방식 보정값이 가로 화면에 남아 낙하 자리가 차선 전체를 덮은 탓이다. 기준 화면 방향이 다르면 스프레더 방식을 끄고, 컨테이너 추적은 crush_directions로 헤드 쪽만 세게 했다(fde5bca)"
author: Dhkim
date: 2026-12-07
branch: main
cost: { minutes: 17, tokens: 158988 }
id: l-d2070549
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
  - docs/deliverables/정오미탐감시/yt_hc_replay.py
---

## Decided
- 12/07 사용자 "yt오탐이네 대책 준비하자": 3호기 탑 236 헤드압착 21:37·21:54·21:58·22:03·22:04 5건(쿨다운 50초) 모두 오탐. 판정 근거(.infer.jsonl): window spreader, head_under_load, F [795~868, 5~27, 1022~1031, 630~717], 헤드는 화면 위 끝(y 3~43).
- 원인: 3-2 cameras.json 236 event_config에 12/01 세로 화면 보정값 spreader_proxy {"offset_px": [-46, 5], "ref_w": 414, "ref_h": 736}이 남음(yt_head_crush·yt_zone_person 둘 다). 지금 236 화면은 가로 1280x720이라 dx가 −142px로 늘고, topdown SPREADER 상자 높이 중앙값 640~690px(화면 높이만 함, 위 끝에 닿는 상자 많음)를 그대로 옮긴 F가 차선 전체를 덮음. 1-2 216·4-2 246은 spreader_proxy가 없어 컨테이너 추적 방식이라 오늘 헤드압착 0건.
- 대책(커밋 fde5bca, 사용자 배포 결정 전): YTDischargeMonitor._usable_proxy — spreader_proxy의 ref_w<ref_h와 화면 가로<세로가 다르면 None(컨테이너 추적으로 판정, 경고 한 번). YT_DEFAULT_CONFIG crush_directions(기본 head·end·tail·cross = 지금 동작), YTHeadCrushDetector 컨테이너 추적 알람은 이 목록 방향만. 236에는 ["head", "end"]를 넣을 것(스프레더를 끄면 컨테이너 추적이 짐 뒤쪽 끝 넘침 76~84px(tail)로 헤드압착을 냄).
- 재생(docs/deliverables/정오미탐감시/yt_hc_replay.py, 3-2에서 236 클립 7개): 옛 코드 헤드압착 4클립 → 새 코드 + crush_directions [head, end] 0, 사람 진입 건수 같음.

## Watch out
- 기본값을 head·end로 바꾸지 않은 이유: plc_logic_test D03이 "plc_drop 없는 카메라는 컨테이너 추적 cross 알람"을 지금 동작으로 적어 둠. 다른 크레인도 헤드 쪽만 세려면 카메라 설정에 넣거나 기본값을 바꾸고 D03을 고쳐야 함.
- 2-2 226 설정(spreader_proxy·plc_drop 414x736 세로)도 가로 화면이라 같은 문제 소지가 있다(226 이벤트는 꺼짐, 켜면 가드가 스프레더 방식을 끔. plc_drop은 가드 대상 아님).
- 236에 진짜 헤드압착 기록이 없어 잡아야 할 것을 잡는지는 합성 시험(yt_guard_test.py)뿐. 236 스프레더 방식을 다시 쓰려면 가로 화면으로 다시 보정(height 방식 권장)해야 함.

In the code: YTDischargeMonitor._usable_proxy·_proxy_off_logged, _spreader_drop, YT_DEFAULT_CONFIG crush_directions, YTHeadCrushDetector.process(컨테이너 추적 갈래). 시험 docs/deliverables/정오미탐감시/tests/yt_guard_test.py.
