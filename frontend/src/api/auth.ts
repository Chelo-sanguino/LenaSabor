export type UserRole = "owner" | "manager" | "cashier";

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

export interface UserMe {
  id: number;
  email: string;
  full_name: string;
  branch_id: number;
  branch_name: string;
  role: UserRole;
}

interface ApiErrorPayload {
  error?: {
    code?: string;
    message?: string;
  };
}

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:18000/api/v1";

async function parseErrorMessage(response: Response, fallback: string): Promise<string> {
  try {
    const data = (await response.json()) as ApiErrorPayload;
    return data.error?.message ?? fallback;
  } catch {
    return fallback;
  }
}

export async function loginRequest(email: string, password: string): Promise<TokenResponse> {
  const response = await fetch(`${API_BASE_URL}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!response.ok) {
    throw new Error(await parseErrorMessage(response, "No se pudo iniciar sesión"));
  }
  return (await response.json()) as TokenResponse;
}

export async function refreshRequest(refreshToken: string): Promise<TokenResponse> {
  const response = await fetch(`${API_BASE_URL}/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: refreshToken }),
  });
  if (!response.ok) {
    throw new Error(await parseErrorMessage(response, "Sesión expirada"));
  }
  return (await response.json()) as TokenResponse;
}

export async function fetchMeRequest(accessToken: string): Promise<UserMe> {
  const response = await fetch(`${API_BASE_URL}/auth/me`, {
    headers: { Authorization: `Bearer ${accessToken}` },
  });
  if (!response.ok) {
    throw new Error(await parseErrorMessage(response, "No se pudo verificar la sesión"));
  }
  return (await response.json()) as UserMe;
}
