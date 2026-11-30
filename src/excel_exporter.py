"""
FinAudit AI - Multi-Sheet Auditor Excel Exporter
Author: Manjesh G & CogniGuard Team
Description: Generates CPA & Forensic Auditor-grade Excel reports with
             KPI summary dashboards, anomaly breakdowns, and reconciled ledgers.
"""

import io
from typing import Any, Dict
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


def generate_audit_excel(audit_result: Dict[str, Any], raw_df: pd.DataFrame) -> io.BytesIO:
    """Creates a beautifully styled, multi-tab audit workbook in-memory."""
    wb = Workbook()

    # Define color scheme & fonts
    navy_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    header_fill = PatternFill(start_color="334155", end_color="334155", fill_type="solid")
    light_gray = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
    red_soft = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")
    yellow_soft = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid")

    font_title = Font(name="Calibri", size=16, bold=True, color="FFFFFF")
    font_section = Font(name="Calibri", size=12, bold=True, color="1E293B")
    font_header = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    font_regular = Font(name="Calibri", size=10)
    font_bold = Font(name="Calibri", size=10, bold=True)

    thin_border_side = Side(style="thin", color="CBD5E1")
    grid_border = Border(left=thin_border_side, right=thin_border_side, top=thin_border_side, bottom=thin_border_side)

    # ----------------------------------------------------
    # TAB 1: EXECUTIVE AUDIT SUMMARY
    # ----------------------------------------------------
    ws_summary = wb.active
    ws_summary.title = "Executive Summary"
    ws_summary.views.sheetView[0].showGridLines = True

    # Title Banner
    ws_summary.merge_cells("A1:F2")
    title_cell = ws_summary["A1"]
    title_cell.value = "FINAUDIT AI — FORENSIC AUDIT & RECONCILIATION REPORT"
    title_cell.fill = navy_fill
    title_cell.font = font_title
    title_cell.alignment = Alignment(horizontal="center", vertical="center")

    # Metadata
    metrics = audit_result.get("metrics", {})
    health = audit_result.get("audit_health", {})

    ws_summary["A4"] = "Audit Report Timestamp:"
    ws_summary["B4"] = audit_result.get("audit_timestamp", "")
    ws_summary["A5"] = "Total Ledger Records:"
    ws_summary["B5"] = audit_result.get("total_records_audited", 0)
    ws_summary["A6"] = "Audit Health Grade:"
    ws_summary["B6"] = health.get("audit_grade", "A")
    ws_summary["A7"] = "Risk Compliance Score:"
    ws_summary["B7"] = f"{health.get('risk_score', 0)} / 100"
    ws_summary["A8"] = "Summary Verdict:"
    ws_summary["B8"] = health.get("summary_verdict", "")

    for row in range(4, 9):
        ws_summary[f"A{row}"].font = font_bold
        ws_summary[f"B{row}"].font = font_regular

    # Financial Metrics Table
    ws_summary["A10"] = "FINANCIAL CASHFLOW RECONCILIATION"
    ws_summary["A10"].font = font_section

    kpi_headers = ["Metric Description", "Amount (INR)", "Status / Evaluation"]
    for col_idx, h in enumerate(kpi_headers, start=1):
        c = ws_summary.cell(row=11, column=col_idx, value=h)
        c.fill = header_fill
        c.font = font_header
        c.alignment = Alignment(horizontal="center")

    kpi_data = [
        ("Total Inflow Credits (+)", metrics.get("total_credits", 0.0), "Verified"),
        ("Total Outflow Debits (-)", metrics.get("total_debits", 0.0), "Verified"),
        ("Net Reconciled Cashflow", metrics.get("net_cashflow", 0.0), "Calculated"),
        ("Bank Balance Discrepancy", metrics.get("reconciliation_variance", 0.0), metrics.get("reconciliation_status", "MATCHED")),
        ("Total Forensic Anomalies Flagged", health.get("total_anomalies_detected", 0), "Review Required" if health.get("total_anomalies_detected", 0) > 0 else "Clean")
    ]

    for idx, (label, amt, status) in enumerate(kpi_data, start=12):
        c1 = ws_summary.cell(row=idx, column=1, value=label)
        c2 = ws_summary.cell(row=idx, column=2, value=amt)
        c3 = ws_summary.cell(row=idx, column=3, value=status)
        for c in (c1, c2, c3):
            c.font = font_regular
            c.border = grid_border
        c2.number_format = "₹#,##0.00"
        c2.alignment = Alignment(horizontal="right")
        c3.alignment = Alignment(horizontal="center")

    # Top Outflow Vendors
    top_vendors = audit_result.get("top_outflow_vendors", [])
    if top_vendors:
        start_v = 18
        ws_summary.cell(row=start_v, column=1, value="TOP CAPITAL OUTFLOW VENDORS").font = font_section
        ws_summary.cell(row=start_v + 1, column=1, value="Vendor / Description").fill = header_fill
        ws_summary.cell(row=start_v + 1, column=1).font = font_header
        ws_summary.cell(row=start_v + 1, column=2, value="Total Disbursed (INR)").fill = header_fill
        ws_summary.cell(row=start_v + 1, column=2).font = font_header

        for idx, item in enumerate(top_vendors, start=start_v + 2):
            c1 = ws_summary.cell(row=idx, column=1, value=item.get("description", ""))
            c2 = ws_summary.cell(row=idx, column=2, value=item.get("debit", 0.0))
            c1.font = font_regular
            c2.font = font_regular
            c1.border = grid_border
            c2.border = grid_border
            c2.number_format = "₹#,##0.00"

    # ----------------------------------------------------
    # TAB 2: AUDIT FINDINGS & RED FLAGS
    # ----------------------------------------------------
    ws_anomalies = wb.create_sheet(title="Forensic Findings")
    ws_anomalies.views.sheetView[0].showGridLines = True

    anomaly_headers = ["Flag ID", "Risk Severity", "Category", "Audit Description", "Exposure Amount (INR)", "Date / Period"]
    for col_idx, h in enumerate(anomaly_headers, start=1):
        cell = ws_anomalies.cell(row=1, column=col_idx, value=h)
        cell.fill = navy_fill
        cell.font = font_header
        cell.alignment = Alignment(horizontal="center")

    anomalies = audit_result.get("anomalies", [])
    for row_idx, item in enumerate(anomalies, start=2):
        severity = item.get("severity", "MEDIUM")
        fill_color = red_soft if severity in ["CRITICAL", "HIGH"] else yellow_soft

        c1 = ws_anomalies.cell(row=row_idx, column=1, value=f"ANOM-{row_idx-1:03d}")
        c2 = ws_anomalies.cell(row=row_idx, column=2, value=severity)
        c3 = ws_anomalies.cell(row=row_idx, column=3, value=item.get("type", ""))
        c4 = ws_anomalies.cell(row=row_idx, column=4, value=item.get("description", ""))
        amt_val = item.get("amount") or item.get("variance") or 0.0
        c5 = ws_anomalies.cell(row=row_idx, column=5, value=float(amt_val))
        c6 = ws_anomalies.cell(row=row_idx, column=6, value=str(item.get("date") or item.get("affected_dates") or "N/A"))

        c2.fill = fill_color
        for cell in (c1, c2, c3, c4, c5, c6):
            cell.font = font_regular
            cell.border = grid_border
        c5.number_format = "₹#,##0.00"
        c5.alignment = Alignment(horizontal="right")

    # ----------------------------------------------------
    # TAB 3: NORMALIZED LEDGER
    # ----------------------------------------------------
    ws_ledger = wb.create_sheet(title="Normalized Ledger")
    ws_ledger.views.sheetView[0].showGridLines = True

    ledger_cols = ["date", "description", "debit", "credit", "balance", "ref_no"]
    clean_cols = [c for c in ledger_cols if c in raw_df.columns]
    if not clean_cols:
        clean_cols = list(raw_df.columns)

    for col_idx, col_name in enumerate(clean_cols, start=1):
        cell = ws_ledger.cell(row=1, column=col_idx, value=col_name.upper())
        cell.fill = header_fill
        cell.font = font_header
        cell.alignment = Alignment(horizontal="center")

    for row_idx, row in raw_df[clean_cols].iterrows():
        excel_row = row_idx + 2
        for col_idx, col_name in enumerate(clean_cols, start=1):
            val = row[col_name]
            cell = ws_ledger.cell(row=excel_row, column=col_idx, value=val)
            cell.font = font_regular
            cell.border = grid_border
            if col_name in ["debit", "credit", "balance"]:
                try:
                    cell.value = float(val)
                    cell.number_format = "₹#,##0.00"
                    cell.alignment = Alignment(horizontal="right")
                except Exception:
                    pass

    # Auto-fit column widths across all sheets
    for ws in [ws_summary, ws_anomalies, ws_ledger]:
        for col in ws.columns:
            max_len = 0
            col_letter = get_column_letter(col[0].column)
            for cell in col:
                val_str = str(cell.value or "")
                if len(val_str) > max_len and len(val_str) < 60:
                    max_len = len(val_str)
            ws.column_dimensions[col_letter].width = max(max_len + 3, 12)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return output
