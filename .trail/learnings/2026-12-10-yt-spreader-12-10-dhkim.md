---
title: "탑 YT 화면 끝에 잘려 일부만 보이는 스프레더·컨테이너는 실제 물체라 라벨에 남기고, 크레인 분홍 하부 구조물 위 가는 SPREADER 상자는 구조물이라 뺀다(12/10 사용자 확인)"
author: Dhkim
date: 2026-12-10
branch: main
cost: { minutes: 29, tokens: 41842 }
id: l-1b090791
scope: repo
status: active
replaces: l-15d8a7e9
src: agent
touches:
  - multi_event_port.py
  - docs/tools/top_rec_pull_1210.sh
---

## Decided
- 12/10 사용자, 비교 아티팩트 코멘트:
  - 3-2(236) 오른쪽 끝에 잘린 스프레더: "이거 스프레더 맞는데 우측에 잘려서 잘 안 보이는 거지"
  - 1-2(216) 오른쪽 끝 좁은 띠: "이것도 40피트 컨테이너 맞음"
  - 그래서 v2 라벨은 화면 끝에 닿은 상자를 모든 클래스에서 같은 클래스로 남긴다. v1의 "가늘고 긴 SPREADER = 구조물로 보고 버림" 규칙은 뺐다.
- 같은 날 사용자 확인(다른 Claude 세션이 사진 확인 페이지로 받아 전달): 3-2·1-2 크레인 분홍 하부 구조물 위에 늘 같은 자리로 잡히는 가는 SPREADER 상자 657개는 "구조물 맞음, 빼는 게 맞다". v2_build.py의 SP_DROP을 그대로 둔다.
## Watch out
- 화면 끝 물체는 기존 9클래스 모델이 후보 상자 자체를 거의 내지 않는다. v2에서는 v1_cones 보조 모델이 화면 끝에서 찾은 상자를 클래스별 최소 점수로 더해(약 1,000개) 살렸다.
- 1-2 끝 40ft 조각 라벨은 836개로, 프레임마다 붙었다 안 붙었다 한다(깜빡임).
- 12/09 다른 세션의 기록("3호기 236 차선 옆 고정 구조물을 스프레더로 잡음 → 구조물 모양 SPREADER 거르기")이 이 분홍 하부 구조물을 말한 것인지, 앱 거르기가 오른쪽 끝의 진짜 스프레더까지 버리는지 확인해야 한다.
In the code: 173 ~/autolabel/v2_build.py(SP_DROP, 화면 끝 보조 상자), ~/autolabel/build_labels.py(v1), /media/raid_share/pctc/autolabel_20261209/train_v2/README.md
