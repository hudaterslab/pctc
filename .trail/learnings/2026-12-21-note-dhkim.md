---
title: "원본 저장기의 '하루 한도 초과'가 실제 사용량 없이 나면, 카메라 시각 값이 멈춰 메모리 조각이 안 잘리고 계속 자란 것이다"
author: Dhkim
date: 2026-12-21
branch: exp/raw-clip-quota
cost: { minutes: 68, tokens: 522260 }
id: l-cdc6ee55
scope: repo
status: active
src: agent
touches:
  - raw_clip.py
---

## Decided
- 12/20~21 8대 가운데 6대에서 원본 저장기가 한도를 다 안 썼는데 "하루 한도 초과"로 거절했다(2호기 언더: 오늘 alarm 0MB·near 291MB인데 10:44~11:08 콘 알람 1건·near 4건·idle 3건 거절). 사용량이 아니라 요청 1건의 크기 계산(need)이 1GB를 넘은 것이다.
- 원인: /dev/shm의 5초 조각이 안 잘리고 한 파일로 계속 커졌다. 1호기 탑 216에서 평상시 10초를 원한 저장이 실제로는 19:40부터 20분, 438MB였다. ffprobe로 보니 패킷 37,172개(키프레임 620개)의 시각 값이 0~0.41초 사이에 멈춰 있었다. ffmpeg segment는 시각 값으로 자르므로 5초에 끝내 닿지 못한다. 카메라가 왜 시각 값을 멈추는지는 밝히지 못했다.
- 그래서 감시는 원인과 상관없이 건다. 마지막 조각이 30초(STALL_SEC) 넘게 이어지면 ffmpeg를 다시 켜고 그 조각을 지운다. 저장할 때 고르는 조각에서도 구간보다 150초(RING_SEC) 넘게 먼저 열린 것은 뺀다.
- 12/21 사용자 결정(총괄 전달): 해측 추락(seaside_person)은 원본 저장기에서 뺀다. 알람·날 뻔함 원본 요청은 버리고, 해측만 켜진 카메라(탑 2N4·2N5·2N7)는 메모리 녹화와 평상시 10초 저장에서도 빠진다. 탑에는 YT 카메라 2N6만 남는다.
- 이유: 12/21 탑 1·3·4호기의 alarm 하루 한도 1.2GB를 해측이 30분~2시간 만에 다 썼다. 사람이 구역에 머무는 동안 쿨다운 60초마다 알람이 되풀이되고, 한 건이 3대 묶음(약 63MB)으로 남았다.
- 앱(request_raw_clip을 부르는 자리)은 그대로 두고 저장기에서 버린다. 앱을 다시 켜지 않아도 되고 고칠 곳이 한 곳이다.

## Watch out
- 자라는 파일은 수정 시각이 늘 새로워서, 수정 시각으로 하는 150초 정리에 안 걸린다. 그대로 두면 tmpfs 6.7GB(RAM)가 차고 ENOSPC로 ffmpeg가 죽은 뒤에야 풀린다. 그동안 저장도 막힌다.
- 로그의 "한도 초과"만 보고 한도를 늘리면 안 된다. 그날 폴더 크기와 함께 본다. 탑 1·3·4호기의 12/21 alarm 소진은 진짜였다(해측 알람 반복).

In the code: raw_clip.py watch_cameras(giant), pick. 시험 docs/deliverables/원본저장한도_20261221/tests/test_quota.py. 데이터 ~/data/pctc/20261221_원본저장한도/.
- 해측을 빼도 탑 alarm 수요는 하루 1.9~2.7GB다(YT 사람 진입 95~129건, 12/20 기준). 같은 이벤트·같은 카메라 알람을 5분에 1건(alarm_gap_sec)으로 묶어야 1.2GB 안에 든다.
- 다시 넣으려면 system_config.json의 raw_clip.skip_events를 []로 준다. 기본값은 raw_clip.py에만 있다(앱 SYS_CFG에 넣으면 단말 파일에 박힘).

In the code: raw_clip.py SKIP_EVENTS·apply_config·load_cameras·read_requests.
