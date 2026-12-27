from typing import Any, Dict, List
import logging

from backend.config import CHROMA_DIR

logger = logging.getLogger(__name__)

# Built-in GFR 2017, PPP-MII, GeM GTC & CVC knowledge base (indexed into ChromaDB)
GFR_KNOWLEDGE_DOCS = [
    {
        "id": "gfr_144",
        "text": "GFR 2017 Rule 144: Fundamental principles of public buying mandate transparency, fairness, efficiency, economy, and objective evaluation criteria published clearly in the Notice Inviting Tender (NIT).",
        "source": "GFR 2017 Rule 144 (Dept. of Expenditure)",
    },
    {
        "id": "gfr_149",
        "text": "GFR 2017 Rule 149: Procurement of goods and services through Government e-Marketplace (GeM) is mandatory for Ministries and Departments. Bids above Rs 5 Lakh must use GeM Bidding or Reverse Auction.",
        "source": "GFR 2017 Rule 149 (GeM Mandate)",
    },
    {
        "id": "gfr_153",
        "text": "GFR 2017 Rule 153(iii) & CVC Guidelines: Clarification on minor clerical defects or unsigned declarations may be sought from bidders through the formal representation window (typically 48 hours) without altering quoted prices.",
        "source": "GFR 2017 Rule 153(iii) / CVC 2022",
    },
    {
        "id": "ppp_mii_2020",
        "text": "DPIIT PPP-MII Order 2020: Class-I local suppliers have >= 50% local content, Class-II have 20% to <50%, and non-local suppliers have <20%. For procurement >= Rs 10 Crore, Statutory/Cost Auditor or CA certificate with UDIN is mandatory.",
        "source": "DPIIT PPP-MII Order 2020",
    },
    {
        "id": "msme_emd",
        "text": "MSME Public Procurement Policy: Valid Udyam-registered Micro and Small Enterprises (MSEs) are exempted from Earnest Money Deposit (EMD) / Bid Security upon submitting valid Udyam registration certificate.",
        "source": "GeM GTC 2024 & MSME Policy",
    },
    {
        "id": "iso_validity",
        "text": "Quality Assurance & Fraud Prevention: Expired ISO 9001:2015 certificates, tampered CA UDINs, or missing non-blacklisting affidavits constitute material non-compliance and trigger immediate red-flag alerts.",
        "source": "GeM GTC 2024 Quality Clause",
    },
]


class VectorStore:
    """
    ChromaDB-backed semantic store for Retrieval-Augmented Generation (RAG).
    Gracefully falls back to keyword scoring if ChromaDB embedding download is offline.
    """

    def __init__(self) -> None:
        self._client = None
        self._clauses_col = None
        self._rules_col = None
        self._ready = False
        self._fallback_docs: List[Dict[str, str]] = list(GFR_KNOWLEDGE_DOCS)
        self._try_init()

    def _try_init(self) -> None:
        try:
            import chromadb

            self._client = chromadb.PersistentClient(path=str(CHROMA_DIR))
            self._rules_col = self._client.get_or_create_collection("gem_gfr_rules")
            self._clauses_col = self._client.get_or_create_collection("gem_bid_clauses")

            if self._rules_col.count() == 0:
                self._rules_col.add(
                    ids=[d["id"] for d in GFR_KNOWLEDGE_DOCS],
                    documents=[d["text"] for d in GFR_KNOWLEDGE_DOCS],
                    metadatas=[{"source": d["source"]} for d in GFR_KNOWLEDGE_DOCS],
                )
            self._ready = True
        except Exception as exc:
            logger.warning("ChromaDB unavailable, using in-memory keyword RAG fallback: %s", exc)
            self._ready = False

    def index_bid_pages(self, bid_id: int, vendor_name: str, bid_ref: str, pages: List[Dict[str, Any]]) -> None:
        docs = []
        ids = []
        metas = []
        for p in pages:
            txt = (p.get("text") or "").strip()
            if not txt:
                continue
            doc_id = f"bid_{bid_id}_p_{p['page_number']}"
            chunk = f"Vendor: {vendor_name} ({bid_ref}) | Page {p['page_number']}: {txt[:1200]}"
            ids.append(doc_id)
            docs.append(chunk)
            metas.append(
                {
                    "bid_id": str(bid_id),
                    "vendor_name": vendor_name,
                    "bid_ref": bid_ref,
                    "page_number": str(p["page_number"]),
                    "source": f"{vendor_name} - Page {p['page_number']}",
                }
            )
            self._fallback_docs.append({"id": doc_id, "text": chunk, "source": f"{vendor_name} - Page {p['page_number']}"})

        if self._ready and ids and self._clauses_col is not None:
            try:
                self._clauses_col.upsert(ids=ids, documents=docs, metadatas=metas)
            except Exception as exc:
                logger.warning("ChromaDB upsert fallback used: %s", exc)

    def search(self, query: str, n_results: int = 4) -> List[Dict[str, str]]:
        hits: List[Dict[str, str]] = []
        if self._ready and self._rules_col is not None and self._clauses_col is not None:
            try:
                r1 = self._rules_col.query(query_texts=[query], n_results=min(2, self._rules_col.count() or 1))
                for doc, meta in zip(r1.get("documents", [[]])[0], r1.get("metadatas", [[]])[0]):
                    hits.append({"text": doc, "source": (meta or {}).get("source", "GFR Rules")})
                if self._clauses_col.count() > 0:
                    r2 = self._clauses_col.query(query_texts=[query], n_results=min(n_results, self._clauses_col.count()))
                    for doc, meta in zip(r2.get("documents", [[]])[0], r2.get("metadatas", [[]])[0]):
                        hits.append({"text": doc, "source": (meta or {}).get("source", "Bid PDF")})
                if hits:
                    return hits[: n_results + 2]
            except Exception as exc:
                logger.warning("ChromaDB query failed, using keyword fallback: %s", exc)

        # Reliable offline keyword overlap fallback
        q_tokens = {w for w in query.lower().split() if len(w) > 2}
        scored = []
        for d in self._fallback_docs:
            text_low = d["text"].lower()
            score = sum(1 for tok in q_tokens if tok in text_low)
            if score > 0:
                scored.append((score, d))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [{"text": d["text"], "source": d["source"]} for _, d in scored[:n_results]]

    def status(self) -> Dict[str, Any]:
        return {
            "chromadb_active": self._ready,
            "rules_indexed": self._rules_col.count() if self._ready and self._rules_col else len(GFR_KNOWLEDGE_DOCS),
            "clauses_indexed": self._clauses_col.count() if self._ready and self._clauses_col else max(0, len(self._fallback_docs) - len(GFR_KNOWLEDGE_DOCS)),
        }


vector_store = VectorStore()
