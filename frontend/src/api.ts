import { t } from "./i18n";

export type Purpose = "source" | "reconstruction" | "resource" | "login";

export interface AuthSession {
  username: string;
  role: string;
  csrf_token: string;
}

export interface Target {
  id: string;
  origin: string;
  start_url: string;
  authorization_note: string;
  private_exception: boolean;
  purpose: Purpose;
}

export interface Project {
  id: string;
  name: string;
  description: string;
  writes_enabled: boolean;
  retention_days: number | null;
  targets: Target[];
}

/** POST vista bloccata all'apertura di una pagina: una persona può dichiararla lettura. */
export interface ReadRequest {
  id: string;
  url: string;
  page_url: string;
  from_row?: boolean;
  approved: boolean;
  history: { at: string; approved: boolean; by: string }[];
}

export interface ProjectInput {
  name: string;
  description: string;
}

export type ProjectSettings = ProjectInput & Pick<Project, "writes_enabled" | "retention_days">;

export interface TargetInput {
  start_url: string;
  authorization_note: string;
  authorization_confirmed: boolean;
  purpose: Purpose;
}

export type RunStatus =
  | "created"
  | "queued"
  | "running"
  | "waiting_for_human"
  | "synthesizing"
  | "paused"
  | "completed"
  | "completed_with_gaps"
  | "failed"
  | "cancelled";

export interface Run {
  id: string;
  target_origin: string;
  target_purpose: Purpose;
  status: RunStatus;
  role_label: string;
  stop_request: string | null;
  human_request: {
    kind: "login" | "one_time_code";
    message: string;
    page_url: string;
    form_action: string;
    fields: { name: string; type: string; label: string }[];
  } | null;
  has_session: boolean;
  gaps: string[];
  error: string | null;
  created_at: string;
  progress: { pending: number; done: number; failed: number; skipped: number };
}

export interface RunInput {
  target_id: string;
  role_label: string;
  limits: { max_pages: number; max_depth: number };
}

export interface CrawlUrl {
  url: string;
  depth: number;
  status: string;
  detail: string | null;
}

export interface Evidence {
  id: string;
  page_id: string | null;
  action_id: string | null;
  evidence_type: string;
  source_url: string;
  excerpt: string;
  observed_at: string;
}

export interface Table {
  selector: string;
  caption: string;
  columns: { label: string; sortable: boolean; sorted: string }[];
  rows: number;
}

export interface Page {
  id: string;
  run_id: string;
  url: string;
  template: string;
  title: string;
  heading: string;
  status_code: number;
  authenticated: boolean;
  login_required: boolean;
  components: { tables?: Table[] };
  evidence: Evidence[];
}

export interface ActionField {
  name: string;
  type: string;
  label: string;
  required: boolean;
  max_length: number | null;
  options: string[];
  option_labels?: string[];
  suggested?: boolean;
  multiple?: boolean;
  custom?: boolean;
  min?: string | null;
  max?: string | null;
  step?: string | null;
}

export interface UserAction {
  id: string;
  run_id: string;
  kind: string;
  label: string;
  page_url: string;
  method: string;
  endpoint: string;
  fields: ActionField[];
  status: "candidate" | "approved" | "running" | "done" | "blocked" | "failed" | "dismissed";
  result: { error?: string; url?: string; status_code?: number };
}

export type FindingStatus = "observed" | "inferred" | "hypothesis" | "verified" | "rejected";

export interface EntityField {
  name: string;
  types: string[];
  required: boolean;
  status: FindingStatus;
  label?: string;
  references?: string;
  many?: boolean;
  values?: string[];
}

export interface Finding {
  id: string;
  kind: string;
  key: string;
  name: string;
  description: string;
  status: FindingStatus;
  needs_review: boolean;
  version: number;
  evidence: string[];
  attributes: Record<string, unknown> & {
    suggestion?: { name: string; description: string; model: string } | null;
  };
}

export interface Relation {
  id: string;
  type: string;
  source_id: string;
  target_id: string;
  status: FindingStatus;
}

export interface ReviewInput {
  finding_id: string;
  version: number;
  decision: "verified" | "rejected" | "reopened";
  name?: string;
  description?: string;
  note?: string;
}

export interface Ratio {
  value: number;
  total: number;
  ratio: number | null;
}

export interface Blueprint {
  id: string;
  number: number;
  valid: boolean;
  problems: string[];
  summary: { files: number; evidence: number };
  created_at: string;
}

export interface Comparison {
  id: string;
  source_run_id: string;
  reconstruction_run_id: string;
  metrics: {
    functional_pass_rate: Record<string, { passed: number; total: number; ratio: number }>;
    visual_similarity: { average: number | null; minimum: number | null; pages: number };
  };
  warnings: string[];
  checks: {
    category: string;
    subject: string;
    passed: boolean;
    severity: string;
    expected: string;
    actual: string;
  }[];
  corrective_tasks: { id: string; title: string; severity: string; criteria: string[] }[];
  created_at: string;
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

async function errorMessage(response: Response): Promise<string> {
  const body: unknown = await response.json().catch(() => null);
  if (typeof body === "object" && body !== null && "detail" in body) {
    if (typeof body.detail === "string") return body.detail;
    return t("Alcuni dati non sono validi. Controlla i campi e riprova.");
  }
  return t("Operazione non riuscita (codice {status}).", { status: response.status });
}

const CSRF_KEY = "replilab-csrf";
let csrfToken = sessionStorage.getItem(CSRF_KEY) ?? "";

export function setCsrfToken(token: string) {
  csrfToken = token;
  if (token) sessionStorage.setItem(CSRF_KEY, token);
  else sessionStorage.removeItem(CSRF_KEY);
}

let onSessionProblem = () => {};

/** Chiamata quando l'API rifiuta la sessione durante l'uso, non al login. */
export function setSessionProblemHandler(handler: () => void) {
  onSessionProblem = handler;
}

async function request(method: string, path: string, body?: unknown): Promise<Response> {
  const headers: Record<string, string> = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (!["GET", "HEAD"].includes(method) && csrfToken) headers["X-CSRF-Token"] = csrfToken;
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(t("API non raggiungibile."), 0);
  }
  if (response.status === 401) setCsrfToken("");
  // 403: il token CSRF è di una sessione precedente, per esempio dopo un accesso in un'altra scheda.
  if ([401, 403].includes(response.status) && !path.startsWith("/auth/")) onSessionProblem();
  if (!response.ok) throw new ApiError(await errorMessage(response), response.status);
  return response;
}

async function json<T>(response: Promise<Response>): Promise<T> {
  return (await (await response).json()) as T;
}

async function sessionJson(response: Promise<Response>): Promise<AuthSession> {
  const session = await json<AuthSession>(response);
  setCsrfToken(session.csrf_token);
  return session;
}

export const api = {
  login: (data: { username: string; password: string }) =>
    sessionJson(request("POST", "/auth/login", data)),
  /** La sessione attuale, o null se serve l'accesso. */
  me: async (): Promise<AuthSession | null> => {
    try {
      return await sessionJson(request("GET", "/auth/me"));
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) return null;
      throw error;
    }
  },
  logout: async () => {
    try {
      await request("POST", "/auth/logout");
    } finally {
      setCsrfToken("");
    }
  },
  listProjects: () => json<Project[]>(request("GET", "/projects")),
  getProject: (id: string) => json<Project>(request("GET", `/projects/${encodeURIComponent(id)}`)),
  createProject: (data: ProjectInput) => json<Project>(request("POST", "/projects", data)),
  updateProject: (id: string, data: ProjectSettings) =>
    json<Project>(request("PUT", `/projects/${id}`, data)),
  deleteProject: async (id: string) => void (await request("DELETE", `/projects/${id}`)),
  addTarget: (id: string, data: TargetInput) =>
    json<Target>(request("POST", `/projects/${id}/targets`, data)),
  removeTarget: async (id: string, targetId: string) =>
    void (await request("DELETE", `/projects/${id}/targets/${targetId}`)),
  listReadRequests: (id: string) =>
    json<ReadRequest[]>(request("GET", `/projects/${id}/read-requests`)),
  decideRead: (id: string, requestId: string, approve: boolean) =>
    json<ReadRequest>(
      approve
        ? request("POST", `/projects/${id}/read-requests/${requestId}/approve`, {
            read_only_confirmed: true,
          })
        : request("POST", `/projects/${id}/read-requests/${requestId}/revoke`),
    ),
  listRuns: (id: string) => json<Run[]>(request("GET", `/projects/${id}/discovery-runs`)),
  startRun: (id: string, data: RunInput) =>
    json<Run>(request("POST", `/projects/${id}/discovery-runs`, data)),
  controlRun: (id: string, command: "pause" | "resume" | "cancel") =>
    json<Run>(request("POST", `/discovery-runs/${id}/${command}`)),
  answerRun: (id: string, data: { skip?: boolean; values?: Record<string, string> }) =>
    json<Run>(request("POST", `/discovery-runs/${id}/human-input`, data)),
  revokeSession: (id: string) => json<Run>(request("DELETE", `/discovery-runs/${id}/session`)),
  listUrls: (id: string) => json<CrawlUrl[]>(request("GET", `/discovery-runs/${id}/urls`)),
  listPages: (id: string) => json<Page[]>(request("GET", `/projects/${id}/pages`)),
  listActions: (id: string) => json<UserAction[]>(request("GET", `/projects/${id}/actions`)),
  approveAction: (id: string, values: Record<string, string>) =>
    json<UserAction>(request("POST", `/actions/${id}/approve`, { values })),
  dismissAction: (id: string) => json<UserAction>(request("POST", `/actions/${id}/dismiss`)),
  listEvidence: (id: string) => json<Evidence[]>(request("GET", `/projects/${id}/evidence`)),
  evidenceText: async (id: string) =>
    (await request("GET", `/evidence/${id}/content`)).text(),
  listFindings: (id: string) => json<Finding[]>(request("GET", `/projects/${id}/findings`)),
  listRelations: (id: string) => json<Relation[]>(request("GET", `/projects/${id}/relations`)),
  review: (data: ReviewInput) => json<Finding>(request("POST", "/reviews", data)),
  coverage: (id: string) =>
    json<Record<string, Ratio | string[]>>(request("GET", `/projects/${id}/coverage`)),
  erDiagram: async (id: string) =>
    (await request("GET", `/projects/${id}/er-diagram.mmd`)).text(),
  bpmn: async (id: string) => (await request("GET", `/workflows/${id}/diagram.bpmn`)).text(),
  listBlueprints: (id: string) => json<Blueprint[]>(request("GET", `/projects/${id}/blueprints`)),
  createBlueprint: (id: string) => json<Blueprint>(request("POST", `/projects/${id}/blueprints`)),
  listComparisons: (id: string) =>
    json<Comparison[]>(request("GET", `/projects/${id}/comparisons`)),
  compare: (id: string, data: { source_run_id: string; reconstruction_run_id: string }) =>
    json<Comparison>(request("POST", `/projects/${id}/comparisons`, data)),
};

export const contentUrl = (evidenceId: string) => `/api/v1/evidence/${evidenceId}/content`;
