---
title: "새 side 모델 side_data3(7클래스, 12/10 shpark)을 기존 side.dxnn과 같은 640x384 절차로 dxnn으로 만들어 173에 두었고, 아직 단말·허깅페이스에는 안 올렸다"
author: Dhkim
date: 2026-12-11
branch: main
cost: { minutes: 12, tokens: 140022 }
id: l-6c08d348
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
  - install.sh
  - README.md
---

## Decided
- 12/11 사용자: "side_data3_only_20261210 best.pt 사이드 모델이야 dxnn으로 변환해서 가지고있어줘". 변환만 하고 보관한다(배포·HF 업로드 안 함).
- 절차는 지금 HF side.dxnn(side_a1_640_dxnn, 11/23)과 같다: 640x384 입력(uint8 NHWC [1,384,640,3]), raw 출력(PPU 없음), dx-com 2.4.1 opt 0, EMA 1,000장(이 모델 train.txt에서 seed 20261027), 173 GPU 1. dxnn 형식 8이라 단말 DXRT 3.3.2에서 열린다.
- 결과 sha256 9786697e…6e93, 11,680,163바이트, 출력 [1,11,5040].

## Watch out
- 7클래스(container, tank, spreader, person, YT_HEADER, shelter, chassis)다. 0~4는 기존 5클래스와 순서가 같아 side.dxnn 자리에 이름만 바꿔 넣으면 되지만, 앱 SIDE_CLASS_NAMES가 5개라 shelter·chassis는 model_confidences.SIDE에 없어 버려진다. 쓰려면 이름표와 점수 기준을 더해야 한다.
- 학습은 imgsz 640 정사각(rect false)인데 dxnn은 384x640으로 뽑았다(기존 side와 같음). NPU INT8 정확도는 단말에서 안 돌려 봤다.

In the code: 173 /media/raid_share/ai_models/dxnn_compile/side_data3_640_dxnn/(build_dxnn_side_data3.py, run_dxnn_side_data3.sh, README.md, compiled_raw/side_data3_640x384.dxnn). multi_event_port.py SIDE_CLASS_NAMES, model_confidences SIDE.
