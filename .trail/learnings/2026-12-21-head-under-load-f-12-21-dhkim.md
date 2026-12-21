---
title: "헤드가 보일 때의 헤드압착(head_under_load)에서 들어오며 끊긴 헤드의 옛 자리 기억은, 바로 옆 같은 차선 열에 F 밖 헤드가 보이면 버린다(옛 자리 유닛 문제와 다른 경로, 12/21 사용자)"
author: Dhkim
date: 2026-12-21
branch: fix/head-mem-moved
id: l-35e4296d
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/21 사용자: 226 14:32:55 오탐(head_under_load, source remembered)은 첫 안으로 막는다. 기억 헤드를 쓸 때, 지금 보이는 헤드가 같은 차선 열(가로 겹침이 좁은 쪽 폭의 50% 이상)에 있고, 기억 헤드와 가운데 거리가 헤드 길이 2배 안이며, F와 안 겹치면 기억을 버린다.
- 옛 자리 유닛(head_unseen_overhang, _head_owner) 수정과 다른 경로다. 그 수정은 헤드를 못 본 유닛만 다뤄 이 건은 배포 전후 똑같이 울렸다.
- 경과: 위에서 들어오던 YT 524 헤드가 F 아래 끝 [593,495,657,570]에서 14:32:46 검출이 끊기고, 14:32:50부터 같은 헤드가 새 트랙으로 F 밖 [610,608,695,684]에 멈춰 있었다. 새 트랙은 유닛 135(가상 샤시) 헤드로 붙지 않았다. 14:32:53 F가 열리자 9초 전 마지막 자리(head_memory_sec 10 안)를 기억으로 써서 ioa 0.95로 울렸다.
## Tried and ruled out
- '마지막으로 볼 때 헤드가 움직이고 있었으면 기억 안 씀'은 제안만 하고 고르지 않았다. 첫 안이 범위가 좁다.
## Watch out
- 거리 조건(헤드 길이 2배)이 없으면 같은 차선 앞에 선 다른 YT의 헤드가 F 밖에 보일 때 진짜로 가려진 헤드 기억까지 지운다. 앞 YT 헤드는 YT 한 대 길이만큼 떨어져 있어 걸리지 않는다.
- 차선 열을 x 겹침으로 본다(세로 차선 카메라). 가로 차선이면 y로 바꿔야 한다.
- 같은 날 15:13:37 226 yt_passing_under_load는 다른 꼴이다: YT 551이 들어오며 들어 올린 컨테이너(H 1337) 밑 F를 실제로 지나감. 226헤드위치 분류의 R0(규칙대로)와 같다.
In the code: multi_event_port.py _YTUnit.check_drop(heads 인자), YTDischargeMonitor.update의 check_drop 호출에 heads 전달. 재현 docs/deliverables/226헤드압착0954_20261221/tests/replay_scene.py 20261221_143255(유닛 135,137 넣음), 자료 ~/data/pctc/20261221_226헤드압착1432/.
