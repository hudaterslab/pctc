---
title: "영상 방식 헤드압착은 넓힌 가로 허용(cross_ratio>1)으로만 차선에 붙은 스프레더일 때, 화면 끝에 잘린 빈 스프레더거나 아래 헤드가 차선 따라 움직이는 중이면 세지 않는다(12/22 사용자 안 1·안 A)"
author: Dhkim
date: 2026-12-22
branch: fix/crush-236-2115
cost: { minutes: 3, tokens: 20173 }
id: l-e8896a94
scope: repo
status: active
replaces: l-04c2264e
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/22 사용자 안 1: 빈 스프레더가 확실(surely_empty)하고 cross_ratio > 1이고 스프레더 상자가 화면 좌우 끝(2px)에 닿으면 헤드압착을 세지 않는다. 원인 장면: 3호기 탑 236 12/21 21:15:57·21:16:03(YT에 컨테이너를 내려놓은 빈 스프레더가 화면 오른쪽 끝에 잘린 채 넓힌 가로 허용으로 차선 0에 붙고 EMPTY_HOVER로 셈).
- 12/22 사용자 안 A(cross_ratio > 1일 때만): 헤드가 0.5초 안에 보였고 최근 1초 차선 방향 속도가 5px/s 넘으면 세지 않는다. 원인 장면: 236 12/20 19:44:57(컨테이너 든 스프레더가 화면 끝에서 기다리는데 YT가 들어와 서는 중, 헤드 9.2px/s). 현장 시험·합성 알람의 헤드 속도는 0.8px/s 이하.
- 효과(probe 재생, 5초 쿨다운, main → 안 1 → 안 A): 236 12/18~22 3→1→0, 216 12/19 23:42 묶음 28→5→5, 246 6→6→2(12/19 20:53:16·22:44:44, 12/20 01:57:11·04:07:48 CARRY_HIGH, 판정 기록 없음), 현장 헤드압착 시험 6장면·합성 2장면 변화 0.
## Tried and ruled out
- 화면 끝·cross_ratio만으로 가르기: 236 현장 시험 첫 알람도 화면 끝 + cross_ratio 2.1~2.8이다.
- 안 2(끝 조건 없이 surely_empty + cross_ratio>1): 합성 1605 첫 알람 9.5초 늦음. grab False 1초로 빈 것 판단: 합성 1557 7.5초 늦음.
- 화면 끝 스프레더 상자가 든 것이면 hit이 1초 이어져야 세기(안 B): 현장 시험 1605 첫 알람(0.3초만 이어짐)이 6.5초 늦어짐.
- 든 채 낮게 뜬 상태를 EMPTY_HOVER에서 빼기: 현장 시험 1557·1605 첫 알람이 바로 그 상태(EMPTY_HOVER, grab True)라 놓침. 화면 끝 상자 버리기(12/17 기각), EMPTY_HOVER를 HIT_COUNT에서 빼기.
## Watch out
- surely_empty인 빈 스프레더 헤드압착은 236 차선 0 꼴에서 약 7초 늦는다(합성 1605 16:05:31.4 → 38.6).
- 왼쪽 끝 분기 실례 = 246 12/20 04:03:22 EMPTY_DOWN(x1 0~2, 빈 스프레더, hit 5프레임 모두 0초에서 끊김). 지나가는 빈 스프레더라 막는 게 맞다.
- 컨테이너를 든 채 낮게(s ≤ 1.3) 떠 있어도 상태가 EMPTY_HOVER 대체 분기로 떨어진다(든/빈을 안 봄).
- 안 A가 놓칠 수 있는 것: 넓힌 허용으로만 붙은 짐이 내려오는데 YT가 밀고 들어오는 경우(YT 통과로 잡히는지 확인 안 함).
- 216 12/19 23:42~23:45 28건이 오탐인지는 사용자가 영상으로 다시 보기로 함(병합 조건).
In the code: multi_event_port.py VisionCraneState._drop 셈 조건의 edge_empty·moving, _head_speed, head_hist(update에서 채움), 설정 vision_head_move_px_s(기본 5.0). 시험: docs/deliverables/236헤드압착2115_20261222/tests/probe.py, run_fix.sh, run_A.sh. 기준 장면 field_236_1221_2115·field_236_1220_1944(안 울려야), syn_236_1211_1557_empty·1605_empty(울려야).
