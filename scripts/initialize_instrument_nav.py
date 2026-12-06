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
FX_TICKER = "EURUSD.FOREX"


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
# 02 · FETCH EODHD DATA
# =====================================================

def fetch_eod_data(ticker):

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

    return data


# =====================================================
# 03 · FETCH EURUSD HISTORY
# =====================================================

def fetch_currency_history():

    data = fetch_eod_data(FX_TICKER)

    prices = {}

    for row in data:

        date = row.get("date")
        close = row.get("close")

        if date is None or close is None:
            continue

        close = float(close)

        if not math.isfinite(close) or close <= 0:
            continue

        prices[date] = close

    base_dates = sorted([
        date
        for date in prices
        if date <= BASE_DATE
    ])

    if not base_dates:

        raise ValueError(
            "EURUSD: No price available at base date"
        )

    base_price_date = base_dates[-1]

    history = {
        BASE_DATE: prices[base_price_date]
    }

    for date, close in sorted(prices.items()):

        if date > BASE_DATE:

            history[date] = close

    if len(history) < 2:

        raise ValueError(
            "EURUSD: Insufficient currency history"
        )

    print("\nEURUSD HISTORY")
    print(f"Base price date: {base_price_date}")
    print(f"Base EURUSD: {history[BASE_DATE]}")
    print(f"Observations: {len(history)}")
    print(f"Latest EURUSD: {list(history.values())[-1]}")

    return history


# =====================================================
# 04 · FETCH DAILY INSTRUMENT PRICES
# =====================================================

def fetch_daily_prices(ticker):

    data = fetch_eod_data(ticker)

    prices = {}

    for row in data:

        date = row.get("date")
        adjusted_close = row.get("adjusted_close")
        raw_close = row.get("close")

        if (
            date is None
            or adjusted_close is None
            or raw_close is None
        ):
            continue

        adjusted_close = float(adjusted_close)
        raw_close = float(raw_close)

        if (
            not math.isfinite(adjusted_close)
            or adjusted_close <= 0
        ):
            continue

        if (
            not math.isfinite(raw_close)
            or raw_close <= 0
        ):
            continue

        prices[date] = {
            "adjustedClose": adjusted_close,
            "close": raw_close
        }

    if not prices:

        raise ValueError(
            f"{ticker}: No valid prices"
        )

    return prices


# =====================================================
# 05 · INITIALIZE INSTRUMENT NAV
# =====================================================

def calculate_instrument_nav(
    ticker,
    prices,
    currency_history,
    valuation_dates
):

    is_usd = ticker.endswith(".US")

    base_dates = sorted([
        date
        for date in prices
        if date <= BASE_DATE
    ])

    if not base_dates:

        raise ValueError(
            f"{ticker}: No price available at base date"
        )

    base_price_date = base_dates[-1]
    base_row = prices[base_price_date]

    previous_adj_close = base_row["adjustedClose"]
    previous_close = base_row["close"]

    previous_eurusd = currency_history[BASE_DATE]

    nav_local = BASE_NAV
    nav_eur = BASE_NAV

    last_price_date = base_price_date
    last_fx_date = BASE_DATE

    history = [
        [
            BASE_DATE,
            previous_close,
            previous_adj_close,
            0.0,
            0.0,
            0.0,
            nav_local,
            nav_eur
        ]
    ]


    # -------------------------------------------------
    # DAILY RETURN AND NAV CALCULATION
    # -------------------------------------------------

    for date in valuation_dates:

        if date <= BASE_DATE:
            continue

        current_close = previous_close
        current_adj_close = previous_adj_close
        current_eurusd = previous_eurusd


        # ---------------------------------------------
        # LOCAL STOCK PRICE
        # ---------------------------------------------

        if date in prices:

            current_close = prices[date]["close"]

            current_adj_close = (
                prices[date]["adjustedClose"]
            )

            last_price_date = date


        # ---------------------------------------------
        # EURUSD EXCHANGE RATE
        # ---------------------------------------------

        if date in currency_history:

            current_eurusd = currency_history[date]

            last_fx_date = date


        # ---------------------------------------------
        # LOCAL ADJUSTED RETURN
        # ---------------------------------------------

        ret_daily_local = (
            current_adj_close
            / previous_adj_close
            - 1
        )


        # ---------------------------------------------
        # USD-ONLY FX ADJUSTMENT
        # ---------------------------------------------

        fx_factor = 1.0

        if is_usd:

            fx_factor = (
                previous_eurusd
                / current_eurusd
            )

        ret_daily_fx = fx_factor - 1


        # ---------------------------------------------
        # TOTAL EUR-ADJUSTED RETURN
        # ---------------------------------------------

        ret_daily_eur = (
            (1 + ret_daily_local)
            * fx_factor
            - 1
        )


        # ---------------------------------------------
        # COMPOUND NAV
        # ---------------------------------------------

        nav_local *= (
            1 + ret_daily_local
        )

        nav_eur *= (
            1 + ret_daily_eur
        )


        # ---------------------------------------------
        # STORE DAILY OBSERVATION
        # ---------------------------------------------

        history.append([
            date,
            current_close,
            current_adj_close,
            ret_daily_local,
            ret_daily_fx,
            ret_daily_eur,
            nav_local,
            nav_eur
        ])


        # ---------------------------------------------
        # UPDATE REFERENCES
        # ---------------------------------------------

        previous_close = current_close

        previous_adj_close = current_adj_close

        previous_eurusd = current_eurusd


    # -------------------------------------------------
    # FINAL INSTRUMENT REFERENCES
    # -------------------------------------------------

    reference = {
        "isUSD": is_usd,
        "basePriceDate": base_price_date,
        "baseAdjustedClose": base_row["adjustedClose"],
        "lastPriceDate": last_price_date,
        "lastAdjustedClose": previous_adj_close,
        "lastClose": previous_close,
        "lastFXDate": last_fx_date,
        "lastEURUSD": previous_eurusd,
        "lastValuationDate": history[-1][0],
        "lastNAVLocal": nav_local,
        "lastNAVEUR": nav_eur
    }

    return history, reference


# =====================================================
# 06 · BUILD INSTRUMENT NAV DATABASE
# =====================================================

def build_instrument_nav():

    tickers = load_tickers()

    currency_history = fetch_currency_history()

    objPrices = {}
    objInstruments = {}
    objReferences = {}
    errors = {}

    total = len(tickers)


    # -------------------------------------------------
    # FETCH ALL INSTRUMENT HISTORIES
    # -------------------------------------------------

    for i, ticker in enumerate(tickers, start=1):

        try:

            prices = fetch_daily_prices(ticker)

            objPrices[ticker] = prices

            print(
                f"[{i}/{total}] {ticker} "
                f"FETCHED · {len(prices)} prices",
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


    # -------------------------------------------------
    # COMMON VALUATION CALENDAR
    # -------------------------------------------------

    valuation_dates = set(currency_history.keys())

    for prices in objPrices.values():

        valuation_dates.update(prices.keys())

    valuation_dates = sorted([
        date
        for date in valuation_dates
        if date > BASE_DATE
    ])

    print(
        f"\nCommon valuation dates: "
        f"{len(valuation_dates)}"
    )


    # -------------------------------------------------
    # CALCULATE ALL INSTRUMENT NAV SERIES
    # -------------------------------------------------

    for ticker, prices in objPrices.items():

        try:

            history, reference = (
                calculate_instrument_nav(
                    ticker,
                    prices,
                    currency_history,
                    valuation_dates
                )
            )

            objInstruments[ticker] = history

            objReferences[ticker] = reference

            print(
                f"{ticker} OK "
                f"· NAV LOCAL "
                f"{reference['lastNAVLocal']:.2f} "
                f"· NAV EUR "
                f"{reference['lastNAVEUR']:.2f}",
                flush=True
            )

        except Exception as e:

            message = str(e).replace(
                EODHD_TOKEN,
                "[REDACTED]"
            )

            errors[ticker] = message

            print(
                f"{ticker} ERROR: {message}",
                flush=True
            )


    # -------------------------------------------------
    # VALIDATION
    # -------------------------------------------------

    if BENCHMARK not in objInstruments:

        raise RuntimeError(
            "Benchmark history unavailable"
        )

    print("\nINSTRUMENT NAV SUMMARY")
    print(f"Requested: {total}")
    print(f"Successful: {len(objInstruments)}")
    print(f"Failed: {len(errors)}")

    if errors:

        raise RuntimeError(
            "Unresolved instrument errors. "
            "NAV initialization aborted."
        )

    return (
        objInstruments,
        objReferences,
        currency_history,
        errors
    )


# =====================================================
# 07 · MAIN · ONE-TIME INITIALIZATION
# =====================================================

if __name__ == "__main__":

    output_path = Path(OUTPUT_FILE)

    if output_path.exists():

        raise RuntimeError(
            f"{OUTPUT_FILE} already exists. "
            "Initialization aborted to protect NAV history."
        )

    try:

        (
            instruments,
            references,
            currency_history,
            errors
        ) = build_instrument_nav()

    except Exception as e:

        message = str(e).replace(
            EODHD_TOKEN,
            "[REDACTED]"
        )

        raise RuntimeError(message) from None

    output = {
        "version": "2.0",
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "baseDate": BASE_DATE,
        "baseNAV": BASE_NAV,
        "frequency": "daily",
        "priceField": "adjusted_close",
        "referenceCurrency": "EUR",
        "fxAdjustment": "USD-only",
        "fxTicker": FX_TICKER,
        "fxQuoteConvention": "USD per EUR",
        "benchmark": BENCHMARK,

        "columns": [
            "date",
            "priceLocal",
            "adjCloseLocal",
            "retDailyAdjClose_Local",
            "retDailyEUR_FX",
            "retDailyAdjClose_EUR",
            "navLocal",
            "navEUR"
        ],

        "objCurrencies": {
            FX_TICKER: [
                [date, close]
                for date, close
                in currency_history.items()
            ]
        },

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
