---
title: "226 topdown 모델은 스프레더는 거의 다 잡지만, 일반화물 YT의 헤드(34%)와 빈·반 샤시(20%)를 잘 못 잡는다. 그래서 영상만으로는 YT 감시가 켜지지 않는 경우가 많다"
author: Dhkim
date: 2026-11-28
branch: fix_receiver_seaside
cost: { minutes: 28, tokens: 565339 }
id: l-fd134811
scope: repo
status: active
src: agent
---

## Decided
- 11/28 2호기 226 작업 사진 181장(30초 간격)에 사람이 정답을 붙여 한 장씩 셌다(점수 기준 0.25, 추적 없음). 검출률은 스프레더 98%, 컨테이너 62%, YT 헤드 57%, 빈·반 샤시 20%였다. YT 헤드는 컨테이너 실은 YT에서 100%, 일반화물 실은 YT에서 34%였다(헤드와 짐이 VEHICLE 하나로 잡힘). 일반화물 밑 반 샤시는 0/11이었다.
- 위쪽에 옆면이 보이는 파란 컨테이너는 0/17이었다. 20ft 두 개는 C40 하나로 잡혔다(4쌍). 일반화물은 차량 47%, 없음 42%, 탱크 9%로 제각각이다.

## Watch out
- 일반화물 적하에 치우친 하루치이고, 표준 컨테이너 양하 장면은 없다. 사진은 녹화 파일을 줄여 만든 것이라 앱 입력과 비트 단위로 같지 않다.
- YT 감시는 헤드와 빈·반 샤시 짝이 있어야 시작한다. 그래서 샤시 20%가 감시 누락의 주원인이다. PLC로 감시를 켜는 설계를 검토 중이다(11/28).

In the code:
- PL64 ~/qa_20261128/stats(stills 974장, detections.csv, labels.txt, stats.py). 관련 코드: YTDischargeMonitor.update(샤시 없으면 unit 없음), _YTUnit.update_arming.
