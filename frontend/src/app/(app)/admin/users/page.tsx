"use client";

import Link from "next/link";
import { useState } from "react";
import { LoadError, PageTitle } from "@/components/Shell";
import { Alert, CheckField, ConfirmButton, Empty, SelectField, Tag, useSubmit } from "@/components/ui";
import { api, useLoad } from "@/lib/api";
import { ACCESS, ROLE, when } from "@/lib/labels";
import type { AdminCase, Role, User } from "@/lib/types";

export default function UsersPage() {
  const users = useLoad<User[]>("/admin/users");
  const cases = useLoad<AdminCase[]>("/admin/cases");
  const [openId, setOpenId] = useState<string>();
  const [message, setMessage] = useState<string>();
  const { run, formError } = useSubmit();

  const act = (done: string, method: string, path: string, body?: unknown) => run(async () => {
    setMessage(undefined);
    const result = await api<{ email_error?: string | null } | undefined>(method, path, body);
    users.reload();
    cases.reload();
    setMessage(result?.email_error ? `The link was made but not delivered. ${result.email_error}` : done);
  });

  return (
    <>
      <PageTitle action={<Link className="button" href="/admin/invitations">Invite someone</Link>}>Users</PageTitle>
      <Alert>{formError ?? users.error?.message ?? cases.error?.message}</Alert>
      <Alert kind="ok">{message}</Alert>
      <ul className="people">
        {users.data?.map((user) => (
          <li key={user.id}>
            <div className="person">
              <div><strong>{user.name}</strong><small>{user.email}</small></div>
              <div>
                {ROLE[user.role]}{" "}
                {user.status === "deactivated" && <Tag>Deactivated</Tag>}
                {user.locked_until && <Tag tone="bad">Locked until {when(user.locked_until)}</Tag>}
              </div>
              <button className="quiet" aria-expanded={openId === user.id} aria-label={`${openId === user.id ? "Close" : "Manage"} ${user.name}`} onClick={() => setOpenId(openId === user.id ? undefined : user.id)}>
                {openId === user.id ? "Close" : "Manage"}
              </button>
            </div>
            {openId === user.id && <Manage key={user.role} user={user} users={users.data!} cases={cases.data ?? []} act={act} />}
          </li>
        ))}
      </ul>
    </>
  );
}

type Act = (done: string, method: string, path: string, body?: unknown) => Promise<void>;

function Manage({ user, users, cases, act }: { user: User; users: User[]; cases: AdminCase[]; act: Act }) {
  const [role, setRole] = useState<Role>(user.role);
  const url = `/admin/users/${user.id}`;
  const active = user.status === "active";
  const member = cases.filter((c) => c.members.some((m) => m.user_id === user.id));
  const others = cases.filter((c) => !member.includes(c));
  return (
    <div className="manage">
      <div className="actions">
        {user.locked_until && <button onClick={() => void act(`${user.name} can sign in again.`, "POST", `${url}/unlock`)}>Unlock now</button>}
        {active && (
          <ConfirmButton question={`Email ${user.name} a link to set a new password and 2FA?`} onConfirm={() => act(`A login-reset link was sent to ${user.email}.`, "POST", `${url}/reset-link`)}>Send login-reset link</ConfirmButton>
        )}
        {active
          ? <ConfirmButton question={`Deactivate ${user.name} and end their sessions now?`} onConfirm={() => act(`${user.name} is deactivated.`, "PATCH", url, { status: "deactivated" })}>Deactivate</ConfirmButton>
          : <button onClick={() => void act(`${user.name} is active again.`, "PATCH", url, { status: "active" })}>Reactivate</button>}
      </div>
      <div className="inline">
        <SelectField label="Role" name="role" options={ROLE} defaultValue={user.role} onChange={(value) => setRole(value as Role)} />
        {role !== user.role && (
          <ConfirmButton question={`Make ${user.name} ${ROLE[role]}? This signs them out${role === "admin" ? " and removes them from every case" : ""}.`} onConfirm={() => act(`${user.name} is now ${ROLE[role]}.`, "PATCH", url, { role })}>Change role</ConfirmButton>
        )}
      </div>
      <h3>Case access</h3>
      {user.role === "admin" ? <Empty>Admins see case names and members, never contents, so they cannot be added to a case.</Empty> : (
        <>
          {member.length === 0 && <Empty>Not on any case.</Empty>}
          <ul className="rows">
            {member.map((c) => {
              const owns = c.owner_user_id === user.id;
              return (
                <li key={c.case_id}>
                  <div>{c.name}<small>{ACCESS[c.members.find((m) => m.user_id === user.id)!.access]}</small></div>
                  {owns
                    ? <TransferForm item={c} owner={user} users={users} act={act} />
                    : <ConfirmButton question={`Remove ${user.name} from ${c.name}?`} onConfirm={() => act(`${user.name} no longer has access to ${c.name}.`, "DELETE", `${url}/cases/${c.case_id}`)}>Remove</ConfirmButton>}
                </li>
              );
            })}
          </ul>
          {active && others.length > 0 && (
            <form className="inline" onSubmit={(event) => {
              event.preventDefault();
              const id = String(new FormData(event.currentTarget).get("case"));
              void act(`${user.name} now has access to ${others.find((c) => c.case_id === id)?.name}.`, "PUT", `${url}/cases/${id}`);
            }}>
              <SelectField label="Give access to" name="case" options={Object.fromEntries(others.map((c) => [c.case_id, c.name]))} />
              <button>Give access</button>
            </form>
          )}
        </>
      )}
    </div>
  );
}

function TransferForm({ item, owner, users, act }: { item: AdminCase; owner: User; users: User[]; act: Act }) {
  const [open, setOpen] = useState(false);
  const seniors = users.filter((u) => u.role === "senior" && u.status === "active" && u.id !== owner.id);
  if (!open) return <button className="quiet" aria-label={`Transfer ${item.name}`} onClick={() => setOpen(true)}>Transfer</button>;
  if (!seniors.length) return <span className="muted">There is no other active Senior advocate to transfer this to.</span>;
  return (
    <form className="inline" onSubmit={(event) => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      const next = seniors.find((s) => s.id === data.get("new_owner_id"))!;
      void act(`${next.name} now owns ${item.name}.`, "POST", `/admin/cases/${item.case_id}/transfer`, {
        new_owner_id: next.id,
        keep_previous_owner: data.has("keep"),
      });
    }}>
      <SelectField label="New owner" name="new_owner_id" options={Object.fromEntries(seniors.map((s) => [s.id, s.name]))} />
      <CheckField label={`Keep ${owner.name} on the case`} name="keep" />
      <button>Transfer case</button>
      <button type="button" className="quiet" onClick={() => setOpen(false)}>Cancel</button>
    </form>
  );
}
