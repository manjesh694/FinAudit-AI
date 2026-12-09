"""
FinAudit AI - FastAPI Application Server
Author: Manjesh G & CogniGuard Team
Description: REST API for forensic financial audits, ledger reconciliation,
             AI-driven document extraction, and Excel audit workbooks.
"""

import io
import os
from typing import Any, Dict, List, Optional
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
import pandas as pd
from pydantic import BaseModel

from src.config import APP_TITLE, APP_VERSION
from src.audit_engine import audit_transactions, normalize_transaction_columns
from src.ai_extractor import AIExtractor
from src.excel_exporter import generate_audit_excel
from src.sql_analytics import generate_sql_analytics, run_safe_sql_query, PRESET_SQL_QUERIES
from src.gst_reconciler import (
    reconcile_gst_invoices,
    SAMPLE_SALES_INVOICES,
    SAMPLE_PURCHASE_INVOICES,
)
from src.order_auditor import (
    verify_three_way_match,
    SAMPLE_PURCHASE_ORDERS,
    SAMPLE_GRN_RECORDS,
    SAMPLE_SUPPLIER_INVOICES,
)

app = FastAPI(
    title=APP_TITLE,
    version=APP_VERSION,
    description="Automated Financial Statement & Document Auditor powered by Pandas & Agentic AI."
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Base directory paths
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC_DIR = os.path.join(BASE_DIR, "static")
SAMPLE_CSV_PATH = os.path.join(STATIC_DIR, "sample_bank_statement.csv")

if os.path.exists(STATIC_DIR):
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

ai_extractor = AIExtractor()
_LATEST_WAREHOUSE_DF: Optional[pd.DataFrame] = None


class TextExtractRequest(BaseModel):
    raw_text: str
    opening_balance: Optional[float] = None
    closing_balance: Optional[float] = None


class SqlQueryRequest(BaseModel):
    sql: str
    use_sample: bool = False


class GstReconcileRequest(BaseModel):
    sales_invoices: List[Dict[str, Any]]
    purchase_invoices: List[Dict[str, Any]]


class OrderAuditRequest(BaseModel):
    purchase_orders: List[Dict[str, Any]]
    grn_records: List[Dict[str, Any]]
    supplier_invoices: List[Dict[str, Any]]


def _read_uploaded_table(filename: str, contents: bytes) -> pd.DataFrame:
    """Parse uploaded CSV, TXT, or Excel file bytes into a Pandas DataFrame."""
    lower_name = filename.lower() if filename else ""
    try:
        if lower_name.endswith(".csv") or lower_name.endswith(".txt"):
            return pd.read_csv(io.BytesIO(contents))
        if lower_name.endswith(".xlsx") or lower_name.endswith(".xls"):
            return pd.read_excel(io.BytesIO(contents))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse uploaded table: {exc}") from exc
    raise HTTPException(status_code=400, detail="Unsupported file format. Please upload a CSV or XLSX file.")


def _get_sample_df() -> pd.DataFrame:
    """Load the bundled enterprise sample bank statement CSV."""
    if not os.path.exists(SAMPLE_CSV_PATH):
        raise HTTPException(status_code=404, detail="Sample ledger CSV not found.")
    return pd.read_csv(SAMPLE_CSV_PATH)


def _run_full_audit(
    df: pd.DataFrame,
    opening_balance: Optional[float] = None,
    closing_balance: Optional[float] = None,
) -> dict:
    """Execute both forensic audit rules and SQLite Data Analyst warehouse aggregations."""
    global _LATEST_WAREHOUSE_DF
    _LATEST_WAREHOUSE_DF = df.copy()
    result = audit_transactions(df, opening_balance=opening_balance, closing_balance=closing_balance)
    result["analytics"] = generate_sql_analytics(df)
    return result


@app.get("/")
def read_root():
    index_file = os.path.join(STATIC_DIR, "index.html")
    if os.path.exists(index_file):
        return FileResponse(index_file)
    return {"message": f"Welcome to {APP_TITLE} v{APP_VERSION}. Visit /docs for API schema."}


@app.get("/health")
def health_check():
    return {
        "status": "HEALTHY",
        "service": APP_TITLE,
        "version": APP_VERSION,
        "engine": "Pandas 2.x + SQLite Analytics + OpenPyXL + Google GenAI"
    }


@app.get("/api/v1/audit/sample")
def audit_sample():
    """Runs instant forensic audit and SQL analytics on the bundled enterprise sample ledger."""
    df = _get_sample_df()
    return _run_full_audit(df, opening_balance=500000.0, closing_balance=560000.0)


@app.post("/api/v1/audit/upload")
async def audit_upload(
    file: UploadFile = File(...),
    opening_balance: Optional[float] = Form(None),
    closing_balance: Optional[float] = Form(None)
):
    """Audits user-uploaded CSV or Excel financial statement."""
    contents = await file.read()
    df = _read_uploaded_table(file.filename or "ledger.csv", contents)
    return _run_full_audit(df, opening_balance=opening_balance, closing_balance=closing_balance)


@app.post("/api/v1/audit/extract-text")
def extract_and_audit_text(payload: TextExtractRequest):
    """Extracts transactions from unstructured text/OCR using GenAI and performs audit."""
    if not payload.raw_text.strip():
        raise HTTPException(status_code=400, detail="Document text cannot be empty.")

    extracted = ai_extractor.extract_transactions_from_text(payload.raw_text)
    tx_list = extracted.get("transactions", [])
    
    if not tx_list:
        return {
            "status": "NO_TRANSACTIONS_FOUND",
            "extracted_meta": extracted,
            "audit_result": None
        }

    df = pd.DataFrame(tx_list)
    op_bal = payload.opening_balance if payload.opening_balance is not None else extracted.get("opening_balance")
    cl_bal = payload.closing_balance if payload.closing_balance is not None else extracted.get("closing_balance")
    
    audit_res = _run_full_audit(df, opening_balance=op_bal, closing_balance=cl_bal)
    return {
        "status": "SUCCESS",
        "extractor_meta": {
            "source": extracted.get("source"),
            "document_type": extracted.get("document_type")
        },
        "audit_result": audit_res
    }


@app.get("/api/v1/analytics/presets")
def get_sql_presets():
    """Return built-in Data Analyst SQL query templates."""
    return {"presets": PRESET_SQL_QUERIES}


@app.post("/api/v1/analytics/sql")
def execute_sql_analytics(payload: SqlQueryRequest):
    """Execute a read-only SELECT or WITH CTE SQL query against the active ledger warehouse."""
    target_df = _get_sample_df() if (payload.use_sample or _LATEST_WAREHOUSE_DF is None) else _LATEST_WAREHOUSE_DF
    try:
        return run_safe_sql_query(target_df, payload.sql)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/v1/audit/sample/excel")
def export_sample_excel():
    """Generates and downloads styled Excel audit workbook for sample data."""
    df = _get_sample_df()
    audit_res = audit_transactions(df, opening_balance=500000.0, closing_balance=560000.0)
    norm_df = normalize_transaction_columns(df)
    
    excel_stream = generate_audit_excel(audit_res, norm_df)
    
    headers = {
        "Content-Disposition": 'attachment; filename="FinAudit_Forensic_Report.xlsx"'
    }
    return StreamingResponse(
        excel_stream,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers=headers
    )


@app.post("/api/v1/audit/export-excel")
async def export_uploaded_excel(
    file: UploadFile = File(...),
    opening_balance: Optional[float] = Form(None),
    closing_balance: Optional[float] = Form(None)
):
    """Audits uploaded file and immediately returns the compiled Excel report."""
    contents = await file.read()
    filename = file.filename or "ledger.csv"
    df = _read_uploaded_table(filename, contents)

    audit_res = audit_transactions(df, opening_balance=opening_balance, closing_balance=closing_balance)
    norm_df = normalize_transaction_columns(df)
    
    excel_stream = generate_audit_excel(audit_res, norm_df)
    headers = {
        "Content-Disposition": f'attachment; filename="FinAudit_{os.path.splitext(filename.lower())[0]}_Report.xlsx"'
    }
    return StreamingResponse(
        excel_stream,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers=headers
    )


@app.get("/api/v1/gst/sample")
def gst_sample_reconciliation():
    """Run sample GSTR-1 vs Purchase ITC reconciliation for GSTR-3B readiness."""
    return reconcile_gst_invoices(SAMPLE_SALES_INVOICES, SAMPLE_PURCHASE_INVOICES)


@app.post("/api/v1/gst/reconcile")
def reconcile_gst(payload: GstReconcileRequest):
    """Reconcile submitted sales and purchase invoices for GSTIN, duplicates, and net ITC."""
    return reconcile_gst_invoices(payload.sales_invoices, payload.purchase_invoices)


@app.get("/api/v1/orders/sample")
def order_sample_three_way_audit():
    """Run sample 3-way match audit across Purchase Orders, GRNs, and Supplier Invoices."""
    return verify_three_way_match(SAMPLE_PURCHASE_ORDERS, SAMPLE_GRN_RECORDS, SAMPLE_SUPPLIER_INVOICES)


@app.post("/api/v1/orders/verify")
def verify_orders(payload: OrderAuditRequest):
    """Audit supplier invoices against Purchase Orders and GRNs to catch shortages or overbilling."""
    return verify_three_way_match(payload.purchase_orders, payload.grn_records, payload.supplier_invoices)
