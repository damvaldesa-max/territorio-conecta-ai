"""Normalización de calles chilenas y ubicación de direcciones con la numeración de OpenStreetMap.

Nunca inventa una posición: si la dirección no se puede ubicar con respaldo, devuelve None.
"""
import re
from bisect import bisect_left
from collections import defaultdict
from difflib import get_close_matches

from app.services.geo import haversine_m
from app.services.taxonomy import normalize

_WORDS = {w: str(i) for i, w in enumerate(
    "cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciseis "
    "diecisiete dieciocho diecinueve veinte veintiuno veintidos veintitres veinticuatro veinticinco".split())}
_WORDS["treinta"] = "30"
_ABBR = {"nte": "norte", "ote": "oriente", "ori": "oriente", "pte": "poniente", "pnte": "poniente", "pon": "poniente", "gral": "general",
         "pdte": "presidente", "pdta": "presidente", "sta": "santa", "sto": "santo", "dr": "doctor", "cap": "capitan",
         "cnel": "coronel", "tte": "teniente", "alm": "almirante", "bdo": "bernardo", "lib": "libertador",
         "fdo": "fernando", "fco": "francisco", "ma": "maria", "ntra": "nuestra", "sra": "senora", "mons": "monsenor"}
_PREFIX = {"avenida", "avda", "ave", "av", "calle", "cll", "pasaje", "pje", "psje", "psj", "pj", "pas", "camino", "cno", "cam", "paseo"}
_CARDINAL = {"norte", "sur", "oriente", "poniente"}
# Desde estas palabras en adelante es complemento (oficina, local, villa...), no nombre de calle
_TAIL = re.compile(r"\b(of|ofic|oficina|dp|dpto|depto|departamento|local|loc|lc|piso|block|torre|casa|sitio|lote|lt|"
                   r"parcela|pc|villa|pobl?|poblacion|s/?n|km|esq|esquina|interior|int|bodega)\b.*$")


# Nombres de comuna que el SII escribe distinto de OpenStreetMap
_COMUNAS = {"est central": "estacion central", "san vicente": "san vicente de tagua tagua", "calera": "la calera",
            "san francisco de mostazal": "mostazal", "til-til": "tiltil", "llayllay": "llay-llay",
            "trehuaco": "treguaco"}
_CARD_RE = r"(?:norte|sur|oriente|poniente|nte|ote|ori|pte|pnte|pon)\b"
_HALF = r"(?:1/2|med(?:ia|io)?\b|y med)"


def comuna_key(name: str) -> str:
    k = normalize(name)
    return _COMUNAS.get(k, k)


def _clean(txt: str) -> str:
    # «3½ Norte»: normalize() convertiría ½ en «12»
    txt = normalize((txt or "").replace("½", " 1/2 ")).replace("'", "").replace("´", "").replace("`", "")
    txt = re.sub(r"\(.*?\)", " ", txt)
    txt = re.sub(r"[^a-z0-9/ -]", " ", txt)
    txt = re.sub(r"(\d)\s*" + r"(?=" + _CARD_RE + ")", r"\1 ", txt)
    txt = re.sub(r"(\d)\s+(?:y\s+)?med(?:ia|io)?\b", r"\1 1/2", txt)
    return re.sub(r"\s+", " ", txt).strip()


def house_number(txt: str) -> int | None:
    """En Chile «0254» y «254» son lugares distintos (lados opuestos del origen): el cero se guarda como signo."""
    m = re.match(r"\s*(\d{1,5})(?!\d)", txt or "")
    if not m or not int(m.group(1)):
        return None
    return -int(m.group(1)) if m.group(1).startswith("0") else int(m.group(1))


def split_address(calle: str, numero: str = "") -> tuple[str, int | None]:
    """('8 ORIENTE 1068', '') → ('8 oriente', 1068)."""
    txt = re.sub(r"\b(?:nro|num|numero|no|n)\s+(?=\d)", " ", _clean(calle))
    n = house_number(numero) if re.fullmatch(r"\s*\d{1,5}\s*-?\s*[a-zA-Z]?\s*", numero or "") else None
    # Primer número que va después de un nombre de calle (no «24» en «pasaje 24 sur» ni «5» en «5 de abril»)
    for m in re.finditer(r"(?<= )(\d{1,5})(?![\d/])(?!\s*(?:1/2|de\b|" + _CARD_RE + "))", txt):
        before = txt[:m.start()].split()
        if not any(re.search("[a-z]", t) and t not in _PREFIX for t in before) and not re.match(r"\s*\d", txt[m.end():]):
            if not any(c.isdigit() for t in before for c in t):
                continue
        elif not any(re.search("[a-z]", t) for t in before):
            continue
        elif before[-1] in _PREFIX and len(before) == 1:
            continue
        n, txt = n or house_number(m.group(1)), txt[:m.start()]
        break
    return street_key(_TAIL.sub("", txt)), n


def street_key(name: str) -> str:
    toks = [_ABBR.get(t, t) for t in _clean(name).replace("-", " ").split()]
    while len(toks) > 1 and toks[0] in _PREFIX:
        toks.pop(0)
    if len(toks) > 1 and any(t in _CARDINAL for t in toks[1:]):
        toks = [_WORDS.get(t, t) for t in toks]
    return " ".join(toks)


def _fixed_tokens(key: str) -> tuple:
    return tuple(t for t in key.split() if any(c.isdigit() for c in t) or t in _CARDINAL or len(t) == 1)


def _spread(points: list[tuple[float, float]]) -> float:
    la = [p[0] for p in points]
    lo = [p[1] for p in points]
    return haversine_m(min(la), min(lo), max(la), max(lo))


def _mean(points):
    return sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points)


class Geocoder:
    """Índice comuna → calle → numeración, construido desde OpenStreetMap."""

    def __init__(self):
        self.numbers: dict[str, dict[str, dict[int, list]]] = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
        self.streets: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
        self._cache: dict[tuple[str, str], str | None] = {}
        self._sorted: dict[tuple[str, str], list[int]] = {}

    def add_number(self, comuna: str, street: str, number: str, lat: float, lon: float):
        n = house_number(number)
        if n:
            self.numbers[comuna_key(comuna)][street_key(street)][n].append((lat, lon))

    def add_street(self, comuna: str, street: str, points: list[tuple[float, float]]):
        self.streets[comuna_key(comuna)][street_key(street)].extend(points)

    def _match(self, com: str, key: str) -> str | None:
        if (com, key) in self._cache:
            return self._cache[(com, key)]
        known = self.numbers.get(com, {}).keys() | self.streets.get(com, {}).keys()
        hit = key if key in known else None
        if hit is None and len(key) >= 5:
            toks, fixed = set(key.split()), _fixed_tokens(key)
            same = [k for k in known if _fixed_tokens(k) == fixed]
            # «ohiggins» ↔ «libertador bernardo ohiggins»: solo si hay una única calle compatible
            if not fixed and max(map(len, toks)) >= 5:
                sub = [k for k in same if toks < set(k.split()) or (len(k.split()) > 1 and set(k.split()) < toks)]
                hit = sub[0] if len(sub) == 1 else None
            # «c porter» ↔ «carlos porter»: iniciales, también solo si el resultado es único
            if hit is None and len(key.split()[0]) == 1 and key[0].isalpha() and len(toks) > 1:
                ini, rest = key.split()[0], key.split()[1:]
                sub = [k for k in known if k.split()[1:] == rest and k[0] == ini and len(k.split()[0]) > 1]
                hit = sub[0] if len(sub) == 1 else None
            if hit is None:
                close = get_close_matches(key, same, n=2, cutoff=0.9)
                hit = close[0] if len(close) == 1 else None
        self._cache[(com, key)] = hit
        return hit

    def locate(self, comuna: str, calle: str, numero: str = "") -> tuple[float, float, str] | None:
        """(lat, lon, precisión) con precisión ∈ exacta | numeracion | calle."""
        com = comuna_key(comuna)
        key, n = split_address(calle, numero)
        street = self._match(com, key) if key else None
        if street is None:
            return None
        nums = self.numbers.get(com, {}).get(street)
        if n and nums:
            if n in nums:
                pts = nums[n]
                # La misma calle y número repetidos en villas distintas: ambiguo, no se adivina
                return (*_mean(pts), "exacta") if _spread(pts) <= 200 else None
            order = self._sorted.setdefault((com, street), sorted(nums))
            i = bisect_left(order, n)
            lo, hi = (order[i - 1] if i else None), (order[i] if i < len(order) else None)
            if lo is not None and hi is not None and hi - lo <= 200:
                a, b = nums[lo], nums[hi]
                if _spread(a + b) <= 350:
                    (la1, lo1), (la2, lo2), f = _mean(a), _mean(b), (n - lo) / (hi - lo)
                    return la1 + (la2 - la1) * f, lo1 + (lo2 - lo1) * f, "numeracion"
            near = min((x for x in (lo, hi) if x is not None), key=lambda x: abs(x - n), default=None)
            if near is not None and abs(near - n) <= 60 and _spread(nums[near]) <= 200:
                return (*_mean(nums[near]), "numeracion")
        pts = self.streets.get(com, {}).get(street)
        if pts and _spread(pts) <= 500:  # solo calles cortas: el centro es una aproximación razonable
            return (*_mean(pts), "calle")
        return None
