---
title: "PCTC cabin alarm: the CPS box is the TCP server and our terminal connects per event, sent at detection time rather than after the control-room upload"
author: Dhkim
date: 2026-11-25
branch: plc-cps-interface-import-logic
cost: { minutes: 7, tokens: 71495 }
id: l-7b5d3557
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
  - docs/deliverables/CPS알람_20261125/tests/cps_alarm_test.py
---

## Decided
- Roles were reversed on 11/24 (G-Pans mail, at our CDO's request): the G-Pans CPS terminal runs the TCP server on port 4010; our AI terminal is the client. Per event we connect, send one framed XML (cpsAlarmRequest, CpsAlarm = wav file name), wait a few seconds for cpsAlarmResponse (ResultCode SUCCESS/ERROR), then close. No heartbeat (optional on their side; the server never sends one).
- The alarm fires at detection time, right after the event passes its cooldown/backreach checks, not where the speeding SIP speaker fires (after the control-room upload). The upload path waits on container OCR for cone NG and is skipped by control-room off-hours and failures; a cabin alarm must not depend on those.
- Only the 4 events sent to G-Pans have a default sound: HDS (yt_zone_person) 01, YT head crush 02, cone NG 03, seaside 04. Backreach and speeding have none.

## Tried and ruled out
- 11/23 draft where Hudaters was the TCP server and the CPS connected with a 5 s heartbeat: dropped, because our terminal could not push an alarm to the cabin speaker that way.

## Watch out
- The protocol is still "검토요청" on their side and G-Pans has not said they can test yet; field names may change. All literals are in one function.
- XML is sent on one line (no newlines inside) because the frame ends in CRLF and their reader may be line-based. Responses are parsed by regex: their own example closes cpsInfoResponse with /cpsInfoRequest.
- CpsName/CpsIP are the crane's CPS (e.g. RMQC#102), per terminal. 102 crane's CPS was 192.168.50.100:4010, a different subnet from the 192.168.1.3x terminals; reachability is unchecked.

In the code: multi_event_port.py SYS_CFG "cps_alarm" (host empty = off, PCTC only), cps_alarm_frame / cps_alarm_send / send_cps_alarm, hook next to the second backreach check in the Camera event block. Test: docs/deliverables/CPS알람_20261125/tests/cps_alarm_test.py (also --serve 4010 as a fake CPS server).
