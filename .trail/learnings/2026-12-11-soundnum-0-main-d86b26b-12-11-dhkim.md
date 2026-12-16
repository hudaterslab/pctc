---
title: "관제 soundNum 0이면 그 이벤트 현장 방송을 안 한다(main d86b26b, 12/11 8대 배포). 단 카메라 speaker_enable이 false면 그보다 먼저 막혀 관제 값은 효과가 없다"
author: Dhkim
date: 2026-12-11
branch: main
cost: { minutes: 18, tokens: 105519 }
id: l-237ffc02
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
  - docs/tools/tests/test_site_sound_zero.py
---

## Decided
- 12/11 사용자: "스피커 반복 0으로 들어오면 스피커 재생을 끄는 코드 메인에 머지해서 배포". 이 수정은 12/11 09:11~09:18에 8대 단말에 커밋 없이 먼저 올라가 있었고(언더 e042dcb 위, 탑 5516421 위), 같은 변경을 main d86b26b로 커밋해 8대를 git ff로 맞췄다(탑은 파일이 같아 재시작 안 함, 언더 4대는 main으로 바뀌어 12:20 재시작). 자체 시험 docs/tools/tests/test_site_sound_zero.py.
- 관제는 12/11 12:12부터 8대 모두 6개 이벤트 soundNum 0을 보내고 단말이 받아 기억한다(로그 "관제 현장 방송 횟수(soundNum, 0 = 방송 안 함 ...)").

## Watch out
- 12/11 08:25~08:34에 8대 cameras.json 스피커 카메라 모두 speaker_enable false로 꺼졌다(백업 cameras.json.bak_20261211_speaker). site_sound_conf가 None이면 play_site_sound가 not_configured로 먼저 돌아가므로, 지금은 관제 soundNum과 상관없이 방송이 없다. 관제로 켜고 끄려면 speaker_enable을 true로 되돌려야 한다.
- 탑 단말 journal은 12/11 12:02 전 기록이 port_cctv_ai 유닛 이름으로 남아 있다(journalctl -u cctv_port -u port_cctv_ai).

In the code: multi_event_port.py HealthCheckDaemon._apply_active_settings(soundNum >= 0), site_sound_repeat, play_site_sound(repeat == 0 → reason sound_num_zero).
