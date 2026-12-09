"""
FinAudit AI - 3-Way Purchase Order, GRN & Supplier Invoice Audit Engine
Author: Manjesh G
Description: Verifies supplier invoices against approved Purchase Orders (PO)
             and Goods Receipt Notes (GRN) to catch quantity shortages, price
             variances, missing documents, and duplicate invoice billing.
"""

from typing import Any, Dict, List


def verify_three_way_match(
    purchase_orders: List[Dict[str, Any]],
    grn_records: List[Dict[str, Any]],
    supplier_invoices: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Perform 3-way match audit across Purchase Orders, GRNs, and Supplier Invoices.
    Returns invoice-level verdicts (APPROVED / HOLD), exception list, and exposure metrics.
    """
    po_map = {str(po.get("po_number", "")).strip(): po for po in purchase_orders if po.get("po_number")}
    grn_map: Dict[str, float] = {}
    for grn in grn_records:
        po_no = str(grn.get("po_number", "")).strip()
        if po_no:
            grn_map[po_no] = grn_map.get(po_no, 0.0) + float(grn.get("received_qty", 0.0) or 0.0)

    seen_invoices = set()
    audit_rows: List[Dict[str, Any]] = []
    exceptions: List[Dict[str, Any]] = []
    total_billed = 0.0
    approved_amount = 0.0
    blocked_amount = 0.0
    approved_count = 0

    for idx, inv in enumerate(supplier_invoices, start=1):
        inv_no = str(inv.get("invoice_no", f"INV-{idx}")).strip()
        po_no = str(inv.get("po_number", "")).strip()
        vendor = str(inv.get("vendor_name", "Unknown Vendor")).strip()
        billed_qty = float(inv.get("billed_qty", 0.0) or 0.0)
        billed_price = float(inv.get("unit_price", 0.0) or 0.0)
        line_total = round(billed_qty * billed_price, 2)
        total_billed += line_total

        issues: List[str] = []
        dedup_key = (vendor.lower(), inv_no.lower())
        if dedup_key in seen_invoices:
            issues.append("DUPLICATE_INVOICE_PAYMENT")
            exceptions.append({
                "type": "DUPLICATE_INVOICE_PAYMENT",
                "severity": "HIGH",
                "invoice_no": inv_no,
                "po_number": po_no,
                "amount": line_total,
                "description": f"Duplicate invoice '{inv_no}' submitted by '{vendor}'.",
            })
        seen_invoices.add(dedup_key)

        po = po_map.get(po_no)
        if not po:
            issues.append("MISSING_PO")
            exceptions.append({
                "type": "MISSING_PO",
                "severity": "HIGH",
                "invoice_no": inv_no,
                "po_number": po_no,
                "amount": line_total,
                "description": f"Invoice '{inv_no}' references unknown Purchase Order '{po_no}'.",
            })
        else:
            po_price = float(po.get("unit_price", 0.0) or 0.0)
            if billed_price > po_price + 0.01:
                overcharge = round((billed_price - po_price) * billed_qty, 2)
                issues.append("PRICE_VARIANCE")
                exceptions.append({
                    "type": "PRICE_VARIANCE",
                    "severity": "HIGH",
                    "invoice_no": inv_no,
                    "po_number": po_no,
                    "amount": overcharge,
                    "description": (
                        f"Unit price mismatch on '{inv_no}': billed ₹{billed_price:,.2f} "
                        f"vs PO rate ₹{po_price:,.2f} (overcharge ₹{overcharge:,.2f})."
                    ),
                })

        if po_no not in grn_map:
            issues.append("MISSING_GRN")
            exceptions.append({
                "type": "MISSING_GRN",
                "severity": "HIGH",
                "invoice_no": inv_no,
                "po_number": po_no,
                "amount": line_total,
                "description": f"No Goods Receipt Note (GRN) recorded for PO '{po_no}'.",
            })
        else:
            received_qty = grn_map[po_no]
            if billed_qty > received_qty + 1e-6:
                shortage_qty = round(billed_qty - received_qty, 2)
                shortage_val = round(shortage_qty * billed_price, 2)
                issues.append("QUANTITY_SHORTAGE_OVERBILL")
                exceptions.append({
                    "type": "QUANTITY_SHORTAGE_OVERBILL",
                    "severity": "HIGH",
                    "invoice_no": inv_no,
                    "po_number": po_no,
                    "amount": shortage_val,
                    "description": (
                        f"3-Way Match shortage on '{inv_no}': billed {billed_qty:g} units "
                        f"but GRN confirms only {received_qty:g} received."
                    ),
                })

        verdict = "APPROVED" if not issues else "HOLD"
        if verdict == "APPROVED":
            approved_amount += line_total
            approved_count += 1
        else:
            blocked_amount += line_total

        audit_rows.append({
            "invoice_no": inv_no,
            "po_number": po_no,
            "vendor_name": vendor,
            "billed_qty": billed_qty,
            "unit_price": billed_price,
            "line_total": line_total,
            "verdict": verdict,
            "issues": issues,
        })

    total_inv = len(supplier_invoices)
    pass_rate = round((approved_count / total_inv) * 100.0, 1) if total_inv else 100.0

    return {
        "status": "SUCCESS",
        "summary": {
            "total_invoices": total_inv,
            "approved_invoices": approved_count,
            "held_invoices": total_inv - approved_count,
            "total_billed_amount": round(total_billed, 2),
            "approved_amount": round(approved_amount, 2),
            "blocked_amount": round(blocked_amount, 2),
            "audit_pass_rate_pct": pass_rate,
        },
        "invoice_results": audit_rows,
        "exceptions": exceptions,
    }


SAMPLE_PURCHASE_ORDERS: List[Dict[str, Any]] = [
    {"po_number": "PO-1001", "vendor_name": "BioChem Standards Ltd", "ordered_qty": 50, "unit_price": 1200.0},
    {"po_number": "PO-1002", "vendor_name": "Apex Lab Glassware", "ordered_qty": 100, "unit_price": 450.0},
]

SAMPLE_GRN_RECORDS: List[Dict[str, Any]] = [
    {"grn_no": "GRN-501", "po_number": "PO-1001", "received_qty": 50},
    {"grn_no": "GRN-502", "po_number": "PO-1002", "received_qty": 90},
]

SAMPLE_SUPPLIER_INVOICES: List[Dict[str, Any]] = [
    {"invoice_no": "SUP-901", "po_number": "PO-1001", "vendor_name": "BioChem Standards Ltd", "billed_qty": 50, "unit_price": 1200.0},
    {"invoice_no": "SUP-902", "po_number": "PO-1002", "vendor_name": "Apex Lab Glassware", "billed_qty": 100, "unit_price": 450.0},
]
