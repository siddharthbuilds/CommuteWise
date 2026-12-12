"""Train the delay model used by the backend, reproducibly.

Usage (from the repository root):

    python ml-models/train_delay_model.py                 # writes to ml-models/artifacts/
    python ml-models/train_delay_model.py --install       # also replaces backend/routes/random_reg_model.pkl

Data (ml-models/Trail Dataset/):
    MIO_DATA.csv  - average delay (seconds) per bus trip group, 2025-07-31 .. 2025-09-05
                    (MIO bus rapid transit, Cali, Colombia - NOT Chennai)
    weather.csv   - daily mean temperature / precipitation / rain for the same dates

The feature columns and their order must match what backend/routes/delay_model.py
builds at prediction time.
"""

import argparse
import json
import shutil
from pathlib import Path

import joblib
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import GroupShuffleSplit, train_test_split

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "Trail Dataset"
ARTIFACT_DIR = ROOT / "artifacts"
BACKEND_MODEL = ROOT.parent / "backend" / "routes" / "random_reg_model.pkl"

RANDOM_STATE = 42
N_ESTIMATORS = 100

WEEKDAYS = ["Fri", "Mon", "Sat", "Sun", "Thu", "Tue", "Wed"]
TIMES_OF_DAY = ["afternoon", "evening", "morning"]
FEATURE_COLUMNS = (
    ["RUSHHOUR", "TEMP", "PRECIPITATION", "RAIN"]
    + [f"weekday_{d}" for d in WEEKDAYS]
    + [f"TIMEOFDAY_{t}" for t in TIMES_OF_DAY]
)
TARGET = "AVGDELAY"


def load_dataset():
    trips = pd.read_csv(DATA_DIR / "MIO_DATA.csv", parse_dates=["DATE"])
    weather = pd.read_csv(DATA_DIR / "weather.csv", parse_dates=["DATE"])
    df = trips.merge(weather, on="DATE", how="inner")

    df["RUSHHOUR"] = df["RUSHHOUR"].astype(int)
    weekday = df["DATE"].dt.strftime("%a")
    for day in WEEKDAYS:
        df[f"weekday_{day}"] = (weekday == day).astype(int)
    for period in TIMES_OF_DAY:
        df[f"TIMEOFDAY_{period}"] = (df["TIMEOFDAY"] == period).astype(int)

    return df[FEATURE_COLUMNS], df[TARGET], df["DATE"]


def new_model():
    return RandomForestRegressor(n_estimators=N_ESTIMATORS, random_state=RANDOM_STATE, n_jobs=-1)


def evaluate(model, X_test, y_test, y_train):
    predictions = model.predict(X_test)
    baseline = [y_train.mean()] * len(y_test)
    return {
        "mae_seconds": round(mean_absolute_error(y_test, predictions), 2),
        "r2": round(r2_score(y_test, predictions), 4),
        "baseline_mae_seconds": round(mean_absolute_error(y_test, baseline), 2),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--install", action="store_true", help="copy the trained model into backend/routes/")
    args = parser.parse_args()

    X, y, dates = load_dataset()
    print(f"{len(X)} rows, {dates.nunique()} distinct days, {len(FEATURE_COLUMNS)} features")

    # 1) Random row split (what the original script reported). Rows from the same
    #    day appear in both sets, and weather is constant within a day, so this
    #    overstates how well the model generalises to unseen days.
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=RANDOM_STATE)
    random_split = evaluate(new_model().fit(X_tr, y_tr), X_te, y_te, y_tr)

    # 2) Hold out whole days - the honest estimate for forecasting a new date.
    train_idx, test_idx = next(
        GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=RANDOM_STATE).split(X, y, groups=dates)
    )
    date_split = evaluate(
        new_model().fit(X.iloc[train_idx], y.iloc[train_idx]),
        X.iloc[test_idx], y.iloc[test_idx], y.iloc[train_idx],
    )

    metrics = {
        "rows": len(X),
        "distinct_days": int(dates.nunique()),
        "target": f"{TARGET} (seconds)",
        "random_row_split": random_split,
        "held_out_days_split": date_split,
    }
    print(json.dumps(metrics, indent=2))

    # Final model: trained on all data.
    model = new_model().fit(X, y)
    ARTIFACT_DIR.mkdir(exist_ok=True)
    model_path = ARTIFACT_DIR / "random_reg_model.pkl"
    joblib.dump(model, model_path)
    (ARTIFACT_DIR / "delay_model_metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")
    print(f"Saved {model_path}")

    if args.install:
        shutil.copyfile(model_path, BACKEND_MODEL)
        print(f"Installed into {BACKEND_MODEL}")


if __name__ == "__main__":
    main()
