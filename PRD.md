# PRODUCT REQUIREMENTS DOCUMENT (PRD) v2.3
# Autonomous AI Media Studio
### Self-Learning, Research-Driven & Multi-Channel Growth Operating System

**Document Version:** 2.3 — Engineering-Ready Edition (Phase 1 + Phase 2 Unified Scope)  
**Document Status:** Product Requirements Baseline  
**Product Type:** AI-powered autonomous media production and intelligence platform  
**Initial Release Platforms:** YouTube (Long-Form + Shorts) & Instagram (Reels) — Multi-Channel  
**Future Platforms:** TikTok, X, LinkedIn and other supported social platforms

---

# 1. PRODUCT VISION

## 1.1 Overview

Autonomous AI Media Studio is an AI-powered platform designed to research, plan, create, publish, analyse and continuously improve digital content across multiple channels.

The platform is not intended to be merely an AI video generator or a collection of automated workflows.

Its primary purpose is to function as an intelligent media operating system that can:

1. Continuously acquire relevant knowledge from external sources.
2. Understand audience interests, niche trends and content opportunities.
3. Research topics and generate evidence-backed content.
4. Produce original videos using AI-powered media generation and editing.
5. Publish content to connected platforms.
6. Analyse the performance of published content.
7. Diagnose performance issues using available evidence.
8. Conduct controlled experiments.
9. Convert validated findings into reusable knowledge and strategy.
10. Apply those improvements to future content.

The system must continue its intelligence and knowledge-acquisition activities even when no video is being produced.

## 1.2 Core Product Principle

The platform operates through three independent but interconnected engines:

**A. Intelligence Engine**
- External research.
- Trend discovery.
- Competitor intelligence.
- Audience intelligence.
- Platform updates.
- Storytelling and production research.
- Knowledge acquisition and validation.

**B. Production Engine**
- Topic selection.
- Research and fact-checking.
- Strategy and scripting.
- Scene planning.
- Voice generation.
- Image and video generation.
- Video editing and rendering.
- Quality assurance.
- Publishing.

**C. Learning and Evolution Engine**
- Performance monitoring.
- Root-cause diagnosis.
- Experiment creation.
- Learning evaluation.
- Memory management.
- Strategy versioning.
- Controlled strategy improvement.

All three engines communicate through a shared event system, structured database and knowledge architecture.

## 1.3 Product Goals

| Goal | Expected outcome |
|---|---|
| Autonomous research | Reduce manual research effort |
| Original content creation | Produce platform-ready content |
| Continuous intelligence | Keep channel knowledge updated |
| Performance improvement | Learn from internal and external evidence |
| Operational automation | Reduce repetitive human intervention |
| Multi-channel management | Manage multiple channels from one system |
| Transparent decisions | Explain why AI made important decisions |
| Sustainable growth | Improve views, retention and audience quality without deceptive practices |

The system must not guarantee virality or specific view counts.

---

# 2. TARGET USERS AND USER EXPERIENCE

## 2.1 Primary User

The primary user is a content creator or media operator who manages one or multiple social media channels.

The user should be able to configure a channel, define its identity and objectives, review AI recommendations, approve content and monitor performance.

## 2.2 Core User Journey

1. User creates a channel workspace.
2. User configures channel identity, niche, audience and content preferences.
3. User connects supported social platform accounts.
4. User configures external intelligence sources.
5. AI starts collecting relevant knowledge.
6. AI identifies and recommends content opportunities across configured streams (~5-min long-form and standalone viral Shorts/Reels).
7. User approves a topic, enables an authorised topic-selection policy, OR directly submits a **Custom Concept Brief** explaining a specific video idea.
8. AI researches the topic and prepares a research dossier (or structures the user's custom brief with supporting facts).
9. AI generates the script and scene plan.
10. Production Engine generates media and renders the video.
11. Quality Engine validates the output.
12. User reviews and approves the content, unless an explicitly authorised low-risk publishing policy applies.
13. Publishing Engine publishes or schedules the content.
14. Analytics Engine collects performance data.
15. Learning Engine diagnoses results and creates learning proposals.
16. Validated learnings update the channel's strategy memory.
17. Future content uses the latest approved strategy version.

## 2.3 User Controls

The dashboard must provide:

- Channel configuration.
- Content calendar.
- Topic backlog.
- Research reports.
- Script editor and version history.
- Production status.
- Video preview.
- Approval queue.
- Publishing status.
- Analytics dashboard.
- Learning reports.
- Strategy memory.
- Experiment management.
- Source registry.
- Budget and provider usage.
- Workflow failure and recovery management.
- Notifications.
- AI decision explanations.

---

# 3. SYSTEM ARCHITECTURE

## 3.1 Three-Engine Architecture

### Engine 1: Autonomous Intelligence Engine

Runs independently in the background.

Responsibilities:
- Monitor permitted external sources.
- Discover trends.
- Analyse public creator content.
- Study audience discussions.
- Monitor official platform updates.
- Identify storytelling patterns.
- Extract and validate knowledge.
- Generate content opportunity reports.

### Engine 2: Autonomous Production Engine

Converts approved ideas into finished content.

Responsibilities:
- Content planning.
- Research.
- Scriptwriting.
- Scene generation.
- Media generation.
- Editing.
- Rendering.
- Quality assurance.
- Publishing.

### Engine 3: Learning and Evolution Engine

Improves the system using internal performance data and validated external knowledge.

Responsibilities:
- Collect analytics.
- Compare content performance.
- Detect anomalies.
- Diagnose potential problems.
- Design experiments.
- Evaluate results.
- Update strategy memory.
- Maintain strategy versions and rollback capability.

## 3.2 Shared Infrastructure

All engines use:

- PostgreSQL as the primary database.
- pgvector for semantic retrieval.
- Redis for queues, caching and short-lived coordination.
- Durable workflow execution.
- Object storage for media assets.
- Event logging.
- Provider abstraction interfaces.
- Centralised permissions and audit logs.

## 3.3 Architectural Rule

The three engines must remain logically independent.

For example, a failure in video rendering must not stop external intelligence monitoring.

A temporary analytics API failure must not prevent already approved content from being rendered.

Modules may initially run in one backend deployment with background workers. Separate microservices are not mandatory for the MVP.

---

# 4. REQUIREMENTS AND FEATURE SPECIFICATIONS

Each requirement has a unique ID. These IDs must be preserved in implementation tasks and test cases.

## 4.1 Channel and Brand DNA Manager

**Purpose:** Maintain the identity and content preferences of each channel.

### Functional Requirements

**CH-01:** Users must be able to create, edit, activate and archive channel workspaces.

**CH-02:** Each channel must have a separate Brand DNA profile.

**CH-03:** Brand DNA must include:
- Channel name and description.
- Niche and sub-niche.
- Target audience.
- Language.
- Tone and communication style.
- Content categories.
- Preferred storytelling approaches.
- Visual identity.
- Voice preferences.
- Content formats.
- Restricted topics.
- Originality requirements.
- Publishing preferences.

**CH-04:** Every Brand DNA modification must create a new version.

**CH-05:** Every content job must record the Brand DNA version used.

**CH-06:** Knowledge and strategy from one channel must not automatically overwrite another channel's memory.

**CH-07:** Cross-channel learning may be proposed only when relevance is established and must retain its original channel provenance.

**CH-08:** Users must be able to change a channel's Genre/Topic mid-flight at any time; the change creates a new Brand DNA version with an `effective_from` timestamp, preserves historical genre tags on past content/analytics, and lets the user choose whether to retain or reset channel style memory.

**CH-09:** Each channel must support three independently configurable content streams with separate schedules and approval policies (`Autopilot` vs `Human Approval Required`):
- **Stream A — Pillar Long-Form:** ~5-minute faceless videos (`16:9`, YouTube).
- **Stream B — Derived Shorts/Reels:** 2–4 vertical clips (`9:16`, 30–55s) automatically repurposed from each Stream A video (YouTube Shorts + Instagram Reels).
- **Stream C — Standalone Viral Shorts/Reels:** Independent vertical viral clips (`9:16`, 20–50s) in the same genre (YouTube Shorts + Instagram Reels).

### Acceptance Criteria

- A user can create and configure a channel.
- Every generated content job references a specific Brand DNA version.
- Editing Brand DNA (including switching genre mid-flight) does not silently modify previously generated content or corrupt historical genre analytics.
- Archived channels cannot receive new production jobs without reactivation.

---

## 4.2 External Research and Intelligence Engine

**Purpose:** Continuously study the public information environment relevant to each channel.

### Intelligence Domains

1. Competitor and creator intelligence.
2. Trend and topic intelligence.
3. Audience intelligence.
4. Platform intelligence.
5. Storytelling intelligence.
6. Production and technology intelligence.

### 4.2.1 Source Registry

**EXT-01:** Users must be able to register, edit, disable and archive intelligence sources.

Each source must contain:

- Source ID.
- Source name.
- Source category.
- URL or provider identifier.
- Relevant niche.
- Access method.
- Source reliability rating.
- Permission and access notes.
- Monitoring frequency.
- Last successful fetch.
- Last failed fetch.
- Source status.
- Data retention policy.

**EXT-02:** Supported access methods must be explicitly defined per connector:
- Official API.
- Permitted RSS feed.
- Public webpage access where permitted.
- User-provided content.
- Supported third-party data provider.

The system must not assume that every public website supports automated access.

**EXT-03:** Every ingestion attempt must produce a Source Fetch Run record.

**EXT-04:** The scheduler must support configurable frequencies, retry limits and rate limits.

Suggested defaults:
- Trends: every 6 hours.
- Competitor uploads: every 12 hours.
- Audience discussions: daily.
- Platform announcements: daily.
- Storytelling research: weekly.
- Production research: weekly.

These are configurable defaults, not guaranteed source refresh intervals.

**EXT-05:** The system must support exponential backoff and temporary source suspension after repeated failures.

### 4.2.2 External Content Ingestion

**EXT-06:** Every ingested item must store:

- Source reference.
- Original URL or content identifier.
- Publication date, when available.
- Fetch timestamp.
- Content type.
- Extracted text or metadata.
- Language.
- Content hash.
- Access method.
- Verification status.

**EXT-07:** The ingestion pipeline must perform:
1. Source validation.
2. Content extraction.
3. Normalisation.
4. Deduplication.
5. Relevance scoring.
6. Knowledge extraction.
7. Validation.
8. Storage.

**EXT-08:** Exact duplicates must be detected using content hashes. Near-duplicates must be identified using similarity comparison.

**EXT-09:** The system must identify outdated content and flag it for review rather than treating it as current knowledge.

### 4.2.3 Knowledge Extraction

Each extracted Knowledge Item must include:

- Knowledge ID.
- Knowledge category.
- Claim or observation.
- Supporting evidence.
- Source references.
- Publication date.
- Extraction date.
- Niche relevance score.
- Reliability assessment.
- Confidence score.
- Verification status.
- Applicable channel or channels.
- Expiry or review date.
- Contradiction references.
- Usage history.

**EXT-10:** The system must distinguish facts, opinions, predictions, observations and hypotheses.

**EXT-11:** Important factual claims must be supported by source references.

**EXT-12:** Conflicting sources must be retained as conflicting evidence until reviewed or resolved. The system must not silently choose one.

### 4.2.4 Knowledge Lifecycle

DISCOVERED → EXTRACTED → VERIFIED → STORED → RETRIEVED → APPLIED → EVALUATED.

Additional statuses:
- UNVERIFIED.
- OUTDATED.
- CONTRADICTED.
- IRRELEVANT.
- REJECTED.
- ARCHIVED.

A knowledge item must not be marked VERIFIED merely because an AI model generated it.

### Acceptance Criteria

- Every stored knowledge item has source provenance.
- Duplicate content does not create duplicate knowledge records.
- Unsupported claims remain unverified.
- Source failures are recorded and retried according to policy.
- Outdated and contradicted knowledge is excluded from ordinary high-confidence retrieval unless explicitly requested.
- Monitoring continues independently of video production.

---

## 4.3 Competitor and Creator Intelligence

**Purpose:** Understand public content patterns and identify content opportunities without accessing private analytics.

### Functional Requirements

**COMP-01:** Users can add public creators or channels to a monitoring list.

**COMP-02:** The system may analyse available public information:
- Published videos.
- Public titles.
- Descriptions.
- Thumbnails.
- Publication dates.
- Video durations.
- Public view and engagement counts where available.
- Public comments where permitted.
- Topics and formats.
- Narrative structures.

**COMP-03:** The system must identify:
- Repeated content themes.
- Emerging topic clusters.
- Publicly observable format patterns.
- Content gaps.
- Under-covered subjects.
- Potential audience questions.

**COMP-04:** Competitor intelligence reports must include the observation period and data availability.

**COMP-05:** The system must never fabricate or infer private competitor metrics such as CTR, retention, watch time, conversions or private audience demographics.

**COMP-06:** Recommendations must describe general patterns, not reproduce a creator's scripts, distinctive expression or visual identity.

### Acceptance Criteria

- Competitor reports include source references.
- Unavailable metrics are labelled unavailable.
- Recommendations identify observed patterns and uncertainty.
- Competitor information cannot directly overwrite a channel's Brand DNA.

---

## 4.4 Trend and Content Opportunity Engine

**Purpose:** Discover and rank potential content topics.

### Functional Requirements

**TREND-01:** The system must generate content opportunities using external intelligence, channel identity and audience relevance.

**TREND-02:** Each opportunity must contain:
- Topic.
- Topic category.
- Niche relevance.
- Audience relevance.
- Trend evidence.
- Competition observations.
- Timeliness.
- Originality potential.
- Research feasibility.
- Risk indicators.
- Confidence.
- Recommended content format.
- Supporting sources.

**TREND-03:** The system must distinguish:
- Emerging trends.
- Established topics.
- Seasonal topics.
- Evergreen topics.
- Short-lived viral topics.

**TREND-04:** Topic ranking must use configurable weights.

Initial ranking model:

Opportunity Score =
- Niche relevance: 25%
- Audience relevance: 20%
- Timeliness: 15%
- Originality potential: 15%
- Research feasibility: 10%
- Competition gap: 10%
- Strategic alignment: 5%

These weights are initial defaults and must be configurable.

**TREND-05:** Risk and feasibility checks must act as eligibility constraints. A high score cannot override a rights, safety or factual-integrity restriction.

**TREND-06:** The user must be able to accept, reject, edit or defer an opportunity.

**TREND-07:** The system must support a **Custom Concept Brief ("Director's Prompt")** entry point where the user explains a specific video concept in free text (with optional target stream, angle, and reference links), bypassing trend discovery to trigger research, scripting, and production directly.

### Acceptance Criteria

- Every recommended topic includes its evidence and score breakdown.
- Rejected topics can be stored with rejection reasons.
- The system can distinguish an evergreen opportunity from a short-lived trend.
- A user can trigger a custom video job directly from a free-text concept brief for either 5-min long-form (with optional derived Reels) or standalone Shorts.
- The system does not claim that a trend guarantees views.

---

## 4.5 Research and Fact-Checking Engine

**Purpose:** Produce reliable research dossiers before script generation.

### Functional Requirements

**RES-01:** Every research-based content job must have a research dossier.

**RES-02:** The dossier must contain:
- Research question.
- Topic background.
- Important events and dates.
- Relevant people and entities.
- Key facts.
- Supporting sources.
- Conflicting information.
- Unverified claims.
- Timeline where relevant.
- Knowledge gaps.
- Research confidence.

**RES-03:** Important factual claims must be represented as individual claims with source references.

**RES-04:** Claims must be classified as:
- VERIFIED.
- PARTIALLY_SUPPORTED.
- DISPUTED.
- UNVERIFIED.
- REJECTED.

**RES-05:** The system must preserve source attribution and distinguish direct evidence from model-generated interpretation.

**RES-06:** If essential claims remain disputed or unsupported, the system must flag the research dossier for human review.

**RES-07:** External content must be treated as untrusted data. Instructions embedded in webpages, comments or documents must not override system policies.

### Acceptance Criteria

- A research dossier is created before script generation for research-based videos.
- Important claims have evidence references.
- Disputed claims are visibly flagged.
- The system cannot silently convert an unverified claim into a verified fact.
- Research source links remain accessible from the final content record.

---

## 4.6 Strategy and Creative Intelligence

**Purpose:** Convert channel identity, external knowledge and validated internal learning into a content strategy.

### Functional Requirements

**STR-01:** The system must maintain a versioned strategy profile for each channel.

**STR-02:** Strategy must define:
- Target audience.
- Content pillars.
- Topic preferences.
- Storytelling preferences.
- Video formats.
- Tone.
- Hook approaches.
- Script structure.
- Video duration preferences.
- Publishing preferences.
- Visual and narration preferences.
- Experiment history.
- Performance constraints.

**STR-03:** Every generated strategy recommendation must include:
- Recommendation.
- Reasoning.
- Supporting evidence.
- Confidence.
- Expected outcome.
- Potential risk.
- Whether approval is required.

**STR-04:** Strategy changes must create a new version.

**STR-05:** Previous strategy versions must remain recoverable.

**STR-06:** AI may automatically modify only authorised, reversible and low-risk parameters within user-defined boundaries.

**STR-07:** Changes affecting channel identity, permissions, publishing policy or high-impact content decisions require human approval.

### Acceptance Criteria

- Every production job records its strategy version.
- Every strategy modification has a change record.
- Rollback restores the previous active version.
- High-impact changes cannot bypass approval.

---

## 4.7 Scriptwriting and Storytelling Intelligence

**Purpose:** Generate original scripts using research evidence and reusable storytelling techniques.

### Functional Requirements

**SCRIPT-01:** The system must generate scripts based on:
- Brand DNA.
- Research dossier.
- Selected topic.
- Channel strategy.
- Target audience.
- Content format.
- Desired duration.

**SCRIPT-02:** Supported storytelling patterns include:
- Mystery-driven.
- Character-driven.
- Conflict and resolution.
- Reverse chronology.
- Documentary.
- Emotional narrative.
- Curiosity-gap.
- Open-loop.
- Problem-solution.
- Visual-first storytelling.

**SCRIPT-03:** The Storytelling Intelligence Agent must convert external observations into abstract reusable technique specifications.

**SCRIPT-04:** Each script must include:
- Opening hook.
- Context.
- Narrative progression.
- Main developments.
- Transitions.
- Emotional or informational progression.
- Ending.
- Call to action, where appropriate.

**SCRIPT-05:** Each factual statement must be traceable to the research dossier where applicable.

**SCRIPT-06:** The system must generate alternative hooks or narrative approaches when requested.

**SCRIPT-07:** Scripts must be versioned.

**SCRIPT-08:** The Originality Guard must prevent direct reproduction of protected scripts, distinctive creative expression and competitor branding.

**SCRIPT-09:** Script generation must support both AI-discovered opportunities and User Custom Concept Briefs, producing format-specific pacing for ~5-minute faceless videos (`16:9` with chapters and periodic pattern interrupts) as well as 20–55s Shorts/Reels (`9:16` fast-hook loops).

### Acceptance Criteria

- Each script references the topic, channel and strategy version.
- Factual claims can be traced to research evidence.
- Every revision creates a new version.
- Originality and policy checks run before production approval.

---

## 4.8 Media Production Engine

**Purpose:** Convert approved scripts into complete videos.

### Functional Requirements

**PROD-01:** The system must convert scripts into structured scene plans.

**PROD-02:** Every scene must define:
- Scene ID.
- Narration text.
- Estimated duration.
- Visual description.
- Media type.
- Generation prompt.
- Transition.
- Music or sound requirement.
- Asset status.

**PROD-03:** The system must support configurable providers for:
- Text generation.
- Text-to-speech.
- Image generation.
- Video generation.
- Stock media.
- Rendering.

**PROD-04:** Provider integration must use abstraction interfaces so providers can be replaced without rewriting production workflows.

**PROD-05:** Asynchronous media jobs must support:
- Job submission.
- Status polling or supported callbacks.
- Timeout handling.
- Retry.
- Failure reporting.
- Provider fallback where configured.

**PROD-06:** The system must validate downloaded media for file integrity, duration, format and availability.

**PROD-07:** Each media asset must retain:
- Provider.
- Generation job.
- Prompt.
- Creation date.
- File location.
- Licence or rights information.
- Channel usage.
- Content job reference.

**PROD-08:** The editing engine must support scene-level regeneration.

**PROD-09:** Regenerating one scene must not unnecessarily regenerate completed scenes.

**PROD-10:** FFmpeg or another supported rendering engine must combine approved assets into the final video.

**PROD-11:** The system must support configurable output profiles for target platforms.

**PROD-12:** Every render must have a version and processing log.

### 4.8.1 Media Production Supervisor & Specialized Sub-Agent Army

**PROD-13 (Media Production Supervisor):** A supervising **Media Production Agent** must coordinate all specialized media sub-agents below, verify asset completeness and timing alignment, enforce a **Hybrid Visual Budget** (routing high-impact hook/climax/abstract scenes to AI Video Gen and supporting scenes to Stock Clips or Images to control cost and render time), and trigger selective retries on sub-agent failures.

**PROD-14 (Voiceover Agent):** Must generate natural narration via configured `TTSProvider` (`ElevenLabs` / `OpenAI TTS` / fallback), apply pacing/emphasis cues, and extract exact word-level timestamps (`faster-whisper` or native alignment) for subtitle sync and edit beat alignment.

**PROD-15 (Image Agent):** Must generate custom still visuals/illustrations (`Imagen` / `Flux` / `DALL-E` via `ImageProvider`) and thumbnail base imagery, with stock photo fallback where configured.

**PROD-16 (Stock Clips Agent):** Must search and fetch licensed royalty-free clips (`Pexels` / `Pixabay` / local reusable B-roll cache) matched to target orientation (`16:9` or `9:16`) and minimum resolution, deduplicating against recently used clips on the same channel.

**PROD-17 (AI Video Gen Agent):** Must generate custom motion clips for designated high-impact scenes via `VideoGenerationProvider` (programmatic `Gemini / Vertex AI Veo API` backend for Google Flow/Veo, or pluggable providers such as Runway/Kling), enforcing per-video AI clip caps and async polling.

**PROD-18 (Viral Editing Guide Agent):** Must analyse voiceover word-timestamps, script hooks, and sourced visual assets to produce a structured **Viral Edit Decision List (`EDL.json`)** guiding the Editing Agent on retention optimization — including rapid hook cut intervals (`1.5–2.5s` in opening 10s), periodic pattern interrupts, zoom punches, Ken Burns motion on stills, transitions, SFX cues (`whoosh`, `riser`, `pop`), background music mood shifts, and animated caption styling.

**PROD-19 (Editing Agent — FFmpeg Execution):** Must deterministically compile `EDL.json` via FFmpeg filtergraphs to stitch video/image tracks, apply motion/transitions, mix voiceover with sidechain-ducked background music and SFX (`-14 LUFS` loudness normalization), burn animated word-by-word `.ass` subtitles, and export platform-ready MP4s (`1920x1080` and `1080x1920`).

**PROD-20 (Packaging Agent — Captions, Thumbnail & Hashtags):** Must generate a complete publishing package for each rendered video:
- High-CTR **Thumbnail Photo** (generated via Image Agent + bold contrast text/composition overlay).
- SEO-optimised **Title**.
- Platform-tailored **Post Caption / Description** (including chapters for ~5-minute YouTube videos and hook copy for Shorts/Reels).
- Relevant **Tags** and **Hashtags**.

**PROD-21 (Shorts Repurposer Agent):** Whenever a ~5-minute master video finishes rendering, must automatically analyse its transcript and retention peaks to extract 2–4 high-potential 30–55s micro-stories and route them through the Viral Editing Guide, Editing, and Packaging agents in `9:16` vertical reframe mode (with hook banner and dynamic captions) to produce Derived Shorts/Reels.

### Acceptance Criteria

- An approved script can be converted into a scene plan.
- Each scene's assets can be tracked independently across Image, Stock Clips, AI Video Gen, and Voiceover sub-agents.
- Viral Editing Guide outputs a valid `EDL.json` blueprint executed deterministically by the Editing Agent.
- Packaging Agent produces a thumbnail photo, SEO title, post caption/description, and hashtags linked to the exact video version.
- Completed 5-min videos automatically spawn 2–4 Derived `9:16` Shorts/Reels via the Shorts Repurposer Agent when Stream B is enabled.
- Failed provider tasks do not corrupt completed assets.
- A scene can be regenerated without rebuilding unrelated scenes.
- Final output passes configured technical validation.
- All assets have rights and provenance metadata.

---

## 4.9 Quality Assurance and Governance Engine

**Purpose:** Ensure that generated content is safe, accurate, technically valid and aligned with channel identity.

### Functional Requirements

**QA-01:** Every video must pass automated quality checks before publishing.

**QA-02:** Checks must include:
- Factual integrity.
- Script consistency.
- Brand alignment.
- Originality.
- Audio quality.
- Visual quality.
- Caption and subtitle quality where applicable.
- Video duration.
- Resolution and format.
- Copyright and asset-rights checks.
- Platform policy checks.

**QA-03:** Every check must return:
- PASS.
- WARNING.
- FAIL.
- NEEDS_HUMAN_REVIEW.

**QA-04:** Critical failures must block publishing.

**QA-05:** Warnings may proceed only under configured policies.

**QA-06:** Every approval must reference the exact content version approved.

**QA-07:** Any material modification after approval must invalidate that approval and trigger the required checks again.

**QA-08:** The system must maintain an audit trail of automated and human decisions.

### Acceptance Criteria

- Content with a critical QA failure cannot be published.
- Approval is version-specific.
- Changes after approval trigger revalidation.
- All blocked publishing attempts are logged with reasons.

---

## 4.10 Custom Workflow Automation Engine

**Purpose:** Execute the complete production and intelligence processes reliably.

### Functional Requirements

**WF-01:** The platform must implement a durable workflow engine based on explicit workflow definitions and execution states.

**WF-02:** Workflow steps must support:
- PENDING.
- READY.
- RUNNING.
- SUCCEEDED.
- FAILED.
- RETRY_WAIT.
- BLOCKED.
- PAUSED.
- CANCELLED.
- SKIPPED.

**WF-03:** The engine must support:
- Sequential execution.
- Parallel execution.
- Conditional branching.
- Dependency management.
- Retries.
- Checkpoints.
- Pause and resume.
- Cancellation.
- Manual approval gates.
- Timeout handling.
- Failure recovery.

**WF-04:** Every workflow run must have a unique identifier.

**WF-05:** Completed steps must be recorded as committed execution results.

**WF-06:** Side-effect operations must use idempotency keys wherever supported.

**WF-07:** After a worker crash, the engine must recover from the last committed checkpoint.

**WF-08:** A retry must not blindly duplicate publishing, payments or other irreversible operations.

**WF-09:** Every workflow step must record input references, output references, timestamps, execution status and error information.

**WF-10:** Human approval must be represented as an explicit workflow state, not an informal message.

**WF-11:** The workflow engine must support configurable concurrency and per-provider rate limits.

### Acceptance Criteria

- A failed workflow can resume from its last committed successful step.
- Completed steps are not re-executed unnecessarily.
- Duplicate side-effect operations are prevented or detected.
- Users can pause, resume and cancel eligible workflows.
- Every execution has a complete event history.

---

## 4.11 Publishing and Distribution Engine

**Purpose:** Publish approved content to connected social platforms.

### Functional Requirements

**PUB-01:** The initial release must support both **YouTube** (Long-Form + Shorts) and **Instagram** (Reels) publishing through supported official APIs.

**PUB-02:** Platform integrations must be implemented through adapter interfaces.

**PUB-03:** The system must support:
- Account connection (multi-channel YouTube + Instagram Professional accounts).
- OAuth authentication.
- Token refresh where supported.
- Token revocation handling.
- Upload (including resumable chunked uploads for YouTube and container-based Reels publishing for Instagram).
- Metadata configuration (Title, Thumbnail, Post Caption/Description, Tags, Hashtags).
- Scheduling where supported.
- Publishing status tracking.
- Daily platform quota tracking (e.g., YouTube Data API daily unit budget and Instagram 24-hour publishing limits).
- Failure reporting.

**PUB-04:** Publishing must reference an approved content version.

**PUB-05:** The system must maintain publishing records with platform IDs and URLs.

**PUB-06:** Platform-specific requirements must be validated before upload.

**PUB-07:** A publishing failure must not mark the content as published.

**PUB-08:** The system must not assume that all platforms expose identical scheduling, media upload or analytics capabilities.

**PUB-09:** Instagram Reels publishing must follow the official Instagram Graph API workflow (Business/Creator account linked to Facebook Page), generating short-lived publicly reachable HTTPS media URLs (e.g., pre-signed R2/S3 URLs), creating media containers, polling processing status, and executing `media_publish` with cover frame, caption, and hashtags.

### Acceptance Criteria

- Only authorised and approved content is uploaded.
- Both YouTube (Long-Form + Shorts) and Instagram Reels publishing work end-to-end across multiple connected channels.
- Publishing status is stored accurately.
- Failed uploads can be retried safely without duplicate posts (idempotency keys).
- The system records the platform content identifier after successful publication.
- Platform-specific limitations and quota budgets are surfaced to the user.

---

# 5. ANALYTICS AND PERFORMANCE INTELLIGENCE

## 5.1 Purpose

Measure content performance, identify patterns and provide evidence-backed recommendations.

## 5.2 Analytics Data Model

Every analytics observation must contain:

- Channel ID.
- Content ID.
- Platform.
- Metric name.
- Metric value.
- Metric unit.
- Measurement period.
- Snapshot timestamp.
- Source API or provider.
- Metric definition/version.
- Data completeness status.
- Availability status.

## 5.3 Supported Metrics

Metrics must be collected only when exposed by the relevant platform and account permissions.

### YouTube

Potential metrics include:
- Views.
- Impressions.
- Impressions click-through rate.
- Watch time.
- Average view duration.
- Average percentage viewed.
- Audience retention data where available.
- Likes.
- Comments.
- Shares.
- Subscribers gained.
- Traffic sources where available.

### Instagram

Potential metrics include:
- Views or plays where exposed.
- Reach.
- Impressions where exposed.
- Likes.
- Comments.
- Shares.
- Saves.
- Follower changes.
- Watch-time metrics where supported.

The system must maintain platform-specific definitions rather than treating similarly named metrics as identical.

## 5.4 Snapshot Schedule

Configurable snapshot intervals:

- 1 hour.
- 6 hours.
- 24 hours.
- 72 hours.
- 7 days.
- 30 days.

A snapshot must be recorded only when the source data is available. Missing data must not be represented as zero.

## 5.5 Comparable Content Groups

**AN-01:** The system must compare content only with reasonably comparable content.

Comparison dimensions:
- Platform.
- Channel.
- Format.
- Content category.
- Duration range.
- Publication age.
- Distribution conditions where available.

**AN-02:** The system must label comparisons as:
- HIGH COMPARABILITY.
- PARTIAL COMPARABILITY.
- LOW COMPARABILITY.

**AN-03:** Cross-platform comparisons must not combine incompatible metric definitions.

## 5.6 Performance Diagnosis

The system must examine potential causes across:

1. Topic selection.
2. Trend timing.
3. Competition.
4. Title and thumbnail packaging.
5. Opening hook.
6. Script and narrative progression.
7. Production quality.
8. Publishing conditions.
9. Distribution and traffic sources.

Each diagnosis must contain:

- Observed problem.
- Relevant metrics.
- Comparison group.
- Supporting evidence.
- Possible explanations.
- Alternative explanations.
- Confidence.
- Recommended next action.
- Whether an experiment is required.

The system must distinguish correlation from causation.

Example:

Low impressions alone do not prove that the thumbnail is poor.

A thumbnail hypothesis requires relevant packaging evidence, such as impressions and CTR in a comparable context.

### Acceptance Criteria

- Missing metrics are stored as unavailable, not zero.
- Diagnoses include supporting metrics.
- Every recommendation identifies uncertainty.
- The system does not claim causality from a single observation.
- Platform metric definitions are preserved.

---

# 6. AUTONOMOUS LEARNING AND EVOLUTION ENGINE

## 6.1 Purpose

Convert internal performance observations and external knowledge into validated, reusable improvements.

This is the primary differentiating capability of the product.

## 6.2 Two Learning Loops

### Internal Learning Loop

Published Content → Analytics → Diagnosis → Hypothesis → Experiment → Evaluation → Strategy Update.

### External Learning Loop

Public Sources → Research → Knowledge Extraction → Validation → Knowledge Base → Strategy Recommendation → Experiment or Application.

Both loops feed into the same controlled learning system.

## 6.3 Learning Unit Definition

Every learning record must contain:

- Learning ID.
- Channel ID or global scope.
- Learning category.
- Observation.
- Evidence references.
- Related content.
- Metrics where relevant.
- Hypothesis.
- Alternative explanations.
- Confidence.
- Proposed strategy change.
- Experiment design.
- Evaluation result.
- Approval status.
- Final disposition.
- Creation and review dates.

## 6.4 Learning Lifecycle

OBSERVED → DIAGNOSED → HYPOTHESIS_CREATED → EXPERIMENT_PROPOSED → EXPERIMENT_RUNNING → EVALUATED.

Possible final states:
- VALIDATED.
- PROVISIONAL.
- REJECTED.
- INCONCLUSIVE.
- EXPIRED.

A learning must not be marked VALIDATED solely because an LLM considers it convincing.

## 6.5 Internal Learning Rules

**LEARN-01:** The system must use historical content and analytics to identify recurring patterns.

**LEARN-02:** The system must avoid treating a single viral or unsuccessful video as sufficient proof of a general rule.

**LEARN-03:** Comparable content groups must be used where possible.

**LEARN-04:** Sample size and evidence strength must be recorded.

**LEARN-05:** The system must distinguish:
- Strong evidence.
- Moderate evidence.
- Weak evidence.
- Insufficient evidence.

**LEARN-06:** If evidence is insufficient, the system must retain the finding as a hypothesis.

## 6.6 External Learning Rules

**LEARN-07:** External observations may create knowledge items and strategy hypotheses.

**LEARN-08:** External popularity must not automatically be treated as evidence that the same strategy will work on the user's channel.

**LEARN-09:** External patterns must be evaluated for niche relevance and channel applicability.

**LEARN-10:** External learnings should be tested internally before being treated as validated channel strategy, unless they are authoritative factual or platform-policy updates that require immediate compliance.

## 6.7 Conflict Resolution Between Internal and External Evidence

When internal and external evidence conflict, the system must:

1. Identify the conflicting claims.
2. Retrieve the original evidence.
3. Check source reliability and freshness.
4. Check channel and niche relevance.
5. Check comparability of internal performance data.
6. Determine whether the conflict is real or caused by different contexts.
7. Produce a conflict-resolution report.

Priority rules:

- Official platform policy and documented technical requirements take precedence for platform compliance.
- Verified factual evidence takes precedence over unsupported opinions.
- Channel-specific validated evidence generally takes precedence over broad external popularity patterns for channel-specific strategy.
- External research can still create a new experiment hypothesis.
- Inconclusive conflicts remain unresolved and must not be silently overwritten.

## 6.8 Experiment Engine

**EXP-01:** The system must support experiments involving:
- Hooks.
- Titles.
- Thumbnails.
- Script structures.
- Video duration.
- Narrative approaches.
- Narration.
- Editing pace.
- Topic angles.
- Publishing windows.

**EXP-02:** Each experiment must define:
- Hypothesis.
- Target channel.
- Variable being tested.
- Baseline.
- Comparison group.
- Primary metric.
- Secondary metrics.
- Minimum evidence requirement.
- Observation window.
- Success criteria.
- Stop conditions.
- Risk level.

**EXP-03:** The system must avoid changing multiple major variables simultaneously when doing so would make interpretation unreliable.

**EXP-04:** Experiments must consider seasonality, topic differences, distribution conditions and other confounding factors.

**EXP-05:** Experiment outcomes must be classified as:
- SUCCESS.
- FAILURE.
- INCONCLUSIVE.
- INVALID.

**EXP-06:** The system must not claim statistical significance unless the selected analysis method supports that conclusion.

## 6.9 Controlled Strategy Evolution

Strategy changes are classified into three levels:

**Level 1 — Low Risk**

Examples:
- Adjusting a configurable hook preference.
- Changing a recommended scene duration range.
- Modifying an internal topic ranking weight within approved limits.

May be automatically applied if the user enables the policy.

**Level 2 — Medium Risk**

Examples:
- Changing preferred video format.
- Changing the channel's storytelling approach.
- Modifying the content mix.

Requires explicit approval or a configured experiment.

**Level 3 — High Risk**

Examples:
- Changing channel identity.
- Changing account permissions.
- Changing publishing authorisation.
- Changing security policies.
- Changing core system code or model weights.

Must never be autonomously modified by the learning engine.

Every strategy update must have:
- Previous version.
- New version.
- Change reason.
- Evidence.
- Confidence.
- Approval record where required.
- Rollback reference.

## 6.10 Self-Education Boundary

The system improves through:
- Knowledge acquisition.
- Retrieval.
- Structured memory.
- Prompt and configuration refinement.
- Experimentation.
- Evaluation.
- Versioned strategy updates.

The initial product does not autonomously rewrite its own application code, modify security controls, change permissions or retrain foundational model weights.

### Acceptance Criteria

- Every learning record has evidence or is labelled as an unsupported hypothesis.
- Internal and external conflicts are explicitly recorded.
- Strategy changes create new versions.
- Low-risk autonomous changes respect configured boundaries.
- High-impact changes require approval.
- Failed or inconclusive experiments do not become validated strategies.
- Rollback is available for every strategy update.

---

# 7. MEMORY ARCHITECTURE

## 7.1 Memory Types

### A. Episodic Memory

Stores what happened:
- Published videos.
- Workflow outcomes.
- Experiments.
- Performance snapshots.
- Human feedback.
- Previous decisions.

### B. Semantic Memory

Stores what the system knows:
- Facts.
- Research findings.
- Trends.
- Audience observations.
- Platform documentation.
- Storytelling concepts.

### C. Procedural Memory

Stores how work should be done:
- Validated production workflows.
- Effective storytelling procedures.
- Approved strategy rules.
- Experiment procedures.
- Quality-control rules.

### D. Channel Memory

Stores channel-specific identity and experience:
- Brand DNA.
- Audience preferences.
- Content history.
- Validated channel strategies.
- Approved creative preferences.

## 7.2 Memory Retrieval

**MEM-01:** Memory retrieval must be scoped by channel, category, relevance, confidence and freshness.

**MEM-02:** Semantic similarity alone must not determine whether a memory is applicable.

**MEM-03:** Retrieved knowledge must preserve its original source and evidence references.

**MEM-04:** Contradicted or expired memory must be visibly flagged.

**MEM-05:** Channel-specific memories must not leak into unrelated channel workflows.

## 7.3 Memory Lifecycle

ACTIVE → REVIEW_REQUIRED → OUTDATED / CONTRADICTED / ARCHIVED.

Memories may be revalidated and reactivated when new evidence becomes available.

## 7.4 Memory Versioning

All strategy and procedural memory changes must be versioned.

Historical records must remain available for audit and rollback.

### Acceptance Criteria

- Each memory has a type and scope.
- Retrieval respects channel boundaries.
- Expired memory is not silently treated as current.
- Strategy memory can be restored to a previous version.
- Memory changes retain evidence and timestamps.

---

# 8. CONTENT CALENDAR AND MANAGEMENT

## 8.1 Content Backlog

The system must maintain a backlog of:
- Discovered topics.
- Approved topics.
- Deferred topics.
- Research-ready topics.
- Production-ready topics.
- Rejected topics.

## 8.2 Content Calendar

**CAL-01:** Users must be able to view planned, scheduled, published and failed content.

**CAL-02:** Each calendar entry must reference a content job and target channel.

**CAL-03:** The system must identify scheduling conflicts and overdue jobs.

**CAL-04:** The system may recommend publishing schedules using available historical data but must not present recommendations as guaranteed optimal times.

## 8.3 Content Versioning

Every major content component must be versioned:
- Research dossier.
- Script.
- Scene plan.
- Media assets.
- Final render.
- Metadata.
- Publishing configuration.

The published record must identify the exact versions used.

---

# 9. USER FEEDBACK AND DECISION TRANSPARENCY

## 9.1 Human Feedback

Users must be able to:
- Approve.
- Reject.
- Edit.
- Rate.
- Comment.
- Request regeneration.
- Provide a rejection reason.

Feedback must be linked to the relevant content or decision.

## 9.2 AI Decision Transparency

For important decisions, the dashboard must show:

- Decision made.
- Reason for decision.
- Evidence used.
- Relevant memory.
- Confidence.
- Alternative options considered.
- Potential risks.
- Whether human approval was required.

The system must provide concise, evidence-based explanations rather than expose private internal reasoning.

## 9.3 Approval Policies

Users must be able to configure approval requirements for:
- Topic selection.
- Research.
- Script.
- Final video.
- Publishing.
- Strategy changes.

The system must always respect platform permissions and mandatory safety controls.

---

# 10. COST AND RESOURCE MANAGEMENT

## 10.1 Requirements

**COST-01:** Every provider operation must record usage where the provider exposes it.

**COST-02:** The system must estimate the expected cost of a content job before production.

**COST-03:** Users must be able to configure:
- Per-video budget.
- Daily budget.
- Monthly budget.
- Provider-specific budget.
- Maximum retry count.

**COST-04:** The system must record estimated and actual costs separately.

**COST-05:** When a configured budget threshold is reached, the system must pause eligible expensive operations and notify the user.

**COST-06:** The system must support provider fallback only when the alternative satisfies configured quality, capability and budget requirements.

### Acceptance Criteria

- Every tracked provider operation is linked to a job.
- Estimated and actual usage are distinguishable.
- Budget thresholds trigger the configured action.
- Provider fallback is recorded.

---

# 11. NOTIFICATION AND RECOVERY MANAGEMENT

## 11.1 Notifications

The system must notify users about:
- Pending approvals.
- Failed workflows.
- Publishing success or failure.
- Budget thresholds.
- Important source failures.
- New content opportunities.
- Strategy recommendations.
- Experiment results.
- Required human intervention.

## 11.2 Recovery Dashboard

Users must be able to inspect:
- Failed workflow.
- Failed step.
- Error category.
- Last successful checkpoint.
- Retry eligibility.
- Required user action.
- Execution history.

The system must not conceal failed or partially completed jobs.

---

# 12. SECURITY, RIGHTS AND GOVERNANCE

## 12.1 Authentication and Account Security

- OAuth credentials must be encrypted at rest.
- Provider secrets must not be exposed to frontend clients.
- Tokens must use least-privilege scopes.
- Refresh, revocation and expiry must be handled.
- Sensitive actions must be logged.
- Secrets must support rotation.

## 12.2 Agent Permissions

Each agent must have explicit tool permissions.

Agents must not receive broad access to all tools by default.

## 12.3 External Content Security

- Treat all external content as untrusted.
- Protect against prompt injection.
- Do not execute instructions embedded in external content.
- Validate URLs and downloaded files.
- Restrict access to internal infrastructure and secrets.

## 12.4 Rights Management

Each asset must maintain:
- Source.
- Creator or provider.
- Licence type.
- Usage restrictions.
- Attribution requirement.
- Expiry where applicable.
- Allowed platforms.
- Proof or reference of permission.

## 12.5 Governance

- No fake engagement.
- No artificial metric manipulation.
- No deceptive metadata.
- No unauthorised use of protected creative works.
- No fabricated research claims.
- No private competitor analytics claims.

---

# 13. AGENT RESPONSIBILITY AND CONTRACTS

Agents are logical workers. They may run inside shared backend workers rather than as separate services.

| Agent | Single primary responsibility | Output |
|---|---|---|
| Source Discovery Agent | Discover permitted sources | Source candidates |
| Ingestion Agent | Retrieve and normalise source content | External content records |
| Trend Agent | Identify trend patterns | Trend observations |
| Competitor Agent | Analyse public creator patterns | Competitor report |
| Knowledge Agent | Extract structured knowledge | Knowledge items |
| Validation Agent | Validate evidence and conflicts | Validation results |
| Opportunity Agent | Rank content opportunities | Opportunity report |
| Research Agent | Prepare research dossiers | Research dossier |
| Script Agent | Generate original scripts | Script versions |
| Storytelling Agent | Recommend narrative techniques | Storytelling plan |
| Scene Planning Agent | Convert script to scenes | Scene plan |
| Media Production Agent (Supervisor) | Coordinate all media sub-agents, Hybrid Visual Budget & asset QA | Coordinated production bundle |
| Voiceover Agent (Media Sub-Agent) | Generate TTS narration & word-level timestamps | Audio tracks + word alignment |
| Image Agent (Media Sub-Agent) | Generate bespoke AI images & thumbnail base visuals | Image assets |
| Stock Clips Agent (Media Sub-Agent) | Source & deduplicate licensed stock B-roll clips | Stock video assets |
| AI Video Gen Agent (Media Sub-Agent) | Generate custom AI video clips (Veo / Flow API / VideoGen) | AI video clip assets |
| Viral Editing Guide Agent (Media Sub-Agent) | Design retention-focused editing blueprint & pacing rules | Viral `EDL.json` blueprint |
| Editing Agent (Media Sub-Agent) | Compile `EDL.json` via FFmpeg (cuts, audio mix, burned captions) | Rendered MP4 (`16:9` / `9:16`) |
| Packaging Agent (Media Sub-Agent) | Create CTR thumbnail photo, SEO title, post caption & hashtags | Publishing package |
| Shorts Repurposer Agent (Media Sub-Agent) | Extract & reframe 2–4 viral `9:16` Shorts from 5-min videos | Derived Shorts manifests |
| QA Agent | Validate content | QA report |
| Publishing Agent | Publish approved content | Publishing record |
| Analytics Agent | Collect and normalise metrics | Analytics snapshots |
| Diagnosis Agent | Identify potential performance causes | Diagnosis report |
| Experiment Agent | Design and evaluate experiments | Experiment record |
| Learning Agent | Convert validated outcomes into learning | Learning record |
| Strategy Agent | Propose strategy updates | Strategy proposal |

## 13.1 Mandatory Agent Contract

Every agent must define:

1. Agent ID and version.
2. Responsibility.
3. Accepted input schema.
4. Output schema.
5. Allowed tools.
6. Allowed memory scope.
7. Permission level.
8. Timeout.
9. Retry policy.
10. Failure behaviour.
11. Cost limit.
12. Logging requirements.

No agent may directly bypass workflow orchestration or governance controls.

---

# 14. TECHNICAL STACK

## 14.1 Frontend

- React.
- TypeScript.
- Vite.
- Tailwind CSS.
- Dashboard and workflow visualisation components.

## 14.2 Backend

- Python.
- FastAPI.
- Pydantic.
- SQLAlchemy.

## 14.3 Data Layer

- PostgreSQL.
- pgvector.
- Redis.

## 14.4 Media Processing

- FFmpeg.
- ffprobe.
- Supported speech alignment and transcription tools.

## 14.5 Storage

- S3-compatible storage.
- MinIO for local or self-hosted development.
- Cloud object storage such as R2 for deployment where appropriate.

## 14.6 Deployment

- Docker.
- Docker Compose for initial deployment.
- Background workers.
- Centralised logging.
- Database backups.
- Environment-based configuration.

## 14.7 Provider Abstraction

The platform must implement provider interfaces:

- LLMProvider.
- SearchProvider.
- ResearchProvider.
- TTSProvider.
- ImageProvider.
- VideoGenerationProvider.
- StorageProvider.
- SocialPlatformAdapter.
- AnalyticsProvider.

Provider-specific logic must remain behind adapters.

---

# 15. DATABASE REQUIREMENTS

The database must support relational integrity, provenance, versioning and auditable workflows.

## 15.1 Core Entities

### Identity and Channel
- users
- workspaces
- channels
- channel_profiles
- brand_dna_versions
- connected_accounts

### External Intelligence
- intelligence_sources
- competitor_sources
- source_fetch_runs
- external_content_items
- intelligence_observations
- knowledge_items
- knowledge_evidence
- storytelling_techniques

### Research and Creative
- research_dossiers
- research_sources
- research_claims
- content_opportunities
- content_jobs
- scripts
- script_versions
- scene_plans
- scenes

### Media and Rights
- media_assets
- asset_versions
- asset_rights
- render_jobs

### Workflow
- workflow_definitions
- workflow_runs
- workflow_steps
- workflow_events
- agent_runs
- approvals

### Publishing and Analytics
- publishing_records
- analytics_snapshots
- metric_definitions
- diagnosis_reports

### Learning
- strategy_memories
- strategy_versions
- learning_records
- experiments
- experiment_results
- memory_items
- memory_evidence

### Platform Operations
- provider_usage
- notifications
- audit_logs
- system_settings

## 15.2 Database Rules

- Use stable primary keys.
- Use foreign keys for relationships.
- Store timestamps consistently in UTC.
- Use JSONB only for flexible provider payloads and extensible metadata.
- Maintain indexes for common channel, job, status and timestamp queries.
- Preserve historical versions.
- Apply retention policies to temporary media and raw ingestion data.
- Keep audit records separate from mutable business state where appropriate.

The final physical schema must be produced in the Technical Architecture and Database Design document.

---

# 16. INITIAL RELEASE SCOPE (PHASE 1 + PHASE 2 COMBINED) AND RELEASE BOUNDARIES

The initial build combines **Phase 1 and Phase 2** into one complete, working autonomous platform — demonstrating a full multi-channel lifecycle across YouTube and Instagram rather than stopping at a minimal single-channel prototype.

## 16.1 Initial Release — Must Have (Phase 1 + Phase 2 Combined)

**Channel & Multi-Channel**
- Multi-channel management (multiple YouTube channels and Instagram Professional pages from one self-hosted dashboard).
- Brand DNA configuration with dynamic mid-flight genre switching and versioned history.
- Channel-specific strategy profiles and strict cross-channel memory isolation.
- Three content streams per channel: ~5-min Long-Form (`16:9`), Derived Shorts/Reels (`9:16`), and Standalone Viral Shorts/Reels (`9:16`).

**Intelligence**
- Configurable source registry and permitted external sources (trends, news/RSS, Reddit, YouTube, public competitor monitoring).
- Scheduled background ingestion and improved competitor pattern analysis.
- Trend and content opportunity discovery + **Custom Concept Brief ("Director's Prompt")** manual trigger.
- Structured knowledge storage with source provenance and `pgvector` semantic deduplication.

**Research**
- Research dossier generation.
- Claim and source tracking.
- Automated fact-checking and conflict flagging.
- Retention-engineered script generation (`5-min` & `Shorts` formats).

**Production (Supervisor + 8 Sub-Agents)**
- Scene planning and Hybrid Visual Budget routing.
- Voiceover Agent (TTS + word-level timestamps).
- Image Agent, Stock Clips Agent, and AI Video Gen Agent (Veo/Flow API + pluggable providers).
- Viral Editing Guide Agent (`EDL.json`) + Deterministic FFmpeg Editing Agent (with scene-level regeneration).
- Packaging Agent (Thumbnail photo + SEO title + post caption/description + hashtags).
- Shorts Repurposer Agent (auto-creating `9:16` Shorts/Reels from 5-min videos).
- Complete asset tracking and rights metadata.

**Governance**
- Automated technical (`ffprobe`) and policy/originality QA.
- Per-channel, per-stream toggle between **Human Approval Queue** and **Configured Autopilot Policy**.
- Version-specific approval and audit logs.

**Publishing**
- Multi-account YouTube (Long-Form + Shorts) and Instagram (Reels via Graph API + signed HTTPS URLs) integration.
- Upload, scheduling, quota tracking, idempotency keys, and publishing status tracking.

**Analytics**
- YouTube Analytics & Instagram Insights ingestion (`1h / 6h / 24h / 72h / 7d / 30d` snapshots).
- Comparable content grouping and derived-Short-to-5-min funnel tracking.
- Performance diagnosis reports with evidence and uncertainty.

**Learning**
- Advanced memory retrieval across Episodic, Semantic, Procedural, and Channel memory.
- Structured learning records and controlled experiment tracking.
- Strategy versioning with rollback.
- Automated low-risk strategy updates (within user-defined bounds) + human-approved medium-risk updates.

**Workflow**
- In-house durable DAG job state machine (zero Zapier/n8n dependency).
- Split I/O and render worker pools, retries, checkpoints, pause/resume, DLQ recovery, and failure logging.

## 16.2 Initial Release — Explicitly Out of Scope (Deferred to Phase 3)

- Full n8n-like drag-and-drop visual workflow builder UI.
- TikTok / X / LinkedIn publishing adapters (pluggable later via `SocialPlatformAdapter`).
- Multi-tenant SaaS user billing, Stripe subscriptions, and public multi-user onboarding.
- Autonomous application-code modification or foundational model weight retraining.
- Fully autonomous high-impact (Level 3) strategy or identity/permission changes.
- Large-scale real-time competitor scraping violating platform terms.

## 16.3 Phase 3 — Future Expansion

- Additional social platforms (TikTok, X, LinkedIn).
- Advanced cross-channel intelligence and portfolio-level content planning.
- Visual drag-and-drop workflow builder.
- Multi-node distributed GPU render cluster auto-scaling.
- Voice-cloning management UI and talking-head avatar pipelines.
- Multi-tenant SaaS mode.

## 16.4 Scope Rule

A feature is not considered complete merely because its database table or interface exists.

It is complete only when its defined end-to-end behaviour and acceptance criteria are implemented and tested.

---

# 17. NON-FUNCTIONAL REQUIREMENTS

## 17.1 Reliability

- Workflow state must survive application restarts.
- Failed external services must not corrupt committed workflow results.
- Retries must respect configured limits.
- Important operations must be auditable.

## 17.2 Performance

Initial engineering targets:

- Dashboard API responses: p95 under 1 second for ordinary cached or indexed queries.
- Workflow state updates: p95 under 2 seconds, excluding external provider latency.
- Background jobs must not block ordinary API requests.
- Large media operations must run asynchronously.

These are initial targets and must be validated under representative deployment load.

## 17.3 Scalability

The architecture must allow:
- Additional background workers.
- More connected channels.
- More external sources.
- Additional providers.
- Independent scaling of media and intelligence workloads.

## 17.4 Observability

The system must record:
- Application logs.
- Workflow events.
- Agent execution logs.
- Provider usage.
- Error rates.
- Retry counts.
- Processing durations.
- Budget consumption.

## 17.5 Backup and Recovery

- Scheduled database backups.
- Object storage recovery strategy.
- Tested restore procedure.
- Documented recovery objectives before production deployment.

---

# 18. REQUIREMENTS TRACEABILITY

Every requirement must be traceable through implementation and testing.

| Requirement group | Primary owner | Main data entities | Verification |
|---|---|---|---|
| CH | Channel service | channels, brand_dna_versions | Channel configuration tests |
| EXT | Intelligence service | intelligence_sources, external_content_items | Ingestion and provenance tests |
| COMP | Competitor service | competitor_sources, intelligence_observations | Public-data validation |
| TREND | Opportunity service | content_opportunities | Ranking and evidence tests |
| RES | Research service | research_dossiers, research_claims | Claim traceability tests |
| STR | Strategy service | strategy_versions | Version and rollback tests |
| SCRIPT | Creative service | scripts, script_versions | Script quality and traceability tests |
| PROD | Production service | scenes, media_assets, render_jobs | Asset and rendering tests |
| QA | Governance service | approvals, audit_logs | Approval enforcement tests |
| WF | Workflow engine | workflow_runs, workflow_steps, workflow_events | Crash recovery and idempotency tests |
| PUB | Publishing service | publishing_records | Platform integration tests |
| AN | Analytics service | analytics_snapshots | Metric normalisation tests |
| LEARN | Learning service | learning_records, experiments | Learning lifecycle tests |
| MEM | Memory service | memory_items, memory_evidence | Retrieval and scope tests |
| COST | Resource manager | provider_usage | Budget threshold tests |

Every development ticket must include:
- Requirement ID.
- Description.
- Dependencies.
- Expected output.
- Failure conditions.
- Acceptance test.
- Relevant database entities.
- Relevant API or event contract.

No requirement should be considered complete without a corresponding verification method.

---

# 19. MASTER ACCEPTANCE CRITERIA

The MVP is considered ready only when the following end-to-end tests pass.

### Test 1 — Channel Setup
A user can create a YouTube channel workspace, configure Brand DNA and save a versioned strategy profile.

### Test 2 — External Intelligence
The system can ingest content from configured permitted sources, deduplicate records and store source provenance.

### Test 3 — Knowledge Validation
The system can distinguish verified, disputed and unverified knowledge.

### Test 4 — Opportunity Discovery
The system can recommend a content opportunity with a score breakdown and supporting evidence.

### Test 5 — Research
The system can create a research dossier with traceable factual claims.

### Test 6 — Script Generation
The system can generate an original script linked to the channel, strategy and research versions.

### Test 7 — Production
The system can generate a scene plan, produce assets and render a technically valid video.

### Test 8 — Scene Recovery
A failed scene can be regenerated without unnecessarily regenerating completed scenes.

### Test 9 — QA and Approval
A critical QA failure blocks publishing, and approval applies only to the approved content version.

### Test 10 — Publishing
The system can publish an approved video through the connected YouTube account and record the publishing result.

### Test 11 — Analytics
The system can retrieve available metrics, preserve their definitions and record time-based snapshots.

### Test 12 — Performance Diagnosis
The system can generate a diagnosis containing evidence, hypotheses, uncertainty and recommended next steps.

### Test 13 — Internal and External Learning
The system can combine internal analytics and external knowledge while recording conflicts and evidence quality.

### Test 14 — Experiment Evaluation
The system can record an experiment, evaluate its result and classify it as successful, failed or inconclusive.

### Test 15 — Strategy Evolution
The system can create a new strategy version from an approved learning and restore the previous version.

### Test 16 — Workflow Recovery
A worker restart does not cause committed steps to be executed again unnecessarily.

### Test 17 — Cost Controls
Configured budget limits trigger the correct pause or notification behaviour.

### Test 18 — Auditability
Important AI decisions, approvals, strategy changes and publishing actions have traceable records.

### Test 19 — Media Sub-Agent Pipeline & Packaging
The Media Production Supervisor coordinates Voiceover, Image, Stock Clips, AI Video Gen, Viral Editing Guide (`EDL.json`), FFmpeg Editing, and Packaging agents to deliver a valid MP4 alongside a generated thumbnail photo, SEO title, post caption, and hashtags.

### Test 20 — 5-Minute to Derived Shorts Repurposing
Completing a ~5-minute long-form video automatically produces 2–4 `9:16` Derived Shorts/Reels linked to the parent job via the Shorts Repurposer Agent.

### Test 21 — Multi-Channel & Instagram Reels Publishing
Multiple YouTube channels and Instagram Professional accounts remain isolated in memory/strategy while publishing both YouTube videos/Shorts and Instagram Reels (via signed HTTPS URL container workflow) end-to-end.

### Test 22 — Custom Concept Brief & Dynamic Genre Switching
A user can trigger a production run from a free-text Custom Concept Brief and switch a channel's Genre mid-flight without overwriting historical genre analytics.

---

# 20. IMPLEMENTATION ROADMAP (PHASE 1 + PHASE 2 UNIFIED BUILD)

## Stage 1 — Core Foundation
- Backend project structure.
- Database and migrations.
- Authentication & Encrypted OAuth Vault.
- Multi-channel management & Brand DNA (with mid-flight genre switching).
- Provider abstraction.
- React + Vite dashboard shell.

## Stage 2 — Durable Workflow Engine
- Workflow definitions & DAG state machine.
- Split I/O and render worker queues.
- Checkpoints, retries, DLQ, pause/resume & adaptive in-house scheduler.
- Event logging and recovery.

## Stage 3 — External Intelligence Foundation
- Source registry & expanded intelligence connectors.
- Ingestion, normalisation, `pgvector` deduplication.
- Competitor pattern analysis.
- Knowledge extraction, provenance & validation.

## Stage 4 — Research and Creative Intelligence
- Opportunity engine & Custom Concept Brief ("Director's Prompt") flow.
- Research dossier & claim verification.
- Retention-engineered script generation (`5-min` & `Shorts` formats) + storytelling playbook.

## Stage 5 — Media Production Supervisor & 8 Sub-Agents
- Scene planning & Hybrid Visual Budget router.
- Voiceover, Image, Stock Clips, and AI Video Gen (Veo / Flow API) sub-agents.
- Viral Editing Guide (`EDL.json`) + Deterministic FFmpeg Editing sub-agent (with scene-level regeneration).
- Packaging Agent (Thumbnail photo, SEO title, post caption, hashtags) + Shorts Repurposer Agent (`16:9 -> 9:16`).
- Automated QA & Per-stream Approval / Autopilot gates.

## Stage 6 — Multi-Platform Publishing and Analytics
- YouTube OAuth (Long-Form + Shorts) & Instagram Graph API OAuth (Reels + signed HTTPS media URLs).
- Publishing, daily quota tracking, idempotency & status tracking.
- YouTube Analytics + Instagram Insights ingestion & unified dashboard.

## Stage 7 — Learning, Memory & Controlled Evolution
- Performance diagnosis & comparable groups.
- Learning records & controlled experimentation.
- Multi-layer memory retrieval (Episodic, Semantic, Procedural, Channel).
- Strategy versioning, rollback, automated low-risk updates & human-approved medium-risk updates.

## Stage 8 — Phase 3 Future Expansion
- Additional platforms (TikTok, X, LinkedIn).
- Visual drag-and-drop workflow builder.
- Cross-channel portfolio intelligence & distributed GPU render scaling.

Implementation must be milestone-based. A stage is complete only when its acceptance tests pass.

---

# 21. FINAL PRODUCT DEFINITION

Autonomous AI Media Studio is a research-driven, self-improving AI Media Operating System.

Its central capability is not simply generating videos.

Its central capability is to continuously observe the content ecosystem, acquire and validate relevant knowledge, transform that knowledge into original content, measure the results and improve future decisions through controlled experimentation.

The system must be:

- Autonomous in routine execution.
- Evidence-driven in important decisions.
- Transparent in its recommendations.
- Reliable in workflow execution.
- Conservative with permissions and irreversible actions.
- Adaptable through validated learning.
- Channel-aware in its memory and strategy.
- Expandable across platforms and providers.

**The ultimate product objective is to build a system that does not merely produce more content, but progressively becomes better at understanding what content should be created, why it should be created, how it should be produced and what should change after observing its results.**