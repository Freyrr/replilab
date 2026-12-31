# ADR-012: ontologia con rdflib e SHACL, senza Owlready2

[English](../../ADR/012-ontology-rdflib.md) · **Italiano**

**Stato:** accettato (2026-12-27)

**Decisione:** OWL e RDF sono generati con `rdflib` dal modello canonico e
validati con `pyshacl`. Owlready2 non è usato.

**Motivo:** serve esportare e validare, non ragionare. I reasoner di Owlready2
richiedono Java. PostgreSQL resta l'unica fonte: l'ontologia si rigenera.
