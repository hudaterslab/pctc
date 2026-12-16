---
title: "YT 헤드압착에 YT 통과를 넣었다: 헤드압착 창이 열린 착지 자리(F) 아래를 2초 지나가는 YT(헤드·빈·반 샤시)를 잡는다. 위에서 보면 매달린 짐 바로 아래 YT는 가려져, F 쪽으로 달리다 사라진 YT를 속도로 이어 센다(12/10, exp 브랜치)"
author: Dhkim
date: 2026-12-10
branch: main
cost: { minutes: 13, tokens: 104693 }
id: l-868674fa
scope: repo
status: active
replaces: l-1b594d79
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/10 사용자 "예상 착지 지점이 생성된 시점에 그 아래를 지나가는 빈샤시의 YT 차량이 2초간 감지되면 이벤트, 헤드압착으로", 답: "지나가는 샤시만", 받을 YT가 창이 열린 F 아래로 2초 넘게 달려 들어오는 것도 "정탐", 226(PLC)도 그대로 켬, "샘플영상 만들어서 진행", "컨테이너 합성이 너무 어설프다". 브랜치 exp/yt-pass-chassis(main 009f6b4 위, 37f22b7·21d842b·df59abd·5af1c06), main 머지·배포 전.
- 지나감 = 헤드압착 창이 열린 F와 겹침 0.3 이상 + 상자 앞뒤 끝이 같은 쪽으로 최근 1초에 F 길이 × 0.05 넘게 움직임. 열린 F 아래 처음 들어온 때부터 2초면 알람(reason yt_passing_under_load). 세는 것: YT 헤드·빈·반 샤시.
- 가려짐 이어 세기: F 아래이거나 F 바로 앞(F 길이 30% 안)에서 F 쪽으로 달리던 YT가 안 보이면 마지막 속도로 옮긴 자리가 F와 겹치는 동안(마지막으로 본 뒤 3초까지) 센다. 합성 샘플 2판에서 헤드가 F 끝에 닿자마자 매달린 컨테이너에 가려 1.5~2초 검출이 없었다.
- 섰던 것 빼기: 착지 자리(창이 닫혀도 30초 기억) 아래 앞뒤 끝이 다 멈춘 헤드·샤시·컨테이너 자리를 60초 기억, 그 자리에서 새 번호로 나온 것도 뺌. 한쪽 끝만 움직이면 셈도 빼기도 안 함.

## Tried and ruled out
- 가운데 이동 "2초에 한 행(36px) 이상": 서 있는 샤시도 상자 한쪽 끝만 바뀌어 가운데가 2초에 F 길이의 14% 움직였다(226 15:05). 앞뒤 끝 통째 이동이면 서 있는 샤시 97건 모두 3% 안.
- 빈 샤시만 세기, 보일 때만 세기: 짐 아래 YT는 샤시가 거의 안 잡히고 헤드도 짐 아래에선 끊긴다.
- 합성 1판(짐을 검출 상자로만 남김): 상자 밖 컨테이너가 잘려 YT가 다 보였고 그래서 알람이 났다(사용자 "어설프다"). 2판은 A 클립 픽셀별 중앙값과의 차이로 짐 모양을 따고 볼록 껍질로 채움(tools/compose2.py).

## Watch out
- 실제로 지나간 장면은 기록에 없어 합성 샘플(216 12/09 14:28 양하 + 14:22 지나간 YT, 13클래스 INT8 NPU)과 합성 시험 19개로만 확인. 12/09 새 모델 4.5시간 재생은 main과 같고(0건), 옛 모델 하루는 216 09:18:38 1건(받을 YT가 창 열린 F로 달려 들어옴, 사용자 기준 정탐).
- 이어 세기 때문에 F 바로 앞에서 다른 것에 가려 멈춘 YT도 3초 안이면 F 안에 있다고 볼 수 있다.
- 샘플: 사무실 PL64 .112 ~/yt_eval13/sample(v2/src1·src2 합성, src0 원본, det, ovl), PC docs/deliverables/YT빈샤시통과_20261210/sample/overlay_sample{0,1,2}.mp4.
- 226(PLC 방식)은 PLC 숫자로 재생하지 못했다.

In the code: multi_event_port.py YTDischargeMonitor._pass_chassis(heads + chassis, others=containers; pass_coast·pass_spots·pass_stood; drop["pass_hit"]), YTHeadCrushDetector.process(window "pass"), YT_DEFAULT_CONFIG pass_chassis_hold_sec 2.0(0이면 끔)·pass_chassis_min_ioa 0.3·pass_chassis_min_speed 0.05. 시험: docs/deliverables/YT빈샤시통과_20261210/tests/pass_chassis_test.py 19/19.
