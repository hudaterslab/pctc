---
title: "2호기 PLC 서버는 값이 그대로여도 갱신 시각을 매초 새로 찍어서, 앱이 PLC 끊김과 크레인 쉼을 구별하지 못한다. 콘 카메라 앞에 세워 둔 트레일러는 녹화 신호를 밤새 켜 둔다"
author: Dhkim
date: 2026-11-28
branch: fix_receiver_seaside
cost: { minutes: 2, tokens: 189979 }
id: l-58bff453
scope: repo
status: active
replaces: l-8f2cf864
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 11/28 확인: 2호기 226 녹화 영상과 감지기 로그의 시각은 2초 안에서 맞는다. YT가 지나간 4번 모두, 영상에서 YT가 보인 시각이 `[YT] stats` 10초 구간 안에 들었다. 짐 실은 YT가 지나갈 때는 컨테이너만 세고 units=0 armed=0이어서, 감시가 잘못 켜지지 않았다.
- 11/27 08:44:46부터 11/28 10:20:18까지 PLC 값이 하나도 바뀌지 않았다. 이때는 크레인이 쉬고 있었다. 영상에서도 스프레더가 밤새 같은 자리였고, 11/28 10:20에 크레인이 움직이자 값이 다시 매초 바뀌었다. PLC 연결이 끊긴 게 아니었다.
- 11/28 오전 작업: 10:34:51에 처음 잠겼다. 그 뒤로 트롤리 약 3190에서 잠그고 5700~6800에서 푸는 동작을 3~3.5분마다 반복했다(스프레더는 10:35쯤 20에서 40으로 바뀜).

## Watch out
- PLC 값이 그대로여도 plc_update_at·lane_updated_at은 매초 새 시각이다. 앱은 plc_update_at이 바뀌면 새 값으로 본다(plc_cps_ingest). 서버가 PLC 메시지 없이도 시각을 찍는다면, PLC 연결이 끊겨도 앱은 옛 값을 최신으로 쓴다. 그러면 use_for_events를 켰을 때 잠김 false가 고정돼 헤드압착이 소리 없이 아무 YT도 고르지 않는다. CPS 쪽에 아직 묻지 않았다.
- gantry_pos는 늘 0이다. 11/28 10:54 gantry_cmd가 true였고 226 화면도 바뀌었는데 0 그대로였다. 갠트리 판단은 gantry_cmd로만 해야 한다.
- 콘 카메라 223 앞에 플랫랙 트레일러를 세워 두면 22:40~07:18 내내 LANDED에 머물러 `[CONE_NG] stats`를 10초마다 남겼다. 2호기 녹화기가 콘 신호도 보니(CAM_GATES_OR_CONE) 226이 크레인이 쉬는 밤 내내 녹화됐다(약 10.9 GB).

In the code:
- multi_event_port.py plc_cps_ingest·plc_cps_now(갱신 판단), PlcCpsPoller._run(값이 바뀔 때만 `[PLC_CPS] lane=...` 로그, 단말 journalctl로 값 변화 이력을 볼 수 있음), ConeNg 통계 로그(stages가 IDLE만이 아니면 남김).
- 영상은 개발 PC로 가져오지 않고 단말에서 확인한다(사용자 11/28).
