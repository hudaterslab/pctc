---
title: "Flat cones under container corners cannot be seen by the side cameras, so image enhancement and seating-tilt checks were dropped"
author: Dhkim
date: 2026-11-02
branch: cone_ng_send
cost: { minutes: 21, tokens: 129556 }
id: l-72d7f529
scope: repo
status: active
src: agent
touches:
  - multi_event_port.py
---

## Decided
Flat ("납작") cones on the bottom corner castings are not detectable by appearance from the current side cameras (230/231). Detection needs a different camera view (low angle at chassis height toward the hover zone, inner twin-lift corners visible, about 4-5 mm/px at the corner), not a model or preprocessing change.

## Tried and ruled out
- Image enhancement before the cone model (LightCraft shadows/exposure/clarity/dehaze/texture, OpenCV CLAHE): brighter, but no new structure between with-cone and after-removal frames. Video is 2.2 Mbps H.264 4:2:0, backlit, and the corner underside is in shadow. Lifting shadows only enlarges compression blocks.
- Before/after comparison at the known corner (frames aligned on container lettering): no difference beyond 1-2 px registration error. The light-gray L shape under the SINOKOR inner corner is container structure, not the cone (same shape before and after removal at the same height).
- Seating-tilt signal (one end raised by the cone after landing): tracking precision is fine (±0.2 px at rest), but the user confirmed the inner corners of a twin lift do not rest on the trailer chassis, so a cone there does not lift the container.

## Watch out
- Scale near the corner is about 11-15 mm/px at 1920x1080. The corner casting is 10-16 px, and a 2-3 cm cone protrusion is about 2 px. The cone pipeline already crops corners at native resolution and upscales 2x to 1280x720, which adds no information.
- Ground truth: 230/14-37-31.mp4, SINOKOR right (inner) bottom corner on the camera side, removed during the re-lift at about 507 s. Another candidate is 231/14-57-31 at 07:46, mostly hidden by the "03" booth.

In the code: multi_event_port.py `_cone_corner_roi`, `_cone_crop_canvas`, `ConeNgDetector`. Evidence and notes: D:\납작콘 영상\frames\230_14-37-31\ (연구노트_납작콘.md, evidence\).
