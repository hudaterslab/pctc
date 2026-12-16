---
title: "탑 YT 화면 끝에 잘려 일부만 보이는 스프레더와 컨테이너는 오검출이 아니라 실제 물체다(12/10 사용자 확인): 학습 라벨에서 '가늘고 긴 SPREADER = 구조물'로 버리면 안 된다"
author: Dhkim
date: 2026-12-10
branch: refactor/one-file-sections
cost: { minutes: 28, tokens: 1357015 }
id: l-15d8a7e9
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
  - docs/tools/autolabel/rf_upload.py
  - docs/tools/autolabel/run_upload.sh
  - docs/tools/autolabel/rf_patch_grab.py
  - docs/tools/autolabel/run_patch.sh
  - docs/tools/autolabel/cone_trial.py
  - docs/tools/autolabel/cone_trial2.py
  - docs/tools/autolabel/rf_scratch_upload.py
  - docs/tools/autolabel/rf_cone_finish.py
---

## Decided
12/10 사용자, 비교 아티팩트 코멘트:
- 3-2(236) 오른쪽 끝을 새 13클래스 모델이 SPREADER 0.85~0.90으로 잡은 310장: "이거 스프레더 맞는데 우측에 잘려서 잘 안 보이는 거지"
- 1-2(216) 오른쪽 끝 좁은 띠를 CONTAINER_40FT로 잡은 535장: "이것도 40피트 컨테이너 맞음"
그래서 둘은 퇴보가 아니라 개선으로 고쳐 적었다. 기존 9클래스 모델은 이 프레임을 각각 9장, 0장만 잡았다.
## Watch out
- train_v1의 라벨 정리(~/autolabel/build_labels.py)는 "conf<0.6이고 높이/폭>3인 SPREADER는 크레인 구조물"로 보고 버렸다. 그런데 이것은 화면 끝에 잘린 실제 스프레더였다. 다음 판에서는 화면 끝에 닿은 상자는 남긴다.
- 12/09 다른 세션의 기록("3호기 236이 차선 옆 고정 구조물을 스프레더로 잡음 → 구조물 모양 SPREADER 거르기")도 같은 장면일 수 있다. 앱의 거르기 규칙이 잘린 실제 스프레더까지 버리는지 확인해야 한다.
- 잘린 컨테이너는 점수가 0.5 미만으로 낮다. 학습에 잘린 예시가 적기 때문으로 본다.
In the code: 173 ~/autolabel/build_labels.py(SPREADER 높이/폭 거르기), 비교 자료 /media/raid_share/pctc/autolabel_20261209/compare/
