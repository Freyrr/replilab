"""Un invio lento non è un invio fallito: dirlo spingerebbe a ripeterlo."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import suppress

import pytest

from app.services.browser.capture import Interaction
from app.services.crawler.crawl4ai_adapter import Crawl4AIAdapter, CrawlError
from app.services.crawler.policy import CrawlPolicy
from app.services.crawler.resolver import OriginResolver
from tests.spa import ORIGIN, PORT

pytestmark = pytest.mark.browser
FORM = '<h1>Ordine</h1><form method="post" action="/orders"><button>Crea</button></form>'
CREATE = Interaction(kind="submit", selector="button", form_selector="form", allow_writes=True)


class Slow:
    def __init__(self) -> None:
        self.delay = 0.0
        self.script_delay = 0.0
        self.orders = 0

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        with suppress(ConnectionError, asyncio.IncompleteReadError):
            request = (await reader.readuntil(b"\r\n\r\n")).decode()
            body = FORM
            if request.startswith("GET /lento.js"):
                await asyncio.sleep(self.script_delay)
            if request.startswith("POST"):
                self.orders += 1
                body = "<h1>Ordine creato</h1>"
                if self.script_delay:
                    body = '<script src="/lento.js"></script>' + body
                await asyncio.sleep(self.delay)
            content = f'<html lang="it"><link rel="icon" href="data:,">{body}</html>'.encode()
            writer.write(
                b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\n"
                + f"Content-Length: {len(content)}\r\n\r\n".encode()
                + content
            )
            await writer.drain()
        writer.close()


@pytest.fixture
async def slow() -> AsyncIterator[Slow]:
    application = Slow()
    server = await asyncio.start_server(application.handle, "127.0.0.1", PORT)
    yield application
    server.close()


def adapter(**options: int) -> Crawl4AIAdapter:
    return Crawl4AIAdapter(CrawlPolicy([ORIGIN]), OriginResolver([ORIGIN]), **options)


async def test_slow_answer_is_waited_for(slow: Slow) -> None:
    slow.delay = 6
    async with adapter().session() as session:
        visit = await session.visit(ORIGIN, CREATE)
    assert (visit.page.heading, slow.orders) == ("Ordine creato", 1)


async def test_unknown_outcome_is_declared(slow: Slow) -> None:
    slow.delay = 9
    async with adapter(page_timeout_ms=3_000).session() as session:
        with pytest.raises(CrawlError, match="esito non è noto"):
            await session.visit(ORIGIN, CREATE)
    assert slow.orders == 1


async def test_slow_page_after_the_answer_is_not_an_unknown_outcome(slow: Slow) -> None:
    slow.script_delay = 5  # nel frattempo la pagina non ha ancora contenuto
    async with adapter(page_timeout_ms=3_000).session() as session:
        visit = await session.visit(ORIGIN, CREATE)
    assert (visit.page.heading, visit.status_code, slow.orders) == ("Ordine creato", 200, 1)


async def test_nothing_was_sent_is_not_an_unknown_outcome(slow: Slow) -> None:
    async with adapter(page_timeout_ms=3_000).session() as session:
        with pytest.raises(CrawlError) as error:
            await session.visit(ORIGIN, CREATE.model_copy(update={"selector": "#assente"}))
    assert "esito" not in str(error.value)
    assert slow.orders == 0
