from __future__ import annotations


def score_transaction(
    amount: float,
    hourly_txn_count: int,
    device_change: bool,
    location_change: bool,
    balance_before: float,
) -> tuple[float, str, int, str]:
    score = 10.0
    reasons: list[str] = []

    if amount >= 100000:
        score += 35
        reasons.append("Very high transfer amount")
    elif amount >= 50000:
        score += 20
        reasons.append("Large transfer amount")
    elif amount >= 20000:
        score += 10
        reasons.append("Above-normal transfer amount")

    if hourly_txn_count >= 10:
        score += 25
        reasons.append("Unusually high transaction frequency")
    elif hourly_txn_count >= 5:
        score += 15
        reasons.append("Elevated transaction frequency")

    if device_change:
        score += 15
        reasons.append("Transaction from a new device")

    if location_change:
        score += 15
        reasons.append("Transaction from an unusual location")

    if balance_before > 0:
        spend_ratio = amount / balance_before
        if spend_ratio >= 0.8:
            score += 20
            reasons.append("Amount uses most of available balance")
        elif spend_ratio >= 0.5:
            score += 10
            reasons.append("Amount is large relative to available balance")

    score = min(score, 100.0)

    if score >= 75:
        risk_level = "High"
        fraud_flag = 1
    elif score >= 45:
        risk_level = "Medium"
        fraud_flag = 0
    else:
        risk_level = "Low"
        fraud_flag = 0

    reason_text = ", ".join(reasons) if reasons else "Normal transaction behavior"
    return score, risk_level, fraud_flag, reason_text
