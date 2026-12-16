---
title: "이벤트를 끄면 단말이 판정과 통신을 모두 멈추고, PLC 모드에서도 영상 판정은 계속하며, 해측 사람은 person과 signalman만 쓴다"
author: Dhkim
date: 2026-11-26
branch: fix_shpark
cost: { minutes: 36, tokens: 570558 }
id: l-271c8f00
scope: repo
status: active
src: agent
touches:
  - docs/deliverables/항만코드구조_20261126/03_사양서.md
  - docs/deliverables/항만코드구조_20261126/01_설계문서.md
  - docs/deliverables/항만코드구조_20261126/02_테스트.md
  - multi_event_port.py
  - docs/deliverables/해측추락방지_20261027/tests/seaside_test.py
---

## Decided
- 이벤트 on/off(지시 4, PCTC): 이벤트를 끄면 단말에서 그 이벤트를 판정하지 않고 통신도 하지 않는다. 관제 전송, 현장 스피커, CPS 캐빈 알람이 모두 멈춘다. 지금 있는 receiver_event_status(판정은 하고 관제 전송만 끔)와는 다른 스위치다. 관제 화면 activeSettings를 따르는 것은 아니다. (사용자 결정, 11/26 Plannotator 검토)
- PLC 모드: 설정 마법사에서 PLC 모드와 비전 AI 모드를 고른다. PLC 값이 들어와도 영상 판정은 늘 계산해서 PLC 판단과 나란히 남긴다(나중에 PLC 값이 틀렸음을 보여 주려는 실장님 지시). PLC 모드인데 값이 끊기면 지금처럼 영상 판정으로 돌아간다.
- 해측 사람 검출: hanjin_cctv_v2 클래스 중 person과 signalman만 topdown PERSON으로 넣는다. lowerbody는 뺐다(사용자 결정, 이유는 듣지 못함).
- 시험 스크립트는 저장소 tests/에 모으되 git에서는 제외한다(.gitignore). 단말 업데이트는 git pull로 한다.

## Watch out
- 단말 system_config.json에 model_confidences.HANJIN_V2.lowerbody가 이미 적혀 있어도, 판정은 HANJIN_PERSON_IDS 필터가 정하므로 lowerbody는 걸러진다.
- 지금 코드는 PLC 값이 있으면 Backreach 스프레더 판단을 건너뛰고(:5354-5358) YT는 over False면 컨테이너를 찾기 전에 돌아간다(:5780-5785). PLC 모드 구현 때 이 두 곳을 먼저 고쳐야 영상 판단이 남는다.

In the code: multi_event_port.py HANJIN_PERSON_IDS(:201), model_confidences.HANJIN_V2(:468), hanjin_persons_as_topdown(:5297), plc_cps_now(:10946), _rebuild_handlers(:9638, event_config.*.enabled는 지금 아무 데서도 안 읽음). 설계: docs/deliverables/항만코드구조_20261126/01_설계문서.md 4.3·4.4절, 부록 B. 시험: docs/deliverables/해측추락방지_20261027/tests/seaside_test.py 23/23(11/26).
