export interface HealthResponse {
  status: string;
}

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:18000/api/v1";
const BACKEND_ROOT = API_BASE_URL.replace(/\/api\/v1\/?$/, "");

export async function checkBackendHealth(): Promise<HealthResponse> {
  const response = await fetch(`${BACKEND_ROOT}/health`);
  if (!response.ok) {
    throw new Error(`Healthcheck falló con estado ${response.status}`);
  }
  return (await response.json()) as HealthResponse;
}
