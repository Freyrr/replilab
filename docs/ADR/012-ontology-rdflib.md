# ADR-012: ontology with rdflib and SHACL, without Owlready2

**English** · [Italiano](../it/ADR/012-ontology-rdflib.md)

**Status:** accepted (2026-12-27)

**Decision:** OWL and RDF are generated with `rdflib` from the canonical model and
validated with `pyshacl`. Owlready2 is not used.

**Reason:** the need is to export and validate, not to reason. Owlready2's reasoners
require Java. PostgreSQL remains the only source: the ontology is regenerated.
