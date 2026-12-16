# Ingest fixtures

`registry/` is a small, structurally valid registry for the ingest tests in `tests/ingest/`.
Every game starts as `pending_api` with no fetch state. The fake API in the tests serves the
real payloads in `tests/fixtures/matches/` for:

| Game | Match | Expected after one sync |
|---|---|---|
| `ns-week-01-na-finals-g1` | 38787362 | `eligible` |
| `ns-week-01-na-finals-g2` | 38788265 | stays `pending_api` (the fake API answers 404) |
| `open-1-m85619599` | 85619599 | `eligible_no_sides` (served as a copy of 38787362 with its id changed) |
| `shift06-apac-finals-g1` | 152324662 | `eligible` |
| `shift06-apac-finals-g2` | 152343093 | `eligible`; its earlier map 1 gives the side check a history |

Team ids and series follow `tests/fixtures/dlns/registry/` and `data/nightshift/`.
