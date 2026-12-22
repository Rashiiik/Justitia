import { createHmac } from "node:crypto";
import { execFileSync } from "node:child_process";
import { type APIRequestContext, expect, type Page } from "@playwright/test";
import axe from "axe-core";

const MAILPIT = process.env.MAILPIT_URL ?? "http://localhost:8025";
export const PASSWORD = "correct horse battery";

export function totp(secret: string, shiftSteps = 0): string {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  const bits = [...secret.replace(/\s/g, "")].map((c) => alphabet.indexOf(c).toString(2).padStart(5, "0")).join("");
  const key = Buffer.from(bits.match(/.{8}/g)!.map((b) => parseInt(b, 2)));
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30_000) + shiftSteps));
  const digest = createHmac("sha1", key).update(counter).digest();
  const offset = digest[19] & 15;
  return String((digest.readUInt32BE(offset) & 0x7fffffff) % 1_000_000).padStart(6, "0");
}

/** SQL as the database owner, for moving time along and seeding. */
export function sql(statement: string): string {
  return execFileSync("docker", ["exec", "-i", "justitia_postgres", "psql", "-qtAU", "postgres", "-v", "ON_ERROR_STOP=1", "justitia"], { input: statement, encoding: "utf8" }).trim();
}

export async function emailedLink(request: APIRequestContext, to: string): Promise<string> {
  let link: string | undefined;
  await expect(async () => {
    const { messages } = await (await request.get(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(`to:"${to}"`)}`)).json();
    const message = await (await request.get(`${MAILPIT}/api/v1/message/${messages[0].ID}`)).json();
    link = message.Text.match(/https?:\/\/\S+\/(?:invite|reset)\/\S+/)[0];
  }).toPass({ timeout: 10_000 });
  return new URL(link!).pathname;
}

export interface Account {
  email: string;
  secret: string;
  recoveryKey: string;
}

/** Fill in the page behind an invitation or reset link, using only the keyboard. */
export async function completeSetup(page: Page, path: string, email: string, name?: string): Promise<Account> {
  await page.goto(path);
  const next = () => page.keyboard.press("Tab");
  await page.getByLabel(name ? "Full name" : "Password", { exact: true }).focus();
  if (name) {
    await page.keyboard.type(name);
    await next();
  }
  await page.keyboard.type(PASSWORD);
  await next();
  await page.keyboard.type(PASSWORD);
  const secret = (await page.locator(".qr .key").innerText()).replace(/\s/g, "");
  const recoveryKey = await page.getByTestId("recovery-key").innerText();
  await next();
  await page.keyboard.type(totp(secret));
  await next();
  await page.keyboard.press("Space");
  await expectAccessible(page);
  await next();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("link", { name: "Sign in" })).toBeVisible();
  return { email, secret, recoveryKey };
}

export async function enterPassword(page: Page, email: string, password = PASSWORD) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Continue" }).click();
}

export async function signIn(page: Page, account: Account) {
  sql(`UPDATE users SET totp_last_step = 0 WHERE email = '${account.email}'`);
  await enterPassword(page, account.email);
  await page.getByLabel("6-digit code").fill(totp(account.secret));
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
}

/** WCAG A and AA rules, and no sideways scrolling. */
export async function expectAccessible(page: Page) {
  await page.evaluate(axe.source);
  const problems = await page.evaluate(async () => {
    const run = (window as unknown as { axe: typeof axe }).axe.run;
    const { violations } = await run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] });
    return violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`);
  });
  expect(problems).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
}
