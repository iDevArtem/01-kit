"use client";

import { ContentState } from "@zeroone-delivery/ui";
import Link from "next/link";
import { Blocks, ArrowUpRight, Boxes } from "lucide-react";
import { PrivatePage, useResource } from "@/components/private-page";
import { useAccount } from "@/components/session";
import { Keys, Bot, Linked } from "@/components/connections";
import { hasIntegrations } from "@/lib/product";
import { request } from "@/lib/api";

const security = (signal: AbortSignal) => request("get", "/api/security", { signal });
const spaces = (signal: AbortSignal) => request("get", "/api/workspaces", { signal });

function WorkspaceConnections({ factor }: { factor: boolean }) {
  const { features, t } = useAccount();
  const { data, notice, stale } = useResource(spaces);
  if (!data) return notice ?? <ContentState state="loading" title={t.loading} />;
  const { current, projectId } = data;
  const canManage = (current.permissions ?? []).includes("manage");
  const project = current.projects.find((p) => p.id === projectId);
  const props = { factor, workspaceId: current.id, projectId };
  return (
    <>
      {notice}
      <fieldset disabled={stale} className="card-stack" key={current.id + "-" + projectId}>
        <section className="card panel">
          <h2>
            <Boxes />
            {current.personal ? t.personalSpace : current.name}
          </h2>
          <p>
            {project?.name ?? t.workspace} · {t[current.role]}
          </p>
          <Link href="/projects" className="kit-link integrations-link">
            {t.switchContext}
            <ArrowUpRight size={16} />
          </Link>
          {!canManage && <p>{t.manageOnly}</p>}
        </section>
        {canManage && features?.apiKeys && <Keys {...props} />}
        {canManage && features?.bots && <Bot {...props} />}
      </fieldset>
    </>
  );
}

function Panels() {
  const { features, t } = useAccount();
  const { data, notice, stale } = useResource(security);
  if (!data) return notice ?? <ContentState state="loading" title={t.loading} />;
  return (
    <>
      {notice}
      <fieldset disabled={stale} className="settings-grid integration-panels">
        <div className="card-stack">
          <section className="card panel">
            <h2>
              <Blocks />
              {t.productProfile}
            </h2>
            <p>{features?.profile && t[features.profile]}</p>
            <div className="module-tags">
              {features?.collaboration && <span>{t.projects}</span>}
              {features?.storage && <span>{t.files}</span>}
              {features?.notifications && <span>{t.notifications}</span>}
              {features?.apiKeys && <span>{t.apiKeys}</span>}
              {features?.google && <span>Google</span>}
              {features?.telegram && <span>Telegram</span>}
              {features?.miniApp && <span>Mini App</span>}
              {features?.bots && <span>{t.channelBot}</span>}
            </div>
          </section>
          {(features?.google || features?.telegram) && <Linked factor={data.twoFactor} />}
        </div>
        {(features?.apiKeys || features?.bots) && <WorkspaceConnections factor={data.twoFactor} />}
      </fieldset>
    </>
  );
}

export default function Integrations() {
  const { t, features } = useAccount();
  return (
    <PrivatePage
      title={t.integrations}
      enabled={hasIntegrations(features)}
    >
      <Panels />
    </PrivatePage>
  );
}
