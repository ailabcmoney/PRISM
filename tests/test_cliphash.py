from backend.render.cliphash import clip_hash, render_key


def test_same_content_different_key_order_same_hash():
    a = {"id": "c1", "title": "嗨", "segments": [{"srcStart": 1.5, "srcEnd": 9.0}]}
    b = {"segments": [{"srcEnd": 9.0, "srcStart": 1.5}], "title": "嗨", "id": "c1"}
    assert clip_hash(a) == clip_hash(b)
    assert len(clip_hash(a)) == 16


def test_any_field_change_changes_hash():
    a = {"id": "c1", "title": "嗨"}
    assert clip_hash(a) != clip_hash({"id": "c1", "title": "嗨嗨"})


def test_render_key_format():
    assert render_key("c1", "abc123") == "renders/c1/abc123.mp4"
