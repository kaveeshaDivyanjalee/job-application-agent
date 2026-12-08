// Everything the web app needs to talk to the FastAPI backend.

export const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Step = { step: string; status: string; duration_ms: number; detail: string; at: string };
export type Job = {
  job_title: string;
  company: string;
  must_have_skills: string[];
  nice_to_have_skills: string[];
  key_responsibilities: string[];
};
export type Gaps = {
  matched: { required: string; evidence: string }[];
  missing_must_have: string[];
  missing_nice_to_have: string[];
  match_score: number;
};
export type Resource = { title: string; url: string; snippet: string; source: "web_search" | "fallback" };
export type SkillResources = { skill: string; resources: Resource[] };
export type Claim = { quote: string; reason: string };
export type Review = {
  cover_letter: string;
  unsupported_claims: Claim[];
  fact_checked: boolean;
  match_score: number;
  revision: number;
  revisions_left: number;
  drafts?: string[];
};
export type RunView = {
  id: string;
  status: "running" | "review" | "done" | "error";
  error: string | null;
  cv_name: string;
  steps: Step[];
  job: Job | null;
  gaps: Gaps | null;
  resources: SkillResources[];
  review: Review | null;
  drafts: string[];
  cover_letter: string | null;
  decision: string | null;
  saved_files: string[];
  event_count: number;
};
export type Config = {
  llm_provider: string;
  llm_model: string;
  langfuse: boolean;
  fact_check: boolean;
  max_revisions: number;
  uploads_allowed: boolean;
  public_demo: boolean;
  upload_ttl_minutes: number;
  admin_enabled: boolean;
};
/** name = what the API uses, label = what people see */
export type CvFile = { name: string; label: string; sample: boolean };

/** A random id this browser keeps, so a visitor's uploaded CVs stay private to them. Not a login. */
function visitorId(): string {
  const KEY = "job-agent-visitor";
  try {
    let id = localStorage.getItem(KEY);
    if (!id) {
      const bytes = crypto.getRandomValues(new Uint8Array(16));
      id = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
      localStorage.setItem(KEY, id);
    }
    return id;
  } catch {
    return "";
  }
}
const visitor = () => ({ "X-Visitor-Id": visitorId() });

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, init);
  } catch {
    const local = API_BASE.includes("localhost") || API_BASE.includes("127.0.0.1");
    throw new ApiError(
      0,
      local
        ? `Can't reach the API at ${API_BASE}. Start it with: uvicorn api.main:app --port 8000`
        : "The demo server is not answering right now. Please try again in a few minutes.",
    );
  }
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (Array.isArray(body.detail)) message = body.detail.map((d: { msg: string }) => d.msg).join("; ");
    } catch {}
    throw new ApiError(res.status, message);
  }
  return res.json() as Promise<T>;
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json", ...visitor() },
  body: JSON.stringify(body),
});

export const api = {
  config: () => request<Config>("/api/config"),
  cvs: () => request<CvFile[]>("/api/cvs", { headers: visitor() }),
  uploadCv: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<CvFile>("/api/cvs", { method: "POST", body: form, headers: visitor() });
  },
  sampleJob: () => request<{ text: string }>("/api/sample-job"),
  startRun: (job_text: string, cv_name: string) => request<{ id: string }>("/api/runs", json({ job_text, cv_name })),
  getRun: (id: string) => request<RunView>(`/api/runs/${id}`),
  decide: (id: string, body: { action: "approve" | "revise" | "reject"; feedback?: string; edited_letter?: string }) =>
    request<{ ok: boolean; after: number }>(`/api/runs/${id}/decision`, json(body)),
};

/**
 * Wait for the API to answer. The free hosting plan puts the server to sleep when nobody uses it,
 * and waking it takes about a minute. `onSlow` runs if the first answer takes longer than 2.5 s.
 */
export async function wakeServer(onSlow: () => void, maxMs = 150_000): Promise<Config> {
  const started = Date.now();
  const slowTimer = setTimeout(onSlow, 2500);
  try {
    for (;;) {
      try {
        return await api.config();
      } catch (e) {
        const retryable = e instanceof ApiError && (e.status === 0 || e.status === 502 || e.status === 503 || e.status === 504);
        if (!retryable || Date.now() - started > maxMs) throw e;
        onSlow();
        await new Promise((r) => setTimeout(r, 4000));
      }
    }
  } finally {
    clearTimeout(slowTimer);
  }
}

export const letterPdfUrl = (id: string) => `${API_BASE}/api/runs/${id}/letter.pdf`;
export const reportPdfUrl = (id: string) => `${API_BASE}/api/runs/${id}/report.pdf`;

export type RunEventHandlers = {
  step?: (s: Step) => void;
  job?: (j: Job) => void;
  gaps?: (g: Gaps) => void;
  resources?: (r: SkillResources[]) => void;
  review?: (r: Review) => void;
  done?: (d: { saved_files: string[]; decision: string | null }) => void;
  error?: (e: { message: string }) => void;
  lost?: () => void; // connection dropped before the phase ended
};

/** Listen to live progress. Returns a function that stops listening. */
export function listenToRun(id: string, after: number, on: RunEventHandlers): () => void {
  const source = new EventSource(`${API_BASE}/api/runs/${id}/events?after=${after}`);
  let finished = false;
  const add = <T,>(type: string, fn?: (d: T) => void, ends = false) =>
    source.addEventListener(type, (e) => {
      fn?.(JSON.parse((e as MessageEvent).data) as T);
      if (ends) {
        finished = true;
        source.close();
      }
    });
  add("step", on.step);
  add("job", on.job);
  add("gaps", on.gaps);
  add("resources", on.resources);
  add("review", on.review, true);
  add("done", on.done, true);
  add("error", on.error, true);
  source.onerror = () => {
    if (!finished) {
      source.close();
      on.lost?.();
    }
  };
  return () => source.close();
}

// ---------------------------------------------------------------- admin
export type AdminRun = {
  id: string;
  created_at: string;
  finished_at: string | null;
  status: string;
  decision: string | null;
  llm: string;
  cv_name: string;
  job_title: string | null;
  company: string | null;
  match_score: number | null;
  revisions: number;
  claims_flagged: number;
  search_fallbacks: number;
  total_ms: number;
  error: string | null;
  missing: string[];
  steps: Step[];
};
export type AdminStats = {
  llm: string;
  total_runs: number;
  completed: number;
  approved: number;
  rejected: number;
  in_review: number;
  errors: number;
  interrupted: number;
  avg_match_score: number | null;
  avg_run_seconds: number | null;
  total_revisions: number;
  total_claims_flagged: number;
  search_fallbacks: number;
  top_missing_skills: { skill: string; count: number }[];
  runs_per_day: { date: string; count: number }[];
  avg_step_ms: Record<string, number>;
};

export const adminApi = {
  stats: (token: string) => request<AdminStats>("/api/admin/stats", { headers: { "X-Admin-Token": token } }),
  runs: (token: string) => request<AdminRun[]>("/api/admin/runs?limit=200", { headers: { "X-Admin-Token": token } }),
};

// Plain-language names for the agent's steps (shared by the user app and the admin dashboard)
export const STEP_LABELS: Record<string, string> = {
  parse_job: "Read the job advert",
  read_cv: "Read your CV",
  extract_profile: "Understand your CV",
  analyze_gaps: "Compare skills",
  find_resources: "Find free courses",
  draft_letter: "Write the cover letter",
  fact_check: "Check facts against your CV",
  human_review: "Your review",
  save_outputs: "Save letter and report",
  save_report_only: "Save report",
  handle_error: "Stopped safely",
};
export const MAIN_STEPS = ["parse_job", "read_cv", "extract_profile", "analyze_gaps", "find_resources", "draft_letter", "fact_check"];
