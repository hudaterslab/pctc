---
title: "YT 비교 영상은 원본 녹화가 있는 탑 단말(local_recordings)·173(12/09 15시 전)에서 그리고, 단말 클립 추적 기록은 이벤트 클립 프레임과 그림을 맞춰 녹화 시각에 붙인다(173은 UTC라 TZ 지정)"
author: Dhkim
date: 2026-12-11
branch: main
cost: { minutes: 21, tokens: 213101 }
id: l-103fa273
scope: repo
status: active
src: agent
touches:
  - docs/deliverables/YT정상정차격자_20261211/tools/cmp_video.py
  - docs/deliverables/YT정상정차격자_20261211/vid/정상정차_비교.html
---

## Decided
- 12/11 사용자 "시험 영상 + 정상 장면 3개를 main과 브랜치 로직으로 비교하는 영상으로 아티팩트" → 원본 녹화가 있는 장비에서 그리고 완성 영상(장면당 0.7~2MB)만 가져왔다. 아티팩트 https://claude.ai/artifact/CD2ZjxwECV2tsFfyWDpHfg (영상은 자산 저장소).
- 탑 원본 녹화(record.py --spreader): 1-2는 /media/hudaters/T9/local_recordings, 2-2·3-2·4-2는 ~/local_recordings/<날짜>/<IP>_profile2_media.smp/HH-MM-SS.mp4(10분 조각, 12/09 15시쯤부터 남아 있음). 12/09 15시 전 녹화는 173 /media/raid_share/pctc/top_yt_rec_20261209_until15/<탑>/.
- 단말 클립 추적 기록(infer.jsonl, 앱 시각)과 원본 녹화는 0.3~1.1초 어긋난다. infer.jsonl의 video_frame_index로 이벤트 클립 mp4 프레임의 앱 시각을 알 수 있어, 클립 프레임 10장과 녹화를 160x90 흑백 차이로 맞추면 된다(cmp_video.py --align). 클립이 없는 장면은 같은 녹화 파일의 다른 장면 값을 쓴다.

## Watch out
- 173은 시간대가 UTC라 시각 문자열을 쓰는 스크립트는 TZ=Asia/Seoul로 돌려야 한다(안 하면 9시간 어긋나 검출이 하나도 안 들어감). 173 시스템 python3에는 cv2가 없고 /home/dhkim/venv_autolabel/bin/python에 있다.
- .112(Tailscale 100.67.211.54)는 이 PC 기본 키로 안 들어가진다(호스트 키는 known_hosts의 192.168.1.112). 여러 키를 시도하는 것은 막혔다.
- 로컬 ffmpeg 9에는 -vsync가 없어 -fps_mode passthrough, 단말 ffmpeg 4는 -vsync 0. Windows scp는 C:/ 경로를 호스트로 읽으니 상대 경로로 올린다.

In the code: docs/deliverables/YT정상정차격자_20261211/tools/cmp_video.py(비교 영상), vid/(영상·정상정차_비교.html·run_236.sh·c173/run_173.sh).
