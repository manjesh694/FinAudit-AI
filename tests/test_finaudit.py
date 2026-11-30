"""
FinAudit AI - Automated Forensic Test Suite
Author: Manjesh G & CogniGuard Team
Description: Pytest validation verifying 100% test pass rate for financial ETL,
             anomaly detection rules, bank reconciliation, and Excel exports.
"""

import os
import pandas as pd
import pytest

from src.audit_engine import (
    clean_numeric,
    normalize_transaction_columns,
    audit_transactions,
)
from src.ai_extractor import AIExtractor
from src.excel_exporter import generate_audit_excel
from src.main import health_check, audit_sample


def test_clean_numeric():
    assert clean_numeric("₹1,25,000.50") == 125000.50
    assert clean_numeric("$500.00") == 500.00
    assert clean_numeric("Rs. 10,000") == 10000.00
    assert clean_numeric(None) == 0.0
    assert clean_numeric("") == 0.0
    assert clean_numeric(450.25) == 450.25


def test_normalize_columns():
    raw_data = {
        "Txn Date": ["2026-03-01", "2026-03-02"],
        "Particulars": ["Vendor A", "Client Inflow"],
        "Withdrawal (Dr)": ["1,500.00", "0.00"],
        "Deposit (Cr)": ["0.00", "50,000.00"],
        "Bal": ["98,500.00", "148,500.00"]
    }
    df = pd.DataFrame(raw_data)
    norm = normalize_transaction_columns(df)
    
    assert "date" in norm.columns
    assert "description" in norm.columns
    assert "debit" in norm.columns
    assert "credit" in norm.columns
    assert norm["debit"].iloc[0] == 1500.00
    assert norm["credit"].iloc[1] == 50000.00


def test_duplicate_detection():
    data = {
        "date": ["2026-03-01", "2026-03-02", "2026-03-03"],
        "description": ["Cloudflare Hosting", "Office Lunch", "Cloudflare Hosting"],
        "debit": [34500.00, 1200.00, 34500.00],
        "credit": [0.0, 0.0, 0.0]
    }
    df = pd.DataFrame(data)
    result = audit_transactions(df)
    
    dup_flags = [a for a in result["anomalies"] if a["type"] == "DUPLICATE_PAYMENT_FLAG"]
    assert len(dup_flags) == 1
    assert dup_flags[0]["amount"] == 34500.00
    assert dup_flags[0]["occurrences"] == 2


def test_weekend_disbursal_detection():
    # 2026-03-14 is a Saturday
    data = {
        "date": ["2026-03-14"],
        "description": ["Weekend Executive Bonus"],
        "debit": [150000.00],
        "credit": [0.0]
    }
    df = pd.DataFrame(data)
    result = audit_transactions(df)
    
    weekend_flags = [a for a in result["anomalies"] if a["type"] == "WEEKEND_DISBURSAL_ANOMALY"]
    assert len(weekend_flags) == 1
    assert weekend_flags[0]["severity"] == "MEDIUM"


def test_round_sum_structuring():
    data = {
        "date": ["2026-03-10"],
        "description": ["Consulting Retainer Round Sum"],
        "debit": [200000.00],
        "credit": [0.0]
    }
    df = pd.DataFrame(data)
    result = audit_transactions(df)
    
    round_flags = [a for a in result["anomalies"] if a["type"] == "ROUND_SUM_STRUCTURING"]
    assert len(round_flags) == 1
    assert round_flags[0]["amount"] == 200000.00


def test_reconciliation_variance():
    data = {
        "date": ["2026-03-01", "2026-03-02"],
        "description": ["Inflow", "Outflow"],
        "debit": [0.0, 20000.0],
        "credit": [50000.0, 0.0]
    }
    df = pd.DataFrame(data)
    # opening 100,000 + 50,000 - 20,000 = expected 130,000. We give closing = 125,000 (variance of 5000)
    result = audit_transactions(df, opening_balance=100000.0, closing_balance=125000.0)
    
    assert result["metrics"]["reconciliation_variance"] == 5000.0
    assert result["metrics"]["reconciliation_status"] == "VARIANCE_DISCREPANCY_DETECTED"
    var_flags = [a for a in result["anomalies"] if a["type"] == "LEDGER_RECONCILIATION_MISMATCH"]
    assert len(var_flags) == 1


def test_ai_extractor_heuristic():
    sample_ocr_text = """
    ACME BANK STATEMENT
    Opening Balance: 50,000.00
    2026-03-01 Server Hosting AWS 4,200.00 Dr
    2026-03-05 Customer Payment Invoice 990 75,000.00 Cr
    Closing Balance: 120,800.00
    """
    extractor = AIExtractor()
    parsed = extractor._heuristic_parse(sample_ocr_text)
    
    assert parsed["document_type"] == "BANK_STATEMENT"
    assert parsed["opening_balance"] == 50000.00
    assert len(parsed["transactions"]) >= 2
    assert parsed["transactions"][0]["debit"] == 4200.00
    assert parsed["transactions"][1]["credit"] == 75000.00


def test_excel_exporter_generation():
    data = {
        "date": ["2026-03-01"],
        "description": ["Vendor Payment"],
        "debit": [10000.0],
        "credit": [0.0],
        "balance": [90000.0]
    }
    df = pd.DataFrame(data)
    result = audit_transactions(df, opening_balance=100000.0, closing_balance=90000.0)
    
    stream = generate_audit_excel(result, df)
    content = stream.getvalue()
    
    # Must be valid non-empty PK zip (XLSX format)
    assert len(content) > 1000
    assert content.startswith(b"PK")


def test_api_sample_audit():
    health = health_check()
    assert health["status"] == "HEALTHY"
    
    sample_res = audit_sample()
    assert sample_res["status"] == "SUCCESS"
    assert sample_res["total_records_audited"] == 13
    assert len(sample_res["anomalies"]) >= 4
