---
title: "관제 이벤트 번호 16 PPE_DETECT로 안전모 미착용만 보내고 조끼 미착용은 보내지 않는다"
author: Dhkim
date: 2026-11-30
branch: fix_receiver_seaside
cost: { minutes: 31, tokens: 275963 }
id: l-e0f5d148
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 11/30 관제가 16 PPE_DETECT(안전모·조끼용)를 준비했다. 사용자 결정으로 안전모 미착용(no_helmet)만 api_event_type 16으로 보내고, 조끼 미착용(no_vest)은 None(단말에만 저장)으로 둔다. RECEIVER_EVENT_NAMES에 16을 넣어 헬스체크 event_status에도 PPE_DETECT가 나간다.

## Watch out
- 2호기 system_config.json event_config.no_helmet.api_event_type이 null로 적혀 있어(앱이 기본값을 합쳐 다시 씀) 코드 기본값 16이 안 먹는다. 단말 파일을 16으로 바꿔야 한다.
- 2호기 cameras.json 220·222 receiver_event_status.no_helmet이 false라 관제 전송이 막혀 있다(11/28부터). 보내려면 true로 바꾼다.

In the code: multi_event_port.py RECEIVER_EVENT_NAMES, SYS_CFG event_config.no_helmet.api_event_type. 시험: docs/deliverables/안전모_20261128/tests/helmet_logic_test.py H09.
