---
title: "multi_event_port.py는 파일 하나로 두되 섹션 하나가 나중 모듈 하나이고, 이벤트별 처리는 Camera가 아니라 판정기 클래스 훅에 둔다"
author: Dhkim
date: 2026-12-10
branch: refactor/one-file-sections
cost: { minutes: 62, tokens: 765013 }
id: l-c27aec48
scope: repo
status: active
src: agent
touches:
  - install.sh
  - multi_event_port.py
  - docs/deliverables/리팩토링_20261210/tools/run_tests.py
  - docs/deliverables/리팩토링_20261210/tools/snapshot.py
  - docs/deliverables/리팩토링_20261210/tools/reorder_sections.py
  - docs/deliverables/리팩토링_20261210/tools/section_check.py
  - docs/deliverables/리팩토링_20261210/tools/verify.sh
  - docs/deliverables/리팩토링_20261210/tests/group_parity_test.py
  - docs/deliverables/리팩토링_20261210/tests/hooks_parity_test.py
  - docs/deliverables/리팩토링_20261210/tests/worker_parity_test.py
---

## Decided
- 12/10 사용자 "우선 1소스 코드로 진행하되 나중에 모듈별로 분리하기 쉽도록", 계획 검토 의견 "클래스 구조 잘 만들고 상속받아 쓰는 형식"(Plannotator v2 승인).
- 파일은 하나로 두고 섹션 20개(# § [n/20] 키 — 제목)를 나중 모듈 순서로 배치했다(config → log → util → infer → plc → container_ocr → receiver_io → media → reader → events_base → 판정기 6개 → registry → camera → wizard → health → app). 각 섹션은 자기보다 앞 섹션만 쓴다.
- 이벤트마다 다른 일은 Camera._run_logic이 아니라 판정기 훅이 정한다: frame_inputs, claim, on_fired, before_save, companions. 입력이 같은 판정기는 SourceFrameDetector(콘·트럭출발), TopdownDetector(YT·해측·PPE)를 상속한다. 묶음은 EventGroup, 주기 스레드는 PeriodicWorker를 상속한다.
- 새 이벤트는 판정기 클래스 하나와 EVENT_REGISTRY 한 줄이면 되고 Camera는 고치지 않는다.
- 최상위 이름은 지우거나 바꾸지 않았다(docs 시험·재생 스크립트 82개가 159개 이름을 쓴다). HJIT 때 이름(backreach_inference_due)도 그대로 두었다.

## Tried and ruled out
- 11/26 설계의 port_cctv/ 패키지로 바로 나누기: 사용자가 이번에는 파일 하나를 원했다. 시험 스크립트가 파일 하나를 임시 폴더로 복사해 불러오므로, 나눌 때 시험 불러오기도 바꿔야 한다.
- onnxruntime을 단말에 늘 설치하기: 앱은 container_ocr.onnx가 있을 때만 onnxruntime을 쓰고, 지금 단말에는 그 파일이 없어 NPU(.dxnn)로 읽는다. 그래서 install.sh는 ONNX 파일이 있을 때만 설치한다.

## Watch out
- 새 코드는 맞는 섹션에 넣는다. 뒤 섹션을 부르면 나눌 때 순환 import가 된다. docs/deliverables/리팩토링_20261210/tools/section_check.py로 확인한다.
- 다른 섹션이 읽는 전역은 global로 다시 묶지 말고 dict 칸에 둔다(PLC_CPS_LATEST, RECEIVER_ACTIVE_STREAMING["on"]).
- gc-002·gc-004 언더는 cctv_port.service로 앱을 돌린다. 옛 install.sh는 여기에 port_cctv_ai를 하나 더 만들었다. 새 install.sh는 만들지 않는다.
- gc-004 언더는 numpy 2.2.6이다(12/10 확인). install.sh를 돌리면 1.26.4로 내린다(옛 스크립트와 같음).
- 3-3 이후(PeriodicWorker, main 클로저 꺼내기)와 install.sh는 PC 비교만 했고 단말 실행은 아직이다.

In the code: multi_event_port.py 섹션 머리말 '# § [n/20]', BaseEventDetector 훅, EventGroup, PeriodicWorker, AppContext, ask_startup. 브랜치 refactor/one-file-sections(b520885..7b9f210). 도구·비교 시험: docs/deliverables/리팩토링_20261210/(README.md).
