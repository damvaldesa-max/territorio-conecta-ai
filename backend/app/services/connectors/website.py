"""Enriquecimiento desde el sitio web oficial de la empresa.

Solo se consulta la página de inicio declarada por la propia empresa o la fuente, respetando robots.txt.
Se registran observaciones verificables (p.ej. "el sitio no usa HTTPS"), nunca necesidades inventadas.
"""
import html
import re
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx

from app.core.config import get_settings
from app.core.db import utcnow
from app.services.connectors.base import http_headers

SOCIAL = {"facebook.com": "facebook", "instagram.com": "instagram", "linkedin.com": "linkedin",
          "twitter.com": "x", "x.com": "x", "youtube.com": "youtube", "tiktok.com": "tiktok",
          "wa.me": "whatsapp", "api.whatsapp.com": "whatsapp"}
ECOMMERCE_HINTS = ["woocommerce", "shopify", "add-to-cart", "agregar al carro", "añadir al carrito",
                   "carrito de compras", "jumpseller", "mercadopago", "webpay", "/checkout", "tienda online"]
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
IGNORED_EMAIL = ("example.", "sentry", "wixpress", ".png", ".jpg", "@2x", "domain.")


class WebsiteError(RuntimeError):
    pass


def normalize_url(url: str) -> str:
    url = url.strip()
    if not re.match(r"^https?://", url, re.I):
        url = "http://" + url
    return url


def _allowed(url: str, ua: str) -> bool:
    p = urlparse(url)
    rp = RobotFileParser()
    try:
        r = httpx.get(f"{p.scheme}://{p.netloc}/robots.txt", headers=http_headers(), timeout=8, follow_redirects=True)
        if r.status_code >= 400:
            return True
        rp.parse(r.text.splitlines())
        return rp.can_fetch(ua, url)
    except httpx.HTTPError:
        return True


def _meta(content: str, name: str) -> str | None:
    m = re.search(rf'<meta[^>]+(?:name|property)=["\']{re.escape(name)}["\'][^>]+content=["\']([^"\']*)', content, re.I) \
        or re.search(rf'<meta[^>]+content=["\']([^"\']*)["\'][^>]+(?:name|property)=["\']{re.escape(name)}["\']', content, re.I)
    return html.unescape(m.group(1)).strip() if m else None


def analyze_html(final_url: str, content: str) -> dict:
    low = content.lower()
    title = re.search(r"<title[^>]*>(.*?)</title>", content, re.I | re.S)
    links = re.findall(r'href=["\']([^"\']+)', content, re.I)
    social: dict[str, str] = {}
    for href in links:
        host = urlparse(urljoin(final_url, href)).netloc.lower().removeprefix("www.")
        for dom, key in SOCIAL.items():
            if host.endswith(dom) and key not in social:
                social[key] = urljoin(final_url, href)
    emails = sorted({e for e in EMAIL_RE.findall(content) if not any(x in e.lower() for x in IGNORED_EMAIL)})[:5]
    phones = sorted({h.split(":", 1)[1].strip() for h in links if h.lower().startswith("tel:")})[:5]
    return {
        "final_url": final_url,
        "https": final_url.lower().startswith("https://"),
        "title": html.unescape(re.sub(r"\s+", " ", title.group(1))).strip()[:300] if title else None,
        "description": _meta(content, "description") or _meta(content, "og:description"),
        "emails": emails,
        "phones": phones,
        "social": social,
        "has_contact_form": bool(re.search(r"<form", low)) and ("email" in low or "correo" in low),
        "ecommerce_signals": [h for h in ECOMMERCE_HINTS if h in low][:5],
        "has_viewport_meta": 'name="viewport"' in low or "name='viewport'" in low,
        "generator": _meta(content, "generator"),
    }


def fetch_website(url: str) -> dict:
    s = get_settings()
    url = normalize_url(url)
    if not _allowed(url, s.http_user_agent):
        raise WebsiteError("El sitio no permite su consulta automatizada (robots.txt)")
    try:
        r = httpx.get(url, headers=http_headers(), timeout=15, follow_redirects=True)
    except httpx.HTTPError as e:
        raise WebsiteError(f"No fue posible acceder al sitio: {e}") from e
    if r.status_code >= 400:
        raise WebsiteError(f"El sitio respondió con estado HTTP {r.status_code}")
    ctype = r.headers.get("content-type", "")
    if "html" not in ctype:
        raise WebsiteError(f"El recurso no es una página HTML ({ctype})")
    data = analyze_html(str(r.url), r.text[:800_000])
    data["status_code"] = r.status_code
    data["retrieved_at"] = utcnow().isoformat()
    data["requested_url"] = url
    return data
