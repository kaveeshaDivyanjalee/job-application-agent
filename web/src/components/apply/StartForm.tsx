"use client";

import { FileText, Upload, Wand2 } from "lucide-react";
import { useRef, useState } from "react";
import { api, ApiError, type Config, type CvFile } from "@/lib/api";
import { Button, Notice, Panel } from "@/components/ui";
import { AlertCircle, Lock } from "lucide-react";

const MIN_JOB_CHARS = 80;

export function StartForm({
  config,
  cvs,
  onCvsChange,
  onStart,
}: {
  config: Config | null;
  cvs: CvFile[];
  onCvsChange: (cvs: CvFile[], select?: string) => void;
  onStart: (jobText: string, cvName: string) => Promise<void>;
}) {
  const [cv, setCv] = useState<string>("");
  const [jobText, setJobText] = useState("");
  const [busy, setBusy] = useState<"" | "upload" | "sample" | "start">("");
  const [error, setError] = useState("");
  const fileInput = useRef<HTMLInputElement>(null);

  const selected = cv || cvs.find((c) => c.sample)?.name || cvs[0]?.name || "";
  const tooShort = jobText.trim().length < MIN_JOB_CHARS;

  async function upload(file: File) {
    setError("");
    setBusy("upload");
    try {
      const saved = await api.uploadCv(file);
      onCvsChange(await api.cvs(), saved.name);
      setCv(saved.name);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Upload failed.");
    } finally {
      setBusy("");
      if (fileInput.current) fileInput.current.value = "";
    }
  }

  async function useSample() {
    setBusy("sample");
    try {
      setJobText((await api.sampleJob()).text);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not load the sample advert.");
    } finally {
      setBusy("");
    }
  }

  async function start() {
    setError("");
    setBusy("start");
    try {
      await onStart(jobText.trim(), selected);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not start the agent.");
      setBusy("");
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
      <div className="space-y-6">
        <div>
          <h1 className="font-letter text-[2.1rem] leading-[1.15] text-ink sm:text-[2.5rem]">
            Apply with a letter you can stand behind.
          </h1>
          <p className="mt-3 max-w-md text-[15px] leading-relaxed text-muted">
            The agent compares your CV with the job, finds free courses for the gaps, writes a cover letter, and
            checks every claim against your CV. Nothing is saved until you approve it.
          </p>
        </div>

        <Panel className="p-5">
          <h2 className="text-[15px] font-semibold">1. Choose your CV</h2>
          <fieldset className="mt-3 space-y-2">
            <legend className="sr-only">CV file</legend>
            {cvs.length === 0 && (
              <p className="text-sm text-muted">{config ? "No CVs yet. Upload one below." : "Loading CVs…"}</p>
            )}
            {cvs.map((c) => (
              <label
                key={c.name}
                className={`flex cursor-pointer items-center gap-3 rounded-md border px-3 py-2.5 text-sm transition-colors ${
                  selected === c.name ? "border-pen bg-pen/5" : "border-line hover:border-ink/30"
                }`}
              >
                <input
                  type="radio"
                  name="cv"
                  value={c.name}
                  checked={selected === c.name}
                  onChange={() => setCv(c.name)}
                  className="accent-pen"
                />
                <FileText className="size-4 shrink-0 text-muted" aria-hidden />
                <span className="min-w-0 flex-1 truncate">{c.label}</span>
                {c.sample && <span className="text-xs text-muted">sample</span>}
                {!c.sample && config?.public_demo && <span className="text-xs text-muted">private</span>}
              </label>
            ))}
          </fieldset>

          <input
            ref={fileInput}
            type="file"
            accept=".pdf,.md,.txt"
            className="sr-only"
            id="cv-upload"
            onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])}
          />
          <Button
            variant="quiet"
            className="mt-3 -ml-2"
            busy={busy === "upload"}
            disabled={!config}
            onClick={() => fileInput.current?.click()}
          >
            {busy !== "upload" && <Upload className="size-4" aria-hidden />}
            Upload your CV (PDF, Markdown or text, up to 5 MB)
          </Button>
          {config?.public_demo && (
            <p className="mt-2 flex gap-2 text-xs leading-relaxed text-muted">
              <Lock className="mt-0.5 size-3.5 shrink-0" aria-hidden />
              Your CV is private. Only you can see it here, and it is deleted automatically after{" "}
              {config.upload_ttl_minutes} minutes. No sign-in needed.
            </p>
          )}
        </Panel>
      </div>

      <Panel className="flex flex-col p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-[15px] font-semibold">
            <label htmlFor="job-text">2. Paste the job advert</label>
          </h2>
          <Button variant="quiet" className="-mr-2" busy={busy === "sample"} disabled={!config} onClick={useSample}>
            {busy !== "sample" && <Wand2 className="size-4" aria-hidden />}
            Try a sample advert
          </Button>
        </div>
        <textarea
          id="job-text"
          value={jobText}
          onChange={(e) => setJobText(e.target.value)}
          placeholder="Paste the full advert: job title, company, requirements and responsibilities."
          className="mt-3 min-h-72 flex-1 resize-y rounded-md border border-line bg-paper/40 p-4 text-sm leading-relaxed outline-none placeholder:text-muted/70 focus:border-pen focus:bg-sheet"
        />
        <div className="mt-2 flex justify-between text-xs text-muted" aria-live="polite">
          <span>{tooShort && jobText ? `Add a little more text (${MIN_JOB_CHARS} characters minimum).` : ""}</span>
          <span>{jobText.trim().length.toLocaleString()} characters</span>
        </div>

        {error && (
          <div className="mt-4">
            <Notice tone="bad" icon={<AlertCircle className="size-4" />}>
              {error}
            </Notice>
          </div>
        )}

        <div className="mt-5 flex flex-wrap items-center gap-3 border-t border-line pt-5">
          <Button variant="primary" busy={busy === "start"} disabled={tooShort || !selected} onClick={start}>
            Analyse and write my letter
          </Button>
          <span className="text-xs text-muted">Takes about a minute.</span>
        </div>
      </Panel>
    </div>
  );
}
