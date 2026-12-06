import json
import math

from datetime import datetime, timezone
from pathlib import Path


BASE_DATE = "2023-12-31"
BASE_NAV = 100.0

PORTFOLIOS_FILE = "systemFixedPortfolios.json"
INSTRUMENTS_FILE = "systemInstrumentNAV.json"
OUTPUT_FILE = "systemModelNAV.json"


# =====================================================
# 01 · LOAD SOURCE DATA
# =====================================================

def load_data():

    with open(PORTFOLIOS_FILE, encoding="utf-8") as f:

        portfolios = json.load(f)["arrayPortfolios"]

    with open(INSTRUMENTS_FILE, encoding="utf-8") as f:

        instrument_data = json.load(f)

    if instrument_data["baseDate"] != BASE_DATE:

        raise ValueError("Instrument base date mismatch")

    if instrument_data["baseNAV"] != BASE_NAV:

        raise ValueError("Instrument base NAV mismatch")

    if instrument_data.get("errors"):

        raise ValueError("Unresolved instrument NAV errors")

    instruments = instrument_data["objInstruments"]

    return portfolios, instruments, instrument_data


# =====================================================
# 02 · CALCULATE MODEL NAV
# =====================================================

def calculate_model_nav(portfolio, instruments):

    model_no = portfolio["modelNo"]

    holdings = portfolio["arrayHoldings"]

    if not holdings:

        raise ValueError(f"Model {model_no}: No holdings")

    weights = {}
    histories = {}

    for holding in holdings:

        ticker = holding["tickerExchange"]

        weight = float(holding["weight"])

        if not math.isfinite(weight) or weight <= 0:

            raise ValueError(
                f"Model {model_no}: Invalid weight {ticker}"
            )

        if ticker in weights:

            raise ValueError(
                f"Model {model_no}: Duplicate ticker {ticker}"
            )

        if ticker not in instruments:

            raise ValueError(
                f"Model {model_no}: Missing history {ticker}"
            )

        weights[ticker] = weight

        series = instruments[ticker]

        history = dict(series)

        if len(history) != len(series):

            raise ValueError(
                f"{ticker}: Duplicate history dates"
            )

        if history.get(BASE_DATE) != BASE_NAV:

            raise ValueError(
                f"{ticker}: Invalid base NAV"
            )

        for date, nav in history.items():

            if not math.isfinite(nav) or nav <= 0:

                raise ValueError(
                    f"{ticker}: Invalid NAV on {date}"
                )

        histories[ticker] = history

    total_weight = sum(weights.values())

    if not math.isclose(
        total_weight,
        1.0,
        rel_tol=0,
        abs_tol=0.000001
    ):

        raise ValueError(
            f"Model {model_no}: "
            f"Weights sum to {total_weight}"
        )


    # -------------------------------------------------
    # UNION OF CONSTITUENT TRADING DATES
    # -------------------------------------------------

    dates = sorted({
        date
        for history in histories.values()
        for date in history
        if date > BASE_DATE
    })

    if not dates:

        raise ValueError(
            f"Model {model_no}: No trading observations"
        )


    # -------------------------------------------------
    # INITIALIZE MODEL
    # -------------------------------------------------

    previous_navs = {
        ticker: BASE_NAV
        for ticker in weights
    }

    model_nav = BASE_NAV

    model_history = [
        [BASE_DATE, BASE_NAV]
    ]


    # -------------------------------------------------
    # DAILY FIXED-WEIGHT COMPOUNDING
    # -------------------------------------------------

    for date in dates:

        model_return = 0.0

        for ticker, weight in weights.items():

            previous_nav = previous_navs[ticker]

            current_nav = histories[ticker].get(
                date,
                previous_nav
            )

            daily_return = (
                current_nav / previous_nav - 1
            )

            model_return += (
                weight * daily_return
            )

            previous_navs[ticker] = current_nav

        model_nav *= (
            1 + model_return
        )

        model_history.append([
            date,
            model_nav
        ])

    return model_history


# =====================================================
# 03 · BUILD MODEL NAV DATABASE
# =====================================================

def build_model_nav(portfolios, instruments):

    objModels = {}

    total = len(portfolios)

    model_numbers = [
        p["modelNo"]
        for p in portfolios
    ]

    if sorted(model_numbers) != list(range(26)):

        raise ValueError(
            "Expected modelNo 0–25"
        )

    for i, portfolio in enumerate(
        portfolios,
        start=1
    ):

        model_no = portfolio["modelNo"]

        history = calculate_model_nav(
            portfolio,
            instruments
        )

        objModels[str(model_no)] = history

        print(
            f"[{i}/{total}] "
            f"Model {model_no} · "
            f"{portfolio['modelLabel']} · "
            f"{len(history)} observations · "
            f"NAV {history[-1][1]:.2f}",
            flush=True
        )

    print("\nMODEL NAV SUMMARY")
    print(f"Requested: {total}")
    print(f"Successful: {len(objModels)}")

    return objModels


# =====================================================
# 04 · MAIN
# =====================================================

if __name__ == "__main__":

    output_path = Path(OUTPUT_FILE)

    if output_path.exists():

        raise RuntimeError(
            f"{OUTPUT_FILE} already exists. "
            "Initialization aborted to protect NAV history."
        )

    portfolios, instruments, instrument_data = (
        load_data()
    )

    models = build_model_nav(
        portfolios,
        instruments
    )

    output = {
        "version": "1.0",
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "instrumentDataUpdatedAt": instrument_data["updatedAt"],
        "baseDate": BASE_DATE,
        "baseNAV": BASE_NAV,
        "frequency": "daily",
        "priceField": "adjusted_close",
        "currencyBasis": "local",
        "weightMethod": "fixed",
        "rebalanceFrequency": "daily",
        "benchmark": instrument_data["benchmark"],
        "objModels": models,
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
