---
title: "현장 스피커 볼륨은 스피커 설정 페이지에 항목이 없어 앱이 보내는 음성 크기(site_sound_volume)로 줄이고, 12/10 8대 모두 20%로 맞췄다"
author: Dhkim
date: 2026-12-10
branch: main
cost: { minutes: 16, tokens: 84234 }
id: l-00cce74c
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/10 사용자 "각 단말들 스피커 볼륨을 20정도로" → 스피커(SPA-H200) 설정 페이지를 직접 봤지만 "설정 창에선 안보이네"(볼륨 항목 없음) → 앱에서 줄이기로 함.
- a9f25a3: SYS_CFG site_sound_volume(원래 음성의 %, 1~100, 기본 100)을 ffmpeg -af 앞에 volume=배율로 넣는다. 잘못 적은 값(0·150·문자·true)은 경고하고 100%로 방송한다. 방송 로그 "음성 보냄(크기 20%)"로 확인.
- 8대 system_config.json에 site_sound_volume 20을 넣고 재시작(13:14~13:15). 백업 system_config.json.bak_20261210_vol20.

## Watch out
- 20%는 약 -14dB다(2u에서 04_seaside_fall.wav를 μ-law로 바꿔 재 보니 평균 -12.9 → -26.9dB). 현장에서 들어 보고 조정해야 한다. 스피커 앰프 자체 볼륨은 그대로다.
- system_config는 실행 중에 다시 읽지 않으므로 값을 바꾸면 앱을 재시작해야 한다(cameras.json과 다름).
- 단말 ~/pctc/speaker_test.py는 이제 system_config.json도 임시 폴더에 복사해 단말 설정 크기로 튼다(옛 판은 늘 100%였다).

In the code: site_sound_volume()과 site_sound_call의 ffmpeg -af(multi_event_port.py).
