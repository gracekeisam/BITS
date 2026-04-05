from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd

try:
    import joblib
except ModuleNotFoundError:  # pragma: no cover
    joblib = None


BASE_DIR = Path(__file__).resolve().parent.parent
DATASET_PATH = BASE_DIR / "data" / "PS_20174392719_1491204439457_log.csv"
MODEL_PATH = BASE_DIR / "artifacts" / "fraud_model.joblib"
RAW_COLUMNS = [
    "step",
    "type",
    "amount",
    "nameOrig",
    "oldbalanceOrg",
    "newbalanceOrig",
    "nameDest",
    "oldbalanceDest",
    "newbalanceDest",
    "isFraud",
    "isFlaggedFraud",
]
MODEL_FEATURE_COLUMNS = [
    "step",
    "type",
    "amount",
    "oldbalanceOrg",
    "newbalanceOrig",
    "oldbalanceDest",
    "newbalanceDest",
    "origin_delta",
    "destination_delta",
    "origin_error",
    "destination_error",
    "is_transfer",
    "is_cash_out",
    "origin_empty",
    "destination_empty",
]


def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    result = df.copy()
    numeric_cols = [
        "step",
        "amount",
        "oldbalanceOrg",
        "newbalanceOrig",
        "oldbalanceDest",
        "newbalanceDest",
    ]
    for column in numeric_cols:
        result[column] = pd.to_numeric(result[column], errors="coerce").fillna(0.0)

    result["type"] = result["type"].astype(str)
    result["origin_delta"] = result["oldbalanceOrg"] - result["newbalanceOrig"]
    result["destination_delta"] = result["newbalanceDest"] - result["oldbalanceDest"]
    result["origin_error"] = result["amount"] - result["origin_delta"]
    result["destination_error"] = result["amount"] - result["destination_delta"]
    result["is_transfer"] = result["type"].eq("TRANSFER").astype(int)
    result["is_cash_out"] = result["type"].eq("CASH_OUT").astype(int)
    result["origin_empty"] = result["oldbalanceOrg"].eq(0).astype(int)
    result["destination_empty"] = result["oldbalanceDest"].eq(0).astype(int)
    return result


def load_model_artifact() -> dict | None:
    if joblib is None or not MODEL_PATH.exists():
        return None
    return joblib.load(MODEL_PATH)


def sample_paysim_dataset(dataset_path: Path, sample_size: int, chunk_size: int = 200_000) -> pd.DataFrame:
    positives: list[pd.DataFrame] = []
    negatives: list[pd.DataFrame] = []
    negative_chunk_target = max(sample_size // 6, 400)

    for chunk in pd.read_csv(dataset_path, usecols=RAW_COLUMNS, chunksize=chunk_size):
        positive_rows = chunk[chunk["isFraud"] == 1]
        if not positive_rows.empty:
            positives.append(positive_rows)

        negative_rows = chunk[chunk["isFraud"] == 0]
        if not negative_rows.empty:
            negatives.append(
                negative_rows.sample(
                    n=min(negative_chunk_target, len(negative_rows)),
                    random_state=42,
                )
            )

    positive_df = pd.concat(positives, ignore_index=True) if positives else pd.DataFrame(columns=RAW_COLUMNS)
    negative_df = pd.concat(negatives, ignore_index=True) if negatives else pd.DataFrame(columns=RAW_COLUMNS)

    negatives_needed = max(sample_size - len(positive_df), 0)
    if negatives_needed > 0 and len(negative_df) > negatives_needed:
        negative_df = negative_df.sample(n=negatives_needed, random_state=42)

    combined = pd.concat([positive_df, negative_df], ignore_index=True)
    if len(combined) > sample_size:
        combined = combined.sample(n=sample_size, random_state=42)

    return combined.sample(frac=1, random_state=42).reset_index(drop=True)


def load_dashboard_dataset(sample_size: int = 5000) -> pd.DataFrame:
    if not DATASET_PATH.exists():
        return pd.DataFrame()
    return sample_paysim_dataset(DATASET_PATH, sample_size=sample_size)


def _prepare_features(df: pd.DataFrame) -> pd.DataFrame:
    featured = engineer_features(df)
    return featured[MODEL_FEATURE_COLUMNS].copy()


def predict_dataframe(artifact: dict, df: pd.DataFrame) -> pd.DataFrame:
    model = artifact["model"]
    featured = _prepare_features(df)
    probabilities = model.predict_proba(featured)[:, 1]
    labels = (probabilities >= artifact.get("threshold", 0.5)).astype(int)

    result = df.copy()
    result["fraud_probability"] = probabilities
    result["predicted_label"] = labels
    result["actual_label"] = result["isFraud"]
    return result


def predict_single_transaction(artifact: dict, payload: dict) -> dict:
    df = pd.DataFrame([payload])
    prediction_df = predict_dataframe(artifact, df)
    probability = float(prediction_df.iloc[0]["fraud_probability"])
    if probability >= 0.7:
        risk_level = "High"
    elif probability >= 0.35:
        risk_level = "Medium"
    else:
        risk_level = "Low"

    return {
        "fraud_probability": probability,
        "predicted_label": int(prediction_df.iloc[0]["predicted_label"]),
        "risk_level": risk_level,
        "predicted_at": datetime.now().isoformat(timespec="seconds"),
    }


def build_risk_explanation(payload: dict) -> str:
    reasons: list[str] = []
    amount = float(payload.get("amount", 0))
    if amount >= 200000:
        reasons.append("The amount is unusually large.")
    elif amount >= 50000:
        reasons.append("The transfer amount is higher than normal.")

    old_sender = float(payload.get("oldbalanceOrg", 0))
    new_sender = float(payload.get("newbalanceOrig", 0))
    old_receiver = float(payload.get("oldbalanceDest", 0))
    new_receiver = float(payload.get("newbalanceDest", 0))
    expected_sender_drop = old_sender - new_sender
    observed_receiver_rise = new_receiver - old_receiver

    if abs(expected_sender_drop - amount) > 1:
        reasons.append("Sender balance movement does not align cleanly with the transfer amount.")
    if old_receiver == 0 and new_receiver == 0:
        reasons.append("Receiver balance pattern is sparse, which is common in suspicious destinations.")
    if payload.get("type") in {"TRANSFER", "CASH_OUT"}:
        reasons.append("This transaction type is commonly associated with fraud in PaySim-style datasets.")
    if observed_receiver_rise == 0 and amount > 0:
        reasons.append("Destination account balance did not move as expected.")

    return " ".join(reasons) if reasons else "No obvious anomaly signals were found in this transaction."
