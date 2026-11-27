export type ConversationStatus = "open" | "pending" | "resolved" | "closed";
export type ConversationPriority = "low" | "medium" | "high" | "urgent";
export type ResolutionType = "human_resolved" | "ai_verified" | "customer_closed";
export type MessageSenderType = "customer" | "agent" | "ai" | "system";
export type MessageVisibility = "public" | "internal";
export type MessageContentFormat = "plain_text" | "markdown" | "system_event";
export type CustomerStatus = "active" | "archived" | "blocked";
export type InboxQueueKey =
  | "all"
  | "unassigned"
  | "assigned_to_me"
  | "open"
  | "pending"
  | "resolved"
  | "closed"
  | "high_priority"
  | "escalated"
  | "ai_handled";

export interface ActorBrief {
  id: string;
  full_name: string;
  email: string | null;
}

export interface RoleBrief {
  id: string;
  slug: string;
  name: string;
}

export interface CustomerSummary {
  id: string;
  organization_id: string;
  display_name: string;
  email: string | null;
  phone: string | null;
  external_id: string | null;
  avatar_url: string | null;
  preferred_language: string | null;
  company_name: string | null;
  status: CustomerStatus;
  is_anonymous: boolean;
  custom_attributes: Record<string, string | number | boolean | null>;
  total_conversations: number;
  open_conversations: number;
  first_seen_at: string;
  last_seen_at: string;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface CustomerListResponse {
  items: CustomerSummary[];
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
}

export interface CustomerCreatePayload {
  display_name?: string | null;
  email?: string | null;
  phone?: string | null;
  external_id?: string | null;
  avatar_url?: string | null;
  preferred_language?: string | null;
  company_name?: string | null;
  is_anonymous?: boolean;
  custom_attributes?: Record<string, string | number | boolean | null>;
}

export interface CustomerUpdatePayload {
  display_name?: string | null;
  email?: string | null;
  phone?: string | null;
  external_id?: string | null;
  avatar_url?: string | null;
  preferred_language?: string | null;
  company_name?: string | null;
  status?: CustomerStatus;
  custom_attributes?: Record<string, string | number | boolean | null>;
  expected_version?: number;
}

export interface CustomerActivityItem {
  id: string;
  customer_id: string;
  conversation_id: string | null;
  event_type: string;
  summary: string;
  actor_user_id: string | null;
  actor_name: string | null;
  event_metadata: Record<string, unknown>;
  created_at: string;
}

export interface CustomerActivityListResponse {
  customer_id: string;
  items: CustomerActivityItem[];
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
}

export interface ConversationTagItem {
  id: string;
  organization_id: string;
  name: string;
  slug: string;
  color: string;
  description: string;
  created_at: string;
}

export interface ConversationTagsListResponse {
  tags: ConversationTagItem[];
}

export interface ConversationCustomerBrief {
  id: string;
  display_name: string;
  email: string | null;
  phone: string | null;
  company_name: string | null;
  status: CustomerStatus;
  is_anonymous: boolean;
}

export interface ConversationSummary {
  id: string;
  organization_id: string;
  reference_code: string;
  sequence_number: number;
  subject: string | null;
  channel: string;
  status: ConversationStatus;
  priority: ConversationPriority;
  customer: ConversationCustomerBrief;
  assigned_user: ActorBrief | null;
  assigned_role: RoleBrief | null;
  tags: ConversationTagItem[];
  last_message_at: string | null;
  last_message_preview: string | null;
  first_customer_message_at: string | null;
  first_human_response_at: string | null;
  resolved_at: string | null;
  closed_at?: string | null;
  reopened_at: string | null;
  resolution_type: ResolutionType | null;
  is_escalated: boolean;
  escalation_reason: string | null;
  ai_participated: boolean;
  human_participated: boolean;
  unread_count?: number;
  last_read_sequence?: number | null;
  latest_message_sequence?: number;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface ConversationListResponse {
  items: ConversationSummary[];
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
}

export interface ConversationMessageItem {
  id: string;
  conversation_id: string;
  message_sequence: number;
  sender_type: MessageSenderType;
  sender_user: ActorBrief | null;
  sender_customer_id: string | null;
  sender_customer_name: string | null;
  body: string;
  content_format: MessageContentFormat;
  visibility: MessageVisibility;
  delivery_status: string;
  external_message_id: string | null;
  idempotency_key: string | null;
  message_metadata: Record<string, unknown>;
  edited_at: string | null;
  deleted_at: string | null;
  created_at: string;
}

export interface ConversationMessagesListResponse {
  conversation_id: string;
  items: ConversationMessageItem[];
  total: number;
  limit: number;
  offset: intOrNumber;
  has_more: boolean;
}

type intOrNumber = number;

export interface ConversationAssignmentHistoryItem {
  id: string;
  conversation_id: string;
  action: "assign" | "reassign" | "unassign";
  previous_assigned_user: ActorBrief | null;
  new_assigned_user: ActorBrief | null;
  previous_assigned_role: RoleBrief | null;
  new_assigned_role: RoleBrief | null;
  assigned_by_user: ActorBrief | null;
  reason: string | null;
  created_at: string;
}

export interface ConversationDetailPermissions {
  can_reply: boolean;
  can_internal_note: boolean;
  can_assign: boolean;
  can_reassign: boolean;
  can_resolve: boolean;
  can_close?: boolean;
  can_reopen: boolean;
  can_manage_tags: boolean;
  can_update_customer: boolean;
  can_ai_suggest?: boolean;
  can_view_ai_citations?: boolean;
  can_link_ticket?: boolean;
  [key: string]: boolean | undefined;
}

export interface ConversationDetailResponse {
  conversation: ConversationSummary;
  messages: ConversationMessageItem[];
  messages_total: number;
  messages_has_more: boolean;
  assignment_history: ConversationAssignmentHistoryItem[];
  permissions: ConversationDetailPermissions;
}

export interface ConversationQueueCount {
  key: InboxQueueKey;
  label: string;
  count: number;
}

export interface ConversationQueuesResponse {
  queues: ConversationQueueCount[];
}

export interface ChannelFilterOption {
  key: string;
  label: string;
  status: "operational" | "planned";
  operational: boolean;
}

export interface ConversationFiltersMetadataResponse {
  statuses: string[];
  priorities: string[];
  channels: ChannelFilterOption[];
  tags: ConversationTagItem[];
  assignable_agents: ActorBrief[];
  assignable_roles: RoleBrief[];
}

export interface ConversationCreatePayload {
  customer_id?: string | null;
  customer?: CustomerCreatePayload | null;
  subject?: string | null;
  channel?: string;
  priority?: ConversationPriority;
  assigned_user_id?: string | null;
  assigned_role_id?: string | null;
  initial_message: string;
  initial_sender?: "customer" | "agent";
  tag_ids?: string[];
  idempotency_key?: string | null;
}

export interface RealtimeStatusResponse {
  sse_enabled: boolean;
  transport: "sse_redis_pubsub" | "sse_in_memory";
  redis_status: string;
  fallback_mode: string;
  detail: string;
  organization_id: string;
}

export interface InboxRealtimeEventPayload {
  event_id: string;
  event_type: string;
  organization_id: string;
  conversation_id: string | null;
  customer_id: string | null;
  visibility: string;
  actor_user_id: string | null;
  previous_assigned_user_id: string | null;
  payload: Record<string, unknown>;
  created_at: string;
}

export type ConversationAIStyle = "concise" | "detailed";
export type ConversationAIDraftStatus =
  | "generated"
  | "insufficient_evidence"
  | "provider_unavailable"
  | "failed";
export type ConversationAIFeedbackValue = "helpful" | "not_helpful";

export interface ConversationAICitationItem {
  rank: number;
  chunk_id: string;
  document_id: string;
  document_title: string;
  source_name: string | null;
  collection_id: string | null;
  section_heading: string | null;
  page_number: number | null;
  similarity_score: number;
  excerpt: string;
  verification_status: string;
}

export interface ConversationAIDraftItem {
  id: string;
  organization_id: string;
  conversation_id: string;
  source_customer_message_id: string | null;
  requested_by_user_id: string | null;
  style: ConversationAIStyle;
  status: ConversationAIDraftStatus;
  suggested_reply: string | null;
  edited_reply: string | null;
  provider: string | null;
  model_name: string | null;
  prompt_version: string;
  retrieval_log_id: string | null;
  citations: ConversationAICitationItem[];
  citations_visible: boolean;
  latency_ms: number | null;
  error_code: string | null;
  error_message: string | null;
  feedback: ConversationAIFeedbackValue | null;
  feedback_note: string | null;
  feedback_at: string | null;
  inserted_at: string | null;
  sent_message_id: string | null;
  sent_at: string | null;
  edited_before_send: boolean;
  created_at: string;
  updated_at: string;
}

export interface ConversationAIDraftsListResponse {
  conversation_id: string;
  items: ConversationAIDraftItem[];
}
