from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "fraud_monitor.db"
SEED_CANDIDATES = [
    DATA_DIR / "sample_transactions.csv",
    DATA_DIR / "upi_transactions_2024.csv",
]
EXPECTED_COLUMNS = {
    "transaction_id",
    "timestamp",
    "sender_vpa",
    "receiver_vpa",
    "amount",
    "transaction_type",
    "device_change",
    "location_change",
    "hourly_txn_count",
    "balance_before",
    "balance_after",
    "risk_score",
    "risk_level",
    "fraud_flag",
    "risk_reason",
}
SOURCE_SAMPLE_LIMIT = 5000


def get_seed_path() -> Path | None:
    for path in SEED_CANDIDATES:
        if path.exists():
            return path
    return None


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def _create_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS transactions (
            transaction_id TEXT PRIMARY KEY,
            timestamp TEXT NOT NULL,
            sender_vpa TEXT NOT NULL,
            receiver_vpa TEXT NOT NULL,
            amount REAL NOT NULL,
            transaction_type TEXT NOT NULL,
            device_change INTEGER NOT NULL,
            location_change INTEGER NOT NULL,
            hourly_txn_count INTEGER NOT NULL,
            balance_before REAL NOT NULL,
            balance_after REAL NOT NULL,
            risk_score REAL NOT NULL,
            risk_level TEXT NOT NULL,
            fraud_flag INTEGER NOT NULL,
            risk_reason TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS app_metadata (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
        """
    )


def _table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    return {row["name"] for row in rows}


def _metadata(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute(
        "SELECT value FROM app_metadata WHERE key = ?",
        (key,),
    ).fetchone()
    return row["value"] if row else None


def _set_metadata(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        """
        INSERT INTO app_metadata (key, value)
        VALUES (?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """,
        (key, value),
    )


def _build_risk_reason(row: pd.Series) -> str:
    reasons: list[str] = []

    amount = float(row["amount (INR)"])
    if amount >= 50000:
        reasons.append("Large transfer amount")
    elif amount >= 20000:
        reasons.append("Moderately high transfer amount")

    if int(row["fraud_flag"]) == 1:
        reasons.append("Historical label indicates suspicious behavior")

    if str(row["network_type"]).strip().lower() == "wifi":
        reasons.append("Transaction initiated on WiFi network")

    if int(row["is_weekend"]) == 1:
        reasons.append("Weekend activity pattern")

    hour = int(row["hour_of_day"])
    if hour <= 6 or hour >= 23:
        reasons.append("Off-hours transaction timing")

    if str(row["merchant_category"]).strip().lower() in {"shopping", "electronics", "travel"}:
        reasons.append("Merchant category needs extra verification")

    return ", ".join(reasons) if reasons else "Normal transaction behavior"


def _normalize_seed_dataframe(source_df: pd.DataFrame) -> pd.DataFrame:
    normalized = source_df.copy()

    if EXPECTED_COLUMNS.issubset(set(normalized.columns)):
        return normalized[list(EXPECTED_COLUMNS)].copy()

    normalized["amount (INR)"] = pd.to_numeric(normalized["amount (INR)"], errors="coerce").fillna(0.0)
    normalized["fraud_flag"] = pd.to_numeric(normalized["fraud_flag"], errors="coerce").fillna(0).astype(int)
    normalized["hour_of_day"] = pd.to_numeric(normalized["hour_of_day"], errors="coerce").fillna(0).astype(int)
    normalized["is_weekend"] = pd.to_numeric(normalized["is_weekend"], errors="coerce").fillna(0).astype(int)

    if len(normalized) > SOURCE_SAMPLE_LIMIT:
        normalized = normalized.sample(SOURCE_SAMPLE_LIMIT, random_state=42).sort_values("timestamp")

    device_change = (
        normalized["network_type"].astype(str).str.strip().str.lower().eq("wifi")
        | normalized["fraud_flag"].eq(1)
    ).astype(int)
    location_change = (
        normalized["is_weekend"].eq(1)
        | normalized["fraud_flag"].eq(1)
    ).astype(int)

    risk_score = (
        10
        + (normalized["amount (INR)"] >= 20000).astype(int) * 10
        + (normalized["amount (INR)"] >= 50000).astype(int) * 15
        + normalized["fraud_flag"] * 35
        + normalized["is_weekend"] * 5
        + ((normalized["hour_of_day"] <= 6) | (normalized["hour_of_day"] >= 23)).astype(int) * 10
        + normalized["network_type"].astype(str).str.strip().str.lower().eq("wifi").astype(int) * 10
    ).clip(0, 100)

    risk_level = pd.cut(
        risk_score,
        bins=[-1, 44, 74, 100],
        labels=["Low", "Medium", "High"],
    ).astype(str)

    result = pd.DataFrame(
        {
            "transaction_id": normalized["transaction id"].astype(str),
            "timestamp": normalized["timestamp"].astype(str),
            "sender_vpa": (
                normalized["sender_bank"].astype(str).str.lower().str.replace(" ", "", regex=False)
                + "_"
                + normalized["sender_state"].astype(str).str.lower().str.replace(" ", "", regex=False)
                + "@upi"
            ),
            "receiver_vpa": (
                normalized["receiver_bank"].astype(str).str.lower().str.replace(" ", "", regex=False)
                + "_"
                + normalized["merchant_category"].astype(str).str.lower().str.replace(" ", "", regex=False)
                + "@upi"
            ),
            "amount": normalized["amount (INR)"].round(2),
            "transaction_type": normalized["transaction type"].astype(str),
            "device_change": device_change,
            "location_change": location_change,
            "hourly_txn_count": (normalized["fraud_flag"] * 4 + 1).clip(1, 10),
            "balance_before": (normalized["amount (INR)"] * 4 + 5000).round(2),
            "balance_after": (normalized["amount (INR)"] * 3 + 5000).clip(lower=0).round(2),
            "risk_score": risk_score.round(1),
            "risk_level": risk_level,
            "fraud_flag": normalized["fraud_flag"],
            "risk_reason": normalized.apply(_build_risk_reason, axis=1),
        }
    )

    return result


def _load_seed_dataframe(seed_path: Path) -> pd.DataFrame:
    source_df = pd.read_csv(seed_path)
    return _normalize_seed_dataframe(source_df)


def initialize_database() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    seed_path = get_seed_path()
    seed_signature = ""
    if seed_path is not None:
        stat = seed_path.stat()
        seed_signature = f"{seed_path.name}:{int(stat.st_mtime)}:{stat.st_size}"

    with get_connection() as conn:
        _create_schema(conn)

        existing_columns = _table_columns(conn, "transactions")
        if existing_columns and existing_columns != EXPECTED_COLUMNS:
            conn.execute("DROP TABLE IF EXISTS transactions")
            _create_schema(conn)

        current_signature = _metadata(conn, "seed_signature")
        row_count = conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
        needs_reload = bool(seed_path) and (row_count == 0 or current_signature != seed_signature)

        if needs_reload and seed_path is not None:
            conn.execute("DELETE FROM transactions")
            seed_df = _load_seed_dataframe(seed_path)
            seed_df.to_sql("transactions", conn, if_exists="append", index=False)
            _set_metadata(conn, "seed_signature", seed_signature)


def fetch_transactions(limit: int = 2500) -> pd.DataFrame:
    with get_connection() as conn:
        return pd.read_sql_query(
            """
            SELECT *
            FROM transactions
            ORDER BY timestamp DESC
            LIMIT ?
            """,
            conn,
            params=(limit,),
        )


def insert_transaction(record: dict) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO transactions (
                transaction_id,
                timestamp,
                sender_vpa,
                receiver_vpa,
                amount,
                transaction_type,
                device_change,
                location_change,
                hourly_txn_count,
                balance_before,
                balance_after,
                risk_score,
                risk_level,
                fraud_flag,
                risk_reason
            ) VALUES (
                :transaction_id,
                :timestamp,
                :sender_vpa,
                :receiver_vpa,
                :amount,
                :transaction_type,
                :device_change,
                :location_change,
                :hourly_txn_count,
                :balance_before,
                :balance_after,
                :risk_score,
                :risk_level,
                :fraud_flag,
                :risk_reason
            )
            """,
            record,
        )
