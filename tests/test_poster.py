from pathlib import Path

from backend.render.poster import POSTER_WINDOW, extract_poster, make_poster, poster_time
from backend.store.blobs import LocalStorage

TINY = Path(__file__).parent / "fixtures" / "tiny.mp4"  # 1s h264+aac


def test_extract_poster_writes_valid_jpeg(tmp_path):
    out = tmp_path / "p.jpg"
    extract_poster(TINY, out, at=0.0)
    data = out.read_bytes()
    assert data[:3] == b"\xff\xd8\xff"  # JPEG magic bytes
    assert len(data) > 100


def test_poster_time_is_bounded_and_reproducible():
    d = 100.0
    t1 = poster_time(d, "clip-abc")
    assert t1 == poster_time(d, "clip-abc")  # 同 seed 可重現
    assert 0.1 * d <= t1 <= 0.9 * d  # 有界
    assert poster_time(d, "other-seed") != t1  # 不同 seed 多半不同


def test_poster_time_short_duration_is_zero():
    assert poster_time(POSTER_WINDOW, "x") == 0.0
    assert poster_time(1.0, "x") == 0.0


def test_make_poster_probes_and_puts(tmp_path):
    storage = LocalStorage(tmp_path / "blobs")
    make_poster(TINY, storage, "posters/x.jpg", seed="x")  # duration=None → 自己 probe
    assert storage.exists("posters/x.jpg")
    assert storage.local_path("posters/x.jpg").read_bytes()[:3] == b"\xff\xd8\xff"
