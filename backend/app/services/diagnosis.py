"""Diagnóstico empresarial a partir de información pública.

Clasificación obligatoria de cada hallazgo:
- necesidad_comprobada        : registrada por la institución tras diagnóstico directo con la organización.
- oportunidad_inferida        : derivada de una observación verificable en fuentes públicas (p.ej. sitio sin HTTPS).
- pendiente_validacion        : oportunidad frecuente en el rubro, SIN evidencia específica de la empresa.
Ninguna inferencia se presenta como declaración de la empresa.
"""
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Company, DiagnosisFinding
from app.services.events import audit
from app.services.llm import LLMUnavailable, complete_json
from app.services.taxonomy import RUBROS

AREAS = {
    "administracion": "Administración", "finanzas": "Finanzas", "recursos_humanos": "Recursos humanos",
    "marketing": "Marketing", "ventas": "Ventas", "logistica": "Logística", "operaciones": "Operaciones",
    "tecnologia": "Tecnología", "ciberseguridad": "Ciberseguridad", "automatizacion": "Automatización",
    "produccion": "Producción", "gestion_datos": "Gestión de datos", "innovacion": "Innovación",
    "sustentabilidad": "Sustentabilidad",
}
CLASSIFICATIONS = {
    "necesidad_comprobada": "Necesidad comprobada",
    "oportunidad_inferida": "Oportunidad inferida",
    "pendiente_validacion": "Oportunidad pendiente de validación",
}
# Área de diagnóstico → áreas disciplinares que pueden abordarla
AREA_TO_DISCIPLINES = {
    "administracion": ["administracion"], "finanzas": ["contabilidad_finanzas", "administracion"],
    "recursos_humanos": ["administracion", "derecho"], "marketing": ["marketing", "diseno"],
    "ventas": ["marketing", "administracion"], "logistica": ["logistica", "industrial"],
    "operaciones": ["industrial", "logistica", "construccion", "gastronomia", "mecanica"],
    "tecnologia": ["informatica", "diseno"], "ciberseguridad": ["informatica", "derecho"],
    "automatizacion": ["informatica", "electricidad", "industrial", "mecanica"],
    "produccion": ["industrial", "mecanica", "agro", "gastronomia"], "gestion_datos": ["informatica", "contabilidad_finanzas"],
    "innovacion": ["informatica", "industrial", "diseno", "administracion"],
    "sustentabilidad": ["prevencion_ambiente", "agro", "electricidad", "industrial"],
}

SECTOR_RULES: dict[str, list[tuple[str, str, str]]] = {
    "transporte_logistica": [("logistica", "Planificación de rutas y gestión de flota",
                              "Ámbito habitual de mejora en empresas de transporte y logística.")],
    "manufactura": [("produccion", "Eficiencia de procesos productivos y control de calidad",
                     "Ámbito habitual de mejora en organizaciones manufactureras."),
                    ("sustentabilidad", "Gestión de residuos y eficiencia energética",
                     "Ámbito habitual en industria; relevante para normativa ambiental.")],
    "alimentacion": [("operaciones", "Control de inventario, mermas e inocuidad alimentaria",
                      "Ámbito habitual de mejora en servicios de alimentación."),
                     ("sustentabilidad", "Reducción de desperdicio de alimentos", "Ámbito frecuente en el rubro.")],
    "comercio": [("gestion_datos", "Análisis de datos de ventas e inventario",
                  "Ámbito habitual de mejora en comercio minorista y mayorista.")],
    "salud": [("administracion", "Gestión de agenda, atención y registros",
               "Ámbito habitual de mejora en prestadores de salud.")],
    "construccion": [("operaciones", "Planificación y control de obras", "Ámbito habitual en construcción."),
                     ("sustentabilidad", "Seguridad laboral y gestión ambiental en obra",
                      "Ámbito habitual en construcción.")],
    "turismo": [("marketing", "Posicionamiento digital y reservas en línea", "Ámbito habitual en turismo.")],
    "agro": [("sustentabilidad", "Trazabilidad y uso eficiente de recursos hídricos",
              "Ámbito habitual en agroindustria.")],
    "servicios_profesionales": [("automatizacion", "Automatización de procesos administrativos",
                                 "Ámbito habitual en servicios profesionales.")],
    "automotriz": [("operaciones", "Gestión de órdenes de trabajo e inventario de repuestos",
                    "Ámbito habitual en talleres y servicios automotrices.")],
    "energia_mineria": [("sustentabilidad", "Gestión ambiental y de seguridad operacional",
                         "Ámbito habitual en energía y minería.")],
    "finanzas": [("ciberseguridad", "Protección de datos de clientes", "Ámbito crítico en servicios financieros.")],
    "tecnologia": [("innovacion", "Desarrollo de nuevos productos o servicios digitales",
                    "Ámbito habitual en empresas tecnológicas.")],
    "educacion": [("tecnologia", "Plataformas y recursos de aprendizaje digital", "Ámbito habitual en educación.")],
    "servicios_personales": [("marketing", "Fidelización de clientes y agenda en línea",
                              "Ámbito habitual en servicios personales.")],
}


def _f(area, title, desc, cls, evidence, rule_id, url=None) -> dict:
    return {"area": area, "title": title, "description": desc, "classification": cls, "evidence": evidence,
            "rule_id": rule_id, "source_url": url}


def rule_findings(c: Company) -> list[dict]:
    out: list[dict] = []
    srcs = ", ".join(sorted({s.source for s in c.sources})) or "sin fuentes"
    wd = c.website_data or {}
    if not c.website:
        out.append(_f("tecnologia", "Presencia digital",
                      "No se identificó un sitio web de la organización en las fuentes consultadas. Podría existir "
                      "una oportunidad de fortalecer su presencia digital.", "oportunidad_inferida",
                      f"Campo 'sitio web' vacío en: {srcs}.", "R01"))
    if not c.phone and not c.email and not c.website:
        out.append(_f("marketing", "Canales de contacto públicos",
                      "No se encontraron datos de contacto públicos (teléfono, correo o sitio web).",
                      "oportunidad_inferida", f"Sin teléfono, correo ni sitio web en: {srcs}.", "R07"))
    if wd:
        url = wd.get("final_url")
        when = (wd.get("retrieved_at") or "")[:10]
        if wd.get("https") is False:
            out.append(_f("ciberseguridad", "Seguridad del sitio web",
                          "El sitio web se sirve sin cifrado HTTPS, lo que expone la información que intercambian "
                          "sus visitantes.", "oportunidad_inferida",
                          f"Observado al consultar {url} el {when}: la URL final usa HTTP.", "R02", url))
        if not wd.get("social"):
            out.append(_f("marketing", "Comunicación en redes sociales",
                          "No se encontraron enlaces a redes sociales en la página de inicio.", "oportunidad_inferida",
                          f"Sin enlaces a redes sociales en {url} ({when}).", "R03", url))
        if not wd.get("has_contact_form") and not wd.get("emails"):
            out.append(_f("ventas", "Canal de contacto comercial en línea",
                          "La página de inicio no muestra formulario de contacto ni correo electrónico.",
                          "oportunidad_inferida", f"Revisión de {url} ({when}).", "R05", url))
        if wd.get("has_viewport_meta") is False:
            out.append(_f("tecnologia", "Adaptación del sitio a dispositivos móviles",
                          "La página no declara configuración para pantallas móviles (meta viewport); podría no "
                          "visualizarse correctamente en teléfonos.", "oportunidad_inferida",
                          f"Ausencia de meta viewport en {url} ({when}).", "R06", url))
        if c.rubro in ("comercio", "alimentacion", "turismo", "agro") and not wd.get("ecommerce_signals"):
            out.append(_f("ventas", "Canal de venta o reserva en línea",
                          "No se detectaron señales de comercio electrónico o reservas en el sitio. Validar si la "
                          "organización tiene interés en este canal.", "pendiente_validacion",
                          f"Sin indicadores de e-commerce en {url} ({when}).", "R04", url))
    for area, title, desc in SECTOR_RULES.get(c.rubro, []):
        out.append(_f(area, title, desc + " No existe evidencia específica de esta empresa: requiere validación.",
                      "pendiente_validacion", f"Basado únicamente en el rubro: {RUBROS.get(c.rubro, c.rubro)}.",
                      f"S-{c.rubro}-{area}"))
    if c.size in ("micro", "pequena"):
        out.append(_f("finanzas", "Gestión financiera y de costos",
                      "Ámbito frecuente de apoyo en micro y pequeñas empresas. Requiere validación.",
                      "pendiente_validacion", f"Tamaño según fuente: {c.size_source or c.size}.", "R08"))
    return out


AI_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["findings"],
    "properties": {"findings": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "required": ["area", "title", "description", "classification", "evidence"],
        "properties": {
            "area": {"type": "string", "enum": list(AREAS)},
            "title": {"type": "string"}, "description": {"type": "string"},
            "classification": {"type": "string", "enum": ["oportunidad_inferida", "pendiente_validacion"]},
            "evidence": {"type": "string"},
        }}}},
}


def ai_findings(c: Company) -> list[dict]:
    info = {
        "nombre": c.name, "rubro": RUBROS.get(c.rubro), "actividad": c.activity, "descripcion": c.description,
        "productos_servicios": c.products_services, "tamano": c.size, "comuna": c.comuna,
        "sitio_web": c.website, "observaciones_sitio": c.website_data,
    }
    prompt = ("A partir SOLO de la siguiente información pública de una organización, identifica hasta 6 posibles "
              "oportunidades de mejora en las áreas indicadas por el esquema. Cada hallazgo debe citar en 'evidence' "
              "el dato concreto que lo sustenta; si solo se basa en el rubro, clasifícalo como "
              "'pendiente_validacion'. No afirmes problemas como hechos.\n\n" + str(info))
    data = complete_json(prompt, AI_SCHEMA)
    return [dict(f, rule_id="IA") for f in data["findings"]]


def run_diagnosis(db: Session, company: Company, user_id: int | None, use_ai: bool = False) -> dict:
    db.execute(delete(DiagnosisFinding).where(DiagnosisFinding.company_id == company.id,
                                              DiagnosisFinding.source.in_(["reglas", "ia"])))
    found = rule_findings(company)
    ai_note = None
    if use_ai:
        try:
            for f in ai_findings(company):
                db.add(DiagnosisFinding(company_id=company.id, source="ia", **f))
        except LLMUnavailable as e:
            ai_note = str(e)
    for f in found:
        db.add(DiagnosisFinding(company_id=company.id, source="reglas", **f))
    audit(db, user_id, "empresa.actualizada", "diagnostico", company.id, {"hallazgos": len(found)}, emit=False)
    db.commit()
    db.refresh(company)
    return {"findings": len(company.findings), "ai_note": ai_note}


def list_findings(db: Session, company_id: int) -> list[DiagnosisFinding]:
    return list(db.scalars(select(DiagnosisFinding).where(DiagnosisFinding.company_id == company_id)
                           .order_by(DiagnosisFinding.classification, DiagnosisFinding.area)))
