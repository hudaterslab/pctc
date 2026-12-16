---
title: "컨플루언스 문서에는 단말 주소를 Tailscale이 아닌 내부 IP로 적고, 내부 주소를 모르는 HJIT 관제는 주소를 빼고 확인 필요로 둔다"
author: Dhkim
date: 2026-11-30
branch: fix_receiver_seaside
cost: { minutes: 15, tokens: 932687 }
id: l-43ea8bfb
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/01 사용자 요청: 통합 코드 흐름도·구성도 폴더 문서에서 Tailscale IP를 지우고 내부 IP로 적는다. gc-002 192.168.1.32, gc-004 192.168.1.34(각 크레인 망 enp3s0, 12/01 단말에서 확인), .13 192.168.1.13. 폴더 12개 중 Tailscale IP가 있던 문서는 현장 구성도 하나였다.
- HJIT 관제(코드 기본값 100.105.106.40, Tailscale 대역)는 내부 주소를 확인할 수 없어(.13 단말에 개발 PC 키로 접속 불가) 주소를 빼고 "내부 주소 확인 필요"로 적었다(사용자 선택).
- 2호기 CPS 알람 서버는 192.168.1.3:4010으로 고쳤다(11/30 확인, 지팬스 회신: 모든 QC 같음). 예전 문서 값 192.168.50.100:4010은 틀린 값이다.

## Tried and ruled out
- HJIT 관제 주소를 코드 값이라 그대로 두기: 사용자가 Tailscale 주소를 문서에 남기지 않는 쪽을 골랐다.

## Watch out
- 그림은 Mermaid 매크로와 접기 상자 PNG 두 벌이라 둘 다 고쳐야 한다. PNG를 같은 파일 이름으로 다시 올리면 라이브 문서의 미디어 노드가 새 버전을 자동으로 가리킨다. 그래서 그 노드까지 replaceNode로 다시 넣으면 snapshot 충돌이 난다. 다시 읽은 뒤 나머지 노드만 고친다.
- 로컬 원고 01_설계문서.md에는 아직 Tailscale IP가 있다(컨플루언스에는 안 올라감). 프로젝트 CLAUDE.md의 2호기 CPS 주소도 옛 값이다.

In the code: 원고 docs/deliverables/항만코드구조_20261126/confluence/pages/site.md(같게 맞춤), 페이지 139788330. PNG는 이전 세션 scratchpad render/render_png.py(Chrome headless)로 그렸다. multi_event_port.py RECEIVER_SITES의 HJIT 주소는 그대로다.
