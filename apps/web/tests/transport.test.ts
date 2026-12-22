import { expect, it, vi } from "vitest";
import { createClient } from "@zeroone-delivery/api-client";
import type { paths } from "../lib/schema";
import type { Session } from "../lib/api";

it("uses the configured HTTPS API for sessions, binary uploads, previews and downloads", async () => {
  const origin = "https://api.demo.invalid";
  vi.resetModules();
  vi.stubEnv("NEXT_PUBLIC_API_ORIGIN", origin);
  const send = vi.fn<typeof fetch>().mockResolvedValue(new Response(null, { status: 204 }));
  vi.stubGlobal("fetch", send);
  try {
    const { request } = await import("@/lib/api");
    const { contentUrl } = await import("@/lib/uploads");
    await request("get", "/api/session", {});
    expect(send.mock.calls[0][0]).toBe(origin + "/api/session");
    expect(send.mock.calls[0][1]).toMatchObject({ mode: "cors", credentials: "include", redirect: "error" });
    await request("put", "/api/uploads/data", { csrf: "proof" }, new Blob(["file"]), "ticket");
    const [url, init] = send.mock.calls[1];
    expect(url).toBe(origin + "/api/uploads/data");
    expect(new Headers(init?.headers).get("X-CSRF-Token")).toBe("proof");
    expect(new Headers(init?.headers).get("X-Upload-Id")).toBe("ticket");
    expect(contentUrl("a&b", true)).toBe(origin + "/api/files/content?versionId=a%26b&preview=true");
    expect(contentUrl("id")).toBe(origin + "/api/files/content?versionId=id&preview=false");
  } finally {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
    vi.resetModules();
  }
});

it("keeps local sessions same-origin and rejects unsafe API origins", async () => {
  const send = vi.fn<typeof fetch>().mockResolvedValue(Response.json({}));
  await createClient<paths>(send)("get", "/api/session", {});
  expect(send.mock.calls[0][1]).toMatchObject({ credentials: "same-origin", mode: "same-origin" });
  for (const origin of ["http://api.demo.invalid", "https://api.demo.invalid/api", "https://a@b.test"]) {
    expect(() => createClient<paths>(send, undefined, origin)).toThrow();
  }
});

it("recovers a failed bootstrap and clears a later sync error without renewing the session", async () => {
  const { sessionReader } = await import("@/components/session");
  const latest: { current: Session | null } = { current: null };
  const accept = vi.fn((value: Session) => { latest.current = value; });
  const errors = vi.fn();
  const reader = sessionReader({current:0}, latest, accept, vi.fn(), errors, vi.fn());
  let offline = true;
  const send = vi.fn(async (url: string) => {
    if (offline) throw new Error("offline");
    return Response.json(url === "/api/features" ? { identity: true } :
      { user: {username: "alice", version: 1, timezone: "UTC"}, csrfToken: "s" });
  });
  const page = { visibilityState: "visible" };
  vi.stubGlobal("document", page);
  vi.stubGlobal("fetch", send);
  try {
    await reader.sync();
    expect(errors.mock.lastCall?.[0]).toBeInstanceOf(Error);
    offline = false;
    page.visibilityState = "hidden";
    await reader.poll();
    expect(accept).not.toHaveBeenCalled();
    page.visibilityState = "visible";
    await reader.poll();
    expect(accept).toHaveBeenCalledOnce();
    expect(errors).toHaveBeenLastCalledWith(null);
    offline = true;
    await reader.sync();
    expect(errors.mock.lastCall?.[0]).toBeInstanceOf(Error);
    offline = false;
    send.mockClear();
    await reader.poll();
    expect(send.mock.calls.map(([url]) => url)).toEqual(["/api/session/current", "/api/features"]);
    expect(accept).toHaveBeenCalledOnce();
    expect(errors).toHaveBeenLastCalledWith(null);
    reader.stop();
    await reader.poll();
    expect(send).toHaveBeenCalledTimes(2);
  } finally {
    vi.unstubAllGlobals();
  }
});

it("passes CSRF, rejects missing tokens before sending and handles 204", async () => {
  const send = vi.fn<typeof fetch>().mockResolvedValue(new Response(null, { status: 204 }));
  const api = createClient<paths>(send);
  await expect(api("post", "/api/auth/logout", {})).rejects.toMatchObject({ code: "auth.csrf" });
  await expect(api("post", "/api/auth/logout", { csrf: "session-proof" })).resolves.toBeUndefined();
  expect(send).toHaveBeenCalledOnce();
  expect(new Headers(send.mock.calls[0][1]?.headers).get("x-csrf-token")).toBe("session-proof");
});

it("never replays mutations or displays proxy output and preserves retry timing", async () => {
  const send = vi
    .fn<typeof fetch>()
    .mockResolvedValueOnce(new Response("<html>Error</html>", { status: 502 }))
    .mockResolvedValueOnce(
      Response.json(
        { error: { code: "rate.limited" } },
        { status: 429, headers: { "Retry-After": "23" } },
      ),
    );
  const api = createClient<paths>(send);
  await expect(api("post", "/api/auth/logout", { csrf: "session-proof" })).rejects.toMatchObject({
    code: "server.error",
  });
  await expect(api("get", "/api/session", {})).rejects.toMatchObject({
    code: "rate.limited",
    retryAfter: 23,
  });
  expect(send).toHaveBeenCalledTimes(2);
});

it("passes raw bytes, an upload ticket and a typed history cursor", async () => {
  const send = vi
    .fn<typeof fetch>()
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
    .mockResolvedValueOnce(Response.json({ versions: [] }));
  const api = createClient<paths>(send);
  const blob = new Blob(["bytes"]);
  await api("put", "/api/uploads/data", { csrf: "proof" }, blob, "safe-key");
  expect(send.mock.calls[0][1]?.body).toBe(blob);
  const headers = new Headers(send.mock.calls[0][1]?.headers);
  expect(headers.get("X-CSRF-Token")).toBe("proof");
  expect(headers.get("X-Upload-Id")).toBe("safe-key");
  expect(headers.get("Content-Type")).toBe("application/octet-stream");
  await api("get", "/api/files/versions", { query: { fileId: "x&y", before: 7 } });
  expect(send.mock.calls[1][0]).toBe("/api/files/versions?fileId=x%26y&before=7");
});

it("reads private thumbnails as blobs and preserves query parameters", async () => {
  const send = vi
    .fn<typeof fetch>()
    .mockResolvedValue(
      new Response(new Blob(["preview"]), { headers: { "Content-Type": "image/png" } }),
    );
  const api = createClient<paths>(send);
  const data = await api("get", "/api/files/content", { query: { versionId: "v", preview: true } });
  expect(data.type).toBe("image/png");
  expect(await data.text()).toBe("preview");
});

it("keeps bearer calls separate from cookies and session callbacks", async () => {
  const send = vi.fn<typeof fetch>().mockResolvedValue(Response.json({}));
  const { createBearerClient } = await import("@zeroone-delivery/api-client");
  const api = createBearerClient<paths>("opaque",send);
  await api("get","/api/v1/context",{});
  const init = send.mock.calls[0][1];
  expect(init?.credentials).toBe("omit");
  expect(new Headers(init?.headers).get("authorization")).toBe("Bearer opaque");
  expect(new Headers(init?.headers).has("X-CSRF-Token")).toBe(false);
});

it("discards a stale session error after an account switch",async()=>{
  const { watchSession,request } = await import("@/lib/api");
  const invalid = vi.fn();
  let generation=1;
  const stop=watchSession(()=>generation,invalid);
  const error=(code:string)=>Response.json({error:{code}},{status:401});
  vi.stubGlobal("fetch",vi.fn().mockImplementationOnce(async()=>{
    generation++;
    return error("auth.expired");
  }).mockImplementationOnce(async()=>error("auth.invalid"))
    .mockImplementationOnce(async()=>error("auth.expired"))
    .mockImplementationOnce(async()=>error("auth.changed")));
  try {
    for(const calls of [0,0,1,2]){
      await expect(request("get","/api/security",{})).rejects.toThrow();
      expect(invalid).toHaveBeenCalledTimes(calls);
    }
  } finally {
    vi.unstubAllGlobals();
    stop();
  }
});
