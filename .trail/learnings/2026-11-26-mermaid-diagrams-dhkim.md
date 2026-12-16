---
title: "컨플루언스에 흐름도를 올릴 때는 스페이스에 설치된 Mermaid Diagrams 앱 매크로에 코드를 넣고, 항만 프로젝트 공통 폴더 아래에 둔다"
author: Dhkim
date: 2026-11-26
branch: refactory
cost: { minutes: 12, tokens: 233247 }
id: l-f5619769
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
  - CLAUDE.md
---

## Decided
- 기술연구소 스페이스는 Mermaid를 기본으로 그리지 못한다. 대신 Forge 앱 "Mermaid Diagrams" 매크로를 쓴다. 기존 다이어그램 페이지(YT 헤드압착 다이어그램, 과속탐지 로직 다이어그램 등)도 모두 이 매크로다.
- MCP createConfluenceContent(live_doc, HTML)로 올릴 때는 기존 페이지의 매크로를 그대로 따라 쓴다: data-type="extension", data-extension-type="com.atlassian.ecosystem", data-extension-key와 data-parameters의 extensionId는 앱 키, data-parameters의 guestParams.code에 Mermaid 코드. embeddedMacroContext(원본 페이지 정보)와 localId는 빼도 저장된다.
- 통합 코드(multi_event_port.py)의 현행 흐름도·구성도는 인천·평택 공용이라 "항만 프로젝트 / 공통 / 통합 코드 흐름도·구성도" 폴더(구성도, 플로우차트 하위 폴더)에 둔다. 제목 끝에 "현행(YY.MM.DD)"를 붙인다(사용자 요청 11/26).

## Watch out
- 그림 안에 코드 줄 번호(:NNNN)를 넣지 않는다. 커밋마다 밀려서 금방 틀린다. 함수 이름만 쓴다.
- 저장된 매크로 구조는 API로 확인할 수 있지만, 실제로 그림이 그려지는지는 브라우저에서 열어 봐야 한다(embeddedMacroContext를 뺀 채로 렌더되는지 11/26 기준 사용자 확인 전).
- 본문을 손으로 옮기면 Mermaid 코드에 오타가 날 수 있다. 하나 올린 뒤 getConfluenceContent(html)로 다시 읽어 비교한다.

In the code: 앱 키 336440d6-2d95-4275-833f-6351e86634e3/e5743d37-53d6-4daa-a3a1-acca68790e69/static/mermaid-diagram, data-parameters = {"layout":"extension","guestParams":{"code":...},"forgeEnvironment":"PRODUCTION","extensionId":"ari:cloud:ecosystem::extension/<앱 키>","extensionTitle":"Mermaid Diagrams"}. 폴더 id 140083211(구성도 139788293, 플로우차트 139526165), 상위 "공통" 73302017, 스페이스 id 15564804.
