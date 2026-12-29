"""Pruebas de integración de la API (flujo completo sin servicios externos)."""
import io
import time

from app.core.db import SessionLocal
from app.services.companies import upsert_candidate
from app.services.connectors.base import CompanyCandidate


def test_health_and_auth(client, admin_headers):
    assert client.get("/api/health").json()["status"] == "ok"
    assert client.get("/api/auth/me").status_code == 401
    me = client.get("/api/auth/me", headers=admin_headers).json()
    assert me["role"] == "administrador" and "users.manage" in me["permissions"]
    assert client.post("/api/auth/login", data={"username": "admin@test.local", "password": "mala"}).status_code == 401


def test_permissions(client, reader_headers):
    r = client.post("/api/companies", headers=reader_headers, json={"name": "Empresa Prueba"})
    assert r.status_code == 403
    assert client.get("/api/companies", headers=reader_headers).status_code == 200


def test_dedupe_across_sources():
    db = SessionLocal()
    a, new_a = upsert_candidate(db, CompanyCandidate(source="osm", external_id="node/999", name="Panadería Los Andes",
                                                     lat=-33.4500, lon=-70.6600, rubro="alimentacion", confidence=0.6))
    b, new_b = upsert_candidate(db, CompanyCandidate(source="google_places", external_id="gp-1",
                                                     name="PANADERIA LOS ANDES", lat=-33.4502, lon=-70.6601,
                                                     phone="+56 2 2222 2222", confidence=0.7))
    db.commit()
    assert new_a and not new_b and a.id == b.id
    assert {s.source for s in a.sources} == {"osm", "google_places"}
    assert a.verification_status == "parcialmente_verificado"
    assert a.field_provenance["phone"]["source"] == "google_places"
    # Re-consulta de la misma fuente no duplica
    c, new_c = upsert_candidate(db, CompanyCandidate(source="osm", external_id="node/999", name="Panadería Los Andes",
                                                     lat=-33.4500, lon=-70.6600))
    assert not new_c and c.id == a.id
    db.close()


def _company(client, headers, **kw):
    body = {"name": "Transportes Prueba Integración", "lat": -33.40, "lon": -70.60, "comuna": "Providencia",
            "region": "Metropolitana de Santiago", "rubro": "transporte_logistica", "phone": "+56 2 3333 4444",
            "activity": "Transporte de carga por carretera", "source_note": "Prueba automatizada", **kw}
    r = client.post("/api/companies", headers=headers, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_full_pipeline(client, admin_headers, monkeypatch):
    c = _company(client, admin_headers)
    assert c["size"] == "desconocido" and c["field_provenance"]["phone"]["source"] == "registro_manual"
    # duplicado
    assert client.post("/api/companies", headers=admin_headers,
                       json={"name": "TRANSPORTES PRUEBA INTEGRACION", "lat": -33.40, "lon": -70.60}).status_code == 409

    # Diagnóstico por reglas: sin sitio web + regla sectorial
    d = client.post(f"/api/companies/{c['id']}/diagnosis", headers=admin_headers).json()
    classes = {f["classification"] for f in d["items"]}
    assert "oportunidad_inferida" in classes and "pendiente_validacion" in classes
    assert all(f["classification"] != "necesidad_comprobada" for f in d["items"])

    # Necesidad comprobada registrada por la institución
    r = client.post(f"/api/companies/{c['id']}/findings", headers=admin_headers,
                    json={"area": "logistica", "title": "Planificación manual de rutas",
                          "description": "La empresa planifica rutas en papel.", "evidence": "Reunión con jefatura"})
    assert r.status_code == 201 and r.json()["source"] == "diagnostico_directo"

    # Compatibilidad: ponderación transparente
    an = client.post(f"/api/companies/{c['id']}/analyze", headers=admin_headers).json()
    assert len(an) == 3
    top = an[0]
    assert "Logística" in top["career_name"]
    assert abs(sum(f["contribution"] for f in top["factors"]) - top["score"]) < 0.5
    assert top["need_verified"] is True
    assert any("DEMOSTRATIVOS" in lim for lim in top["limitations"])
    assert {f["key"] for f in top["factors"]} == {"rubro_carrera", "competencias_necesidades", "resultados_proyectos",
                                                  "preparacion_curricular", "viabilidad"}

    # Oportunidades
    opps = client.post(f"/api/companies/{c['id']}/opportunities/generate", headers=admin_headers).json()
    assert opps, "debe generar oportunidades"
    stages = {o["stage"] for o in opps}
    assert "practica" in stages and stages & {"inicial", "intermedio", "avanzado"}
    o = next(o for o in opps if o["stage"] != "practica" and o["career_id"])
    for k in ("objetivo_general", "objetivos_especificos", "actividades", "entregables", "duracion", "recursos",
              "indicadores", "beneficio_empresa", "beneficio_estudiante", "pendiente_validar", "asignaturas"):
        assert k in o["details"], k

    # IA no configurada → error explícito, no simulado
    assert client.post(f"/api/opportunities/{o['id']}/enrich-ai", headers=admin_headers).status_code == 503

    # Banco de desafíos
    ch = client.post(f"/api/opportunities/{o['id']}/to-challenge", headers=admin_headers)
    assert ch.status_code == 201
    chid = ch.json()["id"]
    assert client.post(f"/api/opportunities/{o['id']}/to-challenge", headers=admin_headers).status_code == 409
    up = client.patch(f"/api/challenges/{chid}", headers=admin_headers, json={"status": "aprobado", "priority": "alta"})
    assert up.json()["status"] == "aprobado"
    assert any(x["id"] == chid for x in client.get("/api/challenges?status=aprobado", headers=admin_headers).json())

    # CRM
    assert client.post(f"/api/companies/{c['id']}/contacts", headers=admin_headers,
                       json={"name": "Jefa de Operaciones", "position": "Operaciones"}).status_code == 201
    assert client.post(f"/api/companies/{c['id']}/interactions", headers=admin_headers,
                       json={"kind": "reunion", "summary": "Reunión inicial"}).status_code == 201
    assert client.post(f"/api/companies/{c['id']}/followups", headers=admin_headers,
                       json={"due_date": "2026-01-15", "description": "Enviar propuesta"}).status_code == 201
    up = client.post(f"/api/companies/{c['id']}/attachments", headers=admin_headers,
                     files={"file": ("acta.txt", b"acta", "text/plain")})
    assert up.status_code == 201
    crm = client.get(f"/api/companies/{c['id']}/crm", headers=admin_headers).json()
    assert crm["linkage_status"] == "contactada" and len(crm["followups"]) == 1
    assert client.get("/api/automations/followups/due?days=3650", headers=admin_headers).json()

    # Informe PDF
    prev = client.get(f"/api/reports/preview/{c['id']}", headers=admin_headers)
    assert prev.status_code == 200 and prev.content[:4] == b"%PDF"
    rep = client.post(f"/api/reports/{c['id']}", headers=admin_headers).json()
    assert rep["code"].startswith("TCA-")
    f = client.get(f"/api/reports/{rep['id']}/file", headers=admin_headers)
    assert f.content[:4] == b"%PDF" and len(f.content) > 5000

    # Dashboard
    dash = client.get("/api/dashboard", headers=admin_headers).json()
    assert dash["kpis"]["empresas_identificadas"] >= 1
    assert dash["kpis"]["proyectos_aprobados"] >= 1
    assert client.get("/api/compatibility?min_score=0", headers=admin_headers).json()


def test_website_enrichment_mocked(client, admin_headers, monkeypatch):
    import app.services.companies as svc

    fake = {"final_url": "http://ejemplo-prueba.cl/", "https": False, "title": "Ejemplo", "description": "Desc",
            "emails": ["contacto@ejemplo-prueba.cl"], "phones": [], "social": {}, "has_contact_form": False,
            "ecommerce_signals": [], "has_viewport_meta": True, "status_code": 200,
            "retrieved_at": "2026-12-01T00:00:00+00:00"}
    monkeypatch.setattr(svc, "fetch_website", lambda url: fake)
    c = _company(client, admin_headers, name="Comercial Web Prueba", lat=-33.41, lon=-70.61, rubro="comercio",
                 website="ejemplo-prueba.cl", phone=None)
    r = client.post(f"/api/companies/{c['id']}/enrich-website", headers=admin_headers).json()
    assert r["company"]["email"] == "contacto@ejemplo-prueba.cl"
    assert r["company"]["field_provenance"]["email"]["source"] == "sitio_web"
    d = client.post(f"/api/companies/{c['id']}/diagnosis", headers=admin_headers).json()
    rules = {f["rule_id"] for f in d["items"]}
    assert "R02" in rules  # sin HTTPS → oportunidad inferida con evidencia
    assert "R04" in rules  # comercio sin e-commerce → pendiente de validación


def test_curriculum_upload_review_approve(client, admin_headers):
    import docx

    from tests.test_unit import PROGRAMA

    d = docx.Document()
    for line in PROGRAMA.replace("Técnico en Logística", "Técnico en Logística Portuaria").splitlines():
        d.add_paragraph(line)
    buf = io.BytesIO()
    d.save(buf)
    r = client.post("/api/curriculum/documents", headers=admin_headers,
                    files={"file": ("programa.docx", buf.getvalue(),
                                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
                    data={"method": "auto"})
    assert r.status_code == 201
    doc_id = r.json()["id"]
    for _ in range(20):
        doc = client.get(f"/api/curriculum/documents/{doc_id}", headers=admin_headers).json()
        if doc["status"] != "procesando":
            break
        time.sleep(0.2)
    assert doc["status"] == "en_revision" and doc["extraction_method"] == "reglas"
    assert any("reglas" in w for w in doc["extraction"]["warnings"])  # IA no configurada: se informa
    ext = doc["extraction"]
    ext["careers"][0]["subjects"][0]["semester"] = 2
    assert client.put(f"/api/curriculum/documents/{doc_id}/extraction", headers=admin_headers,
                      json={"extraction": ext}).status_code == 200
    ap = client.post(f"/api/curriculum/documents/{doc_id}/approve", headers=admin_headers).json()
    assert ap["summary"]["asignaturas"] == 1 and ap["summary"]["fragmentos_indexados"] >= 1
    res = client.post("/api/curriculum/search", headers=admin_headers, json={"query": "control de inventario"}).json()
    assert res and any(x.get("filename") == "programa.docx" for x in res)
    ask = client.post("/api/curriculum/ask", headers=admin_headers, json={"query": "¿qué se aprende de inventarios?"}).json()
    assert ask["mode"] == "solo_recuperacion" and ask["context"]
    tree = client.get("/api/curriculum/tree", headers=admin_headers).json()
    assert any(c["name"] == "Técnico en Logística Portuaria" for inst in tree for s in inst["schools"] for c in s["careers"])


def test_upload_rejects_bad_format(client, admin_headers):
    r = client.post("/api/curriculum/documents", headers=admin_headers, files={"file": ("x.exe", b"MZ", "application/octet-stream")})
    assert r.status_code == 400


def test_settings_and_weights(client, admin_headers, reader_headers):
    st = client.get("/api/settings/status", headers=admin_headers).json()
    gp = next(c for c in st["connectors"] if c["name"] == "google_places")
    assert gp["configured"] is False and st["llm"]["configured"] is False
    assert client.put("/api/settings/weights", headers=reader_headers, json={
        "rubro_carrera": 1, "competencias_necesidades": 0, "resultados_proyectos": 0, "preparacion_curricular": 0,
        "viabilidad": 0}).status_code == 403
    r = client.put("/api/settings/weights", headers=admin_headers, json={
        "rubro_carrera": 0.3, "competencias_necesidades": 0.2, "resultados_proyectos": 0.2,
        "preparacion_curricular": 0.15, "viabilidad": 0.15})
    assert r.status_code == 200
    assert client.get("/api/settings/audit", headers=admin_headers).json()


def test_search_requires_location(client, admin_headers):
    r = client.post("/api/territory/search", headers=admin_headers, json={"radius_km": 2})
    assert r.status_code == 400
