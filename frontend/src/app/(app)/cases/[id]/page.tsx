"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { ArgumentMapGraph } from "@/components/ArgumentMapGraph";
import { CASE_DATES, caseBody, type CaseDetails, CaseFields } from "@/components/CaseFields";
import { LoadError, PageTitle, useMe } from "@/components/Shell";
import { Alert, ConfirmButton, Empty, Tag, useSubmit } from "@/components/ui";
import { api, useLoad } from "@/lib/api";
import { ACCESS, day, ROLE, words } from "@/lib/labels";
import type { Role } from "@/lib/types";

interface Case extends CaseDetails {
  case_id: string;
  status: "open" | "closed";
  access: string;
  members: { id: string; name: string; role: Role; status: string; access: string }[];
}
interface CaseDocument {
  doc_id: string;
  filename: string;
  doc_type: string;
  status: string;
  page_count: number;
  local_only: boolean;
  created_at: string;
}

const TONE = { done: "good", failed: "bad", needs_review: "warn" } as const;

export default function CasePage() {
  const { id } = useParams<{ id: string }>();
  const me = useMe();
  const path = `/cases/${id}`;
  const { data, error, reload } = useLoad<Case>(path);
  const documents = useLoad<CaseDocument[]>(`${path}/documents`);
  const [editing, setEditing] = useState(false);
  const { busy, run, form, onSubmit, fieldError, formError } = useSubmit();
  const owner = data?.access === "owner";
  const canViewArguments = data?.access === "owner" || data?.access === "edit";
  const manages = owner && data.status === "open";
  const candidates = useLoad<{ id: string; name: string; role: Role }[]>(manages ? `${path}/member-candidates` : null);

  if (!data) return error ? <><PageTitle>Case not found</PageTitle><p>It may have been deleted, or you are not on it.</p></> : null;

  const refresh = () => {
    reload();
    candidates.reload();
  };
  const change = (method: string, url: string, body?: unknown) => run(async () => {
    await api(method, url, body);
    refresh();
  });
  const save = onSubmit(async (fields) => {
    await api("PATCH", path, caseBody(fields));
    setEditing(false);
    reload();
  });
  const removable = (role: Role) => manages && (role === "junior" || role === "clerk");

  return (
    <>
      <PageTitle
        action={
          <div className="actions" style={{ marginTop: 0 }}>
            {canViewArguments && (
              <Link className="button" href={`/cases/${id}/arguments`}>
                View argument map
              </Link>
            )}
            <Tag tone={data.status === "open" ? "good" : "plain"}>{words(data.status)}</Tag>
          </div>
        }
      >
        {data.name}
      </PageTitle>
      {!editing && <Alert>{formError}</Alert>}
      <LoadError message={error?.message} />
      {data.status === "closed" && <p>This case is closed, so it is read-only until {owner ? "you reopen it" : "its owner reopens it"}.</p>}

      <section>
        <h2>Details</h2>
        {editing ? (
          <form ref={form} onSubmit={save} noValidate className="narrow">
            <Alert>{formError}</Alert>
            <CaseFields value={data} fieldError={fieldError} />
            <div className="actions"><button disabled={busy}>Save details</button><button type="button" className="quiet" onClick={() => setEditing(false)}>Cancel</button></div>
          </form>
        ) : (
          <>
            <dl className="facts">
              <div><dt>Thana and district</dt><dd>{[data.thana, data.district].filter(Boolean).join(", ") || "Not set"}</dd></div>
              <div><dt>Court</dt><dd>{data.court ?? "Not set"}</dd></div>
              <div><dt>Charged sections</dt><dd>{data.charged_sections.join(", ") || "Not set"}</dd></div>
              {Object.entries(CASE_DATES).map(([name, label]) => {
                const value = data[name as keyof typeof CASE_DATES];
                return value && <div key={name}><dt>{label}</dt><dd>{day(value)}</dd></div>;
              })}
            </dl>
            {owner && (
              <div className="actions">
                {manages && <button type="button" className="quiet" onClick={() => setEditing(true)}>Edit details</button>}
                {manages
                  ? <ConfirmButton question="Close this case and make it read-only?" onConfirm={() => change("PATCH", path, { status: "closed" })}>Close case</ConfirmButton>
                  : <button type="button" onClick={() => void change("PATCH", path, { status: "open" })}>Reopen case</button>}
              </div>
            )}
          </>
        )}
      </section>

      <section>
        <h2>People</h2>
        <ul className="rows">
          {data.members.map((m) => (
            <li key={m.id}>
              <div>{m.name}<small>{ROLE[m.role]}, {ACCESS[m.access].toLowerCase()}{m.status !== "active" && ", deactivated"}</small></div>
              {removable(m.role) && (
                <ConfirmButton question={`Remove ${m.name} from this case?`} onConfirm={() => change("DELETE", `${path}/members/${m.id}`)}>Remove</ConfirmButton>
              )}
            </li>
          ))}
        </ul>
        {manages && candidates.data && (candidates.data.length > 0 ? (
          <form className="inline" onSubmit={(event) => {
            event.preventDefault();
            void change("PUT", `${path}/members/${new FormData(event.currentTarget).get("member")}`);
          }}>
            <label htmlFor="member">Add a Junior advocate or Clerk</label>
            <select id="member" name="member">
              {candidates.data.map((c) => <option key={c.id} value={c.id}>{c.name} ({ROLE[c.role]})</option>)}
            </select>
            <button disabled={busy}>Add</button>
          </form>
        ) : <p className="muted">Every Junior advocate and Clerk is already on this case.</p>)}
      </section>

      <section>
        <h2>Documents</h2>
        <LoadError message={documents.error?.message} />
        {documents.data && (documents.data.length ? (
          <div className="scroll" tabIndex={0} role="region" aria-label="Documents table">
            <table>
              <thead><tr><th>File</th><th>Type</th><th>Status</th><th>Pages</th><th>Added</th></tr></thead>
              <tbody>
                {documents.data.map((d) => (
                  <tr key={d.doc_id}>
                    <th scope="row">{d.filename}{d.local_only && <small>Local only</small>}</th>
                    <td>{words(d.doc_type)}</td>
                    <td><Tag tone={TONE[d.status as keyof typeof TONE] ?? "plain"}>{words(d.status)}</Tag></td>
                    <td>{d.page_count || ""}</td>
                    <td>{day(d.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <Empty>No documents yet.</Empty>)}
      </section>

      {canViewArguments && (
        <section>
          <div className="page-title" style={{ marginBottom: "0.75rem" }}>
            <h2>Argument map</h2>
            <Link href={`/cases/${id}/arguments`}>Open full screen</Link>
          </div>
          <ArgumentMapGraph
            caseId={id}
            caseStatus={data.status}
            canEdit={canViewArguments}
            canDecide={me.role === "senior"}
          />
        </section>
      )}
    </>
  );
}
