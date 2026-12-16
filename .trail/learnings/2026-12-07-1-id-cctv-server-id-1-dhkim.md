---
title: "1호기는 언더 단말이 관제 서버 id(cctv_server_id) 1, 탑 단말이 2로 관제에 보낸다(사용자 12/07). 이 값은 사진·영상·ROI 사진에만 실리고 헬스체크에는 실리지 않는다"
author: Dhkim
date: 2026-12-07
branch: refactoring
cost: { minutes: 6, tokens: 58658 }
id: l-fd892031
scope: repo
status: active
src: agent
touches:
  - docs/tools/cam_running.sh
---

## Decided
- 12/07 사용자: "언더는 id 1 탑은 id 2로 관제서버로 전송". 크레인 번호(crane_id)는 두 단말 모두 1 그대로 두고, system_config.json의 cctv_server_id를 언더 "1", 탑 "2"로 했다. crane_id를 2로 바꾸면 2호기와 겹치기 때문이다. 관제 번호(cctvId)가 두 단말에서 1~4로 겹치는 것을 관제가 이 값으로 가를 수 있다.

## Watch out
- 관제 API(openapi.json, 12/07)에서 cctvServerId는 /img·/video·/roi/img에만 있고 /health에는 없다. 헬스체크 응답으로 내려오는 ROI 설정(RoiSettingData)도 cctvId만 있어, 관제가 번호로 ROI를 내려주면 두 단말을 가르지 못한다.
- 12/07 다른 크레인은 모두 cctv_server_id "1"이다. 4호기는 본 단말(콘·PPE, 관제 번호 1~4·9~12)과 4-2(해측·YT, 5~8)로 이미 나뉘어 번호가 안 겹친다.

In the code: SYS_CFG["cctv_server_id"](기본 "1") → _send_receiver_file·_send_roi_snapshot_task의 cctvServerId. 탑 백업 system_config.json.bak_20261207_server.
