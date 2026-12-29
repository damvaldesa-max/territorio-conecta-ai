"""Esquemas de entrada (validación Pydantic)."""
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

Role = Literal["administrador", "coordinador", "docente", "lector"]
ChallengeStatus = Literal["detectado", "pendiente_revision", "aprobado", "en_contacto", "en_negociacion",
                          "en_ejecucion", "finalizado", "descartado"]
LinkageStatus = Literal["identificada", "contactada", "en_conversacion", "vinculada", "descartada"]
Size = Literal["micro", "pequena", "mediana", "grande", "desconocido"]


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=200)
    password: str = Field(min_length=8, max_length=128)
    role: Role = "lector"


class UserUpdate(BaseModel):
    full_name: str | None = None
    role: Role | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)


class SearchRequest(BaseModel):
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    address: str | None = Field(default=None, max_length=300)
    comuna: str | None = Field(default=None, max_length=120)
    region: str | None = Field(default=None, max_length=120)
    radius_km: float = Field(default=2, gt=0, le=100)
    sources: list[str] | None = None
    include_comuna: bool = True  # sumar empresas de la comuna cuya dirección no se pudo ubicar
    name: str | None = Field(default=None, max_length=200)
    label: str | None = None
    schedule: str | None = Field(default=None, max_length=60)


class CompanyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=300)
    legal_name: str | None = None
    trade_name: str | None = None
    rut: str | None = Field(default=None, max_length=20)
    address: str | None = None
    comuna: str | None = None
    region: str | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    phone: str | None = None
    email: EmailStr | None = None
    website: str | None = None
    rubro: str | None = None
    activity: str | None = None
    products_services: str | None = None
    description: str | None = None
    size: Size | None = None
    size_source: str | None = None
    source_note: str | None = Field(default=None, description="Origen de la información ingresada")

    @field_validator("rut")
    @classmethod
    def _rut(cls, v):
        if v and not __import__("re").match(r"^\d{1,2}\.?\d{3}\.?\d{3}-[\dkK]$", v.strip()):
            raise ValueError("RUT con formato inválido (ej. 76.123.456-7)")
        return v.strip().replace(".", "").upper() if v else v


class CompanyUpdate(CompanyCreate):
    name: str | None = Field(default=None, min_length=2, max_length=300)
    linkage_status: LinkageStatus | None = None
    responsible_user_id: int | None = None
    verification_status: Literal["no_verificado", "parcialmente_verificado", "verificado"] | None = None


class FindingCreate(BaseModel):
    area: str
    title: str = Field(min_length=3, max_length=300)
    description: str | None = None
    evidence: str | None = Field(default=None, description="Ej.: reunión del 12-03 con gerente de operaciones")
    classification: Literal["necesidad_comprobada", "oportunidad_inferida", "pendiente_validacion"] = "necesidad_comprobada"


class ExtractionUpdate(BaseModel):
    extraction: dict


class CareerUpdate(BaseModel):
    name: str | None = None
    code: str | None = None
    degree_level: str | None = None
    total_semesters: int | None = Field(default=None, ge=1, le=16)
    areas: list[str] | None = None
    graduate_profile: str | None = None
    practice_requirements: str | None = None


class SemanticQuery(BaseModel):
    query: str = Field(min_length=3, max_length=1000)
    career_id: int | None = None
    limit: int = Field(default=8, ge=1, le=30)


class ChallengeIn(BaseModel):
    company_id: int
    problem: str = Field(min_length=3, max_length=400)
    description: str | None = None
    career_id: int | None = None
    semester: int | None = Field(default=None, ge=1, le=16)
    subject: str | None = None
    competencies: str | None = None
    linkage_type: str = "proyecto_academico"
    priority: Literal["alta", "media", "baja"] = "media"
    status: ChallengeStatus = "detectado"
    identified_at: date | None = None
    responsible_user_id: int | None = None
    observations: str | None = None
    opportunity_id: int | None = None


class ChallengeUpdate(BaseModel):
    problem: str | None = None
    description: str | None = None
    career_id: int | None = None
    semester: int | None = None
    subject: str | None = None
    competencies: str | None = None
    linkage_type: str | None = None
    priority: Literal["alta", "media", "baja"] | None = None
    status: ChallengeStatus | None = None
    responsible_user_id: int | None = None
    observations: str | None = None


class ContactIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    position: str | None = None
    email: EmailStr | None = None
    phone: str | None = None
    notes: str | None = None
    source: str = "registro_manual"


class InteractionIn(BaseModel):
    kind: Literal["reunion", "llamada", "correo", "nota", "acuerdo"]
    occurred_at: datetime | None = None
    summary: str = Field(min_length=2)
    agreements: str | None = None


class FollowUpIn(BaseModel):
    due_date: date
    description: str = Field(min_length=2)
    assigned_to: int | None = None


class FollowUpUpdate(BaseModel):
    done: bool | None = None
    due_date: date | None = None
    description: str | None = None


class WeightsIn(BaseModel):
    rubro_carrera: float = Field(ge=0, le=1)
    competencias_necesidades: float = Field(ge=0, le=1)
    resultados_proyectos: float = Field(ge=0, le=1)
    preparacion_curricular: float = Field(ge=0, le=1)
    viabilidad: float = Field(ge=0, le=1)
