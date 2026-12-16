---
title: "2·3호기 PPE 조끼 모델은 사용자가 ppe_v8m_reviewed로 정했고, 단말 vest.dxnn과 같은 절차로 dxnn을 만들었다"
author: Dhkim
date: 2026-12-01
branch: fix_receiver_seaside
cost: { minutes: 9, tokens: 55415 }
id: l-5ab1f30e
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/01 사용자 결정: 조끼는 이번에 검토한 ppe_v8m_reviewed(5클래스 v8m, 11/30 240·241 검수분 학습)를 쓴다. 원본 크롭 재비교는 하지 않기로 했다(11/30 흐린 크롭 비교에서는 지금 모델 31 대 27, 화면 전체 640에서는 37 대 50).
- dxnn은 지금 단말 vest.dxnn(vest5_v8s_ft_side)을 만든 절차 그대로: 640x640 입력, raw 출력(PPU 없음, 앱 output_format yolo), 보정 사진 11/29 조끼 학습 사진 1,000장(EMA), dx-com 2.4.1. 결과 28,153,427바이트, sha256 bf6d1b05…, 입력 UINT8 [1,640,640,3], 출력 output0 [1,9,8400] — 지금 vest.dxnn과 같은 모양이라 파일 이름만 vest.dxnn으로 바꿔 넣으면 된다.

## Watch out
- 검증은 PT와 ONNX가 같은지, dxnn 안 CPU 꼬리가 맞는지까지다. 양자화된 NPU 출력은 단말에서 돌려 보지 않았다.
- v8m이라 지금 v8s(11.9MB)보다 커서 NPU 메모리·계산이 늘고, 2·3호기 두 번째 앱과 기존 앱을 같이 돌리면 NPU 메모리가 넘칠 수 있다.
- 단말 ~/pctc_ppe의 vest.dxnn은 ../pctc/vest.dxnn 심볼릭 링크라, 링크를 지우지 않고 덮어쓰면 기존 앱 모델이 바뀐다.

In the code: /media/raid_share/ai_dataset/dataset_platform/dhkim/261129_vest_dhkim/dxnn/ppe_v8m_reviewed/compiled_raw/ppe_v8m_reviewed.dxnn (run_dxnn_vest.sh export verify calib compile check, SRC=ppe_side_1106/runs/ppe_v8m_reviewed/weights/best.pt, GPU 1)
