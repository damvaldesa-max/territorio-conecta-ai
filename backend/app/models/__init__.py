"""Modelos de datos de Territorio Conecta AI."""
from datetime import date, datetime

from sqlalchemy import (JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text,
                        UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.config import get_settings
from app.core.db import Base, utcnow
from app.core.types import EmbeddingVector

DIM = get_settings().embeddings_dim


def _ts():
    return mapped_column(DateTime(timezone=True), default=utcnow)


# ───────────────────────── Usuarios y auditoría ─────────────────────────
class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(255))
    hashed_password: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(32), default="lector")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_service: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = _ts()


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(80), index=True)
    entity: Mapped[str] = mapped_column(String(60))
    entity_id: Mapped[str | None] = mapped_column(String(60))
    detail: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = _ts()


class AppSetting(Base):
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)
    updated_at: Mapped[datetime] = _ts()


# ───────────────────────── Empresas ─────────────────────────
class Company(Base):
    __tablename__ = "companies"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(300), index=True)
    legal_name: Mapped[str | None] = mapped_column(String(300))  # razón social
    trade_name: Mapped[str | None] = mapped_column(String(300))  # nombre comercial
    rut: Mapped[str | None] = mapped_column(String(20), index=True)
    address: Mapped[str | None] = mapped_column(String(400))
    comuna: Mapped[str | None] = mapped_column(String(120), index=True)
    region: Mapped[str | None] = mapped_column(String(120), index=True)
    country: Mapped[str] = mapped_column(String(2), default="CL")
    lat: Mapped[float | None] = mapped_column(Float, index=True)
    lon: Mapped[float | None] = mapped_column(Float, index=True)
    phone: Mapped[str | None] = mapped_column(String(80))
    email: Mapped[str | None] = mapped_column(String(255))
    website: Mapped[str | None] = mapped_column(String(500))
    social_links: Mapped[dict | None] = mapped_column(JSON)
    rubro: Mapped[str] = mapped_column(String(60), default="otros", index=True)
    activity: Mapped[str | None] = mapped_column(String(300))  # actividad económica (texto)
    activity_code: Mapped[str | None] = mapped_column(String(20))  # código actividad SII/CIIU si existe
    products_services: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    opening_hours: Mapped[str | None] = mapped_column(String(300))
    size: Mapped[str] = mapped_column(String(20), default="desconocido", index=True)
    size_source: Mapped[str | None] = mapped_column(String(300))
    workers: Mapped[int | None] = mapped_column(Integer)
    tags: Mapped[dict | None] = mapped_column(JSON)  # etiquetas originales de la fuente
    website_data: Mapped[dict | None] = mapped_column(JSON)
    field_provenance: Mapped[dict | None] = mapped_column(JSON)
    verification_status: Mapped[str] = mapped_column(String(30), default="no_verificado")
    confidence: Mapped[float] = mapped_column(Float, default=0.5)
    linkage_status: Mapped[str] = mapped_column(String(30), default="identificada", index=True)
    responsible_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    is_manual: Mapped[bool] = mapped_column(Boolean, default=False)
    dedupe_key: Mapped[str | None] = mapped_column(String(200), index=True)
    first_seen_at: Mapped[datetime] = _ts()
    last_updated_at: Mapped[datetime] = _ts()

    sources: Mapped[list["CompanySource"]] = relationship(back_populates="company", cascade="all, delete-orphan")
    findings: Mapped[list["DiagnosisFinding"]] = relationship(back_populates="company", cascade="all, delete-orphan")
    contacts: Mapped[list["Contact"]] = relationship(back_populates="company", cascade="all, delete-orphan")


class CompanySource(Base):
    __tablename__ = "company_sources"
    __table_args__ = (UniqueConstraint("source", "external_id", name="uq_source_external"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    source: Mapped[str] = mapped_column(String(40))
    external_id: Mapped[str] = mapped_column(String(200))
    source_url: Mapped[str | None] = mapped_column(String(600))
    retrieved_at: Mapped[datetime] = _ts()
    source_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confidence: Mapped[float] = mapped_column(Float, default=0.5)
    raw: Mapped[dict | None] = mapped_column(JSON)
    company: Mapped[Company] = relationship(back_populates="sources")


class TerritorialSearch(Base):
    __tablename__ = "territorial_searches"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    name: Mapped[str | None] = mapped_column(String(200))
    params: Mapped[dict] = mapped_column(JSON)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    radius_m: Mapped[int] = mapped_column(Integer)
    label: Mapped[str | None] = mapped_column(String(300))
    results_count: Mapped[int] = mapped_column(Integer, default=0)
    new_count: Mapped[int] = mapped_column(Integer, default=0)
    sources_status: Mapped[list | None] = mapped_column(JSON)
    schedule: Mapped[str | None] = mapped_column(String(60))  # p.ej. "semanal" para automatizaciones
    created_at: Mapped[datetime] = _ts()


class SearchResult(Base):
    __tablename__ = "search_results"
    id: Mapped[int] = mapped_column(primary_key=True)
    search_id: Mapped[int] = mapped_column(ForeignKey("territorial_searches.id", ondelete="CASCADE"), index=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    distance_m: Mapped[float | None] = mapped_column(Float)
    is_new: Mapped[bool] = mapped_column(Boolean, default=False)


class DiagnosisFinding(Base):
    __tablename__ = "diagnosis_findings"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    area: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text)
    classification: Mapped[str] = mapped_column(String(40))  # necesidad_comprobada | oportunidad_inferida | pendiente_validacion
    evidence: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(40), default="reglas")  # reglas | ia | diagnostico_directo
    source_url: Mapped[str | None] = mapped_column(String(600))
    rule_id: Mapped[str | None] = mapped_column(String(60))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = _ts()
    company: Mapped[Company] = relationship(back_populates="findings")


# ───────────────────────── Curricular ─────────────────────────
class Institution(Base):
    __tablename__ = "institutions"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(300))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    schools: Mapped[list["School"]] = relationship(back_populates="institution", cascade="all, delete-orphan")


class School(Base):
    __tablename__ = "schools"
    id: Mapped[int] = mapped_column(primary_key=True)
    institution_id: Mapped[int] = mapped_column(ForeignKey("institutions.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(300))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    institution: Mapped[Institution] = relationship(back_populates="schools")
    careers: Mapped[list["Career"]] = relationship(back_populates="school", cascade="all, delete-orphan")


class Career(Base):
    __tablename__ = "careers"
    id: Mapped[int] = mapped_column(primary_key=True)
    school_id: Mapped[int | None] = mapped_column(ForeignKey("schools.id", ondelete="SET NULL"))
    name: Mapped[str] = mapped_column(String(300), index=True)
    code: Mapped[str | None] = mapped_column(String(40))
    degree_level: Mapped[str | None] = mapped_column(String(60))  # técnico, profesional, etc.
    total_semesters: Mapped[int] = mapped_column(Integer, default=8)
    areas: Mapped[list | None] = mapped_column(JSON)  # áreas disciplinares (editable)
    graduate_profile: Mapped[str | None] = mapped_column(Text)
    practice_requirements: Mapped[str | None] = mapped_column(Text)
    approved: Mapped[bool] = mapped_column(Boolean, default=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = _ts()
    school: Mapped[School | None] = relationship(back_populates="careers")
    subjects: Mapped[list["Subject"]] = relationship(back_populates="career", cascade="all, delete-orphan",
                                                     order_by="Subject.semester")
    competencies: Mapped[list["Competency"]] = relationship(back_populates="career", cascade="all, delete-orphan")


class Competency(Base):
    __tablename__ = "competencies"
    id: Mapped[int] = mapped_column(primary_key=True)
    career_id: Mapped[int] = mapped_column(ForeignKey("careers.id", ondelete="CASCADE"), index=True)
    code: Mapped[str | None] = mapped_column(String(40))
    text: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(30), default="especifica")
    document_id: Mapped[int | None] = mapped_column(ForeignKey("curriculum_documents.id", ondelete="SET NULL"))
    embedding: Mapped[list | None] = mapped_column(EmbeddingVector(DIM))
    career: Mapped[Career] = relationship(back_populates="competencies")


class Subject(Base):
    __tablename__ = "subjects"
    id: Mapped[int] = mapped_column(primary_key=True)
    career_id: Mapped[int] = mapped_column(ForeignKey("careers.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(300))
    code: Mapped[str | None] = mapped_column(String(40))
    semester: Mapped[int | None] = mapped_column(Integer)
    description: Mapped[str | None] = mapped_column(Text)
    knowledge: Mapped[list | None] = mapped_column(JSON)  # conocimientos técnicos
    competency_codes: Mapped[list | None] = mapped_column(JSON)
    document_id: Mapped[int | None] = mapped_column(ForeignKey("curriculum_documents.id", ondelete="SET NULL"))
    embedding: Mapped[list | None] = mapped_column(EmbeddingVector(DIM))
    career: Mapped[Career] = relationship(back_populates="subjects")
    units: Mapped[list["LearningUnit"]] = relationship(back_populates="subject", cascade="all, delete-orphan")
    outcomes: Mapped[list["LearningOutcome"]] = relationship(back_populates="subject", cascade="all, delete-orphan")


class LearningUnit(Base):
    __tablename__ = "learning_units"
    id: Mapped[int] = mapped_column(primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(300))
    position: Mapped[int] = mapped_column(Integer, default=0)
    subject: Mapped[Subject] = relationship(back_populates="units")


class LearningOutcome(Base):
    __tablename__ = "learning_outcomes"
    id: Mapped[int] = mapped_column(primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), index=True)
    unit_id: Mapped[int | None] = mapped_column(ForeignKey("learning_units.id", ondelete="SET NULL"))
    text: Mapped[str] = mapped_column(Text)
    bloom_level: Mapped[int | None] = mapped_column(Integer)
    embedding: Mapped[list | None] = mapped_column(EmbeddingVector(DIM))
    subject: Mapped[Subject] = relationship(back_populates="outcomes")


class CurriculumDocument(Base):
    __tablename__ = "curriculum_documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(300))
    stored_path: Mapped[str] = mapped_column(String(600))
    mime: Mapped[str | None] = mapped_column(String(120))
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    doc_type: Mapped[str | None] = mapped_column(String(60))  # malla, programa, perfil_egreso, ...
    status: Mapped[str] = mapped_column(String(30), default="subido")  # subido|procesado|en_revision|aprobado|error|rechazado
    extracted_text: Mapped[str | None] = mapped_column(Text)
    pages: Mapped[int | None] = mapped_column(Integer)
    extraction: Mapped[dict | None] = mapped_column(JSON)  # borrador editable
    extraction_method: Mapped[str | None] = mapped_column(String(40))
    error: Mapped[str | None] = mapped_column(Text)
    career_id: Mapped[int | None] = mapped_column(ForeignKey("careers.id", ondelete="SET NULL"))
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = _ts()


class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("curriculum_documents.id", ondelete="CASCADE"), index=True)
    career_id: Mapped[int | None] = mapped_column(ForeignKey("careers.id", ondelete="SET NULL"), index=True)
    page: Mapped[int | None] = mapped_column(Integer)
    position: Mapped[int] = mapped_column(Integer, default=0)
    text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list | None] = mapped_column(EmbeddingVector(DIM))


# ───────────────────────── Análisis y oportunidades ─────────────────────────
class CompatibilityAnalysis(Base):
    __tablename__ = "compatibility_analyses"
    __table_args__ = (UniqueConstraint("company_id", "career_id", name="uq_company_career"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    career_id: Mapped[int] = mapped_column(ForeignKey("careers.id", ondelete="CASCADE"), index=True)
    score: Mapped[float] = mapped_column(Float)
    level: Mapped[str] = mapped_column(String(20))
    factors: Mapped[list] = mapped_column(JSON)
    weights: Mapped[dict] = mapped_column(JSON)
    justification: Mapped[str] = mapped_column(Text)
    related: Mapped[dict] = mapped_column(JSON)
    evidence: Mapped[list] = mapped_column(JSON)
    limitations: Mapped[list] = mapped_column(JSON)
    need_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = _ts()


class Opportunity(Base):
    __tablename__ = "opportunities"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    career_id: Mapped[int | None] = mapped_column(ForeignKey("careers.id", ondelete="CASCADE"), index=True)
    category: Mapped[str] = mapped_column(String(40), index=True)
    stage: Mapped[str] = mapped_column(String(30))  # inicial | intermedio | avanzado | practica
    semester: Mapped[int | None] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(300))
    problem: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    details: Mapped[dict] = mapped_column(JSON)
    complexity: Mapped[str] = mapped_column(String(20), default="media")
    generated_by: Mapped[str] = mapped_column(String(20), default="reglas")
    finding_id: Mapped[int | None] = mapped_column(ForeignKey("diagnosis_findings.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = _ts()


class Challenge(Base):
    __tablename__ = "challenges"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id", ondelete="SET NULL"))
    problem: Mapped[str] = mapped_column(String(400))
    description: Mapped[str | None] = mapped_column(Text)
    career_id: Mapped[int | None] = mapped_column(ForeignKey("careers.id", ondelete="SET NULL"))
    semester: Mapped[int | None] = mapped_column(Integer)
    subject: Mapped[str | None] = mapped_column(String(300))
    competencies: Mapped[str | None] = mapped_column(Text)
    linkage_type: Mapped[str] = mapped_column(String(40))
    priority: Mapped[str] = mapped_column(String(10), default="media")
    status: Mapped[str] = mapped_column(String(30), default="detectado", index=True)
    identified_at: Mapped[date] = mapped_column(Date, default=lambda: utcnow().date())
    responsible_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    observations: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = _ts()


# ───────────────────────── CRM ─────────────────────────
class Contact(Base):
    __tablename__ = "contacts"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    position: Mapped[str | None] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(80))
    notes: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(60), default="registro_manual")
    created_at: Mapped[datetime] = _ts()
    company: Mapped[Company] = relationship(back_populates="contacts")


class Interaction(Base):
    __tablename__ = "interactions"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30))  # reunion | llamada | correo | nota | acuerdo
    occurred_at: Mapped[datetime] = _ts()
    summary: Mapped[str] = mapped_column(Text)
    agreements: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = _ts()


class FollowUp(Base):
    __tablename__ = "follow_ups"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    due_date: Mapped[date] = mapped_column(Date)
    description: Mapped[str] = mapped_column(Text)
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    assigned_to: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = _ts()


class Attachment(Base):
    __tablename__ = "attachments"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(String(300))
    stored_path: Mapped[str] = mapped_column(String(600))
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = _ts()


class Report(Base):
    __tablename__ = "reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    file_path: Mapped[str] = mapped_column(String(600))
    options: Mapped[dict | None] = mapped_column(JSON)
    generated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = _ts()
