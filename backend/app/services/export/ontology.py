"""RDF, OWL e SHACL. Il vocabolario `wre:` è interno a Replilab, non uno standard."""

from uuid import UUID

from pyshacl import validate
from rdflib import OWL, PROV, RDF, RDFS, SH, XSD, BNode, Graph, Literal, Namespace, URIRef
from rdflib.collection import Collection
from rdflib.term import Node

from app.core.i18n import language, tr
from app.services.export.diagrams import identifier
from app.services.export.model import Model

WRE = Namespace("urn:replilab:vocabulary#")
_RANGES = {
    "string": XSD.string,
    "integer": XSD.integer,
    "number": XSD.decimal,
    "boolean": XSD.boolean,
}
STATUSES = ("observed", "inferred", "hypothesis", "verified")


class Ontology:
    def __init__(self, project_id: UUID, model: Model) -> None:
        self._model = model
        self._domain = Namespace(f"urn:replilab:project:{project_id}:domain#")
        self._data = Namespace(f"urn:replilab:project:{project_id}:")
        self.domain = self._graph()
        self.application = self._graph()
        self.shapes = self._graph()
        self._build_domain()
        self._build_application()
        self._build_shapes()

    def _graph(self) -> Graph:
        graph = Graph()
        for prefix, namespace in (("wre", WRE), ("domain", self._domain), ("prov", PROV)):
            graph.bind(prefix, namespace)
        return graph

    def _class(self, name: str) -> URIRef:
        return self._domain[identifier(name)]

    def _property(self, entity: str, name: str) -> URIRef:
        return self._domain[f"{identifier(entity)}.{identifier(name)}"]

    def _evidence(self, graph: Graph, node: URIRef, items: list[UUID]) -> None:
        for item in items:
            evidence = self._data[f"evidence:{item}"]
            graph.add((node, PROV.wasDerivedFrom, evidence))
            graph.add((evidence, RDF.type, PROV.Entity))

    def _build_domain(self) -> None:
        graph = self.domain
        ontology = URIRef(str(self._domain).rstrip("#"))
        graph.add((ontology, RDF.type, OWL.Ontology))
        graph.add(
            (
                ontology,
                RDFS.comment,
                Literal(
                    tr("Modello concettuale proposto da osservazioni, non uno schema di database."),
                    lang=language.get(),
                ),
            )
        )
        for finding, entity in self._model.entities():
            node = self._class(finding.name)
            graph.add((node, RDF.type, OWL.Class))
            graph.add((node, RDFS.label, Literal(finding.name)))
            graph.add((node, WRE.status, Literal(finding.status)))
            self._evidence(graph, node, finding.evidence)
            for attribute in entity.attributes:
                prop = self._property(finding.name, attribute.name)
                graph.add((prop, RDF.type, OWL.DatatypeProperty))
                graph.add((prop, RDFS.label, Literal(attribute.name)))
                graph.add((prop, RDFS.domain, node))
                graph.add((prop, WRE.status, Literal(attribute.status)))
                kinds = [kind for kind in attribute.types if kind != "null"]
                if len(kinds) == 1 and kinds[0] in _RANGES:
                    graph.add((prop, RDFS.range, _RANGES[kinds[0]]))
        for relation in self._model.related("ENTITY_RELATES_TO_ENTITY"):
            source = self._model.get(relation.source_id).name
            target = self._model.get(relation.target_id).name
            prop = self._property(source, f"has{target}")
            graph.add((prop, RDF.type, OWL.ObjectProperty))
            graph.add((prop, RDFS.label, Literal(f"{source} → {target}")))
            graph.add((prop, RDFS.domain, self._class(source)))
            graph.add((prop, RDFS.range, self._class(target)))
            graph.add((prop, WRE.status, Literal(relation.status)))
            graph.add(
                (prop, RDFS.comment, Literal(relation.attributes["reason"], lang=language.get()))
            )
            self._evidence(graph, prop, relation.evidence)

    def _build_application(self) -> None:
        graph = self.application
        for finding in self._model.findings:
            node = self._data[f"finding:{finding.id}"]
            kind = WRE["".join(part.title() for part in finding.kind.split("_"))]
            graph.add((kind, RDFS.subClassOf, WRE.Finding))
            graph.add((node, RDF.type, kind))
            graph.add((node, RDF.type, WRE.Finding))
            graph.add((node, RDFS.label, Literal(finding.name)))
            graph.add((node, WRE.key, Literal(finding.key)))
            graph.add((node, WRE.status, Literal(finding.status)))
            self._evidence(graph, node, finding.evidence)
            if finding.kind == "entity":
                graph.add((node, WRE.describesClass, self._class(finding.name)))
        for relation in self._model.relations:
            # Reificata, per portare con sé stato ed evidenze.
            node = self._data[f"relation:{relation.id}"]
            source = self._data[f"finding:{relation.source_id}"]
            target = self._data[f"finding:{relation.target_id}"]
            graph.add((source, WRE[relation.type], target))
            graph.add((node, RDF.type, RDF.Statement))
            graph.add((node, RDF.subject, source))
            graph.add((node, RDF.predicate, WRE[relation.type]))
            graph.add((node, RDF.object, target))
            graph.add((node, WRE.status, Literal(relation.status)))
            self._evidence(graph, node, relation.evidence)

    def _property_shape(self, shape: URIRef, path: URIRef) -> BNode:
        node = BNode()
        self.shapes.add((shape, SH.property, node))
        self.shapes.add((node, SH.path, path))
        return node

    def _build_shapes(self) -> None:
        graph = self.shapes
        for target, name in ((WRE.Finding, "FindingShape"), (RDF.Statement, "RelationShape")):
            shape = WRE[name]
            graph.add((shape, RDF.type, SH.NodeShape))
            graph.add((shape, SH.targetClass, target))
            status = self._property_shape(shape, WRE.status)
            graph.add((status, SH.minCount, Literal(1)))
            graph.add((status, SH.maxCount, Literal(1)))
            allowed: list[Node] = [Literal(value) for value in STATUSES]
            graph.add((status, SH["in"], Collection(graph, BNode(), allowed).uri))
            # Evidence-first: senza prove si può essere solo un'ipotesi.
            proven, guess = BNode(), BNode()
            graph.add((proven, SH.path, PROV.wasDerivedFrom))
            graph.add((proven, SH.minCount, Literal(1)))
            graph.add((guess, SH.path, WRE.status))
            graph.add((guess, SH.hasValue, Literal("hypothesis")))
            graph.add((shape, SH["or"], Collection(graph, BNode(), [proven, guess]).uri))
        for finding, entity in self._model.entities():
            shape = self._domain[f"{identifier(finding.name)}Shape"]
            graph.add((shape, RDF.type, SH.NodeShape))
            graph.add((shape, SH.targetClass, self._class(finding.name)))
            for attribute in entity.attributes:
                prop = self._property_shape(shape, self._property(finding.name, attribute.name))
                graph.add((prop, SH.maxCount, Literal(1)))
                if attribute.required:
                    graph.add((prop, SH.minCount, Literal(1)))
                if len(attribute.types) == 1 and attribute.types[0] in _RANGES:
                    graph.add((prop, SH.datatype, _RANGES[attribute.types[0]]))

    def violations(self) -> str | None:
        """None se i dati rispettano i vincoli, altrimenti il rapporto SHACL."""
        conforms, _, report = validate(
            self.application + self.domain, shacl_graph=self.shapes, advanced=False
        )
        return None if conforms else str(report)
