"use client";

import { useState } from "react";
import { PageTitle, signOut, useMe } from "@/components/Shell";
import { Alert, CodeField, ConfirmButton, Field, useSubmit } from "@/components/ui";
import { api } from "@/lib/api";
import { ROLE } from "@/lib/labels";

export default function AccountPage() {
  const me = useMe();
  const { busy, form, onSubmit, fieldError, formError } = useSubmit();
  const [saved, setSaved] = useState(false);
  const submit = onSubmit(async (data) => {
    setSaved(false);
    await api("POST", "/me/password", Object.fromEntries(data));
    form.current?.reset();
    setSaved(true);
  });
  return (
    <>
      <PageTitle>My account</PageTitle>
      <dl className="facts">
        <div><dt>Name</dt><dd>{me.name}</dd></div>
        <div><dt>Email</dt><dd>{me.email}</dd></div>
        <div><dt>Role</dt><dd>{ROLE[me.role]}</dd></div>
        <div><dt>Two-factor sign-in</dt><dd>{me.auth_bypass ? "Disabled for review" : "On"}</dd></div>
      </dl>
      {!me.auth_bypass && (
        <>
          <section className="narrow">
            <h2>Change password</h2>
            <p>This signs you out on every other device.</p>
            <form ref={form} onSubmit={submit} noValidate>
              <Alert>{formError}</Alert>
              <Alert kind="ok">{saved && "Your password is changed."}</Alert>
              <Field label="Current password" name="current_password" type="password" autoComplete="current-password" required error={fieldError("current_password")} />
              <Field label="New password" name="new_password" type="password" autoComplete="new-password" hint="At least 12 characters." required error={fieldError("new_password")} />
              <CodeField error={fieldError("code")} />
              <button disabled={busy}>Change password</button>
            </form>
          </section>
          <section className="narrow">
            <h2>Sign out everywhere</h2>
            <p>Use this if you left Justitia open somewhere or lost a device.</p>
            <ConfirmButton question="Sign out of all devices, including this one?" onConfirm={() => signOut(true)}>Sign out of all devices</ConfirmButton>
          </section>
        </>
      )}
    </>
  );
}
