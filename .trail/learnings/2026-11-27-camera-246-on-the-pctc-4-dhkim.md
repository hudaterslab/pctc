---
title: "Camera 246 on the PCTC 4 crane is a zoom-only bullet that reports its zoom, so it can be set by absolute value unlike the side cameras"
author: Dhkim
date: 2026-11-27
branch: refactory
cost: { minutes: 1, tokens: 2302 }
id: l-7d986a84
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
- 192.168.1.246 on gc-004's camera network is a Hanwha XNO-6123R bullet (firmware 2.24.00, checked 11/27). It is not in gc-004 cameras.json yet, so multi_event_port.py does not use it.
- Optical zoom 1.00~12x with absolute, relative and query zoom (ptzcontrol absolute Zoom=1~12, ActualZoomPulse 0~1311). On 11/27 it sat at Zoom=1.00 (wide end). Up to 300 presets, Home supported, no presets saved yet.
- No pan/tilt (PTZSupport RealPTZ False, ZoomOnly True). Changing where it points means turning the bracket by hand.
- Image rotate 0/90/270 and horizontal/vertical flip are supported (image.cgi flip submenu); all off on 11/27. Digital zoom exists (max 2x) but is off.

## Watch out
- Do not use the step-counting method of the side cameras (240~243) here; this model answers ptzcontrol query Zoom directly.
- In the code: read via cam_zoom.api(ip, "ptzcontrol.cgi?msubmenu=query&action=view&Channel=0&Query=Zoom") on gc-004 ~/pctc. Query=Zoom,ZoomPulse returns error 604.
