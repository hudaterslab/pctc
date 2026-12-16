---
title: "사내 GitLab에 푸시하면 몇 초 안에 GitHub(hudaterslab/pctc, 공개 저장소)로 자동으로 따라 올라가니 GitHub에 따로 푸시하지 않는다. 실빔 카메라 수정은 main 985ae49에 넣어 언더 4대가 깨끗해졌다(12/10)"
author: Dhkim
date: 2026-12-10
branch: main
cost: { minutes: 1, tokens: 2462 }
id: l-cc2c5630
scope: repo
status: active
replaces: l-d7e54780
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/10 사용자 "깃 푸시는 왜 안되는건지 다시 확인": GitHub 직접 푸시는 할 필요가 없다. GitLab 푸시 뒤 GitHub 기록(activity)에 shpark-hudaters 계정으로 같은 커밋이 2초~1분 안에 올라온다(072fc74 GitLab 16:52 → GitHub 16:52:14, 985ae49 커밋 17:07:52 → GitHub 17:08:02, exp 브랜치 생성도 같음). GitLab 미러로 보인다.
- 개발 PC에서 GitHub 주소로 직접 푸시가 안 된 이유: (1) Claude 자동 모드 검사가 막음(설정된 원격이 아닌 외부 주소로 사내 코드를 보냄), (2) hudaterslab/pctc는 공개(public) 저장소, (3) PC의 GitHub 로그인(dhkim-cell)은 이 저장소 push 권한이 없음(gh api permissions push false).
- 12/10 사용자 "커밋해서 병합하고 코드 들어가는 위치 잘 잡아서 정리": 언더 4대에만 있던 실빔 카메라 수정(이벤트 없는 카메라도 켜서 화면·관제 ROI 사진만)을 main 985ae49로 커밋. 8대 모두 985ae49로 ff, 언더는 로컬 수정을 버림(백업 ~/pctc_uncommitted_20261210_before_072fc74.patch). 동작이 같아 재시작 안 함. 탑 4대는 이벤트 없는 카메라가 없음.
- 072fc74(화면 표시 정리)는 12/10 16:54~17:00 8대에 올리고 다시 켬(90초 뒤 오류 0, 약 10fps).

## Watch out
- GitHub가 공개 저장소라 main에 넣는 것은 모두 공개된다(관제 주소·사내 IP 기본값 포함). 비밀번호·토큰은 절대 넣지 말 것.
- 이제 언더도 깨끗해서 배포 때 stash가 필요 없다. 언더 1·3 origin은 GitLab이라 현장에서 fetch가 안 되니 GitHub 주소나 번들로 받는다.

In the code: multi_event_port.py main() 카메라 불러오기(`if not conf: continue`, make_camera)와 GUI 루프(`if not connected or fr is None or not c.events:` 안 live 화면), CameraWorker.run(이벤트 없는 카메라는 추론 없이 프레임만 넘김).
