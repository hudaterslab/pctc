---
title: "관제 번호는 cameras.json 순서라, 카메라를 바꾸면 관제에 남은 옛 ROI가 같은 번호의 새 카메라에 들어간다"
author: Dhkim
date: 2026-12-01
branch: fix_receiver_seaside
cost: { minutes: 6, tokens: 32088 }
id: l-546c9523
scope: repo
status: active
replaces: l-bff00986
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/02 2호기 `ROI settings camera not found or excluded: cctvId='8'` 경고(하루 수백 번)의 원인: 관제가 health 응답 roiSettings로 2호기 8번 ROI(11/30 16:35에 226용으로 그린 4점)를 매분 다시 보내는데, 2호기 cameras.json이 7대(220~223, 122, 125, 126)로 바뀌어 8번 카메라가 없다.
- 관제 번호(cctvId)는 카메라에 붙은 값이 아니라 cameras.json에 적힌 순서(1부터)다. 단말 설정에는 이 경고를 끄는 값이 없다(receiver.cctv_ids는 카메라가 있을 때만 본다).
- 12/02 08:53 사용자가 관제에서 2호기 8번, 3호기 5·6·7번 ROI를 비웠다. 3호기 132·133·135는 1분 안에 ROI 0점으로 바뀌었다.

## Watch out
- 카메라를 다른 것으로 바꿔 같은 순번에 넣으면 관제에 남아 있던 그 번호의 ROI가 새 카메라에 그대로 적용된다. 3호기는 12/01 낮에 234·235·237(해측)용으로 그린 5·6·7번 ROI가 12/01 23:31에 PPE 카메라 132·133·135에 들어갔다. 안전모·조끼는 ROI가 있으면 그 안의 사람만 판정하므로 판정 범위가 해측 구역 모양으로 좁아진다.
- 단말 cameras.json에서 ROI를 지워도 다음 health 응답(1분)이 다시 써 넣는다. 관제에서 그 번호의 ROI를 비워야 한다.
- 관제에서 ROI를 비워도 그 번호 항목은 빈 값으로 계속 내려온다(2호기 6번·8번). 그래서 카메라가 없는 번호의 경고는 관제에서 비우는 것만으로는 멈추지 않는다. 멈추려면 코드에서 번호마다 한 번만 남기게 해야 한다(12/02 기준 아직 안 고침).
- 관제는 바뀐 게 없어도 ROI를 매분 다시 보낸다(`ROI settings unchanged; pending kept`).

In the code:
- `multi_event_port.py` `HealthCheckDaemon._apply_roi_settings_from_response`, `_find_camera_by_cctv_id`(cam.cam_id 또는 cam.ip와 비교), `NoHelmetDetector._in_roi`
- 확인: 단말 `CCTV_EVENT_ALERT/logs/cctv_*.log`에서 `ROI settings applied` 검색
