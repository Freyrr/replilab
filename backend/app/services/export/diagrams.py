"""Diagrammi testuali: ER e stati in Mermaid, processi in BPMN 2.0."""

import re
from collections import defaultdict
from xml.sax.saxutils import quoteattr

from app.core.i18n import tr
from app.schemas.findings import WorkflowAttributes
from app.services.export.model import Model

_BPMN = "http://www.omg.org/spec/BPMN/20100524/MODEL"
_DI = "http://www.omg.org/spec/BPMN/20100524/DI"
_DC = "http://www.omg.org/spec/DD/20100524/DC"
_DD = "http://www.omg.org/spec/DD/20100524/DI"


def identifier(text: str) -> str:
    cleaned = re.sub(r"\W+", "_", text, flags=re.ASCII).strip("_") or "x"
    return f"_{cleaned}" if cleaned[0].isdigit() else cleaned


def _label(text: str) -> str:
    return text.replace('"', "'").replace("\n", " ")


# Un modello di gestionale dichiara anche centinaia di campi: il disegno sarebbe illeggibile.
_MAX_ATTRIBUTES = 30


def er_diagram(model: Model) -> str:
    lines = ["erDiagram"]
    for finding, entity in model.entities():
        lines.append(f"  {identifier(finding.name)} {{")
        shown = entity.attributes
        if len(shown) > _MAX_ATTRIBUTES:
            shown = [a for a in shown if a.identifier or a.status == "observed"]
            shown = shown[:_MAX_ATTRIBUTES]
        for attribute in shown:
            kind = "_or_".join(attribute.types) or "unknown"
            key = " PK" if attribute.identifier else ""
            lines.append(f'    {kind} {identifier(attribute.name)}{key} "{attribute.status}"')
        lines.append("  }")
    for relation in model.related("ENTITY_RELATES_TO_ENTITY"):
        source = identifier(model.get(relation.source_id).name)
        target = identifier(model.get(relation.target_id).name)
        note = _label(
            tr(f"{relation.attributes['field']} ({relation.status}, cardinalità da verificare)")
        )
        many = relation.attributes.get("target_cardinality") == "many"
        lines.append(f'  {target} {"}o" if many else "||"}--o{{ {source} : "{note}"')
    return "\n".join(lines) + "\n"


def state_diagram(workflow: WorkflowAttributes) -> str:
    lines = ["stateDiagram-v2"]
    lines += [f"  {identifier(s.name)}: {_label(s.name)} ({s.status})" for s in workflow.states]
    for transition in workflow.transitions:
        source = identifier(transition.source) if transition.source else "[*]"
        trigger = _label(transition.trigger).replace(":", " ")
        lines.append(
            f"  {source} --> {identifier(transition.target)}: {trigger} ({transition.status})"
        )
    return "\n".join(lines) + "\n"


def _levels(workflow: WorkflowAttributes) -> dict[str, int]:
    """Colonna di ogni stato: il percorso più lungo dall'inizio, ignorando i ritorni."""
    names = [state.name for state in workflow.states]
    incoming = {t.target for t in workflow.transitions if t.source}
    created = [t.target for t in workflow.transitions if t.source is None]
    levels = dict.fromkeys(names, 0)

    def visit(name: str, path: tuple[str, ...]) -> None:
        for transition in workflow.transitions:
            target = transition.target
            if transition.source != name or target in path or levels[target] > levels[name]:
                continue
            levels[target] = levels[name] + 1
            visit(target, (*path, target))

    for start in created or [name for name in names if name not in incoming] or names[:1]:
        visit(start, (start,))
    return levels


def _overlaps(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> bool:
    return (
        a[0] < b[0] + b[2] + 10
        and b[0] < a[0] + a[2] + 10
        and a[1] < b[1] + b[3] + 10
        and b[1] < a[1] + a[3] + 10
    )


def bpmn_process(name: str, workflow: WorkflowAttributes) -> str:
    """Ogni stato è un gateway, ogni transizione un'attività dell'utente."""
    levels = _levels(workflow)
    rows: dict[int, int] = defaultdict(int)
    shapes: dict[str, tuple[int, int, int, int]] = {}
    nodes: list[str] = []
    flows: list[tuple[str, str, str]] = []
    outgoing = {t.source for t in workflow.transitions}
    created = {t.target for t in workflow.transitions if t.source is None}
    ids = {state.name: f"state_{i}" for i, state in enumerate(workflow.states)}

    for state in workflow.states:
        column = levels[state.name]
        # Colonne sfalsate: una linea che salta una colonna non ne attraversa i nodi.
        y = 80 + (rows[column] + column % 2) * 140
        rows[column] += 1
        key, x = ids[state.name], 160 + column * 340
        label = quoteattr(f"{state.name} ({state.status})")
        if state.name in outgoing:
            nodes.append(f'<exclusiveGateway id="{key}" name={label} />')
            shapes[key] = (x, y, 50, 50)
        else:
            nodes.append(f'<endEvent id="{key}" name={label} />')
            shapes[key] = (x, y + 7, 36, 36)
        if column == 0 and state.name not in created:
            start = f"start_{key}"
            nodes.append(f'<startEvent id="{start}" />')
            shapes[start] = (60, y + 7, 36, 36)
            flows.append((start, key, ""))
    for index, transition in enumerate(workflow.transitions):
        key, target = f"task_{index}", ids[transition.target]
        label = quoteattr(f"{transition.trigger} ({transition.status})")
        nodes.append(f'<userTask id="{key}" name={label} />')
        target_x, target_y = shapes[target][:2]
        source = ids[transition.source] if transition.source else f"start_{key}"
        if transition.source is None:
            nodes.append(f'<startEvent id="{source}" />')
            shapes[source] = (-240, target_y, 36, 36)
        base = shapes[source]
        x = base[0] + 100 if base[0] < target_x else target_x - 170
        box = (x, base[1] - 10, 110, 70)
        while any(_overlaps(box, other) for other in shapes.values()):
            box = (x, box[1] + 90, 110, 70)
        shapes[key] = box
        flows += [(source, key, ""), (key, target, "")]

    flow_xml, edge_xml = [], []
    for index, (source, target, _) in enumerate(flows):
        flow_xml.append(
            f'<sequenceFlow id="flow_{index}" sourceRef="{source}" targetRef="{target}" />'
        )
        sx, sy, sw, sh = shapes[source]
        tx, ty, _, th = shapes[target]
        edge_xml.append(
            f'<bpmndi:BPMNEdge id="edge_{index}" bpmnElement="flow_{index}">'
            f'<di:waypoint x="{sx + sw}" y="{sy + sh // 2}" />'
            f'<di:waypoint x="{tx}" y="{ty + th // 2}" /></bpmndi:BPMNEdge>'
        )
    shape_xml = [
        f'<bpmndi:BPMNShape id="shape_{key}" bpmnElement="{key}">'
        f'<dc:Bounds x="{x}" y="{y}" width="{w}" height="{h}" /></bpmndi:BPMNShape>'
        for key, (x, y, w, h) in shapes.items()
    ]
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<definitions xmlns="{_BPMN}" xmlns:bpmndi="{_DI}" xmlns:dc="{_DC}" xmlns:di="{_DD}" '
        'id="definitions" targetNamespace="urn:replilab:bpmn">\n'
        f'<process id="process" name={quoteattr(name)} isExecutable="false">\n'
        + "\n".join([*nodes, *flow_xml])
        + '\n</process>\n<bpmndi:BPMNDiagram id="diagram">'
        '<bpmndi:BPMNPlane id="plane" bpmnElement="process">\n'
        + "\n".join([*shape_xml, *edge_xml])
        + "\n</bpmndi:BPMNPlane></bpmndi:BPMNDiagram>\n</definitions>\n"
    )
