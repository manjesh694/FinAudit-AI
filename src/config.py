import os

APP_TITLE = "FinAudit AI — Automated Financial Statement & Document Auditor"
APP_VERSION = "1.0.0"
HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "8001"))

# Optional Gemini API Key for Live Multimodal LLM Extraction
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
