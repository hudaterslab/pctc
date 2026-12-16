---
title: "탑 YT 화면에서 깊이 모델(FastDepth, yolo26-depth-m)로는 스프레더 높이를 가를 수 없다: 둘 다 깊이가 화면 위치를 따라가고, 스프레더 높이는 검출 상자 넓이가 낫다(12/10). 모델 zoo 2_5_0 dxnn은 단말에서 안 열리고 2_4_0판은 열린다"
author: Dhkim
date: 2026-12-10
branch: main
cost: { minutes: 19, tokens: 190142 }
id: l-2bd6fb3d
scope: repo
status: active
replaces: l-241906f2
src: agent
touches:
  - multi_event_port.py
  - docs/deliverables/깊이실험_20261210/make_heatmaps.py
  - docs/deliverables/깊이실험_20261210/artifact/depth_heatmap.html
  - docs/deliverables/깊이실험_20261210/make_sheet.py
  - docs/deliverables/깊이실험_20261210/depth_probe.py
  - docs/deliverables/깊이실험_20261210/artifact/depth_y26.tmpl.html
  - docs/deliverables/깊이실험_20261210/artifact/fill_y26.py
---

## Decided
- 12/10 사용자: 깊이 모델로 탑 YT 화면의 스프레더·YT·컨테이너·바닥 구분 가능성 확인(FastDepth 다음 yolo26-depth-m).
- 173에서 float ONNX로만 시험(226 1fps 녹화 12/09 08:00~09:41, 13클래스 PT 상자, PLC hoist_pos). 결과 보기 전 기준: 스프레더 깊이 대 높이 |ρ|≥0.5(전체·180도 뒤집기 둘 다), 뒤집기 일관성 ≥0.5, 컨테이너가 둘레보다 가까움 ≥90%, 컨테이너 대 빈 샤시 AUC ≥0.8.
- FastDepth(4,523장): 높이 ρ 전체 0.36 / 뒤집기 −0.39 / 차선 0.51, 일관성 −0.50 → 불합격.
- yolo26-depth-m(3초 간격 1,508장): 높이 ρ −0.65(반대 방향) / −0.03 / −0.32, 일관성 −0.09, 전체 화면 깊이가 줄 순서와 ρ 0.996 → 불합격. 차선 자르기에서만 컨테이너가 둘레보다 가까움 100%, 빈 샤시 대비 AUC 0.94(검출기가 이미 하는 구분).
- 스프레더 상자 넓이 대 높이 ρ 0.77로 두 깊이 모델보다 낫다. 깊이 모델은 단말용으로 컴파일하지 않음(권장, 사용자 결정 전).

## Tried and ruled out
- 모델 zoo q-lite-dxnn/2_5_0 파일(fastdepth_224x224, yolo26-depth-m_768x768)은 dxnn 형식 9(dx-com 2.5.0-rc.1)라 단말 DXRT v3.3.2(형식 6~8)에서 안 열린다. yolo26-depth-m은 q-lite-dxnn/2_4_0·dxnn/2_4_0판이 형식 8이다.
- ONNX 주소: onnx/FastDepth-1.onnx(밑줄 이름은 403), onnx/yolo26-depth-m_768x768.onnx(88MB). 173 onnxruntime은 CPU뿐이라 yolo26-depth-m은 한 장 0.58초.

## Watch out
- 226 PLC hoist_pos는 클수록 낮다(착지 중앙값 2871, 맨 위 대기 1087).
- 빈 샤시 상자는 뼈대 사이로 바닥이 보여 상자 안 깊이가 바닥처럼 나올 수 있다.
- 173에서 pkill -f로 스크립트 이름을 찾으면 같은 줄이 든 ssh 셸까지 죽는다.

In the code: docs/deliverables/깊이실험_20261210/depth_probe.py(DEPTH_ONNX·DEPTH_IN·DEPTH_TAG·DEPTH_STEP·DEPTH_VARIANTS), make_sheet.py(예시 대조표 형식), artifact/. 173 ~/depth_exp. 아티팩트: https://claude.ai/artifact/LwrHd2rxvdxDc6PmBcoupV(FastDepth), https://claude.ai/artifact/XYRcKWEASvcaQmHBvmHBGZ(yolo26).
