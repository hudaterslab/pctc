---
title: "검증용으로 이벤트마다 판정·현장 알람·관제 전송 결과를 한 줄([EVENT RESULT])로, 통신·전송 건수를 10분마다 한 줄([COMM])로 남긴다"
author: Dhkim
date: 2026-11-30
branch: fix_receiver_seaside
cost: { minutes: 10, tokens: 87250 }
id: l-79b4f37b
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
  - docs/deliverables/검증로그_20261130/tests/verify_log_test.py
  - docs/deliverables/안전모_20261128/tests/helmet_logic_test.py
---

## Decided
- 11/30 사용자 요청(검증·통신·알람·이벤트 로그 강화, 네 가지 모두): 이벤트 기록 파일(CCTV_EVENT_ALERT/logs/event_날짜.jsonl)에 현장 알람 단계를 넣었다. site_sound(SIP 스피커: ok·failed·skipped, 걸린 시간, 실패 이유 NO ANSWER 2s·SIP 486 등), cps_alarm(캐빈: ResultCode·ResultMsg·응답 시간, 건너뜀 이유 no_host·not_pctc·no_sound_for_event·busy), alarm(control_alarm_off).
- 모든 단계는 append_event_audit_record 하나를 거치므로 거기서 event_id별로 모아, 판정 뒤 REC_POST_SEC + 90초에 [EVENT RESULT] 한 줄을 남긴다(카메라·이벤트 | 단계 결과 이유 시간 HTTP). 그 뒤에 온 단계(늦은 영상 전송 등)는 jsonl에만 있다.
- 같은 곳에서 단계·결과 건수를 세고, 헬스체크·PLC_CPS 수신 성공·실패도 세어 COMM_STATS_SEC(600초)마다 [COMM] 한 줄로 남긴다. 건수가 생길 때 확인하므로 아무 일도 없으면 줄도 없다.
- 관제 전송 건너뜀([API SKIP])은 DEBUG에서 INFO로 올려 journalctl에서 보인다.

## Watch out
- [EVENT RESULT]는 이벤트마다 타이머 스레드 하나(데몬)를 판정 뒤 약 2분 띄운다. 검증 로그가 실패해도 저장·전송은 이어진다(예외는 경고만).

In the code: multi_event_port.py _verify_record·_emit_event_result·comm_stat·append_event_audit_record, play_site_sound·_site_sound_worker, send_cps_alarm·_cps_alarm_worker, _send_receiver_file([API SKIP]), _send_event_image_task(과속 스피커 건너뜀), Camera 이벤트 블록(control_alarm_off), PlcCps 수신 루프·HealthCheckDaemon 루프(comm_stat). 시험: docs/deliverables/검증로그_20261130/tests/verify_log_test.py(4).
