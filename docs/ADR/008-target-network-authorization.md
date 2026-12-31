# ADR-008: Network authorisation of targets

**English** · [Italiano](../it/ADR/008-target-network-authorization.md)

**Status:** accepted (2026-12-27)

**Decision:** a target is an exact origin (scheme, host and port) that the user declares
they may analyse, stating on what basis.

- On registration and before every navigation, the backend resolves the host and checks
  all its IPs: a single private, local or reserved address is enough for the origin to
  be refused.
- Chromium is pinned to the verified IP and to that port (`--host-resolver-rules`). No
  other name resolves, so redirects and DNS rebinding cannot leave the perimeter.
- Exceptions for test environments exist only in the configuration
  (`REPLILAB_PRIVATE_ORIGINS`), empty by default. Link-local addresses, including
  metadata endpoints, are never allowed.
- The API requires an administrator session, but it is still exposed on this computer
  only and refuses unknown `Host` headers as an additional defence.

**Consequences:** a site that uses several IPs is visited on just one, chosen
deterministically. Internationalised domains must be written in `xn--` form.
