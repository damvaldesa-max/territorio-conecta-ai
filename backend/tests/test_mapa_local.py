import sqlite3

import pytest

from app.mapa_local import SCHEMA
from app.models import Company
from app.services.companies import territorial_search
from app.services.connectors import mapa_local
from app.services.connectors.direcciones import Geocoder, split_address
from app.services.taxonomy import classify_sii


@pytest.mark.parametrize("calle,numero,esperado", [
    ("8 ORIENTE 1068", "", ("8 oriente", 1068)), ("MORANDE 835 P 5 OF518", "", ("morande", 835)),
    ("AV 5 DE ABRIL 4000", "", ("5 de abril", 4000)), ("24 SUR", "", ("24 sur", None)),
    ("Calle 3½ Norte", "", ("3 1/2 norte", None)), ("LOS PALTOS", "034", ("los paltos", -34)),
])
def test_split_address(calle, numero, esperado):
    assert split_address(calle, numero) == esperado


def test_geocoder_no_adivina():
    g = Geocoder()
    g.add_number("Talca", "Calle 1 Sur", "100", -35.4200, -71.6600)
    g.add_number("Talca", "Calle 1 Sur", "200", -35.4200, -71.6610)
    lat, lon, prec = g.locate("TALCA", "1 SUR 150")
    assert prec == "numeracion" and lon == pytest.approx(-71.6605)
    assert g.locate("TALCA", "1 SUR 100 OF 3")[2] == "exacta"
    assert g.locate("TALCA", "1 SUR 0150") is None or g.locate("TALCA", "1 SUR 0150")[1] != lon  # otro lado del origen
    assert g.locate("TALCA", "1 SUR 5000") is None
    assert g.locate("TALCA", "CALLE INEXISTENTE 100") is None
    assert g.locate("CURICO", "1 SUR 100") is None


def test_classify_sii():
    assert classify_sii("CONSTRUCCION", "") == "construccion"
    assert classify_sii("INFORMACION Y COMUNICACIONES", "ACTIVIDADES DE PROGRAMACION INFORMATICA") == "tecnologia"
    assert classify_sii("ACTIVIDADES PROFESIONALES, CIENTIFICAS Y TECNICAS", "ACTIVIDADES VETERINARIAS") == "salud"
    assert classify_sii("Valor por Defecto", "") == "otros"


@pytest.fixture
def db():
    from app.core.db import SessionLocal

    session = SessionLocal()
    yield session
    session.rollback()
    session.close()


@pytest.fixture
def mapa(tmp_path, monkeypatch):
    """Mapa local mínimo con datos de prueba (DEMO, no son empresas reales)."""
    path = tmp_path / "mapa.db"
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    con.execute("INSERT INTO osm VALUES ('node/91',-45.0,-72.0,'DemoComuna','DemoRegion','2026-01-01T00:00:00+00:00',"
                "'{\"name\": \"Demo Ferretería Ñandú\", \"shop\": \"hardware\"}')")

    def sii(i, nombre, lat, lon, activa=1, tipo="matriz", tramo="5", comuna="DEMOCOMUNA"):
        con.execute("INSERT INTO sii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (f"{i}{'' if tipo == 'matriz' else '|suc'}", i, nombre, tipo, tramo, 4, "CONSTRUCCION", "", "OBRAS",
                     "CALLE DEMO 1", comuna, comuna.lower(), "DEMO", "2020-01-01", "2025", activa, lat, lon,
                     "exacta" if lat else None))
    sii("91-1", "DEMO FERRETERIA NANDU LTDA", -45.0003, -72.0)   # mismo local que el punto de OSM
    sii("92-2", "DEMO EDIFICIO ALFA SPA", -45.001, -72.0)
    sii("93-3", "DEMO EDIFICIO ALFA LTDA", -45.001, -72.0)       # mismo nombre y edificio, otro RUT
    sii("92-2", "DEMO EDIFICIO ALFA SPA", -45.008, -72.0, tipo="sucursal")
    sii("94-4", "DEMO SIN MOVIMIENTO", -45.001, -72.0, activa=0)
    sii("95-5", "DEMO SIN UBICAR", None, None)
    sii("96-6", "DEMO LEJANA", -45.2, -72.0)
    con.commit()
    con.close()
    monkeypatch.setattr(mapa_local, "db_path", lambda: path)
    return path


def test_busqueda_territorial_con_mapa_local(db, mapa):
    params = {"lat": -45.0, "lon": -72.0, "radius_km": 2, "sources": ["osm", "sii_nomina"]}
    s = territorial_search(db, None, params)
    names = sorted(c.name for c in db.query(Company).filter(Company.name.like("D%emo%") | Company.name.like("DEMO%")))
    assert names == ["DEMO EDIFICIO ALFA LTDA", "DEMO EDIFICIO ALFA SPA", "DEMO EDIFICIO ALFA SPA", "DEMO SIN UBICAR",
                     "Demo Ferretería Ñandú"]
    ferreteria = db.query(Company).filter(Company.name == "Demo Ferretería Ñandú").one()
    assert ferreteria.rut == "91-1" and ferreteria.size == "pequena" and len(ferreteria.sources) == 2
    assert s.results_count == 5 and s.new_count == 5
    again = territorial_search(db, None, params)
    assert (again.results_count, again.new_count) == (5, 0)
    assert territorial_search(db, None, {**params, "include_comuna": False}).results_count == 4


def test_descarga_se_reanuda(tmp_path, monkeypatch):
    """El servidor corta la conexión a mitad de camino: la descarga continúa y el archivo queda íntegro."""
    import threading
    from http.server import BaseHTTPRequestHandler
    from socketserver import TCPServer

    from app import mapa_local as constructor

    data, ranges = bytes(range(256)) * 8000, []

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            start = int((self.headers.get("Range") or "bytes=0-")[6:-1])
            ranges.append(start)
            self.send_response(206 if start else 200)
            self.send_header("ETag", '"v1"')
            self.send_header("Content-Length", str(len(data) - start))
            self.end_headers()
            self.wfile.write(data[start:start + 900_000])  # corta antes de terminar

        def log_message(self, *a):
            pass

    srv = TCPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(constructor.time, "sleep", lambda s: None)
    out = constructor.download(f"http://127.0.0.1:{srv.server_address[1]}/x", tmp_path / "x.bin")
    srv.shutdown()
    assert out.read_bytes() == data and len(ranges) >= 3 and ranges[1] > 0
