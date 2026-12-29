"""Oportunidades, banco de desafíos, análisis global e informes."""
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import serializers as S
from app.core.config import get_settings
from app.core.db import get_db, utcnow
from app.core.security import require
from app.models import Career, Challenge, CompatibilityAnalysis, Company, Opportunity, Report
from app.schemas import ChallengeIn, ChallengeUpdate
from app.services.curriculum.ingest import semantic_search
from app.services.events import audit
from app.services.opportunities import CATEGORIES, STAGES, LLMUnavailable, enrich_with_ai
from app.services.reports.pdf import generate_report, render_pdf

router = APIRouter(tags=["vinculación"])


@router.get("/opportunities")
def opportunities(category: str | None = None, stage: str | None = None, career_id: int | None = None,
                  company_id: int | None = None, limit: int = 500, db: Session = Depends(get_db),
                  _=Depends(require("challenges.read"))):
    q = select(Opportunity, Company.name).join(Company, Company.id == Opportunity.company_id)
    if category:
        q = q.where(Opportunity.category.in_(category.split(",")))
    if stage:
        q = q.where(Opportunity.stage == stage)
    if career_id:
        q = q.where(Opportunity.career_id == career_id)
    if company_id:
        q = q.where(Opportunity.company_id == company_id)
    rows = db.execute(q.order_by(Opportunity.created_at.desc()).limit(limit)).all()
    return [{**S.opportunity(o), "company_name": n} for o, n in rows]


@router.get("/opportunities/meta")
def opp_meta():
    return {"categories": CATEGORIES, "stages": STAGES}


@router.post("/opportunities/{oid}/enrich-ai")
def enrich_opp(oid: int, db: Session = Depends(get_db), user=Depends(require("analysis.run"))):
    o = db.get(Opportunity, oid)
    if not o:
        raise HTTPException(404, "Oportunidad no encontrada")
    ctx = semantic_search(db, f"{o.title}. {o.problem}", o.career_id, 6)
    try:
        enrich_with_ai(db, o, ctx)
    except LLMUnavailable as e:
        raise HTTPException(503, str(e))
    audit(db, user.id, "oportunidad.enriquecida_ia", "oportunidad", o.id, emit=False)
    db.commit()
    return S.opportunity(o)


@router.post("/opportunities/{oid}/to-challenge", status_code=201)
def opp_to_challenge(oid: int, db: Session = Depends(get_db), user=Depends(require("challenges.write"))):
    o = db.get(Opportunity, oid)
    if not o:
        raise HTTPException(404, "Oportunidad no encontrada")
    existing = db.scalar(select(Challenge).where(Challenge.opportunity_id == oid))
    if existing:
        raise HTTPException(409, f"La oportunidad ya está en el banco de desafíos (id {existing.id})")
    det = o.details or {}
    ch = Challenge(company_id=o.company_id, opportunity_id=o.id, problem=o.title[:400],
                   description=f"{o.problem}\n\n{o.description}", career_id=o.career_id, semester=o.semester,
                   subject=", ".join(x["nombre"] for x in det.get("asignaturas", [])) or None,
                   competencies="; ".join(det.get("competencias", [])) or None, linkage_type=o.category,
                   priority="media", status="detectado", responsible_user_id=user.id,
                   observations="Pendiente de validar: " + "; ".join(det.get("pendiente_validar", [])))
    db.add(ch)
    db.flush()
    audit(db, user.id, "desafio.creado", "desafio", ch.id, {"empresa_id": o.company_id})
    db.commit()
    return S.challenge(ch)


# ───── Banco de desafíos
def _challenge_rows(db, q):
    rows = db.execute(q.join(Company, Company.id == Challenge.company_id).outerjoin(Career, Career.id == Challenge.career_id)
                      .add_columns(Company.name, Career.name)).all()
    return [S.challenge(ch, cn, kn) for ch, cn, kn in rows]


@router.get("/challenges")
def challenges(status: str | None = None, career_id: int | None = None, priority: str | None = None,
               linkage_type: str | None = None, company_id: int | None = None, semester: int | None = None,
               q: str | None = None, db: Session = Depends(get_db), _=Depends(require("challenges.read"))):
    stmt = select(Challenge)
    if status:
        stmt = stmt.where(Challenge.status.in_(status.split(",")))
    for col, val in ((Challenge.career_id, career_id), (Challenge.priority, priority), (Challenge.company_id, company_id),
                     (Challenge.linkage_type, linkage_type), (Challenge.semester, semester)):
        if val:
            stmt = stmt.where(col == val)
    if q:
        stmt = stmt.where(Challenge.problem.ilike(f"%{q}%"))
    return _challenge_rows(db, stmt.order_by(Challenge.updated_at.desc()))


@router.post("/challenges", status_code=201)
def create_challenge(body: ChallengeIn, db: Session = Depends(get_db), user=Depends(require("challenges.write"))):
    if not db.get(Company, body.company_id):
        raise HTTPException(404, "Empresa no encontrada")
    data = body.model_dump(exclude_none=True)
    ch = Challenge(**data)
    if not ch.responsible_user_id:
        ch.responsible_user_id = user.id
    db.add(ch)
    db.flush()
    audit(db, user.id, "desafio.creado", "desafio", ch.id, {"empresa_id": body.company_id})
    db.commit()
    return S.challenge(ch)


@router.patch("/challenges/{chid}")
def update_challenge(chid: int, body: ChallengeUpdate, db: Session = Depends(get_db),
                     user=Depends(require("challenges.write"))):
    ch = db.get(Challenge, chid)
    if not ch:
        raise HTTPException(404, "Desafío no encontrado")
    if user.role == "docente" and body.status in ("aprobado", "en_negociacion", "descartado"):
        raise HTTPException(403, "Solo coordinación puede aprobar, negociar o descartar desafíos")
    old = ch.status
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(ch, k, v)
    ch.updated_at = utcnow()
    if body.status and body.status != old:
        audit(db, user.id, "desafio.estado_cambiado", "desafio", ch.id, {"de": old, "a": body.status})
    db.commit()
    return S.challenge(ch)


@router.delete("/challenges/{chid}", status_code=204)
def delete_challenge(chid: int, db: Session = Depends(get_db), user=Depends(require("crm.write"))):
    ch = db.get(Challenge, chid)
    if ch:
        audit(db, user.id, "desafio.eliminado", "desafio", chid, emit=False)
        db.delete(ch)
        db.commit()


# ───── Matriz de compatibilidad global
@router.get("/compatibility")
def compatibility_matrix(career_id: int | None = None, min_score: float = 0, db: Session = Depends(get_db),
                         _=Depends(require("companies.read"))):
    q = select(CompatibilityAnalysis, Company.name, Company.rubro, Company.comuna, Career.name, Career.is_demo).join(
        Company, Company.id == CompatibilityAnalysis.company_id).join(Career, Career.id == CompatibilityAnalysis.career_id
                                                                      ).where(CompatibilityAnalysis.score >= min_score)
    if career_id:
        q = q.where(CompatibilityAnalysis.career_id == career_id)
    rows = db.execute(q.order_by(CompatibilityAnalysis.score.desc())).all()
    return [{"company_id": a.company_id, "company_name": cn, "rubro": rb, "comuna": cm, "career_id": a.career_id,
             "career_name": kn, "career_is_demo": demo, "score": a.score, "level": a.level,
             "need_verified": a.need_verified, "semesters": a.related.get("semesters", []),
             "factors": {f["key"]: f["value"] for f in a.factors}} for a, cn, rb, cm, kn, demo in rows]


# ───── Informes
@router.get("/reports")
def list_reports(company_id: int | None = None, db: Session = Depends(get_db), _=Depends(require("reports.read"))):
    q = select(Report, Company.name).join(Company, Company.id == Report.company_id)
    if company_id:
        q = q.where(Report.company_id == company_id)
    return [{"id": r.id, "code": r.code, "company_id": r.company_id, "company_name": n, "created_at": S.iso(r.created_at),
             "generated_by": r.generated_by} for r, n in db.execute(q.order_by(Report.created_at.desc())).all()]


@router.post("/reports/{company_id}", status_code=201)
def create_report(company_id: int, db: Session = Depends(get_db), user=Depends(require("reports.generate"))):
    c = db.get(Company, company_id)
    if not c:
        raise HTTPException(404, "Empresa no encontrada")
    r = generate_report(db, c, user.id)
    return {"id": r.id, "code": r.code, "company_id": c.id, "created_at": S.iso(r.created_at)}


@router.get("/reports/{report_id}/file")
def report_file(report_id: int, db: Session = Depends(get_db), _=Depends(require("reports.read"))):
    r = db.get(Report, report_id)
    if not r or not Path(r.file_path).exists():
        raise HTTPException(404, "Informe no encontrado")
    return FileResponse(r.file_path, media_type="application/pdf", filename=f"{r.code}.pdf")


@router.get("/reports/preview/{company_id}")
def report_preview(company_id: int, db: Session = Depends(get_db), _=Depends(require("reports.read"))):
    """Vista previa: genera el PDF en memoria sin registrarlo como informe oficial."""
    c = db.get(Company, company_id)
    if not c:
        raise HTTPException(404, "Empresa no encontrada")
    tmp = get_settings().storage_dir / "previews" / f"preview-{company_id}.pdf"
    render_pdf(db, c, tmp, "VISTA PREVIA")
    return Response(tmp.read_bytes(), media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="vista-previa-{company_id}.pdf"'})
