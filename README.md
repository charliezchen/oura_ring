# Oura Sleep Data Pull

This repo now includes a CLI script to authenticate with Oura API V2 and pull sleep data:

- Script: `scripts/oura_sleep.py`
- API endpoint used: `https://api.ouraring.com/v2/usercollection/sleep`

## 1) Create Oura API app

Create an app at `https://cloud.ouraring.com/oauth/applications` and configure your redirect URI.

## 2) Set environment variables

```bash
export OURA_CLIENT_ID="your_client_id"
export OURA_CLIENT_SECRET="your_client_secret"
```

## 3) Generate authorization URL

```bash
python3 scripts/oura_sleep.py auth-url \
  --redirect-uri "http://localhost:3000/callback" \
  --scope daily
```

Open the printed URL in your browser, approve access, and copy the `code` query parameter from the redirect URL.

## 4) Exchange code for tokens

```bash
python3 scripts/oura_sleep.py exchange-code \
  --redirect-uri "http://localhost:3000/callback" \
  --code "PASTE_AUTH_CODE"
```

Save `access_token` and `refresh_token` from the JSON output:

```bash
export OURA_ACCESS_TOKEN="your_access_token"
export OURA_REFRESH_TOKEN="your_refresh_token"
```

## 5) Pull sleep data

```bash
python3 scripts/oura_sleep.py fetch-sleep \
  --start-date "2026-01-01" \
  --end-date "2026-02-01" \
  --output sleep_2026_01.json
```

If you omit `--output`, JSON is printed to stdout.

## Refresh expired access token

```bash
python3 scripts/oura_sleep.py refresh-token
```

## Notes

- Oura personal access tokens are deprecated; OAuth2 is required.
- `fetch-sleep` automatically follows pagination using `next_token`.
- You can override env vars with command flags (`--access-token`, `--client-id`, etc.).

## GitHub Pages policy URLs

This repo includes:

- `index.html`
- `privacy.html`
- `terms.html`

Before publishing, replace `REPLACE_WITH_YOUR_EMAIL@example.com` in both:

- `privacy.html`
- `terms.html`

If your GitHub repo is `oura_ring` under user/org `charliezchen`, your URLs will be:

- Website: `https://charliezchen.github.io/oura_ring/`
- Privacy Policy: `https://charliezchen.github.io/oura_ring/privacy.html`
- Terms of Service: `https://charliezchen.github.io/oura_ring/terms.html`

To enable Pages: GitHub repo `Settings` -> `Pages` -> `Build and deployment` -> `Source: Deploy from a branch` -> branch `main`, folder `/ (root)`.
