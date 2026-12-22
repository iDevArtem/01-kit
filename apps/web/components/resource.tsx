"use client";
import { useState, useRef, useEffect, useCallback, useReducer } from "react";
import { Button, ContentState } from "@zeroone-delivery/ui";
import { Check } from "lucide-react";
import { ApiError } from "@zeroone-delivery/api-client";
import { sessionChanged } from "@/lib/api";
import { errorText } from "@/lib/i18n";
import { useAccount } from "./session";

type Errors = { read: unknown; save: unknown };
export function resourceErrors(state: Errors, change: Partial<Errors>): Errors {
  return { ...state, ...change };
}

export function transientRead(error: unknown) {
  return error instanceof ApiError && (error.code === "network" || error.status === 408 ||
    error.status === 429 || (error.status ?? 0) >= 500);
}

export function useResource<T extends { username: string }>(
  read: (signal: AbortSignal) => Promise<T>,
  refreshMs = 30000,
  enabled = true,
) {
  const { session, t } = useAccount();
  const [data, setData] = useState<T | null>(null);
  const [errors, setErrors] = useReducer(resourceErrors, { read: null, save: null });
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const controller = useRef<AbortController | null>(null);
  const saving = useRef(false);
  const mounted = useRef(false);
  const channel = useRef<BroadcastChannel | null>(null);
  const username = session?.user?.username;
  const lastRead = useRef<typeof read | null>(null);
  const reload = useCallback(async () => {
    if (!mounted.current) return;
    controller.current?.abort();
    const current = new AbortController();
    controller.current = current;
    try {
      const next = await read(current.signal);
      if (current.signal.aborted) return;
      if (next.username !== username) {
        sessionChanged();
        throw new ApiError("auth.changed", 401);
      }
      lastRead.current = read;
      setData(next);
      setErrors({ read: null });
    } catch (err) {
      if (current.signal.aborted) return;
      if (lastRead.current !== read || !transientRead(err)) setData(null);
      setErrors({ read: err });
    } finally {
      if (controller.current === current) controller.current = null;
    }
  }, [read, username]);
  useEffect(() => {
    if (!enabled) return;
    mounted.current = true;
    const refresh = () => {
      if (!saving.current && document.visibilityState === "visible") void reload();
    };
    // Like session bootstrap, skip the mount that Strict Mode immediately cleans up.
    const start = window.setTimeout(reload, 0);
    if (typeof BroadcastChannel !== "undefined") {
      channel.current = new BroadcastChannel("01-delivery-settings");
      channel.current.onmessage = refresh;
    }
    const timer = window.setInterval(refresh, refreshMs);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      mounted.current = false;
      clearTimeout(start);
      controller.current?.abort();
      clearInterval(timer);
      document.removeEventListener("visibilitychange", refresh);
      channel.current?.close();
      channel.current = null;
    };
  }, [reload, refreshMs, enabled]);
  useEffect(() => {
    if (!saved) return;
    const timer = window.setTimeout(() => setSaved(false), 2800);
    return () => clearTimeout(timer);
  }, [saved]);
  const stale = !!errors.read && !!data;
  async function run(action: () => Promise<unknown>, form?: HTMLFormElement) {
    if (saving.current || stale || !mounted.current) return false;
    saving.current = true;
    setBusy(true);
    setSaved(false);
    setErrors({ save: null });
    controller.current?.abort();
    try {
      await action();
      form?.reset();
      setSaved(true);
      channel.current?.postMessage("changed");
      await reload();
      return true;
    } catch (err) {
      setErrors({ save: err });
      if (err instanceof ApiError && [401, 403, 404, 409].includes(err.status)) {
        // A denied write must not turn into a retained authorized snapshot if refresh also fails.
        if ([401, 403, 404].includes(err.status)) lastRead.current = null;
        await reload();
      }
      return false;
    } finally {
      saving.current = false;
      setBusy(false);
    }
  }
  const error = errors.read ?? errors.save;
  const notice = errors.read && !data ? (
    <ContentState state="error" title={errorText(errors.read, t)}
      action={<Button variant="secondary" onClick={() => void reload()}>{t.retry}</Button>} />
  ) : error ? (
    <div role="alert" className="global-error">
      {errorText(error, t)}
      <button
        type="button"
        onClick={() => {
          if (errors.read) void reload();
          else setErrors({ save: null });
        }}
      >
        {errors.read ? t.reload : t.cancel}
      </button>
    </div>
  ) : saved ? (
    <div className="success-note" role="status">
      <Check size={16} />
      {t.saved}
    </div>
  ) : null;
  return {
    data, busy: busy || stale, stale, reload, run, notice,
    saveError: errors.save ? errorText(errors.save, t) : null,
    opts: { csrf: session?.csrfToken },
  };
}
