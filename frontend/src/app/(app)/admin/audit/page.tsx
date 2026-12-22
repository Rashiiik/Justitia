"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { LoadError, PageTitle } from "@/components/Shell";
import { Empty, Field, SelectField, Tag } from "@/components/ui";
import { useLoad } from "@/lib/api";
import { actionLabel, resultLabel, when } from "@/lib/labels";
import type { AdminCase, AuditEntry, User } from "@/lib/types";

const GROUPS = { "": "Every event", auth: "All sign-in events", user: "All user changes", invite: "All invitations", case: "All case events" };

export default function AuditPage() {
  return <Suspense><Audit /></Suspense>;
}

function Audit() {
  const initial = useSearchParams().get("action") ?? "";
  const [filters, setFilters] = useState<Record<string, string>>({ action: initial });
  const [trail, setTrail] = useState<number[]>([]);
  const query = new URLSearchParams(Object.entries(filters).filter(([, value]) => value));
  if (trail.length) query.set("before", String(trail.at(-1)));
  const { data, error } = useLoad<{ entries: AuditEntry[]; next_before: number | null; actions: string[] }>(`/admin/audit?${query}`);
  const users = useLoad<User[]>("/admin/users");
  const cases = useLoad<AdminCase[]>("/admin/cases");

  const set = (name: string) => (value: string) => {
    setTrail([]);
    setFilters((old) => ({ ...old, [name]: value }));
  };
  const actions = Object.fromEntries((data?.actions ?? []).map((a) => [a, actionLabel(a)]));
  return (
    <>
      <PageTitle>Audit log</PageTitle>
      <form className="filters" onSubmit={(event) => event.preventDefault()}>
        <SelectField label="Person" name="user_id" options={{ "": "Everyone", ...Object.fromEntries(users.data?.map((u) => [u.id, u.name]) ?? []) }} onChange={set("user_id")} />
        <SelectField label="Case" name="case_id" options={{ "": "Every case", ...Object.fromEntries(cases.data?.map((c) => [c.case_id, c.name]) ?? []) }} onChange={set("case_id")} />
        <SelectField label="Event" name="action" options={{ ...GROUPS, ...actions }} defaultValue={initial} onChange={set("action")} />
        <Field label="From" name="date_from" type="date" onChange={(e) => set("date_from")(e.target.value)} />
        <Field label="To" name="date_to" type="date" onChange={(e) => set("date_to")(e.target.value)} />
      </form>
      <LoadError message={error?.message} />
      {data?.entries.length === 0 && <Empty>No events match these filters.</Empty>}
      {!!data?.entries.length && (
        <div className="scroll" tabIndex={0} role="region" aria-label="Audit log table">
          <table>
            <thead><tr><th>When</th><th>Who</th><th>Event</th><th>About</th><th>Result</th><th>IP address</th></tr></thead>
            <tbody>
              {data.entries.map((e) => (
                <tr key={e.id}>
                  <td className="nowrap">{when(e.at)}</td>
                  <td>{e.actor_name ?? (e.actor_id ? "Removed user" : "Unknown")}</td>
                  <td>{actionLabel(e.action)}</td>
                  <td>{[e.target_name !== e.actor_name && e.target_name, e.case_name ?? (e.case_id && "Deleted case")].filter(Boolean).join(", ")}</td>
                  <td><Tag tone={e.result === "ok" ? "plain" : e.result === "locked" ? "bad" : "warn"}>{resultLabel(e.result)}</Tag></td>
                  <td>{e.ip}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className="actions">
        {trail.length > 0 && <button className="quiet" onClick={() => setTrail(trail.slice(0, -1))}>Newer</button>}
        {data?.next_before && <button className="quiet" onClick={() => setTrail([...trail, data.next_before!])}>Older</button>}
      </div>
    </>
  );
}
