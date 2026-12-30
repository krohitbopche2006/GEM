Live Link ---     https://gem-f476.onrender.com



# Integrated Bid Compliance Verification Platform for GeM Procurement Officers

> **Oriental Institute of Science and Technology (OIST), Bhopal — Group No. 10**  
> **Team Members:** Kanika Chadha (Leader, `0105CS241182`), Kishan Patle (`0105CS241193`), Krohit Bopche (`0105CS241201`), Himanshu Pattaiya (`0105CS241171`), Mayank (`0105CS241220`)

An AI-assisted full-stack procurement verification prototype built for **Government e-Marketplace (GeM)** workflows. It automates checking multi-page vendor bid PDFs against **GFR 2017 (Rules 144 & 149)**, **DPIIT PPP-MII Order 2020 (Make in India %)**, **MSME EMD exemptions**, **ISO 9001:2015 expiry**, and technical specifications — returning exact PDF page numbers as audit proof.

---

## Key Features

- **GeM-Style Web Portal (Before vs After Mode):** Toggle between Manual (Before) and AI-Assisted (After) evaluation views.
- **Real PDF Upload & Parsing (`PyPDF` + `Tesseract OCR` fallback):** Extracts turnover, GSTIN, Udyam MSME, MII %, ISO expiry dates, CPU cores, RAM, interconnect, warranty, and non-blacklisting affidavits with exact page proof.
- **Automated Rule Engine (10 Clauses):** Weighted scoring — **Financial (35%)**, **Technical (35%)**, **Statutory (30%)** — classifying bids as `QUALIFIED`, `CONDITIONAL`, or `DISQUALIFIED`.
- **Red Flag & Fraud Alerts:** Catches expired ISO certificates, turnover shortfalls, unsigned Make-in-India forms, and sub-spec hardware.
- **ChromaDB RAG Assistant ("GeM AI Sahayak"):** Answers officer queries in English/Hinglish using live SQLite bid records + GFR rules. Optionally connects to **Gemini API** via `.env`.
- **Downloadable TEC Audit Report PDF (`ReportLab`):** Generates printable committee minutes with clause breakdowns and SHA-256 audit hashes.
- **Officer Authentication & Audit Logs:** `bcrypt`-hashed officer sign-in, tender creation, officer endorsement/clarification remarks, and Stage 3 financial bid unlock (L1 discovery).

---

## Tech Stack (Matches Presentation Slide 6)

| Layer | Technology | Why Used |
| --- | --- | --- |
| **Frontend** | HTML5, Tailwind CSS, JavaScript, Chart.js | Lightweight, responsive, zero build step, authentic GeM UI |
| **Backend API** | Python 3.10+ & FastAPI + Uvicorn | Fast async REST APIs, automatic Swagger docs (`/docs`), Pydantic validation |
| **Document Parsing / OCR** | PyPDF + Tesseract OCR (optional fallback) | Reads digital PDF text directly; falls back to OCR for scanned pages |
| **AI / RAG Search** | ChromaDB Vector Store + Rule/NER Engine + Optional Gemini LLM | Semantic search over GFR rules & bid pages without requiring paid APIs |
| **Database** | SQLite (exact 5-table ER schema) | Zero-setup relational DB matching the presentation ER diagram |
| **PDF Reports** | ReportLab | Generates real downloadable TEC Audit Minutes PDFs |
| **Auth & Integrity** | bcrypt + HMAC Token + SHA-256 Hash | Secure password storage & tamper-evident bid PDF hashes |

---

## Project Architecture & ER Diagram

### 5 Main Database Tables (Slide 8)

```mermaid
erDiagram
    BUYER_OFFICER ||--o{ TENDER : creates
    TENDER ||--o{ BID_SUBMISSION : receives
    VENDOR ||--o{ BID_SUBMISSION : submits
    BID_SUBMISSION ||--o{ COMPLIANCE_RESULT : generates

    BUYER_OFFICER {
        int officer_id PK
        string name
        string department
        string designation
        string email
        string password_hash
    }
    TENDER {
        int tender_id PK
        int officer_id FK
        string bid_number
        float min_turnover_req
        float mii_local_percent
        string closing_date
    }
    VENDOR {
        int vendor_id PK
        string company_name
        string gstin_number
        bool msme_registered
        float annual_turnover
    }
    BID_SUBMISSION {
        int bid_id PK
        int tender_id FK
        int vendor_id FK
        string bid_pdf_path
        float overall_ai_score
        string qualification_status
        string audit_hash
    }
    COMPLIANCE_RESULT {
        int check_id PK
        int bid_id FK
        string clause_name
        string ai_status
        string red_flag
        string page_reference
    }
```

### Folder Structure

```text
gem-verify-ai/
├── backend/
│   ├── main.py              # FastAPI REST endpoints + static frontend serving
│   ├── config.py            # Paths & .env configuration
│   ├── database.py          # SQLite 5-table schema, auth helpers, audit logs
│   ├── models.py            # Pydantic request/response schemas
│   ├── ocr_parser.py        # PyPDF text + Tesseract OCR fallback + NER extractor
│   ├── vector_store.py      # ChromaDB semantic search (RAG)
│   ├── compliance_engine.py # GFR 2017 / PPP-MII / ISO rule engine + optional Gemini LLM
│   ├── report_generator.py  # ReportLab TEC Audit PDF generator
│   └── sample_pdfs.py       # Auto-generates NIT & 4 sample vendor bid PDFs
├── frontend/
│   ├── index.html           # GeM Portal UI (Tailwind CSS + Chart.js)
│   └── app.js               # Live REST API integration
├── docs/
│   └── VIVA_QA_GUIDE.md     # Complete Viva & presentation Q&A guide (Hinglish/English)
├── requirements.txt
├── start.bat                # One-click Windows launcher
└── .env.example
```

---

## Quick Start (Run Locally)

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Start the server
- **Windows:** Double-click `start.bat`  
- **OR terminal:**
```bash
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

### 3. Open in Browser
- **GeM Verify AI Portal:** `http://127.0.0.1:8000`
- **Interactive API Docs (Swagger):** `http://127.0.0.1:8000/docs`
- **Health Diagnostics:** `http://127.0.0.1:8000/api/health`

### Demo Officer Credentials
- `officer@gem.gov.in` / `gem2026`
- `kanika@oist.edu.in` / `oist2026`

*(On first start, the backend automatically creates `data/gem_compliance.db`, generates realistic sample NIT & 4 vendor bid PDFs, parses them, scores them, and indexes them into ChromaDB.)*

---

## Optional Enhancements

1. **Live Gemini LLM Answers:** Copy `.env.example` to `.env` and add `GEMINI_API_KEY=your_key`.
2. **Scanned Image PDF OCR:** Install [Tesseract OCR](https://github.com/UB-Mannheim/tesseract/wiki) and optionally set `TESSERACT_CMD` in `.env`.

---

## Key API Endpoints

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Engine status (OCR, ChromaDB, LLM mode) |
| `GET` | `/api/stats` | Live dashboard KPIs & audit logs |
| `POST` | `/api/auth/login` | Officer bcrypt login → bearer token |
| `GET/POST` | `/api/tenders` | List/search or create GeM tenders |
| `GET` | `/api/tenders/{id}` | Tender details + evaluated bids |
| `POST` | `/api/tenders/{id}/upload-bid` | Upload real vendor PDF → parse → score → save |
| `POST` | `/api/tenders/{id}/unlock-financial` | Endorse TEC & unlock Stage 3 (L1 discovery) |
| `GET` | `/api/tenders/{id}/report-pdf` | Download TEC Audit Minutes PDF |
| `POST` | `/api/sahayak/ask` | Query GeM AI Sahayak (ChromaDB RAG) |

---

## Disclaimer

Academic prototype developed for presentation and educational purposes. It does not connect directly to live Government of India GeM production servers. All sample vendor names, GSTINs, and bid PDFs are synthetic test data.
