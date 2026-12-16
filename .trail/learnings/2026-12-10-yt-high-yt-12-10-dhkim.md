---
title: "YT 통과 헤드압착은 영상 방식에서 빈 스프레더가 높이 떠 기다리는 동안(HIGH)은 세지 않는다: 선적 자리로 들어오는 실은 YT가 울렸다(12/10 브랜치)"
author: Dhkim
date: 2026-12-10
branch: main
cost: { minutes: 3, tokens: 28921 }
id: l-ac7164e8
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/10 사용자: 4-2(246) 22:12:10 헤드압착 관제 사진 정오탐 확인 요청 → 녹화 판독 결과 오탐. 빈 스프레더가 차선 0 위 높이(s 1.58, HIGH)에 떠 기다리고, 20ft 둘 실은 YT가 선적 자리로 들어오며 헤드가 F와 0.46 겹쳐 2초 지나감(이유 yt_passing_under_load). 사용자 "별도 브랜치로 테스트".
- 원인: 격자 방식(YTGridZones) approach 단계는 스프레더가 작업 차선에 0.5초 잡히면 상태가 HIGH여도 헤드압착 창(drop open)을 연다(선적은 다가오는 동안 헤드압착, 사용자 결정). head_under_load는 HIT_COUNT 상태에서만 세서 HIGH에 안 울리지만 YT 통과(_pass_chassis)는 창만 보고 셌다.
- 고침(exp/yt-pass-not-high bb0ddd4, main 머지 전): _pass_chassis의 Fo를 영상 상태 HIGH 동안 None. 짐 든 채 높이(CARRY_HIGH)와 내려오는 중은 그대로 셈. loaded는 스프레더 상자 안에 컨테이너 가운데가 있거나 GRAB 클래스였던 때부터 3초.

## Watch out
- 246 22:22:45도 같은 꼴(숫자로만 봄, 영상 안 봄). 스프레더가 먼저 와서 기다리는 선적마다 날 수 있다.
- 12/09 재생에서 빠지는 것은 216 09:18:38 하나: 빈 스프레더가 높이 지나가 화면 밖으로 나가는 동안 40ft 실은 YT가 떠남(검출 숫자로 판독, 짐 매달림 없음).
- 내려오는 중 지나가면 HIGH 동안 F 아래 있던 시간을 안 쳐서 알람이 늦어진다(합성 P02 10.6→11.4초).
- 매단 짐 합성 샘플 4개(YT빈샤시통과_20261210/sample det1·det2·v2)는 main과 같은 수로 울린다. 12/09 246 9클래스 재생이 지금 0건인 것은 예전 209건이 모두 driver_alighting_zone이었고 8f6f0b5(하차 구역은 HDS 켬일 때만) 때문이다.

In the code: multi_event_port.py YTDischargeMonitor._pass_chassis(Fo 줄). 시험: docs/deliverables/YT통과HIGH_20261210/tests/pass_high_test.py(P00~P03), tools/clip_replay_hc.py(단말 클립 재생, python3 -I로 돌리면 cv2를 못 찾음: 사용자 site에 있음), run_rp.sh(12/09 재생), rps/(매단 짐 샘플).
