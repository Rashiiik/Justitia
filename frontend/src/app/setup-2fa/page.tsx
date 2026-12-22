"use client";

import { useEffect, useState } from "react";
import { signOut } from "@/components/Shell";
import { TwoFactorSetup, twoFactorProof } from "@/components/TwoFactorSetup";
import { Alert, Entry, useSubmit } from "@/components/ui";
import { api, type ApiError } from "@/lib/api";
import type { TwoFactor } from "@/lib/types";

export default function SetupTwoFactorPage() {
  const [setup, setSetup] = useState<TwoFactor>();
  const [error, setError] = useState<ApiError>();
  const { busy, form, onSubmit, fieldError, formError } = useSubmit();

  useEffect(() => {
    api<TwoFactor>("POST", "/me/2fa/setup").then(setSetup, setError);
  }, []);

  if (error) return <Entry title="Set up your authenticator" intro={error.message}><a className="button" href="/dashboard">Go to the dashboard</a></Entry>;
  if (!setup) return <Entry title="Set up your authenticator" />;
  const submit = onSubmit(async (data) => {
    await api("POST", "/me/2fa/confirm", twoFactorProof(setup, data));
    window.location.assign("/dashboard");
  });
  return (
    <Entry title="Set up your authenticator again" intro="Your recovery key is used up. Finish this before you leave the page, or you will need a reset link from your Admin.">
      <form ref={form} onSubmit={submit} noValidate>
        <Alert>{formError}</Alert>
        <TwoFactorSetup setup={setup} fieldError={fieldError} />
        <button disabled={busy}>Finish and continue</button>
      </form>
      <p className="aside"><button type="button" className="link" onClick={() => void signOut()}>Sign out</button></p>
    </Entry>
  );
}
