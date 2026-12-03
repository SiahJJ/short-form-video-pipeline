"""Use YouTube's Content ID as an early copyright check for every platform.

YouTube uploads can sit private (scheduled with `publishAt`) for hours, and Content ID scans them in that time.
When YouTube blocks one, the same footage is a risk on every platform, so the pipeline holds everything else
cut from that source video *before* it goes out anywhere:

- not-yet-uploaded YouTube clips of the source -> skipped
- queued Instagram drafts of the source -> held (Facebook and TikTok only take what Instagram published)
- anything already live -> reported, never deleted automatically

Only blocks count. A "viewable" claim (usually music, monetization only) leaves the clip playable, and pulling
those would throw away good clips. Blocking every trailer-based source would too: in practice only clips that
used more of a studio's footage than it allows got blocked.
"""
from __future__ import annotations

BLOCKED_COUNTRIES = 50     # Studio's "Blocked" notice = blocked (nearly) everywhere


def blocked_reason(item: dict) -> str | None:
    """Why a `videos.list(part="status,contentDetails")` item counts as copyright-blocked, else None."""
    st, cd = item.get("status", {}), item.get("contentDetails", {})
    if st.get("uploadStatus") == "rejected":
        return f"rejected: {st.get('rejectionReason') or 'unknown'}"
    if st.get("rejectionReason"):
        return f"rejection: {st['rejectionReason']}"
    rr = cd.get("regionRestriction") or {}
    if len(rr.get("blocked", [])) >= BLOCKED_COUNTRIES:
        return f"blocked in {len(rr['blocked'])} countries"
    if "allowed" in rr and len(rr["allowed"]) < 10:
        return f"allowed in only {len(rr['allowed'])} countries"
    return None


def plan_holds(blocked_source: str, youtube_clips: list[dict], drafts: list[dict], posted: set[str]) -> dict:
    """What to hold for one blocked source video.

    youtube_clips: [{"id", "source", "status", "youtube_id"}]; drafts: [{"queue_id", "source", "status"}];
    posted: queue ids already published or dispatched.
    """
    yt = [c["id"] for c in youtube_clips
          if c["source"] == blocked_source and c["status"] == "pending" and not c.get("youtube_id")]
    same = [d for d in drafts if d["source"] == blocked_source]
    hold = [d["queue_id"] for d in same if d["queue_id"] not in posted and d["status"] == "draft"]
    live = [d["queue_id"] for d in same if d["queue_id"] in posted]
    return {"skip_youtube": yt, "hold_drafts": hold, "already_live": live}
