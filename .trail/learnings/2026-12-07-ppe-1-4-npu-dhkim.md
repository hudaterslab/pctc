---
title: "PPE 미탐은 알람 사진으로 못 보므로, 같은 크레인 탑 단말이 측면 카메라를 1시간 단위로 녹화하고 앱 모델로 사람마다 판정을 남겨 크롭 묶음 사진으로 판독한다(4호기 NPU 속도 기록과 다른 내용)"
author: Dhkim
date: 2026-12-07
branch: main
cost: { minutes: 1, tokens: 7726 }
id: l-4c55636c
scope: repo
status: active
src: agent
---

## Decided
- 12/07 사용자: "1시간 단위 레코딩(영상과 모델 infer정보등)이 필요하다면 기록 해도되. 단 용량에 무리가 가지않도록". 알람 사진으로는 정탐·오탐만 보여 미탐용으로 docs/tools/miss_watch.py를 만들었다.
- 녹화·분석은 탑 단말에서 한다(같은 크레인 카메라 망, NPU 59도·여유. 4호기 언더는 NPU 90도라 더 안 씀). 매시 2분 cron이 측면 4대를 다음 시 1분 30초까지 -c copy로 저장, 10분마다 cron이 다 찍힌 시간을 3초마다 키프레임 한 장씩 앱 코드(탑 ~/pctc/multi_event_port.py 복사본)와 언더 안전모·조끼 설정(언더 system_config.json의 models·event_config·model_confidences만)으로 본다. 사람마다 안전모·조끼 판정 이유(model_eval.py app_filter와 같은 순서)와 원본 크롭을 남기고, 앱 판정별(미착용·판정 안 함·착용) 8x5 묶음 사진을 만든다. 개발 PC는 --collect로 rows.jsonl·묶음 사진만 가져온다(영상·낱장 크롭은 단말에 남음).
- 용량: ~/miss_watch/rec가 30GB를 넘으면 분석 끝난 시간 영상부터 지우고, 디스크 85% 넘으면 녹화 안 함. 12/07 밤 측면 4대 1분 25MB(시간당 약 1.5GB, 낮에는 몇 배).
- 12/07 18:31 4-2에 켬. 2-2는 2호기 언더 조끼 모델(ppe_v8m_reviewed 127MB)이 없어, 3호기는 언더가 안 닿아 아직 안 켬.

## Watch out
- RTSP를 조각 mp4로 저장한 파일은 ffprobe frame pts_time이 비어 있다. best_effort_timestamp_time을 쓴다.
- 판정은 한 장 기준이다(이어서 1초·누적 시간·착용 기억·쿨다운은 안 봄). 실제 알람 여부는 언더 이벤트 기록(ppe_watch.py)과 시각으로 맞춘다. 녹화 시작 시각은 ffmpeg를 띄운 시각이라 1~2초 어긋날 수 있다.

In the code: docs/tools/miss_watch.py(record·analyze·prune, --deploy <탑> [--cron], --collect), 단말 ~/miss_watch(cams.csv chmod 600, app/system_config.json, rec/, out/<YYYYMMDD_HH>/rows.jsonl·sheets/), 결과 docs/deliverables/미탐감시/.
