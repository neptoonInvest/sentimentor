import json
import numpy as np

from scipy.stats import linregress
from datetime import datetime, timezone


WINDOWS = [20, 50, 100]

WINDOW_WEIGHTS = {
    20: 0.50,
    50: 0.30,
    100: 0.20
}


# =====================================================
# 01 · LOAD DATA
# =====================================================

def load_data():

    with open("universe.json", encoding="utf-8") as f:
        universe = json.load(f)

    with open("daily_history.json", encoding="utf-8") as f:
        history = json.load(f)

    return universe, history


# =====================================================
# 02 · ALIGN DAILY RETURNS
# =====================================================

def align_returns(stock_history, market_history):

    stock = dict(stock_history)
    market = dict(market_history)

    dates = sorted(
        set(stock.keys()) & set(market.keys())
    )

    y = np.array(
        [stock[d] for d in dates],
        dtype=float
    )

    x = np.array(
        [market[d] for d in dates],
        dtype=float
    )

    valid = np.isfinite(x) & np.isfinite(y)

    return x[valid], y[valid]


# =====================================================
# 03 · OLS REGRESSION
# =====================================================

def calculate_ols(x, y, window):

    if len(x) < window:

        raise ValueError(
            f"Insufficient matched observations: {len(x)}"
        )

    x_window = x[-window:]
    y_window = y[-window:]

    result = linregress(
        x_window,
        y_window
    )

    if not np.isfinite(result.slope):
        raise ValueError("Invalid beta")

    if not np.isfinite(result.stderr):
        raise ValueError("Invalid beta standard error")

    return {
        "beta": float(result.slope),
        "stdBeta": float(result.stderr),
        "rSquared": float(result.rvalue ** 2),
        "alpha": float(result.intercept)
    }


# =====================================================
# 04 · COMPOSITE STATISTICS
# =====================================================

def calculate_statistics(stock_history, market_history):

    x, y = align_returns(
        stock_history,
        market_history
    )

    statistics = {
        "observations": len(x)
    }

    weighted_beta = 0.0
    weighted_std_beta = 0.0

    for window in WINDOWS:

        result = calculate_ols(x, y, window)

        statistics[f"beta{window}"] = result["beta"]

        statistics[f"stdBeta{window}"] = result["stdBeta"]

        statistics[f"rSquared{window}"] = result["rSquared"]

        statistics[f"alpha{window}"] = result["alpha"]

        weighted_beta += (
            WINDOW_WEIGHTS[window] * result["beta"]
        )

        weighted_std_beta += (
            WINDOW_WEIGHTS[window] * result["stdBeta"]
        )

    statistics["weightedBeta"] = weighted_beta

    statistics["weightedStdBeta"] = weighted_std_beta

    return statistics


# =====================================================
# 05 · ANALYSE ENTIRE UNIVERSE
# =====================================================

def analyse_universe():

    universe, history = load_data()

    daily_history = history["objDailyHistory"]

    benchmark = universe["benchmark"]

    market_history = daily_history[benchmark]

    instruments = universe["instruments"]

    results = []
    errors = {}

    for instrument in instruments:

        ticker = instrument["tickerExchange"]

        try:

            if ticker not in daily_history:
                raise ValueError("Daily history unavailable")

            statistics = calculate_statistics(
                daily_history[ticker],
                market_history
            )

            row = {
                **instrument,
                **statistics
            }

            results.append(row)

            print(
                f"{ticker:14} "
                f"Beta: {statistics['weightedBeta']:8.4f} "
                f"SE: {statistics['weightedStdBeta']:8.4f} "
                f"N: {statistics['observations']}",
                flush=True
            )

        except Exception as e:

            errors[ticker] = str(e)

            print(
                f"{ticker} ERROR: {e}",
                flush=True
            )

    return results, errors, benchmark, history["updatedAt"]


# =====================================================
# 06 · EMPIRICAL DISTRIBUTION
# =====================================================

def calculate_distribution(results, field):

    values = np.array([
        row[field]
        for row in results
    ])

    return {
        "min": float(np.min(values)),
        "p10": float(np.percentile(values, 10)),
        "p25": float(np.percentile(values, 25)),
        "median": float(np.median(values)),
        "mean": float(np.mean(values)),
        "p75": float(np.percentile(values, 75)),
        "p90": float(np.percentile(values, 90)),
        "max": float(np.max(values)),
        "std": float(np.std(values))
    }


# =====================================================
# 07 · PRINT EXTREME OBSERVATIONS
# =====================================================

def print_extremes(results, field):

    ranked = sorted(
        results,
        key=lambda x: x[field]
    )

    print(f"\n10 LOWEST · {field}")

    for row in ranked[:10]:

        print(
            f"{row['tickerExchange']:14} "
            f"{row[field]:8.4f} "
            f"{row['name']}"
        )

    print(f"\n10 HIGHEST · {field}")

    for row in reversed(ranked[-10:]):

        print(
            f"{row['tickerExchange']:14} "
            f"{row[field]:8.4f} "
            f"{row['name']}"
        )


# =====================================================
# 08 · MAIN
# =====================================================

if __name__ == "__main__":

    results, errors, benchmark, history_updated_at = (
        analyse_universe()
    )

    if not results:
        raise RuntimeError("No valid OLS results")

    distribution = {
        "weightedBeta": calculate_distribution(
            results,
            "weightedBeta"
        ),
        "weightedStdBeta": calculate_distribution(
            results,
            "weightedStdBeta"
        )
    }

    print("\nOLS ANALYSIS SUMMARY")

    print(f"Successful stocks: {len(results)}")
    print(f"Failed stocks: {len(errors)}")

    print("\nEMPIRICAL DISTRIBUTION")

    print(
        json.dumps(
            distribution,
            indent=2
        )
    )

    print_extremes(results, "weightedBeta")

    print_extremes(results, "weightedStdBeta")

    output = {
        "version": "1.0",
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "historyUpdatedAt": history_updated_at,
        "benchmark": benchmark,
        "windows": WINDOWS,
        "windowWeights": WINDOW_WEIGHTS,
        "objDistribution": distribution,
        "instruments": results,
        "errors": errors
    }

    with open(
        "beta_analysis.json",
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
