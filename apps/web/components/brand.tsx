"use client";

import { hasIntegrations, slug, name as productName, uiCatalog } from "@/lib/product";
import Link from "next/link";
import { Mark } from "./scenes";
import { useState } from "react";
import { Ellipsis } from "lucide-react";
import { Avatar, Dialog } from "@zeroone-delivery/ui";
import { Blocks, ShieldCheck, FolderKanban, Files, Bell } from "lucide-react";
import { request } from "@/lib/api";
import { useResource } from "./resource";
import { usePathname } from "next/navigation";
import { ArrowUpRight, LogOut, Shapes, UserRound } from "lucide-react";
import { PreferencesToolbar } from "./preferences-toolbar";
import { useAccount } from "./session";

export function Brand({ linked = true }: { linked?: boolean }) {
  const mark =
    slug === "01-kit" ? (
      <>
        <Mark />
        <span>.delivery</span>
      </>
    ) : (
      <span>{productName}</span>
    );
  return linked ? (
    <Link href="/" className="brand" aria-label={productName}>
      {mark}
    </Link>
  ) : (
    <span className="brand" aria-label={productName}>
      {mark}
    </span>
  );
}

export function Toolbar() {
  const { locale, theme, update, busy } = useAccount();
  return <PreferencesToolbar locale={locale} theme={theme} update={update} busy={busy} />;
}

export function KitLink() {
  const { t } = useAccount();
  if (!uiCatalog) return null;
  return (
    <Link className="kit-link" href="/dev/ui" title={t.browse}>
      <Shapes size={17} />
      {t.browse}
      <ArrowUpRight size={15} />
    </Link>
  );
}

const count = (signal: AbortSignal) => request("get", "/api/notifications/unread", { signal });

function InboxLink() {
  const { data } = useResource(count, 5000);
  const { t } = useAccount();
  const path = usePathname();
  const n = data?.unread ?? 0;
  return (
    <Link
      href="/notifications"
      className="icon inbox-link"
      title={t.notifications}
      aria-label={n ? t.notifications + ", " + t.unread + " " + n : t.notifications}
      aria-current={path === "/notifications" ? "page" : undefined}
    >
      <Bell size={18} />
      {n > 0 && <span aria-hidden="true">{n > 99 ? "99+" : n}</span>}
    </Link>
  );
}

export function Header() {
  const { session, signOut, t, busy, features } = useAccount();
  return (
    <header className="topbar">
      <Brand />
      <Toolbar />
      {session?.user && features?.notifications && <InboxLink key={session.csrfToken} />}
      {session?.user && (
        <button
          type="button"
          className="icon"
          title={t.signOut}
          aria-label={t.signOut}
          disabled={busy}
          onClick={signOut}
        >
          <LogOut size={18} />
        </button>
      )}
    </header>
  );
}

export function CabinetNav() {
  const { session, t, features } = useAccount();
  const path = usePathname();
  const [more, setMore] = useState(false);
  const user = session?.user;
  if (!user) return null;
  const links = [
    ["/account", t.account, UserRound, true],
    ["/projects", t.projects, FolderKanban, features?.collaboration],
    ["/files", t.files, Files, features?.storage],
    ["/security", t.security, ShieldCheck, true],
    ["/integrations", t.integrations, Blocks, hasIntegrations(features)],
  ] as const;
  const visible = links.filter(([, , , enabled]) => enabled);
  const extra = visible.slice(3);
  const hasMore = extra.length > 0 || uiCatalog;
  const active = extra.find(([href]) => path === href);
  function link([href, label, Icon]: typeof links[number]) {
    return (
      <Link key={href} href={href} title={label} aria-label={label}
        aria-current={path === href ? "page" : undefined} onNavigate={() => setMore(false)}>
        <Icon size={18} /><span>{label}</span>
      </Link>
    );
  }
  return (
    <div className="cabinet-sidebar">
      <div className="cabinet-user">
        <Avatar name={user.displayName || user.username} />
        <div>
          <strong>{user.displayName}</strong>
          <span>@{user.username}</span>
        </div>
      </div>
      <nav aria-label={t.navigation}>
        {visible.map(link)}
        {hasMore && (
          <button type="button" className="more-nav" aria-haspopup="dialog" aria-expanded={more}
            data-active={!!active} onClick={() => setMore(true)}>
            <Ellipsis size={18} /><span>{t.moreNav}</span>
          </button>
        )}
      </nav>
      <KitLink />
      <Dialog open={more} title={t.moreNav} closeLabel={t.close} onDismiss={() => setMore(false)}>
        <div className="more-links">{extra.map(link)}<KitLink /></div>
      </Dialog>
    </div>
  );
}

// Ellipses along a tilted, twisted ring. Only decorative geometry, no external assets.
const rings = Array.from({ length: 148 }, (_, i) => {
  const a = (i / 148) * Math.PI * 2;
  const x = 340 + 206 * Math.cos(a),
    y = 300 + 134 * Math.sin(a);
  const radius = 103 + 40 * Math.cos(a * 2 + 0.75);
  const angle = (a * 180) / Math.PI + 44 + 24 * Math.sin(a * 2);
  return (
    <ellipse
      key={i}
      cx="0"
      cy="0"
      rx={radius.toFixed(2)}
      ry="110"
      transform={`translate(${x.toFixed(2)} ${y.toFixed(2)}) rotate(${angle.toFixed(2)})`}
      opacity={(0.58 + 0.32 * Math.sin(a)).toFixed(2)}
    />
  );
});
export function Orbit() {
  return (
    <svg className="orbit" viewBox="0 0 680 600" aria-hidden="true">
      <g transform="rotate(-34 340 300)" fill="none" stroke="currentColor" strokeWidth="1.25">
        {rings}
      </g>
    </svg>
  );
}
