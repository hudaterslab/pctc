---
title: 226에서는 스프레더에 매달려 내려오는 컨테이너가 CONTAINER로 잡히지 않는다(SPREADER 상자만 나옴). 그래서 지금 헤드압착 이탈 판정은 226 양하에서 사실상 돌지 않는다
author: Dhkim
date: 2026-11-28
branch: fix_receiver_seaside
cost: { minutes: 31, tokens: 126949 }
id: l-6026fc8e
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 11/28 오후 컨테이너 적하 2사이클(13:28 파란 40ft, 13:08 흰 40ft)을 거꾸로 돌려 양하처럼 재생했다(PL64, 6272b7c, 414x736, topdown 0.25). 빈 YT 감시는 지금 규칙으로 켜졌다. 그러나 내려오는 동안과 착지 때 매달린 컨테이너는 한 프레임도 CONTAINER로 잡히지 않았고, SPREADER 상자(약 80x260)만 나왔다. track_container는 "컨테이너 상자 + 스프레더 30% 겹침"이 있어야 하므로 추적·평가·이탈 타이머가 모두 돌지 않았다.
- 가짜 컨테이너 상자를 넣으면 알람 경로는 설계대로 동작했다. cross +0.6w와 head +0.3L 모두 이탈 5.0초 뒤 알람이 났다.

## Watch out
- 시차와 좁게 잡힌 샤시(w 33px) 때문에 스프레더가 샤시 중심에서 1.36w 떨어져 보였다. 그러면 "찾는 범위"와 "30% 겹침" 조건도 깨진다.
- 거꾸로 돌린 하강은 들기 속도(약 100/초)라 실제 양하(약 47/초)의 두 배다. 시차 구간이 절반만 지나가니 통과해도 오알람 위험은 남는다. 실제 양하 영상으로 다시 봐야 한다.
- 대안 후보: 스프레더 상자(검출 98%)를 짐 대신 쓴다. 크기는 PLC 스프레더 길이나 상자 길이로 정하고, 위치는 높이만큼 되짚는다(PLC H, 없으면 상자 길이 ÷ 샤시 길이로 배율).

In the code:
- multi_event_port.py _YTUnit.track_container(컨테이너+스프레더 30% 겹침), container_search_zone, evaluate. PL64 ~/qa_20261128/demo(demo_replay.py --synth --inject, 역재생 프레임).
