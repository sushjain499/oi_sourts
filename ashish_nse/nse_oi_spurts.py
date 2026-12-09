"""Fetch NSE OI Spurts (Underlyings) data and export it to a CSV matching NSE's format."""

from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path
from typing import Any

import requests

NSE_BASE_URL = "https://www.nseindia.in"
NSE_REFERER_URL = f"{NSE_BASE_URL}/market-data/oi-spurts"
NSE_API_URL = f"{NSE_BASE_URL}/api/live-analysis-oi-spurts-underlyings"

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": NSE_REFERER_URL,
}


def fetch_oi_spurts(retries: int = 3, timeout: int = 15) -> dict[str, Any]:
    """Create a primed NSE session and fetch the OI spurts JSON payload."""
    session = requests.Session()
    session.headers.update(DEFAULT_HEADERS)

    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            # NSE requires valid session cookies from a page visit before API calls.
            page_resp = session.get(NSE_REFERER_URL, timeout=timeout)
            page_resp.raise_for_status()

            api_resp = session.get(NSE_API_URL, timeout=timeout)
            api_resp.raise_for_status()

            payload = api_resp.json()
            if "data" not in payload or not isinstance(payload["data"], list):
                raise ValueError("Unexpected NSE API response format: missing 'data' list.")
            return payload
        except (requests.RequestException, ValueError) as exc:
            last_error = exc
            if attempt < retries:
                time.sleep(1.5 * attempt)

    raise RuntimeError(f"Failed to fetch NSE OI Spurts data after {retries} attempts: {last_error}")


def write_oi_spurts_csv(payload: dict[str, Any], output_path: Path) -> Path:
    """Write the NSE OI spurts payload to a CSV file matching NSE's download format."""
    curr_date = payload.get("currTradingDate", "Latest")
    prev_date = payload.get("prevTradingDate", "Previous")
    rows = payload.get("data", [])

    headers = [
        "Symbol",
        f"Open Interest ({curr_date})",
        f"Open Interest ({prev_date})",
        "chng in OI",
        "%chng in OI",
        "Volume",
        "Futures Value",
        "Options Value",
        "Total Value",
        "Underlying value",
    ]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, quoting=csv.QUOTE_NONNUMERIC)
        writer.writerow(headers)
        for item in rows:
            writer.writerow(
                [
                    item.get("symbol", ""),
                    item.get("latestOI", ""),
                    item.get("prevOI", ""),
                    item.get("changeInOI", ""),
                    item.get("avgInOI", ""),
                    item.get("volume", ""),
                    item.get("futValue", ""),
                    item.get("premValue", ""),
                    item.get("total", ""),
                    item.get("underlyingValue", ""),
                ]
            )

    return output_path


def get_top_bottom_by_oi_pct(
    rows: list[dict[str, Any]], count: int = 5
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Sort scrips by '%chng in OI' descending and return top and bottom entries."""
    valid_rows = [r for r in rows if isinstance(r.get("avgInOI"), (int, float))]
    sorted_rows = sorted(valid_rows, key=lambda r: float(r["avgInOI"]), reverse=True)
    top = sorted_rows[:count]
    bottom = list(reversed(sorted_rows[-count:])) if count > 0 else []
    return top, bottom


def print_top_bottom_summary(rows: list[dict[str, Any]], count: int = 5) -> None:
    """Print the top and bottom scrips by '%chng in OI'."""
    top, bottom = get_top_bottom_by_oi_pct(rows, count=count)

    print(f"\nTop {len(top)} Scrips by Change in OI %:")
    for idx, item in enumerate(top, start=1):
        print(f"  {idx}. {item.get('symbol', '')} ({item.get('avgInOI')}%)")

    print(f"\nBottom {len(bottom)} Scrips by Change in OI %:")
    for idx, item in enumerate(bottom, start=1):
        print(f"  {idx}. {item.get('symbol', '')} ({item.get('avgInOI')}%)")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Download NSE OI Spurts (Underlyings) data as a CSV."
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Output CSV file path (default: OI_Spurts_<currTradingDate>.csv).",
    )
    parser.add_argument(
        "-n",
        "--top",
        type=int,
        default=5,
        help="Number of top and bottom scrips by Change in OI %% to display (default: 5).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    payload = fetch_oi_spurts()

    curr_date = payload.get("currTradingDate", "latest")
    output_path = args.output or Path(f"OI_Spurts_{curr_date}.csv")

    saved_path = write_oi_spurts_csv(payload, output_path)
    print(f"Saved {len(payload['data'])} rows to {saved_path.resolve()}")
    if "timestamp" in payload:
        print(f"NSE Timestamp: {payload['timestamp']}")

    print_top_bottom_summary(payload["data"], count=args.top)
    return 0


if __name__ == "__main__":
    sys.exit(main())
