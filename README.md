# FinAudit AI — Automated Financial Statement & Forensic Document Auditor

[![Python](https://img.shields.io/badge/Python-3.13-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688.svg)](https://fastapi.tiangolo.com/)
[![Pandas](https://img.shields.io/badge/Pandas-2.x-150458.svg)](https://pandas.pydata.org/)
[![OpenPyXL](https://img.shields.io/badge/OpenPyXL-3.1-green.svg)](https://openpyxl.readthedocs.io/)
[![Google GenAI](https://img.shields.io/badge/Google_GenAI-Gemini_2.5-4285F4.svg)](https://ai.google.dev/)
[![Tests](https://img.shields.io/badge/Tests-20%2F20%20Passing-brightgreen.svg)]()
[![License](https://img.shields.io/badge/License-MIT-purple.svg)]()

> **FinAudit AI** bridges classical **Chartered Accounting / B.Com forensic reconciliation** with modern **Python Data Engineering** and **Autonomous Agentic AI**. It automates ledger parsing, detects duplicate disbursements, flags weekend embezzlement and round-sum wire anomalies, validates bank balance sheet reconciliation, and generates audit-grade multi-tab Excel workbooks (`.xlsx`).

---

## 🌟 Strategic Relevance to Credentials

- **Commerce & Financial Accounting (B.Com):** Implements Bank Reconciliation Statement (BRS) algorithms, dual-entry credit/debit integrity rules, audit health grading (Unqualified vs. Qualified Opinions), and compliance risk scoring.
- **Data Analytics & Data Engineering (Google Certified):** High-throughput Pandas ETL pipeline cleaning non-standardized currency notations, schema mapping arbitrary bank statement exports, and aggregating top vendor outflows.
- **Agentic AI Systems (IITM Pravartak Certified):** Multimodal document & receipt extraction leveraging Google Gemini 2.5 Flash with deterministic fallback heuristics.

---

## 🏗️ Architecture Overview

```
                      ┌────────────────────────────────────────┐
                      │    Uploaded Bank Statement / Receipt   │
                      │       (CSV, XLSX, OCR Plain Text)      │
                      └──────────────────┬─────────────────────┘
                                         │
                   ┌─────────────────────┴─────────────────────┐
                   ▼                                           ▼
       [Structured CSV/XLSX]                       [Unstructured Text/Receipt]
                   │                                           │
                   │                                  ┌────────┴────────┐
                   │                                  │ Gemini 2.5 LLM  │
                   │                                  │ Heuristic Parser│
                   │                                  └────────┬────────┘
                   │                                           │
                   └─────────────────────┬─────────────────────┘
                                         ▼
                      ┌────────────────────────────────────────┐
                      │        Pandas Data Normalization       │
                      │  - Column Mapping (Date, Dr, Cr, Bal)  │
                      │  - Currency Cleaning (₹, $, Rs, Neg)   │
                      └──────────────────┬─────────────────────┘
                                         │
                                         ▼
                      ┌────────────────────────────────────────┐
                      │      Forensic Anomaly Detection        │
                      │  1. Duplicate Disbursal Flagging       │
                      │  2. Weekend Embezzlement Shield        │
                      │  3. Round-Sum Wire Structuring         │
                      │  4. Suspicious Keyword Triggers        │
                      │  5. Mathematical Ledger Reconciliation │
                      └──────────────────┬─────────────────────┘
                                         │
                   ┌─────────────────────┴─────────────────────┐
                   ▼                                           ▼
       [Interactive Glassmorphism UI]              [Multi-Tab Excel Report]
           (Live KPIs, Risk Score,                 - Tab 1: Executive Summary
            Forensic Findings Table)               - Tab 2: Red Flag Anomalies
                                                   - Tab 3: Normalized Ledger
```

---

## 🚀 Key Features

1. **Deterministic Forensic Auditing:**
   - **Duplicate Payment Detection:** Automatically isolates matching debits issued to identical vendors within short audit windows.
   - **Weekend High-Value Disbursals:** Flags corporate debits exceeding ₹50,000 executed outside standard banking hours (Saturdays & Sundays).
   - **Round-Sum Structuring Anomaly:** Detects wire transfers that are round multiples of ₹50,000 or ₹1,00,000 to identify invoice circumvention.
   - **Ledger Mathematical Variance:** Compares `Opening Balance + Inflows - Outflows` against declared `Closing Balance` and flags any non-zero variance.
2. **SQLite Forensic Data Warehouse & Analytics Console:**
   - Loads normalized transactions into an in-memory SQLite analytics warehouse with automatic accounting categorization.
   - Runs **SQL Window Functions (`OVER`)**, **Common Table Expressions (`WITH` CTEs)**, and `GROUP BY` aggregations under a strict read-only SQLite authorizer (`SQLITE_SELECT` / `SQLITE_READ` / `SQLITE_FUNCTION`) blocking mutating statements.
3. **Multi-Tab Auditor Excel Export:**
   - Generates fully styled `.xlsx` reports utilizing `openpyxl` with KPI summaries, conditional formatting, and auto-fitted column widths.
4. **Live Web Dashboard & Charts:**
   - Glassmorphic interface with 1-click enterprise demo, interactive cumulative cashflow SVG curve, expense category bars, live SQL query console, and custom statement upload.
5. **Multimodal Document Extraction:**
   - Integrates Google Gemini 2.5 Flash for unstructured invoice parsing alongside robust fallback regex engines.
6. **Indian GST (`GSTR-1` / `GSTR-3B` / `ITC`) Reconciliation Engine:**
   - Validates 15-character Indian GSTINs, detects duplicate invoices and tax-rate mismatches, separates eligible vs. blocked Input Tax Credit (ITC), and computes net GST payable or ITC carry-forward.
7. **3-Way Purchase Order, GRN & Invoice Audit Engine:**
   - Cross-verifies Purchase Orders, Goods Receipt Notes (GRNs), and Supplier Invoices to flag missing POs/GRNs, quantity shortages, unit-price overcharges, and duplicate vendor billing before payout.

---

## ⚡ Quickstart & Local Setup

### 1. Clone the Repository
```bash
git clone https://github.com/manjesh694/FinAudit-AI.git
cd FinAudit-AI
```

### 2. Install Dependencies
```bash
pip install -r requirements.txt
```

### 3. Run Automated Tests
```bash
pytest tests/ -v
```

### 4. Start the Application Server
```bash
uvicorn src.main:app --port 8001 --reload
```
Open [http://127.0.0.1:8001](http://127.0.0.1:8001) in your browser to view the interactive dashboard.

---

## 📡 API Reference

| Endpoint | Method | Description |
| :--- | :--- | :--- |
| `/health` | `GET` | Service health status and engine versions |
| `/api/v1/audit/sample` | `GET` | Executes forensic audit on bundled enterprise sample dataset |
| `/api/v1/audit/upload` | `POST` | Audits uploaded CSV/XLSX statement with opening/closing balances |
| `/api/v1/audit/extract-text` | `POST` | Extracts and audits unstructured text or OCR receipt snippets |
| `/api/v1/analytics/presets` | `GET` | Returns built-in SQL Window Function & CTE analytics templates |
| `/api/v1/analytics/sql` | `POST` | Executes read-only `SELECT` / `WITH` SQL queries against the active ledger |
| `/api/v1/audit/sample/excel` | `GET` | Generates and downloads styled multi-tab Excel audit report |
| `/api/v1/audit/export-excel` | `POST` | Audits user file and streams generated `.xlsx` workbook |
| `/api/v1/gst/sample` | `GET` | Runs sample GSTR-1 vs Purchase ITC reconciliation for GSTR-3B readiness |
| `/api/v1/gst/reconcile` | `POST` | Validates GSTINs, detects duplicate/mismatched invoices, and computes Net GST Payable |
| `/api/v1/orders/sample` | `GET` | Runs sample 3-way match audit across Purchase Orders, GRNs, and Invoices |
| `/api/v1/orders/verify` | `POST` | Flags PO/GRN shortages, unit-price overcharges, and duplicate supplier invoices |

---

## 🧪 Test Suite Results

```
20 passed (bank reconciliation, SQLite Window/CTE analytics, GSTIN/GSTR-3B/ITC engine, 3-Way Order Audit, Excel export, and FastAPI endpoints)
```

---

## 👨‍💻 Author

**Manjesh G**
- **Education:** Bachelor of Commerce (B.Com)
- **Certifications:** 
  - Google Certified Data Analytics Professional
  - Google Certified Data Engineering
  - IITM Pravartak — Advanced Certification in Agentic AI Systems Design
- **Portfolio Projects:**
  - [CogniGuard AI](https://github.com/manjesh694/CogniGuard-AI) (Autonomous Enterprise AI Agent Firewall)
  - [PayFlow FinTech](https://github.com/manjesh694/PayFlow-FinTech) (Core Banking & Payment Processing Engine)
  - [FinAudit AI](https://github.com/manjesh694/FinAudit-AI) (Automated Financial Statement & Forensic Document Auditor)
