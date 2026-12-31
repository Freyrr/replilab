"""Quali risposte diventano chiamate API, e che cosa se ne conserva."""

import asyncio
import json
from types import SimpleNamespace
from typing import Any, cast

import pytest
from playwright.async_api import Response

from app.services.browser.network import NetworkRecorder, Observation
from app.services.crawler.policy import CrawlPolicy

_POLICY = SimpleNamespace(
    allows_resource=lambda method, url: True,
    is_login_site=lambda url: False,
    is_declared_read=lambda method, url: False,
)


def observed(content_type: str, body: Any = None) -> list[Observation]:
    headers = {"content-type": content_type}

    async def all_headers() -> dict[str, str]:
        return {}

    async def content() -> bytes:
        return json.dumps(body).encode()

    request = SimpleNamespace(
        method="GET",
        url="https://example.test/data",
        resource_type="xhr",
        headers={},
        post_data=None,
        all_headers=all_headers,
    )
    response = SimpleNamespace(request=request, headers=headers, status=200, body=content)

    async def record() -> list[Observation]:
        recorder = NetworkRecorder(cast(CrawlPolicy, _POLICY))
        recorder.on_response(cast(Response, response))
        return await recorder.collect()

    return asyncio.run(record())


@pytest.mark.parametrize(
    "content_type", ["application/javascript; charset=utf-8", "text/css", "image/svg+xml"]
)
def test_parts_of_the_interface_are_not_data(content_type: str) -> None:
    assert observed(content_type) == []


def test_personal_data_never_leaves_the_recorder() -> None:
    (item,) = observed("application/json", {"users": {"a.b@c.test": {"zone": "Rome"}}})
    assert "c.test" not in item.model_dump_json()
    assert len(observed("text/html")) == 1
