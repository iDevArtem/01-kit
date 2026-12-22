"use client";

import { ReceiptBoundary } from "./one-time";
import { Fragment, createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { usePathname } from "next/navigation";
import { preferencePrefix, uiCatalog } from "@/lib/product";
import { ApiError } from "@zeroone-delivery/api-client";
import { request, watchSession, type Model, type Session, type Preferences } from "@/lib/api";
import { messages, errorText, type Copy } from "@/lib/i18n";

type State = Preferences & {
  t: Copy;
  sessionError?: string;
  features: Model["Features"] | null;
  session: Session | null;
  busy: boolean;
  update: (changes: Partial<Preferences> & { displayName?: string }) => Promise<boolean>;
  signOut: () => void;
  signedIn: (session: Session) => void;
  refresh: () => void;
};

const Context = createContext<State | null>(null);

export function useAccount() {
  const state = useContext(Context);
  if (!state) throw new Error("Missing session provider");
  return state;
}

// Background reads never renew an authenticated session or retry a write.
export function sessionReader(
  revision: { current: number },
  latest: { current: Session | null },
  accept: (next: Session) => void,
  setFeatures: (flags: Model["Features"]) => void,
  setSyncError: (error: unknown) => void,
  invalidate: () => void,
) {
  let active = true;
  let retry = false;
  let reading = false;
  async function sync() {
    const id = ++revision.current;
    retry = false;
    try {
      const [next, flags] = await Promise.all([
        request("get", "/api/session", {}),
        request("get", "/api/features", {}),
      ]);
      if (!active || id !== revision.current) return;
      setFeatures(flags);
      setSyncError(null);
      accept(next);
    } catch (error) {
      if (active && id === revision.current) {
        retry = true;
        setSyncError(error);
      }
    }
  }

  async function poll() {
    if (!active || reading || document.visibilityState !== "visible") return;
    const previous = latest.current;
    if (!previous?.user) {
      if (retry) await sync();
      return;
    }
    const id = revision.current;
    reading = true;
    try {
      const next = await request("get", "/api/session/current", {});
      const flags = retry ? await request("get", "/api/features", {}) : null;
      if (!active || id !== revision.current || previous !== latest.current) return;
      if (next.csrfToken !== previous.csrfToken || next.user?.username !== previous.user.username) {
        invalidate();
        return;
      }
      if (flags) setFeatures(flags);
      retry = false;
      setSyncError(null);
      if (next.user.version > previous.user.version || next.user.timezone !== previous.user.timezone)
        accept(next);
    } catch {
      // Expiration is handled by the transport. Keep the last session during an outage.
    } finally {
      reading = false;
    }
  }

  return { sync, poll, stop: () => { active = false; } };
}

type ProviderProps = { children: ReactNode; initial: Preferences };

export function SessionProvider(props: ProviderProps) {
  const path = usePathname();
  if (uiCatalog && path === "/dev/ui") return props.children;
  return <AccountSession {...props} />;
}

function AccountSession({ children, initial }: ProviderProps) {
  const [features, setFeatures] = useState<Model["Features"] | null>(null);
  const [prefs, setPrefs] = useState(initial);
  const [session, setSession] = useState<Session | null>(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setError] = useState<unknown>(null);
  const [syncError, setSyncError] = useState<unknown>(null);
  const error = actionError ?? syncError;
  const revision = useRef(0);
  const generation = useRef(0);
  const [scope, resetScope] = useState(0);
  const syncNow = useRef<() => void>(() => {});
  const latest = useRef<Session | null>(null);
  const channel = useRef<BroadcastChannel | null>(null);
  const t = messages[prefs.locale];

  function accept(next: Session) {
    if (latest.current?.csrfToken !== next.csrfToken) {
      generation.current++;
      setError(null);
      if (latest.current?.user) resetScope((n) => n + 1);
    }
    // Never retain the recovery code in shared session state.
    latest.current = { user: next.user, csrfToken: next.csrfToken, registration: next.registration };
    setSession(latest.current);
    if (next.user) setPrefs({ theme: next.user.theme, locale: next.user.locale });
    setSyncError(null);
  }

  function signedIn(next: Session) {
    revision.current++;
    setError(null);
    accept(next);
    channel.current?.postMessage("changed");
  }

  useEffect(() => {
    document.documentElement.lang = prefs.locale;
    document.documentElement.dataset.theme = prefs.theme;
    for (const [name, value] of Object.entries(prefs)) {
      document.cookie = `${preferencePrefix}-${name}=${value}; Path=/; SameSite=Lax; Max-Age=31536000`;
    }
  }, [prefs]);

  useEffect(() => {
    let active = true;
    const { sync, poll, stop: stopReading } = sessionReader(
      revision, latest, accept, setFeatures, setSyncError, invalidate,
    );
    function invalidate() {
      if (!active || !latest.current) return;
      generation.current++;
      revision.current++;
      latest.current = null;
      resetScope((n) => n + 1);
      setSession(null);
      setError(null);
      setBusy(false);
      void sync();
    }
    const stop = watchSession(() => generation.current, invalidate);
    syncNow.current = () => {
      void sync();
      channel.current?.postMessage("changed");
    };
    const timer = window.setInterval(poll, 30000);
    // Only one bootstrap request, even when React remounts effects in development.
    const start = window.setTimeout(sync, 0);
    const visible = () => {
      if (document.visibilityState === "visible") void sync();
    };
    document.addEventListener("visibilitychange", visible);
    window.addEventListener("online", poll);
    if (typeof BroadcastChannel !== "undefined") {
      channel.current = new BroadcastChannel("01-delivery-session");
      channel.current.onmessage = sync;
    }
    return () => {
      active = false;
      stopReading();
      window.removeEventListener("online", poll);
      stop();
      clearInterval(timer);
      clearTimeout(start);
      channel.current?.close();
      document.removeEventListener("visibilitychange", visible);
    };
  }, []);

  async function update(changes: Partial<Preferences> & { displayName?: string }) {
    if (!session?.user) {
      if (changes.displayName === undefined)
        setPrefs((old) => ({
          locale: changes.locale ?? old.locale,
          theme: changes.theme ?? old.theme,
        }));
      return false;
    }
    if (busy) return false;
    setBusy(true);
    const { displayName, version, locale, theme } = session.user;
    try {
      const user = await request(
        "patch",
        "/api/profile",
        { csrf: session.csrfToken },
        { displayName, version, locale, theme, ...changes },
      );
      const current = latest.current;
      if (
        current?.csrfToken !== session.csrfToken ||
        !current.user ||
        current.user.version > user.version
      )
        return false;
      signedIn({ ...session, user });
      return true;
    } catch (e) {
      if (latest.current === session) setError(e);
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function signOut() {
    if (!session?.user || busy) return;
    setBusy(true);
    try {
      await request("post", "/api/auth/logout", { csrf: session.csrfToken });
      channel.current?.postMessage("changed");
      window.location.replace("/");
    } catch (e) {
      if (latest.current === session) setError(e);
      setBusy(false);
    }
  }

  return (
    <Context.Provider value={{
      ...prefs, features, t, session, busy, update, signOut, signedIn,
      sessionError: syncError ? errorText(syncError, t) : undefined,
      refresh: () => syncNow.current(),
    }}>
      {error !== null && (
        <div role="alert" className="global-error">
          {errorText(error, t)}
          <button type="button" onClick={() => actionError ? window.location.reload() : syncNow.current()}>
            {error instanceof ApiError && error.status === 409 ? t.reload : t.retry}
          </button>
        </div>
      )}
      <Fragment key={scope}>
        <ReceiptBoundary t={t}>{children}</ReceiptBoundary>
      </Fragment>
    </Context.Provider>
  );
}
