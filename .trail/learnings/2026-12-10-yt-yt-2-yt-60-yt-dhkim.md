---
title: "YT 헤드압착에 YT 통과를 넣었다: 헤드압착 창이 열린 착지 자리 아래를 통째로 움직이며 2초 지나가는 YT(헤드·빈·반 샤시)를 잡고, 그 자리에 섰던 것은 자리로 60초 기억해 뺀다. 짐 아래를 지나가는 YT는 샤시가 가려 헤드로 잡힌다(12/10, exp 브랜치)"
author: Dhkim
date: 2026-12-10
branch: main
cost: { minutes: 15, tokens: 137817 }
id: l-1b594d79
scope: repo
status: active
replaces: l-33a0c7a8
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/10 사용자 "예상 착지 지점이 생성된 시점에 그 아래를 지나가는 빈샤시의 YT 차량이 2초간 감지되면 이벤트, 헤드압착으로", 질문 답: "지나가는 샤시만", "exp → 재생 비교 → 보고". 받을 YT가 창이 열린 F 아래로 2초 넘게 달려 들어오는 것도 "정탐"(사용자), 226(PLC)도 그대로 켬, "샘플영상 만들어서 진행". 브랜치 exp/yt-pass-chassis(main 009f6b4 위, 37f22b7·21d842b·df59abd), main 머지·배포 전.
- 지나감 = 헤드압착 창이 열린 F와 겹침 0.3 이상 + 상자 앞뒤 끝이 같은 쪽으로 최근 1초에 F 길이 × 0.05(약 22px/초) 넘게 움직임(화면 끝에 닿은 끝은 빼고 봄). 열린 F 아래 처음 들어온 때부터 2초면 알람(reason yt_passing_under_load).
- 세는 물체는 YT 헤드와 빈·반 샤시. 합성 샘플(216 12/09 14:28 양하 + 14:22 지나간 빈 샤시 YT, 13클래스 INT8 NPU 검출): 짐이 중간 높이일 때 샤시는 1.5초만 0.41~0.51로 잡혔고, 짐이 낮을 때는 샤시가 한 번도 안 잡혔다. 헤드는 두 경우 모두 4초 동안 0.8~0.9로 잡혀서 헤드도 센다.
- 섰던 것 빼기: 착지 자리(F, 창이 닫혀도 30초 기억) 아래 앞뒤 끝이 다 멈춘 헤드·샤시·컨테이너의 자리를 60초 기억하고, 그 자리에서 새 번호로 나온 것도 뺀다(선적: 컨테이너 실은 YT가 짐을 들자 새 번호 빈 샤시로 떠남, PLC carry 창이 그때도 열림). 한쪽 끝만 움직이면(짐에 가림) 셈도 빼기도 안 함.

## Tried and ruled out
- 가운데 이동 "2초에 한 행(36px) 이상": 서 있는 샤시도 짐이 내려오며 상자 한쪽 끝만 바뀌어 가운데가 2초에 F 길이의 14%(226 15:05 tid 832) 움직였다. 앞뒤 끝 통째 이동이면 서 있는 샤시 97건 모두 3% 안.
- 빈 샤시만 세기: 합성 샘플2(짐이 낮을 때 지나감)를 놓쳤다.
- 섰던 것을 추적 번호로만 기억: 선적에서 클래스가 바뀌면(컨테이너 → 빈 샤시) 놓친다.

## Watch out
- 실제로 지나간 장면은 기록에 없어 합성 샘플·합성 시험(16개)으로만 확인했다. 12/09 새 모델 4.5시간 재생은 main과 같고 후보 0, 옛 모델 하루 재생에서 216 09:18:38 1건(받을 YT가 스프레더가 차선 위로 오는 중에 헤드로 10초 달려 들어와 섬, 사용자 기준 정탐).
- 샘플 영상·검출: 사무실 PL64 .112 ~/yt_eval13/sample(src0 원본, src1·src2 합성, det, ovl), PC docs/deliverables/YT빈샤시통과_20261210/sample/overlay_sample{0,1,2}.mp4. 합성은 tools/compose.py(차선 띠 x 855~995를 다른 때 화면으로, 짐·스프레더 상자는 원래대로 위에).
- 226(PLC 방식)은 PLC 숫자로 재생하지 못했다(영상 방식 재생·합성 시험만).

In the code: multi_event_port.py YTDischargeMonitor._pass_chassis(heads + chassis, others=containers; drop["pass_hit"]), YTHeadCrushDetector.process(window "pass"), YT_DEFAULT_CONFIG pass_chassis_hold_sec 2.0(0이면 끔)·pass_chassis_min_ioa 0.3·pass_chassis_min_speed 0.05. 시험: docs/deliverables/YT빈샤시통과_20261210/tests/pass_chassis_test.py 16/16.
