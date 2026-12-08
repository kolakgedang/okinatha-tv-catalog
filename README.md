# Okinatha TV public catalog — v0.3 test

This repository is intentionally separate from the private Android source repository. It contains public channel metadata and the updater only, not APKs, account details, private playlists, or secrets. Do not add credentials or personal settings. GitHub Actions secret `YOUTUBE_API_KEY` is optional and must be restricted to YouTube Data API v3; do not commit it. The catalog contains links, not video content. Only use sources you have permission to access. No authentication/DRM/region bypass.

- `base.json`: bundled 50-channel baseline, including manual portals and unverified legacy playback candidates.
- `channels.json`: generated catalog. `runner_verified_sources` counts newly discovered HLS links passing a video-packet check from a GitHub runner, not actual device playback. Existing sources remain candidates even when not counted as newly verified.
- `update.py`: fetch official Broadcast Atlas M3U and Nexonic Verified excluding marked community tiers; IPTV-ORG is corroboration only, never independent admission. Match exact station IDs, HTTPS query-free HLS, no special headers, bounded FFprobe. No automatic merging by name. Optional YouTube Data API discovers public embeddable live streams with conservative title rules for six allowlisted broadcaster accounts. Not all stations are supported. Source directory labels are evidence of origin, not proof of permission to redistribute or guaranteed station identity.
- Workflow: dispatch manually and target every six hours; GitHub schedules can be delayed or disabled. App uses previous cached catalog if download fails. An unavailable feed does not prove a channel is offline. Geographic access, player compatibility, actual content and stability still require device tests.

Sources and documentation:
- https://broadcastatlas.com/official
- https://github.com/nexonic-technologies/nexonic-iptv/blob/main/docs/TIERS.md
- https://iptv-org.github.io/iptv/countries/id.m3u
- https://developers.google.com/youtube/data/reference/rest/v3/search/list

Run `python3 -m unittest -v test_update` locally for fixture tests. Live discovery requires internet and ffprobe. The initial `channels.json` is not a live check report. Do not enter account passwords in GitHub or the app. To add YouTube discovery, use a restricted API key and GitHub Actions secret; Premium account is not needed for public discovery, and Premium playback benefits are not guaranteed in embeds.
