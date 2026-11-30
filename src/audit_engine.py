"""
FinAudit AI - Core Financial Data Analytics, Reconciliation & Anomaly Engine
Author: Manjesh G & CogniGuard Team
Description: Production ETL and forensic audit pipeline built with Pandas.
             Detects duplicate payments, weekend embezzlement, round-sum anomalies,
             and computes mathematical bank ledger variance.
"""

import re
from datetime import datetime
from typing import Any, Dict, List, Optional
import pandas as pd
import numpy as np


def clean_numeric(val: Any) -> float:
    """Normalize currency strings, remove commas/symbols, and convert to float."""
    if pd.isna(val) or val is None or val == "":
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip()
    # Strip common currency tokens before stripping non-digits
    s = re.sub(r"(?i)(rs\.|rs|inr|usd|eur|gbp|₹|\$)", "", s)
    # Remove anything not digit, dot, or minus
    s = re.sub(r"[^\d\.\-]", "", s)
    # If there are multiple dots, treat all but the last as separators
    if s.count(".") > 1:
        parts = s.split(".")
        s = "".join(parts[:-1]) + "." + parts[-1]
    try:
        return float(s) if s else 0.0
    except ValueError:
        return 0.0


def normalize_transaction_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Map arbitrary bank statement columns into standard audit schema."""
    norm_df = df.copy()
    col_map = {}
    for col in norm_df.columns:
        c_lower = str(col).lower().strip()
        if any(k in c_lower for k in ["date", "txn date", "value date"]):
            col_map[col] = "date"
        elif any(k in c_lower for k in ["desc", "particular", "narrat", "merchant", "vendor"]):
            col_map[col] = "description"
        elif any(k in c_lower for k in ["debit", "withdrawal", "dr"]):
            col_map[col] = "debit"
        elif any(k in c_lower for k in ["credit", "deposit", "cr"]):
            col_map[col] = "credit"
        elif any(k in c_lower for k in ["balance", "bal"]):
            col_map[col] = "balance"
        elif any(k in c_lower for k in ["ref", "utr", "chq", "cheque"]):
            col_map[col] = "ref_no"

    norm_df.rename(columns=col_map, inplace=True)

    # Ensure required columns exist
    for req in ["date", "description", "debit", "credit"]:
        if req not in norm_df.columns:
            norm_df[req] = 0.0 if req in ["debit", "credit"] else ""

    norm_df["debit"] = norm_df["debit"].apply(clean_numeric)
    norm_df["credit"] = norm_df["credit"].apply(clean_numeric)
    if "balance" in norm_df.columns:
        norm_df["balance"] = norm_df["balance"].apply(clean_numeric)

    # Standardize dates
    try:
        norm_df["date_dt"] = pd.to_datetime(norm_df["date"], errors="coerce")
    except Exception:
        norm_df["date_dt"] = pd.NaT

    return norm_df


def audit_transactions(
    df: pd.DataFrame,
    opening_balance: Optional[float] = None,
    closing_balance: Optional[float] = None
) -> Dict[str, Any]:
    """
    Executes deep forensic audit across high-volume ledger records:
    1. Cashflow reconciliation & mathematical variance
    2. Duplicate transaction detection
    3. Weekend & after-hours high-value disbursals
    4. Round-sum wire anomalies
    5. High-risk keyword triggers
    """
    norm_df = normalize_transaction_columns(df)
    total_debits = float(norm_df["debit"].sum())
    total_credits = float(norm_df["credit"].sum())
    net_cashflow = round(total_credits - total_debits, 2)
    tx_count = len(norm_df)

    anomalies: List[Dict[str, Any]] = []
    risk_points = 0

    # --- 1. Duplicate Transaction Analysis ---
    # Flag identical debits with same vendor or description
    debits_df = norm_df[norm_df["debit"] > 0].copy()
    duplicates = debits_df[debits_df.duplicated(subset=["description", "debit"], keep=False)]
    if not duplicates.empty:
        dup_grouped = duplicates.groupby(["description", "debit"])
        for (desc, amt), group in dup_grouped:
            risk_points += 25
            anomalies.append({
                "type": "DUPLICATE_PAYMENT_FLAG",
                "severity": "HIGH",
                "description": f"Potential duplicate charges found: {len(group)} transactions of ₹{amt:,.2f} for '{desc}'",
                "amount": float(amt),
                "occurrences": len(group),
                "affected_dates": [str(d)[:10] for d in group["date"].tolist()]
            })

    # --- 2. Weekend High-Value Disbursals ---
    if "date_dt" in norm_df.columns:
        norm_df["day_name"] = norm_df["date_dt"].dt.day_name()
        weekend_mask = norm_df["day_name"].isin(["Saturday", "Sunday"]) & (norm_df["debit"] >= 50000.0)
        weekend_tx = norm_df[weekend_mask]
        for _, row in weekend_tx.iterrows():
            risk_points += 15
            anomalies.append({
                "type": "WEEKEND_DISBURSAL_ANOMALY",
                "severity": "MEDIUM",
                "description": f"High-value corporate debit executed on {row['day_name']} ({row['date']}): '{row['description']}'",
                "amount": float(row["debit"]),
                "date": str(row["date"])
            })

    # --- 3. Round-Sum Structuring Anomaly ---
    # Round sums >= ₹1,00,000 (multiples of 50k or 100k)
    round_sum_mask = (norm_df["debit"] >= 100000.0) & (norm_df["debit"] % 50000.0 == 0.0)
    round_sums = norm_df[round_sum_mask]
    for _, row in round_sums.iterrows():
        risk_points += 10
        anomalies.append({
            "type": "ROUND_SUM_STRUCTURING",
            "severity": "LOW",
            "description": f"Unusually round transaction amount (₹{row['debit']:,.2f}) bypassing standard invoice decimals: '{row['description']}'",
            "amount": float(row["debit"]),
            "date": str(row["date"])
        })

    # --- 4. High-Risk Suspicious Keywords ---
    suspicious_patterns = [r"crypto", r"poker", r"casino", r"betting", r"penalty", r"cash\s*withdrawal", r"unidentified"]
    for _, row in norm_df.iterrows():
        desc = str(row["description"]).lower()
        matched = [p for p in suspicious_patterns if re.search(p, desc)]
        if matched:
            risk_points += 20
            anomalies.append({
                "type": "SUSPICIOUS_KEYWORD_FLAG",
                "severity": "HIGH",
                "description": f"High-risk keyword match [{', '.join(matched)}] in transaction: '{row['description']}'",
                "amount": float(row["debit"] or row["credit"]),
                "date": str(row["date"])
            })

    # --- 5. Bank Reconciliation Variance ---
    reconciliation_variance = 0.0
    reconciliation_status = "VERIFIED_ACCURATE"
    if opening_balance is not None and closing_balance is not None:
        expected_closing = round(opening_balance + total_credits - total_debits, 2)
        variance = round(expected_closing - closing_balance, 2)
        reconciliation_variance = variance
        if abs(variance) > 0.01:
            risk_points += 30
            reconciliation_status = "VARIANCE_DISCREPANCY_DETECTED"
            anomalies.append({
                "type": "LEDGER_RECONCILIATION_MISMATCH",
                "severity": "CRITICAL",
                "description": f"Balance sheet variance detected! Calculated balance (₹{expected_closing:,.2f}) deviates from reported closing balance (₹{closing_balance:,.2f}) by ₹{variance:,.2f}",
                "variance": variance
            })

    # Calculate Audit Health Grade
    risk_score = min(100, risk_points)
    if risk_score <= 15:
        audit_grade = "A (CLEAN_UNQUALIFIED_OPINION)"
        summary_verdict = "Audit Passed: Ledger is mathematically reconciled with zero critical compliance breaches."
    elif risk_score <= 45:
        audit_grade = "B (LOW_RISK_ATTENTION_REQUIRED)"
        summary_verdict = "Minor Inconsistencies: Non-critical duplicate or weekend entries requiring routine review."
    elif risk_score <= 75:
        audit_grade = "C (QUALIFIED_AUDIT_WARNING)"
        summary_verdict = "Audit Warning: High-risk transactions and repetitive duplicate disbursements detected."
    else:
        audit_grade = "D (CRITICAL_FORENSIC_FAILURE)"
        summary_verdict = "High Forensic Risk: Multiple red flags indicating unverified withdrawals, cash structuring, or ledger discrepancies."

    # Top spending categories / vendors
    top_vendors = (
        norm_df[norm_df["debit"] > 0]
        .groupby("description")["debit"]
        .sum()
        .sort_values(ascending=False)
        .head(5)
        .reset_index()
        .to_dict(orient="records")
    )

    return {
        "status": "SUCCESS",
        "audit_timestamp": datetime.now().isoformat(),
        "total_records_audited": tx_count,
        "metrics": {
            "total_credits": round(total_credits, 2),
            "total_debits": round(total_debits, 2),
            "net_cashflow": net_cashflow,
            "reconciliation_variance": reconciliation_variance,
            "reconciliation_status": reconciliation_status
        },
        "audit_health": {
            "risk_score": risk_score,
            "audit_grade": audit_grade,
            "summary_verdict": summary_verdict,
            "total_anomalies_detected": len(anomalies)
        },
        "anomalies": anomalies,
        "top_outflow_vendors": top_vendors
    }
