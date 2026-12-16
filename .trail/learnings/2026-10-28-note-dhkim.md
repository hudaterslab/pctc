---
title: "콘 카메라 관측 횟수를 착지 뒤에 낮추는 방식은 효과가 없어 뺐다"
author: Dhkim
date: 2026-10-28
branch: cone_group
cost: { minutes: 7, tokens: 38382 }
id: l-39a0660d
scope: repo
status: active
src: agent
touches:
  - "multi_event_integrated.py#ConeNgDetector"
---

## Tried and ruled out
- 묶음에서 한 대가 착지를 확정하면, 늦게 잡는 나머지 카메라를 3Hz로 낮추는 방식(B)을 시험했습니다. 관측 수는 9% 줄었지만 CPU는 그대로였습니다(78%→83%, 흔들림 범위). 착지 확정률도 같았습니다.
- 오히려 늦은 카메라가 트럭 출발 뒤에 착지를 확정해서 세션이 4건 갈라졌습니다.
- 착지를 확정한 카메라 모두 출발 전 대기 동안 3Hz로 낮추는 방식(C)도 시험했습니다. 관측 수는 5% 줄었고 CPU는 81%로 효과가 없었습니다.
- 두 방식 모두 코드에서 뺐습니다.

## Watch out
- 146(pl64)에서 1080p 카메라 4대를 돌리면, 상한을 걸지 않아도 판정이 카메라당 초당 약 3회에 그칩니다. 그래서 3Hz 상한은 걸릴 일이 거의 없습니다.
- 관측의 약 56%는 컨테이너가 없는 IDLE 상태입니다. 부하를 줄이려면 IDLE 쪽을 보는 게 맞습니다.
- 판정만 단독으로 돌리면 4대에서 초당 23.6회를 CPU 25%로 처리합니다. NPU도 스레드를 늘리면 처리량이 거의 비례해 늘어납니다. 그래서 앱의 CPU 80%는 판정 밖(수신·변환·녹화 버퍼 등)에서 쓰입니다. 어느 단계가 얼마를 쓰는지는 아직 재지 않았습니다.
- 낮은 관측 횟수로도 착지 확정은 됩니다. 3Hz면 관측 간격 0.33초로 still_max_gap 0.6초 안에 들어옵니다.

In the code:
- 남긴 것: event_config.cone_ng.idle_observe_hz 3.0. 뺀 것: landed_other_observe_hz, landed_wait_observe_hz.
- 시험: 08-23 갠트리 142·143·145·146 영상, 작업 20건, 구버전 모델. 146 ~/cone_group_check/results/thrA|thrB|thrC, ~/cone_group_check/npu_split/result.txt
