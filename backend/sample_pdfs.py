from pathlib import Path
from typing import List, Tuple

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from backend.config import SAMPLE_PDF_DIR


def _write_multipage_pdf(path: Path, title: str, pages_lines: List[List[str]]) -> Path:
    c = canvas.Canvas(str(path), pagesize=A4)
    width, height = A4
    for p_idx, lines in enumerate(pages_lines, start=1):
        c.setFont("Helvetica-Bold", 14)
        c.setFillColorRGB(0.04, 0.23, 0.36)
        c.drawString(48, height - 52, title)
        c.setStrokeColorRGB(0.95, 0.44, 0.13)
        c.setLineWidth(2)
        c.line(48, height - 60, width - 48, height - 60)

        c.setFillColorRGB(0.1, 0.15, 0.2)
        y = height - 92
        for line in lines:
            if line.startswith("##"):
                c.setFont("Helvetica-Bold", 11)
                c.drawString(48, y, line.replace("##", "").strip())
                y -= 20
            else:
                c.setFont("Helvetica", 10)
                c.drawString(54, y, line)
                y -= 17
        c.setFont("Helvetica", 8)
        c.setFillColorRGB(0.45, 0.5, 0.55)
        c.drawString(48, 30, f"GeM Sample Procurement Document | Page {p_idx} of {len(pages_lines)}")
        c.showPage()
    c.save()
    return path


def ensure_sample_pdfs() -> List[Tuple[str, Path]]:
    """
    Generate 1 Tender NIT PDF + 4 realistic multi-page vendor bid PDFs
    so the platform parses genuine PDF files with real page proofs.
    """
    nit_path = SAMPLE_PDF_DIR / "NIT_GEM_2026_B_598214.pdf"
    if not nit_path.exists():
        _write_multipage_pdf(
            nit_path,
            "GeM Notice Inviting Tender — GEM/2026/B/598214",
            [
                [
                    "## Section 1: Tender Overview",
                    "Bid Number: GEM/2026/B/598214",
                    "Title: High-Performance AI/HPC Rack Server Cluster (12 Nodes)",
                    "Department: Department of Electronics & IT (MeitY)",
                    "Estimated Tender Value: Rs. 2.45 Crore",
                    "Rule Reference: GFR 2017 Rules 144 & 149, GeM GTC 2024",
                ],
                [
                    "## Section 2: Mandatory Eligibility & Technical Criteria",
                    "Minimum Annual Turnover: Rs. 1.50 Crore average over last 3 FYs",
                    "Past Performance: Minimum 3 completed similar HPC cluster orders",
                    "EMD Requirement: Rs. 4.90 Lakh or valid Udyam MSME Registration",
                    "Make in India (PPP-MII): Minimum 50% Local Content (Class-I, CA Signed)",
                    "Processor: Minimum 64 Cores per node, 2.8 GHz Base",
                    "Memory (RAM): Minimum 512GB DDR5 ECC Registered",
                    "Interconnect: 200 Gbps HDR InfiniBand or 100 GbE equivalent",
                    "Warranty: 5 Years Onsite Comprehensive 24x7 SLA",
                    "ISO 9001:2015: Valid unexpired quality management certificate",
                ],
            ],
        )

    vendor_specs = [
        (
            "TechNova_Systems_Bid.pdf",
            "Vendor Technical Bid Packet — TechNova Systems India Ltd.",
            [
                [
                    "## Page 1: Bidder Profile & EMD Declaration",
                    "Bidder Name: TechNova Systems India Ltd.",
                    "Bid Reference: GEM/2026/B/598214-B01",
                    "GSTIN: 27AABCT1234F1Z5",
                    "MSME Registered: Yes",
                    "EMD Exemption Certificate: Udyam-MH-02-0091234",
                    "Quoted Price: 2.18 Cr",
                ],
                [
                    "## Page 2: Financial & Statutory Compliance",
                    "Average Annual Turnover: 3.42 Crore (FY 2023-26, CA UDIN #2408912A)",
                    "Completed Orders: 5 similar HPC cluster installations (DRDO / ISRO)",
                    "Make in India Local Content: 64.2% (CA Certified with digital signature)",
                    "ISO 9001:2015 valid till 15-Nov-2027 (TUV Rheinland)",
                    "Non-Blacklisting Affidavit: Not blacklisted by any Govt or PSU entity (Notarized)",
                ],
                [
                    "## Page 3: Technical Specifications Sheet",
                    "Processor: AMD EPYC 9554 64 Cores per node, 3.10GHz Base",
                    "Memory (RAM): 512GB DDR5 ECC Registered (Micron)",
                    "Interconnect: 100 GbE Mellanox CX6 Dual Port",
                    "Warranty: 5 Years Onsite Comprehensive 24x7 OEM Back-to-Back SLA",
                ],
            ],
        ),
        (
            "Bharat_Infotech_Bid.pdf",
            "Vendor Technical Bid Packet — Bharat Infotech Solutions Pvt Ltd",
            [
                [
                    "## Page 1: Bidder Profile & EMD Declaration",
                    "Bidder Name: Bharat Infotech Solutions Pvt Ltd",
                    "Bid Reference: GEM/2026/B/598214-B02",
                    "GSTIN: 07BBBCD5678G1Z9",
                    "MSME Registered: Yes",
                    "EMD Exemption Certificate: Udyam-DL-01-4412890",
                    "Quoted Price: 2.29 Cr",
                ],
                [
                    "## Page 2: Financial & Statutory Compliance",
                    "Average Annual Turnover: 1.58 Crore (Balance Sheet Audited)",
                    "Completed Orders: 2 completed HPC orders and 1 ongoing order",
                    "Make in India Local Content: 52% (Unsigned declaration - CA signature missing)",
                    "ISO 9001:2015 valid till 20-Mar-2027 (BSI India)",
                    "Non-Blacklisting Affidavit: Not blacklisted - self-declaration attached",
                ],
                [
                    "## Page 3: Technical Specifications Sheet",
                    "Processor: Intel Xeon Platinum 8468 96 Cores per node, 2.8GHz Base",
                    "Memory (RAM): 512GB DDR5 ECC Registered",
                    "Interconnect: 200 Gbps HDR InfiniBand Switch (NVIDIA Quantum)",
                    "Warranty: 3 Years Comprehensive + 2 Years AMC",
                ],
            ],
        ),
        (
            "Zenith_Cyber_Bid.pdf",
            "Vendor Technical Bid Packet — Zenith Cyber Solutions Corp",
            [
                [
                    "## Page 1: Bidder Profile & EMD Status",
                    "Bidder Name: Zenith Cyber Solutions Corp",
                    "Bid Reference: GEM/2026/B/598214-B03",
                    "GSTIN: 29ZZZCZ9988H1Z1",
                    "MSME Registered: No",
                    "EMD Status: Deficient - No BG / No MSME certificate submitted",
                    "Quoted Price: 1.98 Cr",
                ],
                [
                    "## Page 2: Financial & Statutory Compliance",
                    "Average Annual Turnover: 82.5 Lakhs (FY 2023-26 Audited)",
                    "Past Performance: Desktop PC orders only (No HPC cluster supplied)",
                    "Make in India Local Content: 28% (Class-II Foreign Import)",
                    "ISO 9001:2015 expired on 14-Jan-2026",
                    "Non-Blacklisting Affidavit: Not blacklisted affidavit attached",
                ],
                [
                    "## Page 3: Technical Specifications Sheet",
                    "Processor: Intel Xeon Silver 32 Cores per node, 2.1GHz",
                    "Memory (RAM): 256GB DDR4 Non-ECC",
                    "Interconnect: 10 GbE Standard NIC",
                    "Warranty: 3 Years Standard Carry-in Warranty",
                ],
            ],
        ),
        (
            "Apex_Infra_Bid.pdf",
            "Vendor Technical Bid Packet — Apex Infra Solutions Ltd.",
            [
                [
                    "## Page 1: Bidder Profile & Bank Guarantee",
                    "Bidder Name: Apex Infra Solutions Ltd.",
                    "Bid Reference: GEM/2026/B/598214-B04",
                    "GSTIN: 23AAACA4321K1Z4",
                    "MSME Registered: No",
                    "Bid Security: Bank Guarantee #BG-991 SBI Verified Rs 4.90 Lakh",
                    "Quoted Price: 2.34 Cr",
                ],
                [
                    "## Page 2: Financial & Statutory Compliance",
                    "Average Annual Turnover: 4.10 Crore (Audited CA Certificate)",
                    "Completed Orders: 4 similar HPC cluster installations (IITs)",
                    "Make in India Local Content: 71.0% (CA Certified with UDIN)",
                    "ISO 9001:2015 valid till 30-Aug-2028 (DNV GL)",
                    "Non-Blacklisting Affidavit: Not blacklisted notarized on judicial stamp paper",
                ],
                [
                    "## Page 3: Technical Specifications Sheet",
                    "Processor: AMD EPYC 9554 64 Cores per node, 3.10GHz Base",
                    "Memory (RAM): 512GB DDR5 ECC Registered",
                    "Interconnect: 200 Gbps InfiniBand Mellanox HDR",
                    "Warranty: 5 Years Onsite Comprehensive 24x7 SLA (4hr response)",
                ],
            ],
        ),
    ]

    created: List[Tuple[str, Path]] = []
    for filename, title, pages in vendor_specs:
        fpath = SAMPLE_PDF_DIR / filename
        if not fpath.exists():
            _write_multipage_pdf(fpath, title, pages)
        created.append((filename, fpath))

    return created
