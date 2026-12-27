# Viva & Presentation Q&A Guide (Group No. 10 — OIST)
**Project:** *Integrated Bid Compliance Verification Platform for GeM Procurement Officers*

Ye guide isliye banayi hai taaki presentation mein sir ke **kisi bhi sawal** par ("kaunsa tool use kiya", "kyu kiya", "kaunsa AI use kiya", "kaise kaam karta hai") aap **100% confident** aur honest answer de sako!

---

## 1. "Tumhara project exactly kya problem solve karta hai?"
**Short Answer:**
> GeM portal par har tender mein multiple vendors 50–200+ pages ke PDF submit karte hain. Procurement officers ko manually har page padhkar GFR 2017 turnover, Make in India (%), MSME exemption, technical specs, aur ISO expiry check karni padti hai — jisme **2–4 weeks** lag jaate hain.  
> Hamara platform PDF upload hote hi seconds mein data extract karta hai, 10 mandatory rules check karta hai, red flags (jaise expired ISO, missing CA signature, low turnover) highlight karta hai **exact page number proof ke saath**, aur downloadable **TEC Audit Report PDF** bana deta hai.

---

## 2. "Frontend mein kya use kiya aur kyu?"
- **HTML5 + Tailwind CSS + JavaScript + Chart.js**
- **Kyu?**
  - **Tailwind CSS:** Fast, clean, responsive government portal UI (GeM navy/orange/tricolor theme).
  - **Vanilla JavaScript:** Lightweight hai, bina heavy build tools (`node_modules`) ke seedha fast load hota hai aur easily explainable hai.
  - **Chart.js:** Bidders ke AI scores ka visual comparison bar chart dikhane ke liye.

---

## 3. "Backend mein kya use kiya aur kyu? (Node.js/Django kyu nahi?)"
- **Python 3.10+ with FastAPI (and Uvicorn server)**
- **Kyu FastAPI?**
  - Python **AI, NLP, OCR, aur ChromaDB** ke liye best ecosystem deta hai (Node.js mein ye libraries limited hain).
  - Django ke comparison mein FastAPI bahut lightweight, fast, aur modern hai.
  - FastAPI automatic **Swagger UI API docs (`/docs`)** bana deta hai — viva mein sir ko `/docs` kholkar live API test karke dikha sakte ho!
  - **Pydantic** se request/response data automatically validate hota hai.

---

## 4. "Database kaunsa use kiya aur kyu?"
- **SQLite** (relational DB) + **ChromaDB** (vector DB for text search/RAG)
- **Kyu SQLite?**
  - Zero-setup single-file database (`data/gem_compliance.db`) — kisi external server install ki zaroorat nahi, laptop pe turant chalta hai.
  - Hamare **PPT Slide 8 ke exact 5 ER tables** implemented hain:
    1. `BUYER_OFFICER`
    2. `TENDER`
    3. `VENDOR`
    4. `BID_SUBMISSION`
    5. `COMPLIANCE_RESULT`
    *(Plus `AUDIT_LOG` table officer actions track karne ke liye.)*
  - Production mein isse bina logic badle **PostgreSQL** mein migrate kiya ja sakta hai.
- **Kyu ChromaDB?**
  - Normal SQL database exact keyword match karta hai (`LIKE`). **ChromaDB** text ko vectors/embeddings mein store karta hai taaki **semantic / RAG search** ho sake — officer jab chatbot (*GeM AI Sahayak*) se sawal pooche to relevant GFR rule aur bid PDF page retrieve ho sake.

---

## 5. "Kaunsa AI / ML / OCR use kiya hai? (Sabse important honest answer!)"
Sir ko kabhi fake claim mat karna — ye **honest, strong, technical** answer do:

> Hamara system **Hybrid Architecture** use karta hai:
> 1. **Document Parsing Layer (`PyPDF` + `Tesseract OCR` fallback):**  
>    Digital PDFs se `PyPDF` directly page-by-page text nikaalta hai (100% accurate aur fast). Agar koi scanned image PDF ho aur Tesseract installed ho, to `pytesseract` OCR fallback image se text nikaalta hai.
> 2. **Entity Extraction (NLP / Regex NER):**  
>    Extracted text se structured fields nikaalta hai — Turnover (Cr/Lakhs convert karke), GSTIN, Udyam MSME ID, Make in India %, unsigned declaration warning, ISO expiry date, CPU cores, RAM DDR4/DDR5, interconnect, warranty, aur exact PDF page number.
> 3. **Compliance Rule Engine (Deterministic — No Hallucination!):**  
>    Procurement rules (jaise Turnover >= ₹1.5 Cr, MII >= 50%, ISO valid date) hum **strict Rule Engine** se check karte hain — kyunki govt audit mein LLM se math/date check karwana risky hota hai (hallucination). Score formula: **Financial 35% + Technical 35% + Statutory 30%**.
> 4. **RAG Assistant (`GeM AI Sahayak`):**  
>    ChromaDB se relevant GFR 2017 clauses + vendor bid pages retrieve karke answer deta hai. `.env` mein **`GEMINI_API_KEY`** daal do to **Gemini LLM (`gemini-2.0-flash`)** live natural answers deta hai; bina API key ke **offline deterministic RAG synthesis** chalta hai taaki demo internet band hone par bhi fail na ho!

**Agar sir poochen "LayoutLMv3 kyu nahi train kiya?"**
> LayoutLMv3 ko train karne ke liye GPU (NVIDIA T4/RTX) aur thousands of labeled govt tender PDFs chahiye. Student/academic prototype ke liye humne Slide 6 mein hardware limitation mention ki hai aur LayoutLMv3 ko **Research Reference / Future Scope** mein rakha hai — abhi CPU-friendly PyPDF + OCR + Rule Engine + ChromaDB RAG implement kiya hai jo kisi bhi normal laptop par seconds mein chalta hai.

---

## 6. "Security kaise handle ki hai?"
1. **Password Hashing:** `bcrypt` (plain text password kabhi store nahi hota).
2. **Signed Tokens:** HMAC-SHA256 expiring Bearer token login session ke liye.
3. **File Integrity:** Har uploaded PDF ka **SHA-256 hash** (`audit_hash`) calculate hokar database aur TEC PDF report mein save hota hai (tamper-evident audit trail).
4. **Input Validation:** Only `.pdf` allowed, max size 50 MB, Pydantic validation, aur parameterized SQL queries (SQL injection se safe).
5. **Immutable Audit Log:** Login, tender creation, bid evaluation, clarification request, aur Stage 3 unlock — sab `AUDIT_LOG` table mein record hota hai.

---

## 7. "Base Paper se tumhara project kaise alag / better hai?"
- **Base Paper:** *Roshan, R., & Alam, M. (2025). "AI-Assisted Tender Evaluation: An Intelligent Framework for Automated Bid Assessment", IEEE Access, Vol. 13.*
- **Unki limitation:** General tender evaluation tha — **Indian GeM**, **GFR 2017 Rules 144 & 149**, **DPIIT PPP-MII local content %**, **MSME EMD exemption**, aur **expired ISO red flags** nahi the.
- **Hamara contribution:**
  1. Indian GeM & GFR 2017 rule engine add kiya.
  2. Har decision ke saath exact PDF page number proof + SHA-256 hash diya.
  3. Complete GeM-style interactive portal + Before/After toggle + ChromaDB RAG chatbot + downloadable ReportLab Audit PDF banaya.

---

## 8. "Kya ye real Government GeM portal se connected hai?"
**Honest Answer:**
> Nahi sir, real live Govt GeM database par public/student API access allowed nahi hota (security/confidentiality ki wajah se). Ye ek **real working independent prototype** hai jisme apna real FastAPI backend, SQLite database, PDF upload/parsing engine, ChromaDB RAG, aur audit PDF generator hai — sab synthetic test tenders aur PDFs ke saath.

---

## 9. "Demo Presentation mein kya dikhana chahiye? (3-Minute Winning Flow)"
1. **Home Page (`/`):** Tricolor GeM UI, live SQLite stats, aur **"Manual (Before) vs AI Assisted (After)"** toggle dikhao.
2. **Open `GEM/2026/B/598214` Dashboard:** 4 real parsed bids dikhao (`TechNova`, `Apex`, `Bharat`, `Zenith`) + Chart.js comparison + Dynamic Matrix.
3. **Inspect `Zenith Cyber`:** Red flag dikhao — *ISO expired on 14-Jan-2026, Turnover ₹82.5 Lakhs vs ₹1.50 Cr, DDR4 RAM* with **exact page numbers** + "Open Submitted Bid PDF".
4. **Live PDF Upload:** Click **"Upload Vendor PDF"** → real PDF upload/scan karo → naya scorecard database mein save hota dikhao.
5. **GeM AI Sahayak:** Poocho *"Zenith kyu disqualify hua?"* ya *"GFR 149 rule kya hai?"* → ChromaDB RAG sources dikhao.
6. **Stage 3 Unlock & PDF Export:** Financial Stage unlock karke **L1 Bidder** dikhao aur **Audit Report PDF** download karke open karo.
7. **Swagger `/docs`:** Sir ko backend APIs aur `/api/health` dikha do — confidence double ho jayega!

---

## 10. "GitHub par code kaise upload karein?"
Project folder mein terminal kholo (`gem-verify-ai`) aur ye commands chalao:
```bash
git init
git add .
git commit -m "Initial commit: GeM Verify AI full-stack bid compliance platform"
git branch -M main
git remote add origin https://github.com/<YOUR_USERNAME>/<YOUR_REPO_NAME>.git
git push -u origin main
```
*(Dhyan rakhna: `.gitignore` already bana hua hai, isliye `.env`, `data/*.db`, `data/uploads/`, aur `__pycache__` upload nahi honge — bilkul clean professional repo dikhega!)*
