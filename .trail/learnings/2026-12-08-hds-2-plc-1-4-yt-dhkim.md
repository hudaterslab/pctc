---
title: "HDS 사람 진입 구역은 호기마다 켜는 기준이 달라 고객 질문에 한 줄로 답할 수 없다: 2호기만 PLC로 하역 중에만 켜고 옆 차선까지 보며, 1·4호기는 YT가 서 있는 동안 내내 켜고 작업 차선만 본다"
author: Dhkim
date: 2026-12-08
branch: main
cost: { minutes: 1, tokens: 3236 }
id: l-7ea502ed
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/08 고객 질문(HDS 3종: 작업차선 위험구역·컨테이너 하역간 위험구역·YT 운전자 하차)에 사용자가 "1. 2개 차선씩 2. 해제됩니다 3. 스프레더가 잡히면 동작"으로 답하려 해 단말 설정으로 확인했다. 앱에서 1번과 2번은 같은 노랑 구역(person_in_discharge_danger_zone)이고, 3번은 주황 하차 구역(driver_alighting_zone)이다. 하차 구역은 노랑이 켜진 동안 헤드가 보인 YT에만 생긴다.
- 호기별 방식(12/08 1-2·2-2는 직접 읽음, 3-2·4-2는 접속 안 돼 12/07 기록 기준):
  - 2호기 226: PLC 낙하 위치 방식(use_for_events true, plc_drop hds_margin_w 0.73, hds_lock_h 2000). 스프레더가 잠기고 호이스트 2000 이상(절반쯤 내려옴)이면 켜고, 잠금이 풀리거나 다시 들어 올리면 끈다. 폭은 작업 차선 + 좌우 한 차선(가운데에서 ±1.5차선).
  - 1호기 216·4호기 246: 영상 방식(PLC 안 씀, plc_drop·spreader_proxy 없음). YT가 3초(arm_stop_sec) 넘게 서 있으면 켜고, YT가 출발해야(depart_move_ratio 넘게 움직임) 끈다. 하역이 끝나도 YT가 서 있으면 켜져 있다. 폭은 샤시 길이 × 0.42(작업 차선 하나 정도). 216은 작업 차선 ROI가 없어 화면 전체 사람을 본다.
  - 3호기 236: spreader_proxy(12/01 세로 화면 보정값)가 남아 스프레더가 그 YT 위에 보이는 동안만 켠다. fde5bca(12/07 22:12, 방향이 다르면 스프레더 방식 끔)가 올라가면 1·4호기와 같아진다. 3-2가 12/07 18:24에 켜져 아직 안 올라갔을 가능성이 크다.

## Watch out
- "스프레더가 화면에 잡히면 동작"은 3호기의 지금 상태에만 맞는다. 고객에게는 PLC 크레인(2호기)과 영상 크레인(1·4호기)으로 나눠 답할 것.
- 영상 방식은 하역이 끝난 뒤에도 YT가 서 있는 동안 구역이 남아, 하역과 무관한 사람도 알람될 수 있다.
- 12/03 크레인 상태 설계 검증 기록과 다른 내용이다(그쪽은 PLC 상태 이론, 이쪽은 호기별 실제 설정과 고객 답).

In the code: multi_event_port.py YTZonePersonDetector.danger_zones·driver_zones, YTDischargeMonitor._plc_drop(hds_lock_h, hds_open), YTUnit.update_arming·disarm, YT_DEFAULT_CONFIG danger_zone_width_ratio 0.42·arm_stop_sec. 단말 확인은 cameras.json의 yt_zone_person 설정(plc_drop·spreader_proxy 유무)과 system_config.json plc_cps.use_for_events를 읽음.
