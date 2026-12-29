from app.models import (Challenge, CompatibilityAnalysis, Company, CompanySource, Contact, CurriculumDocument,
                        DiagnosisFinding, Opportunity, User)
from app.services.taxonomy import RUBROS, SIZES


def iso(dt):
    return dt.isoformat() if dt else None


def user(u: User) -> dict:
    return {"id": u.id, "email": u.email, "full_name": u.full_name, "role": u.role, "is_active": u.is_active,
            "is_service": u.is_service, "created_at": iso(u.created_at)}


def source(s: CompanySource) -> dict:
    return {"id": s.id, "source": s.source, "external_id": s.external_id, "source_url": s.source_url,
            "retrieved_at": iso(s.retrieved_at), "source_updated_at": iso(s.source_updated_at),
            "confidence": s.confidence}


def company_summary(c: Company, distance_m: float | None = None, best: CompatibilityAnalysis | None = None) -> dict:
    return {
        "id": c.id, "name": c.name, "lat": c.lat, "lon": c.lon, "address": c.address, "comuna": c.comuna,
        "region": c.region, "rubro": c.rubro, "rubro_label": RUBROS.get(c.rubro, c.rubro), "size": c.size,
        "size_label": SIZES.get(c.size, c.size), "phone": c.phone, "email": c.email, "website": c.website,
        "has_contact": bool(c.phone or c.email or c.website), "verification_status": c.verification_status,
        "confidence": c.confidence, "linkage_status": c.linkage_status, "distance_m": distance_m,
        "location_precision": "comuna" if c.lat is None else (c.tags or {}).get("precision_ubicacion", "exacta"),
        "sources": sorted({s.source for s in c.sources}), "last_updated_at": iso(c.last_updated_at),
        "best_score": best.score if best else None, "best_level": best.level if best else None,
        "best_career_id": best.career_id if best else None,
    }


def company_detail(c: Company) -> dict:
    d = company_summary(c)
    d.update({
        "legal_name": c.legal_name, "trade_name": c.trade_name, "rut": c.rut, "activity": c.activity,
        "activity_code": c.activity_code, "products_services": c.products_services, "description": c.description,
        "opening_hours": c.opening_hours, "social_links": c.social_links or {}, "size_source": c.size_source,
        "workers": c.workers, "website_data": c.website_data, "field_provenance": c.field_provenance or {},
        "responsible_user_id": c.responsible_user_id, "is_manual": c.is_manual, "first_seen_at": iso(c.first_seen_at),
        "sources_detail": [source(s) for s in c.sources], "tags": c.tags or {},
        "findings": [finding(f) for f in c.findings], "contacts": [contact(x) for x in c.contacts],
    })
    return d


def finding(f: DiagnosisFinding) -> dict:
    return {"id": f.id, "area": f.area, "title": f.title, "description": f.description,
            "classification": f.classification, "evidence": f.evidence, "source": f.source,
            "source_url": f.source_url, "rule_id": f.rule_id, "created_at": iso(f.created_at)}


def contact(x: Contact) -> dict:
    return {"id": x.id, "name": x.name, "position": x.position, "email": x.email, "phone": x.phone,
            "notes": x.notes, "source": x.source, "created_at": iso(x.created_at)}


def analysis(a: CompatibilityAnalysis, career_name: str | None = None, is_demo: bool = False) -> dict:
    return {"id": a.id, "company_id": a.company_id, "career_id": a.career_id, "career_name": career_name,
            "career_is_demo": is_demo, "score": a.score, "level": a.level, "factors": a.factors, "weights": a.weights,
            "justification": a.justification, "related": a.related, "evidence": a.evidence,
            "limitations": a.limitations, "need_verified": a.need_verified, "created_at": iso(a.created_at)}


def opportunity(o: Opportunity) -> dict:
    return {"id": o.id, "company_id": o.company_id, "career_id": o.career_id, "category": o.category,
            "stage": o.stage, "semester": o.semester, "title": o.title, "problem": o.problem,
            "description": o.description, "details": o.details, "complexity": o.complexity,
            "generated_by": o.generated_by, "finding_id": o.finding_id, "created_at": iso(o.created_at)}


def challenge(ch: Challenge, company_name: str | None = None, career_name: str | None = None) -> dict:
    return {"id": ch.id, "company_id": ch.company_id, "company_name": company_name, "opportunity_id": ch.opportunity_id,
            "problem": ch.problem, "description": ch.description, "career_id": ch.career_id, "career_name": career_name,
            "semester": ch.semester, "subject": ch.subject, "competencies": ch.competencies,
            "linkage_type": ch.linkage_type, "priority": ch.priority, "status": ch.status,
            "identified_at": ch.identified_at.isoformat() if ch.identified_at else None,
            "responsible_user_id": ch.responsible_user_id, "observations": ch.observations,
            "updated_at": iso(ch.updated_at)}


def document(d: CurriculumDocument, full: bool = False) -> dict:
    out = {"id": d.id, "filename": d.filename, "mime": d.mime, "size_bytes": d.size_bytes, "doc_type": d.doc_type,
           "status": d.status, "pages": d.pages, "extraction_method": d.extraction_method, "error": d.error,
           "career_id": d.career_id, "is_demo": d.is_demo, "created_at": iso(d.created_at),
           "reviewed_at": iso(d.reviewed_at)}
    if full:
        out["extraction"] = d.extraction
        out["text_preview"] = (d.extracted_text or "")[:20000]
    return out
