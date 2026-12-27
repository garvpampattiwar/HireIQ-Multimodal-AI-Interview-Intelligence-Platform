export interface Paginated<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: string;
}

export interface PipelineEvent {
  id: number;
  response_id: string | null;
  stage: 'UPLOAD' | 'TRANSCRIBE' | 'ANALYZE' | 'SCORE' | 'REPORT' | string;
  status: 'queued' | 'running' | 'succeeded' | 'retrying' | 'failed' | 'manual_review' | string;
  celery_task_id: string | null;
  duration_ms: number | null;
  message: string;
  created_at: string;
}

export interface PublicQuestion {
  id: string;
  prompt_text: string;
  question_type: string;
  time_limit_sec: number;
  order_index: number;
  submitted: boolean;
  response_status: string | null;
}

export interface PublicSession {
  session_id: string;
  interview_title: string;
  role_name: string;
  candidate_name: string;
  status: string;
  questions: PublicQuestion[];
  started_at: string | null;
  completed_at: string | null;
  expires_at: string | null;
}

export interface PublicSessionStatus {
  session_id: string;
  status: string;
  responses: Array<{
    response_id: string;
    question_id: string;
    status: string;
    audio_deleted: boolean;
  }>;
  pipeline_events: PipelineEvent[];
  report_ready: boolean;
}

export interface CandidateListItem {
  session_id: string;
  candidate_id: string;
  candidate_name: string;
  candidate_email: string;
  applied_role: string;
  interview_id: string;
  interview_title: string;
  status: string;
  recommendation: string | null;
  overall_score: number | null;
  dimension_scores: Record<string, number>;
  answered_count: number;
  total_questions: number;
  has_manual_review: boolean;
  report_ready: boolean;
  created_at: string;
  completed_at: string | null;
}

export interface EvaluationData {
  id: string;
  rubric_id: string | null;
  rubric_version: number;
  provider: string;
  model_name: string;
  prompt_version: string;
  criterion_scores: Array<{
    criterion_key: string;
    criterion_name?: string;
    weight?: number;
    score: number;
    rationale: string;
    evidence?: string;
  }>;
  normalized_score: number | null;
  summary: string;
  strengths: string[];
  gaps: string[];
  evidence_quotes: string[];
  prompt_injection_detected: boolean;
  validation_status: string;
  validation_attempts: number;
  latency_ms: number | null;
  raw_failure_reason: string | null;
  override_by: string | null;
  override_reason: string | null;
}

export interface ResponseDetail {
  id: string;
  question_id: string;
  question_prompt: string;
  question_type: string;
  status: string;
  duration_sec: number | null;
  audio_deleted_at: string | null;
  transcript_text: string | null;
  transcript_segments: Array<{ start: number; end: number; text: string }>;
  whisper_model: string | null;
  detected_language: string | null;
  nlp_keywords: string[];
  nlp_entities: Array<{ text: string; label: string }>;
  sentiment_json: Record<string, unknown>;
  confidence_json: Record<string, unknown>;
  error_code: string | null;
  transcription_latency_ms: number | null;
  evaluation: EvaluationData | null;
}

export interface SessionDetail {
  session_id: string;
  status: string;
  recommendation: string | null;
  overall_score: number | null;
  dimension_scores: Record<string, number>;
  human_override_note: string | null;
  human_override_by: string | null;
  candidate: {
    id: string;
    full_name: string;
    email: string;
    applied_role: string;
    notes: string;
  };
  interview: {
    id: string;
    title: string;
    role_name: string;
  };
  responses: ResponseDetail[];
  pipeline_events: PipelineEvent[];
  report: {
    id: string;
    version: number;
    file_size_bytes: number;
    generated_at: string;
    recommendation: string;
  } | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface RubricRecord {
  id: string;
  slug: string;
  name: string;
  question_type: string;
  version: number;
  description: string;
  yaml_content: string;
  criteria_json: Array<{
    key: string;
    name: string;
    weight: number;
    description: string;
    strong_example: string;
    weak_example: string;
  }>;
  thresholds_json: { proceed: number; hold: number };
  is_active: boolean;
  updated_at: string;
}

export interface QuestionRecord {
  id: string;
  interview_id: string | null;
  rubric_id: string | null;
  prompt_text: string;
  question_type: string;
  time_limit_sec: number;
  order_index: number;
  is_bank_item: boolean;
  tags_json: string[];
  created_at: string;
}

export interface InterviewRecord {
  id: string;
  title: string;
  role_name: string;
  description: string;
  default_time_limit_sec: number;
  rubric_id: string | null;
  is_active: boolean;
  created_at: string;
  questions: QuestionRecord[];
}
