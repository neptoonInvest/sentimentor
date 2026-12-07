import os
import json
import math
import requests

from datetime import datetime, timezone
from pathlib import Path


EODHD_TOKEN = os.environ["EODHD_TOKEN"]

EODHD_URL = "https://eodhd.com/api/real-time"

INPUT_FILE = "systemFixedPortfolios.json"
OUTPUT_FILE = "market_pulse.json"

BENCHMARK = "EUNL.XETRA"
FX_TICKER = "EURUSD.FOREX"


# =====================================================
# 01 · LOAD UNIQUE TICKERS
# =====================================================

def load_tickers():

    with open(INPUT_FILE, encoding="utf-8") as f:

        data = json.load(f)

    tickers = [
        BENCHMARK,
        FX_TICKER
    ]

    for portfolio in data["arrayPortfolios"]:

        for holding in portfolio["arrayHoldings"]:

            tickers.append(
                holding["tickerExchange"]
            )

        for fallback in portfolio["arrayFallbacks"]:

            tickers.append(
                fallback["tickerExchange"]
            )

    return list(dict.fromkeys(tickers))


# =====================================================
# 02 · LOAD EXISTING MARKET PULSE
# =====================================================

def load_existing():

    path = Path(OUTPUT_FILE)

    if not path.exists():

        return {}

    with open(path, encoding="utf-8") as f:

        data = json.load(f)

    quotes = data.get("quotes", {})

    if not isinstance(quotes, dict):

        raise ValueError(
            "Invalid existing Market Pulse"
        )

    return quotes


# =====================================================
# 03 · SAFE NUMERIC CONVERSION
# =====================================================

def safe_num(value):

    try:

        value = float(value)

    except (TypeError, ValueError):

        return None

    if not math.isfinite(value):

        return None

    return value


# =====================================================
# 04 · FETCH LIVE QUOTE
# =====================================================

def fetch_live_quote(ticker):

    response = requests.get(

        f"{EODHD_URL}/{ticker}",

        params={
            "api_token": EODHD_TOKEN,
            "fmt": "json"
        },

        timeout=20

    )

    if not response.ok:

        raise ValueError(
            f"{ticker}: HTTP {response.status_code}"
        )

    data = response.json()

    if not isinstance(data, dict):

        raise ValueError(
            f"{ticker}: Invalid API response"
        )


    # -------------------------------------------------
    # LATEST MARKET PRICE
    # -------------------------------------------------

    price = safe_num(
        data.get("close")
    )

    if price is None:

        price = safe_num(
            data.get("price")
        )

    if price is None or price <= 0:

        raise ValueError(
            f"{ticker}: Invalid market price"
        )


    # -------------------------------------------------
    # PREVIOUS MARKET CLOSE
    # -------------------------------------------------

    previous_close = safe_num(
        data.get("previousClose")
    )

    if (
        previous_close is not None
        and previous_close <= 0
    ):

        previous_close = None


    # -------------------------------------------------
    # MARKET RETURN
    # -------------------------------------------------

    change = safe_num(
        data.get("change_p")
    )


    # -------------------------------------------------
    # MARKET TIMESTAMP
    # -------------------------------------------------

    timestamp = safe_num(
        data.get("timestamp")
    )

    if timestamp is None or timestamp <= 0:

        raise ValueError(
            f"{ticker}: Invalid quote timestamp"
        )


    # -------------------------------------------------
    # RETURN QUOTE OBJECT
    # -------------------------------------------------

    return {

        "realtimePrice": price,

        "previousClose": previous_close,

        "return": (
            change / 100
            if change is not None
            else None
        ),

        "timestamp": int(timestamp)

    }


# =====================================================
# 05 · BUILD MARKET PULSE
# =====================================================

def build_market_pulse():

    tickers = load_tickers()

    existing_quotes = load_existing()

    quotes = {}

    errors = {}

    successful = 0

    retained = 0

    total = len(tickers)

    print("\nSENTIMENTOR · MARKET PULSE")

    print(f"Instruments: {total}\n")


    # -------------------------------------------------
    # FETCH ALL QUOTES
    # -------------------------------------------------

    for i, ticker in enumerate(
        tickers,
        start=1
    ):

        try:

            quote = fetch_live_quote(ticker)

            previous_quote = existing_quotes.get(
                ticker
            )


            # -----------------------------------------
            # PREVENT OLDER QUOTE REPLACING NEWER QUOTE
            # -----------------------------------------

            if previous_quote:

                previous_timestamp = (
                    previous_quote.get("timestamp")
                    or 0
                )

                if (
                    quote["timestamp"]
                    < previous_timestamp
                ):

                    raise ValueError(
                        "Older quote received"
                    )


            quotes[ticker] = quote

            successful += 1

            print(
                f"[{i}/{total}] {ticker} "
                f"OK · {quote['realtimePrice']}",
                flush=True
            )


        except Exception as e:

            message = str(e).replace(
                EODHD_TOKEN,
                "[REDACTED]"
            )

            errors[ticker] = message


            # -----------------------------------------
            # PRESERVE LAST VALID QUOTE
            # -----------------------------------------

            if ticker in existing_quotes:

                quotes[ticker] = (
                    existing_quotes[ticker]
                )

                retained += 1

                print(
                    f"[{i}/{total}] {ticker} "
                    f"RETAINED · {message}",
                    flush=True
                )

            else:

                print(
                    f"[{i}/{total}] {ticker} "
                    f"ERROR · {message}",
                    flush=True
                )


    # -------------------------------------------------
    # PROTECT AGAINST TOTAL API FAILURE
    # -------------------------------------------------

    if successful == 0:

        raise RuntimeError(
            "No successful market quotes. "
            "Existing database preserved."
        )


    # -------------------------------------------------
    # SYSTEM HEALTH
    # -------------------------------------------------

    missing = total - len(quotes)

    status = (
        "ok"
        if not errors
        else "partial"
    )


    # -------------------------------------------------
    # BUILD OUTPUT
    # -------------------------------------------------

    output = {

        "version": "1.0",

        "updatedAt": (
            datetime.now(timezone.utc).isoformat()
        ),

        "source": "EODHD",

        "benchmark": BENCHMARK,

        "fxTicker": FX_TICKER,

        "fxQuoteConvention": "USD per EUR",

        "quotes": quotes,

        "objSystemHealth": {

            "status": status,

            "instrumentsExpected": total,

            "quotesAvailable": len(quotes),

            "quotesFetched": successful,

            "quotesRetained": retained,

            "quotesMissing": missing

        },

        "errors": errors

    }


    # -------------------------------------------------
    # SUMMARY
    # -------------------------------------------------

    print("\nMARKET PULSE SUMMARY")

    print(f"Expected: {total}")

    print(f"Fetched: {successful}")

    print(f"Retained: {retained}")

    print(f"Missing: {missing}")

    print(f"Errors: {len(errors)}")

    print(f"Status: {status}")

    return output


# =====================================================
# 06 · MAIN · ATOMIC JSON UPDATE
# =====================================================

if __name__ == "__main__":

    try:

        output = build_market_pulse()

        output_path = Path(OUTPUT_FILE)

        temporary_path = (
            output_path.with_suffix(".json.tmp")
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

        print(
            f"\nUPDATED: {OUTPUT_FILE}"
        )

    except Exception as e:

        message = str(e).replace(
            EODHD_TOKEN,
            "[REDACTED]"
        )

        raise RuntimeError(message) from None
