---
title: "관제 헬스체크 응답 activeSettings에 이벤트별 방송 횟수 soundNum(99 = 무한)이 오지만 앱은 읽지 않고 늘 3번 튼다(12/10 확인)"
author: Dhkim
date: 2026-12-10
branch: main
cost: { minutes: 21, tokens: 71164 }
id: l-4167121d
scope: repo
status: active
src: agent
---

## Decided
- 12/10 사용자 "스웨거 문서에 soundNum이라는 키가 있고 재생 횟수래, 확인해줘". 관제 OpenAPI(http://210.182.112.138/pctc/receiver/openapi.json) ActiveSettingData = {eventType, eventStatus, soundNum(필수, "관리자가 설정한 사운드 횟수(99: 무한)")}. POST /api/v1/cctv/health 응답 data.activeSettings에 들어 있다.
- 12/10 13:55 실제 응답(4-2, gc-004): 6종(CONTAINER_CONE_DETECT, EARLY_DEPART, PPE_DETECT, QC_APRON_HDS, SEASIDE_DETECT, YT_HEAD_CRUSH) 모두 soundNum 3.

## Watch out
- 앱은 activeSettings에서 eventStatus만 읽고(_apply_active_settings → RECEIVER_ACTIVE_SETTINGS) soundNum은 버린다. 방송 반복은 코드 상수 SITE_SOUND_REPEAT 3(12/01 사용자 "모든 알람 3번씩")이라 지금은 값이 같아 차이가 없다. 관제에서 바꾸면 단말은 따르지 않는다.
- 따르게 만들 때: 99(무한)는 방송 한 번 최대 길이 SITE_SOUND_MAX_SEC(60초)로 끊긴다(ffmpeg -t). 이벤트 이름 → 관제 eventType은 RECEIVER_EVENT_NAMES로 바꾼다.

In the code: HealthCheckDaemon._apply_active_settings, SITE_SOUND_REPEAT, site_sound_call ffmpeg -stream_loop.
