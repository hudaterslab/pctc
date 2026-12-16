---
title: "측면 카메라용 새 조끼 모델은 조끼 한 클래스로 학습하고, 먼 사람·다리만 잡힌 사람은 판정 쪽 사람 필터로 뺀다"
author: Dhkim
date: 2026-11-30
branch: fix_receiver_seaside
cost: { minutes: 13, tokens: 83662 }
id: l-fe7bdf3e
scope: repo
status: active
src: agent
---

## Decided
- 11/30 사용자 결정: 측면 240·241 검수분(맞음)과 vest_allcolors_cli_v1(모든 색 조끼, 전시회 모델 best_vest1의 학습 데이터)을 합쳐 조끼 1클래스 v8m을 학습한다. 시작 가중치는 best_vest1(HF HudatersU/demo pt/best_vest1.pt, HudatersU/safety_vest와 같은 파일). 단말 vest.dxnn 자리에 바로 들어간다.
- 사람 크기·비율 필터와 다리만 잡힌 사람 빼기는 학습 라벨이 아니라 사람 판정(오탐 비교, 앱 no_vest)에 적용한다. 2호기 오탐 144건으로 정한 기준: 사람 상자 높이 ≥ 화면 높이 13%, 키/폭 1.5~6. 다리·부스 57건 중 53건이 빠지고 진짜 미착용 5건 중 4건이 남는다.

## Tried and ruled out
- 사람·안전모·조끼 다중 클래스로 vest_allcolors까지 합치기: vest_allcolors에는 사람·안전모 라벨이 없어 자동 라벨로 채워야 해서 고르지 않았다.
- 01_PPE와 합쳐 학습: 02_cctv(98%)에 조끼 라벨이 없어, 1에폭 중간 가중치가 조끼 보이는 오탐 64건 중 8건만 찾았다. 사용자 요청으로 중단했다.
- 사람 높이 54px(화면 15%) 이상 필터: 진짜 미착용 5건(44~53px)이 모두 빠진다.

## Watch out
- 허리를 숙인 작업자는 키/폭이 1.0~1.4라 비율 필터에서 판정이 빠진다(조끼 보이는 오탐 64건 중 18건).
- 필터 기준은 2호기 220·222의 640x360 이벤트 사진으로만 잡았다. 카메라 줌이 다르면 높이 기준을 다시 봐야 한다.

In the code: /media/raid_share/ai_dataset/dataset_align/main_dataset/pctc/side/ai는 여기폴더안에서 사용/dhkim/ppe_side_1106/ build_vest.py, data_vest.yaml, train.sh(INIT=…/vest_allcolors_cli_v1/best_vest1.pt DATA=data_vest.yaml), runs/vest_v8m_allcolors_reviewed, fp_eval.py --min-h-ratio 0.13 --ar 1.5 6.
