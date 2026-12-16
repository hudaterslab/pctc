---
title: "2호기 PLC 서버는 값이 그대로여도 갱신 시각을 매초 새로 찍어서, 앱이 PLC 끊김과 크레인 쉼을 구별하지 못한다. 콘 카메라 앞에 세워 둔 트레일러는 녹화 신호를 밤새 켜 둔다"
author: Dhkim
date: 2026-11-27
branch: fix_receiver_seaside
cost: { minutes: 14, tokens: 212885 }
id: l-8f2cf864
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 11/28 확인: 2호기 226 녹화 영상과 감지기 로그의 시각은 2초 안에서 맞는다. YT가 지나간 4번 모두, 영상에서 YT가 보인 시각이 `[YT] stats` 10초 구간 안에 들었다. 짐 실은 YT가 지나갈 때는 컨테이너만 세고 units=0 armed=0이어서, 감시가 잘못 켜지지 않았다.
- 밤사이(11/27 22:41~11/28 07:30)에는 크레인이 일하지 않았다. 226 영상에서 스프레더가 밤새 같은 자리에 있었고, PLC 30,971줄도 모두 같은 값이었다(hoist 1500, trolley 2385, 잠김 false, 길이 20). 그래서 PLC 잠김·풀림 시점과 영상을 맞춰 보는 확인은 아직 못 했다.

## Watch out
- PLC 값은 11/27 08:44:46 뒤로 바뀌지 않았는데 plc_update_at·lane_updated_at은 매초 새 시각이었다(받은 시각과 차이 중앙값 0.3초). 앱은 plc_update_at이 바뀌면 새 값으로 본다(plc_cps_ingest). 서버가 PLC 메시지 없이도 시각을 찍는다면, PLC 연결이 끊겨도 앱은 옛 값을 최신으로 쓴다. 그러면 use_for_events를 켰을 때 잠김 false가 고정돼 헤드압착이 소리 없이 아무 YT도 고르지 않는다. 시각을 PLC 메시지가 올 때만 바꾸는지 CPS 쪽에 물어봐야 한다.
- 콘 카메라 223 앞에 플랫랙 트레일러(SKHU 284058 6)를 세워 두면, 그 카메라가 22:40부터 07:18까지 LANDED에 머물러 `[CONE_NG] stats`를 10초마다 남겼다(3055줄). 2호기 녹화기가 콘 신호도 보니(CAM_GATES_OR_CONE) 226이 크레인이 쉬는 밤 내내 녹화됐다(약 10.9 GB).
- 11/27 낮에는 2호기 앱이 80초마다 다시 켜졌다(카메라 연결 전). 그래서 앱 로그만으로는 그날 PLC 값이 얼마나 바뀌었는지 다 알 수 없다.

In the code:
- multi_event_port.py plc_cps_ingest·plc_cps_now(갱신 판단), PlcCpsPoller._run(값이 바뀔 때만 `[PLC_CPS] lane=...` 로그), ConeNg 통계 로그(stages가 IDLE만이 아니면 남김).
- 단말에서 클립 자르기: 로그 시각으로 녹화 파일을 찾고, ffprobe로 그 앞 키프레임을 찾아 `ffmpeg -ss <키프레임> -i <파일> -c copy`로 자르면 파일 이름 시각 + 키프레임 시각 = 실제 시각이다.
