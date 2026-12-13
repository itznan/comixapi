"""
Configuration and constants for Comix (comix.li / comix.st / comix.ws) downloader.
"""

import os
from urllib.parse import urlparse

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36"
SUPPORTED_DOMAINS = ("comix.li", "comix.st", "comix.ws")
DEFAULT_DOMAIN = "comix.li"


def normalize_base_url(url_or_domain: str = None, fallback: str = None) -> str:
    """Normalize a Comix mirror domain or URL to scheme://host."""
    raw = (url_or_domain or "").strip()
    if not raw:
        raw = (fallback or os.getenv("COMIX_BASE_URL") or DEFAULT_DOMAIN).strip()
    if not raw.startswith(("http://", "https://")):
        raw = f"https://{raw.lstrip('/')}"
    parsed = urlparse(raw)
    if parsed.netloc:
        return f"{parsed.scheme or 'https'}://{parsed.netloc}".rstrip("/")
    return f"https://{DEFAULT_DOMAIN}"


def is_comix_host(url_or_host: str) -> bool:
    """Return True if url_or_host matches a supported Comix mirror domain."""
    if not url_or_host:
        return False
    val = str(url_or_host).strip().lower()
    host = (urlparse(val).hostname or val) if "://" in val else val.split("/")[0].split(":")[0]
    return bool(host) and any(host == d or host.endswith(f".{d}") for d in SUPPORTED_DOMAINS)


def resolve_mirror_base(url: str, fallback: str = None) -> str | None:
    """Return mirror origin (e.g. https://comix.st) if url targets a Comix mirror or fallback host."""
    if not url:
        return None
    parsed = urlparse(str(url).strip())
    host = (parsed.hostname or "").lower()
    if not host:
        return None
    scheme = parsed.scheme or "https"
    for domain in SUPPORTED_DOMAINS:
        if host == domain or host.endswith(f".{domain}"):
            return f"{scheme}://{domain}"
    fb = fallback or BASE_URL
    fb_host = (urlparse(fb).hostname or "").lower()
    if fb_host and (host == fb_host or host.endswith(f".{fb_host}")):
        return fb.rstrip("/")
    return None


BASE_URL = normalize_base_url()
API_BASE = f"{BASE_URL}/api/v1"
DEFAULT_CONCURRENCY = 8
DEFAULT_RETRIES = 4

GENRE_MAP = {
    "action": 6,
    "adult": 87264,
    "adventure": 7,
    "boys-love": 8,
    "boys love": 8,
    "comedy": 9,
    "crime": 10,
    "drama": 11,
    "ecchi": 87265,
    "fantasy": 12,
    "girls-love": 13,
    "girls love": 13,
    "harem": 40,
    "hentai": 87266,
    "historical": 14,
    "horror": 15,
    "isekai": 16,
    "magical-girls": 17,
    "magical girls": 17,
    "mature": 87267,
    "mecha": 18,
    "medical": 19,
    "mystery": 20,
    "philosophical": 21,
    "psychological": 22,
    "romance": 23,
    "sci-fi": 24,
    "scifi": 24,
    "sci fi": 24,
    "slice-of-life": 25,
    "slice of life": 25,
    "smut": 87268,
    "sports": 26,
    "superhero": 27,
    "thriller": 28,
    "tragedy": 29,
    "wuxia": 30,
    "martial arts": 30,
    "martial-arts": 30,
}

DEMOGRAPHIC_MAP = {
    "shoujo": 1,
    "shojo": 1,
    "shounen": 2,
    "shonen": 2,
    "josei": 3,
    "seinen": 4,
}
