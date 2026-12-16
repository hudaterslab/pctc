---
title: "현장 8대 앱 서비스 이름은 모두 cctv_port다(12/11 통일). 서비스에서도 단말 화면에 GUI를 띄우고, 부팅 때 화면 대기는 wait_x.sh로만 하며 graphical.target 뒤로 묶지 않는다"
author: Dhkim
date: 2026-12-11
branch: main
cost: { minutes: 16, tokens: 90652 }
id: l-7249dc42
scope: repo
status: active
replaces: l-99a5a887
src: agent
touches:
  - install.sh
  - docs/tools/svc_rename_cctv_port.sh
  - multi_event_port.py
---

## Decided
- 12/11 사용자 "서비스 이름 통일": 탑 4대 port_cctv_ai를 cctv_port로 바꿨다(내용·gui.conf 그대로 옮김). 단말의 헬스체크(/opt/pctc-healthcheck/pctc_signoz_healthcheck.py, systemd_unit_info("cctv_port.service"))가 이 이름만 봐서 탑 앱이 SigNoz에 꺼진 것으로 나가고 있었다. install.sh도 cctv_port로 바꿨고(4cb3a71), 다시 설치하면 예전 이름(cctv_ai, port_cctv_ai)을 지운다.
- 12/10 사용자 요청으로 8대 모두 서비스(enabled, Restart=always)에서 GUI를 :0에 띄운다(gui.display 기본 ":0", resolve_gui_mode). gui.conf는 [Service] ExecStartPre=/bin/bash /home/hudaters/wait_x.sh(:0 최대 90초 대기, 못 붙어도 켬), TimeoutStartSec=180만 둔다.
- 로그 창 ~/cctv_log.sh(autostart, 바탕화면 "CCTV 로그"). 계정이 adm 그룹이라 sudo 없이 journal을 읽는다.

## Tried and ruled out
- gui.conf의 [Unit] After=graphical.target: WantedBy=multi-user.target와 순서 고리가 생겨 부팅 때 systemd가 앱 시작을 지웠다(12/11 10:32~10:33 2호기 언더·탑 정전 재부팅 뒤 앱 꺼짐, journal "Job cctv_port.service/start deleted to break ordering cycle"). 12/11에 8대 모두 뺐다.

## Watch out
- 탑 record.py는 --spreader로 돌아 자기 topdown으로 스프레더 움직임을 보고 녹화한다(앱 journal 안 봄). 서비스 이름과 상관없다. 언더 record.py만 cctv_port journal의 콘 신호를 본다.
- 다시 켜기는 sudo 없이 서비스 안 python multi_event_port.py에 SIGTERM(systemd가 다시 켬). 탑 서비스의 MainPID는 bash(yes "" | exec python3)라 MainPID에 SIGINT는 안 먹을 수 있다. 손으로 또 켜지 말 것.
- 서비스 파일 변경은 sudo 필요(8대 모두 sudo -n 안 됨): 단말 ~/svc_gui_setup.sh(12/11판), ~/svc_rename_cctv_port.sh, PC 한 탭 docs/tools/svc_fix_cycle_8.cmd, svc_rename_cctv_port_4.cmd.
- 순서 고리 수정은 다음 재부팅에서만 확인된다: journalctl -b | grep "ordering cycle"이 비고 cctv_port가 active인지.

In the code: install.sh AI_SERVICE_NAME, OLD_AI_SERVICE_NAMES. multi_event_port.py resolve_gui_mode.
