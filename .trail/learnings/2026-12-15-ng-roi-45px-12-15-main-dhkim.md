---
title: "언더 이벤트(콘 NG·트럭출발·안전모·조끼)는 카메라 ROI를 쓰지 않고, 안전모·조끼는 45px보다 작은 사람을 판정하지 않는다(12/15 사용자 결정, main 90715cc)"
author: Dhkim
date: 2026-12-15
branch: main
cost: { minutes: 35, tokens: 227637 }
id: l-ad37701e
scope: repo
status: active
replaces: l-3fbb5f83
src: agent
touches:
  - "multi_event_port.py#SourceFrameDetector"
  - "multi_event_port.py#NoHelmetDetector"
---

## Decided
- 12/15 사용자 "언더 이벤트들은 roi 이용을 하지않는다". 12/14에는 안전모·조끼만 카메라 ROI(관제 roiSettings, cameras.json roi_poly_norm)를 무시하고 콘 NG·작업중 트럭출발은 그대로 썼는데, 이제 콘 NG·트럭출발도 기본으로 안 쓴다. SourceFrameDetector.roi_poly가 event_config.cone_ng/early_depart의 use_camera_roi(기본 false)일 때 빈 값을 돌려준다. 넣는 값은 받아 두므로 단말 설정에서 켜고 재시작하면 다시 쓴다.
- 이유: 관제가 12/12 언더 측면 카메라에 화면 아래 약 35%만 ROI로 내려 판정 범위가 잘렸다(12/14 기록). 콘 NG는 ROI로 차선 밖 배경 컨테이너를 뺐으므로, ROI 없이는 max_containers 1·min_w_frac 0.3만 남는다.
- 12/15 사용자 "사람 크기가 일정이하면 무시한다", 사용자가 안전모·조끼 사람 최소 높이로 45px(360px 화면의 min_person_h_ratio 0.125)을 골랐다. 해상도와 무관하게 min_person_h_ratio 0.125(no_helmet·no_vest, 0이면 끔)로 두고 stats에 small_skip으로 센다. 판독 114건 기준 오탐 #88 #90 #92 3건이 빠지고 정탐 2건(27px, 44px)을 잃는다. 값은 다듬지 않았다.
- YT(팀장님 ROI)·해측(자체 위험구역)·탑 이벤트는 그대로다.

## Tried and ruled out
- 사람 최소 높이 30px: 판독 114건에서 오탐 1건 빠지고 정탐 1건 잃음. 50px: 오탐 5건 빠지고 정탐 3건 잃음. 둘 다 고르지 않고 45px(오탐 −3·정탐 −2)로 정했다.
- 12/14 "콘 NG·트럭출발은 ROI 그대로"는 버렸다. 이제 언더 이벤트는 모두 카메라 ROI를 안 쓰고, 콘 NG·트럭출발만 단말마다 use_camera_roi로 다시 켤 수 있다.

## Watch out
- 배경 컨테이너가 콘 NG 판정에 들어오면 ROI를 다시 켤 일이다(use_camera_roi true). 그 전에 ROI가 화면 아래 35%가 아닌지 먼저 본다.
- 단말 화면(Camera.draw)과 관제 ROI 사진에는 카메라 ROI가 여전히 그려진다. 판정에는 안 쓴다.
