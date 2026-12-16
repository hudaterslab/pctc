---
title: "새 YT 감시 규칙(헤드나 샤시 5초)은 226 재생에서 옆 차선에 세워 둔 트레일러까지 감시해 헤드압착 오알람을 냈다. 작업 차선만 보게 하는 장치(PLC 차선 또는 ROI)가 필요하고, 가상 샤시 방향은 흔들림에 휘둘렸다"
author: Dhkim
date: 2026-11-28
branch: fix_receiver_seaside
cost: { minutes: 2, tokens: 16220 }
id: l-faf345ee
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- c4d553f를 PL64에서 다시 돌렸다(226, 10분 작업 구간 W10과 점심, 역재생 데모, 사례 A~D, 들기 6구간).
  - 감시가 4~5초 일찍 켜지고 사례 A도 켜졌다. B(헤드가 VEHICLE로 묶임)는 여전히 안 켜진다(재학습이 필요).
  - 들리는 YT 자체에서는 헤드압착 알람이 없었다.
- 오른쪽 차선에 세워 둔 20ft 2개 트레일러(헤드 552)가 가상 샤시로 539.5초 동안 감시됐다. 옆 차선에서 내려오는 스프레더가 시차로 겹쳐 보여 그 트레일러의 컨테이너가 "하역 중"으로 추적됐고, 이탈 5.4초 뒤 10:48:06에 헤드압착 오알람이 났다(axis "y"일 때. "auto"는 샤시가 화면 밖으로 놓여 운 좋게 피함).
- 영상만으로는 세워 둔 차와 기다리는 YT를 가를 수 없다. 2호기는 PLC 트롤리 차선, 4호기는 작업 차선 ROI로 막는 안을 사용자에게 물었다.

## Watch out
- 가상 샤시 방향은 travel로 정한다. 그런데 가상 unit의 재시작 기준이 8~13px라 헤드 상자 흔들림이나 갠트리 이동에 방향이 뒤집혔다(사례 A, W10 YT1). 고치는 중이다(헤드 길이 이상 이동만 인정, PLC 있으면 갠트리 중 무시).
- 노랑 폭(샤시 길이 × 1.0) 때문에 적하 중에도 옆 차선 작업자로 HDS가 10분에 4~6명 걸렸다(쿨다운 때문에 실제 이벤트는 약 1건).
- YT가 떠난 뒤 들린 짐·스프레더가 유닛을 6초쯤 살려 두는 유령 감시가 있다. 감시 중에는 topdown을 매 프레임 돌려서, 작업 중 추론이 쉬는 상태의 3.9배가 된다.

In the code:
- multi_event_port.py _YTUnit.observe(travel), set_virtual(head_side), keep_alive, track_container(찾는 범위·30% 겹침), YT_DEFAULT_CONFIG use_roi(226은 roi_poly_norm 비어 있음). PL64 ~/qa_20261128/demo(batch2.sh, analyze_units.py, stale_check.py).
