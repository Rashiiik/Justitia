"use client";

import { useEffect, useState } from "react";
import { Alert, CodeField, Entry, Field, useSubmit } from "@/components/ui";
import { api } from "@/lib/api";

type Step = "password" | "code" | "recovery";

export default function LoginPage() {
  const [step, setStep] = useState<Step>("password");
  const [notice, setNotice] = useState<string>();
  const { busy, run, form, onSubmit, fieldError, formError } = useSubmit();

  useEffect(() => {
    if (new URLSearchParams(window.location.search).has("ended")) setNotice("You are signed out. Sign in to continue.");
  }, []);

  const password = onSubmit(async (data) => {
    await api("POST", "/auth/login", { email: data.get("email"), password: data.get("password") });
    setNotice(undefined);
    setStep("code");
  });

  const secondFactor = onSubmit(async (data) => {
    const body = step === "code" ? { code: data.get("code") } : { recovery_key: data.get("recovery_key") };
    try {
      const { next } = await api<{ next: string }>("POST", "/auth/2fa", body);
      window.location.assign(`/${next}`);
    } catch (error) {
      if ((error as { code?: string }).code === "preauth_expired") setStep("password");
      throw error;
    }
  });

  if (step === "password") {
    return (
      <Entry title="Sign in">
        <Alert kind="ok">{notice}</Alert>
        <form key="password" ref={form} onSubmit={password} noValidate>
          <Alert>{formError}</Alert>
          <Field label="Email" name="email" type="email" autoComplete="username" autoFocus required error={fieldError("email")} />
          <Field label="Password" name="password" type="password" autoComplete="current-password" required error={fieldError("password")} />
          <button disabled={busy}>Continue</button>
        </form>
        <p className="aside">Forgot your password, or never had an account? Ask your firm&rsquo;s Admin to send you a link.</p>
      </Entry>
    );
  }

  const usingCode = step === "code";
  const switchTo = (next: Step) => void run(async () => setStep(next));
  return (
    <Entry title={usingCode ? "Enter your code" : "Use your recovery key"} intro={usingCode ? undefined : "The key works once. You will set up your authenticator again right after."}>
      <form key={step} ref={form} onSubmit={secondFactor} noValidate>
        <Alert>{formError}</Alert>
        {usingCode
          ? <CodeField error={fieldError("code")} />
          : <Field label="Recovery key" name="recovery_key" autoComplete="off" autoFocus required error={fieldError("recovery_key")} />}
        <button disabled={busy}>Sign in</button>
      </form>
      <p className="aside">
        <button type="button" className="link" onClick={() => switchTo(usingCode ? "recovery" : "code")}>
          {usingCode ? "Lost your authenticator? Use your recovery key" : "Use an authenticator code instead"}
        </button>
      </p>
    </Entry>
  );
}
