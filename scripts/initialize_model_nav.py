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

    if instrument_data.get("referenceCurrency") != "EUR":

        raise ValueError("Instrument currency mismatch")

    if instrument_data.get("fxAdjustment") != "USD-only":

        raise ValueError("Instrument FX adjustment mismatch")

    columns = instrument_data["columns"]

    required_columns = [
        "date",
        "retDailyAdjClose_EUR",
        "navEUR"
    ]

    for column in required_columns:

        if column not in columns:

            raise ValueError(
                f"Missing instrument column: {column}"
            )

    instruments = instrument_data["objInstruments"]

    return portfolios, instruments, instrument_data


# =====================================================
# 02 · CALCULATE MODEL NAV
# =====================================================

def calculate_model_nav(
    portfolio,
    instruments,
    columns
):

    model_no = portfolio["modelNo"]

    holdings = portfolio["arrayHoldings"]

    if not holdings:

        raise ValueError(f"Model {model_no}: No holdings")

    idx_date = columns.index("date")

    idx_return = columns.index(
        "retDailyAdjClose_EUR"
    )

    idx_nav = columns.index("navEUR")

    weights = {}
    histories = {}


    # -------------------------------------------------
    # VALIDATE HOLDINGS AND EXTRACT DAILY EUR RETURNS
    # -------------------------------------------------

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

        if not series:

            raise ValueError(
                f"{ticker}: Empty instrument history"
            )

        if series[0][idx_date] != BASE_DATE:

            raise ValueError(
                f"{ticker}: Invalid base date"
            )

        if series[0][idx_nav] != BASE_NAV:

            raise ValueError(
                f"{ticker}: Invalid base NAV"
            )

        history = {}

        for row in series:

            date = row[idx_date]

            daily_return = float(
                row[idx_return]
            )

            if date in history:

                raise ValueError(
                    f"{ticker}: Duplicate date {date}"
                )

            if (
                not math.isfinite(daily_return)
                or daily_return <= -1.0
            ):

                raise ValueError(
                    f"{ticker}: Invalid return on {date}"
                )

            history[date] = daily_return

        if history[BASE_DATE] != 0.0:

            raise ValueError(
                f"{ticker}: Invalid base return"
            )

        histories[ticker] = history


    # -------------------------------------------------
    # VALIDATE FIXED WEIGHTS
    # -------------------------------------------------

    total_weight = math.fsum(
        weights.values()
    )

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
    # VALIDATE COMMON VALUATION CALENDAR
    # -------------------------------------------------

    first_ticker = next(iter(histories))

    common_dates = set(
        histories[first_ticker].keys()
    )

    for ticker, history in histories.items():

        if set(history.keys()) != common_dates:

            raise ValueError(
                f"Model {model_no}: "
                f"Calendar mismatch for {ticker}"
            )

    dates = sorted([
        date
        for date in common_dates
        if date > BASE_DATE
    ])

    if not dates:

        raise ValueError(
            f"Model {model_no}: No trading observations"
        )


    # -------------------------------------------------
    # INITIALIZE MODEL NAV
    # -------------------------------------------------

    model_nav = BASE_NAV

    model_history = [
        [BASE_DATE, 0.0, BASE_NAV]
    ]


    # -------------------------------------------------
    # DAILY FIXED-WEIGHT COMPOUNDING
    # -------------------------------------------------

    for date in dates:

        model_return = math.fsum(
            weight * histories[ticker][date]
            for ticker, weight in weights.items()
        )

        model_nav *= (
            1 + model_return
        )

        if (
            not math.isfinite(model_nav)
            or model_nav <= 0
        ):

            raise ValueError(
                f"Model {model_no}: "
                f"Invalid NAV on {date}"
            )

        model_history.append([
            date,
            model_return,
            model_nav
        ])

    return model_history


# =====================================================
# 03 · BUILD MODEL NAV DATABASE
# =====================================================

def build_model_nav(
    portfolios,
    instruments,
    columns
):

    objModels = {}
    objReferences = {}

    total = len(portfolios)

    model_numbers = [
        p["modelNo"]
        for p in portfolios
    ]

    if sorted(model_numbers) != list(range(26)):

        raise ValueError(
            "Expected modelNo 0–25"
        )

    common_calendar = None

    for i, portfolio in enumerate(
        portfolios,
        start=1
    ):

        model_no = portfolio["modelNo"]

        history = calculate_model_nav(
            portfolio,
            instruments,
            columns
        )

        calendar = [
            row[0]
            for row in history
        ]

        if common_calendar is None:

            common_calendar = calendar

        elif calendar != common_calendar:

            raise ValueError(
                f"Model {model_no}: "
                "Model valuation calendar mismatch"
            )

        objModels[str(model_no)] = history

        last_date = history[-1][0]

        last_return = history[-1][1]

        last_nav = history[-1][2]

        objReferences[str(model_no)] = {
            "lastValuationDate": last_date,
            "lastDailyReturnEUR": last_return,
            "lastNAVEUR": last_nav,
            "totalReturnEUR": (
                last_nav / BASE_NAV - 1
            )
        }

        print(
            f"[{i}/{total}] "
            f"Model {model_no} · "
            f"{portfolio['modelLabel']} · "
            f"{len(history)} observations · "
            f"NAV EUR {last_nav:.2f} · "
            f"Daily {last_return * 100:+.2f}%",
            flush=True
        )

    print("\nMODEL NAV SUMMARY")
    print(f"Requested: {total}")
    print(f"Successful: {len(objModels)}")
    print(f"Last valuation date: {common_calendar[-1]}")

    return objModels, objReferences


# =====================================================
# 04 · EXTRACT BENCHMARK HISTORY
# =====================================================

def build_benchmark_history(
    instruments,
    columns,
    benchmark
):

    if benchmark not in instruments:

        raise ValueError(
            "Benchmark history unavailable"
        )

    idx_date = columns.index("date")

    idx_return = columns.index(
        "retDailyAdjClose_EUR"
    )

    idx_nav = columns.index("navEUR")

    history = []

    for row in instruments[benchmark]:

        history.append([
            row[idx_date],
            row[idx_return],
            row[idx_nav]
        ])

    return history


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

    portfolios, instruments, instrument_data = (
        load_data()
    )

    columns = instrument_data["columns"]

    models, references = build_model_nav(
        portfolios,
        instruments,
        columns
    )

    benchmark = instrument_data["benchmark"]

    benchmark_history = build_benchmark_history(
        instruments,
        columns,
        benchmark
    )

    benchmark_dates = [
        row[0]
        for row in benchmark_history
    ]

    model_dates = [
        row[0]
        for row in models["0"]
    ]

    if benchmark_dates != model_dates:

        raise ValueError(
            "Benchmark valuation calendar mismatch"
        )

    output = {
        "version": "2.0",
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "instrumentDataUpdatedAt": instrument_data["updatedAt"],
        "baseDate": BASE_DATE,
        "baseNAV": BASE_NAV,
        "frequency": "daily",
        "priceField": "adjusted_close",
        "referenceCurrency": "EUR",
        "fxAdjustment": "USD-only",
        "weightMethod": "fixed",
        "rebalanceFrequency": "daily",
        "lastValuationDate": model_dates[-1],

        "columns": [
            "date",
            "retDailyAdjClose_EUR",
            "navEUR"
        ],

        "benchmark": benchmark,

        "objBenchmark": {
            benchmark: benchmark_history
        },

        "objModels": models,
        "objReferences": references,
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
