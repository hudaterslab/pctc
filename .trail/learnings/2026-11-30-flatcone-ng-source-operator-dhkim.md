---
title: "작업자가 본 납작콘은 앱 폴더에 flatcone 파일을 만들어 콘 NG 한 건으로 알리고, 단말 기록에는 작업자 신고(source operator)로 남긴다"
author: Dhkim
date: 2026-11-30
branch: fix_receiver_seaside
cost: { minutes: 1, tokens: 17962 }
id: l-36a8ee17
scope: repo
status: active
replaces: l-0581c981
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 11/30 사용자 요청: 콘 NG 알림을 사람이 낼 수 있게 했다. 납작콘은 측면 카메라 화질로 보이지 않아 판정이 못 잡으므로, 작업자가 보고 flatcone 파일을 만든다(내용 = 카메라 IP 일부, 비우면 콘 카메라 첫 대). 메인 루프가 1초 안에 지우고 그 카메라 묶음 판정기에 NG 하나를 넣는다. 다음 판정 프레임에서 실제 콘 NG와 같은 길(사진·묶음 저장, 녹화, 캐빈·육측 스피커, 관제 15 전송, [EVENT RESULT])로 나간다.
- 처음에는 이름이 trigger_cone_ng·reason manual_trigger였다. 사용자가 flatcone으로 바꾸고 "수동 트리거" 로그를 빼자고 했다. 검증 기록이 사실과 달라지지 않게, 로그 문구는 "[CONE_NG] 납작콘 신고"로, decision_trace는 reason flat_cone_reported·source operator(판정이 낸 것은 source detector)로 남기기로 사용자와 합의했다. 관제로 가는 사진·상자·이벤트 번호에는 이 표시가 없다(원래 decision_trace는 안 보냄).
- 세션 번호 100000 + n으로 실제 세션 tid와 겹치지 않게 했다. 콘 NG 쿨다운은 0.

## Watch out
- 2호기 220~223은 육측 스피커 미설치(ip_speaker none), cps_alarm.host 비어 있음(11/30). 그래서 알람은 site_sound·cps_alarm 모두 skipped로만 남는다.
- 화면에 컨테이너가 없을 때 신고하면 이벤트 상자가 화면 전체다.

In the code: multi_event_port.py FLAT_CONE_REPORT_FILE(앱 폴더 flatcone), report_flat_cone, main 루프 trigger_checked(1초마다), ConeNgDetector.process(reason·source). 사용: echo 220 > ~/pctc/flatcone. 시험: docs/deliverables/검증로그_20261130/tests/manual_cone_test.py(2).
