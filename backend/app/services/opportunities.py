"""Generador de oportunidades de vinculación.

La etapa formativa (inicial / intermedio / avanzado) se determina con los resultados de aprendizaje REALES
de cada asignatura (nivel cognitivo de Bloom) y, en su defecto, por la posición en la malla.
Las propuestas son plantillas institucionales completadas con datos curriculares y hallazgos; toda
problemática no comprobada se declara como "pendiente de validar".
"""
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Career, CompatibilityAnalysis, Company, DiagnosisFinding, Opportunity, Subject
from app.services.diagnosis import AREA_TO_DISCIPLINES, AREAS
from app.services.embeddings import calibrate, cosine, embed_one
from app.services.events import audit
from app.services.llm import LLMUnavailable, complete_json
from app.services.taxonomy import AREA_LABELS, RUBROS, stage_for

CATEGORIES = {
    "proyecto_academico": "Proyecto académico", "asesoria_tecnica": "Asesoría técnica",
    "innovacion": "Proyecto de innovación", "desarrollo_tecnologico": "Desarrollo tecnológico",
    "automatizacion": "Automatización de procesos", "transformacion_digital": "Transformación digital",
    "investigacion_aplicada": "Investigación aplicada", "practica_profesional": "Práctica profesional",
    "proyecto_titulo": "Proyecto de título", "desafio_interdisciplinario": "Desafío interdisciplinario",
    "transferencia_tecnologica": "Transferencia tecnológica",
}
STAGES = {"inicial": "Semestres iniciales", "intermedio": "Semestres intermedios", "avanzado": "Semestres avanzados",
          "practica": "Práctica profesional"}

CATEGORY_BY_AREA = {
    "tecnologia": ("proyecto_academico", "transformacion_digital", "desarrollo_tecnologico"),
    "ciberseguridad": ("proyecto_academico", "asesoria_tecnica", "asesoria_tecnica"),
    "automatizacion": ("proyecto_academico", "automatizacion", "automatizacion"),
    "gestion_datos": ("proyecto_academico", "transformacion_digital", "investigacion_aplicada"),
    "innovacion": ("proyecto_academico", "innovacion", "transferencia_tecnologica"),
    "sustentabilidad": ("proyecto_academico", "investigacion_aplicada", "proyecto_titulo"),
}
DEFAULT_CATEGORIES = ("proyecto_academico", "asesoria_tecnica", "proyecto_titulo")

TEMPLATES = {
    "inicial": {
        "title": "Diagnóstico: {tema} en {empresa}",
        "objective": "Caracterizar la situación actual de {empresa} en relación con {tema_l}, identificando "
                     "problemáticas y oportunidades de mejora validadas con la organización.",
        "specific": ["Levantar información de la organización mediante entrevistas y observación.",
                     "Describir los procesos vinculados a {tema_l}.",
                     "Identificar y priorizar problemáticas junto a la contraparte."],
        "activities": ["Reunión de inicio y acuerdo de alcance con la empresa", "Levantamiento de información en terreno",
                       "Mapeo de procesos actuales", "Análisis de brechas", "Presentación de resultados"],
        "deliverables": ["Informe diagnóstico", "Mapa de procesos actual", "Presentación ejecutiva"],
        "duration": "8 a 10 semanas", "complexity": "baja",
        "resources": ["Docente guía", "Equipo de 3 a 5 estudiantes", "Acceso a información de la empresa",
                      "Instrumentos de levantamiento (entrevistas, encuestas)"],
        "indicators": ["Problemáticas identificadas y validadas", "Procesos documentados",
                       "Nivel de satisfacción de la contraparte"],
    },
    "intermedio": {
        "title": "Diseño de solución: {tema} para {empresa}",
        "objective": "Diseñar y prototipar una propuesta de mejora para {tema_l} en {empresa}, a partir de "
                     "requerimientos validados con la organización.",
        "specific": ["Validar requerimientos con la contraparte.", "Diseñar alternativas de solución y seleccionar una.",
                     "Construir un prototipo o propuesta técnica.", "Evaluar el prototipo con usuarios de la empresa."],
        "activities": ["Validación de requerimientos", "Diseño de alternativas", "Construcción de prototipo",
                       "Pruebas con usuarios", "Ajustes y documentación"],
        "deliverables": ["Documento de requerimientos", "Prototipo o propuesta técnica", "Informe de validación"],
        "duration": "12 a 16 semanas", "complexity": "media",
        "resources": ["Docente guía", "Equipo de estudiantes", "Herramientas de diseño/desarrollo",
                      "Disponibilidad de contraparte para validación"],
        "indicators": ["Requerimientos validados", "Prototipo funcional evaluado", "Adopción proyectada por la empresa"],
    },
    "avanzado": {
        "title": "Implementación y evaluación: {tema} en {empresa}",
        "objective": "Implementar, evaluar y transferir una solución para {tema_l} en {empresa}, midiendo su "
                     "impacto con indicadores acordados.",
        "specific": ["Planificar la implementación con la contraparte.", "Implementar o integrar la solución.",
                     "Medir resultados con indicadores de línea base.", "Transferir conocimiento a la organización."],
        "activities": ["Plan de implementación", "Desarrollo e integración", "Piloto controlado",
                       "Medición de indicadores", "Capacitación y transferencia"],
        "deliverables": ["Solución implementada (piloto)", "Informe de evaluación de impacto",
                         "Manual o protocolo de uso", "Plan de continuidad"],
        "duration": "16 a 20 semanas", "complexity": "alta",
        "resources": ["Docente guía especialista", "Estudiantes de semestres avanzados", "Recursos técnicos del proyecto",
                      "Contraparte con capacidad de decisión"],
        "indicators": ["Mejora medida frente a línea base", "Solución en uso tras el piloto",
                       "Personas capacitadas en la empresa"],
    },
}
CARGOS = {
    "informatica": ["Asistente de soporte TI", "Desarrollador/a en práctica", "Analista de datos en práctica"],
    "administracion": ["Asistente de administración", "Asistente de gestión de personas"],
    "contabilidad_finanzas": ["Asistente contable", "Asistente de finanzas"],
    "logistica": ["Asistente de logística", "Apoyo en control de inventario"],
    "industrial": ["Asistente de procesos y calidad", "Apoyo en mejora continua"],
    "construccion": ["Asistente de obra", "Apoyo en oficina técnica"],
    "mecanica": ["Técnico/a de mantención en práctica"], "electricidad": ["Técnico/a eléctrico en práctica"],
    "salud": ["Práctica clínica supervisada"], "gastronomia": ["Ayudante de cocina / producción"],
    "turismo": ["Asistente de recepción y reservas"], "marketing": ["Asistente de marketing digital", "Apoyo comercial"],
    "diseno": ["Diseñador/a en práctica"], "agro": ["Asistente de producción agrícola"],
    "prevencion_ambiente": ["Asistente de prevención de riesgos", "Apoyo en gestión ambiental"],
    "educacion": ["Apoyo docente / capacitación"], "derecho": ["Asistente legal"],
}


def _subject_stage(s: Subject, career: Career) -> str:
    blooms = [o.bloom_level for o in s.outcomes if o.bloom_level]
    return stage_for(s.semester, career.total_semesters or 8, sum(blooms) / len(blooms) if blooms else None)


def _build(company: Company, career: Career, finding: DiagnosisFinding | None, stage: str, subjects: list[Subject],
           competencies: list[str], category: str) -> dict:
    tema = finding.title if finding else f"gestión en el rubro {RUBROS.get(company.rubro, '').lower()}"
    t = TEMPLATES[stage]
    fmt = lambda s: s.format(tema=tema, tema_l=tema[0].lower() + tema[1:], empresa=company.name)  # noqa: E731
    verified = finding is not None and finding.classification == "necesidad_comprobada"
    pending = []
    if not verified:
        pending.append("Validar con la empresa que la problemática existe y es prioritaria.")
    pending += ["Confirmar disponibilidad de una contraparte en la empresa.",
                "Confirmar calendario académico y cupos de estudiantes.",
                "Acordar confidencialidad y uso de la información."]
    if company.verification_status != "verificado":
        pending.append("Verificar los datos de identificación y contacto de la empresa.")
    problem = (finding.description if finding else
               f"Oportunidad general asociada al rubro {RUBROS.get(company.rubro, '')}.")
    label = {"necesidad_comprobada": "Necesidad comprobada", "oportunidad_inferida": "Oportunidad inferida",
             "pendiente_validacion": "Pendiente de validación"}.get(finding.classification if finding else "",
                                                                     "Pendiente de validación")
    semesters = sorted({s.semester for s in subjects if s.semester})
    return {
        "category": category, "stage": stage, "semester": semesters[0] if semesters else None,
        "title": fmt(t["title"]), "problem": f"[{label}] {problem}",
        "description": f"{CATEGORIES[category]} para estudiantes de {career.name} ({STAGES[stage].lower()}) "
                       f"orientado a {tema[0].lower() + tema[1:]} en {company.name}.",
        "complexity": t["complexity"],
        "details": {
            "carrera": career.name, "semestres": semesters,
            "asignaturas": [{"id": s.id, "nombre": s.name, "semestre": s.semester} for s in subjects],
            "competencias": competencies,
            "objetivo_general": fmt(t["objective"]), "objetivos_especificos": [fmt(x) for x in t["specific"]],
            "actividades": t["activities"], "entregables": t["deliverables"], "duracion": t["duration"],
            "recursos": t["resources"], "indicadores": t["indicators"],
            "beneficio_empresa": f"Análisis y propuestas aplicadas sobre {tema[0].lower() + tema[1:]} sin costo de "
                                 f"consultoría, con acompañamiento académico.",
            "beneficio_estudiante": "Aplicación de competencias en un contexto productivo real, con contraparte "
                                    "externa y evaluación auténtica.",
            "pendiente_validar": pending, "clasificacion_problematica": label,
            "generado_por": "Plantilla institucional + datos curriculares aprobados",
        },
    }


def _practice(company: Company, career: Career, analysis: CompatibilityAnalysis, findings) -> dict:
    areas = analysis.related.get("areas") or career.areas or []
    cargos = [c for a in areas for c in CARGOS.get(a, [])][:4] or ["Práctica profesional en área afín al perfil"]
    comps = [c["text"] for c in analysis.related.get("competencies", [])[:4]]
    desempeno = sorted({AREAS.get(f.area, f.area) for f in findings}) or [AREA_LABELS.get(a, a) for a in areas]
    return {
        "category": "practica_profesional", "stage": "practica", "semester": career.total_semesters,
        "title": f"Práctica profesional de {career.name} en {company.name}",
        "problem": "[Pendiente de validación] Potencial de incorporar estudiantes en funciones afines al perfil de egreso.",
        "description": f"Incorporación de estudiantes de {career.name} en funciones vinculadas a su perfil de egreso.",
        "complexity": "media",
        "details": {
            "carrera": career.name, "semestres": [career.total_semesters] if career.total_semesters else [],
            "asignaturas": [], "competencias": comps, "cargos_posibles": cargos,
            "areas_desempeno": desempeno,
            "funciones": [f"Apoyar tareas de {d.lower()} bajo supervisión" for d in desempeno[:4]],
            "perfil_estudiante": f"Estudiante de {career.name} que haya aprobado los requisitos de práctica de la carrera."
                                 + (f" Requisitos registrados: {career.practice_requirements[:300]}"
                                    if career.practice_requirements else ""),
            "objetivo_general": f"Desarrollar competencias del perfil de egreso de {career.name} en {company.name}.",
            "objetivos_especificos": ["Integrar al estudiante a un equipo de trabajo real.",
                                      "Aplicar competencias profesionales en funciones definidas con la empresa."],
            "actividades": ["Convenio de práctica", "Plan de trabajo con supervisor/a", "Seguimiento académico",
                            "Evaluación de desempeño"],
            "entregables": ["Plan de práctica", "Informe de práctica", "Evaluación del supervisor/a"],
            "duracion": "Según reglamento de práctica de la carrera", "recursos": ["Supervisor/a en la empresa", "Docente supervisor/a"],
            "indicadores": ["Estudiantes en práctica", "Evaluación de desempeño", "Continuidad de cupos"],
            "beneficio_empresa": "Apoyo de estudiantes en formación y vínculo con la institución para reclutamiento.",
            "beneficio_estudiante": "Experiencia laboral supervisada en su área de formación.",
            "pendiente_validar": ["Confirmar interés y cupos de práctica de la empresa.",
                                  "Verificar que las funciones cumplen el reglamento de práctica."],
            "clasificacion_problematica": "Pendiente de validación",
            "generado_por": "Plantilla institucional + perfil de egreso",
        },
    }


def generate_for_company(db: Session, company: Company, user_id: int | None = None, min_score: float = 40,
                         max_careers: int = 4) -> list[Opportunity]:
    analyses = list(db.scalars(select(CompatibilityAnalysis).where(CompatibilityAnalysis.company_id == company.id)
                               .order_by(CompatibilityAnalysis.score.desc())))
    if not analyses:
        raise ValueError("Primero ejecute el análisis de compatibilidad de la empresa")
    db.execute(delete(Opportunity).where(Opportunity.company_id == company.id, Opportunity.generated_by == "reglas"))
    created: list[Opportunity] = []
    selected = [a for a in analyses if a.score >= min_score][:max_careers]
    finding_careers: dict[int, list[str]] = {}
    for a in selected:
        career = db.get(Career, a.career_id)
        areas = set(a.related.get("areas") or career.areas or [])
        findings = [f for f in company.findings if set(AREA_TO_DISCIPLINES.get(f.area, [])) & areas]
        findings.sort(key=lambda f: ["necesidad_comprobada", "oportunidad_inferida", "pendiente_validacion"].index(f.classification))
        comps = [c["text"] for c in a.related.get("competencies", [])[:3]]
        for f in findings[:3] or [None]:
            target = embed_one(f"{f.title}. {f.description}") if f else None
            subj = [(calibrate(cosine(target, s.embedding)) if target else 0.5, s) for s in career.subjects if s.embedding]
            subj.sort(key=lambda x: -x[0])
            by_stage: dict[str, list[Subject]] = {}
            for sc, s in subj:
                if sc >= 0.2 or not target:
                    by_stage.setdefault(_subject_stage(s, career), []).append(s)
            idx = {"inicial": 0, "intermedio": 1, "avanzado": 2}
            cats = CATEGORY_BY_AREA.get(f.area if f else "", DEFAULT_CATEGORIES)
            for stage in ("inicial", "intermedio", "avanzado"):
                if stage not in by_stage:
                    continue
                data = _build(company, career, f, stage, by_stage[stage][:3], comps, cats[idx[stage]])
                created.append(Opportunity(company_id=company.id, career_id=career.id, finding_id=f.id if f else None,
                                           generated_by="reglas", **data))
            if f:
                finding_careers.setdefault(f.id, []).append(career.name)
        if a.score >= 55 or career.practice_requirements:
            created.append(Opportunity(company_id=company.id, career_id=career.id, generated_by="reglas",
                                       **_practice(company, career, a, findings)))
    # Desafíos interdisciplinarios: un mismo hallazgo abordable por 2+ carreras compatibles
    for fid, names in finding_careers.items():
        if len(names) >= 2:
            f = db.get(DiagnosisFinding, fid)
            created.append(Opportunity(
                company_id=company.id, career_id=None, finding_id=fid, generated_by="reglas",
                category="desafio_interdisciplinario", stage="intermedio", semester=None, complexity="alta",
                title=f"Desafío interdisciplinario: {f.title} en {company.name}",
                problem=f"[{'Necesidad comprobada' if f.classification == 'necesidad_comprobada' else 'Pendiente de validación'}] {f.description}",
                description=f"Equipo mixto de {', '.join(names)} abordando {f.title.lower()}.",
                details={"carreras": names, "objetivo_general": f"Abordar {f.title.lower()} desde perspectivas "
                         f"complementarias de {', '.join(names)}.", "actividades": TEMPLATES["intermedio"]["activities"],
                         "entregables": TEMPLATES["intermedio"]["deliverables"], "duracion": "12 a 16 semanas",
                         "recursos": ["Docentes guía de cada carrera", "Equipo interdisciplinario de estudiantes"],
                         "indicadores": TEMPLATES["intermedio"]["indicators"],
                         "pendiente_validar": ["Validar la problemática con la empresa",
                                               "Coordinar calendarios entre carreras"],
                         "generado_por": "Plantilla institucional"}))
    db.add_all(created)
    audit(db, user_id, "oportunidad.generada", "empresa", company.id, {"oportunidades": len(created)})
    db.commit()
    return created


ENRICH_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["title", "description", "objetivo_general", "objetivos_especificos", "actividades", "entregables",
                 "indicadores", "pendiente_validar", "referencias_curriculares"],
    "properties": {k: {"type": "string"} for k in ("title", "description", "objetivo_general")} | {
        k: {"type": "array", "items": {"type": "string"}} for k in
        ("objetivos_especificos", "actividades", "entregables", "indicadores", "pendiente_validar",
         "referencias_curriculares")},
}


def enrich_with_ai(db: Session, opp: Opportunity, context_chunks: list[dict]) -> Opportunity:
    company = db.get(Company, opp.company_id)
    ctx = "\n".join(f"[{c.get('filename', c.get('subject'))} p.{c.get('page', '-')}] {c['text']}" for c in context_chunks)
    prompt = (f"Mejora la redacción y precisión de esta propuesta de vinculación académica. Empresa: {company.name} "
              f"(rubro {RUBROS.get(company.rubro)}). La problemática está clasificada como "
              f"«{opp.details.get('clasificacion_problematica')}» y NO debe presentarse como hecho si no está "
              f"comprobada. Usa solo el contexto curricular entregado y cita en 'referencias_curriculares' el "
              f"documento y página.\n\nPropuesta actual:\n{opp.title}\n{opp.description}\n{opp.details}\n\n"
              f"Contexto curricular:\n{ctx}")
    data = complete_json(prompt, ENRICH_SCHEMA)
    opp.title = data["title"][:300]
    opp.description = data["description"]
    opp.details = {**opp.details, **{k: v for k, v in data.items() if k not in ("title", "description")},
                   "generado_por": "IA (Claude) sobre plantilla institucional — requiere revisión"}
    opp.generated_by = "ia"
    db.commit()
    return opp


__all__ = ["generate_for_company", "enrich_with_ai", "CATEGORIES", "STAGES", "LLMUnavailable"]
