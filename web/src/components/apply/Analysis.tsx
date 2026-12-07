import { BookOpen, ExternalLink, LifeBuoy } from "lucide-react";
import type { Gaps, Job, SkillResources } from "@/lib/api";
import { Panel, SkillTag } from "@/components/ui";

/** Match score as a horizontal gauge: one number, one bar. */
export function ScoreGauge({ score }: { score: number }) {
  const pct = Math.max(0, Math.min(100, score));
  const tone = pct >= 70 ? "bg-ok" : pct >= 45 ? "bg-pen" : "bg-flag";
  const words = pct >= 70 ? "Strong match" : pct >= 45 ? "Partial match" : "Large gap";
  return (
    <div>
      <div className="flex items-baseline gap-2">
        <span className="font-letter text-5xl tabular-nums leading-none">{Math.round(pct)}</span>
        <span className="text-sm text-muted">/ 100 skill match · {words}</span>
      </div>
      <div
        className="mt-3 h-2 overflow-hidden rounded-full bg-paper"
        role="meter"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(pct)}
        aria-label="Skill match score"
      >
        <div className={`h-full rounded-full ${tone}`} style={{ width: `${pct}%` }} />
      </div>
      <p className="mt-2 text-xs text-muted">Must-have skills count twice as much as nice-to-have skills.</p>
    </div>
  );
}

export function JobSummary({ job }: { job: Job }) {
  return (
    <div>
      <h2 className="text-lg font-semibold leading-snug">{job.job_title}</h2>
      <p className="text-sm text-muted">{job.company}</p>
    </div>
  );
}

export function SkillsPanel({ job, gaps }: { job: Job | null; gaps: Gaps }) {
  const nice = new Set(gaps.missing_nice_to_have);
  return (
    <Panel className="p-5">
      {job && <JobSummary job={job} />}
      <div className={job ? "mt-5" : ""}>
        <ScoreGauge score={gaps.match_score} />
      </div>

      <div className="mt-6 space-y-5">
        <div>
          <h3 className="text-sm font-semibold">You have ({gaps.matched.length})</h3>
          <ul className="mt-2 flex flex-wrap gap-1.5">
            {gaps.matched.map((m) => (
              <li key={m.required} title={m.evidence}>
                <SkillTag name={m.required} kind="have" />
              </li>
            ))}
            {gaps.matched.length === 0 && <li className="text-sm text-muted">No direct matches found.</li>}
          </ul>
        </div>
        <div>
          <h3 className="text-sm font-semibold">
            To learn ({gaps.missing_must_have.length + gaps.missing_nice_to_have.length})
          </h3>
          <ul className="mt-2 flex flex-wrap gap-1.5">
            {gaps.missing_must_have.map((s) => (
              <li key={s}>
                <SkillTag name={s} kind="missing" />
              </li>
            ))}
            {[...nice].map((s) => (
              <li key={s}>
                <SkillTag name={`${s} (nice to have)`} kind="nice" />
              </li>
            ))}
            {gaps.missing_must_have.length + nice.size === 0 && (
              <li className="text-sm text-muted">Nothing missing. Every listed skill is on your CV.</li>
            )}
          </ul>
        </div>
      </div>
    </Panel>
  );
}

export function ResourcesPanel({ resources }: { resources: SkillResources[] }) {
  if (resources.length === 0) return null;
  const usedFallback = resources.some((r) => r.resources.some((x) => x.source === "fallback"));
  return (
    <Panel className="p-5">
      <h3 className="flex items-center gap-2 text-sm font-semibold">
        <BookOpen className="size-4 text-muted" aria-hidden />
        Free ways to close the gaps
      </h3>
      {usedFallback && (
        <p className="mt-2 flex gap-2 text-xs text-muted">
          <LifeBuoy className="mt-px size-3.5 shrink-0" aria-hidden />
          Web search was unavailable for some skills, so trusted starter links are shown instead.
        </p>
      )}
      <div className="mt-4 space-y-5">
        {resources.map((group) => (
          <div key={group.skill}>
            <h4 className="text-[13px] font-medium text-muted">{group.skill}</h4>
            <ul className="mt-1.5 space-y-1">
              {group.resources.map((r) => (
                <li key={r.url}>
                  <a
                    href={r.url}
                    target="_blank"
                    rel="noreferrer"
                    className="group flex items-start gap-2 rounded px-1 py-1 text-sm text-pen hover:bg-pen/5"
                  >
                    <ExternalLink className="mt-0.5 size-3.5 shrink-0 opacity-60" aria-hidden />
                    <span className="min-w-0">
                      <span className="underline-offset-2 group-hover:underline">{r.title}</span>
                      {r.source === "fallback" && <span className="ml-1.5 text-xs text-muted">starter link</span>}
                    </span>
                  </a>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </Panel>
  );
}
