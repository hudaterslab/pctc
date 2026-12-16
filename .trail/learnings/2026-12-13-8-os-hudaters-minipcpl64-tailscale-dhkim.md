---
title: "현장 8대 단말 OS 이름은 모두 hudaters-minipcpl64라 단말을 구별하려면 Tailscale 이름을 써야 하고, 화면용 원본 프레임 조건은 콘 카메라 녹화 그림까지 바꾼다"
author: Dhkim
date: 2026-12-13
branch: main
cost: { minutes: 32, tokens: 279657 }
id: l-3a0c13f1
scope: repo
status: active
src: agent
touches:
  - docs/deliverables/웹화면_20261213/tests/web_view_test.py
  - multi_event_port.py
---

## Decided
- 12/13 웹 화면(feat/web-view): 단말 웹 화면 위 "N호기 탑/언더"는 OS 이름이 아니라 `tailscale status --json`의 Self.DNSName 첫 마디(pctc-3-top 등)에서 읽는다. 맞지 않으면 system_config crane_id("3"·"4")로 호기만 쓴다.

## Watch out
- 12/13 8대 확인: `hostname`은 8대 모두 hudaters-minipcpl64다. Tailscale Self.HostName도 옛 이름(pctc-gc003-2)이거나 hudaters-minipcpl64라 쓸 수 없다. DNSName만 12/11 새 이름(pctc-N-top/under)이다. sudo 없이 읽힌다.
- 메인 루프가 워커에 원본 프레임(source_fr)을 넘기는 조건(예전 `is_gui_mode or 안전모·조끼`)은 화면만이 아니라 콘 카메라 녹화 그림도 정한다. 원본이 있으면 콘 카메라는 1280폭 원본에 그린 뒤 녹화 크기로 줄이고, 없으면 추론 프레임(640)에 바로 그린다. 판정은 안전모·조끼 카메라만 원본을 쓰고 이들은 늘 받으므로 판정에는 영향이 없다. 지금 8대는 GUI(:0)라 늘 넘긴다. 화면 없이 돌리면(gui.display "") 콘 녹화 그림이 바뀌고, 이 조건을 "보는 사람 있을 때"로 묶으면 녹화 도중 그림 배율이 바뀐다.
- 8088 포트는 12/13 8대 모두 비어 있었다(쓰는 포트: 22 53 631 5900 24000 등, 4-under만 3350 3389 8554 8892 더 있음).

In the code: multi_event_port.py main() 워커 frame_buffer.put의 source_fr 조건, WebView._serve(tailscale·git rev-parse), WebView.identity.
