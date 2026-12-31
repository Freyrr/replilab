# ADR-016: services related to the application

**English** · [Italiano](../it/ADR/016-related-origins.md)

**Status:** accepted (2026-12-27)

**Context:** many applications load scripts from a CDN or use APIs at another address.
These were blocked without notice and the page came out empty.

**Decision:** a target can have the role `resource`. The application's pages can load
its contents, but Replilab does not navigate it or start discoveries on it. The user
authorises it with its own declaration; the same network checks as in ADR-008 apply.
Every other origin stays blocked and appears among the gaps of the run (ten at most).

- Writes to a related service follow the same rules: blocked, except for login and
  approved actions.
- Submissions to unauthorised origins, such as analytics, always stay blocked and do
  not cause a button to be classified as a write action.
- Paths of related services include the origin; the OpenAPI contract states their
  server. The comparison with the reconstruction ignores the origin.

**Consequences:** a related service cannot be navigated. Login through another address
(SSO) has a separate role: see ADR-018.
