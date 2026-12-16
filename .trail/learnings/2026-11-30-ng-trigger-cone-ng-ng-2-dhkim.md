---
title: "콘 NG 알림 검증은 앱 폴더에 trigger_cone_ng 파일을 만들어 판정만 건너뛴 실제 NG 한 건을 내는 방식으로 하고, 2호기는 육측 스피커가 미설치라 스피커 단계는 건너뜀으로만 남는다"
author: Dhkim
date: 2026-11-30
branch: fix_receiver_seaside
cost: { minutes: 12, tokens: 65949 }
id: l-0581c981
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
  - docs/deliverables/검증로그_20261130/tests/manual_cone_test.py
---

## Decided
- 11/30 사용자 요청: 콘 NG 알림을 수동으로 낼 수 있게 했다. 파일(내용 = 카메라 IP 일부, 비우면 콘 카메라 첫 대)을 만들면 메인 루프가 1초 안에 지우고, 그 카메라 묶음 판정기의 pending에 NG 하나를 넣는다. 그 카메라의 다음 판정 프레임에서 실제 NG와 같은 길(사진·묶음 저장, 녹화, 캐빈·육측 스피커, 관제 15 전송, [EVENT RESULT])로 나가고 reason만 manual_trigger다.
- 세션 번호를 100000 + n으로 줘서 실제 세션의 tid와 겹치지 않게 했다(같은 tid는 한 번만 알람). 콘 NG 쿨다운은 0이라 이벤트 처리 쪽은 고치지 않았다.

## Watch out
- 관제에는 실제 콘 NG와 똑같이 간다. 시험 전에 관제에 알릴 것.
- 2호기 220~223은 육측 스피커가 아직 설치 전이다(ip_speaker none). 그래서 site_sound는 skipped not_configured로만 남는다. cps_alarm.host도 비어 있어 캐빈도 skipped no_host다(11/30 기준).
- 화면에 컨테이너가 없을 때 누르면 이벤트 상자가 화면 전체다.

In the code: multi_event_port.py CONE_NG_TRIGGER_FILE(앱 폴더 trigger_cone_ng), fire_manual_cone_ng, main 루프 trigger_checked(1초마다), ConeNgDetector.process reason. 사용: echo 220 > ~/pctc/trigger_cone_ng. 시험: docs/deliverables/검증로그_20261130/tests/manual_cone_test.py(2).
