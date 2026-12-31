# ADR-017: expiry of collected data

**English** · [Italiano](../it/ADR/017-data-retention.md)

**Status:** accepted (2026-12-28)

**Context:** screenshots, DOM and API responses may contain confidential data of the
analysed application. The specification (section 14) asks for configurable retention;
until now the only option was to delete the whole project.

**Decision:** every project can have a duration in days, from 1 to 3650. Without a
duration, which is the initial value, nothing is deleted. The worker checks at startup
and then every hour, only between one discovery and the next.

- Discoveries inactive for longer than the duration expire, with their pages, actions,
  evidence, comparisons, saved sessions and intermediate analysis results. This includes
  paused or waiting ones; never those queued or running.
- A Blueprint contains the evidence of all previous discoveries: it expires with the
  first of these, even if it is recent. It can be exported before or recreated after.
- Files are deleted only if no other evidence uses them, and before the rows: if the
  operation is interrupted, the next check tries again.
- The model is recomputed from the remaining discoveries. Elements confirmed or rejected
  by a person stay, without the deleted evidence and marked for review.

**Consequences:** deletion cannot be undone, so the interface asks for confirmation.
Names, descriptions and attributes of confirmed elements, and the review log, stay until
the project is deleted. Exported copies and database backups are not covered.

**Verification:** `test_retention.py`.
