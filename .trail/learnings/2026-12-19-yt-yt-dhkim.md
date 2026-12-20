---
title: "작업 중인 YT 뒤에서 서서 기다리는 YT의 앞길 구역은 그대로 켜 둔다"
author: Dhkim
date: 2026-12-19
branch: fix/hds-lane-chassis
id: l-dcebc595
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
12/19 사용자: 뒤에서 기다리는 YT가 서 있어도 앞길 구역(LANE)을 유지하는 12/13 규칙을 그대로 둔다. 1호기 탑 216 실제 알람 96건 재생에서 앞길 구역 알람은 수정 뒤 7건 남았고, 7건 모두 대기 YT의 구역이 앞의 작업 중 YT까지 덮어서 난 것이다. 5건은 작업자가 두 차 사이(대기 YT가 움직이면 위험한 자리), 2건은 작업 중 YT의 앞쪽이었다. 검출 오류가 아니라 규칙대로 난 알람이다.

## Tried and ruled out
아래 둘은 제안만 했고 만들거나 재생해 보지 않았다. 사용자가 기존 규칙 유지를 골랐다.
- 구역을 앞 YT의 뒤 끝까지만 그리기(2건이 없어질 것으로 예상)
- 앞 YT가 작업 중이면 대기 YT의 구역 끄기(7건이 없어질 것으로 예상, 출발 때 구역이 1~2초 늦게 켜질 수 있음)

## Watch out
헤드가 안 보이는 YT의 컨테이너와 샤시가 따로 잡혀 자기 차 위에 구역이 생기던 오탐 6건(PAC-199)은 이것과 다른 문제이고 따로 고쳤다. 그 수정의 첫 판은 앞뒤 간격 1.0배 폭까지 붙여서 옆 차선·뒤에 선 YT까지 한 대로 묶어 사람을 놓쳤다. 땅 쪽 옆선 차이 0.5배 폭, 세로 틈 0.3배 폭 안일 때만 붙인다.
In the code: multi_event_port.py YTGridZones._traffic, _join_parts
