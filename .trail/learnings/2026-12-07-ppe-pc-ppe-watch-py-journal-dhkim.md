---
title: "PPE 정오탐 감시는 개발 PC의 ppe_watch.py로 언더 단말 이벤트를 모아 보호구별로 판독하고, 판정 이유는 앱 로그 파일이 아니라 서비스 journal에만 남는다"
author: Dhkim
date: 2026-12-07
branch: main
cost: { minutes: 12, tokens: 72904 }
id: l-d4b194fd
scope: repo
status: active
src: agent
touches:
  - docs/tools/ppe_watch.py
  - docs/tools/ppe_watch_label.html
---

## Decided
- 12/07 사용자 "각 단말들 ppe 이벤트도 정상동작하는지 감시하는 스크립트, 정오탐 확인해서 보정해야해": docs/tools/ppe_watch.py(개발 PC 실행). 언더 단말 1~4호기에 ssh로 수집기를 보내 지난번 이후 PPE 이벤트(event_*.jsonl의 bbox 있는 본줄)와 상태(서비스·앱 PID·PPE 카메라 AI FPS·최근 15분 [HELMET]/[VEST] stats 합·최근 1시간 ERROR 줄)를 모으고, 사진은 /tmp/ppe_watch에 모아 tar로 한 번에 가져온다.
- 사진은 events/<cam>/images/<event>/<id>.jpg(상자 없는 640x360, 얼굴만 가림)와 events/ppe_group/<묶음>/companions/<id>/(묶음 다른 카메라의 같은 순간, 320px로 줄임). 판독은 보호구별(안전모 씀/안 씀/모름, 조끼 입음/안 입음/모름, 사람 아님), 정탐·오탐은 --report가 알람 종류에 맞춰 정한다.
- 안전모 판정 경로: [EVENT TRIGGERED] 줄 Objects의 no_helmet 점수가 1.00이면 색 판정(모델이 머리를 못 찾음), 아니면 모델. 12/07 하루 4호기 안전모 19건 중 18건이 색 판정.

## Watch out
- [EVENT TRIGGERED] 줄은 앱 로그 파일(CCTV_EVENT_ALERT/logs/cctv_날짜.log)에 남지 않고 서비스 journal(journalctl -u cctv_port)에만 남는다. 앱을 서비스가 아니라 손으로 켠 단말은 판정 이유를 못 읽는다.
- 앱 로그 파일은 커서 끝 30MB만 읽는다(최근 1시간 통계·오류용).
- 12/07 4호기 PPE 카메라 240~243 처리 속도가 3장/초(2호기는 10장/초).
- 12/07 07:54 무렵 2호기 PPE 묶음에는 PTZ 122·125·126도 있어서 같은 순간 사진이 6장이다(그 뒤 측면 4대로 바뀜).

In the code: docs/tools/ppe_watch.py(REMOTE 수집기 문자열, TERMINALS, MAX_EVENTS 300), docs/tools/ppe_watch_label.html(판독 화면 틀). 결과 docs/deliverables/PPE감시/(status.md, events.jsonl, state.json, img/, label.html).
