"""Pruebas unitarias de reglas de negocio, conectores y extracción curricular."""
import io

from app.services.connectors.osm import build_overpass_query, parse_overpass
from app.services.connectors.sii import iter_rows, name_key, name_similarity
from app.services.connectors.website import analyze_html
from app.services.curriculum.extract import extract
from app.services.curriculum.parser import parse_document, parse_semester, parse_tables
from app.services.embeddings import cosine, embed_texts
from app.services.geo import haversine_m
from app.services.taxonomy import (bloom_level, classify_osm, infer_career_areas, sector_area_affinity,
                                   size_from_sii_tramo, stage_for)


def test_classify_osm():
    assert classify_osm({"office": "it"})[0] == "tecnologia"
    assert classify_osm({"amenity": "restaurant"})[0] == "alimentacion"
    assert classify_osm({"shop": "hardware"})[0] == "construccion"
    assert classify_osm({"shop": "clothes"})[0] == "comercio"
    assert classify_osm({"foo": "bar"})[0] == "otros"


def test_size_never_inferred_without_tramo():
    assert size_from_sii_tramo(None) == "desconocido"
    assert size_from_sii_tramo("") == "desconocido"
    assert size_from_sii_tramo("1") == "desconocido"  # sin ventas / sin información
    assert size_from_sii_tramo("3") == "micro"
    assert size_from_sii_tramo("6") == "pequena"
    assert size_from_sii_tramo("9") == "mediana"
    assert size_from_sii_tramo("12") == "grande"
    assert size_from_sii_tramo("Pequeña empresa") == "pequena"


def test_bloom_and_stage():
    assert bloom_level("Identificar los procesos de la empresa") == 1
    assert bloom_level("Implementar soluciones integradas") == 6
    assert stage_for(1, 8, 1.0) == "inicial"
    assert stage_for(8, 8, 6.0) == "avanzado"
    assert stage_for(2, 8, None) == "inicial"
    assert stage_for(7, 8, None) == "avanzado"


def test_areas_and_affinity():
    assert "informatica" in infer_career_areas("Ingeniería en Informática")
    assert "logistica" in infer_career_areas("Técnico en Logística")
    assert sector_area_affinity("transporte_logistica", "logistica") == 1.0
    assert sector_area_affinity("otros", "administracion") > 0  # área transversal


def test_haversine():
    # Plaza de Armas de Santiago → Palacio de La Moneda ≈ 0,8 km
    d = haversine_m(-33.4378, -70.6504, -33.4429, -70.6539)
    assert 500 < d < 900


def test_overpass_query_and_parse():
    q = build_overpass_query(-33.45, -70.66, 2000)
    assert "around:2000" in q and '"name"' in q
    data = {"elements": [
        {"type": "node", "id": 1, "lat": -33.45, "lon": -70.66, "timestamp": "2024-01-02T10:00:00Z",
         "tags": {"name": "Ferretería X", "shop": "hardware", "phone": "+56 2 1234 5678", "addr:street": "Calle",
                  "addr:housenumber": "12", "website": "https://x.cl"}},
        {"type": "way", "id": 2, "center": {"lat": -33.46, "lon": -70.65}, "tags": {"name": "Taller Y", "craft": "carpenter"}},
        {"type": "node", "id": 3, "lat": 0, "lon": 0, "tags": {"shop": "bakery"}},  # sin nombre: descartado
    ]}
    out = parse_overpass(data)
    assert len(out) == 2
    a = out[0]
    assert a.source == "osm" and a.external_id == "node/1"
    assert a.source_url == "https://www.openstreetmap.org/node/1"
    assert a.rubro == "construccion" and a.address == "Calle 12" and a.phone
    assert a.source_updated_at.year == 2024
    assert out[1].lat == -33.46


def test_analyze_html():
    html = """<html><head><title>Panadería Sol</title><meta name="description" content="Pan artesanal">
    </head><body><a href="https://instagram.com/sol">ig</a><a href="tel:+56912345678">llamar</a>
    contacto: ventas@sol.cl <form><input name="email"></form></body></html>"""
    d = analyze_html("http://sol.cl/", html)
    assert d["https"] is False
    assert d["title"] == "Panadería Sol" and d["description"] == "Pan artesanal"
    assert d["social"]["instagram"].startswith("https://instagram.com")
    assert d["emails"] == ["ventas@sol.cl"] and d["phones"] == ["+56912345678"]
    assert d["has_contact_form"] and d["has_viewport_meta"] is False


def test_sii_rows_and_names():
    txt = ("RUT\tDV\tRazón social\tTramo según ventas\tNúmero de trabajadores dependientes informados\tRegión\tComuna\t"
           "Actividad económica\n76123456\t7\tFERRETERIA X SPA\t4\t3\tMetropolitana\tSantiago\tVenta de ferretería\n")
    rows = list(iter_rows(txt.encode(), "nomina.txt"))
    assert rows[0]["rut"] == "76123456-7" and rows[0]["size"] == "micro" and rows[0]["comuna"] == "Santiago"
    assert name_key("Ferretería X SpA") == name_key("FERRETERIA X")
    assert name_similarity("Ferretería X", "FERRETERIA X SPA") == 1.0
    assert name_similarity("Ferretería X", "Panadería Z") < 0.7


def test_embeddings_local():
    v = embed_texts(["gestión de inventarios y bodega", "control de inventario en bodegas", "cocina internacional"])
    assert len(v[0]) == 1024
    assert cosine(v[0], v[1]) > cosine(v[0], v[2])


PROGRAMA = """PROGRAMA DE ASIGNATURA
Carrera: Técnico en Logística
Asignatura: Gestión de Inventarios
Código: LOG-201
Semestre: II
Descripción
Asignatura teórico-práctica orientada al control de existencias.
Competencias
CE1: Gestionar inventarios y operaciones de bodega aplicando normas de seguridad.
Resultados de aprendizaje
1. Aplicar métodos de control de inventario.
2. Analizar indicadores de rotación y mermas.
Unidad 1: Fundamentos de inventario
Unidad 2: Control y auditoría de existencias
Bibliografía
Libro X
"""


def test_parse_programa():
    d = parse_document(PROGRAMA)
    car = d["careers"][0]
    assert car["name"] == "Técnico en Logística"
    s = car["subjects"][0]
    assert s["name"] == "Gestión de Inventarios" and s["semester"] == 2
    assert len(s["outcomes"]) == 2 and s["outcomes"][0].startswith("Aplicar")
    assert car["competencies"][0]["code"] == "CE1"
    assert [u["name"] for u in s["units"]] == ["Fundamentos de inventario", "Control y auditoría de existencias"]


def test_parse_semester_variants():
    assert parse_semester("Semestre: 3") == 3
    assert parse_semester("Nivel IV") == 4
    assert parse_semester("Quinto semestre") == 5
    assert parse_semester("2° semestre") == 2


def test_parse_tables_malla():
    table = [["Carrera", "Semestre", "Asignatura", "Código", "Resultados de aprendizaje"],
             ["Ing. Informática", "1", "Programación I", "INF101", "Aplicar algoritmos; Identificar estructuras"],
             ["Ing. Informática", "2", "Bases de Datos", "INF201", "Diseñar modelos de datos"]]
    careers = parse_tables([table])
    assert careers[0]["total_semesters"] == 2
    assert careers[0]["subjects"][0]["outcomes"] == ["Aplicar algoritmos", "Identificar estructuras"]


def test_extract_docx_and_csv():
    import docx

    d = docx.Document()
    for line in PROGRAMA.splitlines():
        d.add_paragraph(line)
    buf = io.BytesIO()
    d.save(buf)
    ex = extract(buf.getvalue(), "programa.docx")
    assert "Gestión de Inventarios" in ex.text
    ex2 = extract("Asignatura;Semestre\nCálculo;1\n".encode(), "malla.csv")
    assert ex2.tables[0][1] == ["Cálculo", "1"]


def test_pick_geocode_hit_prefers_matching_comuna():
    from app.services.companies import pick_geocode_hit

    hits = [{"label": "Plaza de Armas, Camarico, Curepto", "lat": -35.1, "lon": -71.9, "comuna": "Gualleco"},
            {"label": "Plaza de Armas, Talca", "lat": -35.4265, "lon": -71.6554, "comuna": "Talca"}]
    assert pick_geocode_hit(hits, "Plaza de Armas, Talca, Chile")["comuna"] == "Talca"
    assert pick_geocode_hit(hits, "Plaza de Armas")["comuna"] == "Gualleco"
    assert pick_geocode_hit(hits, "Plaza de Armas, Linares") is None


def test_overpass_json_error_is_not_silent(monkeypatch):
    import httpx
    import pytest
    from app.services.connectors import osm

    class R:
        headers = {"content-type": "application/json"}
        def raise_for_status(self): pass
        def json(self): return {"error": "Your queries are permanently banned"}

    monkeypatch.setattr(httpx, "post", lambda *a, **k: R())
    with pytest.raises(RuntimeError, match="banned"):
        osm.OverpassConnector().search_area(-35.42, -71.66, 1000)


def test_google_places_sweep_finds_every_place_in_dense_area(monkeypatch):
    """Simula 600 lugares en 1 km: la API devuelve máx. 20 por consulta; el barrido debe encontrarlos todos."""
    import math
    import random

    import httpx
    from app.core.config import get_settings
    from app.services.connectors import google_places as gp
    from app.services.geo import haversine_m

    lat0, lon0, R = -35.4265, -71.6660, 1000
    rnd = random.Random(7)
    places = []
    for i in range(600):
        d, a = R * math.sqrt(rnd.random()), rnd.random() * 2 * math.pi
        places.append({"id": f"p{i}", "displayName": {"text": f"Lugar {i}"}, "types": ["store"],
                       "location": {"latitude": lat0 + d * math.sin(a) / 111320,
                                    "longitude": lon0 + d * math.cos(a) / (111320 * math.cos(math.radians(lat0)))}})

    class Resp:
        status_code = 200
        def __init__(self, data): self._d = data
        def json(self): return self._d

    def fake_post(self, url, headers=None, json=None):
        c = json["locationRestriction"]["circle"]
        la, lo, rad = c["center"]["latitude"], c["center"]["longitude"], c["radius"]
        hits = sorted((haversine_m(la, lo, p["location"]["latitude"], p["location"]["longitude"]), p["id"], p)
                      for p in places)
        return Resp({"places": [p for dist, _, p in hits if dist <= rad][:20]})

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "clave-de-prueba")
    get_settings.cache_clear()
    try:
        res = gp.GooglePlacesConnector().run(lat0, lon0, R)
    finally:
        monkeypatch.delenv("GOOGLE_PLACES_API_KEY")
        get_settings.cache_clear()
    assert res.status == "ok", res.message
    assert {c.external_id for c in res.candidates} == {p["id"] for p in places}
    assert "área cubierta completa" in res.message
    print("\nMENSAJE:", res.message)
