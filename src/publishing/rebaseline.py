"""Re-prepare unpublished drafts whose source clip changed on disk.

Each draft records the size and SHA-256 of its source clip when it is prepared, and the release check refuses
a draft whose source no longer matches. That's the right call (the caption might not match the video any
more), but on its own it leaves the draft stuck forever. If the draft was never published, dispatched or
approved, it's safe to start it over from the file that's on disk now: the normal pipeline re-prepares,
re-transcribes and re-verifies it before any approval.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

RESET_FIELDS = ("prepared_from_path", "prepared_from_sha256", "prepared_from_size", "title_card")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def is_stale(draft: dict, posted: set[str]) -> Path | None:
    """The current source file if this draft's recorded source changed, else None. Never for posted,
    dispatched or approved drafts."""
    if (draft.get("status") != "draft" or draft.get("approved") is not False
            or str(draft.get("queue_id")) in posted):
        return None
    src = Path(str(draft.get("prepared_from_path") or ""))
    if not src.is_file() or not isinstance(draft.get("prepared_from_size"), int):
        return None
    if src.stat().st_size != draft["prepared_from_size"] or sha256(src) != draft.get("prepared_from_sha256"):
        return src
    return None


def rebaseline(draft: dict, src: Path) -> dict:
    """The draft pointed back at its current source, ready to be prepared again (returns a new dict)."""
    d = {k: v for k, v in draft.items() if k not in RESET_FIELDS}
    d.update(clip_path=str(src), clip_sha256=sha256(src), clip_size=src.stat().st_size, approved=False)
    return d
