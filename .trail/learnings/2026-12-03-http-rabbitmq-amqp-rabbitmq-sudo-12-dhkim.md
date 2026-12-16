---
title: "관제 서버는 HTTP만 열려 있어 RabbitMQ(AMQP)로 받을 창구가 없고, 단말은 메모리 여유가 있지만 RabbitMQ를 올리려면 sudo가 필요하다(12/03)"
author: Dhkim
date: 2026-12-03
branch: refactoring
cost: { minutes: 9, tokens: 243567 }
id: l-a1956bdc
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/03 확인(실장님이 관제 무손실 전송에 RabbitMQ를 제안해 사용자가 확인 요청): 관제 서버 pctc-web-server(Tailscale 100.66.73.82, 공인 210.182.112.138과 같은 기계)는 80만 열려 있다. 5672(AMQP)·5671(AMQPS)·15672(관리 화면)는 2호기·4호기·개발 PC 어디서 봐도 닫혔거나 시간 초과다. Confluence·Jira에도 RabbitMQ·AMQP·MQTT 언급이 없다. 지금 관제는 REST(multipart)로만 받는다.
- 2호기·4호기: Ubuntu 22.04 x86_64, 8코어, 메모리 13.4GB 중 가용 약 8.2GB, 앱 하나가 2.8~3.2GB, 지난 7일 OOM 없음. 디스크 여유는 2호기 66GB, 4호기 159GB. 메모리만 보면 RabbitMQ를 올릴 여유가 있다.

## Watch out
- 포트가 닫혔다는 것은 지금 관제에 브로커가 없다는 뜻일 뿐이다. 관제가 큐에서 받을지는 관제 운영 쪽이 정한다.
- 단말에 Erlang·RabbitMQ가 없다. docker는 있지만 hudaters가 docker 그룹이 아니라 컨테이너로 띄워도 sudo가 필요하다.
- 2호기 스왑 512MB 중 401MB가 쓰이고 있다(앱 두 개를 같이 돌릴 때 메모리가 빠듯했던 흔적으로 보임). ~/pctc_ppe까지 돌면 앱 하나만큼(약 3GB) 가용이 더 준다.
- 이벤트 영상은 최대 약 15MB(2000kbps x 60초)로 RabbitMQ 4.x 기본 메시지 한도 16MiB에 가깝다.
- 3호기는 12/03 Tailscale이 22시간째 꺼져 있어 확인하지 못했다.

In the code: RECEIVER_DEFAULT_URL(multi_event_port.py L197), video_record.max_kbps 2000(L456). 포트 확인은 단말에서 `timeout 5 bash -c "</dev/tcp/<ip>/5672"`.
