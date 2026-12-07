"use client";

import { Check, Copy, FileCheck2, FileDown, Plus, XCircle } from "lucide-react";
import { useState } from "react";
import { letterPdfUrl, reportPdfUrl } from "@/lib/api";
import { Button, Panel } from "@/components/ui";

const linkButton =
  "inline-flex items-center justify-center gap-2 rounded-md px-4 py-2.5 text-sm font-medium transition-colors";

export function Done({
  runId,
  decision,
  letter,
  onRestart,
}: {
  runId: string;
  decision: string | null;
  letter: string | null;
  onRestart: () => void;
}) {
  const [copied, setCopied] = useState(false);
  const approved = decision === "approve";

  async function copy() {
    if (!letter) return;
    await navigator.clipboard.writeText(letter);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  return (
    <div className="mx-auto max-w-2xl">
      <Panel className="sheet-in p-6 sm:p-8">
        <div className="flex items-start gap-4">
          <span
            className={`grid size-10 shrink-0 place-items-center rounded-full ${approved ? "bg-ok-soft text-ok" : "bg-paper text-muted"}`}
          >
            {approved ? <FileCheck2 className="size-5" aria-hidden /> : <XCircle className="size-5" aria-hidden />}
          </span>
          <div>
            <h1 className="font-letter text-2xl leading-snug">
              {approved ? "Your letter is approved and ready." : "Letter discarded. Your skill report is ready."}
            </h1>
            <p className="mt-1 text-sm text-muted">
              {approved
                ? "Download it as a PDF, or copy the text into an online application form."
                : "Use the report to plan your learning, then try again when your CV is updated."}
            </p>
          </div>
        </div>

        <div className="mt-6 flex flex-wrap gap-2">
          {approved && (
            <a href={letterPdfUrl(runId)} download className={`${linkButton} bg-pen text-white hover:bg-pen-dark`}>
              <FileDown className="size-4" aria-hidden /> Download cover letter (PDF)
            </a>
          )}
          <a
            href={reportPdfUrl(runId)}
            download
            className={`${linkButton} ${approved ? "border border-line bg-sheet text-ink hover:border-ink/40" : "bg-pen text-white hover:bg-pen-dark"}`}
          >
            <FileDown className="size-4" aria-hidden /> Download skill report (PDF)
          </a>
          {approved && letter && (
            <Button variant="quiet" onClick={copy}>
              {copied ? <Check className="size-4" aria-hidden /> : <Copy className="size-4" aria-hidden />}
              {copied ? "Copied" : "Copy letter text"}
            </Button>
          )}
        </div>
        <p className="mt-3 text-xs text-muted">
          The skill report lists your matched and missing skills with free course links.
        </p>

        <div className="mt-6 border-t border-line pt-5">
          <Button variant="quiet" className="-ml-2" onClick={onRestart}>
            <Plus className="size-4" aria-hidden /> Start a new application
          </Button>
        </div>
      </Panel>
    </div>
  );
}
