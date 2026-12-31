# ADR-007: Crawl4AI from the Foundation phase

**English** · [Italiano](../it/ADR/007-crawl4ai-from-foundation.md)

**Status:** accepted (2026-12-26)

**Decision:** Crawl4AI is a dependency from Phase 0 and is used only through the
`app/services/crawler` adapter. It belongs to the `browser` dependency group, installed
in the image with Chromium and not in the API image.

**Adapter constraints:**
- explicitly authorised origins (scheme, host and port), none by default;
- Chromium resolves only authorised hosts: the block also covers redirects and
  secondary resources;
- `GET` and `HEAD` requests only; all others are aborted;
- no Crawl4AI cache, so evidence is always fresh;
- stealth and anti-bot features never enabled. Crawl4AI installs `patchright` and
  `playwright-stealth` as transitive dependencies, but they stay unused.

**Consequences:** Playwright and Crawl4AI coexist, so access rules must be kept in a
single place. Crawl4AI constrains the versions of some dependencies and makes the
browser image heavy.

**Update:** IP checks and protection from DNS rebinding are described in ADR-008.
