import { getJson } from "@/lib/apiClient";

export interface HealthStatus {
  status: string;
  database?: string;
  detail?: string;
}

export function getApiHealth(): Promise<HealthStatus> {
  return getJson<HealthStatus>("/api/health");
}

export function getDbHealth(): Promise<HealthStatus> {
  return getJson<HealthStatus>("/api/health/db");
}
