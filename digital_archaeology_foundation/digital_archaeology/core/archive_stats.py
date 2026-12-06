"""
Statistics over archive captures: how much evidence exists, and where it is missing.

Pure functions, no network. A year with zero captures is reported as a gap: it means
"the archive holds no capture of this domain that year", NOT "the website did not exist".
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from core.wayback import Capture


@dataclass(frozen=True)
class Gap:
    start_year: int
    end_year: int

    @property
    def length(self) -> int:
        return self.end_year - self.start_year + 1


def captures_per_year(captures: list[Capture]) -> dict[int, int]:
    """Year -> number of captures, for every year from the first to the last capture
    (years without captures appear with 0 so gaps are visible, not silently skipped)."""
    if not captures:
        return {}
    counts = Counter(c.year for c in captures)
    return {year: counts.get(year, 0) for year in range(min(counts), max(counts) + 1)}


def find_gaps(per_year: dict[int, int]) -> list[Gap]:
    """Runs of consecutive years with no captures between the first and last captured year."""
    gaps, start = [], None
    for year in sorted(per_year):
        if per_year[year] == 0 and start is None:
            start = year
        elif per_year[year] > 0 and start is not None:
            gaps.append(Gap(start, year - 1))
            start = None
    return gaps


def busiest_years(per_year: dict[int, int], top: int = 3) -> list[tuple[int, int]]:
    """The years with the most captures (ties broken by earlier year)."""
    return sorted(((y, n) for y, n in per_year.items() if n > 0), key=lambda x: (-x[1], x[0]))[:top]


def summarize(captures: list[Capture]) -> dict:
    """Short factual summary of the evidence for one domain."""
    if not captures:
        return {"total": 0, "first": None, "last": None, "years_with_captures": 0, "gaps": []}
    per_year = captures_per_year(captures)
    ordered = sorted(captures, key=lambda c: c.archive_timestamp)
    return {
        "total": len(captures),
        "first": ordered[0].captured_at,
        "last": ordered[-1].captured_at,
        "years_with_captures": sum(1 for n in per_year.values() if n > 0),
        "gaps": find_gaps(per_year),
    }
