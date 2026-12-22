---
title: "영상 방식 헤드압착은 빈 스프레더(surely_empty)면 아예 안 센다: 빈 판단을 상태 이름으로 하면 든 스프레더 현장 시험 알람이 지워져 surely_empty를 골랐고, 화면 끝 빈 스프레더 안 1은 걷어냈다(12/22 사용자, 되돌리기 확인 포함)"
author: Dhkim
date: 2026-12-22
branch: fix/crush-236-2115
cost: { minutes: 12, tokens: 41520 }
id: l-fde98487
scope: repo
status: active
replaces: l-7e0e8572
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/22 사용자: 영상 방식 헤드압착은 빈 스프레더면 아예 안 울린다. 상태 셈(head_under_load·head_unseen_chassis)과 YT 통과(yt_passing_under_load) 둘 다 해당한다. 216 12/19 23:42~23:45 묶음 A·B가 모두 오탐이었다. 적하 때 빈 스프레더가 헤드 위로 내려오는 것을 못 잡는 위험을 듣고도 이렇게 정했다. 설정 vision_empty_no_crush(기본 true)로 되돌릴 수 있다.
- '빈'은 surely_empty로 정한다: 3초 안에 빈 SPREADER를 봤고, 5초 넘게 이어서 보였고, 10초 동안 든 스프레더를 한 번도 못 봤다. 지금 상태 이름(EMPTY_DOWN·EMPTY_HOVER)으로 정하는 안과 견줘 든 스프레더를 빈 것으로 잘못 보는 일이 적어서 골랐다.
  - 현장 시험 6장면(알람 50건)에서 surely_empty는 셈 프레임 2,406개 중 0개, 알람 0건을 지운다.
  - 상태 이름으로 정하면 976개 프레임이 걸린다. 236 15:57은 알람 11건이 모두 없어지고, 16:05 첫 알람은 16:05:24 → 16:05:53, 216 14:26은 14:26:52 → 14:27:12로 늦어진다. 든 채 낮게 뜬 스프레더가 EMPTY_HOVER 대체 분기(든/빈을 안 봄)로 떨어지기 때문이다.
- 안 1(화면 좌우 끝에 잘린 빈 스프레더, edge_empty)은 걷어냈다. 조건이 surely_empty를 품어 새 규칙의 일부이고, 2115 장면은 새 규칙만으로 0건이다.
- 안 A(cross_ratio > 1일 때 헤드가 차선 따라 vision_head_move_px_s 5.0px/s 넘게 움직이면 안 셈)는 든 스프레더용이라 그대로 둔다. 236 12/20 19:44:57이 그 사례다.
- 양하작업 중(flow_on) CARRY_HIGH 예외(12/20 246 08:37)는 새 규칙에 덮인다. 예외를 남긴 변형과 결과가 같았지만 시험이 안 된 것이다: 재생 세트의 셈 프레임에 CARRY_HIGH·surely_empty·양하작업이 함께 참인 프레임이 0개. 남길지는 총괄·사용자에게 물었다.
## Tried and ruled out
- 빈 = 지금 상태가 EMPTY_*: 위와 같이 현장 시험 알람을 지운다. 216 남는 5건은 1건까지 줄지만 고르지 않았다.
- 화면 끝·cross_ratio만으로 가르기는 안 된다. 현장 시험 첫 알람도 화면 끝에서 cross_ratio 2.1~2.8이다.
## Watch out
- surely_empty는 느리게 켜진다. 그래서 빈 스프레더라도 다음 두 경우에는 여전히 센다.
  - 화면에 들어온 지 5초가 안 됐을 때. 합성 1557은 15:57:33에 1건이 남는다(15:57:37.2부터 surely_empty).
  - 든 스프레더가 한 프레임이라도 잡히고 10초가 안 됐을 때.
- 216 12/19 23:42 묶음에서 eb23b87에 남던 5건 가운데 23:45:22·23:45:27 2건만 빠진다. 남는 3건의 이유는 다음과 같다.
  - 23:44:47·23:44:52: 23:44:46.33에 든 스프레더가 한 프레임 잡혔다. 그 뒤 10초 동안은 빈 것으로 확정하지 않는다.
  - 23:45:04: 스프레더가 23:44:53~23:45:01 동안 안 보였다. 다시 보인 뒤 5초가 안 됐다.
- 되돌리기(false·null, 둘 다 멈추지 않음)는 eb23b87이 아니라 '안 1 전 + 안 A'다. 216 12/19 23:42 묶음이 28건으로 돌아간다(eb23b87 5건). 236 12/21 21:15는 헤드가 움직여(22.5·16.7px/s) 안 A가 막아 0건 그대로다.
- 든 스프레더를 10초 넘게 빈 것으로 잘못 보면 진짜 알람을 잃는다. 226 현장 시험의 든 스프레더를 모두 빈 것으로 바꾼 합성은 eb23b87에서 10건(첫 14:12:14)이었는데 이제 0건이다. 226 새 모델은 흰·옅은 40ft 들기를 빈 것으로 낼 때가 있다(12/15 기록).
- PLC 방식(226)은 이 규칙과 관계없다. PLC loading 창(안 잠김·내려옴)은 빈 스프레더도 센다. 단, YT 샤시 위 컨테이너를 집으러 오는 경우(loaded_pass_sec)는 뺀다. PLC 값이 없거나 낡으면 영상 방식으로 넘어가 이 규칙을 따른다.
- 넓힌 허용으로만 붙은(cross_ratio > 1) 컨테이너가 착지 높이 위에 있고 헤드가 5~20px/s로 들어오는 경우는 YT 통과로도 잡히지 않는다. 이유는 셋이다.
  - YT 통과 창은 HEAD_CRUSH 상태이면서 실제로 내려오는 중일 때만 열린다.
  - cross_ratio > 2이면 창이 닫힌다(pass_chassis_cross_tol).
  - 지나감으로 보는 속도 문턱이 F 길이 × 0.05/s, 236 40ft에서 약 20px/s다.
- 컨테이너를 든 채 낮게(s ≤ 1.3) 떠도 상태가 EMPTY_HOVER가 된다.
In the code: multi_event_port.py YT_DEFAULT_CONFIG vision_empty_no_crush·vision_head_move_px_s, VisionCraneState.no_crush_empty·surely_empty·_drop(moving, 셈 조건)·반환 vision.no_crush, YTDischargeMonitor._pass_chassis(no_crush면 hover). 시험: docs/deliverables/236헤드압착2115_20261222/tests/probe.py(VAR=stateB·Aflow)·run_E.sh·meas.py·pass_gate_test.py, 기준 장면 syn_236_1211_1557_empty·1605_empty(12/22 '안 울려야'로 바꿈).
