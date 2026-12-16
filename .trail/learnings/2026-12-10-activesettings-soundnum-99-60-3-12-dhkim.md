---
title: "현장 방송 반복 횟수는 관제 헬스체크 응답 activeSettings의 이벤트별 soundNum을 따르고(99 = 60초까지 반복), 못 받았거나 관제 번호가 없는 이벤트는 3번이다(12/10)"
author: Dhkim
date: 2026-12-10
branch: main
cost: { minutes: 8, tokens: 60996 }
id: l-78affaad
scope: repo
status: active
replaces: l-4167121d
src: agent
touches:
  - docs/deliverables/방송횟수_20261210/tests/soundnum_test.py
---

## Decided
- 12/10 사용자 "스웨거에 soundNum 키가 있고 재생 횟수래, 확인" → 관제 OpenAPI ActiveSettingData = {eventType, eventStatus, soundNum(필수, "관리자가 설정한 사운드 횟수(99: 무한)")}가 POST /api/v1/cctv/health 응답 data.activeSettings에 온다. 12/10 13:55 실제 값은 6종 모두 3.
- 이어서 "해당 값 읽어서 재생횟수 SITE_SOUND_REPEAT에 반영" → feat/site-sound-num 3591dcb: 이벤트별 soundNum을 RECEIVER_SOUND_NUM에 담고 방송마다 그 횟수로 튼다. SITE_SOUND_REPEAT(3)는 받기 전·관제 번호 없는 이벤트의 기본값으로 남겼다.

## Watch out
- 99(무한)는 ffmpeg -stream_loop -1이고 방송 한 번 최대 길이 SITE_SOUND_MAX_SEC(60초)에서 끊긴다. 0·음수·문자·true는 버리고 전 값(없으면 3)을 쓴다(안전 알람을 조용히 끄지 않으려고. 끄는 것은 eventStatus false가 맡음).
- 조끼(no_vest)는 코드 기본값에 관제 번호가 없지만(api_event_type None) 단말 4대 system_config는 16(PPE_DETECT)이라 현장에서는 PPE 횟수를 따른다.
- system_config와 달리 관제 값은 헬스체크마다 바뀌므로 재시작 없이 다음 방송부터 반영된다.

In the code: HealthCheckDaemon._apply_active_settings, RECEIVER_SOUND_NUM, site_sound_repeat, play_site_sound(api_event_type), site_sound_call(repeat). 시험: docs/deliverables/방송횟수_20261210/tests/soundnum_test.py.
