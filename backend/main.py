import re
import shutil
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.compliance_engine import evaluate_bid_against_tender, generate_sahayak_answer
from backend.config import (
    FRONTEND_DIR,
    GEMINI_API_KEY,
    MAX_UPLOAD_MB,
    SAMPLE_PDF_DIR,
    UPLOAD_DIR,
)
from backend.database import (
    compute_sha256,
    create_token,
    fetch_bid_full,
    fetch_bids_for_tender,
    get_conn,
    init_db,
    log_audit,
    seed_initial_officers_and_tenders,
    verify_password,
    verify_token,
)
from backend.models import DecisionRequest, LoginRequest, SahayakQuery, TenderCreate
from backend.ocr_parser import extract_pages_from_pdf, parse_bid_entities, tesseract_available
from backend.report_generator import generate_tec_audit_pdf
from backend.sample_pdfs import ensure_sample_pdfs
from backend.vector_store import vector_store


def _safe_filename(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._\-]", "_", Path(name).name)


def ingest_bid_pdf(
    tender_id: int,
    pdf_path: Path,
    original_filename: str,
    actor: str = "System Seeder",
    relative_path_override: Optional[str] = None,
) -> Dict[str, Any]:
    conn = get_conn()
    tender_row = conn.execute("SELECT * FROM TENDER WHERE tender_id = ?", (tender_id,)).fetchone()
    conn.close()
    if not tender_row:
        raise HTTPException(status_code=404, detail="Tender not found")
    tender = dict(tender_row)

    pages, extraction_method = extract_pages_from_pdf(str(pdf_path))
    entities = parse_bid_entities(pages, filename_fallback=original_filename)
    eval_result = evaluate_bid_against_tender(entities, tender)
    audit_hash = compute_sha256(str(pdf_path))

    conn = get_conn()
    cur = conn.cursor()

    # Upsert VENDOR
    vrow = cur.execute(
        "SELECT vendor_id FROM VENDOR WHERE company_name = ?",
        (entities["vendor_name"],),
    ).fetchone()
    if vrow:
        vendor_id = vrow["vendor_id"]
        cur.execute(
            """
            UPDATE VENDOR SET gstin_number = ?, msme_registered = ?, annual_turnover = ?
            WHERE vendor_id = ?
            """,
            (
                entities["gstin"],
                1 if entities["msme_registered"] else 0,
                float(entities["turnover_cr"] or 0.0),
                vendor_id,
            ),
        )
    else:
        cur.execute(
            """
            INSERT INTO VENDOR (company_name, gstin_number, msme_registered, annual_turnover)
            VALUES (?, ?, ?, ?)
            """,
            (
                entities["vendor_name"],
                entities["gstin"],
                1 if entities["msme_registered"] else 0,
                float(entities["turnover_cr"] or 0.0),
            ),
        )
        vendor_id = cur.lastrowid

    # Unique bid reference number
    existing_count = cur.execute(
        "SELECT COUNT(*) FROM BID_SUBMISSION WHERE tender_id = ?", (tender_id,)
    ).fetchone()[0]
    bid_ref_no = f"{tender['bid_number']}-B{existing_count + 1:02d}"

    # Replace if same tender+vendor+hash already exists, else insert
    dup = cur.execute(
        "SELECT bid_id FROM BID_SUBMISSION WHERE tender_id = ? AND vendor_id = ? AND audit_hash = ?",
        (tender_id, vendor_id, audit_hash),
    ).fetchone()
    rel_pdf = relative_path_override or f"uploads/{pdf_path.name}"

    if dup:
        bid_id = dup["bid_id"]
        cur.execute(
            """
            UPDATE BID_SUBMISSION
            SET overall_ai_score=?, fin_score=?, tech_score=?, stat_score=?,
                qualification_status=?, mii_summary=?, emd_summary=?, turnover_summary=?,
                quoted_price_lakh=?, extraction_method=?, bid_pdf_path=?
            WHERE bid_id=?
            """,
            (
                eval_result["overall_ai_score"],
                eval_result["fin_score"],
                eval_result["tech_score"],
                eval_result["stat_score"],
                eval_result["qualification_status"],
                eval_result["mii_summary"],
                eval_result["emd_summary"],
                eval_result["turnover_summary"],
                entities.get("quoted_price_lakh"),
                extraction_method,
                rel_pdf,
                bid_id,
            ),
        )
        cur.execute("DELETE FROM COMPLIANCE_RESULT WHERE bid_id = ?", (bid_id,))
    else:
        cur.execute(
            """
            INSERT INTO BID_SUBMISSION (
                tender_id, vendor_id, bid_ref_no, bid_pdf_path,
                overall_ai_score, fin_score, tech_score, stat_score,
                qualification_status, mii_summary, emd_summary, turnover_summary,
                quoted_price_lakh, audit_hash, extraction_method
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                tender_id,
                vendor_id,
                bid_ref_no,
                rel_pdf,
                eval_result["overall_ai_score"],
                eval_result["fin_score"],
                eval_result["tech_score"],
                eval_result["stat_score"],
                eval_result["qualification_status"],
                eval_result["mii_summary"],
                eval_result["emd_summary"],
                eval_result["turnover_summary"],
                entities.get("quoted_price_lakh"),
                audit_hash,
                extraction_method,
            ),
        )
        bid_id = cur.lastrowid

    for c in eval_result["clauses"]:
        cur.execute(
            """
            INSERT INTO COMPLIANCE_RESULT (
                bid_id, clause_name, requirement, submitted_value,
                ai_status, red_flag, severity, page_reference
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                bid_id,
                c["clause_name"],
                c["requirement"],
                c["submitted_value"],
                c["ai_status"],
                c["red_flag"],
                c["severity"],
                c["page_reference"],
            ),
        )

    conn.commit()
    conn.close()

    # Index extracted PDF pages into ChromaDB vector store for RAG
    vector_store.index_bid_pages(bid_id, entities["vendor_name"], bid_ref_no, pages)
    log_audit(
        actor,
        "BID_EVALUATED",
        f"Evaluated {entities['vendor_name']} on {tender['bid_number']} -> {eval_result['qualification_status']} ({eval_result['overall_ai_score']}%)",
    )
    return fetch_bid_full(bid_id)


def seed_sample_bids_if_empty() -> None:
    sample_files = ensure_sample_pdfs()
    conn = get_conn()
    count = conn.execute("SELECT COUNT(*) FROM BID_SUBMISSION").fetchone()[0]
    first_tender = conn.execute(
        "SELECT tender_id FROM TENDER WHERE bid_number = 'GEM/2026/B/598214' LIMIT 1"
    ).fetchone()
    conn.close()

    if count == 0 and first_tender:
        tid = first_tender["tender_id"]
        for fname, fpath in sample_files:
            ingest_bid_pdf(
                tender_id=tid,
                pdf_path=fpath,
                original_filename=fname,
                actor="System Initializer",
                relative_path_override=f"sample_pdfs/{fname}",
            )


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    seed_initial_officers_and_tenders()
    seed_sample_bids_if_empty()
    yield


app = FastAPI(
    title="Integrated Bid Compliance Verification Platform for GeM Officers",
    description="Group No. 10 — OIST | FastAPI + SQLite (5-table ER Schema) + PyPDF/Tesseract OCR + ChromaDB RAG + ReportLab PDF",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_optional_officer(authorization: Optional[str] = Header(default=None)) -> Optional[Dict[str, Any]]:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    token = authorization.split(" ", 1)[1].strip()
    return verify_token(token)


@app.get("/api/health")
def health_check():
    vs = vector_store.status()
    return {
        "status": "ok",
        "project": "Integrated Bid Compliance Verification Platform for GeM Procurement Officers",
        "group": "Group No. 10 (OIST)",
        "tesseract_ocr_binary": tesseract_available(),
        "llm_mode": (
            "Gemini API + ChromaDB RAG"
            if (GEMINI_API_KEY and vs["chromadb_active"])
            else "Gemini API + Keyword RAG"
            if GEMINI_API_KEY
            else "Offline ChromaDB RAG + Rule Engine"
            if vs["chromadb_active"]
            else "Offline Keyword RAG + Rule Engine"
        ),
        "vector_store": vs,
    }


@app.get("/api/stats")
def get_dashboard_stats():
    conn = get_conn()
    tenders_count = conn.execute("SELECT COUNT(*) FROM TENDER").fetchone()[0]
    bids_count = conn.execute("SELECT COUNT(*) FROM BID_SUBMISSION").fetchone()[0]
    qualified_count = conn.execute(
        "SELECT COUNT(*) FROM BID_SUBMISSION WHERE qualification_status = 'QUALIFIED'"
    ).fetchone()[0]
    conditional_count = conn.execute(
        "SELECT COUNT(*) FROM BID_SUBMISSION WHERE qualification_status = 'CONDITIONAL'"
    ).fetchone()[0]
    disqualified_count = conn.execute(
        "SELECT COUNT(*) FROM BID_SUBMISSION WHERE qualification_status = 'DISQUALIFIED'"
    ).fetchone()[0]
    red_flags_count = conn.execute(
        "SELECT COUNT(*) FROM COMPLIANCE_RESULT WHERE severity IN ('CRITICAL', 'HIGH')"
    ).fetchone()[0]
    total_val = conn.execute("SELECT COALESCE(SUM(estimated_value_cr), 0) FROM TENDER").fetchone()[0]
    recent_logs = [
        dict(r)
        for r in conn.execute("SELECT * FROM AUDIT_LOG ORDER BY log_id DESC LIMIT 12").fetchall()
    ]
    conn.close()
    return {
        "tenders_count": tenders_count,
        "bids_count": bids_count,
        "qualified_count": qualified_count,
        "conditional_count": conditional_count,
        "disqualified_count": disqualified_count,
        "red_flags_count": red_flags_count,
        "total_estimated_value_cr": round(float(total_val), 2),
        "recent_audit_logs": recent_logs,
        "vector_store": vector_store.status(),
    }


# ---------------- AUTH ----------------
@app.post("/api/auth/login")
def login(payload: LoginRequest):
    conn = get_conn()
    row = conn.execute(
        "SELECT * FROM BUYER_OFFICER WHERE lower(email) = lower(?)",
        (payload.email.strip(),),
    ).fetchone()
    conn.close()
    if not row or not verify_password(payload.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    officer = {
        "officer_id": row["officer_id"],
        "name": row["name"],
        "department": row["department"],
        "designation": row["designation"],
        "email": row["email"],
    }
    token = create_token(officer)
    log_audit(officer["name"], "LOGIN", f"Officer signed in ({officer['email']})")
    return {"access_token": token, "token_type": "bearer", "officer": officer}


@app.get("/api/auth/me")
def get_me(officer: Optional[Dict[str, Any]] = Depends(get_optional_officer)):
    if not officer:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return officer


# ---------------- TENDERS ----------------
@app.get("/api/tenders")
def list_tenders(q: Optional[str] = None):
    conn = get_conn()
    sql = """
        SELECT t.*, o.name AS officer_name, o.department AS officer_department,
               (SELECT COUNT(*) FROM BID_SUBMISSION b WHERE b.tender_id = t.tender_id) AS bid_count,
               (SELECT COUNT(*) FROM BID_SUBMISSION b WHERE b.tender_id = t.tender_id AND b.qualification_status = 'QUALIFIED') AS qualified_count
        FROM TENDER t
        JOIN BUYER_OFFICER o ON t.officer_id = o.officer_id
    """
    params: List[Any] = []
    if q and q.strip():
        sql += " WHERE lower(t.bid_number) LIKE ? OR lower(t.title) LIKE ? OR lower(t.category) LIKE ?"
        like = f"%{q.strip().lower()}%"
        params.extend([like, like, like])
    sql += " ORDER BY t.tender_id ASC"
    rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    conn.close()
    return rows


@app.get("/api/tenders/{tender_id}")
def get_tender_detail(tender_id: int):
    conn = get_conn()
    row = conn.execute(
        """
        SELECT t.*, o.name AS officer_name, o.department AS officer_department
        FROM TENDER t
        JOIN BUYER_OFFICER o ON t.officer_id = o.officer_id
        WHERE t.tender_id = ?
        """,
        (tender_id,),
    ).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Tender not found")
    tender = dict(row)
    tender["bids"] = fetch_bids_for_tender(tender_id)
    return tender


@app.post("/api/tenders", status_code=201)
def create_tender(payload: TenderCreate, officer: Optional[Dict[str, Any]] = Depends(get_optional_officer)):
    conn = get_conn()
    cur = conn.cursor()
    if officer:
        officer_id = officer["officer_id"]
        actor = officer["name"]
    else:
        officer_id = cur.execute("SELECT officer_id FROM BUYER_OFFICER LIMIT 1").fetchone()[0]
        actor = "Procurement Officer"

    exists = cur.execute("SELECT tender_id FROM TENDER WHERE bid_number = ?", (payload.bid_number.strip(),)).fetchone()
    if exists:
        conn.close()
        raise HTTPException(status_code=400, detail="Tender bid number already exists")

    cur.execute(
        """
        INSERT INTO TENDER (
            officer_id, bid_number, title, category, estimated_value_cr,
            min_turnover_req, mii_local_percent, min_cores, min_ram_gb,
            min_past_orders, closing_date
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            officer_id,
            payload.bid_number.strip(),
            payload.title.strip(),
            payload.category.strip(),
            payload.estimated_value_cr,
            payload.min_turnover_req,
            payload.mii_local_percent,
            payload.min_cores,
            payload.min_ram_gb,
            payload.min_past_orders,
            payload.closing_date.strip(),
        ),
    )
    tid = cur.lastrowid
    conn.commit()
    conn.close()
    log_audit(actor, "TENDER_CREATED", f"Created GeM tender {payload.bid_number}")
    return get_tender_detail(tid)


@app.post("/api/tenders/{tender_id}/unlock-financial")
def unlock_financial_stage(tender_id: int, officer: Optional[Dict[str, Any]] = Depends(get_optional_officer)):
    conn = get_conn()
    trow = conn.execute("SELECT * FROM TENDER WHERE tender_id = ?", (tender_id,)).fetchone()
    if not trow:
        conn.close()
        raise HTTPException(status_code=404, detail="Tender not found")
    conn.execute("UPDATE TENDER SET financial_unlocked = 1 WHERE tender_id = ?", (tender_id,))
    conn.commit()
    conn.close()

    bids = fetch_bids_for_tender(tender_id)
    qualified_with_price = [
        b for b in bids if b["qualification_status"] == "QUALIFIED" and b.get("quoted_price_lakh")
    ]
    qualified_with_price.sort(key=lambda x: x["quoted_price_lakh"])
    l1 = qualified_with_price[0] if qualified_with_price else None

    actor = officer["name"] if officer else "TEC Officer"
    log_audit(
        actor,
        "STAGE_3_UNLOCKED",
        f"Financial bids decrypted for {trow['bid_number']}" + (f" | L1: {l1['vendor_name']}" if l1 else ""),
    )
    return {
        "financial_unlocked": True,
        "l1_bidder": (
            {
                "bid_id": l1["bid_id"],
                "vendor_name": l1["vendor_name"],
                "quoted_price_lakh": l1["quoted_price_lakh"],
                "quoted_price_cr": round(l1["quoted_price_lakh"] / 100.0, 2),
            }
            if l1
            else None
        ),
    }


@app.post("/api/tenders/{tender_id}/rescan")
def rescan_tender_bids(tender_id: int, officer: Optional[Dict[str, Any]] = Depends(get_optional_officer)):
    bids = fetch_bids_for_tender(tender_id)
    refreshed = []
    actor = officer["name"] if officer else "Procurement Officer"
    for b in bids:
        rel = b["bid_pdf_path"]
        candidate = (SAMPLE_PDF_DIR.parent / rel).resolve()
        if candidate.exists():
            refreshed.append(
                ingest_bid_pdf(
                    tender_id=tender_id,
                    pdf_path=candidate,
                    original_filename=candidate.name,
                    actor=actor,
                    relative_path_override=rel,
                )
            )
    return {"rescanned": len(refreshed), "bids": refreshed}


# ---------------- BIDS & PDF UPLOAD ----------------
@app.get("/api/tenders/{tender_id}/bids")
def list_bids(tender_id: int, status: Optional[str] = None):
    bids = fetch_bids_for_tender(tender_id)
    if status and status.upper() != "ALL":
        bids = [b for b in bids if b["qualification_status"] == status.upper()]
    return bids


@app.get("/api/bids/{bid_id}")
def get_bid(bid_id: int):
    bid = fetch_bid_full(bid_id)
    if not bid:
        raise HTTPException(status_code=404, detail="Bid not found")
    return bid


@app.post("/api/tenders/{tender_id}/upload-bid", status_code=201)
async def upload_bid_pdf(
    tender_id: int,
    file: UploadFile = File(...),
    officer: Optional[Dict[str, Any]] = Depends(get_optional_officer),
):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are allowed")

    contents = await file.read()
    if len(contents) == 0:
        raise HTTPException(status_code=400, detail="Uploaded PDF file is empty")
    if len(contents) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(status_code=400, detail=f"File exceeds {MAX_UPLOAD_MB} MB limit")

    safe_name = f"t{tender_id}_{_safe_filename(file.filename)}"
    save_path = UPLOAD_DIR / safe_name
    save_path.write_bytes(contents)

    actor = officer["name"] if officer else "Procurement Officer"
    try:
        bid_data = ingest_bid_pdf(
            tender_id=tender_id,
            pdf_path=save_path,
            original_filename=file.filename,
            actor=actor,
            relative_path_override=f"uploads/{safe_name}",
        )
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Could not parse PDF: {exc}")

    return bid_data


@app.post("/api/tenders/{tender_id}/scan-sample")
def scan_sample_profile(
    tender_id: int,
    profile: str = Form("technova"),
    officer: Optional[Dict[str, Any]] = Depends(get_optional_officer),
):
    mapping = {
        "technova": "TechNova_Systems_Bid.pdf",
        "bharat": "Bharat_Infotech_Bid.pdf",
        "zenith": "Zenith_Cyber_Bid.pdf",
        "apex": "Apex_Infra_Bid.pdf",
    }
    fname = mapping.get(profile.lower())
    if not fname:
        raise HTTPException(status_code=400, detail="Unknown sample profile")
    fpath = SAMPLE_PDF_DIR / fname
    if not fpath.exists():
        ensure_sample_pdfs()
    actor = officer["name"] if officer else "Procurement Officer"
    return ingest_bid_pdf(
        tender_id=tender_id,
        pdf_path=fpath,
        original_filename=fname,
        actor=actor,
        relative_path_override=f"sample_pdfs/{fname}",
    )


@app.post("/api/bids/{bid_id}/decision")
def update_bid_decision(
    bid_id: int,
    payload: DecisionRequest,
    officer: Optional[Dict[str, Any]] = Depends(get_optional_officer),
):
    bid = fetch_bid_full(bid_id)
    if not bid:
        raise HTTPException(status_code=404, detail="Bid not found")

    conn = get_conn()
    conn.execute(
        "UPDATE BID_SUBMISSION SET officer_decision = ?, clarification_note = ? WHERE bid_id = ?",
        (payload.decision, payload.note.strip(), bid_id),
    )
    conn.commit()
    conn.close()

    actor = officer["name"] if officer else "Procurement Officer"
    log_audit(actor, payload.decision, f"{bid['vendor_name']} ({bid['bid_ref_no']}): {payload.note or 'No remarks'}")
    return fetch_bid_full(bid_id)


@app.delete("/api/bids/{bid_id}")
def delete_bid(bid_id: int, officer: Optional[Dict[str, Any]] = Depends(get_optional_officer)):
    bid = fetch_bid_full(bid_id)
    if not bid:
        raise HTTPException(status_code=404, detail="Bid not found")
    conn = get_conn()
    conn.execute("DELETE FROM COMPLIANCE_RESULT WHERE bid_id = ?", (bid_id,))
    conn.execute("DELETE FROM BID_SUBMISSION WHERE bid_id = ?", (bid_id,))
    conn.commit()
    conn.close()
    actor = officer["name"] if officer else "Procurement Officer"
    log_audit(actor, "BID_REMOVED", f"Removed {bid['vendor_name']} ({bid['bid_ref_no']})")
    return {"deleted": True, "bid_id": bid_id}


# ---------------- PDF DOWNLOADS ----------------
@app.get("/api/tenders/{tender_id}/report-pdf")
def download_report_pdf(tender_id: int):
    detail = get_tender_detail(tender_id)
    out_path = generate_tec_audit_pdf(detail, detail["bids"])
    log_audit("System", "REPORT_DOWNLOADED", f"Generated TEC Audit PDF for {detail['bid_number']}")
    return FileResponse(
        path=str(out_path),
        media_type="application/pdf",
        filename=out_path.name,
    )


@app.get("/api/tenders/{tender_id}/nit-pdf")
def download_nit_pdf(tender_id: int):
    conn = get_conn()
    row = conn.execute("SELECT bid_number, nit_pdf_path FROM TENDER WHERE tender_id = ?", (tender_id,)).fetchone()
    conn.close()
    if not row or not row["nit_pdf_path"]:
        raise HTTPException(status_code=404, detail="NIT PDF not attached for this tender")
    target = (SAMPLE_PDF_DIR.parent / row["nit_pdf_path"]).resolve()
    if not target.exists():
        raise HTTPException(status_code=404, detail="NIT PDF file missing on disk")
    return FileResponse(path=str(target), media_type="application/pdf", filename=target.name)


@app.get("/api/bids/{bid_id}/pdf")
def download_bid_pdf(bid_id: int):
    bid = fetch_bid_full(bid_id)
    if not bid:
        raise HTTPException(status_code=404, detail="Bid not found")
    target = (SAMPLE_PDF_DIR.parent / bid["bid_pdf_path"]).resolve()
    if not target.exists():
        raise HTTPException(status_code=404, detail="Bid PDF file not found on disk")
    return FileResponse(path=str(target), media_type="application/pdf", filename=target.name)


# ---------------- RAG / AI SAHAYAK CHAT ----------------
@app.post("/api/sahayak/ask")
async def ask_sahayak(payload: SahayakQuery):
    if payload.tender_id:
        bids = fetch_bids_for_tender(payload.tender_id)
    else:
        conn = get_conn()
        first = conn.execute("SELECT tender_id FROM TENDER ORDER BY tender_id ASC LIMIT 1").fetchone()
        conn.close()
        bids = fetch_bids_for_tender(first["tender_id"]) if first else []

    hits = vector_store.search(payload.question, n_results=4)
    result = await generate_sahayak_answer(
        payload.question,
        hits,
        bids,
        chromadb_active=vector_store.status()["chromadb_active"],
    )
    return result


# ---------------- FRONTEND STATIC SERVING ----------------
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/")
def serve_home():
    index_file = FRONTEND_DIR / "index.html"
    if not index_file.exists():
        return {"message": "GeM Verify AI backend is running. Visit /docs for Swagger API."}
    return FileResponse(str(index_file))
