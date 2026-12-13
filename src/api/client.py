"""
Core HTTP client, session bootstrap, CFG token extraction, and URL parser for Comix (comix.li).
"""

import base64
import os
import re
import json
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urlparse, urljoin
import urllib.request
import urllib.error

from ..config import USER_AGENT, BASE_URL, is_comix_host, normalize_base_url
from ..bridge import NodeSignerBridge
from .chapters import ChapterMixin
from .search import SearchMixin
from .user import UserMixin
from .collections import CollectionMixin


def _detect_base_url(raw: str = "", base_url: str = None) -> str:
    """Resolve Comix mirror base URL from explicit arg, target URL, COMIX_BASE_URL, or default."""
    if base_url:
        return normalize_base_url(base_url)
    if raw:
        candidate = raw.strip()
        if not candidate.startswith(("http://", "https://")):
            first = candidate.lstrip("/").split("/", 1)[0].lower()
            if is_comix_host(first):
                candidate = f"https://{candidate.lstrip('/')}"
        if candidate.startswith(("http://", "https://")):
            parsed = urlparse(candidate)
            if parsed.netloc:
                return f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
    env_base = os.getenv("COMIX_BASE_URL")
    return normalize_base_url(env_base) if env_base else BASE_URL


def _resolve_cookie_header(cookies=None, base_url: str = BASE_URL) -> str | None:
    """Resolve user-supplied cookies (dict, file path, Netscape text, or header string)."""
    if cookies is None:
        cookies = os.getenv("COMIX_COOKIES") or os.getenv("COMIX_COOKIES_FILE")
    if not cookies:
        return None
    if isinstance(cookies, dict):
        pairs = [f"{k}={v}" for k, v in cookies.items() if k and v is not None]
        return "; ".join(pairs) or None

    raw = str(cookies).strip()
    if not raw:
        return None
    if isinstance(cookies, Path) or ("\n" not in raw and "\t" not in raw and ";" not in raw):
        try:
            p = Path(raw)
            if p.is_file():
                raw = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            pass

    if "\t" in raw:
        base_host = (urlparse(base_url).hostname or "").lower()
        pairs = []
        for line in raw.splitlines():
            line = line.strip()
            if not line:
                continue
            if line.startswith("#HttpOnly_"):
                line = line[len("#HttpOnly_"):]
            elif line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) >= 7 and parts[5]:
                domain = parts[0].lstrip(".").lower()
                if not domain or not base_host or domain == base_host or base_host.endswith(f".{domain}"):
                    pairs.append(f"{parts[5]}={parts[6]}")
        return "; ".join(pairs) or None

    if raw.lower().startswith("cookie:"):
        raw = raw.split(":", 1)[1].strip()
    return raw or None


class ComixAPI(ChapterMixin, SearchMixin, UserMixin, CollectionMixin):
    """Client for fetching and decrypting Comix (comix.li) metadata and chapters."""

    _shared_lock = threading.Lock()
    _shared_sessions: dict[str, dict] = {}
    _shared_ttl_seconds = 600

    def __init__(self, raw_url_or_slug: str = "", cookies=None, base_url: str = None, shared: bool = False):
        self.raw_url_or_slug = raw_url_or_slug.strip() if raw_url_or_slug else ""
        self.base_url = _detect_base_url(self.raw_url_or_slug, base_url)
        self.api_base = f"{self.base_url}/api/v1"
        self.cookie_header = _resolve_cookie_header(cookies, base_url=self.base_url)
        self._shared = shared
        self._owns_bridge = True
        self.manga_hid = None
        self.manga_slug = None
        self.manga_title = None
        self.target_chapter_id = None
        self.target_chapter_num = None
        self.metadata = {}
        self.cfg_token = None
        self.secure_js_path = None
        self.bridge = None

        self.cache_dir = Path.home() / ".cache" / "comixapi"
        self.cache_dir.mkdir(parents=True, exist_ok=True)

        if self.raw_url_or_slug:
            self.parse_comic_url()

    def _http_get(self, url: str, is_json: bool = False, extra_headers: dict = None, retries: int = 3):
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "application/json, text/plain, */*" if is_json else "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Referer": self.base_url,
        }
        if is_json:
            headers["X-Requested-With"] = "XMLHttpRequest"
        if self.cookie_header and not any(k.lower() == "cookie" for k in (extra_headers or {})):
            req_host = (urlparse(url).hostname or "").lower()
            base_host = (urlparse(self.base_url).hostname or "").lower()
            if req_host and base_host and (req_host == base_host or req_host.endswith(f".{base_host}")):
                headers["Cookie"] = self.cookie_header
        if extra_headers:
            headers.update(extra_headers)

        last_err = None
        for attempt in range(retries):
            try:
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=15) as resp:
                    data = resp.read()
                    if is_json:
                        x_enc = None
                        if getattr(resp, "headers", None):
                            x_enc = resp.headers.get("x-enc") or resp.headers.get("X-Enc")
                        if isinstance(x_enc, str) and x_enc.strip():
                            return {
                                "__enc_b64__": base64.b64encode(data).decode("ascii"),
                                "__headers__": {"x-enc": x_enc.strip()},
                            }
                        return json.loads(data.decode("utf-8"))
                    return data.decode("utf-8", errors="replace")
            except urllib.error.HTTPError:
                raise
            except Exception as e:
                last_err = e
                time.sleep(1.0 * (attempt + 1))

        raise last_err or RuntimeError(f"Failed to fetch {url}")

    def parse_comic_url(self) -> str:
        """Extract hid, slug, and optional target chapter id / number from URL or slug string."""
        url = self.raw_url_or_slug
        if not url:
            return self.base_url

        if not url.startswith(("http://", "https://")):
            first = url.lstrip("/").split("/", 1)[0].lower()
            if is_comix_host(first):
                url = f"https://{url.lstrip('/')}"
            elif url.startswith("/"):
                url = f"{self.base_url}{url}"
            elif url.startswith("title/"):
                url = f"{self.base_url}/{url}"
            else:
                url = f"{self.base_url}/title/{url}"

        parsed = urlparse(url)
        path = parsed.path.strip("/")
        parts = [p for p in path.split("/") if p]

        slug_part = ""
        chapter_part = ""

        if len(parts) >= 3 and parts[0] == "title":
            slug_part = parts[1]
            chapter_part = parts[2]
        elif len(parts) >= 2 and parts[0] == "title":
            slug_part = parts[1]
        elif len(parts) == 1 and parts[0]:
            slug_part = parts[0]
        elif parts:
            slug_part = parts[-1]

        if chapter_part:
            # Parse chapter_part, e.g. "9567548-chapter-40.6", "k26r-chapter-1", "chapter-10", "ch-5", "9567548"
            m = re.match(r"^([a-zA-Z0-9]+)-(?:chapter|ch)-([\d.]+)", chapter_part, re.IGNORECASE)
            if m:
                self.target_chapter_id = m.group(1)
                try:
                    num_val = float(m.group(2))
                    self.target_chapter_num = int(num_val) if num_val.is_integer() else num_val
                except ValueError:
                    pass
            else:
                m_num = re.match(r"^(?:chapter|ch)-([\d.]+)", chapter_part, re.IGNORECASE)
                if m_num:
                    try:
                        num_val = float(m_num.group(1))
                        self.target_chapter_num = int(num_val) if num_val.is_integer() else num_val
                    except ValueError:
                        pass
                else:
                    id_part = chapter_part.split("-")[0]
                    if id_part:
                        self.target_chapter_id = id_part
                        try:
                            num_val = float(id_part)
                            if num_val < 10000:
                                self.target_chapter_num = int(num_val) if num_val.is_integer() else num_val
                        except ValueError:
                            pass

        if slug_part:
            self.manga_hid = slug_part.split("-")[0]
            self.manga_slug = slug_part
            return f"{self.base_url}/title/{slug_part}"

        return self.base_url

    def bootstrap(self):
        """Fetch page HTML, extract CFG token, title, download security bundle, and init bridge."""
        if self.bridge:
            return

        if self._shared and not self.raw_url_or_slug and not self.cookie_header:
            with self._shared_lock:
                cached = self._shared_sessions.get(self.base_url)
                if cached and (time.monotonic() - cached["ts"] < self._shared_ttl_seconds):
                    bridge = cached["bridge"]
                    if bridge.proc.poll() is None:
                        self.cfg_token = cached["cfg_token"]
                        self.secure_js_path = cached["secure_js_path"]
                        self.bridge = bridge
                        self._owns_bridge = False
                        return
                    bridge.close()
                    self._shared_sessions.pop(self.base_url, None)

        if self.raw_url_or_slug:
            title_url = self.parse_comic_url()
            print(f"[*] Accessing manga page: {title_url}")
            html = self._http_get(title_url)
        else:
            title_url = self.base_url
            print(f"[*] Initializing Comix session: {title_url}")
            html = self._http_get(title_url)

        # 1. Extract CFG token
        cfg_match = re.search(r'<meta[^>]+name=["\']cfg["\'][^>]+content=["\']([^"\']+)["\']', html) or \
                    re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']cfg["\']', html)
        if not cfg_match:
            raise RuntimeError("Could not find <meta name='cfg'> token. Site layout change detected.")
        self.cfg_token = cfg_match.group(1)

        # 2. Extract title & rich metadata
        init_data_match = re.search(r'<script[^>]+id=["\']initial-data["\'][^>]*>(.*?)</script>', html, re.DOTALL)
        if init_data_match:
            try:
                init_data = json.loads(init_data_match.group(1))
                queries = init_data.get("queries", {})
                for k, v in queries.items():
                    if isinstance(v, dict) and "title" in v and (not self.manga_hid or v.get("hid") == self.manga_hid):
                        self.metadata = v
                        self.manga_title = v.get("title")
                        if not self.manga_hid:
                            self.manga_hid = v.get("hid")
                            slug_val = v.get("slug") or ""
                            url_val = v.get("url") or ""
                            if slug_val:
                                self.manga_slug = f"{self.manga_hid}-{slug_val}"
                            elif "/title/" in url_val:
                                self.manga_slug = url_val.split("/title/", 1)[1].strip("/")
                            else:
                                self.manga_slug = self.manga_hid
                        break
            except Exception:
                pass

        if not self.manga_title and self.manga_slug:
            title_tag = re.search(r'<title>([^<]+)</title>', html)
            self.manga_title = title_tag.group(1).replace(" - Comix", "").strip() if title_tag else self.manga_slug

        if self.manga_title:
            print(f"[*] Title: {self.manga_title} (ID: {self.manga_hid})")
        if self.target_chapter_id:
            print(f"[*] Direct chapter requested: {self.target_chapter_id}")

        # 3. Locate secure-*.js
        main_js_match = re.search(r'<script[^>]+src=["\']([^"\']+/main-[^"\']+\.js)["\']', html)
        if not main_js_match:
            raise RuntimeError("Could not locate main JS bundle in page.")
        main_js_url = urljoin(title_url, main_js_match.group(1))

        main_js_content = self._http_get(main_js_url)
        sec_match = re.search(r'["\'](\./secure-[^"\']+\.js)["\']', main_js_content)
        if not sec_match:
            raise RuntimeError("Could not find secure-*.js reference in main JS bundle.")

        # Extract just the filename to prevent path traversal outside cache directory
        sec_filename = Path(sec_match.group(1)).name
        # Additional safety: verify resolved path stays within cache directory
        resolved_path = (self.cache_dir / sec_filename).resolve()
        if resolved_path.parent != self.cache_dir.resolve() or not sec_filename.endswith(".js"):
            raise RuntimeError("Secure JS path escapes cache directory")
        dist_base = main_js_url.rsplit("/", 1)[0]
        secure_js_url = f"{dist_base}/{sec_filename}"

        if not resolved_path.exists():
            print(f"[*] Downloading security module: {sec_filename}")
            sec_content = self._http_get(secure_js_url)
            with tempfile.NamedTemporaryFile(
                "w", encoding="utf-8", dir=self.cache_dir, prefix=f".{sec_filename}.", delete=False
            ) as tmp:
                tmp.write(sec_content)
                tmp_path = Path(tmp.name)
            os.replace(tmp_path, resolved_path)
        self.secure_js_path = str(resolved_path)

        # 4. Initialize Node Signer Bridge
        possible_roots = [
            Path.cwd(),
            Path(__file__).resolve().parent.parent.parent,
            Path(__file__).resolve().parent.parent,
            Path(__file__).resolve().parent,
        ]
        signer_script = None
        for r in possible_roots:
            candidate = r / "comix_signer.js"
            if candidate.is_file():
                signer_script = candidate
                break

        if not signer_script:
            raise FileNotFoundError("Signer bridge script 'comix_signer.js' not found in project.")

        bridge = NodeSignerBridge(
            script_path=str(signer_script),
            secure_js_path=self.secure_js_path,
            cfg_token=self.cfg_token,
            manga_id=self.manga_hid or "",
            base_url=self.base_url
        )
        if self._shared and not self.raw_url_or_slug and not self.cookie_header:
            with self._shared_lock:
                prev = self._shared_sessions.get(self.base_url)
                if prev and prev["bridge"].proc.poll() is None and (time.monotonic() - prev["ts"] < self._shared_ttl_seconds):
                    bridge.close()
                    self.cfg_token = prev["cfg_token"]
                    self.secure_js_path = prev["secure_js_path"]
                    self.bridge = prev["bridge"]
                else:
                    if prev:
                        prev["bridge"].close()
                    self._shared_sessions[self.base_url] = {
                        "cfg_token": self.cfg_token,
                        "secure_js_path": self.secure_js_path,
                        "bridge": bridge,
                        "ts": time.monotonic(),
                    }
                    self.bridge = bridge
                self._owns_bridge = False
        else:
            self.bridge = bridge
            self._owns_bridge = True

    def close(self):
        """Release bridge process and resources."""
        if self.bridge:
            if getattr(self, "_owns_bridge", True):
                try:
                    self.bridge.close()
                except Exception:
                    pass
            self.bridge = None
