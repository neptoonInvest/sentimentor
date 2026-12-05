import os
import json
import requests

from datetime import datetime, timedelta, timezone


EODHD_TOKEN = os.environ["EODHD_TOKEN"]

TRADING_DAYS = 125

EODHD_URL = "https://eodhd.com/api/eod"


# =====================================================
# 01 · FETCH DAILY ADJUSTED RETURNS
# =====================================================

def fetch_daily_returns(ticker):

    start_date = (
        datetime.now(timezone.utc) - timedelta(days=250)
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


# =====================================================
# 02 · BUILD DAILY RETURN DATABASE
# =====================================================

def build_daily_history():

    with open("universe.json", encoding="utf-8") as f:
        universe = json.load(f)

    benchmark = universe["benchmark"]

    tickers = list(dict.fromkeys([
        benchmark,
        *[
            x["tickerExchange"]
            for x in universe["instruments"]
        ]
    ]))
    
    objDailyHistory = {}
    errors = {}

    total = len(tickers)

    for i, ticker in enumerate(tickers, start=1):

        try:

            returns = fetch_daily_returns(ticker)

            objDailyHistory[ticker] = returns

            print(
                f"[{i}/{total}] {ticker} "
                f"OK · {len(returns)} returns",
                flush=True
            )

        except Exception as e:

            errors[ticker] = str(e)

            print(
                f"[{i}/{total}] {ticker} ERROR: {e}",
                flush=True
            )

    if benchmark not in objDailyHistory:
        raise RuntimeError("Benchmark history unavailable")

    print("\nDAILY HISTORY SUMMARY")
    print(f"Requested: {total}")
    print(f"Successful: {len(objDailyHistory)}")
    print(f"Failed: {len(errors)}")

    return objDailyHistory, errors


# =====================================================
# 03 · MAIN
# =====================================================

if __name__ == "__main__":

    history, errors = build_daily_history()

    output = {
        "version": "1.0",
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "tradingDays": TRADING_DAYS,
        "priceField": "adjusted_close",
        "objDailyHistory": history,
        "errors": errors
    }

    with open(
        "daily_history.json",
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
