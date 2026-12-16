---
title: "관제는 헬스체크 응답으로 크레인별 카메라 번호(cctvId)의 ROI를 실제로 내려준다(2호기 6·8번, 12/07). 서버 id로 못 가르므로 탑 관제 번호는 5~8로 두고, 관제 전송은 모든 카메라에서 켰다"
author: Dhkim
date: 2026-12-07
branch: refactoring
cost: { minutes: 13, tokens: 41411 }
id: l-84c8e804
scope: repo
status: active
src: agent
---

## Decided
- 12/07 15:57~ 2호기 언더 로그: `[Health Check] ROI settings camera not found or excluded: cctvId='6'`, `'8'`이 1분마다 난다. 관제가 크레인 2의 6·8번 ROI를 헬스체크 응답(roiSettings)으로 내려주는데, 언더는 콘 4대(1~4번)만 남아 받을 카메라가 없다. 헬스체크와 그 응답에는 cctvServerId가 없어 관제는 언더·탑을 가르지 못한다. 그래서 탑을 1~4번으로 쓰면 언더 콘 카메라용 ROI가 탑 해측 위험구역에 들어간다. 탑은 5~8번 유지.
- 2-2의 5~8번(224·225·227·226)은 2호기가 한 앱이던 때 번호(220~225=1~6, 227=7, 226=8)와 같아, 관제에 남은 6·8번 ROI는 원래 225·226 것이다. 2-2를 켜면 이 ROI가 225 위험구역·226 ROI로 들어온다(켠 뒤 "ROI settings applied" 로그로 확인할 것).
- 12/07 사용자 "전송도 다 켜줘": 카메라별 관제 전송 끄기(receiver_event_status false)를 모두 켰다. 1·2호기 언더 콘 카메라의 no_helmet·no_vest·early_depart(2호기 설정을 복사해 1호기도 꺼져 있었음), 4-2의 246 yt_head_crush·yt_zone_person. 백업 cameras.json.bak_20261207_send.

## Watch out
- 이 값은 앱이 도는 중에 cameras.json을 다시 읽을 때 조용히 바뀐다(성공 로그 없음, 실패만 "cameras.json 다시 읽기 실패"). 확인은 다음 이벤트에서 [API SKIP] reason=event_disabled_in_config가 안 나오는지로 한다.
