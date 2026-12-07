"use client";

import { diffWords } from "diff";
import { AlertTriangle, Check, CheckCircle2, Circle, History, Info, Loader2, Pencil, RotateCcw, X } from "lucide-react";
import { useMemo, useState } from "react";
import type { Claim, Review as ReviewData, Step } from "@/lib/api";

export type Pending = "approve" | "revise" | "reject" | null;

/** Shown on top of the letter while the agent rewrites it, so the user never leaves this step. */
function RevisingOverlay({ newSteps }: { newSteps: Step[] }) {
  const has = (id: string) => newSteps.some((s) => s.step === id);
  const lines = [
    { id: "draft_letter", label: "Rewriting your letter" },
    { id: "fact_check", label: "Checking facts against your CV" },
  ];
  const firstOpen = lines.findIndex((l) => !has(l.id));
  return (
    <div className="absolute inset-0 z-10 flex items-start justify-center rounded-sm bg-sheet/70 pt-24 backdrop-blur-[1px]">
      <div role="status" aria-live="polite" className="w-72 rounded-lg border border-line bg-sheet p-4 shadow-lg">
        <ul className="space-y-2.5 text-sm">
          {lines.map((l, i) => (
            <li key={l.id} className="flex items-center gap-2.5">
              {has(l.id) ? (
                <Check className="size-4 text-ok" aria-label="done" />
              ) : i === firstOpen ? (
                <Loader2 className="size-4 animate-spin text-pen" aria-label="working" />
              ) : (
                <Circle className="size-4 text-line" aria-label="waiting" />
              )}
              <span className={has(l.id) || i === firstOpen ? "text-ink" : "text-muted"}>{l.label}</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
import { Button, Notice, Panel } from "@/components/ui";

type Segment = { text: string; claim?: number };

/** Split the letter so each flagged quote can be drawn with a proofreader's mark. */
function markClaims(letter: string, claims: Claim[]): Segment[] {
  const hits: { start: number; end: number; claim: number }[] = [];
  const lower = letter.toLowerCase();
  claims.forEach((c, i) => {
    const q = c.quote.trim().replace(/^["“]|["”]$/g, "").toLowerCase();
    if (!q) return;
    const at = lower.indexOf(q);
    if (at >= 0 && !hits.some((h) => at < h.end && at + q.length > h.start)) {
      hits.push({ start: at, end: at + q.length, claim: i });
    }
  });
  hits.sort((a, b) => a.start - b.start);
  const out: Segment[] = [];
  let pos = 0;
  for (const h of hits) {
    if (h.start > pos) out.push({ text: letter.slice(pos, h.start) });
    out.push({ text: letter.slice(h.start, h.end), claim: h.claim });
    pos = h.end;
  }
  if (pos < letter.length) out.push({ text: letter.slice(pos) });
  return out;
}

function LetterSheet({ letter, claims, active }: { letter: string; claims: Claim[]; active: number | null }) {
  const segments = useMemo(() => markClaims(letter, claims), [letter, claims]);
  return (
    <div className="whitespace-pre-wrap font-letter text-[16.5px] leading-[1.75] text-ink">
      {segments.map((s, i) =>
        s.claim === undefined ? (
          <span key={i}>{s.text}</span>
        ) : (
          <mark
            key={i}
            id={`claim-${s.claim}`}
            className={`proof-mark text-ink ${active === s.claim ? "ring-2 ring-flag/60" : ""}`}
          >
            {s.text}
            <sup className="ml-0.5 font-sans text-[10px] font-semibold text-flag">{s.claim + 1}</sup>
          </mark>
        ),
      )}
    </div>
  );
}

function DraftCompare({ drafts }: { drafts: string[] }) {
  const [pick, setPick] = useState(drafts.length - 2);
  const older = drafts[pick];
  const newer = drafts[pick + 1];
  const parts = useMemo(() => diffWords(older, newer), [older, newer]);
  return (
    <div>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <label htmlFor="draft-pick" className="text-muted">
          Changes from
        </label>
        <select
          id="draft-pick"
          value={pick}
          onChange={(e) => setPick(Number(e.target.value))}
          className="rounded-md border border-line bg-sheet px-2 py-1"
        >
          {drafts.slice(0, -1).map((_, i) => (
            <option key={i} value={i}>
              draft {i + 1} to draft {i + 2}
            </option>
          ))}
        </select>
        <span className="ml-auto flex gap-3 text-xs text-muted">
          <span>
            <span className="rounded bg-ok-soft px-1 text-ok">added</span>
          </span>
          <span>
            <span className="rounded bg-bad-soft px-1 text-bad line-through">removed</span>
          </span>
        </span>
      </div>
      <div className="mt-4 whitespace-pre-wrap font-letter text-[15.5px] leading-[1.75]">
        {parts.map((p, i) =>
          p.added ? (
            <ins key={i} className="rounded bg-ok-soft text-ok no-underline">
              {p.value}
            </ins>
          ) : p.removed ? (
            <del key={i} className="rounded bg-bad-soft text-bad">
              {p.value}
            </del>
          ) : (
            <span key={i}>{p.value}</span>
          ),
        )}
      </div>
    </div>
  );
}

export function Review({
  review,
  drafts,
  pending,
  newSteps,
  onDecide,
}: {
  review: ReviewData;
  drafts: string[];
  pending: Pending;
  newSteps: Step[];
  onDecide: (body: { action: "approve" | "revise" | "reject"; feedback?: string; edited_letter?: string }) => Promise<void>;
}) {
  const [tab, setTab] = useState<"letter" | "edit" | "changes">("letter");
  const [text, setText] = useState(review.cover_letter);
  const [feedback, setFeedback] = useState("");
  const [clicked, setClicked] = useState<"" | "approve" | "revise" | "reject">("");
  const busy = pending ?? clicked;
  const [confirmReject, setConfirmReject] = useState(false);
  const [activeClaim, setActiveClaim] = useState<number | null>(null);

  const claims = review.unsupported_claims;
  const edited = text.trim() !== review.cover_letter.trim();
  const canRevise = review.revisions_left > 0;

  async function decide(action: "approve" | "revise" | "reject") {
    setClicked(action);
    try {
      await onDecide({
        action,
        feedback: action === "revise" ? feedback.trim() || undefined : undefined,
        edited_letter: action === "approve" && edited ? text : undefined,
      });
    } finally {
      setClicked("");
    }
  }

  function addClaimToFeedback(c: Claim) {
    const line = `Remove or rewrite: "${c.quote}" (${c.reason})`;
    setFeedback((f) => (f.includes(line) ? f : f ? `${f}\n${line}` : line));
  }

  const tabs = [
    { id: "letter" as const, label: "Letter", icon: null },
    { id: "edit" as const, label: "Edit text", icon: <Pencil className="size-3.5" aria-hidden /> },
    ...(drafts.length > 1
      ? [{ id: "changes" as const, label: `Changes (${drafts.length} drafts)`, icon: <History className="size-3.5" aria-hidden /> }]
      : []),
  ];

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
      {/* The letter: the one thing on this screen that matters most */}
      <div className="min-w-0">
        <div role="tablist" aria-label="Letter view" className="flex gap-1 border-b border-line">
          {tabs.map((t) => (
            <button
              key={t.id}
              role="tab"
              aria-selected={tab === t.id}
              onClick={() => setTab(t.id)}
              className={`-mb-px flex items-center gap-1.5 border-b-2 px-3 py-2 text-sm ${
                tab === t.id ? "border-ink font-medium text-ink" : "border-transparent text-muted hover:text-ink"
              }`}
            >
              {t.icon}
              {t.label}
            </button>
          ))}
        </div>

        <div className="sheet-in relative mt-4 rounded-sm bg-sheet px-6 py-8 shadow-[0_1px_2px_rgba(21,33,43,0.08),0_8px_24px_-12px_rgba(21,33,43,0.18)] sm:px-12 sm:py-12">
          {pending === "revise" && <RevisingOverlay newSteps={newSteps} />}
          {tab === "letter" && (
            <LetterSheet letter={edited ? text : review.cover_letter} claims={edited ? [] : claims} active={activeClaim} />
          )}
          {tab === "edit" && (
            <>
              <label htmlFor="letter-edit" className="sr-only">
                Edit the cover letter
              </label>
              <textarea
                id="letter-edit"
                value={text}
                onChange={(e) => setText(e.target.value)}
                className="min-h-[34rem] w-full resize-y bg-transparent font-letter text-[16.5px] leading-[1.75] outline-none"
              />
              {edited && (
                <div className="mt-3 flex items-center justify-between border-t border-line pt-3 text-xs text-muted">
                  <span>Your edits will be saved when you approve.</span>
                  <button className="flex items-center gap-1 hover:text-ink" onClick={() => setText(review.cover_letter)}>
                    <RotateCcw className="size-3.5" aria-hidden /> Undo my edits
                  </button>
                </div>
              )}
            </>
          )}
          {tab === "changes" && <DraftCompare drafts={drafts} />}
        </div>
      </div>

      {/* Decision rail */}
      <aside className="space-y-4 lg:sticky lg:top-6 lg:self-start">
        {!review.fact_checked ? (
          <Notice tone="info" icon={<Info className="size-4" />}>
            The fact check did not run for this draft. Read the letter carefully before approving.
          </Notice>
        ) : claims.length === 0 ? (
          <Notice tone="ok" icon={<CheckCircle2 className="size-4" />}>
            Every claim in this letter is backed by your CV.
          </Notice>
        ) : (
          <Panel className="border-flag/30 p-4">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-flag">
              <AlertTriangle className="size-4" aria-hidden />
              {claims.length === 1 ? "1 claim is not in your CV" : `${claims.length} claims are not in your CV`}
            </h3>
            <ol className="mt-3 space-y-3">
              {claims.map((c, i) => (
                <li
                  key={i}
                  className="text-sm"
                  onMouseEnter={() => setActiveClaim(i)}
                  onMouseLeave={() => setActiveClaim(null)}
                >
                  <p className="flex gap-2">
                    <span className="font-semibold text-flag">{i + 1}</span>
                    <span>
                      <q className="font-letter">{c.quote}</q>
                      <span className="mt-1 block text-xs text-muted">{c.reason}</span>
                    </span>
                  </p>
                  {canRevise && (
                    <button
                      className="mt-1 ml-5 text-xs text-pen hover:underline"
                      onClick={() => addClaimToFeedback(c)}
                    >
                      Ask the agent to fix this
                    </button>
                  )}
                </li>
              ))}
            </ol>
          </Panel>
        )}

        <Panel className="p-4">
          <label htmlFor="feedback" className="text-sm font-semibold">
            Ask for changes
          </label>
          <textarea
            id="feedback"
            value={feedback}
            onChange={(e) => setFeedback(e.target.value)}
            disabled={!canRevise}
            placeholder={canRevise ? "For example: make it shorter and mention my RAG project." : ""}
            className="mt-2 min-h-24 w-full resize-y rounded-md border border-line p-2.5 text-sm outline-none focus:border-pen disabled:bg-paper"
          />
          <Button
            className="mt-2 w-full"
            busy={busy === "revise"}
            disabled={!canRevise || !!busy}
            onClick={() => decide("revise")}
          >
            {busy === "revise" ? "Revising…" : "Revise the letter"}
          </Button>
          <p className="mt-2 text-xs text-muted">
            {canRevise
              ? `You can ask for ${review.revisions_left} more ${review.revisions_left === 1 ? "change" : "changes"}.`
              : "No more changes. Edit the text yourself, then approve or reject."}
          </p>
        </Panel>

        <div className="space-y-2">
          <Button variant="primary" className="w-full" busy={busy === "approve"} disabled={!!busy} onClick={() => decide("approve")}>
            {busy !== "approve" && <Check className="size-4" aria-hidden />}
            {busy === "approve" ? "Saving…" : edited ? "Approve with my edits" : "Approve the letter"}
          </Button>
          {!confirmReject ? (
            <Button variant="quiet" className="w-full" disabled={!!busy} onClick={() => setConfirmReject(true)}>
              Reject the letter
            </Button>
          ) : (
            <div className="rounded-md border border-line bg-sheet p-3 text-sm">
              <p>The letter will be discarded. Your skill report is still saved.</p>
              <div className="mt-2 flex gap-2">
                <Button variant="danger" busy={busy === "reject"} onClick={() => decide("reject")}>
                  <X className="size-4" aria-hidden /> Reject
                </Button>
                <Button variant="quiet" onClick={() => setConfirmReject(false)}>
                  Keep reviewing
                </Button>
              </div>
            </div>
          )}
        </div>
      </aside>
    </div>
  );
}
