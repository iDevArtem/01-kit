"use client";

import { accountDate } from "@/lib/dates";

import { useEffect, type FormEvent, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { ChevronDown, History } from "lucide-react";
import type { Model } from "@/lib/api";
import { slug } from "@/lib/product";
import { AppShell, ContentState } from "@zeroone-delivery/ui";
import { Cover } from "./cover";
import { Header, CabinetNav } from "./brand";
import { useAccount } from "./session";

export function PrivatePage({
  title,
  children,
  enabled = true,
}: {
  enabled?: boolean;
  title: string;
  children: ReactNode;
}) {
  const { session, t } = useAccount();
  const router = useRouter();
  useEffect(() => {
    if (session && !session.user) router.replace("/");
    else if (session?.user && !enabled) router.replace("/account");
  }, [session, router, enabled]);
  if (!session?.user || !enabled)
    return (
      <main className="waiting">
        <ContentState state="loading" title={t.loading} />
      </main>
    );
  return (
    <div className="cabinet">
      <Header />
      <AppShell variant="flush"
        sidebar={<CabinetNav />}
        header={slug === "01-kit" ? <Cover title={title} label={t.scene} compact /> : <h1>{title}</h1>}
      >
        <main className="content" key={session.csrfToken}>
          {children}
        </main>
      </AppShell>
    </div>
  );
}

export { useResource } from "./resource";

export function submit(action: (fields: FormData, form: HTMLFormElement) => void) {
  return (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    action(new FormData(e.currentTarget), e.currentTarget);
  };
}
export const field = (data: FormData, key: string) => String(data.get(key) ?? "");

export function Activity({ events, timezone }: { events: Model["Event"][]; timezone?: string }) {
  const { locale, t, session } = useAccount();
  const date = accountDate(locale, timezone ?? session?.user?.timezone);
  return (
    <details className="card panel activity">
      <summary>
        <History size={19} />
        {t.history}
        <ChevronDown size={17} />
      </summary>
      {!events.length && <p>{t.emptyHistory}</p>}
      {events.map((event, i) => (
        <div key={i} className="item">
          <div>
            <strong>
              {Object.hasOwn(t, event.action) ? t[event.action as keyof typeof t] : event.action}
            </strong>
            <p>
              @{event.actor}
              {event.target && " · " + event.target}
              {event.role && " · " + t[event.role as Model["Role"]]}
            </p>
          </div>
          <time dateTime={event.at}>{date.format(new Date(event.at))}</time>
        </div>
      ))}
    </details>
  );
}
