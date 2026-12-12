import json
import math

from datetime import datetime, timezone
from pathlib import Path


BASE_DATE = "2023-12-31"
BASE_NAV = 100.0

PORTFOLIOS_FILE = "systemFixedPortfolios.json"
INSTRUMENTS_FILE = "systemInstrumentNAV.json"
OUTPUT_FILE = "systemModelNAV.json"

BENCHMARK = "EUNL.XETRA"

MODEL_COLUMNS = [
    "date",
    "retDailyAdjClose_EUR",
    "navEUR"
]


# =====================================================
# 01 · LOAD SOURCE DATABASES
# =====================================================

def load_data():

    with open(PORTFOLIOS_FILE, encoding="utf-8") as f:

        portfolios = json.load(f)["arrayPortfolios"]

    with open(INSTRUMENTS_FILE, encoding="utf-8") as f:

        instrument_data = json.load(f)

    with open(OUTPUT_FILE, encoding="utf-8") as f:

        model_data = json.load(f)

    return (
        portfolios,
        instrument_data,
        model_data
    )


# =====================================================
# 02 · VALIDATE DATABASE METADATA
# =====================================================

def validate_metadata(
    portfolios,
    instrument_data,
    model_data
):

    for data in [
        instrument_data,
        model_data
    ]:

        if data["version"] != "2.0":

            raise ValueError(
                "Invalid database version"
            )

        if data["baseDate"] != BASE_DATE:

            raise ValueError(
                "Base date mismatch"
            )

        if data["baseNAV"] != BASE_NAV:

            raise ValueError(
                "Base NAV mismatch"
            )

        if data["referenceCurrency"] != "EUR":

            raise ValueError(
                "Reference currency mismatch"
            )

        if data["fxAdjustment"] != "USD-only":

            raise ValueError(
                "FX adjustment mismatch"
            )

        if data["benchmark"] != BENCHMARK:

            raise ValueError(
                "Benchmark mismatch"
            )

        if data.get("errors"):

            raise ValueError(
                "Unresolved database errors"
            )

    if model_data["columns"] != MODEL_COLUMNS:

        raise ValueError(
            "Invalid model columns"
        )

    if model_data["weightMethod"] != "fixed":

        raise ValueError(
            "Invalid model weight method"
        )

    if model_data["rebalanceFrequency"] != "daily":

        raise ValueError(
            "Invalid rebalancing frequency"
        )

    model_numbers = sorted([
        portfolio["modelNo"]
        for portfolio in portfolios
    ])

    if model_numbers != list(range(26)):

        raise ValueError(
            "Expected modelNo 0–25"
        )

    expected_models = {
        str(model_no)
        for model_no in model_numbers
    }

    if set(model_data["objModels"]) != expected_models:

        raise ValueError(
            "Model database mismatch"
        )

    if set(model_data["objReferences"]) != expected_models:

        raise ValueError(
            "Model references mismatch"
        )


# =====================================================
# 03 · VALIDATE EXISTING MODEL CALENDAR
# =====================================================

def validate_model_calendar(model_data):

    common_dates = None

    for model_no, history in (
        model_data["objModels"].items()
    ):

        if not history:

            raise ValueError(
                f"Model {model_no}: Empty history"
            )

        dates = [
            row[0]
            for row in history
        ]

        if dates != sorted(set(dates)):

            raise ValueError(
                f"Model {model_no}: Invalid calendar"
            )

        if dates[0] != BASE_DATE:

            raise ValueError(
                f"Model {model_no}: Invalid base date"
            )

        if history[0][2] != BASE_NAV:

            raise ValueError(
                f"Model {model_no}: Invalid base NAV"
            )

        last_nav = history[-1][2]

        if not math.isfinite(last_nav) or last_nav <= 0:

            raise ValueError(
                f"Model {model_no}: Invalid last NAV"
            )

        reference = (
            model_data["objReferences"][model_no]
        )

        if reference["lastValuationDate"] != dates[-1]:

            raise ValueError(
                f"Model {model_no}: Reference date mismatch"
            )

        if reference["lastNAVEUR"] != last_nav:

            raise ValueError(
                f"Model {model_no}: Reference NAV mismatch"
            )

        if common_dates is None:

            common_dates = dates

        elif dates != common_dates:

            raise ValueError(
                f"Model {model_no}: Calendar mismatch"
            )

    benchmark_history = (
        model_data["objBenchmark"][BENCHMARK]
    )

    benchmark_dates = [
        row[0]
        for row in benchmark_history
    ]

    if benchmark_dates != common_dates:

        raise ValueError(
            "Existing benchmark calendar mismatch"
        )

    if model_data["lastValuationDate"] != common_dates[-1]:

        raise ValueError(
            "Model valuation date mismatch"
        )

    return common_dates


# =====================================================
# 04 · EXTRACT INSTRUMENT DAILY RETURNS
# =====================================================

def extract_instrument_returns(
    instrument_data,
    model_dates
):

    columns = instrument_data["columns"]

    idx_date = columns.index("date")

    idx_return = columns.index(
        "retDailyAdjClose_EUR"
    )

    idx_nav = columns.index("navEUR")

    instruments = (
        instrument_data["objInstruments"]
    )

    objReturns = {}

    common_dates = [
        row[idx_date]
        for row in instruments[BENCHMARK]
    ]

    last_model_date = model_dates[-1]

    if common_dates[:len(model_dates)] != model_dates:

        raise ValueError(
            "Benchmark historical calendar mismatch"
        )

    for ticker, history in instruments.items():

        if not history:

            raise ValueError(
                f"{ticker}: Empty history"
            )

        dates = [
            row[idx_date]
            for row in history
        ]

        if dates != sorted(set(dates)):

            raise ValueError(
                f"{ticker}: Invalid calendar"
            )

        if dates[0] != BASE_DATE:

            raise ValueError(
                f"{ticker}: Invalid base date"
            )

        if history[0][idx_nav] != BASE_NAV:

            raise ValueError(
                f"{ticker}: Invalid base NAV"
            )

        if dates != common_dates:

            print(
                f"WARNING · {ticker}: "
                "Instrument calendar differs from benchmark",
                flush=True
            )

        returns = {}

        for row in history:

            date = row[idx_date]

            if date <= last_model_date:

                continue

            daily_return = float(
                row[idx_return]
            )

            if (
                not math.isfinite(daily_return)
                or daily_return <= -1.0
            ):

                raise ValueError(
                    f"{ticker}: Invalid return on {date}"
                )

            returns[date] = daily_return

        objReturns[ticker] = returns

    if not common_dates:

        raise ValueError(
            "Instrument calendar unavailable"
        )

    new_dates = [
        date
        for date in common_dates
        if date > last_model_date
    ]

    return objReturns, new_dates


# =====================================================
# 05 · VALIDATE AND EXTRACT MODEL WEIGHTS
# =====================================================

def get_model_weights(
    portfolio,
    instrument_returns
):

    model_no = portfolio["modelNo"]

    holdings = portfolio["arrayHoldings"]

    if not holdings:

        raise ValueError(
            f"Model {model_no}: No holdings"
        )

    weights = {}

    for holding in holdings:

        ticker = holding["tickerExchange"]

        weight = float(
            holding["weight"]
        )

        if not math.isfinite(weight) or weight <= 0:

            raise ValueError(
                f"Model {model_no}: Invalid weight {ticker}"
            )

        if ticker in weights:

            raise ValueError(
                f"Model {model_no}: Duplicate ticker {ticker}"
            )

        if ticker not in instrument_returns:

            raise ValueError(
                f"Model {model_no}: Missing instrument {ticker}"
            )

        weights[ticker] = weight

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

    return weights


# =====================================================
# 05B · ST DAILY PLAYER ROTATION
# =====================================================

class ModelUnavailable(Exception):
    """Expected market availability event, not a structural error."""


def get_effective_weights(
    portfolio, weights, instrument_returns,
    unavailable_returns, date
):
    def is_available(ticker):
        return (
            date in instrument_returns.get(ticker, {})
            and date not in unavailable_returns.get(ticker, [])
        )

    reserves = []
    for fallback in portfolio.get("arrayFallbacks", []):
        ticker = fallback["tickerExchange"]
        if ticker not in weights and ticker not in reserves and is_available(ticker):
            reserves.append(ticker)

    effective_weights = {}
    substitutions = []
    for ticker, weight in weights.items():
        if is_available(ticker):
            effective_weights[ticker] = weight
            continue
        if not reserves:
            raise ModelUnavailable(
                f"Model {portfolio['modelNo']}: No eligible reserve for {ticker} on {date}"
            )
        replacement = reserves.pop(0)
        effective_weights[replacement] = weight
        substitutions.append({"out": ticker, "in": replacement, "weight": weight})

    if len(effective_weights) != len(weights) or not math.isclose(
        math.fsum(effective_weights.values()), 1.0, rel_tol=0, abs_tol=0.000001
    ):
        raise ValueError("Invalid effective strategic weights")

    return effective_weights, substitutions


# =====================================================
# 06 · APPEND MODEL NAV OBSERVATIONS
# =====================================================

def update_single_model(
    portfolio,
    model_data,
    instrument_returns,
    new_dates,
    unavailable_returns
):

    model_no = str(
        portfolio["modelNo"]
    )

    weights = get_model_weights(
        portfolio,
        instrument_returns
    )

    history = (
        model_data["objModels"][model_no]
    )

    reference = (
        model_data["objReferences"][model_no]
    )

    model_nav = history[-1][2]
    reference.setdefault("lastValidValuationDate", history[-1][0])

    appended = 0


    # -------------------------------------------------
    # DAILY FIXED-WEIGHT COMPOUNDING
    # -------------------------------------------------

    for date in new_dates:

        effective_weights = weights
        substitutions = []
        blocked = None

        try:
            if 0 <= portfolio["modelNo"] <= 13:
                effective_weights, substitutions = get_effective_weights(
                    portfolio, weights, instrument_returns,
                    unavailable_returns, date
                )

            missing = [
                ticker for ticker in effective_weights
                if date not in instrument_returns.get(ticker, {})
                or date in unavailable_returns.get(ticker, [])
            ]
            if missing:
                raise ModelUnavailable(f"Unavailable returns: {missing}")

        except ModelUnavailable as exc:
            blocked = str(exc)
            substitutions = []

        if blocked is not None:
            model_return = 0.0
            model_data.setdefault("objUnavailableModels", {}).setdefault(
                model_no, {}
            )[date] = blocked
            print(f"Model {model_no} · {date} · CARRIED: {blocked}", flush=True)
        else:
            model_return = math.fsum(
                weight * instrument_returns[ticker][date]
                for ticker, weight in effective_weights.items()
            )
            reference["lastValidValuationDate"] = date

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

        history.append([
            date,
            model_return,
            model_nav
        ])

        if substitutions:
            model_data.setdefault("objSubstitutions", {}).setdefault(
                model_no, {}
            )[date] = substitutions

            for substitution in substitutions:
                print(
                    f"Model {model_no} · {date} · ROTATION: "
                    f"{substitution['out']} -> {substitution['in']} · "
                    f"Weight {substitution['weight']:.2%}",
                    flush=True
                )

        appended += 1


    # -------------------------------------------------
    # UPDATE MODEL REFERENCES
    # -------------------------------------------------

    reference.update({
        "lastValuationDate": history[-1][0],
        "lastDailyReturnEUR": history[-1][1],
        "lastNAVEUR": history[-1][2],
        "totalReturnEUR": (
            history[-1][2] / BASE_NAV - 1
        )
    })

    reference["valuationAvailable"] = history[-1][0] not in model_data.get("objUnavailableModels", {}).get(model_no, {})

    return appended


# =====================================================
# 07 · APPEND BENCHMARK HISTORY
# =====================================================

def update_benchmark(
    instrument_data,
    model_data,
    new_dates
):

    columns = instrument_data["columns"]

    idx_date = columns.index("date")

    idx_return = columns.index(
        "retDailyAdjClose_EUR"
    )

    idx_nav = columns.index("navEUR")

    instrument_history = (
        instrument_data["objInstruments"][BENCHMARK]
    )

    benchmark_history = (
        model_data["objBenchmark"][BENCHMARK]
    )

    last_benchmark_date = (
        benchmark_history[-1][0]
    )

    source_history = {
        row[idx_date]: row
        for row in instrument_history
    }


    # -------------------------------------------------
    # VALIDATE EXISTING BENCHMARK NAV ANCHOR
    # -------------------------------------------------

    source_nav = (
        source_history[last_benchmark_date][idx_nav]
    )

    stored_nav = benchmark_history[-1][2]

    if not math.isclose(
        source_nav,
        stored_nav,
        rel_tol=0.000000001,
        abs_tol=0.000000001
    ):

        raise ValueError(
            "Benchmark NAV anchor mismatch"
        )


    # -------------------------------------------------
    # APPEND NEW BENCHMARK OBSERVATIONS
    # -------------------------------------------------

    for date in new_dates:

        row = source_history[date]

        daily_return = row[idx_return]

        nav = row[idx_nav]

        if (
            not math.isfinite(daily_return)
            or daily_return <= -1.0
            or not math.isfinite(nav)
            or nav <= 0
        ):

            raise ValueError(
                f"Invalid benchmark observation on {date}"
            )

        benchmark_history.append([
            date,
            daily_return,
            nav
        ])

    unavailable = set(instrument_data.get("objUnavailableReturns", {}).get(BENCHMARK, []))
    if unavailable.intersection(new_dates):
        flags = model_data.setdefault("objUnavailableBenchmarkDates", [])
        flags[:] = sorted(set(flags).union(unavailable.intersection(new_dates)))

    return len(new_dates)


# =====================================================
# 08 · DAILY MODEL DATABASE UPDATE
# =====================================================

def update_database():

    (
        portfolios,
        instrument_data,
        model_data
    ) = load_data()

    validate_metadata(
        portfolios,
        instrument_data,
        model_data
    )

    model_dates = validate_model_calendar(
        model_data
    )

    last_model_date = model_dates[-1]

    instrument_returns, new_dates = (
        extract_instrument_returns(
            instrument_data,
            model_dates
        )
    )

    print("\nSENTIMENTOR · MODEL NAV UPDATE")

    print(f"Models: {len(portfolios)}")

    print(
        f"Last model valuation: "
        f"{last_model_date}"
    )

    print(
        f"New valuation dates: "
        f"{len(new_dates)}"
    )


    # -------------------------------------------------
    # NOTHING TO UPDATE
    # -------------------------------------------------

    if not new_dates:

        print("\nNo new model observations")

        return None

    print(f"New dates: {new_dates}")


    # -------------------------------------------------
    # UPDATE ALL MODELS
    # -------------------------------------------------

    total_appended = 0

    total = len(portfolios)

    for i, portfolio in enumerate(
        portfolios,
        start=1
    ):

        model_no = str(
            portfolio["modelNo"]
        )

        appended = update_single_model(
            portfolio,
            model_data,
            instrument_returns,
            new_dates,
            instrument_data.get("objUnavailableReturns", {})
        )

        total_appended += appended

        reference = (
            model_data["objReferences"][model_no]
        )

        print(
            f"[{i}/{total}] "
            f"Model {model_no} · "
            f"{portfolio['modelLabel']} · "
            f"Appended {appended} · "
            f"NAV EUR "
            f"{reference['lastNAVEUR']:.2f} · "
            f"Daily "
            f"{reference['lastDailyReturnEUR'] * 100:+.2f}%",
            flush=True
        )


    # -------------------------------------------------
    # UPDATE BENCHMARK
    # -------------------------------------------------

    benchmark_appended = update_benchmark(
        instrument_data,
        model_data,
        new_dates
    )

    print(
        f"\nBenchmark {BENCHMARK} · "
        f"Appended {benchmark_appended}",
        flush=True
    )


    # -------------------------------------------------
    # VALIDATE APPENDED OBSERVATIONS
    # -------------------------------------------------

    expected_appended = (
        len(portfolios)
        * len(new_dates)
    )

    if total_appended != expected_appended:

        raise ValueError(
            "Unexpected model observation count"
        )

    final_date = new_dates[-1]


    # -------------------------------------------------
    # UPDATE DATABASE METADATA
    # -------------------------------------------------

    model_data["updatedAt"] = (
        datetime.now(timezone.utc).isoformat()
    )

    model_data["instrumentDataUpdatedAt"] = (
        instrument_data["updatedAt"]
    )

    model_data["lastValuationDate"] = final_date

    model_data["errors"] = {}


    # -------------------------------------------------
    # FINAL CALENDAR VALIDATION
    # -------------------------------------------------

    final_calendar = validate_model_calendar(
        model_data
    )

    expected_calendar = (
        model_dates + new_dates
    )

    if final_calendar != expected_calendar:

        raise ValueError(
            "Final model calendar mismatch"
        )


    # -------------------------------------------------
    # SUMMARY
    # -------------------------------------------------

    print("\nMODEL UPDATE SUMMARY")

    print(f"Models: {len(portfolios)}")

    print(
        f"New valuation dates: "
        f"{len(new_dates)}"
    )

    print(
        f"Model observations appended: "
        f"{total_appended}"
    )

    print(
        f"Benchmark observations appended: "
        f"{benchmark_appended}"
    )

    print(f"Last valuation date: {final_date}")

    print("Errors: 0")

    return model_data


# =====================================================
# 09 · MAIN · ATOMIC DATABASE UPDATE
# =====================================================

if __name__ == "__main__":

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
