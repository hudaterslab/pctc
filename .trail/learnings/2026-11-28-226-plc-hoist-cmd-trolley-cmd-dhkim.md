---
title: "226 화면에서 들린 짐은 소실점을 중심으로 커지며 퍼져 보인다. 호이스트 값이 작을수록 높고, PLC의 hoist_cmd·trolley_cmd는 깜빡여서 판정에 쓸 수 없다"
author: Dhkim
date: 2026-11-28
branch: fix_receiver_seaside
cost: { minutes: 28, tokens: 565339 }
id: l-cfd23a52
scope: repo
status: active
replaces: l-5e51df06
src: agent
---

## Decided
- 11/28 2호기 226, 모델 없이 초록 짐 색으로 쟀다(적하 19건, 414x736 기준). 호이스트 H는 작을수록 높다. 크기 s(H) = (H_기준+1200)/(H+1200)(R² 0.99)이고, 짐은 소실점 (x≈−14, y≈469)을 중심으로 퍼진다. 가로 x ≈ −14 + s(H)·(a + q·T)이고, 착지 높이에서 q는 약 0.2 px/T단위다. 바닥 기준점은 T 3178~3215 하나뿐이라 다른 차선 값은 외삽이다.
- 정렬이 완벽해도 착지보다 약 400 위에서 0.5w, 700 위에서 1.0w만큼 옆으로 밀려 보인다(w≈62px). 그래서 cross 이탈 오알람 위험이 있고, 호이스트 높이 조건만으로는 막지 못한다.
- 진짜 잠김은 "twistLock이고 잠근 뒤 H가 150~200 넘게 줄어든 적이 있음"으로 가른다. 깜빡임 6건이 모두 빠지고 운반 19건은 모두 남는다.
- 차선 표시 x는 갠트리가 움직여도 그대로다(±1px). 차선 번호 글자 간격은 차선 폭이 아니다.

## Watch out
- hoist_cmd·trolley_cmd는 잠금 한 번에 4~41번 깜빡인다. gantry_cmd도 갠트리 이동 중 1~2초마다 깜빡인다. 단계는 위치값 변화로 나눠야 한다. ConeNgGroup.hold_for_gantry는 false→true 때마다 리셋하니, PLC를 켜는 콘 단말에서는 확인이 필요하다.
- H·T 단위는 cm로 추정했을 뿐이다. "T가 클수록 바다 쪽"도 확인하지 않았다. PLC는 1초 간격이고 지연은 p50 0.3초다. 트롤리 이동 중에는 80~110px까지 틀리지만, 착지 근처에서는 6px 안이다.
- 226 화면에 들어오는 T는 약 1760~4000이다(높이에 따라 다름).

In the code:
- 분석 자료(로컬 scratchpad, 커밋 안 함): plc_video/cycles_plc.csv, lift_fit_per_cycle.csv. 관련 코드: yt_plc_target·yt_plc_over, _YTUnit.evaluate(cross 이탈).
