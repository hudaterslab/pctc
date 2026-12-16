---
title: "YT 헤드압착 영상 방식 헤드 겹침 기준(vision_min_ioa)을 0.6에서 0.5로 낮춰 12/10 22:47 탑 4대에 배포했다: 12/09 현장 시험 3장면을 지금 로직으로 다시 돌리면 0.6은 하나만, 0.5는 셋 다 잡는다"
author: Dhkim
date: 2026-12-10
branch: main
cost: { minutes: 35, tokens: 141609 }
id: l-99627717
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/10 사용자 "어제자 테스트 영상을 지금 로직으로 다시" → 결과 보고 뒤 "0.5로 바꾸고 머지해서 탑 4대 배포", "영상도 새로".
- 코드 기본값 YT_DEFAULT_CONFIG vision_min_ioa 0.6 → 0.5(main b2666e8). 탑 4대 system_config·cameras.json에는 이 값이 없어 코드 기본값만으로 바뀐다. 22:45~22:47 탑 4대 서비스 안 앱 SIGTERM → systemd가 다시 켬.
- 재생(PL64 .112 ~/yt_eval13/retest1209, 지금 탑 설정 덤프, 13클래스 INT8 검출, 226은 PLC 없이 영상 방식): 0.6 → 226 14:23:58만, 0.5 → 216 14:27:43·226 14:12:59·14:23:58 모두, 다른 알람 0.

## Watch out
- 확인 영상 도구(yt_overlay_pass.py)는 --side_cols/--side_rows 기본 1·2로 설정을 덮으니 현장과 맞추려면 0 0을 넘긴다.
- 원격 명령에서 while pgrep -f "<문자열>"로 기다리면 그 문자열이 든 자기 bash 명령 줄을 잡아 끝나지 않는다.

In the code: multi_event_port.py YT_DEFAULT_CONFIG vision_min_ioa. 영상: docs/deliverables/HDS차선좌우_20261210/retest/ioa05/*.mp4.
