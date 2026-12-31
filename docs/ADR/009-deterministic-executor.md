# ADR-009: deterministic Playwright executor instead of Browser Use

**English** · [Italiano](../it/ADR/009-deterministic-executor.md)

**Status:** accepted (2026-12-27)

**Context:** the specification proposes Browser Use for interactive exploration.
Version 1.0.12 pins exact versions of libraries already pinned in the project
(including Pydantic) and leaves the choice of clicks to a model.

**Decision:** interactions are run by Playwright code inside the Crawl4AI adapter. The
runner finds buttons and forms, runs on its own only those without effects and stops
every request other than `GET` and `HEAD`. Actions that write require the project
option and an approval valid for a single run.

**Consequences:** repeatable, verifiable behaviour, with no model costs. Exploration
does not pursue goals described in words: what it does not reach appears among the gaps
of the run. Browser Use can be reconsidered as a producer of *candidate* actions, never
as an executor.
