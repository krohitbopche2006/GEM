import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
SAMPLE_PDF_DIR = DATA_DIR / "sample_pdfs"
REPORT_DIR = DATA_DIR / "reports"
CHROMA_DIR = DATA_DIR / "chroma_db"
DB_PATH = DATA_DIR / "gem_compliance.db"
FRONTEND_DIR = BASE_DIR / "frontend"

for folder in (DATA_DIR, UPLOAD_DIR, SAMPLE_PDF_DIR, REPORT_DIR, CHROMA_DIR):
    folder.mkdir(parents=True, exist_ok=True)

SECRET_KEY = os.getenv("SECRET_KEY", "gem-verify-ai-oist-group10-dev-secret-change-in-prod")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash").strip()
TESSERACT_CMD = os.getenv("TESSERACT_CMD", "").strip()
MAX_UPLOAD_MB = 50
