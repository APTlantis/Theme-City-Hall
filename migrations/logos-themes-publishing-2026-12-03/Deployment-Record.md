# Logos-Themes serving relocation

## Deployment

On December 3, 2026, Caddy changed the mount for [themes.aptlantis.net](https://themes.aptlantis.net/) from the A: build to the matching E: snapshot. The published build contains 38,770 files. Both inventories and SHA-256 values matched before the cutover. [Copy summary](copy-summary.json) · [File ledger](copies.jsonl)

- Working checkout: [E:/PUBLISHING/Logos-Themes](E:/PUBLISHING/Logos-Themes/Project-README.md)
- Served build: `E:/PUBLISHING/served/Logos-Themes/dist`
- Snapshot SHA-256: `6d7228c8a9839a38fd2700f7f8e0a7f07ef57606f27005a82baf46d1b0e7afc0`
- Source Git revision: `6a4ad34fe0b7daf0e23f873fcd14707b4148b7fc`. The original Git history and rollback working tree remain on A:.
- Shared origin: `A:/webserver`, Compose project `webserver`, and Caddy on `127.0.0.1:8100`. The replacement used the same local image and named volumes. [Hosting verification](hosting.json)

## Verification

- The temporary E: Caddy origin and the final production origin matched the old response codes, body hashes, and selected headers on eight checks. The checks covered the theme home, gallery, audit hub, CSS, a PDF, a missing path, and both other static homepages. All seven healthy public URLs were checked again after cutover. [Temporary origin](shadow-origin.json) · [Public delivery](public-after.json)
- The WDS site manifest and the published homepage accessibility and metadata smoke check passed. [Manifest check](wds-manifest.json) · [Homepage check](published-accessibility.json)
- The isolated E: review build generated 795 pages. All 55 site tests passed, along with static links, Atlas hashes, approval parity, theme preview hashes, and script budgets. Chromium checked the gallery, theme details, screenshot response and alternative text, Pagefind search, an audit JSON download, and 390-pixel layout. [Build log](review-build.log) · [Tests](visual-tests.log) · [Static verification](static-review.json) · [Browser checks](browser-check.json)
- All 690 reviewed palette inputs and the 73 copied curated media files matched their receipts. The source documentation check reports newer pipeline code and tests against the November 18 reviewed manifest. The dated receipts retain their original hashes. [Run and audit verification](refresh-verification.log) · [Curated media](curated-media.json) · [Source drift](source-review-drift.log)
- A fresh private intake captured the exact 46 reviewed E: runs and reproduced the 690 audit entries with 615 reused reports. Its protected boundary showed zero changes across 38,770 served files, 10,206 audit record files, 99 terminal inputs, and 16,427 source run files. The original November intake remains available for history. [Capture log](fresh-intake-final.log) · [Intake verification](fresh-intake-verification.log) · [Visual validation](visual-validation-final.log)

## Rollback

In the current Compose file, restore the host path for `/srv/logos-themes-docs` to `A:/doc-sites/Logos-Themes/dist`. Preserve any later unrelated configuration edits. Compare against the [saved Compose file](compose-before.yml) and [saved Caddyfile](Caddyfile-before), then validate and recreate only Caddy in the original project.

```powershell
Set-Location A:\webserver
docker compose -p webserver config --quiet
docker compose -p webserver up -d --no-deps --pull never caddy
curl.exe -I -H "Host: themes.aptlantis.net" http://127.0.0.1:8100/themes/
```

Recheck the Aptlantis.net and Command-Wizard origins and the public routes. The retained A: snapshot supplies the rollback content.
