from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import serializers as S
from app.core.db import SessionLocal, get_db
from app.core.security import require
from app.models import Career, CurriculumDocument, Institution, School, Subject
from app.schemas import CareerUpdate, ExtractionUpdate, SemanticQuery
from app.services.curriculum.ingest import (approve_document, process_document, reindex_careers, save_upload,
                                            semantic_search)
from app.services.events import audit
from app.services.llm import LLMUnavailable, complete_json, llm_status
from app.services.taxonomy import AREA_LABELS

router = APIRouter(prefix="/curriculum", tags=["gestión curricular"])


def _process_bg(doc_id: int, method: str, user_id: int):
    db = SessionLocal()
    try:
        doc = db.get(CurriculumDocument, doc_id)
        if doc:
            process_document(db, doc, method, user_id)
    finally:
        db.close()


@router.post("/documents", status_code=201)
async def upload(bg: BackgroundTasks, file: UploadFile = File(...), doc_type: str | None = Form(None),
                 career_id: int | None = Form(None), method: str = Form("auto"), db: Session = Depends(get_db),
                 user=Depends(require("curriculum.manage"))):
    if method not in ("auto", "reglas", "ia"):
        raise HTTPException(400, "Método no válido")
    content = await file.read()
    try:
        doc = save_upload(db, content, file.filename or "documento", user.id, doc_type, career_id)
    except ValueError as e:
        raise HTTPException(400, str(e))
    doc.status = "procesando"
    db.commit()
    bg.add_task(_process_bg, doc.id, method, user.id)
    return S.document(doc)


@router.get("/documents")
def list_docs(db: Session = Depends(get_db), _=Depends(require("curriculum.read"))):
    return [S.document(d) for d in db.scalars(select(CurriculumDocument).order_by(CurriculumDocument.created_at.desc()))]


def _doc(db, doc_id) -> CurriculumDocument:
    d = db.get(CurriculumDocument, doc_id)
    if not d:
        raise HTTPException(404, "Documento no encontrado")
    return d


@router.get("/documents/{doc_id}")
def get_doc(doc_id: int, db: Session = Depends(get_db), _=Depends(require("curriculum.read"))):
    return S.document(_doc(db, doc_id), full=True)


@router.get("/documents/{doc_id}/file")
def doc_file(doc_id: int, db: Session = Depends(get_db), _=Depends(require("curriculum.read"))):
    d = _doc(db, doc_id)
    return FileResponse(d.stored_path, filename=d.filename, media_type=d.mime)


@router.post("/documents/{doc_id}/process")
def reprocess(doc_id: int, method: str = "auto", db: Session = Depends(get_db), user=Depends(require("curriculum.manage"))):
    d = process_document(db, _doc(db, doc_id), method, user.id)
    return S.document(d, full=True)


@router.put("/documents/{doc_id}/extraction")
def save_extraction(doc_id: int, body: ExtractionUpdate, db: Session = Depends(get_db),
                    user=Depends(require("curriculum.manage"))):
    d = _doc(db, doc_id)
    if not isinstance(body.extraction.get("careers"), list):
        raise HTTPException(400, "La extracción debe contener una lista 'careers'")
    d.extraction = body.extraction
    if d.status not in ("aprobado",):
        d.status = "en_revision"
    db.commit()
    return S.document(d, full=True)


@router.post("/documents/{doc_id}/approve")
def approve(doc_id: int, db: Session = Depends(get_db), user=Depends(require("curriculum.manage"))):
    d = _doc(db, doc_id)
    if not d.extraction:
        raise HTTPException(409, "El documento aún no tiene extracción para aprobar")
    try:
        summary = approve_document(db, d, d.extraction, user.id)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"document": S.document(d), "summary": summary}


@router.post("/documents/{doc_id}/reject")
def reject(doc_id: int, db: Session = Depends(get_db), user=Depends(require("curriculum.manage"))):
    d = _doc(db, doc_id)
    d.status = "rechazado"
    audit(db, user.id, "documento.rechazado", "documento", d.id, emit=False)
    db.commit()
    return S.document(d)


@router.get("/tree")
def tree(db: Session = Depends(get_db), _=Depends(require("curriculum.read"))):
    out = []
    for inst in db.scalars(select(Institution)):
        out.append({"id": inst.id, "name": inst.name, "is_demo": inst.is_demo, "schools": [
            {"id": s.id, "name": s.name, "careers": [_career_brief(c) for c in s.careers]} for s in inst.schools]})
    orphans = list(db.scalars(select(Career).where(Career.school_id.is_(None))))
    if orphans:
        out.append({"id": None, "name": "Sin escuela asignada", "is_demo": False,
                    "schools": [{"id": None, "name": "Sin escuela", "careers": [_career_brief(c) for c in orphans]}]})
    return out


def _career_brief(c: Career) -> dict:
    return {"id": c.id, "name": c.name, "approved": c.approved, "is_demo": c.is_demo,
            "total_semesters": c.total_semesters, "subjects": len(c.subjects), "competencies": len(c.competencies),
            "areas": c.areas or []}


@router.get("/careers")
def careers(db: Session = Depends(get_db), _=Depends(require("curriculum.read"))):
    return [_career_brief(c) for c in db.scalars(select(Career).order_by(Career.name))]


@router.get("/careers/{career_id}")
def career(career_id: int, db: Session = Depends(get_db), _=Depends(require("curriculum.read"))):
    c = db.get(Career, career_id)
    if not c:
        raise HTTPException(404, "Carrera no encontrada")
    return {**_career_brief(c), "code": c.code, "degree_level": c.degree_level, "graduate_profile": c.graduate_profile,
            "practice_requirements": c.practice_requirements, "area_labels": AREA_LABELS,
            "competencies": [{"id": k.id, "code": k.code, "text": k.text, "kind": k.kind, "document_id": k.document_id}
                             for k in c.competencies],
            "semesters": _by_semester(c.subjects)}


def _by_semester(subjects: list[Subject]) -> list[dict]:
    groups: dict = {}
    for s in subjects:
        groups.setdefault(s.semester or 0, []).append({
            "id": s.id, "name": s.name, "code": s.code, "description": s.description, "knowledge": s.knowledge or [],
            "document_id": s.document_id, "competency_codes": s.competency_codes or [],
            "units": [{"id": u.id, "name": u.name} for u in sorted(s.units, key=lambda u: u.position)],
            "outcomes": [{"id": o.id, "text": o.text, "bloom_level": o.bloom_level, "unit_id": o.unit_id}
                         for o in s.outcomes]})
    return [{"semester": k or None, "subjects": v} for k, v in sorted(groups.items())]


@router.patch("/careers/{career_id}")
def update_career(career_id: int, body: CareerUpdate, db: Session = Depends(get_db),
                  user=Depends(require("curriculum.manage"))):
    c = db.get(Career, career_id)
    if not c:
        raise HTTPException(404, "Carrera no encontrada")
    if body.areas and any(a not in AREA_LABELS for a in body.areas):
        raise HTTPException(400, "Área disciplinar no válida")
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(c, k, v)
    audit(db, user.id, "carrera.actualizada", "carrera", c.id, emit=False)
    db.commit()
    return career(career_id, db)


@router.post("/reindex")
def reindex(db: Session = Depends(get_db), _=Depends(require("curriculum.manage"))):
    return {"carreras_reindexadas": reindex_careers(db)}


@router.post("/search")
def search(body: SemanticQuery, db: Session = Depends(get_db), _=Depends(require("curriculum.read"))):
    return semantic_search(db, body.query, body.career_id, body.limit)


ANSWER_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["answer", "citations"],
                 "properties": {"answer": {"type": "string"},
                                "citations": {"type": "array", "items": {"type": "string"}}}}


@router.post("/ask")
def ask(body: SemanticQuery, db: Session = Depends(get_db), _=Depends(require("curriculum.read"))):
    """RAG curricular: recupera fragmentos y, si hay IA configurada, redacta una respuesta citada."""
    ctx = semantic_search(db, body.query, body.career_id, body.limit)
    if not llm_status()["configured"]:
        return {"answer": None, "mode": "solo_recuperacion",
                "note": "IA generativa no configurada: se muestran los fragmentos más relevantes.", "context": ctx}
    lines = [f"[{i + 1}] ({c.get('filename') or c.get('subject')}, p.{c.get('page', '-')}) {c['text']}"
             for i, c in enumerate(ctx)]
    try:
        data = complete_json(f"Pregunta: {body.query}\n\nResponde usando SOLO estos fragmentos curriculares y cita "
                             f"los números entre corchetes. Si no hay información suficiente, dilo.\n\n" + "\n".join(lines),
                             ANSWER_SCHEMA, max_tokens=4000)
    except LLMUnavailable as e:
        return {"answer": None, "mode": "solo_recuperacion", "note": str(e), "context": ctx}
    return {**data, "mode": "rag", "context": ctx}
