"""Relational schema for prices, source publications, approvals and legal RAG."""
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index,
    Integer, Numeric, String, Text, UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


class County(Base):
    __tablename__ = "counties"
    county_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    county_name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    county_code: Mapped[str | None] = mapped_column(String(10), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    towns: Mapped[list["Town"]] = relationship(back_populates="county")


class Town(Base):
    __tablename__ = "towns"
    __table_args__ = (UniqueConstraint("town_name", name="uq_towns_town_name"), Index("ix_towns_town_name", "town_name"))
    town_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    town_name: Mapped[str] = mapped_column(String(150), nullable=False)
    county_id: Mapped[int | None] = mapped_column(ForeignKey("counties.county_id", ondelete="SET NULL"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    county: Mapped[County | None] = relationship(back_populates="towns")
    aliases: Mapped[list["TownAlias"]] = relationship(back_populates="town", cascade="all, delete-orphan")


class TownAlias(Base):
    __tablename__ = "town_aliases"
    alias_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    town_id: Mapped[int] = mapped_column(ForeignKey("towns.town_id", ondelete="CASCADE"), nullable=False)
    alias: Mapped[str] = mapped_column(String(150), nullable=False, unique=True)
    normalized_alias: Mapped[str] = mapped_column(String(150), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    town: Mapped[Town] = relationship(back_populates="aliases")


class FuelType(Base):
    __tablename__ = "fuel_types"
    fuel_type_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    fuel_code: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    fuel_name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")


class Publication(Base):
    __tablename__ = "publications"
    __table_args__ = (
        CheckConstraint("publication_type IN ('pump_price_schedule','legal_instrument','guideline','policy','other')", name="ck_publications_type"),
        CheckConstraint("review_status IN ('discovered','downloaded','extracted','validated','pending_approval','approved','rejected','published','superseded','failed')", name="ck_publications_review_status"),
        CheckConstraint("version >= 1", name="ck_publications_version_positive"),
        UniqueConstraint("supersedes_publication_id", "version", name="uq_publication_supersession_version"),
        Index("ix_publications_type_status_date", "publication_type", "review_status", "publication_date"),
    )
    publication_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text)
    source_path: Mapped[str | None] = mapped_column(Text)
    publication_type: Mapped[str] = mapped_column(String(50), nullable=False)
    publication_date: Mapped[date | None] = mapped_column(Date)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    document_hash: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    supersedes_publication_id: Mapped[int | None] = mapped_column(ForeignKey("publications.publication_id", ondelete="RESTRICT"))
    review_status: Mapped[str] = mapped_column(String(30), nullable=False, server_default="discovered")
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("admin_users.admin_id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class PricePeriod(Base):
    __tablename__ = "price_periods"
    __table_args__ = (
        CheckConstraint("effective_to >= effective_from", name="ck_price_period_dates"),
        CheckConstraint("status IN ('pending','current','historical','superseded')", name="ck_price_period_status"),
        UniqueConstraint("effective_from", "effective_to", name="uq_price_period_dates"),
        Index("ix_price_period_applicability", "effective_from", "effective_to", "status"),
        Index("uq_price_period_single_current", "status", unique=True, postgresql_where=text("status = 'current'")),
    )
    period_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date] = mapped_column(Date, nullable=False)
    publication_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(30), nullable=False, server_default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class FuelPrice(Base):
    __tablename__ = "fuel_prices"
    __table_args__ = (
        CheckConstraint("price_per_litre > 0", name="ck_fuel_price_positive"),
        CheckConstraint("verification_status IN ('pending_review','approved','rejected')", name="ck_fuel_price_verification"),
        UniqueConstraint("period_id", "town_id", "fuel_type_id", "publication_id", name="uq_price_source_record"),
        Index("ix_fuel_prices_lookup", "town_id", "fuel_type_id", "period_id"),
        Index("ix_fuel_prices_publication", "publication_id"),
    )
    price_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    period_id: Mapped[int] = mapped_column(ForeignKey("price_periods.period_id", ondelete="RESTRICT"), nullable=False)
    town_id: Mapped[int] = mapped_column(ForeignKey("towns.town_id", ondelete="RESTRICT"), nullable=False)
    fuel_type_id: Mapped[int] = mapped_column(ForeignKey("fuel_types.fuel_type_id", ondelete="RESTRICT"), nullable=False)
    publication_id: Mapped[int] = mapped_column(ForeignKey("publications.publication_id", ondelete="RESTRICT"), nullable=False)
    price_per_litre: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="KES")
    unit: Mapped[str] = mapped_column(String(20), nullable=False, server_default="litre")
    source_page: Mapped[int | None] = mapped_column(Integer)
    source_locator: Mapped[str | None] = mapped_column(String(200))
    verification_status: Mapped[str] = mapped_column(String(30), nullable=False, server_default="pending_review")
    verified_by: Mapped[int | None] = mapped_column(ForeignKey("admin_users.admin_id", ondelete="SET NULL"))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class LegalDocument(Base):
    __tablename__ = "legal_documents"
    __table_args__ = (
        CheckConstraint("document_type IN ('act','regulation','gazette_notice','policy','official_guideline','technical_publication','other')", name="ck_legal_document_type"),
        CheckConstraint("document_status IN ('in_force','amended','repealed','superseded','draft','under_review','unknown')", name="ck_legal_document_status"),
        Index("ix_legal_documents_status", "document_status"),
    )
    document_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    document_title: Mapped[str] = mapped_column(Text, nullable=False)
    document_type: Mapped[str] = mapped_column(String(50), nullable=False)
    legal_reference: Mapped[str | None] = mapped_column(String(150))
    issuing_authority: Mapped[str | None] = mapped_column(String(150))
    publication_date: Mapped[date | None] = mapped_column(Date)
    document_status: Mapped[str] = mapped_column(String(30), nullable=False, server_default="unknown")
    source_url: Mapped[str | None] = mapped_column(Text)
    status_verified_by: Mapped[int | None] = mapped_column(ForeignKey("admin_users.admin_id", ondelete="SET NULL"))
    status_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    versions: Mapped[list["LegalDocumentVersion"]] = relationship(back_populates="document", cascade="all, delete-orphan")


class LegalDocumentVersion(Base):
    __tablename__ = "legal_document_versions"
    __table_args__ = (
        UniqueConstraint("document_id", "version_number", name="uq_legal_document_version"),
        CheckConstraint("effective_to IS NULL OR effective_from IS NULL OR effective_to >= effective_from", name="ck_legal_version_dates"),
        Index("ix_legal_versions_current", "document_id", "is_current"),
        Index("uq_legal_version_single_current", "document_id", unique=True, postgresql_where=text("is_current")),
    )
    version_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("legal_documents.document_id", ondelete="CASCADE"), nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    version_date: Mapped[date | None] = mapped_column(Date)
    effective_from: Mapped[date | None] = mapped_column(Date)
    effective_to: Mapped[date | None] = mapped_column(Date)
    source_url: Mapped[str | None] = mapped_column(Text)
    source_path: Mapped[str | None] = mapped_column(Text)
    document_hash: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    document: Mapped[LegalDocument] = relationship(back_populates="versions")
    chunks: Mapped[list["LegalChunk"]] = relationship(back_populates="version", cascade="all, delete-orphan")


class LegalChunk(Base):
    __tablename__ = "legal_chunks"
    __table_args__ = (
        Index("ix_legal_chunks_version", "version_id"),
        Index("ix_legal_chunks_embedding_hnsw", "embedding", postgresql_using="hnsw", postgresql_ops={"embedding": "vector_cosine_ops"}),
    )
    chunk_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("legal_document_versions.version_id", ondelete="CASCADE"), nullable=False)
    section_reference: Mapped[str | None] = mapped_column(String(150))
    page_number: Mapped[int | None] = mapped_column(Integer)
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(1536))
    embedding_model: Mapped[str | None] = mapped_column(String(100))
    metadata_json: Mapped[dict | None] = mapped_column("metadata", JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    version: Mapped[LegalDocumentVersion] = relationship(back_populates="chunks")


class AdminUser(Base):
    __tablename__ = "admin_users"
    __table_args__ = (CheckConstraint("role IN ('administrator','data_reviewer','system_operator')", name="ck_admin_role"),)
    admin_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(String(50), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_occurred", "occurred_at"),
        Index("ix_audit_logs_admin", "admin_id", "occurred_at"),
        Index("ix_audit_logs_action", "action", "occurred_at"),
    )
    audit_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    admin_id: Mapped[int] = mapped_column(ForeignKey("admin_users.admin_id", ondelete="RESTRICT"), nullable=False)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_type: Mapped[str | None] = mapped_column(String(50))
    entity_id: Mapped[int | None] = mapped_column(BigInteger)
    details: Mapped[dict | None] = mapped_column(JSONB)
    ip_address: Mapped[str | None] = mapped_column(String(45))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ApprovalEvent(Base):
    __tablename__ = "approval_events"
    __table_args__ = (
        CheckConstraint("num_nonnulls(publication_id, price_id, legal_document_id) = 1", name="ck_approval_exactly_one_target"),
        CheckConstraint("decision IN ('approved','rejected','returned_for_review')", name="ck_approval_decision"),
        Index("ix_approval_publication", "publication_id", "decided_at"),
        Index("ix_approval_price", "price_id", "decided_at"),
        Index("ix_approval_legal_document", "legal_document_id", "decided_at"),
    )
    approval_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    publication_id: Mapped[int | None] = mapped_column(ForeignKey("publications.publication_id", ondelete="RESTRICT"))
    price_id: Mapped[int | None] = mapped_column(ForeignKey("fuel_prices.price_id", ondelete="RESTRICT"))
    legal_document_id: Mapped[int | None] = mapped_column(ForeignKey("legal_documents.document_id", ondelete="RESTRICT"))
    decision: Mapped[str] = mapped_column(String(30), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    decided_by: Mapped[int] = mapped_column(ForeignKey("admin_users.admin_id", ondelete="RESTRICT"), nullable=False)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class IngestionLog(Base):
    __tablename__ = "ingestion_logs"
    __table_args__ = (
        CheckConstraint("status IN ('running','completed','completed_with_warnings','duplicate','failed')", name="ck_ingestion_status"),
        CheckConstraint("records_processed >= 0 AND records_failed >= 0", name="ck_ingestion_counts"),
        Index("ix_ingestion_logs_started", "started_at"), Index("ix_ingestion_logs_status", "status"),
    )
    ingestion_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    source_type: Mapped[str] = mapped_column(String(50), nullable=False)
    source_uri: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    records_processed: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    records_failed: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    error_message: Mapped[str | None] = mapped_column(Text)


class ValidationLog(Base):
    __tablename__ = "validation_logs"
    __table_args__ = (CheckConstraint("validation_result IN ('passed','warning','failed')", name="ck_validation_result"), Index("ix_validation_publication", "publication_id", "validated_at"))
    validation_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    publication_id: Mapped[int] = mapped_column(ForeignKey("publications.publication_id", ondelete="CASCADE"), nullable=False)
    price_id: Mapped[int | None] = mapped_column(ForeignKey("fuel_prices.price_id", ondelete="SET NULL"))
    validation_type: Mapped[str] = mapped_column(String(100), nullable=False)
    validation_result: Mapped[str] = mapped_column(String(30), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    validated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class IngestionRecordError(Base):
    __tablename__ = "ingestion_record_errors"
    __table_args__ = (Index("ix_ingestion_record_errors_log", "ingestion_id", "record_error_id"),)
    record_error_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    ingestion_id: Mapped[int] = mapped_column(ForeignKey("ingestion_logs.ingestion_id", ondelete="CASCADE"), nullable=False)
    publication_id: Mapped[int | None] = mapped_column(ForeignKey("publications.publication_id", ondelete="SET NULL"))
    source_locator: Mapped[str] = mapped_column(String(200), nullable=False)
    raw_record: Mapped[dict] = mapped_column(JSONB, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ChatSession(Base):
    __tablename__ = "chat_sessions"
    session_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consent_status: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    messages: Mapped[list["ChatMessage"]] = relationship(back_populates="session", cascade="all, delete-orphan")


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (CheckConstraint("message_role IN ('user','assistant','system')", name="ck_chat_message_role"),)
    message_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    session_id: Mapped[UUID] = mapped_column(ForeignKey("chat_sessions.session_id", ondelete="CASCADE"), nullable=False)
    message_role: Mapped[str] = mapped_column(String(20), nullable=False)
    message_content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    session: Mapped[ChatSession] = relationship(back_populates="messages")
