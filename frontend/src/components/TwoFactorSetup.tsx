"use client";

import type { TwoFactor } from "@/lib/types";
import { CheckField, CodeField } from "./ui";

/** The QR code, the proof and the recovery key, shared by invitation, reset and re-setup. */
export function TwoFactorSetup({ setup, fieldError }: { setup: TwoFactor; fieldError: (name: string) => string | undefined }) {
  return (
    <>
      <fieldset>
        <legend>Authenticator app</legend>
        <p>Scan this with an app such as Google Authenticator, Microsoft Authenticator or Aegis.</p>
        <div className="qr">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={setup.qr} alt="QR code for your authenticator app. The setup key next to it does the same." />
          <div>
            <p className="hint">Cannot scan? Type this setup key into the app:</p>
            <p className="key">{setup.secret.match(/.{1,4}/g)!.join(" ")}</p>
          </div>
        </div>
        <CodeField error={fieldError("code")} label="6-digit code the app now shows" />
      </fieldset>
      <fieldset>
        <legend>Recovery key</legend>
        <p>If you lose your phone, this key lets you sign in once. Write it down or keep it in a password manager. It will not be shown again.</p>
        <p className="key" data-testid="recovery-key">{setup.recovery_key}</p>
        <CheckField label="I have saved my recovery key" name="recovery_saved" error={fieldError("recovery_saved")} />
      </fieldset>
    </>
  );
}

export function twoFactorProof(setup: TwoFactor, data: FormData) {
  return { code: data.get("code"), setup_token: setup.setup_token, recovery_saved: data.get("recovery_saved") === "on" };
}
