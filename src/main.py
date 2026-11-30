"""
FinAudit AI - FastAPI Application Server
Author: Manjesh G & CogniGuard Team
Description: REST API for forensic financial audits, ledger reconciliation,
             AI-driven document extraction, and Excel audit workbooks.
"""

import io
import os
from typing import Optional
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


class TextExtractRequest(BaseModel):
    raw_text: str
    opening_balance: Optional[float] = None
    closing_balance: Optional[float] = None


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
        "engine": "Pandas 2.x + OpenPyXL + Google GenAI"
    }


@app.get("/api/v1/audit/sample")
def audit_sample():
    """Runs instant forensic audit on the bundled enterprise sample ledger."""
    if not os.path.exists(SAMPLE_CSV_PATH):
        raise HTTPException(status_code=404, detail="Sample ledger CSV not found.")
    
    df = pd.read_csv(SAMPLE_CSV_PATH)
    result = audit_transactions(df, opening_balance=500000.0, closing_balance=560000.0)
    return result


@app.post("/api/v1/audit/upload")
async def audit_upload(
    file: UploadFile = File(...),
    opening_balance: Optional[float] = Form(None),
    closing_balance: Optional[float] = Form(None)
):
    """Audits user-uploaded CSV or Excel financial statement."""
    filename = file.filename.lower() if file.filename else ""
    contents = await file.read()
    
    try:
        if filename.endswith(".csv") or filename.endswith(".txt"):
            df = pd.read_csv(io.BytesIO(contents))
        elif filename.endswith(".xlsx") or filename.endswith(".xls"):
            df = pd.read_excel(io.BytesIO(contents))
        else:
            raise HTTPException(status_code=400, detail="Unsupported file format. Please upload a CSV or XLSX file.")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to parse uploaded table: {str(e)}")

    result = audit_transactions(df, opening_balance=opening_balance, closing_balance=closing_balance)
    return result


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
    
    audit_res = audit_transactions(df, opening_balance=op_bal, closing_balance=cl_bal)
    return {
        "status": "SUCCESS",
        "extractor_meta": {
            "source": extracted.get("source"),
            "document_type": extracted.get("document_type")
        },
        "audit_result": audit_res
    }


@app.get("/api/v1/audit/sample/excel")
def export_sample_excel():
    """Generates and downloads styled Excel audit workbook for sample data."""
    if not os.path.exists(SAMPLE_CSV_PATH):
        raise HTTPException(status_code=404, detail="Sample dataset not found.")
    
    df = pd.read_csv(SAMPLE_CSV_PATH)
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
    filename = file.filename.lower() if file.filename else "ledger.csv"
    
    try:
        if filename.endswith(".xlsx") or filename.endswith(".xls"):
            df = pd.read_excel(io.BytesIO(contents))
        else:
            df = pd.read_csv(io.BytesIO(contents))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to read file: {e}")

    audit_res = audit_transactions(df, opening_balance=opening_balance, closing_balance=closing_balance)
    norm_df = normalize_transaction_columns(df)
    
    excel_stream = generate_audit_excel(audit_res, norm_df)
    headers = {
        "Content-Disposition": f'attachment; filename="FinAudit_{os.path.splitext(filename)[0]}_Report.xlsx"'
    }
    return StreamingResponse(
        excel_stream,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers=headers
    )
