// Keep only opaque, session-scoped operation IDs across a navigation or reload.
const pending = new Map<string, string>();
function remember(key: string, value?: string) {
  if (value) pending.set(key, value);
  else pending.delete(key);
  try {
    if (value) sessionStorage.setItem(key, value);
    else sessionStorage.removeItem(key);
  } catch {
    // Private browsing can disable storage. Keep the in-memory fallback.
  }
}

export async function digest(bytes: ArrayBuffer) {
  const hash = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(hash), (n) => n.toString(16).padStart(2, "0")).join("");
}

export async function begin(kind: "upload" | "team" | "channel", identity: readonly unknown[]) {
  const key = "kit-" + kind + "-" + await digest(new TextEncoder().encode(JSON.stringify(identity)).buffer);
  let saved = pending.get(key);
  try {
    saved ??= sessionStorage.getItem(key) ?? undefined;
  } catch {
    // Private browsing may only support the in-memory entry.
  }
  const [id, stamp, step] = saved?.split(":") ?? [];
  const age = Date.now() - Number(stamp);
  const resume = !!id && /^[0-9a-f]{32}$/.test(id) && age >= 0 && age < 86400000;
  const requestId = resume ? id : crypto.randomUUID().replaceAll("-", "");
  const operation = requestId + ":" + (resume ? stamp : Date.now());
  const mark = (value?: string) => remember(key, operation + (value ? ":" + value : ""));
  mark(resume ? step : undefined);
  return {
    requestId, mark, step: resume ? step : undefined,
    finish: () => remember(key),
  };
}

export async function testChannel(
  identity: { csrf?: string; username: string; workspaceId: string; revision: number },
  send: (requestId: string) => Promise<unknown>,
) {
  const { csrf, username, workspaceId, revision } = identity;
  const pending = await begin("channel", [csrf, username, workspaceId, revision]);
  await send(pending.requestId);
  pending.finish();
}
