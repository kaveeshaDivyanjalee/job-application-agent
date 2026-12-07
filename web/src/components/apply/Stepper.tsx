import { Check } from "lucide-react";

export type Phase = "start" | "working" | "review" | "done";
const PHASES: { id: Phase; label: string }[] = [
  { id: "start", label: "Your CV and the job" },
  { id: "working", label: "Analysis" },
  { id: "review", label: "Review the letter" },
  { id: "done", label: "Saved" },
];

export function Stepper({ phase }: { phase: Phase }) {
  const current = PHASES.findIndex((p) => p.id === phase);
  return (
    <ol className="flex flex-wrap items-center gap-x-2 gap-y-2 text-sm" aria-label="Progress">
      {PHASES.map((p, i) => {
        const finished = phase === "done"; // the last step turns green too
        const done = i < current || finished;
        const active = i === current && !finished;
        return (
          <li key={p.id} className="flex items-center gap-2" aria-current={active ? "step" : undefined}>
            <span
              className={`grid size-6 place-items-center rounded-full text-xs font-semibold ${
                done ? "bg-ok text-white" : active ? "bg-ink text-white" : "border border-line bg-sheet text-muted"
              }`}
            >
              {done ? <Check className="size-3.5" aria-hidden /> : i + 1}
            </span>
            <span className={active || (finished && i === PHASES.length - 1) ? "font-medium text-ink" : "text-muted"}>{p.label}</span>
            {i < PHASES.length - 1 && <span aria-hidden className="mx-1 h-px w-6 bg-line sm:w-10" />}
          </li>
        );
      })}
    </ol>
  );
}
