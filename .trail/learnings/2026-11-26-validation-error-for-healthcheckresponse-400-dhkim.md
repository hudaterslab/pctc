---
title: "관제 헬스체크가 'validation error for HealthCheckResponse'로 400을 주면 단말 요청이 아니라 관제 서버가 자기 응답을 못 만든 것이다"
author: Dhkim
date: 2026-11-26
branch: refactory
cost: { minutes: 3, tokens: 170118 }
id: l-1824c988
scope: repo
status: active
src: agent
touches:
  - "multi_event_port.py#HealthCheckDaemon"
---

## Decided
- PCTC 관제의 헬스체크 400 응답에 `1 validation error for HealthCheckResponse`가 오면 서버 문제로 본다. HealthCheckResponse는 서버가 단말에 돌려주는 응답 형식이다(roiSettings·activeSettings·activeStreaming). 서버에 저장된 그 크레인의 ROI·이벤트 설정 값 중 하나가 이 형식에 맞지 않아 응답을 만들다 실패한 것이다. 단말이 보낸 요청이 틀렸다면 요청 형식(Body_...) 오류나 422가 온다.
- 2호기(gc-002)에서는 11/26 08:07부터 계속 400이 났다. 단말 코드는 11/25 17:54 이후 바뀌지 않았고, 08:07 전후로 단말 쪽 로그에 ROI나 설정을 바꾼 흔적이 없다. 08:17~08:48에는 관제 서버에 아예 연결되지 않았다. 16:33에 서비스를 재시작해도 그대로였다. 같은 서버로 가는 이벤트 전송과 1시간마다 보내는 ROI 사진 전송은 성공했다. 그래서 단말 코드는 고치지 않고 관제 서버 담당에게 넘긴다.

## Watch out
- 헬스체크가 실패하는 동안에는 관제 화면에서 고친 ROI(roiSettings)가 단말에 오지 않는다. activeSettings는 원래 판정에 쓰지 않으므로 판정과 이벤트 전송에는 영향이 없다.
- 서버의 요청·응답 형식은 `http://100.66.73.82/pctc/receiver/openapi.json`에서 읽을 수 있다(GET, Tailscale로 단말에서 접속).

In the code:
- 헬스체크: `HealthCheckDaemon._run`이 60초마다 `post_health`로 보낸다. 실패하면 `[Health Check] HTTP=400 response=...`와 `[SYSTEM STATUS] API:FAIL(400)`가 남는다. 요청의 eventStatus는 `build_event_status`가 만들며, cameras.json의 이벤트와 `receiver_event_status`로만 정해진다(시각과 상관없음).
