---
title: "2호기 언더 콘 NG 출발 판정 값(carry_min_conf 0.6, depart_sec 0.7, line_up_max_frac 0.03)은 12/15 사용자가 단말에서 직접 맞춘 것이라 배포 때 되돌리지 않는다"
author: Dhkim
date: 2026-12-15
branch: main
cost: { minutes: 65, tokens: 340827 }
id: l-009bb1dc
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
  - docs/deliverables/오탐점검_20261215/yt/findings.md
---

## Decided
- 12/15 14:12·14:17에 2호기 언더 system_config.json의 event_config.cone_ng.logic이 바뀌었다(백업 이름 bak_20261215_align, bak_20261215_shortmove). 사용자가 "녹화 데이터 전송 내가 해둔 거"라고 확인했고, 설정 변경도 직접 한 것이며 그 값 그대로 90715cc로 다시 켜도 된다고 정했다.
- 아침 값과 비교하면 carry_min_conf만 0.2 → 0.6(코드 기본값과 같음)으로 바뀌었다. depart_sec 0.7, line_up_max_frac 0.03은 아침 값 그대로다(코드 기본값 2.0, 0.08보다 출발을 빨리·작은 움직임에서 잡음).

## Tried and ruled out
- 배포 에이전트가 고친 설정을 모른 채 다시 켜지 않고 멈춰서 물어봤다. 선택지: 지금 다시 켜기(골랐음), 그 작업이 끝날 때까지 기다리기, 2호기 언더만 건너뛰기.

## Watch out
- 단말 설정은 앱이 켜질 때만 읽는다. 다른 세션이 설정을 고치는 중에 배포로 앱을 다시 켜면 고치던 중간 값이 켜진다(14:12:47 재시작 앱은 depart_sec·line_up_max_frac이 잠깐 빠진 파일을 읽어 기본값 2.0·0.08로 돌았다). 배포 전에 system_config.json.bak_* 새 파일과 수정 시각을 먼저 본다.
- line_up_max_frac 0.03은 1920 화면 58px라 코드 주석의 크레인 밑 자리 맞춤 이동(30~90px)도 출발로 볼 수 있다. 2호기 언더 콘 NG가 늘면 이 값부터 본다.
- 같은 시각 사용자가 2호기 언더에서 12/08 이전 연속 녹화를 192.168.50.106 T9로 rsync(--delete)하고 있었다(~/claude_tmp/t9_*). 사용자 작업이니 건드리지 않는다.

In the code:
- cone_ng logic 기본값: multi_event_port.py ~4722 depart_sec·line_up_max_frac, ~4742 carry_min_conf. 출발 판정 ~4891, 같이 나간 콘 판정 ~4981.
