---
title: "(PLC 보정 오차 분석과 차선 맞춤, 앞의 격자 구역 결정에 이어서) 226 PLC 낙하 자리는 착지 스프레더보다 약 57px·바닥 차선보다 약 27px 오른쪽이라, HDS 작업 칸은 격자 차선 목록에 맞추고 헤드압착 F는 그대로 둔다"
author: Dhkim
date: 2026-12-10
branch: main
cost: { minutes: 1, tokens: 2740 }
id: l-f3198bc9
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/10 사용자 "PLC 방식도 그리드에 맞춰 튜닝"(Plannotator 승인). 차선 하나 = 흰 점선 2칸(20열 격자 4열): 탑 4대 배운 착지 상자 124~138px가 모두 점선 2칸과 맞음. 226 차선은 B = 점선 0~2, A = 점선 3~5(사이 점선 2~3 한 칸 빔).
- 분석(2-2에서 숫자만, 12/09 yt_det + 12/10 이벤트 infer, 착지 = landPin true·트롤리 정지 2초 이상, 115번 짝지음): 착지 스프레더 x 가운데값 A 578(T 3155~3207)·B 324(T 3959~4011). 지금 보정식(land_x0 629.1, land_q −0.2826)은 +57px(|오차| 가운데 61, p90 86). 다시 맞추면 land_x0 569.8, land_q −0.3161(가운데 4, p90 12). 단말에는 안 씀(사용자 결정 대기).
- 코드(exp/yt-plc-grid-log 205af1f): vision_grid.lanes(점선 번호 쌍), F 가운데와 가장 가까운 차선(한 차선 폭 안) → 작업 칸 = 그 차선 4열. 12/10 226 HDS 92건: 90건 차선 4열, ± 반 칸·± 2행 기준 49 → 41건.

## Tried and ruled out
- 승인된 계획의 "F 자체를 차선 가운데로 옮겨 헤드압착도 같이": 스프레더(컨테이너 위 높이)는 바닥 차선보다 약 30px 왼쪽에 보여, 운전석 지붕 높이의 헤드압착 F를 바닥 가운데로 옮기면 오히려 30px 틀어짐. HDS 작업 칸만 차선에 맞춤.
- "F 가운데가 차선 띠 안이면": 보정식이 수십 px 밀려 있어 경계에서 갈림. 가장 가까운 차선으로 고름.

## Watch out
- 착지 컨테이너 상자는 표본이 적고(16) 다른 차선 컨테이너가 섞여 보정에 못 씀. 스프레더 상자 기준 값이다.
- lanes를 226 cameras.json에 넣기 전에는 동작이 그대로다(브랜치를 올려도).

In the code: multi_event_port.py YTGridZones.lane_cols·update_plc·_log_plc_zone, 226 cameras.json vision_grid(lanes 제안 [[0,2],[3,5]]), plc_drop land_x0·land_q. 분석 스크립트는 개발 PC scratchpad plcfit2.py.
