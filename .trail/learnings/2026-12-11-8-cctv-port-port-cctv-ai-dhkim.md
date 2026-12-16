---
title: "현장 8대 앱은 서비스로 돌고(언더 cctv_port, 탑 port_cctv_ai) 서비스에서도 단말 화면에 GUI를 띄운다. 부팅 때 화면 대기는 wait_x.sh로만 하고 graphical.target 뒤로 묶지 않는다"
author: Dhkim
date: 2026-12-11
branch: main
cost: { minutes: 14, tokens: 129257 }
id: l-99a5a887
scope: repo
status: active
replaces: l-2e17c30f
src: agent
touches:
  - multi_event_port.py
  - docs/tools/svc_gui_setup.sh
---

## Decided
- 12/10 사용자 "전단말 서비스로 켜주면 좋겠는데 서비스 기본을 gui 모드로 하고 log tail도 볼 수 있으면 좋겠어". 서비스 이름은 있던 것 그대로: 언더 4대(1u~4u) cctv_port, 탑 4대(1-2~4-2) port_cctv_ai. 8대 모두 enabled, Restart=always. GUI는 코드 기본값(gui.display ":0", resolve_gui_mode)으로 서비스에서도 뜬다.
- 부팅 때 앱이 화면보다 먼저 켜져 화면 없이 뜨지 않게 drop-in /etc/systemd/system/<서비스>.service.d/gui.conf는 [Service] ExecStartPre=/bin/bash /home/hudaters/wait_x.sh(:0에 xset -q 될 때까지 최대 90초, 못 붙어도 켬), TimeoutStartSec=180만 둔다.
- 로그 창: ~/cctv_log.sh(돌고 있는 서비스의 journal -f -n 200 -o cat, 서비스 없으면 앱 로그 파일 tail). ~/.config/autostart/cctv-log.desktop으로 로그인 때 뜨고, 바탕화면 "CCTV 로그" 아이콘. 계정이 adm 그룹이라 sudo 없이 journal을 읽는다.

## Tried and ruled out
- 12/10판 gui.conf의 [Unit] After=graphical.target: 서비스가 WantedBy=multi-user.target인데 target은 Wants 대상 뒤로 자동 정렬되고 graphical.target은 multi-user.target 뒤라 순서 고리가 생긴다. 12/11 10:32~10:33 2호기 언더·탑이 같이 꺼졌다 켜졌을 때(정상 종료 기록 없음, 정전으로 보임) journal에 "multi-user.target: Job cctv_port.service/start deleted to break ordering cycle"이 남고 앱이 안 켜졌다. 다른 6대도 같은 설정이라 재부팅하면 같은 일이 난다.

## Watch out
- 다시 켜기는 sudo 없이: 서비스 안의 python multi_event_port.py에 SIGTERM을 보내면 systemd가 다시 켠다(RestartSec 15 + sleep 15~20 + wait_x). 손으로 또 켜면 한 폴더 한 앱 잠금에 걸리거나 서비스와 다툰다.
- 탑 port_cctv_ai의 MainPID는 bash(yes "" | exec python3)라 MainPID에 SIGINT를 보내면 안 꺼질 수 있다. python 프로세스에 SIGTERM을 보낼 것.
- 서비스 파일을 바꾸려면 sudo가 필요하다(8대 모두 sudo -n 안 됨): 단말마다 ~/svc_gui_setup.sh(12/11판 md5 acfc9d46, 옛 판은 .bak_20261210), PC에서 한 탭으로 docs/tools/svc_fix_cycle_8.cmd(2호기 먼저, 비밀번호 8번).
- 고침 확인은 다음 재부팅 뒤에만 된다: journalctl -b | grep "ordering cycle"이 비고 서비스가 active인지 볼 것.

In the code: multi_event_port.py resolve_gui_mode(gui.display 기본 ":0"). 단말: ~/svc_gui_setup.sh, ~/wait_x.sh, ~/cctv_log.sh.
