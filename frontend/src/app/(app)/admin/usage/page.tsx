"use client";

import { useState } from "react";
import { LoadError, PageTitle } from "@/components/Shell";
import { Empty } from "@/components/ui";
import { useLoad } from "@/lib/api";
import { dollars, number, seconds, when, words } from "@/lib/labels";
import type { UsageTotals } from "@/lib/types";

interface Report {
  month: string;
  totals: UsageTotals;
  months: { month: string; tasks: number; tokens: number; cost_usd: number; avg_latency_ms: number }[];
  tasks: {
    task_id: string;
    case_name: string;
    started_by_name: string | null;
    status: string;
    steps_used: number;
    tokens_in: number;
    tokens_out: number;
    cost_usd: number;
    latency_ms: number;
    stop_reason: string | null;
    created_at: string;
  }[];
}

const monthName = (month: string) =>
  new Date(`${month}-01T00:00:00Z`).toLocaleDateString("en-GB", { month: "long", year: "numeric", timeZone: "UTC" });

export default function UsagePage() {
  const [month, setMonth] = useState<string>();
  const { data, error } = useLoad<Report>(`/admin/usage${month ? `?month=${month}-01` : ""}`);
  if (!data) return <LoadError message={error?.message} />;
  const { totals } = data;
  const months = data.months.some((m) => m.month === data.month)
    ? data.months
    : [{ month: data.month, tasks: 0, tokens: 0, cost_usd: 0, avg_latency_ms: 0 }, ...data.months];
  return (
    <>
      <PageTitle>Usage</PageTitle>
      <LoadError message={error?.message} />
      <section>
        <h2>{monthName(data.month)}</h2>
        <dl className="figures">
          <div><dt>Tasks</dt><dd>{number(totals.tasks)}</dd></div>
          <div><dt>Tokens</dt><dd>{number(totals.tokens)}</dd></div>
          <div><dt>Cost</dt><dd>{dollars(totals.cost_usd)}</dd></div>
          <div><dt>Average time</dt><dd>{seconds(totals.avg_latency_ms)}</dd></div>
        </dl>
        {totals.tasks > 0 && <p>Why tasks stopped: {Object.entries(totals.stop_reasons).map(([reason, count]) => `${words(reason).toLowerCase()} ${count}`).join(", ")}.</p>}
      </section>
      <section>
        <h2>By task</h2>
        {data.tasks.length === 0 ? <Empty>No research tasks in this month.</Empty> : (
          <div className="scroll" tabIndex={0} role="region" aria-label="Tasks table">
            <table>
              <thead><tr><th>Started</th><th>Case</th><th>By</th><th>Stopped because</th><th className="n">Steps</th><th className="n">Tokens in</th><th className="n">Tokens out</th><th className="n">Cost</th><th className="n">Time</th></tr></thead>
              <tbody>
                {data.tasks.map((t) => (
                  <tr key={t.task_id}>
                    <td className="nowrap">{when(t.created_at)}</td><td>{t.case_name}</td><td>{t.started_by_name}</td><td>{words(t.stop_reason ?? t.status)}</td>
                    <td className="n">{number(t.steps_used)}</td><td className="n">{number(t.tokens_in)}</td><td className="n">{number(t.tokens_out)}</td><td className="n">{dollars(t.cost_usd)}</td><td className="n">{seconds(t.latency_ms)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <section>
        <h2>By month</h2>
        <div className="scroll" tabIndex={0} role="region" aria-label="Months table">
          <table>
            <thead><tr><th>Month</th><th className="n">Tasks</th><th className="n">Tokens</th><th className="n">Cost</th><th className="n">Average time</th></tr></thead>
            <tbody>
              {months.map((m) => (
                <tr key={m.month}>
                  <th scope="row"><button className="link" aria-current={m.month === data.month || undefined} onClick={() => setMonth(m.month)}>{monthName(m.month)}</button></th>
                  <td className="n">{number(m.tasks)}</td><td className="n">{number(m.tokens)}</td><td className="n">{dollars(m.cost_usd)}</td><td className="n">{seconds(m.avg_latency_ms)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
