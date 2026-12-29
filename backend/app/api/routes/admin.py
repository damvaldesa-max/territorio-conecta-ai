"""Dashboard, configuración, auditoría y automatizaciones."""
from collections import Counter
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, load_only

from app.api import serializers as S
from app.core.config import get_settings
from app.core.db import get_db, utcnow
from app.core.security import ROLES, PERMISSIONS, create_token, hash_password, require
from app.models import (AppSetting, AuditLog, Career, Challenge, CompatibilityAnalysis, Company, FollowUp,
                        Opportunity, Subject, TerritorialSearch, User)
from app.schemas import WeightsIn
from app.services.companies import enrich_from_website, territorial_search
from app.services.connectors import connectors_info
from app.services.connectors.website import WebsiteError
from app.services.embeddings import provider_status
from app.services.events import EVENT_TYPES, audit
from app.services.llm import llm_status
from app.services.matching import DEFAULT_WEIGHTS, FACTOR_LABELS, get_weights
from app.services.taxonomy import AREA_LABELS, RUBROS, SECTOR_AREA_AFFINITY, SIZES

router = APIRouter(tags=["dashboard y configuración"])


@router.get("/dashboard")
def dashboard(region: str | None = None, comuna: str | None = None, career_id: int | None = None,
              semester: int | None = None, rubro: str | None = None, desde: date | None = None,
              hasta: date | None = None, db: Session = Depends(get_db), _=Depends(require("dashboard.read"))):
    cq = select(Company)
    if region:
        cq = cq.where(Company.region.ilike(f"%{region}%"))
    if comuna:
        cq = cq.where(Company.comuna.ilike(f"%{comuna}%"))
    if rubro:
        cq = cq.where(Company.rubro == rubro)
    if desde:
        cq = cq.where(Company.first_seen_at >= datetime.combine(desde, datetime.min.time()))
    if hasta:
        cq = cq.where(Company.first_seen_at < datetime.combine(hasta + timedelta(days=1), datetime.min.time()))
    companies = list(db.scalars(cq.options(load_only(Company.id, Company.rubro, Company.size, Company.comuna,
                                                    Company.first_seen_at, Company.linkage_status,
                                                    Company.verification_status))))
    sizes = Counter(c.size for c in companies)
    ids = {c.id for c in companies}
    aq = select(CompatibilityAnalysis, Career.name).join(Career, Career.id == CompatibilityAnalysis.career_id)
    if career_id:
        aq = aq.where(CompatibilityAnalysis.career_id == career_id)
    analyses = [(a, n) for a, n in db.execute(aq).all() if a.company_id in ids]
    if semester:
        analyses = [(a, n) for a, n in analyses if semester in (a.related.get("semesters") or [])]
    oq = select(Opportunity)
    if career_id:
        oq = oq.where(Opportunity.career_id == career_id)
    opps = [o for o in db.scalars(oq) if o.company_id in ids and (not semester or o.semester == semester)]
    chq = select(Challenge)
    if career_id:
        chq = chq.where(Challenge.career_id == career_id)
    chs = [c for c in db.scalars(chq) if c.company_id in ids and (not semester or c.semester == semester)]

    high_companies = {a.company_id for a, _ in analyses if a.level == "alta"}
    career_pot: dict[str, list[float]] = {}
    for a, n in analyses:
        career_pot.setdefault(n, []).append(a.score)
    by_status = Counter(c.status for c in chs)
    timeline = Counter(c.first_seen_at.strftime("%Y-%m") for c in companies if c.first_seen_at)
    return {
        "kpis": {
            "empresas_identificadas": len(companies),
            "empresas_alta_compatibilidad": len(high_companies),
            "oportunidades_detectadas": len(opps),
            "proyectos_aprobados": sum(by_status[s] for s in ("aprobado", "en_contacto", "en_negociacion")),
            "practicas_potenciales": sum(1 for o in opps if o.stage == "practica"),
            "empresas_contactadas": sum(1 for c in companies if c.linkage_status in ("contactada", "en_conversacion", "vinculada")),
            "proyectos_en_ejecucion": by_status["en_ejecucion"],
            "desafios_finalizados": by_status["finalizado"],
            "con_necesidad_comprobada": len({a.company_id for a, _ in analyses if a.need_verified}),
        },
        "por_rubro": [{"key": k, "label": RUBROS.get(k, k), "value": v} for k, v in Counter(c.rubro for c in companies).most_common()],
        "por_tamano": [{"key": k, "label": SIZES.get(k, k), "value": sizes[k]} for k in SIZES],
        "por_comuna": [{"label": k or "Sin comuna", "value": v} for k, v in Counter(c.comuna for c in companies).most_common(12)],
        "carreras_potencial": sorted([{"label": n, "promedio": round(sum(v) / len(v), 1),
                                       "alta": sum(1 for x in v if x >= 70), "evaluadas": len(v)}
                                      for n, v in career_pot.items()], key=lambda x: -x["promedio"]),
        "desafios_por_estado": [{"key": k, "value": v} for k, v in by_status.items()],
        "oportunidades_por_categoria": [{"key": k, "value": v} for k, v in Counter(o.category for o in opps).most_common()],
        "empresas_por_mes": [{"label": k, "value": timeline[k]} for k in sorted(timeline)],
        "verificacion": [{"key": k, "value": v} for k, v in Counter(c.verification_status for c in companies).items()],
        "filtros_disponibles": {
            "regiones": sorted(x for x in db.scalars(select(Company.region).distinct()) if x),
            "comunas": sorted(x for x in db.scalars(select(Company.comuna).distinct()) if x),
            "semestres": sorted({s for (s,) in db.execute(select(Subject.semester).distinct()) if s}),
        },
    }


@router.get("/settings/status")
def status(_=Depends(require("dashboard.read"))):
    s = get_settings()
    return {
        "app": s.app_name, "environment": s.environment, "institution": s.institution_name,
        "database": "postgresql" if s.is_postgres else "sqlite (solo desarrollo)",
        "connectors": connectors_info(), "llm": llm_status(), "embeddings": provider_status(),
        "webhook": {"configured": bool(s.webhook_url), "events": EVENT_TYPES},
        "roles": {r: sorted(p for p, rs in PERMISSIONS.items() if r in rs) for r in ROLES},
    }


@router.get("/settings/weights")
def weights(db: Session = Depends(get_db), _=Depends(require("dashboard.read"))):
    return {"weights": get_weights(db), "defaults": DEFAULT_WEIGHTS, "labels": FACTOR_LABELS}


@router.put("/settings/weights")
def set_weights(body: WeightsIn, db: Session = Depends(get_db), user=Depends(require("settings.manage"))):
    data = body.model_dump()
    if sum(data.values()) <= 0:
        raise HTTPException(400, "La suma de pesos debe ser mayor que cero")
    row = db.get(AppSetting, "matching_weights") or AppSetting(key="matching_weights", value={})
    row.value = data
    row.updated_at = utcnow()
    db.merge(row)
    audit(db, user.id, "configuracion.pesos", "configuracion", "matching_weights", data, emit=False)
    db.commit()
    return {"weights": data, "note": "Los nuevos pesos se aplican al re-ejecutar los análisis."}


@router.get("/settings/taxonomy")
def taxonomy(_=Depends(require("dashboard.read"))):
    return {"rubros": RUBROS, "sizes": SIZES, "areas": AREA_LABELS, "sector_area_affinity": SECTOR_AREA_AFFINITY}


@router.get("/settings/audit")
def audit_log(limit: int = 200, db: Session = Depends(get_db), _=Depends(require("users.manage"))):
    rows = db.execute(select(AuditLog, User.full_name).outerjoin(User, User.id == AuditLog.user_id)
                      .order_by(AuditLog.created_at.desc()).limit(limit)).all()
    return [{"id": a.id, "user": n, "action": a.action, "entity": a.entity, "entity_id": a.entity_id,
             "detail": a.detail, "created_at": S.iso(a.created_at)} for a, n in rows]


@router.post("/settings/demo")
def load_demo(db: Session = Depends(get_db), user=Depends(require("settings.manage"))):
    from app.seed import seed_demo_curriculum

    n = seed_demo_curriculum(db)
    audit(db, user.id, "demo.cargado", "configuracion", None, {"carreras": n}, emit=False)
    db.commit()
    return {"carreras_demo": n}


@router.delete("/settings/demo")
def remove_demo(db: Session = Depends(get_db), user=Depends(require("settings.manage"))):
    from app.seed import remove_demo_curriculum

    n = remove_demo_curriculum(db)
    audit(db, user.id, "demo.eliminado", "configuracion", None, {"carreras": n}, emit=False)
    db.commit()
    return {"carreras_eliminadas": n}


# ───── Automatizaciones (n8n / Make): API estable + webhooks salientes. Opcionales.
@router.post("/automations/token")
def automation_token(name: str = "n8n", db: Session = Depends(get_db), admin=Depends(require("users.manage"))):
    email = f"servicio-{name.lower()}@automatizacion.local"
    u = db.scalar(select(User).where(User.email == email))
    if not u:
        import secrets

        u = User(email=email, full_name=f"Servicio {name}", role="coordinador", is_service=True,
                 hashed_password=hash_password(secrets.token_urlsafe(32)))
        db.add(u)
        db.flush()
    audit(db, admin.id, "automatizacion.token", "usuario", u.id, emit=False)
    db.commit()
    minutes = get_settings().automation_token_days * 24 * 60
    return {"token": create_token(u.id, u.role, minutes, kind="service"), "user": S.user(u),
            "expires_days": get_settings().automation_token_days}


@router.post("/automations/searches/{search_id}/rerun")
def rerun_search(search_id: int, db: Session = Depends(get_db), user=Depends(require("territory.search"))):
    s = db.get(TerritorialSearch, search_id)
    if not s:
        raise HTTPException(404, "Búsqueda no encontrada")
    params = {**s.params, "lat": s.lat, "lon": s.lon, "label": s.label}
    new = territorial_search(db, user.id, params)
    return {"search_id": new.id, "results": new.results_count, "new": new.new_count, "sources": new.sources_status}


@router.get("/automations/scheduled-searches")
def scheduled(db: Session = Depends(get_db), _=Depends(require("territory.search"))):
    return [{"id": s.id, "name": s.name, "label": s.label, "schedule": s.schedule, "radius_m": s.radius_m}
            for s in db.scalars(select(TerritorialSearch).where(TerritorialSearch.schedule.isnot(None)))]


@router.post("/automations/companies/refresh-websites")
def refresh_websites(limit: int = 20, older_than_days: int = 30, db: Session = Depends(get_db),
                     user=Depends(require("companies.write"))):
    cutoff = (utcnow() - timedelta(days=older_than_days)).isoformat()
    targets = [c for c in db.scalars(select(Company).where(Company.website.isnot(None)))
               if not c.website_data or (c.website_data.get("retrieved_at") or "") < cutoff][:limit]
    out = []
    for c in targets:
        try:
            enrich_from_website(db, c, user.id)
            out.append({"id": c.id, "estado": "ok"})
        except (ValueError, WebsiteError) as e:
            out.append({"id": c.id, "estado": "error", "mensaje": str(e)})
    return {"procesadas": len(out), "detalle": out}


@router.get("/automations/followups/due")
def due_followups(days: int = 7, db: Session = Depends(get_db), _=Depends(require("crm.read"))):
    limit = date.today() + timedelta(days=days)
    rows = db.execute(select(FollowUp, Company.name).join(Company, Company.id == FollowUp.company_id)
                      .where(FollowUp.done.is_(False), FollowUp.due_date <= limit).order_by(FollowUp.due_date)).all()
    return [{"id": f.id, "company_id": f.company_id, "company_name": n, "due_date": f.due_date.isoformat(),
             "description": f.description, "assigned_to": f.assigned_to,
             "overdue": f.due_date < date.today()} for f, n in rows]


@router.get("/automations/events")
def events(_=Depends(require("dashboard.read"))):
    return {"events": EVENT_TYPES, "webhook_configured": bool(get_settings().webhook_url),
            "signature": "HMAC-SHA256 del cuerpo en cabecera X-TCA-Signature (si WEBHOOK_SECRET está definido)"}
