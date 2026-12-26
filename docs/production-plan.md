# Production plan

## Problem

How might we turn WallVision from a convincing demo into a tool whose numbers can be trusted and that
anyone can run with one command?

**For:** students and engineers who learn radar processing, and people who judge the project by its
code. **Success means:** every number on screen is measured from the signal, tests prove it, and a
fresh computer runs it with `docker compose up`.

## What the audit found

Each of these was reproduced with the old code before it was fixed.

| Finding | Evidence |
|---|---|
| Uploads showed invented vital signs | A capture of a still object "breathed" at 14.1 BPM with a heart rate of 66.2 |
| Velocity had the wrong sign | A target at +3 m/s was shown at −3.09 m/s |
| Near targets were invisible | Nothing was found at 0.5 m or 1.0 m |
| CFAR ignored its false alarm rate | 0 alarms where the setting asked for 1 in 100 |
| Rates outside the usual were wrong | 38 BPM with deep breaths was read as 10 BPM |
| A heart rate without a heart | 60.4 BPM with the heartbeat switched off |
| Upload ignored the capture shape | The form's chirp and sample counts were never sent |
| Old live results hid newer ones | A simulation after a live run did not change the picture |
| Invalid upload settings crashed | HTTP 500 |
| Processing blocked the server | Up to 2.6 s without an answer to anyone else |

## Directions considered

1. **Harden the outside only:** containers, CI and documentation around the existing code. Quick, but it
   would have packaged wrong results.
2. **Correct the measurements first, then harden.** Chosen.
3. **Turn it into a multi-user product** with accounts and history. Nobody has asked for that yet, and it
   would hide the signal processing, which is the point of the project.

## Phases

| Phase | Name | Done when |
|---|---|---|
| 9 | Signal processing | Tests recover range, velocity and rates from known scenes, and noise gives nothing |
| 10 | Production API | Limits, logs and metrics exist, and REST and WebSocket share one pipeline |
| 11 | Dashboard | One state for all runs, reconnects, works on a phone and with a keyboard |
| 12 | Containers and CI | One command starts everything, and CI tests the running stack |
| 13 | Documentation | README with diagrams and real screenshots |

## Not doing, and why

- **Accounts and a database.** A run is finished in under a second and can be repeated.
- **Several receive channels.** This needs angle estimation, a project of its own.
- **A wall model.** See the limitations in the README.
- **Kubernetes manifests.** Two containers do not need them.

## Assumptions still to validate

- [ ] The capture formats match real boards. They follow TI's documentation and are tested with synthetic
      files only. Test: process a recording from a DCA1000.
- [ ] The detection limits for vital signs suit real people. Test: compare with a reference sensor.
