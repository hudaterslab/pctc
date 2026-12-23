---
title: "현장 방송 크기는 관제 헬스체크 응답의 이벤트별 volume(1~100)이 단말 site_sound_volume을 대신한다: 값의 뜻은 사용자 답 전이라 기본안이고, 12/23 관제는 6종 모두 volume 100·soundNum 0을 보낸다"
author: Dhkim
date: 2026-12-23
branch: feat/site-sound-volume
cost: { minutes: 11, tokens: 182186 }
id: l-e2056792
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/23 사용자 "swagger 문서 조정되어 볼륨 조절하는 부분이 있어" → 관제 API 문서 ActiveSettingData에 volume(정수, 필수, "관리자가 설정한 볼륨 크기")이 생겼다. 범위·단위·0의 뜻은 문서에 없고, 사용자 말로는 25·50·75·100 단계로 쓸 예정이다(12/22).
- 총괄 지시의 기본안 "대신하기"로 만들었다: 관제 volume은 원래 음성의 %이고, 값을 받은 이벤트는 단말 site_sound_volume 대신 그 값을 쓴다. 못 받았거나 관제 번호가 없는 이벤트, 이벤트를 안 준 호출은 단말 값 그대로다. "곱하기"(단말 값에 관제 %를 곱함)인지는 12/23에 사용자에게 묻는 중이고, 답이 곱하기면 site_sound_volume 안의 한 줄만 고친다.
- 1~100 정수만 받는다. 0·음수·100 초과·소수·문자·참거짓은 버리고 전 값(없으면 단말 값)을 쓴다. 틀린 값으로 안전 알람이 조용해지면 안 되고, 방송을 끄는 일은 soundNum 0과 eventStatus false가 맡는다.
- 크기는 횟수(repeat)처럼 대기열에 넣을 때 정해 record에 담는다. 넣은 뒤 관제 값이 바뀌어도 그 방송은 넣을 때 값으로 나간다.

## Watch out
- 12/23 11:15쯤 닿는 단말 6대(1~3호기 언더·탑) 로그의 헬스체크 응답은 6종 모두 volume 100, soundNum 0이었고, 6대의 site_sound_volume은 20이었다(4호기 2대는 꺼져 있어 못 봄). volume이 필수 항목이라 대신하기로 배포하면 관제 번호가 있는 이벤트는 단말의 20이 안 쓰인다. 지금은 soundNum 0이라 방송 자체가 안 나가지만, 관제가 횟수를 1 이상으로 올리면 12/10에 맞춘 20%가 아니라 100%(진폭 5배, 약 +14dB)로 나간다. 배포 전에 관제 화면에서 volume을 원하는 값으로 맞추는지 확인해야 한다.
- 관제가 지금 보내는 값은 관제에 요청하지 않고도 단말 파일 로그로 알 수 있다: 파일 로그는 DEBUG까지 남고 "[Health Check] response=" 줄에 응답 원문이 2000자까지 들어 있다(언더는 1,700자 안팎이라 ROI가 늘면 activeSettings가 잘릴 수 있다).
- 조끼(no_vest)는 코드 기본값에 관제 번호가 없어, 단말 설정이 16을 줘야 PPE 값을 따른다(횟수와 같다).
- 스피커에는 볼륨 설정이 없어 앱은 줄이기만 한다(100이 원래 음성 크기). 캐빈실 CPS 경고음과 단말의 speaker_test.py는 이 값과 무관하다(speaker_test는 인자 없이 불러 단말 값을 쓴다).
- 12/10 soundNum 시험 파일(방송횟수_20261210/tests/soundnum_test.py)은 12/23에 개발 PC 어디에도 없었다.

In the code: multi_event_port.py RECEIVER_SOUND_VOLUME, HealthCheckDaemon._apply_active_settings, site_sound_volume(event_name, api_event_type), play_site_sound(record volume), site_sound_call(volume). 시험: docs/deliverables/방송볼륨_20261223/tests/volume_test.py(커밋 안 함, main 쪽 폴더).
