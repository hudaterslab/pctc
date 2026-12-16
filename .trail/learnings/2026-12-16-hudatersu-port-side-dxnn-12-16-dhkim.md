---
title: "허깅페이스 HudatersU/port의 side.dxnn은 12/16부터 PCTC 7클래스 side_full7이다(사용자 결정, 옛 5클래스는 리비전 33018cf7)"
author: Dhkim
date: 2026-12-16
branch: main
cost: { minutes: 11, tokens: 33985 }
id: l-55d4d182
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
  - download.sh
---

## Decided
- 12/16 사용자 "기존 사이드 덮어": HF HudatersU/port side.dxnn을 언더 4대가 12/14부터 쓰는 7클래스 side_full7(sha256 a19bc9d7…, md5 0f48e474…)로 덮어썼다(HF 커밋 974135ed). 같은 파일을 side_full7_640x384.dxnn 이름으로도 올려 두었다(33018cf7).
- 원본은 173 /media/raid_share/ai_models/dxnn_compile/side_full7_640_dxnn/compiled_raw/side_full7_640x384.dxnn. 업로드는 173의 HF 쓰기 토큰으로 했다(이 PC HF_TOKEN은 읽기 전용).

## Watch out
- 옛 5클래스 side_a1(sha256 8c5202a0…)은 리비전 33018cf7에 있다. 되돌리기: HF_REVISION=33018cf7aa0de0fa6aea20aa8218bdec224893c8 bash download.sh.
- 탑 4대는 아직 5클래스 side.dxnn이다. download.sh를 돌리면 7클래스로 바뀌지만 탑 앱은 SIDE를 올리지 않는다.
- 같은 HF 저장소를 HJIT 설치가 받는다면 그쪽 side.dxnn도 7클래스로 바뀐다(확인 안 함).
- 12/16 조사: hanjin_cctv_v2.dxnn(8대)·ppe3_crop_v8s_320.dxnn(언더)은 쓰는데 HF에 없다(173에 같은 파일). 언더 plate.dxnn(a8d2a849)과 topdown.dxnn(7d747e55)은 HF와 내용이 달라 언더에서 download.sh를 돌리면 HF 것으로 바뀐다.

In the code:
- download.sh는 SKIP_MODELS를 빼고 HF의 모든 .dxnn·.onnx를 받고, sha256이 다르면 옛 파일을 _bak_날짜로 남기고 바꾼다.
