---
title: "Confluence 흐름도·구성도는 원고(md)에서 도구로 HTML을 만들어 올리고, 올린 뒤 다시 읽어 프로그램으로 비교해야 한글 오타를 잡는다"
author: Dhkim
date: 2026-12-03
branch: refactoring
cost: { minutes: 39, tokens: 571054 }
id: l-09ee2e08
scope: repo
status: active
src: agent
touches:
  - docs/deliverables/항만코드구조_20261202/confluence/out/cone.live.md
  - docs/deliverables/항만코드구조_20261202/confluence/out/cone.live_codes.py
  - docs/deliverables/항만코드구조_20261202/confluence/out/no_helmet.live.md
  - docs/deliverables/항만코드구조_20261202/confluence/out/no_helmet.live_codes.py
---

## Decided
- 12/03 PCTC 전용 정리 뒤 통합 코드 흐름도·구성도 15쪽을 갱신했다(10쪽 고쳐 쓰기, 3쪽 새로: 안전모 146472981·안전조끼 146833409·작업중 트럭출발 146702343, 과속·Backreach는 제목과 안내 패널만 "(HJIT 전용)"). 기준 커밋 refactoring f946c05.
- 순서: 원고 pages/<slug>.md → `tools/build.py check`(금지어·코드 이름·그림 규칙) → `render`(Chrome headless PNG, Mermaid 문법 오류 검출) → PNG 첨부(createConfluenceAttachment가 주는 mediaToken으로 curl, 같은 페이지 여러 파일에 토큰 재사용 가능, 5분) → `out/<slug>.media.json`에 fileId → `build.py html` → draft=true로 snapshotToken 다시 받아 updateConfluenceContent → html로 다시 읽어 `out/<slug>.live.html` 저장 후 `build.py compare`.

## Watch out
- 본문 한글을 \u 코드로 바꿔 보내면 오타가 난다: 12/03에도 15쪽 중 2쪽(클래스 구성도 3곳, 작업중 트럭출발 5곳)에서 났고 compare로 잡아 다시 올렸다. 올린 뒤 비교를 건너뛰지 않는다.
- PNG를 첨부하면 페이지 snapshot이 낡아 snapshot_stale이 난다. 첨부 뒤 getConfluenceContent(draft=true)로 토큰을 다시 받는다.
- 새 live doc은 빈 본문으로 먼저 만들어야 첨부할 contentId가 생긴다(data-collection=contentId-<id>).
- markdown으로 다시 읽으면 그림 코드가 빠지고 `~`·`_`가 이스케이프된다. 그림까지 비교하려면 html로 읽는다.

In the code: docs/deliverables/항만코드구조_20261202/confluence/(style.md, facts_site.md, tools/build.py, pages/, png/, out/). docs/는 git 미추적.
