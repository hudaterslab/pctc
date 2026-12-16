---
title: "신규 PPE 크롭 모델을 앱에 넣는 길(models.PPE_CROP)을 만들었지만 4호기 실제 영상 재생에서 밤 주황 조끼는 색으로도 못 거르고 트럭 운전석 운전자·우산 머리를 맨머리로 봐 안전모 오탐이 늘어 단말에는 안 넣었다(12/07)"
author: Dhkim
date: 2026-12-07
branch: main
cost: { minutes: 12, tokens: 76603 }
id: l-b2e24817
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/07 사용자 "신규 모델 적용하고 색 로직도 적용해두자": 앱에 PPE_CROP 모델 키(클래스 helmet·head·vest, yolo, 엔진 1, 점수 기준 helmet 0.2·head 0.3·vest 0.2)와 ppe_crop_detections(사람마다 원본 크롭 좌우 15%·위 10%·아래 5%, 최대 4명, 한 머리 안전모·맨머리 겹치면 점수 높은 쪽만, 옛 꼴 HELMET 0/1·VEST vest로 바꿈)를 넣음. system_config.json models.PPE_CROP이 있을 때만 HELMET·VEST 대신 씀(event_model_keys·run_camera_inference). 맨머리 0.3은 4-2 판독 점수 분포로 정함(후드 25명 점수 0~0.78 중앙 약 0.55, 우산 0.22·0.24·0.43, 안전모 보인 사람 0~0.31).
- 검증(4-2 miss_watch가 앱 새 코드(~/miss_watch/app_src.py)와 4호기 설정 + PPE_CROP + vest_color_min_height_ratio 0.055로 21시를 다시 판정): 한 장 기준 미착용 29 → 50(조끼 38·안전모 12). 주황 조끼(파란 점퍼 위) 21장은 색 판정 높이를 낮춰도 그대로 조끼 안 입음(밤 주황이 칙칙해 [2,22,80,60] 밖). 새 오탐: 240 트럭 운전석 운전자 7장(창 너머 맨머리, 차량 미검출로 운전석 빼기 안 됨, 상자 높이/폭 1.40~1.48·높이 약 31px), 242 우산 3장 맨머리. 단말 적용 보류.

## Watch out
- 운전석 운전자: min_box_hw_ratio를 1.4 → 1.6으로 올리면 7장 중 6장 빠짐(선 사람은 2.04~3.47). 허리 숙인 작업자도 더 빠진다(12/01 2호기 조끼 입은 68명 중 9명이 1.4 미만).
- 주황 조끼: 밤 실제 몸통 화소 HSV를 단말에서 숫자로 재서 범위를 다시 정해야 함(S·V를 낮추면 맨살·갈색 옷이 입음으로 바뀔 위험, 12/07 관제 사진 시험에서 S 70·V 50은 진짜 안 입은 22명 중 1~2명을 입음으로 바꿈).
- 단말에 넣으려면 언더마다 ppe3_crop_v8s_320.dxnn(11.5MB)을 옮기고 models.PPE_CROP을 적은 뒤 재시작. 2호기 언더는 조끼 모델이 ppe_v8m_reviewed라 따로 비교 필요.

In the code: PPE_CROP_MODEL·PPE_CROP_CLASS_NAMES, ppe_crop_detections, event_model_keys, run_camera_inference(crop 갈래), model_confidences.PPE_CROP. 시험 docs/deliverables/정오미탐감시/tests/ppe_crop_test.py. 재생 결과 docs/deliverables/미탐감시/4-2/20261207_21_newmodel/.
