from publishing.copyright_canary import blocked_reason, plan_holds
from publishing.rebaseline import is_stale, rebaseline, sha256


def test_blocked_reason():
    ok = {"status": {"uploadStatus": "processed"}, "contentDetails": {}}
    assert blocked_reason(ok) is None
    blocked = {"status": {"uploadStatus": "processed"},
               "contentDetails": {"regionRestriction": {"blocked": ["X"] * 249}}}
    assert "249" in blocked_reason(blocked)
    few = {"status": {}, "contentDetails": {"regionRestriction": {"blocked": ["DE", "FR"]}}}
    assert blocked_reason(few) is None                        # a couple of countries is not a block
    assert blocked_reason({"status": {"uploadStatus": "rejected", "rejectionReason": "claim"}}).startswith("rejected")


def test_plan_holds_spares_other_sources_and_reports_live_posts():
    clips = [{"id": 1, "source": "A", "status": "pending"}, {"id": 2, "source": "A", "status": "uploaded", "youtube_id": "x"},
             {"id": 3, "source": "B", "status": "pending"}]
    drafts = [{"queue_id": "10", "source": "A", "status": "draft"}, {"queue_id": "11", "source": "A", "status": "draft"},
              {"queue_id": "12", "source": "B", "status": "draft"}]
    plan = plan_holds("A", clips, drafts, posted={"11"})
    assert plan == {"skip_youtube": [1], "hold_drafts": ["10"], "already_live": ["11"]}


def test_rebaseline_only_unposted_drafts_whose_source_changed(tmp_path):
    src = tmp_path / "clip.mp4"
    src.write_bytes(b"first render")
    draft = {"queue_id": 7, "status": "draft", "approved": False, "prepared_from_path": str(src),
             "prepared_from_sha256": sha256(src), "prepared_from_size": src.stat().st_size, "title_card": True}
    assert is_stale(draft, posted=set()) is None              # unchanged -> leave it
    src.write_bytes(b"re-rendered under the same name")
    assert is_stale(draft, posted={"7"}) is None              # already posted -> never touch
    assert is_stale({**draft, "approved": True}, set()) is None
    assert is_stale(draft, posted=set()) == src
    d = rebaseline(draft, src)
    assert d["clip_sha256"] == sha256(src) and d["approved"] is False
    assert "prepared_from_sha256" not in d and "title_card" not in d
