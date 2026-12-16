---
title: "YT 위험구역(HDS) 바닥 표시 오탐은 제자리 빼기가 그 자리를 다시 세는 동안 난다(10분 못 봐서 잊었거나 몇 px 밀려 다시 셈, 두 경우를 다 막아야 함)"
author: Dhkim
date: 2026-12-07
branch: main
cost: { minutes: 5, tokens: 30165 }
id: l-e2a07d3a
scope: repo
status: active
replaces: l-0c23259c
src: agent
touches:
  - docs/deliverables/정오미탐감시/findings.md
---

## Decided
- 12/07 4호기 탑 246 HDS 11건 판독(이벤트 사진·.infer.jsonl): 9건은 실제 사람, 2건(14:28:30 점수 0.38, 14:49:01 0.61)은 바닥에 칠한 글자 모양 표시(상자 약 13x8px, 자리 (171,77)~(171,80))를 PERSON으로 본 오탐.
- 제자리 빼기(_StaticSpots, static_person_sec 180·still_px 1.5·GAP 60·FORGET 600)는 같은 자리를 14:12·14:57·16:13에 "물체로 보고 뺌"으로 처리했다. 오탐 두 건은 그 사이 다시 세는 동안 났다.
- 이벤트 영상 기록으로 본 것: 14:17:34~14:18:08에 같은 상자 [165,73,178,82]로 잡혔고 14:28:18에 같은 상자로 다시 잡혀 12초 뒤 알람(그 사이 기록 없음, 10분 못 봐서 잊은 것과 맞음). 14:38:31~14:39:31에는 안 잡혔고, 14:49 알람 때는 상자가 3px 아래([165,76,178,85])였으며 14:57 로그로 보면 약 14:48:00부터 다시 셈. 14:49 건은 잊어서인지 3px 밀려서인지 가를 수 없다.

## Tried and ruled out
- PERSON 점수 기준 올리기: 0.5로 올려도 14:49(0.61)는 남고 실제 사람 알람 2건(0.31, 우산 쓴 사람 0.40)이 빠진다.

## Watch out
- 고칠 후보(사용자 결정 전, 단말 설정 안 바꿈): 물체로 본 자리를 더 오래(30~60분) 기억하고 새 검출이 그 자리와 크게 겹치면 바로 물체로 보기 + 이미 물체로 본 자리는 움직임 허용을 넓히기(예 4px). 두 원인을 가르지 못해 둘 다 넣어야 한다. 크레인이 갠트리로 크게 움직이면 바닥 표시도 화면에서 자리를 바꾸므로 화면 좌표 기억은 크레인이 서 있는 동안만 맞는다(해측 볼라드와 같은 한계).
- 이 판독은 246이 세로(90도 회전) 화면일 때(16:40 전) 이벤트다. 가로로 바꾼 뒤에는 자리가 다르다.
- 이벤트 앞뒤 1분 .infer.jsonl만 있어 고친 규칙을 길게 다시 돌려 볼 수 없다(YT는 앱 쪽 연속 추론 기록이 필요).

In the code: YTZonePersonDetector.process(제자리 빼기 static.match), _StaticSpots(BUCKET 10·NEAR 12·GAP 60·FORGET 600), SYS_CFG yt_zone_person static_person_sec 180·static_person_px 1.5·person_hold_sec 3. 판독: docs/deliverables/YT감시/labels_claude.csv(ppe_watch.py --yt).
