---
title: "현장 스피커가 SIP 486 Busy로 방송을 거절하면 앞선 방송 통화가 안 끊긴 것이고, 원격으로는 못 끊어 스피커를 재부팅해야 한다"
author: Dhkim
date: 2026-12-08
branch: main
cost: { minutes: 15, tokens: 409177 }
id: l-01dde948
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
  - docs/deliverables/스피커통화끊기_20261208/tests/site_sound_hangup_test.py
---

## Decided
- 12/08 3호기 언더: 16:07:29 조끼 방송 중에 누군가 단말 화면에서 켠 GUI 앱을 16:07:34에 닫아, 방송 스레드가 BYE를 못 보내고 사라졌다. 육측 스피커 239가 그 통화를 붙잡아 16:08:41·16:09:30 방송을 SIP 486 Busy Here로 거절했고, 16:18에도 그대로였다(19:47에는 풀려 있었음, 누가 재부팅했는지 시간이 지나 풀렸는지는 모름).
- 2cf4cc6에서 앱이 정상 종료(GUI 닫기·Ctrl-C·SIGINT, atexit graceful_shutdown)할 때 통화 중인 방송부터 BYE로 끊게 했고, 12/08 19:46 모든 단말(언더 4대·탑 4대)에 올려 다시 켰다(GitLab 192.168.1.173이 꺼져 푸시는 못 함).

## Tried and ruled out
- 원격으로 걸린 통화 끊기: BYE는 그 통화의 Call-ID·태그가 있어야 하는데 앱과 함께 사라졌고 로그에도 없다. Priority: emergency로 새로 걸어 끼어들기도 486으로 거절됐다. 단말에 sudo가 없어 패킷을 잡아 볼 수도 없다. 스피커 설정 페이지(SPA-H200, http://스피커주소)는 로그인이 필요하다.

## Watch out
- 탑 단말 손으로 켠 앱은 SIGTERM으로 끄는데, SIGTERM·SIGKILL·전원 끊김은 graceful_shutdown을 거치지 않아 여전히 못 끊는다. 앱을 다시 켤 때는 방송 시간(06~18시) 밖이거나 방송 중이 아닐 때(ffmpeg rtp 프로세스 없음) 한다.
- 걸렸는지 확인: scratchpad sip_busy_probe.py(INVITE를 보내 486이면 걸림, 200 OK면 음성 없이 바로 BYE). 소리 없는 OPTIONS는 걸려 있어도 200 OK라 확인이 안 된다.

In the code: multi_event_port.py SITE_SOUND_ACTIVE(통화 끊기 함수), site_sound_call finally에서 뺌, graceful_shutdown 맨 앞에서 BYE. 시험 docs/deliverables/스피커통화끊기_20261208/tests/site_sound_hangup_test.py(가짜 SIP 스피커, 2/2 통과).
