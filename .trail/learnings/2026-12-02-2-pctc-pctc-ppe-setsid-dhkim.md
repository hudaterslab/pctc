---
title: 2호기 앱 두 개는 ~/pctc를 먼저 시작 스크립트로 켜고 ~/pctc_ppe는 손으로 setsid로 켠다(시작 스크립트는 앱이 하나라도 돌면 거부)
author: Dhkim
date: 2026-12-02
branch: refactoring
cost: { minutes: 3, tokens: 30149 }
id: l-e8fd6ebd
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/03 08:50에 사용자가 ~/pctc만 직접 다시 켰다(~/start_gui.sh, --gui, setsid nohup). ~/pctc_ppe는 사용자가 따로 켠다.

## Watch out
- ~/start_gui.sh와 ~/start_gui_terminal.sh는 둘 다 ~/pctc만 켜고, multi_event_port.py가 하나라도 돌고 있으면 켜지 않는다. ~/pctc_ppe용 시작 스크립트는 없다. 그래서 ~/pctc를 먼저 켜고 ~/pctc_ppe를 나중에 같은 환경 변수로 setsid nohup 해서 켠다. ssh 세션 안에서 그냥 켜면 세션이 닫힐 때 같이 꺼진다(12/03 03:14).
- NPU_MEM(SYSTEM STATUS)은 dxtop 화면에서 읽은 값이다. ~/pctc 혼자 2.90/3.92GiB(74%), ~/pctc_ppe 혼자 1.83GiB(47%)인데, 12/02 10:01~10:37 두 앱이 같이 돈 것으로 보이는 시간에 ~/pctc_ppe는 1.83을 찍었다. 그래서 두 값을 더해 넘친다고 단정할 수 없다. 같이 켠 뒤 CAM 수와 NPU_MEM을 보고 판단한다.
- 12/03 08:51 시작 ROI 사진은 관제(포트 80) 시간 초과로 7대 중 4대가 실패했다. 판정과는 무관하고 정기 전송에서 다시 보낸다.

In the code: multi_event_port.py HealthCheckDaemon._run(NPU_MEM 로그), main의 startup_roi_snapshot_pending·roi_snapshot.interval_sec, _send_roi_snapshot_task. 단말: ~/start_gui.sh, ~/start_gui_terminal.sh, 로그 /tmp/gui_run.log.
