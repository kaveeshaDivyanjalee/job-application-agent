"use client";

import { AlertCircle, Loader2, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  api,
  ApiError,
  listenToRun,
  wakeServer,
  type Config,
  type CvFile,
  type Gaps,
  type Job,
  type Review as ReviewData,
  type SkillResources,
  type Step,
} from "@/lib/api";
import { Button, Notice, Panel } from "@/components/ui";
import { Header } from "./Header";
import { Stepper, type Phase } from "./Stepper";
import { StartForm } from "./StartForm";
import { Timeline } from "./Timeline";
import { ResourcesPanel, SkillsPanel } from "./Analysis";
import { Review, type Pending } from "./Review";
import { Done } from "./Done";

const RUN_KEY = "job-agent-run";

export function ApplyApp() {
  const [config, setConfig] = useState<Config | null>(null);
  const [cvs, setCvs] = useState<CvFile[]>([]);
  const [bootError, setBootError] = useState("");
  const [waking, setWaking] = useState(false);

  const [phase, setPhase] = useState<Phase>("start");
  const [runId, setRunId] = useState<string | null>(null);
  const [cvLabel, setCvLabel] = useState("");
  const [steps, setSteps] = useState<Step[]>([]);
  const [job, setJob] = useState<Job | null>(null);
  const [gaps, setGaps] = useState<Gaps | null>(null);
  const [resources, setResources] = useState<SkillResources[]>([]);
  const [review, setReview] = useState<ReviewData | null>(null);
  const [drafts, setDrafts] = useState<string[]>([]);
  const [finalLetter, setFinalLetter] = useState<string | null>(null);
  const [decision, setDecision] = useState<string | null>(null);
  const [pending, setPending] = useState<Pending>(null);
  const [stepsAtDecision, setStepsAtDecision] = useState(0);
  const [runError, setRunError] = useState("");
  const [connectionLost, setConnectionLost] = useState(false);
  const stopListening = useRef<() => void>(() => {});

  const reset = useCallback(() => {
    stopListening.current();
    sessionStorage.removeItem(RUN_KEY);
    setPhase("start");
    setRunId(null);
    setSteps([]);
    setJob(null);
    setGaps(null);
    setResources([]);
    setReview(null);
    setDrafts([]);
    setFinalLetter(null);
    setDecision(null);
    setPending(null);
    setRunError("");
    setConnectionLost(false);
  }, []);

  /** Load the full run from the server (used after reload, and when an SSE phase ends). */
  const syncRun = useCallback(async (id: string) => {
    const v = await api.getRun(id);
    setCvLabel(v.cv_name.split("/").pop() ?? "");
    setSteps(v.steps);
    setJob(v.job);
    setGaps(v.gaps);
    setResources(v.resources);
    setDrafts(v.drafts);
    setFinalLetter(v.cover_letter);
    setDecision(v.decision);
    if (v.status === "review" && v.review) {
      setReview(v.review);
      setPhase("review");
    } else if (v.status === "done") {
      setPhase("done");
    } else if (v.status === "error") {
      setRunError(v.error || "The agent stopped.");
      setPhase("working");
    } else {
      setPhase("working");
    }
    return v;
  }, []);

  const listen = useCallback(
    (id: string, after: number) => {
      stopListening.current();
      setConnectionLost(false);
      stopListening.current = listenToRun(id, after, {
        step: (s) => setSteps((prev) => [...prev, s]),
        job: setJob,
        gaps: setGaps,
        resources: setResources,
        review: (r) => {
          setReview(r);
          if (r.drafts) setDrafts(r.drafts);
          setPending(null);
          setPhase("review");
        },
        done: () => void syncRun(id).then(() => setPending(null)),
        error: (e) => {
          setPending(null);
          setRunError(e.message);
        },
        lost: () => setConnectionLost(true),
      });
    },
    [syncRun],
  );

  // First load: config, CV list, and any run that was open before a page reload
  useEffect(() => {
    (async () => {
      try {
        const c = await wakeServer(() => setWaking(true));
        setConfig(c);
        setCvs(await api.cvs());
        setWaking(false);
      } catch (e) {
        setWaking(false);
        setBootError(e instanceof ApiError ? e.message : "Could not reach the API.");
        return;
      }
      const saved = sessionStorage.getItem(RUN_KEY);
      if (!saved) return;
      try {
        setRunId(saved);
        const v = await syncRun(saved);
        if (v.status === "running") listen(saved, v.event_count - 1);
      } catch {
        sessionStorage.removeItem(RUN_KEY); // the server restarted, so the run is gone
        setRunId(null);
      }
    })();
    return () => stopListening.current();
  }, [listen, syncRun]);

  async function start(jobText: string, cvName: string) {
    const { id } = await api.startRun(jobText, cvName);
    setCvLabel(cvName.split("/").pop() ?? "");
    sessionStorage.setItem(RUN_KEY, id);
    setRunId(id);
    setPhase("working");
    window.scrollTo({ top: 0 });
    listen(id, -1);
  }

  async function decide(body: Parameters<typeof api.decide>[1]) {
    if (!runId) return;
    try {
      setRunError("");
      setStepsAtDecision(steps.length);
      setPending(body.action); // stay on the review step; the letter shows progress
      const { after } = await api.decide(runId, body);
      listen(runId, after);
    } catch (e) {
      setPending(null);
      setRunError(e instanceof ApiError ? e.message : "Could not send your decision.");
    }
  }

  async function reconnect() {
    if (!runId) return;
    const v = await syncRun(runId);
    if (v.status === "running") listen(runId, v.event_count - 1);
    else setConnectionLost(false);
  }

  const running = phase === "working" && !runError;

  return (
    <>
      <Header config={config} />
      <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6 sm:py-8">
        <div className="mb-8 flex flex-wrap items-center justify-between gap-4">
          <Stepper phase={phase} />
          {phase !== "start" && phase !== "done" && (
            <Button variant="quiet" onClick={reset}>
              Start over
            </Button>
          )}
        </div>

        {bootError && (
          <Notice tone="bad" icon={<AlertCircle className="size-4" />}>
            <p className="font-medium">The app can&apos;t reach the agent.</p>
            <p className="mt-1">{bootError}</p>
          </Notice>
        )}

        {waking && (
          <div className="mb-6">
            <Notice tone="info" icon={<Loader2 className="size-4 animate-spin text-pen" />}>
              <p className="font-medium text-ink">Starting the server…</p>
              <p className="mt-1">
                This free demo sleeps when nobody is using it, so waking up can take up to a minute. You can
                paste a job advert while you wait.
              </p>
            </Notice>
          </div>
        )}

        {!bootError && phase === "start" && (
          <StartForm config={config} cvs={cvs} onCvsChange={(list) => setCvs(list)} onStart={start} />
        )}

        {phase === "working" && (
          <div className="grid gap-6 lg:grid-cols-[320px_minmax(0,1fr)]">
            <Panel className="p-3 lg:self-start">
              <Timeline
                steps={steps}
                running={running}
                title={runError ? "The agent stopped" : running ? "Working…" : "Steps"}
                job={job}
                gaps={gaps}
                resources={resources}
                cvLabel={cvLabel}
              />
            </Panel>
            <div className="min-w-0 space-y-6">
              {runError && (
                <Notice tone="bad" icon={<AlertCircle className="size-4" />}>
                  <p className="font-medium">{runError}</p>
                  <button className="mt-2 underline" onClick={reset}>
                    Start a new application
                  </button>
                </Notice>
              )}
              {connectionLost && !runError && (
                <Notice tone="flag" icon={<RefreshCw className="size-4" />}>
                  Lost the live connection to the agent.{" "}
                  <button className="font-medium underline" onClick={reconnect}>
                    Reconnect
                  </button>
                </Notice>
              )}
              {gaps ? (
                <div className="grid gap-6 xl:grid-cols-2">
                  <SkillsPanel job={job} gaps={gaps} />
                  <ResourcesPanel resources={resources} />
                </div>
              ) : (
                !runError && (
                  <Panel className="grid min-h-64 place-items-center p-8 text-center">
                    <div>
                      <p className="font-letter text-xl">{job ? `${job.job_title} at ${job.company}` : "Reading the advert…"}</p>
                      <p className="mt-2 text-sm text-muted">Your skill match appears here as soon as it is ready.</p>
                    </div>
                  </Panel>
                )
              )}
            </div>
          </div>
        )}

        {phase === "review" && review && (
          <div className="space-y-6">
            {runError && (
              <Notice tone="bad" icon={<AlertCircle className="size-4" />}>
                <p>{runError}</p>
                <button className="mt-1 underline" onClick={reset}>
                  Start a new application
                </button>
              </Notice>
            )}
            {gaps && (
              <details className="group rounded-lg border border-line bg-sheet">
                <summary className="flex cursor-pointer list-none items-center justify-between gap-4 px-5 py-3 text-sm">
                  <span>
                    <span className="font-medium">{job ? `${job.job_title}, ${job.company}` : "Skill match"}</span>
                    <span className="ml-2 text-muted">{Math.round(gaps.match_score)}/100 match</span>
                  </span>
                  <span className="text-pen group-open:hidden">Show skills and courses</span>
                  <span className="hidden text-pen group-open:inline">Hide</span>
                </summary>
                <div className="grid gap-6 border-t border-line p-5 xl:grid-cols-2">
                  <SkillsPanel job={null} gaps={gaps} />
                  <ResourcesPanel resources={resources} />
                </div>
              </details>
            )}
            <Review
              key={`${review.revision}-${review.cover_letter.length}`}
              review={review}
              drafts={drafts}
              pending={pending}
              newSteps={steps.slice(stepsAtDecision)}
              onDecide={decide}
            />
          </div>
        )}

        {phase === "done" && runId && (
          <Done runId={runId} decision={decision} letter={finalLetter} onRestart={reset} />
        )}
      </main>
    </>
  );
}
