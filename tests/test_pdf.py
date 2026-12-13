"""
Unit tests for PDF compilation and cover art insertion.
"""

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch
from PIL import Image
import pytest

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.pdf import merge_pdf_files, download_single_image, HAS_PYMUPDF
if HAS_PYMUPDF:
    import pymupdf


def create_dummy_pdf(path: Path, num_pages: int = 1, color: str = "white"):
    images = [Image.new("RGB", (100, 100), color=color) for _ in range(num_pages)]
    images[0].save(path, save_all=True, append_images=images[1:], resolution=100.0)
    for im in images:
        im.close()


def create_dummy_image(path: Path, color: str = "blue"):
    im = Image.new("RGB", (120, 180), color=color)
    im.save(path, format="JPEG")
    im.close()


def test_merge_pdf_files_with_cover(tmp_path):
    if not HAS_PYMUPDF:
        pytest.skip("PyMuPDF not installed")

    ch1_pdf = tmp_path / "Ch1.pdf"
    ch2_pdf = tmp_path / "Ch2.pdf"
    cover_img = tmp_path / "cover.jpg"
    merged_pdf = tmp_path / "Merged.pdf"

    create_dummy_pdf(ch1_pdf, num_pages=2, color="red")
    create_dummy_pdf(ch2_pdf, num_pages=3, color="green")
    create_dummy_image(cover_img, color="blue")

    success = merge_pdf_files(
        pdf_list=[ch1_pdf, ch2_pdf],
        final_pdf_path=merged_pdf,
        cover_image_path=cover_img
    )
    assert success is True
    assert merged_pdf.exists()

    # Total pages: 1 (cover) + 2 (ch1) + 3 (ch2) = 6 pages
    with pymupdf.open(str(merged_pdf)) as doc:
        assert doc.page_count == 6


def test_merge_pdf_files_without_cover(tmp_path):
    if not HAS_PYMUPDF:
        pytest.skip("PyMuPDF not installed")

    ch1_pdf = tmp_path / "Ch1.pdf"
    ch2_pdf = tmp_path / "Ch2.pdf"
    merged_pdf = tmp_path / "Merged_No_Cover.pdf"

    create_dummy_pdf(ch1_pdf, num_pages=2)
    create_dummy_pdf(ch2_pdf, num_pages=3)

    success = merge_pdf_files(
        pdf_list=[ch1_pdf, ch2_pdf],
        final_pdf_path=merged_pdf,
        cover_image_path=None
    )
    assert success is True
    with pymupdf.open(str(merged_pdf)) as doc:
        assert doc.page_count == 5


def test_download_single_image_referer_only_for_comix_li(tmp_path):
    mock_resp = MagicMock()
    mock_resp.read.return_value = b"imgbytes"
    mock_resp.__enter__.return_value = mock_resp
    mock_resp.__exit__.return_value = None

    with patch("urllib.request.urlopen", return_value=mock_resp) as mock_open:
        for domain in ("comix.li", "comix.st", "comix.ws"):
            assert download_single_image(f"https://{domain}/images/covers/a.jpg", tmp_path / "cover.jpg") is True
            assert mock_open.call_args[0][0].headers.get("Referer") == f"https://{domain}"

    with patch("urllib.request.urlopen", return_value=mock_resp) as mock_open:
        assert download_single_image("https://pq4.mattspace.site/hi/page.webp", tmp_path / "page.webp") is True
        assert "Referer" not in mock_open.call_args[0][0].headers


def test_build_pdf_from_urls_streams_and_cleans_temp_dir(tmp_path):
    from src.pdf import build_pdf_from_urls

    out_pdf = tmp_path / "chapter.pdf"
    p1 = tmp_path / "src_1.jpg"
    p2 = tmp_path / "src_2.jpg"
    create_dummy_image(p1, color="red")
    create_dummy_image(p2, color="green")

    def fake_fetch(img_urls, temp_img_dir, **kwargs):
        temp_img_dir.mkdir(parents=True, exist_ok=True)
        dst1 = temp_img_dir / "page_0000.jpg"
        dst2 = temp_img_dir / "page_0001.jpg"
        dst1.write_bytes(p1.read_bytes())
        dst2.write_bytes(p2.read_bytes())
        return [(img_urls[0], dst1), (img_urls[1], dst2)]

    with patch("src.pdf.fetch_chapter_images", side_effect=fake_fetch):
        assert build_pdf_from_urls(["https://example.com/1.jpg", "https://example.com/2.jpg"], out_pdf) is True

    assert out_pdf.exists()
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".tmp_")]
    if HAS_PYMUPDF:
        with pymupdf.open(str(out_pdf)) as doc:
            assert doc.page_count == 2
