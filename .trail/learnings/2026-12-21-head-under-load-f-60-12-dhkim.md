---
title: "헤드가 보일 때의 헤드압착(head_under_load)에서 들어오며 끊긴 헤드의 옛 자리 기억은, 바로 옆 같은 차선 열에 F 밖이고 넓이가 기억의 60% 이상인 헤드가 보이면 버린다(12/21 사용자·리뷰)"
author: Dhkim
date: 2026-12-21
branch: fix/head-mem-moved
id: l-24cd269d
scope: repo
status: active
replaces: l-804c90aa
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/21 사용자: 226 14:32:55 오탐(head_under_load, source remembered)을 막는다. 기억 헤드를 쓸 때 아래를 모두 채우는 헤드가 지금 보이면 기억을 버린다: F와 안 겹침, 넓이가 기억 헤드의 60% 이상, 같은 차선 열(가로 겹침이 좁은 쪽 폭의 50% 이상), 가운데 거리가 기억 헤드 긴 변 2배 안.
- 거리 조건(담당 제안, 사용자 승인): 같은 차선 앞에 선 다른 YT 헤드가 F 밖에 보여도 진짜로 가려진 헤드 기억을 지우지 않게.
- 넓이 조건(리뷰 제안, 사용자 승인): container_units가 켜져 컨테이너가 헤드 대부분을 가리면 F 밖 헤드 끝 조각만 잡혀 기억을 버리고 진짜 헤드압착을 놓쳤다(합성 조각 [593,546,657,572]). 14:32는 넓이비 1.33이라 계속 막힌다.
- 12/21 사용자: 226 15:13:37 yt_passing_under_load(들어 올린 잠긴 컨테이너 밑 F를 헤드가 실제로 지나감)는 정탐, 규칙대로 둔다.
- 옛 자리 유닛 수정(_head_owner)과 다른 경로다. 14:32:55는 배포 전후 똑같이 울렸다.
## Tried and ruled out
- '마지막으로 볼 때 헤드가 움직이고 있었으면 기억 안 씀'은 제안만 하고 고르지 않았다.
## Watch out
- 전체 재생 '변화 0'(탑 4대 1,384, 226 PLC 180, 현장 6건)은 고친 줄을 지난 프레임이 없어서다. 진짜 헤드압착을 안 막는다는 근거는 합성 시험(review/mem_test·mem_test2)이다. 대상 14:32:55는 재생 기간 밖이라 효과는 클립 재현(main 4 → 브랜치 3, 유닛 135 1건만 빠짐, 146 head_unseen 3건은 재현 부작용)으로만 봤다.
- 남은 한계: 다시 보인 헤드가 F에 조금이라도 걸치면 못 막는다. 거리 여유가 작아 YT가 50px 더 나가 서면 다시 울린다. 차선 열을 x 겹침으로 본다(세로 차선).
In the code: multi_event_port.py _YTUnit.check_drop(heads 인자), YTDischargeMonitor.update의 check_drop 호출. 시험 docs/deliverables/226헤드압착0954_20261221/tests/review/{mem_test,mem_test2,scan}.py, tests/replay_scene.py 20261221_143255. 결과 docs/deliverables/226헤드압착0954_20261221/결과_기억헤드1432.md.
