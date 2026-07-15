"""Blob 儲存抽象。一個介面、兩個實作：
- S3Storage（prod）：大檔存 S3，durable、與 instance 解耦。
- LocalStorage（測試/離線）：存本機 data_dir，行為等同遷移前。

ffmpeg / whisper 只能吃本機路徑，所以 materialize(key) 會把物件下載到 temp、交出本機
路徑、用完清掉。serving 時 S3 用 presigned_url、local 用 local_path + FileResponse。
"""

from __future__ import annotations

from contextlib import AbstractContextManager, contextmanager
from pathlib import Path
import shutil
import tempfile
from typing import Iterator, Protocol, runtime_checkable

import boto3
from botocore.exceptions import ClientError


@runtime_checkable
class Storage(Protocol):
    def put(self, key: str, local_path: Path, content_type: str | None = None) -> None: ...
    def materialize(self, key: str) -> AbstractContextManager[Path]: ...
    def presigned_url(self, key: str, expires: int = 3600) -> str | None: ...
    def local_path(self, key: str) -> Path | None: ...
    def exists(self, key: str) -> bool: ...
    def delete(self, key: str) -> None: ...


class LocalStorage:
    """檔案系統實作。key 就是 root 底下的相對路徑。"""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    def _p(self, key: str) -> Path:
        return self.root / key

    def put(self, key: str, local_path: Path, content_type: str | None = None) -> None:
        dest = self._p(key)  # content_type：檔案系統無此概念，忽略
        dest.parent.mkdir(parents=True, exist_ok=True)
        if Path(local_path).resolve() != dest.resolve():
            shutil.copyfile(local_path, dest)

    @contextmanager
    def materialize(self, key: str) -> Iterator[Path]:
        yield self._p(key)  # 已是本機檔，不必下載也不必清

    def presigned_url(self, key: str, expires: int = 3600) -> str | None:
        return None  # local 用 local_path + FileResponse 服務

    def local_path(self, key: str) -> Path | None:
        return self._p(key)

    def exists(self, key: str) -> bool:
        return self._p(key).exists()

    def delete(self, key: str) -> None:
        self._p(key).unlink(missing_ok=True)


class S3Storage:
    """S3 實作。credentials 由環境（instance .env / dev AWS profile）提供。"""

    def __init__(self, bucket: str, region: str) -> None:
        self.bucket = bucket
        self.client = boto3.client("s3", region_name=region)

    def put(self, key: str, local_path: Path, content_type: str | None = None) -> None:
        extra = {"ContentType": content_type} if content_type else None
        self.client.upload_file(str(local_path), self.bucket, key, ExtraArgs=extra)

    @contextmanager
    def materialize(self, key: str) -> Iterator[Path]:
        with tempfile.TemporaryDirectory() as td:
            local = Path(td) / Path(key).name
            self.client.download_file(self.bucket, key, str(local))
            yield local

    def presigned_url(self, key: str, expires: int = 3600) -> str | None:
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": key},
            ExpiresIn=expires,
        )

    def local_path(self, key: str) -> Path | None:
        return None

    def exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except ClientError:
            return False

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)


def make_storage(settings) -> Storage:
    """PRISM_BLOB_BUCKET 有設 → S3，否則 → 本機 data_dir。"""
    if settings.blob_bucket:
        return S3Storage(settings.blob_bucket, settings.blob_region)
    return LocalStorage(settings.data_dir)
