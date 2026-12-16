---
title: "관제는 DB에 넣은 뒤 200과 success true, 레코드 번호(data.id)를 돌려준다. 지난 7일 사진 전송 실패가 4호기 35%, 2호기 13%였고 다시 보내지 않아 그대로 빠졌다(12/03)"
author: Dhkim
date: 2026-12-03
branch: refactoring
cost: { minutes: 2, tokens: 27720 }
id: l-66aeb35a
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
  - setup_remote.sh
  - sounds/08_early_depart.wav
---

## Decided
- 12/03 확인(사용자: 관제는 "200 리스폰스를 줘"): 관제 성공 응답은 HTTP 200 + {"httpStatus": 200, "success": true, "message": "Success", "data": {"id": <번호>, "receivedAt": ...}}다. data.id는 관제 DB가 매긴 레코드 번호라, 200은 DB에 넣은 뒤 오는 영수증으로 본다(서버 코드는 보지 못함). 단말 대기열은 200 + success true를 받았을 때만 지우면 된다.
- 단말 이벤트 기록(CCTV_EVENT_ALERT/logs/event_날짜.jsonl, audit_stage api_send) 11/27~12/03 집계:
  - 4호기 사진 전송: 성공 162, 실패 88(35%). 12/01~12/03은 거의 모두 실패(Tailscale이 꺼져 관제 100.66.73.82에 연결 시간 초과). 그동안 쌓인 약 80건은 관제에 없다.
  - 2호기 사진 전송: 성공 415, 실패 62(13%), 영상 실패 3. 연결 시간 초과·응답 대기 시간 초과·연결 끊김이 섞여 있다.
  - 실패한 건은 지금 코드가 다시 보내지 않는다(한 번만 POST).

## Watch out
- 4호기 사진 응답 시간이 중앙값 약 8초, 최대 14초다(2호기는 0.4초). 사진 전송 시간 한도는 코드 기본 10초라, 응답 대기 시간 초과(Read timed out)가 나면 관제는 이미 저장했는데 단말은 실패로 아는 경우가 생긴다. 재전송을 붙이면 이 건이 중복으로 들어갈 수 있다(2호기 17건, 4호기 2건이 이 경우).
- skipped(event_disabled_in_config, event_off_in_control)는 일부러 안 보낸 것이라 손실이 아니다.

In the code: _send_receiver_file(multi_event_port.py L1586~), receiver_response_ok(L1054), event_api 시간 한도 config.get("timeout_sec", 10)(L1624, 기본값 L224에 없음). 집계는 단말에서 event_*.jsonl의 audit_stage·artifact_status·status_code·reason·elapsed_ms로 했다.
