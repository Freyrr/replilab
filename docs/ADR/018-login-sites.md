# ADR-018: login through another site and windows that cover the page

**English** · [Italiano](../it/ADR/018-login-sites.md)

**Status:** accepted (2026-12-28)

**Context:** many applications sign people in from another address (SSO); ADR-016 did
not allow it. Moreover, on the first real application no interaction succeeded: a
welcome window covered the buttons.

**Decision on login:** a target can have the role `login`. The browser can open it, but
Replilab does not explore it or start discoveries on it.

- Pages, screenshots and responses of the login site are not saved. Only its cookies
  remain, in the session state, which is already encrypted.
- The request to the person says which site the data goes to. The form must have the same
  destination; only the address parameters may change.
- Every attempt starts again from the application's page, because the login site's state
  and codes are valid only once. The return code is not saved.
- An unauthorised login address stays unreachable, and the discovery explains how to
  add it.

**Decision on windows:** if something covers the button to press, Replilab tries to
close it with "Close", "Refuse" or Esc, never with "Accept". "Ok" is used only if the
text does not mention consent. A window with fields to fill in stays open. Writes are
blocked in this phase too, and the action's evidence lists the closed windows. If that is
not enough, the action is reported as not run.

**Background writes:** a request the page was already making on its own, or the
Socket.IO channel, stays blocked but does not cause the button to be classified as an
action that writes.

**Consequences:** intermediate pages of the login site, such as account selection or
consent, are not handled. Neither is a button that opens the login in a separate window.

**Verification:** `test_login_site.py`, `test_overlays.py`.
