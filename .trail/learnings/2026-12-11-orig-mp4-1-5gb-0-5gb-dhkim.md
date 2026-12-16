---
title: "단말 이벤트 영상 옆에 상자·글자 없는 원본 <이름>_orig.mp4를 같이 남기고(관제로는 그림 영상만), 녹화 메모리가 탑 약 1.5GB·언더 약 0.5GB 늘었다(12/12 8대 배포)"
author: Dhkim
date: 2026-12-11
branch: main
cost: { minutes: 28, tokens: 195983 }
id: l-9178ea32
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/12 사용자 "배포할때 단말기 이벤트 영상 저장할때 원본 영상도 저장하게 해주는것도 포함하여 커밋 푸시 배포", 이어서 "언더 4대에도 배포" → main 5fece00, 12/12 00:13(탑)·00:15(언더) 8대 배포·재시작.
- 녹화기 VideoRecorder.update가 orig(같은 녹화 크기, 그리기 전 화면)를 받아 최근 화면 버퍼와 구간에 함께 두고, 그림 영상과 같은 장수로 <이름>_orig.mp4v.mp4에 쓴 뒤 H.264 <이름>_orig.mp4로 바꾼다. 관제 전송 예약 뒤에 변환한다. meta.json orig_video_path. 콘·해측 4분할용 카메라별 녹화(on_raw_done)도 원본은 카메라별로 따로 마무리한다. 설정 스위치는 두지 않았다.

## Watch out
- 원본 크기는 녹화 크기(추론 프레임 크기)다. 콘 카메라는 원본 해상도가 아니라 가로 1280으로 줄인 화면을 다시 녹화 크기로 줄인 것이다.
- 개인정보 블러는 그림 영상에도 없어 원본도 같다(블러는 관제 사진에만).
- 재시작 직후 앱 RSS: 탑 2.3 → 3.7~3.9GB(가용 6.8~8.2GB), 언더 2.3 → 2.8~2.9GB. 이벤트마다 H.264 변환이 두 번이라(max_parallel 1) 변환 대기가 길어질 수 있다. 보관 정리(14일)는 이벤트 폴더 전체라 원본도 같이 지워진다.

In the code: multi_event_port.py VideoRecorder(update orig·_open_clip orig_path·_write_entry·_close_clip·_clip_fps·_finish_orig·_finish_closed_clip), 메인 루프 c.recorder.update(orig=record_frame_from_display(display_source, ...)). 자체 확인: scratchpad recorder_check.py(4-2 ~/hds_cmp, 그림·원본 21장 1280x720, 원본엔 상자 없음).
