---
title: "PPE(안전모·조끼) 감지 구역은 관제와 주고받는 ROI와 따로 카메라 키 ppe_roi_norm에 두고, 사람 상자 아래 가운데(발)가 그 안일 때만 판정한다. 관제로 안 보내려고 일반 ROI를 쓰지 않았다(12/10 브랜치)"
author: Dhkim
date: 2026-12-10
branch: main
cost: { minutes: 7, tokens: 96728 }
id: l-62e221cc
scope: repo
status: active
src: agent
touches:
  - docs/tools/tests/test_ppe_roi.py
  - multi_event_port.py
---

## Decided
- 12/10 사용자: "ppe 감지 카메라에서 ROI 설정하여 사람 bbox 하단부가 있을 때만 ppe 감지, 이 roi값은 관제서버로 전송 안 되게". 그리는 방법은 "설정 마법사에 단계 추가"(전용 그리기 명령 권장안 대신).
- 일반 ROI(roi_poly_norm)를 안 쓴 이유: 관제 ROI 사진(/roi/img)·roi_info와 관제 ROI 받기가 모두 이 값(해측은 zone_norm)이고, PPE 카메라 16대는 콘 NG·작업중 출발과 같이 쓰여 다른 이벤트에도 걸린다. 12/10 현장 16대 모두 roi_poly_norm이 비어 있었다.
- 관제 ROI가 있으면 그 조건(발·머리 ROI 안)도 같이 본다(AND). 안전모·조끼가 구역 하나를 같이 쓴다. 단말 GUI에만 하늘색 "PPE"로 그린다(관제 녹화 그림·ROI 사진에는 안 그림).
- 마법사로 카메라를 다시 정하면 기존 안전모·조끼 event_config가 지워지던 것을 남기게 고쳤다(4호기 no_vest.cross_cam_maps, 3호기 vest_infer_interval_sec).

## Watch out
- 브랜치 feat/ppe-roi e0012f5, main 병합·배포 전. 구역을 그리려면 언더 단말에서 서비스를 멈추고 --gui 마법사로 카메라를 다시 정해야 한다(이벤트도 다시 고름).

In the code: multi_event_port.py NoHelmetDetector(ppe_roi, _in_ppe_roi, process 사람 거르기), Camera._load_roi_conf·_ensure_roi·_inject_roi_to_handlers·draw, run_wizard_ppe_roi, run_wizard_batch_mode. 점검: docs/tools/tests/test_ppe_roi.py.
