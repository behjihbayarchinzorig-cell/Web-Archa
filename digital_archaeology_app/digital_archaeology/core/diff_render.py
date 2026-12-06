"""Turn a TextDiff into two HTML panels (old | new) with additions and removals highlighted."""
from __future__ import annotations

import html
import re
from difflib import SequenceMatcher

from core.change_detection import TextDiff


def _inline(old: str, new: str) -> tuple[str, str]:
    """Word-level highlight inside an edited block."""
    a, b = re.findall(r"\S+|\s+", old), re.findall(r"\S+|\s+", new)
    left, right = [], []
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        old_part, new_part = html.escape("".join(a[i1:i2])), html.escape("".join(b[j1:j2]))
        if tag == "equal":
            left.append(old_part); right.append(new_part)
        else:
            if old_part:
                left.append(f"<del>{old_part}</del>")
            if new_part:
                right.append(f"<ins>{new_part}</ins>")
    return "".join(left), "".join(right)


def render_side_by_side(diff: TextDiff, max_blocks: int = 400) -> tuple[str, str, bool]:
    """
    Returns (left_html, right_html, truncated). All text is HTML-escaped.
    Unchanged blocks are shown plain; removed blocks only on the left, added only on the right.
    """
    left, right = [], []
    for shown, (kind, old, new) in enumerate(diff.ops):
        if shown >= max_blocks:
            return "".join(left), "".join(right), True
        if kind == "equal":
            left.append(f'<p class="blk">{html.escape(old or "")}</p>')
            right.append(f'<p class="blk">{html.escape(new or "")}</p>')
        elif kind == "removed":
            left.append(f'<p class="blk removed">{html.escape(old or "")}</p>')
            right.append('<p class="blk gap"></p>')
        elif kind == "added":
            left.append('<p class="blk gap"></p>')
            right.append(f'<p class="blk added">{html.escape(new or "")}</p>')
        else:
            l, r = _inline(old or "", new or "")
            left.append(f'<p class="blk modified">{l}</p>')
            right.append(f'<p class="blk modified">{r}</p>')
    return "".join(left), "".join(right), False
