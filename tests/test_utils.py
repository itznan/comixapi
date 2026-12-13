"""
Unit tests for comix downloader utilities and chapter parsing.
"""

import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.utils import parse_chapter_spec, sanitize_filename


def test_sanitize_filename():
    assert sanitize_filename('Solo: Leveling / Ragnarok * "Test"?') == "Solo Leveling  Ragnarok  Test"
    assert sanitize_filename("Normal Title 123") == "Normal Title 123"
    assert sanitize_filename("Chapter <10> | [Group]") == "Chapter 10  [Group]"


def test_sanitize_filename_rejects_empty_and_traversal_names():
    assert sanitize_filename(None) == "unknown"
    assert sanitize_filename(".") == "unknown"
    assert sanitize_filename("..") == "unknown"
    assert sanitize_filename("...") == "unknown"


def test_parse_chapter_spec_range():
    res = parse_chapter_spec("1-5")
    assert all(chapter in res for chapter in (1, 2, 3, 4, 5))
    assert 5.5 not in res


def test_parse_chapter_spec_comma():
    res = parse_chapter_spec("1, 3, 7")
    assert all(chapter in res for chapter in (1, 3, 7))
    assert 2 not in res


def test_parse_chapter_spec_mixed():
    res = parse_chapter_spec("1-3, 5, 8-10")
    assert all(chapter in res for chapter in (1, 2, 3, 5, 8, 9, 10))
    assert 7 not in res


def test_parse_chapter_spec_decimal():
    res = parse_chapter_spec("12.5, 13")
    assert 12.5 in res
    assert 13 in res


def test_parse_chapter_spec_plus():
    res = parse_chapter_spec("9990+")
    assert 9990 in res
    assert 9995 in res
    assert 9989 not in res


def test_parse_chapter_spec_keywords_safe():
    # Keywords should not raise exceptions
    assert not parse_chapter_spec("all")
    assert not parse_chapter_spec("latest")
    assert not parse_chapter_spec("last")
    assert 5 in parse_chapter_spec("invalid, 5")


def test_parse_chapter_spec_matches_fractional_chapters_and_large_ranges():
    selection = parse_chapter_spec("10+, 1-100000000")
    assert 10.5 in selection
    assert 12.1 in selection
    assert 10.5 in parse_chapter_spec("10.5+")
    assert 10 not in parse_chapter_spec("10.5+")
    assert 99999999.5 in selection


def test_parse_chapter_spec_uses_inclusive_continuous_range():
    selection = parse_chapter_spec("1.5-3.5")
    assert 2.25 in selection
    assert 3.5 in selection
    assert 3.5001 not in selection
