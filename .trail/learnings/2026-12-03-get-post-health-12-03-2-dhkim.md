---
title: "관제 통신 확인은 GET이 아니라 앱과 같은 형식의 POST /health로 한다(사용자 지시 12/03). 2호기는 공인 주소에 HTTP가 막혀 Tailscale 관제 주소로 보낸다"
author: Dhkim
date: 2026-12-03
branch: refactoring
cost: { minutes: 1, tokens: 7767 }
id: l-15984034
scope: repo
status: active
replaces: l-67616457
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/03 사용자: "그 겟 말고 post로 다음부터 하자". 단말에서 관제에 닿는지 볼 때는 <base>/health에 앱과 같은 형식으로 POST하고, 응답 JSON의 httpStatus 200·success true로 판단한다. craneId는 그 단말의 crane_id를 쓴다(없는 크레인 번호를 지어내지 않는다). GET(404·405)은 포트가 열렸다는 것만 보여 준다.
- 12/03 13:58 확인: 2호기(gc-002)에서 210.182.112.138로 ping은 된다(약 65ms). TCP 80·443은 연결이 안 되고, eno2·enp3s0 어느 쪽으로도 HTTP가 시간 초과다. 다른 바깥 HTTP(1.1.1.1)는 된다. 관제 서버 쪽 방화벽(허용 주소 목록)에서 막는 것으로 추정한다(서버 설정은 확인 못 함).
- 2호기가 바깥으로 나가는 주소는 211.36.154.171이다(eno2 → 192.168.50.1, 이동통신망 경로로 보임). 개발 PC(사무실, 112.217.187.130)에서는 공인 주소가 응답한다.
- 2호기 앱 두 개(~/pctc, ~/pctc_ppe)는 Tailscale 주소 http://100.66.73.82/pctc/receiver/api/v1/cctv(pctc-web-server)를 쓰고, 헬스체크와 ROI 사진 전송이 성공한다(13:57).

## Tried and ruled out
- GET으로 통신 확인(12/03 처음 방식): 사용자가 POST로 바꾸라고 했다.

## Watch out
- 코드 기본값 RECEIVER_DEFAULT_URL이 공인 주소 210.182.112.138이다. 크레인 망만 있는 단말에서 마법사 기본값 그대로 설치하면 관제로 보내지 못한다. 2호기처럼 system_config.json receiver.base_url을 Tailscale 주소로 둔다.
- 공인 주소를 쓰려면 관제 서버에서 단말이 나가는 주소를 허용해야 한다. 이동통신 회선이면 그 주소가 바뀔 수 있다.
- 3·4호기는 확인 못 했다(12/03 Tailscale에서 gc-003은 21시간, gc-004는 2일째 꺼져 있음).
- POST가 실패할 때만 ping·TCP 연결(`timeout 6 bash -c "</dev/tcp/<ip>/80"`)·`ip route get`으로 어디서 막히는지 더 본다.

In the code: multi_event_port.py HealthCheckDaemon._run이 만드는 form 필드(craneId, reportedAt, cpuUsage, memoryUsage, temperature, softwareVersion, isRoiSetupRequired, eventStatus)를 post_health가 requests.post(data=...)로 보낸다. 주소는 receiver_url("health_check") = base_url + "/health". RECEIVER_DEFAULT_URL(L197).
