# Discovery fixtures

Added for the phase 2 discovery adapters (`src/dlns/discover/`). All data below is from
dlns-stats (MIT licence, Copyright (c) 2025 DLNS Stats; see `README.md` in this folder for
the licence note).

## `brackets_excerpt.json`

Excerpt of `data/brackets.json` from
[Jonesyboy07/dlns-stats-site](https://github.com/Jonesyboy07/dlns-stats-site) at commit
`bf667cf2e7cf6c75684f602ae98a99ccbb04b42d`, copied on 2026-12-16. It keeps four events
(`night-shift-w1-na`, `-w40-na`, `-w46-na`, `-w57-na`), the ones that annotate the weekly
series in `matches_excerpt.json`. The per-game `bans` lists were removed; nothing else was
changed.

## `week_pages/`

Server-rendered pages of https://dlns-stats.co.uk fetched on 2026-12-16 (UTC), one request
per page: `/week` (`index.html`) and `/week/40`, `/week/59`, `/week/66`.

Each file keeps the `<article class="prerender ...">` element exactly as served, wrapped in
a minimal `<html><body><div id="root">`. The rest of the page (styles, scripts and the
site's embedded help configuration, about 80 KB per page) was removed because the adapter
never reads it.

| File | Why it is here |
|---|---|
| `index.html` | Week overview: links to the 20 most recent weeks (47 to 66) |
| `week40.html` | Lists match 85256685 as Game 1 of a series the repository feed records as forfeited: a conflict |
| `week59.html` | Two placeholder rows (negative ids) for games the feed has real match ids for |
| `week66.html` | A week the feed does not cover; one placeholder row (Game 3, no flag) |
