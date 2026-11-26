import { env } from "@/lib/env";
import type {
  ApiErrorEnvelope,
  ContactSubmissionPayload,
  ContactSubmissionResponse,
  LivenessResponse,
} from "@/types/api";

export class ApiClientError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId?: string;

  constructor(message: string, status: number, code = "api_error", requestId?: string) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
  }
}

interface ApiFetchOptions extends RequestInit {
  timeoutMs?: number;
}

export async function apiFetch<T>(path: string, options: ApiFetchOptions = {}): Promise<T> {
  const { timeoutMs = 8000, headers, ...init } = options;
  const baseUrl = env.NEXT_PUBLIC_API_BASE_URL.replace(/\/$/, "");
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;

  const response = await fetch(`${baseUrl}${normalizedPath}`, {
    ...init,
    credentials: "include",
    headers: {
      Accept: "application/json",
      ...headers,
    },
    signal: init.signal ?? AbortSignal.timeout(timeoutMs),
  });

  if (!response.ok) {
    let message = `Request failed with status ${response.status}`;
    let code = "http_error";
    let requestId: string | undefined;

    try {
      const payload = (await response.json()) as Partial<ApiErrorEnvelope>;
      if (payload.error) {
        message = payload.error.message || message;
        code = payload.error.code || code;
        requestId = payload.error.request_id;
      }
    } catch {
      // Non-JSON error body; keep normalized fallback message.
    }

    throw new ApiClientError(message, response.status, code, requestId);
  }

  return (await response.json()) as T;
}

export function fetchApiLiveness(): Promise<LivenessResponse> {
  return apiFetch<LivenessResponse>("/health", { timeoutMs: 2500 });
}

export function submitContactEnquiry(
  payload: ContactSubmissionPayload,
): Promise<ContactSubmissionResponse> {
  return apiFetch<ContactSubmissionResponse>("/api/v1/contact", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
    timeoutMs: 10000,
  });
}
