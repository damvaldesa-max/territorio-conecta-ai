"""Procesamiento, aprobación e indexación de documentos curriculares."""
import logging
import uuid
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import utcnow
from app.models import (Career, Competency, CurriculumDocument, DocumentChunk, Institution, LearningOutcome,
                        LearningUnit, School, Subject)
from app.services.curriculum.extract import ALLOWED, extract
from app.services.curriculum.parser import parse_document, parse_with_llm
from app.services.embeddings import cosine, embed_one, embed_texts
from app.services.events import audit
from app.services.llm import LLMUnavailable
from app.services.taxonomy import bloom_level, infer_career_areas, normalize

log = logging.getLogger("curricular")

CHUNK_CHARS = 1100
CHUNK_OVERLAP = 150


def save_upload(db: Session, content: bytes, filename: str, user_id: int | None, doc_type: str | None = None,
                career_id: int | None = None) -> CurriculumDocument:
    s = get_settings()
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED:
        raise ValueError(f"Formato no soportado ({ext}). Formatos aceptados: PDF, DOCX, XLSX, CSV.")
    if len(content) > s.max_upload_mb * 1024 * 1024:
        raise ValueError(f"El archivo supera el máximo de {s.max_upload_mb} MB")
    folder = s.storage_dir / "curriculum"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{uuid.uuid4().hex}{ext}"
    path.write_bytes(content)
    doc = CurriculumDocument(filename=Path(filename).name, stored_path=str(path), mime=ALLOWED[ext],
                             size_bytes=len(content), doc_type=doc_type, uploaded_by=user_id, career_id=career_id)
    db.add(doc)
    db.commit()
    return doc


def process_document(db: Session, doc: CurriculumDocument, method: str = "auto", user_id: int | None = None) -> CurriculumDocument:
    """Extrae texto y genera el borrador estructurado. Queda 'en_revision' hasta aprobación."""
    content = Path(doc.stored_path).read_bytes()
    try:
        ex = extract(content, doc.filename)
    except Exception as e:  # noqa: BLE001
        doc.status, doc.error = "error", f"No fue posible leer el documento: {e}"
        db.commit()
        return doc
    doc.extracted_text = ex.text
    doc.pages = len(ex.pages)
    hint = db.get(Career, doc.career_id).name if doc.career_id else None
    draft, used = None, "reglas"
    llm_note = None
    if method in ("auto", "ia"):
        try:
            draft = parse_with_llm(ex.text)
            used = "ia"
        except (LLMUnavailable, ValueError) as e:
            llm_note = str(e)
            if method == "ia":
                doc.status, doc.error = "error", f"Extracción con IA no disponible: {e}"
                db.commit()
                return doc
    if draft is None:
        draft = parse_document(ex.text, ex.tables, hint)
    draft["warnings"] = list(ex.warnings) + list(draft.get("warnings", []))
    if llm_note and method == "auto":
        draft["warnings"].append(f"Se usó extracción por reglas ({llm_note}).")
    if hint:
        for c in draft["careers"]:
            if c["name"] == "Carrera sin identificar":
                c["name"] = hint
    doc.extraction = draft
    doc.extraction_method = used
    doc.doc_type = doc.doc_type or draft.get("doc_type")
    doc.status = "en_revision"
    doc.error = None
    audit(db, user_id, "documento.procesado", "documento", doc.id, {"metodo": used, "archivo": doc.filename})
    db.commit()
    return doc


def _get_or_create_institution(db: Session) -> Institution:
    inst = db.scalar(select(Institution).where(Institution.is_demo.is_(False)))
    if not inst:
        inst = Institution(name=get_settings().institution_name)
        db.add(inst)
        db.flush()
    return inst


def _chunks(pages: list[str]) -> list[tuple[int, str]]:
    out = []
    for pno, page in enumerate(pages, start=1):
        t = " ".join(page.split())
        i = 0
        while i < len(t):
            out.append((pno, t[i:i + CHUNK_CHARS]))
            i += CHUNK_CHARS - CHUNK_OVERLAP
    return [c for c in out if len(c[1]) > 40]


def approve_document(db: Session, doc: CurriculumDocument, extraction: dict, user_id: int | None) -> dict:
    """Aplica el borrador revisado a la base curricular y genera los índices semánticos."""
    if not extraction.get("careers"):
        raise ValueError("La extracción no contiene carreras")
    inst = _get_or_create_institution(db)
    school = None
    if extraction.get("school"):
        school = db.scalar(select(School).where(School.name == extraction["school"], School.institution_id == inst.id))
        if not school:
            school = School(institution_id=inst.id, name=extraction["school"])
            db.add(school)
            db.flush()
    summary = {"carreras": [], "asignaturas": 0, "competencias": 0, "resultados": 0}
    first_career = None
    for cdata in extraction["careers"]:
        name = (cdata.get("name") or "").strip()
        if not name or name == "Carrera sin identificar":
            raise ValueError("Todas las carreras deben tener nombre antes de aprobar")
        career = next((c for c in db.scalars(select(Career).where(Career.is_demo.is_(False)))
                       if normalize(c.name) == normalize(name)), None)
        if not career:
            career = Career(name=name, school_id=school.id if school else None)
            db.add(career)
        first_career = first_career or career
        for f in ("code", "degree_level", "graduate_profile", "practice_requirements"):
            if cdata.get(f):
                setattr(career, f, cdata[f])
        if cdata.get("total_semesters"):
            career.total_semesters = max(career.total_semesters or 0, int(cdata["total_semesters"]))
        career.approved = True
        if not career.areas:
            career.areas = infer_career_areas(name, career.graduate_profile or "")
        db.flush()
        summary["carreras"].append(name)
        comp_texts = []
        for comp in cdata.get("competencies", []):
            if not comp.get("text"):
                continue
            exists = db.scalar(select(Competency).where(Competency.career_id == career.id, Competency.text == comp["text"]))
            if not exists:
                obj = Competency(career_id=career.id, code=comp.get("code"), text=comp["text"],
                                 kind=comp.get("kind") or "especifica", document_id=doc.id)
                db.add(obj)
                comp_texts.append(obj)
                summary["competencias"] += 1
        for sdata in cdata.get("subjects", []):
            if not sdata.get("name"):
                continue
            subj = db.scalar(select(Subject).where(Subject.career_id == career.id, Subject.name == sdata["name"]))
            if not subj:
                subj = Subject(career_id=career.id, name=sdata["name"])
                db.add(subj)
            subj.code = sdata.get("code") or subj.code
            subj.semester = sdata.get("semester") or subj.semester
            subj.description = sdata.get("description") or subj.description
            subj.knowledge = sdata.get("knowledge") or subj.knowledge
            subj.competency_codes = sdata.get("competency_codes") or subj.competency_codes
            subj.document_id = doc.id
            db.flush()
            summary["asignaturas"] += 1
            existing_outcomes = {o.text for o in subj.outcomes}
            for pos, u in enumerate(sdata.get("units", [])):
                unit = LearningUnit(subject_id=subj.id, name=u["name"], position=pos)
                db.add(unit)
                db.flush()
                for o in u.get("outcomes", []):
                    if o and o not in existing_outcomes:
                        db.add(LearningOutcome(subject_id=subj.id, unit_id=unit.id, text=o, bloom_level=bloom_level(o)))
                        existing_outcomes.add(o)
                        summary["resultados"] += 1
            for o in sdata.get("outcomes", []):
                if o and o not in existing_outcomes:
                    db.add(LearningOutcome(subject_id=subj.id, text=o, bloom_level=bloom_level(o)))
                    existing_outcomes.add(o)
                    summary["resultados"] += 1
    db.flush()
    reindex_careers(db, {c.id for c in db.scalars(select(Career).where(Career.approved.is_(True)))
                         if c.name in summary["carreras"]})
    # Fragmentos del documento para RAG con referencia a página
    db.execute(DocumentChunk.__table__.delete().where(DocumentChunk.document_id == doc.id))
    pages = Path(doc.stored_path).exists() and extract(Path(doc.stored_path).read_bytes(), doc.filename).pages or []
    chunks = _chunks(pages)
    if chunks:
        vecs = embed_texts([c[1] for c in chunks])
        for i, ((page, t), v) in enumerate(zip(chunks, vecs)):
            db.add(DocumentChunk(document_id=doc.id, career_id=first_career.id if first_career else None,
                                 page=page, position=i, text=t, embedding=v))
    doc.extraction = extraction
    doc.status = "aprobado"
    doc.reviewed_by = user_id
    doc.reviewed_at = utcnow()
    doc.career_id = doc.career_id or (first_career.id if first_career else None)
    summary["fragmentos_indexados"] = len(chunks)
    audit(db, user_id, "documento.aprobado", "documento", doc.id, summary)
    db.commit()
    return summary


def reindex_careers(db: Session, career_ids: set[int] | None = None) -> int:
    """Recalcula embeddings de asignaturas, competencias y resultados de aprendizaje."""
    q = select(Career)
    if career_ids is not None:
        q = q.where(Career.id.in_(career_ids))
    n = 0
    for career in db.scalars(q):
        comps = list(career.competencies)
        if comps:
            for c, v in zip(comps, embed_texts([c.text for c in comps])):
                c.embedding = v
        subs = list(career.subjects)
        if subs:
            texts = [" ".join(filter(None, [s.name, s.description, " ".join(s.knowledge or []),
                                            " ".join(o.text for o in s.outcomes)])) for s in subs]
            for s, v in zip(subs, embed_texts(texts)):
                s.embedding = v
            outs = [o for s in subs for o in s.outcomes]
            if outs:
                for o, v in zip(outs, embed_texts([o.text for o in outs])):
                    o.embedding = v
        n += 1
    db.commit()
    return n


def semantic_search(db: Session, query: str, career_id: int | None = None, limit: int = 8) -> list[dict]:
    """Recupera fragmentos curriculares relevantes con referencia al documento de origen."""
    qv = embed_one(query, "query")
    s = get_settings()
    results = []
    if s.is_postgres:
        sql = ("SELECT c.id, c.text, c.page, c.document_id, d.filename, 1 - (c.embedding <=> CAST(:q AS vector)) AS sim "
               "FROM document_chunks c JOIN curriculum_documents d ON d.id = c.document_id "
               "WHERE d.status = 'aprobado' AND (CAST(:cid AS INTEGER) IS NULL OR c.career_id = CAST(:cid AS INTEGER)) "
               "ORDER BY c.embedding <=> CAST(:q AS vector) LIMIT :lim")
        rows = db.execute(text(sql), {"q": str(qv), "cid": career_id, "lim": limit}).all()
        results = [{"chunk_id": r.id, "text": r.text, "page": r.page, "document_id": r.document_id,
                    "filename": r.filename, "similarity": round(float(r.sim), 4)} for r in rows]
    else:
        q = select(DocumentChunk, CurriculumDocument.filename).join(
            CurriculumDocument, CurriculumDocument.id == DocumentChunk.document_id).where(
            CurriculumDocument.status == "aprobado")
        if career_id:
            q = q.where(DocumentChunk.career_id == career_id)
        scored = [(cosine(qv, ch.embedding), ch, fn) for ch, fn in db.execute(q).all()]
        scored.sort(key=lambda x: -x[0])
        results = [{"chunk_id": ch.id, "text": ch.text, "page": ch.page, "document_id": ch.document_id,
                    "filename": fn, "similarity": round(sim, 4)} for sim, ch, fn in scored[:limit]]
    # Resultados de aprendizaje y competencias (estructura aprobada)
    outcomes = []
    oq = select(LearningOutcome, Subject, Career).join(Subject, Subject.id == LearningOutcome.subject_id).join(
        Career, Career.id == Subject.career_id).where(Career.approved.is_(True))
    if career_id:
        oq = oq.where(Career.id == career_id)
    for o, sub, car in db.execute(oq).all():
        outcomes.append((cosine(qv, o.embedding), {"type": "resultado_aprendizaje", "text": o.text,
                                                   "subject": sub.name, "semester": sub.semester,
                                                   "career": car.name, "document_id": sub.document_id}))
    outcomes.sort(key=lambda x: -x[0])
    return results + [dict(r, similarity=round(s_, 4)) for s_, r in outcomes[:limit] if s_ > 0]
