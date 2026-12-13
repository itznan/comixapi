"""
Unit tests for Trending & "Top" Discovery (/manga/top) endpoint and workflows.
"""

import sys
from pathlib import Path
from unittest.mock import MagicMock

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.api import ComixAPI


def test_get_top_titles_trending():
    api = ComixAPI("")
    api.bridge = MagicMock()
    api.bridge.sign.return_value = {"_": "sig"}
    api.bridge.decrypt.return_value = {
        "result": [
            {"id": 1, "hid": "abc", "title": "Trending Title 1", "latestChapter": 20},
            {"id": 2, "hid": "def", "title": "Trending Title 2", "latestChapter": 45},
        ]
    }
    api._http_get = MagicMock(return_value={})

    titles = api.get_top_titles(type_filter="trending", days=7, limit=10)
    assert len(titles) == 2
    assert titles[0]["title"] == "Trending Title 1"

    # Verify parameters passed to bridge.sign
    call_args = api.bridge.sign.call_args[1]
    assert call_args["params"]["type"] == "trending"
    assert call_args["params"]["days"] == 7
    assert call_args["params"]["limit"] == 10


def test_get_top_titles_follows_days_capped():
    api = ComixAPI("")
    api.bridge = MagicMock()
    api.bridge.sign.return_value = {"_": "sig"}
    api.bridge.decrypt.return_value = {"result": []}
    api._http_get = MagicMock(return_value={})

    # For 'follows', 30 days is capped to 7 days
    api.get_top_titles(type_filter="follows", days=30, limit=5)
    call_args = api.bridge.sign.call_args[1]
    assert call_args["params"]["type"] == "follows"
    assert call_args["params"]["days"] == 7


def test_get_top_titles_alias_normalization():
    api = ComixAPI("")
    api.bridge = MagicMock()
    api.bridge.sign.return_value = {"_": "sig"}
    api.bridge.decrypt.return_value = {"result": []}
    api._http_get = MagicMock(return_value={})

    api.get_top_titles(type_filter="bookmarks", days=1, limit=5)
    call_args = api.bridge.sign.call_args[1]
    assert call_args["params"]["type"] == "follows"
