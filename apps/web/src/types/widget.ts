export type WidgetLauncherPosition = "bottom_right" | "bottom_left";
export type WidgetAppearance = "light" | "dark";
export type WidgetSenderType = "customer" | "ai" | "agent" | "system";

export interface WidgetKnowledgeCollectionOption {
  id: string;
  name: string;
  slug: string;
  description: string | null;
  document_count: number;
  is_selected: boolean;
}

export interface WidgetBusinessHoursOption {
  id: string;
  name: string;
  timezone: string;
  is_default: boolean;
}

export interface WidgetAdminConfigData {
  id: string;
  public_widget_key: string;
  display_name: string;
  brand_name: string | null;
  primary_color: string;
  launcher_position: WidgetLauncherPosition;
  appearance: WidgetAppearance;
  greeting_message: string;
  welcome_message: string | null;
  offline_message: string;
  assistant_avatar_initial: string;
  company_logo_url: string | null;
  welcome_suggestions: string[];
  language: string;
  enabled: boolean;
  ai_enabled: boolean;
  human_handoff_enabled: boolean;
  ticket_escalation_enabled: boolean;
  allowed_domains: string[];
  selected_collection_ids: string[];
  business_hours_calendar_id: string | null;
  enforce_business_hours: boolean;
  collect_visitor_name: boolean;
  collect_visitor_email: boolean;
  require_visitor_email: boolean;
  version: number;
  updated_at: string;
}

export interface WidgetAdminConfigResponse {
  widget: WidgetAdminConfigData;
  embed_script_html: string;
  script_url: string;
  iframe_url_preview: string;
  available_collections: WidgetKnowledgeCollectionOption[];
  available_calendars: WidgetBusinessHoursOption[];
  currently_open: boolean;
  business_hours_note: string | null;
}

export interface UpdateWidgetAdminConfigPayload {
  display_name: string;
  brand_name?: string | null;
  primary_color: string;
  launcher_position: WidgetLauncherPosition;
  appearance: WidgetAppearance;
  greeting_message: string;
  welcome_message?: string | null;
  offline_message: string;
  assistant_avatar_initial: string;
  company_logo_url?: string | null;
  welcome_suggestions: string[];
  language: string;
  enabled: boolean;
  ai_enabled: boolean;
  human_handoff_enabled: boolean;
  ticket_escalation_enabled: boolean;
  allowed_domains: string[];
  selected_collection_ids: string[];
  business_hours_calendar_id?: string | null;
  enforce_business_hours: boolean;
  collect_visitor_name: boolean;
  collect_visitor_email: boolean;
  require_visitor_email: boolean;
  expected_version?: number;
}

export interface WidgetPublicBootstrap {
  widget_id: string;
  enabled: boolean;
  display_name: string;
  brand_name: string;
  primary_color: string;
  launcher_position: WidgetLauncherPosition;
  appearance: WidgetAppearance;
  greeting_message: string;
  welcome_message: string;
  offline_message: string;
  assistant_avatar_initial: string;
  company_logo_url: string | null;
  welcome_suggestions: string[];
  language: string;
  ai_enabled: boolean;
  human_handoff_enabled: boolean;
  ticket_escalation_enabled: boolean;
  collect_visitor_name: boolean;
  collect_visitor_email: boolean;
  require_visitor_email: boolean;
  is_online: boolean;
  business_hours_note: string | null;
}

export interface WidgetSessionInitPayload {
  widget_id: string;
  visitor_id?: string | null;
  session_token?: string | null;
  host_origin?: string | null;
  visitor_name?: string | null;
  visitor_email?: string | null;
}

export interface WidgetVisitorProfile {
  visitor_id: string;
  name: string | null;
  email: string | null;
}

export interface WidgetSessionResponse {
  session_token: string;
  visitor_id: string;
  expires_at: string;
  restored: boolean;
  visitor: WidgetVisitorProfile;
  active_conversation_id: string | null;
}

export interface WidgetCitationItem {
  rank: number;
  title: string;
  source_name: string | null;
  section_heading: string | null;
  page_number: number | null;
  excerpt: string | null;
}

export interface WidgetMessageItem {
  id: string;
  conversation_id: string;
  message_sequence: number;
  sender_type: WidgetSenderType;
  sender_label: string;
  body: string;
  created_at: string;
  citations: WidgetCitationItem[];
  ai_status: string | null;
  can_request_human: boolean;
}

export interface WidgetConversationItem {
  id: string;
  reference_code: string;
  subject: string | null;
  status: string;
  is_escalated: boolean;
  human_participated: boolean;
  ai_participated: boolean;
  ticket_reference_code: string | null;
  last_message_at: string | null;
  created_at: string;
  messages: WidgetMessageItem[];
}

export interface WidgetConversationListResponse {
  items: WidgetConversationItem[];
}

export interface WidgetStartConversationPayload {
  subject?: string | null;
  message: string;
  visitor_name?: string | null;
  visitor_email?: string | null;
  host_origin?: string | null;
}

export interface WidgetSendMessagePayload {
  body: string;
  client_message_id?: string | null;
  host_origin?: string | null;
}

export interface WidgetSendMessageResponse {
  conversation: WidgetConversationItem;
  customer_message: WidgetMessageItem;
  ai_message: WidgetMessageItem | null;
}

export interface WidgetHandoffPayload {
  reason?: string | null;
  visitor_name?: string | null;
  visitor_email?: string | null;
  host_origin?: string | null;
}

export interface WidgetCreateTicketPayload {
  subject: string;
  description?: string | null;
  visitor_name?: string | null;
  visitor_email?: string | null;
  host_origin?: string | null;
}

export interface WidgetTicketResponse {
  ticket_reference_code: string;
  subject: string;
  status: string;
  message: WidgetMessageItem;
}
