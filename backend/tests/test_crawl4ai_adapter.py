"""Crawl4AI e Chromium reali contro l'app demo."""

import json
import os
import socket
import urllib.request

import pytest

from app.services.crawler.crawl4ai_adapter import Crawl4AIAdapter, CrawlError
from app.services.crawler.policy import CrawlPolicy, PolicyViolation
from app.services.crawler.resolver import OriginResolver

pytestmark = pytest.mark.browser

DEMO = os.environ.get("REPLILAB_DEMO_URL", "http://lab-adapter:8000")


def hits(path: str) -> list[dict[str, str]]:
    """Richieste arrivate davvero al server demo per un percorso."""
    with urllib.request.urlopen(f"{DEMO}/__test/hits", timeout=5) as response:  # noqa: S310
        return [hit for hit in json.load(response) if hit["path"] == path]


@pytest.fixture
def adapter() -> Crawl4AIAdapter:
    return Crawl4AIAdapter(CrawlPolicy([DEMO]), OriginResolver([DEMO]))


async def test_acquires_page_and_links(adapter: Crawl4AIAdapter) -> None:
    page = await adapter.fetch(f"{DEMO}/")
    assert page.status_code == 200
    assert page.page.title == "Demo Shop"
    assert f"{DEMO}/about" in page.links
    assert page.blocked_requests == []


async def test_target_outside_allowlist_is_rejected(adapter: Crawl4AIAdapter) -> None:
    with pytest.raises(PolicyViolation):
        await adapter.fetch("http://decoy:8000/")


async def test_redirect_never_reaches_unauthorized_host(adapter: Crawl4AIAdapter) -> None:
    before = len(hits("/traps/redirect-out"))
    with pytest.raises((CrawlError, PolicyViolation)):
        await adapter.fetch(f"{DEMO}/traps/redirect-out")
    assert len(hits("/traps/redirect-out")) > before
    assert hits("/decoy/redirected") == []


async def test_external_assets_and_writes_are_blocked(adapter: Crawl4AIAdapter) -> None:
    page = await adapter.fetch(f"{DEMO}/traps/side-effects")
    blocked = {(request.method, request.url) for request in page.blocked_requests}
    assert ("GET", "http://decoy:8000/decoy/asset.png") in blocked
    assert ("POST", f"{DEMO}/traps/write") in blocked
    assert hits("/decoy/asset.png") == []
    assert hits("/traps/write") == []


async def test_decoy_is_reachable_without_the_policy() -> None:
    """Prova che i test precedenti passano per il blocco, non per un host inesistente."""
    origins = [DEMO, "http://decoy:8000"]
    unrestricted = Crawl4AIAdapter(CrawlPolicy(origins), OriginResolver(origins))
    page = await unrestricted.fetch("http://decoy:8000/about")
    assert page.status_code == 200


async def test_private_network_needs_an_explicit_exception() -> None:
    before = len(hits("/about"))
    with pytest.raises(PolicyViolation, match="rete privata"):
        await Crawl4AIAdapter(CrawlPolicy([DEMO]), OriginResolver()).fetch(f"{DEMO}/about")
    assert len(hits("/about")) == before


async def test_browser_uses_the_verified_address() -> None:
    """Il nome non esiste nel DNS: la pagina si apre solo se Chromium usa l'IP verificato."""
    origin = "http://pinned.test:8000"
    resolver = OriginResolver([origin], lookup=lambda *_: [socket.gethostbyname("demo")])
    page = await Crawl4AIAdapter(CrawlPolicy([origin]), resolver).fetch(f"{origin}/about")
    assert page.status_code == 200


async def test_redirect_to_another_port_is_not_resolved(adapter: Crawl4AIAdapter) -> None:
    with pytest.raises(CrawlError, match="ERR_NAME_NOT_RESOLVED"):
        await adapter.fetch(f"{DEMO}/traps/redirect-port")
