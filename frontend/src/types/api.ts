export interface ApiResponse<T> {
  success: boolean;
  data: T;
  meta: { request_id: string };
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  status: string;
  created_at: string;
}

export interface Workspace {
  id: string;
  name: string;
  role: string;
  status: string;
  created_at: string;
}

export interface AuthTokens {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in_seconds: number;
  user: User;
  workspaces: Workspace[];
}

export interface ConnectedAccount {
  id: string;
  workspace_id: string;
  channel_id: string;
  platform: "youtube" | "instagram";
  external_account_id: string;
  display_name: string;
  daily_quota_used: number;
  status: string;
  created_at: string;
}

export interface Channel {
  id: string;
  workspace_id: string;
  name: string;
  primary_platform_group: string;
  current_genre: string;
  approval_policies: {
    longform_5m: "approval_required" | "autopilot";
    derived_short: "approval_required" | "autopilot";
    standalone_short: "approval_required" | "autopilot";
  };
  schedule_config: {
    timezone: string;
    longform_per_week: number;
    standalone_shorts_per_day: number;
    auto_repurpose_derived_shorts: boolean;
    derived_shorts_count: number;
  };
  daily_budget_usd: number;
  status: string;
  created_at: string;
  connected_accounts: ConnectedAccount[];
}

export interface BrandDnaVersion {
  id: string;
  channel_id: string;
  version_number: number;
  genre_topic: string;
  profile: Record<string, unknown>;
  effective_from: string;
  created_at: string;
}

export interface ProviderConfig {
  id: string;
  provider_id: string;
  provider_type: string;
  model_or_version: string;
  capabilities: Record<string, unknown>;
  cost_model?: Record<string, unknown>;
  timeout_sec: number;
  is_enabled: boolean;
  fallback_eligible: boolean;
  is_configured?: boolean;
  configuration_status?: string;
}

export interface ReadinessAlert {
  severity: "error" | "warning" | "info";
  capability: string;
  code: string;
  message: string;
}

export interface ReadinessReport {
  overall_ready: boolean;
  ffmpeg_available: boolean;
  connected_platforms: string[];
  capabilities: Record<
    string,
    { status: "READY" | "MISSING"; active_providers: string[]; ignored_unconfigured: string[] }
  >;
  alerts: ReadinessAlert[];
}

export interface DockerContainerState {
  name: string;
  state: string;
  health: string | null;
  status: string;
}

export interface InfrastructureStatus {
  docker: {
    cli_installed: boolean;
    daemon_running: boolean;
    server_version: string | null;
    compose_file_found: boolean;
    containers: Record<string, DockerContainerState>;
    error: string | null;
  };
  database: {
    mode: "postgresql" | "sqlite";
    url_masked: string;
    connected: boolean;
    dialect: string | null;
    error: string | null;
  };
  redis: {
    connected: boolean;
    url_masked: string;
    latency_ms: number | null;
    error: string | null;
  };
  storage: {
    mode: "minio" | "local_storage";
    endpoint_url: string;
    bucket: string;
    minio_connected: boolean;
    error: string | null;
  };
}

export interface DockerConnectResponse {
  connected: boolean;
  migrations_applied: boolean;
  session_preserved: boolean;
  redis_ready: boolean;
  minio_ready: boolean;
  status: InfrastructureStatus;
}

export interface ProviderTestResult {
  provider_id: string;
  provider_type: string;
  ok: boolean;
  status: "WORKING" | "FAILED" | "UNCONFIGURED";
  latency_ms: number;
  detail: string;
  sample_preview: string | null;
}

export interface ProviderTestAllResponse {
  tested_count: number;
  working_count: number;
  failed_count: number;
  results: ProviderTestResult[];
}

export interface ProviderUsageSummary {
  provider_id: string;
  calls: number;
  estimated_cost_usd: number;
  actual_cost_usd: number;
}

export interface ProviderUsageResponse {
  summary: ProviderUsageSummary[];
  recent: Array<{
    id: string;
    provider_id: string;
    model_or_tier: string;
    operation: string;
    estimated_cost_usd: number;
    actual_cost_usd: number | null;
    created_at: string;
  }>;
}

export interface WorkflowDefinition {
  id: string;
  name: string;
  version: number;
  definition: { steps: Array<{ key: string; type?: string; agent?: string; depends_on: string[] }> };
  status: string;
  created_at: string;
}

export interface WorkflowStep {
  id: string;
  step_key: string;
  step_type: string;
  agent_id: string | null;
  queue_class: string;
  depends_on: string[];
  condition: string | null;
  status: string;
  attempt_number: number;
  max_attempts: number;
  worker_id: string | null;
  error: Record<string, unknown>;
}

export interface WorkflowRun {
  id: string;
  workspace_id: string;
  channel_id: string | null;
  workflow_definition_id: string;
  status: string;
  current_step: string | null;
  correlation_id: string;
  created_at: string;
  steps: WorkflowStep[];
}

export interface WorkflowEvent {
  id: string;
  event_type: string;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface IntelligenceSource {
  id: string;
  name: string;
  source_type: string;
  source_url: string;
  access_method: string;
  niche: string;
  reliability_score: number;
  status: string;
  failure_count: number;
  last_fetched_at: string | null;
}

export interface KnowledgeItem {
  id: string;
  category: string;
  claim_text: string;
  knowledge_type: string;
  confidence: number;
  verification_status: string;
  contradiction_refs: string[];
  evidences: Array<{ id: string; evidence_type: string; note: string }>;
}

export interface ContentOpportunity {
  id: string;
  channel_id: string;
  topic: string;
  category: string;
  recommended_format: string;
  opportunity_score: number;
  eligibility_blocked: boolean;
  risk_notes: string;
  status: string;
}

export interface ContentJob {
  id: string;
  channel_id: string;
  stream_type: string;
  input_mode: string;
  title: string;
  format: string;
  target_duration_sec: number;
  status: string;
  created_at: string;
}

export interface ScriptVersion {
  id: string;
  version_number: number;
  storytelling_pattern: string;
  hook: string;
  script_content: { full_narration: string };
  originality_score: number;
  originality_passed: boolean;
  status: string;
}

export interface SceneItem {
  id: string;
  scene_number: number;
  narration_text: string;
  estimated_duration_sec: number;
  media_type: string;
  selected_asset_id: string | null;
  status: string;
}

export interface PublishingPackage {
  id: string;
  version_number: number;
  seo_title: string;
  post_caption: string;
  hashtags: string[];
}

export interface RenderJobSummary {
  id: string;
  render_version: number;
  output_profile: string;
  output_asset_id: string | null;
  processing_log: Record<string, unknown>;
  status: string;
}

export interface MediaAssetItem {
  id: string;
  asset_type: string;
  provider: string;
  object_key: string;
  mime_type?: string;
  duration_sec?: number;
  rights_status: string;
  preview_url?: string;
}

export interface RendersResponse {
  renders: RenderJobSummary[];
  assets: MediaAssetItem[];
}

export interface ApprovalItem {
  id: string;
  content_job_id: string;
  content_version_ref: string;
  decision: string;
  feedback_notes: string;
}

export interface PublishingRecordItem {
  id: string;
  content_job_id: string;
  platform: string;
  content_version_ref: string;
  platform_content_id: string | null;
  status: string;
  permalink: string;
  quota_units_charged: number;
  last_error: string | null;
}

export interface AnalyticsOverview {
  published_count: number;
  youtube: { totals: Record<string, number>; published: number };
  instagram: { totals: Record<string, number>; published: number };
  content_streams: { longform_5m: number; derived_short: number; standalone_short: number };
}

export interface DiagnosisItem {
  id: string;
  content_job_id: string;
  problem: string;
  comparability_level: string;
  confidence: string;
  supporting_evidence: string[];
  recommended_next_action: string;
}

export interface LearningRecordItem {
  id: string;
  channel_id: string;
  learning_type: string;
  category: string;
  observation: string;
  hypothesis: string;
  evidence_strength: string;
  sample_size: number;
  risk_level: string;
  status: string;
  approval_status: string;
}

export interface MemoryItemType {
  id: string;
  channel_id: string | null;
  memory_type: string;
  category: string;
  content: string;
  status: string;
  version: number;
}







