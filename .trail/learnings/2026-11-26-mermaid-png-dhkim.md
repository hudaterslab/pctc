---
title: "컨플루언스 흐름도는 Mermaid 앱 매크로와 PNG 첨부를 함께 올리고, 노드 번호는 동그라미 숫자로 쓰며, 올린 본문은 프로그램으로 비교한다"
author: Dhkim
date: 2026-11-26
branch: refactory
cost: { minutes: 1, tokens: 3187 }
id: l-b81c3745
scope: repo
status: active
replaces: l-f5619769
src: agent
touches:
  - multi_event_port.py
---

## Decided
- multi_event_port.py 흐름도는 기술연구소 "항만 프로젝트 / 공통 / 통합 코드 흐름도·구성도"에 Mermaid Diagrams 매크로 + PNG 첨부(접기 상자)로 올린다. 안내 패널은 기준 커밋과 리팩토링 예정만, 단말 미확인 경고는 넣지 않는다(사용자 요청 11/26).
## Tried and ruled out
- 노드 글자 "1. …"로 시작: Mermaid 11이 목록으로 읽어 깨짐. ①② 사용.
- init에 fontFamily 지정: 글자 잘림. clusterBkg, wrappingWidth 360만.
- npx mermaid-cli + Chrome --no-sandbox: 권한 검사에서 막힘. 설치된 Chrome headless 캡처 + Pillow로 대신.
- 본문 한글을 \uXXXX로 손으로 옮기기: 12장 중 5장 오타.
## Watch out
- 올린 뒤 원본과 프로그램으로 비교. 첨부 토큰은 5분, 파일에 남기지 않음. snapshot 낡으면 draft=true로 다시 읽기.
In the code: docs/deliverables/항만코드구조_20261126/confluence/(style.md, pages/*.md), 앱 키 336440d6-.../static/mermaid-diagram.
