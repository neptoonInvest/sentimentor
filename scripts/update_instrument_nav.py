import os
import json
import math
import requests

from datetime import datetime, timedelta, timezone
from pathlib import Path


EODHD_TOKEN = os.environ["EODHD_TOKEN"]

EODHD_URL = "https://eodhd.com/api/eod"

INPUT_FILE = "systemFixedPortfolios.json"
OUTPUT_FILE = "systemInstrumentNAV.json"

BASE_DATE = "2023-12-31"
BASE_NAV = 100.0

BENCHMARK = "EUNL.XETRA"
FX_TICKER = "EURUSD.FOREX"

OVERLAP_DAYS = 14
MAX_STALE_DAYS = 4

COLUMNS = [
    "date",
    "priceLocal",
    "adjCloseLocal",
    "retDailyAdjClose_Local",
    "retDailyEUR_FX",
    "retDailyAdjClose_EUR",
    "navLocal",
    "navEUR"
]


# =====================================================
# 01 · LOAD EXISTING DATABASE
# =====================================================

def load_database():

    with open(OUTPUT_FILE, encoding="utf-8") as f:

        data = json.load(f)

    if data["version"] != "2.0":

        raise ValueError("Invalid database version")

    if data["baseDate"] != BASE_DATE:

        raise ValueError("Invalid base date")

    if data["baseNAV"] != BASE_NAV:

        raise ValueError("Invalid base NAV")

    if data["columns"] != COLUMNS:

        raise ValueError("Invalid instrument columns")

    if data["referenceCurrency"] != "EUR":

        raise ValueError("Invalid reference currency")

    if data["fxAdjustment"] != "USD-only":

        raise ValueError("Invalid FX adjustment")

    if data["fxTicker"] != FX_TICKER:

        raise ValueError("Invalid FX ticker")

    if data.get("errors"):

        raise ValueError("Unresolved database errors")

    return data


# =====================================================
# 02 · EXTRACT UNIQUE TICKERS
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

    return list(dict.fromkeys(tickers))


# =====================================================
# 03 · VALIDATE EXISTING VALUATION CALENDAR
# =====================================================

def validate_database(data, tickers):

    instruments = data["objInstruments"]
    references = data["objReferences"]

    if set(tickers) != set(instruments):

        raise ValueError(
            "Instrument universe mismatch"
        )

    if set(tickers) != set(references):

        raise ValueError(
            "Instrument references mismatch"
        )

    common_dates = None

    for ticker in tickers:

        history = instruments[ticker]

        if not history:

            raise ValueError(
                f"{ticker}: Empty history"
            )

        dates = [
            row[0]
            for row in history
        ]

        if dates != sorted(set(dates)):

            raise ValueError(
                f"{ticker}: Invalid history calendar"
            )

        if dates[0] != BASE_DATE:

            raise ValueError(
                f"{ticker}: Invalid base date"
            )

        if common_dates is None:

            common_dates = dates

        elif dates != common_dates:

            raise ValueError(
                f"{ticker}: Calendar mismatch"
            )

        if (
            references[ticker]["lastValuationDate"]
            != dates[-1]
        ):

            raise ValueError(
                f"{ticker}: Reference date mismatch"
            )

    return common_dates[-1]


# =====================================================
# 04 · DETERMINE FETCH WINDOW
# =====================================================

def get_fetch_window(data, last_valuation_date):

    reference_dates = [
        last_valuation_date
    ]

    for reference in data["objReferences"].values():

        reference_dates.append(
            reference["lastPriceDate"]
        )

        reference_dates.append(
            reference["lastFXDate"]
        )

    earliest_date = min(reference_dates)

    start_date = (
        datetime.strptime(
            earliest_date,
            "%Y-%m-%d"
        )
        - timedelta(days=OVERLAP_DAYS)
    ).strftime("%Y-%m-%d")

    end_date = (
        datetime.now(timezone.utc)
        - timedelta(days=1)
    ).strftime("%Y-%m-%d")

    return start_date, end_date


# =====================================================
# 05 · FETCH EODHD DATA
# =====================================================

def fetch_eod_data(
    ticker,
    start_date,
    end_date
):

    response = requests.get(
        f"{EODHD_URL}/{ticker}",
        params={
            "api_token": EODHD_TOKEN,
            "from": start_date,
            "to": end_date,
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
# 06 · VALIDATE NUMERIC PRICES
# =====================================================

def valid_price(value):

    try:

        value = float(value)

    except (TypeError, ValueError):

        return None

    if not math.isfinite(value):

        return None

    if value <= 0:

        return None

    return value


# =====================================================
# 07 · FETCH CURRENCY HISTORY
# =====================================================

def fetch_currency_history(
    start_date,
    end_date
):

    data = fetch_eod_data(
        FX_TICKER,
        start_date,
        end_date
    )

    prices = {}

    for row in data:

        date = row.get("date")

        close = valid_price(
            row.get("close")
        )

        if date is None or close is None:

            continue

        if date > end_date:

            continue

        prices[date] = close

    if not prices:

        raise ValueError(
            "No valid EURUSD observations"
        )

    print(
        f"EURUSD · {len(prices)} observations "
        f"· Latest {max(prices)}",
        flush=True
    )

    return prices


# =====================================================
# 08 · FETCH INSTRUMENT HISTORY
# =====================================================

def fetch_daily_prices(
    ticker,
    start_date,
    end_date
):

    data = fetch_eod_data(
        ticker,
        start_date,
        end_date
    )

    prices = {}

    for row in data:

        date = row.get("date")

        raw_close = valid_price(
            row.get("close")
        )

        adjusted_close = valid_price(
            row.get("adjusted_close")
        )

        if (
            date is None
            or raw_close is None
            or adjusted_close is None
        ):

            continue

        if date > end_date:

            continue

        prices[date] = {
            "close": raw_close,
            "adjustedClose": adjusted_close
        }

    if not prices:

        raise ValueError(
            f"{ticker}: No valid prices"
        )

    return prices


# =====================================================
# 09 · VALIDATE PRICE FRESHNESS
# =====================================================

def validate_freshness(
    ticker,
    last_price_date,
    end_date
):

    stale_days = (
        datetime.strptime(
            end_date,
            "%Y-%m-%d"
        )
        -
        datetime.strptime(
            last_price_date,
            "%Y-%m-%d"
        )
    ).days

    if stale_days > MAX_STALE_DAYS:

        raise ValueError(
            f"{ticker}: Price history stale "
            f"by {stale_days} calendar days"
        )


# =====================================================
# 10 · UPDATE SINGLE INSTRUMENT
# =====================================================

def update_instrument(
    ticker,
    history,
    reference,
    prices,
    currency_history,
    valuation_dates,
    exchange_dates,
    unavailable_returns,
    fetch_failed=False
):

    is_usd = ticker.endswith(".US")

    last_valuation_date = history[-1][0]

    last_price_date = reference["lastPriceDate"]

    last_fx_date = reference["lastFXDate"]


    # -------------------------------------------------
    # REQUIRE OVERLAPPING PRICE OBSERVATION
    # -------------------------------------------------

    pending_recovery = reference.get("pendingPriceRecovery", False)
    # Missing overlap is an instrument-level availability event.
    # Never use an unverified adjusted-close ratio as a valid return.
    missing_anchor = last_price_date not in prices
    if missing_anchor:
        pending_recovery = True

    if is_usd and last_fx_date not in currency_history:
        raise ValueError(f"{ticker}: Missing overlapping FX price on {last_fx_date}")

    # Late prices cannot rewrite published history. Re-anchor only on
    # the next new observation, which is excluded from portfolio returns.
    late_dates = [d for d in prices if last_price_date < d <= last_valuation_date]
    if late_dates:
        pending_recovery = True
        print(f"{ticker} · Late prices ignored: {late_dates}", flush=True)

    # -------------------------------------------------
    # LOAD EXISTING NAV
    # -------------------------------------------------

    previous_close = history[-1][1]

    previous_adj_close = history[-1][2]

    nav_local = history[-1][6]

    nav_eur = history[-1][7]

    previous_eurusd = (
        currency_history[last_fx_date]
        if is_usd
        else reference["lastEURUSD"]
    )


    # -------------------------------------------------
    # REBASE ADJUSTED CLOSE RETURN CALCULATION
    #
    # Use the overlapping adjusted close from
    # the CURRENT API response.
    #
    # Existing historical rows remain untouched.
    # -------------------------------------------------

    return_anchor = (
        prices[last_price_date]["adjustedClose"]
        if not missing_anchor else reference["lastAdjustedClose"]
    )

    unavailable_dates = set(unavailable_returns.get(ticker, []))
    missing_price_dates = []
    recovery_dates = []
    appended = 0


    # -------------------------------------------------
    # APPEND NEW VALUATION DATES
    # -------------------------------------------------

    for date in valuation_dates:

        if date <= last_valuation_date:

            continue

        ret_daily_local = 0.0

        ret_daily_fx = 0.0

        current_close = previous_close

        current_adj_close = previous_adj_close

        current_eurusd = previous_eurusd


        # ---------------------------------------------
        # LOCAL STOCK RETURN
        # ---------------------------------------------

        if date in prices:

            current_close = prices[date]["close"]

            current_adj_close = (
                prices[date]["adjustedClose"]
            )

            ret_daily_local = (
                0.0 if missing_anchor else current_adj_close / return_anchor - 1
            )
            missing_anchor = False

            return_anchor = current_adj_close

            last_price_date = date

            if pending_recovery:
                unavailable_dates.add(date)
                recovery_dates.append(date)
                pending_recovery = False

        elif fetch_failed or date in exchange_dates:
            missing_price_dates.append(date)
            unavailable_dates.add(date)
            pending_recovery = True

        elif pending_recovery:
            unavailable_dates.add(date)


        # ---------------------------------------------
        # DAILY FX RETURN
        # ---------------------------------------------

        if date in currency_history:

            current_eurusd = currency_history[date]

            last_fx_date = date

        if is_usd:

            ret_daily_fx = (
                previous_eurusd
                / current_eurusd
                - 1
            )


        # ---------------------------------------------
        # COMBINED EUR RETURN
        # ---------------------------------------------

        ret_daily_eur = (
            (1 + ret_daily_local)
            * (1 + ret_daily_fx)
            - 1
        )


        # ---------------------------------------------
        # COMPOUND EXISTING NAV
        # ---------------------------------------------

        nav_local *= (
            1 + ret_daily_local
        )

        nav_eur *= (
            1 + ret_daily_eur
        )

        if (
            not math.isfinite(nav_local)
            or not math.isfinite(nav_eur)
            or nav_local <= 0
            or nav_eur <= 0
        ):

            raise ValueError(
                f"{ticker}: Invalid NAV on {date}"
            )


        # ---------------------------------------------
        # APPEND DAILY OBSERVATION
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
        # UPDATE DAILY STATE
        # ---------------------------------------------

        previous_close = current_close

        previous_adj_close = current_adj_close

        previous_eurusd = current_eurusd

        appended += 1


    # -------------------------------------------------
    # UPDATE INSTRUMENT REFERENCES
    # -------------------------------------------------

    reference.update({
        "isUSD": is_usd,
        "lastPriceDate": last_price_date,
        "lastAdjustedClose": return_anchor,
        "lastClose": previous_close,
        "lastFXDate": last_fx_date,
        "lastEURUSD": previous_eurusd,
        "lastValuationDate": history[-1][0],
        "lastNAVLocal": nav_local,
        "lastNAVEUR": nav_eur,
        "pendingPriceRecovery": pending_recovery
    })

    if unavailable_dates:
        unavailable_returns[ticker] = sorted(unavailable_dates)

    if missing_price_dates:

        print(
            f"{ticker} · Missing price observations: "
            f"{missing_price_dates}",
            flush=True
        )

    if recovery_dates:
        print(
            f"{ticker} · Price recovery dates: {recovery_dates}",
            flush=True
        )

    return appended


# =====================================================
# 11 · DAILY DATABASE UPDATE
# =====================================================

def update_database():

    data = load_database()

    tickers = load_tickers()

    last_valuation_date = validate_database(
        data,
        tickers
    )

    start_date, end_date = get_fetch_window(
        data,
        last_valuation_date
    )

    print("\nSENTIMENTOR · INSTRUMENT NAV UPDATE")

    print(f"Instruments: {len(tickers)}")

    print(
        f"Last valuation date: "
        f"{last_valuation_date}"
    )

    print(f"Fetch from: {start_date}")

    print(f"Fetch to: {end_date}")


    # -------------------------------------------------
    # NOTHING TO UPDATE
    # -------------------------------------------------

    if end_date <= last_valuation_date:

        print("\nNo new eligible valuation dates")

        return None


    # -------------------------------------------------
    # FETCH EURUSD ONCE
    # -------------------------------------------------

    currency_history = fetch_currency_history(
        start_date,
        end_date
    )

    validate_freshness(
        FX_TICKER,
        max(currency_history),
        end_date
    )


    # -------------------------------------------------
    # FETCH ALL INSTRUMENTS
    # -------------------------------------------------

    objPrices = {}

    errors = {}

    total = len(tickers)

    for i, ticker in enumerate(
        tickers,
        start=1
    ):

        try:

            prices = fetch_daily_prices(
                ticker,
                start_date,
                end_date
            )

            objPrices[ticker] = prices
            # Staleness is diagnostic, not a global abort.
            try:
                validate_freshness(ticker, max(prices), end_date)
            except ValueError as warning:
                print(f"WARNING: {warning}", flush=True)

            print(
                f"[{i}/{total}] {ticker} "
                f"OK · {len(prices)} prices "
                f"· Latest {max(prices)}",
                flush=True
            )

        except Exception as e:

            message = str(e).replace(
                EODHD_TOKEN,
                "[REDACTED]"
            )

            errors[ticker] = message
            objPrices[ticker] = {}

            print(
                f"[{i}/{total}] {ticker} "
                f"ERROR: {message}",
                flush=True
            )


    # -------------------------------------------------
    # PROTECT AGAINST SYSTEM-WIDE FETCH FAILURE
    # -------------------------------------------------

    if len(errors) == len(tickers):
        raise RuntimeError("All instrument fetches failed. Existing database preserved.")

    # If some requests failed and no stock has a new observation,
    # we cannot distinguish a holiday from a broad provider outage.
    if errors and not any(d > last_valuation_date for p in objPrices.values() for d in p):
        raise RuntimeError("No fresh stock observations during fetch failures. Existing database preserved.")


    # -------------------------------------------------
    # BUILD NEW COMMON VALUATION CALENDAR
    # -------------------------------------------------

    valuation_dates = set(
        currency_history.keys()
    )

    for prices in objPrices.values():

        valuation_dates.update(
            prices.keys()
        )

    valuation_dates = sorted([
        date
        for date in valuation_dates
        if (
            last_valuation_date < date
            <= end_date
        )
    ])

    if not valuation_dates:

        print("\nNo new market observations")

        return None

    print(
        f"\nNew valuation dates: "
        f"{valuation_dates}"
    )


    # -------------------------------------------------
    # VALIDATE CURRENCY HISTORY CONTINUITY
    # -------------------------------------------------

    existing_currency_history = dict(
        data["objCurrencies"][FX_TICKER]
    )

    last_currency_date = max(
        existing_currency_history
    )

    late_fx_dates = [
        date
        for date in currency_history
        if (
            last_currency_date < date
            <= last_valuation_date
        )
    ]

    if late_fx_dates:

        raise ValueError(
            f"Late historical FX observations: "
            f"{late_fx_dates}"
        )


    # -------------------------------------------------
    # ESTABLISH EXCHANGE ACTIVITY
    # -------------------------------------------------

    exchange_activity = {}

    for ticker, prices in objPrices.items():
        exchange = ticker.rsplit(".", 1)[-1]
        exchange_activity.setdefault(exchange, set()).update(prices.keys())

    unavailable_returns = data.setdefault("objUnavailableReturns", {})

    # -------------------------------------------------
    # UPDATE ALL INSTRUMENT HISTORIES
    # -------------------------------------------------

    total_appended = 0

    for ticker in tickers:

        exchange = ticker.rsplit(".", 1)[-1]

        appended = update_instrument(
            ticker,
            data["objInstruments"][ticker],
            data["objReferences"][ticker],
            objPrices[ticker],
            currency_history,
            valuation_dates,
            exchange_activity[exchange],
            unavailable_returns,
            fetch_failed=ticker in errors
        )

        total_appended += appended

        reference = (
            data["objReferences"][ticker]
        )

        print(
            f"{ticker} · "
            f"Appended {appended} · "
            f"NAV LOCAL "
            f"{reference['lastNAVLocal']:.2f} · "
            f"NAV EUR "
            f"{reference['lastNAVEUR']:.2f}",
            flush=True
        )


    # -------------------------------------------------
    # APPEND CURRENCY OBSERVATIONS
    # -------------------------------------------------

    for date, close in sorted(
        currency_history.items()
    ):

        if date > last_valuation_date:

            data["objCurrencies"][FX_TICKER].append([
                date,
                close
            ])


    # -------------------------------------------------
    # FINAL VALIDATION
    # -------------------------------------------------

    expected_appended = (
        len(tickers)
        * len(valuation_dates)
    )

    if total_appended != expected_appended:

        raise ValueError(
            "Unexpected observation count"
        )

    final_date = validate_database(
        data,
        tickers
    )

    if final_date != valuation_dates[-1]:

        raise ValueError(
            "Final valuation date mismatch"
        )


    # -------------------------------------------------
    # UPDATE DATABASE METADATA
    # -------------------------------------------------

    data["updatedAt"] = (
        datetime.now(timezone.utc).isoformat()
    )

    data["lastValuationDate"] = final_date

    data["errors"] = {}
    data["availabilityWarnings"] = errors

    print("\nINSTRUMENT UPDATE SUMMARY")

    print(f"Instruments: {len(tickers)}")

    print(
        f"New valuation dates: "
        f"{len(valuation_dates)}"
    )

    print(
        f"Observations appended: "
        f"{total_appended}"
    )

    print(f"Last valuation date: {final_date}")

    print(f"Isolated fetch failures: {len(errors)}")

    return data


# =====================================================
# 12 · MAIN · ATOMIC DATABASE UPDATE
# =====================================================

if __name__ == "__main__":

    try:

        output = update_database()

        if output is None:

            print("\nDATABASE UNCHANGED")

        else:

            output_path = Path(OUTPUT_FILE)

            temporary_path = (
                output_path.with_suffix(
                    ".json.tmp"
                )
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
