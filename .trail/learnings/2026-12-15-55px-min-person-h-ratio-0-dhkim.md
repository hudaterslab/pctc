---
title: "안전모·조끼 사람 최소 높이는 55px(min_person_h_ratio 0.152)이고, 조끼는 머리 높이가 사람 상자의 0.35 이상이면 몸이 가려진 사람으로 보고 판정하지 않는다(12/15 사용자 결정, main 2b13483)"
author: Dhkim
date: 2026-12-15
branch: main
cost: { minutes: 34, tokens: 1340858 }
id: l-bf8e87a6
scope: repo
status: active
replaces: l-ad37701e
src: agent
touches:
  - "multi_event_port.py#NoHelmetDetector"
  - "multi_event_port.py#NoVestDetector"
---

## Decided
- 12/15 저녁 사용자 "둘다 적용하고 메인 머지후 커밋 배포하자". 같은 날 정한 사람 최소 높이 45px(0.125)를 55px(min_person_h_ratio 0.152, 360px 화면에서 54.7px 미만 빼기)로 올렸다. 안전모·조끼 둘 다.
- 조끼만: _head_on_person으로 맞춘 머리 상자 높이 / 사람 상자 높이 ≥ occluded_head_ratio(0.35, 0이면 끔)면 머리·어깨만 보이는 사람으로 보고 그 프레임 판정 안 함(stats occluded_skip). 사람 상자가 화면 아래 끝(높이 − EDGE_PX)에 닿으면 다리가 잘려 비율이 커지므로 그대로 판정. 머리를 못 맞춘 사람은 예전처럼 판정 안 함. 안전모는 이 규칙을 쓰지 않는다.
- 이유: 12/15 밤 3-under 233 조끼 오탐 12건은 서 있는 트레일러 뒤 사람이었고 측면 모델이 그 트레일러를 샤시로 못 잡아 샤시 거르기가 안 걸렸다. 여러 건이 머리·어깨만 보였다(20:15:38 사람 상자 [50,156,74,208], 52px).
- 효과(판독 114건 + 그날 밤): #91 #93, 3-233 20:10:26·20:15:03·20:15:38이 빠진다. 잃는 정탐: 조끼 #81 #84 #85 #86(3-230 호퍼 뒤 작업자, 머리 비율 규칙), 안전모 #34 #35 #100(55px 규칙).
- 언더 이벤트는 카메라 ROI를 쓰지 않는 결정(90715cc, 콘 NG·트럭출발은 use_camera_roi로 단말마다 다시 켬)은 그대로다.

## Tried and ruled out
- 사람 최소 높이 30px(오탐 −1·정탐 −1), 45px(오탐 −3·정탐 −2, 12/15 낮에 고름), 50px(오탐 −5·정탐 −3). 3-233 머리·어깨만 보인 52px 사람까지 빼려고 55px로 올렸다.

## Watch out
- 단말 system_config.json에 앱이 켜질 때 쓴 min_person_h_ratio 0.125가 이미 적혀 있어 코드 기본값만 바꾸면 안 바뀐다. 배포 때 no_helmet·no_vest 두 곳을 0.152로 고쳐야 한다.
