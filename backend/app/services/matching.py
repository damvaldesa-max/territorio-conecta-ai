"""Motor de compatibilidad empresa ↔ carrera.

Puntaje = Σ (peso_i × factor_i) / Σ peso_i × 100, con cinco factores transparentes en [0,1].
Cada factor registra su valor, su peso y la evidencia utilizada. Los pesos son configurables.
Se distingue explícitamente la compatibilidad CURRICULAR de una NECESIDAD COMPROBADA.
"""
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import AppSetting, Career, CompatibilityAnalysis, Company
from app.services.diagnosis import AREA_TO_DISCIPLINES, AREAS as DIAG_AREAS
from app.services.embeddings import calibrate, cosine, embed_one
from app.services.events import audit
from app.services.taxonomy import AREA_LABELS, RUBROS, infer_career_areas, sector_area_affinity

DEFAULT_WEIGHTS = {
    "rubro_carrera": 0.25,
    "competencias_necesidades": 0.25,
    "resultados_proyectos": 0.20,
    "preparacion_curricular": 0.15,
    "viabilidad": 0.15,
}
FACTOR_LABELS = {
    "rubro_carrera": "Relación entre rubro empresarial y carrera",
    "competencias_necesidades": "Correspondencia entre competencias y necesidades",
    "resultados_proyectos": "Correspondencia entre resultados de aprendizaje y proyectos potenciales",
    "preparacion_curricular": "Nivel de preparación curricular",
    "viabilidad": "Viabilidad preliminar de colaboración",
}
LEVELS = [(70, "alta"), (45, "media"), (0, "baja")]
SUBJECT_RELEVANCE = 0.35


def get_weights(db: Session) -> dict:
    row = db.get(AppSetting, "matching_weights")
    w = dict(DEFAULT_WEIGHTS)
    if row:
        w.update({k: float(v) for k, v in row.value.items() if k in DEFAULT_WEIGHTS})
    return w


def company_profile_text(c: Company) -> str:
    wd = c.website_data or {}
    parts = [RUBROS.get(c.rubro, ""), c.activity, c.products_services, c.description, wd.get("title"),
             wd.get("description")]
    return ". ".join(p for p in parts if p)


def needs_text(c: Company) -> str:
    return ". ".join(f"{DIAG_AREAS.get(f.area, f.area)}: {f.title}. {f.description or ''}" for f in c.findings)


def analyze_pair(c: Company, career: Career, weights: dict, profile_vec=None, needs_vec=None) -> dict:
    areas = career.areas or infer_career_areas(career.name, career.graduate_profile or "")
    evidence: list[str] = []
    limitations: list[str] = []
    factors: list[dict] = []

    # F1 — rubro ↔ carrera
    aff = sorted(((sector_area_affinity(c.rubro, a), a) for a in areas), reverse=True)
    f1 = aff[0][0] if aff else 0.0
    if aff:
        evidence.append(f"Rubro «{RUBROS.get(c.rubro, c.rubro)}» ↔ área «{AREA_LABELS.get(aff[0][1], aff[0][1])}» "
                        f"(afinidad {aff[0][0]:.2f} según matriz institucional).")
    if c.rubro == "otros":
        limitations.append("Rubro no clasificado: la afinidad sectorial usa solo áreas transversales.")
    factors.append({"key": "rubro_carrera", "value": round(f1, 3),
                    "detail": [f"{AREA_LABELS.get(a, a)}: {v:.2f}" for v, a in aff[:3]]})

    # F2 — competencias ↔ necesidades/perfil
    target_vec = needs_vec or profile_vec
    comp_scores = sorted(((calibrate(cosine(target_vec, k.embedding)), k) for k in career.competencies
                          if k.embedding), key=lambda x: -x[0])
    f2 = sum(s for s, _ in comp_scores[:3]) / min(3, len(comp_scores)) if comp_scores else 0.0
    if not career.competencies:
        limitations.append("La carrera no tiene competencias registradas; factor de competencias = 0.")
    factors.append({"key": "competencias_necesidades", "value": round(f2, 3),
                    "detail": [f"{k.code or ''} {k.text[:90]} ({s:.2f})" for s, k in comp_scores[:3]]})

    # F3 — resultados de aprendizaje ↔ proyectos potenciales (semántico + alineación de áreas de hallazgos)
    outcomes = [(calibrate(cosine(target_vec, o.embedding)), o, s) for s in career.subjects for o in s.outcomes
                if o.embedding]
    outcomes.sort(key=lambda x: -x[0])
    sem_part = sum(x[0] for x in outcomes[:5]) / min(5, len(outcomes)) if outcomes else 0.0
    relevant_findings = [f for f in c.findings if set(AREA_TO_DISCIPLINES.get(f.area, [])) & set(areas)]
    align = len(relevant_findings) / len(c.findings) if c.findings else 0.0
    f3 = 0.5 * sem_part + 0.5 * align
    if not c.findings:
        limitations.append("Sin diagnóstico de la empresa: se comparó solo con su descripción pública.")
    else:
        evidence.append(f"{len(relevant_findings)} de {len(c.findings)} hallazgos de diagnóstico corresponden a "
                        f"áreas de la carrera.")
    factors.append({"key": "resultados_proyectos", "value": round(f3, 3),
                    "detail": [f"Similitud resultados de aprendizaje: {sem_part:.2f}",
                               f"Alineación áreas de hallazgos: {align:.2f}"]})

    # F4 — preparación curricular
    subj_scores = sorted(((calibrate(cosine(target_vec, s.embedding)), s) for s in career.subjects if s.embedding),
                         key=lambda x: -x[0])
    relevant_subjects = [(sc, s) for sc, s in subj_scores if sc >= SUBJECT_RELEVANCE]
    semesters = sorted({s.semester for _, s in relevant_subjects if s.semester})
    total = career.total_semesters or 8
    coverage = min(1.0, len(semesters) / max(2, total / 2))
    f4 = 0.8 * coverage + (0.2 if career.practice_requirements else 0.0)
    if not career.practice_requirements:
        limitations.append("No hay requisitos de práctica profesional registrados para la carrera.")
    factors.append({"key": "preparacion_curricular", "value": round(f4, 3),
                    "detail": [f"{len(relevant_subjects)} asignaturas relevantes en {len(semesters)} semestres",
                               "Requisitos de práctica registrados" if career.practice_requirements else
                               "Sin requisitos de práctica"]})

    # F5 — viabilidad preliminar (disponibilidad de información y contacto)
    has_contact = bool(c.phone or c.email or c.website)
    f5 = 0.35 * has_contact + 0.15 * (c.lat is not None) + 0.3 * c.confidence + 0.2 * (c.size != "desconocido")
    if not has_contact:
        limitations.append("Sin datos de contacto públicos: viabilidad de contacto reducida.")
    if c.size == "desconocido":
        limitations.append("Tamaño de empresa desconocido (sin antecedentes oficiales).")
    factors.append({"key": "viabilidad", "value": round(f5, 3),
                    "detail": [f"Contacto disponible: {'sí' if has_contact else 'no'}",
                               f"Confianza de datos: {c.confidence:.2f}",
                               f"Estado de verificación: {c.verification_status}"]})

    total_w = sum(weights.values()) or 1.0
    score = round(100 * sum(weights[f["key"]] * f["value"] for f in factors) / total_w, 1)
    for f in factors:
        f["weight"] = weights[f["key"]]
        f["label"] = FACTOR_LABELS[f["key"]]
        f["contribution"] = round(100 * f["weight"] * f["value"] / total_w, 1)
    level = next(lbl for th, lbl in LEVELS if score >= th)
    need_verified = any(f.classification == "necesidad_comprobada" for f in relevant_findings)
    if not need_verified:
        limitations.append("No existen necesidades comprobadas con la empresa: el resultado expresa compatibilidad "
                           "curricular, no una demanda confirmada.")
    if c.verification_status == "no_verificado":
        limitations.append("Datos de la empresa provienen de una sola fuente no verificada.")
    if get_settings().embeddings_provider == "local":
        limitations.append("Similitud calculada con embeddings léxicos locales (sin comprensión de sinónimos).")
    if career.is_demo:
        limitations.append("La carrera corresponde a DATOS CURRICULARES DEMOSTRATIVOS.")

    top = sorted(factors, key=lambda f: -f["contribution"])
    justification = (
        f"Compatibilidad {level} ({score}%) entre {c.name} y {career.name}. Los factores que más contribuyen son "
        f"«{top[0]['label'].lower()}» ({top[0]['contribution']} pts) y «{top[1]['label'].lower()}» "
        f"({top[1]['contribution']} pts). "
        + ("Existe al menos una necesidad comprobada relacionada." if need_verified else
           "La compatibilidad es curricular: ninguna necesidad ha sido comprobada directamente con la empresa.")
    )
    related = {
        "competencies": [{"id": k.id, "code": k.code, "text": k.text, "score": round(s, 3)} for s, k in comp_scores[:5]],
        "subjects": [{"id": s.id, "name": s.name, "semester": s.semester, "score": round(sc, 3)}
                     for sc, s in (relevant_subjects or subj_scores)[:8]],
        "outcomes": [{"id": o.id, "text": o.text, "subject": s.name, "semester": s.semester, "score": round(sc, 3)}
                     for sc, o, s in outcomes[:6]],
        "semesters": semesters,
        "areas": areas,
        "findings": [f.id for f in relevant_findings],
    }
    return {"score": score, "level": level, "factors": factors, "weights": weights, "justification": justification,
            "related": related, "evidence": evidence, "limitations": limitations, "need_verified": need_verified}


def analyze_company(db: Session, company: Company, user_id: int | None = None) -> list[CompatibilityAnalysis]:
    careers = list(db.scalars(select(Career).where(Career.approved.is_(True))))
    if not careers:
        raise ValueError("No hay carreras aprobadas en la base curricular. Cargue y apruebe documentos curriculares.")
    weights = get_weights(db)
    profile_vec = embed_one(company_profile_text(company) or company.name)
    nt = needs_text(company)
    needs_vec = embed_one(f"{company_profile_text(company)}. {nt}") if nt else None
    db.execute(delete(CompatibilityAnalysis).where(CompatibilityAnalysis.company_id == company.id))
    out = []
    for career in careers:
        res = analyze_pair(company, career, weights, profile_vec, needs_vec)
        a = CompatibilityAnalysis(company_id=company.id, career_id=career.id, **res)
        db.add(a)
        out.append(a)
    audit(db, user_id, "analisis.completado", "empresa", company.id,
          {"carreras": len(out), "max": max(a.score for a in out)})
    db.commit()
    return sorted(out, key=lambda a: -a.score)
