---
title: "빈 차선 HDS 하차 구역(떠나는 YT 헤드가 안 잡혀 헤드 기억이 다음 작업까지 남음)은 작업이 끝날 때 기억을 지우게, 빈 스프레더 HIGH 동안 YT 통과 헤드압착은 안 세게(bb0ddd4) 고쳐 main 9f0fe04로 12/12 탑 4대에 배포했다"
author: Dhkim
date: 2026-12-11
branch: main
cost: { minutes: 5, tokens: 31650 }
id: l-a90919e3
scope: repo
status: active
replaces: l-6de2df99
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/12 사용자: 4-2(246) HDS 04:38:55·04:45:46 "YT 없는데 위험구역 ... 다시 재발", 헤드압착 04:55:31 "짐을 안든 스프레더 아래서" → 원인 보고 뒤 "머지하고 푸시해서 탑 4대에 배포".
- HDS 원인: 4af972e와 다른 길. 떠나는 YT 헤드가 움직이는 동안 안 잡히면(로그 "헤드 없이 샤시 n px 움직임") 지움 분기를 못 타 기억이 180초 남고, 다음 작업 idle→approach에 빈 차선 하차 구역(DRV_SRC head_seen). 고침 a13b7d2: rise→idle에서 head_mem None·head_gone = t(그 뒤 다시 본 헤드로만 기억). landed→idle·approach→idle은 안 지움.
- 헤드압착 원인: 12/10 bb0ddd4(빈 스프레더 HIGH 동안 YT 통과 안 셈)가 브랜치에만 있었다. 4-2 YT 통과 알람 12/11 36·12/12 39건 모두 HIGH. e38c312로 체리픽.
- main 9f0fe04(--no-ff 병합) GitLab 푸시, 탑 4대 번들 ff·앱 재시작 08:22~08:25, md5 256beeb2, 4대 오류 0(1-2 카메라 215 RTSP 실패는 07:06부터 있던 것, 08:15:49 뒤 프레임 없음, ping 손실 50%).

## Watch out
- 검증은 겹치는 이벤트 클립을 시각 순으로 이어 한 번에 재생해야 한다(클립 하나씩은 기억이 빈 채 시작). 4-2 04:49~04:56: 하차 구역 알람 4→2, YT 통과 3→0. 100개·오늘 클립 하나씩: HDS 같음, 헤드압착 216 6→2, 226 10→0(재생은 영상 방식, 현장 226은 PLC라 해당 없음), 236 1→1, 246 37→8·오늘 81→6.
- 1-2(216)는 → idle이 approach 180·rise 38회라 이 지움이 덜 탄다. 같은 YT가 작업을 또 받는데 헤드가 전혀 안 보이는 경우는 확인 못 함.
- 4-2 approach 중 하차 구역이 들어오며 움직이는 헤드를 따라가 난 알람(DRV 행 2~6·4~8·12~16)이 12/12 5건쯤 남았다(안 고침).

In the code: multi_event_port.py YTGridZones.update 단계 블록(rise→idle 지움), _head_mem(head_gone), YTDischargeMonitor._pass_chassis Fo(HIGH). 도구: docs/deliverables/HDS하차기억_20261212/tools/chain_spy.py·hds_cmp.py·cmp_sum.py, 배포 scratchpad upd_9f0fe04.sh.
