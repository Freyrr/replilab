# ADR-019: reads through POST declared by a person

**English** · [Italiano](../it/ADR/019-declared-post-reads.md)

**Status:** accepted (2026-12-29)

**Context:** some applications, including many business ones, read data with `POST`
requests. Replilab blocks every `POST`: on Odoo, after login, only the frame of the pages
was left.

**Decision:** blocking remains the rule. The `POST` requests made by scripts while a page
opens go into a list in the project. A person can declare one of them read-only, with a
confirmation, and from then on it passes.

- It applies to the exact address (origin and path), without parameters: with
  parameters the same path might do something else, so it cannot be declared.
- It applies only to `fetch` and `XMLHttpRequest`. Navigations, form submissions and
  real-time channels stay blocked.
- What starts from a button is not listed (rows of a list are the exception, ADR-020),
  nor is a request to a login site or an unauthorised origin.
- The list can only be chosen from, not typed into, and holds at most 200 entries.
- Every approval and revocation is recorded with date and author. A revocation takes
  effect from the next page, even with a discovery under way.
- In the model, the endpoint is marked as declared read-only by a person: it is a
  declaration, not an observation.

**Accepted risks:** Replilab cannot verify that a request only reads. If a declaration is
wrong, the write happens every time the page opens: use it on test environments. A server
can also answer with a 307 or 308 redirect, which the browser follows by repeating the
`POST` elsewhere within the authorised sites: Playwright's routes do not intercept it.

**Limits:** it does not solve GraphQL, where reads and writes often share the same
address. An approval can bring up new requests: several discoveries are needed.

**Verification:** `test_declared_reads.py`, `test_policy.py`, `read-requests.test.tsx`.
