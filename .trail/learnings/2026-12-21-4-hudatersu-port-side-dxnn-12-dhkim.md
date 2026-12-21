---
title: "언더 4대와 허깅페이스 HudatersU/port의 side.dxnn은 12/21부터 오탐and투곰스 모델(B)이다(사용자 결정, 이전 side_full7은 단말 백업과 HF 이전 리비전에 있음)"
author: Dhkim
date: 2026-12-21
branch: exp/side-new-model
cost: { minutes: 54, tokens: 219667 }
id: l-fdf429bc
scope: repo
status: active
replaces: l-55d4d182
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/21 사용자 "현장 반영해주고 허깅페이스에도 이걸로 커밋": 언더 4대 side.dxnn을 오탐and투곰스(B, sha256 d40a7d56…, 7클래스 순서 그대로, 640x384)로 바꿨다(15:53, 앱 다시 켬). HF HudatersU/port side.dxnn도 같은 파일로 바꿨다(HF 커밋 8fdcc7fb).
- 근거: 12/19~12/21 언더 알람 재생에서 현장 full7보다 부스 안·트레일러 뒤 오탐을 52건 더 없앴고, 콘 대상 컨테이너는 -1.4%p로 기준 안이다. 후보 A(side_merged_20261219)는 콘 -3.0%p로 보류했다. 문서 docs/deliverables/사이드신규모델_20261221/결과.md.
- 코드 수정 없음. 파일 이름·클래스 순서·입출력 모양이 같고 기준값(model_confidences.SIDE)도 그대로다.

## Watch out
- 되돌리기: 단말 ~/pctc/side.dxnn_bak_20261221(= side_full7_640x384.dxnn, a19bc9d7)로 덮고 앱을 다시 켠다. HF는 이전 리비전 93c204ef에 full7이 있다(side_full7_640x384.dxnn 이름으로도 남아 있음).
- B는 검증 세트 없이 전부 학습했다. 2호기 220 콘 클립 2건에서 샤시 검출이 0.40(full7 1.00)이라 2호기 작업중 트럭출발을 지켜봐야 한다. 221 클립 1건에서 화면 위로 잘린 높이 든 컨테이너를 놓쳤다.
- 실제 미착용 1건(4-243 12/20 22:06)이 빠졌다: 떠나는 트레일러를 B가 샤시로 잡고 샤시 10초 붙잡기로 트인 곳 사람까지 걸렀다.
- 탑 4대는 SIDE를 쓰지 않지만 download.sh를 돌리면 side.dxnn이 B로 바뀐다. 옛 5클래스 side_a1은 HF 리비전 33018cf7에 있다.

In the code:
- 단말 교체: ~/pctc/side.dxnn ← side_fp_twogoms_640x384.dxnn(같은 폴더에도 둠). 앱 재시작은 multi_event_port.py python 프로세스 SIGTERM.
- 173 원본: shpark 변환본 side_fp_twogoms_640_dxnn (12/21).
