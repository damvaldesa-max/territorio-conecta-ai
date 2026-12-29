"""Taxonomías transparentes usadas en clasificación y compatibilidad.

Todo lo que aquí se define es configurable y se expone en la API (/api/settings/taxonomy) para
que la institución pueda auditar los criterios. No contiene datos empresariales.
"""
import re
import unicodedata

# ───────── Rubros empresariales ─────────
RUBROS: dict[str, str] = {
    "comercio": "Comercio minorista y mayorista",
    "alimentacion": "Alimentación y gastronomía",
    "manufactura": "Industria y manufactura",
    "construccion": "Construcción e inmobiliaria",
    "transporte_logistica": "Transporte y logística",
    "salud": "Salud",
    "educacion": "Educación y capacitación",
    "servicios_profesionales": "Servicios profesionales",
    "tecnologia": "Tecnologías de la información y telecomunicaciones",
    "turismo": "Turismo y hotelería",
    "finanzas": "Finanzas y seguros",
    "automotriz": "Automotriz y mantención",
    "agro": "Agricultura, pesca y agroindustria",
    "energia_mineria": "Energía, minería y recursos",
    "servicios_personales": "Servicios personales",
    "otros": "Otros / sin clasificar",
}

# Reglas OSM: (clave, valores o "*", rubro). Se evalúan en orden.
OSM_RULES: list[tuple[str, set[str] | str, str]] = [
    ("office", {"it", "telecommunication", "software"}, "tecnologia"),
    ("shop", {"computer", "electronics", "mobile_phone", "hifi"}, "tecnologia"),
    ("office", {"accountant", "lawyer", "consulting", "architect", "engineer", "notary", "tax_advisor",
                "surveyor", "advertising_agency", "employment_agency", "graphic_design"}, "servicios_profesionales"),
    ("office", {"insurance", "financial", "financial_advisor"}, "finanzas"),
    ("amenity", {"bank", "bureau_de_change"}, "finanzas"),
    ("office", {"estate_agent", "construction_company", "property_management"}, "construccion"),
    ("craft", {"builder", "carpenter", "plumber", "electrician", "roofer", "tiler", "painter",
               "metal_construction", "glaziery", "hvac"}, "construccion"),
    ("shop", {"hardware", "doityourself", "trade"}, "construccion"),
    ("office", {"logistics", "moving_company", "courier"}, "transporte_logistica"),
    ("amenity", {"fuel", "bus_station", "ferry_terminal"}, "transporte_logistica"),
    ("industrial", {"warehouse", "port", "depot"}, "transporte_logistica"),
    ("amenity", {"clinic", "doctors", "dentist", "pharmacy", "hospital", "veterinary"}, "salud"),
    ("healthcare", "*", "salud"),
    ("shop", {"optician", "medical_supply", "hearing_aids"}, "salud"),
    ("amenity", {"school", "college", "university", "kindergarten", "language_school", "driving_school",
                 "training", "music_school"}, "educacion"),
    ("office", {"educational_institution"}, "educacion"),
    ("tourism", {"hotel", "hostel", "guest_house", "motel", "apartment", "chalet", "camp_site"}, "turismo"),
    ("office", {"travel_agent"}, "turismo"),
    ("shop", {"travel_agency"}, "turismo"),
    ("shop", {"car", "car_repair", "car_parts", "tyres", "motorcycle"}, "automotriz"),
    ("amenity", {"car_wash", "car_rental"}, "automotriz"),
    ("craft", {"winery", "brewery", "distillery", "cheese", "beekeeper", "agricultural_engines"}, "agro"),
    ("shop", {"agrarian", "farm", "garden_centre"}, "agro"),
    ("office", {"agriculture", "forestry"}, "agro"),
    ("office", {"energy_supplier", "water_utility"}, "energia_mineria"),
    ("industrial", {"mine", "oil", "gas", "electricity", "power"}, "energia_mineria"),
    ("power", "*", "energia_mineria"),
    ("amenity", {"restaurant", "cafe", "fast_food", "bar", "pub", "food_court", "ice_cream"}, "alimentacion"),
    ("shop", {"bakery", "butcher", "deli", "confectionery", "pastry", "seafood", "greengrocer", "beverages",
              "coffee", "wine", "alcohol", "cheese", "dairy"}, "alimentacion"),
    ("craft", {"bakery", "caterer", "confectionery"}, "alimentacion"),
    ("shop", {"hairdresser", "beauty", "cosmetics", "massage", "tattoo", "laundry", "dry_cleaning"},
     "servicios_personales"),
    ("industrial", "*", "manufactura"),
    ("man_made", {"works"}, "manufactura"),
    ("craft", "*", "manufactura"),
    ("office", {"company"}, "otros"),
    ("shop", "*", "comercio"),
    ("office", "*", "servicios_profesionales"),
]


def classify_osm(tags: dict) -> tuple[str, str]:
    """Devuelve (rubro, actividad_descriptiva) a partir de etiquetas OSM. Solo usa lo declarado."""
    for key, values, rubro in OSM_RULES:
        v = tags.get(key)
        if v and (values == "*" or v in values):
            return rubro, f"{key}={v}"
    return "otros", ""


# ───────── Tamaño empresarial ─────────
SIZES = {
    "micro": "Microempresa",
    "pequena": "Pequeña empresa",
    "mediana": "Mediana empresa",
    "grande": "Gran empresa",
    "desconocido": "Tamaño desconocido",
}


def size_from_sii_tramo(tramo) -> str:
    """Tamaño según tramo de ventas SII (Ley 20.416).

    Tramo 1 = sin ventas/sin información → desconocido. 2-4 micro, 5-7 pequeña, 8-9 mediana,
    10 o más grande (los tramos superiores subdividen ventas > 100.000 UF).
    Acepta también rótulos de texto ("Micro", "Pequeña", ...). Nunca infiere por apariencia.
    """
    if tramo is None:
        return "desconocido"
    s = normalize(str(tramo))
    if not s:
        return "desconocido"
    for key, word in (("micro", "micro"), ("pequena", "pequen"), ("mediana", "median"), ("grande", "grande")):
        if word in s:
            return key
    m = re.search(r"\d+", s)
    if not m:
        return "desconocido"
    n = int(m.group())
    if n <= 1:
        return "desconocido"
    if n <= 4:
        return "micro"
    if n <= 7:
        return "pequena"
    if n <= 9:
        return "mediana"
    return "grande"


# ───────── Áreas disciplinares (para cruzar carreras y rubros) ─────────
AREAS: dict[str, list[str]] = {
    "informatica": ["informatica", "computacion", "software", "programacion", "sistemas", "datos", "redes",
                    "ciberseguridad", "desarrollo", "telecomunicaciones", "inteligencia artificial", "web"],
    "administracion": ["administracion", "gestion", "negocios", "empresa", "emprendimiento", "comercial",
                       "recursos humanos", "personas", "comercio"],
    "contabilidad_finanzas": ["contabilidad", "contador", "auditoria", "finanzas", "tributaria", "costos",
                              "financiera", "presupuesto"],
    "logistica": ["logistica", "transporte", "cadena de suministro", "abastecimiento", "inventario",
                  "bodega", "distribucion", "comercio exterior"],
    "industrial": ["industrial", "procesos", "produccion", "calidad", "manufactura", "operaciones",
                   "mantenimiento", "automatizacion", "mejora continua", "lean"],
    "construccion": ["construccion", "obras", "edificacion", "arquitectura", "civil", "topografia",
                     "dibujo tecnico", "inmobiliaria"],
    "mecanica": ["mecanica", "automotriz", "maquinaria", "vehiculos", "motores", "mecatronica"],
    "electricidad": ["electricidad", "electrica", "electronica", "energia", "energias renovables",
                     "instalaciones electricas", "automatizacion industrial"],
    "salud": ["enfermeria", "salud", "kinesiologia", "nutricion", "farmacia", "odontologia", "laboratorio",
              "clinico", "tecnologia medica"],
    "gastronomia": ["gastronomia", "cocina", "alimentos", "pasteleria", "panaderia", "servicio de alimentacion"],
    "turismo": ["turismo", "hoteleria", "hotelero", "eventos", "guia"],
    "marketing": ["marketing", "ventas", "publicidad", "comunicacion", "medios digitales", "comercializacion"],
    "diseno": ["diseno", "grafico", "multimedia", "audiovisual", "ux", "industrial design"],
    "agro": ["agricola", "agronomia", "agropecuario", "veterinaria", "forestal", "acuicultura", "vitivinicola",
             "enologia"],
    "prevencion_ambiente": ["prevencion de riesgos", "seguridad laboral", "medio ambiente", "ambiental",
                            "sustentabilidad", "higiene industrial"],
    "educacion": ["educacion", "pedagogia", "docencia", "parvularia", "capacitacion"],
    "derecho": ["derecho", "juridico", "legal", "abogacia"],
}

AREA_LABELS = {
    "informatica": "Informática y datos", "administracion": "Administración y gestión",
    "contabilidad_finanzas": "Contabilidad y finanzas", "logistica": "Logística",
    "industrial": "Procesos industriales", "construccion": "Construcción", "mecanica": "Mecánica",
    "electricidad": "Electricidad y energía", "salud": "Salud", "gastronomia": "Gastronomía",
    "turismo": "Turismo", "marketing": "Marketing y ventas", "diseno": "Diseño",
    "agro": "Agro y recursos naturales", "prevencion_ambiente": "Prevención y medio ambiente",
    "educacion": "Educación", "derecho": "Derecho",
}

# Afinidad rubro → área (0-1). "*" aplica a todo rubro: áreas transversales de toda organización.
SECTOR_AREA_AFFINITY: dict[str, dict[str, float]] = {
    "*": {"administracion": 0.6, "contabilidad_finanzas": 0.55, "marketing": 0.55, "informatica": 0.5,
          "prevencion_ambiente": 0.35, "diseno": 0.35, "derecho": 0.3},
    "comercio": {"marketing": 0.9, "administracion": 0.85, "logistica": 0.75, "informatica": 0.6},
    "alimentacion": {"gastronomia": 1.0, "administracion": 0.7, "marketing": 0.7, "prevencion_ambiente": 0.6,
                     "industrial": 0.5},
    "manufactura": {"industrial": 1.0, "mecanica": 0.8, "electricidad": 0.8, "logistica": 0.75,
                    "prevencion_ambiente": 0.8, "informatica": 0.6},
    "construccion": {"construccion": 1.0, "prevencion_ambiente": 0.85, "electricidad": 0.6,
                     "administracion": 0.6},
    "transporte_logistica": {"logistica": 1.0, "mecanica": 0.7, "informatica": 0.65, "administracion": 0.7,
                             "prevencion_ambiente": 0.6},
    "salud": {"salud": 1.0, "administracion": 0.65, "informatica": 0.55},
    "educacion": {"educacion": 1.0, "informatica": 0.55, "administracion": 0.55},
    "servicios_profesionales": {"administracion": 0.8, "contabilidad_finanzas": 0.8, "derecho": 0.75,
                                "informatica": 0.65, "marketing": 0.65},
    "tecnologia": {"informatica": 1.0, "electricidad": 0.7, "diseno": 0.6, "marketing": 0.6},
    "turismo": {"turismo": 1.0, "gastronomia": 0.75, "marketing": 0.75, "administracion": 0.65},
    "finanzas": {"contabilidad_finanzas": 1.0, "administracion": 0.8, "informatica": 0.7, "derecho": 0.6},
    "automotriz": {"mecanica": 1.0, "electricidad": 0.65, "administracion": 0.55, "marketing": 0.55},
    "agro": {"agro": 1.0, "industrial": 0.6, "logistica": 0.65, "prevencion_ambiente": 0.7},
    "energia_mineria": {"electricidad": 1.0, "mecanica": 0.8, "prevencion_ambiente": 0.9, "industrial": 0.75},
    "servicios_personales": {"administracion": 0.6, "marketing": 0.7, "salud": 0.4},
    "otros": {},
}


def sector_area_affinity(rubro: str, area: str) -> float:
    specific = SECTOR_AREA_AFFINITY.get(rubro, {}).get(area)
    generic = SECTOR_AREA_AFFINITY["*"].get(area, 0.15)
    return max(specific or 0.0, generic)


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", text).strip()


def infer_career_areas(name: str, extra_text: str = "") -> list[str]:
    """Áreas disciplinares a partir del nombre (y perfil) de la carrera. Editable por administración."""
    base = normalize(name)
    extra = normalize(extra_text)
    scores: dict[str, int] = {}
    for area, kws in AREAS.items():
        for kw in kws:
            if kw in base:
                scores[area] = scores.get(area, 0) + 3
            elif extra and kw in extra:
                scores[area] = scores.get(area, 0) + 1
    ranked = sorted(scores.items(), key=lambda x: -x[1])
    return [a for a, s in ranked if s >= 2][:4] or [a for a, _ in ranked[:2]]


# ───────── Taxonomía de Bloom (nivel de autonomía de resultados de aprendizaje) ─────────
BLOOM_VERBS = {
    1: ["identificar", "reconocer", "describir", "definir", "listar", "nombrar", "recordar", "conocer"],
    2: ["explicar", "comprender", "interpretar", "clasificar", "resumir", "comparar", "distinguir"],
    3: ["aplicar", "utilizar", "ejecutar", "resolver", "emplear", "operar", "calcular", "elaborar"],
    4: ["analizar", "diagnosticar", "examinar", "modelar", "investigar", "desarrollar", "programar"],
    5: ["evaluar", "justificar", "argumentar", "valorar", "proponer", "gestionar", "optimizar"],
    6: ["disenar", "crear", "planificar", "implementar", "integrar", "construir", "formular", "liderar"],
}


def bloom_level(text: str) -> int | None:
    t = normalize(text)
    words = t.split()[:8]  # el verbo principal suele ir al inicio
    best = None
    for level, verbs in BLOOM_VERBS.items():
        for v in verbs:
            if any(w.startswith(v[:-2] if len(v) > 5 else v) for w in words):
                best = max(best or 0, level)
    return best


def stage_for(semester: int | None, total: int, bloom: float | None) -> str:
    """Etapa formativa combinando el nivel cognitivo declarado y la posición en la malla."""
    if bloom is not None:
        if bloom <= 2.5:
            return "inicial"
        if bloom <= 4.2:
            return "intermedio"
        return "avanzado"
    if not semester or not total:
        return "intermedio"
    pos = semester / max(total, 1)
    return "inicial" if pos <= 0.34 else "intermedio" if pos <= 0.67 else "avanzado"


# ───────── Rubros SII (CIIU) ─────────
# (texto que debe aparecer en rubro | subrubro | actividad declarados ante el SII, rubro de la plataforma). En orden.
SII_RULES: list[tuple[str, str]] = [
    ("actividades veterinarias", "salud"),
    ("vehiculos automotores en comercios", "comercio"),
    ("mantenimiento y reparacion de vehiculos", "automotriz"), ("partes, piezas y accesorios para vehiculos", "automotriz"),
    ("venta de vehiculos automotores", "automotriz"), ("motocicletas y de sus", "automotriz"),
    ("alquiler y arrendamiento de vehiculos", "automotriz"),
    ("agencias de viajes", "turismo"), ("actividades de alojamiento para", "turismo"), ("otras actividades de alojamiento", "turismo"),
    ("programacion informatica", "tecnologia"), ("telecomunicaciones", "tecnologia"), ("procesamiento de datos", "tecnologia"),
    ("equipo de informacion y de comunicaciones", "tecnologia"), ("ordenadores", "tecnologia"),
    ("restaurantes", "alimentacion"), ("servicio de comidas", "alimentacion"), ("actividades de servicio de bebidas", "alimentacion"),
    ("suministro de comidas", "alimentacion"), ("elaboracion de productos alimenticios", "alimentacion"),
    ("otras actividades de servicios personales", "servicios_personales"), ("reparacion de efectos personales", "servicios_personales"),
]
SII_RUBROS: list[tuple[str, str]] = [
    ("comercio al por mayor", "comercio"), ("construccion", "construccion"), ("actividades inmobiliarias", "construccion"),
    ("actividades profesionales", "servicios_profesionales"), ("servicios administrativos", "servicios_profesionales"),
    ("industria manufacturera", "manufactura"), ("transporte y almacenamiento", "transporte_logistica"),
    ("actividades financieras", "finanzas"), ("salud humana", "salud"), ("alojamiento y de servicio", "alimentacion"),
    ("agricultura", "agro"), ("informacion y comunicaciones", "tecnologia"), ("ensenanza", "educacion"),
    ("explotacion de minas", "energia_mineria"), ("suministro de electricidad", "energia_mineria"),
    ("suministro de agua", "energia_mineria"),
]


def classify_sii(rubro: str | None, subrubro: str | None, actividad: str | None = None) -> str:
    """Rubro de la plataforma según el rubro económico declarado ante el SII. Solo usa lo declarado."""
    main, sub = normalize(rubro or ""), normalize(subrubro or "")
    for text, code in SII_RULES:
        if text in sub or text in normalize(actividad or ""):
            return code
    return next((code for text, code in SII_RUBROS if text in main), "otros")
