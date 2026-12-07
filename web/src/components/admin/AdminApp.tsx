"use client";

import { AlertCircle, CheckCircle2, CircleDashed, Clock, KeyRound, LogOut, PauseCircle, RefreshCw, X, XCircle } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { adminApi, api, ApiError, STEP_LABELS, type AdminRun, type AdminStats, type Config } from "@/lib/api";
import { Header } from "@/components/apply/Header";
import { Button, Notice, Panel } from "@/components/ui";
import { RankedBars, RunsPerDay } from "./Charts";

const TOKEN_KEY = "job-agent-admin-token";

const ms = (v: number) => (v < 1000 ? `${v} ms` : `${(v / 1000).toFixed(1)} s`);
const when = (iso: string) =>
  new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

/** Status always has an icon and a word, never colour alone. */
function RunStatus({ run }: { run: AdminRun }) {
  const s =
    run.status === "error"
      ? { icon: <AlertCircle className="size-3.5" />, text: "Error", cls: "text-bad" }
      : run.status === "interrupted"
        ? { icon: <PauseCircle className="size-3.5" />, text: "Interrupted", cls: "text-muted" }
        : run.status === "review"
          ? { icon: <Clock className="size-3.5" />, text: "Waiting for review", cls: "text-pen" }
          : run.status === "running"
            ? { icon: <CircleDashed className="size-3.5" />, text: "Running", cls: "text-pen" }
            : run.decision === "approve"
              ? { icon: <CheckCircle2 className="size-3.5" />, text: "Approved", cls: "text-ok" }
              : { icon: <XCircle className="size-3.5" />, text: "Rejected", cls: "text-flag" };
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap ${s.cls}`}>
      <span aria-hidden>{s.icon}</span>
      {s.text}
    </span>
  );
}

function Login({ onToken, error, enabled }: { onToken: (t: string) => void; error: string; enabled: boolean }) {
  const [value, setValue] = useState("");
  return (
    <div className="mx-auto mt-10 max-w-sm">
      <Panel className="p-6">
        <KeyRound className="size-6 text-muted" aria-hidden />
        <h1 className="mt-3 text-lg font-semibold">Admin sign in</h1>
        {enabled ? (
          <>
            <p className="mt-1 text-sm text-muted">Enter the ADMIN_TOKEN value from the API&apos;s .env file.</p>
            <form
              className="mt-4 space-y-3"
              onSubmit={(e) => {
                e.preventDefault();
                if (value.trim()) onToken(value.trim());
              }}
            >
              <label htmlFor="token" className="sr-only">
                Admin token
              </label>
              <input
                id="token"
                type="password"
                autoComplete="current-password"
                value={value}
                onChange={(e) => setValue(e.target.value)}
                className="w-full rounded-md border border-line px-3 py-2 text-sm outline-none focus:border-pen"
                placeholder="Admin token"
              />
              {error && <p className="text-sm text-bad">{error}</p>}
              <Button type="submit" variant="primary" className="w-full">
                Open dashboard
              </Button>
            </form>
          </>
        ) : (
          <p className="mt-2 text-sm text-muted">
            The admin dashboard is off. Add <code className="rounded bg-paper px-1">ADMIN_TOKEN=some-long-secret</code> to the
            .env file and restart the API.
          </p>
        )}
      </Panel>
    </div>
  );
}

function RunDetail({ run, onClose }: { run: AdminRun; onClose: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-ink/25" onClick={onClose}>
      <aside
        role="dialog"
        aria-modal="true"
        aria-label="Run details"
        className="h-full w-full max-w-lg overflow-y-auto bg-sheet p-6 shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="text-lg font-semibold leading-snug">{run.job_title || "Job not parsed"}</h2>
            <p className="text-sm text-muted">{run.company || "Unknown company"}</p>
          </div>
          <Button variant="quiet" className="-mr-2 -mt-1 px-2" onClick={onClose} aria-label="Close" autoFocus>
            <X className="size-4" />
          </Button>
        </div>

        <dl className="mt-5 grid grid-cols-2 gap-x-6 gap-y-3 text-sm">
          <div>
            <dt className="text-muted">Result</dt>
            <dd>
              <RunStatus run={run} />
            </dd>
          </div>
          <div>
            <dt className="text-muted">Match score</dt>
            <dd className="tabular-nums">{run.match_score != null ? `${Math.round(run.match_score)} / 100` : "None"}</dd>
          </div>
          <div>
            <dt className="text-muted">Started</dt>
            <dd>{when(run.created_at)}</dd>
          </div>
          <div>
            <dt className="text-muted">Total agent time</dt>
            <dd className="tabular-nums">{ms(run.total_ms)}</dd>
          </div>
          <div>
            <dt className="text-muted">CV</dt>
            <dd className="truncate">{run.cv_name}</dd>
          </div>
          <div>
            <dt className="text-muted">Model</dt>
            <dd className="truncate">{run.llm}</dd>
          </div>
          <div>
            <dt className="text-muted">Revisions</dt>
            <dd className="tabular-nums">{run.revisions}</dd>
          </div>
          <div>
            <dt className="text-muted">Claims flagged</dt>
            <dd className="tabular-nums">{run.claims_flagged}</dd>
          </div>
        </dl>

        {run.error && (
          <div className="mt-5">
            <Notice tone="bad" icon={<AlertCircle className="size-4" />}>
              {run.error}
            </Notice>
          </div>
        )}

        {run.missing.length > 0 && (
          <div className="mt-6">
            <h3 className="text-sm font-semibold">Missing skills</h3>
            <p className="mt-1 text-sm text-muted">{run.missing.join(", ")}</p>
          </div>
        )}

        <h3 className="mt-6 text-sm font-semibold">Step log</h3>
        <ol className="mt-2 divide-y divide-line border-y border-line text-sm">
          {run.steps.map((s, i) => (
            <li key={i} className="py-2.5">
              <div className="flex items-baseline justify-between gap-3">
                <span className="flex items-center gap-2">
                  {s.status === "ok" ? (
                    <CheckCircle2 className="size-3.5 text-ok" aria-label="ok" />
                  ) : (
                    <AlertCircle className="size-3.5 text-flag" aria-label={s.status} />
                  )}
                  {STEP_LABELS[s.step] ?? s.step}
                </span>
                <span className="text-xs tabular-nums text-muted">{ms(s.duration_ms)}</span>
              </div>
              {s.detail && <p className="mt-0.5 pl-5.5 text-xs text-muted">{s.detail}</p>}
            </li>
          ))}
          {run.steps.length === 0 && <li className="py-3 text-muted">No steps recorded.</li>}
        </ol>
        <p className="mt-3 text-xs text-muted">Run ID {run.id}</p>
      </aside>
    </div>
  );
}

function Stat({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="px-5 py-4">
      <dt className="text-sm text-muted">{label}</dt>
      <dd className="mt-1 text-2xl font-semibold tabular-nums">{value}</dd>
      {note && <dd className="mt-0.5 text-xs text-muted">{note}</dd>}
    </div>
  );
}

export function AdminApp() {
  const [config, setConfig] = useState<Config | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [stats, setStats] = useState<AdminStats | null>(null);
  const [runs, setRuns] = useState<AdminRun[]>([]);
  const [error, setError] = useState("");
  const [loginError, setLoginError] = useState("");
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState<AdminRun | null>(null);
  const [ready, setReady] = useState(false);

  const load = useCallback(async (t: string) => {
    setLoading(true);
    setError("");
    try {
      const [s, r] = await Promise.all([adminApi.stats(t), adminApi.runs(t)]);
      setStats(s);
      setRuns(r);
      setToken(t);
      sessionStorage.setItem(TOKEN_KEY, t);
    } catch (e) {
      if (e instanceof ApiError && (e.status === 401 || e.status === 403 || e.status === 503)) {
        sessionStorage.removeItem(TOKEN_KEY);
        setToken(null);
        setLoginError(e.status === 503 ? "The admin dashboard is turned off on the API." : "That token is not correct.");
      } else {
        setError(e instanceof ApiError ? e.message : "Could not load the dashboard.");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    api.config().then(setConfig).catch((e) => setError(e instanceof ApiError ? e.message : "Could not reach the API."));
    const saved = sessionStorage.getItem(TOKEN_KEY);
    Promise.resolve()
      .then(() => (saved ? load(saved) : undefined))
      .finally(() => setReady(true));
  }, [load]);

  function signOut() {
    sessionStorage.removeItem(TOKEN_KEY);
    setToken(null);
    setStats(null);
    setRuns([]);
  }

  const decided = stats ? stats.approved + stats.rejected : 0;
  const stepRows = stats
    ? Object.entries(stats.avg_step_ms)
        .filter(([k]) => k !== "human_review")
        .map(([k, v]) => ({ label: STEP_LABELS[k] ?? k, value: v }))
        .sort((a, b) => b.value - a.value)
    : [];

  return (
    <>
      <Header config={config} area="admin" />
      <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6 sm:py-8">
        {error && (
          <div className="mb-6">
            <Notice tone="bad" icon={<AlertCircle className="size-4" />}>
              {error}
            </Notice>
          </div>
        )}

        {ready && !token && <Login onToken={load} error={loginError} enabled={config?.admin_enabled ?? true} />}

        {token && stats && (
          <div className="space-y-6">
            <div className="flex flex-wrap items-end justify-between gap-3">
              <div>
                <h1 className="text-xl font-semibold">How the agent is doing</h1>
                <p className="text-sm text-muted">All runs since the history database was created. Model: {stats.llm}</p>
              </div>
              <div className="flex gap-2">
                <Button busy={loading} onClick={() => load(token)}>
                  {!loading && <RefreshCw className="size-4" aria-hidden />} Refresh
                </Button>
                <Button variant="quiet" onClick={signOut}>
                  <LogOut className="size-4" aria-hidden /> Sign out
                </Button>
              </div>
            </div>

            <Panel>
              <dl className="grid grid-cols-2 divide-line md:grid-cols-4 md:divide-x [&>div]:border-line max-md:[&>div:nth-child(-n+2)]:border-b">
                <Stat label="Runs" value={String(stats.total_runs)} note={`${stats.in_review} waiting for review`} />
                <Stat
                  label="Letters approved"
                  value={decided ? `${Math.round((stats.approved / decided) * 100)}%` : "None yet"}
                  note={`${stats.approved} approved, ${stats.rejected} rejected`}
                />
                <Stat
                  label="Average match score"
                  value={stats.avg_match_score != null ? `${Math.round(stats.avg_match_score)} / 100` : "None yet"}
                />
                <Stat
                  label="Average run time"
                  value={stats.avg_run_seconds != null ? `${stats.avg_run_seconds.toFixed(1)} s` : "None yet"}
                  note="Agent time only, not review time"
                />
              </dl>
            </Panel>

            <div className="grid gap-6 lg:grid-cols-2">
              <Panel className="p-5">
                <h2 className="text-sm font-semibold">Runs per day, last 14 days</h2>
                <div className="mt-4">
                  <RunsPerDay data={stats.runs_per_day} />
                </div>
              </Panel>
              <Panel className="p-5">
                <h2 className="text-sm font-semibold">Reliability</h2>
                <dl className="mt-4 grid grid-cols-2 gap-y-4 text-sm">
                  <div>
                    <dt className="text-muted">Claims flagged by fact check</dt>
                    <dd className="text-xl font-semibold tabular-nums">{stats.total_claims_flagged}</dd>
                  </div>
                  <div>
                    <dt className="text-muted">Revisions requested</dt>
                    <dd className="text-xl font-semibold tabular-nums">{stats.total_revisions}</dd>
                  </div>
                  <div>
                    <dt className="text-muted">Search fallbacks used</dt>
                    <dd className="text-xl font-semibold tabular-nums">{stats.search_fallbacks}</dd>
                  </div>
                  <div>
                    <dt className="text-muted">Errors / interrupted</dt>
                    <dd className="text-xl font-semibold tabular-nums">
                      {stats.errors} / {stats.interrupted}
                    </dd>
                  </div>
                </dl>
              </Panel>
              <Panel className="p-5">
                <h2 className="text-sm font-semibold">Most common missing skills</h2>
                <p className="text-xs text-muted">Number of runs where the skill was missing from the CV</p>
                <div className="mt-3">
                  <RankedBars
                    rows={stats.top_missing_skills.map((s) => ({ label: s.skill, value: s.count }))}
                    empty="No skill gaps recorded yet."
                  />
                </div>
              </Panel>
              <Panel className="p-5">
                <h2 className="text-sm font-semibold">Average time per step</h2>
                <p className="text-xs text-muted">Slowest first. LLM steps usually lead.</p>
                <div className="mt-3">
                  <RankedBars rows={stepRows} format={ms} empty="No steps recorded yet." />
                </div>
              </Panel>
            </div>

            <Panel className="overflow-hidden">
              <h2 className="px-5 pt-4 pb-3 text-sm font-semibold">Recent runs</h2>
              {runs.length === 0 ? (
                <p className="px-5 pb-6 text-sm text-muted">No runs yet. Start one from the main app.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[720px] text-sm">
                    <thead className="border-y border-line bg-paper/60 text-left text-xs text-muted">
                      <tr>
                        <th className="px-5 py-2 font-medium">Started</th>
                        <th className="px-3 py-2 font-medium">Job</th>
                        <th className="px-3 py-2 font-medium">Result</th>
                        <th className="px-3 py-2 text-right font-medium">Match</th>
                        <th className="px-3 py-2 text-right font-medium">Revisions</th>
                        <th className="px-5 py-2 text-right font-medium">Time</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-line">
                      {runs.map((r) => (
                        <tr key={r.id} className="cursor-pointer hover:bg-pen/5" onClick={() => setOpen(r)}>
                          <td className="px-5 py-2.5 whitespace-nowrap text-muted">{when(r.created_at)}</td>
                          <td className="max-w-72 px-3 py-2.5">
                            <button
                              className="block max-w-full truncate text-left text-ink hover:underline"
                              onClick={(e) => {
                                e.stopPropagation();
                                setOpen(r);
                              }}
                            >
                              {r.job_title || "Job not parsed"}
                              {r.company && <span className="text-muted">, {r.company}</span>}
                            </button>
                          </td>
                          <td className="px-3 py-2.5">
                            <RunStatus run={r} />
                          </td>
                          <td className="px-3 py-2.5 text-right tabular-nums">
                            {r.match_score != null ? Math.round(r.match_score) : "–"}
                          </td>
                          <td className="px-3 py-2.5 text-right tabular-nums">{r.revisions}</td>
                          <td className="px-5 py-2.5 text-right tabular-nums text-muted">{ms(r.total_ms)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Panel>
          </div>
        )}
      </main>
      {open && <RunDetail run={open} onClose={() => setOpen(null)} />}
    </>
  );
}
