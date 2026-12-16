---
title: "허깅페이스 모델 저장소에는 PCTC 해측·안전모·조끼 모델이 없어 download.sh만으로는 단말을 갖출 수 없고, 언더 단말의 번호판 모델은 허깅페이스 것과 다르다"
author: Dhkim
date: 2026-12-07
branch: main
cost: { minutes: 8, tokens: 158735 }
id: l-8a55a40d
scope: repo
status: active
src: agent
---

## Decided
- 12/07 18:00 확인(읽기만): 허깅페이스 HudatersU/port main에는 cone·side·topdown·face·plate·container_ocr_detector·container_rec_48x320·plate_ocr.onnx와 HJIT용 speeding·pose_plate만 있다. hanjin_cctv_v2.dxnn은 11/18에 HJIT speeding으로 바꾸며 지웠고, helmet_260622.dxnn·vest.dxnn·ppe_v8m_reviewed.dxnn은 올린 적이 없다.
- 그래서 새 단말이나 모델이 빠진 단말은 download.sh로 안 되고, 다른 단말에서 복사해야 한다(12/07 1호기 언더는 탑에서 내부망 scp로 넣는 단계를 따로 만듦).
- 단말끼리 같은 sha256(앞 12자리): hanjin_cctv_v2 b18ec1a5e91f, helmet_260622 bc7961a0ea04, vest 8948a1225f45, ppe_v8m_reviewed bf6d1b058ab4(2호기 언더만 조끼 모델로 씀, 1·3·4호기는 vest.dxnn). cone 489eb4536ff7·side 8c5202a08c94는 허깅페이스 최신(11/23)과 같고 1호기 언더만 옛 것(e0d6f21efe9b·f06b8748c132).
## Watch out
- 언더 단말의 plate.dxnn(a8d2a8490fd1)·plate_ocr.onnx(b3dc12ce53e4)는 허깅페이스(414e3aca772c·8dc11ce25e53)와 다르다. 언더에서 download.sh를 돌리면 이 둘을 허깅페이스 것으로 바꾼다(얼굴·번호판 가리기에 쓰는 모델).
- 조끼 모델이 크레인마다 다르니(2호기 ppe_v8m_reviewed, 나머지 vest) 호기별 PPE 오탐을 비교할 때 모델 차이를 먼저 뺄 것.
In the code: download.sh(SKIP_MODELS, 허깅페이스 tree API의 lfs oid로 sha256 비교), 단말 system_config.json models.VEST.
