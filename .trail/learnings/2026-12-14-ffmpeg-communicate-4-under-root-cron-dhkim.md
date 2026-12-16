---
title: "단말 녹화기는 ffmpeg를 멈출 때 communicate를 쓰면 안 되고, 4-under 옛 로그는 root 소유라 cron 녹화기가 안 뜬다"
author: Dhkim
date: 2026-12-14
branch: main
cost: { minutes: 77, tokens: 646189 }
id: l-f87b9f47
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
  - download.sh
  - install.sh
---

## Decided
- 녹화기(record.py)는 ffmpeg stderr를 _log_stderr 스레드가 읽는다. 멈출 때 Popen.communicate(input=b'q')를 쓰면 communicate도 stderr를 읽어 스레드와 부딪치고, 리눅스에서 약 절반이 `[Errno 9] Bad file descriptor`로 끝났다(시험 50번 중 13번). 그러면 run()이 "치명적 오류"를 찍고 다음 녹화 때 "네트워크 단절 ... Return Code: 0"을 거짓으로 남긴다. 영상은 멀쩡했다(ffmpeg는 q를 받고 0으로 끝남).
- 고친 방법: stdin에 b'q'를 쓰고 닫은 뒤 wait(timeout=5). stderr는 손대지 않는다. 12/14 차량진입 녹화(--entry/--entry-from) 배포와 함께 들어갔다.
- 차량진입 방식 언더는 탑 응답의 시각 t를 자기 시계와 비교하지 않는다. 서버가 응답 때 t를 찍으므로 비교해도 막는 경우는 없고, 단말 시계가 어긋나면 녹화만 막힌다. "마지막 응답이 5초 넘으면 끔"만 쓴다.

## Watch out
- 4-under의 ~/record_service.log, ~/record_service_error.log는 꺼 둔 옛 root 서비스가 만들어 root 소유였다. cron 줄의 >> 리디렉션이 실패해 flock·python이 아예 안 떴다(오류 출력 없음, cron "No MTA"). 이름을 바꿔(.root_20261214) 풀었다. 다른 단말에 처음 깔 때도 로그 파일 소유자를 먼저 본다.
- 녹화기 로그는 stderr로 나가서 record_service.log가 아니라 record_service_error.log에 쌓인다.

In the code: docs/tools/recorder/record_top.py stop_recording(), entry_recording(); 시험 docs/tools/recorder/tests/test_stop_recording.py(단말에서 돌려야 재현), test_entry_gate.py.
