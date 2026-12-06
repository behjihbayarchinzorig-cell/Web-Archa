"""
Change detection for DIGITAL ARCHAEOLOGY.

Two jobs:
  1. diff_texts()        - compare two texts block by block: added, removed, modified, similarity.
  2. classify_change()   - decide, from the previous state and a new observation, whether to
                           store a snapshot and whether to record a change event.

Design rules taken from the research brief:
  * A failed request is an observation, never a disappearance.
  * A different hash alone does not make a meaningful change.
  * Identical content never creates a second event.
  * Every comparison is text-only: it says nothing about layout, images or site structure.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from core.text_utils import normalize_text

# Tuning knobs. They are deliberately visible and easy to change.
MODIFIED_PAIR_MIN_RATIO = 0.5     # two replaced blocks this similar count as one edited block
MIN_CHANGED_CHARS = 40            # smaller total differences are treated as noise
EXCERPT_LIMIT = 20000             # matches the database CHECK on added_text / removed_text


@dataclass
class TextDiff:
    similarity: float                                   # 0.0 to 1.0, character-weighted, text only
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    modified: list[tuple[str, str]] = field(default_factory=list)   # (old block, new block)
    unchanged_blocks: int = 0
    modified_chars: int = 0     # characters that differ inside edited blocks
    # Display order: ("equal" | "removed" | "added" | "modified", old block or None, new block or None)
    ops: list[tuple[str, str | None, str | None]] = field(default_factory=list)

    @property
    def changed_chars(self) -> int:
        return sum(len(b) for b in self.added) + sum(len(b) for b in self.removed) + self.modified_chars

    @property
    def is_identical(self) -> bool:
        return not (self.added or self.removed or self.modified)


def to_blocks(text: str) -> list[str]:
    """Split text into blocks (one per line) and normalise each. Empty blocks are dropped."""
    return [b for b in (normalize_text(line) for line in text.splitlines()) if b]


def diff_texts(old: str, new: str) -> TextDiff:
    """
    Compare two texts block by block.

    similarity = 2 * matched characters / (old characters + new characters), where matched
    characters are the unchanged blocks plus, for each edited block pair, its own similarity
    ratio times the pair's average length. Two empty texts are identical (1.0); an empty text
    against a non-empty one is 0.0.
    """
    old_blocks, new_blocks = to_blocks(old), to_blocks(new)
    total = sum(map(len, old_blocks)) + sum(map(len, new_blocks))
    if total == 0:
        return TextDiff(similarity=1.0)

    diff = TextDiff(similarity=0.0)
    matched = 0.0
    matcher = SequenceMatcher(None, old_blocks, new_blocks, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            diff.unchanged_blocks += i2 - i1
            matched += sum(len(b) for b in old_blocks[i1:i2])
            diff.ops.extend(("equal", old_blocks[i1 + k], new_blocks[j1 + k]) for k in range(i2 - i1))
        elif tag == "delete":
            diff.removed.extend(old_blocks[i1:i2])
            diff.ops.extend(("removed", b, None) for b in old_blocks[i1:i2])
        elif tag == "insert":
            diff.added.extend(new_blocks[j1:j2])
            diff.ops.extend(("added", None, b) for b in new_blocks[j1:j2])
        else:  # replace: pair blocks that look like edits of each other
            olds, news = old_blocks[i1:i2], new_blocks[j1:j2]
            unused = list(range(len(news)))
            for old_block in olds:
                best_ratio, best_j = 0.0, None
                for j in unused:
                    ratio = SequenceMatcher(None, old_block, news[j], autojunk=False).ratio()
                    if ratio > best_ratio:
                        best_ratio, best_j = ratio, j
                if best_j is not None and best_ratio >= MODIFIED_PAIR_MIN_RATIO:
                    unused.remove(best_j)
                    diff.modified.append((old_block, news[best_j]))
                    inner = SequenceMatcher(None, old_block, news[best_j], autojunk=False)
                    diff.modified_chars += sum(max(a2 - a1, b2 - b1)
                                               for t, a1, a2, b1, b2 in inner.get_opcodes() if t != "equal")
                    matched += best_ratio * (len(old_block) + len(news[best_j])) / 2
                    diff.ops.append(("modified", old_block, news[best_j]))
                else:
                    diff.removed.append(old_block)
                    diff.ops.append(("removed", old_block, None))
            diff.added.extend(news[j] for j in unused)
            diff.ops.extend(("added", None, news[j]) for j in unused)
    diff.similarity = round(min(1.0, 2 * matched / total), 4)
    return diff


def _differs_only_in_numbers(diff: TextDiff) -> bool:
    """True when the only differences are digits (visitor counters, dates, view counts)."""
    if diff.added or diff.removed:
        return False
    strip = lambda s: re.sub(r"\d+", "#", s)
    return bool(diff.modified) and all(strip(o) == strip(n) for o, n in diff.modified)


# --------------------------------------------------------------------------
# Classification
# --------------------------------------------------------------------------
@dataclass
class Observation:
    """What the worker saw on this visit."""
    extraction_status: str            # ok, empty, non_text, failed, timeout, blocked_by_robots
    http_status: int | None = None
    content_hash: str | None = None
    text: str = ""


@dataclass
class PreviousState:
    """What is already stored for this page."""
    last_ok_hash: str | None = None          # hash of the most recent successful snapshot
    last_ok_text: str = ""
    last_attempt_ok: bool = True             # was the most recent visit (any status) a success?
    has_any_snapshot: bool = False           # any snapshot of this page at all
    domain_has_other_snapshots: bool = False


@dataclass
class Decision:
    record_snapshot: bool
    change_type: str | None = None           # new_page, content_change, restored_access, or None
    reason: str = ""
    diff: TextDiff | None = None


def classify_change(previous: PreviousState, current: Observation) -> Decision:
    """
    Rules, in order:
      1. Unsuccessful visit: store it as an observation, no change event.
      2. First successful visit to a page: store it. It is a 'new_page' event only if the
         domain already had other snapshots; the very first visit of a domain is a baseline.
      3. Success after an unsuccessful visit: 'restored_access'.
      4. Same hash as the last successful snapshot: store nothing, no event.
      5. Different hash but only tiny or numeric differences: store (new baseline), no event.
      6. Otherwise: 'content_change'.
    """
    if current.extraction_status != "ok":
        return Decision(True, None, f"observation: {current.extraction_status}")

    if previous.last_ok_hash is None:
        if previous.domain_has_other_snapshots:
            return Decision(True, "new_page", "first successful snapshot of a new page")
        return Decision(True, None, "baseline snapshot")

    diff = diff_texts(previous.last_ok_text, current.text)

    if not previous.last_attempt_ok:
        return Decision(True, "restored_access", "page responded again after an unsuccessful visit", diff)

    if current.content_hash == previous.last_ok_hash:
        return Decision(False, None, "identical content", None)

    if diff.is_identical:
        return Decision(True, None, "hash changed but text blocks are identical", diff)
    if _differs_only_in_numbers(diff):
        return Decision(True, None, "only numbers changed (counters, dates)", diff)
    if diff.changed_chars < MIN_CHANGED_CHARS:
        return Decision(True, None, "difference below the minimum size", diff)
    return Decision(True, "content_change", "meaningful text difference", diff)


def excerpt(blocks: list[str], limit: int = EXCERPT_LIMIT) -> str | None:
    """Join blocks for storage in changes.added_text / removed_text, within the DB limit."""
    text = "\n".join(blocks)
    if not text:
        return None
    return text if len(text) <= limit else text[: limit - 1] + "\u2026"
