"use client";

import { useState } from "react";
import { PageTitle } from "@/components/Shell";
import { Alert, ConfirmButton, Empty, Field, SelectField, Tag, useSubmit } from "@/components/ui";
import { api, useLoad } from "@/lib/api";
import { ROLE, when, words } from "@/lib/labels";
import type { AdminCase, Invitation, Role } from "@/lib/types";

const EXPIRY = { "24": "24 hours", "72": "72 hours", "168": "7 days" };

function outcome(sent: Invitation) {
  return sent.email_error ? undefined : `An invitation is on its way to ${sent.email}.`;
}

export default function InvitationsPage() {
  const invitations = useLoad<Invitation[]>("/admin/invitations");
  const cases = useLoad<AdminCase[]>("/admin/cases");
  const [role, setRole] = useState<Role>("junior");
  const [sent, setSent] = useState<Invitation>();
  const { busy, run, form, onSubmit, fieldError, formError } = useSubmit();

  const invite = onSubmit(async (data) => {
    setSent(undefined);
    setSent(await api<Invitation>("POST", "/admin/invitations", {
      email: data.get("email"),
      role: data.get("role"),
      expiry_hours: Number(data.get("expiry_hours")),
      case_ids: data.getAll("case_ids"),
    }));
    form.current?.reset();
    setRole("junior");
    invitations.reload();
  });
  const act = (action: () => Promise<Invitation | void>) => run(async () => {
    setSent(undefined);
    const result = await action();
    if (result) setSent(result);
    invitations.reload();
  });

  return (
    <>
      <PageTitle>Invitations</PageTitle>
      <Alert>{formError ?? invitations.error?.message ?? (sent?.email_error && `The invitation to ${sent.email} was not delivered. ${sent.email_error}`)}</Alert>
      <Alert kind="ok">{sent && outcome(sent)}</Alert>
      <section className="narrow">
        <h2>Invite someone</h2>
        <form ref={form} onSubmit={invite} noValidate>
          <Field label="Email" name="email" type="email" autoComplete="off" required error={fieldError("email")} />
          <div className="pair">
            <SelectField label="Role" name="role" options={ROLE} defaultValue="junior" onChange={(value) => setRole(value as Role)} error={fieldError("role")} />
            <SelectField label="Link expires after" name="expiry_hours" options={EXPIRY} defaultValue="72" />
          </div>
          {role !== "admin" && !!cases.data?.length && (
            <fieldset className="choices">
              <legend>Cases they may open (optional)</legend>
              {cases.data.map((c) => <label className="check" key={c.case_id}><input type="checkbox" name="case_ids" value={c.case_id} /><span>{c.name}</span></label>)}
              {fieldError("case_ids") && <p className="field-error">{fieldError("case_ids")}</p>}
            </fieldset>
          )}
          <button disabled={busy}>Send invitation</button>
        </form>
      </section>
      <section>
        <h2>Sent invitations</h2>
        {invitations.data?.length === 0 && <Empty>No invitations yet.</Empty>}
        <ul className="rows">
          {invitations.data?.map((i) => (
            <li key={i.id}>
              <div>
                {i.email}
                <small>{ROLE[i.role]}, sent {when(i.created_at)}{i.status === "pending" && `, expires ${when(i.expires_at)}`}</small>
                {i.status === "pending" && i.email_error && <small className="field-error">Not delivered. {i.email_error}</small>}
              </div>
              <Tag tone={i.status === "accepted" ? "good" : i.status === "expired" ? "warn" : "plain"}>{words(i.status)}</Tag>
              {i.status === "pending" && (
                <span className="actions">
                  <button className="quiet" disabled={busy} aria-label={`Resend to ${i.email}`} onClick={() => void act(() => api<Invitation>("POST", `/admin/invitations/${i.id}/resend`))}>Resend</button>
                  <ConfirmButton question={`Revoke the invitation to ${i.email}?`} onConfirm={() => act(() => api("DELETE", `/admin/invitations/${i.id}`))}>Revoke</ConfirmButton>
                </span>
              )}
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}
