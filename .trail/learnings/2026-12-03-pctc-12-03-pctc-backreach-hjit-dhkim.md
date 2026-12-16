---
title: "PCTC 저장소는 12/03부터 PCTC 전용: 과속·Backreach·HJIT 현장 고르기를 걷어냈고, 이름만 남은 것은 일부러 둔 것"
author: Dhkim
date: 2026-12-03
branch: refactoring
cost: { minutes: 369, tokens: 4172023 }
id: l-7f89e884
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
  - download.sh
  - install.sh
  - docs/deliverables/피드백재생_20261201/replay.py
  - docs/deliverables/피드백재생_20261201/replay_idle.py
  - CLAUDE.md
---

## Decided
- 12/02 사용자 결정: 리팩토링은 취소하고 pctc 저장소에서 HJIT(인천) 전용 기능(과속·레이더·번호판 읽기, Backreach, 현장 고르기)만 걷어낸다. HJIT 코드는 별도 저장소에 있고, 걷어내기 전 커밋에 태그 `before-pctc-only-20261202`(c2f73d4)를 달았다.
- 이름 바꾸기는 하지 않았다. 재생 결과가 달라졌을 때 원인을 가리기 어렵기 때문이다. 그래서 아래 이름은 PCTC가 쓰는데도 옛 이름 그대로다:
  - `backreach_inference_due`: topdown 추론 횟수 줄이기(YT·해측·안전모·조끼가 씀)
  - `trk_main`·`t_main`·`det_main_v2`: PCTC에서는 늘 비어 있거나 None이지만 반환값·로그·시험에 걸려 있다
  - `hatchCover_mode`: PLC 값 검사 목록에만 남김
- 번호판 모델 `plate.dxnn`과 얼굴 모델은 지우지 않았다. 모든 이벤트 사진의 얼굴·번호판 가리기에 쓴다.
- 마법사 이벤트 메뉴는 1~7로 다시 매겼다(콘, YT 헤드압착, YT 사람 진입, 해측, 트럭출발, 안전모, 조끼). 예전 번호(3=콘…)로 입력하면 다른 이벤트가 들어간다.

## Watch out
- 단말의 옛 cameras.json에 speeding·backreach가 남아 있으면 앱이 경고하고 뺀다(`drop_unknown_events`). 파일이 다시 읽힐 때마다 경고가 다시 나오므로 옛 이벤트를 지워야 멈춘다.
- 예전에는 receiver.site가 없고 주소에 /pctc가 없으면 HJIT로 봤다. 지금은 늘 PLC 수신·캐빈 알람을 켜고, 영상은 activeStreaming true일 때만 보낸다. 12/03 확인: 2호기 ~/pctc·~/pctc_ppe 모두 site pctc, 주소 /pctc/ 형태라 동작이 같다. 3·4호기는 그날 접속이 안 돼 못 봤다.
- 단말 system_config.json에는 옛 키(speeding, backreach, MAIN_V2, plr, radars 등)가 남아 있다. 앱은 무시한다. 지우는 것은 사용자가 배포를 요청할 때 백업 뒤에 한다.
- 시험: plc_logic_test는 Backreach 항목에서 죽어 뒤의 YT 시험이 돌지 않았었다. 12/03에 B01~B05를 지우고 D30 기대값을 앞뒤 1.5배 하차 구역에 맞췄다.

In the code: multi_event_port.py `drop_unknown_events`, `receiver_url_warning`, `RECEIVER_DEFAULT_URL`, `WIZARD_EVENT_MENU`; download.sh `SKIP_MODELS`. 커밋 871b681~abe601b(refactoring 브랜치).
