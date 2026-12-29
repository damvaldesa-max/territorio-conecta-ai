"""Extracción estructurada por reglas. No asume una estructura única: combina detección de tablas,
encabezados de sección y patrones frecuentes en mallas y programas de asignatura chilenos.

El resultado es un BORRADOR que un administrador debe revisar antes de usarse en análisis.
"""
import re

from app.services.taxonomy import normalize

ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8, "ix": 9, "x": 10,
         "xi": 11, "xii": 12}
ORDINALS = {"primer": 1, "primero": 1, "segundo": 2, "tercer": 3, "tercero": 3, "cuarto": 4, "quinto": 5,
            "sexto": 6, "septimo": 7, "octavo": 8, "noveno": 9, "decimo": 10, "undecimo": 11, "duodecimo": 12}

SECTION_PATTERNS = {
    "outcomes": r"^(resultados? de aprendizaje|aprendizajes? esperados?|resultados esperados)",
    "competencies": r"^(competencias?( (especificas|genericas|profesionales|disciplinares|del perfil))?|"
                    r"competencias a las que tributa)",
    "profile": r"^(perfil de egreso|perfil del egresado|perfil profesional)",
    "practice": r"^(practica profesional|requisitos de practica|practica laboral|practica)",
    "knowledge": r"^(contenidos|conocimientos|saberes|temario)",
    "description": r"^(descripcion( de la asignatura)?|proposito|objetivo general)",
    "units": r"^(unidades( de aprendizaje)?|estructura de la asignatura)",
}
BULLET_RE = re.compile(r"^\s*(?:[-•▪●◦*·]|\d{1,2}[.)]|[a-z][.)]|(?:RA|CE|C|CG|CP|AE)\s?-?\d+[.:)]?)\s*", re.I)
CODE_RE = re.compile(r"\b([A-Z]{2,5}[-\s]?\d{2,4})\b")


def parse_semester(text: str) -> int | None:
    t = normalize(text)
    m = re.search(r"(?:semestre|nivel)\s*(?:n[°ºo.]*\s*)?[:\-]?\s*(\d{1,2}|[ivx]{1,4})\b", t)
    if m:
        v = m.group(1)
        return int(v) if v.isdigit() else ROMAN.get(v)
    m = re.search(r"\b(\d{1,2})\s*(?:°|º|er|do|ro|to|vo|no|mo)?\s*semestre", t)
    if m:
        return int(m.group(1))
    m = re.search(r"\b(" + "|".join(ORDINALS) + r")\s+semestre", t)
    if m:
        return ORDINALS[m.group(1)]
    return None


def _field(text: str, labels: str) -> str | None:
    m = re.search(rf"(?im)^\s*(?:{labels})\s*[:\-–]\s*(.+)$", text)
    return m.group(1).strip(" .") if m else None


def _clean_item(line: str) -> str:
    return BULLET_RE.sub("", line).strip(" ;.\t")


def _sections(lines: list[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    current = None
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        n = normalize(line).rstrip(":")
        matched = None
        if len(n) < 70:
            for key, pat in SECTION_PATTERNS.items():
                if re.match(pat, n):
                    matched = key
                    break
        if matched:
            current = matched
            rest = line.split(":", 1)[1].strip() if ":" in line else ""
            out.setdefault(current, [])
            if rest:
                out[current].append(rest)
            continue
        if current and re.match(r"^(unidad|bibliografia|evaluacion|metodologia|requisitos|horas)\b", n) \
                and current != "units":
            current = None if not n.startswith("unidad") else "units"
            if current == "units":
                out.setdefault("units", []).append(line)
            continue
        if current:
            out.setdefault(current, []).append(line)
    return out


def _items(lines: list[str]) -> list[str]:
    """Agrupa líneas en ítems (une líneas de continuación)."""
    items: list[str] = []
    for line in lines:
        if BULLET_RE.match(line) or not items or (items and items[-1].endswith((".", ";", ":"))):
            cleaned = _clean_item(line)
            if len(cleaned) > 3:
                items.append(cleaned)
        else:
            items[-1] = f"{items[-1]} {line.strip()}"
    return [i for i in items if 8 <= len(i) <= 800]


CODE_PREFIX_RE = re.compile(r"^\s*(?:[-•▪●◦*·]\s*)?((?:CE|CG|CP|COMP|C)\s?-?\d+)\s*[:.\-)]\s*", re.I)


def _competency_items(lines: list[str]) -> list[dict]:
    # Preserva códigos (CE1, CG2…) antes de limpiar viñetas: se codifican como «⟦CE1⟧ texto»
    tagged = [CODE_PREFIX_RE.sub(lambda m: f"- ⟦{m.group(1).upper().replace(' ', '')}⟧ ", ln) for ln in lines]
    out = []
    for i, item in enumerate(_items(tagged)):
        m = re.match(r"^⟦([^⟧]+)⟧\s*(.*)$", item)
        code, text = (m.group(1), m.group(2)) if m else (f"C{i + 1}", item)
        kind = "generica" if re.search(r"gen[eé]ric|transversal|sello", item, re.I) else "especifica"
        out.append({"code": code, "text": text.strip(), "kind": kind})
    return out


def _units(lines: list[str]) -> list[dict]:
    units: list[dict] = []
    for line in lines:
        m = re.match(r"^\s*unidad\s*(?:de aprendizaje\s*)?(\d+|[ivx]+)?\s*[:.\-–]?\s*(.*)$", line, re.I)
        if m:
            units.append({"name": (m.group(2) or f"Unidad {m.group(1) or len(units) + 1}").strip(), "outcomes": []})
        elif units and re.match(r"^\s*(RA|AE)\s?\d+|^\s*resultado", line, re.I):
            units[-1]["outcomes"].append(_clean_item(re.sub(r"^\s*resultados? de aprendizaje\s*:?", "", line, flags=re.I)))
    return [u for u in units if u["name"]]


def parse_tables(tables: list[list[list[str]]]) -> list[dict]:
    """Mallas/programas en formato tabular: una fila por asignatura."""
    careers: dict[str, dict] = {}
    aliases = {
        "career": ["carrera", "programa", "plan de estudio"], "semester": ["semestre", "nivel", "periodo"],
        "subject": ["asignatura", "ramo", "modulo", "curso", "actividad curricular"],
        "code": ["codigo", "sigla"], "competencies": ["competencia"],
        "outcomes": ["resultado", "aprendizaje esperado"], "description": ["descripcion", "proposito"],
        "knowledge": ["contenido", "conocimiento"],
    }
    for table in tables:
        if len(table) < 2:
            continue
        header_idx = next((i for i, r in enumerate(table[:10])
                           if any("asignatura" in normalize(c) or "ramo" in normalize(c) or "modulo" in normalize(c)
                                  for c in r)), None)
        if header_idx is None:
            continue
        header = [normalize(c) for c in table[header_idx]]
        col = {}
        for key, words in aliases.items():
            for i, h in enumerate(header):
                if any(w in h for w in words) and i not in col.values():
                    col[key] = i
                    break
        if "subject" not in col:
            continue
        for row in table[header_idx + 1:]:
            get = lambda k: row[col[k]].strip() if k in col and col[k] < len(row) else ""  # noqa: E731
            name = get("subject")
            if not name:
                continue
            career_name = get("career") or "Carrera sin identificar"
            car = careers.setdefault(career_name, {"name": career_name, "subjects": [], "competencies": []})
            sem_raw = get("semester")
            sem = int(sem_raw) if sem_raw.isdigit() else parse_semester(f"semestre {sem_raw}") if sem_raw else None
            split = lambda s: [x.strip() for x in re.split(r"[;\n|]", s) if len(x.strip()) > 3]  # noqa: E731
            car["subjects"].append({
                "name": name, "code": get("code") or None, "semester": sem, "description": get("description") or None,
                "knowledge": split(get("knowledge")), "outcomes": split(get("outcomes")), "units": [],
                "competency_codes": [],
            })
            for c in split(get("competencies")):
                if c not in [x["text"] for x in car["competencies"]]:
                    car["competencies"].append({"code": f"C{len(car['competencies']) + 1}", "text": c,
                                                "kind": "especifica"})
    for c in careers.values():
        sems = [s["semester"] for s in c["subjects"] if s["semester"]]
        c["total_semesters"] = max(sems) if sems else None
    return list(careers.values())


def _malla_from_text(lines: list[str]) -> list[dict]:
    """Malla en texto: encabezados de semestre seguidos de nombres de asignaturas."""
    subjects, current = [], None
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        n = normalize(line)
        sem = parse_semester(line) if len(n) < 40 and "semestre" in n or re.match(r"^nivel\s", n) else None
        if sem:
            current = sem
            continue
        if current and 4 <= len(line) <= 90 and not line.endswith(".") and not re.match(r"^\d+$", line) \
                and not re.search(r"cr[eé]ditos|total|horas|sct", n):
            code = CODE_RE.search(line)
            name = CODE_RE.sub("", line).strip(" -–:\t") if code else line
            name = re.sub(r"\s+\d+\s*$", "", name)  # créditos al final
            if len(name) >= 4:
                subjects.append({"name": name, "code": code.group(1) if code else None, "semester": current,
                                 "description": None, "knowledge": [], "outcomes": [], "units": [],
                                 "competency_codes": []})
    return subjects


def detect_doc_type(text: str) -> str:
    n = normalize(text[:4000])
    if "programa de asignatura" in n or "programa de la asignatura" in n or "resultados de aprendizaje" in n and "unidad" in n:
        return "programa_asignatura"
    if "perfil de egreso" in n:
        return "perfil_egreso"
    if "malla" in n or "plan de estudio" in n:
        return "malla_curricular"
    if "practica profesional" in n:
        return "requisitos_practica"
    return "otro"


def parse_document(text: str, tables: list | None = None, hint_career: str | None = None) -> dict:
    warnings: list[str] = []
    doc_type = detect_doc_type(text)
    careers = parse_tables(tables or []) if tables else []
    lines = text.splitlines()
    if not careers:
        sections = _sections(lines)
        career_name = hint_career or _field(text, r"carrera|programa|plan de estudios(?: de)?|nombre de la carrera")
        if not career_name:
            m = re.search(r"(?im)^\s*((?:ingenier[ií]a|t[eé]cnico|t[eé]cnica|licenciatura|pedagog[ií]a|contador)"
                          r"[^\n]{3,90})$", text)
            career_name = m.group(1).strip() if m else None
        if not career_name:
            warnings.append("No se identificó la carrera: asígnela manualmente.")
        career = {
            "name": career_name or "Carrera sin identificar",
            "code": _field(text, r"c[oó]digo de (?:la )?carrera"),
            "degree_level": _field(text, r"grado acad[eé]mico|t[ií]tulo profesional|t[ií]tulo|nivel formativo"),
            "total_semesters": None,
            "graduate_profile": " ".join(sections.get("profile", []))[:6000] or None,
            "practice_requirements": " ".join(sections.get("practice", []))[:4000] or None,
            "competencies": _competency_items(sections.get("competencies", [])),
            "subjects": [],
        }
        subject_name = _field(text, r"nombre de la asignatura|asignatura|nombre del m[oó]dulo|m[oó]dulo|curso|actividad curricular")
        if subject_name:
            units = _units(sections.get("units", []) + [l for l in lines if re.match(r"^\s*unidad\s", l, re.I)])
            uniq_units, seen = [], set()
            for u in units:
                if normalize(u["name"]) not in seen:
                    seen.add(normalize(u["name"]))
                    uniq_units.append(u)
            sem = parse_semester(_field(text, r"semestre|nivel|ubicaci[oó]n en la malla|per[ií]odo") or "") \
                or parse_semester(text[:3000])
            if sem is None:
                warnings.append(f"No se identificó el semestre de «{subject_name}».")
            career["subjects"].append({
                "name": subject_name,
                "code": _field(text, r"c[oó]digo|sigla"),
                "semester": sem,
                "description": " ".join(sections.get("description", []))[:3000] or None,
                "knowledge": _items(sections.get("knowledge", []))[:40],
                "outcomes": _items(sections.get("outcomes", []))[:40],
                "units": uniq_units[:20],
                "competency_codes": [c["code"] for c in career["competencies"]],
            })
        else:
            career["subjects"] = _malla_from_text(lines)
        sems = [s["semester"] for s in career["subjects"] if s["semester"]]
        career["total_semesters"] = max(sems) if sems else None
        careers = [career]
    for c in careers:
        if not c["subjects"] and not c["competencies"] and not c.get("graduate_profile"):
            warnings.append(f"No se identificaron asignaturas, competencias ni perfil para «{c['name']}».")
        for s in c["subjects"]:
            if not s["outcomes"]:
                s.setdefault("warnings", []).append("Sin resultados de aprendizaje identificados")
    return {"doc_type": doc_type, "careers": careers, "warnings": warnings, "school": _field(text, r"escuela|facultad|[aá]rea acad[eé]mica")}


EXTRACTION_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["doc_type", "school", "careers", "warnings"],
    "properties": {
        "doc_type": {"type": "string", "enum": ["malla_curricular", "programa_asignatura", "perfil_egreso",
                                                "requisitos_practica", "plan_estudios", "otro"]},
        "school": {"type": ["string", "null"]},
        "warnings": {"type": "array", "items": {"type": "string"}},
        "careers": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["name", "code", "degree_level", "total_semesters", "graduate_profile",
                         "practice_requirements", "competencies", "subjects"],
            "properties": {
                "name": {"type": "string"}, "code": {"type": ["string", "null"]},
                "degree_level": {"type": ["string", "null"]}, "total_semesters": {"type": ["integer", "null"]},
                "graduate_profile": {"type": ["string", "null"]},
                "practice_requirements": {"type": ["string", "null"]},
                "competencies": {"type": "array", "items": {
                    "type": "object", "additionalProperties": False, "required": ["code", "text", "kind"],
                    "properties": {"code": {"type": "string"}, "text": {"type": "string"},
                                   "kind": {"type": "string", "enum": ["generica", "especifica"]}}}},
                "subjects": {"type": "array", "items": {
                    "type": "object", "additionalProperties": False,
                    "required": ["name", "code", "semester", "description", "knowledge", "outcomes", "units",
                                 "competency_codes"],
                    "properties": {
                        "name": {"type": "string"}, "code": {"type": ["string", "null"]},
                        "semester": {"type": ["integer", "null"]}, "description": {"type": ["string", "null"]},
                        "knowledge": {"type": "array", "items": {"type": "string"}},
                        "outcomes": {"type": "array", "items": {"type": "string"}},
                        "competency_codes": {"type": "array", "items": {"type": "string"}},
                        "units": {"type": "array", "items": {
                            "type": "object", "additionalProperties": False, "required": ["name", "outcomes"],
                            "properties": {"name": {"type": "string"},
                                           "outcomes": {"type": "array", "items": {"type": "string"}}}}},
                    }}},
            }}},
    },
}


def parse_with_llm(text: str) -> dict:
    from app.services.llm import complete_json

    if len(text) > 600_000:
        raise ValueError("Documento demasiado extenso para extracción con IA en una sola llamada; "
                         "divídalo o use la extracción por reglas.")
    prompt = ("Extrae la estructura curricular del siguiente documento institucional. Usa exclusivamente "
              "información presente en el texto; deja en null o vacío lo que no aparezca y registra en 'warnings' "
              "lo que no pudiste identificar. Mantén la redacción original de competencias y resultados de "
              "aprendizaje.\n\n<documento>\n" + text + "\n</documento>")
    return complete_json(prompt, EXTRACTION_SCHEMA)
