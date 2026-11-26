export type HealthStatus = "ok" | "degraded";
export type DependencyState = "healthy" | "unavailable" | "not_configured";

export interface DependencyHealth {
  status: DependencyState;
  latency_ms: number | null;
  detail: string | null;
}

export interface LivenessResponse {
  status: HealthStatus;
  service: string;
  version: string;
  environment: string;
}

export interface ReadinessResponse extends LivenessResponse {
  dependencies: {
    postgres: DependencyHealth;
    redis: DependencyHealth;
    qdrant: DependencyHealth;
  };
}

export interface ApiErrorEnvelope {
  error: {
    code: string;
    message: string;
    request_id?: string;
    details?: unknown;
  };
}

export type EnquiryType = "sales" | "product" | "partnership" | "general";

export interface ContactSubmissionPayload {
  full_name: string;
  work_email: string;
  company: string;
  enquiry_type: EnquiryType;
  subject: string;
  message: string;
  website?: string;
}

export interface ContactSubmissionResponse {
  id: string;
  status: "recorded";
  delivery_status: "persisted_email_unconfigured" | "persisted_email_queued";
  email_delivery_configured: boolean;
  message: string;
  created_at: string;
}
