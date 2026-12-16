---
title: "양하 뒤 가짜 적하 창은 '잠김 뒤 내려온 적 있음'으로 막고, 안전모 차량 제외는 단말 점수 기준에 차량 두 줄이 있어야 돈다"
author: Dhkim
date: 2026-11-29
branch: fix_receiver_seaside
cost: { minutes: 25, tokens: 349526 }
id: l-47951be2
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 11/29 사용자 결정: 헤드압착 오알람(옛 유닛 헤드, 1번)은 "일단 x"로 안 고침. 08:45:47에 같은 원인으로 5번째가 났다(트윈 40ft, 빨간 유닛 상자가 YT가 올라오던 자리에 남음).
- 풀린 뒤 적하 창: 타이머 대신 상태 플래그(_came_down: 잠기면 지움, 안 잠김·착지핀 아님·내려오는 중이면 켬)를 적하 창 조건에 넣었다. PLC 기록 재생(1초 값을 0.1초씩 반복)에서 11/29 운반 창 77 그대로, 적하 창 124→55(빠진 69개 모두 풀고 떠나는 스프레더), 11/28 실제 적하 24→22(빠진 2개도 풀고 떠남). 226 HDS 20건 중 3건(02:38:51, 03:19:26, 08:15:56)이 없어진다.
- 안전모 차량 안 사람: 한진 normalvehicle·trunklinetruck(0.3) 상자 안, 머리가 상자 위 끝 아래, 발이 상자 위에서 55% 안이면 그 추적 번호를 계속 뺀다. 05:06 운전자 43/43프레임 차량 안(발 39%), 04:01 후드 작업자(추적 464) 0프레임.

## Watch out
- 단말 system_config.json의 model_confidences.<모델>은 파일에 적힌 클래스만 쓴다(기본값의 새 클래스를 다시 채우지 않음). 그래서 2호기에 올릴 때 HANJIN_V2에 "normalvehicle": 0.3, "trunklinetruck": 0.3을 넣어야 3번 수정이 돈다. 없으면 [HELMET] 경고 한 줄만 남고 조용히 안 돈다. PL64 시험 폴더도 첫 실행이 쓴 system_config.json 때문에 차량이 0으로 나왔다.
- 55%는 220 운전자 한 장면으로 정한 값이다. 샤시 위에 선 작업자가 빠지면 낮춘다.
- check.py는 04~05시 적하(차선 A·B)를 적하로 못 셌다(양하만 셈). 재생에서 그 시간 적하 창 55개가 보였다.

In the code:
- YTDischargeMonitor._plc_drop(_came_down), NoHelmetDetector.process(in_vehicle_tids, in_vehicle_foot_ratio), run_camera_inference(last_vehicle_res), load_event_models(경고).
- 시험: PLC D10 바꿈·D27 추가(73/73), 안전모 H12·H13(13/13). 재생 스크립트: scratchpad plcreplay/replay.py.
