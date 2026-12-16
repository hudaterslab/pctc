---
title: "빈 차선 HDS 하차 구역은 떠나는 YT 헤드가 안 잡혀 헤드 기억이 다음 작업까지 남는 길로도 생기고, 작업이 끝날 때(스프레더가 올라가 떠남) 기억을 지우게 고쳤다. 빈 스프레더 HIGH YT 통과 고침 bb0ddd4는 main에 안 들어가 있었다(12/12 브랜치)"
author: Dhkim
date: 2026-12-11
branch: main
cost: { minutes: 16, tokens: 291481 }
id: l-6de2df99
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/12 사용자: 4-2(246) 관제 HDS 04:38:55·04:45:46 "YT 없는데 위험구역 동작 버그를 고친 커밋이 있는데 다시 재발", 헤드압착 04:55:31 "짐을 안든 스프레더 아래서 YT헤드 압착 발생".
- HDS 원인: 4af972e(지운 기억 되살아남)와 다른 길. 떠나는 YT 헤드가 움직이는 동안 검출이 안 되면(로그 "헤드 없이 샤시 118px 움직임") 지움 분기(움직이던 헤드가 앞쪽 화면 끝에서 사라짐)를 못 타 기억이 180초 남고, 다음 작업 idle→approach(HIGH, 근거 guess)에 HDS가 켜지자마자 빈 차선에 하차 구역(DRV_SRC head_seen, 알람은 approach 1초 뒤). 관제 infer.jsonl에서 두 알람 모두 head_seen 확인.
- 고침(fix/yt-1212-hds-cycle a13b7d2): rise→idle(작업 끝)에서 head_mem None, head_gone = t. 그 뒤 다시 본 헤드로만 새로 기억. landed→idle·approach→idle에서는 안 지움(작업 중 스프레더를 잠깐 놓친 경우).
- 헤드압착 원인: exp/yt-pass-not-high bb0ddd4(빈 스프레더 HIGH 동안 YT 통과 안 셈, 12/10 다른 세션)가 테스트 브랜치로만 남아 main에 없었다. 4-2 YT 통과 알람 12/11 36건·12/12 39건 모두 vision_state HIGH. 같은 브랜치에 체리픽(e38c312).

## Watch out
- 검증은 겹치는 이벤트 클립을 시각 순으로 이어 한 번에 재생해야 한다(클립 하나씩 재생은 기억이 빈 채 시작해 작업 사이클을 넘는 기억 문제가 안 보인다). 4-2 04:49~04:56 이어 재생: 하차 구역 알람 main 4 → fix 2(04:53:01·04:53:39 빈 차선 head_seen 빠짐), YT 통과 3 → 0.
- 3-2(236) 오늘 landed 중 head_seen 알람 4건은 같은 YT 헤드(클립 하나 재생에서도 같음) → 고쳐도 그대로.
- 100개 클립·오늘 클립 하나씩 재생: HDS 알람 4대 모두 main = fix. 헤드압착 216 6→2, 226 10→0(재생은 영상 방식, 현장 226은 PLC라 이 고침 해당 없음), 236 1→1, 246 37→8, 246 오늘 81→6.
- 1-2(216)는 → idle이 approach 180회·rise 38회라 이 지움이 덜 탄다(오늘 216 하차 구역 알람 0).
- 확인 못 함: 같은 YT가 작업을 한 번 더 받는데 그 사이 헤드가 전혀 안 보이면 하차 구역이 안 생긴다(기록에 없음).
- 4-2 approach 중 하차 구역이 들어오며 움직이는 헤드를 따라가는 알람(DRV 행 2~6·4~8·12~16)도 오늘 5건쯤 있다(drop driver_heads = 지금 보이는 헤드). 안 고쳤다.

In the code: multi_event_port.py YTGridZones.update 단계 블록(rise→idle 지움), _head_mem(head_gone), YTDischargeMonitor._pass_chassis Fo(HIGH). 도구: docs/deliverables/HDS하차기억_20261212/tools/chain_spy.py(클립 이어 재생), hds_cmp.py, cmp_sum.py. 단말 결과 ~/hds_cmp/r1212_*.jsonl, 4-2 ~/hds_cmp/chain_0449.txt.
