"""MinIO/S3 storage adapter tests with a fake client (no network)."""

from pathlib import Path

from app.services import storage


class _FakeS3:
    def __init__(self):
        self.created = False
        self.puts: list[tuple[str, str, bytes]] = []
        self.deleted: list[tuple[str, str]] = []

    def head_bucket(self, Bucket: str) -> None:
        if not self.created:
            raise RuntimeError("missing bucket")

    def create_bucket(self, Bucket: str) -> None:
        self.created = True

    def put_object(self, Bucket: str, Key: str, Body: bytes) -> None:
        self.puts.append((Bucket, Key, Body))

    def delete_object(self, Bucket: str, Key: str) -> None:
        self.deleted.append((Bucket, Key))

    def download_file(self, Bucket: str, Key: str, Filename: str) -> None:
        Path(Filename).write_bytes(b"downloaded")


def test_s3_save_delete_and_materialize(monkeypatch) -> None:
    fake = _FakeS3()
    monkeypatch.setattr(storage, "_use_s3", lambda: True)
    monkeypatch.setattr(storage, "_s3_client", lambda: fake)

    storage.save_bytes("visits/a.txt", b"hello")
    assert fake.created is True
    assert fake.puts == [("bizflow", "visits/a.txt", b"hello")]

    with storage.materialized_object("visits/a.txt") as path:
        assert path.read_bytes() == b"downloaded"
    assert not path.exists()

    storage.delete_object("visits/a.txt")
    assert fake.deleted == [("bizflow", "visits/a.txt")]
    assert storage.check_storage() is True
