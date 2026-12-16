---
title: "현장 Hanwha 카메라에서는 GStreamer 하드웨어 수신이 시작하자마자 실패해 모든 카메라가 CPU 디코딩으로 돈다(4호기 11/27)"
author: Dhkim
date: 2026-11-27
branch: fix_receiver_seaside
cost: { minutes: 27, tokens: 95804 }
id: l-e4c7269a
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 4호기(gc-004, i3-1215U, GStreamer 1.20.3, VA-API iHD 정상)는 11/25 로그부터 7대 모두 mode=opencv_ffmpeg_cpu였다. 하드웨어 디코딩(vah264dec) 자체는 된다. 앱이 만드는 GStreamer 명령의 두 단계가 실패한다.
  - 원인 1, 프레임 수 제한: `videorate drop-only=true max-rate=10`이 `gst_video_rate_push_buffer: assertion failed: (GST_BUFFER_DURATION_IS_VALID (outbuf))`로 gst-launch를 죽인다. 카메라 H.264에 프레임 속도 정보가 없을 때(h264parse caps framerate=0/1) 생긴다. 4호기 240~243, 246이 해당한다. 245(15/1), 247(30/1)은 프레임 속도가 있다.
  - 원인 2, 크기 줄이기: vah264dec(새 va 플러그인) 출력을 vaapipostproc(옛 gstreamer-vaapi)로 줄이면 오류 없이 프레임이 0장이다. 같은 크기면 된다. 해측처럼 출력 가로 720으로 줄이는 카메라(245·247)가 해당한다. va 쪽 vapostproc는 1.20.3에 없다.
- 시험에서 되는 조합: `vah264dec ! videorate ! video/x-raw,framerate=10/1 ! videoconvert ! videoscale ! video/x-raw,format=NV12,width=W,height=H`. 240·246·247 모두 20초에 약 190장(초당 10장)이 나왔다.
- 20초 CPU 시간(user+sys): 240(1080p 15fps)은 고친 GStreamer 8.9초 대 ffmpeg CPU 디코딩 11.7초, 247(30fps)은 5.7초 대 19.1초, 246(1080x1920)은 고친 GStreamer 12.5초였다.

## Watch out
- 146 시험 단말은 173 서버 시험 스트림(프레임 속도 있음, 콘 1920 그대로)이라 이 두 문제가 드러나지 않았다.
- 2호기(같은 i3-1215U·드라이버)는 콘 220~223만 원인 1로 CPU 디코딩이었고, 해측 224·225·227은 옛 명령(vaapipostproc 축소)도 됐다. 같은 장비인데 4호기 245·247만 원인 2가 난 이유는 모른다. 새 명령은 2호기 220·224에서도 초당 10장이었다.
- 고친 뒤(c128c39) 4호기 7대 모두 mode=gstreamer_pipe_nv12. CPU 95.6% → 79.5%(재시작 2분 뒤 한 번 잰 값), 해측 ai_fps 6~7.5 → 9.6, 콘 8.5~9.3 → 9.6~10.3.
- 실패 이유는 앱 로그에 안 남는다. gst_stderr_lines에 모으지만 "GStreamer에서 영상 프레임을 받지 못했습니다(no_frame_before_exit)" 경고에 넣지 않는다. 손으로 같은 명령을 돌려야 보인다.
- 고정 속도 videorate(drop-only 없이)는 카메라가 목표보다 느리면 같은 그림을 복제해 목표 장수를 채운다. 4호기 카메라는 모두 15fps 이상이다.
- gst-launch가 assertion으로 죽을 때 apport 덤프가 생긴다. /var/crash/_usr_bin_gst-launch-1.0.1000.crash(11/27 11:13)가 남아 있어 그 뒤로는 건너뛴다.

In the code:
- FrameReader._gstreamer_cmd(videorate 단계, vaapi 분기의 vaapipostproc), _select_gstreamer_decoder(vah264dec 우선), _run_gstreamer_pipe(no_frame_before_exit 경고).
- 단말 재현: cameras.csv 그 카메라 줄 URL로 `gst-launch-1.0 rtspsrc ... ! rtph264depay ! h264parse ! <디코더·단계> ! fdsink fd=1 | wc -c`를 timeout으로 돌려 바이트를 프레임 크기(W*H*3/2)로 나눈다. 출력의 RTSP 계정은 sed로 가린다.
