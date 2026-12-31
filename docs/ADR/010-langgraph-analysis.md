# ADR-010: LangGraph for the analysis only

**English** · [Italiano](../it/ADR/010-langgraph-analysis.md)

**Status:** accepted (2026-12-27)

**Decision:** discovery is a queue on PostgreSQL managed by the worker. LangGraph
coordinates the analysers (functional, API, semantic, processes), the synthesis and the
saving, with checkpoints in the `langgraph` schema.

**Reason:** the queue lets discovery be suspended page by page without serialising a
browser. The graph lets an interrupted analysis resume without repeating the nodes
already completed.

**Role of the language model:** the analysers are deterministic. The model, if
configured, only suggests names and descriptions in a separate field (`suggestion`),
applied only by a person. It has a maximum total time; an error or a delay does not stop
the analysis.
