export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch("/api" + path, {
    ...options,
    headers: { ...(options?.body && !(options.body instanceof FormData) ? { "Content-Type": "application/json" } : {}), ...options?.headers },
  });
  if (!response.ok) {
    const error = await response.json().catch(() => undefined) as { detail?: unknown } | undefined;
    throw new Error(typeof error?.detail === "string" ? error.detail : "The request could not be completed.");
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export interface Candidate {
  id: string;
  name: string | null;
  industry: string | null;
  profession: string | null;
  specialty: string | null;
  city: string | null;
  state: string | null;
  email: string | null;
  phone: string | null;
  years_experience: string | number | null;
}

export interface Requirement {
  text: string;
  mandatory: boolean;
}

export interface Vacancy {
  id: string;
  title: string;
  location: string | null;
  status: string;
  description: string | null;
  requirements: Requirement[];
}

export interface Application {
  id: string;
  interview_at: string | null;
  candidate: Candidate;
}

export interface Stage {
  id: string;
  name: string;
  applications: Application[];
}

export function candidateName(candidate: Candidate) {
  return candidate.name || "Name pending";
}
