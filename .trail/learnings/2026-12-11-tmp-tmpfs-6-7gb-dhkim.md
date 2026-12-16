---
title: "탑 단말의 /tmp는 메모리 위 디스크(tmpfs 6.7GB)라 큰 파일을 두면 현장 앱 메모리를 잡아먹는다"
author: Dhkim
date: 2026-12-11
branch: main
cost: { minutes: 37, tokens: 128567 }
id: l-db6d3da0
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
  - docs/tools/autolabel/v3_person_fix.py
  - docs/tools/autolabel/v3_person_apply.py
  - docs/tools/autolabel/v3_site_relabel.py
  - docs/tools/autolabel/v3_rf_fetch.py
  - docs/tools/autolabel/v3_build_ds.py
  - docs/tools/autolabel/gt_size_fix.py
  - docs/deliverables/헤드압착시험_3호기_20261211/v3check/mk_names.py
  - docs/deliverables/헤드압착시험_3호기_20261211/v3check/mk_jobs.py
  - docs/deliverables/헤드압착시험_3호기_20261211/v3check/cut_clips.py
---

## Watch out
- 12/12 v3 검증 작업으로 탑 /tmp에 자른 클립·사진(3-2 6.6GB)을 두었다가 3-2 /tmp가 100% 차서 쓸 수 있는 메모리가 1.5GB까지 떨어졌다(4-2도 55%). 현장 앱(cctv_port)은 살아 있었지만 위험했다.
- 탑 단말 /tmp = tmpfs 6.7GB(RAM). 실제 디스크(/)는 66~161GB 여유. 큰 작업 파일은 ~/claude_tmp 같은 홈 디스크에 둔다. 옮길 때는 mv 후 같은 경로로 링크(ln -s)를 걸면 돌던 rsync가 그대로 이어진다.

## Decided
- 이벤트 클립 mp4(CCTV_EVENT_ALERT/events/.../videos)는 상자·격자·글자가 그려져 있어 모델 검출에 못 쓴다. 같은 구간은 원본 녹화(local_recordings, 173 top_yt_rec_*)에서 자른다.

In the code: docs/deliverables/헤드압착시험_3호기_20261211/v3check/(cut_clips.py, extract_0p2.sh, det_clip.py: 입력 해상도를 ffprobe로 읽게 고침 — 1920x1080 고정이면 1280x720 클립을 어긋나게 읽음), docs/tools/autolabel/extract_at.py.
