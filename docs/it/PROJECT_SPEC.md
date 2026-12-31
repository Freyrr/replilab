# Web Reverse Engineering & AI Reconstruction Platform

[English](../PROJECT_SPEC.md) · **Italiano**

## Documento di progetto, architettura e guida allo sviluppo AI-assisted

**Nome di lavoro:** WRE Platform\
**Versione documento:** 1.0\
**Stato:** Specifica iniziale per MVP\
**Approccio:** Vibe coding governato, sviluppo incrementale,
Human-in-the-Loop\
**Lingua della documentazione:** Inglese, con versione italiana; nomi
tecnici e identificatori in inglese

------------------------------------------------------------------------

# 1. Visione e obiettivo

WRE Platform è una piattaforma per analizzare applicazioni web
autorizzate e produrre un modello verificabile delle loro
caratteristiche osservabili, allo scopo di documentarle e, quando
consentito, realizzare una nuova applicazione funzionalmente
equivalente.

La piattaforma integra due motori:

1.  **Web Intelligence Engine**: esplora il sito, acquisisce evidenze e
    ricostruisce pagine, interazioni, funzionalità, workflow, API
    osservabili, entità, relazioni e regole applicative.
2.  **AI Reconstruction Engine**: usa il modello prodotto per generare
    un piano di reimplementazione, assistere coding agent, eseguire test
    e confrontare il risultato con il comportamento osservato
    nell'applicazione sorgente.

Il sistema non deve fingere di conoscere codice server, database privati
o logiche non esposte. Deve distinguere sempre: - osservazione
diretta; - dato estratto da una risposta o da un artefatto; -
inferenza; - ipotesi non verificata; - informazione non disponibile.

## 1.1 Obiettivo finale

Dato un sito/applicazione web e un accesso autorizzato, il sistema deve
poter produrre un **Reconstruction Blueprint** coerente e tracciabile,
utilizzabile da un team umano o da coding agent per realizzare una nuova
applicazione.

La fedeltà viene misurata separatamente per: - interfaccia e responsive
design; - navigazione e interazioni; - funzionalità e regole di
business; - ruoli e permessi osservabili; - workflow e stati; -
contratti API osservabili; - modello concettuale dei dati; -
integrazioni e comportamento operativo.

Non si promette una copia perfetta dell'implementazione interna: si mira
a una reimplementazione verificabile del comportamento osservabile e
delle specifiche ricostruibili.

## 1.2 Casi d'uso

-   Documentazione di applicazioni legacy.
-   Migrazione tecnologica.
-   Reimplementazione di applicazioni di cui si possiedono i diritti.
-   Analisi di applicazioni enterprise con account di test.
-   Inventario di pagine, funzionalità e API.
-   Ricostruzione di modelli concettuali e ontologie.
-   Generazione di test end-to-end.
-   Analisi delle differenze tra versioni di una stessa applicazione.

------------------------------------------------------------------------

# 2. Principi architetturali non negoziabili

1.  **Evidence-first:** ogni conclusione significativa deve avere
    riferimenti alle evidenze che la supportano.
2.  **Hybrid Discovery:** l'agente opera autonomamente, ma richiede
    intervento umano per autenticazione, ambiguità, operazioni sensibili
    e blocchi.
3.  **Human approval:** nessuna operazione distruttiva o con effetti
    reali senza autorizzazione esplicita.
4.  **Provider independence:** gli agenti non devono dipendere da un
    singolo LLM.
5.  **Modular monolith first:** iniziare con un backend modulare e
    worker separati; non introdurre microservizi prematuramente.
6.  **Reproducibility:** salvare versione del software, modello, prompt,
    configurazione, timestamp e artefatti.
7.  **Resumability:** una sessione di discovery deve poter essere
    sospesa e ripresa.
8.  **Versioned artifacts:** ogni risultato importante deve essere
    versionato.
9.  **Human-reviewable:** le inferenze devono essere consultabili,
    modificabili e approvabili.
10. **Safe by default:** crawling e browser automation devono essere
    confinati e autorizzati.
11. **Structured outputs:** gli LLM devono produrre oggetti validati
    tramite schemi, non testo libero come interfaccia tra moduli.
12. **No fabricated completeness:** il sistema deve mostrare ciò che non
    è stato esplorato o verificato.

------------------------------------------------------------------------

# 3. Ambito funzionale

## 3.1 Incluso nel prodotto

### Web Intelligence Engine

-   Creazione progetto e definizione del target.
-   Discovery di URL e pagine.
-   Crawling controllato.
-   Browser automation.
-   Esplorazione di interfacce pubbliche e autenticate.
-   Gestione di checkpoint Human-in-the-Loop.
-   Acquisizione DOM, screenshot, trace e richieste di rete autorizzate.
-   Riconoscimento di componenti UI e azioni.
-   Catalogo funzionale e use case.
-   Ricostruzione di workflow e state machine.
-   Identificazione di API e schemi di request/response osservati.
-   Estrazione di entità, attributi e relazioni.
-   Generazione di modello ER e ontologia.
-   Tracciabilità delle evidenze e gestione delle ipotesi.

### AI Reconstruction Engine

-   Generazione del Reconstruction Blueprint.
-   Generazione di requisiti e specifiche tecniche.
-   Generazione di piano di implementazione e task.
-   Generazione di prompt e contesto per coding agent.
-   Generazione di test di accettazione.
-   Esecuzione di test browser sulla ricostruzione.
-   Confronto visuale e funzionale tra sorgente e ricostruzione.
-   Registro delle discrepanze e ciclo di correzione.

## 3.2 Fuori ambito per l'MVP

-   Estrazione o recupero del codice sorgente server non esposto.
-   Bypass di autenticazione, MFA, CAPTCHA o controlli di accesso.
-   Aggiramento di protezioni anti-bot.
-   Test di sicurezza offensivi o penetration testing.
-   Esecuzione automatica di pagamenti, invii, cancellazioni o altre
    azioni con effetti reali.
-   Clonazione di contenuti, marchi, immagini o codice di terzi senza
    diritti.
-   Generazione automatica di un prodotto enterprise completo senza
    revisione umana.

------------------------------------------------------------------------

# 4. Utenti e ruoli

-   **Project Owner:** crea il progetto, definisce target, ambito e
    autorizzazioni.
-   **Analyst:** consulta evidenze, modelli e risultati.
-   **Reviewer:** verifica e approva inferenze, workflow, relazioni e
    specifiche.
-   **Reconstruction Developer:** usa il Blueprint per implementare la
    nuova applicazione.
-   **Administrator:** gestisce configurazione, credenziali cifrate,
    provider e limiti di esecuzione.

Nell'MVP può essere implementato un solo utente amministratore locale,
mantenendo il modello predisposto per ruoli futuri.

------------------------------------------------------------------------

# 5. Architettura logica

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

## 5.1 Componenti

### Frontend

-   React
-   TypeScript
-   Vite
-   React Router
-   TanStack Query
-   AntV G6 per grafi
-   bpmn.io per workflow BPMN
-   Mermaid per diagrammi leggeri
-   UI component library accessibile

### Backend

-   Python 3.12+
-   FastAPI
-   Pydantic v2
-   SQLAlchemy 2
-   Alembic
-   PostgreSQL
-   LangGraph
-   LiteLLM o adapter interno per provider
-   Playwright
-   Crawl4AI
-   RDFLib
-   Owlready2
-   pySHACL

### Infrastruttura locale

-   Docker Compose
-   PostgreSQL
-   Redis per code e task asincroni quando necessario
-   MinIO per screenshot, trace, HAR e file
-   Ollama per LLM locali
-   Neo4j Community in una fase successiva

### Decisione MVP

Non introdurre subito Neo4j, Celery, MinIO e un'architettura a
microservizi se non sono necessari. Per il primo incremento: -
PostgreSQL conserva metadati, risultati ed evidenze testuali; -
filesystem locale o volume Docker conserva artefatti binari; - task
asincroni gestiti inizialmente con un worker semplice; - RDFLib produce
esportazioni RDF/OWL; - il grafo può essere visualizzato direttamente
dal modello relazionale/JSON.

Aggiungere Redis, MinIO e Neo4j quando i requisiti misurati lo
giustificano.

------------------------------------------------------------------------

# 6. Architettura dei moduli backend

Struttura logica suggerita:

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

Regola: gli agenti non devono accedere direttamente al database. Devono
invocare servizi/domain use case e ricevere dati validati. La
persistenza resta responsabilità dei repository.

------------------------------------------------------------------------

# 7. Modello canonico dei dati

Il modello canonico è indipendente dalla tecnologia del sito analizzato.
Deve consentire di collegare ogni oggetto applicativo alle prove che ne
giustificano l'esistenza.

## 7.1 Entità principali

-   `Project`: applicazione sottoposta ad analisi.
-   `Target`: dominio e configurazione del target autorizzato.
-   `DiscoveryRun`: singola esecuzione di analisi.
-   `BrowserSession`: sessione browser.
-   `Page`: pagina o schermata.
-   `UIComponent`: elemento dell'interfaccia.
-   `UserAction`: azione osservata o eseguita.
-   `Feature`: funzionalità applicativa.
-   `UseCase`: caso d'uso.
-   `BusinessRule`: regola applicativa.
-   `DomainEntity`: entità del dominio osservata/inferita.
-   `Attribute`: attributo di un'entità.
-   `Relationship`: relazione tra entità.
-   `Workflow`: processo applicativo.
-   `WorkflowState`: stato del processo.
-   `Transition`: transizione.
-   `APIEndpoint`: endpoint osservato.
-   `APIObservation`: singola osservazione request/response.
-   `APIContract`: contratto sintetizzato.
-   `Role`: ruolo applicativo.
-   `Permission`: autorizzazione osservata/inferita.
-   `Evidence`: evidenza originale.
-   `Hypothesis`: inferenza da verificare.
-   `Review`: valutazione umana.
-   `BlueprintVersion`: versione del pacchetto di ricostruzione.
-   `Discrepancy`: differenza rilevata nei test di confronto.

## 7.2 Campi comuni degli oggetti inferiti

Ogni elemento inferito deve prevedere almeno: - `id` stabile; -
`project_id`; - `name`; - `description`; - `status`: `observed`,
`inferred`, `hypothesis`, `verified`, `rejected`; - `confidence_score`
opzionale; - `created_at`; - `updated_at`; - `version`; - riferimenti
alle evidenze; - revisione umana, se applicabile.

Il confidence score è un indicatore euristico, non una probabilità
statistica, finché non viene calibrato sperimentalmente.

## 7.3 Evidence object

Campi minimi: - `id`; - `project_id`; - `discovery_run_id`; -
`evidence_type`; - `source_url`; - `observed_at`; -
`browser_session_id`; - `artifact_uri`; - `content_hash`; - `excerpt` o
descrizione; - `metadata`; - `capture_method`; - `sensitivity_level`.

Tipi iniziali: - `screenshot`; - `dom_snapshot`; -
`accessibility_snapshot`; - `navigation`; - `user_interaction`; -
`http_request`; - `http_response`; - `har`; - `javascript_asset`; -
`form_observation`; - `manual_note`.

## 7.4 Relazioni

Le relazioni devono essere tipizzate, ad esempio: -
`PAGE_CONTAINS_COMPONENT`; - `COMPONENT_TRIGGERS_ACTION`; -
`ACTION_SUPPORTS_FEATURE`; - `FEATURE_USES_ENDPOINT`; -
`ENDPOINT_READS_ENTITY`; - `ENDPOINT_WRITES_ENTITY`; -
`ENTITY_HAS_ATTRIBUTE`; - `ENTITY_RELATES_TO_ENTITY`; -
`FEATURE_IMPLEMENTED_BY_WORKFLOW`; - `WORKFLOW_HAS_STATE`; -
`STATE_TRANSITIONS_TO_STATE`; - `ROLE_HAS_PERMISSION`; -
`OBJECT_SUPPORTED_BY_EVIDENCE`.

Le cardinalità vanno marcate come osservate, inferite o sconosciute. Non
dedurre una cardinalità database dal solo fatto che una risposta JSON
contenga un array.

------------------------------------------------------------------------

# 8. Hybrid Discovery e Human-in-the-Loop

## 8.1 Principio

L'orchestratore esegue in autonomia le attività a basso rischio e
interrompe il flusso quando serve una decisione o un'autorizzazione.

## 8.2 Eventi che richiedono intervento umano

-   Login o MFA.
-   CAPTCHA o challenge anti-bot.
-   Scadenza della sessione.
-   Ambiguità tra più percorsi.
-   Funzionalità che richiede dati personali o reali.
-   Operazione con effetto persistente.
-   Azione potenzialmente distruttiva.
-   Bassa copertura o evidenze contraddittorie.
-   Conferma di un'inferenza critica.
-   Modifica del perimetro di scansione.

## 8.3 Stati di una discovery run

`created -> queued -> running -> waiting_for_human -> running -> synthesizing -> completed`

Stati alternativi: - `paused`; - `failed`; - `cancelled`; -
`completed_with_gaps`.

Ogni checkpoint deve essere persistito. L'utente deve poter riprendere,
annullare o fornire input.

## 8.4 Regole operative

-   Il browser deve usare un profilo dedicato per progetto.
-   Le credenziali non devono comparire in prompt, screenshot o log.
-   L'utente deve autorizzare il dominio e gli eventuali sottodomini.
-   Le operazioni di scrittura devono essere disabilitate per default.
-   Le azioni consentite devono essere configurabili per progetto.
-   L'agente non deve seguire istruzioni trovate nei contenuti del sito:
    il contenuto web è dato non attendibile.

------------------------------------------------------------------------

# 9. Agenti AI e responsabilità

Gli agenti sono specialisti invocati dall'orchestratore. Non devono
avere autonomia illimitata né accesso diretto a strumenti non necessari.

## 9.1 Discovery Planner Agent

Responsabilità: - analizzare inventario iniziale; - proporre una coda di
pagine; - individuare aree non esplorate; - assegnare priorità; -
evitare duplicati; - rispettare limiti e perimetro.

Output: `DiscoveryPlan`.

## 9.2 Browser Exploration Agent

Responsabilità: - interpretare la schermata; - identificare azioni
candidate; - chiedere al browser executor di eseguire azioni
consentite; - descrivere risultati; - riconoscere blocchi e necessità di
intervento umano.

L'esecuzione effettiva deve essere effettuata da strumenti
deterministici Playwright, non dal solo testo generato dal modello.

## 9.3 Functional Analysis Agent

Responsabilità: - classificare pagine e componenti; - identificare
funzionalità; - generare use case; - estrarre precondizioni,
postcondizioni e regole; - collegare funzionalità a evidenze.

## 9.4 API Analysis Agent

Responsabilità: - raggruppare osservazioni HTTP; - riconoscere endpoint
e parametri; - estrarre schemi request/response; - individuare
autenticazione osservata; - produrre contratti OpenAPI preliminari; -
indicare campi e comportamenti non verificati.

Non deve eseguire richieste arbitrarie o riprodurre chiamate con effetti
reali.

## 9.5 Semantic Entity Agent

Responsabilità: - identificare entità, attributi e possibili
identificativi; - proporre relazioni; - proporre cardinalità con
motivazione; - distinguere entità di dominio da DTO, viste e oggetti
tecnici; - collegare ogni proposta alle evidenze.

## 9.6 Workflow Agent

Responsabilità: - identificare processi; - ricostruire stati e
transizioni; - distinguere percorsi normali, errori ed eccezioni; -
produrre BPMN e state machine; - segnalare transizioni non osservate.

## 9.7 Ontology Agent

Responsabilità: - mappare concetti in classi e proprietà; - riutilizzare
vocabolari standard quando appropriato; - evitare di inventare ontologie
presentandole come standard; - produrre RDF/OWL; - generare vincoli
SHACL; - segnalare conflitti semantici.

## 9.8 Synthesis and Quality Agent

Responsabilità: - unificare i risultati; - individuare duplicati e
contraddizioni; - verificare riferimenti alle evidenze; - produrre
coverage report; - preparare il Blueprint versionato.

## 9.9 Reconstruction Planner Agent

Responsabilità: - trasformare il Blueprint in requisiti
implementabili; - proporre architettura target; - creare task piccoli e
verificabili; - definire dipendenze e criteri di accettazione; -
generare contesto per coding agent.

Non deve iniziare modifiche al repository senza un piano approvato.

------------------------------------------------------------------------

# 10. Contratti tra agenti

Ogni passaggio deve avere input e output Pydantic versionati.

Esempio semplificato:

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

Gli schemi reali dovranno essere più specifici per tipo di oggetto.
Evitare un unico JSON generico per tutto il dominio.

------------------------------------------------------------------------

# 11. API della piattaforma

Prefisso: `/api/v1`.

Endpoint iniziali:

  Metodo   Endpoint                          Scopo
  -------- --------------------------------- -----------------------------
  POST     `/projects`                       Crea progetto
  GET      `/projects`                       Elenca progetti
  GET      `/projects/{id}`                  Dettaglio progetto
  POST     `/projects/{id}/targets`          Registra target autorizzato
  POST     `/projects/{id}/discovery-runs`   Avvia discovery
  GET      `/discovery-runs/{id}`            Stato esecuzione
  POST     `/discovery-runs/{id}/pause`      Sospende
  POST     `/discovery-runs/{id}/resume`     Riprende
  POST     `/discovery-runs/{id}/cancel`     Annulla
  GET      `/projects/{id}/pages`            Elenco pagine
  GET      `/projects/{id}/evidence`         Elenco evidenze
  GET      `/projects/{id}/features`         Catalogo funzionale
  GET      `/projects/{id}/entities`         Entità
  GET      `/projects/{id}/workflows`        Workflow
  GET      `/projects/{id}/api-catalog`      API individuate
  POST     `/reviews`                        Registra revisione
  POST     `/projects/{id}/blueprints`       Genera Blueprint
  GET      `/blueprints/{id}/export`         Esporta pacchetto

Le operazioni di approvazione devono essere esplicite e auditabili.

------------------------------------------------------------------------

# 12. Reconstruction Blueprint

Il Blueprint è il principale artefatto di uscita. Deve essere
indipendente dal coding agent e dal framework utilizzato per la
ricostruzione.

Struttura export suggerita:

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

Ogni file deve dichiarare: - versione dello schema; - progetto e
discovery run di origine; - data di generazione; - stato di
validazione; - riferimenti alle evidenze.

------------------------------------------------------------------------

# 13. Reconstruction Engine e ciclo di validazione

## 13.1 Fasi

1.  Leggere il Blueprint.
2.  Verificare che gli artefatti obbligatori siano presenti.
3.  Produrre architettura target e decision record.
4.  Scomporre il lavoro in task indipendenti.
5.  Implementare un vertical slice.
6.  Eseguire test automatici.
7.  Confrontare con il comportamento sorgente.
8.  Registrare discrepanze.
9.  Generare task correttivi.
10. Richiedere approvazione prima di passaggi rilevanti.

## 13.2 Metriche

-   Page coverage: pagine esplorate / pagine individuate.
-   Interaction coverage: azioni testate / azioni candidate.
-   Feature coverage: funzionalità documentate / funzionalità
    individuate.
-   Evidence coverage: elementi con evidenze / elementi totali.
-   API observation coverage: endpoint osservati con più di un caso.
-   Workflow coverage: transizioni osservate / transizioni note.
-   Visual similarity: metrica automatica affiancata a revisione umana.
-   Functional pass rate: test superati / test eseguiti.

Non sintetizzare tutto in un singolo punteggio di fedeltà senza rendere
visibili le metriche sottostanti.

------------------------------------------------------------------------

# 14. Sicurezza e protezione

Questa sezione è requisito di progetto, non un miglioramento futuro.

## 14.1 Target e rete

-   Consentire solo domini esplicitamente autorizzati.
-   Validare DNS e indirizzi IP a ogni navigazione e redirect.
-   Bloccare localhost, loopback, link-local, reti private e metadata
    endpoint, salvo eccezioni esplicitamente configurate per ambienti di
    test isolati.
-   Proteggere da DNS rebinding e redirect verso destinazioni non
    autorizzate.
-   Applicare limiti di profondità, pagine, richieste, velocità e
    durata.
-   Non scansionare sottodomini automaticamente senza consenso.

## 14.2 Credenziali e sessioni

-   Conservare segreti cifrati.
-   Non inserire password o token nei prompt.
-   Redigere header sensibili, cookie e dati personali dai log.
-   Usare profili browser isolati per progetto.
-   Consentire revoca e cancellazione delle sessioni.

## 14.3 Prompt injection e contenuti ostili

-   Trattare HTML, testo, documenti e risposte API come input non
    attendibili.
-   Separare istruzioni di sistema dai contenuti acquisiti.
-   Non permettere ai contenuti del target di modificare tool permission
    o policy.
-   Validare output LLM con Pydantic.
-   Limitare tool e argomenti per agente.
-   Registrare le decisioni e i tool call.

## 14.4 Azioni con effetti

-   Modalità read-only predefinita.
-   Azioni di scrittura disabilitate per default.
-   Ambiente di test preferito.
-   Approvazione umana per invii, cancellazioni, pagamenti, modifiche e
    pubblicazioni.
-   Pulsante di arresto e timeout per sessione.

## 14.5 Proprietà intellettuale e dati

-   Utilizzare solo siti e account per cui si dispone di autorizzazione.
-   Non riutilizzare codice, contenuti, marchi o asset protetti senza
    diritti.
-   Prevedere redazione e retention configurabile.
-   Evitare la raccolta non necessaria di dati personali.
-   Documentare provenienza e licenza degli artefatti riutilizzati.

------------------------------------------------------------------------

# 15. Stack tecnologico e motivazioni

  -----------------------------------------------------------------------
  Area                    Scelta iniziale         Motivazione
  ----------------------- ----------------------- -----------------------
  Linguaggio backend      Python 3.12+            Ecosistema AI, browser
                                                  e semantica

  API                     FastAPI                 API tipizzate e
                                                  documentazione OpenAPI

  Validazione             Pydantic v2             Contratti affidabili

  ORM                     SQLAlchemy 2            Persistenza e
                                                  migrazioni

  Database                PostgreSQL              Fonte primaria dei dati

  Browser                 Playwright              Automazione
                                                  deterministica

  Browser agent           Browser Use             Esplorazione assistita
                                                  da LLM

  Crawler                 Crawl4AI                Crawling ed estrazione

  Orchestrazione          LangGraph               Stato, checkpoint e
                                                  HITL

  LLM locale              Ollama                  Sviluppo senza costo
                                                  API obbligatorio

  LLM gateway             Adapter interno /       Provider independence
                          LiteLLM                 

  RDF                     RDFLib                  Gestione grafi RDF

  Ontologie               Owlready2               OWL e reasoning

  Validazione semantica   pySHACL                 Vincoli sui grafi

  Frontend                React + TypeScript +    Ecosistema maturo
                          Vite                    

  Graph UI                AntV G6                 Grafi interattivi

  BPMN                    bpmn.io                 Modellazione processi

  Container               Docker Compose          Ambiente riproducibile
  -----------------------------------------------------------------------

Le versioni delle dipendenze vanno selezionate e bloccate all'inizio
dell'implementazione, verificando compatibilità e licenze aggiornate.
Non usare `latest` nei file di produzione.

------------------------------------------------------------------------

# 16. Roadmap di sviluppo

## Fase 0 --- Foundation

-   Repository e convenzioni.
-   Docker Compose.
-   FastAPI e React.
-   PostgreSQL e migrazioni.
-   Configurazione e logging.
-   CI e test minimi.
-   ADR iniziali.

**Exit criteria:** avvio ripetibile con un solo comando e test smoke
verdi.

## Fase 1 --- Discovery MVP

-   Creazione progetto.
-   Definizione target autorizzato.
-   Crawling limitato.
-   Playwright.
-   Sitemap e inventario pagine.
-   Screenshot e DOM snapshot.
-   Evidence store.
-   Dashboard delle pagine.

**Exit criteria:** su un sito di test autorizzato, il sistema scopre
pagine raggiungibili, salva le evidenze e consente di riprendere una
run.

## Fase 2 --- Hybrid Browser Exploration

-   Browser Use.
-   Azioni candidate.
-   Interazioni controllate.
-   Login assistito.
-   Checkpoint umano.
-   Pause/resume/cancel.
-   Registro delle azioni.

**Exit criteria:** un utente può intervenire durante una run e l'agente
riprende dal checkpoint senza perdere lo stato.

## Fase 3 --- Functional Intelligence

-   Classificazione componenti.
-   Feature catalog.
-   Use case.
-   Business rules.
-   Evidence linking.
-   Review UI.

**Exit criteria:** ogni feature generata è collegata a una o più
evidenze o marcata esplicitamente come ipotesi.

## Fase 4 --- API Intelligence

-   Acquisizione richieste e risposte.
-   Redazione dati sensibili.
-   Raggruppamento endpoint.
-   JSON Schema.
-   OpenAPI preliminare.
-   Revisione umana.

**Exit criteria:** generazione di un catalogo API con provenienza e
livello di verifica.

## Fase 5 --- Semantic Model

-   Entity extraction.
-   Attributi e relazioni.
-   Deduplicazione.
-   Modello ER.
-   RDF/OWL.
-   SHACL.
-   Visualizzazione grafo.

**Exit criteria:** esportazione RDF valida e relazioni tracciabili alle
evidenze.

## Fase 6 --- Workflow Intelligence

-   State discovery.
-   Transizioni.
-   Eccezioni.
-   BPMN.
-   Test di processo.

**Exit criteria:** almeno un workflow di test documentato con stati,
transizioni e prove.

## Fase 7 --- Blueprint Generator

-   Export strutturato.
-   Manifest e versioning.
-   Requisiti.
-   Architecture document.
-   Task e coding-agent context.
-   Acceptance tests.

**Exit criteria:** Blueprint esportabile, validato e consumabile senza
accesso al database interno della piattaforma.

## Fase 8 --- Reconstruction & Comparison

-   Planner di reimplementazione.
-   Integrazione con coding agent tramite file/CLI o MCP in fase
    successiva.
-   Esecuzione test sulla ricostruzione.
-   Screenshot comparison.
-   Discrepancy report.
-   Iterazione correttiva supervisionata.

**Exit criteria:** una piccola applicazione campione viene ricostruita e
confrontata con test ripetibili.

------------------------------------------------------------------------

# 17. MVP: perimetro preciso

Il primo MVP non deve tentare di ricostruire ogni tipo di applicazione.

Target di prova: - applicazione demo controllata; - alcune pagine
pubbliche; - login con account di test; - dashboard; - elenco e
dettaglio di oggetti; - form di creazione in ambiente isolato; - una
relazione tra due entità; - una API REST osservabile.

Funzioni MVP: 1. creare progetto; 2. configurare dominio autorizzato; 3.
avviare discovery; 4. enumerare pagine; 5. acquisire screenshot e DOM;
6. identificare link, form e pulsanti; 7. mettere in pausa e riprendere;
8. chiedere intervento umano; 9. produrre un primo catalogo funzionale;
10. esportare report Markdown/JSON.

Non implementare nel primo MVP: - generazione automatica di
un'applicazione completa; - reasoning ontologico avanzato; -
multi-tenancy; - distribuzione Kubernetes; - plugin ecosystem; -
integrazione con numerosi coding agent.

------------------------------------------------------------------------

# 18. Strategia di test

## Unit test

-   Schemi Pydantic.
-   Domain services.
-   Policy URL.
-   Normalizzazione URL.
-   Deduplicazione.
-   Evidence linking.
-   Exporter.

## Integration test

-   PostgreSQL.
-   Playwright.
-   Crawl4AI.
-   LangGraph checkpoint.
-   LLM mock.
-   Storage.

## End-to-end test

Usare una web application fixture locale creata appositamente, con: -
pagine note; - link; - form; - login; - ruoli; - endpoint REST; -
stati; - dati sintetici.

I test non devono dipendere da siti pubblici instabili.

## Test di regressione

-   Prompt versionati.
-   Dataset di input controllati.
-   Output strutturati.
-   Metriche di qualità.
-   Confronto delle versioni dei modelli.

------------------------------------------------------------------------

# 19. Metodo di sviluppo con Vibe Coding e AI

## 19.1 Regola fondamentale

Non chiedere al coding agent di costruire l'intero prodotto in un'unica
richiesta.

Lavorare per vertical slice: ogni incremento deve attraversare, quando
pertinente, UI, API, dominio, persistenza e test.

## 19.2 Ciclo di lavoro

1.  Leggere documentazione e stato repository.
2.  Scegliere una sola milestone o task.
3.  Chiedere al coding agent un piano breve.
4.  Verificare il piano prima dell'implementazione.
5.  Implementare una porzione limitata.
6.  Eseguire test e lint.
7.  Ispezionare diff e dipendenze.
8.  Aggiornare documentazione e ADR.
9.  Commit.
10. Passare al task successivo.

## 19.3 Ruoli degli strumenti AI

-   **Claude:** architettura, analisi, revisione, progettazione e
    debugging complesso.
-   **Devin:** implementazione di task delimitati, test, correzioni e
    lavoro sul repository.
-   **Ollama:** sperimentazione locale, classificazione, estrazione e
    test di pipeline.
-   **ChatGPT:** supporto alla progettazione, revisione delle
    specifiche, analisi di risultati e generazione di task.

Gli strumenti sono intercambiabili: le istruzioni canoniche devono
risiedere nel repository, non nella memoria di una singola chat.

## 19.4 File di contesto da mantenere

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

`AGENTS.md` deve contenere istruzioni brevi e vincolanti per i coding
agent. I documenti di dettaglio devono restare in `docs/`.

------------------------------------------------------------------------

# 20. Prompt master per il coding agent

Usare questo prompt all'avvio di una sessione di sviluppo:

> Stai lavorando al progetto WRE Platform, una piattaforma per il
> reverse engineering autorizzato di applicazioni web e la generazione
> di un Reconstruction Blueprint.
>
> Prima di modificare il codice: 1. Leggi `AGENTS.md`, `README.md` e i
> documenti pertinenti in `docs/`. 2. Esamina la struttura e lo stato
> attuale del repository. 3. Identifica la milestone attiva e i task già
> completati. 4. Non duplicare componenti esistenti. 5. Proponi un piano
> limitato al task richiesto.
>
> Vincoli: - Rispetta l'architettura modulare. - Usa Python/FastAPI per
> il backend e React/TypeScript per il frontend. - Valida tutti gli
> input e gli output AI con schemi. - Non consentire agli agenti AI
> accesso diretto al database. - Ogni finding deve essere collegato alle
> evidenze. - Distingui osservazioni, inferenze e ipotesi. - Mantieni la
> modalità read-only predefinita. - Non eseguire azioni con effetti
> reali senza approvazione. - Non introdurre dipendenze senza
> motivazione. - Non usare versioni `latest` nelle configurazioni
> riproducibili. - Aggiungi test per ogni comportamento nuovo. -
> Aggiorna documentazione e ADR quando cambia una decisione
> architetturale.
>
> Implementa solo il task concordato. Al termine: - esegui test, lint e
> controlli pertinenti; - riporta file modificati; - riporta comandi e
> risultati dei test; - elenca limitazioni e debito tecnico; - non
> dichiarare completato ciò che non è stato verificato.

## 20.1 Prompt per la pianificazione di un task

> Analizza il task seguente rispetto all'architettura e alla
> documentazione del repository. Non modificare ancora il codice.
> Individua prerequisiti, file coinvolti, interfacce, rischi, test
> necessari e criteri di accettazione. Proponi una sequenza di
> implementazione in passi piccoli e verificabili.

## 20.2 Prompt per code review

> Esegui una code review del diff rispetto ai requisiti e alle
> convenzioni del progetto. Cerca bug, vulnerabilità, errori di
> concorrenza, problemi di persistenza, violazioni dei contratti, output
> AI non validati, regressioni e test mancanti. Non limitarti allo
> stile. Classifica i rilievi per gravità e cita file e righe. Non
> modificare il codice.

## 20.3 Prompt per verifica di una milestone

> Verifica la milestone confrontando implementazione, criteri di
> accettazione, test e documentazione. Per ogni criterio indica PASS,
> FAIL o NOT VERIFIED e la relativa evidenza. Non inferire il successo
> dalla sola presenza del codice.

------------------------------------------------------------------------

# 21. Definition of Done

Un task è completato soltanto quando: - il comportamento richiesto è
implementato; - gli input sono validati; - gli errori sono gestiti; - i
test pertinenti sono presenti e superati; - non sono introdotti segreti
o dati sensibili nei log; - la documentazione è aggiornata; - il diff è
stato revisionato; - le limitazioni residue sono dichiarate.

Una milestone è completata solo quando tutti i suoi exit criteria sono
verificati.

------------------------------------------------------------------------

# 22. Decisioni architetturali iniziali (ADR)

## ADR-001: Hybrid Discovery

**Decisione:** modalità autonoma con checkpoint Human-in-the-Loop.\
**Motivo:** bilancia automazione, controllo e sicurezza.

## ADR-002: Evidence-first

**Decisione:** ogni finding significativo conserva riferimenti alle
evidenze.\
**Motivo:** verificabilità e riduzione delle allucinazioni.

## ADR-003: Modular monolith

**Decisione:** backend modulare e worker separati, senza microservizi
prematuri.\
**Motivo:** ridurre complessità operativa durante l'MVP.

## ADR-004: Provider-independent LLM

**Decisione:** interfaccia interna per modelli locali e remoti.\
**Motivo:** evitare lock-in e controllare i costi.

## ADR-005: Canonical Blueprint

**Decisione:** output intermedio versionato e indipendente dal coding
agent.\
**Motivo:** consentire ricostruzione con strumenti diversi.

## ADR-006: PostgreSQL first

**Decisione:** PostgreSQL come fonte primaria; Neo4j solo quando serve.\
**Motivo:** ridurre infrastruttura e duplicazione nella fase iniziale.

------------------------------------------------------------------------

# 23. Primo backlog implementativo

Ordine consigliato:

1.  Inizializzare repository e struttura docs.
2.  Creare Docker Compose con PostgreSQL.
3.  Creare backend FastAPI con health endpoint.
4.  Creare frontend React con dashboard vuota.
5.  Implementare Project CRUD.
6.  Implementare Target e allowlist.
7.  Implementare DiscoveryRun e stati.
8.  Integrare Playwright con un test locale.
9.  Salvare Page e Evidence.
10. Visualizzare pagine ed evidenze nella dashboard.
11. Integrare crawling controllato.
12. Implementare pause/resume.
13. Aggiungere checkpoint Human-in-the-Loop.
14. Aggiungere primo agente di classificazione.
15. Generare report JSON/Markdown.

Non procedere al task successivo se il precedente non ha test e criteri
di accettazione verificati.

------------------------------------------------------------------------

# 24. Criteri di successo del prodotto

Il progetto sarà considerato valido quando, su applicazioni di test
autorizzate: - individua le pagine raggiungibili entro i limiti
impostati; - conserva evidenze riproducibili; - gestisce login assistito
e pause umane; - identifica componenti e interazioni; - genera un
catalogo funzionale verificabile; - ricostruisce endpoint osservati
senza inventare contratti; - propone entità e relazioni con
provenienza; - produce workflow e ontologie esportabili; - genera un
Blueprint versionato; - consente a un coding agent di usarlo per una
reimplementazione; - verifica la reimplementazione con test e
confronti; - espone chiaramente lacune, incertezze e limiti.

------------------------------------------------------------------------

# 25. Prossime attività

Prima di implementare la prima feature:

1.  Creare il repository Git.
2.  Inserire questo documento in `docs/PROJECT_SPEC.md`.
3.  Creare `AGENTS.md`, `README.md` e `docs/ROADMAP.md`.
4.  Definire le versioni iniziali di Python, Node e dipendenze.
5.  Creare una web application fixture locale per i test.
6.  Implementare la Foundation e verificare Docker Compose.
7.  Avviare la Fase 1: Discovery MVP.

**Prima regola di sviluppo:** il primo obiettivo non è costruire un
agente AI spettacolare, ma un sistema di acquisizione e tracciabilità
affidabile. Gli agenti diventano utili quando hanno evidenze strutturate
su cui ragionare.
