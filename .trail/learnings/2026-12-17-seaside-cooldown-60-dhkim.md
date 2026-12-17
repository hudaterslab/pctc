---
title: "해측 추락 쿨다운은 카메라별·묶음 모두 60초가 맞다(12/17 사용자 확인). 12/07에 정한 600초는 더 쓰지 않는다"
author: Dhkim
date: 2026-12-17
branch: main
id: l-0d2be252
scope: repo
status: active
replaces: l-d0fb1fec
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/17 사용자: 해측 쿨다운은 60초가 맞다. 탑 4대 단말 설정은 이미 카메라별·묶음 모두 60초였고, 코드 기본값만 600초로 남아 있어 60초로 맞췄다. 새로 설치하거나 설정을 다시 만든 단말이 600초로 돌아가지 않게 하려는 것이다.
- 같은 자리 다시 알람 안 함(repeat_forget_sec 600초)은 쿨다운과 별개라 그대로 둔다. 볼라드 반복 알람은 이것이 막는다.

## Watch out
- 단말 값이 600초에서 60초로 언제 왜 바뀌었는지는 기록을 찾지 못했다(12/09 이후 알람은 1분 간격).
- 단말 system_config.json 값이 코드 기본값을 덮는다. 개발 PC에서도 저장소 폴더에 남은 system_config.json이 기본값을 덮으니, 기본값 시험은 코드만 빈 폴더에 복사해 돌린다.

In the code: multi_event_port.py load_system_config의 SEASIDE_PERSON_EVENT cooldown_sec, SEASIDE_DEFAULT_CONFIG group_cooldown_sec, SeaSideGroup.claim.
