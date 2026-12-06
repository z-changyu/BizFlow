"""Object storage: local filesystem for dev, MinIO/S3 for delivery."""

import os
import tempfile
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from app.core.config import REPO_ROOT, settings


def _use_s3() -> bool:
    return settings.object_storage_mode.lower() in {"minio", "s3"}


def storage_root() -> Path:
    root = Path(settings.object_storage_root)
    if not root.is_absolute():
        root = REPO_ROOT / root
    root.mkdir(parents=True, exist_ok=True)
    return root.resolve()


def build_object_key(
    visit_id: uuid.UUID, attachment_id: uuid.UUID, suffix: str
) -> str:
    return f"visits/{visit_id}/{attachment_id}{suffix}"


def resolve_object_path(object_key: str) -> Path:
    if _use_s3():
        raise ValueError("S3/MinIO 模式没有本地对象路径")
    root = storage_root()
    path = (root / object_key).resolve()
    if root not in path.parents:
        raise ValueError("invalid object key")
    return path


def _s3_client():
    import boto3  # type: ignore[import-untyped]

    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url,
        aws_access_key_id=settings.s3_access_key,
        aws_secret_access_key=settings.s3_secret_key,
        region_name=settings.s3_region,
    )


def _ensure_bucket(client) -> None:
    try:
        client.head_bucket(Bucket=settings.s3_bucket)
    except Exception:  # noqa: BLE001
        client.create_bucket(Bucket=settings.s3_bucket)


def save_bytes(object_key: str, data: bytes) -> None:
    if _use_s3():
        client = _s3_client()
        _ensure_bucket(client)
        client.put_object(
            Bucket=settings.s3_bucket,
            Key=object_key,
            Body=data,
        )
        return
    path = resolve_object_path(object_key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def delete_object(object_key: str) -> None:
    if _use_s3():
        client = _s3_client()
        client.delete_object(Bucket=settings.s3_bucket, Key=object_key)
        return
    path = resolve_object_path(object_key)
    path.unlink(missing_ok=True)


def read_bytes(object_key: str) -> bytes:
    if _use_s3():
        client = _s3_client()
        response = client.get_object(
            Bucket=settings.s3_bucket, Key=object_key
        )
        return response["Body"].read()
    return resolve_object_path(object_key).read_bytes()


@contextmanager
def materialized_object(object_key: str) -> Iterator[Path]:
    """Yield a local path for parsing, downloading from S3 when needed."""
    if not _use_s3():
        yield resolve_object_path(object_key)
        return
    client = _s3_client()
    suffix = Path(object_key).suffix
    fd, raw_path = tempfile.mkstemp(prefix="bizflow-", suffix=suffix)
    os.close(fd)
    path = Path(raw_path)
    try:
        client.download_file(
            settings.s3_bucket, object_key, str(path)
        )
        yield path
    finally:
        path.unlink(missing_ok=True)


def check_storage() -> bool:
    if not _use_s3():
        return True
    client = _s3_client()
    client.head_bucket(Bucket=settings.s3_bucket)
    return True
