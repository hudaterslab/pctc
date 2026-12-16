---
title: "스피커·캐빈 알람은 성공 응답을 2초만 기다리고 끝낸다. HDS 위험구역은 YT가 달려온 방향으로 기울이고, 운전자 하차는 헤드 상자를 x축 양쪽으로 키운 구역으로 본다"
author: Dhkim
date: 2026-11-30
branch: fix_receiver_seaside
cost: { minutes: 1, tokens: 4627 }
id: l-7f5ccff5
scope: repo
status: active
replaces: l-e1ba60ca
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 육측·해측 SIP 스피커와 CPS 캐빈 알람은 성공 응답(200 OK, ResultCode)을 2초만 기다리고 세션을 끝낸다. SIP는 울리기만 하면 CANCEL, 그 뒤 1초 안에 늦게 온 200 OK는 ACK·BYE로 닫는다(응답 없는 SIP는 약 3초에 실패). 단계별 로그와 GUI 상태 줄(10초)을 남긴다. 표출은 단말 GUI로 해석했다.
- HDS 위험구역은 차선과 나란한 평행사변형이다(11/30 요청). 226 보정 행렬은 쓰지 않는다(사용자: 영상의 차량 진행 방향으로). 헤드가 헤드 길이 이상 실제로 달린 이동(travel)을 카메라마다 모아(0.2 이동 평균, 앞뒤 구별 없음) 차선 방향으로 쓰고, 상자를 그 방향으로 기울인다(가운데·높이 그대로). 켠 뒤 YT가 한 번 달리기 전에는 직사각형이다.
- 운전자 하차는 HDS(yt_zone_person) 안의 구역이다. 위험구역이 켜진 동안 헤드를 본 감시 중 YT의 헤드 상자를 x축 양쪽으로 헤드 폭 × driver_zone_ratio씩 키운다. 진행 방향 왼쪽 계산(첫 요청)은 사용자가 "헤드 bbox를 x축으로 키우는 게 쉽고 빠르다"며 양쪽으로 바꿨다. 위험구역과 겹치면 하차(driver_alighting_zone)로 기록한다(226은 위험구역이 넓어 헤드 옆 대부분이 그 안이다).
- 작업 차선 ROI(관제 roiSettings나 마법사)가 있으면 YT뿐 아니라 HDS 사람도 가운데가 ROI 안인 사람만 본다. 없으면 화면 전체.

## Watch out
- 단말 system_config.json의 cps_alarm.result_wait_sec는 3.0이 직접 적혀 있어 2.0으로 바꿔야 한다. cps_alarm.host가 비어 있으면 앱은 캐빈 알람을 안 보낸다.
- 차선 방향은 메모리에만 있어 재시작하면 다시 잡는다. 갠트리 이동(화면이 차선 방향으로 밀림)도 같은 방향이라 섞여도 된다. 하차 구역 x축은 세로 차선 카메라용이다.
- 11/30 2호기 CPS(192.168.1.3:4010)는 연달아 보낸 02~04에 FAIL_EXT를 줬다(뜻 모름). 지팬스 피드백: 한글 깨짐(우리 프레임에는 한글 없음), CurrentTime 형식(우리는 ISO+09:00, 단말 시계는 맞음).

In the code: multi_event_port.py site_sound_call·_site_sound_worker·_cps_alarm_worker·SPEAKER_HUD, YTDischargeMonitor._learn_lane·lane_dir(스냅숏), yt_lane_polygon, _yt_box_touches_polygon, YTZonePersonDetector.driver_zones·zone_shapes·process(ROI), Camera.draw. 시험: PLC_CPS인터페이스_20261123/tests/plc_logic_test.py D30·Y32·Z01·Z02, 해측추락방지_20261027/tests/sip_timeout_test.py.
