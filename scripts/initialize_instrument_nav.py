import os
import json
import math
import requests

from datetime import datetime, timedelta, timezone
from pathlib import Path


EODHD_TOKEN = os.environ["EODHD_TOKEN"]

BASE_DATE = "2023-12-31"
BASE_NAV = 100.0

EODHD_URL = "https://eodhd.com/api/eod"

INPUT_FILE = "systemFixedPortfolios.json"
OUTPUT_FILE = "systemInstrumentNAV.json"

BENCHMARK = "EUNL.XETRA"


# =====================================================
# 01 · EXTRACT UNIQUE TICKERS
# =====================================================

def load_tickers():

    with open(INPUT_FILE, encoding="utf-8") as f:

        data = json.load(f)

    portfolios = data["arrayPortfolios"]

    tickers = [BENCHMARK]

    for portfolio in portfolios:

        for holding in portfolio["arrayHoldings"]:

            tickers.append(
                holding["tickerExchange"]
            )

        for fallback in portfolio["arrayFallbacks"]:

            tickers.append(
                fallback["tickerExchange"]
            )

    tickers = list(dict.fromkeys(tickers))

    print(f"Portfolios: {len(portfolios)}")
    print(f"Unique tickers: {len(tickers)}")

    return tickers


# =====================================================
# 02 · FETCH DAILY ADJUSTED PRICES
# =====================================================

def fetch_daily_prices(ticker):

    start_date = (
        datetime.strptime(BASE_DATE, "%Y-%m-%d")
        - timedelta(days=30)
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

    if not response.ok:

        raise ValueError(
            f"{ticker}: HTTP {response.status_code}"
        )

    data = response.json()

    if not isinstance(data, list):

        raise ValueError(
            f"{ticker}: Invalid EODHD response"
        )

    prices = {}

    for row in data:

        date = row.get("date")
        adjusted_close = row.get("adjusted_close")
        raw_close = row.get("close")

        if date is None or adjusted_close is None:
            continue

        adjusted_close = float(adjusted_close)

        if not math.isfinite(adjusted_close):
            continue

        if adjusted_close <= 0:
            continue

        if raw_close is not None:

            raw_close = float(raw_close)

            if not math.isfinite(raw_close) or raw_close <= 0:
                raw_close = None

        prices[date] = {
            "adjustedClose": adjusted_close,
            "close": raw_close
        }

    prices = sorted(prices.items())

    if not prices:

        raise ValueError(
            f"{ticker}: No valid prices"
        )

    return prices


# =====================================================
# 03 · INITIALIZE INSTRUMENT NAV
# =====================================================

def calculate_instrument_nav(ticker, prices):

    base_prices = [
        (date, row)
        for date, row in prices
        if date <= BASE_DATE
    ]

    if not base_prices:

        raise ValueError(
            f"{ticker}: No price available at base date"
        )

    base_price_date, base_row = base_prices[-1]

    base_price = base_row["adjustedClose"]

    history = [
        [BASE_DATE, BASE_NAV]
    ]

    for date, row in prices:

        if date <= BASE_DATE:
            continue

        nav = (
            BASE_NAV
            * row["adjustedClose"]
            / base_price
        )

        history.append([
            date,
            nav
        ])

    last_date, last_row = prices[-1]

    reference = {
        "basePriceDate": base_price_date,
        "baseAdjustedClose": base_price,
        "lastPriceDate": last_date,
        "lastAdjustedClose": last_row["adjustedClose"],
        "lastClose": last_row["close"],
        "lastNAV": history[-1][1]
    }

    return history, reference


# =====================================================
# 04 · BUILD INSTRUMENT NAV DATABASE
# =====================================================

def build_instrument_nav():

    tickers = load_tickers()

    objInstruments = {}
    objReferences = {}
    errors = {}

    total = len(tickers)

    for i, ticker in enumerate(tickers, start=1):

        try:

            prices = fetch_daily_prices(ticker)

            history, reference = (
                calculate_instrument_nav(
                    ticker,
                    prices
                )
            )

            objInstruments[ticker] = history
            objReferences[ticker] = reference

            print(
                f"[{i}/{total}] {ticker} "
                f"OK · {len(history)} observations "
                f"· NAV {history[-1][1]:.2f}",
                flush=True
            )

        except Exception as e:

            message = str(e).replace(
                EODHD_TOKEN,
                "[REDACTED]"
            )

            errors[ticker] = message

            print(
                f"[{i}/{total}] {ticker} "
                f"ERROR: {message}",
                flush=True
            )

    if BENCHMARK not in objInstruments:

        raise RuntimeError(
            "Benchmark history unavailable"
        )

    print("\nINSTRUMENT NAV SUMMARY")
    print(f"Requested: {total}")
    print(f"Successful: {len(objInstruments)}")
    print(f"Failed: {len(errors)}")

    return objInstruments, objReferences, errors


# =====================================================
# 05 · MAIN · ONE-TIME INITIALIZATION
# =====================================================

if __name__ == "__main__":

    output_path = Path(OUTPUT_FILE)

    if output_path.exists():

        raise RuntimeError(
            f"{OUTPUT_FILE} already exists. "
            "Initialization aborted to protect NAV history."
        )

    instruments, references, errors = (
        build_instrument_nav()
    )

    output = {
        "version": "1.0",
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "baseDate": BASE_DATE,
        "baseNAV": BASE_NAV,
        "frequency": "daily",
        "priceField": "adjusted_close",
        "currencyBasis": "local",
        "benchmark": BENCHMARK,
        "objInstruments": instruments,
        "objReferences": references,
        "errors": errors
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
