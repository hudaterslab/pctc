---
title: "LXQt 단말에서 화면보호기는 로그인 때 xset·xscreensaver 종료만으로는 꺼지지 않는다: xscreensaver 자동 시작을 숨기고 mode off로 둬야 한다"
author: Dhkim
date: 2026-12-03
branch: refactoring
cost: { minutes: 7, tokens: 31100 }
id: l-91cc1445
scope: repo
status: active
replaces: l-530fe247
src: agent
touches:
  - setup_remote.sh
---

## Decided
12/03 1호기(pctc-gc001, Tailscale 100.108.84.33)에 setup_remote.sh가 넣은 화면 꺼짐 막기 autostart가 있었는데도 xscreensaver(LXQt 기본)가 돌아 화면보호기가 실제로 돌았다. xset은 timeout 0, DPMS 꺼짐으로 정상이었다. 원인은 autostart 스크립트의 `xscreensaver-command -exit`가 xscreensaver가 뜨기 전에 실행되는 순서 문제로 보인다(같은 로그인 autostart 안에서 순서가 보장되지 않음).
그래서 세 가지로 막는다(재로그인 뒤에도 유지): xscreensaver 자동 시작을 사용자 autostart에서 Hidden=true로 숨김, ~/.xscreensaver를 mode off·lock False로, LXQt 유휴 감시(enableIdlenessWatcher) 끔. 1호기에는 직접 넣었고 setup_remote.sh 5단계에도 넣었다(12/03 커밋 4ec09e8).

## Watch out
이미 설치를 마친 2~4호기에는 자동으로 들어가지 않는다. 스크립트를 다시 돌리거나 같은 세 가지를 직접 넣어야 한다. 원격으로 확인할 때 `ps ... | grep xscreensaver`는 ssh 명령 줄 자체가 걸리니 `pgrep -x xscreensaver`로 본다.

In the code: setup_remote.sh 5단계(disable-screen-blanking 아래 xscreensaver 블록). 단말 파일: ~/.config/autostart/lxqt-xscreensaver-autostart.desktop, ~/.xscreensaver, ~/.config/lxqt/lxqt-powermanagement.conf
