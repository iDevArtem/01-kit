import { renderToStaticMarkup } from "react-dom/server";
import { expect, it, vi } from "vitest";
import { locales, messages } from "@/lib/i18n";
import type { Model, Locale } from "@/lib/api";
import { ExternalLogin } from "@/components/external-login";
import { Keys, Linked, Bot } from "@/components/connections";
import Integrations from "@/app/integrations/page";
import { CabinetNav, Header } from "@/components/brand";

let locale: Locale = "en";
let features: Partial<Model["Features"]> = {};
let data: Model["Keys"] | Model["LinkedAccounts"] | Model["BotStatus"] | null = null;
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn() }),
  usePathname: () => "/integrations",
}));
vi.mock("@/components/session", () => ({
  useAccount: () => ({
    t: messages[locale],
    locale,
    theme: "light",
    features,
    session: { user: { username: "alex" }, csrfToken: "test" },
  }),
}));
vi.mock("@/components/private-page", async (original) => ({
  ...(await original<typeof import("@/components/private-page")>()),
  useResource: () => ({ data, busy: false, notice: null, opts: {}, run: vi.fn() }),
}));

it.each(locales)("hides disabled routes and shows only configured sign-in methods in %s", (language) => {
  locale = language;
  features = { profile: "minimal" };
  data = null;
  expect(renderToStaticMarkup(<ExternalLogin />)).toBe("");
  expect(renderToStaticMarkup(<Integrations />)).not.toContain("<h1>");
  const nav = renderToStaticMarkup(<><Header /><CabinetNav /></>);
  for (const url of ["/files", "/projects", "/notifications", "/integrations"])
    expect(nav).not.toContain('href="' + url + '"');
  features = { google: true };
  expect(renderToStaticMarkup(<CabinetNav />)).toContain('href="/integrations"');
  const login = renderToStaticMarkup(<ExternalLogin />);
  expect(login).toContain("Google");
  expect(login).not.toContain("Telegram");
  data = { username: "alex", providers: ["google"], reconnect: [] };
  const links = renderToStaticMarkup(<Linked factor />);
  expect(links).toContain(messages[locale].unlinkProvider);
  expect(links).toContain('name="factor"');
  expect(links).not.toContain("Telegram");
  data = { username: "alex", providers: [], reconnect: ["google"] };
  const stale = renderToStaticMarkup(<Linked factor />);
  expect(stale).toContain(messages[locale].reconnect);
  expect(stale).toContain(messages[locale].unlinkProvider);
});

it.each(locales)(
  "binds key controls to the active project and bot controls to the workspace in %s",
  (language) => {
    locale = language;
    const t = messages[locale];
    features = { apiKeys: true, bots: true };
    const key: Model["ClientKey"] = {
      id: "a",
      prefix: "key_prefix",
      generation: 1,
      name: "Reader",
      scopes: ["context:read"],
      expiresAt: "2099-01-01T00:00:00Z",
      revoked: false,
    };
    data = { username: "alex", workspaceId: "w", projectId: "p", keys: [key] };
    const panel = <Keys workspaceId="w" projectId="p" factor />;
    const active = renderToStaticMarkup(panel);
    expect(active).toContain(key.prefix);
    expect(active).toContain(t.rotateKey);
    expect(active).toContain('name="factor"');
    expect(renderToStaticMarkup(<Keys workspaceId="w" projectId={null} factor />)).not.toContain(
      key.prefix,
    );
    data.keys = [{ ...key, revoked: true }];
    const revoked = renderToStaticMarkup(panel);
    expect(revoked).toContain(t.keyRevoked);
    expect(revoked).not.toContain(t.rotateKey);
    data = { username: "alex", workspaceId: "w", revision: 1, label: "News", channel: "-100123" };
    expect(renderToStaticMarkup(<Bot workspaceId="w" projectId={null} factor />)).toContain(t.checkBot);
    expect(renderToStaticMarkup(<Bot workspaceId="other" projectId={null} factor />)).not.toContain(
      "News",
    );
  },
);
