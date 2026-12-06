import os
import json
import math
import requests

from datetime import datetime, timedelta, timezone
from pathlib import Path


EODHD_TOKEN = os.environ["EODHD_TOKEN"]

BASE_DATE = "2023-12-31"

EODHD_URL = "https://eodhd.com/api/eod"

FX_TICKER = "EURUSD.FOREX"

OUTPUT_FILE = "systemCurrencyHistory.json"


# =====================================================
# 01 · FETCH EURUSD DAILY HISTORY
# =====================================================

def fetch_currency_history():

    start_date = (
        datetime.strptime(BASE_DATE, "%Y-%m-%d")
        - timedelta(days=30)
    ).strftime("%Y-%m-%d")

    response = requests.get(
        f"{EODHD_URL}/{FX_TICKER}",
        params={
            "api_token": EODHD_TOKEN,
            "from": start_date,
            "period": "d",
            "fmt": "json"
        },
        timeout=30
    )

    if not response.ok:

        raise ValueError(
            f"{FX_TICKER}: HTTP {response.status_code}"
        )

    data = response.json()

    if not isinstance(data, list):

        raise ValueError(
            "Invalid EODHD currency response"
        )

    prices = {}

    for row in data:

        date = row.get("date")
        close = row.get("close")

        if date is None or close is None:
            continue

        close = float(close)

        if not math.isfinite(close):
            continue

        if close <= 0:
            continue

        prices[date] = close

    prices = sorted(prices.items())

    if not prices:

        raise ValueError(
            "No valid EURUSD prices"
        )

    return prices


# =====================================================
# 02 · INITIALIZE CURRENCY HISTORY
# =====================================================

def initialize_currency_history(prices):

    base_prices = [
        (date, close)
        for date, close in prices
        if date <= BASE_DATE
    ]

    if not base_prices:

        raise ValueError(
            "No EURUSD price available at base date"
        )

    base_price_date, base_close = base_prices[-1]

    history = [
        [BASE_DATE, base_close]
    ]

    for date, close in prices:

        if date <= BASE_DATE:
            continue

        history.append([
            date,
            close
        ])

    last_date, last_close = prices[-1]

    reference = {
        "basePriceDate": base_price_date,
        "baseClose": base_close,
        "lastPriceDate": last_date,
        "lastClose": last_close
    }

    print("\nCURRENCY HISTORY SUMMARY")
    print(f"Ticker: {FX_TICKER}")
    print(f"Base date: {BASE_DATE}")
    print(f"Base price date: {base_price_date}")
    print(f"Base EURUSD: {base_close}")
    print(f"Last price date: {last_date}")
    print(f"Last EURUSD: {last_close}")
    print(f"Observations: {len(history)}")

    return history, reference


# =====================================================
# 03 · MAIN · ONE-TIME INITIALIZATION
# =====================================================

if __name__ == "__main__":

    output_path = Path(OUTPUT_FILE)

    if output_path.exists():

        raise RuntimeError(
            f"{OUTPUT_FILE} already exists. "
            "Initialization aborted to protect history."
        )

    try:

        prices = fetch_currency_history()

        history, reference = (
            initialize_currency_history(prices)
        )

    except Exception as e:

        message = str(e).replace(
            EODHD_TOKEN,
            "[REDACTED]"
        )

        raise RuntimeError(message) from None

    output = {
        "version": "1.0",
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "baseDate": BASE_DATE,
        "frequency": "daily",
        "priceField": "close",
        "referenceCurrency": "EUR",
        "quoteConvention": "USD per EUR",
        "objCurrencies": {
            FX_TICKER: history
        },
        "objReferences": {
            FX_TICKER: reference
        },
        "errors": {}
    }

    temporary_path = output_path.with_suffix(
        ".json.tmp"
    )

    with open(
        temporary_path,
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            output,
            f,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":")
        )

    temporary_path.replace(output_path)

    print(f"\nCREATED: {OUTPUT_FILE}")
