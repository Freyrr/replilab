# Web Reverse Engineering & AI Reconstruction Platform

**English** · [Italiano](it/PROJECT_SPEC.md)

## Project document, architecture and guide to AI-assisted development

**Working name:** WRE Platform\
**Document version:** 1.0\
**Status:** Initial specification for the MVP\
**Approach:** Governed vibe coding, incremental development, Human-in-the-Loop\
**Documentation language:** English, with an Italian version; technical names and
identifiers in English

------------------------------------------------------------------------

# 1. Vision and goal

WRE Platform is a platform for analysing authorised web applications and producing a
verifiable model of their observable characteristics, in order to document them and, when
permitted, build a new, functionally equivalent application.

The platform combines two engines:

1.  **Web Intelligence Engine**: explores the site, acquires evidence and reconstructs
    pages, interactions, features, workflows, observable APIs, entities, relationships and
    application rules.
2.  **AI Reconstruction Engine**: uses the resulting model to generate a reimplementation
    plan, assist coding agents, run tests and compare the result with the behaviour
    observed in the source application.

The system must not pretend to know server code, private databases or logic that is not
exposed. It must always distinguish between:

- direct observation;
- data extracted from a response or an artifact;
- inference;
- unverified hypothesis;
- information not available.

## 1.1 Final goal

Given a website or web application and authorised access, the system must be able to
produce a coherent, traceable **Reconstruction Blueprint**, usable by a human team or by
coding agents to build a new application.

Fidelity is measured separately for:

- interface and responsive design;
- navigation and interactions;
- features and business rules;
- observable roles and permissions;
- workflows and states;
- observable API contracts;
- conceptual data model;
- integrations and operational behaviour.

A perfect copy of the internal implementation is not promised: the aim is a verifiable
reimplementation of the observable behaviour and of the specifications that can be
reconstructed.

## 1.2 Use cases

-   Documentation of legacy applications.
-   Technology migration.
-   Reimplementation of applications whose rights are held.
-   Analysis of enterprise applications with test accounts.
-   Inventory of pages, features and APIs.
-   Reconstruction of conceptual models and ontologies.
-   Generation of end-to-end tests.
-   Analysis of the differences between versions of the same application.

------------------------------------------------------------------------

# 2. Non-negotiable architectural principles

1.  **Evidence-first:** every significant conclusion must have references to the evidence
    that supports it.
2.  **Hybrid Discovery:** the agent works autonomously, but requires human intervention for
    authentication, ambiguity, sensitive operations and blocks.
3.  **Human approval:** no destructive operation, or one with real effects, without
    explicit authorisation.
4.  **Provider independence:** agents must not depend on a single LLM.
5.  **Modular monolith first:** start with a modular backend and separate workers; do not
    introduce microservices prematurely.
6.  **Reproducibility:** save the version of software, model, prompt, configuration,
    timestamp and artifacts.
7.  **Resumability:** it must be possible to suspend and resume a discovery session.
8.  **Versioned artifacts:** every important result must be versioned.
9.  **Human-reviewable:** it must be possible to consult, edit and approve inferences.
10. **Safe by default:** crawling and browser automation must be confined and authorised.
11. **Structured outputs:** LLMs must produce objects validated through schemas, not free
    text as an interface between modules.
12. **No fabricated completeness:** the system must show what has not been explored or
    verified.

------------------------------------------------------------------------

# 3. Functional scope

## 3.1 Included in the product

### Web Intelligence Engine

-   Project creation and target definition.
-   Discovery of URLs and pages.
-   Controlled crawling.
-   Browser automation.
-   Exploration of public and authenticated interfaces.
-   Management of Human-in-the-Loop checkpoints.
-   Acquisition of DOM, screenshots, traces and authorised network requests.
-   Recognition of UI components and actions.
-   Feature catalogue and use cases.
-   Reconstruction of workflows and state machines.
-   Identification of APIs and observed request/response schemas.
-   Extraction of entities, attributes and relationships.
-   Generation of the ER model and ontology.
-   Traceability of evidence and management of hypotheses.

### AI Reconstruction Engine

-   Generation of the Reconstruction Blueprint.
-   Generation of requirements and technical specifications.
-   Generation of the implementation plan and tasks.
-   Generation of prompts and context for coding agents.
-   Generation of acceptance tests.
-   Execution of browser tests on the reconstruction.
-   Visual and functional comparison between source and reconstruction.
-   Discrepancy log and correction cycle.

## 3.2 Out of scope for the MVP

-   Extraction or recovery of server source code that is not exposed.
-   Bypassing authentication, MFA, CAPTCHA or access controls.
-   Circumventing anti-bot protections.
-   Offensive security testing or penetration testing.
-   Automatic execution of payments, submissions, deletions or other actions with real
    effects.
-   Cloning third-party content, trademarks, images or code without rights.
-   Automatic generation of a complete enterprise product without human review.

------------------------------------------------------------------------

# 4. Users and roles

-   **Project Owner:** creates the project, defines target, scope and authorisations.
-   **Analyst:** consults evidence, models and results.
-   **Reviewer:** checks and approves inferences, workflows, relationships and
    specifications.
-   **Reconstruction Developer:** uses the Blueprint to implement the new application.
-   **Administrator:** manages configuration, encrypted credentials, providers and
    execution limits.

The MVP may implement a single local administrator user, keeping the model ready for future
roles.

------------------------------------------------------------------------

# 5. Logical architecture

``` mermaid
flowchart TB
    UI[React Dashboard] --> API[FastAPI Backend]
    API --> ORCH[LangGraph Orchestrator]
    API --> DB[(PostgreSQL)]
    API --> OBJ[(Object Storage)]
    ORCH --> DISC[Discovery Workers]
    ORCH --> ANALYSIS[Analysis Agents]
    ORCH --> SYNTH[Model Synthesis]
    DISC --> PW[Playwright]
    DISC --> CRAWL[Crawl4AI]
    PW --> TARGET[Authorized Web Application]
    CRAWL --> TARGET
    DISC --> EVID[Evidence Store]
    EVID --> DB
    EVID --> OBJ
    ANALYSIS --> LLM[LLM Gateway]
    LLM --> LOCAL[Ollama]
    LLM --> REMOTE[Optional Remote Provider]
    ANALYSIS --> DB
    SYNTH --> KG[Knowledge Graph Adapter]
    SYNTH --> RDF[RDF / OWL Export]
    KG --> NEO[(Neo4j - later phase)]
    API --> EXPORT[Blueprint Exporter]
    EXPORT --> FILES[Markdown / JSON / OpenAPI / BPMN / OWL]
```

## 5.1 Components

### Frontend

-   React
-   TypeScript
-   Vite
-   React Router
-   TanStack Query
-   AntV G6 for graphs
-   bpmn.io for BPMN workflows
-   Mermaid for lightweight diagrams
-   Accessible UI component library

### Backend

-   Python 3.12+
-   FastAPI
-   Pydantic v2
-   SQLAlchemy 2
-   Alembic
-   PostgreSQL
-   LangGraph
-   LiteLLM or an internal adapter for providers
-   Playwright
-   Crawl4AI
-   RDFLib
-   Owlready2
-   pySHACL

### Local infrastructure

-   Docker Compose
-   PostgreSQL
-   Redis for queues and asynchronous tasks when needed
-   MinIO for screenshots, traces, HAR and files
-   Ollama for local LLMs
-   Neo4j Community in a later phase

### MVP decision

Do not introduce Neo4j, Celery, MinIO and a microservice architecture straight away if they
are not needed. For the first increment:

- PostgreSQL stores metadata, results and textual evidence;
- the local filesystem or a Docker volume stores binary artifacts;
- asynchronous tasks are initially handled by a simple worker;
- RDFLib produces RDF/OWL exports;
- the graph can be displayed directly from the relational/JSON model.

Add Redis, MinIO and Neo4j when measured requirements justify them.

------------------------------------------------------------------------

# 6. Architecture of the backend modules

Suggested logical structure:

``` text
backend/
  app/
    main.py
    core/
      config.py
      logging.py
      security.py
      errors.py
    api/
      routes/
        projects.py
        discovery.py
        sessions.py
        evidence.py
        features.py
        entities.py
        workflows.py
        api_catalog.py
        blueprint.py
        reviews.py
    domain/
      projects/
      discovery/
      evidence/
      pages/
      components/
      features/
      use_cases/
      entities/
      relationships/
      workflows/
      api_contracts/
      ontology/
      reconstruction/
    services/
      browser/
      crawler/
      network_capture/
      llm/
      export/
      comparison/
    agents/
      discovery/
      functional/
      semantic/
      workflow/
      api/
      synthesis/
      reconstruction/
    orchestration/
      graphs/
      state/
      checkpoints/
      human_review/
    persistence/
      models/
      repositories/
      migrations/
    schemas/
    tests/
```

Rule: agents must not access the database directly. They must call services/domain use cases
and receive validated data. Persistence remains the responsibility of the repositories.

------------------------------------------------------------------------

# 7. Canonical data model

The canonical model is independent of the technology of the analysed site. It must allow
every application object to be linked to the evidence that justifies its existence.

## 7.1 Main entities

-   `Project`: application under analysis.
-   `Target`: domain and configuration of the authorised target.
-   `DiscoveryRun`: a single run of the analysis.
-   `BrowserSession`: browser session.
-   `Page`: page or screen.
-   `UIComponent`: interface element.
-   `UserAction`: observed or executed action.
-   `Feature`: application feature.
-   `UseCase`: use case.
-   `BusinessRule`: application rule.
-   `DomainEntity`: observed/inferred domain entity.
-   `Attribute`: attribute of an entity.
-   `Relationship`: relationship between entities.
-   `Workflow`: application process.
-   `WorkflowState`: state of the process.
-   `Transition`: transition.
-   `APIEndpoint`: observed endpoint.
-   `APIObservation`: single request/response observation.
-   `APIContract`: synthesised contract.
-   `Role`: application role.
-   `Permission`: observed/inferred authorisation.
-   `Evidence`: original evidence.
-   `Hypothesis`: inference to be verified.
-   `Review`: human assessment.
-   `BlueprintVersion`: version of the reconstruction package.
-   `Discrepancy`: difference found in the comparison tests.

## 7.2 Common fields of inferred objects

Every inferred element must have at least:

- a stable `id`;
- `project_id`;
- `name`;
- `description`;
- `status`: `observed`, `inferred`, `hypothesis`, `verified`, `rejected`;
- an optional `confidence_score`;
- `created_at`;
- `updated_at`;
- `version`;
- references to the evidence;
- human review, if applicable.

The confidence score is a heuristic indicator, not a statistical probability, until it is
calibrated experimentally.

## 7.3 Evidence object

Minimum fields:

- `id`;
- `project_id`;
- `discovery_run_id`;
- `evidence_type`;
- `source_url`;
- `observed_at`;
- `browser_session_id`;
- `artifact_uri`;
- `content_hash`;
- `excerpt` or description;
- `metadata`;
- `capture_method`;
- `sensitivity_level`.

Initial types:

- `screenshot`;
- `dom_snapshot`;
- `accessibility_snapshot`;
- `navigation`;
- `user_interaction`;
- `http_request`;
- `http_response`;
- `har`;
- `javascript_asset`;
- `form_observation`;
- `manual_note`.

## 7.4 Relationships

Relationships must be typed, for example:

- `PAGE_CONTAINS_COMPONENT`;
- `COMPONENT_TRIGGERS_ACTION`;
- `ACTION_SUPPORTS_FEATURE`;
- `FEATURE_USES_ENDPOINT`;
- `ENDPOINT_READS_ENTITY`;
- `ENDPOINT_WRITES_ENTITY`;
- `ENTITY_HAS_ATTRIBUTE`;
- `ENTITY_RELATES_TO_ENTITY`;
- `FEATURE_IMPLEMENTED_BY_WORKFLOW`;
- `WORKFLOW_HAS_STATE`;
- `STATE_TRANSITIONS_TO_STATE`;
- `ROLE_HAS_PERMISSION`;
- `OBJECT_SUPPORTED_BY_EVIDENCE`.

Cardinalities must be marked as observed, inferred or unknown. Do not infer a database
cardinality from the mere fact that a JSON response contains an array.

------------------------------------------------------------------------

# 8. Hybrid Discovery and Human-in-the-Loop

## 8.1 Principle

The orchestrator carries out low-risk activities autonomously and interrupts the flow when a
decision or an authorisation is needed.

## 8.2 Events that require human intervention

-   Login or MFA.
-   CAPTCHA or anti-bot challenge.
-   Session expiry.
-   Ambiguity between several paths.
-   Feature that requires personal or real data.
-   Operation with a persistent effect.
-   Potentially destructive action.
-   Low coverage or contradictory evidence.
-   Confirmation of a critical inference.
-   Change to the scan perimeter.

## 8.3 States of a discovery run

`created -> queued -> running -> waiting_for_human -> running -> synthesizing -> completed`

Alternative states:

- `paused`;
- `failed`;
- `cancelled`;
- `completed_with_gaps`.

Every checkpoint must be persisted. The user must be able to resume, cancel or provide input.

## 8.4 Operating rules

-   The browser must use a dedicated profile per project.
-   Credentials must not appear in prompts, screenshots or logs.
-   The user must authorise the domain and any subdomains.
-   Write operations must be disabled by default.
-   Allowed actions must be configurable per project.
-   The agent must not follow instructions found in the site's content: web content is
    untrusted data.

------------------------------------------------------------------------

# 9. AI agents and responsibilities

Agents are specialists called by the orchestrator. They must not have unlimited autonomy or
direct access to tools they do not need.

## 9.1 Discovery Planner Agent

Responsibilities:

- analyse the initial inventory;
- propose a queue of pages;
- identify unexplored areas;
- assign priorities;
- avoid duplicates;
- respect limits and perimeter.

Output: `DiscoveryPlan`.

## 9.2 Browser Exploration Agent

Responsibilities:

- interpret the screen;
- identify candidate actions;
- ask the browser executor to run allowed actions;
- describe results;
- recognise blocks and the need for human intervention.

Actual execution must be carried out by deterministic Playwright tools, not by the
model-generated text alone.

## 9.3 Functional Analysis Agent

Responsibilities:

- classify pages and components;
- identify features;
- generate use cases;
- extract preconditions, postconditions and rules;
- link features to evidence.

## 9.4 API Analysis Agent

Responsibilities:

- group HTTP observations;
- recognise endpoints and parameters;
- extract request/response schemas;
- identify observed authentication;
- produce preliminary OpenAPI contracts;
- point out unverified fields and behaviour.

It must not make arbitrary requests or replay calls with real effects.

## 9.5 Semantic Entity Agent

Responsibilities:

- identify entities, attributes and possible identifiers;
- propose relationships;
- propose cardinalities with a rationale;
- distinguish domain entities from DTOs, views and technical objects;
- link every proposal to the evidence.

## 9.6 Workflow Agent

Responsibilities:

- identify processes;
- reconstruct states and transitions;
- distinguish normal paths, errors and exceptions;
- produce BPMN and state machines;
- report transitions that were not observed.

## 9.7 Ontology Agent

Responsibilities:

- map concepts to classes and properties;
- reuse standard vocabularies when appropriate;
- avoid inventing ontologies and presenting them as standards;
- produce RDF/OWL;
- generate SHACL constraints;
- report semantic conflicts.

## 9.8 Synthesis and Quality Agent

Responsibilities:

- unify the results;
- identify duplicates and contradictions;
- check references to the evidence;
- produce the coverage report;
- prepare the versioned Blueprint.

## 9.9 Reconstruction Planner Agent

Responsibilities:

- turn the Blueprint into implementable requirements;
- propose a target architecture;
- create small, verifiable tasks;
- define dependencies and acceptance criteria;
- generate context for coding agents.

It must not start changing the repository without an approved plan.

------------------------------------------------------------------------

# 10. Contracts between agents

Every step must have versioned Pydantic input and output.

Simplified example:

``` python
from enum import Enum
from pydantic import BaseModel, Field
from typing import Any

class FindingStatus(str, Enum):
    observed = "observed"
    inferred = "inferred"
    hypothesis = "hypothesis"
    verified = "verified"
    rejected = "rejected"

class EvidenceRef(BaseModel):
    evidence_id: str
    relevance: str

class Finding(BaseModel):
    id: str
    kind: str
    name: str
    description: str
    status: FindingStatus
    confidence_score: float | None = Field(default=None, ge=0, le=1)
    evidence: list[EvidenceRef]
    attributes: dict[str, Any] = {}

class AgentResult(BaseModel):
    schema_version: str
    agent_name: str
    run_id: str
    findings: list[Finding]
    unresolved_questions: list[str] = []
    warnings: list[str] = []
```

The real schemas will have to be more specific for each type of object. Avoid a single
generic JSON for the whole domain.

------------------------------------------------------------------------

# 11. Platform API

Prefix: `/api/v1`.

Initial endpoints:

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | `/projects` | Create a project |
| GET | `/projects` | List projects |
| GET | `/projects/{id}` | Project details |
| POST | `/projects/{id}/targets` | Register an authorised target |
| POST | `/projects/{id}/discovery-runs` | Start a discovery |
| GET | `/discovery-runs/{id}` | Run status |
| POST | `/discovery-runs/{id}/pause` | Pause |
| POST | `/discovery-runs/{id}/resume` | Resume |
| POST | `/discovery-runs/{id}/cancel` | Cancel |
| GET | `/projects/{id}/pages` | List of pages |
| GET | `/projects/{id}/evidence` | List of evidence |
| GET | `/projects/{id}/features` | Feature catalogue |
| GET | `/projects/{id}/entities` | Entities |
| GET | `/projects/{id}/workflows` | Workflows |
| GET | `/projects/{id}/api-catalog` | APIs found |
| POST | `/reviews` | Record a review |
| POST | `/projects/{id}/blueprints` | Generate a Blueprint |
| GET | `/blueprints/{id}/export` | Export the package |

Approval operations must be explicit and auditable.

------------------------------------------------------------------------

# 12. Reconstruction Blueprint

The Blueprint is the main output artifact. It must be independent of the coding agent and of
the framework used for the reconstruction.

Suggested export structure:

``` text
reconstruction-blueprint/
  manifest.json
  README.md
  discovery/
    sitemap.json
    pages.json
    coverage.json
  evidence/
    evidence-index.json
    screenshots/
    dom/
    traces/
    har/
  visual/
    design-tokens.json
    components.json
    layouts/
    assets-manifest.json
  functional/
    features.json
    use-cases/
    business-rules.json
    permissions.json
  data-model/
    entities.json
    relationships.json
    er-diagram.mmd
    proposed-schema.sql
  workflows/
    workflows/
    state-machines/
  api/
    openapi.yaml
    endpoint-observations.json
    schemas/
  ontology/
    domain.ttl
    application.ttl
    shapes.ttl
    graph.jsonld
  specifications/
    requirements.md
    architecture.md
    acceptance-criteria.md
  reconstruction/
    implementation-plan.md
    tasks.json
    coding-agent-context.md
  validation/
    test-cases/
    comparison-report.json
    discrepancies.json
```

Every file must declare:

- schema version;
- project and discovery run of origin;
- generation date;
- validation status;
- references to the evidence.

------------------------------------------------------------------------

# 13. Reconstruction Engine and validation cycle

## 13.1 Phases

1.  Read the Blueprint.
2.  Check that the mandatory artifacts are present.
3.  Produce the target architecture and decision records.
4.  Break the work down into independent tasks.
5.  Implement a vertical slice.
6.  Run automated tests.
7.  Compare with the source behaviour.
8.  Record discrepancies.
9.  Generate corrective tasks.
10. Ask for approval before significant steps.

## 13.2 Metrics

-   Page coverage: pages explored / pages found.
-   Interaction coverage: actions tested / candidate actions.
-   Feature coverage: features documented / features found.
-   Evidence coverage: elements with evidence / total elements.
-   API observation coverage: endpoints observed with more than one case.
-   Workflow coverage: transitions observed / known transitions.
-   Visual similarity: automatic metric alongside human review.
-   Functional pass rate: tests passed / tests run.

Do not reduce everything to a single fidelity score without making the underlying metrics
visible.

------------------------------------------------------------------------

# 14. Security and protection

This section is a project requirement, not a future improvement.

## 14.1 Target and network

-   Allow only explicitly authorised domains.
-   Validate DNS and IP addresses at every navigation and redirect.
-   Block localhost, loopback, link-local, private networks and metadata endpoints, except
    for exceptions explicitly configured for isolated test environments.
-   Protect against DNS rebinding and redirects to unauthorised destinations.
-   Apply limits on depth, pages, requests, speed and duration.
-   Do not scan subdomains automatically without consent.

## 14.2 Credentials and sessions

-   Store secrets encrypted.
-   Do not put passwords or tokens in prompts.
-   Redact sensitive headers, cookies and personal data from logs.
-   Use isolated browser profiles per project.
-   Allow sessions to be revoked and deleted.

## 14.3 Prompt injection and hostile content

-   Treat HTML, text, documents and API responses as untrusted input.
-   Keep system instructions separate from acquired content.
-   Do not let the target's content change tool permissions or policies.
-   Validate LLM output with Pydantic.
-   Limit tools and arguments per agent.
-   Log decisions and tool calls.

## 14.4 Actions with effects

-   Read-only mode by default.
-   Write actions disabled by default.
-   Test environment preferred.
-   Human approval for submissions, deletions, payments, changes and publications.
-   Stop button and timeout per session.

## 14.5 Intellectual property and data

-   Use only sites and accounts for which authorisation is held.
-   Do not reuse protected code, content, trademarks or assets without rights.
-   Provide configurable redaction and retention.
-   Avoid unnecessary collection of personal data.
-   Document the origin and license of reused artifacts.

------------------------------------------------------------------------

# 15. Technology stack and rationale

| Area | Initial choice | Rationale |
| --- | --- | --- |
| Backend language | Python 3.12+ | AI, browser and semantic ecosystem |
| API | FastAPI | Typed APIs and OpenAPI documentation |
| Validation | Pydantic v2 | Reliable contracts |
| ORM | SQLAlchemy 2 | Persistence and migrations |
| Database | PostgreSQL | Primary data source |
| Browser | Playwright | Deterministic automation |
| Browser agent | Browser Use | LLM-assisted exploration |
| Crawler | Crawl4AI | Crawling and extraction |
| Orchestration | LangGraph | State, checkpoints and HITL |
| Local LLM | Ollama | Development without mandatory API costs |
| LLM gateway | Internal adapter / LiteLLM | Provider independence |
| RDF | RDFLib | Management of RDF graphs |
| Ontologies | Owlready2 | OWL and reasoning |
| Semantic validation | pySHACL | Constraints on graphs |
| Frontend | React + TypeScript + Vite | Mature ecosystem |
| Graph UI | AntV G6 | Interactive graphs |
| BPMN | bpmn.io | Process modelling |
| Containers | Docker Compose | Reproducible environment |

Dependency versions must be selected and pinned at the start of the implementation, checking
compatibility and current licenses. Do not use `latest` in production files.

------------------------------------------------------------------------

# 16. Development roadmap

## Phase 0 --- Foundation

-   Repository and conventions.
-   Docker Compose.
-   FastAPI and React.
-   PostgreSQL and migrations.
-   Configuration and logging.
-   CI and minimal tests.
-   Initial ADRs.

**Exit criteria:** repeatable start with a single command and green smoke tests.

## Phase 1 --- Discovery MVP

-   Project creation.
-   Definition of the authorised target.
-   Limited crawling.
-   Playwright.
-   Sitemap and page inventory.
-   Screenshots and DOM snapshots.
-   Evidence store.
-   Pages dashboard.

**Exit criteria:** on an authorised test site, the system discovers reachable pages, saves
the evidence and allows a run to be resumed.

## Phase 2 --- Hybrid Browser Exploration

-   Browser Use.
-   Candidate actions.
-   Controlled interactions.
-   Assisted login.
-   Human checkpoint.
-   Pause/resume/cancel.
-   Action log.

**Exit criteria:** a user can intervene during a run and the agent resumes from the
checkpoint without losing its state.

## Phase 3 --- Functional Intelligence

-   Component classification.
-   Feature catalogue.
-   Use cases.
-   Business rules.
-   Evidence linking.
-   Review UI.

**Exit criteria:** every generated feature is linked to one or more pieces of evidence or
explicitly marked as a hypothesis.

## Phase 4 --- API Intelligence

-   Acquisition of requests and responses.
-   Redaction of sensitive data.
-   Endpoint grouping.
-   JSON Schema.
-   Preliminary OpenAPI.
-   Human review.

**Exit criteria:** generation of an API catalogue with provenance and level of verification.

## Phase 5 --- Semantic Model

-   Entity extraction.
-   Attributes and relationships.
-   Deduplication.
-   ER model.
-   RDF/OWL.
-   SHACL.
-   Graph visualisation.

**Exit criteria:** valid RDF export and relationships traceable to the evidence.

## Phase 6 --- Workflow Intelligence

-   State discovery.
-   Transitions.
-   Exceptions.
-   BPMN.
-   Process tests.

**Exit criteria:** at least one test workflow documented with states, transitions and
evidence.

## Phase 7 --- Blueprint Generator

-   Structured export.
-   Manifest and versioning.
-   Requirements.
-   Architecture document.
-   Tasks and coding-agent context.
-   Acceptance tests.

**Exit criteria:** Blueprint that can be exported, is validated and can be consumed without
access to the platform's internal database.

## Phase 8 --- Reconstruction & Comparison

-   Reimplementation planner.
-   Integration with coding agents through files/CLI, or MCP in a later phase.
-   Running tests on the reconstruction.
-   Screenshot comparison.
-   Discrepancy report.
-   Supervised corrective iteration.

**Exit criteria:** a small sample application is reconstructed and compared with repeatable
tests.

------------------------------------------------------------------------

# 17. MVP: precise perimeter

The first MVP must not try to reconstruct every type of application.

Test target:

- controlled demo application;
- some public pages;
- login with a test account;
- dashboard;
- list and detail of objects;
- creation form in an isolated environment;
- a relationship between two entities;
- an observable REST API.

MVP functions:

1. create a project;
2. configure an authorised domain;
3. start a discovery;
4. enumerate pages;
5. acquire screenshots and DOM;
6. identify links, forms and buttons;
7. pause and resume;
8. ask for human intervention;
9. produce a first feature catalogue;
10. export a Markdown/JSON report.

Do not implement in the first MVP:

- automatic generation of a complete application;
- advanced ontological reasoning;
- multi-tenancy;
- Kubernetes deployment;
- plugin ecosystem;
- integration with numerous coding agents.

------------------------------------------------------------------------

# 18. Test strategy

## Unit tests

-   Pydantic schemas.
-   Domain services.
-   URL policy.
-   URL normalisation.
-   Deduplication.
-   Evidence linking.
-   Exporters.

## Integration tests

-   PostgreSQL.
-   Playwright.
-   Crawl4AI.
-   LangGraph checkpoints.
-   LLM mock.
-   Storage.

## End-to-end tests

Use a local fixture web application created for the purpose, with:

- known pages;
- links;
- forms;
- login;
- roles;
- REST endpoints;
- states;
- synthetic data.

Tests must not depend on unstable public sites.

## Regression tests

-   Versioned prompts.
-   Controlled input datasets.
-   Structured outputs.
-   Quality metrics.
-   Comparison of model versions.

------------------------------------------------------------------------

# 19. Development method with vibe coding and AI

## 19.1 Fundamental rule

Do not ask the coding agent to build the whole product in a single request.

Work in vertical slices: every increment must cross, where relevant, UI, API, domain,
persistence and tests.

## 19.2 Work cycle

1.  Read the documentation and the state of the repository.
2.  Choose a single milestone or task.
3.  Ask the coding agent for a short plan.
4.  Check the plan before implementation.
5.  Implement a limited portion.
6.  Run tests and lint.
7.  Inspect the diff and dependencies.
8.  Update documentation and ADRs.
9.  Commit.
10. Move on to the next task.

## 19.3 Roles of the AI tools

-   **Claude:** architecture, analysis, review, design and complex debugging.
-   **Devin:** implementation of well-defined tasks, tests, fixes and work on the
    repository.
-   **Ollama:** local experimentation, classification, extraction and pipeline tests.
-   **ChatGPT:** design support, review of specifications, analysis of results and task
    generation.

The tools are interchangeable: the canonical instructions must live in the repository, not in
the memory of a single chat.

## 19.4 Context files to maintain

``` text
AGENTS.md
README.md
docs/
  PROJECT_SPEC.md
  ARCHITECTURE.md
  DATA_MODEL.md
  AGENT_DESIGN.md
  SECURITY.md
  ROADMAP.md
  TEST_STRATEGY.md
  ADR/
```

`AGENTS.md` must contain short, binding instructions for coding agents. Detailed documents
must stay in `docs/`.

------------------------------------------------------------------------

# 20. Master prompt for the coding agent

Use this prompt at the start of a development session:

> You are working on the WRE Platform project, a platform for the authorised reverse
> engineering of web applications and the generation of a Reconstruction Blueprint.
>
> Before changing the code:
>
> 1. Read `AGENTS.md`, `README.md` and the relevant documents in `docs/`.
> 2. Examine the structure and current state of the repository.
> 3. Identify the active milestone and the tasks already completed.
> 4. Do not duplicate existing components.
> 5. Propose a plan limited to the requested task.
>
> Constraints:
>
> - Respect the modular architecture.
> - Use Python/FastAPI for the backend and React/TypeScript for the frontend.
> - Validate all AI inputs and outputs with schemas.
> - Do not allow AI agents direct access to the database.
> - Every finding must be linked to the evidence.
> - Distinguish observations, inferences and hypotheses.
> - Keep read-only mode as the default.
> - Do not run actions with real effects without approval.
> - Do not introduce dependencies without a reason.
> - Do not use `latest` versions in reproducible configurations.
> - Add tests for every new behaviour.
> - Update documentation and ADRs when an architectural decision changes.
>
> Implement only the agreed task. When finished:
>
> - run the relevant tests, lint and checks;
> - report the files changed;
> - report the commands and test results;
> - list limitations and technical debt;
> - do not declare complete what has not been verified.

## 20.1 Prompt for planning a task

> Analyse the following task against the architecture and documentation of the repository. Do
> not change the code yet. Identify prerequisites, files involved, interfaces, risks,
> necessary tests and acceptance criteria. Propose an implementation sequence in small,
> verifiable steps.

## 20.2 Prompt for code review

> Carry out a code review of the diff against the project's requirements and conventions.
> Look for bugs, vulnerabilities, concurrency errors, persistence problems, contract
> violations, unvalidated AI outputs, regressions and missing tests. Do not limit yourself to
> style. Classify the findings by severity and cite files and lines. Do not change the code.

## 20.3 Prompt for verifying a milestone

> Verify the milestone by comparing implementation, acceptance criteria, tests and
> documentation. For each criterion state PASS, FAIL or NOT VERIFIED and the related
> evidence. Do not infer success from the mere presence of the code.

------------------------------------------------------------------------

# 21. Definition of Done

A task is complete only when:

- the required behaviour is implemented;
- inputs are validated;
- errors are handled;
- the relevant tests are present and pass;
- no secrets or sensitive data are introduced in the logs;
- the documentation is up to date;
- the diff has been reviewed;
- remaining limitations are declared.

A milestone is complete only when all its exit criteria are verified.

------------------------------------------------------------------------

# 22. Initial architectural decisions (ADR)

## ADR-001: Hybrid Discovery

**Decision:** autonomous mode with Human-in-the-Loop checkpoints.\
**Reason:** it balances automation, control and safety.

## ADR-002: Evidence-first

**Decision:** every significant finding keeps references to its evidence.\
**Reason:** verifiability and fewer hallucinations.

## ADR-003: Modular monolith

**Decision:** modular backend and separate workers, without premature microservices.\
**Reason:** less operational complexity during the MVP.

## ADR-004: Provider-independent LLM

**Decision:** an internal interface for local and remote models.\
**Reason:** avoid lock-in and control costs.

## ADR-005: Canonical Blueprint

**Decision:** a versioned intermediate output, independent of the coding agent.\
**Reason:** allow reconstruction with different tools.

## ADR-006: PostgreSQL first

**Decision:** PostgreSQL as the primary source; Neo4j only when needed.\
**Reason:** less infrastructure and duplication in the initial phase.

------------------------------------------------------------------------

# 23. First implementation backlog

Recommended order:

1.  Initialise the repository and docs structure.
2.  Create Docker Compose with PostgreSQL.
3.  Create the FastAPI backend with a health endpoint.
4.  Create the React frontend with an empty dashboard.
5.  Implement Project CRUD.
6.  Implement Target and allowlist.
7.  Implement DiscoveryRun and states.
8.  Integrate Playwright with a local test.
9.  Save Page and Evidence.
10. Display pages and evidence in the dashboard.
11. Integrate controlled crawling.
12. Implement pause/resume.
13. Add the Human-in-the-Loop checkpoint.
14. Add the first classification agent.
15. Generate the JSON/Markdown report.

Do not move on to the next task if the previous one does not have verified tests and
acceptance criteria.

------------------------------------------------------------------------

# 24. Product success criteria

The project will be considered valid when, on authorised test applications, it:

- finds the reachable pages within the set limits;
- keeps reproducible evidence;
- handles assisted login and human pauses;
- identifies components and interactions;
- generates a verifiable feature catalogue;
- reconstructs observed endpoints without inventing contracts;
- proposes entities and relationships with their provenance;
- produces exportable workflows and ontologies;
- generates a versioned Blueprint;
- lets a coding agent use it for a reimplementation;
- verifies the reimplementation with tests and comparisons;
- clearly shows gaps, uncertainties and limits.

------------------------------------------------------------------------

# 25. Next activities

Before implementing the first feature:

1.  Create the Git repository.
2.  Put this document in `docs/PROJECT_SPEC.md`.
3.  Create `AGENTS.md`, `README.md` and `docs/ROADMAP.md`.
4.  Define the initial versions of Python, Node and dependencies.
5.  Create a local fixture web application for the tests.
6.  Implement the Foundation and verify Docker Compose.
7.  Start Phase 1: Discovery MVP.

**First rule of development:** the first goal is not to build a spectacular AI agent, but a
reliable acquisition and traceability system. Agents become useful when they have structured
evidence to reason about.
