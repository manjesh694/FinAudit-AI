"""
FinAudit AI - Indian GST (GSTR-1 / GSTR-3B / ITC) Reconciliation Engine
Author: Manjesh G
Description: Validates Indian GSTINs, audits purchase and sales invoices for
             duplicates or tax calculation mismatches, and computes Net GST
             Payable vs Eligible Input Tax Credit (ITC) for GSTR-3B filing.
"""

import re
from typing import Any, Dict, List, Tuple

GSTIN_PATTERN = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")


def validate_gstin(gstin: Any) -> bool:
    """Return True if gstin matches the 15-character Indian GSTIN format."""
    if not gstin:
        return False
    return bool(GSTIN_PATTERN.match(str(gstin).strip().upper()))


def _audit_invoice_batch(
    invoices: List[Dict[str, Any]],
    side: str,
) -> Tuple[float, float, float, float, List[Dict[str, Any]]]:
    """
    Validate a batch of sales (OUTPUT) or purchase (INPUT) invoices.
    Returns (total_taxable, total_tax, eligible_tax, blocked_tax, anomalies).
    """
    seen_invoices = set()
    total_taxable = 0.0
    total_tax = 0.0
    eligible_tax = 0.0
    blocked_tax = 0.0
    anomalies: List[Dict[str, Any]] = []

    for idx, inv in enumerate(invoices, start=1):
        inv_no = str(inv.get("invoice_no", f"ROW-{idx}")).strip()
        party = str(inv.get("party_name", "Unknown Party")).strip()
        gstin = str(inv.get("gstin", "")).strip().upper()
        taxable = float(inv.get("taxable_value", 0.0) or 0.0)
        gst_rate = float(inv.get("gst_rate", 18.0) or 0.0)
        reported_tax = float(inv.get("tax_amount", 0.0) or 0.0)

        total_taxable += taxable
        total_tax += reported_tax

        row_blocked = False
        dedup_key = (gstin or party.lower(), inv_no.lower())

        if dedup_key in seen_invoices:
            row_blocked = True
            anomalies.append({
                "type": "DUPLICATE_INVOICE",
                "side": side,
                "severity": "HIGH",
                "invoice_no": inv_no,
                "party_name": party,
                "amount": round(reported_tax, 2),
                "description": f"Duplicate {side.lower()} invoice '{inv_no}' detected for '{party}'.",
            })
        seen_invoices.add(dedup_key)

        if not validate_gstin(gstin):
            row_blocked = True
            anomalies.append({
                "type": "INVALID_GSTIN",
                "side": side,
                "severity": "HIGH",
                "invoice_no": inv_no,
                "party_name": party,
                "gstin": gstin,
                "amount": round(reported_tax, 2),
                "description": f"Invalid or missing GSTIN '{gstin}' on {side.lower()} invoice '{inv_no}'.",
            })

        expected_tax = round(taxable * (gst_rate / 100.0), 2)
        if abs(expected_tax - reported_tax) > 1.0:
            row_blocked = True
            anomalies.append({
                "type": "TAX_CALCULATION_MISMATCH",
                "side": side,
                "severity": "MEDIUM",
                "invoice_no": inv_no,
                "party_name": party,
                "expected_tax": expected_tax,
                "reported_tax": round(reported_tax, 2),
                "description": (
                    f"Tax mismatch on {side.lower()} invoice '{inv_no}': "
                    f"expected ₹{expected_tax:,.2f} at {gst_rate}% vs reported ₹{reported_tax:,.2f}."
                ),
            })

        if row_blocked and side == "INPUT":
            blocked_tax += reported_tax
        else:
            eligible_tax += reported_tax

    return (
        round(total_taxable, 2),
        round(total_tax, 2),
        round(eligible_tax, 2),
        round(blocked_tax, 2),
        anomalies,
    )


def reconcile_gst_invoices(
    sales_invoices: List[Dict[str, Any]],
    purchase_invoices: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Reconcile GSTR-1 sales invoices against purchase ITC records for GSTR-3B filing.
    """
    sales_taxable, output_gst, _, _, sales_anomalies = _audit_invoice_batch(sales_invoices, "OUTPUT")
    purch_taxable, total_input_gst, eligible_itc, blocked_itc, purch_anomalies = _audit_invoice_batch(
        purchase_invoices, "INPUT"
    )

    net_gst_diff = round(output_gst - eligible_itc, 2)
    net_gst_payable = max(0.0, net_gst_diff)
    itc_carry_forward = max(0.0, round(-net_gst_diff, 2))
    anomalies = sales_anomalies + purch_anomalies

    return {
        "status": "SUCCESS",
        "gstr1_summary": {
            "invoice_count": len(sales_invoices),
            "taxable_sales_value": sales_taxable,
            "total_output_gst": output_gst,
        },
        "purchase_itc_summary": {
            "invoice_count": len(purchase_invoices),
            "taxable_purchase_value": purch_taxable,
            "claimed_input_gst": total_input_gst,
            "eligible_itc": eligible_itc,
            "blocked_itc": blocked_itc,
        },
        "gstr3b_liability": {
            "net_gst_payable": net_gst_payable,
            "itc_carry_forward": itc_carry_forward,
            "filing_status": "CLEAN_FOR_FILING" if not anomalies else "REVIEW_EXCEPTIONS_BEFORE_FILING",
        },
        "total_anomalies": len(anomalies),
        "anomalies": anomalies,
    }


SAMPLE_SALES_INVOICES: List[Dict[str, Any]] = [
    {
        "invoice_no": "INV-2026-101",
        "party_name": "Metro BuildCorp Pvt Ltd",
        "gstin": "29AABCM1234F1Z5",
        "taxable_value": 150000.0,
        "gst_rate": 18.0,
        "tax_amount": 27000.0,
    },
    {
        "invoice_no": "INV-2026-102",
        "party_name": "Kaveri Retail Solutions",
        "gstin": "29AACK5678G1Z2",
        "taxable_value": 80000.0,
        "gst_rate": 18.0,
        "tax_amount": 14400.0,
    },
]

SAMPLE_PURCHASE_INVOICES: List[Dict[str, Any]] = [
    {
        "invoice_no": "PUR-8801",
        "party_name": "Deccan Metals Supply",
        "gstin": "29AABCD9012H1Z8",
        "taxable_value": 90000.0,
        "gst_rate": 18.0,
        "tax_amount": 16200.0,
    },
    {
        "invoice_no": "PUR-8802",
        "party_name": "Local Transport Unverified",
        "gstin": "INVALID-GST",
        "taxable_value": 20000.0,
        "gst_rate": 18.0,
        "tax_amount": 3600.0,
    },
]
