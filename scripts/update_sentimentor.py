import os
import json
import requests

from datetime import datetime, timedelta, timezone


EODHD_TOKEN = os.environ["EODHD_TOKEN"]

TRADING_DAYS = 100

EODHD_URL = "https://eodhd.com/api/eod"


# =====================================================
# 01 · FETCH DAILY ADJUSTED RETURNS
# =====================================================

def fetch_daily_returns(ticker):

    start_date = (
        datetime.now(timezone.utc) - timedelta(days=180)
    ).strftime("%Y-%m-%d")

    response = requests.get(
        f"{EODHD_URL}/{ticker}",
        params={
            "api_token": EODHD_TOKEN,
            "from": start_date,
            "period": "d",
            "fmt": "json"
        },
        timeout=30
    )

    response.raise_for_status()

    data = response.json()

    if not isinstance(data, list):
        raise ValueError(f"{ticker}: Invalid EODHD response")

    prices = {}

    for row in data:

        date = row.get("date")
        close = row.get("adjusted_close")

        if date is not None and close is not None:

            close = float(close)

            if close > 0:
                prices[date] = close

    prices = sorted(prices.items())

    prices = prices[-(TRADING_DAYS + 1):]

    if len(prices) < TRADING_DAYS + 1:
        raise ValueError(
            f"{ticker}: Insufficient price history "
            f"({len(prices)} observations)"
        )

    returns = []

    for i in range(1, len(prices)):

        date, current_close = prices[i]

        previous_close = prices[i - 1][1]

        daily_return = (
            current_close / previous_close - 1
        )

        returns.append([
            date,
            daily_return
        ])

    return returns
