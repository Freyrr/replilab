# ADR-015: authentication with a local administrator

**English** · [Italiano](../it/ADR/015-local-admin-authentication.md)

**Status:** accepted (2026-12-28)

**Context:** the platform handles target credentials, write approvals and potentially
confidential evidence. It is meant for local use, but an endpoint without access control
would make even this mode too fragile.

**Decision:** there is a single local administrator. The name comes from
`REPLILAB_ADMIN_USERNAME` and the initial password from `REPLILAB_ADMIN_PASSWORD`, with
no default value: if the password is missing or too short, login is unavailable. The
password is stored only as a PBKDF2-HMAC-SHA256 hash. Changing it in the configuration
rotates the hash and revokes previous sessions. If the configuration is missing, too
short or uses another name, existing sessions are not accepted. The password is passed
only to the API service, not to the worker that processes untrusted content.

The browser receives an `HttpOnly`, `SameSite=strict` session cookie; the database keeps
only the SHA-256 digest of the token. Requests that change something also require a CSRF
token derived from the session and not stored in the database. Health routes stay public;
projects, discoveries, model, evidence, blueprints and comparisons require the session.

Five failed attempts per minute are allowed, counted in the memory of the single API
process. Whoever reaches the local port can therefore delay the administrator's access,
but not guess the password by brute force.

**Consequences:** there are no roles, multi-user management, invitations or password
recovery yet. The platform is still meant for a single computer and not for remote
exposure. The login does not try to bypass the target's MFA or CAPTCHA: this
authentication concerns Replilab only.

**Verification:** `test_auth.py` covers login, cookies, route protection, CSRF, logout,
password rotation and migration. The frontend tests cover denied access, login, logout
and use of the dashboard without reloading the page.
