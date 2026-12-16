---
title: "After an event the camera thread only does short prep; saving, control-room upload, recording and alarms each run on their own single-worker queue shared by al…"
author: Dhkim
date: 2026-11-25
branch: plc-cps-interface-import-logic
cost: { minutes: 23, tokens: 113721 }
id: l-048a5da3
scope: repo
status: active
src: agent
touches:
  - docs/deliverables/CPS알람_20261125/tests/cps_alarm_test.py
  - CLAUDE.md
  - multi_event_port.py
---

## Decided
- Camera worker thread (inference + logic, one per camera) does only: event log, privacy blur, API image drawing, one audit jsonl line, speeding video check, opening the recording clip. Everything else is handed off.
- Kinds of work run in parallel with each other, but each queue has ONE worker shared by every camera, so work of the same kind is strictly sequential: image save -> image send -> (after 30 s post-record + H.264) video send, always in that order through the same send queue.
- CPS cabin alarm gets its own thread per alarm at detection time and depends on nothing else. The speeding SIP speaker fires only after the image upload succeeds (by design).

## Watch out
- One control-room send queue for all cameras: a slow or down receiver holds each video up to 60 s and each image up to 10 s (no retry), delaying every later send and the speeding SIP speaker behind them.
- Cone NG image send blocks that single send worker up to 3 s waiting for container OCR; speeding uses a done-callback and does not block. 
- Image save queue skips the whole event (save and send) once more than 50 jobs are pending.
- Not measured on a device: whether blur + drawing in the camera thread fits within one frame interval.

In the code: multi_event_port.py IMAGE_SAVER_POOL / EVENT_SEND_POOL / VIDEO_FINISH_POOL / CONTAINER_OCR_POOL (all max_workers=1), submit_event_send, save_event_image_with_mark, _save_and_send_task, _send_event_image_task (container_ocr_api_fields wait, play_site_sound), VideoRecorder.trigger/_queue_video_upload, send_cps_alarm, CameraWorker.run -> Camera._run_logic. Config: container_ocr.api_wait_sec 3.0, video_api.timeout_sec 60, image timeout default 10.
