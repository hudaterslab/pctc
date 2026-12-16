---
title: "LXQt 단말에서 화면보호기는 로그인 때 xset·xscreensaver 종료만으로는 꺼지지 않는다: xscreensaver 자동 시작을 숨기고 mode off로 둬야 한다"
author: Dhkim
date: 2026-12-03
branch: refactoring
cost: { minutes: 2, tokens: 65700 }
id: l-530fe247
scope: repo
status: active
src: agent
touches:
  - setup_remote.sh
---

## Decided
12/03 1호기(pctc-gc001, Tailscale 100.108.84.33)에 붙었을 때 setup_remote.sh가 넣은 화면 꺼짐 막기 autostart가 있었는데도 xscreensaver(LXQt 기본)가 돌고 있었고 화면보호기가 실제로 돌았다. xset은 timeout 0, DPMS 꺼짐으로 정상이었다. 원인은 autostart 스크립트의 `xscreensaver-command -exit`가 xscreensaver가 뜨기 전에 실행되는 순서 문제로 보인다(같은 로그인 autostart 안에서 순서가 보장되지 않음).
사용자 요청으로 1호기에는 아래 세 가지를 넣어 껐다(재로그인 뒤에도 유지):
- `~/.config/autostart/lxqt-xscreensaver-autostart.desktop`: 시스템 것을 복사하고 `Hidden=true` 추가(자동 시작 막기)
- `~/.xscreensaver`: `mode: off`, `lock: False`(누가 다시 띄워도 동작 안 함)
- `~/.config/lxqt/lxqt-powermanagement.conf`: `enableIdlenessWatcher=false`

## Watch out
setup_remote.sh 5단계는 여전히 `xscreensaver-command -exit`에만 기대고 있어 다른 호기도 같은 일이 날 수 있다. 원격으로 확인할 때 `ps ... | grep xscreensaver`는 ssh 명령 줄 자체가 걸리니 `pgrep -x xscreensaver`로 본다.

In the code: setup_remote.sh 128~160줄(disable-screen-blanking, autostart)
