---
title: "새로 받은 DeepX 모델(dxnn 형식 9)은 현장 단말 런타임(DXRT 3.3.2, 형식 6~8)에서 안 열려서, 173의 dx-com 2.4.1로 다시 컴파일해야 한다"
author: Dhkim
date: 2026-12-10
branch: main
cost: { minutes: 12, tokens: 201358 }
id: l-4086485c
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
  - install.sh
  - docs/deliverables/깊이실험_20261210/depth_probe.py
---

## Decided
- 12/10 사용자: FastDepth(fastdepth_224x224.dxnn)로 탑 YT 화면에서 스프레더·YT·컨테이너·바닥을 가를 수 있는지 시험.
- 가능성은 먼저 float 원본(DeepX 모델 zoo FastDepth-1.onnx)으로 173에서 본다. 단말 NPU에는 올리지 않는다(앱이 돌고 있음). 숫자만 본다(미터 거리 아님).
- 미리 정한 합격 기준: 스프레더 깊이 대 PLC hoist_pos 상관 |ρ|≥0.5(방향 맞고, 전체 화면·180도 뒤집기 둘 다), 뒤집기 일관성 ρ≥0.5, 컨테이너가 둘레 바닥보다 가까움 ≥90%, 컨테이너 대 빈 샤시 AUC≥0.8.

## Tried and ruled out
- 받은 dxnn을 2-2 단말에서 열기: "Model file format version 9 is not supported. Please use model file version between 6 and 8." 단말은 DXRT v3.3.2. 단말 런타임 올리기는 하지 않는다.
- 모델 zoo ONNX 주소 FastDepth_1.onnx는 403이다. 하이픈 이름 FastDepth-1.onnx만 받힌다.
- 2-2 단말에는 onnxruntime이 없다(cv2 4.11은 있음).

## Watch out
- 173 /media/raid_share/ai_models/dxnn_compile의 컴파일(dx-com 2.4.1 venv, GPU 0)은 단말과 맞는 형식을 만든다. 단말용 FastDepth는 이 절차로 ONNX부터 다시 컴파일해야 한다.
- FastDepth 입력은 RGB, /255, NCHW 224x224(평균·표준편차 없음). NYU 실내로 학습된 모델이라 화면 위아래 위치 선입견을 뒤집기 대조로 걸러야 한다.
- 226 PLC(로컬 plc226)는 12/09 08:00~09:40만 있고, 173 m13 검출은 14:08 뒤뿐이라 이 시험은 13클래스 PT를 직접 다시 돌린다.

In the code: docs/deliverables/깊이실험_20261210/depth_probe.py(173 ~/depth_exp에서 실행, 결과 report.json·sheet.jpg). 모델: https://sdk.deepx.ai/modelzoo/onnx/FastDepth-1.onnx. 녹화: 173 /media/raid_share/pctc/top_yt_rec_20261209_until15_1fps/2-2_226(1920x1080 jpg, 초당 1장).
