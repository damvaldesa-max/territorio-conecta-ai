"""Informe empresarial en PDF (ReportLab). Estructura: portada + 9 secciones."""
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle)
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import utcnow
from app.models import Career, CompatibilityAnalysis, Company, Opportunity, Report
from app.services.connectors.mapa_local import PRECISION_LABEL
from app.services.diagnosis import AREAS, CLASSIFICATIONS
from app.services.opportunities import CATEGORIES, STAGES
from app.services.taxonomy import RUBROS, SIZES

GREEN = colors.HexColor("#1F6F50")
GREEN_LIGHT = colors.HexColor("#E8F2EC")
INK = colors.HexColor("#1B2420")
MUTED = colors.HexColor("#5B6B63")
LINE = colors.HexColor("#CBD6D0")
NA = "No disponible"

SOURCE_LABELS = {"osm": "OpenStreetMap", "google_places": "Google Places", "sitio_web": "Sitio web oficial",
                 "sii_nomina": "SII – Nómina de Personas Jurídicas", "registro_manual": "Registro manual institucional"}


def _styles():
    ss = getSampleStyleSheet()
    base = ParagraphStyle("base", parent=ss["Normal"], fontName="Helvetica", fontSize=9.2, leading=12.6,
                          textColor=INK, alignment=TA_LEFT)
    return {
        "base": base,
        "small": ParagraphStyle("small", parent=base, fontSize=7.8, leading=10, textColor=MUTED),
        "cell": ParagraphStyle("cell", parent=base, fontSize=8, leading=10.2),
        "cellb": ParagraphStyle("cellb", parent=base, fontSize=8, leading=10.2, fontName="Helvetica-Bold"),
        "h1": ParagraphStyle("h1", parent=base, fontName="Helvetica-Bold", fontSize=14, leading=18, textColor=GREEN,
                             spaceBefore=6, spaceAfter=8),
        "h2": ParagraphStyle("h2", parent=base, fontName="Helvetica-Bold", fontSize=10.5, leading=14, textColor=INK,
                             spaceBefore=8, spaceAfter=4),
        "title": ParagraphStyle("title", parent=base, fontName="Helvetica-Bold", fontSize=26, leading=31, textColor=INK),
        "subtitle": ParagraphStyle("subtitle", parent=base, fontSize=12, leading=16, textColor=MUTED),
        "badge": ParagraphStyle("badge", parent=base, fontSize=8, textColor=GREEN, fontName="Helvetica-Bold"),
    }


def P(text, style):
    return Paragraph(escape(str(text)) if text not in (None, "") else f"<font color='#8A9690'>{NA}</font>", style)


def _kv_table(rows, st, col=(4.6 * cm, 12.4 * cm)):
    t = Table([[P(k, st["cellb"]), P(v, st["cell"])] for k, v in rows], colWidths=col)
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("TOPPADDING", (0, 0), (-1, -1), 4)]))
    return t


def _grid(header, rows, st, widths):
    data = [[P(h, st["cellb"]) for h in header]] + [[P(c, st["cell"]) for c in r] for r in rows]
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), GREEN_LIGHT), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("GRID", (0, 0), (-1, -1), 0.4, LINE), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                           ("TOPPADDING", (0, 0), (-1, -1), 4)]))
    return t


def _bullets(items, st):
    if not items:
        return [P(None, st["base"])]
    return [Paragraph("• " + escape(str(i)), st["base"]) for i in items]


def build_report_data(db: Session, company: Company) -> dict:
    analyses = db.execute(select(CompatibilityAnalysis, Career).join(Career, Career.id == CompatibilityAnalysis.career_id)
                          .where(CompatibilityAnalysis.company_id == company.id)
                          .order_by(CompatibilityAnalysis.score.desc())).all()
    opps = list(db.scalars(select(Opportunity).where(Opportunity.company_id == company.id)))
    return {"company": company, "analyses": analyses, "opportunities": opps, "findings": company.findings}


def _priority(company: Company, analyses) -> tuple[str, list]:
    best = analyses[0][0].score if analyses else 0
    info = sum(bool(x) for x in [company.phone, company.email, company.website, company.activity, company.rut]) / 5
    verified = any(f.classification == "necesidad_comprobada" for f in company.findings)
    impact = min(1.0, len(company.findings) / 6)
    viab = 0.5 * info + 0.5 * company.confidence
    score = 0.4 * best / 100 + 0.2 * impact + 0.2 * viab + 0.2 * info + (0.1 if verified else 0)
    level = "Alta" if score >= 0.6 else "Media" if score >= 0.4 else "Baja"
    rows = [("Compatibilidad curricular (mejor carrera)", f"{best:.1f}%"),
            ("Potencial de impacto territorial (preliminar)", f"{impact:.0%} — según cantidad de ámbitos de mejora detectados"),
            ("Viabilidad preliminar", f"{viab:.0%} — disponibilidad de contacto y confianza de datos"),
            ("Disponibilidad de información", f"{info:.0%} de campos clave disponibles"),
            ("Necesidades comprobadas", "Sí" if verified else "No — todas las oportunidades requieren validación"),
            ("Prioridad de contacto sugerida", level)]
    return level, rows


def render_pdf(db: Session, company: Company, out_path: Path, code: str, options: dict | None = None) -> Path:
    s = get_settings()
    st = _styles()
    d = build_report_data(db, company)
    analyses, opps = d["analyses"], d["opportunities"]
    now = datetime.now()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    def on_page(canv, doc):
        canv.saveState()
        canv.setStrokeColor(GREEN)
        canv.setLineWidth(2)
        canv.line(2 * cm, A4[1] - 1.3 * cm, A4[0] - 2 * cm, A4[1] - 1.3 * cm)
        canv.setFont("Helvetica", 7.5)
        canv.setFillColor(MUTED)
        canv.drawString(2 * cm, A4[1] - 1.1 * cm, f"{s.institution_name} · Territorio Conecta AI")
        canv.drawRightString(A4[0] - 2 * cm, A4[1] - 1.1 * cm, f"Informe {code}")
        canv.drawString(2 * cm, 1.2 * cm, "Documento de trabajo. Las inferencias deben validarse con la organización.")
        canv.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Página {doc.page}")
        canv.restoreState()

    def on_cover(canv, doc):
        canv.saveState()
        canv.setFillColor(GREEN)
        canv.rect(0, A4[1] - 7 * cm, A4[0], 7 * cm, stroke=0, fill=1)
        canv.setFillColor(colors.white)
        canv.setFont("Helvetica-Bold", 11)
        canv.drawString(2 * cm, A4[1] - 2.2 * cm, "TERRITORIO CONECTA AI")
        canv.setFont("Helvetica", 9)
        canv.drawString(2 * cm, A4[1] - 2.8 * cm, "Inteligencia territorial aplicada a la educación superior")
        canv.restoreState()

    doc = SimpleDocTemplate(str(out_path), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm,
                            bottomMargin=2 * cm, title=f"Informe {company.name}", author=s.institution_name)
    E = []
    # ── Portada
    E += [Spacer(1, 6.2 * cm), Paragraph("INFORME DE VINCULACIÓN EMPRESARIAL", st["badge"]), Spacer(1, 6),
          P(company.name, st["title"]), Spacer(1, 8),
          P(", ".join(x for x in [company.address, company.comuna, company.region] if x) or "Ubicación no disponible",
            st["subtitle"]), Spacer(1, 30)]
    E.append(_kv_table([("Institución", s.institution_name), ("Fecha de generación", now.strftime("%d-%m-%Y %H:%M")),
                        ("Identificación del informe", code),
                        ("Logotipo", "No incorporado: requiere autorización expresa de la organización."),
                        ("Estado de verificación de datos", company.verification_status.replace("_", " "))], st))
    E += [Spacer(1, 24), Paragraph(
        "Este informe distingue entre <b>información obtenida de fuentes</b>, <b>oportunidades inferidas</b> por la "
        "plataforma y <b>necesidades comprobadas</b> con la organización. Ninguna inferencia constituye una "
        "declaración de la empresa.", st["small"]), PageBreak()]

    # ── 1. Identificación
    prov = company.field_provenance or {}
    src_of = lambda f: SOURCE_LABELS.get((prov.get(f) or {}).get("source"), (prov.get(f) or {}).get("source") or "")  # noqa: E731
    val = lambda f, v: f"{v}  [{src_of(f)}]" if v and src_of(f) else v  # noqa: E731
    social = ", ".join(f"{k}: {v}" for k, v in (company.social_links or {}).items()) or None
    contacts = ", ".join(f"{c.name} ({c.position or 'cargo no indicado'})" for c in company.contacts) or None
    E += [Paragraph("1. Identificación", st["h1"]), _kv_table([
        ("Razón social", val("legal_name", company.legal_name)), ("Nombre comercial", company.trade_name or company.name),
        ("RUT", val("rut", company.rut)), ("Dirección", val("address", company.address)),
        ("Comuna", company.comuna), ("Región", company.region), ("Teléfono", val("phone", company.phone)),
        ("Correo", val("email", company.email)), ("Sitio web", val("website", company.website)),
        ("Redes sociales", social), ("Contacto disponible", contacts),
        ("Fuentes consultadas", ", ".join(sorted({SOURCE_LABELS.get(x.source, x.source) for x in company.sources})))],
        st)]

    # ── 2. Descripción
    wd = company.website_data or {}
    E += [Paragraph("2. Descripción empresarial", st["h1"]), _kv_table([
        ("Actividad económica", val("activity", company.activity)), ("Rubro", RUBROS.get(company.rubro, company.rubro)),
        ("Tamaño", f"{SIZES.get(company.size)}" + (f" — {company.size_source}" if company.size_source else
                                                   " — sin antecedentes oficiales")),
        ("Productos y servicios", company.products_services),
        ("Descripción general", company.description or wd.get("description")),
        ("Presencia territorial", (f"Coordenadas {company.lat:.5f}, {company.lon:.5f} "
                                  f"({PRECISION_LABEL.get((company.tags or {}).get('precision_ubicacion', 'exacta'))})")
         if company.lat else "Solo comuna: la dirección declarada no se pudo ubicar en el mapa")], st)]

    # ── 3. Análisis de oportunidades
    E.append(Paragraph("3. Análisis de oportunidades", st["h1"]))
    groups = {k: [f for f in d["findings"] if f.classification == k] for k in CLASSIFICATIONS}
    for key, label in CLASSIFICATIONS.items():
        E.append(Paragraph(label, st["h2"]))
        if groups[key]:
            E.append(_grid(["Área", "Hallazgo", "Evidencia"],
                           [[AREAS.get(f.area, f.area), f"{f.title}: {f.description or ''}", f.evidence or ""]
                            for f in groups[key]], st, [3 * cm, 8 * cm, 6 * cm]))
        else:
            E.append(P("Sin registros en esta categoría." if key != "necesidad_comprobada" else
                       "No se han registrado necesidades comprobadas mediante diagnóstico directo.", st["small"]))
    digital = [f for f in d["findings"] if f.area in ("tecnologia", "automatizacion", "gestion_datos", "ciberseguridad")]
    innov = [f for f in d["findings"] if f.area in ("innovacion", "sustentabilidad", "produccion")]
    E += [Paragraph("Oportunidades de digitalización", st["h2"]), *_bullets([f.title for f in digital], st),
          Paragraph("Oportunidades de innovación", st["h2"]), *_bullets([f.title for f in innov], st),
          Paragraph("Observaciones", st["h2"]),
          P("Hallazgos generados a partir de información pública. Se recomienda una reunión de diagnóstico con la "
            "organización para transformarlos en necesidades comprobadas.", st["base"])]

    # ── 4. Compatibilidad curricular
    E.append(Paragraph("4. Compatibilidad curricular", st["h1"]))
    if analyses:
        E.append(_grid(["Carrera", "Compatibilidad", "Nivel", "Necesidad comprobada"],
                       [[c.name + (" [DEMO]" if c.is_demo and "[DEMO]" not in c.name else ""), f"{a.score:.1f}%", a.level,
                         "Sí" if a.need_verified else "No"] for a, c in analyses], st,
                       [7.5 * cm, 3 * cm, 2.5 * cm, 4 * cm]))
        for a, c in analyses[:3]:
            block = [Paragraph(f"{c.name} — {a.score:.1f}%", st["h2"]), P(a.justification, st["base"]),
                     _grid(["Factor", "Valor", "Peso", "Aporte"],
                           [[f["label"], f"{f['value']:.2f}", f"{f['weight']:.2f}", f"{f['contribution']} pts"]
                            for f in a.factors], st, [9 * cm, 2.5 * cm, 2.5 * cm, 3 * cm]),
                     Paragraph("Competencias relacionadas", st["h2"]),
                     *_bullets([x["text"] for x in a.related.get("competencies", [])[:4]], st),
                     Paragraph("Asignaturas relacionadas", st["h2"]),
                     *_bullets([f"{x['name']} (semestre {x['semester'] or 's/i'})" for x in a.related.get("subjects", [])[:6]], st),
                     Paragraph("Resultados de aprendizaje relacionados", st["h2"]),
                     *_bullets([f"{x['text']} — {x['subject']}" for x in a.related.get("outcomes", [])[:4]], st)]
            E.append(KeepTogether(block[:3]))
            E += block[3:]
    else:
        E.append(P("Análisis de compatibilidad no ejecutado.", st["base"]))

    # ── 5. Oportunidades por semestre
    E.append(Paragraph("5. Oportunidades por semestre", st["h1"]))
    academic = [o for o in opps if o.stage != "practica" and o.career_id]
    if academic:
        rows = []
        for o in sorted(academic, key=lambda o: (o.details.get("carrera", ""), o.semester or 99)):
            det = o.details
            rows.append([det.get("carrera"), str(o.semester or "s/i"),
                         ", ".join(x["nombre"] for x in det.get("asignaturas", [])[:2]), o.title,
                         o.problem, ", ".join(det.get("entregables", [])[:3]), "; ".join(det.get("competencias", [])[:2])])
        E.append(_grid(["Carrera", "Sem.", "Asignatura", "Proyecto recomendado", "Problemática", "Entregables",
                        "Competencias"], rows, st,
                       [2.4 * cm, 1 * cm, 2.4 * cm, 3 * cm, 3.2 * cm, 2.5 * cm, 2.5 * cm]))
    else:
        E.append(P("No se han generado oportunidades.", st["base"]))

    # ── 6. Prácticas
    E.append(Paragraph("6. Oportunidades de práctica", st["h1"]))
    practice = [o for o in opps if o.stage == "practica"]
    if practice:
        E.append(_grid(["Carrera", "Áreas de desempeño", "Funciones potenciales", "Competencias", "Perfil recomendado"],
                       [[o.details.get("carrera"), ", ".join(o.details.get("areas_desempeno", [])),
                         "; ".join(o.details.get("funciones", []) + o.details.get("cargos_posibles", [])),
                         "; ".join(o.details.get("competencias", [])[:3]), o.details.get("perfil_estudiante")]
                        for o in practice], st, [2.8 * cm, 2.8 * cm, 4 * cm, 3.7 * cm, 3.7 * cm]))
    else:
        E.append(P("Sin oportunidades de práctica identificadas.", st["base"]))

    # ── 7. Propuesta de vinculación
    E.append(Paragraph("7. Propuesta de vinculación", st["h1"]))
    main = next((o for o in opps if o.stage == "intermedio"), opps[0] if opps else None)
    if main:
        det = main.details
        participants = [det.get("carrera") or ", ".join(det.get("carreras", [])), "Docente guía",
                        "Contraparte de la empresa", "Unidad de vinculación con el medio"]
        E += [Paragraph(main.title, st["h2"]), P(main.description, st["base"]),
              _kv_table([("Categoría", CATEGORIES.get(main.category)), ("Etapa", STAGES.get(main.stage)),
                         ("Objetivo general", det.get("objetivo_general")),
                         ("Objetivos específicos", "; ".join(det.get("objetivos_especificos", []))),
                         ("Actividades", "; ".join(det.get("actividades", []))), ("Duración", det.get("duracion")),
                         ("Recursos", "; ".join(det.get("recursos", []))), ("Participantes", "; ".join(participants)),
                         ("Indicadores", "; ".join(det.get("indicadores", []))),
                         ("Beneficios esperados", f"Empresa: {det.get('beneficio_empresa')} Estudiantes: "
                                                  f"{det.get('beneficio_estudiante')}"),
                         ("Información pendiente de validar", "; ".join(det.get("pendiente_validar", [])))], st)]
    else:
        E.append(P("Sin propuesta generada.", st["base"]))

    # ── 8. Priorización
    level, prows = _priority(company, analyses)
    E += [Paragraph("8. Priorización institucional", st["h1"]), _kv_table(prows, st),
          Paragraph("Recomendaciones", st["h2"]),
          *_bullets(["Realizar una reunión de diagnóstico para validar las oportunidades inferidas.",
                     "Verificar datos de identificación y contacto antes de un acercamiento formal.",
                     f"Prioridad de contacto sugerida: {level}."] +
                    (["Completar información de tamaño con la nómina SII o directamente con la empresa."]
                     if company.size == "desconocido" else []), st)]

    # ── 9. Fuentes y limitaciones
    E.append(Paragraph("9. Fuentes y limitaciones", st["h1"]))
    E.append(_grid(["Fuente", "URL", "Fecha de consulta", "Confianza"],
                   [[SOURCE_LABELS.get(x.source, x.source), x.source_url or "", x.retrieved_at.strftime("%d-%m-%Y"),
                     f"{x.confidence:.2f}"] for x in company.sources], st, [3.5 * cm, 8.5 * cm, 2.8 * cm, 2.2 * cm]))
    missing = [lbl for f, lbl in [("rut", "RUT"), ("legal_name", "Razón social"), ("phone", "Teléfono"),
                                  ("email", "Correo"), ("website", "Sitio web"), ("products_services", "Productos y servicios")]
               if not getattr(company, f)]
    if company.size == "desconocido":
        missing.append("Tamaño de empresa")
    limitations = sorted({lim for a, _ in analyses[:3] for lim in a.limitations})
    E += [Paragraph("Información no disponible", st["h2"]), *_bullets(missing, st),
          Paragraph("Datos que requieren validación", st["h2"]),
          *_bullets([f"{f.title} ({CLASSIFICATIONS[f.classification]})" for f in d["findings"]
                     if f.classification != "necesidad_comprobada"], st),
          Paragraph("Limitaciones del análisis", st["h2"]), *_bullets(limitations, st)]

    doc.build(E, onFirstPage=on_cover, onLaterPages=on_page)
    return out_path


def generate_report(db: Session, company: Company, user_id: int | None, options: dict | None = None) -> Report:
    s = get_settings()
    year = utcnow().year
    n = (db.scalar(select(func.count(Report.id))) or 0) + 1
    code = f"TCA-{year}-{n:05d}"
    while db.scalar(select(Report).where(Report.code == code)):
        n += 1
        code = f"TCA-{year}-{n:05d}"
    path = s.storage_dir / "reports" / f"{code}.pdf"
    render_pdf(db, company, path, code, options)
    rep = Report(code=code, company_id=company.id, file_path=str(path), options=options, generated_by=user_id)
    db.add(rep)
    from app.services.events import audit

    audit(db, user_id, "informe.generado", "informe", code, {"empresa_id": company.id})
    db.commit()
    return rep
