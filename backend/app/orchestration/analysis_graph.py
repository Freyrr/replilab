"""Grafo LangGraph dell'analisi: un nodo per agente, con checkpoint dopo ogni nodo."""

from collections.abc import Callable
from typing import Annotated, Any, TypedDict
from uuid import UUID

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.domain.analysis.api import analyze_api
from app.domain.analysis.functional import analyze_functional
from app.domain.analysis.semantic import analyze_semantic
from app.domain.analysis.snapshot import Snapshot
from app.domain.analysis.workflow import analyze_workflows
from app.schemas.findings import AnalysisResult
from app.services.llm.naming import suggest_names
from app.services.llm.provider import LLMProvider

Json = dict[str, Any]


def _merge(left: Json, right: Json) -> Json:
    return {**left, **right}


class AnalysisState(TypedDict):
    project_id: str
    # Un risultato per agente, già convertito in JSON per il checkpoint.
    parts: Annotated[Json, _merge]
    final: Json


Analyzer = Callable[[Snapshot], AnalysisResult]
ANALYZERS: dict[str, Analyzer] = {
    "functional": analyze_functional,
    "api": analyze_api,
    "semantic": analyze_semantic,
    "workflow": analyze_workflows,
}


def combine(parts: Json) -> AnalysisResult:
    """Unisce le parti, elimina i duplicati e scarta le relazioni senza estremi."""
    results = [AnalysisResult.model_validate(parts[name]) for name in ANALYZERS]
    findings = {(f.kind, f.key): f for result in results for f in result.findings}
    relations, warnings = [], [w for result in results for w in result.warnings]
    for relation in (r for result in results for r in result.relations):
        if relation.source in findings and relation.target in findings:
            relations.append(relation)
        else:
            warnings.append(f"Relazione {relation.type} scartata: manca un estremo")
    return AnalysisResult(
        findings=list(findings.values()), relations=relations, warnings=sorted(set(warnings))
    )


def build_graph(
    load: Callable[[UUID], Snapshot],
    save: Callable[[UUID, AnalysisResult], None],
    provider: LLMProvider | None,
    checkpointer: BaseCheckpointSaver[Any] | None = None,
) -> CompiledStateGraph[AnalysisState, None, AnalysisState, AnalysisState]:
    graph = StateGraph(AnalysisState)

    def node(name: str, analyzer: Analyzer) -> Callable[[AnalysisState], Json]:
        def run(state: AnalysisState) -> Json:
            result = analyzer(load(UUID(state["project_id"])))
            return {"parts": {name: result.model_dump(mode="json")}}

        return run

    async def synthesis(state: AnalysisState) -> Json:
        result = combine(state["parts"])
        if provider is not None:
            result.warnings += await suggest_names(result, provider)
        return {"final": result.model_dump(mode="json")}

    def persist(state: AnalysisState) -> Json:
        save(UUID(state["project_id"]), AnalysisResult.model_validate(state["final"]))
        return {}

    previous = START
    for name, analyzer in ANALYZERS.items():
        # In sequenza: condividono una sola sessione del database.
        graph.add_node(name, node(name, analyzer))  # type: ignore[call-overload]
        graph.add_edge(previous, name)
        previous = name
    graph.add_node("synthesis", synthesis)
    graph.add_node("persist", persist)
    graph.add_edge(previous, "synthesis")
    graph.add_edge("synthesis", "persist")
    graph.add_edge("persist", END)
    return graph.compile(checkpointer=checkpointer)


async def run_analysis(
    graph: CompiledStateGraph[AnalysisState, None, AnalysisState, AnalysisState],
    project_id: UUID,
    thread_id: str,
) -> AnalysisResult:
    """Riprende dal checkpoint se un'analisi precedente si è interrotta."""
    config: Any = {"configurable": {"thread_id": thread_id}}
    start: AnalysisState | None = {"project_id": str(project_id), "parts": {}, "final": {}}
    if graph.checkpointer and (await graph.aget_state(config)).next:
        start = None
    state = await graph.ainvoke(start, config)
    return AnalysisResult.model_validate(state["final"])
