---
title: PCTC 캐빈실 경고음(CPS)은 YT 이벤트(HDS 사람 진입·헤드압착)만 보낸다. 콘 NG·해측 추락은 12/11부터 안 보낸다
author: Dhkim
date: 2026-12-11
branch: main
cost: { minutes: 6, tokens: 50657 }
id: l-49770e88
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/11 사용자 "YT 이벤트만 캐빈실로 가게 바꿔줘". 그 전에는 8대 모두 cps_alarm.sounds에 yt_zone_person·yt_head_crush·cone_ng·seaside_person 4종이 있었다. 8대 system_config.json에서 cone_ng·seaside_person을 ""로 바꾸고(백업 system_config.json.bak_20261211_cabinyt) 코드 기본값도 같게(main 0263f5c), 14:13쯤 8대 재시작(사용자 승인).
- 안전모·조끼, 조기 출발은 원래 캐빈실로 안 보낸다.

## Watch out
- system_config.json은 시작할 때만 읽어 cps_alarm을 바꾸면 재시작이 필요하다(cameras.json과 다름).
- 캐빈 알람은 현장 스피커와 따로다: 관제 soundNum 0이나 speaker_enable로는 안 꺼지고, 관제 activeSettings false(receiver_alarm_off)만 둘 다 막는다.
- 12/11 기준 실제로 캐빈에 닿은 알람은 없다: 1호기·3호기(host 192.168.1.3:4010)는 모두 연결 거부, 2호기·4호기는 host가 비어 안 보냄.

In the code: multi_event_port.py SYS_CFG cps_alarm.sounds, send_cps_alarm(값이 ""면 no_sound_for_event).
