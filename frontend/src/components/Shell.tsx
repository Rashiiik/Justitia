"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, type ReactNode, useContext, useEffect, useState } from "react";
import { api, useLoad } from "@/lib/api";
import { ROLE } from "@/lib/labels";
import type { Me, Notifications } from "@/lib/types";
import { Alert, Entry } from "./ui";

const MeContext = createContext<Me | null>(null);
export const useMe = () => useContext(MeContext)!;

const POLL_MS = 30_000;
const ADMIN_PAGES = {
  "/admin/users": "Users",
  "/admin/invitations": "Invitations",
  "/admin/audit": "Audit log",
  "/admin/usage": "Usage",
};

export function signOut(everywhere = false) {
  return api("POST", everywhere ? "/auth/logout-all" : "/auth/logout").then(() => window.location.assign("/login"));
}

export function Shell({ children }: { children: ReactNode }) {
  const { data: me, error } = useLoad<Me>("/me");
  const pathname = usePathname();
  const [unread, setUnread] = useState(0);

  useEffect(() => {
    if (!me || me.must_reenroll_2fa) return;
    const poll = () => {
      if (document.hidden) return;
      api<Notifications>("GET", "/notifications").then((n) => setUnread(n.unread), () => {});
    };
    poll();
    const timer = setInterval(poll, POLL_MS);
    return () => clearInterval(timer);
  }, [me, pathname]);

  if (error && error.code !== "signed_out") return <Entry title="Justitia is not available" intro={error.message} />;
  if (!me) return null;

  const link = (href: string, text: ReactNode) => (
    <Link key={href} href={href} aria-current={pathname === href ? "page" : undefined}>{text}</Link>
  );
  return (
    <MeContext value={me}>
      <a className="skip" href="#content">Skip to content</a>
      <header className="top">
        <Link className="wordmark" href="/dashboard">Justitia</Link>
        <nav aria-label="Main">
          {link("/dashboard", <>Dashboard{unread > 0 && <span className="count" aria-label={`${unread} unread notifications`}>{unread}</span>}</>)}
          {me.role === "admin" && Object.entries(ADMIN_PAGES).map(([href, text]) => link(href, text))}
          {link("/account", "My account")}
        </nav>
        <div className="who">
          <span>{me.name}<small>{ROLE[me.role]}</small></span>
          {!me.auth_bypass && <button className="quiet" onClick={() => void signOut()}>Sign out</button>}
        </div>
      </header>
      <main id="content" className="page">{children}</main>
    </MeContext>
  );
}

export function PageTitle({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return <div className="page-title"><h1>{children}</h1>{action}</div>;
}

export function LoadError({ message }: { message?: string }) {
  return <Alert>{message}</Alert>;
}
