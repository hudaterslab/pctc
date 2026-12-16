---
title: "사람 진입 알람 폭증은 잘못 본 것이 아니라, 작은 사람이 움직일 때마다 새 추적 번호를 받아 사람마다 쿨타임이 매번 새로 시작돼 생긴 중복 알람이다"
author: Dhkim
date: 2026-12-07
branch: refactoring
cost: { minutes: 1, tokens: 4778 }
id: l-a1b85c3b
scope: repo
status: active
replaces: l-62a41605
src: agent
---

## Decided
- 12/07 사용자 확인: 4호기 246 `yt_zone_person` 알람 사진은 모두 ROI 안에 실제 사람이 있다. 검출은 맞고, 같은 상황을 너무 자주 알린 것이다.
- 건수: 12/04 29건, 12/05 132건, 12/06 679건(추적 번호 677개, 알람 간격 중앙값 17초). 같은 알람을 옛 방식(카메라 하나에 600초 쿨타임)으로 세면 40건이다.
- 원인: d6e47e9(12/01)부터 쿨타임을 추적 번호마다 센다. 246의 사람 상자는 중앙값 16x14px(사진 414x736)라, IoU 0.2 넘게 겹쳐야 번호를 잇는 `SimpleTracker`에서 조금만 움직여도 새 번호를 받고, 새 번호가 구역에 3초(`person_hold_sec`) 머물면 다시 알람한다.
- 4호기에서는 이 알람이 관제·캐빈·스피커로 가지 않아 디스크만 썼다(12/06 이벤트 4.8G). 2호기 226은 같은 코드라 확인이 필요하다.

## Tried and ruled out
- 작은 상자를 사람 진입 판정에서 빼기: 사진의 작은 상자가 실제 사람이라 위험한 사람을 놓친다.

## Watch out
- 4호기 디스크가 12/06 23:09에 꽉 찼다(녹화기 `~/record.py` 157G). 12/07 사용자가 `record.service`를 껐다. 앱만으로도 폭증 때 하루 약 7.3G를 쓴다.
- 앱은 켜질 때 `system_config.json`을 그 자리에서 `open(..., 'w')`로 다시 쓴다. 디스크가 찬 채 재시작하면 설정 파일이 비거나 잘릴 수 있다.

In the code: `YTZonePersonDetector.cooldown_per_object`, `SimpleTracker.update`(IoU 0.2), 단말 `~/record.py` `DISK_STOP_PERCENT`/`DISK_RESUME_PERCENT`, 분석 스크립트는 단말 이벤트 기록 `CCTV_EVENT_ALERT/logs/event_20261206.jsonl`의 `evidence_queued` 줄을 셈.
