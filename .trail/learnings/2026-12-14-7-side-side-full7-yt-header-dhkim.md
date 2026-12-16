---
title: "7클래스 side 모델(side_full7)에서 YT_HEADER는 운전석만 뜻하고 트레일러는 chassis라, 작업중 트럭출발의 샤시 띠 가림 판정에는 chassis를 넣지 않는다"
author: Dhkim
date: 2026-12-14
branch: main
cost: { minutes: 16, tokens: 186823 }
id: l-521844ef
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/14 사용자 요청으로 side_full7_20261212.pt(0 container, 1 tank, 2 spreader, 3 person, 4 YT_HEADER, 5 shelter, 6 chassis)를 dxnn으로 바꾸고, 안전모·조끼에 샤시 가림·대피소 안 사람 거르기를 더하는 작업을 시작했다. 앱 이름표는 7개로 늘렸고 5클래스 모델도 그대로 돈다(클래스 0~4 번호가 같음).
- 작업중 트럭출발(early_depart)의 "띠를 가리는 낯선 상자"에는 YT_HEADER와 다른 컨테이너만 넣고 chassis는 넣지 않는다. 기준을 잡을 때 본 내 YT의 샤시가 출발하며 움직이면 IoU 0.3 아래로 떨어져 낯선 상자가 되고, 띠를 덮어 출발 움직임을 세지 못하게 된다.

## Watch out
- 173 README: 4번 YT_HEADER는 이제 운전석 부분만이다(전에는 트레일러까지 잡히기도 함). 안전모·조끼 운전석 빼기(ppe_vehicle_boxes, in_vehicle_foot_ratio 0.55)와 early_depart header_conf는 옛 상자로 잰 값이라 새 모델로 다시 봐야 한다.
- 단말 system_config.json의 model_confidences.SIDE는 기본값을 통째로 바꾸므로, 배포할 때 shelter·chassis를 단말 파일에 넣지 않으면 두 클래스가 버려진다(앱이 경고함).
- 사무실 밖에서는 173에 `ssh -o HostName=100.123.1.173 fish-server`로 붙는다. 모델 원본은 /media/raid_share/ai_dataset/dataset_align/main_dataset/pctc/side/model/.

In the code: multi_event_port.py SIDE_CLASS_NAMES, model_confidences.SIDE 기본값, ConeObserver.__init__ side 클래스 수 경고, SIDE_OTHER_DRAW, EarlyDepart update의 strangers(5987), 브랜치 feat/side7-ppe ed41fa3.
