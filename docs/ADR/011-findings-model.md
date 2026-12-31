# ADR-011: one table for all results

**English** · [Italiano](../it/ADR/011-findings-model.md)

**Status:** accepted (2026-12-27)

**Decision:** features, rules, APIs, entities, processes, roles and permissions live in
the `findings` table, with JSON attributes validated by a Pydantic schema specific to
each type. Relations live in `relations`.

**Rules:**
- without evidence, a result is always a hypothesis;
- a new analysis updates the results but does not undo human decisions;
- every review states the version it read: if that is outdated, the review is refused;
- a permission that was not seen is "not seen", not "denied".

**Reason:** review, evidence and history work the same way for all types.
