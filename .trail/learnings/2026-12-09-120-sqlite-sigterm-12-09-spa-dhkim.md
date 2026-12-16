---
title: "현장 스피커 통화가 앞 프로세스에 붙잡히지 않게 세션 타이머 120초·SQLite 통화 기록·SIGTERM 처리를 넣었다(12/09, SPA-H200은 다른 포트 BYE와 세션 타이머를 받음)"
author: Dhkim
date: 2026-12-09
branch: main
cost: { minutes: 9, tokens: 121386 }
id: l-bab2e048
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/09 사용자 "스피커 이전 프로세스가 잡고있는거 통신 해결방안 검토", "sqlite도 도입되었는데 해당건을 이용하면 어떨까", 실스피커 시험은 "전체 지금".
- 실스피커 시험(소리 없는 INVITE, scratchpad sip_dialog_probe.py A/B/C): 1호기 218·219, 3호기 238·239, 4호기 248·249 여섯 대 모두
  - A: 200 OK에 Session-Expires·Require: timer를 돌려줌(세션 타이머 지원, PJ 2.14)
  - B: 같은 Call-ID·From/To 태그면 다른 소켓(포트)에서 보낸 BYE도 200 OK로 받고 바로 다시 걸 수 있음
  - C: Session-Expires 90으로 걸고 BYE 없이 두면 정확히 60초에 스피커가 먼저 BYE(만료 − 30초)
- 그래서 main 1532462에 세 가지를 넣었다:
  - INVITE에 Session-Expires 120;refresher=uac(약 88초에 스피커가 스스로 끊음, 최대 방송 60초보다 김)
  - 방송 통화를 관제 대기열과 같은 SQLite 파일(send_queue.sqlite3)의 site_sound_calls 표에 적고, 다음 실행이 main 시작(단일 실행 잠금 뒤)에 남은 통화를 BYE로 끊음
  - SIGTERM을 Ctrl-C처럼 받아(main에서만 등록) 통화부터 끊고 정상 종료 경로를 탐
- 4호기 248·249는 SPA-H200 스피커인데 4호기 cameras.json에는 ip_speaker가 없다(방송에 안 씀, 12/09 현재).

## Tried and ruled out
- 탑 재배포 때 SIGINT로 끄기: 탑 앱은 손으로 백그라운드로 켜 SIGINT를 무시한다(12/07 기록). 그래서 옛 코드를 끌 때는 ffmpeg rtp(방송)가 없는 순간을 기다렸다가 TERM으로 껐다.

## Watch out
- 2호기 228·229는 12/09 오전 2호기 단말 두 대가 Tailscale로 안 닿아 시험하지 못했다(같은 기종이라 같다고 봄).
- SIGTERM으로 끝나면 방송 스레드(데몬)가 통화 기록을 못 지워 다음 실행이 한 번 더 BYE를 보낸다(스피커는 481, 무해).
- 3호기 언더는 화면에서 손으로 켠 GUI 앱이라 코드만 올리고 다시 켜지 않았다.

In the code: multi_event_port.py SITE_SOUND_SESSION_EXPIRES, SITE_SOUND_CALLS_TABLE, local_db_exec, site_sound_call_db, site_sound_hang_up_all, site_sound_on_sigterm, sip_send_bye, site_sound_hangup_leftovers, main(단일 실행 잠금 뒤). 시험 docs/deliverables/스피커통화끊기_20261208/tests/site_sound_hangup_test.py(6/6, SIGTERM은 리눅스 단말에서만).
