"""
Comprehensive tests verifying all functions and endpoints across ComixAPI client and FastAPI server.
"""

from unittest.mock import MagicMock, patch
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from src.server import app
from src.api.client import ComixAPI
from src.downloader.core import ComixDownloader


client = TestClient(app)


# -------------------------------------------------------------
# 1. Client & Mixin Edge Cases
# -------------------------------------------------------------
def test_parse_comic_url_with_title_prefix():
    """Verify parse_comic_url handles 'title/slug' without duplicating title/ in URL."""
    api = ComixAPI("title/emqg8-solo-leveling")
    parsed_url = api.parse_comic_url()
    assert parsed_url == "https://comix.li/title/emqg8-solo-leveling"
    assert api.manga_hid == "emqg8"
    assert api.manga_slug == "emqg8-solo-leveling"


def test_bootstrap_keeps_security_bundle_inside_cache(tmp_path):
    api = ComixAPI("emqg8-solo-leveling")
    api.cache_dir = tmp_path / "cache"
    api.cache_dir.mkdir()
    html = '<meta name="cfg" content="cfg-token"><script src="https://assets.example/main-abcd.js"></script>'
    api._http_get = MagicMock(side_effect=[
        html,
        '"./secure-../../../outside.js"',
        "security bundle"
    ])

    with patch("src.api.client.NodeSignerBridge"):
        api.bootstrap()

    assert (api.cache_dir / "outside.js").read_text(encoding="utf-8") == "security bundle"
    assert not (tmp_path / "outside.js").exists()


def test_client_close_safe():
    """Verify close safely terminates bridge and sets to None."""
    api = ComixAPI("")
    mock_bridge = MagicMock()
    api.bridge = mock_bridge
    api.close()
    assert mock_bridge.close.called
    assert api.bridge is None


def test_fetch_all_chapters_auto_bootstrap_and_wrapped_result():
    """Verify fetch_all_chapters auto-bootstraps, errors without manga_hid, and parses wrapped result."""
    # 1. Error without manga_hid
    api_empty = ComixAPI("")
    api_empty.bootstrap = MagicMock()
    with pytest.raises(ValueError, match="Manga HID or URL must be set"):
        api_empty.fetch_all_chapters()

    # 2. Wrapped result and auto-bootstrap
    api = ComixAPI("emqg8-solo-leveling")
    api.bridge = MagicMock()
    api.bridge.sign.return_value = {"_": "sig"}
    api.bridge.decrypt.return_value = {
        "result": {
            "items": [{"id": 1, "number": 1}],
            "meta": {"has_next": False, "last_page": 1}
        }
    }
    api._http_get = MagicMock(return_value={})

    chapters = api.fetch_all_chapters()
    assert len(chapters) == 1
    assert chapters[0]["number"] == 1


def test_fetch_chapter_pages_auto_bootstrap_and_none_pages():
    """Verify fetch_chapter_pages handles None pages gracefully and auto-bootstraps."""
    api = ComixAPI("emqg8-solo-leveling")
    api.bridge = MagicMock()
    api.bridge.sign.return_value = {"_": "sig"}
    # Payload where pages is None
    api.bridge.decrypt.return_value = {"pages": None}
    api._http_get = MagicMock(return_value={})

    pages = api.fetch_chapter_pages({"id": "123"})
    assert pages == []


def test_get_chapter_images_nested_result():
    """Verify get_chapter_images handles pages nested in result."""
    api = ComixAPI("emqg8-solo-leveling")
    api.bridge = MagicMock()
    api.bridge.sign.return_value = {"_": "sig"}
    api.bridge.decrypt.return_value = {
        "result": {
            "pages": {
                "baseUrl": "https://img.comix.li/",
                "items": [{"url": "1.jpg", "w": 100, "h": 200}]
            }
        }
    }
    api._http_get = MagicMock(return_value={})

    data = api.get_chapter_images("999")
    assert data["chapterId"] == "999"
    assert data["total_images"] == 1
    assert data["images"][0]["url"] == "https://img.comix.li/1.jpg"
    assert data["images"][0]["width"] == 100


def test_fetch_chapters_page_auto_bootstrap_and_scan_group():
    """Verify fetch_chapters_page parses scanlation group title and id."""
    api = ComixAPI("emqg8-solo-leveling")
    api.bridge = MagicMock()
    api.bridge.sign.return_value = {"_": "sig"}
    api.bridge.decrypt.return_value = {
        "result": {
            "items": [
                {
                    "id": 10,
                    "number": 1,
                    "scanlationGroup": {"id": 5, "title": "Asura"}
                }
            ],
            "meta": {"currentPage": 1, "lastPage": 1, "totalCount": 1}
        }
    }
    api._http_get = MagicMock(return_value={})

    res = api.fetch_chapters_page(page=1, limit=30)
    assert len(res["chapters"]) == 1
    assert res["chapters"][0]["scanlation_group"]["name"] == "Asura"
    assert res["pagination"]["total"] == 1
    api.bridge.sign.assert_called_once_with(
        "/manga/emqg8/chapters",
        params={"page": 1, "limit": 30, "lang": "en"}
    )


def test_search_titles_signs_filters_and_returns_decrypted_results():
    api = ComixAPI("")
    api.bridge = MagicMock()
    api.bridge.sign.return_value = {"limit": 5, "page": 2, "keyword": "solo"}
    api.bridge.decrypt.return_value = {"result": {"items": [{"title": "Solo Leveling"}]}}
    api._http_get = MagicMock(return_value={"encrypted": True})

    results = api.search_titles(keyword=" solo ", limit=5, page=2)

    assert results == [{"title": "Solo Leveling"}]
    api.bridge.sign.assert_called_once_with("/manga", params={
        "limit": 5,
        "page": 2,
        "keyword": "solo"
    })
    api.bridge.decrypt.assert_called_once_with("/manga", {"encrypted": True})
    api._http_get.assert_called_once()


def test_node_signer_bridge_sign_decrypt_and_kill_on_timeout():
    import json
    import subprocess
    from src.bridge import NodeSignerBridge

    bridge = NodeSignerBridge.__new__(NodeSignerBridge)
    bridge._msg_id = 0
    bridge.proc = MagicMock()
    bridge.proc.stdout.readline.side_effect = [
        json.dumps({"id": 1, "success": True, "params": {"token": "signed"}}) + "\n",
        json.dumps({"id": 2, "success": True, "data": {"title": "decoded"}}) + "\n"
    ]

    assert bridge.sign("/manga", params={"page": 1}) == {"token": "signed"}
    assert bridge.decrypt("/manga", {"encrypted": True}) == {"title": "decoded"}
    assert json.loads(bridge.proc.stdin.write.call_args_list[0].args[0])["id"] == 1
    assert json.loads(bridge.proc.stdin.write.call_args_list[1].args[0])["id"] == 2

    bridge.proc.poll.return_value = None
    bridge.proc.wait.side_effect = [subprocess.TimeoutExpired("node", 2), 0]
    bridge.close()
    bridge.proc.kill.assert_called_once()


def test_node_signer_bridge_executes_real_signer_script(tmp_path):
    import shutil
    from src.bridge import NodeSignerBridge

    if not shutil.which("node"):
        pytest.skip("Node.js not installed")

    signer_js = Path(__file__).resolve().parent.parent / "comix_signer.js"
    secure_js = tmp_path / "secure-test.js"
    secure_js.write_text(
        "function builder(ax) {\n"
        "  ax.interceptors.request.use(async (cfg) => ({ ...cfg, params: { ...cfg.params, _sig: 'ok' } }));\n"
        "  ax.interceptors.response.use(async (res) => ({ data: { result: res.data } }));\n"
        "}\n"
        "export { builder as Lu };\n",
        encoding="utf-8",
    )

    bridge = NodeSignerBridge(str(signer_js), str(secure_js), "cfg", "hid1", base_url="https://comix.st")
    try:
        assert bridge.sign("/manga", {"page": 1}) == {"page": 1, "_sig": "ok"}
        assert bridge.decrypt("/manga", {"status": 200, "result": "raw"}) == {"result": {"status": 200, "result": "raw"}}
    finally:
        bridge.close()


def test_comix_api_shared_session_reuses_bridge(tmp_path):
    ComixAPI._shared_sessions.clear()
    html = '<meta name="cfg" content="cfg-token"><script src="https://assets.example/main-abcd.js"></script>'
    mock_bridge = MagicMock()
    mock_bridge.proc.poll.return_value = None

    with patch("src.api.client.NodeSignerBridge", return_value=mock_bridge) as bridge_cls:
        api1 = ComixAPI("", shared=True)
        api1.cache_dir = tmp_path
        api1._http_get = MagicMock(side_effect=[html, '"./secure-shared.js"', "bundle"])
        api1.bootstrap()
        api1.close()
        assert mock_bridge.close.call_count == 0

        api2 = ComixAPI("", shared=True)
        api2.cache_dir = tmp_path
        api2._http_get = MagicMock(side_effect=AssertionError("should reuse cached session"))
        api2.bootstrap()
        assert api2.bridge is mock_bridge
        assert bridge_cls.call_count == 1
        api2.close()

    ComixAPI._shared_sessions.clear()


def test_user_following_unrecognized_folder_returns_empty():
    """Verify get_following_titles returns empty list when unrecognized folder is requested."""
    api = ComixAPI("")
    api.bridge = MagicMock()
    api.bridge.sign.return_value = {"token": "sig"}
    api.bridge.decrypt.return_value = {
        "items": [
            {"id": 1, "bookmarkPivot": {"folderId": 1}}
        ],
        "meta": {"hasNext": False, "lastPage": 1}
    }
    api._http_get = MagicMock(return_value={})

    res = api.get_following_titles(folder="invalid_folder_xyz")
    assert res == []


def test_collections_snake_case_pagination():
    """Verify get_collection_items terminates properly with snake_case last_page."""
    api = ComixAPI("")
    api.bridge = MagicMock()
    api.bridge.sign.return_value = {"_": "sig"}
    api.bridge.decrypt.return_value = {
        "result": {
            "items": [{"manga": {"id": 1, "title": "Comic 1"}}],
            "meta": {"has_next": False, "last_page": 1}
        }
    }
    api._http_get = MagicMock(return_value={})

    items = api.get_collection_items("100")
    assert len(items) == 1
    assert items[0]["title"] == "Comic 1"


def test_http_get_uses_urllib_without_cookies():
    """Verify _http_get uses urllib.request directly without cookie headers."""
    api = ComixAPI("")
    mock_resp = MagicMock()
    mock_resp.read.return_value = b'{"ok": true}'
    mock_resp.__enter__.return_value = mock_resp
    mock_resp.__exit__.return_value = None

    with patch("urllib.request.urlopen", return_value=mock_resp) as mock_open:
        data = api._http_get("https://comix.li/api/v1/manga", is_json=True)
        assert data == {"ok": True}
        req = mock_open.call_args[0][0]
        assert "Cookie" not in req.headers


def test_http_get_sends_user_supplied_netscape_cookies_only_to_base_host(tmp_path, monkeypatch):
    """Verify user-supplied Netscape cookies work and are scoped to BASE_URL host."""
    cookie_file = tmp_path / "cookies.txt"
    cookie_file.write_text(
        "# Netscape HTTP Cookie File\n"
        "comix.li\tFALSE\t/\tTRUE\t1900000000\tsession\tdummy-session\n"
        ".comix.li\tTRUE\t/\tTRUE\t1900000000\tremember_web\tdummy-remember\n"
        "other.example\tFALSE\t/\tTRUE\t1900000000\texternal\tignore-me\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("COMIX_COOKIES_FILE", str(cookie_file))
    api = ComixAPI("")

    mock_resp = MagicMock()
    mock_resp.read.return_value = b'{"ok": true}'
    mock_resp.__enter__.return_value = mock_resp
    mock_resp.__exit__.return_value = None

    with patch("urllib.request.urlopen", return_value=mock_resp) as mock_open:
        api._http_get("https://comix.li/api/v1/user/history", is_json=True)
        req_comix = mock_open.call_args[0][0]
        assert req_comix.headers.get("Cookie") == "session=dummy-session; remember_web=dummy-remember"

        api._http_get("https://cdn.example.com/image.jpg", is_json=False)
        req_other = mock_open.call_args[0][0]
        assert "Cookie" not in req_other.headers


def test_mirror_domains_base_url_and_cookies(tmp_path, monkeypatch):
    """Verify comix.li, comix.st, and comix.ws work via URL detection, base_url arg, and COMIX_BASE_URL."""
    cookie_file = tmp_path / "mirrors.txt"
    cookie_file.write_text(
        "comix.li\tFALSE\t/\tTRUE\t1900000000\tsession\tli-sess\n"
        ".comix.st\tTRUE\t/\tTRUE\t1900000000\tsession\tst-sess\n"
        ".comix.ws\tTRUE\t/\tTRUE\t1900000000\tsession\tws-sess\n",
        encoding="utf-8",
    )

    mock_resp = MagicMock()
    mock_resp.read.return_value = b'{"ok": true}'
    mock_resp.__enter__.return_value = mock_resp
    mock_resp.__exit__.return_value = None

    for domain, expected_cookie in [("comix.li", "session=li-sess"), ("comix.st", "session=st-sess"), ("comix.ws", "session=ws-sess")]:
        api = ComixAPI(f"https://{domain}/title/emqg8-solo-leveling", cookies=cookie_file)
        assert api.base_url == f"https://{domain}"
        assert api.api_base == f"https://{domain}/api/v1"
        with patch("urllib.request.urlopen", return_value=mock_resp) as mock_open:
            api._http_get(f"https://{domain}/api/v1/user/history", is_json=True)
            req = mock_open.call_args[0][0]
            assert req.headers.get("Cookie") == expected_cookie
            assert req.headers.get("Referer") == f"https://{domain}"

    monkeypatch.setenv("COMIX_BASE_URL", "comix.ws")
    env_api = ComixAPI("")
    assert env_api.base_url == "https://comix.ws"
    assert env_api.api_base == "https://comix.ws/api/v1"


def test_http_get_returns_base64_for_x_enc_binary():
    """Verify _http_get preserves binary encrypted responses with x-enc header."""
    api = ComixAPI("")
    mock_resp = MagicMock()
    mock_resp.read.return_value = b"\x00\x01\x02\xff"
    mock_resp.headers = {"x-enc": "3"}
    mock_resp.__enter__.return_value = mock_resp
    mock_resp.__exit__.return_value = None

    with patch("urllib.request.urlopen", return_value=mock_resp):
        data = api._http_get("https://comix.li/api/v1/chapters/1", is_json=True)
        assert data["__headers__"] == {"x-enc": "3"}
        assert data["__enc_b64__"] == "AAEC/w=="


# -------------------------------------------------------------
# 2. Server Endpoints & Aliases
# -------------------------------------------------------------
def test_server_chapter_pages_endpoint():
    """Verify /api/chapter/{chapter_id}/pages endpoint."""
    mock_data = {
        "chapterId": "42",
        "total_images": 1,
        "images": [{"url": "https://img.comix.li/page1.jpg"}]
    }
    with patch.object(ComixAPI, "bootstrap"), \
         patch.object(ComixAPI, "get_chapter_images", return_value=mock_data):
        resp = client.get("/api/chapter/42/pages")
        assert resp.status_code == 200
        data = resp.json()
        assert data["chapterId"] == "42"
        assert data["images"][0]["url"].startswith("/api/image?url=")


def test_server_collection_alias_endpoint():
    """Verify /api/collection/{id} alias endpoint."""
    mock_items = [{"title": "Series in Collection"}]
    with patch.object(ComixAPI, "get_collection_items", return_value=mock_items):
        resp = client.get("/api/collection/99")
        assert resp.status_code == 200
        assert resp.json()["count"] == 1


def test_server_title_aliases():
    """Verify /api/title/{slug_or_id}, chapters, and groups aliases."""
    mock_meta = {
        "hid": "sl1",
        "slug": "solo-leveling",
        "title": "Solo Leveling",
        "authors": [{"title": "Chugong"}],
        "artists": [{"title": "DUBU"}],
        "genres": [{"title": "Action"}],
        "demographic": {"title": "Shounen"}
    }
    mock_groups = [{"id": 1, "name": "Reaper"}]

    def mock_bootstrap(self):
        self.metadata = mock_meta
        self.manga_title = "Solo Leveling"
        self.manga_slug = "sl1-solo-leveling"
        self.manga_hid = "sl1"

    with patch.object(ComixAPI, "bootstrap", side_effect=mock_bootstrap, autospec=True), \
         patch.object(ComixAPI, "get_manga_groups", return_value=mock_groups):
        # 1. /api/title/{id}
        resp1 = client.get("/api/title/sl1-solo-leveling")
        assert resp1.status_code == 200
        assert resp1.json()["comic"]["authors"] == "Chugong"

        # 2. /api/title/{id}/groups
        resp2 = client.get("/api/title/sl1-solo-leveling/groups")
        assert resp2.status_code == 200
        assert resp2.json()["groups"][0]["name"] == "Reaper"

    # 3. /api/title/{id}/chapters
    mock_ch_page = {
        "chapters": [{"id": "c1", "number": 1}],
        "pagination": {"current_page": 1, "last_page": 1, "total": 1, "limit": 30}
    }
    with patch.object(ComixAPI, "bootstrap"), \
         patch.object(ComixAPI, "fetch_chapters_page", return_value=mock_ch_page):
        resp3 = client.get("/api/title/sl1-solo-leveling/chapters")
        assert resp3.status_code == 200
        assert resp3.json()["chapters"][0]["number"] == 1


def test_server_following_and_history_aliases():
    """Verify /api/following and /api/history aliases."""
    with patch.object(ComixAPI, "get_following_titles", return_value=[{"title": "Bookmarked Title"}]), \
         patch.object(ComixAPI, "get_user_history", return_value=[{"title": "History Title"}]):
        resp1 = client.get("/api/following")
        assert resp1.status_code == 200
        assert resp1.json()["items"][0]["title"] == "Bookmarked Title"

        resp2 = client.get("/api/history")
        assert resp2.status_code == 200
        assert resp2.json()["items"][0]["title"] == "History Title"


def test_server_export_media_types():
    """Verify export endpoints return appropriate content-type headers."""
    with patch.object(ComixAPI, "export_user_bookmarks", return_value="Title,Chapter\nSolo,100"):
        resp = client.get("/api/user/export?format=csv")
        assert resp.status_code == 200
        assert "text/csv" in resp.headers["content-type"]


def test_server_flexible_search_and_trending_params():
    """Verify /api/search and /api/trending accept singular/alias parameters."""
    with patch.object(ComixAPI, "search_titles", return_value=[{"title": "Search Result"}]):
        resp = client.get("/api/search?q=Solo&genre=Action&demographic=shounen")
        assert resp.status_code == 200
        assert resp.json()["count"] == 1

    with patch.object(ComixAPI, "get_top_titles", return_value=[{"title": "Trending Result"}]) as mock_top:
        resp = client.get("/api/trending?type=follows")
        assert resp.status_code == 200
        assert resp.json()["trend_type"] == "follows"
        assert mock_top.call_args[1]["type_filter"] == "follows"


def test_server_download_series_endpoint(tmp_path):
    """Verify /api/download/series endpoint."""
    fake_file = tmp_path / "Solo Leveling - Ch 001.cbz"
    fake_file.write_text("cbz-content", encoding="utf-8")

    mock_chapters = [{"id": "c1", "number": 1, "name": "Chapter 1"}]

    with patch.object(ComixAPI, "bootstrap"), \
         patch.object(ComixAPI, "fetch_all_chapters", return_value=mock_chapters), \
         patch.object(ComixDownloader, "download_chapter", return_value=fake_file):
        payload = {
            "manga": "emqg8-solo-leveling",
            "chapter_range": "1",
            "format": "cbz",
            "merge": False
        }
        resp = client.post("/api/download/series", json=payload)
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["total_downloaded"] == 1
        assert "Solo Leveling - Ch 001.cbz" in data["files"]
