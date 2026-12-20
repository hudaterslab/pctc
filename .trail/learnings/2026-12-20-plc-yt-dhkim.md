---
title: PLC 방식 헤드압착은 헤드가 안 보일 때 설정값이 아니라 YT가 실제로 들어온 방향 쪽 샤시 끝을 본다
author: Dhkim
date: 2026-12-20
branch: fix/crush-head-side
id: l-c8e2db21
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 2호기 탑 226은 12/19 10시쯤부터 YT가 평소와 반대(화면 위쪽)로 들어왔는데 plc_drop head_end가 bottom으로 고정돼, 샤시 뒤에 내리는 20ft를 헤드 위로 보고 22:04~23:43에 헤드압착 오탐 20건이 났다. 진짜 헤드 쪽은 안 보고 있었다.
- 하차 구역이 쓰던 순서를 같이 쓴다: 그 차선 YT의 진입 방향, 없으면 최근 달린 차들의 방향, 그것도 없으면 설정값.
- 20건을 단말 추론 기록으로 하나씩 대조했다. 모두 최근 방향이 위쪽이었고 위쪽 끝으로 계산하면 기준에 못 미친다.
## Tried and ruled out
- 진입 방향만 쓰기: 23:33:46~23:34:11의 6건은 YT가 이미 나가 차량진입이 꺼진 뒤였다(잠김 동안 옛 유닛이 남음). 방향을 몰라 설정값으로 돌아가 그대로 울린다.
- 설정만 top으로 바꾸기: 방향이 다시 바뀌면 같은 문제가 반대로 난다.
## Watch out
- 이벤트 영상 재생으로는 확인이 안 된다. 영상이 YT가 들어온 뒤에 시작해 방향 기록이 없다. 시험 코드와 단말 기록으로 확인했다.
- 앱을 다시 켠 직후에는 차가 들어오거나 두 대가 달릴 때까지 설정값을 쓴다.
- 12/18 19:01, 22:20 헤드압착 5건은 방향과 설정이 같거나 차선을 몰라 이 수정으로 안 없어진다.
In the code: YTGridZones.work_dir, YTDischargeMonitor.update의 drop["head_end"], _YTUnit.check_drop(head_unseen_overhang).
