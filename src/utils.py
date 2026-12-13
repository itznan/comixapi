"""
General helper functions for comix downloader.
"""

import re
import sys
import math

# Force UTF-8 on Windows stdout if possible
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

class tqdm:
    """Lightweight progress helper used when downloading pages."""

    def __init__(self, iterable=None, total=None, desc="", unit="", **kwargs):
        self.iterable = iterable
        self.total = total or (len(iterable) if iterable else 0)
        self.desc = desc
        self.n = 0

    def __iter__(self):
        for item in self.iterable:
            yield item
            self.update(1)

    def update(self, n=1):
        self.n += n

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


def sanitize_filename(name: str | None) -> str:
    """Sanitize string for safe filenames across Windows, macOS, Linux."""
    cleaned = re.sub(r'[\\/*?:"<>|]', "", str(name or "")).strip().strip(".").strip()
    return cleaned or "unknown"


class ChapterSelection:
    """Compact chapter-number selection supporting direct membership checks."""

    def __init__(self):
        self.values = set()
        self.ranges = []

    def __contains__(self, chapter) -> bool:
        try:
            number = float(chapter)
        except (TypeError, ValueError):
            return False
        if not math.isfinite(number):
            return False
        return number in self.values or any(
            start <= number and (end is None or number <= end)
            for start, end in self.ranges
        )

    def __bool__(self) -> bool:
        return bool(self.values or self.ranges)


def parse_chapter_spec(spec: str) -> ChapterSelection:
    """Parse chapter numbers and inclusive ranges without expanding range members."""
    selection = ChapterSelection()
    for part in str(spec or "").split(","):
        part = part.strip()
        if not part or part.lower() in ("all", "latest", "last"):
            continue
        range_match = re.fullmatch(r"(-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)", part)
        plus_match = re.fullmatch(r"(-?\d+(?:\.\d+)?)\+", part)
        if range_match:
            try:
                start, end = map(float, range_match.groups())
                if start <= end:
                    selection.ranges.append((start, end))
            except ValueError:
                pass
        elif plus_match:
            try:
                start = float(plus_match.group(1))
                selection.ranges.append((start, None))
            except ValueError:
                pass
        else:
            try:
                val = float(part)
                if math.isfinite(val):
                    selection.values.add(val)
            except ValueError:
                pass
    return selection


