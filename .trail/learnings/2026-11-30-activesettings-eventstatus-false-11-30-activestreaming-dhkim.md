---
title: "관제 activeSettings(eventStatus)가 false인 이벤트는 11/30부터 현장 알람(스피커·캐빈)만 끄고 관제 전송은 한다. 영상 전송은 activeStreaming을 따른다"
author: Dhkim
date: 2026-11-30
branch: fix_receiver_seaside
cost: { minutes: 19, tokens: 163006 }
id: l-de06233a
scope: repo
status: active
replaces: l-513f91cc
src: agent
touches:
  - multi_event_port.py
  - docs/deliverables/해측추락방지_20261027/tests/seaside_test.py
  - docs/deliverables/PLC_CPS인터페이스_20261123/tests/plc_logic_test.py
---

## Decided
- 11/30 사용자 결정: activeSettings에서 eventStatus false인 이벤트는 현장 알람(육측·해측 SIP 스피커, CPS 캐빈)만 내지 않고, 판정·저장·녹화·관제 전송(사진·영상)은 한다. 11/26에는 반대로 관제 전송만 막았다. cameras.json receiver_event_status false는 그대로 관제 전송만 막는다(둘의 뜻이 다름).
- activeStreaming이 오면 사이트 기본값(PCTC는 사진만)보다 그 값을 앞세운다. true면 PCTC도 영상을 보내고, false면 HJIT도 보내지 않는다(11/26 그대로).
- 값은 메모리에만 둔다. 켠 직후 응답을 받기 전에는 모두 켜짐(알람 냄)으로 본다. 헬스체크가 실패하는 동안은 마지막 값을 쓴다.

## Watch out
- 과속 스피커는 관제 사진 전송에 성공한 뒤에 울리며, 과속(SPEED_VIOLATION)이 false면 전송은 해도 스피커는 울리지 않는다.
- GUI 이벤트 목록에서 activeSettings false는 [ALARM OFF](주황), 관제 전송을 막는 설정(receiver_event_status·receiver.enabled·off_hours)은 [API OFF](회색)로 나온다.
- 안전모·조끼처럼 관제 이벤트 번호가 없는 이벤트는 activeSettings와 관계없이 알람을 낸다.

In the code: multi_event_port.py receiver_alarm_off(api_event_type), Camera 이벤트 블록(send_cps_alarm·play_site_sound 앞), _send_event_image_task(과속 스피커), Camera.draw 이벤트 목록, HealthCheckDaemon._apply_active_settings, _send_receiver_file(event_off_in_control 이유는 없어짐). 시험: docs/deliverables/해측추락방지_20261027/tests/seaside_test.py T14c·T14e(T10d는 11/29부터 실패, 무관).
