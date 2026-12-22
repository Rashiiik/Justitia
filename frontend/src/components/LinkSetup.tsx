"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { api, useLoad } from "@/lib/api";
import { ROLE } from "@/lib/labels";
import type { Role, TwoFactor } from "@/lib/types";
import { TwoFactorSetup, twoFactorProof } from "./TwoFactorSetup";
import { Alert, Entry, Field, useSubmit } from "./ui";

/** The page behind an emailed link: a new account, or a reset of an existing login. */
export function LinkSetup({ kind }: { kind: "invite" | "reset" }) {
  const { token } = useParams<{ token: string }>();
  const path = `/${kind === "invite" ? "invites" : "reset"}/${encodeURIComponent(token)}`;
  const { data, error } = useLoad<{ email: string; role?: Role; two_factor: TwoFactor }>(path);
  const { busy, form, onSubmit, fieldError, formError } = useSubmit();
  const [mismatch, setMismatch] = useState<string>();
  const [done, setDone] = useState(false);
  const invite = kind === "invite";

  if (error) return <Entry title="This link cannot be used" intro={error.message} />;
  if (!data) return <Entry title="Checking your link" />;
  if (done) {
    return (
      <Entry title={invite ? "Your account is ready" : "Your login is reset"} intro="Sign in with your new password and the next code from your authenticator app.">
        <Link className="button" href="/login">Sign in</Link>
      </Entry>
    );
  }

  const submit = onSubmit(async (fields) => {
    if (fields.get("password") !== fields.get("repeat")) {
      setMismatch("The two passwords are not the same.");
      (form.current?.elements.namedItem("repeat") as HTMLElement).focus();
      return;
    }
    setMismatch(undefined);
    await api("POST", `${path}/${invite ? "accept" : "complete"}`, {
      ...(invite ? { name: fields.get("name") } : {}),
      password: fields.get("password"),
      ...twoFactorProof(data.two_factor, fields),
    });
    setDone(true);
  });

  return (
    <Entry
      title={invite ? "Set up your account" : "Reset your login"}
      intro={invite && data.role ? `${data.email} is invited as ${ROLE[data.role]}.` : `Choose a new password and authenticator for ${data.email}.`}
    >
      <form ref={form} onSubmit={submit} noValidate>
        <Alert>{formError}</Alert>
        <fieldset>
          <legend>{invite ? "You" : "New password"}</legend>
          {invite && <Field label="Full name" name="name" autoComplete="name" required error={fieldError("name")} />}
          <input type="hidden" name="username" autoComplete="username" value={data.email} readOnly />
          <Field label="Password" name="password" type="password" autoComplete="new-password" hint="At least 12 characters." required error={fieldError("password")} />
          <Field label="Repeat password" name="repeat" type="password" autoComplete="new-password" required error={mismatch} />
        </fieldset>
        <TwoFactorSetup setup={data.two_factor} fieldError={fieldError} />
        <button disabled={busy}>{invite ? "Create my account" : "Reset my login"}</button>
      </form>
    </Entry>
  );
}
