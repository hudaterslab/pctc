---
title: "FastDepth(NYU 실내 학습)로는 탑 YT 화면에서 스프레더·컨테이너·바닥 높이를 가를 수 없다: 깊이가 높이가 아니라 화면 위치를 따라가고, 스프레더 높이는 상자 넓이가 훨씬 잘 맞는다(12/10). 받은 dxnn은 단말에서 열리지도 않는다"
author: Dhkim
date: 2026-12-10
branch: main
cost: { minutes: 1, tokens: 10754 }
id: l-241906f2
scope: repo
status: active
replaces: l-4086485c
src: agent
---

## Decided
- 12/10 사용자: FastDepth(fastdepth_224x224.dxnn)로 탑 YT 화면의 스프레더·YT·컨테이너·바닥 구분 가능성 확인.
- float 원본(DeepX 모델 zoo FastDepth-1.onnx)으로 173에서만 시험: 226 1fps 녹화 12/09 08:00~09:41 4,523장, 13클래스 PT 검출 8,299상자, PLC hoist_pos. 결과 보기 전 합격 기준을 정함. 세 기준 모두 불합격:
  - 스프레더 깊이 대 높이 스피어만: 전체 화면 +0.36, 180도 뒤집기 -0.39(반대 방향), 차선 자르기 +0.51. 같은 상자의 전체·뒤집기 깊이 일관성 -0.50(음수). 화면 위아래 선입견: 뒤집기 출력의 행-깊이 ρ -0.80.
  - 컨테이너 대 빈 샤시 AUC 0.76 / 0.29 / 0.67, 컨테이너가 둘레보다 가까움 62% / 90% / 15%로 입력마다 뒤집힘.
  - 같은 프레임에서 스프레더 상자 넓이 대 높이 ρ 0.77: 검출기만으로 깊이보다 낫다.
- 결론: 이 모델을 단말용으로 다시 컴파일하지 않음(사용자 결정 전 권장).

## Tried and ruled out
- 받은 dxnn을 2-2 단말에서 열기: "Model file format version 9 is not supported. Please use model file version between 6 and 8."(단말 DXRT v3.3.2). 단말용은 173 dx-com 2.4.1로 ONNX부터 컴파일해야 한다.
- 모델 zoo 주소 FastDepth_1.onnx는 403, 하이픈 FastDepth-1.onnx만 받힌다. 2-2 단말에는 onnxruntime이 없다.

## Watch out
- 226 PLC hoist_pos는 클수록 낮다: 착지(landPin) 때 중앙값 2871, 아닐 때 1087(맨 위 대기).
- 깊이는 상대 순서로만 봤다(미터 거리 보정은 이미 기각된 방향).

In the code: docs/deliverables/깊이실험_20261210/depth_probe.py, report.json, sheet.jpg(원본 | 깊이 | 뒤집기 깊이, 밝을수록 가까움). 173 ~/depth_exp(ONNX·det13.jsonl.gz·rows.json). 녹화: 173 /media/raid_share/pctc/top_yt_rec_20261209_until15_1fps/2-2_226.
