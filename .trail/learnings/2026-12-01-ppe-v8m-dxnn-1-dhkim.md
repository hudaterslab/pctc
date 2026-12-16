---
title: "측면 카메라 PPE 단말 모델 교체 전 확인: 맨머리 클래스가 거의 안 나오고, 새 v8m 모델은 dxnn이 없고, 1클래스 조끼 모델은 앱 조끼 자리에 바로 안 들어간다"
author: Dhkim
date: 2026-12-01
branch: fix_receiver_seaside
cost: { minutes: 3, tokens: 49660 }
id: l-22efca37
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/01 9월 측면 집계(142·143·145·146)에서 쓴 모델은 173 GPU 오프라인 집계용이며 단말 모델 선정 결론이 아니다. 단말 2·3호기 PPE는 지금 있는 hanjin_cctv_v2·helmet_260622·vest 조합으로만 올릴 수 있다.

## Watch out
- 맨머리(head·no_helmet)가 측면 영상에서 거의 안 나온다: 키 60px 이상 사람 150,729건 중 ppe_v8m_reviewed head 0.25 이상 0건, 안전모가 애매한 사람 9,501건 중 helmet_260622.pt Head 0.5 이상 48건. 앱 안전모 이벤트는 no_helmet 검출로 내므로, 이 영상 기준으로는 거의 안 날 수 있고 정확도는 평가하지 못했다.
- 01_PPE/helmet_260622.pt는 3클래스(Helmet·Head·Person)인데 앱은 helmet_260622.dxnn을 2클래스(helmet·no_helmet, ppu)로 읽는다. 이름만 같고 가중치가 다를 수 있어 .pt로 잰 수치를 단말에 그대로 옮기면 안 된다.
- 1클래스 조끼 모델(vest_v8m_allcolors_reviewed, vest=0번)은 앱이 VEST_CLASS_NAMES.index("vest")=3번을 찾아서 코드 수정 없이 vest.dxnn 자리에 못 들어간다(11/30 학습 기록의 "바로 들어간다"와 다름). ppe_v8m_reviewed는 5클래스 순서가 같아 자리에는 맞지만 v8m이라 무겁다.
- ppe_v8m_reviewed·vest_v8m_allcolors_reviewed는 .dxnn 변환본이 없다. 173에 있는 조끼 dxnn은 11/29 vest5 v8s 계열뿐이고, helmet_260622는 .pt만 있다.
- ppe_v8m_reviewed는 흰 안전모를 자주 놓친다(이벤트로 쓰면 미착용 오알람).

In the code:
- multi_event_port.py: HELMET_CLASS_NAMES = ("helmet","no_helmet"), VEST_CLASS_NAMES = ("helmet","head","person","vest","lowerbody"), NoVestDetector.VEST_ID, SYS_CFG model_confidences HELMET 0.5/0.5, VEST vest 0.4, model_output_formats HELMET ppu, VEST yolo.
- dxnn: /media/raid_share/ai_dataset/dataset_platform/dhkim/261129_vest_dhkim/dxnn/{vest5_v8s_640,vest5_v8s_ep8,vest5_v8s_ft_side}/compiled_raw/*.dxnn
- 수치: ppe_side_0915/raw(ppe 1920·vest 1280 전체), raw_helmet(애매 프레임 7,322장 helmet_260622.pt 1920), raw_smoke(60장에 1장, 640/1280/1920).
