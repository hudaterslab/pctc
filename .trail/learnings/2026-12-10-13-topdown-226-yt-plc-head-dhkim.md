---
title: "13클래스 topdown은 226 왼쪽 차선에서 YT 샤시 앞쪽 일부를 따로 빈·반 샤시로 잡아, PLC 방식 헤드 안 보임(head_unseen_overhang) 헤드압착 오탐을 낸다(12/10 배포 직후 15분에 4건)"
author: Dhkim
date: 2026-12-10
branch: main
cost: { minutes: 1, tokens: 5344 }
id: l-f8ed44ec
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 12/10 사용자 "현 배포부터 오탐 발생한거 검토 YT 헤드압착". 15:27 배포 뒤 15:43까지 헤드압착은 2-2(226)에서만 4건(15:29:25, 15:32:30, 15:34:14, 15:38:40), 1-2·3-2·4-2는 0건. 사진 판독 4건 모두 오탐: 헤드(흰 운전석 553·556·557)는 화면 맨 위, 짐은 샤시 뒤쪽에 정상 착지·들기.
- 4건 모두 이유 head_unseen_overhang, 상자 [335,53,428,253](YT7, 15:28:49 "빈·반 샤시만, 헤드 못 봄"으로 감시 시작해 계속 남음). PLC F(예 [330,240,468,467])가 이 상자 아래 끝에 13px만 걸려도 "샤시에 걸림"으로 보고, head_end "bottom"이라 F 아래 끝 - 상자 아래 끝 = 214~311px ≥ 기준 23px로 울림.
- 근거(226 이벤트 .infer.jsonl, 차선 B 가운데 x 280~480): 옛 9클래스 8개 파일 2759프레임에서 위쪽 짧은 샤시 상자(y1<120, y2<300) 0프레임, 빈·반 샤시 12개. 새 13클래스 5개 파일 2597프레임에서 335프레임, 빈·반 샤시 622개. 헤드 검출 비율은 비슷(73% → 68%). 배포 전 14시간 낙하 292번 중 헤드 안 보임 검사 1번(기준 넘은 것 0), 배포 뒤 낙하 6번 중 6번.

## Watch out
- 226 차선 B(왼쪽) YT는 헤드가 화면 위쪽이다. head_end "bottom"은 12/05 차선 A 154건(헤드 아래쪽) 기준이라 차선 B와 맞지 않는다(카메라 하나에 값 하나).
- 헤드 안 보임 검사는 F와 샤시가 1px만 겹쳐도 들어간다(_YTUnit.check_drop). 짐이 거의 샤시 밖에 내리는 것은 다른 YT에 내리는 경우가 대부분이다.
- 다른 탑(영상 방식)에서도 같은 짧은 샤시 상자가 생기는지는 확인 안 했다(15분 동안 헤드압착 0건일 뿐).

In the code: multi_event_port.py _YTUnit.check_drop(head_unseen_overhang, head_end), 2-2 ~/pctc/cameras.json 226 plc_drop.head_end "bottom". 판독 사진(약 280KB)은 개발 PC scratchpad yt226/에만 있음.
