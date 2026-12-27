from datetime import datetime
from typing import Any, Dict, List, Optional
import httpx

from backend.config import GEMINI_API_KEY, GEMINI_MODEL


def _status_points(status: str) -> float:
    if status == "COMPLIANT":
        return 100.0
    if status == "PARTIAL":
        return 60.0
    return 0.0


def evaluate_bid_against_tender(entities: Dict[str, Any], tender: Dict[str, Any]) -> Dict[str, Any]:
    """
    Deterministic Rule Engine + GeM / GFR 2017 Compliance Evaluator.
    Checks 10 standard clauses mapped to Financial, Technical, and Statutory buckets.
    """
    today = datetime(2026, 12, 20)
    min_turnover = float(tender["min_turnover_req"])
    min_mii = float(tender["mii_local_percent"])
    min_cores = int(tender["min_cores"])
    min_ram = int(tender["min_ram_gb"])
    min_past = int(tender.get("min_past_orders", 3))

    clauses: List[Dict[str, Any]] = []

    # --- FINANCIAL CLAUSES ---
    t_val = entities.get("turnover_cr")
    if t_val is not None and t_val >= min_turnover:
        status = "COMPLIANT"
        rf = None
        sev = "NONE"
        t_summary = f"Pass (Min ₹{min_turnover:.2f} Cr)" if t_val >= min_turnover * 1.15 else "Pass (Marginal)"
        if t_val < min_turnover * 1.15:
            rf = f"Marginal Turnover: ₹{t_val:.2f} Cr is close to mandatory ₹{min_turnover:.2f} Cr threshold."
            sev = "LOW"
    else:
        status = "NON-COMPLIANT"
        shortfall = (min_turnover - (t_val or 0.0)) * 100
        rf = f"Mandatory Deficit: Audited turnover is {'missing' if t_val is None else f'₹{t_val:.2f} Cr'} vs required ₹{min_turnover:.2f} Cr (Shortfall ₹{shortfall:.1f} Lakhs)."
        sev = "CRITICAL"
        t_summary = f"Fail (Shortfall ₹{shortfall:.0f} Lakhs)"

    clauses.append(
        {
            "clause_name": "3.1 Annual Turnover (GFR 2017)",
            "requirement": f">= ₹ {min_turnover:.2f} Cr avg for last 3 FYs",
            "submitted_value": entities.get("turnover_raw", "Not detected"),
            "ai_status": status,
            "red_flag": rf,
            "severity": sev,
            "page_reference": f"Page {entities.get('turnover_page', 1)}, Balance Sheet / CA Cert",
            "bucket": "FIN",
        }
    )

    p_orders = entities.get("past_orders")
    if p_orders is not None and p_orders >= min_past:
        status, rf, sev = "COMPLIANT", None, "NONE"
    elif p_orders is not None and p_orders >= max(1, min_past - 1):
        status = "PARTIAL"
        rf = f"Past Performance Partial: {p_orders} completed orders vs {min_past} required."
        sev = "MEDIUM"
    else:
        status = "NON-COMPLIANT"
        rf = f"Ineligible Past Performance: {entities.get('past_raw', 'Insufficient orders')} (Required: {min_past})."
        sev = "HIGH"

    clauses.append(
        {
            "clause_name": "3.2 Past Performance",
            "requirement": f"Min {min_past} similar completed Govt/PSU orders",
            "submitted_value": entities.get("past_raw", "Not found"),
            "ai_status": status,
            "red_flag": rf,
            "severity": sev,
            "page_reference": f"Page {entities.get('past_page', 1)}, Work Orders",
            "bucket": "FIN",
        }
    )

    emd_raw = entities.get("emd_raw", "Not found")
    if (
        emd_raw.startswith("Valid MSME")
        or emd_raw.startswith("MSME Registered")
        or emd_raw.startswith("Verified (Bank Guarantee")
    ):
        status, rf, sev = "COMPLIANT", None, "NONE"
        emd_summary = "Exempt (Valid MSME)" if "MSME" in emd_raw else "Verified (Bank Guarantee)"
    else:
        status = "NON-COMPLIANT"
        rf = "EMD Deficiency: Neither Bank Guarantee nor valid Udyam MSME certificate attached."
        sev = "HIGH"
        emd_summary = "Deficient (No BG / No MSME)"

    clauses.append(
        {
            "clause_name": "3.3 EMD Exemption / Bid Security",
            "requirement": "Valid Bank Guarantee or Udyam MSME Certificate",
            "submitted_value": emd_raw,
            "ai_status": status,
            "red_flag": rf,
            "severity": sev,
            "page_reference": f"Page {entities.get('emd_page', 1)}, EMD / Udyam Doc",
            "bucket": "FIN",
        }
    )

    # --- TECHNICAL CLAUSES ---
    cores = entities.get("cpu_cores")
    if cores is not None and cores >= min_cores:
        status, rf, sev = "COMPLIANT", None, "NONE"
    else:
        status = "NON-COMPLIANT"
        rf = f"Sub-spec Processor: Offered {cores or 'unknown'} cores vs required {min_cores} cores."
        sev = "HIGH"

    clauses.append(
        {
            "clause_name": "4.1 Processor Cores",
            "requirement": f"Min {min_cores} Cores per node",
            "submitted_value": entities.get("cpu_raw", "Not specified"),
            "ai_status": status,
            "red_flag": rf,
            "severity": sev,
            "page_reference": f"Page {entities.get('cpu_page', 1)}, Spec Sheet",
            "bucket": "TECH",
        }
    )

    ram = entities.get("ram_gb")
    ram_type = entities.get("ram_type", "UNKNOWN")
    if ram is not None and ram >= min_ram and ram_type in ("DDR5", "UNKNOWN", ""):
        status, rf, sev = "COMPLIANT", None, "NONE"
    elif ram is not None and ram >= min_ram:
        status = "PARTIAL"
        rf = f"RAM generation mismatch: {ram}GB {ram_type} offered vs DDR5 expected."
        sev = "MEDIUM"
    else:
        status = "NON-COMPLIANT"
        rf = f"Sub-spec Memory: {entities.get('ram_raw', 'Not specified')} vs required {min_ram}GB DDR5 ECC."
        sev = "HIGH"

    clauses.append(
        {
            "clause_name": "4.2 Memory (RAM)",
            "requirement": f"Min {min_ram}GB DDR5 ECC Registered RAM",
            "submitted_value": entities.get("ram_raw", "Not specified"),
            "ai_status": status,
            "red_flag": rf,
            "severity": sev,
            "page_reference": f"Page {entities.get('ram_page', 1)}, RAM Datasheet",
            "bucket": "TECH",
        }
    )

    ic_status = entities.get("interconnect_status", "PARTIAL")
    ic_rf = None
    ic_sev = "NONE"
    if ic_status == "NON-COMPLIANT":
        ic_rf = f"Network bottleneck: {entities.get('interconnect_raw')} below 100GbE / 200G HDR requirement."
        ic_sev = "HIGH"
    elif ic_status == "PARTIAL":
        ic_rf = "Equivalent 100GbE interconnect offered; minor compatibility check advised."
        ic_sev = "LOW"

    clauses.append(
        {
            "clause_name": "4.3 Network Interconnect",
            "requirement": "200 Gbps HDR InfiniBand or 100 GbE equivalent",
            "submitted_value": entities.get("interconnect_raw", "Not specified"),
            "ai_status": ic_status,
            "red_flag": ic_rf,
            "severity": ic_sev,
            "page_reference": f"Page {entities.get('interconnect_page', 1)}, Architecture Sheet",
            "bucket": "TECH",
        }
    )

    w_status = entities.get("warranty_status", "PARTIAL")
    w_rf = None
    w_sev = "NONE"
    if w_status == "NON-COMPLIANT":
        w_rf = "Warranty deviation: Does not meet mandatory 5-Year 24x7 onsite comprehensive SLA."
        w_sev = "HIGH"
    elif w_status == "PARTIAL":
        w_rf = "Warranty structure differs slightly from full 5-Year comprehensive onsite SLA."
        w_sev = "LOW"

    clauses.append(
        {
            "clause_name": "4.4 Warranty & SLA Support",
            "requirement": "5 Years Onsite Comprehensive 24x7 SLA",
            "submitted_value": entities.get("warranty_raw", "Not specified"),
            "ai_status": w_status,
            "red_flag": w_rf,
            "severity": w_sev,
            "page_reference": f"Page {entities.get('warranty_page', 1)}, OEM MAF / SLA",
            "bucket": "TECH",
        }
    )

    # --- STATUTORY CLAUSES ---
    mii = entities.get("mii_percent")
    mii_signed = entities.get("mii_signed", True)
    if mii is not None and mii >= min_mii and mii_signed:
        status, rf, sev = "COMPLIANT", None, "NONE"
        mii_summary = f"Class-I ({mii:.0f}%)"
    elif mii is not None and mii >= min_mii and not mii_signed:
        status = "NON-COMPLIANT"
        rf = f"Unsigned MII Declaration: {mii:.0f}% claimed but mandatory CA / Cost Auditor digital signature is missing."
        sev = "MEDIUM"
        mii_summary = f"Class-I ({mii:.0f}% Unsigned)"
    else:
        status = "NON-COMPLIANT"
        rf = f"Make in India Violation: Quoted local content is {f'{mii:.0f}%' if mii is not None else 'missing'} (Class-II / below {min_mii:.0f}% Class-I threshold)."
        sev = "HIGH"
        mii_summary = f"Class-II ({mii:.0f}% Excluded)" if mii is not None else "Not Declared"

    clauses.append(
        {
            "clause_name": "5.1 Make in India (PPP-MII)",
            "requirement": f"Min {min_mii:.0f}% Local Content (Class-I, CA Signed)",
            "submitted_value": entities.get("mii_raw", "Not declared"),
            "ai_status": status,
            "red_flag": rf,
            "severity": sev,
            "page_reference": f"Page {entities.get('mii_page', 1)}, Annexure-III (MII)",
            "bucket": "STAT",
        }
    )

    iso_dt: Optional[datetime] = entities.get("iso_valid_till")
    if iso_dt is not None and iso_dt >= today:
        status, rf, sev = "COMPLIANT", None, "NONE"
        iso_sub = f"ISO 9001:2015 valid till {iso_dt.strftime('%d-%b-%Y')}"
    elif iso_dt is not None and iso_dt < today:
        status = "NON-COMPLIANT"
        rf = f"Critical Red Flag: Submitted ISO 9001:2015 certificate expired on {iso_dt.strftime('%d-%b-%Y')}. Invalid credential."
        sev = "CRITICAL"
        iso_sub = f"EXPIRED on {iso_dt.strftime('%d-%b-%Y')}"
    else:
        status = "PARTIAL"
        rf = "ISO 9001:2015 expiry date could not be verified automatically — manual check needed."
        sev = "MEDIUM"
        iso_sub = entities.get("iso_raw", "Not verified")

    clauses.append(
        {
            "clause_name": "5.2 ISO 9001:2015 Validity",
            "requirement": "Valid unexpired ISO 9001:2015 quality certificate",
            "submitted_value": iso_sub,
            "ai_status": status,
            "red_flag": rf,
            "severity": sev,
            "page_reference": f"Page {entities.get('iso_page', 1)}, ISO Certificate",
            "bucket": "STAT",
        }
    )

    if entities.get("non_blacklist_ok"):
        status, rf, sev = "COMPLIANT", None, "NONE"
        nb_sub = "Notarized Non-Blacklisting Affidavit Attached"
    else:
        status = "PARTIAL"
        rf = "Non-blacklisting affidavit not detected clearly — verify stamp paper declaration."
        sev = "MEDIUM"
        nb_sub = "Not clearly detected"

    clauses.append(
        {
            "clause_name": "5.3 Non-Blacklisting Affidavit",
            "requirement": "Not blacklisted by any Govt/PSU entity",
            "submitted_value": nb_sub,
            "ai_status": status,
            "red_flag": rf,
            "severity": sev,
            "page_reference": f"Page {entities.get('nb_page', 1)}, Affidavit",
            "bucket": "STAT",
        }
    )

    fin_vals = [_status_points(c["ai_status"]) for c in clauses if c["bucket"] == "FIN"]
    tech_vals = [_status_points(c["ai_status"]) for c in clauses if c["bucket"] == "TECH"]
    stat_vals = [_status_points(c["ai_status"]) for c in clauses if c["bucket"] == "STAT"]

    fin_score = round(sum(fin_vals) / len(fin_vals), 1)
    tech_score = round(sum(tech_vals) / len(tech_vals), 1)
    stat_score = round(sum(stat_vals) / len(stat_vals), 1)
    overall_score = round(fin_score * 0.35 + tech_score * 0.35 + stat_score * 0.30, 1)

    has_critical = any(c["severity"] == "CRITICAL" for c in clauses)
    has_high = sum(1 for c in clauses if c["severity"] == "HIGH")

    if has_critical or overall_score < 60.0 or has_high >= 2:
        qualification = "DISQUALIFIED"
    elif overall_score >= 85.0 and not any(c["ai_status"] == "NON-COMPLIANT" for c in clauses):
        qualification = "QUALIFIED"
    else:
        qualification = "CONDITIONAL"

    return {
        "overall_ai_score": overall_score,
        "fin_score": fin_score,
        "tech_score": tech_score,
        "stat_score": stat_score,
        "qualification_status": qualification,
        "mii_summary": mii_summary,
        "emd_summary": emd_summary,
        "turnover_summary": f"₹ {t_val:.2f} Cr avg" if t_val is not None else "Not detected",
        "turnover_note": t_summary,
        "clauses": clauses,
    }


async def generate_sahayak_answer(
    question: str,
    context_hits: List[Dict[str, str]],
    bids_snapshot: List[Dict[str, Any]],
    chromadb_active: bool = False,
) -> Dict[str, Any]:
    """
    Hybrid RAG Assistant:
    - Uses Gemini API if GEMINI_API_KEY is configured in .env
    - Otherwise uses deterministic grounded RAG synthesis over ChromaDB hits & live SQLite bid records.
    """
    sources = [h["source"] for h in context_hits]

    bid_lines = []
    for b in bids_snapshot:
        risk_str = "; ".join(r["text"] for r in b.get("risks", [])[:3]) or "No red flags"
        bid_lines.append(
            f"- {b['vendor_name']} ({b['bid_ref_no']}): Score {b['overall_ai_score']}%, "
            f"Status {b['qualification_status']}, Turnover {b['turnover_summary']}, "
            f"MII {b['mii_summary']}, EMD {b['emd_summary']}. Risks: {risk_str}"
        )
    rag_context = "\n".join(f"[{h['source']}] {h['text']}" for h in context_hits)

    if GEMINI_API_KEY:
        prompt = (
            "You are GeM AI Sahayak, an expert Indian Government Procurement compliance assistant "
            "helping officers verify bids under GFR 2017, PPP-MII 2020, and GeM GTC 2024. "
            "Answer concisely in clear Hinglish/English using ONLY the verified facts below.\n\n"
            f"LIVE BID DATABASE:\n{chr(10).join(bid_lines)}\n\n"
            f"RETRIEVED RAG CONTEXT:\n{rag_context}\n\n"
            f"OFFICER QUESTION: {question}"
        )
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    url,
                    json={"contents": [{"parts": [{"text": prompt}]}]},
                )
                if resp.status_code == 200:
                    data = resp.json()
                    text = data["candidates"][0]["content"]["parts"][0]["text"]
                    return {"answer": text, "engine": f"Gemini LLM ({GEMINI_MODEL}) + ChromaDB RAG", "sources": sources}
        except Exception:
            pass

    q = question.lower()
    matched_bids = [
        b
        for b in bids_snapshot
        if any(tok in b["vendor_name"].lower() for tok in q.split() if len(tok) > 3)
    ]

    if matched_bids:
        parts = []
        for b in matched_bids[:2]:
            risk_list = [r["text"] for r in b.get("risks", [])]
            risk_msg = " | ".join(risk_list) if risk_list else "Koi critical red flag nahi mila — sab mandatory criteria pass hain."
            parts.append(
                f"{b['vendor_name']} ({b['bid_ref_no']}) — Status: {b['qualification_status']} "
                f"(AI Score: {b['overall_ai_score']}%). "
                f"Turnover: {b['turnover_summary']}, MII: {b['mii_summary']}, EMD: {b['emd_summary']}. "
                f"Key Findings: {risk_msg}"
            )
        answer = "\n\n".join(parts)
    elif any(k in q for k in ("disqualif", "reject", "red flag", "expired", "fraud")):
        bad = [b for b in bids_snapshot if b["qualification_status"] == "DISQUALIFIED"]
        if bad:
            lines = [
                f"• {b['vendor_name']} ({b['overall_ai_score']}%): " + "; ".join(r["text"] for r in b["risks"][:3])
                for b in bad
            ]
            answer = "Disqualified / High-Risk Bidders (Live DB se):\n" + "\n".join(lines)
        else:
            answer = "Abhi is tender mein koi bhi bidder disqualified nahi hai."
    elif any(k in q for k in ("qualified", "best", "top", "winner", "pass", "l1")):
        good = sorted(
            [b for b in bids_snapshot if b["qualification_status"] == "QUALIFIED"],
            key=lambda x: x["overall_ai_score"],
            reverse=True,
        )
        if good:
            lines = [
                f"• {b['vendor_name']} — {b['overall_ai_score']}% ({b['mii_summary']}, {b['turnover_summary']})"
                for b in good
            ]
            answer = "Qualified Bidders (GFR 2017 & Technical criteria pass):\n" + "\n".join(lines)
        else:
            answer = "Abhi koi bhi bidder fully QUALIFIED category mein nahi hai."
    elif any(k in q for k in ("gfr", "149", "144", "153", "mii", "msme", "rule", "cvc", "iso")):
        if context_hits:
            answer = "Retrieved Government Procurement Guidelines:\n" + "\n".join(
                f"• [{h['source']}] {h['text']}" for h in context_hits[:3]
            )
        else:
            answer = "GFR 2017 Rules 144 & 149 GeM procurement, PPP-MII 2020 (Class-I >= 50%), aur MSME EMD exemption check kiye jaate hain."
    elif any(k in q for k in ("compare", "summary", "status", "total", "kitne", "all")):
        summary = [
            f"• {b['vendor_name']}: {b['overall_ai_score']}% — {b['qualification_status']}"
            for b in bids_snapshot
        ]
        answer = f"Is tender mein total {len(bids_snapshot)} bids evaluated hain:\n" + "\n".join(summary)
    else:
        if context_hits:
            answer = (
                "Relevant context mila hai:\n"
                + "\n".join(f"• [{h['source']}] {h['text'][:240]}" for h in context_hits[:2])
                + "\n\nAap kisi vendor ka naam, 'qualified bidders', 'disqualified red flags', ya 'GFR 149 / PPP-MII rule' pooch sakte hain."
            )
        else:
            answer = "Main GeM AI Sahayak hoon (Live SQLite + ChromaDB RAG). Aap kisi vendor, red flag, ISO expiry, ya GFR 2017 rule ke baare mein pooch sakte hain."

    return {
        "answer": answer,
        "engine": (
            "ChromaDB Vector RAG + Rule Knowledge Base (Offline Ready)"
            if chromadb_active
            else "Keyword RAG + GFR Rule Knowledge Base (Offline Ready)"
        ),
        "sources": sources,
    }
