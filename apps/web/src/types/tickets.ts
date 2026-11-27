import type {
  ActorBrief,
  ConversationCustomerBrief,
  CustomerCreatePayload,
  RoleBrief,
} from "@/types/inbox";

export type TicketStatus = "new" | "open" | "pending" | "on_hold" | "resolved" | "closed";
export type TicketPriority = "low" | "medium" | "high" | "urgent";
export type TicketSource = "workspace" | "conversation" | "api" | "manual";
export type TicketQueueKey =
  | "all"
  | "my_tickets"
  | "unassigned"
  | "open"
  | "pending"
  | "high_priority"
  | "sla_at_risk"
  | "sla_breached";

export type SlaTimingMode = "business_hours" | "calendar_hours";
export type SlaReopenMode = "continue_paused" | "restart_resolution";
export type SlaClockState = "active" | "paused" | "warning" | "breached" | "met" | "cancelled";
export type EscalationTriggerType = "sla_warning" | "sla_breach" | "time_after_breach";
export type EscalationClockFilter = "any" | "first_response" | "resolution";
export type EscalationActionType =
  | "reassign"
  | "raise_priority"
  | "record_notification"
  | "reassign_and_notify";

export interface WorkingInterval {
  start: string;
  end: string;
}

export interface CalendarHolidayItem {
  id: string;
  organization_id: string;
  calendar_id: string;
  holiday_date: string;
  name: string;
  is_closed: boolean;
  override_intervals: WorkingInterval[];
  created_at: string;
}

export interface BusinessCalendarResponse {
  id: string;
  organization_id: string;
  name: string;
  description: string;
  timezone: string;
  is_active: boolean;
  is_default: boolean;
  weekly_schedule: Record<string, WorkingInterval[]>;
  version: number;
  holidays: CalendarHolidayItem[];
  created_at: string;
  updated_at: string;
}

export interface BusinessCalendarsListResponse {
  items: BusinessCalendarResponse[];
}

export interface SlaPolicyResponse {
  id: string;
  organization_id: string;
  name: string;
  description: string;
  is_active: boolean;
  priority: TicketPriority | null;
  category: string | null;
  first_response_minutes: number | null;
  resolution_minutes: number;
  warning_threshold_percent: number;
  timing_mode: SlaTimingMode;
  pause_on_pending: boolean;
  pause_on_on_hold: boolean;
  reopen_sla_mode: SlaReopenMode;
  calendar_id: string | null;
  calendar_name: string | null;
  effective_from: string | null;
  effective_until: string | null;
  policy_version: number;
  created_at: string;
  updated_at: string;
}

export interface SlaPoliciesListResponse {
  items: SlaPolicyResponse[];
}

export interface SlaDeadlinePreviewRequest {
  started_at?: string;
  policy_id?: string | null;
  priority?: TicketPriority;
  category?: string | null;
  calendar_id?: string | null;
  timing_mode?: SlaTimingMode | null;
  first_response_minutes?: number | null;
  resolution_minutes?: number | null;
  warning_threshold_percent?: number;
}

export interface SlaDeadlinePreviewResponse {
  matched_policy_id: string | null;
  matched_policy_name: string | null;
  calendar_id: string | null;
  calendar_timezone: string;
  timing_mode: SlaTimingMode;
  started_at: string;
  first_response_warning_at: string | null;
  first_response_due_at: string | null;
  resolution_warning_at: string;
  resolution_due_at: string;
}

export interface SlaExecutionSummary {
  id: string;
  ticket_id: string;
  clock_type: "first_response" | "resolution";
  cycle_number: number;
  policy_id: string | null;
  policy_name: string;
  policy_version: number;
  calendar_id: string | null;
  calendar_timezone: string;
  timing_mode: SlaTimingMode;
  target_minutes: number;
  warning_threshold_percent: number;
  pause_on_pending: boolean;
  pause_on_on_hold: boolean;
  reopen_sla_mode: SlaReopenMode;
  started_at: string;
  warning_at: string;
  calculated_due_at: string;
  completed_at: string | null;
  paused_at: string | null;
  total_paused_seconds: number;
  warning_triggered_at: string | null;
  breached_at: string | null;
  state: SlaClockState;
  recalculation_history: Array<Record<string, unknown>>;
  version: number;
}

export interface SlaExecutionsListResponse {
  items: SlaExecutionSummary[];
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
}

export interface EscalationRuleResponse {
  id: string;
  organization_id: string;
  name: string;
  description: string;
  is_active: boolean;
  trigger_type: EscalationTriggerType;
  clock_type: EscalationClockFilter;
  delay_minutes: number;
  priority_filter: string[];
  category_filter: string[];
  action_type: EscalationActionType;
  target_user: ActorBrief | null;
  target_role: RoleBrief | null;
  target_priority: TicketPriority | null;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface EscalationRulesListResponse {
  items: EscalationRuleResponse[];
}

export interface EscalationExecutionResponse {
  id: string;
  organization_id: string;
  escalation_rule_id: string;
  rule_name: string | null;
  sla_execution_id: string;
  ticket_id: string;
  ticket_reference_code: string | null;
  status: "pending" | "completed" | "failed" | "skipped";
  attempt_count: number;
  max_attempts: number;
  next_retry_at: string | null;
  executed_at: string | null;
  last_error: string | null;
  action_summary: string | null;
  outcome_metadata: Record<string, unknown>;
  created_at: string;
}

export interface EscalationExecutionsListResponse {
  items: EscalationExecutionResponse[];
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
}

export interface SlaRuntimeStatusResponse {
  redis_status: string;
  celery_broker_configured: boolean;
  celery_workers_online: number | null;
  worker_status: "healthy" | "unavailable" | "not_verified";
  beat_schedule_interval_seconds: number;
  notification_provider_configured: boolean;
  detail: string;
}

export interface EscalationRunEvaluationResponse {
  execution_mode: string;
  warnings_triggered: number;
  breaches_detected: number;
  escalations_completed: number;
  escalations_failed: number;
  escalations_retried: number;
}

export interface LinkedConversationBrief {
  id: string;
  reference_code: string;
  subject: string | null;
  channel: string;
  status: string;
  link_type: string;
  last_message_at: string | null;
}

export interface LinkedTicketBrief {
  id: string;
  reference_code: string;
  subject: string;
  status: TicketStatus;
  priority: TicketPriority;
  sla_overall_state: string | null;
  created_at: string;
}

export interface TicketCommentItem {
  id: string;
  ticket_id: string;
  comment_sequence: number;
  author_type: "agent" | "customer" | "ai" | "system";
  author_user: ActorBrief | null;
  author_customer_id: string | null;
  author_customer_name: string | null;
  body: string;
  visibility: "public" | "internal";
  delivery_status: string;
  delivery_detail: string | null;
  counts_for_first_response: boolean;
  linked_conversation_id: string | null;
  idempotency_key: string | null;
  created_at: string;
}

export interface TicketCommentsListResponse {
  ticket_id: string;
  items: TicketCommentItem[];
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
}

export interface TicketAssignmentHistoryItem {
  id: string;
  ticket_id: string;
  action: string;
  previous_assigned_user: ActorBrief | null;
  new_assigned_user: ActorBrief | null;
  previous_assigned_role: RoleBrief | null;
  new_assigned_role: RoleBrief | null;
  assigned_by_user: ActorBrief | null;
  reason: string | null;
  created_at: string;
}

export interface TicketEventItem {
  id: string;
  ticket_id: string;
  event_type: string;
  actor_type: string;
  actor_user: ActorBrief | null;
  summary: string;
  event_metadata: Record<string, unknown>;
  created_at: string;
}

export interface TicketSummary {
  id: string;
  organization_id: string;
  reference_code: string;
  sequence_number: number;
  subject: string;
  description: string;
  status: TicketStatus;
  priority: TicketPriority;
  category: string | null;
  subcategory: string | null;
  source: TicketSource;
  customer: ConversationCustomerBrief;
  primary_conversation_id: string | null;
  assigned_user: ActorBrief | null;
  assigned_role: RoleBrief | null;
  created_by_user: ActorBrief | null;
  resolution_summary: string | null;
  resolution_code: string | null;
  first_response_at: string | null;
  resolved_at: string | null;
  closed_at: string | null;
  reopened_at: string | null;
  reopen_count: number;
  sla_summary_state: string;
  next_sla_due_at: string | null;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface TicketDetailResponse {
  ticket: TicketSummary;
  sla_executions: SlaExecutionSummary[];
  linked_conversations: LinkedConversationBrief[];
  comments: TicketCommentItem[];
  comments_total: number;
  comments_has_more: boolean;
  assignment_history: TicketAssignmentHistoryItem[];
  events: TicketEventItem[];
  permissions: {
    can_update: boolean;
    can_assign: boolean;
    can_reply: boolean;
    can_internal_note: boolean;
    can_resolve: boolean;
    can_close: boolean;
    can_reopen: boolean;
    can_export: boolean;
  };
}

export interface TicketsListResponse {
  items: TicketSummary[];
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
}

export interface TicketQueueCount {
  key: TicketQueueKey;
  label: string;
  count: number;
}

export interface TicketQueuesResponse {
  queues: TicketQueueCount[];
}

export interface TicketFiltersMetadataResponse {
  statuses: TicketStatus[];
  priorities: TicketPriority[];
  sla_states: string[];
  sources: TicketSource[];
  categories: string[];
  assignable_agents: ActorBrief[];
  assignable_roles: RoleBrief[];
}

export interface TicketCreatePayload {
  subject: string;
  description: string;
  customer_id?: string | null;
  customer?: CustomerCreatePayload | null;
  conversation_id?: string | null;
  priority?: TicketPriority;
  category?: string | null;
  subcategory?: string | null;
  source?: TicketSource;
  assigned_user_id?: string | null;
  assigned_role_id?: string | null;
  idempotency_key?: string;
}

export interface TicketFromConversationPayload {
  subject?: string;
  description?: string;
  priority?: TicketPriority;
  category?: string | null;
  subcategory?: string | null;
  assigned_user_id?: string | null;
  assigned_role_id?: string | null;
  idempotency_key?: string;
}
