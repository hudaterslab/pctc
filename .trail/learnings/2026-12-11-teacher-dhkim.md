---
title: "새 영상 자동 라벨은 정답 맞춤용으로 이어 학습한 라벨용 모델(teacher)로 하고, 그랩 상자는 들린 컨테이너 전체로 그린다"
author: Dhkim
date: 2026-12-11
branch: main
cost: { minutes: 30, tokens: 123601 }
id: l-d03a4038
scope: repo
status: active
src: agent
touches:
  - docs/tools/autolabel/gt_style.py
  - docs/tools/autolabel/gt_style_sheet.py
  - docs/tools/autolabel/gt_split.py
  - docs/tools/autolabel/v3_label.py
  - docs/tools/autolabel/v3_upload.py
  - docs/tools/autolabel/gt_umbrella_split.py
  - docs/tools/top_rec_pull_1210b.sh
---

## Decided
- 12/11 사용자 "로보플로 정답지 보고 그런 스타일로 라벨링해줘": 12/10 검수 정답 749장을 (카메라, 10분 구간) 단위로 맞춤용 501 / 검증용 248로 나눔. 검증용은 학습·모델 고르기에 안 씀(정답 시험용으로 남김). 새 사진은 pctc-topdown-gt에 절대 넣지 않음.
- 12/11 사용자: GRAB·TWIN 상자 = 들린 컨테이너 전체 윤곽(스프레더 틀 아님). 검수자가 그렇게 그렸고(너비 중간값 1.24배, p10~p90 0.93~1.48이라 고정 배율로는 못 흉내냄) 사용자가 새 데이터도 이대로 정함. 12/09 학습 라벨(grab.py, 스프레더 틀)과 다르다. gt/라벨기준.md에 적음.
- 12/11 사용자: 우산만 보이는 사람 = PERSON, 상자는 우산 전체.
- 라벨용 모델 teacher_1211/fit30/weights/last.pt(v2에서 맞춤용 501장 30에폭, batch 4). 검증용에서 v2 대비 13종 mAP50 0.764/0.718, mAP50-95 0.702/0.567, 사람 R 0.922 P 0.819(v2 0.748/0.524), 우산 6/10(v2 0), 40ft 정밀도 0.815(바다 쪽 끝 컨테이너 안 그리는 정답 방식 학습), 크기까지 맞힌 들기 0.79(v2 0.69). 20ft 들기는 0/4, 반만 빈 샤시 R 0.33로 여전히 약함.
- 새 사진 3,000장(탑당 750, 12/10 09~11시 제외)을 Roboflow 새 프로젝트 pctc-topdown-v3 배치 v3_auto_20261211에 검수용 사전 라벨로 올림(사용자 결정). 클래스 기준 점수 기본 0.4, 사람 0.3, 빈 스프레더·트윈·반 샤시 0.35(검증용 F1 곡선이 평평해 재현율 쪽).

## Tried and ruled out
- grab.py 규칙만으로 크기 정하기: 정한 경우는 정확(검증용 40ft 21/22, 트윈 11/12)하지만 못 정한(unresolved) 사진이 많아 모델 대신 쓰지 못함.

## Watch out
- 정답의 반만 빈 샤시 상자는 규칙대로 비어 있는 절반만(1-2 긴 변 324px, 빈 샤시 628px). v2의 반 샤시 0.03은 실제 약점.
- 사람 고정 오검출(하루 중 몇 시간 같은 자리 흰 물체)은 앞뒤 30분 훑은 사진의 60% 이상에 IoU 0.7 넘게 같은 상자가 있으면 뺌(29개 뺌, 모두 물체 확인). 2-2 (1290,750) 흰 물체는 안 걸림.
- 검증은 같은 날(12/10 09~11, 비) 같은 카메라라 밤·다른 날 품질은 재지 않았다. 사전 라벨이지 그대로 학습용이 아니다.

In the code: 173 ~/autolabel/gt_split.py, teacher_1211/train.py, v3_label.py(scan/select/label), v3_upload.py, gt_style.py·gt_style_sheet.py(검수 방식 비교). 결과 v3_1211/(select.tsv, labels, rf_manifest.tsv, conf.json), gt/eval_1211_holdout/보고서.md. 로컬 사본 docs/tools/autolabel/.
