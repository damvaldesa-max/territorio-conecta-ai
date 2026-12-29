"""Datos iniciales.

- Usuario administrador (credenciales desde ADMIN_EMAIL / ADMIN_PASSWORD).
- Currículo DEMOSTRATIVO opcional (SEED_DEMO=1 o desde Configuración). Todas las entidades quedan con
  is_demo=True y el sufijo «[DEMO]». NO se crean empresas ficticias: las empresas provienen solo de fuentes reales.
"""
import logging
import os
import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.security import hash_password
from app.models import Career, Competency, Institution, LearningOutcome, LearningUnit, School, Subject, User
from app.services.curriculum.ingest import reindex_careers
from app.services.taxonomy import bloom_level, infer_career_areas

log = logging.getLogger("seed")

DEMO = [
    {
        "school": "Escuela de Tecnología [DEMO]",
        "name": "Ingeniería en Informática [DEMO]", "semesters": 8, "level": "Profesional",
        "profile": "Profesional capaz de analizar, diseñar, desarrollar e implementar soluciones de software, "
                   "gestionar datos e infraestructura tecnológica y apoyar la transformación digital de organizaciones.",
        "practice": "Práctica profesional de 360 horas al término del séptimo semestre, en funciones de desarrollo, "
                    "soporte, análisis de datos o gestión de TI.",
        "competencies": [
            ("CE1", "Desarrollar soluciones de software que respondan a requerimientos de organizaciones, aplicando metodologías ágiles."),
            ("CE2", "Diseñar y administrar bases de datos y sistemas de información para la toma de decisiones."),
            ("CE3", "Implementar infraestructura de redes y medidas de ciberseguridad en organizaciones."),
            ("CE4", "Analizar datos de procesos de negocio para proponer mejoras basadas en evidencia."),
            ("CG1", "Comunicar de forma efectiva en contextos profesionales y trabajar colaborativamente."),
        ],
        "subjects": [
            (1, "Fundamentos de Programación", ["Identificar estructuras básicas de programación.", "Aplicar algoritmos simples para resolver problemas."]),
            (1, "Introducción a los Sistemas de Información", ["Describir los sistemas de información de una organización.", "Reconocer procesos de negocio y su soporte tecnológico."]),
            (2, "Programación Orientada a Objetos", ["Aplicar principios de orientación a objetos en el desarrollo de programas."]),
            (3, "Bases de Datos", ["Diseñar modelos de datos relacionales.", "Aplicar consultas SQL para obtener información de negocio."]),
            (3, "Análisis de Procesos de Negocio", ["Analizar procesos organizacionales para identificar oportunidades de digitalización."]),
            (4, "Desarrollo Web", ["Desarrollar aplicaciones web responsivas para organizaciones.", "Diseñar interfaces centradas en el usuario."]),
            (5, "Redes y Comunicaciones", ["Implementar redes de datos para pequeñas organizaciones."]),
            (5, "Ingeniería de Software", ["Gestionar proyectos de software con metodologías ágiles.", "Analizar requerimientos con contrapartes externas."]),
            (6, "Ciberseguridad", ["Evaluar riesgos de seguridad de la información.", "Implementar controles de seguridad en sitios y sistemas web."]),
            (6, "Inteligencia de Negocios", ["Diseñar tableros de indicadores para la toma de decisiones.", "Analizar datos de ventas e inventario."]),
            (7, "Proyecto de Integración Tecnológica", ["Implementar soluciones tecnológicas integradas en una organización real.", "Evaluar el impacto de la solución implementada."]),
            (8, "Proyecto de Título", ["Formular y desarrollar un proyecto de ingeniería que resuelva una necesidad de una organización."]),
        ],
    },
    {
        "school": "Escuela de Negocios [DEMO]",
        "name": "Técnico en Logística [DEMO]", "semesters": 4, "level": "Técnico de nivel superior",
        "profile": "Técnico que gestiona operaciones de bodega, inventario, abastecimiento y distribución, "
                   "aplicando herramientas de planificación y control.",
        "practice": "Práctica laboral de 320 horas en centros de distribución, bodegas o áreas de abastecimiento.",
        "competencies": [
            ("CE1", "Gestionar inventarios y operaciones de bodega aplicando normas de seguridad."),
            ("CE2", "Planificar rutas y procesos de distribución de productos."),
            ("CE3", "Controlar indicadores logísticos para la mejora de procesos."),
        ],
        "subjects": [
            (1, "Fundamentos de Logística", ["Describir la cadena de suministro y sus actores.", "Identificar procesos logísticos de una empresa."]),
            (1, "Seguridad en Bodegas", ["Reconocer riesgos laborales en operaciones de bodega."]),
            (2, "Gestión de Inventarios", ["Aplicar métodos de control de inventario y reducción de mermas."]),
            (2, "Planilla de Cálculo para Logística", ["Utilizar planillas para registrar y analizar datos logísticos."]),
            (3, "Distribución y Transporte", ["Planificar rutas de distribución optimizando costos.", "Analizar la gestión de flota."]),
            (3, "Indicadores Logísticos", ["Analizar indicadores de desempeño logístico.", "Proponer mejoras a procesos de abastecimiento."]),
            (4, "Proyecto Logístico Integrado", ["Implementar mejoras logísticas en una organización real."]),
        ],
    },
    {
        "school": "Escuela de Negocios [DEMO]",
        "name": "Ingeniería en Administración de Empresas [DEMO]", "semesters": 8, "level": "Profesional",
        "profile": "Profesional que gestiona áreas administrativas, comerciales, financieras y de personas, "
                   "con orientación a la innovación y la sostenibilidad de las organizaciones.",
        "practice": "Práctica profesional de 400 horas en áreas de administración, finanzas, marketing o recursos humanos.",
        "competencies": [
            ("CE1", "Gestionar recursos financieros y costos de una organización."),
            ("CE2", "Diseñar estrategias de marketing y ventas, incluyendo canales digitales."),
            ("CE3", "Gestionar personas y procesos administrativos."),
            ("CE4", "Formular planes de negocio e innovación para micro y pequeñas empresas."),
        ],
        "subjects": [
            (1, "Introducción a la Administración", ["Describir las funciones administrativas de una organización."]),
            (2, "Contabilidad General", ["Aplicar registros contables básicos."]),
            (3, "Marketing", ["Analizar el mercado y el comportamiento del consumidor.", "Diseñar acciones de comunicación en redes sociales."]),
            (4, "Gestión de Costos", ["Calcular costos y márgenes de productos y servicios."]),
            (5, "Marketing Digital", ["Diseñar estrategias de presencia digital y comercio electrónico."]),
            (5, "Gestión de Personas", ["Analizar procesos de reclutamiento y clima laboral."]),
            (6, "Finanzas para Pymes", ["Evaluar la situación financiera de micro y pequeñas empresas."]),
            (7, "Innovación y Emprendimiento", ["Formular modelos de negocio innovadores.", "Evaluar la factibilidad de proyectos."]),
            (8, "Taller de Consultoría Empresarial", ["Implementar una consultoría integral en una empresa del territorio."]),
        ],
    },
]


def ensure_admin(db: Session) -> None:
    s = get_settings()
    if db.scalar(select(User).where(User.role == "administrador", User.is_service.is_(False))):
        return
    password = s.admin_password or secrets.token_urlsafe(12)
    db.add(User(email=s.admin_email.lower(), full_name="Administración", role="administrador",
                hashed_password=hash_password(password)))
    db.commit()
    if not s.admin_password:
        log.warning("ADMIN_PASSWORD no definido. Contraseña generada para %s: %s (cámbiela al ingresar)",
                    s.admin_email, password)


def seed_demo_curriculum(db: Session) -> int:
    if db.scalar(select(Career).where(Career.is_demo.is_(True))):
        return 0
    inst = Institution(name="Institución Demostrativa [DEMO]", is_demo=True)
    db.add(inst)
    db.flush()
    schools: dict[str, School] = {}
    ids = set()
    for c in DEMO:
        school = schools.get(c["school"])
        if not school:
            school = School(institution_id=inst.id, name=c["school"], is_demo=True)
            db.add(school)
            db.flush()
            schools[c["school"]] = school
        career = Career(school_id=school.id, name=c["name"], total_semesters=c["semesters"], degree_level=c["level"],
                        graduate_profile=c["profile"], practice_requirements=c["practice"], approved=True,
                        is_demo=True, areas=infer_career_areas(c["name"], c["profile"]))
        db.add(career)
        db.flush()
        ids.add(career.id)
        for code, text in c["competencies"]:
            db.add(Competency(career_id=career.id, code=code, text=text,
                              kind="generica" if code.startswith("CG") else "especifica"))
        for sem, name, outcomes in c["subjects"]:
            subj = Subject(career_id=career.id, name=name, semester=sem)
            db.add(subj)
            db.flush()
            unit = LearningUnit(subject_id=subj.id, name="Unidad 1", position=0)
            db.add(unit)
            db.flush()
            for o in outcomes:
                db.add(LearningOutcome(subject_id=subj.id, unit_id=unit.id, text=o, bloom_level=bloom_level(o)))
    db.commit()
    reindex_careers(db, ids)
    return len(ids)


def remove_demo_curriculum(db: Session) -> int:
    n = 0
    for inst in db.scalars(select(Institution).where(Institution.is_demo.is_(True))):
        db.delete(inst)
    for c in db.scalars(select(Career).where(Career.is_demo.is_(True))):
        db.delete(c)
        n += 1
    db.commit()
    return n


def main():
    db = SessionLocal()
    try:
        ensure_admin(db)
        if os.getenv("SEED_DEMO", "0") == "1":
            n = seed_demo_curriculum(db)
            if n:
                log.info("Currículo demostrativo cargado: %s carreras [DEMO]", n)
    finally:
        db.close()


if __name__ == "__main__":
    from app.core.logging import setup_logging

    setup_logging()
    main()
