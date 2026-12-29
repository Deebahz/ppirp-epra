# Technical Specification Alignment

This tracks implementation against `TECHNICAL DESIGN SPECIFICATION.docx` (Version 1.0, 15 December 2026). The design is the target for this prototype. The specification itself is guidance and is not indexed; retrieval is confined to files under `data/`.

## Implemented in this prototype

- PostgreSQL 16 + pgvector development service, SQLAlchemy models, versioned initial SQL migration and Alembic setup.
- Relational records for counties, normalized towns and aliases, fuel types, price periods, source publications, prices, legal documents/versions/chunks, approval events, admin accounts, and ingestion/validation/rejected-row logs.
- Idempotent local CSV imports with source hashes, row locators, decimal/date checks, rejected-row detail and pending-review state.
- Local PDF/DOCX text extraction, section-aware chunking, OpenAI embeddings and pgvector plus lexical retrieval. Source file and page/section metadata are retained.
- PostgreSQL price APIs filter to published publications and approved price rows, use effective dates, and perform deterministic comparisons, movements and fuel-cost calculations.
- GPT Responses API function calling with a fixed allow-list of backend functions, strict tool schemas, argument checks, bounded calls and source-cited output.
- React chat, price dashboard, historical trend, town comparison, fuel calculator and document explorer with local source-file access.
- Protected staff routes using role-specific HTTP Basic authentication, scrypt password hashes, publication approval/rejection, legal status verification, audit events and a simple per-process rate limit.
- Staff document-management UI with multipart upload, live ingestion monitoring, extracted-content inspection and browser-only approval/rejection.
- Backend upload endpoint with persisted ingestion logs, source-specific PDF/DOCX indexing and CSV pipeline handoff.
- Docker Compose local deployment, reverse-proxied frontend, health checks and Python unit tests.

## Remaining before production

| Area | Remaining work |
| --- | --- |
| EPRA acquisition | External publication discovery/download is intentionally not enabled because the project is constrained to the files already in `data/`. No price-schedule PDFs are provided; the available schedules are CSV. |
| Price verification | All imported data is pending until a staff member verifies it. No price record has been approved by this implementation. |
| Dataset coverage | The most recent provided schedule ends 14 November 2026, so it is stale as of 15 December 2026. Current-price queries should return no value until a current approved period is ingested. |
| Provenance | Local source paths and hashes are recorded. Official URLs/publication dates are missing from supplied CSVs and are not inferred. |
| Legal status | Filenames only identify likely drafts; other statuses remain unknown until checked against an official source and recorded by a reviewer. |
| Extraction | Scanned PDF OCR and robust extraction/validation of PDF pricing tables require additional work and source examples. |
| Administration | Account recovery, stronger identity integration, and richer per-record review screens remain. |
| Security/operations | Local compose configuration is not a production deployment. HTTPS, managed secrets, separate database roles, distributed rate limiting, backups/restore drills, monitoring, privacy/retention policy, and security review remain. |
| Acceptance | Unit tests are present, but no PostgreSQL integration, extraction reference-set, RAG relevance, model grounding, security, load, UAT, or uptime acceptance results have been established. |

The local compose setup and commands are documented in `README.md`. Frontend production build and lint both pass. The active development environment did not expose runnable Docker, PostgreSQL CLI tools, or Python, so the PostgreSQL migration/import, backend tests, and container deployment still need execution in an environment with those prerequisites.
