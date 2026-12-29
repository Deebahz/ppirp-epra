# Petroleum Price Intelligence and Regulatory Information Platform

This is a local prototype for the PPIRP Technical Design Specification. Its only source corpus is the project `data/` directory. It does not scrape EPRA or add outside documents. GPT is called only from the backend; factual answers use PostgreSQL retrieval tools or indexed passages and include source references.

## Local container run

Requirements: Docker Desktop with Compose, and an OpenAI API key for GPT and embeddings. The existing `backend/.env` is ignored by Git and Docker build contexts. Keep it; do not overwrite it. If it does not exist, copy `.env.example` to `.env` and add the key. If you have an older `.env`, preserve its API key and update PostgreSQL values from the current `.env.example`. Use URL-safe passwords or percent-encode reserved characters in database URLs.

From PowerShell:

```powershell
cd "C:\Users\abdimujib.huka\Desktop\petroleum_documentation\backend"
docker compose up --build -d
docker compose run --rm backend python scripts/ingest_local_folder.py
docker compose run --rm backend python scripts/create_admin.py
```

Open [http://localhost:8080](http://localhost:8080). The initial migration runs when the backend container starts. `ingest_local_folder.py` imports local pump-price CSVs as pending review records and indexes local PDF and DOCX files into pgvector. It sends document text and embeddings to OpenAI. For an import without embeddings, use `python scripts/ingest_local_folder.py --prices-only`.

Use the Regulatory Library operator fields with the admin account to build or refresh the index. Price data remains hidden from public price endpoints until a reviewer has checked and approved its publication. To inspect pending publications, send an authenticated `GET /api/v1/admin/publications`, then approve a reviewed item with `POST /api/v1/admin/publications/{publication_id}/approve`, or reject it with `POST /api/v1/admin/publications/{publication_id}/reject` and a JSON `reason`.

The staff **Document management** screen provides the no-terminal workflow: sign in with an administrator or system operator account, upload a CSV pump-price schedule or PDF/DOCX document, monitor the ingestion job, and then use a reviewer account to inspect extracted records and approve or reject the publication.

The provided CSVs do not give an official source URL or separate publication date; those values remain unknown. The latest included schedule ends on 14 November 2026, so the folder does not provide a current price schedule as of 15 December 2026. Do not mark it as current. Legal status is `unknown` unless a reviewer records verification and its source.

## Local Python run

If running without containers, install `backend/requirements.txt`, start PostgreSQL with `backend/docker-compose.yml`, run `alembic upgrade head`, run the ingestion/admin commands above, then start `python run.py`. Start the Vite frontend in another terminal with `npm run dev`; the Vite proxy forwards `/api` requests to FastAPI.

## Main components

- `backend/migrations/versions/0001_data_foundation.sql` — versioned PostgreSQL DDL with relational constraints and pgvector index.
- `backend/app/models.py` — SQLAlchemy models for prices, publications, review events, legal versions, chunks, admin accounts and ingestion/validation logs.
- `backend/scripts/ingest_local_folder.py` — local CSV ingestion and PDF/DOCX indexing orchestrator.
- `backend/app/prices.py` — exact, approved-only price queries and deterministic calculations.
- `backend/app/pg_rag.py` — structure-aware chunking, embeddings and hybrid pgvector/lexical retrieval.
- `backend/app/api.py` — FastAPI public and protected admin APIs plus bounded GPT function calling.
- `frontend/src/App.jsx` — chat, dashboard, trend chart, price comparison, calculator, document explorer and staff document-management workflow.
- [TECHNICAL_SPEC_ALIGNMENT.md](TECHNICAL_SPEC_ALIGNMENT.md) — remaining prototype and production gaps.

## API

- `GET /api/v1/prices/current`, `/historical`, `/compare`, `/lowest`
- `POST /api/v1/calculator/fuel-cost`
- `GET /api/v1/analytics/trends`, `/movements`
- `GET /api/v1/regulations/search`, `/documents`
- `POST /api/v1/chat`
- `GET /api/v1/health/database`
- Protected admin routes under `/api/v1/admin/`

The compose file is for local development. It separates the migration role from the restricted application role. Production still requires an institution-approved host, HTTPS termination, secret management, backups, monitoring, and distributed rate limiting. Scanned PDFs without extractable text need an OCR step before indexing.
