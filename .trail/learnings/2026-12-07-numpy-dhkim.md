---
title: "추적기를 바꾸려면 외부 라이브러리를 설치하지 말고 코드로 옮겨 넣어야 한다: 단말에는 numpy만 있고, 녹화 기록 재생으로는 점수 낮은 상자로 잇는 효과를 볼 수 없다"
author: Dhkim
date: 2026-12-07
branch: main
cost: { minutes: 9, tokens: 127291 }
id: l-9ea3c9cf
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/07 사용자 "외부 라이브러리 포함해 더 좋은 트래커": 아직 결정 전. 권장안은 ByteTrack(MIT) 방식(칼만 움직임 예측 + 점수 낮은 상자로 2차 잇기)을 numpy만으로 앱에 옮겨 넣고, 작은 상자용으로 비교할 때만 상자를 넓혀 겹침을 세는 방식(C-BIoU)을 더하는 것. OC-SORT(MIT)는 비교 후보.
- 출력 형식 [x1, y1, x2, y2, tid, conf, cls]를 지금 SimpleTracker와 같게 두면 판정기 코드는 그대로 둔다.

## Tried and ruled out
- 겉모습 비교 모델(ReID)을 쓰는 BoT-SORT·StrongSORT·Deep OC-SORT: 사람마다 모델을 한 번 더 돌려야 하는데 NPU 여유가 없고(4호기 발열) .dxnn 변환도 필요.
- BoxMOT·Ultralytics 추적기: AGPL 라이선스 + torch 필요.
- pip 설치(Norfair·supervision 등): 단말 8대에 깔고 유지해야 하고 1호기 언더는 12/07 인터넷이 끊겨 있다.

## Watch out
- 4호기 탑(12/07 확인): Python 3.10.12, numpy만 있고 scipy·lap·filterpy·cython_bbox·torch 없음. ByteTrack 원본의 lap/scipy 짝 맞추기는 그리디로 바꿔야 한다.
- 2차 잇기를 쓰려면 사람 검출 기준(기본 0.40 또는 클래스별 최저값)을 0.1쯤으로 낮춰야 하고, 그러면 판정기가 점수 낮은 상자를 받는다. 판정기의 점수 사용을 먼저 확인할 것.
- .infer.jsonl에는 기준 아래 상자가 없어 재생으로는 움직임 예측·상자 넓히기 효과만 볼 수 있다. 2차 잇기는 카메라 하나에서 기준을 낮춰 실제로 돌려야 한다. 정답 표시가 없어 재생 지표(클립당 번호 수·끊긴 횟수)는 대략적이다.
- 16x14px 사람은 어떤 추적기로도 끝까지 이어지지 않는다. 번호에 기대는 PPE 연속 시간·착용 기억 위험은 남는다.

In the code: multi_event_port.py SimpleTracker(L2298), Camera.__init__ trk_topdown·trk_helmet(L8009~8013), 검출 기준 run_thres(L2091), build_inference_log의 detections·tracks(L8369). 예전 MotionTracker는 docs/deliverables/PPE오탐비교_20261207/app_before_4e1818c.py:2664(차량용 넓이 2.2배·비율 1.5배 거부 규칙 포함).
