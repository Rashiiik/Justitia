export type Role = "admin" | "senior" | "junior" | "clerk";

export interface Me {
  id: string;
  email: string;
  name: string;
  role: Role;
  must_reenroll_2fa: boolean;
  auth_bypass?: boolean;
}

export interface TwoFactor {
  secret: string;
  qr: string;
  recovery_key: string;
  setup_token: string;
}

export interface CaseRow {
  case_id: string;
  name: string;
  status: "open" | "closed";
  court: string | null;
  access: "owner" | "edit" | "upload_only";
  owner_name: string | null;
  documents: number;
  documents_done: number;
  documents_failed: number;
  documents_need_review: number;
}

export interface AdminCase {
  case_id: string;
  name: string;
  status: "open" | "closed";
  owner_user_id: string | null;
  members: { user_id: string; name: string; role: Role; status: string; access: string }[];
}

export interface User {
  id: string;
  email: string;
  name: string;
  role: Role;
  status: "active" | "deactivated";
  must_reenroll_2fa: boolean;
  locked_until: string | null;
}

export interface Invitation {
  id: string;
  email: string;
  role: Role;
  case_ids: string[];
  expiry_hours: number;
  expires_at: string;
  created_at: string;
  emailed_at: string | null;
  email_error: string | null;
  status: "pending" | "accepted" | "revoked" | "expired";
}

export interface Notification {
  id: number;
  kind: string;
  case_id: string | null;
  case_name: string | null;
  read_at: string | null;
  created_at: string;
}

export interface Notifications {
  items: Notification[];
  unread: number;
}

export interface UsageTotals {
  tasks: number;
  tokens: number;
  cost_usd: number;
  avg_latency_ms: number;
  stop_reasons: Record<string, number>;
}

export interface AuditEntry {
  id: number;
  at: string;
  actor_id: string | null;
  actor_name: string | null;
  action: string;
  target_name: string | null;
  case_id: string | null;
  case_name: string | null;
  ip: string | null;
  result: string;
}

export interface CaseDocument {
  doc_id: string;
  filename: string;
  doc_type: string;
  status: "queued" | "processing" | "needs_review" | "done" | "failed";
  problem: string | null;
  page_count: number;
  local_only: boolean;
  created_at: string;
}

interface DocumentRow {
  doc_id: string;
  filename: string;
  case_id: string;
  case_name: string;
}

export interface Panels {
  my_cases: { cases: CaseRow[] | AdminCase[]; can_create: boolean };
  notifications: Notifications;
  ocr_review?: { documents: (DocumentRow & { pages: number[] })[] };
  processing?: { documents: (DocumentRow & { status: string })[] };
  research?: {
    tasks: {
      task_id: string;
      case_id: string;
      case_name: string;
      status: string;
      current_step: string | null;
      steps_used: number;
      tokens: number;
      stop_reason: string | null;
      created_at: string;
    }[];
  };
  arguments?: { available: boolean; can_decide: boolean };
  users?: { counts: { active: number; deactivated: number; locked: number }; locked: User[]; pending: Invitation[] };
  security?: { entries: AuditEntry[] };
  usage?: UsageTotals;
  installation?: {
    library: { provisions: number; judgments: number; updated_at: string | null };
    backup: {
      newest: { status: "queued" | "running" | "finished" | "failed"; error: string | null; created_at: string } | null;
      last_finished: { finished_at: string; file_name: string; size_bytes: number } | null;
    };
  };
}

export type PremiseType = "document" | "claim" | "evidence" | "passage";
export type PremiseStatus = "active" | "disputed" | "excluded";
export type ArgumentSide = "prosecution" | "defence";
export type SupportLabel = "supports" | "partially_supports" | "does_not_support";
export type ImpactStatus = "unaffected" | "weakened" | "compromised";
export type AdvocateDecision = "pending" | "accepted" | "rejected";

export interface AnalysisVersion {
  version_id: string;
  case_id: string;
  version_number: number;
  task_id: string | null;
  trigger_kind: string;
  trigger_detail: Record<string, unknown>;
  is_partial: boolean;
  summary_stats: Record<string, unknown>;
  created_by: string | null;
  created_at: string | null;
}

export interface ArgumentMapPremise {
  premise_type: PremiseType;
  premise_id: string;
  label: string;
  doc_id: string | null;
  passage_id: string | null;
  source_type: string | null;
  status: PremiseStatus;
  is_transitively_affected: boolean;
  correction_ids: string[];
  note: string | null;
  dependent_argument_ids: string[];
}

export interface ArgumentMapArgument {
  argument_id: string;
  side: ArgumentSide;
  title: string;
  summary: string;
  charged_section: string | null;
  support_label: SupportLabel;
  insufficient_material: boolean;
  impact_status: ImpactStatus;
  affected_by_premise_ids: string[];
  is_user_written: boolean;
  advocate_decision: AdvocateDecision;
  latest_review_id: string | null;
  relies_on_premise_ids: string[];
  remaining_independent_premise_ids: string[];
  counters_argument_ids: string[];
}

export interface ArgumentMapEdge {
  link_id: string;
  case_id: string;
  version_id: string;
  argument_id: string;
  rel_type: "RELIES_ON" | "COUNTERS";
  target_type: PremiseType | "argument";
  target_id: string;
  is_essential: boolean;
  metadata: Record<string, unknown>;
  created_at: string | null;
}

export interface ArgumentMapResponse {
  case_id: string;
  version: AnalysisVersion;
  premises: ArgumentMapPremise[];
  arguments: ArgumentMapArgument[];
  edges: ArgumentMapEdge[];
  excluded_premise_ids: string[];
  disputed_premise_ids: string[];
  stats: {
    premises: number;
    arguments: number;
    edges: number;
    excluded_premises: number;
    disputed_premises: number;
    compromised: number;
    weakened: number;
  };
}

export interface VerifiedCitation {
  passage_id: string;
  doc_id?: string | null;
  citation_display: string;
  quote: string;
  support_label?: SupportLabel;
  is_authoritative_court_text?: boolean;
  source_type?: string;
}

export interface ArgumentClaim {
  claim_text: string;
  claim_type?: string;
  support_label: SupportLabel;
  is_supported?: boolean;
  unsupported?: boolean;
  weak_support?: boolean;
  headnote_only?: boolean;
  verified_citations: VerifiedCitation[];
  rejected_citations: unknown[];
  flags?: string[];
}

export interface ArgumentCriticalReview {
  review_id: string;
  argument_id: string;
  version_id: string;
  support_label: SupportLabel;
  unsupported_assumptions: unknown[];
  weak_citations: unknown[];
  unaddressed_contrary: unknown[];
  review_notes: string;
  reviewer_model: string;
  escalated: boolean;
  created_at: string | null;
}

export interface ArgumentDetailView {
  argument: {
    argument_id: string;
    side: ArgumentSide;
    title: string;
    summary: string;
    charged_section: string | null;
    statute_version_note?: string | null;
    claims: ArgumentClaim[];
    support_label: SupportLabel;
    insufficient_material: boolean;
    impact_status: ImpactStatus;
    affected_by_premise_ids: string[];
    advocate_decision: AdvocateDecision;
    advocate_decision_reason?: string | null;
  };
  links: ArgumentMapEdge[];
  latest_review: ArgumentCriticalReview | null;
}

export interface ArgumentsListResponse {
  case_id: string;
  version: AnalysisVersion | null;
  arguments: ArgumentDetailView[];
}

export interface AnalysisVersionsResponse {
  case_id: string;
  versions: AnalysisVersion[];
  diffs: { diff_id: string; from_version_id: string | null; to_version_id: string; created_at: string | null }[];
}

export interface PremiseImpactResponse {
  case_id: string;
  version_id: string;
  premise_type: PremiseType;
  premise_id: string;
  action: string;
  elapsed_ms: number;
  compromised_argument_ids: string[];
  weakened_argument_ids: string[];
  unaffected_argument_ids: string[];
}
