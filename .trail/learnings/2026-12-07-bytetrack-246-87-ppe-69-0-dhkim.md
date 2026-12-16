---
title: "추적기 비교 재생 결과 ByteTrack보다 지금 추적기에 속도 예측·넓힌 겹침·겹침 큰 짝부터를 넣은 개선이 낫다: 246 끊김 87%·PPE 69% 줄고 합쳐짐 0, ByteTrack은 첫 속도 0인 칼만이 작고 빠른 상자를 못 이어 25% 줄거나 오히려 늘었다"
author: Dhkim
date: 2026-12-07
branch: main
cost: { minutes: 7, tokens: 45059 }
id: l-5b3d9962
scope: repo
status: active
src: agent
touches:
  - docs/deliverables/정오미탐감시/tracker_replay.py
---

## Decided
- 12/07 사용자 "진행해봐 바이트 트래커도 테스트해보고": docs/deliverables/정오미탐감시/tracker_replay.py로 이벤트 클립 .infer.jsonl의 원래 검출 상자(detections.TOPDOWN, 앱 점수 기준 넘은 것)를 추적기만 바꿔 다시 돌림(단말에서 numpy만). 지금 추적기 재생 번호 수가 앱 기록과 거의 같음(246 4,169/3,952, 2호기 PPE 1,394/1,396).
- 4호기 246 위험구역(4호기 언더 기록 166클립·164분): 끊김 지금 2,554 → 개선(simple+: 마지막 속도로 옮긴 자리 + 각 변 0.5배 넓힌 상자 IoU > 0.2 + 겹침 큰 짝부터) 332(−87%), ByteTrack 1,927(−25%), ByteTrack+넓힌 겹침 386. 위험구역 3초 첫 도달: 개선 32클립 빨라짐(합 119초)·늦어짐 0, ByteTrack 25클립 빨라짐·2클립 늦어짐·1클립 못 넘음, ByteTrack 새 번호 ≥0.4는 33클립 늦어짐·5클립 못 넘음.
- 2호기 PPE 220~223(200클립·199분, 약 4장/초): 끊김 지금 575 → 개선 180(−69%), ByteTrack 650(+13%), ByteTrack+넓힌 겹침 271.
- 튐(합쳐짐 의심) 모든 추적기 0. 권장: SimpleTracker에 개선 세 가지만 넣기(ByteTrack 통째 옮기기보다 짧고 같거나 나음). 앱에 넣을지는 사용자 결정 전.

## Tried and ruled out
- ByteTrack(칼만 등속): 첫 속도 0이라 작은 상자(16px)가 한 장에 12px 움직이면 첫 예측 겹침이 0.2 밑 → 매 장 새 번호(합성 60장 52번호). PPE 4장/초에서 더 나쁨. 새 번호 기준을 올리면 점수 낮은 작은 실제 사람(246 HDS 정탐 0.31·0.40)이 번호를 못 받음.

## Watch out
- 점수 낮은 상자로 잇기(ByteTrack 둘째 단계)는 기록에 앱 기준 아래 상자가 없어 시험 못 함. 가까운 두 사람의 번호 맞바뀜은 튐 지표로 못 잡음. 정답 표시 없음, 알람 클립만, 246은 세로 화면 기록.
- 개선을 앱에 넣으면 번호가 오래 이어져 위험구역 알람이 평균 약 3.7초 빨라지고(32/166클립), 번호에 묶인 착용 기억·운전석 빼기·주황 안전모 거부도 오래 유지된다(좋은 쪽이지만 잘못 이어지면 오래 틀림).

In the code: 앱 SimpleTracker(2298줄, trk_main·trk_topdown·trk_helmet, tracks[tid]['history'] 유지 필요). 재생 스크립트 tracker_replay.py(Simple·SimplePlus·KF·Byte, greedy 짝 맞추기).
