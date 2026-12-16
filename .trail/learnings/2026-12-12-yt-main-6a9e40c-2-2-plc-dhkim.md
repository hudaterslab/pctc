---
title: "탑 헤드압착 오탐(떠 있는 스프레더 아래를 지나가는 YT)은 선 헤드만·실제로 내려올 때만 세게 고쳐 main 6a9e40c로, 2-2 PLC 하차 구역 오래된 위쪽 헤드는 본 지 10초 안인 유닛만 쓰게 고쳐 main 2109014로 12/12 배포했다"
author: Dhkim
date: 2026-12-12
branch: main
cost: { minutes: 2, tokens: 12492 }
id: l-2ad93d46
scope: repo
status: active
replaces: l-a99282c7
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/12 감시 중 사용자 "이거 지금 오탐인거같은데"(3-2 14:22~14:24 헤드압착) → "둘 다 고침": 짐 아래 헤드는 같은 자리(IoU 0.5)에 vision_head_stand_sec 0.5초 넘게 선 헤드만, 영상 방식 YT 통과는 최근 4초 최고 s보다 pass_chassis_desc_drop 0.08 넘게 낮을 때만. "승인" → main 6a9e40c, 탑 4대 15:41~15:44 재시작.
- 2-2(PLC) 하차 구역: 유닛이 들어올 때 화면 맨 위에서 잠깐 잡은 헤드를 28~308초 기억해 위쪽 하차 구역 오탐(12/12 11건 중 9건). 사용자 "최근발생한거 처리해줘" → plc_driver_head_sec 10초, main 2109014. 2-2만 20:16 재시작, 1-2·3-2·4-2는 코드만 ff(영상 방식이라 영향 없음, 돌고 있는 앱은 6a9e40c).

## Watch out
- 헤드압착 원인 모양: 스프레더가 s 1.22~1.45에 떠 있고(상태 이름은 EMPTY_DOWN·DISCHARGE_DOWN으로 남기도 함) 그 아래로 YT가 지나가면 유지 0.3초라 지나가는 헤드로 울렸다. 12/11 시험1(떠 있는 짐 아래 선 헤드)은 알람이 나야 해서 '떠 있으면 안 셈'은 안 된다.
- 재생(클립 하나씩, 고치기 전→후): 헤드압착 3-2 21→2, 1-2 5→2·100개 2→1, 4-2 6→0·100개 8→2, HDS 4대 같음, 12/11 시험3 16:05 그대로. pass_high_test P03 기대값을 "알람 없음"으로 바꿈(12/10과 반대). 배포 뒤 16:44까지 헤드압착 0(3-2 다가옴 46·4-2 착지 18).
- PLC 경로는 재생 도구가 PLC 값을 안 넣어 앱 재생 못 함, 판정 기록 유닛으로만 셈: 10초면 PLC 위험구역 켬 프레임 10.9%에서 하차 구역이 꺼짐(헤드 가려진 실제 YT인지 남은 유닛뿐인지 못 가름).
- 안 고친 것: 짐 든 스프레더가 트롤리로 옆으로 지나가며 선 헤드 위를 지날 때(3-2 11:45·14:14). 4-2는 착지 동안 같은 자리 작업자가 30초마다 되풀이해 울림(같은 사람 되풀이).
- 카메라 끊김(코드 무관): 1-2 215 07:06~08:15, 2-2 226 19:14~19:54.

In the code: multi_event_port.py VisionCraneState._drop(vision_head_stand_sec·s_hist·desc), YTDischargeMonitor._pass_chassis(hover), update의 PLC heads(plc_driver_head_sec). 도구 docs/deliverables/HDS하차기억_20261212/tools/(chain_spy.py·hds_cmp.py·cmp_sum.py·plc_drv.py), 감시 탑 ~/yt_watch.sh.
