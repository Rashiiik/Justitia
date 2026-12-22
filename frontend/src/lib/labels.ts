import type { Role } from "./types";

export const ROLE: Record<Role, string> = {
  admin: "Admin",
  senior: "Senior advocate",
  junior: "Junior advocate",
  clerk: "Clerk",
};

export const ACCESS: Record<string, string> = {
  owner: "Owner",
  edit: "Can edit",
  upload_only: "Upload only",
};

export const NOTIFICATION: Record<string, string> = {
  document_done: "A document finished processing",
  document_failed: "A document failed to process",
  pages_need_review: "Pages need OCR review",
  research_finished: "A research task finished",
  research_stopped: "A research task stopped",
  arguments_flagged: "Arguments were flagged after a provision change",
  library_updated: "The legal library was updated",
  backup_finished: "A backup finished",
  backup_failed: "A backup failed",
};

const ACTION: Record<string, string> = {
  "auth.sign_in": "Signed in",
  "auth.sign_in_recovery": "Signed in with recovery key",
  "auth.password": "Wrong password",
  "auth.code": "Wrong authenticator code",
  "auth.recovery_key": "Wrong recovery key",
  "auth.sign_out": "Signed out",
  "auth.sign_out_all": "Signed out of all devices",
  "account.change_password": "Changed own password",
  "account.reenroll_2fa": "Set up 2FA again",
  "invite.send": "Sent an invitation",
  "invite.resend": "Resent an invitation",
  "invite.revoke": "Revoked an invitation",
  "invite.accept": "Accepted an invitation",
  "reset.complete": "Completed a login reset",
  "user.change_role": "Changed a role",
  "user.deactivate": "Deactivated a user",
  "user.reactivate": "Reactivated a user",
  "user.unlock": "Unlocked a user",
  "user.send_reset_link": "Sent a login-reset link",
  "case.create": "Created a case",
  "case.open": "Opened a case",
  "case.edit": "Edited case details",
  "case.close": "Closed a case",
  "case.reopen": "Reopened a case",
  "case.grant_access": "Gave case access",
  "case.remove_access": "Removed case access",
  "case.transfer": "Transferred a case",
};

const RESULT: Record<string, string> = {
  ok: "Done",
  failed: "Failed",
  locked: "Account locked",
  refused: "Refused",
};

export const words = (value: string) => {
  const text = value.replaceAll("_", " ");
  return text[0].toUpperCase() + text.slice(1);
};
export const actionLabel = (action: string) => ACTION[action] ?? action;
export const resultLabel = (result: string) => RESULT[result] ?? result;
export const number = (value: number) => value.toLocaleString("en-GB");
export const seconds = (ms: number) => `${(ms / 1000).toLocaleString("en-GB", { maximumFractionDigits: 1 })} s`;
export const dollars = (value: number) => `$${value.toFixed(2)}`;
export const when = (iso: string) =>
  new Date(iso).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
export const day = (iso: string) =>
  new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
