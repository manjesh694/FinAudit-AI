"""
FinAudit AI - SQLite Financial Data Warehouse & Analytics Engine
Author: Manjesh G
Description: Loads normalized bank transactions into an in-memory SQLite warehouse
             and executes Data Analyst SQL queries (CTEs, Window Functions, GROUP BY)
             with strict SQLITE_READ/SELECT authorizer protection.
"""

import re
import sqlite3
from typing import Any, Dict, List, Optional
import pandas as pd

from src.audit_engine import normalize_transaction_columns

# Table-driven category classifier for Commerce / Financial Analysis
CATEGORY_RULES = [
    ("Payroll & Compensation", (r"payroll", r"salary", r"bonus", r"wages")),
    ("Cloud & IT Infrastructure", (r"aws", r"cloudflare", r"slack", r"zoom", r"software", r"hosting", r"server")),
    ("Facility & Rent", (r"rent", r"lease", r"facility", r"electricity", r"utility")),
    ("Professional & Consulting", (r"consulting", r"retainer", r"audit", r"legal", r"advisory")),
    ("High-Risk / Off-Book", (r"crypto", r"escrow", r"casino", r"betting", r"unidentified")),
    ("Client Revenue & Inflows", (r"inflow", r"remittance", r"interest", r"client", r"invoice")),
]

PRESET_SQL_QUERIES: Dict[str, Dict[str, str]] = {
    "category_spend": {
        "title": "Expense Breakdown by Category (GROUP BY)",
        "sql": (
            "SELECT category,\n"
            "       COUNT(*) AS tx_count,\n"
            "       ROUND(SUM(debit), 2) AS total_outflow,\n"
            "       ROUND(AVG(NULLIF(debit, 0)), 2) AS avg_debit\n"
            "FROM transactions\n"
            "WHERE debit > 0\n"
            "GROUP BY category\n"
            "ORDER BY total_outflow DESC;"
        ),
    },
    "running_cashflow": {
        "title": "Cumulative Net Cashflow (SQL Window Function)",
        "sql": (
            "SELECT date,\n"
            "       description,\n"
            "       ROUND(credit - debit, 2) AS net_delta,\n"
            "       ROUND(SUM(credit - debit) OVER (ORDER BY date, id), 2) AS cumulative_cashflow\n"
            "FROM transactions\n"
            "ORDER BY date, id;"
        ),
    },
    "high_value_cte": {
        "title": "High-Value Outflows Above Average (SQL CTE)",
        "sql": (
            "WITH avg_spend AS (\n"
            "  SELECT AVG(debit) AS threshold FROM transactions WHERE debit > 0\n"
            ")\n"
            "SELECT t.date, t.description, t.category, ROUND(t.debit, 2) AS debit\n"
            "FROM transactions t, avg_spend a\n"
            "WHERE t.debit > a.threshold\n"
            "ORDER BY t.debit DESC;"
        ),
    },
    "top_vendors": {
        "title": "Top Outflow Counterparties",
        "sql": (
            "SELECT description AS vendor,\n"
            "       COUNT(*) AS payments,\n"
            "       ROUND(SUM(debit), 2) AS total_paid\n"
            "FROM transactions\n"
            "WHERE debit > 0\n"
            "GROUP BY description\n"
            "ORDER BY total_paid DESC\n"
            "LIMIT 5;"
        ),
    },
}


def classify_transaction(description: Any, debit: float, credit: float) -> str:
    """Classify a transaction narration into a standard accounting category."""
    desc_lower = str(description or "").lower()
    # Check high-risk off-book keywords first regardless of inflow/outflow direction
    if any(re.search(pat, desc_lower) for pat in CATEGORY_RULES[4][1]):
        return "High-Risk / Off-Book"
    if credit > 0 and debit == 0:
        return "Client Revenue & Inflows"
    for category, patterns in CATEGORY_RULES:
        if any(re.search(pat, desc_lower) for pat in patterns):
            return category
    if debit == 0 and credit == 0:
        return "Opening / Memo Entry"
    return "General Operating Expense"


def prepare_warehouse_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize raw ledger DataFrame and enrich with accounting categories."""
    norm = normalize_transaction_columns(df)
    if "ref_no" not in norm.columns:
        norm["ref_no"] = ""
    if "balance" not in norm.columns:
        norm["balance"] = 0.0

    norm["category"] = [
        classify_transaction(desc, float(dr), float(cr))
        for desc, dr, cr in zip(norm["description"], norm["debit"], norm["credit"])
    ]
    norm["date_str"] = norm["date"].astype(str).str.slice(0, 10)
    return norm


def _readonly_authorizer(action: int, arg1: Optional[str], arg2: Optional[str], db_name: Optional[str], source: Optional[str]) -> int:
    """SQLite authorizer permitting strictly read-only SELECT and SQL function operations."""
    allowed_actions = {
        sqlite3.SQLITE_SELECT,
        sqlite3.SQLITE_READ,
        sqlite3.SQLITE_FUNCTION,
    }
    return sqlite3.SQLITE_OK if action in allowed_actions else sqlite3.SQLITE_DENY


def _build_memory_warehouse(df: pd.DataFrame) -> sqlite3.Connection:
    """Create an in-memory SQLite warehouse populated with normalized transactions."""
    enriched = prepare_warehouse_dataframe(df)
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            description TEXT NOT NULL,
            category TEXT NOT NULL,
            debit REAL NOT NULL,
            credit REAL NOT NULL,
            balance REAL NOT NULL,
            ref_no TEXT
        )
        """
    )
    rows = [
        (
            str(r["date_str"]),
            str(r["description"]),
            str(r["category"]),
            float(r["debit"]),
            float(r["credit"]),
            float(r["balance"]),
            str(r["ref_no"]),
        )
        for _, r in enriched.iterrows()
    ]
    conn.executemany(
        "INSERT INTO transactions (date, description, category, debit, credit, balance, ref_no) VALUES (?, ?, ?, ?, ?, ?, ?)",
        rows,
    )
    conn.commit()
    return conn


def run_safe_sql_query(df: pd.DataFrame, sql: str, max_rows: int = 100) -> Dict[str, Any]:
    """
    Execute a user-supplied read-only SQL query (SELECT or WITH CTE) against
    the normalized transaction warehouse using SQLite's native authorizer guard.
    """
    cleaned_sql = (sql or "").strip()
    if not cleaned_sql:
        raise ValueError("SQL query cannot be empty.")

    # Reject multi-statement batches (only allow a single trailing semicolon)
    body_without_trailing_semi = cleaned_sql[:-1].strip() if cleaned_sql.endswith(";") else cleaned_sql
    if ";" in body_without_trailing_semi:
        raise ValueError("Multiple SQL statements are not permitted.")

    if not re.match(r"^(SELECT|WITH)\b", body_without_trailing_semi, re.IGNORECASE):
        raise ValueError("Only read-only SELECT or WITH CTE queries are permitted.")

    conn = _build_memory_warehouse(df)
    try:
        conn.set_authorizer(_readonly_authorizer)
        cursor = conn.execute(body_without_trailing_semi)
        columns = [desc[0] for desc in (cursor.description or [])]
        fetched = cursor.fetchmany(max_rows)
        rows = [dict(zip(columns, row)) for row in fetched]
        return {
            "status": "SUCCESS",
            "columns": columns,
            "row_count": len(rows),
            "rows": rows,
        }
    except sqlite3.DatabaseError as exc:
        raise ValueError(f"SQL execution blocked or invalid: {exc}") from exc
    finally:
        conn.close()


def generate_sql_analytics(df: pd.DataFrame) -> Dict[str, Any]:
    """Compute Data Analyst KPI aggregations via SQLite GROUP BY and Window Functions."""
    category_res = run_safe_sql_query(df, PRESET_SQL_QUERIES["category_spend"]["sql"])
    cashflow_res = run_safe_sql_query(df, PRESET_SQL_QUERIES["running_cashflow"]["sql"])

    total_outflow = sum(float(r.get("total_outflow") or 0.0) for r in category_res["rows"])
    categories = []
    for r in category_res["rows"]:
        outflow = float(r.get("total_outflow") or 0.0)
        share_pct = round((outflow / total_outflow * 100.0), 1) if total_outflow > 0 else 0.0
        categories.append(
            {
                "category": r["category"],
                "tx_count": r["tx_count"],
                "total_outflow": outflow,
                "avg_debit": float(r.get("avg_debit") or 0.0),
                "share_pct": share_pct,
            }
        )

    return {
        "category_breakdown": categories,
        "cashflow_series": cashflow_res["rows"],
        "preset_queries": PRESET_SQL_QUERIES,
    }
