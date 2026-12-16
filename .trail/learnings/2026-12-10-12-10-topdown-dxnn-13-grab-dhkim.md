---
title: "12/10부터 허깅페이스 topdown.dxnn은 13클래스라, GRAB 처리 코드가 들어가기 전 단말에서 download.sh를 돌리면 짐 든 스프레더를 못 본다"
author: Dhkim
date: 2026-12-10
branch: main
cost: { minutes: 4, tokens: 85110 }
id: l-b86ff486
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/10 사용자 "신규 모델 topdown.dxnn으로 해서 허깅페이스에 업로드". 173의 13클래스 INT8(train_v1, 1280x736, sha256 7d747e55…3bf2, 12,441,355바이트)을 HudatersU/port의 topdown.dxnn으로 바꿔 올렸다(HF 커밋 b4ef9418). 그때 dxnn_compile에 v1보다 새 topdown 컴파일은 없었다.
- 되돌릴 곳: 올리기 전 HF 커밋 c5b42d97, 옛 9클래스 topdown.dxnn sha f635246f6d8c(단말들이 쓰던 것).

## Watch out
- main 코드는 아직 9클래스 이름표뿐이다(GRAB 처리는 exp/yt-grab-classes, 커밋 전). 13클래스 파일을 받으면 클래스 9~12를 버려 짐 든 스프레더(GRAB_SPREADER_*)를 SPREADER로 못 보고, check_topdown_class_count가 경고한다. GRAB 코드와 단말 model_confidences GRAB 3종이 들어가기 전에는 단말에서 download.sh를 돌리지 않는다.
- 같은 HF 저장소를 HJIT 단말도 쓰는지(그쪽 topdown.dxnn 받기)는 확인 안 했다.

In the code: download.sh(HF 목록 sha로 비교해 다르면 바꿈), multi_event_port.py TOPDOWN_CLASS_NAMES·check_topdown_class_count. 모델 원본: 173 /media/raid_share/ai_models/dxnn_compile/topdown_13cls_v1_dxnn/compiled_raw/.
