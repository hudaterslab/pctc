---
title: "2호기 단말 저장소는 GitHub를 원격으로 쓰고 인증이 없어서, 코드는 개발 PC에서 SSH로 단말 저장소에 넣고 GitHub 푸시는 사람이 한다"
author: Dhkim
date: 2026-11-26
branch: refactory
cost: { minutes: 6, tokens: 55697 }
id: l-4042bea5
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- gc-002의 `~/pctc` 원격(origin)은 GitHub(`https://github.com/hudaterslab/pctc`)다. 개발 PC의 원격은 사내 GitLab(192.168.1.173)이다. 두 곳 모두 main이 cf61f4c로 같다.
- gc-002에는 git 인증 정보가 없다(credential helper·.git-credentials·gh 없음). 그래서 사람이 대신 입력하지 않으면 단말에서 `git push`를 할 수 없다(`could not read Username`). 11/26에는 이렇게 했다. 개발 PC에서 `git push hudaters@100.115.95.31:pctc refactory:refs/remotes/devpc/refactory`로 넣고, 단말에서 `git merge --ff-only devpc/refactory`로 받았다. 단말에서 체크아웃한 브랜치에는 바로 push할 수 없어서 이 방식을 썼다. GitHub 푸시는 사용자가 단말에서 직접 한다.

## Watch out
- 사용자가 터미널에서 `--gui`를 띄워 둔 동안 서비스(cctv_port)는 NPU 메모리 부족(`Ran out of NPU memory`, ABRT)으로 1~2분마다 다시 켜지기를 반복한다(11/26 오후 39번). 이때 실제로 판정하는 것은 GUI 실행본이고, 그 실행본은 켰을 때의 코드로 돈다. 코드를 올린 뒤에는 GUI를 다시 켜야 반영된다. 서비스에 SIGINT를 보내도 GUI는 그대로다.
- Windows 작업 폴더의 파일은 CRLF로 체크아웃돼 있다(git 저장분은 LF). Git Bash의 `grep -c $'\r'`은 0을 보여 준다. 줄끝은 `git show HEAD:파일 | md5sum`으로 비교한다.

In the code:
- 단말 반영 확인: `git show HEAD:multi_event_port.py | md5sum`과 작업 파일 md5를 비교한다. 서비스 재시작은 `kill -INT $(systemctl show cctv_port -p MainPID --value)`(Restart=always, 15초 뒤). 이전 버전 백업은 `multi_event_port.py.bak_1126_roi`, `cameras.json.bak_1126_roi`이고, 되돌리기는 `git checkout main`이다.
