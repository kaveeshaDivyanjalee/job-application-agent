import { Loader2 } from "lucide-react";
import type { ButtonHTMLAttributes, ReactNode } from "react";

type Variant = "primary" | "secondary" | "quiet" | "danger";

const VARIANTS: Record<Variant, string> = {
  primary: "bg-pen text-white hover:bg-pen-dark disabled:bg-pen/40",
  secondary: "bg-sheet text-ink border border-line hover:border-ink/40 disabled:text-muted",
  quiet: "text-muted hover:text-ink hover:bg-ink/5 disabled:opacity-50",
  danger: "bg-sheet text-bad border border-line hover:border-bad/50 disabled:opacity-50",
};

export function Button({
  variant = "secondary",
  busy = false,
  className = "",
  children,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; busy?: boolean }) {
  return (
    <button
      {...props}
      disabled={props.disabled || busy}
      className={`inline-flex items-center justify-center gap-2 rounded-md px-4 py-2.5 text-sm font-medium transition-colors disabled:cursor-not-allowed ${VARIANTS[variant]} ${className}`}
    >
      {busy && <Loader2 className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

export function Panel({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <section className={`rounded-lg border border-line bg-sheet ${className}`}>{children}</section>;
}

export function SkillTag({ name, kind }: { name: string; kind: "have" | "missing" | "nice" }) {
  const styles = {
    have: "bg-ok-soft text-ok border-ok/20",
    missing: "bg-bad-soft text-bad border-bad/20",
    nice: "bg-paper text-muted border-line",
  }[kind];
  return <span className={`inline-flex items-center rounded border px-2 py-0.5 text-[13px] ${styles}`}>{name}</span>;
}

export function Notice({
  tone,
  icon,
  children,
}: {
  tone: "ok" | "flag" | "bad" | "info";
  icon: ReactNode;
  children: ReactNode;
}) {
  const styles = {
    ok: "bg-ok-soft text-ok border-ok/25",
    flag: "bg-flag-soft text-flag border-flag/25",
    bad: "bg-bad-soft text-bad border-bad/25",
    info: "bg-sheet text-muted border-line",
  }[tone];
  return (
    <div role={tone === "bad" ? "alert" : "status"} className={`flex gap-3 rounded-md border px-4 py-3 text-sm ${styles}`}>
      <span className="mt-0.5 shrink-0">{icon}</span>
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  );
}
