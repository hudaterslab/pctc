---
title: "PLC 보조 YT 판정 설계(11/28 초안): 단계는 위치값 변화로, 감시는 샤시 대신 PLC 단계와 헤드로, 이탈은 스프레더 상자를 높이만큼 되짚어 잰다"
author: Dhkim
date: 2026-11-28
branch: fix_receiver_seaside
cost: { minutes: 1, tokens: 4296 }
id: l-307b4ed3
scope: repo
status: active
src: agent
---

## Decided
- 11/28 Software Architect 초안(코드 반영 전, 사용자 답변 대기)이다. 단계는 쉼 → 잠김 확인 → 운반(잠근 뒤 H 150 감소) → 착지 접근(T 멈춤 + 높이 띠 + 갠트리 멈춤) → 착지(landPin) → 풀림이다. *_cmd는 쓰지 않는다.
- 감시는 빈 샤시 대신 "착지 접근·착지 단계 + 예측 바닥면 근처 헤드가 1초 멈춤"으로 켠다. 샤시 검출 20%가 감시 누락의 원인이기 때문이다. 헤드를 못 본 착지는 알람 없이 로그만 남긴다(안), HDS는 계속 본다.
- 가로 이탈은 스프레더 상자(검출 98%) 중심을 VP + (p − VP)/s(H)로 되짚어 잰다. 트롤리 값 비교(b)는 로그로 맞춰 보고, 시간은 착지 접근·착지 단계에서만 센다.
- 값(plc_view)은 카메라별로 cameras.json에 두고 코드 기본값에는 넣지 않는다(기본값이 있으면 앱이 켜질 때 system_config.json에 써 버림). 맞춘 값은 사용자가 넣는다.

## Watch out
- 초안은 양하·적하를 |T − lock_T| > 300으로 가른다. 그러면 같은 차선에서 들었다가 다시 내리는 경우(11/28 10:34:51 취소한 집기 모양)는 감시하지 않는다. 사용자에게 물었다.
- w(샤시 폭)가 재생 51.2px, 색 측정 62px로 다르다. px/w로 적은 기준은 모두 이만큼 불확실하다.
- 적하 영상을 거꾸로 돌린 가짜 양하는 로직 경로 시험일 뿐, 검출 근거는 아니다.
- 순서: 사용자 답변 → PL64에서 PLC 로그만으로 단계 기계 확인(운반 19/19, 깜빡임 0/6, 빈 귀환 0/20) → 양하 날 → 코드 반영.

In the code:
- 설계 초안(로컬 scratchpad, 커밋 안 함): design/plc_yt_design.md. 바꿀 곳: yt_plc_target·yt_plc_over·plc_lanes 삭제, _YTPlcPhase·yt_plc_drop·yt_plc_footprint 추가, YTDischargeMonitor.update, _YTUnit.update_arming·evaluate, YTZonePersonDetector.danger_zones, armed().
