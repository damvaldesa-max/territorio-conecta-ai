import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.api import serializers as S
from app.core.config import get_settings
from app.core.db import get_db, utcnow
from app.core.security import require
from app.models import (Attachment, Career, CompatibilityAnalysis, Company, CompanySource, Contact, DiagnosisFinding,
                        FollowUp, Interaction, Opportunity, SearchResult)
from app.schemas import (CompanyCreate, CompanyUpdate, ContactIn, FindingCreate, FollowUpIn, FollowUpUpdate,
                         InteractionIn)
from app.services import geo
from app.services.companies import (_set_field, enrich_from_website, find_duplicate, import_sii_nomina,
                                    make_dedupe_key, recompute_confidence)
from app.services.connectors.website import WebsiteError
from app.services.diagnosis import AREAS, run_diagnosis
from app.services.events import audit
from app.services.matching import analyze_company
from app.services.opportunities import generate_for_company
from app.services.taxonomy import RUBROS

router = APIRouter(prefix="/companies", tags=["empresas"])


def _get(db: Session, cid: int) -> Company:
    c = db.get(Company, cid)
    if not c:
        raise HTTPException(404, "Empresa no encontrada")
    return c


@router.get("")
def list_companies(
    q: str | None = None, rubro: str | None = None, size: str | None = None, comuna: str | None = None,
    region: str | None = None, has_contact: bool | None = None, linkage_status: str | None = None,
    verification_status: str | None = None, min_score: float | None = None, career_id: int | None = None,
    search_id: int | None = None, lat: float | None = None, lon: float | None = None, radius_km: float | None = None,
    limit: int = Query(200, le=2000), offset: int = 0, db: Session = Depends(get_db), _=Depends(require("companies.read")),
):
    stmt = select(Company)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Company.name.ilike(like), Company.legal_name.ilike(like), Company.rut.ilike(like),
                              Company.activity.ilike(like)))
    for col, val in ((Company.rubro, rubro), (Company.size, size), (Company.linkage_status, linkage_status),
                     (Company.verification_status, verification_status)):
        if val:
            stmt = stmt.where(col.in_(val.split(",")))
    if comuna:
        stmt = stmt.where(Company.comuna.ilike(f"%{comuna}%"))
    if region:
        stmt = stmt.where(Company.region.ilike(f"%{region}%"))
    if has_contact is not None:
        cond = or_(Company.phone.isnot(None), Company.email.isnot(None), Company.website.isnot(None))
        stmt = stmt.where(cond if has_contact else ~cond)
    distances: dict[int, float] = {}
    if search_id:
        rows = db.execute(select(SearchResult.company_id, SearchResult.distance_m).where(SearchResult.search_id == search_id)).all()
        distances = {cid: d for cid, d in rows}
        stmt = stmt.where(Company.id.in_(select(SearchResult.company_id).where(SearchResult.search_id == search_id)))
    if lat is not None and lon is not None and radius_km:
        la1, lo1, la2, lo2 = geo.bbox(lat, lon, radius_km * 1000)
        stmt = stmt.where(Company.lat.between(la1, la2), Company.lon.between(lo1, lo2))
    near = lat is not None and lon is not None and radius_km
    scores = select(CompatibilityAnalysis.company_id, func.max(CompatibilityAnalysis.score).label("top"))
    if career_id:
        scores = scores.where(CompatibilityAnalysis.career_id == career_id)
    if min_score is not None:
        top = scores.group_by(CompatibilityAnalysis.company_id).subquery()
        stmt = stmt.where(Company.id.in_(select(top.c.company_id).where(top.c.top >= min_score)))
    stmt = stmt.options(selectinload(Company.sources)).order_by(Company.name, Company.id)
    if near or distances:
        companies = list(db.scalars(stmt))
        if near:
            distances = {c.id: geo.haversine_m(lat, lon, c.lat, c.lon) for c in companies}
            companies = [c for c in companies if distances[c.id] <= radius_km * 1000]
        companies.sort(key=lambda c: (distances.get(c.id) is None, distances.get(c.id) or 0))
        total, page = len(companies), companies[offset:offset + limit]
    else:  # sin orden por distancia, la base de datos pagina
        total = db.scalar(select(func.count()).select_from(stmt.options().order_by(None).with_only_columns(Company.id).subquery()))
        page = list(db.scalars(stmt.offset(offset).limit(limit)))
    best: dict[int, CompatibilityAnalysis] = {}
    aq = select(CompatibilityAnalysis).where(CompatibilityAnalysis.company_id.in_([c.id for c in page]))
    if career_id:
        aq = aq.where(CompatibilityAnalysis.career_id == career_id)
    for a in db.scalars(aq):
        if a.company_id not in best or a.score > best[a.company_id].score:
            best[a.company_id] = a
    return {"total": total, "items": [S.company_summary(c, distances.get(c.id), best.get(c.id)) for c in page]}


@router.post("", status_code=201)
def create_company(body: CompanyCreate, db: Session = Depends(get_db), user=Depends(require("companies.write"))):
    dup = find_duplicate(db, body.name, body.lat, body.lon, body.rut, body.comuna)
    if dup:
        raise HTTPException(409, f"Posible duplicado: «{dup.name}» (id {dup.id}). Complemente esa ficha.")
    c = Company(name=body.name, lat=body.lat, lon=body.lon, is_manual=True, dedupe_key=make_dedupe_key(body.name),
                field_provenance={}, verification_status="no_verificado")
    db.add(c)
    ref = body.source_note or "Registro manual institucional"
    for f, v in body.model_dump(exclude={"source_note", "lat", "lon"}, exclude_none=True).items():
        _set_field(c, f, v, "registro_manual", None, overwrite=True)
    db.flush()
    c.sources.append(CompanySource(source="registro_manual", external_id=f"manual-{c.id}", confidence=0.7,
                                   raw={"nota": ref, "usuario": user.id}))
    recompute_confidence(c)
    audit(db, user.id, "empresa.creada", "empresa", c.id, {"nombre": c.name, "origen": "manual"})
    db.commit()
    return S.company_detail(c)


@router.get("/{cid}")
def get_company(cid: int, db: Session = Depends(get_db), _=Depends(require("companies.read"))):
    return S.company_detail(_get(db, cid))


@router.patch("/{cid}")
def update_company(cid: int, body: CompanyUpdate, db: Session = Depends(get_db), user=Depends(require("companies.write"))):
    c = _get(db, cid)
    data = body.model_dump(exclude_unset=True, exclude={"source_note"})
    for f in ("linkage_status", "responsible_user_id", "verification_status", "lat", "lon"):
        if f in data:
            setattr(c, f, data.pop(f))
    if body.rubro and body.rubro not in RUBROS:
        raise HTTPException(400, "Rubro no válido")
    for f, v in data.items():
        if v is None:
            setattr(c, f, None)
        else:
            _set_field(c, f, v, "registro_manual", None, overwrite=True)
    if "name" in data and data["name"]:
        c.dedupe_key = make_dedupe_key(data["name"])
    c.last_updated_at = utcnow()
    if c.verification_status != "verificado":
        recompute_confidence(c)
    audit(db, user.id, "empresa.actualizada", "empresa", c.id, {"campos": list(body.model_dump(exclude_unset=True))})
    db.commit()
    return S.company_detail(c)


@router.delete("/{cid}", status_code=204)
def delete_company(cid: int, db: Session = Depends(get_db), user=Depends(require("users.manage"))):
    c = _get(db, cid)
    audit(db, user.id, "empresa.eliminada", "empresa", cid, {"nombre": c.name}, emit=False)
    db.delete(c)
    db.commit()


@router.post("/{cid}/enrich-website")
def enrich(cid: int, db: Session = Depends(get_db), user=Depends(require("companies.write"))):
    c = _get(db, cid)
    try:
        data = enrich_from_website(db, c, user.id)
    except (ValueError, WebsiteError) as e:
        raise HTTPException(422, str(e))
    return {"website_data": data, "company": S.company_detail(c)}


# ───── Diagnóstico
@router.get("/{cid}/findings")
def findings(cid: int, db: Session = Depends(get_db), _=Depends(require("companies.read"))):
    return [S.finding(f) for f in _get(db, cid).findings]


@router.post("/{cid}/diagnosis")
def diagnosis(cid: int, use_ai: bool = False, db: Session = Depends(get_db), user=Depends(require("analysis.run"))):
    c = _get(db, cid)
    res = run_diagnosis(db, c, user.id, use_ai)
    return {**res, "items": [S.finding(f) for f in c.findings]}


@router.post("/{cid}/findings", status_code=201)
def add_finding(cid: int, body: FindingCreate, db: Session = Depends(get_db), user=Depends(require("analysis.run"))):
    c = _get(db, cid)
    if body.area not in AREAS:
        raise HTTPException(400, "Área de diagnóstico no válida")
    f = DiagnosisFinding(company_id=c.id, source="diagnostico_directo", created_by=user.id, rule_id="MANUAL",
                         **body.model_dump())
    db.add(f)
    audit(db, user.id, "empresa.actualizada", "hallazgo", c.id, {"clasificacion": body.classification}, emit=False)
    db.commit()
    return S.finding(f)


@router.delete("/{cid}/findings/{fid}", status_code=204)
def delete_finding(cid: int, fid: int, db: Session = Depends(get_db), _=Depends(require("analysis.run"))):
    db.execute(delete(DiagnosisFinding).where(DiagnosisFinding.id == fid, DiagnosisFinding.company_id == cid))
    db.commit()


# ───── Compatibilidad y oportunidades
@router.post("/{cid}/analyze")
def analyze(cid: int, db: Session = Depends(get_db), user=Depends(require("analysis.run"))):
    c = _get(db, cid)
    try:
        rows = analyze_company(db, c, user.id)
    except ValueError as e:
        raise HTTPException(409, str(e))
    return get_analysis(cid, db)


@router.get("/{cid}/analysis")
def get_analysis(cid: int, db: Session = Depends(get_db), _=Depends(require("companies.read"))):
    rows = db.execute(select(CompatibilityAnalysis, Career).join(Career, Career.id == CompatibilityAnalysis.career_id)
                      .where(CompatibilityAnalysis.company_id == cid).order_by(CompatibilityAnalysis.score.desc())).all()
    return [S.analysis(a, c.name, c.is_demo) for a, c in rows]


@router.post("/{cid}/opportunities/generate")
def gen_opps(cid: int, min_score: float = 40, db: Session = Depends(get_db), user=Depends(require("analysis.run"))):
    c = _get(db, cid)
    try:
        generate_for_company(db, c, user.id, min_score=min_score)
    except ValueError as e:
        raise HTTPException(409, str(e))
    return list_opps(cid, db)


@router.get("/{cid}/opportunities")
def list_opps(cid: int, db: Session = Depends(get_db), _=Depends(require("companies.read"))):
    return [S.opportunity(o) for o in db.scalars(select(Opportunity).where(Opportunity.company_id == cid)
                                                 .order_by(Opportunity.career_id, Opportunity.stage))]


@router.post("/{cid}/pipeline")
def pipeline(cid: int, enrich_web: bool = True, use_ai: bool = False, db: Session = Depends(get_db),
             user=Depends(require("analysis.run"))):
    """Ejecuta en orden: enriquecimiento web (si hay sitio) → diagnóstico → compatibilidad → oportunidades."""
    c = _get(db, cid)
    steps = []
    if enrich_web and c.website:
        try:
            enrich_from_website(db, c, user.id)
            steps.append({"paso": "sitio_web", "estado": "ok"})
        except (ValueError, WebsiteError) as e:
            steps.append({"paso": "sitio_web", "estado": "error", "mensaje": str(e)})
    res = run_diagnosis(db, c, user.id, use_ai)
    steps.append({"paso": "diagnostico", "estado": "ok", "hallazgos": res["findings"], "nota_ia": res["ai_note"]})
    try:
        analyze_company(db, c, user.id)
        steps.append({"paso": "compatibilidad", "estado": "ok"})
        opps = generate_for_company(db, c, user.id)
        steps.append({"paso": "oportunidades", "estado": "ok", "cantidad": len(opps)})
    except ValueError as e:
        steps.append({"paso": "compatibilidad", "estado": "error", "mensaje": str(e)})
    return {"steps": steps, "company": S.company_detail(c)}


@router.post("/import-sii")
async def import_sii(file: UploadFile = File(...), comunas: str | None = None, db: Session = Depends(get_db),
                     user=Depends(require("companies.write"))):
    content = await file.read()
    if len(content) > 400 * 1024 * 1024:
        raise HTTPException(413, "Archivo demasiado grande (máx. 400 MB)")
    try:
        return import_sii_nomina(db, content, file.filename or "nomina.txt", user.id,
                                 [x.strip() for x in comunas.split(",")] if comunas else None)
    except ValueError as e:
        raise HTTPException(400, str(e))


# ───── CRM
@router.get("/{cid}/crm")
def crm(cid: int, db: Session = Depends(get_db), _=Depends(require("crm.read"))):
    c = _get(db, cid)
    inter = db.scalars(select(Interaction).where(Interaction.company_id == cid).order_by(Interaction.occurred_at.desc()))
    fus = db.scalars(select(FollowUp).where(FollowUp.company_id == cid).order_by(FollowUp.due_date))
    atts = db.scalars(select(Attachment).where(Attachment.company_id == cid).order_by(Attachment.created_at.desc()))
    return {
        "contacts": [S.contact(x) for x in c.contacts],
        "interactions": [{"id": i.id, "kind": i.kind, "occurred_at": S.iso(i.occurred_at), "summary": i.summary,
                          "agreements": i.agreements, "created_by": i.created_by} for i in inter],
        "followups": [{"id": f.id, "due_date": f.due_date.isoformat(), "description": f.description, "done": f.done,
                       "assigned_to": f.assigned_to} for f in fus],
        "attachments": [{"id": a.id, "filename": a.filename, "size_bytes": a.size_bytes, "created_at": S.iso(a.created_at)}
                        for a in atts],
        "linkage_status": c.linkage_status, "responsible_user_id": c.responsible_user_id,
    }


@router.post("/{cid}/contacts", status_code=201)
def add_contact(cid: int, body: ContactIn, db: Session = Depends(get_db), user=Depends(require("crm.write"))):
    _get(db, cid)
    x = Contact(company_id=cid, **body.model_dump())
    db.add(x)
    audit(db, user.id, "contacto.creado", "empresa", cid, emit=False)
    db.commit()
    return S.contact(x)


@router.delete("/{cid}/contacts/{xid}", status_code=204)
def del_contact(cid: int, xid: int, db: Session = Depends(get_db), _=Depends(require("crm.write"))):
    db.execute(delete(Contact).where(Contact.id == xid, Contact.company_id == cid))
    db.commit()


@router.post("/{cid}/interactions", status_code=201)
def add_interaction(cid: int, body: InteractionIn, db: Session = Depends(get_db), user=Depends(require("crm.write"))):
    c = _get(db, cid)
    data = body.model_dump(exclude_none=True)
    i = Interaction(company_id=cid, created_by=user.id, **data)
    db.add(i)
    if c.linkage_status == "identificada":
        c.linkage_status = "contactada"
    audit(db, user.id, "interaccion.registrada", "empresa", cid, {"tipo": body.kind}, emit=False)
    db.commit()
    return {"id": i.id}


@router.post("/{cid}/followups", status_code=201)
def add_followup(cid: int, body: FollowUpIn, db: Session = Depends(get_db), user=Depends(require("crm.write"))):
    _get(db, cid)
    f = FollowUp(company_id=cid, **body.model_dump())
    db.add(f)
    audit(db, user.id, "seguimiento.programado", "empresa", cid, {"fecha": body.due_date.isoformat()})
    db.commit()
    return {"id": f.id}


@router.patch("/{cid}/followups/{fid}")
def update_followup(cid: int, fid: int, body: FollowUpUpdate, db: Session = Depends(get_db),
                    _=Depends(require("crm.write"))):
    f = db.get(FollowUp, fid)
    if not f or f.company_id != cid:
        raise HTTPException(404, "Seguimiento no encontrado")
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(f, k, v)
    db.commit()
    return {"id": f.id, "done": f.done}


@router.post("/{cid}/attachments", status_code=201)
async def upload_attachment(cid: int, file: UploadFile = File(...), db: Session = Depends(get_db),
                            user=Depends(require("crm.write"))):
    _get(db, cid)
    s = get_settings()
    content = await file.read()
    if len(content) > s.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"Máximo {s.max_upload_mb} MB")
    folder = s.storage_dir / "attachments"
    folder.mkdir(parents=True, exist_ok=True)
    name = Path(file.filename or "archivo").name
    path = folder / f"{uuid.uuid4().hex}{Path(name).suffix[:10]}"
    path.write_bytes(content)
    a = Attachment(company_id=cid, filename=name, stored_path=str(path), size_bytes=len(content), uploaded_by=user.id)
    db.add(a)
    db.commit()
    return {"id": a.id, "filename": a.filename}


@router.get("/{cid}/attachments/{aid}")
def download_attachment(cid: int, aid: int, db: Session = Depends(get_db), _=Depends(require("crm.read"))):
    a = db.get(Attachment, aid)
    if not a or a.company_id != cid or not Path(a.stored_path).exists():
        raise HTTPException(404, "Adjunto no encontrado")
    return FileResponse(a.stored_path, filename=a.filename)
