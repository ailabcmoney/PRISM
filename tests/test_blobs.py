from pathlib import Path

import boto3
import pytest
from moto import mock_aws

from backend.store.blobs import LocalStorage, S3Storage, make_storage

_BUCKET = "prism-data-test"


# ── LocalStorage ──────────────────────────────────────────────


def test_local_put_exists_materialize_delete(tmp_path: Path):
    src = tmp_path / "src.bin"
    src.write_bytes(b"hello")
    store = LocalStorage(tmp_path / "root")

    assert store.exists("a/b.bin") is False
    store.put("a/b.bin", src)
    assert store.exists("a/b.bin") is True

    with store.materialize("a/b.bin") as local:
        assert local.read_bytes() == b"hello"

    assert store.presigned_url("a/b.bin") is None
    assert store.local_path("a/b.bin") == (tmp_path / "root" / "a" / "b.bin")

    store.delete("a/b.bin")
    assert store.exists("a/b.bin") is False


# ── S3Storage (moto) ──────────────────────────────────────────


@pytest.fixture
def s3_store():
    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket=_BUCKET)
        yield S3Storage(_BUCKET, "us-east-1")


def test_s3_put_exists_materialize_delete(s3_store, tmp_path: Path):
    src = tmp_path / "src.bin"
    src.write_bytes(b"world")

    assert s3_store.exists("k/v.bin") is False
    s3_store.put("k/v.bin", src)
    assert s3_store.exists("k/v.bin") is True

    with s3_store.materialize("k/v.bin") as local:
        assert local.read_bytes() == b"world"

    s3_store.delete("k/v.bin")
    assert s3_store.exists("k/v.bin") is False


def test_s3_presigned_url_points_at_key(s3_store):
    url = s3_store.presigned_url("k/v.bin", expires=60)
    assert _BUCKET in url and "k/v.bin" in url
    assert s3_store.local_path("k/v.bin") is None


# ── factory ───────────────────────────────────────────────────


def test_make_storage_selects_local_when_no_bucket(tmp_path: Path):
    from backend.config import Settings

    store = make_storage(Settings(data_dir=tmp_path, blob_bucket=""))
    assert isinstance(store, LocalStorage)


def test_make_storage_selects_s3_when_bucket_set(tmp_path: Path):
    from backend.config import Settings

    with mock_aws():
        store = make_storage(Settings(data_dir=tmp_path, blob_bucket=_BUCKET))
    assert isinstance(store, S3Storage)


def test_put_accepts_content_type(tmp_path):
    from backend.store.blobs import LocalStorage
    src = tmp_path / "a.jpg"
    src.write_bytes(b"x")
    st = LocalStorage(tmp_path / "root")
    st.put("k/a.jpg", src, content_type="image/jpeg")  # Local 忽略、不炸
    assert st.exists("k/a.jpg")


def test_s3_put_passes_content_type(monkeypatch, tmp_path):
    from backend.store.blobs import S3Storage
    src = tmp_path / "v.mp4"
    src.write_bytes(b"x")
    calls = {}

    class _Client:
        def upload_file(self, filename, bucket, key, ExtraArgs=None):
            calls["extra"] = ExtraArgs

    st = S3Storage.__new__(S3Storage)
    st.bucket = "b"
    st.client = _Client()
    st.put("k/v.mp4", src, content_type="video/mp4")
    assert calls["extra"] == {"ContentType": "video/mp4"}
    st.put("k/v.mp4", src)
    assert calls["extra"] is None
