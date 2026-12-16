---
title: "같은 작업 폴더를 다른 세션도 쓰므로, 브랜치 작업은 worktree(D:/항만프로젝트_wt/<이름>)에서 하고 남의 커밋에 섞인 변경은 빈 설명 커밋으로 남긴다"
author: Dhkim
date: 2026-12-10
branch: main
cost: { minutes: 7, tokens: 38397 }
id: l-196c3d98
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/10 다른 세션이 main 작업 폴더에서 커밋(3ff0648)하면서 이 세션의 커밋 전 수정(PLC 격자 위험구역)이 같이 들어가 푸시됐다. 사용자 "커밋 메세지 추가해서 진행" → 푸시된 기록은 고치지 않고 빈 설명 커밋 5b817ad를 main에 올렸다.
- 사용자 "별도 브랜치 만들어서 진행" → 공유 폴더의 브랜치를 바꾸면 다른 세션이 갑자기 그 브랜치에서 일하게 되므로 git worktree add D:/항만프로젝트_wt/yt-plc-grid-log -b exp/yt-plc-grid-log 로 따로 만들었다(로그 개선 6740fbd, 푸시만, 단말 배포 전).

## Watch out
- main 폴더에서 커밋하기 전에 git diff --cached가 비었는지, git status에 내 것이 아닌 수정이 없는지 본다. 커밋 전 수정을 오래 두지 않는다.
- 브랜치 시험은 worktree 경로의 multi_event_port.py를 시험 스크립트 인자로 준다(docs/는 main 폴더에만 있음).

In the code: 없음(작업 방식). 브랜치 exp/yt-plc-grid-log: YTGridZones._log_plc_zone, YTDischargeMonitor._plc_drop rect_name.
