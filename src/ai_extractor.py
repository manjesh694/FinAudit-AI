"""
FinAudit AI - Multimodal Document & Transaction Extractor
Author: Manjesh G & CogniGuard Team
Description: Intelligent extractor leveraging Google Gemini 2.5 and robust
             forensic rule-based fallbacks to parse bank statements, invoices,
             and receipts into standardized tabular data.
"""

import json
import logging
import re
from typing import Any, Dict, List, Optional
import pandas as pd

from src.config import GEMINI_API_KEY

logger = logging.getLogger("finaudit.ai_extractor")


class AIExtractor:
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or GEMINI_API_KEY
        self.client = None
        if self.api_key:
            try:
                from google import genai
                self.client = genai.Client(api_key=self.api_key)
            except Exception as e:
                logger.warning(f"Failed to initialize Google GenAI Client: {e}")
                self.client = None

    def extract_transactions_from_text(self, text: str) -> Dict[str, Any]:
        """
        Parses unformatted bank statements or document text into structured transactions.
        Tries Gemini 2.5 Flash if available, otherwise executes high-precision regex parser.
        """
        if self.client:
            try:
                prompt = (
                    "You are a forensic financial auditor. Extract all financial transactions from the following raw document text.\n"
                    "Return ONLY a valid JSON object matching this schema:\n"
                    "{\n"
                    '  "opening_balance": float or null,\n'
                    '  "closing_balance": float or null,\n'
                    '  "document_type": "BANK_STATEMENT" | "TAX_INVOICE" | "RECEIPT",\n'
                    '  "transactions": [\n'
                    '    {"date": "YYYY-MM-DD", "description": "vendor/narration", "debit": float, "credit": float, "balance": float}\n'
                    "  ]\n"
                    "}\n\n"
                    f"Document Text:\n{text[:8000]}"
                )
                response = self.client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=prompt,
                )
                raw_json = response.text.strip()
                if "```json" in raw_json:
                    raw_json = raw_json.split("```json")[1].split("```")[0].strip()
                elif "```" in raw_json:
                    raw_json = raw_json.split("```")[1].split("```")[0].strip()
                parsed = json.loads(raw_json)
                return {
                    "source": "GEMINI_2.5_MULTIMODAL",
                    "opening_balance": parsed.get("opening_balance"),
                    "closing_balance": parsed.get("closing_balance"),
                    "document_type": parsed.get("document_type", "BANK_STATEMENT"),
                    "transactions": parsed.get("transactions", [])
                }
            except Exception as err:
                logger.info(f"Gemini LLM extraction failed or timed out: {err}. Falling back to Rule-Based Parser.")

        # Fallback Heuristic Parser
        return self._heuristic_parse(text)

    def _heuristic_parse(self, text: str) -> Dict[str, Any]:
        """Heuristic line-by-line regex parser for bank statements & receipts."""
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        transactions: List[Dict[str, Any]] = []
        opening_bal = None
        closing_bal = None

        # Detect opening/closing balance if mentioned
        for line in lines:
            line_lower = line.lower()
            if "opening balance" in line_lower or "open bal" in line_lower:
                m = re.search(r"[\d,]+(?:\.\d{2})?", line)
                if m:
                    try:
                        opening_bal = float(m.group(0).replace(",", ""))
                    except ValueError:
                        pass
            elif "closing balance" in line_lower or "close bal" in line_lower or "ending bal" in line_lower:
                m = re.search(r"[\d,]+(?:\.\d{2})?", line)
                if m:
                    try:
                        closing_bal = float(m.group(0).replace(",", ""))
                    except ValueError:
                        pass

        # Regex for dates: YYYY-MM-DD or DD/MM/YYYY or DD-MM-YYYY
        date_pattern = r"(\d{4}[-/]\d{2}[-/]\d{2}|\d{2}[-/]\d{2}[-/]\d{4})"
        # Regex for amounts: 1,234.56 or 50000.00
        amount_pattern = r"(?:(?:INR|Rs\.?|₹|\$)\s*)?([\d,]+\.\d{2})"

        for line in lines:
            date_match = re.search(date_pattern, line)
            if not date_match:
                continue

            date_str = date_match.group(1)
            amounts = [float(a.replace(",", "")) for a in re.findall(amount_pattern, line)]

            # Clean description by removing date and amounts
            desc = re.sub(date_pattern, "", line)
            desc = re.sub(r"(?:INR|Rs\.?|₹|\$)", "", desc)
            desc = re.sub(r"[\d,]+\.\d{2}", "", desc).strip()
            desc = re.sub(r"[\|\,\;\t]+", " ", desc).strip()
            if not desc:
                desc = "Transaction Item"

            debit = 0.0
            credit = 0.0
            balance = 0.0

            line_lower = line.lower()
            if "cr" in line_lower or "credit" in line_lower or "deposit" in line_lower:
                if amounts:
                    credit = amounts[0]
                    if len(amounts) > 1:
                        balance = amounts[-1]
            elif "dr" in line_lower or "debit" in line_lower or "withdrawal" in line_lower:
                if amounts:
                    debit = amounts[0]
                    if len(amounts) > 1:
                        balance = amounts[-1]
            else:
                # Default logic: if single amount, treat as debit unless marked otherwise
                if amounts:
                    debit = amounts[0]
                    if len(amounts) > 1:
                        balance = amounts[-1]

            transactions.append({
                "date": date_str,
                "description": desc,
                "debit": debit,
                "credit": credit,
                "balance": balance
            })

        return {
            "source": "FORENSIC_RULE_PARSER",
            "opening_balance": opening_bal,
            "closing_balance": closing_bal,
            "document_type": "BANK_STATEMENT",
            "transactions": transactions
        }
