import hashlib
import hmac
import base64
import json
import sqlite3
import time
from typing import Any, Dict, List, Optional

import bcrypt

from backend.config import DB_PATH, SECRET_KEY


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def create_token(payload: Dict[str, Any], expires_in: int = 86400) -> str:
    data = dict(payload)
    data["exp"] = int(time.time()) + expires_in
    body = base64.urlsafe_b64encode(json.dumps(data).encode("utf-8")).decode("utf-8").rstrip("=")
    sig = hmac.new(SECRET_KEY.encode("utf-8"), body.encode("utf-8"), hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).decode("utf-8").rstrip("=")
    return f"{body}.{sig_b64}"


def verify_token(token: str) -> Optional[Dict[str, Any]]:
    if not token or "." not in token:
        return None
    try:
        body, sig_b64 = token.split(".", 1)
        expected_sig = hmac.new(SECRET_KEY.encode("utf-8"), body.encode("utf-8"), hashlib.sha256).digest()
        expected_b64 = base64.urlsafe_b64encode(expected_sig).decode("utf-8").rstrip("=")
        if not hmac.compare_digest(sig_b64, expected_b64):
            return None
        padded = body + "=" * (-len(body) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode("utf-8")).decode("utf-8"))
        if data.get("exp", 0) < int(time.time()):
            return None
        return data
    except Exception:
        return None


def compute_sha256(file_path: str) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return "SHA256:" + h.hexdigest()[:20]


def init_db() -> None:
    conn = get_conn()
    cur = conn.cursor()

    # Exact 5 ER Diagram Tables from Presentation Slide 8
    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS BUYER_OFFICER (
            officer_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            department TEXT NOT NULL,
            designation TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS TENDER (
            tender_id INTEGER PRIMARY KEY AUTOINCREMENT,
            officer_id INTEGER NOT NULL,
            bid_number TEXT UNIQUE NOT NULL,
            title TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'IT & HPC Servers',
            estimated_value_cr REAL NOT NULL DEFAULT 2.45,
            min_turnover_req REAL NOT NULL DEFAULT 1.50,
            mii_local_percent REAL NOT NULL DEFAULT 50.0,
            min_cores INTEGER NOT NULL DEFAULT 64,
            min_ram_gb INTEGER NOT NULL DEFAULT 512,
            min_past_orders INTEGER NOT NULL DEFAULT 3,
            closing_date TEXT NOT NULL,
            nit_pdf_path TEXT,
            status TEXT NOT NULL DEFAULT 'ACTIVE',
            financial_unlocked INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (officer_id) REFERENCES BUYER_OFFICER(officer_id)
        );

        CREATE TABLE IF NOT EXISTS VENDOR (
            vendor_id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_name TEXT UNIQUE NOT NULL,
            gstin_number TEXT NOT NULL,
            msme_registered INTEGER NOT NULL DEFAULT 0,
            annual_turnover REAL NOT NULL DEFAULT 0.0
        );

        CREATE TABLE IF NOT EXISTS BID_SUBMISSION (
            bid_id INTEGER PRIMARY KEY AUTOINCREMENT,
            tender_id INTEGER NOT NULL,
            vendor_id INTEGER NOT NULL,
            bid_ref_no TEXT UNIQUE NOT NULL,
            bid_pdf_path TEXT NOT NULL,
            overall_ai_score REAL NOT NULL DEFAULT 0.0,
            fin_score REAL NOT NULL DEFAULT 0.0,
            tech_score REAL NOT NULL DEFAULT 0.0,
            stat_score REAL NOT NULL DEFAULT 0.0,
            qualification_status TEXT NOT NULL DEFAULT 'PENDING',
            mii_summary TEXT NOT NULL DEFAULT '',
            emd_summary TEXT NOT NULL DEFAULT '',
            turnover_summary TEXT NOT NULL DEFAULT '',
            quoted_price_lakh REAL,
            audit_hash TEXT NOT NULL DEFAULT '',
            extraction_method TEXT NOT NULL DEFAULT 'PyPDF + Rule Engine',
            officer_decision TEXT NOT NULL DEFAULT 'PENDING',
            clarification_note TEXT,
            submitted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (tender_id) REFERENCES TENDER(tender_id),
            FOREIGN KEY (vendor_id) REFERENCES VENDOR(vendor_id)
        );

        CREATE TABLE IF NOT EXISTS COMPLIANCE_RESULT (
            check_id INTEGER PRIMARY KEY AUTOINCREMENT,
            bid_id INTEGER NOT NULL,
            clause_name TEXT NOT NULL,
            requirement TEXT NOT NULL,
            submitted_value TEXT NOT NULL,
            ai_status TEXT NOT NULL,
            red_flag TEXT,
            severity TEXT NOT NULL DEFAULT 'NONE',
            page_reference TEXT NOT NULL,
            FOREIGN KEY (bid_id) REFERENCES BID_SUBMISSION(bid_id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS AUDIT_LOG (
            log_id INTEGER PRIMARY KEY AUTOINCREMENT,
            actor TEXT NOT NULL,
            action TEXT NOT NULL,
            details TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """
    )

    conn.commit()
    conn.close()


def log_audit(actor: str, action: str, details: str) -> None:
    conn = get_conn()
    conn.execute(
        "INSERT INTO AUDIT_LOG (actor, action, details) VALUES (?, ?, ?)",
        (actor, action, details),
    )
    conn.commit()
    conn.close()


def seed_initial_officers_and_tenders() -> None:
    conn = get_conn()
    cur = conn.cursor()

    existing = cur.execute("SELECT COUNT(*) FROM BUYER_OFFICER").fetchone()[0]
    if existing == 0:
        officers = [
            (
                "Dr. Rajesh Sharma",
                "Department of Electronics & IT (MeitY)",
                "Senior Procurement Officer",
                "officer@gem.gov.in",
                hash_password("gem2026"),
            ),
            (
                "Kanika Chadha",
                "Technical Evaluation Committee (TEC)",
                "Lead Compliance Auditor",
                "kanika@oist.edu.in",
                hash_password("oist2026"),
            ),
        ]
        cur.executemany(
            """
            INSERT INTO BUYER_OFFICER (name, department, designation, email, password_hash)
            VALUES (?, ?, ?, ?, ?)
            """,
            officers,
        )
        conn.commit()

    officer_id = cur.execute("SELECT officer_id FROM BUYER_OFFICER LIMIT 1").fetchone()[0]

    existing_tenders = cur.execute("SELECT COUNT(*) FROM TENDER").fetchone()[0]
    if existing_tenders == 0:
        tenders = [
            (
                officer_id,
                "GEM/2026/B/598214",
                "High-Performance AI/HPC Rack Server Cluster (12 Nodes) with 5-Yr Onsite SLA",
                "IT & HPC Servers",
                2.45,
                1.50,
                50.0,
                64,
                512,
                3,
                "2027-02-15",
                "sample_pdfs/NIT_GEM_2026_B_598214.pdf",
                "ACTIVE",
                0,
            ),
            (
                officer_id,
                "GEM/2026/B/612480",
                "Enterprise Firewall & Zero-Trust Network Security Appliances (Qty 8)",
                "Cybersecurity",
                1.20,
                0.80,
                50.0,
                16,
                64,
                2,
                "2027-02-28",
                None,
                "ACTIVE",
                0,
            ),
            (
                officer_id,
                "GEM/2026/B/625901",
                "Smart Classroom Interactive Flat Panels & Lecture Capture Systems (Qty 40)",
                "Educational Hardware",
                0.95,
                0.60,
                50.0,
                8,
                16,
                2,
                "2027-03-10",
                None,
                "ACTIVE",
                0,
            ),
        ]
        cur.executemany(
            """
            INSERT INTO TENDER (
                officer_id, bid_number, title, category, estimated_value_cr,
                min_turnover_req, mii_local_percent, min_cores, min_ram_gb,
                min_past_orders, closing_date, nit_pdf_path, status, financial_unlocked
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            tenders,
        )
        conn.commit()

    conn.close()


def fetch_bid_full(bid_id: int) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    row = conn.execute(
        """
        SELECT b.*, v.company_name AS vendor_name, v.gstin_number,
               v.msme_registered, v.annual_turnover
        FROM BID_SUBMISSION b
        JOIN VENDOR v ON b.vendor_id = v.vendor_id
        WHERE b.bid_id = ?
        """,
        (bid_id,),
    ).fetchone()
    if not row:
        conn.close()
        return None
    clauses = conn.execute(
        "SELECT * FROM COMPLIANCE_RESULT WHERE bid_id = ? ORDER BY check_id ASC",
        (bid_id,),
    ).fetchall()
    conn.close()

    data = dict(row)
    data["msme_registered"] = bool(data["msme_registered"])
    data["clauses"] = [dict(c) for c in clauses]
    risks = []
    for c in data["clauses"]:
        if c["red_flag"]:
            risks.append(
                {
                    "level": c["severity"].lower(),
                    "text": c["red_flag"],
                    "page": c["page_reference"],
                    "clause": c["clause_name"],
                }
            )
    data["risks"] = risks
    return data


def fetch_bids_for_tender(tender_id: int) -> List[Dict[str, Any]]:
    conn = get_conn()
    ids = [
        r["bid_id"]
        for r in conn.execute(
            "SELECT bid_id FROM BID_SUBMISSION WHERE tender_id = ? ORDER BY overall_ai_score DESC",
            (tender_id,),
        ).fetchall()
    ]
    conn.close()
    result = []
    for bid_id in ids:
        full = fetch_bid_full(bid_id)
        if full:
            result.append(full)
    return result
