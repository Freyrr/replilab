# ADR-014: isolation of browser channels

**English** · [Italiano](../it/ADR/014-browser-channel-isolation.md)

**Status:** accepted (2026-12-27)

**Context:** the write block checked the HTTP requests seen by Playwright. A test showed
that WebSocket and SharedWorker bypassed it.

**Decision:** in every window and frame, before the page's scripts, `WebSocket`,
`WebTransport`, `WebRTC`, `Worker` and `SharedWorker` are replaced by versions that
behave like a failed connection. Registration of service workers is refused. This also
applies during approved actions.

**Update (2026-12-28):** Socket.IO's HTTP fallback is also blocked entirely, reads
included. With only its writes blocked, on Juice Shop the channel kept reconnecting and
the pending reads took up all the browser's connections: the login never started.

**Update (2026-12-28, page closing):** a test showed that a message sent on closing
(`pagehide` with `sendBeacon`) reached the server, once per visit, because the routes
were already gone. `sendBeacon` and `keepalive` become normal requests, subject to the
filter, and the page is emptied before the browser closes.

**Update (2026-12-29, landing page):** on Odoo, after login, the landing page sent
writes of its own, which were allowed together with the login's. The approval now lasts
until the server responds: after that only navigations pass, because a login site may
send the user back with a form. Single-page applications have no new page: there, writes
stay allowed until the submission ends (`test_declared_reads.py`).

**Consequences:** sites that load data in real time or through workers come out
incomplete; the run reports it among the gaps. A `GET` that changes data on the server
remains possible: no check in the browser can recognise it.

**Verification:** `test_overlays.py` for Socket.IO and closing;
`test_write_channels.py`, with a hostile server and a check proving that every channel
works without protection. WebTransport and WebRTC are blocked but not covered by a test
server.
