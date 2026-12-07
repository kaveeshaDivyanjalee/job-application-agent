import Link from "next/link";
import type { Config } from "@/lib/api";

const PROVIDER_NAMES: Record<string, string> = {
  ollama: "Ollama (on this computer)",
  gemini: "Gemini",
  groq: "Groq",
  demo: "Demo mode",
};

export function Header({ config, area = "apply" }: { config: Config | null; area?: "apply" | "admin" }) {
  return (
    <header className="border-b border-line bg-sheet">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
        <Link href="/" className="flex items-center gap-2.5">
          <span aria-hidden className="grid size-8 place-items-center rounded-md bg-ink font-letter text-lg text-white">
            J
          </span>
          <span className="leading-tight">
            <span className="block text-[15px] font-semibold">Job Application Agent</span>
            <span className="hidden text-xs text-muted sm:block">
              {area === "admin" ? "Admin dashboard" : "Honest cover letters, checked against your CV"}
            </span>
          </span>
        </Link>
        <nav className="flex items-center gap-3 text-sm">
          {config && area === "admin" && (
            <span
              className="hidden rounded-full border border-line px-3 py-1 text-xs text-muted md:inline"
              title={config.llm_model}
            >
              {PROVIDER_NAMES[config.llm_provider] ?? config.llm_provider} · {config.llm_model}
            </span>
          )}
          {area === "apply" ? (
            !config || config.public_demo ? null : (
            <Link href="/admin" className="rounded-md px-3 py-1.5 text-muted hover:bg-ink/5 hover:text-ink">
              Admin
            </Link>
            )
          ) : (
            <Link href="/" className="rounded-md px-3 py-1.5 text-muted hover:bg-ink/5 hover:text-ink">
              Back to app
            </Link>
          )}
        </nav>
      </div>
    </header>
  );
}
