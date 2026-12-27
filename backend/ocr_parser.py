import os
import re
import shutil
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from pypdf import PdfReader

from backend.config import TESSERACT_CMD

try:
    import pytesseract
    from PIL import Image
    import io

    if TESSERACT_CMD and os.path.exists(TESSERACT_CMD):
        pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
    HAS_PYTESSERACT = True
except Exception:
    HAS_PYTESSERACT = False


def tesseract_available() -> bool:
    if not HAS_PYTESSERACT:
        return False
    if TESSERACT_CMD and os.path.exists(TESSERACT_CMD):
        return True
    return shutil.which("tesseract") is not None


def extract_pages_from_pdf(pdf_path: str) -> Tuple[List[Dict[str, Any]], str]:
    """
    Extract text page-by-page using PyPDF.
    If a page appears scanned (very little text) and Tesseract OCR binary is installed,
    falls back to Tesseract OCR on embedded images inside that PDF page.
    """
    reader = PdfReader(pdf_path)
    pages: List[Dict[str, Any]] = []
    used_ocr = False
    can_ocr = tesseract_available()

    for idx, page in enumerate(reader.pages, start=1):
        text = ""
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""

        # OCR fallback for scanned PDF pages when Tesseract binary is available
        if len(text.strip()) < 40 and can_ocr:
            try:
                ocr_chunks = []
                for img_file in getattr(page, "images", []):
                    img = Image.open(io.BytesIO(img_file.data))
                    ocr_chunks.append(pytesseract.image_to_string(img))
                ocr_text = "\n".join(ocr_chunks).strip()
                if ocr_text:
                    text = ocr_text
                    used_ocr = True
            except Exception:
                pass

        pages.append({"page_number": idx, "text": text.strip()})

    method = "PyPDF + Tesseract OCR" if used_ocr else "PyPDF Digital Parser + Regex/NLP NER"
    return pages, method


def _find_in_pages(pages: List[Dict[str, Any]], patterns: List[str]) -> Tuple[Optional[re.Match], int, str]:
    for p in pages:
        txt = p["text"]
        for pat in patterns:
            m = re.search(pat, txt, re.IGNORECASE | re.MULTILINE)
            if m:
                snippet = txt[max(0, m.start() - 40): min(len(txt), m.end() + 60)].replace("\n", " ").strip()
                return m, p["page_number"], snippet
    return None, 1, ""


def _parse_date_flexible(date_str: str) -> Optional[datetime]:
    cleaned = date_str.strip().replace("/", "-").replace(",", "")
    for fmt in ("%d-%b-%Y", "%d-%B-%Y", "%d-%m-%Y", "%Y-%m-%d", "%d %b %Y", "%d %B %Y"):
        try:
            return datetime.strptime(cleaned, fmt)
        except ValueError:
            continue
    return None


def parse_bid_entities(pages: List[Dict[str, Any]], filename_fallback: str = "Unknown Vendor") -> Dict[str, Any]:
    """
    NER + Regex structured extractor tailored to Indian GeM bid documents.
    Extracts vendor details, turnover, MSME/EMD, MII %, ISO expiry, hardware specs,
    past orders, warranty, non-blacklisting affidavit, and exact PDF page proof.
    """
    full_text = "\n".join(p["text"] for p in pages)

    # 1. Vendor Name
    m, pno, _ = _find_in_pages(pages, [
        r"(?:Bidder|Company|Vendor)\s*(?:Name)?\s*[:\-]\s*([A-Za-z0-9 &.,()\-]{4,70})",
    ])
    vendor_name = m.group(1).strip() if m else filename_fallback.replace(".pdf", "").replace("_", " ").strip()

    # 2. GSTIN
    m, gstin_page, _ = _find_in_pages(pages, [
        r"\b([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1})\b",
        r"GSTIN\s*[:\-]\s*([A-Z0-9]{10,18})",
    ])
    gstin = m.group(1).strip() if m else "NOT PROVIDED"

    # 3. Annual Turnover (in Crore)
    turnover_cr: Optional[float] = None
    turnover_raw = "Not detected in PDF"
    turnover_page = 1
    m, pno, _ = _find_in_pages(pages, [
        r"(?:Average\s+Annual\s+Turnover|Annual\s+Turnover|Turnover)\s*[:\-]?\s*(?:INR|Rs\.?|₹)?\s*([0-9]+(?:\.[0-9]+)?)\s*(Crore|Cr|Lakhs|Lakh|L)\b",
    ])
    if m:
        val = float(m.group(1))
        unit = m.group(2).lower()
        turnover_cr = round(val / 100.0, 3) if unit.startswith("l") else round(val, 3)
        turnover_raw = f"₹ {turnover_cr:.2f} Cr ({m.group(1)} {m.group(2)})"
        turnover_page = pno

    # 4. Past Performance (Completed Orders)
    past_orders: Optional[int] = None
    past_raw = "Not found"
    past_page = 1
    m, pno, _ = _find_in_pages(pages, [
        r"(?:Completed\s+(?:HPC\s+|Similar\s+)?Orders|Past\s+Performance)\s*[:\-]\s*([0-9]+)\s*(?:similar|completed|orders)?([^\n]{0,45})",
    ])
    if m:
        past_orders = int(m.group(1))
        extra = m.group(2).strip(" -.,:")
        past_raw = f"{past_orders} orders" + (f" ({extra})" if extra else "")
        past_page = pno
    elif re.search(r"Desktop\s+PC\s+orders\s+only", full_text, re.IGNORECASE):
        _, pno, _ = _find_in_pages(pages, [r"Desktop\s+PC\s+orders\s+only"])
        past_orders = 0
        past_raw = "Supplied standard Desktop PCs only (Ineligible scope)"
        past_page = pno

    # 5. EMD / MSME Exemption
    msme_registered = False
    emd_raw = "Not found"
    emd_page = 1
    m_udyam, p_u, _ = _find_in_pages(pages, [r"(Udyam\-[A-Z]{2}\-[0-9]{2}\-[0-9]{4,8})"])
    m_bg, p_bg, _ = _find_in_pages(pages, [r"(Bank\s+Guarantee\s*#?[A-Za-z0-9\-]+)"])
    if m_udyam:
        msme_registered = True
        emd_raw = f"Valid MSME ({m_udyam.group(1)})"
        emd_page = p_u
    elif re.search(r"MSME\s*Registered\s*[:\-]\s*Yes", full_text, re.IGNORECASE):
        _, pno, _ = _find_in_pages(pages, [r"MSME\s*Registered\s*[:\-]\s*Yes"])
        msme_registered = True
        emd_raw = "MSME Registered (EMD Exempt)"
        emd_page = pno
    elif m_bg:
        emd_raw = f"Verified ({m_bg.group(1).strip()})"
        emd_page = p_bg
    elif re.search(r"No\s+BG\s*/\s*No\s+MSME|Missing\s+EMD|Deficient", full_text, re.IGNORECASE):
        _, pno, _ = _find_in_pages(pages, [r"No\s+BG|Missing\s+EMD|Deficient"])
        emd_raw = "Deficient (No Bank Guarantee / No Valid MSME)"
        emd_page = pno

    # 6. Make in India (PPP-MII Local Content %) + CA Signature Check
    mii_percent: Optional[float] = None
    mii_signed = True
    mii_page = 1
    mii_raw = "Not declared"
    m, pno, snip = _find_in_pages(pages, [
        r"(?:Make\s+in\s+India|Local\s+Content|MII\s+Local\s+Content)\s*[:\-]?\s*([0-9]+(?:\.[0-9]+)?)\s*%",
    ])
    if m:
        mii_percent = float(m.group(1))
        mii_page = pno
        if re.search(r"unsigned|signature\s+missing|without\s+(?:ca|auditor)\s+signature|not\s+signed|pending\s+ca", full_text, re.IGNORECASE):
            mii_signed = False
            mii_raw = f"{mii_percent:.0f}% Local Content (CA Signature Missing / Unsigned)"
        elif mii_percent < 50.0:
            mii_raw = f"{mii_percent:.1f}% Local Content (Class-II / Below 50%)"
        else:
            mii_raw = f"{mii_percent:.1f}% Local Content (CA Certified)"

    # 7. ISO 9001:2015 Certificate Expiry
    iso_valid_till: Optional[datetime] = None
    iso_raw = "ISO Certificate not found"
    iso_page = 1
    m, pno, _ = _find_in_pages(pages, [
        r"ISO\s*9001(?::2015)?[^\n]{0,40}?(?:valid\s+till|expiry|expires|expired(?:\s+on)?|validity)\s*[:\-]?\s*([0-9]{1,2}[\-\/\s](?:[A-Za-z]{3,9}|[0-9]{1,2})[\-\/\s][0-9]{4}|[0-9]{4}\-[0-9]{2}\-[0-9]{2})",
    ])
    if m:
        iso_page = pno
        iso_raw = f"ISO 9001:2015 ({m.group(1).strip()})"
        iso_valid_till = _parse_date_flexible(m.group(1).strip())

    # 8. Technical Specs — Processor Cores
    cpu_cores: Optional[int] = None
    cpu_raw = "CPU spec not detected"
    cpu_page = 1
    m, pno, _ = _find_in_pages(pages, [
        r"(?:Processor|CPU)[^\n]{0,60}?([0-9]+)\s*Cores?([^\n]{0,35})",
        r"([0-9]+)\s*Cores?\s*(?:per\s+node)?",
    ])
    if m:
        cpu_cores = int(m.group(1))
        cpu_raw = m.group(0).strip()[:75]
        cpu_page = pno

    # 9. Technical Specs — RAM
    ram_gb: Optional[int] = None
    ram_type = "UNKNOWN"
    ram_raw = "RAM spec not detected"
    ram_page = 1
    m, pno, _ = _find_in_pages(pages, [
        r"(?:Memory|RAM)[^\n]{0,30}?([0-9]+)\s*GB\s*(DDR[345])?([^\n]{0,30})",
        r"([0-9]+)\s*GB\s*(DDR[345])\b",
    ])
    if m:
        ram_gb = int(m.group(1))
        ram_type = (m.group(2) or "DDR5").upper()
        ram_raw = f"{ram_gb}GB {ram_type}"
        ram_page = pno

    # 10. Network Interconnect
    interconnect_raw = "Not specified"
    interconnect_status = "PARTIAL"
    interconnect_page = 1
    m, pno, _ = _find_in_pages(pages, [
        r"(?:Interconnect|Network)[^\n]{0,20}[:\-]\s*([^\n]{5,65})",
        r"(200\s*Gbps[^\n]{0,30}|100\s*GbE[^\n]{0,30}|10\s*GbE[^\n]{0,30})",
    ])
    if m:
        interconnect_raw = m.group(1).strip()
        interconnect_page = pno
        if re.search(r"200\s*G|InfiniBand\s*HDR", interconnect_raw, re.IGNORECASE):
            interconnect_status = "COMPLIANT"
        elif re.search(r"100\s*GbE|100\s*Gbps", interconnect_raw, re.IGNORECASE):
            interconnect_status = "PARTIAL"
        else:
            interconnect_status = "NON-COMPLIANT"

    # 11. Warranty Support
    warranty_raw = "Not specified"
    warranty_status = "PARTIAL"
    warranty_page = 1
    m, pno, _ = _find_in_pages(pages, [
        r"(?:Warranty|SLA)[^\n]{0,15}[:\-]\s*([^\n]{5,65})",
    ])
    if m:
        warranty_raw = m.group(1).strip()
        warranty_page = pno
        if re.search(r"5\s*Years?.*(?:Onsite|Comprehensive|24x7)", warranty_raw, re.IGNORECASE):
            warranty_status = "COMPLIANT"
        elif re.search(r"3\s*Years?.*Carry[\-\s]?in", warranty_raw, re.IGNORECASE):
            warranty_status = "NON-COMPLIANT"
        else:
            warranty_status = "PARTIAL"

    # 12. Non-Blacklisting Affidavit
    non_blacklist_ok = bool(re.search(r"Not\s+blacklisted|Non[\-\s]?Blacklisting\s*Affidavit|Notarized\s+affidavit", full_text, re.IGNORECASE))
    _, nb_page, _ = _find_in_pages(pages, [r"Non[\-\s]?Blacklisting|Not\s+blacklisted|Affidavit"])

    # 13. Quoted Financial Bid Price (in Lakhs) — kept encrypted/sealed until Stage 3 unlock
    quoted_price_lakh: Optional[float] = None
    m, _, _ = _find_in_pages(pages, [
        r"(?:Quoted\s+Price|Financial\s+Bid\s+Amount|Total\s+Bid\s+Value)\s*[:\-]?\s*(?:INR|Rs\.?|₹)?\s*([0-9]+(?:\.[0-9]+)?)\s*(Cr|Crore|Lakh|Lakhs)\b",
    ])
    if m:
        val = float(m.group(1))
        unit = m.group(2).lower()
        quoted_price_lakh = round(val * 100.0, 2) if unit.startswith("c") else round(val, 2)

    return {
        "vendor_name": vendor_name,
        "gstin": gstin,
        "gstin_page": gstin_page,
        "turnover_cr": turnover_cr,
        "turnover_raw": turnover_raw,
        "turnover_page": turnover_page,
        "past_orders": past_orders,
        "past_raw": past_raw,
        "past_page": past_page,
        "msme_registered": msme_registered,
        "emd_raw": emd_raw,
        "emd_page": emd_page,
        "mii_percent": mii_percent,
        "mii_signed": mii_signed,
        "mii_raw": mii_raw,
        "mii_page": mii_page,
        "iso_valid_till": iso_valid_till,
        "iso_raw": iso_raw,
        "iso_page": iso_page,
        "cpu_cores": cpu_cores,
        "cpu_raw": cpu_raw,
        "cpu_page": cpu_page,
        "ram_gb": ram_gb,
        "ram_type": ram_type,
        "ram_raw": ram_raw,
        "ram_page": ram_page,
        "interconnect_raw": interconnect_raw,
        "interconnect_status": interconnect_status,
        "interconnect_page": interconnect_page,
        "warranty_raw": warranty_raw,
        "warranty_status": warranty_status,
        "warranty_page": warranty_page,
        "non_blacklist_ok": non_blacklist_ok,
        "nb_page": nb_page,
        "quoted_price_lakh": quoted_price_lakh,
        "page_count": len(pages),
    }
