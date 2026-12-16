---
title: "현장 스피커는 관제 soundNum으로 켜고 끈다: 0이면 방송 안 함(main d86b26b), 8대 카메라 speaker_enable은 12/11 12:29부터 다시 true"
author: Dhkim
date: 2026-12-11
branch: main
cost: { minutes: 4, tokens: 277200 }
id: l-8a40cf4b
scope: repo
status: active
replaces: l-237ffc02
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/11 사용자: "스피커 반복 0으로 들어오면 스피커 재생을 끄는 코드 메인에 머지해서 배포", 이어서 "speaker_enable이 true로 변경하고 0이면 방송하지 않는걸로". 수정은 09:11~09:18에 8대에 커밋 없이 먼저 올라가 있었고 main d86b26b로 커밋해 8대를 git ff로 맞췄다(탑은 파일이 같아 재시작 안 함, 언더 4대 12:20 재시작). 시험 docs/tools/tests/test_site_sound_zero.py.
- 08:25~08:34에 꺼져 있던 8대 스피커 카메라 speaker_enable을 12:29~12:30에 true로 되돌렸다(끄기 전 값과 같음, 다른 키 변경 없음, 백업 cameras.json.bak_20261211_spkon, 재시작 없이 리로드). ip_speaker "none" 카메라는 그대로.
- 확인: 관제가 6개 이벤트 모두 soundNum 0을 보내는 동안 12:29~13:34 이벤트 7건(3u 3, 4u 1, 3-2 2, 4-2 1)이 모두 감사 기록 reason sound_num_zero로 건너뛰었고 실제 방송은 0건.

## Watch out
- 앱이 켜진 직후 관제 첫 헬스체크 응답을 받기 전에는 RECEIVER_SOUND_NUM이 비어 SITE_SOUND_REPEAT(3번)로 방송한다. 그 몇 초 사이 이벤트는 관제가 0이어도 울릴 수 있다.
- speaker_enable false면 play_site_sound가 not_configured로 먼저 돌아가 관제 값과 상관없이 방송이 없다.
- 탑 journal은 12/11 12:02 전 기록이 port_cctv_ai 유닛 이름으로 남아 있다.

In the code: multi_event_port.py HealthCheckDaemon._apply_active_settings(soundNum >= 0), site_sound_repeat, play_site_sound(repeat == 0 → sound_num_zero), site_sound_conf(speaker_enable).
