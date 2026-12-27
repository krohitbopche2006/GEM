@echo off
title GeM Verify AI — Bid Compliance Verification Platform (Group 10, OIST)
echo ================================================================
echo  Starting GeM Verify AI (FastAPI + SQLite + ChromaDB RAG)
echo  Open in browser: http://127.0.0.1:8000
echo  Swagger API Docs: http://127.0.0.1:8000/docs
echo ================================================================
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
pause
