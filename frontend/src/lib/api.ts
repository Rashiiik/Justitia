"use client";

import { useCallback, useEffect, useState } from "react";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly field: string | null = null,
  ) {
    super(message);
  }
}

function csrfToken(): string {
  return document.cookie.match(/(?:^|; )justitia_csrf=([^;]*)/)?.[1] ?? "";
}

export async function api<T = void>(method: string, path: string, body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: {
        ...(body === undefined ? {} : { "content-type": "application/json" }),
        ...(method === "GET" ? {} : { "x-csrf-token": csrfToken() }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "offline", "Justitia could not be reached. Check your connection and try again.");
  }
  if (response.ok) return response.status === 204 ? (undefined as T) : response.json();
  const error = (await response.json().catch(() => null))?.error;
  if (error?.code === "signed_out") window.location.assign("/login?ended=1");
  if (error?.code === "reenroll_2fa") window.location.assign("/setup-2fa");
  throw new ApiError(
    response.status,
    error?.code ?? "unknown",
    error?.message ?? "Something went wrong on the server. Try again.",
    error?.field,
  );
}

export function useLoad<T>(path: string | null) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState<ApiError>();
  const [version, setVersion] = useState(0);
  useEffect(() => {
    if (path === null) return;
    let current = true;
    api<T>("GET", path).then(
      (value) => {
        if (!current) return;
        setData(value);
        setError(undefined);
      },
      (reason: ApiError) => current && setError(reason),
    );
    return () => {
      current = false;
    };
  }, [path, version]);
  const reload = useCallback(() => setVersion((v) => v + 1), []);
  return { data, error, reload };
}
