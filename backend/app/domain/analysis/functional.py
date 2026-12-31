"""Funzionalità, casi d'uso, regole, ruoli e permessi osservati."""

from collections import defaultdict
from typing import Any
from uuid import UUID

from app.domain.analysis.lists import analyze_lists
from app.domain.analysis.snapshot import Snapshot, action_evidence, page_evidence, resource_of
from app.persistence.models import Page, UserAction
from app.schemas.components import Components
from app.schemas.findings import (
    AnalysisResult,
    BusinessRuleAttributes,
    FeatureAttributes,
    FindingDraft,
    PermissionAttributes,
    RelationDraft,
    RoleAttributes,
    UseCaseAttributes,
)


def _has_login(page: Page) -> bool:
    forms = {"forms": page.components.get("forms", [])}
    return Components.model_validate(forms).login_form is not None


def _view_name(template: str, pages: list[Page]) -> str:
    if "{id}" in template and "&" not in template and len({page.url for page in pages}) != 1:
        return f"Dettaglio di {resource_of(template)}"
    return pages[0].heading or pages[0].title or template


def action_key(action: UserAction) -> str:
    return f"action:{action.key}"


def _offers(page: Page, action: UserAction) -> bool:
    return any(
        button["selector"] == action.selector
        and (button["label"] or button["selector"]) == action.label
        for button in page.components.get("buttons", [])
    )


def _action_feature(snapshot: Snapshot, key: str, actions: list[UserAction]) -> FindingDraft:
    first = actions[0]
    evidence: list[UUID] = []
    for action in actions:
        evidence += action_evidence(action)
        if page := snapshot.page(action.page_id):
            evidence += page_evidence(page)
    roles = {snapshot.page_role(p) for a in actions if (p := snapshot.page(a.page_id))}
    if first.kind == "click":
        # Un pulsante si prova una volta sola, ma può essere offerto anche ad altri ruoli.
        for other in snapshot.usable_pages:
            role = snapshot.page_role(other)
            if role not in roles and _offers(other, first):
                roles.add(role)
                evidence += page_evidence(other)
    executed = any(action.status == "done" for action in actions)
    page = snapshot.page(first.page_id)
    template = page.template if page else ""
    context = f" ({page.heading})" if page and page.heading else ""
    reads_only = first.kind == "click" and not first.endpoint
    return FindingDraft(
        key=key,
        name=first.label + ("" if first.label in context else context),
        description=(
            f"Azione disponibile in {template}"
            + (f", invia {first.method} {first.endpoint}" if first.method else "")
            + ("." if executed else ". Non eseguita: l'esito non è verificato.")
        ),
        status="observed" if executed else "inferred",
        evidence=evidence,
        attributes=FeatureAttributes(
            category="interaction" if reads_only else "action",
            template=template,
            method=first.method,
            endpoint=first.endpoint,
            fields=[f["name"] for f in first.fields if f["type"] != "hidden"],
            roles=sorted(roles),
        ),
    )


def _use_case(snapshot: Snapshot, feature: FindingDraft, action: UserAction) -> FindingDraft:
    attributes = feature.attributes
    if not isinstance(attributes, FeatureAttributes):
        raise TypeError(attributes.kind)
    done = action.status == "done"
    result: dict[str, Any] = action.result or {}
    page = snapshot.page(action.page_id)
    steps = [f"Apri {attributes.template}"]
    steps += [
        f"Compila «{field['label'] or field['name']}»" + (" (obbligatorio)" * field["required"])
        for field in action.fields
        if field["type"] != "hidden"
    ]
    steps.append(f"Premi «{action.label}»")
    outcome = (
        [f"Viene mostrata {result.get('template')} (stato HTTP {result.get('status_code')})"]
        + [f"{key}: {value}" for key, value in result.get("facts_after", {}).items()]
        if done
        else ["Non osservate: l'azione non è stata eseguita"]
    )
    return FindingDraft(
        key=f"use-case:{feature.key}",
        name=feature.name,
        description=f"Percorso ricavato dal modulo in {attributes.template}.",
        status=feature.status,
        evidence=feature.evidence,
        attributes=UseCaseAttributes(
            feature=feature.key,
            actors=attributes.roles,
            preconditions=["Accesso effettuato"] if page and page.authenticated else [],
            steps=steps,
            postconditions=outcome,
        ),
    )


def _meanings(field: dict[str, Any]) -> str:
    """Che cosa mostra la pagina accanto ai valori, quando non è il valore stesso."""
    pairs = zip(field["options"], field.get("option_labels", []), strict=False)
    shown = [f"{value} = {text}" for value, text in pairs if value and text and text != value]
    return f" Significato dei valori: {'; '.join(shown)}." if shown else ""


def _field_rules(subject: str, field: dict[str, Any], evidence: list[UUID]) -> list[FindingDraft]:
    label = field["label"] or field["name"]
    candidates: list[tuple[str, Any, str]] = []
    if field["required"]:
        candidates.append(("required", True, f"«{label}» è obbligatorio"))
    if field["max_length"]:
        limit = field["max_length"]
        candidates.append(("max_length", limit, f"«{label}» ha al massimo {limit} caratteri"))
    if field["min"] or field["max"]:
        bounds = {"min": field["min"], "max": field["max"]}
        candidates.append(
            ("range", bounds, f"«{label}» è tra {field['min'] or '-∞'} e {field['max'] or '∞'}")
        )
    if field["pattern"]:
        candidates.append(("pattern", field["pattern"], f"«{label}» segue un formato"))
    if field.get("step") not in (None, "", "any"):
        step = field["step"]
        candidates.append(("step", step, f"«{label}» procede a passi di {step}"))
    options, total = field["options"], field.get("options_total", 0)
    if total > len(options):
        candidates.append(("record_list", total, f"«{label}» si sceglie tra {total} voci"))
    elif options and field.get("suggested"):
        candidates.append(("suggested_values", options, f"«{label}» suggerisce dei valori"))
    elif options:
        candidates.append(("allowed_values", options, f"«{label}» ammette solo i valori elencati"))
    if field.get("multiple"):
        candidates.append(("multiple", True, f"«{label}» accetta più valori insieme"))
    if field.get("accept"):
        candidates.append(("file_types", field["accept"], f"«{label}» accetta certi tipi di file"))
    meanings = _meanings(field)
    return [
        FindingDraft(
            key=f"rule:{subject}:{field['name']}:{rule}",
            name=name,
            description=f"Vincolo dichiarato dal modulo {subject}. "
            "Il controllo lato server non è verificato."
            + (meanings if rule in ("allowed_values", "suggested_values") else ""),
            status="observed",
            evidence=evidence,
            attributes=BusinessRuleAttributes.model_validate(
                {"subject": subject, "field": field["name"], "rule": rule, "value": value}
            ),
        )
        for rule, value, name in candidates
    ]


def analyze_functional(snapshot: Snapshot) -> AnalysisResult:
    features: list[FindingDraft] = []
    others: dict[str, FindingDraft] = {}

    by_template: dict[str, list[Page]] = defaultdict(list)
    for page in snapshot.usable_pages:
        by_template[page.template].append(page)
    for template, pages in sorted(by_template.items()):
        evidence = [item for page in pages[:5] for item in page_evidence(page)]
        examples = len({page.url for page in pages})
        login = any(_has_login(page) for page in pages)
        protected = any(page.login_required for page in pages)
        features.append(
            FindingDraft(
                key=f"view:{template}",
                name=_view_name(template, pages),
                description=f"Pagina {template}, osservata in {examples} esempi.",
                status="observed",
                evidence=evidence,
                attributes=FeatureAttributes(
                    category="access" if login else "view",
                    template=template,
                    method="GET",
                    requires_login=True
                    if protected
                    else (False if any(not p.authenticated for p in pages) else None),
                    roles=sorted({snapshot.page_role(page) for page in pages}),
                ),
            )
        )
        if protected:
            others[f"rule:{template}:login"] = FindingDraft(
                key=f"rule:{template}:login",
                name=f"{template} richiede l'accesso",
                description="Senza sessione la pagina rimanda al modulo di accesso.",
                status="observed",
                evidence=evidence,
                attributes=BusinessRuleAttributes(
                    subject=template, rule="login_required", value=True
                ),
            )

    by_key: dict[str, list[UserAction]] = defaultdict(list)
    for action in snapshot.actions:
        by_key[action_key(action)].append(action)
    for key, actions in sorted(by_key.items()):
        feature = _action_feature(snapshot, key, actions)
        features.append(feature)
        best = next((action for action in actions if action.status == "done"), actions[0])
        if best.kind != "submit":
            continue
        use_case = _use_case(snapshot, feature, best)
        others[use_case.key] = use_case
        subject = f"{best.method} {best.endpoint}".strip()
        for field in best.fields:
            if field["type"] != "hidden":
                for rule in _field_rules(subject, field, feature.evidence):
                    others[rule.key] = rule

    features += analyze_lists(snapshot)
    roles, relations = _roles(snapshot, features)
    return AnalysisResult(findings=[*features, *others.values(), *roles], relations=relations)


def _roles(
    snapshot: Snapshot, features: list[FindingDraft]
) -> tuple[list[FindingDraft], list[RelationDraft]]:
    found: list[FindingDraft] = []
    relations: list[RelationDraft] = []
    pages_by_role: dict[str, list[Page]] = defaultdict(list)
    for page in snapshot.pages:
        pages_by_role[snapshot.page_role(page)].append(page)
    for role, pages in sorted(pages_by_role.items()):
        found.append(
            FindingDraft(
                key=f"role:{role}",
                name=role,
                description="Etichetta assegnata all'account usato nella discovery.",
                status="observed",
                evidence=page_evidence(pages[0]),
                attributes=RoleAttributes(
                    authenticated=pages[0].authenticated,
                    runs=len({page.run_id for page in pages}),
                ),
            )
        )
        denied = {page.template: page for page in pages if page.status_code == 403}
        for feature in features:
            attributes = feature.attributes
            if not isinstance(attributes, FeatureAttributes):
                raise TypeError(attributes.kind)
            refused = denied.get(attributes.template)
            if role in attributes.roles:
                access, status, evidence = "allowed", feature.status, feature.evidence
            elif refused is not None:
                access, status, evidence = "denied", "observed", page_evidence(refused)
            else:
                # Non averla vista non dimostra che sia vietata.
                access, status, evidence = "not_seen", "hypothesis", []
            permission = FindingDraft.model_validate(
                {
                    "key": f"permission:{role}:{feature.key}",
                    "name": f"{role}: {feature.name}",
                    "status": status,
                    "evidence": evidence,
                    "attributes": PermissionAttributes.model_validate(
                        {"role": role, "feature": feature.key, "access": access}
                    ),
                }
            )
            found.append(permission)
            if access == "allowed":
                relations.append(
                    RelationDraft(
                        type="ROLE_HAS_PERMISSION",
                        source=("role", f"role:{role}"),
                        target=("permission", permission.key),
                        status=permission.status,
                        evidence=permission.evidence,
                    )
                )
    return found, relations
