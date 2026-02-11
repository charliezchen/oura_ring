#!/usr/bin/env python3
"""Small CLI to authenticate with Oura API and fetch sleep data."""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

AUTH_URL = "https://cloud.ouraring.com/oauth/authorize"
TOKEN_URL = "https://api.ouraring.com/oauth/token"
SLEEP_URL = "https://api.ouraring.com/v2/usercollection/sleep"


class ApiError(RuntimeError):
    pass


def _http_json(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    form_data: dict[str, str] | None = None,
) -> dict[str, Any]:
    req_headers = headers.copy() if headers else {}
    data: bytes | None = None

    if form_data is not None:
        data = urllib.parse.urlencode(form_data).encode("utf-8")
        req_headers["Content-Type"] = "application/x-www-form-urlencoded"

    req = urllib.request.Request(url, method=method, headers=req_headers, data=data)

    try:
        with urllib.request.urlopen(req) as resp:
            payload = resp.read().decode("utf-8")
            return json.loads(payload)
    except urllib.error.HTTPError as exc:
        payload = exc.read().decode("utf-8", errors="replace")
        raise ApiError(f"HTTP {exc.code} from {url}: {payload}") from exc
    except urllib.error.URLError as exc:
        raise ApiError(f"Failed to call {url}: {exc.reason}") from exc
    except json.JSONDecodeError as exc:
        raise ApiError(f"Non-JSON response from {url}") from exc


def build_auth_url(client_id: str, redirect_uri: str, scopes: list[str], state: str | None) -> str:
    query = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": " ".join(scopes),
    }
    if state:
        query["state"] = state
    return f"{AUTH_URL}?{urllib.parse.urlencode(query)}"


def exchange_code(
    client_id: str,
    client_secret: str,
    redirect_uri: str,
    code: str,
    code_verifier: str | None,
) -> dict[str, Any]:
    form = {
        "grant_type": "authorization_code",
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
        "code": code,
    }
    if code_verifier:
        form["code_verifier"] = code_verifier

    return _http_json(TOKEN_URL, method="POST", form_data=form)


def refresh_access_token(client_id: str, client_secret: str, refresh_token: str) -> dict[str, Any]:
    form = {
        "grant_type": "refresh_token",
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh_token,
    }
    return _http_json(TOKEN_URL, method="POST", form_data=form)


def fetch_sleep(access_token: str, start_date: str | None, end_date: str | None, max_pages: int) -> dict[str, Any]:
    headers = {"Authorization": f"Bearer {access_token}"}

    next_token: str | None = None
    page = 0
    all_rows: list[dict[str, Any]] = []
    last_response: dict[str, Any] = {}

    while page < max_pages:
        params: dict[str, str] = {}
        if start_date:
            params["start_date"] = start_date
        if end_date:
            params["end_date"] = end_date
        if next_token:
            params["next_token"] = next_token

        query = urllib.parse.urlencode(params)
        url = f"{SLEEP_URL}?{query}" if query else SLEEP_URL

        response = _http_json(url, headers=headers)
        last_response = response
        page_rows = response.get("data", [])

        if not isinstance(page_rows, list):
            raise ApiError("Unexpected API response: 'data' is not a list")

        all_rows.extend(page_rows)
        next_token = response.get("next_token")
        page += 1

        if not next_token:
            break

    result = {
        "data": all_rows,
        "next_token": next_token,
        "fetched_pages": page,
        "has_more": bool(next_token),
    }

    # Keep metadata if provided in response shape.
    for key in ("offset", "total"):
        if key in last_response:
            result[key] = last_response[key]

    return result


def _print_json(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True))


def _write_output(path: str | None, payload: dict[str, Any]) -> None:
    if not path:
        _print_json(payload)
        return

    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, sort_keys=True)
        f.write("\n")


def _env_or_value(value: str | None, env_key: str) -> str | None:
    if value:
        return value
    return os.getenv(env_key)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Oura API helper for sleep data")
    sub = parser.add_subparsers(dest="command", required=True)

    auth_parser = sub.add_parser("auth-url", help="Generate OAuth authorization URL")
    auth_parser.add_argument("--client-id", default=os.getenv("OURA_CLIENT_ID"), help="Oura OAuth client ID")
    auth_parser.add_argument("--redirect-uri", required=True, help="OAuth redirect URI")
    auth_parser.add_argument(
        "--scope",
        action="append",
        default=[],
        help="OAuth scope. Repeat for multiple scopes, e.g. --scope daily --scope personal",
    )
    auth_parser.add_argument("--state", help="Optional CSRF state value")

    exchange_parser = sub.add_parser("exchange-code", help="Exchange auth code for access token")
    exchange_parser.add_argument("--client-id", default=os.getenv("OURA_CLIENT_ID"), help="Oura OAuth client ID")
    exchange_parser.add_argument(
        "--client-secret", default=os.getenv("OURA_CLIENT_SECRET"), help="Oura OAuth client secret"
    )
    exchange_parser.add_argument("--redirect-uri", required=True, help="OAuth redirect URI")
    exchange_parser.add_argument("--code", required=True, help="Authorization code from redirect callback")
    exchange_parser.add_argument("--code-verifier", help="PKCE code_verifier if your app requires it")

    refresh_parser = sub.add_parser("refresh-token", help="Refresh access token")
    refresh_parser.add_argument("--client-id", default=os.getenv("OURA_CLIENT_ID"), help="Oura OAuth client ID")
    refresh_parser.add_argument(
        "--client-secret", default=os.getenv("OURA_CLIENT_SECRET"), help="Oura OAuth client secret"
    )
    refresh_parser.add_argument(
        "--refresh-token", default=os.getenv("OURA_REFRESH_TOKEN"), help="Refresh token from previous exchange"
    )

    fetch_parser = sub.add_parser("fetch-sleep", help="Fetch sleep rows from Oura")
    fetch_parser.add_argument(
        "--access-token", default=os.getenv("OURA_ACCESS_TOKEN"), help="Bearer token from OAuth exchange"
    )
    fetch_parser.add_argument("--start-date", help="Start date/date-time (ISO), e.g. 2026-01-01")
    fetch_parser.add_argument("--end-date", help="End date/date-time (ISO), e.g. 2026-02-01")
    fetch_parser.add_argument("--max-pages", type=int, default=20, help="Maximum pages to fetch")
    fetch_parser.add_argument("--output", help="Optional output JSON file")

    return parser.parse_args()


def main() -> int:
    args = parse_args()

    try:
        if args.command == "auth-url":
            if not args.client_id:
                raise ApiError("Missing client ID. Set --client-id or OURA_CLIENT_ID")
            scopes = args.scope or ["daily"]
            url = build_auth_url(args.client_id, args.redirect_uri, scopes, args.state)
            print(url)
            return 0

        if args.command == "exchange-code":
            client_id = _env_or_value(args.client_id, "OURA_CLIENT_ID")
            client_secret = _env_or_value(args.client_secret, "OURA_CLIENT_SECRET")
            if not client_id or not client_secret:
                raise ApiError(
                    "Missing client credentials. Set --client-id/--client-secret or OURA_CLIENT_ID/OURA_CLIENT_SECRET"
                )

            payload = exchange_code(
                client_id=client_id,
                client_secret=client_secret,
                redirect_uri=args.redirect_uri,
                code=args.code,
                code_verifier=args.code_verifier,
            )
            _print_json(payload)
            return 0

        if args.command == "refresh-token":
            client_id = _env_or_value(args.client_id, "OURA_CLIENT_ID")
            client_secret = _env_or_value(args.client_secret, "OURA_CLIENT_SECRET")
            refresh_token = _env_or_value(args.refresh_token, "OURA_REFRESH_TOKEN")
            if not client_id or not client_secret or not refresh_token:
                raise ApiError(
                    "Missing values. Need client_id, client_secret, and refresh_token (args or env vars)."
                )

            payload = refresh_access_token(client_id, client_secret, refresh_token)
            _print_json(payload)
            return 0

        if args.command == "fetch-sleep":
            access_token = _env_or_value(args.access_token, "OURA_ACCESS_TOKEN")
            if not access_token:
                raise ApiError("Missing access token. Set --access-token or OURA_ACCESS_TOKEN")
            payload = fetch_sleep(
                access_token=access_token,
                start_date=args.start_date,
                end_date=args.end_date,
                max_pages=args.max_pages,
            )
            _write_output(args.output, payload)
            return 0

        raise ApiError(f"Unsupported command: {args.command}")
    except ApiError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
