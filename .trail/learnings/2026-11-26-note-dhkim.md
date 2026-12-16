---
title: "관제가 헬스체크로 보내는 이벤트 켜짐·영상 전송 값을 단말이 따르되, 이벤트를 꺼도 관제 전송만 막는다"
author: Dhkim
date: 2026-11-26
branch: refactory
cost: { minutes: 4, tokens: 40219 }
id: l-513f91cc
scope: repo
status: active
src: agent
touches:
  - "multi_event_port.py#HealthCheckDaemon._apply_active_settings"
  - "multi_event_port.py#_send_receiver_file"
  - "multi_event_port.py#RECEIVER_ACTIVE_SETTINGS"
---

## Decided
- 11/26 사용자 결정으로, 헬스체크 응답의 activeSettings(이벤트별)와 activeStreaming(이벤트 영상 전송 여부)을 단말이 따른다. 같은 날 앞서 정한 "관제 activeSettings는 따르지 않는다"를 뒤집었다.
- activeSettings에서 false인 이벤트는 관제 전송(사진·영상)만 막는다. 판정, 저장, 녹화, 현장 스피커, CPS 캐빈 알람은 그대로다. receiver_event_status와 같은 방식이다. 판정과 통신을 모두 멈추는 "지시 4" 방식은 사용자가 고르지 않았다.
- activeStreaming이 오면 사이트 기본값(PCTC는 사진만)보다 그 값을 앞세운다. true면 PCTC도 영상을 보내고, false면 HJIT도 보내지 않는다.
- 값은 메모리에만 둔다. 켠 직후 응답을 받기 전에는 모두 보내고, 영상은 사이트 기본값을 쓴다. 헬스체크가 실패하는 동안은 마지막 값을 쓴다. 해측처럼 안전 이벤트는 모르면 켜 두는 쪽이 낫다고 봤다.

## Watch out
- 11/26 08:07 전까지 PCTC 관제는 activeSettings 4개를 모두 false로 보냈다. 이 값이 다시 false로 바뀌면 그 이벤트는 관제로 가지 않는다. 판정과 스피커는 계속된다.
- 과속 현장 스피커는 관제 사진 전송에 성공한 뒤에 울린다. 그래서 관제가 과속(SPEED_VIOLATION)을 끄면 과속 스피커도 울리지 않는다.
- activeStreaming이 true가 되면 영상이 관제 전송 큐 하나를 같이 쓴다. 서버가 느리면 영상 한 건이 최대 60초까지 붙잡고, 그 뒤 사진 전송이 밀린다.
- 설계 문서 01_설계문서.md 범위의 "관제 activeSettings 따르기(결정 유지)" 줄은 이제 맞지 않는다.

In the code:
- `HealthCheckDaemon._apply_active_settings`: 헬스체크가 성공할 때마다 `RECEIVER_ACTIVE_SETTINGS`와 `RECEIVER_ACTIVE_STREAMING`을 갱신한다. 값이 바뀔 때만 로그를 남긴다.
- `_send_receiver_file`: api_event_type → `RECEIVER_EVENT_NAMES` 이름이 false면 skip, reason `event_off_in_control`(감사 기록에 남음).
- `VideoRecorder._queue_video_upload`: `RECEIVER_ACTIVE_STREAMING`이 None이 아니면 그 값을, None이면 `RECEIVER_SEND_VIDEO[사이트]`를 쓴다.
- 시험: `docs/deliverables/해측추락방지_20261027/tests/seaside_test.py` T14a~d (30/30 통과).
