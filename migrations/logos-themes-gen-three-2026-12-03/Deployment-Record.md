# Logos-Themes Gen Three publication

On December 3, 2026, the operator approved the reviewed Gen Three build for live publication at [themes.aptlantis.net](https://themes.aptlantis.net/). Caddy serves the 19,931 files from the reviewed snapshot. The public collection includes all 50 recorded runs, both Official v2 identities, 100 terminal profiles, and 800 target palette audits.

- [Accepted candidate and its source](E:/PUBLISHING/Logos-Themes/.private/gen-three-2026-12-03/Preview-Record.md)
- [Published snapshot](E:/PUBLISHING/served/Logos-Themes/gen-three-2026-12-03/dist)
- Tree SHA-256 `1cc411e203b17e0a951673480eb80a302511c55fc2b0640b8e163cad0be1a387`
- [Snapshot verification](snapshot.json) · [Cutover receipt](deployment.json)

## Verification

The isolated Caddy check and the production origin matched the approved build on the sampled pages and downloads. After the switch, all 18 HTTPS checks passed. These included both Official v2 pages, the theme gallery, Atlas, comparisons, audit and terminal downloads, and the two other static homepages on the shared origin. Six representative retired URLs returned 404. [Temporary origin](shadow-origin.json) · [Public checks](public-after.json)

The accepted build passed the WDS accessibility and metadata smoke checks for the homepage and gallery. The Caddyfile, running image, and other mounts matched their preflight state. [Home smoke check](candidate-home-smoke.json) · [Gallery smoke check](candidate-gallery-smoke.json) · [Configuration receipt](deployment.json)

## Rollback

Restore the host path of `/srv/logos-themes-docs` in `A:\webserver\docker-compose.yml` to `E:/PUBLISHING/served/Logos-Themes/dist`. The prior static snapshot remains there. Use the [pre-cutover Compose receipt](compose-before.yml) to verify the change and preserve any later edits to shared hosting.

```powershell
Set-Location A:\webserver
docker compose -p webserver config --quiet
docker compose -p webserver up -d --no-deps --pull never caddy
curl.exe -H 'Host: themes.aptlantis.net' http://127.0.0.1:8100/themes/
```

Recheck the theme gallery and the two other static origins. The existing Cloudflare route uses the same loopback listener.
