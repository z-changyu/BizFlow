import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes import attachments as attachments_route
from app.core.config import settings
from app.models import AuditLog, Team
from app.services.attachments import parse_attachment_record
from tests.helpers import auth_headers, create_user, login, seed_role


@pytest.fixture(autouse=True)
def temp_storage(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "object_storage_root", str(tmp_path))
    return tmp_path


@pytest.fixture(autouse=True)
def no_enqueue(monkeypatch):
    async def fake_enqueue(attachment_id):
        return True

    monkeypatch.setattr(attachments_route, "enqueue_parse", fake_enqueue)


async def setup_visit(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
):
    await seed_role(db_session, "sales")
    sales = await create_user(
        db_session, email="sales@test.dev", role_code="sales", team_id=org["east"].id
    )
    headers = auth_headers(await login(client, sales.email))
    customer = await client.post(
        "/api/customers", json={"name": "客户"}, headers=headers
    )
    visit = await client.post(
        "/api/visits",
        json={
            "customer_id": customer.json()["id"],
            "visit_at": "2026-12-05T10:00:00+08:00",
        },
        headers=headers,
    )
    return sales, headers, customer.json()["id"], visit.json()["id"]


async def test_upload_parse_and_report(
    client: AsyncClient,
    db_session: AsyncSession,
    org: dict[str, Team],
    temp_storage,
) -> None:
    sales, headers, _customer_id, visit_id = await setup_visit(
        client, db_session, org
    )
    content = "客户预算约 80 万\n明年上半年启动".encode()

    upload = await client.post(
        f"/api/visits/{visit_id}/attachments",
        files={"file": ("notes.txt", content, "text/plain")},
        headers=headers,
    )

    assert upload.status_code == 201
    body = upload.json()
    assert body["parse_status"] == "pending"
    assert body["file_size"] == len(content)
    attachment_id = body["id"]
    assert len(list(temp_storage.rglob("*.txt"))) == 1

    listed = await client.get(f"/api/visits/{visit_id}/attachments")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [attachment_id]

    parsed = await parse_attachment_record(db_session, uuid.UUID(attachment_id))
    assert parsed is not None
    assert parsed.parse_status == "succeeded"

    detail = await client.get(f"/api/attachments/{attachment_id}")
    assert detail.status_code == 200
    assert detail.json()["parse_status"] == "succeeded"
    assert detail.json()["parser_type"] == "text"

    report = await client.get(f"/api/attachments/{attachment_id}/parse-report")
    assert report.status_code == 200
    payload = report.json()
    assert payload["page_count"] == 1
    assert payload["block_count"] == 0
    assert payload["report"]["coverage"] == 1.0


async def test_download_attachment_returns_bytes_and_audits(
    client: AsyncClient,
    db_session: AsyncSession,
    org: dict[str, Team],
    temp_storage,
) -> None:
    _, headers, _, visit_id = await setup_visit(client, db_session, org)
    upload = await client.post(
        f"/api/visits/{visit_id}/attachments",
        files={"file": ("notes.txt", b"hello download", "text/plain")},
        headers=headers,
    )
    attachment_id = upload.json()["id"]

    downloaded = await client.get(
        f"/api/attachments/{attachment_id}/download", headers=headers
    )
    assert downloaded.status_code == 200
    assert downloaded.content == b"hello download"
    assert "attachment" in downloaded.headers["content-disposition"]

    audit = await db_session.scalar(
        select(AuditLog).where(
            AuditLog.action == "attachment.download",
            AuditLog.entity_id == uuid.UUID(attachment_id),
        )
    )
    assert audit is not None
    assert audit.after_snapshot["filename"] == "notes.txt"


async def test_upload_rejects_unsupported_type(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    _sales, headers, _customer_id, visit_id = await setup_visit(
        client, db_session, org
    )

    response = await client.post(
        f"/api/visits/{visit_id}/attachments",
        files={"file": ("bad.exe", b"binary", "application/octet-stream")},
        headers=headers,
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_failed"


async def test_upload_rejects_oversized_file(
    client: AsyncClient,
    db_session: AsyncSession,
    org: dict[str, Team],
    monkeypatch,
) -> None:
    _sales, headers, _customer_id, visit_id = await setup_visit(
        client, db_session, org
    )
    monkeypatch.setattr(settings, "upload_max_bytes", 4)

    response = await client.post(
        f"/api/visits/{visit_id}/attachments",
        files={"file": ("notes.txt", b"12345", "text/plain")},
        headers=headers,
    )

    assert response.status_code == 422


async def test_upload_rejects_too_many_files(
    client: AsyncClient,
    db_session: AsyncSession,
    org: dict[str, Team],
    temp_storage,
) -> None:
    _, headers, _, visit_id = await setup_visit(client, db_session, org)
    for index in range(settings.upload_max_files_per_visit):
        response = await client.post(
            f"/api/visits/{visit_id}/attachments",
            files={
                "file": (
                    f"note-{index}.txt",
                    b"hello",
                    "text/plain",
                )
            },
            headers=headers,
        )
        assert response.status_code == 201

    extra = await client.post(
        f"/api/visits/{visit_id}/attachments",
        files={"file": ("extra.txt", b"hello", "text/plain")},
        headers=headers,
    )
    assert extra.status_code == 422


async def test_upload_hides_other_team(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    _sales, _headers, _customer_id, visit_id = await setup_visit(
        client, db_session, org
    )
    other = await create_user(
        db_session, email="other@test.dev", role_code="sales", team_id=org["north"].id
    )
    other_headers = auth_headers(await login(client, other.email))

    response = await client.post(
        f"/api/visits/{visit_id}/attachments",
        files={"file": ("notes.txt", b"hello", "text/plain")},
        headers=other_headers,
    )

    assert response.status_code == 404


async def test_reparse_resets_status(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    _sales, headers, _customer_id, visit_id = await setup_visit(
        client, db_session, org
    )
    upload = await client.post(
        f"/api/visits/{visit_id}/attachments",
        files={"file": ("notes.txt", b"reparse content", "text/plain")},
        headers=headers,
    )
    attachment_id = upload.json()["id"]
    await parse_attachment_record(db_session, uuid.UUID(attachment_id))

    reparse = await client.post(
        f"/api/attachments/{attachment_id}/reparse", headers=headers
    )

    assert reparse.status_code == 200
    assert reparse.json()["parse_status"] == "pending"
    assert reparse.json()["parse_report"] is None

    parsed = await parse_attachment_record(db_session, uuid.UUID(attachment_id))
    assert parsed is not None
    assert parsed.parse_status == "succeeded"


async def test_attachment_detail_hides_other_team(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    _sales, headers, _customer_id, visit_id = await setup_visit(
        client, db_session, org
    )
    upload = await client.post(
        f"/api/visits/{visit_id}/attachments",
        files={"file": ("notes.txt", b"hello", "text/plain")},
        headers=headers,
    )
    attachment_id = upload.json()["id"]

    other = await create_user(
        db_session, email="other@test.dev", role_code="sales", team_id=org["north"].id
    )
    await login(client, other.email)
    response = await client.get(f"/api/attachments/{attachment_id}")

    assert response.status_code == 404
