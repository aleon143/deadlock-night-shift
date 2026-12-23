> Kept as a record; parts are out of date. The current list is [../project/status.md](../project/status.md).

# Items that need the owner

Nothing here stopped the run; each was worked around as described.

| # | Item | Worked around by | Owner action |
|---|---|---|---|
| B1 | OBS is not installed on this Mac, so nothing was tried inside OBS (browser source, virtual camera, obs-websocket) | Overlay checked in headless Chromium; the obs-websocket client tested against a fake server | Install OBS and follow [obs.md](../use/obs.md); report what differs |
| B2 | Terms of service for capturing the live Twitch/YouTube stream were not read | Only public VODs from the league's own YouTube channel were downloaded, kept out of Git, used locally | Confirm that live capture for the league's own broadcast is fine (it is the league's stream) |
| B3 | Small crops of broadcast frames are committed as test fixtures | Kept to a few kilobytes each | Say if they should be removed |
| B4 | No Deadlock API key | Stayed inside the anonymous limits | A Patreon key would raise the download rate if more training data is wanted |
