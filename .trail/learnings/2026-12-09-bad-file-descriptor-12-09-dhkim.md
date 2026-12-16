---
title: "탑 녹화기 로그의 '치명적 오류 Bad file descriptor'는 녹화를 멈출 때마다 나는 녹화기 코드 문제로, 녹화 자체는 정상이다(12/09 점검)"
author: Dhkim
date: 2026-12-09
branch: main
cost: { minutes: 4, tokens: 70257 }
id: l-576186ea
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
12/09 15:02 사용자 "탑 단말들 YT 카메라 작업 시 클립 녹화 기능 점검". 탑 4대(216·226·236·246) 모두 cron + ~/record.py --spreader가 돌고 있었다(md5 80110a5e = docs/tools/recorder/record_top.py). 앱이 "[YT] stats"(topdown이 컨테이너를 봄)를 남긴 분은 모두 녹화 파일이 있었다(빠진 분 0). 완성 파일은 10분(ffprobe 600초)이고, 12/08처럼 한 파일이 커지는 PTS 문제는 없었다.
## Watch out
- "🚨 카메라 스레드 치명적 오류 [Errno 9] Bad file descriptor"는 stop_recording의 communicate(input=b'q')가 _log_stderr 스레드와 같은 stderr 파이프를 읽다 나는 예외다. 'q'는 들어가 ffmpeg은 끝나고, 다음 바퀴에 "네트워크 단절 ... Return Code: 0"을 찍고 다시 시작한다. 그래서 이 두 줄은 작업이 끝나 멈출 때나 T9로 저장 위치가 바뀔 때 함께 나온다. 카메라 고장으로 보지 않는다.
- 진짜 카메라 끊김은 "[FFmpeg/...] No route to host / Invalid data" 줄로 구분한다. 12/09 2-2의 226은 12:52~13:31에 5~86초씩 10번 넘게 끊겼다. 4-2의 246은 13:26~13:31에 앱 watchdog 데드락과 같은 때 끊겼다.
- 1-2 녹화 대조 근거인 앱 "[YT] stats"는 1-2·2-2·3-2에서 12/09 13시 전에는 없다. 그 전 시간은 대조할 근거가 없다.
In the code: 탑 ~/record.py stop_recording(), run()의 except. 점검 스크립트는 세션 스크래치패드에만 있다(녹화 파일 이름 시각~mtime을 분 단위로 펴서 앱 로그 "[YT] stats ({끝자리}_profile2" 분과 대조).
