---
title: x11vnc의 -listen은 IPv4만 묶어서 setup_remote.sh로 켠 VNC 5900은 IPv6 모든 인터페이스에도 열린다. hjit-server는 사용자 결정으로 그대로 둠
author: Dhkim
date: 2026-12-15
branch: main
cost: { minutes: 29, tokens: 374946 }
id: l-b4f7d6b3
scope: repo
status: active
src: agent
touches:
  - setup_remote.sh
---

## Decided
- 12/15 HJIT 관제 서버(hjit-server, Tailscale 100.105.106.40, OS 이름 hudaters-minipcpn42, Lubuntu 22.04 + SDDM, 계정 hudaters)에 VNC를 켰다. setup_remote.sh 6~7단계(remote-x11vnc 서비스)만 옮겼다. 자동 로그인·1920x1080은 이미 되어 있었고, 관제 서버(postgres·nginx·docker·go2rtc·hjit-host-monitor)라 재부팅·xrdp·절전 단계는 뺐다.
- IPv6로 열린 5900을 -noipv6로 막을지 물었더니 사용자가 "그대로 둬"라고 했다(12/15).

## Watch out
- x11vnc는 `-listen <Tailscale IPv4>`를 줘도 IPv6 와일드카드(`[::]:5900`)를 따로 연다. hjit-server에서 사내망 IPv4(172.16.41.46:5900)는 거부되고, enp3s0 링크 로컬 IPv6로는 접속됐다. ufw는 꺼져 있다. 같은 래퍼를 쓰는 PCTC 단말 8대도 같을 것이다(확인 안 함). 막으려면 래퍼 exec 줄에 `-noipv6`를 넣는다.
- Windows에서 실행 중인 .cmd 파일을 고치면 cmd가 바이트 위치로 다시 읽어 엉뚱한 줄을 실행한다. 새 이름으로 만든다. sshd는 2분 안에 비밀번호를 안 넣으면 끊으므로 .cmd에 Enter 대기를 둔다.

In the code: setup_remote.sh 7단계 `/usr/local/sbin/remote-x11vnc.sh`의 `exec /usr/bin/x11vnc ... -listen "${LISTEN:-0.0.0.0}"`.
