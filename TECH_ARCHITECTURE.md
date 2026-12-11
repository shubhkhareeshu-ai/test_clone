# TECHNICAL ARCHITECTURE BLUEPRINT v1.1
# Autonomous AI Media Studio
### Self-Learning, Research-Driven & Multi-Channel Growth Operating System

**Document Version:** 1.1 (Aligned with PRD v2.3 — Phase 1 + Phase 2 Unified Scope)  
**Based on:** PRD v2.3  
**Architecture Style:** Modular Monolith + Asynchronous Workers  
**Backend:** Python / FastAPI  
**Frontend:** React / TypeScript (Vite)  
**Primary Database:** PostgreSQL + pgvector  
**Queue and Coordination:** Redis  
**Media Processing:** FFmpeg + faster-whisper (Word Alignment)  
**Storage:** S3-Compatible Object Storage (MinIO local / R2 or S3 for public signed IG ingestion)  
**Initial Deployment:** Docker Compose  
**Initial Platforms:** YouTube (Long-Form + Shorts) & Instagram (Reels) — Multi-Channel

---

# 1. ARCHITECTURE OBJECTIVES

## 1.1 Primary Objective

Build a reliable, extensible and evidence-driven AI Media Operating System that can:

1. Continuously research the external content ecosystem.
2. Maintain structured knowledge for each channel.
3. Generate original and research-backed content.
4. Automate media production.
5. Publish approved content.
6. Collect and analyse performance data.
7. Learn from internal and external evidence.
8. Improve future content strategies through controlled experimentation.

## 1.2 Architecture Principles

The architecture follows these principles:

**1. Separation of Intelligence and Execution**

AI agents make recommendations and produce structured outputs. The Workflow Engine decides when and how those outputs are executed.

**2. Database as the Source of Truth**

PostgreSQL stores durable application state. Redis is not the authoritative record of workflow completion, approvals or publishing status.

**3. Asynchronous by Default**

Video generation, research ingestion, analytics collection, rendering and publishing must execute as background jobs.

**4. Provider Independence**

LLM, search, image, video, TTS and social integrations must be replaceable through provider adapters.

**5. Evidence Before Learning**

No strategy rule becomes validated merely because an AI model generated it.

**6. Human Approval for High-Impact Actions**

Security, permissions, channel identity and irreversible actions cannot be modified by autonomous learning.

**7. Recoverability**

Every important operation must have a durable state, retry policy and recovery strategy.

**8. Channel Isolation**

Each channel must have independent Brand DNA, strategy, memory and performance history.

---

# 2. HIGH-LEVEL SYSTEM ARCHITECTURE

## 2.1 Main Architecture Diagram

```mermaid
flowchart TB
    U[User / Dashboard]

    subgraph APP[Application Layer]
        API[FastAPI Application]
        AUTH[Authentication and RBAC]
        CHANNEL[Channel Management]
        APPROVAL[Approval Manager]
        CONTENT[Content Management]
    end

    subgraph ORCH[Orchestration Layer]
        WF[Durable Workflow Engine]
        EVENT[Event and Outbox Manager]
        SCHED[Scheduler]
        POLICY[Policy and Permission Engine]
    end

    subgraph INTEL[Intelligence Engine]
        SOURCE[Source Registry]
        INGEST[Ingestion Workers]
        TREND[Trend and Competitor Analysis]
        KNOW[Knowledge Extraction and Validation]
        RESEARCH[Research Engine]
    end

    subgraph PROD[Production Engine]
        STRATEGY[Strategy Agent]
        SCRIPT[Script and Storytelling Agents]
        SCENE[Scene Planner]
        MEDIA[Media Generation Workers]
        EDIT[Editing and Rendering]
        QA[Quality Assurance]
        PUBLISH[Publishing Adapters]
    end

    subgraph LEARN[Learning Engine]
        ANALYTICS[Analytics Collector]
        DIAG[Performance Diagnosis]
        EXP[Experiment Engine]
        MEMORY[Memory and Strategy Evolution]
    end

    subgraph DATA[Persistence Layer]
        PG[(PostgreSQL + pgvector)]
        REDIS[(Redis)]
        OBJ[(Object Storage)]
    end

    subgraph EXT[External Providers]
        LLM[LLM Providers]
        SEARCH[Search and Research Providers]
        TTS[TTS Providers]
        IMAGE[Image, Stock & AI Video Providers]
        YT[YouTube APIs]
        IG[Instagram Graph API]
    end

    U --> API
    API --> AUTH
    API --> CHANNEL
    API --> APPROVAL
    API --> CONTENT

    API --> WF
    WF --> EVENT
    SCHED --> WF
    POLICY --> WF

    WF --> INTEL
    WF --> PROD
    WF --> LEARN

    SOURCE --> INGEST
    INGEST --> SEARCH
    INGEST --> KNOW
    KNOW --> TREND
    KNOW --> RESEARCH

    STRATEGY --> LLM
    SCRIPT --> LLM
    RESEARCH --> SEARCH
    MEDIA --> TTS
    MEDIA --> IMAGE
    EDIT --> OBJ
    PUBLISH --> YT
    PUBLISH --> IG

    ANALYTICS --> YT
    ANALYTICS --> IG
    ANALYTICS --> DIAG
    DIAG --> EXP
    EXP --> MEMORY

    APP --> PG
    ORCH --> PG
    INTEL --> PG
    PROD --> PG
    LEARN --> PG

    WF --> REDIS
    INGEST --> REDIS
    MEDIA --> REDIS

    PROD --> OBJ
    INTEL --> OBJ
```

## 2.2 Architecture Style

Use a **Modular Monolith with Independently Scalable Background Workers**.

Do not begin with 15–20 microservices.

Initial deployment should contain:

- One FastAPI application.
- One workflow scheduler process.
- One or more general background workers.
- Dedicated media rendering workers.
- Dedicated intelligence ingestion workers.
- PostgreSQL.
- Redis.
- Object storage.

Modules must have clear interfaces so they can be extracted into separate services later.

## 2.3 Main System Components

| Component | Responsibility |
|---|---|
| Frontend | User interface and management |
| API Layer | Authentication and application APIs |
| Workflow Engine | Durable execution and recovery |
| Scheduler | Recurring intelligence and analytics jobs |
| Agent Runtime | Structured AI task execution |
| Intelligence Engine | External information acquisition |
| Research Engine | Evidence-backed research |
| Production Engine | Video creation |
| Publishing Engine | Platform integrations |
| Analytics Engine | Performance data |
| Learning Engine | Experiments and strategy evolution |
| Memory Service | Knowledge and experience retrieval |
| Policy Engine | Permissions and approval enforcement |
| Storage Service | Media and document storage |

---

# 3. TECHNOLOGY STACK

## 3.1 Frontend

| Technology | Purpose |
|---|---|
| React | UI |
| TypeScript | Type safety |
| Vite | Development and build |
| Tailwind CSS | Styling |
| React Router | Navigation |
| TanStack Query | Server state and API caching |
| Zustand | Lightweight client state |
| React Flow | Future workflow visualisation |

## 3.2 Backend

| Technology | Purpose |
|---|---|
| Python | Core application language |
| FastAPI | REST API |
| Pydantic | Request and agent output validation |
| SQLAlchemy 2.x | ORM |
| Alembic | Database migrations |
| httpx | External HTTP clients |
| Pydantic Settings | Configuration management |

## 3.3 Data Infrastructure

| Technology | Purpose |
|---|---|
| PostgreSQL | Primary database |
| pgvector | Semantic search |
| Redis | Queue, pub/sub telemetry and coordination |
| S3-compatible storage | Media, thumbnails and research artifacts |
| FFmpeg + ffprobe | Media processing and technical validation |
| faster-whisper | Word-level timestamp alignment for captions & beat-sync edits |

## 3.4 Initial Deployment

- Docker Compose.
- Separate application and worker containers.
- PostgreSQL volume and backups.
- Redis with persistence configured according to recovery requirements.
- S3-compatible object storage.
- Reverse proxy with HTTPS.
- Environment-based secrets.
- Centralised application logging.

## 3.5 Important Technology Decision

Do not use Redis as the only durable workflow store.

Redis can lose, expire or redeliver messages depending on configuration and failures. PostgreSQL must retain workflow states, step outcomes, approval states and important events.

---

# 4. BACKEND PROJECT STRUCTURE

Recommended initial repository:

```text
autonomous-media-studio/
│
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   ├── components/
│   │   ├── features/
│   │   │   ├── channels/
│   │   │   ├── intelligence/
│   │   │   ├── research/
│   │   │   ├── content/
│   │   │   ├── production/
│   │   │   ├── publishing/
│   │   │   ├── analytics/
│   │   │   ├── learning/
│   │   │   └── workflows/
│   │   ├── hooks/
│   │   ├── services/
│   │   ├── stores/
│   │   └── types/
│   └── package.json
│
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   │
│   │   ├── api/
│   │   │   ├── v1/
│   │   │   └── dependencies.py
│   │   │
│   │   ├── core/
│   │   │   ├── security.py
│   │   │   ├── permissions.py
│   │   │   ├── exceptions.py
│   │   │   ├── logging.py
│   │   │   └── idempotency.py
│   │   │
│   │   ├── modules/
│   │   │   ├── users/
│   │   │   ├── channels/
│   │   │   ├── brand_dna/
│   │   │   ├── intelligence/
│   │   │   ├── research/
│   │   │   ├── opportunities/
│   │   │   ├── strategy/
│   │   │   ├── content/
│   │   │   ├── production/
│   │   │   ├── quality/
│   │   │   ├── publishing/
│   │   │   ├── analytics/
│   │   │   ├── learning/
│   │   │   ├── memory/
│   │   │   ├── workflows/
│   │   │   ├── approvals/
│   │   │   ├── providers/
│   │   │   ├── billing_usage/
│   │   │   └── notifications/
│   │   │
│   │   ├── agents/
│   │   │   ├── base.py
│   │   │   ├── registry.py
│   │   │   ├── contracts/
│   │   │   ├── intelligence/
│   │   │   ├── research/
│   │   │   ├── creative/
│   │   │   ├── production/
│   │   │   │   ├── supervisor.py
│   │   │   │   ├── voiceover_agent.py
│   │   │   │   ├── image_agent.py
│   │   │   │   ├── stock_clips_agent.py
│   │   │   │   ├── ai_video_agent.py
│   │   │   │   ├── viral_editing_guide_agent.py
│   │   │   │   ├── editing_agent.py
│   │   │   │   ├── packaging_agent.py
│   │   │   │   └── shorts_repurposer_agent.py
│   │   │   └── learning/
│   │   │
│   │   ├── orchestration/
│   │   │   ├── engine.py
│   │   │   ├── scheduler.py
│   │   │   ├── dispatcher.py
│   │   │   ├── state_machine.py
│   │   │   ├── recovery.py
│   │   │   ├── event_bus.py
│   │   │   └── outbox.py
│   │   │
│   │   ├── workers/
│   │   │   ├── general_worker.py
│   │   │   ├── intelligence_worker.py
│   │   │   ├── media_worker.py
│   │   │   └── analytics_worker.py
│   │   │
│   │   ├── integrations/
│   │   │   ├── youtube/
│   │   │   ├── instagram/
│   │   │   ├── llm/
│   │   │   ├── search/
│   │   │   ├── tts/
│   │   │   ├── stock/
│   │   │   ├── image/
│   │   │   └── video/
│   │   │
│   │   ├── storage/
│   │   └── utils/
│   │
│   ├── migrations/
│   ├── tests/
│   └── pyproject.toml
│
├── infrastructure/
│   ├── docker/
│   ├── nginx/
│   ├── scripts/
│   └── monitoring/
│
├── docs/
│   ├── architecture/
│   ├── api/
│   ├── database/
│   └── decisions/
│
├── docker-compose.yml
├── .env.example
└── README.md
```

Each module should own its business logic and database access patterns. Avoid placing all business logic inside API route files.

---

# 5. DATABASE ARCHITECTURE

## 5.1 Database Design Rules

1. PostgreSQL is the authoritative data store.
2. Every channel-owned record must carry a channel reference where applicable.
3. Every content job must record the versions of Brand DNA and strategy it used.
4. External knowledge must preserve source provenance.
5. Important AI decisions must have auditable records.
6. Workflow state changes must be durable.
7. Media files must be stored in object storage, not directly inside database rows.
8. JSONB must be used for genuinely variable provider payloads, not as a substitute for relational design.

## 5.2 Core Entity Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ WORKSPACES : owns
    WORKSPACES ||--o{ CHANNELS : contains

    CHANNELS ||--o{ BRAND_DNA_VERSIONS : has
    CHANNELS ||--o{ STRATEGY_VERSIONS : has
    CHANNELS ||--o{ CONTENT_JOBS : creates
    CHANNELS ||--o{ INTELLIGENCE_SOURCES : monitors

    INTELLIGENCE_SOURCES ||--o{ SOURCE_FETCH_RUNS : produces
    SOURCE_FETCH_RUNS ||--o{ EXTERNAL_CONTENT_ITEMS : retrieves
    EXTERNAL_CONTENT_ITEMS ||--o{ KNOWLEDGE_EVIDENCE : supports
    KNOWLEDGE_ITEMS ||--o{ KNOWLEDGE_EVIDENCE : has

    CONTENT_JOBS ||--o{ RESEARCH_DOSSIERS : uses
    RESEARCH_DOSSIERS ||--o{ RESEARCH_CLAIMS : contains
    CONTENT_JOBS ||--o{ SCRIPT_VERSIONS : generates
    CONTENT_JOBS ||--o{ SCENES : contains
    SCENES ||--o{ MEDIA_ASSETS : uses

    CONTENT_JOBS ||--o{ WORKFLOW_RUNS : executes
    WORKFLOW_RUNS ||--o{ WORKFLOW_STEPS : contains
    WORKFLOW_RUNS ||--o{ WORKFLOW_EVENTS : records

    CONTENT_JOBS ||--o{ APPROVALS : requires
    CONTENT_JOBS ||--o{ PUBLISHING_RECORDS : publishes
    CONTENT_JOBS ||--o{ ANALYTICS_SNAPSHOTS : measures

    CHANNELS ||--o{ LEARNING_RECORDS : learns
    LEARNING_RECORDS ||--o{ EXPERIMENTS : proposes
    EXPERIMENTS ||--o{ EXPERIMENT_RESULTS : produces

    CHANNELS ||--o{ MEMORY_ITEMS : maintains
    MEMORY_ITEMS ||--o{ MEMORY_EVIDENCE : supported_by
```

This is a logical relationship diagram. The implementation must also define unique constraints, deletion policies and indexes.

## 5.3 Core Database Tables

### Identity

**users**
- id UUID PK
- email
- password_hash or external_identity_reference
- status
- created_at

**workspaces**
- id UUID PK
- owner_user_id FK
- name
- status
- created_at

**workspace_members**
- id UUID PK
- workspace_id FK
- user_id FK
- role
- created_at

**channels**
- id UUID PK
- workspace_id FK
- name
- primary_platform_group
- current_genre
- approval_policies JSONB (independent toggles for `longform_5m`, `derived_short`, `standalone_short`)
- schedule_config JSONB
- daily_budget_usd
- status
- created_at

### Channel Configuration

**brand_dna_versions**
- id UUID PK
- channel_id FK
- version_number
- genre_topic
- profile JSONB
- effective_from
- created_by
- created_at

**strategy_versions**
- id UUID PK
- channel_id FK
- version_number
- strategy JSONB
- origin_learning_id nullable
- approval_status
- created_at

Only one active strategy version should exist per channel.

### Intelligence

**intelligence_sources**
- id UUID PK
- channel_id nullable
- workspace_id FK
- name
- source_type
- source_url
- access_method
- reliability_score
- monitoring_interval
- status
- last_fetched_at
- created_at

**source_fetch_runs**
- id UUID PK
- source_id FK
- started_at
- completed_at
- status
- error_code
- items_fetched
- items_processed

**external_content_items**
- id UUID PK
- source_id FK
- source_fetch_run_id FK
- external_id
- canonical_url
- title
- published_at
- fetched_at
- content_hash
- extracted_text_location
- metadata JSONB

Unique constraint: source_id + external_id, when an external identifier exists.

**knowledge_items**
- id UUID PK
- scope_channel_id nullable
- category
- claim_text
- knowledge_type
- confidence
- verification_status
- relevance_score
- review_at
- expires_at
- created_at

**knowledge_evidence**
- id UUID PK
- knowledge_item_id FK
- external_content_item_id FK nullable
- research_claim_id FK nullable
- evidence_type
- relevance
- created_at

A knowledge item must have at least one valid evidence reference or an explicit unsupported-hypothesis classification.

### Research and Content

**content_opportunities**
- id UUID PK
- channel_id FK
- topic
- category
- opportunity_score
- score_breakdown JSONB
- evidence JSONB
- status
- created_at

**content_jobs**
- id UUID PK
- channel_id FK
- opportunity_id FK nullable
- parent_job_id FK nullable (self-FK linking Derived Shorts back to 5-min Master job)
- brand_dna_version_id FK
- strategy_version_id FK
- stream_type (`longform_5m | derived_short | standalone_short`)
- input_mode (`ai_opportunity | user_concept`)
- user_concept_prompt nullable
- title
- format
- status
- created_at

**research_dossiers**
- id UUID PK
- content_job_id FK
- version_number
- research_summary
- status
- created_at

**research_claims**
- id UUID PK
- research_dossier_id FK
- claim_text
- claim_type
- verification_status
- confidence
- created_at

**research_sources**
- id UUID PK
- research_claim_id FK
- source_url
- source_title
- source_date
- accessed_at
- evidence_note

**script_versions**
- id UUID PK
- content_job_id FK
- version_number
- script_content
- status
- created_at

**scenes**
- id UUID PK
- content_job_id FK
- scene_number
- narration_text
- visual_description
- estimated_duration
- status

### Media

**media_assets**
- id UUID PK
- content_job_id FK
- scene_id FK nullable
- provider
- asset_type
- object_key
- mime_type
- checksum
- duration
- rights_status
- metadata JSONB
- created_at

**render_jobs**
- id UUID PK
- content_job_id FK
- timeline_edl_version_id FK
- render_version
- output_asset_id FK nullable
- status
- error
- created_at

**timeline_edl_versions**
- id UUID PK
- content_job_id FK
- version_number
- edl_blueprint JSONB (Viral Editing Guide output: cuts, motion, SFX, BGM, caption styles)
- word_timestamps_uri
- created_at

**publishing_packages**
- id UUID PK
- content_job_id FK
- version_number
- thumbnail_asset_id FK nullable
- seo_title
- post_caption
- tags JSONB
- hashtags JSONB
- created_at

### Workflow

**workflow_definitions**
- id UUID PK
- name
- version
- definition JSONB
- status

**workflow_runs**
- id UUID PK
- workflow_definition_id FK
- content_job_id FK nullable
- status
- current_step
- started_at
- completed_at
- correlation_id

**workflow_steps**
- id UUID PK
- workflow_run_id FK
- step_key
- attempt_number
- status
- input_reference JSONB
- output_reference JSONB
- idempotency_key
- started_at
- completed_at
- error JSONB

**workflow_events**
- id UUID PK
- workflow_run_id FK
- workflow_step_id FK nullable
- event_type
- payload JSONB
- created_at

**outbox_events**
- id UUID PK
- event_type
- aggregate_id
- payload JSONB
- status
- created_at
- published_at

**agent_runs**
- id UUID PK
- workflow_step_id FK
- content_job_id FK nullable
- agent_id
- agent_version
- input_hash
- output_summary JSONB
- token_usage JSONB
- duration_ms
- status
- created_at

**approvals**
- id UUID PK
- content_job_id FK
- content_version_ref
- approval_stage (`topic | script | final_video | strategy`)
- decision (`PENDING | APPROVED | REJECTED`)
- reviewer_user_id FK nullable
- feedback_notes
- decided_at nullable

### Publishing and Analytics

**connected_accounts**
- id UUID PK
- workspace_id FK
- channel_id FK
- platform (`youtube | instagram`)
- external_account_id
- encrypted_credentials
- token_expires_at
- daily_quota_used
- quota_reset_at
- status

**publishing_records**
- id UUID PK
- content_job_id FK
- connected_account_id FK
- platform
- platform_content_id
- status
- scheduled_at
- published_at
- permalink
- last_error

**metric_definitions**
- id UUID PK
- platform
- metric_name
- definition_version
- unit
- description

**analytics_snapshots**
- id UUID PK
- content_job_id FK
- publishing_record_id FK
- metric_definition_id FK
- metric_value
- measurement_period
- observed_at
- data_status
- source_payload JSONB

### Learning and Memory

**learning_records**
- id UUID PK
- channel_id FK
- learning_type
- observation
- hypothesis
- evidence JSONB
- confidence
- status
- proposed_change JSONB
- created_at

**experiments**
- id UUID PK
- learning_record_id FK
- channel_id FK
- hypothesis
- primary_metric
- secondary_metrics JSONB
- baseline_definition JSONB
- success_criteria JSONB
- status
- started_at
- completed_at

**experiment_results**
- id UUID PK
- experiment_id FK
- content_job_id FK
- measured_values JSONB
- evaluation
- notes
- created_at

**memory_items**
- id UUID PK
- channel_id FK nullable
- memory_type
- content
- embedding vector
- confidence
- status
- source_reference JSONB
- version
- review_at
- created_at

**memory_evidence**
- id UUID PK
- memory_item_id FK
- evidence_type
- evidence_reference
- created_at

### Platform Operations and Cost

**provider_usage**
- id UUID PK
- content_job_id FK nullable
- agent_run_id FK nullable
- provider_id
- model_or_tier
- operation
- input_units
- output_units
- estimated_cost_usd
- actual_cost_usd nullable
- created_at

**notifications**
- id UUID PK
- workspace_id FK
- channel_id FK nullable
- category
- severity
- message
- payload JSONB
- read_at nullable
- created_at

**audit_logs**
- id UUID PK
- actor_type (`user | agent | system`)
- actor_id
- action
- resource_type
- resource_id
- details JSONB
- created_at

## 5.4 Database Constraints and Indexes

Mandatory implementation rules:

- UUID primary keys.
- Foreign keys on all relational references.
- Unique channel/version combinations.
- Unique workflow run and step keys where appropriate.
- Unique idempotency keys for side-effect operations.
- Index channel_id + created_at on channel-owned history.
- Index status + created_at on workflow queues.
- Index source_id + fetched_at on ingestion records.
- Vector indexes only after selecting and testing the embedding model and retrieval workload.
- Partial indexes for active records where useful.
- Use soft deletion only where historical retention is required.
- Do not soft-delete secrets as a substitute for revocation.

PostgreSQL migrations must be version-controlled through Alembic.

---

# 6. WORKFLOW ENGINE DESIGN

## 6.1 Why a Custom Workflow Engine?

The product requires:
- Conditional execution.
- Parallel jobs.
- Checkpoints.
- Retries.
- Pause and resume.
- Approval gates.
- Recovery.
- Idempotency.
- Execution history.

A simple background task queue is not enough.

The queue transports work. The Workflow Engine owns the durable state and execution rules.

## 6.2 Workflow Execution Model

Each workflow consists of:

1. Workflow Definition.
2. Workflow Run.
3. Workflow Steps.
4. Dependencies.
5. Execution Attempts.
6. Workflow Events.
7. Output References.

## 6.3 State Machine

```mermaid
stateDiagram-v2
    [*] --> PENDING
    PENDING --> READY
    READY --> RUNNING
    RUNNING --> SUCCEEDED
    RUNNING --> RETRY_WAIT
    RETRY_WAIT --> READY
    RUNNING --> FAILED
    RUNNING --> BLOCKED
    BLOCKED --> READY
    READY --> PAUSED
    PAUSED --> READY
    READY --> CANCELLED
    RUNNING --> CANCELLED
    SUCCEEDED --> [*]
    FAILED --> [*]
    CANCELLED --> [*]
```

Additional rules:

- BLOCKED means a dependency or approval is unresolved.
- PAUSED means execution has intentionally stopped.
- RETRY_WAIT means the step is eligible for a future retry.
- FAILED means retry policy is exhausted or the error is non-retryable.
- CANCELLED means no further execution is allowed.

## 6.4 Execution Algorithm

1. Workflow is created in PostgreSQL.
2. Workflow steps and dependencies are stored.
3. Ready steps are identified.
4. A dispatcher claims a step using a database transaction and lease.
5. A queue message is created through the outbox mechanism.
6. Worker receives the message.
7. Worker verifies that the step is still eligible.
8. Worker executes the step.
9. Result is persisted.
10. Workflow events are recorded.
11. Dependent steps are made READY.
12. Workflow completion is evaluated.

## 6.5 Outbox Pattern

Do not update a database row and separately publish a queue message without coordination.

Use a transactional outbox:

- Update workflow state.
- Insert an outbox event.
- Commit both in one database transaction.
- An outbox dispatcher publishes the event.
- Mark the event as published.

This avoids a common failure where database state changes but the corresponding job message is lost.

## 6.6 Worker Lease

Every claimed step must have:
- Worker ID.
- Lease expiry.
- Attempt number.
- Heartbeat timestamp.

If the worker disappears and the lease expires, the recovery process can reclaim eligible work.

## 6.7 Retry Policy

Suggested initial defaults:

| Error | Action |
|---|---|
| Network timeout | Retry |
| HTTP 429 | Respect Retry-After and backoff |
| Temporary HTTP 5xx | Retry |
| Invalid input | Fail |
| Permission denied | Block and notify |
| Provider quota exhausted | Delay or pause |
| Invalid media output | Retry or fallback |
| User approval required | Block |
| Unknown error | Limited retry, then manual review |

Retry counts and backoff must be configurable per provider and operation.

## 6.8 Idempotency and External Side Effects

Exactly-once execution across arbitrary external APIs cannot be assumed.

The system should provide effectively-once behaviour wherever possible.

For each side-effect operation:

- Generate a stable idempotency key.
- Store operation intent before execution.
- Store external request identifiers.
- Record success or uncertain outcome.
- Reconcile uncertain outcomes before retrying.

Example: If a publishing request times out after the platform may have accepted it, do not blindly publish again. First reconcile using the external platform record or upload identifier.

## 6.9 Workflow Definition Format

Example:

```json
{
  "workflow": "video_production_pipeline",
  "version": 2,
  "steps": [
    { "key": "research", "agent": "research_agent", "depends_on": [] },
    { "key": "script", "agent": "script_agent", "depends_on": ["research"] },
    { "key": "scene_plan", "agent": "scene_planning_agent", "depends_on": ["script"] },
    { "key": "voiceover", "agent": "voiceover_agent", "depends_on": ["scene_plan"] },
    { "key": "visuals_stock", "agent": "stock_clips_agent", "depends_on": ["scene_plan"] },
    { "key": "visuals_image", "agent": "image_agent", "depends_on": ["scene_plan"] },
    { "key": "visuals_ai_video", "agent": "ai_video_agent", "depends_on": ["scene_plan"] },
    { "key": "media_supervise", "agent": "media_production_supervisor", "depends_on": ["voiceover", "visuals_stock", "visuals_image", "visuals_ai_video"] },
    { "key": "viral_edl", "agent": "viral_editing_guide_agent", "depends_on": ["media_supervise"] },
    { "key": "render", "agent": "editing_agent", "depends_on": ["viral_edl"] },
    { "key": "packaging", "agent": "packaging_agent", "depends_on": ["render"] },
    { "key": "quality", "agent": "qa_agent", "depends_on": ["packaging"] },
    { "key": "repurpose_shorts", "agent": "shorts_repurposer_agent", "depends_on": ["quality"], "condition": "stream_type == 'longform_5m'" },
    { "key": "approval", "type": "human_approval", "depends_on": ["quality"], "condition": "approval_policy == 'approval_required'" },
    { "key": "publish", "agent": "publishing_agent", "depends_on": ["approval"] }
  ]
}
```

The engine must validate definitions before activation.

Workflow definitions must be versioned. Existing workflow runs must continue using the version with which they started unless an explicit migration is performed.

---

# 7. AGENT RUNTIME ARCHITECTURE

## 7.1 Agent Design Principle

An agent is a constrained task executor, not an unrestricted autonomous process.

The agent:
- Receives a validated task.
- Retrieves permitted context.
- Uses authorised tools.
- Produces structured output.
- Returns control to the Workflow Engine.

The agent cannot directly publish content, change permissions or bypass approvals.

## 7.2 Base Agent Contract

Every agent must implement:

```python
class AgentContract:
    agent_id: str
    agent_version: str

    async def execute(
        self,
        task_input,
        execution_context
    ):
        raise NotImplementedError
```

The runtime must additionally enforce:
- Input validation.
- Output validation.
- Tool permissions.
- Memory scope.
- Timeout.
- Retry classification.
- Token and cost limits.
- Audit logging.

## 7.3 Agent Execution Flow

```mermaid
flowchart TD
    A[Workflow Engine creates task]
    B[Validate input schema]
    C[Check agent permissions]
    D[Retrieve permitted memory]
    E[Execute agent]
    F[Validate output schema]
    G{Output valid?}
    H[Persist result]
    I[Retry or fail]
    J[Return result to workflow]

    A --> B --> C --> D --> E --> F --> G
    G -->|Yes| H --> J
    G -->|No| I
```

## 7.4 Agent Contracts

### Research Agent

Input:
- Topic.
- Channel profile.
- Research scope.
- Source requirements.

Output:
- Research dossier ID.
- Claims.
- Sources.
- Contradictions.
- Unverified claims.
- Confidence assessment.

Permissions:
- Search and research tools.
- Research memory.
- No publishing access.

### Script Agent

Input:
- Research dossier.
- Brand DNA version.
- Strategy version.
- Target duration.
- Format.

Output:
- Script version.
- Hook.
- Narrative structure.
- Narration.
- Claim references.

Permissions:
- Research retrieval.
- Storytelling memory.
- Script creation.

### Media Production Supervisor (`media_production_supervisor`)

Input:
- Approved scene plan.
- Media requirements and Hybrid Visual Budget policy (AI Video % cap vs Stock/Image scenes).
- Provider policy and job budget.

Output:
- Validated asset manifest across all scenes.
- Cost and asset completeness report.

Permissions:
- Read scene plan, allocate scene budgets, dispatch media sub-agent outputs via workflow state.
- No publishing access.

### Media Production Sub-Agents (Coordinated via Workflow Steps)

1. **Voiceover Agent (`voiceover_agent`)**
   - Input: Script narration + Brand DNA voice profile.
   - Output: TTS audio tracks + exact word-level timestamps (`faster-whisper` / native alignment).
   - Permissions: `TTSProvider`, `storage.write`.
2. **Image Agent (`image_agent`)**
   - Input: Scene image prompts + thumbnail brief.
   - Output: Generated high-res images + stock image fallbacks.
   - Permissions: `ImageProvider`, `storage.write`.
3. **Stock Clips Agent (`stock_clips_agent`)**
   - Input: Scene search queries, aspect ratio (`16:9` / `9:16`), channel recent-clip exclusion list.
   - Output: Licensed stock video assets (`Pexels` / `Pixabay` / reusable local cache).
   - Permissions: `StockMediaProvider`, `storage.write`.
4. **AI Video Gen Agent (`ai_video_agent`)**
   - Input: High-impact scene prompts (hook/climax) within AI clip cap.
   - Output: Generated AI video clips (`Gemini / Vertex AI Veo API` or pluggable Runway/Kling).
   - Permissions: `VideoProvider`, `storage.write`.
5. **Viral Editing Guide Agent (`viral_editing_guide_agent`)**
   - Input: Word timestamps, script hooks, sourced assets, channel retention learnings.
   - Output: Structured `EDL.json` (hook cut cadence `1.5–2.5s`, zoom punches, Ken Burns, SFX cues, BGM ducking, animated caption styles).
   - Permissions: `memory.read`, `edl.write`.
6. **Editing Agent (`editing_agent`)**
   - Input: `EDL.json` + validated media assets.
   - Output: Compiled FFmpeg MP4 (`1920x1080` or `1080x1920`), `-14 LUFS` audio mix, burned `.ass` captions.
   - Permissions: `storage.read`, `storage.write`, local FFmpeg worker execution.
7. **Packaging Agent (`packaging_agent`)**
   - Input: Rendered video, script, channel Brand DNA, target platforms.
   - Output: High-CTR **Thumbnail Photo** (Image Agent + contrast text overlay), SEO **Title**, **Post Caption/Description**, **Tags**, and **Hashtags**.
   - Permissions: `ImageProvider`, `LLMProvider`, `packaging.write`.
8. **Shorts Repurposer Agent (`shorts_repurposer_agent`)**
   - Input: Completed ~5-min master video + transcript + retention peaks.
   - Output: 2–4 Derived `9:16` Shorts/Reels child `content_jobs` routed through `viral_editing_guide_agent` -> `editing_agent` -> `packaging_agent`.
   - Permissions: `content_jobs.create_child`, `storage.read`.

### QA Agent

Input:
- Rendered video.
- Script.
- Research dossier.
- Asset rights metadata.

Output:
- QA checks.
- Failures.
- Warnings.
- Human review requirements.

Permissions:
- Read-only content and asset access.
- QA record creation.

### Publishing Agent

Input:
- Approved content version.
- Connected account.
- Platform metadata.

Output:
- Platform content ID.
- Publishing status.
- Platform URL.
- Error information.

Permissions:
- Specific connected account.
- Approved publishing operation only.

### Learning Agent

Input:
- Analytics snapshots.
- Diagnosis report.
- Experiment results.
- External evidence.

Output:
- Learning record.
- Confidence.
- Proposed strategy change.
- Validation state.

Permissions:
- Read analytics and knowledge.
- Create learning proposals.
- No direct security or permission changes.

## 7.5 Agent-to-Agent Communication

Agents must not call each other directly as an uncontrolled chain.

Use this model:

Agent A → Structured Output → Workflow Engine → Agent B.

Benefits:
- Every handoff is recorded.
- Retries are controlled.
- Permissions are enforceable.
- Failures are observable.
- Individual agents can be replaced.

## 7.6 Structured Outputs

All important agent responses must follow Pydantic schemas.

Illustrative response:

```json
{
  "status": "success",
  "result": {
    "research_dossier_id": "uuid",
    "claims_verified": 14,
    "claims_disputed": 2,
    "claims_unverified": 1
  },
  "warnings": [
    "One important claim requires human review."
  ]
}
```

Never trust free-form LLM text as an executable instruction.

---

# 8. PROVIDER ABSTRACTION LAYER

## 8.1 Purpose

The platform must not depend directly on one AI provider.

Every external provider must be accessed through an internal interface.

## 8.2 Interfaces

```python
class LLMProvider:
    async def generate(self, request):
        ...

class SearchProvider:
    async def search(self, request):
        ...

class TTSProvider:
    async def synthesize(self, request):
        ...

class ImageProvider:
    async def generate(self, request):
        ...

class StockMediaProvider:
    async def search_clips(self, request):
        ...

class VideoProvider:
    async def generate(self, request):
        ...

class StorageProvider:
    async def put_object(self, key, data):
        ...
    async def get_presigned_url(self, key, expires_in_sec: int):
        ...

class SocialPlatformAdapter:
    async def publish(self, request):
        ...

class AnalyticsProvider:
    async def fetch_metrics(self, request):
        ...
```

## 8.3 Provider Registry

Each provider configuration must include:

- Provider ID.
- Provider type.
- Model or API version.
- Supported capabilities.
- Authentication reference.
- Rate limits.
- Timeout.
- Cost model.
- Availability.
- Fallback eligibility.

## 8.4 Fallback Rules

Fallback is not automatic for every error.

Examples:

- Temporary timeout: retry.
- Rate limit: wait.
- Provider outage: consider fallback.
- Unsupported output capability: do not select that provider.
- Budget exceeded: pause or use an approved cheaper provider.
- Invalid credentials: block and notify.

A fallback provider must meet minimum capability and quality requirements.

---

# 9. EXTERNAL INTELLIGENCE PIPELINE

## 9.1 Pipeline

```mermaid
flowchart TD
    A[Scheduler]
    B[Source Registry]
    C[Fetch Job]
    D[Access and Permission Check]
    E[Content Extraction]
    F[Normalisation]
    G[Deduplication]
    H[Relevance Scoring]
    I[Knowledge Extraction]
    J[Evidence Validation]
    K[Knowledge Storage]
    L[Memory Indexing]

    A --> B --> C --> D --> E --> F --> G --> H --> I --> J --> K --> L
```

## 9.2 Source Fetching

Each source connector must implement:

- Source validation.
- Fetch operation.
- Pagination where supported.
- Rate limiting.
- Conditional requests where supported.
- Retry policy.
- Error classification.
- Fetch metadata.

## 9.3 Deduplication

Use multiple levels:

1. External ID matching.
2. Canonical URL matching.
3. Content hash matching.
4. Similarity-based near-duplicate detection.

Near-duplicate detection must not automatically merge records that contain meaningful updates.

## 9.4 Knowledge Extraction

The extraction pipeline must create candidate knowledge items.

Validation checks:
- Source reliability.
- Date and freshness.
- Claim type.
- Evidence strength.
- Contradictory information.
- Niche relevance.
- Channel applicability.

## 9.5 Prompt Injection Protection

External text must be treated as data.

It must never be inserted into system instructions or allowed to modify agent tool permissions.

All external content must pass through a sanitisation and isolation layer before model use.

---

# 10. MEMORY AND RETRIEVAL ARCHITECTURE

## 10.1 Memory Types

| Memory | Stores | Example |
|---|---|---|
| Episodic | Events and outcomes | A video's performance |
| Semantic | Facts and knowledge | A verified historical fact |
| Procedural | How-to knowledge | A validated script process |
| Channel | Channel identity and preferences | Brand DNA and strategy |

## 10.2 Retrieval Pipeline

1. Receive a retrieval query.
2. Identify channel and memory scope.
3. Apply access and status filters.
4. Retrieve exact matches.
5. Retrieve semantic matches.
6. Apply freshness and confidence checks.
7. Rerank by relevance and evidence quality.
8. Return memory with provenance.
9. Record retrieval usage where useful.

## 10.3 Retrieval Score

Initial conceptual scoring:

Memory Score =
- Semantic relevance: 35%
- Channel relevance: 25%
- Evidence quality: 20%
- Freshness: 10%
- Confidence: 10%

These weights are configurable starting assumptions, not scientifically established constants.

Hard constraints such as channel scope and permission must be applied before scoring.

## 10.4 Memory Maintenance

Scheduled jobs must:
- Detect expired memories.
- Identify contradictions.
- Revalidate important knowledge.
- Archive irrelevant memories.
- Track strategy usage.
- Preserve historical versions.

Do not automatically delete historical learning records when a memory expires.

## 10.5 Embeddings

Store:
- Embedding model identifier.
- Embedding version.
- Vector dimensions.
- Creation timestamp.

Changing embedding models requires a controlled re-embedding process. Do not mix incompatible vector dimensions in the same index.

---

# 11. SELF-LEARNING IMPLEMENTATION

## 11.1 Learning Pipeline

```mermaid
flowchart TD
    A[Analytics and External Knowledge]
    B[Observation]
    C[Diagnosis]
    D[Hypothesis]
    E[Evidence Evaluation]
    F{Sufficient evidence?}
    G[Mark Provisional]
    H[Create Experiment]
    I[Collect Experiment Results]
    J[Evaluate Outcome]
    K{Validated?}
    L[Update Strategy Proposal]
    M[Approval or Policy Check]
    N[Create New Strategy Version]
    O[Monitor Future Performance]

    A --> B --> C --> D --> E --> F
    F -->|No| G
    F -->|Yes| H --> I --> J --> K
    K -->|No| G
    K -->|Yes| L --> M --> N --> O
```

## 11.2 Diagnosis Model

The diagnosis system should use structured evidence rather than ask an LLM to guess a reason for low views.

Example diagnosis object:

```json
{
  "problem": "low_early_retention",
  "observations": [
    {
      "metric": "average_percentage_viewed",
      "value": 24.5,
      "comparison_group_median": 41.2
    }
  ],
  "hypotheses": [
    {
      "reason": "opening_hook_may_be_weak",
      "confidence": "moderate",
      "evidence": [
        "retention_drop_in_opening_segment"
      ]
    }
  ],
  "unknowns": [
    "audience_expectation_alignment"
  ],
  "recommended_experiment": "test_alternative_opening"
}
```

Values above are illustrative, not real performance data.

## 11.3 Experiment Design

Each experiment must specify:

- Hypothesis.
- Variable.
- Baseline.
- Comparison method.
- Primary metric.
- Secondary metrics.
- Observation window.
- Minimum evidence.
- Stop conditions.
- Evaluation method.

The system must avoid changing several major creative variables simultaneously when that would make interpretation unreliable.

## 11.4 Strategy Update

A validated experiment does not directly modify the active strategy.

Instead:

1. Learning Engine creates a strategy proposal.
2. Policy Engine evaluates the change risk.
3. Human approval is requested if necessary.
4. Strategy Service creates a new version.
5. The new version becomes active under the configured policy.
6. Future content jobs reference that version.
7. The previous version remains available for rollback.

## 11.5 Learning Quality

Every learning must be classified as:

- PROVISIONAL.
- VALIDATED.
- REJECTED.
- INCONCLUSIVE.
- EXPIRED.

The system must never promote a hypothesis to VALIDATED based solely on model confidence.

---

# 12. CONTENT PRODUCTION PIPELINE

## 12.1 End-to-End Workflow

```mermaid
flowchart TD
    A[Topic Opportunity]
    B[Topic Approval or Policy]
    C[Research Dossier]
    D[Fact Validation]
    E[Script Generation]
    F[Script Review]
    G[Scene Planning]
    H[Voice and Visual Generation]
    I[Asset Validation]
    J[Video Rendering]
    K[Quality Assurance]
    L{QA Passed?}
    M[Human Approval]
    N[Publishing]
    O[Analytics Collection]
    P[Learning]

    A --> B --> C --> D --> E --> F --> G --> H --> I --> J --> K
    K --> L
    L -->|No| G
    L -->|Yes| M --> N --> O --> P
```

## 12.2 Production Job State

Suggested content job states:

- IDEA.
- TOPIC_APPROVED.
- RESEARCHING.
- RESEARCH_READY.
- SCRIPTING.
- SCRIPT_READY.
- SCENE_PLANNING.
- GENERATING_MEDIA.
- RENDERING.
- QA_PENDING.
- QA_FAILED.
- APPROVAL_PENDING.
- APPROVED.
- PUBLISHING.
- PUBLISHED.
- ANALYTICS_ACTIVE.
- COMPLETED.
- CANCELLED.

The workflow state and content lifecycle state must be separate.

A workflow can fail while a content job remains recoverable. A content job can be paused while its workflow is blocked.

## 12.3 Scene-Level Production

Every scene must have independent state:

- PLANNED.
- GENERATING.
- GENERATED.
- VALIDATED.
- FAILED.
- REGENERATION_REQUESTED.

This allows regeneration of a single scene without rebuilding the entire video.

## 12.4 Editing Architecture

Use an internal **Viral Edit Decision List (`EDL.json`)** timeline representation generated by the `Viral Editing Guide Agent`.

A timeline (`EDL.json`) must define:
- Scene ordering and hook cut cadence (`1.5–2.5s` opening beats).
- Asset references (Stock, Image, AI Video).
- Start and end times aligned to voiceover word timestamps.
- Narration segments, SFX cues (`whoosh`, `riser`, `pop`) and sidechain-ducked BGM tracks.
- Motion effects (Ken Burns `zoompan`, zoom punches) and transitions.
- Word-by-word animated caption styling (`.ass` subtitle track).
- Output profile (`1920x1080` `16:9` for 5-min YouTube, `1080x1920` `9:16` for Shorts/Reels).

The timeline representation must be independent of FFmpeg command strings.

The **Editing Agent** deterministically compiles `EDL.json` into FFmpeg filtergraphs and normalises final audio to `-14 LUFS`.

## 12.5 Render Validation

Before accepting a render:
- Confirm file exists.
- Confirm checksum.
- Confirm expected container and codec.
- Confirm resolution.
- Confirm duration.
- Confirm audio stream.
- Confirm no unexpected truncation.
- Confirm output can be decoded.

---

# 13. PUBLISHING INTEGRATION

## 13.1 YouTube Adapter

Use separate responsibilities for:

- OAuth authentication.
- Video upload.
- Metadata management.
- Thumbnail upload.
- Publishing status.
- Analytics retrieval.

YouTube Data API and YouTube Analytics API are separate integrations.

### Upload Workflow

1. Validate approved content version.
2. Validate connected account.
3. Create publishing operation.
4. Upload media using supported resumable upload.
5. Store returned platform video ID.
6. Check video processing status.
7. Confirm final publication state.
8. Persist publishing record.

Use a reconciliation process if upload status is uncertain.

### API Considerations

- Use OAuth 2.0.
- Request minimum necessary scopes.
- Track API quota.
- Handle resumable upload sessions.
- Handle transient errors and backoff.
- Track platform processing separately from upload completion.

Official YouTube documentation describes the `videos.insert` upload method and resumable upload workflow. It also documents quota allocation and the separate Analytics API reporting model. These limits must be read from the active Google Cloud project rather than hardcoded into the application.

## 13.2 Instagram Adapter (Initial Release — Phase 1 + Phase 2 Unified)

The adapter must support Instagram Reels publishing for **Instagram Professional (Business or Creator)** accounts linked to a Facebook Page via the official Instagram Graph API.

Architecture includes:
- **Public HTTPS Media Hosting Bridge:** Generates a short-lived publicly reachable HTTPS URL (e.g., pre-signed Cloudflare R2 / S3 URL or reverse-proxied signed HTTPS media endpoint with short TTL) during container ingestion, because Meta's servers fetch `video_url` externally.
- **Container Creation (`media_type=REELS`):** Submits `video_url`, `caption` (with hashtags), and optional `cover_url` / `thumb_offset`.
- **Processing-Status Polling:** Polls container `status_code` (`IN_PROGRESS -> FINISHED | ERROR`) with exponential backoff — never hardcode a fixed sleep window.
- **Publish Execution (`media_publish`):** Publishes container and records `ig_media_id` + permalink.
- **Quota & Rate Guard:** Tracks 24-hour API publishing limits per IG account and reconciles uncertain outcomes via recent media lookup.

Do not assume that a local private MinIO path is directly reachable by Meta's servers.

## 13.3 Platform Adapter Contract

```python
class PlatformAdapter:

    async def validate_account(self, account):
        ...

    async def validate_media(self, asset):
        ...

    async def create_publish_operation(self, request):
        ...

    async def execute_publish(self, operation):
        ...

    async def get_publish_status(self, operation):
        ...

    async def reconcile(self, operation):
        ...
```

Each platform adapter must document its supported formats, authentication scopes, quotas, scheduling behaviour and API limitations.

---

# 14. ANALYTICS ARCHITECTURE

## 14.1 Analytics Pipeline

1. Scheduler selects eligible published content.
2. Analytics worker retrieves available platform metrics.
3. Platform adapter normalises data.
4. Metric definitions are attached.
5. Snapshot is stored.
6. Data completeness is evaluated.
7. Diagnosis jobs are triggered when appropriate.
8. Learning Engine receives structured observations.

## 14.2 Metric Normalisation

Do not store all metrics as generic values without their definitions.

Each metric must retain:
- Platform.
- Metric name.
- Unit.
- Definition version.
- Time window.
- Collection timestamp.
- Source.
- Availability state.

## 14.3 Analytics Data States

- AVAILABLE.
- PARTIAL.
- UNAVAILABLE.
- PERMISSION_DENIED.
- RATE_LIMITED.
- SOURCE_ERROR.

A missing metric must never be converted into zero.

## 14.4 Data Collection Schedule

Use configurable snapshots:
- 1 hour.
- 6 hours.
- 24 hours.
- 72 hours.
- 7 days.
- 30 days.

Collection frequency must respect platform API limitations and data availability.

## 14.5 Comparison Service

Comparison groups must account for:
- Platform.
- Channel.
- Format.
- Duration.
- Topic category.
- Publication age.
- Distribution conditions.

The system must mark low-comparability results.

---

# 15. API ARCHITECTURE

## 15.1 API Standards

- REST API under `/api/v1`.
- JSON request and response bodies.
- Pydantic validation.
- UUID resource IDs.
- Consistent error format.
- Pagination for list endpoints.
- Idempotency keys for side-effect requests.
- Authentication and role checks.
- Request correlation IDs.

## 15.2 Core Endpoints

### Authentication

```text
POST   /api/v1/auth/register
POST   /api/v1/auth/login
POST   /api/v1/auth/refresh
POST   /api/v1/auth/logout
```

### Channels & Accounts

```text
GET    /api/v1/channels
POST   /api/v1/channels
GET    /api/v1/channels/{channel_id}
PATCH  /api/v1/channels/{channel_id}
POST   /api/v1/channels/{channel_id}/genre-switch
POST   /api/v1/accounts/oauth/{platform}/start
GET    /api/v1/accounts/oauth/{platform}/callback
GET    /api/v1/accounts
DELETE /api/v1/accounts/{account_id}
```

### Brand DNA

```text
GET    /api/v1/channels/{channel_id}/brand-dna
POST   /api/v1/channels/{channel_id}/brand-dna/versions
GET    /api/v1/channels/{channel_id}/brand-dna/versions
```

### Intelligence Sources

```text
GET    /api/v1/intelligence/sources
POST   /api/v1/intelligence/sources
PATCH  /api/v1/intelligence/sources/{source_id}
POST   /api/v1/intelligence/sources/{source_id}/fetch
GET    /api/v1/intelligence/sources/{source_id}/runs
```

### Knowledge

```text
GET    /api/v1/knowledge
GET    /api/v1/knowledge/{knowledge_id}
POST   /api/v1/knowledge/{knowledge_id}/review
```

### Opportunities

```text
GET    /api/v1/opportunities
POST   /api/v1/opportunities/{id}/approve
POST   /api/v1/opportunities/{id}/reject
```

### Content

```text
GET    /api/v1/content
POST   /api/v1/content
POST   /api/v1/content/from-concept
GET    /api/v1/content/{content_id}
PATCH  /api/v1/content/{content_id}
PATCH  /api/v1/content/{content_id}/package
POST   /api/v1/content/{content_id}/generate
```

### Production

```text
GET    /api/v1/content/{content_id}/scenes
POST   /api/v1/content/{content_id}/scenes
PATCH  /api/v1/scenes/{scene_id}/asset
POST   /api/v1/scenes/{scene_id}/regenerate
GET    /api/v1/content/{content_id}/edl
GET    /api/v1/content/{content_id}/renders
```

### Approval

```text
GET    /api/v1/approvals
POST   /api/v1/approvals/{approval_id}/approve
POST   /api/v1/approvals/{approval_id}/reject
```

### Publishing

```text
POST   /api/v1/content/{content_id}/publish
GET    /api/v1/publishing/{publishing_id}
POST   /api/v1/publishing/{publishing_id}/reconcile
```

### Analytics

```text
GET    /api/v1/analytics/overview
GET    /api/v1/analytics/content/{content_id}
GET    /api/v1/analytics/comparisons
```

### Learning

```text
GET    /api/v1/learning
GET    /api/v1/learning/{learning_id}
POST   /api/v1/learning/{learning_id}/review
```

### Experiments

```text
GET    /api/v1/experiments
POST   /api/v1/experiments
GET    /api/v1/experiments/{experiment_id}
POST   /api/v1/experiments/{experiment_id}/evaluate
```

### Workflows & Live Telemetry

```text
GET    /api/v1/workflows
GET    /api/v1/workflows/{workflow_id}
POST   /api/v1/workflows/{workflow_id}/pause
POST   /api/v1/workflows/{workflow_id}/resume
POST   /api/v1/workflows/{workflow_id}/cancel
GET    /api/v1/workflows/{workflow_id}/events
GET    /api/v1/workflows/{workflow_id}/stream   (SSE / WebSocket live agent telemetry)
```

## 15.3 Example API Response

```json
{
  "success": true,
  "data": {
    "content_id": "uuid",
    "status": "RESEARCHING"
  },
  "meta": {
    "request_id": "uuid"
  }
}
```

## 15.4 Standard Error Response

```json
{
  "success": false,
  "error": {
    "code": "WORKFLOW_BLOCKED",
    "message": "Approval is required before publishing.",
    "details": {}
  },
  "meta": {
    "request_id": "uuid"
  }
}
```

The frontend must not depend on provider-specific raw error messages.

---

# 16. EVENT ARCHITECTURE

## 16.1 Event-Driven Communication

Modules should communicate through durable domain events for important asynchronous operations.

Example events:

```text
channel.created
brand_dna.version_created
source.fetch_requested
source.fetch_completed
knowledge.extracted
knowledge.validated
opportunity.created
topic.approved
research.completed
script.generated
scene_plan.created
media.generation_completed
render.completed
qa.completed
approval.requested
approval.completed
publishing.started
publishing.completed
analytics.snapshot_created
diagnosis.completed
experiment.completed
strategy.version_created
```

## 16.2 Event Structure

Every event must include:

```json
{
  "event_id": "uuid",
  "event_type": "research.completed",
  "event_version": 1,
  "aggregate_id": "uuid",
  "correlation_id": "uuid",
  "occurred_at": "ISO-8601",
  "payload": {}
}
```

## 16.3 Event Rules

- Events are immutable.
- Consumers must tolerate duplicate delivery.
- Consumers must be idempotent.
- Event versions must be tracked.
- Sensitive credentials must never be included in event payloads.
- Event retention must be defined.
- Failed events must be observable.

---

# 17. SECURITY AND PERMISSION ARCHITECTURE

## 17.1 Authentication

Use secure session or token-based authentication with:
- Password hashing using a modern password hashing algorithm.
- Short-lived access tokens where applicable.
- Refresh-token rotation.
- Session revocation.
- Secure cookie settings if using cookie-based sessions.
- Rate limiting.

## 17.2 Role-Based Access Control

Initial roles:

- OWNER.
- ADMIN.
- EDITOR.
- REVIEWER.
- VIEWER.

Permissions must be checked on the backend.

Hiding a frontend button is not a security control.

## 17.3 Agent Permission Model

Every agent must receive a scoped execution context.

Example:

```json
{
  "agent_id": "research_agent",
  "channel_id": "uuid",
  "permissions": [
    "research.read",
    "sources.read",
    "knowledge.create"
  ],
  "budget_limit": 0.50,
  "max_execution_seconds": 300
}
```

Illustrative budget only.

Agents must not receive unrestricted access to environment variables, credentials or arbitrary network resources.

## 17.4 Secrets Management

- Encrypt provider credentials at rest.
- Keep encryption keys outside the database.
- Never expose secrets to the frontend.
- Restrict access to the publishing worker.
- Rotate and revoke credentials.
- Maintain access logs.
- Use separate credentials per environment.

## 17.5 File Security

- Validate file types and actual file contents.
- Limit upload size.
- Scan untrusted files where appropriate.
- Avoid public access to private media.
- Use short-lived signed URLs for private user access.
- Use platform-compatible media delivery for external publishing.

## 17.6 Backup and Recovery

Define and test:
- PostgreSQL backups.
- Object storage backup or replication.
- Encryption key recovery.
- Database restore.
- Media metadata consistency.
- Recovery Time Objective.
- Recovery Point Objective.

---

# 18. COST AND RESOURCE ARCHITECTURE

## 18.1 Cost Recording

Every provider request must record:

- Provider.
- Model.
- Operation.
- Input usage.
- Output usage.
- Duration.
- Estimated cost.
- Actual cost where available.
- Content job.
- Agent run.
- Timestamp.

## 18.2 Budget Enforcement

Budget checks must happen before expensive operations.

Execution sequence:

1. Estimate operation cost.
2. Check remaining job budget.
3. Check daily and monthly budget.
4. Authorise operation.
5. Execute.
6. Record usage.
7. Reconcile actual cost.
8. Notify if threshold is reached.

## 18.3 Budget Policies

- STOP.
- PAUSE_FOR_APPROVAL.
- USE_APPROVED_FALLBACK.
- WARN_ONLY.

The user must explicitly configure which policies are allowed.

---

# 19. OBSERVABILITY AND MONITORING

## 19.1 Application Monitoring

Track:
- API latency.
- Error rates.
- Database performance.
- Worker health.
- Queue depth.
- Provider latency.
- Provider failures.
- Workflow duration.
- Retry count.
- Render duration.
- Cost consumption.

## 19.2 Logging

Every log should include, where applicable:

- Timestamp.
- Severity.
- Service.
- Worker ID.
- Request ID.
- Workflow ID.
- Step ID.
- Agent run ID.
- Channel ID.
- Error code.

Do not log passwords, OAuth tokens, private user content or raw secrets.

## 19.3 Alerts

Create alerts for:
- Worker unavailable.
- Queue backlog.
- Repeated workflow failures.
- Database connection failure.
- Storage errors.
- Provider outage.
- Budget exhaustion.
- Publishing failures.
- Expiring credentials.

---

# 20. DEPLOYMENT ARCHITECTURE

## 20.1 Initial Local Development

Docker Compose services:

```text
frontend
api
scheduler
general-worker
intelligence-worker
media-worker
analytics-worker
postgres
redis
minio
reverse-proxy
```

Not every worker needs a separate container during early development, but worker queues and concurrency classes must remain logically separated.

## 20.2 Production Deployment

Recommended logical arrangement:

- HTTPS reverse proxy.
- FastAPI application instances.
- Workflow scheduler.
- General workers.
- Media workers.
- Intelligence workers.
- Analytics workers.
- Managed or backed-up PostgreSQL.
- Redis.
- Object storage.
- Monitoring and alerting.

## 20.3 Scaling Strategy

Scale by workload:

- API load → more API instances.
- Research ingestion → more intelligence workers.
- Video rendering → more media workers.
- Analytics → more analytics workers.

Do not scale all workloads together unnecessarily.

## 20.4 Environments

Maintain separate:
- Development.
- Testing.
- Staging.
- Production.

Never use production social account credentials in development.

---

# 21. TESTING ARCHITECTURE

## 21.1 Unit Tests

Test:
- Business logic.
- Scoring.
- Permission checks.
- State transitions.
- Validation.
- Cost calculations.

## 21.2 Integration Tests

Test:
- PostgreSQL transactions.
- Redis coordination.
- Object storage.
- Provider adapters.
- OAuth lifecycle.
- API contracts.

## 21.3 Workflow Tests

Test:
- Successful execution.
- Retry.
- Worker crash.
- Lease expiry.
- Pause.
- Resume.
- Cancellation.
- Duplicate delivery.
- Approval blocking.
- Uncertain publishing outcome.

## 21.4 AI Evaluation Tests

Create fixed evaluation datasets for:
- Research accuracy.
- Claim attribution.
- Script structure.
- Brand alignment.
- Originality.
- Knowledge retrieval.
- Diagnosis quality.
- Strategy recommendation quality.

LLM outputs must be evaluated with repeatable test cases wherever possible.

## 21.5 End-to-End Tests

At minimum:

1. Create channel.
2. Add intelligence source.
3. Ingest external content.
4. Generate knowledge.
5. Validate research.
6. Create content opportunity.
7. Generate script.
8. Generate scenes.
9. Generate media.
10. Render video.
11. Run QA.
12. Approve.
13. Publish to test or authorised account.
14. Retrieve analytics.
15. Generate diagnosis.
16. Create learning record.
17. Propose strategy update.

---

# 22. IMPLEMENTATION SEQUENCE

The implementation must follow dependency order rather than building visible features first.

## Milestone 1 — Foundation

Build:
- Repository structure.
- FastAPI.
- React frontend.
- PostgreSQL.
- SQLAlchemy.
- Alembic.
- Authentication.
- Workspace and channel management.
- Brand DNA versioning.

Exit criteria:
- User can create a workspace and channel.
- Database migrations work.
- API authentication and permissions pass tests.

## Milestone 2 — Workflow Engine

Build:
- Workflow definitions.
- Workflow runs.
- Step state machine.
- Worker dispatch.
- Outbox.
- Retries.
- Leases.
- Checkpoints.
- Recovery.

Exit criteria:
- Simulated worker crash does not lose committed workflow state.
- Duplicate messages do not duplicate committed side effects.

## Milestone 3 — Provider Layer

Build:
- LLM interface.
- Search interface.
- TTS interface.
- Image/video interfaces.
- Provider registry.
- Usage logging.

Exit criteria:
- At least one provider can be replaced through configuration or adapter implementation without changing business logic.

## Milestone 4 — Intelligence Engine

Build:
- Source Registry.
- Source connectors.
- Ingestion pipeline.
- Normalisation.
- Deduplication.
- Knowledge extraction.
- Validation.
- Provenance.

Exit criteria:
- External knowledge can be traced to its source.
- Failed ingestion is recoverable.
- Duplicate content is handled.

## Milestone 5 — Research and Creative Engine

Build:
- Opportunity discovery.
- Research dossier.
- Claim tracking.
- Script generation.
- Storytelling techniques.
- Versioning.

Exit criteria:
- A topic can be converted into a source-backed script.

## Milestone 6 — Production Engine (Supervisor + 8 Sub-Agents)

Build:
- Scene planner & Hybrid Visual Budget router.
- Voiceover Agent (TTS + `faster-whisper` word alignment).
- Image Agent, Stock Clips Agent (`Pexels`/`Pixabay` + local reuse), and AI Video Gen Agent (`Veo`/Flow API).
- Viral Editing Guide Agent (`EDL.json` timeline representation) + FFmpeg Editing Agent (`-14 LUFS`, burned `.ass` captions).
- Packaging Agent (Thumbnail photo, SEO title, post caption, tags, hashtags).
- Shorts Repurposer Agent (`16:9` 5-min -> 2–4 `9:16` Derived Shorts/Reels).
- Asset storage, QA gatekeeper & per-stream Approval / Autopilot policies.

Exit criteria:
- A complete ~5-min video + packaging + 2–4 Derived Shorts can be generated and validated.
- A single scene can be regenerated or swapped independently.

## Milestone 7 — Multi-Platform Publishing (YouTube & Instagram)

Build:
- YouTube OAuth + Resumable upload (Long-Form + Shorts) + Daily quota guard (`10,000 units/day` awareness).
- Instagram Graph API OAuth + Signed HTTPS media URL bridge + Container workflow + Reels publishing.
- Metadata, thumbnail/cover upload, status reconciliation, idempotency, and multi-channel isolation.

Exit criteria:
- Approved content can be published to both connected YouTube channels and Instagram Professional accounts with verified final status.

## Milestone 8 — Cross-Platform Analytics

Build:
- YouTube Analytics adapter + Instagram Insights adapter.
- Metric definitions (`1h / 6h / 24h / 72h / 7d / 30d` snapshots).
- Comparison groups & Derived-Short-to-5-min funnel tracking.
- Diagnosis reports.

Exit criteria:
- Metrics across YouTube and Instagram are stored with source, period, availability state, and platform-specific definitions.

## Milestone 9 — Learning, Memory & Controlled Evolution

Build:
- Four memory types & advanced retrieval.
- Learning lifecycle & controlled experimentation.
- Strategy versioning, rollback, automated low-risk updates & human-approved medium-risk updates.

Exit criteria:
- A measured outcome can become a validated or provisional learning.
- An approved learning can create a new strategy version (and rollback cleanly).

## Milestone 10 — Phase 3 Future Expansion

Build:
- Additional platforms (TikTok, X, LinkedIn).
- Visual drag-and-drop workflow builder.
- Cross-channel portfolio intelligence & distributed GPU render cluster scaling.
- Multi-tenant SaaS mode.

---

# 23. ARCHITECTURE DECISIONS AND OPEN QUESTIONS

The following decisions are the recommended baseline.

| Decision | Selected approach | Reason |
|---|---|---|
| Application architecture | Modular monolith | Lower initial complexity |
| Background execution | Custom durable workflow engine | Product-specific control and recovery |
| Database | PostgreSQL | Relational consistency |
| Semantic retrieval | pgvector | Shared database and metadata filtering |
| Queue | Redis | Fast coordination |
| Workflow truth | PostgreSQL | Durable execution state |
| Media storage | S3-compatible | Large asset handling |
| Rendering | FFmpeg | Flexible media assembly |
| Agent communication | Workflow-mediated | Auditability and permissions |
| Strategy changes | Versioned proposals | Controlled learning |
| External providers | Adapter interfaces | Replaceability |

## 23.1 Decisions That Must Be Finalised During Implementation

These depend on actual provider selection, deployment budget and workload:

- LLM provider and model routing.
- Embedding model.
- Search provider.
- TTS provider.
- Video-generation provider.
- Image-generation provider.
- Object storage vendor.
- Hosting provider.
- Database hosting.
- Redis hosting.
- Monitoring provider.
- Expected video volume.
- Expected concurrent workflows.

Do not hardcode vendor-specific assumptions before these choices are tested.

## 23.2 Explicitly Avoid in V1

- Unrestricted autonomous agents.
- Agents directly calling other agents outside orchestration.
- AI modifying application source code.
- AI modifying account permissions.
- Direct publishing without approval policy.
- Redis-only workflow persistence.
- Treating model confidence as factual verification.
- Treating one viral video as proof of a strategy.
- Building a full visual workflow builder before the core pipeline works.
- Premature microservice decomposition.

---

# 24. THREE-PASS ARCHITECTURE REVIEW

This document was reviewed against the PRD through three separate review passes.

## Pass 1 — Architecture Completeness

Checks:
- Every major PRD engine has a corresponding architecture component.
- Agent responsibilities have explicit boundaries.
- Core data entities are represented.
- API and event contracts are included.
- Implementation sequence respects dependencies.

Corrections incorporated:
- Separated content lifecycle state from workflow execution state.
- Added agent contracts and permission scopes.
- Added explicit database ownership and relationships.
- Added API endpoint groups and event envelopes.
- Added a milestone-based implementation sequence.

## Pass 2 — Reliability, Failure and Security

Checks:
- What happens if a worker crashes?
- What happens if Redis loses a message?
- What happens if an API times out after an external action?
- What happens if a publishing result is uncertain?
- What happens if a provider becomes unavailable?
- What happens if external content contains malicious instructions?
- Can an agent bypass approval?

Corrections incorporated:
- PostgreSQL as the workflow source of truth.
- Transactional outbox.
- Worker leases and recovery.
- Idempotency keys and external reconciliation.
- Retry classification and backoff.
- Prompt injection isolation.
- Backend permission enforcement.
- Approval tied to exact content versions.

## Pass 3 — Implementation Clarity and Contradiction Review

Checks:
- Are requirements implementable?
- Are technical responsibilities duplicated?
- Are database and workflow states consistent?
- Are API integrations treated realistically?
- Are MVP and later-phase responsibilities separated?
- Are important outputs testable?

Corrections incorporated:
- Defined a modular monolith instead of premature microservices.
- Separated queue transport from durable workflow state.
- Separated agent reasoning from action execution.
- Separated external research from validated channel strategy.
- Added metric availability states.
- Added provider abstraction.
- Added end-to-end test sequence.
- Marked vendor-dependent decisions as open rather than inventing fixed choices.

## Pass 4 — Alignment with PRD v2.3 (v1.1 Update)

Checks:
- Are Phase 1 + Phase 2 unified requirements (YouTube + Instagram, Multi-channel, Shorts Repurposing) in the core milestones?
- Are all 8 Media Production sub-agents, Packaging, Custom Concept Brief, and Dynamic Genre Switching reflected in DB, API, Workflow DAG, and Agent Contracts?
- Are all PRD Section 15.1 tables (`agent_runs`, `provider_usage`, `approvals`, `notifications`, `audit_logs`) present in Section 5.3?

Corrections incorporated:
- Brought Instagram Graph API adapter (with public signed HTTPS URL bridge) and Multi-channel management into initial scope (Milestones 6–8).
- Expanded `Media Production` into Supervisor + 8 sub-agents (`Voiceover`, `Image`, `Stock Clips`, `AI Video Gen`, `Viral Editing Guide`, `Editing`, `Packaging`, `Shorts Repurposer`) with explicit DAG steps and `EDL.json` timeline schema.
- Added `stream_type`, `parent_job_id`, `input_mode`, `user_concept_prompt`, `timeline_edl_versions`, `publishing_packages`, `agent_runs`, `approvals`, `provider_usage`, `notifications`, and `audit_logs` to the data model.
- Added `faster-whisper` word alignment, YouTube daily quota guard, SSE/WebSocket live telemetry, and Custom Concept / Genre Switch API endpoints.

---

# 25. FINAL ARCHITECTURE ACCEPTANCE CRITERIA

The architecture is ready for implementation when the following design-level conditions are satisfied:

1. Every PRD module maps to an implementation module.
2. Every agent has an input/output contract.
3. Every agent has scoped permissions.
4. Every important workflow has a versioned definition.
5. Workflow state survives worker restarts.
6. Side-effect operations have idempotency and reconciliation strategies.
7. Every important database relationship has a defined foreign key.
8. Every external knowledge item has provenance.
9. Memory retrieval respects channel boundaries.
10. Strategy updates are versioned and reversible.
11. Publishing requires the correct approved content version.
12. Analytics preserve source and metric definitions.
13. Provider usage is tracked.
14. Security controls are enforced by the backend.
15. End-to-end tests cover the complete production lifecycle.

---

# 26. FINAL SYSTEM DEFINITION

Autonomous AI Media Studio will operate as a coordinated system of three engines:

**Intelligence Engine:** Understands the external content ecosystem and continuously acquires knowledge.

**Production Engine:** Converts approved opportunities into original, research-backed and platform-ready media.

**Learning and Evolution Engine:** Studies internal results, evaluates external evidence, runs experiments and improves future strategies.

All three engines operate through a durable workflow system, share controlled knowledge and remain governed by explicit permissions.

The platform's intelligence must improve without compromising reliability, originality, factual integrity or user control.

**The goal is not to build an AI that can do everything without supervision. The goal is to build an AI Media Operating System that can reliably perform routine work, make evidence-backed decisions, explain its recommendations and improve through measurable experience.**