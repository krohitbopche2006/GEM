from typing import List, Optional
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3)
    password: str = Field(..., min_length=3)


class OfficerResponse(BaseModel):
    officer_id: int
    name: str
    department: str
    designation: str
    email: str


class TenderCreate(BaseModel):
    bid_number: str = Field(..., min_length=5, max_length=60)
    title: str = Field(..., min_length=5, max_length=200)
    category: str = "IT & HPC Servers"
    estimated_value_cr: float = Field(default=2.45, gt=0)
    min_turnover_req: float = Field(default=1.50, ge=0)
    mii_local_percent: float = Field(default=50.0, ge=0, le=100)
    min_cores: int = Field(default=64, ge=1)
    min_ram_gb: int = Field(default=512, ge=1)
    min_past_orders: int = Field(default=3, ge=0)
    closing_date: str = "2027-01-31"


class DecisionRequest(BaseModel):
    decision: str = Field(..., pattern="^(ENDORSED|CLARIFICATION_REQUESTED|REJECTED|PENDING)$")
    note: str = Field(default="", max_length=500)


class SahayakQuery(BaseModel):
    question: str = Field(..., min_length=2, max_length=600)
    tender_id: Optional[int] = None


class ComplianceResultOut(BaseModel):
    check_id: int
    bid_id: int
    clause_name: str
    requirement: str
    submitted_value: str
    ai_status: str
    red_flag: Optional[str] = None
    severity: str
    page_reference: str


class BidSummaryOut(BaseModel):
    bid_id: int
    tender_id: int
    vendor_id: int
    vendor_name: str
    gstin_number: str
    msme_registered: bool
    annual_turnover: float
    bid_ref_no: str
    bid_pdf_path: str
    overall_ai_score: float
    fin_score: float
    tech_score: float
    stat_score: float
    qualification_status: str
    mii_summary: str
    emd_summary: str
    turnover_summary: str
    quoted_price_lakh: Optional[float] = None
    audit_hash: str
    extraction_method: str
    officer_decision: str
    clarification_note: Optional[str] = None
    submitted_at: str
    risks: List[dict] = []
    clauses: List[ComplianceResultOut] = []
