"use client";

import { AlertTriangle, Check, Circle, Loader2 } from "lucide-react";
import { useEffect, useState } from "react";
import { MAIN_STEPS, STEP_LABELS, type Gaps, type Job, type SkillResources, type Step } from "@/lib/api";

/** One short, plain sentence per step. The technical details stay in the admin dashboard. */
function friendlyNote(s: Step, ctx: { job: Job | null; gaps: Gaps | null; resources: SkillResources[]; cvLabel: string }) {
  const num = (re: RegExp) => s.detail.match(re)?.[1];
  if (s.status === "error") return "Could not finish this step.";
  switch (s.step) {
    case "parse_job":
      return ctx.job ? `${ctx.job.job_title} at ${ctx.job.company}` : "Done";
    case "read_cv":
      return ctx.cvLabel || "Done";
    case "extract_profile": {
      const n = num(/(\d+) skills/);
      return n ? `Found ${n} skills in your CV` : "Done";
    }
    case "analyze_gaps": {
      if (!ctx.gaps) return "Done";
      const have = ctx.gaps.matched.length;
      const total = have + ctx.gaps.missing_must_have.length + ctx.gaps.missing_nice_to_have.length;
      return `${have} of ${total} skills match`;
    }
    case "find_resources": {
      const n = ctx.resources.length;
      return n === 0 ? "No skill gaps to study" : `Found free courses for ${n} ${n === 1 ? "skill" : "skills"}`;
    }
    case "draft_letter": {
      const words = num(/(\d+) words/);
      const first = s.detail.startsWith("first");
      return `${first ? "First draft ready" : "New draft ready"}${words ? ` (${words} words)` : ""}`;
    }
    case "fact_check": {
      if (s.detail.startsWith("skipped")) return "Fact check is turned off";
      if (s.status !== "ok") return "Could not check this draft. Please read it carefully.";
      const n = num(/(\d+) unsupported/);
      return n ? `${n} ${n === "1" ? "claim needs" : "claims need"} a look` : "No problems found";
    }
    default:
      return "";
  }
}

/** "Working… 34 s" so people can see the app has not frozen. */
function Elapsed() {
  const [start] = useState(() => Date.now());
  const [now, setNow] = useState(start);
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);
  const s = Math.floor((now - start) / 1000);
  return (
    <span className="tabular-nums text-xs font-normal text-muted" aria-live="off">
      {s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`}
    </span>
  );
}

/** The agent's steps, live. Steps arrive one by one from the server. */
export function Timeline({
  steps,
  running,
  title,
  job,
  gaps,
  resources,
  cvLabel,
}: {
  steps: Step[];
  running: boolean;
  title: string;
  job: Job | null;
  gaps: Gaps | null;
  resources: SkillResources[];
  cvLabel: string;
}) {
  // Use the latest record of each step (draft_letter and fact_check repeat on revise)
  const latest = new Map<string, Step>();
  for (const s of steps) latest.set(s.step, s);
  const firstPending = MAIN_STEPS.findIndex((id) => !latest.has(id));
  const ctx = { job, gaps, resources, cvLabel };

  return (
    <>
      <h2 className="flex items-baseline justify-between px-2 pt-1 pb-2 text-sm font-semibold">
        {title}
        {running && <Elapsed />}
      </h2>
      <ol className="space-y-0.5" aria-label="Agent steps">
        {MAIN_STEPS.map((id, i) => {
          const s = latest.get(id);
          const active = running && i === firstPending;
          // search fallbacks are normal for users (the course panel explains them); only real problems get a warning
          const warn = s && (s.status === "error" || (s.step === "fact_check" && s.status !== "ok"));
          return (
            <li key={id} className="flex gap-3 rounded-md px-2 py-2" aria-current={active ? "step" : undefined}>
              <span className="mt-0.5 shrink-0">
                {s ? (
                  warn ? (
                    <AlertTriangle className="size-4 text-flag" aria-label="finished with a warning" />
                  ) : (
                    <Check className="size-4 text-ok" aria-label="done" />
                  )
                ) : active ? (
                  <Loader2 className="size-4 animate-spin text-pen" aria-label="working" />
                ) : (
                  <Circle className="size-4 text-line" aria-label="waiting" />
                )}
              </span>
              <div className="min-w-0 flex-1">
                <span className={`text-sm ${s || active ? "text-ink" : "text-muted"}`}>{STEP_LABELS[id]}</span>
                {s && <p className="mt-0.5 truncate text-xs text-muted">{friendlyNote(s, ctx)}</p>}
              </div>
            </li>
          );
        })}
      </ol>
    </>
  );
}
