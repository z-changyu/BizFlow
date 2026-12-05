"""Local object storage for attachment files."""

import uuid
from pathlib import Path

from app.core.config import REPO_ROOT, settings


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
    root = storage_root()
    path = (root / object_key).resolve()
    if root not in path.parents:
        raise ValueError("invalid object key")
    return path


def save_bytes(object_key: str, data: bytes) -> None:
    path = resolve_object_path(object_key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def delete_object(object_key: str) -> None:
    path = resolve_object_path(object_key)
    path.unlink(missing_ok=True)
