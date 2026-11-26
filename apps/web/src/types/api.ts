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
