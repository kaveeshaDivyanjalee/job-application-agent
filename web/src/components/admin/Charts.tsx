"use client";

import { useState } from "react";

/** Runs per day: one series, one colour, columns anchored to the baseline. */
export function RunsPerDay({ data }: { data: { date: string; count: number }[] }) {
  const [hover, setHover] = useState<number | null>(null);
  const max = Math.max(1, ...data.map((d) => d.count));
  const ticks = max <= 4 ? Array.from({ length: max + 1 }, (_, i) => i) : [0, Math.round(max / 2), max];
  const fmt = (iso: string) => new Date(iso + "T00:00:00").toLocaleDateString(undefined, { day: "numeric", month: "short" });

  return (
    <figure>
      <div className="relative flex h-44 gap-2">
        {/* y axis */}
        <div className="relative w-6 shrink-0 text-right text-[11px] tabular-nums text-muted" aria-hidden>
          {ticks.map((t) => (
            <span key={t} className="absolute right-0 -translate-y-1/2" style={{ bottom: `${(t / max) * 100}%`, transform: "translateY(50%)" }}>
              {t}
            </span>
          ))}
        </div>
        <div className="relative flex-1">
          {ticks.map((t) => (
            <div key={t} className="absolute inset-x-0 h-px bg-line/70" style={{ bottom: `${(t / max) * 100}%` }} aria-hidden />
          ))}
          <div className="absolute inset-0 flex items-end gap-[2px]">
            {data.map((d, i) => (
              <div
                key={d.date}
                className="relative flex h-full flex-1 items-end justify-center"
                onMouseEnter={() => setHover(i)}
                onMouseLeave={() => setHover(null)}
              >
                <div
                  className={`w-full max-w-7 rounded-t-[4px] ${hover === i ? "bg-pen-dark" : "bg-pen"}`}
                  style={{ height: d.count ? `${(d.count / max) * 100}%` : 0 }}
                />
                {hover === i && (
                  <div className="pointer-events-none absolute bottom-full z-10 mb-1 whitespace-nowrap rounded border border-line bg-sheet px-2 py-1 text-xs shadow-sm">
                    <span className="text-muted">{fmt(d.date)}</span> <span className="font-semibold tabular-nums">{d.count}</span>{" "}
                    {d.count === 1 ? "run" : "runs"}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      </div>
      <div className="mt-1.5 ml-8 flex justify-between text-[11px] text-muted" aria-hidden>
        <span>{fmt(data[0].date)}</span>
        <span>{fmt(data[data.length - 1].date)}</span>
      </div>
      <figcaption className="sr-only">
        Runs per day for the last 14 days: {data.map((d) => `${fmt(d.date)} ${d.count}`).join(", ")}
      </figcaption>
    </figure>
  );
}

/** Ranked horizontal bars with the value at the end of each bar. */
export function RankedBars({
  rows,
  format = (v) => String(v),
  empty,
}: {
  rows: { label: string; value: number }[];
  format?: (v: number) => string;
  empty: string;
}) {
  if (rows.length === 0) return <p className="py-6 text-sm text-muted">{empty}</p>;
  const max = Math.max(...rows.map((r) => r.value), 1);
  return (
    <table className="w-full text-sm">
      <tbody>
        {rows.map((r) => (
          <tr key={r.label} className="group" title={`${r.label}: ${format(r.value)}`}>
            <th scope="row" className="w-[42%] max-w-0 truncate py-1.5 pr-3 text-left font-normal text-ink">
              {r.label}
            </th>
            <td className="py-1.5">
              <div className="flex items-center gap-2">
                <div className="h-2.5 flex-1">
                  <div
                    className="h-full rounded-r-[4px] bg-pen group-hover:bg-pen-dark"
                    style={{ width: `${Math.max(2, (r.value / max) * 100)}%` }}
                  />
                </div>
                <span className="w-14 shrink-0 text-right text-xs tabular-nums text-muted">{format(r.value)}</span>
              </div>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
