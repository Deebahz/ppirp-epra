"""Folder-only document ingestion and pgvector retrieval."""
import csv
import hashlib
import os
import re
from pathlib import Path
from datetime import datetime, timezone

from openai import OpenAI
from sqlalchemy import func, select

from .database import SessionLocal
from .models import IngestionLog, LegalChunk, LegalDocument, LegalDocumentVersion

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "/app/uploads")).resolve()
EMBED_MODEL = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
EMBEDDING_DIMENSIONS = int(os.getenv("OPENAI_EMBEDDING_DIMENSIONS", "1536"))
MAX_CHARS = 2800
OVERLAP_CHARS = 240
SUPPORTED = {".pdf", ".docx", ".csv"}
HEADING = re.compile(r"^(PART\s+[IVXLC0-9]+|CHAPTER\s+[IVXLC0-9]+|(?:section|regulation|article|schedule)\s+[\w.()/-]+|\d+(?:\.\d+)*\s+[A-Z][^.!?]{0,100})\s*$", re.I)


def _source_files():
    root = DATA_DIR.resolve()
    return sorted((p for p in DATA_DIR.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED
                   and p.resolve().is_relative_to(root)), key=lambda p: str(p).lower())


def _source_sections(path: Path):
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader
        for page_no, page in enumerate(PdfReader(str(path)).pages, 1):
            lines = (page.extract_text() or "").splitlines()
            heading = None
            body = []
            for line in lines:
                clean = " ".join(line.split())
                if not clean:
                    continue
                if HEADING.match(clean):
                    if body:
                        yield page_no, heading, "\n".join(body)
                    heading, body = clean, []
                else:
                    body.append(clean)
            if body:
                yield page_no, heading, "\n".join(body)
    elif suffix == ".docx":
        from docx import Document
        doc = Document(path)
        heading = None
        body = []
        for paragraph in doc.paragraphs:
            value = " ".join(paragraph.text.split())
            if not value:
                continue
            if paragraph.style and paragraph.style.name.startswith("Heading"):
                if body:
                    yield None, heading, "\n".join(body)
                heading, body = value, []
            else:
                body.append(value)
        for table in doc.tables:
            for row in table.rows:
                value = " | ".join(" ".join(cell.text.split()) for cell in row.cells)
                if value.strip(" | "):
                    body.append(value)
        if body:
            yield None, heading, "\n".join(body)
    elif suffix == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            fields = reader.fieldnames or []
            for offset, rows in _batched(reader, 25):
                text = "Columns: " + " | ".join(fields) + "\n" + "\n".join(
                    " | ".join(f"{key}: {value}" for key, value in row.items() if value)
                    for row in rows
                )
                yield offset, f"Rows {offset}–{offset + len(rows) - 1}", text


def _batched(iterator, size):
    batch, offset = [], 2
    for item in iterator:
        batch.append(item)
        if len(batch) == size:
            yield offset, batch
            offset += len(batch)
            batch = []
    if batch:
        yield offset, batch


def _chunk(text: str):
    paragraphs = [" ".join(p.split()) for p in text.splitlines() if p.strip()]
    current = ""
    for para in paragraphs:
        if len(current) + len(para) + 1 <= MAX_CHARS:
            current = f"{current}\n{para}" if current else para
            continue
        if current:
            yield current
        overlap = current[-OVERLAP_CHARS:] if current else ""
        current = f"{overlap}\n{para}" if overlap else para
        while len(current) > MAX_CHARS:
            yield current[:MAX_CHARS]
            current = current[MAX_CHARS - OVERLAP_CHARS:]
    if current:
        yield current


def _doc_type(title: str) -> str:
    value = title.lower()
    if "draft" in value:
        return "regulation" if "regulation" in value else "other"
    if "act" in value:
        return "act"
    if "regulation" in value or "regulations" in value:
        return "regulation"
    if "policy" in value:
        return "policy"
    if "guideline" in value or "guidelines" in value:
        return "official_guideline"
    return "technical_publication"


def _embed(client, texts):
    output = []
    for pos in range(0, len(texts), 100):
        result = client.embeddings.create(model=EMBED_MODEL, dimensions=EMBEDDING_DIMENSIONS,
                                          input=texts[pos:pos + 100])
        output.extend(item.embedding for item in result.data)
    return output


def _index_source_file(path: Path, client, source_path: str | None = None) -> dict:
    relative = source_path or path.relative_to(DATA_DIR).as_posix()
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    sections = list(_source_sections(path))
    records = []
    for page_no, heading, text_value in sections:
        for chunk_no, value in enumerate(_chunk(text_value), 1):
            source_page = page_no if path.suffix.lower() == ".pdf" and isinstance(page_no, int) else None
            records.append((source_page, heading[:150] if heading else None, chunk_no, value))
    if not records:
        raise ValueError("No extractable text")
    vectors = _embed(client, [r[3] for r in records])
    with SessionLocal.begin() as session:
        existing_version = session.scalar(select(LegalDocumentVersion).where(
            LegalDocumentVersion.document_hash == digest))
        if existing_version:
            return {"status": "unchanged", "chunks": 0}
        document = session.scalar(select(LegalDocument).join(LegalDocumentVersion).where(
            LegalDocumentVersion.source_path == relative).limit(1))
        if document is None:
            name = path.stem
            status = "draft" if "draft" in name.lower() else "unknown"
            document = LegalDocument(document_title=name, document_type=_doc_type(name),
                                     document_status=status, source_url=None)
            session.add(document)
            session.flush()
        latest = session.scalar(select(func.max(LegalDocumentVersion.version_number)).where(
            LegalDocumentVersion.document_id == document.document_id)) or 0
        version = LegalDocumentVersion(document_id=document.document_id,
            version_number=latest + 1, source_path=relative, document_hash=digest,
            is_current=False)
        session.add(version)
        session.flush()
        session.add_all([LegalChunk(version_id=version.version_id, section_reference=heading,
            page_number=page_no, chunk_text=chunk, embedding=vector,
            embedding_model=f"{EMBED_MODEL}:{EMBEDDING_DIMENSIONS}",
            metadata_json={"source_path": relative, "chunk": chunk_no})
            for (page_no, heading, chunk_no, chunk), vector in zip(records, vectors)])
    return {"status": "indexed", "chunks": len(records)}


def _is_license_catalog_question(question: str) -> bool:
    has_license_term = re.search(r"\blicen[cs]e(?:s)?\b", question, re.IGNORECASE)
    asks_for_catalog = re.search(
        r"\b(types?|kinds?|categories|list|offer(?:ed|s)?|available|issue(?:d|s)?)\b",
        question,
        re.IGNORECASE,
    )
    return bool(has_license_term and asks_for_catalog)


def index_documents() -> dict:
    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("Set OPENAI_API_KEY before building the pgvector index.")
    client = OpenAI()
    files = _source_files()
    indexed = unchanged = failed = inserted_chunks = 0
    errors = []
    with SessionLocal.begin() as session:
        log = IngestionLog(source_type="local_document_index", source_uri="data/", status="running")
        session.add(log)
        session.flush()
        ingestion_id = log.ingestion_id
    for path in files:
        relative = path.relative_to(DATA_DIR).as_posix()
        try:
            result = _index_source_file(path, client)
            if result["status"] == "unchanged":
                unchanged += 1
            else:
                indexed += 1
                inserted_chunks += result["chunks"]
        except Exception as exc:
            failed += 1
            errors.append({"file": relative, "error": str(exc)[:300]})
    with SessionLocal.begin() as session:
        log = session.get(IngestionLog, ingestion_id)
        log.status = "completed_with_warnings" if failed else "completed"
        log.records_processed = inserted_chunks
        log.records_failed = failed
        log.completed_at = datetime.now(timezone.utc)
        log.error_message = "; ".join(f"{e['file']}: {e['error']}" for e in errors[:10]) or None
    return {"ingestion_id": ingestion_id, "indexed": indexed, "unchanged": unchanged, "failed": failed,
            "new_chunks": inserted_chunks, "errors": errors[:30]}


def index_uploaded_document(path: Path, ingestion_id: int) -> dict:
    path = path.resolve()
    root = UPLOAD_DIR.resolve()
    if not path.is_file() or path.suffix.lower() not in {".pdf", ".docx"} or not path.is_relative_to(root):
        raise ValueError("Uploaded document must be a PDF or DOCX file under uploads/.")
    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("Set OPENAI_API_KEY before indexing uploaded documents.")
    client = OpenAI()
    with SessionLocal() as session:
        log = session.get(IngestionLog, ingestion_id)
        if log is None:
            raise ValueError("The ingestion log was not found.")
    try:
        result = _index_source_file(path, client, f"uploads/{path.name}")
        with SessionLocal.begin() as session:
            log = session.get(IngestionLog, ingestion_id)
            log.status = "completed"
            log.records_processed = result["chunks"]
            log.records_failed = 0
            log.completed_at = datetime.now(timezone.utc)
        return result
    except Exception as exc:
        with SessionLocal.begin() as session:
            log = session.get(IngestionLog, ingestion_id)
            log.status = "failed"
            log.records_failed = 1
            log.error_message = str(exc)[:1000]
            log.completed_at = datetime.now(timezone.utc)
        raise


def index_status() -> dict:
    files = len(_source_files())
    with SessionLocal() as session:
        docs = session.scalar(select(func.count(func.distinct(LegalDocumentVersion.source_path)))) or 0
        chunks = session.scalar(select(func.count(LegalChunk.chunk_id))) or 0
    return {"indexed_documents": docs, "chunks": chunks, "source_documents": files, "ready": chunks > 0}


def retrieve(question: str, limit: int = 7, as_of=None) -> list[dict]:
    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("Set OPENAI_API_KEY to use semantic retrieval.")
    latest_versions = select(
        LegalDocumentVersion.document_id.label("document_id"),
        func.max(LegalDocumentVersion.version_number).label("version_number"),
    ).group_by(LegalDocumentVersion.document_id).subquery()
    if _is_license_catalog_question(question):
        catalog_stmt = select(LegalDocument, LegalDocumentVersion).join(
            LegalDocumentVersion, LegalDocumentVersion.document_id == LegalDocument.document_id
        ).join(
            latest_versions,
            (latest_versions.c.document_id == LegalDocumentVersion.document_id)
            & (latest_versions.c.version_number == LegalDocumentVersion.version_number),
        ).where(
            LegalDocument.document_status.in_(("in_force", "amended", "unknown", "draft", "under_review")),
            LegalDocumentVersion.source_path.ilike("Licence for %")
            | LegalDocumentVersion.source_path.ilike("License for %"),
        ).order_by(LegalDocument.document_title)
        with SessionLocal() as session:
            catalog_rows = session.execute(catalog_stmt).all()
        results, seen_titles = [], set()
        for document, version in catalog_rows:
            title = re.sub(r"\s+\(\d+\)$", "", document.document_title).strip()
            normalized_title = title.casefold()
            if normalized_title in seen_titles:
                continue
            seen_titles.add(normalized_title)
            results.append({
                "path": version.source_path or title,
                "title": title,
                "document_status": document.document_status,
                "section": None,
                "page": None,
                "text": f"EPRA licence category listed in the supplied document: {title}.",
                "score": 1.0,
                "source_url": version.source_url or document.source_url,
            })
        return results[:max(limit, 30)]

    query_vector = _embed(OpenAI(), [question])[0]
    distance = LegalChunk.embedding.cosine_distance(query_vector)
    stmt = select(LegalChunk, LegalDocumentVersion, LegalDocument, distance.label("distance")).join(
        LegalDocumentVersion, LegalDocumentVersion.version_id == LegalChunk.version_id
    ).join(
        latest_versions,
        (latest_versions.c.document_id == LegalDocumentVersion.document_id)
        & (latest_versions.c.version_number == LegalDocumentVersion.version_number),
    ).join(LegalDocument, LegalDocument.document_id == LegalDocumentVersion.document_id).where(
        LegalDocument.document_status.in_(("in_force", "amended", "unknown", "draft", "under_review")),
    )
    if as_of:
        stmt = stmt.where((LegalDocumentVersion.effective_from.is_(None)) | (LegalDocumentVersion.effective_from <= as_of),
                          (LegalDocumentVersion.effective_to.is_(None)) | (LegalDocumentVersion.effective_to >= as_of))
    with SessionLocal() as session:
        rows = session.execute(stmt.order_by(distance).limit(max(20, limit * 3))).all()
    lexical_terms = {term.lower() for term in re.findall(r"[a-z0-9]+", question) if len(term) > 2}
    ranked = []
    for chunk, version, document, dist in rows:
        lexical = sum(term in chunk.chunk_text.lower() for term in lexical_terms)
        score = (1.0 - float(dist)) + min(lexical, 4) * 0.025
        ranked.append((score, chunk, version, document))
    ranked.sort(key=lambda row: row[0], reverse=True)
    return [{"path": version.source_path or document.document_title, "title": document.document_title,
             "document_status": document.document_status, "section": chunk.section_reference,
             "page": chunk.page_number, "text": chunk.chunk_text, "score": round(score, 4),
             "source_url": version.source_url or document.source_url}
            for score, chunk, version, document in ranked[:limit]]
