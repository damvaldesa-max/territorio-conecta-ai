"use client";

const TOKEN_KEY = "tca_token";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export function getToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(t: string | null) {
  try {
    if (t) localStorage.setItem(TOKEN_KEY, t);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* almacenamiento no disponible */
  }
}

async function request<T>(method: string, path: string, body?: unknown, raw = false): Promise<T> {
  const headers: Record<string, string> = {};
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  let payload: BodyInit | undefined;
  if (body instanceof FormData || body instanceof URLSearchParams) payload = body;
  else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  const res = await fetch(`/api${path}`, { method, headers, body: payload });
  if (res.status === 401 && !path.startsWith("/auth/login")) {
    setToken(null);
    if (typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) window.location.href = "/login";
  }
  if (!res.ok) {
    let msg = `Error ${res.status}`;
    try {
      const j = await res.json();
      msg = typeof j.detail === "string" ? j.detail : Array.isArray(j.detail) ? j.detail.map((d: { msg: string }) => d.msg).join("; ") : msg;
    } catch {
      /* respuesta sin JSON */
    }
    throw new ApiError(res.status, msg);
  }
  if (raw) return (await res.blob()) as T;
  if (res.status === 204) return undefined as T;
  return res.json();
}

export const api = {
  get: <T,>(p: string) => request<T>("GET", p),
  post: <T,>(p: string, b?: unknown) => request<T>("POST", p, b),
  put: <T,>(p: string, b?: unknown) => request<T>("PUT", p, b),
  patch: <T,>(p: string, b?: unknown) => request<T>("PATCH", p, b),
  del: <T,>(p: string) => request<T>("DELETE", p),
  blob: (p: string) => request<Blob>("GET", p, undefined, true),
};

export function qs(params: Record<string, unknown>): string {
  const s = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") s.set(k, String(v));
  });
  const out = s.toString();
  return out ? `?${out}` : "";
}

// ───── Tipos
export type User = { id: number; email: string; full_name: string; role: string; is_active: boolean; permissions?: string[] };

export type CompanySummary = {
  id: number; name: string; lat: number | null; lon: number | null; address: string | null; comuna: string | null;
  region: string | null; rubro: string; rubro_label: string; size: string; size_label: string; phone: string | null;
  email: string | null; website: string | null; has_contact: boolean; verification_status: string; confidence: number;
  linkage_status: string; distance_m: number | null; sources: string[]; best_score: number | null;
  best_level: string | null; is_new?: boolean; location_precision: "exacta" | "numeracion" | "calle" | "comuna";
};

export type Provenance = Record<string, { source: string; url: string | null; retrieved_at: string }>;

export type Finding = {
  id: number; area: string; title: string; description: string | null; classification: string;
  evidence: string | null; source: string; source_url: string | null; rule_id: string | null;
};

export type Contact = { id: number; name: string; position: string | null; email: string | null; phone: string | null; notes: string | null };

export type CompanyDetail = CompanySummary & {
  legal_name: string | null; trade_name: string | null; rut: string | null; activity: string | null;
  products_services: string | null; description: string | null; opening_hours: string | null;
  social_links: Record<string, string>; size_source: string | null; workers: number | null;
  website_data: Record<string, unknown> | null; field_provenance: Provenance;
  sources_detail: { id: number; source: string; external_id: string; source_url: string | null; retrieved_at: string; source_updated_at: string | null; confidence: number }[];
  findings: Finding[]; contacts: Contact[]; responsible_user_id: number | null;
};

export type Factor = { key: string; label: string; value: number; weight: number; contribution: number; detail: string[] };

export type Analysis = {
  id: number; company_id: number; career_id: number; career_name: string; career_is_demo: boolean; score: number;
  level: string; factors: Factor[]; justification: string; evidence: string[]; limitations: string[];
  need_verified: boolean;
  related: {
    competencies: { id: number; code: string | null; text: string; score: number }[];
    subjects: { id: number; name: string; semester: number | null; score: number }[];
    outcomes: { id: number; text: string; subject: string; semester: number | null; score: number }[];
    semesters: number[]; areas: string[];
  };
};

export type Opportunity = {
  id: number; company_id: number; company_name?: string; career_id: number | null; category: string; stage: string;
  semester: number | null; title: string; problem: string; description: string; complexity: string;
  generated_by: string; details: Record<string, unknown> & {
    carrera?: string; asignaturas?: { id: number; nombre: string; semestre: number | null }[]; competencias?: string[];
    objetivo_general?: string; objetivos_especificos?: string[]; actividades?: string[]; entregables?: string[];
    duracion?: string; recursos?: string[]; indicadores?: string[]; beneficio_empresa?: string;
    beneficio_estudiante?: string; pendiente_validar?: string[]; cargos_posibles?: string[];
    areas_desempeno?: string[]; funciones?: string[]; perfil_estudiante?: string; clasificacion_problematica?: string;
  };
};

export type Challenge = {
  id: number; company_id: number; company_name: string; opportunity_id: number | null; problem: string;
  description: string | null; career_id: number | null; career_name: string | null; semester: number | null;
  subject: string | null; competencies: string | null; linkage_type: string; priority: string; status: string;
  identified_at: string; responsible_user_id: number | null; observations: string | null; updated_at: string;
};

export type SearchOut = {
  id: number; label: string; lat: number; lon: number; radius_m: number; results_count: number; new_count: number;
  created_at: string; name: string | null;
  sources_status: { connector: string; label: string; status: string; message: string; count: number; elapsed_ms: number }[];
  results?: CompanySummary[];
};

export type CareerBrief = { id: number; name: string; approved: boolean; is_demo: boolean; total_semesters: number; subjects: number; competencies: number; areas: string[] };
