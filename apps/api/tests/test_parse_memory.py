"""Parse worker memory limit test."""

import resource

from worker import parse as parse_worker

from app.core.config import settings


def test_parse_memory_limit(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(settings, "parse_max_memory_mb", 512)
    monkeypatch.setattr(
        resource,
        "setrlimit",
        lambda kind, value: calls.append((kind, value)),
    )

    parse_worker._limit_memory()

    assert calls == [(resource.RLIMIT_AS, (512 * 1024 * 1024,) * 2)]
