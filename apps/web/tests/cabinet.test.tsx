import * as React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it, vi } from "vitest";
import { messages, locales } from "@/lib/i18n";
import type { Model, Locale } from "@/lib/api";
import Account from "@/app/account/page";
import { DiscardDialog } from "@/components/confirm-action";
import { ApiError } from "@zeroone-delivery/api-client";
import { ReceiptDialog } from "@/components/one-time";
import { projectConflict, ProjectEditor } from "@/components/project-editor";
import Projects from "@/app/projects/page";
import Security from "@/app/security/page";
import Files from "@/app/files/page";
import Notifications from "@/app/notifications/page";
import { Auth } from "@/components/auth";
import { transientRead, useResource } from "@/components/resource";

let locale: Locale = "en";
let pathname = "/projects";
vi.mock("react", async (original) => ({ ...await original<typeof React>() }));
let registration: Model["SessionView"]["registration"] = "open";
let data: Model["Cabinet"] | Model["Security"] | Model["Library"] | Model["Inbox"] | null = null;
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn() }),
  usePathname: () => pathname,
}));
vi.mock("@/components/session", () => ({
  useAccount: () => ({
    t: messages[locale],
    locale,
    theme: "light",
    features: { storage: true, collaboration: true, notifications: true, apiKeys: true },
    session: { user: data ? { username: data.username, displayName: "Alex Taylor" } : null, registration, csrfToken: "test" },
  }),
}));
vi.mock("@/components/private-page", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/components/private-page")>()),
  useResource: () => ({ data, busy: false, notice: null, opts: {}, run: vi.fn() }),
}));

it("starts one read on Strict Mode remount and cancels it on navigation", async () => {
  const effects: React.EffectCallback[] = [];
  const capture = vi.spyOn(React, "useEffect").mockImplementation((setup) => {
    effects.push(setup);
  });
  const read = vi.fn((signal: AbortSignal) => new Promise<{ username: string }>((_, reject) => {
    signal.addEventListener("abort", () => reject(signal.reason), { once: true });
  }));
  function Probe() {
    useResource(read);
    return null;
  }
  vi.useFakeTimers();
  vi.stubGlobal("window", globalThis);
  vi.stubGlobal("document", new EventTarget());
  vi.stubGlobal("BroadcastChannel", undefined);
  const mount = () => {
    const cleanups = effects.map((setup) => setup());
    return () => cleanups.forEach((cleanup) => cleanup?.());
  };
  try {
    renderToStaticMarkup(<Probe />);
    mount()();
    const unmount = mount();
    await vi.advanceTimersByTimeAsync(0);
    unmount();
    await vi.advanceTimersByTimeAsync(30000);
    expect(read).toHaveBeenCalledOnce();
    expect(read.mock.calls[0][0].aborted).toBe(true);
  } finally {
    capture.mockRestore();
    vi.unstubAllGlobals();
    vi.useRealTimers();
  }
});

function team(role: Model["Role"], personal = false): Model["Cabinet"] {
  const space = { id: "1", name: "Studio", personal, role };
  return {
    username: "alex",
    inbox: [],
    spaces: [space],
    archivedSpaces: [],
    projectId: null,
    revision: 1,
    current: {
      ...space,
      version: 2,
      projects: [],
      archivedProjects: [],
      permissions: role === "owner" ? ["read","write","manage","transfer","delete"] :
        role === "admin" ? ["read","write","manage"] : role === "editor" ? ["read","write"] : ["read"],
      members: [{ username: "sam", role: "editor", status: "active" }],
      invitations: [],
      audit: [],
    },
  };
}

it.each(locales)("scopes project, member and owner controls in %s", (language) => {
  locale = language;
  const t = messages[locale];
  data = team("owner", true);
  const personal = renderToStaticMarkup(<Projects />);
  expect(personal).not.toContain(t.workspace);
  expect(personal).not.toContain(t.invitationHint);
  for (const role of ["viewer", "editor", "admin", "owner"] as const) {
    data = team(role);
    const html = renderToStaticMarkup(<Projects />);
    expect(html.includes(t.newProject)).toBe(role !== "viewer");
    expect(html.includes(t.invitationHint)).toBe(role === "admin" || role === "owner");
    expect(html.includes(t.transfer)).toBe(role === "owner");
    expect(html.includes(t.closeTeam)).toBe(role === "owner");
  }
});

it("only lets owners withdraw invitations to become an admin", () => {
  for (const role of ["owner", "admin"] as const) {
    data = team(role);
    const invite = { id: "i", name: "Studio", username: "jules", expires: "2030-01-01T00:00:00Z" };
    data.current.invitations = [{ ...invite, role: "admin" }];
    expect(renderToStaticMarkup(<Projects />).includes(messages[locale].withdraw)).toBe(role === "owner");
    data.current.invitations = [{ ...invite, role: "editor" }];
    expect(renderToStaticMarkup(<Projects />)).toContain(messages[locale].withdraw);
  }
});

it("shows registration policy independently of team access", () => {
  data = null;
  locale = "ru";
  const t = messages.ru;
  registration = "invite";
  expect(renderToStaticMarkup(<Auth mode="register" />)).toContain(t.signupCode);
  registration = "closed";
  const closed = renderToStaticMarkup(<Auth mode="register" />);
  expect(closed).toContain(t.closed);
  expect(closed).not.toContain('name="password"');
  expect(renderToStaticMarkup(<Auth mode="login" />)).not.toContain("/register");
  registration = "open";
});

it("shows only signed-in security details and a distinct backup factor field", () => {
  locale = "uk";
  data = {
    username: "test",
    timezone: "Europe/Kyiv",
    version: 1,
    email: null,
    pendingEmail: null,
    localMail: true,
    twoFactor: true,
    remaining: 3,
    devices: [],
    audit: [],
  };
  const html = renderToStaticMarkup(<Security />);
  expect(html).toContain(messages.uk.remaining);
  expect(html).toContain('name="factor"');
  expect(html).not.toContain("otpauth://");
  expect(html).not.toContain("totp_secret");
});

it.each(locales)("renders scoped file controls and channel eligibility in %s", (language) => {
  locale = language;
  const t = messages[locale];
  const v = {
    id: "abc",
    fileId: "id",
    name: "a.txt",
    size: 5,
    mime: "text/plain",
    preview: false,
    createdAt: "2026-01-02T00:00:00Z",
    number: 2,
  };
  const library: Model["Library"] = {
    username: "alex",
    workspaceId: "w",
    workspaceName: "Team",
    personal: false,
    projectId: "p",
    projectName: "Assets",
    used: 10,
    reserved: 0,
    limit: 100,
    maxSize: 100,
    canWrite: false,
    older: null,
    files: [{ id: "id", versions: [v, { ...v, id: "def", number: 1 }] }],
  };
  data = library;
  const view = renderToStaticMarkup(<Files />);
  expect(view).toContain("/api/files/content?versionId=abc");
  expect(view).not.toContain('type="file"');
  expect(view).toContain(t.previous);
  data = { ...library, canWrite: true };
  const edit = renderToStaticMarkup(<Files />);
  expect(edit).toContain(t.deleteFile);
  expect(edit).toContain(t.newVersion);
  data = {
    username: "alex",
    revision: 0,
    unread: 1,
    older: null,
    telegramReady: false,
    telegramEnabled: false,
    emailEnabled: false,
    localMail: true,
    verified: false,
    inApp: true,
    items: [{ id: "1", text: "File saved", createdAt: v.createdAt, read: false }],
  };
  const mail = renderToStaticMarkup(<Notifications />);
  expect(mail).toContain(t.markRead);
  expect(mail).toContain(t.readAll);
  expect(mail).toContain(t.verifyForMail);
  expect(mail).not.toContain(".local/mail/");
});

it("only retries selection after team creation succeeded", async () => {
  const { createAndSelect } = await import("@/lib/team");
  const id = crypto.randomUUID();
  const create = vi.fn().mockResolvedValue({ id });
  const select = vi.fn().mockRejectedValueOnce(new Error("network")).mockResolvedValue(undefined);
  const attempt = { username: "alex", csrf: "private", name: "Studio" };
  await expect(createAndSelect(attempt,create,select)).rejects.toThrow("network");
  await createAndSelect(attempt,create,select);
  expect(create).toHaveBeenCalledOnce();
  expect(select.mock.calls).toEqual([[id],[id]]);
  await createAndSelect(attempt,create,select);
  expect(create).toHaveBeenCalledTimes(2);
  expect(create.mock.calls[0][0]).not.toBe(create.mock.calls[1][0]);
});

it.each(locales)("shows the owner's workspace archive even from a personal context in %s", (language) => {
  locale = language;
  data = team("owner", true);
  expect(renderToStaticMarkup(<Projects />)).not.toContain(messages[locale].restoreSpace);
  data.archivedSpaces = [{id:"old",name:"Archived studio",version:3}];
  const html = renderToStaticMarkup(<Projects />);
  expect(html).toContain(messages[locale].archivedSpaces);
  expect(html).toContain(messages[locale].restoreSpace);
  expect(html).toContain(messages[locale].purgeProject);
});

it("renders archive actions only with server permissions", () => {
  locale = "en";
  data = team("owner");
  data.current.archivedProjects = [{id:"old",name:"History"}];
  expect(renderToStaticMarkup(<Projects />)).toContain("Restore project");
  data.current.permissions = ["read"];
  const html = renderToStaticMarkup(<Projects />);
  expect(html).not.toContain("Restore project");
  expect(html).not.toContain(messages.en.newProject);
});

it("clears a recovered read failure without clearing an unsaved write", async () => {
  const { resourceErrors } = await import("@/components/resource");
  const failure = new Error("network");
  const save = new Error("conflict");
  const offline = resourceErrors({read:null, save:null}, {read:failure});
  expect(offline.read).toBe(failure);
  const conflict = resourceErrors(offline, {save});
  expect(resourceErrors(conflict, {read:null})).toEqual({save,read:null});
  expect(resourceErrors(offline, {read:null})).toEqual({save:null,read:null});
});

it.each(locales)("renders a scoped shell and direct preference controls in %s", (language) => {
  locale = language;
  data = team("owner");
  const t = messages[language];
  pathname = "/account";
  const html = renderToStaticMarkup(<Account />);
  pathname = "/projects";
  expect(html).toMatch(/<a[^>]*aria-current="page"[^>]*href="\/account"|<a[^>]*href="\/account"[^>]*aria-current="page"/);
  expect(html).toContain('class="kit-shell"');
  expect(html).toContain('aria-label="' + t.navigation + '"');
  for (const url of ["account", "security", "projects", "files", "integrations", "notifications"]) {
    expect(html).toContain('href="/' + url + '"');
  }
  expect(html.match(/aria-current="page"/g)).toHaveLength(1);
  expect(html).not.toContain("<select");
  for (const value of locales) expect(html.match(new RegExp('value="' + value + '"', "g"))).toHaveLength(2);
  for (const theme of ["dark", "light"]) expect(html).toContain('value="' + theme + '"');
});

it.each(locales)("keeps collection views independent of role and restricts elevated choices in %s", (language) => {
  locale = language;
  const t = messages[locale];
  for (const role of ["viewer", "editor", "admin", "owner"] as const) {
    data = team(role);
    data.current.projects = [{ id: "a", name: "Alpha" }, { id: "b", name: "Beta" }];
    data.projectId = "a";
    const html = renderToStaticMarkup(<Projects />);
    expect(html).toContain('type="search"');
    expect(html).toContain('value="cards"');
    expect(html).toContain('value="list"');
    expect(html).toContain('aria-label="' + t.clearProject + ' · Alpha"');
    expect(html).toContain('aria-label="' + t.openProject + ' · Beta"');
    expect(html).not.toContain("<select");
    expect(html.includes(t.rename + " · Alpha")).toBe(role !== "viewer");
    expect(html.includes(t.archive + " · Alpha")).toBe(role !== "viewer");
    expect(html.includes('name="role"')).toBe(role === "owner" || role === "admin");
    expect(html.match(/value="admin"/g) ?? []).toHaveLength(role === "owner" ? 2 : 0);
    expect(html).not.toContain('value="owner"');
  }
});

it.each(locales)("associates the project editor with its submit button and guards a busy draft in %s", (language) => {
  locale = language;
  const t = messages[locale];
  const editor = renderToStaticMarkup(
    <ProjectEditor draft={{ id: "a", name: "Alpha", version: 4 }} busy saveError={null}
      onSave={vi.fn()} onClose={vi.fn()} />,
  );
  const formId = editor.match(/<form id="([^"]+)"/)?.[1];
  expect(formId).toBeTruthy();
  expect(editor).toContain('form="' + formId + '"');
  expect(editor).toContain('aria-busy="true"');
  expect(editor).toMatch(/<input[^>]+disabled=""[^>]+value="Alpha"/);
  expect(editor).toContain(t.rename);
  const discard = renderToStaticMarkup(<DiscardDialog open t={t} onKeep={vi.fn()} onDiscard={vi.fn()} />);
  expect(discard).toContain(t.keepEditing);
  expect(discard).toContain(t.discardAction);
  expect(discard).not.toContain(t.keep);
});

it("keeps drafts only on retryable read failures", () => {
  for (const status of [408, 429, 500, 503]) expect(transientRead(new ApiError("server.error", status))).toBe(true);
  expect(transientRead(new ApiError("network"))).toBe(true);
  for (const status of [401, 403, 404, 409]) expect(transientRead(new ApiError("auth.changed", status))).toBe(false);
});

it("requires rechecking the workspace on every version change, including create and archive", () => {
  const current = { version: 7, projects: [{ id: "a", name: "Changed" }] };
  const draft = { id: "a", name: "Original", version: 4 };
  expect(projectConflict(draft, 4, current)).toEqual({ unavailable: false, version: 7, name: "Changed" });
  expect(projectConflict(draft, 7, current)).toBeNull();
  expect(projectConflict(draft, 7, { version: 8, projects: [] })).toEqual({ unavailable: true });
  expect(projectConflict({ name: "", version: 4 }, 4, current)?.version).toBe(7);
  const html = renderToStaticMarkup(<ProjectEditor draft={draft} current={current} busy={false}
    saveError={null} onSave={vi.fn()} onClose={vi.fn()} />);
  expect(html).toContain("Original");
  expect(html).toContain("Changed");
  expect(html).not.toContain('type="submit"');
});

it.each(locales)("protects one-time values with an explicit acknowledgement in %s", (language) => {
  const t = messages[language];
  for (const receipt of [{ codes: ["test-code"] }, {
    issued: { key: { name: "Local" }, secret: "test-token" } as Model["IssuedKey"],
  }]) {
    const html = renderToStaticMarkup(<ReceiptDialog receipt={receipt} t={t} done={vi.fn()} />);
    expect(html).toContain(receipt.codes ? "test-code" : "test-token");
    expect(html).toContain(receipt.codes ? t.savedBackups : t.keySaved);
    expect(html.match(/<button/g)).toHaveLength(1);
    expect(html).toContain(t.saveBeforeLeaving);
  }
});

it("uses direct workspace choices and switches to a picker for a long list", () => {
  data = team("owner");
  data.spaces = Array.from({ length: 4 }, (_, i) => ({ ...team("owner").spaces[0], id: String(i + 1) }));
  const four = renderToStaticMarkup(<Projects />);
  expect(four).toContain('data-segments="adaptive"');
  expect(four).not.toContain("<select");
  data.spaces.push({ ...data.spaces[0], id: "5" });
  const five = renderToStaticMarkup(<Projects />);
  expect(five).toContain('data-segments="adaptive"');
  expect(five).not.toContain("<select");
  data.spaces.push({ ...data.spaces[0], id: "6" });
  const six = renderToStaticMarkup(<Projects />);
  expect(six).toContain('role="combobox"');
  expect(six.match(/role="option"/g)).toHaveLength(6);
});
