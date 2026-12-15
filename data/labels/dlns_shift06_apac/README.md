# DLNS Shift #06 APAC finals: AUSKR vs Team Focus

Event labels for `tools/extract_events.py`, in the format of [docs/labeling.md](../../../docs/labeling.md). The VOD itself is not in the repo.

| Map | Match ID | Amber (left) | Sapphire (right) | Winner | Length |
|---|---|---|---|---|---|
| 1 | 152324662 | AUSKR | Team Focus | Team Focus | 43:11 |
| 2 | 152343093 | AUSKR | Team Focus | Team Focus | 33:57 |

## How these were made (draft, 2026-12-15)

- **Objectives, mid boss and first blood** come from the deadlock-api timelines of each match. That makes team, lane and game time exact. Each row's `note` says which API record it came from and which hand label (if any) it matches within 20 s.
- **VOD times** are the API game time plus the VOD-to-clock offset, measured from the on-screen clock in the hand-labeled screenshots. A pause shifts the offset during each map:
  - map 1: 949 s up to 11:00, 959 s from 13:11
  - map 2: 4555 s up to 15:16, 4584 s from 20:28
  
  Rows marked "VOD time uncertain" fall inside a pause window and may be off by about 10 s.
- **Urns and rifts** are not in the API. They keep the hand-labeled time and are marked `TODO set team`. The extraction script refuses the file until these 10 rows have a team.

## Review checklist

- [ ] Fill in `team` for the 10 `TODO` rows (urn and rift). If an urn was contested but never delivered, delete the row.
- [ ] Check the hand label `left_outer_guardian` (map 1, 8:08 on the clock). No guardian fell within 20 s; the nearest are left at 7:22 and right at 8:54, and both are in this file from the API.
- [ ] Spot-check a few frames after extraction, especially the "VOD time uncertain" row.
