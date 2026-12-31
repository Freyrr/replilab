# ADR-013: the comparison uses two discoveries

**English** · [Italiano](../it/ADR/013-comparison-by-discovery.md)

**Status:** accepted (2026-12-27)

**Decision:** the reconstruction is a target with purpose `reconstruction`. The
comparison takes two completed discoveries, source and reconstruction, and checks pages,
access, headings, forms, buttons, APIs, processes and appearance.

**Reason:** both applications are observed with the same tools and the same safety
rules, so the comparison is repeatable.

**Limits:** only what was observed, with the same role, is compared. Visual similarity
averages pixels: different data lowers the value. A positive result does not prove that
the two applications are equivalent.
