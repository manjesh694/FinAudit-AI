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
from src.sql_analytics import (
    classify_transaction,
    generate_sql_analytics,
    run_safe_sql_query,
    PRESET_SQL_QUERIES,
)
from src.main import (
    health_check,
    audit_sample,
    execute_sql_analytics,
    get_sql_presets,
    gst_sample_reconciliation,
    reconcile_gst,
    order_sample_three_way_audit,
    verify_orders,
    SqlQueryRequest,
    GstReconcileRequest,
    OrderAuditRequest,
)
from src.gst_reconciler import validate_gstin, reconcile_gst_invoices
from src.order_auditor import verify_three_way_match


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
    assert "analytics" in sample_res
    assert len(sample_res["analytics"]["category_breakdown"]) >= 4
    assert len(sample_res["analytics"]["cashflow_series"]) == 13


def test_transaction_classification():
    assert classify_transaction("AWS Cloud Hosting", 42000.0, 0.0) == "Cloud & IT Infrastructure"
    assert classify_transaction("Employee Payroll Direct Deposit", 380000.0, 0.0) == "Payroll & Compensation"
    assert classify_transaction("Suspicious Off-Book Crypto Escrow", 75000.0, 0.0) == "High-Risk / Off-Book"
    assert classify_transaction("Client Retainer Inflow", 0.0, 450000.0) == "Client Revenue & Inflows"


def test_sql_analytics_window_and_cte():
    df = pd.read_csv(os.path.join(os.path.dirname(os.path.dirname(__file__)), "static", "sample_bank_statement.csv"))
    analytics = generate_sql_analytics(df)
    assert sum(c["share_pct"] for c in analytics["category_breakdown"]) >= 99.0

    # Last row cumulative cashflow must match total credits minus total debits (60,000.00)
    last_point = analytics["cashflow_series"][-1]
    assert last_point["cumulative_cashflow"] == 60000.0

    # Test CTE preset query
    cte_res = run_safe_sql_query(df, PRESET_SQL_QUERIES["high_value_cte"]["sql"])
    assert cte_res["status"] == "SUCCESS"
    assert cte_res["row_count"] >= 1


def test_sql_readonly_security_guard():
    df = pd.DataFrame({
        "date": ["2026-03-01"],
        "description": ["Vendor X"],
        "debit": [5000.0],
        "credit": [0.0],
    })
    for dangerous_sql in [
        "DROP TABLE transactions;",
        "DELETE FROM transactions WHERE debit > 0;",
        "UPDATE transactions SET debit = 0;",
        "SELECT * FROM transactions; DROP TABLE transactions;",
        "PRAGMA table_info(transactions);",
    ]:
        with pytest.raises(ValueError):
            run_safe_sql_query(df, dangerous_sql)


def test_api_sql_console_endpoints():
    presets_res = get_sql_presets()
    assert "category_spend" in presets_res["presets"]

    res = execute_sql_analytics(
        SqlQueryRequest(
            sql="SELECT COUNT(*) AS total_rows, ROUND(SUM(credit - debit), 2) AS net_flow FROM transactions;",
            use_sample=True,
        )
    )
    assert res["status"] == "SUCCESS"
    assert res["rows"][0]["total_rows"] == 13
    assert res["rows"][0]["net_flow"] == 60000.0


def test_gstin_validation():
    assert validate_gstin("29AABCM1234F1Z5") is True
    assert validate_gstin("29aabcd9012h1z8") is True
    assert validate_gstin("INVALID-GST") is False
    assert validate_gstin("") is False


def test_gst_clean_reconciliation_and_itc_carry_forward():
    sales = [
        {"invoice_no": "S-1", "party_name": "Buyer A", "gstin": "29AABCM1234F1Z5", "taxable_value": 50000.0, "gst_rate": 18.0, "tax_amount": 9000.0}
    ]
    purchases = [
        {"invoice_no": "P-1", "party_name": "Supplier B", "gstin": "29AABCD9012H1Z8", "taxable_value": 100000.0, "gst_rate": 18.0, "tax_amount": 18000.0}
    ]
    res = reconcile_gst_invoices(sales, purchases)
    assert res["gstr3b_liability"]["filing_status"] == "CLEAN_FOR_FILING"
    assert res["gstr3b_liability"]["net_gst_payable"] == 0.0
    assert res["gstr3b_liability"]["itc_carry_forward"] == 9000.0


def test_gst_anomaly_detection_blocks_bad_itc():
    sales = [
        {"invoice_no": "S-1", "party_name": "Buyer A", "gstin": "29AABCM1234F1Z5", "taxable_value": 100000.0, "gst_rate": 18.0, "tax_amount": 18000.0}
    ]
    purchases = [
        {"invoice_no": "P-1", "party_name": "Good Supplier", "gstin": "29AABCD9012H1Z8", "taxable_value": 50000.0, "gst_rate": 18.0, "tax_amount": 9000.0},
        {"invoice_no": "P-1", "party_name": "Good Supplier", "gstin": "29AABCD9012H1Z8", "taxable_value": 50000.0, "gst_rate": 18.0, "tax_amount": 9000.0},
        {"invoice_no": "P-2", "party_name": "Bad GSTIN Vendor", "gstin": "BAD123", "taxable_value": 10000.0, "gst_rate": 18.0, "tax_amount": 1800.0},
        {"invoice_no": "P-3", "party_name": "Wrong Tax Vendor", "gstin": "29AACK5678G1Z2", "taxable_value": 10000.0, "gst_rate": 18.0, "tax_amount": 2500.0},
    ]
    res = reconcile_gst_invoices(sales, purchases)
    types = {a["type"] for a in res["anomalies"]}
    assert {"DUPLICATE_INVOICE", "INVALID_GSTIN", "TAX_CALCULATION_MISMATCH"}.issubset(types)
    assert res["purchase_itc_summary"]["eligible_itc"] == 9000.0
    assert res["purchase_itc_summary"]["blocked_itc"] == 13300.0
    assert res["gstr3b_liability"]["net_gst_payable"] == 9000.0


def test_api_gst_endpoints():
    sample = gst_sample_reconciliation()
    assert sample["status"] == "SUCCESS"
    assert sample["gstr1_summary"]["total_output_gst"] == 41400.0
    assert sample["purchase_itc_summary"]["eligible_itc"] == 16200.0
    assert sample["gstr3b_liability"]["net_gst_payable"] == 25200.0

    custom = reconcile_gst(
        GstReconcileRequest(
            sales_invoices=[{"invoice_no": "S-10", "party_name": "Client Z", "gstin": "29AABCM1234F1Z5", "taxable_value": 10000.0, "gst_rate": 18.0, "tax_amount": 1800.0}],
            purchase_invoices=[{"invoice_no": "P-10", "party_name": "Vendor Z", "gstin": "29AABCD9012H1Z8", "taxable_value": 5000.0, "gst_rate": 18.0, "tax_amount": 900.0}],
        )
    )
    assert custom["gstr3b_liability"]["net_gst_payable"] == 900.0
    assert custom["gstr3b_liability"]["filing_status"] == "CLEAN_FOR_FILING"


def test_three_way_match_clean_approval():
    pos = [{"po_number": "PO-1", "vendor_name": "Vendor A", "ordered_qty": 20, "unit_price": 500.0}]
    grns = [{"grn_no": "GRN-1", "po_number": "PO-1", "received_qty": 20}]
    invs = [{"invoice_no": "INV-1", "po_number": "PO-1", "vendor_name": "Vendor A", "billed_qty": 20, "unit_price": 500.0}]

    res = verify_three_way_match(pos, grns, invs)
    assert res["summary"]["approved_invoices"] == 1
    assert res["summary"]["held_invoices"] == 0
    assert res["summary"]["approved_amount"] == 10000.0
    assert res["summary"]["audit_pass_rate_pct"] == 100.0


def test_three_way_match_detects_shortage_price_and_duplicate():
    pos = [
        {"po_number": "PO-10", "vendor_name": "Vendor X", "ordered_qty": 50, "unit_price": 100.0},
        {"po_number": "PO-11", "vendor_name": "Vendor Y", "ordered_qty": 10, "unit_price": 200.0},
    ]
    grns = [
        {"grn_no": "G-1", "po_number": "PO-10", "received_qty": 40},
        {"grn_no": "G-2", "po_number": "PO-11", "received_qty": 10},
    ]
    invs = [
        {"invoice_no": "I-1", "po_number": "PO-10", "vendor_name": "Vendor X", "billed_qty": 50, "unit_price": 100.0},
        {"invoice_no": "I-2", "po_number": "PO-11", "vendor_name": "Vendor Y", "billed_qty": 10, "unit_price": 250.0},
        {"invoice_no": "I-2", "po_number": "PO-11", "vendor_name": "Vendor Y", "billed_qty": 10, "unit_price": 200.0},
    ]

    res = verify_three_way_match(pos, grns, invs)
    err_types = {e["type"] for e in res["exceptions"]}
    assert {"QUANTITY_SHORTAGE_OVERBILL", "PRICE_VARIANCE", "DUPLICATE_INVOICE_PAYMENT"}.issubset(err_types)
    assert res["summary"]["held_invoices"] == 3
    assert res["summary"]["approved_amount"] == 0.0


def test_api_order_audit_endpoints():
    sample = order_sample_three_way_audit()
    assert sample["status"] == "SUCCESS"
    assert sample["summary"]["approved_invoices"] == 1
    assert sample["summary"]["held_invoices"] == 1
    assert sample["summary"]["blocked_amount"] == 45000.0

    custom = verify_orders(
        OrderAuditRequest(
            purchase_orders=[{"po_number": "PO-9", "vendor_name": "Supplier Z", "ordered_qty": 5, "unit_price": 1000.0}],
            grn_records=[{"grn_no": "G-9", "po_number": "PO-9", "received_qty": 5}],
            supplier_invoices=[{"invoice_no": "INV-9", "po_number": "PO-9", "vendor_name": "Supplier Z", "billed_qty": 5, "unit_price": 1000.0}],
        )
    )
    assert custom["summary"]["approved_amount"] == 5000.0
    assert custom["summary"]["audit_pass_rate_pct"] == 100.0
