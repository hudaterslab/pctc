---
title: "YT 영상 방식은 차량진입 없는 차선 위 빈 스프레더만으로는 작업·헤드압착 구역을 켜지 않는다(12/15 사용자 A안, main e7ea6ea)"
author: Dhkim
date: 2026-12-15
branch: main
cost: { minutes: 1, tokens: 2891 }
id: l-d7f4caa5
scope: repo
status: active
src: agent
---

## Decided
- 12/15 4호기 탑 246 15:33:08·16:58:34 HDS 오탐: 빈 스프레더가 차선 0 위 높이(HIGH, s 1.56) 70초 넘게 떠 있었고, YT·양하작업·차량진입이 없었는데 단계 규칙(idle → approach, 작업 UNKNOWN guess)으로 작업 칸이 켜졌다. 사용자 "A안으로 진행하자".
- A안: 영상 방식(plc_cargo False)이고 차량진입 판정을 쓸 때(ent), 그 차선에 차량진입이 없고 flow도 없고 스프레더가 빈 채(grab True 아님, HIGH·EMPTY_HOVER·EMPTY_DOWN)면 head_on·hds_on을 끈다. 설정 vision_empty_no_entry_off(기본 true). 12/15 18:08~18:14 탑 4대 배포.
- 재생(13클래스): 목표 3건 빠짐, 판독 정탐 손실·지연 0, 헤드압착 0, PC 시험 장면 첫 알람 지연 0, 226 PLC 차이 0.

## Tried and ruled out
- B안 "PLC처럼 차량진입이 없으면 무조건 끔": 판독 440건에서 정탐 14건을 잃는다(실제 착지·짐 든 내려옴인데 영상 차량진입이 안 켜진 경우: #34, 85, 100, 124, 263, 271, 274, 282, 336, 338, 425, 430, 434, 437).
- C안 246 vision_map parking에 스프레더 대기 자리 추가: 단말 설정이고 4호기만 풀려 고르지 않았다.

## Watch out
- 9클래스 모델은 grab이 늘 None이라 짐 든 스프레더도 EMPTY_HOVER·HIGH로 보여, 9클래스로 되돌리면 차량진입 없는 차선에서 정탐이 늦거나 빠진다(12/09 클립 재생: 정탐 2건 2.3~4.7초 늦음). 현장 탑은 12/10부터 13클래스.
- 차량진입이 늦게 켜지는 장면에서 알람이 늦을 수 있다(236 12/13 09:48:08 +0.8초).
- 같은 날 넣은 88e9d89(착지 뒤 빈 스프레더로 양하작업 해제, 같은 차량 다시 켜기 막음)와 별개다. 이건 양하작업이 없을 때의 단계 규칙을 막는다.

In the code:
- YTDischargeGrid.update: PLC 차량진입 조건(plc_cargo is not False and ent and not entry.on → hds_on False) 바로 뒤에 영상 방식 분기. by_yt(flow 또는 cargo LOAD)가 아니면 단계 규칙(head_on = approach, hds_on = approach/landed)으로 켜지던 경로.
- 재생 보고: docs/deliverables/오탐점검_20261215/yt/replay_noentry.md
